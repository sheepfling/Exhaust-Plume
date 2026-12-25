"""Bounded global-to-coupled downstream continuation for the MOC lane.

The global reflected closure and the constant-gamma coupled Euler field are
separate solver lanes.  This module binds them for one explicit research
candidate and retains the independent mixed-regime reference and coupled-field
audits.  The candidate is not a canonical global closure: the downstream field
does not feed its pressure and characteristic response back into the upstream
shock solve, so ``global_coupling_verified`` remains false by construction.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import Enum
from math import atan2, cos, hypot, isfinite, sin, sqrt
from typing import TYPE_CHECKING, Any

from exhaust_plume.models.moc.chain import (
  MocChainTerminationDecision,
  MocChainTerminationReason,
)
from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  MocReflectedDomainCoupledEulerFreeBoundaryResult,
  MocReflectedDomainCoupledEulerFreeBoundaryStatus,
  MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode,
  MocReflectedDomainCoupledEulerFreeBoundaryFluxMode,
  MocReflectedDomainCoupledEulerCenterlineFluxMode,
  MocReflectedDomainCoupledEulerInletBoundaryMode,
  MocReflectedDomainCoupledEulerOutletBoundaryMode,
  MocCoupledEulerContinuationInitialStateSeed,
  build_reflected_domain_coupled_euler_free_boundary_request,
  solve_reflected_domain_coupled_euler_free_boundary,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainDownstreamBoundaryResult,
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.models.moc.physical_field_euler_reconciliation import (
  MocPhysicalFieldEulerBoundaryPressureTarget,
)
from exhaust_plume.models.moc.field_continuation import (
  MocPhysicalFieldContinuationProfileRequest,
  MocPhysicalFieldContinuationProfileResult,
  build_moc_physical_field_continuation_profile,
)
from exhaust_plume.models.moc.physical_field_shock_front import (
  MocPhysicalFieldShockFrontConditionRequest,
  MocPhysicalFieldShockFrontConditionResult,
  build_moc_physical_field_shock_front_condition,
)
from exhaust_plume.models.moc.reflected_domain_mixed_regime import (
  MocReflectedDomainMixedRegimeBoundaryRequest,
  MocReflectedDomainMixedRegimeBoundaryResult,
  build_reflected_domain_mixed_regime_boundary_request,
  solve_reflected_domain_mixed_regime_boundary,
)
from exhaust_plume.models.moc.transonic_interface import (
  MocTransonicShockInterfaceFieldPlacementRequest,
  MocTransonicShockInterfaceFieldPlacementResult,
  build_moc_transonic_shock_interface_profile_from_field_placement,
)

if TYPE_CHECKING:
  from exhaust_plume.validation.moc_coupled_euler_pressure_outlet_face_audit import (
    MocCoupledEulerCharacteristicOutletFaceAudit,
  )
  from exhaust_plume.validation.moc_global_transonic_expansion_euler_inlet import (
    MocGlobalTransonicExpansionEulerInletResult,
  )
####

__all__ = (
  'MocReflectedDomainGlobalCoupledDownstreamStatus',
  'MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus',
  'MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceSample',
  'MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace',
  'MocReflectedDomainGlobalPhysicalFieldHandoff',
  'MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile',
  'MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile',
  'MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus',
  'MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse',
  'GLOBAL_COUPLED_DOWNSTREAM_FLOW_TANGENT_RESPONSE_MODEL',
  'GLOBAL_COUPLED_DOWNSTREAM_STATE_RESIDUAL_CHANNELS',
  'GLOBAL_COUPLED_DOWNSTREAM_PHYSICAL_STATE_RESIDUAL_CHANNELS',
  'MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus',
  'MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal',
  'GLOBAL_COUPLED_DOWNSTREAM_UPSTREAM_FEEDBACK_CONSUMER_MODEL',
  'MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus',
  'MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult',
  'build_reflected_domain_global_coupled_downstream_boundary_pressure_profile',
  'build_reflected_domain_global_coupled_downstream_boundary_geometry_profile',
  'build_reflected_domain_global_coupled_downstream_boundary_profiles_from_pressure_target',
  'build_reflected_domain_global_coupled_downstream_feedback_pressure_profile',
  'build_reflected_domain_global_coupled_downstream_signed_free_boundary_pressure_profile',
  'build_reflected_domain_global_coupled_downstream_feedback_geometry_profile',
  'build_reflected_domain_global_coupled_downstream_signed_free_boundary_geometry_profile',
  'build_reflected_domain_global_coupled_downstream_upstream_feedback_proposal',
  'build_reflected_domain_global_coupled_downstream_boundary_trace',
  'measure_reflected_domain_global_coupled_downstream_boundary_response',
  'MocReflectedDomainGlobalCoupledDownstreamResult',
  'consume_reflected_domain_global_coupled_downstream_upstream_feedback_proposal',
  'build_reflected_domain_global_solver_owned_transonic_interface_placement',
  'build_reflected_domain_global_solver_owned_physical_field_handoff',
  'solve_reflected_domain_global_coupled_downstream',
)


GLOBAL_COUPLED_DOWNSTREAM_MODEL = (
  'research-global-coupled-euler-downstream-candidate'
)
GLOBAL_COUPLED_DOWNSTREAM_BOUNDARY_RESPONSE_MODEL = (
  'research-global-coupled-downstream-boundary-response-v1'
)
GLOBAL_COUPLED_DOWNSTREAM_FLOW_TANGENT_RESPONSE_MODEL = (
  'research-global-coupled-downstream-flow-tangent-response-v1'
)
GLOBAL_COUPLED_DOWNSTREAM_BOUNDARY_PRESSURE_PROFILE_MODEL = (
  'research-global-coupled-downstream-boundary-pressure-profile-v1'
)
GLOBAL_COUPLED_DOWNSTREAM_UPSTREAM_FEEDBACK_PROPOSAL_MODEL = (
  'research-global-coupled-downstream-upstream-feedback-proposal-v1'
)


def _select_default_inlet_boundary_mode(
  mach_values: tuple[float, ...],
) -> MocReflectedDomainCoupledEulerInletBoundaryMode:
  """Choose a single inlet law only when the complete trace has one regime."""

  values = tuple(float(value) for value in mach_values)
  if not values or any(not isfinite(value) or value < 0.0 for value in values):
    raise ValueError('automatic inlet selection requires finite nonnegative Mach values')
  ####
  if all(value < 1.0 for value in values):
    return MocReflectedDomainCoupledEulerInletBoundaryMode.SUBSONIC_CHARACTERISTIC
  ####
  if all(value > 1.0 for value in values):
    return MocReflectedDomainCoupledEulerInletBoundaryMode.FULL_STATE_RUSANOV
  ####
  raise ValueError(
    'automatic inlet selection requires a strictly subsonic or strictly '
    'supersonic trace; mixed or sonic traces need a dedicated characteristic '
    'boundary map'
  )
####
GLOBAL_COUPLED_DOWNSTREAM_UPSTREAM_FEEDBACK_CONSUMER_MODEL = (
  'research-global-coupled-downstream-upstream-feedback-consumer-v1'
)
GLOBAL_COUPLED_DOWNSTREAM_BOUNDARY_TRACE_MODEL = (
  'research-global-coupled-euler-free-boundary-trace-v1'
)
GLOBAL_COUPLED_DOWNSTREAM_STATE_RESIDUAL_CHANNELS = (
  'conservative_mass',
  'conservative_streamwise_momentum',
  'conservative_transverse_momentum',
  'conservative_energy',
  'conservative_euler',
  'free_boundary_pressure',
  'free_boundary_normal_velocity',
  'centerline_normal_velocity',
  'free_boundary_shape',
  'entropy_transport',
)
GLOBAL_COUPLED_DOWNSTREAM_PHYSICAL_STATE_RESIDUAL_CHANNELS = (
  'conservative_mass',
  'conservative_streamwise_momentum',
  'conservative_transverse_momentum',
  'conservative_energy',
  'conservative_euler',
  'free_boundary_pressure',
  'free_boundary_normal_velocity',
  'centerline_boundary_equation',
  'free_boundary_shape',
  'entropy_transport',
)
_COUPLED_EULER_ENTROPY_TRANSPORT_TOLERANCE = 5.0e-2


class MocReflectedDomainGlobalCoupledDownstreamStatus(str, Enum):
  """Outcome of one bound global-to-coupled downstream candidate."""

  CONVERGED_LOCAL_COUPLED_FIELD = (
    'converged-local-global-coupled-downstream-field'
  )
  INVALID_INPUT = 'invalid_input'
  UPSTREAM_CLOSURE_FAILURE = 'global-coupled-downstream-upstream-failure'
  MIXED_REGIME_REQUEST_FAILURE = (
    'global-coupled-downstream-mixed-regime-request-failure'
  )
  PHYSICAL_FIELD_HANDOFF_FAILURE = (
    'global-coupled-downstream-physical-field-handoff-failure'
  )
  COUPLED_SOLVER_FAILURE = 'global-coupled-downstream-solver-failure'
  INDEPENDENT_AUDIT_FAILURE = (
    'global-coupled-downstream-independent-audit-failure'
  )
####


class MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus(str, Enum):
  """Outcome of comparing the downstream field with its global neighbor."""

  CONVERGED_LOCAL_OVERLAP = 'converged-local-downstream-boundary-overlap'
  INVALID_INPUT = 'invalid_input'
  UPSTREAM_BOUNDARY_FAILURE = 'downstream-boundary-upstream-reference-failure'
  COUPLED_FIELD_FAILURE = 'downstream-boundary-coupled-field-failure'
  COVERAGE_FAILURE = 'downstream-boundary-overlap-coverage-failure'
  RESIDUAL_FAILURE = 'downstream-boundary-overlap-residual-failure'
####


class MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus(
  str, Enum
):
  """Outcome of packaging a covered response for a future global re-solve."""

  READY_FOR_GLOBAL_RESOLVE = 'ready-for-global-resolve'
  READY_FOR_GLOBAL_RESOLVE_WITH_OPEN_RESPONSE = (
    'ready-for-global-resolve-with-open-response'
  )
  INVALID_INPUT = 'invalid_input'
  COVERAGE_FAILURE = 'upstream-feedback-coverage-failure'
  RESPONSE_FAILURE = 'upstream-feedback-response-failure'
####


class MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus(
  str, Enum
):
  """Outcome of consuming one upstream proposal in the coupled solver.

  Consumption here means that the downstream research solver received exact
  pressure and geometry profiles derived from the proposal.  It does not mean
  that the upstream global equations were re-solved or that the boundary
  became canonical.
  """

  CONSUMED_BY_COUPLED_DOWNSTREAM = (
    'consumed-by-global-coupled-downstream-research-solver'
  )
  INVALID_INPUT = 'invalid_input'
  PROPOSAL_NOT_READY = 'upstream-feedback-proposal-not-ready'
  PROFILE_FAILURE = 'upstream-feedback-profile-failure'
  SOLVER_FAILURE = 'upstream-feedback-coupled-downstream-solver-failure'
####


class MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus(str, Enum):
  """Outcome of reconstructing a physical trace on the coupled boundary."""

  CONVERGED_LOCAL_TRACE = 'converged-local-coupled-boundary-trace'
  INVALID_INPUT = 'invalid_input'
  LINEAGE_FAILURE = 'coupled-boundary-trace-lineage-failure'
  FIELD_NOT_READY = 'coupled-boundary-trace-field-not-ready'
  TRACE_RESIDUAL_FAILURE = 'coupled-boundary-trace-residual-failure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceSample:
  """A full-state sample reconstructed at one free-boundary node.

  The coupled Euler mesh stores conservative states at cell centers.  The
  trace uses the adjacent top-row conservative state at the two endpoints and
  their conservative average at interior nodes.  That reconstruction is
  explicit in the model name and is never presented as a canonical wall
  state or as a supersonic MOC ``CharacteristicState``.
  """

  point_m: tuple[float, float]
  conservative_state: tuple[float, float, float, float]
  density_kg_m3: float
  velocity_u_m_s: float
  velocity_v_m_s: float
  static_pressure_Pa: float
  temperature_K: float
  mach: float
  total_pressure_Pa: float
  entropy_proxy: float
  flow_angle_rad: float
  gamma: float

  def __post_init__(self) -> None:
    point = (float(self.point_m[0]), float(self.point_m[1]))
    if any(not isfinite(value) for value in point):
      raise ValueError('point_m must contain finite coordinates')
    ####
    conservative_state = tuple(float(value) for value in self.conservative_state)
    if len(conservative_state) != 4 or any(
      not isfinite(value) for value in conservative_state
    ):
      raise ValueError('conservative_state must contain four finite values')
    ####
    for name in (
      'density_kg_m3',
      'static_pressure_Pa',
      'temperature_K',
      'total_pressure_Pa',
      'entropy_proxy',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    for name in (
      'velocity_u_m_s',
      'velocity_v_m_s',
      'mach',
      'flow_angle_rad',
      'gamma',
    ):
      value = float(getattr(self, name))
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, value)
    ####
    if self.mach < 0.0:
      raise ValueError('mach must be nonnegative')
    ####
    if self.gamma <= 1.0:
      raise ValueError('gamma must be greater than one')
    ####
    object.__setattr__(self, 'point_m', point)
    object.__setattr__(self, 'conservative_state', conservative_state)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'point_m': list(self.point_m),
      'conservative_state': list(self.conservative_state),
      'density_kg_m3': self.density_kg_m3,
      'velocity_u_m_s': self.velocity_u_m_s,
      'velocity_v_m_s': self.velocity_v_m_s,
      'static_pressure_Pa': self.static_pressure_Pa,
      'temperature_K': self.temperature_K,
      'mach': self.mach,
      'total_pressure_Pa': self.total_pressure_Pa,
      'entropy_proxy': self.entropy_proxy,
      'flow_angle_rad': self.flow_angle_rad,
      'gamma': self.gamma,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace:
  """Explicit local evidence for the coupled-Euler free-boundary seam.

  This trace is deliberately separate from
  ``MocReflectedDomainDownstreamBoundaryResult``.  The latter is a supersonic
  MOC frontier made of ``CharacteristicState`` values; the coupled field can
  be subsonic and therefore needs a full primitive/conservative-state trace.
  Keeping these contracts separate prevents a local Euler boundary sample
  from being silently promoted into a canonical MOC boundary.
  """

  status: MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus
  model: str
  source_closure_fingerprint: str | None
  samples: tuple[MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceSample, ...] = ()
  pressure_residuals_Pa: tuple[float, ...] = ()
  signed_pressure_residuals_Pa: tuple[float, ...] = ()
  pressure_residual_fractions: tuple[float, ...] = ()
  normal_velocity_residuals_m_s: tuple[float, ...] = ()
  signed_normal_velocity_residuals_m_s: tuple[float, ...] = ()
  normal_velocity_residual_fractions: tuple[float, ...] = ()
  centerline_normal_velocity_residuals_m_s: tuple[float, ...] = ()
  tangent_residuals_rad: tuple[float, ...] = ()
  geometry_verified: bool = False
  state_samples_verified: bool = False
  field_audit_verified: bool = False
  boundary_condition_verified: bool = False
  centerline_condition_verified: bool = False
  residuals_verified: bool = False
  pressure_tolerance_fraction: float = 0.10
  normal_velocity_tolerance_fraction: float = 0.05
  centerline_normal_velocity_tolerance_fraction: float = 0.05
  tangent_tolerance_rad: float = 5.0e-2
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus,
    ):
      raise TypeError(
        'status must be a '
        'MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus'
      )
    ####
    model = str(self.model)
    if not model:
      raise ValueError('model must be a non-empty string')
    ####
    if self.source_closure_fingerprint is not None:
      fingerprint = str(self.source_closure_fingerprint)
      if not fingerprint:
        raise ValueError('source_closure_fingerprint must be non-empty when supplied')
      ####
      object.__setattr__(self, 'source_closure_fingerprint', fingerprint)
    ####
    samples = tuple(self.samples)
    if any(
      not isinstance(
        sample,
        MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceSample,
      )
      for sample in samples
    ):
      raise TypeError(
        'samples must contain '
        'MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceSample values'
      )
    ####
    object.__setattr__(self, 'samples', samples)
    for name in (
      'pressure_residuals_Pa',
      'pressure_residual_fractions',
      'normal_velocity_residuals_m_s',
      'normal_velocity_residual_fractions',
      'centerline_normal_velocity_residuals_m_s',
      'tangent_residuals_rad',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if any(not isfinite(value) or value < 0.0 for value in values):
        raise ValueError(f'{name} must contain finite nonnegative values')
      ####
      object.__setattr__(self, name, values)
    ####
    for name in (
      'signed_pressure_residuals_Pa',
      'signed_normal_velocity_residuals_m_s',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if any(not isfinite(value) for value in values):
        raise ValueError(f'{name} must contain finite values')
      ####
      object.__setattr__(self, name, values)
    ####
    sample_count = len(samples)
    if sample_count and (
      len(self.pressure_residuals_Pa) != sample_count
      or len(self.signed_pressure_residuals_Pa) != sample_count
      or len(self.pressure_residual_fractions) != sample_count
    ):
      raise ValueError(
        'pressure residual channels must align with boundary samples'
      )
    ####
    if sample_count and (
      len(self.normal_velocity_residuals_m_s) != sample_count - 1
      or len(self.signed_normal_velocity_residuals_m_s) != sample_count - 1
      or len(self.normal_velocity_residual_fractions) != sample_count - 1
      or len(self.centerline_normal_velocity_residuals_m_s) != sample_count - 1
      or len(self.tangent_residuals_rad) != sample_count - 1
    ):
      raise ValueError(
        'normal-velocity and tangent residual channels must align with '
        'boundary segments'
      )
    ####
    for name in (
      'pressure_tolerance_fraction',
      'normal_velocity_tolerance_fraction',
      'centerline_normal_velocity_tolerance_fraction',
      'tangent_tolerance_rad',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    for name in (
      'geometry_verified',
      'state_samples_verified',
      'field_audit_verified',
      'boundary_condition_verified',
      'centerline_condition_verified',
      'residuals_verified',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    object.__setattr__(self, 'model', model)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def sample_count(self) -> int:
    return len(self.samples)
  ####

  @property
  def local_trace_verified(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus
      .CONVERGED_LOCAL_TRACE
      and self.sample_count >= 2
      and self.geometry_verified
      and self.state_samples_verified
      and self.field_audit_verified
      and self.boundary_condition_verified
      and self.centerline_condition_verified
      and self.residuals_verified
    )
  ####

  @property
  def canonical_free_boundary_verified(self) -> bool:
    return False
  ####

  @property
  def downstream_boundary_closure_verified(self) -> bool:
    return False
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    return True
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'model': self.model,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'sample_count': self.sample_count,
      'samples': [sample.as_report() for sample in self.samples],
      'pressure_residuals_Pa': list(self.pressure_residuals_Pa),
      'signed_pressure_residuals_Pa': list(self.signed_pressure_residuals_Pa),
      'pressure_residual_fractions': list(self.pressure_residual_fractions),
      'normal_velocity_residuals_m_s': list(
        self.normal_velocity_residuals_m_s
      ),
      'signed_normal_velocity_residuals_m_s': list(
        self.signed_normal_velocity_residuals_m_s
      ),
      'normal_velocity_residual_fractions': list(
        self.normal_velocity_residual_fractions
      ),
      'centerline_normal_velocity_residuals_m_s': list(
        self.centerline_normal_velocity_residuals_m_s
      ),
      'tangent_residuals_rad': list(self.tangent_residuals_rad),
      'geometry_verified': self.geometry_verified,
      'state_samples_verified': self.state_samples_verified,
      'field_audit_verified': self.field_audit_verified,
      'boundary_condition_verified': self.boundary_condition_verified,
      'centerline_condition_verified': self.centerline_condition_verified,
      'residuals_verified': self.residuals_verified,
      'local_trace_verified': self.local_trace_verified,
      'canonical_free_boundary_verified': self.canonical_free_boundary_verified,
      'downstream_boundary_closure_verified': (
        self.downstream_boundary_closure_verified
      ),
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'pressure_tolerance_fraction': self.pressure_tolerance_fraction,
      'normal_velocity_tolerance_fraction': (
        self.normal_velocity_tolerance_fraction
      ),
      'centerline_normal_velocity_tolerance_fraction': (
        self.centerline_normal_velocity_tolerance_fraction
      ),
      'tangent_tolerance_rad': self.tangent_tolerance_rad,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalPhysicalFieldHandoff:
  """Solver-owned exact field handoff prepared for the coupled lane.

  The placement, continuation profile, and neighboring shock-front condition
  are all derived from one retained global physical field.  This object is a
  contract seam only: consuming it does not establish global feedback,
  canonical mixed-regime closure, or a production claim.
  """

  placement: MocTransonicShockInterfaceFieldPlacementResult
  continuation_profile: MocPhysicalFieldContinuationProfileResult
  shock_front_condition: MocPhysicalFieldShockFrontConditionResult
  independent_measurement: Any | None = None

  def __post_init__(self) -> None:
    if not isinstance(
      self.placement,
      MocTransonicShockInterfaceFieldPlacementResult,
    ):
      raise TypeError(
        'placement must be a '
        'MocTransonicShockInterfaceFieldPlacementResult'
      )
    ####
    if not isinstance(
      self.continuation_profile,
      MocPhysicalFieldContinuationProfileResult,
    ):
      raise TypeError(
        'continuation_profile must be a '
        'MocPhysicalFieldContinuationProfileResult'
      )
    ####
    if not isinstance(
      self.shock_front_condition,
      MocPhysicalFieldShockFrontConditionResult,
    ):
      raise TypeError(
        'shock_front_condition must be a '
        'MocPhysicalFieldShockFrontConditionResult'
      )
    ####
  ####

  @property
  def converged(self) -> bool:
    """Whether every derived handoff component passed its own audit."""

    audit = self.independent_measurement
    return bool(
      self.placement.converged
      and self.continuation_profile.converged
      and self.shock_front_condition.converged
      and audit is not None
      and bool(getattr(audit, 'converged', False))
    )
  ####

  @property
  def physical_closure_verified(self) -> bool:
    """A shared-field handoff does not close the downstream free boundary."""

    return False
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    """Keep this exact handoff below chain promotion."""

    return True
  ####

  @property
  def production_claim_allowed(self) -> bool:
    """The handoff is research-only evidence."""

    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'converged': self.converged,
      'placement': self.placement.as_report(),
      'continuation_profile': self.continuation_profile.as_report(),
      'shock_front_condition': self.shock_front_condition.as_report(),
      'independent_measurement': (
        None
        if self.independent_measurement is None
        or not hasattr(self.independent_measurement, 'as_report')
        else self.independent_measurement.as_report()
      ),
      'claim_status': (
        'research-only-solver-owned-global-physical-field-handoff; '
        'shared-field lineage is independently audited; global-feedback, '
        'canonical mixed-regime closure, refinement, and external validation '
        'remain open'
      ),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile:
  """A solver-owned pressure handoff aligned to coupled cell columns.

  The profile is sampled only inside the retained global boundary domain.  A
  response-derived profile may apply a bounded correction to the global
  pressure, but it remains a research handoff: it does not establish an
  upstream global re-solve, canonical closure, or production validity.
  """

  source_closure_fingerprint: str
  x_stations_m: tuple[float, ...]
  pressure_Pa: tuple[float, ...]
  source: str = GLOBAL_COUPLED_DOWNSTREAM_BOUNDARY_PRESSURE_PROFILE_MODEL
  source_response_status: str | None = None
  pressure_correction_fraction: float = 0.0
  coverage_verified: bool = True

  def __post_init__(self) -> None:
    fingerprint = str(self.source_closure_fingerprint)
    if not fingerprint:
      raise ValueError('source_closure_fingerprint must be non-empty')
    ####
    x_stations = tuple(float(value) for value in self.x_stations_m)
    pressures = tuple(float(value) for value in self.pressure_Pa)
    if not x_stations or len(x_stations) != len(pressures):
      raise ValueError(
        'x_stations_m and pressure_Pa must contain the same non-empty profile'
      )
    ####
    if any(not isfinite(value) for value in x_stations):
      raise ValueError('x_stations_m must contain finite values')
    ####
    if any(
      second <= first for first, second in zip(x_stations, x_stations[1:])
    ):
      raise ValueError('x_stations_m must be strictly downstream ordered')
    ####
    if any(not isfinite(value) or value <= 0.0 for value in pressures):
      raise ValueError('pressure_Pa must contain finite positive values')
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    if self.source_response_status is not None:
      response_status = str(self.source_response_status)
      if not response_status:
        raise ValueError('source_response_status must be non-empty when supplied')
      ####
      object.__setattr__(self, 'source_response_status', response_status)
    ####
    correction_fraction = float(self.pressure_correction_fraction)
    if (
      not isfinite(correction_fraction)
      or correction_fraction < 0.0
      or correction_fraction > 1.0
    ):
      raise ValueError('pressure_correction_fraction must be in [0, 1]')
    ####
    if not isinstance(self.coverage_verified, bool):
      raise TypeError('coverage_verified must be a bool')
    ####
    object.__setattr__(self, 'source_closure_fingerprint', fingerprint)
    object.__setattr__(self, 'x_stations_m', x_stations)
    object.__setattr__(self, 'pressure_Pa', pressures)
    object.__setattr__(self, 'source', source)
    object.__setattr__(self, 'pressure_correction_fraction', correction_fraction)
  ####

  @property
  def profile_verified(self) -> bool:
    return bool(self.coverage_verified)
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': GLOBAL_COUPLED_DOWNSTREAM_BOUNDARY_PRESSURE_PROFILE_MODEL,
      'source': self.source,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'x_stations_m': self.x_stations_m,
      'pressure_Pa': self.pressure_Pa,
      'source_response_status': self.source_response_status,
      'pressure_correction_fraction': self.pressure_correction_fraction,
      'coverage_verified': self.coverage_verified,
      'profile_verified': self.profile_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'claim_status': (
        'research-only-solver-owned-global-boundary-pressure-handoff; '
        'upstream feedback, canonical closure, refinement, and external '
        'validation remain open'
      ),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile:
  """A solver-owned free-boundary ordinate profile for coupled consumption.

  The profile is sampled from the exact retained global boundary at the
  coupled solver's boundary nodes.  It is deliberately separate from the
  pressure profile: a pressure correction cannot silently stand in for a
  geometric mismatch.  The coupled field may consume this profile only at
  the exact retained ``x`` stations; no regridding or extrapolation is
  implicit in the contract.
  """

  source_closure_fingerprint: str
  x_stations_m: tuple[float, ...]
  boundary_y_m: tuple[float, ...]
  lower_ordinate_m: float = 0.0
  source: str = (
    'research-global-coupled-downstream-response-geometry-feedback-v1'
  )
  coordinate_tolerance_m: float = 1.0e-3
  coverage_verified: bool = True
  source_response_status: str | None = None
  signed_normal_response_time_s: float | None = None
  geometry_correction_fraction: float = 0.0
  maximum_displacement_fraction: float = 0.25

  def __post_init__(self) -> None:
    fingerprint = str(self.source_closure_fingerprint)
    if not fingerprint:
      raise ValueError('source_closure_fingerprint must be non-empty')
    ####
    x_stations = tuple(float(value) for value in self.x_stations_m)
    boundary_y = tuple(float(value) for value in self.boundary_y_m)
    if len(x_stations) < 2 or len(x_stations) != len(boundary_y):
      raise ValueError(
        'x_stations_m and boundary_y_m must contain the same ordered profile '
        'with at least two nodes'
      )
    ####
    if any(not isfinite(value) for value in (*x_stations, *boundary_y)):
      raise ValueError(
        'x_stations_m and boundary_y_m must contain finite values'
      )
    ####
    if any(
      second <= first for first, second in zip(x_stations, x_stations[1:])
    ):
      raise ValueError('x_stations_m must be strictly downstream ordered')
    ####
    lower_ordinate = float(self.lower_ordinate_m)
    if not isfinite(lower_ordinate):
      raise ValueError('lower_ordinate_m must be finite')
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    tolerance = float(self.coordinate_tolerance_m)
    if not isfinite(tolerance) or tolerance <= 0.0:
      raise ValueError(
        'coordinate_tolerance_m must be finite and positive'
      )
    ####
    if not isinstance(self.coverage_verified, bool):
      raise TypeError('coverage_verified must be a bool')
    ####
    if self.source_response_status is not None:
      response_status = str(self.source_response_status)
      if not response_status:
        raise ValueError('source_response_status must be non-empty when supplied')
      ####
      object.__setattr__(self, 'source_response_status', response_status)
    ####
    response_time = self.signed_normal_response_time_s
    if response_time is not None:
      response_time = float(response_time)
      if not isfinite(response_time) or response_time <= 0.0:
        raise ValueError(
          'signed_normal_response_time_s must be finite and positive when '
          'supplied'
        )
      ####
      object.__setattr__(self, 'signed_normal_response_time_s', response_time)
    ####
    correction_fraction = float(self.geometry_correction_fraction)
    if (
      not isfinite(correction_fraction)
      or correction_fraction < 0.0
      or correction_fraction > 1.0
    ):
      raise ValueError('geometry_correction_fraction must be in [0, 1]')
    ####
    maximum_displacement_fraction = float(self.maximum_displacement_fraction)
    if (
      not isfinite(maximum_displacement_fraction)
      or maximum_displacement_fraction <= 0.0
      or maximum_displacement_fraction > 1.0
    ):
      raise ValueError(
        'maximum_displacement_fraction must be finite and in (0, 1]'
      )
    ####
    if correction_fraction > 0.0 and response_time is None:
      raise ValueError(
        'a nonzero geometry_correction_fraction requires the signed normal '
        'response time'
      )
    ####
    object.__setattr__(
      self,
      'geometry_correction_fraction',
      correction_fraction,
    )
    object.__setattr__(
      self,
      'maximum_displacement_fraction',
      maximum_displacement_fraction,
    )
    object.__setattr__(self, 'source_closure_fingerprint', fingerprint)
    object.__setattr__(self, 'x_stations_m', x_stations)
    object.__setattr__(self, 'boundary_y_m', boundary_y)
    object.__setattr__(self, 'lower_ordinate_m', lower_ordinate)
    object.__setattr__(self, 'source', source)
    object.__setattr__(self, 'coordinate_tolerance_m', tolerance)
  ####

  @property
  def profile_verified(self) -> bool:
    return bool(self.coverage_verified)
  ####

  @property
  def signed_normal_response_consumed(self) -> bool:
    return bool(
      self.source_response_status is not None
      and self.signed_normal_response_time_s is not None
      and self.geometry_correction_fraction > 0.0
    )
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': 'research-global-coupled-downstream-boundary-geometry-profile-v1',
      'source': self.source,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'x_stations_m': self.x_stations_m,
      'boundary_y_m': self.boundary_y_m,
      'lower_ordinate_m': self.lower_ordinate_m,
      'coordinate_tolerance_m': self.coordinate_tolerance_m,
      'coverage_verified': self.coverage_verified,
      'source_response_status': self.source_response_status,
      'signed_normal_response_time_s': self.signed_normal_response_time_s,
      'geometry_correction_fraction': self.geometry_correction_fraction,
      'maximum_displacement_fraction': self.maximum_displacement_fraction,
      'signed_normal_response_consumed': self.signed_normal_response_consumed,
      'profile_verified': self.profile_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'claim_status': (
        'research-only-solver-owned-global-boundary-geometry-handoff; '
        'upstream feedback, canonical closure, refinement, and external '
        'validation remain open'
      ),
    }
  ####
####


def _interpolate_downstream_boundary(
  boundary: MocReflectedDomainDownstreamBoundaryResult,
  x_m: float,
  *,
  position_tolerance_m: float,
) -> tuple[float, float, float] | None:
  """Sample the retained global boundary without x extrapolation."""

  points = boundary.boundary_points_m
  states = boundary.boundary_states
  pressures = boundary.boundary_static_pressure_Pa
  if not (len(points) == len(states) == len(pressures) >= 2):
    return None
  ####
  if any(
    second[0] <= first[0] + position_tolerance_m
    for first, second in zip(points, points[1:])
  ):
    return None
  ####
  if x_m < points[0][0] - position_tolerance_m or x_m > points[-1][0] + position_tolerance_m:
    return None
  ####
  for index, (first_point, second_point) in enumerate(zip(points, points[1:])):
    if abs(x_m - first_point[0]) <= position_tolerance_m:
      return (
        float(first_point[1]),
        float(states[index].theta_rad),
        float(pressures[index]),
      )
    ####
    if x_m <= second_point[0] + position_tolerance_m:
      span = second_point[0] - first_point[0]
      if span <= position_tolerance_m:
        return None
      ####
      fraction = min(max((x_m - first_point[0]) / span, 0.0), 1.0)
      return (
        float(first_point[1] + fraction * (second_point[1] - first_point[1])),
        float(
          states[index].theta_rad
          + fraction * (states[index + 1].theta_rad - states[index].theta_rad)
        ),
        float(
          pressures[index]
          + fraction * (pressures[index + 1] - pressures[index])
        ),
      )
    ####
  ####
  if abs(x_m - points[-1][0]) <= position_tolerance_m:
    return (
      float(points[-1][1]),
      float(states[-1].theta_rad),
      float(pressures[-1]),
    )
  ####
  return None
####


def _reconstruct_coupled_boundary_flow_tangents(
  coupled_field: MocReflectedDomainCoupledEulerFreeBoundaryResult,
) -> tuple[float, ...] | None:
  """Reconstruct solver-owned flow angles on retained boundary nodes.

  The coupled field stores conservative states at cell centers.  The
  boundary response needs a physical state tangent, not the tangent of the
  free-boundary polyline.  Reconstruct the top-row state at the two endpoint
  nodes and the conservative average at interior nodes, matching the
  downstream trace contract.  This helper intentionally returns no channel
  when the rectangular state/node frame is incomplete.
  """

  request = coupled_field.request
  if request is None:
    return None
  ####
  try:
    axial_count = int(request.axial_cell_count)
    transverse_count = int(request.transverse_cell_count)
  except (TypeError, ValueError):
    return None
  ####
  points = tuple(coupled_field.free_boundary_points_m)
  states = tuple(coupled_field.conservative_states_by_cell)
  if (
    axial_count < 1
    or transverse_count < 1
    or len(points) != axial_count + 1
    or len(states) != axial_count * transverse_count
  ):
    return None
  ####
  top_states = tuple(
    states[column * transverse_count + transverse_count - 1]
    for column in range(axial_count)
  )

  def averaged_state(
    left: tuple[float, ...],
    right: tuple[float, ...],
  ) -> tuple[float, ...]:
    return tuple(
      0.5 * (float(first) + float(second))
      for first, second in zip(left, right, strict=True)
    )
  ####

  node_states = tuple(
    top_states[0]
    if node_index == 0
    else top_states[-1]
    if node_index == axial_count
    else averaged_state(top_states[node_index - 1], top_states[node_index])
    for node_index in range(axial_count + 1)
  )
  flow_tangents: list[float] = []
  for conservative_state in node_states:
    if len(conservative_state) != 4:
      return None
    ####
    density = float(conservative_state[0])
    if not isfinite(density) or density <= 0.0:
      return None
    ####
    velocity_u = float(conservative_state[1]) / density
    velocity_v = float(conservative_state[2]) / density
    if not isfinite(velocity_u) or not isfinite(velocity_v):
      return None
    ####
    flow_angle = atan2(velocity_v, velocity_u)
    if not isfinite(flow_angle):
      return None
    ####
    flow_tangents.append(flow_angle)
  ####
  return tuple(flow_tangents)
####


def build_reflected_domain_global_coupled_downstream_boundary_pressure_profile(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  x_stations_m: tuple[float, ...],
  *,
  position_tolerance_m: float = 1.0e-9,
) -> MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile:
  """Sample global boundary pressure at explicit coupled cell centers.

  The caller supplies the target cell-center abscissae so the request can
  retain exact mesh alignment.  Sampling outside the retained global field is
  rejected; no endpoint hold or extrapolation is introduced.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if not closure.converged or not closure.physical_closure_verified:
    raise ValueError(
      'global boundary pressure profile requires a locally verified global '
      'physical closure'
    )
  ####
  boundary = closure.downstream_boundary
  if boundary is None or not boundary.samples_available:
    raise ValueError(
      'global closure retained no downstream boundary samples for pressure '
      'profile construction'
    )
  ####
  tolerance = float(position_tolerance_m)
  if not isfinite(tolerance) or tolerance <= 0.0:
    raise ValueError('position_tolerance_m must be finite and positive')
  ####
  x_values = tuple(float(value) for value in x_stations_m)
  if not x_values:
    raise ValueError('x_stations_m must contain at least one cell center')
  ####
  if any(not isfinite(value) for value in x_values):
    raise ValueError('x_stations_m must contain finite values')
  ####
  if any(second <= first for first, second in zip(x_values, x_values[1:])):
    raise ValueError('x_stations_m must be strictly downstream ordered')
  ####
  pressures: list[float] = []
  for x_value in x_values:
    sample = _interpolate_downstream_boundary(
      boundary,
      x_value,
      position_tolerance_m=tolerance,
    )
    if sample is None:
      raise ValueError(
        'requested pressure-profile station lies outside the retained global '
        'boundary; no extrapolation was attempted'
      )
    ####
    pressures.append(float(sample[2]))
  ####
  return MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile(
    source_closure_fingerprint=moc_reflected_domain_global_physical_closure_fingerprint(
      closure
    ),
    x_stations_m=x_values,
    pressure_Pa=tuple(pressures),
    coverage_verified=True,
  )
####


def _ordered_profile_stations(
  values: tuple[float, ...],
  *,
  name: str,
  minimum_count: int,
) -> tuple[float, ...]:
  resolved = tuple(float(value) for value in values)
  if len(resolved) < minimum_count:
    raise ValueError(
      f'{name} must contain at least {minimum_count} stations'
    )
  ####
  if any(not isfinite(value) for value in resolved):
    raise ValueError(f'{name} must contain finite stations')
  ####
  if any(second <= first for first, second in zip(resolved, resolved[1:])):
    raise ValueError(f'{name} must be strictly downstream ordered')
  ####
  return resolved
####


def build_reflected_domain_global_coupled_downstream_boundary_geometry_profile(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  x_stations_m: tuple[float, ...],
  *,
  lower_ordinate_m: float = 0.0,
  position_tolerance_m: float = 1.0e-9,
  coordinate_tolerance_m: float = 1.0e-3,
) -> MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile:
  """Sample a solver-owned global boundary at exact coupled mesh nodes.

  This is the geometry companion to the direct global pressure-profile
  builder.  It is intentionally explicit about the lower ordinate and
  rejects stations outside the retained global boundary; no projection,
  endpoint hold, or frame translation is inferred.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if not closure.converged or not closure.physical_closure_verified:
    raise ValueError(
      'global boundary geometry profile requires a locally verified global '
      'physical closure'
    )
  ####
  boundary = closure.downstream_boundary
  if boundary is None or not boundary.samples_available:
    raise ValueError(
      'global closure retained no downstream boundary samples for geometry '
      'profile construction'
    )
  ####
  try:
    tolerance = float(position_tolerance_m)
    coordinate_tolerance = float(coordinate_tolerance_m)
    lower_ordinate = float(lower_ordinate_m)
  except (TypeError, ValueError) as error:
    raise ValueError('geometry profile tolerances and frame must be numeric') from error
  ####
  if not isfinite(tolerance) or tolerance <= 0.0:
    raise ValueError('position_tolerance_m must be finite and positive')
  ####
  if not isfinite(coordinate_tolerance) or coordinate_tolerance <= 0.0:
    raise ValueError('coordinate_tolerance_m must be finite and positive')
  ####
  if not isfinite(lower_ordinate):
    raise ValueError('lower_ordinate_m must be finite')
  ####
  x_values = _ordered_profile_stations(
    x_stations_m,
    name='x_stations_m',
    minimum_count=2,
  )
  boundary_y: list[float] = []
  for x_value in x_values:
    sample = _interpolate_downstream_boundary(
      boundary,
      x_value,
      position_tolerance_m=tolerance,
    )
    if sample is None:
      raise ValueError(
        'requested geometry-profile station lies outside the retained global '
        'boundary; no extrapolation was attempted'
      )
    ####
    boundary_y.append(float(sample[0]))
  ####
  return MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile(
    source_closure_fingerprint=(
      moc_reflected_domain_global_physical_closure_fingerprint(closure)
    ),
    x_stations_m=x_values,
    boundary_y_m=tuple(boundary_y),
    lower_ordinate_m=lower_ordinate,
    source='research-global-coupled-downstream-closure-geometry-v1',
    coordinate_tolerance_m=coordinate_tolerance,
    coverage_verified=True,
  )
####


def _interpolate_pressure_target_boundary_y(
  target: MocPhysicalFieldEulerBoundaryPressureTarget,
  x_m: float,
  *,
  position_tolerance_m: float,
) -> float | None:
  points = target.boundary_points_m
  stations = target.x_stations_m
  if len(points) != len(stations) or len(points) < 2:
    return None
  ####
  x_value = float(x_m)
  tolerance = float(position_tolerance_m)
  if (
    x_value < stations[0] - tolerance
    or x_value > stations[-1] + tolerance
  ):
    return None
  ####
  if any(
    abs(point[0] - station) > tolerance
    for point, station in zip(points, stations)
  ):
    raise ValueError(
      'pressure target boundary points must retain their declared station '
      'frame before coupled geometry consumption'
    )
  ####
  for index, (first, second) in enumerate(zip(stations, stations[1:])):
    if abs(x_value - first) <= tolerance:
      return float(points[index][1])
    ####
    if x_value <= second + tolerance:
      span = second - first
      if span <= tolerance:
        return None
      ####
      fraction = min(max((x_value - first) / span, 0.0), 1.0)
      return float(
        points[index][1]
        + fraction * (points[index + 1][1] - points[index][1])
      )
    ####
  ####
  if abs(x_value - stations[-1]) <= tolerance:
    return float(points[-1][1])
  ####
  return None
####


def build_reflected_domain_global_coupled_downstream_boundary_profiles_from_pressure_target(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  target: MocPhysicalFieldEulerBoundaryPressureTarget,
  pressure_x_stations_m: tuple[float, ...],
  geometry_x_stations_m: tuple[float, ...],
  *,
  lower_ordinate_m: float = 0.0,
  position_tolerance_m: float = 1.0e-8,
  coordinate_tolerance_m: float = 1.0e-3,
) -> tuple[
  MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile,
  MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile,
]:
  """Turn a typed pressure/geometry target into coupled solver profiles.

  The target must already be composed by the explicit overlay contract when
  a partial frontier packet is being consumed.  Both returned profiles are
  sampled only at the caller-declared coupled solver stations, retain the
  candidate closure fingerprint, and fail closed if either station frame is
  uncovered.  The profiles remain research-only handoffs.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if not closure.converged or not closure.physical_closure_verified:
    raise ValueError(
      'target-bound coupled profiles require a locally verified global '
      'physical closure'
    )
  ####
  if not isinstance(target, MocPhysicalFieldEulerBoundaryPressureTarget):
    raise TypeError(
      'target must be a MocPhysicalFieldEulerBoundaryPressureTarget'
    )
  ####
  try:
    tolerance = float(position_tolerance_m)
    lower_ordinate = float(lower_ordinate_m)
  except (TypeError, ValueError) as error:
    raise ValueError('target-bound profile tolerances and frame must be numeric') from error
  ####
  if not isfinite(tolerance) or tolerance <= 0.0:
    raise ValueError('position_tolerance_m must be finite and positive')
  ####
  if not isfinite(lower_ordinate):
    raise ValueError('lower_ordinate_m must be finite')
  ####
  pressure_stations = _ordered_profile_stations(
    pressure_x_stations_m,
    name='pressure_x_stations_m',
    minimum_count=1,
  )
  geometry_stations = _ordered_profile_stations(
    geometry_x_stations_m,
    name='geometry_x_stations_m',
    minimum_count=2,
  )
  pressures: list[float] = []
  for x_value in pressure_stations:
    pressure = target.pressure_at_x(
      x_value,
      position_tolerance_m=tolerance,
    )
    if pressure is None:
      raise ValueError(
        'pressure target does not cover a requested coupled cell-center '
        'station; no extrapolation was attempted'
      )
    ####
    pressures.append(float(pressure))
  ####
  geometry_y: list[float] = []
  for x_value in geometry_stations:
    boundary_y = _interpolate_pressure_target_boundary_y(
      target,
      x_value,
      position_tolerance_m=tolerance,
    )
    if boundary_y is None:
      raise ValueError(
        'pressure target does not retain boundary geometry over a requested '
        'coupled node station; no extrapolation was attempted'
      )
    ####
    geometry_y.append(float(boundary_y))
  ####
  target_source = f'{target.source_id}:{target.composition_mode}'
  source_fingerprint = (
    moc_reflected_domain_global_physical_closure_fingerprint(closure)
  )
  return (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile(
      source_closure_fingerprint=source_fingerprint,
      x_stations_m=pressure_stations,
      pressure_Pa=tuple(pressures),
      source=(
        'research-global-frontier-target-coupled-pressure-v1:'
        f'{target_source}'
      ),
      coverage_verified=True,
    ),
    MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile(
      source_closure_fingerprint=source_fingerprint,
      x_stations_m=geometry_stations,
      boundary_y_m=tuple(geometry_y),
      lower_ordinate_m=lower_ordinate,
      source=(
        'research-global-frontier-target-coupled-geometry-v1:'
        f'{target_source}'
      ),
      coordinate_tolerance_m=coordinate_tolerance_m,
      coverage_verified=True,
    ),
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse:
  """Independent overlap response between global and coupled boundaries.

  This result measures the downstream response on the shared retained domain.
  It is deliberately not a global closure: no extrapolation is allowed, and
  the response does not change the upstream solver or promotion gates.
  """

  status: MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus
  upstream_boundary: MocReflectedDomainDownstreamBoundaryResult | None
  coupled_field: MocReflectedDomainCoupledEulerFreeBoundaryResult | None
  matched_x_stations_m: tuple[float, ...] = ()
  upstream_boundary_points_m: tuple[tuple[float, float], ...] = ()
  coupled_boundary_points_m: tuple[tuple[float, float], ...] = ()
  coordinate_residuals_m: tuple[float, ...] = ()
  tangent_residuals_rad: tuple[float, ...] = ()
  pressure_residuals_Pa: tuple[float, ...] = ()
  normal_velocity_residuals_m_s: tuple[float, ...] = ()
  coordinate_offsets_m: tuple[float, ...] = ()
  tangent_offsets_rad: tuple[float, ...] = ()
  # ``tangent_offsets_rad`` is the retained free-boundary chord diagnostic.
  # Feedback targets use this separate solver-owned state-angle channel so a
  # geometric polyline tangent is never silently treated as a flow tangent.
  coupled_flow_tangent_rad: tuple[float, ...] = ()
  flow_tangent_offsets_rad: tuple[float, ...] = ()
  pressure_offsets_Pa: tuple[float, ...] = ()
  normal_velocity_values_m_s: tuple[float, ...] = ()
  # These channels preserve the signed local free-boundary response from the
  # coupled Euler field in the same node frame as the overlap response.  They
  # are intentionally separate from pressure_offsets/normal_velocity_values,
  # which describe the global/coupled overlap comparison.
  free_boundary_signed_pressure_residuals_Pa: tuple[float, ...] = ()
  free_boundary_signed_normal_velocity_residuals_m_s: tuple[float, ...] = ()
  coordinate_tolerance_m: float = 1.0e-3
  tangent_tolerance_rad: float = 5.0e-2
  pressure_tolerance_Pa: float = 2.0e4
  normal_velocity_tolerance_m_s: float = 2.0e2
  overlap_coverage_verified: bool = False
  residuals_verified: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus,
    ):
      raise TypeError(
        'status must be a '
        'MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus'
      )
    ####
    if self.upstream_boundary is not None and not isinstance(
      self.upstream_boundary,
      MocReflectedDomainDownstreamBoundaryResult,
    ):
      raise TypeError(
        'upstream_boundary must be a '
        'MocReflectedDomainDownstreamBoundaryResult or None'
      )
    ####
    if self.coupled_field is not None and not isinstance(
      self.coupled_field,
      MocReflectedDomainCoupledEulerFreeBoundaryResult,
    ):
      raise TypeError(
        'coupled_field must be a '
        'MocReflectedDomainCoupledEulerFreeBoundaryResult or None'
      )
    ####
    for name in (
      'matched_x_stations_m',
      'coordinate_residuals_m',
      'tangent_residuals_rad',
      'pressure_residuals_Pa',
      'normal_velocity_residuals_m_s',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if any(not isfinite(value) or value < 0.0 for value in values):
        raise ValueError(f'{name} must contain finite nonnegative values')
      ####
      object.__setattr__(self, name, values)
    ####
    for name in (
      'coordinate_offsets_m',
      'tangent_offsets_rad',
      'coupled_flow_tangent_rad',
      'flow_tangent_offsets_rad',
      'pressure_offsets_Pa',
      'normal_velocity_values_m_s',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if any(not isfinite(value) for value in values):
        raise ValueError(f'{name} must contain finite values')
      ####
      object.__setattr__(self, name, values)
    ####
    for name in ('upstream_boundary_points_m', 'coupled_boundary_points_m'):
      points = tuple(
        (float(point[0]), float(point[1])) for point in getattr(self, name)
      )
      if any(not all(isfinite(value) for value in point) for point in points):
        raise ValueError(f'{name} must contain finite points')
      ####
      object.__setattr__(self, name, points)
    ####
    lengths = {
      len(self.matched_x_stations_m),
      len(self.upstream_boundary_points_m),
      len(self.coupled_boundary_points_m),
      len(self.coordinate_residuals_m),
      len(self.tangent_residuals_rad),
      len(self.pressure_residuals_Pa),
      len(self.normal_velocity_residuals_m_s),
    }
    signed_lengths = {
      len(self.coordinate_offsets_m),
      len(self.tangent_offsets_rad),
      len(self.pressure_offsets_Pa),
      len(self.normal_velocity_values_m_s),
      len(self.free_boundary_signed_pressure_residuals_Pa),
      len(self.free_boundary_signed_normal_velocity_residuals_m_s),
    }
    if signed_lengths != {0}:
      lengths.update(signed_lengths)
    ####
    flow_tangent_lengths = {
      len(self.coupled_flow_tangent_rad),
      len(self.flow_tangent_offsets_rad),
    }
    if flow_tangent_lengths != {0}:
      if len(flow_tangent_lengths) != 1:
        raise ValueError(
          'solver-owned flow tangent response channels must be aligned'
        )
      ####
      lengths.update(flow_tangent_lengths)
    ####
    if len(lengths) != 1:
      raise ValueError(
        'downstream boundary response channels must be aligned; signed '
        'correction channels may be omitted only as a complete legacy group'
      )
    ####
    for name in (
      'coordinate_tolerance_m',
      'tangent_tolerance_rad',
      'pressure_tolerance_Pa',
      'normal_velocity_tolerance_m_s',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    for name in ('overlap_coverage_verified', 'residuals_verified'):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def maximum_coordinate_residual_m(self) -> float:
    return max(self.coordinate_residuals_m, default=0.0)
  ####

  @property
  def maximum_tangent_residual_rad(self) -> float:
    return max(self.tangent_residuals_rad, default=0.0)
  ####

  @property
  def maximum_flow_tangent_offset_rad(self) -> float:
    return max(
      (abs(value) for value in self.flow_tangent_offsets_rad),
      default=0.0,
    )
  ####

  @property
  def flow_tangent_response_verified(self) -> bool:
    """Whether physical flow-angle response is aligned at every node."""

    expected = len(self.matched_x_stations_m)
    return bool(
      expected >= 2
      and len(self.coupled_flow_tangent_rad) == expected
      and len(self.flow_tangent_offsets_rad) == expected
      and all(
        isfinite(value)
        for channel in (
          self.coupled_flow_tangent_rad,
          self.flow_tangent_offsets_rad,
        )
        for value in channel
      )
    )
  ####

  @property
  def flow_tangent_response_source(self) -> str:
    return GLOBAL_COUPLED_DOWNSTREAM_FLOW_TANGENT_RESPONSE_MODEL
  ####

  @property
  def maximum_pressure_residual_Pa(self) -> float:
    return max(self.pressure_residuals_Pa, default=0.0)
  ####

  @property
  def maximum_normal_velocity_residual_m_s(self) -> float:
    return max(self.normal_velocity_residuals_m_s, default=0.0)
  ####

  @property
  def maximum_normalized_overlap_residual(self) -> float:
    """Return the largest dimensionless overlap residual channel.

    The four channels remain available in their physical units.  This scalar
    is only a research-loop comparison metric: each channel is normalized by
    its declared response tolerance before the maximum is taken.  It is not
    a replacement for the individual residual audit or a closure claim.
    """

    return max(
      self.maximum_coordinate_residual_m / self.coordinate_tolerance_m,
      self.maximum_tangent_residual_rad / self.tangent_tolerance_rad,
      self.maximum_pressure_residual_Pa / self.pressure_tolerance_Pa,
      self.maximum_normal_velocity_residual_m_s
      / self.normal_velocity_tolerance_m_s,
    )
  ####

  @property
  def signed_free_boundary_response_verified(self) -> bool:
    """Whether the local signed response survived in the overlap node frame."""

    expected = len(self.matched_x_stations_m)
    return bool(
      expected >= 2
      and len(self.free_boundary_signed_pressure_residuals_Pa) == expected
      and len(self.free_boundary_signed_normal_velocity_residuals_m_s)
      == expected
      and all(
        isfinite(value)
        for channel in (
          self.free_boundary_signed_pressure_residuals_Pa,
          self.free_boundary_signed_normal_velocity_residuals_m_s,
        )
        for value in channel
      )
    )
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus
      .CONVERGED_LOCAL_OVERLAP
      and self.overlap_coverage_verified
      and self.residuals_verified
      and self.signed_free_boundary_response_verified
      and self.flow_tangent_response_verified
    )
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': GLOBAL_COUPLED_DOWNSTREAM_BOUNDARY_RESPONSE_MODEL,
      'status': self.status.value,
      'converged': self.converged,
      'matched_x_stations_m': self.matched_x_stations_m,
      'upstream_boundary_points_m': self.upstream_boundary_points_m,
      'coupled_boundary_points_m': self.coupled_boundary_points_m,
      'coordinate_residuals_m': self.coordinate_residuals_m,
      'tangent_residuals_rad': self.tangent_residuals_rad,
      'pressure_residuals_Pa': self.pressure_residuals_Pa,
      'normal_velocity_residuals_m_s': self.normal_velocity_residuals_m_s,
      'coordinate_offsets_m': self.coordinate_offsets_m,
      'tangent_offsets_rad': self.tangent_offsets_rad,
      'coupled_flow_tangent_rad': self.coupled_flow_tangent_rad,
      'flow_tangent_offsets_rad': self.flow_tangent_offsets_rad,
      'pressure_offsets_Pa': self.pressure_offsets_Pa,
      'normal_velocity_values_m_s': self.normal_velocity_values_m_s,
      'free_boundary_signed_pressure_residuals_Pa': (
        self.free_boundary_signed_pressure_residuals_Pa
      ),
      'free_boundary_signed_normal_velocity_residuals_m_s': (
        self.free_boundary_signed_normal_velocity_residuals_m_s
      ),
      'maximum_coordinate_residual_m': self.maximum_coordinate_residual_m,
      'maximum_tangent_residual_rad': self.maximum_tangent_residual_rad,
      'maximum_flow_tangent_offset_rad': self.maximum_flow_tangent_offset_rad,
      'maximum_pressure_residual_Pa': self.maximum_pressure_residual_Pa,
      'maximum_normal_velocity_residual_m_s': (
        self.maximum_normal_velocity_residual_m_s
      ),
      'maximum_normalized_overlap_residual': (
        self.maximum_normalized_overlap_residual
      ),
      'signed_free_boundary_response_verified': (
        self.signed_free_boundary_response_verified
      ),
      'flow_tangent_response_verified': self.flow_tangent_response_verified,
      'flow_tangent_response_source': self.flow_tangent_response_source,
      'coordinate_tolerance_m': self.coordinate_tolerance_m,
      'tangent_tolerance_rad': self.tangent_tolerance_rad,
      'pressure_tolerance_Pa': self.pressure_tolerance_Pa,
      'normal_velocity_tolerance_m_s': self.normal_velocity_tolerance_m_s,
      'overlap_coverage_verified': self.overlap_coverage_verified,
      'residuals_verified': self.residuals_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'claim_status': (
        'research-only-global-coupled-boundary-overlap-response; upstream '
        'feedback, canonical closure, refinement, and external validation remain open'
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal:
  """Bounded boundary targets awaiting consumption by a global solver.

  The proposal is deliberately a handoff packet, not a global solve result.
  It carries the measured downstream correction channels at the exact retained
  stations and applies explicit, independently reported geometry and pressure
  relaxation fractions to produce candidate targets.  No current solver
  consumes this packet; the flags and claim ceiling make that distinction
  machine visible.
  """

  status: MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus
  source_closure_fingerprint: str
  source_response_status: str
  matched_x_stations_m: tuple[float, ...]
  reference_boundary_points_m: tuple[tuple[float, float], ...]
  proposed_boundary_points_m: tuple[tuple[float, float], ...]
  reference_tangent_rad: tuple[float, ...]
  proposed_tangent_rad: tuple[float, ...]
  reference_static_pressure_Pa: tuple[float, ...]
  proposed_static_pressure_Pa: tuple[float, ...]
  coordinate_corrections_m: tuple[float, ...]
  tangent_corrections_rad: tuple[float, ...]
  pressure_corrections_Pa: tuple[float, ...]
  normal_velocity_values_m_s: tuple[float, ...]
  free_boundary_signed_pressure_residuals_Pa: tuple[float, ...]
  free_boundary_signed_normal_velocity_residuals_m_s: tuple[float, ...]
  correction_fraction: float = 0.25
  geometry_correction_fraction: float | None = None
  flow_tangent_response_source: str = (
    GLOBAL_COUPLED_DOWNSTREAM_FLOW_TANGENT_RESPONSE_MODEL
  )
  overlap_coverage_verified: bool = False
  response_channels_finite: bool = False
  response_residuals_verified: bool = False
  global_resolve_required: bool = True
  consumed_by_global_solver: bool = False
  global_coupling_verified: bool = False
  downstream_boundary_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus,
    ):
      raise TypeError(
        'status must be a '
        'MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus'
      )
    ####
    fingerprint = str(self.source_closure_fingerprint)
    if not fingerprint:
      raise ValueError('source_closure_fingerprint must be non-empty')
    ####
    response_status = str(self.source_response_status)
    if not response_status:
      raise ValueError('source_response_status must be non-empty')
    ####
    x_stations = tuple(float(value) for value in self.matched_x_stations_m)
    if len(x_stations) < 2 or any(not isfinite(value) for value in x_stations):
      raise ValueError(
        'matched_x_stations_m must contain at least two finite stations'
      )
    ####
    if any(
      second <= first for first, second in zip(x_stations, x_stations[1:])
    ):
      raise ValueError('matched_x_stations_m must be strictly ordered')
    ####
    point_names = (
      'reference_boundary_points_m',
      'proposed_boundary_points_m',
    )
    point_values: dict[str, tuple[tuple[float, float], ...]] = {}
    for name in point_names:
      points = tuple(
        (float(point[0]), float(point[1])) for point in getattr(self, name)
      )
      if len(points) != len(x_stations) or any(
        not all(isfinite(value) for value in point) for point in points
      ):
        raise ValueError(
          f'{name} must contain finite points aligned with matched stations'
        )
      ####
      point_values[name] = points
    ####
    channel_names = (
      'reference_tangent_rad',
      'proposed_tangent_rad',
      'reference_static_pressure_Pa',
      'proposed_static_pressure_Pa',
      'coordinate_corrections_m',
      'tangent_corrections_rad',
      'pressure_corrections_Pa',
      'normal_velocity_values_m_s',
      'free_boundary_signed_pressure_residuals_Pa',
      'free_boundary_signed_normal_velocity_residuals_m_s',
    )
    channel_values: dict[str, tuple[float, ...]] = {}
    for name in channel_names:
      values = tuple(float(value) for value in getattr(self, name))
      if len(values) != len(x_stations) or any(
        not isfinite(value) for value in values
      ):
        raise ValueError(
          f'{name} must contain finite values aligned with matched stations'
        )
      ####
      channel_values[name] = values
    ####
    if any(value <= 0.0 for value in channel_values['reference_static_pressure_Pa']):
      raise ValueError('reference_static_pressure_Pa must be positive')
    ####
    if any(value <= 0.0 for value in channel_values['proposed_static_pressure_Pa']):
      raise ValueError('proposed_static_pressure_Pa must be positive')
    ####
    fraction = float(self.correction_fraction)
    if not isfinite(fraction) or fraction <= 0.0 or fraction > 1.0:
      raise ValueError('correction_fraction must be in (0, 1]')
    ####
    geometry_fraction = (
      fraction
      if self.geometry_correction_fraction is None
      else float(self.geometry_correction_fraction)
    )
    if (
      not isfinite(geometry_fraction)
      or geometry_fraction <= 0.0
      or geometry_fraction > 1.0
    ):
      raise ValueError('geometry_correction_fraction must be in (0, 1]')
    ####
    for name in (
      'overlap_coverage_verified',
      'response_channels_finite',
      'response_residuals_verified',
      'global_resolve_required',
      'consumed_by_global_solver',
      'global_coupling_verified',
      'downstream_boundary_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    ready_statuses = (
      MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus
      .READY_FOR_GLOBAL_RESOLVE,
      MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus
      .READY_FOR_GLOBAL_RESOLVE_WITH_OPEN_RESPONSE,
    )
    if self.status in ready_statuses and not (
      self.overlap_coverage_verified
      and self.response_channels_finite
      and self.global_resolve_required
      and not self.consumed_by_global_solver
    ):
      raise ValueError(
        'ready upstream feedback must have a covered, finite, locally '
        'measured response awaiting a global re-solve'
      )
    ####
    if (
      self.status
      is MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus
      .READY_FOR_GLOBAL_RESOLVE
      and not self.response_residuals_verified
    ):
      raise ValueError(
        'a fully ready upstream feedback packet must retain closed local '
        'overlap residuals'
      )
    ####
    if self.consumed_by_global_solver:
      raise ValueError(
        'the current upstream feedback proposal is a handoff packet and '
        'cannot claim global-solver consumption'
      )
    ####
    if (
      self.global_coupling_verified
      or self.downstream_boundary_closure_verified
      or not self.chain_promotion_blocked
      or self.production_claim_allowed
    ):
      raise ValueError(
        'upstream feedback proposals cannot claim global closure or '
        'production promotion'
      )
    ####
    object.__setattr__(self, 'source_closure_fingerprint', fingerprint)
    object.__setattr__(self, 'source_response_status', response_status)
    object.__setattr__(self, 'matched_x_stations_m', x_stations)
    for name, values in point_values.items():
      object.__setattr__(self, name, values)
    ####
    for name, values in channel_values.items():
      object.__setattr__(self, name, values)
    ####
    object.__setattr__(self, 'correction_fraction', fraction)
    object.__setattr__(self, 'geometry_correction_fraction', geometry_fraction)
    flow_tangent_source = str(self.flow_tangent_response_source)
    if not flow_tangent_source:
      raise ValueError('flow_tangent_response_source must be non-empty')
    ####
    object.__setattr__(self, 'flow_tangent_response_source', flow_tangent_source)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def ready_for_global_resolve(self) -> bool:
    return bool(
      self.status
      in (
        MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus
        .READY_FOR_GLOBAL_RESOLVE,
        MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus
        .READY_FOR_GLOBAL_RESOLVE_WITH_OPEN_RESPONSE,
      )
      and self.overlap_coverage_verified
      and self.response_channels_finite
      and self.global_resolve_required
      and not self.consumed_by_global_solver
    )
  ####

  @property
  def production_claim_allowed_by_packet(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': GLOBAL_COUPLED_DOWNSTREAM_UPSTREAM_FEEDBACK_PROPOSAL_MODEL,
      'status': self.status.value,
      'ready_for_global_resolve': self.ready_for_global_resolve,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'source_response_status': self.source_response_status,
      'matched_x_stations_m': self.matched_x_stations_m,
      'reference_boundary_points_m': self.reference_boundary_points_m,
      'proposed_boundary_points_m': self.proposed_boundary_points_m,
      'reference_tangent_rad': self.reference_tangent_rad,
      'proposed_tangent_rad': self.proposed_tangent_rad,
      'reference_static_pressure_Pa': self.reference_static_pressure_Pa,
      'proposed_static_pressure_Pa': self.proposed_static_pressure_Pa,
      'coordinate_corrections_m': self.coordinate_corrections_m,
      'tangent_corrections_rad': self.tangent_corrections_rad,
      'pressure_corrections_Pa': self.pressure_corrections_Pa,
      'normal_velocity_values_m_s': self.normal_velocity_values_m_s,
      'free_boundary_signed_pressure_residuals_Pa': (
        self.free_boundary_signed_pressure_residuals_Pa
      ),
      'free_boundary_signed_normal_velocity_residuals_m_s': (
        self.free_boundary_signed_normal_velocity_residuals_m_s
      ),
      'correction_fraction': self.correction_fraction,
      'geometry_correction_fraction': self.geometry_correction_fraction,
      'flow_tangent_response_source': self.flow_tangent_response_source,
      'overlap_coverage_verified': self.overlap_coverage_verified,
      'response_channels_finite': self.response_channels_finite,
      'response_residuals_verified': self.response_residuals_verified,
      'global_resolve_required': self.global_resolve_required,
      'consumed_by_global_solver': self.consumed_by_global_solver,
      'global_coupling_verified': self.global_coupling_verified,
      'downstream_boundary_closure_verified': (
        self.downstream_boundary_closure_verified
      ),
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'production_claim_allowed_by_packet': (
        self.production_claim_allowed_by_packet
      ),
      'claim_status': (
        'research-only-global-upstream-feedback-proposal; no global solver '
        'has consumed the packet and canonical closure, refinement, external '
        'validation, and production claims remain open'
      ),
      'message': self.message,
    }
  ####
####


def build_reflected_domain_global_coupled_downstream_upstream_feedback_proposal(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  response: MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse,
  *,
  correction_fraction: float = 0.25,
  geometry_correction_fraction: float | None = None,
  position_tolerance_m: float = 1.0e-9,
) -> MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal:
  """Package a covered downstream response for a future global re-solve.

  The global boundary is sampled again at the response stations, so the
  proposal cannot silently inherit a shifted mesh or an extrapolated endpoint.
  The returned geometry/tangent and pressure targets may use separate bounded
  relaxation fractions.  When the geometry fraction is omitted it inherits
  ``correction_fraction`` for backward-compatible single-parameter behavior.
  They remain unconsumed until a future solver explicitly accepts this
  contract.
  A covered response whose overlap residual is still open is retained as a
  distinct research handoff: the next fresh global solve is allowed to try to
  reduce it, but the open response cannot be mislabeled as converged.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if not isinstance(
    response,
    MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse,
  ):
    raise TypeError(
      'response must be a '
      'MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse'
    )
  ####
  if not closure.converged or not closure.physical_closure_verified:
    raise ValueError(
      'upstream feedback proposal requires a locally verified global '
      'physical closure'
    )
  ####
  if not (
    response.overlap_coverage_verified
    and response.signed_free_boundary_response_verified
    and response.flow_tangent_response_verified
  ):
    raise ValueError(
      'upstream feedback proposal requires a covered, finite signed response '
      'with a solver-owned flow tangent channel whose exact overlap frame is '
      'retained'
    )
  ####
  if response.upstream_boundary != closure.downstream_boundary:
    raise ValueError(
      'upstream feedback proposal must retain the exact closure boundary'
    )
  ####
  if response.coupled_field is None:
    raise ValueError('upstream feedback proposal requires a coupled field')
  ####
  try:
    fraction = float(correction_fraction)
    position_tolerance = float(position_tolerance_m)
  except (TypeError, ValueError) as error:
    raise ValueError(
      'upstream feedback proposal controls must be numeric'
    ) from error
  ####
  if (
    not isfinite(fraction)
    or fraction <= 0.0
    or fraction > 1.0
    or not isfinite(position_tolerance)
    or position_tolerance <= 0.0
  ):
    raise ValueError(
      'upstream feedback proposal controls must be finite and positive; '
      'correction_fraction must be at most one'
    )
  ####
  if geometry_correction_fraction is None:
    geometry_fraction = fraction
  else:
    try:
      geometry_fraction = float(geometry_correction_fraction)
    except (TypeError, ValueError) as error:
      raise ValueError(
        'geometry_correction_fraction must be numeric'
      ) from error
    ####
    if (
      not isfinite(geometry_fraction)
      or geometry_fraction <= 0.0
      or geometry_fraction > 1.0
    ):
      raise ValueError('geometry_correction_fraction must be in (0, 1]')
    ####
  ####
  boundary = closure.downstream_boundary
  if boundary is None or not boundary.samples_available:
    raise ValueError(
      'upstream feedback proposal requires retained global boundary samples'
    )
  ####
  x_stations = tuple(response.matched_x_stations_m)
  reference_points = tuple(response.upstream_boundary_points_m)
  coupled_points = tuple(response.coupled_boundary_points_m)
  coordinate_offsets = tuple(response.coordinate_offsets_m)
  # The geometric chord tangent remains an overlap diagnostic.  The upstream
  # target tangent is a physical flow-angle correction reconstructed from the
  # coupled Euler state field.
  tangent_offsets = tuple(response.flow_tangent_offsets_rad)
  pressure_offsets = tuple(response.pressure_offsets_Pa)
  normal_velocity_values = tuple(response.normal_velocity_values_m_s)
  free_boundary_signed_pressure_residuals = tuple(
    response.free_boundary_signed_pressure_residuals_Pa
  )
  free_boundary_signed_normal_velocity_residuals = tuple(
    response.free_boundary_signed_normal_velocity_residuals_m_s
  )
  expected_count = len(x_stations)
  if expected_count < 2 or any(
    len(values) != expected_count
    for values in (
      reference_points,
      coupled_points,
      coordinate_offsets,
      tangent_offsets,
      pressure_offsets,
      normal_velocity_values,
      free_boundary_signed_pressure_residuals,
      free_boundary_signed_normal_velocity_residuals,
    )
  ):
    raise ValueError(
      'upstream feedback response channels must be aligned at every station'
    )
  ####
  reference_tangent: list[float] = []
  reference_pressure: list[float] = []
  proposed_points: list[tuple[float, float]] = []
  proposed_tangent: list[float] = []
  proposed_pressure: list[float] = []
  applied_coordinate_corrections: list[float] = []
  applied_tangent_corrections: list[float] = []
  applied_pressure_corrections: list[float] = []
  for index, x_value in enumerate(x_stations):
    reference = _interpolate_downstream_boundary(
      boundary,
      x_value,
      position_tolerance_m=position_tolerance,
    )
    if reference is None:
      raise ValueError(
        'upstream feedback station lies outside the retained global boundary; '
        'no extrapolation was attempted'
      )
    ####
    reference_y, reference_theta, reference_pressure_value = reference
    response_reference = reference_points[index]
    coupled_point = coupled_points[index]
    if (
      abs(response_reference[0] - x_value) > position_tolerance
      or abs(response_reference[1] - reference_y)
      > response.coordinate_tolerance_m
      or abs(coupled_point[0] - x_value) > position_tolerance
    ):
      raise ValueError(
        'upstream feedback response does not retain the exact global '
        'station frame; no regridding or translation was attempted'
      )
    ####
    applied_coordinate = geometry_fraction * coordinate_offsets[index]
    applied_tangent = geometry_fraction * tangent_offsets[index]
    applied_pressure = fraction * pressure_offsets[index]
    target_point = (x_value, reference_y + applied_coordinate)
    target_tangent = reference_theta + applied_tangent
    target_pressure = reference_pressure_value + applied_pressure
    if not isfinite(target_pressure) or target_pressure <= 0.0:
      raise ValueError(
        'upstream feedback proposal produced a non-positive pressure target'
      )
    ####
    reference_tangent.append(reference_theta)
    reference_pressure.append(reference_pressure_value)
    proposed_points.append(target_point)
    proposed_tangent.append(target_tangent)
    proposed_pressure.append(target_pressure)
    applied_coordinate_corrections.append(applied_coordinate)
    applied_tangent_corrections.append(applied_tangent)
    applied_pressure_corrections.append(applied_pressure)
  ####
  fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(
    closure
  )
  response_closed = response.converged
  return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal(
    status=(
      MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus
      .READY_FOR_GLOBAL_RESOLVE
      if response_closed
      else MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackStatus
      .READY_FOR_GLOBAL_RESOLVE_WITH_OPEN_RESPONSE
    ),
    source_closure_fingerprint=fingerprint,
    source_response_status=response.status.value,
    matched_x_stations_m=x_stations,
    reference_boundary_points_m=reference_points,
    proposed_boundary_points_m=tuple(proposed_points),
    reference_tangent_rad=tuple(reference_tangent),
    proposed_tangent_rad=tuple(proposed_tangent),
    reference_static_pressure_Pa=tuple(reference_pressure),
    proposed_static_pressure_Pa=tuple(proposed_pressure),
    coordinate_corrections_m=tuple(applied_coordinate_corrections),
    tangent_corrections_rad=tuple(applied_tangent_corrections),
    pressure_corrections_Pa=tuple(applied_pressure_corrections),
    normal_velocity_values_m_s=normal_velocity_values,
    free_boundary_signed_pressure_residuals_Pa=(
      free_boundary_signed_pressure_residuals
    ),
    free_boundary_signed_normal_velocity_residuals_m_s=(
      free_boundary_signed_normal_velocity_residuals
    ),
    correction_fraction=fraction,
    geometry_correction_fraction=geometry_fraction,
    flow_tangent_response_source=(
      GLOBAL_COUPLED_DOWNSTREAM_FLOW_TANGENT_RESPONSE_MODEL
    ),
    overlap_coverage_verified=response.overlap_coverage_verified,
    response_channels_finite=True,
    response_residuals_verified=response.residuals_verified,
    message=(
      'covered downstream response packaged for a future global re-solve; '
      + (
        'local overlap residuals pass; '
        if response_closed
        else 'local overlap residuals remain open; '
      )
      + 'the proposal is unconsumed and remains research-only'
    ),
  )
####


def build_reflected_domain_global_coupled_downstream_feedback_pressure_profile(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  response: MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse,
  *,
  pressure_correction_fraction: float = 0.25,
  position_tolerance_m: float = 1.0e-9,
) -> MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile:
  """Convert a measured overlap pressure response into a bounded handoff.

  The correction is applied at cell centers by averaging the two adjacent
  signed node pressure offsets.  This consumes the measured downstream
  response on a subsequent coupled solve, while deliberately leaving the
  upstream global field unchanged and the promotion gates closed.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if not isinstance(
    response,
    MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse,
  ):
    raise TypeError(
      'response must be a '
      'MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse'
    )
  ####
  fraction = float(pressure_correction_fraction)
  if not isfinite(fraction) or fraction <= 0.0 or fraction > 1.0:
    raise ValueError('pressure_correction_fraction must be in (0, 1]')
  ####
  if not response.overlap_coverage_verified:
    raise ValueError(
      'response pressure feedback requires verified overlap coverage'
    )
  ####
  if response.upstream_boundary != closure.downstream_boundary:
    raise ValueError(
      'response pressure feedback must retain the exact closure boundary'
    )
  ####
  if response.coupled_field is None:
    raise ValueError('response pressure feedback requires a coupled field')
  ####
  coupled_points = tuple(response.coupled_boundary_points_m)
  pressure_offsets = tuple(response.pressure_offsets_Pa)
  if len(coupled_points) < 2 or len(pressure_offsets) != len(coupled_points):
    raise ValueError(
      'response pressure feedback requires one signed pressure offset per '
      'coupled boundary station'
    )
  ####
  boundary = closure.downstream_boundary
  if boundary is None or not boundary.samples_available:
    raise ValueError(
      'closure retained no downstream boundary samples for pressure feedback'
    )
  ####
  tolerance = float(position_tolerance_m)
  if not isfinite(tolerance) or tolerance <= 0.0:
    raise ValueError('position_tolerance_m must be finite and positive')
  ####
  x_centers = tuple(
    0.5 * (first[0] + second[0])
    for first, second in zip(coupled_points, coupled_points[1:])
  )
  pressures: list[float] = []
  for index, x_center in enumerate(x_centers):
    reference = _interpolate_downstream_boundary(
      boundary,
      x_center,
      position_tolerance_m=tolerance,
    )
    if reference is None:
      raise ValueError(
        'response pressure feedback station lies outside the retained global '
        'boundary; no extrapolation was attempted'
      )
    ####
    correction = fraction * 0.5 * (
      pressure_offsets[index] + pressure_offsets[index + 1]
    )
    pressure = float(reference[2] + correction)
    if not isfinite(pressure) or pressure <= 0.0:
      raise ValueError(
        'response pressure feedback produced a non-positive pressure target'
      )
    ####
    pressures.append(pressure)
  ####
  return MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile(
    source_closure_fingerprint=moc_reflected_domain_global_physical_closure_fingerprint(
      closure
    ),
    x_stations_m=x_centers,
    pressure_Pa=tuple(pressures),
    source=(
      'research-global-coupled-downstream-response-pressure-feedback-v1'
    ),
    source_response_status=response.status.value,
    pressure_correction_fraction=fraction,
    coverage_verified=True,
  )
####


def build_reflected_domain_global_coupled_downstream_signed_free_boundary_pressure_profile(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  response: MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse,
  *,
  pressure_correction_fraction: float = 0.25,
  position_tolerance_m: float = 1.0e-9,
) -> MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile:
  """Apply a bounded signed local free-boundary pressure correction.

  The response's signed pressure channel is defined as adjacent interior
  pressure minus the current local target.  A positive value therefore raises
  the next target, while a negative value lowers it.  The correction is
  averaged from the retained boundary-node frame to the exact coupled
  cell-center frame; no regridding or global-boundary extrapolation is
  attempted.  This is an opt-in downstream research handoff, not an upstream
  global re-solve or a geometry corrector.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if not isinstance(
    response,
    MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse,
  ):
    raise TypeError(
      'response must be a '
      'MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse'
    )
  ####
  fraction = float(pressure_correction_fraction)
  if not isfinite(fraction) or fraction <= 0.0 or fraction > 1.0:
    raise ValueError('pressure_correction_fraction must be in (0, 1]')
  ####
  if not response.signed_free_boundary_response_verified:
    raise ValueError(
      'signed free-boundary pressure feedback requires a complete, aligned '
      'signed response'
    )
  ####
  if response.upstream_boundary != closure.downstream_boundary:
    raise ValueError(
      'signed free-boundary pressure feedback must retain the exact closure '
      'boundary'
    )
  ####
  coupled_field = response.coupled_field
  if coupled_field is None or coupled_field.request is None:
    raise ValueError(
      'signed free-boundary pressure feedback requires the source coupled '
      'request'
    )
  ####
  points = tuple(coupled_field.free_boundary_points_m)
  signed_nodes = tuple(response.free_boundary_signed_pressure_residuals_Pa)
  if len(points) < 2 or len(signed_nodes) != len(points):
    raise ValueError(
      'signed free-boundary pressure feedback requires one signed node '
      'response per retained boundary point'
    )
  ####
  if any(second[0] <= first[0] for first, second in zip(points, points[1:])):
    raise ValueError(
      'signed free-boundary pressure feedback stations must be strictly '
      'downstream ordered'
    )
  ####
  try:
    tolerance = float(position_tolerance_m)
  except (TypeError, ValueError) as error:
    raise ValueError('position_tolerance_m must be numeric') from error
  ####
  if not isfinite(tolerance) or tolerance <= 0.0:
    raise ValueError('position_tolerance_m must be finite and positive')
  ####
  request = coupled_field.request
  x_centers = tuple(
    0.5 * (first[0] + second[0]) for first, second in zip(points, points[1:])
  )
  if request.free_boundary_pressure_profile_Pa is None:
    base_pressures = tuple(
      float(request.mixed_regime_request.ambient_pressure_Pa)
      for _ in x_centers
    )
  else:
    base_pressures = tuple(request.free_boundary_pressure_profile_Pa)
  ####
  if len(base_pressures) != len(x_centers):
    raise ValueError(
      'signed free-boundary pressure feedback target does not align with '
      'coupled cell columns'
    )
  ####
  supplied_x = request.free_boundary_pressure_profile_x_stations_m
  if supplied_x is not None and any(
    abs(float(station) - center) > tolerance
    for station, center in zip(supplied_x, x_centers, strict=True)
  ):
    raise ValueError(
      'signed free-boundary pressure feedback target changed the exact '
      'cell-center frame; no regridding was attempted'
    )
  ####
  pressures: list[float] = []
  for index, base_pressure in enumerate(base_pressures):
    correction = fraction * 0.5 * (signed_nodes[index] + signed_nodes[index + 1])
    pressure = float(base_pressure + correction)
    if not isfinite(pressure) or pressure <= 0.0:
      raise ValueError(
        'signed free-boundary pressure feedback produced a non-positive '
        'pressure target'
      )
    ####
    pressures.append(pressure)
  ####
  return MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile(
    source_closure_fingerprint=(
      moc_reflected_domain_global_physical_closure_fingerprint(closure)
    ),
    x_stations_m=x_centers,
    pressure_Pa=tuple(pressures),
    source=(
      'research-global-coupled-downstream-signed-free-boundary-pressure-'
      'feedback-v1'
    ),
    source_response_status=response.status.value,
    pressure_correction_fraction=fraction,
    coverage_verified=True,
  )
####


def build_reflected_domain_global_coupled_downstream_feedback_geometry_profile(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  response: MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse,
  *,
  position_tolerance_m: float = 1.0e-9,
  coordinate_tolerance_m: float = 1.0e-3,
) -> MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile:
  """Convert an audited overlap response into a boundary-node geometry handoff.

  ``upstream_boundary_points_m`` are reconstructed by independently
  interpolating the retained global boundary at the coupled solver's nodes.
  The resulting ordinate profile is therefore a direct geometry target, not
  an inferred displacement from the coupled mesh.  The exact closure
  fingerprint and node locations remain part of the handoff.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if not isinstance(
    response,
    MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse,
  ):
    raise TypeError(
      'response must be a '
      'MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse'
    )
  ####
  if not response.overlap_coverage_verified:
    raise ValueError(
      'response geometry feedback requires verified overlap coverage'
    )
  ####
  if response.coupled_field is None:
    raise ValueError(
      'response geometry feedback requires the retained coupled field'
    )
  ####
  if response.upstream_boundary != closure.downstream_boundary:
    raise ValueError(
      'response geometry feedback must retain the exact closure boundary'
    )
  ####
  try:
    position_tolerance_value = float(position_tolerance_m)
    coordinate_tolerance_value = float(coordinate_tolerance_m)
  except (TypeError, ValueError) as error:
    raise ValueError(
      'geometry feedback tolerances must be numeric'
    ) from error
  ####
  if (
    not isfinite(position_tolerance_value)
    or position_tolerance_value <= 0.0
    or not isfinite(coordinate_tolerance_value)
    or coordinate_tolerance_value <= 0.0
  ):
    raise ValueError(
      'geometry feedback tolerances must be finite and positive'
    )
  ####
  coupled_points = tuple(response.coupled_boundary_points_m)
  upstream_points = tuple(response.upstream_boundary_points_m)
  if len(coupled_points) < 2 or len(upstream_points) != len(coupled_points):
    raise ValueError(
      'response geometry feedback requires aligned coupled and upstream '
      'boundary nodes'
    )
  ####
  if any(
    second[0] <= first[0] + position_tolerance_value
    for first, second in zip(coupled_points, coupled_points[1:])
  ):
    raise ValueError(
      'response geometry feedback stations must be strictly downstream ordered'
    )
  ####
  source_request = response.coupled_field.request
  if source_request is None:
    raise ValueError(
      'response geometry feedback requires the source coupled request'
    )
  ####
  lower_ordinate = float(
    source_request.mixed_regime_request.control_section.points_m[0][1]
  )
  if source_request.inlet_boundary_mode is (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .AUDITED_INTERIOR_SHOCK_INTERFACE_PROFILE
  ):
    profile = source_request.transonic_shock_interface_profile
    if profile is None:
      raise ValueError(
        'response geometry feedback requires the retained interior profile '
        'lower ordinate'
      )
    ####
    lower_ordinate = float(profile.lower_ordinate_m)
  elif source_request.inlet_boundary_mode is (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_INTERIOR_SHOCK_INTERFACE_PROFILE
  ):
    placement = source_request.transonic_shock_interface_field_placement
    profile = None if placement is None else placement.profile
    if profile is None:
      raise ValueError(
        'response geometry feedback requires the retained placement profile '
        'lower ordinate'
      )
    ####
    lower_ordinate = float(profile.lower_ordinate_m)
  elif source_request.inlet_boundary_mode in (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_CONTINUATION_PROFILE,
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_PRESSURE_FREE_BOUNDARY,
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY,
  ):
    condition = source_request.physical_field_shock_front_condition
    profile = None if condition is None else condition.coupled_inlet_profile
    if profile is None:
      raise ValueError(
        'response geometry feedback requires the retained continuation profile '
        'lower ordinate'
      )
    ####
    lower_ordinate = float(profile.lower_ordinate_m)
  ####
  return MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile(
    source_closure_fingerprint=(
      moc_reflected_domain_global_physical_closure_fingerprint(closure)
    ),
    x_stations_m=tuple(float(point[0]) for point in coupled_points),
    boundary_y_m=tuple(float(point[1]) for point in upstream_points),
    lower_ordinate_m=lower_ordinate,
    coordinate_tolerance_m=coordinate_tolerance_value,
    coverage_verified=True,
  )
####


def build_reflected_domain_global_coupled_downstream_signed_free_boundary_geometry_profile(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  response: MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse,
  *,
  signed_normal_response_time_s: float,
  geometry_correction_fraction: float = 0.25,
  maximum_displacement_fraction: float = 0.25,
  position_tolerance_m: float = 1.0e-9,
  coordinate_tolerance_m: float = 1.0e-3,
) -> MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile:
  """Apply a dimensioned, bounded signed normal-velocity geometry update.

  The response is a steady free-boundary normal-velocity residual, not a
  hidden time integrator.  The caller therefore supplies the physical
  response time explicitly.  With ``x`` stations held fixed, the local graph
  normal converts the signed normal velocity to an ordinate rate.  The update
  is applied to the retained coupled boundary, keeps the inlet anchor fixed,
  and fails closed when the requested displacement exceeds the declared
  fraction of the local plume height.  A fresh solver call is still required
  to measure whether the residual actually descends; the response is never
  treated as proof of convergence.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if not isinstance(
    response,
    MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse,
  ):
    raise TypeError(
      'response must be a '
      'MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse'
    )
  ####
  try:
    response_time = float(signed_normal_response_time_s)
    correction_fraction = float(geometry_correction_fraction)
    maximum_fraction = float(maximum_displacement_fraction)
    position_tolerance_value = float(position_tolerance_m)
    coordinate_tolerance_value = float(coordinate_tolerance_m)
  except (TypeError, ValueError) as error:
    raise ValueError(
      'signed free-boundary geometry response parameters must be numeric'
    ) from error
  ####
  if not isfinite(response_time) or response_time <= 0.0:
    raise ValueError(
      'signed_normal_response_time_s must be finite and positive'
    )
  ####
  if (
    not isfinite(correction_fraction)
    or correction_fraction <= 0.0
    or correction_fraction > 1.0
  ):
    raise ValueError('geometry_correction_fraction must be in (0, 1]')
  ####
  if (
    not isfinite(maximum_fraction)
    or maximum_fraction <= 0.0
    or maximum_fraction > 1.0
  ):
    raise ValueError('maximum_displacement_fraction must be in (0, 1]')
  ####
  if (
    not isfinite(position_tolerance_value)
    or position_tolerance_value <= 0.0
    or not isfinite(coordinate_tolerance_value)
    or coordinate_tolerance_value <= 0.0
  ):
    raise ValueError(
      'signed free-boundary geometry tolerances must be finite and positive'
    )
  ####
  if not response.signed_free_boundary_response_verified:
    raise ValueError(
      'signed free-boundary geometry feedback requires a complete, aligned '
      'signed response'
    )
  ####
  if response.upstream_boundary != closure.downstream_boundary:
    raise ValueError(
      'signed free-boundary geometry feedback must retain the exact closure '
      'boundary'
    )
  ####
  coupled_field = response.coupled_field
  if coupled_field is None or coupled_field.request is None:
    raise ValueError(
      'signed free-boundary geometry feedback requires the source coupled '
      'request'
    )
  ####
  reference_profile = (
    build_reflected_domain_global_coupled_downstream_feedback_geometry_profile(
      closure,
      response,
      position_tolerance_m=position_tolerance_value,
      coordinate_tolerance_m=coordinate_tolerance_value,
    )
  )
  coupled_points = tuple(response.coupled_boundary_points_m)
  field_points = tuple(coupled_field.free_boundary_points_m)
  signed_normal_velocities = tuple(
    response.free_boundary_signed_normal_velocity_residuals_m_s
  )
  if len(coupled_points) < 2 or len(field_points) != len(coupled_points):
    raise ValueError(
      'signed free-boundary geometry feedback requires aligned retained '
      'coupled boundary nodes'
    )
  ####
  if len(signed_normal_velocities) != len(coupled_points):
    raise ValueError(
      'signed free-boundary geometry feedback requires one signed normal '
      'response per retained boundary node'
    )
  ####
  if any(
    abs(first[0] - second[0]) > position_tolerance_value
    or abs(first[1] - second[1]) > coordinate_tolerance_value
    for first, second in zip(coupled_points, field_points, strict=True)
  ):
    raise ValueError(
      'signed free-boundary geometry feedback changed the retained coupled '
      'boundary frame'
    )
  ####
  if any(
    second[0] <= first[0] + position_tolerance_value
    for first, second in zip(coupled_points, coupled_points[1:])
  ):
    raise ValueError(
      'signed free-boundary geometry feedback stations must be strictly '
      'downstream ordered'
    )
  ####
  lower_ordinate = reference_profile.lower_ordinate_m
  current_y = tuple(float(point[1]) for point in coupled_points)
  if current_y[0] <= lower_ordinate:
    raise ValueError(
      'signed free-boundary geometry feedback requires a positive inlet '
      'plume height above the retained lower ordinate'
    )
  ####
  target_y = [current_y[0]]
  for index in range(1, len(coupled_points)):
    if index == len(coupled_points) - 1:
      first = coupled_points[index - 1]
      second = coupled_points[index]
    else:
      first = coupled_points[index - 1]
      second = coupled_points[index + 1]
    ####
    tangent_x = float(second[0] - first[0])
    tangent_y = float(second[1] - first[1])
    tangent_length = hypot(tangent_x, tangent_y)
    if not isfinite(tangent_length) or tangent_length <= 0.0:
      raise ValueError(
        'signed free-boundary geometry feedback encountered a zero-length '
        'boundary tangent'
      )
    ####
    normal_y = tangent_x / tangent_length
    if not isfinite(normal_y) or normal_y <= 0.0:
      raise ValueError(
        'signed free-boundary geometry feedback requires a graph-like '
        'outward normal with positive ordinate component'
      )
    ####
    ordinate_rate_m_s = signed_normal_velocities[index] / normal_y
    displacement_m = (
      correction_fraction * ordinate_rate_m_s * response_time
    )
    maximum_displacement_m = maximum_fraction * (
      current_y[index] - lower_ordinate
    )
    if not isfinite(maximum_displacement_m) or maximum_displacement_m <= 0.0:
      raise ValueError(
        'signed free-boundary geometry feedback requires positive local '
        'plume height'
      )
    ####
    if not isfinite(displacement_m) or abs(displacement_m) > (
      maximum_displacement_m + coordinate_tolerance_value
    ):
      raise ValueError(
        'signed free-boundary geometry feedback requested displacement '
        'exceeds the declared local-height bound'
      )
    ####
    updated_y = current_y[index] + displacement_m
    if not isfinite(updated_y) or updated_y <= lower_ordinate:
      raise ValueError(
        'signed free-boundary geometry feedback would cross the retained '
        'lower ordinate'
      )
    ####
    target_y.append(updated_y)
  ####
  return MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile(
    source_closure_fingerprint=(
      moc_reflected_domain_global_physical_closure_fingerprint(closure)
    ),
    x_stations_m=tuple(float(point[0]) for point in coupled_points),
    boundary_y_m=tuple(target_y),
    lower_ordinate_m=lower_ordinate,
    source=(
      'research-global-coupled-downstream-signed-free-boundary-geometry-'
      'feedback-v1'
    ),
    coordinate_tolerance_m=coordinate_tolerance_value,
    coverage_verified=True,
    source_response_status=response.status.value,
    signed_normal_response_time_s=response_time,
    geometry_correction_fraction=correction_fraction,
    maximum_displacement_fraction=maximum_fraction,
  )
####


def measure_reflected_domain_global_coupled_downstream_boundary_response(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  coupled_field: MocReflectedDomainCoupledEulerFreeBoundaryResult,
  *,
  position_tolerance_m: float = 1.0e-9,
  coordinate_tolerance_m: float = 1.0e-3,
  tangent_tolerance_rad: float = 5.0e-2,
  pressure_tolerance_Pa: float = 2.0e4,
  normal_velocity_tolerance_m_s: float = 2.0e2,
) -> MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse:
  """Recompute the shared global/coupled boundary response without extrapolation."""

  def failure(
    status: MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus,
    message: str,
    *,
    upstream: MocReflectedDomainDownstreamBoundaryResult | None = None,
    coupled: MocReflectedDomainCoupledEulerFreeBoundaryResult | None = None,
    coverage: bool = False,
  ) -> MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse:
    return MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse(
      status=status,
      upstream_boundary=upstream,
      coupled_field=coupled,
      coordinate_tolerance_m=coordinate_tolerance_m,
      tangent_tolerance_rad=tangent_tolerance_rad,
      pressure_tolerance_Pa=pressure_tolerance_Pa,
      normal_velocity_tolerance_m_s=normal_velocity_tolerance_m_s,
      overlap_coverage_verified=coverage,
      message=message,
    )
  ####

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus.INVALID_INPUT,
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult',
    )
  ####
  if not isinstance(
    coupled_field,
    MocReflectedDomainCoupledEulerFreeBoundaryResult,
  ):
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus.INVALID_INPUT,
      'coupled_field must be a MocReflectedDomainCoupledEulerFreeBoundaryResult',
    )
  ####
  try:
    tolerances = (
      float(position_tolerance_m),
      float(coordinate_tolerance_m),
      float(tangent_tolerance_rad),
      float(pressure_tolerance_Pa),
      float(normal_velocity_tolerance_m_s),
    )
  except (TypeError, ValueError):
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus.INVALID_INPUT,
      'downstream boundary response tolerances must be numeric',
    )
  ####
  if any(not isfinite(value) or value <= 0.0 for value in tolerances):
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus.INVALID_INPUT,
      'downstream boundary response tolerances must be finite and positive',
    )
  ####
  upstream = closure.downstream_boundary
  if upstream is None or not upstream.samples_available:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus
      .UPSTREAM_BOUNDARY_FAILURE,
      'global closure retained no downstream boundary samples for overlap',
      upstream=upstream,
      coupled=coupled_field,
    )
  ####
  coupled_points = tuple(coupled_field.free_boundary_points_m)
  coupled_pressures = tuple(
    coupled_field.free_boundary_adjacent_static_pressure_Pa
  )
  coupled_pressure_residuals = tuple(
    coupled_field.free_boundary_pressure_residuals_Pa
  )
  coupled_signed_pressure_residuals = tuple(
    coupled_field.free_boundary_signed_pressure_residuals_Pa
  )
  coupled_normal_velocities = tuple(
    coupled_field.free_boundary_normal_velocity_residuals_m_s
  )
  coupled_signed_normal_velocities = tuple(
    coupled_field.free_boundary_signed_normal_velocity_residuals_m_s
  )
  if not (
    len(coupled_points) >= 2
    and len(coupled_pressures) == len(coupled_points) - 1
    and len(coupled_pressure_residuals) == len(coupled_points) - 1
    and len(coupled_signed_pressure_residuals) == len(coupled_points) - 1
    and len(coupled_normal_velocities) == len(coupled_points) - 1
    and len(coupled_signed_normal_velocities) == len(coupled_points) - 1
  ):
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus
      .COUPLED_FIELD_FAILURE,
      'coupled field retained no aligned free-boundary pressure response',
      upstream=upstream,
      coupled=coupled_field,
    )
  ####
  if any(
    abs(abs(signed) - magnitude)
    > max(1.0e-8, 3.0e-6 * max(abs(magnitude), 1.0))
    for signed, magnitude in zip(
      coupled_signed_pressure_residuals,
      coupled_pressure_residuals,
      strict=True,
    )
  ) or any(
    abs(abs(signed) - magnitude)
    > max(1.0e-8, 3.0e-6 * max(abs(magnitude), 1.0))
    for signed, magnitude in zip(
      coupled_signed_normal_velocities,
      coupled_normal_velocities,
      strict=True,
    )
  ):
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus
      .COUPLED_FIELD_FAILURE,
      'coupled field signed free-boundary responses disagree with their '
      'retained magnitude channels',
      upstream=upstream,
      coupled=coupled_field,
    )
  ####
  if any(
    second[0] <= first[0] + tolerances[0]
    for first, second in zip(coupled_points, coupled_points[1:])
  ):
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus
      .COUPLED_FIELD_FAILURE,
      'coupled free-boundary stations must be strictly downstream ordered',
      upstream=upstream,
      coupled=coupled_field,
    )
  ####
  coupled_flow_tangents = _reconstruct_coupled_boundary_flow_tangents(
    coupled_field
  )
  if coupled_flow_tangents is None:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus
      .COUPLED_FIELD_FAILURE,
      'coupled field retained no rectangular top-row state frame for the '
      'solver-owned flow tangent response',
      upstream=upstream,
      coupled=coupled_field,
    )
  ####
  matched_x: list[float] = []
  upstream_points: list[tuple[float, float]] = []
  coordinate_residuals: list[float] = []
  tangent_residuals: list[float] = []
  pressure_residuals: list[float] = []
  normal_velocity_residuals: list[float] = []
  coordinate_offsets: list[float] = []
  tangent_offsets: list[float] = []
  flow_tangent_offsets: list[float] = []
  pressure_offsets: list[float] = []
  normal_velocity_values: list[float] = []
  free_boundary_signed_pressure_residuals: list[float] = []
  free_boundary_signed_normal_velocity_residuals: list[float] = []
  for index, point in enumerate(coupled_points):
    reference = _interpolate_downstream_boundary(
      upstream,
      point[0],
      position_tolerance_m=tolerances[0],
    )
    if reference is None:
      return failure(
        MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus
        .COVERAGE_FAILURE,
        'coupled free-boundary station lies outside the retained global '
        'boundary; no extrapolation was attempted',
        upstream=upstream,
        coupled=coupled_field,
        coverage=False,
      )
    ####
    reference_y, reference_theta, reference_pressure = reference
    matched_x.append(float(point[0]))
    upstream_points.append((float(point[0]), reference_y))
    coordinate_offset = float(point[1]) - reference_y
    coordinate_offsets.append(coordinate_offset)
    coordinate_residuals.append(abs(coordinate_offset))
    if index == 0:
      adjacent_pressure = coupled_pressures[0]
    elif index >= len(coupled_pressures):
      adjacent_pressure = coupled_pressures[-1]
    else:
      adjacent_pressure = 0.5 * (
        coupled_pressures[index - 1] + coupled_pressures[index]
      )
    ####
    pressure_offset = float(adjacent_pressure) - reference_pressure
    pressure_offsets.append(pressure_offset)
    pressure_residuals.append(abs(pressure_offset))
    if index == 0:
      signed_pressure_residual = coupled_signed_pressure_residuals[0]
    elif index >= len(coupled_signed_pressure_residuals):
      signed_pressure_residual = coupled_signed_pressure_residuals[-1]
    else:
      signed_pressure_residual = 0.5 * (
        coupled_signed_pressure_residuals[index - 1]
        + coupled_signed_pressure_residuals[index]
      )
    ####
    free_boundary_signed_pressure_residuals.append(
      float(signed_pressure_residual)
    )
    if index == 0:
      coupled_theta = atan2(
        coupled_points[1][1] - coupled_points[0][1],
        coupled_points[1][0] - coupled_points[0][0],
      )
    else:
      coupled_theta = atan2(
        point[1] - coupled_points[index - 1][1],
        point[0] - coupled_points[index - 1][0],
      )
    ####
    tangent_offset = coupled_theta - reference_theta
    tangent_offsets.append(tangent_offset)
    tangent_residuals.append(abs(tangent_offset))
    flow_tangent_offset = atan2(
      sin(coupled_flow_tangents[index] - reference_theta),
      cos(coupled_flow_tangents[index] - reference_theta),
    )
    flow_tangent_offsets.append(flow_tangent_offset)
    if index < len(coupled_normal_velocities):
      normal_velocity_value = float(coupled_normal_velocities[index])
    else:
      normal_velocity_value = float(coupled_normal_velocities[-1])
    ####
    normal_velocity_values.append(normal_velocity_value)
    normal_velocity_residuals.append(abs(normal_velocity_value))
    if index < len(coupled_signed_normal_velocities):
      signed_normal_velocity_value = coupled_signed_normal_velocities[index]
    else:
      signed_normal_velocity_value = coupled_signed_normal_velocities[-1]
    ####
    free_boundary_signed_normal_velocity_residuals.append(
      float(signed_normal_velocity_value)
    )
  ####
  coupled_boundary_points = tuple(
    (float(point[0]), float(point[1])) for point in coupled_points
  )
  residuals_verified = bool(
    max(coordinate_residuals, default=0.0) <= tolerances[1]
    and max(tangent_residuals, default=0.0) <= tolerances[2]
    and max(pressure_residuals, default=0.0) <= tolerances[3]
    and max(normal_velocity_residuals, default=0.0) <= tolerances[4]
  )
  status = (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus
    .CONVERGED_LOCAL_OVERLAP
    if residuals_verified
    else MocReflectedDomainGlobalCoupledDownstreamBoundaryResponseStatus
    .RESIDUAL_FAILURE
  )
  message = (
    'coupled free-boundary response is covered by the retained global '
    'boundary and all overlap residuals pass'
    if residuals_verified
    else 'coupled free-boundary response is covered, but the retained global '
    'boundary overlap residual exceeds its research tolerance'
  )
  return MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse(
    status=status,
    upstream_boundary=upstream,
    coupled_field=coupled_field,
    matched_x_stations_m=tuple(matched_x),
    upstream_boundary_points_m=tuple(upstream_points),
    coupled_boundary_points_m=coupled_boundary_points,
    coordinate_residuals_m=tuple(coordinate_residuals),
    tangent_residuals_rad=tuple(tangent_residuals),
    pressure_residuals_Pa=tuple(pressure_residuals),
    normal_velocity_residuals_m_s=tuple(normal_velocity_residuals),
    coordinate_offsets_m=tuple(coordinate_offsets),
    tangent_offsets_rad=tuple(tangent_offsets),
    coupled_flow_tangent_rad=tuple(coupled_flow_tangents),
    flow_tangent_offsets_rad=tuple(flow_tangent_offsets),
    pressure_offsets_Pa=tuple(pressure_offsets),
    normal_velocity_values_m_s=tuple(normal_velocity_values),
    free_boundary_signed_pressure_residuals_Pa=tuple(
      free_boundary_signed_pressure_residuals
    ),
    free_boundary_signed_normal_velocity_residuals_m_s=tuple(
      free_boundary_signed_normal_velocity_residuals
    ),
    coordinate_tolerance_m=tolerances[1],
    tangent_tolerance_rad=tolerances[2],
    pressure_tolerance_Pa=tolerances[3],
    normal_velocity_tolerance_m_s=tolerances[4],
    overlap_coverage_verified=True,
    residuals_verified=residuals_verified,
    message=message,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalCoupledDownstreamResult:
  """A research candidate with explicit upstream and downstream lineage.

  ``mixed_regime_boundary_reference`` is the solver-owned variable-entropy
  reference bound to the exact mixed-regime request.  It is retained beside,
  not substituted for, the coupled Euler candidate: its mapped stream-tube
  field is not canonical reflected 2-D closure and cannot authorize chain or
  production promotion.
  """

  status: MocReflectedDomainGlobalCoupledDownstreamStatus
  closure: MocReflectedDomainGlobalPhysicalClosureResult | None
  mixed_regime_request: MocReflectedDomainMixedRegimeBoundaryRequest | None
  coupled_request: MocReflectedDomainCoupledEulerFreeBoundaryRequest | None
  coupled_field: MocReflectedDomainCoupledEulerFreeBoundaryResult | None
  coupled_field_audit: Any | None
  mixed_regime_boundary_reference: (
    MocReflectedDomainMixedRegimeBoundaryResult | None
  ) = None
  physical_field_handoff: MocReflectedDomainGlobalPhysicalFieldHandoff | None = None
  transonic_shock_interface_field_placement: (
    MocTransonicShockInterfaceFieldPlacementResult | None
  ) = None
  boundary_pressure_profile: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile | None
  ) = None
  boundary_geometry_profile: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile | None
  ) = None
  downstream_boundary_response: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse | None
  ) = None
  downstream_boundary_trace: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace | None
  ) = None
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalCoupledDownstreamStatus,
    ):
      raise TypeError(
        'status must be a MocReflectedDomainGlobalCoupledDownstreamStatus'
      )
    ####
    if self.closure is not None and not isinstance(
      self.closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError(
        'closure must be a '
        'MocReflectedDomainGlobalPhysicalClosureResult or None'
      )
    ####
    if self.mixed_regime_request is not None and not isinstance(
      self.mixed_regime_request,
      MocReflectedDomainMixedRegimeBoundaryRequest,
    ):
      raise TypeError(
        'mixed_regime_request must be a '
        'MocReflectedDomainMixedRegimeBoundaryRequest or None'
      )
    ####
    if self.mixed_regime_boundary_reference is not None and not isinstance(
      self.mixed_regime_boundary_reference,
      MocReflectedDomainMixedRegimeBoundaryResult,
    ):
      raise TypeError(
        'mixed_regime_boundary_reference must be a '
        'MocReflectedDomainMixedRegimeBoundaryResult or None'
      )
    ####
    if self.mixed_regime_boundary_reference is not None:
      if self.mixed_regime_request is None:
        raise ValueError(
          'mixed_regime_boundary_reference requires a mixed_regime_request'
        )
      ####
      if self.mixed_regime_boundary_reference.request is not self.mixed_regime_request:
        raise ValueError(
          'mixed_regime_boundary_reference must retain the exact '
          'mixed_regime_request object'
        )
      ####
      if self.closure is None or self.mixed_regime_boundary_reference.closure is not self.closure:
        raise ValueError(
          'mixed_regime_boundary_reference must retain the exact closure object'
        )
      ####
    ####
    if self.coupled_request is not None and not isinstance(
      self.coupled_request,
      MocReflectedDomainCoupledEulerFreeBoundaryRequest,
    ):
      raise TypeError(
        'coupled_request must be a '
        'MocReflectedDomainCoupledEulerFreeBoundaryRequest or None'
      )
    ####
    if self.coupled_field is not None and not isinstance(
      self.coupled_field,
      MocReflectedDomainCoupledEulerFreeBoundaryResult,
    ):
      raise TypeError(
        'coupled_field must be a '
        'MocReflectedDomainCoupledEulerFreeBoundaryResult or None'
      )
    ####
    if self.physical_field_handoff is not None and not isinstance(
      self.physical_field_handoff,
      MocReflectedDomainGlobalPhysicalFieldHandoff,
    ):
      raise TypeError(
        'physical_field_handoff must be a '
        'MocReflectedDomainGlobalPhysicalFieldHandoff or None'
      )
    ####
    if (
      self.transonic_shock_interface_field_placement is not None
      and not isinstance(
        self.transonic_shock_interface_field_placement,
        MocTransonicShockInterfaceFieldPlacementResult,
      )
    ):
      raise TypeError(
        'transonic_shock_interface_field_placement must be a '
        'MocTransonicShockInterfaceFieldPlacementResult or None'
      )
    ####
    if self.boundary_pressure_profile is not None and not isinstance(
      self.boundary_pressure_profile,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile,
    ):
      raise TypeError(
        'boundary_pressure_profile must be a '
        'MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile '
        'or None'
      )
    ####
    if self.boundary_geometry_profile is not None and not isinstance(
      self.boundary_geometry_profile,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile,
    ):
      raise TypeError(
        'boundary_geometry_profile must be a '
        'MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile '
        'or None'
      )
    ####
    if self.boundary_pressure_profile is not None and self.coupled_request is not None:
      profile = self.boundary_pressure_profile
      if (
        self.coupled_request.free_boundary_pressure_profile_Pa
        != profile.pressure_Pa
        or self.coupled_request.free_boundary_pressure_profile_x_stations_m
        != profile.x_stations_m
        or self.coupled_request.free_boundary_pressure_profile_source
        != profile.source
      ):
        raise ValueError(
          'boundary_pressure_profile must match the coupled request pressure '
          'handoff exactly'
        )
      ####
    ####
    if self.boundary_geometry_profile is not None and self.coupled_request is not None:
      profile = self.boundary_geometry_profile
      if (
        self.coupled_request.free_boundary_geometry_profile_y_m
        != profile.boundary_y_m
        or self.coupled_request.free_boundary_geometry_profile_x_stations_m
        != profile.x_stations_m
        or self.coupled_request.free_boundary_geometry_profile_source
        != profile.source
        or self.coupled_request.free_boundary_geometry_profile_lower_ordinate_m
        != profile.lower_ordinate_m
      ):
        raise ValueError(
          'boundary_geometry_profile must match the coupled request geometry '
          'handoff exactly'
        )
      ####
    ####
    if self.downstream_boundary_response is not None and not isinstance(
      self.downstream_boundary_response,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse,
    ):
      raise TypeError(
        'downstream_boundary_response must be a '
        'MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse or None'
      )
    ####
    if self.downstream_boundary_trace is not None and not isinstance(
      self.downstream_boundary_trace,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace,
    ):
      raise TypeError(
        'downstream_boundary_trace must be a '
        'MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace or None'
      )
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def source_closure_fingerprint(self) -> str | None:
    if self.closure is None:
      return None
    ####
    return moc_reflected_domain_global_physical_closure_fingerprint(
      self.closure
    )
  ####

  @property
  def closure_lineage_verified(self) -> bool:
    """Whether the candidate retains one exact closure identity end to end."""

    fingerprint = self.source_closure_fingerprint
    return bool(
      fingerprint is not None
      and self.mixed_regime_request is not None
      and self.mixed_regime_request.closure_fingerprint == fingerprint
      and (
        self.mixed_regime_boundary_reference is None
        or (
          self.mixed_regime_boundary_reference.request
          is self.mixed_regime_request
          and self.mixed_regime_boundary_reference.closure is self.closure
          and self.mixed_regime_boundary_reference.request.closure_fingerprint
          == fingerprint
        )
      )
      and self.coupled_request is not None
      and self.coupled_request.source_closure_fingerprint == fingerprint
      and (
        self.boundary_pressure_profile is None
        or (
          self.boundary_pressure_profile.source_closure_fingerprint == fingerprint
          and self.coupled_request.free_boundary_pressure_profile_Pa
          == self.boundary_pressure_profile.pressure_Pa
          and self.coupled_request.free_boundary_pressure_profile_x_stations_m
          == self.boundary_pressure_profile.x_stations_m
          and self.coupled_request.free_boundary_pressure_profile_source
          == self.boundary_pressure_profile.source
        )
      )
      and (
        self.boundary_geometry_profile is None
        or (
          self.boundary_geometry_profile.source_closure_fingerprint
          == fingerprint
          and self.coupled_request.free_boundary_geometry_profile_y_m
          == self.boundary_geometry_profile.boundary_y_m
          and self.coupled_request.free_boundary_geometry_profile_x_stations_m
          == self.boundary_geometry_profile.x_stations_m
          and self.coupled_request.free_boundary_geometry_profile_source
          == self.boundary_geometry_profile.source
          and self.coupled_request.free_boundary_geometry_profile_lower_ordinate_m
          == self.boundary_geometry_profile.lower_ordinate_m
        )
      )
      and (
        self.coupled_field is None
        or (
          self.coupled_field.request is self.coupled_request
          and self.coupled_field.request.source_closure_fingerprint == fingerprint
        )
      )
      and (
        self.coupled_field_audit is None
        or getattr(self.coupled_field_audit, 'candidate', None)
        is self.coupled_field
      )
      and (
        self.transonic_shock_interface_field_placement is None
        or (
          self.closure is not None
          and self.closure.global_euler is not None
          and self.closure.global_euler.physical_field is not None
          and self.closure.global_euler.physical_field.field is not None
          and self.transonic_shock_interface_field_placement.request.field
          is self.closure.global_euler.physical_field.field
          and self.transonic_shock_interface_field_placement.field
          is self.closure.global_euler.physical_field.field
          and self.coupled_request.transonic_shock_interface_field_placement
          is self.transonic_shock_interface_field_placement
        )
      )
    )
  ####

  @property
  def normalized_coupled_state_residual_vector(self) -> tuple[float, ...] | None:
    """Return the retained coupled-state residual vector in tolerance units.

    The vector is derived only from the exact retained coupled request and
    field.  Its first five entries are the conservative cell residual
    channels; the remaining entries cover the free-boundary pressure,
    free-boundary and cell-centered centerline normal-velocity fractions,
    boundary shape, and the solver's declared entropy-transport loss
    tolerance.  The centerline entry is retained as a diagnostic comparison
    channel for compatibility; it is not a physical boundary equation.  This
    is a research comparison vector, not a canonical closure or promotion
    gate.
    """

    request = self.coupled_request
    field = self.coupled_field
    if request is None or field is None:
      return None
    ####
    conservative = (
      field.maximum_conservative_mass_residual,
      field.maximum_conservative_streamwise_momentum_residual,
      field.maximum_conservative_transverse_momentum_residual,
      field.maximum_conservative_energy_residual,
      field.maximum_conservative_euler_residual,
    )
    if any(value is None for value in conservative):
      return None
    ####
    tolerance = float(request.euler_residual_tolerance)
    if not isfinite(tolerance) or tolerance <= 0.0:
      return None
    ####
    pressure_targets = request.free_boundary_pressure_profile_Pa
    if pressure_targets is None:
      pressure_targets = (
        float(request.mixed_regime_request.ambient_pressure_Pa),
      ) * request.axial_cell_count
    ####
    pressure_residuals = tuple(field.free_boundary_pressure_residuals_Pa)
    if len(pressure_targets) != len(pressure_residuals):
      return None
    ####
    pressure_fraction = float(
      request.free_boundary_pressure_tolerance_fraction
    )
    if not isfinite(pressure_fraction) or pressure_fraction <= 0.0:
      return None
    ####
    pressure_metric = max(
      (
        abs(float(residual))
        / max(abs(float(target)) * pressure_fraction, 1.0e-12)
        for residual, target in zip(
          pressure_residuals,
          pressure_targets,
          strict=True,
        )
      ),
      default=0.0,
    )
    normal_fraction = field.maximum_free_boundary_normal_velocity_residual_fraction
    centerline_fraction = field.maximum_centerline_normal_velocity_residual_fraction
    shape_residual = field.maximum_shape_residual_m
    entropy_residual = field.maximum_entropy_transport_residual
    shape_tolerance = float(request.shape_convergence_tolerance)
    entropy_tolerance = _COUPLED_EULER_ENTROPY_TRANSPORT_TOLERANCE
    if (
      normal_fraction is None
      or centerline_fraction is None
      or shape_residual is None
      or entropy_residual is None
      or not isfinite(shape_tolerance)
      or shape_tolerance <= 0.0
    ):
      return None
    ####
    vector = tuple(
      float(value) / tolerance for value in conservative
    ) + (
      float(pressure_metric),
      float(normal_fraction)
      / float(request.free_boundary_normal_velocity_tolerance_fraction),
      float(centerline_fraction)
      / float(request.centerline_normal_velocity_tolerance_fraction),
      float(shape_residual) / shape_tolerance,
      float(entropy_residual) / entropy_tolerance,
    )
    if any(not isfinite(value) or value < 0.0 for value in vector):
      return None
    ####
    return vector
  ####

  @property
  def normalized_physical_coupled_state_residual_vector(
    self,
  ) -> tuple[float, ...] | None:
    """Return a coupled-state vector with the audited centerline equation.

    This vector intentionally remains separate from the compatibility vector
    above.  Its centerline slot is populated only when the independent audit
    has replayed the material-wall face equation and verified its dimensional
    mass, momentum, and energy residuals.  Research Rusanov centerline modes
    therefore return ``None`` instead of being silently promoted into this
    physical channel set.
    """

    vector = self.normalized_coupled_state_residual_vector
    audit = self.coupled_field_audit
    boundary_residual = (
      None
      if audit is None
      else getattr(audit, 'maximum_centerline_boundary_normalized_residual', None)
    )
    if (
      vector is None
      or len(vector) != len(GLOBAL_COUPLED_DOWNSTREAM_STATE_RESIDUAL_CHANNELS)
      or audit is None
      or not self.closure_lineage_verified
      or getattr(audit, 'candidate', None) is not self.coupled_field
      or not getattr(audit, 'centerline_boundary_equation_ready', False)
      or boundary_residual is None
      or not isfinite(float(boundary_residual))
      or float(boundary_residual) < 0.0
    ):
      return None
    ####
    physical_vector = (
      tuple(float(value) for value in vector[:7])
      + (float(boundary_residual),)
      + tuple(float(value) for value in vector[8:])
    )
    if any(not isfinite(value) or value < 0.0 for value in physical_vector):
      return None
    ####
    return physical_vector
  ####

  @property
  def signed_coupled_state_residual_channels_by_cell(
    self,
  ) -> tuple[tuple[float, float, float, float, float], ...] | None:
    """Return the independently replayed directional Euler residual map.

    The map is retained as a solver-owned handoff for a future simultaneous
    global update.  It is intentionally not collapsed into the existing
    nonnegative ten-channel admission vector: the composite Euler entry is a
    magnitude, while the first four entries preserve signed local mass,
    momentum, and energy directions.  Missing or unreplayed maps fail closed.
    """

    field = self.coupled_field
    audit = self.coupled_field_audit
    values = () if field is None else tuple(field.signed_residual_channels_by_cell)
    if (
      field is None
      or audit is None
      or not self.closure_lineage_verified
      or getattr(audit, 'candidate', None) is not field
      or not getattr(audit, 'signed_residual_report_verified', False)
      or not values
      or any(
        len(row) != 5
        or any(not isfinite(float(value)) for value in row)
        for row in values
      )
    ):
      return None
    ####
    return tuple(tuple(float(value) for value in row) for row in values)
  ####

  @property
  def maximum_normalized_coupled_state_residual(self) -> float | None:
    """Return the maximum normalized retained coupled-state residual."""

    vector = self.normalized_coupled_state_residual_vector
    return None if vector is None else max(vector, default=0.0)
  ####

  @property
  def maximum_normalized_physical_coupled_state_residual(
    self,
  ) -> float | None:
    """Return the maximum normalized residual with the physical boundary slot."""

    vector = self.normalized_physical_coupled_state_residual_vector
    return None if vector is None else max(vector, default=0.0)
  ####

  @property
  def characteristic_outlet_face_audit_required(self) -> bool:
    request = self.coupled_request
    return bool(
      request is not None
      and request.outlet_static_pressure_Pa is not None
      and request.outlet_boundary_mode
      is MocReflectedDomainCoupledEulerOutletBoundaryMode
      .CHARACTERISTIC_PRESSURE_RESEARCH
    )
  ####

  @property
  def characteristic_outlet_face_audit(
    self,
  ) -> MocCoupledEulerCharacteristicOutletFaceAudit | None:
    """Independently replay an explicitly requested characteristic outlet."""

    if not self.characteristic_outlet_face_audit_required:
      return None
    ####
    if self.coupled_field is None:
      return None
    ####
    from exhaust_plume.validation.moc_coupled_euler_pressure_outlet_face_audit import (
      measure_moc_coupled_euler_characteristic_outlet_face_audit,
    )

    try:
      return measure_moc_coupled_euler_characteristic_outlet_face_audit(
        self.coupled_field
      )
    except ValueError:
      return None
    ####
  ####

  @property
  def characteristic_outlet_face_condition_verified(self) -> bool:
    audit = self.characteristic_outlet_face_audit
    return bool(audit is not None and audit.boundary_condition_verified)
  ####

  @property
  def local_coupled_field_verified(self) -> bool:
    """Whether the downstream candidate and its independent audit both pass."""

    return bool(
      self.coupled_field is not None
      and self.coupled_field_audit is not None
      and self.coupled_field.status
      is MocReflectedDomainCoupledEulerFreeBoundaryStatus
      .CONVERGED_LOCAL_PHYSICAL_CLOSURE
      and self.coupled_field.converged
      and getattr(self.coupled_field_audit, 'converged', False)
      and getattr(self.coupled_field_audit, 'local_consistency_verified', False)
      and self.closure_lineage_verified
      and (
        not self.characteristic_outlet_face_audit_required
        or self.characteristic_outlet_face_condition_verified
      )
    )
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalCoupledDownstreamStatus
      .CONVERGED_LOCAL_COUPLED_FIELD
      and self.local_coupled_field_verified
    )
  ####

  @property
  def global_coupling_verified(self) -> bool:
    """Whether downstream response was iterated back into the global solve."""

    return False
  ####

  @property
  def downstream_boundary_closure_verified(self) -> bool:
    """The candidate never satisfies the canonical downstream gate."""

    return False
  ####

  @property
  def mixed_regime_reference_verified(self) -> bool:
    """Whether the bound mixed-regime reference passed its research gates."""

    return bool(
      self.mixed_regime_boundary_reference is not None
      and self.mixed_regime_boundary_reference.converged
      and self.closure_lineage_verified
    )
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    return True
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_chain_termination_decision(self) -> MocChainTerminationDecision:
    reason = (
      MocChainTerminationReason.FIDELITY_NOT_ALLOWED
      if self.local_coupled_field_verified
      else MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
    )
    return MocChainTerminationDecision(
      physical_termination=False,
      reason=reason,
      message=self.message,
      diagnostics={
        'termination_model': GLOBAL_COUPLED_DOWNSTREAM_MODEL,
        'status': self.status.value,
        'source_closure_fingerprint': self.source_closure_fingerprint,
        'closure_lineage_verified': self.closure_lineage_verified,
        'local_coupled_field_verified': self.local_coupled_field_verified,
        'characteristic_outlet_face_audit_required': (
          self.characteristic_outlet_face_audit_required
        ),
        'characteristic_outlet_face_condition_verified': (
          self.characteristic_outlet_face_condition_verified
        ),
        'mixed_regime_reference_verified': self.mixed_regime_reference_verified,
        'global_coupling_verified': self.global_coupling_verified,
        'downstream_boundary_closure_verified': (
          self.downstream_boundary_closure_verified
        ),
        'chain_promotion_blocked': self.chain_promotion_blocked,
        'production_claim_allowed': self.production_claim_allowed,
      },
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': GLOBAL_COUPLED_DOWNSTREAM_MODEL,
      'status': self.status.value,
      'converged': self.converged,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'closure_lineage_verified': self.closure_lineage_verified,
      'local_coupled_field_verified': self.local_coupled_field_verified,
      'characteristic_outlet_face_audit_required': (
        self.characteristic_outlet_face_audit_required
      ),
      'characteristic_outlet_face_condition_verified': (
        self.characteristic_outlet_face_condition_verified
      ),
      'characteristic_outlet_face_audit': (
        None
        if self.characteristic_outlet_face_audit is None
        else self.characteristic_outlet_face_audit.as_report()
      ),
      'normalized_coupled_state_residual_channels': (
        GLOBAL_COUPLED_DOWNSTREAM_STATE_RESIDUAL_CHANNELS
      ),
      'normalized_coupled_state_residual_vector': (
        self.normalized_coupled_state_residual_vector
      ),
      'normalized_physical_coupled_state_residual_channels': (
        GLOBAL_COUPLED_DOWNSTREAM_PHYSICAL_STATE_RESIDUAL_CHANNELS
      ),
      'normalized_physical_coupled_state_residual_vector': (
        self.normalized_physical_coupled_state_residual_vector
      ),
      'signed_coupled_state_residual_channels_by_cell': (
        self.signed_coupled_state_residual_channels_by_cell
      ),
      'maximum_normalized_coupled_state_residual': (
        self.maximum_normalized_coupled_state_residual
      ),
      'maximum_normalized_physical_coupled_state_residual': (
        self.maximum_normalized_physical_coupled_state_residual
      ),
      'mixed_regime_reference_verified': self.mixed_regime_reference_verified,
      'global_coupling_verified': self.global_coupling_verified,
      'downstream_boundary_closure_verified': (
        self.downstream_boundary_closure_verified
      ),
      'mixed_regime_request': (
        None
        if self.mixed_regime_request is None
        else self.mixed_regime_request.as_report()
      ),
      'mixed_regime_boundary_reference': (
        None
        if self.mixed_regime_boundary_reference is None
        else self.mixed_regime_boundary_reference.as_report()
      ),
      'coupled_request': (
        None
        if self.coupled_request is None
        else self.coupled_request.as_report()
      ),
      'coupled_field': (
        None
        if self.coupled_field is None
        else self.coupled_field.as_report()
      ),
      'coupled_field_audit': (
        None
        if self.coupled_field_audit is None
        else self.coupled_field_audit.as_report()
      ),
      'physical_field_handoff': (
        None
        if self.physical_field_handoff is None
        else self.physical_field_handoff.as_report()
      ),
      'transonic_shock_interface_field_placement': (
        None
        if self.transonic_shock_interface_field_placement is None
        else self.transonic_shock_interface_field_placement.as_report()
      ),
      'boundary_pressure_profile': (
        None
        if self.boundary_pressure_profile is None
        else self.boundary_pressure_profile.as_report()
      ),
      'boundary_geometry_profile': (
        None
        if self.boundary_geometry_profile is None
        else self.boundary_geometry_profile.as_report()
      ),
      'downstream_boundary_response': (
        None
        if self.downstream_boundary_response is None
        else self.downstream_boundary_response.as_report()
      ),
      'downstream_boundary_trace': (
        None
        if self.downstream_boundary_trace is None
        else self.downstream_boundary_trace.as_report()
      ),
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'chain_termination_decision': self.as_chain_termination_decision().as_report(),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult:
  """Receipt for downstream-only consumption of an upstream proposal.

  The receipt records exact profile conversion and downstream solver
  consumption.  It intentionally cannot report upstream global coupling,
  canonical free-boundary closure, chain promotion, or production validity:
  the coupled field remains a separate research solver lane.
  """

  status: MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
  closure: MocReflectedDomainGlobalPhysicalClosureResult | None
  proposal: MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal | None
  boundary_pressure_profile: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile | None
  ) = None
  boundary_geometry_profile: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile | None
  ) = None
  downstream_result: MocReflectedDomainGlobalCoupledDownstreamResult | None = None
  pressure_profile_consumed: bool = False
  geometry_profile_consumed: bool = False
  source_lineage_verified: bool = False
  independent_audit_verified: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus,
    ):
      raise TypeError(
        'status must be a '
        'MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus'
      )
    ####
    if self.closure is not None and not isinstance(
      self.closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError(
        'closure must be a '
        'MocReflectedDomainGlobalPhysicalClosureResult or None'
      )
    ####
    if self.proposal is not None and not isinstance(
      self.proposal,
      MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal,
    ):
      raise TypeError(
        'proposal must be a '
        'MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal '
        'or None'
      )
    ####
    if self.boundary_pressure_profile is not None and not isinstance(
      self.boundary_pressure_profile,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile,
    ):
      raise TypeError(
        'boundary_pressure_profile must be a '
        'MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile '
        'or None'
      )
    ####
    if self.boundary_geometry_profile is not None and not isinstance(
      self.boundary_geometry_profile,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile,
    ):
      raise TypeError(
        'boundary_geometry_profile must be a '
        'MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile '
        'or None'
      )
    ####
    if self.downstream_result is not None and not isinstance(
      self.downstream_result,
      MocReflectedDomainGlobalCoupledDownstreamResult,
    ):
      raise TypeError(
        'downstream_result must be a '
        'MocReflectedDomainGlobalCoupledDownstreamResult or None'
      )
    ####
    for name in (
      'pressure_profile_consumed',
      'geometry_profile_consumed',
      'source_lineage_verified',
      'independent_audit_verified',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.status is (
      MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
      .CONSUMED_BY_COUPLED_DOWNSTREAM
    ) and not (
      self.closure is not None
      and self.proposal is not None
      and self.boundary_pressure_profile is not None
      and self.boundary_geometry_profile is not None
      and self.downstream_result is not None
      and self.pressure_profile_consumed
      and self.geometry_profile_consumed
      and self.source_lineage_verified
      and self.independent_audit_verified
    ):
      raise ValueError(
        'a consumed downstream feedback result must retain both consumed '
        'profiles, exact lineage, and an independent audit'
      )
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def source_closure_fingerprint(self) -> str | None:
    if self.closure is None:
      return None
    ####
    return moc_reflected_domain_global_physical_closure_fingerprint(
      self.closure
    )
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
      .CONSUMED_BY_COUPLED_DOWNSTREAM
      and self.downstream_result is not None
      and self.downstream_result.converged
      and self.pressure_profile_consumed
      and self.geometry_profile_consumed
      and self.source_lineage_verified
      and self.independent_audit_verified
    )
  ####

  @property
  def global_coupling_verified(self) -> bool:
    """A downstream profile handoff never closes the upstream global solve."""

    return False
  ####

  @property
  def downstream_boundary_closure_verified(self) -> bool:
    """The coupled candidate remains below canonical boundary closure."""

    return False
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    return True
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': GLOBAL_COUPLED_DOWNSTREAM_UPSTREAM_FEEDBACK_CONSUMER_MODEL,
      'status': self.status.value,
      'converged': self.converged,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'proposal': (
        None if self.proposal is None else self.proposal.as_report()
      ),
      'boundary_pressure_profile': (
        None
        if self.boundary_pressure_profile is None
        else self.boundary_pressure_profile.as_report()
      ),
      'boundary_geometry_profile': (
        None
        if self.boundary_geometry_profile is None
        else self.boundary_geometry_profile.as_report()
      ),
      'downstream_result': (
        None
        if self.downstream_result is None
        else self.downstream_result.as_report()
      ),
      'pressure_profile_consumed': self.pressure_profile_consumed,
      'geometry_profile_consumed': self.geometry_profile_consumed,
      'source_lineage_verified': self.source_lineage_verified,
      'independent_audit_verified': self.independent_audit_verified,
      'global_coupling_verified': self.global_coupling_verified,
      'downstream_boundary_closure_verified': (
        self.downstream_boundary_closure_verified
      ),
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'claim_status': (
        'research-only-downstream-feedback-consumption; upstream global '
        're-solve, canonical boundary closure, refinement, external '
        'validation, chain promotion, and production claims remain open'
      ),
      'message': self.message,
    }
  ####
####


def build_reflected_domain_global_coupled_downstream_boundary_trace(
  candidate: MocReflectedDomainGlobalCoupledDownstreamResult,
) -> MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace:
  """Build an explicit full-state trace from an audited coupled field.

  The result is a local boundary contract for visualization, signature
  sampling, and the future global feedback operator.  It is not converted
  into the supersonic ``MocReflectedDomainDownstreamBoundaryResult`` because
  the coupled field may contain subsonic states.  No extrapolation or
  endpoint hold is used: the trace is built only from the retained top-row
  cell states and the retained free-boundary nodes.
  """

  def failure(
    status: MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus,
    message: str,
  ) -> MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace:
    return MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace(
      status=status,
      model=GLOBAL_COUPLED_DOWNSTREAM_BOUNDARY_TRACE_MODEL,
      source_closure_fingerprint=(
        None
        if not isinstance(candidate, MocReflectedDomainGlobalCoupledDownstreamResult)
        else candidate.source_closure_fingerprint
      ),
      message=message,
    )
  ####

  if not isinstance(candidate, MocReflectedDomainGlobalCoupledDownstreamResult):
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.INVALID_INPUT,
      'candidate must be a '
      'MocReflectedDomainGlobalCoupledDownstreamResult',
    )
  ####
  fingerprint = candidate.source_closure_fingerprint
  if fingerprint is None or not candidate.closure_lineage_verified:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.LINEAGE_FAILURE,
      'coupled boundary trace requires the exact retained global closure '
      'lineage; no cross-field trace was reconstructed',
    )
  ####
  field = candidate.coupled_field
  audit = candidate.coupled_field_audit
  if (
    field is None
    or field.request is None
    or audit is None
    or not candidate.local_coupled_field_verified
  ):
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      'coupled boundary trace requires a locally converged coupled field and '
      'its independent audit',
    )
  ####

  request = field.request
  axial_count = int(request.axial_cell_count)
  transverse_count = int(request.transverse_cell_count)
  points = tuple(field.free_boundary_points_m)
  states = tuple(field.conservative_states_by_cell)
  expected_state_count = axial_count * transverse_count
  if (
    axial_count < 1
    or transverse_count < 1
    or len(points) != axial_count + 1
    or len(states) != expected_state_count
  ):
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      'coupled field retained no rectangular top-row state/node alignment '
      'for boundary trace reconstruction',
    )
  ####
  if any(
    second[0] <= first[0]
    for first, second in zip(points, points[1:])
  ):
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      'coupled boundary nodes must be strictly ordered in x before trace '
      'reconstruction',
    )
  ####

  control_samples = request.mixed_regime_request.control_section.samples
  if not control_samples:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      'coupled boundary trace requires at least one retained control-section '
      'thermodynamic sample',
    )
  ####
  gamma = float(control_samples[0].gamma)
  gas_constant = float(request.gas_constant_J_kgK)
  if not isfinite(gamma) or gamma <= 1.0 or not isfinite(gas_constant) or gas_constant <= 0.0:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      'coupled boundary trace received invalid gas properties',
    )
  ####

  top_states = tuple(
    states[column * transverse_count + transverse_count - 1]
    for column in range(axial_count)
  )

  def averaged_state(left: tuple[float, ...], right: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(0.5 * (float(first) + float(second)) for first, second in zip(left, right, strict=True))
  ####

  node_states = tuple(
    top_states[0]
    if node_index == 0
    else top_states[-1]
    if node_index == axial_count
    else averaged_state(top_states[node_index - 1], top_states[node_index])
    for node_index in range(axial_count + 1)
  )

  def build_sample(
    point: tuple[float, float],
    conservative_state: tuple[float, ...],
  ) -> MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceSample:
    if len(conservative_state) != 4:
      raise ValueError('coupled top-row state must contain four values')
    ####
    density = float(conservative_state[0])
    if density <= 0.0 or not isfinite(density):
      raise ValueError('coupled top-row density must be positive')
    ####
    velocity_u = float(conservative_state[1]) / density
    velocity_v = float(conservative_state[2]) / density
    kinetic = 0.5 * density * (velocity_u * velocity_u + velocity_v * velocity_v)
    static_pressure = (gamma - 1.0) * (
      float(conservative_state[3]) - kinetic
    )
    if static_pressure <= 0.0 or not isfinite(static_pressure):
      raise ValueError('coupled top-row pressure must be positive')
    ####
    temperature = static_pressure / (density * gas_constant)
    sound_speed = sqrt(gamma * static_pressure / density)
    speed = hypot(velocity_u, velocity_v)
    mach = speed / sound_speed
    pressure_factor = 1.0 + 0.5 * (gamma - 1.0) * mach * mach
    total_pressure = static_pressure * pressure_factor ** (
      gamma / (gamma - 1.0)
    )
    entropy_proxy = static_pressure / density ** gamma
    return MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceSample(
      point_m=point,
      conservative_state=tuple(float(value) for value in conservative_state),
      density_kg_m3=density,
      velocity_u_m_s=velocity_u,
      velocity_v_m_s=velocity_v,
      static_pressure_Pa=static_pressure,
      temperature_K=temperature,
      mach=mach,
      total_pressure_Pa=total_pressure,
      entropy_proxy=entropy_proxy,
      flow_angle_rad=atan2(velocity_v, velocity_u),
      gamma=gamma,
    )
  ####

  try:
    samples = tuple(
      build_sample(point, state)
      for point, state in zip(points, node_states, strict=True)
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      f'coupled boundary state reconstruction failed: {error}',
    )
  ####

  pressure_targets = request.free_boundary_pressure_profile_Pa
  if pressure_targets is None:
    pressure_targets = tuple(
      float(request.mixed_regime_request.ambient_pressure_Pa)
      for _ in range(axial_count)
    )
  ####
  if len(pressure_targets) != axial_count:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      'coupled boundary pressure targets do not align with cell columns',
    )
  ####
  node_targets = tuple(
    float(pressure_targets[0])
    if node_index == 0
    else float(pressure_targets[-1])
    if node_index == axial_count
    else 0.5
    * (float(pressure_targets[node_index - 1]) + float(pressure_targets[node_index]))
    for node_index in range(axial_count + 1)
  )
  reported_pressure_residuals = tuple(field.free_boundary_pressure_residuals_Pa)
  if len(reported_pressure_residuals) != axial_count:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      'coupled field pressure residuals do not align with cell columns',
    )
  ####
  pressure_residuals = tuple(
    float(reported_pressure_residuals[0])
    if node_index == 0
    else float(reported_pressure_residuals[-1])
    if node_index == axial_count
    else 0.5
    * (
      float(reported_pressure_residuals[node_index - 1])
      + float(reported_pressure_residuals[node_index])
    )
    for node_index in range(axial_count + 1)
  )
  reported_signed_pressure_residuals = tuple(
    field.free_boundary_signed_pressure_residuals_Pa
  )
  if len(reported_signed_pressure_residuals) != axial_count:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      'coupled field signed pressure residuals do not align with cell columns',
    )
  ####
  signed_pressure_residuals = tuple(
    float(reported_signed_pressure_residuals[0])
    if node_index == 0
    else float(reported_signed_pressure_residuals[-1])
    if node_index == axial_count
    else 0.5
    * (
      float(reported_signed_pressure_residuals[node_index - 1])
      + float(reported_signed_pressure_residuals[node_index])
    )
    for node_index in range(axial_count + 1)
  )
  pressure_fractions = tuple(
    residual / max(abs(target), 1.0)
    for residual, target in zip(pressure_residuals, node_targets, strict=True)
  )

  reported_normal_residuals = tuple(
    field.free_boundary_normal_velocity_residuals_m_s
  )
  if len(reported_normal_residuals) != axial_count:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      'coupled field normal-velocity residuals do not align with cell columns',
    )
  ####
  normal_residuals = tuple(float(value) for value in reported_normal_residuals)
  reported_signed_normal_residuals = tuple(
    field.free_boundary_signed_normal_velocity_residuals_m_s
  )
  if len(reported_signed_normal_residuals) != axial_count:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      'coupled field signed normal-velocity residuals do not align with cell '
      'columns',
    )
  ####
  signed_normal_residuals = tuple(
    float(value) for value in reported_signed_normal_residuals
  )
  reported_centerline_residuals = tuple(
    field.centerline_normal_velocity_residuals_m_s
  )
  if len(reported_centerline_residuals) != axial_count:
    return failure(
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
      'coupled field centerline normal-velocity residuals do not align with '
      'cell columns',
    )
  ####
  centerline_residuals = tuple(
    float(value) for value in reported_centerline_residuals
  )
  normal_fractions: list[float] = []
  tangent_residuals: list[float] = []
  for column, (first, second) in enumerate(zip(samples, samples[1:])):
    dx = second.point_m[0] - first.point_m[0]
    dy = second.point_m[1] - first.point_m[1]
    segment_length = hypot(dx, dy)
    if segment_length <= 0.0:
      return failure(
        MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus.FIELD_NOT_READY,
        'coupled boundary contains a zero-length segment',
      )
    ####
    segment_speed = hypot(
      0.5 * (first.velocity_u_m_s + second.velocity_u_m_s),
      0.5 * (first.velocity_v_m_s + second.velocity_v_m_s),
    )
    normal_fractions.append(
      normal_residuals[column] / max(segment_speed, 1.0e-12)
    )
    tangent_angle = atan2(dy, dx)
    flow_angle = atan2(
      sin(first.flow_angle_rad) + sin(second.flow_angle_rad),
      cos(first.flow_angle_rad) + cos(second.flow_angle_rad),
    )
    tangent_residuals.append(
      abs(atan2(sin(flow_angle - tangent_angle), cos(flow_angle - tangent_angle)))
    )
  ####

  pressure_tolerance = float(
    request.free_boundary_pressure_tolerance_fraction
  )
  normal_tolerance = float(
    request.free_boundary_normal_velocity_tolerance_fraction
  )
  centerline_tolerance = float(
    request.centerline_normal_velocity_tolerance_fraction
  )
  tangent_tolerance = 5.0e-2
  audit_verified = bool(
    getattr(audit, 'converged', False)
    and getattr(audit, 'local_consistency_verified', False)
  )
  residuals_verified = bool(
    all(value <= pressure_tolerance for value in pressure_fractions)
    and all(value <= normal_tolerance for value in normal_fractions)
    and all(value <= tangent_tolerance for value in tangent_residuals)
  )
  boundary_condition_verified = bool(field.free_boundary_condition_verified)
  centerline_condition_verified = bool(
    field.centerline_condition_verified
    and getattr(audit, 'centerline_condition_verified', False)
    and field.maximum_centerline_normal_velocity_residual_fraction is not None
    and field.maximum_centerline_normal_velocity_residual_fraction
    <= centerline_tolerance
  )
  residuals_verified = bool(residuals_verified and centerline_condition_verified)
  state_samples_verified = bool(
    len(samples) == len(points)
    and all(sample.gamma == gamma for sample in samples)
  )
  geometry_verified = bool(
    len(points) >= 2
    and all(
      second[0] > first[0]
      for first, second in zip(points, points[1:])
    )
  )
  local_verified = bool(
    audit_verified
    and boundary_condition_verified
    and state_samples_verified
    and geometry_verified
    and residuals_verified
  )
  status = (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus
    .CONVERGED_LOCAL_TRACE
    if local_verified
    else MocReflectedDomainGlobalCoupledDownstreamBoundaryTraceStatus
    .TRACE_RESIDUAL_FAILURE
  )
  return MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace(
    status=status,
    model=GLOBAL_COUPLED_DOWNSTREAM_BOUNDARY_TRACE_MODEL,
    source_closure_fingerprint=fingerprint,
    samples=samples,
    pressure_residuals_Pa=pressure_residuals,
    signed_pressure_residuals_Pa=signed_pressure_residuals,
    pressure_residual_fractions=pressure_fractions,
    normal_velocity_residuals_m_s=normal_residuals,
    signed_normal_velocity_residuals_m_s=signed_normal_residuals,
    normal_velocity_residual_fractions=tuple(normal_fractions),
    centerline_normal_velocity_residuals_m_s=centerline_residuals,
    tangent_residuals_rad=tuple(tangent_residuals),
    geometry_verified=geometry_verified,
    state_samples_verified=state_samples_verified,
    field_audit_verified=audit_verified,
    boundary_condition_verified=boundary_condition_verified,
    centerline_condition_verified=centerline_condition_verified,
    residuals_verified=residuals_verified,
    pressure_tolerance_fraction=pressure_tolerance,
    normal_velocity_tolerance_fraction=normal_tolerance,
    centerline_normal_velocity_tolerance_fraction=centerline_tolerance,
    tangent_tolerance_rad=tangent_tolerance,
    message=(
      'solver-owned coupled-Euler boundary trace reconstructed from retained '
      'top-row states; canonical global feedback, mixed-regime closure, '
      'refinement, external validation, and production promotion remain open'
    ),
  )
####


def _failure(
  status: MocReflectedDomainGlobalCoupledDownstreamStatus,
  message: str,
  *,
  closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None,
  mixed_regime_request: MocReflectedDomainMixedRegimeBoundaryRequest | None = None,
  mixed_regime_boundary_reference: (
    MocReflectedDomainMixedRegimeBoundaryResult | None
  ) = None,
  coupled_request: MocReflectedDomainCoupledEulerFreeBoundaryRequest | None = None,
  coupled_field: MocReflectedDomainCoupledEulerFreeBoundaryResult | None = None,
  coupled_field_audit: Any | None = None,
  physical_field_handoff: MocReflectedDomainGlobalPhysicalFieldHandoff | None = None,
  transonic_shock_interface_field_placement: (
    MocTransonicShockInterfaceFieldPlacementResult | None
  ) = None,
  boundary_pressure_profile: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile | None
  ) = None,
  boundary_geometry_profile: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile | None
  ) = None,
  downstream_boundary_response: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse | None
  ) = None,
) -> MocReflectedDomainGlobalCoupledDownstreamResult:
  candidate = MocReflectedDomainGlobalCoupledDownstreamResult(
    status=status,
    closure=closure,
    mixed_regime_request=mixed_regime_request,
    mixed_regime_boundary_reference=mixed_regime_boundary_reference,
    coupled_request=coupled_request,
    coupled_field=coupled_field,
    coupled_field_audit=coupled_field_audit,
    physical_field_handoff=physical_field_handoff,
    transonic_shock_interface_field_placement=(
      transonic_shock_interface_field_placement
    ),
    boundary_pressure_profile=boundary_pressure_profile,
    boundary_geometry_profile=boundary_geometry_profile,
    downstream_boundary_response=downstream_boundary_response,
    message=message,
  )
  return replace(
    candidate,
    downstream_boundary_trace=(
      build_reflected_domain_global_coupled_downstream_boundary_trace(candidate)
    ),
  )
####


def build_reflected_domain_global_solver_owned_transonic_interface_placement(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  sample_count: int = 10,
  post_shock_fraction: float = 0.25,
  minimum_cross_section_x_m: float | None = None,
  target_downstream_static_pressure_Pa: float | None = None,
  target_pressure_tolerance_fraction: float = 0.02,
) -> MocTransonicShockInterfaceFieldPlacementResult:
  """Select a full-span transonic interface from one verified global field.

  This is a solver-owned placement rule, not a caller geometry override.  It
  deliberately retains the complete field span so the coupled solver can
  independently verify that the selected interface covers the exact global
  field.  When ``minimum_cross_section_x_m`` is supplied, only retained field
  cross-sections at or downstream of that solver-owned anchor are eligible;
  no field extension is performed.  The resulting placement remains a
  research-only handoff.
  """

  if not isinstance(
    closure,
    MocReflectedDomainGlobalPhysicalClosureResult,
  ):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if (
    not closure.converged
    or not closure.physical_closure_verified
    or closure.global_euler is None
    or closure.global_euler.physical_field is None
    or closure.global_euler.physical_field.field is None
  ):
    raise ValueError(
      'solver-owned transonic interface placement requires a locally verified '
      'global closure with a retained exact physical field'
    )
  ####
  return build_moc_transonic_shock_interface_profile_from_field_placement(
    MocTransonicShockInterfaceFieldPlacementRequest(
      field=closure.global_euler.physical_field.field,
      sample_count=sample_count,
      post_shock_fraction=post_shock_fraction,
      minimum_cross_section_x_m=minimum_cross_section_x_m,
      boundary_margin_fraction=0.0,
      profile_id=(
        'global-closure-solver-owned-physical-field-placement-v1'
      ),
      source='global-closure-solver-owned-physical-field-handoff-v1',
      target_downstream_static_pressure_Pa=target_downstream_static_pressure_Pa,
      target_pressure_tolerance_fraction=target_pressure_tolerance_fraction,
    )
  )
####


def build_reflected_domain_global_solver_owned_physical_field_handoff(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  sample_count: int = 10,
  post_shock_fraction: float = 0.25,
) -> MocReflectedDomainGlobalPhysicalFieldHandoff:
  """Derive an exact audited downstream handoff from one global field.

  The placement rule is solver-owned and uses the complete retained field
  span.  The continuation profile is sampled directly from that field, and
  the shock-front condition binds the same field's shock, ambient, and
  centerline paths.  No caller-selected geometry or scalar-normal-shock
  fallback is introduced.
  """

  placement = build_reflected_domain_global_solver_owned_transonic_interface_placement(
    closure,
    sample_count=sample_count,
    post_shock_fraction=post_shock_fraction,
  )
  field = placement.request.field
  if not placement.converged or not placement.sample_points_m:
    raise ValueError(
      'solver-owned physical-field placement did not pass its independent '
      f'audit: {placement.message}'
    )
  ####
  continuation = build_moc_physical_field_continuation_profile(
    MocPhysicalFieldContinuationProfileRequest(
      field=field,
      sample_points_m=placement.sample_points_m,
      profile_id=(
        'global-closure-solver-owned-physical-field-continuation-v1'
      ),
    )
  )
  if not continuation.converged:
    raise ValueError(
      'solver-owned physical-field continuation did not pass its independent '
      f'audit: {continuation.message}'
    )
  ####
  shock_front_condition = build_moc_physical_field_shock_front_condition(
    MocPhysicalFieldShockFrontConditionRequest(
      continuation_profile=continuation,
      condition_id=(
        'global-closure-solver-owned-physical-field-shock-front-v1'
      ),
    )
  )
  if not shock_front_condition.converged:
    raise ValueError(
      'solver-owned physical-field shock-front condition did not pass its '
      f'independent audit: {shock_front_condition.message}'
    )
  ####
  provisional = MocReflectedDomainGlobalPhysicalFieldHandoff(
    placement=placement,
    continuation_profile=continuation,
    shock_front_condition=shock_front_condition,
  )
  from exhaust_plume.validation.moc_global_physical_field_handoff import (
    measure_moc_reflected_domain_global_physical_field_handoff,
  )

  audit = measure_moc_reflected_domain_global_physical_field_handoff(provisional)
  if not audit.converged:
    raise ValueError(
      'solver-owned global physical-field handoff failed its shared-field '
      f'audit: {audit.message}'
    )
  ####
  return replace(provisional, independent_measurement=audit)
####


def solve_reflected_domain_global_coupled_downstream(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  reference_total_temperature_K: float,
  gas_constant_J_kgK: float = 287.05,
  ambient_pressure_Pa: float | None = None,
  downstream_length_m: float = 0.2,
  initial_outlet_height_m: float = 0.05,
  control_section_x_offset_m: float = 0.02,
  control_section_height_m: float = 0.05,
  control_section_sample_count: int = 4,
  axial_station_count: int = 7,
  axial_cell_count: int = 12,
  transverse_cell_count: int = 6,
  shape_relaxation: float = 0.35,
  pressure_shape_relaxation: float = 0.20,
  free_boundary_update_mode: MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode = (
    MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode.PRESSURE_SLOPE_RESEARCH
  ),
  centerline_flux_mode: MocReflectedDomainCoupledEulerCenterlineFluxMode = (
    MocReflectedDomainCoupledEulerCenterlineFluxMode.MATERIAL_WALL
  ),
  free_boundary_flux_mode: MocReflectedDomainCoupledEulerFreeBoundaryFluxMode = (
    MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
    .SPECIFIED_PRESSURE_MATERIAL_STREAMLINE
  ),
  cfl_number: float = 0.85,
  max_pseudo_iterations: int = 1200,
  max_shape_iterations: int = 18,
  euler_residual_tolerance: float = 5.0e-4,
  inlet_boundary_mode: MocReflectedDomainCoupledEulerInletBoundaryMode | None = None,
  outlet_static_pressure_Pa: float | None = None,
  outlet_boundary_mode: MocReflectedDomainCoupledEulerOutletBoundaryMode = (
    MocReflectedDomainCoupledEulerOutletBoundaryMode.PRESSURE_GHOST_RUSANOV
  ),
  physical_field_continuation_profile: (
    MocPhysicalFieldContinuationProfileResult | None
  ) = None,
  physical_field_shock_front_condition: (
    MocPhysicalFieldShockFrontConditionResult | None
  ) = None,
  continuation_initial_state_seed: (
    MocCoupledEulerContinuationInitialStateSeed | None
  ) = None,
  source_expansion_fan_inlet_result: (
    MocGlobalTransonicExpansionEulerInletResult | None
  ) = None,
  transonic_shock_interface_field_placement: (
    MocTransonicShockInterfaceFieldPlacementResult | None
  ) = None,
  boundary_pressure_profile: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile | None
  ) = None,
  boundary_geometry_profile: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile | None
  ) = None,
  free_boundary_conservative_state_profile: (
    tuple[tuple[float, float, float, float], ...] | None
  ) = None,
  free_boundary_conservative_state_profile_x_stations_m: (
    tuple[float, ...] | None
  ) = None,
  free_boundary_conservative_state_profile_source: str | None = None,
) -> MocReflectedDomainGlobalCoupledDownstreamResult:
  """Run one explicitly bound downstream coupled-Euler research candidate.

  When no inlet mode is supplied, select the characteristic-count-compatible
  operator from the complete control-section Mach trace: subsonic inflow uses
  the characteristic boundary, and supersonic inflow uses the full state.
  Mixed or sonic traces fail closed because this one-dimensional mode selector
  cannot represent their boundary-characteristic count. An exact audited
  source-expansion-fan profile can instead provide the inlet state directly;
  that route remains a one-way research handoff and does not close the global
  source/shock/contact feedback.
  """

  if not isinstance(
    closure,
    MocReflectedDomainGlobalPhysicalClosureResult,
  ):
    return _failure(
      MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult',
    )
  ####
  if not closure.converged or not closure.physical_closure_verified:
    return _failure(
      MocReflectedDomainGlobalCoupledDownstreamStatus.UPSTREAM_CLOSURE_FAILURE,
      'global coupled downstream solving requires a locally verified global '
      'physical closure',
      closure=closure,
    )
  ####
  resolved_inlet_boundary_mode = inlet_boundary_mode
  resolved_initial_outlet_height_m = initial_outlet_height_m
  resolved_control_section_height_m = control_section_height_m
  resolved_control_section_sample_count = control_section_sample_count
  resolved_ambient_pressure_Pa = ambient_pressure_Pa
  resolved_outlet_static_pressure_Pa = outlet_static_pressure_Pa
  if source_expansion_fan_inlet_result is not None:
    from exhaust_plume.validation.moc_global_transonic_expansion_euler_inlet import (
      MocGlobalTransonicExpansionEulerInletResult,
    )

    if not isinstance(
      source_expansion_fan_inlet_result,
      MocGlobalTransonicExpansionEulerInletResult,
    ):
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'source_expansion_fan_inlet_result must be an audited '
        'MocGlobalTransonicExpansionEulerInletResult',
        closure=closure,
      )
    ####
    fan_profile = source_expansion_fan_inlet_result.profile
    if not source_expansion_fan_inlet_result.converged or fan_profile is None:
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'source_expansion_fan_inlet_result must pass its independent audit',
        closure=closure,
      )
    ####
    fan_request = source_expansion_fan_inlet_result.request
    fan_closure_request = (
      None
      if fan_request is None or fan_request.closure_result is None
      else fan_request.closure_result.request
    )
    if (
      fan_closure_request is None
      or fan_closure_request.closure is not closure
      or source_expansion_fan_inlet_result.source_closure_fingerprint
      != moc_reflected_domain_global_physical_closure_fingerprint(closure)
    ):
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'source_expansion_fan_inlet_result must retain the exact supplied '
        'global closure identity and fingerprint',
        closure=closure,
      )
    ####
    if (
      abs(
        float(fan_request.reference_total_temperature_K)
        - float(reference_total_temperature_K)
      )
      > 1.0e-10 * max(abs(float(reference_total_temperature_K)), 1.0)
      or abs(float(fan_request.gas_constant_J_kgK) - float(gas_constant_J_kgK))
      > 1.0e-10 * max(abs(float(gas_constant_J_kgK)), 1.0)
    ):
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'source-expansion-fan thermodynamics must exactly match the global '
        'downstream request',
        closure=closure,
      )
    ####
    fan_ambient_pressure_Pa = float(fan_closure_request.ambient_pressure_Pa)
    if not isfinite(fan_ambient_pressure_Pa) or fan_ambient_pressure_Pa <= 0.0:
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'source-expansion-fan closure must retain a finite positive ambient '
        'pressure target',
        closure=closure,
      )
    ####
    for name, supplied_pressure in (
      ('ambient_pressure_Pa', ambient_pressure_Pa),
      ('outlet_static_pressure_Pa', outlet_static_pressure_Pa),
    ):
      if supplied_pressure is None:
        continue
      ####
      try:
        resolved_pressure = float(supplied_pressure)
      except (TypeError, ValueError):
        return _failure(
          MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
          f'{name} must match the source-expansion-fan ambient target',
          closure=closure,
        )
      ####
      pressure_tolerance = 1.0e-10 * max(
        abs(fan_ambient_pressure_Pa), abs(resolved_pressure), 1.0
      )
      if (
        not isfinite(resolved_pressure)
        or resolved_pressure <= 0.0
        or abs(resolved_pressure - fan_ambient_pressure_Pa)
        > pressure_tolerance
      ):
        return _failure(
          MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
          f'{name} must equal the exact source-expansion-fan ambient target',
          closure=closure,
        )
      ####
    ####
    resolved_ambient_pressure_Pa = fan_ambient_pressure_Pa
    resolved_outlet_static_pressure_Pa = fan_ambient_pressure_Pa
    source_fan_mode = (
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_SOURCE_EXPANSION_FAN_PROFILE
    )
    if inlet_boundary_mode not in (None, source_fan_mode):
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'an audited source-expansion-fan inlet cannot be combined with a '
        'different inlet boundary mode',
        closure=closure,
      )
    ####
    if len(fan_profile.samples) != transverse_cell_count:
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'transverse_cell_count must exactly match the audited fan inlet face '
        'count; interpolation is not permitted',
        closure=closure,
      )
    ####
    if any(
      value is not None
      for value in (
        boundary_pressure_profile,
        boundary_geometry_profile,
        physical_field_continuation_profile,
        physical_field_shock_front_condition,
        transonic_shock_interface_field_placement,
        free_boundary_conservative_state_profile,
        free_boundary_conservative_state_profile_x_stations_m,
        free_boundary_conservative_state_profile_source,
      )
    ):
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'the source-expansion-fan inlet currently accepts its exact fan '
        'profile with solver-owned boundaries; competing boundary handoffs '
        'must be resolved by a coupled operator',
        closure=closure,
      )
    ####
    fan_height = float(fan_profile.upper_ordinate_m) - float(
      fan_profile.lower_ordinate_m
    )
    if not isfinite(fan_height) or fan_height <= 0.0:
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'audited source-expansion-fan inlet has invalid cross-section height',
        closure=closure,
      )
    ####
    resolved_inlet_boundary_mode = source_fan_mode
    resolved_initial_outlet_height_m = fan_height
    resolved_control_section_height_m = fan_height
    resolved_control_section_sample_count = len(fan_profile.samples)
  ####
  if boundary_pressure_profile is not None:
    if not isinstance(
      boundary_pressure_profile,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile,
    ):
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'boundary_pressure_profile must be a '
        'MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile',
        closure=closure,
      )
    ####
    if (
      not boundary_pressure_profile.profile_verified
      or boundary_pressure_profile.source_closure_fingerprint
      != moc_reflected_domain_global_physical_closure_fingerprint(closure)
    ):
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'boundary_pressure_profile must retain the exact verified closure '
        'fingerprint and covered global domain',
        closure=closure,
      )
    ####
  ####
  if boundary_geometry_profile is not None:
    if not isinstance(
      boundary_geometry_profile,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile,
    ):
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'boundary_geometry_profile must be a '
        'MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile',
        closure=closure,
      )
    ####
    if (
      not boundary_geometry_profile.profile_verified
      or boundary_geometry_profile.source_closure_fingerprint
      != moc_reflected_domain_global_physical_closure_fingerprint(closure)
    ):
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'boundary_geometry_profile must retain the exact verified closure '
        'fingerprint and covered global domain',
        closure=closure,
      )
    ####
  ####
  try:
    mixed_regime_request = build_reflected_domain_mixed_regime_boundary_request(
      closure,
      ambient_pressure_Pa=resolved_ambient_pressure_Pa,
      downstream_length_m=downstream_length_m,
      initial_outlet_height_m=resolved_initial_outlet_height_m,
      control_section_x_offset_m=control_section_x_offset_m,
      control_section_height_m=resolved_control_section_height_m,
      control_section_sample_count=resolved_control_section_sample_count,
      axial_station_count=axial_station_count,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalCoupledDownstreamStatus
      .MIXED_REGIME_REQUEST_FAILURE,
      f'global coupled downstream mixed-regime request failed: {error}',
      closure=closure,
    )
  ####
  if resolved_inlet_boundary_mode is None:
    inlet_mach = tuple(
      float(sample.mach)
      for sample in mixed_regime_request.control_section.samples
    )
    try:
      resolved_inlet_boundary_mode = _select_default_inlet_boundary_mode(
        inlet_mach
      )
    except (TypeError, ValueError) as error:
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.MIXED_REGIME_REQUEST_FAILURE,
        str(error),
        closure=closure,
        mixed_regime_request=mixed_regime_request,
      )
    ####
  elif isinstance(
    resolved_inlet_boundary_mode,
    MocReflectedDomainCoupledEulerInletBoundaryMode,
  ):
    pass
  else:
    return _failure(
      MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
      'inlet_boundary_mode must be a coupled-Euler inlet mode or None',
      closure=closure,
      mixed_regime_request=mixed_regime_request,
    )
  ####
  if boundary_geometry_profile is not None:
    control_lower = float(
      mixed_regime_request.control_section.points_m[0][1]
    )
    lower_tolerance = max(
      1.0e-10,
      1.0e-8 * max(abs(control_lower), abs(boundary_geometry_profile.lower_ordinate_m), 1.0),
    )
    if abs(boundary_geometry_profile.lower_ordinate_m - control_lower) > lower_tolerance:
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'boundary_geometry_profile lower ordinate does not match the '
        'solver-owned global terminal frame; no frame translation was inferred',
        closure=closure,
        mixed_regime_request=mixed_regime_request,
        boundary_geometry_profile=boundary_geometry_profile,
      )
    ####
    anchored_height = float(
      boundary_geometry_profile.boundary_y_m[0]
      - boundary_geometry_profile.lower_ordinate_m
    )
    if not isfinite(anchored_height) or anchored_height <= 0.0:
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus.INVALID_INPUT,
        'boundary_geometry_profile first ordinate must define a finite '
        'positive inlet height',
        closure=closure,
        mixed_regime_request=mixed_regime_request,
        boundary_geometry_profile=boundary_geometry_profile,
      )
    ####
    try:
      mixed_regime_request = build_reflected_domain_mixed_regime_boundary_request(
        closure,
        ambient_pressure_Pa=resolved_ambient_pressure_Pa,
        downstream_length_m=downstream_length_m,
        initial_outlet_height_m=anchored_height,
        control_section_x_offset_m=control_section_x_offset_m,
        control_section_height_m=anchored_height,
        control_section_sample_count=control_section_sample_count,
        axial_station_count=axial_station_count,
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus
        .MIXED_REGIME_REQUEST_FAILURE,
        f'global coupled downstream geometry-anchored request failed: {error}',
        closure=closure,
        boundary_geometry_profile=boundary_geometry_profile,
      )
    ####
  ####
  # Retain the independently measured mixed-regime reference beside the
  # coupled-Euler candidate.  This is intentionally not used as a boundary
  # condition for the coupled solve: the mapped reference is a lower-fidelity
  # research lane and must not silently become canonical closure.
  mixed_regime_boundary_reference = (
    solve_reflected_domain_mixed_regime_boundary(mixed_regime_request)
  )
  physical_field_handoff: MocReflectedDomainGlobalPhysicalFieldHandoff | None = None
  resolved_transonic_shock_interface_field_placement = (
    transonic_shock_interface_field_placement
  )
  resolved_continuation_profile = physical_field_continuation_profile
  resolved_shock_front_condition = physical_field_shock_front_condition
  if (
    resolved_inlet_boundary_mode
    is MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_INTERIOR_SHOCK_INTERFACE_PROFILE
  ):
    placement_for_failure = (
      resolved_transonic_shock_interface_field_placement
      if isinstance(
        resolved_transonic_shock_interface_field_placement,
        MocTransonicShockInterfaceFieldPlacementResult,
      )
      else None
    )
    try:
      if (
        closure.global_euler is None
        or closure.global_euler.physical_field is None
        or closure.global_euler.physical_field.field is None
      ):
        raise ValueError(
          'solver-owned transonic interface placement requires the exact '
          'retained global physical field'
        )
      ####
      exact_field = closure.global_euler.physical_field.field
      if resolved_transonic_shock_interface_field_placement is None:
        # Ambient pressure belongs to the downstream free boundary. It is
        # not the local post-shock pressure target for this interior profile.
        resolved_transonic_shock_interface_field_placement = (
          build_reflected_domain_global_solver_owned_transonic_interface_placement(
            closure,
            sample_count=transverse_cell_count,
          )
        )
        placement_for_failure = resolved_transonic_shock_interface_field_placement
      else:
        if not isinstance(
          resolved_transonic_shock_interface_field_placement,
          MocTransonicShockInterfaceFieldPlacementResult,
        ):
          raise TypeError(
            'transonic_shock_interface_field_placement must be a '
            'MocTransonicShockInterfaceFieldPlacementResult or None'
          )
        ####
        if (
          resolved_transonic_shock_interface_field_placement.request.field
          is not exact_field
          or resolved_transonic_shock_interface_field_placement.field
          is not exact_field
        ):
          raise ValueError(
            'transonic shock-interface placement must retain the exact '
            'global closure physical field; no cross-field handoff is allowed'
          )
        ####
        from exhaust_plume.validation.moc_transonic_interface import (
          measure_moc_transonic_shock_interface_field_placement,
        )

        placement_audit = (
          measure_moc_transonic_shock_interface_field_placement(
            resolved_transonic_shock_interface_field_placement
          )
        )
        if (
          not resolved_transonic_shock_interface_field_placement.converged
          or not placement_audit.converged
          or not placement_audit.full_field_cross_section_verified
        ):
          raise ValueError(
            'supplied transonic shock-interface placement did not pass the '
            'independent full-field cross-section audit'
          )
        ####
      ####
      if (
        not resolved_transonic_shock_interface_field_placement.converged
        or not resolved_transonic_shock_interface_field_placement.sample_points_m
      ):
        raise ValueError(
          'solver-owned transonic interface placement did not pass its '
          f'independent audit: '
          f'{resolved_transonic_shock_interface_field_placement.message}'
        )
      ####
      placement_for_failure = resolved_transonic_shock_interface_field_placement
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus
        .PHYSICAL_FIELD_HANDOFF_FAILURE,
        f'global solver-owned transonic interface placement failed: {error}',
        closure=closure,
        mixed_regime_request=mixed_regime_request,
        mixed_regime_boundary_reference=mixed_regime_boundary_reference,
        transonic_shock_interface_field_placement=placement_for_failure,
      )
    ####
  ####
  if (
    resolved_inlet_boundary_mode in (
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_CONTINUATION_PROFILE,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_PRESSURE_FREE_BOUNDARY,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY,
    )
    and resolved_continuation_profile is None
    and resolved_shock_front_condition is None
  ):
    try:
      physical_field_handoff = (
        build_reflected_domain_global_solver_owned_physical_field_handoff(
          closure
        )
      )
      resolved_continuation_profile = (
        physical_field_handoff.continuation_profile
      )
      resolved_shock_front_condition = (
        physical_field_handoff.shock_front_condition
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _failure(
        MocReflectedDomainGlobalCoupledDownstreamStatus
        .PHYSICAL_FIELD_HANDOFF_FAILURE,
        f'global solver-owned physical-field handoff failed: {error}',
        closure=closure,
        mixed_regime_request=mixed_regime_request,
        mixed_regime_boundary_reference=mixed_regime_boundary_reference,
      )
    ####
  ####
  try:
    coupled_request = build_reflected_domain_coupled_euler_free_boundary_request(
      mixed_regime_request,
      reference_total_temperature_K=reference_total_temperature_K,
      gas_constant_J_kgK=gas_constant_J_kgK,
      axial_cell_count=axial_cell_count,
      transverse_cell_count=transverse_cell_count,
      shape_relaxation=shape_relaxation,
      pressure_shape_relaxation=pressure_shape_relaxation,
      free_boundary_update_mode=free_boundary_update_mode,
      free_boundary_flux_mode=free_boundary_flux_mode,
      centerline_flux_mode=centerline_flux_mode,
      cfl_number=cfl_number,
      max_pseudo_iterations=max_pseudo_iterations,
      max_shape_iterations=max_shape_iterations,
      euler_residual_tolerance=euler_residual_tolerance,
      inlet_boundary_mode=resolved_inlet_boundary_mode,
      outlet_static_pressure_Pa=resolved_outlet_static_pressure_Pa,
      outlet_boundary_mode=outlet_boundary_mode,
      physical_field_continuation_profile=resolved_continuation_profile,
      physical_field_shock_front_condition=resolved_shock_front_condition,
      continuation_initial_state_seed=continuation_initial_state_seed,
      source_expansion_fan_inlet_result=source_expansion_fan_inlet_result,
      transonic_shock_interface_field_placement=(
        resolved_transonic_shock_interface_field_placement
      ),
      free_boundary_pressure_profile_Pa=(
        None
        if boundary_pressure_profile is None
        else boundary_pressure_profile.pressure_Pa
      ),
      free_boundary_pressure_profile_x_stations_m=(
        None
        if boundary_pressure_profile is None
        else boundary_pressure_profile.x_stations_m
      ),
      free_boundary_pressure_profile_source=(
        None
        if boundary_pressure_profile is None
        else boundary_pressure_profile.source
      ),
      free_boundary_geometry_profile_y_m=(
        None
        if boundary_geometry_profile is None
        else boundary_geometry_profile.boundary_y_m
      ),
      free_boundary_geometry_profile_x_stations_m=(
        None
        if boundary_geometry_profile is None
        else boundary_geometry_profile.x_stations_m
      ),
      free_boundary_geometry_profile_source=(
        None
        if boundary_geometry_profile is None
        else boundary_geometry_profile.source
      ),
      free_boundary_geometry_profile_lower_ordinate_m=(
        None
        if boundary_geometry_profile is None
        else boundary_geometry_profile.lower_ordinate_m
      ),
      free_boundary_conservative_state_profile=(
        free_boundary_conservative_state_profile
      ),
      free_boundary_conservative_state_profile_x_stations_m=(
        free_boundary_conservative_state_profile_x_stations_m
      ),
      free_boundary_conservative_state_profile_source=(
        free_boundary_conservative_state_profile_source
      ),
    )
    coupled_field = solve_reflected_domain_coupled_euler_free_boundary(
      coupled_request
    )
    # The local solver may materialize solver-owned downstream profiles from
    # the retained exact physical-field handoff.  Retain that post-resolution
    # request as the global candidate's contract; otherwise the global result
    # would report the pre-resolution request and fail its own lineage audit.
    if coupled_field.request is not None:
      coupled_request = coupled_field.request
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalCoupledDownstreamStatus.COUPLED_SOLVER_FAILURE,
      f'global coupled downstream solver raised: {error}',
      closure=closure,
      mixed_regime_request=mixed_regime_request,
      mixed_regime_boundary_reference=mixed_regime_boundary_reference,
      boundary_pressure_profile=boundary_pressure_profile,
      boundary_geometry_profile=boundary_geometry_profile,
      physical_field_handoff=physical_field_handoff,
      transonic_shock_interface_field_placement=(
        resolved_transonic_shock_interface_field_placement
      ),
    )
  ####
  try:
    from exhaust_plume.validation.moc_coupled_euler_free_boundary import (
      measure_reflected_domain_coupled_euler_free_boundary,
    )

    coupled_field_audit = measure_reflected_domain_coupled_euler_free_boundary(
      coupled_field
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalCoupledDownstreamStatus
      .INDEPENDENT_AUDIT_FAILURE,
      f'global coupled downstream independent audit raised: {error}',
      closure=closure,
      mixed_regime_request=mixed_regime_request,
      mixed_regime_boundary_reference=mixed_regime_boundary_reference,
      coupled_request=coupled_request,
      coupled_field=coupled_field,
      physical_field_handoff=physical_field_handoff,
      transonic_shock_interface_field_placement=(
        resolved_transonic_shock_interface_field_placement
      ),
      boundary_pressure_profile=boundary_pressure_profile,
      boundary_geometry_profile=boundary_geometry_profile,
    )
  ####
  downstream_boundary_response: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryResponse | None
  ) = None
  try:
    downstream_boundary_response = (
      measure_reflected_domain_global_coupled_downstream_boundary_response(
        closure,
        coupled_field,
      )
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError):
    # The response is an independent research diagnostic.  Preserve the
    # coupled-field status and leave the response unavailable if its operator
    # cannot reconstruct aligned channels; never promote by omission.
    downstream_boundary_response = None
  ####
  if coupled_field.status is (
    MocReflectedDomainCoupledEulerFreeBoundaryStatus
    .CONVERGED_LOCAL_PHYSICAL_CLOSURE
  ) and coupled_field_audit.converged:
    status = (
      MocReflectedDomainGlobalCoupledDownstreamStatus
      .CONVERGED_LOCAL_COUPLED_FIELD
    )
    message = (
      'global closure and downstream coupled-Euler field passed their local '
      'audits; exact solver-owned field handoff was consumed when requested; '
      'global feedback, canonical boundary closure, refinement, external '
      'validation, and downstream overlap residual gates remain open'
    )
  else:
    status = (
      MocReflectedDomainGlobalCoupledDownstreamStatus.COUPLED_SOLVER_FAILURE
    )
    message = (
      'downstream coupled-Euler candidate retained its typed solver/audit '
      f'failure ({coupled_field.status.value}); no global feedback or '
      'lower-fidelity fallback was attempted'
    )
  ####
  candidate = MocReflectedDomainGlobalCoupledDownstreamResult(
    status=status,
    closure=closure,
    mixed_regime_request=mixed_regime_request,
    coupled_request=coupled_request,
    coupled_field=coupled_field,
    coupled_field_audit=coupled_field_audit,
    mixed_regime_boundary_reference=mixed_regime_boundary_reference,
    physical_field_handoff=physical_field_handoff,
    transonic_shock_interface_field_placement=(
      resolved_transonic_shock_interface_field_placement
    ),
    boundary_pressure_profile=boundary_pressure_profile,
    boundary_geometry_profile=boundary_geometry_profile,
    downstream_boundary_response=downstream_boundary_response,
    message=message,
  )
  return replace(
    candidate,
    downstream_boundary_trace=(
      build_reflected_domain_global_coupled_downstream_boundary_trace(candidate)
    ),
  )
####


_GLOBAL_COUPLED_DOWNSTREAM_FEEDBACK_CONSUMER_SOLVER_OPTIONS = frozenset({
  'ambient_pressure_Pa',
  'downstream_length_m',
  'initial_outlet_height_m',
  'control_section_x_offset_m',
  'control_section_height_m',
  'control_section_sample_count',
  'axial_station_count',
  'axial_cell_count',
  'transverse_cell_count',
  'shape_relaxation',
  'pressure_shape_relaxation',
  'free_boundary_update_mode',
  'free_boundary_flux_mode',
  'centerline_flux_mode',
  'cfl_number',
  'max_pseudo_iterations',
  'max_shape_iterations',
  'euler_residual_tolerance',
  'inlet_boundary_mode',
  'outlet_static_pressure_Pa',
  'physical_field_continuation_profile',
  'physical_field_shock_front_condition',
  'transonic_shock_interface_field_placement',
  'free_boundary_conservative_state_profile',
  'free_boundary_conservative_state_profile_x_stations_m',
  'free_boundary_conservative_state_profile_source',
})


def consume_reflected_domain_global_coupled_downstream_upstream_feedback_proposal(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  proposal: MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal,
  *,
  lower_ordinate_m: float,
  reference_total_temperature_K: float,
  solver_options: Mapping[str, Any] | None = None,
) -> MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult:
  """Consume one proposal in the downstream coupled research solver.

  The proposal's node pressures are averaged onto the exact retained cell
  centers and its proposed boundary ordinates are retained at the exact
  proposal stations.  The caller must provide the lower ordinate because the
  feedback packet does not infer a coordinate origin.  ``solver_options`` is
  an allow-listed subset of the downstream solver controls; the two feedback
  profiles and the closure are reserved and cannot be overridden.

  This function closes the downstream consumer seam only.  It does not feed
  the coupled response back into an upstream global solve, does not mutate the
  immutable proposal, and never authorizes canonical closure or production
  promotion.
  """

  closure_value = (
    closure
    if isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult)
    else None
  )
  proposal_value = (
    proposal
    if isinstance(
      proposal,
      MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal,
    )
    else None
  )
  invalid_status = (
    MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
    .INVALID_INPUT
  )
  if closure_value is None:
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=invalid_status,
      closure=None,
      proposal=proposal_value,
      message=(
        'closure must be a '
        'MocReflectedDomainGlobalPhysicalClosureResult'
      ),
    )
  ####
  if proposal_value is None:
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=invalid_status,
      closure=closure_value,
      proposal=None,
      message=(
        'proposal must be a '
        'MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal'
      ),
    )
  ####
  if not closure_value.converged or not closure_value.physical_closure_verified:
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=invalid_status,
      closure=closure_value,
      proposal=proposal_value,
      message=(
        'downstream feedback consumption requires a locally verified global '
        'physical closure'
      ),
    )
  ####
  if not proposal_value.ready_for_global_resolve:
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=(
        MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
        .PROPOSAL_NOT_READY
      ),
      closure=closure_value,
      proposal=proposal_value,
      message=(
        'upstream feedback proposal is not ready for a downstream research '
        'consumption pass'
      ),
    )
  ####
  fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(
    closure_value
  )
  if proposal_value.source_closure_fingerprint != fingerprint:
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=invalid_status,
      closure=closure_value,
      proposal=proposal_value,
      message=(
        'upstream feedback proposal retains a different closure fingerprint; '
        'no cross-closure consumption was attempted'
      ),
    )
  ####
  try:
    lower_ordinate = float(lower_ordinate_m)
    reference_total_temperature = float(reference_total_temperature_K)
  except (TypeError, ValueError) as error:
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=invalid_status,
      closure=closure_value,
      proposal=proposal_value,
      message=f'feedback consumer controls must be numeric: {error}',
    )
  ####
  if (
    not isfinite(lower_ordinate)
    or not isfinite(reference_total_temperature)
    or reference_total_temperature <= 0.0
  ):
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=invalid_status,
      closure=closure_value,
      proposal=proposal_value,
      message=(
        'lower_ordinate_m must be finite and reference_total_temperature_K '
        'must be finite and positive'
      ),
    )
  ####
  options: dict[str, Any] = {}
  if solver_options is not None:
    if not isinstance(solver_options, Mapping):
      return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
        status=invalid_status,
        closure=closure_value,
        proposal=proposal_value,
        message='solver_options must be a mapping when supplied',
      )
    ####
    options = dict(solver_options)
    unsupported = tuple(
      sorted(
        str(key)
        for key in options
        if key not in _GLOBAL_COUPLED_DOWNSTREAM_FEEDBACK_CONSUMER_SOLVER_OPTIONS
      )
    )
    if unsupported:
      return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
        status=invalid_status,
        closure=closure_value,
        proposal=proposal_value,
        message=(
          'solver_options contains unsupported or reserved keys: '
          f'{unsupported!r}'
        ),
      )
    ####
  ####
  x_stations = tuple(proposal_value.matched_x_stations_m)
  proposed_points = tuple(proposal_value.proposed_boundary_points_m)
  proposed_pressures = tuple(proposal_value.proposed_static_pressure_Pa)
  if any(
    reference[0] != x_value or proposed[0] != x_value
    for x_value, reference, proposed in zip(
      x_stations,
      proposal_value.reference_boundary_points_m,
      proposed_points,
      strict=True,
    )
  ):
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=(
        MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
        .PROFILE_FAILURE
      ),
      closure=closure_value,
      proposal=proposal_value,
      message=(
        'upstream feedback boundary points do not retain the exact proposal '
        'station frame; no regridding or translation was attempted'
      ),
    )
  ####
  proposed_boundary_y = tuple(point[1] for point in proposed_points)
  if any(value <= lower_ordinate for value in proposed_boundary_y):
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=(
        MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
        .PROFILE_FAILURE
      ),
      closure=closure_value,
      proposal=proposal_value,
      message=(
        'proposed feedback boundary must remain above the caller-provided '
        'lower ordinate'
      ),
    )
  ####
  expected_axial_cell_count = len(x_stations) - 1
  requested_axial_cell_count = options.get(
    'axial_cell_count',
    expected_axial_cell_count,
  )
  try:
    requested_axial_cell_count_value = float(requested_axial_cell_count)
  except (TypeError, ValueError) as error:
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=invalid_status,
      closure=closure_value,
      proposal=proposal_value,
      message=f'axial_cell_count must be numeric: {error}',
    )
  ####
  if (
    not isfinite(requested_axial_cell_count_value)
    or requested_axial_cell_count_value != expected_axial_cell_count
  ):
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=(
        MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
        .PROFILE_FAILURE
      ),
      closure=closure_value,
      proposal=proposal_value,
      message=(
        'axial_cell_count must equal the number of retained feedback '
        f'cell-center intervals ({expected_axial_cell_count})'
      ),
    )
  ####
  options['axial_cell_count'] = expected_axial_cell_count
  try:
    pressure_profile = (
      MocReflectedDomainGlobalCoupledDownstreamBoundaryPressureProfile(
        source_closure_fingerprint=fingerprint,
        x_stations_m=tuple(
          0.5 * (first + second)
          for first, second in zip(x_stations, x_stations[1:])
        ),
        pressure_Pa=tuple(
          0.5 * (first + second)
          for first, second in zip(
            proposed_pressures,
            proposed_pressures[1:],
          )
        ),
        source=(
          'research-global-coupled-downstream-upstream-feedback-proposal-'
          'pressure-v1'
        ),
        source_response_status=proposal_value.source_response_status,
        pressure_correction_fraction=proposal_value.correction_fraction,
        coverage_verified=proposal_value.overlap_coverage_verified,
      )
    )
    geometry_profile = (
      MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile(
        source_closure_fingerprint=fingerprint,
        x_stations_m=x_stations,
        boundary_y_m=proposed_boundary_y,
        lower_ordinate_m=lower_ordinate,
        source=(
          'research-global-coupled-downstream-upstream-feedback-proposal-'
          'geometry-v1'
        ),
        coverage_verified=proposal_value.overlap_coverage_verified,
        source_response_status=proposal_value.source_response_status,
        geometry_correction_fraction=0.0,
      )
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=(
        MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
        .PROFILE_FAILURE
      ),
      closure=closure_value,
      proposal=proposal_value,
      message=f'feedback profile construction failed: {error}',
    )
  ####
  try:
    downstream_result = solve_reflected_domain_global_coupled_downstream(
      closure_value,
      reference_total_temperature_K=reference_total_temperature,
      boundary_pressure_profile=pressure_profile,
      boundary_geometry_profile=geometry_profile,
      **options,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
      status=(
        MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
        .SOLVER_FAILURE
      ),
      closure=closure_value,
      proposal=proposal_value,
      boundary_pressure_profile=pressure_profile,
      boundary_geometry_profile=geometry_profile,
      message=f'downstream coupled research solver raised: {error}',
    )
  ####
  field = downstream_result.coupled_field
  pressure_profile_consumed = bool(
    downstream_result.boundary_pressure_profile is pressure_profile
    and field is not None
    and field.free_boundary_pressure_profile_consumed
  )
  geometry_profile_consumed = bool(
    downstream_result.boundary_geometry_profile is geometry_profile
    and field is not None
    and field.free_boundary_geometry_profile_consumed
  )
  source_lineage_verified = bool(
    downstream_result.closure_lineage_verified
    and downstream_result.boundary_pressure_profile is pressure_profile
    and downstream_result.boundary_geometry_profile is geometry_profile
  )
  audit = downstream_result.coupled_field_audit
  independent_audit_verified = bool(
    audit is not None
    and getattr(audit, 'converged', False)
    and getattr(audit, 'local_consistency_verified', False)
  )
  consumed = bool(
    downstream_result.status
    is MocReflectedDomainGlobalCoupledDownstreamStatus
    .CONVERGED_LOCAL_COUPLED_FIELD
    and downstream_result.converged
    and pressure_profile_consumed
    and geometry_profile_consumed
    and source_lineage_verified
    and independent_audit_verified
  )
  status = (
    MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
    .CONSUMED_BY_COUPLED_DOWNSTREAM
    if consumed
    else (
      MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerStatus
      .SOLVER_FAILURE
    )
  )
  message = (
    'upstream feedback proposal was consumed as exact pressure and geometry '
    'profiles by the downstream coupled research solver; upstream global '
    're-solve, canonical boundary closure, refinement, external validation, '
    'and production promotion remain open'
    if consumed
    else (
      'downstream coupled research solver retained its typed result but did '
      'not pass the complete local consumer receipt: '
      f'{downstream_result.message}'
    )
  )
  return MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackConsumerResult(
    status=status,
    closure=closure_value,
    proposal=proposal_value,
    boundary_pressure_profile=pressure_profile,
    boundary_geometry_profile=geometry_profile,
    downstream_result=downstream_result,
    pressure_profile_consumed=pressure_profile_consumed,
    geometry_profile_consumed=geometry_profile_consumed,
    source_lineage_verified=source_lineage_verified,
    independent_audit_verified=independent_audit_verified,
    message=message,
  )
####
