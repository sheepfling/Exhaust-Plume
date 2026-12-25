"""Bounded pressure/geometry relaxation search for joint-state feedback.

The joint state/frontier runner already retains the complete downstream
coupled-state vector for every fresh outer handoff.  This module evaluates a
declared set of pressure/geometry relaxation pairs against that vector and
admits a pair only when every channel is non-worsening with at least one
strict improvement at every retained handoff.

Each candidate starts from the exact same source closure and is a fresh
research solve.  The selected candidate is never promoted into canonical
global closure; when all candidates fail, the lowest-norm complete candidate
is retained as diagnostic evidence and the failure remains typed.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import Enum
from math import isfinite, sqrt
from typing import Any

from exhaust_plume.models.moc.global_coupled_downstream import (
  GLOBAL_COUPLED_DOWNSTREAM_STATE_RESIDUAL_CHANNELS,
  GLOBAL_COUPLED_DOWNSTREAM_PHYSICAL_STATE_RESIDUAL_CHANNELS,
)
from exhaust_plume.validation.moc_global_mixed_regime_joint_state_frontier_feedback import (
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackRequest,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
  run_reflected_domain_global_mixed_regime_joint_state_frontier_feedback,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_JOINT_STATE_FRONTIER_FEEDBACK_LINE_SEARCH_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchStatus',
  'MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchRequest',
  'MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchResult',
  'MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAudit',
  'run_reflected_domain_global_mixed_regime_joint_state_frontier_feedback_line_search',
  'audit_reflected_domain_global_mixed_regime_joint_state_frontier_feedback_line_search',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_JOINT_STATE_FRONTIER_FEEDBACK_LINE_SEARCH_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime.'
  'joint-state-frontier-feedback-line-search-v1'
)


class MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchStatus(
  str,
  Enum,
):
  """Typed outcomes of the bounded coupled relaxation search."""

  CONVERGED_RESEARCH_COUPLED_RELAXATION_LINE_SEARCH = (
    'converged-research-joint-state-frontier-feedback-line-search'
  )
  COMPLETED_RESEARCH_COUPLED_RELAXATION_LINE_SEARCH_WITH_OPEN_ADMISSION = (
    'completed-research-joint-state-frontier-feedback-line-search-with-open-admission'
  )
  INVALID_INPUT = 'invalid_input'
  LINEAGE_FAILURE = (
    'joint-state-frontier-feedback-line-search-lineage-failure'
  )
  CANDIDATE_FAILURE = (
    'joint-state-frontier-feedback-line-search-candidate-failure'
  )
  RESIDUAL_VECTOR_FAILURE = (
    'joint-state-frontier-feedback-line-search-residual-vector-failure'
  )
####


class MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of an independent coupled-search replay."""

  VERIFIED_RESEARCH_COUPLED_RELAXATION_LINE_SEARCH = (
    'verified-research-joint-state-frontier-feedback-line-search'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = (
    'joint-state-frontier-feedback-line-search-audit-replay-failure'
  )
  LINEAGE_FAILURE = (
    'joint-state-frontier-feedback-line-search-audit-lineage-failure'
  )
####


def _pairs(value: Sequence[Sequence[float]]) -> tuple[tuple[float, float], ...]:
  resolved_pairs: list[tuple[float, float]] = []
  try:
    for pair in value:
      if len(pair) != 2:
        raise ValueError(
          'pressure_geometry_relaxation_pairs must contain two-value pairs'
        )
      ####
      resolved_pairs.append((float(pair[0]), float(pair[1])))
    ####
  except (IndexError, TypeError, ValueError) as error:
    raise ValueError(
      'pressure_geometry_relaxation_pairs must contain two-value numeric pairs'
    ) from error
  ####
  resolved = tuple(resolved_pairs)
  if not resolved:
    raise ValueError('pressure_geometry_relaxation_pairs must not be empty')
  ####
  if any(
    not isfinite(pressure)
    or not isfinite(geometry)
    or pressure <= 0.0
    or pressure > 1.0
    or geometry <= 0.0
    or geometry > 1.0
    for pressure, geometry in resolved
  ):
    raise ValueError(
      'pressure_geometry_relaxation_pairs must contain finite values in (0, 1]'
    )
  ####
  if len(set(resolved)) != len(resolved):
    raise ValueError(
      'pressure_geometry_relaxation_pairs must not contain duplicates'
    )
  ####
  return resolved
####


def _vector(value: Sequence[float], name: str) -> tuple[float, ...]:
  try:
    resolved = tuple(float(item) for item in value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric residual values') from error
  ####
  if len(resolved) != len(GLOBAL_COUPLED_DOWNSTREAM_STATE_RESIDUAL_CHANNELS):
    raise ValueError(
      f'{name} must contain exactly '
      f'{len(GLOBAL_COUPLED_DOWNSTREAM_STATE_RESIDUAL_CHANNELS)} channels'
    )
  ####
  if any(not isfinite(item) or item < 0.0 for item in resolved):
    raise ValueError(f'{name} must contain finite nonnegative values')
  ####
  return resolved
####


def _vectors(
  result: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
) -> tuple[tuple[float, ...], ...]:
  retained: list[tuple[float, ...]] = []
  for iteration in result.iterations:
    boundary_feedback = iteration.boundary_state_feedback
    run = boundary_feedback.boundary_feedback_run
    if run is None:
      return ()
    ####
    vectors = run.downstream_normalized_coupled_state_residual_vectors
    if not vectors:
      return ()
    ####
    try:
      retained.append(_vector(vectors[-1], 'downstream residual vector'))
    except ValueError:
      return ()
    ####
  ####
  return tuple(retained)
####


def _componentwise_descent(
  vectors: Sequence[tuple[float, ...]],
) -> bool:
  if len(vectors) < 2:
    return False
  ####
  tolerance = 1.0e-12
  for before, after in zip(vectors, vectors[1:], strict=True):
    if len(before) != len(after):
      return False
    ####
    if not all(
      after_value
      <= before_value + tolerance * max(1.0, abs(before_value))
      for before_value, after_value in zip(before, after, strict=True)
    ):
      return False
    ####
    if not any(
      after_value
      < before_value - tolerance * max(1.0, abs(before_value))
      for before_value, after_value in zip(before, after, strict=True)
    ):
      return False
    ####
  ####
  return True
####


def _norm(vector: tuple[float, ...]) -> float:
  return sqrt(sum(value * value for value in vector))
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchRequest:
  """Controls for fresh pressure/geometry relaxation candidates."""

  base_request: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackRequest
  pressure_geometry_relaxation_pairs: tuple[tuple[float, float], ...] = (
    (0.25, 0.25),
  )
  source: str = (
    'research-global-mixed-regime-joint-state-frontier-feedback-line-search-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.base_request,
      MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackRequest,
    ):
      raise TypeError('base_request must be a typed joint-feedback request')
    ####
    if self.base_request.require_complete_state_channelwise_residual_descent:
      raise ValueError(
        'base_request must leave the complete-state gate false; the line search '
        'owns candidate admission'
      )
    ####
    resolved_pairs = _pairs(self.pressure_geometry_relaxation_pairs)
    object.__setattr__(self, 'pressure_geometry_relaxation_pairs', resolved_pairs)
    options = dict(self.base_request.downstream_options or {})
    collisions = tuple(
      key
      for key in (
        'pressure_correction_fraction',
        'upstream_geometry_correction_fraction',
      )
      if key in options
    )
    if collisions:
      raise ValueError(
        'base_request.downstream_options cannot preselect line-search '
        'relaxation controls: ' + ', '.join(collisions)
      )
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_JOINT_STATE_FRONTIER_FEEDBACK_LINE_SEARCH_OPERATOR_ID
      ),
      'source': self.source,
      'base_request': self.base_request.as_report(),
      'pressure_geometry_relaxation_pairs': (
        self.pressure_geometry_relaxation_pairs
      ),
      'residual_channels': (
        GLOBAL_COUPLED_DOWNSTREAM_PHYSICAL_STATE_RESIDUAL_CHANNELS
        if self.base_request.use_physical_centerline_boundary_equation
        else GLOBAL_COUPLED_DOWNSTREAM_STATE_RESIDUAL_CHANNELS
      ),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchResult:
  """Evidence from bounded fresh coupled-relaxation candidates."""

  status: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchStatus
  request: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchRequest | None
  candidates: tuple[
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
    ...
  ] = ()
  candidate_vectors: tuple[tuple[tuple[float, ...], ...], ...] = ()
  candidate_descent_verified: tuple[bool, ...] = ()
  selected_index: int | None = None
  selected_candidate: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult | None = None
  source_lineage_verified: bool = False
  candidate_vectors_verified: bool = False
  independent_audit_verified: bool = False
  componentwise_admission_verified: bool = False
  global_coupling_verified: bool = False
  canonical_free_boundary_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchStatus,
    ):
      raise TypeError('status must be a typed coupled line-search status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchRequest,
    ):
      raise TypeError('request must be a typed coupled line-search request')
    ####
    candidates = tuple(self.candidates)
    if any(
      not isinstance(
        candidate,
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
      )
      for candidate in candidates
    ):
      raise TypeError('candidates must contain typed joint-feedback results')
    ####
    vectors = tuple(
      tuple(_vector(vector, 'candidate residual vector') for vector in candidate)
      for candidate in self.candidate_vectors
    )
    descent = tuple(bool(value) for value in self.candidate_descent_verified)
    if len(vectors) != len(candidates) or len(descent) != len(candidates):
      raise ValueError(
        'candidate vectors and descent flags must align with candidates'
      )
    ####
    if self.selected_index is not None and (
      self.selected_index < 0 or self.selected_index >= len(candidates)
    ):
      raise ValueError('selected_index must identify a retained candidate')
    ####
    if self.selected_candidate is not None and (
      self.selected_index is None
      or self.selected_candidate is not candidates[self.selected_index]
    ):
      raise ValueError('selected_candidate must match selected_index')
    ####
    if not isinstance(
      self.selected_index,
      (int, type(None)),
    ) or isinstance(self.selected_index, bool):
      raise TypeError('selected_index must be an integer or None')
    ####
    for name in (
      'source_lineage_verified',
      'candidate_vectors_verified',
      'independent_audit_verified',
      'componentwise_admission_verified',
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
      raise ValueError('coupled line search cannot claim canonical closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('coupled line search must remain promotion-blocked')
    ####
    if self.status is (
      MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchStatus
      .CONVERGED_RESEARCH_COUPLED_RELAXATION_LINE_SEARCH
    ) and not (
      self.selected_candidate is not None
      and self.componentwise_admission_verified
      and self.independent_audit_verified
    ):
      raise ValueError('converged coupled line search must pass all gates')
    ####
    object.__setattr__(self, 'candidates', candidates)
    object.__setattr__(self, 'candidate_vectors', vectors)
    object.__setattr__(self, 'candidate_descent_verified', descent)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def selected_pair(self) -> tuple[float, float] | None:
    if self.request is None or self.selected_index is None:
      return None
    ####
    return self.request.pressure_geometry_relaxation_pairs[self.selected_index]
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchStatus
      .CONVERGED_RESEARCH_COUPLED_RELAXATION_LINE_SEARCH
      and self.selected_candidate is not None
      and self.componentwise_admission_verified
      and self.independent_audit_verified
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_JOINT_STATE_FRONTIER_FEEDBACK_LINE_SEARCH_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'request': None if self.request is None else self.request.as_report(),
      'candidate_count': len(self.candidates),
      'candidate_vectors': self.candidate_vectors,
      'candidate_descent_verified': self.candidate_descent_verified,
      'selected_index': self.selected_index,
      'selected_pair': self.selected_pair,
      'source_lineage_verified': self.source_lineage_verified,
      'candidate_vectors_verified': self.candidate_vectors_verified,
      'independent_audit_verified': self.independent_audit_verified,
      'componentwise_admission_verified': self.componentwise_admission_verified,
      'global_coupling_verified': False,
      'canonical_free_boundary_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidates': tuple(candidate.as_report() for candidate in self.candidates),
      'selected_candidate': (
        None
        if self.selected_candidate is None
        else self.selected_candidate.as_report()
      ),
      'claim_status': (
        'research-only coupled pressure/geometry relaxation search; candidate '
        'admission is not canonical global closure, physical shock-cell '
        'acceptance, or a production product source'
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAudit:
  """Independent replay audit for the coupled relaxation search."""

  status: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchResult | None
  request_replayed: bool = False
  candidate_count_replayed: bool = False
  candidate_reports_replayed: bool = False
  selection_replayed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAuditStatus,
    ):
      raise TypeError('status must be a typed coupled line-search audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchResult,
    ):
      raise TypeError('candidate must be a typed coupled line-search result')
    ####
    for name in (
      'request_replayed',
      'candidate_count_replayed',
      'candidate_reports_replayed',
      'selection_replayed',
      'independent_replay_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('coupled line-search audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAuditStatus
      .VERIFIED_RESEARCH_COUPLED_RELAXATION_LINE_SEARCH
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_JOINT_STATE_FRONTIER_FEEDBACK_LINE_SEARCH_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'candidate_count_replayed': self.candidate_count_replayed,
      'candidate_reports_replayed': self.candidate_reports_replayed,
      'selection_replayed': self.selection_replayed,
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


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchRequest | None = None,
  candidates: tuple[MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult, ...] = (),
  candidate_vectors: tuple[tuple[tuple[float, ...], ...], ...] = (),
  candidate_descent_verified: tuple[bool, ...] = (),
  **kwargs: Any,
) -> MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchResult:
  return MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchResult(
    status=status,
    request=request,
    candidates=candidates,
    candidate_vectors=candidate_vectors,
    candidate_descent_verified=candidate_descent_verified,
    message=message,
    **kwargs,
  )
####


def run_reflected_domain_global_mixed_regime_joint_state_frontier_feedback_line_search(
  request: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchRequest,
) -> MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchResult:
  """Evaluate fresh pressure/geometry relaxation pairs against all channels."""

  status_type = (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchStatus
  )
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchRequest,
  ):
    return _failure(
      status_type.INVALID_INPUT,
      'request must be a typed coupled line-search request',
    )
  ####
  base = request.base_request
  source_lineage = bool(
    base.source_closure.converged
    and base.source_closure.physical_closure_verified
  )
  if not source_lineage:
    return _failure(
      status_type.LINEAGE_FAILURE,
      'coupled line search requires a locally verified source closure',
      request=request,
      source_lineage_verified=False,
    )
  ####
  candidates: list[
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult
  ] = []
  candidate_vectors: list[tuple[tuple[float, ...], ...]] = []
  candidate_descent: list[bool] = []
  for index, (pressure_fraction, geometry_fraction) in enumerate(
    request.pressure_geometry_relaxation_pairs
  ):
    options = dict(base.downstream_options or {})
    options.update({
      'pressure_correction_fraction': pressure_fraction,
      'upstream_geometry_correction_fraction': geometry_fraction,
    })
    candidate_request = replace(
      base,
      downstream_options=options,
      source=(
        f'{base.source}:coupled-relaxation-candidate-{index}'
      ),
    )
    try:
      candidate = (
        run_reflected_domain_global_mixed_regime_joint_state_frontier_feedback(
          candidate_request
        )
      )
    except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
      return _failure(
        status_type.CANDIDATE_FAILURE,
        f'coupled relaxation candidate {index} raised: {error}',
        request=request,
        candidates=tuple(candidates),
        candidate_vectors=tuple(candidate_vectors),
        candidate_descent_verified=tuple(candidate_descent),
        source_lineage_verified=source_lineage,
      )
    ####
    candidates.append(candidate)
    vectors = _vectors(candidate)
    candidate_vectors.append(vectors)
    if not vectors:
      return _failure(
        status_type.RESIDUAL_VECTOR_FAILURE,
        f'coupled relaxation candidate {index} retained no complete '
        'ten-channel downstream vector sequence',
        request=request,
        candidates=tuple(candidates),
        candidate_vectors=tuple(candidate_vectors),
        candidate_descent_verified=tuple(candidate_descent),
        source_lineage_verified=source_lineage,
      )
    ####
    candidate_descent.append(_componentwise_descent(vectors))
  ####
  vectors_tuple = tuple(candidate_vectors)
  descent_tuple = tuple(candidate_descent)
  candidate_vectors_verified = bool(
    len(vectors_tuple) == len(candidates)
    and all(
      len(vectors) == base.maximum_iterations
      and all(
        len(vector) == len(GLOBAL_COUPLED_DOWNSTREAM_STATE_RESIDUAL_CHANNELS)
        for vector in vectors
      )
      for vectors in vectors_tuple
    )
  )
  candidate_audits_verified = bool(
    candidates
    and all(
      candidate.feedback_completed
      and candidate.frontier_chain_verified
      and candidate.joint_solve_chain_verified
      and candidate.independent_audit_verified
      and candidate.chain_promotion_blocked
      and not candidate.production_claim_allowed
      for candidate in candidates
    )
  )
  if not candidate_vectors_verified or not candidate_audits_verified:
    return _failure(
      status_type.CANDIDATE_FAILURE,
      'one or more coupled relaxation candidates did not retain a complete '
      'independently audited research chain',
      request=request,
      candidates=tuple(candidates),
      candidate_vectors=vectors_tuple,
      candidate_descent_verified=descent_tuple,
      source_lineage_verified=source_lineage,
      candidate_vectors_verified=candidate_vectors_verified,
      independent_audit_verified=candidate_audits_verified,
    )
  ####
  admitted_index = next(
    (index for index, admitted in enumerate(descent_tuple) if admitted),
    None,
  )
  selected_index = admitted_index
  if selected_index is None:
    selected_index = min(
      range(len(candidates)),
      key=lambda index: _norm(vectors_tuple[index][-1]),
    )
  ####
  componentwise_admission = admitted_index is not None
  status = (
    status_type.CONVERGED_RESEARCH_COUPLED_RELAXATION_LINE_SEARCH
    if componentwise_admission
    else status_type.COMPLETED_RESEARCH_COUPLED_RELAXATION_LINE_SEARCH_WITH_OPEN_ADMISSION
  )
  return MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchResult(
    status=status,
    request=request,
    candidates=tuple(candidates),
    candidate_vectors=vectors_tuple,
    candidate_descent_verified=descent_tuple,
    selected_index=selected_index,
    selected_candidate=candidates[selected_index],
    source_lineage_verified=source_lineage,
    candidate_vectors_verified=candidate_vectors_verified,
    independent_audit_verified=candidate_audits_verified,
    componentwise_admission_verified=componentwise_admission,
    message=(
      'a pressure/geometry relaxation pair satisfied complete channelwise '
      'descent'
      if componentwise_admission
      else (
        'all fresh pressure/geometry relaxation pairs were retained, but '
        'none satisfied complete channelwise non-worsening with strict descent; '
        'the lowest-norm candidate is diagnostic only'
      )
    ),
  )
####


def audit_reflected_domain_global_mixed_regime_joint_state_frontier_feedback_line_search(
  result: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchResult,
) -> MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAudit:
  """Replay all candidates and compare the coupled-search decision."""

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAuditStatus
  )
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      message='result must be a typed coupled line-search result',
    )
  ####
  if result.request is None:
    return MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAudit(
      status=audit_status.INVALID_INPUT,
      candidate=result,
      message='coupled line-search result retains no request for replay',
    )
  ####
  try:
    replay = (
      run_reflected_domain_global_mixed_regime_joint_state_frontier_feedback_line_search(
        result.request
      )
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      message=f'coupled line-search replay raised: {error}',
    )
  ####
  request_replayed = bool(
    replay.request is not None
    and replay.request.as_report() == result.request.as_report()
  )
  candidate_count_replayed = bool(
    len(replay.candidates) == len(result.candidates)
    and len(replay.candidate_vectors) == len(result.candidate_vectors)
  )
  candidate_reports_replayed = bool(
    candidate_count_replayed
    and all(
      replay_candidate.as_report() == result_candidate.as_report()
      for replay_candidate, result_candidate in zip(
        replay.candidates,
        result.candidates,
        strict=True,
      )
    )
    and replay.candidate_vectors == result.candidate_vectors
    and replay.candidate_descent_verified == result.candidate_descent_verified
  )
  selection_replayed = bool(
    replay.status is result.status
    and replay.selected_index == result.selected_index
    and replay.selected_pair == result.selected_pair
    and replay.componentwise_admission_verified
    == result.componentwise_admission_verified
    and replay.source_lineage_verified == result.source_lineage_verified
    and replay.candidate_vectors_verified == result.candidate_vectors_verified
    and replay.independent_audit_verified == result.independent_audit_verified
    and replay.chain_promotion_blocked
    and not replay.production_claim_allowed
  )
  independent = bool(
    request_replayed
    and candidate_count_replayed
    and candidate_reports_replayed
    and selection_replayed
  )
  return MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackLineSearchAudit(
    status=(
      audit_status.VERIFIED_RESEARCH_COUPLED_RELAXATION_LINE_SEARCH
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    request_replayed=request_replayed,
    candidate_count_replayed=candidate_count_replayed,
    candidate_reports_replayed=candidate_reports_replayed,
    selection_replayed=selection_replayed,
    independent_replay_verified=independent,
    message=(
      'independent replay reproduced every fresh candidate, residual vector, '
      'and selection decision'
      if independent
      else 'independent replay did not reproduce the coupled line search'
    ),
  )
####
