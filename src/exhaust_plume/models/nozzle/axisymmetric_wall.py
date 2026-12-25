"""Inviscid slip-wall geometry and flux for an axisymmetric nozzle wall."""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isclose, isfinite, pi, sqrt
from typing import Sequence

from exhaust_plume.models.nozzle.contour import AxisymmetricNozzleContour

__all__ = (
  'AxisymmetricNozzleWallPanel',
  'AxisymmetricNozzleWallPanelResult',
  'build_axisymmetric_nozzle_wall_panels',
  'evaluate_axisymmetric_nozzle_wall_panel',
)

ConservativeState = tuple[float, float, float, float]
EulerFlux = tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class AxisymmetricNozzleWallPanel:
  """One piecewise-linear wall generator segment revolved around the axis."""

  x_start_m: float
  x_end_m: float
  radius_start_m: float
  radius_end_m: float

  def __post_init__(self) -> None:
    for name in ('x_start_m', 'x_end_m', 'radius_start_m', 'radius_end_m'):
      value = float(getattr(self, name))
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, value)
    ####
    if self.x_end_m <= self.x_start_m:
      raise ValueError('nozzle wall panel must advance downstream in x')
    ####
    if self.radius_start_m <= 0.0 or self.radius_end_m <= 0.0:
      raise ValueError('nozzle wall radii must be positive')
    ####
    if not isfinite(self.meridional_length_m) or not isfinite(self.surface_area_m2):
      raise ValueError('nozzle wall panel must have finite length and area')
    ####
    if self.surface_area_m2 <= 0.0:
      raise ValueError('nozzle wall panel area must be positive')
    ####
  ####

  @property
  def delta_x_m(self) -> float:
    return self.x_end_m - self.x_start_m
  ####

  @property
  def delta_radius_m(self) -> float:
    return self.radius_end_m - self.radius_start_m
  ####

  @property
  def meridional_length_m(self) -> float:
    return hypot(self.delta_x_m, self.delta_radius_m)
  ####

  @property
  def outward_normal(self) -> tuple[float, float]:
    length = self.meridional_length_m
    return -self.delta_radius_m / length, self.delta_x_m / length
  ####

  @property
  def surface_area_m2(self) -> float:
    return pi * (self.radius_start_m + self.radius_end_m) * self.meridional_length_m
  ####
####


@dataclass(frozen=True, slots=True)
class AxisymmetricNozzleWallPanelResult:
  """Auditable slip-wall traction and no-penetration residual for one panel."""

  panel: AxisymmetricNozzleWallPanel
  conservative_state: ConservativeState
  gamma: float
  pressure_Pa: float
  sound_speed_m_s: float
  outward_normal_velocity_m_s: float
  normal_velocity_fraction_of_sound_speed: float
  integrated_boundary_flux_by_component: EulerFlux
  global_coupling_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.panel, AxisymmetricNozzleWallPanel):
      raise TypeError('panel must be an AxisymmetricNozzleWallPanel')
    ####
    state = tuple(float(value) for value in self.conservative_state)
    if len(state) != 4 or any(not isfinite(value) for value in state):
      raise ValueError('conservative_state must contain four finite values')
    ####
    gamma = float(self.gamma)
    if not isfinite(gamma) or gamma <= 1.0:
      raise ValueError('gamma must be finite and greater than one')
    ####
    pressure, sound_speed, normal_velocity = _wall_state_metrics(
      state,
      gamma,
      self.panel.outward_normal,
    )
    for name in ('pressure_Pa', 'sound_speed_m_s', 'outward_normal_velocity_m_s',
                 'normal_velocity_fraction_of_sound_speed'):
      value = float(getattr(self, name))
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, value)
    ####
    if self.pressure_Pa <= 0.0 or self.sound_speed_m_s <= 0.0:
      raise ValueError('wall pressure and sound speed must be positive')
    ####
    for name in ('global_coupling_verified', 'production_claim_allowed'):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
      if getattr(self, name):
        raise ValueError('a local wall-panel law cannot promote plume claims')
      ####
    ####
    expected_fraction = normal_velocity / sound_speed
    expected_flux: EulerFlux = (
      0.0,
      pressure * self.panel.outward_normal[0] * self.panel.surface_area_m2,
      pressure * self.panel.outward_normal[1] * self.panel.surface_area_m2,
      0.0,
    )
    if any(
      not isclose(actual, expected, rel_tol=2.0e-12, abs_tol=1.0e-12)
      for actual, expected in (
        (self.pressure_Pa, pressure),
        (self.sound_speed_m_s, sound_speed),
        (self.outward_normal_velocity_m_s, normal_velocity),
        (self.normal_velocity_fraction_of_sound_speed, expected_fraction),
      )
    ):
      raise ValueError('wall diagnostics must replay from panel and conservative state')
    ####
    flux = tuple(float(value) for value in self.integrated_boundary_flux_by_component)
    if len(flux) != 4 or any(not isfinite(value) for value in flux):
      raise ValueError('integrated boundary flux must have four finite components')
    ####
    if any(
      not isclose(actual, expected, rel_tol=2.0e-12, abs_tol=1.0e-12)
      for actual, expected in zip(flux, expected_flux, strict=True)
    ):
      raise ValueError('slip-wall flux must be pressure traction with zero mass and energy flux')
    ####
    object.__setattr__(self, 'conservative_state', state)
    object.__setattr__(self, 'gamma', gamma)
    object.__setattr__(self, 'integrated_boundary_flux_by_component', flux)
  ####

  @property
  def no_penetration_residual_m_s(self) -> float:
    return self.outward_normal_velocity_m_s
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-nozzle-inviscid-slip-wall-panel-v1',
      'panel': {
        'x_start_m': self.panel.x_start_m,
        'x_end_m': self.panel.x_end_m,
        'radius_start_m': self.panel.radius_start_m,
        'radius_end_m': self.panel.radius_end_m,
        'surface_area_m2': self.panel.surface_area_m2,
        'outward_normal': self.panel.outward_normal,
      },
      'conservative_state': self.conservative_state,
      'gamma': self.gamma,
      'pressure_Pa': self.pressure_Pa,
      'sound_speed_m_s': self.sound_speed_m_s,
      'outward_normal_velocity_m_s': self.outward_normal_velocity_m_s,
      'normal_velocity_fraction_of_sound_speed': (
        self.normal_velocity_fraction_of_sound_speed
      ),
      'no_penetration_residual_m_s': self.no_penetration_residual_m_s,
      'integrated_boundary_flux_by_component': (
        self.integrated_boundary_flux_by_component
      ),
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def evaluate_axisymmetric_nozzle_wall_panel(
  panel: AxisymmetricNozzleWallPanel,
  *,
  interior_conservative_state: Sequence[float],
  gamma: float,
) -> AxisymmetricNozzleWallPanelResult:
  """Return the inviscid wall pressure flux and the kinematic defect.

  The Euler boundary flux enforces zero mass and energy transfer and applies
  the local interior pressure as normal traction. The velocity-normal value
  is reported as a residual; this panel operator does not alter the flow state
  or claim that a complete nozzle solution satisfies no penetration.
  """

  if not isinstance(panel, AxisymmetricNozzleWallPanel):
    raise TypeError('panel must be an AxisymmetricNozzleWallPanel')
  ####
  state = tuple(float(value) for value in interior_conservative_state)
  if len(state) != 4:
    raise ValueError('conservative_state must contain four finite values')
  ####
  gamma_value = float(gamma)
  pressure, sound_speed, normal_velocity = _wall_state_metrics(
    state,
    gamma_value,
    panel.outward_normal,
  )
  normal_x, normal_r = panel.outward_normal
  flux: EulerFlux = (
    0.0,
    pressure * normal_x * panel.surface_area_m2,
    pressure * normal_r * panel.surface_area_m2,
    0.0,
  )
  return AxisymmetricNozzleWallPanelResult(
    panel=panel,
    conservative_state=state,
    gamma=gamma_value,
    pressure_Pa=pressure,
    sound_speed_m_s=sound_speed,
    outward_normal_velocity_m_s=normal_velocity,
    normal_velocity_fraction_of_sound_speed=normal_velocity / sound_speed,
    integrated_boundary_flux_by_component=flux,
  )
####


def build_axisymmetric_nozzle_wall_panels(
  contour: AxisymmetricNozzleContour,
  *,
  x_stations_m: Sequence[float] | None = None,
) -> tuple[AxisymmetricNozzleWallPanel, ...]:
  """Discretize a retained contour into exact piecewise-linear wall panels.

  The first and last stations must coincide with the sonic throat and exit.
  Each panel uses the contour's exact sampled radii at its endpoints; mesh
  refinement remains the caller's responsibility.
  """

  if not isinstance(contour, AxisymmetricNozzleContour):
    raise TypeError('contour must be an AxisymmetricNozzleContour')
  ####
  if x_stations_m is None:
    stations = contour.x_stations_m
  else:
    stations = tuple(float(value) for value in x_stations_m)
  ####
  if len(stations) < 2:
    raise ValueError('x_stations_m must contain at least two stations')
  ####
  if stations[0] != contour.throat_station_m:
    raise ValueError('wall stations must start at the exact sonic-throat station')
  ####
  if stations[-1] != contour.exit_station_m:
    raise ValueError('wall stations must end at the exact nozzle-exit station')
  ####
  if any(not isfinite(value) for value in stations):
    raise ValueError('wall stations must be finite')
  ####
  if any(right <= left for left, right in zip(stations, stations[1:])):
    raise ValueError('wall stations must be strictly increasing')
  ####
  radii = tuple(contour.sample(x).wall_radius_m for x in stations)
  return tuple(
    AxisymmetricNozzleWallPanel(
      x_start_m=x0,
      x_end_m=x1,
      radius_start_m=r0,
      radius_end_m=r1,
    )
    for x0, x1, r0, r1 in zip(
      stations[:-1],
      stations[1:],
      radii[:-1],
      radii[1:],
      strict=True,
    )
  )
####


def _wall_state_metrics(
  state: Sequence[float],
  gamma: float,
  normal: tuple[float, float],
) -> tuple[float, float, float]:
  if not isfinite(gamma) or gamma <= 1.0:
    raise ValueError('gamma must be finite and greater than one')
  ####
  if len(state) != 4 or any(not isfinite(float(value)) for value in state):
    raise ValueError('conservative state must contain four finite values')
  ####
  density, momentum_x, momentum_r, total_energy = (float(value) for value in state)
  if density <= 0.0:
    raise ValueError('wall state density must be positive')
  ####
  velocity_x = momentum_x / density
  velocity_r = momentum_r / density
  pressure = (gamma - 1.0) * (
    total_energy
    - 0.5 * density * (velocity_x * velocity_x + velocity_r * velocity_r)
  )
  if not isfinite(pressure) or pressure <= 0.0:
    raise ValueError('wall state pressure must be positive')
  ####
  sound_speed = sqrt(gamma * pressure / density)
  normal_velocity = velocity_x * normal[0] + velocity_r * normal[1]
  if not all(isfinite(value) for value in (sound_speed, normal_velocity)):
    raise ValueError('wall state diagnostics must be finite')
  ####
  return pressure, sound_speed, normal_velocity
####
