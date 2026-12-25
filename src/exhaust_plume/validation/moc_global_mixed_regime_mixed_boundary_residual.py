"""Assemble a signed local residual for an exact mixed boundary handoff.

The mixed primitive/characteristic boundary contract is useful only when a
field update can compare a candidate trace against it.  This module provides
that comparison without pretending to solve the elliptic/hyperbolic field:
primitive density/pressure/velocity differences are retained at subsonic and
supersonic samples, both characteristic-family projection differences are
retained at supersonic samples, and the candidate's independently measured
normal mass/momentum/energy/entropy residuals are kept as physical closure
channels.

No interpolation, subsonic characteristic cast, pressure-only replacement,
global PDE solve, canonical promotion, or production claim is performed.
The result is a dimensioned local research residual that a future
solver-owned mixed-region update must consume.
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
from exhaust_plume.validation.moc_global_mixed_regime_mixed_characteristic_boundary import (
  MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit,
  MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_OPERATOR_ID',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_COMPONENTS',
  'MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualStatus',
  'MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualRequest',
  'MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualSample',
  'MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult',
  'MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit',
  'assemble_reflected_domain_global_mixed_regime_mixed_boundary_residual',
  'audit_reflected_domain_global_mixed_regime_mixed_boundary_residual',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-mixed-boundary-residual-v1'
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_COMPONENTS = (
  'primitive_density_kg_m3',
  'primitive_static_pressure_Pa',
  'primitive_normal_velocity_m_s',
  'primitive_tangential_velocity_m_s',
  'incoming_characteristic_projection',
  'outgoing_characteristic_projection',
  'normal_mass_flux_kg_m2_s',
  'normal_momentum_flux_Pa',
  'normal_tangential_momentum_flux_Pa',
  'normal_total_energy_flux_W_m2',
  'normal_entropy_proxy_flux',
)
_PRIMITIVE_COMPONENT_COUNT = 4
_NORMAL_COMPONENT_COUNT = 5
_COMPONENT_COUNT = len(
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_COMPONENTS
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


def _positive(name: str, value: object) -> float:
  numeric = _finite(name, value)
  if numeric <= 0.0:
    raise ValueError(f'{name} must be positive')
  ####
  return numeric
####


def _point(name: str, value: object) -> tuple[float, float]:
  try:
    point = tuple(float(item) for item in value)  # type: ignore[arg-type]
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain two finite coordinates') from error
  ####
  if len(point) != 2 or any(not isfinite(item) for item in point):
    raise ValueError(f'{name} must contain two finite coordinates')
  ####
  return point
####


def _vector(
  name: str,
  value: object,
  length: int,
  *,
  nonnegative: bool = False,
) -> tuple[float, ...]:
  try:
    vector = tuple(float(item) for item in value)  # type: ignore[arg-type]
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric values') from error
  ####
  if len(vector) != length or any(
    not isfinite(item) or (nonnegative and item < 0.0) for item in vector
  ):
    qualifier = 'finite nonnegative' if nonnegative else 'finite'
    raise ValueError(f'{name} must contain {length} {qualifier} values')
  ####
  return vector
####


class MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualStatus(
  str,
  Enum,
):
  """Typed outcomes of the local mixed-boundary residual assembly."""

  CONVERGED_LOCAL_RESEARCH_BOUNDARY_RESIDUAL = (
    'converged-local-research-mixed-boundary-residual'
  )
  INVALID_INPUT = 'invalid_input'
  TARGET_REQUIRED = 'mixed-boundary-residual-target-required'
  TARGET_AUDIT_REQUIRED = 'mixed-boundary-residual-target-audit-required'
  CANDIDATE_REQUIRED = 'mixed-boundary-residual-candidate-required'
  CANDIDATE_AUDIT_REQUIRED = 'mixed-boundary-residual-candidate-audit-required'
  NORMAL_CLOSURE_REQUIRED = 'mixed-boundary-residual-normal-closure-required'
  NORMAL_CLOSURE_AUDIT_REQUIRED = (
    'mixed-boundary-residual-normal-closure-audit-required'
  )
  LINEAGE_FAILURE = 'mixed-boundary-residual-lineage-failure'
  SAMPLE_ALIGNMENT_FAILURE = 'mixed-boundary-residual-sample-alignment-failure'
  REGIME_PARTITION_FAILURE = 'mixed-boundary-residual-regime-partition-failure'
  RESIDUAL_FAILURE = 'mixed-boundary-residual-assembly-failure'
####


class MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of independent local residual replay."""

  VERIFIED_LOCAL_RESEARCH_BOUNDARY_RESIDUAL = (
    'verified-local-research-mixed-boundary-residual'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'mixed-boundary-residual-audit-replay-failure'
  LINEAGE_FAILURE = 'mixed-boundary-residual-audit-lineage-failure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualRequest:
  """Exact target/candidate objects for one local residual assembly."""

  target_boundary: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult
  target_boundary_audit: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit
  candidate_interface: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult
  candidate_interface_audit: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit
  candidate_normal_closure: MocReflectedDomainGlobalMixedRegimeNormalClosureResult
  candidate_normal_closure_audit: MocReflectedDomainGlobalMixedRegimeNormalClosureAudit
  alignment_tolerance: float = 1.0e-8
  source: str = (
    'research-global-mixed-regime-mixed-boundary-residual-v1'
  )

  def __post_init__(self) -> None:
    for name, expected in (
      (
        'target_boundary',
        MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
      ),
      (
        'target_boundary_audit',
        MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit,
      ),
      (
        'candidate_interface',
        MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult,
      ),
      (
        'candidate_interface_audit',
        MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit,
      ),
      (
        'candidate_normal_closure',
        MocReflectedDomainGlobalMixedRegimeNormalClosureResult,
      ),
      (
        'candidate_normal_closure_audit',
        MocReflectedDomainGlobalMixedRegimeNormalClosureAudit,
      ),
    ):
      if not isinstance(getattr(self, name), expected):
        raise TypeError(f'{name} must retain its typed result or audit')
      ####
    ####
    tolerance = _positive('alignment_tolerance', self.alignment_tolerance)
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'alignment_tolerance', tolerance)
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_OPERATOR_ID
      ),
      'source': self.source,
      'alignment_tolerance': self.alignment_tolerance,
      'target_boundary_status': self.target_boundary.status.value,
      'target_boundary_audit_status': self.target_boundary_audit.status.value,
      'candidate_interface_status': self.candidate_interface.status.value,
      'candidate_interface_audit_status': (
        self.candidate_interface_audit.status.value
      ),
      'candidate_normal_closure_status': self.candidate_normal_closure.status.value,
      'candidate_normal_closure_audit_status': (
        self.candidate_normal_closure_audit.status.value
      ),
      'target_boundary_converged': self.target_boundary.converged,
      'target_boundary_audit_converged': self.target_boundary_audit.converged,
      'candidate_interface_converged': self.candidate_interface.converged,
      'candidate_interface_audit_converged': (
        self.candidate_interface_audit.converged
      ),
      'candidate_normal_closure_converged': self.candidate_normal_closure.converged,
      'candidate_normal_closure_audit_converged': (
        self.candidate_normal_closure_audit.converged
      ),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualSample:
  """One exact local primitive/characteristic/normal residual sample."""

  sample_index: int
  point_m: tuple[float, float]
  regime: str
  primitive_residuals: tuple[float, float, float, float]
  incoming_characteristic_residual: float | None
  outgoing_characteristic_residual: float | None
  normal_closure_residuals: tuple[float, float, float, float, float]
  primitive_boundary_retained: bool
  incoming_characteristic_retained: bool
  outgoing_characteristic_retained: bool

  def __post_init__(self) -> None:
    if (
      isinstance(self.sample_index, bool)
      or not isinstance(self.sample_index, int)
      or self.sample_index < 0
    ):
      raise ValueError('sample_index must be a nonnegative integer')
    ####
    point = _point('point_m', self.point_m)
    regime = str(self.regime)
    if not regime:
      raise ValueError('regime must be non-empty')
    ####
    primitive = _vector(
      'primitive_residuals',
      self.primitive_residuals,
      _PRIMITIVE_COMPONENT_COUNT,
    )
    normal = _vector(
      'normal_closure_residuals',
      self.normal_closure_residuals,
      _NORMAL_COMPONENT_COUNT,
      nonnegative=True,
    )
    for name in (
      'primitive_boundary_retained',
      'incoming_characteristic_retained',
      'outgoing_characteristic_retained',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    for name in (
      'incoming_characteristic_residual',
      'outgoing_characteristic_residual',
    ):
      value = getattr(self, name)
      if value is not None:
        object.__setattr__(self, name, _finite(name, value))
      ####
    ####
    if self.regime == 'subsonic_or_sonic':
      if not self.primitive_boundary_retained:
        raise ValueError('subsonic samples must retain primitive boundary data')
      ####
      if (
        self.incoming_characteristic_residual is not None
        or self.outgoing_characteristic_residual is not None
      ):
        raise ValueError('subsonic samples cannot retain characteristic residuals')
      ####
    ####
    if self.regime == 'supersonic':
      if (
        self.incoming_characteristic_residual is None
        or self.outgoing_characteristic_residual is None
      ):
        raise ValueError('supersonic samples must retain both family residuals')
      ####
      if (
        not self.incoming_characteristic_retained
        or not self.outgoing_characteristic_retained
      ):
        raise ValueError(
          'supersonic samples must retain both admitted family flags'
        )
      ####
    ####
    object.__setattr__(self, 'point_m', point)
    object.__setattr__(self, 'regime', regime)
    object.__setattr__(self, 'primitive_residuals', primitive)
    object.__setattr__(self, 'normal_closure_residuals', normal)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'sample_index': self.sample_index,
      'point_m': self.point_m,
      'regime': self.regime,
      'primitive_residuals': self.primitive_residuals,
      'incoming_characteristic_residual': self.incoming_characteristic_residual,
      'outgoing_characteristic_residual': self.outgoing_characteristic_residual,
      'normal_closure_residuals': self.normal_closure_residuals,
      'primitive_boundary_retained': self.primitive_boundary_retained,
      'incoming_characteristic_retained': self.incoming_characteristic_retained,
      'outgoing_characteristic_retained': self.outgoing_characteristic_retained,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult:
  """A dimensioned local residual below the global-PDE claim ceiling."""

  status: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualStatus
  request: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualRequest | None
  samples: tuple[MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualSample, ...] = ()
  subsonic_sample_indices: tuple[int, ...] = ()
  supersonic_sample_indices: tuple[int, ...] = ()
  incoming_characteristic_indices: tuple[int, ...] = ()
  outgoing_characteristic_indices: tuple[int, ...] = ()
  component_names: tuple[str, ...] = (
    MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_COMPONENTS
  )
  component_residual_vector: tuple[float, ...] = ()
  mixed_boundary_consumed: bool = False
  candidate_interface_consumed: bool = False
  candidate_normal_closure_consumed: bool = False
  family_residuals_assembled: bool = False
  normal_residuals_assembled: bool = False
  independent_nested_audits_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualStatus,
    ):
      raise TypeError('status must be a typed mixed-boundary residual status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualRequest,
    ):
      raise TypeError('request must be a typed mixed-boundary residual request')
    ####
    samples = tuple(self.samples)
    if any(
      not isinstance(
        sample,
        MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualSample,
      )
      for sample in samples
    ):
      raise TypeError('samples must contain typed mixed-boundary residual samples')
    ####
    indices = tuple(
      tuple(int(index) for index in getattr(self, name))
      for name in (
        'subsonic_sample_indices',
        'supersonic_sample_indices',
        'incoming_characteristic_indices',
        'outgoing_characteristic_indices',
      )
    )
    if any(
      index < 0 or len(set(group)) != len(group)
      for group in indices
      for index in group
    ):
      raise ValueError('sample index partitions must be unique and nonnegative')
    ####
    component_names = tuple(str(name) for name in self.component_names)
    if component_names != (
      MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_COMPONENTS
    ):
      raise ValueError('component_names must retain the mixed-boundary contract')
    ####
    component_vector = _vector(
      'component_residual_vector',
      self.component_residual_vector,
      _COMPONENT_COUNT,
      nonnegative=True,
    ) if self.component_residual_vector else ()
    for name in (
      'mixed_boundary_consumed',
      'candidate_interface_consumed',
      'candidate_normal_closure_consumed',
      'family_residuals_assembled',
      'normal_residuals_assembled',
      'independent_nested_audits_verified',
      'canonical_free_boundary_verified',
      'global_coupling_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.canonical_free_boundary_verified or self.global_coupling_verified:
      raise ValueError('mixed-boundary residual cannot claim global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('mixed-boundary residual must remain promotion-blocked')
    ####
    if self.mixed_boundary_consumed and not (
      self.candidate_interface_consumed
      and self.candidate_normal_closure_consumed
      and self.family_residuals_assembled
      and self.normal_residuals_assembled
      and self.independent_nested_audits_verified
    ):
      raise ValueError('mixed-boundary consumption requires every assembly gate')
    ####
    object.__setattr__(self, 'samples', samples)
    for name, value in zip(
      (
        'subsonic_sample_indices',
        'supersonic_sample_indices',
        'incoming_characteristic_indices',
        'outgoing_characteristic_indices',
      ),
      indices,
      strict=True,
    ):
      object.__setattr__(self, name, value)
    ####
    object.__setattr__(self, 'component_names', component_names)
    object.__setattr__(self, 'component_residual_vector', component_vector)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualStatus
      .CONVERGED_LOCAL_RESEARCH_BOUNDARY_RESIDUAL
      and self.mixed_boundary_consumed
      and self.component_residual_vector
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'samples': tuple(sample.as_report() for sample in self.samples),
      'subsonic_sample_indices': self.subsonic_sample_indices,
      'supersonic_sample_indices': self.supersonic_sample_indices,
      'incoming_characteristic_indices': self.incoming_characteristic_indices,
      'outgoing_characteristic_indices': self.outgoing_characteristic_indices,
      'component_names': self.component_names,
      'component_residual_vector': self.component_residual_vector,
      'mixed_boundary_consumed': self.mixed_boundary_consumed,
      'candidate_interface_consumed': self.candidate_interface_consumed,
      'candidate_normal_closure_consumed': self.candidate_normal_closure_consumed,
      'family_residuals_assembled': self.family_residuals_assembled,
      'normal_residuals_assembled': self.normal_residuals_assembled,
      'independent_nested_audits_verified': self.independent_nested_audits_verified,
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'request': None if self.request is None else self.request.as_report(),
      'claim_status': (
        'research-only dimensioned mixed primitive/characteristic boundary '
        'residual; a solver-owned mixed-region field update and external '
        'validation remain open'
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit:
  """Independent replay evidence for the local residual assembly."""

  status: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult | None
  request_replayed: bool = False
  sample_partition_replayed: bool = False
  residual_vector_replayed: bool = False
  independent_residual_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAuditStatus,
    ):
      raise TypeError('status must be a typed mixed-boundary residual audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
    ):
      raise TypeError('candidate must retain a typed mixed-boundary residual result')
    ####
    for name in (
      'request_replayed',
      'sample_partition_replayed',
      'residual_vector_replayed',
      'independent_residual_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('mixed-boundary residual audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAuditStatus
      .VERIFIED_LOCAL_RESEARCH_BOUNDARY_RESIDUAL
      and self.independent_residual_verified
      and self.candidate is not None
      and self.candidate.converged
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'sample_partition_replayed': self.sample_partition_replayed,
      'residual_vector_replayed': self.residual_vector_replayed,
      'independent_residual_verified': self.independent_residual_verified,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualRequest | None = None,
  **values: Any,
) -> MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult:
  return MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult(
    status=status,
    request=request,
    message=message,
    **values,
  )
####


def assemble_reflected_domain_global_mixed_regime_mixed_boundary_residual(
  request: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualRequest,
) -> MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult:
  """Assemble exact local primitive, characteristic, and normal residuals."""

  status_type = MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualRequest,
  ):
    return _failure(
      status_type.INVALID_INPUT,
      'request must be a typed mixed-boundary residual request',
    )
  ####
  target = request.target_boundary
  target_audit = request.target_boundary_audit
  candidate_interface = request.candidate_interface
  candidate_interface_audit = request.candidate_interface_audit
  candidate_normal = request.candidate_normal_closure
  candidate_normal_audit = request.candidate_normal_closure_audit
  if not target.converged:
    return _failure(
      status_type.TARGET_REQUIRED,
      'mixed-boundary residual assembly requires a converged target handoff',
      request=request,
    )
  ####
  if not (target_audit.converged and target_audit.candidate is target):
    return _failure(
      status_type.TARGET_AUDIT_REQUIRED,
      'mixed-boundary residual assembly requires the independent target audit',
      request=request,
    )
  ####
  if not candidate_interface.converged:
    return _failure(
      status_type.CANDIDATE_REQUIRED,
      'mixed-boundary residual assembly requires a converged candidate interface',
      request=request,
    )
  ####
  if not (
    candidate_interface_audit.converged
    and candidate_interface_audit.candidate is candidate_interface
  ):
    return _failure(
      status_type.CANDIDATE_AUDIT_REQUIRED,
      'mixed-boundary residual assembly requires the independent candidate '
      'interface audit',
      request=request,
    )
  ####
  if not candidate_normal.converged:
    return _failure(
      status_type.NORMAL_CLOSURE_REQUIRED,
      'mixed-boundary residual assembly requires a converged candidate normal closure',
      request=request,
    )
  ####
  if not (
    candidate_normal_audit.converged
    and candidate_normal_audit.candidate is candidate_normal
  ):
    return _failure(
      status_type.NORMAL_CLOSURE_AUDIT_REQUIRED,
      'mixed-boundary residual assembly requires the independent candidate '
      'normal-closure audit',
      request=request,
    )
  ####
  target_interface = target.transonic_interface
  target_normal = target.normal_closure
  if target_interface is None or target_normal is None:
    return _failure(
      status_type.LINEAGE_FAILURE,
      'target handoff retained no exact interface or normal closure',
      request=request,
    )
  ####
  if not (
    target.transonic_interface_audit is not None
    and target.normal_closure_audit is not None
    and target.transonic_interface_audit.candidate is target_interface
    and target.normal_closure_audit.candidate is target_normal
  ):
    return _failure(
      status_type.LINEAGE_FAILURE,
      'target handoff did not retain exact nested interface/normal lineage',
      request=request,
    )
  ####
  target_samples = tuple(target_interface.flux_samples)
  candidate_samples = tuple(candidate_interface.flux_samples)
  if len(target_samples) != len(candidate_samples) or tuple(
    sample.sample_index for sample in target_samples
  ) != tuple(sample.sample_index for sample in candidate_samples):
    return _failure(
      status_type.SAMPLE_ALIGNMENT_FAILURE,
      'candidate interface samples do not retain the target sample index frame',
      request=request,
    )
  ####
  target_subsonic = tuple(target.subsonic_sample_indices)
  target_supersonic = tuple(target.supersonic_sample_indices)
  candidate_subsonic = tuple(
    sample.sample_index
    for sample in candidate_samples
    if sample.frame_sample.characteristic_state is None
  )
  candidate_supersonic = tuple(
    sample.sample_index
    for sample in candidate_samples
    if sample.frame_sample.characteristic_state is not None
  )
  if (candidate_subsonic, candidate_supersonic) != (
    target_subsonic,
    target_supersonic,
  ):
    return _failure(
      status_type.REGIME_PARTITION_FAILURE,
      'candidate interface did not retain the target primitive/supersonic '
      'regime partition',
      request=request,
    )
  ####
  candidate_normal_by_index = {
    sample.sample_index: sample for sample in candidate_normal.closure_samples
  }
  target_normal_indices = tuple(
    sample.sample_index for sample in target_normal.closure_samples
  )
  candidate_normal_indices = tuple(
    sample.sample_index for sample in candidate_normal.closure_samples
  )
  if target_normal_indices != candidate_normal_indices:
    return _failure(
      status_type.SAMPLE_ALIGNMENT_FAILURE,
      'candidate normal closure does not retain the target closure sample frame',
      request=request,
    )
  ####
  incoming_set = set(target.incoming_characteristic_indices)
  outgoing_set = set(target.outgoing_characteristic_indices)
  request_boundary = target.request
  if request_boundary is None:
    return _failure(
      status_type.LINEAGE_FAILURE,
      'target handoff retained no family or normal-sign request',
      request=request,
    )
  ####
  records = []
  primitive_by_component: list[list[float]] = [
    [] for _ in range(_PRIMITIVE_COMPONENT_COUNT)
  ]
  incoming_residuals: list[float] = []
  outgoing_residuals: list[float] = []
  normal_by_component: list[list[float]] = [
    [] for _ in range(_NORMAL_COMPONENT_COUNT)
  ]
  for target_sample, candidate_sample in zip(
    target_samples,
    candidate_samples,
    strict=True,
  ):
    if any(
      abs(left - right) > request.alignment_tolerance
      for left, right in zip(
        (*target_sample.point_m, *target_sample.normal_m),
        (*candidate_sample.point_m, *candidate_sample.normal_m),
        strict=True,
      )
    ):
      return _failure(
        status_type.SAMPLE_ALIGNMENT_FAILURE,
        'candidate interface geometry does not align with the exact target '
        'frame; no interpolation was attempted',
        request=request,
      )
    ####
    target_frame = target_sample.frame_sample
    candidate_frame = candidate_sample.frame_sample
    primitive_residuals = (
      candidate_frame.density_kg_m3 - target_frame.density_kg_m3,
      candidate_sample.static_pressure_Pa - target_sample.static_pressure_Pa,
      candidate_sample.normal_velocity_m_s - target_sample.normal_velocity_m_s,
      candidate_sample.tangential_velocity_m_s
      - target_sample.tangential_velocity_m_s,
    )
    for index, value in enumerate(primitive_residuals):
      primitive_by_component[index].append(abs(value))
    ####
    incoming_residual = None
    outgoing_residual = None
    if candidate_frame.characteristic_state is not None:
      incoming_direction = candidate_frame.characteristic_state.direction(
        request_boundary.incoming_family
      )
      outgoing_direction = candidate_frame.characteristic_state.direction(
        request_boundary.outgoing_family
      )
      candidate_incoming_projection = request_boundary.normal_sign * (
        incoming_direction[0] * candidate_sample.normal_m[0]
        + incoming_direction[1] * candidate_sample.normal_m[1]
      )
      candidate_outgoing_projection = request_boundary.normal_sign * (
        outgoing_direction[0] * candidate_sample.normal_m[0]
        + outgoing_direction[1] * candidate_sample.normal_m[1]
      )
      target_boundary_sample = next(
        sample
        for sample in target.samples
        if sample.sample_index == target_sample.sample_index
      )
      if (
        target_boundary_sample.incoming_family_normal_projection is None
        or target_boundary_sample.outgoing_family_normal_projection is None
      ):
        return _failure(
          status_type.LINEAGE_FAILURE,
          'target supersonic sample retained no family projections',
          request=request,
        )
      ####
      incoming_residual = (
        candidate_incoming_projection
        - target_boundary_sample.incoming_family_normal_projection
      )
      outgoing_residual = (
        candidate_outgoing_projection
        - target_boundary_sample.outgoing_family_normal_projection
      )
      incoming_residuals.append(abs(incoming_residual))
      outgoing_residuals.append(abs(outgoing_residual))
    ####
    closure_sample = candidate_normal_by_index.get(candidate_sample.sample_index)
    if closure_sample is None:
      return _failure(
        status_type.SAMPLE_ALIGNMENT_FAILURE,
        'candidate normal closure omitted an interface sample',
        request=request,
      )
    ####
    normal_residuals = closure_sample.component_residuals
    for index, value in enumerate(normal_residuals):
      normal_by_component[index].append(value)
    ####
    records.append(
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualSample(
        sample_index=target_sample.sample_index,
        point_m=target_sample.point_m,
        regime=target_sample.regime,
        primitive_residuals=primitive_residuals,
        incoming_characteristic_residual=incoming_residual,
        outgoing_characteristic_residual=outgoing_residual,
        normal_closure_residuals=normal_residuals,
        primitive_boundary_retained=(
          target_sample.sample_index in set(target_subsonic)
        ),
        incoming_characteristic_retained=(
          target_sample.sample_index in incoming_set
        ),
        outgoing_characteristic_retained=(
          target_sample.sample_index in outgoing_set
        ),
      )
    )
  ####
  if not records or not incoming_residuals or not outgoing_residuals:
    return _failure(
      status_type.RESIDUAL_FAILURE,
      'mixed-boundary residual assembly retained no complete mixed family '
      'residual channels',
      request=request,
    )
  ####
  component_vector = tuple(
    max(values, default=0.0)
    for values in (
      *primitive_by_component,
      incoming_residuals,
      outgoing_residuals,
      *normal_by_component,
    )
  )
  nested_audits = bool(
    target_audit.converged
    and candidate_interface_audit.converged
    and candidate_normal_audit.converged
  )
  return MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult(
    status=status_type.CONVERGED_LOCAL_RESEARCH_BOUNDARY_RESIDUAL,
    request=request,
    samples=tuple(records),
    subsonic_sample_indices=target_subsonic,
    supersonic_sample_indices=target_supersonic,
    incoming_characteristic_indices=tuple(target.incoming_characteristic_indices),
    outgoing_characteristic_indices=tuple(target.outgoing_characteristic_indices),
    component_residual_vector=component_vector,
    mixed_boundary_consumed=True,
    candidate_interface_consumed=True,
    candidate_normal_closure_consumed=True,
    family_residuals_assembled=True,
    normal_residuals_assembled=True,
    independent_nested_audits_verified=nested_audits,
    message=(
      'exact primitive, incoming/outgoing characteristic, and normal-closure '
      'residuals were assembled on the shared sample frame; mixed-region field '
      'solve and production promotion remain open'
    ),
  )
####


def audit_reflected_domain_global_mixed_regime_mixed_boundary_residual(
  candidate: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
) -> MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit:
  """Replay the exact local residual request and compare all retained data."""

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAuditStatus
  )
  if not isinstance(
    candidate,
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      message='candidate must be a typed mixed-boundary residual result',
    )
  ####
  if candidate.request is None:
    return MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=candidate,
      message='candidate retained no request for replay',
    )
  ####
  try:
    replay = assemble_reflected_domain_global_mixed_regime_mixed_boundary_residual(
      candidate.request
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=candidate,
      message=f'mixed-boundary residual replay raised: {error}',
    )
  ####
  request_replayed = bool(replay.request is candidate.request)
  sample_partition_replayed = bool(
    replay.samples == candidate.samples
    and replay.subsonic_sample_indices == candidate.subsonic_sample_indices
    and replay.supersonic_sample_indices == candidate.supersonic_sample_indices
    and replay.incoming_characteristic_indices
    == candidate.incoming_characteristic_indices
    and replay.outgoing_characteristic_indices
    == candidate.outgoing_characteristic_indices
  )
  residual_vector_replayed = bool(
    replay.component_residual_vector == candidate.component_residual_vector
    and replay.component_names == candidate.component_names
  )
  independent = bool(
    request_replayed
    and sample_partition_replayed
    and residual_vector_replayed
    and replay.status is candidate.status
    and replay.mixed_boundary_consumed
    == candidate.mixed_boundary_consumed
    and replay.independent_nested_audits_verified
    == candidate.independent_nested_audits_verified
  )
  return MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit(
    status=(
      audit_status.VERIFIED_LOCAL_RESEARCH_BOUNDARY_RESIDUAL
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=candidate,
    request_replayed=request_replayed,
    sample_partition_replayed=sample_partition_replayed,
    residual_vector_replayed=residual_vector_replayed,
    independent_residual_verified=independent,
    message=(
      'independent replay reproduced the exact mixed-boundary residual '
      'samples, family partitions, and component vector'
      if independent
      else 'independent replay did not reproduce the mixed-boundary residual'
    ),
  )
####
