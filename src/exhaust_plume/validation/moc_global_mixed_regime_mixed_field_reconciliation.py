"""Research-only reconciliation evidence for one fresh mixed-regime field.

The interface-strip Euler equation already retains fresh cell-centered states,
cell geometry, conservative residual channels, and target-cell entropy logs.
The mixed-boundary residual separately retains primitive, C+/C-, and normal
closure channels.  This module binds those exact objects into one residual
packet so a future solver-owned mixed-region update can admit or reject a
candidate component by component.

No conservative state is projected onto a target entropy, no subsonic state is
cast into a characteristic state, and no global/free-boundary claim is made.
An open channel remains visible in the result and blocks the reconciliation
gate.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite, log, sqrt
from typing import Any

from exhaust_plume.models.moc.global_mixed_regime_upstream_state_equation import (
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit,
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
)
from exhaust_plume.validation.moc_global_mixed_regime_mixed_boundary_residual import (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_COMPONENTS,
  MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit,
  MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_RECONCILIATION_OPERATOR_ID',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_RECONCILIATION_CHANNELS',
  'MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationStatus',
  'MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest',
  'MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult',
  'MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit',
  'assemble_reflected_domain_global_mixed_regime_mixed_field_reconciliation',
  'audit_reflected_domain_global_mixed_regime_mixed_field_reconciliation',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_RECONCILIATION_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-mixed-field-reconciliation-v1'
)
_FIELD_CHANNELS = (
  'field_density_log_residual',
  'field_static_pressure_log_residual',
  'field_normal_velocity_residual',
  'field_tangential_velocity_residual',
  'field_entropy_log_residual',
  'field_euler_mass',
  'field_euler_streamwise_momentum',
  'field_euler_transverse_momentum',
  'field_euler_energy',
  'field_euler_maximum',
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_RECONCILIATION_CHANNELS = (
  _FIELD_CHANNELS
  + tuple(
    f'mixed_boundary_{name}'
    for name in MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_COMPONENTS
  )
)


class MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationStatus(
  str,
  Enum,
):
  """Typed outcomes of one fresh-field residual reconciliation."""

  CONVERGED_RESEARCH_MIXED_FIELD_RECONCILIATION = (
    'converged-research-mixed-field-reconciliation'
  )
  COMPLETED_RESEARCH_MIXED_FIELD_RECONCILIATION_WITH_OPEN_CHANNELS = (
    'completed-research-mixed-field-reconciliation-with-open-channels'
  )
  INVALID_INPUT = 'invalid_input'
  FIELD_REQUIRED = 'mixed-field-reconciliation-field-required'
  FIELD_AUDIT_REQUIRED = 'mixed-field-reconciliation-field-audit-required'
  MIXED_BOUNDARY_RESIDUAL_REQUIRED = (
    'mixed-field-reconciliation-mixed-boundary-residual-required'
  )
  MIXED_BOUNDARY_RESIDUAL_AUDIT_REQUIRED = (
    'mixed-field-reconciliation-mixed-boundary-residual-audit-required'
  )
  LINEAGE_FAILURE = 'mixed-field-reconciliation-lineage-failure'
  THERMODYNAMIC_FAILURE = 'mixed-field-reconciliation-thermodynamic-failure'
  CHANNEL_FAILURE = 'mixed-field-reconciliation-channel-failure'
####


class MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of an independent reconciliation replay."""

  VERIFIED_RESEARCH_MIXED_FIELD_RECONCILIATION = (
    'verified-research-mixed-field-reconciliation'
  )
  VERIFIED_RESEARCH_MIXED_FIELD_RECONCILIATION_WITH_OPEN_CHANNELS = (
    'verified-research-mixed-field-reconciliation-with-open-channels'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'mixed-field-reconciliation-audit-replay-failure'
  LINEAGE_FAILURE = 'mixed-field-reconciliation-audit-lineage-failure'
####


def _positive(name: str, value: object) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _finite_vector(value: object, name: str) -> tuple[float, ...]:
  try:
    result = tuple(float(item) for item in value)  # type: ignore[arg-type]
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric values') from error
  ####
  if any(not isfinite(item) for item in result):
    raise ValueError(f'{name} must contain finite values')
  ####
  return result
####


def _state(value: object, name: str) -> tuple[float, float, float, float]:
  result = _finite_vector(value, name)
  if len(result) != 4:
    raise ValueError(f'{name} must contain four conservative components')
  ####
  return result  # type: ignore[return-value]
####


def _primitive(
  state: tuple[float, float, float, float],
  gamma: float,
  gas_constant: float,
) -> tuple[float, float, float, float, float, float]:
  density, momentum_x, momentum_y, energy = state
  if density <= 0.0 or energy <= 0.0:
    raise ValueError('conservative state density and energy must be positive')
  ####
  velocity_x = momentum_x / density
  velocity_y = momentum_y / density
  pressure = (gamma - 1.0) * (
    energy - 0.5 * density * (velocity_x * velocity_x + velocity_y * velocity_y)
  )
  if not isfinite(pressure) or pressure <= 0.0:
    raise ValueError('conservative state pressure must be positive')
  ####
  temperature = pressure / (density * gas_constant)
  sound_speed = sqrt(gamma * pressure / density)
  entropy_proxy = pressure / density**gamma
  if (
    not isfinite(temperature)
    or temperature <= 0.0
    or not isfinite(sound_speed)
    or not isfinite(entropy_proxy)
    or entropy_proxy <= 0.0
  ):
    raise ValueError('conservative state thermodynamics must be finite and positive')
  ####
  return density, velocity_x, velocity_y, pressure, sound_speed, entropy_proxy
####


def _cell_center(cell: object) -> tuple[float, float]:
  points = tuple((float(point[0]), float(point[1])) for point in cell)  # type: ignore[index]
  if len(points) != 4 or any(not isfinite(value) for point in points for value in point):
    raise ValueError('field cells must contain four finite vertices')
  ####
  return (
    sum(point[0] for point in points) / 4.0,
    sum(point[1] for point in points) / 4.0,
  )
####


def _target_frame_vectors(
  points: tuple[tuple[float, float], ...],
  index: int,
) -> tuple[float, float, float, float]:
  first = points[index]
  second = points[index + 1]
  tangent_x = second[0] - first[0]
  tangent_y = second[1] - first[1]
  length = hypot(tangent_x, tangent_y)
  if not isfinite(length) or length <= 0.0:
    raise ValueError('target field segment must have positive length')
  ####
  tangent = (tangent_x / length, tangent_y / length)
  normal = (-tangent[1], tangent[0])
  return normal[0], normal[1], tangent[0], tangent[1]
####


def _relative_velocity_residual(actual: float, target: float, sound_speed: float) -> float:
  return abs(actual - target) / max(abs(target), abs(sound_speed), 1.0)
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest:
  """Exact field and mixed-boundary objects for one residual packet."""

  field: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult
  field_audit: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit
  mixed_boundary_residual: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult
  mixed_boundary_residual_audit: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit
  primitive_tolerance: float = 1.0e-6
  entropy_tolerance: float = 1.0e-8
  boundary_residual_tolerance: float = 1.0e-8
  source: str = 'research-global-mixed-regime-mixed-field-reconciliation-v1'

  def __post_init__(self) -> None:
    if not isinstance(
      self.field,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
    ):
      raise TypeError('field must be a typed upstream state-equation result')
    ####
    if not isinstance(
      self.field_audit,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit,
    ):
      raise TypeError('field_audit must be a typed upstream state-equation audit')
    ####
    if not isinstance(
      self.mixed_boundary_residual,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
    ):
      raise TypeError('mixed_boundary_residual must be a typed residual result')
    ####
    if not isinstance(
      self.mixed_boundary_residual_audit,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit,
    ):
      raise TypeError(
        'mixed_boundary_residual_audit must be a typed residual audit'
      )
    ####
    for name in (
      'primitive_tolerance',
      'entropy_tolerance',
      'boundary_residual_tolerance',
    ):
      object.__setattr__(self, name, _positive(name, getattr(self, name)))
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
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_RECONCILIATION_OPERATOR_ID
      ),
      'source': self.source,
      'primitive_tolerance': self.primitive_tolerance,
      'entropy_tolerance': self.entropy_tolerance,
      'boundary_residual_tolerance': self.boundary_residual_tolerance,
      'field_status': self.field.status.value,
      'field_audit_status': self.field_audit.status.value,
      'mixed_boundary_residual_status': self.mixed_boundary_residual.status.value,
      'mixed_boundary_residual_audit_status': (
        self.mixed_boundary_residual_audit.status.value
      ),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult:
  """One exact fresh-field residual packet below promotion."""

  status: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationStatus
  request: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest | None
  cell_centers_m: tuple[tuple[float, float], ...] = ()
  primitive_residuals_by_cell: tuple[tuple[float, float, float, float], ...] = ()
  entropy_log_residuals_by_cell: tuple[float, ...] = ()
  euler_residuals_by_cell: tuple[tuple[float, ...], ...] = ()
  field_residual_vector: tuple[float, ...] = ()
  mixed_boundary_residual_vector: tuple[float, ...] = ()
  combined_residual_vector: tuple[float, ...] = ()
  field_consumed: bool = False
  field_audit_verified: bool = False
  mixed_boundary_residual_consumed: bool = False
  mixed_boundary_residual_audit_verified: bool = False
  primitive_reconstructed: bool = False
  entropy_target_verified: bool = False
  euler_residuals_verified: bool = False
  mixed_boundary_channels_verified: bool = False
  componentwise_reconciliation_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationStatus,
    ):
      raise TypeError('status must be a typed mixed-field reconciliation status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest,
    ):
      raise TypeError('request must be a typed mixed-field reconciliation request')
    ####
    centers = tuple(
      (float(point[0]), float(point[1])) for point in self.cell_centers_m
    )
    if any(not isfinite(value) for point in centers for value in point):
      raise ValueError('cell_centers_m must contain finite points')
    ####
    primitive = tuple(
      tuple(float(value) for value in row)
      for row in self.primitive_residuals_by_cell
    )
    if any(
      len(row) != 4 or any(not isfinite(value) or value < 0.0 for value in row)
      for row in primitive
    ):
      raise ValueError('primitive_residuals_by_cell must contain nonnegative four-tuples')
    ####
    entropy = _finite_vector(
      self.entropy_log_residuals_by_cell,
      'entropy_log_residuals_by_cell',
    )
    euler = tuple(
      tuple(float(value) for value in row)
      for row in self.euler_residuals_by_cell
    )
    if any(
      len(row) != 5 or any(not isfinite(value) or value < 0.0 for value in row)
      for row in euler
    ):
      raise ValueError('euler_residuals_by_cell must contain nonnegative five-tuples')
    ####
    for name in (
      'field_residual_vector',
      'mixed_boundary_residual_vector',
      'combined_residual_vector',
    ):
      values = _finite_vector(getattr(self, name), name)
      if any(value < 0.0 for value in values):
        raise ValueError(f'{name} must contain nonnegative values')
      ####
      object.__setattr__(self, name, values)
    ####
    for name in (
      'field_consumed',
      'field_audit_verified',
      'mixed_boundary_residual_consumed',
      'mixed_boundary_residual_audit_verified',
      'primitive_reconstructed',
      'entropy_target_verified',
      'euler_residuals_verified',
      'mixed_boundary_channels_verified',
      'componentwise_reconciliation_verified',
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
      raise ValueError('mixed-field reconciliation cannot claim global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('mixed-field reconciliation must remain promotion-blocked')
    ####
    object.__setattr__(self, 'cell_centers_m', centers)
    object.__setattr__(self, 'primitive_residuals_by_cell', primitive)
    object.__setattr__(self, 'entropy_log_residuals_by_cell', entropy)
    object.__setattr__(self, 'euler_residuals_by_cell', euler)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationStatus
      .CONVERGED_RESEARCH_MIXED_FIELD_RECONCILIATION
      and self.field_consumed
      and self.field_audit_verified
      and self.mixed_boundary_residual_consumed
      and self.mixed_boundary_residual_audit_verified
      and self.primitive_reconstructed
      and self.entropy_target_verified
      and self.euler_residuals_verified
      and self.mixed_boundary_channels_verified
      and self.componentwise_reconciliation_verified
      and self.combined_residual_vector
    )
  ####

  @property
  def channel_names(self) -> tuple[str, ...]:
    return MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_RECONCILIATION_CHANNELS
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_RECONCILIATION_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'channel_names': self.channel_names,
      'cell_centers_m': self.cell_centers_m,
      'primitive_residuals_by_cell': self.primitive_residuals_by_cell,
      'entropy_log_residuals_by_cell': self.entropy_log_residuals_by_cell,
      'euler_residuals_by_cell': self.euler_residuals_by_cell,
      'field_residual_vector': self.field_residual_vector,
      'mixed_boundary_residual_vector': self.mixed_boundary_residual_vector,
      'combined_residual_vector': self.combined_residual_vector,
      'field_consumed': self.field_consumed,
      'field_audit_verified': self.field_audit_verified,
      'mixed_boundary_residual_consumed': self.mixed_boundary_residual_consumed,
      'mixed_boundary_residual_audit_verified': (
        self.mixed_boundary_residual_audit_verified
      ),
      'primitive_reconstructed': self.primitive_reconstructed,
      'entropy_target_verified': self.entropy_target_verified,
      'euler_residuals_verified': self.euler_residuals_verified,
      'mixed_boundary_channels_verified': self.mixed_boundary_channels_verified,
      'componentwise_reconciliation_verified': (
        self.componentwise_reconciliation_verified
      ),
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'request': None if self.request is None else self.request.as_report(),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit:
  """Independent replay evidence for one residual packet."""

  status: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult | None
  replay: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult | None
  field_replayed: bool = False
  mixed_boundary_residual_replayed: bool = False
  channel_vectors_replayed: bool = False
  independent_reconciliation_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAuditStatus,
    ):
      raise TypeError('status must be a typed mixed-field reconciliation audit status')
    ####
    for name in ('candidate', 'replay'):
      value = getattr(self, name)
      if value is not None and not isinstance(
        value,
        MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult,
      ):
        raise TypeError(f'{name} must be a typed mixed-field reconciliation result')
      ####
    ####
    for name in (
      'field_replayed',
      'mixed_boundary_residual_replayed',
      'channel_vectors_replayed',
      'independent_reconciliation_verified',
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
      raise ValueError('mixed-field reconciliation audit cannot claim global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('mixed-field reconciliation audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      in {
        MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAuditStatus
        .VERIFIED_RESEARCH_MIXED_FIELD_RECONCILIATION,
        MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAuditStatus
        .VERIFIED_RESEARCH_MIXED_FIELD_RECONCILIATION_WITH_OPEN_CHANNELS,
      }
      and self.independent_reconciliation_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_RECONCILIATION_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'field_replayed': self.field_replayed,
      'mixed_boundary_residual_replayed': self.mixed_boundary_residual_replayed,
      'channel_vectors_replayed': self.channel_vectors_replayed,
      'independent_reconciliation_verified': (
        self.independent_reconciliation_verified
      ),
      'canonical_free_boundary_verified': False,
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
  status: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest | None = None,
  **values: Any,
) -> MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult:
  return MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult(
    status=status,
    request=request,
    message=message,
    **values,
  )
####


def assemble_reflected_domain_global_mixed_regime_mixed_field_reconciliation(
  request: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest,
) -> MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult:
  """Assemble exact field and mixed-boundary residual channels."""

  status_type = MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed reconciliation request')
  ####
  field = request.field
  field_audit = request.field_audit
  boundary = request.mixed_boundary_residual
  boundary_audit = request.mixed_boundary_residual_audit
  if not field.converged:
    return _failure(
      status_type.FIELD_REQUIRED,
      'mixed-field reconciliation requires a converged fresh field equation',
      request=request,
    )
  ####
  if not (field_audit.converged and field_audit.result is field):
    return _failure(
      status_type.FIELD_AUDIT_REQUIRED,
      'mixed-field reconciliation requires an independent fresh-field audit',
      request=request,
    )
  ####
  if not boundary.converged:
    return _failure(
      status_type.MIXED_BOUNDARY_RESIDUAL_REQUIRED,
      'mixed-field reconciliation requires a converged mixed-boundary residual',
      request=request,
    )
  ####
  if not (boundary_audit.converged and boundary_audit.candidate is boundary):
    return _failure(
      status_type.MIXED_BOUNDARY_RESIDUAL_AUDIT_REQUIRED,
      'mixed-field reconciliation requires the independent mixed-boundary audit',
      request=request,
    )
  ####
  if field.request is None or boundary.request is None:
    return _failure(
      status_type.LINEAGE_FAILURE,
      'field and mixed-boundary residual must retain their exact requests',
      request=request,
    )
  ####
  try:
    cells = tuple(field.cell_vertices_by_cell_m)
    states = tuple(_state(state, 'final_conservative_states_by_cell') for state in field.final_conservative_states_by_cell)
    targets = tuple(_state(state, 'entropy_closed_target_profile') for state in field.entropy_closed_target_profile)
    target_points = tuple(
      (float(point[0]), float(point[1]))
      for point in field.request.target_points_m
    )
    target_entropy = tuple(float(value) for value in field.request.target_entropy_proxy_profile)
    if not cells or len(cells) != len(states) or len(cells) != len(targets):
      raise ValueError('field cells, states, and target states must align')
    ####
    if len(target_points) != len(cells) + 1 or len(target_entropy) != len(cells) + 1:
      raise ValueError('field target points and entropy profile must span every cell')
    ####
    if len(field.residual_channels_by_cell) != len(cells):
      raise ValueError('field Euler residual channels must align with cells')
    ####
    centers: list[tuple[float, float]] = []
    primitive_rows: list[tuple[float, float, float, float]] = []
    entropy_rows: list[float] = []
    euler_rows: list[tuple[float, ...]] = []
    for index, (cell, state, target) in enumerate(zip(cells, states, targets, strict=True)):
      centers.append(_cell_center(cell))
      density, velocity_x, velocity_y, pressure, _sound, entropy = _primitive(
        state,
        field.request.target_gamma,
        field.request.gas_constant_J_kgK,
      )
      target_density, target_u, target_v, target_pressure, target_sound, _ = _primitive(
        target,
        field.request.target_gamma,
        field.request.gas_constant_J_kgK,
      )
      normal_x, normal_y, tangent_x, tangent_y = _target_frame_vectors(
        target_points,
        index,
      )
      actual_normal = velocity_x * normal_x + velocity_y * normal_y
      target_normal = target_u * normal_x + target_v * normal_y
      actual_tangent = velocity_x * tangent_x + velocity_y * tangent_y
      target_tangent = target_u * tangent_x + target_v * tangent_y
      primitive_rows.append(
        (
          abs(log(density / target_density)),
          abs(log(pressure / target_pressure)),
          _relative_velocity_residual(actual_normal, target_normal, target_sound),
          _relative_velocity_residual(actual_tangent, target_tangent, target_sound),
        )
      )
      cell_target_entropy = 0.5 * (target_entropy[index] + target_entropy[index + 1])
      entropy_rows.append(log(entropy / cell_target_entropy))
      euler_row = tuple(abs(float(value)) for value in field.residual_channels_by_cell[index])
      if len(euler_row) != 5 or any(not isfinite(value) for value in euler_row):
        raise ValueError('field Euler residual rows must contain five finite values')
      ####
      euler_rows.append(euler_row)
    ####
    field_vector = tuple(
      max((row[index] for row in primitive_rows), default=0.0)
      for index in range(4)
    ) + (
      max((abs(value) for value in entropy_rows), default=0.0),
      *tuple(
        max((row[index] for row in euler_rows), default=0.0)
        for index in range(5)
      ),
    )
    boundary_vector = tuple(
      abs(float(value)) for value in boundary.component_residual_vector
    )
    if len(boundary_vector) != len(
      MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_BOUNDARY_RESIDUAL_COMPONENTS
    ):
      raise ValueError('mixed-boundary residual vector has the wrong channel count')
    ####
    combined = field_vector + boundary_vector
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.THERMODYNAMIC_FAILURE,
      f'fresh mixed-field channel assembly failed: {error}',
      request=request,
    )
  ####
  primitive_verified = bool(
    max(field_vector[:4], default=0.0) <= request.primitive_tolerance
  )
  entropy_verified = bool(
    field_vector[4] <= request.entropy_tolerance
  )
  euler_tolerance = _positive(
    'field.euler_residual_tolerance',
    field.request.euler_residual_tolerance,
  )
  euler_verified = bool(
    max(field_vector[5:10], default=0.0) <= euler_tolerance
  )
  boundary_verified = bool(
    max(boundary_vector, default=0.0) <= request.boundary_residual_tolerance
  )
  componentwise = bool(
    primitive_verified and entropy_verified and euler_verified and boundary_verified
  )
  status = (
    status_type.CONVERGED_RESEARCH_MIXED_FIELD_RECONCILIATION
    if componentwise
    else status_type.COMPLETED_RESEARCH_MIXED_FIELD_RECONCILIATION_WITH_OPEN_CHANNELS
  )
  message = (
    'fresh field primitive, entropy, Euler, and mixed-boundary channels closed '
    'componentwise; global/free-boundary promotion remains separate'
    if componentwise
    else 'fresh field and mixed-boundary channels were assembled, but one or '
    'more named reconciliation channels remain open; no projection or '
    'scalar-only promotion was accepted'
  )
  return MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult(
    status=status,
    request=request,
    cell_centers_m=tuple(centers),
    primitive_residuals_by_cell=tuple(primitive_rows),
    entropy_log_residuals_by_cell=tuple(entropy_rows),
    euler_residuals_by_cell=tuple(euler_rows),
    field_residual_vector=field_vector,
    mixed_boundary_residual_vector=boundary_vector,
    combined_residual_vector=combined,
    field_consumed=True,
    field_audit_verified=True,
    mixed_boundary_residual_consumed=True,
    mixed_boundary_residual_audit_verified=True,
    primitive_reconstructed=True,
    entropy_target_verified=entropy_verified,
    euler_residuals_verified=euler_verified,
    mixed_boundary_channels_verified=boundary_verified,
    componentwise_reconciliation_verified=componentwise,
    message=message,
  )
####


def audit_reflected_domain_global_mixed_regime_mixed_field_reconciliation(
  candidate: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult,
) -> MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit:
  """Replay the exact field/boundary channel assembly."""

  audit_status = MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAuditStatus
  if not isinstance(
    candidate,
    MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      replay=None,
      message='candidate must be a typed mixed-field reconciliation result',
    )
  ####
  if candidate.request is None:
    return MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=candidate,
      replay=None,
      message='candidate retained no request for replay',
    )
  ####
  try:
    replay = assemble_reflected_domain_global_mixed_regime_mixed_field_reconciliation(
      candidate.request
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=candidate,
      replay=None,
      message=f'independent mixed-field replay raised: {error}',
    )
  ####
  field_replayed = bool(
    replay.request is candidate.request
    and replay.field_consumed == candidate.field_consumed
    and replay.field_audit_verified == candidate.field_audit_verified
  )
  boundary_replayed = bool(
    replay.mixed_boundary_residual_consumed
    == candidate.mixed_boundary_residual_consumed
    and replay.mixed_boundary_residual_audit_verified
    == candidate.mixed_boundary_residual_audit_verified
  )
  vectors_replayed = bool(
    replay.cell_centers_m == candidate.cell_centers_m
    and replay.primitive_residuals_by_cell == candidate.primitive_residuals_by_cell
    and replay.entropy_log_residuals_by_cell
    == candidate.entropy_log_residuals_by_cell
    and replay.euler_residuals_by_cell == candidate.euler_residuals_by_cell
    and replay.field_residual_vector == candidate.field_residual_vector
    and replay.mixed_boundary_residual_vector
    == candidate.mixed_boundary_residual_vector
    and replay.combined_residual_vector == candidate.combined_residual_vector
  )
  independent = bool(
    field_replayed
    and boundary_replayed
    and vectors_replayed
    and replay.status is candidate.status
    and replay.componentwise_reconciliation_verified
    == candidate.componentwise_reconciliation_verified
  )
  if independent:
    status = (
      audit_status.VERIFIED_RESEARCH_MIXED_FIELD_RECONCILIATION
      if candidate.componentwise_reconciliation_verified
      else audit_status.VERIFIED_RESEARCH_MIXED_FIELD_RECONCILIATION_WITH_OPEN_CHANNELS
    )
  else:
    status = audit_status.LINEAGE_FAILURE
  ####
  return MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit(
    status=status,
    candidate=candidate,
    replay=replay,
    field_replayed=field_replayed,
    mixed_boundary_residual_replayed=boundary_replayed,
    channel_vectors_replayed=vectors_replayed,
    independent_reconciliation_verified=independent,
    message=(
      'independent replay reproduced the exact fresh-field and mixed-boundary '
      'channel vectors'
      if independent
      else 'independent replay did not reproduce every mixed-field channel'
    ),
  )
####
