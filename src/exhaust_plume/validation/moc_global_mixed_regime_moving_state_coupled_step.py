"""Research-only moving/global composition for the reflected MOC lane.

This module composes the currently verified research seams into one explicit
end-to-end step:

``full-state downstream solve -> strict moving conservative/entropy response
-> fresh global shock-geometry reconciliation -> fresh downstream trace``.

Every front movement is owned by the conservative residual solver and every
updated global field is independently rebuilt from the retained source band.
The upstream interface-strip state/entropy equation exists as a separate
local research seam, but this moving/global update does not consume its
solution. The canonical free-boundary fixed point also remains open, so this
operator stays promotion-blocked even when its local research gates pass.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Any

from exhaust_plume.models.moc.global_coupled_downstream import (
  MocReflectedDomainGlobalCoupledDownstreamResult,
  solve_reflected_domain_global_coupled_downstream,
)
from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocReflectedDomainCoupledEulerFreeBoundaryFluxMode,
)
from exhaust_plume.models.moc.global_mixed_regime_state_consumer import (
  MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
  apply_reflected_domain_global_mixed_regime_conservative_boundary_state_profile_offset,
  consume_reflected_domain_global_mixed_regime_state,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_state_equation import (
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  consume_reflected_domain_global_shock_geometry_response,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.models.moc.global_two_sided_moving_interface import (
  MocReflectedDomainGlobalTwoSidedMovingInterfaceRequest,
  MocReflectedDomainGlobalTwoSidedMovingInterfaceResult,
  solve_reflected_domain_global_two_sided_moving_interface,
)
from exhaust_plume.models.moc.euler_shock_boundary import (
  MocEulerShockBoundaryCurveResult,
)
from exhaust_plume.models.moc.euler_two_sided_moving_interface import (
  MocEulerTwoSidedInterfaceResponse,
)
from exhaust_plume.validation.moc_global_mixed_regime_state_coupled_step import (
  MocReflectedDomainGlobalMixedRegimeStateCoupledStepResult,
  run_reflected_domain_global_mixed_regime_state_coupled_step,
)
from exhaust_plume.validation.moc_global_mixed_regime_post_geometry_refresh import (
  MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidate,
  MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult,
  audit_reflected_domain_global_mixed_regime_post_geometry_refresh_candidate,
  build_reflected_domain_global_mixed_regime_post_geometry_refresh,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MOVING_STATE_COUPLED_STEP_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus',
  'MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepResult',
  'run_reflected_domain_global_mixed_regime_moving_state_coupled_step',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MOVING_STATE_COUPLED_STEP_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-moving-state-coupled-step-v1'
)


class MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus(
  str,
  Enum,
):
  """Typed outcomes of one moving/global research composition."""

  CONVERGED_RESEARCH_MOVING_GLOBAL_STATE_STEP = (
    'converged-research-global-mixed-regime-moving-state-coupled-step'
  )
  COMPLETED_RESEARCH_MOVING_GLOBAL_STATE_STEP_WITH_OPEN_RESIDUAL = (
    'completed-research-global-mixed-regime-moving-state-coupled-step-with-open-residual'
  )
  INVALID_INPUT = 'invalid_input'
  STATE_COUPLED_STEP_FAILURE = (
    'global-mixed-regime-moving-state-coupled-step-state-step-failure'
  )
  MOVING_INTERFACE_FAILURE = (
    'global-mixed-regime-moving-state-coupled-step-moving-interface-failure'
  )
  GEOMETRY_RESPONSE_FAILURE = (
    'global-mixed-regime-moving-state-coupled-step-geometry-response-failure'
  )
  GLOBAL_RECONCILIATION_FAILURE = (
    'global-mixed-regime-moving-state-coupled-step-global-reconciliation-failure'
  )
  DOWNSTREAM_REFRESH_FAILURE = (
    'global-mixed-regime-moving-state-coupled-step-downstream-refresh-failure'
  )
  FINAL_STATE_AUDIT_FAILURE = (
    'global-mixed-regime-moving-state-coupled-step-final-state-audit-failure'
  )
  RESIDUAL_DESCENT_FAILURE = (
    'global-mixed-regime-moving-state-coupled-step-residual-descent-failure'
  )
####


def _options(
  value: Mapping[str, Any] | None,
  name: str,
  *,
  reserved: tuple[str, ...],
) -> dict[str, Any]:
  if value is None:
    return {}
  ####
  if not isinstance(value, Mapping):
    raise TypeError(f'{name} must be a mapping when supplied')
  ####
  resolved = dict(value)
  collisions = tuple(key for key in reserved if key in resolved)
  if collisions:
    raise ValueError(
      f'{name} cannot override composed controls: {", ".join(collisions)}'
    )
  ####
  return resolved
####


def _componentwise_descent(
  before: tuple[float, ...],
  after: tuple[float, ...],
) -> bool:
  """Require equal-width finite vectors with no worsening component."""

  if not before or len(before) != len(after):
    return False
  ####
  if any(
    not isfinite(value) or value < 0.0
    for value in (*before, *after)
  ):
    return False
  ####
  tolerance = 1.0e-12
  nonincreasing = all(
    next_value
    <= current_value + tolerance * max(1.0, abs(current_value))
    for current_value, next_value in zip(before, after, strict=True)
  )
  strict = any(
    next_value
    < current_value - tolerance * max(1.0, abs(current_value))
    for current_value, next_value in zip(before, after, strict=True)
  )
  return bool(nonincreasing and strict)
####


def _vector(
  downstream: MocReflectedDomainGlobalCoupledDownstreamResult | None,
  *,
  use_physical_centerline_boundary_equation: bool = False,
) -> tuple[float, ...]:
  if downstream is None:
    return ()
  ####
  value = (
    downstream.normalized_physical_coupled_state_residual_vector
    if use_physical_centerline_boundary_equation
    else downstream.normalized_coupled_state_residual_vector
  )
  return () if value is None else tuple(float(item) for item in value)
####


def _ambient_pressure(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  downstream: MocReflectedDomainGlobalCoupledDownstreamResult,
  supplied: float | None,
) -> float | None:
  if supplied is not None:
    return float(supplied)
  ####
  request = downstream.mixed_regime_request
  if request is not None:
    value = getattr(request, 'ambient_pressure_Pa', None)
    if value is not None:
      return float(value)
    ####
  ####
  source_band = closure.source_band
  if source_band is None or source_band.ambient_pressure_Pa is None:
    return None
  ####
  return float(source_band.ambient_pressure_Pa)
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepResult:
  """Evidence from one strict moving/global research composition."""

  status: MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None
  source_downstream: MocReflectedDomainGlobalCoupledDownstreamResult | None
  state_step: MocReflectedDomainGlobalMixedRegimeStateCoupledStepResult | None = None
  moving_interface: MocReflectedDomainGlobalTwoSidedMovingInterfaceResult | None = None
  moving_response: MocEulerTwoSidedInterfaceResponse | None = None
  shock_geometry_response: MocEulerShockBoundaryCurveResult | None = None
  geometry_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  final_downstream: MocReflectedDomainGlobalCoupledDownstreamResult | None = None
  final_state_consumer: (
    MocReflectedDomainGlobalMixedRegimeStateConsumerResult | None
  ) = None
  initial_residual_vector: tuple[float, ...] = ()
  final_residual_vector: tuple[float, ...] = ()
  state_target_consumed_by_downstream_equations: bool = False
  moving_lineage_verified: bool = False
  moving_conservative_flux_closure_verified: bool = False
  moving_entropy_transition_verified: bool = False
  moving_global_physical_field_consumed: bool = False
  moving_geometry_reconciliation_verified: bool = False
  final_trace_audit_verified: bool = False
  post_geometry_state_profile_refresh_attempted: bool = False
  post_geometry_state_profile_frame_verified: bool = False
  post_geometry_state_profile_refresh_consumed: bool = False
  post_geometry_state_profile_offset_scale: float | None = None
  post_geometry_state_profile_trial_diagnostics: tuple[
    tuple[float, bool, bool, bool, str], ...
  ] = ()
  post_geometry_mixed_field_refresh: (
    MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult | None
  ) = None
  post_geometry_mixed_field_candidate: (
    MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidate | None
  ) = None
  componentwise_residual_descent_verified: bool = False
  require_componentwise_residual_descent: bool = True
  physical_centerline_boundary_equation_requested: bool = False
  upstream_state_equation: (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult | None
  ) = None
  upstream_state_equation_target_frame_verified: bool = False
  upstream_state_equation_downstream_consumed: bool = False
  upstream_state_equation_consumed: bool = False
  global_coupling_verified: bool = False
  canonical_free_boundary_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus,
    ):
      raise TypeError('status must be a typed moving/global state-step status')
    ####
    for name, expected in (
      ('source_closure', MocReflectedDomainGlobalPhysicalClosureResult),
      ('source_downstream', MocReflectedDomainGlobalCoupledDownstreamResult),
      (
        'state_step',
        MocReflectedDomainGlobalMixedRegimeStateCoupledStepResult,
      ),
      (
        'moving_interface',
        MocReflectedDomainGlobalTwoSidedMovingInterfaceResult,
      ),
      ('moving_response', MocEulerTwoSidedInterfaceResponse),
      ('shock_geometry_response', MocEulerShockBoundaryCurveResult),
      ('geometry_closure', MocReflectedDomainGlobalPhysicalClosureResult),
      ('final_downstream', MocReflectedDomainGlobalCoupledDownstreamResult),
      (
        'final_state_consumer',
        MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
      ),
      (
        'upstream_state_equation',
        MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
      ),
      (
        'post_geometry_mixed_field_refresh',
        MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult,
      ),
      (
        'post_geometry_mixed_field_candidate',
        MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidate,
      ),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed research result')
      ####
    ####
    for name in ('initial_residual_vector', 'final_residual_vector'):
      values = tuple(float(value) for value in getattr(self, name))
      if any(not isfinite(value) or value < 0.0 for value in values):
        raise ValueError(f'{name} must contain finite nonnegative values')
      ####
      object.__setattr__(self, name, values)
    ####
    for name in (
      'state_target_consumed_by_downstream_equations',
      'moving_lineage_verified',
      'moving_conservative_flux_closure_verified',
      'moving_entropy_transition_verified',
      'moving_global_physical_field_consumed',
      'moving_geometry_reconciliation_verified',
      'final_trace_audit_verified',
      'post_geometry_state_profile_refresh_attempted',
      'post_geometry_state_profile_frame_verified',
      'post_geometry_state_profile_refresh_consumed',
      'componentwise_residual_descent_verified',
      'require_componentwise_residual_descent',
      'physical_centerline_boundary_equation_requested',
      'upstream_state_equation_target_frame_verified',
      'upstream_state_equation_downstream_consumed',
      'upstream_state_equation_consumed',
      'global_coupling_verified',
      'canonical_free_boundary_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    profile_scale = self.post_geometry_state_profile_offset_scale
    if profile_scale is not None:
      profile_scale = float(profile_scale)
      if not isfinite(profile_scale) or not 0.0 < profile_scale <= 1.0:
        raise ValueError(
          'post_geometry_state_profile_offset_scale must be finite and in (0, 1]'
        )
      ####
      object.__setattr__(
        self,
        'post_geometry_state_profile_offset_scale',
        profile_scale,
      )
    ####
    if self.post_geometry_state_profile_refresh_consumed and not (
      self.post_geometry_state_profile_refresh_attempted
      and self.post_geometry_state_profile_frame_verified
      and profile_scale is not None
    ):
      raise ValueError(
        'consumed post-geometry profile requires an attempted, frame-verified '
        'refresh and retained offset scale'
      )
    ####
    trial_diagnostics = tuple(
      (
        float(scale),
        bool(downstream_converged),
        bool(consumer_verified),
        bool(profile_consumed),
        str(message),
      )
      for (
        scale,
        downstream_converged,
        consumer_verified,
        profile_consumed,
        message,
      ) in self.post_geometry_state_profile_trial_diagnostics
    )
    if any(
      not isfinite(scale)
      or not 0.0 < scale <= 1.0
      or not message
      for scale, _, _, _, message in trial_diagnostics
    ):
      raise ValueError(
        'post-geometry trial diagnostics require bounded scales and messages'
      )
    ####
    if self.post_geometry_state_profile_refresh_consumed and not any(
      scale == profile_scale
      and downstream_converged
      and consumer_verified
      and profile_consumed
      for scale, downstream_converged, consumer_verified, profile_consumed, _
      in trial_diagnostics
    ):
      raise ValueError(
        'consumed post-geometry profile must match a fully verified trial'
      )
    ####
    object.__setattr__(
      self,
      'post_geometry_state_profile_trial_diagnostics',
      trial_diagnostics,
    )
    if self.upstream_state_equation_consumed or self.global_coupling_verified:
      raise ValueError(
        'moving/global research composition cannot claim upstream global coupling'
      )
    ####
    if self.upstream_state_equation_downstream_consumed and not (
      self.upstream_state_equation is not None
      and self.upstream_state_equation_target_frame_verified
    ):
      raise ValueError(
        'moving/global equation handoff requires the exact typed equation and '
        'verified target frame'
      )
    ####
    if self.canonical_free_boundary_verified:
      raise ValueError(
        'moving/global research composition cannot claim canonical closure'
      )
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError(
        'moving/global research composition must remain promotion-blocked'
      )
    ####
    if self.status is (
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus
      .CONVERGED_RESEARCH_MOVING_GLOBAL_STATE_STEP
    ) and not (
      self.state_target_consumed_by_downstream_equations
      and self.moving_lineage_verified
      and self.moving_conservative_flux_closure_verified
      and self.moving_entropy_transition_verified
      and self.moving_global_physical_field_consumed
      and self.moving_geometry_reconciliation_verified
      and self.final_trace_audit_verified
      and self.componentwise_residual_descent_verified
    ):
      raise ValueError(
        'converged moving/global step must pass state, front, geometry, trace, '
        'and component-wise residual gates'
      )
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def research_moving_global_state_step_verified(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus
      .CONVERGED_RESEARCH_MOVING_GLOBAL_STATE_STEP
      and self.state_target_consumed_by_downstream_equations
      and self.moving_lineage_verified
      and self.moving_conservative_flux_closure_verified
      and self.moving_entropy_transition_verified
      and self.moving_global_physical_field_consumed
      and self.moving_geometry_reconciliation_verified
      and self.final_trace_audit_verified
      and self.componentwise_residual_descent_verified
    )
  ####

  @property
  def source_closure_fingerprint(self) -> str | None:
    if self.source_closure is None:
      return None
    ####
    return moc_reflected_domain_global_physical_closure_fingerprint(
      self.source_closure
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MOVING_STATE_COUPLED_STEP_OPERATOR_ID
      ),
      'status': self.status.value,
      'research_moving_global_state_step_verified': (
        self.research_moving_global_state_step_verified
      ),
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'initial_residual_vector': self.initial_residual_vector,
      'final_residual_vector': self.final_residual_vector,
      'state_target_consumed_by_downstream_equations': (
        self.state_target_consumed_by_downstream_equations
      ),
      'moving_lineage_verified': self.moving_lineage_verified,
      'moving_conservative_flux_closure_verified': (
        self.moving_conservative_flux_closure_verified
      ),
      'moving_entropy_transition_verified': (
        self.moving_entropy_transition_verified
      ),
      'moving_global_physical_field_consumed': (
        self.moving_global_physical_field_consumed
      ),
      'moving_geometry_reconciliation_verified': (
        self.moving_geometry_reconciliation_verified
      ),
      'final_trace_audit_verified': self.final_trace_audit_verified,
      'post_geometry_state_profile_refresh_attempted': (
        self.post_geometry_state_profile_refresh_attempted
      ),
      'post_geometry_state_profile_frame_verified': (
        self.post_geometry_state_profile_frame_verified
      ),
      'post_geometry_state_profile_refresh_consumed': (
        self.post_geometry_state_profile_refresh_consumed
      ),
      'post_geometry_state_profile_offset_scale': (
        self.post_geometry_state_profile_offset_scale
      ),
      'post_geometry_state_profile_trial_diagnostics': (
        self.post_geometry_state_profile_trial_diagnostics
      ),
      'post_geometry_mixed_field_refresh': (
        None
        if self.post_geometry_mixed_field_refresh is None
        else self.post_geometry_mixed_field_refresh.as_report()
      ),
      'post_geometry_mixed_field_candidate': (
        None
        if self.post_geometry_mixed_field_candidate is None
        else self.post_geometry_mixed_field_candidate.as_report()
      ),
      'componentwise_residual_descent_verified': (
        self.componentwise_residual_descent_verified
      ),
      'require_componentwise_residual_descent': (
        self.require_componentwise_residual_descent
      ),
      'physical_centerline_boundary_equation_requested': (
        self.physical_centerline_boundary_equation_requested
      ),
      'upstream_state_equation_target_frame_verified': (
        self.upstream_state_equation_target_frame_verified
      ),
      'upstream_state_equation_downstream_consumed': (
        self.upstream_state_equation_downstream_consumed
      ),
      'upstream_state_equation_consumed': False,
      'global_coupling_verified': False,
      'canonical_free_boundary_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'source_closure': (
        None if self.source_closure is None else self.source_closure.as_report()
      ),
      'source_downstream': (
        None
        if self.source_downstream is None
        else self.source_downstream.as_report()
      ),
      'upstream_state_equation': (
        None
        if self.upstream_state_equation is None
        else self.upstream_state_equation.as_report()
      ),
      'state_step': None if self.state_step is None else self.state_step.as_report(),
      'moving_interface': (
        None
        if self.moving_interface is None
        else self.moving_interface.as_report()
      ),
      'moving_response': (
        None if self.moving_response is None else self.moving_response.as_report()
      ),
      'shock_geometry_response': (
        None
        if self.shock_geometry_response is None
        else self.shock_geometry_response.as_report()
      ),
      'geometry_closure': (
        None
        if self.geometry_closure is None
        else self.geometry_closure.as_report()
      ),
      'final_downstream': (
        None
        if self.final_downstream is None
        else self.final_downstream.as_report()
      ),
      'final_state_consumer': (
        None
        if self.final_state_consumer is None
        else self.final_state_consumer.as_report()
      ),
      'claim_status': (
        'research-only full-state moving/global composition; conservative and '
        'entropy front gates plus fresh global geometry reconciliation passed '
        'locally, but the upstream characteristic state equation, canonical '
        'free-boundary fixed point, shock-cell promotion, external validation, '
        'and production claims remain open'
      ),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus,
  message: str,
  *,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None,
  source_downstream: MocReflectedDomainGlobalCoupledDownstreamResult | None = None,
  require_componentwise_residual_descent: bool = True,
  physical_centerline_boundary_equation_requested: bool = False,
  **kwargs: Any,
) -> MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepResult:
  return MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepResult(
    status=status,
    source_closure=source_closure,
    source_downstream=source_downstream,
    require_componentwise_residual_descent=require_componentwise_residual_descent,
    physical_centerline_boundary_equation_requested=(
      physical_centerline_boundary_equation_requested
    ),
    message=message,
    **kwargs,
  )
####


def run_reflected_domain_global_mixed_regime_moving_state_coupled_step(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  downstream: MocReflectedDomainGlobalCoupledDownstreamResult,
  *,
  reference_total_temperature_K: float,
  ambient_pressure_Pa: float | None = None,
  correction_fraction: float = 0.005,
  consumer_id: str = (
    'research-global-mixed-regime-moving-state-coupled-step-v1'
  ),
  require_componentwise_residual_descent: bool = True,
  use_physical_centerline_boundary_equation: bool = False,
  upstream_state_equation: (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult | None
  ) = None,
  state_resolve_options: Mapping[str, Any] | None = None,
  state_boundary_condition_options: Mapping[str, Any] | None = None,
  moving_interface_options: Mapping[str, Any] | None = None,
  downstream_options: Mapping[str, Any] | None = None,
  geometry_response_options: Mapping[str, Any] | None = None,
  refresh_state_profile_after_geometry: bool = True,
) -> MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepResult:
  """Run one state-consuming moving-front/global-geometry research step.

  The strict moving-interface controls are composed and cannot be disabled:
  the conservative residual line search, conservative flux closure, entropy
  transition, and solver-owned global physical-field consumption are all
  mandatory.  Typed handoff profiles are rejected for the final downstream
  refresh so a stale field cannot cross the updated shock-geometry frame.  The
  physical centerline option is an explicit research-only residual contract;
  the legacy cell-centered diagnostic remains the default.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.INVALID_INPUT,
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult',
    )
  ####
  if not isinstance(downstream, MocReflectedDomainGlobalCoupledDownstreamResult):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.INVALID_INPUT,
      'downstream must be a MocReflectedDomainGlobalCoupledDownstreamResult',
      source_closure=closure,
    )
  ####
  if not isinstance(require_componentwise_residual_descent, bool):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.INVALID_INPUT,
      'require_componentwise_residual_descent must be a bool',
      source_closure=closure,
      source_downstream=downstream,
    )
  ####
  if not isinstance(use_physical_centerline_boundary_equation, bool):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.INVALID_INPUT,
      'use_physical_centerline_boundary_equation must be a bool',
      source_closure=closure,
      source_downstream=downstream,
      require_componentwise_residual_descent=require_componentwise_residual_descent,
    )
  ####
  if upstream_state_equation is not None and not isinstance(
    upstream_state_equation,
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
  ):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.INVALID_INPUT,
      'upstream_state_equation must be a typed upstream state-equation result',
      source_closure=closure,
      source_downstream=downstream,
      require_componentwise_residual_descent=require_componentwise_residual_descent,
      physical_centerline_boundary_equation_requested=(
        use_physical_centerline_boundary_equation
      ),
    )
  ####
  if not isinstance(refresh_state_profile_after_geometry, bool):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.INVALID_INPUT,
      'refresh_state_profile_after_geometry must be a bool',
      source_closure=closure,
      source_downstream=downstream,
      require_componentwise_residual_descent=require_componentwise_residual_descent,
      physical_centerline_boundary_equation_requested=(
        use_physical_centerline_boundary_equation
      ),
    )
  ####
  try:
    temperature = float(reference_total_temperature_K)
    supplied_ambient = (
      None if ambient_pressure_Pa is None else float(ambient_pressure_Pa)
    )
    moving_options = _options(
      moving_interface_options,
      'moving_interface_options',
      reserved=(
        'closure',
        'reference_total_temperature_K',
        'use_conservative_residual_line_search',
        'require_conservative_flux_closure',
        'require_entropy_transition',
        'consume_global_physical_field_for_downstream_probes',
      ),
    )
    downstream_options_resolved = _options(
      downstream_options,
      'downstream_options',
      reserved=(
        'closure',
        'reference_total_temperature_K',
        'ambient_pressure_Pa',
        'physical_field_continuation_profile',
        'physical_field_shock_front_condition',
        'transonic_shock_interface_field_placement',
        'boundary_pressure_profile',
        'boundary_geometry_profile',
        'free_boundary_flux_mode',
        'free_boundary_conservative_state_profile',
        'free_boundary_conservative_state_profile_x_stations_m',
        'free_boundary_conservative_state_profile_source',
      ),
    )
    geometry_options = _options(
      geometry_response_options,
      'geometry_response_options',
      reserved=('closure', 'shock_geometry_response'),
    )
    resolved_consumer_id = str(consumer_id)
  except (TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.INVALID_INPUT,
      f'moving/global state-step controls are invalid: {error}',
      source_closure=closure,
      source_downstream=downstream,
    )
  ####
  if not isfinite(temperature) or temperature <= 0.0:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.INVALID_INPUT,
      'reference_total_temperature_K must be finite and positive',
      source_closure=closure,
      source_downstream=downstream,
      require_componentwise_residual_descent=require_componentwise_residual_descent,
    )
  ####
  if supplied_ambient is not None and (
    not isfinite(supplied_ambient) or supplied_ambient <= 0.0
  ):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.INVALID_INPUT,
      'ambient_pressure_Pa must be finite and positive when supplied',
      source_closure=closure,
      source_downstream=downstream,
      require_componentwise_residual_descent=require_componentwise_residual_descent,
    )
  ####
  if not resolved_consumer_id:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.INVALID_INPUT,
      'consumer_id must be non-empty',
      source_closure=closure,
      source_downstream=downstream,
      require_componentwise_residual_descent=require_componentwise_residual_descent,
    )
  ####
  try:
    state_step = run_reflected_domain_global_mixed_regime_state_coupled_step(
      closure,
      downstream,
      correction_fraction=correction_fraction,
      consumer_id=f'{resolved_consumer_id}:state',
      require_componentwise_residual_descent=False,
      upstream_state_equation=upstream_state_equation,
      state_resolve_options=state_resolve_options,
      boundary_condition_options=state_boundary_condition_options,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.STATE_COUPLED_STEP_FAILURE,
      f'full-state coupled step raised: {error}',
      source_closure=closure,
      source_downstream=downstream,
      require_componentwise_residual_descent=require_componentwise_residual_descent,
    )
  ####
  common_state = dict(
    source_closure=closure,
    source_downstream=downstream,
    state_step=state_step,
    initial_residual_vector=_vector(
      downstream,
      use_physical_centerline_boundary_equation=(
        use_physical_centerline_boundary_equation
      ),
    ),
    state_target_consumed_by_downstream_equations=bool(
      state_step.state_target_consumed_by_downstream_equations
      and state_step.state_target_frame_verified
    ),
    upstream_state_equation=upstream_state_equation,
    upstream_state_equation_target_frame_verified=(
      state_step.upstream_state_equation_target_frame_verified
    ),
    upstream_state_equation_downstream_consumed=(
      state_step.upstream_state_equation_downstream_consumed
    ),
    require_componentwise_residual_descent=require_componentwise_residual_descent,
    physical_centerline_boundary_equation_requested=(
      use_physical_centerline_boundary_equation
    ),
  )
  moving_closure = state_step.refreshed_closure
  if moving_closure is None or not (
    state_step.state_target_consumed_by_downstream_equations
    and state_step.refreshed_trace_audit_verified
    and state_step.global_pressure_geometry_projection_verified
    and moving_closure.converged
    and moving_closure.physical_closure_verified
  ):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.STATE_COUPLED_STEP_FAILURE,
      'full-state state/global step did not retain a locally verified refreshed '
      f'closure: {state_step.message}',
      **common_state,
    )
  ####
  moving_options.update({
    'use_conservative_residual_line_search': True,
    'require_conservative_flux_closure': True,
    'require_entropy_transition': True,
    'consume_global_physical_field_for_downstream_probes': True,
  })
  try:
    moving_request = MocReflectedDomainGlobalTwoSidedMovingInterfaceRequest(
      closure=moving_closure,
      reference_total_temperature_K=temperature,
      **moving_options,
    )
    moving_interface = solve_reflected_domain_global_two_sided_moving_interface(
      moving_request
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.MOVING_INTERFACE_FAILURE,
      f'strict moving-interface solve raised: {error}',
      **common_state,
    )
  ####
  moving_residual = moving_interface.conservative_residual_result
  moving_response = (
    None if moving_residual is None else moving_residual.final_response
  )
  moving_lineage_verified = bool(
    moving_interface.request is not None
    and moving_interface.request.closure is moving_closure
    and moving_interface.shock_boundary is not None
    and moving_closure.global_euler is not None
    and moving_interface.shock_boundary
    is moving_closure.global_euler.shock_boundary
    and moving_response is not None
    and moving_response.prior_shock_boundary is moving_interface.shock_boundary
  )
  moving_flux_verified = bool(
    moving_interface.converged
    and moving_residual is not None
    and moving_residual.converged
    and moving_residual.conservative_flux_closure_verified
    and moving_residual.final_response is not None
    and moving_residual.final_response.conservative_flux_closure_verified
  )
  moving_entropy_verified = bool(
    moving_flux_verified
    and moving_response is not None
    and moving_response.entropy_transition_verified
    and moving_response.entropy_transition_log_ratios is not None
  )
  moving_field_consumed = bool(
    moving_interface.converged
    and moving_interface.global_physical_field_consumed
  )
  common_moving = dict(
    **common_state,
    moving_interface=moving_interface,
    moving_response=moving_response,
    moving_lineage_verified=moving_lineage_verified,
    moving_conservative_flux_closure_verified=moving_flux_verified,
    moving_entropy_transition_verified=moving_entropy_verified,
    moving_global_physical_field_consumed=moving_field_consumed,
  )
  if not (
    moving_lineage_verified
    and moving_flux_verified
    and moving_entropy_verified
    and moving_field_consumed
  ):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.MOVING_INTERFACE_FAILURE,
      'strict moving-interface evidence did not pass conservative-flux, '
      'entropy-transition, and global-physical-field gates',
      **common_moving,
    )
  ####
  if moving_response is None or not moving_response.next_shock_boundary.converged:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.GEOMETRY_RESPONSE_FAILURE,
      'strict moving-interface result retained no locally verified next shock '
      'geometry response',
      **common_moving,
    )
  ####
  shock_geometry_response = moving_response.next_shock_boundary
  try:
    geometry_closure = consume_reflected_domain_global_shock_geometry_response(
      moving_closure,
      shock_geometry_response,
      **geometry_options,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.GEOMETRY_RESPONSE_FAILURE,
      f'fresh shock-geometry response consumer raised: {error}',
      shock_geometry_response=shock_geometry_response,
      **common_moving,
    )
  ####
  geometry_verified = bool(
    geometry_closure is not moving_closure
    and geometry_closure.converged
    and geometry_closure.physical_closure_verified
    and geometry_closure.global_euler is not None
    and geometry_closure.global_euler.shock_boundary is not shock_geometry_response
    and geometry_closure.source_band is moving_closure.source_band
  )
  common_geometry = dict(
    **common_moving,
    shock_geometry_response=shock_geometry_response,
    geometry_closure=geometry_closure,
    moving_geometry_reconciliation_verified=geometry_verified,
  )
  if not geometry_verified:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.GLOBAL_RECONCILIATION_FAILURE,
      'fresh global shock-geometry reconciliation did not retain a locally '
      'verified closure with the exact source-band lineage',
      **common_geometry,
    )
  ####
  resolved_ambient = _ambient_pressure(closure, downstream, supplied_ambient)
  if resolved_ambient is None or not isfinite(resolved_ambient) or resolved_ambient <= 0.0:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.INVALID_INPUT,
      'no finite positive ambient pressure was available for the fresh '
      'post-geometry downstream solve',
      **common_geometry,
    )
  ####
  final_downstream_options = dict(downstream_options_resolved)
  post_geometry_state_profile_refresh_attempted = False
  post_geometry_state_profile_frame_verified = False
  post_geometry_state_profile_refresh_consumed = False
  post_geometry_state_profile_offset_scale = None
  post_geometry_mixed_field_refresh = None
  post_geometry_mixed_field_candidate = None
  post_geometry_state_profile_trial_diagnostics: list[
    tuple[float, bool, bool, bool, str]
  ] = []
  if refresh_state_profile_after_geometry:
    state_profile_resolve = state_step.state_resolve
    if (
      state_profile_resolve is not None
      and state_profile_resolve.signed_state_profile_direction_consumed
    ):
      if not (
        state_profile_resolve.conservative_state_profile
        and state_profile_resolve.conservative_state_profile_x_stations_m
        and state_profile_resolve.request is not None
        and state_profile_resolve.request
        .free_boundary_conservative_state_profile_source
      ):
        return _failure(
          MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus
          .DOWNSTREAM_REFRESH_FAILURE,
          'signed state-profile direction was consumed locally but its exact '
          'profile frame was not retained for the post-geometry refresh',
          **common_geometry,
        )
      ####
      post_geometry_state_profile_refresh_attempted = True
    ####
  ####
  try:
    final_downstream = solve_reflected_domain_global_coupled_downstream(
      geometry_closure,
      reference_total_temperature_K=temperature,
      ambient_pressure_Pa=resolved_ambient,
      **final_downstream_options,
    )
    if post_geometry_state_profile_refresh_attempted:
      seed_refresh = build_reflected_domain_global_mixed_regime_post_geometry_refresh(
        geometry_closure,
        final_downstream,
        reference_total_temperature_K=temperature,
      )
      post_geometry_mixed_field_refresh = seed_refresh
      post_geometry_state_profile_frame_verified = seed_refresh.exact_frame_verified
      if seed_refresh.converged and seed_refresh.direction is not None:
        if seed_refresh.boundary_geometry_profile is None:
          raise ValueError(
            'fresh-frame direction retained no exact boundary geometry profile'
          )
        ####
        baseline_profile_source = (
          'research-post-geometry-exact-frame-state-profile-v1'
        )
        paired_baseline_options = dict(final_downstream_options)
        paired_baseline_options.update({
          'free_boundary_flux_mode': (
            MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
            .CONSERVATIVE_STATE_TRACE_ENTROPY_COMPATIBLE_RUSANOV
          ),
          'free_boundary_conservative_state_profile': (
            seed_refresh.conservative_profile
          ),
          'free_boundary_conservative_state_profile_x_stations_m': tuple(
            point[0] for point in seed_refresh.profile_points_m
          ),
          'free_boundary_conservative_state_profile_source': (
            baseline_profile_source
          ),
          'boundary_geometry_profile': seed_refresh.boundary_geometry_profile,
        })
        paired_baseline_budget = (
          'work budget pseudo='
          f'{paired_baseline_options.get("max_pseudo_iterations", 400)}; '
          'shape='
          f'{paired_baseline_options.get("max_shape_iterations", 12)}'
        )
        try:
          paired_baseline = solve_reflected_domain_global_coupled_downstream(
            geometry_closure,
            reference_total_temperature_K=temperature,
            ambient_pressure_Pa=resolved_ambient,
            **paired_baseline_options,
          )
        except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
          paired_baseline = None
          paired_baseline_message = str(error) or type(error).__name__
        else:
          paired_baseline_message = paired_baseline.message
        ####
        if paired_baseline is None or not paired_baseline.converged:
          post_geometry_state_profile_trial_diagnostics.append((
            1.0,
            False,
            False,
            False,
            f'{paired_baseline_budget}; matched-operator unperturbed baseline '
            f'failed: {paired_baseline_message}',
          ))
        else:
          refresh = build_reflected_domain_global_mixed_regime_post_geometry_refresh(
            geometry_closure,
            paired_baseline,
            reference_total_temperature_K=temperature,
            boundary_geometry_profile=seed_refresh.boundary_geometry_profile,
          )
          post_geometry_mixed_field_refresh = refresh
          post_geometry_state_profile_frame_verified = refresh.exact_frame_verified
          if refresh.converged and refresh.direction is not None:
            # Residual deltas are meaningful only when the zero-offset and
            # perturbed profiles use the same numerical boundary operator.
            # Retain the paired baseline as the final state unless a locally
            # verified trial replaces it.
            final_downstream = paired_baseline
            final_downstream_options = paired_baseline_options
            profile_x = tuple(point[0] for point in refresh.profile_points_m)
            profile_source = baseline_profile_source
            for offset_scale in (1.0, 0.5):
              scaled_offsets = tuple(
                tuple(offset_scale * value for value in offset)
                for offset in refresh.direction.offset_by_segment
              )
              trial_profile = (
                apply_reflected_domain_global_mixed_regime_conservative_boundary_state_profile_offset(
                  refresh.conservative_profile,
                  scaled_offsets,
                )
              )
              trial_options = dict(paired_baseline_options)
              trial_options.update({
                'free_boundary_conservative_state_profile': trial_profile,
                'free_boundary_conservative_state_profile_x_stations_m': profile_x,
                'free_boundary_conservative_state_profile_source': profile_source,
              })
              trial_work_budget_summary = (
                'work budget pseudo='
                f'{trial_options.get("max_pseudo_iterations", 400)}; shape='
                f'{trial_options.get("max_shape_iterations", 12)}'
              )
              try:
                trial_downstream = solve_reflected_domain_global_coupled_downstream(
                  geometry_closure,
                  reference_total_temperature_K=temperature,
                  ambient_pressure_Pa=resolved_ambient,
                  **trial_options,
                )
                trial_consumer = consume_reflected_domain_global_mixed_regime_state(
                  geometry_closure,
                  trial_downstream,
                )
                candidate = (
                  audit_reflected_domain_global_mixed_regime_post_geometry_refresh_candidate(
                    refresh,
                    trial_downstream,
                  )
                  if trial_downstream.converged
                  else None
                )
                if candidate is not None:
                  post_geometry_mixed_field_candidate = candidate
                ####
              except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
                post_geometry_state_profile_trial_diagnostics.append(
                  (
                    offset_scale,
                    False,
                    False,
                    False,
                    f'{trial_work_budget_summary}; '
                    f'{str(error) or type(error).__name__}',
                  )
                )
                continue
              ####
              trial_consumer_verified = bool(
                trial_consumer.consumed_local_research_state
              )
              trial_profile_consumed = bool(
                trial_downstream.coupled_field is not None
                and trial_downstream.coupled_field
                .free_boundary_conservative_state_profile_consumed
              )
              candidate_locally_verified = bool(
                candidate is not None and candidate.locally_verified
              )
              trial_field = trial_downstream.coupled_field
              trial_field_summary = ''
              if trial_field is not None:
                trial_residuals = (
                  trial_field.maximum_conservative_mass_residual,
                  trial_field.maximum_conservative_streamwise_momentum_residual,
                  trial_field.maximum_conservative_transverse_momentum_residual,
                  trial_field.maximum_conservative_energy_residual,
                  trial_field.maximum_conservative_euler_residual,
                )
                trial_field_summary = (
                  f'; coupled field status={trial_field.status.value}; '
                  f'max conservative residuals={trial_residuals}'
                )
              ####
              admission_summary = (
                'candidate admitted across all 21 channels'
                if candidate is not None and candidate.admitted
                else (
                  'candidate locally verified; 21-channel admission remains open: '
                  + (candidate.message if candidate is not None else 'solver did not converge')
                  if candidate_locally_verified
                  else (
                    'candidate not locally verified: '
                    + (candidate.message if candidate is not None else 'solver did not converge')
                  )
                )
              )
              post_geometry_state_profile_trial_diagnostics.append(
                (
                  offset_scale,
                  bool(trial_downstream.converged),
                  trial_consumer_verified,
                  trial_profile_consumed,
                  f'{trial_work_budget_summary}; {admission_summary}; '
                  + str(trial_downstream.message) + trial_field_summary,
                )
              )
              if not candidate_locally_verified:
                continue
              ####
              final_downstream = trial_downstream
              final_downstream_options = trial_options
              post_geometry_state_profile_refresh_consumed = True
              post_geometry_state_profile_offset_scale = offset_scale
              break
            ####
          else:
            post_geometry_state_profile_trial_diagnostics.append(
              (
                1.0,
                False,
                bool(
                  refresh.baseline_consumer
                  and refresh.baseline_consumer.consumed_local_research_state
                ),
                False,
                'matched-operator fresh-frame direction not admitted: '
                + refresh.message,
              )
            )
          ####
        ####
      ####
      # An unbuildable or rejected correction leaves a fresh baseline intact.
      # No old-frame offsets or cross-operator residual deltas are reused.
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.DOWNSTREAM_REFRESH_FAILURE,
      f'fresh post-geometry downstream solve raised: {error}',
      **common_geometry,
    )
  ####
  final_fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(
    geometry_closure
  )
  final_downstream_verified = bool(
    final_downstream.converged
    and final_downstream.closure_lineage_verified
    and final_downstream.source_closure_fingerprint == final_fingerprint
    and final_downstream.closure is geometry_closure
  )
  common_downstream = dict(
    **common_geometry,
    final_downstream=final_downstream,
    post_geometry_state_profile_refresh_attempted=(
      post_geometry_state_profile_refresh_attempted
    ),
    post_geometry_state_profile_frame_verified=(
      post_geometry_state_profile_frame_verified
    ),
    post_geometry_state_profile_refresh_consumed=(
      post_geometry_state_profile_refresh_consumed
    ),
    post_geometry_state_profile_offset_scale=(
      post_geometry_state_profile_offset_scale
    ),
    post_geometry_state_profile_trial_diagnostics=tuple(
      post_geometry_state_profile_trial_diagnostics
    ),
    post_geometry_mixed_field_refresh=post_geometry_mixed_field_refresh,
    post_geometry_mixed_field_candidate=post_geometry_mixed_field_candidate,
    final_residual_vector=_vector(
      final_downstream,
      use_physical_centerline_boundary_equation=(
        use_physical_centerline_boundary_equation
      ),
    ),
  )
  if not final_downstream_verified:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.DOWNSTREAM_REFRESH_FAILURE,
      'post-geometry downstream solve did not retain exact fresh closure '
      f'lineage: {final_downstream.message}',
      **common_downstream,
    )
  ####
  try:
    final_state_consumer = consume_reflected_domain_global_mixed_regime_state(
      geometry_closure,
      final_downstream,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.FINAL_STATE_AUDIT_FAILURE,
      f'final downstream state audit raised: {error}',
      **common_downstream,
    )
  ####
  final_trace_verified = bool(
    final_state_consumer.consumed_local_research_state
    and final_state_consumer.closure_lineage_verified
    and final_state_consumer.downstream is final_downstream
    and final_state_consumer.trace is final_downstream.downstream_boundary_trace
  )
  common_final = dict(
    **common_downstream,
    final_state_consumer=final_state_consumer,
    final_trace_audit_verified=final_trace_verified,
  )
  if not final_trace_verified:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.FINAL_STATE_AUDIT_FAILURE,
      'fresh post-geometry downstream trace did not pass its independent '
      'full-state replay audit',
      **common_final,
    )
  ####
  initial_vector = _vector(
    downstream,
    use_physical_centerline_boundary_equation=(
      use_physical_centerline_boundary_equation
    ),
  )
  final_vector = _vector(
    final_downstream,
    use_physical_centerline_boundary_equation=(
      use_physical_centerline_boundary_equation
    ),
  )
  descent_verified = _componentwise_descent(initial_vector, final_vector)
  common_complete = dict(
    **common_final,
    componentwise_residual_descent_verified=descent_verified,
  )
  if require_componentwise_residual_descent and not descent_verified:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus.RESIDUAL_DESCENT_FAILURE,
      'moving/global evidence completed, but at least one normalized '
      'coupled-state residual component did not descend; scalar-only evidence '
      'was not accepted',
      **common_complete,
    )
  ####
  status = (
    MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus
    .CONVERGED_RESEARCH_MOVING_GLOBAL_STATE_STEP
    if descent_verified
    else (
      MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepStatus
      .COMPLETED_RESEARCH_MOVING_GLOBAL_STATE_STEP_WITH_OPEN_RESIDUAL
    )
  )
  return MocReflectedDomainGlobalMixedRegimeMovingStateCoupledStepResult(
    status=status,
    message=(
      'full-state downstream equations consumed the conservative/entropy '
      'target; the strict moving solver closed its conservative and entropy '
      'front response using the global physical field; the solver-owned shock '
      'geometry was independently reconciled into a fresh global closure; and '
      'a fresh downstream trace passed its independent audit'
      if descent_verified
      else (
        'state, strict moving-front, global geometry, and final trace evidence '
        'completed, but the component-wise residual gate remains open; no '
        'scalar-only descent or production claim was accepted'
      )
    ),
    **common_complete,
  )
####
