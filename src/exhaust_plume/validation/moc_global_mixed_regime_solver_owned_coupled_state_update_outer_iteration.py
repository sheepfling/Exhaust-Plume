"""Frame-valid outer iteration for the mixed-field state-update lane.

The bounded mixed-field direction is useful only when the next residual packet
is rebuilt from the newly selected closure and its own audited mixed-boundary
handoff.  This module supplies that continuation boundary.  It does not
rebuild a mixed handoff from metadata or reuse one across a changed closure;
the caller must provide one independently audited handoff and source-closure
fingerprint for every iteration.

The result remains research-only.  An unchanged or worsened mixed-field
vector is retained as evidence, but it cannot satisfy canonical closure,
shock-cell, Signature, FPA, or production gates.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from types import MappingProxyType
from typing import Any

from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state import (
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state_update import (
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest,
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult,
  run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state_update_refinement import (
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMixedFieldHandoff,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_OUTER_ITERATION_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStatus',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationRequest',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStep',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationResult',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAudit',
  'run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update_outer_iteration',
  'audit_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update_outer_iteration',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_OUTER_ITERATION_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-'
  'solver-owned-coupled-state-update-outer-iteration-v1'
)
_COMPARISON_TOLERANCE = 1.0e-12


class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStatus(
  str,
  Enum,
):
  """Typed outcomes of a frame-valid mixed-field continuation."""

  CONVERGED_RESEARCH_OUTER_ITERATION = (
    'converged-research-mixed-field-state-update-outer-iteration'
  )
  COMPLETED_RESEARCH_OUTER_ITERATION_WITH_OPEN_RESPONSE = (
    'completed-research-mixed-field-state-update-outer-iteration-with-open-response'
  )
  INVALID_INPUT = 'invalid_input'
  HANDOFF_FAILURE = 'mixed-field-outer-iteration-handoff-failure'
  LINEAGE_FAILURE = 'mixed-field-outer-iteration-lineage-failure'
  STATE_UPDATE_FAILURE = 'mixed-field-outer-iteration-state-update-failure'
####


class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of independent outer-iteration replay."""

  VERIFIED_RESEARCH_OUTER_ITERATION = (
    'verified-research-mixed-field-state-update-outer-iteration'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'mixed-field-outer-iteration-audit-replay-failure'
  LINEAGE_FAILURE = 'mixed-field-outer-iteration-audit-lineage-failure'
####


def _mapping(
  value: Mapping[str, Any] | None,
  name: str,
) -> MappingProxyType[str, Any]:
  if value is None:
    return MappingProxyType({})
  ####
  if not isinstance(value, Mapping):
    raise TypeError(f'{name} must be a mapping when supplied')
  ####
  return MappingProxyType(dict(value))
####


def _fingerprint(state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState) -> str:
  value = state.final_closure_fingerprint
  if value is None or not str(value):
    raise ValueError('state must retain a non-empty final closure fingerprint')
  ####
  return str(value)
####


def _finite_vector(value: object, name: str) -> tuple[float, ...]:
  try:
    result = tuple(float(item) for item in value)  # type: ignore[arg-type]
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric values') from error
  ####
  if any(not isfinite(item) or item < 0.0 for item in result):
    raise ValueError(f'{name} must contain finite nonnegative values')
  ####
  return result
####


def _maximum_aligned_matrix_delta(left: object, right: object) -> float | None:
  try:
    left_rows = tuple(tuple(float(value) for value in row) for row in left)  # type: ignore[arg-type]
    right_rows = tuple(tuple(float(value) for value in row) for row in right)  # type: ignore[arg-type]
  except (TypeError, ValueError):
    return None
  ####
  if len(left_rows) != len(right_rows) or any(
    len(left_row) != len(right_row)
    for left_row, right_row in zip(left_rows, right_rows, strict=True)
  ):
    return None
  ####
  return max(
    (
      abs(left_value - right_value)
      for left_row, right_row in zip(left_rows, right_rows, strict=True)
      for left_value, right_value in zip(left_row, right_row, strict=True)
    ),
    default=0.0,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationRequest:
  """Exact per-iteration handoffs for one mixed-field outer continuation."""

  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState
  mixed_field_handoffs: tuple[
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMixedFieldHandoff,
    ...,
  ]
  source_closure_fingerprints: tuple[str, ...]
  reference_total_temperature_K: float
  state_update_options: Mapping[str, Any] | None = None
  consumer_id: str = (
    'research-global-mixed-regime-solver-owned-coupled-state-update-outer-iteration-v1'
  )
  source: str = (
    'research-global-mixed-regime-solver-owned-coupled-state-update-outer-iteration-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.source_state,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ):
      raise TypeError('source_state must be a typed coupled-state packet')
    ####
    if not self.source_state.state_available:
      raise ValueError('source_state must pass the coupled-state availability gates')
    ####
    handoffs = tuple(self.mixed_field_handoffs)
    if len(handoffs) < 2:
      raise ValueError('mixed_field_handoffs must contain at least two iterations')
    ####
    if any(
      not isinstance(
        handoff,
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMixedFieldHandoff,
      )
      for handoff in handoffs
    ):
      raise TypeError('mixed_field_handoffs must contain typed handoff objects')
    ####
    if any(not handoff.replayable for handoff in handoffs):
      raise ValueError('every mixed-field handoff must pass its independent replay gate')
    ####
    fingerprints = tuple(str(value) for value in self.source_closure_fingerprints)
    if len(fingerprints) != len(handoffs) or any(not value for value in fingerprints):
      raise ValueError(
        'source_closure_fingerprints must contain one non-empty fingerprint per handoff'
      )
    ####
    if _fingerprint(self.source_state) != fingerprints[0]:
      raise ValueError(
        'the first handoff fingerprint must match source_state.final_closure_fingerprint'
      )
    ####
    options = _mapping(self.state_update_options, 'state_update_options')
    reserved = {
      'source_state',
      'reference_total_temperature_K',
      'mixed_characteristic_boundary',
      'mixed_characteristic_boundary_audit',
      'mixed_boundary_residual',
      'mixed_boundary_residual_audit',
      'consume_mixed_field_reconciliation',
      'consume_audited_mixed_field_direction',
      'consumer_id',
      'source',
    }
    collisions = tuple(sorted(key for key in options if key in reserved))
    if collisions:
      raise ValueError(
        'state_update_options cannot override outer-iteration controls: '
        + ', '.join(collisions)
      )
    ####
    try:
      temperature = float(self.reference_total_temperature_K)
    except (TypeError, ValueError) as error:
      raise ValueError('reference_total_temperature_K must be numeric') from error
    ####
    if not isfinite(temperature) or temperature <= 0.0:
      raise ValueError('reference_total_temperature_K must be finite and positive')
    ####
    consumer_id = str(self.consumer_id)
    source = str(self.source)
    if not consumer_id or not source:
      raise ValueError('consumer_id and source must be non-empty')
    ####
    object.__setattr__(self, 'mixed_field_handoffs', handoffs)
    object.__setattr__(self, 'source_closure_fingerprints', fingerprints)
    object.__setattr__(self, 'reference_total_temperature_K', temperature)
    object.__setattr__(self, 'state_update_options', options)
    object.__setattr__(self, 'consumer_id', consumer_id)
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_OUTER_ITERATION_OPERATOR_ID,
      'source': self.source,
      'source_state_final_closure_fingerprint': _fingerprint(self.source_state),
      'source_closure_fingerprints': self.source_closure_fingerprints,
      'mixed_field_handoffs': tuple(handoff.as_report() for handoff in self.mixed_field_handoffs),
      'reference_total_temperature_K': self.reference_total_temperature_K,
      'state_update_options': dict(self.state_update_options),
      'consumer_id': self.consumer_id,
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStep:
  """One fresh state update and its exact next-frame evidence."""

  iteration_index: int
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState
  handoff: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMixedFieldHandoff
  source_closure_fingerprint: str
  state_update: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult
  selected_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None
  next_source_closure_fingerprint: str | None = None
  next_source_lineage_verified: bool = False
  fresh_field_response_observed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if isinstance(self.iteration_index, bool) or self.iteration_index < 0:
      raise ValueError('iteration_index must be a nonnegative integer')
    ####
    if not isinstance(
      self.source_state,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ):
      raise TypeError('source_state must be a typed coupled-state packet')
    ####
    if not isinstance(
      self.handoff,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMixedFieldHandoff,
    ):
      raise TypeError('handoff must be a typed mixed-field handoff')
    ####
    if not isinstance(
      self.state_update,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult,
    ):
      raise TypeError('state_update must be a typed state-update result')
    ####
    if self.state_update.request is None or self.state_update.request.source_state is not self.source_state:
      raise ValueError('state_update must retain the exact iteration source state')
    ####
    if self.state_update.request.mixed_characteristic_boundary is not self.handoff.mixed_characteristic_boundary:
      raise ValueError('state_update must retain the exact iteration characteristic handoff')
    ####
    if self.state_update.request.mixed_boundary_residual is not self.handoff.mixed_boundary_residual:
      raise ValueError('state_update must retain the exact iteration residual handoff')
    ####
    fingerprint = str(self.source_closure_fingerprint)
    if not fingerprint or fingerprint != _fingerprint(self.source_state):
      raise ValueError('source_closure_fingerprint must match the source state')
    ####
    if self.selected_state is not None and not isinstance(
      self.selected_state,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ):
      raise TypeError('selected_state must be a typed coupled-state packet or None')
    ####
    if self.selected_state is not None and self.selected_state not in self.state_update.attempted_states:
      raise ValueError('selected_state must be retained by the state-update attempts')
    ####
    if self.next_source_closure_fingerprint is not None:
      next_fingerprint = str(self.next_source_closure_fingerprint)
      if not next_fingerprint:
        raise ValueError('next_source_closure_fingerprint must be non-empty when supplied')
      ####
      object.__setattr__(self, 'next_source_closure_fingerprint', next_fingerprint)
    ####
    if not isinstance(self.next_source_lineage_verified, bool):
      raise TypeError('next_source_lineage_verified must be a bool')
    ####
    if not isinstance(self.fresh_field_response_observed, bool):
      raise TypeError('fresh_field_response_observed must be a bool')
    ####
    object.__setattr__(self, 'source_closure_fingerprint', fingerprint)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def mixed_field_channel_names(self) -> tuple[str, ...]:
    return self.state_update.mixed_field_channel_names
  ####

  @property
  def mixed_field_source_residual_vector(self) -> tuple[float, ...]:
    reconciliation = self.state_update.source_mixed_field_reconciliation
    return () if reconciliation is None else reconciliation.combined_residual_vector
  ####

  @property
  def mixed_field_selected_residual_vector(self) -> tuple[float, ...]:
    reconciliation = self.state_update.selected_mixed_field_reconciliation
    return () if reconciliation is None else reconciliation.combined_residual_vector
  ####

  @property
  def mixed_field_component_deltas(self) -> tuple[float, ...]:
    return self.state_update.mixed_field_component_deltas
  ####

  @property
  def mixed_field_componentwise_non_worsening(self) -> tuple[bool, ...]:
    return self.state_update.mixed_field_non_worsening_by_channel
  ####

  @property
  def mixed_field_strict_descent(self) -> tuple[bool, ...]:
    return self.state_update.mixed_field_strict_descent_by_channel
  ####

  @property
  def _selected_moving_state_step(self) -> Any | None:
    line_search = self.state_update.line_search
    if line_search is None:
      return None
    ####
    attempt = line_search.selected_attempt or (
      line_search.attempts[-1] if line_search.attempts else None
    )
    return None if attempt is None else attempt.moving_global_step
  ####

  @property
  def post_geometry_state_profile_frame_verified(self) -> bool | None:
    moving_step = self._selected_moving_state_step
    return (
      None
      if moving_step is None
      else moving_step.post_geometry_state_profile_frame_verified
    )
  ####

  @property
  def post_geometry_state_profile_refresh_consumed(self) -> bool | None:
    moving_step = self._selected_moving_state_step
    return (
      None
      if moving_step is None
      else moving_step.post_geometry_state_profile_refresh_consumed
    )
  ####

  @property
  def post_geometry_state_profile_offset_scale(self) -> float | None:
    moving_step = self._selected_moving_state_step
    return (
      None
      if moving_step is None
      else moving_step.post_geometry_state_profile_offset_scale
    )
  ####

  @property
  def post_geometry_state_profile_trial_diagnostics(
    self,
  ) -> tuple[tuple[float, bool, bool, bool, str], ...] | None:
    moving_step = self._selected_moving_state_step
    return (
      None
      if moving_step is None
      else moving_step.post_geometry_state_profile_trial_diagnostics
    )
  ####

  @property
  def fresh_downstream_state_max_abs_delta(self) -> float | None:
    """Measure the fresh downstream solve against its exact source field."""

    line_search = self.state_update.line_search
    if line_search is None:
      return None
    ####
    attempt = line_search.selected_attempt or (
      line_search.attempts[-1] if line_search.attempts else None
    )
    moving_step = None if attempt is None else attempt.moving_global_step
    state_step = None if moving_step is None else moving_step.state_step
    state_resolve = None if state_step is None else state_step.state_resolve
    if state_resolve is None or state_resolve.field is None:
      return None
    ####
    consumer = state_resolve.consumer
    downstream = None if consumer is None else consumer.downstream
    source_field = None if downstream is None else downstream.coupled_field
    if source_field is None:
      return None
    ####
    return _maximum_aligned_matrix_delta(
      state_resolve.field.conservative_states_by_cell,
      source_field.conservative_states_by_cell,
    )
  ####

  @property
  def selected_upstream_equation_max_abs_delta(self) -> float | None:
    """Measure whether the selected upstream equation changed its source state."""

    source_equation = self.source_state.final_equation
    selected_equation = (
      None if self.selected_state is None else self.selected_state.final_equation
    )
    if source_equation is None or selected_equation is None:
      return None
    ####
    return _maximum_aligned_matrix_delta(
      source_equation.final_conservative_states_by_cell,
      selected_equation.final_conservative_states_by_cell,
    )
  ####

  @property
  def selected_final_downstream_state_max_abs_delta(self) -> float | None:
    """Measure the selected final downstream field against the source field."""

    source_downstream = self.source_state.final_downstream
    selected_downstream = (
      None if self.selected_state is None else self.selected_state.final_downstream
    )
    if source_downstream is None or selected_downstream is None:
      return None
    ####
    source_field = source_downstream.coupled_field
    selected_field = selected_downstream.coupled_field
    if source_field is None or selected_field is None:
      return None
    ####
    return _maximum_aligned_matrix_delta(
      source_field.conservative_states_by_cell,
      selected_field.conservative_states_by_cell,
    )
  ####

  @property
  def post_geometry_profile_frame_max_abs_delta(self) -> float | None:
    """Compare the pre-geometry profile frame to the selected trace segments."""

    line_search = self.state_update.line_search
    selected_state = self.selected_state
    if line_search is None or selected_state is None:
      return None
    ####
    attempt = line_search.selected_attempt or (
      line_search.attempts[-1] if line_search.attempts else None
    )
    moving_step = None if attempt is None else attempt.moving_global_step
    state_step = None if moving_step is None else moving_step.state_step
    state_resolve = None if state_step is None else state_step.state_resolve
    consumer = selected_state.final_state_consumer
    trace = None if consumer is None else consumer.trace
    if state_resolve is None or trace is None:
      return None
    ####
    source_points = state_resolve.conservative_state_profile_points_m
    trace_points = tuple(sample.point_m for sample in trace.samples)
    selected_segment_points = tuple(
      (
        0.5 * (left[0] + right[0]),
        0.5 * (left[1] + right[1]),
      )
      for left, right in zip(trace_points, trace_points[1:])
    )
    return _maximum_aligned_matrix_delta(
      source_points,
      selected_segment_points,
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'iteration_index': self.iteration_index,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'next_source_closure_fingerprint': self.next_source_closure_fingerprint,
      'next_source_lineage_verified': self.next_source_lineage_verified,
      'fresh_field_response_observed': self.fresh_field_response_observed,
      'mixed_field_channel_names': self.mixed_field_channel_names,
      'mixed_field_source_residual_vector': self.mixed_field_source_residual_vector,
      'mixed_field_selected_residual_vector': self.mixed_field_selected_residual_vector,
      'mixed_field_component_deltas': self.mixed_field_component_deltas,
      'mixed_field_componentwise_non_worsening': self.mixed_field_componentwise_non_worsening,
      'mixed_field_strict_descent': self.mixed_field_strict_descent,
      'post_geometry_state_profile_frame_verified': (
        self.post_geometry_state_profile_frame_verified
      ),
      'post_geometry_state_profile_refresh_consumed': (
        self.post_geometry_state_profile_refresh_consumed
      ),
      'post_geometry_state_profile_offset_scale': (
        self.post_geometry_state_profile_offset_scale
      ),
      'fresh_downstream_state_max_abs_delta': (
        self.fresh_downstream_state_max_abs_delta
      ),
      'selected_upstream_equation_max_abs_delta': (
        self.selected_upstream_equation_max_abs_delta
      ),
      'selected_final_downstream_state_max_abs_delta': (
        self.selected_final_downstream_state_max_abs_delta
      ),
      'post_geometry_profile_frame_max_abs_delta': (
        self.post_geometry_profile_frame_max_abs_delta
      ),
      'handoff': self.handoff.as_report(),
      'state_update': self.state_update.as_report(),
      'selected_state_final_closure_fingerprint': (
        None if self.selected_state is None else self.selected_state.final_closure_fingerprint
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationResult:
  """Research-only result for a frame-valid mixed-field continuation."""

  status: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStatus
  request: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationRequest | None
  steps: tuple[MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStep, ...] = ()
  final_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None
  handoff_lineage_verified: bool = False
  fresh_field_response_verified: bool = False
  componentwise_admission_verified: bool = False
  independent_replays_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStatus,
    ):
      raise TypeError('status must be a typed outer-iteration status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationRequest,
    ):
      raise TypeError('request must be a typed outer-iteration request or None')
    ####
    steps = tuple(self.steps)
    if any(
      not isinstance(
        step,
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStep,
      )
      for step in steps
    ):
      raise TypeError('steps must contain typed outer-iteration steps')
    ####
    if tuple(step.iteration_index for step in steps) != tuple(range(len(steps))):
      raise ValueError('outer-iteration steps must have contiguous zero-based indices')
    ####
    if self.final_state is not None and not isinstance(
      self.final_state,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ):
      raise TypeError('final_state must be a typed coupled-state packet or None')
    ####
    for name in (
      'handoff_lineage_verified',
      'fresh_field_response_verified',
      'componentwise_admission_verified',
      'independent_replays_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('outer iteration must remain promotion-blocked')
    ####
    object.__setattr__(self, 'steps', steps)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStatus
      .CONVERGED_RESEARCH_OUTER_ITERATION
      and self.steps
      and self.final_state is not None
      and self.handoff_lineage_verified
      and self.fresh_field_response_verified
      and self.componentwise_admission_verified
      and self.independent_replays_verified
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  @property
  def mixed_field_frame_channel_names(self) -> tuple[str, ...]:
    """Return channel names shared by every retained outer-iteration frame."""

    if not self.steps:
      return ()
    ####
    names = self.steps[0].mixed_field_channel_names
    if not names or any(step.mixed_field_channel_names != names for step in self.steps):
      return ()
    ####
    return names
  ####

  @property
  def mixed_field_frame_component_deltas(self) -> tuple[tuple[float, ...], ...]:
    """Return source-packet deltas between consecutive fresh frames."""

    if len(self.steps) < 2:
      return ()
    ####
    vectors = tuple(
      step.mixed_field_source_residual_vector
      for step in self.steps
    )
    if any(len(vector) != len(vectors[0]) for vector in vectors):
      return ()
    ####
    return tuple(
      tuple(after - before for before, after in zip(previous, current, strict=True))
      for previous, current in zip(vectors, vectors[1:])
    )
  ####

  @property
  def mixed_field_frame_response_observed(self) -> bool:
    """Whether a fresh outer frame changed any retained mixed-field channel."""

    return bool(
      any(
        abs(delta) > _COMPARISON_TOLERANCE
        for deltas in self.mixed_field_frame_component_deltas
        for delta in deltas
      )
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_OUTER_ITERATION_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'request': None if self.request is None else self.request.as_report(),
      'steps': tuple(step.as_report() for step in self.steps),
      'final_state_final_closure_fingerprint': (
        None if self.final_state is None else self.final_state.final_closure_fingerprint
      ),
      'handoff_lineage_verified': self.handoff_lineage_verified,
      'fresh_field_response_verified': self.fresh_field_response_verified,
      'mixed_field_frame_channel_names': self.mixed_field_frame_channel_names,
      'mixed_field_frame_component_deltas': self.mixed_field_frame_component_deltas,
      'mixed_field_frame_response_observed': self.mixed_field_frame_response_observed,
      'componentwise_admission_verified': self.componentwise_admission_verified,
      'independent_replays_verified': self.independent_replays_verified,
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAudit:
  """Independent replay audit for a mixed-field outer continuation."""

  status: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationResult | None
  request_replayed: bool = False
  step_chain_replayed: bool = False
  handoff_lineage_replayed: bool = False
  residual_vectors_replayed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAuditStatus,
    ):
      raise TypeError('status must be a typed outer-iteration audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationResult,
    ):
      raise TypeError('candidate must be a typed outer-iteration result or None')
    ####
    for name in (
      'request_replayed',
      'step_chain_replayed',
      'handoff_lineage_replayed',
      'residual_vectors_replayed',
      'independent_replay_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('outer-iteration audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAuditStatus
      .VERIFIED_RESEARCH_OUTER_ITERATION
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_UPDATE_OUTER_ITERATION_OPERATOR_ID,
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'step_chain_replayed': self.step_chain_replayed,
      'handoff_lineage_replayed': self.handoff_lineage_replayed,
      'residual_vectors_replayed': self.residual_vectors_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationRequest | None = None,
  steps: tuple[MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStep, ...] = (),
  final_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None,
  handoff_lineage_verified: bool = False,
  fresh_field_response_verified: bool = False,
  componentwise_admission_verified: bool = False,
  independent_replays_verified: bool = False,
) -> MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationResult:
  return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationResult(
    status=status,
    request=request,
    steps=steps,
    final_state=final_state,
    handoff_lineage_verified=handoff_lineage_verified,
    fresh_field_response_verified=fresh_field_response_verified,
    componentwise_admission_verified=componentwise_admission_verified,
    independent_replays_verified=independent_replays_verified,
    message=message,
  )
####


def _build_update_request(
  request: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationRequest,
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
  handoff: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRefinementMixedFieldHandoff,
  iteration_index: int,
) -> MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest:
  options = dict(request.state_update_options)
  options.update({
    'source_state': source_state,
    'reference_total_temperature_K': request.reference_total_temperature_K,
    'mixed_characteristic_boundary': handoff.mixed_characteristic_boundary,
    'mixed_characteristic_boundary_audit': handoff.mixed_characteristic_boundary_audit,
    'mixed_boundary_residual': handoff.mixed_boundary_residual,
    'mixed_boundary_residual_audit': handoff.mixed_boundary_residual_audit,
    'consume_mixed_field_reconciliation': True,
    'consume_audited_mixed_field_direction': True,
    'consumer_id': f'{request.consumer_id}:iteration-{iteration_index}',
    'source': f'{request.source}:iteration-{iteration_index}',
  })
  return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest(
    **options
  )
####


def _step_replay_key(
  step: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStep,
) -> tuple[Any, ...]:
  update = step.state_update
  return (
    step.iteration_index,
    step.source_closure_fingerprint,
    step.next_source_closure_fingerprint,
    update.status,
    update.source_residual_vector,
    update.selected_residual_vector,
    update.mixed_field_channel_names,
    update.mixed_field_component_deltas,
    update.mixed_field_non_worsening_by_channel,
    update.mixed_field_strict_descent_by_channel,
    step.fresh_downstream_state_max_abs_delta,
    step.selected_upstream_equation_max_abs_delta,
    step.selected_final_downstream_state_max_abs_delta,
    step.post_geometry_profile_frame_max_abs_delta,
    step.post_geometry_state_profile_frame_verified,
    step.post_geometry_state_profile_refresh_consumed,
    step.post_geometry_state_profile_offset_scale,
    step.post_geometry_state_profile_trial_diagnostics,
    step.selected_state is not None,
    None if step.selected_state is None else step.selected_state.final_closure_fingerprint,
    step.next_source_lineage_verified,
    step.fresh_field_response_observed,
    step.message,
  )
####


def run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update_outer_iteration(
  request: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationRequest,
) -> MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationResult:
  """Run repeated state updates with exact fresh handoffs per frame."""

  status_type = MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed outer-iteration request')
  ####
  current = request.source_state
  retained: list[MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStep] = []
  handoff_lineage_verified = True
  for iteration_index, handoff in enumerate(request.mixed_field_handoffs):
    expected_fingerprint = request.source_closure_fingerprints[iteration_index]
    try:
      current_fingerprint = _fingerprint(current)
    except (TypeError, ValueError) as error:
      return _failure(
        status_type.LINEAGE_FAILURE,
        f'iteration {iteration_index} source state retained no exact closure: {error}',
        request=request,
        steps=tuple(retained),
        final_state=current,
        handoff_lineage_verified=False,
      )
    ####
    if current_fingerprint != expected_fingerprint:
      return _failure(
        status_type.LINEAGE_FAILURE,
        f'iteration {iteration_index} source closure fingerprint did not match '
        'the independently constructed handoff fingerprint',
        request=request,
        steps=tuple(retained),
        final_state=current,
        handoff_lineage_verified=False,
      )
    ####
    if not handoff.replayable:
      return _failure(
        status_type.HANDOFF_FAILURE,
        f'iteration {iteration_index} mixed-field handoff failed its independent replay gate',
        request=request,
        steps=tuple(retained),
        final_state=current,
        handoff_lineage_verified=False,
      )
    ####
    try:
      update_request = _build_update_request(
        request,
        current,
        handoff,
        iteration_index,
      )
      state_update = run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update(
        update_request
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _failure(
        status_type.STATE_UPDATE_FAILURE,
        f'iteration {iteration_index} state update raised: {error}',
        request=request,
        steps=tuple(retained),
        final_state=current,
        handoff_lineage_verified=handoff_lineage_verified,
      )
    ####
    selected = state_update.selected_state
    next_fingerprint = (
      None
      if iteration_index + 1 >= len(request.mixed_field_handoffs)
      else request.source_closure_fingerprints[iteration_index + 1]
    )
    selected_fingerprint = (
      None if selected is None else selected.final_closure_fingerprint
    )
    next_lineage = bool(
      next_fingerprint is None
      or selected_fingerprint is not None
      and selected_fingerprint == next_fingerprint
    )
    deltas = state_update.mixed_field_component_deltas
    response_observed = bool(
      deltas
      and any(abs(delta) > _COMPARISON_TOLERANCE for delta in deltas)
    )
    step = MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationStep(
      iteration_index=iteration_index,
      source_state=current,
      handoff=handoff,
      source_closure_fingerprint=current_fingerprint,
      state_update=state_update,
      selected_state=selected,
      next_source_closure_fingerprint=next_fingerprint,
      next_source_lineage_verified=next_lineage,
      fresh_field_response_observed=response_observed,
      message=(
        'fresh mixed-field packet retained for the next exact closure frame'
        if response_observed and next_lineage
        else 'mixed-field update completed, but the fresh field response or '
        'next-frame lineage remains open'
      ),
    )
    retained.append(step)
    handoff_lineage_verified = bool(handoff_lineage_verified and next_lineage)
    if selected is None or not selected.state_available:
      return _failure(
        status_type.STATE_UPDATE_FAILURE,
        f'iteration {iteration_index} retained no available selected state for '
        'the next fresh mixed-field frame',
        request=request,
        steps=tuple(retained),
        final_state=selected,
        handoff_lineage_verified=handoff_lineage_verified,
      )
    ####
    if not next_lineage:
      return _failure(
        status_type.LINEAGE_FAILURE,
        f'iteration {iteration_index} selected state did not match the next '
        'independently constructed handoff fingerprint',
        request=request,
        steps=tuple(retained),
        final_state=selected,
        handoff_lineage_verified=False,
      )
    ####
    current = selected
  ####
  response_verified = bool(retained and all(step.fresh_field_response_observed for step in retained))
  componentwise = bool(
    retained
    and all(
      step.state_update.converged
      and step.state_update.mixed_field_componentwise_non_worsening
      and step.state_update.mixed_field_strict_component_descent
      for step in retained
    )
  )
  independent = bool(
    retained
    and all(
      step.state_update.mixed_field_reconciliation_audit_verified
      and step.state_update.mixed_field_direction_audit_verified
      for step in retained
    )
  )
  status = (
    status_type.CONVERGED_RESEARCH_OUTER_ITERATION
    if handoff_lineage_verified and response_verified and componentwise and independent
    else status_type.COMPLETED_RESEARCH_OUTER_ITERATION_WITH_OPEN_RESPONSE
  )
  return _failure(
    status,
    (
      'fresh mixed-field handoffs and state updates passed every outer-iteration '
      'gate; canonical/global closure remains separate'
      if status is status_type.CONVERGED_RESEARCH_OUTER_ITERATION
      else 'fresh mixed-field handoffs were consumed with exact lineage, but '
      'the field response or component-wise admission remains open'
    ),
    request=request,
    steps=tuple(retained),
    final_state=current,
    handoff_lineage_verified=handoff_lineage_verified,
    fresh_field_response_verified=response_verified,
    componentwise_admission_verified=componentwise,
    independent_replays_verified=independent,
  )
####


def audit_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update_outer_iteration(
  candidate: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationResult,
) -> MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAudit:
  """Replay every exact per-iteration update and retained vector decision."""

  audit_type = MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAuditStatus
  if not isinstance(
    candidate,
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAudit(
      status=audit_type.INVALID_INPUT,
      candidate=None,
      message='candidate must be a typed outer-iteration result',
    )
  ####
  if candidate.request is None:
    return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAudit(
      status=audit_type.REPLAY_FAILURE,
      candidate=candidate,
      message='candidate retained no request for replay',
    )
  ####
  try:
    replay = run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update_outer_iteration(
      candidate.request
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAudit(
      status=audit_type.REPLAY_FAILURE,
      candidate=candidate,
      message=f'outer-iteration replay raised: {error}',
    )
  ####
  request_replayed = replay.request is candidate.request
  step_chain_replayed = bool(
    len(replay.steps) == len(candidate.steps)
    and all(
      _step_replay_key(replayed) == _step_replay_key(original)
      for replayed, original in zip(replay.steps, candidate.steps, strict=True)
    )
  )
  handoff_lineage_replayed = bool(
    replay.handoff_lineage_verified == candidate.handoff_lineage_verified
    and replay.fresh_field_response_verified == candidate.fresh_field_response_verified
    and replay.mixed_field_frame_channel_names
    == candidate.mixed_field_frame_channel_names
    and replay.mixed_field_frame_component_deltas
    == candidate.mixed_field_frame_component_deltas
    and replay.mixed_field_frame_response_observed
    == candidate.mixed_field_frame_response_observed
    and replay.componentwise_admission_verified == candidate.componentwise_admission_verified
  )
  residual_vectors_replayed = bool(
    tuple(
      (step.mixed_field_source_residual_vector, step.mixed_field_selected_residual_vector)
      for step in replay.steps
    )
    == tuple(
      (step.mixed_field_source_residual_vector, step.mixed_field_selected_residual_vector)
      for step in candidate.steps
    )
  )
  independent = bool(
    request_replayed
    and step_chain_replayed
    and handoff_lineage_replayed
    and residual_vectors_replayed
    and replay.status is candidate.status
  )
  return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateOuterIterationAudit(
    status=(
      audit_type.VERIFIED_RESEARCH_OUTER_ITERATION
      if independent
      else audit_type.LINEAGE_FAILURE
    ),
    candidate=candidate,
    request_replayed=request_replayed,
    step_chain_replayed=step_chain_replayed,
    handoff_lineage_replayed=handoff_lineage_replayed,
    residual_vectors_replayed=residual_vectors_replayed,
    independent_replay_verified=independent,
    message=(
      'independent replay reproduced every fresh handoff, state-update vector, '
      'and outer-iteration decision'
      if independent
      else 'independent replay did not reproduce the complete outer-iteration chain'
    ),
  )
####
