"""Bounded state-aware re-solve for the mixed-regime coupled-state lane.

The solver-owned coupled-state packet is useful only if a numerical consumer
accepts it as the source state for the next solve.  This module provides that
consumer by running the existing moving upstream state/entropy corrector line
search from the packet's exact final closure and downstream field, then
rebuilding a fresh packet for every candidate.

This is a bounded research continuation, not the canonical simultaneous
global/free-boundary solver.  Admission compares the complete retained
17-channel upstream/downstream vector component by component; a local
moving-front success or scalar norm improvement cannot hide a worsening
channel.  All production and canonical flags remain closed.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from types import MappingProxyType
from typing import Any

from exhaust_plume.models.moc.global_coupled_downstream import (
  MocReflectedDomainGlobalCoupledDownstreamResult,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_state_equation import (
  audit_reflected_domain_global_mixed_regime_upstream_state_equation,
)
from exhaust_plume.validation.moc_global_mixed_regime_mixed_characteristic_boundary import (
  MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit,
  MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
)
from exhaust_plume.validation.moc_global_mixed_regime_mixed_boundary_residual import (
  MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit,
  MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
)
from exhaust_plume.validation.moc_global_mixed_regime_mixed_field_reconciliation import (
  MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit,
  MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest,
  MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult,
  assemble_reflected_domain_global_mixed_regime_mixed_field_reconciliation,
  audit_reflected_domain_global_mixed_regime_mixed_field_reconciliation,
)
from exhaust_plume.validation.moc_global_mixed_regime_mixed_field_direction import (
  MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit,
  MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest,
  MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult,
  audit_reflected_domain_global_mixed_regime_mixed_field_direction,
  run_reflected_domain_global_mixed_regime_mixed_field_direction,
)
from exhaust_plume.validation.moc_global_mixed_regime_moving_upstream_state_equation_corrector import (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MOVING_UPSTREAM_STATE_EQUATION_PHYSICAL_RESIDUAL_NAMES,
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MOVING_UPSTREAM_STATE_EQUATION_RESIDUAL_NAMES,
)
from exhaust_plume.validation.moc_global_mixed_regime_moving_upstream_state_equation_line_search import (
  MocReflectedDomainGlobalMixedRegimeMovingUpstreamStateEquationLineSearchResult,
  run_reflected_domain_global_mixed_regime_moving_upstream_state_equation_line_search,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state import (
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit,
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest,
  audit_reflected_domain_global_mixed_regime_solver_owned_coupled_state,
  build_reflected_domain_global_mixed_regime_solver_owned_coupled_state,
)
from exhaust_plume.validation.moc_global_mixed_regime_signed_residual_direction import (
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAudit,
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionRequest,
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
  audit_reflected_domain_global_mixed_regime_signed_residual_direction,
  run_reflected_domain_global_mixed_regime_signed_residual_direction,
)
from exhaust_plume.validation.moc_global_mixed_regime_signed_residual_direction_admission import (
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission,
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAudit,
  audit_reflected_domain_global_mixed_regime_signed_residual_direction_admission,
  run_reflected_domain_global_mixed_regime_signed_residual_direction_admission,
)
from exhaust_plume.validation.moc_global_mixed_regime_state_profile_jacobian import (
  MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAudit,
  MocReflectedDomainGlobalMixedRegimeStateProfileJacobianRequest,
  MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult,
  audit_reflected_domain_global_mixed_regime_state_profile_jacobian,
  run_reflected_domain_global_mixed_regime_state_profile_jacobian,
)
from exhaust_plume.validation.moc_global_mixed_regime_downstream_state_profile_response import (
  MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAudit,
  MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseRequest,
  MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult,
  MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseStatus,
  audit_reflected_domain_global_mixed_regime_downstream_state_profile_response,
  run_reflected_domain_global_mixed_regime_downstream_state_profile_response,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateStatus',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult',
  'run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-solver-owned-coupled-state-update-v1'
)
_RESIDUAL_CHANNEL_COUNT = 17
_RESIDUAL_COMPARISON_TOLERANCE = 1.0e-12


class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateStatus(
  str,
  Enum,
):
  """Typed outcomes of a state-aware bounded continuation."""

  CONVERGED_RESEARCH_COUPLED_STATE_UPDATE = (
    'converged-research-solver-owned-coupled-state-update'
  )
  COMPLETED_RESEARCH_COUPLED_STATE_UPDATE_WITH_OPEN_RESIDUAL = (
    'completed-research-solver-owned-coupled-state-update-with-open-residual'
  )
  INVALID_INPUT = 'invalid_input'
  SOURCE_STATE_FAILURE = 'solver-owned-coupled-state-update-source-failure'
  LINEAGE_FAILURE = 'solver-owned-coupled-state-update-lineage-failure'
  CANDIDATE_FAILURE = 'solver-owned-coupled-state-update-candidate-failure'
  SIGNED_DIRECTION_FAILURE = (
    'solver-owned-coupled-state-update-signed-direction-failure'
  )
  SIGNED_DIRECTION_ADMISSION_FAILURE = (
    'solver-owned-coupled-state-update-signed-direction-admission-failure'
  )
  DOWNSTREAM_STATE_PROFILE_RESPONSE_FAILURE = (
    'solver-owned-coupled-state-update-downstream-state-profile-response-failure'
  )
  MIXED_CHARACTERISTIC_BOUNDARY_REQUIRED = (
    'solver-owned-coupled-state-update-mixed-characteristic-boundary-required'
  )
  MIXED_CHARACTERISTIC_BOUNDARY_AUDIT_REQUIRED = (
    'solver-owned-coupled-state-update-mixed-characteristic-boundary-audit-required'
  )
  MIXED_BOUNDARY_RESIDUAL_REQUIRED = (
    'solver-owned-coupled-state-update-mixed-boundary-residual-required'
  )
  MIXED_BOUNDARY_RESIDUAL_AUDIT_REQUIRED = (
    'solver-owned-coupled-state-update-mixed-boundary-residual-audit-required'
  )
  MIXED_BOUNDARY_RESIDUAL_LINEAGE_FAILURE = (
    'solver-owned-coupled-state-update-mixed-boundary-residual-lineage-failure'
  )
  MIXED_FIELD_RECONCILIATION_REQUIRED = (
    'solver-owned-coupled-state-update-mixed-field-reconciliation-required'
  )
  MIXED_FIELD_RECONCILIATION_AUDIT_REQUIRED = (
    'solver-owned-coupled-state-update-mixed-field-reconciliation-audit-required'
  )
  MIXED_FIELD_RECONCILIATION_FAILURE = (
    'solver-owned-coupled-state-update-mixed-field-reconciliation-failure'
  )
  MIXED_FIELD_DIRECTION_FAILURE = (
    'solver-owned-coupled-state-update-mixed-field-direction-failure'
  )
  MIXED_FIELD_DIRECTION_AUDIT_REQUIRED = (
    'solver-owned-coupled-state-update-mixed-field-direction-audit-required'
  )
  RESIDUAL_VECTOR_FAILURE = (
    'solver-owned-coupled-state-update-residual-vector-failure'
  )
  AUDIT_REQUIRED = 'solver-owned-coupled-state-update-audit-required'
####


def _positive(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _fractions(value: Sequence[float]) -> tuple[float, ...]:
  try:
    fractions = tuple(float(item) for item in value)
  except (TypeError, ValueError) as error:
    raise ValueError('correction_fractions must contain numeric values') from error
  ####
  if not fractions:
    raise ValueError('correction_fractions must not be empty')
  ####
  if any(not isfinite(item) or item <= 0.0 or item > 1.0 for item in fractions):
    raise ValueError('correction_fractions must contain values in (0, 1]')
  ####
  if len(set(fractions)) != len(fractions):
    raise ValueError('correction_fractions must not contain duplicates')
  ####
  return fractions
####


def _mapping(
  value: Mapping[str, Any] | None,
  name: str,
) -> MappingProxyType[str, Any] | None:
  if value is None:
    return None
  ####
  if not isinstance(value, Mapping):
    raise TypeError(f'{name} must be a mapping when supplied')
  ####
  return MappingProxyType(dict(value))
####


def _vector(value: Sequence[float], name: str) -> tuple[float, ...]:
  try:
    vector = tuple(float(item) for item in value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric values') from error
  ####
  if len(vector) != _RESIDUAL_CHANNEL_COUNT:
    raise ValueError(
      f'{name} must contain exactly {_RESIDUAL_CHANNEL_COUNT} channels'
    )
  ####
  if any(not isfinite(item) or item < 0.0 for item in vector):
    raise ValueError(f'{name} must contain finite nonnegative values')
  ####
  return vector
####


def _comparison(
  before: tuple[float, ...],
  after: tuple[float, ...],
) -> tuple[bool, bool]:
  if len(before) != len(after) or not before:
    return False, False
  ####
  tolerance = _RESIDUAL_COMPARISON_TOLERANCE
  non_worsening = all(
    next_value <= current_value + tolerance * max(1.0, abs(current_value))
    for current_value, next_value in zip(before, after, strict=True)
  )
  strict = any(
    next_value < current_value - tolerance * max(1.0, abs(current_value))
    for current_value, next_value in zip(before, after, strict=True)
  )
  return bool(non_worsening), bool(strict)
####


def _worsening_indices(
  before: tuple[float, ...],
  after: tuple[float, ...],
) -> tuple[int, ...]:
  if len(before) != len(after):
    return ()
  ####
  tolerance = _RESIDUAL_COMPARISON_TOLERANCE
  return tuple(
    index
    for index, (current, next_value) in enumerate(
      zip(before, after, strict=True)
    )
    if next_value > current + tolerance * max(1.0, abs(current))
  )
####


def _strict_descent_indices(
  before: tuple[float, ...],
  after: tuple[float, ...],
) -> tuple[int, ...]:
  if len(before) != len(after):
    return ()
  ####
  tolerance = _RESIDUAL_COMPARISON_TOLERANCE
  return tuple(
    index
    for index, (current, next_value) in enumerate(
      zip(before, after, strict=True)
    )
    if next_value < current - tolerance * max(1.0, abs(current))
  )
####


def _maximum_worsening(
  before: tuple[float, ...],
  after: tuple[float, ...],
) -> float:
  if len(before) != len(after):
    return 0.0
  ####
  return max(
    (next_value - current for current, next_value in zip(before, after, strict=True)),
    default=0.0,
  )
####


def _assemble_mixed_field_reconciliation(
  field: object,
  mixed_boundary_residual: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
  mixed_boundary_residual_audit: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit,
  options: Mapping[str, Any] | None,
) -> tuple[
  MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult,
  MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit,
]:
  """Build and independently replay one solver-owned mixed-field packet."""

  field_audit = audit_reflected_domain_global_mixed_regime_upstream_state_equation(
    field  # type: ignore[arg-type]
  )
  reconciliation_options = dict(options or {})
  reserved = {
    'field',
    'field_audit',
    'mixed_boundary_residual',
    'mixed_boundary_residual_audit',
  }
  overrides = tuple(sorted(reserved.intersection(reconciliation_options)))
  if overrides:
    raise ValueError(
      'mixed_field_reconciliation_options cannot override exact solver-owned '
      'objects: ' + ', '.join(overrides)
    )
  ####
  reconciliation = assemble_reflected_domain_global_mixed_regime_mixed_field_reconciliation(
    MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest(
      field=field,  # type: ignore[arg-type]
      field_audit=field_audit,
      mixed_boundary_residual=mixed_boundary_residual,
      mixed_boundary_residual_audit=mixed_boundary_residual_audit,
      **reconciliation_options,
    )
  )
  reconciliation_audit = (
    audit_reflected_domain_global_mixed_regime_mixed_field_reconciliation(
      reconciliation
    )
  )
  return reconciliation, reconciliation_audit
####


def _mixed_field_reconciliation_replayed(
  reconciliation: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult
  | None,
  reconciliation_audit: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit
  | None,
) -> bool:
  """Return whether one packet was consumed and independently replayed."""

  return bool(
    reconciliation is not None
    and reconciliation.field_consumed
    and reconciliation.field_audit_verified
    and reconciliation.mixed_boundary_residual_consumed
    and reconciliation.mixed_boundary_residual_audit_verified
    and reconciliation_audit is not None
    and reconciliation_audit.converged
    and reconciliation_audit.candidate is reconciliation
  )
####


def _signed_state_profile_direction_offsets(
  direction: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
  *,
  gain: float,
  transverse_cell_count: int,
) -> tuple[tuple[float, float, float, float], ...]:
  """Turn the retained cell map into bounded axial state-target offsets.

  The coupled-Euler signed map is flattened in solver-owned axial-major order
  over ``axial_cell_count * transverse_cell_count`` cells, while the boundary
  state target has one segment per axial column.  This performs an exact
  arithmetic column reduction using the source request's transverse count;
  it does not interpolate, regrid, or infer a geometry displacement.  The
  four offsets are the component contributions to the existing bounded
  negative-residual direction and remain a research-only state handoff.
  """

  if not isinstance(
    direction,
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
  ) or direction.direction_map is None:
    raise ValueError('signed residual direction did not retain a direction map')
  ####
  numeric_gain = _positive(gain, 'signed_state_profile_direction_gain')
  if numeric_gain > 1.0:
    raise ValueError('signed_state_profile_direction_gain must be no greater than one')
  ####
  if (
    isinstance(transverse_cell_count, bool)
    or not isinstance(transverse_cell_count, int)
    or transverse_cell_count < 1
  ):
    raise ValueError('transverse_cell_count must be a positive integer')
  ####
  direction_map = direction.direction_map
  cell_offsets = tuple(
    tuple(
      -numeric_gain
      * direction_map.trust_radius
      * direction_map.component_weights[index]
      * row[index]
      / direction_map.component_scales[index]
      / direction_map.normalization_scale
      for index in range(4)
    )
    for row in direction_map.signed_residual_channels_by_cell
  )
  if len(cell_offsets) % transverse_cell_count:
    raise ValueError(
      'signed residual cell map must divide exactly into axial columns using '
      'the source transverse_cell_count'
    )
  ####
  offsets = tuple(
    tuple(
      sum(
        cell_offsets[start + transverse_index][component]
        for transverse_index in range(transverse_cell_count)
      )
      / transverse_cell_count
      for component in range(4)
    )
    for start in range(0, len(cell_offsets), transverse_cell_count)
  )
  if any(not isfinite(value) for row in offsets for value in row):
    raise ArithmeticError('signed state-profile direction produced a non-finite offset')
  ####
  return offsets
####


def _orient_state_profile_direction_offsets(
  offsets: Sequence[Sequence[float]],
  orientation: int,
) -> tuple[tuple[float, ...], ...]:
  """Apply one explicitly selected orientation to a measured profile map."""

  if isinstance(orientation, bool) or not isinstance(orientation, int) or orientation not in (-1, 1):
    raise ValueError('state-profile orientation must be -1 or 1')
  ####
  resolved = tuple(
    tuple(float(value) * orientation for value in offset)
    for offset in offsets
  )
  if any(not isfinite(value) for offset in resolved for value in offset):
    raise ArithmeticError('oriented state-profile direction is non-finite')
  ####
  return resolved
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateStatus,
  message: str,
  *,
  request: 'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest | None' = None,
  **values: Any,
) -> 'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult':
  mixed_boundary = (
    None if request is None else request.mixed_characteristic_boundary
  )
  mixed_boundary_audit = (
    None if request is None else request.mixed_characteristic_boundary_audit
  )
  mixed_boundary_residual = (
    None if request is None else request.mixed_boundary_residual
  )
  mixed_boundary_residual_audit = (
    None if request is None else request.mixed_boundary_residual_audit
  )
  mixed_boundary_consumed = bool(
    values.pop('mixed_characteristic_boundary_consumed', mixed_boundary is not None)
  )
  mixed_boundary_audit_verified = bool(
    values.pop(
      'mixed_characteristic_boundary_audit_verified',
      mixed_boundary is not None
      and mixed_boundary_audit is not None
      and mixed_boundary_audit.converged
      and mixed_boundary_audit.candidate is mixed_boundary,
    )
  )
  mixed_boundary_residual_consumed = bool(
    values.pop(
      'mixed_boundary_residual_consumed',
      mixed_boundary_residual is not None,
    )
  )
  mixed_boundary_residual_audit_verified = bool(
    values.pop(
      'mixed_boundary_residual_audit_verified',
      mixed_boundary_residual is not None
      and mixed_boundary_residual_audit is not None
      and mixed_boundary_residual_audit.converged
      and mixed_boundary_residual_audit.candidate is mixed_boundary_residual,
    )
  )
  return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult(
    status=status,
    request=request,
    mixed_characteristic_boundary=mixed_boundary,
    mixed_characteristic_boundary_audit=mixed_boundary_audit,
    mixed_characteristic_boundary_consumed=mixed_boundary_consumed,
    mixed_characteristic_boundary_audit_verified=mixed_boundary_audit_verified,
    mixed_boundary_residual=mixed_boundary_residual,
    mixed_boundary_residual_audit=mixed_boundary_residual_audit,
    mixed_boundary_residual_consumed=mixed_boundary_residual_consumed,
    mixed_boundary_residual_audit_verified=(
      mixed_boundary_residual_audit_verified
    ),
    physical_centerline_boundary_equation_requested=bool(
      request is not None
      and request.use_physical_centerline_boundary_equation
    ),
    message=message,
    **values,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest:
  """Controls for one fresh state-aware moving/global continuation."""

  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState
  reference_total_temperature_K: float
  mixed_characteristic_boundary: (
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult | None
  ) = None
  mixed_characteristic_boundary_audit: (
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit | None
  ) = None
  mixed_boundary_residual: (
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult | None
  ) = None
  mixed_boundary_residual_audit: (
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit | None
  ) = None
  consume_mixed_field_reconciliation: bool = False
  mixed_field_reconciliation_options: Mapping[str, Any] | None = None
  consume_audited_mixed_field_direction: bool = False
  mixed_field_direction_options: Mapping[str, Any] | None = None
  correction_fractions: tuple[float, ...] = (0.005, 0.0025, 0.00125)
  equation_options: Mapping[str, Any] | None = None
  moving_interface_options: Mapping[str, Any] | None = None
  state_resolve_options: Mapping[str, Any] | None = None
  state_boundary_condition_options: Mapping[str, Any] | None = None
  downstream_options: Mapping[str, Any] | None = None
  geometry_response_options: Mapping[str, Any] | None = None
  signed_residual_direction_options: Mapping[str, Any] | None = None
  max_equation_pseudo_iterations: int = 80
  consumer_id: str = (
    'research-global-mixed-regime-solver-owned-coupled-state-update-v1'
  )
  require_incoming_characteristic_data: bool = True
  require_signed_moving_channels: bool = True
  consume_signed_residual_direction: bool = True
  consume_signed_residual_state_profile_direction: bool = False
  signed_state_profile_direction_gain: float = 0.001
  signed_state_profile_direction_orientation: int = 1
  consume_audited_state_profile_jacobian: bool = False
  state_profile_jacobian_options: Mapping[str, Any] | None = None
  consume_audited_downstream_state_profile_response: bool = False
  downstream_state_profile_response_options: Mapping[str, Any] | None = None
  require_signed_residual_direction_admission: bool = False
  use_physical_centerline_boundary_equation: bool = False
  source: str = (
    'research-global-mixed-regime-solver-owned-coupled-state-update-v1'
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
    boundary = self.mixed_characteristic_boundary
    boundary_audit = self.mixed_characteristic_boundary_audit
    if (boundary is None) != (boundary_audit is None):
      raise ValueError(
        'mixed_characteristic_boundary and its audit must be supplied together'
      )
    ####
    if boundary is not None and not isinstance(
      boundary,
      MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
    ):
      raise TypeError(
        'mixed_characteristic_boundary must retain a typed mixed-boundary result'
      )
    ####
    if boundary_audit is not None and not isinstance(
      boundary_audit,
      MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit,
    ):
      raise TypeError(
        'mixed_characteristic_boundary_audit must retain a typed mixed-boundary audit'
      )
    ####
    residual = self.mixed_boundary_residual
    residual_audit = self.mixed_boundary_residual_audit
    if (residual is None) != (residual_audit is None):
      raise ValueError(
        'mixed_boundary_residual and its audit must be supplied together'
      )
    ####
    if residual is not None and not isinstance(
      residual,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
    ):
      raise TypeError(
        'mixed_boundary_residual must retain a typed mixed-boundary residual'
      )
    ####
    if residual_audit is not None and not isinstance(
      residual_audit,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit,
    ):
      raise TypeError(
        'mixed_boundary_residual_audit must retain a typed mixed-boundary '
        'residual audit'
      )
    ####
    if residual is not None and boundary is None:
      raise ValueError(
        'mixed_boundary_residual requires its exact mixed-characteristic '
        'boundary handoff'
      )
    ####
    if residual is not None and residual.request is not None and (
      residual.request.target_boundary is not boundary
      or residual.request.target_boundary_audit is not boundary_audit
    ):
      raise ValueError(
        'mixed_boundary_residual must retain the exact mixed-boundary '
        'handoff identities'
      )
    ####
    object.__setattr__(
      self,
      'reference_total_temperature_K',
      _positive(self.reference_total_temperature_K, 'reference_total_temperature_K'),
    )
    object.__setattr__(self, 'correction_fractions', _fractions(self.correction_fractions))
    if (
      isinstance(self.max_equation_pseudo_iterations, bool)
      or not isinstance(self.max_equation_pseudo_iterations, int)
      or self.max_equation_pseudo_iterations < 1
    ):
      raise ValueError('max_equation_pseudo_iterations must be a positive integer')
    ####
    for name in (
      'equation_options',
      'moving_interface_options',
      'state_resolve_options',
      'state_boundary_condition_options',
      'downstream_options',
      'geometry_response_options',
      'signed_residual_direction_options',
      'mixed_field_reconciliation_options',
      'mixed_field_direction_options',
      'state_profile_jacobian_options',
      'downstream_state_profile_response_options',
    ):
      object.__setattr__(self, name, _mapping(getattr(self, name), name))
    ####
    for name in (
      'require_incoming_characteristic_data',
      'require_signed_moving_channels',
      'consume_signed_residual_direction',
      'consume_signed_residual_state_profile_direction',
      'consume_audited_state_profile_jacobian',
      'consume_audited_downstream_state_profile_response',
      'require_signed_residual_direction_admission',
      'use_physical_centerline_boundary_equation',
      'consume_mixed_field_reconciliation',
      'consume_audited_mixed_field_direction',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    object.__setattr__(
      self,
      'signed_state_profile_direction_gain',
      _positive(
        self.signed_state_profile_direction_gain,
        'signed_state_profile_direction_gain',
      ),
    )
    if self.signed_state_profile_direction_gain > 1.0:
      raise ValueError(
        'signed_state_profile_direction_gain must be no greater than one'
      )
    ####
    orientation = self.signed_state_profile_direction_orientation
    if isinstance(orientation, bool) or not isinstance(orientation, int) or orientation not in (-1, 1):
      raise ValueError(
        'signed_state_profile_direction_orientation must be -1 or 1'
      )
    ####
    if orientation != 1 and not (
      self.consume_signed_residual_state_profile_direction
      or self.consume_audited_state_profile_jacobian
      or self.consume_audited_downstream_state_profile_response
      or self.consume_audited_mixed_field_direction
    ):
      raise ValueError(
        'non-default state-profile orientation requires a consumed profile direction'
      )
    ####
    if (
      not self.consume_audited_state_profile_jacobian
      and self.state_profile_jacobian_options
    ):
      raise ValueError(
        'state_profile_jacobian_options require '
        'consume_audited_state_profile_jacobian=True'
      )
    ####
    if (
      not self.consume_audited_downstream_state_profile_response
      and self.downstream_state_profile_response_options
    ):
      raise ValueError(
        'downstream_state_profile_response_options require '
        'consume_audited_downstream_state_profile_response=True'
      )
    ####
    if (
      not self.consume_mixed_field_reconciliation
      and self.mixed_field_reconciliation_options
    ):
      raise ValueError(
        'mixed_field_reconciliation_options require '
        'consume_mixed_field_reconciliation=True'
      )
    ####
    if (
      not self.consume_audited_mixed_field_direction
      and self.mixed_field_direction_options
    ):
      raise ValueError(
        'mixed_field_direction_options require '
        'consume_audited_mixed_field_direction=True'
      )
    ####
    if self.consume_audited_mixed_field_direction and not self.consume_mixed_field_reconciliation:
      raise ValueError(
        'consume_audited_mixed_field_direction requires '
        'consume_mixed_field_reconciliation=True'
      )
    ####
    if self.consume_audited_mixed_field_direction and (
      self.consume_audited_state_profile_jacobian
      or self.consume_audited_downstream_state_profile_response
      or self.consume_signed_residual_state_profile_direction
    ):
      raise ValueError(
        'audited mixed-field direction cannot be combined with another '
        'state-profile direction'
      )
    ####
    if (
      self.consume_audited_state_profile_jacobian
      and self.consume_audited_downstream_state_profile_response
    ):
      raise ValueError(
        'state-profile Jacobian and complete downstream state-profile response '
        'cannot be consumed together'
      )
    ####
    if (
      self.consume_signed_residual_state_profile_direction
      and self.consume_audited_downstream_state_profile_response
    ):
      raise ValueError(
        'signed state-profile direction and complete downstream state-profile '
        'response cannot be consumed together'
      )
    ####
    object.__setattr__(
      self,
      'signed_state_profile_direction_orientation',
      orientation,
    )
    for name in ('consumer_id', 'source'):
      value = str(getattr(self, name))
      if not value:
        raise ValueError(f'{name} must be non-empty')
      ####
      object.__setattr__(self, name, value)
    ####
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_OPERATOR_ID,
      'source': self.source,
      'source_state': self.source_state.as_report(),
      'reference_total_temperature_K': self.reference_total_temperature_K,
      'mixed_characteristic_boundary_status': (
        None
        if self.mixed_characteristic_boundary is None
        else self.mixed_characteristic_boundary.status.value
      ),
      'mixed_characteristic_boundary_audit_status': (
        None
        if self.mixed_characteristic_boundary_audit is None
        else self.mixed_characteristic_boundary_audit.status.value
      ),
      'mixed_characteristic_boundary_converged': (
        None
        if self.mixed_characteristic_boundary is None
        else self.mixed_characteristic_boundary.converged
      ),
      'mixed_characteristic_boundary_audit_converged': (
        None
        if self.mixed_characteristic_boundary_audit is None
        else self.mixed_characteristic_boundary_audit.converged
      ),
      'mixed_boundary_residual_status': (
        None
        if self.mixed_boundary_residual is None
        else self.mixed_boundary_residual.status.value
      ),
      'mixed_boundary_residual_audit_status': (
        None
        if self.mixed_boundary_residual_audit is None
        else self.mixed_boundary_residual_audit.status.value
      ),
      'mixed_boundary_residual_converged': (
        None
        if self.mixed_boundary_residual is None
        else self.mixed_boundary_residual.converged
      ),
      'mixed_boundary_residual_audit_converged': (
        None
        if self.mixed_boundary_residual_audit is None
        else self.mixed_boundary_residual_audit.converged
      ),
      'consume_mixed_field_reconciliation': (
        self.consume_mixed_field_reconciliation
      ),
      'mixed_field_reconciliation_options': dict(
        self.mixed_field_reconciliation_options or {}
      ),
      'consume_audited_mixed_field_direction': (
        self.consume_audited_mixed_field_direction
      ),
      'mixed_field_direction_options': dict(
        self.mixed_field_direction_options or {}
      ),
      'correction_fractions': self.correction_fractions,
      'equation_options': dict(self.equation_options or {}),
      'moving_interface_options': dict(self.moving_interface_options or {}),
      'state_resolve_options': dict(self.state_resolve_options or {}),
      'state_boundary_condition_options': dict(
        self.state_boundary_condition_options or {}
      ),
      'downstream_options': dict(self.downstream_options or {}),
      'geometry_response_options': dict(self.geometry_response_options or {}),
      'signed_residual_direction_options': dict(
        self.signed_residual_direction_options or {}
      ),
      'max_equation_pseudo_iterations': self.max_equation_pseudo_iterations,
      'consumer_id': self.consumer_id,
      'require_incoming_characteristic_data': (
        self.require_incoming_characteristic_data
      ),
      'require_signed_moving_channels': self.require_signed_moving_channels,
      'consume_signed_residual_direction': self.consume_signed_residual_direction,
      'consume_signed_residual_state_profile_direction': (
        self.consume_signed_residual_state_profile_direction
      ),
      'signed_state_profile_direction_gain': (
        self.signed_state_profile_direction_gain
      ),
      'signed_state_profile_direction_orientation': (
        self.signed_state_profile_direction_orientation
      ),
      'consume_audited_state_profile_jacobian': (
        self.consume_audited_state_profile_jacobian
      ),
      'state_profile_jacobian_options': dict(
        self.state_profile_jacobian_options or {}
      ),
      'consume_audited_downstream_state_profile_response': (
        self.consume_audited_downstream_state_profile_response
      ),
      'downstream_state_profile_response_options': dict(
        self.downstream_state_profile_response_options or {}
      ),
      'require_signed_residual_direction_admission': (
        self.require_signed_residual_direction_admission
      ),
      'use_physical_centerline_boundary_equation': (
        self.use_physical_centerline_boundary_equation
      ),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult:
  """Evidence from a state-consuming bounded continuation."""

  status: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateStatus
  request: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest | None
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None
  mixed_characteristic_boundary: (
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult | None
  ) = None
  mixed_characteristic_boundary_audit: (
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit | None
  ) = None
  mixed_boundary_residual: (
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult | None
  ) = None
  mixed_boundary_residual_audit: (
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit | None
  ) = None
  source_mixed_field_reconciliation: (
    MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult | None
  ) = None
  source_mixed_field_reconciliation_audit: (
    MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit | None
  ) = None
  mixed_field_direction: (
    MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult | None
  ) = None
  mixed_field_direction_audit: (
    MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit | None
  ) = None
  selected_mixed_field_reconciliation: (
    MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult | None
  ) = None
  selected_mixed_field_reconciliation_audit: (
    MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit | None
  ) = None
  line_search: MocReflectedDomainGlobalMixedRegimeMovingUpstreamStateEquationLineSearchResult | None = None
  attempted_states: tuple[MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState, ...] = ()
  selected_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None
  selected_state_audit: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit | None = None
  signed_residual_direction: (
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult | None
  ) = None
  signed_residual_direction_audit: (
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAudit | None
  ) = None
  signed_residual_direction_admission: (
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission | None
  ) = None
  signed_residual_direction_admission_audit: (
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAudit
    | None
  ) = None
  state_profile_jacobian: (
    MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult | None
  ) = None
  state_profile_jacobian_audit: (
    MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAudit | None
  ) = None
  downstream_state_profile_response: (
    MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult | None
  ) = None
  downstream_state_profile_response_audit: (
    MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAudit | None
  ) = None
  source_residual_vector: tuple[float, ...] = ()
  selected_residual_vector: tuple[float, ...] = ()
  source_lineage_verified: bool = False
  state_update_consumed: bool = False
  mixed_characteristic_boundary_consumed: bool = False
  mixed_characteristic_boundary_audit_verified: bool = False
  mixed_boundary_residual_consumed: bool = False
  mixed_boundary_residual_audit_verified: bool = False
  mixed_field_reconciliation_consumed: bool = False
  mixed_field_reconciliation_audit_verified: bool = False
  mixed_field_direction_consumed: bool = False
  mixed_field_direction_audit_verified: bool = False
  mixed_field_componentwise_non_worsening: bool = False
  mixed_field_strict_component_descent: bool = False
  signed_state_profile_direction_consumed: bool = False
  candidate_vectors_consistent: bool = False
  componentwise_non_worsening: bool = False
  strict_component_descent: bool = False
  independent_replays_verified: bool = False
  physical_centerline_boundary_equation_requested: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateStatus,
    ):
      raise TypeError('status must be a typed state-update status')
    ####
    for name, expected in (
      ('source_state', MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState),
      (
        'mixed_characteristic_boundary',
        MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
      ),
      (
        'mixed_characteristic_boundary_audit',
        MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit,
      ),
      (
        'mixed_boundary_residual',
        MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
      ),
      (
        'mixed_boundary_residual_audit',
        MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit,
      ),
      (
        'source_mixed_field_reconciliation',
        MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult,
      ),
      (
        'source_mixed_field_reconciliation_audit',
        MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit,
      ),
      (
        'mixed_field_direction',
        MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult,
      ),
      (
        'mixed_field_direction_audit',
        MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit,
      ),
      (
        'selected_mixed_field_reconciliation',
        MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult,
      ),
      (
        'selected_mixed_field_reconciliation_audit',
        MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit,
      ),
      (
        'line_search',
        MocReflectedDomainGlobalMixedRegimeMovingUpstreamStateEquationLineSearchResult,
      ),
      ('selected_state', MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState),
      (
        'selected_state_audit',
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit,
      ),
      (
        'signed_residual_direction',
        MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
      ),
      (
        'signed_residual_direction_audit',
        MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAudit,
      ),
      (
        'signed_residual_direction_admission',
        MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmission,
      ),
      (
        'signed_residual_direction_admission_audit',
        MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionAudit,
      ),
      (
        'state_profile_jacobian',
        MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult,
      ),
      (
        'state_profile_jacobian_audit',
        MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAudit,
      ),
      (
        'downstream_state_profile_response',
        MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult,
      ),
      (
        'downstream_state_profile_response_audit',
        MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAudit,
      ),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed result or None')
      ####
    ####
    if (self.mixed_characteristic_boundary is None) != (
      self.mixed_characteristic_boundary_audit is None
    ):
      raise ValueError(
        'mixed-characteristic boundary result and audit must be retained together'
      )
    ####
    if self.request is not None:
      request_boundary = self.request.mixed_characteristic_boundary
      request_audit = self.request.mixed_characteristic_boundary_audit
      if (request_boundary is None) != (request_audit is None):
        raise ValueError('state-update request retained an incomplete mixed boundary')
      ####
      if request_boundary is not self.mixed_characteristic_boundary or (
        request_audit is not self.mixed_characteristic_boundary_audit
      ):
        raise ValueError(
          'state-update result must retain the exact mixed-boundary request objects'
        )
      ####
    ####
    if (self.mixed_boundary_residual is None) != (
      self.mixed_boundary_residual_audit is None
    ):
      raise ValueError(
        'mixed-boundary residual result and audit must be retained together'
      )
    ####
    if self.request is not None:
      request_residual = self.request.mixed_boundary_residual
      request_residual_audit = self.request.mixed_boundary_residual_audit
      if (request_residual is None) != (request_residual_audit is None):
        raise ValueError(
          'state-update request retained an incomplete mixed-boundary residual'
        )
      ####
      if request_residual is not self.mixed_boundary_residual or (
        request_residual_audit is not self.mixed_boundary_residual_audit
      ):
        raise ValueError(
          'state-update result must retain the exact mixed-boundary residual '
          'request objects'
        )
      ####
    ####
    if (self.source_mixed_field_reconciliation is None) != (
      self.source_mixed_field_reconciliation_audit is None
    ):
      raise ValueError(
        'source mixed-field reconciliation result and audit must be retained '
        'together'
      )
    ####
    if (self.selected_mixed_field_reconciliation is None) != (
      self.selected_mixed_field_reconciliation_audit is None
    ):
      raise ValueError(
        'selected mixed-field reconciliation result and audit must be retained '
        'together'
      )
    ####
    if (self.mixed_field_direction is None) != (
      self.mixed_field_direction_audit is None
    ):
      raise ValueError(
        'mixed-field direction result and audit must be retained together'
      )
    ####
    if self.mixed_field_direction is not None:
      if self.source_mixed_field_reconciliation is None:
        raise ValueError(
          'mixed-field direction requires the source mixed-field reconciliation'
        )
      ####
      if (
        self.mixed_field_direction.request is None
        or self.mixed_field_direction.request.reconciliation
        is not self.source_mixed_field_reconciliation
      ):
        raise ValueError(
          'mixed-field direction must consume the exact source reconciliation'
        )
      ####
      if (
        self.mixed_field_direction_audit is None
        or self.mixed_field_direction_audit.candidate
        is not self.mixed_field_direction
      ):
        raise ValueError(
          'mixed-field direction audit must audit the retained direction'
        )
      ####
    ####
    for name, state in (
      ('source_mixed_field_reconciliation', self.source_state),
      ('selected_mixed_field_reconciliation', self.selected_state),
    ):
      reconciliation = getattr(self, name)
      if reconciliation is None:
        continue
      ####
      if state is None or state.final_equation is None:
        raise ValueError(
          f'{name} requires the corresponding retained state equation'
        )
      ####
      if reconciliation.request is None or reconciliation.request.field is not state.final_equation:
        raise ValueError(
          f'{name} must consume the exact corresponding state equation'
        )
      ####
      if reconciliation.request.mixed_boundary_residual is not self.mixed_boundary_residual or (
        reconciliation.request.mixed_boundary_residual_audit
        is not self.mixed_boundary_residual_audit
      ):
        raise ValueError(
          f'{name} must consume the exact mixed-boundary residual objects'
        )
      ####
    ####
    attempts = tuple(self.attempted_states)
    if any(
      not isinstance(
        attempt,
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
      )
      for attempt in attempts
    ):
      raise TypeError('attempted_states must contain typed state packets')
    ####
    object.__setattr__(self, 'attempted_states', attempts)
    for name in ('source_residual_vector', 'selected_residual_vector'):
      value = tuple(float(item) for item in getattr(self, name))
      if value:
        value = _vector(value, name)
      ####
      object.__setattr__(self, name, value)
    ####
    for name in (
      'source_lineage_verified',
      'state_update_consumed',
      'mixed_characteristic_boundary_consumed',
      'mixed_characteristic_boundary_audit_verified',
      'mixed_boundary_residual_consumed',
      'mixed_boundary_residual_audit_verified',
      'mixed_field_reconciliation_consumed',
      'mixed_field_reconciliation_audit_verified',
      'mixed_field_direction_consumed',
      'mixed_field_direction_audit_verified',
      'mixed_field_componentwise_non_worsening',
      'mixed_field_strict_component_descent',
      'signed_state_profile_direction_consumed',
      'candidate_vectors_consistent',
      'componentwise_non_worsening',
      'strict_component_descent',
      'independent_replays_verified',
      'physical_centerline_boundary_equation_requested',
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
      raise ValueError('state update cannot claim canonical/global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('state update must remain promotion-blocked')
    ####
    if self.selected_state is not None and self.selected_state not in attempts:
      raise ValueError('selected_state must be one of attempted_states')
    ####
    if self.selected_state_audit is not None and (
      self.selected_state is None
      or self.selected_state_audit.candidate is not self.selected_state
    ):
      raise ValueError('selected_state_audit must audit selected_state')
    ####
    if self.signed_residual_direction is not None and (
      self.signed_residual_direction.request is None
      or self.signed_residual_direction.request.source_state
      is not self.source_state
    ):
      raise ValueError(
        'signed_residual_direction must consume the exact source state'
      )
    ####
    if self.signed_residual_direction_audit is not None and (
      self.signed_residual_direction is None
      or self.signed_residual_direction_audit.candidate
      is not self.signed_residual_direction
    ):
      raise ValueError(
        'signed_residual_direction_audit must audit the retained direction'
      )
    ####
    if self.signed_residual_direction_admission is not None and (
      self.signed_residual_direction is None
      or self.signed_residual_direction_admission.direction
      is not self.signed_residual_direction
    ):
      raise ValueError(
        'signed_residual_direction_admission must consume the retained direction'
      )
    ####
    if self.signed_residual_direction_admission_audit is not None and (
      self.signed_residual_direction_admission is None
      or self.signed_residual_direction_admission_audit.candidate
      is not self.signed_residual_direction_admission
    ):
      raise ValueError(
        'signed_residual_direction_admission_audit must audit the retained admission'
      )
    ####
    if self.state_profile_jacobian is not None and (
      self.state_profile_jacobian.request is None
      or self.state_profile_jacobian.request.source_state is not self.source_state
    ):
      raise ValueError(
        'state_profile_jacobian must consume the exact source state'
      )
    ####
    if self.state_profile_jacobian_audit is not None and (
      self.state_profile_jacobian is None
      or self.state_profile_jacobian_audit.candidate is not self.state_profile_jacobian
    ):
      raise ValueError(
        'state_profile_jacobian_audit must audit the retained Jacobian'
      )
    ####
    if self.downstream_state_profile_response is not None and (
      self.downstream_state_profile_response.request is None
      or self.downstream_state_profile_response.request.source_state
      is not self.source_state
    ):
      raise ValueError(
        'downstream_state_profile_response must consume the exact source state'
      )
    ####
    if self.downstream_state_profile_response_audit is not None and (
      self.downstream_state_profile_response is None
      or self.downstream_state_profile_response_audit.candidate
      is not self.downstream_state_profile_response
    ):
      raise ValueError(
        'downstream_state_profile_response_audit must audit the retained response'
      )
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    mixed_boundary_gate = bool(
      self.request is None
      or self.request.mixed_characteristic_boundary is None
      or (
        self.mixed_characteristic_boundary_consumed
        and self.mixed_characteristic_boundary_audit_verified
      )
    )
    mixed_boundary_residual_gate = bool(
      self.request is None
      or self.request.mixed_boundary_residual is None
      or (
        self.mixed_boundary_residual_consumed
        and self.mixed_boundary_residual_audit_verified
      )
    )
    mixed_field_reconciliation_gate = bool(
      self.request is None
      or not self.request.consume_mixed_field_reconciliation
      or (
        self.mixed_field_reconciliation_consumed
        and self.mixed_field_reconciliation_audit_verified
        and self.mixed_field_componentwise_non_worsening
        and self.mixed_field_strict_component_descent
        and self.selected_mixed_field_reconciliation is not None
        and self.selected_mixed_field_reconciliation.converged
        and self.selected_mixed_field_reconciliation_audit is not None
        and self.selected_mixed_field_reconciliation_audit.converged
      )
    )
    mixed_field_direction_gate = bool(
      self.request is None
      or not self.request.consume_audited_mixed_field_direction
      or (
        self.mixed_field_direction_consumed
        and self.mixed_field_direction_audit_verified
        and self.mixed_field_direction is not None
        and self.mixed_field_direction.converged
        and self.mixed_field_direction_audit is not None
        and self.mixed_field_direction_audit.converged
      )
    )
    signed_state_profile_direction_verified = bool(
      self.request is None
      or not (
        self.request.consume_signed_residual_state_profile_direction
        or self.request.require_signed_residual_direction_admission
      )
      or self.signed_state_profile_direction_consumed
    )
    signed_direction_admission_verified = bool(
      self.request is None
      or not self.request.require_signed_residual_direction_admission
      or (
        self.signed_residual_direction_admission is not None
        and self.signed_residual_direction_admission.converged
        and self.signed_residual_direction_admission_audit is not None
        and self.signed_residual_direction_admission_audit.converged
      )
    )
    state_profile_jacobian_verified = bool(
      self.request is None
      or not self.request.consume_audited_state_profile_jacobian
      or (
        self.state_profile_jacobian is not None
        and self.state_profile_jacobian.converged
        and self.state_profile_jacobian_audit is not None
        and self.state_profile_jacobian_audit.converged
      )
    )
    downstream_state_profile_response_verified = bool(
      self.request is None
      or not self.request.consume_audited_downstream_state_profile_response
      or (
        self.downstream_state_profile_response is not None
        and self.downstream_state_profile_response.status
        is (
          MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseStatus
          .CONVERGED_RESEARCH_DOWNSTREAM_STATE_PROFILE_RESPONSE
        )
        and self.downstream_state_profile_response_audit is not None
        and self.downstream_state_profile_response_audit.converged
      )
    )
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateStatus
      .CONVERGED_RESEARCH_COUPLED_STATE_UPDATE
      and self.source_lineage_verified
      and self.state_update_consumed
      and self.candidate_vectors_consistent
      and self.componentwise_non_worsening
      and self.strict_component_descent
      and self.independent_replays_verified
      and mixed_boundary_gate
      and mixed_boundary_residual_gate
      and mixed_field_reconciliation_gate
      and mixed_field_direction_gate
      and self.selected_state is not None
      and self.selected_state.converged
      and self.selected_state_audit is not None
      and self.selected_state_audit.converged
      and signed_state_profile_direction_verified
      and state_profile_jacobian_verified
      and downstream_state_profile_response_verified
      and signed_direction_admission_verified
    )
  ####

  @property
  def mixed_field_channel_names(self) -> tuple[str, ...]:
    """Return the exact mixed-field channel names for the retained comparison."""

    source = self.source_mixed_field_reconciliation
    selected = self.selected_mixed_field_reconciliation
    if source is None or selected is None:
      return ()
    ####
    if source.channel_names != selected.channel_names:
      return ()
    ####
    if len(source.combined_residual_vector) != len(selected.combined_residual_vector):
      return ()
    ####
    return source.channel_names
  ####

  @property
  def mixed_field_component_deltas(self) -> tuple[float, ...]:
    """Return selected-minus-source residual deltas in channel order."""

    source = self.source_mixed_field_reconciliation
    selected = self.selected_mixed_field_reconciliation
    if source is None or selected is None:
      return ()
    ####
    before = source.combined_residual_vector
    after = selected.combined_residual_vector
    if len(before) != len(after):
      return ()
    ####
    return tuple(next_value - current for current, next_value in zip(before, after, strict=True))
  ####

  @property
  def mixed_field_non_worsening_by_channel(self) -> tuple[bool, ...]:
    """Return the component-wise non-worsening decision for each channel."""

    source = self.source_mixed_field_reconciliation
    selected = self.selected_mixed_field_reconciliation
    if source is None or selected is None:
      return ()
    ####
    before = source.combined_residual_vector
    after = selected.combined_residual_vector
    if len(before) != len(after):
      return ()
    ####
    return tuple(
      next_value
      <= current + _RESIDUAL_COMPARISON_TOLERANCE * max(1.0, abs(current))
      for current, next_value in zip(before, after, strict=True)
    )
  ####

  @property
  def mixed_field_strict_descent_by_channel(self) -> tuple[bool, ...]:
    """Return the component-wise strict-descent decision for each channel."""

    source = self.source_mixed_field_reconciliation
    selected = self.selected_mixed_field_reconciliation
    if source is None or selected is None:
      return ()
    ####
    before = source.combined_residual_vector
    after = selected.combined_residual_vector
    if len(before) != len(after):
      return ()
    ####
    return tuple(
      next_value
      < current - _RESIDUAL_COMPARISON_TOLERANCE * max(1.0, abs(current))
      for current, next_value in zip(before, after, strict=True)
    )
  ####

  @property
  def mixed_field_worsening_channel_names(self) -> tuple[str, ...]:
    """Return named mixed-field channels that worsened in the selected step."""

    names = self.mixed_field_channel_names
    decisions = self.mixed_field_non_worsening_by_channel
    if len(names) != len(decisions):
      return ()
    ####
    return tuple(name for name, non_worsening in zip(names, decisions, strict=True) if not non_worsening)
  ####

  @property
  def mixed_field_strict_descent_channel_names(self) -> tuple[str, ...]:
    """Return named mixed-field channels with strict residual descent."""

    names = self.mixed_field_channel_names
    decisions = self.mixed_field_strict_descent_by_channel
    if len(names) != len(decisions):
      return ()
    ####
    return tuple(name for name, strict in zip(names, decisions, strict=True) if strict)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'source_closure_fingerprint': (
        None
        if self.source_state is None or self.source_state.final_closure is None
        else self.source_state.final_closure_fingerprint
      ),
      'source_residual_vector': self.source_residual_vector,
      'selected_residual_vector': self.selected_residual_vector,
      'residual_channel_names': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MOVING_UPSTREAM_STATE_EQUATION_PHYSICAL_RESIDUAL_NAMES
        if self.physical_centerline_boundary_equation_requested
        else MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MOVING_UPSTREAM_STATE_EQUATION_RESIDUAL_NAMES
      ),
      'selected_componentwise_worsening_indices': (
        _worsening_indices(
          self.source_residual_vector,
          self.selected_residual_vector,
        )
      ),
      'selected_componentwise_strict_descent_indices': (
        _strict_descent_indices(
          self.source_residual_vector,
          self.selected_residual_vector,
        )
      ),
      'selected_componentwise_maximum_worsening': _maximum_worsening(
        self.source_residual_vector,
        self.selected_residual_vector,
      ),
      'source_lineage_verified': self.source_lineage_verified,
      'state_update_consumed': self.state_update_consumed,
      'mixed_characteristic_boundary_consumed': (
        self.mixed_characteristic_boundary_consumed
      ),
      'mixed_characteristic_boundary_audit_verified': (
        self.mixed_characteristic_boundary_audit_verified
      ),
      'mixed_boundary_residual_consumed': (
        self.mixed_boundary_residual_consumed
      ),
      'mixed_boundary_residual_audit_verified': (
        self.mixed_boundary_residual_audit_verified
      ),
      'mixed_field_reconciliation_consumed': (
        self.mixed_field_reconciliation_consumed
      ),
      'mixed_field_reconciliation_audit_verified': (
        self.mixed_field_reconciliation_audit_verified
      ),
      'mixed_field_direction_consumed': self.mixed_field_direction_consumed,
      'mixed_field_direction_audit_verified': (
        self.mixed_field_direction_audit_verified
      ),
      'mixed_field_componentwise_non_worsening': (
        self.mixed_field_componentwise_non_worsening
      ),
      'mixed_field_strict_component_descent': (
        self.mixed_field_strict_component_descent
      ),
      'mixed_field_channel_names': self.mixed_field_channel_names,
      'mixed_field_component_deltas': self.mixed_field_component_deltas,
      'mixed_field_non_worsening_by_channel': (
        self.mixed_field_non_worsening_by_channel
      ),
      'mixed_field_strict_descent_by_channel': (
        self.mixed_field_strict_descent_by_channel
      ),
      'mixed_field_worsening_channel_names': (
        self.mixed_field_worsening_channel_names
      ),
      'mixed_field_strict_descent_channel_names': (
        self.mixed_field_strict_descent_channel_names
      ),
      'signed_state_profile_direction_consumed': (
        self.signed_state_profile_direction_consumed
      ),
      'candidate_vectors_consistent': self.candidate_vectors_consistent,
      'componentwise_non_worsening': self.componentwise_non_worsening,
      'strict_component_descent': self.strict_component_descent,
      'independent_replays_verified': self.independent_replays_verified,
      'physical_centerline_boundary_equation_requested': (
        self.physical_centerline_boundary_equation_requested
      ),
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'line_search': None if self.line_search is None else self.line_search.as_report(),
      'attempted_states': tuple(state.as_report() for state in self.attempted_states),
      'selected_state': (
        None if self.selected_state is None else self.selected_state.as_report()
      ),
      'selected_state_audit': (
        None
        if self.selected_state_audit is None
        else self.selected_state_audit.as_report()
      ),
      'mixed_characteristic_boundary': (
        None
        if self.mixed_characteristic_boundary is None
        else self.mixed_characteristic_boundary.as_report()
      ),
      'mixed_characteristic_boundary_audit': (
        None
        if self.mixed_characteristic_boundary_audit is None
        else self.mixed_characteristic_boundary_audit.as_report()
      ),
      'mixed_boundary_residual': (
        None
        if self.mixed_boundary_residual is None
        else self.mixed_boundary_residual.as_report()
      ),
      'mixed_boundary_residual_audit': (
        None
        if self.mixed_boundary_residual_audit is None
        else self.mixed_boundary_residual_audit.as_report()
      ),
      'source_mixed_field_reconciliation': (
        None
        if self.source_mixed_field_reconciliation is None
        else self.source_mixed_field_reconciliation.as_report()
      ),
      'source_mixed_field_reconciliation_audit': (
        None
        if self.source_mixed_field_reconciliation_audit is None
        else self.source_mixed_field_reconciliation_audit.as_report()
      ),
      'selected_mixed_field_reconciliation': (
        None
        if self.selected_mixed_field_reconciliation is None
        else self.selected_mixed_field_reconciliation.as_report()
      ),
      'selected_mixed_field_reconciliation_audit': (
        None
        if self.selected_mixed_field_reconciliation_audit is None
        else self.selected_mixed_field_reconciliation_audit.as_report()
      ),
      'mixed_field_direction': (
        None
        if self.mixed_field_direction is None
        else self.mixed_field_direction.as_report()
      ),
      'mixed_field_direction_audit': (
        None
        if self.mixed_field_direction_audit is None
        else self.mixed_field_direction_audit.as_report()
      ),
      'signed_residual_direction': (
        None
        if self.signed_residual_direction is None
        else self.signed_residual_direction.as_report()
      ),
      'signed_residual_direction_audit': (
        None
        if self.signed_residual_direction_audit is None
        else self.signed_residual_direction_audit.as_report()
      ),
      'signed_residual_direction_admission': (
        None
        if self.signed_residual_direction_admission is None
        else self.signed_residual_direction_admission.as_report()
      ),
      'signed_residual_direction_admission_audit': (
        None
        if self.signed_residual_direction_admission_audit is None
        else self.signed_residual_direction_admission_audit.as_report()
      ),
      'state_profile_jacobian': (
        None
        if self.state_profile_jacobian is None
        else self.state_profile_jacobian.as_report()
      ),
      'state_profile_jacobian_audit': (
        None
        if self.state_profile_jacobian_audit is None
        else self.state_profile_jacobian_audit.as_report()
      ),
      'downstream_state_profile_response': (
        None
        if self.downstream_state_profile_response is None
        else self.downstream_state_profile_response.as_report()
      ),
      'downstream_state_profile_response_audit': (
        None
        if self.downstream_state_profile_response_audit is None
        else self.downstream_state_profile_response_audit.as_report()
      ),
      'request': None if self.request is None else self.request.as_report(),
      'message': self.message,
    }
  ####
####


def run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update(
  request: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest,
) -> MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult:
  """Consume one exact state packet and build a fresh candidate state packet."""

  status_type = MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed state-update request')
  ####
  mixed_boundary = request.mixed_characteristic_boundary
  mixed_boundary_audit = request.mixed_characteristic_boundary_audit
  mixed_boundary_residual = request.mixed_boundary_residual
  mixed_boundary_residual_audit = request.mixed_boundary_residual_audit
  mixed_boundary_consumed = mixed_boundary is not None
  mixed_boundary_audit_verified = False
  mixed_boundary_residual_consumed = mixed_boundary_residual is not None
  mixed_boundary_residual_audit_verified = False
  if mixed_boundary is not None and not mixed_boundary.converged:
    return _failure(
      status_type.MIXED_CHARACTERISTIC_BOUNDARY_REQUIRED,
      'solver-owned mixed-regime state update requires a converged exact '
      'primitive/characteristic boundary handoff',
      request=request,
    )
  ####
  if mixed_boundary is not None and not (
    mixed_boundary_audit is not None
    and mixed_boundary_audit.converged
    and mixed_boundary_audit.candidate is mixed_boundary
  ):
    return _failure(
      status_type.MIXED_CHARACTERISTIC_BOUNDARY_AUDIT_REQUIRED,
      'solver-owned mixed-regime state update requires the independent audit '
      'of its exact primitive/characteristic boundary handoff',
      request=request,
    )
  ####
  mixed_boundary_audit_verified = mixed_boundary is not None
  if mixed_boundary_residual is not None and not mixed_boundary_residual.converged:
    return _failure(
      status_type.MIXED_BOUNDARY_RESIDUAL_REQUIRED,
      'solver-owned mixed-regime state update requires a converged exact '
      'mixed-boundary residual assembly',
      request=request,
    )
  ####
  if mixed_boundary_residual is not None and not (
    mixed_boundary_residual_audit is not None
    and mixed_boundary_residual_audit.converged
    and mixed_boundary_residual_audit.candidate is mixed_boundary_residual
  ):
    return _failure(
      status_type.MIXED_BOUNDARY_RESIDUAL_AUDIT_REQUIRED,
      'solver-owned mixed-regime state update requires the independent audit '
      'of its exact mixed-boundary residual assembly',
      request=request,
    )
  ####
  if mixed_boundary_residual is not None and (
    mixed_boundary_residual.request is None
    or mixed_boundary_residual.request.target_boundary is not mixed_boundary
    or mixed_boundary_residual.request.target_boundary_audit
    is not mixed_boundary_audit
  ):
    return _failure(
      status_type.MIXED_BOUNDARY_RESIDUAL_LINEAGE_FAILURE,
      'solver-owned mixed-regime state update received a residual detached '
      'from the exact mixed-characteristic boundary handoff',
      request=request,
    )
  ####
  mixed_boundary_residual_audit_verified = mixed_boundary_residual is not None
  source_state = request.source_state
  source_closure = source_state.final_closure
  source_downstream = source_state.final_downstream
  if not isinstance(source_closure, MocReflectedDomainGlobalPhysicalClosureResult):
    return _failure(
      status_type.SOURCE_STATE_FAILURE,
      'source state retained no exact final physical closure',
      request=request,
      source_state=source_state,
    )
  ####
  if not isinstance(source_downstream, MocReflectedDomainGlobalCoupledDownstreamResult):
    return _failure(
      status_type.SOURCE_STATE_FAILURE,
      'source state retained no exact final coupled downstream result',
      request=request,
      source_state=source_state,
    )
  ####
  if not source_state.state_available:
    return _failure(
      status_type.SOURCE_STATE_FAILURE,
      'source state failed its solver-owned availability gates',
      request=request,
      source_state=source_state,
    )
  ####
  source_mixed_field_reconciliation = None
  source_mixed_field_reconciliation_audit = None
  mixed_field_direction = None
  mixed_field_direction_audit = None
  mixed_field_reconciliation_consumed = False
  mixed_field_reconciliation_audit_verified = False
  mixed_field_direction_consumed = False
  mixed_field_direction_audit_verified = False
  mixed_field_componentwise_non_worsening = False
  mixed_field_strict_component_descent = False
  if request.consume_mixed_field_reconciliation:
    if mixed_boundary_residual is None or mixed_boundary_residual_audit is None:
      return _failure(
        status_type.MIXED_FIELD_RECONCILIATION_REQUIRED,
        'mixed-field reconciliation consumption requires the exact mixed-'
        'boundary residual and independent audit',
        request=request,
        source_state=source_state,
      )
    ####
    if source_state.final_equation is None:
      return _failure(
        status_type.MIXED_FIELD_RECONCILIATION_REQUIRED,
        'source state retained no final upstream field equation for mixed-field '
        'reconciliation',
        request=request,
        source_state=source_state,
      )
    ####
    try:
      (
        source_mixed_field_reconciliation,
        source_mixed_field_reconciliation_audit,
      ) = _assemble_mixed_field_reconciliation(
        source_state.final_equation,
        mixed_boundary_residual,
        mixed_boundary_residual_audit,
        request.mixed_field_reconciliation_options,
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _failure(
        status_type.MIXED_FIELD_RECONCILIATION_FAILURE,
        f'source mixed-field reconciliation raised: {error}',
        request=request,
        source_state=source_state,
      )
    ####
    mixed_field_reconciliation_consumed = bool(
      source_mixed_field_reconciliation.field_consumed
    )
    mixed_field_reconciliation_audit_verified = _mixed_field_reconciliation_replayed(
      source_mixed_field_reconciliation,
      source_mixed_field_reconciliation_audit,
    )
    if not mixed_field_reconciliation_consumed:
      return _failure(
        status_type.MIXED_FIELD_RECONCILIATION_REQUIRED,
        'source mixed-field reconciliation did not consume the retained field '
        'and mixed-boundary channels',
        request=request,
        source_state=source_state,
        source_mixed_field_reconciliation=source_mixed_field_reconciliation,
        source_mixed_field_reconciliation_audit=(
          source_mixed_field_reconciliation_audit
        ),
      )
    ####
    if not mixed_field_reconciliation_audit_verified:
      return _failure(
        status_type.MIXED_FIELD_RECONCILIATION_AUDIT_REQUIRED,
        'source mixed-field reconciliation was not independently replayed',
        request=request,
        source_state=source_state,
        source_mixed_field_reconciliation=source_mixed_field_reconciliation,
        source_mixed_field_reconciliation_audit=(
          source_mixed_field_reconciliation_audit
        ),
        mixed_field_reconciliation_consumed=True,
      )
    ####
    if request.consume_audited_mixed_field_direction:
      try:
        direction_options = dict(request.mixed_field_direction_options or {})
        reserved_direction_options = tuple(
          key for key in ('reconciliation', 'reconciliation_audit')
          if key in direction_options
        )
        if reserved_direction_options:
          raise ValueError(
            'mixed_field_direction_options cannot override exact '
            'reconciliation objects: ' + ', '.join(reserved_direction_options)
          )
        ####
        mixed_field_direction = (
          run_reflected_domain_global_mixed_regime_mixed_field_direction(
            MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest(
              reconciliation=source_mixed_field_reconciliation,
              reconciliation_audit=source_mixed_field_reconciliation_audit,
              **direction_options,
            )
          )
        )
        mixed_field_direction_audit = (
          audit_reflected_domain_global_mixed_regime_mixed_field_direction(
            mixed_field_direction
          )
        )
      except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
        return _failure(
          status_type.MIXED_FIELD_DIRECTION_FAILURE,
          f'source mixed-field direction raised: {error}',
          request=request,
          source_state=source_state,
          source_mixed_field_reconciliation=source_mixed_field_reconciliation,
          source_mixed_field_reconciliation_audit=(
            source_mixed_field_reconciliation_audit
          ),
          mixed_field_reconciliation_consumed=True,
          mixed_field_reconciliation_audit_verified=True,
        )
      ####
      mixed_field_direction_consumed = bool(
        mixed_field_direction.direction_consumed
      )
      mixed_field_direction_audit_verified = bool(
        mixed_field_direction_audit is not None
        and mixed_field_direction_audit.converged
        and mixed_field_direction_audit.candidate is mixed_field_direction
      )
      if not mixed_field_direction_consumed:
        return _failure(
          status_type.MIXED_FIELD_DIRECTION_FAILURE,
          'source mixed-field direction did not consume its exact response '
          'packet',
          request=request,
          source_state=source_state,
          source_mixed_field_reconciliation=source_mixed_field_reconciliation,
          source_mixed_field_reconciliation_audit=(
            source_mixed_field_reconciliation_audit
          ),
          mixed_field_direction=mixed_field_direction,
          mixed_field_direction_audit=mixed_field_direction_audit,
          mixed_field_reconciliation_consumed=True,
          mixed_field_reconciliation_audit_verified=True,
          mixed_field_direction_consumed=False,
        )
      ####
      if not mixed_field_direction_audit_verified:
        return _failure(
          status_type.MIXED_FIELD_DIRECTION_AUDIT_REQUIRED,
          'source mixed-field direction was not independently replayed',
          request=request,
          source_state=source_state,
          source_mixed_field_reconciliation=source_mixed_field_reconciliation,
          source_mixed_field_reconciliation_audit=(
            source_mixed_field_reconciliation_audit
          ),
          mixed_field_direction=mixed_field_direction,
          mixed_field_direction_audit=mixed_field_direction_audit,
          mixed_field_reconciliation_consumed=True,
          mixed_field_reconciliation_audit_verified=True,
          mixed_field_direction_consumed=True,
          mixed_field_direction_audit_verified=False,
        )
      ####
    ####
  ####
  state_profile_direction_requested = bool(
    request.consume_signed_residual_state_profile_direction
    or request.consume_audited_state_profile_jacobian
    or request.consume_audited_downstream_state_profile_response
    or request.consume_audited_mixed_field_direction
    or request.require_signed_residual_direction_admission
  )
  signed_residual_direction = None
  signed_residual_direction_audit = None
  signed_residual_direction_admission = None
  signed_residual_direction_admission_audit = None
  state_profile_jacobian = None
  state_profile_jacobian_audit = None
  downstream_state_profile_response = None
  downstream_state_profile_response_audit = None
  if request.consume_signed_residual_direction or state_profile_direction_requested:
    try:
      direction_options = dict(request.signed_residual_direction_options or {})
      if 'source_state' in direction_options:
        raise ValueError(
          'signed_residual_direction_options cannot override source_state'
        )
      ####
      signed_residual_direction = (
        run_reflected_domain_global_mixed_regime_signed_residual_direction(
          MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionRequest(
            source_state=source_state,
            **direction_options,
          )
        )
      )
      signed_residual_direction_audit = (
        audit_reflected_domain_global_mixed_regime_signed_residual_direction(
          signed_residual_direction
        )
      )
    except (ArithmeticError, TypeError, ValueError) as error:
      return _failure(
        (
          status_type.MIXED_FIELD_DIRECTION_FAILURE
          if request.consume_audited_mixed_field_direction
          else status_type.DOWNSTREAM_STATE_PROFILE_RESPONSE_FAILURE
          if request.consume_audited_downstream_state_profile_response
          else status_type.SIGNED_DIRECTION_FAILURE
        ),
        f'signed residual direction request failed closed: {error}',
        request=request,
        source_state=source_state,
        signed_residual_direction=signed_residual_direction,
        signed_residual_direction_audit=signed_residual_direction_audit,
      )
    ####
    if (
      not signed_residual_direction.converged
      or signed_residual_direction_audit is None
      or not signed_residual_direction_audit.converged
    ):
      return _failure(
        (
          status_type.MIXED_FIELD_DIRECTION_FAILURE
          if request.consume_audited_mixed_field_direction
          else status_type.SIGNED_DIRECTION_FAILURE
        ),
        'signed residual direction was not independently replayed',
        request=request,
        source_state=source_state,
        signed_residual_direction=signed_residual_direction,
        signed_residual_direction_audit=signed_residual_direction_audit,
      )
    ####
  ####
  state_resolve_options = dict(request.state_resolve_options or {})
  if state_profile_direction_requested:
    try:
      if signed_residual_direction is None:
        raise ValueError(
          'state-profile signed-direction consumption requires a retained '
          'signed residual direction'
        )
      ####
      if request.consume_audited_mixed_field_direction:
        if mixed_field_direction is None or not mixed_field_direction.converged:
          raise ValueError(
            'audited mixed-field direction consumption requires a converged '
            'retained mixed-field response'
          )
        ####
        profile_direction_offsets = mixed_field_direction.offset_by_segment
      elif request.consume_audited_downstream_state_profile_response:
        response_options = dict(
          request.downstream_state_profile_response_options or {}
        )
        if 'source_state' in response_options:
          raise ValueError(
            'downstream_state_profile_response_options cannot override '
            'source_state'
          )
        ####
        downstream_state_profile_response = (
          run_reflected_domain_global_mixed_regime_downstream_state_profile_response(
            MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseRequest(
              source_state=source_state,
              **response_options,
            )
          )
        )
        downstream_state_profile_response_audit = (
          audit_reflected_domain_global_mixed_regime_downstream_state_profile_response(
            downstream_state_profile_response
          )
        )
        if (
          downstream_state_profile_response.status
          is not (
            MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseStatus
            .CONVERGED_RESEARCH_DOWNSTREAM_STATE_PROFILE_RESPONSE
          )
          or downstream_state_profile_response_audit is None
          or not downstream_state_profile_response_audit.converged
        ):
          raise ValueError(
            'complete downstream state-profile response was not independently '
            'replayed: '
            f'{downstream_state_profile_response.message}'
          )
        ####
        profile_direction_offsets = (
          downstream_state_profile_response.proposed_profile_offset_by_segment
        )
      elif request.consume_audited_state_profile_jacobian:
        jacobian_options = dict(request.state_profile_jacobian_options or {})
        reserved_jacobian_options = tuple(
          key for key in ('source_state', 'direction') if key in jacobian_options
        )
        if reserved_jacobian_options:
          raise ValueError(
            'state_profile_jacobian_options cannot override positional controls: '
            + ', '.join(reserved_jacobian_options)
          )
        ####
        state_profile_jacobian = (
          run_reflected_domain_global_mixed_regime_state_profile_jacobian(
            MocReflectedDomainGlobalMixedRegimeStateProfileJacobianRequest(
              source_state=source_state,
              direction=signed_residual_direction,
              **jacobian_options,
            )
          )
        )
        state_profile_jacobian_audit = (
          audit_reflected_domain_global_mixed_regime_state_profile_jacobian(
            state_profile_jacobian
          )
        )
        if (
          not state_profile_jacobian.converged
          or not state_profile_jacobian_audit.converged
        ):
          raise ValueError(
            'state-profile Jacobian was not independently replayed: '
            f'{state_profile_jacobian.message}'
          )
        ####
        profile_direction_offsets = state_profile_jacobian.offset_by_segment
      else:
        source_coupled_request = source_downstream.coupled_request
        if source_coupled_request is None:
          raise ValueError(
            'state-profile signed-direction consumption requires the source '
            'downstream request resolution'
          )
        ####
        profile_direction_offsets = _signed_state_profile_direction_offsets(
          signed_residual_direction,
          gain=request.signed_state_profile_direction_gain,
          transverse_cell_count=source_coupled_request.transverse_cell_count,
        )
      ####
      if request.signed_state_profile_direction_orientation == -1:
        profile_direction_offsets = _orient_state_profile_direction_offsets(
          profile_direction_offsets,
          request.signed_state_profile_direction_orientation,
        )
      ####
      supplied_offsets = state_resolve_options.get(
        'conservative_state_profile_offset_by_segment'
      )
      if supplied_offsets is not None:
        normalized_supplied_offsets = tuple(
          tuple(float(value) for value in offset)
          for offset in supplied_offsets
        )
        if normalized_supplied_offsets != profile_direction_offsets:
          raise ValueError(
            'state_resolve_options cannot override the retained signed '
            'state-profile direction'
          )
        ####
      else:
        state_resolve_options[
          'conservative_state_profile_offset_by_segment'
        ] = profile_direction_offsets
      ####
    except (ArithmeticError, TypeError, ValueError) as error:
      return _failure(
        (
          status_type.MIXED_FIELD_DIRECTION_FAILURE
          if request.consume_audited_mixed_field_direction
          else status_type.DOWNSTREAM_STATE_PROFILE_RESPONSE_FAILURE
          if request.consume_audited_downstream_state_profile_response
          else status_type.SIGNED_DIRECTION_FAILURE
        ),
        f'signed state-profile direction request failed closed: {error}',
        request=request,
        source_state=source_state,
        signed_residual_direction=signed_residual_direction,
        signed_residual_direction_audit=signed_residual_direction_audit,
        state_profile_jacobian=state_profile_jacobian,
        state_profile_jacobian_audit=state_profile_jacobian_audit,
        downstream_state_profile_response=downstream_state_profile_response,
        downstream_state_profile_response_audit=(
          downstream_state_profile_response_audit
        ),
      )
    ####
  ####
  try:
    line_search = run_reflected_domain_global_mixed_regime_moving_upstream_state_equation_line_search(
      source_closure,
      source_downstream,
      reference_total_temperature_K=request.reference_total_temperature_K,
      correction_fractions=request.correction_fractions,
      equation_options=dict(request.equation_options or {}),
      moving_interface_options=dict(request.moving_interface_options or {}),
      state_resolve_options=state_resolve_options,
      state_boundary_condition_options=dict(
        request.state_boundary_condition_options or {}
      ),
      downstream_options=dict(request.downstream_options or {}),
      geometry_response_options=dict(request.geometry_response_options or {}),
      max_equation_pseudo_iterations=request.max_equation_pseudo_iterations,
      consumer_id=request.consumer_id,
      use_physical_centerline_boundary_equation=(
        request.use_physical_centerline_boundary_equation
      ),
      # The moving/global step solves on the post-geometry frame first and
      # reuses the bounded profile only when that full frame matches.  A
      # changed frame keeps its fresh baseline and requires a new outer-step
      # direction instead of a stale-profile carryover.
      refresh_state_profile_after_geometry=True,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.CANDIDATE_FAILURE,
      f'state-aware moving/global line search raised: {error}',
      request=request,
      source_state=source_state,
    )
  ####
  source_lineage_verified = bool(
    line_search.source_closure is source_closure
    and line_search.source_downstream is source_downstream
    and line_search.source_lineage_verified
  )
  if not source_lineage_verified:
    return _failure(
      status_type.LINEAGE_FAILURE,
      'state-aware line search did not retain the exact source closure and '
      'downstream identities',
      request=request,
      source_state=source_state,
      line_search=line_search,
    )
  ####
  source_vector = source_state.final_residual_vector
  baseline = tuple(line_search.baseline_residual_vector)
  candidate_vectors_consistent = bool(
    len(source_vector) == _RESIDUAL_CHANNEL_COUNT
    and baseline == source_vector
  )
  if not candidate_vectors_consistent:
    return _failure(
      status_type.RESIDUAL_VECTOR_FAILURE,
      'state-aware line search baseline did not exactly match the source '
      'coupled-state residual vector',
      request=request,
      source_state=source_state,
      line_search=line_search,
      source_lineage_verified=source_lineage_verified,
      source_residual_vector=source_vector,
      candidate_vectors_consistent=False,
    )
  ####
  attempted_states: list[MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState] = []
  for attempt in line_search.attempts:
    try:
      candidate_state = build_reflected_domain_global_mixed_regime_solver_owned_coupled_state(
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest(
          corrector=attempt,
          require_incoming_characteristic_data=(
            request.require_incoming_characteristic_data
          ),
          require_signed_moving_channels=request.require_signed_moving_channels,
          source=(f'{request.source}:candidate-{len(attempted_states)}'),
        )
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _failure(
        status_type.CANDIDATE_FAILURE,
        f'candidate coupled-state assembly raised: {error}',
        request=request,
        source_state=source_state,
        line_search=line_search,
        attempted_states=tuple(attempted_states),
        source_lineage_verified=source_lineage_verified,
        source_residual_vector=source_vector,
        candidate_vectors_consistent=candidate_vectors_consistent,
      )
    ####
    attempted_states.append(candidate_state)
  ####
  if not attempted_states:
    return _failure(
      status_type.CANDIDATE_FAILURE,
      'state-aware line search retained no candidate attempts',
      request=request,
      source_state=source_state,
      line_search=line_search,
      source_lineage_verified=source_lineage_verified,
      source_residual_vector=source_vector,
      candidate_vectors_consistent=candidate_vectors_consistent,
    )
  ####
  selected_attempt = line_search.selected_attempt
  selected_state = next(
    (
      state
      for state in attempted_states
      if state.request is not None
      and selected_attempt is not None
      and state.request.corrector is selected_attempt
    ),
    attempted_states[-1],
  )
  selected_vector = selected_state.final_residual_vector
  if selected_attempt is not None and tuple(
    selected_attempt.final_combined_residual_vector
  ) != selected_vector:
    return _failure(
      status_type.RESIDUAL_VECTOR_FAILURE,
      'selected coupled-state packet did not retain the exact line-search '
      'final residual vector',
      request=request,
      source_state=source_state,
      line_search=line_search,
      attempted_states=tuple(attempted_states),
      selected_state=selected_state,
      source_lineage_verified=source_lineage_verified,
      source_residual_vector=source_vector,
      selected_residual_vector=selected_vector,
      candidate_vectors_consistent=False,
    )
  ####
  non_worsening, strict = _comparison(source_vector, selected_vector)
  selected_state_audit = audit_reflected_domain_global_mixed_regime_solver_owned_coupled_state(
    selected_state
  )
  selected_attempt_for_profile = selected_attempt
  if selected_attempt_for_profile is None and line_search.attempts:
    selected_attempt_for_profile = line_search.attempts[-1]
  ####
  selected_state_profile_direction_consumed = False
  if state_profile_direction_requested and selected_attempt_for_profile is not None:
    moving_step = getattr(selected_attempt_for_profile, 'moving_global_step', None)
    state_step = getattr(moving_step, 'state_step', None)
    state_resolve = getattr(state_step, 'state_resolve', None)
    selected_state_profile_direction_consumed = bool(
      getattr(state_resolve, 'signed_state_profile_direction_consumed', False)
    )
  ####
  selected_mixed_field_reconciliation = None
  selected_mixed_field_reconciliation_audit = None
  if request.consume_mixed_field_reconciliation:
    if selected_state.final_equation is None:
      return _failure(
        status_type.MIXED_FIELD_RECONCILIATION_REQUIRED,
        'selected state retained no final upstream field equation for mixed-'
        'field reconciliation',
        request=request,
        source_state=source_state,
        line_search=line_search,
        attempted_states=tuple(attempted_states),
        selected_state=selected_state,
        selected_state_audit=selected_state_audit,
        source_mixed_field_reconciliation=source_mixed_field_reconciliation,
        source_mixed_field_reconciliation_audit=(
          source_mixed_field_reconciliation_audit
        ),
        mixed_field_reconciliation_consumed=mixed_field_reconciliation_consumed,
        mixed_field_reconciliation_audit_verified=(
          mixed_field_reconciliation_audit_verified
        ),
      )
    ####
    try:
      (
        selected_mixed_field_reconciliation,
        selected_mixed_field_reconciliation_audit,
      ) = _assemble_mixed_field_reconciliation(
        selected_state.final_equation,
        mixed_boundary_residual,  # type: ignore[arg-type]
        mixed_boundary_residual_audit,  # type: ignore[arg-type]
        request.mixed_field_reconciliation_options,
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _failure(
        status_type.MIXED_FIELD_RECONCILIATION_FAILURE,
        f'selected mixed-field reconciliation raised: {error}',
        request=request,
        source_state=source_state,
        line_search=line_search,
        attempted_states=tuple(attempted_states),
        selected_state=selected_state,
        selected_state_audit=selected_state_audit,
        source_mixed_field_reconciliation=source_mixed_field_reconciliation,
        source_mixed_field_reconciliation_audit=(
          source_mixed_field_reconciliation_audit
        ),
        mixed_field_reconciliation_consumed=mixed_field_reconciliation_consumed,
        mixed_field_reconciliation_audit_verified=(
          mixed_field_reconciliation_audit_verified
        ),
      )
    ####
    selected_consumed = bool(selected_mixed_field_reconciliation.field_consumed)
    selected_replayed = _mixed_field_reconciliation_replayed(
      selected_mixed_field_reconciliation,
      selected_mixed_field_reconciliation_audit,
    )
    mixed_field_reconciliation_consumed = bool(
      mixed_field_reconciliation_consumed and selected_consumed
    )
    mixed_field_reconciliation_audit_verified = bool(
      mixed_field_reconciliation_audit_verified and selected_replayed
    )
    if not selected_consumed:
      return _failure(
        status_type.MIXED_FIELD_RECONCILIATION_REQUIRED,
        'selected mixed-field reconciliation did not consume the retained '
        'field and mixed-boundary channels',
        request=request,
        source_state=source_state,
        line_search=line_search,
        attempted_states=tuple(attempted_states),
        selected_state=selected_state,
        selected_state_audit=selected_state_audit,
        source_mixed_field_reconciliation=source_mixed_field_reconciliation,
        source_mixed_field_reconciliation_audit=(
          source_mixed_field_reconciliation_audit
        ),
        selected_mixed_field_reconciliation=selected_mixed_field_reconciliation,
        selected_mixed_field_reconciliation_audit=(
          selected_mixed_field_reconciliation_audit
        ),
        mixed_field_reconciliation_consumed=False,
        mixed_field_reconciliation_audit_verified=False,
      )
    ####
    if not selected_replayed:
      return _failure(
        status_type.MIXED_FIELD_RECONCILIATION_AUDIT_REQUIRED,
        'selected mixed-field reconciliation was not independently replayed',
        request=request,
        source_state=source_state,
        line_search=line_search,
        attempted_states=tuple(attempted_states),
        selected_state=selected_state,
        selected_state_audit=selected_state_audit,
        source_mixed_field_reconciliation=source_mixed_field_reconciliation,
        source_mixed_field_reconciliation_audit=(
          source_mixed_field_reconciliation_audit
        ),
        selected_mixed_field_reconciliation=selected_mixed_field_reconciliation,
        selected_mixed_field_reconciliation_audit=(
          selected_mixed_field_reconciliation_audit
        ),
        mixed_field_reconciliation_consumed=True,
        mixed_field_reconciliation_audit_verified=False,
      )
    ####
    mixed_field_componentwise_non_worsening, mixed_field_strict_component_descent = (
      _comparison(
        source_mixed_field_reconciliation.combined_residual_vector,
        selected_mixed_field_reconciliation.combined_residual_vector,
      )
    )
  ####
  if signed_residual_direction is not None:
    candidate_signed_map = selected_state.final_signed_residual_channels_by_cell
    signed_residual_direction_admission = (
      run_reflected_domain_global_mixed_regime_signed_residual_direction_admission(
        signed_residual_direction,
        candidate_signed_map,
      )
    )
    signed_residual_direction_admission_audit = (
      audit_reflected_domain_global_mixed_regime_signed_residual_direction_admission(
        signed_residual_direction_admission
      )
    )
    if request.require_signed_residual_direction_admission and (
      not signed_residual_direction_admission.converged
      or not signed_residual_direction_admission_audit.converged
    ):
      return _failure(
        status_type.SIGNED_DIRECTION_ADMISSION_FAILURE,
        'fresh coupled-state candidate did not pass the independently '
        'replayed signed-direction physical admission gate',
        request=request,
        source_state=source_state,
        line_search=line_search,
        attempted_states=tuple(attempted_states),
        selected_state=selected_state,
        selected_state_audit=selected_state_audit,
        signed_residual_direction=signed_residual_direction,
        signed_residual_direction_audit=signed_residual_direction_audit,
        signed_residual_direction_admission=signed_residual_direction_admission,
        signed_residual_direction_admission_audit=(
          signed_residual_direction_admission_audit
        ),
        state_profile_jacobian=state_profile_jacobian,
        state_profile_jacobian_audit=state_profile_jacobian_audit,
        downstream_state_profile_response=downstream_state_profile_response,
        downstream_state_profile_response_audit=(
          downstream_state_profile_response_audit
        ),
        source_lineage_verified=source_lineage_verified,
        source_residual_vector=source_vector,
        selected_residual_vector=selected_vector,
        candidate_vectors_consistent=candidate_vectors_consistent,
        signed_state_profile_direction_consumed=(
          selected_state_profile_direction_consumed
        ),
      )
    ####
  ####
  state_update_consumed = bool(
    source_lineage_verified
    and line_search.source_closure is source_state.final_closure
    and line_search.source_downstream is source_state.final_downstream
  )
  independent = bool(
    line_search.independent_replays_verified
    and selected_state_audit.converged
    and (
      not request.consume_mixed_field_reconciliation
      or mixed_field_reconciliation_audit_verified
    )
    and (
      not request.consume_audited_mixed_field_direction
      or (
        mixed_field_direction_consumed
        and mixed_field_direction_audit_verified
        and mixed_field_direction is not None
        and mixed_field_direction_audit is not None
      )
    )
    and (
      not request.consume_audited_downstream_state_profile_response
      or (
        downstream_state_profile_response is not None
        and downstream_state_profile_response_audit is not None
        and downstream_state_profile_response_audit.converged
      )
    )
  )
  accepted = bool(
    selected_attempt is not None
    and line_search.componentwise_residual_admission_verified
    and non_worsening
    and strict
    and selected_state.converged
    and independent
    and (
      not mixed_boundary_consumed
      or mixed_boundary_audit_verified
    )
    and (
      not mixed_boundary_residual_consumed
      or mixed_boundary_residual_audit_verified
    )
    and (
      not state_profile_direction_requested
      or selected_state_profile_direction_consumed
    )
    and (
      not request.consume_mixed_field_reconciliation
      or (
        mixed_field_reconciliation_consumed
        and mixed_field_componentwise_non_worsening
        and mixed_field_strict_component_descent
        and selected_mixed_field_reconciliation is not None
        and selected_mixed_field_reconciliation.converged
        and selected_mixed_field_reconciliation_audit is not None
        and selected_mixed_field_reconciliation_audit.converged
      )
    )
    and (
      not request.consume_audited_mixed_field_direction
      or (
        mixed_field_direction_consumed
        and mixed_field_direction_audit_verified
        and mixed_field_direction is not None
        and mixed_field_direction.converged
        and mixed_field_direction_audit is not None
        and mixed_field_direction_audit.converged
      )
    )
  )
  if accepted:
    status = status_type.CONVERGED_RESEARCH_COUPLED_STATE_UPDATE
    message = (
      'the exact solver-owned coupled state was consumed by a fresh bounded '
      'moving/global state-equation re-solve; the complete 17-channel vector '
      'passed component-wise non-worsening with strict descent'
      + (
        ' and the fresh 21-channel mixed-field vector also passed '
        'component-wise non-worsening with strict descent'
        if request.consume_mixed_field_reconciliation
        else ''
      )
      + '; canonical global closure remains closed'
    )
  elif selected_state.state_available and independent:
    status = status_type.COMPLETED_RESEARCH_COUPLED_STATE_UPDATE_WITH_OPEN_RESIDUAL
    message = (
      'the exact solver-owned coupled state was consumed and rebuilt as a '
      'fresh research candidate, but complete component-wise residual '
      'admission remains open; no scalar-only promotion was accepted'
    )
  else:
    status = status_type.AUDIT_REQUIRED
    message = (
      'the state-aware line search produced a candidate, but its independent '
      'coupled-state replay remains open'
    )
  ####
  return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult(
    status=status,
    request=request,
    source_state=source_state,
    mixed_characteristic_boundary=mixed_boundary,
    mixed_characteristic_boundary_audit=mixed_boundary_audit,
    mixed_boundary_residual=mixed_boundary_residual,
    mixed_boundary_residual_audit=mixed_boundary_residual_audit,
    line_search=line_search,
    attempted_states=tuple(attempted_states),
    selected_state=selected_state,
    selected_state_audit=selected_state_audit,
    signed_residual_direction=signed_residual_direction,
    signed_residual_direction_audit=signed_residual_direction_audit,
    signed_residual_direction_admission=signed_residual_direction_admission,
    signed_residual_direction_admission_audit=(
      signed_residual_direction_admission_audit
    ),
    state_profile_jacobian=state_profile_jacobian,
    state_profile_jacobian_audit=state_profile_jacobian_audit,
    downstream_state_profile_response=downstream_state_profile_response,
    downstream_state_profile_response_audit=(
      downstream_state_profile_response_audit
    ),
    source_residual_vector=source_vector,
    selected_residual_vector=selected_vector,
    source_lineage_verified=source_lineage_verified,
    state_update_consumed=state_update_consumed,
    mixed_characteristic_boundary_consumed=mixed_boundary_consumed,
    mixed_characteristic_boundary_audit_verified=mixed_boundary_audit_verified,
    mixed_boundary_residual_consumed=mixed_boundary_residual_consumed,
    mixed_boundary_residual_audit_verified=(
      mixed_boundary_residual_audit_verified
    ),
    source_mixed_field_reconciliation=source_mixed_field_reconciliation,
    source_mixed_field_reconciliation_audit=(
      source_mixed_field_reconciliation_audit
    ),
    mixed_field_direction=mixed_field_direction,
    mixed_field_direction_audit=mixed_field_direction_audit,
    selected_mixed_field_reconciliation=selected_mixed_field_reconciliation,
    selected_mixed_field_reconciliation_audit=(
      selected_mixed_field_reconciliation_audit
    ),
    mixed_field_reconciliation_consumed=mixed_field_reconciliation_consumed,
    mixed_field_reconciliation_audit_verified=(
      mixed_field_reconciliation_audit_verified
    ),
    mixed_field_direction_consumed=mixed_field_direction_consumed,
    mixed_field_direction_audit_verified=mixed_field_direction_audit_verified,
    mixed_field_componentwise_non_worsening=(
      mixed_field_componentwise_non_worsening
    ),
    mixed_field_strict_component_descent=mixed_field_strict_component_descent,
    signed_state_profile_direction_consumed=(
      selected_state_profile_direction_consumed
    ),
    candidate_vectors_consistent=candidate_vectors_consistent,
    componentwise_non_worsening=non_worsening,
    strict_component_descent=strict,
    independent_replays_verified=independent,
    physical_centerline_boundary_equation_requested=(
      request.use_physical_centerline_boundary_equation
    ),
    message=message,
  )
####
