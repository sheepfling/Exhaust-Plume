"""Solver-owned coupled-state handoff for the mixed-regime research lane.

The moving upstream corrector already produces the pieces needed by a future
simultaneous global solve: a fresh moving-frame response, a downstream
conservative/free-boundary trace, an entropy-closed target state, and the
incoming characteristic handoff retained by the physical closure.  They must
not be reconstructed independently by a caller or silently represented by a
geometry-only overlay.

This module binds those exact objects into one immutable, independently
auditable research state.  It is deliberately a handoff contract rather than
the canonical solver: the global-coupling, canonical free-boundary, physical
shock-cell, and production flags remain closed until a true simultaneous
residual operator consumes this state and re-solves the field.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Any

from exhaust_plume.models.moc.chain import MocChainBoundarySample
from exhaust_plume.models.moc.euler_two_sided_moving_interface import (
  MocEulerTwoSidedInterfaceResponse,
)
from exhaust_plume.models.moc.global_coupled_downstream import (
  MocReflectedDomainGlobalCoupledDownstreamResult,
)
from exhaust_plume.models.moc.global_mixed_regime_state_consumer import (
  MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_state_equation import (
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
  audit_reflected_domain_global_mixed_regime_upstream_state_equation,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.models.moc.global_two_sided_moving_interface import (
  MocReflectedDomainGlobalTwoSidedMovingInterfaceResult,
)
from exhaust_plume.validation.moc_global_mixed_regime_moving_upstream_state_equation_corrector import (
  MocReflectedDomainGlobalMixedRegimeMovingUpstreamStateEquationCorrectorResult,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_OPERATOR_ID',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_CHANNELS',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_PHYSICAL_CHANNELS',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateStatus',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState',
  'MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit',
  'build_reflected_domain_global_mixed_regime_solver_owned_coupled_state',
  'audit_reflected_domain_global_mixed_regime_solver_owned_coupled_state',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-solver-owned-coupled-state-v1'
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_CHANNELS = (
  'upstream_mass',
  'upstream_streamwise_momentum',
  'upstream_transverse_momentum',
  'upstream_energy',
  'upstream_euler',
  'upstream_target_entropy',
  'upstream_entropy_flux',
  'downstream_density',
  'downstream_streamwise_momentum',
  'downstream_transverse_momentum',
  'downstream_energy',
  'downstream_euler',
  'downstream_pressure',
  'downstream_normal_velocity',
  'downstream_centerline_normal_velocity',
  'downstream_shape',
  'downstream_entropy',
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_PHYSICAL_CHANNELS = (
  'upstream_mass',
  'upstream_streamwise_momentum',
  'upstream_transverse_momentum',
  'upstream_energy',
  'upstream_euler',
  'upstream_target_entropy',
  'upstream_entropy_flux',
  'downstream_density',
  'downstream_streamwise_momentum',
  'downstream_transverse_momentum',
  'downstream_energy',
  'downstream_euler',
  'downstream_pressure',
  'downstream_normal_velocity',
  'downstream_centerline_boundary_equation',
  'downstream_shape',
  'downstream_entropy',
)


class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateStatus(
  str,
  Enum,
):
  """Typed outcomes of exact coupled-state assembly."""

  CONVERGED_RESEARCH_COUPLED_STATE = (
    'converged-research-solver-owned-coupled-state'
  )
  COMPLETED_RESEARCH_COUPLED_STATE_WITH_OPEN_RESIDUAL = (
    'completed-research-solver-owned-coupled-state-with-open-residual'
  )
  INVALID_INPUT = 'invalid_input'
  LINEAGE_FAILURE = 'solver-owned-coupled-state-lineage-failure'
  MOVING_FRAME_FAILURE = 'solver-owned-coupled-state-moving-frame-failure'
  FREE_BOUNDARY_FAILURE = 'solver-owned-coupled-state-free-boundary-failure'
  TARGET_ENTROPY_FAILURE = 'solver-owned-coupled-state-target-entropy-failure'
  INCOMING_CHARACTERISTIC_FAILURE = (
    'solver-owned-coupled-state-incoming-characteristic-failure'
  )
  AUDIT_REQUIRED = 'solver-owned-coupled-state-audit-required'
####


class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of the independent coupled-state audit."""

  VERIFIED_RESEARCH_COUPLED_STATE = (
    'verified-research-solver-owned-coupled-state'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'solver-owned-coupled-state-audit-replay-failure'
  LINEAGE_FAILURE = 'solver-owned-coupled-state-audit-lineage-failure'
####


def _points(value: Any, name: str) -> tuple[tuple[float, float], ...]:
  try:
    points = tuple((float(point[0]), float(point[1])) for point in value)
  except (IndexError, TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain two-coordinate points') from error
  ####
  if any(not isfinite(coordinate) for point in points for coordinate in point):
    raise ValueError(f'{name} must contain finite coordinates')
  ####
  return points
####


def _states(
  value: Any,
  name: str,
) -> tuple[tuple[float, float, float, float], ...]:
  try:
    states = tuple(
      tuple(float(component) for component in state)
      for state in value
    )
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain four-component states') from error
  ####
  if any(
    len(state) != 4
    or any(not isfinite(component) for component in state)
    for state in states
  ):
    raise ValueError(f'{name} must contain finite four-component states')
  ####
  return states
####


def _finite_vector(value: Any, name: str) -> tuple[float, ...]:
  try:
    vector = tuple(float(item) for item in value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric values') from error
  ####
  if any(not isfinite(item) or item < 0.0 for item in vector):
    raise ValueError(f'{name} must contain finite nonnegative values')
  ####
  return vector
####


def _signed_vector(value: Any, name: str) -> tuple[float, ...]:
  try:
    vector = tuple(float(item) for item in value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric values') from error
  ####
  if any(not isfinite(item) for item in vector):
    raise ValueError(f'{name} must contain finite values')
  ####
  return vector
####


def _signed_cell_residual_map(
  value: Any,
  name: str,
) -> tuple[tuple[float, float, float, float, float], ...]:
  try:
    rows = tuple(
      tuple(float(component) for component in row)
      for row in value
    )
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric five-channel rows') from error
  ####
  if any(
    len(row) != 5
    or any(not isfinite(component) for component in row)
    for row in rows
  ):
    raise ValueError(f'{name} must contain finite five-channel rows')
  ####
  return rows
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest:
  """Inputs for one exact solver-owned state assembly.

  The moving corrector is the only input.  Callers cannot replace a geometry,
  pressure, entropy, or incoming-characteristic profile with an overlay.
  """

  corrector: (
    MocReflectedDomainGlobalMixedRegimeMovingUpstreamStateEquationCorrectorResult
  )
  require_incoming_characteristic_data: bool = True
  require_signed_moving_channels: bool = True
  source: str = (
    'research-global-mixed-regime-solver-owned-coupled-state-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.corrector,
      MocReflectedDomainGlobalMixedRegimeMovingUpstreamStateEquationCorrectorResult,
    ):
      raise TypeError('corrector must be a typed moving upstream corrector')
    ####
    for name in (
      'require_incoming_characteristic_data',
      'require_signed_moving_channels',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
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
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_OPERATOR_ID
      ),
      'source': self.source,
      'require_incoming_characteristic_data': (
        self.require_incoming_characteristic_data
      ),
      'require_signed_moving_channels': self.require_signed_moving_channels,
      'corrector': self.corrector.as_report(),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState:
  """One exact moving/free-boundary/entropy/characteristic state packet."""

  status: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateStatus
  request: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest | None
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  final_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  final_downstream: MocReflectedDomainGlobalCoupledDownstreamResult | None = None
  final_state_consumer: (
    MocReflectedDomainGlobalMixedRegimeStateConsumerResult | None
  ) = None
  final_equation: (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult | None
  ) = None
  moving_global_step: Any | None = None
  moving_interface: MocReflectedDomainGlobalTwoSidedMovingInterfaceResult | None = None
  moving_response: MocEulerTwoSidedInterfaceResponse | None = None
  moving_normal_displacements_m: tuple[float, ...] = ()
  free_boundary_points_m: tuple[tuple[float, float], ...] = ()
  free_boundary_conservative_state_profile: tuple[
    tuple[float, float, float, float], ...
  ] = ()
  free_boundary_entropy_proxy_profile: tuple[float, ...] = ()
  upstream_target_points_m: tuple[tuple[float, float], ...] = ()
  upstream_entropy_closed_target_profile: tuple[
    tuple[float, float, float, float], ...
  ] = ()
  incoming_handoff: tuple[MocChainBoundarySample, ...] = ()
  final_residual_vector: tuple[float, ...] = ()
  final_signed_residual_channels_by_cell: tuple[
    tuple[float, float, float, float, float], ...
  ] = ()
  moving_signed_mass_flux_residuals_kg_m2_s: tuple[float, ...] = ()
  moving_signed_normal_momentum_residuals_Pa: tuple[float, ...] = ()
  moving_signed_tangential_momentum_residuals_Pa: tuple[float, ...] = ()
  moving_signed_energy_flux_residuals_W_m2: tuple[float, ...] = ()
  moving_entropy_transition_log_ratios: tuple[float, ...] = ()
  source_closure_fingerprint: str | None = None
  final_closure_fingerprint: str | None = None
  source_lineage_verified: bool = False
  moving_frame_verified: bool = False
  free_boundary_state_verified: bool = False
  target_entropy_verified: bool = False
  signed_downstream_residuals_verified: bool = False
  incoming_characteristic_data_verified: bool = False
  independent_replays_verified: bool = False
  state_update_admission_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateStatus,
    ):
      raise TypeError('status must be a typed coupled-state status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest,
    ):
      raise TypeError('request must be a typed coupled-state request or None')
    ####
    for name, expected in (
      ('source_closure', MocReflectedDomainGlobalPhysicalClosureResult),
      ('final_closure', MocReflectedDomainGlobalPhysicalClosureResult),
      ('final_downstream', MocReflectedDomainGlobalCoupledDownstreamResult),
      (
        'final_state_consumer',
        MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
      ),
      (
        'final_equation',
        MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
      ),
      ('moving_interface', MocReflectedDomainGlobalTwoSidedMovingInterfaceResult),
      ('moving_response', MocEulerTwoSidedInterfaceResponse),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed result or None')
      ####
    ####
    points = _points(self.free_boundary_points_m, 'free_boundary_points_m')
    target_points = _points(
      self.upstream_target_points_m,
      'upstream_target_points_m',
    )
    states = _states(
      self.free_boundary_conservative_state_profile,
      'free_boundary_conservative_state_profile',
    )
    target_states = _states(
      self.upstream_entropy_closed_target_profile,
      'upstream_entropy_closed_target_profile',
    )
    entropy = _finite_vector(
      self.free_boundary_entropy_proxy_profile,
      'free_boundary_entropy_proxy_profile',
    )
    if len(points) != len(states) or len(points) != len(entropy):
      raise ValueError(
        'free-boundary points, conservative states, and entropy profile must align'
      )
    ####
    if target_points and target_states and len(target_points) != len(target_states) + 1:
      raise ValueError(
        'upstream target points must contain one more node than target states'
      )
    ####
    incoming = tuple(self.incoming_handoff)
    if any(not isinstance(sample, MocChainBoundarySample) for sample in incoming):
      raise TypeError('incoming_handoff must contain typed boundary samples')
    ####
    displacements = _signed_vector(
      self.moving_normal_displacements_m,
      'moving_normal_displacements_m',
    )
    final_residual = _finite_vector(
      self.final_residual_vector,
      'final_residual_vector',
    )
    if final_residual and len(final_residual) != len(
      MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_CHANNELS
    ):
      raise ValueError(
        'final_residual_vector must align with the declared coupled-state channels'
      )
    ####
    signed_residual_map = _signed_cell_residual_map(
      self.final_signed_residual_channels_by_cell,
      'final_signed_residual_channels_by_cell',
    )
    for name in (
      'moving_signed_mass_flux_residuals_kg_m2_s',
      'moving_signed_normal_momentum_residuals_Pa',
      'moving_signed_tangential_momentum_residuals_Pa',
      'moving_signed_energy_flux_residuals_W_m2',
      'moving_entropy_transition_log_ratios',
    ):
      _signed_vector(getattr(self, name), name)
    ####
    if self.moving_response is not None:
      sample_count = self.moving_response.sample_count
      if any(
        len(getattr(self, name)) not in (0, sample_count)
        for name in (
          'moving_signed_mass_flux_residuals_kg_m2_s',
          'moving_signed_normal_momentum_residuals_Pa',
          'moving_signed_tangential_momentum_residuals_Pa',
          'moving_signed_energy_flux_residuals_W_m2',
          'moving_entropy_transition_log_ratios',
        )
      ):
        raise ValueError('moving response channels must align with its samples')
      ####
    ####
    for name in (
      'source_lineage_verified',
      'moving_frame_verified',
      'free_boundary_state_verified',
      'target_entropy_verified',
      'signed_downstream_residuals_verified',
      'incoming_characteristic_data_verified',
      'independent_replays_verified',
      'state_update_admission_verified',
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
      raise ValueError('coupled-state handoff cannot claim canonical closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('coupled-state handoff must remain promotion-blocked')
    ####
    for name, value in (
      ('source_closure_fingerprint', self.source_closure_fingerprint),
      ('final_closure_fingerprint', self.final_closure_fingerprint),
    ):
      if value is not None:
        if not isinstance(value, str) or len(value) != 64 or any(
          character not in '0123456789abcdef' for character in value
        ):
          raise ValueError(f'{name} must be a lowercase SHA-256 digest')
        ####
      ####
    ####
    object.__setattr__(self, 'free_boundary_points_m', points)
    object.__setattr__(self, 'upstream_target_points_m', target_points)
    object.__setattr__(self, 'free_boundary_conservative_state_profile', states)
    object.__setattr__(self, 'upstream_entropy_closed_target_profile', target_states)
    object.__setattr__(self, 'free_boundary_entropy_proxy_profile', entropy)
    object.__setattr__(self, 'incoming_handoff', incoming)
    object.__setattr__(self, 'moving_normal_displacements_m', displacements)
    object.__setattr__(self, 'final_residual_vector', final_residual)
    object.__setattr__(
      self,
      'final_signed_residual_channels_by_cell',
      signed_residual_map,
    )
    for name in (
      'moving_signed_mass_flux_residuals_kg_m2_s',
      'moving_signed_normal_momentum_residuals_Pa',
      'moving_signed_tangential_momentum_residuals_Pa',
      'moving_signed_energy_flux_residuals_W_m2',
      'moving_entropy_transition_log_ratios',
    ):
      object.__setattr__(self, name, _signed_vector(getattr(self, name), name))
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def state_available(self) -> bool:
    """Whether every required physical component is present and lineaged."""

    request = self.request
    require_incoming = True if request is None else request.require_incoming_characteristic_data
    require_signed = True if request is None else request.require_signed_moving_channels
    moving_channels = bool(
      self.moving_signed_mass_flux_residuals_kg_m2_s
      and self.moving_signed_normal_momentum_residuals_Pa
      and self.moving_signed_tangential_momentum_residuals_Pa
      and self.moving_signed_energy_flux_residuals_W_m2
      and self.moving_entropy_transition_log_ratios
    )
    return bool(
      self.source_lineage_verified
      and self.moving_frame_verified
      and (moving_channels or not require_signed)
      and self.free_boundary_state_verified
      and self.target_entropy_verified
      and self.signed_downstream_residuals_verified
      and (self.incoming_characteristic_data_verified or not require_incoming)
      and self.independent_replays_verified
      and self.final_residual_vector
    )
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateStatus
      .CONVERGED_RESEARCH_COUPLED_STATE
      and self.state_available
      and self.state_update_admission_verified
    )
  ####

  @property
  def residual_channel_names(self) -> tuple[str, ...]:
    """Return the exact channel names selected by the source corrector."""

    request = self.request
    physical = bool(
      request is not None
      and request.corrector.physical_centerline_boundary_equation_requested
    )
    return (
      MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_PHYSICAL_CHANNELS
      if physical
      else MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_CHANNELS
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'state_available': self.state_available,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'final_closure_fingerprint': self.final_closure_fingerprint,
      'channel_names': self.residual_channel_names,
      'final_residual_vector': self.final_residual_vector,
      'final_signed_residual_channels_by_cell': (
        self.final_signed_residual_channels_by_cell
      ),
      'moving_frame_verified': self.moving_frame_verified,
      'moving_normal_displacements_m': self.moving_normal_displacements_m,
      'moving_signed_mass_flux_residuals_kg_m2_s': (
        self.moving_signed_mass_flux_residuals_kg_m2_s
      ),
      'moving_signed_normal_momentum_residuals_Pa': (
        self.moving_signed_normal_momentum_residuals_Pa
      ),
      'moving_signed_tangential_momentum_residuals_Pa': (
        self.moving_signed_tangential_momentum_residuals_Pa
      ),
      'moving_signed_energy_flux_residuals_W_m2': (
        self.moving_signed_energy_flux_residuals_W_m2
      ),
      'moving_entropy_transition_log_ratios': (
        self.moving_entropy_transition_log_ratios
      ),
      'free_boundary_points_m': self.free_boundary_points_m,
      'free_boundary_conservative_state_profile': (
        self.free_boundary_conservative_state_profile
      ),
      'free_boundary_entropy_proxy_profile': self.free_boundary_entropy_proxy_profile,
      'upstream_target_points_m': self.upstream_target_points_m,
      'upstream_entropy_closed_target_profile': (
        self.upstream_entropy_closed_target_profile
      ),
      'incoming_characteristic_sample_count': len(self.incoming_handoff),
      'source_lineage_verified': self.source_lineage_verified,
      'free_boundary_state_verified': self.free_boundary_state_verified,
      'target_entropy_verified': self.target_entropy_verified,
      'signed_downstream_residuals_verified': (
        self.signed_downstream_residuals_verified
      ),
      'incoming_characteristic_data_verified': (
        self.incoming_characteristic_data_verified
      ),
      'independent_replays_verified': self.independent_replays_verified,
      'state_update_admission_verified': self.state_update_admission_verified,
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
class MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit:
  """Independent measurement of the retained state handoff."""

  status: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None
  equation_replay_verified: bool = False
  downstream_lineage_replayed: bool = False
  signed_downstream_residuals_replayed: bool = False
  moving_lineage_replayed: bool = False
  independent_replay_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAuditStatus,
    ):
      raise TypeError('status must be a typed coupled-state audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ):
      raise TypeError('candidate must be a typed coupled-state result or None')
    ####
    for name in (
      'equation_replay_verified',
      'downstream_lineage_replayed',
      'signed_downstream_residuals_replayed',
      'moving_lineage_replayed',
      'independent_replay_verified',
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
      raise ValueError('coupled-state audit cannot claim canonical closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('coupled-state audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAuditStatus
      .VERIFIED_RESEARCH_COUPLED_STATE
      and self.independent_replay_verified
      and self.candidate is not None
      and self.candidate.state_available
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SOLVER_OWNED_COUPLED_STATE_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'equation_replay_verified': self.equation_replay_verified,
      'downstream_lineage_replayed': self.downstream_lineage_replayed,
      'signed_downstream_residuals_replayed': (
        self.signed_downstream_residuals_replayed
      ),
      'moving_lineage_replayed': self.moving_lineage_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest | None = None,
  **values: Any,
) -> MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState:
  return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState(
    status=status,
    request=request,
    message=message,
    **values,
  )
####


def build_reflected_domain_global_mixed_regime_solver_owned_coupled_state(
  request: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest,
) -> MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState:
  """Assemble one exact state packet from the final moving-corrector objects."""

  status_type = MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed coupled-state request')
  ####
  corrector = request.corrector
  source_closure = corrector.source_closure
  final_closure = corrector.final_closure
  final_downstream = corrector.final_downstream
  final_consumer = corrector.final_state_consumer
  final_equation = corrector.final_equation
  moving_step = corrector.moving_global_step
  source_fingerprint = (
    None
    if source_closure is None
    else moc_reflected_domain_global_physical_closure_fingerprint(source_closure)
  )
  final_fingerprint = (
    None
    if final_closure is None
    else moc_reflected_domain_global_physical_closure_fingerprint(final_closure)
  )
  common = dict(
    request=request,
    source_closure=source_closure,
    final_closure=final_closure,
    final_downstream=final_downstream,
    final_state_consumer=final_consumer,
    final_equation=final_equation,
    moving_global_step=moving_step,
    source_closure_fingerprint=source_fingerprint,
    final_closure_fingerprint=final_fingerprint,
  )
  if not all(
    value is not None
    for value in (
      source_closure,
      final_closure,
      final_downstream,
      final_consumer,
      final_equation,
      moving_step,
    )
  ):
    return _failure(
      status_type.LINEAGE_FAILURE,
      'moving corrector did not retain every final solver-owned component',
      **common,
    )
  ####
  assert source_closure is not None
  assert final_closure is not None
  assert final_downstream is not None
  assert final_consumer is not None
  assert final_equation is not None
  assert moving_step is not None
  source_lineage_verified = bool(
    corrector.source_lineage_verified
    and corrector.final_lineage_verified
    and source_closure.converged
    and source_closure.physical_closure_verified
    and final_closure.converged
    and final_closure.physical_closure_verified
    and final_downstream.closure is final_closure
    and final_downstream.closure_lineage_verified
    and final_consumer.closure is final_closure
    and final_consumer.downstream is final_downstream
    and final_equation.source_closure is final_closure
    and final_equation.request is not None
    and final_equation.request.closure is final_closure
    and moving_step.geometry_closure is final_closure
    and moving_step.final_downstream is final_downstream
    and moving_step.final_state_consumer is final_consumer
  )
  if not source_lineage_verified:
    return _failure(
      status_type.LINEAGE_FAILURE,
      'final state components do not retain one exact moving/global closure '
      'and downstream identity',
      **common,
    )
  ####
  moving_interface = moving_step.moving_interface
  moving_response = moving_step.moving_response
  moving_frame_verified = bool(
    moving_step.moving_lineage_verified
    and moving_step.moving_geometry_reconciliation_verified
    and moving_interface is not None
    and moving_interface.converged
    and moving_response is not None
    and moving_response.next_shock_boundary.converged
    and moving_response.next_shock_boundary.local_euler_verified
    and moving_response.signed_residuals_available
    and moving_response.entropy_transition_verified
  )
  if request.require_signed_moving_channels and not moving_frame_verified:
    return _failure(
      status_type.MOVING_FRAME_FAILURE,
      'moving/global step did not retain a signed four-channel conservative '
      'and entropy response with exact geometry reconciliation',
      moving_interface=moving_interface,
      moving_response=moving_response,
      **common,
    )
  ####
  if moving_interface is None or moving_response is None:
    return _failure(
      status_type.MOVING_FRAME_FAILURE,
      'moving/global step retained no moving interface response',
      **common,
    )
  ####
  trace = final_consumer.trace
  equation_request = final_equation.request
  free_boundary_points = () if trace is None else tuple(
    sample.point_m for sample in trace.samples
  )
  free_boundary_states = () if trace is None else tuple(
    sample.conservative_state for sample in trace.samples
  )
  free_boundary_entropy = () if trace is None else tuple(
    sample.entropy_proxy for sample in trace.samples
  )
  free_boundary_state_verified = bool(
    final_downstream.local_coupled_field_verified
    and final_consumer.consumed_local_research_state
    and trace is not None
    and trace.local_trace_verified
    and len(free_boundary_points) >= 2
    and len(free_boundary_points) == len(free_boundary_states)
    and len(free_boundary_points) == len(free_boundary_entropy)
    and final_consumer.full_state_trace_consumed
  )
  if not free_boundary_state_verified:
    return _failure(
      status_type.FREE_BOUNDARY_FAILURE,
      'final downstream result did not retain an audited full-state '
      'free-boundary trace',
      moving_interface=moving_interface,
      moving_response=moving_response,
      free_boundary_points_m=free_boundary_points,
      free_boundary_conservative_state_profile=free_boundary_states,
      free_boundary_entropy_proxy_profile=free_boundary_entropy,
      **common,
    )
  ####
  assert equation_request is not None
  target_points = tuple(equation_request.target_points_m)
  target_states = tuple(final_equation.entropy_closed_target_profile)
  target_entropy_verified = bool(
    final_equation.target_frame_verified
    and final_equation.entropy_target_consumed
    and final_equation.upstream_state_equation_consumed
    and final_equation.conservative_residuals_verified
    and final_equation.entropy_flux_verified
    and len(target_points) == len(target_states) + 1
    and target_points == tuple(
      sample.point_m for sample in final_consumer.trace.samples
    )
  )
  if not target_entropy_verified:
    return _failure(
      status_type.TARGET_ENTROPY_FAILURE,
      'final upstream equation did not retain an entropy-closed target on '
      'the exact downstream trace frame',
      moving_interface=moving_interface,
      moving_response=moving_response,
      free_boundary_points_m=free_boundary_points,
      free_boundary_conservative_state_profile=free_boundary_states,
      free_boundary_entropy_proxy_profile=free_boundary_entropy,
      upstream_target_points_m=target_points,
      upstream_entropy_closed_target_profile=target_states,
      **common,
    )
  ####
  incoming_handoff = tuple(final_closure.incoming_handoff)
  incoming_verified = bool(
    final_closure.incoming_handoff_verified
    and len(incoming_handoff) >= 2
    and all(isinstance(sample, MocChainBoundarySample) for sample in incoming_handoff)
  )
  if request.require_incoming_characteristic_data and not incoming_verified:
    return _failure(
      status_type.INCOMING_CHARACTERISTIC_FAILURE,
      'final physical closure did not retain a verified incoming '
      'characteristic handoff',
      moving_interface=moving_interface,
      moving_response=moving_response,
      free_boundary_points_m=free_boundary_points,
      free_boundary_conservative_state_profile=free_boundary_states,
      free_boundary_entropy_proxy_profile=free_boundary_entropy,
      upstream_target_points_m=target_points,
      upstream_entropy_closed_target_profile=target_states,
      incoming_handoff=incoming_handoff,
      **common,
    )
  ####
  final_residual = tuple(corrector.final_combined_residual_vector)
  final_signed_residual_map = (
    final_downstream.signed_coupled_state_residual_channels_by_cell
  )
  signed_downstream_residuals_verified = bool(
    final_signed_residual_map is not None
    and final_downstream.coupled_field_audit is not None
    and getattr(
      final_downstream.coupled_field_audit,
      'signed_residual_report_verified',
      False,
    )
  )
  independent_replays_verified = bool(
    corrector.initial_equation_replay_verified
    and corrector.final_equation_replay_verified
    and moving_step.final_trace_audit_verified
    and final_downstream.coupled_field_audit is not None
    and getattr(final_downstream.coupled_field_audit, 'converged', False)
    and getattr(final_downstream.coupled_field_audit, 'local_consistency_verified', False)
    and signed_downstream_residuals_verified
  )
  common.update(
    moving_interface=moving_interface,
    moving_response=moving_response,
    moving_normal_displacements_m=tuple(moving_response.normal_displacements_m),
    free_boundary_points_m=free_boundary_points,
    free_boundary_conservative_state_profile=free_boundary_states,
    free_boundary_entropy_proxy_profile=free_boundary_entropy,
    upstream_target_points_m=target_points,
    upstream_entropy_closed_target_profile=target_states,
    incoming_handoff=incoming_handoff,
    final_residual_vector=final_residual,
    final_signed_residual_channels_by_cell=(
      () if final_signed_residual_map is None else final_signed_residual_map
    ),
    moving_signed_mass_flux_residuals_kg_m2_s=tuple(
      moving_response.signed_mass_flux_residuals_kg_m2_s or ()
    ),
    moving_signed_normal_momentum_residuals_Pa=tuple(
      moving_response.signed_normal_momentum_residuals_Pa or ()
    ),
    moving_signed_tangential_momentum_residuals_Pa=tuple(
      moving_response.signed_tangential_momentum_residuals_Pa or ()
    ),
    moving_signed_energy_flux_residuals_W_m2=tuple(
      moving_response.signed_energy_flux_residuals_W_m2 or ()
    ),
    moving_entropy_transition_log_ratios=tuple(
      moving_response.entropy_transition_log_ratios or ()
    ),
    source_lineage_verified=source_lineage_verified,
    moving_frame_verified=moving_frame_verified,
    free_boundary_state_verified=free_boundary_state_verified,
    target_entropy_verified=target_entropy_verified,
    signed_downstream_residuals_verified=signed_downstream_residuals_verified,
    incoming_characteristic_data_verified=incoming_verified,
    independent_replays_verified=independent_replays_verified,
    state_update_admission_verified=corrector.research_corrector_verified,
  )
  if not independent_replays_verified:
    return _failure(
      status_type.AUDIT_REQUIRED,
      'coupled-state components were retained, but an independent equation, '
      'downstream-field, or final-trace replay is open',
      **common,
    )
  ####
  status = (
    status_type.CONVERGED_RESEARCH_COUPLED_STATE
    if corrector.research_corrector_verified
    else status_type.COMPLETED_RESEARCH_COUPLED_STATE_WITH_OPEN_RESIDUAL
  )
  return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState(
    status=status,
    message=(
      'exact moving-frame, free-boundary, entropy-target, and incoming '
      'characteristic data were assembled as one solver-owned research state; '
      'canonical/global promotion remains closed'
      if corrector.research_corrector_verified
      else 'exact coupled state was assembled, but the corrector residual '
      'admission remains open; no canonical/global claim is made'
    ),
    **common,
  )
####


def audit_reflected_domain_global_mixed_regime_solver_owned_coupled_state(
  candidate: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
) -> MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit:
  """Replay retained equation and field gates without rebuilding caller data."""

  audit_type = MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAuditStatus
  if not isinstance(
    candidate,
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
  ):
    return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit(
      status=audit_type.INVALID_INPUT,
      candidate=None,
      message='candidate must be a typed coupled-state result',
    )
  ####
  equation = candidate.final_equation
  equation_replay_verified = False
  if equation is not None:
    try:
      equation_replay_verified = bool(
        audit_reflected_domain_global_mixed_regime_upstream_state_equation(
          equation
        ).converged
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError):
      equation_replay_verified = False
    ####
  ####
  downstream = candidate.final_downstream
  downstream_lineage_replayed = bool(
    downstream is not None
    and downstream.closure is candidate.final_closure
    and downstream.closure_lineage_verified
    and downstream.local_coupled_field_verified
    and downstream.coupled_field_audit is not None
    and getattr(downstream.coupled_field_audit, 'candidate', None)
    is downstream.coupled_field
    and getattr(downstream.coupled_field_audit, 'converged', False)
  )
  signed_downstream_residuals_replayed = bool(
    downstream_lineage_replayed
    and candidate.signed_downstream_residuals_verified
    and candidate.final_signed_residual_channels_by_cell
    == downstream.signed_coupled_state_residual_channels_by_cell
  )
  moving_lineage_replayed = bool(
    candidate.moving_global_step is not None
    and candidate.moving_interface is not None
    and candidate.moving_response is not None
    and candidate.moving_global_step.moving_interface is candidate.moving_interface
    and candidate.moving_global_step.moving_response is candidate.moving_response
    and candidate.moving_global_step.moving_lineage_verified
    and candidate.moving_global_step.moving_geometry_reconciliation_verified
  )
  independent = bool(
    candidate.state_available
    and equation_replay_verified
    and downstream_lineage_replayed
    and signed_downstream_residuals_replayed
    and moving_lineage_replayed
  )
  return MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit(
    status=(
      audit_type.VERIFIED_RESEARCH_COUPLED_STATE
      if independent
      else audit_type.REPLAY_FAILURE
    ),
    candidate=candidate,
    equation_replay_verified=equation_replay_verified,
    downstream_lineage_replayed=downstream_lineage_replayed,
    signed_downstream_residuals_replayed=signed_downstream_residuals_replayed,
    moving_lineage_replayed=moving_lineage_replayed,
    independent_replay_verified=independent,
    message=(
      'independent equation, signed downstream-field, and moving-frame '
      'lineage replays verified the solver-owned coupled state'
      if independent
      else 'one or more retained coupled-state replay gates, including the '
      'signed downstream residual handoff, remain open'
    ),
  )
####
