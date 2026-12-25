"""Physical admission of a solver-owned signed residual direction.

The signed cell map is a direction in conservative residual space, not a
geometry displacement.  This module consumes that direction only after a
fresh solver-owned coupled-state re-solve and checks that the candidate moved
the weighted signed field toward zero.  The fifth, unsigned composite channel
remains an independent absolute admission condition.  The result is still a
research gate: it does not claim canonical global closure or promotion.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import fsum, isfinite, sqrt
from typing import Any, Sequence

from exhaust_plume.validation.moc_global_mixed_regime_signed_residual_direction import (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_OPERATOR_ID,
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_ADMISSION_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus',
  'MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission',
  'MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAudit',
  'run_reflected_domain_global_mixed_regime_signed_residual_direction_admission',
  'audit_reflected_domain_global_mixed_regime_signed_residual_direction_admission',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_ADMISSION_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-signed-residual-direction-admission-v1'
)
_COMPONENT_COUNT = 4
_COMPOSITE_INDEX = 4
_TOLERANCE = 1.0e-12


class MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus(
  str,
  Enum,
):
  """Typed outcomes of one physical signed-direction admission."""

  CONVERGED_RESEARCH_SIGNED_DIRECTION_ADMISSION = (
    'converged-research-signed-residual-direction-admission'
  )
  OPEN_DIRECTIONAL_DESCENT = (
    'signed-residual-direction-admission-open-directional-descent'
  )
  INVALID_INPUT = 'invalid_input'
  SOURCE_DIRECTION_FAILURE = (
    'signed-residual-direction-admission-source-direction-failure'
  )
  CANDIDATE_MAP_FAILURE = (
    'signed-residual-direction-admission-candidate-map-failure'
  )
  REPLAY_FAILURE = 'signed-residual-direction-admission-replay-failure'
####


class MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of independent physical-direction replay."""

  VERIFIED_RESEARCH_SIGNED_DIRECTION_ADMISSION = (
    'verified-research-signed-residual-direction-admission'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = (
    'signed-residual-direction-admission-independent-replay-failure'
  )
####


def _rows(
  value: Sequence[Sequence[float]],
  name: str,
) -> tuple[tuple[float, float, float, float, float], ...]:
  try:
    rows = tuple(
      tuple(float(component) for component in row)
      for row in value
    )
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric five-channel rows') from error
  ####
  if not rows:
    raise ValueError(f'{name} must not be empty')
  ####
  if any(
    len(row) != 5
    or any(not isfinite(component) for component in row)
    or row[_COMPOSITE_INDEX] < 0.0
    for row in rows
  ):
    raise ValueError(
      f'{name} must contain finite signed four-channel rows and a '
      'nonnegative composite channel'
    )
  ####
  return rows
####


def _weighted_rows(
  rows: tuple[tuple[float, float, float, float, float], ...],
  direction: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
) -> tuple[float, ...]:
  if direction.direction_map is None:
    raise ValueError('signed direction retained no direction map')
  ####
  weights = direction.direction_map.component_weights
  scales = direction.direction_map.component_scales
  if len(weights) != _COMPONENT_COUNT or len(scales) != _COMPONENT_COUNT:
    raise ValueError('signed direction weights/scales are not four-channel')
  ####
  return tuple(
    fsum(
      float(row[index]) * float(weights[index]) / float(scales[index])
      for index in range(_COMPONENT_COUNT)
    )
    for row in rows
  )
####


def _norm(values: Sequence[float]) -> float:
  result = sqrt(fsum(float(value) * float(value) for value in values))
  if not isfinite(result):
    raise ValueError('weighted signed residual norm is not finite')
  ####
  return result
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission:
  """Evidence that a fresh physical state followed the signed direction."""

  status: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus
  direction: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult | None
  candidate_signed_residual_channels_by_cell: tuple[
    tuple[float, float, float, float, float], ...
  ] = ()
  weighted_source_norm: float = 0.0
  weighted_candidate_norm: float = 0.0
  weighted_directional_improvement: float = 0.0
  composite_admission_non_worsening: bool = False
  weighted_non_worsening: bool = False
  strict_weighted_descent: bool = False
  source_candidate_shape_verified: bool = False
  independent_replay_verified: bool = False
  direction_consumed: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus,
    ):
      raise TypeError('status must be a typed signed-direction admission status')
    ####
    if self.direction is not None and not isinstance(
      self.direction,
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
    ):
      raise TypeError('direction must be a typed signed-direction result')
    ####
    candidate = ()
    if self.candidate_signed_residual_channels_by_cell:
      candidate = _rows(
        self.candidate_signed_residual_channels_by_cell,
        'candidate_signed_residual_channels_by_cell',
      )
    ####
    for name in (
      'weighted_source_norm',
      'weighted_candidate_norm',
      'weighted_directional_improvement',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value < 0.0:
        raise ValueError(f'{name} must be finite and nonnegative')
      ####
      object.__setattr__(self, name, value)
    ####
    for name in (
      'composite_admission_non_worsening',
      'weighted_non_worsening',
      'strict_weighted_descent',
      'source_candidate_shape_verified',
      'independent_replay_verified',
      'direction_consumed',
      'chain_promotion_blocked',
      'production_claim_allowed',
      'canonical_free_boundary_verified',
      'global_coupling_verified',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.canonical_free_boundary_verified or self.global_coupling_verified:
      raise ValueError('signed-direction admission cannot claim canonical closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('signed-direction admission must remain promotion-blocked')
    ####
    if self.status is (
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus
      .CONVERGED_RESEARCH_SIGNED_DIRECTION_ADMISSION
    ) and not (
      self.direction is not None
      and candidate
      and self.direction_consumed
      and self.source_candidate_shape_verified
      and self.composite_admission_non_worsening
      and self.weighted_non_worsening
      and self.strict_weighted_descent
      and self.independent_replay_verified
    ):
      raise ValueError('converged signed-direction admission must pass all gates')
    ####
    object.__setattr__(
      self,
      'candidate_signed_residual_channels_by_cell',
      candidate,
    )
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus
      .CONVERGED_RESEARCH_SIGNED_DIRECTION_ADMISSION
      and self.direction is not None
      and self.direction.converged
      and self.direction_consumed
      and self.source_candidate_shape_verified
      and self.composite_admission_non_worsening
      and self.weighted_non_worsening
      and self.strict_weighted_descent
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_ADMISSION_OPERATOR_ID
      ),
      'source_direction_operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'candidate_signed_residual_channels_by_cell': (
        self.candidate_signed_residual_channels_by_cell
      ),
      'weighted_source_norm': self.weighted_source_norm,
      'weighted_candidate_norm': self.weighted_candidate_norm,
      'weighted_directional_improvement': self.weighted_directional_improvement,
      'composite_admission_non_worsening': self.composite_admission_non_worsening,
      'weighted_non_worsening': self.weighted_non_worsening,
      'strict_weighted_descent': self.strict_weighted_descent,
      'source_candidate_shape_verified': self.source_candidate_shape_verified,
      'independent_replay_verified': self.independent_replay_verified,
      'direction_consumed': self.direction_consumed,
      'direction': None if self.direction is None else self.direction.as_report(),
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'claim_status': (
        'research-only physical signed-residual direction admission; the '
        'candidate was re-solved in the solver-owned state lane, while '
        'canonical/global and production promotion remain closed'
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAudit:
  """Independent replay of a physical signed-direction admission."""

  status: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission | None
  source_map_replayed: bool = False
  candidate_map_replayed: bool = False
  metrics_replayed: bool = False
  admission_decision_replayed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAuditStatus,
    ):
      raise TypeError('status must be a typed signed-direction admission audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission,
    ):
      raise TypeError('candidate must be a typed signed-direction admission')
    ####
    for name in (
      'source_map_replayed',
      'candidate_map_replayed',
      'metrics_replayed',
      'admission_decision_replayed',
      'independent_replay_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('signed-direction admission audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAuditStatus
      .VERIFIED_RESEARCH_SIGNED_DIRECTION_ADMISSION
      and self.independent_replay_verified
      and self.candidate is not None
      and self.candidate.direction is not None
      and self.candidate.direction_consumed
      and self.candidate.source_candidate_shape_verified
      and self.candidate.composite_admission_non_worsening
      and self.candidate.weighted_non_worsening
      and self.candidate.strict_weighted_descent
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_ADMISSION_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'source_map_replayed': self.source_map_replayed,
      'candidate_map_replayed': self.candidate_map_replayed,
      'metrics_replayed': self.metrics_replayed,
      'admission_decision_replayed': self.admission_decision_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def _measure(
  direction: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
  candidate_rows: tuple[tuple[float, float, float, float, float], ...],
) -> dict[str, Any]:
  if direction.direction_map is None:
    raise ValueError('signed direction retained no direction map')
  ####
  source_rows = direction.direction_map.signed_residual_channels_by_cell
  source_weighted = _weighted_rows(source_rows, direction)
  candidate_weighted = _weighted_rows(candidate_rows, direction)
  source_norm = _norm(source_weighted)
  candidate_norm = _norm(candidate_weighted)
  tolerance = _TOLERANCE * max(1.0, source_norm)
  improvement = fsum(
    source * (source - candidate)
    for source, candidate in zip(
      source_weighted,
      candidate_weighted,
      strict=True,
    )
  )
  composite_non_worsening = all(
    candidate[_COMPOSITE_INDEX]
    <= source[_COMPOSITE_INDEX]
    + _TOLERANCE * max(1.0, source[_COMPOSITE_INDEX])
    for source, candidate in zip(source_rows, candidate_rows, strict=True)
  )
  weighted_non_worsening = candidate_norm <= source_norm + tolerance
  strict = bool(
    candidate_norm < source_norm - tolerance
    and improvement > tolerance
  )
  return {
    'weighted_source_norm': source_norm,
    'weighted_candidate_norm': candidate_norm,
    'weighted_directional_improvement': max(0.0, improvement),
    'composite_admission_non_worsening': composite_non_worsening,
    'weighted_non_worsening': weighted_non_worsening,
    'strict_weighted_descent': strict,
  }
####


def _build(
  status: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus,
  direction: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult | None,
  candidate_rows: tuple[tuple[float, float, float, float, float], ...],
  *,
  shape_verified: bool,
  independent_replay_verified: bool,
  message: str,
  metrics: dict[str, Any] | None = None,
) -> MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission:
  values = {} if metrics is None else metrics
  return MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission(
    status=status,
    direction=direction,
    candidate_signed_residual_channels_by_cell=candidate_rows,
    source_candidate_shape_verified=shape_verified,
    independent_replay_verified=independent_replay_verified,
    direction_consumed=direction is not None,
    message=message,
    **values,
  )
####


def run_reflected_domain_global_mixed_regime_signed_residual_direction_admission(
  direction: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
  candidate_signed_residual_channels_by_cell: Sequence[Sequence[float]],
) -> MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission:
  """Admit a fresh physical signed map against one retained direction."""

  status_type = (
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus
  )
  if not isinstance(
    direction,
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
  ):
    return _build(
      status_type.INVALID_INPUT,
      None,
      (),
      shape_verified=False,
      independent_replay_verified=False,
      message='direction must be a typed signed-direction result',
    )
  ####
  if not direction.converged or direction.direction_map is None:
    return _build(
      status_type.SOURCE_DIRECTION_FAILURE,
      direction,
      (),
      shape_verified=False,
      independent_replay_verified=False,
      message='source signed direction is not independently converged',
    )
  ####
  try:
    candidate_rows = _rows(
      candidate_signed_residual_channels_by_cell,
      'candidate_signed_residual_channels_by_cell',
    )
  except (TypeError, ValueError) as error:
    return _build(
      status_type.CANDIDATE_MAP_FAILURE,
      direction,
      (),
      shape_verified=False,
      independent_replay_verified=False,
      message=f'candidate signed residual map failed closed: {error}',
    )
  ####
  shape_verified = len(candidate_rows) == len(
    direction.direction_map.signed_residual_channels_by_cell
  )
  if not shape_verified:
    return _build(
      status_type.CANDIDATE_MAP_FAILURE,
      direction,
      candidate_rows,
      shape_verified=False,
      independent_replay_verified=False,
      message='candidate signed residual map changed the source cell topology',
    )
  ####
  try:
    metrics = _measure(direction, candidate_rows)
  except (ArithmeticError, TypeError, ValueError) as error:
    return _build(
      status_type.CANDIDATE_MAP_FAILURE,
      direction,
      candidate_rows,
      shape_verified=True,
      independent_replay_verified=False,
      message=f'candidate signed residual metrics failed closed: {error}',
    )
  ####
  provisional = _build(
    status_type.OPEN_DIRECTIONAL_DESCENT,
    direction,
    candidate_rows,
    shape_verified=True,
    independent_replay_verified=False,
    metrics=metrics,
    message=(
      'fresh solver-owned state retained a same-topology signed residual map; '
      'independent directional replay is pending'
    ),
  )
  audit = audit_reflected_domain_global_mixed_regime_signed_residual_direction_admission(
    provisional
  )
  if not audit.converged:
    return replace(
      provisional,
      status=status_type.OPEN_DIRECTIONAL_DESCENT,
      message=(
        'fresh solver-owned state was retained, but signed directional '
        'descent or composite admission remained open'
      ),
    )
  ####
  return replace(
    provisional,
    status=status_type.CONVERGED_RESEARCH_SIGNED_DIRECTION_ADMISSION,
    independent_replay_verified=True,
    message=(
      'fresh solver-owned state moved the weighted signed residual field '
      'toward zero while the unsigned composite channel remained non-worsening'
    ),
  )
####


def audit_reflected_domain_global_mixed_regime_signed_residual_direction_admission(
  candidate: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission,
) -> MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAudit:
  """Recompute the physical directional admission independently."""

  audit_type = (
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAuditStatus
  )
  if not isinstance(
    candidate,
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission,
  ):
    return MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAudit(
      status=audit_type.INVALID_INPUT,
      candidate=None,
      message='candidate must be a typed signed-direction admission',
    )
  ####
  direction = candidate.direction
  source_map_replayed = bool(
    direction is not None
    and direction.converged
    and direction.direction_map is not None
  )
  candidate_map_replayed = False
  metrics_replayed = False
  decision_replayed = False
  if source_map_replayed and direction is not None:
    try:
      candidate_rows = _rows(
        candidate.candidate_signed_residual_channels_by_cell,
        'candidate_signed_residual_channels_by_cell',
      )
      source_rows = direction.direction_map.signed_residual_channels_by_cell
      candidate_map_replayed = len(candidate_rows) == len(source_rows)
      if candidate_map_replayed:
        metrics = _measure(direction, candidate_rows)
        metrics_replayed = all(
          abs(float(metrics[name]) - float(getattr(candidate, name)))
          <= _TOLERANCE * max(1.0, abs(float(metrics[name])))
          for name in (
            'weighted_source_norm',
            'weighted_candidate_norm',
            'weighted_directional_improvement',
          )
        ) and all(
          bool(metrics[name]) == bool(getattr(candidate, name))
          for name in (
            'composite_admission_non_worsening',
            'weighted_non_worsening',
            'strict_weighted_descent',
          )
        )
        decision_replayed = bool(
          candidate.source_candidate_shape_verified
          and candidate.direction_consumed
          and candidate.composite_admission_non_worsening
          and candidate.weighted_non_worsening
          and candidate.strict_weighted_descent
        )
      ####
    except (ArithmeticError, TypeError, ValueError):
      candidate_map_replayed = False
      metrics_replayed = False
      decision_replayed = False
    ####
  ####
  independent = bool(
    source_map_replayed
    and candidate_map_replayed
    and metrics_replayed
    and decision_replayed
  )
  return MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAudit(
    status=(
      audit_type.VERIFIED_RESEARCH_SIGNED_DIRECTION_ADMISSION
      if independent
      else audit_type.REPLAY_FAILURE
    ),
    candidate=candidate,
    source_map_replayed=source_map_replayed,
    candidate_map_replayed=candidate_map_replayed,
    metrics_replayed=metrics_replayed,
    admission_decision_replayed=decision_replayed,
    independent_replay_verified=independent,
    message=(
      'source direction, candidate map, directional metrics, and admission '
      'decision replayed independently'
      if independent
      else 'signed-direction physical admission did not replay independently'
    ),
  )
####
