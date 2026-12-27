"""Exploratory supersonic, axisymmetric shock trains in streamtube mass coordinates.

One finite-volume march from a circular exit. A cell boundary is a recorded
section of that march, never a new uniform nozzle or a copy of a polygon.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from io import BytesIO
from math import acos, hypot, isclose, isfinite, pi
from typing import NamedTuple

import numpy as np
from pydantic import ConfigDict, Field

from exhaust_plume.contracts.common_v1 import ApiModel
from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import NozzleExitState
from exhaust_plume.models.shock_cells import ExpansionRegime, classify_expansion_regime


class AnnularSettings(ApiModel):
  """Relaxation per radial acoustic transit is an explicit, uncalibrated input."""

  model_config = ConfigDict(allow_inf_nan=False, strict=True)
  radial_relaxation: float = Field(ge=0)
  rings: int = Field(default=32, ge=8)
  cfl: float = Field(default=.55, gt=0, le=.6)
  pressure_tolerance: float = Field(default=.01, gt=0, lt=1)
  persistence_cells: int = Field(default=2, ge=1)
  max_cells: int = Field(default=64, ge=1)
  max_steps: int = Field(default=50000, ge=1)
  max_axial_distance_m: float | None = Field(default=None, gt=0)
####


class SonicExit(ApiModel):
  """Choked circular opening. The supersonic nozzle contract excludes Mach 1."""

  model_config = ConfigDict(allow_inf_nan=False, strict=True)
  gas: CaloricallyPerfectGas
  radius_m: float = Field(gt=0)
  area_m2: float = Field(gt=0)
  total_temperature_K: float = Field(gt=0)
  total_pressure_Pa: float = Field(gt=0)
  static_temperature_K: float = Field(gt=0)
  static_pressure_Pa: float = Field(gt=0)
  density_kgpm3: float = Field(gt=0)
  velocity_mps: float = Field(gt=0)
  mass_flow_rate_kgps: float = Field(gt=0)
  mach: float = Field(default=1., ge=1., le=1.)

  @property
  def axial_velocity_mps(self) -> float:
    return self.velocity_mps
  ####
####


class AnnularStop(str, Enum):
  DECAY = 'pressure-oscillation-decayed'
  MATCHED = 'no-pressure-mismatch'
  SONIC = 'axial-sonic-limit'
  DOMAIN = 'spatial-domain-limit'
  CELLS = 'max-cell-limit'
  STEPS = 'step-limit'
  INVALID = 'nonphysical-state'
####


@dataclass(frozen=True)
class AnnularCell:
  """One complete radial oscillation. Shared indices identify identical states."""

  index: int
  start_station: int
  end_station: int
  start_x_m: float
  end_x_m: float
  length_m: float
  minimum_pressure_Pa: float
  maximum_pressure_Pa: float
  mean_pressure_Pa: float
  pressure_oscillation_ratio: float
  mean_pressure_residual: float
  peak_departure_ratio: float
  minimum_axial_mach: float
  outlet_supersonic_diameter_m: float
  inlet_total_pressure_Pa: float
  outlet_total_pressure_Pa: float
  outlet_mass_flow_kgps: float
  outlet_axial_thrust_N: float
  outlet_energy_flow_W: float
  weak_count: int
####


@dataclass(frozen=True)
class AnnularPoint:
  station_index: int
  ring_index: int
  cell_index: int | None
  static_pressure_Pa: float
  static_temperature_K: float
  density_kgpm3: float
  axial_velocity_mps: float
  radial_velocity_mps: float
  mach: float
####


@dataclass(frozen=True, eq=False)
class AnnularSections:
  """SI arrays indexed by [station, ring], ordered from axis to free surface."""

  x_m: np.ndarray
  outer_radius_m: np.ndarray
  static_pressure_Pa: np.ndarray
  static_temperature_K: np.ndarray
  density_kgpm3: np.ndarray
  axial_velocity_mps: np.ndarray
  radial_velocity_mps: np.ndarray
  mach: np.ndarray

  def __post_init__(self):
    for values in vars(self).values():
      values.flags.writeable = False
    ####
  ####
####


@dataclass(frozen=True, eq=False)
class AnnularFluxes:
  """Integrated mass, net axial momentum and total enthalpy flux at every disk."""

  mass_flow_kgps: np.ndarray
  axial_thrust_N: np.ndarray
  energy_flow_W: np.ndarray
  max_relative_errors: tuple[float, float, float]
####


@dataclass(frozen=True, eq=False)
class AnnularTrain:
  exit_state: NozzleExitState | SonicExit
  ambient_pressure_Pa: float
  settings: AnnularSettings
  sections: AnnularSections
  fluxes: AnnularFluxes
  cells: tuple[AnnularCell, ...]
  stop: AnnularStop
  exit_lip_slope: float = 0.
  rejected_steps: int = 0

  @property
  def shock_train_end_x_m(self) -> float | None:
    if self.stop == AnnularStop.MATCHED:
      return 0.
    ####
    return self.cells[-1].end_x_m if self.stop == AnnularStop.DECAY else None
  ####

  def sample(self, x_m: float, r_m: float) -> AnnularPoint | None:
    """Nearest axial station, downstream on ties. The inner ring owns its outer wall."""
    if not isfinite(x_m) or not isfinite(r_m):
      raise ValueError('Point coordinates must be finite')
    ####
    s = self.sections
    if r_m < 0 or x_m < 0 or x_m > s.x_m[-1]:
      return None
    ####
    i = int(np.searchsorted(s.x_m, x_m))
    if i and x_m < (s.x_m[i-1] + s.x_m[i])/2:
      i -= 1
    ####
    j = int(np.searchsorted(s.outer_radius_m[i], r_m))
    if j == self.settings.rings:
      return None
    ####
    cell = next((c.index for c in reversed(self.cells) if c.start_x_m <= x_m <= c.end_x_m), None)
    return AnnularPoint(
      i, j, cell, float(s.static_pressure_Pa[i, j]), float(s.static_temperature_K[i, j]),
      float(s.density_kgpm3[i, j]), float(s.axial_velocity_mps[i, j]),
      float(s.radial_velocity_mps[i, j]), float(s.mach[i, j]),
    )
  ####

  def sample_xyz(self, x_m: float, y_m: float, z_m: float) -> AnnularPoint | None:
    return self.sample(x_m, hypot(y_m, z_m))
  ####
####


def _areas(s: AnnularSections, rows: slice = slice(None)) -> np.ndarray:
  return pi * np.diff(s.outer_radius_m[rows]**2, axis=1, prepend=0.)
####


def exit_rings(rings: int, lip_slope: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
  """Area weights and unit-speed components for dr/dx = lip_slope * r/R.

  Sample at each annulus's midpoint in squared radius. The projected area
  and flux checks use the same quadrature as the physical launch.
  """
  if not isfinite(lip_slope) or lip_slope < 0:
    raise ValueError('Require a finite, nonnegative exit lip slope')
  ####
  edges = np.linspace(0., 1., rings+1)**2
  slope = lip_slope*np.sqrt(.5*(edges[1:]+edges[:-1]))
  axial = 1/np.sqrt(1+slope*slope)
  return np.diff(edges), axial, slope*axial
####


def exit_momentum_speed(e: NozzleExitState | SonicExit, rings: int, lip_slope: float) -> float:
  """Return the mass-weighted axial speed, including nonuniform discharge angle."""
  if lip_slope == 0:
    return e.axial_velocity_mps
  ####
  area, axial, _ = exit_rings(rings, lip_slope)
  return e.velocity_mps*float(area @ (axial*axial))/float(area @ axial)
####


def audit_annular_fluxes(s: AnnularSections, exit_state: NozzleExitState | SonicExit, ambient_pressure_Pa: float,
                         *, exit_lip_slope: float = 0.) -> AnnularFluxes:
  """Reintegrate dimensional primitives and actual ring areas against the nozzle.

  The ambient pressure on the moving outer contact accounts for its axial
  force. Radial kinetic energy is required even at a nominal wave extremum.
  """
  area = _areas(s)
  if np.any(area <= 0) or np.any(np.diff(s.x_m) <= 0):
    raise ValueError('Non-forward station or crossed streamtubes')
  ####
  u, v = s.axial_velocity_mps, s.radial_velocity_mps
  cp = exit_state.gas.specific_heat_pressure_JpkgK
  mass = s.density_kgpm3 * u * area
  thrust = mass*u + (s.static_pressure_Pa-ambient_pressure_Pa)*area
  power = mass*(cp*s.static_temperature_K + .5*(u*u + v*v))
  values = tuple(np.sum(field, axis=1) for field in (mass, thrust, power))
  m = exit_state.mass_flow_rate_kgps
  speed = exit_momentum_speed(exit_state, area.shape[1], exit_lip_slope)
  reference = (
    m, m*speed + (exit_state.static_pressure_Pa-ambient_pressure_Pa)*exit_state.area_m2,
    m*cp*exit_state.total_temperature_K,
  )
  errors = []
  for measured, expected in zip(values, reference, strict=True):
    if not isfinite(expected) or expected <= 0 or not np.all(np.isfinite(measured)):
      raise ValueError('Invalid reference or reconstructed section flux')
    ####
    errors.append(float(np.max(abs(measured/expected - 1))))
    measured.flags.writeable = False
  ####
  return AnnularFluxes(values[0], values[1], values[2], (errors[0], errors[1], errors[2]))
####


class _StopMarch(Exception):
  def __init__(self, reason: AnnularStop):
    self.reason = reason
  ####
####


@dataclass(frozen=True)
class _Section:
  radius: np.ndarray
  u: np.ndarray
  v: np.ndarray
  pressure: np.ndarray
  beta: np.ndarray
  slope: np.ndarray
####


def _recover(state: np.ndarray, dm: np.ndarray, pa: float, gamma: float, h0: float) -> _Section:
  """Invert specific section fluxes using the positive, axially supersonic branch."""
  area, impulse, v = state
  q = (gamma-1)/gamma
  k = impulse + pa*area
  disc = k*k - 4*(1-q/2)*q*(h0-.5*v*v)
  if np.min(area) <= 0 or np.min(k) <= 0 or np.max(v*v) >= 2*h0:
    raise _StopMarch(AnnularStop.INVALID)
  ####
  if np.min(disc) <= 0:
    raise _StopMarch(AnnularStop.SONIC)
  ####
  u = (k + np.sqrt(disc))/(2-q)
  p = (k-u)/area
  if np.min(p) <= 0 or not np.isfinite(p).all():
    raise _StopMarch(AnnularStop.INVALID)
  ####
  slope = v/u
  axial_mach2 = u/(gamma*p*area)
  if np.min(axial_mach2) <= 1.001**2:
    raise _StopMarch(AnnularStop.SONIC)
  ####
  return _Section(np.sqrt(np.cumsum(dm*area)), u, v, p, np.sqrt(axial_mach2*(1+slope*slope)-1), slope)
####


def _faces(s: _Section, impedance: np.ndarray, pa: float) -> tuple[np.ndarray, np.ndarray]:
  """Limited linear reconstruction and acoustic interface pressure and slope."""
  f = np.array((s.pressure, s.slope))
  delta = np.diff(f)
  left, right = delta[:, :-1], delta[:, 1:]
  change = np.zeros_like(f)
  # Generalized minmod, with even pressure and odd slope at the axis.
  center = .5*(left + right)
  change[:, 1:-1] = .5*np.where(
    left*right > 0, np.sign(center)*np.minimum(abs(center), 1.5*np.minimum(abs(left), abs(right))), 0.,
  )
  change[1, 0] = .5*delta[1, 0]
  dp = pa-s.pressure[-1]
  if delta[0, -1]*dp > 0:
    change[0, -1] = .5*np.sign(dp)*min(abs(delta[0, -1]), 2*abs(dp))
  ####
  pl, sl = (f+change)[:, :-1]
  pr, sr = (f-change)[:, 1:]
  zl, zr = impedance[:-1], impedance[1:]
  pressure, slope = np.empty_like(f)
  pressure[:-1] = (zr*pl + zl*pr + zr*zl*(sl-sr))/(zl+zr)
  slope[:-1] = (zl*sl + zr*sr + pl-pr)/(zl+zr)
  pressure[-1] = pa
  slope[-1] = s.slope[-1] - dp/impedance[-1]
  if np.min(pressure) <= 0:
    raise _StopMarch(AnnularStop.INVALID)
  ####
  return pressure, slope
####


def _rhs(state: np.ndarray, s: _Section, dm: np.ndarray, pa: float, gamma: float,
         options: AnnularSettings) -> tuple[np.ndarray, float]:
  """March in x at fixed mass fraction. Each internal face flux cancels exactly."""
  a, r = state[0], s.radius
  p, slope = _faces(s, s.u/(a*s.beta), pa)
  # Face 0 at the axis has zero circumference. At the slipline p=pa, so
  # the sum of impulse flux differences is zero even as the area changes.
  d_area = 2*r*slope
  d_impulse = d_area*(p-pa)
  d_v = 2*r*(s.pressure-p)
  d_area[1:] -= d_area[:-1].copy()
  d_impulse[1:] -= d_impulse[:-1].copy()
  d_v[1:] -= 2*r[:-1]*(s.pressure[1:]-p[:-1])
  dt = options.cfl*float(np.min(dm*a/(2*r)*(s.beta-abs(s.slope))/(1+s.slope**2)))
  if options.radial_relaxation:
    # Relax transverse motion into heat at fixed total enthalpy. This
    # source contributes neither axial force nor mass across the contact.
    rate = options.radial_relaxation*np.sqrt(gamma*s.pressure*a/s.u)/r[-1]
    d_v -= rate*dm*s.v
    dt = min(dt, options.cfl/float(np.max(rate)))
  ####
  return np.array([d_area, d_impulse, d_v])/dm, dt
####


# The study changes throat area at fixed Mach, gamma and pressure ratio.
# Only share dimensionless marches on exactly identical inputs. SI fields
# and the independent flux audit are rebuilt for every physical nozzle.
# Keep the seven standard trials together across identical launches
# at different throat scales. The returned sections are immutable.
@lru_cache(maxsize=7)
def _march(gamma: float, mach: float, ratio: float, xmax: float, lip_slope: float, **settings) -> tuple[np.ndarray, np.ndarray, list[int], AnnularStop, int]:
  """Nondimensionalize with nozzle radius, density and speed. Integrate with SSP RK2."""
  options = AnnularSettings(**settings)
  return _advance(*_launch(options, gamma, mach, ratio, xmax, lip_slope))
####


class _InitialSection(NamedTuple):
  """Nondimensional data for one RK2 launch, with or without an entrance."""

  options: AnnularSettings
  state: np.ndarray
  dm: np.ndarray
  pa: float
  gamma: float
  h0: float
  impulse: float
  start: float
  xmax: float
  phase: int
  departure: float
####


def _launch(options: AnnularSettings, gamma: float, mach: float, ratio: float, xmax: float, lip_slope: float) -> _InitialSection:
  pe = 1/(gamma*mach**2)
  pa = pe/ratio
  h0 = .5 + 1/((gamma-1)*mach**2)
  area, u0, v0 = exit_rings(options.rings, lip_slope)
  # dm is in units of rho_e V_e A_e, not the projected mass flow.
  dm = area*u0
  impulse = (float(dm @ u0) if lip_slope else 1.) + pe - pa
  state = np.array([1/u0, u0 + (pe-pa)/u0 if lip_slope else np.full_like(dm, impulse), v0])
  phase = 1 if pe > pa or lip_slope else -1
  return _InitialSection(options, state, dm, pa, gamma, h0, impulse, 0., xmax, phase, abs(ratio-1))
####


def _advance(options: AnnularSettings, state: np.ndarray, dm: np.ndarray, pa: float, gamma: float,
             h0: float, impulse: float, start: float, xmax: float, phase: int, departure: float,
             *, initial_moment: float = 0., initial_weak: int = 0,
             ) -> tuple[np.ndarray, np.ndarray, list[int], AnnularStop, int]:
  """Advance a strictly supersonic section in the original mass coordinates."""
  x = []
  # Copy each accepted row immediately. Retaining the speed views
  # would also hold every full Runge-Kutta state until the last row.
  # The cached history shares one immutable, contiguous byte buffer.
  history = BytesIO()

  def record(station: float, s: _Section, complete: bool):
    x.append(station)
    for field in (s.radius, s.u, s.v, s.pressure):
      history.write(np.ascontiguousarray(field, dtype=np.float64).data)
    ####
  ####

  boundaries, stop, rejected = _integrate(options, state, dm, pa, gamma, h0, impulse, start, xmax, phase, departure, record,
                                           initial_moment=initial_moment, initial_weak=initial_weak)
  stations = np.asarray(x)
  data = np.frombuffer(history.getvalue(), dtype=np.float64).reshape(len(x), 4, options.rings)
  stations.flags.writeable = data.flags.writeable = False
  return stations, data, boundaries, stop, rejected
####


def _integrate(options: AnnularSettings, state: np.ndarray, dm: np.ndarray, pa: float, gamma: float,
               h0: float, impulse: float, start: float, xmax: float, phase: int, departure: float,
               record: Callable[[float, _Section, bool], None], *, initial_moment: float = 0.,
               initial_weak: int = 0) -> tuple[list[int], AnnularStop, int]:
  """Same RK2 march for a retained field and a bounded-memory verification.

  Emit only accepted disks. A completed cycle shares its last disk with
  its successor, without another step or a reset at the handoff.
  """
  position = start
  boundaries = [0]
  started = False
  count = initial_weak
  moment = initial_moment
  stop = AnnularStop.STEPS
  rejected = 0
  if impulse <= 0.:
    raise ValueError('The nozzle has no positive net axial thrust at this pressure')
  ####
  try:
    section = _recover(state, dm, pa, gamma, h0)
    record(position, section, False)
    started = True
    for step_index in range(1, options.max_steps+1):
      first, step = _rhs(state, section, dm, pa, gamma, options)
      step = min(step, xmax-position)
      if position+step <= position or not isfinite(step):
        raise _StopMarch(AnnularStop.INVALID)
      ####
      # A strong compression can exhaust the available annulus area
      # within the acoustic CFL distance. Retry both RK stages from the
      # unchanged section. Never floor pressure, area or Mach to continue.
      for retry in range(13):
        try:
          trial = state + step*first
          predictor = _recover(trial, dm, pa, gamma, h0)
          second, _ = _rhs(trial, predictor, dm, pa, gamma, options)
          candidate = .5*(state + trial + step*second)
          section = _recover(candidate, dm, pa, gamma, h0)
        except _StopMarch:
          rejected += 1
          if retry == 12 or position+step/2 <= position:
            raise
          ####
          step *= .5
          continue
        ####
        state = candidate
        break
      ####
      if abs(float(state[1] @ dm) - impulse) > 1.e-10*impulse:
        raise ValueError('Axial impulse failed to telescope')
      ####
      position = min(xmax, position+step)
      # Start at an extremum. A full cell returns to that sense of
      # motion after a reversal. No prescribed wavelength or copied state.
      previous = moment
      moment = phase*float((section.v * section.radius) @ dm)
      peak = float(np.max(abs(section.pressure/pa-1)))
      departure = max(departure, peak)
      complete = previous < 0 <= moment
      record(position, section, complete)
      if complete:
        # Verify the just-completed section before continuing. Recover
        # density from pressure and available enthalpy, without using a.
        area = np.diff(section.radius**2, prepend=0.)
        thermal = h0 - .5*(section.u**2 + section.v**2)
        mass = gamma/(gamma-1)*section.pressure*section.u*area/thermal
        force = mass @ section.u + (section.pressure-pa) @ area
        if np.max(abs(mass/dm - 1)) > 1.e-7 or abs(force/impulse - 1) > 1.e-7:
          raise ValueError('Interface flux mismatch before cell handoff')
        ####
        boundaries.append(step_index)
        count = count+1 if departure <= options.pressure_tolerance else 0
        departure = peak
        if count >= options.persistence_cells:
          stop = AnnularStop.DECAY
          break
        ####
        if len(boundaries)-1 >= options.max_cells:
          stop = AnnularStop.CELLS
          break
        ####
      ####
      if position >= xmax:
        stop = AnnularStop.DOMAIN
        break
      ####
    ####
  except _StopMarch as exc:
    if not started:
      raise ValueError('No axially supersonic initial section') from exc
    ####
    stop = exc.reason
  ####
  return boundaries, stop, rejected
####


def _total_pressure(s: AnnularSections, gamma: float, rows: slice = slice(None), *, area: np.ndarray | None = None) -> np.ndarray:
  """Mass-weighted total pressure at the selected transverse disks."""
  if area is None:
    area = _areas(s, rows)
  ####
  p = s.static_pressure_Pa[rows]
  mass = s.density_kgpm3[rows] * s.axial_velocity_mps[rows] * area
  p0 = p*(1 + .5*(gamma-1)*s.mach[rows]**2)**(gamma/(gamma-1))
  return (mass*p0).sum(axis=1)/mass.sum(axis=1)
####


def _cells(s: AnnularSections, fluxes: AnnularFluxes, boundaries: list[int],
           gamma: float, pa: float, tol: float) -> tuple[AnnularCell, ...]:
  area = _areas(s)
  p = s.static_pressure_Pa
  area_mean = (area*p).sum(axis=1)/area.sum(axis=1)
  total = _total_pressure(s, gamma, area=area)
  axial_mach = s.axial_velocity_mps/np.sqrt(gamma*p/s.density_kgpm3)
  cells = []
  count = 0
  for i, (a, b) in enumerate(zip(boundaries, boundaries[1:]), 1):
    x0, x1 = float(s.x_m[a]), float(s.x_m[b])
    lo, hi = float(p[a:b+1].min()), float(p[a:b+1].max())
    departure = max(abs(lo/pa-1), abs(hi/pa-1))
    mean = .5*float(np.diff(s.x_m[a:b+1]) @ (area_mean[a:b]+area_mean[a+1:b+1]))/(x1-x0)
    count = count+1 if departure <= tol else 0
    cells.append(AnnularCell(
      i, a, b, x0, x1, x1-x0, lo, hi, mean, .5*(hi-lo)/pa, (mean-pa)/pa, departure,
      float(axial_mach[a:b+1].min()), float(2*s.outer_radius_m[b, -1]), float(total[a]), float(total[b]),
      float(fluxes.mass_flow_kgps[b]), float(fluxes.axial_thrust_N[b]), float(fluxes.energy_flow_W[b]), count,
    ))
  ####
  return tuple(cells)
####


@dataclass(frozen=True, eq=False)
class _AnnularMarch:
  """Dimensionless history. Each interval ends on a shared cap or the last retained disk."""

  exit_state: NozzleExitState | SonicExit
  ambient_pressure_Pa: float
  settings: AnnularSettings
  lip_slope: float
  x: np.ndarray
  radii: np.ndarray
  u: np.ndarray
  v: np.ndarray
  pressure: np.ndarray
  boundaries: list[int]
  stop: AnnularStop
  rejected: int
  entrance: AnnularSections | None = None

  def dimensional(self) -> AnnularTrain:
    """Reconstruct the full train for the selected primary grid."""
    return _dimensional_train(self.exit_state, self.ambient_pressure_Pa, self.settings, self.x, self.radii,
                              self.u, self.v, self.pressure, self.boundaries, self.stop, self.lip_slope, self.rejected,
                              entrance=self.entrance)
  ####

  def audited_intervals(self):
    """Reconstruct the same dimensional fields one interval at a time on verification grids."""
    end = len(self.x)-1
    intervals = [(a, b, True) for a, b in zip(self.boundaries, self.boundaries[1:])]
    if not intervals or self.boundaries[-1] < end:
      # A stopped march can include an incomplete cycle, or just the exit.
      intervals.append((self.boundaries[-1], end, False))
    ####
    for a, b, complete in intervals:
      rows = slice(a, b+1)
      yield _audited_sections(self.exit_state, self.ambient_pressure_Pa, self.settings, self.x[rows], self.radii[rows],
                              self.u[rows], self.v[rows], self.pressure[rows], [0, b-a] if complete else [0], self.lip_slope,
                              entrance=self.entrance if a == 0 else None)
    ####
  ####
####


def _matched_exit(e: NozzleExitState, ambient_pressure_Pa: float, settings: AnnularSettings,
                  pressure_match_rtol: float, exit_lip_slope: float) -> bool:
  """Validate the launch before either retaining or streaming its sections."""
  gas = e.gas
  if not isfinite(pressure_match_rtol) or pressure_match_rtol <= 0:
    raise ValueError('Pressure match tolerance must be positive and finite')
  ####
  regime = classify_expansion_regime(e, ambient_pressure_Pa, pressure_match_rtol=pressure_match_rtol)
  area, axial, _ = exit_rings(settings.rings, exit_lip_slope)
  projection = min(1., float(area @ axial)) if exit_lip_slope else 1.
  if regime == ExpansionRegime.INVALID_EXIT_STATE or not isclose(e.flow_angle_rad, acos(projection), abs_tol=1.e-12):
    raise ValueError('Require a consistent discharge profile and positive finite ambient pressure')
  ####
  if e.mach * float(axial.min()) <= 1.001:
    raise ValueError('No axially supersonic initial section')
  ####
  if not all(isclose(a, b, rel_tol=1.e-9) for a, b in (
    (e.axial_velocity_mps, e.velocity_mps*projection), (e.mass_flow_rate_kgps, e.density_kgpm3*e.axial_velocity_mps*e.area_m2),
    (e.static_temperature_K, gas.static_temperature_from_total(e.mach, e.total_temperature_K)),
    (e.density_kgpm3, gas.density_from_pressure_temperature(e.static_pressure_Pa, e.static_temperature_K)),
    (e.total_pressure_Pa, gas.total_pressure_from_static(e.mach, e.static_pressure_Pa)),
  )):
    raise ValueError('Inconsistent nozzle state or mass flow')
  ####
  return regime == ExpansionRegime.MATCHED and not exit_lip_slope
####


def annular_march(exit_state: NozzleExitState, ambient_pressure_Pa: float, settings: AnnularSettings,
                  *, pressure_match_rtol: float, exit_lip_slope: float) -> _AnnularMarch:
  """Apply identical exit, regime and marching checks before choosing how to audit the result."""
  e = exit_state
  gas = e.gas
  if _matched_exit(e, ambient_pressure_Pa, settings, pressure_match_rtol, exit_lip_slope):
    x = np.zeros(1)
    radii = np.linspace(0., 1., settings.rings+1)[None, 1:]
    u, v = np.ones_like(radii), np.zeros_like(radii)
    pressure = np.full_like(radii, 1/(gas.gamma*e.mach**2))
    boundaries, stop, rejected = [0], AnnularStop.MATCHED, 0
  else:
    distance = settings.max_axial_distance_m
    xmax = np.inf if distance is None else distance/e.radius_m
    # A single 512-ring run can exceed a gigabyte. Keep its audited
    # summary in the verification cache, but release the full history.
    integrate = _march if settings.rings <= 256 else _march.__wrapped__
    with np.errstate(divide='raise', invalid='raise', over='raise'):
      x, data, boundaries, stop, rejected = integrate(
        gas.gamma, e.mach, e.static_pressure_Pa/ambient_pressure_Pa, xmax, exit_lip_slope, **settings.model_dump(),
      )
    ####
    radii, u, v, pressure = data.transpose(1, 0, 2)
  ####
  return _AnnularMarch(e, ambient_pressure_Pa, settings, exit_lip_slope, x, radii, u, v, pressure, boundaries, stop, rejected)
####


def solve_annular_train(exit_state: NozzleExitState, ambient_pressure_Pa: float, settings: AnnularSettings,
                        *, pressure_match_rtol: float = 1.e-4, exit_lip_slope: float = 0.) -> AnnularTrain:
  """March an axial exit or an explicitly specified linear discharge slope.

  For a profiled exit, flow_angle_rad is the angle with cosine equal to
  the area-mean axial speed fraction. It is not the lip angle.
  """
  m = annular_march(exit_state, ambient_pressure_Pa, settings, pressure_match_rtol=pressure_match_rtol, exit_lip_slope=exit_lip_slope)
  return m.dimensional()
####


def _audited_sections(
  e: NozzleExitState | SonicExit, ambient_pressure_Pa: float, settings: AnnularSettings,
  x: np.ndarray, radii: np.ndarray, u: np.ndarray, v: np.ndarray, pressure: np.ndarray, boundaries: list[int],
  exit_lip_slope: float, *, entrance: AnnularSections | None = None,
  entrance_boundaries: tuple[int, ...] = (),
) -> tuple[AnnularSections, AnnularFluxes, tuple[AnnularCell, ...]]:
  """Restore SI sections and audit every disk, including any launch interval."""
  gas = e.gas
  scale = e.velocity_mps if exit_lip_slope else e.axial_velocity_mps
  u = u*scale
  v = v*scale
  p = pressure*(e.density_kgpm3*scale**2)
  temperature = e.total_temperature_K - .5*(u*u+v*v)/gas.specific_heat_pressure_JpkgK
  rho = p/(gas.specific_gas_constant_JpkgK*temperature)
  mach = np.hypot(u, v)/np.sqrt(gas.gamma*p/rho)
  sections = AnnularSections(x*e.radius_m, radii*e.radius_m, p, temperature, rho, u, v, mach)
  if entrance is not None:
    # Recover the junction from its specific fluxes. The two descriptions
    # must agree before sharing this station, including all ring interfaces.
    joined = {}
    for name, field in vars(sections).items():
      prefix = getattr(entrance, name)
      if not np.allclose(field[0], prefix[-1], rtol=2.e-9, atol=1.e-13):
        raise ValueError('Entrance and supersonic march disagree at the interface')
      ####
      joined[name] = np.concatenate((prefix, field[1:]))
    ####
    sections = AnnularSections(**joined)
    boundaries = [0, *entrance_boundaries, *(i+len(entrance.x_m)-1 for i in boundaries[1:])]
  ####
  fluxes = audit_annular_fluxes(sections, e, ambient_pressure_Pa, exit_lip_slope=exit_lip_slope)
  if max(fluxes.max_relative_errors) > 1.e-7:
    raise ValueError('Conservation audit failed on the reconstructed annular flow')
  ####
  cells = _cells(sections, fluxes, boundaries, gas.gamma, ambient_pressure_Pa, settings.pressure_tolerance) if len(boundaries) > 1 else ()
  return sections, fluxes, cells
####


def _dimensional_train(
  e: NozzleExitState | SonicExit, ambient_pressure_Pa: float, settings: AnnularSettings,
  x: np.ndarray, radii: np.ndarray, u: np.ndarray, v: np.ndarray, pressure: np.ndarray, boundaries: list[int],
  stop: AnnularStop, exit_lip_slope: float, rejected: int, *, entrance: AnnularSections | None = None,
) -> AnnularTrain:
  sections, fluxes, cells = _audited_sections(e, ambient_pressure_Pa, settings, x, radii, u, v, pressure,
                                             boundaries, exit_lip_slope, entrance=entrance)
  if stop == AnnularStop.DECAY and cells[-1].weak_count < settings.persistence_cells:
    raise ValueError('Reconstructed pressures disagree with the decay criterion')
  ####
  return AnnularTrain(e, ambient_pressure_Pa, settings, sections, fluxes, cells, stop, exit_lip_slope, rejected)
####


def continue_sonic_expansion(
  e: SonicExit, ambient_pressure_Pa: float, settings: AnnularSettings, entrance: AnnularSections,
) -> AnnularTrain:
  """Reconstruct all sections of the conditional sonic train, including its entrance."""
  run = sonic_march(e, ambient_pressure_Pa, settings, entrance)
  return run if isinstance(run, AnnularTrain) else run.dimensional()
####


def _check_sonic_exit(e: SonicExit, pa_si: float) -> None:
  """Validate the actual face before either choked-jet entrance calculation."""
  if not (isfinite(pa_si) and 0. < pa_si < e.static_pressure_Pa):
    raise ValueError('Sonic continuation requires a positive, lower ambient pressure')
  ####
  if not all(isclose(left, right, rel_tol=1.e-9) for left, right in (
    (e.mach, 1.), (e.area_m2, pi*e.radius_m**2), (e.mass_flow_rate_kgps, e.density_kgpm3*e.area_m2*e.velocity_mps),
    (e.velocity_mps, e.gas.sound_speed_mps(e.static_temperature_K)),
    (e.static_temperature_K, e.gas.static_temperature_from_total(1., e.total_temperature_K)),
    (e.density_kgpm3, e.gas.density_from_pressure_temperature(e.static_pressure_Pa, e.static_temperature_K)),
    (e.static_pressure_Pa, e.gas.static_pressure_from_total(1., e.total_pressure_Pa)),
  )):
    raise ValueError('Inconsistent choked nozzle conditions')
  ####
####


def _sonic_launch(
  e: SonicExit, ambient_pressure_Pa: float, settings: AnnularSettings, entrance: AnnularSections,
) -> _InitialSection | AnnularTrain:
  """Continue a conservative, isentropic opening from its last supersonic section.

  The short launch is part of the first cycle. Keep the original exit as
  the unit of length, mass and impulse and retain its pressure departure.
  """
  g, pa_si = e.gas.gamma, ambient_pressure_Pa
  _check_sonic_exit(e, pa_si)
  count = len(entrance.x_m)
  if count < 2 or entrance.x_m[0] != 0 or entrance.outer_radius_m.shape != (count, settings.rings):
    raise ValueError('Expected an expansion from the nozzle on the requested rings')
  ####
  dm, _, _ = exit_rings(settings.rings, 0.)
  u, v = entrance.axial_velocity_mps/e.velocity_mps, entrance.radial_velocity_mps/e.velocity_mps
  rho, pressure = entrance.density_kgpm3/e.density_kgpm3, entrance.static_pressure_Pa/e.static_pressure_Pa
  mass = _areas(entrance)*rho*u/e.area_m2
  temperature = entrance.static_temperature_K/e.static_temperature_K
  if (not np.allclose(mass, dm[None, :], rtol=1.e-9, atol=0.)
      or not np.allclose(pressure, rho**g, rtol=1.e-9, atol=0.)
      or not np.allclose(temperature, rho**(g-1), rtol=1.e-9, atol=0.)
      or not np.allclose(temperature+.5*(g-1)*(u*u+v*v), .5*(g+1), rtol=1.e-9, atol=0.)
      or not np.allclose(entrance.mach, np.hypot(u, v)/np.sqrt(temperature), rtol=1.e-9, atol=0.)
      or not np.allclose(u[0], 1., rtol=1.e-9, atol=0.) or np.max(abs(v[0])) > 1.e-9
      or np.any(v < 0.) or np.any(np.diff(pressure, axis=0) >= 0.) or np.min(entrance.static_pressure_Pa) <= pa_si):
    raise ValueError('Inconsistent sonic expansion states or streamtube mass fractions')
  ####
  fluxes = audit_annular_fluxes(entrance, e, pa_si)
  if max(fluxes.max_relative_errors) > 1.e-9:
    raise ValueError('Sonic expansion fails the nozzle flux audit')
  ####
  limit = settings.max_axial_distance_m
  remaining = settings.max_steps - (count-1)
  if remaining <= 0 or (limit is not None and limit <= entrance.x_m[-1]):
    end = min(count, settings.max_steps+1)
    stop = AnnularStop.STEPS
    if limit is not None and limit <= entrance.x_m[end-1]:
      end = int(np.searchsorted(entrance.x_m, limit, side='right'))
      stop = AnnularStop.DOMAIN
    ####
    prefix = AnnularSections(**{k: a[:end] for k, a in vars(entrance).items()})
    return AnnularTrain(e, pa_si, settings, prefix, audit_annular_fluxes(prefix, e, pa_si), (), stop)
  ####
  ratio = e.static_pressure_Pa/pa_si
  pa = 1/(g*ratio)
  impulse = 1.+1/g-pa
  h0 = .5+1/(g-1)
  a = 1./(rho[-1]*u[-1])
  state = np.array([a, u[-1]+(pressure[-1]/g-pa)*a, v[-1]])
  start = float(entrance.x_m[-1]/e.radius_m)
  xmax = np.inf if limit is None else limit/e.radius_m
  return _InitialSection(settings.model_copy(update={'max_steps': remaining}), state, dm, pa, g, h0,
                         impulse, start, xmax, 1, ratio-1.)
####


def sonic_march(
  e: SonicExit, ambient_pressure_Pa: float, settings: AnnularSettings, entrance: AnnularSections,
) -> _AnnularMarch | AnnularTrain:
  """Retain the full supersonic continuation of the validated expansion."""
  initial = _sonic_launch(e, ambient_pressure_Pa, settings, entrance)
  if isinstance(initial, AnnularTrain):
    return initial
  ####
  with np.errstate(divide='raise', invalid='raise', over='raise'):
    x, data, boundaries, stop, rejected = _advance(*initial)
  ####
  radii, ax, radial, p = data.transpose(1, 0, 2)
  return _AnnularMarch(e, ambient_pressure_Pa, settings, 0., x, radii, ax, radial, p, boundaries, stop, rejected, entrance)
####
