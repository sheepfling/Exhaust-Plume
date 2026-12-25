"""Solver-owned consumption of the exact mixed-regime state contract.

The downstream coupled-Euler lane already produces a complete conservative
state/entropy handoff.  The state-equation contract binds that handoff while
the global MOC lane is still unable to consume it.  This module is the next
research seam: it feeds the exact retained trace into the existing
entropy-compatible conservative interface-strip equation, independently
replays the result, and records the remaining closure boundary.

The strip is intentionally not a moving global/free-boundary solve.  It does
not cast the state packet to pressure or ``CharacteristicState``, and it does
not open canonical coupling, validation, or production claims.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Any

from exhaust_plume.models.moc.global_mixed_regime_upstream_state_equation import (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_MODEL,
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit,
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationRequest,
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
  audit_reflected_domain_global_mixed_regime_upstream_state_equation,
  solve_reflected_domain_global_mixed_regime_upstream_state_equation,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.validation.moc_global_mixed_regime_state_equation_contract import (
  MocReflectedDomainGlobalMixedRegimeStateEquationContract,
)
from exhaust_plume.models.moc.global_mixed_regime_state_consumer import (
  build_reflected_domain_global_mixed_regime_conservative_boundary_entropy_profile,
  build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_CONSUMER_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerStatus',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerRequest',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerResult',
  'build_reflected_domain_global_mixed_regime_upstream_state_equation_consumer_request',
  'run_reflected_domain_global_mixed_regime_upstream_state_equation_consumer',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_CONSUMER_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-upstream-state-equation-consumer-v1'
)
_SOURCE = 'research-global-mixed-regime-upstream-state-equation-consumer-v1'


class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerStatus(
  str,
  Enum,
):
  """Typed outcomes of the contract-to-equation research bridge."""

  CONVERGED_RESEARCH_STATE_EQUATION_CONSUMER = (
    'converged-research-global-mixed-regime-upstream-state-equation-consumer'
  )
  COMPLETED_RESEARCH_STATE_EQUATION_WITH_OPEN_RESIDUAL = (
    'completed-research-global-mixed-regime-upstream-state-equation-consumer-with-open-residual'
  )
  INVALID_INPUT = 'invalid_input'
  CONTRACT_NOT_READY = (
    'upstream-state-equation-consumer-contract-not-ready'
  )
  TARGET_FRAME_FAILURE = (
    'upstream-state-equation-consumer-target-frame-failure'
  )
  SOLVER_FAILURE = 'upstream-state-equation-consumer-solver-failure'
  INDEPENDENT_AUDIT_FAILURE = (
    'upstream-state-equation-consumer-independent-audit-failure'
  )
  LINEAGE_FAILURE = 'upstream-state-equation-consumer-lineage-failure'
####


def _positive_float(value: Any, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerRequest:
  """Controls for consuming one exact state-equation contract."""

  contract: MocReflectedDomainGlobalMixedRegimeStateEquationContract
  reference_total_temperature_K: float
  target_gamma: float | None = None
  gas_constant_J_kgK: float = 287.05
  normal_offset_m: float = 0.01
  offset_side: float = -1.0
  cfl_number: float = 0.45
  max_pseudo_iterations: int = 80
  euler_residual_tolerance: float = 5.0e-4
  target_entropy_consistency_tolerance: float = 1.0e-5
  target_state_tolerance: float = 1.0e-8
  relaxation: float = 0.65
  position_tolerance_m: float = 1.0e-8
  source: str = _SOURCE

  def __post_init__(self) -> None:
    if not isinstance(
      self.contract,
      MocReflectedDomainGlobalMixedRegimeStateEquationContract,
    ):
      raise TypeError('contract must be a typed state-equation contract')
    ####
    for name in (
      'reference_total_temperature_K',
      'gas_constant_J_kgK',
      'normal_offset_m',
      'euler_residual_tolerance',
      'target_entropy_consistency_tolerance',
      'target_state_tolerance',
      'position_tolerance_m',
    ):
      object.__setattr__(self, name, _positive_float(getattr(self, name), name))
    ####
    target_gamma = self.target_gamma
    if target_gamma is not None:
      target_gamma = _positive_float(target_gamma, 'target_gamma')
      if target_gamma <= 1.0:
        raise ValueError('target_gamma must be greater than one')
      ####
      object.__setattr__(self, 'target_gamma', target_gamma)
    ####
    offset_side = float(self.offset_side)
    if not isfinite(offset_side) or abs(abs(offset_side) - 1.0) > 1.0e-12:
      raise ValueError('offset_side must be either -1 or +1')
    ####
    object.__setattr__(self, 'offset_side', offset_side)
    cfl = _positive_float(self.cfl_number, 'cfl_number')
    if cfl >= 1.0:
      raise ValueError('cfl_number must be less than one')
    ####
    object.__setattr__(self, 'cfl_number', cfl)
    relaxation = _positive_float(self.relaxation, 'relaxation')
    if relaxation > 1.0:
      raise ValueError('relaxation must be no greater than one')
    ####
    object.__setattr__(self, 'relaxation', relaxation)
    if (
      isinstance(self.max_pseudo_iterations, bool)
      or not isinstance(self.max_pseudo_iterations, int)
      or self.max_pseudo_iterations < 1
    ):
      raise ValueError('max_pseudo_iterations must be a positive integer')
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
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_CONSUMER_OPERATOR_ID
      ),
      'model': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_MODEL,
      'contract': self.contract.as_report(),
      'reference_total_temperature_K': self.reference_total_temperature_K,
      'target_gamma': self.target_gamma,
      'gas_constant_J_kgK': self.gas_constant_J_kgK,
      'normal_offset_m': self.normal_offset_m,
      'offset_side': self.offset_side,
      'cfl_number': self.cfl_number,
      'max_pseudo_iterations': self.max_pseudo_iterations,
      'euler_residual_tolerance': self.euler_residual_tolerance,
      'target_entropy_consistency_tolerance': (
        self.target_entropy_consistency_tolerance
      ),
      'target_state_tolerance': self.target_state_tolerance,
      'relaxation': self.relaxation,
      'position_tolerance_m': self.position_tolerance_m,
      'source': self.source,
      'target_side': 'downstream-trace',
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerResult:
  """Audited contract consumption below canonical global closure."""

  status: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerStatus
  request: (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerRequest
    | None
  )
  contract: MocReflectedDomainGlobalMixedRegimeStateEquationContract | None
  equation: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult | None = None
  audit: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit | None = None
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  target_gamma: float | None = None
  contract_lineage_verified: bool = False
  target_frame_verified: bool = False
  state_equation_consumed_by_solver: bool = False
  local_residual_gate_verified: bool = False
  independent_replay_verified: bool = False
  solver_owned_consumer_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerStatus,
    ):
      raise TypeError('status must be a typed upstream state-equation consumer status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerRequest,
    ):
      raise TypeError('request must be a typed consumer request or None')
    ####
    if self.contract is not None and not isinstance(
      self.contract,
      MocReflectedDomainGlobalMixedRegimeStateEquationContract,
    ):
      raise TypeError('contract must be a typed state-equation contract or None')
    ####
    if self.equation is not None and not isinstance(
      self.equation,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
    ):
      raise TypeError('equation must be a typed state-equation result or None')
    ####
    if self.audit is not None and not isinstance(
      self.audit,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit,
    ):
      raise TypeError('audit must be a typed state-equation audit or None')
    ####
    if self.source_closure is not None and not isinstance(
      self.source_closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('source_closure must be a typed global closure or None')
    ####
    if self.target_gamma is not None:
      target_gamma = float(self.target_gamma)
      if not isfinite(target_gamma) or target_gamma <= 1.0:
        raise ValueError('target_gamma must be finite and greater than one')
      ####
      object.__setattr__(self, 'target_gamma', target_gamma)
    ####
    for name in (
      'contract_lineage_verified',
      'target_frame_verified',
      'state_equation_consumed_by_solver',
      'local_residual_gate_verified',
      'independent_replay_verified',
      'solver_owned_consumer_verified',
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
      raise ValueError('state-equation consumer cannot claim global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('state-equation consumer must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerStatus
      .CONVERGED_RESEARCH_STATE_EQUATION_CONSUMER
      and self.solver_owned_consumer_verified
      and self.local_residual_gate_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_CONSUMER_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'target_gamma': self.target_gamma,
      'contract_lineage_verified': self.contract_lineage_verified,
      'target_frame_verified': self.target_frame_verified,
      'state_equation_consumed_by_solver': self.state_equation_consumed_by_solver,
      'local_residual_gate_verified': self.local_residual_gate_verified,
      'independent_replay_verified': self.independent_replay_verified,
      'solver_owned_consumer_verified': self.solver_owned_consumer_verified,
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'source_closure_fingerprint': (
        None
        if self.source_closure is None
        else moc_reflected_domain_global_physical_closure_fingerprint(
          self.source_closure
        )
      ),
      'request': None if self.request is None else self.request.as_report(),
      'contract': None if self.contract is None else self.contract.as_report(),
      'equation': None if self.equation is None else self.equation.as_report(),
      'audit': None if self.audit is None else self.audit.as_report(),
      'claim_status': (
        'research-only full-state upstream interface-strip consumption; moving '
        'global/free-boundary closure, disjoint validation, and production '
        'promotion remain open'
      ),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerStatus,
  message: str,
  *,
  request: (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerRequest
    | None
  ) = None,
  contract: MocReflectedDomainGlobalMixedRegimeStateEquationContract | None = None,
  **values: Any,
) -> MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerResult:
  source_closure = None if contract is None else contract.closure
  return MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerResult(
    status=status,
    request=request,
    contract=contract,
    source_closure=source_closure,
    message=message,
    **values,
  )
####


def _trace_target(
  contract: MocReflectedDomainGlobalMixedRegimeStateEquationContract,
) -> tuple[
  tuple[tuple[float, float], ...],
  tuple[tuple[float, float, float, float], ...],
  tuple[float, ...],
  float,
]:
  if not contract.state_target_ready or contract.closure is None:
    raise ValueError('state-equation contract is not ready for consumption')
  ####
  consumer = contract.consumer
  if consumer is None or consumer.trace is None or not consumer.trace.samples:
    raise ValueError('state-equation contract retained no exact downstream trace')
  ####
  trace = consumer.trace
  if len(trace.samples) < 2:
    raise ValueError('downstream trace must contain at least two samples')
  ####
  points = tuple(sample.point_m for sample in trace.samples)
  profile = tuple(sample.conservative_state for sample in trace.samples)
  entropy = tuple(sample.entropy_proxy for sample in trace.samples)
  gamma = float(trace.samples[0].gamma)
  if any(abs(float(sample.gamma) - gamma) > 1.0e-12 for sample in trace.samples):
    raise ValueError('downstream trace gamma must be constant across samples')
  ####
  if any(second[0] <= first[0] for first, second in zip(points, points[1:])):
    raise ValueError('downstream trace points must be strictly ordered in x')
  ####
  expected_profile, expected_points = (
    build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame(
      consumer
    )
  )
  expected_entropy = (
    build_reflected_domain_global_mixed_regime_conservative_boundary_entropy_profile(
      consumer
    )
  )
  if (
    expected_profile != contract.conservative_state_profile
    or expected_points != contract.conservative_state_profile_points_m
    or expected_entropy != contract.entropy_proxy_profile
  ):
    raise ValueError(
      'state-equation contract does not retain the exact deterministic trace '
      'projection used by the solver-owned consumer'
    )
  ####
  return points, profile, entropy, gamma
####


def build_reflected_domain_global_mixed_regime_upstream_state_equation_consumer_request(
  contract: MocReflectedDomainGlobalMixedRegimeStateEquationContract,
  *,
  reference_total_temperature_K: float,
  target_gamma: float | None = None,
  gas_constant_J_kgK: float = 287.05,
  normal_offset_m: float = 0.01,
  offset_side: float = -1.0,
  cfl_number: float = 0.45,
  max_pseudo_iterations: int = 80,
  euler_residual_tolerance: float = 5.0e-4,
  target_entropy_consistency_tolerance: float = 1.0e-5,
  target_state_tolerance: float = 1.0e-8,
  relaxation: float = 0.65,
  position_tolerance_m: float = 1.0e-8,
) -> MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerRequest:
  """Bind the exact trace-backed contract to the research equation controls."""

  if not isinstance(
    contract,
    MocReflectedDomainGlobalMixedRegimeStateEquationContract,
  ):
    raise TypeError('contract must be a typed state-equation contract')
  ####
  _points, _profile, _entropy, resolved_gamma = _trace_target(contract)
  if target_gamma is not None and abs(float(target_gamma) - resolved_gamma) > 1.0e-12:
    raise ValueError('target_gamma does not match the exact downstream trace')
  ####
  return MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerRequest(
    contract=contract,
    reference_total_temperature_K=reference_total_temperature_K,
    target_gamma=resolved_gamma if target_gamma is None else target_gamma,
    gas_constant_J_kgK=gas_constant_J_kgK,
    normal_offset_m=normal_offset_m,
    offset_side=offset_side,
    cfl_number=cfl_number,
    max_pseudo_iterations=max_pseudo_iterations,
    euler_residual_tolerance=euler_residual_tolerance,
    target_entropy_consistency_tolerance=target_entropy_consistency_tolerance,
    target_state_tolerance=target_state_tolerance,
    relaxation=relaxation,
    position_tolerance_m=position_tolerance_m,
  )
####


def _equation_request(
  request: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerRequest,
  points: tuple[tuple[float, float], ...],
  profile: tuple[tuple[float, float, float, float], ...],
  entropy: tuple[float, ...],
) -> MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationRequest:
  contract = request.contract
  if contract.closure is None or request.target_gamma is None:
    raise ValueError('consumer request retained no closure or target gamma')
  ####
  return MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationRequest(
    closure=contract.closure,
    target_points_m=points,
    target_conservative_state_profile=profile,
    target_entropy_proxy_profile=entropy,
    target_gamma=request.target_gamma,
    reference_total_temperature_K=request.reference_total_temperature_K,
    gas_constant_J_kgK=request.gas_constant_J_kgK,
    normal_offset_m=request.normal_offset_m,
    offset_side=request.offset_side,
    cfl_number=request.cfl_number,
    max_pseudo_iterations=request.max_pseudo_iterations,
    euler_residual_tolerance=request.euler_residual_tolerance,
    target_entropy_consistency_tolerance=request.target_entropy_consistency_tolerance,
    target_state_tolerance=request.target_state_tolerance,
    relaxation=request.relaxation,
    position_tolerance_m=request.position_tolerance_m,
    source=request.source,
    target_side='downstream',
  )
####


def run_reflected_domain_global_mixed_regime_upstream_state_equation_consumer(
  request: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerRequest,
) -> MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerResult:
  """Consume, solve, and independently replay one exact state contract."""

  status_type = (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerStatus
  )
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed consumer request')
  ####
  contract = request.contract
  closure = contract.closure
  if (
    closure is None
    or not contract.state_target_ready
    or not contract.closure_lineage_verified
    or not contract.state_target_frame_verified
    or not all(contract.available_channels.values())
  ):
    return _failure(
      status_type.CONTRACT_NOT_READY,
      'solver-owned state-equation consumption requires a complete lineaged '
      'contract with all five state channels available',
      request=request,
      contract=contract,
    )
  ####
  fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(closure)
  if contract.source_closure_fingerprint != fingerprint:
    return _failure(
      status_type.LINEAGE_FAILURE,
      'state-equation contract fingerprint does not match its retained closure',
      request=request,
      contract=contract,
    )
  ####
  try:
    points, profile, entropy, target_gamma = _trace_target(contract)
    equation_request = _equation_request(request, points, profile, entropy)
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.TARGET_FRAME_FAILURE,
      f'exact state-equation target frame could not be bound: {error}',
      request=request,
      contract=contract,
      target_frame_verified=False,
    )
  ####
  try:
    equation = solve_reflected_domain_global_mixed_regime_upstream_state_equation(
      equation_request
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.SOLVER_FAILURE,
      f'solver-owned state equation raised: {error}',
      request=request,
      contract=contract,
      target_gamma=target_gamma,
      contract_lineage_verified=True,
      target_frame_verified=True,
    )
  ####
  state_equation_consumed = equation.research_state_equation_consumed
  if not state_equation_consumed:
    return _failure(
      status_type.SOLVER_FAILURE,
      'solver-owned state equation did not consume the exact conservative and '
      'entropy target frame',
      request=request,
      contract=contract,
      equation=equation,
      target_gamma=target_gamma,
      contract_lineage_verified=True,
      target_frame_verified=True,
      state_equation_consumed_by_solver=False,
      local_residual_gate_verified=equation.converged,
    )
  ####
  try:
    audit = audit_reflected_domain_global_mixed_regime_upstream_state_equation(
      equation
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.INDEPENDENT_AUDIT_FAILURE,
      f'independent state-equation replay raised: {error}',
      request=request,
      contract=contract,
      equation=equation,
      target_gamma=target_gamma,
      contract_lineage_verified=True,
      target_frame_verified=True,
      state_equation_consumed_by_solver=True,
      local_residual_gate_verified=equation.converged,
    )
  ####
  equation_lineage = bool(
    equation.request is equation_request
    and equation.source_closure is closure
    and equation_request.target_points_m == points
    and equation_request.target_conservative_state_profile == profile
    and equation_request.target_entropy_proxy_profile == entropy
  )
  if not audit.converged or not equation_lineage:
    return _failure(
      status_type.INDEPENDENT_AUDIT_FAILURE
      if audit.converged is False
      else status_type.LINEAGE_FAILURE,
      (
        'independent state-equation replay did not verify the retained '
        'target/source equations'
        if not audit.converged
        else 'state-equation result did not retain the exact contract lineage'
      ),
      request=request,
      contract=contract,
      equation=equation,
      audit=audit,
      target_gamma=target_gamma,
      contract_lineage_verified=equation_lineage,
      target_frame_verified=True,
      state_equation_consumed_by_solver=True,
      local_residual_gate_verified=equation.converged,
      independent_replay_verified=audit.converged,
    )
  ####
  status = (
    status_type.CONVERGED_RESEARCH_STATE_EQUATION_CONSUMER
    if equation.converged
    else status_type.COMPLETED_RESEARCH_STATE_EQUATION_WITH_OPEN_RESIDUAL
  )
  return MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationConsumerResult(
    status=status,
    request=request,
    contract=contract,
    equation=equation,
    audit=audit,
    source_closure=closure,
    target_gamma=target_gamma,
    contract_lineage_verified=True,
    target_frame_verified=True,
    state_equation_consumed_by_solver=True,
    local_residual_gate_verified=equation.converged,
    independent_replay_verified=True,
    solver_owned_consumer_verified=True,
    canonical_free_boundary_verified=False,
    global_coupling_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=(
      'exact full-state contract was consumed by the solver-owned '
      'entropy-compatible upstream interface-strip equation and independently '
      'replayed; canonical moving global/free-boundary closure remains open'
      if equation.converged
      else 'exact full-state contract was consumed and independently replayed, '
      'but the local conservative residual gate remains open; no global or '
      'production claim is made'
    ),
  )
####
