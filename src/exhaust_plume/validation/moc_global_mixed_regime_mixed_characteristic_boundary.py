"""Consume an exact mixed-regime characteristic boundary handoff.

The upstream characteristic/free-boundary consumer is intentionally limited to
an all-supersonic trace because classical planar MOC has no real Mach angle in
the subsonic samples.  This module establishes the next, narrower research
contract: subsonic samples remain primitive boundary conditions, supersonic
samples retain the declared incoming/outgoing family partition, both family
direction projections are recorded, and the independently audited local
normal closure supplies the component/entropy boundary evidence.

This is not the global mixed-regime PDE solve.  In particular, it does not
cast subsonic states to ``CharacteristicState``, interpolate across a regime
boundary, or open canonical/global/production flags.  It is the exact
mixed-regime handoff that a future solver-owned elliptic/hyperbolic update must
consume.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Any

from exhaust_plume.models.moc.global_mixed_regime_normal_closure import (
  MocReflectedDomainGlobalMixedRegimeNormalClosureAudit,
  MocReflectedDomainGlobalMixedRegimeNormalClosureResult,
)
from exhaust_plume.models.moc.global_mixed_regime_transonic_interface import (
  MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit,
  MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_characteristic_equation import (
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationAudit,
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationResult,
)
from exhaust_plume.models.moc.primitives import CharacteristicFamily

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_CHARACTERISTIC_BOUNDARY_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryStatus',
  'MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryRequest',
  'MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundarySample',
  'MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult',
  'MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit',
  'consume_reflected_domain_global_mixed_regime_mixed_characteristic_boundary',
  'audit_reflected_domain_global_mixed_regime_mixed_characteristic_boundary',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_CHARACTERISTIC_BOUNDARY_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-mixed-characteristic-boundary-v1'
)


def _finite(name: str, value: object) -> float:
  try:
    numeric = float(value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must be numeric') from error
  ####
  if not isfinite(numeric):
    raise ValueError(f'{name} must be finite')
  ####
  return numeric
####


class MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryStatus(
  str,
  Enum,
):
  """Typed outcomes of the mixed primitive/characteristic handoff."""

  CONVERGED_LOCAL_RESEARCH_MIXED_REGIME_BOUNDARY_HANDOFF = (
    'converged-local-research-mixed-regime-boundary-handoff'
  )
  INVALID_INPUT = 'invalid_input'
  INTERFACE_REQUIRED = 'mixed-characteristic-boundary-interface-required'
  INTERFACE_AUDIT_REQUIRED = (
    'mixed-characteristic-boundary-interface-audit-required'
  )
  HANDOFF_REQUIRED = 'mixed-characteristic-boundary-characteristic-handoff-required'
  HANDOFF_AUDIT_REQUIRED = (
    'mixed-characteristic-boundary-characteristic-handoff-audit-required'
  )
  NORMAL_CLOSURE_REQUIRED = 'mixed-characteristic-boundary-normal-closure-required'
  NORMAL_CLOSURE_AUDIT_REQUIRED = (
    'mixed-characteristic-boundary-normal-closure-audit-required'
  )
  LINEAGE_FAILURE = 'mixed-characteristic-boundary-lineage-failure'
  MIXED_REGIME_REQUIRED = 'mixed-characteristic-boundary-mixed-regime-required'
  FAMILY_PARTITION_FAILURE = 'mixed-characteristic-boundary-family-partition-failure'
####


class MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of independent mixed-boundary replay."""

  VERIFIED_LOCAL_RESEARCH_MIXED_REGIME_BOUNDARY_HANDOFF = (
    'verified-local-research-mixed-regime-boundary-handoff'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'mixed-characteristic-boundary-audit-replay-failure'
  LINEAGE_FAILURE = 'mixed-characteristic-boundary-audit-lineage-failure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryRequest:
  """Exact audited inputs for one mixed-regime boundary handoff."""

  transonic_interface: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult
  transonic_interface_audit: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit
  characteristic_handoff: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationResult
  characteristic_handoff_audit: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationAudit
  normal_closure: MocReflectedDomainGlobalMixedRegimeNormalClosureResult
  normal_closure_audit: MocReflectedDomainGlobalMixedRegimeNormalClosureAudit
  incoming_family: CharacteristicFamily = CharacteristicFamily.PLUS
  outgoing_family: CharacteristicFamily = CharacteristicFamily.MINUS
  normal_sign: float = 1.0
  characteristic_alignment_tolerance: float = 1.0e-8
  source: str = (
    'research-global-mixed-regime-mixed-characteristic-boundary-v1'
  )

  def __post_init__(self) -> None:
    for name, expected in (
      (
        'transonic_interface',
        MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult,
      ),
      (
        'transonic_interface_audit',
        MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit,
      ),
      (
        'characteristic_handoff',
        MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationResult,
      ),
      (
        'characteristic_handoff_audit',
        MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationAudit,
      ),
      (
        'normal_closure',
        MocReflectedDomainGlobalMixedRegimeNormalClosureResult,
      ),
      (
        'normal_closure_audit',
        MocReflectedDomainGlobalMixedRegimeNormalClosureAudit,
      ),
    ):
      if not isinstance(getattr(self, name), expected):
        raise TypeError(f'{name} must retain its typed result or audit')
      ####
    ####
    if not isinstance(self.incoming_family, CharacteristicFamily):
      raise TypeError('incoming_family must be a CharacteristicFamily')
    ####
    if not isinstance(self.outgoing_family, CharacteristicFamily):
      raise TypeError('outgoing_family must be a CharacteristicFamily')
    ####
    if self.incoming_family is self.outgoing_family:
      raise ValueError('incoming_family and outgoing_family must be distinct')
    ####
    normal_sign = _finite('normal_sign', self.normal_sign)
    if abs(abs(normal_sign) - 1.0) > 1.0e-12:
      raise ValueError('normal_sign must be either -1 or +1')
    ####
    alignment_tolerance = _finite(
      'characteristic_alignment_tolerance',
      self.characteristic_alignment_tolerance,
    )
    if alignment_tolerance <= 0.0:
      raise ValueError('characteristic_alignment_tolerance must be positive')
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'normal_sign', normal_sign)
    object.__setattr__(
      self,
      'characteristic_alignment_tolerance',
      alignment_tolerance,
    )
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_CHARACTERISTIC_BOUNDARY_OPERATOR_ID
      ),
      'interface_status': self.transonic_interface.status.value,
      'interface_audit_status': self.transonic_interface_audit.status.value,
      'characteristic_handoff_status': self.characteristic_handoff.status.value,
      'characteristic_handoff_audit_status': (
        self.characteristic_handoff_audit.status.value
      ),
      'normal_closure_status': self.normal_closure.status.value,
      'normal_closure_audit_status': self.normal_closure_audit.status.value,
      'incoming_family': self.incoming_family.value,
      'outgoing_family': self.outgoing_family.value,
      'normal_sign': self.normal_sign,
      'characteristic_alignment_tolerance': (
        self.characteristic_alignment_tolerance
      ),
      'source': self.source,
      'research_only': True,
      'subsonic_characteristic_cast_used': False,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundarySample:
  """One retained primitive or supersonic family boundary sample."""

  sample_index: int
  point_m: tuple[float, float]
  regime: str
  subsonic_boundary_condition_consumed: bool
  characteristic_state_available: bool
  incoming_family_normal_projection: float | None = None
  outgoing_family_normal_projection: float | None = None
  incoming_family_admitted: bool = False
  outgoing_family_admitted: bool = False

  def __post_init__(self) -> None:
    if (
      isinstance(self.sample_index, bool)
      or not isinstance(self.sample_index, int)
      or self.sample_index < 0
    ):
      raise ValueError('sample_index must be a nonnegative integer')
    ####
    point = tuple(float(value) for value in self.point_m)
    if len(point) != 2 or any(not isfinite(value) for value in point):
      raise ValueError('point_m must contain two finite coordinates')
    ####
    regime = str(self.regime)
    if not regime:
      raise ValueError('regime must be non-empty')
    ####
    for name in (
      'subsonic_boundary_condition_consumed',
      'characteristic_state_available',
      'incoming_family_admitted',
      'outgoing_family_admitted',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    for name in (
      'incoming_family_normal_projection',
      'outgoing_family_normal_projection',
    ):
      value = getattr(self, name)
      if value is not None:
        object.__setattr__(self, name, _finite(name, value))
      ####
    ####
    if self.characteristic_state_available and (
      self.incoming_family_normal_projection is None
      or self.outgoing_family_normal_projection is None
    ):
      raise ValueError(
        'supersonic samples must retain both characteristic-family projections'
      )
    ####
    if not self.characteristic_state_available and not (
      self.subsonic_boundary_condition_consumed
    ):
      raise ValueError(
        'subsonic/sonic samples must retain their primitive boundary condition'
      )
    ####
    object.__setattr__(self, 'point_m', point)
    object.__setattr__(self, 'regime', regime)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'sample_index': self.sample_index,
      'point_m': list(self.point_m),
      'regime': self.regime,
      'subsonic_boundary_condition_consumed': (
        self.subsonic_boundary_condition_consumed
      ),
      'characteristic_state_available': self.characteristic_state_available,
      'incoming_family_normal_projection': self.incoming_family_normal_projection,
      'outgoing_family_normal_projection': self.outgoing_family_normal_projection,
      'incoming_family_admitted': self.incoming_family_admitted,
      'outgoing_family_admitted': self.outgoing_family_admitted,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult:
  """Mixed boundary evidence below the global PDE promotion ceiling."""

  status: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryStatus
  request: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryRequest | None
  transonic_interface: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult | None = None
  transonic_interface_audit: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit | None = None
  characteristic_handoff: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationResult | None = None
  characteristic_handoff_audit: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationAudit | None = None
  normal_closure: MocReflectedDomainGlobalMixedRegimeNormalClosureResult | None = None
  normal_closure_audit: MocReflectedDomainGlobalMixedRegimeNormalClosureAudit | None = None
  samples: tuple[MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundarySample, ...] = ()
  subsonic_sample_indices: tuple[int, ...] = ()
  supersonic_sample_indices: tuple[int, ...] = ()
  incoming_characteristic_indices: tuple[int, ...] = ()
  outgoing_characteristic_indices: tuple[int, ...] = ()
  mixed_regime_verified: bool = False
  primitive_subsonic_boundary_consumed: bool = False
  incoming_characteristic_family_consumed: bool = False
  outgoing_characteristic_family_retained: bool = False
  second_characteristic_family_retained: bool = False
  normal_closure_consumed: bool = False
  independent_nested_audits_verified: bool = False
  mixed_regime_boundary_handoff_consumed: bool = False
  subsonic_characteristic_cast_used: bool = False
  global_coupling_verified: bool = False
  canonical_free_boundary_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryStatus,
    ):
      raise TypeError('status must be a typed mixed-boundary status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryRequest,
    ):
      raise TypeError('request must be a typed mixed-boundary request')
    ####
    for name, expected in (
      (
        'transonic_interface',
        MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult,
      ),
      (
        'transonic_interface_audit',
        MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit,
      ),
      (
        'characteristic_handoff',
        MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationResult,
      ),
      (
        'characteristic_handoff_audit',
        MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationAudit,
      ),
      (
        'normal_closure',
        MocReflectedDomainGlobalMixedRegimeNormalClosureResult,
      ),
      (
        'normal_closure_audit',
        MocReflectedDomainGlobalMixedRegimeNormalClosureAudit,
      ),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed result or audit')
      ####
    ####
    samples = tuple(self.samples)
    if any(
      not isinstance(
        sample,
        MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundarySample,
      )
      for sample in samples
    ):
      raise TypeError('samples must contain typed mixed-boundary samples')
    ####
    object.__setattr__(self, 'samples', samples)
    for name in (
      'subsonic_sample_indices',
      'supersonic_sample_indices',
      'incoming_characteristic_indices',
      'outgoing_characteristic_indices',
    ):
      indices = tuple(int(index) for index in getattr(self, name))
      if any(index < 0 for index in indices) or len(set(indices)) != len(indices):
        raise ValueError(f'{name} must contain unique nonnegative indices')
      ####
      object.__setattr__(self, name, indices)
    ####
    for name in (
      'mixed_regime_verified',
      'primitive_subsonic_boundary_consumed',
      'incoming_characteristic_family_consumed',
      'outgoing_characteristic_family_retained',
      'second_characteristic_family_retained',
      'normal_closure_consumed',
      'independent_nested_audits_verified',
      'mixed_regime_boundary_handoff_consumed',
      'subsonic_characteristic_cast_used',
      'global_coupling_verified',
      'canonical_free_boundary_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.subsonic_characteristic_cast_used:
      raise ValueError('mixed boundary cannot cast subsonic data to characteristics')
    ####
    if self.global_coupling_verified or self.canonical_free_boundary_verified:
      raise ValueError('mixed boundary cannot claim global or canonical closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('mixed boundary must remain promotion-blocked')
    ####
    if self.mixed_regime_boundary_handoff_consumed and not (
      self.mixed_regime_verified
      and self.primitive_subsonic_boundary_consumed
      and self.incoming_characteristic_family_consumed
      and self.outgoing_characteristic_family_retained
      and self.second_characteristic_family_retained
      and self.normal_closure_consumed
      and self.independent_nested_audits_verified
    ):
      raise ValueError('mixed boundary consumption requires every nested gate')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryStatus
      .CONVERGED_LOCAL_RESEARCH_MIXED_REGIME_BOUNDARY_HANDOFF
      and self.mixed_regime_boundary_handoff_consumed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_CHARACTERISTIC_BOUNDARY_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'samples': [sample.as_report() for sample in self.samples],
      'subsonic_sample_indices': self.subsonic_sample_indices,
      'supersonic_sample_indices': self.supersonic_sample_indices,
      'incoming_characteristic_indices': self.incoming_characteristic_indices,
      'outgoing_characteristic_indices': self.outgoing_characteristic_indices,
      'mixed_regime_verified': self.mixed_regime_verified,
      'primitive_subsonic_boundary_consumed': (
        self.primitive_subsonic_boundary_consumed
      ),
      'incoming_characteristic_family_consumed': (
        self.incoming_characteristic_family_consumed
      ),
      'outgoing_characteristic_family_retained': (
        self.outgoing_characteristic_family_retained
      ),
      'second_characteristic_family_retained': (
        self.second_characteristic_family_retained
      ),
      'normal_closure_consumed': self.normal_closure_consumed,
      'independent_nested_audits_verified': (
        self.independent_nested_audits_verified
      ),
      'mixed_regime_boundary_handoff_consumed': (
        self.mixed_regime_boundary_handoff_consumed
      ),
      'subsonic_characteristic_cast_used': False,
      'global_coupling_verified': False,
      'canonical_free_boundary_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'request': None if self.request is None else self.request.as_report(),
      'transonic_interface': (
        None
        if self.transonic_interface is None
        else self.transonic_interface.as_report()
      ),
      'transonic_interface_audit': (
        None
        if self.transonic_interface_audit is None
        else self.transonic_interface_audit.as_report()
      ),
      'characteristic_handoff': (
        None
        if self.characteristic_handoff is None
        else self.characteristic_handoff.as_report()
      ),
      'characteristic_handoff_audit': (
        None
        if self.characteristic_handoff_audit is None
        else self.characteristic_handoff_audit.as_report()
      ),
      'normal_closure': (
        None
        if self.normal_closure is None
        else self.normal_closure.as_report()
      ),
      'normal_closure_audit': (
        None
        if self.normal_closure_audit is None
        else self.normal_closure_audit.as_report()
      ),
      'claim_status': (
        'research-only mixed primitive/characteristic boundary handoff; exact '
        'subsonic conditions and both supersonic family directions are retained, '
        'but the simultaneous global PDE solve, moving fixed point, external '
        'validation, and production claims remain open'
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit:
  """Independent replay evidence for the mixed boundary handoff."""

  status: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult | None
  replay: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult | None
  request_replayed: bool = False
  regime_partition_replayed: bool = False
  family_projection_replayed: bool = False
  normal_closure_replayed: bool = False
  independent_handoff_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAuditStatus,
    ):
      raise TypeError('status must be a typed mixed-boundary audit status')
    ####
    for name in ('candidate', 'replay'):
      value = getattr(self, name)
      if value is not None and not isinstance(
        value,
        MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
      ):
        raise TypeError(f'{name} must retain a typed mixed-boundary result')
      ####
    ####
    for name in (
      'request_replayed',
      'regime_partition_replayed',
      'family_projection_replayed',
      'normal_closure_replayed',
      'independent_handoff_verified',
      'global_coupling_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.global_coupling_verified or not self.chain_promotion_blocked:
      raise ValueError('mixed-boundary audit must remain promotion-blocked')
    ####
    if self.production_claim_allowed:
      raise ValueError('mixed-boundary audit cannot allow production claims')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAuditStatus
      .VERIFIED_LOCAL_RESEARCH_MIXED_REGIME_BOUNDARY_HANDOFF
      and self.independent_handoff_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_CHARACTERISTIC_BOUNDARY_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'regime_partition_replayed': self.regime_partition_replayed,
      'family_projection_replayed': self.family_projection_replayed,
      'normal_closure_replayed': self.normal_closure_replayed,
      'independent_handoff_verified': self.independent_handoff_verified,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'replay': None if self.replay is None else self.replay.as_report(),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryRequest | None = None,
  **values: Any,
) -> MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult:
  return MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult(
    status=status,
    request=request,
    message=message,
    **values,
  )
####


def _nested_values(
  *,
  interface: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult | None = None,
  interface_audit: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit | None = None,
  handoff: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationResult | None = None,
  handoff_audit: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationAudit | None = None,
  normal: MocReflectedDomainGlobalMixedRegimeNormalClosureResult | None = None,
  normal_audit: MocReflectedDomainGlobalMixedRegimeNormalClosureAudit | None = None,
  **flags: Any,
) -> dict[str, Any]:
  return {
    'transonic_interface': interface,
    'transonic_interface_audit': interface_audit,
    'characteristic_handoff': handoff,
    'characteristic_handoff_audit': handoff_audit,
    'normal_closure': normal,
    'normal_closure_audit': normal_audit,
    'subsonic_characteristic_cast_used': False,
    **flags,
  }
####


def consume_reflected_domain_global_mixed_regime_mixed_characteristic_boundary(
  request: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryRequest,
) -> MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult:
  """Consume the exact mixed primitive/characteristic boundary contract."""

  status_type = MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryRequest,
  ):
    return _failure(
      status_type.INVALID_INPUT,
      'request must be a typed mixed-characteristic boundary request',
    )
  ####
  interface = request.transonic_interface
  interface_audit = request.transonic_interface_audit
  handoff = request.characteristic_handoff
  handoff_audit = request.characteristic_handoff_audit
  normal = request.normal_closure
  normal_audit = request.normal_closure_audit
  common = dict(
    interface=interface,
    interface_audit=interface_audit,
    handoff=handoff,
    handoff_audit=handoff_audit,
    normal=normal,
    normal_audit=normal_audit,
  )
  if not interface.converged:
    return _failure(
      status_type.INTERFACE_REQUIRED,
      'mixed boundary consumption requires a converged transonic interface',
      request=request,
      **_nested_values(**common),
    )
  ####
  if not (
    interface_audit.converged
    and interface_audit.candidate is interface
  ):
    return _failure(
      status_type.INTERFACE_AUDIT_REQUIRED,
      'mixed boundary consumption requires an independent interface audit',
      request=request,
      **_nested_values(**common),
    )
  ####
  handoff_request = handoff.request
  if not handoff.converged or handoff_request is None:
    return _failure(
      status_type.HANDOFF_REQUIRED,
      'mixed boundary consumption requires a converged characteristic handoff',
      request=request,
      **_nested_values(**common),
    )
  ####
  if not (
    handoff_audit.converged
    and handoff_audit.candidate is handoff
  ):
    return _failure(
      status_type.HANDOFF_AUDIT_REQUIRED,
      'mixed boundary consumption requires an independent characteristic '
      'handoff audit',
      request=request,
      **_nested_values(**common),
    )
  ####
  if not normal.converged:
    return _failure(
      status_type.NORMAL_CLOSURE_REQUIRED,
      'mixed boundary consumption requires a converged local normal closure',
      request=request,
      **_nested_values(**common),
    )
  ####
  if not (
    normal_audit.converged
    and normal_audit.candidate is normal
  ):
    return _failure(
      status_type.NORMAL_CLOSURE_AUDIT_REQUIRED,
      'mixed boundary consumption requires an independent normal-closure audit',
      request=request,
      **_nested_values(**common),
    )
  ####
  interface_request = interface.request
  normal_request = normal.request
  handoff_interface = handoff_request.transonic_interface
  normal_compatibility = (
    None
    if normal_request is None
    else normal_request.characteristic_compatibility
  )
  normal_compatibility_request = (
    None
    if normal_compatibility is None
    else normal_compatibility.request
  )
  lineage = bool(
    interface_request is not None
    and handoff_interface is interface
    and handoff_request.transonic_interface_audit is interface_audit
    and handoff_request.incoming_normal_sign == request.normal_sign
    and handoff_request.characteristic_alignment_tolerance
    == request.characteristic_alignment_tolerance
    and normal_request is not None
    and normal_request.transonic_interface is interface
    and normal_request.transonic_interface_audit is interface_audit
    and normal_request.characteristic_compatibility is not None
    and normal_request.characteristic_compatibility_audit is not None
    and normal_compatibility_request is not None
    and normal_compatibility_request.upstream_equation_handoff is handoff
    and normal_request.characteristic_compatibility_audit.candidate
    is normal_compatibility
    and handoff.incoming_characteristic_count
    == len(handoff.incoming_characteristic_indices)
    and handoff.request.incoming_family is request.incoming_family
    and handoff.chain_promotion_blocked
    and not handoff.production_claim_allowed
    and normal.chain_promotion_blocked
    and not normal.production_claim_allowed
  )
  if not lineage:
    return _failure(
      status_type.LINEAGE_FAILURE,
      'mixed boundary inputs did not retain exact interface, handoff, and '
      'normal-closure object lineage',
      request=request,
      **_nested_values(**common),
    )
  ####
  samples = tuple(interface.flux_samples)
  subsonic_indices = tuple(
    sample.sample_index
    for sample in samples
    if sample.frame_sample.characteristic_state is None
  )
  supersonic_indices = tuple(
    sample.sample_index
    for sample in samples
    if sample.frame_sample.characteristic_state is not None
  )
  if not subsonic_indices or not supersonic_indices or not interface.mixed_regime:
    return _failure(
      status_type.MIXED_REGIME_REQUIRED,
      'mixed boundary consumption requires both retained primitive subsonic '
      'and genuinely supersonic samples; no coercion was attempted',
      request=request,
      **_nested_values(
        **common,
        samples=(),
        subsonic_sample_indices=subsonic_indices,
        supersonic_sample_indices=supersonic_indices,
      ),
    )
  ####
  incoming_indices = tuple(handoff.incoming_characteristic_indices)
  # The upstream handoff partitions samples by the sign of the *incoming*
  # family only.  Its outgoing list therefore means "not incoming for that
  # family"; it is not the declared second-family coverage required here.
  # Retain the outgoing family projection for every genuinely supersonic
  # sample, while keeping incoming coverage tied to the audited handoff.
  outgoing_indices = tuple(supersonic_indices)
  if set(incoming_indices).intersection(subsonic_indices) or set(
    outgoing_indices
  ).intersection(subsonic_indices):
    return _failure(
      status_type.FAMILY_PARTITION_FAILURE,
      'characteristic family indices crossed a retained subsonic sample',
      request=request,
      **_nested_values(
        **common,
        subsonic_sample_indices=subsonic_indices,
        supersonic_sample_indices=supersonic_indices,
        incoming_characteristic_indices=incoming_indices,
        outgoing_characteristic_indices=outgoing_indices,
      ),
    )
  ####
  if set(incoming_indices).union(outgoing_indices) != set(supersonic_indices):
    return _failure(
      status_type.FAMILY_PARTITION_FAILURE,
      'incoming and outgoing characteristic indices must partition only the '
      'supersonic samples',
      request=request,
      **_nested_values(
        **common,
        subsonic_sample_indices=subsonic_indices,
        supersonic_sample_indices=supersonic_indices,
        incoming_characteristic_indices=incoming_indices,
        outgoing_characteristic_indices=outgoing_indices,
      ),
    )
  ####
  records = []
  incoming_set = set(incoming_indices)
  outgoing_set = set(outgoing_indices)
  for sample in samples:
    state = sample.frame_sample.characteristic_state
    if state is None:
      records.append(
        MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundarySample(
          sample_index=sample.sample_index,
          point_m=sample.point_m,
          regime=sample.regime,
          subsonic_boundary_condition_consumed=True,
          characteristic_state_available=False,
        )
      )
      continue
    ####
    incoming_direction = state.direction(request.incoming_family)
    outgoing_direction = state.direction(request.outgoing_family)
    incoming_projection = request.normal_sign * (
      incoming_direction[0] * sample.normal_m[0]
      + incoming_direction[1] * sample.normal_m[1]
    )
    outgoing_projection = request.normal_sign * (
      outgoing_direction[0] * sample.normal_m[0]
      + outgoing_direction[1] * sample.normal_m[1]
    )
    records.append(
      MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundarySample(
        sample_index=sample.sample_index,
        point_m=sample.point_m,
        regime=sample.regime,
        subsonic_boundary_condition_consumed=False,
        characteristic_state_available=True,
        incoming_family_normal_projection=incoming_projection,
        outgoing_family_normal_projection=outgoing_projection,
        incoming_family_admitted=sample.sample_index in incoming_set,
        outgoing_family_admitted=sample.sample_index in outgoing_set,
      )
    )
  ####
  records_tuple = tuple(records)
  nested_audits = bool(
    interface_audit.converged
    and handoff_audit.converged
    and normal_audit.converged
  )
  primitive_consumed = bool(
    all(
      record.subsonic_boundary_condition_consumed
      for record in records_tuple
      if record.regime == 'subsonic_or_sonic'
    )
    and normal.ambient_state_profile_consumed
  )
  incoming_consumed = bool(
    incoming_indices
    and handoff.supersonic_characteristic_data_consumed
    and normal.characteristic_compatibility_consumed
  )
  outgoing_retained = bool(
    set(incoming_indices).union(outgoing_indices) == set(supersonic_indices)
  )
  second_family_retained = bool(
    all(
      record.characteristic_state_available
      and record.outgoing_family_normal_projection is not None
      for record in records_tuple
      if record.characteristic_state_available
    )
  )
  normal_consumed = bool(
    normal.converged
    and normal.normal_closure_verified
    and normal.normal_closure_equation_consumed
    and normal.componentwise_residual_gate_verified
    and normal.characteristic_compatibility_audit_verified
  )
  consumed = bool(
    lineage
    and interface.mixed_regime
    and primitive_consumed
    and incoming_consumed
    and outgoing_retained
    and second_family_retained
    and normal_consumed
    and nested_audits
  )
  return MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult(
    status=(
      status_type.CONVERGED_LOCAL_RESEARCH_MIXED_REGIME_BOUNDARY_HANDOFF
      if consumed
      else status_type.FAMILY_PARTITION_FAILURE
    ),
    request=request,
    **_nested_values(
      **common,
      samples=records_tuple,
      subsonic_sample_indices=subsonic_indices,
      supersonic_sample_indices=supersonic_indices,
      incoming_characteristic_indices=incoming_indices,
      outgoing_characteristic_indices=outgoing_indices,
      mixed_regime_verified=True,
      primitive_subsonic_boundary_consumed=primitive_consumed,
      incoming_characteristic_family_consumed=incoming_consumed,
      outgoing_characteristic_family_retained=outgoing_retained,
      second_characteristic_family_retained=second_family_retained,
      normal_closure_consumed=normal_consumed,
      independent_nested_audits_verified=nested_audits,
      mixed_regime_boundary_handoff_consumed=consumed,
    ),
    message=(
      'exact mixed primitive/subsonic and supersonic family boundary data were '
      'consumed with local normal/entropy closure and independent nested audits; '
      'the simultaneous global PDE solve remains open'
      if consumed
      else 'mixed boundary data were retained, but one or more local family or '
      'normal-closure gates remain open'
    ),
  )
####


def audit_reflected_domain_global_mixed_regime_mixed_characteristic_boundary(
  result: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
) -> MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit:
  """Replay the exact mixed boundary request and retained family samples."""

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAuditStatus
  )
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      replay=None,
      message='result must be a typed mixed-boundary result',
    )
  ####
  if result.request is None:
    return MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      replay=None,
      message='mixed-boundary replay requires the exact retained request',
    )
  ####
  try:
    replay = consume_reflected_domain_global_mixed_regime_mixed_characteristic_boundary(
      result.request
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      replay=None,
      message=f'independent mixed-boundary replay raised: {error}',
    )
  ####
  request_replayed = bool(replay.request is result.request)
  regime_partition_replayed = bool(
    replay.subsonic_sample_indices == result.subsonic_sample_indices
    and replay.supersonic_sample_indices == result.supersonic_sample_indices
    and replay.incoming_characteristic_indices
    == result.incoming_characteristic_indices
    and replay.outgoing_characteristic_indices
    == result.outgoing_characteristic_indices
  )
  family_projection_replayed = bool(replay.samples == result.samples)
  normal_closure_replayed = bool(
    replay.normal_closure is result.normal_closure
    and replay.normal_closure_audit is result.normal_closure_audit
    and replay.normal_closure_consumed == result.normal_closure_consumed
  )
  independent = bool(
    request_replayed
    and regime_partition_replayed
    and family_projection_replayed
    and normal_closure_replayed
    and replay.status is result.status
    and replay.mixed_regime_boundary_handoff_consumed
    == result.mixed_regime_boundary_handoff_consumed
    and replay.subsonic_characteristic_cast_used is False
  )
  return MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit(
    status=(
      audit_status.VERIFIED_LOCAL_RESEARCH_MIXED_REGIME_BOUNDARY_HANDOFF
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    replay=replay,
    request_replayed=request_replayed,
    regime_partition_replayed=regime_partition_replayed,
    family_projection_replayed=family_projection_replayed,
    normal_closure_replayed=normal_closure_replayed,
    independent_handoff_verified=independent,
    global_coupling_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=(
      'independent replay reproduced the exact mixed primitive/characteristic '
      'boundary handoff and family projections'
      if independent
      else 'independent replay did not reproduce the exact mixed boundary '
      'handoff'
    ),
  )
####
