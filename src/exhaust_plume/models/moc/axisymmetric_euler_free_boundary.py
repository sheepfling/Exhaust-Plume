"""Local physical boundary laws for an axisymmetric no-swirl Euler plume."""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isclose, isfinite, pi, sqrt
from typing import Sequence

__all__ = (
  'AxisymmetricQuiescentContactPanel',
  'AxisymmetricQuiescentContactPanelResult',
  'evaluate_axisymmetric_quiescent_contact_panel',
)


EulerFlux = tuple[float, float, float, float]
ConservativeState = tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class AxisymmetricQuiescentContactPanel:
  """One straight generator segment of a surface of revolution.

  The segment is ordered downstream (`x_end_m > x_start_m`), with the plume
  interior at smaller radius. Revolving it about the axis gives an exact
  frustum side-area measure for this piecewise-linear contact approximation.
  """

  x_start_m: float
  x_end_m: float
  radius_start_m: float
  radius_end_m: float
  ambient_pressure_Pa: float

  def __post_init__(self) -> None:
    for name in (
      'x_start_m',
      'x_end_m',
      'radius_start_m',
      'radius_end_m',
      'ambient_pressure_Pa',
    ):
      value = float(getattr(self, name))
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, value)
    ####
    if self.x_end_m <= self.x_start_m:
      raise ValueError('contact panel must advance downstream in x')
    ####
    if self.radius_start_m <= 0.0 or self.radius_end_m <= 0.0:
      raise ValueError('contact radii must be positive')
    ####
    if self.ambient_pressure_Pa <= 0.0:
      raise ValueError('ambient_pressure_Pa must be positive')
    ####
    dx = self.x_end_m - self.x_start_m
    dr = self.radius_end_m - self.radius_start_m
    length = hypot(dx, dr)
    area = pi * (self.radius_start_m + self.radius_end_m) * length
    if not all(isfinite(value) for value in (dx, dr, length, area)):
      raise ValueError('contact panel geometry must have finite length and area')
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
    return (
      pi
      * (self.radius_start_m + self.radius_end_m)
      * self.meridional_length_m
    )
  ####
####


@dataclass(frozen=True, slots=True)
class AxisymmetricQuiescentContactPanelResult:
  """Ambient-traction flux plus independently measured contact residuals."""

  panel: AxisymmetricQuiescentContactPanel
  conservative_state: ConservativeState
  gamma: float
  interior_pressure_Pa: float
  interior_normal_velocity_m_s: float
  normal_velocity_fraction_of_sound_speed: float
  pressure_residual_Pa: float
  relative_pressure_residual: float
  integrated_boundary_flux_by_component: EulerFlux
  source_output_match_verified: bool = False
  global_coupling_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.panel, AxisymmetricQuiescentContactPanel):
      raise TypeError('panel must be an AxisymmetricQuiescentContactPanel')
    ####
    state = tuple(float(value) for value in self.conservative_state)
    if len(state) != 4 or any(not isfinite(value) for value in state):
      raise ValueError('conservative_state must contain four finite values')
    ####
    object.__setattr__(self, 'conservative_state', state)
    gamma = float(self.gamma)
    if not isfinite(gamma) or gamma <= 1.0:
      raise ValueError('gamma must be finite and greater than one')
    ####
    object.__setattr__(self, 'gamma', gamma)
    state_metrics = _state_metrics(state, gamma)
    for name in (
      'interior_pressure_Pa',
      'interior_normal_velocity_m_s',
      'normal_velocity_fraction_of_sound_speed',
      'pressure_residual_Pa',
      'relative_pressure_residual',
    ):
      value = float(getattr(self, name))
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, value)
    ####
    flux = tuple(float(value) for value in self.integrated_boundary_flux_by_component)
    if len(flux) != 4 or any(not isfinite(value) for value in flux):
      raise ValueError('integrated_boundary_flux_by_component must have four finite values')
    ####
    object.__setattr__(self, 'integrated_boundary_flux_by_component', flux)
    for name in (
      'source_output_match_verified',
      'global_coupling_verified',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if (
      self.source_output_match_verified
      or self.global_coupling_verified
      or self.production_claim_allowed
    ):
      raise ValueError('a local contact-panel operator cannot promote plume claims')
    ####
    density, velocity_x, velocity_r, pressure, sound_speed = state_metrics
    normal_x, normal_r = self.panel.outward_normal
    expected_normal_velocity = velocity_x * normal_x + velocity_r * normal_r
    expected_pressure_residual = pressure - self.panel.ambient_pressure_Pa
    expected_flux = (
      0.0,
      self.panel.ambient_pressure_Pa * normal_x * self.panel.surface_area_m2,
      self.panel.ambient_pressure_Pa * normal_r * self.panel.surface_area_m2,
      0.0,
    )
    expected_values = (
      (self.interior_pressure_Pa, pressure),
      (self.interior_normal_velocity_m_s, expected_normal_velocity),
      (
        self.normal_velocity_fraction_of_sound_speed,
        expected_normal_velocity / sound_speed,
      ),
      (self.pressure_residual_Pa, expected_pressure_residual),
      (
        self.relative_pressure_residual,
        expected_pressure_residual / self.panel.ambient_pressure_Pa,
      ),
    )
    if any(
      not isclose(actual, expected, rel_tol=2.0e-12, abs_tol=1.0e-12)
      for actual, expected in expected_values
    ):
      raise ValueError('contact result diagnostics must match its panel and state')
    ####
    if any(
      not isclose(actual, expected, rel_tol=2.0e-12, abs_tol=1.0e-12)
      for actual, expected in zip(self.integrated_boundary_flux_by_component, expected_flux)
    ):
      raise ValueError('contact boundary flux must match ambient panel traction')
    ####
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-quiescent-ambient-contact-panel-v1',
      'panel': {
        'x_start_m': self.panel.x_start_m,
        'x_end_m': self.panel.x_end_m,
        'radius_start_m': self.panel.radius_start_m,
        'radius_end_m': self.panel.radius_end_m,
        'ambient_pressure_Pa': self.panel.ambient_pressure_Pa,
        'surface_area_m2': self.panel.surface_area_m2,
        'outward_normal': self.panel.outward_normal,
      },
      'conservative_state': self.conservative_state,
      'gamma': self.gamma,
      'interior_pressure_Pa': self.interior_pressure_Pa,
      'interior_normal_velocity_m_s': self.interior_normal_velocity_m_s,
      'normal_velocity_fraction_of_sound_speed': (
        self.normal_velocity_fraction_of_sound_speed
      ),
      'pressure_residual_Pa': self.pressure_residual_Pa,
      'relative_pressure_residual': self.relative_pressure_residual,
      'integrated_boundary_flux_by_component': (
        self.integrated_boundary_flux_by_component
      ),
      'source_output_match_verified': False,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def evaluate_axisymmetric_quiescent_contact_panel(
  panel: AxisymmetricQuiescentContactPanel,
  *,
  interior_conservative_state: Sequence[float],
  gamma: float,
) -> AxisymmetricQuiescentContactPanelResult:
  """Return quiescent-ambient traction and contact pressure/kinematic defects.

  For a stationary inviscid contact, the boundary flux has no mass or energy
  transfer and carries ambient pressure traction. The interior pressure and
  normal velocity are returned as residuals for a coupled solve; this function
  does not alter the state or solve the free-boundary geometry.
  """

  if not isinstance(panel, AxisymmetricQuiescentContactPanel):
    raise TypeError('panel must be an AxisymmetricQuiescentContactPanel')
  ####
  state = tuple(float(value) for value in interior_conservative_state)
  gamma_value = float(gamma)
  if not isfinite(gamma_value) or gamma_value <= 1.0:
    raise ValueError('gamma must be finite and greater than one')
  ####
  density, velocity_x, velocity_r, pressure, sound_speed = _state_metrics(
    state,
    gamma_value,
  )
  normal_x, normal_r = panel.outward_normal
  normal_velocity = velocity_x * normal_x + velocity_r * normal_r
  pressure_residual = pressure - panel.ambient_pressure_Pa
  integrated_flux: EulerFlux = (
    0.0,
    panel.ambient_pressure_Pa * normal_x * panel.surface_area_m2,
    panel.ambient_pressure_Pa * normal_r * panel.surface_area_m2,
    0.0,
  )
  return AxisymmetricQuiescentContactPanelResult(
    panel=panel,
    conservative_state=state,
    gamma=gamma_value,
    interior_pressure_Pa=pressure,
    interior_normal_velocity_m_s=normal_velocity,
    normal_velocity_fraction_of_sound_speed=normal_velocity / sound_speed,
    pressure_residual_Pa=pressure_residual,
    relative_pressure_residual=pressure_residual / panel.ambient_pressure_Pa,
    integrated_boundary_flux_by_component=integrated_flux,
  )
####


def _state_metrics(
  raw_state: Sequence[float],
  gamma: float,
) -> tuple[float, float, float, float, float]:
  state = tuple(float(value) for value in raw_state)
  if len(state) != 4 or any(not isfinite(value) for value in state):
    raise ValueError('conservative state must contain four finite values')
  ####
  density, momentum_x, momentum_r, total_energy = state
  if density <= 0.0:
    raise ValueError('interior density must be positive')
  ####
  velocity_x = momentum_x / density
  velocity_r = momentum_r / density
  pressure = (gamma - 1.0) * (
    total_energy
    - 0.5 * (momentum_x * momentum_x + momentum_r * momentum_r) / density
  )
  if not isfinite(pressure) or pressure <= 0.0:
    raise ValueError('interior pressure must be positive')
  ####
  sound_speed = sqrt(gamma * pressure / density)
  return density, velocity_x, velocity_r, pressure, sound_speed
####
