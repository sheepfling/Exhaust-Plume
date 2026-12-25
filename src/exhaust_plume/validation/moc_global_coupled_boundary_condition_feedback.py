"""Bounded downstream/global feedback through a solver-owned pressure frame.

The existing downstream feedback runner and the global frontier boundary
consumer are useful independently, but a product-facing validation surface
needs one typed outer operation that binds them without losing provenance:

``global closure -> coupled downstream response -> exact frontier request ->
lineage-bound base/overlay pressure frame -> fresh global ambient re-solve``.

This module deliberately remains below canonical mixed-regime closure.  It
records the pressure, tangent, entropy, and conservative residual channels and
keeps the production and chain-promotion gates closed when the moving
solver-owned frame cannot be covered.
This module also records the optional declared target-geometry mode for the
fresh global source march; the downstream ambient boundary remains
solver-owned and the mode stays below canonical mixed-regime closure.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import Enum
from hashlib import sha256
import json
from math import isfinite
from typing import Any

from exhaust_plume.models.moc.global_coupled_downstream import (
  MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal,
  build_reflected_domain_global_solver_owned_physical_field_handoff,
)
from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocReflectedDomainCoupledEulerInletBoundaryMode,
)
from exhaust_plume.models.moc.global_frontier_reconciliation import (
  MocReflectedDomainGlobalFrontierReconciliationRequest,
  build_reflected_domain_global_frontier_reconciliation_request,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.models.moc.physical_field_euler_reconciliation import (
  MocPhysicalFieldEulerBoundaryPressureTarget,
)
from exhaust_plume.validation.moc_global_coupled_downstream_feedback import (
  MocReflectedDomainGlobalCoupledDownstreamFeedbackRun,
  run_reflected_domain_global_coupled_downstream_feedback,
)
from exhaust_plume.validation.moc_global_frontier_boundary_condition import (
  MocReflectedDomainGlobalFrontierBoundaryConditionStatus,
  MocReflectedDomainGlobalFrontierBoundaryConditionResult,
  run_reflected_domain_global_frontier_boundary_conditioned_resolve,
)
from exhaust_plume.validation.moc_global_boundary_frame_negotiation import (
  MocReflectedDomainGlobalBoundaryFrameNegotiationStatus,
  MocReflectedDomainGlobalBoundaryFrameNegotiationResult,
  build_reflected_domain_global_boundary_frame_negotiation_request,
  negotiate_reflected_domain_global_boundary_frame,
  solver_owned_global_boundary_station_xs,
)
from exhaust_plume.validation.moc_global_boundary_frame_extension import (
  MocReflectedDomainGlobalBoundaryFrameExtensionResult,
  build_reflected_domain_global_boundary_frame_extension_request,
  extend_reflected_domain_global_boundary_frame,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_COUPLED_BOUNDARY_CONDITION_FEEDBACK_OPERATOR_ID',
  'MOC_REFLECTED_DOMAIN_GLOBAL_COUPLED_BOUNDARY_CONDITION_FEEDBACK_TERMINAL_FIXED_POINT_OPERATOR_ID',
  'MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus',
  'MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration',
  'MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackRun',
  'MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus',
  'MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointAudit',
  'run_reflected_domain_global_coupled_boundary_condition_feedback',
  'audit_reflected_domain_global_coupled_boundary_condition_feedback_terminal_fixed_point',
)


MOC_REFLECTED_DOMAIN_GLOBAL_COUPLED_BOUNDARY_CONDITION_FEEDBACK_OPERATOR_ID = (
  'op.moc.reflected-domain.global-coupled-boundary-condition-feedback'
)
MOC_REFLECTED_DOMAIN_GLOBAL_COUPLED_BOUNDARY_CONDITION_FEEDBACK_TERMINAL_FIXED_POINT_OPERATOR_ID = (
  'op.moc.reflected-domain.global-coupled-boundary-condition-feedback-terminal-fixed-point'
)


class MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus(str, Enum):
  """Outcome of one bounded downstream/global boundary-condition run."""

  COMPLETED_RESEARCH_BOUNDARY_FEEDBACK = (
    'completed-research-global-coupled-boundary-condition-feedback'
  )
  INVALID_INPUT = 'invalid_input'
  DOWNSTREAM_FEEDBACK_FAILURE = (
    'global-coupled-boundary-condition-downstream-failure'
  )
  FRONTIER_REQUEST_FAILURE = (
    'global-coupled-boundary-condition-frontier-request-failure'
  )
  BASE_TARGET_FAILURE = (
    'global-coupled-boundary-condition-base-target-failure'
  )
  BOUNDARY_CONDITION_FAILURE = (
    'global-coupled-boundary-condition-resolve-failure'
  )
  FRAME_NEGOTIATION_REQUIRED = (
    'global-coupled-boundary-condition-frame-negotiation-required'
  )
  FRAME_NEGOTIATION_FAILURE = (
    'global-coupled-boundary-condition-frame-negotiation-failure'
  )
  RESPONSE_DESCENT_FAILURE = (
    'global-coupled-boundary-condition-response-descent-failure'
  )
  COMPLETE_STATE_RESIDUAL_DESCENT_FAILURE = (
    'global-coupled-boundary-condition-complete-state-residual-descent-failure'
  )
  COMPLETE_STATE_CHANNELWISE_RESIDUAL_DESCENT_FAILURE = (
    'global-coupled-boundary-condition-complete-state-channelwise-residual-descent-failure'
  )
  FIDELITY_FAILURE = 'global-coupled-boundary-condition-fidelity-failure'
  ITERATION_LIMIT = 'global-coupled-boundary-condition-iteration-limit'
  TERMINAL_FIXED_POINT_FAILURE = (
    'global-coupled-boundary-condition-terminal-fixed-point-failure'
  )
  TERMINAL_GLOBAL_FIXED_POINT_FAILURE = (
    'global-coupled-boundary-condition-terminal-global-fixed-point-failure'
  )
  TERMINAL_GLOBAL_DOWNSTREAM_RESPONSE_FAILURE = (
    'global-coupled-boundary-condition-terminal-global-downstream-response-failure'
  )
####


def _options(
  value: Mapping[str, Any] | None,
  name: str,
  *,
  reserved: tuple[str, ...],
) -> dict[str, Any]:
  if value is None:
    return {}
  ####
  if not isinstance(value, Mapping):
    raise TypeError(f'{name} must be a mapping when supplied')
  ####
  resolved = dict(value)
  collisions = tuple(key for key in reserved if key in resolved)
  if collisions:
    raise ValueError(
      f'{name} cannot override positional controls: {", ".join(collisions)}'
    )
  ####
  return resolved
####


def _refresh_solver_owned_downstream_options(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  options: Mapping[str, Any],
) -> dict[str, Any]:
  """Refresh exact physical-field inputs when a closure has changed."""

  resolved = dict(options)
  configured_inlet_mode = resolved.get('inlet_boundary_mode')
  configured_inlet_mode_value = getattr(
    configured_inlet_mode,
    'value',
    configured_inlet_mode,
  )
  if configured_inlet_mode_value not in {
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_CONTINUATION_PROFILE.value,
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY.value,
  }:
    return resolved
  ####
  current_field = (
    None
    if closure.global_euler is None or closure.global_euler.physical_field is None
    else closure.global_euler.physical_field.field
  )
  supplied_continuation = resolved.get('physical_field_continuation_profile')
  supplied_front = resolved.get('physical_field_shock_front_condition')
  supplied_continuation_field = getattr(supplied_continuation, 'field', None)
  supplied_front_field = getattr(supplied_front, 'field', None)
  if (
    current_field is None
    or supplied_continuation_field is not current_field
    or supplied_front_field is not current_field
  ):
    handoff = build_reflected_domain_global_solver_owned_physical_field_handoff(
      closure
    )
    resolved['physical_field_continuation_profile'] = handoff.continuation_profile
    resolved['physical_field_shock_front_condition'] = handoff.shock_front_condition
  ####
  return resolved
####


def _configuration_fingerprint(configuration: Mapping[str, Any]) -> str:
  serialized = json.dumps(
    dict(configuration),
    sort_keys=True,
    separators=(',', ':'),
    ensure_ascii=True,
    default=str,
  )
  return sha256(serialized.encode('utf-8')).hexdigest()
####


def _build_solver_owned_base_target(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  request: MocReflectedDomainGlobalFrontierReconciliationRequest,
  *,
  source_id: str,
) -> MocPhysicalFieldEulerBoundaryPressureTarget:
  """Materialize the exact source ambient frame for an overlay target."""

  if closure.global_euler is None or closure.global_euler.physical_field is None:
    raise ValueError('source closure retained no physical field for base target')
  ####
  field = closure.global_euler.physical_field.field
  if field is None:
    raise ValueError('source closure retained no physical field geometry')
  ####
  boundary = field.ambient_boundary
  points = tuple(boundary.points_m)
  states = tuple(boundary.states)
  source_band = closure.source_band
  ambient_pressure = (
    None if source_band is None else source_band.ambient_pressure_Pa
  )
  if ambient_pressure is None:
    raise ValueError('source closure retained no solver-owned ambient pressure')
  ####
  pressures = tuple(float(ambient_pressure) for _ in points)
  if not (len(points) == len(states) == len(pressures) >= 2):
    raise ValueError(
      'source closure ambient boundary must retain aligned solver-owned '
      'points, states, and pressure samples'
    )
  ####
  return MocPhysicalFieldEulerBoundaryPressureTarget(
    x_stations_m=tuple(point[0] for point in points),
    static_pressure_Pa=pressures,
    boundary_points_m=points,
    tangent_rad=tuple(state.theta_rad for state in states),
    source_id=source_id,
    source_closure_fingerprint=(
      moc_reflected_domain_global_physical_closure_fingerprint(closure)
    ),
    source_proposal_fingerprint=request.source_proposal_fingerprint,
  )
####


def _residual_channels_verified(
  result: MocReflectedDomainGlobalFrontierBoundaryConditionResult | None,
) -> tuple[bool, bool, bool]:
  """Independently classify coordinate, tangent, and pressure channels."""

  if result is None or result.target is None:
    return False, False, False
  ####
  coordinate = result.coordinate_residuals_m
  tangent = result.tangent_residuals_rad
  pressure = result.pressure_residuals_Pa
  if not coordinate or not tangent or not pressure:
    return False, False, False
  ####
  if not all(
    isfinite(value)
    for values in (coordinate, tangent, pressure)
    for value in values
  ):
    return False, False, False
  ####
  configuration = result.configuration
  position_tolerance = float(configuration.get('position_tolerance_m', 0.0))
  tangent_tolerance = float(configuration.get('tangent_tolerance_rad', 0.0))
  pressure_tolerance = float(
    configuration.get('pressure_tolerance_fraction', 0.0)
  )
  expected_pressure = result.target.static_pressure_Pa
  pressure_match = bool(
    len(pressure) == len(expected_pressure)
    and all(
      residual / max(abs(expected), 1.0) <= pressure_tolerance
      for residual, expected in zip(pressure, expected_pressure, strict=True)
    )
  )
  return (
    max(coordinate) <= position_tolerance,
    max(tangent) <= tangent_tolerance,
    pressure_match,
  )
####


def _target_residuals_finite_verified(
  result: MocReflectedDomainGlobalFrontierBoundaryConditionResult | None,
) -> bool:
  """Return whether a covered target retained finite aligned residuals."""

  if result is None or not result.target_coverage_verified:
    return False
  ####
  channels = (
    result.coordinate_residuals_m,
    result.tangent_residuals_rad,
    result.pressure_residuals_Pa,
  )
  return bool(
    all(channels)
    and len({len(channel) for channel in channels}) == 1
    and all(isfinite(value) and value >= 0.0 for channel in channels for value in channel)
  )
####


def _negotiate_solver_frame(
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult,
  frontier_request: MocReflectedDomainGlobalFrontierReconciliationRequest,
  boundary_condition: MocReflectedDomainGlobalFrontierBoundaryConditionResult,
  *,
  maximum_extension_m: float,
  consumer_id: str,
) -> MocReflectedDomainGlobalBoundaryFrameNegotiationResult | None:
  """Measure one fresh solve's exact solver-owned boundary station frame."""

  conditioned = boundary_condition.conditioned_closure
  consumed_target = boundary_condition.consumed_target
  if conditioned is None or consumed_target is None:
    return None
  ####
  solver_stations = solver_owned_global_boundary_station_xs(conditioned)
  if len(solver_stations) < 2:
    return None
  ####
  frame_request = (
    build_reflected_domain_global_boundary_frame_negotiation_request(
      source_closure,
      frontier_request,
      consumed_target,
      solver_stations,
      maximum_extension_m=maximum_extension_m,
      consumer_id=consumer_id,
      # The global solver's exact station lookup uses its own 1e-9-domain
      # tolerance.  The looser research measurement tolerance must not hide a
      # station that the solver rejected.
      position_tolerance_m=1.0e-9,
    )
  )
  return negotiate_reflected_domain_global_boundary_frame(frame_request)
####


def _latest_downstream_normalized_overlap_residual(
  feedback: MocReflectedDomainGlobalCoupledDownstreamFeedbackRun | None,
) -> float | None:
  """Return the latest finite dimensionless overlap residual, if retained."""

  if feedback is None:
    return None
  ####
  for iteration in reversed(feedback.iterations):
    response = iteration.response
    if response is None:
      continue
    ####
    metric = float(response.maximum_normalized_overlap_residual)
    if isfinite(metric) and metric >= 0.0:
      return metric
    ####
  ####
  return None
####


def _latest_downstream_normalized_coupled_state_residual(
  feedback: MocReflectedDomainGlobalCoupledDownstreamFeedbackRun | None,
  *,
  use_physical_centerline_boundary_equation: bool = False,
) -> float | None:
  """Return the latest complete coupled-state metric, if retained."""

  if feedback is None:
    return None
  ####
  for iteration in reversed(feedback.iterations):
    metric = (
      iteration.result.maximum_normalized_physical_coupled_state_residual
      if use_physical_centerline_boundary_equation
      else iteration.result.maximum_normalized_coupled_state_residual
    )
    if metric is not None and isfinite(float(metric)) and float(metric) >= 0.0:
      return float(metric)
    ####
  ####
  return None
####


def _latest_downstream_normalized_coupled_state_vector(
  feedback: MocReflectedDomainGlobalCoupledDownstreamFeedbackRun | None,
  *,
  use_physical_centerline_boundary_equation: bool = False,
) -> tuple[float, ...] | None:
  """Return the latest finite complete coupled-state vector."""

  if feedback is None:
    return None
  ####
  for iteration in reversed(feedback.iterations):
    vector = (
      iteration.result.normalized_physical_coupled_state_residual_vector
      if use_physical_centerline_boundary_equation
      else iteration.result.normalized_coupled_state_residual_vector
    )
    if vector is None:
      continue
    ####
    resolved = tuple(float(value) for value in vector)
    if resolved and all(isfinite(value) and value >= 0.0 for value in resolved):
      return resolved
    ####
  ####
  return None
####


def _strict_response_residual_descent(metrics: tuple[float, ...]) -> bool:
  """Require finite, strict decrease of the retained outer response metric."""

  return bool(
    len(metrics) >= 2
    and all(
      isfinite(before)
      and isfinite(after)
      and before >= 0.0
      and after >= 0.0
      and after < before
      for before, after in zip(metrics, metrics[1:])
    )
  )
####


def _strict_componentwise_residual_vector_descent(
  vectors: tuple[tuple[float, ...], ...],
) -> bool:
  """Require no channel worsening and one active-channel decrease per step.

  Channels already at or below one tolerance unit may remain unchanged while
  an open equation is corrected.  An open channel may not worsen, and every
  adjacent pair must contain at least one strict decrease.  This is stronger
  than checking only the maximum component, which can hide a worsening
  momentum or entropy channel behind improvement in another equation.
  """

  if len(vectors) < 2 or not vectors[0]:
    return False
  ####
  width = len(vectors[0])
  if any(
    len(vector) != width
    or any(not isfinite(value) or value < 0.0 for value in vector)
    for vector in vectors
  ):
    return False
  ####
  numerical_tolerance = 1.0e-12
  for before, after in zip(vectors, vectors[1:]):
    nonincreasing = all(
      next_value
      <= current_value + numerical_tolerance * max(1.0, abs(current_value))
      for current_value, next_value in zip(before, after, strict=True)
    )
    strict = any(
      next_value
      < current_value - numerical_tolerance * max(1.0, abs(current_value))
      for current_value, next_value in zip(before, after, strict=True)
    )
    if not nonincreasing or not strict:
      return False
    ####
  ####
  return True
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration:
  """One downstream-response and solver-owned global boundary step."""

  iteration_index: int
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult
  downstream_feedback: MocReflectedDomainGlobalCoupledDownstreamFeedbackRun | None
  proposal: (
    MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal | None
  )
  frontier_request: MocReflectedDomainGlobalFrontierReconciliationRequest | None
  base_target: MocPhysicalFieldEulerBoundaryPressureTarget | None
  boundary_condition: MocReflectedDomainGlobalFrontierBoundaryConditionResult | None
  next_closure: MocReflectedDomainGlobalPhysicalClosureResult | None
  frame_negotiation: MocReflectedDomainGlobalBoundaryFrameNegotiationResult | None = None
  frame_extension: MocReflectedDomainGlobalBoundaryFrameExtensionResult | None = None
  downstream_response_verified: bool = False
  source_lineage_verified: bool = False
  base_target_lineage_verified: bool = False
  target_lineage_verified: bool = False
  target_composition_verified: bool = False
  fresh_global_solve_attempted: bool = False
  fresh_global_solve_verified: bool = False
  target_consumption_verified: bool = False
  target_coverage_verified: bool = False
  target_match_verified: bool = False
  target_residuals_finite_verified: bool = False
  open_target_mismatch_allowed: bool = False
  target_geometry_consumed: bool = False
  geometry_conditioning_verified: bool = False
  coordinate_residuals_verified: bool = False
  tangent_residuals_verified: bool = False
  pressure_residuals_verified: bool = False
  entropy_residual_verified: bool = False
  euler_residuals_verified: bool = False
  frame_negotiation_verified: bool = False
  frame_coverage_verified: bool = False
  frame_extension_required: bool = False
  frame_extension_verified: bool = False
  fidelity_isolation_verified: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if (
      isinstance(self.iteration_index, bool)
      or not isinstance(self.iteration_index, int)
      or self.iteration_index < 0
    ):
      raise ValueError('iteration_index must be a nonnegative integer')
    ####
    for name in ('source_closure',):
      if not isinstance(
        getattr(self, name),
        MocReflectedDomainGlobalPhysicalClosureResult,
      ):
        raise TypeError(
          f'{name} must be a '
          'MocReflectedDomainGlobalPhysicalClosureResult'
        )
      ####
    ####
    if self.downstream_feedback is not None and not isinstance(
      self.downstream_feedback,
      MocReflectedDomainGlobalCoupledDownstreamFeedbackRun,
    ):
      raise TypeError(
        'downstream_feedback must be a '
        'MocReflectedDomainGlobalCoupledDownstreamFeedbackRun or None'
      )
    ####
    if self.proposal is not None and not isinstance(
      self.proposal,
      MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal,
    ):
      raise TypeError(
        'proposal must be a typed global downstream feedback proposal or None'
      )
    ####
    if self.frontier_request is not None and not isinstance(
      self.frontier_request,
      MocReflectedDomainGlobalFrontierReconciliationRequest,
    ):
      raise TypeError('frontier_request must be a typed frontier request or None')
    ####
    for name in ('base_target',):
      if getattr(self, name) is not None and not isinstance(
        getattr(self, name),
        MocPhysicalFieldEulerBoundaryPressureTarget,
      ):
        raise TypeError(f'{name} must be a typed pressure target or None')
      ####
    ####
    if self.boundary_condition is not None and not isinstance(
      self.boundary_condition,
      MocReflectedDomainGlobalFrontierBoundaryConditionResult,
    ):
      raise TypeError(
        'boundary_condition must be a typed boundary-condition result or None'
      )
    ####
    if self.next_closure is not None and not isinstance(
      self.next_closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('next_closure must be a typed physical closure or None')
    ####
    if self.frame_negotiation is not None and not isinstance(
      self.frame_negotiation,
      MocReflectedDomainGlobalBoundaryFrameNegotiationResult,
    ):
      raise TypeError(
        'frame_negotiation must be a typed boundary-frame result or None'
      )
    ####
    if self.frame_extension is not None and not isinstance(
      self.frame_extension,
      MocReflectedDomainGlobalBoundaryFrameExtensionResult,
    ):
      raise TypeError(
        'frame_extension must be a typed boundary-frame extension result or None'
      )
    ####
    for name in (
      'downstream_response_verified',
      'source_lineage_verified',
      'base_target_lineage_verified',
      'target_lineage_verified',
      'target_composition_verified',
      'fresh_global_solve_attempted',
      'fresh_global_solve_verified',
      'target_consumption_verified',
      'target_coverage_verified',
      'target_match_verified',
      'target_residuals_finite_verified',
      'open_target_mismatch_allowed',
      'target_geometry_consumed',
      'geometry_conditioning_verified',
      'coordinate_residuals_verified',
      'tangent_residuals_verified',
      'pressure_residuals_verified',
      'entropy_residual_verified',
      'euler_residuals_verified',
      'frame_negotiation_verified',
      'frame_coverage_verified',
      'frame_extension_required',
      'frame_extension_verified',
      'fidelity_isolation_verified',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def downstream_normalized_overlap_residual(self) -> float | None:
    """Return this step's latest dimensionless overlap residual metric."""

    return _latest_downstream_normalized_overlap_residual(
      self.downstream_feedback
    )
  ####

  @property
  def downstream_normalized_coupled_state_residual(self) -> float | None:
    """Return this step's complete retained coupled-state metric."""

    return _latest_downstream_normalized_coupled_state_residual(
      self.downstream_feedback
    )
  ####

  @property
  def research_step_verified(self) -> bool:
    """Whether this step reached every local research-only evidence gate."""

    strict_target_match = bool(
      self.downstream_response_verified
      and self.source_lineage_verified
      and self.base_target_lineage_verified
      and self.target_lineage_verified
      and self.target_composition_verified
      and self.fresh_global_solve_verified
      and self.target_consumption_verified
      and self.target_coverage_verified
      and self.target_match_verified
      and self.geometry_conditioning_verified
      and self.coordinate_residuals_verified
      and self.tangent_residuals_verified
      and self.pressure_residuals_verified
      and self.entropy_residual_verified
      and self.euler_residuals_verified
      and self.frame_negotiation_verified
      and self.frame_coverage_verified
      and self.frame_extension_verified
      and self.fidelity_isolation_verified
      and self.boundary_condition is not None
      and self.boundary_condition.converged_research_resolve
      and self.next_closure is not None
      and self.next_closure.physical_closure_verified
    )
    open_target_mismatch = bool(
      self.downstream_response_verified
      and self.source_lineage_verified
      and self.base_target_lineage_verified
      and self.target_lineage_verified
      and self.target_composition_verified
      and self.fresh_global_solve_verified
      and self.target_consumption_verified
      and self.target_coverage_verified
      and self.target_residuals_finite_verified
      and not self.target_match_verified
      and not self.tangent_residuals_verified
      and self.geometry_conditioning_verified
      and self.coordinate_residuals_verified
      and self.pressure_residuals_verified
      and self.entropy_residual_verified
      and self.euler_residuals_verified
      and self.frame_negotiation_verified
      and self.frame_coverage_verified
      and self.frame_extension_verified
      and self.fidelity_isolation_verified
      and self.open_target_mismatch_allowed
      and self.boundary_condition is not None
      and self.boundary_condition.status
      is MocReflectedDomainGlobalFrontierBoundaryConditionStatus.TARGET_MISMATCH
      and self.next_closure is not None
      and self.next_closure.physical_closure_verified
    )
    return bool(strict_target_match or open_target_mismatch)
  ####

  @property
  def open_target_mismatch_research_step_verified(self) -> bool:
    """Whether this step uses the explicit covered-open-target research path."""

    return bool(
      self.open_target_mismatch_allowed
      and not self.target_match_verified
      and self.boundary_condition is not None
      and self.boundary_condition.status
      is MocReflectedDomainGlobalFrontierBoundaryConditionStatus.TARGET_MISMATCH
      and self.research_step_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'iteration_index': self.iteration_index,
      'research_step_verified': self.research_step_verified,
      'downstream_normalized_overlap_residual': (
        self.downstream_normalized_overlap_residual
      ),
      'downstream_normalized_coupled_state_residual': (
        self.downstream_normalized_coupled_state_residual
      ),
      'downstream_response_verified': self.downstream_response_verified,
      'source_lineage_verified': self.source_lineage_verified,
      'base_target_lineage_verified': self.base_target_lineage_verified,
      'target_lineage_verified': self.target_lineage_verified,
      'target_composition_verified': self.target_composition_verified,
      'fresh_global_solve_attempted': self.fresh_global_solve_attempted,
      'fresh_global_solve_verified': self.fresh_global_solve_verified,
      'target_consumption_verified': self.target_consumption_verified,
      'target_coverage_verified': self.target_coverage_verified,
      'target_match_verified': self.target_match_verified,
      'target_residuals_finite_verified': self.target_residuals_finite_verified,
      'open_target_mismatch_allowed': self.open_target_mismatch_allowed,
      'open_target_mismatch_research_step_verified': (
        self.open_target_mismatch_research_step_verified
      ),
      'target_geometry_consumed': self.target_geometry_consumed,
      'geometry_conditioning_verified': self.geometry_conditioning_verified,
      'coordinate_residuals_verified': self.coordinate_residuals_verified,
      'tangent_residuals_verified': self.tangent_residuals_verified,
      'pressure_residuals_verified': self.pressure_residuals_verified,
      'entropy_residual_verified': self.entropy_residual_verified,
      'euler_residuals_verified': self.euler_residuals_verified,
      'frame_negotiation_verified': self.frame_negotiation_verified,
      'frame_coverage_verified': self.frame_coverage_verified,
      'frame_extension_required': self.frame_extension_required,
      'frame_extension_verified': self.frame_extension_verified,
      'fidelity_isolation_verified': self.fidelity_isolation_verified,
      'source_closure_fingerprint': (
        moc_reflected_domain_global_physical_closure_fingerprint(
          self.source_closure
        )
      ),
      'base_target': (
        None if self.base_target is None else self.base_target.as_report()
      ),
      'frontier_request': (
        None
        if self.frontier_request is None
        else self.frontier_request.as_report()
      ),
      'downstream_feedback': (
        None
        if self.downstream_feedback is None
        else self.downstream_feedback.as_report()
      ),
      'proposal': (
        None if self.proposal is None else self.proposal.as_report()
      ),
      'boundary_condition': (
        None
        if self.boundary_condition is None
        else self.boundary_condition.as_report()
      ),
      'frame_negotiation': (
        None
        if self.frame_negotiation is None
        else self.frame_negotiation.as_report()
      ),
      'frame_extension': (
        None
        if self.frame_extension is None
        else self.frame_extension.as_report()
      ),
      'next_closure': (
        None if self.next_closure is None else self.next_closure.as_report()
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackRun:
  """Research-only outer feedback evidence with production gates closed."""

  source_closure: MocReflectedDomainGlobalPhysicalClosureResult
  final_closure: MocReflectedDomainGlobalPhysicalClosureResult
  requested_iterations: int
  iterations: tuple[
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration, ...
  ]
  status: MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
  configuration: dict[str, Any]
  configuration_fingerprint: str
  downstream_response_verified: bool = False
  source_lineage_verified: bool = False
  base_target_lineage_verified: bool = False
  target_lineage_verified: bool = False
  target_composition_verified: bool = False
  fresh_global_solve_attempted: bool = False
  fresh_global_solve_verified: bool = False
  target_consumption_verified: bool = False
  target_coverage_verified: bool = False
  target_match_verified: bool = False
  target_residuals_finite_verified: bool = False
  open_target_mismatch_allowed: bool = False
  target_geometry_consumed: bool = False
  geometry_conditioning_verified: bool = False
  coordinate_residuals_verified: bool = False
  tangent_residuals_verified: bool = False
  pressure_residuals_verified: bool = False
  entropy_residual_verified: bool = False
  euler_residuals_verified: bool = False
  frame_negotiation_verified: bool = False
  frame_coverage_verified: bool = False
  frame_extension_required: bool = False
  frame_extension_verified: bool = False
  fidelity_isolation_verified: bool = False
  global_coupling_verified: bool = False
  downstream_boundary_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  terminal_fixed_point_required: bool = False
  terminal_fixed_point_audit: (
    'MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointAudit'
    | None
  ) = None
  terminal_global_fixed_point_required: bool = False
  terminal_global_downstream_recheck_required: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    for name in ('source_closure', 'final_closure'):
      if not isinstance(
        getattr(self, name),
        MocReflectedDomainGlobalPhysicalClosureResult,
      ):
        raise TypeError(
          f'{name} must be a '
          'MocReflectedDomainGlobalPhysicalClosureResult'
        )
      ####
    ####
    if (
      isinstance(self.requested_iterations, bool)
      or not isinstance(self.requested_iterations, int)
      or self.requested_iterations < 1
    ):
      raise ValueError('requested_iterations must be a positive integer')
    ####
    iterations = tuple(self.iterations)
    if any(
      not isinstance(
        iteration,
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration,
      )
      for iteration in iterations
    ):
      raise TypeError('iterations must contain typed boundary feedback steps')
    ####
    if len(iterations) > self.requested_iterations:
      raise ValueError('iterations cannot exceed requested_iterations')
    ####
    if tuple(item.iteration_index for item in iterations) != tuple(
      range(len(iterations))
    ):
      raise ValueError('iterations must have contiguous zero-based indices')
    ####
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus,
    ):
      raise TypeError('status must be a typed boundary feedback status')
    ####
    for name in (
      'downstream_response_verified',
      'source_lineage_verified',
      'base_target_lineage_verified',
      'target_lineage_verified',
      'target_composition_verified',
      'fresh_global_solve_attempted',
      'fresh_global_solve_verified',
      'target_consumption_verified',
      'target_coverage_verified',
      'target_match_verified',
      'target_residuals_finite_verified',
      'open_target_mismatch_allowed',
      'target_geometry_consumed',
      'geometry_conditioning_verified',
      'coordinate_residuals_verified',
      'tangent_residuals_verified',
      'pressure_residuals_verified',
      'entropy_residual_verified',
      'euler_residuals_verified',
      'frame_negotiation_verified',
      'frame_coverage_verified',
      'frame_extension_required',
      'frame_extension_verified',
      'fidelity_isolation_verified',
      'global_coupling_verified',
      'downstream_boundary_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
      'terminal_fixed_point_required',
      'terminal_global_fixed_point_required',
      'terminal_global_downstream_recheck_required',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.terminal_fixed_point_audit is not None and not isinstance(
      self.terminal_fixed_point_audit,
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointAudit,
    ):
      raise TypeError(
        'terminal_fixed_point_audit must be a typed terminal fixed-point '
        'audit or None'
      )
    ####
    if self.global_coupling_verified or self.downstream_boundary_closure_verified:
      raise ValueError(
        'bounded boundary feedback cannot claim canonical global closure'
      )
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError(
        'bounded boundary feedback must remain blocked from production'
      )
    ####
    object.__setattr__(self, 'iterations', iterations)
    object.__setattr__(self, 'configuration', dict(self.configuration))
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def outer_feedback_completed(self) -> bool:
    """Whether every requested step reached the bounded outer contract."""

    return bool(
      self.status
      is MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
      .COMPLETED_RESEARCH_BOUNDARY_FEEDBACK
      and len(self.iterations) == self.requested_iterations
      and self.downstream_response_verified
      and self.source_lineage_verified
      and self.base_target_lineage_verified
      and self.target_lineage_verified
      and self.target_composition_verified
      and self.fresh_global_solve_verified
      and self.target_consumption_verified
      and self.target_coverage_verified
      and self.target_residuals_finite_verified
      and self.target_handoff_verified
      and self.geometry_conditioning_verified
      and self.coordinate_residuals_verified
      and self.tangent_handoff_verified
      and self.pressure_residuals_verified
      and self.entropy_residual_verified
      and self.euler_residuals_verified
      and self.frame_negotiation_verified
      and self.frame_coverage_verified
      and self.frame_extension_verified
      and self.fidelity_isolation_verified
      and all(item.research_step_verified for item in self.iterations)
      and (
        not self.response_residual_descent_required
        or self.response_residual_descent_verified
      )
      and (
        not self.complete_state_residual_descent_required
        or self.complete_state_residual_descent_verified
      )
      and (
        not self.complete_state_channelwise_residual_descent_required
        or self.complete_state_channelwise_residual_descent_verified
      )
    )
  ####

  @property
  def open_target_mismatch_accepted(self) -> bool:
    """Whether a covered target mismatch was explicitly retained as research."""

    return bool(
      self.open_target_mismatch_allowed
      and len(self.iterations) == self.requested_iterations
      and any(
        item.open_target_mismatch_research_step_verified
        for item in self.iterations
      )
      and all(
        item.research_step_verified
        and (
          item.target_match_verified
          or item.open_target_mismatch_research_step_verified
        )
        for item in self.iterations
      )
    )
  ####

  @property
  def target_handoff_verified(self) -> bool:
    """Whether every target was matched or explicitly accepted as open."""

    return bool(self.target_match_verified or self.open_target_mismatch_accepted)
  ####

  @property
  def tangent_handoff_verified(self) -> bool:
    """Whether tangent matching passed or the open tangent was explicitly kept."""

    return bool(
      self.tangent_residuals_verified or self.open_target_mismatch_accepted
    )
  ####

  @property
  def terminal_fixed_point_verified(self) -> bool:
    """Whether the optional strict terminal response gate is satisfied."""

    return bool(
      not self.terminal_fixed_point_required
      or (
        self.terminal_fixed_point_audit is not None
        and self.terminal_fixed_point_audit.terminal_fixed_point_verified
      )
    )
  ####

  @property
  def terminal_global_fixed_point_verified(self) -> bool:
    """Whether the optional strict terminal global re-solve gate passed."""

    return bool(
      not self.terminal_global_fixed_point_required
      or (
        self.terminal_fixed_point_audit is not None
        and self.terminal_fixed_point_audit.terminal_global_fixed_point_verified
      )
    )
  ####

  @property
  def terminal_global_downstream_recheck_verified(self) -> bool:
    """Whether the optional downstream recheck after the global solve passed."""

    return bool(
      not self.terminal_global_downstream_recheck_required
      or (
        self.terminal_fixed_point_audit is not None
        and self.terminal_fixed_point_audit
        .terminal_global_downstream_recheck_verified
      )
    )
  ####

  @property
  def research_feedback_completed(self) -> bool:
    """Whether the bounded contract, including any strict terminal gate, passed."""

    return bool(
      self.outer_feedback_completed
      and self.terminal_fixed_point_verified
      and self.terminal_global_fixed_point_verified
      and self.terminal_global_downstream_recheck_verified
    )
  ####

  @property
  def response_residual_descent_required(self) -> bool:
    """Whether this run requested strict outer-response descent evidence."""

    return bool(self.configuration.get('response_residual_descent_required', False))
  ####

  @property
  def downstream_normalized_overlap_residuals(self) -> tuple[float, ...]:
    """Return one dimensionless overlap metric for each retained outer step."""

    return tuple(
      metric
      for item in self.iterations
      for metric in (item.downstream_normalized_overlap_residual,)
      if metric is not None
    )
  ####

  @property
  def response_residual_descent_verified(self) -> bool:
    """Whether every retained outer response strictly improves the metric."""

    return _strict_response_residual_descent(
      self.downstream_normalized_overlap_residuals
    )
  ####

  @property
  def complete_state_residual_descent_required(self) -> bool:
    """Whether this run requested complete-state residual descent evidence."""

    return bool(
      self.configuration.get('complete_state_residual_descent_required', False)
    )
  ####

  @property
  def physical_centerline_boundary_equation_requested(self) -> bool:
    """Whether run-level vectors use the audited physical centerline slot."""

    return bool(
      self.configuration.get(
        'physical_centerline_boundary_equation_requested',
        False,
      )
    )
  ####

  @property
  def downstream_normalized_coupled_state_residuals(self) -> tuple[float, ...]:
    """Return one complete coupled-state metric for each retained step."""

    return tuple(
      metric
      for item in self.iterations
      for metric in (
        _latest_downstream_normalized_coupled_state_residual(
          item.downstream_feedback,
          use_physical_centerline_boundary_equation=(
            self.physical_centerline_boundary_equation_requested
          ),
        ),
      )
      if metric is not None
    )
  ####

  @property
  def complete_state_residual_descent_verified(self) -> bool:
    """Whether every retained complete-state metric strictly improves."""

    return _strict_response_residual_descent(
      self.downstream_normalized_coupled_state_residuals
    )
  ####

  @property
  def complete_state_channelwise_residual_descent_required(self) -> bool:
    """Whether this run requested component-wise state-vector descent."""

    return bool(
      self.configuration.get(
        'complete_state_channelwise_residual_descent_required',
        False,
      )
    )
  ####

  @property
  def downstream_normalized_coupled_state_residual_vectors(
    self,
  ) -> tuple[tuple[float, ...], ...]:
    """Return one exact ten-channel vector for each retained outer step."""

    return tuple(
      vector
      for item in self.iterations
      for vector in (
        _latest_downstream_normalized_coupled_state_vector(
          item.downstream_feedback,
          use_physical_centerline_boundary_equation=(
            self.physical_centerline_boundary_equation_requested
          ),
        ),
      )
      if vector is not None
    )
  ####

  @property
  def complete_state_channelwise_residual_descent_verified(self) -> bool:
    """Whether no retained coupled-state channel worsens between steps."""

    return _strict_componentwise_residual_vector_descent(
      self.downstream_normalized_coupled_state_residual_vectors
    )
  ####

  @property
  def converged(self) -> bool:
    """Alias for bounded research completion, never canonical closure."""

    return self.research_feedback_completed
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_COUPLED_BOUNDARY_CONDITION_FEEDBACK_OPERATOR_ID
      ),
      'status': self.status.value,
      'research_feedback_completed': self.research_feedback_completed,
      'converged': self.converged,
      'requested_iterations': self.requested_iterations,
      'iteration_count': len(self.iterations),
      'source_closure_fingerprint': (
        moc_reflected_domain_global_physical_closure_fingerprint(
          self.source_closure
        )
      ),
      'final_closure_fingerprint': (
        moc_reflected_domain_global_physical_closure_fingerprint(
          self.final_closure
        )
      ),
      'downstream_response_verified': self.downstream_response_verified,
      'source_lineage_verified': self.source_lineage_verified,
      'base_target_lineage_verified': self.base_target_lineage_verified,
      'target_lineage_verified': self.target_lineage_verified,
      'target_composition_verified': self.target_composition_verified,
      'fresh_global_solve_attempted': self.fresh_global_solve_attempted,
      'fresh_global_solve_verified': self.fresh_global_solve_verified,
      'target_consumption_verified': self.target_consumption_verified,
      'target_coverage_verified': self.target_coverage_verified,
      'target_match_verified': self.target_match_verified,
      'target_residuals_finite_verified': self.target_residuals_finite_verified,
      'open_target_mismatch_allowed': self.open_target_mismatch_allowed,
      'open_target_mismatch_accepted': self.open_target_mismatch_accepted,
      'target_handoff_verified': self.target_handoff_verified,
      'tangent_handoff_verified': self.tangent_handoff_verified,
      'target_geometry_consumed': self.target_geometry_consumed,
      'geometry_conditioning_verified': self.geometry_conditioning_verified,
      'coordinate_residuals_verified': self.coordinate_residuals_verified,
      'tangent_residuals_verified': self.tangent_residuals_verified,
      'pressure_residuals_verified': self.pressure_residuals_verified,
      'entropy_residual_verified': self.entropy_residual_verified,
      'euler_residuals_verified': self.euler_residuals_verified,
      'frame_negotiation_verified': self.frame_negotiation_verified,
      'frame_coverage_verified': self.frame_coverage_verified,
      'frame_extension_required': self.frame_extension_required,
      'frame_extension_verified': self.frame_extension_verified,
      'fidelity_isolation_verified': self.fidelity_isolation_verified,
      'global_coupling_verified': self.global_coupling_verified,
      'downstream_boundary_closure_verified': (
        self.downstream_boundary_closure_verified
      ),
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'outer_feedback_completed': self.outer_feedback_completed,
      'response_residual_descent_required': (
        self.response_residual_descent_required
      ),
      'response_residual_descent_verified': (
        self.response_residual_descent_verified
      ),
      'downstream_normalized_overlap_residuals': (
        self.downstream_normalized_overlap_residuals
      ),
      'complete_state_residual_descent_required': (
        self.complete_state_residual_descent_required
      ),
      'complete_state_residual_descent_verified': (
        self.complete_state_residual_descent_verified
      ),
      'downstream_normalized_coupled_state_residuals': (
        self.downstream_normalized_coupled_state_residuals
      ),
      'complete_state_channelwise_residual_descent_required': (
        self.complete_state_channelwise_residual_descent_required
      ),
      'complete_state_channelwise_residual_descent_verified': (
        self.complete_state_channelwise_residual_descent_verified
      ),
      'downstream_normalized_coupled_state_residual_vectors': (
        self.downstream_normalized_coupled_state_residual_vectors
      ),
      'terminal_fixed_point_required': self.terminal_fixed_point_required,
      'terminal_fixed_point_verified': self.terminal_fixed_point_verified,
      'terminal_global_fixed_point_required': (
        self.terminal_global_fixed_point_required
      ),
      'terminal_global_fixed_point_verified': (
        self.terminal_global_fixed_point_verified
      ),
      'terminal_global_downstream_recheck_required': (
        self.terminal_global_downstream_recheck_required
      ),
      'terminal_global_downstream_recheck_verified': (
        self.terminal_global_downstream_recheck_verified
      ),
      'terminal_fixed_point_audit': (
        None
        if self.terminal_fixed_point_audit is None
        else self.terminal_fixed_point_audit.as_report()
      ),
      'configuration': self.configuration,
      'configuration_fingerprint': self.configuration_fingerprint,
      'iterations': tuple(item.as_report() for item in self.iterations),
      'final_closure': self.final_closure.as_report(),
      'message': self.message,
    }
  ####
####


def _run_result(
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult,
  final_closure: MocReflectedDomainGlobalPhysicalClosureResult,
  requested_iterations: int,
  iterations: tuple[
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration, ...
  ],
  status: MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus,
  configuration: Mapping[str, Any],
  message: str,
  *,
  terminal_fixed_point_required: bool = False,
  terminal_global_fixed_point_required: bool = False,
  terminal_global_downstream_recheck_required: bool = False,
  terminal_fixed_point_audit: (
    'MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointAudit'
    | None
  ) = None,
) -> MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackRun:
  def all_steps(name: str) -> bool:
    return bool(iterations) and all(getattr(item, name) for item in iterations)
  ####
  return MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackRun(
    source_closure=source_closure,
    final_closure=final_closure,
    requested_iterations=requested_iterations,
    iterations=iterations,
    status=status,
    configuration=dict(configuration),
    configuration_fingerprint=_configuration_fingerprint(configuration),
    downstream_response_verified=all_steps('downstream_response_verified'),
    source_lineage_verified=all_steps('source_lineage_verified'),
    base_target_lineage_verified=all_steps('base_target_lineage_verified'),
    target_lineage_verified=all_steps('target_lineage_verified'),
    target_composition_verified=all_steps('target_composition_verified'),
    fresh_global_solve_attempted=all_steps('fresh_global_solve_attempted'),
    fresh_global_solve_verified=all_steps('fresh_global_solve_verified'),
    target_consumption_verified=all_steps('target_consumption_verified'),
    target_coverage_verified=all_steps('target_coverage_verified'),
    target_match_verified=all_steps('target_match_verified'),
    target_residuals_finite_verified=all_steps(
      'target_residuals_finite_verified'
    ),
    open_target_mismatch_allowed=bool(
      configuration.get('open_target_mismatch_allowed', False)
    ),
    target_geometry_consumed=all_steps('target_geometry_consumed'),
    geometry_conditioning_verified=all_steps('geometry_conditioning_verified'),
    coordinate_residuals_verified=all_steps('coordinate_residuals_verified'),
    tangent_residuals_verified=all_steps('tangent_residuals_verified'),
    pressure_residuals_verified=all_steps('pressure_residuals_verified'),
    entropy_residual_verified=all_steps('entropy_residual_verified'),
    euler_residuals_verified=all_steps('euler_residuals_verified'),
    frame_negotiation_verified=all_steps('frame_negotiation_verified'),
    frame_coverage_verified=all_steps('frame_coverage_verified'),
    frame_extension_required=any(
      item.frame_extension_required for item in iterations
    ),
    frame_extension_verified=all_steps('frame_extension_verified'),
    fidelity_isolation_verified=all_steps('fidelity_isolation_verified'),
    terminal_fixed_point_required=terminal_fixed_point_required,
    terminal_global_fixed_point_required=terminal_global_fixed_point_required,
    terminal_global_downstream_recheck_required=(
      terminal_global_downstream_recheck_required
    ),
    terminal_fixed_point_audit=terminal_fixed_point_audit,
    message=message,
  )
####


class MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus(
  str, Enum
):
  """Outcome of re-measuring the final outer-feedback closure."""

  COMPLETED_RESEARCH_TERMINAL_FIXED_POINT = (
    'completed-research-global-coupled-boundary-condition-terminal-fixed-point'
  )
  INVALID_INPUT = 'invalid_input'
  TERMINAL_FEEDBACK_FAILURE = (
    'global-coupled-boundary-condition-terminal-feedback-failure'
  )
  TERMINAL_RESPONSE_FAILURE = (
    'global-coupled-boundary-condition-terminal-response-failure'
  )
  TERMINAL_GLOBAL_RESOLVE_FAILURE = (
    'global-coupled-boundary-condition-terminal-global-resolve-failure'
  )
  FIDELITY_FAILURE = (
    'global-coupled-boundary-condition-terminal-fidelity-failure'
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointAudit:
  """Research-only evidence that the final closure has a bounded response.

  The audit deliberately measures the final global closure again against a
  fresh downstream field.  Passing this contract means only that the retained
  research response is inside declared overlap tolerances; it never means the
  upstream/global solver has achieved canonical mixed-regime closure.
  """

  feedback_run: MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackRun
  terminal_feedback: MocReflectedDomainGlobalCoupledDownstreamFeedbackRun | None
  status: (
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
  )
  configuration: dict[str, Any]
  configuration_fingerprint: str
  final_closure_fingerprint: str
  terminal_closure_fingerprint: str | None = None
  terminal_configuration_verified: bool = False
  terminal_closure_lineage_verified: bool = False
  terminal_feedback_verified: bool = False
  terminal_response_verified: bool = False
  terminal_response_lineage_verified: bool = False
  terminal_response_channels_finite: bool = False
  terminal_response_coverage_verified: bool = False
  terminal_response_residuals_verified: bool = False
  terminal_proposal_verified: bool = False
  terminal_offset_tolerances_verified: bool = False
  terminal_global_resolve_required: bool = False
  terminal_global_resolve: (
    MocReflectedDomainGlobalFrontierBoundaryConditionResult | None
  ) = None
  terminal_global_frame_negotiation: (
    MocReflectedDomainGlobalBoundaryFrameNegotiationResult | None
  ) = None
  terminal_global_frame_extension: (
    MocReflectedDomainGlobalBoundaryFrameExtensionResult | None
  ) = None
  terminal_global_frame_extension_required: bool = False
  terminal_global_frame_extension_verified: bool = False
  terminal_global_configuration_verified: bool = False
  terminal_global_lineage_verified: bool = False
  terminal_global_target_consumption_verified: bool = False
  terminal_global_target_coverage_verified: bool = False
  terminal_global_target_match_verified: bool = False
  terminal_global_fidelity_isolation_verified: bool = False
  terminal_global_resolve_verified: bool = False
  terminal_global_downstream_recheck_required: bool = False
  terminal_global_downstream_recheck: (
    MocReflectedDomainGlobalCoupledDownstreamFeedbackRun | None
  ) = None
  terminal_global_downstream_recheck_configuration_verified: bool = False
  terminal_global_downstream_recheck_lineage_verified: bool = False
  terminal_global_downstream_recheck_response_verified: bool = False
  terminal_global_downstream_recheck_offset_tolerances_verified: bool = False
  terminal_global_downstream_recheck_fidelity_isolation_verified: bool = False
  fidelity_isolation_verified: bool = False
  maximum_coordinate_offset_m: float | None = None
  maximum_tangent_offset_rad: float | None = None
  maximum_pressure_offset_Pa: float | None = None
  maximum_normal_velocity_offset_m_s: float | None = None
  coordinate_offset_tolerance_m: float = 1.0e-3
  tangent_offset_tolerance_rad: float = 5.0e-2
  pressure_offset_tolerance_Pa: float = 2.0e4
  normal_velocity_offset_tolerance_m_s: float = 2.0e2
  global_coupling_verified: bool = False
  downstream_boundary_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.feedback_run,
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackRun,
    ):
      raise TypeError(
        'feedback_run must be a '
        'MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackRun'
      )
    ####
    if self.terminal_feedback is not None and not isinstance(
      self.terminal_feedback,
      MocReflectedDomainGlobalCoupledDownstreamFeedbackRun,
    ):
      raise TypeError(
        'terminal_feedback must be a '
        'MocReflectedDomainGlobalCoupledDownstreamFeedbackRun or None'
      )
    ####
    if self.terminal_global_resolve is not None and not isinstance(
      self.terminal_global_resolve,
      MocReflectedDomainGlobalFrontierBoundaryConditionResult,
    ):
      raise TypeError(
        'terminal_global_resolve must be a typed boundary-condition result '
        'or None'
      )
    ####
    if self.terminal_global_downstream_recheck is not None and not isinstance(
      self.terminal_global_downstream_recheck,
      MocReflectedDomainGlobalCoupledDownstreamFeedbackRun,
    ):
      raise TypeError(
        'terminal_global_downstream_recheck must be a typed downstream '
        'feedback run or None'
      )
    ####
    if (
      self.terminal_global_frame_negotiation is not None
      and not isinstance(
        self.terminal_global_frame_negotiation,
        MocReflectedDomainGlobalBoundaryFrameNegotiationResult,
      )
    ):
      raise TypeError(
        'terminal_global_frame_negotiation must be a typed frame negotiation '
        'result or None'
      )
    ####
    if (
      self.terminal_global_frame_extension is not None
      and not isinstance(
        self.terminal_global_frame_extension,
        MocReflectedDomainGlobalBoundaryFrameExtensionResult,
      )
    ):
      raise TypeError(
        'terminal_global_frame_extension must be a typed frame extension '
        'result or None'
      )
    ####
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus,
    ):
      raise TypeError('status must be a typed terminal fixed-point status')
    ####
    final_fingerprint = str(self.final_closure_fingerprint)
    if not final_fingerprint:
      raise ValueError('final_closure_fingerprint must be non-empty')
    ####
    terminal_fingerprint = self.terminal_closure_fingerprint
    if terminal_fingerprint is not None:
      terminal_fingerprint = str(terminal_fingerprint)
      if not terminal_fingerprint:
        raise ValueError(
          'terminal_closure_fingerprint must be non-empty when supplied'
        )
      ####
    ####
    if len(self.configuration_fingerprint) != 64:
      raise ValueError('configuration_fingerprint must be a SHA-256 digest')
    ####
    for name in (
      'terminal_configuration_verified',
      'terminal_closure_lineage_verified',
      'terminal_feedback_verified',
      'terminal_response_verified',
      'terminal_response_lineage_verified',
      'terminal_response_channels_finite',
      'terminal_response_coverage_verified',
      'terminal_response_residuals_verified',
      'terminal_proposal_verified',
      'terminal_offset_tolerances_verified',
      'terminal_global_resolve_required',
      'terminal_global_frame_extension_required',
      'terminal_global_frame_extension_verified',
      'terminal_global_configuration_verified',
      'terminal_global_lineage_verified',
      'terminal_global_target_consumption_verified',
      'terminal_global_target_coverage_verified',
      'terminal_global_target_match_verified',
      'terminal_global_fidelity_isolation_verified',
      'terminal_global_resolve_verified',
      'terminal_global_downstream_recheck_required',
      'terminal_global_downstream_recheck_configuration_verified',
      'terminal_global_downstream_recheck_lineage_verified',
      'terminal_global_downstream_recheck_response_verified',
      'terminal_global_downstream_recheck_offset_tolerances_verified',
      'terminal_global_downstream_recheck_fidelity_isolation_verified',
      'fidelity_isolation_verified',
      'global_coupling_verified',
      'downstream_boundary_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    for name in (
      'coordinate_offset_tolerance_m',
      'tangent_offset_tolerance_rad',
      'pressure_offset_tolerance_Pa',
      'normal_velocity_offset_tolerance_m_s',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    for name in (
      'maximum_coordinate_offset_m',
      'maximum_tangent_offset_rad',
      'maximum_pressure_offset_Pa',
      'maximum_normal_velocity_offset_m_s',
    ):
      value = getattr(self, name)
      if value is not None:
        value = float(value)
        if not isfinite(value) or value < 0.0:
          raise ValueError(f'{name} must be finite and nonnegative when supplied')
        ####
        object.__setattr__(self, name, value)
      ####
    ####
    if self.global_coupling_verified or self.downstream_boundary_closure_verified:
      raise ValueError(
        'terminal fixed-point audit cannot claim canonical global closure'
      )
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError(
        'terminal fixed-point audit must remain blocked from production'
      )
    ####
    object.__setattr__(self, 'final_closure_fingerprint', final_fingerprint)
    object.__setattr__(self, 'terminal_closure_fingerprint', terminal_fingerprint)
    object.__setattr__(self, 'configuration', dict(self.configuration))
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def terminal_fixed_point_verified(self) -> bool:
    """Whether the final closure passed the declared research-only response gate."""

    return bool(
      self.status
      is MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
      .COMPLETED_RESEARCH_TERMINAL_FIXED_POINT
      and self.feedback_run.outer_feedback_completed
      and self.terminal_configuration_verified
      and self.terminal_closure_lineage_verified
      and self.terminal_feedback_verified
      and self.terminal_response_verified
      and self.terminal_response_lineage_verified
      and self.terminal_response_channels_finite
      and self.terminal_response_coverage_verified
      and self.terminal_response_residuals_verified
      and self.terminal_proposal_verified
      and self.terminal_offset_tolerances_verified
      and self.terminal_global_fixed_point_verified
      and self.fidelity_isolation_verified
    )
  ####

  @property
  def terminal_global_fixed_point_verified(self) -> bool:
    """Whether the terminal proposal was consumed by a fresh global solve."""

    return bool(
      not self.terminal_global_resolve_required
      or (
        self.terminal_global_resolve_verified
        and self.terminal_global_configuration_verified
        and self.terminal_global_lineage_verified
        and self.terminal_global_frame_extension_verified
        and self.terminal_global_target_consumption_verified
        and self.terminal_global_target_coverage_verified
        and self.terminal_global_target_match_verified
        and self.terminal_global_fidelity_isolation_verified
        and self.terminal_global_downstream_recheck_verified
      )
    )
  ####

  @property
  def converged(self) -> bool:
    """Alias for the research terminal response, never canonical closure."""

    return self.terminal_fixed_point_verified
  ####

  @property
  def terminal_global_downstream_recheck_verified(self) -> bool:
    """Whether the conditioned global field passed a fresh downstream run."""

    return bool(
      not self.terminal_global_downstream_recheck_required
      or (
        self.terminal_global_downstream_recheck is not None
        and self.terminal_global_downstream_recheck_configuration_verified
        and self.terminal_global_downstream_recheck_lineage_verified
        and self.terminal_global_downstream_recheck_response_verified
        and self.terminal_global_downstream_recheck_offset_tolerances_verified
        and self.terminal_global_downstream_recheck_fidelity_isolation_verified
      )
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_COUPLED_BOUNDARY_CONDITION_FEEDBACK_TERMINAL_FIXED_POINT_OPERATOR_ID
      ),
      'status': self.status.value,
      'terminal_fixed_point_verified': self.terminal_fixed_point_verified,
      'converged': self.converged,
      'feedback_run_configuration_fingerprint': (
        self.feedback_run.configuration_fingerprint
      ),
      'final_closure_fingerprint': self.final_closure_fingerprint,
      'terminal_closure_fingerprint': self.terminal_closure_fingerprint,
      'terminal_configuration_verified': self.terminal_configuration_verified,
      'terminal_closure_lineage_verified': self.terminal_closure_lineage_verified,
      'terminal_feedback_verified': self.terminal_feedback_verified,
      'terminal_response_verified': self.terminal_response_verified,
      'terminal_response_lineage_verified': self.terminal_response_lineage_verified,
      'terminal_response_channels_finite': self.terminal_response_channels_finite,
      'terminal_response_coverage_verified': self.terminal_response_coverage_verified,
      'terminal_response_residuals_verified': self.terminal_response_residuals_verified,
      'terminal_proposal_verified': self.terminal_proposal_verified,
      'terminal_offset_tolerances_verified': self.terminal_offset_tolerances_verified,
      'terminal_global_resolve_required': self.terminal_global_resolve_required,
      'terminal_global_fixed_point_verified': (
        self.terminal_global_fixed_point_verified
      ),
      'terminal_global_configuration_verified': (
        self.terminal_global_configuration_verified
      ),
      'terminal_global_lineage_verified': self.terminal_global_lineage_verified,
      'terminal_global_target_consumption_verified': (
        self.terminal_global_target_consumption_verified
      ),
      'terminal_global_target_coverage_verified': (
        self.terminal_global_target_coverage_verified
      ),
      'terminal_global_target_match_verified': (
        self.terminal_global_target_match_verified
      ),
      'terminal_global_fidelity_isolation_verified': (
        self.terminal_global_fidelity_isolation_verified
      ),
      'terminal_global_resolve_verified': self.terminal_global_resolve_verified,
      'terminal_global_downstream_recheck_required': (
        self.terminal_global_downstream_recheck_required
      ),
      'terminal_global_downstream_recheck_configuration_verified': (
        self.terminal_global_downstream_recheck_configuration_verified
      ),
      'terminal_global_downstream_recheck_lineage_verified': (
        self.terminal_global_downstream_recheck_lineage_verified
      ),
      'terminal_global_downstream_recheck_response_verified': (
        self.terminal_global_downstream_recheck_response_verified
      ),
      'terminal_global_downstream_recheck_offset_tolerances_verified': (
        self.terminal_global_downstream_recheck_offset_tolerances_verified
      ),
      'terminal_global_downstream_recheck_fidelity_isolation_verified': (
        self.terminal_global_downstream_recheck_fidelity_isolation_verified
      ),
      'terminal_global_downstream_recheck_verified': (
        self.terminal_global_downstream_recheck_verified
      ),
      'terminal_global_frame_extension_required': (
        self.terminal_global_frame_extension_required
      ),
      'terminal_global_frame_extension_verified': (
        self.terminal_global_frame_extension_verified
      ),
      'terminal_global_frame_negotiation': (
        None
        if self.terminal_global_frame_negotiation is None
        else self.terminal_global_frame_negotiation.as_report()
      ),
      'terminal_global_frame_extension': (
        None
        if self.terminal_global_frame_extension is None
        else self.terminal_global_frame_extension.as_report()
      ),
      'terminal_global_resolve': (
        None
        if self.terminal_global_resolve is None
        else self.terminal_global_resolve.as_report()
      ),
      'terminal_global_downstream_recheck': (
        None
        if self.terminal_global_downstream_recheck is None
        else self.terminal_global_downstream_recheck.as_report()
      ),
      'fidelity_isolation_verified': self.fidelity_isolation_verified,
      'maximum_coordinate_offset_m': self.maximum_coordinate_offset_m,
      'maximum_tangent_offset_rad': self.maximum_tangent_offset_rad,
      'maximum_pressure_offset_Pa': self.maximum_pressure_offset_Pa,
      'maximum_normal_velocity_offset_m_s': (
        self.maximum_normal_velocity_offset_m_s
      ),
      'coordinate_offset_tolerance_m': self.coordinate_offset_tolerance_m,
      'tangent_offset_tolerance_rad': self.tangent_offset_tolerance_rad,
      'pressure_offset_tolerance_Pa': self.pressure_offset_tolerance_Pa,
      'normal_velocity_offset_tolerance_m_s': (
        self.normal_velocity_offset_tolerance_m_s
      ),
      'global_coupling_verified': self.global_coupling_verified,
      'downstream_boundary_closure_verified': (
        self.downstream_boundary_closure_verified
      ),
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'configuration': self.configuration,
      'configuration_fingerprint': self.configuration_fingerprint,
      'terminal_feedback': (
        None
        if self.terminal_feedback is None
        else self.terminal_feedback.as_report()
      ),
      'message': self.message,
    }
  ####
####


def run_reflected_domain_global_coupled_boundary_condition_feedback(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  reference_total_temperature_K: float,
  maximum_iterations: int = 1,
  downstream_feedback_iterations: int = 2,
  consumer_id: str = 'moc-global-coupled-boundary-condition-feedback-v1',
  downstream_options: Mapping[str, Any] | None = None,
  boundary_condition_options: Mapping[str, Any] | None = None,
  maximum_frame_extension_m: float = 0.5,
  require_response_residual_descent: bool = False,
  require_complete_state_residual_descent: bool = False,
  require_complete_state_channelwise_residual_descent: bool = False,
  allow_open_target_mismatch: bool = False,
  require_terminal_fixed_point: bool = False,
  require_terminal_global_fixed_point: bool = False,
  require_terminal_global_downstream_recheck: bool = False,
  use_physical_centerline_boundary_equation: bool = False,
) -> MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackRun:
  """Run bounded downstream/global feedback with exact pressure consumption.

  The downstream response is never passed directly as a geometry profile.  A
  fresh base target is materialized from the current solver-owned ambient
  boundary, the response is composed as a bounded pressure overlay, and the
  global boundary consumer owns the new geometry.  Any moving-frame coverage
  failure is retained as a typed stop.
  ``boundary_condition_options`` may opt into declared target-geometry
  consumption; the result records that mode separately from the downstream
  solver-owned ambient boundary.  When
  ``require_response_residual_descent`` is true, each fresh outer solve must
  strictly reduce the dimensionless maximum of the retained coordinate,
  tangent, pressure, and normal-velocity overlap residual channels; otherwise
  the run fails closed with a typed response-descent status.  This is a
  research-loop audit, not a replacement for the individual residual gates.
  When ``require_complete_state_residual_descent`` is true, the complete
  retained conservative/boundary/state vector must also strictly decrease;
  this includes the solver's declared entropy-transport loss tolerance and
  fails closed when a fresh coupled field cannot expose every channel.
  When ``require_complete_state_channelwise_residual_descent`` is true, every
  component of that retained vector must be nonincreasing between fresh
  global solves, with at least one strict improvement per step.  This is
  stronger than maximum-norm descent and is the admission policy intended for
  a future canonical coupled closure; it remains research-only here.
  When ``require_terminal_fixed_point`` is
  true, a fresh downstream response is automatically replayed against the
  final retained closure and the run is marked failed unless that terminal
  response passes the independent research tolerances.  This remains below
  canonical mixed-regime closure and production promotion.  When
  ``require_terminal_global_fixed_point`` is true, that fresh terminal
  response proposal is also consumed by one additional exact global
  boundary-conditioned solve; the run fails closed unless the proposal is
  lineage-bound, covered, consumed, and locally audited.  This is an
  executable research gate around the future canonical joint solver, not a
  canonical-closure claim.  When
  ``require_terminal_global_downstream_recheck`` is true, the conditioned
  global field is then passed through one fresh downstream response run and
  must satisfy the same declared response tolerances.  This closes the
  ``downstream -> global -> downstream`` admission loop while remaining
  research-only.
  When ``allow_open_target_mismatch`` is true, a covered target whose
  coordinate and pressure channels pass but whose tangent channel remains
  open may be retained as an explicit research handoff.  This option is
  intentionally opt-in: it never sets ``target_match_verified`` or opens
  chain promotion, and the default remains fail-closed on target mismatch.
  When ``use_physical_centerline_boundary_equation`` is true, complete-state
  residual metrics and vectors consume the independently audited material-wall
  face equation; the legacy cell-centered diagnostic remains the default.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if not isinstance(require_terminal_fixed_point, bool):
    raise ValueError('require_terminal_fixed_point must be a bool')
  ####
  if not isinstance(require_response_residual_descent, bool):
    raise ValueError('require_response_residual_descent must be a bool')
  ####
  if not isinstance(require_complete_state_residual_descent, bool):
    raise ValueError(
      'require_complete_state_residual_descent must be a bool'
    )
  ####
  if not isinstance(
    require_complete_state_channelwise_residual_descent,
    bool,
  ):
    raise ValueError(
      'require_complete_state_channelwise_residual_descent must be a bool'
    )
  ####
  if not isinstance(allow_open_target_mismatch, bool):
    raise ValueError('allow_open_target_mismatch must be a bool')
  ####
  if not isinstance(require_terminal_global_fixed_point, bool):
    raise ValueError('require_terminal_global_fixed_point must be a bool')
  ####
  if not isinstance(require_terminal_global_downstream_recheck, bool):
    raise ValueError(
      'require_terminal_global_downstream_recheck must be a bool'
    )
  ####
  if not isinstance(use_physical_centerline_boundary_equation, bool):
    raise ValueError('use_physical_centerline_boundary_equation must be a bool')
  ####
  if (
    isinstance(maximum_iterations, bool)
    or not isinstance(maximum_iterations, int)
    or maximum_iterations < 1
  ):
    raise ValueError('maximum_iterations must be a positive integer')
  ####
  if (
    isinstance(downstream_feedback_iterations, bool)
    or not isinstance(downstream_feedback_iterations, int)
    or downstream_feedback_iterations < 2
  ):
    raise ValueError('downstream_feedback_iterations must be at least two')
  ####
  try:
    reference_temperature = float(reference_total_temperature_K)
  except (TypeError, ValueError) as error:
    raise ValueError('reference_total_temperature_K must be numeric') from error
  ####
  if not isfinite(reference_temperature) or reference_temperature <= 0.0:
    raise ValueError(
      'reference_total_temperature_K must be finite and positive'
    )
  ####
  resolved_consumer_id = str(consumer_id)
  if not resolved_consumer_id:
    raise ValueError('consumer_id must be non-empty')
  ####
  try:
    resolved_maximum_frame_extension = float(maximum_frame_extension_m)
  except (TypeError, ValueError) as error:
    raise ValueError('maximum_frame_extension_m must be numeric') from error
  ####
  if (
    not isfinite(resolved_maximum_frame_extension)
    or resolved_maximum_frame_extension < 0.0
  ):
    raise ValueError(
      'maximum_frame_extension_m must be finite and nonnegative'
    )
  ####
  resolved_downstream_options = _options(
    downstream_options,
    'downstream_options',
    reserved=(
      'closure',
      'reference_total_temperature_K',
      'maximum_iterations',
      'maximum_frame_extension_m',
      'require_terminal_fixed_point',
      'require_terminal_global_fixed_point',
      'require_terminal_global_downstream_recheck',
    ),
  )
  resolved_boundary_options = _options(
    boundary_condition_options,
    'boundary_condition_options',
    reserved=('request', 'source_closure', 'base_target'),
  )
  consume_target_geometry = resolved_boundary_options.get(
    'consume_target_geometry',
    False,
  )
  if not isinstance(consume_target_geometry, bool):
    raise ValueError(
      'boundary_condition_options.consume_target_geometry must be a bool'
    )
  ####
  configuration: dict[str, Any] = {
    'source_closure_fingerprint': (
      moc_reflected_domain_global_physical_closure_fingerprint(closure)
    ),
    'reference_total_temperature_K': reference_temperature,
    'maximum_iterations': maximum_iterations,
    'downstream_feedback_iterations': downstream_feedback_iterations,
    'maximum_frame_extension_m': resolved_maximum_frame_extension,
    'response_residual_descent_required': require_response_residual_descent,
    'complete_state_residual_descent_required': (
      require_complete_state_residual_descent
    ),
    'complete_state_channelwise_residual_descent_required': (
      require_complete_state_channelwise_residual_descent
    ),
    'physical_centerline_boundary_equation_requested': (
      use_physical_centerline_boundary_equation
    ),
    'open_target_mismatch_allowed': allow_open_target_mismatch,
    'open_target_mismatch_policy': (
      'covered-coordinate-pressure-open-tangent-research-only-v1'
      if allow_open_target_mismatch
      else 'strict-target-match-required-v1'
    ),
    'consumer_id': resolved_consumer_id,
    'downstream_options': resolved_downstream_options,
    'boundary_condition_options': resolved_boundary_options,
    'feedback_policy': (
      'downstream-response-explicit-pressure-overlay-fresh-global-ambient-march-v1'
    ),
    'geometry_conditioning_policy': (
      'declared-target-geometry-consumed-by-global-source-march-v1'
      if consume_target_geometry
      else 'solver-owned-global-march-no-target-geometry-injection-v1'
    ),
    'solver_owned_handoff_refresh_policy': (
      'refresh-exact-physical-field-handoff-after-each-fresh-upstream-closure-v1'
    ),
    'terminal_fixed_point_required': (
      require_terminal_fixed_point
      or require_terminal_global_fixed_point
      or require_terminal_global_downstream_recheck
    ),
    'terminal_global_fixed_point_required': (
      require_terminal_global_fixed_point
      or require_terminal_global_downstream_recheck
    ),
    'terminal_global_downstream_recheck_required': (
      require_terminal_global_downstream_recheck
    ),
  }
  if not closure.converged or not closure.physical_closure_verified:
    return _run_result(
      closure,
      closure,
      maximum_iterations,
      (),
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus.INVALID_INPUT,
      configuration,
      'boundary-condition feedback requires a locally verified source closure',
      terminal_fixed_point_required=(
        require_terminal_fixed_point
        or require_terminal_global_fixed_point
        or require_terminal_global_downstream_recheck
      ),
      terminal_global_fixed_point_required=(
        require_terminal_global_fixed_point
        or require_terminal_global_downstream_recheck
      ),
      terminal_global_downstream_recheck_required=(
        require_terminal_global_downstream_recheck
      ),
    )
  ####
  current = closure
  iterations: list[
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration
  ] = []
  failure_status: (
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus | None
  ) = None
  failure_message: str | None = None
  for iteration_index in range(maximum_iterations):
    source_fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(
      current
    )
    downstream: MocReflectedDomainGlobalCoupledDownstreamFeedbackRun | None = None
    proposal: (
      MocReflectedDomainGlobalCoupledDownstreamUpstreamFeedbackProposal | None
    ) = None
    request: MocReflectedDomainGlobalFrontierReconciliationRequest | None = None
    base_target: MocPhysicalFieldEulerBoundaryPressureTarget | None = None
    boundary_condition: (
      MocReflectedDomainGlobalFrontierBoundaryConditionResult | None
    ) = None
    frame_negotiation: MocReflectedDomainGlobalBoundaryFrameNegotiationResult | None = None
    try:
      iteration_downstream_options = _refresh_solver_owned_downstream_options(
        current,
        resolved_downstream_options,
      )
      downstream = run_reflected_domain_global_coupled_downstream_feedback(
        current,
        reference_total_temperature_K=reference_temperature,
        maximum_iterations=downstream_feedback_iterations,
        **iteration_downstream_options,
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .DOWNSTREAM_FEEDBACK_FAILURE
      )
      failure_message = f'downstream feedback raised: {error}'
      iterations.append(
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration(
          iteration_index=iteration_index,
          source_closure=current,
          downstream_feedback=None,
          proposal=None,
          frontier_request=None,
          base_target=None,
          boundary_condition=None,
          next_closure=None,
          source_lineage_verified=(
            source_fingerprint
            == moc_reflected_domain_global_physical_closure_fingerprint(current)
          ),
          fidelity_isolation_verified=True,
          message=failure_message,
        )
      )
      break
    ####
    downstream_response_verified = bool(
      downstream.fresh_solver_invocation_verified
      and downstream.upstream_feedback_proposal_verified
      and downstream.transonic_interface_audit_verified
      and downstream.fidelity_isolation_verified
      and downstream.upstream_feedback_proposals
    )
    proposal = (
      downstream.upstream_feedback_proposals[-1]
      if downstream.upstream_feedback_proposals
      else None
    )
    if not downstream_response_verified or proposal is None:
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .DOWNSTREAM_FEEDBACK_FAILURE
      )
      failure_message = (
        'downstream feedback did not retain a ready exact frontier proposal'
      )
      iterations.append(
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration(
          iteration_index=iteration_index,
          source_closure=current,
          downstream_feedback=downstream,
          proposal=proposal,
          frontier_request=None,
          base_target=None,
          boundary_condition=None,
          next_closure=None,
          downstream_response_verified=downstream_response_verified,
          source_lineage_verified=(
            downstream.closure is current
            and downstream.closure_lineage_verified
          ),
          fidelity_isolation_verified=downstream.fidelity_isolation_verified,
          message=failure_message,
        )
      )
      break
    ####
    try:
      request = build_reflected_domain_global_frontier_reconciliation_request(
        current,
        proposal,
        consumer_id=f'{resolved_consumer_id}-iteration-{iteration_index}',
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .FRONTIER_REQUEST_FAILURE
      )
      failure_message = f'frontier request construction failed: {error}'
      iterations.append(
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration(
          iteration_index=iteration_index,
          source_closure=current,
          downstream_feedback=downstream,
          proposal=proposal,
          frontier_request=None,
          base_target=None,
          boundary_condition=None,
          next_closure=None,
          downstream_response_verified=downstream_response_verified,
          source_lineage_verified=(
            downstream.closure is current
            and downstream.closure_lineage_verified
          ),
          fidelity_isolation_verified=downstream.fidelity_isolation_verified,
          message=failure_message,
        )
      )
      break
    ####
    source_lineage_verified = bool(
      request.source_closure_fingerprint == source_fingerprint
      and request.lineage_verified
      and downstream.closure is current
    )
    try:
      base_target = _build_solver_owned_base_target(
        current,
        request,
        source_id=(
          f'{resolved_consumer_id}:base:{iteration_index}:{source_fingerprint}'
        ),
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .BASE_TARGET_FAILURE
      )
      failure_message = f'solver-owned base target construction failed: {error}'
      iterations.append(
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration(
          iteration_index=iteration_index,
          source_closure=current,
          downstream_feedback=downstream,
          proposal=proposal,
          frontier_request=request,
          base_target=None,
          boundary_condition=None,
          next_closure=None,
          downstream_response_verified=downstream_response_verified,
          source_lineage_verified=source_lineage_verified,
          fidelity_isolation_verified=downstream.fidelity_isolation_verified,
          message=failure_message,
        )
      )
      break
    ####
    base_target_lineage_verified = bool(
      base_target.source_closure_fingerprint == source_fingerprint
      and base_target.source_proposal_fingerprint
      == request.source_proposal_fingerprint
    )
    try:
      boundary_condition = (
        run_reflected_domain_global_frontier_boundary_conditioned_resolve(
          request,
          current,
          base_target=base_target,
          **resolved_boundary_options,
        )
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .BOUNDARY_CONDITION_FAILURE
      )
      failure_message = f'boundary-conditioned global solve raised: {error}'
      iterations.append(
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration(
          iteration_index=iteration_index,
          source_closure=current,
          downstream_feedback=downstream,
          proposal=proposal,
          frontier_request=request,
          base_target=base_target,
          boundary_condition=None,
          next_closure=None,
          downstream_response_verified=downstream_response_verified,
          source_lineage_verified=source_lineage_verified,
          base_target_lineage_verified=base_target_lineage_verified,
          fidelity_isolation_verified=downstream.fidelity_isolation_verified,
          message=failure_message,
        )
      )
      break
    ####
    conditioned = boundary_condition.conditioned_closure
    frame_extension: MocReflectedDomainGlobalBoundaryFrameExtensionResult | None = None
    initial_frame_extension_required = False
    try:
      frame_negotiation = _negotiate_solver_frame(
        current,
        request,
        boundary_condition,
        maximum_extension_m=resolved_maximum_frame_extension,
        consumer_id=f'{resolved_consumer_id}-frame-{iteration_index}',
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .FRAME_NEGOTIATION_FAILURE
      )
      failure_message = f'boundary-frame negotiation raised: {error}'
    ####
    if (
      frame_negotiation is not None
      and frame_negotiation.status
      in (
        MocReflectedDomainGlobalBoundaryFrameNegotiationStatus
        .EXTENSION_BUDGET_FAILURE,
        MocReflectedDomainGlobalBoundaryFrameNegotiationStatus.NON_PHYSICAL_FRAME,
        MocReflectedDomainGlobalBoundaryFrameNegotiationStatus.LINEAGE_FAILURE,
      )
    ):
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .FRAME_NEGOTIATION_FAILURE
      )
      failure_message = frame_negotiation.message
    ####
    initial_frame_extension_required = bool(
      frame_negotiation is not None
      and frame_negotiation.extension_required
    )
    if failure_status is None and initial_frame_extension_required:
      try:
        extension_request = (
          build_reflected_domain_global_boundary_frame_extension_request(
            current,
            request,
            frame_negotiation,
            base_target,
            consumer_id=(
              f'{resolved_consumer_id}-extension-{iteration_index}'
            ),
          )
        )
        frame_extension = extend_reflected_domain_global_boundary_frame(
          extension_request
        )
        if (
          not frame_extension.converged
          or frame_extension.extended_target is None
        ):
          failure_status = (
            MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
            .FRAME_NEGOTIATION_FAILURE
          )
          failure_message = frame_extension.message
        else:
          boundary_condition = (
            run_reflected_domain_global_frontier_boundary_conditioned_resolve(
              request,
              current,
              base_target=frame_extension.extended_target,
              **resolved_boundary_options,
            )
          )
          conditioned = boundary_condition.conditioned_closure
          final_frame_negotiation = _negotiate_solver_frame(
            current,
            request,
            boundary_condition,
            maximum_extension_m=resolved_maximum_frame_extension,
            consumer_id=f'{resolved_consumer_id}-frame-final-{iteration_index}',
          )
          if final_frame_negotiation is not None:
            frame_negotiation = final_frame_negotiation
          ####
        ####
      except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
        failure_status = (
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
          .FRAME_NEGOTIATION_FAILURE
        )
        failure_message = f'boundary-frame extension/resolution raised: {error}'
      ####
    ####
    fresh_global_solve_attempted = conditioned is not None
    fresh_global_solve_verified = bool(
      conditioned is not None
      and conditioned is not current
      and conditioned.converged
      and conditioned.physical_closure_verified
    )
    coordinate_verified, tangent_verified, pressure_verified = (
      _residual_channels_verified(boundary_condition)
    )
    entropy_verified = bool(
      conditioned is not None
      and conditioned.variable_entropy_transport_verified
      and conditioned.maximum_entropy_lineage_residual is not None
    )
    euler_verified = bool(
      conditioned is not None
      and conditioned.cell_euler_residuals_verified
      and conditioned.field_audit is not None
      and conditioned.field_audit.cell_euler_residuals_verified
    )
    frame_negotiation_verified = bool(
      frame_negotiation is not None
      and frame_negotiation.lineage_verified
      and frame_negotiation.frame_request_verified
    )
    frame_coverage_verified = bool(
      frame_negotiation is not None and frame_negotiation.frame_covered
    )
    frame_extension_required = initial_frame_extension_required
    frame_extension_verified = bool(
      frame_coverage_verified
      and (
        not initial_frame_extension_required
        or (
          frame_extension is not None
          and frame_extension.extension_generated
          and frame_extension.converged
        )
      )
    )
    if (
      frame_negotiation is not None
      and frame_negotiation.status
      in (
        MocReflectedDomainGlobalBoundaryFrameNegotiationStatus
        .EXTENSION_BUDGET_FAILURE,
        MocReflectedDomainGlobalBoundaryFrameNegotiationStatus.NON_PHYSICAL_FRAME,
        MocReflectedDomainGlobalBoundaryFrameNegotiationStatus.LINEAGE_FAILURE,
      )
    ):
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .FRAME_NEGOTIATION_FAILURE
      )
      failure_message = frame_negotiation.message
    ####
    target_consumption_verified = bool(
      boundary_condition.target_boundary_condition_consumed
    )
    target_coverage_verified = bool(boundary_condition.target_coverage_verified)
    target_match_verified = bool(boundary_condition.target_match_verified)
    target_residuals_finite_verified = _target_residuals_finite_verified(
      boundary_condition
    )
    target_geometry_consumed = bool(
      boundary_condition.target_geometry_consumed
    )
    geometry_conditioning_verified = bool(
      boundary_condition.geometry_conditioning_verified
    )
    fidelity_isolation_verified = bool(
      downstream.fidelity_isolation_verified
      and boundary_condition.fidelity_isolation_verified
      and boundary_condition.chain_promotion_blocked
      and not boundary_condition.production_claim_allowed
      and (
        conditioned is None or not conditioned.production_claim_allowed
      )
    )
    step = MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackIteration(
      iteration_index=iteration_index,
      source_closure=current,
      downstream_feedback=downstream,
      proposal=proposal,
      frontier_request=request,
      base_target=base_target,
      boundary_condition=boundary_condition,
      next_closure=conditioned if fresh_global_solve_verified else None,
      downstream_response_verified=downstream_response_verified,
      source_lineage_verified=source_lineage_verified,
      base_target_lineage_verified=base_target_lineage_verified,
      target_lineage_verified=boundary_condition.target_lineage_verified,
      target_composition_verified=(
        boundary_condition.target_composition_verified
      ),
      fresh_global_solve_attempted=fresh_global_solve_attempted,
      fresh_global_solve_verified=fresh_global_solve_verified,
      target_consumption_verified=target_consumption_verified,
      target_coverage_verified=target_coverage_verified,
      target_match_verified=target_match_verified,
      target_residuals_finite_verified=target_residuals_finite_verified,
      open_target_mismatch_allowed=allow_open_target_mismatch,
      target_geometry_consumed=target_geometry_consumed,
      geometry_conditioning_verified=geometry_conditioning_verified,
      coordinate_residuals_verified=coordinate_verified,
      tangent_residuals_verified=tangent_verified,
      pressure_residuals_verified=pressure_verified,
      entropy_residual_verified=entropy_verified,
      euler_residuals_verified=euler_verified,
      frame_negotiation=frame_negotiation,
      frame_extension=frame_extension,
      frame_negotiation_verified=frame_negotiation_verified,
      frame_coverage_verified=frame_coverage_verified,
      frame_extension_required=frame_extension_required,
      frame_extension_verified=frame_extension_verified,
      fidelity_isolation_verified=fidelity_isolation_verified,
      message=boundary_condition.message,
    )
    iterations.append(step)
    if failure_status is None and require_response_residual_descent:
      if iteration_index > 0:
        previous_metric = _latest_downstream_normalized_overlap_residual(
          iterations[-2].downstream_feedback
        )
        current_metric = step.downstream_normalized_overlap_residual
        if (
          previous_metric is None
          or current_metric is None
          or not _strict_response_residual_descent(
            (previous_metric, current_metric)
          )
        ):
          failure_status = (
            MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
            .RESPONSE_DESCENT_FAILURE
          )
          failure_message = (
            'outer downstream normalized overlap residual did not strictly '
            'decrease between fresh global solves'
          )
        ####
      ####
    ####
    if failure_status is None and require_complete_state_residual_descent:
      if iteration_index > 0:
        previous_metric = _latest_downstream_normalized_coupled_state_residual(
          iterations[-2].downstream_feedback,
          use_physical_centerline_boundary_equation=(
            bool(
              configuration.get(
                'physical_centerline_boundary_equation_requested',
                False,
              )
            )
          ),
        )
        current_metric = _latest_downstream_normalized_coupled_state_residual(
          step.downstream_feedback,
          use_physical_centerline_boundary_equation=(
            bool(
              configuration.get(
                'physical_centerline_boundary_equation_requested',
                False,
              )
            )
          ),
        )
        if (
          previous_metric is None
          or current_metric is None
          or not _strict_response_residual_descent(
            (previous_metric, current_metric)
          )
        ):
          failure_status = (
            MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
            .COMPLETE_STATE_RESIDUAL_DESCENT_FAILURE
          )
          failure_message = (
            'complete coupled-state residual vector did not strictly '
            'decrease between fresh global solves'
          )
        ####
      ####
    ####
    if (
      failure_status is None
      and require_complete_state_channelwise_residual_descent
      and iteration_index > 0
    ):
      previous_vector = _latest_downstream_normalized_coupled_state_vector(
        iterations[-2].downstream_feedback
      )
      current_vector = _latest_downstream_normalized_coupled_state_vector(
        step.downstream_feedback
      )
      if (
        previous_vector is None
        or current_vector is None
        or not _strict_componentwise_residual_vector_descent(
          (previous_vector, current_vector)
        )
      ):
        failure_status = (
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
          .COMPLETE_STATE_CHANNELWISE_RESIDUAL_DESCENT_FAILURE
        )
        failure_message = (
          'one or more complete coupled-state residual channels worsened or '
          'failed to improve between fresh global solves'
        )
      ####
    ####
    if failure_status is not None:
      break
    ####
    if frame_extension_required and not frame_coverage_verified:
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .FRAME_NEGOTIATION_REQUIRED
      )
      failure_message = (
        frame_negotiation.message
        if frame_negotiation is not None
        else 'solver-owned boundary-frame extension is required'
      )
      break
    ####
    if not step.research_step_verified:
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .FIDELITY_FAILURE
        if boundary_condition.status
        is MocReflectedDomainGlobalFrontierBoundaryConditionStatus.FIDELITY_FAILURE
        else MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .BOUNDARY_CONDITION_FAILURE
      )
      failure_message = boundary_condition.message
      break
    ####
    assert conditioned is not None
    current = conditioned
  ####
  retained_iterations = tuple(iterations)
  if failure_status is None and require_response_residual_descent:
    metrics = tuple(
      metric
      for item in retained_iterations
      for metric in (item.downstream_normalized_overlap_residual,)
      if metric is not None
    )
    if not _strict_response_residual_descent(metrics):
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .RESPONSE_DESCENT_FAILURE
      )
      failure_message = (
        'outer response-residual descent requires at least two finite '
        'strictly decreasing fresh global response metrics'
      )
    ####
  ####
  if failure_status is None and require_complete_state_residual_descent:
    metrics = tuple(
      metric
      for item in retained_iterations
      for metric in (
        _latest_downstream_normalized_coupled_state_residual(
          item.downstream_feedback,
          use_physical_centerline_boundary_equation=(
            bool(
              configuration.get(
                'physical_centerline_boundary_equation_requested',
                False,
              )
            )
          ),
        ),
      )
      if metric is not None
    )
    if not _strict_response_residual_descent(metrics):
      failure_status = (
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
        .COMPLETE_STATE_RESIDUAL_DESCENT_FAILURE
      )
      failure_message = (
        'complete-state residual descent requires every fresh field to retain '
        'a finite vector and at least two strict improvements'
      )
    ####
  ####
  if (
    failure_status is None
    and require_complete_state_channelwise_residual_descent
    and not _strict_componentwise_residual_vector_descent(
      tuple(
        vector
        for item in retained_iterations
        for vector in (
          _latest_downstream_normalized_coupled_state_vector(
            item.downstream_feedback
          ),
        )
        if vector is not None
      )
    )
  ):
    failure_status = (
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
      .COMPLETE_STATE_CHANNELWISE_RESIDUAL_DESCENT_FAILURE
    )
    failure_message = (
      'component-wise complete-state descent requires at least two finite '
      'equal-width vectors with no worsening channel and one strict '
      'improvement per fresh global solve'
    )
  ####
  if failure_status is None:
    status = (
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
      .COMPLETED_RESEARCH_BOUNDARY_FEEDBACK
      if len(retained_iterations) == maximum_iterations
      and all(item.research_step_verified for item in retained_iterations)
      else MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
      .ITERATION_LIMIT
    )
    message = (
      'downstream responses were consumed by fresh solver-owned global '
      'ambient boundary solves for every requested research step; canonical '
      'mixed-regime closure, refinement, validation, and promotion remain '
      'open'
      if status
      is MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
      .COMPLETED_RESEARCH_BOUNDARY_FEEDBACK
      else 'boundary-condition feedback stopped before all requested steps completed'
    )
  else:
    status = failure_status
    message = failure_message or 'boundary-condition feedback stopped'
  ####
  run = _run_result(
    closure,
    current,
    maximum_iterations,
    retained_iterations,
    status,
    configuration,
    message,
    terminal_fixed_point_required=(
      require_terminal_fixed_point
      or require_terminal_global_fixed_point
      or require_terminal_global_downstream_recheck
    ),
    terminal_global_fixed_point_required=(
      require_terminal_global_fixed_point
      or require_terminal_global_downstream_recheck
    ),
    terminal_global_downstream_recheck_required=(
      require_terminal_global_downstream_recheck
    ),
  )
  if (
    (
      require_terminal_fixed_point
      or require_terminal_global_fixed_point
      or require_terminal_global_downstream_recheck
    )
    and run.outer_feedback_completed
  ):
    try:
      terminal_audit = (
        audit_reflected_domain_global_coupled_boundary_condition_feedback_terminal_fixed_point(
          run,
          require_terminal_global_resolve=(
            require_terminal_global_fixed_point
            or require_terminal_global_downstream_recheck
          ),
          require_terminal_global_downstream_recheck=(
            require_terminal_global_downstream_recheck
          ),
        )
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return replace(
        run,
        status=(
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
          .TERMINAL_GLOBAL_DOWNSTREAM_RESPONSE_FAILURE
          if require_terminal_global_downstream_recheck
          else
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
          .TERMINAL_GLOBAL_FIXED_POINT_FAILURE
          if require_terminal_global_fixed_point
          else
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
          .TERMINAL_FIXED_POINT_FAILURE
        ),
        message=f'terminal fixed-point audit raised: {error}',
      )
    ####
    if not terminal_audit.terminal_fixed_point_verified:
      return replace(
        run,
        status=(
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
          .TERMINAL_GLOBAL_DOWNSTREAM_RESPONSE_FAILURE
          if require_terminal_global_downstream_recheck
          else
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
          .TERMINAL_GLOBAL_FIXED_POINT_FAILURE
          if require_terminal_global_fixed_point
          else
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackStatus
          .TERMINAL_FIXED_POINT_FAILURE
        ),
        terminal_fixed_point_audit=terminal_audit,
        message=(
          'outer boundary feedback completed, but the required fresh terminal '
          'downstream response did not pass its declared research tolerances: '
          f'{terminal_audit.message}'
        ),
      )
    ####
    return replace(
      run,
      terminal_fixed_point_audit=terminal_audit,
      message=(
        f'{run.message}; fresh terminal downstream response was independently '
        'audited'
        + (
          '; terminal response proposal was also consumed by a fresh global '
          're-solve'
          if (
            require_terminal_global_fixed_point
            or require_terminal_global_downstream_recheck
          )
          else ''
        )
        + (
          '; the conditioned global field was freshly rechecked downstream'
          if require_terminal_global_downstream_recheck
          else ''
        )
      ),
    )
  ####
  return run
####


def audit_reflected_domain_global_coupled_boundary_condition_feedback_terminal_fixed_point(
  feedback_run: MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackRun,
  *,
  terminal_feedback: MocReflectedDomainGlobalCoupledDownstreamFeedbackRun | None = None,
  require_terminal_global_resolve: bool = False,
  require_terminal_global_downstream_recheck: bool = False,
  coordinate_offset_tolerance_m: float = 1.0e-3,
  tangent_offset_tolerance_rad: float = 5.0e-2,
  pressure_offset_tolerance_Pa: float = 2.0e4,
  normal_velocity_offset_tolerance_m_s: float = 2.0e2,
) -> MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointAudit:
  """Re-measure the final outer closure against a fresh downstream field.

  When ``terminal_feedback`` is omitted, the exact downstream configuration
  retained by ``feedback_run`` is replayed against ``feedback_run.final_closure``.
  A caller may supply a separately retained terminal run to avoid repeating an
  expensive solve; its closure fingerprint and configuration are still checked.
  When ``require_terminal_global_resolve`` is true, the terminal proposal is
  also consumed by one fresh lineage-bound global boundary-conditioned solve.
  When ``require_terminal_global_downstream_recheck`` is true, that global
  result is then passed through one fresh downstream feedback run and its
  final response must pass the same declared offset tolerances.  This option
  implies the global re-solve requirement.
  No response is extrapolated or promoted to canonical global closure.
  """

  if not isinstance(
    feedback_run,
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackRun,
  ):
    raise TypeError(
      'feedback_run must be a '
      'MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackRun'
    )
  ####
  if terminal_feedback is not None and not isinstance(
    terminal_feedback,
    MocReflectedDomainGlobalCoupledDownstreamFeedbackRun,
  ):
    raise TypeError(
      'terminal_feedback must be a '
      'MocReflectedDomainGlobalCoupledDownstreamFeedbackRun or None'
    )
  ####
  if not isinstance(require_terminal_global_resolve, bool):
    raise ValueError('require_terminal_global_resolve must be a bool')
  ####
  if not isinstance(require_terminal_global_downstream_recheck, bool):
    raise ValueError(
      'require_terminal_global_downstream_recheck must be a bool'
    )
  ####
  require_terminal_global_resolve = bool(
    require_terminal_global_resolve or require_terminal_global_downstream_recheck
  )
  tolerances: dict[str, float] = {}
  for name, value in (
    ('coordinate_offset_tolerance_m', coordinate_offset_tolerance_m),
    ('tangent_offset_tolerance_rad', tangent_offset_tolerance_rad),
    ('pressure_offset_tolerance_Pa', pressure_offset_tolerance_Pa),
    ('normal_velocity_offset_tolerance_m_s', normal_velocity_offset_tolerance_m_s),
  ):
    try:
      resolved = float(value)
    except (TypeError, ValueError) as error:
      raise ValueError(f'{name} must be numeric') from error
    ####
    if not isfinite(resolved) or resolved <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
    tolerances[name] = resolved
  ####
  final_fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(
    feedback_run.final_closure
  )
  configuration: dict[str, Any] = {
    'feedback_run_configuration_fingerprint': (
      feedback_run.configuration_fingerprint
    ),
    'final_closure_fingerprint': final_fingerprint,
    'terminal_feedback_supplied': terminal_feedback is not None,
    'terminal_fixed_point_policy': (
      'fresh-final-closure-downstream-response-without-extrapolation-v1'
    ),
    'terminal_global_resolve_required': require_terminal_global_resolve,
    'terminal_global_downstream_recheck_required': (
      require_terminal_global_downstream_recheck
    ),
    **tolerances,
  }
  configuration_fingerprint = _configuration_fingerprint(configuration)

  def result(
    status: MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus,
    message: str,
    **values: Any,
  ) -> MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointAudit:
    return MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointAudit(
      feedback_run=feedback_run,
      terminal_feedback=terminal_feedback,
      status=status,
      configuration=configuration,
      configuration_fingerprint=configuration_fingerprint,
      final_closure_fingerprint=final_fingerprint,
      coordinate_offset_tolerance_m=tolerances['coordinate_offset_tolerance_m'],
      tangent_offset_tolerance_rad=tolerances['tangent_offset_tolerance_rad'],
      pressure_offset_tolerance_Pa=tolerances['pressure_offset_tolerance_Pa'],
      normal_velocity_offset_tolerance_m_s=(
        tolerances['normal_velocity_offset_tolerance_m_s']
      ),
      terminal_global_resolve_required=require_terminal_global_resolve,
      terminal_global_downstream_recheck_required=(
        require_terminal_global_downstream_recheck
      ),
      message=message,
      **values,
    )
  ####

  if not feedback_run.outer_feedback_completed:
    return result(
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
      .INVALID_INPUT,
      'terminal audit requires a completed bounded research feedback run',
    )
  ####
  if terminal_feedback is None:
    downstream_options = feedback_run.configuration.get('downstream_options')
    reference_temperature = feedback_run.configuration.get(
      'reference_total_temperature_K'
    )
    downstream_iterations = feedback_run.configuration.get(
      'downstream_feedback_iterations'
    )
    if not isinstance(downstream_options, Mapping):
      return result(
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
        .INVALID_INPUT,
        'feedback run did not retain downstream options for terminal replay',
      )
    ####
    try:
      refreshed_options = _refresh_solver_owned_downstream_options(
        feedback_run.final_closure,
        downstream_options,
      )
      terminal_feedback = run_reflected_domain_global_coupled_downstream_feedback(
        feedback_run.final_closure,
        reference_total_temperature_K=float(reference_temperature),
        maximum_iterations=int(downstream_iterations),
        **refreshed_options,
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return result(
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
        .TERMINAL_FEEDBACK_FAILURE,
        f'terminal downstream feedback replay raised: {error}',
      )
    ####
  ####
  assert terminal_feedback is not None
  terminal_fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(
    terminal_feedback.closure
  )
  terminal_configuration = terminal_feedback.configuration
  expected_temperature = feedback_run.configuration.get(
    'reference_total_temperature_K'
  )
  expected_iterations = feedback_run.configuration.get(
    'downstream_feedback_iterations'
  )
  try:
    terminal_configuration_verified = bool(
      terminal_configuration.get('closure_fingerprint') == final_fingerprint
      and terminal_configuration.get('reference_total_temperature_K') is not None
      and abs(
        float(terminal_configuration['reference_total_temperature_K'])
        - float(expected_temperature)
      )
      <= 1.0e-12 * max(abs(float(expected_temperature)), 1.0)
      and int(terminal_configuration.get('maximum_iterations'))
      == int(expected_iterations)
    )
  except (TypeError, ValueError):
    terminal_configuration_verified = False
  ####
  terminal_closure_lineage_verified = bool(
    terminal_fingerprint == final_fingerprint
    and (
      terminal_feedback.closure is feedback_run.final_closure
      or terminal_feedback.closure == feedback_run.final_closure
    )
  )
  terminal_feedback_verified = bool(
    terminal_feedback.converged
    and terminal_feedback.closure_lineage_verified
  )
  terminal_iteration = (
    terminal_feedback.iterations[-1] if terminal_feedback.iterations else None
  )
  terminal_response = (
    None if terminal_iteration is None else terminal_iteration.response
  )
  terminal_response_lineage_verified = bool(
    terminal_feedback.response_lineage_verified
    and terminal_iteration is not None
    and terminal_iteration.response_lineage_verified
    and terminal_response is not None
    and terminal_response.upstream_boundary
    is feedback_run.final_closure.downstream_boundary
  )
  terminal_response_channels_finite = bool(
    terminal_feedback.response_channels_finite
    and terminal_iteration is not None
    and terminal_iteration.response_channels_finite
  )
  terminal_response_coverage_verified = bool(
    terminal_feedback.response_coverage_verified
    and terminal_iteration is not None
    and terminal_iteration.response_coverage_verified
  )
  terminal_response_residuals_verified = bool(
    terminal_feedback.response_residuals_verified
    and terminal_iteration is not None
    and terminal_iteration.response_residuals_verified
  )
  terminal_proposal = (
    terminal_feedback.upstream_feedback_proposals[-1]
    if terminal_feedback.upstream_feedback_proposals
    else None
  )
  terminal_proposal_verified = bool(
    terminal_feedback.upstream_feedback_proposal_verified
    and terminal_proposal is not None
    and terminal_proposal.ready_for_global_resolve
    and terminal_proposal.source_closure_fingerprint == final_fingerprint
    and not terminal_proposal.consumed_by_global_solver
  )
  terminal_fidelity_isolation_verified = bool(
    terminal_feedback.fidelity_isolation_verified
    and not terminal_feedback.global_coupling_verified
    and not terminal_feedback.downstream_boundary_closure_verified
    and terminal_feedback.chain_promotion_blocked
    and not terminal_feedback.production_claim_allowed
  )

  def maximum_absolute(values: tuple[float, ...]) -> float | None:
    return max((abs(value) for value in values), default=None)
  ####

  maximum_coordinate_offset = (
    None
    if terminal_response is None
    else maximum_absolute(terminal_response.coordinate_offsets_m)
  )
  maximum_tangent_offset = (
    None
    if terminal_response is None
    else maximum_absolute(terminal_response.tangent_offsets_rad)
  )
  maximum_pressure_offset = (
    None
    if terminal_response is None
    else maximum_absolute(terminal_response.pressure_offsets_Pa)
  )
  maximum_normal_velocity_offset = (
    None
    if terminal_response is None
    else maximum_absolute(terminal_response.normal_velocity_values_m_s)
  )
  terminal_response_verified = bool(
    terminal_response is not None
    and terminal_response.converged
    and terminal_feedback_verified
  )
  terminal_offset_tolerances_verified = bool(
    maximum_coordinate_offset is not None
    and maximum_tangent_offset is not None
    and maximum_pressure_offset is not None
    and maximum_normal_velocity_offset is not None
    and maximum_coordinate_offset
    <= tolerances['coordinate_offset_tolerance_m']
    and maximum_tangent_offset <= tolerances['tangent_offset_tolerance_rad']
    and maximum_pressure_offset <= tolerances['pressure_offset_tolerance_Pa']
    and maximum_normal_velocity_offset
    <= tolerances['normal_velocity_offset_tolerance_m_s']
  )
  terminal_global_resolve: (
    MocReflectedDomainGlobalFrontierBoundaryConditionResult | None
  ) = None
  terminal_global_frame_negotiation: (
    MocReflectedDomainGlobalBoundaryFrameNegotiationResult | None
  ) = None
  terminal_global_frame_extension: (
    MocReflectedDomainGlobalBoundaryFrameExtensionResult | None
  ) = None
  terminal_global_frame_extension_required = False
  terminal_global_frame_extension_verified = False
  terminal_global_configuration_verified = False
  terminal_global_lineage_verified = False
  terminal_global_target_consumption_verified = False
  terminal_global_target_coverage_verified = False
  terminal_global_target_match_verified = False
  terminal_global_fidelity_isolation_verified = False
  terminal_global_resolve_verified = False
  terminal_global_downstream_recheck: (
    MocReflectedDomainGlobalCoupledDownstreamFeedbackRun | None
  ) = None
  terminal_global_downstream_recheck_configuration_verified = False
  terminal_global_downstream_recheck_lineage_verified = False
  terminal_global_downstream_recheck_response_verified = False
  terminal_global_downstream_recheck_offset_tolerances_verified = False
  terminal_global_downstream_recheck_fidelity_isolation_verified = False
  common_values = {
    'terminal_closure_fingerprint': terminal_fingerprint,
    'terminal_configuration_verified': terminal_configuration_verified,
    'terminal_closure_lineage_verified': terminal_closure_lineage_verified,
    'terminal_feedback_verified': terminal_feedback_verified,
    'terminal_response_verified': terminal_response_verified,
    'terminal_response_lineage_verified': terminal_response_lineage_verified,
    'terminal_response_channels_finite': terminal_response_channels_finite,
    'terminal_response_coverage_verified': terminal_response_coverage_verified,
    'terminal_response_residuals_verified': terminal_response_residuals_verified,
    'terminal_proposal_verified': terminal_proposal_verified,
    'terminal_offset_tolerances_verified': terminal_offset_tolerances_verified,
    'fidelity_isolation_verified': terminal_fidelity_isolation_verified,
    'maximum_coordinate_offset_m': maximum_coordinate_offset,
    'maximum_tangent_offset_rad': maximum_tangent_offset,
    'maximum_pressure_offset_Pa': maximum_pressure_offset,
    'maximum_normal_velocity_offset_m_s': maximum_normal_velocity_offset,
    'terminal_global_downstream_recheck': (
      terminal_global_downstream_recheck
    ),
    'terminal_global_downstream_recheck_configuration_verified': (
      terminal_global_downstream_recheck_configuration_verified
    ),
    'terminal_global_downstream_recheck_lineage_verified': (
      terminal_global_downstream_recheck_lineage_verified
    ),
    'terminal_global_downstream_recheck_response_verified': (
      terminal_global_downstream_recheck_response_verified
    ),
    'terminal_global_downstream_recheck_offset_tolerances_verified': (
      terminal_global_downstream_recheck_offset_tolerances_verified
    ),
    'terminal_global_downstream_recheck_fidelity_isolation_verified': (
      terminal_global_downstream_recheck_fidelity_isolation_verified
    ),
  }
  if not terminal_configuration_verified or not terminal_closure_lineage_verified:
    return result(
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
      .TERMINAL_FEEDBACK_FAILURE,
      'terminal feedback did not retain the exact final-closure configuration '
      'and lineage',
      **common_values,
    )
  ####
  if not terminal_feedback_verified or not terminal_fidelity_isolation_verified:
    return result(
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
      .FIDELITY_FAILURE,
      'terminal downstream feedback did not retain a converged research-only '
      'field with isolated claim gates',
      **common_values,
    )
  ####
  if not (
    terminal_response_verified
    and terminal_response_lineage_verified
    and terminal_response_channels_finite
    and terminal_response_coverage_verified
    and terminal_response_residuals_verified
    and terminal_proposal_verified
    and terminal_offset_tolerances_verified
  ):
    return result(
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
      .TERMINAL_RESPONSE_FAILURE,
      'terminal downstream response or declared offset tolerances remain open',
      **common_values,
    )
  ####
  if require_terminal_global_resolve:
    boundary_options = feedback_run.configuration.get(
      'boundary_condition_options',
      {},
    )
    if not isinstance(boundary_options, Mapping):
      return result(
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
        .TERMINAL_GLOBAL_RESOLVE_FAILURE,
        'feedback run did not retain boundary-condition options for the '
        'terminal global re-solve',
        **common_values,
      )
    ####
    try:
      assert terminal_proposal is not None
      terminal_request = build_reflected_domain_global_frontier_reconciliation_request(
        feedback_run.final_closure,
        terminal_proposal,
        consumer_id=(
          'moc-global-coupled-boundary-condition-terminal-global-resolve'
        ),
      )
      terminal_base_target = _build_solver_owned_base_target(
        feedback_run.final_closure,
        terminal_request,
        source_id=(
          'moc-global-coupled-boundary-condition:terminal-global-base:'
          f'{final_fingerprint}'
        ),
      )
      terminal_global_resolve = (
        run_reflected_domain_global_frontier_boundary_conditioned_resolve(
          terminal_request,
          feedback_run.final_closure,
          base_target=terminal_base_target,
          **dict(boundary_options),
        )
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return result(
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
        .TERMINAL_GLOBAL_RESOLVE_FAILURE,
        f'terminal global re-solve raised: {error}',
        **common_values,
      )
    ####
    terminal_global_frame_error: str | None = None
    try:
      maximum_extension = float(
        feedback_run.configuration.get('maximum_frame_extension_m', 0.0)
      )
      terminal_global_frame_negotiation = _negotiate_solver_frame(
        feedback_run.final_closure,
        terminal_request,
        terminal_global_resolve,
        maximum_extension_m=maximum_extension,
        consumer_id=(
          'moc-global-coupled-boundary-condition-terminal-global-frame'
        ),
      )
      terminal_global_frame_extension_required = bool(
        terminal_global_frame_negotiation is not None
        and terminal_global_frame_negotiation.extension_required
      )
      if (
        terminal_global_frame_negotiation is not None
        and terminal_global_frame_negotiation.status
        in (
          MocReflectedDomainGlobalBoundaryFrameNegotiationStatus
          .EXTENSION_BUDGET_FAILURE,
          MocReflectedDomainGlobalBoundaryFrameNegotiationStatus
          .NON_PHYSICAL_FRAME,
          MocReflectedDomainGlobalBoundaryFrameNegotiationStatus
          .LINEAGE_FAILURE,
        )
      ):
        terminal_global_frame_error = terminal_global_frame_negotiation.message
      ####
      if (
        terminal_global_frame_error is None
        and terminal_global_frame_extension_required
      ):
        extension_request = (
          build_reflected_domain_global_boundary_frame_extension_request(
            feedback_run.final_closure,
            terminal_request,
            terminal_global_frame_negotiation,
            terminal_base_target,
            consumer_id=(
              'moc-global-coupled-boundary-condition-terminal-global-extension'
            ),
          )
        )
        terminal_global_frame_extension = (
          extend_reflected_domain_global_boundary_frame(extension_request)
        )
        if (
          not terminal_global_frame_extension.converged
          or terminal_global_frame_extension.extended_target is None
        ):
          terminal_global_frame_error = terminal_global_frame_extension.message
        else:
          terminal_global_resolve = (
            run_reflected_domain_global_frontier_boundary_conditioned_resolve(
              terminal_request,
              feedback_run.final_closure,
              base_target=terminal_global_frame_extension.extended_target,
              **dict(boundary_options),
            )
          )
          final_frame_negotiation = _negotiate_solver_frame(
            feedback_run.final_closure,
            terminal_request,
            terminal_global_resolve,
            maximum_extension_m=maximum_extension,
            consumer_id=(
              'moc-global-coupled-boundary-condition-terminal-global-frame-final'
            ),
          )
          if final_frame_negotiation is not None:
            terminal_global_frame_negotiation = final_frame_negotiation
          ####
        ####
      ####
      terminal_global_frame_extension_verified = bool(
        terminal_global_frame_negotiation is not None
        and terminal_global_frame_negotiation.frame_covered
        and (
          not terminal_global_frame_extension_required
          or (
            terminal_global_frame_extension is not None
            and terminal_global_frame_extension.extension_generated
            and terminal_global_frame_extension.converged
          )
        )
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      terminal_global_frame_error = f'global frame extension raised: {error}'
    ####
    terminal_global_configuration_verified = bool(
      terminal_global_resolve.configuration.get('source_closure_fingerprint')
      == final_fingerprint
      and terminal_global_resolve.configuration.get(
        'source_proposal_fingerprint'
      ) == terminal_request.source_proposal_fingerprint
      and terminal_global_resolve.request is terminal_request
    )
    terminal_global_lineage_verified = bool(
      terminal_global_resolve.source_closure is feedback_run.final_closure
      and terminal_global_resolve.request.proposal is terminal_proposal
      and terminal_global_resolve.base_target is not None
      and terminal_global_resolve.base_target.source_closure_fingerprint
      == final_fingerprint
      and terminal_global_resolve.base_target.source_proposal_fingerprint
      == terminal_request.source_proposal_fingerprint
      and terminal_global_resolve.conditioned_closure is not None
      and terminal_global_resolve.conditioned_closure
      is not feedback_run.final_closure
    )
    terminal_global_target_consumption_verified = bool(
      terminal_global_resolve.target_boundary_condition_consumed
    )
    terminal_global_target_coverage_verified = bool(
      terminal_global_resolve.target_coverage_verified
    )
    terminal_global_target_match_verified = bool(
      terminal_global_resolve.target_match_verified
    )
    terminal_global_fidelity_isolation_verified = bool(
      terminal_global_resolve.fidelity_isolation_verified
      and terminal_global_resolve.chain_promotion_blocked
      and not terminal_global_resolve.production_claim_allowed
      and not terminal_global_resolve.global_coupling_verified
      and not terminal_global_resolve.downstream_boundary_closure_verified
    )
    terminal_global_resolve_verified = bool(
      terminal_global_resolve.converged_research_resolve
      and terminal_global_configuration_verified
      and terminal_global_lineage_verified
      and terminal_global_target_consumption_verified
      and terminal_global_target_coverage_verified
      and terminal_global_target_match_verified
      and terminal_global_frame_extension_verified
      and terminal_global_fidelity_isolation_verified
    )
    common_values.update({
      'terminal_global_resolve': terminal_global_resolve,
      'terminal_global_frame_negotiation': terminal_global_frame_negotiation,
      'terminal_global_frame_extension': terminal_global_frame_extension,
      'terminal_global_frame_extension_required': (
        terminal_global_frame_extension_required
      ),
      'terminal_global_frame_extension_verified': (
        terminal_global_frame_extension_verified
      ),
      'terminal_global_configuration_verified': (
        terminal_global_configuration_verified
      ),
      'terminal_global_lineage_verified': terminal_global_lineage_verified,
      'terminal_global_target_consumption_verified': (
        terminal_global_target_consumption_verified
      ),
      'terminal_global_target_coverage_verified': (
        terminal_global_target_coverage_verified
      ),
      'terminal_global_target_match_verified': (
        terminal_global_target_match_verified
      ),
      'terminal_global_fidelity_isolation_verified': (
        terminal_global_fidelity_isolation_verified
      ),
      'terminal_global_resolve_verified': terminal_global_resolve_verified,
    })
    if not terminal_global_resolve_verified:
      return result(
        MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
        .TERMINAL_GLOBAL_RESOLVE_FAILURE,
        'terminal response proposal was not consumed by a covered, '
        'lineage-bound, locally verified global re-solve'
        + (
          f': {terminal_global_frame_error}'
          if terminal_global_frame_error is not None
          else ''
        ),
        **common_values,
      )
    ####
    if require_terminal_global_downstream_recheck:
      conditioned_closure = terminal_global_resolve.conditioned_closure
      downstream_options = feedback_run.configuration.get('downstream_options')
      reference_temperature = feedback_run.configuration.get(
        'reference_total_temperature_K'
      )
      downstream_iterations = feedback_run.configuration.get(
        'downstream_feedback_iterations'
      )
      if not isinstance(downstream_options, Mapping):
        return result(
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
          .TERMINAL_GLOBAL_DOWNSTREAM_RESPONSE_FAILURE,
          'feedback run did not retain downstream options for the conditioned '
          'global downstream recheck',
          **common_values,
        )
      ####
      if conditioned_closure is None or not conditioned_closure.physical_closure_verified:
        return result(
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
          .TERMINAL_GLOBAL_DOWNSTREAM_RESPONSE_FAILURE,
          'terminal global re-solve retained no locally verified conditioned '
          'closure for the downstream recheck',
          **common_values,
        )
      ####
      try:
        refreshed_options = _refresh_solver_owned_downstream_options(
          conditioned_closure,
          downstream_options,
        )
        terminal_global_downstream_recheck = (
          run_reflected_domain_global_coupled_downstream_feedback(
            conditioned_closure,
            reference_total_temperature_K=float(reference_temperature),
            maximum_iterations=int(downstream_iterations),
            **refreshed_options,
          )
        )
      except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
        return result(
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
          .TERMINAL_GLOBAL_DOWNSTREAM_RESPONSE_FAILURE,
          f'conditioned global downstream recheck raised: {error}',
          **common_values,
        )
      ####
      recheck_configuration = terminal_global_downstream_recheck.configuration
      conditioned_fingerprint = (
        moc_reflected_domain_global_physical_closure_fingerprint(
          conditioned_closure
        )
      )
      try:
        terminal_global_downstream_recheck_configuration_verified = bool(
          recheck_configuration.get('closure_fingerprint')
          == conditioned_fingerprint
          and recheck_configuration.get('reference_total_temperature_K')
          is not None
          and abs(
            float(recheck_configuration['reference_total_temperature_K'])
            - float(reference_temperature)
          )
          <= 1.0e-12 * max(abs(float(reference_temperature)), 1.0)
          and int(recheck_configuration.get('maximum_iterations'))
          == int(downstream_iterations)
        )
      except (TypeError, ValueError):
        terminal_global_downstream_recheck_configuration_verified = False
      ####
      recheck_iteration = (
        terminal_global_downstream_recheck.iterations[-1]
        if terminal_global_downstream_recheck.iterations
        else None
      )
      recheck_response = (
        None if recheck_iteration is None else recheck_iteration.response
      )
      terminal_global_downstream_recheck_lineage_verified = bool(
        terminal_global_downstream_recheck.closure_lineage_verified
        and (
          terminal_global_downstream_recheck.closure is conditioned_closure
          or terminal_global_downstream_recheck.closure == conditioned_closure
        )
        and recheck_iteration is not None
        and recheck_iteration.response_lineage_verified
        and recheck_response is not None
        and recheck_response.upstream_boundary
        is conditioned_closure.downstream_boundary
      )
      terminal_global_downstream_recheck_response_verified = bool(
        terminal_global_downstream_recheck.converged
        and terminal_global_downstream_recheck.response_lineage_verified
        and terminal_global_downstream_recheck.response_channels_finite
        and terminal_global_downstream_recheck.response_coverage_verified
        and terminal_global_downstream_recheck.response_residuals_verified
        and recheck_iteration is not None
        and recheck_iteration.response_lineage_verified
        and recheck_iteration.response_channels_finite
        and recheck_iteration.response_coverage_verified
        and recheck_iteration.response_residuals_verified
        and recheck_response is not None
        and recheck_response.converged
      )
      recheck_coordinate_offset = (
        None
        if recheck_response is None
        else maximum_absolute(recheck_response.coordinate_offsets_m)
      )
      recheck_tangent_offset = (
        None
        if recheck_response is None
        else maximum_absolute(recheck_response.tangent_offsets_rad)
      )
      recheck_pressure_offset = (
        None
        if recheck_response is None
        else maximum_absolute(recheck_response.pressure_offsets_Pa)
      )
      recheck_normal_velocity_offset = (
        None
        if recheck_response is None
        else maximum_absolute(recheck_response.normal_velocity_values_m_s)
      )
      terminal_global_downstream_recheck_offset_tolerances_verified = bool(
        recheck_coordinate_offset is not None
        and recheck_tangent_offset is not None
        and recheck_pressure_offset is not None
        and recheck_normal_velocity_offset is not None
        and recheck_coordinate_offset
        <= tolerances['coordinate_offset_tolerance_m']
        and recheck_tangent_offset
        <= tolerances['tangent_offset_tolerance_rad']
        and recheck_pressure_offset
        <= tolerances['pressure_offset_tolerance_Pa']
        and recheck_normal_velocity_offset
        <= tolerances['normal_velocity_offset_tolerance_m_s']
      )
      terminal_global_downstream_recheck_fidelity_isolation_verified = bool(
        terminal_global_downstream_recheck.fidelity_isolation_verified
        and not terminal_global_downstream_recheck.global_coupling_verified
        and not terminal_global_downstream_recheck.downstream_boundary_closure_verified
        and terminal_global_downstream_recheck.chain_promotion_blocked
        and not terminal_global_downstream_recheck.production_claim_allowed
      )
      common_values.update({
        'terminal_global_downstream_recheck': (
          terminal_global_downstream_recheck
        ),
        'terminal_global_downstream_recheck_configuration_verified': (
          terminal_global_downstream_recheck_configuration_verified
        ),
        'terminal_global_downstream_recheck_lineage_verified': (
          terminal_global_downstream_recheck_lineage_verified
        ),
        'terminal_global_downstream_recheck_response_verified': (
          terminal_global_downstream_recheck_response_verified
        ),
        'terminal_global_downstream_recheck_offset_tolerances_verified': (
          terminal_global_downstream_recheck_offset_tolerances_verified
        ),
        'terminal_global_downstream_recheck_fidelity_isolation_verified': (
          terminal_global_downstream_recheck_fidelity_isolation_verified
        ),
      })
      if not (
        terminal_global_downstream_recheck_configuration_verified
        and terminal_global_downstream_recheck_lineage_verified
        and terminal_global_downstream_recheck_response_verified
        and terminal_global_downstream_recheck_offset_tolerances_verified
        and terminal_global_downstream_recheck_fidelity_isolation_verified
      ):
        return result(
          MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
          .TERMINAL_GLOBAL_DOWNSTREAM_RESPONSE_FAILURE,
          'the conditioned global field did not pass a fresh covered '
          'downstream response recheck within the declared tolerances',
          **common_values,
        )
      ####
    ####
  ####
  return result(
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackTerminalFixedPointStatus
    .COMPLETED_RESEARCH_TERMINAL_FIXED_POINT,
    'the final global closure passed a fresh covered downstream response and '
    'declared offset tolerances'
    + (
      '; the terminal response proposal was consumed by a fresh covered global '
      're-solve'
      if require_terminal_global_resolve
      else ''
    )
    + (
      '; the conditioned global field was freshly rechecked downstream'
      if require_terminal_global_downstream_recheck
      else ''
    )
    + '; canonical closure, external validation, and production promotion '
    'remain open',
    **common_values,
  )
####
