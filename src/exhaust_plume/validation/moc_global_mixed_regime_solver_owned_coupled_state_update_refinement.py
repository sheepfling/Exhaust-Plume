"""Disjoint-case and resolution coverage for the coupled-state update.

This refinement runner consumes the exact solver-owned 17-channel state packet
at every declared downstream resolution.  It deliberately separates coverage,
lineage, replay, and component-wise residual admission: a useful research
ladder may retain an independently audited candidate while its complete vector
still has an open channel.  No result from this module can claim canonical
free-boundary closure, global coupling, or production validity.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Any

from exhaust_plume.models.moc.global_coupled_downstream import (
  MocReflectedDomainGlobalCoupledDownstreamResult,
  solve_reflected_domain_global_coupled_downstream,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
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
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_RECONCILIATION_CHANNELS,
)
from exhaust_plume.validation.moc_global_mixed_regime_moving_upstream_state_equation_corrector import (
  MocReflectedDomainGlobalMixedRegimeMovingUpstreamStateEquationCorrectorResult,
  run_reflected_domain_global_mixed_regime_moving_upstream_state_equation_corrector,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state import (
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit,
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest,
  audit_reflected_domain_global_mixed_regime_solver_owned_coupled_state,
  build_reflected_domain_global_mixed_regime_solver_owned_coupled_state,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state_update import (
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest,
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult,
  run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_REFINEMENT_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementCase',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMixedFieldHandoff',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStep',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMeasurement',
  'measure_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update_refinement',
  'run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update_refinement',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_REFINEMENT_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-solver-owned-coupled-state-update-refinement-v1'
)
_RESIDUAL_CHANNEL_COUNT = 17
_MIXED_FIELD_CHANNEL_COUNT = len(
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_RECONCILIATION_CHANNELS
)


class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus(
  str,
  Enum,
):
  """Typed outcomes of the coupled-state refinement ladder."""

  CONVERGED_LOCAL_RESEARCH_COVERAGE = (
    'converged-local-research-solver-owned-coupled-state-update-coverage'
  )
  CONVERGED_CROSS_CASE_RESEARCH_COVERAGE = (
    'converged-cross-case-research-solver-owned-coupled-state-update-coverage'
  )
  COMPLETED_LOCAL_RESEARCH_COVERAGE_WITH_OPEN_RESIDUAL = (
    'completed-local-research-solver-owned-coupled-state-update-coverage-with-open-residual'
  )
  COMPLETED_CROSS_CASE_RESEARCH_COVERAGE_WITH_OPEN_RESIDUAL = (
    'completed-cross-case-research-solver-owned-coupled-state-update-coverage-with-open-residual'
  )
  INVALID_INPUT = 'invalid_input'
  CASE_FAILURE = 'solver-owned-coupled-state-update-refinement-case-failure'
  LINEAGE_FAILURE = 'solver-owned-coupled-state-update-refinement-lineage-failure'
  RESOLUTION_ORDER_FAILURE = (
    'solver-owned-coupled-state-update-refinement-resolution-order-failure'
  )
  STATE_UPDATE_FAILURE = (
    'solver-owned-coupled-state-update-refinement-state-update-failure'
  )
  VECTOR_FAILURE = 'solver-owned-coupled-state-update-refinement-vector-failure'
  MIXED_FIELD_RECONCILIATION_FAILURE = (
    'solver-owned-coupled-state-update-refinement-mixed-field-reconciliation-failure'
  )
  MIXED_FIELD_VECTOR_FAILURE = (
    'solver-owned-coupled-state-update-refinement-mixed-field-vector-failure'
  )
  MIXED_FIELD_DIRECTION_FAILURE = (
    'solver-owned-coupled-state-update-refinement-mixed-field-direction-failure'
  )
  MIXED_FIELD_RESOLUTION_CONSISTENCY_FAILURE = (
    'solver-owned-coupled-state-update-refinement-mixed-field-resolution-consistency-failure'
  )
  FIDELITY_FAILURE = (
    'solver-owned-coupled-state-update-refinement-fidelity-failure'
  )
####


def _options(value: Mapping[str, Any] | None, name: str) -> dict[str, Any]:
  if value is None:
    return {}
  ####
  if not isinstance(value, Mapping):
    raise TypeError(f'{name} must be a mapping when supplied')
  ####
  return dict(value)
####


def _resolution(value: object, name: str) -> tuple[int, int]:
  try:
    resolved = tuple(value)  # type: ignore[arg-type]
  except TypeError as error:
    raise ValueError(f'{name} must contain an axial/transverse pair') from error
  ####
  if (
    len(resolved) != 2
    or any(isinstance(item, bool) or not isinstance(item, int) for item in resolved)
    or resolved[0] < 8
    or resolved[1] < 4
  ):
    raise ValueError(
      f'{name} must contain integer counts with axial >= 8 and transverse >= 4'
    )
  ####
  return int(resolved[0]), int(resolved[1])
####


def _increasing(resolutions: tuple[tuple[int, int], ...]) -> bool:
  return bool(
    len(resolutions) >= 2
    and all(
      right[0] > left[0] and right[1] > left[1]
      for left, right in zip(resolutions, resolutions[1:])
    )
  )
####


def _fractions(value: Sequence[float]) -> tuple[float, ...]:
  try:
    fractions = tuple(float(item) for item in value)
  except (TypeError, ValueError) as error:
    raise ValueError('correction_fractions must contain numeric values') from error
  ####
  if not fractions or any(
    not isfinite(item) or item <= 0.0 or item > 1.0 for item in fractions
  ):
    raise ValueError('correction_fractions must contain values in (0, 1]')
  ####
  if len(set(fractions)) != len(fractions):
    raise ValueError('correction_fractions must not contain duplicates')
  ####
  return fractions
####


def _downstream_options(
  case: 'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementCase',
  resolution: tuple[int, int],
  *,
  max_pseudo_iterations: int,
  max_shape_iterations: int,
) -> dict[str, Any]:
  options = _options(case.downstream_options, 'downstream_options')
  reserved = (
    'closure',
    'reference_total_temperature_K',
    'ambient_pressure_Pa',
    'physical_field_continuation_profile',
    'physical_field_shock_front_condition',
    'transonic_shock_interface_field_placement',
    'boundary_pressure_profile',
    'boundary_geometry_profile',
  )
  collisions = tuple(key for key in reserved if key in options)
  if collisions:
    raise ValueError(
      'downstream_options cannot carry composed or stale handoffs: '
      + ', '.join(collisions)
    )
  ####
  for name, value in (
    ('axial_station_count', resolution[0]),
    ('axial_cell_count', resolution[0]),
    ('transverse_cell_count', resolution[1]),
  ):
    if name in options and options[name] != value:
      raise ValueError(f'downstream_options.{name} must match declared resolution')
    ####
    options[name] = value
  ####
  options.setdefault('max_pseudo_iterations', max_pseudo_iterations)
  options.setdefault('max_shape_iterations', max_shape_iterations)
  return options
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMixedFieldHandoff:
  """Exact mixed-boundary objects for one declared mesh resolution."""

  mixed_characteristic_boundary: (
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult
  )
  mixed_characteristic_boundary_audit: (
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit
  )
  mixed_boundary_residual: (
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult
  )
  mixed_boundary_residual_audit: (
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit
  )

  def __post_init__(self) -> None:
    boundary = self.mixed_characteristic_boundary
    boundary_audit = self.mixed_characteristic_boundary_audit
    residual = self.mixed_boundary_residual
    residual_audit = self.mixed_boundary_residual_audit
    if not isinstance(
      boundary,
      MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
    ) or not isinstance(
      boundary_audit,
      MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit,
    ):
      raise TypeError('mixed-field handoff must retain typed boundary objects')
    ####
    if not isinstance(
      residual,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
    ) or not isinstance(
      residual_audit,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit,
    ):
      raise TypeError('mixed-field handoff must retain typed residual objects')
    ####
    if residual.request is not None and (
      residual.request.target_boundary is not boundary
      or residual.request.target_boundary_audit is not boundary_audit
    ):
      raise ValueError(
        'mixed-field handoff residual must retain the exact boundary identities'
      )
    ####
  ####

  @property
  def replayable(self) -> bool:
    return bool(
      self.mixed_characteristic_boundary.converged
      and self.mixed_characteristic_boundary_audit.converged
      and self.mixed_characteristic_boundary_audit.candidate
      is self.mixed_characteristic_boundary
      and self.mixed_boundary_residual.converged
      and self.mixed_boundary_residual_audit.converged
      and self.mixed_boundary_residual_audit.candidate
      is self.mixed_boundary_residual
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'mixed_characteristic_boundary_status': (
        self.mixed_characteristic_boundary.status.value
      ),
      'mixed_characteristic_boundary_audit_status': (
        self.mixed_characteristic_boundary_audit.status.value
      ),
      'mixed_boundary_residual_status': self.mixed_boundary_residual.status.value,
      'mixed_boundary_residual_audit_status': (
        self.mixed_boundary_residual_audit.status.value
      ),
      'replayable': self.replayable,
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementCase:
  """One source closure with an increasing state-update resolution ladder."""

  case_id: str
  closure: MocReflectedDomainGlobalPhysicalClosureResult
  resolutions: tuple[tuple[int, int], ...]
  reference_total_temperature_K: float
  ambient_pressure_Pa: float
  correction_fractions: tuple[float, ...] = (0.005, 0.0025, 0.00125)
  equation_options: Mapping[str, Any] | None = None
  moving_interface_options: Mapping[str, Any] | None = None
  state_resolve_options: Mapping[str, Any] | None = None
  state_boundary_condition_options: Mapping[str, Any] | None = None
  downstream_options: Mapping[str, Any] | None = None
  geometry_response_options: Mapping[str, Any] | None = None
  max_equation_pseudo_iterations: int = 80
  require_incoming_characteristic_data: bool = True
  require_signed_moving_channels: bool = True
  use_physical_centerline_boundary_equation: bool = False
  consume_mixed_field_reconciliation: bool = False
  mixed_field_reconciliation_options: Mapping[str, Any] | None = None
  consume_audited_mixed_field_direction: bool = False
  mixed_field_direction_options: Mapping[str, Any] | None = None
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
  mixed_field_handoffs_by_resolution: Mapping[
    tuple[int, int],
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMixedFieldHandoff,
  ] | None = None
  consume_audited_state_profile_jacobian: bool = False
  state_profile_jacobian_options: Mapping[str, Any] | None = None
  require_signed_residual_direction_admission: bool = False

  def __post_init__(self) -> None:
    case_id = str(self.case_id)
    if not case_id:
      raise ValueError('case_id must be non-empty')
    ####
    if not isinstance(self.closure, MocReflectedDomainGlobalPhysicalClosureResult):
      raise TypeError('closure must be a typed global physical closure')
    ####
    resolutions = tuple(_resolution(item, 'resolution') for item in self.resolutions)
    if not _increasing(resolutions):
      raise ValueError(
        'resolutions must contain at least two strictly increasing pairs'
      )
    ####
    temperature = float(self.reference_total_temperature_K)
    ambient = float(self.ambient_pressure_Pa)
    if not isfinite(temperature) or temperature <= 0.0:
      raise ValueError('reference_total_temperature_K must be finite and positive')
    ####
    if not isfinite(ambient) or ambient <= 0.0:
      raise ValueError('ambient_pressure_Pa must be finite and positive')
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
        'mixed_characteristic_boundary must be a typed mixed-boundary result'
      )
    ####
    if boundary_audit is not None and not isinstance(
      boundary_audit,
      MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit,
    ):
      raise TypeError(
        'mixed_characteristic_boundary_audit must be a typed mixed-boundary audit'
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
      raise TypeError('mixed_boundary_residual must be a typed residual result')
    ####
    if residual_audit is not None and not isinstance(
      residual_audit,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit,
    ):
      raise TypeError('mixed_boundary_residual_audit must be a typed residual audit')
    ####
    if residual is not None and boundary is None:
      raise ValueError(
        'mixed_boundary_residual requires the exact mixed-characteristic boundary'
      )
    ####
    if residual is not None and residual.request is not None and (
      residual.request.target_boundary is not boundary
      or residual.request.target_boundary_audit is not boundary_audit
    ):
      raise ValueError(
        'mixed_boundary_residual must retain the exact boundary identities'
      )
    ####
    handoffs_value = self.mixed_field_handoffs_by_resolution
    if handoffs_value is None:
      handoffs: dict[
        tuple[int, int],
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMixedFieldHandoff,
      ] = {}
    else:
      if not isinstance(handoffs_value, Mapping):
        raise TypeError('mixed_field_handoffs_by_resolution must be a mapping')
      ####
      handoffs = {}
      for key, value in handoffs_value.items():
        resolved_key = _resolution(key, 'mixed_field_handoffs_by_resolution key')
        if not isinstance(
          value,
          MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMixedFieldHandoff,
        ):
          raise TypeError(
            'mixed_field_handoffs_by_resolution values must be typed handoffs'
          )
        ####
        handoffs[resolved_key] = value
      ####
    ####
    if handoffs and any(
      value is not None
      for value in (boundary, boundary_audit, residual, residual_audit)
    ):
      raise ValueError(
        'use either mixed_field_handoffs_by_resolution or the static mixed '
        'boundary/residual objects, not both'
      )
    ####
    if handoffs and not self.consume_mixed_field_reconciliation:
      raise ValueError(
        'mixed_field_handoffs_by_resolution requires '
        'consume_mixed_field_reconciliation=True'
      )
    ####
    if self.consume_mixed_field_reconciliation and residual is None and not handoffs:
      raise ValueError(
        'consume_mixed_field_reconciliation requires an exact mixed-boundary '
        'residual and audit'
      )
    ####
    if self.consume_mixed_field_reconciliation and residual is None and (
      set(handoffs) != set(resolutions)
    ):
      raise ValueError(
        'mixed_field_handoffs_by_resolution must cover every declared resolution'
      )
    ####
    fractions = _fractions(self.correction_fractions)
    if (
      isinstance(self.max_equation_pseudo_iterations, bool)
      or not isinstance(self.max_equation_pseudo_iterations, int)
      or self.max_equation_pseudo_iterations < 1
    ):
      raise ValueError('max_equation_pseudo_iterations must be a positive integer')
    ####
    for name, value in (
      ('equation_options', self.equation_options),
      ('moving_interface_options', self.moving_interface_options),
      ('state_resolve_options', self.state_resolve_options),
      ('state_boundary_condition_options', self.state_boundary_condition_options),
      ('downstream_options', self.downstream_options),
      ('geometry_response_options', self.geometry_response_options),
      ('mixed_field_reconciliation_options', self.mixed_field_reconciliation_options),
      ('mixed_field_direction_options', self.mixed_field_direction_options),
      ('state_profile_jacobian_options', self.state_profile_jacobian_options),
    ):
      if value is not None and not isinstance(value, Mapping):
        raise TypeError(f'{name} must be a mapping when supplied')
      ####
    ####
    for name in (
      'require_incoming_characteristic_data',
      'require_signed_moving_channels',
      'use_physical_centerline_boundary_equation',
      'consume_mixed_field_reconciliation',
      'consume_audited_mixed_field_direction',
      'consume_audited_state_profile_jacobian',
      'require_signed_residual_direction_admission',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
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
    ):
      raise ValueError(
        'audited mixed-field direction cannot be combined with the '
        'state-profile Jacobian direction'
      )
    ####
    object.__setattr__(self, 'case_id', case_id)
    object.__setattr__(self, 'resolutions', resolutions)
    object.__setattr__(self, 'reference_total_temperature_K', temperature)
    object.__setattr__(self, 'ambient_pressure_Pa', ambient)
    object.__setattr__(self, 'correction_fractions', fractions)
    object.__setattr__(self, 'mixed_field_handoffs_by_resolution', handoffs)
    for name in (
      'equation_options',
      'moving_interface_options',
      'state_resolve_options',
      'state_boundary_condition_options',
      'downstream_options',
      'geometry_response_options',
      'mixed_field_reconciliation_options',
      'mixed_field_direction_options',
      'state_profile_jacobian_options',
    ):
      value = getattr(self, name)
      if value is not None:
        object.__setattr__(self, name, dict(value))
      ####
    ####
  ####

  @property
  def source_closure_fingerprint(self) -> str:
    return moc_reflected_domain_global_physical_closure_fingerprint(self.closure)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'case_id': self.case_id,
      'resolutions': self.resolutions,
      'reference_total_temperature_K': self.reference_total_temperature_K,
      'ambient_pressure_Pa': self.ambient_pressure_Pa,
      'correction_fractions': self.correction_fractions,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'resolution_ladder_verified': _increasing(self.resolutions),
      'require_incoming_characteristic_data': self.require_incoming_characteristic_data,
      'require_signed_moving_channels': self.require_signed_moving_channels,
      'use_physical_centerline_boundary_equation': (
        self.use_physical_centerline_boundary_equation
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
      'mixed_field_handoffs_by_resolution': {
        resolution: handoff.as_report()
        for resolution, handoff in self.mixed_field_handoffs_by_resolution.items()
      },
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
      'require_signed_residual_direction_admission': (
        self.require_signed_residual_direction_admission
      ),
      'consume_audited_state_profile_jacobian': (
        self.consume_audited_state_profile_jacobian
      ),
      'state_profile_jacobian_options': dict(
        self.state_profile_jacobian_options or {}
      ),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStep:
  """One fresh state packet and one bounded state-aware update."""

  case_id: str
  resolution: tuple[int, int]
  closure: MocReflectedDomainGlobalPhysicalClosureResult
  initial_downstream: MocReflectedDomainGlobalCoupledDownstreamResult
  source_corrector: (
    MocReflectedDomainGlobalMixedRegimeMovingUpstreamStateEquationCorrectorResult
  )
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState
  state_update: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult
  selected_state_audit: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit | None = None
  consume_mixed_field_reconciliation: bool = False
  consume_audited_mixed_field_direction: bool = False
  consume_audited_state_profile_jacobian: bool = False
  require_signed_residual_direction_admission: bool = False

  def __post_init__(self) -> None:
    case_id = str(self.case_id)
    if not case_id:
      raise ValueError('case_id must be non-empty')
    ####
    resolution = _resolution(self.resolution, 'resolution')
    if not isinstance(self.closure, MocReflectedDomainGlobalPhysicalClosureResult):
      raise TypeError('closure must be a typed global physical closure')
    ####
    if not isinstance(self.initial_downstream, MocReflectedDomainGlobalCoupledDownstreamResult):
      raise TypeError('initial_downstream must be a typed coupled-downstream result')
    ####
    if not isinstance(
      self.source_corrector,
      MocReflectedDomainGlobalMixedRegimeMovingUpstreamStateEquationCorrectorResult,
    ):
      raise TypeError('source_corrector must be a typed moving upstream corrector')
    ####
    if not isinstance(
      self.source_state,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ):
      raise TypeError('source_state must be a typed coupled-state packet')
    ####
    if not isinstance(
      self.state_update,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult,
    ):
      raise TypeError('state_update must be a typed coupled-state update')
    ####
    if self.selected_state_audit is not None and not isinstance(
      self.selected_state_audit,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit,
    ):
      raise TypeError('selected_state_audit must be a typed state audit')
    ####
    if not isinstance(self.consume_audited_state_profile_jacobian, bool):
      raise TypeError('consume_audited_state_profile_jacobian must be a bool')
    ####
    if not isinstance(self.consume_mixed_field_reconciliation, bool):
      raise TypeError('consume_mixed_field_reconciliation must be a bool')
    ####
    if not isinstance(self.consume_audited_mixed_field_direction, bool):
      raise TypeError('consume_audited_mixed_field_direction must be a bool')
    ####
    if not isinstance(self.require_signed_residual_direction_admission, bool):
      raise TypeError('require_signed_residual_direction_admission must be a bool')
    ####
    object.__setattr__(self, 'case_id', case_id)
    object.__setattr__(self, 'resolution', resolution)
  ####

  @property
  def source_closure_fingerprint(self) -> str:
    return moc_reflected_domain_global_physical_closure_fingerprint(self.closure)
  ####

  @property
  def source_binding_verified(self) -> bool:
    return bool(
      self.source_corrector.source_closure is self.closure
      and self.source_corrector.source_downstream is self.initial_downstream
      and self.initial_downstream.closure is self.closure
      and self.initial_downstream.closure_lineage_verified
      and self.source_corrector.source_closure_fingerprint
      == self.source_closure_fingerprint
    )
  ####

  @property
  def resolution_verified(self) -> bool:
    initial_request = self.initial_downstream.coupled_request
    selected = self.state_update.selected_state
    final_downstream = None if selected is None else selected.final_downstream
    final_request = None if final_downstream is None else final_downstream.coupled_request
    return bool(
      initial_request is not None
      and initial_request.axial_cell_count == self.resolution[0]
      and initial_request.transverse_cell_count == self.resolution[1]
      and (
        final_request is None
        or (
          final_request.axial_cell_count == self.resolution[0]
          and final_request.transverse_cell_count == self.resolution[1]
        )
      )
    )
  ####

  @property
  def state_packet_verified(self) -> bool:
    return bool(
      self.source_state.state_available
      and self.source_state.final_closure is self.source_corrector.final_closure
      and self.source_state.final_downstream is self.source_corrector.final_downstream
      and self.state_update.source_state is self.source_state
      and self.state_update.source_lineage_verified
      and self.state_update.state_update_consumed
      and self.state_update.candidate_vectors_consistent
      and self.state_update.selected_state is not None
      and self.state_update.selected_state.state_available
      and self.state_update.independent_replays_verified
      and self.selected_state_audit is not None
      and self.selected_state_audit.converged
    )
  ####

  @property
  def signed_direction_admission_replayed(self) -> bool:
    """Whether the retained physical admission is bound to this update."""

    admission = self.state_update.signed_residual_direction_admission
    audit = self.state_update.signed_residual_direction_admission_audit
    direction = self.state_update.signed_residual_direction
    return bool(
      direction is not None
      and admission is not None
      and admission.direction is direction
      and audit is not None
      and audit.candidate is admission
    )
  ####

  @property
  def signed_direction_admission_verified(self) -> bool:
    """Whether the case's optional strict signed-direction gate passed."""

    if not self.require_signed_residual_direction_admission:
      return self.signed_direction_admission_replayed
    ####
    admission = self.state_update.signed_residual_direction_admission
    audit = self.state_update.signed_residual_direction_admission_audit
    return bool(
      self.signed_direction_admission_replayed
      and admission is not None
      and admission.converged
      and audit is not None
      and audit.converged
    )
  ####

  @property
  def state_profile_jacobian_replayed(self) -> bool:
    """Whether an opted-in Jacobian response is bound to this exact update."""

    if not self.consume_audited_state_profile_jacobian:
      return True
    ####
    request = self.state_update.request
    response = self.state_update.state_profile_jacobian
    audit = self.state_update.state_profile_jacobian_audit
    return bool(
      request is not None
      and request.consume_audited_state_profile_jacobian
      and response is not None
      and response.request is not None
      and response.request.source_state is self.source_state
      and response.converged
      and audit is not None
      and audit.candidate is response
      and audit.converged
    )
  ####

  @property
  def mixed_field_reconciliation_replayed(self) -> bool:
    """Whether both retained mixed-field packets were independently replayed."""

    if not self.consume_mixed_field_reconciliation:
      return True
    ####
    request = self.state_update.request
    source = self.state_update.source_mixed_field_reconciliation
    source_audit = self.state_update.source_mixed_field_reconciliation_audit
    selected = self.state_update.selected_mixed_field_reconciliation
    selected_audit = self.state_update.selected_mixed_field_reconciliation_audit
    return bool(
      request is not None
      and request.consume_mixed_field_reconciliation
      and source is not None
      and source_audit is not None
      and source_audit.candidate is source
      and source_audit.converged
      and selected is not None
      and selected_audit is not None
      and selected_audit.candidate is selected
      and selected_audit.converged
      and self.state_update.mixed_field_reconciliation_consumed
      and self.state_update.mixed_field_reconciliation_audit_verified
    )
  ####

  @property
  def mixed_field_vectors_verified(self) -> bool:
    """Whether source/selected mixed-field vectors are finite 21-channel data."""

    if not self.consume_mixed_field_reconciliation:
      return True
    ####
    vectors = (
      None
      if self.state_update.source_mixed_field_reconciliation is None
      else self.state_update.source_mixed_field_reconciliation.combined_residual_vector,
      None
      if self.state_update.selected_mixed_field_reconciliation is None
      else self.state_update.selected_mixed_field_reconciliation.combined_residual_vector,
    )
    return bool(
      all(vector is not None and len(vector) == _MIXED_FIELD_CHANNEL_COUNT for vector in vectors)
      and all(
        isfinite(value) and value >= 0.0
        for vector in vectors
        if vector is not None
        for value in vector
      )
    )
  ####

  @property
  def mixed_field_direction_replayed(self) -> bool:
    """Whether the optional mixed-field target response was replayed."""

    if not self.consume_audited_mixed_field_direction:
      return True
    ####
    request = self.state_update.request
    direction = self.state_update.mixed_field_direction
    audit = self.state_update.mixed_field_direction_audit
    return bool(
      request is not None
      and request.consume_audited_mixed_field_direction
      and direction is not None
      and direction.converged
      and audit is not None
      and audit.candidate is direction
      and audit.converged
      and self.state_update.mixed_field_direction_consumed
      and self.state_update.mixed_field_direction_audit_verified
    )
  ####

  @property
  def mixed_field_open_channel_names(self) -> tuple[str, ...]:
    """Return selected-channel names that exceed their declared tolerance."""

    selected = self.state_update.selected_mixed_field_reconciliation
    if selected is None or selected.request is None:
      return ()
    ####
    vector = selected.combined_residual_vector
    if len(vector) != _MIXED_FIELD_CHANNEL_COUNT:
      return ()
    ####
    field_request = selected.request.field.request
    if field_request is None:
      return ()
    ####
    tolerances = (
      *(selected.request.primitive_tolerance for _ in range(4)),
      selected.request.entropy_tolerance,
      *(field_request.euler_residual_tolerance for _ in range(5)),
      *(
        selected.request.boundary_residual_tolerance
        for _ in range(
          _MIXED_FIELD_CHANNEL_COUNT - 10
        )
      ),
    )
    return tuple(
      name
      for name, value, tolerance in zip(
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_RECONCILIATION_CHANNELS,
        vector,
        tolerances,
        strict=True,
      )
      if value > tolerance
    )
  ####

  @property
  def residual_vectors_verified(self) -> bool:
    vectors = (
      self.state_update.source_residual_vector,
      self.state_update.selected_residual_vector,
    )
    return bool(
      all(len(vector) == _RESIDUAL_CHANNEL_COUNT for vector in vectors)
      and all(
        isfinite(value) and value >= 0.0
        for vector in vectors
        for value in vector
      )
      and tuple(self.state_update.line_search.baseline_residual_vector)
      == self.state_update.source_residual_vector
      if self.state_update.line_search is not None
      else False
    )
  ####

  @property
  def fidelity_isolation_verified(self) -> bool:
    selected = self.state_update.selected_state
    return bool(
      self.source_state.chain_promotion_blocked
      and not self.source_state.production_claim_allowed
      and not self.source_state.canonical_free_boundary_verified
      and not self.source_state.global_coupling_verified
      and self.state_update.chain_promotion_blocked
      and not self.state_update.production_claim_allowed
      and not self.state_update.canonical_free_boundary_verified
      and not self.state_update.global_coupling_verified
      and selected is not None
      and selected.chain_promotion_blocked
      and not selected.production_claim_allowed
      and not selected.canonical_free_boundary_verified
      and not selected.global_coupling_verified
    )
  ####

  @property
  def locally_verified(self) -> bool:
    return bool(
      self.source_binding_verified
      and self.resolution_verified
      and self.state_packet_verified
      and self.residual_vectors_verified
      and self.fidelity_isolation_verified
      and self.state_profile_jacobian_replayed
      and self.signed_direction_admission_verified
      and self.mixed_field_reconciliation_replayed
      and self.mixed_field_vectors_verified
      and self.mixed_field_direction_replayed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'case_id': self.case_id,
      'resolution': self.resolution,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'source_binding_verified': self.source_binding_verified,
      'resolution_verified': self.resolution_verified,
      'state_packet_verified': self.state_packet_verified,
      'residual_vectors_verified': self.residual_vectors_verified,
      'componentwise_non_worsening': self.state_update.componentwise_non_worsening,
      'strict_component_descent': self.state_update.strict_component_descent,
      'mixed_field_reconciliation_replayed': (
        self.mixed_field_reconciliation_replayed
      ),
      'mixed_field_vectors_verified': self.mixed_field_vectors_verified,
      'mixed_field_direction_replayed': self.mixed_field_direction_replayed,
      'mixed_field_componentwise_non_worsening': (
        self.state_update.mixed_field_componentwise_non_worsening
      ),
      'mixed_field_strict_component_descent': (
        self.state_update.mixed_field_strict_component_descent
      ),
      'mixed_field_open_channel_names': self.mixed_field_open_channel_names,
      'consume_mixed_field_reconciliation': (
        self.consume_mixed_field_reconciliation
      ),
      'consume_audited_mixed_field_direction': (
        self.consume_audited_mixed_field_direction
      ),
      'require_signed_residual_direction_admission': (
        self.require_signed_residual_direction_admission
      ),
      'consume_audited_state_profile_jacobian': (
        self.consume_audited_state_profile_jacobian
      ),
      'state_profile_jacobian_replayed': self.state_profile_jacobian_replayed,
      'signed_direction_admission_replayed': (
        self.signed_direction_admission_replayed
      ),
      'signed_direction_admission_verified': (
        self.signed_direction_admission_verified
      ),
      'fidelity_isolation_verified': self.fidelity_isolation_verified,
      'locally_verified': self.locally_verified,
      'initial_downstream': self.initial_downstream.as_report(),
      'source_corrector': self.source_corrector.as_report(),
      'source_state': self.source_state.as_report(),
      'state_update': self.state_update.as_report(),
      'selected_state_audit': (
        None if self.selected_state_audit is None else self.selected_state_audit.as_report()
      ),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMeasurement:
  """Coverage evidence below the canonical and production ceilings."""

  status: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
  steps: tuple[
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStep,
    ...,
  ] = ()
  case_ids: tuple[str, ...] = ()
  resolutions: tuple[tuple[int, int], ...] = ()
  source_closure_fingerprints: tuple[str, ...] = ()
  source_residual_vectors: tuple[tuple[float, ...], ...] = ()
  selected_residual_vectors: tuple[tuple[float, ...], ...] = ()
  mixed_field_source_residual_vectors: tuple[tuple[float, ...], ...] = ()
  mixed_field_selected_residual_vectors: tuple[tuple[float, ...], ...] = ()
  mixed_field_reconciliation_replayed: tuple[bool, ...] = ()
  mixed_field_vectors_verified: tuple[bool, ...] = ()
  mixed_field_direction_replayed: tuple[bool, ...] = ()
  mixed_field_open_channel_names: tuple[tuple[str, ...], ...] = ()
  componentwise_non_worsening: tuple[bool, ...] = ()
  strict_component_descent: tuple[bool, ...] = ()
  state_profile_jacobian_replayed: tuple[bool, ...] = ()
  signed_direction_admission_verified: tuple[bool, ...] = ()
  case_ids_verified: bool = False
  source_closure_bindings_verified: bool = False
  distinct_source_closures_verified: bool = False
  resolution_ladders_verified: bool = False
  local_state_updates_verified: bool = False
  residual_vectors_verified: bool = False
  componentwise_admission_verified: bool = False
  fidelity_isolation_verified: bool = False
  mixed_field_reconciliation_verified: bool = False
  mixed_field_vectors_verified_all: bool = False
  mixed_field_direction_verified: bool = False
  mixed_field_resolution_consistent: bool = False
  mixed_field_componentwise_admission_verified: bool = False
  cross_case_coverage_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  external_validation_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  operator_id: str = (
    MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_REFINEMENT_OPERATOR_ID
  )
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus,
    ):
      raise TypeError('status must be a typed coupled-state refinement status')
    ####
    steps = tuple(self.steps)
    if any(
      not isinstance(
        step,
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStep,
      )
      for step in steps
    ):
      raise TypeError('steps must contain typed coupled-state refinement steps')
    ####
    # The explicit assignments below normalize the nested vector generators.
    value = ()
    fields = {
      'case_ids': tuple(str(value) for value in self.case_ids),
      'resolutions': tuple(_resolution(value, 'resolution') for value in self.resolutions),
      'source_closure_fingerprints': tuple(
        str(value) for value in self.source_closure_fingerprints
      ),
      'source_residual_vectors': tuple(
        tuple(float(item) for item in vector)
        for vector in self.source_residual_vectors
      ),
      'selected_residual_vectors': tuple(
        tuple(float(item) for item in value) for item in self.selected_residual_vectors
      ),
      'mixed_field_source_residual_vectors': tuple(
        tuple(float(item) for item in value)
        for value in self.mixed_field_source_residual_vectors
      ),
      'mixed_field_selected_residual_vectors': tuple(
        tuple(float(item) for item in value)
        for value in self.mixed_field_selected_residual_vectors
      ),
      'mixed_field_reconciliation_replayed': tuple(
        bool(value) for value in self.mixed_field_reconciliation_replayed
      ),
      'mixed_field_vectors_verified': tuple(
        bool(value) for value in self.mixed_field_vectors_verified
      ),
      'mixed_field_direction_replayed': tuple(
        bool(value) for value in self.mixed_field_direction_replayed
      ),
      'mixed_field_open_channel_names': tuple(
        tuple(str(name) for name in value)
        for value in self.mixed_field_open_channel_names
      ),
      'componentwise_non_worsening': tuple(bool(value) for value in self.componentwise_non_worsening),
      'strict_component_descent': tuple(bool(value) for value in self.strict_component_descent),
      'state_profile_jacobian_replayed': tuple(
        bool(value) for value in self.state_profile_jacobian_replayed
      ),
      'signed_direction_admission_verified': tuple(
        bool(value) for value in self.signed_direction_admission_verified
      ),
    }
    fields['source_residual_vectors'] = tuple(
      tuple(float(item) for item in vector)
      for vector in self.source_residual_vectors
    )
    fields['selected_residual_vectors'] = tuple(
      tuple(float(item) for item in vector)
      for vector in self.selected_residual_vectors
    )
    if any(len(value) != len(steps) for value in fields.values()):
      raise ValueError('refinement summaries must match the step count')
    ####
    if any(
      len(vector) not in (0, _RESIDUAL_CHANNEL_COUNT)
      or any(not isfinite(value) or value < 0.0 for value in vector)
      for vectors in (fields['source_residual_vectors'], fields['selected_residual_vectors'])
      for vector in vectors
    ):
      raise ValueError(
        'residual vectors must be empty or contain seventeen finite nonnegative channels'
      )
    ####
    if any(
      len(vector) not in (0, _MIXED_FIELD_CHANNEL_COUNT)
      or any(not isfinite(value) or value < 0.0 for value in vector)
      for vectors in (
        fields['mixed_field_source_residual_vectors'],
        fields['mixed_field_selected_residual_vectors'],
      )
      for vector in vectors
    ):
      raise ValueError(
        'mixed-field vectors must be empty or contain twenty-one finite '
        'nonnegative channels'
      )
    ####
    for name in (
      'case_ids_verified',
      'source_closure_bindings_verified',
      'distinct_source_closures_verified',
      'resolution_ladders_verified',
      'local_state_updates_verified',
      'residual_vectors_verified',
      'componentwise_admission_verified',
      'fidelity_isolation_verified',
      'mixed_field_reconciliation_verified',
      'mixed_field_vectors_verified_all',
      'mixed_field_direction_verified',
      'mixed_field_resolution_consistent',
      'mixed_field_componentwise_admission_verified',
      'cross_case_coverage_verified',
      'canonical_free_boundary_verified',
      'global_coupling_verified',
      'external_validation_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.canonical_free_boundary_verified or self.global_coupling_verified:
      raise ValueError('coupled-state refinement cannot claim canonical closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('coupled-state refinement must remain promotion-blocked')
    ####
    object.__setattr__(self, 'steps', steps)
    for name, value in fields.items():
      object.__setattr__(self, name, value)
    ####
    object.__setattr__(self, 'operator_id', str(self.operator_id))
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def research_coverage_verified(self) -> bool:
    return bool(
      self.status
      in (
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
        .CONVERGED_LOCAL_RESEARCH_COVERAGE,
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
        .CONVERGED_CROSS_CASE_RESEARCH_COVERAGE,
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
        .COMPLETED_LOCAL_RESEARCH_COVERAGE_WITH_OPEN_RESIDUAL,
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
        .COMPLETED_CROSS_CASE_RESEARCH_COVERAGE_WITH_OPEN_RESIDUAL,
      )
      and self.local_state_updates_verified
      and self.residual_vectors_verified
      and self.resolution_ladders_verified
      and self.fidelity_isolation_verified
      and all(self.state_profile_jacobian_replayed)
      and all(self.signed_direction_admission_verified)
      and self.mixed_field_reconciliation_verified
      and self.mixed_field_vectors_verified_all
      and self.mixed_field_direction_verified
    )
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.research_coverage_verified
      and self.status
      in (
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
        .CONVERGED_LOCAL_RESEARCH_COVERAGE,
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
        .CONVERGED_CROSS_CASE_RESEARCH_COVERAGE,
      )
      and self.componentwise_admission_verified
      and self.mixed_field_componentwise_admission_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': self.operator_id,
      'status': self.status.value,
      'converged': self.converged,
      'research_coverage_verified': self.research_coverage_verified,
      'case_ids': self.case_ids,
      'resolutions': self.resolutions,
      'source_closure_fingerprints': self.source_closure_fingerprints,
      'source_residual_vectors': self.source_residual_vectors,
      'selected_residual_vectors': self.selected_residual_vectors,
      'mixed_field_source_residual_vectors': self.mixed_field_source_residual_vectors,
      'mixed_field_selected_residual_vectors': self.mixed_field_selected_residual_vectors,
      'mixed_field_reconciliation_replayed': (
        self.mixed_field_reconciliation_replayed
      ),
      'mixed_field_vectors_verified': self.mixed_field_vectors_verified,
      'mixed_field_direction_replayed': self.mixed_field_direction_replayed,
      'mixed_field_open_channel_names': self.mixed_field_open_channel_names,
      'componentwise_non_worsening': self.componentwise_non_worsening,
      'strict_component_descent': self.strict_component_descent,
      'state_profile_jacobian_replayed': self.state_profile_jacobian_replayed,
      'signed_direction_admission_verified': self.signed_direction_admission_verified,
      'checks': {
        'case_ids_verified': self.case_ids_verified,
        'source_closure_bindings_verified': self.source_closure_bindings_verified,
        'distinct_source_closures_verified': self.distinct_source_closures_verified,
        'resolution_ladders_verified': self.resolution_ladders_verified,
        'local_state_updates_verified': self.local_state_updates_verified,
        'residual_vectors_verified': self.residual_vectors_verified,
        'componentwise_admission_verified': self.componentwise_admission_verified,
        'state_profile_jacobian_replayed': all(
          self.state_profile_jacobian_replayed
        ),
        'signed_direction_admission_verified': all(
          self.signed_direction_admission_verified
        ),
        'cross_case_coverage_verified': self.cross_case_coverage_verified,
        'fidelity_isolation_verified': self.fidelity_isolation_verified,
        'mixed_field_reconciliation_verified': (
          self.mixed_field_reconciliation_verified
        ),
        'mixed_field_vectors_verified_all': self.mixed_field_vectors_verified_all,
        'mixed_field_direction_verified': self.mixed_field_direction_verified,
        'mixed_field_resolution_consistent': self.mixed_field_resolution_consistent,
        'mixed_field_componentwise_admission_verified': (
          self.mixed_field_componentwise_admission_verified
        ),
        'canonical_free_boundary_verified': False,
        'global_coupling_verified': False,
        'external_validation_verified': False,
        'chain_promotion_blocked': True,
        'production_claim_allowed': False,
      },
      'steps': tuple(step.as_report() for step in self.steps),
      'message': self.message,
      'claim_status': (
        'research-only disjoint-case and increasing-resolution coverage for '
        'the solver-owned 17-channel state update; open channels do not '
        'establish canonical global closure or production validity'
      ),
    }
  ####
####


def _summary(
  steps: tuple[
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStep,
    ...,
  ],
) -> dict[str, tuple[Any, ...]]:
  return {
    'case_ids': tuple(step.case_id for step in steps),
    'resolutions': tuple(step.resolution for step in steps),
    'source_closure_fingerprints': tuple(
      step.source_closure_fingerprint for step in steps
    ),
    'source_residual_vectors': tuple(
      step.state_update.source_residual_vector for step in steps
    ),
    'selected_residual_vectors': tuple(
      step.state_update.selected_residual_vector for step in steps
    ),
    'mixed_field_source_residual_vectors': tuple(
      ()
      if step.state_update.source_mixed_field_reconciliation is None
      else step.state_update.source_mixed_field_reconciliation.combined_residual_vector
      for step in steps
    ),
    'mixed_field_selected_residual_vectors': tuple(
      ()
      if step.state_update.selected_mixed_field_reconciliation is None
      else step.state_update.selected_mixed_field_reconciliation.combined_residual_vector
      for step in steps
    ),
    'mixed_field_reconciliation_replayed': tuple(
      step.mixed_field_reconciliation_replayed for step in steps
    ),
    'mixed_field_vectors_verified': tuple(
      step.mixed_field_vectors_verified for step in steps
    ),
    'mixed_field_direction_replayed': tuple(
      step.mixed_field_direction_replayed for step in steps
    ),
    'mixed_field_open_channel_names': tuple(
      step.mixed_field_open_channel_names for step in steps
    ),
    'componentwise_non_worsening': tuple(
      step.state_update.componentwise_non_worsening for step in steps
    ),
    'strict_component_descent': tuple(
      step.state_update.strict_component_descent for step in steps
    ),
    'state_profile_jacobian_replayed': tuple(
      step.state_profile_jacobian_replayed for step in steps
    ),
    'signed_direction_admission_verified': tuple(
      step.signed_direction_admission_verified for step in steps
    ),
  }
####


def _measurement(
  status: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus,
  message: str,
  *,
  steps: tuple[
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStep,
    ...,
  ] = (),
  **flags: bool,
) -> MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMeasurement:
  return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMeasurement(
    status=status,
    steps=steps,
    **_summary(steps),
    **flags,
    message=message,
  )
####


def _group_indices(
  steps: tuple[
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStep,
    ...,
  ],
) -> dict[str, list[int]]:
  grouped: dict[str, list[int]] = {}
  for index, step in enumerate(steps):
    grouped.setdefault(step.case_id, []).append(index)
  ####
  return grouped
####


def measure_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update_refinement(
  steps: Sequence[
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStep
  ],
) -> MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMeasurement:
  """Independently check state-update coverage and ladder integrity."""

  try:
    retained = tuple(steps)
  except TypeError:
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.INVALID_INPUT,
      'steps must be iterable',
    )
  ####
  if len(retained) < 2:
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.INVALID_INPUT,
      'refinement requires at least two solved steps',
    )
  ####
  if any(
    not isinstance(
      step,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStep,
    )
    for step in retained
  ):
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.INVALID_INPUT,
      'steps must contain typed coupled-state refinement steps',
    )
  ####
  grouped = _group_indices(retained)
  case_ids_verified = bool(all(grouped) and len(grouped) == len(set(grouped)))
  fingerprints_by_case = {
    case_id: retained[indices[0]].source_closure_fingerprint
    for case_id, indices in grouped.items()
  }
  source_bindings = all(step.source_binding_verified for step in retained)
  distinct_sources = bool(
    len(grouped) >= 2
    and len(set(fingerprints_by_case.values())) == len(grouped)
  )
  ladders = bool(
    all(
      len(indices) >= 2
      and all(
        retained[right].resolution[0] > retained[left].resolution[0]
        and retained[right].resolution[1] > retained[left].resolution[1]
        for left, right in zip(indices, indices[1:])
      )
      for indices in grouped.values()
    )
  )
  local_updates = all(step.locally_verified for step in retained)
  vectors = all(step.residual_vectors_verified for step in retained)
  fidelity = all(step.fidelity_isolation_verified for step in retained)
  mixed_field_replayed = all(
    step.mixed_field_reconciliation_replayed for step in retained
  )
  mixed_field_vectors = all(step.mixed_field_vectors_verified for step in retained)
  mixed_field_direction_replayed = all(
    step.mixed_field_direction_replayed for step in retained
  )
  mixed_field_requested = any(
    step.consume_mixed_field_reconciliation for step in retained
  )
  mixed_field_direction_requested = any(
    step.consume_audited_mixed_field_direction for step in retained
  )
  mixed_field_resolution_consistent = bool(
    not mixed_field_requested
    or all(
      len({retained[index].mixed_field_open_channel_names for index in indices}) == 1
      for indices in grouped.values()
    )
  )
  mixed_field_componentwise = bool(
    not mixed_field_requested
    or all(
      step.state_update.mixed_field_componentwise_non_worsening
      and step.state_update.mixed_field_strict_component_descent
      for step in retained
    )
  )
  non_worsening = tuple(
    step.state_update.componentwise_non_worsening for step in retained
  )
  strict = tuple(step.state_update.strict_component_descent for step in retained)
  componentwise = bool(non_worsening and all(non_worsening) and strict and all(strict))
  componentwise_all = bool(componentwise and mixed_field_componentwise)
  cross_case = bool(
    case_ids_verified
    and distinct_sources
    and ladders
    and local_updates
    and vectors
    and fidelity
    and mixed_field_replayed
    and mixed_field_vectors
    and len(grouped) >= 2
  )
  common = dict(
    steps=retained,
    case_ids_verified=case_ids_verified,
    source_closure_bindings_verified=source_bindings,
    distinct_source_closures_verified=distinct_sources,
    resolution_ladders_verified=ladders,
    local_state_updates_verified=local_updates,
    residual_vectors_verified=vectors,
    componentwise_admission_verified=componentwise_all,
    fidelity_isolation_verified=fidelity,
    mixed_field_reconciliation_verified=mixed_field_replayed,
    mixed_field_vectors_verified_all=mixed_field_vectors,
    mixed_field_direction_verified=mixed_field_direction_replayed,
    mixed_field_resolution_consistent=mixed_field_resolution_consistent,
    mixed_field_componentwise_admission_verified=mixed_field_componentwise,
    cross_case_coverage_verified=cross_case,
  )
  if not case_ids_verified or not source_bindings:
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.LINEAGE_FAILURE,
      'one or more steps do not retain exact source closure and downstream lineage',
      **common,
    )
  ####
  if not ladders:
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.RESOLUTION_ORDER_FAILURE,
      'every case must retain at least two strictly increasing resolutions',
      **common,
    )
  ####
  if not local_updates:
    failed_steps = tuple(
      f'{step.case_id}@{step.resolution}: '
      f'update={step.state_update.status.value}, '
      f'line={None if step.state_update.line_search is None else step.state_update.line_search.status.value}, '
      f'selected={step.state_update.selected_state is not None}, '
      f'selected_available={False if step.state_update.selected_state is None else step.state_update.selected_state.state_available}, '
      f'independent={step.state_update.independent_replays_verified}, '
      f'audit={None if step.selected_state_audit is None else step.selected_state_audit.status.value}, '
      f'state={step.state_packet_verified}, '
      f'vectors={step.residual_vectors_verified}, '
      f'jacobian={step.state_profile_jacobian_replayed}, '
      f'signed_direction={step.signed_direction_admission_verified}, '
      f'fidelity={step.fidelity_isolation_verified}'
      for step in retained
      if not step.locally_verified
    )
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.STATE_UPDATE_FAILURE,
      'one or more state updates did not retain an independently audited fresh '
      f'candidate: {failed_steps}',
      **common,
    )
  ####
  if not vectors:
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.VECTOR_FAILURE,
      'one or more state updates did not retain a finite seventeen-channel vector',
      **common,
    )
  ####
  if not mixed_field_replayed:
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.MIXED_FIELD_RECONCILIATION_FAILURE,
      'one or more opted-in mixed-field packets were not independently replayed',
      **common,
    )
  ####
  if not mixed_field_vectors:
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.MIXED_FIELD_VECTOR_FAILURE,
      'one or more opted-in mixed-field packets did not retain finite twenty-one-channel vectors',
      **common,
    )
  ####
  if mixed_field_direction_requested and not mixed_field_direction_replayed:
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
      .MIXED_FIELD_DIRECTION_FAILURE,
      'one or more opted-in mixed-field target directions were not independently replayed',
      **common,
    )
  ####
  if not mixed_field_resolution_consistent:
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.MIXED_FIELD_RESOLUTION_CONSISTENCY_FAILURE,
      'the open mixed-field channel mask changed across a case resolution ladder',
      **common,
    )
  ####
  if not fidelity:
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.FIDELITY_FAILURE,
      'one or more state updates do not retain the research-only promotion block',
      **common,
    )
  ####
  open_residual = not componentwise_all
  if len(grouped) >= 2:
    status = (
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
      .COMPLETED_CROSS_CASE_RESEARCH_COVERAGE_WITH_OPEN_RESIDUAL
      if open_residual
      else MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
      .CONVERGED_CROSS_CASE_RESEARCH_COVERAGE
    )
  else:
    status = (
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
      .COMPLETED_LOCAL_RESEARCH_COVERAGE_WITH_OPEN_RESIDUAL
      if open_residual
      else MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus
      .CONVERGED_LOCAL_RESEARCH_COVERAGE
    )
  ####
  return _measurement(
    status,
    'each declared case retained exact source lineage, an independently '
    'audited solver-owned state update, finite seventeen-channel vectors, '
    'and increasing resolution; component-wise admission remains explicit',
    **common,
  )
####


def run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update_refinement(
  cases: Sequence[
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementCase
  ],
  *,
  max_pseudo_iterations: int = 400,
  max_shape_iterations: int = 12,
) -> MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMeasurement:
  """Freshly solve every case/resolution pair and consume its state packet."""

  if (
    isinstance(max_pseudo_iterations, bool)
    or not isinstance(max_pseudo_iterations, int)
    or max_pseudo_iterations < 1
  ):
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.INVALID_INPUT,
      'max_pseudo_iterations must be a positive integer',
    )
  ####
  if (
    isinstance(max_shape_iterations, bool)
    or not isinstance(max_shape_iterations, int)
    or max_shape_iterations < 1
  ):
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.INVALID_INPUT,
      'max_shape_iterations must be a positive integer',
    )
  ####
  try:
    case_values = tuple(cases)
  except TypeError:
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.INVALID_INPUT,
      'cases must be iterable',
    )
  ####
  if not case_values or any(
    not isinstance(
      case,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementCase,
    )
    for case in case_values
  ):
    return _measurement(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.INVALID_INPUT,
      'cases must contain typed coupled-state refinement cases',
    )
  ####
  retained_steps: list[
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStep
  ] = []
  for case in case_values:
    for resolution in case.resolutions:
      try:
        resolution_handoff = (
          case.mixed_field_handoffs_by_resolution.get(resolution)
          if case.mixed_field_handoffs_by_resolution
          else None
        )
        downstream_options = _downstream_options(
          case,
          resolution,
          max_pseudo_iterations=max_pseudo_iterations,
          max_shape_iterations=max_shape_iterations,
        )
        initial_downstream = solve_reflected_domain_global_coupled_downstream(
          case.closure,
          reference_total_temperature_K=case.reference_total_temperature_K,
          ambient_pressure_Pa=case.ambient_pressure_Pa,
          **downstream_options,
        )
        source_corrector = run_reflected_domain_global_mixed_regime_moving_upstream_state_equation_corrector(
          case.closure,
          initial_downstream,
          reference_total_temperature_K=case.reference_total_temperature_K,
          equation_options=case.equation_options,
          moving_interface_options=case.moving_interface_options,
          state_resolve_options=case.state_resolve_options,
          state_boundary_condition_options=case.state_boundary_condition_options,
          downstream_options=downstream_options,
          geometry_response_options=case.geometry_response_options,
          max_equation_pseudo_iterations=case.max_equation_pseudo_iterations,
          consumer_id=(
            f'research-{case.case_id}-{resolution[0]}x{resolution[1]}-state-source-v1'
          ),
          require_componentwise_residual_descent=False,
          use_physical_centerline_boundary_equation=(
            case.use_physical_centerline_boundary_equation
          ),
        )
        source_state = build_reflected_domain_global_mixed_regime_solver_owned_coupled_state(
          MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest(
            corrector=source_corrector,
            require_incoming_characteristic_data=case.require_incoming_characteristic_data,
            require_signed_moving_channels=case.require_signed_moving_channels,
            source=(
              f'research-{case.case_id}-{resolution[0]}x{resolution[1]}-state-source-v1'
            ),
          )
        )
        state_update = run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update(
          MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest(
            source_state=source_state,
            reference_total_temperature_K=case.reference_total_temperature_K,
            correction_fractions=case.correction_fractions,
            equation_options=case.equation_options,
            moving_interface_options=case.moving_interface_options,
            state_resolve_options=case.state_resolve_options,
            state_boundary_condition_options=case.state_boundary_condition_options,
            downstream_options=downstream_options,
            geometry_response_options=case.geometry_response_options,
            max_equation_pseudo_iterations=case.max_equation_pseudo_iterations,
            consumer_id=(
              f'research-{case.case_id}-{resolution[0]}x{resolution[1]}-state-update-v1'
            ),
            require_incoming_characteristic_data=case.require_incoming_characteristic_data,
            require_signed_moving_channels=case.require_signed_moving_channels,
            use_physical_centerline_boundary_equation=(
              case.use_physical_centerline_boundary_equation
            ),
            consume_mixed_field_reconciliation=(
              case.consume_mixed_field_reconciliation
            ),
            mixed_field_reconciliation_options=(
              case.mixed_field_reconciliation_options
            ),
            consume_audited_mixed_field_direction=(
              case.consume_audited_mixed_field_direction
            ),
            mixed_field_direction_options=case.mixed_field_direction_options,
            mixed_characteristic_boundary=(
              case.mixed_characteristic_boundary
              if resolution_handoff is None
              else resolution_handoff.mixed_characteristic_boundary
            ),
            mixed_characteristic_boundary_audit=(
              case.mixed_characteristic_boundary_audit
              if resolution_handoff is None
              else resolution_handoff.mixed_characteristic_boundary_audit
            ),
            mixed_boundary_residual=(
              case.mixed_boundary_residual
              if resolution_handoff is None
              else resolution_handoff.mixed_boundary_residual
            ),
            mixed_boundary_residual_audit=(
              case.mixed_boundary_residual_audit
              if resolution_handoff is None
              else resolution_handoff.mixed_boundary_residual_audit
            ),
            consume_audited_state_profile_jacobian=(
              case.consume_audited_state_profile_jacobian
            ),
            state_profile_jacobian_options=case.state_profile_jacobian_options,
            require_signed_residual_direction_admission=(
              case.require_signed_residual_direction_admission
            ),
            source=(
              f'research-{case.case_id}-{resolution[0]}x{resolution[1]}-state-update-v1'
            ),
          )
        )
        selected_state_audit = (
          None
          if state_update.selected_state is None
          else audit_reflected_domain_global_mixed_regime_solver_owned_coupled_state(
            state_update.selected_state
          )
        )
        retained_steps.append(
          MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStep(
            case_id=case.case_id,
            resolution=resolution,
            closure=case.closure,
            initial_downstream=initial_downstream,
            source_corrector=source_corrector,
            source_state=source_state,
            state_update=state_update,
            selected_state_audit=selected_state_audit,
            consume_mixed_field_reconciliation=(
              case.consume_mixed_field_reconciliation
            ),
            consume_audited_mixed_field_direction=(
              case.consume_audited_mixed_field_direction
            ),
            consume_audited_state_profile_jacobian=(
              case.consume_audited_state_profile_jacobian
            ),
            require_signed_residual_direction_admission=(
              case.require_signed_residual_direction_admission
            ),
          )
        )
      except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
        return _measurement(
          MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementStatus.CASE_FAILURE,
          f'case {case.case_id} at resolution {resolution} failed: {error}',
          steps=tuple(retained_steps),
        )
      ####
    ####
  ####
  return measure_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update_refinement(
    tuple(retained_steps)
  )
####
