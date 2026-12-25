"""Fail-closed joint consumption of a global boundary-state handoff.

The boundary-state handoff contains two different solver frames: a downstream
pressure/geometry proposal and a conservative residual response on the moving
shock.  This module deliberately does not interpolate one frame onto the
other.  It consumes the exact extended target frame in a fresh global solve,
then replays the conservative state solver on that fresh closure and compares
the independently audited residual vector with the retained baseline.

The result is research evidence only.  A fresh state update that does not
strictly reduce the retained conservative residual is a typed failure, even
when the global solve and state replay both converge locally.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import Enum
from math import isfinite
from typing import Any

from exhaust_plume.models.moc.global_frontier_reconciliation import (
  MocReflectedDomainGlobalFrontierReconciliationRequest,
  moc_reflected_domain_global_frontier_proposal_fingerprint,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  consume_reflected_domain_global_shock_geometry_response,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.models.moc.global_two_sided_moving_interface import (
  MocReflectedDomainGlobalTwoSidedMovingInterfaceRequest,
  MocReflectedDomainGlobalTwoSidedMovingInterfaceResult,
  MocReflectedDomainGlobalTwoSidedMovingInterfaceStatus,
  solve_reflected_domain_global_two_sided_moving_interface,
)
from exhaust_plume.models.moc.physical_field_euler_reconciliation import (
  MocPhysicalFieldEulerBoundaryPressureTarget,
)
from exhaust_plume.validation.moc_euler_two_sided_conservative_residual import (
  MocEulerTwoSidedConservativeResidualAudit,
)
from exhaust_plume.validation.moc_global_boundary_state_feedback import (
  MocReflectedDomainGlobalBoundaryStateFeedbackHandoff,
)
from exhaust_plume.validation.moc_global_frontier_boundary_condition import (
  MocReflectedDomainGlobalFrontierBoundaryConditionResult,
  MocReflectedDomainGlobalFrontierBoundaryConditionStatus,
  run_reflected_domain_global_frontier_boundary_conditioned_resolve,
)
from exhaust_plume.models.moc.euler_two_sided_moving_interface import (
  MocEulerTwoSidedInterfaceResponse,
)
from exhaust_plume.models.moc.euler_shock_boundary import (
  MocEulerShockBoundaryCurveResult,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_BOUNDARY_STATE_JOINT_SOLVE_OPERATOR_ID',
  'MocReflectedDomainGlobalBoundaryStateJointSolveStatus',
  'MocReflectedDomainGlobalBoundaryStateJointSolveResult',
  'run_reflected_domain_global_boundary_state_joint_solve',
)


MOC_REFLECTED_DOMAIN_GLOBAL_BOUNDARY_STATE_JOINT_SOLVE_OPERATOR_ID = (
  'op.moc.reflected-domain.global-boundary-state-joint-solve-v1'
)
# Keep the default exact replay bounded.  The full response is always tried;
# the single conservative backtrack is enough for the current near-front
# research lane, while callers that need a finer study can pass an explicit
# descending scale tuple.
_DEFAULT_GEOMETRY_RESPONSE_SCALES = (1.0, 0.1)
_DEFAULT_GEOMETRY_RESPONSE_ITERATIONS = 3


class MocReflectedDomainGlobalBoundaryStateJointSolveStatus(str, Enum):
  """Typed outcomes of one exact handoff-consuming joint attempt."""

  CONVERGED_RESEARCH_JOINT_STATE_UPDATE = (
    'converged-research-global-boundary-state-joint-update'
  )
  INVALID_INPUT = 'invalid_input'
  HANDOFF_LINEAGE_FAILURE = (
    'global-boundary-state-joint-handoff-lineage-failure'
  )
  GLOBAL_CONSUMER_FAILURE = (
    'global-boundary-state-joint-global-consumer-failure'
  )
  STATE_REPLAY_FAILURE = 'global-boundary-state-joint-state-replay-failure'
  RESIDUAL_AUDIT_FAILURE = (
    'global-boundary-state-joint-residual-audit-failure'
  )
  RESIDUAL_DESCENT_FAILURE = (
    'global-boundary-state-joint-residual-descent-failure'
  )
####


def _fingerprint(closure: MocReflectedDomainGlobalPhysicalClosureResult) -> str:
  return moc_reflected_domain_global_physical_closure_fingerprint(closure)
####


def _response(
  result: MocReflectedDomainGlobalTwoSidedMovingInterfaceResult | None,
) -> MocEulerTwoSidedInterfaceResponse | None:
  if result is None or result.conservative_residual_result is None:
    return None
  ####
  return result.conservative_residual_result.final_response
####


def _signed_channels_finite(response: MocEulerTwoSidedInterfaceResponse | None) -> bool:
  if response is None or not response.signed_residuals_available:
    return False
  ####
  channels = (
    response.signed_mass_flux_residuals_kg_m2_s,
    response.signed_normal_momentum_residuals_Pa,
    response.signed_tangential_momentum_residuals_Pa,
    response.signed_energy_flux_residuals_W_m2,
  )
  assert all(channel is not None for channel in channels)
  return bool(
    all(channel for channel in channels)
    and all(isfinite(value) for channel in channels for value in channel)
  )
####


def _dimensioned_channel_maxima(
  response: MocEulerTwoSidedInterfaceResponse | None,
  request: MocReflectedDomainGlobalTwoSidedMovingInterfaceRequest | None,
) -> tuple[float, ...] | None:
  """Return normalized maxima for all signed conservative channels."""

  if response is None or request is None or not response.signed_residuals_available:
    return None
  ####
  channels = (
    response.signed_mass_flux_residuals_kg_m2_s,
    response.signed_normal_momentum_residuals_Pa,
    response.signed_tangential_momentum_residuals_Pa,
    response.signed_energy_flux_residuals_W_m2,
  )
  tolerances = (
    request.mass_flux_tolerance_kg_m2_s,
    request.normal_momentum_tolerance_Pa,
    request.tangential_momentum_tolerance_Pa,
    request.energy_flux_tolerance_W_m2,
  )
  if any(channel is None for channel in channels):
    return None
  ####
  assert all(channel is not None for channel in channels)
  if not (
    len(channels[0])
    == len(channels[1])
    == len(channels[2])
    == len(channels[3])
  ):
    return None
  ####
  if any(not isfinite(float(value)) or value <= 0.0 for value in tolerances):
    return None
  ####
  maxima = tuple(
    max((abs(float(value)) / tolerance for value in channel), default=float('inf'))
    for channel, tolerance in zip(channels, tolerances, strict=True)
  )
  if any(not isfinite(value) for value in maxima):
    return None
  ####
  return maxima
####


def _dimensioned_channel_descent(
  before: tuple[float, ...] | None,
  after: tuple[float, ...] | None,
) -> bool:
  """Require no normalized channel worsening and one strict decrease."""

  if before is None or after is None:
    return False
  ####
  numerical_tolerance = 1.0e-12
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
  return bool(nonincreasing and strict)
####


def _options(value: Mapping[str, Any] | None) -> dict[str, Any]:
  if value is None:
    return {'consume_target_geometry': True}
  ####
  if not isinstance(value, Mapping):
    raise TypeError('boundary_condition_options must be a mapping when supplied')
  ####
  resolved = dict(value)
  reserved = ('request', 'source_closure', 'base_target')
  collisions = tuple(key for key in reserved if key in resolved)
  if collisions:
    raise ValueError(
      'boundary_condition_options cannot override positional controls: '
      f'{", ".join(collisions)}'
    )
  ####
  if resolved.get('consume_target_geometry', True) is not True:
    raise ValueError(
      'joint boundary-state consumption requires consume_target_geometry=True'
    )
  ####
  resolved['consume_target_geometry'] = True
  return resolved
####


def _strict_descent(
  before: float,
  after: float,
  minimum_fraction: float,
) -> bool:
  if not isfinite(before) or not isfinite(after):
    return False
  ####
  if not isfinite(minimum_fraction) or minimum_fraction < 0.0:
    return False
  ####
  if before <= 0.0:
    return after < before
  ####
  return after < before * (1.0 - minimum_fraction)
####


def _geometry_response_scales(
  values: tuple[float, ...],
) -> tuple[float, ...]:
  """Validate the bounded full-step-to-damped-step geometry line search."""

  try:
    scales = tuple(float(value) for value in values)
  except (TypeError, ValueError) as error:
    raise ValueError(
      'geometry_response_scales must contain numeric values'
    ) from error
  ####
  if not scales:
    raise ValueError('geometry_response_scales must not be empty')
  ####
  if any(not isfinite(value) or value <= 0.0 or value > 1.0 for value in scales):
    raise ValueError(
      'geometry_response_scales must contain finite values in the interval (0, 1]'
    )
  ####
  if any(second >= first for first, second in zip(scales, scales[1:])):
    raise ValueError(
      'geometry_response_scales must be strictly descending so the full '
      'solver-owned response is tried before damping'
    )
  ####
  return scales
####


def _geometry_response_iterations(value: object) -> int:
  """Validate the bounded number of fresh geometry/state replays."""

  if isinstance(value, bool) or not isinstance(value, int) or value < 1:
    raise ValueError(
      'geometry_response_iterations must be a positive integer'
    )
  ####
  return value
####


def _scaled_geometry_response(
  response: MocEulerShockBoundaryCurveResult,
  reference_points: tuple[tuple[float, float], ...],
  scale: float,
) -> MocEulerShockBoundaryCurveResult:
  """Return one exact geometry response, damped in its retained point frame."""

  response_points = tuple(response.shock_points_m)
  if len(response_points) != len(reference_points) or len(response_points) < 3:
    raise ValueError(
      'geometry response and reference shock boundary must retain the same '
      'three-point minimum geometry sample count'
    )
  ####
  if scale == 1.0:
    return response
  ####
  points = tuple(
    (
      reference[0] + scale * (response_point[0] - reference[0]),
      reference[1] + scale * (response_point[1] - reference[1]),
    )
    for reference, response_point in zip(
      reference_points,
      response_points,
      strict=True,
    )
  )
  return replace(response, shock_points_m=points)
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalBoundaryStateJointSolveResult:
  """Evidence from one handoff-consuming global/state replay."""

  status: MocReflectedDomainGlobalBoundaryStateJointSolveStatus
  handoff: MocReflectedDomainGlobalBoundaryStateFeedbackHandoff | None
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  frontier_request: MocReflectedDomainGlobalFrontierReconciliationRequest | None = None
  consumed_target: MocPhysicalFieldEulerBoundaryPressureTarget | None = None
  boundary_condition: MocReflectedDomainGlobalFrontierBoundaryConditionResult | None = None
  state_request: MocReflectedDomainGlobalTwoSidedMovingInterfaceRequest | None = None
  state_result: MocReflectedDomainGlobalTwoSidedMovingInterfaceResult | None = None
  conservative_residual_audit: MocEulerTwoSidedConservativeResidualAudit | None = None
  shock_geometry_response: MocEulerShockBoundaryCurveResult | None = None
  geometry_response_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  geometry_response_scale: float | None = None
  geometry_response_scales_attempted: tuple[float, ...] = ()
  geometry_response_trial_norms: tuple[float, ...] = ()
  geometry_response_iterations_attempted: int = 0
  baseline_residual_norm: float | None = None
  refreshed_residual_norm: float | None = None
  baseline_dimensioned_channel_maxima: tuple[float, ...] = ()
  refreshed_dimensioned_channel_maxima: tuple[float, ...] = ()
  handoff_lineage_verified: bool = False
  global_consumer_invoked: bool = False
  fresh_global_solve_verified: bool = False
  target_consumption_verified: bool = False
  target_geometry_consumption_verified: bool = False
  shock_geometry_response_consumed: bool = False
  shock_geometry_response_lineage_verified: bool = False
  dimensioned_channels_verified: bool = False
  dimensioned_channel_descent_verified: bool = False
  state_solver_invoked: bool = False
  state_lineage_verified: bool = False
  signed_residuals_verified: bool = False
  moving_state_verified: bool = False
  independent_residual_audit_verified: bool = False
  residual_descent_verified: bool = False
  handoff_consumed: bool = False
  joint_state_update_verified: bool = False
  global_coupling_verified: bool = False
  downstream_boundary_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus,
    ):
      raise TypeError('status must be a typed joint-solve status')
    ####
    if self.handoff is not None and not isinstance(
      self.handoff,
      MocReflectedDomainGlobalBoundaryStateFeedbackHandoff,
    ):
      raise TypeError('handoff must be typed or None')
    ####
    if self.source_closure is not None and not isinstance(
      self.source_closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('source_closure must be typed or None')
    ####
    if self.frontier_request is not None and not isinstance(
      self.frontier_request,
      MocReflectedDomainGlobalFrontierReconciliationRequest,
    ):
      raise TypeError('frontier_request must be typed or None')
    ####
    if self.consumed_target is not None and not isinstance(
      self.consumed_target,
      MocPhysicalFieldEulerBoundaryPressureTarget,
    ):
      raise TypeError('consumed_target must be typed or None')
    ####
    if self.boundary_condition is not None and not isinstance(
      self.boundary_condition,
      MocReflectedDomainGlobalFrontierBoundaryConditionResult,
    ):
      raise TypeError('boundary_condition must be typed or None')
    ####
    if self.state_request is not None and not isinstance(
      self.state_request,
      MocReflectedDomainGlobalTwoSidedMovingInterfaceRequest,
    ):
      raise TypeError('state_request must be typed or None')
    ####
    if self.state_result is not None and not isinstance(
      self.state_result,
      MocReflectedDomainGlobalTwoSidedMovingInterfaceResult,
    ):
      raise TypeError('state_result must be typed or None')
    ####
    if self.conservative_residual_audit is not None and not isinstance(
      self.conservative_residual_audit,
      MocEulerTwoSidedConservativeResidualAudit,
    ):
      raise TypeError('conservative_residual_audit must be typed or None')
    ####
    if self.shock_geometry_response is not None and not isinstance(
      self.shock_geometry_response,
      MocEulerShockBoundaryCurveResult,
    ):
      raise TypeError('shock_geometry_response must be typed or None')
    ####
    if self.geometry_response_closure is not None and not isinstance(
      self.geometry_response_closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('geometry_response_closure must be typed or None')
    ####
    for name in (
      'geometry_response_scales_attempted',
      'geometry_response_trial_norms',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if name == 'geometry_response_scales_attempted':
        invalid = any(
          not isfinite(value) or value <= 0.0 or value > 1.0
          for value in values
        )
      else:
        invalid = any(not isfinite(value) or value < 0.0 for value in values)
      ####
      if invalid:
        raise ValueError(
          f'{name} must contain finite values in its declared bounded domain'
        )
      ####
      object.__setattr__(self, name, values)
    ####
    if self.geometry_response_scale is not None:
      scale = float(self.geometry_response_scale)
      if not isfinite(scale) or scale <= 0.0 or scale > 1.0:
        raise ValueError(
          'geometry_response_scale must be finite and in the interval (0, 1]'
        )
      ####
      object.__setattr__(self, 'geometry_response_scale', scale)
    ####
    if len(self.geometry_response_scales_attempted) != len(
      self.geometry_response_trial_norms
    ):
      raise ValueError(
        'geometry response scales and trial norms must have equal lengths'
      )
    ####
    if (
      isinstance(self.geometry_response_iterations_attempted, bool)
      or not isinstance(self.geometry_response_iterations_attempted, int)
      or self.geometry_response_iterations_attempted < 0
    ):
      raise ValueError(
        'geometry_response_iterations_attempted must be a nonnegative integer'
      )
    ####
    if self.geometry_response_iterations_attempted and (
      self.geometry_response_iterations_attempted
      < len(self.geometry_response_trial_norms)
    ):
      raise ValueError(
        'geometry_response_iterations_attempted cannot be smaller than the '
        'retained trial count'
      )
    ####
    if self.geometry_response_scale is not None and (
      self.geometry_response_scale
      not in self.geometry_response_scales_attempted
    ):
      raise ValueError(
        'selected geometry response scale must be retained in attempted scales'
      )
    ####
    for name in (
      'baseline_dimensioned_channel_maxima',
      'refreshed_dimensioned_channel_maxima',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if values and (
        len(values) != 4
        or any(not isfinite(value) or value < 0.0 for value in values)
      ):
        raise ValueError(f'{name} must contain four finite nonnegative values')
      ####
      object.__setattr__(self, name, values)
    ####
    for name in (
      'handoff_lineage_verified',
      'global_consumer_invoked',
      'fresh_global_solve_verified',
      'target_consumption_verified',
      'target_geometry_consumption_verified',
      'shock_geometry_response_consumed',
      'shock_geometry_response_lineage_verified',
      'dimensioned_channels_verified',
      'dimensioned_channel_descent_verified',
      'state_solver_invoked',
      'state_lineage_verified',
      'signed_residuals_verified',
      'moving_state_verified',
      'independent_residual_audit_verified',
      'residual_descent_verified',
      'handoff_consumed',
      'joint_state_update_verified',
      'global_coupling_verified',
      'downstream_boundary_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.global_coupling_verified or self.downstream_boundary_closure_verified:
      raise ValueError('joint research state solve cannot claim canonical coupling')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('joint research state solve must remain promotion-blocked')
    ####
    for name in ('baseline_residual_norm', 'refreshed_residual_norm'):
      value = getattr(self, name)
      if value is not None:
        numeric = float(value)
        if not isfinite(numeric) or numeric < 0.0:
          raise ValueError(f'{name} must be finite and nonnegative when supplied')
        ####
        object.__setattr__(self, name, numeric)
      ####
    ####
    if self.status is (
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus
      .CONVERGED_RESEARCH_JOINT_STATE_UPDATE
    ) and not (
      self.handoff_consumed
      and self.joint_state_update_verified
      and self.residual_descent_verified
    ):
      raise ValueError('converged joint update must pass consumption and descent gates')
    ####
    if self.dimensioned_channels_verified and not (
      len(self.baseline_dimensioned_channel_maxima) == 4
      and len(self.refreshed_dimensioned_channel_maxima) == 4
    ):
      raise ValueError(
        'dimensioned_channels_verified requires four baseline and refreshed '
        'channel maxima'
      )
    ####
    if self.dimensioned_channel_descent_verified and not (
      self.dimensioned_channels_verified
    ):
      raise ValueError(
        'dimensioned_channel_descent_verified requires verified dimensioned channels'
      )
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged_research_joint_update(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalBoundaryStateJointSolveStatus
      .CONVERGED_RESEARCH_JOINT_STATE_UPDATE
      and self.handoff_consumed
      and self.joint_state_update_verified
      and self.residual_descent_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_BOUNDARY_STATE_JOINT_SOLVE_OPERATOR_ID,
      'status': self.status.value,
      'converged_research_joint_update': self.converged_research_joint_update,
      'handoff_lineage_verified': self.handoff_lineage_verified,
      'global_consumer_invoked': self.global_consumer_invoked,
      'fresh_global_solve_verified': self.fresh_global_solve_verified,
      'target_consumption_verified': self.target_consumption_verified,
      'target_geometry_consumption_verified': self.target_geometry_consumption_verified,
      'shock_geometry_response_consumed': self.shock_geometry_response_consumed,
      'shock_geometry_response_lineage_verified': (
        self.shock_geometry_response_lineage_verified
      ),
      'dimensioned_channels_verified': self.dimensioned_channels_verified,
      'dimensioned_channel_descent_verified': (
        self.dimensioned_channel_descent_verified
      ),
      'state_solver_invoked': self.state_solver_invoked,
      'state_lineage_verified': self.state_lineage_verified,
      'signed_residuals_verified': self.signed_residuals_verified,
      'moving_state_verified': self.moving_state_verified,
      'independent_residual_audit_verified': self.independent_residual_audit_verified,
      'residual_descent_verified': self.residual_descent_verified,
      'handoff_consumed': self.handoff_consumed,
      'joint_state_update_verified': self.joint_state_update_verified,
      'global_coupling_verified': False,
      'downstream_boundary_closure_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'source_closure_fingerprint': (
        None if self.source_closure is None else _fingerprint(self.source_closure)
      ),
      'baseline_residual_norm': self.baseline_residual_norm,
      'refreshed_residual_norm': self.refreshed_residual_norm,
      'baseline_dimensioned_channel_maxima': list(
        self.baseline_dimensioned_channel_maxima
      ),
      'refreshed_dimensioned_channel_maxima': list(
        self.refreshed_dimensioned_channel_maxima
      ),
      'frontier_request': (
        None if self.frontier_request is None else self.frontier_request.as_report()
      ),
      'consumed_target': (
        None if self.consumed_target is None else self.consumed_target.as_report()
      ),
      'boundary_condition': (
        None
        if self.boundary_condition is None
        else self.boundary_condition.as_report()
      ),
      'state_request': (
        None if self.state_request is None else self.state_request.as_report()
      ),
      'state_result': (
        None if self.state_result is None else self.state_result.as_report()
      ),
      'conservative_residual_audit': (
        None
        if self.conservative_residual_audit is None
        else self.conservative_residual_audit.as_report()
      ),
      'shock_geometry_response': (
        None
        if self.shock_geometry_response is None
        else self.shock_geometry_response.as_report()
      ),
      'geometry_response_scale': self.geometry_response_scale,
      'geometry_response_scales_attempted': self.geometry_response_scales_attempted,
      'geometry_response_trial_norms': self.geometry_response_trial_norms,
      'geometry_response_iterations_attempted': (
        self.geometry_response_iterations_attempted
      ),
      'geometry_response_closure_fingerprint': (
        None
        if self.geometry_response_closure is None
        else _fingerprint(self.geometry_response_closure)
      ),
      'handoff': None if self.handoff is None else self.handoff.as_report(),
      'claim_status': (
        'research-only joint state update; strict residual descent, canonical '
        'global coupling, shock-cell promotion, Signature/FPA production, and '
        'external validation remain separate gates'
      ),
      'message': self.message,
    }
  ####
####


def _result(
  status: MocReflectedDomainGlobalBoundaryStateJointSolveStatus,
  handoff: MocReflectedDomainGlobalBoundaryStateFeedbackHandoff | None,
  message: str,
  **kwargs: Any,
) -> MocReflectedDomainGlobalBoundaryStateJointSolveResult:
  return MocReflectedDomainGlobalBoundaryStateJointSolveResult(
    status=status,
    handoff=handoff,
    message=message,
    **kwargs,
  )
####


def _handoff_inputs(
  handoff: MocReflectedDomainGlobalBoundaryStateFeedbackHandoff,
) -> tuple[
  MocReflectedDomainGlobalPhysicalClosureResult,
  MocReflectedDomainGlobalFrontierReconciliationRequest,
  MocPhysicalFieldEulerBoundaryPressureTarget,
]:
  """Recover the exact source/request/extended target triple."""

  run = handoff.boundary_feedback_run
  if not run.iterations:
    raise ValueError('handoff retained no boundary feedback iteration')
  ####
  iteration = run.iterations[-1]
  if iteration.proposal is not handoff.proposal:
    raise ValueError('handoff proposal is not the final retained proposal')
  ####
  request = iteration.frontier_request
  if request is None or not request.lineage_verified:
    raise ValueError('handoff retained no lineage-verified frontier request')
  ####
  source = iteration.source_closure
  if request.source_closure_fingerprint != _fingerprint(source):
    raise ValueError('frontier request source fingerprint does not match iteration')
  ####
  proposal_fingerprint = moc_reflected_domain_global_frontier_proposal_fingerprint(
    handoff.proposal
  )
  if request.source_proposal_fingerprint != proposal_fingerprint:
    raise ValueError('frontier request proposal fingerprint does not match handoff')
  ####
  target: MocPhysicalFieldEulerBoundaryPressureTarget | None = None
  if iteration.frame_extension is not None:
    target = iteration.frame_extension.extended_target
  ####
  if target is None:
    target = iteration.base_target
  ####
  if target is None:
    raise ValueError('handoff retained no exact target frame for the joint consumer')
  ####
  if (
    target.source_closure_fingerprint != _fingerprint(source)
    or target.source_proposal_fingerprint != proposal_fingerprint
  ):
    raise ValueError('extended target does not retain exact source/proposal lineage')
  ####
  if run.final_closure is not iteration.next_closure:
    raise ValueError('handoff final closure is not the iteration output closure')
  ####
  if _fingerprint(run.final_closure) != handoff.state_source_closure_fingerprint:
    raise ValueError('handoff state closure fingerprint does not match final closure')
  ####
  if not handoff.ready_for_joint_global_resolve:
    raise ValueError('handoff is not ready for joint global consumption')
  ####
  return source, request, target
####


def run_reflected_domain_global_boundary_state_joint_solve(
  handoff: MocReflectedDomainGlobalBoundaryStateFeedbackHandoff | None,
  *,
  boundary_condition_options: Mapping[str, Any] | None = None,
  consumer_id: str = 'moc-global-boundary-state-joint-consumer-v1',
  geometry_response_scales: tuple[float, ...] = _DEFAULT_GEOMETRY_RESPONSE_SCALES,
  geometry_response_iterations: int = _DEFAULT_GEOMETRY_RESPONSE_ITERATIONS,
) -> MocReflectedDomainGlobalBoundaryStateJointSolveResult:
  """Consume one exact handoff through a fresh global/stateful solve.

  The extended target is the only frame passed to the fresh global consumer.
  The conservative residual channels are not interpolated into that target;
  they are retained as the baseline against which the fresh state replay is
  independently measured.
  """

  if not isinstance(
    handoff,
    MocReflectedDomainGlobalBoundaryStateFeedbackHandoff,
  ):
    return _result(
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus.INVALID_INPUT,
      None,
      'handoff must be a typed global boundary-state feedback handoff',
  )
  ####
  try:
    resolved_geometry_response_scales = _geometry_response_scales(
      geometry_response_scales
    )
    resolved_geometry_response_iterations = _geometry_response_iterations(
      geometry_response_iterations
    )
    options = _options(boundary_condition_options)
    resolved_consumer_id = str(consumer_id)
    if not resolved_consumer_id:
      raise ValueError('consumer_id must be non-empty')
    ####
    source, request, target = _handoff_inputs(handoff)
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _result(
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus.HANDOFF_LINEAGE_FAILURE,
      handoff,
      f'joint handoff setup failed closed: {error}',
    )
  ####

  try:
    boundary_condition = run_reflected_domain_global_frontier_boundary_conditioned_resolve(
      request,
      source,
      base_target=target,
      **options,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _result(
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus.GLOBAL_CONSUMER_FAILURE,
      handoff,
      f'fresh global boundary-state consumer raised: {error}',
      source_closure=source,
      frontier_request=request,
      consumed_target=target,
      handoff_lineage_verified=True,
      global_consumer_invoked=True,
    )
  ####
  candidate = boundary_condition.conditioned_closure
  candidate_fingerprint = None if candidate is None else _fingerprint(candidate)
  target_consumed = bool(
    boundary_condition.target_boundary_condition_consumed
    and boundary_condition.target_lineage_verified
    and boundary_condition.target_composition_verified
    and boundary_condition.target_coverage_verified
  )
  target_geometry_consumed = bool(
    target_consumed
    and boundary_condition.target_geometry_consumed
    and boundary_condition.geometry_conditioning_verified
  )
  fresh_global = bool(
    boundary_condition.status
    is MocReflectedDomainGlobalFrontierBoundaryConditionStatus
    .CONVERGED_RESEARCH_BOUNDARY_CONDITION
    and candidate is not None
    and candidate is not source
    and candidate.converged
    and candidate.physical_closure_verified
    and candidate_fingerprint == handoff.state_source_closure_fingerprint
    and boundary_condition.fidelity_isolation_verified
  )
  if not target_consumed or not target_geometry_consumed or not fresh_global:
    return _result(
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus.GLOBAL_CONSUMER_FAILURE,
      handoff,
      'fresh global consumer did not retain exact target geometry consumption '
      'and the expected state closure lineage: '
      f'{boundary_condition.message}',
      source_closure=source,
      frontier_request=request,
      consumed_target=target,
      boundary_condition=boundary_condition,
      handoff_lineage_verified=True,
      global_consumer_invoked=True,
      fresh_global_solve_verified=fresh_global,
      target_consumption_verified=target_consumed,
      target_geometry_consumption_verified=target_geometry_consumed,
    )
  ####
  assert candidate is not None
  initial_response = _response(handoff.two_sided_result)
  geometry_response = (
    None if initial_response is None else initial_response.next_shock_boundary
  )
  if geometry_response is None:
    return _result(
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus.GLOBAL_CONSUMER_FAILURE,
      handoff,
      'fresh global target consumption retained no solver-owned shock geometry '
      'response for the global closure consumer',
      source_closure=source,
      frontier_request=request,
      consumed_target=target,
      boundary_condition=boundary_condition,
      shock_geometry_response=geometry_response,
      handoff_lineage_verified=True,
      global_consumer_invoked=True,
      fresh_global_solve_verified=False,
      target_consumption_verified=target_consumed,
      target_geometry_consumption_verified=target_geometry_consumed,
    )
  ####
  baseline_norm = float(handoff.final_residual_norm)
  reference_points = tuple(
    candidate.global_euler.shock_boundary.shock_points_m
    if candidate.global_euler is not None
    and candidate.global_euler.shock_boundary is not None
    else ()
  )
  if len(reference_points) < 3:
    return _result(
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus.GLOBAL_CONSUMER_FAILURE,
      handoff,
      'fresh global target consumption retained no complete reference shock '
      'geometry for the solver-owned response line search',
      source_closure=source,
      frontier_request=request,
      consumed_target=target,
      boundary_condition=boundary_condition,
      shock_geometry_response=geometry_response,
      handoff_lineage_verified=True,
      global_consumer_invoked=True,
      fresh_global_solve_verified=False,
      target_consumption_verified=target_consumed,
      target_geometry_consumption_verified=target_geometry_consumed,
    )
  ####
  selected_geometry_response: MocEulerShockBoundaryCurveResult | None = None
  selected_geometry_response_scale: float | None = None
  geometry_response_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  state_request: MocReflectedDomainGlobalTwoSidedMovingInterfaceRequest | None = None
  state_result: MocReflectedDomainGlobalTwoSidedMovingInterfaceResult | None = None
  best_norm: float | None = None
  attempted_scales: list[float] = []
  trial_norms: list[float] = []
  attempted_iterations = 0
  state_solver_invoked = False
  last_trial_message = ''
  admitted = False
  for scale in resolved_geometry_response_scales:
    continuation_closure = candidate
    continuation_response: MocEulerShockBoundaryCurveResult | None = geometry_response
    for response_iteration in range(resolved_geometry_response_iterations):
      if continuation_response is None:
        break
      ####
      try:
        trial_geometry_response = (
          _scaled_geometry_response(
            continuation_response,
            reference_points,
            scale,
          )
          if response_iteration == 0
          else continuation_response
        )
        trial_geometry_closure = (
          consume_reflected_domain_global_shock_geometry_response(
            continuation_closure,
            trial_geometry_response,
          )
        )
        corrected_global_euler = trial_geometry_closure.global_euler
        trial_geometry_consumed = bool(
          trial_geometry_closure.converged
          and trial_geometry_closure.physical_closure_verified
          and trial_geometry_closure is not continuation_closure
          and corrected_global_euler is not None
          and corrected_global_euler.shock_boundary is not None
          and corrected_global_euler.shock_boundary is not trial_geometry_response
          and tuple(corrected_global_euler.remeshed_shock_points_m)
          == tuple(trial_geometry_response.shock_points_m)
        )
        trial_geometry_lineage = bool(
          trial_geometry_consumed
          and trial_geometry_closure.source_band is continuation_closure.source_band
          and trial_geometry_closure.global_remesh
          is continuation_closure.global_remesh
          and trial_geometry_closure.source_pressure_target_source
          == continuation_closure.source_pressure_target_source
        )
        if not trial_geometry_consumed or not trial_geometry_lineage:
          last_trial_message = (
            f'geometry response scale {scale:.12g}, iteration '
            f'{response_iteration + 1} did not retain exact '
            'source-band/global-remesh lineage'
          )
          break
        ####
        trial_state_request = replace(
          handoff.two_sided_result.request,
          closure=trial_geometry_closure,
          source=(
            f'{resolved_consumer_id}-state-replay-'
            f'{response_iteration + 1}-v1'
          ),
        )
        state_solver_invoked = True
        trial_state_result = solve_reflected_domain_global_two_sided_moving_interface(
          trial_state_request
        )
        trial_residual = trial_state_result.conservative_residual_result
        trial_audit = trial_state_result.conservative_residual_audit
        trial_response = _response(trial_state_result)
        trial_norm = (
          None
          if trial_residual is None
          else trial_residual.final_residual_norm
        )
        if trial_norm is None or trial_response is None:
          last_trial_message = (
            f'geometry response scale {scale:.12g}, iteration '
            f'{response_iteration + 1} retained no complete conservative '
            'residual norm'
          )
          break
        ####
        numeric_trial_norm = float(trial_norm)
        attempted_iterations += 1
        attempted_scales.append(scale)
        trial_norms.append(numeric_trial_norm)
        trial_baseline_channels = _dimensioned_channel_maxima(
          initial_response,
          trial_state_request,
        )
        trial_refreshed_channels = _dimensioned_channel_maxima(
          trial_response,
          trial_state_request,
        )
        trial_dimensioned_verified = bool(
          trial_baseline_channels is not None
          and trial_refreshed_channels is not None
        )
        trial_dimensioned_descent = _dimensioned_channel_descent(
          trial_baseline_channels,
          trial_refreshed_channels,
        )
        trial_state_lineage = bool(
          trial_state_result.request is trial_state_request
          and trial_state_result.source_closure_fingerprint
          == _fingerprint(trial_geometry_closure)
        )
        trial_signed = _signed_channels_finite(trial_response)
        trial_independent_audit = bool(
          isinstance(trial_audit, MocEulerTwoSidedConservativeResidualAudit)
          and trial_audit.local_consistency_verified
        )
        trial_moving = bool(
          trial_residual is not None
          and trial_residual.converged
          and trial_state_result.status
          is MocReflectedDomainGlobalTwoSidedMovingInterfaceStatus
          .CONVERGED_RESEARCH_INTERFACE
          and trial_state_request.require_interface_motion
          and not trial_state_request.allow_stationary_equilibrium
          and not trial_response.stationary_equilibrium_candidate
          and trial_response.maximum_normal_displacement_m
          > trial_state_request.position_tolerance_m
        )
        trial_descent = _strict_descent(
          baseline_norm,
          numeric_trial_norm,
          trial_state_request.minimum_residual_descent_fraction,
        )
        trial_ready = bool(
          trial_geometry_consumed
          and trial_geometry_lineage
          and trial_dimensioned_verified
          and trial_dimensioned_descent
          and trial_state_lineage
          and trial_signed
          and trial_independent_audit
          and trial_moving
        )
        if best_norm is None or numeric_trial_norm < best_norm:
          best_norm = numeric_trial_norm
          selected_geometry_response = trial_geometry_response
          selected_geometry_response_scale = scale
          geometry_response_closure = trial_geometry_closure
          state_request = trial_state_request
          state_result = trial_state_result
        ####
        if trial_ready and trial_descent:
          selected_geometry_response = trial_geometry_response
          selected_geometry_response_scale = scale
          geometry_response_closure = trial_geometry_closure
          state_request = trial_state_request
          state_result = trial_state_result
          admitted = True
          break
        ####
        last_trial_message = (
          f'geometry response scale {scale:.12g}, iteration '
          f'{response_iteration + 1} retained a valid but non-admitted '
          f'residual ({numeric_trial_norm:.12g} from {baseline_norm:.12g})'
        )
        next_response = trial_response.next_shock_boundary
        if next_response is None:
          break
        ####
        continuation_closure = trial_geometry_closure
        continuation_response = next_response
      except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
        last_trial_message = (
          f'geometry response scale {scale:.12g}, iteration '
          f'{response_iteration + 1} failed during exact geometry/state '
          f'replay: {error}'
        )
        break
      ####
    ####
    if admitted:
      break
    ####
  ####
  if (
    selected_geometry_response is None
    or geometry_response_closure is None
    or state_request is None
    or state_result is None
  ):
    status = (
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus.STATE_REPLAY_FAILURE
      if state_solver_invoked
      else MocReflectedDomainGlobalBoundaryStateJointSolveStatus.GLOBAL_CONSUMER_FAILURE
    )
    return _result(
      status,
      handoff,
      'no bounded solver-owned geometry response scale produced a complete '
      f'joint replay: {last_trial_message}',
      source_closure=source,
      frontier_request=request,
      consumed_target=target,
      boundary_condition=boundary_condition,
      shock_geometry_response=geometry_response,
      geometry_response_scales_attempted=tuple(attempted_scales),
      geometry_response_trial_norms=tuple(trial_norms),
      geometry_response_iterations_attempted=attempted_iterations,
      handoff_lineage_verified=True,
      global_consumer_invoked=True,
      fresh_global_solve_verified=False,
      target_consumption_verified=target_consumed,
      target_geometry_consumption_verified=target_geometry_consumed,
      state_solver_invoked=state_solver_invoked,
      baseline_residual_norm=baseline_norm,
    )
  ####
  shock_geometry_response = selected_geometry_response
  corrected_global_euler = geometry_response_closure.global_euler
  shock_geometry_response_consumed = bool(
    geometry_response_closure.converged
    and geometry_response_closure.physical_closure_verified
    and geometry_response_closure is not candidate
    and corrected_global_euler is not None
    and corrected_global_euler.shock_boundary is not None
    and corrected_global_euler.shock_boundary is not shock_geometry_response
    and tuple(corrected_global_euler.remeshed_shock_points_m)
    == tuple(shock_geometry_response.shock_points_m)
  )
  shock_geometry_response_lineage_verified = bool(
    shock_geometry_response_consumed
    and geometry_response_closure.source_band is candidate.source_band
    and geometry_response_closure.global_remesh is candidate.global_remesh
    and geometry_response_closure.source_pressure_target_source
    == candidate.source_pressure_target_source
  )
  fresh_global_with_geometry = bool(
    fresh_global
    and shock_geometry_response_consumed
    and shock_geometry_response_lineage_verified
  )
  residual = state_result.conservative_residual_result
  audit = state_result.conservative_residual_audit
  response = _response(state_result)
  baseline_dimensioned_channel_maxima = _dimensioned_channel_maxima(
    initial_response,
    state_request,
  )
  refreshed_dimensioned_channel_maxima = _dimensioned_channel_maxima(
    response,
    state_request,
  )
  dimensioned_channels_verified = bool(
    baseline_dimensioned_channel_maxima is not None
    and refreshed_dimensioned_channel_maxima is not None
  )
  dimensioned_channel_descent_verified = _dimensioned_channel_descent(
    baseline_dimensioned_channel_maxima,
    refreshed_dimensioned_channel_maxima,
  )
  state_lineage = bool(
    state_result.request is state_request
    and state_result.source_closure_fingerprint
    == _fingerprint(geometry_response_closure)
  )
  signed = _signed_channels_finite(response)
  independent_audit = bool(
    isinstance(audit, MocEulerTwoSidedConservativeResidualAudit)
    and audit.local_consistency_verified
  )
  moving = bool(
    residual is not None
    and residual.converged
    and state_result.status
    is MocReflectedDomainGlobalTwoSidedMovingInterfaceStatus
    .CONVERGED_RESEARCH_INTERFACE
    and response is not None
    and state_request.require_interface_motion
    and not state_request.allow_stationary_equilibrium
    and not response.stationary_equilibrium_candidate
    and response.maximum_normal_displacement_m > state_request.position_tolerance_m
  )
  refreshed_norm = None if residual is None else residual.final_residual_norm
  if refreshed_norm is None:
    return _result(
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus.RESIDUAL_AUDIT_FAILURE,
      handoff,
      'fresh state replay retained no final conservative residual norm',
      source_closure=source,
      frontier_request=request,
      consumed_target=target,
      boundary_condition=boundary_condition,
      state_request=state_request,
      state_result=state_result,
      conservative_residual_audit=audit,
      shock_geometry_response=shock_geometry_response,
      geometry_response_closure=geometry_response_closure,
      geometry_response_scales_attempted=tuple(attempted_scales),
      geometry_response_trial_norms=tuple(trial_norms),
      geometry_response_iterations_attempted=attempted_iterations,
      handoff_lineage_verified=True,
      global_consumer_invoked=True,
      fresh_global_solve_verified=fresh_global_with_geometry,
      target_consumption_verified=target_consumed,
      target_geometry_consumption_verified=target_geometry_consumed,
      shock_geometry_response_consumed=shock_geometry_response_consumed,
      shock_geometry_response_lineage_verified=shock_geometry_response_lineage_verified,
      baseline_dimensioned_channel_maxima=(
        baseline_dimensioned_channel_maxima or ()
      ),
      refreshed_dimensioned_channel_maxima=(
        refreshed_dimensioned_channel_maxima or ()
      ),
      dimensioned_channels_verified=dimensioned_channels_verified,
      dimensioned_channel_descent_verified=dimensioned_channel_descent_verified,
      state_solver_invoked=True,
      state_lineage_verified=state_lineage,
      signed_residuals_verified=signed,
      moving_state_verified=moving,
      independent_residual_audit_verified=independent_audit,
      baseline_residual_norm=baseline_norm,
    )
  ####
  descent = _strict_descent(
    baseline_norm,
    float(refreshed_norm),
    state_request.minimum_residual_descent_fraction,
  )
  common = dict(
    source_closure=source,
    frontier_request=request,
    consumed_target=target,
    boundary_condition=boundary_condition,
    state_request=state_request,
    state_result=state_result,
    conservative_residual_audit=audit,
    shock_geometry_response=shock_geometry_response,
    geometry_response_closure=geometry_response_closure,
    geometry_response_scale=selected_geometry_response_scale,
    geometry_response_scales_attempted=tuple(attempted_scales),
    geometry_response_trial_norms=tuple(trial_norms),
    geometry_response_iterations_attempted=attempted_iterations,
    handoff_lineage_verified=True,
    global_consumer_invoked=True,
    fresh_global_solve_verified=fresh_global_with_geometry,
    target_consumption_verified=target_consumed,
    target_geometry_consumption_verified=target_geometry_consumed,
    shock_geometry_response_consumed=shock_geometry_response_consumed,
    shock_geometry_response_lineage_verified=shock_geometry_response_lineage_verified,
    baseline_dimensioned_channel_maxima=(
      baseline_dimensioned_channel_maxima or ()
    ),
    refreshed_dimensioned_channel_maxima=(
      refreshed_dimensioned_channel_maxima or ()
    ),
    dimensioned_channels_verified=dimensioned_channels_verified,
    dimensioned_channel_descent_verified=dimensioned_channel_descent_verified,
    state_solver_invoked=True,
    state_lineage_verified=state_lineage,
    signed_residuals_verified=signed,
    moving_state_verified=moving,
    independent_residual_audit_verified=independent_audit,
    residual_descent_verified=descent,
    handoff_consumed=bool(
      state_lineage
      and signed
      and moving
      and shock_geometry_response_consumed
      and shock_geometry_response_lineage_verified
      and dimensioned_channels_verified
      and dimensioned_channel_descent_verified
    ),
    joint_state_update_verified=bool(
      state_lineage
      and signed
      and moving
      and independent_audit
      and shock_geometry_response_consumed
      and shock_geometry_response_lineage_verified
      and dimensioned_channels_verified
      and dimensioned_channel_descent_verified
    ),
    baseline_residual_norm=baseline_norm,
    refreshed_residual_norm=float(refreshed_norm),
  )
  if (
    not signed
    or not independent_audit
    or not moving
    or not state_lineage
    or not dimensioned_channels_verified
    or not dimensioned_channel_descent_verified
  ):
    return _result(
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus.RESIDUAL_AUDIT_FAILURE,
      handoff,
      'fresh global target consumption completed, but the replayed '
      'conservative state did not pass every independent or dimensioned '
      'channel audit gate',
      **common,
    )
  ####
  if not descent:
    return _result(
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus.RESIDUAL_DESCENT_FAILURE,
      handoff,
      'fresh global/stateful consumption completed, but the independently '
      'remeasured conservative residual did not strictly descend from the '
      f'retained baseline ({baseline_norm:.12g} -> {float(refreshed_norm):.12g})',
      **common,
    )
  ####
  return _result(
    MocReflectedDomainGlobalBoundaryStateJointSolveStatus
    .CONVERGED_RESEARCH_JOINT_STATE_UPDATE,
    handoff,
    'fresh global target consumption and independently audited conservative '
    'state replay achieved strict residual descent; canonical coupling and '
    'production gates remain closed',
    **common,
  )
####
