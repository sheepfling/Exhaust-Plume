"""Bounded directional consumption of the solver-owned signed field map.

The coupled Euler field exposes four signed, locally scaled conservative
residual directions and one unsigned composite admission magnitude per cell.
This module turns only the four signed channels into a bounded descent
direction.  It deliberately does not infer a geometric displacement or
replace the complete absolute residual gate; a later characteristic/free-
boundary operator must consume the packet and re-solve the field.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import isfinite
from typing import Any, Sequence

from exhaust_plume.models.moc.global_physical_closure import (
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state import (
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_OPERATOR_ID',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_COMPONENTS',
  'MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus',
  'MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionMap',
  'MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionRequest',
  'MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult',
  'MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAudit',
  'compute_reflected_domain_global_mixed_regime_signed_residual_direction_map',
  'run_reflected_domain_global_mixed_regime_signed_residual_direction',
  'audit_reflected_domain_global_mixed_regime_signed_residual_direction',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-signed-residual-direction-v1'
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_COMPONENTS = (
  'mass',
  'streamwise_momentum',
  'transverse_momentum',
  'energy',
)
_COMPONENT_COUNT = len(
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_COMPONENTS
)


class MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus(
  str,
  Enum,
):
  """Typed outcomes of the bounded signed-direction consumer."""

  CONVERGED_RESEARCH_SIGNED_DIRECTION = (
    'converged-research-solver-owned-signed-residual-direction'
  )
  INVALID_INPUT = 'invalid_input'
  SOURCE_STATE_FAILURE = 'signed-residual-direction-source-state-failure'
  REPLAY_FAILURE = 'signed-residual-direction-replay-failure'
####


class MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of deterministic direction replay."""

  VERIFIED_RESEARCH_SIGNED_DIRECTION = (
    'verified-research-solver-owned-signed-residual-direction'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'signed-residual-direction-audit-replay-failure'
####


def _vector(
  value: Sequence[float],
  name: str,
  *,
  nonnegative: bool = False,
  length: int | None = None,
) -> tuple[float, ...]:
  try:
    result = tuple(float(item) for item in value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric values') from error
  ####
  if length is not None and len(result) != length:
    raise ValueError(f'{name} must contain exactly {length} values')
  ####
  if any(
    not isfinite(item) or (nonnegative and item < 0.0)
    for item in result
  ):
    qualifier = 'finite nonnegative' if nonnegative else 'finite'
    raise ValueError(f'{name} must contain {qualifier} values')
  ####
  return result
####


def _cell_map(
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
  if any(
    len(row) != 5 or any(not isfinite(component) for component in row)
    for row in rows
  ):
    raise ValueError(f'{name} must contain finite five-channel rows')
  ####
  if not rows:
    raise ValueError(f'{name} must not be empty')
  ####
  if any(row[4] < 0.0 for row in rows):
    raise ValueError(f'{name} composite magnitudes must be nonnegative')
  ####
  return rows
####


def _positive(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _direction_map(
  signed_residual_channels_by_cell: Sequence[Sequence[float]],
  *,
  component_weights: Sequence[float],
  component_scales: Sequence[float],
  trust_radius: float,
) -> 'MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionMap':
  rows = _cell_map(
    signed_residual_channels_by_cell,
    'signed_residual_channels_by_cell',
  )
  weights = _vector(
    component_weights,
    'component_weights',
    nonnegative=True,
    length=_COMPONENT_COUNT,
  )
  if not any(weight > 0.0 for weight in weights):
    raise ValueError('component_weights must retain a positive component')
  ####
  scales = tuple(
    _positive(value, f'component_scales[{index}]')
    for index, value in enumerate(component_scales)
  )
  if len(scales) != _COMPONENT_COUNT:
    raise ValueError(
      f'component_scales must contain exactly {_COMPONENT_COUNT} values'
    )
  ####
  radius = _positive(trust_radius, 'trust_radius')
  weighted = tuple(
    sum(
      weight * row[index] / scales[index]
      for index, weight in enumerate(weights)
    )
    for row in rows
  )
  normalization_scale = max(1.0, *(abs(value) for value in weighted))
  bounded = tuple(
    -radius * value / normalization_scale
    for value in weighted
  )
  if any(abs(value) > radius + 1.0e-12 * max(1.0, radius) for value in bounded):
    raise ArithmeticError('bounded signed direction exceeded its trust radius')
  ####
  return MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionMap(
    signed_residual_channels_by_cell=rows,
    component_weights=weights,
    component_scales=scales,
    trust_radius=radius,
    weighted_signed_residual_by_cell=weighted,
    bounded_descent_direction_by_cell=bounded,
    composite_admission_magnitudes_by_cell=tuple(row[4] for row in rows),
    normalization_scale=normalization_scale,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionMap:
  """A frame-free, bounded direction in retained cell-residual space."""

  signed_residual_channels_by_cell: tuple[
    tuple[float, float, float, float, float], ...
  ]
  component_weights: tuple[float, ...]
  component_scales: tuple[float, ...]
  trust_radius: float
  weighted_signed_residual_by_cell: tuple[float, ...]
  bounded_descent_direction_by_cell: tuple[float, ...]
  composite_admission_magnitudes_by_cell: tuple[float, ...]
  normalization_scale: float

  def __post_init__(self) -> None:
    rows = _cell_map(
      self.signed_residual_channels_by_cell,
      'signed_residual_channels_by_cell',
    )
    weights = _vector(
      self.component_weights,
      'component_weights',
      nonnegative=True,
      length=_COMPONENT_COUNT,
    )
    if not any(weight > 0.0 for weight in weights):
      raise ValueError('component_weights must retain a positive component')
    ####
    scales = _vector(
      self.component_scales,
      'component_scales',
      length=_COMPONENT_COUNT,
    )
    if any(value <= 0.0 for value in scales):
      raise ValueError('component_scales must be positive')
    ####
    radius = _positive(self.trust_radius, 'trust_radius')
    weighted = _vector(
      self.weighted_signed_residual_by_cell,
      'weighted_signed_residual_by_cell',
      length=len(rows),
    )
    bounded = _vector(
      self.bounded_descent_direction_by_cell,
      'bounded_descent_direction_by_cell',
      length=len(rows),
    )
    magnitudes = _vector(
      self.composite_admission_magnitudes_by_cell,
      'composite_admission_magnitudes_by_cell',
      nonnegative=True,
      length=len(rows),
    )
    normalization = _positive(self.normalization_scale, 'normalization_scale')
    if any(abs(value) > radius + 1.0e-12 * max(1.0, radius) for value in bounded):
      raise ValueError('bounded direction must stay inside trust_radius')
    ####
    object.__setattr__(self, 'signed_residual_channels_by_cell', rows)
    object.__setattr__(self, 'component_weights', weights)
    object.__setattr__(self, 'component_scales', scales)
    object.__setattr__(self, 'trust_radius', radius)
    object.__setattr__(self, 'weighted_signed_residual_by_cell', weighted)
    object.__setattr__(self, 'bounded_descent_direction_by_cell', bounded)
    object.__setattr__(self, 'composite_admission_magnitudes_by_cell', magnitudes)
    object.__setattr__(self, 'normalization_scale', normalization)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_OPERATOR_ID
      ),
      'component_names': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_COMPONENTS
      ),
      'signed_residual_channels_by_cell': self.signed_residual_channels_by_cell,
      'component_weights': self.component_weights,
      'component_scales': self.component_scales,
      'trust_radius': self.trust_radius,
      'weighted_signed_residual_by_cell': self.weighted_signed_residual_by_cell,
      'bounded_descent_direction_by_cell': self.bounded_descent_direction_by_cell,
      'composite_admission_magnitudes_by_cell': (
        self.composite_admission_magnitudes_by_cell
      ),
      'normalization_scale': self.normalization_scale,
      'direction_is_not_a_geometry_displacement': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionRequest:
  """Inputs for consuming one exact solver-owned signed residual map."""

  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState
  component_weights: tuple[float, ...] = (1.0, 1.0, 1.0, 1.0)
  component_scales: tuple[float, ...] = (1.0, 1.0, 1.0, 1.0)
  trust_radius: float = 1.0
  source: str = (
    'research-global-mixed-regime-signed-residual-direction-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.source_state,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ):
      raise TypeError('source_state must be a typed coupled-state packet')
    ####
    if not self.source_state.state_available:
      raise ValueError('source_state must pass all coupled-state availability gates')
    ####
    if not self.source_state.signed_downstream_residuals_verified:
      raise ValueError('source_state must retain an independently verified signed map')
    ####
    _vector(
      self.component_weights,
      'component_weights',
      nonnegative=True,
      length=_COMPONENT_COUNT,
    )
    _vector(self.component_scales, 'component_scales', length=_COMPONENT_COUNT)
    if any(value <= 0.0 for value in self.component_scales):
      raise ValueError('component_scales must be positive')
    ####
    _positive(self.trust_radius, 'trust_radius')
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_OPERATOR_ID
      ),
      'source': self.source,
      'source_closure_fingerprint': (
        None
        if self.source_state.final_closure is None
        else moc_reflected_domain_global_physical_closure_fingerprint(
          self.source_state.final_closure
        )
      ),
      'component_weights': self.component_weights,
      'component_scales': self.component_scales,
      'trust_radius': self.trust_radius,
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult:
  """Evidence from one bounded signed-map direction consumer."""

  status: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus
  request: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionRequest | None
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None
  direction_map: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionMap | None = None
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
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus,
    ):
      raise TypeError('status must be a typed signed-direction status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionRequest,
    ):
      raise TypeError('request must be a typed signed-direction request')
    ####
    if self.source_state is not None and not isinstance(
      self.source_state,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ):
      raise TypeError('source_state must be a typed coupled-state packet')
    ####
    if self.direction_map is not None and not isinstance(
      self.direction_map,
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionMap,
    ):
      raise TypeError('direction_map must be a typed direction map')
    ####
    for name in (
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
      raise ValueError('signed direction cannot claim canonical/global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('signed direction must remain promotion-blocked')
    ####
    if self.status is (
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus
      .CONVERGED_RESEARCH_SIGNED_DIRECTION
    ) and not (
      self.direction_map is not None
      and self.direction_consumed
      and self.independent_replay_verified
    ):
      raise ValueError('converged signed direction must pass its replay gates')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus
      .CONVERGED_RESEARCH_SIGNED_DIRECTION
      and self.direction_map is not None
      and self.direction_consumed
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'source_closure_fingerprint': (
        None
        if self.source_state is None or self.source_state.final_closure is None
        else moc_reflected_domain_global_physical_closure_fingerprint(
          self.source_state.final_closure
        )
      ),
      'direction_consumed': self.direction_consumed,
      'independent_replay_verified': self.independent_replay_verified,
      'direction_map': (
        None if self.direction_map is None else self.direction_map.as_report()
      ),
      'request': None if self.request is None else self.request.as_report(),
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'claim_status': (
        'research-only bounded signed residual direction; the direction is '
        'not a geometry displacement and absolute normalized residual channels '
        'remain the only admission metric'
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAudit:
  """Independent replay of the bounded direction map."""

  status: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult | None
  source_map_replayed: bool = False
  direction_map_replayed: bool = False
  trust_region_verified: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAuditStatus,
    ):
      raise TypeError('status must be a typed signed-direction audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
    ):
      raise TypeError('candidate must be a typed signed-direction result')
    ####
    for name in (
      'source_map_replayed',
      'direction_map_replayed',
      'trust_region_verified',
      'independent_replay_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('signed-direction audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAuditStatus
      .VERIFIED_RESEARCH_SIGNED_DIRECTION
      and self.independent_replay_verified
      and self.candidate is not None
      and self.candidate.direction_map is not None
      and self.candidate.direction_consumed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIGNED_RESIDUAL_DIRECTION_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'source_map_replayed': self.source_map_replayed,
      'direction_map_replayed': self.direction_map_replayed,
      'trust_region_verified': self.trust_region_verified,
      'independent_replay_verified': self.independent_replay_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'message': self.message,
    }
  ####
####


def compute_reflected_domain_global_mixed_regime_signed_residual_direction_map(
  signed_residual_channels_by_cell: Sequence[Sequence[float]],
  *,
  component_weights: Sequence[float] = (1.0, 1.0, 1.0, 1.0),
  component_scales: Sequence[float] = (1.0, 1.0, 1.0, 1.0),
  trust_radius: float = 1.0,
) -> MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionMap:
  """Compute a bounded negative-residual direction without changing geometry."""

  return _direction_map(
    signed_residual_channels_by_cell,
    component_weights=component_weights,
    component_scales=component_scales,
    trust_radius=trust_radius,
  )
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionRequest | None = None,
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None,
) -> MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult:
  return MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult(
    status=status,
    request=request,
    source_state=source_state,
    message=message,
  )
####


def run_reflected_domain_global_mixed_regime_signed_residual_direction(
  request: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionRequest,
) -> MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult:
  """Consume and independently replay one exact signed field residual map."""

  status_type = MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed signed-direction request')
  ####
  source_state = request.source_state
  signed_map = source_state.final_signed_residual_channels_by_cell
  if not (
    source_state.state_available
    and source_state.signed_downstream_residuals_verified
    and signed_map
    and source_state.final_downstream is not None
    and signed_map == source_state.final_downstream.signed_coupled_state_residual_channels_by_cell
  ):
    return _failure(
      status_type.SOURCE_STATE_FAILURE,
      'source state did not retain one exact independently verified signed '
      'downstream residual map',
      request=request,
      source_state=source_state,
    )
  ####
  try:
    direction_map = compute_reflected_domain_global_mixed_regime_signed_residual_direction_map(
      signed_map,
      component_weights=request.component_weights,
      component_scales=request.component_scales,
      trust_radius=request.trust_radius,
    )
  except (ArithmeticError, TypeError, ValueError) as error:
    return _failure(
      status_type.INVALID_INPUT,
      f'signed residual direction computation failed: {error}',
      request=request,
      source_state=source_state,
    )
  ####
  provisional = MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult(
    status=status_type.REPLAY_FAILURE,
    request=request,
    source_state=source_state,
    direction_map=direction_map,
    direction_consumed=True,
    message=(
      'the exact solver-owned signed residual map was consumed as a bounded '
      'negative-residual direction; the unsigned composite channel remains '
      'separate and canonical/global promotion remains closed'
    ),
  )
  audit = audit_reflected_domain_global_mixed_regime_signed_residual_direction(
    provisional
  )
  if not audit.converged:
    return replace(
      provisional,
      status=status_type.REPLAY_FAILURE,
      independent_replay_verified=False,
      message='signed residual direction was computed but its replay failed',
    )
  ####
  return replace(
    provisional,
    status=status_type.CONVERGED_RESEARCH_SIGNED_DIRECTION,
    independent_replay_verified=True,
  )
####


def audit_reflected_domain_global_mixed_regime_signed_residual_direction(
  candidate: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
) -> MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAudit:
  """Recompute the direction from the retained map and request controls."""

  audit_type = (
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAuditStatus
  )
  if not isinstance(
    candidate,
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAudit(
      status=audit_type.INVALID_INPUT,
      candidate=None,
      message='candidate must be a typed signed-direction result',
    )
  ####
  request = candidate.request
  direction_map = candidate.direction_map
  source_map_replayed = bool(
    request is not None
    and candidate.source_state is request.source_state
    and candidate.source_state is not None
    and candidate.source_state.state_available
    and candidate.source_state.signed_downstream_residuals_verified
    and direction_map is not None
    and direction_map.signed_residual_channels_by_cell
    == candidate.source_state.final_signed_residual_channels_by_cell
  )
  direction_map_replayed = False
  trust_region_verified = False
  if source_map_replayed and request is not None and direction_map is not None:
    try:
      replay = compute_reflected_domain_global_mixed_regime_signed_residual_direction_map(
        direction_map.signed_residual_channels_by_cell,
        component_weights=request.component_weights,
        component_scales=request.component_scales,
        trust_radius=request.trust_radius,
      )
      direction_map_replayed = replay == direction_map
      trust_region_verified = all(
        abs(value)
        <= request.trust_radius + 1.0e-12 * max(1.0, request.trust_radius)
        for value in direction_map.bounded_descent_direction_by_cell
      )
    except (ArithmeticError, TypeError, ValueError):
      direction_map_replayed = False
      trust_region_verified = False
    ####
  ####
  independent = bool(
    source_map_replayed
    and direction_map_replayed
    and trust_region_verified
    and candidate.direction_consumed
  )
  return MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAudit(
    status=(
      audit_type.VERIFIED_RESEARCH_SIGNED_DIRECTION
      if independent
      else audit_type.REPLAY_FAILURE
    ),
    candidate=candidate,
    source_map_replayed=source_map_replayed,
    direction_map_replayed=direction_map_replayed,
    trust_region_verified=trust_region_verified,
    independent_replay_verified=independent,
    message=(
      'signed map, weighted direction, and trust-region bound replayed '
      'independently'
      if independent
      else 'signed residual direction replay did not reproduce its retained map'
    ),
  )
####
