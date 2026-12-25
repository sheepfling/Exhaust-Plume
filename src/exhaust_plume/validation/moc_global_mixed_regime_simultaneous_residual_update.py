"""Research-only simultaneous update from a complete residual response matrix.

The mixed-regime closure work previously had two separate seams: a signed
five-channel frontier direction and a 35-channel response-space line search.
This module joins those contracts without pretending that a response matrix is
already a canonical free-boundary Jacobian.  It consumes independently
replayed response columns, solves for all retained controls in one bounded
regularized update, and checks every complete residual channel at once.

The output is an update proposal, not a field solve.  It therefore remains
below the canonical/global and production ceilings until a solver-owned
moving-frame, free-boundary, downstream-state, and incoming-characteristic
operator consumes the proposal and re-solves the physical field.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import Enum
from hashlib import sha256
import os
import json
from math import fsum, isfinite, sqrt
from types import MappingProxyType
from typing import Any, Sequence

from scipy.optimize import linprog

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
from exhaust_plume.validation.moc_global_mixed_regime_frontier_residual_exchange import (
  FRONTIER_RESIDUAL_FRAME_ID,
  FRONTIER_RESIDUAL_COMPONENT_NAMES,
  FRONTIER_RESIDUAL_COMPONENT_UNITS,
  FRONTIER_RESIDUAL_GEOMETRY_DIRECTION_MODES,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualPacket,
  audit_reflected_domain_global_mixed_regime_frontier_residual_exchange,
  build_reflected_domain_global_mixed_regime_frontier_residual_packet,
  run_reflected_domain_global_mixed_regime_frontier_residual_exchange,
)
from exhaust_plume.validation.moc_global_mixed_regime_full_residual_vector_closure import (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS,
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS,
  MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAudit,
  MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest,
  MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  audit_reflected_domain_global_mixed_regime_full_residual_vector_geometry_probe,
  run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_probe,
)
from exhaust_plume.validation.moc_global_mixed_regime_joint_state_frontier_feedback import (
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackRequest,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
  audit_reflected_domain_global_mixed_regime_joint_state_frontier_feedback,
  run_reflected_domain_global_mixed_regime_joint_state_frontier_feedback,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state import (
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state_update import (
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest,
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult,
  run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update,
)
from exhaust_plume.validation.moc_global_mixed_regime_shock_frontier_refinement import (
  MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementCase,
  run_reflected_domain_global_mixed_regime_shock_frontier_step,
)


__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIMULTANEOUS_RESIDUAL_UPDATE_OPERATOR_ID',
  'SIMULTANEOUS_RESIDUAL_CHANNELS',
  'SIMULTANEOUS_PHYSICAL_RESIDUAL_CHANNELS',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeStatus',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeRequest',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn',
  'build_reflected_domain_global_mixed_regime_characteristic_pressure_correction_response_column',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateProposal',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAudit',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveStatus',
  'MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult',
  'MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeStatus',
  'MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeResult',
  'build_reflected_domain_global_mixed_regime_simultaneous_residual_update_request',
  'run_reflected_domain_global_mixed_regime_simultaneous_state_profile_probe',
  'audit_reflected_domain_global_mixed_regime_simultaneous_state_profile_probe',
  'run_reflected_domain_global_mixed_regime_simultaneous_residual_update',
  'audit_reflected_domain_global_mixed_regime_simultaneous_residual_update',
  'run_reflected_domain_global_mixed_regime_simultaneous_physical_resolve',
  'run_reflected_domain_global_mixed_regime_physical_response_probe',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIMULTANEOUS_RESIDUAL_UPDATE_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-simultaneous-residual-update-v1'
)
SIMULTANEOUS_RESIDUAL_CHANNELS = (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS
)
SIMULTANEOUS_PHYSICAL_RESIDUAL_CHANNELS = (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS
)


class MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus(
  str,
  Enum,
):
  """Typed outcomes of the bounded simultaneous response solve."""

  CONVERGED_RESEARCH_SIMULTANEOUS_UPDATE = (
    'converged-research-simultaneous-residual-update'
  )
  OPEN_COMPONENTWISE_ADMISSION = (
    'simultaneous-residual-update-open-componentwise-admission'
  )
  INVALID_INPUT = 'invalid_input'
  RESPONSE_MATRIX_FAILURE = 'simultaneous-residual-update-response-matrix-failure'
  PREDICTED_RESIDUAL_FAILURE = (
    'simultaneous-residual-update-predicted-residual-failure'
  )
  MIXED_CHARACTERISTIC_BOUNDARY_REQUIRED = (
    'simultaneous-residual-update-mixed-characteristic-boundary-required'
  )
  MIXED_CHARACTERISTIC_BOUNDARY_AUDIT_REQUIRED = (
    'simultaneous-residual-update-mixed-characteristic-boundary-audit-required'
  )
  MIXED_BOUNDARY_RESIDUAL_REQUIRED = (
    'simultaneous-residual-update-mixed-boundary-residual-required'
  )
  MIXED_BOUNDARY_RESIDUAL_AUDIT_REQUIRED = (
    'simultaneous-residual-update-mixed-boundary-residual-audit-required'
  )
  MIXED_BOUNDARY_RESIDUAL_LINEAGE_FAILURE = (
    'simultaneous-residual-update-mixed-boundary-residual-lineage-failure'
  )
####


class MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of deterministic proposal replay."""

  VERIFIED_RESEARCH_SIMULTANEOUS_UPDATE = (
    'verified-research-simultaneous-residual-update'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'simultaneous-residual-update-replay-failure'
  LINEAGE_FAILURE = 'simultaneous-residual-update-lineage-failure'
####


class MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveStatus(
  str,
  Enum,
):
  """Typed outcomes of consuming a simultaneous proposal physically."""

  CONVERGED_RESEARCH_SIMULTANEOUS_PHYSICAL_RESOLVE = (
    'converged-research-simultaneous-physical-resolve'
  )
  COMPLETED_RESEARCH_SIMULTANEOUS_PHYSICAL_RESOLVE_WITH_OPEN_RESIDUAL = (
    'completed-research-simultaneous-physical-resolve-with-open-residual'
  )
  INVALID_INPUT = 'invalid_input'
  CONTROL_COMBINATION_FAILURE = (
    'simultaneous-physical-resolve-control-combination-failure'
  )
  PHYSICAL_RESOLVE_FAILURE = (
    'simultaneous-physical-resolve-physical-field-failure'
  )
  COMPLETE_VECTOR_RECHECK_FAILURE = (
    'simultaneous-physical-resolve-complete-vector-recheck-failure'
  )
  COUPLED_STATE_UPDATE_FAILURE = (
    'simultaneous-physical-resolve-coupled-state-update-failure'
  )
####


class MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeStatus(str, Enum):
  """Outcomes for an audited, non-promoting physical response measurement."""

  VERIFIED_RESEARCH_PHYSICAL_RESPONSE_PROBE = (
    'verified-research-simultaneous-physical-response-probe'
  )
  OPEN_PHYSICAL_RESPONSE_PROBE = (
    'simultaneous-physical-response-probe-open'
  )
  INVALID_INPUT = 'invalid_input'
####


class MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeStatus(
  str,
  Enum,
):
  """Outcomes of a full-vector state-profile response measurement."""

  CONVERGED_RESEARCH_STATE_PROFILE_PROBE = (
    'converged-research-simultaneous-state-profile-probe'
  )
  INVALID_INPUT = 'invalid_input'
  STATE_UPDATE_FAILURE = 'simultaneous-state-profile-probe-state-update-failure'
  COMPLETE_VECTOR_FAILURE = (
    'simultaneous-state-profile-probe-complete-vector-failure'
  )
####


class MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAuditStatus(
  str,
  Enum,
):
  """Outcomes of a deterministic state-profile response replay."""

  VERIFIED_RESEARCH_STATE_PROFILE_PROBE = (
    'verified-research-simultaneous-state-profile-probe'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'simultaneous-state-profile-probe-replay-failure'
  LINEAGE_FAILURE = 'simultaneous-state-profile-probe-lineage-failure'
####


def _digest(value: object, name: str) -> str:
  if not isinstance(value, str) or len(value) != 64 or any(
      character not in '0123456789abcdef' for character in value
  ):
    raise ValueError(f'{name} must be a lowercase SHA-256 digest')
  ####
  return value
####


def _positive(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _nonnegative(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric < 0.0:
    raise ValueError(f'{name} must be finite and nonnegative')
  ####
  return numeric
####


def _vector(
  value: Sequence[float],
  name: str,
  *,
  length: int | None = len(SIMULTANEOUS_RESIDUAL_CHANNELS),
) -> tuple[float, ...]:
  try:
    result = tuple(float(item) for item in value)
  except (TypeError, ValueError) as error:
    raise TypeError(f'{name} must contain numeric values') from error
  ####
  if not result or (length is not None and len(result) != length):
    raise ValueError(
      f'{name} must contain {length} channels'
      if length is not None
      else f'{name} must contain at least one channel'
    )
  ####
  if any(not isfinite(item) or item < 0.0 for item in result):
    raise ValueError(f'{name} must contain finite, nonnegative values')
  ####
  return result
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeRequest:
  """One measured profile-direction control on an exact full-vector frame."""

  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState
  profile_gain: float
  profile_orientation: int = 1
  profile_direction_mode: str = 'signed-residual'
  require_signed_residual_direction_admission: bool = False
  coupled_state_update_options: Mapping[str, Any] | None = None
  downstream_state_profile_response_options: Mapping[str, Any] | None = None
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

  def __post_init__(self) -> None:
    if not isinstance(
      self.response,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
    ) or not self.response.converged or self.response.source_closure is None:
      raise ValueError(
        'response must be an independently verified full-vector geometry response'
      )
    ####
    if not isinstance(
      self.source_state,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ) or not self.source_state.state_available:
      raise ValueError('source_state must retain an available solver-owned state')
    ####
    if self.source_state.source_closure is not self.response.source_closure:
      raise ValueError(
        'source_state must retain the exact geometry-response source closure'
      )
    ####
    gain = _positive(self.profile_gain, 'profile_gain')
    if gain > 1.0:
      raise ValueError('profile_gain must be no greater than one')
    ####
    orientation = self.profile_orientation
    if isinstance(orientation, bool) or not isinstance(orientation, int) or orientation not in (-1, 1):
      raise ValueError('profile_orientation must be -1 or 1')
    ####
    profile_direction_mode = str(self.profile_direction_mode)
    if profile_direction_mode not in {
      'signed-residual',
      'audited-downstream-state-profile',
    }:
      raise ValueError(
        "profile_direction_mode must be 'signed-residual' or "
        "'audited-downstream-state-profile'"
      )
    ####
    if not isinstance(self.require_signed_residual_direction_admission, bool):
      raise TypeError('require_signed_residual_direction_admission must be a bool')
    ####
    options = self.coupled_state_update_options
    if options is not None and not isinstance(options, Mapping):
      raise TypeError('coupled_state_update_options must be a mapping')
    ####
    resolved_options = dict(options or {})
    reserved = {
      'source_state',
      'reference_total_temperature_K',
      'use_physical_centerline_boundary_equation',
      'consume_signed_residual_state_profile_direction',
      'signed_state_profile_direction_gain',
      'signed_state_profile_direction_orientation',
      'consume_audited_state_profile_jacobian',
      'state_profile_jacobian_options',
      'consume_audited_downstream_state_profile_response',
      'downstream_state_profile_response_options',
      'consume_audited_mixed_field_direction',
      'mixed_field_direction_options',
      'consume_mixed_field_reconciliation',
      'mixed_field_reconciliation_options',
      'mixed_characteristic_boundary',
      'mixed_characteristic_boundary_audit',
      'mixed_boundary_residual',
      'mixed_boundary_residual_audit',
      'require_signed_residual_direction_admission',
    }
    collisions = tuple(sorted(reserved.intersection(resolved_options)))
    if collisions:
      raise ValueError(
        'coupled_state_update_options cannot override state-profile probe '
        'controls: ' + ', '.join(collisions)
      )
    ####
    downstream_options = self.downstream_state_profile_response_options
    if downstream_options is not None and not isinstance(
      downstream_options,
      Mapping,
    ):
      raise TypeError(
        'downstream_state_profile_response_options must be a mapping'
      )
    ####
    resolved_downstream_options = dict(downstream_options or {})
    if profile_direction_mode == 'signed-residual' and resolved_downstream_options:
      raise ValueError(
        'downstream_state_profile_response_options require the audited '
        'downstream profile direction mode'
      )
    ####
    if profile_direction_mode == 'audited-downstream-state-profile':
      if 'source_state' in resolved_downstream_options:
        raise ValueError(
          'downstream_state_profile_response_options cannot override source_state'
        )
      ####
      supplied_limit = resolved_downstream_options.setdefault(
        'coefficient_limit',
        gain,
      )
      if float(supplied_limit) != gain:
        raise ValueError(
          'downstream response coefficient_limit must match profile_gain'
        )
      ####
      resolved_downstream_options['coefficient_limit'] = gain
    ####
    resolved_options.setdefault(
      'downstream_options',
      dict(self.response.request.downstream_options or {}),
    )
    if not isinstance(
      self.mixed_characteristic_boundary,
      MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
    ) and self.mixed_characteristic_boundary is not None:
      raise TypeError('mixed_characteristic_boundary must be a typed result')
    ####
    if not isinstance(
      self.mixed_characteristic_boundary_audit,
      MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit,
    ) and self.mixed_characteristic_boundary_audit is not None:
      raise TypeError('mixed_characteristic_boundary_audit must be a typed audit')
    ####
    if (self.mixed_characteristic_boundary is None) != (
      self.mixed_characteristic_boundary_audit is None
    ):
      raise ValueError(
        'mixed_characteristic_boundary and its audit must be supplied together'
      )
    ####
    if not isinstance(
      self.mixed_boundary_residual,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
    ) and self.mixed_boundary_residual is not None:
      raise TypeError('mixed_boundary_residual must be a typed result')
    ####
    if not isinstance(
      self.mixed_boundary_residual_audit,
      MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit,
    ) and self.mixed_boundary_residual_audit is not None:
      raise TypeError('mixed_boundary_residual_audit must be a typed audit')
    ####
    if (self.mixed_boundary_residual is None) != (
      self.mixed_boundary_residual_audit is None
    ):
      raise ValueError(
        'mixed_boundary_residual and its audit must be supplied together'
      )
    ####
    object.__setattr__(self, 'profile_gain', gain)
    object.__setattr__(self, 'profile_orientation', orientation)
    object.__setattr__(self, 'profile_direction_mode', profile_direction_mode)
    object.__setattr__(
      self,
      'coupled_state_update_options',
      MappingProxyType(resolved_options),
    )
    object.__setattr__(
      self,
      'downstream_state_profile_response_options',
      MappingProxyType(resolved_downstream_options),
    )
  ####

  def as_report(self) -> dict[str, Any]:
    response = self.response
    assert response.source_closure is not None
    return {
      'operator_id': (
        'op.moc.reflected-domain.global-mixed-regime-'
        'simultaneous-state-profile-probe-v1'
      ),
      'source_closure_fingerprint': (
        moc_reflected_domain_global_physical_closure_fingerprint(
          response.source_closure
        )
      ),
      'source_state_fingerprint': (
        self.source_state.source_closure_fingerprint
      ),
      'profile_gain': self.profile_gain,
      'profile_orientation': self.profile_orientation,
      'profile_direction_mode': self.profile_direction_mode,
      'require_signed_residual_direction_admission': (
        self.require_signed_residual_direction_admission
      ),
      'coupled_state_update_options': dict(
        self.coupled_state_update_options or {}
      ),
      'downstream_state_profile_response_options': dict(
        self.downstream_state_profile_response_options or {}
      ),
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
      'physical_centerline_boundary_equation_requested': bool(
        response.request is not None
        and response.request.use_physical_centerline_boundary_equation
      ),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult:
  """Measured full-vector response of one solver-owned profile direction."""

  status: MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeStatus
  request: MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeRequest | None
  coupled_state_update: (
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult | None
  ) = None
  complete_vector_feedback: (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult | None
  ) = None
  complete_vector_feedback_audit: (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit | None
  ) = None
  baseline_residual_vector: tuple[float, ...] = ()
  response_residual_vector: tuple[float, ...] = ()
  independently_replayed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeStatus,
    ):
      raise TypeError('status must be a typed state-profile probe status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeRequest,
    ):
      raise TypeError('request must be a typed state-profile probe request')
    ####
    if self.coupled_state_update is not None and not isinstance(
      self.coupled_state_update,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult,
    ):
      raise TypeError('coupled_state_update must be a typed result')
    ####
    if self.complete_vector_feedback is not None and not isinstance(
      self.complete_vector_feedback,
      MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
    ):
      raise TypeError('complete_vector_feedback must be a typed result')
    ####
    if self.complete_vector_feedback_audit is not None and not isinstance(
      self.complete_vector_feedback_audit,
      MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
    ):
      raise TypeError('complete_vector_feedback_audit must be a typed audit')
    ####
    vector_length = (
      None
      if self.request is None
      else len(self.request.response.baseline_residual_vector)
    )
    baseline = (
      ()
      if not self.baseline_residual_vector
      else _vector(
        self.baseline_residual_vector,
        'baseline_residual_vector',
        length=vector_length,
      )
    )
    response = (
      ()
      if not self.response_residual_vector
      else _vector(
        self.response_residual_vector,
        'response_residual_vector',
        length=len(baseline) if baseline else None,
      )
    )
    if not isinstance(self.independently_replayed, bool):
      raise TypeError('independently_replayed must be a bool')
    ####
    object.__setattr__(self, 'baseline_residual_vector', baseline)
    object.__setattr__(self, 'response_residual_vector', response)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    update = self.coupled_state_update
    selected = None if update is None else update.selected_state
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeStatus
      .CONVERGED_RESEARCH_STATE_PROFILE_PROBE
      and self.request is not None
      and update is not None
      and update.source_lineage_verified
      and update.state_update_consumed
      and update.candidate_vectors_consistent
      and update.independent_replays_verified
      and selected is not None
      and selected.state_available
      and update.selected_state_audit is not None
      and update.selected_state_audit.converged
      and self.complete_vector_feedback is not None
      and self.complete_vector_feedback_audit is not None
      and self.complete_vector_feedback_audit.converged
      and self.complete_vector_feedback.independent_audit_verified
      and self.baseline_residual_vector
      and self.response_residual_vector
      and self.independently_replayed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        'op.moc.reflected-domain.global-mixed-regime-'
        'simultaneous-state-profile-probe-v1'
      ),
      'status': self.status.value,
      'converged': self.converged,
      'request': None if self.request is None else self.request.as_report(),
      'coupled_state_update': (
        None
        if self.coupled_state_update is None
        else self.coupled_state_update.as_report()
      ),
      'complete_vector_feedback': (
        None
        if self.complete_vector_feedback is None
        else self.complete_vector_feedback.as_report()
      ),
      'complete_vector_feedback_audit': (
        None
        if self.complete_vector_feedback_audit is None
        else self.complete_vector_feedback_audit.as_report()
      ),
      'baseline_residual_vector': self.baseline_residual_vector,
      'response_residual_vector': self.response_residual_vector,
      'residual_delta': tuple(
        after - before
        for before, after in zip(
          self.baseline_residual_vector,
          self.response_residual_vector,
          strict=True,
        )
      ) if self.baseline_residual_vector and self.response_residual_vector else (),
      'independently_replayed': self.independently_replayed,
      'research_only': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit:
  """Independent replay result for a state-profile response measurement."""

  status: MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult | None
  request_replayed: bool = False
  response_replayed: bool = False
  independent_replay_verified: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAuditStatus,
    ):
      raise TypeError('status must be a typed state-profile probe audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult,
    ):
      raise TypeError('candidate must be a typed state-profile probe result')
    ####
    for name in (
      'request_replayed',
      'response_replayed',
      'independent_replay_verified',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAuditStatus
      .VERIFIED_RESEARCH_STATE_PROFILE_PROBE
      and self.candidate is not None
      and self.candidate.converged
      and self.request_replayed
      and self.response_replayed
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'response_replayed': self.response_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'research_only': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def _fingerprint(payload: object) -> str:
  serialized = json.dumps(
    payload,
    sort_keys=True,
    separators=(',', ':'),
    ensure_ascii=True,
    default=str,
  )
  return sha256(serialized.encode('utf-8')).hexdigest()
####


def _componentwise_comparison(
  baseline: tuple[float, ...],
  predicted: tuple[float, ...],
) -> tuple[bool, bool]:
  tolerance = 1.0e-12
  non_worsening = all(
    after <= before + tolerance * max(1.0, abs(before))
    for before, after in zip(baseline, predicted, strict=True)
  )
  strict = any(
    after < before - tolerance * max(1.0, abs(before))
    for before, after in zip(baseline, predicted, strict=True)
  )
  return bool(non_worsening), bool(strict)
####


def _componentwise_worsening_indices(
  baseline: tuple[float, ...],
  predicted: tuple[float, ...],
) -> tuple[int, ...]:
  tolerance = 1.0e-12
  return tuple(
    index
    for index, (before, after) in enumerate(
      zip(baseline, predicted, strict=True)
    )
    if after > before + tolerance * max(1.0, abs(before))
  )
####


def _strict_descent_indices(
  baseline: tuple[float, ...],
  predicted: tuple[float, ...],
) -> tuple[int, ...]:
  tolerance = 1.0e-12
  return tuple(
    index
    for index, (before, after) in enumerate(
      zip(baseline, predicted, strict=True)
    )
    if after < before - tolerance * max(1.0, abs(before))
  )
####


def _norm(vector: Sequence[float]) -> float:
  return sqrt(fsum(float(value) * float(value) for value in vector))
####


def _rank(columns: Sequence[tuple[float, ...]]) -> int:
  """Estimate independent response-column rank with scale-aware Gram-Schmidt."""

  basis: list[list[float]] = []
  for column in columns:
    work = [float(value) for value in column]
    original_scale = max((abs(value) for value in work), default=0.0)
    tolerance = 1.0e-10 * max(original_scale, 1.0e-300)
    for prior in basis:
      projection = fsum(
        value * reference
        for value, reference in zip(work, prior, strict=True)
      )
      for index, reference in enumerate(prior):
        work[index] -= projection * reference
      ####
    ####
    magnitude = _norm(work)
    if magnitude <= tolerance:
      continue
    ####
    basis.append([value / magnitude for value in work])
  ####
  return len(basis)
####


def _solve_regularized_coefficients(
  baseline: tuple[float, ...],
  deltas: tuple[tuple[float, ...], ...],
  regularization: float,
  coefficient_limits: tuple[float, ...],
  coefficient_lower_bounds: tuple[float, ...],
) -> tuple[tuple[float, ...], float]:
  """Solve a small bounded normal system without adding a numeric dependency."""

  count = len(deltas)
  if count == 0:
    raise ValueError('at least one response column is required')
  ####
  matrix = [
    [
      fsum(
        left[channel] * right[channel]
        for channel in range(len(baseline))
      ) + (regularization if row == column else 0.0)
      for column, right in enumerate(deltas)
    ]
    for row, left in enumerate(deltas)
  ]
  rhs = [
    -fsum(delta[channel] * baseline[channel] for channel in range(len(baseline)))
    for delta in deltas
  ]
  augmented = [
    [float(value) for value in row] + [float(rhs_value)]
    for row, rhs_value in zip(matrix, rhs, strict=True)
  ]
  for pivot in range(count):
    pivot_row = max(
      range(pivot, count),
      key=lambda row: abs(augmented[row][pivot]),
    )
    if abs(augmented[pivot_row][pivot]) <= 1.0e-18:
      raise ValueError('simultaneous response normal system is singular')
    ####
    if pivot_row != pivot:
      augmented[pivot], augmented[pivot_row] = (
        augmented[pivot_row],
        augmented[pivot],
      )
    ####
    pivot_value = augmented[pivot][pivot]
    augmented[pivot] = [value / pivot_value for value in augmented[pivot]]
    for row in range(count):
      if row == pivot:
        continue
      ####
      factor = augmented[row][pivot]
      if factor == 0.0:
        continue
      ####
      augmented[row] = [
        current - factor * pivot_current
        for current, pivot_current in zip(
          augmented[row],
          augmented[pivot],
          strict=True,
        )
      ]
    ####
  ####
  coefficients = tuple(
    max(
      coefficient_lower_bounds[index],
      min(coefficient_limits[index], augmented[index][-1]),
    )
    for index in range(count)
  )
  residual = _norm(tuple(
    fsum(
      matrix[row][column] * coefficients[column]
      for column in range(count)
    ) - rhs[row]
    for row in range(count)
  ))
  if not isfinite(residual):
    raise ValueError('simultaneous response normal-system residual is not finite')
  ####
  return coefficients, residual
####


def _normal_system_residual(
  baseline: tuple[float, ...],
  deltas: tuple[tuple[float, ...], ...],
  regularization: float,
  coefficients: tuple[float, ...],
) -> float:
  """Return the residual of the regularized response normal system."""

  residual = _norm(tuple(
    fsum(
      deltas[row][channel]
      * fsum(
        coefficients[column] * deltas[column][channel]
        for column in range(len(deltas))
      )
      for channel in range(len(baseline))
    )
    + regularization * coefficients[row]
    + fsum(
      deltas[row][channel] * baseline[channel]
      for channel in range(len(baseline))
    )
    for row in range(len(deltas))
  ))
  if not isfinite(residual):
    raise ValueError('simultaneous response normal-system residual is not finite')
  ####
  return residual
####


def _bounded_componentwise_candidate(
  baseline: tuple[float, ...],
  deltas: tuple[tuple[float, ...], ...],
  coefficient_limits: tuple[float, ...],
  coefficient_lower_bounds: tuple[float, ...],
) -> tuple[float, ...] | None:
  """Find the best bounded linear response that cannot worsen any channel.

  The linear program minimizes the sum of normalized predicted residuals while
  constraining every prediction to ``[0, abs(baseline)]``.  This is the exact
  component-wise admission envelope used by the proposal gate, without
  enumerating an exponential number of channel-boundary vertices.
  """

  control_count = len(deltas)
  if (
    not control_count
    or len(coefficient_limits) != control_count
    or len(coefficient_lower_bounds) != control_count
  ):
    raise ValueError('bounded response controls and limits must align')
  ####
  channel_count = len(baseline)
  if any(len(column) != channel_count for column in deltas):
    raise ValueError('bounded response columns must match the baseline length')
  ####
  scales = tuple(
    abs(value) if abs(value) > 1.0e-15 else 1.0
    for value in baseline
  )
  objective = tuple(
    fsum(column[channel] / scales[channel] for channel in range(channel_count))
    for column in deltas
  )
  inequalities: list[tuple[float, ...]] = []
  bounds: list[float] = []
  for channel, baseline_value in enumerate(baseline):
    channel_delta = tuple(column[channel] for column in deltas)
    # 0 <= baseline + delta * coefficient <= abs(baseline).
    inequalities.append(channel_delta)
    bounds.append(abs(baseline_value) - baseline_value)
    inequalities.append(tuple(-value for value in channel_delta))
    bounds.append(baseline_value)
  ####
  try:
    result = linprog(
      c=objective,
      A_ub=inequalities,
      b_ub=bounds,
      bounds=tuple(zip(coefficient_lower_bounds, coefficient_limits, strict=True)),
      method='highs',
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError):
    return None
  ####
  if not result.success or result.x is None:
    return None
  ####
  candidate = tuple(float(value) for value in result.x)
  if len(candidate) != control_count or any(not isfinite(value) for value in candidate):
    return None
  ####
  return candidate
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn:
  """One independently replayed complete-vector response column."""

  control_id: str
  update_mode: str
  displacement_m: tuple[float, ...]
  baseline_residual_vector: tuple[float, ...]
  response_residual_vector: tuple[float, ...]
  source_closure_fingerprint: str
  probe_index: int | None = None
  state_profile_gain: float | None = None
  state_profile_probe: (
    MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult | None
  ) = None
  state_profile_probe_audit: (
    MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit | None
  ) = None
  pressure_correction_fraction: float | None = None
  pressure_correction_baseline_feedback: (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult | None
  ) = None
  pressure_correction_baseline_audit: (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit | None
  ) = None
  pressure_correction_feedback: (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult | None
  ) = None
  pressure_correction_feedback_audit: (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit | None
  ) = None

  def __post_init__(self) -> None:
    control_id = str(self.control_id)
    if not control_id:
      raise ValueError('control_id must be non-empty')
    ####
    update_mode = str(self.update_mode)
    if update_mode not in {
      'normal',
      'attachment-tangent',
      'state-profile',
      'pressure-correction',
    }:
      raise ValueError(
        "update_mode must be 'normal', 'attachment-tangent', 'state-profile', "
        "or 'pressure-correction'"
      )
    ####
    displacement = tuple(float(value) for value in self.displacement_m)
    if any(not isfinite(value) for value in displacement):
      raise ValueError('displacement_m must contain finite values')
    ####
    if update_mode == 'attachment-tangent' and len(displacement) != 1:
      raise ValueError(
        'attachment-tangent response columns require one signed displacement'
      )
    ####
    if update_mode == 'normal' and not displacement:
      raise ValueError('normal response columns require dimensioned displacements')
    ####
    state_profile_gain = self.state_profile_gain
    state_profile_probe = self.state_profile_probe
    state_profile_probe_audit = self.state_profile_probe_audit
    if update_mode == 'state-profile':
      if displacement:
        raise ValueError('state-profile response columns do not use metre displacements')
      ####
      state_profile_gain = _positive(state_profile_gain, 'state_profile_gain')
      if state_profile_gain > 1.0:
        raise ValueError('state_profile_gain must be no greater than one')
      ####
      if not isinstance(
        state_profile_probe,
        MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult,
      ) or not state_profile_probe.converged:
        raise ValueError(
          'state-profile response columns require a converged measured probe'
        )
      ####
      if not isinstance(
        state_profile_probe_audit,
        MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit,
      ) or not state_profile_probe_audit.converged:
        raise ValueError(
          'state-profile response columns require an independently replayed probe audit'
        )
      ####
      if state_profile_probe_audit.candidate is not state_profile_probe:
        raise ValueError('state-profile probe audit must audit the retained probe')
      ####
      if state_profile_probe.request is None:
        raise ValueError('state-profile probe must retain its request')
      ####
      if state_profile_probe.request.profile_gain != state_profile_gain:
        raise ValueError('state_profile_gain must match the measured probe gain')
      ####
      if state_profile_probe.baseline_residual_vector != tuple(
        float(value) for value in self.baseline_residual_vector
      ):
        raise ValueError(
          'state-profile probe baseline must match the response column baseline'
        )
      ####
      if state_profile_probe.response_residual_vector != tuple(
        float(value) for value in self.response_residual_vector
      ):
        raise ValueError(
          'state-profile probe response must match the response column vector'
        )
      ####
      if (
        state_profile_probe.request.response.source_closure is None
        or moc_reflected_domain_global_physical_closure_fingerprint(
          state_profile_probe.request.response.source_closure
        ) != self.source_closure_fingerprint
      ):
        raise ValueError(
          'state-profile probe must retain the exact response source closure'
        )
      ####
    elif (
      state_profile_gain is not None
      or state_profile_probe is not None
      or state_profile_probe_audit is not None
    ):
      raise ValueError(
        'state-profile probe fields are valid only for state-profile controls'
      )
    ####
    pressure_fraction = self.pressure_correction_fraction
    pressure_baseline = self.pressure_correction_baseline_feedback
    pressure_baseline_audit = self.pressure_correction_baseline_audit
    pressure_feedback = self.pressure_correction_feedback
    pressure_feedback_audit = self.pressure_correction_feedback_audit
    if update_mode == 'pressure-correction':
      if displacement:
        raise ValueError(
          'pressure-correction response columns do not use metre displacements'
        )
      ####
      pressure_fraction = _positive(
        pressure_fraction,
        'pressure_correction_fraction',
      )
      if pressure_fraction > 1.0:
        raise ValueError('pressure_correction_fraction must be no greater than one')
      ####
      for name, value, expected in (
        (
          'pressure_correction_baseline_feedback',
          pressure_baseline,
          MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
        ),
        (
          'pressure_correction_baseline_audit',
          pressure_baseline_audit,
          MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
        ),
        (
          'pressure_correction_feedback',
          pressure_feedback,
          MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
        ),
        (
          'pressure_correction_feedback_audit',
          pressure_feedback_audit,
          MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
        ),
      ):
        if not isinstance(value, expected):
          raise ValueError(
            f'pressure-correction columns require typed {name} evidence'
          )
        ####
      ####
      assert pressure_baseline is not None
      assert pressure_baseline_audit is not None
      assert pressure_feedback is not None
      assert pressure_feedback_audit is not None
      if (
        pressure_baseline_audit.candidate is not pressure_baseline
        or pressure_feedback_audit.candidate is not pressure_feedback
        or not pressure_baseline_audit.converged
        or not pressure_feedback_audit.converged
        or not pressure_baseline.feedback_completed
        or not pressure_feedback.feedback_completed
        or not pressure_baseline.independent_audit_verified
        or not pressure_feedback.independent_audit_verified
      ):
        raise ValueError(
          'pressure-correction audits must replay their retained feedback runs'
        )
      ####
      baseline_request = pressure_baseline.request
      corrected_request = pressure_feedback.request
      if baseline_request is None or corrected_request is None:
        raise ValueError(
          'pressure-correction feedback must retain both exact requests'
        )
      ####
      if (
        baseline_request.consume_characteristic_pressure_correction
        or baseline_request.recheck_after_characteristic_pressure_correction
        or dict(
          baseline_request.characteristic_pressure_correction_options or {}
        )
      ):
        raise ValueError(
          'pressure-correction baseline must disable the correction consumer'
        )
      ####
      if (
        not corrected_request.consume_characteristic_pressure_correction
        or not corrected_request.recheck_after_characteristic_pressure_correction
      ):
        raise ValueError(
          'pressure-correction response must consume and recheck the correction'
        )
      ####
      if (
        corrected_request.source_closure is not baseline_request.source_closure
        or replace(
          corrected_request,
          consume_characteristic_pressure_correction=False,
          characteristic_pressure_correction_options=None,
          recheck_after_characteristic_pressure_correction=False,
        ).as_report() != baseline_request.as_report()
      ):
        raise ValueError(
          'pressure-correction baseline and response must differ only by the '
          'correction consumer and its options on the exact same source request'
        )
      ####
      if (
        not pressure_baseline.iterations
        or not pressure_feedback.iterations
        or not pressure_baseline.iterations[-1].aggregate_residual_vector_verified
        or not pressure_feedback.iterations[-1].aggregate_residual_vector_verified
        or not pressure_feedback.iterations[-1].post_consumer_recheck_verified
        or pressure_feedback.iterations[-1].aggregate_residual_vector_source
        != 'post-consumer-recheck'
      ):
        raise ValueError(
          'pressure-correction response requires a fresh, verified '
          'post-consumer full-vector recheck'
        )
      ####
      selected_correction = (
        pressure_feedback.iterations[-1].characteristic_pressure_correction
      )
      selected_attempt = (
        None
        if selected_correction is None
        else selected_correction.selected_attempt
      )
      if (
        selected_attempt is None
        or not selected_attempt.accepted
        or selected_attempt.pressure_fraction != pressure_fraction
      ):
        raise ValueError(
          'pressure_correction_fraction must match the accepted measured trial'
        )
      ####
      expected_baseline = tuple(
        float(value)
        for value in pressure_baseline.iterations[-1].aggregate_residual_vector
      )
      expected_response = tuple(
        float(value)
        for value in pressure_feedback.iterations[-1].aggregate_residual_vector
      )
      if (
        tuple(float(value) for value in self.baseline_residual_vector)
        != expected_baseline
        or tuple(float(value) for value in self.response_residual_vector)
        != expected_response
      ):
        raise ValueError(
          'pressure-correction response vectors must match their audited feedback runs'
        )
      ####
      if (
        moc_reflected_domain_global_physical_closure_fingerprint(
          baseline_request.source_closure
        ) != self.source_closure_fingerprint
      ):
        raise ValueError(
          'pressure-correction feedback must retain the exact response source closure'
        )
      ####
    elif (
      pressure_fraction is not None
      or pressure_baseline is not None
      or pressure_baseline_audit is not None
      or pressure_feedback is not None
      or pressure_feedback_audit is not None
    ):
      raise ValueError(
        'pressure-correction evidence fields are valid only for '
        'pressure-correction controls'
      )
    ####
    baseline = _vector(
      self.baseline_residual_vector,
      'baseline_residual_vector',
      length=None,
    )
    response = _vector(
      self.response_residual_vector,
      'response_residual_vector',
      length=len(baseline),
    )
    if self.probe_index is not None and (
      isinstance(self.probe_index, bool)
      or not isinstance(self.probe_index, int)
      or self.probe_index < 0
    ):
      raise ValueError('probe_index must be a nonnegative integer when supplied')
    ####
    object.__setattr__(self, 'control_id', control_id)
    object.__setattr__(self, 'update_mode', update_mode)
    object.__setattr__(self, 'displacement_m', displacement)
    object.__setattr__(self, 'state_profile_gain', state_profile_gain)
    object.__setattr__(self, 'pressure_correction_fraction', pressure_fraction)
    object.__setattr__(self, 'baseline_residual_vector', baseline)
    object.__setattr__(self, 'response_residual_vector', response)
    object.__setattr__(
      self,
      'source_closure_fingerprint',
      _digest(self.source_closure_fingerprint, 'source_closure_fingerprint'),
    )
  ####

  @property
  def residual_delta(self) -> tuple[float, ...]:
    return tuple(
      response - baseline
      for baseline, response in zip(
        self.baseline_residual_vector,
        self.response_residual_vector,
        strict=True,
      )
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'control_id': self.control_id,
      'update_mode': self.update_mode,
      'displacement_m': self.displacement_m,
      'state_profile_gain': self.state_profile_gain,
      'baseline_residual_vector': self.baseline_residual_vector,
      'response_residual_vector': self.response_residual_vector,
      'residual_delta': self.residual_delta,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'probe_index': self.probe_index,
      'state_profile_probe': (
        None
        if self.state_profile_probe is None
        else self.state_profile_probe.as_report()
      ),
      'state_profile_probe_audit': (
        None
        if self.state_profile_probe_audit is None
        else self.state_profile_probe_audit.as_report()
      ),
      'pressure_correction_fraction': self.pressure_correction_fraction,
      'pressure_correction_baseline_feedback': (
        None
        if self.pressure_correction_baseline_feedback is None
        else {
          'request': (
            None
            if self.pressure_correction_baseline_feedback.request is None
            else self.pressure_correction_baseline_feedback.request.as_report()
          ),
          'feedback_completed': (
            self.pressure_correction_baseline_feedback.feedback_completed
          ),
          'independent_audit_verified': (
            self.pressure_correction_baseline_feedback.independent_audit_verified
          ),
          'residual_vector': self.baseline_residual_vector,
          'audit_status': (
            None
            if self.pressure_correction_baseline_audit is None
            else self.pressure_correction_baseline_audit.status.value
          ),
        }
      ),
      'pressure_correction_baseline_audit': (
        None
        if self.pressure_correction_baseline_audit is None
        else {
          'converged': self.pressure_correction_baseline_audit.converged,
          'request_replayed': self.pressure_correction_baseline_audit.request_replayed,
          'independent_joint_feedback_verified': (
            self.pressure_correction_baseline_audit.independent_joint_feedback_verified
          ),
        }
      ),
      'pressure_correction_feedback': (
        None
        if self.pressure_correction_feedback is None
        else {
          'request': (
            None
            if self.pressure_correction_feedback.request is None
            else self.pressure_correction_feedback.request.as_report()
          ),
          'feedback_completed': (
            self.pressure_correction_feedback.feedback_completed
          ),
          'independent_audit_verified': (
            self.pressure_correction_feedback.independent_audit_verified
          ),
          'residual_vector': self.response_residual_vector,
          'aggregate_residual_vector_source': (
            self.pressure_correction_feedback.iterations[-1]
            .aggregate_residual_vector_source
            if self.pressure_correction_feedback.iterations
            else None
          ),
          'audit_status': (
            None
            if self.pressure_correction_feedback_audit is None
            else self.pressure_correction_feedback_audit.status.value
          ),
        }
      ),
      'pressure_correction_feedback_audit': (
        None
        if self.pressure_correction_feedback_audit is None
        else {
          'converged': self.pressure_correction_feedback_audit.converged,
          'request_replayed': self.pressure_correction_feedback_audit.request_replayed,
          'independent_joint_feedback_verified': (
            self.pressure_correction_feedback_audit.independent_joint_feedback_verified
          ),
        }
      ),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


def build_reflected_domain_global_mixed_regime_characteristic_pressure_correction_response_column(
  baseline_feedback: (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult
  ),
  baseline_audit: (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit
  ),
  corrected_feedback: (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult
  ),
  corrected_audit: (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit
  ),
  *,
  control_id: str = 'characteristic-pressure-correction',
) -> MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn:
  """Build one exact-source, replayed full-vector pressure response column."""

  if not isinstance(
    baseline_feedback,
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
  ) or not isinstance(
    baseline_audit,
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
  ) or not isinstance(
    corrected_feedback,
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
  ) or not isinstance(
    corrected_audit,
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
  ):
    raise TypeError('pressure response requires typed feedback results and audits')
  ####
  if (
    not baseline_feedback.feedback_completed
    or not corrected_feedback.feedback_completed
    or not baseline_feedback.independent_audit_verified
    or not corrected_feedback.independent_audit_verified
    or not baseline_audit.converged
    or not corrected_audit.converged
    or baseline_audit.candidate is not baseline_feedback
    or corrected_audit.candidate is not corrected_feedback
  ):
    raise ValueError(
      'pressure response requires two completed, independently replayed runs'
    )
  ####
  if (
    not baseline_feedback.iterations
    or not corrected_feedback.iterations
    or baseline_feedback.request is None
    or corrected_feedback.request is None
  ):
    raise ValueError('pressure response feedback must retain requests and iterations')
  ####
  baseline_request = baseline_feedback.request
  corrected_request = corrected_feedback.request
  if (
    baseline_request.consume_characteristic_pressure_correction
    or baseline_request.recheck_after_characteristic_pressure_correction
    or dict(baseline_request.characteristic_pressure_correction_options or {})
  ):
    raise ValueError('pressure response baseline must disable correction consumption')
  ####
  if (
    not corrected_request.consume_characteristic_pressure_correction
    or not corrected_request.recheck_after_characteristic_pressure_correction
  ):
    raise ValueError('pressure response must consume and recheck the correction')
  ####
  if (
    corrected_request.source_closure is not baseline_request.source_closure
    or replace(
      corrected_request,
      consume_characteristic_pressure_correction=False,
      characteristic_pressure_correction_options=None,
      recheck_after_characteristic_pressure_correction=False,
    ).as_report() != baseline_request.as_report()
  ):
    raise ValueError(
      'pressure response runs must differ only by the correction operator and '
      'must use the exact same source/request lineage'
    )
  ####
  baseline_iteration = baseline_feedback.iterations[-1]
  corrected_iteration = corrected_feedback.iterations[-1]
  if (
    not baseline_iteration.aggregate_residual_vector_verified
    or not corrected_iteration.aggregate_residual_vector_verified
    or not corrected_iteration.post_consumer_recheck_verified
    or corrected_iteration.aggregate_residual_vector_source
    != 'post-consumer-recheck'
  ):
    raise ValueError(
      'pressure response requires a verified corrected full-vector recheck'
    )
  ####
  correction = corrected_iteration.characteristic_pressure_correction
  selected_attempt = None if correction is None else correction.selected_attempt
  if selected_attempt is None or not selected_attempt.accepted:
    raise ValueError('pressure response has no accepted measured correction fraction')
  ####
  baseline_vector = tuple(
    float(value) for value in baseline_iteration.aggregate_residual_vector
  )
  corrected_vector = tuple(
    float(value) for value in corrected_iteration.aggregate_residual_vector
  )
  return MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
    control_id=control_id,
    update_mode='pressure-correction',
    displacement_m=(),
    baseline_residual_vector=baseline_vector,
    response_residual_vector=corrected_vector,
    source_closure_fingerprint=(
      moc_reflected_domain_global_physical_closure_fingerprint(
        baseline_request.source_closure
      )
    ),
    pressure_correction_fraction=selected_attempt.pressure_fraction,
    pressure_correction_baseline_feedback=baseline_feedback,
    pressure_correction_baseline_audit=baseline_audit,
    pressure_correction_feedback=corrected_feedback,
    pressure_correction_feedback_audit=corrected_audit,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest:
  """Inputs for one bounded update over measured one-sided response columns."""

  baseline_residual_vector: tuple[float, ...]
  response_columns: tuple[
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn,
    ...
  ]
  source_closure_fingerprint: str
  frontier_packet: MocReflectedDomainGlobalMixedRegimeFrontierResidualPacket | None = None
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
  geometry_direction_mode: str = 'normal-momentum'
  signed_frontier_component_weights: tuple[float, ...] | None = None
  signed_frontier_component_scales: tuple[float, ...] | None = None
  regularization: float = 1.0e-8
  coefficient_limit: float = 1.0
  coefficient_limits: tuple[float, ...] | None = None
  coefficient_lower_bounds: tuple[float, ...] | None = None
  custom_residual_channel_names: tuple[str, ...] | None = None
  allow_norm_descent: bool = False
  use_physical_centerline_boundary_equation: bool = False
  source: str = (
    'research-global-mixed-regime-simultaneous-residual-update-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(self.use_physical_centerline_boundary_equation, bool):
      raise TypeError(
        'use_physical_centerline_boundary_equation must be a bool'
      )
    ####
    supplied_names = self.custom_residual_channel_names
    default_names = (
      SIMULTANEOUS_PHYSICAL_RESIDUAL_CHANNELS
      if self.use_physical_centerline_boundary_equation
      else SIMULTANEOUS_RESIDUAL_CHANNELS
    )
    channel_names = (
      default_names
      if supplied_names is None
      else tuple(str(name) for name in supplied_names)
    )
    if (
      not channel_names
      or any(not name for name in channel_names)
      or len(set(channel_names)) != len(channel_names)
    ):
      raise ValueError(
        'custom residual channel names must be non-empty and unique'
      )
    ####
    baseline = _vector(
      self.baseline_residual_vector,
      'baseline_residual_vector',
      length=len(channel_names),
    )
    columns = tuple(self.response_columns)
    if not columns:
      raise ValueError('response_columns must contain at least one column')
    ####
    if any(
      not isinstance(
        column,
        MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn,
      )
      for column in columns
    ):
      raise TypeError(
        'response_columns must contain typed simultaneous response columns'
      )
    ####
    if len({column.control_id for column in columns}) != len(columns):
      raise ValueError('response_columns must have unique control IDs')
    ####
    if sum(column.update_mode == 'pressure-correction' for column in columns) > 1:
      raise ValueError(
        'one simultaneous update may retain at most one pressure-correction '
        'response column'
      )
    ####
    if any(column.baseline_residual_vector != baseline for column in columns):
      raise ValueError(
        'every response column must retain the exact request baseline vector'
      )
    ####
    source_fingerprint = _digest(
      self.source_closure_fingerprint,
      'source_closure_fingerprint',
    )
    if any(
      column.source_closure_fingerprint != source_fingerprint
      for column in columns
    ):
      raise ValueError(
        'every response column must retain the exact source closure fingerprint'
      )
    ####
    direction_mode = str(self.geometry_direction_mode)
    if direction_mode not in FRONTIER_RESIDUAL_GEOMETRY_DIRECTION_MODES:
      raise ValueError(
        'geometry_direction_mode must be one of '
        f'{FRONTIER_RESIDUAL_GEOMETRY_DIRECTION_MODES}'
      )
    ####
    packet = self.frontier_packet
    if packet is not None:
      if not isinstance(
        packet,
        MocReflectedDomainGlobalMixedRegimeFrontierResidualPacket,
      ):
        raise TypeError('frontier_packet must be a typed residual packet')
      ####
      if packet.source_closure_fingerprint != source_fingerprint:
        raise ValueError(
          'frontier_packet must retain the exact source closure fingerprint'
        )
      ####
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
    weights = self.signed_frontier_component_weights
    scales = self.signed_frontier_component_scales
    if direction_mode == 'normal-momentum':
      if weights is not None or scales is not None:
        raise ValueError(
          'signed frontier weights/scales require signed-frontier direction mode'
        )
      ####
    else:
      if packet is None:
        raise ValueError(
          'signed-frontier direction mode requires a typed frontier packet'
        )
      ####
      if scales is None:
        raise ValueError(
          'signed-frontier direction mode requires explicit component scales'
        )
      ####
      resolved_scales = tuple(float(value) for value in scales)
      if len(resolved_scales) != len(FRONTIER_RESIDUAL_COMPONENT_NAMES):
        raise ValueError(
          'signed_frontier_component_scales must align with the five channels'
        )
      ####
      if any(not isfinite(value) or value <= 0.0 for value in resolved_scales):
        raise ValueError(
          'signed_frontier_component_scales must be finite and positive'
        )
      ####
      resolved_weights = (
        tuple(1.0 for _ in FRONTIER_RESIDUAL_COMPONENT_NAMES)
        if weights is None
        else tuple(float(value) for value in weights)
      )
      if len(resolved_weights) != len(FRONTIER_RESIDUAL_COMPONENT_NAMES):
        raise ValueError(
          'signed_frontier_component_weights must align with the five channels'
        )
      ####
      if any(not isfinite(value) or value < 0.0 for value in resolved_weights):
        raise ValueError(
          'signed_frontier_component_weights must be finite and nonnegative'
        )
      ####
      if not any(value > 0.0 for value in resolved_weights):
        raise ValueError(
          'signed_frontier_component_weights must retain a positive channel'
        )
      ####
      object.__setattr__(self, 'signed_frontier_component_scales', resolved_scales)
      object.__setattr__(self, 'signed_frontier_component_weights', resolved_weights)
    ####
    regularization = _positive(self.regularization, 'regularization')
    coefficient_limit = _positive(self.coefficient_limit, 'coefficient_limit')
    coefficient_limits = self.coefficient_limits
    if coefficient_limits is None:
      resolved_coefficient_limits = (coefficient_limit,) * len(columns)
    else:
      resolved_coefficient_limits = tuple(float(value) for value in coefficient_limits)
      if len(resolved_coefficient_limits) != len(columns):
        raise ValueError(
          'coefficient_limits must align with response_columns'
        )
      ####
      if any(
        not isfinite(value) or value <= 0.0
        for value in resolved_coefficient_limits
      ):
        raise ValueError(
          'coefficient_limits must contain finite positive values'
        )
      ####
    ####
    coefficient_lower_bounds = self.coefficient_lower_bounds
    if coefficient_lower_bounds is None:
      # A negative coefficient would infer the unmeasured opposite physical
      # direction.  Represent it with its own independently replayed column.
      resolved_coefficient_lower_bounds = (0.0,) * len(columns)
    else:
      resolved_coefficient_lower_bounds = tuple(
        float(value) for value in coefficient_lower_bounds
      )
      if len(resolved_coefficient_lower_bounds) != len(columns):
        raise ValueError(
          'coefficient_lower_bounds must align with response_columns'
        )
      ####
      if any(
        not isfinite(lower)
        or lower < -limit
        or lower > limit
        for lower, limit in zip(
          resolved_coefficient_lower_bounds,
          resolved_coefficient_limits,
          strict=True,
        )
      ):
        raise ValueError(
          'coefficient_lower_bounds must be finite and within each control limit'
        )
      ####
      if any(lower < 0.0 for lower in resolved_coefficient_lower_bounds):
        raise ValueError(
          'one-sided response controls require nonnegative coefficients; '
          'measure the opposite direction as a separate column'
        )
      ####
    ####
    if not isinstance(self.allow_norm_descent, bool):
      raise TypeError('allow_norm_descent must be a bool')
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'baseline_residual_vector', baseline)
    object.__setattr__(self, 'response_columns', columns)
    object.__setattr__(self, 'source_closure_fingerprint', source_fingerprint)
    object.__setattr__(self, 'geometry_direction_mode', direction_mode)
    object.__setattr__(self, 'regularization', regularization)
    object.__setattr__(self, 'coefficient_limit', coefficient_limit)
    object.__setattr__(self, 'coefficient_limits', resolved_coefficient_limits)
    object.__setattr__(
      self,
      'coefficient_lower_bounds',
      resolved_coefficient_lower_bounds,
    )
    object.__setattr__(
      self,
      'custom_residual_channel_names',
      None if supplied_names is None else channel_names,
    )
    object.__setattr__(self, 'source', source)
  ####

  @property
  def frontier_direction_residuals(self) -> tuple[float, ...]:
    """Return the exact declared frontier direction used by this update seam."""

    packet = self.frontier_packet
    if packet is None:
      return ()
    ####
    if self.geometry_direction_mode == 'normal-momentum':
      return packet.signed_normal_momentum_residuals_Pa
    ####
    assert self.signed_frontier_component_weights is not None
    assert self.signed_frontier_component_scales is not None
    channels = (
      packet.signed_mass_flux_residuals_kg_m2_s,
      packet.signed_normal_momentum_residuals_Pa,
      packet.signed_tangential_momentum_residuals_Pa,
      packet.signed_energy_flux_residuals_W_m2,
      packet.signed_entropy_proxy_flux_residuals,
    )
    return tuple(
      fsum(
        weight * channel[index] / scale
        for weight, channel, scale in zip(
          self.signed_frontier_component_weights,
          channels,
          self.signed_frontier_component_scales,
          strict=True,
        )
      )
      for index in range(packet.sample_count)
    )
  ####

  @property
  def residual_channel_names(self) -> tuple[str, ...]:
    """Return the exact residual channel contract selected by this request."""

    if self.custom_residual_channel_names is not None:
      return self.custom_residual_channel_names
    ####
    return (
      SIMULTANEOUS_PHYSICAL_RESIDUAL_CHANNELS
      if self.use_physical_centerline_boundary_equation
      else SIMULTANEOUS_RESIDUAL_CHANNELS
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIMULTANEOUS_RESIDUAL_UPDATE_OPERATOR_ID,
      'source': self.source,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'channel_names': self.residual_channel_names,
      'baseline_residual_vector': self.baseline_residual_vector,
      'response_columns': tuple(column.as_report() for column in self.response_columns),
      'frontier_packet_fingerprint': (
        None if self.frontier_packet is None else self.frontier_packet.fingerprint
      ),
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
      'mixed_characteristic_boundary_fingerprint': (
        None
        if self.mixed_characteristic_boundary is None
        else _fingerprint(self.mixed_characteristic_boundary.as_report())
      ),
      'mixed_characteristic_boundary_audit_fingerprint': (
        None
        if self.mixed_characteristic_boundary_audit is None
        else _fingerprint(self.mixed_characteristic_boundary_audit.as_report())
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
      'mixed_boundary_residual_fingerprint': (
        None
        if self.mixed_boundary_residual is None
        else _fingerprint(self.mixed_boundary_residual.as_report())
      ),
      'mixed_boundary_residual_audit_fingerprint': (
        None
        if self.mixed_boundary_residual_audit is None
        else _fingerprint(self.mixed_boundary_residual_audit.as_report())
      ),
      'geometry_direction_mode': self.geometry_direction_mode,
      'signed_frontier_component_names': FRONTIER_RESIDUAL_COMPONENT_NAMES,
      'signed_frontier_component_units': FRONTIER_RESIDUAL_COMPONENT_UNITS,
      'signed_frontier_component_weights': self.signed_frontier_component_weights,
      'signed_frontier_component_scales': self.signed_frontier_component_scales,
      'frontier_direction_residuals': self.frontier_direction_residuals,
      'regularization': self.regularization,
      'coefficient_limit': self.coefficient_limit,
      'coefficient_limits': self.coefficient_limits,
      'coefficient_lower_bounds': self.coefficient_lower_bounds,
      'allow_norm_descent': self.allow_norm_descent,
      'use_physical_centerline_boundary_equation': (
        self.use_physical_centerline_boundary_equation
      ),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateProposal:
  """One bounded simultaneous update predicted by all response columns."""

  baseline_residual_vector: tuple[float, ...]
  predicted_residual_vector: tuple[float, ...]
  control_ids: tuple[str, ...]
  coefficients: tuple[float, ...]
  response_rank: int
  linear_system_residual: float
  regularization: float
  coefficient_limit: float
  coefficient_limits: tuple[float, ...]
  coefficient_lower_bounds: tuple[float, ...]
  frontier_direction_mode: str
  channel_names: tuple[str, ...]
  physical_centerline_boundary_equation_requested: bool = False

  def __post_init__(self) -> None:
    channel_names = tuple(str(name) for name in self.channel_names)
    if (
      not channel_names
      or any(not name for name in channel_names)
      or len(set(channel_names)) != len(channel_names)
    ):
      raise ValueError('channel_names must be non-empty, unique strings')
    ####
    baseline = _vector(
      self.baseline_residual_vector,
      'baseline_residual_vector',
      length=len(channel_names),
    )
    predicted = tuple(float(value) for value in self.predicted_residual_vector)
    if len(predicted) != len(baseline) or any(not isfinite(value) for value in predicted):
      raise ValueError(
        'predicted_residual_vector must be finite and align with the baseline'
      )
    ####
    controls = tuple(str(value) for value in self.control_ids)
    coefficients = tuple(float(value) for value in self.coefficients)
    if (
      not controls
      or len(controls) != len(coefficients)
      or any(not value for value in controls)
      or len(set(controls)) != len(controls)
    ):
      raise ValueError('control_ids and coefficients must be aligned and unique')
    ####
    if any(not isfinite(value) for value in coefficients):
      raise ValueError('coefficients must be finite')
    ####
    if (
      isinstance(self.response_rank, bool)
      or not isinstance(self.response_rank, int)
      or self.response_rank < 0
      or self.response_rank > len(controls)
    ):
      raise ValueError('response_rank must be in the retained control range')
    ####
    linear_residual = _nonnegative(
      self.linear_system_residual,
      'linear_system_residual',
    )
    regularization = _positive(self.regularization, 'regularization')
    coefficient_limit = _positive(self.coefficient_limit, 'coefficient_limit')
    coefficient_limits = tuple(float(value) for value in self.coefficient_limits)
    if len(coefficient_limits) != len(controls) or any(
      not isfinite(value) or value <= 0.0 for value in coefficient_limits
    ):
      raise ValueError(
        'coefficient_limits must align with control_ids and contain finite '
        'positive values'
      )
    ####
    coefficient_lower_bounds = tuple(
      float(value) for value in self.coefficient_lower_bounds
    )
    if len(coefficient_lower_bounds) != len(controls) or any(
      not isfinite(lower)
      or lower < -coefficient_limits[index]
      or lower > coefficient_limits[index]
      or not lower <= coefficients[index] <= coefficient_limits[index]
      for index, lower in enumerate(coefficient_lower_bounds)
    ):
      raise ValueError(
        'coefficient_lower_bounds must align with controls and contain each '
        'finite coefficient within its declared bounds'
      )
    ####
    mode = str(self.frontier_direction_mode)
    if mode not in FRONTIER_RESIDUAL_GEOMETRY_DIRECTION_MODES:
      raise ValueError('frontier_direction_mode is not a declared direction mode')
    ####
    if not isinstance(
      self.physical_centerline_boundary_equation_requested,
      bool,
    ):
      raise TypeError(
        'physical_centerline_boundary_equation_requested must be a bool'
      )
    ####
    object.__setattr__(self, 'baseline_residual_vector', baseline)
    object.__setattr__(self, 'predicted_residual_vector', predicted)
    object.__setattr__(self, 'control_ids', controls)
    object.__setattr__(self, 'coefficients', coefficients)
    object.__setattr__(self, 'linear_system_residual', linear_residual)
    object.__setattr__(self, 'regularization', regularization)
    object.__setattr__(self, 'coefficient_limit', coefficient_limit)
    object.__setattr__(self, 'coefficient_limits', coefficient_limits)
    object.__setattr__(
      self,
      'coefficient_lower_bounds',
      coefficient_lower_bounds,
    )
    object.__setattr__(self, 'frontier_direction_mode', mode)
    object.__setattr__(self, 'channel_names', channel_names)
  ####

  @property
  def bounded(self) -> bool:
    return all(
      lower <= value <= upper
      for value, lower, upper in zip(
        self.coefficients,
        self.coefficient_lower_bounds,
        self.coefficient_limits,
        strict=True,
      )
    )
  ####

  @property
  def predicted_nonnegative(self) -> bool:
    return all(value >= 0.0 for value in self.predicted_residual_vector)
  ####

  @property
  def componentwise_non_worsening(self) -> bool:
    return _componentwise_comparison(
      self.baseline_residual_vector,
      self.predicted_residual_vector,
    )[0]
  ####

  @property
  def worsening_channel_indices(self) -> tuple[int, ...]:
    """Return complete-vector channels that exceed the baseline gate."""

    return _componentwise_worsening_indices(
      self.baseline_residual_vector,
      self.predicted_residual_vector,
    )
  ####

  @property
  def worsening_channel_names(self) -> tuple[str, ...]:
    return tuple(self.channel_names[index] for index in self.worsening_channel_indices)
  ####

  @property
  def maximum_worsening(self) -> float:
    return max(
      (
        predicted - baseline
        for baseline, predicted in zip(
          self.baseline_residual_vector,
          self.predicted_residual_vector,
          strict=True,
        )
        if predicted > baseline
      ),
      default=0.0,
    )
  ####

  @property
  def strict_component_descent(self) -> bool:
    return _componentwise_comparison(
      self.baseline_residual_vector,
      self.predicted_residual_vector,
    )[1]
  ####

  @property
  def strict_descent_channel_indices(self) -> tuple[int, ...]:
    return _strict_descent_indices(
      self.baseline_residual_vector,
      self.predicted_residual_vector,
    )
  ####

  @property
  def strict_norm_descent(self) -> bool:
    baseline_norm = _norm(self.baseline_residual_vector)
    predicted_norm = _norm(self.predicted_residual_vector)
    return bool(
      predicted_norm < baseline_norm
      - 1.0e-12 * max(1.0, baseline_norm)
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'proposal_id': (
        'proposal.moc.reflected-domain.global-mixed-regime.'
        'simultaneous-residual-update-v1'
      ),
      'baseline_residual_vector': self.baseline_residual_vector,
      'predicted_residual_vector': self.predicted_residual_vector,
      'control_ids': self.control_ids,
      'coefficients': self.coefficients,
      'response_rank': self.response_rank,
      'linear_system_residual': self.linear_system_residual,
      'regularization': self.regularization,
      'coefficient_limit': self.coefficient_limit,
      'coefficient_limits': self.coefficient_limits,
      'coefficient_lower_bounds': self.coefficient_lower_bounds,
      'frontier_direction_mode': self.frontier_direction_mode,
      'channel_names': self.channel_names,
      'physical_centerline_boundary_equation_requested': (
        self.physical_centerline_boundary_equation_requested
      ),
      'bounded': self.bounded,
      'predicted_nonnegative': self.predicted_nonnegative,
      'componentwise_non_worsening': self.componentwise_non_worsening,
      'worsening_channel_indices': self.worsening_channel_indices,
      'worsening_channel_names': self.worsening_channel_names,
      'maximum_worsening': self.maximum_worsening,
      'strict_component_descent': self.strict_component_descent,
      'strict_descent_channel_indices': self.strict_descent_channel_indices,
      'strict_norm_descent': self.strict_norm_descent,
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult:
  """Non-promoting result of one simultaneous residual update proposal."""

  status: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus
  request: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest | None
  proposal: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateProposal | None = None
  response_rank: int = 0
  componentwise_non_worsening: bool = False
  strict_component_descent: bool = False
  strict_norm_descent: bool = False
  admitted: bool = False
  candidate_count: int = 1
  bounded_feasibility_search_used: bool = False
  independent_audit_verified: bool = False
  mixed_characteristic_boundary_consumed: bool = False
  mixed_characteristic_boundary_audit_verified: bool = False
  mixed_boundary_residual_consumed: bool = False
  mixed_boundary_residual_audit_verified: bool = False
  physical_centerline_boundary_equation_requested: bool = False
  global_coupling_verified: bool = False
  canonical_free_boundary_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus,
    ):
      raise TypeError('status must be a typed simultaneous-update status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest,
    ):
      raise TypeError('request must be a typed simultaneous-update request')
    ####
    if self.proposal is not None and not isinstance(
      self.proposal,
      MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateProposal,
    ):
      raise TypeError('proposal must be a typed simultaneous-update proposal')
    ####
    if not isinstance(
      self.physical_centerline_boundary_equation_requested,
      bool,
    ):
      raise TypeError(
        'physical_centerline_boundary_equation_requested must be a bool'
      )
    ####
    if (
      self.request is not None
      and self.physical_centerline_boundary_equation_requested
      != self.request.use_physical_centerline_boundary_equation
    ):
      raise ValueError(
        'result physical-channel selection must match its request'
      )
    ####
    if (
      self.proposal is not None
      and self.physical_centerline_boundary_equation_requested
      != self.proposal.physical_centerline_boundary_equation_requested
    ):
      raise ValueError(
        'result physical-channel selection must match its proposal'
      )
    ####
    if self.request is not None and (
      (self.request.mixed_boundary_residual is None)
      != (self.request.mixed_boundary_residual_audit is None)
    ):
      raise ValueError(
        'simultaneous result request retained an incomplete mixed-boundary '
        'residual'
      )
    ####
    if (
      isinstance(self.response_rank, bool)
      or not isinstance(self.response_rank, int)
      or self.response_rank < 0
    ):
      raise ValueError('response_rank must be a nonnegative integer')
    ####
    if (
      isinstance(self.candidate_count, bool)
      or not isinstance(self.candidate_count, int)
      or self.candidate_count < 1
    ):
      raise ValueError('candidate_count must be a positive integer')
    ####
    for name in (
      'componentwise_non_worsening',
      'strict_component_descent',
      'strict_norm_descent',
      'admitted',
      'bounded_feasibility_search_used',
      'independent_audit_verified',
      'mixed_characteristic_boundary_consumed',
      'mixed_characteristic_boundary_audit_verified',
      'mixed_boundary_residual_consumed',
      'mixed_boundary_residual_audit_verified',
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
      raise ValueError('simultaneous update cannot claim canonical closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('simultaneous update must remain promotion-blocked')
    ####
    if self.admitted and self.proposal is None:
      raise ValueError('an admitted simultaneous update requires a proposal')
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
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus
      .CONVERGED_RESEARCH_SIMULTANEOUS_UPDATE
      and self.proposal is not None
      and self.admitted
      and self.independent_audit_verified
      and mixed_boundary_gate
      and mixed_boundary_residual_gate
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIMULTANEOUS_RESIDUAL_UPDATE_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'request': None if self.request is None else self.request.as_report(),
      'proposal': None if self.proposal is None else self.proposal.as_report(),
      'response_rank': self.response_rank,
      'componentwise_non_worsening': self.componentwise_non_worsening,
      'strict_component_descent': self.strict_component_descent,
      'strict_norm_descent': self.strict_norm_descent,
      'admitted': self.admitted,
      'candidate_count': self.candidate_count,
      'bounded_feasibility_search_used': self.bounded_feasibility_search_used,
      'independent_audit_verified': self.independent_audit_verified,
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
      'channel_names': (
        self.proposal.channel_names
        if self.proposal is not None
        else self.request.residual_channel_names
        if self.request is not None
        else (
          SIMULTANEOUS_PHYSICAL_RESIDUAL_CHANNELS
          if self.physical_centerline_boundary_equation_requested
          else SIMULTANEOUS_RESIDUAL_CHANNELS
        )
      ),
      'physical_centerline_boundary_equation_requested': (
        self.physical_centerline_boundary_equation_requested
      ),
      'global_coupling_verified': False,
      'canonical_free_boundary_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAudit:
  """Independent replay audit for a simultaneous update proposal."""

  status: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult | None
  request_replayed: bool = False
  proposal_replayed: bool = False
  decision_replayed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAuditStatus,
    ):
      raise TypeError('status must be a typed simultaneous-update audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
    ):
      raise TypeError('candidate must be a typed simultaneous-update result')
    ####
    for name in (
      'request_replayed',
      'proposal_replayed',
      'decision_replayed',
      'independent_replay_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('simultaneous-update audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAuditStatus
      .VERIFIED_RESEARCH_SIMULTANEOUS_UPDATE
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SIMULTANEOUS_RESIDUAL_UPDATE_OPERATOR_ID,
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'proposal_replayed': self.proposal_replayed,
      'decision_replayed': self.decision_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult:
  """Physical re-solve result for one admitted simultaneous proposal.

  The combined dimensioned controls are sent through the existing exact-Euler
  geometry refit, global physical closure, and frontier replay.  This result
  intentionally does not claim that the complete 35-channel prediction was
  physically realized; a fresh complete-vector feedback recheck remains a
  separate gate.
  """

  status: MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveStatus
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult | None
  update_result: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult | None
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None
  coupled_state_update: (
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult | None
  ) = None
  physical_request: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest | None = None
  physical_exchange: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult | None = None
  physical_exchange_audit: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit | None = None
  normal_displacements_m: tuple[float, ...] = ()
  attachment_tangent_displacement_m: float | None = None
  complete_vector_feedback: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult | None = None
  complete_vector_feedback_audit: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit | None = None
  complete_vector_residual: tuple[float, ...] = ()
  complete_vector_componentwise_non_worsening: bool = False
  complete_vector_strict_component_descent: bool = False
  complete_vector_strict_norm_descent: bool = False
  complete_vector_recheck_verified: bool = False
  physical_continuation_scales: tuple[float, ...] = (1.0,)
  selected_physical_continuation_scale: float | None = None
  physical_continuation_trial_count: int = 0
  physical_continuation_rejections: tuple[str, ...] = ()
  independent_audit_verified: bool = False
  physical_centerline_boundary_equation_requested: bool = False
  physical_update_consumed: bool = False
  coupled_state_update_consumed: bool = False
  precomputed_state_update_consumed: bool = False
  state_profile_direction_gain: float | None = None
  state_profile_direction_sign: int | None = None
  characteristic_pressure_correction_fraction: float | None = None
  global_coupling_verified: bool = False
  canonical_free_boundary_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveStatus,
    ):
      raise TypeError('status must be a typed simultaneous physical-resolve status')
    ####
    if self.response is not None and not isinstance(
      self.response,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
    ):
      raise TypeError('response must retain a typed geometry response')
    ####
    if self.update_result is not None and not isinstance(
      self.update_result,
      MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
    ):
      raise TypeError('update_result must retain a typed simultaneous update')
    ####
    if not isinstance(
      self.physical_centerline_boundary_equation_requested,
      bool,
    ):
      raise TypeError(
        'physical_centerline_boundary_equation_requested must be a bool'
      )
    ####
    if (
      self.update_result is not None
      and self.physical_centerline_boundary_equation_requested
      != self.update_result.physical_centerline_boundary_equation_requested
    ):
      raise ValueError(
        'physical-resolve channel selection must match the simultaneous update'
      )
    ####
    for name, expected in (
      (
        'source_state',
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
      ),
      (
        'coupled_state_update',
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult,
      ),
      (
        'physical_request',
        MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest,
      ),
      (
        'physical_exchange',
        MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult,
      ),
      (
        'physical_exchange_audit',
        MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit,
      ),
      (
        'complete_vector_feedback',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
      ),
      (
        'complete_vector_feedback_audit',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
      ),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed result or None')
      ####
    ####
    displacements = tuple(float(value) for value in self.normal_displacements_m)
    if any(not isfinite(value) for value in displacements):
      raise ValueError('normal_displacements_m must contain finite values')
    ####
    tangent = self.attachment_tangent_displacement_m
    if tangent is not None:
      tangent = float(tangent)
      if not isfinite(tangent):
        raise ValueError('attachment_tangent_displacement_m must be finite')
      ####
    ####
    complete_vector = tuple(float(value) for value in self.complete_vector_residual)
    if complete_vector:
      complete_vector = _vector(
        complete_vector,
        'complete_vector_residual',
      )
    ####
    continuation_scales = tuple(float(value) for value in self.physical_continuation_scales)
    if not continuation_scales or any(
      not isfinite(value) or value <= 0.0 or value > 1.0
      for value in continuation_scales
    ):
      raise ValueError(
        'physical_continuation_scales must contain finite values in (0, 1]'
      )
    ####
    if any(
      right >= left
      for left, right in zip(continuation_scales, continuation_scales[1:])
    ):
      raise ValueError(
        'physical_continuation_scales must be strictly decreasing'
      )
    ####
    selected_scale = self.selected_physical_continuation_scale
    if selected_scale is not None:
      selected_scale = float(selected_scale)
      if not isfinite(selected_scale) or selected_scale not in continuation_scales:
        raise ValueError(
          'selected_physical_continuation_scale must be one of the retained scales'
        )
      ####
    ####
    if (
      isinstance(self.physical_continuation_trial_count, bool)
      or not isinstance(self.physical_continuation_trial_count, int)
      or self.physical_continuation_trial_count < 0
    ):
      raise ValueError('physical_continuation_trial_count must be nonnegative')
    ####
    rejections = tuple(str(value) for value in self.physical_continuation_rejections)
    if any(not value for value in rejections):
      raise ValueError('physical_continuation_rejections must contain non-empty text')
    ####
    for name in (
      'complete_vector_componentwise_non_worsening',
      'complete_vector_strict_component_descent',
      'complete_vector_strict_norm_descent',
      'complete_vector_recheck_verified',
      'independent_audit_verified',
      'physical_update_consumed',
      'coupled_state_update_consumed',
      'precomputed_state_update_consumed',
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
      raise ValueError('simultaneous physical resolve cannot claim canonical closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('simultaneous physical resolve must remain promotion-blocked')
    ####
    if self.coupled_state_update_consumed and self.coupled_state_update is None:
      raise ValueError(
        'coupled_state_update_consumed requires a retained coupled-state update'
      )
    ####
    if self.precomputed_state_update_consumed:
      state_update = self.coupled_state_update
      selected_state = None if state_update is None else state_update.selected_state
      selected_closure = (
        None if selected_state is None else selected_state.final_closure
      )
      selected_downstream = (
        None if selected_state is None else selected_state.final_downstream
      )
      if (
        not self.coupled_state_update_consumed
        or state_update is None
        or state_update.request is None
        or state_update.request.source_state is not self.source_state
        or state_update.selected_state_audit is None
        or not state_update.selected_state_audit.converged
        or selected_state is None
        or not selected_state.state_available
        or selected_closure is None
        or self.response is None
        or self.response.source_closure is not selected_closure
        or selected_downstream is None
        or selected_downstream.closure is not selected_closure
        or not selected_downstream.closure_lineage_verified
        or self.physical_request is not None
        and (
          self.physical_request.source_frontier_step.closure is not selected_closure
          or self.physical_request.target_closure is not selected_closure
        )
      ):
        raise ValueError(
          'precomputed state consumption must bind one audited selected '
          'closure/downstream pair to the response and physical request'
        )
      ####
    ####
    profile_gain = self.state_profile_direction_gain
    if profile_gain is not None:
      profile_gain = float(profile_gain)
      if not isfinite(profile_gain) or profile_gain < 0.0 or profile_gain > 1.0:
        raise ValueError(
          'state_profile_direction_gain must be finite and in [0, 1]'
        )
      ####
      if not self.coupled_state_update_consumed:
        raise ValueError(
          'state_profile_direction_gain requires a consumed coupled-state update'
        )
      ####
    ####
    profile_sign = self.state_profile_direction_sign
    if profile_sign is not None:
      if (
        isinstance(profile_sign, bool)
        or not isinstance(profile_sign, int)
        or profile_sign not in (-1, 1)
      ):
        raise ValueError('state_profile_direction_sign must be -1, 1, or None')
      ####
      if profile_gain is None or profile_gain <= 0.0:
        raise ValueError(
          'state_profile_direction_sign requires a positive consumed profile gain'
        )
      ####
    ####
    pressure_fraction = self.characteristic_pressure_correction_fraction
    if pressure_fraction is not None:
      pressure_fraction = float(pressure_fraction)
      if (
        not isfinite(pressure_fraction)
        or pressure_fraction < 0.0
        or pressure_fraction > 1.0
      ):
        raise ValueError(
          'characteristic_pressure_correction_fraction must be finite in [0, 1]'
        )
      ####
    ####
    object.__setattr__(self, 'normal_displacements_m', displacements)
    object.__setattr__(self, 'attachment_tangent_displacement_m', tangent)
    object.__setattr__(self, 'complete_vector_residual', complete_vector)
    object.__setattr__(self, 'state_profile_direction_gain', profile_gain)
    object.__setattr__(self, 'state_profile_direction_sign', profile_sign)
    object.__setattr__(
      self,
      'characteristic_pressure_correction_fraction',
      pressure_fraction,
    )
    object.__setattr__(self, 'physical_continuation_scales', continuation_scales)
    object.__setattr__(self, 'selected_physical_continuation_scale', selected_scale)
    object.__setattr__(
      self,
      'physical_continuation_rejections',
      rejections,
    )
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveStatus
      .CONVERGED_RESEARCH_SIMULTANEOUS_PHYSICAL_RESOLVE
      and self.physical_exchange is not None
      and self.physical_exchange.converged
      and self.physical_exchange_audit is not None
      and self.physical_exchange_audit.converged
      and self.complete_vector_recheck_converged
      and self.independent_audit_verified
      and self.physical_update_consumed
      and self.coupled_state_update_consumed
      and self.coupled_state_update is not None
      and self.coupled_state_update.converged
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  @property
  def probe_completed(self) -> bool:
    return bool(
      self.physical_exchange is not None
      and self.physical_exchange.probe_completed
      and self.physical_exchange_audit is not None
      and self.physical_exchange_audit.converged
    )
  ####

  @property
  def complete_vector_recheck_converged(self) -> bool:
    return bool(
      self.complete_vector_recheck_verified
      and self.complete_vector_feedback is not None
      and self.complete_vector_feedback_audit is not None
      and self.complete_vector_feedback_audit.converged
      and self.complete_vector_residual
      and self.complete_vector_componentwise_non_worsening
      and self.complete_vector_strict_component_descent
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        'op.moc.reflected-domain.global-mixed-regime-'
        'simultaneous-physical-resolve-v1'
      ),
      'status': self.status.value,
      'converged': self.converged,
      'probe_completed': self.probe_completed,
      'response': None if self.response is None else self.response.as_report(),
      'update_result': (
        None if self.update_result is None else self.update_result.as_report()
      ),
      'source_state': (
        None if self.source_state is None else self.source_state.as_report()
      ),
      'coupled_state_update': (
        None
        if self.coupled_state_update is None
        else self.coupled_state_update.as_report()
      ),
      'physical_request': (
        None
        if self.physical_request is None
        else self.physical_request.as_report()
      ),
      'physical_exchange': (
        None
        if self.physical_exchange is None
        else self.physical_exchange.as_report()
      ),
      'physical_exchange_audit': (
        None
        if self.physical_exchange_audit is None
        else self.physical_exchange_audit.as_report()
      ),
      'complete_vector_feedback': (
        None
        if self.complete_vector_feedback is None
        else self.complete_vector_feedback.as_report()
      ),
      'complete_vector_feedback_audit': (
        None
        if self.complete_vector_feedback_audit is None
        else self.complete_vector_feedback_audit.as_report()
      ),
      'complete_vector_residual': self.complete_vector_residual,
      'complete_vector_componentwise_non_worsening': (
        self.complete_vector_componentwise_non_worsening
      ),
      'complete_vector_strict_component_descent': (
        self.complete_vector_strict_component_descent
      ),
      'complete_vector_strict_norm_descent': (
        self.complete_vector_strict_norm_descent
      ),
      'complete_vector_recheck_verified': self.complete_vector_recheck_verified,
      'complete_vector_recheck_converged': self.complete_vector_recheck_converged,
      'physical_continuation_scales': self.physical_continuation_scales,
      'selected_physical_continuation_scale': (
        self.selected_physical_continuation_scale
      ),
      'physical_continuation_trial_count': (
        self.physical_continuation_trial_count
      ),
      'physical_continuation_rejections': (
        self.physical_continuation_rejections
      ),
      'channel_names': (
        SIMULTANEOUS_PHYSICAL_RESIDUAL_CHANNELS
        if self.physical_centerline_boundary_equation_requested
        else SIMULTANEOUS_RESIDUAL_CHANNELS
      ),
      'physical_centerline_boundary_equation_requested': (
        self.physical_centerline_boundary_equation_requested
      ),
      'normal_displacements_m': self.normal_displacements_m,
      'attachment_tangent_displacement_m': (
        self.attachment_tangent_displacement_m
      ),
      'independent_audit_verified': self.independent_audit_verified,
      'physical_update_consumed': self.physical_update_consumed,
      'coupled_state_update_consumed': self.coupled_state_update_consumed,
      'precomputed_state_update_consumed': (
        self.precomputed_state_update_consumed
      ),
      'state_profile_direction_gain': self.state_profile_direction_gain,
      'state_profile_direction_sign': self.state_profile_direction_sign,
      'characteristic_pressure_correction_fraction': (
        self.characteristic_pressure_correction_fraction
      ),
      'global_coupling_verified': False,
      'canonical_free_boundary_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeResult:
  """Complete-vector measurement of a proposal rejected by its linear model.

  This result records the nonlinear physical response for diagnosis only. It
  never changes the proposal's admission state or any promotion/production
  claim ceiling.
  """

  status: MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeStatus
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult | None
  update_result: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult | None
  update_audit: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAudit | None
  physical_resolve: MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult | None
  baseline_residual_vector: tuple[float, ...] = ()
  measured_residual_vector: tuple[float, ...] = ()
  response_delta_vector: tuple[float, ...] = ()
  state_only_feedback_audit: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit | None = None
  state_only_residual_vector: tuple[float, ...] = ()
  state_only_delta_vector: tuple[float, ...] = ()
  state_only_recheck_message: str = ''
  state_matched_geometry_response: (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult | None
  ) = None
  state_matched_geometry_response_audit: (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAudit | None
  ) = None
  state_matched_geometry_response_message: str = ''
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeStatus):
      raise TypeError('status must be a typed physical-response-probe status')
    ####
    for name, expected in (
      (
        'response',
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
      ),
      (
        'update_result',
        MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
      ),
      (
        'update_audit',
        MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAudit,
      ),
      (
        'physical_resolve',
        MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult,
      ),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed result or None')
      ####
    ####
    if self.update_audit is not None and self.update_result is not None and (
      self.update_audit.candidate is not self.update_result
    ):
      raise ValueError('update_audit must audit the exact update_result')
    ####
    if self.physical_resolve is not None and (
      self.physical_resolve.response is not self.response
      or self.physical_resolve.update_result is not self.update_result
    ):
      raise ValueError('physical_resolve must consume the exact probe inputs')
    ####
    if self.state_only_feedback_audit is not None and not isinstance(
      self.state_only_feedback_audit,
      MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
    ):
      raise TypeError('state_only_feedback_audit must be a typed feedback audit')
    ####
    if self.state_matched_geometry_response is not None and not isinstance(
      self.state_matched_geometry_response,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
    ):
      raise TypeError('state_matched_geometry_response must be a typed geometry response')
    ####
    if self.state_matched_geometry_response_audit is not None and not isinstance(
      self.state_matched_geometry_response_audit,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAudit,
    ):
      raise TypeError('state_matched_geometry_response_audit must be a typed geometry audit')
    ####
    if (self.state_matched_geometry_response is None) != (
      self.state_matched_geometry_response_audit is None
    ):
      raise ValueError(
        'state-matched geometry response and audit must be retained together'
      )
    ####
    if self.state_matched_geometry_response is not None:
      physical = self.physical_resolve
      state_update = None if physical is None else physical.coupled_state_update
      selected_state = None if state_update is None else state_update.selected_state
      selected_closure = (
        None if selected_state is None else selected_state.final_closure
      )
      state_matched = self.state_matched_geometry_response
      state_matched_audit = self.state_matched_geometry_response_audit
      if (
        physical is None
        or not physical.coupled_state_update_consumed
        or state_update is None
        or state_update.selected_state_audit is None
        or not state_update.selected_state_audit.converged
        or selected_state is None
        or not selected_state.state_available
        or selected_closure is None
        or state_matched.source_closure is not selected_closure
        or state_matched.request is None
        or state_matched.request.source_closure is not selected_closure
        or state_matched_audit is None
        or state_matched_audit.candidate is not state_matched
      ):
        raise ValueError(
          'state-matched geometry response and audit must retain the exact '
          'selected solver-updated closure'
        )
      ####
    ####
    baseline = tuple(float(value) for value in self.baseline_residual_vector)
    measured = tuple(float(value) for value in self.measured_residual_vector)
    delta = tuple(float(value) for value in self.response_delta_vector)
    state_only = tuple(float(value) for value in self.state_only_residual_vector)
    state_only_delta = tuple(float(value) for value in self.state_only_delta_vector)
    if baseline:
      baseline = _vector(baseline, 'baseline_residual_vector')
    ####
    if measured:
      measured = _vector(measured, 'measured_residual_vector')
    ####
    if state_only:
      state_only = _vector(state_only, 'state_only_residual_vector')
    ####
    if delta and any(not isfinite(value) for value in delta):
      raise ValueError('response_delta_vector must contain finite values')
    ####
    if measured and (
      len(measured) != len(baseline)
      or len(delta) != len(baseline)
      or delta != tuple(
        observed - reference
        for reference, observed in zip(baseline, measured, strict=True)
      )
    ):
      raise ValueError('measured response and delta must align with baseline')
    ####
    if state_only and (
      len(state_only) != len(baseline)
      or len(state_only_delta) != len(baseline)
      or state_only_delta != tuple(
        observed - reference
        for reference, observed in zip(baseline, state_only, strict=True)
      )
      or self.state_only_feedback_audit is None
      or not self.state_only_feedback_audit.converged
    ):
      raise ValueError(
        'state-only response requires an independently audited full-vector '
        'measurement aligned with baseline'
      )
    ####
    if state_only_delta and any(not isfinite(value) for value in state_only_delta):
      raise ValueError('state_only_delta_vector must contain finite values')
    ####
    if self.status is (
      MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeStatus
      .VERIFIED_RESEARCH_PHYSICAL_RESPONSE_PROBE
    ):
      physical = self.physical_resolve
      if (
        self.response is None
        or self.update_result is None
        or self.update_result.admitted
        or self.update_audit is None
        or not self.update_audit.converged
        or physical is None
        or not physical.independent_audit_verified
        or not physical.coupled_state_update_consumed
        or physical.physical_exchange is None
        or not (
          physical.physical_exchange.converged
          or physical.physical_exchange.probe_completed
        )
        or physical.physical_exchange.final_closure is None
        or physical.physical_exchange_audit is None
        or not physical.physical_exchange_audit.converged
        or physical.complete_vector_feedback is None
        or physical.complete_vector_feedback_audit is None
        or not physical.complete_vector_feedback_audit.converged
        or not physical.complete_vector_recheck_verified
        or len(measured) != len(baseline)
      ):
        raise ValueError(
          'verified research probe requires independently audited physical '
          'exchange and complete-vector measurement of an unadmitted proposal'
        )
      ####
    ####
    object.__setattr__(self, 'baseline_residual_vector', baseline)
    object.__setattr__(self, 'measured_residual_vector', measured)
    object.__setattr__(self, 'response_delta_vector', delta)
    object.__setattr__(self, 'state_only_residual_vector', state_only)
    object.__setattr__(self, 'state_only_delta_vector', state_only_delta)
    object.__setattr__(self, 'state_only_recheck_message', str(self.state_only_recheck_message))
    object.__setattr__(
      self,
      'state_matched_geometry_response_message',
      str(self.state_matched_geometry_response_message),
    )
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def measurement_verified(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeStatus
      .VERIFIED_RESEARCH_PHYSICAL_RESPONSE_PROBE
    )
  ####

  @property
  def componentwise_non_worsening(self) -> bool:
    return bool(
      self.measurement_verified
      and self.physical_resolve is not None
      and self.physical_resolve.complete_vector_componentwise_non_worsening
    )
  ####

  @property
  def strict_component_descent(self) -> bool:
    return bool(
      self.measurement_verified
      and self.physical_resolve is not None
      and self.physical_resolve.complete_vector_strict_component_descent
    )
  ####

  @property
  def frontier_residual_open(self) -> bool:
    physical = self.physical_resolve
    return bool(
      physical is not None
      and physical.physical_exchange is not None
      and physical.physical_exchange.probe_completed
      and not physical.physical_exchange.converged
    )
  ####

  @property
  def state_only_measurement_verified(self) -> bool:
    return bool(
      self.state_only_residual_vector
      and self.state_only_feedback_audit is not None
      and self.state_only_feedback_audit.converged
    )
  ####

  @property
  def state_matched_geometry_response_verified(self) -> bool:
    response = self.state_matched_geometry_response
    audit = self.state_matched_geometry_response_audit
    return bool(
      response is not None
      and response.converged
      and response.independent_audit_verified
      and audit is not None
      and audit.candidate is response
      and audit.converged
      and self.physical_resolve is not None
      and self.physical_resolve.coupled_state_update_consumed
      and self.physical_resolve.coupled_state_update is not None
      and self.physical_resolve.coupled_state_update.selected_state_audit is not None
      and self.physical_resolve.coupled_state_update.selected_state_audit.converged
    )
  ####

  @property
  def research_probe_only(self) -> bool:
    return True
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    return True
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, Any]:
    channel_names = (
      ()
      if self.update_result is None or self.update_result.proposal is None
      else self.update_result.proposal.channel_names
    )
    return {
      'operator_id': (
        'op.moc.reflected-domain.global-mixed-regime-'
        'simultaneous-physical-response-probe-v1'
      ),
      'status': self.status.value,
      'measurement_verified': self.measurement_verified,
      'research_probe_only': True,
      'baseline_residual_vector': self.baseline_residual_vector,
      'measured_residual_vector': self.measured_residual_vector,
      'response_delta_vector': self.response_delta_vector,
      'channel_names': channel_names,
      'componentwise_non_worsening': self.componentwise_non_worsening,
      'strict_component_descent': self.strict_component_descent,
      'frontier_residual_open': self.frontier_residual_open,
      'state_only_measurement_verified': self.state_only_measurement_verified,
      'state_only_residual_vector': self.state_only_residual_vector,
      'state_only_delta_vector': self.state_only_delta_vector,
      'state_only_feedback_audit': (
        None
        if self.state_only_feedback_audit is None
        else self.state_only_feedback_audit.as_report()
      ),
      'state_only_recheck_message': self.state_only_recheck_message,
      'state_matched_geometry_response_verified': (
        self.state_matched_geometry_response_verified
      ),
      'state_matched_geometry_response': (
        None
        if self.state_matched_geometry_response is None
        else self.state_matched_geometry_response.as_report()
      ),
      'state_matched_geometry_response_audit': (
        None
        if self.state_matched_geometry_response_audit is None
        else self.state_matched_geometry_response_audit.as_report()
      ),
      'state_matched_geometry_response_message': (
        self.state_matched_geometry_response_message
      ),
      'response': None if self.response is None else self.response.as_report(),
      'update_result': (
        None if self.update_result is None else self.update_result.as_report()
      ),
      'update_audit': (
        None if self.update_audit is None else self.update_audit.as_report()
      ),
      'physical_resolve': (
        None if self.physical_resolve is None else self.physical_resolve.as_report()
      ),
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def build_reflected_domain_global_mixed_regime_simultaneous_residual_update_request(
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  *,
  state_profile_probe: (
    MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult | None
  ) = None,
  state_profile_probe_audit: (
    MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit | None
  ) = None,
  state_profile_probe_pairs: Sequence[
    tuple[
      MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult,
      MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit,
    ],
  ] | None = None,
  frontier_packet: MocReflectedDomainGlobalMixedRegimeFrontierResidualPacket | None = None,
  mixed_characteristic_boundary: (
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult | None
  ) = None,
  mixed_characteristic_boundary_audit: (
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit | None
  ) = None,
  mixed_boundary_residual: (
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult | None
  ) = None,
  mixed_boundary_residual_audit: (
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit | None
  ) = None,
  geometry_direction_mode: str = 'normal-momentum',
  signed_frontier_component_weights: tuple[float, ...] | None = None,
  signed_frontier_component_scales: tuple[float, ...] | None = None,
  regularization: float = 1.0e-8,
  coefficient_limit: float = 1.0,
  coefficient_limits: tuple[float, ...] | None = None,
  allow_norm_descent: bool = False,
  use_physical_centerline_boundary_equation: bool | None = None,
) -> MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest:
  """Build a simultaneous request from independently replayed response columns."""

  if not isinstance(
    response,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  ):
    raise TypeError('response must be a typed full-vector geometry response')
  ####
  if not response.converged or response.source_closure is None:
    raise ValueError(
      'response must be independently converged before simultaneous consumption'
    )
  ####
  response_physical = bool(
    response.request is not None
    and response.request.use_physical_centerline_boundary_equation
  )
  if use_physical_centerline_boundary_equation is None:
    resolved_physical = response_physical
  else:
    if not isinstance(use_physical_centerline_boundary_equation, bool):
      raise TypeError(
        'use_physical_centerline_boundary_equation must be a bool when supplied'
      )
    ####
    resolved_physical = use_physical_centerline_boundary_equation
    if response.request is not None and resolved_physical != response_physical:
      raise ValueError(
        'simultaneous request physical-channel selection must match the '
        'retained geometry probe request'
      )
    ####
  ####
  source_fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(
    response.source_closure
  )
  if frontier_packet is not None and (
    frontier_packet.source_closure_fingerprint != source_fingerprint
  ):
    raise ValueError(
      'frontier_packet must retain the geometry response source closure fingerprint'
    )
  ####
  columns = tuple(
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id=f'{probe.update_mode}.probe-{probe.probe_index}',
      update_mode=probe.update_mode,
      displacement_m=probe.displacements_m,
      baseline_residual_vector=response.baseline_residual_vector,
      response_residual_vector=probe.residual_vector,
      source_closure_fingerprint=source_fingerprint,
      probe_index=probe.probe_index,
    )
    for probe in response.probes
    if probe.converged
  )
  if len(columns) != len(response.probes):
    raise ValueError('every retained geometry response probe must be converged')
  ####
  legacy_profile_supplied = (
    state_profile_probe is not None or state_profile_probe_audit is not None
  )
  if state_profile_probe_pairs is not None and legacy_profile_supplied:
    raise ValueError(
      'use state_profile_probe_pairs or the singular state-profile arguments, '
      'not both'
    )
  ####
  if state_profile_probe_pairs is None:
    if (state_profile_probe is None) != (state_profile_probe_audit is None):
      raise ValueError(
        'state_profile_probe and its independent audit must be supplied together'
      )
    ####
    profile_probe_pairs = (
      ()
      if state_profile_probe is None
      else ((state_profile_probe, state_profile_probe_audit),)
    )
  else:
    profile_probe_pairs = tuple(state_profile_probe_pairs)
    if not profile_probe_pairs:
      raise ValueError('state_profile_probe_pairs must not be empty')
    ####
  ####
  profile_orientations: set[int] = set()
  profile_reference_request = None
  for pair_index, pair in enumerate(profile_probe_pairs):
    if not isinstance(pair, tuple) or len(pair) != 2:
      raise TypeError(
        'state_profile_probe_pairs must contain (probe, independent_audit) tuples'
      )
    ####
    measured_probe, measured_audit = pair
    if not isinstance(
      measured_probe,
      MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult,
    ) or not measured_probe.converged:
      raise ValueError('every state-profile response must be converged')
    ####
    if not isinstance(
      measured_audit,
      MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit,
    ) or not measured_audit.converged:
      raise ValueError(
        'every state-profile response must pass its independent replay'
      )
    ####
    if measured_audit.candidate is not measured_probe:
      raise ValueError('each state-profile audit must audit its paired probe')
    ####
    measured_request = measured_probe.request
    if measured_request is None or measured_request.response is not response:
      raise ValueError(
        'each state-profile probe must retain the exact geometry response object'
      )
    ####
    if (
      measured_request.mixed_characteristic_boundary
      is not mixed_characteristic_boundary
      or measured_request.mixed_characteristic_boundary_audit
      is not mixed_characteristic_boundary_audit
      or measured_request.mixed_boundary_residual is not mixed_boundary_residual
      or measured_request.mixed_boundary_residual_audit
      is not mixed_boundary_residual_audit
    ):
      raise ValueError(
        'state-profile probes and simultaneous request must retain the same '
        'mixed-boundary handoff objects'
      )
    ####
    if profile_reference_request is None:
      profile_reference_request = measured_request
    elif (
      measured_request.source_state is not profile_reference_request.source_state
      or measured_request.profile_gain != profile_reference_request.profile_gain
      or measured_request.profile_direction_mode
      != profile_reference_request.profile_direction_mode
      or measured_request.require_signed_residual_direction_admission
      != profile_reference_request.require_signed_residual_direction_admission
      or dict(measured_request.coupled_state_update_options or {})
      != dict(profile_reference_request.coupled_state_update_options or {})
      or dict(measured_request.downstream_state_profile_response_options or {})
      != dict(
        profile_reference_request.downstream_state_profile_response_options or {}
      )
    ):
      raise ValueError(
        'state-profile columns must share one exact source state, gain, '
        'admission policy, and state-update options'
      )
    ####
    if measured_request.profile_orientation in profile_orientations:
      raise ValueError(
        'state-profile columns must use distinct measured orientations'
      )
    ####
    profile_orientations.add(measured_request.profile_orientation)
    columns += (
      MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
        control_id=(
          'state-profile.orientation-'
          f'{measured_request.profile_orientation:+d}.probe-{pair_index}'
        ),
        update_mode='state-profile',
        displacement_m=(),
        baseline_residual_vector=measured_probe.baseline_residual_vector,
        response_residual_vector=measured_probe.response_residual_vector,
        source_closure_fingerprint=source_fingerprint,
        probe_index=pair_index,
        state_profile_gain=measured_request.profile_gain,
        state_profile_probe=measured_probe,
        state_profile_probe_audit=measured_audit,
      ),
    )
  ####
  resolved_coefficient_limits = coefficient_limits
  if resolved_coefficient_limits is None:
    geometry_limits: tuple[float, ...] = ()
    if response.request is not None:
    # Geometry probes are dimensioned physical controls.  When the probe
    # request declares the exchange displacement bound, allow each response
    # column to span that same physical bound even when the probe itself is a
    # deliberately small perturbation.  Without this normalization a 1e-7 m
    # normal probe and a 1e-5 m tangent probe both receive the same +/-1
    # multiplier and the normal closure is artificially under-actuated.
      exchange_options = dict(response.request.frontier_residual_exchange_options or {})
      maximum_displacement = exchange_options.get('maximum_displacement_m')
      if maximum_displacement is not None:
        maximum = float(maximum_displacement)
        if isfinite(maximum) and maximum > 0.0:
          geometry_limits = tuple(
            max(
              coefficient_limit,
              maximum / max(abs(value) for value in probe.displacements_m),
            )
            for probe in response.probes
          )
        ####
      ####
    ####
    if not geometry_limits:
      geometry_limits = (coefficient_limit,) * len(response.probes)
    ####
    resolved_coefficient_limits = geometry_limits + (
      (coefficient_limit,) * len(profile_probe_pairs)
    )
  elif len(resolved_coefficient_limits) != len(columns):
    raise ValueError(
      'coefficient_limits must align with the geometry and state-profile controls'
    )
  ####
  return MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest(
    baseline_residual_vector=response.baseline_residual_vector,
    response_columns=columns,
    source_closure_fingerprint=source_fingerprint,
    frontier_packet=frontier_packet,
    mixed_characteristic_boundary=mixed_characteristic_boundary,
    mixed_characteristic_boundary_audit=mixed_characteristic_boundary_audit,
    mixed_boundary_residual=mixed_boundary_residual,
    mixed_boundary_residual_audit=mixed_boundary_residual_audit,
    geometry_direction_mode=geometry_direction_mode,
    signed_frontier_component_weights=signed_frontier_component_weights,
    signed_frontier_component_scales=signed_frontier_component_scales,
    regularization=regularization,
    coefficient_limit=coefficient_limit,
    coefficient_limits=resolved_coefficient_limits,
    allow_norm_descent=allow_norm_descent,
    use_physical_centerline_boundary_equation=resolved_physical,
  )
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest | None = None,
  proposal: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateProposal | None = None,
  response_rank: int = 0,
) -> MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult:
  residual = None if request is None else request.mixed_boundary_residual
  residual_audit = (
    None if request is None else request.mixed_boundary_residual_audit
  )
  return MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult(
    status=status,
    request=request,
    proposal=proposal,
    response_rank=response_rank,
    physical_centerline_boundary_equation_requested=bool(
      request is not None
      and request.use_physical_centerline_boundary_equation
    ),
    mixed_boundary_residual_consumed=residual is not None,
    mixed_boundary_residual_audit_verified=bool(
      residual is not None
      and residual_audit is not None
      and residual_audit.converged
      and residual_audit.candidate is residual
    ),
    message=message,
  )
####


def run_reflected_domain_global_mixed_regime_simultaneous_residual_update(
  request: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest,
) -> MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult:
  """Solve every retained response column in one bounded update."""

  status_type = MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed simultaneous-update request')
  ####
  trace_profile_update = bool(
    len(request.response_columns) >= 14
    and os.environ.get('EXHAUST_PLUME_P3_43II_DIAGNOSTICS') == '1'
  )
  if trace_profile_update:
    print(
      'P3_43II_UPDATE start '
      f'controls={len(request.response_columns)} '
      f'channels={len(request.baseline_residual_vector)}',
      flush=True,
    )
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
      'simultaneous mixed-regime update requires a converged exact '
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
      'simultaneous mixed-regime update requires the independent audit of its '
      'exact primitive/characteristic boundary handoff',
      request=request,
    )
  ####
  mixed_boundary_audit_verified = mixed_boundary is not None
  if mixed_boundary_residual is not None and not mixed_boundary_residual.converged:
    return _failure(
      status_type.MIXED_BOUNDARY_RESIDUAL_REQUIRED,
      'simultaneous mixed-regime update requires a converged exact '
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
      'simultaneous mixed-regime update requires the independent audit of its '
      'exact mixed-boundary residual assembly',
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
      'simultaneous mixed-regime update received a residual detached from '
      'the exact mixed-characteristic boundary handoff',
      request=request,
    )
  ####
  mixed_boundary_residual_audit_verified = mixed_boundary_residual is not None
  baseline = request.baseline_residual_vector
  coefficient_limits = request.coefficient_limits
  coefficient_lower_bounds = request.coefficient_lower_bounds
  if coefficient_limits is None or coefficient_lower_bounds is None:
    return _failure(
      status_type.RESPONSE_MATRIX_FAILURE,
      'simultaneous request retained no per-control coefficient bounds',
      request=request,
    )
  ####
  deltas = tuple(column.residual_delta for column in request.response_columns)
  response_rank = _rank(deltas)
  if trace_profile_update:
    print(f'P3_43II_UPDATE rank={response_rank}', flush=True)
  ####
  try:
    if trace_profile_update:
      print('P3_43II_UPDATE regularized-solve-start', flush=True)
    ####
    coefficients, linear_residual = _solve_regularized_coefficients(
      baseline,
      deltas,
      request.regularization,
      coefficient_limits,
      coefficient_lower_bounds,
    )
    if trace_profile_update:
      print('P3_43II_UPDATE regularized-solve-done', flush=True)
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.RESPONSE_MATRIX_FAILURE,
      f'simultaneous response matrix solve failed closed: {error}',
      request=request,
      response_rank=response_rank,
    )
  ####
  control_ids = tuple(column.control_id for column in request.response_columns)

  def build_proposal(
    candidate_coefficients: tuple[float, ...],
    candidate_linear_residual: float,
  ) -> MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateProposal:
    candidate_predicted = tuple(
      baseline[channel]
      + fsum(
        coefficient * delta[channel]
        for coefficient, delta in zip(
          candidate_coefficients,
          deltas,
          strict=True,
        )
      )
      for channel in range(len(baseline))
    )
    return MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateProposal(
      baseline_residual_vector=baseline,
      predicted_residual_vector=candidate_predicted,
      control_ids=control_ids,
      coefficients=candidate_coefficients,
      response_rank=response_rank,
      linear_system_residual=candidate_linear_residual,
      regularization=request.regularization,
      coefficient_limit=request.coefficient_limit,
      coefficient_limits=coefficient_limits,
      coefficient_lower_bounds=coefficient_lower_bounds,
      frontier_direction_mode=request.geometry_direction_mode,
      channel_names=request.residual_channel_names,
      physical_centerline_boundary_equation_requested=(
        request.use_physical_centerline_boundary_equation
      ),
    )
  ####

  proposal = build_proposal(coefficients, linear_residual)
  candidate_count = 1
  bounded_feasibility_search_used = False
  componentwise_candidate = bool(
    proposal.bounded
    and proposal.predicted_nonnegative
    and proposal.componentwise_non_worsening
    and proposal.strict_component_descent
  )
  if not componentwise_candidate and deltas:
    bounded_feasibility_search_used = True
    candidate_count += 1
    if trace_profile_update:
      print('P3_43II_UPDATE bounded-lp-start', flush=True)
    ####
    constrained_coefficients = _bounded_componentwise_candidate(
      baseline,
      deltas,
      coefficient_limits,
      coefficient_lower_bounds,
    )
    if trace_profile_update:
      print(
        'P3_43II_UPDATE bounded-lp-done '
        f'feasible={constrained_coefficients is not None}',
        flush=True,
      )
    ####
    if constrained_coefficients is not None:
      resolved_coefficients = tuple(
        float(value) for value in constrained_coefficients
      )
      candidate = build_proposal(
        resolved_coefficients,
        _normal_system_residual(
          baseline,
          deltas,
          request.regularization,
          resolved_coefficients,
        ),
      )
      if (
        candidate.bounded
        and candidate.predicted_nonnegative
        and candidate.componentwise_non_worsening
        and candidate.strict_component_descent
      ):
        proposal = candidate
      ####
    ####
  ####
  non_worsening = proposal.componentwise_non_worsening
  strict = proposal.strict_component_descent
  norm_descent = proposal.strict_norm_descent
  admitted = bool(
    proposal.bounded
    and proposal.predicted_nonnegative
    and (
      (non_worsening and strict)
      or (request.allow_norm_descent and norm_descent)
    )
  )
  if not proposal.predicted_nonnegative:
    status = status_type.PREDICTED_RESIDUAL_FAILURE
    message = (
      'simultaneous response update predicted a negative residual channel; '
      'no clipping or component repair was applied'
    )
  elif admitted:
    status = status_type.CONVERGED_RESEARCH_SIMULTANEOUS_UPDATE
    message = (
      'all retained complete residual channels were solved in one bounded '
      'simultaneous research update; physical field re-solve remains required'
      if not bounded_feasibility_search_used
      else 'bounded component-wise linear response solve found an admitted '
      'response-space control; physical field re-solve remains required'
    )
  else:
    status = status_type.OPEN_COMPONENTWISE_ADMISSION
    message = (
      'simultaneous update retained its bounded prediction but failed the '
      'default component-wise admission gate; no norm-only promotion occurred'
      if not bounded_feasibility_search_used
      else 'bounded component-wise linear response solve found no admitted '
      'control; no norm-only promotion occurred'
    )
  ####
  return MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult(
    status=status,
    request=request,
    proposal=proposal,
    response_rank=response_rank,
    componentwise_non_worsening=non_worsening,
    strict_component_descent=strict,
    strict_norm_descent=norm_descent,
    admitted=admitted,
    candidate_count=candidate_count,
    bounded_feasibility_search_used=bounded_feasibility_search_used,
    independent_audit_verified=True,
    mixed_characteristic_boundary_consumed=mixed_boundary_consumed,
    mixed_characteristic_boundary_audit_verified=mixed_boundary_audit_verified,
    mixed_boundary_residual_consumed=mixed_boundary_residual_consumed,
    mixed_boundary_residual_audit_verified=(
      mixed_boundary_residual_audit_verified
    ),
    physical_centerline_boundary_equation_requested=(
      request.use_physical_centerline_boundary_equation
    ),
    message=message,
  )
####


def audit_reflected_domain_global_mixed_regime_simultaneous_residual_update(
  result: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
) -> MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAudit:
  """Replay the algebraic update and compare its full decision record."""

  audit_type = MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAuditStatus
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAudit(
      status=audit_type.INVALID_INPUT,
      candidate=None,
      message='result must be a typed simultaneous-update result',
    )
  ####
  if result.request is None:
    return MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAudit(
      status=audit_type.INVALID_INPUT,
      candidate=result,
      message='result retains no request for replay',
    )
  ####
  try:
    replay = run_reflected_domain_global_mixed_regime_simultaneous_residual_update(
      result.request
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAudit(
      status=audit_type.REPLAY_FAILURE,
      candidate=result,
      message=f'simultaneous-update replay raised: {error}',
    )
  ####
  # The update runner returns the exact immutable request object it consumed.
  # Identity proves the complete nested evidence was preserved and avoids
  # rebuilding large solver reports solely to compare the same input graph.
  request_replayed = replay.request is result.request
  proposal_replayed = bool(
    (replay.proposal is None)
    if result.proposal is None
    else replay.proposal is not None
    and replay.proposal.as_report() == result.proposal.as_report()
  )
  decision_replayed = bool(
    replay.status is result.status
    and replay.response_rank == result.response_rank
    and replay.componentwise_non_worsening == result.componentwise_non_worsening
    and replay.strict_component_descent == result.strict_component_descent
    and replay.strict_norm_descent == result.strict_norm_descent
    and replay.admitted == result.admitted
    and replay.candidate_count == result.candidate_count
    and replay.bounded_feasibility_search_used
    == result.bounded_feasibility_search_used
    and replay.independent_audit_verified == result.independent_audit_verified
    and replay.mixed_characteristic_boundary_consumed
    == result.mixed_characteristic_boundary_consumed
    and replay.mixed_characteristic_boundary_audit_verified
    == result.mixed_characteristic_boundary_audit_verified
    and replay.mixed_boundary_residual_consumed
    == result.mixed_boundary_residual_consumed
    and replay.mixed_boundary_residual_audit_verified
    == result.mixed_boundary_residual_audit_verified
    and replay.chain_promotion_blocked
    and not replay.production_claim_allowed
  )
  independent = bool(request_replayed and proposal_replayed and decision_replayed)
  return MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAudit(
    status=(
      audit_type.VERIFIED_RESEARCH_SIMULTANEOUS_UPDATE
      if independent
      else audit_type.LINEAGE_FAILURE
    ),
    candidate=result,
    request_replayed=request_replayed,
    proposal_replayed=proposal_replayed,
    decision_replayed=decision_replayed,
    independent_replay_verified=independent,
    message=(
      'independent replay reproduced the complete simultaneous response solve '
      'and admission decision'
      if independent
      else 'independent replay did not reproduce the simultaneous response solve'
    ),
  )
####


def _physical_resolve_failure(
  status: MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveStatus,
  message: str,
  *,
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult | None = None,
  update_result: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult | None = None,
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None,
  coupled_state_update: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult | None = None,
  coupled_state_update_consumed: bool = False,
  precomputed_state_update_consumed: bool = False,
  state_profile_direction_gain: float | None = None,
  state_profile_direction_sign: int | None = None,
  normal_displacements: tuple[float, ...] = (),
  attachment_tangent_displacement: float | None = None,
  physical_continuation_scales: tuple[float, ...] = (1.0,),
  physical_continuation_trial_count: int = 0,
  physical_continuation_rejections: tuple[str, ...] = (),
) -> MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult:
  physical_requested = bool(
    update_result is not None
    and update_result.physical_centerline_boundary_equation_requested
  )
  return MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult(
    status=status,
    response=response,
    update_result=update_result,
    source_state=source_state,
    coupled_state_update=coupled_state_update,
    coupled_state_update_consumed=coupled_state_update_consumed,
    precomputed_state_update_consumed=precomputed_state_update_consumed,
    state_profile_direction_gain=state_profile_direction_gain,
    state_profile_direction_sign=state_profile_direction_sign,
    normal_displacements_m=normal_displacements,
    attachment_tangent_displacement_m=attachment_tangent_displacement,
    physical_continuation_scales=physical_continuation_scales,
    physical_continuation_trial_count=physical_continuation_trial_count,
    physical_continuation_rejections=physical_continuation_rejections,
    physical_centerline_boundary_equation_requested=physical_requested,
    message=message,
  )
####


def run_reflected_domain_global_mixed_regime_simultaneous_physical_resolve(
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  update_result: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
  *,
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None,
  precomputed_state_update: (
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult | None
  ) = None,
  coupled_state_update_options: Mapping[str, Any] | None = None,
  continuation_scales: tuple[float, ...] = (1.0, 0.5, 0.25),
  require_signed_residual_direction_admission: bool = False,
) -> MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult:
  """Consume an admitted response proposal through a physical field re-solve."""

  return _run_reflected_domain_global_mixed_regime_simultaneous_physical_resolve(
    response,
    update_result,
    source_state=source_state,
    precomputed_state_update=precomputed_state_update,
    coupled_state_update_options=coupled_state_update_options,
    continuation_scales=continuation_scales,
    require_signed_residual_direction_admission=(
      require_signed_residual_direction_admission
    ),
  )
####


def run_reflected_domain_global_mixed_regime_physical_response_probe(
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  update_result: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
  update_audit: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAudit,
  *,
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None,
  precomputed_state_update: (
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult | None
  ) = None,
  coupled_state_update_options: Mapping[str, Any] | None = None,
  continuation_scales: tuple[float, ...] = (1.0, 0.5, 0.25),
  require_signed_residual_direction_admission: bool = False,
) -> MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeResult:
  """Measure an independently replayed, algebraically rejected proposal.

  This explicit research path applies the proposal only to observe its exact
  nonlinear state-plus-geometry response. The returned measurement never
  changes the input proposal's admission state and always remains blocked from
  chain promotion and production claims.
  """

  probe_status = MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeStatus
  if not isinstance(
    response,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  ):
    return MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeResult(
      status=probe_status.INVALID_INPUT,
      response=None,
      update_result=None,
      update_audit=None,
      physical_resolve=None,
      message='response must be a typed full-vector geometry response',
    )
  ####
  if not isinstance(
    update_result,
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
  ):
    return MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeResult(
      status=probe_status.INVALID_INPUT,
      response=response,
      update_result=None,
      update_audit=None,
      physical_resolve=None,
      baseline_residual_vector=response.baseline_residual_vector,
      message='update_result must be a typed simultaneous update result',
    )
  ####
  if not isinstance(
    update_audit,
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAudit,
  ):
    return MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeResult(
      status=probe_status.INVALID_INPUT,
      response=response,
      update_result=update_result,
      update_audit=None,
      physical_resolve=None,
      baseline_residual_vector=response.baseline_residual_vector,
      message='update_audit must be a typed independent update audit',
    )
  ####
  request = update_result.request
  source_fingerprint = (
    None
    if response.source_closure is None
    else moc_reflected_domain_global_physical_closure_fingerprint(
      response.source_closure
    )
  )
  valid_unadmitted_result = bool(
    response.converged
    and update_audit.candidate is update_result
    and update_audit.converged
    and not update_result.admitted
    and not update_result.converged
    and update_result.proposal is not None
    and request is not None
    and update_result.status
    in (
      MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus
      .OPEN_COMPONENTWISE_ADMISSION,
      MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus
      .PREDICTED_RESIDUAL_FAILURE,
    )
    and source_fingerprint is not None
    and request.source_closure_fingerprint == source_fingerprint
    and request.baseline_residual_vector == response.baseline_residual_vector
    and update_result.proposal.baseline_residual_vector
    == response.baseline_residual_vector
  )
  if not valid_unadmitted_result:
    return MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeResult(
      status=probe_status.INVALID_INPUT,
      response=response,
      update_result=update_result,
      update_audit=update_audit,
      physical_resolve=None,
      baseline_residual_vector=response.baseline_residual_vector,
      message=(
        'physical response probe requires the exact response baseline and '
        'source, an independently replayed unadmitted proposal, and its audit'
      ),
    )
  ####
  assert request is not None
  assert update_result.proposal is not None
  response_probes = {
    f'{probe.update_mode}.probe-{probe.probe_index}': probe
    for probe in response.probes
  }
  controls_match_response = True
  for control_id, column in zip(
    update_result.proposal.control_ids,
    request.response_columns,
    strict=True,
  ):
    if control_id != column.control_id:
      controls_match_response = False
      break
    ####
    if column.update_mode in {'normal', 'attachment-tangent'}:
      measured_probe = response_probes.get(control_id)
      if (
        measured_probe is None
        or not measured_probe.converged
        or measured_probe.displacements_m != column.displacement_m
        or measured_probe.residual_vector != column.response_residual_vector
      ):
        controls_match_response = False
        break
      ####
    elif column.update_mode == 'state-profile':
      state_probe = column.state_profile_probe
      state_audit = column.state_profile_probe_audit
      if (
        state_probe is None
        or state_probe.request is None
        or state_probe.request.response is not response
        or state_audit is None
        or not state_audit.converged
        or state_audit.candidate is not state_probe
      ):
        controls_match_response = False
        break
      ####
    elif column.update_mode == 'pressure-correction':
      if (
        column.pressure_correction_feedback is None
        or column.pressure_correction_feedback.request is None
        or column.pressure_correction_feedback.request.source_closure
        is not response.source_closure
      ):
        controls_match_response = False
        break
      ####
    else:
      controls_match_response = False
      break
    ####
  ####
  if not controls_match_response:
    return MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeResult(
      status=probe_status.INVALID_INPUT,
      response=response,
      update_result=update_result,
      update_audit=update_audit,
      physical_resolve=None,
      baseline_residual_vector=response.baseline_residual_vector,
      message=(
        'physical response probe rejected controls that do not map exactly '
        'to the independently measured source response'
      ),
    )
  ####
  physical = _run_reflected_domain_global_mixed_regime_simultaneous_physical_resolve(
    response,
    update_result,
    source_state=source_state,
    precomputed_state_update=precomputed_state_update,
    coupled_state_update_options=coupled_state_update_options,
    continuation_scales=continuation_scales,
    require_signed_residual_direction_admission=(
      require_signed_residual_direction_admission
    ),
    allow_unadmitted_research_probe=True,
  )
  measured = (
    physical.complete_vector_residual
    if physical.complete_vector_recheck_verified
    else ()
  )
  baseline = response.baseline_residual_vector
  delta = (
    tuple(observed - reference for reference, observed in zip(baseline, measured, strict=True))
    if measured
    else ()
  )
  state_only_feedback_audit = None
  state_only_residual: tuple[float, ...] = ()
  state_only_delta: tuple[float, ...] = ()
  state_only_message = 'state-only full-vector recheck was not available'
  state_matched_geometry_response: (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult | None
  ) = None
  state_matched_geometry_response_audit: (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAudit | None
  ) = None
  state_matched_geometry_response_message = (
    'state-matched geometry response was not available'
  )
  state_update = physical.coupled_state_update
  selected_state = (
    None if state_update is None else state_update.selected_state
  )
  selected_state_closure = (
    None if selected_state is None else selected_state.final_closure
  )
  if selected_state_closure is not None:
    try:
      (
        _,
        state_only_audit,
        measured_state_only,
        _,
        _,
        _,
        state_only_recheck_verified,
      ) = _run_complete_vector_recheck(
        response,
        selected_state_closure,
        baseline,
      )
      if state_only_recheck_verified and state_only_audit.converged:
        state_only_feedback_audit = state_only_audit
        state_only_residual = measured_state_only
        state_only_delta = tuple(
          value - reference
          for reference, value in zip(baseline, state_only_residual, strict=True)
        )
        state_only_message = (
          'solver-owned state update independently remeasured before the '
          'combined geometry continuation'
        )
      else:
        state_only_message = (
          'state-only full-vector recheck completed without an independently '
          'verified measurement'
        )
      ####
    except (
      ArithmeticError,
      FloatingPointError,
      RuntimeError,
      TypeError,
      ValueError,
    ) as error:
      state_only_message = f'state-only full-vector recheck remained open: {error}'
    ####
  ####
  selected_state_update_audited = bool(
    physical.coupled_state_update_consumed
    and state_update is not None
    and state_update.selected_state_audit is not None
    and state_update.selected_state_audit.converged
    and selected_state is not None
    and selected_state.state_available
  )
  if (
    selected_state_closure is not None
    and selected_state_update_audited
    and response.request is not None
  ):
    try:
      if response.source_closure is selected_state_closure:
        state_matched_geometry_response = response
        state_matched_geometry_response_message = (
          'input geometry response already uses the exact selected '
          'solver-updated closure'
        )
      else:
        state_matched_request = replace(
          response.request,
          source_closure=selected_state_closure,
          source=(f'{response.request.source}:state-matched'),
        )
        state_matched_geometry_response = (
          run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_probe(
            state_matched_request
          )
        )
      ####
      state_matched_geometry_response_audit = (
        audit_reflected_domain_global_mixed_regime_full_residual_vector_geometry_probe(
          state_matched_geometry_response
        )
      )
      state_matched_geometry_response_message = (
        state_matched_geometry_response_message
        if response.source_closure is selected_state_closure
        else 'geometry controls were remeasured from the exact solver-updated '
        'closure with a complete-vector baseline and nested replay audits'
      )
      state_matched_geometry_response_message = (
        state_matched_geometry_response_message
        if (
          state_matched_geometry_response.converged
          and state_matched_geometry_response.independent_audit_verified
          and state_matched_geometry_response_audit.converged
        )
        else 'state-matched geometry response was retained, but its complete '
        'matrix or independent audit remains open'
      )
    except (
      ArithmeticError,
      FloatingPointError,
      RuntimeError,
      TypeError,
      ValueError,
    ) as error:
      state_matched_geometry_response_message = (
        f'state-matched geometry response remained open: {error}'
      )
    ####
  elif selected_state_closure is not None and not selected_state_update_audited:
    state_matched_geometry_response_message = (
      'state-matched geometry response was not run because the selected '
      'solver-owned state lacks an independently verified state audit'
    )
  ####
  measurement_verified = bool(
    update_audit.converged
    and physical.independent_audit_verified
    and physical.coupled_state_update_consumed
    and physical.coupled_state_update is not None
    and physical.coupled_state_update.selected_state_audit is not None
    and physical.coupled_state_update.selected_state_audit.converged
    and physical.physical_request is not None
    and physical.physical_request.allow_simultaneous_dimensioned_controls
    and physical.physical_exchange is not None
    and (
      physical.physical_exchange.converged
      or physical.physical_exchange.probe_completed
    )
    and physical.physical_exchange.final_closure is not None
    and physical.physical_exchange_audit is not None
    and physical.physical_exchange_audit.converged
    and physical.complete_vector_feedback is not None
    and physical.complete_vector_feedback_audit is not None
    and physical.complete_vector_feedback_audit.converged
    and physical.complete_vector_recheck_verified
    and len(measured) == len(baseline)
  )
  return MocReflectedDomainGlobalMixedRegimePhysicalResponseProbeResult(
    status=(
      probe_status.VERIFIED_RESEARCH_PHYSICAL_RESPONSE_PROBE
      if measurement_verified
      else probe_status.OPEN_PHYSICAL_RESPONSE_PROBE
    ),
    response=response,
    update_result=update_result,
    update_audit=update_audit,
    physical_resolve=physical,
    baseline_residual_vector=baseline,
    measured_residual_vector=measured,
    response_delta_vector=delta,
    state_only_feedback_audit=state_only_feedback_audit,
    state_only_residual_vector=state_only_residual,
    state_only_delta_vector=state_only_delta,
    state_only_recheck_message=state_only_message,
    state_matched_geometry_response=state_matched_geometry_response,
    state_matched_geometry_response_audit=state_matched_geometry_response_audit,
    state_matched_geometry_response_message=state_matched_geometry_response_message,
    message=(
      'exact combined state-and-geometry physical response independently '
      'measured across the complete vector; the original proposal remains '
      'unadmitted and this diagnostic cannot be promoted'
      if measurement_verified
      else 'combined physical response remained open; the proposal remains '
      'unadmitted and no claim ceiling changed'
    ),
  )
####


def _combined_dimensioned_controls(
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  update_result: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
  base_request: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest,
) -> tuple[
  tuple[float, ...],
  float | None,
  float | None,
  float | None,
  MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn | None,
]:
  """Map response coefficients to bounded physical solver controls."""

  if update_result.request is None or update_result.proposal is None:
    raise ValueError('simultaneous update retained no request or proposal')
  ####
  if not response.probes:
    raise ValueError('simultaneous physical resolve requires retained probes')
  ####
  packet = build_reflected_domain_global_mixed_regime_frontier_residual_packet(
    base_request.source_frontier_step
  )
  normal = [0.0] * packet.sample_count
  tangent = 0.0
  saw_normal = False
  saw_tangent = False
  profile_signed_gains: list[float] = []
  pressure_fraction = 0.0
  pressure_column = None
  probe_by_control = {
    f'{probe.update_mode}.probe-{probe.probe_index}': probe
    for probe in response.probes
  }
  for control_id, coefficient, column in zip(
    update_result.proposal.control_ids,
    update_result.proposal.coefficients,
    update_result.request.response_columns,
    strict=True,
  ):
    if column.control_id != control_id:
      raise ValueError(
        'simultaneous proposal control order does not match its response columns'
      )
    ####
    if column.update_mode == 'normal':
      probe = probe_by_control.get(control_id)
      if probe is None or not probe.converged:
        raise ValueError(
          f'simultaneous proposal control {control_id!r} has no converged probe'
        )
      ####
      saw_normal = True
      if len(column.displacement_m) != packet.sample_count:
        raise ValueError(
          'normal simultaneous controls must align with the source packet'
        )
      ####
      for index, displacement in enumerate(column.displacement_m):
        normal[index] += coefficient * displacement
      ####
    elif column.update_mode == 'attachment-tangent':
      probe = probe_by_control.get(control_id)
      if probe is None or not probe.converged:
        raise ValueError(
          f'simultaneous proposal control {control_id!r} has no converged probe'
        )
      ####
      saw_tangent = True
      if len(column.displacement_m) != 1:
        raise ValueError('attachment-tangent controls require one displacement')
      ####
      tangent += coefficient * column.displacement_m[0]
    elif column.update_mode == 'state-profile':
      if (
        column.state_profile_probe is None
        or column.state_profile_probe_audit is None
        or not column.state_profile_probe.converged
        or not column.state_profile_probe_audit.converged
      ):
        raise ValueError(
          'state-profile control requires its measured, independently replayed response'
        )
      ####
      probe_request = column.state_profile_probe.request
      if probe_request is None:
        raise ValueError('state-profile response has no retained probe request')
      ####
      profile_signed_gains.append(
        probe_request.profile_orientation
        * _realize_state_profile_gain(
          float(column.state_profile_gain),
          coefficient,
        )
      )
    elif column.update_mode == 'pressure-correction':
      if pressure_column is not None:
        raise ValueError(
          'one physical resolve may consume at most one measured pressure '
          'correction response column'
        )
      ####
      pressure_feedback = column.pressure_correction_feedback
      pressure_audit = column.pressure_correction_feedback_audit
      baseline_feedback = column.pressure_correction_baseline_feedback
      baseline_audit = column.pressure_correction_baseline_audit
      if (
        pressure_feedback is None
        or pressure_audit is None
        or baseline_feedback is None
        or baseline_audit is None
        or not pressure_feedback.feedback_completed
        or not pressure_feedback.independent_audit_verified
        or not baseline_feedback.feedback_completed
        or not baseline_feedback.independent_audit_verified
        or not pressure_audit.converged
        or not baseline_audit.converged
        or pressure_feedback.request is None
        or baseline_feedback.request is None
        or pressure_feedback.request.source_closure is not response.source_closure
        or baseline_feedback.request.source_closure is not response.source_closure
      ):
        raise ValueError(
          'pressure-correction response must retain independently audited '
          'feedback from the exact geometry-response source closure'
        )
      ####
      pressure_fraction = _realize_pressure_correction_fraction(
        float(column.pressure_correction_fraction),
        coefficient,
      )
      pressure_column = column
    else:
      raise ValueError(f'unsupported simultaneous update mode {column.update_mode!r}')
    ####
  ####
  resolved_normal = tuple(float(value) for value in normal)
  resolved_tangent = float(tangent) if saw_tangent and tangent != 0.0 else None
  if not saw_normal:
    raise ValueError(
      'simultaneous physical resolve requires at least one normal geometry '
      'response column'
    )
  ####
  maximum = base_request.maximum_displacement_m
  if any(abs(value) > maximum + 1.0e-15 * max(1.0, maximum) for value in resolved_normal):
    raise ValueError('combined normal control exceeds the physical displacement bound')
  ####
  if resolved_tangent is not None and (
    not isfinite(resolved_tangent)
    or abs(resolved_tangent) > maximum + 1.0e-15 * max(1.0, maximum)
  ):
    raise ValueError(
      'combined attachment-tangent control must be finite and bounded'
    )
  ####
  if not any(abs(value) > 0.0 for value in resolved_normal) and (
    resolved_tangent is None
  ):
    raise ValueError('combined physical geometry proposal contains no movement')
  ####
  profile_signed_gain = fsum(profile_signed_gains)
  if abs(profile_signed_gain) > 1.0:
    raise ValueError('combined state-profile gain exceeds its declared bound')
  ####
  profile_gain = (
    abs(profile_signed_gain)
    if abs(profile_signed_gain) > 1.0e-15
    else None
  )
  realized_pressure_fraction = (
    pressure_fraction if pressure_column is not None else None
  )
  if realized_pressure_fraction is not None and realized_pressure_fraction > 1.0:
    raise ValueError(
      'realized pressure-correction fraction exceeds the operator bound of one'
    )
  ####
  return (
    resolved_normal,
    resolved_tangent,
    profile_gain,
    realized_pressure_fraction,
    pressure_column,
  )
####


def _realize_state_profile_gain(probe_gain: float, coefficient: float) -> float:
  """Map a measured one-sided profile control into its bounded physical gain."""

  resolved_probe_gain = _positive(probe_gain, 'state-profile probe gain')
  resolved_coefficient = float(coefficient)
  if not isfinite(resolved_coefficient):
    raise ValueError('state-profile coefficient must be finite')
  ####
  if resolved_coefficient < 0.0:
    raise ValueError(
      'negative state-profile coefficients are not admitted because the '
      'opposite profile direction was not measured'
    )
  ####
  gain = resolved_probe_gain * resolved_coefficient
  if gain > 1.0:
    raise ValueError('combined state-profile gain exceeds its declared bound')
  ####
  return gain
####


def _realize_pressure_correction_fraction(
  measured_fraction: float,
  coefficient: float,
) -> float:
  """Scale the one-sided measured pressure response within its physical bound."""

  fraction = _positive(measured_fraction, 'measured pressure fraction')
  if fraction > 1.0:
    raise ValueError('measured pressure fraction must be no greater than one')
  ####
  resolved_coefficient = float(coefficient)
  if not isfinite(resolved_coefficient) or resolved_coefficient < 0.0:
    raise ValueError('pressure-correction coefficient must be finite and nonnegative')
  ####
  realized = fraction * resolved_coefficient
  if not isfinite(realized) or realized > 1.0:
    raise ValueError('realized pressure fraction exceeds the physical bound')
  ####
  return realized
####


def _pressure_correction_options_for_fraction(
  column: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn,
  pressure_fraction: float,
) -> dict[str, Any] | None:
  """Retain measured operator settings while fixing one scaled trial fraction."""

  fraction = float(pressure_fraction)
  if not isfinite(fraction) or fraction < 0.0 or fraction > 1.0:
    raise ValueError('pressure_fraction must be finite and in [0, 1]')
  ####
  if fraction == 0.0:
    return None
  ####
  if column.update_mode != 'pressure-correction':
    raise ValueError('pressure fraction requires a pressure-correction response')
  ####
  feedback = column.pressure_correction_feedback
  if feedback is None or feedback.request is None:
    raise ValueError('pressure response retains no corrected feedback request')
  ####
  options = dict(
    feedback.request.characteristic_pressure_correction_options or {}
  )
  options['fractions'] = (0.0, fraction)
  return options
####


def _combined_state_profile_gain(
  update_result: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
) -> tuple[
  float | None,
  MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult | None,
]:
  """Resolve the admitted state-profile coefficient and its exact evidence."""

  if update_result.request is None or update_result.proposal is None:
    raise ValueError('simultaneous update retained no request or proposal')
  ####
  selected_gain: float | None = None
  selected_probe = None
  signed_gains: list[float] = []
  probes_by_orientation: dict[
    int,
    MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult,
  ] = {}
  for control_id, coefficient, column in zip(
    update_result.proposal.control_ids,
    update_result.proposal.coefficients,
    update_result.request.response_columns,
    strict=True,
  ):
    if control_id != column.control_id:
      raise ValueError('simultaneous proposal control ordering changed')
    ####
    if column.update_mode != 'state-profile':
      continue
    ####
    if column.state_profile_probe is None or column.state_profile_probe_audit is None:
      raise ValueError('state-profile control has no retained measured response')
    ####
    probe_request = column.state_profile_probe.request
    if probe_request is None:
      raise ValueError('state-profile response has no retained probe request')
    ####
    gain = _realize_state_profile_gain(
      float(column.state_profile_gain),
      coefficient,
    )
    signed_gains.append(probe_request.profile_orientation * gain)
    probes_by_orientation[probe_request.profile_orientation] = (
      column.state_profile_probe
    )
  ####
  if signed_gains:
    signed_gain = fsum(signed_gains)
    if abs(signed_gain) > 1.0:
      raise ValueError('combined state-profile gain exceeds its declared bound')
    ####
    if abs(signed_gain) > 1.0e-15:
      orientation = 1 if signed_gain > 0.0 else -1
      selected_probe = probes_by_orientation.get(orientation)
      if selected_probe is None:
        raise ValueError(
          'combined state-profile control selected an unmeasured orientation'
        )
      ####
      selected_gain = abs(signed_gain)
    ####
  ####
  return selected_gain, selected_probe
####


def _run_complete_vector_recheck(
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  baseline: tuple[float, ...],
  *,
  consume_characteristic_pressure_correction: bool | None = None,
  characteristic_pressure_correction_options: Mapping[str, Any] | None = None,
) -> tuple[
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
  tuple[float, ...],
  bool,
  bool,
  bool,
  bool,
]:
  """Re-measure all retained channels from the physically re-solved closure."""

  request = response.request
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest,
  ):
    raise ValueError('complete-vector recheck requires the retained probe request')
  ####
  consume_pressure_correction = (
    request.consume_characteristic_pressure_correction
    if consume_characteristic_pressure_correction is None
    else consume_characteristic_pressure_correction
  )
  if not isinstance(consume_pressure_correction, bool):
    raise TypeError('consume_characteristic_pressure_correction must be a bool')
  ####
  if characteristic_pressure_correction_options is not None and not isinstance(
    characteristic_pressure_correction_options,
    Mapping,
  ):
    raise TypeError('characteristic_pressure_correction_options must be a mapping')
  ####
  if characteristic_pressure_correction_options is None:
    pressure_options_source = (
      request.characteristic_pressure_correction_options or {}
    )
  else:
    pressure_options_source = characteristic_pressure_correction_options
  ####
  pressure_options = (
    dict(pressure_options_source) if consume_pressure_correction else None
  )
  strict_feedback = request.require_strict_feedback
  feedback_request = (
    MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackRequest(
      source_closure=closure,
      reference_total_temperature_K=request.reference_total_temperature_K,
      maximum_iterations=1,
      downstream_feedback_iterations=request.downstream_feedback_iterations,
      maximum_frame_extension_m=request.maximum_frame_extension_m,
      downstream_options=dict(request.downstream_options or {}),
      frontier_step_options=dict(request.frontier_step_options or {}),
      two_sided_request_options=dict(request.two_sided_request_options or {}),
      frontier_component_tolerance=request.frontier_component_tolerance,
      consume_frontier_residual_exchange=False,
      consume_characteristic_pressure_correction=(
        consume_pressure_correction
      ),
      characteristic_pressure_correction_options=pressure_options,
      recheck_after_characteristic_pressure_correction=(
        consume_pressure_correction
      ),
      require_fixed_point=strict_feedback,
      require_aggregate_residual_tolerance=strict_feedback,
      use_physical_centerline_boundary_equation=(
        request.use_physical_centerline_boundary_equation
      ),
    )
  )
  feedback = run_reflected_domain_global_mixed_regime_joint_state_frontier_feedback(
    feedback_request
  )
  feedback_audit = audit_reflected_domain_global_mixed_regime_joint_state_frontier_feedback(
    feedback
  )
  if (
    not feedback.feedback_completed
    or not feedback.iterations
    or not feedback.aggregate_residual_chain_verified
    or not feedback.independent_audit_verified
    or not feedback_audit.converged
    or not feedback.iterations[-1].aggregate_residual_vector_verified
  ):
    raise RuntimeError(
      'complete-vector physical recheck did not retain an independently '
      f'audited aggregate residual vector: {feedback.message}'
    )
  ####
  residual = _vector(
    feedback.iterations[-1].aggregate_residual_vector,
    'complete_vector_residual',
    length=len(baseline),
  )
  componentwise_non_worsening, strict_component_descent = (
    _componentwise_comparison(baseline, residual)
  )
  strict_norm_descent = bool(
    _norm(residual) < _norm(baseline)
    - 1.0e-12 * max(1.0, _norm(baseline))
  )
  recheck_verified = bool(
    feedback_audit.converged
    and feedback.independent_audit_verified
    and feedback.iterations[-1].aggregate_residual_vector_verified
  )
  return (
    feedback,
    feedback_audit,
    residual,
    componentwise_non_worsening,
    strict_component_descent,
    strict_norm_descent,
    recheck_verified,
  )
####


def run_reflected_domain_global_mixed_regime_simultaneous_state_profile_probe(
  request: MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeRequest,
) -> MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult:
  """Measure one profile direction through a fresh solver-owned full-vector solve.

  The profile response is measured from the exact geometry-response source
  closure.  Its local state-update residuals are not used as a substitute for
  the complete vector; the selected closure is independently remeasured by the
  response's retained feedback operator.
  """

  status_type = MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeRequest,
  ):
    return MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult(
      status=status_type.INVALID_INPUT,
      request=None,
      message='request must be a typed simultaneous state-profile probe request',
    )
  ####
  response_request = request.response.request
  if not isinstance(
    response_request,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest,
  ):
    return MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult(
      status=status_type.INVALID_INPUT,
      request=request,
      message='geometry response retains no exact full-vector probe request',
    )
  ####
  if request.profile_direction_mode == 'signed-residual':
    profile_update_controls: dict[str, Any] = {
      'consume_signed_residual_state_profile_direction': True,
      'signed_state_profile_direction_gain': request.profile_gain,
      'signed_state_profile_direction_orientation': request.profile_orientation,
    }
  else:
    profile_update_controls = {
      'consume_audited_downstream_state_profile_response': True,
      'downstream_state_profile_response_options': dict(
        request.downstream_state_profile_response_options or {}
      ),
      'signed_state_profile_direction_orientation': request.profile_orientation,
    }
  ####
  try:
    state_update = run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update(
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest(
        source_state=request.source_state,
        reference_total_temperature_K=(
          response_request.reference_total_temperature_K
        ),
        mixed_characteristic_boundary=request.mixed_characteristic_boundary,
        mixed_characteristic_boundary_audit=(
          request.mixed_characteristic_boundary_audit
        ),
        mixed_boundary_residual=request.mixed_boundary_residual,
        mixed_boundary_residual_audit=request.mixed_boundary_residual_audit,
        require_signed_residual_direction_admission=(
          request.require_signed_residual_direction_admission
        ),
        **profile_update_controls,
        use_physical_centerline_boundary_equation=(
          response_request.use_physical_centerline_boundary_equation
        ),
        **dict(request.coupled_state_update_options or {}),
      )
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult(
      status=status_type.STATE_UPDATE_FAILURE,
      request=request,
      message=f'solver-owned profile response failed closed: {error}',
    )
  ####
  selected_state = state_update.selected_state
  selected_closure = (
    None if selected_state is None else selected_state.final_closure
  )
  state_update_verified = bool(
    state_update.source_lineage_verified
    and state_update.state_update_consumed
    and state_update.candidate_vectors_consistent
    and state_update.independent_replays_verified
    and selected_state is not None
    and selected_state.state_available
    and state_update.selected_state_audit is not None
    and state_update.selected_state_audit.converged
    and isinstance(selected_closure, MocReflectedDomainGlobalPhysicalClosureResult)
  )
  if not state_update_verified or selected_closure is None:
    return MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult(
      status=status_type.STATE_UPDATE_FAILURE,
      request=request,
      coupled_state_update=state_update,
      message=(
        'solver-owned state-profile response did not retain an independently '
        'audited fresh closure'
      ),
    )
  ####
  try:
    (
      feedback,
      feedback_audit,
      residual,
      _,
      _,
      _,
      recheck_verified,
    ) = _run_complete_vector_recheck(
      request.response,
      selected_closure,
      request.response.baseline_residual_vector,
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult(
      status=status_type.COMPLETE_VECTOR_FAILURE,
      request=request,
      coupled_state_update=state_update,
      message=f'complete-vector state-profile recheck failed closed: {error}',
    )
  ####
  if not recheck_verified:
    return MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult(
      status=status_type.COMPLETE_VECTOR_FAILURE,
      request=request,
      coupled_state_update=state_update,
      complete_vector_feedback=feedback,
      complete_vector_feedback_audit=feedback_audit,
      baseline_residual_vector=request.response.baseline_residual_vector,
      response_residual_vector=residual,
      independently_replayed=False,
      message='complete-vector response did not pass independent replay',
    )
  ####
  return MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult(
    status=status_type.CONVERGED_RESEARCH_STATE_PROFILE_PROBE,
    request=request,
    coupled_state_update=state_update,
    complete_vector_feedback=feedback,
    complete_vector_feedback_audit=feedback_audit,
    baseline_residual_vector=request.response.baseline_residual_vector,
    response_residual_vector=residual,
    independently_replayed=True,
    message=(
      'state-profile control was consumed by the exact solver-owned update '
      'and independently remeasured across the complete residual vector; '
      'admission and canonical promotion remain separate'
    ),
  )
####


def audit_reflected_domain_global_mixed_regime_simultaneous_state_profile_probe(
  result: MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult,
) -> MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit:
  """Replay and compare the complete state-profile response measurement."""

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAuditStatus
  )
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      message='result must be a typed simultaneous state-profile probe result',
    )
  ####
  if result.request is None:
    return MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit(
      status=audit_status.INVALID_INPUT,
      candidate=result,
      message='state-profile probe retains no request for replay',
    )
  ####
  try:
    replay = run_reflected_domain_global_mixed_regime_simultaneous_state_profile_probe(
      result.request
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      message=f'state-profile response replay raised: {error}',
    )
  ####
  request_replayed = bool(
    replay.request is not None
    and replay.request.as_report() == result.request.as_report()
  )
  response_replayed = bool(
    replay.status is result.status
    and replay.baseline_residual_vector == result.baseline_residual_vector
    and replay.response_residual_vector == result.response_residual_vector
    and (
      None
      if replay.coupled_state_update is None
      else replay.coupled_state_update.as_report()
    )
    == (
      None
      if result.coupled_state_update is None
      else result.coupled_state_update.as_report()
    )
    and (
      None
      if replay.complete_vector_feedback is None
      else replay.complete_vector_feedback.as_report()
    )
    == (
      None
      if result.complete_vector_feedback is None
      else result.complete_vector_feedback.as_report()
    )
    and (
      None
      if replay.complete_vector_feedback_audit is None
      else replay.complete_vector_feedback_audit.as_report()
    )
    == (
      None
      if result.complete_vector_feedback_audit is None
      else result.complete_vector_feedback_audit.as_report()
    )
    and replay.converged == result.converged
  )
  independent = bool(request_replayed and response_replayed and result.converged)
  return MocReflectedDomainGlobalMixedRegimeSimultaneousStateProfileProbeAudit(
    status=(
      audit_status.VERIFIED_RESEARCH_STATE_PROFILE_PROBE
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    request_replayed=request_replayed,
    response_replayed=response_replayed,
    independent_replay_verified=independent,
    message=(
      'independent replay reproduced the state-profile update and full-vector '
      'measurement'
      if independent
      else 'independent replay did not reproduce the state-profile response'
    ),
  )
####


def _run_reflected_domain_global_mixed_regime_simultaneous_physical_resolve(
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  update_result: MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
  *,
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None,
  precomputed_state_update: (
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult | None
  ) = None,
  coupled_state_update_options: Mapping[str, Any] | None = None,
  continuation_scales: tuple[float, ...] = (1.0, 0.5, 0.25),
  require_signed_residual_direction_admission: bool = False,
  allow_unadmitted_research_probe: bool = False,
) -> MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult:
  """Resolve an admitted proposal or explicitly requested research probe.

  The response matrix and algebraic proposal remain inputs only. The actual
  result is produced by the existing solver-owned geometry refit, global
  closure rebuild, and frontier replay in a bounded continuation. A normal
  call first consumes a fresh solver-owned state update. A state-matched call
  may instead consume an already audited update, but only when its exact
  selected closure and downstream object are the response frame. Each
  continuation scale is rechecked against the complete residual vector; a
  local frontier improvement or geometry-only response cannot admit the trial.
  """

  status_type = MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveStatus
  if not isinstance(
    response,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  ):
    return _physical_resolve_failure(
      status_type.INVALID_INPUT,
      'response must be a typed full-vector geometry response',
    )
  ####
  if not isinstance(
    update_result,
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateResult,
  ):
    return _physical_resolve_failure(
      status_type.INVALID_INPUT,
      'update_result must be a typed simultaneous update result',
      response=response,
    )
  ####
  if not isinstance(require_signed_residual_direction_admission, bool):
    return _physical_resolve_failure(
      status_type.INVALID_INPUT,
      'require_signed_residual_direction_admission must be a bool',
      response=response,
      update_result=update_result,
    )
  ####
  if not isinstance(allow_unadmitted_research_probe, bool):
    return _physical_resolve_failure(
      status_type.INVALID_INPUT,
      'allow_unadmitted_research_probe must be a bool',
      response=response,
      update_result=update_result,
    )
  ####
  if not response.converged:
    return _physical_resolve_failure(
      status_type.CONTROL_COMBINATION_FAILURE,
      'physical resolve requires an independently converged response matrix',
      response=response,
      update_result=update_result,
    )
  ####
  unadmitted_probe_valid = bool(
    allow_unadmitted_research_probe
    and not update_result.admitted
    and update_result.proposal is not None
    and update_result.request is not None
    and update_result.status
    in (
      MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus
      .OPEN_COMPONENTWISE_ADMISSION,
      MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus
      .PREDICTED_RESIDUAL_FAILURE,
    )
  )
  if not update_result.converged and not unadmitted_probe_valid:
    return _physical_resolve_failure(
      status_type.CONTROL_COMBINATION_FAILURE,
      'physical resolve requires an admitted proposal; an unadmitted '
      'proposal is allowed only in the explicit research-probe path',
      response=response,
      update_result=update_result,
    )
  ####
  physical_requested = (
    update_result.physical_centerline_boundary_equation_requested
  )
  response_physical = bool(
    response.request is not None
    and response.request.use_physical_centerline_boundary_equation
  )
  if response.request is not None and physical_requested != response_physical:
    return _physical_resolve_failure(
      status_type.CONTROL_COMBINATION_FAILURE,
      'simultaneous physical resolve rejected a response/update channel '
      'selection mismatch',
      response=response,
      update_result=update_result,
    )
  ####
  if not isinstance(
    source_state,
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
  ):
    return _physical_resolve_failure(
      status_type.COUPLED_STATE_UPDATE_FAILURE,
      'simultaneous physical resolve requires an exact solver-owned '
      'coupled-state packet; geometry response columns alone are insufficient',
      response=response,
      update_result=update_result,
    )
  ####
  if not source_state.state_available:
    return _physical_resolve_failure(
      status_type.COUPLED_STATE_UPDATE_FAILURE,
      'simultaneous physical resolve received a coupled-state packet that '
      'failed its availability gates',
      response=response,
      update_result=update_result,
      source_state=source_state,
    )
  ####
  source_state_physical = bool(
    source_state.request is not None
    and source_state.request.corrector.physical_centerline_boundary_equation_requested
  )
  if source_state.request is not None and source_state_physical != physical_requested:
    return _physical_resolve_failure(
      status_type.COUPLED_STATE_UPDATE_FAILURE,
      'simultaneous physical resolve rejected a coupled-state channel '
      'selection mismatch',
      response=response,
      update_result=update_result,
      source_state=source_state,
    )
  ####
  precomputed_state_update_consumed = False
  if precomputed_state_update is None:
    if response.source_closure is None or (
      source_state.source_closure is not response.source_closure
    ):
      return _physical_resolve_failure(
        status_type.COUPLED_STATE_UPDATE_FAILURE,
        'simultaneous physical resolve rejected a coupled-state packet whose '
        'source closure is not the exact geometry-response source closure',
        response=response,
        update_result=update_result,
        source_state=source_state,
      )
    ####
  else:
    if not isinstance(
      precomputed_state_update,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult,
    ):
      return _physical_resolve_failure(
        status_type.COUPLED_STATE_UPDATE_FAILURE,
        'precomputed_state_update must be a typed solver-owned state update',
        response=response,
        update_result=update_result,
        source_state=source_state,
      )
    ####
    precomputed_request = precomputed_state_update.request
    selected_state = precomputed_state_update.selected_state
    selected_closure = (
      None if selected_state is None else selected_state.final_closure
    )
    selected_downstream = (
      None if selected_state is None else selected_state.final_downstream
    )
    geometry_only_controls = bool(
      update_result.request is not None
      and update_result.request.response_columns
      and all(
        column.update_mode in {'normal', 'attachment-tangent'}
        for column in update_result.request.response_columns
      )
    )
    options_are_empty = bool(
      coupled_state_update_options is None
      or isinstance(coupled_state_update_options, Mapping)
      and not coupled_state_update_options
    )
    precomputed_state_update_valid = bool(
      source_state is not None
      and precomputed_request is not None
      and precomputed_request.source_state is source_state
      and precomputed_state_update.source_lineage_verified
      and precomputed_state_update.state_update_consumed
      and precomputed_state_update.candidate_vectors_consistent
      and precomputed_state_update.independent_replays_verified
      and selected_state is not None
      and selected_state.state_available
      and precomputed_state_update.selected_state_audit is not None
      and precomputed_state_update.selected_state_audit.candidate is selected_state
      and precomputed_state_update.selected_state_audit.converged
      and selected_closure is not None
      and response.source_closure is selected_closure
      and response.request is not None
      and response.request.source_closure is selected_closure
      and selected_downstream is not None
      and selected_downstream.closure is selected_closure
      and selected_downstream.closure_lineage_verified
      and geometry_only_controls
      and options_are_empty
    )
    if not precomputed_state_update_valid:
      return _physical_resolve_failure(
        status_type.COUPLED_STATE_UPDATE_FAILURE,
        'precomputed state update failed exact source, selected-closure, '
        'downstream-lineage, audit, geometry-only-control, or no-readvance checks',
        response=response,
        update_result=update_result,
        source_state=source_state,
        coupled_state_update=precomputed_state_update,
      )
    ####
    precomputed_state_update_consumed = True
  ####
  if coupled_state_update_options is not None and not isinstance(
    coupled_state_update_options,
    Mapping,
  ):
    return _physical_resolve_failure(
      status_type.COUPLED_STATE_UPDATE_FAILURE,
      'coupled_state_update_options must be a mapping when supplied',
      response=response,
      update_result=update_result,
      source_state=source_state,
    )
  ####
  state_profile_direction_sign: int | None = None
  try:
    state_profile_gain, state_profile_probe = _combined_state_profile_gain(
      update_result
    )
    if state_profile_probe is not None:
      if state_profile_probe.request is None or (
        state_profile_probe.request.source_state is not source_state
      ):
        raise ValueError(
          'state-profile probe must retain the exact physical-resolve source state'
        )
      ####
      if (
        state_profile_probe.request.require_signed_residual_direction_admission
        != require_signed_residual_direction_admission
      ):
        raise ValueError(
          'signed-direction admission policy must match the measured '
          'state-profile probe'
        )
      ####
      measured_options = dict(
        state_profile_probe.request.coupled_state_update_options or {}
      )
      supplied_options = dict(coupled_state_update_options or {})
      supplied_options.setdefault(
        'downstream_options',
        dict(response.request.downstream_options or {})
        if response.request is not None
        else {},
      )
      if coupled_state_update_options is not None and supplied_options != measured_options:
        raise ValueError(
          'physical state-update options must match the measured state-profile probe'
        )
      ####
      state_update_options = measured_options
      if state_profile_gain is not None and state_profile_gain > 0.0:
        assert state_profile_probe.request is not None
        probe_request = state_profile_probe.request
        state_profile_direction_sign = (
          probe_request.profile_orientation
        )
        state_update_options[
          'signed_state_profile_direction_orientation'
        ] = state_profile_direction_sign
        if probe_request.profile_direction_mode == 'signed-residual':
          state_update_options[
            'consume_signed_residual_state_profile_direction'
          ] = True
          state_update_options[
            'signed_state_profile_direction_gain'
          ] = state_profile_gain
        else:
          state_update_options[
            'consume_audited_downstream_state_profile_response'
          ] = True
          downstream_response_options = dict(
            probe_request.downstream_state_profile_response_options or {}
          )
          downstream_response_options['coefficient_limit'] = state_profile_gain
          state_update_options[
            'downstream_state_profile_response_options'
          ] = downstream_response_options
        ####
      ####
    else:
      state_profile_gain = None
      state_update_options = dict(coupled_state_update_options or {})
    ####
    reserved_state_update_options = tuple(
      key
      for key in (
        'source_state',
        'reference_total_temperature_K',
        'mixed_characteristic_boundary',
        'mixed_characteristic_boundary_audit',
        'mixed_boundary_residual',
        'mixed_boundary_residual_audit',
      )
      if key in state_update_options
    )
    if reserved_state_update_options:
      raise ValueError(
        'coupled_state_update_options cannot override positional or '
        'exact mixed-boundary handoff fields: '
        + ', '.join(reserved_state_update_options)
      )
    ####
    if 'downstream_options' not in state_update_options:
      state_update_options['downstream_options'] = dict(
        response.request.downstream_options or {}
      ) if response.request is not None else {}
    ####
    if 'require_signed_residual_direction_admission' not in state_update_options:
      state_update_options[
        'require_signed_residual_direction_admission'
      ] = require_signed_residual_direction_admission
    ####
    requested_physical = state_update_options.get(
      'use_physical_centerline_boundary_equation',
      physical_requested,
    )
    if not isinstance(requested_physical, bool):
      raise TypeError(
        'use_physical_centerline_boundary_equation must be a bool'
      )
    ####
    if requested_physical != physical_requested:
      raise ValueError(
        'coupled-state update channel selection must match the simultaneous '
        'response contract'
      )
    ####
    state_update_options[
      'use_physical_centerline_boundary_equation'
    ] = physical_requested
    if precomputed_state_update is not None:
      if state_profile_gain is not None or state_profile_probe is not None:
        raise ValueError(
          'precomputed-state physical resolve only accepts geometry controls '
          'measured from the selected-state frame'
        )
      ####
      state_update = precomputed_state_update
    else:
      state_update = run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update(
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest(
          source_state=source_state,
          reference_total_temperature_K=(
            response.request.reference_total_temperature_K
            if response.request is not None
            else 1500.0
          ),
          mixed_characteristic_boundary=(
            None
            if update_result.request is None
            else update_result.request.mixed_characteristic_boundary
          ),
          mixed_characteristic_boundary_audit=(
            None
            if update_result.request is None
            else update_result.request.mixed_characteristic_boundary_audit
          ),
          mixed_boundary_residual=(
            None
            if update_result.request is None
            else update_result.request.mixed_boundary_residual
          ),
          mixed_boundary_residual_audit=(
            None
            if update_result.request is None
            else update_result.request.mixed_boundary_residual_audit
          ),
          **state_update_options,
        )
      )
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _physical_resolve_failure(
      status_type.COUPLED_STATE_UPDATE_FAILURE,
      f'coupled-state update request failed closed: {error}',
      response=response,
      update_result=update_result,
      source_state=source_state,
      precomputed_state_update_consumed=precomputed_state_update_consumed,
    )
  ####
  coupled_state_update_consumed = bool(
    state_update.source_lineage_verified
    and state_update.state_update_consumed
    and state_update.candidate_vectors_consistent
    and state_update.independent_replays_verified
    and state_update.selected_state is not None
    and state_update.selected_state.state_available
    and state_update.selected_state_audit is not None
    and state_update.selected_state_audit.converged
  )
  state_context = {
    'source_state': source_state,
    'coupled_state_update': state_update,
    'coupled_state_update_consumed': coupled_state_update_consumed,
    'precomputed_state_update_consumed': (
      precomputed_state_update_consumed
      and state_update is precomputed_state_update
    ),
  }
  if not coupled_state_update_consumed:
    return _physical_resolve_failure(
      status_type.COUPLED_STATE_UPDATE_FAILURE,
      'coupled-state update did not retain an independently audited '
      'fresh state candidate',
      response=response,
      update_result=update_result,
      **state_context,
    )
  ####
  selected_state = state_update.selected_state
  selected_state_closure = (
    None if selected_state is None else selected_state.final_closure
  )
  if not isinstance(
    selected_state_closure,
    MocReflectedDomainGlobalPhysicalClosureResult,
  ):
    return _physical_resolve_failure(
      status_type.COUPLED_STATE_UPDATE_FAILURE,
      'coupled-state update retained no exact selected physical closure for '
      'the composed geometry re-solve',
      response=response,
      update_result=update_result,
      **state_context,
    )
  ####
  base_request = (
    response.probes[0].frontier_exchange_request if response.probes else None
  )
  if base_request is None:
    return _physical_resolve_failure(
      status_type.CONTROL_COMBINATION_FAILURE,
      'response probes retained no frontier exchange request for physical replay',
      response=response,
      update_result=update_result,
      **state_context,
    )
  ####
  if any(
    probe.frontier_exchange_request is None
    or probe.frontier_exchange_request.source_frontier_step
    is not base_request.source_frontier_step
    or probe.frontier_exchange_request.target_closure
    is not base_request.target_closure
    for probe in response.probes
  ):
    return _physical_resolve_failure(
      status_type.CONTROL_COMBINATION_FAILURE,
      'response probes do not retain one exact frontier/closure lineage',
      response=response,
      update_result=update_result,
      **state_context,
    )
  ####
  try:
    # The geometry response columns were measured from the original source
    # closure.  Once the exact state consumer has selected a fresh closure,
    # rebuild the solver-owned frontier packet from that closure before
    # applying the combined geometry controls.  Reusing the old frontier here
    # would validate a state update while physically replaying geometry from a
    # stale field.
    selected_frontier = run_reflected_domain_global_mixed_regime_shock_frontier_step(
      MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementCase(
        case_id='simultaneous-physical-resolve-selected-state-frontier',
        closure=selected_state_closure,
        reference_total_temperature_K=(
          response.request.reference_total_temperature_K
          if response.request is not None
          else 1500.0
        ),
        sample_start_index=base_request.source_frontier_step.sample_start_index,
        normal_offset_m=base_request.source_frontier_step.state_equation_request.normal_offset_m,
        offset_side=base_request.source_frontier_step.state_equation_request.offset_side,
        invariant_tolerance=base_request.source_frontier_step.compatibility_request.invariant_tolerance,
        geometry_tolerance=base_request.source_frontier_step.compatibility_request.geometry_tolerance,
        component_tolerance=base_request.source_frontier_step.normal_closure_request.component_tolerance,
        target_entropy_consistency_tolerance=(
          base_request.source_frontier_step.state_equation_request.target_entropy_consistency_tolerance
        ),
      )
    )
    if not selected_frontier.locally_verified:
      raise RuntimeError(
        'selected-state frontier did not retain local physical verification'
      )
    ####
    selected_packet = build_reflected_domain_global_mixed_regime_frontier_residual_packet(
      selected_frontier
    )
    source_packet = build_reflected_domain_global_mixed_regime_frontier_residual_packet(
      base_request.source_frontier_step
    )
    if (
      selected_packet.sample_start_index != source_packet.sample_start_index
      or selected_packet.sample_count != source_packet.sample_count
    ):
      raise ValueError(
        'selected-state frontier packet changed the response-control '
        'sampling contract'
      )
    ####
    base_request = replace(
      base_request,
      source_frontier_step=selected_frontier,
      target_closure=selected_state_closure,
      # The response probe's dimensioned controls are bound to the original
      # source packet.  Rebase the request as an unbound template first; the
      # combined physical controls below will attach to the selected packet.
      dimensioned_geometry_control_displacements_m=None,
      dimensioned_attachment_tangent_displacement_m=None,
      dimensioned_geometry_control_packet_fingerprint=None,
      dimensioned_geometry_control_frame_id=None,
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return _physical_resolve_failure(
      status_type.COUPLED_STATE_UPDATE_FAILURE,
      'selected-state frontier rebuild failed closed: '
      f'{error}',
      response=response,
      update_result=update_result,
      **state_context,
    )
  ####
  try:
    resolved_continuation_scales = tuple(float(value) for value in continuation_scales)
    if not resolved_continuation_scales or any(
      not isfinite(value) or value <= 0.0 or value > 1.0
      for value in resolved_continuation_scales
    ):
      raise ValueError(
        'continuation_scales must contain finite values in (0, 1]'
      )
    ####
    if any(
      right >= left
      for left, right in zip(
        resolved_continuation_scales,
        resolved_continuation_scales[1:],
      )
    ):
      raise ValueError('continuation_scales must be strictly decreasing')
    ####
  except (TypeError, ValueError) as error:
    return _physical_resolve_failure(
      status_type.CONTROL_COMBINATION_FAILURE,
      f'physical continuation controls failed closed: {error}',
      response=response,
      update_result=update_result,
      **state_context,
    )
  ####
  try:
    (
      normal_displacements,
      tangent_displacement,
      realized_profile_gain,
      realized_pressure_fraction,
      pressure_correction_column,
    ) = _combined_dimensioned_controls(
      response,
      update_result,
      base_request,
    )
    if realized_profile_gain != state_profile_gain:
      raise ValueError(
        'state-profile proposal realization changed between state and geometry controls'
      )
    ####
    physical_request_template = replace(
      base_request,
      line_search_scales=(1.0,),
      try_opposite_direction=False,
      allow_attachment_tangent_update=(tangent_displacement is not None),
      allow_simultaneous_dimensioned_controls=(tangent_displacement is not None),
      retain_non_admitted_trial=True,
      dimensioned_geometry_control_displacements_m=normal_displacements,
      dimensioned_attachment_tangent_displacement_m=tangent_displacement,
      dimensioned_geometry_control_packet_fingerprint=selected_packet.fingerprint,
      dimensioned_geometry_control_frame_id=FRONTIER_RESIDUAL_FRAME_ID,
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return _physical_resolve_failure(
      status_type.CONTROL_COMBINATION_FAILURE,
      f'combined simultaneous physical controls failed closed: {error}',
      response=response,
      update_result=update_result,
      **state_context,
      normal_displacements=(
        () if 'normal_displacements' not in locals() else normal_displacements
      ),
      attachment_tangent_displacement=(
        None
        if 'tangent_displacement' not in locals()
        else tangent_displacement
      ),
      physical_continuation_scales=resolved_continuation_scales,
    )
  ####
  if update_result.request is None:
    return _physical_resolve_failure(
      status_type.CONTROL_COMBINATION_FAILURE,
      'simultaneous physical resolve retained no update request baseline',
      response=response,
      update_result=update_result,
      **state_context,
      normal_displacements=normal_displacements,
      attachment_tangent_displacement=tangent_displacement,
      physical_continuation_scales=resolved_continuation_scales,
    )
  ####
  baseline = update_result.request.baseline_residual_vector
  continuation_rejections: list[str] = []
  attempted_scales = 0

  def candidate_key(candidate: dict[str, Any]) -> tuple[float, ...]:
    residual = candidate['complete_vector_residual']
    residual_norm = _norm(residual) if residual else float('inf')
    return (
      0.0 if candidate['complete_vector_gate_passed'] else 1.0,
      0.0 if candidate['complete_vector_recheck_verified'] else 1.0,
      0.0 if candidate['physical_exchange'].converged else 1.0,
      0.0 if candidate['physical_exchange_audit'].converged else 1.0,
      residual_norm,
      -float(candidate['scale']),
    )
  ####

  selected_candidate: dict[str, Any] | None = None
  for continuation_scale in resolved_continuation_scales:
    attempted_scales += 1
    scaled_normal_displacements = tuple(
      continuation_scale * value for value in normal_displacements
    )
    scaled_tangent_displacement = (
      None
      if tangent_displacement is None
      else continuation_scale * tangent_displacement
    )
    scaled_pressure_fraction = (
      None
      if realized_pressure_fraction is None
      else continuation_scale * realized_pressure_fraction
    )
    pressure_correction_options = (
      None
      if pressure_correction_column is None
      or scaled_pressure_fraction is None
      else _pressure_correction_options_for_fraction(
        pressure_correction_column,
        scaled_pressure_fraction,
      )
    )
    trial_request = replace(
      physical_request_template,
      dimensioned_geometry_control_displacements_m=scaled_normal_displacements,
      dimensioned_attachment_tangent_displacement_m=scaled_tangent_displacement,
      allow_attachment_tangent_update=(
        scaled_tangent_displacement is not None
      ),
    )
    try:
      trial_exchange = (
        run_reflected_domain_global_mixed_regime_frontier_residual_exchange(
          trial_request
        )
      )
      trial_exchange_audit = (
        audit_reflected_domain_global_mixed_regime_frontier_residual_exchange(
          trial_exchange
        )
      )
    except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
      continuation_rejections.append(
        f'scale={continuation_scale:g}: physical replay raised: {error}'
      )
      continue
    ####
    independently_replayed = bool(
      response.independent_audit_verified
      and update_result.independent_audit_verified
      and trial_exchange_audit.converged
    )
    trial_feedback = None
    trial_feedback_audit = None
    trial_residual: tuple[float, ...] = ()
    trial_non_worsening = False
    trial_strict_descent = False
    trial_strict_norm_descent = False
    trial_recheck_verified = False
    trial_recheck_message = ''
    # A completed, independently audited frontier probe may retain a physical
    # trial closure even when the frontier admission gate is still open. The
    # explicit research-only path can measure its full residual vector for
    # diagnosis, while the open frontier status continues to block admission.
    if (
      independently_replayed
      and (
        trial_exchange.converged
        or (
          allow_unadmitted_research_probe
          and trial_exchange.probe_completed
        )
      )
      and trial_exchange.final_closure is not None
    ):
      try:
        (
          trial_feedback,
          trial_feedback_audit,
          trial_residual,
          trial_non_worsening,
          trial_strict_descent,
          trial_strict_norm_descent,
          trial_recheck_verified,
        ) = _run_complete_vector_recheck(
          response,
          trial_exchange.final_closure,
          baseline,
          consume_characteristic_pressure_correction=(
            None
            if pressure_correction_column is None
            else bool(scaled_pressure_fraction and scaled_pressure_fraction > 0.0)
          ),
          characteristic_pressure_correction_options=pressure_correction_options,
        )
        trial_recheck_message = (
          '; complete-vector physical recheck retained an independently '
          'audited 35-channel measurement'
        )
      except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
        trial_recheck_message = (
          '; complete-vector physical recheck remained open: '
          f'{error}'
        )
      ####
    ####
    trial_gate_passed = bool(
      trial_recheck_verified
      and trial_feedback is not None
      and trial_feedback_audit is not None
      and trial_feedback_audit.converged
      and trial_residual
      and trial_non_worsening
      and trial_strict_descent
    )
    candidate = {
      'scale': continuation_scale,
      'physical_request': trial_request,
      'physical_exchange': trial_exchange,
      'physical_exchange_audit': trial_exchange_audit,
      'independently_replayed': independently_replayed,
      'complete_vector_feedback': trial_feedback,
      'complete_vector_feedback_audit': trial_feedback_audit,
      'complete_vector_residual': trial_residual,
      'complete_vector_componentwise_non_worsening': trial_non_worsening,
      'complete_vector_strict_component_descent': trial_strict_descent,
      'complete_vector_strict_norm_descent': trial_strict_norm_descent,
      'complete_vector_recheck_verified': trial_recheck_verified,
      'complete_vector_gate_passed': trial_gate_passed,
      'complete_vector_recheck_message': trial_recheck_message,
      'normal_displacements': scaled_normal_displacements,
      'tangent_displacement': scaled_tangent_displacement,
      'characteristic_pressure_correction_fraction': (
        scaled_pressure_fraction
      ),
    }
    if (
      selected_candidate is None
      or candidate_key(candidate) < candidate_key(selected_candidate)
    ):
      selected_candidate = candidate
    ####
    if trial_gate_passed:
      break
    ####
    if trial_residual:
      worsening = _componentwise_worsening_indices(baseline, trial_residual)
      residual_channels = (
        SIMULTANEOUS_PHYSICAL_RESIDUAL_CHANNELS
        if physical_requested
        else SIMULTANEOUS_RESIDUAL_CHANNELS
      )
      worsening_names = tuple(
        residual_channels[index] for index in worsening
      )
      detail = (
        'worsening_channels=' + ','.join(worsening_names)
        if worsening_names
        else 'no-strict-complete-vector-descent'
      )
    else:
      detail = 'complete-vector-recheck-unavailable'
    ####
    continuation_rejections.append(
      f'scale={continuation_scale:g}: {detail}'
    )
  ####
  if selected_candidate is None:
    return MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult(
      status=status_type.PHYSICAL_RESOLVE_FAILURE,
      response=response,
      update_result=update_result,
      source_state=source_state,
      coupled_state_update=state_update,
      physical_request=physical_request_template,
      normal_displacements_m=normal_displacements,
      attachment_tangent_displacement_m=tangent_displacement,
      state_profile_direction_gain=state_profile_gain,
      state_profile_direction_sign=state_profile_direction_sign,
      physical_continuation_scales=resolved_continuation_scales,
      physical_continuation_trial_count=attempted_scales,
      physical_continuation_rejections=tuple(continuation_rejections),
      physical_centerline_boundary_equation_requested=physical_requested,
      coupled_state_update_consumed=coupled_state_update_consumed,
      precomputed_state_update_consumed=precomputed_state_update_consumed,
      message=(
        'bounded simultaneous physical continuation produced no replayable '
        'frontier trial'
      ),
    )
  ####
  selected = selected_candidate
  physical_request = selected['physical_request']
  physical_exchange = selected['physical_exchange']
  physical_exchange_audit = selected['physical_exchange_audit']
  independently_replayed = selected['independently_replayed']
  complete_vector_feedback = selected['complete_vector_feedback']
  complete_vector_feedback_audit = selected['complete_vector_feedback_audit']
  complete_vector_residual = selected['complete_vector_residual']
  complete_vector_componentwise_non_worsening = (
    selected['complete_vector_componentwise_non_worsening']
  )
  complete_vector_strict_component_descent = (
    selected['complete_vector_strict_component_descent']
  )
  complete_vector_strict_norm_descent = selected['complete_vector_strict_norm_descent']
  complete_vector_recheck_verified = selected['complete_vector_recheck_verified']
  complete_vector_gate_passed = selected['complete_vector_gate_passed']
  complete_vector_recheck_message = selected['complete_vector_recheck_message']
  normal_displacements = selected['normal_displacements']
  tangent_displacement = selected['tangent_displacement']
  if physical_exchange.converged and independently_replayed:
    if complete_vector_gate_passed and state_update.converged:
      status = status_type.CONVERGED_RESEARCH_SIMULTANEOUS_PHYSICAL_RESOLVE
      message = (
        'bounded simultaneous continuation consumed combined normal and '
        'attachment-tangent controls through an exact-Euler/global/frontier '
        f'physical re-solve at scale {selected["scale"]:g}; the fresh '
        'complete residual recheck passed component-wise non-worsening with '
        'strict descent, and the exact coupled-state update was independently '
        'replayed; canonical promotion remains open'
      )
    else:
      status = status_type.COMPLETE_VECTOR_RECHECK_FAILURE
      message = (
        'bounded simultaneous continuation exhausted or selected an open '
        'physical trial, but the fresh complete-vector recheck was missing, '
        'failed replay, worsened at least one required channel, or the '
        'coupled-state update remained open; the physical trial is retained '
        'as non-admitted research evidence'
      )
    ####
  elif physical_exchange.probe_completed and independently_replayed:
    status = (
      status_type.COMPLETED_RESEARCH_SIMULTANEOUS_PHYSICAL_RESOLVE_WITH_OPEN_RESIDUAL
    )
    message = (
      'bounded simultaneous continuation retained an independently replayed '
      'non-admitted physical probe with an open frontier residual'
    )
  else:
    status = status_type.PHYSICAL_RESOLVE_FAILURE
    message = (
      'bounded simultaneous continuation did not pass the exact frontier '
      'admission or replay gate'
    )
  ####
  message += (
    f'; continuation attempted {attempted_scales} scale(s), '
    f'selected {selected["scale"]:g}'
  )
  message += complete_vector_recheck_message
  return MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult(
    status=status,
    response=response,
    update_result=update_result,
    source_state=source_state,
    coupled_state_update=state_update,
    physical_request=physical_request,
    physical_exchange=physical_exchange,
    physical_exchange_audit=physical_exchange_audit,
    normal_displacements_m=normal_displacements,
    attachment_tangent_displacement_m=tangent_displacement,
    complete_vector_feedback=complete_vector_feedback,
    complete_vector_feedback_audit=complete_vector_feedback_audit,
    complete_vector_residual=complete_vector_residual,
    complete_vector_componentwise_non_worsening=(
      complete_vector_componentwise_non_worsening
    ),
    complete_vector_strict_component_descent=(
      complete_vector_strict_component_descent
    ),
    complete_vector_strict_norm_descent=complete_vector_strict_norm_descent,
    complete_vector_recheck_verified=complete_vector_recheck_verified,
    physical_continuation_scales=resolved_continuation_scales,
    selected_physical_continuation_scale=selected['scale'],
    physical_continuation_trial_count=attempted_scales,
    physical_continuation_rejections=tuple(continuation_rejections),
    independent_audit_verified=bool(
      independently_replayed and state_update.independent_replays_verified
    ),
    physical_centerline_boundary_equation_requested=physical_requested,
    physical_update_consumed=bool(physical_exchange.converged),
    coupled_state_update_consumed=coupled_state_update_consumed,
    precomputed_state_update_consumed=precomputed_state_update_consumed,
    state_profile_direction_gain=state_profile_gain,
    state_profile_direction_sign=state_profile_direction_sign,
    characteristic_pressure_correction_fraction=selected[
      'characteristic_pressure_correction_fraction'
    ],
    message=message,
  )
####
