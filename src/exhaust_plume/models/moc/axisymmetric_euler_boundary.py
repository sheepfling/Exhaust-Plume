"""Characteristic pressure boundary states for axisymmetric no-swirl Euler."""

from __future__ import annotations

from dataclasses import dataclass
from math import isclose, isfinite, sqrt
from typing import Sequence

from exhaust_plume.models.moc.axisymmetric_euler import (
  ConservativeState,
  _state_thermodynamics,
)

__all__ = (
  'AxisymmetricEulerPressureOutletState',
  'resolve_axisymmetric_euler_pressure_outlet_state',
)


@dataclass(frozen=True, slots=True)
class AxisymmetricEulerPressureOutletState:
  """Auditable ghost state for one axial Euler outlet face.

  Subsonic outward flow consumes the requested pressure while preserving
  entropy, radial velocity, and the outgoing axial Riemann invariant.
  Supersonic outflow is extrapolated exactly because all characteristics leave
  the domain.
  """

  interior_conservative_state: ConservativeState
  boundary_conservative_state: ConservativeState
  gamma: float
  requested_static_pressure_Pa: float
  interior_normal_mach: float
  boundary_normal_mach: float
  outgoing_riemann_invariant_m_s: float | None
  pressure_consumed: bool

  def __post_init__(self) -> None:
    interior = tuple(float(value) for value in self.interior_conservative_state)
    boundary = tuple(float(value) for value in self.boundary_conservative_state)
    if len(interior) != 4 or len(boundary) != 4:
      raise ValueError('outlet conservative states must contain four components')
    ####
    gamma = float(self.gamma)
    target_pressure = float(self.requested_static_pressure_Pa)
    if not isfinite(gamma) or gamma <= 1.0:
      raise ValueError('gamma must be finite and greater than one')
    ####
    if not isfinite(target_pressure) or target_pressure <= 0.0:
      raise ValueError('requested outlet pressure must be finite and positive')
    ####
    _, interior_u, interior_v, interior_p, interior_a, _ = _state_thermodynamics(
      interior,
      gamma,
    )
    _, boundary_u, boundary_v, boundary_p, boundary_a, _ = _state_thermodynamics(
      boundary,
      gamma,
    )
    interior_mach = interior_u / interior_a
    boundary_mach = boundary_u / boundary_a
    for name, actual, expected in (
      ('interior_normal_mach', self.interior_normal_mach, interior_mach),
      ('boundary_normal_mach', self.boundary_normal_mach, boundary_mach),
    ):
      value = float(actual)
      if not isfinite(value) or not isclose(
        value,
        expected,
        rel_tol=2.0e-12,
        abs_tol=1.0e-12,
      ):
        raise ValueError(f'{name} must match its retained state')
      ####
      object.__setattr__(self, name, value)
    ####
    if not isinstance(self.pressure_consumed, bool):
      raise TypeError('pressure_consumed must be a bool')
    ####

    if self.pressure_consumed:
      invariant = self.outgoing_riemann_invariant_m_s
      if invariant is None or not isfinite(float(invariant)):
        raise ValueError('subsonic pressure outlet must retain its outgoing invariant')
      ####
      invariant = float(invariant)
      expected_invariant = interior_u + 2.0 * interior_a / (gamma - 1.0)
      boundary_invariant = boundary_u + 2.0 * boundary_a / (gamma - 1.0)
      same_entropy = isclose(
        interior_p / interior[0]**gamma,
        boundary_p / boundary[0]**gamma,
        rel_tol=2.0e-10,
        abs_tol=1.0e-12,
      )
      if (
        not 0.0 < interior_mach < 1.0
        or not 0.0 < boundary_mach < 1.0
        or not isclose(boundary_p, target_pressure, rel_tol=2.0e-10, abs_tol=1.0e-8)
        or not same_entropy
        or not isclose(invariant, expected_invariant, rel_tol=2.0e-12, abs_tol=1.0e-10)
        or not isclose(
          boundary_invariant,
          expected_invariant,
          rel_tol=2.0e-10,
          abs_tol=1.0e-8,
        )
        or not isclose(boundary_v, interior_v, rel_tol=2.0e-12, abs_tol=1.0e-12)
      ):
        raise ValueError('subsonic outlet state does not replay its characteristic law')
      ####
      object.__setattr__(self, 'outgoing_riemann_invariant_m_s', invariant)
    elif (
      interior_mach < 1.0
      or boundary != interior
      or self.outgoing_riemann_invariant_m_s is not None
    ):
      raise ValueError('pressure-free outlet extrapolation requires supersonic outflow')
    ####

    object.__setattr__(self, 'interior_conservative_state', interior)
    object.__setattr__(self, 'boundary_conservative_state', boundary)
    object.__setattr__(self, 'gamma', gamma)
    object.__setattr__(self, 'requested_static_pressure_Pa', target_pressure)
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'interior_conservative_state': self.interior_conservative_state,
      'boundary_conservative_state': self.boundary_conservative_state,
      'gamma': self.gamma,
      'requested_static_pressure_Pa': self.requested_static_pressure_Pa,
      'interior_normal_mach': self.interior_normal_mach,
      'boundary_normal_mach': self.boundary_normal_mach,
      'outgoing_riemann_invariant_m_s': self.outgoing_riemann_invariant_m_s,
      'pressure_consumed': self.pressure_consumed,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def resolve_axisymmetric_euler_pressure_outlet_state(
  interior_conservative_state: Sequence[float],
  *,
  gamma: float,
  requested_static_pressure_Pa: float,
) -> AxisymmetricEulerPressureOutletState:
  """Resolve one right-facing outlet state using the Euler characteristics.

  For subsonic outward flow, entropy and the outgoing invariant
  ``u_x + 2 a/(gamma - 1)`` come from the interior while static pressure is
  prescribed. For supersonic outward flow the state is copied and the
  pressure request is explicitly unused. Reverse flow and targets without a
  positive subsonic branch fail closed. This local boundary condition does
  not locate shocks or establish global plume closure.
  """

  state = tuple(float(value) for value in interior_conservative_state)
  gamma_value = float(gamma)
  target_pressure = float(requested_static_pressure_Pa)
  if not isfinite(gamma_value) or gamma_value <= 1.0:
    raise ValueError('gamma must be finite and greater than one')
  ####
  _, velocity_x, velocity_r, pressure, sound_speed, _ = (
    _state_thermodynamics(state, gamma_value)
  )
  density = state[0]
  if not isfinite(target_pressure) or target_pressure <= 0.0:
    raise ValueError('requested_static_pressure_Pa must be finite and positive')
  ####
  if velocity_x <= 0.0:
    raise ValueError('pressure outlet requires positive axial outflow')
  ####

  interior_mach = velocity_x / sound_speed
  if interior_mach >= 1.0:
    return AxisymmetricEulerPressureOutletState(
      interior_conservative_state=state,
      boundary_conservative_state=state,
      gamma=gamma_value,
      requested_static_pressure_Pa=target_pressure,
      interior_normal_mach=interior_mach,
      boundary_normal_mach=interior_mach,
      outgoing_riemann_invariant_m_s=None,
      pressure_consumed=False,
    )
  ####

  entropy_parameter = pressure / density**gamma_value
  try:
    boundary_density = (target_pressure / entropy_parameter) ** (1.0 / gamma_value)
    boundary_sound_speed = sqrt(gamma_value * target_pressure / boundary_density)
    invariant = velocity_x + 2.0 * sound_speed / (gamma_value - 1.0)
    boundary_velocity_x = invariant - 2.0 * boundary_sound_speed / (gamma_value - 1.0)
    if not 0.0 < boundary_velocity_x < boundary_sound_speed:
      raise ValueError(
        'requested pressure has no outward subsonic characteristic state'
      )
    ####
    boundary_state: ConservativeState = (
      boundary_density,
      boundary_density * boundary_velocity_x,
      boundary_density * velocity_r,
      target_pressure / (gamma_value - 1.0)
      + 0.5 * boundary_density * (boundary_velocity_x**2 + velocity_r**2),
    )
  except (OverflowError, ZeroDivisionError) as error:
    raise ValueError('requested outlet pressure produced no finite state') from error
  ####

  _, boundary_velocity_x, _, _, boundary_sound_speed, _ = _state_thermodynamics(
    boundary_state,
    gamma_value,
  )
  return AxisymmetricEulerPressureOutletState(
    interior_conservative_state=state,
    boundary_conservative_state=boundary_state,
    gamma=gamma_value,
    requested_static_pressure_Pa=target_pressure,
    interior_normal_mach=interior_mach,
    boundary_normal_mach=boundary_velocity_x / boundary_sound_speed,
    outgoing_riemann_invariant_m_s=invariant,
    pressure_consumed=True,
  )
####
