"""Research-only full residual-vector admission for global mixed-regime closure.

The existing frontier exchange uses a local normal-momentum residual to propose
one bounded geometry trial.  This module adds the missing cross-seam gate: the
candidate is sent through a fresh boundary-state, physical-frontier, and joint
state solve, then admitted only when the complete retained 33-channel residual
vector is component-wise non-worsening with at least one strict improvement.

This is a bounded research line search, not the canonical simultaneous
global/free-boundary solver.  The geometry direction is still supplied by the
local frontier residual exchange (normal momentum by default, or an explicitly
scaled signed-frontier combination), while the complete vector supplies a
typed, lagged damping control and an independent admission gate.  A candidate
that improves the frontier but worsens a downstream, ambient, entropy, or
coupled-state channel is rejected by default and retained as typed evidence
rather than being promoted.  An explicit norm-descent continuation may retain
such a trial for fresh research iterations, but it still requires every final
normalized channel to be within tolerance.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import Enum
from math import isfinite, sqrt
from types import MappingProxyType
from typing import Any

from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.models.moc.global_coupled_downstream import (
  solve_reflected_domain_global_coupled_downstream,
)
from exhaust_plume.models.moc.reflected_domain_mixed_regime import (
  build_reflected_domain_mixed_regime_boundary_request,
)
from exhaust_plume.validation.moc_global_mixed_regime_frontier_residual_exchange import (
  FRONTIER_RESIDUAL_COMPONENT_NAMES,
  FRONTIER_RESIDUAL_FRAME_ID,
  FRONTIER_RESIDUAL_GEOMETRY_DIRECTION_MODES,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult,
  MocReflectedDomainGlobalMixedRegimeFullResidualVectorControl,
  audit_reflected_domain_global_mixed_regime_frontier_residual_exchange,
  build_reflected_domain_global_mixed_regime_frontier_residual_packet,
  run_reflected_domain_global_mixed_regime_frontier_residual_exchange,
)
from exhaust_plume.validation.moc_global_mixed_regime_frontier_residual_preconditioned_joint_state import (
  MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAudit,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateRequest,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult,
  audit_reflected_domain_global_mixed_regime_frontier_residual_preconditioned_joint_state,
  run_reflected_domain_global_mixed_regime_frontier_residual_preconditioned_joint_state,
)
from exhaust_plume.validation.moc_global_mixed_regime_joint_state_frontier_feedback import (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_JOINT_STATE_FRONTIER_RESIDUAL_CHANNELS,
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_JOINT_STATE_FRONTIER_PHYSICAL_RESIDUAL_CHANNELS,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackRequest,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
  audit_reflected_domain_global_mixed_regime_joint_state_frontier_feedback,
  run_reflected_domain_global_mixed_regime_joint_state_frontier_feedback,
)
from exhaust_plume.validation.moc_global_mixed_regime_shock_frontier_refinement import (
  MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementCase,
  run_reflected_domain_global_mixed_regime_shock_frontier_step,
)
from exhaust_plume.validation.moc_global_mixed_regime_moving_upstream_state_equation_corrector import (
  run_reflected_domain_global_mixed_regime_moving_upstream_state_equation_corrector,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state import (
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
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CLOSURE_OPERATOR_ID',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_GEOMETRY_PROBE_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureStatus',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorStepResponse',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeStatus',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeEvidence',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbe',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAudit',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryResponseProposal',
  'build_reflected_domain_global_mixed_regime_full_residual_vector_geometry_response_proposal',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchStatus',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchRequest',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAudit',
  'run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_line_search',
  'audit_reflected_domain_global_mixed_regime_full_residual_vector_geometry_line_search',
  'run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_probe',
  'audit_reflected_domain_global_mixed_regime_full_residual_vector_geometry_probe',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureIteration',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAudit',
  'run_reflected_domain_global_mixed_regime_full_residual_vector_closure',
  'audit_reflected_domain_global_mixed_regime_full_residual_vector_closure',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CLOSURE_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-full-residual-vector-closure-v1'
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS = (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_JOINT_STATE_FRONTIER_RESIDUAL_CHANNELS
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS = (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_JOINT_STATE_FRONTIER_PHYSICAL_RESIDUAL_CHANNELS
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_GEOMETRY_PROBE_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-full-residual-vector-geometry-probe-v1'
)


class MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureStatus(
  str,
  Enum,
):
  """Typed outcomes of the full-vector research line search."""

  CONVERGED_RESEARCH_FULL_RESIDUAL_VECTOR_CLOSURE = (
    'converged-research-full-residual-vector-closure'
  )
  COMPLETED_RESEARCH_FULL_RESIDUAL_VECTOR_WITH_OPEN_TOLERANCE = (
    'completed-research-full-residual-vector-with-open-tolerance'
  )
  COMPLETED_RESEARCH_FULL_RESIDUAL_VECTOR_CLOSURE_WITH_OPEN_ADMISSION = (
    'completed-research-full-residual-vector-closure-with-open-admission'
  )
  INVALID_INPUT = 'invalid_input'
  BASELINE_FAILURE = 'full-residual-vector-closure-baseline-failure'
  CANDIDATE_FAILURE = 'full-residual-vector-closure-candidate-failure'
  RESIDUAL_ADMISSION_FAILURE = (
    'full-residual-vector-closure-residual-admission-failure'
  )
  AUDIT_REQUIRED = 'full-residual-vector-closure-audit-required'
####


class MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of an independent full-vector replay."""

  VERIFIED_RESEARCH_FULL_RESIDUAL_VECTOR_CLOSURE = (
    'verified-research-full-residual-vector-closure'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'full-residual-vector-closure-audit-replay-failure'
  LINEAGE_FAILURE = 'full-residual-vector-closure-audit-lineage-failure'
####


class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeStatus(
  str,
  Enum,
):
  """Typed outcomes of independently directed geometry response probes."""

  CONVERGED_RESEARCH_GEOMETRY_RESPONSE = (
    'converged-research-full-residual-vector-geometry-response'
  )
  INVALID_INPUT = 'invalid_input'
  BASELINE_FAILURE = 'full-residual-vector-geometry-probe-baseline-failure'
  PROBE_FAILURE = 'full-residual-vector-geometry-probe-failure'
  AUDIT_REQUIRED = 'full-residual-vector-geometry-probe-audit-required'
####


class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of independent geometry-response replay."""

  VERIFIED_RESEARCH_GEOMETRY_RESPONSE = (
    'verified-research-full-residual-vector-geometry-response'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'full-residual-vector-geometry-probe-audit-replay-failure'
  LINEAGE_FAILURE = 'full-residual-vector-geometry-probe-audit-lineage-failure'
####


class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchStatus(
  str,
  Enum,
):
  """Typed outcomes of proposal-driven complete-vector line search."""

  CONVERGED_RESEARCH_GEOMETRY_LINE_SEARCH = (
    'converged-research-full-residual-vector-geometry-line-search'
  )
  INVALID_INPUT = 'invalid_input'
  PROBE_FAILURE = 'full-residual-vector-geometry-line-search-probe-failure'
  PROPOSAL_FAILURE = 'full-residual-vector-geometry-line-search-proposal-failure'
  CANDIDATE_FAILURE = 'full-residual-vector-geometry-line-search-candidate-failure'
  RESIDUAL_ADMISSION_FAILURE = (
    'full-residual-vector-geometry-line-search-residual-admission-failure'
  )
####


class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of line-search replay."""

  VERIFIED_RESEARCH_GEOMETRY_LINE_SEARCH = (
    'verified-research-full-residual-vector-geometry-line-search'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'full-residual-vector-geometry-line-search-audit-replay-failure'
  LINEAGE_FAILURE = 'full-residual-vector-geometry-line-search-audit-lineage-failure'
####


def _positive(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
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


def _fingerprint(
  closure: MocReflectedDomainGlobalPhysicalClosureResult | None,
) -> str | None:
  return (
    None
    if closure is None
    else moc_reflected_domain_global_physical_closure_fingerprint(closure)
  )
####


def _vector(value: object, name: str) -> tuple[float, ...]:
  try:
    resolved = tuple(float(item) for item in value)  # type: ignore[arg-type]
  except (TypeError, ValueError) as error:
    raise TypeError(f'{name} must be a finite residual vector') from error
  ####
  if len(resolved) != len(MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS):
    raise ValueError(
      f'{name} must contain '
      f'{len(MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS)} '
      'ordered channels'
    )
  ####
  if any(not isfinite(item) or item < 0.0 for item in resolved):
    raise ValueError(f'{name} must contain finite, nonnegative values')
  ####
  return resolved
####


def _componentwise_comparison(
  before: tuple[float, ...],
  after: tuple[float, ...],
) -> tuple[bool, bool]:
  tolerance = 1.0e-12
  non_worsening = all(
    after_value <= before_value + tolerance * max(1.0, abs(before_value))
    for before_value, after_value in zip(before, after, strict=True)
  )
  strict = any(
    after_value < before_value - tolerance * max(1.0, abs(before_value))
    for before_value, after_value in zip(before, after, strict=True)
  )
  return bool(non_worsening), bool(strict)
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest:
  """Inputs for one bounded full-vector closure trial sequence."""

  source_closure: MocReflectedDomainGlobalPhysicalClosureResult
  reference_total_temperature_K: float = 1500.0
  maximum_iterations: int = 1
  downstream_feedback_iterations: int = 2
  maximum_frame_extension_m: float = 0.5
  downstream_options: Mapping[str, Any] | None = None
  frontier_step_options: Mapping[str, Any] | None = None
  two_sided_request_options: Mapping[str, Any] | None = None
  frontier_component_tolerance: float = 1.0e-5
  frontier_residual_exchange_options: Mapping[str, Any] | None = None
  consume_characteristic_pressure_correction: bool = False
  characteristic_pressure_correction_options: Mapping[str, Any] | None = None
  recheck_after_characteristic_pressure_correction: bool = False
  full_residual_vector_control_minimum_relaxation_scale: float = 0.25
  full_residual_vector_line_search_scales: tuple[float, ...] = (1.0,)
  full_residual_vector_retain_non_admitted_frontier_probe: bool = False
  full_residual_vector_allow_norm_descent: bool = False
  full_residual_vector_require_strict_feedback: bool = False
  consume_profile_residual_update: bool = False
  profile_update_options: Mapping[str, Any] | None = None
  consume_solver_owned_coupled_state_update: bool = False
  coupled_state_update_options: Mapping[str, Any] | None = None
  use_physical_centerline_boundary_equation: bool = False
  source: str = (
    'research-global-mixed-regime-full-residual-vector-closure-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.source_closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('source_closure must be a typed global physical closure')
    ####
    if (
      isinstance(self.maximum_iterations, bool)
      or not isinstance(self.maximum_iterations, int)
      or self.maximum_iterations < 1
    ):
      raise ValueError('maximum_iterations must be a positive integer')
    ####
    if (
      isinstance(self.downstream_feedback_iterations, bool)
      or not isinstance(self.downstream_feedback_iterations, int)
      or self.downstream_feedback_iterations < 2
    ):
      raise ValueError('downstream_feedback_iterations must be an integer >= 2')
    ####
    object.__setattr__(
      self,
      'reference_total_temperature_K',
      _positive(self.reference_total_temperature_K, 'reference_total_temperature_K'),
    )
    object.__setattr__(
      self,
      'maximum_frame_extension_m',
      _positive(self.maximum_frame_extension_m, 'maximum_frame_extension_m'),
    )
    object.__setattr__(
      self,
      'frontier_component_tolerance',
      _positive(self.frontier_component_tolerance, 'frontier_component_tolerance'),
    )
    minimum_relaxation_scale = float(
      self.full_residual_vector_control_minimum_relaxation_scale
    )
    if (
      not isfinite(minimum_relaxation_scale)
      or minimum_relaxation_scale <= 0.0
      or minimum_relaxation_scale > 1.0
    ):
      raise ValueError(
        'full_residual_vector_control_minimum_relaxation_scale must be in (0, 1]'
      )
    ####
    object.__setattr__(
      self,
      'full_residual_vector_control_minimum_relaxation_scale',
      minimum_relaxation_scale,
    )
    line_search_scales = tuple(
      float(value) for value in self.full_residual_vector_line_search_scales
    )
    if (
      not line_search_scales
      or any(
        not isfinite(value) or value <= 0.0 or value > 1.0
        for value in line_search_scales
      )
      or any(
        right >= left
        for left, right in zip(line_search_scales, line_search_scales[1:])
      )
    ):
      raise ValueError(
        'full_residual_vector_line_search_scales must contain strictly '
        'decreasing finite values in (0, 1]'
      )
    ####
    object.__setattr__(
      self,
      'full_residual_vector_line_search_scales',
      line_search_scales,
    )
    if not isinstance(
      self.full_residual_vector_retain_non_admitted_frontier_probe,
      bool,
    ):
      raise TypeError(
        'full_residual_vector_retain_non_admitted_frontier_probe must be a bool'
      )
    ####
    if not isinstance(self.full_residual_vector_allow_norm_descent, bool):
      raise TypeError('full_residual_vector_allow_norm_descent must be a bool')
    ####
    if not isinstance(self.full_residual_vector_require_strict_feedback, bool):
      raise TypeError(
        'full_residual_vector_require_strict_feedback must be a bool'
      )
    ####
    if not isinstance(self.consume_profile_residual_update, bool):
      raise TypeError('consume_profile_residual_update must be a bool')
    ####
    if not isinstance(self.consume_solver_owned_coupled_state_update, bool):
      raise TypeError(
        'consume_solver_owned_coupled_state_update must be a bool'
      )
    ####
    if not isinstance(self.use_physical_centerline_boundary_equation, bool):
      raise TypeError(
        'use_physical_centerline_boundary_equation must be a bool'
      )
    ####
    if (
      self.full_residual_vector_allow_norm_descent
      and not self.full_residual_vector_retain_non_admitted_frontier_probe
    ):
      raise ValueError(
        'norm-descent continuation requires explicit retention of the '
        'non-admitted frontier probe'
      )
    ####
    object.__setattr__(
      self,
      'downstream_options',
      _mapping(self.downstream_options, 'downstream_options'),
    )
    object.__setattr__(
      self,
      'frontier_step_options',
      _mapping(self.frontier_step_options, 'frontier_step_options'),
    )
    object.__setattr__(
      self,
      'two_sided_request_options',
      _mapping(self.two_sided_request_options, 'two_sided_request_options'),
    )
    if not isinstance(self.consume_characteristic_pressure_correction, bool):
      raise TypeError('consume_characteristic_pressure_correction must be a bool')
    ####
    if not isinstance(
      self.recheck_after_characteristic_pressure_correction,
      bool,
    ):
      raise TypeError(
        'recheck_after_characteristic_pressure_correction must be a bool'
      )
    ####
    if (
      self.consume_characteristic_pressure_correction
      and not self.recheck_after_characteristic_pressure_correction
    ):
      raise ValueError(
        'full residual-vector closure with characteristic pressure correction '
        'requires recheck_after_characteristic_pressure_correction=True'
      )
    ####
    object.__setattr__(
      self,
      'characteristic_pressure_correction_options',
      _mapping(
        self.characteristic_pressure_correction_options,
        'characteristic_pressure_correction_options',
      ),
    )
    profile_options = _mapping(
      self.profile_update_options,
      'profile_update_options',
    )
    if not self.consume_profile_residual_update and profile_options:
      raise ValueError(
        'profile_update_options require consume_profile_residual_update=True'
      )
    ####
    object.__setattr__(self, 'profile_update_options', profile_options)
    coupled_state_options = _mapping(
      self.coupled_state_update_options,
      'coupled_state_update_options',
    )
    if (
      not self.consume_solver_owned_coupled_state_update
      and coupled_state_options
    ):
      raise ValueError(
        'coupled_state_update_options require '
        'consume_solver_owned_coupled_state_update=True'
      )
    ####
    reserved_state_options = tuple(
      key
      for key in (
        'source_state',
        'reference_total_temperature_K',
        'use_physical_centerline_boundary_equation',
      )
      if key in coupled_state_options
    )
    if reserved_state_options:
      raise ValueError(
        'coupled_state_update_options cannot override positional or channel '
        'controls: '
        + ', '.join(reserved_state_options)
      )
    ####
    object.__setattr__(
      self,
      'coupled_state_update_options',
      coupled_state_options,
    )
    exchange_options = dict(
      _mapping(
        self.frontier_residual_exchange_options,
        'frontier_residual_exchange_options',
      )
    )
    collisions = tuple(
      key
      for key in (
        'source_frontier_step',
        'target_closure',
        'reference_total_temperature_K',
        'full_residual_vector_control',
      )
      if key in exchange_options
    )
    if collisions:
      raise ValueError(
        'frontier_residual_exchange_options cannot override positional controls: '
        + ', '.join(collisions)
      )
    ####
    exchange_options.setdefault('probe_displacement_m', 1.0e-5)
    object.__setattr__(
      self,
      'frontier_residual_exchange_options',
      MappingProxyType(exchange_options),
    )
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CLOSURE_OPERATOR_ID
      ),
      'source': self.source,
      'reference_total_temperature_K': self.reference_total_temperature_K,
      'maximum_iterations': self.maximum_iterations,
      'downstream_feedback_iterations': self.downstream_feedback_iterations,
      'maximum_frame_extension_m': self.maximum_frame_extension_m,
      'frontier_component_tolerance': self.frontier_component_tolerance,
      'downstream_options': dict(self.downstream_options or {}),
      'frontier_step_options': dict(self.frontier_step_options or {}),
      'two_sided_request_options': dict(self.two_sided_request_options or {}),
      'frontier_residual_exchange_options': dict(
        self.frontier_residual_exchange_options or {}
      ),
      'consume_characteristic_pressure_correction': (
        self.consume_characteristic_pressure_correction
      ),
      'characteristic_pressure_correction_options': dict(
        self.characteristic_pressure_correction_options or {}
      ),
      'recheck_after_characteristic_pressure_correction': (
        self.recheck_after_characteristic_pressure_correction
      ),
      'full_residual_vector_control_minimum_relaxation_scale': (
        self.full_residual_vector_control_minimum_relaxation_scale
      ),
      'full_residual_vector_line_search_scales': (
        self.full_residual_vector_line_search_scales
      ),
      'full_residual_vector_retain_non_admitted_frontier_probe': (
        self.full_residual_vector_retain_non_admitted_frontier_probe
      ),
      'full_residual_vector_allow_norm_descent': (
        self.full_residual_vector_allow_norm_descent
      ),
      'full_residual_vector_require_strict_feedback': (
        self.full_residual_vector_require_strict_feedback
      ),
      'consume_profile_residual_update': self.consume_profile_residual_update,
      'profile_update_options': dict(self.profile_update_options or {}),
      'consume_solver_owned_coupled_state_update': (
        self.consume_solver_owned_coupled_state_update
      ),
      'coupled_state_update_options': dict(
        self.coupled_state_update_options or {}
      ),
      'use_physical_centerline_boundary_equation': (
        self.use_physical_centerline_boundary_equation
      ),
      'source_closure_fingerprint': _fingerprint(self.source_closure),
      'residual_channels': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS
        if self.use_physical_centerline_boundary_equation
        else MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS
      ),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureIteration:
  """One fresh full-vector baseline/candidate comparison."""

  iteration_index: int
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult
  baseline_feedback: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult
  baseline_feedback_audit: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit
  baseline_residual_vector: tuple[float, ...]
  pre_state_update_residual_vector: tuple[float, ...]
  full_residual_vector_control: (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorControl | None
  )
  frontier_residual_exchange: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult | None
  frontier_residual_exchange_audit: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit | None
  candidate_feedback: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult | None
  candidate_feedback_audit: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit | None
  candidate_residual_vector: tuple[float, ...]
  candidate_closure: MocReflectedDomainGlobalPhysicalClosureResult | None
  full_vector_componentwise_non_worsening: bool
  full_vector_strict_descent: bool
  pre_state_update_componentwise_non_worsening: bool
  pre_state_update_strict_descent: bool
  pre_state_update_strict_norm_descent: bool
  admitted: bool
  independent_replay_verified: bool
  full_vector_strict_norm_descent: bool = False
  message: str = ''
  full_vector_candidate_scales: tuple[float, ...] = ()
  selected_full_vector_candidate_scale: float | None = None
  full_vector_step_response: (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorStepResponse | None
  ) = None
  profile_preconditioned_joint_state: (
    MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult
    | None
  ) = None
  profile_preconditioned_joint_state_audit: (
    MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAudit
    | None
  ) = None
  solver_owned_coupled_state_update: (
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult
    | None
  ) = None
  solver_owned_coupled_state_update_audit: (
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit | None
  ) = None

  def __post_init__(self) -> None:
    if (
      isinstance(self.iteration_index, bool)
      or not isinstance(self.iteration_index, int)
      or self.iteration_index < 0
    ):
      raise ValueError('iteration_index must be a nonnegative integer')
    ####
    typed = (
      ('source_closure', MocReflectedDomainGlobalPhysicalClosureResult),
      (
        'baseline_feedback',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
      ),
      (
        'baseline_feedback_audit',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
      ),
      (
        'frontier_residual_exchange',
        MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult,
      ),
      (
        'frontier_residual_exchange_audit',
        MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit,
      ),
      (
        'full_residual_vector_control',
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorControl,
      ),
      (
        'candidate_feedback',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
      ),
      (
        'candidate_feedback_audit',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
      ),
      ('candidate_closure', MocReflectedDomainGlobalPhysicalClosureResult),
      (
        'full_vector_step_response',
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorStepResponse,
      ),
      (
        'profile_preconditioned_joint_state',
        MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult,
      ),
      (
        'profile_preconditioned_joint_state_audit',
        MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAudit,
      ),
      (
        'solver_owned_coupled_state_update',
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult,
      ),
      (
        'solver_owned_coupled_state_update_audit',
        MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit,
      ),
    )
    for name, expected in typed:
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed result or None')
      ####
    ####
    if (
      self.profile_preconditioned_joint_state_audit is not None
      and self.profile_preconditioned_joint_state is None
    ):
      raise ValueError(
        'profile-preconditioned audit requires its typed preconditioned result'
      )
    ####
    if (
      self.solver_owned_coupled_state_update_audit is not None
      and self.solver_owned_coupled_state_update is None
    ):
      raise ValueError(
        'solver-owned coupled-state audit requires its typed state update'
      )
    ####
    if (
      self.solver_owned_coupled_state_update is not None
      and self.solver_owned_coupled_state_update_audit is not None
      and self.solver_owned_coupled_state_update.selected_state is not None
      and self.solver_owned_coupled_state_update_audit.candidate
      is not self.solver_owned_coupled_state_update.selected_state
    ):
      raise ValueError(
        'solver-owned coupled-state audit must audit the selected state'
      )
    ####
    baseline = _vector(self.baseline_residual_vector, 'baseline_residual_vector')
    pre_state_update = _vector(
      self.pre_state_update_residual_vector,
      'pre_state_update_residual_vector',
    )
    candidate = tuple(float(item) for item in self.candidate_residual_vector)
    if len(pre_state_update) != len(baseline):
      raise ValueError(
        'pre_state_update_residual_vector must align with the baseline vector'
      )
    ####
    if candidate and (
      len(candidate) != len(baseline)
      or len(candidate) != len(pre_state_update)
    ):
      raise ValueError('candidate_residual_vector must align with the baseline vector')
    ####
    if candidate and any(not isfinite(item) or item < 0.0 for item in candidate):
      raise ValueError('candidate_residual_vector must be finite and nonnegative')
    ####
    if (
      self.full_residual_vector_control is not None
      and self.full_residual_vector_control.residual_vector != baseline
    ):
      raise ValueError(
        'full_residual_vector_control must retain the exact baseline residual '
        'vector'
      )
    ####
    if not isinstance(self.full_vector_componentwise_non_worsening, bool):
      raise TypeError('full_vector_componentwise_non_worsening must be a bool')
    ####
    if not isinstance(self.full_vector_strict_descent, bool):
      raise TypeError('full_vector_strict_descent must be a bool')
    ####
    if not isinstance(self.pre_state_update_componentwise_non_worsening, bool):
      raise TypeError('pre_state_update_componentwise_non_worsening must be a bool')
    ####
    if not isinstance(self.pre_state_update_strict_descent, bool):
      raise TypeError('pre_state_update_strict_descent must be a bool')
    ####
    if not isinstance(self.pre_state_update_strict_norm_descent, bool):
      raise TypeError('pre_state_update_strict_norm_descent must be a bool')
    ####
    if not isinstance(self.full_vector_strict_norm_descent, bool):
      raise TypeError('full_vector_strict_norm_descent must be a bool')
    ####
    if not isinstance(self.admitted, bool):
      raise TypeError('admitted must be a bool')
    ####
    if not isinstance(self.independent_replay_verified, bool):
      raise TypeError('independent_replay_verified must be a bool')
    ####
    candidate_scales = tuple(float(value) for value in self.full_vector_candidate_scales)
    if any(not isfinite(value) or value <= 0.0 or value > 1.0 for value in candidate_scales):
      raise ValueError(
        'full_vector_candidate_scales must contain finite values in (0, 1]'
      )
    ####
    if any(
      right >= left
      for left, right in zip(candidate_scales, candidate_scales[1:])
    ):
      raise ValueError(
        'full_vector_candidate_scales must be strictly decreasing'
      )
    ####
    selected_scale = self.selected_full_vector_candidate_scale
    if selected_scale is not None:
      selected_scale = float(selected_scale)
      if (
        not isfinite(selected_scale)
        or selected_scale <= 0.0
        or selected_scale > 1.0
        or selected_scale not in candidate_scales
      ):
        raise ValueError(
          'selected_full_vector_candidate_scale must be one of the '
          'retained candidate scales'
        )
      ####
    ####
    if self.admitted and not (
      candidate
      and (
        self.full_vector_componentwise_non_worsening
        and self.full_vector_strict_descent
        or self.full_vector_strict_norm_descent
      )
      and (
        self.pre_state_update_componentwise_non_worsening
        and self.pre_state_update_strict_descent
        or self.pre_state_update_strict_norm_descent
      )
      and self.candidate_closure is not None
    ):
      raise ValueError('admitted iterations require a complete improving candidate')
    ####
    if candidate and self.full_vector_step_response is None:
      raise ValueError(
        'evaluated full-vector candidates require a typed step response'
      )
    ####
    if self.full_vector_step_response is not None and (
      self.full_vector_step_response.baseline_residual_vector != baseline
      or candidate
      not in self.full_vector_step_response.candidate_residual_vectors
    ):
      raise ValueError(
        'full_vector_step_response must retain the exact baseline and selected '
        'candidate residual vectors'
      )
    ####
    object.__setattr__(self, 'baseline_residual_vector', baseline)
    object.__setattr__(self, 'pre_state_update_residual_vector', pre_state_update)
    object.__setattr__(self, 'candidate_residual_vector', candidate)
    object.__setattr__(self, 'full_vector_candidate_scales', candidate_scales)
    object.__setattr__(self, 'selected_full_vector_candidate_scale', selected_scale)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def candidate_evaluated(self) -> bool:
    return bool(
      self.frontier_residual_exchange is not None
      and self.candidate_feedback is not None
      and self.candidate_residual_vector
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'iteration_index': self.iteration_index,
      'source_closure_fingerprint': _fingerprint(self.source_closure),
      'baseline_residual_vector': self.baseline_residual_vector,
      'pre_state_update_residual_vector': self.pre_state_update_residual_vector,
      'full_residual_vector_control': (
        None
        if self.full_residual_vector_control is None
        else self.full_residual_vector_control.as_report()
      ),
      'candidate_residual_vector': self.candidate_residual_vector,
      'full_vector_componentwise_non_worsening': (
        self.full_vector_componentwise_non_worsening
      ),
      'full_vector_strict_descent': self.full_vector_strict_descent,
      'full_vector_strict_norm_descent': self.full_vector_strict_norm_descent,
      'pre_state_update_componentwise_non_worsening': (
        self.pre_state_update_componentwise_non_worsening
      ),
      'pre_state_update_strict_descent': self.pre_state_update_strict_descent,
      'pre_state_update_strict_norm_descent': (
        self.pre_state_update_strict_norm_descent
      ),
      'admitted': self.admitted,
      'candidate_evaluated': self.candidate_evaluated,
      'candidate_closure_fingerprint': _fingerprint(self.candidate_closure),
      'baseline_feedback': self.baseline_feedback.as_report(),
      'baseline_feedback_audit': self.baseline_feedback_audit.as_report(),
      'frontier_residual_exchange': (
        None
        if self.frontier_residual_exchange is None
        else self.frontier_residual_exchange.as_report()
      ),
      'frontier_residual_exchange_audit': (
        None
        if self.frontier_residual_exchange_audit is None
        else self.frontier_residual_exchange_audit.as_report()
      ),
      'candidate_feedback': (
        None if self.candidate_feedback is None else self.candidate_feedback.as_report()
      ),
      'candidate_feedback_audit': (
        None
        if self.candidate_feedback_audit is None
        else self.candidate_feedback_audit.as_report()
      ),
      'independent_replay_verified': self.independent_replay_verified,
      'full_vector_candidate_scales': self.full_vector_candidate_scales,
      'selected_full_vector_candidate_scale': (
        self.selected_full_vector_candidate_scale
      ),
      'full_vector_step_response': (
        None
        if self.full_vector_step_response is None
        else self.full_vector_step_response.as_report()
      ),
      'profile_preconditioned_joint_state': (
        None
        if self.profile_preconditioned_joint_state is None
        else self.profile_preconditioned_joint_state.as_report()
      ),
      'profile_preconditioned_joint_state_audit': (
        None
        if self.profile_preconditioned_joint_state_audit is None
        else self.profile_preconditioned_joint_state_audit.as_report()
      ),
      'solver_owned_coupled_state_update': (
        None
        if self.solver_owned_coupled_state_update is None
        else self.solver_owned_coupled_state_update.as_report()
      ),
      'solver_owned_coupled_state_update_audit': (
        None
        if self.solver_owned_coupled_state_update_audit is None
        else self.solver_owned_coupled_state_update_audit.as_report()
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult:
  """Result of the bounded full-vector closure line search."""

  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureStatus
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest | None
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  final_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  iterations: tuple[MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureIteration, ...] = ()
  full_vector_chain_verified: bool = False
  full_vector_admission_verified: bool = False
  full_vector_tolerance_verified: bool = False
  independent_audit_verified: bool = False
  global_coupling_verified: bool = False
  canonical_free_boundary_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureStatus,
    ):
      raise TypeError('status must be a typed full-vector closure status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
    ):
      raise TypeError('request must be a typed full-vector closure request')
    ####
    for name, expected in (
      ('source_closure', MocReflectedDomainGlobalPhysicalClosureResult),
      ('final_closure', MocReflectedDomainGlobalPhysicalClosureResult),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain a typed closure or None')
      ####
    ####
    iterations = tuple(self.iterations)
    if any(
      not isinstance(
        item,
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureIteration,
      )
      for item in iterations
    ):
      raise TypeError('iterations must contain typed full-vector iterations')
    ####
    if tuple(item.iteration_index for item in iterations) != tuple(range(len(iterations))):
      raise ValueError('iterations must have contiguous zero-based indices')
    ####
    for name in (
      'full_vector_chain_verified',
      'full_vector_admission_verified',
      'full_vector_tolerance_verified',
      'independent_audit_verified',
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
      raise ValueError('full-vector closure cannot claim canonical coupling')
    ####
    if self.full_vector_tolerance_verified and not (
      self.full_vector_admission_verified
      and iterations
      and iterations[-1].candidate_residual_vector
      and all(
        value <= 1.0
        for value in iterations[-1].candidate_residual_vector
      )
    ):
      raise ValueError(
        'full_vector_tolerance_verified requires an admitted final candidate '
        'with every normalized channel within tolerance'
      )
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('full-vector closure must remain promotion-blocked')
    ####
    object.__setattr__(self, 'iterations', iterations)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureStatus
      .CONVERGED_RESEARCH_FULL_RESIDUAL_VECTOR_CLOSURE
      and self.iterations
      and self.full_vector_chain_verified
      and self.full_vector_admission_verified
      and self.full_vector_tolerance_verified
      and self.independent_audit_verified
      and self.chain_promotion_blocked
      and not self.global_coupling_verified
      and not self.canonical_free_boundary_verified
      and not self.production_claim_allowed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CLOSURE_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'full_vector_channels': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS
        if self.request is not None
        and self.request.use_physical_centerline_boundary_equation
        else MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS
      ),
      'full_vector_chain_verified': self.full_vector_chain_verified,
      'full_vector_admission_verified': self.full_vector_admission_verified,
      'full_vector_tolerance_verified': self.full_vector_tolerance_verified,
      'independent_audit_verified': self.independent_audit_verified,
      'global_coupling_verified': False,
      'canonical_free_boundary_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'source_closure_fingerprint': _fingerprint(self.source_closure),
      'final_closure_fingerprint': _fingerprint(self.final_closure),
      'iterations': tuple(item.as_report() for item in self.iterations),
      'request': None if self.request is None else self.request.as_report(),
      'claim_status': (
        'research-only fresh full residual-vector admission; the geometry '
        'direction remains a sequential frontier control and the full-vector '
        'damping is lagged; canonical global/free-boundary closure remains open'
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAudit:
  """Independent replay audit for a full-vector closure result."""

  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult | None
  request_replayed: bool = False
  iteration_chain_replayed: bool = False
  residual_vectors_replayed: bool = False
  tolerance_replayed: bool = False
  lineage_replayed: bool = False
  profile_preconditioner_replayed: bool = False
  solver_owned_coupled_state_update_replayed: bool = False
  independent_replay_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAuditStatus,
    ):
      raise TypeError('status must be a typed full-vector audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult,
    ):
      raise TypeError('candidate must retain a typed full-vector result')
    ####
    for name in (
      'request_replayed',
      'iteration_chain_replayed',
      'residual_vectors_replayed',
      'tolerance_replayed',
      'lineage_replayed',
      'profile_preconditioner_replayed',
      'solver_owned_coupled_state_update_replayed',
      'independent_replay_verified',
      'global_coupling_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.global_coupling_verified or not self.chain_promotion_blocked:
      raise ValueError('full-vector audit must remain promotion-blocked')
    ####
    if self.production_claim_allowed:
      raise ValueError('full-vector audit cannot allow production claims')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAuditStatus
      .VERIFIED_RESEARCH_FULL_RESIDUAL_VECTOR_CLOSURE
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CLOSURE_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'iteration_chain_replayed': self.iteration_chain_replayed,
      'residual_vectors_replayed': self.residual_vectors_replayed,
      'tolerance_replayed': self.tolerance_replayed,
      'lineage_replayed': self.lineage_replayed,
      'profile_preconditioner_replayed': self.profile_preconditioner_replayed,
      'solver_owned_coupled_state_update_replayed': (
        self.solver_owned_coupled_state_update_replayed
      ),
      'independent_replay_verified': self.independent_replay_verified,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'message': self.message,
    }
  ####
####


def _feedback_request(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  consume_frontier_residual_exchange: bool | None = None,
) -> MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackRequest:
  strict_feedback = request.full_residual_vector_require_strict_feedback
  consume_exchange = (
    strict_feedback
    if consume_frontier_residual_exchange is None
    else consume_frontier_residual_exchange
  )
  return MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackRequest(
    source_closure=source_closure,
    reference_total_temperature_K=request.reference_total_temperature_K,
    maximum_iterations=1,
    downstream_feedback_iterations=request.downstream_feedback_iterations,
    maximum_frame_extension_m=request.maximum_frame_extension_m,
    downstream_options=dict(request.downstream_options or {}),
    frontier_step_options=dict(request.frontier_step_options or {}),
    two_sided_request_options=dict(request.two_sided_request_options or {}),
    frontier_component_tolerance=request.frontier_component_tolerance,
    consume_frontier_residual_exchange=consume_exchange,
    frontier_residual_exchange_options=(
      dict(request.frontier_residual_exchange_options or {})
      if consume_exchange
      else None
    ),
    consume_characteristic_pressure_correction=(
      request.consume_characteristic_pressure_correction
    ),
    characteristic_pressure_correction_options=(
      dict(request.characteristic_pressure_correction_options or {})
      if request.consume_characteristic_pressure_correction
      else None
    ),
    recheck_after_characteristic_pressure_correction=(
      request.recheck_after_characteristic_pressure_correction
    ),
    require_fixed_point=strict_feedback,
    require_aggregate_residual_tolerance=strict_feedback,
    use_physical_centerline_boundary_equation=(
      request.use_physical_centerline_boundary_equation
    ),
  )
####


def _run_fresh_feedback(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  consume_frontier_residual_exchange: bool | None = None,
) -> tuple[
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
  tuple[float, ...],
]:
  feedback = run_reflected_domain_global_mixed_regime_joint_state_frontier_feedback(
    _feedback_request(
      request,
      source_closure,
      consume_frontier_residual_exchange=consume_frontier_residual_exchange,
    )
  )
  audit = audit_reflected_domain_global_mixed_regime_joint_state_frontier_feedback(
    feedback
  )
  if (
    not feedback.feedback_completed
    or not feedback.iterations
    or not feedback.aggregate_residual_chain_verified
    or not feedback.independent_audit_verified
    or not audit.converged
  ):
    raise RuntimeError(
      'fresh coupled feedback did not provide an independently audited '
      f'full residual vector: {feedback.message}'
    )
  ####
  # A replay can confirm an open result. A strict measurement requires
  # convergence of the nested solve before the outer search sees its vector.
  if request.full_residual_vector_require_strict_feedback and not feedback.converged:
    raise RuntimeError(
      'strict feedback remains open after independent replay: '
      f'{feedback.message}'
    )
  ####
  vector = feedback.iterations[-1].aggregate_residual_vector
  return feedback, audit, _vector(vector, 'aggregate_residual_vector')
####


def _build_solver_owned_coupled_state_update(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult,
) -> tuple[
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult,
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit,
  MocReflectedDomainGlobalPhysicalClosureResult,
]:
  """Build one fresh solver-owned state response for full-vector replay."""

  if not request.consume_solver_owned_coupled_state_update:
    raise ValueError(
      'solver-owned state response requires '
      'consume_solver_owned_coupled_state_update=True'
    )
  ####
  options = dict(request.coupled_state_update_options or {})
  allowed_options = {
    'correction_fractions',
    'equation_options',
    'moving_interface_options',
    'state_resolve_options',
    'state_boundary_condition_options',
    'downstream_options',
    'geometry_response_options',
    'signed_residual_direction_options',
    'signed_state_profile_direction_gain',
    'signed_state_profile_direction_orientation',
    'consume_signed_residual_state_profile_direction',
    'consume_audited_state_profile_jacobian',
    'state_profile_jacobian_options',
    'require_signed_residual_direction_admission',
    'max_equation_pseudo_iterations',
    'consumer_id',
    'require_incoming_characteristic_data',
    'require_signed_moving_channels',
    'source',
  }
  unsupported = tuple(sorted(set(options) - allowed_options))
  if unsupported:
    raise ValueError(
      'coupled_state_update_options contains unsupported controls: '
      + ', '.join(unsupported)
    )
  ####
  state_downstream_options = options.get(
    'downstream_options',
    dict(request.downstream_options or {}),
  )
  if not isinstance(state_downstream_options, Mapping):
    raise TypeError(
      'coupled_state_update_options.downstream_options must be a mapping'
    )
  ####
  state_downstream_options = dict(state_downstream_options)
  downstream_collisions = tuple(
    key
    for key in ('closure', 'reference_total_temperature_K')
    if key in state_downstream_options
  )
  if downstream_collisions:
    raise ValueError(
      'coupled-state downstream_options cannot override positional controls: '
      + ', '.join(downstream_collisions)
    )
  ####
  ambient_pressure = state_downstream_options.pop('ambient_pressure_Pa', None)
  if ambient_pressure is None:
    mixed_regime_request = build_reflected_domain_mixed_regime_boundary_request(
      source_closure
    )
    ambient_pressure = mixed_regime_request.control_section.samples[-1].static_pressure_Pa
  ####
  initial_downstream = solve_reflected_domain_global_coupled_downstream(
    source_closure,
    reference_total_temperature_K=request.reference_total_temperature_K,
    ambient_pressure_Pa=ambient_pressure,
    **state_downstream_options,
  )
  consumer_id = str(
    options.get(
      'consumer_id',
      'research-global-mixed-regime-full-residual-vector-state-preconditioner-v1',
    )
  )
  source_id = str(
    options.get(
      'source',
      'research-global-mixed-regime-full-residual-vector-state-preconditioner-v1',
    )
  )
  source_corrector = (
    run_reflected_domain_global_mixed_regime_moving_upstream_state_equation_corrector(
      source_closure,
      initial_downstream,
      reference_total_temperature_K=request.reference_total_temperature_K,
      equation_options=options.get('equation_options'),
      moving_interface_options=options.get('moving_interface_options'),
      state_resolve_options=options.get('state_resolve_options'),
      state_boundary_condition_options=options.get(
        'state_boundary_condition_options'
      ),
      downstream_options=state_downstream_options,
      geometry_response_options=options.get('geometry_response_options'),
      max_equation_pseudo_iterations=options.get(
        'max_equation_pseudo_iterations',
        80,
      ),
      consumer_id=f'{consumer_id}:source',
      require_componentwise_residual_descent=False,
      use_physical_centerline_boundary_equation=(
        request.use_physical_centerline_boundary_equation
      ),
    )
  )
  source_state = build_reflected_domain_global_mixed_regime_solver_owned_coupled_state(
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateRequest(
      corrector=source_corrector,
      require_incoming_characteristic_data=options.get(
        'require_incoming_characteristic_data',
        True,
      ),
      require_signed_moving_channels=options.get(
        'require_signed_moving_channels',
        True,
      ),
      source=f'{source_id}:source-state',
    )
  )
  source_state_audit = audit_reflected_domain_global_mixed_regime_solver_owned_coupled_state(
    source_state
  )
  if not source_state.state_available or not source_state_audit.converged:
    raise RuntimeError(
      'solver-owned state preconditioner source did not retain an '
      f'independently audited state packet: {source_state.message}; '
      f'corrector_status={source_corrector.status.value}, '
      f'corrector_source_lineage={source_corrector.source_lineage_verified}, '
      f'corrector_moving_global={source_corrector.moving_global_corrector_verified}, '
      f'corrector_final_lineage={source_corrector.final_lineage_verified}, '
      f'corrector_final_closure={source_corrector.final_closure is not None}, '
      f'corrector_final_downstream={source_corrector.final_downstream is not None}, '
      f'corrector_message={source_corrector.message}'
    )
  ####
  state_update = run_reflected_domain_global_mixed_regime_solver_owned_coupled_state_update(
    MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateRequest(
      source_state=source_state,
      reference_total_temperature_K=request.reference_total_temperature_K,
      correction_fractions=options.get(
        'correction_fractions',
        (0.005, 0.0025, 0.00125),
      ),
      equation_options=options.get('equation_options'),
      moving_interface_options=options.get('moving_interface_options'),
      state_resolve_options=options.get('state_resolve_options'),
      state_boundary_condition_options=options.get(
        'state_boundary_condition_options'
      ),
      downstream_options=state_downstream_options,
      geometry_response_options=options.get('geometry_response_options'),
      signed_residual_direction_options=options.get(
        'signed_residual_direction_options'
      ),
      signed_state_profile_direction_gain=options.get(
        'signed_state_profile_direction_gain',
        0.001,
      ),
      signed_state_profile_direction_orientation=options.get(
        'signed_state_profile_direction_orientation',
        1,
      ),
      consume_signed_residual_state_profile_direction=options.get(
        'consume_signed_residual_state_profile_direction',
        False,
      ),
      consume_audited_state_profile_jacobian=options.get(
        'consume_audited_state_profile_jacobian',
        False,
      ),
      state_profile_jacobian_options=options.get(
        'state_profile_jacobian_options'
      ),
      require_signed_residual_direction_admission=options.get(
        'require_signed_residual_direction_admission',
        False,
      ),
      max_equation_pseudo_iterations=options.get(
        'max_equation_pseudo_iterations',
        80,
      ),
      consumer_id=consumer_id,
      require_incoming_characteristic_data=options.get(
        'require_incoming_characteristic_data',
        True,
      ),
      require_signed_moving_channels=options.get(
        'require_signed_moving_channels',
        True,
      ),
      use_physical_centerline_boundary_equation=(
        request.use_physical_centerline_boundary_equation
      ),
      source=source_id,
    )
  )
  state_update_audit = state_update.selected_state_audit
  selected_state = state_update.selected_state
  selected_closure = (
    None if selected_state is None else selected_state.final_closure
  )
  if not (
    state_update.source_lineage_verified
    and state_update.state_update_consumed
    and state_update.independent_replays_verified
    and selected_state is not None
    and selected_state.state_available
    and state_update_audit is not None
    and state_update_audit.converged
    and isinstance(selected_closure, MocReflectedDomainGlobalPhysicalClosureResult)
    and selected_closure is not source_closure
  ):
    raise RuntimeError(
      'solver-owned state preconditioner did not retain a fresh, independently '
      'audited selected closure: '
      f'{state_update.message}'
    )
  ####
  assert state_update_audit is not None
  assert isinstance(selected_closure, MocReflectedDomainGlobalPhysicalClosureResult)
  return state_update, state_update_audit, selected_closure
####


def _run_solver_owned_coupled_state_preconditioned_feedback(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  consume_frontier_residual_exchange: bool | None = None,
) -> tuple[
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
  tuple[float, ...],
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult | None,
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit | None,
]:
  """Consume one fresh solver-owned state response before full-vector replay."""

  if not request.consume_solver_owned_coupled_state_update:
    feedback, audit, vector = _run_fresh_feedback(
      request,
      source_closure,
      consume_frontier_residual_exchange=consume_frontier_residual_exchange,
    )
    return feedback, audit, vector, None, None
  ####
  state_update, state_update_audit, selected_closure = (
    _build_solver_owned_coupled_state_update(request, source_closure)
  )
  feedback, audit, vector = _run_fresh_feedback(
    request,
    selected_closure,
    # The state preconditioner already consumed the bounded moving/global
    # response.  Re-measure the aggregate vector without applying a second
    # untracked geometry exchange.
    consume_frontier_residual_exchange=False,
  )
  if feedback.source_closure is not selected_closure:
    raise RuntimeError(
      'solver-owned state-preconditioned full-vector measurement lost exact '
      'selected-closure lineage'
    )
  ####
  return feedback, audit, vector, state_update, state_update_audit
####


def _run_profile_preconditioned_feedback(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  consume_frontier_residual_exchange: bool | None = None,
) -> tuple[
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
  MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
  tuple[float, ...],
  MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateResult
  | None,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateAudit
  | None,
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateUpdateResult | None,
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledStateAudit | None,
]:
  """Measure a fresh full vector after an explicit state-profile response.

  The profile update is a separate solver-owned research response.  It is
  consumed before the ordinary full-vector geometry line search and is
  retained as evidence; it is never folded into the geometry response
  columns or treated as a canonical simultaneous Jacobian.
  """

  if not request.consume_profile_residual_update:
    (
      feedback,
      audit,
      vector,
      state_update,
      state_update_audit,
    ) = _run_solver_owned_coupled_state_preconditioned_feedback(
      request,
      source_closure,
      consume_frontier_residual_exchange=consume_frontier_residual_exchange,
    )
    return (
      feedback,
      audit,
      vector,
      None,
      None,
      state_update,
      state_update_audit,
    )
  ####
  source_frontier = run_reflected_domain_global_mixed_regime_shock_frontier_step(
    MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementCase(
      case_id='full-residual-vector-profile-preconditioner-source',
      closure=source_closure,
      reference_total_temperature_K=request.reference_total_temperature_K,
      component_tolerance=request.frontier_component_tolerance,
      **dict(request.frontier_step_options or {}),
    )
  )
  if not source_frontier.locally_verified:
    raise RuntimeError(
      'profile preconditioner source frontier did not pass its local physical '
      'lineage and replay gates'
    )
  ####
  preconditioned = (
    run_reflected_domain_global_mixed_regime_frontier_residual_preconditioned_joint_state(
      MocReflectedDomainGlobalMixedRegimeFrontierResidualPreconditionedJointStateRequest(
        source_closure=source_closure,
        source_frontier_step=source_frontier,
        reference_total_temperature_K=request.reference_total_temperature_K,
        downstream_feedback_iterations=request.downstream_feedback_iterations,
        maximum_frame_extension_m=request.maximum_frame_extension_m,
        downstream_options=dict(request.downstream_options or {}),
        two_sided_request_options=dict(request.two_sided_request_options or {}),
        consume_profile_residual_update=True,
        profile_update_options=dict(request.profile_update_options or {}),
        use_physical_centerline_boundary_equation=(
          request.use_physical_centerline_boundary_equation
        ),
        residual_exchange_options=dict(
          request.frontier_residual_exchange_options or {}
        ),
      )
    )
  )
  preconditioned_audit = (
    audit_reflected_domain_global_mixed_regime_frontier_residual_preconditioned_joint_state(
      preconditioned
    )
  )
  if not preconditioned.converged or not preconditioned_audit.converged:
    raise RuntimeError(
      'profile preconditioner did not retain an independently audited fresh '
      f'state response: {preconditioned.message}'
    )
  ####
  joint_solve = preconditioned.joint_solve
  final_closure = (
    None
    if joint_solve is None or joint_solve.joint_state_solve is None
    else joint_solve.joint_state_solve.geometry_response_closure
  )
  if final_closure is None or final_closure is source_closure:
    raise RuntimeError(
      'profile preconditioner did not retain a fresh final physical closure'
    )
  ####
  (
    feedback,
    audit,
    vector,
    state_update,
    state_update_audit,
  ) = _run_solver_owned_coupled_state_preconditioned_feedback(
    request,
    final_closure,
    # The profile preconditioner already consumed its bounded frontier
    # exchange.  A second local exchange here would obscure the state response
    # with an untracked geometry correction.
    consume_frontier_residual_exchange=False,
  )
  if feedback.source_closure is not final_closure:
    raise RuntimeError(
      'profile-preconditioned full-vector measurement lost exact final '
      'closure lineage'
    )
  ####
  return (
    feedback,
    audit,
    vector,
    preconditioned,
    preconditioned_audit,
    state_update,
    state_update_audit,
  )
####


def _full_vector_exchange_options(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
  step_scale: float,
) -> dict[str, Any]:
  """Scale only the bounded geometry relaxation for one full-vector trial."""

  scale = float(step_scale)
  if not isfinite(scale) or scale <= 0.0 or scale > 1.0:
    raise ValueError('full-vector step scale must be finite and in (0, 1]')
  ####
  options = dict(request.frontier_residual_exchange_options or {})
  if scale != 1.0:
    base_relaxation = float(options.get('relaxation', 0.5))
    scaled_relaxation = base_relaxation * scale
    if not isfinite(scaled_relaxation) or scaled_relaxation <= 0.0:
      raise ValueError('scaled full-vector relaxation must be finite and positive')
    ####
    options['relaxation'] = scaled_relaxation
  ####
  if request.full_residual_vector_retain_non_admitted_frontier_probe:
    options['retain_non_admitted_trial'] = True
  ####
  return options
####


def _residual_vector_norm(vector: tuple[float, ...]) -> float:
  value = sum(component * component for component in vector)
  norm = value ** 0.5
  if not isfinite(norm):
    raise ValueError('full residual vector norm must be finite')
  ####
  return norm
####


def _strict_norm_descent(
  baseline: tuple[float, ...],
  candidate: tuple[float, ...],
) -> bool:
  """Require a strict complete-vector norm decrease for research continuation."""

  if len(baseline) != len(candidate) or not baseline:
    return False
  ####
  baseline_norm = _residual_vector_norm(baseline)
  candidate_norm = _residual_vector_norm(candidate)
  tolerance = 1.0e-12 * max(1.0, baseline_norm)
  return bool(candidate_norm < baseline_norm - tolerance)
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorStepResponse:
  """Finite-difference response of the complete vector to one step family.

  The scales share the exact solver-owned frontier direction and differ only
  in bounded step magnitude.  The response is therefore useful evidence for a
  later coupled line search, but it is not a simultaneous geometry Jacobian.
  """

  baseline_residual_vector: tuple[float, ...]
  candidate_scales: tuple[float, ...]
  candidate_residual_vectors: tuple[tuple[float, ...], ...]
  selected_scale: float | None = None

  def __post_init__(self) -> None:
    baseline = _vector(
      self.baseline_residual_vector,
      'baseline_residual_vector',
    )
    scales = tuple(float(value) for value in self.candidate_scales)
    if (
      not scales
      or any(not isfinite(value) or value <= 0.0 or value > 1.0 for value in scales)
      or any(
        right >= left
        for left, right in zip(scales, scales[1:])
      )
    ):
      raise ValueError(
        'candidate_scales must contain strictly decreasing finite values in (0, 1]'
      )
    ####
    vectors = tuple(
      _vector(value, 'candidate_residual_vector')
      for value in self.candidate_residual_vectors
    )
    if len(vectors) != len(scales):
      raise ValueError(
        'candidate_residual_vectors must align with candidate_scales'
      )
    ####
    selected = self.selected_scale
    if selected is not None:
      selected = float(selected)
      if not isfinite(selected) or selected not in scales:
        raise ValueError(
          'selected_scale must be one of the retained candidate scales'
        )
      ####
    ####
    object.__setattr__(self, 'baseline_residual_vector', baseline)
    object.__setattr__(self, 'candidate_scales', scales)
    object.__setattr__(self, 'candidate_residual_vectors', vectors)
    object.__setattr__(self, 'selected_scale', selected)
  ####

  @property
  def residual_deltas(self) -> tuple[tuple[float, ...], ...]:
    """Return candidate-minus-baseline response in declared normalized units."""

    return tuple(
      tuple(
        after - before
        for before, after in zip(
          self.baseline_residual_vector,
          candidate,
          strict=True,
        )
      )
      for candidate in self.candidate_residual_vectors
    )
  ####

  @property
  def directional_slopes(self) -> tuple[tuple[float, ...], ...]:
    """Return finite-difference response per unit of the bounded step scale."""

    return tuple(
      tuple(value / scale for value in delta)
      for scale, delta in zip(self.candidate_scales, self.residual_deltas, strict=True)
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'response_id': (
        'response.moc.reflected-domain.global-mixed-regime.full-residual-vector-step-v1'
      ),
      'baseline_residual_vector': self.baseline_residual_vector,
      'candidate_scales': self.candidate_scales,
      'candidate_residual_vectors': self.candidate_residual_vectors,
      'residual_deltas': self.residual_deltas,
      'directional_slopes': self.directional_slopes,
      'selected_scale': self.selected_scale,
      'direction_source': 'frontier-residual-exchange-declared-direction-v1',
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest:
  """Explicit dimensioned geometry directions for coupled response probes."""

  source_closure: MocReflectedDomainGlobalPhysicalClosureResult
  geometry_probe_displacements_m: tuple[tuple[float, ...], ...]
  geometry_probe_update_modes: tuple[str, ...] | None = None
  reference_total_temperature_K: float = 1500.0
  downstream_feedback_iterations: int = 2
  maximum_frame_extension_m: float = 0.5
  downstream_options: Mapping[str, Any] | None = None
  frontier_step_options: Mapping[str, Any] | None = None
  two_sided_request_options: Mapping[str, Any] | None = None
  frontier_component_tolerance: float = 1.0e-5
  geometry_direction_mode: str = 'normal-momentum'
  signed_frontier_component_weights: tuple[float, ...] | None = None
  signed_frontier_component_scales: tuple[float, ...] | None = None
  frontier_residual_exchange_options: Mapping[str, Any] | None = None
  consume_characteristic_pressure_correction: bool = False
  characteristic_pressure_correction_options: Mapping[str, Any] | None = None
  recheck_after_characteristic_pressure_correction: bool = False
  require_strict_feedback: bool = False
  use_physical_centerline_boundary_equation: bool = False
  source: str = (
    'research-global-mixed-regime-full-residual-vector-geometry-probe-v1'
  )
  retain_full_solver_graphs: bool = True

  def __post_init__(self) -> None:
    if not isinstance(
      self.source_closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('source_closure must be a typed global physical closure')
    ####
    if (
      isinstance(self.downstream_feedback_iterations, bool)
      or not isinstance(self.downstream_feedback_iterations, int)
      or self.downstream_feedback_iterations < 2
    ):
      raise ValueError('downstream_feedback_iterations must be an integer >= 2')
    ####
    object.__setattr__(
      self,
      'reference_total_temperature_K',
      _positive(self.reference_total_temperature_K, 'reference_total_temperature_K'),
    )
    object.__setattr__(
      self,
      'maximum_frame_extension_m',
      _positive(self.maximum_frame_extension_m, 'maximum_frame_extension_m'),
    )
    object.__setattr__(
      self,
      'frontier_component_tolerance',
      _positive(self.frontier_component_tolerance, 'frontier_component_tolerance'),
    )
    direction_mode = str(self.geometry_direction_mode)
    if direction_mode not in FRONTIER_RESIDUAL_GEOMETRY_DIRECTION_MODES:
      raise ValueError(
        'geometry_direction_mode must be one of '
        f'{FRONTIER_RESIDUAL_GEOMETRY_DIRECTION_MODES}'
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
    object.__setattr__(self, 'geometry_direction_mode', direction_mode)
    directions = tuple(
      tuple(float(value) for value in direction)
      for direction in self.geometry_probe_displacements_m
    )
    if not directions or any(not direction for direction in directions):
      raise ValueError(
        'geometry_probe_displacements_m must contain non-empty directions'
      )
    ####
    if any(
      not isfinite(value)
      for direction in directions
      for value in direction
    ):
      raise ValueError('geometry probe displacements must be finite')
    ####
    if all(
      abs(value) <= 0.0
      for direction in directions
      for value in direction
    ):
      raise ValueError('geometry probes must contain a non-zero direction')
    ####
    if self.geometry_probe_update_modes is None:
      update_modes = tuple('normal' for _ in directions)
    else:
      update_modes = tuple(str(value) for value in self.geometry_probe_update_modes)
    ####
    if len(update_modes) != len(directions):
      raise ValueError(
        'geometry_probe_update_modes must align with geometry probe directions'
      )
    ####
    if any(mode not in {'normal', 'attachment-tangent'} for mode in update_modes):
      raise ValueError(
        "geometry_probe_update_modes must contain only 'normal' or "
        "'attachment-tangent'"
      )
    ####
    for mode, direction in zip(update_modes, directions, strict=True):
      if mode == 'attachment-tangent' and len(direction) != 1:
        raise ValueError(
          'attachment-tangent geometry probes must contain one signed '
          'dimensioned control displacement'
        )
      ####
    ####
    if not isinstance(self.require_strict_feedback, bool):
      raise TypeError('require_strict_feedback must be a bool')
    ####
    if not isinstance(self.use_physical_centerline_boundary_equation, bool):
      raise TypeError(
        'use_physical_centerline_boundary_equation must be a bool'
      )
    ####
    if not isinstance(self.retain_full_solver_graphs, bool):
      raise TypeError('retain_full_solver_graphs must be a bool')
    ####
    if not isinstance(self.consume_characteristic_pressure_correction, bool):
      raise TypeError('consume_characteristic_pressure_correction must be a bool')
    ####
    if not isinstance(
      self.recheck_after_characteristic_pressure_correction,
      bool,
    ):
      raise TypeError(
        'recheck_after_characteristic_pressure_correction must be a bool'
      )
    ####
    if (
      self.consume_characteristic_pressure_correction
      and not self.recheck_after_characteristic_pressure_correction
    ):
      raise ValueError(
        'full residual-vector geometry probes with characteristic pressure '
        'correction require recheck_after_characteristic_pressure_correction=True'
      )
    ####
    object.__setattr__(
      self,
      'characteristic_pressure_correction_options',
      _mapping(
        self.characteristic_pressure_correction_options,
        'characteristic_pressure_correction_options',
      ),
    )
    exchange_options = dict(
      _mapping(
        self.frontier_residual_exchange_options,
        'frontier_residual_exchange_options',
      )
    )
    collisions = tuple(
      key
      for key in (
        'dimensioned_geometry_control_displacements_m',
        'dimensioned_attachment_tangent_displacement_m',
        'dimensioned_geometry_control_packet_fingerprint',
        'dimensioned_geometry_control_frame_id',
        'allow_attachment_tangent_update',
        'allow_simultaneous_dimensioned_controls',
        'try_opposite_direction',
        'retain_non_admitted_trial',
        'geometry_direction_mode',
        'signed_frontier_component_weights',
        'signed_frontier_component_scales',
      )
      if key in exchange_options
    )
    if collisions:
      raise ValueError(
        'frontier_residual_exchange_options cannot override geometry probe '
        'controls: ' + ', '.join(collisions)
      )
    ####
    object.__setattr__(
      self,
      'geometry_probe_displacements_m',
      directions,
    )
    object.__setattr__(self, 'geometry_probe_update_modes', update_modes)
    object.__setattr__(
      self,
      'downstream_options',
      _mapping(self.downstream_options, 'downstream_options'),
    )
    object.__setattr__(
      self,
      'frontier_step_options',
      _mapping(self.frontier_step_options, 'frontier_step_options'),
    )
    object.__setattr__(
      self,
      'two_sided_request_options',
      _mapping(self.two_sided_request_options, 'two_sided_request_options'),
    )
    object.__setattr__(
      self,
      'frontier_residual_exchange_options',
      MappingProxyType(exchange_options),
    )
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        'op.moc.reflected-domain.global-mixed-regime-full-residual-vector-geometry-probe-v1'
      ),
      'source': self.source,
      'source_closure_fingerprint': _fingerprint(self.source_closure),
      'geometry_probe_displacements_m': self.geometry_probe_displacements_m,
      'geometry_probe_update_modes': self.geometry_probe_update_modes,
      'reference_total_temperature_K': self.reference_total_temperature_K,
      'downstream_feedback_iterations': self.downstream_feedback_iterations,
      'maximum_frame_extension_m': self.maximum_frame_extension_m,
      'downstream_options': dict(self.downstream_options or {}),
      'frontier_step_options': dict(self.frontier_step_options or {}),
      'two_sided_request_options': dict(self.two_sided_request_options or {}),
      'frontier_component_tolerance': self.frontier_component_tolerance,
      'geometry_direction_mode': self.geometry_direction_mode,
      'signed_frontier_component_weights': self.signed_frontier_component_weights,
      'signed_frontier_component_scales': self.signed_frontier_component_scales,
      'frontier_residual_exchange_options': dict(
        self.frontier_residual_exchange_options or {}
      ),
      'consume_characteristic_pressure_correction': (
        self.consume_characteristic_pressure_correction
      ),
      'characteristic_pressure_correction_options': dict(
        self.characteristic_pressure_correction_options or {}
      ),
      'recheck_after_characteristic_pressure_correction': (
        self.recheck_after_characteristic_pressure_correction
      ),
      'require_strict_feedback': self.require_strict_feedback,
      'use_physical_centerline_boundary_equation': (
        self.use_physical_centerline_boundary_equation
      ),
      'retain_full_solver_graphs': self.retain_full_solver_graphs,
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeEvidence:
  """Compact proof record retained after a nested physical replay is audited."""

  exchange_request: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest
  exchange_audit_status: str
  exchange_audit_checks: tuple[bool, ...]
  exchange_final_closure_fingerprint: str
  feedback_audit_status: str
  feedback_audit_verified: bool
  feedback_independent_audit_verified: bool
  feedback_source_closure_fingerprint: str
  feedback_residual_vector: tuple[float, ...]

  def __post_init__(self) -> None:
    if not isinstance(
      self.exchange_request,
      MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest,
    ):
      raise TypeError('exchange_request must retain the exact frontier request')
    ####
    checks = tuple(self.exchange_audit_checks)
    if len(checks) != 5 or any(not isinstance(value, bool) for value in checks):
      raise ValueError('exchange_audit_checks must retain five boolean checks')
    ####
    if not all(checks):
      raise ValueError('compact evidence requires a complete exchange audit')
    ####
    for name in ('feedback_audit_verified', 'feedback_independent_audit_verified'):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
      if not getattr(self, name):
        raise ValueError('compact evidence requires a complete feedback audit')
      ####
    ####
    exchange_fingerprint = str(self.exchange_final_closure_fingerprint)
    feedback_fingerprint = str(self.feedback_source_closure_fingerprint)
    if not exchange_fingerprint or exchange_fingerprint != feedback_fingerprint:
      raise ValueError('compact evidence must preserve exact closure lineage')
    ####
    residual = tuple(float(value) for value in self.feedback_residual_vector)
    _vector(residual, 'feedback_residual_vector')
    object.__setattr__(self, 'exchange_audit_status', str(self.exchange_audit_status))
    object.__setattr__(self, 'exchange_audit_checks', checks)
    object.__setattr__(self, 'exchange_final_closure_fingerprint', exchange_fingerprint)
    object.__setattr__(self, 'feedback_audit_status', str(self.feedback_audit_status))
    object.__setattr__(self, 'feedback_source_closure_fingerprint', feedback_fingerprint)
    object.__setattr__(self, 'feedback_residual_vector', residual)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'retention': 'compact-audited-evidence',
      'exchange_request': self.exchange_request.as_report(),
      'exchange_audit_status': self.exchange_audit_status,
      'exchange_audit_checks': self.exchange_audit_checks,
      'exchange_final_closure_fingerprint': self.exchange_final_closure_fingerprint,
      'feedback_audit_status': self.feedback_audit_status,
      'feedback_audit_verified': self.feedback_audit_verified,
      'feedback_independent_audit_verified': self.feedback_independent_audit_verified,
      'feedback_source_closure_fingerprint': self.feedback_source_closure_fingerprint,
      'feedback_residual_vector': self.feedback_residual_vector,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbe:
  """One independently replayed full-vector response to a geometry direction."""

  probe_index: int
  displacements_m: tuple[float, ...]
  exchange: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult | None
  exchange_audit: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit | None
  feedback: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult | None
  feedback_audit: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit | None
  residual_vector: tuple[float, ...]
  update_mode: str = 'normal'
  message: str = ''
  compact_evidence: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeEvidence | None = None

  def __post_init__(self) -> None:
    if (
      isinstance(self.probe_index, bool)
      or not isinstance(self.probe_index, int)
      or self.probe_index < 0
    ):
      raise ValueError('probe_index must be a nonnegative integer')
    ####
    for name, expected in (
      ('exchange', MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult),
      ('exchange_audit', MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit),
      (
        'compact_evidence',
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeEvidence,
      ),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed evidence or None')
      ####
    ####
    has_full_exchange = self.exchange is not None and self.exchange_audit is not None
    has_full_feedback = self.feedback is not None and self.feedback_audit is not None
    compact = self.compact_evidence is not None
    if not compact and (not has_full_exchange or not has_full_feedback):
      raise ValueError('a geometry probe must retain full solver graphs or compact evidence')
    ####
    if compact and any((self.exchange, self.exchange_audit, self.feedback, self.feedback_audit)):
      raise ValueError('compact geometry evidence must release full solver graphs')
    ####
    update_mode = str(self.update_mode)
    if update_mode not in {'normal', 'attachment-tangent'}:
      raise ValueError(
        "update_mode must be 'normal' or 'attachment-tangent'"
      )
    ####
    for name, expected in (
      (
        'feedback',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
      ),
      (
        'feedback_audit',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
      ),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed result or None')
      ####
    ####
    displacements = tuple(float(value) for value in self.displacements_m)
    if not displacements or any(not isfinite(value) for value in displacements):
      raise ValueError('displacements_m must contain finite values')
    ####
    if update_mode == 'attachment-tangent' and len(displacements) != 1:
      raise ValueError(
        'attachment-tangent probes must retain one signed control displacement'
      )
    ####
    residual = tuple(float(value) for value in self.residual_vector)
    if residual:
      _vector(residual, 'residual_vector')
      if not compact and (self.feedback is None or self.feedback_audit is None):
        raise ValueError(
          'a retained probe residual requires feedback and feedback audit'
        )
      ####
      if compact and self.compact_evidence.feedback_residual_vector != residual:
        raise ValueError('compact feedback residual must match the probe residual')
      ####
    ####
    object.__setattr__(self, 'displacements_m', displacements)
    object.__setattr__(self, 'residual_vector', residual)
    object.__setattr__(self, 'update_mode', update_mode)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    if self.compact_evidence is not None:
      return bool(
        all(self.compact_evidence.exchange_audit_checks)
        and self.compact_evidence.feedback_audit_verified
        and self.compact_evidence.feedback_independent_audit_verified
        and self.residual_vector
        and self.compact_evidence.feedback_residual_vector == self.residual_vector
      )
    ####
    return bool(
      self.exchange is not None
      and (self.exchange.converged or self.exchange.probe_completed)
      and self.exchange_audit is not None
      and self.exchange_audit.converged
      and self.feedback is not None
      and self.feedback.feedback_completed
      and self.feedback.independent_audit_verified
      and self.feedback_audit is not None
      and self.feedback_audit.converged
      and self.residual_vector
    )
  ####

  @property
  def frontier_exchange_request(self) -> MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest | None:
    if self.exchange is not None:
      return self.exchange.request
    ####
    return (
      None
      if self.compact_evidence is None
      else self.compact_evidence.exchange_request
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'probe_index': self.probe_index,
      'displacements_m': self.displacements_m,
      'update_mode': self.update_mode,
      'exchange': None if self.exchange is None else self.exchange.as_report(),
      'exchange_audit': (
        None if self.exchange_audit is None else self.exchange_audit.as_report()
      ),
      'feedback': None if self.feedback is None else self.feedback.as_report(),
      'feedback_audit': (
        None
        if self.feedback_audit is None
        else self.feedback_audit.as_report()
      ),
      'residual_vector': self.residual_vector,
      'compact_evidence': (
        None
        if self.compact_evidence is None
        else self.compact_evidence.as_report()
      ),
      'converged': self.converged,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult:
  """Complete research-only response matrix for explicit geometry directions."""

  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeStatus
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest | None
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  baseline_feedback: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult | None = None
  baseline_feedback_audit: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit | None = None
  baseline_residual_vector: tuple[float, ...] = ()
  probes: tuple[MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbe, ...] = ()
  response_matrix_verified: bool = False
  independent_audit_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeStatus,
    ):
      raise TypeError('status must be a typed geometry probe status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest,
    ):
      raise TypeError('request must be a typed geometry probe request')
    ####
    for name, expected in (
      ('source_closure', MocReflectedDomainGlobalPhysicalClosureResult),
      (
        'baseline_feedback',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
      ),
      (
        'baseline_feedback_audit',
        MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
      ),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed result or None')
      ####
    ####
    probes = tuple(self.probes)
    if any(
      not isinstance(
        probe,
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbe,
      )
      for probe in probes
    ):
      raise TypeError('probes must contain typed geometry probes')
    ####
    if tuple(probe.probe_index for probe in probes) != tuple(range(len(probes))):
      raise ValueError('probes must have contiguous zero-based indices')
    ####
    if self.request is not None and tuple(
      probe.update_mode for probe in probes
    ) != self.request.geometry_probe_update_modes[:len(probes)]:
      raise ValueError('probe update modes must match the replay request')
    ####
    baseline = tuple(float(value) for value in self.baseline_residual_vector)
    if baseline:
      _vector(baseline, 'baseline_residual_vector')
    ####
    for name in (
      'response_matrix_verified',
      'independent_audit_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('geometry probes must remain promotion-blocked')
    ####
    object.__setattr__(self, 'baseline_residual_vector', baseline)
    object.__setattr__(self, 'probes', probes)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeStatus
      .CONVERGED_RESEARCH_GEOMETRY_RESPONSE
      and self.baseline_residual_vector
      and self.probes
      and all(probe.converged for probe in self.probes)
      and self.response_matrix_verified
      and self.independent_audit_verified
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        'op.moc.reflected-domain.global-mixed-regime-full-residual-vector-geometry-probe-v1'
      ),
      'status': self.status.value,
      'converged': self.converged,
      'source_closure_fingerprint': _fingerprint(self.source_closure),
      'baseline_feedback': (
        None
        if self.baseline_feedback is None
        else self.baseline_feedback.as_report()
      ),
      'baseline_feedback_audit': (
        None
        if self.baseline_feedback_audit is None
        else self.baseline_feedback_audit.as_report()
      ),
      'baseline_residual_vector': self.baseline_residual_vector,
      'probes': tuple(probe.as_report() for probe in self.probes),
      'response_matrix_verified': self.response_matrix_verified,
      'independent_audit_verified': self.independent_audit_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'request': None if self.request is None else self.request.as_report(),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAudit:
  """Independent replay audit for the geometry response matrix."""

  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult | None
  request_replayed: bool = False
  baseline_replayed: bool = False
  probe_chain_replayed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAuditStatus,
    ):
      raise TypeError('status must be a typed geometry probe audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
    ):
      raise TypeError('candidate must be a typed geometry probe result')
    ####
    for name in (
      'request_replayed',
      'baseline_replayed',
      'probe_chain_replayed',
      'independent_replay_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('geometry probe audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAuditStatus
      .VERIFIED_RESEARCH_GEOMETRY_RESPONSE
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        'op.moc.reflected-domain.global-mixed-regime-full-residual-vector-geometry-probe-v1'
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'baseline_replayed': self.baseline_replayed,
      'probe_chain_replayed': self.probe_chain_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryResponseProposal:
  """Bounded response-space geometry proposal from retained probe columns.

  The proposal solves a regularized least-squares problem in the span of the
  explicitly supplied displacement directions.  It is a research proposal,
  not a claim that the sampled response matrix is the canonical free-boundary
  Jacobian.
  """

  source_response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult
  coefficients: tuple[float, ...]
  displacement_m: tuple[float, ...]
  predicted_residual_vector: tuple[float, ...]
  regularization: float
  coefficient_limit: float
  linear_system_residual: float
  response_rank: int
  geometry_direction_rank: int
  response_mode: str = 'forward-difference'
  geometry_update_mode: str = 'normal'
  response_probe_pairs: tuple[tuple[int, int], ...] = ()

  def __post_init__(self) -> None:
    if not isinstance(
      self.source_response,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
    ):
      raise TypeError('source_response must be a typed geometry probe result')
    ####
    if not self.source_response.converged:
      raise ValueError('source_response must be a converged geometry response')
    ####
    coefficients = tuple(float(value) for value in self.coefficients)
    if any(not isfinite(value) for value in coefficients):
      raise ValueError('coefficients must be finite')
    ####
    displacements = tuple(float(value) for value in self.displacement_m)
    if not displacements or any(not isfinite(value) for value in displacements):
      raise ValueError('displacement_m must contain finite values')
    ####
    predicted = tuple(float(value) for value in self.predicted_residual_vector)
    if len(predicted) != len(self.source_response.baseline_residual_vector):
      raise ValueError('predicted_residual_vector must align with the baseline vector')
    ####
    if any(not isfinite(value) for value in predicted):
      raise ValueError('predicted_residual_vector must be finite')
    ####
    regularization = float(self.regularization)
    if not isfinite(regularization) or regularization <= 0.0:
      raise ValueError('regularization must be finite and positive')
    ####
    coefficient_limit = float(self.coefficient_limit)
    if not isfinite(coefficient_limit) or coefficient_limit <= 0.0:
      raise ValueError('coefficient_limit must be finite and positive')
    ####
    residual = float(self.linear_system_residual)
    if not isfinite(residual) or residual < 0.0:
      raise ValueError('linear_system_residual must be finite and nonnegative')
    ####
    for name, value, maximum in (
      ('response_rank', self.response_rank, len(self.source_response.probes)),
      ('geometry_direction_rank', self.geometry_direction_rank, len(displacements)),
    ):
      if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < 0
        or value > maximum
      ):
        raise ValueError(f'{name} must be an integer in [0, {maximum}]')
      ####
    ####
    response_mode = str(self.response_mode)
    if response_mode not in {'forward-difference', 'centered-difference'}:
      raise ValueError(
        "response_mode must be 'forward-difference' or 'centered-difference'"
      )
    ####
    geometry_update_mode = str(self.geometry_update_mode)
    if geometry_update_mode not in {'normal', 'attachment-tangent'}:
      raise ValueError(
        "geometry_update_mode must be 'normal' or 'attachment-tangent'"
      )
    ####
    if any(
      probe.update_mode != geometry_update_mode
      for probe in self.source_response.probes
    ):
      raise ValueError(
        'geometry_update_mode must match every retained response probe'
      )
    ####
    response_probe_pairs: list[tuple[int, int]] = []
    for pair in self.response_probe_pairs:
      if len(pair) != 2:
        raise ValueError(
          'response_probe_pairs must contain two probe indices per pair'
        )
      ####
      if any(
        isinstance(index, bool) or not isinstance(index, int)
        for index in pair
      ):
        raise ValueError('response_probe_pairs must contain integer indices')
      ####
      response_probe_pairs.append((int(pair[0]), int(pair[1])))
    ####
    response_probe_pairs = tuple(response_probe_pairs)
    if response_mode == 'centered-difference':
      if len(response_probe_pairs) != len(coefficients):
        raise ValueError(
          'centered-difference proposals must retain one probe pair per coefficient'
        )
      ####
      probe_count = len(self.source_response.probes)
      if any(
        left < 0
        or right < 0
        or left >= probe_count
        or right >= probe_count
        or left == right
        for left, right in response_probe_pairs
      ):
        raise ValueError('centered-difference probe pairs must index distinct probes')
      ####
      if len({index for pair in response_probe_pairs for index in pair}) != 2 * len(response_probe_pairs):
        raise ValueError('centered-difference probe pairs must be disjoint')
      ####
      for left, right in response_probe_pairs:
        left_displacement = self.source_response.probes[left].displacements_m
        right_displacement = self.source_response.probes[right].displacements_m
        if left_displacement != tuple(-value for value in right_displacement):
          raise ValueError(
            'centered-difference probe pairs must be equal and opposite'
          )
        ####
        if left_displacement <= right_displacement:
          raise ValueError(
            'centered-difference probe pairs must place the canonical plus '
            'displacement first'
          )
        ####
      ####
    elif response_probe_pairs:
      raise ValueError('forward-difference proposals cannot retain probe pairs')
    elif len(coefficients) != len(self.source_response.probes):
      raise ValueError('forward-difference coefficients must align with probes')
    ####
    object.__setattr__(self, 'coefficients', coefficients)
    object.__setattr__(self, 'displacement_m', displacements)
    object.__setattr__(self, 'predicted_residual_vector', predicted)
    object.__setattr__(self, 'regularization', regularization)
    object.__setattr__(self, 'coefficient_limit', coefficient_limit)
    object.__setattr__(self, 'linear_system_residual', residual)
    object.__setattr__(self, 'response_mode', response_mode)
    object.__setattr__(self, 'geometry_update_mode', geometry_update_mode)
    object.__setattr__(self, 'response_probe_pairs', response_probe_pairs)
  ####

  @property
  def bounded(self) -> bool:
    return bool(
      all(abs(value) <= self.coefficient_limit for value in self.coefficients)
      and all(isfinite(value) for value in self.displacement_m)
    )
  ####

  @property
  def predicted_residual_nonnegative(self) -> bool:
    return all(value >= 0.0 for value in self.predicted_residual_vector)
  ####

  @property
  def predicted_componentwise_non_worsening(self) -> bool:
    baseline = self.source_response.baseline_residual_vector
    return all(
      after <= before + 1.0e-12 * max(1.0, abs(before))
      for before, after in zip(
        baseline,
        self.predicted_residual_vector,
        strict=True,
      )
    )
  ####

  @property
  def predicted_strict_descent(self) -> bool:
    baseline = self.source_response.baseline_residual_vector
    return any(
      after < before - 1.0e-12 * max(1.0, abs(before))
      for before, after in zip(
        baseline,
        self.predicted_residual_vector,
        strict=True,
      )
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'proposal_id': (
        'proposal.moc.reflected-domain.global-mixed-regime.'
        'full-residual-vector-geometry-response-v1'
      ),
      'source_response_status': self.source_response.status.value,
      'source_response_baseline_residual_vector': (
        self.source_response.baseline_residual_vector
      ),
      'coefficients': self.coefficients,
      'displacement_m': self.displacement_m,
      'predicted_residual_vector': self.predicted_residual_vector,
      'regularization': self.regularization,
      'coefficient_limit': self.coefficient_limit,
      'linear_system_residual': self.linear_system_residual,
      'response_rank': self.response_rank,
      'geometry_direction_rank': self.geometry_direction_rank,
      'response_mode': self.response_mode,
      'geometry_update_mode': self.geometry_update_mode,
      'response_probe_pairs': self.response_probe_pairs,
      'bounded': self.bounded,
      'predicted_residual_nonnegative': self.predicted_residual_nonnegative,
      'predicted_componentwise_non_worsening': (
        self.predicted_componentwise_non_worsening
      ),
      'predicted_strict_descent': self.predicted_strict_descent,
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


def _solve_regularized_response_coefficients(
  baseline: tuple[float, ...],
  deltas: tuple[tuple[float, ...], ...],
  regularization: float,
  coefficient_limit: float,
) -> tuple[tuple[float, ...], float]:
  """Solve a small bounded normal system without introducing a numeric dependency."""

  count = len(deltas)
  matrix = [
    [
      sum(left[channel] * right[channel] for channel in range(len(baseline)))
      + (regularization if row == column else 0.0)
      for column, right in enumerate(deltas)
    ]
    for row, left in enumerate(deltas)
  ]
  rhs = [
    -sum(delta[channel] * baseline[channel] for channel in range(len(baseline)))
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
      raise ValueError('response normal system is singular')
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
    max(-coefficient_limit, min(coefficient_limit, augmented[index][-1]))
    for index in range(count)
  )
  residual = sqrt(
    sum(
      (
        sum(matrix[row][column] * coefficients[column] for column in range(count))
        - rhs[row]
      ) ** 2
      for row in range(count)
    )
  )
  return coefficients, residual
####


def _response_matrix_rank(
  vectors: tuple[tuple[float, ...], ...],
) -> int:
  """Estimate independent-column rank with scale-aware Gram-Schmidt."""

  basis: list[list[float]] = []
  for vector in vectors:
    work = [float(value) for value in vector]
    original_scale = max((abs(value) for value in work), default=0.0)
    tolerance = 1.0e-10 * max(original_scale, 1.0e-300)
    for prior in basis:
      projection = sum(value * reference for value, reference in zip(work, prior, strict=True))
      for index, reference in enumerate(prior):
        work[index] -= projection * reference
      ####
    ####
    norm = sqrt(sum(value * value for value in work))
    if norm <= tolerance:
      continue
    ####
    basis.append([value / norm for value in work])
  ####
  return len(basis)
####


def _centered_response_columns(
  probes: tuple[MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbe, ...],
) -> tuple[
  tuple[tuple[float, ...], ...],
  tuple[tuple[float, ...], ...],
  tuple[tuple[int, int], ...],
]:
  """Build centered residual columns from explicitly paired probes.

  Each retained pair must use equal and opposite dimensioned geometry
  displacements.  The first member of a pair is chosen deterministically by
  lexicographic displacement order, so the resulting coefficient sign and
  replay fingerprint do not depend on caller ordering.
  """

  used: set[int] = set()
  directions: list[tuple[float, ...]] = []
  deltas: list[tuple[float, ...]] = []
  pairs: list[tuple[int, int]] = []
  for probe_index, probe in enumerate(probes):
    if probe_index in used:
      continue
    ####
    opposite = tuple(-value for value in probe.displacements_m)
    matches = tuple(
      index
      for index, candidate in enumerate(probes)
      if index not in used
      and index != probe_index
      and candidate.displacements_m == opposite
    )
    if not matches:
      raise ValueError(
        'centered-difference response requires an equal-and-opposite probe '
        f'for probe index {probe_index}'
      )
    ####
    opposite_index = matches[0]
    current = probe
    other = probes[opposite_index]
    if current.update_mode != other.update_mode:
      raise ValueError(
        'centered-difference response pairs must use the same geometry update mode'
      )
    ####
    if other.displacements_m > current.displacements_m:
      plus_index, minus_index = opposite_index, probe_index
      plus, minus = other, current
    else:
      plus_index, minus_index = probe_index, opposite_index
      plus, minus = current, other
    ####
    used.update((probe_index, opposite_index))
    pairs.append((plus_index, minus_index))
    directions.append(plus.displacements_m)
    deltas.append(tuple(
      0.5 * (plus_value - minus_value)
      for plus_value, minus_value in zip(
        plus.residual_vector,
        minus.residual_vector,
        strict=True,
      )
    ))
  ####
  return tuple(directions), tuple(deltas), tuple(pairs)
####


def build_reflected_domain_global_mixed_regime_full_residual_vector_geometry_response_proposal(
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  *,
  regularization: float = 1.0e-8,
  coefficient_limit: float = 1.0,
  centered_difference: bool = False,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryResponseProposal:
  """Build a bounded response-space proposal from independent probe columns."""

  if not isinstance(
    response,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  ):
    raise TypeError('response must be a typed geometry probe result')
  ####
  if not response.converged:
    raise ValueError('response must be converged before building a proposal')
  ####
  if not isinstance(centered_difference, bool):
    raise TypeError('centered_difference must be a bool')
  ####
  regularization = _positive(regularization, 'regularization')
  coefficient_limit = _positive(coefficient_limit, 'coefficient_limit')
  probes = response.probes
  geometry_update_modes = tuple(probe.update_mode for probe in probes)
  if len(set(geometry_update_modes)) != 1:
    raise ValueError(
      'response proposals cannot mix normal and attachment-tangent probes'
    )
  ####
  geometry_update_mode = geometry_update_modes[0]
  displacement_length = len(probes[0].displacements_m)
  if any(
    len(probe.displacements_m) != displacement_length
    or len(probe.residual_vector) != len(response.baseline_residual_vector)
    for probe in probes
  ):
    raise ValueError('probe columns must have aligned geometry and residual dimensions')
  ####
  if centered_difference:
    directions, deltas, probe_pairs = _centered_response_columns(probes)
    response_mode = 'centered-difference'
  else:
    directions = tuple(probe.displacements_m for probe in probes)
    deltas = tuple(
      tuple(
        after - before
        for before, after in zip(
          response.baseline_residual_vector,
          probe.residual_vector,
          strict=True,
        )
      )
      for probe in probes
    )
    probe_pairs = ()
    response_mode = 'forward-difference'
  ####
  response_rank = _response_matrix_rank(deltas)
  geometry_direction_rank = _response_matrix_rank(
    directions
  )
  coefficients, linear_system_residual = _solve_regularized_response_coefficients(
    response.baseline_residual_vector,
    deltas,
    regularization,
    coefficient_limit,
  )
  displacement = tuple(
    sum(
      coefficient * direction[coordinate]
      for coefficient, direction in zip(coefficients, directions, strict=True)
    )
    for coordinate in range(displacement_length)
  )
  predicted = tuple(
    baseline_value
    + sum(
      coefficient * delta[channel]
      for coefficient, delta in zip(coefficients, deltas, strict=True)
    )
    for channel, baseline_value in enumerate(response.baseline_residual_vector)
  )
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryResponseProposal(
    source_response=response,
    coefficients=coefficients,
    displacement_m=displacement,
    predicted_residual_vector=predicted,
    regularization=regularization,
    coefficient_limit=coefficient_limit,
    linear_system_residual=linear_system_residual,
    response_rank=response_rank,
    geometry_direction_rank=geometry_direction_rank,
    response_mode=response_mode,
    geometry_update_mode=geometry_update_mode,
    response_probe_pairs=probe_pairs,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchRequest:
  """Controls for evaluating a response-space proposal at bounded scales."""

  response_request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest
  line_search_scales: tuple[float, ...] = (1.0, 0.5, 0.25, 0.1)
  regularization: float = 1.0e-8
  coefficient_limit: float = 1.0
  minimum_response_rank: int = 1
  centered_difference: bool = False
  allow_norm_descent: bool = False
  source: str = (
    'research-global-mixed-regime-full-residual-vector-geometry-line-search-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.response_request,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest,
    ):
      raise TypeError('response_request must be a typed geometry probe request')
    ####
    scales = tuple(float(value) for value in self.line_search_scales)
    if (
      not scales
      or any(not isfinite(value) or value <= 0.0 or value > 1.0 for value in scales)
      or any(
        right >= left
        for left, right in zip(scales, scales[1:])
      )
    ):
      raise ValueError(
        'line_search_scales must contain strictly decreasing finite values in (0, 1]'
      )
    ####
    object.__setattr__(self, 'line_search_scales', scales)
    object.__setattr__(self, 'regularization', _positive(self.regularization, 'regularization'))
    object.__setattr__(self, 'coefficient_limit', _positive(self.coefficient_limit, 'coefficient_limit'))
    if (
      isinstance(self.minimum_response_rank, bool)
      or not isinstance(self.minimum_response_rank, int)
      or self.minimum_response_rank < 1
    ):
      raise ValueError('minimum_response_rank must be a positive integer')
    ####
    if not isinstance(self.centered_difference, bool):
      raise TypeError('centered_difference must be a bool')
    ####
    if not isinstance(self.allow_norm_descent, bool):
      raise TypeError('allow_norm_descent must be a bool')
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
        'op.moc.reflected-domain.global-mixed-regime.'
        'full-residual-vector-geometry-line-search-v1'
      ),
      'source': self.source,
      'response_request': self.response_request.as_report(),
      'line_search_scales': self.line_search_scales,
      'regularization': self.regularization,
      'coefficient_limit': self.coefficient_limit,
      'minimum_response_rank': self.minimum_response_rank,
      'centered_difference': self.centered_difference,
      'allow_norm_descent': self.allow_norm_descent,
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult:
  """Result of a proposal-driven complete-vector geometry line search."""

  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchStatus
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchRequest | None
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult | None = None
  proposal: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryResponseProposal | None = None
  candidate_response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult | None = None
  selected_scale: float | None = None
  componentwise_non_worsening: bool = False
  strict_descent: bool = False
  strict_norm_descent: bool = False
  admitted: bool = False
  independent_audit_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchStatus,
    ):
      raise TypeError('status must be a typed geometry line-search status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchRequest,
    ):
      raise TypeError('request must be a typed geometry line-search request')
    ####
    for name, expected in (
      (
        'response',
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
      ),
      (
        'proposal',
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryResponseProposal,
      ),
      (
        'candidate_response',
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
      ),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed result or None')
      ####
    ####
    if self.selected_scale is not None:
      selected = float(self.selected_scale)
      if (
        not isfinite(selected)
        or selected <= 0.0
        or selected > 1.0
        or self.request is None
        or selected not in self.request.line_search_scales
      ):
        raise ValueError('selected_scale must be one of the requested scales')
      ####
      object.__setattr__(self, 'selected_scale', selected)
    ####
    for name in (
      'componentwise_non_worsening',
      'strict_descent',
      'strict_norm_descent',
      'admitted',
      'independent_audit_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.admitted:
      componentwise_admission = bool(
        self.componentwise_non_worsening and self.strict_descent
      )
      norm_admission = bool(
        self.request is not None
        and self.request.allow_norm_descent
        and self.strict_norm_descent
      )
      if not (
        self.response is not None
        and self.proposal is not None
        and self.candidate_response is not None
        and self.selected_scale is not None
        and (componentwise_admission or norm_admission)
      ):
        raise ValueError(
          'admitted line searches require a complete component-wise or '
          'explicit norm-descent candidate'
        )
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('geometry line search must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchStatus
      .CONVERGED_RESEARCH_GEOMETRY_LINE_SEARCH
      and self.admitted
      and self.independent_audit_verified
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        'op.moc.reflected-domain.global-mixed-regime.'
        'full-residual-vector-geometry-line-search-v1'
      ),
      'status': self.status.value,
      'converged': self.converged,
      'request': None if self.request is None else self.request.as_report(),
      'response': None if self.response is None else self.response.as_report(),
      'proposal': None if self.proposal is None else self.proposal.as_report(),
      'candidate_response': (
        None
        if self.candidate_response is None
        else self.candidate_response.as_report()
      ),
      'selected_scale': self.selected_scale,
      'componentwise_non_worsening': self.componentwise_non_worsening,
      'strict_descent': self.strict_descent,
      'strict_norm_descent': self.strict_norm_descent,
      'admitted': self.admitted,
      'independent_audit_verified': self.independent_audit_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAudit:
  """Independent replay audit for a proposal-driven line search."""

  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult | None
  request_replayed: bool = False
  response_replayed: bool = False
  proposal_replayed: bool = False
  candidate_replayed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAuditStatus,
    ):
      raise TypeError('status must be a typed geometry line-search audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult,
    ):
      raise TypeError('candidate must be a typed geometry line-search result')
    ####
    for name in (
      'request_replayed',
      'response_replayed',
      'proposal_replayed',
      'candidate_replayed',
      'independent_replay_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('geometry line-search audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAuditStatus
      .VERIFIED_RESEARCH_GEOMETRY_LINE_SEARCH
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        'op.moc.reflected-domain.global-mixed-regime.'
        'full-residual-vector-geometry-line-search-v1'
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'response_replayed': self.response_replayed,
      'proposal_replayed': self.proposal_replayed,
      'candidate_replayed': self.candidate_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'message': self.message,
    }
  ####
####


def _geometry_line_search_failure(
  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchRequest | None = None,
  response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult | None = None,
  proposal: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryResponseProposal | None = None,
  candidate_response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult | None = None,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult:
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult(
    status=status,
    request=request,
    response=response,
    proposal=proposal,
    candidate_response=candidate_response,
    message=message,
  )
####


def run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_line_search(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchRequest,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult:
  """Consume a response-space proposal through bounded full-vector trials."""

  status_type = (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchStatus
  )
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchRequest,
  ):
    return _geometry_line_search_failure(
      status_type.INVALID_INPUT,
      'request must be a typed geometry line-search request',
    )
  ####
  response = run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_probe(
    request.response_request
  )
  if not response.converged:
    return _geometry_line_search_failure(
      status_type.PROBE_FAILURE,
      'geometry line search baseline response was not independently converged',
      request=request,
      response=response,
    )
  ####
  try:
    proposal = (
      build_reflected_domain_global_mixed_regime_full_residual_vector_geometry_response_proposal(
        response,
        regularization=request.regularization,
        coefficient_limit=request.coefficient_limit,
        centered_difference=request.centered_difference,
      )
    )
    if proposal.response_rank < request.minimum_response_rank:
      raise ValueError(
        'retained response rank '
        f'{proposal.response_rank} is below the requested minimum '
        f'{request.minimum_response_rank}'
      )
    ####
    candidate_directions = tuple(
      tuple(scale * value for value in proposal.displacement_m)
      for scale in request.line_search_scales
    )
    candidate_request = replace(
      request.response_request,
      geometry_probe_displacements_m=candidate_directions,
      geometry_probe_update_modes=tuple(
        proposal.geometry_update_mode for _ in candidate_directions
      ),
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return _geometry_line_search_failure(
      status_type.PROPOSAL_FAILURE,
      f'geometry response proposal failed closed: {error}',
      request=request,
      response=response,
    )
  ####
  candidate_response = run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_probe(
    candidate_request
  )
  if not candidate_response.converged:
    return _geometry_line_search_failure(
      status_type.CANDIDATE_FAILURE,
      'proposal-driven geometry candidates did not all retain independently '
      'audited full-vector responses',
      request=request,
      response=response,
      proposal=proposal,
      candidate_response=candidate_response,
    )
  ####
  baseline = response.baseline_residual_vector
  comparisons = tuple(
    _componentwise_comparison(baseline, probe.residual_vector)
    for probe in candidate_response.probes
  )
  admitted_index = next(
    (
      index
      for index, (non_worsening, strict) in enumerate(comparisons)
      if non_worsening and strict
    ),
    None,
  )
  selected_index = admitted_index
  if selected_index is None:
    selected_index = min(
      range(len(candidate_response.probes)),
      key=lambda index: _residual_vector_norm(
        candidate_response.probes[index].residual_vector
      ),
    )
  ####
  selected_non_worsening, selected_strict = comparisons[selected_index]
  selected_norm_descent = _strict_norm_descent(
    baseline,
    candidate_response.probes[selected_index].residual_vector,
  )
  admitted = bool(
    admitted_index is not None
    or (request.allow_norm_descent and selected_norm_descent)
  )
  if (
    admitted
    and request.allow_norm_descent
    and selected_norm_descent
    and not (selected_non_worsening and selected_strict)
  ):
    message = (
      'proposal-driven geometry direction was retained under the explicit '
      'research-only complete residual norm-descent policy; component-wise '
      'admission remains open'
    )
  elif admitted:
    message = (
      'proposal-driven geometry direction was admitted by every complete '
      'residual channel'
    )
  else:
    message = (
      'proposal-driven geometry line search retained its best complete '
      'candidate but rejected it because at least one residual channel '
      'worsened, norm descent was not enabled, or no strict descent was '
      'demonstrated'
    )
  ####
  independent = bool(
    response.independent_audit_verified
    and candidate_response.independent_audit_verified
  )
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult(
    status=(
      status_type.CONVERGED_RESEARCH_GEOMETRY_LINE_SEARCH
      if admitted
      else status_type.RESIDUAL_ADMISSION_FAILURE
    ),
    request=request,
    response=response,
    proposal=proposal,
    candidate_response=candidate_response,
    selected_scale=request.line_search_scales[selected_index],
    componentwise_non_worsening=selected_non_worsening,
    strict_descent=selected_strict,
    strict_norm_descent=selected_norm_descent,
    admitted=admitted,
    independent_audit_verified=independent,
    message=message,
  )
####


def audit_reflected_domain_global_mixed_regime_full_residual_vector_geometry_line_search(
  result: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAudit:
  """Replay and compare proposal, candidates, and admission flags."""

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAuditStatus
  )
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      message='result must be a typed geometry line-search result',
    )
  ####
  if result.request is None:
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAudit(
      status=audit_status.INVALID_INPUT,
      candidate=result,
      message='geometry line-search result retains no request for replay',
    )
  ####
  try:
    replay = (
      run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_line_search(
        result.request
      )
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      message=f'geometry line-search replay raised: {error}',
    )
  ####
  request_replayed = bool(
    replay.request is not None
    and replay.request.as_report() == result.request.as_report()
  )
  response_replayed = bool(
    (replay.response is None)
    if result.response is None
    else replay.response is not None
    and replay.response.as_report() == result.response.as_report()
  )
  proposal_replayed = bool(
    (replay.proposal is None)
    if result.proposal is None
    else replay.proposal is not None
    and replay.proposal.as_report() == result.proposal.as_report()
  )
  candidate_replayed = bool(
    (replay.candidate_response is None)
    if result.candidate_response is None
    else replay.candidate_response is not None
    and replay.candidate_response.as_report() == result.candidate_response.as_report()
  )
  independent = bool(
    request_replayed
    and response_replayed
    and proposal_replayed
    and candidate_replayed
    and replay.status is result.status
    and replay.selected_scale == result.selected_scale
    and replay.componentwise_non_worsening == result.componentwise_non_worsening
    and replay.strict_descent == result.strict_descent
    and replay.strict_norm_descent == result.strict_norm_descent
    and replay.admitted == result.admitted
    and replay.independent_audit_verified == result.independent_audit_verified
    and replay.chain_promotion_blocked
    and not replay.production_claim_allowed
  )
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryLineSearchAudit(
    status=(
      audit_status.VERIFIED_RESEARCH_GEOMETRY_LINE_SEARCH
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    request_replayed=request_replayed,
    response_replayed=response_replayed,
    proposal_replayed=proposal_replayed,
    candidate_replayed=candidate_replayed,
    independent_replay_verified=independent,
    message=(
      'independent replay reproduced the proposal, candidate response matrix, '
      'and complete-vector admission decision'
      if independent
      else 'independent replay did not reproduce the geometry line search'
    ),
  )
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest | None = None,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None,
  final_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None,
  iterations: tuple[MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureIteration, ...] = (),
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult:
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult(
    status=status,
    request=request,
    source_closure=source_closure,
    final_closure=final_closure,
    iterations=iterations,
    full_vector_chain_verified=False,
    full_vector_admission_verified=False,
    independent_audit_verified=False,
    message=message,
  )
####


def _geometry_probe_full_request(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest:
  """Build the shared feedback controls for one geometry-response probe run."""

  exchange_options = dict(request.frontier_residual_exchange_options or {})
  exchange_options.update({
    'geometry_direction_mode': request.geometry_direction_mode,
    'signed_frontier_component_weights': (
      request.signed_frontier_component_weights
    ),
    'signed_frontier_component_scales': request.signed_frontier_component_scales,
  })
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest(
    source_closure=request.source_closure,
    reference_total_temperature_K=request.reference_total_temperature_K,
    downstream_feedback_iterations=request.downstream_feedback_iterations,
    maximum_frame_extension_m=request.maximum_frame_extension_m,
    downstream_options=dict(request.downstream_options or {}),
    frontier_step_options=dict(request.frontier_step_options or {}),
    two_sided_request_options=dict(request.two_sided_request_options or {}),
    frontier_component_tolerance=request.frontier_component_tolerance,
    frontier_residual_exchange_options=exchange_options,
    consume_characteristic_pressure_correction=(
      request.consume_characteristic_pressure_correction
    ),
    characteristic_pressure_correction_options=(
      dict(request.characteristic_pressure_correction_options or {})
      if request.consume_characteristic_pressure_correction
      else None
    ),
    recheck_after_characteristic_pressure_correction=(
      request.recheck_after_characteristic_pressure_correction
    ),
    full_residual_vector_require_strict_feedback=request.require_strict_feedback,
    use_physical_centerline_boundary_equation=(
      request.use_physical_centerline_boundary_equation
    ),
  )
####


def _compact_geometry_probe_evidence(
  exchange: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult,
  exchange_audit: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit,
  feedback: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult,
  feedback_audit: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit,
  residual_vector: tuple[float, ...],
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeEvidence:
  """Retain audit facts and shared source lineage, then release solved fields."""

  if (
    exchange.request is None
    or exchange.final_closure is None
    or exchange_audit.candidate is not exchange
    or not exchange_audit.converged
    or feedback.request is None
    or not feedback.iterations
    or feedback_audit.candidate is not feedback
    or not feedback_audit.converged
    or not feedback.independent_audit_verified
    or feedback.request.source_closure is not exchange.final_closure
    or feedback.iterations[-1].aggregate_residual_vector != residual_vector
  ):
    raise ValueError('cannot compact geometry evidence before exact nested audits pass')
  ####
  closure_fingerprint = _fingerprint(exchange.final_closure)
  feedback_source_fingerprint = _fingerprint(feedback.request.source_closure)
  if (
    closure_fingerprint is None
    or closure_fingerprint != feedback_source_fingerprint
  ):
    raise ValueError('compact geometry evidence lost exact feedback source lineage')
  ####
  audit_checks = (
    exchange_audit.request_replayed,
    exchange_audit.packet_replayed,
    exchange_audit.update_replayed,
    exchange_audit.response_replayed,
    exchange_audit.independent_exchange_verified,
  )
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeEvidence(
    exchange_request=exchange.request,
    exchange_audit_status=exchange_audit.status.value,
    exchange_audit_checks=audit_checks,
    exchange_final_closure_fingerprint=closure_fingerprint,
    feedback_audit_status=feedback_audit.status.value,
    feedback_audit_verified=feedback_audit.converged,
    feedback_independent_audit_verified=feedback.independent_audit_verified,
    feedback_source_closure_fingerprint=feedback_source_fingerprint,
    feedback_residual_vector=residual_vector,
  )
####


def _geometry_probe_failure(
  status: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest | None = None,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None,
  baseline_feedback: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult | None = None,
  baseline_feedback_audit: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit | None = None,
  baseline_residual_vector: tuple[float, ...] = (),
  probes: tuple[MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbe, ...] = (),
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult:
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult(
    status=status,
    request=request,
    source_closure=source_closure,
    baseline_feedback=baseline_feedback,
    baseline_feedback_audit=baseline_feedback_audit,
    baseline_residual_vector=baseline_residual_vector,
    probes=probes,
    response_matrix_verified=False,
    independent_audit_verified=False,
    message=message,
  )
####


def run_reflected_domain_global_mixed_regime_full_residual_vector_geometry_probe(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult:
  """Run independent dimensioned geometry probes through the full vector.

  The supplied displacement directions are never silently accepted as a solver
  update.  Each direction is replayed through the exact frontier exchange,
  fresh coupled feedback, and nested audits; a non-admitted local trial can be
  retained only as an explicit research probe.
  """

  status_type = MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeRequest,
  ):
    return _geometry_probe_failure(
      status_type.INVALID_INPUT,
      'request must be a typed full-vector geometry probe request',
    )
  ####
  full_request = _geometry_probe_full_request(request)
  try:
    baseline, baseline_audit, baseline_vector = _run_fresh_feedback(
      full_request,
      request.source_closure,
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return _geometry_probe_failure(
      status_type.BASELINE_FAILURE,
      f'geometry probe baseline failed: {error}',
      request=request,
      source_closure=request.source_closure,
    )
  ####
  baseline_item = baseline.iterations[-1]
  frontier = baseline_item.source_frontier_step
  handoff = baseline_item.boundary_state_feedback.handoff
  target_closure = (
    None
    if handoff is None
    or handoff.boundary_feedback_run is None
    or not handoff.boundary_feedback_run.iterations
    else handoff.boundary_feedback_run.iterations[-1].source_closure
  )
  if frontier is None or target_closure is None or frontier.closure is not target_closure:
    return _geometry_probe_failure(
      status_type.BASELINE_FAILURE,
      'geometry probe baseline did not retain exact frontier/handoff closure lineage',
      request=request,
      source_closure=request.source_closure,
      baseline_feedback=baseline,
      baseline_feedback_audit=baseline_audit,
      baseline_residual_vector=baseline_vector,
    )
  ####
  try:
    source_packet = build_reflected_domain_global_mixed_regime_frontier_residual_packet(
      frontier
    )
    baseline_closure = baseline.final_closure
    baseline_fingerprint = _fingerprint(baseline_closure)
    if baseline_fingerprint is None:
      raise ValueError('geometry probe baseline retained no final closure fingerprint')
    ####
    control = MocReflectedDomainGlobalMixedRegimeFullResidualVectorControl(
      channel_names=(
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS
        if full_request.use_physical_centerline_boundary_equation
        else MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS
      ),
      residual_vector=baseline_vector,
      source_closure_fingerprint=baseline_fingerprint,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _geometry_probe_failure(
      status_type.BASELINE_FAILURE,
      f'geometry probe baseline packet failed: {error}',
      request=request,
      source_closure=request.source_closure,
      baseline_feedback=baseline,
      baseline_feedback_audit=baseline_audit,
      baseline_residual_vector=baseline_vector,
    )
  ####
  probes: list[MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbe] = []
  for probe_index, displacements in enumerate(request.geometry_probe_displacements_m):
    update_mode = request.geometry_probe_update_modes[probe_index]
    options = dict(request.frontier_residual_exchange_options or {})
    options.update({
      'geometry_direction_mode': request.geometry_direction_mode,
      'signed_frontier_component_weights': (
        request.signed_frontier_component_weights
      ),
      'signed_frontier_component_scales': request.signed_frontier_component_scales,
      'line_search_scales': (1.0,),
      'try_opposite_direction': False,
      'allow_attachment_tangent_update': update_mode == 'attachment-tangent',
      'retain_non_admitted_trial': True,
      'dimensioned_geometry_control_packet_fingerprint': source_packet.fingerprint,
      'dimensioned_geometry_control_frame_id': FRONTIER_RESIDUAL_FRAME_ID,
    })
    if update_mode == 'attachment-tangent':
      options['dimensioned_attachment_tangent_displacement_m'] = displacements[0]
    else:
      options['dimensioned_geometry_control_displacements_m'] = displacements
    ####
    try:
      exchange = run_reflected_domain_global_mixed_regime_frontier_residual_exchange(
        MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest(
          source_frontier_step=frontier,
          target_closure=target_closure,
          reference_total_temperature_K=request.reference_total_temperature_K,
          full_residual_vector_control=control,
          **options,
        )
      )
      exchange_audit = (
        audit_reflected_domain_global_mixed_regime_frontier_residual_exchange(
          exchange
        )
      )
      if (
        not (exchange.converged or exchange.probe_completed)
        or not exchange_audit.converged
        or exchange.final_closure is None
      ):
        raise RuntimeError(
          'dimensioned geometry response did not retain an independently '
          f'audited trial: {exchange.message}'
        )
      ####
      feedback, feedback_audit, residual_vector = _run_fresh_feedback(
        full_request,
        exchange.final_closure,
      )
      if request.retain_full_solver_graphs:
        probe = MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbe(
          probe_index=probe_index,
          displacements_m=displacements,
          exchange=exchange,
          exchange_audit=exchange_audit,
          feedback=feedback,
          feedback_audit=feedback_audit,
          residual_vector=residual_vector,
          update_mode=update_mode,
          message=(
            f'dimensioned {update_mode} direction was independently replayed through '
            'the complete residual vector; no geometry update was promoted'
          ),
        )
      else:
        compact_evidence = _compact_geometry_probe_evidence(
          exchange,
          exchange_audit,
          feedback,
          feedback_audit,
          residual_vector,
        )
        probe = MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbe(
          probe_index=probe_index,
          displacements_m=displacements,
          exchange=None,
          exchange_audit=None,
          feedback=None,
          feedback_audit=None,
          residual_vector=residual_vector,
          update_mode=update_mode,
          message=(
            f'dimensioned {update_mode} direction passed nested replay; '
            'compact audit evidence retained and solved field graphs released'
          ),
          compact_evidence=compact_evidence,
        )
      ####
      probes.append(probe)
      if not request.retain_full_solver_graphs:
        del exchange, exchange_audit, feedback, feedback_audit, probe
      ####
    except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
      return _geometry_probe_failure(
        status_type.PROBE_FAILURE,
        f'geometry probe {probe_index} failed: {error}',
        request=request,
        source_closure=request.source_closure,
        baseline_feedback=baseline,
        baseline_feedback_audit=baseline_audit,
        baseline_residual_vector=baseline_vector,
        probes=tuple(probes),
      )
    ####
  ####
  probes_tuple = tuple(probes)
  response_matrix_verified = bool(
    len(probes_tuple) == len(request.geometry_probe_displacements_m)
    and probes_tuple
    and all(probe.residual_vector for probe in probes_tuple)
    and all(probe.converged for probe in probes_tuple)
  )
  nested_audits_verified = bool(
    baseline_audit.converged
    and all(
      (
        all(probe.compact_evidence.exchange_audit_checks)
        and probe.compact_evidence.feedback_audit_verified
        and probe.compact_evidence.feedback_independent_audit_verified
      )
      if probe.compact_evidence is not None
      else probe.exchange_audit is not None
      and probe.exchange_audit.candidate is probe.exchange
      and probe.exchange_audit.converged
      and probe.feedback_audit is not None
      and probe.feedback_audit.candidate is probe.feedback
      and probe.feedback_audit.converged
      for probe in probes_tuple
    )
  )
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult(
    status=(
      status_type.CONVERGED_RESEARCH_GEOMETRY_RESPONSE
      if response_matrix_verified
      else status_type.PROBE_FAILURE
    ),
    request=request,
    source_closure=request.source_closure,
    baseline_feedback=baseline,
    baseline_feedback_audit=baseline_audit,
    baseline_residual_vector=baseline_vector,
    probes=probes_tuple,
    response_matrix_verified=response_matrix_verified,
    independent_audit_verified=nested_audits_verified,
    message=(
      'independent dimensioned geometry directions produced complete residual '
      'response columns; canonical coupled closure remains open'
      if response_matrix_verified
      else 'geometry response matrix remained open and was not promoted'
    ),
  )
####


def audit_reflected_domain_global_mixed_regime_full_residual_vector_geometry_probe(
  result: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAudit:
  """Verify nested independent replays and the composed geometry matrix.

  Every retained column already contains independently replayed frontier and
  joint-feedback audits. Re-running the whole request here would retain a
  second set of physical fields at once, although the matrix operation only
  combines the audited residual vectors. Verify the exact request-to-column
  mapping, nested audit candidates, shared frontier lineage, and residual
  composition without duplicating that expensive solver graph.
  """

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAuditStatus
  )
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      message='result must be a typed geometry probe result',
    )
  ####
  if result.request is None:
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAudit(
      status=audit_status.INVALID_INPUT,
      candidate=result,
      message='geometry probe result retains no request for replay',
    )
  ####
  request = result.request
  probes = result.probes
  baseline = result.baseline_feedback
  baseline_audit = result.baseline_feedback_audit
  request_replayed = bool(
    result.source_closure is request.source_closure
    and len(probes) == len(request.geometry_probe_displacements_m)
    and tuple(probe.displacements_m for probe in probes)
    == request.geometry_probe_displacements_m
    and tuple(probe.update_mode for probe in probes)
    == request.geometry_probe_update_modes
    and tuple(probe.probe_index for probe in probes)
    == tuple(range(len(probes)))
  )
  matrix_replayed = bool(
    request_replayed
    and probes
    and all(
      probe.converged
      and len(probe.residual_vector) == len(result.baseline_residual_vector)
      for probe in probes
    )
  )
  baseline_replayed = bool(
    baseline is not None
    and baseline_audit is not None
    and baseline_audit.candidate is baseline
    and baseline_audit.converged
    and baseline.independent_audit_verified
    and baseline.source_closure is request.source_closure
    and baseline.iterations
    and baseline.iterations[-1].aggregate_residual_vector
    == result.baseline_residual_vector
  )
  baseline_item = (
    None if baseline is None or not baseline.iterations else baseline.iterations[-1]
  )
  baseline_frontier = (
    None if baseline_item is None else baseline_item.source_frontier_step
  )
  baseline_handoff = (
    None
    if baseline_item is None or baseline_item.boundary_state_feedback is None
    else baseline_item.boundary_state_feedback.handoff
  )
  baseline_target_closure = (
    None
    if baseline_handoff is None
    or baseline_handoff.boundary_feedback_run is None
    or not baseline_handoff.boundary_feedback_run.iterations
    else baseline_handoff.boundary_feedback_run.iterations[-1].source_closure
  )

  def probe_nested_chain_replayed(
    probe: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbe,
  ) -> bool:
    evidence = probe.compact_evidence
    if evidence is not None:
      exchange_request = evidence.exchange_request
      return bool(
        probe.converged
        and all(evidence.exchange_audit_checks)
        and evidence.feedback_audit_verified
        and evidence.feedback_independent_audit_verified
        and exchange_request.source_frontier_step is baseline_frontier
        and exchange_request.target_closure is baseline_target_closure
        and evidence.exchange_final_closure_fingerprint
        == evidence.feedback_source_closure_fingerprint
        and evidence.feedback_residual_vector == probe.residual_vector
      )
    ####
    return bool(
      probe.converged
      and probe.exchange is not None
      and probe.exchange.request is not None
      and probe.exchange_audit is not None
      and probe.exchange_audit.candidate is probe.exchange
      and probe.exchange_audit.converged
      and probe.feedback is not None
      and probe.feedback_audit is not None
      and probe.feedback_audit.candidate is probe.feedback
      and probe.feedback_audit.converged
      and probe.feedback.independent_audit_verified
      and probe.exchange.request.source_frontier_step is baseline_frontier
      and probe.exchange.request.target_closure is baseline_target_closure
      and probe.exchange.final_closure is not None
      and probe.feedback.request is not None
      and probe.feedback.request.source_closure is probe.exchange.final_closure
      and probe.feedback.iterations
      and probe.feedback.iterations[-1].aggregate_residual_vector
      == probe.residual_vector
    )
  ####

  def probe_nested_audits_verified(
    probe: MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbe,
  ) -> bool:
    evidence = probe.compact_evidence
    if evidence is not None:
      return bool(
        all(evidence.exchange_audit_checks)
        and evidence.feedback_audit_verified
        and evidence.feedback_independent_audit_verified
      )
    ####
    return bool(
      probe.exchange_audit is not None
      and probe.exchange_audit.converged
      and probe.feedback_audit is not None
      and probe.feedback_audit.converged
    )
  ####

  probe_chain_replayed = bool(
    matrix_replayed
    and baseline_frontier is not None
    and baseline_target_closure is not None
    and all(probe_nested_chain_replayed(probe) for probe in probes)
  )
  nested_audits_replayed = bool(
    baseline_replayed
    and all(probe_nested_audits_verified(probe) for probe in probes)
  )
  independent = bool(
    request_replayed
    and baseline_replayed
    and matrix_replayed
    and probe_chain_replayed
    and nested_audits_replayed
    and result.response_matrix_verified
    and result.independent_audit_verified
    and result.status
    is MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeStatus
    .CONVERGED_RESEARCH_GEOMETRY_RESPONSE
    and result.chain_promotion_blocked
    and not result.production_claim_allowed
  )
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorGeometryProbeAudit(
    status=(
      audit_status.VERIFIED_RESEARCH_GEOMETRY_RESPONSE
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    request_replayed=request_replayed,
    baseline_replayed=baseline_replayed,
    probe_chain_replayed=probe_chain_replayed,
    independent_replay_verified=independent,
    message=(
      'every geometry response column retains independently replayed frontier '
      'and feedback audits, and the request, lineage, and residual composition '
      'were verified'
      if independent
      else 'nested replay evidence or the geometry response composition is incomplete'
    ),
  )
####


def run_reflected_domain_global_mixed_regime_full_residual_vector_closure(
  request: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult:
  """Run fresh full-vector trials under the declared research admission policy."""

  status_type = MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed full-vector closure request')
  ####
  current = request.source_closure
  retained: list[MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureIteration] = []
  for iteration_index in range(request.maximum_iterations):
    profile_preconditioned_joint_state = None
    profile_preconditioned_joint_state_audit = None
    solver_owned_coupled_state_update = None
    solver_owned_coupled_state_update_audit = None
    try:
      # The first baseline owns the strict frontier exchange.  Once the
      # explicit norm-descent continuation has admitted a complete-vector
      # candidate, the next baseline is a fresh downstream/state remeasurement
      # of that already-consumed outer geometry proposal; repeating the local
      # frontier update would apply a second geometry correction before the
      # complete-vector gate is evaluated.
      baseline_consume_frontier_residual_exchange = (
        False
        if (
          iteration_index > 0
          and request.full_residual_vector_allow_norm_descent
        )
        else None
      )
      baseline_request = (
        replace(
          request,
          consume_solver_owned_coupled_state_update=False,
          coupled_state_update_options=None,
        )
        if request.consume_solver_owned_coupled_state_update
        else request
      )
      (
        baseline,
        baseline_audit,
        baseline_vector,
        profile_preconditioned_joint_state,
        profile_preconditioned_joint_state_audit,
        solver_owned_coupled_state_update,
        solver_owned_coupled_state_update_audit,
      ) = _run_profile_preconditioned_feedback(
        baseline_request,
        current,
        consume_frontier_residual_exchange=(
          baseline_consume_frontier_residual_exchange
        ),
      )
      pre_state_update_residual_vector = baseline_vector
    except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
      return _failure(
        status_type.BASELINE_FAILURE,
        f'full-vector baseline iteration {iteration_index} failed: {error}',
        request=request,
        source_closure=request.source_closure,
        final_closure=current,
        iterations=tuple(retained),
      )
    ####
    baseline_item = baseline.iterations[-1]
    frontier = baseline_item.source_frontier_step
    handoff = baseline_item.boundary_state_feedback.handoff
    target_closure = (
      None
      if handoff is None or handoff.boundary_feedback_run is None
      or not handoff.boundary_feedback_run.iterations
      else handoff.boundary_feedback_run.iterations[-1].source_closure
    )
    if frontier is None or target_closure is None or frontier.closure is not target_closure:
      return _failure(
        status_type.BASELINE_FAILURE,
        'full-vector baseline did not retain the exact frontier/handoff closure lineage',
        request=request,
        source_closure=request.source_closure,
        final_closure=baseline.final_closure,
        iterations=tuple(retained),
      )
    ####
    baseline_closure = baseline.final_closure
    baseline_closure_fingerprint = _fingerprint(baseline_closure)
    if baseline_closure is None or baseline_closure_fingerprint is None:
      return _failure(
        status_type.BASELINE_FAILURE,
        'full-vector baseline did not retain a typed final closure for the '
        'lagged full-vector control',
        request=request,
        source_closure=request.source_closure,
        final_closure=baseline.final_closure,
        iterations=tuple(retained),
      )
    ####
    state_preconditioner_measurement_error: str | None = None
    if request.consume_solver_owned_coupled_state_update:
      try:
        (
          solver_owned_coupled_state_update,
          solver_owned_coupled_state_update_audit,
          state_selected_closure,
        ) = _build_solver_owned_coupled_state_update(
          request,
          baseline_closure,
        )
        try:
          (
            state_baseline,
            state_baseline_audit,
            state_baseline_vector,
          ) = _run_fresh_feedback(
            request,
            state_selected_closure,
            # The state response already consumed the bounded moving/global
            # update; do not apply an untracked second geometry exchange.
            consume_frontier_residual_exchange=False,
          )
        except (
          ArithmeticError,
          FloatingPointError,
          RuntimeError,
          TypeError,
          ValueError,
        ) as error:
          state_preconditioner_measurement_error = (
            'solver-owned state response retained an independently audited '
            'selected closure, but complete-vector remeasurement remained '
            f'open: {error}'
          )
        else:
          baseline = state_baseline
          baseline_audit = state_baseline_audit
          baseline_vector = state_baseline_vector
          baseline_closure = baseline.final_closure
          baseline_closure_fingerprint = _fingerprint(baseline_closure)
          if baseline_closure is None or baseline_closure_fingerprint is None:
            state_preconditioner_measurement_error = (
              'solver-owned state response remeasurement did not retain a '
              'typed final closure'
            )
          ####
        ####
      except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
        # A rejected source has no independently audited state packet.
        # Keep the last accepted closure and do not fabricate an iteration.
        return _failure(
          status_type.BASELINE_FAILURE,
          f'full-vector state preconditioner iteration {iteration_index} failed: {error}',
          request=request,
          source_closure=request.source_closure,
          final_closure=current,
          iterations=tuple(retained),
        )
      ####
    ####
    full_vector_control = MocReflectedDomainGlobalMixedRegimeFullResidualVectorControl(
      channel_names=(
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS
        if request.use_physical_centerline_boundary_equation
        else MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS
      ),
      residual_vector=baseline_vector,
      source_closure_fingerprint=baseline_closure_fingerprint,
      minimum_relaxation_scale=(
        request.full_residual_vector_control_minimum_relaxation_scale
      ),
    )
    if state_preconditioner_measurement_error is not None:
      item = MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureIteration(
        iteration_index=iteration_index,
        source_closure=current,
        baseline_feedback=baseline,
        baseline_feedback_audit=baseline_audit,
        baseline_residual_vector=baseline_vector,
        pre_state_update_residual_vector=pre_state_update_residual_vector,
        full_residual_vector_control=full_vector_control,
        frontier_residual_exchange=None,
        frontier_residual_exchange_audit=None,
        candidate_feedback=None,
        candidate_feedback_audit=None,
        candidate_residual_vector=(),
        candidate_closure=None,
        full_vector_componentwise_non_worsening=False,
        full_vector_strict_descent=False,
        pre_state_update_componentwise_non_worsening=False,
        pre_state_update_strict_descent=False,
        pre_state_update_strict_norm_descent=False,
        admitted=False,
        independent_replay_verified=bool(baseline_audit.converged),
        message=state_preconditioner_measurement_error,
        solver_owned_coupled_state_update=solver_owned_coupled_state_update,
        solver_owned_coupled_state_update_audit=(
          solver_owned_coupled_state_update_audit
        ),
      )
      retained.append(item)
      return MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult(
        status=status_type.CANDIDATE_FAILURE,
        request=request,
        source_closure=request.source_closure,
        final_closure=baseline_closure,
        iterations=tuple(retained),
        full_vector_chain_verified=True,
        full_vector_admission_verified=False,
        full_vector_tolerance_verified=False,
        independent_audit_verified=True,
        message=state_preconditioner_measurement_error,
      )
    ####
    baseline_item = baseline.iterations[-1]
    frontier = baseline_item.source_frontier_step
    handoff = baseline_item.boundary_state_feedback.handoff
    target_closure = (
      None
      if handoff is None
      or handoff.boundary_feedback_run is None
      or not handoff.boundary_feedback_run.iterations
      else handoff.boundary_feedback_run.iterations[-1].source_closure
    )
    if (
      frontier is None
      or target_closure is None
      or frontier.closure is not target_closure
    ):
      return _failure(
        status_type.BASELINE_FAILURE,
        'full-vector state-preconditioned baseline did not retain the exact '
        'frontier/handoff closure lineage',
        request=request,
        source_closure=request.source_closure,
        final_closure=baseline.final_closure,
        iterations=tuple(retained),
      )
    ####
    exchange: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult | None = None
    exchange_audit: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit | None = None
    candidate_feedback: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackResult | None = None
    candidate_feedback_audit: MocReflectedDomainGlobalMixedRegimeJointStateFrontierFeedbackAudit | None = None
    candidate_vector: tuple[float, ...] = ()
    candidate_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
    full_vector_step_response: MocReflectedDomainGlobalMixedRegimeFullResidualVectorStepResponse | None = None
    non_worsening = False
    strict_descent = False
    norm_descent = False
    pre_state_update_non_worsening = False
    pre_state_update_strict_descent = False
    pre_state_update_norm_descent = False
    admitted = False
    message = ''
    selected_scale: float | None = None
    attempted_scales: list[float] = []
    candidate_scales: list[float] = []
    candidate_residual_vectors: list[tuple[float, ...]] = []
    selected_trial: tuple[Any, ...] | None = None
    failures: list[str] = []
    last_exchange: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeResult | None = None
    last_exchange_audit: MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeAudit | None = None

    def _admitted_trial(trial: tuple[Any, ...]) -> bool:
      state_baseline_admitted = bool(
        (trial[7] and trial[8])
        or (
          request.full_residual_vector_allow_norm_descent
          and trial[9]
        )
      )
      pre_state_update_admitted = bool(
        (trial[10] and trial[11])
        or (
          request.full_residual_vector_allow_norm_descent
          and trial[12]
        )
      )
      return bool(
        state_baseline_admitted and pre_state_update_admitted
      )
    ####

    for step_scale in request.full_residual_vector_line_search_scales:
      attempted_scales.append(step_scale)
      try:
        exchange_candidate = run_reflected_domain_global_mixed_regime_frontier_residual_exchange(
          MocReflectedDomainGlobalMixedRegimeFrontierResidualExchangeRequest(
            source_frontier_step=frontier,
            target_closure=target_closure,
            reference_total_temperature_K=request.reference_total_temperature_K,
            full_residual_vector_control=full_vector_control,
            **_full_vector_exchange_options(request, step_scale),
          )
        )
        last_exchange = exchange_candidate
        exchange_candidate_audit = (
          audit_reflected_domain_global_mixed_regime_frontier_residual_exchange(
            exchange_candidate
          )
        )
        last_exchange_audit = exchange_candidate_audit
        if (
          not (
            exchange_candidate.converged
            or exchange_candidate.probe_completed
          )
          or not exchange_candidate_audit.converged
          or exchange_candidate.final_closure is None
        ):
          failures.append(
            f'scale={step_scale:g}: local exchange/replay gate failed'
          )
          continue
        ####
        candidate_closure_candidate = exchange_candidate.final_closure
        (
          candidate_feedback_candidate,
          candidate_feedback_audit_candidate,
          candidate_vector_candidate,
        ) = _run_fresh_feedback(
          request,
          candidate_closure_candidate,
          consume_frontier_residual_exchange=(
            False
            if request.full_residual_vector_allow_norm_descent
            else None
          ),
        )
        non_worsening_candidate, strict_descent_candidate = (
          _componentwise_comparison(baseline_vector, candidate_vector_candidate)
        )
        norm_descent_candidate = _strict_norm_descent(
          baseline_vector,
          candidate_vector_candidate,
        )
        (
          pre_state_update_non_worsening_candidate,
          pre_state_update_strict_descent_candidate,
        ) = _componentwise_comparison(
          pre_state_update_residual_vector,
          candidate_vector_candidate,
        )
        pre_state_update_norm_descent_candidate = _strict_norm_descent(
          pre_state_update_residual_vector,
          candidate_vector_candidate,
        )
        candidate_trial = (
          step_scale,
          exchange_candidate,
          exchange_candidate_audit,
          candidate_feedback_candidate,
          candidate_feedback_audit_candidate,
          candidate_closure_candidate,
          candidate_vector_candidate,
          non_worsening_candidate,
          strict_descent_candidate,
          norm_descent_candidate,
          pre_state_update_non_worsening_candidate,
          pre_state_update_strict_descent_candidate,
          pre_state_update_norm_descent_candidate,
        )
        candidate_scales.append(step_scale)
        candidate_residual_vectors.append(candidate_vector_candidate)
        if (
          selected_trial is None
          or _admitted_trial(candidate_trial)
          or (
            not _admitted_trial(selected_trial)
            and _residual_vector_norm(candidate_vector_candidate)
            < _residual_vector_norm(selected_trial[6])
          )
        ):
          selected_trial = candidate_trial
        ####
        if _admitted_trial(candidate_trial):
          break
        ####
      except (
        ArithmeticError,
        FloatingPointError,
        RuntimeError,
        TypeError,
        ValueError,
      ) as error:
        failures.append(f'scale={step_scale:g}: {error}')
      ####
    ####
    if selected_trial is not None:
      selected = selected_trial
      (
        selected_scale,
        exchange,
        exchange_audit,
        candidate_feedback,
        candidate_feedback_audit,
        candidate_closure,
        candidate_vector,
        non_worsening,
        strict_descent,
        norm_descent,
        pre_state_update_non_worsening,
        pre_state_update_strict_descent,
        pre_state_update_norm_descent,
      ) = selected
      admitted = bool(
        (
          non_worsening and strict_descent
          or request.full_residual_vector_allow_norm_descent
          and norm_descent
        )
        and (
          pre_state_update_non_worsening and pre_state_update_strict_descent
          or request.full_residual_vector_allow_norm_descent
          and pre_state_update_norm_descent
        )
      )
      full_vector_step_response = (
        MocReflectedDomainGlobalMixedRegimeFullResidualVectorStepResponse(
          baseline_residual_vector=baseline_vector,
          candidate_scales=tuple(candidate_scales),
          candidate_residual_vectors=tuple(candidate_residual_vectors),
          selected_scale=selected_scale,
        )
      )
      message = (
        'fresh candidate improved every retained full residual channel against '
        'both the state-conditioned and pre-state-update baselines'
        if admitted and non_worsening and strict_descent
        else (
          'fresh candidate reduced the complete residual norm under the '
          'explicit research norm-descent continuation policy'
          if admitted
          else (
            'full-vector step search rejected every retained candidate because '
            'at least one full residual channel worsened or no strict descent '
            'was demonstrated'
          )
        )
      )
    else:
      exchange = last_exchange
      exchange_audit = last_exchange_audit
      message = (
        'full-vector step search produced no locally audited candidate; '
        'all trials failed closed'
      )
    ####
    if failures and not admitted:
      message = f'{message} ({"; ".join(failures)})'
    ####
    independent_replay = bool(
      baseline_audit.converged
      and exchange_audit is not None
      and (not exchange.converged or exchange_audit.converged)
      and (
        candidate_feedback is None
        or candidate_feedback_audit is not None
        and candidate_feedback_audit.converged
      )
    )
    item = MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureIteration(
      iteration_index=iteration_index,
      source_closure=current,
      baseline_feedback=baseline,
      baseline_feedback_audit=baseline_audit,
      baseline_residual_vector=baseline_vector,
      pre_state_update_residual_vector=pre_state_update_residual_vector,
      full_residual_vector_control=full_vector_control,
      frontier_residual_exchange=exchange,
      frontier_residual_exchange_audit=exchange_audit,
      candidate_feedback=candidate_feedback,
      candidate_feedback_audit=candidate_feedback_audit,
      candidate_residual_vector=candidate_vector,
      candidate_closure=candidate_closure,
      full_vector_componentwise_non_worsening=non_worsening,
      full_vector_strict_descent=strict_descent,
      pre_state_update_componentwise_non_worsening=(
        pre_state_update_non_worsening
      ),
      pre_state_update_strict_descent=pre_state_update_strict_descent,
      pre_state_update_strict_norm_descent=pre_state_update_norm_descent,
      admitted=admitted,
      independent_replay_verified=independent_replay,
      full_vector_strict_norm_descent=norm_descent,
      message=message,
      full_vector_candidate_scales=tuple(attempted_scales),
      selected_full_vector_candidate_scale=selected_scale,
      full_vector_step_response=full_vector_step_response,
      profile_preconditioned_joint_state=profile_preconditioned_joint_state,
      profile_preconditioned_joint_state_audit=(
        profile_preconditioned_joint_state_audit
      ),
      solver_owned_coupled_state_update=solver_owned_coupled_state_update,
      solver_owned_coupled_state_update_audit=(
        solver_owned_coupled_state_update_audit
      ),
    )
    retained.append(item)
    if not independent_replay:
      return _failure(
        status_type.AUDIT_REQUIRED,
        'full-vector iteration did not retain independent nested replay evidence',
        request=request,
        source_closure=request.source_closure,
        final_closure=candidate_closure or baseline.final_closure,
        iterations=tuple(retained),
      )
    ####
    if not admitted:
      return MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult(
        status=(
          status_type.CANDIDATE_FAILURE
          if candidate_feedback is None
          else status_type.RESIDUAL_ADMISSION_FAILURE
        ),
        request=request,
        source_closure=request.source_closure,
        final_closure=baseline.final_closure,
        iterations=tuple(retained),
        full_vector_chain_verified=True,
        full_vector_admission_verified=False,
        full_vector_tolerance_verified=False,
        independent_audit_verified=True,
        message=message,
      )
    ####
    current = candidate_closure
    if current is None:
      return _failure(
        status_type.CANDIDATE_FAILURE,
        'full-vector admission selected no candidate closure',
        request=request,
        source_closure=request.source_closure,
        final_closure=baseline.final_closure,
        iterations=tuple(retained),
      )
    ####
  ####
  tolerance_verified = bool(
    retained
    and retained[-1].candidate_residual_vector
    and all(value <= 1.0 for value in retained[-1].candidate_residual_vector)
  )
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult(
    status=(
      status_type.CONVERGED_RESEARCH_FULL_RESIDUAL_VECTOR_CLOSURE
      if tolerance_verified
      else status_type.COMPLETED_RESEARCH_FULL_RESIDUAL_VECTOR_WITH_OPEN_TOLERANCE
    ),
    request=request,
    source_closure=request.source_closure,
    final_closure=current,
    iterations=tuple(retained),
    full_vector_chain_verified=bool(retained),
    full_vector_admission_verified=bool(retained and all(item.admitted for item in retained)),
    full_vector_tolerance_verified=tolerance_verified,
    independent_audit_verified=bool(retained and all(item.independent_replay_verified for item in retained)),
    message=(
      'fresh coupled field trials were admitted by the complete residual vector '
      'and every normalized channel is within tolerance; canonical '
      'global/free-boundary closure remains open'
      if tolerance_verified
      else (
        'fresh coupled field trials reduced the complete residual norm, but at '
        'least one normalized channel remains above tolerance; canonical '
        'global/free-boundary closure remains open'
      )
    ),
  )
####


def audit_reflected_domain_global_mixed_regime_full_residual_vector_closure(
  result: MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult,
) -> MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAudit:
  """Replay a full-vector result and compare vectors, flags, and lineage."""

  audit_status = MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAuditStatus
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      message='result must be a typed full-vector closure result',
    )
  ####
  if result.request is None:
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAudit(
      status=audit_status.INVALID_INPUT,
      candidate=result,
      message='full-vector result retains no request for replay',
    )
  ####
  try:
    replay = run_reflected_domain_global_mixed_regime_full_residual_vector_closure(
      result.request
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      message=f'full-vector replay raised: {error}',
    )
  ####
  request_replayed = replay.request is not None and (
    replay.request.as_report() == result.request.as_report()
  )
  iteration_chain_replayed = bool(
    len(replay.iterations) == len(result.iterations)
    and tuple(item.iteration_index for item in replay.iterations)
    == tuple(item.iteration_index for item in result.iterations)
    and tuple(item.admitted for item in replay.iterations)
    == tuple(item.admitted for item in result.iterations)
    and tuple(item.full_vector_componentwise_non_worsening for item in replay.iterations)
    == tuple(item.full_vector_componentwise_non_worsening for item in result.iterations)
    and tuple(item.full_vector_strict_descent for item in replay.iterations)
    == tuple(item.full_vector_strict_descent for item in result.iterations)
    and tuple(item.full_vector_strict_norm_descent for item in replay.iterations)
    == tuple(item.full_vector_strict_norm_descent for item in result.iterations)
    and tuple(
      item.pre_state_update_componentwise_non_worsening
      for item in replay.iterations
    )
    == tuple(
      item.pre_state_update_componentwise_non_worsening
      for item in result.iterations
    )
    and tuple(
      item.pre_state_update_strict_descent for item in replay.iterations
    )
    == tuple(
      item.pre_state_update_strict_descent for item in result.iterations
    )
    and tuple(
      item.pre_state_update_strict_norm_descent
      for item in replay.iterations
    )
    == tuple(
      item.pre_state_update_strict_norm_descent
      for item in result.iterations
    )
    and tuple(item.full_vector_candidate_scales for item in replay.iterations)
    == tuple(item.full_vector_candidate_scales for item in result.iterations)
    and tuple(
      item.selected_full_vector_candidate_scale for item in replay.iterations
    )
    == tuple(
      item.selected_full_vector_candidate_scale for item in result.iterations
    )
    and tuple(
      None
      if item.full_vector_step_response is None
      else item.full_vector_step_response.as_report()
      for item in replay.iterations
    )
    == tuple(
      None
      if item.full_vector_step_response is None
      else item.full_vector_step_response.as_report()
      for item in result.iterations
    )
  )
  residual_vectors_replayed = bool(
    len(replay.iterations) == len(result.iterations)
    and all(
      replay_item.baseline_residual_vector == result_item.baseline_residual_vector
      and replay_item.pre_state_update_residual_vector
      == result_item.pre_state_update_residual_vector
      and replay_item.candidate_residual_vector == result_item.candidate_residual_vector
      and (
        replay_item.full_residual_vector_control is None
        if result_item.full_residual_vector_control is None
        else replay_item.full_residual_vector_control is not None
        and replay_item.full_residual_vector_control.fingerprint
        == result_item.full_residual_vector_control.fingerprint
      )
      for replay_item, result_item in zip(replay.iterations, result.iterations, strict=True)
    )
  )
  lineage_replayed = bool(
    _fingerprint(replay.source_closure) == _fingerprint(result.source_closure)
    and _fingerprint(replay.final_closure) == _fingerprint(result.final_closure)
    and all(
      _fingerprint(replay_item.source_closure) == _fingerprint(result_item.source_closure)
      and _fingerprint(replay_item.candidate_closure) == _fingerprint(result_item.candidate_closure)
      for replay_item, result_item in zip(replay.iterations, result.iterations, strict=True)
    )
  )
  flags_replayed = bool(
    replay.status is result.status
    and replay.full_vector_chain_verified == result.full_vector_chain_verified
    and replay.full_vector_admission_verified == result.full_vector_admission_verified
    and replay.full_vector_tolerance_verified == result.full_vector_tolerance_verified
    and replay.independent_audit_verified == result.independent_audit_verified
  )
  tolerance_replayed = bool(
    replay.full_vector_tolerance_verified == result.full_vector_tolerance_verified
  )
  profile_preconditioner_replayed = bool(
    len(replay.iterations) == len(result.iterations)
    and all(
      (
        replay_item.profile_preconditioned_joint_state is None
        and result_item.profile_preconditioned_joint_state is None
        and replay_item.profile_preconditioned_joint_state_audit is None
        and result_item.profile_preconditioned_joint_state_audit is None
      )
      or (
        replay_item.profile_preconditioned_joint_state is not None
        and result_item.profile_preconditioned_joint_state is not None
        and replay_item.profile_preconditioned_joint_state_audit is not None
        and result_item.profile_preconditioned_joint_state_audit is not None
        and replay_item.profile_preconditioned_joint_state.as_report()
        == result_item.profile_preconditioned_joint_state.as_report()
        and replay_item.profile_preconditioned_joint_state_audit.as_report()
        == result_item.profile_preconditioned_joint_state_audit.as_report()
      )
      for replay_item, result_item in zip(
        replay.iterations,
        result.iterations,
        strict=True,
      )
    )
  )
  solver_owned_coupled_state_update_replayed = bool(
    len(replay.iterations) == len(result.iterations)
    and all(
      (
        replay_item.solver_owned_coupled_state_update is None
        and result_item.solver_owned_coupled_state_update is None
        and replay_item.solver_owned_coupled_state_update_audit is None
        and result_item.solver_owned_coupled_state_update_audit is None
      )
      or (
        replay_item.solver_owned_coupled_state_update is not None
        and result_item.solver_owned_coupled_state_update is not None
        and replay_item.solver_owned_coupled_state_update_audit is not None
        and result_item.solver_owned_coupled_state_update_audit is not None
        and replay_item.solver_owned_coupled_state_update.as_report()
        == result_item.solver_owned_coupled_state_update.as_report()
        and replay_item.solver_owned_coupled_state_update_audit.as_report()
        == result_item.solver_owned_coupled_state_update_audit.as_report()
      )
      for replay_item, result_item in zip(
        replay.iterations,
        result.iterations,
        strict=True,
      )
    )
  )
  independent = bool(
    request_replayed
    and iteration_chain_replayed
    and residual_vectors_replayed
    and lineage_replayed
    and profile_preconditioner_replayed
    and solver_owned_coupled_state_update_replayed
    and flags_replayed
    and replay.chain_promotion_blocked
    and not replay.production_claim_allowed
  )
  return MocReflectedDomainGlobalMixedRegimeFullResidualVectorClosureAudit(
    status=(
      audit_status.VERIFIED_RESEARCH_FULL_RESIDUAL_VECTOR_CLOSURE
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    request_replayed=request_replayed,
    iteration_chain_replayed=iteration_chain_replayed,
    residual_vectors_replayed=residual_vectors_replayed,
    tolerance_replayed=tolerance_replayed,
    lineage_replayed=lineage_replayed,
    profile_preconditioner_replayed=profile_preconditioner_replayed,
    solver_owned_coupled_state_update_replayed=(
      solver_owned_coupled_state_update_replayed
    ),
    independent_replay_verified=independent,
    message=(
      'independent replay reproduced the full-vector line search'
      if independent
      else 'independent replay did not reproduce the full-vector line search'
    ),
  )
####
