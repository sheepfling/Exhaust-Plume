"""Dimensionalized diagnostic for the source-expansion/field-axis seam.

Both inputs expose characteristic states and total pressure rather than a
shared conservative Euler state.  This operator converts each input with the
same explicitly declared calorically-perfect-gas model and measures the
resulting conservative-state and entropy-proxy mismatch at one common point.
Those converted values are useful for the coupled-solver residual, but are
not independent conservative-state evidence and cannot close global coupling.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite, log
from typing import Any

from exhaust_plume.models.moc.chain import MocChainBoundarySample
from exhaust_plume.models.moc.fan import MocExpansionFanResult
from exhaust_plume.models.moc.euler_thermodynamics import (
  dimensionalize_characteristic_state,
)
from exhaust_plume.models.moc.physical_cell import MocPhysicalPostShockFieldResult
from exhaust_plume.models.moc.primitives import CharacteristicState
from exhaust_plume.validation.moc_global_transonic_closure import (
  MocReflectedDomainGlobalTransonicClosureResult,
)

__all__ = (
  'MocGlobalTransonicSourceExpansionSeamStatus',
  'MocGlobalTransonicSourceExpansionSeamMeasurement',
  'measure_global_transonic_source_expansion_seam',
)


class MocGlobalTransonicSourceExpansionSeamStatus(str, Enum):
  """Outcome of common-coordinate dimensionalized seam measurement."""

  MEASURED_RESEARCH_SEAM = 'measured-research-source-expansion-seam'
  INVALID_INPUT = 'invalid_input'
  FIELD_SAMPLE_FAILURE = 'source-expansion-seam-field-sample-failure'
  THERMODYNAMIC_FAILURE = 'source-expansion-seam-thermodynamic-failure'
####


@dataclass(frozen=True, slots=True)
class MocGlobalTransonicSourceExpansionSeamMeasurement:
  """Geometry, characteristic, conservative, and entropy seam diagnostics."""

  status: MocGlobalTransonicSourceExpansionSeamStatus
  source_closure_fingerprint: str
  common_point_m: tuple[float, float]
  field_axis_endpoint_m: tuple[float, float]
  fan_axis_start_m: tuple[float, float]
  endpoint_gap_m: float
  characteristic_residuals: tuple[float, float, float]
  relative_total_pressure_residual: float
  field_conservative_state: tuple[float, float, float, float]
  fan_conservative_state: tuple[float, float, float, float]
  normalized_conservative_residuals: tuple[float, float, float, float]
  field_entropy_proxy: float
  fan_entropy_proxy: float
  entropy_log_residual: float
  reference_total_temperature_K: float
  gas_constant_J_kgK: float
  gamma: float
  geometry_tolerance_m: float
  characteristic_tolerance: float
  conservative_state_tolerance: float
  entropy_log_tolerance: float
  geometry_seam_verified: bool
  characteristic_state_verified: bool
  conservative_state_verified: bool
  entropy_verified: bool
  dimensionalization_is_shared: bool = True
  independent_conservative_state_audit: bool = False
  global_coupling_verified: bool = False
  canonical_free_boundary_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocGlobalTransonicSourceExpansionSeamStatus):
      raise TypeError('status must be a source-expansion seam status')
    ####
    if (
      len(self.source_closure_fingerprint) != 64
      or any(character not in '0123456789abcdef' for character in self.source_closure_fingerprint)
    ):
      raise ValueError('source_closure_fingerprint must be a lowercase SHA-256 digest')
    ####
    for name in (
      'common_point_m',
      'field_axis_endpoint_m',
      'fan_axis_start_m',
    ):
      point = tuple(float(value) for value in getattr(self, name))
      if len(point) != 2 or any(not isfinite(value) for value in point):
        raise ValueError(f'{name} must contain two finite coordinates')
      ####
      object.__setattr__(self, name, point)
    ####
    for name in (
      'characteristic_residuals',
      'field_conservative_state',
      'fan_conservative_state',
      'normalized_conservative_residuals',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      expected_length = 3 if name == 'characteristic_residuals' else 4
      if len(values) != expected_length or any(not isfinite(value) for value in values):
        raise ValueError(f'{name} must contain {expected_length} finite values')
      ####
      if name in {
        'characteristic_residuals',
        'normalized_conservative_residuals',
      } and any(value < 0.0 for value in values):
        raise ValueError(f'{name} must be nonnegative')
      ####
      object.__setattr__(self, name, values)
    ####
    for name in (
      'endpoint_gap_m',
      'relative_total_pressure_residual',
      'field_entropy_proxy',
      'fan_entropy_proxy',
      'entropy_log_residual',
      'reference_total_temperature_K',
      'gas_constant_J_kgK',
      'gamma',
      'geometry_tolerance_m',
      'characteristic_tolerance',
      'conservative_state_tolerance',
      'entropy_log_tolerance',
    ):
      value = float(getattr(self, name))
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      if name in {
        'field_entropy_proxy',
        'fan_entropy_proxy',
        'reference_total_temperature_K',
        'gas_constant_J_kgK',
        'gamma',
        'geometry_tolerance_m',
        'characteristic_tolerance',
        'conservative_state_tolerance',
        'entropy_log_tolerance',
      } and value <= 0.0:
        raise ValueError(f'{name} must be positive')
      ####
      if name in {
        'endpoint_gap_m',
        'relative_total_pressure_residual',
        'entropy_log_residual',
      } and value < 0.0:
        raise ValueError(f'{name} must be nonnegative')
      ####
      object.__setattr__(self, name, value)
    ####
    if self.gamma <= 1.0:
      raise ValueError('gamma must be greater than one')
    ####
    if self.field_conservative_state[0] <= 0.0 or self.fan_conservative_state[0] <= 0.0:
      raise ValueError('conservative states must retain positive density')
    ####
    if self.field_conservative_state[3] <= 0.0 or self.fan_conservative_state[3] <= 0.0:
      raise ValueError('conservative states must retain positive total energy')
    ####
    for name in (
      'geometry_seam_verified',
      'characteristic_state_verified',
      'conservative_state_verified',
      'entropy_verified',
      'dimensionalization_is_shared',
      'independent_conservative_state_audit',
      'global_coupling_verified',
      'canonical_free_boundary_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if (
      self.independent_conservative_state_audit
      or self.global_coupling_verified
      or self.canonical_free_boundary_verified
      or not self.chain_promotion_blocked
      or self.production_claim_allowed
    ):
      raise ValueError('source-expansion seam diagnostics must remain research-only')
    ####
    if not self.dimensionalization_is_shared:
      raise ValueError('this measurement requires one shared gas dimensionalization')
    ####
    if self.geometry_seam_verified != (
      self.endpoint_gap_m <= self.geometry_tolerance_m
    ):
      raise ValueError('geometry_seam_verified disagrees with its measured gap')
    ####
    if self.characteristic_state_verified != (
      max(self.characteristic_residuals) <= self.characteristic_tolerance
    ):
      raise ValueError('characteristic_state_verified disagrees with its residuals')
    ####
    if self.conservative_state_verified != (
      max(self.normalized_conservative_residuals)
      <= self.conservative_state_tolerance
    ):
      raise ValueError('conservative_state_verified disagrees with its residuals')
    ####
    if self.entropy_verified != (self.entropy_log_residual <= self.entropy_log_tolerance):
      raise ValueError('entropy_verified disagrees with its measured residual')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def measured(self) -> bool:
    return self.status is MocGlobalTransonicSourceExpansionSeamStatus.MEASURED_RESEARCH_SEAM
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'common_point_m': self.common_point_m,
      'field_axis_endpoint_m': self.field_axis_endpoint_m,
      'fan_axis_start_m': self.fan_axis_start_m,
      'endpoint_gap_m': self.endpoint_gap_m,
      'characteristic_residuals': {
        'mach': self.characteristic_residuals[0],
        'flow_angle_rad': self.characteristic_residuals[1],
        'gamma': self.characteristic_residuals[2],
      },
      'relative_total_pressure_residual': self.relative_total_pressure_residual,
      'field_conservative_state_rho_rhou_rhov_E': self.field_conservative_state,
      'fan_conservative_state_rho_rhou_rhov_E': self.fan_conservative_state,
      'conservative_state_component_units': (
        'kg m^-3',
        'kg m^-2 s^-1',
        'kg m^-2 s^-1',
        'J m^-3',
      ),
      'normalized_conservative_residuals_rho_rhou_rhov_E': (
        self.normalized_conservative_residuals
      ),
      'normalized_conservative_residual_units': 'dimensionless',
      'field_entropy_proxy_p_over_rho_gamma': self.field_entropy_proxy,
      'fan_entropy_proxy_p_over_rho_gamma': self.fan_entropy_proxy,
      'entropy_proxy_definition': 'static_pressure_Pa / density_kg_m3 ** gamma',
      'entropy_log_residual': self.entropy_log_residual,
      'thermodynamic_model': {
        'model': 'calorically-perfect-ideal-gas-shared-dimensionalization-v1',
        'reference_total_temperature_K': self.reference_total_temperature_K,
        'gas_constant_J_kgK': self.gas_constant_J_kgK,
        'gamma': self.gamma,
      },
      'tolerances': {
        'geometry_m': self.geometry_tolerance_m,
        'characteristic': self.characteristic_tolerance,
        'normalized_conservative_state': self.conservative_state_tolerance,
        'entropy_log': self.entropy_log_tolerance,
      },
      'gates': {
        'geometry_seam_verified': self.geometry_seam_verified,
        'characteristic_state_verified': self.characteristic_state_verified,
        'conservative_state_verified': self.conservative_state_verified,
        'entropy_verified': self.entropy_verified,
      },
      'dimensionalization_is_shared': self.dimensionalization_is_shared,
      'independent_conservative_state_audit': self.independent_conservative_state_audit,
      'global_coupling_verified': self.global_coupling_verified,
      'canonical_free_boundary_verified': self.canonical_free_boundary_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def _conservative_state(
  state: CharacteristicState,
  total_pressure_Pa: float,
  reference_total_temperature_K: float,
  gas_constant_J_kgK: float,
) -> tuple[tuple[float, float, float, float], float, float]:
  dimensionalized = dimensionalize_characteristic_state(
    state,
    total_pressure_Pa,
    reference_total_temperature_K,
    gas_constant_J_kgK,
  )
  return (
    dimensionalized.conservative_state_rho_rhou_rhov_E,
    dimensionalized.entropy_proxy,
    dimensionalized.sound_speed_m_s,
  )
####


def _measure_global_transonic_source_expansion_seam(
  field: MocPhysicalPostShockFieldResult,
  fan: MocExpansionFanResult,
  fan_source_sample: MocChainBoundarySample,
  *,
  source_closure_fingerprint: str,
  reference_total_temperature_K: float,
  gas_constant_J_kgK: float = 287.05,
  geometry_tolerance_m: float = 1.0e-10,
  characteristic_tolerance: float = 1.0e-10,
  conservative_state_tolerance: float = 1.0e-10,
  entropy_log_tolerance: float = 1.0e-10,
  position_tolerance_m: float = 1.0e-10,
) -> MocGlobalTransonicSourceExpansionSeamMeasurement:
  """Measure the fan/field seam at one coincident axis coordinate.

  Conservative states and entropy proxies are reconstructed from each
  solver's characteristic state and total pressure using the same declared
  ideal-gas dimensionalization.  The result labels this shared assumption and
  keeps independent conservative-state, global-coupling, and production
  claims false.
  """

  if not isinstance(field, MocPhysicalPostShockFieldResult):
    raise TypeError('field must be a MocPhysicalPostShockFieldResult')
  ####
  if not isinstance(fan, MocExpansionFanResult):
    raise TypeError('fan must be a MocExpansionFanResult')
  ####
  if not isinstance(fan_source_sample, MocChainBoundarySample):
    raise TypeError('fan_source_sample must be a MocChainBoundarySample')
  ####
  if not fan.converged or not fan.centerline_states or not fan.centerline_points_m:
    raise ValueError('fan must retain a converged centerline state and point')
  ####
  if len(fan.centerline_states) != len(fan.centerline_points_m):
    raise ValueError('fan centerline states and points must be aligned')
  ####
  if not field.physical_closure_verified or not field.state_sampling_available:
    raise ValueError('source field must retain a verified bounded state sampler')
  ####
  fingerprint = str(source_closure_fingerprint)
  if len(fingerprint) != 64 or any(character not in '0123456789abcdef' for character in fingerprint):
    raise ValueError('source_closure_fingerprint must be a lowercase SHA-256 digest')
  ####
  numeric_controls = {
    'reference_total_temperature_K': reference_total_temperature_K,
    'gas_constant_J_kgK': gas_constant_J_kgK,
    'geometry_tolerance_m': geometry_tolerance_m,
    'characteristic_tolerance': characteristic_tolerance,
    'conservative_state_tolerance': conservative_state_tolerance,
    'entropy_log_tolerance': entropy_log_tolerance,
    'position_tolerance_m': position_tolerance_m,
  }
  resolved: dict[str, float] = {}
  for name, raw_value in numeric_controls.items():
    value = float(raw_value)
    if not isfinite(value) or value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
    resolved[name] = value
  ####
  fan_point = tuple(float(value) for value in fan.centerline_points_m[0])
  fan_state = fan.centerline_states[0]
  if len(fan_point) != 2 or any(not isfinite(value) for value in fan_point):
    raise ValueError('fan axis start must be a finite point')
  ####
  if hypot(fan_state.x_m - fan_point[0], fan_state.y_m - fan_point[1]) > resolved['position_tolerance_m']:
    raise ValueError('fan axis state does not match its retained point')
  ####
  if fan.source_point_m is None:
    raise ValueError('fan must retain its exact source point')
  ####
  if hypot(
    fan_source_sample.state.x_m - fan.source_point_m[0],
    fan_source_sample.state.y_m - fan.source_point_m[1],
  ) > resolved['position_tolerance_m']:
    raise ValueError('fan source sample does not match the fan source point')
  ####
  field_state = field.state_at(
    fan_point,
    position_tolerance_m=resolved['position_tolerance_m'],
  )
  field_total_pressure = field.total_pressure_at(
    fan_point,
    position_tolerance_m=resolved['position_tolerance_m'],
  )
  if field_state is None or field_total_pressure is None:
    raise ValueError('source field does not cover the common fan-axis point')
  ####
  if len(field.centerline_boundary_points_m) != len(field.centerline_boundary_states):
    raise ValueError('source field centerline point and state traces are misaligned')
  ####
  if len(field.centerline_boundary_states) != len(field.centerline_boundary_total_pressure_Pa):
    raise ValueError('source field centerline state and pressure traces are misaligned')
  ####
  if not field.centerline_boundary_points_m:
    raise ValueError('source field retains no centerline endpoint')
  ####
  field_total_pressure = float(field_total_pressure)
  fan_total_pressure = float(fan_source_sample.total_pressure_Pa)
  pressure_residual = abs(field_total_pressure - fan_total_pressure) / max(
    1.0,
    abs(field_total_pressure),
    abs(fan_total_pressure),
  )
  characteristic_residuals = (
    abs(float(field_state.mach) - float(fan_state.mach)),
    abs(float(field_state.theta_rad) - float(fan_state.theta_rad)),
    abs(float(field_state.gamma) - float(fan_state.gamma)),
  )
  gamma = float(fan_state.gamma)
  if abs(float(field_state.gamma) - gamma) > resolved['characteristic_tolerance']:
    raise ValueError('field and fan gamma differ beyond the declared tolerance')
  ####
  try:
    field_conservative, field_entropy, field_sound_speed = _conservative_state(
      field_state,
      field_total_pressure,
      resolved['reference_total_temperature_K'],
      resolved['gas_constant_J_kgK'],
    )
    fan_conservative, fan_entropy, fan_sound_speed = _conservative_state(
      fan_state,
      fan_total_pressure,
      resolved['reference_total_temperature_K'],
      resolved['gas_constant_J_kgK'],
    )
  except (ArithmeticError, FloatingPointError, OverflowError, TypeError, ValueError) as error:
    raise ValueError(f'common-gas conservative reconstruction failed: {error}') from error
  ####
  field_density = field_conservative[0]
  fan_density = fan_conservative[0]
  field_pressure = field_entropy * field_density**gamma
  fan_pressure = fan_entropy * fan_density**gamma
  scales = (
    max(field_density, fan_density),
    max(field_density * field_sound_speed, fan_density * fan_sound_speed),
    max(field_density * field_sound_speed, fan_density * fan_sound_speed),
    max(
      field_conservative[3],
      fan_conservative[3],
      field_pressure / (gamma - 1.0),
      fan_pressure / (gamma - 1.0),
    ),
  )
  normalized_residuals = tuple(
    abs(field_value - fan_value) / scale
    for field_value, fan_value, scale in zip(
      field_conservative,
      fan_conservative,
      scales,
      strict=True,
    )
  )
  entropy_log_residual = abs(log(field_entropy / fan_entropy))
  endpoint = tuple(float(value) for value in field.centerline_boundary_points_m[-1])
  endpoint_gap = hypot(endpoint[0] - fan_point[0], endpoint[1] - fan_point[1])
  return MocGlobalTransonicSourceExpansionSeamMeasurement(
    status=MocGlobalTransonicSourceExpansionSeamStatus.MEASURED_RESEARCH_SEAM,
    source_closure_fingerprint=fingerprint,
    common_point_m=fan_point,
    field_axis_endpoint_m=endpoint,
    fan_axis_start_m=fan_point,
    endpoint_gap_m=endpoint_gap,
    characteristic_residuals=characteristic_residuals,
    relative_total_pressure_residual=pressure_residual,
    field_conservative_state=field_conservative,
    fan_conservative_state=fan_conservative,
    normalized_conservative_residuals=normalized_residuals,
    field_entropy_proxy=field_entropy,
    fan_entropy_proxy=fan_entropy,
    entropy_log_residual=entropy_log_residual,
    reference_total_temperature_K=resolved['reference_total_temperature_K'],
    gas_constant_J_kgK=resolved['gas_constant_J_kgK'],
    gamma=gamma,
    geometry_tolerance_m=resolved['geometry_tolerance_m'],
    characteristic_tolerance=resolved['characteristic_tolerance'],
    conservative_state_tolerance=resolved['conservative_state_tolerance'],
    entropy_log_tolerance=resolved['entropy_log_tolerance'],
    geometry_seam_verified=endpoint_gap <= resolved['geometry_tolerance_m'],
    characteristic_state_verified=max(characteristic_residuals)
    <= resolved['characteristic_tolerance'],
    conservative_state_verified=max(normalized_residuals)
    <= resolved['conservative_state_tolerance'],
    entropy_verified=entropy_log_residual <= resolved['entropy_log_tolerance'],
    message=(
      'common-coordinate conservative and entropy residuals were reconstructed '
      'from characteristic states and total pressure with shared ideal-gas '
      'assumptions; this is not an independent Euler-state audit or a coupled '
      'global boundary solve'
    ),
  )
####


def measure_global_transonic_source_expansion_seam(
  result: MocReflectedDomainGlobalTransonicClosureResult,
  *,
  gas_constant_J_kgK: float = 287.05,
  geometry_tolerance_m: float = 1.0e-10,
  characteristic_tolerance: float = 1.0e-10,
  conservative_state_tolerance: float = 1.0e-10,
  entropy_log_tolerance: float = 1.0e-10,
  position_tolerance_m: float = 1.0e-10,
) -> MocGlobalTransonicSourceExpansionSeamMeasurement:
  """Measure the seam from one exact, lineaged transonic closure result.

  The source field, expansion fan, fan-source sample, temperature, and source
  fingerprint are derived from the retained result. The fan profile is the
  expansion attempt's separately audited pressure-floor profile; it can differ
  from the main field-derived shock placement profile. Callers cannot associate
  unrelated typed objects with a separately supplied fingerprint.
  """

  if not isinstance(result, MocReflectedDomainGlobalTransonicClosureResult):
    raise TypeError('result must be a typed global transonic closure result')
  ####
  request = result.request
  attempt = result.expansion_attempt
  placement = result.placement
  if request is None or attempt is None or placement is None:
    raise ValueError('result must retain its request, expansion attempt, and placement')
  ####
  if not result.source_lineage_verified or not result.placement_lineage_verified:
    raise ValueError('result must retain verified source and placement lineage')
  ####
  if (
    attempt.request is not request
    or not attempt.source_field_consumed
    or not attempt.source_expansion_fan_verified
    or attempt.source_expansion_fan is None
  ):
    raise ValueError('result must retain the exact verified source expansion fan')
  ####
  if (
    attempt.source_expansion_profile is None
    or attempt.source_expansion_profile_audit is None
    or not attempt.source_expansion_profile_audit.converged
    or attempt.source_expansion_profile_audit.profile_audit is None
    or attempt.source_expansion_profile_audit.profile_audit.profile
    != attempt.source_expansion_profile
    or attempt.source_expansion_sample_index is None
  ):
    raise ValueError('result must retain the audited expansion profile lineage')
  ####
  closure = request.closure
  global_euler = closure.global_euler
  if (
    global_euler is None
    or global_euler.physical_field is None
    or global_euler.physical_field.field is None
  ):
    raise ValueError('source closure must retain its exact physical field')
  ####
  if attempt.source_field is not global_euler.physical_field:
    raise ValueError('expansion attempt lost the exact source physical field')
  ####
  if placement.field is not global_euler.physical_field.field:
    raise ValueError('interface placement lost the exact source field')
  ####
  sample_index = attempt.source_expansion_sample_index
  profile = attempt.source_expansion_profile
  if sample_index >= len(profile.upstream_samples):
    raise ValueError('expansion sample index is outside the retained profile')
  ####
  source_sample = profile.upstream_samples[sample_index]
  fan = attempt.source_expansion_fan
  if fan.source_point_m != source_sample.point_m:
    raise ValueError('expansion fan source does not match its retained profile sample')
  ####
  source_boundary_sample = MocChainBoundarySample(
    state=CharacteristicState(
      x_m=source_sample.point_m[0],
      y_m=source_sample.point_m[1],
      theta_rad=source_sample.flow_angle_rad,
      mach=source_sample.mach,
      gamma=source_sample.gamma,
    ),
    total_pressure_Pa=source_sample.total_pressure_Pa,
  )
  fingerprint = result.source_closure_fingerprint
  if (
    fingerprint is None
    or fingerprint != request.source_closure_fingerprint
  ):
    raise ValueError('result source fingerprint does not match its exact request')
  ####
  return _measure_global_transonic_source_expansion_seam(
    global_euler.physical_field.field,
    fan,
    source_boundary_sample,
    source_closure_fingerprint=fingerprint,
    reference_total_temperature_K=request.reference_total_temperature_K,
    gas_constant_J_kgK=gas_constant_J_kgK,
    geometry_tolerance_m=geometry_tolerance_m,
    characteristic_tolerance=characteristic_tolerance,
    conservative_state_tolerance=conservative_state_tolerance,
    entropy_log_tolerance=entropy_log_tolerance,
    position_tolerance_m=position_tolerance_m,
  )
####
