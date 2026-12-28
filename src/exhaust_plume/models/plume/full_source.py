"""Inputs, projected circular exits and ambient screening for the plume extent study."""

from __future__ import annotations

from dataclasses import dataclass
from math import acos, cos, exp, hypot, isclose, isfinite, pi, radians, sin, sqrt, tan
from typing import Literal

import numpy as np
from pydantic import ConfigDict, Field, model_validator
from scipy.constants import Boltzmann

from exhaust_plume.contracts.common_v1 import ApiModel, Vector3
from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import (
  AxisymmetricNozzleContour, MachBranch, NozzleExitInput, NozzleExitState, NozzleGeometry, NozzleStateSourceKind,
  ThroatConfiguration, calc_mass_flow_rate, derive_nozzle_exit_from_geometry, derive_uniform_nozzle_exit, solve_mach_from_area_ratio,
)
from exhaust_plume.models.shock_train.annular import AnnularSettings, SonicExit, exit_momentum_speed, exit_rings
from exhaust_plume.models.shock_train.mixed import (
  MixedStart, RampedSonicFaceStart, RampedStart, SonicFaceStart, TwoSidedSonicFaceStart, TwoSidedStart,
)


class _FiniteModel(ApiModel):
  model_config = ConfigDict(allow_inf_nan=False, strict=True)
####


class WindFrame(_FiniteModel):
  """Air and nozzle velocities in m/s in common axes, with +x along the exhaust.

  Use instantaneous translational velocities. A positive relative x component
  follows the jet. Both input vectors point in the direction of motion.
  """

  air_mps: Vector3 = (0., 0., 0.)
  nozzle_mps: Vector3 = (0., 0., 0.)

  @classmethod
  def from_heading(cls, air_speed_mps: float, from_deg: float, vehicle_speed_mps: float = 0.) -> WindFrame:
    """Resolve wind *from* a bearing about a vehicle heading along -x.

    The nozzle points aft (+x). The bearing is relative to the nose,
    measured toward -y. At 90 degrees the air travels along +y. At
    180 it travels with the vehicle and must overtake it to oppose the jet.
    """
    if (not 0. <= air_speed_mps < float('inf') or not 0. <= vehicle_speed_mps < float('inf')
        or not 0. <= from_deg <= 360.):
      raise ValueError('Expected finite nonnegative speeds and an angle from 0 to 360 degrees')
    ####
    # Use exact zeros on the axes. Even a tiny spurious transverse
    # velocity would change which turning and forward solvers apply.
    angle = from_deg if from_deg <= 180. else 360.-from_deg
    acute = angle if angle <= 90. else 180.-angle
    x = 0. if acute == 90. else .5 if acute == 60. else cos(radians(acute))
    y = .5 if acute == 30. else sin(radians(acute))
    air = (air_speed_mps*(x if angle <= 90. else -x), air_speed_mps*(y if from_deg <= 180. else -y), 0.)
    return cls(air_mps=air, nozzle_mps=(-vehicle_speed_mps, 0., 0.))
  ####

  @property
  def relative_mps(self) -> Vector3:
    x, y, z = self.air_mps
    u, v, w = self.nozzle_mps
    return x-u, y-v, z-w
  ####

  @model_validator(mode='after')
  def _check_speed(self) -> WindFrame:
    if not isfinite(hypot(*self.relative_mps)):
      raise ValueError('Air speed relative to the nozzle must be finite')
    ####
    return self
  ####
####


class ExtentCriteria(_FiniteModel):
  """Operational thresholds for a steady plume. The vacuum density window is separate."""

  exhaust_fraction: float = Field(default=.01, gt=0, lt=1)
  temperature_difference_K: float = Field(default=10., gt=0)
  relative_speed_mps: float = Field(default=20., gt=0)
  free_density_ratio: float = Field(default=1.e-4, gt=0, lt=1)
  max_arc_length_m: float | None = Field(default=None, gt=0)
####


class AngularExtent(ExtentCriteria):
  """Experimental radial variation for a vacuum or rarefied launch."""

  free_profile: Literal['angular']
  stations: int = Field(default=97, ge=9, le=4097)
####


class RadialMixing(_FiniteModel):
  """Conservative pressure-matched layers on a finite concentration interval."""

  nodes: int = Field(default=32, ge=4, le=256)
  rim_fraction: float = Field(default=.01, ge=1.e-4, lt=1.)
  local_limits: bool = True
####


class AlignedMixing(RadialMixing):
  """Place radial panel edges at specified local exhaust fractions."""

  concentration_edges: tuple[float, ...]

  @model_validator(mode='after')
  def validate_quadrature(self) -> AlignedMixing:
    cuts = self.concentration_edges
    if not cuts or len(set(cuts)) != len(cuts) or not all(0 < f <= 1 for f in cuts):
      raise ValueError('Use distinct concentration edges in (0, 1]')
    ####
    if self.nodes % 2 or self.nodes < 2*(len(cuts)+2):
      raise ValueError('Aligned mixing needs an even number of nodes and two spare panels')
    ####
    return self
  ####
####


class PlumeMixing(_FiniteModel):
  """Exploratory entrainment and loss of unmixed core area in a uniform stream."""

  shear_coefficient: float = Field(default=.06, gt=0)
  crossflow_coefficient: float = Field(default=.3, ge=0)
  initial_development: float = Field(default=.1, gt=0, le=1)
  development_diameters: float = Field(default=6., gt=0)
  core_radius_exponent: float = Field(default=1., gt=0, le=2)
####


class VelocityDeficitMixing(PlumeMixing):
  """Conditional extension of axial shear entrainment to slower subsonic exhaust."""

  velocity_deficit: Literal['axial-shear']
####


class BendLimitedMixing(PlumeMixing):
  """Conditional shape at a prescribed minimum bend radius in upstream plume radii."""

  minimum_bend_radii: float = Field(gt=1)
####


class ConvergentNozzle(_FiniteModel):
  """Circular outlet at the minimum area. A diverging wall is absent."""

  family: Literal['circular-convergent']
  geometry_id: str = Field(default='round-orifice', min_length=1)
  throat: ThroatConfiguration

  @property
  def area_ratio(self) -> float:
    return 1.
  ####

  @property
  def exit_area_m2(self) -> float:
    return self.throat.area_m2
  ####

  @property
  def exit_radius_m(self) -> float:
    return self.throat.equivalent_radius_m
  ####
####


def study_nozzle(family: str, throat: ThroatConfiguration, name: str, ratio: float, angle: float
                 ) -> tuple[NozzleGeometry | ConvergentNozzle, AxisymmetricNozzleContour | None]:
  """Set the equivalent cone angle and compute the exit tangent from the wall."""
  if family not in ('round', 'cone', 'bell', 'wide') or not isfinite(ratio) or ratio < 1.:
    raise ValueError('Expected a circular study nozzle with an area ratio of at least one')
  ####
  if family != 'round' and (ratio == 1. or not 0. < angle < 90.):
    raise ValueError('A divergent wall requires a positive length and area increase')
  ####
  throat = throat.model_copy(update={'profile_id': name+'-throat'})
  if ratio == 1. and family == 'round':
    return ConvergentNozzle(family='circular-convergent', geometry_id=name, throat=throat), None
  ####
  geometry = NozzleGeometry(geometry_id=name, throat=throat, exit_area_m2=throat.area_m2*ratio)
  if family == 'round':
    return geometry, None
  ####
  r = throat.equivalent_radius_m
  dr = geometry.exit_radius_m-r
  length = dr/tan(radians(angle))*(1 if family == 'cone' else .8)
  rise = {'cone': (0., 1.), 'bell': (0., .46, .82, 1.), 'wide': (0., .47, .834, 1.)}[family]
  wall = AxisymmetricNozzleContour(
    geometry_id=name, x_stations_m=tuple(length*i/(len(rise)-1) for i in range(len(rise))),
    wall_radii_m=tuple(r+t*dr for t in rise),
  )
  return geometry, wall
####


class SonicStart(AnnularSettings):
  """Small drop in log density used for a conditional transonic launch."""

  sonic_log_density_drop: float = Field(ge=.001, le=.004)
####


class PressureTrial(_FiniteModel):
  """A radial resolution with optional smaller axial steps and a scaled step budget."""

  rings: int = Field(ge=8)
  step_divisor: int = Field(default=1, ge=1)
  budget_multiplier: int = Field(default=1, ge=1)

  def settings(self, march: AnnularSettings) -> AnnularSettings:
    changes = {'rings': self.rings, 'cfl': march.cfl/self.step_divisor, 'max_steps': march.max_steps*self.budget_multiplier}
    if isinstance(march, MixedStart):
      changes.update(axial_refinement=march.axial_refinement*self.step_divisor,
                     max_iterations=march.max_iterations*self.budget_multiplier)
    ####
    return march.model_copy(update=changes)
  ####
####


# Common checks for the full-plume atlas and for custom inputs. Keep the
# 192-ring half-step control separate from the radial refinement.
PRESSURE_RINGS = (32, 64, 96, 128, 192)
PRESSURE_TRIALS = (PressureTrial(rings=192, step_divisor=2, budget_multiplier=2),
                   PressureTrial(rings=256, budget_multiplier=2))
FINE_PRESSURE_TRIALS = (PressureTrial(rings=384, budget_multiplier=4),
                        PressureTrial(rings=512, budget_multiplier=4))
EXTENDED_PRESSURE_TRIALS = (*FINE_PRESSURE_TRIALS, PressureTrial(rings=1024, budget_multiplier=8))


def _pressure_key(entry: int | PressureTrial) -> tuple[int, int]:
  return (entry, 1) if isinstance(entry, int) else (entry.rings, entry.step_divisor)
####


class FullPlumeCase(_FiniteModel):
  """Steady circular nozzle, optional explicit wall contour, and uniform atmosphere."""

  case_id: str = Field(min_length=1)
  frame_id: str = Field(default='nozzle-exit-xyz', min_length=1)
  geometry: NozzleGeometry | ConvergentNozzle
  family: Literal['round', 'cone', 'bell', 'wide'] = 'round'
  contour: AxisymmetricNozzleContour | None = None
  gas: CaloricallyPerfectGas
  total_pressure_Pa: float = Field(gt=0)
  total_temperature_K: float = Field(gt=0)
  ambient_pressure_Pa: float = Field(ge=0)
  ambient_temperature_K: float = Field(gt=0)
  ambient_gas: CaloricallyPerfectGas = Field(default_factory=CaloricallyPerfectGas.dry_air)
  wind_mps: Vector3 = (0., 0., 0.)
  march: (TwoSidedSonicFaceStart | TwoSidedStart | RampedSonicFaceStart | RampedStart
          | SonicFaceStart | MixedStart | SonicStart | AnnularSettings)
  mixing: BendLimitedMixing | VelocityDeficitMixing | PlumeMixing = Field(default_factory=PlumeMixing)
  profile: AlignedMixing | RadialMixing | None = None
  extent: AngularExtent | ExtentCriteria = Field(default_factory=ExtentCriteria)
  collision_diameter_m: float = Field(default=3.7e-10, gt=0)
  knudsen_limit: float = Field(default=.01, gt=0)
  tail_stations: int = Field(default=161, ge=8, le=10000)
  max_train_pressure_ratio: float | None = Field(default=None, gt=1)
  verification_rings: tuple[int | PressureTrial, ...] = ()
  unresolved_envelope: bool = False

  def _check_axial_wind(self) -> None:
    if self.wind_mps[0] < 0:
      raise ValueError('Reverse axial flow requires a stagnation or recirculation model')
    ####
  ####

  @model_validator(mode='after')
  def validate_inputs(self) -> FullPlumeCase:
    if self.ambient_pressure_Pa >= self.total_pressure_Pa:
      raise ValueError('Positive discharge requires a total pressure above ambient')
    ####
    self._check_axial_wind()
    if self.ambient_pressure_Pa == 0 and self.wind_speed:
      raise ValueError('A vacuum has no ambient mass to provide a wind')
    ####
    if isinstance(self.extent, AngularExtent):
      kn = self.ambient_knudsen
      if kn is not None and kn <= self.knudsen_limit:
        raise ValueError('Use an angular expansion only for vacuum or a rarefied ambient')
      ####
    ####
    if self.velocity_deficit:
      kn = self.ambient_knudsen
      if self.wind_mps[0] <= 0. or self.crosswind_speed or kn is None or kn > self.knudsen_limit:
        raise ValueError('A velocity deficit requires purely following air in the continuum regime')
      ####
    ####
    if isinstance(self.mixing, BendLimitedMixing):
      kn = self.ambient_knudsen
      if not self.crosswind_speed or kn is None or kn > self.knudsen_limit:
        raise ValueError('A bend limit requires a transverse wind in a continuum atmosphere')
      ####
    ####
    if self.gas.gamma > 2 or self.ambient_gas.gamma > 2:
      raise ValueError('The extent study requires 1 < gamma <= 2')
    ####
    if isinstance(self.march, MixedStart):
      if isinstance(self.march, SonicFaceStart):
        if not isinstance(self.geometry, ConvergentNozzle):
          raise ValueError('A sonic inlet requires a choked converging nozzle')
        ####
        if self.ambient_pressure_Pa >= self.gas.static_pressure_from_total(1., self.total_pressure_Pa):
          raise ValueError('A direct sonic inlet requires an underexpanded exit')
        ####
      elif isinstance(self.geometry, ConvergentNozzle):
        raise ValueError('A mixed start requires a supersonic nozzle outlet')
      ####
      kn = self.ambient_knudsen
      if kn is None or kn > self.knudsen_limit:
        raise ValueError('A mixed start requires a continuum atmosphere')
      ####
    ####
    if isinstance(self.march, SonicStart):
      if not isinstance(self.geometry, ConvergentNozzle):
        raise ValueError('A sonic start requires a circular convergent nozzle')
      ####
      kn = self.ambient_knudsen
      if kn is None or kn > self.knudsen_limit:
        raise ValueError('A sonic start requires a continuum atmosphere')
      ####
      pe = self.gas.static_pressure_from_total(1., self.total_pressure_Pa)
      if pe*exp(-self.gas.gamma*self.march.sonic_log_density_drop) <= self.ambient_pressure_Pa:
        raise ValueError('A sonic start requires an underexpanded outlet through the initial expansion')
      ####
    ####
    grids = [(self.march.rings, 1), *map(_pressure_key, self.verification_rings)]
    if min(r for r, _ in grids) < 8 or len(set(grids)) != len(grids):
      raise ValueError('Use distinct radial grids or step sizes with at least eight rings each')
    ####
    contour = self.contour
    if (contour is None) != (self.family == 'round'):
      raise ValueError('Supply a divergent contour for the cone, bell and wide families only')
    ####
    if contour:
      if isinstance(self.geometry, ConvergentNozzle):
        raise ValueError('A convergent nozzle has no divergent contour')
      ####
      if not (isclose(contour.throat_radius_m, self.geometry.throat.equivalent_radius_m, rel_tol=1.e-9)
              and isclose(contour.exit_radius_m, self.geometry.exit_radius_m, rel_tol=1.e-9)):
        raise ValueError('Contour and nozzle radii disagree')
      ####
      slopes = np.diff(contour.wall_radii_m)/np.diff(contour.x_stations_m)
      if self.family == 'cone' and not np.allclose(slopes, slopes[0], rtol=1.e-9, atol=0):
        raise ValueError('Conical wall slope must be constant')
      ####
      if self.family in ('bell', 'wide') and (len(slopes) < 2 or slopes[-1] >= slopes[0]):
        raise ValueError('Bell and wide study contours require a reduced slope toward the lip')
      ####
    ####
    return self
  ####

  def still_case(self) -> FullPlumeCase:
    """Recover the control without axial or transverse air and its wind-specific assumptions."""
    spec = self.model_dump()
    spec['wind_mps'] = (0., 0., 0.)
    spec['mixing'].pop('minimum_bend_radii', None)
    spec['mixing'].pop('velocity_deficit', None)
    return FullPlumeCase.model_validate(spec)
  ####

  def with_conditions(
    self, *, altitude_km: float | None = None, ambient_pressure_Pa: float | None = None,
    ambient_temperature_K: float | None = None, crosswind_mps: tuple[float, float] | None = None,
    total_pressure_Pa: float | None = None, total_temperature_K: float | None = None,
    gamma: float | None = None, coflow_mps: float | None = None,
  ) -> FullPlumeCase:
    """Change one operating point, preserving geometry and all numerical settings.

    Altitude selects a uniform dry-air state from the project atmosphere
    table. Direct pressure or temperature changes preserve the ambient gas.
    Crosswind components are signed along the nozzle-frame y and z axes.
    Coflow is along positive x. Each override leaves the other components alone.
    Gamma changes the constant heat capacities of the nozzle stream,
    retaining its molar mass and passive species labels.
    """
    spec = self.model_dump()
    tags = []
    if altitude_km is not None:
      from exhaust_plume.util.atmosphere.pdas_atmosphere_interpolator import (
        calculateAtmosphereStateFromGeopotentialAltitude,
      )

      if ambient_pressure_Pa is not None or ambient_temperature_K is not None:
        raise ValueError('Choose geopotential altitude or explicit ambient conditions')
      ####
      if not isfinite(altitude_km):
        raise ValueError('Geopotential altitude must be finite')
      ####
      at = calculateAtmosphereStateFromGeopotentialAltitude(float(altitude_km*1000.))
      if not at.is_valid:
        raise ValueError('Geopotential altitude is outside the 0 to 84.852 km atmosphere table')
      ####
      spec.update(ambient_pressure_Pa=at.pressure_Pa, ambient_temperature_K=at.temperature_K,
                  ambient_gas=CaloricallyPerfectGas.dry_air())
      tags.append(f'h{altitude_km}km')
    ####
    for name, value, label in (
      ('ambient_pressure_Pa', ambient_pressure_Pa, 'pa'), ('ambient_temperature_K', ambient_temperature_K, 'Ta'),
      ('total_pressure_Pa', total_pressure_Pa, 'p0'), ('total_temperature_K', total_temperature_K, 'T0'),
    ):
      if value is not None:
        spec[name] = value
        tags.append(f'{label}{value}')
      ####
    ####
    if gamma is not None:
      spec['gas']['gamma'] = gamma
      tags.append(f'g{gamma}')
    ####
    if coflow_mps is not None:
      spec['wind_mps'] = (coflow_mps, *self.wind_mps[1:])
      tags.append(f'wx{coflow_mps}')
    ####
    if crosswind_mps is not None:
      y, z = crosswind_mps
      spec['wind_mps'] = (spec['wind_mps'][0], y, z)
      tags.append(f'wy{y}-wz{z}')
    ####
    if not tags:
      return self
    ####
    spec['case_id'] += '-'+'-'.join(tags)
    return FullPlumeCase.model_validate(spec)
  ####

  def with_mixing_limits(self, exhaust_fraction: float, temperature_difference_K: float,
                         relative_speed_mps: float) -> FullPlumeCase:
    """Recompute the endpoint at the latest of all three recovery criteria."""
    if self.ambient_knudsen is None or self.ambient_knudsen > self.knudsen_limit:
      raise ValueError('Mixing limits require ambient coupling. Use a density window for a free expansion.')
    ####
    spec = self.model_dump()
    spec['extent'].update(exhaust_fraction=exhaust_fraction, temperature_difference_K=temperature_difference_K,
                          relative_speed_mps=relative_speed_mps)
    spec['case_id'] += f'-limits{exhaust_fraction}-{temperature_difference_K}K-{relative_speed_mps}mps'
    return FullPlumeCase.model_validate(spec)
  ####

  def with_concentration_edges(self, levels: tuple[float, ...]) -> FullPlumeCase:
    """Keep a finite, pressure-matched state in each concentration interval."""
    if self.profile is None:
      raise ValueError('A radial mixing profile is required for concentration edges')
    ####
    spec = self.model_dump()
    goal = tuple(sorted(set(levels), reverse=True))
    if isinstance(self.profile, AlignedMixing) and goal == self.profile.concentration_edges:
      return self
    ####
    spec['profile']['concentration_edges'] = goal
    spec['case_id'] += '-cuts'+'-'.join(str(f) for f in goal)
    return FullPlumeCase.model_validate(spec)
  ####

  def with_mixing_resolution(self, nodes: int, stations: int) -> FullPlumeCase:
    """Change the mixed-layer quadrature and tail sampling, retaining the pressure grids."""
    if self.profile is None:
      raise ValueError('Choose a radial mixing profile before changing its resolution')
    ####
    if isinstance(nodes, int) and isinstance(stations, int) and (nodes, stations) == (self.profile.nodes, self.tail_stations):
      return self
    ####
    spec = self.model_dump()
    spec['profile']['nodes'] = nodes
    spec['tail_stations'] = stations
    spec['case_id'] += f'-mix{nodes}x{stations}'
    return FullPlumeCase.model_validate(spec)
  ####

  def with_pressure_decay(self, *, pressure_tolerance: float | None = None,
                          persistence_cells: int | None = None) -> FullPlumeCase:
    """Set the maximum ring departure and consecutive weak cycles without changing numerical limits."""
    if pressure_tolerance is None and persistence_cells is None:
      return self
    ####
    spec = self.model_dump()
    if pressure_tolerance is not None:
      spec['march']['pressure_tolerance'] = pressure_tolerance
    ####
    if persistence_cells is not None:
      spec['march']['persistence_cells'] = persistence_cells
    ####
    updated = FullPlumeCase.model_validate(spec)
    if updated.march == self.march:
      return self
    ####
    tag = f'-tol{updated.march.pressure_tolerance}-cycles{updated.march.persistence_cells}'
    return updated.model_copy(update={'case_id': self.case_id+tag})
  ####

  def with_pressure_budget(self, max_cells: int, max_steps: int) -> FullPlumeCase:
    """Set numerical work limits while retaining the pressure rule and spatial limits.

    Verification trials keep their individual multipliers on the step limit.
    A rerun begins at the nozzle, including the original inlet treatment.
    """
    spec = self.model_dump()
    spec['march'].update(max_cells=max_cells, max_steps=max_steps)
    updated = FullPlumeCase.model_validate(spec)
    if updated.march == self.march:
      return self
    ####
    tag = f'-budget{max_cells}x{max_steps}'
    return updated.model_copy(update={'case_id': self.case_id+tag})
  ####

  def with_pressure_grids(self, *rings: int) -> FullPlumeCase:
    """Choose the retained radial resolution followed by any independent checks."""
    if not rings:
      raise ValueError('Supply a primary pressure grid')
    ####
    spec = self.model_dump()
    spec['march']['rings'] = rings[0]
    spec['verification_rings'] = rings[1:]
    updated = FullPlumeCase.model_validate(spec)
    if updated == self:
      return self
    ####
    tag = '-grids' + '-'.join(map(str, rings))
    return updated.model_copy(update={'case_id': self.case_id+tag})
  ####

  def with_pressure_checks(self, *, fine: bool = False, extended: bool = False) -> FullPlumeCase:
    """Add missing atlas pressure trials while respecting custom grids and budgets."""
    present = {(self.march.rings, 1), *map(_pressure_key, self.verification_rings)}
    extra = EXTENDED_PRESSURE_TRIALS if extended else FINE_PRESSURE_TRIALS if fine else ()
    additions = tuple(entry for entry in (*PRESSURE_RINGS, *PRESSURE_TRIALS, *extra) if _pressure_key(entry) not in present)
    if not additions:
      return self
    ####
    return self.model_copy(update={'verification_rings': (*self.verification_rings, *additions)})
  ####

  def with_mixed_start(self, handoff_diameters: float, buffer_diameters: float = .5,
                       *, pressure_ramp_steps_per_ring: int | None = None,
                       axial_relaxation: Literal['two-sided'] | None = None) -> FullPlumeCase:
    """Resolve a possible subsonic pocket. A ramp changes only the initial guess."""
    if isinstance(self.march, SonicStart):
      raise ValueError('Choose either a density drop or a direct sonic face')
    ####
    spec = self.model_dump()
    if isinstance(self.geometry, ConvergentNozzle):
      spec['march']['sonic_inlet'] = True
    ####
    if pressure_ramp_steps_per_ring is not None:
      spec['march']['pressure_ramp_steps_per_ring'] = pressure_ramp_steps_per_ring
    ####
    if axial_relaxation is not None:
      spec['march']['axial_relaxation'] = axial_relaxation
    ####
    spec['march'].update(mixed_handoff_diameters=handoff_diameters, buffer_diameters=buffer_diameters)
    updated = FullPlumeCase.model_validate(spec)
    if updated.march == self.march:
      return self
    ####
    tag = f'-mixed{handoff_diameters}-buffer{buffer_diameters}'
    if isinstance(updated.march, RampedStart):
      tag += f'-ramp{updated.march.pressure_ramp_steps_per_ring}'
    ####
    if isinstance(updated.march, TwoSidedStart):
      tag += '-two-sided'
    ####
    return updated.model_copy(update={'case_id': self.case_id+tag})
  ####

  def with_sonic_start(self, log_density_drop: float = .002) -> FullPlumeCase:
    """Request a conservative expansion just beyond a choked converging exit."""
    if isinstance(self.march, MixedStart):
      raise ValueError('A mixed start cannot use an imposed density drop')
    ####
    spec = self.model_dump()
    if spec['march'].get('sonic_log_density_drop') != log_density_drop:
      spec['case_id'] += f'-sonic{log_density_drop}'
    ####
    spec['march']['sonic_log_density_drop'] = log_density_drop
    return FullPlumeCase.model_validate(spec)
  ####

  @property
  def velocity_deficit(self) -> bool:
    return isinstance(self.mixing, VelocityDeficitMixing)
  ####

  def with_velocity_deficit(self) -> FullPlumeCase:
    """Explore a pressure-matched subsonic outlet in faster axial air."""
    if self.velocity_deficit:
      return self
    ####
    spec = self.model_dump()
    spec['case_id'] += '-velocity-deficit'
    spec['mixing']['velocity_deficit'] = 'axial-shear'
    return FullPlumeCase.model_validate(spec)
  ####

  def with_bend_limit(self, minimum_bend_radii: float) -> FullPlumeCase:
    """Explore slower entrainment when a subsonic discharge turns too sharply."""
    spec = self.model_dump()
    if spec['mixing'].get('minimum_bend_radii') != minimum_bend_radii:
      spec['case_id'] += f'-bend{minimum_bend_radii}'
    ####
    spec['mixing']['minimum_bend_radii'] = minimum_bend_radii
    return FullPlumeCase.model_validate(spec)
  ####

  def with_angular_expansion(self, *, stations: int = 97) -> FullPlumeCase:
    """Use a radial profile in an unmixed launch and bound density on the axis."""
    spec = self.model_dump()
    if not isinstance(self.extent, AngularExtent):
      spec['case_id'] += '-angular'
    ####
    spec['extent'].update(free_profile='angular', stations=stations)
    return FullPlumeCase.model_validate(spec)
  ####

  def with_density_window(self, ratio: float) -> FullPlumeCase:
    """Specify the density relative to the exit for an unmixed expansion.

    The first of pressure equality, the local continuum limit and this
    density bounds the calculation. None establishes a plume endpoint.
    """
    if not isfinite(ratio) or not 0. < ratio < 1.:
      raise ValueError('Free expansion density ratio must be between zero and one, exclusive')
    ####
    if self.ambient_knudsen is not None and self.ambient_knudsen <= self.knudsen_limit:
      raise ValueError('Use a density window only for vacuum or a rarefied ambient')
    ####
    if self.extent.free_density_ratio == ratio:
      return self
    ####
    spec = self.model_dump()
    spec['case_id'] += f'-rho{ratio}'
    spec['extent']['free_density_ratio'] = ratio
    return FullPlumeCase.model_validate(spec)
  ####

  def with_nozzle(
    self, *, family: str | None = None, area_ratio: float | None = None, throat_area_m2: float | None = None,
    exit_diameter_m: float | None = None, lip_angle_deg: float | None = None,
  ) -> FullPlumeCase:
    """Change circular nozzle dimensions, then re-evaluate the launch on the next solve.

    A single diameter preserves area ratio. A single ratio preserves
    throat area. Throat and diameter together set the ratio. A changed
    ratio preserves an existing contour's normalized shape and slope.
    A new wall family starts from its atlas template.
    """
    if all(x is None for x in (family, area_ratio, throat_area_m2, lip_angle_deg)):
      return self if exit_diameter_m is None else self.with_exit_diameter(exit_diameter_m)
    ####
    for name, value in (('throat area', throat_area_m2), ('exit diameter', exit_diameter_m), ('area ratio', area_ratio)):
      if value is not None and (not isfinite(value) or value <= 0):
        raise ValueError(f'The {name} must be finite and positive')
      ####
    ####
    if lip_angle_deg is not None and not 0. <= lip_angle_deg < 90.:
      raise ValueError('Lip angle must be in [0, 90) degrees')
    ####
    throat = self.geometry.throat
    area = throat.area_m2 if throat_area_m2 is None else throat_area_m2
    ratio = self.geometry.area_ratio if area_ratio is None else area_ratio
    if exit_diameter_m is not None:
      exit_area = pi*(exit_diameter_m/2.)**2
      if throat_area_m2 is None:
        area = exit_area/ratio
      elif area_ratio is None:
        measured = exit_area/area
        ratio = 1. if isclose(measured, 1., rel_tol=2.e-15) else measured
      elif not isclose(exit_area, ratio*area, rel_tol=1.e-9, abs_tol=0.):
        raise ValueError('Exit diameter, throat area and area ratio disagree')
      ####
    ####
    if not isfinite(area) or area <= 0 or not isfinite(ratio) or ratio < 1.:
      raise ValueError('Exit area must be at least the throat area')
    ####
    shape = self.family if family is None else family
    if family is None and ratio == 1.:
      shape = 'round'
    elif family is None and self.family == 'round' and lip_angle_deg:
      shape = 'cone'
    ####
    if shape == 'round' and lip_angle_deg:
      raise ValueError('A parallel or converging exit has zero lip angle')
    ####
    if shape == 'cone' and lip_angle_deg == 0.:
      raise ValueError('A cone requires a positive lip angle')
    ####
    suffix = f'-{shape}-A{area}-AR{ratio}'
    if lip_angle_deg is not None:
      suffix += f'-lip{lip_angle_deg}'
    ####
    tag = self.geometry.geometry_id+suffix
    new_throat = ThroatConfiguration(area_m2=area, shape=throat.shape)
    geometry, wall = study_nozzle(shape, new_throat, tag, ratio, 15.)
    if wall is not None:
      old = self.contour
      if old is not None and shape == self.family and (lip_angle_deg is None or self.lip_slope > 0.):
        # A uniform factor on both axial and radial differences
        # preserves the derivative at each control point.
        a = new_throat.equivalent_radius_m
        scale = (geometry.exit_radius_m-a)/(old.exit_radius_m-old.throat_radius_m)
        wall = AxisymmetricNozzleContour(
          geometry_id=tag,
          x_stations_m=tuple(scale*x for x in old.x_stations_m),
          wall_radii_m=tuple(a+scale*(r-old.throat_radius_m) for r in old.wall_radii_m),
        )
      ####
      if lip_angle_deg == 0.:
        # A short cylindrical terminal segment sets zero slope at a bell lip.
        wall = AxisymmetricNozzleContour(
          geometry_id=tag, x_stations_m=wall.x_stations_m,
          wall_radii_m=(*wall.wall_radii_m[:-2], wall.exit_radius_m, wall.exit_radius_m),
        )
      elif lip_angle_deg is not None:
        # The endpoint tangent of a Hermite wall differs from its
        # last secant. Dilation in x rescales the actual derivative.
        scale = wall.sample(wall.exit_station_m).wall_slope_dr_dx/tan(radians(lip_angle_deg))
        wall = AxisymmetricNozzleContour(
          geometry_id=tag, x_stations_m=tuple(scale*x for x in wall.x_stations_m), wall_radii_m=wall.wall_radii_m,
        )
      ####
    ####
    config = self.model_dump()
    config.update(case_id=self.case_id+suffix, family=shape, geometry=geometry, contour=wall)
    return FullPlumeCase.model_validate(config)
  ####

  def with_exit_diameter(self, diameter_m: float) -> FullPlumeCase:
    """Resize the entire nozzle. Recompute the discharge and regime on the next solve.

    Preserve the reservoir, ambient, area ratio, wall slopes and any
    absolute distance cutoffs. The original input remains unchanged.
    """
    if not isfinite(diameter_m) or diameter_m <= 0:
      raise ValueError('Exit diameter must be finite and positive')
    ####
    ratio = diameter_m/(2*self.geometry.exit_radius_m)
    area_factor = ratio*ratio
    if not isfinite(area_factor) or not 0 < self.geometry.exit_area_m2*area_factor < float('inf'):
      raise ValueError('Exit diameter gives an unrepresentable area')
    ####
    spec = self.model_dump()
    suffix = f'-D{diameter_m}m'
    spec['case_id'] += suffix
    geom = spec['geometry']
    geom['geometry_id'] += suffix
    geom['throat']['area_m2'] *= area_factor
    if 'exit_area_m2' in geom:
      geom['exit_area_m2'] *= area_factor
    ####
    contour = spec['contour']
    if contour is not None:
      contour['geometry_id'] += suffix
      for key in ('x_stations_m', 'wall_radii_m'):
        contour[key] = tuple(value*ratio for value in contour[key])
      ####
    ####
    return FullPlumeCase.model_validate(spec)
  ####

  @property
  def wind_speed(self) -> float:
    return hypot(*self.wind_mps)
  ####

  @property
  def crosswind_speed(self) -> float:
    """Magnitude perpendicular to the exit axis."""
    return hypot(*self.wind_mps[1:])
  ####

  @property
  def lip_slope(self) -> float:
    c = self.contour
    return c.sample(c.exit_station_m).wall_slope_dr_dx if c else 0.
  ####

  @property
  def ambient_knudsen(self) -> float | None:
    if self.ambient_pressure_Pa == 0:
      return None
    ####
    return self.knudsen(self.ambient_pressure_Pa, self.ambient_temperature_K, 2*self.geometry.exit_radius_m)
  ####

  def knudsen(self, pressure_Pa, temperature_K, length_m):
    """Hard-sphere screening estimate with a supplied effective collision diameter."""
    return Boltzmann*temperature_K/(sqrt(2)*pi*self.collision_diameter_m**2*pressure_Pa*length_m)
  ####
####


class ObliqueTurnCase(FullPlumeCase):
  """Opt into advection past zero axial velocity in an unobstructed transverse stream.

  The total momentum stays nonzero. Only the fully transferred jet may
  turn back. This is a free plume, with no vehicle, wall or recirculation.
  """

  oblique_turn: Literal['after-transfer']

  def _check_axial_wind(self) -> None:
    if self.wind_mps[0] >= 0. or not self.crosswind_speed or not self.mixing.crossflow_coefficient:
      raise ValueError('An oblique turn requires opposing air, transverse air and positive transverse entrainment')
    ####
    if isinstance(self.mixing, BendLimitedMixing):
      raise ValueError('An oblique turn cannot impose a minimum bend radius')
    ####
    if self.profile is None or not self.profile.local_limits:
      raise ValueError('An oblique turn requires local mixing limits on every ring')
    ####
    kn = self.ambient_knudsen
    if kn is None or kn > self.knudsen_limit:
      raise ValueError('An oblique turn requires a continuum atmosphere')
    ####
  ####

  @classmethod
  def from_still(cls, case: FullPlumeCase, speed_mps: float, *, crosswind_mps: tuple[float, float]) -> ObliqueTurnCase:
    if case.wind_speed or not isfinite(speed_mps) or speed_mps <= 0.:
      raise ValueError('Start in still air and supply a positive opposing speed')
    ####
    wind = (-float(speed_mps), *map(float, crosswind_mps))
    return cls.model_validate(dict(case.model_dump(), case_id=case.case_id+cls._suffix(wind),
                                   wind_mps=wind, oblique_turn='after-transfer'))
  ####

  @staticmethod
  def _suffix(wind: tuple[float, ...]) -> str:
    return '-turn-'+'-'.join(str(v) for v in wind)
  ####

  def still_case(self) -> FullPlumeCase:
    raw = self.model_dump(exclude={'oblique_turn'})
    raw['case_id'] = self.case_id.removesuffix(self._suffix(self.wind_mps))
    return FullPlumeCase.model_validate(dict(raw, wind_mps=(0., 0., 0.)))
  ####
####


@dataclass(frozen=True)
class Discharge:
  """Actual modeled exit and the ideal choked design point used for screening."""

  design: NozzleExitState | SonicExit
  branch: str
  pressure_Pa: float
  temperature_K: float
  density_kgpm3: float
  mach: float
  speed_mps: float
  mass_flow_kgps: float
  thrust_N: float
  energy_W: float
  lip_slope: float
  normal_shock_pressure_Pa: float | None

  @property
  def impulse_mps(self) -> float:
    return self.thrust_N/self.mass_flow_kgps
  ####

  @property
  def diameter_m(self) -> float:
    return 2*self.design.radius_m
  ####
####


def angular_rings(rings: int, lip: float):
  """Resolve the rapidly thinning outside of a free fan in launch area."""
  s = np.linspace(0., 1., rings+1)
  z = 1-(1-s*s)**4
  if np.min(np.diff(z)) <= 0:
    raise ValueError('Angular rings exceed the available exit-area precision')
  ####
  slope = lip*np.sqrt(.5*(z[1:]+z[:-1]))
  axial = 1/np.sqrt(1+slope*slope)
  return z, axial, slope*axial
####


def design_exit(case: FullPlumeCase) -> NozzleExitState | SonicExit:
  """Preserve the sonic throat mass flux under an assumed divergent lip profile."""
  g, geom = case.gas, case.geometry
  if isinstance(geom, ConvergentNozzle):
    temp = g.static_temperature_from_total(1., case.total_temperature_K)
    pressure = g.static_pressure_from_total(1., case.total_pressure_Pa)
    speed = g.sound_speed_mps(temp)
    density = g.density_from_pressure_temperature(pressure, temp)
    return SonicExit(gas=g, radius_m=geom.exit_radius_m, area_m2=geom.exit_area_m2,
                     total_temperature_K=case.total_temperature_K, total_pressure_Pa=case.total_pressure_Pa,
                     static_temperature_K=temp, static_pressure_Pa=pressure, density_kgpm3=density,
                     velocity_mps=speed, mass_flow_rate_kgps=density*speed*geom.exit_area_m2)
  ####
  if not case.lip_slope:
    return derive_nozzle_exit_from_geometry(
      geom, total_pressure_Pa=case.total_pressure_Pa, total_temperature_K=case.total_temperature_K, gas=g,
    )
  ####
  if isinstance(case.extent, AngularExtent):
    z, axial, _ = angular_rings(case.march.rings, case.lip_slope)
    area = np.diff(z)
  else:
    area, axial, _ = exit_rings(case.march.rings, case.lip_slope)
  ####
  projected = min(1., float(area @ axial))
  if isinstance(case.extent, AngularExtent):
    mach = solve_mach_from_area_ratio(geom.area_ratio*projected, g.gamma, rtol=1.e-13, atol=1.e-14)
  else:
    mach = solve_mach_from_area_ratio(geom.area_ratio*projected, g.gamma)
  ####
  if mach*min(axial) <= 1.001:
    raise ValueError('Projected exit is outside the axially supersonic launch range')
  ####
  mass = calc_mass_flow_rate(area_m2=geom.throat.area_m2, mach=1., total_pressure_Pa=case.total_pressure_Pa,
                             total_temperature_K=case.total_temperature_K, gamma=g.gamma,
                             specific_gas_constant_JpkgK=g.specific_gas_constant_JpkgK)
  equivalent = derive_uniform_nozzle_exit(NozzleExitInput(
    mach=mach, total_pressure_Pa=case.total_pressure_Pa, total_temperature_K=case.total_temperature_K,
    exit_radius_m=geom.exit_radius_m, flow_angle_rad=acos(projected), mass_flow_rate_kg_per_s=mass,
  ), g)
  return equivalent.model_copy(update={'source_kind': NozzleStateSourceKind.PROFILED_EXIT})
####


def choking_back_pressure_Pa(case: FullPlumeCase) -> float:
  """Highest back pressure for the choked mass flow in the discharge model.

  At incipient choking a divergent nozzle has the subsonic area–Mach
  solution downstream of the sonic throat. The internal-shock screen
  uses the full exit area even for a nonzero design lip angle.
  """
  if isinstance(case.geometry, ConvergentNozzle):
    mach = 1.
  else:
    mach = solve_mach_from_area_ratio(case.geometry.area_ratio, case.gas.gamma, MachBranch.SUBSONIC)
  ####
  return case.gas.static_pressure_from_total(mach, case.total_pressure_Pa)
####


def discharge(case: FullPlumeCase) -> Discharge:
  """Use back pressure to distinguish external waves, an internal shock and unchoked flow.

  The normal-shock-at-exit test uses a uniform axial nozzle of the actual
  area ratio. An internal shock fixes the choked mass flow, with an axial,
  pressure-matched subsonic exit from continuity and adiabatic energy.
  """
  e = design_exit(case)
  gas, pa = case.gas, case.ambient_pressure_Pa
  gamma, cp, gas_r = gas.gamma, gas.specific_heat_pressure_JpkgK, gas.specific_gas_constant_JpkgK
  t0, p0 = case.total_temperature_K, case.total_pressure_Pa
  ar = case.geometry.area_ratio
  mass = e.mass_flow_rate_kgps
  if isinstance(e, SonicExit):
    if pa <= e.static_pressure_Pa or isclose(pa, e.static_pressure_Pa, rel_tol=1.e-14):
      thrust = mass*e.velocity_mps+(e.static_pressure_Pa-pa)*e.area_m2
      return Discharge(e, 'sonic', e.static_pressure_Pa, e.static_temperature_K, e.density_kgpm3, 1.,
                       e.velocity_mps, mass, thrust, mass*cp*t0, 0., None)
    ####
    shock_pressure = None
    internal = False
  else:
    axial_mach = solve_mach_from_area_ratio(ar, gamma)
    jump = 1. + 2*gamma/(gamma+1)*(axial_mach**2-1)
    shock_pressure = gas.static_pressure_from_total(axial_mach, p0)*jump
    if pa < shock_pressure:
      if case.lip_slope and isinstance(case.extent, AngularExtent):
        z, axial, _ = angular_rings(case.march.rings, case.lip_slope)
        ring_mass = np.diff(z)*axial
        speed = e.velocity_mps*float(ring_mass@axial)/float(ring_mass.sum())
      else:
        speed = exit_momentum_speed(e, case.march.rings, case.lip_slope)
      ####
      thrust = mass*speed+(e.static_pressure_Pa-pa)*e.area_m2
      if not isfinite(thrust) or thrust <= 0:
        raise ValueError('No positive axial impulse for the selected discharge')
      ####
      return Discharge(e, 'supersonic', e.static_pressure_Pa, e.static_temperature_K, e.density_kgpm3, e.mach, e.velocity_mps,
                       mass, thrust, mass*cp*t0, case.lip_slope, shock_pressure)
    ####
    internal = pa <= choking_back_pressure_Pa(case)
  ####
  if internal:
    branch = 'internal-shock'
    k = mass*gas_r/(pa*e.area_m2)
    speed = 2*k*t0/(1+sqrt(1+2*k*k*t0/cp))
    temperature = t0-.5*speed**2/cp
    mach = speed/gas.sound_speed_mps(temperature)
  else:
    branch = 'unchoked'
    mach = sqrt(2*np.expm1(np.log(p0/pa)*(gamma-1)/gamma)/(gamma-1))
    temperature = gas.static_temperature_from_total(mach, t0)
    speed = gas.velocity_mps(mach, temperature)
    mass = pa*speed*e.area_m2/(gas_r*temperature)
  ####
  rho = gas.density_from_pressure_temperature(pa, temperature)
  if mach >= 1 or not isclose(rho*speed*e.area_m2, mass, rel_tol=1.e-8):
    raise ValueError('Inconsistent subsonic discharge')
  ####
  return Discharge(e, branch, pa, temperature, rho, mach, speed, mass, mass*speed, mass*cp*t0, 0., shock_pressure)
####
