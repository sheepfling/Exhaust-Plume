"""Research-only continuation for full-vector geometry response proposals.

The geometry response line search proves only a local response at one source
closure.  Reusing its candidate as the next source can change the downstream
coupled conservative residual substantially, so this module adds the missing
cross-iteration gate.  Every fresh rebase must be no worse than the prior
admitted candidate before the next response solve is consumed.

This is a research continuation contract.  It does not claim a canonical
global/free-boundary fixed point or permit production promotion.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import isfinite
from typing import Any

from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.validation.moc_global_mixed_regime_full_residual_vector_closure import (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS,
  MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAudit,
  MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchRequest,
  MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult,
  audit_reflected_domain_global_mixed_regime_full_residual_vector_geometry_line_search,
  run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_line_search,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_GEOMETRY_CONTINUATION_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationStatus',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationRequest',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationIteration',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationResult',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAudit',
  'run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_continuation',
  'audit_reflected_domain_global_mixed_regime_full_residual_vector_geometry_continuation',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_GEOMETRY_CONTINUATION_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime.'
  'full-residual-vector-geometry-continuation-v1'
)


class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationStatus(
  str,
  Enum,
):
  """Typed outcomes of cross-iteration geometry continuation."""

  CONVERGED_RESEARCH_GEOMETRY_CONTINUATION = (
    'converged-research-full-residual-vector-geometry-continuation'
  )
  COMPLETED_RESEARCH_GEOMETRY_CONTINUATION_WITH_OPEN_REBASE = (
    'completed-research-full-residual-vector-geometry-continuation-with-open-rebase'
  )
  INVALID_INPUT = 'invalid_input'
  LINE_SEARCH_FAILURE = (
    'full-residual-vector-geometry-continuation-line-search-failure'
  )
  AUDIT_REQUIRED = (
    'full-residual-vector-geometry-continuation-audit-required'
  )
####


class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of independent continuation replay."""

  VERIFIED_RESEARCH_GEOMETRY_CONTINUATION = (
    'verified-research-full-residual-vector-geometry-continuation'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = (
    'full-residual-vector-geometry-continuation-audit-replay-failure'
  )
  LINEAGE_FAILURE = (
    'full-residual-vector-geometry-continuation-audit-lineage-failure'
  )
####


def _positive(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _nonnegative(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric < 0.0:
    raise ValueError(f'{name} must be finite and nonnegative')
  ####
  return numeric
####


def _residual_vector(value: object, name: str) -> tuple[float, ...]:
  try:
    values = tuple(float(item) for item in value)  # type: ignore[arg-type]
  except (TypeError, ValueError) as error:
    raise TypeError(f'{name} must be a finite residual vector') from error
  ####
  expected_length = len(
    MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS
  )
  if len(values) != expected_length:
    raise ValueError(f'{name} must contain {expected_length} ordered channels')
  ####
  if any(not isfinite(value) or value < 0.0 for value in values):
    raise ValueError(f'{name} must contain finite, nonnegative values')
  ####
  return values
####


def _norm(vector: tuple[float, ...], name: str) -> float:
  values = _residual_vector(vector, name)
  result = sum(value * value for value in values) ** 0.5
  if not isfinite(result):
    raise ValueError(f'{name} norm must be finite')
  ####
  return result
####


def _componentwise_comparison(
  before: tuple[float, ...],
  after: tuple[float, ...],
  tolerance: float,
) -> tuple[bool, bool]:
  if len(before) != len(after):
    raise ValueError('residual vectors must have matching channel counts')
  ####
  non_worsening = all(
    after_value <= before_value + tolerance * max(1.0, abs(before_value))
    for before_value, after_value in zip(before, after, strict=True)
  )
  strict = any(
    after_value < before_value - tolerance * max(1.0, abs(before_value))
    for before_value, after_value in zip(before, after, strict=True)
  )
  return bool(non_worsening), bool(strict)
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
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationRequest:
  """Controls for repeated, cross-iteration response-space solves."""

  source_closure: MocReflectedDomainGlobalPhysicalClosureResult
  line_search_request: (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchRequest
  )
  maximum_iterations: int = 2
  cross_iteration_tolerance: float = 1.0e-12
  source: str = (
    'research-global-mixed-regime-full-residual-vector-geometry-continuation-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.source_closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('source_closure must be a typed global physical closure')
    ####
    if not isinstance(
      self.line_search_request,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchRequest,
    ):
      raise TypeError('line_search_request must be a typed geometry line-search request')
    ####
    if self.line_search_request.response_request.source_closure is not self.source_closure:
      raise ValueError(
        'line_search_request must retain the exact continuation source_closure'
  )
    ####
    if (
      isinstance(self.maximum_iterations, bool)
      or not isinstance(self.maximum_iterations, int)
      or self.maximum_iterations < 1
    ):
      raise ValueError('maximum_iterations must be an integer >= 1')
    ####
    object.__setattr__(
      self,
      'cross_iteration_tolerance',
      _positive(self.cross_iteration_tolerance, 'cross_iteration_tolerance'),
    )
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_GEOMETRY_CONTINUATION_OPERATOR_ID,
      'source': self.source,
      'source_closure_fingerprint': _fingerprint(self.source_closure),
      'line_search_request': self.line_search_request.as_report(),
      'maximum_iterations': self.maximum_iterations,
      'cross_iteration_tolerance': self.cross_iteration_tolerance,
      'research_only': True,
      'production_claim_allowed': False,
  }
  ####
####


def _iteration_replay_key(
  item: 'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationIteration',
) -> tuple[Any, ...]:
  """Return the retained-vector replay identity without nested MOC fields.

  The nested line-search audit already performs the detailed request,
  response, proposal, and candidate replay.  Repeating every nested
  ``as_report`` here recursively re-evaluates large physical-field closure
  gates, so the continuation audit compares the retained vectors and decisions
  and uses typed closure equality for the source/next objects instead.
  """

  line_search = item.line_search
  line_search_audit = item.line_search_audit
  return (
    item.iteration_index,
    item.source_residual_vector,
    item.candidate_residual_vector,
    item.source_residual_norm,
    item.candidate_residual_norm,
    item.cross_iteration_non_worsening,
    item.cross_iteration_strict_descent,
    line_search.status,
    line_search.selected_scale,
    line_search.componentwise_non_worsening,
    line_search.strict_descent,
    line_search.strict_norm_descent,
    line_search.admitted,
    line_search.independent_audit_verified,
    line_search_audit.status,
    line_search_audit.request_replayed,
    line_search_audit.response_replayed,
    line_search_audit.proposal_replayed,
    line_search_audit.candidate_replayed,
    line_search_audit.independent_replay_verified,
    item.next_closure is not None,
    item.message,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationIteration:
  """One fresh response solve and its cross-iteration rebase measurement."""

  iteration_index: int
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult
  line_search: (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult
  )
  line_search_audit: (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAudit
  )
  source_residual_vector: tuple[float, ...]
  candidate_residual_vector: tuple[float, ...]
  source_residual_norm: float
  candidate_residual_norm: float
  cross_iteration_non_worsening: bool
  cross_iteration_strict_descent: bool
  next_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  message: str = ''

  def __post_init__(self) -> None:
    if (
      isinstance(self.iteration_index, bool)
      or not isinstance(self.iteration_index, int)
      or self.iteration_index < 0
    ):
      raise ValueError('iteration_index must be a nonnegative integer')
    ####
    if not isinstance(
      self.source_closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('source_closure must be a typed global physical closure')
    ####
    if not isinstance(
      self.line_search,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult,
    ):
      raise TypeError('line_search must be a typed geometry line-search result')
    ####
    if not isinstance(
      self.line_search_audit,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAudit,
    ):
      raise TypeError('line_search_audit must be a typed geometry line-search audit')
    ####
    source_vector = _residual_vector(
      self.source_residual_vector,
      'source_residual_vector',
    )
    candidate_vector = _residual_vector(
      self.candidate_residual_vector,
      'candidate_residual_vector',
    )
    if len(source_vector) != len(candidate_vector):
      raise ValueError(
        'source_residual_vector and candidate_residual_vector must align'
      )
    ####
    source_norm = _nonnegative(self.source_residual_norm, 'source_residual_norm')
    candidate_norm = _nonnegative(
      self.candidate_residual_norm,
      'candidate_residual_norm',
    )
    for name in (
      'cross_iteration_non_worsening',
      'cross_iteration_strict_descent',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.next_closure is not None and not isinstance(
      self.next_closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('next_closure must be a typed global physical closure or None')
    ####
    if self.line_search.converged and self.next_closure is None:
      raise ValueError('a converged line search must retain its next_closure')
    ####
    object.__setattr__(self, 'source_residual_vector', source_vector)
    object.__setattr__(self, 'candidate_residual_vector', candidate_vector)
    object.__setattr__(self, 'source_residual_norm', source_norm)
    object.__setattr__(self, 'candidate_residual_norm', candidate_norm)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.line_search.converged
      and self.line_search_audit.converged
      and self.cross_iteration_non_worsening
      and self.next_closure is not None
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'iteration_index': self.iteration_index,
      'source_closure_fingerprint': _fingerprint(self.source_closure),
      'line_search': self.line_search.as_report(),
      'line_search_audit': self.line_search_audit.as_report(),
      'source_residual_vector': self.source_residual_vector,
      'candidate_residual_vector': self.candidate_residual_vector,
      'source_residual_norm': self.source_residual_norm,
      'candidate_residual_norm': self.candidate_residual_norm,
      'cross_iteration_non_worsening': self.cross_iteration_non_worsening,
      'cross_iteration_strict_descent': self.cross_iteration_strict_descent,
      'next_closure_fingerprint': _fingerprint(self.next_closure),
      'converged': self.converged,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationResult:
  """Cross-iteration research result with canonical promotion closed."""

  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationStatus
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationRequest | None
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  final_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  iterations: tuple[
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationIteration,
    ...
  ] = ()
  cross_iteration_chain_verified: bool = False
  independent_audit_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationStatus,
    ):
      raise TypeError('status must be a typed geometry-continuation status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationRequest,
    ):
      raise TypeError('request must be a typed geometry-continuation request')
    ####
    for name in ('source_closure', 'final_closure'):
      value = getattr(self, name)
      if value is not None and not isinstance(
        value,
        MocReflectedDomainGlobalPhysicalClosureResult,
      ):
        raise TypeError(f'{name} must be a typed global physical closure or None')
      ####
    ####
    iterations = tuple(self.iterations)
    if any(
      not isinstance(
        item,
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationIteration,
      )
      for item in iterations
    ):
      raise TypeError('iterations must contain typed continuation iterations')
    ####
    if tuple(item.iteration_index for item in iterations) != tuple(range(len(iterations))):
      raise ValueError('iterations must have contiguous zero-based indices')
    ####
    for name in (
      'cross_iteration_chain_verified',
      'independent_audit_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('geometry continuation must remain promotion-blocked')
    ####
    object.__setattr__(self, 'iterations', iterations)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationStatus
      .CONVERGED_RESEARCH_GEOMETRY_CONTINUATION
      and self.source_closure is not None
      and self.final_closure is not None
      and self.iterations
      and all(item.converged for item in self.iterations)
      and self.cross_iteration_chain_verified
      and self.independent_audit_verified
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_GEOMETRY_CONTINUATION_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'request': None if self.request is None else self.request.as_report(),
      'source_closure_fingerprint': _fingerprint(self.source_closure),
      'final_closure_fingerprint': _fingerprint(self.final_closure),
      'iterations': tuple(item.as_report() for item in self.iterations),
      'cross_iteration_chain_verified': self.cross_iteration_chain_verified,
      'independent_audit_verified': self.independent_audit_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAudit:
  """Independent replay audit for the full continuation."""

  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationResult | None
  request_replayed: bool = False
  iteration_chain_replayed: bool = False
  line_search_replays_verified: bool = False
  cross_iteration_replayed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAuditStatus,
    ):
      raise TypeError('status must be a typed continuation audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationResult,
    ):
      raise TypeError('candidate must be a typed continuation result or None')
    ####
    for name in (
      'request_replayed',
      'iteration_chain_replayed',
      'line_search_replays_verified',
      'cross_iteration_replayed',
      'independent_replay_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('continuation audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAuditStatus
      .VERIFIED_RESEARCH_GEOMETRY_CONTINUATION
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_GEOMETRY_CONTINUATION_OPERATOR_ID,
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'iteration_chain_replayed': self.iteration_chain_replayed,
      'line_search_replays_verified': self.line_search_replays_verified,
      'cross_iteration_replayed': self.cross_iteration_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationRequest | None = None,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None,
  final_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None,
  iterations: tuple[MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationIteration, ...] = (),
  cross_iteration_chain_verified: bool = False,
  independent_audit_verified: bool = False,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationResult:
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationResult(
    status=status,
    request=request,
    source_closure=source_closure,
    final_closure=final_closure,
    iterations=iterations,
    cross_iteration_chain_verified=cross_iteration_chain_verified,
    independent_audit_verified=independent_audit_verified,
    message=message,
  )
####


def _selected_next_closure(
  line_search: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult,
) -> tuple[tuple[float, ...], MocReflectedDomainGlobalPhysicalClosureResult] | None:
  if (
    line_search.request is None
    or line_search.candidate_response is None
    or line_search.selected_scale is None
  ):
    return None
  ####
  try:
    selected_index = line_search.request.line_search_scales.index(
      line_search.selected_scale
    )
  except ValueError:
    return None
  ####
  probes = line_search.candidate_response.probes
  if selected_index >= len(probes):
    return None
  ####
  probe = probes[selected_index]
  if probe.feedback is None or probe.feedback.final_closure is None:
    return None
  ####
  return probe.residual_vector, probe.feedback.final_closure
####


def run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_continuation(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationRequest,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationResult:
  """Run fresh response solves with a hard cross-iteration rebase gate."""

  status_type = (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationStatus
  )
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationRequest,
  ):
    return _failure(
      status_type.INVALID_INPUT,
      'request must be a typed geometry-continuation request',
    )
  ####
  current = request.source_closure
  previous_candidate_vector: tuple[float, ...] | None = None
  iterations: list[
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationIteration
  ] = []
  for iteration_index in range(request.maximum_iterations):
    step_request = replace(
      request.line_search_request,
      response_request=replace(
        request.line_search_request.response_request,
        source_closure=current,
      ),
    )
    line_search = run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_line_search(
      step_request
    )
    line_search_audit = (
      audit_reflected_domain_global_mixed_regime_full_residual_vector_geometry_line_search(
        line_search
      )
    )
    if line_search.response is None:
      return _failure(
        status_type.LINE_SEARCH_FAILURE,
        f'geometry continuation line search retained no baseline: {line_search.message}',
        request=request,
        source_closure=request.source_closure,
        final_closure=current,
        iterations=tuple(iterations),
        independent_audit_verified=all(item.line_search_audit.converged for item in iterations),
      )
    ####
    selected = _selected_next_closure(line_search)
    if selected is None or not line_search.converged:
      return _failure(
        status_type.LINE_SEARCH_FAILURE,
        f'geometry continuation stopped before consuming a candidate: {line_search.message}',
        request=request,
        source_closure=request.source_closure,
        final_closure=current,
        iterations=tuple(iterations),
        independent_audit_verified=all(item.line_search_audit.converged for item in iterations)
        and line_search_audit.converged,
      )
    ####
    candidate_vector, next_closure = selected
    source_vector = _residual_vector(
      line_search.response.baseline_residual_vector,
      'source residual vector',
    )
    candidate_vector = _residual_vector(candidate_vector, 'candidate residual vector')
    source_norm = _norm(source_vector, 'source residual vector')
    candidate_norm = _norm(candidate_vector, 'candidate residual vector')
    if previous_candidate_vector is None:
      cross_non_worsening = True
      cross_strict_descent = True
    else:
      cross_non_worsening, cross_strict_descent = _componentwise_comparison(
        previous_candidate_vector,
        source_vector,
        request.cross_iteration_tolerance,
      )
    ####
    step = MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationIteration(
      iteration_index=iteration_index,
      source_closure=current,
      line_search=line_search,
      line_search_audit=line_search_audit,
      source_residual_vector=source_vector,
      candidate_residual_vector=candidate_vector,
      source_residual_norm=source_norm,
      candidate_residual_norm=candidate_norm,
      cross_iteration_non_worsening=cross_non_worsening,
      cross_iteration_strict_descent=cross_strict_descent,
      next_closure=next_closure,
      message=(
        'fresh response candidate retained under the cross-iteration '
        'non-worsening gate'
        if cross_non_worsening
        else (
          'fresh rebase worsened one or more complete residual channels; candidate '
          'retained for diagnosis but not consumed by continuation'
        )
      ),
    )
    iterations.append(step)
    if not line_search_audit.converged:
      return _failure(
        status_type.AUDIT_REQUIRED,
        'geometry continuation requires an independently replayed line search',
        request=request,
        source_closure=request.source_closure,
        final_closure=current,
        iterations=tuple(iterations),
        independent_audit_verified=False,
      )
    ####
    if not cross_non_worsening:
      return _failure(
        status_type.COMPLETED_RESEARCH_GEOMETRY_CONTINUATION_WITH_OPEN_REBASE,
        'one or more complete residual channels increased during rebase; '
        'the candidate remains research evidence and was not consumed',
        request=request,
        source_closure=request.source_closure,
        final_closure=current,
        iterations=tuple(iterations),
        cross_iteration_chain_verified=False,
        independent_audit_verified=True,
      )
    ####
    current = next_closure
    previous_candidate_vector = candidate_vector
  ####
  return _failure(
    status_type.CONVERGED_RESEARCH_GEOMETRY_CONTINUATION,
    'fresh response-space candidates passed local replay and cross-iteration '
    'complete residual non-worsening; canonical closure remains open',
    request=request,
    source_closure=request.source_closure,
    final_closure=current,
    iterations=tuple(iterations),
    cross_iteration_chain_verified=True,
    independent_audit_verified=all(item.line_search_audit.converged for item in iterations),
  )
####


def audit_reflected_domain_global_mixed_regime_full_residual_vector_geometry_continuation(
  result: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationResult,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAudit:
  """Replay the complete continuation and compare every retained step."""

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAuditStatus
  )
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      message='result must be a typed geometry-continuation result',
    )
  ####
  if result.request is None:
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      message='continuation result retains no request for replay',
    )
  ####
  try:
    replay = (
      run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_continuation(
        result.request
      )
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      message=f'geometry continuation replay raised: {error}',
    )
  ####
  request_replayed = replay.request is result.request
  iteration_chain_replayed = bool(
    len(replay.iterations) == len(result.iterations)
    and all(
      _iteration_replay_key(replayed_item)
      == _iteration_replay_key(result_item)
      and replayed_item.source_closure == result_item.source_closure
      and replayed_item.next_closure == result_item.next_closure
      for replayed_item, result_item in zip(
        replay.iterations,
        result.iterations,
        strict=True,
      )
    )
  )
  line_search_replays_verified = bool(
    result.iterations
    and all(item.line_search_audit.converged for item in replay.iterations)
  )
  cross_iteration_replayed = bool(
    tuple(
      (
        item.cross_iteration_non_worsening,
        item.cross_iteration_strict_descent,
      )
      for item in replay.iterations
    )
    == tuple(
      (
        item.cross_iteration_non_worsening,
        item.cross_iteration_strict_descent,
      )
      for item in result.iterations
    )
  )
  independent = bool(
    request_replayed
    and iteration_chain_replayed
    and line_search_replays_verified
    and cross_iteration_replayed
    and replay.status is result.status
    and replay.final_closure == result.final_closure
    and replay.cross_iteration_chain_verified
    == result.cross_iteration_chain_verified
    and replay.chain_promotion_blocked
    and not replay.production_claim_allowed
  )
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryContinuationAudit(
    status=(
      audit_status.VERIFIED_RESEARCH_GEOMETRY_CONTINUATION
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    request_replayed=request_replayed,
    iteration_chain_replayed=iteration_chain_replayed,
    line_search_replays_verified=line_search_replays_verified,
    cross_iteration_replayed=cross_iteration_replayed,
    independent_replay_verified=independent,
    message=(
      'independent replay reproduced every response solve and the '
      'cross-iteration rebase decision'
      if independent
      else 'independent replay did not reproduce the continuation'
    ),
  )
####
