"""Exact fan cross-section to conservative Euler inlet handoff.

This research operator samples a complete, mesh-covered cross-section inside
the retained source expansion fan.  It produces conservative inlet states for
a future downstream Euler solve, but it does not extend the current global
Euler domain or close the fan/contact/free-boundary coupling.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import atan2, cos, isfinite, log, sin, sqrt
from typing import Any

from exhaust_plume.models.moc.euler_thermodynamics import (
  dimensionalize_characteristic_state,
)
from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocCoupledEulerContinuationInitialStateSeed,
  MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  MocReflectedDomainCoupledEulerInletBoundaryMode,
  MocReflectedDomainCoupledEulerOutletBoundaryMode,
  build_reflected_domain_coupled_euler_free_boundary_request,
)
from exhaust_plume.models.moc.fan import (
  MocExpansionFanResult,
  sample_source_point_expansion_fan,
)
from exhaust_plume.models.moc.primitives import (
  CharacteristicState,
  mach_angle_rad,
  prandtl_meyer_angle_rad,
)
from exhaust_plume.models.moc.reflected_domain_mixed_regime import (
  build_reflected_domain_mixed_regime_boundary_request,
)
from exhaust_plume.validation.moc_global_transonic_closure import (
  MocReflectedDomainGlobalTransonicClosureResult,
)

__all__ = (
  'MOC_GLOBAL_TRANSONIC_EXPANSION_EULER_INLET_OPERATOR_ID',
  'MocGlobalTransonicExpansionEulerInletStatus',
  'MocGlobalTransonicExpansionEulerInletRequest',
  'MocGlobalTransonicExpansionEulerInletSample',
  'MocGlobalTransonicExpansionEulerInletProfile',
  'MocGlobalTransonicExpansionEulerInletAuditStatus',
  'MocGlobalTransonicExpansionEulerInletAudit',
  'MocGlobalTransonicExpansionEulerInletResult',
  'build_global_transonic_expansion_euler_inlet',
  'measure_global_transonic_expansion_euler_inlet',
  'build_global_transonic_expansion_euler_downstream_request',
)


MOC_GLOBAL_TRANSONIC_EXPANSION_EULER_INLET_OPERATOR_ID = (
  'op.moc.global-transonic-expansion-euler-inlet-profile'
)


class MocGlobalTransonicExpansionEulerInletStatus(str, Enum):
  """Outcome of sampling one exact expansion-fan cross-section."""

  CONVERGED_RESEARCH_INLET_PROFILE = (
    'converged-research-expansion-euler-inlet-profile'
  )
  INVALID_INPUT = 'invalid_input'
  SOURCE_LINEAGE_FAILURE = 'expansion-euler-inlet-source-lineage-failure'
  CROSS_SECTION_FAILURE = 'expansion-euler-inlet-cross-section-failure'
  FAN_SAMPLE_FAILURE = 'expansion-euler-inlet-fan-sample-failure'
  THERMODYNAMIC_FAILURE = 'expansion-euler-inlet-thermodynamic-failure'
  INDEPENDENT_AUDIT_FAILURE = (
    'expansion-euler-inlet-independent-audit-failure'
  )
####


class MocGlobalTransonicExpansionEulerInletAuditStatus(str, Enum):
  """Outcome of independently replaying a fan inlet profile."""

  VERIFIED = 'verified-expansion-euler-inlet-audit'
  INVALID_INPUT = 'invalid_input'
  SOURCE_LINEAGE_FAILURE = 'expansion-euler-inlet-audit-lineage-failure'
  CROSS_SECTION_FAILURE = 'expansion-euler-inlet-audit-cross-section-failure'
  STATE_FAILURE = 'expansion-euler-inlet-audit-state-failure'
  CONSERVATIVE_STATE_FAILURE = (
    'expansion-euler-inlet-audit-conservative-state-failure'
  )
  FLUX_FAILURE = 'expansion-euler-inlet-audit-flux-failure'
####


@dataclass(frozen=True, slots=True)
class MocGlobalTransonicExpansionEulerInletRequest:
  """Lineaged plane and resolution for sampling the exact retained fan."""

  closure_result: MocReflectedDomainGlobalTransonicClosureResult
  cross_section_x_m: float
  transverse_cell_count: int
  gas_constant_J_kgK: float = 287.05
  position_tolerance_m: float = 1.0e-12
  geometry_tolerance_m: float = 1.0e-10
  characteristic_tolerance_rad: float = 1.0e-10
  conservative_state_tolerance: float = 1.0e-10
  mach_tolerance: float = 1.0e-10
  gamma_tolerance: float = 1.0e-10

  def __post_init__(self) -> None:
    if not isinstance(
      self.closure_result,
      MocReflectedDomainGlobalTransonicClosureResult,
    ):
      raise TypeError(
        'closure_result must be a '
        'MocReflectedDomainGlobalTransonicClosureResult'
      )
    ####
    x_value = float(self.cross_section_x_m)
    if not isfinite(x_value):
      raise ValueError('cross_section_x_m must be finite')
    ####
    object.__setattr__(self, 'cross_section_x_m', x_value)
    if (
      isinstance(self.transverse_cell_count, bool)
      or not isinstance(self.transverse_cell_count, int)
      or self.transverse_cell_count < 3
    ):
      raise ValueError('transverse_cell_count must be an integer of at least 3')
    ####
    for name in (
      'gas_constant_J_kgK',
      'position_tolerance_m',
      'geometry_tolerance_m',
      'characteristic_tolerance_rad',
      'mach_tolerance',
      'gamma_tolerance',
      'conservative_state_tolerance',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
  ####

  @property
  def reference_total_temperature_K(self) -> float:
    request = self.closure_result.request
    if request is None:
      raise ValueError('closure result retains no exact source request')
    ####
    return float(request.reference_total_temperature_K)
  ####

  @property
  def source_closure_fingerprint(self) -> str | None:
    return self.closure_result.source_closure_fingerprint
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': MOC_GLOBAL_TRANSONIC_EXPANSION_EULER_INLET_OPERATOR_ID,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'cross_section_x_m': self.cross_section_x_m,
      'transverse_cell_count': self.transverse_cell_count,
      'reference_total_temperature_K': self.reference_total_temperature_K,
      'gas_constant_J_kgK': self.gas_constant_J_kgK,
      'position_tolerance_m': self.position_tolerance_m,
      'geometry_tolerance_m': self.geometry_tolerance_m,
      'characteristic_tolerance_rad': self.characteristic_tolerance_rad,
      'mach_tolerance': self.mach_tolerance,
      'gamma_tolerance': self.gamma_tolerance,
      'conservative_state_tolerance': self.conservative_state_tolerance,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocGlobalTransonicExpansionEulerInletSample:
  """One fan-derived state at a transverse finite-volume face center."""

  face_index: int
  point_m: tuple[float, float]
  state: CharacteristicState
  total_pressure_Pa: float
  conservative_state_rho_rhou_rhov_E: tuple[float, float, float, float]
  entropy_proxy_p_over_rho_gamma: float
  characteristic_ray_residual_rad: float

  def __post_init__(self) -> None:
    if isinstance(self.face_index, bool) or not isinstance(self.face_index, int):
      raise TypeError('face_index must be an integer')
    ####
    if self.face_index < 0:
      raise ValueError('face_index must be nonnegative')
    ####
    if not isinstance(self.state, CharacteristicState):
      raise TypeError('state must be a CharacteristicState')
    ####
    point = tuple(float(value) for value in self.point_m)
    if len(point) != 2 or any(not isfinite(value) for value in point):
      raise ValueError('point_m must contain two finite coordinates')
    ####
    if (
      abs(point[0] - self.state.x_m) > 1.0e-10
      or abs(point[1] - self.state.y_m) > 1.0e-10
    ):
      raise ValueError('sample state coordinates must match point_m')
    ####
    pressure = float(self.total_pressure_Pa)
    conservative = tuple(
      float(value) for value in self.conservative_state_rho_rhou_rhov_E
    )
    entropy = float(self.entropy_proxy_p_over_rho_gamma)
    ray_residual = float(self.characteristic_ray_residual_rad)
    if not isfinite(pressure) or pressure <= 0.0:
      raise ValueError('total_pressure_Pa must be finite and positive')
    ####
    if len(conservative) != 4 or any(not isfinite(value) for value in conservative):
      raise ValueError('conservative state must contain four finite values')
    ####
    if conservative[0] <= 0.0 or conservative[3] <= 0.0:
      raise ValueError('conservative density and energy must be positive')
    ####
    if not isfinite(entropy) or entropy <= 0.0:
      raise ValueError('entropy proxy must be finite and positive')
    ####
    if not isfinite(ray_residual) or ray_residual < 0.0:
      raise ValueError('characteristic ray residual must be finite and nonnegative')
    ####
    object.__setattr__(self, 'point_m', point)
    object.__setattr__(self, 'total_pressure_Pa', pressure)
    object.__setattr__(self, 'conservative_state_rho_rhou_rhov_E', conservative)
    object.__setattr__(self, 'entropy_proxy_p_over_rho_gamma', entropy)
    object.__setattr__(self, 'characteristic_ray_residual_rad', ray_residual)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'face_index': self.face_index,
      'point_m': self.point_m,
      'mach': self.state.mach,
      'flow_angle_rad': self.state.theta_rad,
      'gamma': self.state.gamma,
      'total_pressure_Pa': self.total_pressure_Pa,
      'conservative_state_rho_rhou_rhov_E': (
        self.conservative_state_rho_rhou_rhov_E
      ),
      'entropy_proxy_p_over_rho_gamma': self.entropy_proxy_p_over_rho_gamma,
      'characteristic_ray_residual_rad': (
        self.characteristic_ray_residual_rad
      ),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocGlobalTransonicExpansionEulerInletProfile:
  """Complete ordered transverse profile on one exact fan cross-section."""

  source_closure_fingerprint: str
  cross_section_x_m: float
  lower_ordinate_m: float
  upper_ordinate_m: float
  samples: tuple[MocGlobalTransonicExpansionEulerInletSample, ...]

  def __post_init__(self) -> None:
    fingerprint = str(self.source_closure_fingerprint)
    if len(fingerprint) != 64 or any(
      char not in '0123456789abcdef' for char in fingerprint
    ):
      raise ValueError('source_closure_fingerprint must be a SHA-256 digest')
    ####
    x_value = float(self.cross_section_x_m)
    lower = float(self.lower_ordinate_m)
    upper = float(self.upper_ordinate_m)
    if not all(isfinite(value) for value in (x_value, lower, upper)):
      raise ValueError('cross-section coordinates must be finite')
    ####
    if upper <= lower:
      raise ValueError('upper_ordinate_m must exceed lower_ordinate_m')
    ####
    samples = tuple(self.samples)
    if len(samples) < 3 or any(
      not isinstance(sample, MocGlobalTransonicExpansionEulerInletSample)
      for sample in samples
    ):
      raise ValueError('profile must retain at least three typed samples')
    ####
    if tuple(sample.face_index for sample in samples) != tuple(range(len(samples))):
      raise ValueError('profile face indices must be contiguous and ordered')
    ####
    if any(
      abs(sample.point_m[0] - x_value) > 1.0e-10
      or not lower < sample.point_m[1] < upper
      for sample in samples
    ):
      raise ValueError('profile samples must lie inside the exact cross-section')
    ####
    if any(
      second.point_m[1] <= first.point_m[1]
      for first, second in zip(samples, samples[1:])
    ):
      raise ValueError('profile samples must be strictly ordinate ordered')
    ####
    object.__setattr__(self, 'source_closure_fingerprint', fingerprint)
    object.__setattr__(self, 'cross_section_x_m', x_value)
    object.__setattr__(self, 'lower_ordinate_m', lower)
    object.__setattr__(self, 'upper_ordinate_m', upper)
    object.__setattr__(self, 'samples', samples)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': 'research-source-expansion-fan-euler-inlet-profile-v1',
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'cross_section_x_m': self.cross_section_x_m,
      'lower_ordinate_m': self.lower_ordinate_m,
      'upper_ordinate_m': self.upper_ordinate_m,
      'face_count': len(self.samples),
      'samples': [sample.as_report() for sample in self.samples],
      'claim_status': (
        'research-only-expansion-fan-euler-inlet; global fan/contact coupling, '
        'downstream Euler closure, refinement, and external validation remain open'
      ),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocGlobalTransonicExpansionEulerInletAudit:
  """Independent geometry, simple-wave, and conservative-state replay."""

  status: MocGlobalTransonicExpansionEulerInletAuditStatus
  request: MocGlobalTransonicExpansionEulerInletRequest
  profile: MocGlobalTransonicExpansionEulerInletProfile | None
  source_lineage_verified: bool = False
  cross_section_coverage_verified: bool = False
  characteristic_states_verified: bool = False
  conservative_states_verified: bool = False
  maximum_ray_angle_residual_rad: float | None = None
  maximum_normalized_conservative_residual: float | None = None
  maximum_entropy_log_residual: float | None = None
  message: str = ''
  maximum_mach_residual: float | None = None
  maximum_flow_angle_residual_rad: float | None = None
  maximum_gamma_residual: float | None = None
  inlet_fluxes_verified: bool = False
  integrated_mass_flux_kg_s_m: float | None = None
  integrated_axial_momentum_flux_N_m: float | None = None
  integrated_transverse_momentum_flux_N_m: float | None = None
  integrated_total_energy_flux_W_m: float | None = None

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocGlobalTransonicExpansionEulerInletAuditStatus):
      raise TypeError('status must be a typed expansion inlet audit status')
    ####
    if not isinstance(self.request, MocGlobalTransonicExpansionEulerInletRequest):
      raise TypeError('request must be a typed expansion inlet request')
    ####
    if self.profile is not None and not isinstance(
      self.profile,
      MocGlobalTransonicExpansionEulerInletProfile,
    ):
      raise TypeError('profile must be a typed inlet profile or None')
    ####
    for name in (
      'source_lineage_verified',
      'cross_section_coverage_verified',
      'characteristic_states_verified',
      'conservative_states_verified',
      'inlet_fluxes_verified',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    for name in (
      'maximum_ray_angle_residual_rad',
      'maximum_mach_residual',
      'maximum_flow_angle_residual_rad',
      'maximum_gamma_residual',
      'maximum_normalized_conservative_residual',
      'maximum_entropy_log_residual',
    ):
      raw = getattr(self, name)
      if raw is not None:
        value = float(raw)
        if not isfinite(value) or value < 0.0:
          raise ValueError(f'{name} must be finite and nonnegative')
        ####
        object.__setattr__(self, name, value)
      ####
    ####
    for name in (
      'integrated_mass_flux_kg_s_m',
      'integrated_axial_momentum_flux_N_m',
      'integrated_transverse_momentum_flux_N_m',
      'integrated_total_energy_flux_W_m',
    ):
      raw = getattr(self, name)
      if raw is not None:
        value = float(raw)
        if not isfinite(value):
          raise ValueError(f'{name} must be finite')
        ####
        object.__setattr__(self, name, value)
      ####
    ####
    if self.status is MocGlobalTransonicExpansionEulerInletAuditStatus.VERIFIED:
      required_residuals = (
        self.maximum_ray_angle_residual_rad,
        self.maximum_mach_residual,
        self.maximum_flow_angle_residual_rad,
        self.maximum_gamma_residual,
        self.maximum_normalized_conservative_residual,
        self.maximum_entropy_log_residual,
        self.integrated_mass_flux_kg_s_m,
        self.integrated_axial_momentum_flux_N_m,
        self.integrated_transverse_momentum_flux_N_m,
        self.integrated_total_energy_flux_W_m,
      )
      if any(value is None for value in required_residuals):
        raise ValueError('a verified inlet audit must retain every residual')
      ####
      expected_characteristics_verified = bool(
        self.maximum_ray_angle_residual_rad
        <= self.request.characteristic_tolerance_rad
        and self.maximum_mach_residual <= self.request.mach_tolerance
        and self.maximum_flow_angle_residual_rad
        <= self.request.characteristic_tolerance_rad
        and self.maximum_gamma_residual <= self.request.gamma_tolerance
      )
      if (
        self.characteristic_states_verified
        != expected_characteristics_verified
      ):
        raise ValueError(
          'characteristic_states_verified disagrees with its unit-specific residuals'
        )
      ####
      expected_conservative_verified = bool(
        self.maximum_normalized_conservative_residual
        <= self.request.conservative_state_tolerance
        and self.maximum_entropy_log_residual
        <= self.request.conservative_state_tolerance
      )
      if self.conservative_states_verified != expected_conservative_verified:
        raise ValueError(
          'conservative_states_verified disagrees with its measured residuals'
        )
      ####
      if not (
        self.profile is not None
        and self.source_lineage_verified
        and self.cross_section_coverage_verified
        and self.characteristic_states_verified
        and self.conservative_states_verified
        and self.inlet_fluxes_verified
      ):
        raise ValueError('a verified inlet audit must pass every retained gate')
      ####
      if not (
        self.integrated_mass_flux_kg_s_m > 0.0
        and self.integrated_axial_momentum_flux_N_m > 0.0
        and self.integrated_total_energy_flux_W_m > 0.0
      ):
        raise ValueError('verified inlet fluxes must have positive forward flow')
      ####
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status is MocGlobalTransonicExpansionEulerInletAuditStatus.VERIFIED
      and self.profile is not None
      and self.source_lineage_verified
      and self.cross_section_coverage_verified
      and self.characteristic_states_verified
      and self.conservative_states_verified
      and self.inlet_fluxes_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_GLOBAL_TRANSONIC_EXPANSION_EULER_INLET_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'source_lineage_verified': self.source_lineage_verified,
      'cross_section_coverage_verified': self.cross_section_coverage_verified,
      'characteristic_states_verified': self.characteristic_states_verified,
      'conservative_states_verified': self.conservative_states_verified,
      'maximum_ray_angle_residual_rad': self.maximum_ray_angle_residual_rad,
      'maximum_mach_residual': self.maximum_mach_residual,
      'maximum_flow_angle_residual_rad': self.maximum_flow_angle_residual_rad,
      'maximum_gamma_residual': self.maximum_gamma_residual,
      'inlet_fluxes_verified': self.inlet_fluxes_verified,
      'integrated_inlet_fluxes': {
        'mass_kg_s_per_m': self.integrated_mass_flux_kg_s_m,
        'axial_momentum_N_per_m': self.integrated_axial_momentum_flux_N_m,
        'transverse_momentum_N_per_m': (
          self.integrated_transverse_momentum_flux_N_m
        ),
        'total_energy_W_per_m': self.integrated_total_energy_flux_W_m,
      },
      'integrated_inlet_flux_units': {
        'mass': 'kg s^-1 m^-1',
        'axial_momentum': 'N m^-1',
        'transverse_momentum': 'N m^-1',
        'total_energy': 'W m^-1',
      },
      'maximum_normalized_conservative_residual': (
        self.maximum_normalized_conservative_residual
      ),
      'maximum_entropy_log_residual': self.maximum_entropy_log_residual,
      'tolerances': {
        'ray_angle_rad': self.request.characteristic_tolerance_rad,
        'mach': self.request.mach_tolerance,
        'flow_angle_rad': self.request.characteristic_tolerance_rad,
        'gamma': self.request.gamma_tolerance,
        'normalized_conservative_state': (
          self.request.conservative_state_tolerance
        ),
        'entropy_log': self.request.conservative_state_tolerance,
      },
      'global_coupling_verified': False,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocGlobalTransonicExpansionEulerInletResult:
  """Research-only conservative inlet profile with independent replay."""

  status: MocGlobalTransonicExpansionEulerInletStatus
  request: MocGlobalTransonicExpansionEulerInletRequest
  profile: MocGlobalTransonicExpansionEulerInletProfile | None = None
  independent_measurement: MocGlobalTransonicExpansionEulerInletAudit | None = None
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocGlobalTransonicExpansionEulerInletStatus):
      raise TypeError('status must be a typed expansion inlet status')
    ####
    if not isinstance(self.request, MocGlobalTransonicExpansionEulerInletRequest):
      raise TypeError('request must be a typed expansion inlet request')
    ####
    if self.profile is not None and not isinstance(
      self.profile,
      MocGlobalTransonicExpansionEulerInletProfile,
    ):
      raise TypeError('profile must be a typed inlet profile or None')
    ####
    if self.independent_measurement is not None and not isinstance(
      self.independent_measurement,
      MocGlobalTransonicExpansionEulerInletAudit,
    ):
      raise TypeError('independent_measurement must be a typed audit or None')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocGlobalTransonicExpansionEulerInletStatus
      .CONVERGED_RESEARCH_INLET_PROFILE
      and self.profile is not None
      and self.independent_measurement is not None
      and self.independent_measurement.converged
    )
  ####

  @property
  def source_closure_fingerprint(self) -> str | None:
    return self.request.source_closure_fingerprint
  ####

  @property
  def global_coupling_verified(self) -> bool:
    return False
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'request': self.request.as_report(),
      'profile': None if self.profile is None else self.profile.as_report(),
      'independent_measurement': (
        None
        if self.independent_measurement is None
        else self.independent_measurement.as_report()
      ),
      'global_coupling_verified': self.global_coupling_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def _exact_source_fan(
  request: MocGlobalTransonicExpansionEulerInletRequest,
) -> MocExpansionFanResult:
  result = request.closure_result
  attempt = result.expansion_attempt
  if (
    result.request is None
    or attempt is None
    or attempt.request is not result.request
    or not result.source_lineage_verified
    or not result.placement_lineage_verified
    or not attempt.source_field_consumed
    or not attempt.source_expansion_profile_floor_verified
    or not attempt.source_expansion_fan_verified
    or attempt.source_expansion_profile is None
    or attempt.source_expansion_profile_audit is None
    or not attempt.source_expansion_profile_audit.converged
    or attempt.source_expansion_sample_index is None
    or attempt.source_expansion_fan is None
    or not attempt.source_expansion_fan.converged
  ):
    raise ValueError(
      'request must retain the exact lineaged and audited source expansion fan'
    )
  ####
  index = attempt.source_expansion_sample_index
  samples = attempt.source_expansion_profile.upstream_samples
  if index >= len(samples):
    raise ValueError('source expansion sample index is outside its profile')
  ####
  source_sample = samples[index]
  fan = attempt.source_expansion_fan
  if fan.source_point_m != source_sample.point_m:
    raise ValueError('expansion fan source does not match its exact profile sample')
  ####
  if not fan.matches_source_ray_geometry(
    position_tolerance_m=request.geometry_tolerance_m,
  ):
    raise ValueError('expansion fan cells do not match their exact source rays')
  ####
  if fan.total_pressure_Pa is None or not isfinite(fan.total_pressure_Pa):
    raise ValueError('expansion fan must retain its total-pressure source')
  ####
  if not fan.cells or len(fan.lip_ray_centerline_points_m) < 2:
    raise ValueError('expansion fan must retain cells and a bounded axis trace')
  ####
  return fan
####


def _fan_cross_section_bounds(
  fan: MocExpansionFanResult,
  x_m: float,
  tolerance_m: float,
) -> tuple[float, float]:
  """Intersect every retained fan triangle with one exact vertical plane."""

  x_value = float(x_m)
  tolerance = float(tolerance_m)
  if fan.source_point_m is None:
    raise ValueError('fan source point is unavailable')
  ####
  # The inlet point sampler is bounded by the direct source rays.  The
  # averaged-characteristic centerline trace remains a compatibility product
  # and is not the geometric support of this exact fan handoff.
  axis_x = tuple(point[0] for point in fan.lip_ray_centerline_points_m)
  if (
    x_value <= axis_x[0] + tolerance
    or x_value >= axis_x[-1] - tolerance
  ):
    raise ValueError(
      'Euler inlet plane must lie strictly inside the fan centerline coverage'
    )
  ####
  intervals: list[tuple[float, float]] = []
  for cell in fan.cells:
    intersections: list[float] = []
    vertices = cell.vertices_xr_m
    for first, second in zip(vertices, (*vertices[1:], vertices[0]), strict=True):
      x0, y0 = first
      x1, y1 = second
      if abs(x1 - x0) <= tolerance:
        if abs(x_value - x0) <= tolerance:
          intersections.extend((y0, y1))
        ####
        continue
      ####
      if not min(x0, x1) - tolerance <= x_value <= max(x0, x1) + tolerance:
        continue
      ####
      fraction = min(max((x_value - x0) / (x1 - x0), 0.0), 1.0)
      intersections.append(y0 + fraction * (y1 - y0))
    ####
    if len(intersections) >= 2:
      lower = min(intersections)
      upper = max(intersections)
      if upper - lower > tolerance:
        intervals.append((lower, upper))
      ####
    ####
  ####
  if not intervals:
    raise ValueError('fan mesh has no area on the requested inlet plane')
  ####
  intervals.sort()
  merged: list[list[float]] = []
  for lower, upper in intervals:
    if merged and lower <= merged[-1][1] + tolerance:
      merged[-1][1] = max(merged[-1][1], upper)
    else:
      merged.append([lower, upper])
    ####
  ####
  if len(merged) != 1:
    raise ValueError('fan triangles leave a gap in the inlet cross-section')
  ####
  lower, upper = merged[0]
  if abs(lower) > tolerance or upper <= tolerance:
    raise ValueError('fan inlet cross-section must span from the symmetry axis')
  ####
  return 0.0, float(upper)
####


def _failure(
  status: MocGlobalTransonicExpansionEulerInletStatus,
  request: MocGlobalTransonicExpansionEulerInletRequest,
  message: str,
) -> MocGlobalTransonicExpansionEulerInletResult:
  return MocGlobalTransonicExpansionEulerInletResult(
    status=status,
    request=request,
    message=message,
  )
####


def _replay_characteristic_state(
  fan: MocExpansionFanResult,
  point_m: tuple[float, float],
  tolerance_rad: float,
) -> tuple[CharacteristicState, float]:
  """Independently invert the fan's ``theta - mu`` ray relation."""

  if fan.source_point_m is None or not fan.source_states:
    raise ValueError('fan has no source rays for characteristic replay')
  ####
  source_states = fan.source_states
  gamma = float(source_states[0].gamma)
  invariant = float(source_states[0].k_plus)
  if any(
    abs(float(state.gamma) - gamma) > tolerance_rad
    or abs(float(state.k_plus) - invariant) > 10.0 * tolerance_rad
    for state in source_states
  ):
    raise ValueError('fan source rays do not retain one simple-wave invariant')
  ####
  lower = min(float(state.mach) for state in source_states)
  upper = max(float(state.mach) for state in source_states)
  ray_angle = atan2(
    point_m[1] - fan.source_point_m[1],
    point_m[0] - fan.source_point_m[0],
  )

  def ray_from_mach(mach: float) -> float:
    return invariant + prandtl_meyer_angle_rad(mach, gamma) - mach_angle_rad(mach)
  ####
  if not ray_from_mach(lower) <= ray_angle <= ray_from_mach(upper):
    raise ValueError('inlet face center lies outside the exact fan ray range')
  ####
  residual = float('inf')
  mach = 0.5 * (lower + upper)
  for _iteration in range(100):
    mach = 0.5 * (lower + upper)
    residual = ray_from_mach(mach) - ray_angle
    if abs(residual) <= tolerance_rad:
      break
    ####
    if residual < 0.0:
      lower = mach
    else:
      upper = mach
    ####
  else:
    raise ValueError('independent fan ray inversion did not converge')
  ####
  state = CharacteristicState(
    x_m=point_m[0],
    y_m=point_m[1],
    theta_rad=invariant + prandtl_meyer_angle_rad(mach, gamma),
    mach=mach,
    gamma=gamma,
  )
  return state, abs(residual)
####


def measure_global_transonic_expansion_euler_inlet(
  request: MocGlobalTransonicExpansionEulerInletRequest,
  profile: MocGlobalTransonicExpansionEulerInletProfile,
) -> MocGlobalTransonicExpansionEulerInletAudit:
  """Replay fan support, ray states, and conservative conversion."""

  if not isinstance(request, MocGlobalTransonicExpansionEulerInletRequest):
    raise TypeError('request must be a typed expansion Euler inlet request')
  ####
  if not isinstance(profile, MocGlobalTransonicExpansionEulerInletProfile):
    raise TypeError('profile must be a typed expansion Euler inlet profile')
  ####
  try:
    fan = _exact_source_fan(request)
  except (ArithmeticError, TypeError, ValueError) as error:
    return MocGlobalTransonicExpansionEulerInletAudit(
      status=MocGlobalTransonicExpansionEulerInletAuditStatus.SOURCE_LINEAGE_FAILURE,
      request=request,
      profile=profile,
      message=str(error),
    )
  ####
  fingerprint = request.source_closure_fingerprint
  if fingerprint is None or profile.source_closure_fingerprint != fingerprint:
    return MocGlobalTransonicExpansionEulerInletAudit(
      status=MocGlobalTransonicExpansionEulerInletAuditStatus.SOURCE_LINEAGE_FAILURE,
      request=request,
      profile=profile,
      message='profile fingerprint does not match its exact closure result',
    )
  ####
  try:
    lower, upper = _fan_cross_section_bounds(
      fan,
      request.cross_section_x_m,
      request.geometry_tolerance_m,
    )
  except (ArithmeticError, TypeError, ValueError) as error:
    return MocGlobalTransonicExpansionEulerInletAudit(
      status=MocGlobalTransonicExpansionEulerInletAuditStatus.CROSS_SECTION_FAILURE,
      request=request,
      profile=profile,
      source_lineage_verified=True,
      message=str(error),
    )
  ####
  expected_upper = upper
  expected_lower = lower
  spacing = (upper - lower) / request.transverse_cell_count
  coverage_verified = bool(
    len(profile.samples) == request.transverse_cell_count
    and abs(profile.cross_section_x_m - request.cross_section_x_m)
    <= request.position_tolerance_m
    and abs(profile.lower_ordinate_m - expected_lower)
    <= request.geometry_tolerance_m
    and abs(profile.upper_ordinate_m - expected_upper)
    <= request.geometry_tolerance_m
    and all(
      abs(sample.point_m[0] - request.cross_section_x_m)
      <= request.position_tolerance_m
      and abs(
        sample.point_m[1]
        - (lower + (sample.face_index + 0.5) * spacing)
      ) <= request.geometry_tolerance_m
      for sample in profile.samples
    )
  )
  if not coverage_verified:
    return MocGlobalTransonicExpansionEulerInletAudit(
      status=MocGlobalTransonicExpansionEulerInletAuditStatus.CROSS_SECTION_FAILURE,
      request=request,
      profile=profile,
      source_lineage_verified=True,
      cross_section_coverage_verified=False,
      message='profile does not cover the exact fan cross-section face frame',
    )
  ####
  state_verified = True
  conservative_verified = True
  fluxes_verified = True
  maximum_ray_residual = 0.0
  maximum_mach_residual = 0.0
  maximum_flow_angle_residual = 0.0
  maximum_gamma_residual = 0.0
  maximum_conservative_residual = 0.0
  maximum_entropy_residual = 0.0
  integrated_mass_flux = 0.0
  integrated_axial_momentum_flux = 0.0
  integrated_transverse_momentum_flux = 0.0
  integrated_total_energy_flux = 0.0
  gamma = float(fan.source_states[0].gamma)
  total_pressure = float(fan.total_pressure_Pa)
  total_temperature = request.reference_total_temperature_K
  gas_constant = request.gas_constant_J_kgK
  for sample in profile.samples:
    rho, rho_u, rho_v, total_energy_density = (
      sample.conservative_state_rho_rhou_rhov_E
    )
    velocity_u = rho_u / rho
    velocity_v = rho_v / rho
    pressure_from_conservative = (gamma - 1.0) * (
      total_energy_density
      - 0.5 * rho * (velocity_u**2 + velocity_v**2)
    )
    if pressure_from_conservative <= 0.0 or velocity_u <= 0.0:
      fluxes_verified = False
    ####
    integrated_mass_flux += rho_u * spacing
    integrated_axial_momentum_flux += (
      rho_u * velocity_u + pressure_from_conservative
    ) * spacing
    integrated_transverse_momentum_flux += rho_v * velocity_u * spacing
    integrated_total_energy_flux += (
      total_energy_density + pressure_from_conservative
    ) * velocity_u * spacing
    try:
      expected_state, ray_residual = _replay_characteristic_state(
        fan,
        sample.point_m,
        request.characteristic_tolerance_rad,
      )
    except (ArithmeticError, TypeError, ValueError):
      state_verified = False
      conservative_verified = False
      continue
    ####
    maximum_ray_residual = max(maximum_ray_residual, ray_residual)
    mach_residual = abs(sample.state.mach - expected_state.mach)
    flow_angle_residual = abs(
      sample.state.theta_rad - expected_state.theta_rad
    )
    gamma_residual = abs(sample.state.gamma - expected_state.gamma)
    maximum_mach_residual = max(maximum_mach_residual, mach_residual)
    maximum_flow_angle_residual = max(
      maximum_flow_angle_residual,
      flow_angle_residual,
    )
    maximum_gamma_residual = max(maximum_gamma_residual, gamma_residual)
    if (
      sample.state.mach <= 1.0
      or mach_residual > request.mach_tolerance
      or flow_angle_residual > request.characteristic_tolerance_rad
      or gamma_residual > request.gamma_tolerance
      or ray_residual > request.characteristic_tolerance_rad
    ):
      state_verified = False
    ####
    factor = 1.0 + 0.5 * (gamma - 1.0) * expected_state.mach**2
    pressure = total_pressure / factor ** (gamma / (gamma - 1.0))
    temperature = total_temperature / factor
    density = pressure / (gas_constant * temperature)
    sound_speed = sqrt(gamma * gas_constant * temperature)
    speed = expected_state.mach * sound_speed
    velocity_u = speed * cos(expected_state.theta_rad)
    velocity_v = speed * sin(expected_state.theta_rad)
    energy = pressure / (gamma - 1.0) + 0.5 * density * (
      velocity_u**2 + velocity_v**2
    )
    expected_conservative = (
      density,
      density * velocity_u,
      density * velocity_v,
      energy,
    )
    scales = (
      max(abs(density), 1.0e-12),
      max(density * sound_speed, 1.0e-12),
      max(density * sound_speed, 1.0e-12),
      max(abs(energy), pressure / (gamma - 1.0), 1.0e-12),
    )
    residuals = tuple(
      abs(actual - expected) / scale
      for actual, expected, scale in zip(
        sample.conservative_state_rho_rhou_rhov_E,
        expected_conservative,
        scales,
        strict=True,
      )
    )
    maximum_conservative_residual = max(
      maximum_conservative_residual,
      *residuals,
    )
    expected_entropy = pressure / density**gamma
    entropy_residual = abs(
      log(sample.entropy_proxy_p_over_rho_gamma / expected_entropy)
    )
    maximum_entropy_residual = max(maximum_entropy_residual, entropy_residual)
    if (
      sample.total_pressure_Pa != total_pressure
      or max(residuals) > request.conservative_state_tolerance
      or entropy_residual > request.conservative_state_tolerance
    ):
      conservative_verified = False
    ####
  ####
  if not state_verified:
    audit_status = MocGlobalTransonicExpansionEulerInletAuditStatus.STATE_FAILURE
  elif not fluxes_verified:
    audit_status = MocGlobalTransonicExpansionEulerInletAuditStatus.FLUX_FAILURE
  elif not conservative_verified:
    audit_status = (
      MocGlobalTransonicExpansionEulerInletAuditStatus.CONSERVATIVE_STATE_FAILURE
    )
  else:
    audit_status = MocGlobalTransonicExpansionEulerInletAuditStatus.VERIFIED
  ####
  return MocGlobalTransonicExpansionEulerInletAudit(
    status=audit_status,
    request=request,
    profile=profile,
    source_lineage_verified=True,
    cross_section_coverage_verified=True,
    characteristic_states_verified=state_verified,
    conservative_states_verified=conservative_verified,
    inlet_fluxes_verified=fluxes_verified,
    maximum_ray_angle_residual_rad=maximum_ray_residual,
    maximum_mach_residual=maximum_mach_residual,
    maximum_flow_angle_residual_rad=maximum_flow_angle_residual,
    maximum_gamma_residual=maximum_gamma_residual,
    integrated_mass_flux_kg_s_m=integrated_mass_flux,
    integrated_axial_momentum_flux_N_m=integrated_axial_momentum_flux,
    integrated_transverse_momentum_flux_N_m=(
      integrated_transverse_momentum_flux
    ),
    integrated_total_energy_flux_W_m=integrated_total_energy_flux,
    maximum_normalized_conservative_residual=maximum_conservative_residual,
    maximum_entropy_log_residual=maximum_entropy_residual,
    message=(
      'exact fan cross-section, conservative-state replay, forward normal '
      'flow, and integrated inlet-flux checks passed; global fan/contact '
      'coupling and downstream Euler closure remain open'
      if audit_status is MocGlobalTransonicExpansionEulerInletAuditStatus.VERIFIED
      else (
        'inlet conservative states do not provide positive pressure and '
        'forward normal flow'
        if audit_status is MocGlobalTransonicExpansionEulerInletAuditStatus.FLUX_FAILURE
        else 'fan inlet profile did not pass independent state/conservative replay'
      )
    ),
  )
####


def build_global_transonic_expansion_euler_inlet(
  request: MocGlobalTransonicExpansionEulerInletRequest,
) -> MocGlobalTransonicExpansionEulerInletResult:
  """Sample and independently audit one exact conservative fan inlet."""

  if not isinstance(request, MocGlobalTransonicExpansionEulerInletRequest):
    raise TypeError('request must be a typed expansion Euler inlet request')
  ####
  try:
    fan = _exact_source_fan(request)
  except (ArithmeticError, TypeError, ValueError) as error:
    return _failure(
      MocGlobalTransonicExpansionEulerInletStatus.SOURCE_LINEAGE_FAILURE,
      request,
      str(error),
    )
  ####
  try:
    lower, upper = _fan_cross_section_bounds(
      fan,
      request.cross_section_x_m,
      request.geometry_tolerance_m,
    )
  except (ArithmeticError, TypeError, ValueError) as error:
    return _failure(
      MocGlobalTransonicExpansionEulerInletStatus.CROSS_SECTION_FAILURE,
      request,
      str(error),
    )
  ####
  face_width = (upper - lower) / request.transverse_cell_count
  fan_total_pressure = fan.total_pressure_Pa
  if fan_total_pressure is None:
    return _failure(
      MocGlobalTransonicExpansionEulerInletStatus.SOURCE_LINEAGE_FAILURE,
      request,
      'exact expansion fan does not retain total pressure',
    )
  ####
  samples: list[MocGlobalTransonicExpansionEulerInletSample] = []
  for face_index in range(request.transverse_cell_count):
    point = (
      request.cross_section_x_m,
      lower + (face_index + 0.5) * face_width,
    )
    fan_sample = sample_source_point_expansion_fan(
      fan,
      point,
      position_tolerance_m=request.position_tolerance_m,
      characteristic_tolerance_rad=request.characteristic_tolerance_rad,
    )
    if not fan_sample.converged or fan_sample.state is None:
      return _failure(
        MocGlobalTransonicExpansionEulerInletStatus.FAN_SAMPLE_FAILURE,
        request,
        f'fan face {face_index} could not be sampled: {fan_sample.message}',
      )
    ####
    if fan_sample.state.mach <= 1.0:
      return _failure(
        MocGlobalTransonicExpansionEulerInletStatus.FAN_SAMPLE_FAILURE,
        request,
        f'fan face {face_index} is not a strictly supersonic Euler inlet state',
      )
    ####
    try:
      primitive = dimensionalize_characteristic_state(
        fan_sample.state,
        float(fan_total_pressure),
        request.reference_total_temperature_K,
        request.gas_constant_J_kgK,
      )
      samples.append(
        MocGlobalTransonicExpansionEulerInletSample(
          face_index=face_index,
          point_m=point,
          state=fan_sample.state,
          total_pressure_Pa=float(fan_total_pressure),
          conservative_state_rho_rhou_rhov_E=(
            primitive.conservative_state_rho_rhou_rhov_E
          ),
          entropy_proxy_p_over_rho_gamma=primitive.entropy_proxy,
          characteristic_ray_residual_rad=float(
            fan_sample.ray_angle_residual_rad or 0.0
          ),
        )
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _failure(
        MocGlobalTransonicExpansionEulerInletStatus.THERMODYNAMIC_FAILURE,
        request,
        f'fan face {face_index} dimensionalization failed: {error}',
      )
    ####
  ####
  fingerprint = request.source_closure_fingerprint
  if fingerprint is None:
    return _failure(
      MocGlobalTransonicExpansionEulerInletStatus.SOURCE_LINEAGE_FAILURE,
      request,
      'request does not retain a source closure fingerprint',
    )
  ####
  try:
    profile = MocGlobalTransonicExpansionEulerInletProfile(
      source_closure_fingerprint=fingerprint,
      cross_section_x_m=request.cross_section_x_m,
      lower_ordinate_m=lower,
      upper_ordinate_m=upper,
      samples=tuple(samples),
    )
  except (TypeError, ValueError) as error:
    return _failure(
      MocGlobalTransonicExpansionEulerInletStatus.CROSS_SECTION_FAILURE,
      request,
      f'fan inlet profile contract failed: {error}',
    )
  ####
  provisional = MocGlobalTransonicExpansionEulerInletResult(
    status=MocGlobalTransonicExpansionEulerInletStatus
    .INDEPENDENT_AUDIT_FAILURE,
    request=request,
    profile=profile,
    message='independent fan inlet audit has not run',
  )
  audit = measure_global_transonic_expansion_euler_inlet(request, profile)
  status = (
    MocGlobalTransonicExpansionEulerInletStatus.CONVERGED_RESEARCH_INLET_PROFILE
    if audit.converged
    else MocGlobalTransonicExpansionEulerInletStatus.INDEPENDENT_AUDIT_FAILURE
  )
  return replace(
    provisional,
    status=status,
    independent_measurement=audit,
    message=audit.message,
  )
####


def build_global_transonic_expansion_euler_downstream_request(
  inlet_result: MocGlobalTransonicExpansionEulerInletResult,
  *,
  downstream_length_m: float = 0.2,
  axial_cell_count: int = 12,
  cfl_number: float = 0.85,
  shape_relaxation: float = 0.35,
  pressure_shape_relaxation: float = 0.20,
  outlet_boundary_mode: MocReflectedDomainCoupledEulerOutletBoundaryMode = (
    MocReflectedDomainCoupledEulerOutletBoundaryMode
    .CHARACTERISTIC_PRESSURE_RESEARCH
  ),
  max_pseudo_iterations: int = 1200,
  max_shape_iterations: int = 18,
  euler_residual_tolerance: float = 5.0e-4,
  continuation_initial_state_seed: (
    MocCoupledEulerContinuationInitialStateSeed | None
  ) = None,
) -> MocReflectedDomainCoupledEulerFreeBoundaryRequest:
  """Build a separate downstream Euler request at the exact fan plane.

  The retained mixed-regime request supplies the exact upstream closure and
  ambient context.  The coupled solver's dedicated source-fan mode takes its
  actual mesh origin and every inlet face state from ``inlet_result``; it does
  not reuse the earlier control-section coordinates or interpolate that
  control section onto the fan. An optional same-fidelity restart seed is
  initialization data only and must retain this exact inlet and ambient
  outlet target. The characteristic outlet mode applies that pressure datum
  only on subsonic outward faces and uses the interior Euler flux on
  supersonic outward faces.
  """

  if not isinstance(inlet_result, MocGlobalTransonicExpansionEulerInletResult):
    raise TypeError('inlet_result must be a typed audited fan inlet result')
  ####
  if not inlet_result.converged or inlet_result.profile is None:
    raise ValueError('downstream request requires a converged audited fan inlet')
  ####
  inlet_request = inlet_result.request
  closure_result = inlet_request.closure_result
  transonic_request = closure_result.request
  if transonic_request is None:
    raise ValueError('fan inlet closure result retains no exact source request')
  ####
  profile = inlet_result.profile
  inlet_height = profile.upper_ordinate_m - profile.lower_ordinate_m
  if not isfinite(inlet_height) or inlet_height <= 0.0:
    raise ValueError('fan inlet profile has no positive cross-section height')
  ####
  mixed_request = build_reflected_domain_mixed_regime_boundary_request(
    transonic_request.closure,
    ambient_pressure_Pa=transonic_request.ambient_pressure_Pa,
    downstream_length_m=downstream_length_m,
    initial_outlet_height_m=inlet_height,
    control_section_height_m=inlet_height,
    control_section_sample_count=len(profile.samples),
  )
  return build_reflected_domain_coupled_euler_free_boundary_request(
    mixed_request,
    reference_total_temperature_K=inlet_request.reference_total_temperature_K,
    gas_constant_J_kgK=inlet_request.gas_constant_J_kgK,
    axial_cell_count=axial_cell_count,
    transverse_cell_count=len(profile.samples),
    cfl_number=cfl_number,
    shape_relaxation=shape_relaxation,
    pressure_shape_relaxation=pressure_shape_relaxation,
    max_pseudo_iterations=max_pseudo_iterations,
    max_shape_iterations=max_shape_iterations,
    euler_residual_tolerance=euler_residual_tolerance,
    outlet_static_pressure_Pa=transonic_request.ambient_pressure_Pa,
    outlet_boundary_mode=outlet_boundary_mode,
    downstream_length_m=downstream_length_m,
    continuation_initial_state_seed=continuation_initial_state_seed,
    inlet_boundary_mode=(
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_SOURCE_EXPANSION_FAN_PROFILE
    ),
    source_expansion_fan_inlet_result=inlet_result,
    source=(
      'solver-owned-exact-source-expansion-fan-to-downstream-euler-v1'
    ),
  )
####
