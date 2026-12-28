"""Consume a frontier residual update before a fresh global state solve.

The mixed-regime frontier residual exchange is a solver-owned geometry
operator.  This module makes its ordering explicit: a locally audited
frontier packet is consumed first, the resulting closure becomes the exact
source of a fresh global boundary/state handoff, and that handoff is then
replayed through the mixed-regime joint state/frontier solver.

This is stronger evidence than appending a residual norm to an aggregate
packet, but it is still a sequential research operator.  It does not solve a
simultaneous global/free-boundary Jacobian, so canonical coupling and
production promotion remain closed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from types import MappingProxyType
from typing import Any

from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.validation.moc_global_boundary_state_feedback import (
  MocReflectedDomainGlobalBoundaryStateFeedbackResult,
  run_reflected_domain_global_boundary_state_feedback,
)
from exhaust_plume.validation.moc_global_boundary_state_profile_update import (
  MocReflectedDomainGlobalBoundaryStateProfileUpdateResult,
  run_reflected_domain_global_boundary_state_profile_update,
)
from exhaust_plume.validation.moc_global_mixed_regime_frontier_residual_exchange import (
  build_reflected_domain_global_mixed_regime_frontier_residual_packet,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult,
  run_reflected_domain_global_mixed_regime_frontier_residual_exchange,
)
from exhaust_plume.validation.moc_global_mixed_regime_frontier_residual_equation_contract import (
  MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAudit,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractRequest,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult,
  audit_reflected_domain_global_mixed_regime_frontier_residual_equation_contract,
  consume_reflected_domain_global_mixed_regime_frontier_residual_equation_contract,
)
from exhaust_plume.validation.moc_global_mixed_regime_joint_state_frontier_solve import (
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierSolveAudit,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierSolveRequest,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierSolveResult,
  _joint_solve_replay_matches,
  run_reflected_domain_global_mixed_regime_joint_state_frontier_solve,
)
from exhaust_plume.validation.moc_global_mixed_regime_shock_frontier_refinement import (
  MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementCase,
  MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep,
  run_reflected_domain_global_mixed_regime_shock_frontier_step,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FRONTIER_RESIDUAL_PRECONDITIONED_JOINT_STATE_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateStatus',
  'MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateRequest',
  'MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult',
  'MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAudit',
  'run_reflected_domain_global_mixed_regime_frontier_residual_preconditioned_joint_state',
  'audit_reflected_domain_global_mixed_regime_frontier_residual_preconditioned_joint_state',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FRONTIER_RESIDUAL_PRECONDITIONED_JOINT_STATE_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-frontier-residual-preconditioned-joint-state-v1'
)


class MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateStatus(
  str,
  Enum,
):
  """Typed outcomes of the sequential residual-preconditioned solve."""

  CONVERGED_RESEARCH_RESIDUAL_PRECONDITIONED_JOINT_STATE = (
    'converged-research-frontier-residual-preconditioned-joint-state'
  )
  INVALID_INPUT = 'invalid_input'
  RESIDUAL_EXCHANGE_FAILURE = (
    'frontier-residual-preconditioned-joint-state-residual-exchange-failure'
  )
  GLOBAL_FEEDBACK_FAILURE = (
    'frontier-residual-preconditioned-joint-state-global-feedback-failure'
  )
  FRONTIER_REBUILD_FAILURE = (
    'frontier-residual-preconditioned-joint-state-frontier-rebuild-failure'
  )
  PROFILE_UPDATE_FAILURE = (
    'frontier-residual-preconditioned-joint-state-profile-update-failure'
  )
  DIMENSIONED_CONTROL_FAILURE = (
    'frontier-residual-preconditioned-joint-state-dimensioned-control-failure'
  )
  JOINT_SOLVE_FAILURE = (
    'frontier-residual-preconditioned-joint-state-joint-solve-failure'
  )
  LINEAGE_FAILURE = (
    'frontier-residual-preconditioned-joint-state-lineage-failure'
  )
####


class MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of the independent sequential replay."""

  VERIFIED_RESEARCH_RESIDUAL_PRECONDITIONED_JOINT_STATE = (
    'verified-research-frontier-residual-preconditioned-joint-state'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = (
    'frontier-residual-preconditioned-joint-state-audit-replay-failure'
  )
  LINEAGE_FAILURE = (
    'frontier-residual-preconditioned-joint-state-audit-lineage-failure'
  )
####


def _positive(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _mapping(value: Mapping[str, Any] | None, name: str) -> MappingProxyType[str, Any]:
  if value is None:
    return MappingProxyType({})
  ####
  if not isinstance(value, Mapping):
    raise TypeError(f'{name} must be a mapping when supplied')
  ####
  return MappingProxyType(dict(value))
####


def _fingerprint(
  closure: MocReflectedDomainGlobalPhysicalClosureResult | None,
) -> str | None:
  return (
    None
    if closure is None
    else moc_reflected_domain_global_physical_closure_fingerprint(closure)
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateRequest:
  """Exact source frontier and controls for one sequential joint attempt."""

  source_closure: MocReflectedDomainGlobalPhysicalClosureResult
  source_frontier_step: MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep
  reference_total_temperature_K: float = 1500.0
  downstream_feedback_iterations: int = 2
  maximum_frame_extension_m: float = 0.5
  downstream_options: Mapping[str, Any] | None = None
  two_sided_request_options: Mapping[str, Any] | None = None
  consume_profile_residual_update: bool = False
  profile_update_options: Mapping[str, Any] | None = None
  use_physical_centerline_boundary_equation: bool = False
  residual_exchange_options: Mapping[str, Any] | None = None
  consume_dimensioned_geometry_control: bool = False
  dimensioned_geometry_control_options: Mapping[str, Any] | None = None
  source: str = (
    'research-global-mixed-regime-frontier-residual-preconditioned-joint-state-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.source_closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('source_closure must be a typed global physical closure')
    ####
    if not isinstance(
      self.source_frontier_step,
      MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep,
    ):
      raise TypeError('source_frontier_step must be a typed frontier step')
    ####
    if self.source_frontier_step.closure is not self.source_closure:
      raise ValueError(
        'source_frontier_step must retain the exact source_closure object'
      )
    ####
    if not self.source_frontier_step.locally_verified:
      raise ValueError('source_frontier_step must be locally verified')
    ####
    if not self.source_closure.converged or not self.source_closure.physical_closure_verified:
      raise ValueError('source_closure must be locally physically verified')
    ####
    temperature = _positive(
      self.reference_total_temperature_K,
      'reference_total_temperature_K',
    )
    source_temperature = (
      self.source_frontier_step.state_equation_request.reference_total_temperature_K
    )
    if source_temperature != temperature:
      raise ValueError(
        'reference_total_temperature_K must match the source frontier request'
      )
    ####
    if (
      isinstance(self.downstream_feedback_iterations, bool)
      or not isinstance(self.downstream_feedback_iterations, int)
      or self.downstream_feedback_iterations < 2
    ):
      raise ValueError('downstream_feedback_iterations must be an integer >= 2')
    ####
    frame_extension = _positive(
      self.maximum_frame_extension_m,
      'maximum_frame_extension_m',
    )
    if not isinstance(self.consume_profile_residual_update, bool):
      raise TypeError('consume_profile_residual_update must be a bool')
    ####
    if not isinstance(self.use_physical_centerline_boundary_equation, bool):
      raise TypeError(
        'use_physical_centerline_boundary_equation must be a bool'
      )
    ####
    if not isinstance(self.consume_dimensioned_geometry_control, bool):
      raise TypeError('consume_dimensioned_geometry_control must be a bool')
    ####
    profile_options = _mapping(
      self.profile_update_options,
      'profile_update_options',
    )
    if 'handoff' in profile_options:
      raise ValueError(
        'profile_update_options cannot override the positional handoff'
      )
    ####
    exchange_options = _mapping(
      self.residual_exchange_options,
      'residual_exchange_options',
    )
    collisions = tuple(
      key
      for key in (
        'source_frontier_step',
        'target_closure',
        'reference_total_temperature_K',
      )
      if key in exchange_options
    )
    if collisions:
      raise ValueError(
        'residual_exchange_options cannot override positional controls: '
        + ', '.join(collisions)
      )
    ####
    direct_dimensioned_controls = tuple(
      key
      for key in (
        'dimensioned_geometry_control_displacements_m',
        'dimensioned_geometry_control_packet_fingerprint',
        'dimensioned_geometry_control_frame_id',
      )
      if key in exchange_options
    )
    if direct_dimensioned_controls:
      raise ValueError(
        'residual_exchange_options cannot bypass the typed dimensioned geometry '
        'contract: ' + ', '.join(direct_dimensioned_controls)
      )
    ####
    dimensioned_options = _mapping(
      self.dimensioned_geometry_control_options,
      'dimensioned_geometry_control_options',
    )
    if self.consume_dimensioned_geometry_control:
      if 'normal_momentum_scale_Pa' not in dimensioned_options:
        raise ValueError(
          'dimensioned_geometry_control_options must declare '
          'normal_momentum_scale_Pa when enabled'
        )
      ####
      reserved = tuple(
        key
        for key in ('packet', 'geometry_point_count')
        if key in dimensioned_options
      )
      if reserved:
        raise ValueError(
          'dimensioned_geometry_control_options cannot override positional controls: '
          + ', '.join(reserved)
        )
      ####
      if exchange_options.get('allow_attachment_tangent_update') is True:
        raise ValueError(
          'dimensioned geometry control requires attachment-tangent updates to remain disabled'
        )
      ####
    elif dimensioned_options:
      raise ValueError(
        'dimensioned_geometry_control_options require '
        'consume_dimensioned_geometry_control=True'
      )
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'reference_total_temperature_K', temperature)
    object.__setattr__(self, 'maximum_frame_extension_m', frame_extension)
    object.__setattr__(
      self,
      'downstream_options',
      _mapping(self.downstream_options, 'downstream_options'),
    )
    object.__setattr__(
      self,
      'two_sided_request_options',
      _mapping(self.two_sided_request_options, 'two_sided_request_options'),
    )
    object.__setattr__(self, 'profile_update_options', profile_options)
    object.__setattr__(self, 'residual_exchange_options', exchange_options)
    object.__setattr__(self, 'dimensioned_geometry_control_options', dimensioned_options)
    object.__setattr__(self, 'source', source)
  ####

  @property
  def component_tolerance(self) -> float:
    return self.source_frontier_step.normal_closure_request.component_tolerance
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FRONTIER_RESIDUAL_PRECONDITIONED_JOINT_STATE_OPERATOR_ID
      ),
      'source': self.source,
      'reference_total_temperature_K': self.reference_total_temperature_K,
      'downstream_feedback_iterations': self.downstream_feedback_iterations,
      'maximum_frame_extension_m': self.maximum_frame_extension_m,
      'component_tolerance': self.component_tolerance,
      'downstream_options': dict(self.downstream_options or {}),
      'two_sided_request_options': dict(self.two_sided_request_options or {}),
      'consume_profile_residual_update': self.consume_profile_residual_update,
      'profile_update_options': dict(self.profile_update_options or {}),
      'use_physical_centerline_boundary_equation': (
        self.use_physical_centerline_boundary_equation
      ),
      'residual_exchange_options': dict(self.residual_exchange_options or {}),
      'consume_dimensioned_geometry_control': self.consume_dimensioned_geometry_control,
      'dimensioned_geometry_control_options': dict(
        self.dimensioned_geometry_control_options or {}
      ),
      'source_closure_fingerprint': _fingerprint(self.source_closure),
      'source_frontier_step': self.source_frontier_step.as_report(),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult:
  """Evidence from one residual-preconditioned global state solve."""

  status: MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateStatus
  request: MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateRequest | None
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  source_frontier_step: MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep | None = None
  profile_update: MocReflectedDomainGlobalBoundaryStateProfileUpdateResult | None = None
  profile_update_final_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  profile_update_frontier_step: MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep | None = None
  residual_exchange_source_frontier_step: MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep | None = None
  residual_exchange: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult | None = None
  residual_exchange_audit: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit | None = None
  dimensioned_geometry_control: (
    MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult | None
  ) = None
  dimensioned_geometry_control_audit: (
    MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAudit | None
  ) = None
  residual_exchange_final_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  global_feedback: MocReflectedDomainGlobalBoundaryStateFeedbackResult | None = None
  post_exchange_frontier_step: MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep | None = None
  joint_solve: MocReflectedDomainGlobalMixedRegimeJointStateFrontierSolveResult | None = None
  joint_solve_audit: MocReflectedDomainGlobalMixedRegimeJointStateFrontierSolveAudit | None = None
  residual_exchange_lineage_verified: bool = False
  residual_update_consumed_before_global_solve: bool = False
  profile_update_lineage_verified: bool = False
  profile_update_consumed_before_frontier_exchange: bool = False
  global_feedback_lineage_verified: bool = False
  post_exchange_frontier_lineage_verified: bool = False
  joint_state_frontier_verified: bool = False
  independent_audit_verified: bool = False
  global_coupling_verified: bool = False
  canonical_free_boundary_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateStatus,
    ):
      raise TypeError('status must be a typed residual-preconditioned status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateRequest,
    ):
      raise TypeError('request must be a typed residual-preconditioned request')
    ####
    typed = (
      (
        'source_closure',
        MocReflectedDomainGlobalPhysicalClosureResult,
      ),
      (
        'source_frontier_step',
        MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep,
      ),
      ('profile_update', MocReflectedDomainGlobalBoundaryStateProfileUpdateResult),
      (
        'profile_update_final_closure',
        MocReflectedDomainGlobalPhysicalClosureResult,
      ),
      (
        'profile_update_frontier_step',
        MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep,
      ),
      (
        'residual_exchange_source_frontier_step',
        MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep,
      ),
      (
        'residual_exchange',
        MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult,
      ),
      (
        'residual_exchange_audit',
        MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit,
      ),
      (
        'dimensioned_geometry_control',
        MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult,
      ),
      (
        'dimensioned_geometry_control_audit',
        MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAudit,
      ),
      (
        'residual_exchange_final_closure',
        MocReflectedDomainGlobalPhysicalClosureResult,
      ),
      ('global_feedback', MocReflectedDomainGlobalBoundaryStateFeedbackResult),
      (
        'post_exchange_frontier_step',
        MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep,
      ),
      (
        'joint_solve',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierSolveResult,
      ),
      (
        'joint_solve_audit',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierSolveAudit,
      ),
    )
    for name, expected in typed:
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain a typed result or None')
      ####
    ####
    if (
      self.profile_update is not None
      and self.profile_update_final_closure is not None
      and self.profile_update.updated_closure is not self.profile_update_final_closure
    ):
      raise ValueError(
        'profile_update_final_closure must retain the selected profile closure'
      )
    ####
    if (
      self.profile_update_frontier_step is not None
      and self.profile_update_final_closure is not None
      and self.profile_update_frontier_step.closure
      is not self.profile_update_final_closure
    ):
      raise ValueError(
        'profile_update_frontier_step must consume the selected profile closure'
      )
    ####
    for name in (
      'residual_exchange_lineage_verified',
      'residual_update_consumed_before_global_solve',
      'profile_update_lineage_verified',
      'profile_update_consumed_before_frontier_exchange',
      'global_feedback_lineage_verified',
      'post_exchange_frontier_lineage_verified',
      'joint_state_frontier_verified',
      'independent_audit_verified',
      'global_coupling_verified',
      'canonical_free_boundary_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.global_coupling_verified or self.canonical_free_boundary_verified:
      raise ValueError(
        'residual-preconditioned result cannot claim canonical closure'
      )
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError(
        'residual-preconditioned result must remain promotion-blocked'
      )
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    profile_required = bool(
      self.request is not None and self.request.consume_profile_residual_update
    )
    profile_verified = bool(
      not profile_required
      or (
        self.profile_update is not None
        and self.profile_update.converged_research_profile_update
        and self.profile_update.independent_residual_audit_verified
        and self.profile_update_final_closure is self.profile_update.updated_closure
        and self.profile_update_frontier_step is not None
        and self.profile_update_frontier_step.closure
        is self.profile_update_final_closure
        and self.residual_exchange_source_frontier_step
        is self.profile_update_frontier_step
        and self.profile_update_lineage_verified
        and self.profile_update_consumed_before_frontier_exchange
      )
    )
    dimensioned_control_required = bool(
      self.request is not None
      and self.request.consume_dimensioned_geometry_control
    )
    dimensioned_control_verified = bool(
      not dimensioned_control_required
      or (
        self.dimensioned_geometry_control is not None
        and self.dimensioned_geometry_control.converged
        and self.dimensioned_geometry_control_audit is not None
        and self.dimensioned_geometry_control_audit.converged
      )
    )
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateStatus
      .CONVERGED_RESEARCH_RESIDUAL_PRECONDITIONED_JOINT_STATE
      and self.residual_exchange is not None
      and self.residual_exchange.converged
      and self.residual_exchange_lineage_verified
      and self.residual_update_consumed_before_global_solve
      and profile_verified
      and dimensioned_control_verified
      and self.global_feedback_lineage_verified
      and self.post_exchange_frontier_lineage_verified
      and self.joint_state_frontier_verified
      and self.independent_audit_verified
      and self.chain_promotion_blocked
      and not self.global_coupling_verified
      and not self.canonical_free_boundary_verified
      and not self.production_claim_allowed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FRONTIER_RESIDUAL_PRECONDITIONED_JOINT_STATE_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'residual_exchange_lineage_verified': self.residual_exchange_lineage_verified,
      'residual_update_consumed_before_global_solve': (
        self.residual_update_consumed_before_global_solve
      ),
      'profile_update_lineage_verified': self.profile_update_lineage_verified,
      'profile_update_consumed_before_frontier_exchange': (
        self.profile_update_consumed_before_frontier_exchange
      ),
      'global_feedback_lineage_verified': self.global_feedback_lineage_verified,
      'post_exchange_frontier_lineage_verified': (
        self.post_exchange_frontier_lineage_verified
      ),
      'joint_state_frontier_verified': self.joint_state_frontier_verified,
      'independent_audit_verified': self.independent_audit_verified,
      'global_coupling_verified': False,
      'canonical_free_boundary_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'source_closure_fingerprint': _fingerprint(self.source_closure),
      'residual_exchange_final_closure_fingerprint': _fingerprint(
        self.residual_exchange_final_closure
      ),
      'source_frontier_step': (
        None
        if self.source_frontier_step is None
        else self.source_frontier_step.as_report()
      ),
      'profile_update': (
        None if self.profile_update is None else self.profile_update.as_report()
      ),
      'profile_update_final_closure_fingerprint': _fingerprint(
        self.profile_update_final_closure
      ),
      'profile_update_frontier_step': (
        None
        if self.profile_update_frontier_step is None
        else self.profile_update_frontier_step.as_report()
      ),
      'residual_exchange_source_frontier_step': (
        None
        if self.residual_exchange_source_frontier_step is None
        else self.residual_exchange_source_frontier_step.as_report()
      ),
      'residual_exchange': (
        None if self.residual_exchange is None else self.residual_exchange.as_report()
      ),
      'residual_exchange_audit': (
        None
        if self.residual_exchange_audit is None
        else self.residual_exchange_audit.as_report()
      ),
      'dimensioned_geometry_control': (
        None
        if self.dimensioned_geometry_control is None
        else self.dimensioned_geometry_control.as_report()
      ),
      'dimensioned_geometry_control_audit': (
        None
        if self.dimensioned_geometry_control_audit is None
        else self.dimensioned_geometry_control_audit.as_report()
      ),
      'global_feedback': (
        None if self.global_feedback is None else self.global_feedback.as_report()
      ),
      'post_exchange_frontier_step': (
        None
        if self.post_exchange_frontier_step is None
        else self.post_exchange_frontier_step.as_report()
      ),
      'joint_solve': (
        None if self.joint_solve is None else self.joint_solve.as_report()
      ),
      'joint_solve_audit': (
        None
        if self.joint_solve_audit is None
        else self.joint_solve_audit.as_report()
      ),
      'request': None if self.request is None else self.request.as_report(),
      'claim_status': (
        'research-only sequential frontier residual preconditioning followed by '
        'fresh global state/frontier replay; simultaneous canonical coupling and '
        'production promotion remain open'
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAudit:
  """Independent replay audit for the sequential residual consumer."""

  status: MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult | None
  request_replayed: bool = False
  profile_update_replayed: bool = False
  profile_lineage_replayed: bool = False
  residual_exchange_source_frontier_replayed: bool = False
  residual_exchange_replayed: bool = False
  dimensioned_geometry_control_replayed: bool = False
  global_feedback_replayed: bool = False
  post_exchange_frontier_replayed: bool = False
  joint_solve_replayed: bool = False
  closure_lineage_replayed: bool = False
  independent_replay_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAuditStatus,
    ):
      raise TypeError('status must be a typed residual-preconditioned audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult,
    ):
      raise TypeError('candidate must be a typed residual-preconditioned result')
    ####
    for name in (
      'request_replayed',
      'profile_update_replayed',
      'profile_lineage_replayed',
      'residual_exchange_source_frontier_replayed',
      'residual_exchange_replayed',
      'dimensioned_geometry_control_replayed',
      'global_feedback_replayed',
      'post_exchange_frontier_replayed',
      'joint_solve_replayed',
      'closure_lineage_replayed',
      'independent_replay_verified',
      'global_coupling_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.global_coupling_verified or not self.chain_promotion_blocked:
      raise ValueError('residual-preconditioned audit must remain promotion-blocked')
    ####
    if self.production_claim_allowed:
      raise ValueError('residual-preconditioned audit cannot allow production claims')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAuditStatus
      .VERIFIED_RESEARCH_RESIDUAL_PRECONDITIONED_JOINT_STATE
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FRONTIER_RESIDUAL_PRECONDITIONED_JOINT_STATE_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'profile_update_replayed': self.profile_update_replayed,
      'profile_lineage_replayed': self.profile_lineage_replayed,
      'residual_exchange_source_frontier_replayed': (
        self.residual_exchange_source_frontier_replayed
      ),
      'residual_exchange_replayed': self.residual_exchange_replayed,
      'dimensioned_geometry_control_replayed': (
        self.dimensioned_geometry_control_replayed
      ),
      'global_feedback_replayed': self.global_feedback_replayed,
      'post_exchange_frontier_replayed': self.post_exchange_frontier_replayed,
      'joint_solve_replayed': self.joint_solve_replayed,
      'closure_lineage_replayed': self.closure_lineage_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateRequest | None = None,
  **values: Any,
) -> MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult:
  return MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult(
    status=status,
    request=request,
    message=message,
    **values,
  )
####


def _frontier_case_from_source(
  source_step: MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep,
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  case_id: str,
  reference_total_temperature_K: float,
) -> MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementCase:
  """Rebuild a frontier case without replacing any source discretization."""

  state_request = source_step.state_equation_request
  compatibility_request = source_step.compatibility_request
  free_boundary_request = source_step.free_boundary_request
  normal_request = source_step.normal_closure_request
  return MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementCase(
    case_id=case_id,
    closure=closure,
    reference_total_temperature_K=reference_total_temperature_K,
    sample_start_index=source_step.sample_start_index,
    normal_offset_m=state_request.normal_offset_m,
    offset_side=state_request.offset_side,
    invariant_tolerance=compatibility_request.invariant_tolerance,
    geometry_tolerance=compatibility_request.geometry_tolerance,
    component_tolerance=normal_request.component_tolerance,
    target_entropy_consistency_tolerance=(
      state_request.target_entropy_consistency_tolerance
    ),
    boundary_family=free_boundary_request.boundary_family,
  )
####


def _feedback_final_closure(
  feedback: MocReflectedDomainGlobalBoundaryStateFeedbackResult | None,
) -> MocReflectedDomainGlobalPhysicalClosureResult | None:
  if feedback is None or feedback.boundary_feedback_run is None:
    return None
  ####
  return feedback.boundary_feedback_run.final_closure
####


def _frontier_lineage_equivalent(
  left: MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep | None,
  right: MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep | None,
) -> bool:
  if left is None or right is None:
    return left is None and right is None
  ####
  return bool(
    _fingerprint(left.closure) == _fingerprint(right.closure)
    and left.source_closure_fingerprint == right.source_closure_fingerprint
    and left.locally_verified == right.locally_verified
    and left.sample_start_index == right.sample_start_index
    and left.frontier_sample_count == right.frontier_sample_count
    and left.state_equation_request.reference_total_temperature_K
    == right.state_equation_request.reference_total_temperature_K
    and left.state_equation_request.normal_offset_m
    == right.state_equation_request.normal_offset_m
    and left.state_equation_request.offset_side
    == right.state_equation_request.offset_side
    and left.normal_closure_request.component_tolerance
    == right.normal_closure_request.component_tolerance
  )
####


def run_reflected_domain_global_mixed_regime_frontier_residual_preconditioned_joint_state(
  request: MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateRequest,
) -> MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult:
  """Consume frontier residuals before a fresh global state/frontier solve."""

  status_type = (
    MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateStatus
  )
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateRequest,
  ):
    return _failure(
      status_type.INVALID_INPUT,
      'request must be a typed residual-preconditioned joint-state request',
    )
  ####
  source_step = request.source_frontier_step
  source_lineage = bool(source_step.closure is request.source_closure)
  if not source_lineage or not source_step.locally_verified:
    return _failure(
      status_type.LINEAGE_FAILURE,
      'source frontier step did not retain the exact locally verified closure',
      request=request,
      source_closure=request.source_closure,
      source_frontier_step=source_step,
    )
  ####
  profile_update: MocReflectedDomainGlobalBoundaryStateProfileUpdateResult | None = None
  profile_selected_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  profile_frontier = source_step
  profile_lineage = False
  profile_consumed = False
  dimensioned_geometry_control: (
    MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult | None
  ) = None
  dimensioned_geometry_control_audit: (
    MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAudit | None
  ) = None

  def profile_stage_values() -> dict[str, Any]:
    return {
      'profile_update': profile_update,
      'profile_update_final_closure': profile_selected_closure,
      'profile_update_frontier_step': (
        profile_frontier if request.consume_profile_residual_update and profile_consumed else None
      ),
      'residual_exchange_source_frontier_step': (
        profile_frontier
        if not request.consume_profile_residual_update or profile_consumed
        else None
      ),
      'profile_update_lineage_verified': profile_lineage,
      'profile_update_consumed_before_frontier_exchange': profile_consumed,
    }
  ####

  def dimensioned_stage_values() -> dict[str, Any]:
    return {
      'dimensioned_geometry_control': dimensioned_geometry_control,
      'dimensioned_geometry_control_audit': dimensioned_geometry_control_audit,
    }
  ####

  if request.consume_profile_residual_update:
    try:
      profile_feedback = run_reflected_domain_global_boundary_state_feedback(
        request.source_closure,
        reference_total_temperature_K=request.reference_total_temperature_K,
        downstream_feedback_iterations=request.downstream_feedback_iterations,
        maximum_frame_extension_m=request.maximum_frame_extension_m,
        consumer_id=(
          'moc-global-mixed-regime-frontier-residual-preconditioned-'
          'profile-update-v1'
        ),
        downstream_options=dict(request.downstream_options or {}),
        boundary_condition_options={'consume_target_geometry': True},
        two_sided_request_options=dict(request.two_sided_request_options or {}),
        use_physical_centerline_boundary_equation=(
          request.use_physical_centerline_boundary_equation
        ),
      )
    except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
      return _failure(
        status_type.PROFILE_UPDATE_FAILURE,
        f'profile-update boundary/state feedback raised: {error}',
        request=request,
        source_closure=request.source_closure,
        source_frontier_step=source_step,
        **profile_stage_values(),
      )
    ####
    profile_handoff = profile_feedback.handoff
    profile_source = _feedback_final_closure(profile_feedback)
    profile_feedback_lineage = bool(
      profile_feedback.source_closure is request.source_closure
      and profile_feedback.handoff_ready
      and (
        profile_feedback.boundary_feedback_run is not None
        and profile_feedback.boundary_feedback_run
        .physical_centerline_boundary_equation_requested
        is request.use_physical_centerline_boundary_equation
      )
      and profile_handoff is not None
      and profile_source is not None
      and profile_handoff.boundary_feedback_run.final_closure is profile_source
      and profile_handoff.state_source_closure_fingerprint == _fingerprint(profile_source)
    )
    if not profile_feedback_lineage:
      return _failure(
        status_type.PROFILE_UPDATE_FAILURE,
        'profile-update feedback did not retain a ready exact source handoff',
        request=request,
        source_closure=request.source_closure,
        source_frontier_step=source_step,
        **profile_stage_values(),
      )
    ####
    assert profile_handoff is not None
    assert profile_source is not None
    try:
      profile_update = run_reflected_domain_global_boundary_state_profile_update(
        profile_handoff,
        **dict(request.profile_update_options or {}),
      )
    except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
      return _failure(
        status_type.PROFILE_UPDATE_FAILURE,
        f'profile-update solver raised: {error}',
        request=request,
        source_closure=request.source_closure,
        source_frontier_step=source_step,
        **profile_stage_values(),
      )
    ####
    profile_selected_closure = profile_update.updated_closure
    if not (
      profile_update.converged_research_profile_update
      and profile_update.independent_residual_audit_verified
      and profile_update.handoff is profile_handoff
      and profile_update.source_closure is profile_source
      and profile_selected_closure is not None
      and profile_selected_closure is not profile_source
      and _fingerprint(profile_selected_closure) != _fingerprint(profile_source)
    ):
      return _failure(
        status_type.PROFILE_UPDATE_FAILURE,
        'profile-update did not produce a fresh independently audited closure: '
        f'{profile_update.message}',
        request=request,
        source_closure=request.source_closure,
        source_frontier_step=source_step,
        **profile_stage_values(),
      )
    ####
    assert profile_selected_closure is not None
    try:
      profile_frontier = run_reflected_domain_global_mixed_regime_shock_frontier_step(
        _frontier_case_from_source(
          source_step,
          profile_selected_closure,
          case_id=f'{source_step.case_id}-profile-preconditioned',
          reference_total_temperature_K=request.reference_total_temperature_K,
        )
      )
    except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
      return _failure(
        status_type.PROFILE_UPDATE_FAILURE,
        f'profile-update frontier rebuild raised: {error}',
        request=request,
        source_closure=request.source_closure,
        source_frontier_step=source_step,
        **profile_stage_values(),
      )
    ####
    profile_lineage = bool(
      profile_frontier.closure is profile_selected_closure
      and profile_frontier.locally_verified
      and profile_frontier.state_equation_request.reference_total_temperature_K
      == request.reference_total_temperature_K
      and profile_frontier.normal_closure_request.component_tolerance
      == request.component_tolerance
    )
    profile_consumed = profile_lineage
    if not profile_lineage:
      return _failure(
        status_type.PROFILE_UPDATE_FAILURE,
        'profile-update frontier did not consume the selected fresh closure',
        request=request,
        source_closure=request.source_closure,
        source_frontier_step=source_step,
        **profile_stage_values(),
      )
    ####
  ####
  if request.consume_dimensioned_geometry_control:
    dimensioned_source_closure = profile_selected_closure or request.source_closure
    try:
      if (
        dimensioned_source_closure.global_euler is None
        or dimensioned_source_closure.global_euler.shock_boundary is None
      ):
        raise ValueError(
          'dimensioned geometry control source closure retains no global shock boundary'
        )
      ####
      dimensioned_packet = build_reflected_domain_global_mixed_regime_frontier_residual_packet(
        profile_frontier
      )
      dimensioned_request = (
        MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractRequest(
          packet=dimensioned_packet,
          geometry_point_count=len(
            dimensioned_source_closure.global_euler.shock_boundary.shock_points_m
          ),
          **dict(request.dimensioned_geometry_control_options or {}),
        )
      )
      dimensioned_geometry_control = (
        consume_reflected_domain_global_mixed_regime_frontier_residual_equation_contract(
          dimensioned_request
        )
      )
      dimensioned_geometry_control_audit = (
        audit_reflected_domain_global_mixed_regime_frontier_residual_equation_contract(
          dimensioned_geometry_control
        )
      )
    except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
      return _failure(
        status_type.DIMENSIONED_CONTROL_FAILURE,
        f'dimensioned frontier geometry contract raised: {error}',
        request=request,
        source_closure=request.source_closure,
        source_frontier_step=source_step,
        **dimensioned_stage_values(),
        **profile_stage_values(),
      )
    ####
    if not (
      dimensioned_geometry_control.converged
      and dimensioned_geometry_control_audit.converged
    ):
      return _failure(
        status_type.DIMENSIONED_CONTROL_FAILURE,
        'dimensioned frontier geometry contract did not pass its independent '
        'frame, packet, and proposal gates',
        request=request,
        source_closure=request.source_closure,
        source_frontier_step=source_step,
        **dimensioned_stage_values(),
        **profile_stage_values(),
      )
    ####
  ####
  residual_exchange_options = dict(request.residual_exchange_options or {})
  if dimensioned_geometry_control is not None:
    residual_exchange_options.update(
      {
        'allow_attachment_tangent_update': False,
        'dimensioned_geometry_control_displacements_m': (
          dimensioned_geometry_control.normal_displacements_m
        ),
        'dimensioned_geometry_control_packet_fingerprint': (
          dimensioned_geometry_control.source_packet_fingerprint
        ),
        'dimensioned_geometry_control_frame_id': dimensioned_geometry_control.frame_id,
      }
    )
  ####
  try:
    residual_exchange = (
      run_reflected_domain_global_mixed_regime_frontier_residual_exchange(
        MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest(
          source_frontier_step=profile_frontier,
          target_closure=profile_selected_closure or request.source_closure,
          reference_total_temperature_K=request.reference_total_temperature_K,
          **residual_exchange_options,
        )
      )
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return _failure(
      status_type.RESIDUAL_EXCHANGE_FAILURE,
      f'frontier residual preconditioner raised: {error}',
      request=request,
      source_closure=request.source_closure,
      source_frontier_step=source_step,
      **dimensioned_stage_values(),
      **profile_stage_values(),
    )
  ####
  # The outer audit function replays this complete ordered chain.  The run
  # itself uses the exchange's retained local replay gates so that invoking a
  # research solve does not silently execute the full chain twice.
  residual_exchange_audit = None
  residual_final = residual_exchange.final_closure
  residual_verified = bool(
    residual_exchange.converged
    and residual_final is not None
    and residual_exchange.source_closure
    is (profile_selected_closure or request.source_closure)
  )
  if not residual_verified:
    return _failure(
      status_type.RESIDUAL_EXCHANGE_FAILURE,
      'frontier residual preconditioner did not pass its admission, replay, '
      f'or exact source lineage gates: {residual_exchange.message}',
      request=request,
      source_closure=request.source_closure,
      source_frontier_step=source_step,
      residual_exchange=residual_exchange,
      residual_exchange_audit=residual_exchange_audit,
      residual_exchange_final_closure=residual_final,
      residual_exchange_lineage_verified=False,
      **dimensioned_stage_values(),
      **profile_stage_values(),
    )
  ####
  assert residual_final is not None
  try:
    global_feedback = run_reflected_domain_global_boundary_state_feedback(
      residual_final,
      reference_total_temperature_K=request.reference_total_temperature_K,
      downstream_feedback_iterations=request.downstream_feedback_iterations,
      maximum_frame_extension_m=request.maximum_frame_extension_m,
      consumer_id=(
        'moc-global-mixed-regime-frontier-residual-preconditioned-joint-state-v1'
      ),
      downstream_options=dict(request.downstream_options or {}),
      boundary_condition_options={'consume_target_geometry': True},
      two_sided_request_options=dict(request.two_sided_request_options or {}),
      use_physical_centerline_boundary_equation=(
        request.use_physical_centerline_boundary_equation
      ),
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return _failure(
      status_type.GLOBAL_FEEDBACK_FAILURE,
      f'fresh global boundary/state feedback raised: {error}',
      request=request,
      source_closure=request.source_closure,
      source_frontier_step=source_step,
      residual_exchange=residual_exchange,
      residual_exchange_audit=residual_exchange_audit,
      residual_exchange_final_closure=residual_final,
      residual_exchange_lineage_verified=True,
      **dimensioned_stage_values(),
      **profile_stage_values(),
    )
  ####
  feedback_source = (
    None
    if global_feedback.boundary_feedback_run is None
    or not global_feedback.boundary_feedback_run.iterations
    else global_feedback.boundary_feedback_run.iterations[-1].source_closure
  )
  feedback_lineage = bool(
    global_feedback.source_closure is residual_final
    and global_feedback.boundary_feedback_run is not None
    and global_feedback.boundary_feedback_run
    .physical_centerline_boundary_equation_requested
    is request.use_physical_centerline_boundary_equation
    and feedback_source is residual_final
    and global_feedback.handoff_ready
    and global_feedback.handoff is not None
  )
  if not feedback_lineage:
    return _failure(
      status_type.GLOBAL_FEEDBACK_FAILURE,
      'fresh global feedback did not retain the residual-preconditioned '
      'closure as its exact handoff source',
      request=request,
      source_closure=request.source_closure,
      source_frontier_step=source_step,
      residual_exchange=residual_exchange,
      residual_exchange_audit=residual_exchange_audit,
      residual_exchange_final_closure=residual_final,
      global_feedback=global_feedback,
      residual_exchange_lineage_verified=True,
      **dimensioned_stage_values(),
      **profile_stage_values(),
    )
  ####
  assert global_feedback.handoff is not None
  assert feedback_source is not None
  try:
    post_frontier = run_reflected_domain_global_mixed_regime_shock_frontier_step(
      _frontier_case_from_source(
        profile_frontier,
        feedback_source,
        case_id=f'{profile_frontier.case_id}-residual-preconditioned-global',
        reference_total_temperature_K=request.reference_total_temperature_K,
      )
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return _failure(
      status_type.FRONTIER_REBUILD_FAILURE,
      f'post-preconditioner physical frontier rebuild raised: {error}',
      request=request,
      source_closure=request.source_closure,
      source_frontier_step=source_step,
      residual_exchange=residual_exchange,
      residual_exchange_audit=residual_exchange_audit,
      residual_exchange_final_closure=residual_final,
      global_feedback=global_feedback,
      residual_exchange_lineage_verified=True,
      global_feedback_lineage_verified=True,
      **profile_stage_values(),
    )
  ####
  post_frontier_lineage = bool(
    post_frontier.closure is feedback_source
    and post_frontier.locally_verified
    and post_frontier.state_equation_request.reference_total_temperature_K
    == request.reference_total_temperature_K
    and post_frontier.normal_closure_request.component_tolerance
    == request.component_tolerance
  )
  if not post_frontier_lineage:
    return _failure(
      status_type.FRONTIER_REBUILD_FAILURE,
      'post-preconditioner frontier did not retain the exact global handoff '
      'source and source frontier tolerances',
      request=request,
      source_closure=request.source_closure,
      source_frontier_step=source_step,
      residual_exchange=residual_exchange,
      residual_exchange_audit=residual_exchange_audit,
      residual_exchange_final_closure=residual_final,
      global_feedback=global_feedback,
      post_exchange_frontier_step=post_frontier,
      residual_exchange_lineage_verified=True,
      global_feedback_lineage_verified=True,
      post_exchange_frontier_lineage_verified=False,
      **dimensioned_stage_values(),
      **profile_stage_values(),
    )
  ####
  try:
    joint_solve = run_reflected_domain_global_mixed_regime_joint_state_frontier_solve(
      MocReflectedDomainGlobalMixedRegimeJointStateFrontierSolveRequest(
        handoff=global_feedback.handoff,
        source_frontier_step=post_frontier,
        reference_total_temperature_K=request.reference_total_temperature_K,
        component_tolerance=request.component_tolerance,
        # After a profile correction the full and tenth-size steps can
        # each increase tangential momentum. Test the half step under
        # the same four-channel audit before damping further.
        geometry_response_scales=(
          (1., .5, .1) if request.consume_profile_residual_update else None
        ),
      )
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return _failure(
      status_type.JOINT_SOLVE_FAILURE,
      f'post-preconditioner joint state/frontier solve raised: {error}',
      request=request,
      source_closure=request.source_closure,
      source_frontier_step=source_step,
      residual_exchange=residual_exchange,
      residual_exchange_audit=residual_exchange_audit,
      residual_exchange_final_closure=residual_final,
      global_feedback=global_feedback,
      post_exchange_frontier_step=post_frontier,
      residual_exchange_lineage_verified=True,
      residual_update_consumed_before_global_solve=True,
      global_feedback_lineage_verified=True,
      post_exchange_frontier_lineage_verified=True,
      **dimensioned_stage_values(),
      **profile_stage_values(),
    )
  ####
  # As above, the public audit entry point replays the full sequence.  The
  # nested joint result already retains its independent residual audit.
  joint_solve_audit = None
  joint_verified = bool(
    joint_solve.converged
    and joint_solve.source_frontier_step is post_frontier
    and joint_solve.joint_state_solve is not None
  )
  independent = bool(
    residual_exchange.independent_audit_verified
    and (
      not request.consume_dimensioned_geometry_control
      or (
        dimensioned_geometry_control is not None
        and dimensioned_geometry_control.converged
        and dimensioned_geometry_control_audit is not None
        and dimensioned_geometry_control_audit.converged
      )
    )
    and (
      not request.consume_profile_residual_update
      or (
        profile_update is not None
        and profile_update.converged_research_profile_update
        and profile_update.independent_residual_audit_verified
        and profile_lineage
        and profile_consumed
      )
    )
    and global_feedback.independent_residual_audit_verified
    and joint_solve.independent_audit_verified
  )
  status = (
    status_type.CONVERGED_RESEARCH_RESIDUAL_PRECONDITIONED_JOINT_STATE
    if joint_verified and independent
    else status_type.JOINT_SOLVE_FAILURE
  )
  return MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult(
    status=status,
    request=request,
    source_closure=request.source_closure,
    source_frontier_step=source_step,
    profile_update=profile_update,
    profile_update_final_closure=profile_selected_closure,
    profile_update_frontier_step=(
      profile_frontier
      if request.consume_profile_residual_update and profile_consumed
      else None
    ),
    residual_exchange_source_frontier_step=profile_frontier,
    residual_exchange=residual_exchange,
    residual_exchange_audit=residual_exchange_audit,
    dimensioned_geometry_control=dimensioned_geometry_control,
    dimensioned_geometry_control_audit=dimensioned_geometry_control_audit,
    residual_exchange_final_closure=residual_final,
    global_feedback=global_feedback,
    post_exchange_frontier_step=post_frontier,
    joint_solve=joint_solve,
    joint_solve_audit=joint_solve_audit,
    residual_exchange_lineage_verified=True,
    residual_update_consumed_before_global_solve=True,
    profile_update_lineage_verified=profile_lineage,
    profile_update_consumed_before_frontier_exchange=profile_consumed,
    global_feedback_lineage_verified=True,
    post_exchange_frontier_lineage_verified=True,
    joint_state_frontier_verified=joint_verified,
    independent_audit_verified=independent,
    global_coupling_verified=False,
    canonical_free_boundary_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=(
      'frontier residuals were consumed before fresh global boundary/state '
      'feedback; the rebuilt frontier and joint global state solve were '
      'independently replayed, while simultaneous canonical coupling remains '
      'open'
      if status is status_type.CONVERGED_RESEARCH_RESIDUAL_PRECONDITIONED_JOINT_STATE
      else 'post-preconditioner joint state/frontier solve did not pass all '
      'research replay gates'
    ),
  )
####


def audit_reflected_domain_global_mixed_regime_frontier_residual_preconditioned_joint_state(
  result: MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult,
) -> MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAudit:
  """Replay the complete ordered residual-to-global solver chain."""

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAuditStatus
  )
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      message='result must be a typed residual-preconditioned result',
    )
  ####
  if result.request is None:
    return MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      message='residual-preconditioned replay requires the retained request',
    )
  ####
  try:
    replay = (
      run_reflected_domain_global_mixed_regime_frontier_residual_preconditioned_joint_state(
        result.request
      )
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      message=f'residual-preconditioned replay raised: {error}',
    )
  ####
  request_replayed = replay.request is result.request
  profile_update_replayed = bool(
    (
      not result.request.consume_profile_residual_update
      and replay.profile_update is None
      and result.profile_update is None
    )
    or (
      replay.profile_update is not None
      and result.profile_update is not None
      and replay.profile_update.status is result.profile_update.status
      and replay.profile_update.selected_trial_index
      == result.profile_update.selected_trial_index
      and replay.profile_update.candidate_compression_envelope_skews
      == result.profile_update.candidate_compression_envelope_skews
      and _fingerprint(replay.profile_update.source_closure)
      == _fingerprint(result.profile_update.source_closure)
      and _fingerprint(replay.profile_update.updated_closure)
      == _fingerprint(result.profile_update.updated_closure)
      and replay.profile_update.converged_research_profile_update
      == result.profile_update.converged_research_profile_update
    )
  )
  profile_lineage_replayed = bool(
    (
      not result.request.consume_profile_residual_update
      and replay.profile_update_final_closure is None
      and result.profile_update_final_closure is None
      and replay.profile_update_frontier_step is None
      and result.profile_update_frontier_step is None
      and not replay.profile_update_lineage_verified
      and not result.profile_update_lineage_verified
      and not replay.profile_update_consumed_before_frontier_exchange
      and not result.profile_update_consumed_before_frontier_exchange
    )
    or (
      result.request.consume_profile_residual_update
      and profile_update_replayed
      and _fingerprint(replay.profile_update_final_closure)
      == _fingerprint(result.profile_update_final_closure)
      and _frontier_lineage_equivalent(
        replay.profile_update_frontier_step,
        result.profile_update_frontier_step,
      )
      and replay.profile_update_lineage_verified
      == result.profile_update_lineage_verified
      and replay.profile_update_consumed_before_frontier_exchange
      == result.profile_update_consumed_before_frontier_exchange
    )
  )
  residual_exchange_source_frontier_replayed = _frontier_lineage_equivalent(
    replay.residual_exchange_source_frontier_step,
    result.residual_exchange_source_frontier_step,
  )
  residual_exchange_replayed = bool(
    replay.residual_exchange is not None
    and result.residual_exchange is not None
    and replay.residual_exchange.status is result.residual_exchange.status
    and replay.residual_exchange.source_packet is not None
    and result.residual_exchange.source_packet is not None
    and replay.residual_exchange.source_packet.fingerprint
    == result.residual_exchange.source_packet.fingerprint
    and replay.residual_exchange.final_packet is not None
    and result.residual_exchange.final_packet is not None
    and replay.residual_exchange.final_packet.fingerprint
    == result.residual_exchange.final_packet.fingerprint
    and _fingerprint(replay.residual_exchange.final_closure)
    == _fingerprint(result.residual_exchange.final_closure)
  )
  dimensioned_geometry_control_replayed = bool(
    (
      not result.request.consume_dimensioned_geometry_control
      and replay.dimensioned_geometry_control is None
      and result.dimensioned_geometry_control is None
      and replay.dimensioned_geometry_control_audit is None
      and result.dimensioned_geometry_control_audit is None
    )
    or (
      result.request.consume_dimensioned_geometry_control
      and replay.dimensioned_geometry_control is not None
      and result.dimensioned_geometry_control is not None
      and replay.dimensioned_geometry_control.fingerprint
      == result.dimensioned_geometry_control.fingerprint
      and replay.dimensioned_geometry_control.source_packet_fingerprint
      == result.dimensioned_geometry_control.source_packet_fingerprint
      and replay.dimensioned_geometry_control.normal_displacements_m
      == result.dimensioned_geometry_control.normal_displacements_m
      and replay.dimensioned_geometry_control.frame_id
      == result.dimensioned_geometry_control.frame_id
      and replay.dimensioned_geometry_control_audit is not None
      and result.dimensioned_geometry_control_audit is not None
      and replay.dimensioned_geometry_control_audit.status
      is result.dimensioned_geometry_control_audit.status
      and replay.dimensioned_geometry_control_audit.converged
      == result.dimensioned_geometry_control_audit.converged
    )
  )
  global_feedback_replayed = bool(
    replay.global_feedback is not None
    and result.global_feedback is not None
    and replay.global_feedback.status is result.global_feedback.status
    and _fingerprint(replay.global_feedback.source_closure)
    == _fingerprint(result.global_feedback.source_closure)
    and _fingerprint(_feedback_final_closure(replay.global_feedback))
    == _fingerprint(_feedback_final_closure(result.global_feedback))
    and replay.global_feedback.handoff_ready
    == result.global_feedback.handoff_ready
    and replay.global_feedback.handoff is not None
    and result.global_feedback.handoff is not None
    and replay.global_feedback.handoff.state_source_closure_fingerprint
    == result.global_feedback.handoff.state_source_closure_fingerprint
  )
  post_frontier_replayed = bool(
    replay.post_exchange_frontier_step is not None
    and result.post_exchange_frontier_step is not None
    and _fingerprint(replay.post_exchange_frontier_step.closure)
    == _fingerprint(result.post_exchange_frontier_step.closure)
    and replay.post_exchange_frontier_step.locally_verified
    == result.post_exchange_frontier_step.locally_verified
    and replay.post_exchange_frontier_step.frontier_sample_count
    == result.post_exchange_frontier_step.frontier_sample_count
    and replay.post_exchange_frontier_step.state_equation_request.normal_offset_m
    == result.post_exchange_frontier_step.state_equation_request.normal_offset_m
    and replay.post_exchange_frontier_step.state_equation_request.offset_side
    == result.post_exchange_frontier_step.state_equation_request.offset_side
    and replay.post_exchange_frontier_step.normal_closure_request.component_tolerance
    == result.post_exchange_frontier_step.normal_closure_request.component_tolerance
  )
  joint_solve_replayed = bool(
    replay.joint_solve is not None
    and result.joint_solve is not None
    and replay.joint_solve.status is result.joint_solve.status
    and replay.joint_solve.request is not None
    and result.joint_solve.request is not None
    and replay.joint_solve.request.geometry_response_scales == result.joint_solve.request.geometry_response_scales
    and _joint_solve_replay_matches(
      replay.joint_solve.joint_state_solve,
      result.joint_solve.joint_state_solve,
    )
    and replay.joint_solve.frontier_resolution_consumed
    == result.joint_solve.frontier_resolution_consumed
  )
  closure_lineage = bool(
    _fingerprint(replay.source_closure) == _fingerprint(result.source_closure)
    and _fingerprint(replay.residual_exchange_final_closure)
    == _fingerprint(result.residual_exchange_final_closure)
    and _fingerprint(replay.profile_update_final_closure)
    == _fingerprint(result.profile_update_final_closure)
    and replay.profile_update_lineage_verified
    == result.profile_update_lineage_verified
    and replay.profile_update_consumed_before_frontier_exchange
    == result.profile_update_consumed_before_frontier_exchange
    and replay.residual_update_consumed_before_global_solve
    == result.residual_update_consumed_before_global_solve
    and replay.post_exchange_frontier_lineage_verified
    == result.post_exchange_frontier_lineage_verified
  )
  independent = bool(
    request_replayed
    and residual_exchange_replayed
    and dimensioned_geometry_control_replayed
    and global_feedback_replayed
    and post_frontier_replayed
    and joint_solve_replayed
    and profile_update_replayed
    and profile_lineage_replayed
    and residual_exchange_source_frontier_replayed
    and closure_lineage
    and replay.converged
    and replay.chain_promotion_blocked
    and not replay.production_claim_allowed
  )
  return MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAudit(
    status=(
      audit_status.VERIFIED_RESEARCH_RESIDUAL_PRECONDITIONED_JOINT_STATE
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    request_replayed=request_replayed,
    profile_update_replayed=profile_update_replayed,
    profile_lineage_replayed=profile_lineage_replayed,
    residual_exchange_source_frontier_replayed=(
      residual_exchange_source_frontier_replayed
    ),
    residual_exchange_replayed=residual_exchange_replayed,
    dimensioned_geometry_control_replayed=dimensioned_geometry_control_replayed,
    global_feedback_replayed=global_feedback_replayed,
    post_exchange_frontier_replayed=post_frontier_replayed,
    joint_solve_replayed=joint_solve_replayed,
    closure_lineage_replayed=closure_lineage,
    independent_replay_verified=independent,
    global_coupling_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=(
      'independent replay reproduced the residual packet, pre-solve ordering, '
      'global handoff, rebuilt frontier, joint solve, and claim ceiling'
      if independent
      else 'independent replay did not reproduce the complete ordered chain'
    ),
  )
####
