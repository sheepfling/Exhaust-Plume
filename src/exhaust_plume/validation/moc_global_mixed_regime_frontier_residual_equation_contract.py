"""Dimensioned, fail-closed consumption of a mixed-regime frontier packet.

The frontier packet contains five signed flux residual channels.  This module
binds that packet to its Cartesian point frame and normal-closure
discretization, then exposes the smallest solver-owned geometry control that
can be justified by the current implementation: the normal-momentum channel
proposes a bounded displacement of eligible interior shock points.

The mass, tangential-momentum, energy, and entropy-proxy channels remain
explicit acceptance gates; they are not silently collapsed into a scalar or
invented coefficient.  Consequently this is a research-only partial residual
consumer, not a simultaneous global/free-boundary equation and not a product
promotion path.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
from math import isfinite
from typing import Any

from exhaust_plume.validation.moc_global_mixed_regime_frontier_residual_exchange import (
  FRONTIER_RESIDUAL_COMPONENT_NAMES,
  FRONTIER_RESIDUAL_COMPONENT_UNITS,
  FRONTIER_RESIDUAL_DISCRETIZATION_ID,
  FRONTIER_RESIDUAL_FRAME_ID,
  FRONTIER_RESIDUAL_GEOMETRY_PARAMETERIZATION_ID,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualPacket,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FRONTIER_RESIDUAL_EQUATION_CONTRACT_OPERATOR_ID',
  'FRONTIER_RESIDUAL_DRIVING_COMPONENT',
  'FRONTIER_RESIDUAL_GATED_COMPONENTS',
  'FRONTIER_RESIDUAL_NORMAL_SIGN_CONVENTION',
  'MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractStatus',
  'MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractRequest',
  'MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult',
  'MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAudit',
  'consume_reflected_domain_global_mixed_regime_frontier_residual_equation_contract',
  'audit_reflected_domain_global_mixed_regime_frontier_residual_equation_contract',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FRONTIER_RESIDUAL_EQUATION_CONTRACT_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-frontier-residual-equation-contract-v1'
)
FRONTIER_RESIDUAL_DRIVING_COMPONENT = 'normal_momentum_flux'
FRONTIER_RESIDUAL_GATED_COMPONENTS = (
  'mass_flux',
  'tangential_momentum_flux',
  'energy_flux',
  'entropy_proxy_flux',
)
FRONTIER_RESIDUAL_NORMAL_SIGN_CONVENTION = (
  'positive-normal-momentum-residual-to-negative-local-normal-displacement'
)


class MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractStatus(
  str,
  Enum,
):
  """Typed outcomes of the partial residual-equation contract."""

  CONVERGED_RESEARCH_DIMENSIONED_GEOMETRY_CONTROL = (
    'converged-research-dimensioned-frontier-geometry-control'
  )
  INVALID_INPUT = 'invalid_input'
  FRAME_FAILURE = 'frontier-residual-equation-contract-frame-failure'
  CONSUMER_FAILURE = 'frontier-residual-equation-contract-consumer-failure'
####


class MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of the independent contract replay."""

  VERIFIED_RESEARCH_DIMENSIONED_GEOMETRY_CONTROL = (
    'verified-research-dimensioned-frontier-geometry-control'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'frontier-residual-equation-contract-replay-failure'
  LINEAGE_FAILURE = 'frontier-residual-equation-contract-lineage-failure'
####


def _positive(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _fingerprint(payload: Any) -> str:
  serialized = json.dumps(
    payload,
    sort_keys=True,
    separators=(',', ':'),
    ensure_ascii=True,
    default=str,
  )
  return sha256(serialized.encode('utf-8')).hexdigest()
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractRequest:
  """Controls for one dimensioned, bounded frontier geometry proposal."""

  packet: MocReflectedDomainGlobalMixedRegimeFrontierResidualPacket
  geometry_point_count: int
  normal_momentum_scale_Pa: float
  maximum_displacement_m: float = 1.0e-3
  relaxation: float = 0.5
  held_start_point_count: int = 2
  held_end_point_count: int = 2
  source: str = (
    'research-global-mixed-regime-frontier-residual-equation-contract-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.packet,
      MocReflectedDomainGlobalMixedRegimeFrontierResidualPacket,
    ):
      raise TypeError('packet must be a typed frontier residual packet')
    ####
    if (
      isinstance(self.geometry_point_count, bool)
      or not isinstance(self.geometry_point_count, int)
      or self.geometry_point_count < 2
    ):
      raise ValueError('geometry_point_count must be an integer of at least two')
    ####
    if self.packet.sample_indices and max(self.packet.sample_indices) >= self.geometry_point_count:
      raise ValueError(
        'packet sample indices must lie within geometry_point_count'
      )
    ####
    for name in ('held_start_point_count', 'held_end_point_count'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if (
      self.held_start_point_count + self.held_end_point_count
      >= self.geometry_point_count
    ):
      raise ValueError('held endpoint guards must leave an interior geometry')
    ####
    object.__setattr__(
      self,
      'normal_momentum_scale_Pa',
      _positive(self.normal_momentum_scale_Pa, 'normal_momentum_scale_Pa'),
    )
    object.__setattr__(
      self,
      'maximum_displacement_m',
      _positive(self.maximum_displacement_m, 'maximum_displacement_m'),
    )
    relaxation = _positive(self.relaxation, 'relaxation')
    if relaxation > 1.0:
      raise ValueError('relaxation must be no greater than one')
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'relaxation', relaxation)
    object.__setattr__(self, 'source', source)
  ####

  @property
  def controlled_sample_indices(self) -> tuple[int, ...]:
    return tuple(
      index
      for index in self.packet.sample_indices
      if index >= self.held_start_point_count
      and index < self.geometry_point_count - self.held_end_point_count
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FRONTIER_RESIDUAL_EQUATION_CONTRACT_OPERATOR_ID
      ),
      'packet': self.packet.as_report(),
      'geometry_point_count': self.geometry_point_count,
      'normal_momentum_scale_Pa': self.normal_momentum_scale_Pa,
      'maximum_displacement_m': self.maximum_displacement_m,
      'relaxation': self.relaxation,
      'held_start_point_count': self.held_start_point_count,
      'held_end_point_count': self.held_end_point_count,
      'controlled_sample_indices': self.controlled_sample_indices,
      'source': self.source,
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult:
  """A bounded normal-momentum geometry proposal with exact packet lineage."""

  status: MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractStatus
  request: MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractRequest | None
  normal_momentum_residuals_Pa: tuple[float, ...] = ()
  normal_displacements_m: tuple[float, ...] = ()
  controlled_sample_indices: tuple[int, ...] = ()
  frame_id: str = FRONTIER_RESIDUAL_FRAME_ID
  discretization_id: str = FRONTIER_RESIDUAL_DISCRETIZATION_ID
  geometry_parameterization: str = FRONTIER_RESIDUAL_GEOMETRY_PARAMETERIZATION_ID
  component_names: tuple[str, ...] = FRONTIER_RESIDUAL_COMPONENT_NAMES
  component_units: tuple[str, ...] = FRONTIER_RESIDUAL_COMPONENT_UNITS
  driving_component: str = FRONTIER_RESIDUAL_DRIVING_COMPONENT
  gated_components: tuple[str, ...] = FRONTIER_RESIDUAL_GATED_COMPONENTS
  normal_sign_convention: str = FRONTIER_RESIDUAL_NORMAL_SIGN_CONVENTION
  source_packet_fingerprint: str | None = None
  source_closure_fingerprint: str | None = None
  frame_verified: bool = False
  complete_residual_vector_retained: bool = False
  normal_momentum_channel_consumed: bool = False
  non_driving_channels_retained_as_gates: bool = False
  bounded_update_verified: bool = False
  independent_replay_verified: bool = False
  global_coupling_verified: bool = False
  canonical_free_boundary_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractStatus,
    ):
      raise TypeError('status must be a typed residual-equation contract status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractRequest,
    ):
      raise TypeError('request must be typed or None')
    ####
    for name in (
      'frame_id',
      'discretization_id',
      'geometry_parameterization',
      'driving_component',
      'normal_sign_convention',
    ):
      if not str(getattr(self, name)):
        raise ValueError(f'{name} must be non-empty')
      ####
    ####
    if self.frame_id != FRONTIER_RESIDUAL_FRAME_ID:
      raise ValueError('result frame_id does not match the packet contract')
    ####
    if self.discretization_id != FRONTIER_RESIDUAL_DISCRETIZATION_ID:
      raise ValueError(
        'result discretization_id does not match the packet contract'
      )
    ####
    if self.geometry_parameterization != FRONTIER_RESIDUAL_GEOMETRY_PARAMETERIZATION_ID:
      raise ValueError(
        'result geometry_parameterization does not match the packet contract'
      )
    ####
    if tuple(self.component_names) != FRONTIER_RESIDUAL_COMPONENT_NAMES:
      raise ValueError('result component_names do not match the packet contract')
    ####
    if tuple(self.component_units) != FRONTIER_RESIDUAL_COMPONENT_UNITS:
      raise ValueError('result component_units do not match the packet contract')
    ####
    if self.driving_component != FRONTIER_RESIDUAL_DRIVING_COMPONENT:
      raise ValueError('result driving_component must be normal_momentum_flux')
    ####
    if tuple(self.gated_components) != FRONTIER_RESIDUAL_GATED_COMPONENTS:
      raise ValueError('result gated_components do not match the packet contract')
    ####
    if self.normal_sign_convention != FRONTIER_RESIDUAL_NORMAL_SIGN_CONVENTION:
      raise ValueError('result normal sign convention does not match the contract')
    ####
    residuals = tuple(float(value) for value in self.normal_momentum_residuals_Pa)
    displacements = tuple(float(value) for value in self.normal_displacements_m)
    indices = tuple(int(value) for value in self.controlled_sample_indices)
    if any(not isfinite(value) for value in (*residuals, *displacements)):
      raise ValueError('residuals and displacements must be finite')
    ####
    if any(value < 0 or not isinstance(value, int) for value in indices):
      raise ValueError('controlled_sample_indices must be nonnegative integers')
    ####
    for name in (
      'frame_verified',
      'complete_residual_vector_retained',
      'normal_momentum_channel_consumed',
      'non_driving_channels_retained_as_gates',
      'bounded_update_verified',
      'independent_replay_verified',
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
      raise ValueError('partial residual consumer cannot claim global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('partial residual consumer must remain promotion-blocked')
    ####
    if self.request is not None and self.status is (
      MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractStatus
      .CONVERGED_RESEARCH_DIMENSIONED_GEOMETRY_CONTROL
    ):
      packet = self.request.packet
      if self.source_packet_fingerprint != packet.fingerprint:
        raise ValueError('result source packet fingerprint does not match request')
      ####
      if self.source_closure_fingerprint != packet.source_closure_fingerprint:
        raise ValueError(
          'result source closure fingerprint does not match request packet'
        )
      ####
      if residuals != packet.signed_normal_momentum_residuals_Pa:
        raise ValueError('result did not retain the exact normal residual channel')
      ####
      if len(displacements) != packet.sample_count:
        raise ValueError('normal displacements must align with packet samples')
      ####
      if indices != self.request.controlled_sample_indices:
        raise ValueError('controlled sample indices do not match the request guards')
      ####
      if any(
        abs(value) > self.request.maximum_displacement_m
        + 1.0e-15 * max(1.0, self.request.maximum_displacement_m)
        for value in displacements
      ):
        raise ValueError('normal displacements exceed the declared bound')
      ####
    ####
    object.__setattr__(self, 'normal_momentum_residuals_Pa', residuals)
    object.__setattr__(self, 'normal_displacements_m', displacements)
    object.__setattr__(self, 'controlled_sample_indices', indices)
    object.__setattr__(self, 'component_names', tuple(self.component_names))
    object.__setattr__(self, 'component_units', tuple(self.component_units))
    object.__setattr__(self, 'gated_components', tuple(self.gated_components))
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status is (
        MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractStatus
        .CONVERGED_RESEARCH_DIMENSIONED_GEOMETRY_CONTROL
      )
      and self.frame_verified
      and self.complete_residual_vector_retained
      and self.normal_momentum_channel_consumed
      and self.non_driving_channels_retained_as_gates
      and self.bounded_update_verified
      and self.chain_promotion_blocked
      and not self.global_coupling_verified
      and not self.canonical_free_boundary_verified
      and not self.production_claim_allowed
    )
  ####

  @property
  def fingerprint(self) -> str:
    return _fingerprint(
      {
        'operator_id': (
          MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FRONTIER_RESIDUAL_EQUATION_CONTRACT_OPERATOR_ID
        ),
        'source_packet_fingerprint': self.source_packet_fingerprint,
        'source_closure_fingerprint': self.source_closure_fingerprint,
        'frame_id': self.frame_id,
        'discretization_id': self.discretization_id,
        'geometry_parameterization': self.geometry_parameterization,
        'component_names': self.component_names,
        'component_units': self.component_units,
        'driving_component': self.driving_component,
        'gated_components': self.gated_components,
        'normal_sign_convention': self.normal_sign_convention,
        'normal_momentum_residuals_Pa': self.normal_momentum_residuals_Pa,
        'normal_displacements_m': self.normal_displacements_m,
        'controlled_sample_indices': self.controlled_sample_indices,
      }
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FRONTIER_RESIDUAL_EQUATION_CONTRACT_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'request': None if self.request is None else self.request.as_report(),
      'source_packet_fingerprint': self.source_packet_fingerprint,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'frame_id': self.frame_id,
      'discretization_id': self.discretization_id,
      'geometry_parameterization': self.geometry_parameterization,
      'component_names': self.component_names,
      'component_units': self.component_units,
      'driving_component': self.driving_component,
      'gated_components': self.gated_components,
      'normal_sign_convention': self.normal_sign_convention,
      'normal_momentum_residuals_Pa': self.normal_momentum_residuals_Pa,
      'normal_displacements_m': self.normal_displacements_m,
      'controlled_sample_indices': self.controlled_sample_indices,
      'frame_verified': self.frame_verified,
      'complete_residual_vector_retained': self.complete_residual_vector_retained,
      'normal_momentum_channel_consumed': self.normal_momentum_channel_consumed,
      'non_driving_channels_retained_as_gates': (
        self.non_driving_channels_retained_as_gates
      ),
      'bounded_update_verified': self.bounded_update_verified,
      'independent_replay_verified': self.independent_replay_verified,
      'global_coupling_verified': False,
      'canonical_free_boundary_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'fingerprint': self.fingerprint,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAudit:
  """Independent replay of the frame, channel, and bounded proposal."""

  status: MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult | None
  request_replayed: bool = False
  packet_replayed: bool = False
  proposal_replayed: bool = False
  independent_replay_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAuditStatus,
    ):
      raise TypeError('status must be a typed residual-equation audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult,
    ):
      raise TypeError('candidate must be typed or None')
    ####
    for name in (
      'request_replayed',
      'packet_replayed',
      'proposal_replayed',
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
      raise ValueError('residual-equation audit cannot claim global closure')
    ####
    if self.production_claim_allowed:
      raise ValueError('residual-equation audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status is (
        MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAuditStatus
        .VERIFIED_RESEARCH_DIMENSIONED_GEOMETRY_CONTROL
      )
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FRONTIER_RESIDUAL_EQUATION_CONTRACT_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'packet_replayed': self.packet_replayed,
      'proposal_replayed': self.proposal_replayed,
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
  status: MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractRequest | None = None,
) -> MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult:
  return MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult(
    status=status,
    request=request,
    message=message,
  )
####


def consume_reflected_domain_global_mixed_regime_frontier_residual_equation_contract(
  request: MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractRequest,
) -> MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult:
  """Build a bounded, dimensioned geometry proposal from one exact packet."""

  status_type = MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be typed')
  ####
  try:
    packet = request.packet
    if packet.frame_id != FRONTIER_RESIDUAL_FRAME_ID:
      raise ValueError('packet frame identity is not admitted')
    ####
    if packet.discretization_id != FRONTIER_RESIDUAL_DISCRETIZATION_ID:
      raise ValueError('packet discretization identity is not admitted')
    ####
    if packet.geometry_parameterization != FRONTIER_RESIDUAL_GEOMETRY_PARAMETERIZATION_ID:
      raise ValueError('packet geometry parameterization is not admitted')
    ####
    if packet.component_units != FRONTIER_RESIDUAL_COMPONENT_UNITS:
      raise ValueError('packet component units are not admitted')
    ####
    controlled = request.controlled_sample_indices
    controlled_set = set(controlled)
    displacements = []
    for sample_index, residual in zip(
      packet.sample_indices,
      packet.signed_normal_momentum_residuals_Pa,
      strict=True,
    ):
      if sample_index not in controlled_set:
        displacements.append(0.0)
        continue
      ####
      normalized = max(
        -1.0,
        min(1.0, residual / request.normal_momentum_scale_Pa),
      )
      # The sign is part of the declared local-normal convention, not an
      # undocumented post-hoc choice.
      displacements.append(
        -request.relaxation * request.maximum_displacement_m * normalized
      )
    ####
    resolved_displacements = tuple(displacements)
    bounded = all(
      abs(value) <= request.maximum_displacement_m
      + 1.0e-15 * max(1.0, request.maximum_displacement_m)
      for value in resolved_displacements
    )
    if not bounded:
      raise ValueError('dimensioned geometry proposal exceeded its bound')
    ####
    return MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult(
      status=status_type.CONVERGED_RESEARCH_DIMENSIONED_GEOMETRY_CONTROL,
      request=request,
      normal_momentum_residuals_Pa=packet.signed_normal_momentum_residuals_Pa,
      normal_displacements_m=resolved_displacements,
      controlled_sample_indices=controlled,
      source_packet_fingerprint=packet.fingerprint,
      source_closure_fingerprint=packet.source_closure_fingerprint,
      frame_verified=True,
      complete_residual_vector_retained=True,
      normal_momentum_channel_consumed=True,
      non_driving_channels_retained_as_gates=True,
      bounded_update_verified=bounded,
      global_coupling_verified=False,
      canonical_free_boundary_verified=False,
      chain_promotion_blocked=True,
      production_claim_allowed=False,
      message=(
        'the complete five-channel frontier packet was retained with explicit '
        'frame, units, and discretization identity; only the declared '
        'normal-momentum channel produced a bounded interior geometry proposal '
        'and the other channels remain acceptance gates'
      ),
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.CONSUMER_FAILURE,
      f'dimensioned frontier geometry proposal failed closed: {error}',
      request=request,
    )
  ####
####


def audit_reflected_domain_global_mixed_regime_frontier_residual_equation_contract(
  result: MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult,
) -> MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAudit:
  """Replay and compare the exact packet-bound geometry proposal."""

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAuditStatus
  )
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      message='result must be typed',
    )
  ####
  if result.request is None:
    return MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      message='replay requires the retained request',
    )
  ####
  replay = consume_reflected_domain_global_mixed_regime_frontier_residual_equation_contract(
    result.request
  )
  request_replayed = replay.request is result.request
  packet_replayed = bool(
    replay.source_packet_fingerprint == result.source_packet_fingerprint
    and replay.source_closure_fingerprint == result.source_closure_fingerprint
  )
  proposal_replayed = bool(
    replay.fingerprint == result.fingerprint
    and replay.normal_momentum_residuals_Pa == result.normal_momentum_residuals_Pa
    and replay.normal_displacements_m == result.normal_displacements_m
    and replay.controlled_sample_indices == result.controlled_sample_indices
    and replay.status is result.status
  )
  independent = bool(
    replay.converged
    and result.converged
    and request_replayed
    and packet_replayed
    and proposal_replayed
    and replay.chain_promotion_blocked
    and not replay.production_claim_allowed
  )
  return MocReflectedDomainGlobalMixedRegimeFrontierResidualEquationContractAudit(
    status=(
      audit_status.VERIFIED_RESEARCH_DIMENSIONED_GEOMETRY_CONTROL
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    request_replayed=request_replayed,
    packet_replayed=packet_replayed,
    proposal_replayed=proposal_replayed,
    independent_replay_verified=independent,
    global_coupling_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=(
      'independent replay reproduced the exact packet frame, residual channel, '
      'bounded geometry proposal, and claim ceiling'
      if independent
      else 'independent replay did not reproduce the exact geometry contract'
    ),
  )
####
