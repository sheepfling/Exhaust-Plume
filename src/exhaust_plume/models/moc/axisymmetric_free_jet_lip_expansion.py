"""Source-bound local Prandtl-Meyer seed at an axisymmetric nozzle lip.

This local, two-dimensional simple-wave construction supplies a near-lip
boundary seed from the outermost annular source cell. It does not construct
the downstream axisymmetric characteristic net, internal shocks, mixing
layer, or globally coupled plume field.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import atan, atan2, cos, hypot, isfinite, sin, sqrt

from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryGeometry,
  MocEulerSourceBoundaryProfile,
  measure_moc_euler_source_boundary_profile,
)


class AxisymmetricFreeJetLipExpansionSeedStatus(str, Enum):
  """Admissibility of the local isentropic nozzle-lip construction."""

  UNDEREXPANDED_SEED_AVAILABLE = 'underexpanded-seed-available'
  PRESSURE_MATCHED_NO_TURN = 'pressure-matched-no-turn'
  COMPRESSION_UNSUPPORTED = 'compression-required-unsupported'
####


@dataclass(frozen=True, slots=True)
class AxisymmetricFreeJetLipExpansionSeed:
  """Replayable local lip state with an explicit research-only claim ceiling."""

  status: AxisymmetricFreeJetLipExpansionSeedStatus
  source_profile_fingerprint: str
  source_profile_flux_replay_verified: bool
  lip_x_station_m: float
  lip_radius_m: float
  source_radial_cell_index: int
  source_edge_cell_average: tuple[float, float, float, float]
  gamma: float
  gas_constant_J_kgK: float
  ambient_pressure_Pa: float
  source_static_pressure_Pa: float
  source_static_temperature_K: float
  source_mach: float
  source_flow_angle_rad: float
  source_total_pressure_Pa: float
  source_total_temperature_K: float
  target_mach: float | None
  turning_angle_rad: float | None
  target_flow_angle_rad: float | None
  target_static_pressure_Pa: float | None
  target_static_temperature_K: float | None
  target_conservative_state: tuple[float, float, float, float] | None
  relative_entropy_parameter_change: float | None
  global_coupling_verified: bool = False
  shock_closure_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.status, AxisymmetricFreeJetLipExpansionSeedStatus):
      raise TypeError('status must be an AxisymmetricFreeJetLipExpansionSeedStatus')
    ####
    if (
      len(self.source_profile_fingerprint) != 64
      or any(char not in '0123456789abcdef' for char in self.source_profile_fingerprint)
    ):
      raise ValueError('source_profile_fingerprint must be a lowercase SHA-256 digest')
    ####
    if self.source_profile_flux_replay_verified is not True:
      raise ValueError('lip seed requires an exact source-profile flux replay')
    ####
    if self.global_coupling_verified or self.shock_closure_verified or self.production_claim_allowed:
      raise ValueError('a local lip expansion seed cannot promote plume claims')
    ####

    edge_state = tuple(float(value) for value in self.source_edge_cell_average)
    if len(edge_state) != 4 or any(not isfinite(value) for value in edge_state):
      raise ValueError('source_edge_cell_average must contain four finite values')
    ####
    object.__setattr__(self, 'source_edge_cell_average', edge_state)
    if self.source_radial_cell_index < 0:
      raise ValueError('source_radial_cell_index must be nonnegative')
    ####

    for name in (
      'lip_x_station_m',
      'lip_radius_m',
      'gamma',
      'gas_constant_J_kgK',
      'ambient_pressure_Pa',
      'source_static_pressure_Pa',
      'source_static_temperature_K',
      'source_mach',
      'source_flow_angle_rad',
      'source_total_pressure_Pa',
      'source_total_temperature_K',
    ):
      value = float(getattr(self, name))
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, value)
    ####

    target_values = (
      self.target_mach,
      self.turning_angle_rad,
      self.target_flow_angle_rad,
      self.target_static_pressure_Pa,
      self.target_static_temperature_K,
      self.target_conservative_state,
      self.relative_entropy_parameter_change,
    )
    if self.status is AxisymmetricFreeJetLipExpansionSeedStatus.COMPRESSION_UNSUPPORTED:
      if any(value is not None for value in target_values):
        raise ValueError('unsupported compression must not contain an expansion target')
      ####
    else:
      if any(value is None for value in target_values):
        raise ValueError('an available lip seed requires a complete target state')
      ####
      target_state = tuple(float(value) for value in self.target_conservative_state)
      if len(target_state) != 4 or any(not isfinite(value) for value in target_state):
        raise ValueError('target_conservative_state must contain four finite values')
      ####
      object.__setattr__(self, 'target_conservative_state', target_state)
      for name in (
        'target_mach',
        'turning_angle_rad',
        'target_flow_angle_rad',
        'target_static_pressure_Pa',
        'target_static_temperature_K',
        'relative_entropy_parameter_change',
      ):
        value = float(getattr(self, name))
        if not isfinite(value):
          raise ValueError(f'{name} must be finite')
        ####
        object.__setattr__(self, name, value)
      ####
    ####
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-free-jet-lip-centered-simple-wave-seed-v1',
      'status': self.status.value,
      'source_profile_fingerprint': self.source_profile_fingerprint,
      'source_profile_flux_replay_verified': self.source_profile_flux_replay_verified,
      'lip_x_station_m': self.lip_x_station_m,
      'lip_radius_m': self.lip_radius_m,
      'source_state_basis': 'outermost-annular-source-cell-average',
      'source_radial_cell_index': self.source_radial_cell_index,
      'source_edge_cell_average': self.source_edge_cell_average,
      'gamma': self.gamma,
      'gas_constant_J_kgK': self.gas_constant_J_kgK,
      'ambient_pressure_Pa': self.ambient_pressure_Pa,
      'source_static_pressure_Pa': self.source_static_pressure_Pa,
      'source_static_temperature_K': self.source_static_temperature_K,
      'source_mach': self.source_mach,
      'source_flow_angle_rad': self.source_flow_angle_rad,
      'source_total_pressure_Pa': self.source_total_pressure_Pa,
      'source_total_temperature_K': self.source_total_temperature_K,
      'target_mach': self.target_mach,
      'turning_angle_rad': self.turning_angle_rad,
      'target_flow_angle_rad': self.target_flow_angle_rad,
      'target_static_pressure_Pa': self.target_static_pressure_Pa,
      'target_static_temperature_K': self.target_static_temperature_K,
      'target_conservative_state': self.target_conservative_state,
      'relative_entropy_parameter_change': self.relative_entropy_parameter_change,
      'assumptions': (
        'local centered two-dimensional isentropic simple wave at the lip; '
        'constant gamma; edge-cell average represents the local lip state'
      ),
      'unsupported_physics': (
        'axisymmetric downstream compatibility, reflected-wave interaction, '
        'internal shock fitting, mixing, and global source feedback'
      ),
      'global_coupling_verified': False,
      'shock_closure_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def _prandtl_meyer_angle_rad(mach: float, gamma: float) -> float:
  if not isfinite(mach) or mach < 1.0:
    raise ValueError('Prandtl-Meyer Mach number must be finite and at least one')
  ####
  if not isfinite(gamma) or gamma <= 1.0:
    raise ValueError('gamma must be finite and greater than one')
  ####
  mach_excess = sqrt(max(0.0, mach * mach - 1.0))
  first = sqrt((gamma + 1.0) / (gamma - 1.0))
  second = sqrt((gamma - 1.0) / (gamma + 1.0)) * mach_excess
  return first * atan(second) - atan(mach_excess)
####


def build_axisymmetric_free_jet_lip_expansion_seed(
  source_profile: MocEulerSourceBoundaryProfile,
  *,
  ambient_pressure_Pa: float,
) -> AxisymmetricFreeJetLipExpansionSeed:
  """Compute the local isentropic expansion target from the exact edge cell.

  This follows the classical nozzle-lip local simple-wave assumption. The
  source profile remains the exact, unmodified inlet; the returned expanded
  state is only a near-lip boundary seed and is never substituted silently
  into the source profile or a production plume field.
  """

  if not isinstance(source_profile, MocEulerSourceBoundaryProfile):
    raise TypeError('source_profile must be a MocEulerSourceBoundaryProfile')
  ####
  if source_profile.geometry is not MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL:
    raise ValueError('free-jet lip seed requires an axisymmetric radial source')
  ####
  if isinstance(ambient_pressure_Pa, bool):
    raise TypeError('ambient_pressure_Pa must be numeric, not bool')
  ####
  ambient_pressure = float(ambient_pressure_Pa)
  if not isfinite(ambient_pressure) or ambient_pressure <= 0.0:
    raise ValueError('ambient_pressure_Pa must be finite and positive')
  ####
  source_audit = measure_moc_euler_source_boundary_profile(source_profile)
  if not source_audit.converged:
    raise ValueError('source profile flux replay did not pass')
  ####

  source_index = source_profile.face_count - 1
  state = source_profile.conservative_states_by_face[source_index]
  gamma = source_profile.gamma_by_face[source_index]
  gas_constant = source_profile.gas_constant_J_kgK_by_face[source_index]
  density, momentum_x, momentum_r, total_energy = state
  velocity_x = momentum_x / density
  velocity_r = momentum_r / density
  pressure = (gamma - 1.0) * (
    total_energy
    - 0.5 * (momentum_x * momentum_x + momentum_r * momentum_r) / density
  )
  if not isfinite(pressure) or pressure <= 0.0:
    raise ValueError('outermost source-cell pressure must be positive')
  ####
  temperature = pressure / (density * gas_constant)
  sound_speed = sqrt(gamma * pressure / density)
  source_mach = hypot(velocity_x, velocity_r) / sound_speed
  if source_mach <= 1.0:
    raise ValueError('outermost source-cell state must be supersonic')
  ####
  flow_angle = atan2(velocity_r, velocity_x)
  total_factor = 1.0 + 0.5 * (gamma - 1.0) * source_mach * source_mach
  total_pressure = pressure * total_factor ** (gamma / (gamma - 1.0))
  total_temperature = temperature * total_factor
  common = {
    'source_profile_fingerprint': source_profile.source_result_fingerprint,
    'source_profile_flux_replay_verified': source_audit.converged,
    'lip_x_station_m': source_profile.x_station_m,
    'lip_radius_m': source_profile.transverse_face_edges_m[-1],
    'source_radial_cell_index': source_index,
    'source_edge_cell_average': state,
    'gamma': gamma,
    'gas_constant_J_kgK': gas_constant,
    'ambient_pressure_Pa': ambient_pressure,
    'source_static_pressure_Pa': pressure,
    'source_static_temperature_K': temperature,
    'source_mach': source_mach,
    'source_flow_angle_rad': flow_angle,
    'source_total_pressure_Pa': total_pressure,
    'source_total_temperature_K': total_temperature,
  }

  if ambient_pressure > pressure:
    return AxisymmetricFreeJetLipExpansionSeed(
      status=AxisymmetricFreeJetLipExpansionSeedStatus.COMPRESSION_UNSUPPORTED,
      target_mach=None,
      turning_angle_rad=None,
      target_flow_angle_rad=None,
      target_static_pressure_Pa=None,
      target_static_temperature_K=None,
      target_conservative_state=None,
      relative_entropy_parameter_change=None,
      **common,
    )
  ####

  if ambient_pressure == pressure:
    target_mach = source_mach
    turning = 0.0
    target_angle = flow_angle
    target_temperature = temperature
    target_density = density
    target_state = state
    entropy_change = 0.0
    status = AxisymmetricFreeJetLipExpansionSeedStatus.PRESSURE_MATCHED_NO_TURN
  else:
    target_mach_squared = 2.0 / (gamma - 1.0) * (
      (total_pressure / ambient_pressure) ** ((gamma - 1.0) / gamma) - 1.0
    )
    if not isfinite(target_mach_squared) or target_mach_squared < source_mach**2:
      raise ValueError('ambient pressure does not admit an isentropic expansion branch')
    ####
    target_mach = sqrt(target_mach_squared)
    turning = _prandtl_meyer_angle_rad(target_mach, gamma) - (
      _prandtl_meyer_angle_rad(source_mach, gamma)
    )
    target_angle = flow_angle + turning
    target_temperature = total_temperature / (
      1.0 + 0.5 * (gamma - 1.0) * target_mach * target_mach
    )
    target_density = ambient_pressure / (gas_constant * target_temperature)
    target_speed = target_mach * sqrt(gamma * gas_constant * target_temperature)
    target_velocity_x = target_speed * cos(target_angle)
    target_velocity_r = target_speed * sin(target_angle)
    target_state = (
      target_density,
      target_density * target_velocity_x,
      target_density * target_velocity_r,
      ambient_pressure / (gamma - 1.0)
      + 0.5 * target_density * target_speed * target_speed,
    )
    source_entropy_parameter = pressure / density**gamma
    target_entropy_parameter = ambient_pressure / target_density**gamma
    entropy_change = (
      target_entropy_parameter - source_entropy_parameter
    ) / source_entropy_parameter
    status = AxisymmetricFreeJetLipExpansionSeedStatus.UNDEREXPANDED_SEED_AVAILABLE
  ####

  return AxisymmetricFreeJetLipExpansionSeed(
    status=status,
    target_mach=target_mach,
    turning_angle_rad=turning,
    target_flow_angle_rad=target_angle,
    target_static_pressure_Pa=ambient_pressure,
    target_static_temperature_K=target_temperature,
    target_conservative_state=target_state,
    relative_entropy_parameter_change=entropy_change,
    **common,
  )
####


__all__ = (
  'AxisymmetricFreeJetLipExpansionSeedStatus',
  'AxisymmetricFreeJetLipExpansionSeed',
  'build_axisymmetric_free_jet_lip_expansion_seed',
)
