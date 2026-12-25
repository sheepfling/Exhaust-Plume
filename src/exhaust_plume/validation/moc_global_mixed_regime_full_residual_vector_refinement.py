"""Disjoint case/resolution coverage for full physical residual-vector closure.

The full-vector closure is a bounded research line search.  This module keeps
its evidence honest across independent source closures and increasing exact
shock resolutions: every case is solved afresh, every nested replay is
retained, and a norm-only or geometry-only improvement does not satisfy the
strict component-wise gate.

The result is deliberately below canonical/global and production claim
ceilings.  It is a validation harness for the next solver seam, not a way to
promote the current geometry-plus-state response into the canonical model.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Any

from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.validation.moc_global_mixed_regime_full_residual_vector_closure import (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS,
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS,
  MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAudit,
  MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
  MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult,
  audit_reflected_domain_global_mixed_regime_full_residual_vector_closure,
  run_reflected_domain_global_mixed_regime_full_residual_vector_closure,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_REFINEMENT_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStatus',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementCase',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStep',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementMeasurement',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAudit',
  'run_reflected_domain_global_mixed_regime_full_residual_vector_refinement',
  'audit_reflected_domain_global_mixed_regime_full_residual_vector_refinement',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_REFINEMENT_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-full-residual-vector-refinement-v1'
)


class MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStatus(
  str,
  Enum,
):
  """Typed outcomes of disjoint full-vector coverage."""

  CONVERGED_CROSS_CASE_RESEARCH_REFINEMENT = (
    'converged-cross-case-research-full-residual-vector-refinement'
  )
  COMPLETED_RESEARCH_REFINEMENT_WITH_OPEN_GATE = (
    'completed-research-full-residual-vector-refinement-with-open-gate'
  )
  INVALID_INPUT = 'invalid_input'
  CASE_BINDING_FAILURE = (
    'full-residual-vector-refinement-case-binding-failure'
  )
  POLICY_FAILURE = 'full-residual-vector-refinement-policy-failure'
  SOLVE_FAILURE = 'full-residual-vector-refinement-solve-failure'
####


class MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of independent full-vector refinement replay."""

  VERIFIED_CROSS_CASE_RESEARCH_REFINEMENT = (
    'verified-cross-case-research-full-residual-vector-refinement'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'full-residual-vector-refinement-replay-failure'
  LINEAGE_FAILURE = 'full-residual-vector-refinement-lineage-failure'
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


def _source_resolution(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
) -> int:
  if closure.global_remesh is None:
    raise ValueError('source closure retains no global remesh')
  ####
  selected = closure.global_remesh.selected_attempt
  if selected is None or selected.first_cell_result.selected_physical_field is None:
    raise ValueError('source closure retains no selected physical field')
  ####
  return int(selected.first_cell_result.selected_physical_field.sample_count)
####


def _policy_report(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
) -> dict[str, Any]:
  report = dict(request.as_report())
  report.pop('source_closure_fingerprint', None)
  return report
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementCase:
  """One named full-vector source closure and exact resolution."""

  case_id: str
  regime: str
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest
  resolution_sample_count: int

  def __post_init__(self) -> None:
    case_id = str(self.case_id)
    regime = str(self.regime)
    if not case_id or not regime:
      raise ValueError('case_id and regime must be non-empty')
    ####
    if not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
    ):
      raise TypeError('request must be a typed full-vector closure request')
    ####
    if (
      isinstance(self.resolution_sample_count, bool)
      or not isinstance(self.resolution_sample_count, int)
      or self.resolution_sample_count < 3
    ):
      raise ValueError('resolution_sample_count must be an integer >= 3')
    ####
    source_resolution = _source_resolution(self.request.source_closure)
    if source_resolution != self.resolution_sample_count:
      raise ValueError(
        'resolution_sample_count must match the source closure selected '
        f'physical field ({source_resolution})'
      )
    ####
    object.__setattr__(self, 'case_id', case_id)
    object.__setattr__(self, 'regime', regime)
  ####

  @property
  def source_closure(self) -> MocReflectedDomainGlobalPhysicalClosureResult:
    return self.request.source_closure
  ####

  @property
  def source_closure_fingerprint(self) -> str:
    fingerprint = _fingerprint(self.source_closure)
    assert fingerprint is not None
    return fingerprint
  ####

  @property
  def policy_identity(self) -> dict[str, Any]:
    return _policy_report(self.request)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_REFINEMENT_OPERATOR_ID
      ),
      'case_id': self.case_id,
      'regime': self.regime,
      'resolution_sample_count': self.resolution_sample_count,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'policy_identity': self.policy_identity,
      'request': self.request.as_report(),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStep:
  """One fresh full-vector solve and its independent replay audit."""

  case: MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementCase
  result: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult
  audit: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAudit
  source_lineage_verified: bool = False
  fresh_candidate_verified: bool = False
  strict_componentwise_descent_verified: bool = False
  physical_channel_contract_verified: bool = False
  independent_audit_verified: bool = False
  fidelity_isolation_verified: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.case,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementCase,
    ):
      raise TypeError('case must be a typed full-vector refinement case')
    ####
    if not isinstance(
      self.result,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult,
    ):
      raise TypeError('result must be a typed full-vector closure result')
    ####
    if not isinstance(
      self.audit,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAudit,
    ):
      raise TypeError('audit must be a typed full-vector closure audit')
    ####
    for name in (
      'source_lineage_verified',
      'fresh_candidate_verified',
      'strict_componentwise_descent_verified',
      'physical_channel_contract_verified',
      'independent_audit_verified',
      'fidelity_isolation_verified',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def local_research_verified(self) -> bool:
    return bool(
      self.source_lineage_verified
      and self.fresh_candidate_verified
      and self.strict_componentwise_descent_verified
      and self.physical_channel_contract_verified
      and self.independent_audit_verified
      and self.fidelity_isolation_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'case': self.case.as_report(),
      'result': self.result.as_report(),
      'audit': self.audit.as_report(),
      'source_lineage_verified': self.source_lineage_verified,
      'fresh_candidate_verified': self.fresh_candidate_verified,
      'strict_componentwise_descent_verified': (
        self.strict_componentwise_descent_verified
      ),
      'physical_channel_contract_verified': (
        self.physical_channel_contract_verified
      ),
      'independent_audit_verified': self.independent_audit_verified,
      'fidelity_isolation_verified': self.fidelity_isolation_verified,
      'local_research_verified': self.local_research_verified,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementMeasurement:
  """Disjoint full-vector evidence below canonical and production ceilings."""

  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStatus
  steps: tuple[
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStep,
    ...,
  ] = ()
  case_ids: tuple[str, ...] = ()
  regime_ids: tuple[str, ...] = ()
  resolution_sample_counts: tuple[int, ...] = ()
  source_closure_fingerprints: tuple[str, ...] = ()
  policy_identity: dict[str, Any] | None = None
  distinct_case_ids_verified: bool = False
  distinct_source_closures_verified: bool = False
  resolution_order_verified: bool = False
  policy_consistency_verified: bool = False
  source_lineage_verified: bool = False
  fresh_candidates_verified: bool = False
  strict_componentwise_descent_verified: bool = False
  physical_channel_contract_verified: bool = False
  independent_audits_verified: bool = False
  fidelity_isolation_verified: bool = False
  external_validation_required: bool = True
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStatus,
    ):
      raise TypeError('status must be a typed full-vector refinement status')
    ####
    steps = tuple(self.steps)
    if any(
      not isinstance(
        step,
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStep,
      )
      for step in steps
    ):
      raise TypeError('steps must contain typed full-vector refinement steps')
    ####
    actual_case_ids = tuple(step.case.case_id for step in steps)
    actual_regimes = tuple(step.case.regime for step in steps)
    actual_resolutions = tuple(
      step.case.resolution_sample_count for step in steps
    )
    actual_fingerprints = tuple(
      step.case.source_closure_fingerprint for step in steps
    )
    if self.case_ids and tuple(self.case_ids) != actual_case_ids:
      raise ValueError('case_ids must match retained refinement steps')
    ####
    if self.regime_ids and tuple(self.regime_ids) != actual_regimes:
      raise ValueError('regime_ids must match retained refinement steps')
    ####
    if self.resolution_sample_counts and tuple(self.resolution_sample_counts) != actual_resolutions:
      raise ValueError(
        'resolution_sample_counts must match retained refinement steps'
      )
    ####
    if self.source_closure_fingerprints and tuple(self.source_closure_fingerprints) != actual_fingerprints:
      raise ValueError(
        'source_closure_fingerprints must match retained refinement steps'
      )
    ####
    for name in (
      'distinct_case_ids_verified',
      'distinct_source_closures_verified',
      'resolution_order_verified',
      'policy_consistency_verified',
      'source_lineage_verified',
      'fresh_candidates_verified',
      'strict_componentwise_descent_verified',
      'physical_channel_contract_verified',
      'independent_audits_verified',
      'fidelity_isolation_verified',
      'external_validation_required',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('full-vector refinement must remain promotion-blocked')
    ####
    object.__setattr__(self, 'steps', steps)
    object.__setattr__(self, 'case_ids', actual_case_ids)
    object.__setattr__(self, 'regime_ids', actual_regimes)
    object.__setattr__(self, 'resolution_sample_counts', actual_resolutions)
    object.__setattr__(self, 'source_closure_fingerprints', actual_fingerprints)
    object.__setattr__(
      self,
      'policy_identity',
      None if self.policy_identity is None else dict(self.policy_identity),
    )
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStatus
      .CONVERGED_CROSS_CASE_RESEARCH_REFINEMENT
      and len(self.steps) >= 2
      and self.distinct_case_ids_verified
      and self.distinct_source_closures_verified
      and self.resolution_order_verified
      and self.policy_consistency_verified
      and self.source_lineage_verified
      and self.fresh_candidates_verified
      and self.strict_componentwise_descent_verified
      and self.physical_channel_contract_verified
      and self.independent_audits_verified
      and self.fidelity_isolation_verified
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_REFINEMENT_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'case_ids': self.case_ids,
      'regime_ids': self.regime_ids,
      'resolution_sample_counts': self.resolution_sample_counts,
      'source_closure_fingerprints': self.source_closure_fingerprints,
      'policy_identity': self.policy_identity,
      'checks': {
        'distinct_case_ids_verified': self.distinct_case_ids_verified,
        'distinct_source_closures_verified': self.distinct_source_closures_verified,
        'resolution_order_verified': self.resolution_order_verified,
        'policy_consistency_verified': self.policy_consistency_verified,
        'source_lineage_verified': self.source_lineage_verified,
        'fresh_candidates_verified': self.fresh_candidates_verified,
        'strict_componentwise_descent_verified': (
          self.strict_componentwise_descent_verified
        ),
        'physical_channel_contract_verified': (
          self.physical_channel_contract_verified
        ),
        'independent_audits_verified': self.independent_audits_verified,
        'fidelity_isolation_verified': self.fidelity_isolation_verified,
        'external_validation_required': True,
        'chain_promotion_blocked': True,
        'production_claim_allowed': False,
      },
      'steps': tuple(step.as_report() for step in self.steps),
      'claim_status': (
        'research-only disjoint complete residual-vector evidence; canonical '
        'global/free-boundary closure, shock-cell acceptance, Signature/FPA '
        'promotion, external validation, and release remain open'
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAudit:
  """Independent replay audit for the disjoint full-vector harness."""

  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAuditStatus
  candidate: (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementMeasurement
    | None
  )
  request_replayed: bool = False
  steps_replayed: bool = False
  lineage_replayed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAuditStatus,
    ):
      raise TypeError('status must be a typed full-vector refinement audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementMeasurement,
    ):
      raise TypeError('candidate must be a typed full-vector measurement')
    ####
    for name in (
      'request_replayed',
      'steps_replayed',
      'lineage_replayed',
      'independent_replay_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('full-vector refinement audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAuditStatus
      .VERIFIED_CROSS_CASE_RESEARCH_REFINEMENT
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_REFINEMENT_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'steps_replayed': self.steps_replayed,
      'lineage_replayed': self.lineage_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': (
        None if self.candidate is None else self.candidate.as_report()
      ),
      'message': self.message,
    }
  ####
####


def _measurement(
  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStatus,
  message: str,
  *,
  steps: Sequence[
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStep
  ] = (),
  policy_identity: dict[str, Any] | None = None,
  **flags: bool,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementMeasurement:
  retained = tuple(steps)
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementMeasurement(
    status=status,
    steps=retained,
    case_ids=tuple(step.case.case_id for step in retained),
    regime_ids=tuple(step.case.regime for step in retained),
    resolution_sample_counts=tuple(
      step.case.resolution_sample_count for step in retained
    ),
    source_closure_fingerprints=tuple(
      step.case.source_closure_fingerprint for step in retained
    ),
    policy_identity=policy_identity,
    **flags,
    message=message,
  )
####


def _step_from_result(
  case: MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementCase,
  result: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult,
  audit: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAudit,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStep:
  source_lineage = bool(
    result.request is case.request
    and result.source_closure is case.source_closure
    and _fingerprint(result.source_closure) == case.source_closure_fingerprint
  )
  fresh_candidate = bool(
    result.iterations
    and all(
      item.candidate_closure is not None
      and _fingerprint(item.candidate_closure) != case.source_closure_fingerprint
      and item.candidate_closure is not item.source_closure
      and item.candidate_residual_vector
      for item in result.iterations
    )
  )
  strict_componentwise = bool(
    result.iterations
    and all(
      item.admitted
      and item.full_vector_componentwise_non_worsening
      and item.full_vector_strict_descent
      for item in result.iterations
    )
  )
  expected_channels = (
    MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS
    if case.request.use_physical_centerline_boundary_equation
    else MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS
  )
  physical_channels = bool(
    result.iterations
    and all(
      item.full_residual_vector_control is not None
      and item.full_residual_vector_control.channel_names == expected_channels
      for item in result.iterations
    )
    and result.as_report()['full_vector_channels'] == expected_channels
  )
  independent = bool(
    result.independent_audit_verified
    and audit.converged
  )
  fidelity = bool(
    result.chain_promotion_blocked
    and not result.production_claim_allowed
    and not result.global_coupling_verified
    and not result.canonical_free_boundary_verified
  )
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStep(
    case=case,
    result=result,
    audit=audit,
    source_lineage_verified=source_lineage,
    fresh_candidate_verified=fresh_candidate,
    strict_componentwise_descent_verified=strict_componentwise,
    physical_channel_contract_verified=physical_channels,
    independent_audit_verified=independent,
    fidelity_isolation_verified=fidelity,
    message=(
      'fresh full-vector case passed source lineage, physical-channel, '
      'independent replay, and strict component-wise descent gates'
      if (
        source_lineage
        and fresh_candidate
        and strict_componentwise
        and physical_channels
        and independent
        and fidelity
      )
      else 'case retained typed full-vector evidence with one or more open gates'
    ),
  )
####


def _validate_cases(
  cases: Sequence[
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementCase
  ],
) -> tuple[
  tuple[MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementCase, ...]
  | None,
  str | None,
  dict[str, Any] | None,
]:
  try:
    retained = tuple(cases)
  except TypeError:
    return None, 'cases must be an iterable of typed full-vector cases', None
  ####
  if len(retained) < 2:
    return None, 'full-vector refinement requires at least two cases', None
  ####
  if any(
    not isinstance(
      case,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementCase,
    )
    for case in retained
  ):
    return None, 'cases must contain typed full-vector refinement cases', None
  ####
  case_ids = tuple(case.case_id for case in retained)
  fingerprints = tuple(case.source_closure_fingerprint for case in retained)
  resolutions = tuple(case.resolution_sample_count for case in retained)
  if len(set(case_ids)) != len(case_ids):
    return None, 'full-vector refinement requires distinct case IDs', None
  ####
  if len(set(fingerprints)) != len(fingerprints):
    return None, 'full-vector refinement requires distinct source closures', None
  ####
  if any(right <= left for left, right in zip(resolutions, resolutions[1:])):
    return None, 'full-vector resolutions must be strictly increasing', None
  ####
  policy = retained[0].policy_identity
  if any(case.policy_identity != policy for case in retained[1:]):
    return None, 'full-vector refinement cases must share one solver policy', None
  ####
  return retained, None, policy
####


def run_reflected_domain_global_mixed_regime_full_residual_vector_refinement(
  cases: Sequence[
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementCase
  ],
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementMeasurement:
  """Run fresh full-vector closure and replay audits on every case."""

  status_type = (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStatus
  )
  retained, error, policy = _validate_cases(cases)
  if retained is None:
    return _measurement(status_type.INVALID_INPUT, error or 'invalid cases')
  ####
  steps: list[
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementStep
  ] = []
  for case in retained:
    try:
      result = run_reflected_domain_global_mixed_regime_full_residual_vector_closure(
        case.request
      )
      audit = audit_reflected_domain_global_mixed_regime_full_residual_vector_closure(
        result
      )
      steps.append(_step_from_result(case, result, audit))
    except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as exc:
      return _measurement(
        status_type.SOLVE_FAILURE,
        f'full-vector refinement case {case.case_id} raised: {exc}',
        steps=steps,
        policy_identity=policy,
      )
    ####
  ####
  resolved_steps = tuple(steps)
  resolution_counts = tuple(
    step.case.resolution_sample_count for step in resolved_steps
  )
  local_flags = {
    'distinct_case_ids_verified': len({step.case.case_id for step in resolved_steps})
    == len(resolved_steps),
    'distinct_source_closures_verified': len({step.case.source_closure_fingerprint for step in resolved_steps})
    == len(resolved_steps),
    'resolution_order_verified': all(
      right > left
      for left, right in zip(
        resolution_counts,
        resolution_counts[1:],
      )
    ),
    'policy_consistency_verified': all(
      step.case.policy_identity == policy for step in resolved_steps
    ),
    'source_lineage_verified': all(
      step.source_lineage_verified for step in resolved_steps
    ),
    'fresh_candidates_verified': all(
      step.fresh_candidate_verified for step in resolved_steps
    ),
    'strict_componentwise_descent_verified': all(
      step.strict_componentwise_descent_verified for step in resolved_steps
    ),
    'physical_channel_contract_verified': all(
      step.physical_channel_contract_verified for step in resolved_steps
    ),
    'independent_audits_verified': all(
      step.independent_audit_verified for step in resolved_steps
    ),
    'fidelity_isolation_verified': all(
      step.fidelity_isolation_verified for step in resolved_steps
    ),
  }
  converged = bool(all(local_flags.values()))
  return _measurement(
    status_type.CONVERGED_CROSS_CASE_RESEARCH_REFINEMENT
    if converged
    else status_type.COMPLETED_RESEARCH_REFINEMENT_WITH_OPEN_GATE,
    (
      'disjoint full-vector cases passed fresh physical closure, strict '
      'component-wise descent, resolution, and replay gates; canonical '
      'closure and production promotion remain open'
      if converged
      else 'full-vector cases retained typed evidence, but one or more '
      'strict cross-case gates remain open'
    ),
    steps=resolved_steps,
    policy_identity=policy,
    **local_flags,
  )
####


def audit_reflected_domain_global_mixed_regime_full_residual_vector_refinement(
  result: MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementMeasurement,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAudit:
  """Replay every case and compare the complete disjoint measurement."""

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAuditStatus
  )
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementMeasurement,
  ):
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      message='result must be a typed full-vector refinement measurement',
    )
  ####
  try:
    replay = run_reflected_domain_global_mixed_regime_full_residual_vector_refinement(
      tuple(step.case for step in result.steps)
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as exc:
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      message=f'full-vector refinement replay raised: {exc}',
    )
  ####
  request_replayed = bool(
    replay.case_ids == result.case_ids
    and replay.regime_ids == result.regime_ids
    and replay.resolution_sample_counts == result.resolution_sample_counts
    and replay.source_closure_fingerprints == result.source_closure_fingerprints
    and replay.policy_identity == result.policy_identity
  )
  steps_replayed = bool(
    len(replay.steps) == len(result.steps)
    and tuple(step.result.as_report() for step in replay.steps)
    == tuple(step.result.as_report() for step in result.steps)
    and tuple(step.audit.as_report() for step in replay.steps)
    == tuple(step.audit.as_report() for step in result.steps)
  )
  lineage_replayed = bool(
    len(replay.steps) == len(result.steps)
    and all(
      replay_step.case.source_closure_fingerprint
      == result_step.case.source_closure_fingerprint
      and _fingerprint(replay_step.result.final_closure)
      == _fingerprint(result_step.result.final_closure)
      for replay_step, result_step in zip(
        replay.steps,
        result.steps,
        strict=True,
      )
    )
  )
  independent = bool(
    request_replayed
    and steps_replayed
    and lineage_replayed
    and replay.status is result.status
    and replay.chain_promotion_blocked
    and not replay.production_claim_allowed
  )
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorRefinementAudit(
    status=(
      audit_status.VERIFIED_CROSS_CASE_RESEARCH_REFINEMENT
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    request_replayed=request_replayed,
    steps_replayed=steps_replayed,
    lineage_replayed=lineage_replayed,
    independent_replay_verified=independent,
    message=(
      'independent replay reproduced every disjoint full-vector case and '
      'nested closure audit'
      if independent
      else 'independent replay did not reproduce the full-vector refinement'
    ),
  )
####
