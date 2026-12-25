"""Research-only normal-offset refinement for the upstream state equation.

The upstream state/entropy equation is a finite-volume strip between an exact
global shock-frontier target and a solver-sampled offset field.  Its target
boundary entropy residual therefore needs a geometric sensitivity check before
it can be interpreted as a global closure defect.  This module varies only the
positive normal offset, from coarse to fine, on fresh requests and independently
replays every retained equation.  The target side is explicit: the historical
``upstream`` path measures the shock-crossing interface, while the
``downstream`` path measures smooth-side source/target convergence and retains
the exact shock's Rankine–Hugoniot and entropy-production evidence.

The result is evidence about the interface-strip limit.  It is not a global
fixed-point solve, does not alter the source closure, and cannot promote a
vanishing-width research strip into a canonical or production model.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from math import isfinite, log, sqrt
from typing import Any, Literal

from exhaust_plume.models.moc.global_mixed_regime_upstream_state_equation import (
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit,
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationRequest,
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationStatus,
  audit_reflected_domain_global_mixed_regime_upstream_state_equation,
  build_reflected_domain_global_mixed_regime_upstream_state_equation_request_from_global_shock_frontier,
  solve_reflected_domain_global_mixed_regime_upstream_state_equation,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_OFFSET_REFINEMENT_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStatus',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementCase',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStep',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementMeasurement',
  'measure_reflected_domain_global_mixed_regime_upstream_state_equation_offset_refinement',
  'run_reflected_domain_global_mixed_regime_upstream_state_equation_offset_refinement',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_OFFSET_REFINEMENT_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-upstream-state-equation-offset-refinement-v1'
)


class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStatus(
  str,
  Enum,
):
  """Typed outcomes of the interface-strip offset coverage run."""

  CONVERGED_LOCAL_RESEARCH_COVERAGE = (
    'converged-local-research-upstream-state-equation-offset-coverage'
  )
  CONVERGED_CROSS_CASE_RESEARCH_COVERAGE = (
    'converged-cross-case-research-upstream-state-equation-offset-coverage'
  )
  COMPLETED_RESEARCH_COVERAGE_WITH_OPEN_ENTROPY_TREND = (
    'completed-research-upstream-state-equation-offset-coverage-with-open-entropy-trend'
  )
  INVALID_INPUT = 'invalid_input'
  CASE_ID_FAILURE = 'upstream-state-equation-offset-refinement-case-id-failure'
  CASE_FAILURE = 'upstream-state-equation-offset-refinement-case-failure'
  OFFSET_FAILURE = 'upstream-state-equation-offset-refinement-offset-failure'
  LINEAGE_FAILURE = 'upstream-state-equation-offset-refinement-lineage-failure'
  EQUATION_FAILURE = 'upstream-state-equation-offset-refinement-equation-failure'
  AUDIT_FAILURE = 'upstream-state-equation-offset-refinement-audit-failure'
  METRIC_FAILURE = 'upstream-state-equation-offset-refinement-metric-failure'
  TREND_FAILURE = 'upstream-state-equation-offset-refinement-entropy-trend-failure'
  SMOOTH_SIDE_TREND_FAILURE = (
    'upstream-state-equation-offset-refinement-smooth-side-trend-failure'
  )
  TARGET_SIDE_FAILURE = 'upstream-state-equation-offset-refinement-target-side-failure'
  SHOCK_JUMP_FAILURE = 'upstream-state-equation-offset-refinement-shock-jump-failure'
  ENTROPY_PRODUCTION_FAILURE = (
    'upstream-state-equation-offset-refinement-entropy-production-failure'
  )
  FIDELITY_FAILURE = 'upstream-state-equation-offset-refinement-fidelity-failure'
####


def _positive(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _offsets(value: Sequence[float]) -> tuple[float, ...]:
  try:
    resolved = tuple(_positive(item, 'normal_offset_m') for item in value)
  except TypeError as error:
    raise ValueError('normal_offsets_m must be an iterable of positive values') from error
  ####
  if len(resolved) < 2:
    raise ValueError('normal_offsets_m must contain at least two offsets')
  ####
  if any(
    right >= left
    for left, right in zip(resolved, resolved[1:])
  ):
    raise ValueError(
      'normal_offsets_m must be strictly decreasing from coarse to fine'
    )
  ####
  return resolved
####


def _offset_ladder_verified(offsets: Sequence[float]) -> bool:
  return bool(
    len(offsets) >= 2
    and all(
      float(right) < float(left)
      for left, right in zip(offsets, offsets[1:])
    )
  )
####


def _residual_trend_verified(values: Sequence[float | None]) -> bool:
  """Require target-cell entropy mismatch descent with one strict step."""

  resolved = tuple(
    float(value) for value in values if value is not None
  )
  if len(resolved) != len(values) or len(resolved) < 2:
    return False
  ####
  if any(not isfinite(value) or value < 0.0 for value in resolved):
    return False
  ####
  tolerance = 1.0e-12
  nonincreasing = all(
    right <= left + tolerance * max(1.0, abs(left))
    for left, right in zip(resolved, resolved[1:])
  )
  strict = any(
    right < left - tolerance * max(1.0, abs(left))
    for left, right in zip(resolved, resolved[1:])
  )
  return bool(nonincreasing and strict)
####


def _source_target_state_residual(
  equation: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
) -> float | None:
  """Measure smooth-side source/target mismatch in conservative state norm."""

  target = equation.entropy_closed_target_profile
  source = equation.source_conservative_state_profile
  if not target or len(target) != len(source):
    return None
  ####
  residuals = tuple(
    sqrt(
      sum(
        (float(source_value) - float(target_value)) ** 2
        for source_value, target_value in zip(source_row, target_row, strict=True)
      )
    )
    / max(
      sqrt(sum(float(value) ** 2 for value in target_row)),
      1.0e-12,
    )
    for source_row, target_row in zip(source, target, strict=True)
  )
  if any(not isfinite(value) or value < 0.0 for value in residuals):
    return None
  ####
  return max(residuals, default=0.0)
####


def _shock_jump_diagnostics(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
) -> tuple[float | None, float | None, bool, bool]:
  """Return RH residual and one-sided entropy-production evidence."""

  global_euler = closure.global_euler
  shock = None if global_euler is None else global_euler.shock_boundary
  if shock is None:
    return None, None, False, False
  ####
  maximum_jump = shock.maximum_shock_jump_residual
  jump_verified = bool(
    shock.local_euler_verified
    and maximum_jump is not None
    and isfinite(float(maximum_jump))
    and float(maximum_jump) >= 0.0
  )
  entropy_production: tuple[float, ...] = ()
  try:
    entropy_production = tuple(
      float(state.gamma) / (float(state.gamma) - 1.0)
      * log(float(upstream) / float(downstream))
      for state, upstream, downstream in zip(
        shock.upstream_states,
        shock.upstream_total_pressure_Pa,
        shock.downstream_total_pressure_Pa,
        strict=True,
      )
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError, ZeroDivisionError):
    entropy_production = ()
  ####
  minimum_entropy = min(entropy_production, default=None)
  entropy_verified = bool(
    entropy_production
    and all(isfinite(value) for value in entropy_production)
    and all(value >= -1.0e-12 for value in entropy_production)
    and any(value > 1.0e-12 for value in entropy_production)
  )
  return (
    None if maximum_jump is None else float(maximum_jump),
    minimum_entropy,
    jump_verified,
    entropy_verified,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementCase:
  """One exact closure and a coarse-to-fine normal-offset ladder."""

  case_id: str
  closure: MocReflectedDomainGlobalPhysicalClosureResult
  normal_offsets_m: tuple[float, ...]
  reference_total_temperature_K: float
  sample_start_index: int = 1
  offset_side: float = 1.0
  target_side: Literal['upstream', 'downstream'] = 'upstream'
  gas_constant_J_kgK: float = 287.05
  max_pseudo_iterations: int = 400
  target_entropy_consistency_tolerance: float = 1.0e-4

  def __post_init__(self) -> None:
    case_id = str(self.case_id)
    if not case_id:
      raise ValueError('case_id must be non-empty')
    ####
    if not isinstance(
      self.closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError(
        'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
      )
    ####
    offsets = _offsets(self.normal_offsets_m)
    temperature = _positive(
      self.reference_total_temperature_K,
      'reference_total_temperature_K',
    )
    gas_constant = _positive(self.gas_constant_J_kgK, 'gas_constant_J_kgK')
    tolerance = _positive(
      self.target_entropy_consistency_tolerance,
      'target_entropy_consistency_tolerance',
    )
    if (
      isinstance(self.sample_start_index, bool)
      or not isinstance(self.sample_start_index, int)
      or self.sample_start_index < 0
    ):
      raise ValueError('sample_start_index must be a nonnegative integer')
    ####
    side = float(self.offset_side)
    if not isfinite(side) or abs(abs(side) - 1.0) > 1.0e-12:
      raise ValueError('offset_side must be either -1 or +1')
    ####
    target_side = str(self.target_side)
    if target_side not in {'upstream', 'downstream'}:
      raise ValueError("target_side must be either 'upstream' or 'downstream'")
    ####
    if (
      isinstance(self.max_pseudo_iterations, bool)
      or not isinstance(self.max_pseudo_iterations, int)
      or self.max_pseudo_iterations < 1
    ):
      raise ValueError('max_pseudo_iterations must be a positive integer')
    ####
    object.__setattr__(self, 'case_id', case_id)
    object.__setattr__(self, 'normal_offsets_m', offsets)
    object.__setattr__(self, 'reference_total_temperature_K', temperature)
    object.__setattr__(self, 'offset_side', side)
    object.__setattr__(self, 'target_side', target_side)
    object.__setattr__(self, 'gas_constant_J_kgK', gas_constant)
    object.__setattr__(
      self,
      'target_entropy_consistency_tolerance',
      tolerance,
    )
  ####

  @property
  def source_closure_fingerprint(self) -> str:
    return moc_reflected_domain_global_physical_closure_fingerprint(
      self.closure
    )
  ####

  @property
  def offset_ladder_verified(self) -> bool:
    return _offset_ladder_verified(self.normal_offsets_m)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'case_id': self.case_id,
      'normal_offsets_m': self.normal_offsets_m,
      'reference_total_temperature_K': self.reference_total_temperature_K,
      'sample_start_index': self.sample_start_index,
      'offset_side': self.offset_side,
      'target_side': self.target_side,
      'gas_constant_J_kgK': self.gas_constant_J_kgK,
      'max_pseudo_iterations': self.max_pseudo_iterations,
      'target_entropy_consistency_tolerance': (
        self.target_entropy_consistency_tolerance
      ),
      'offset_ladder_verified': self.offset_ladder_verified,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'closure_status': self.closure.status.value,
      'closure_converged': self.closure.converged,
      'physical_closure_verified': self.closure.physical_closure_verified,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStep:
  """One fresh offset solve and independent equation replay."""

  case_id: str
  normal_offset_m: float
  closure: MocReflectedDomainGlobalPhysicalClosureResult
  request: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationRequest
  equation: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult
  audit: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit

  def __post_init__(self) -> None:
    case_id = str(self.case_id)
    if not case_id:
      raise ValueError('case_id must be non-empty')
    ####
    offset = _positive(self.normal_offset_m, 'normal_offset_m')
    if not isinstance(
      self.closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('closure must be a typed global physical closure')
    ####
    if not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationRequest,
    ):
      raise TypeError('request must be a typed upstream state-equation request')
    ####
    if not isinstance(
      self.equation,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
    ):
      raise TypeError('equation must be a typed upstream state-equation result')
    ####
    if not isinstance(
      self.audit,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit,
    ):
      raise TypeError('audit must be a typed upstream state-equation audit')
    ####
    if self.request.closure is not self.closure:
      raise ValueError('request must retain the exact source closure')
    ####
    if abs(self.request.normal_offset_m - offset) > max(1.0e-15, 1.0e-12 * offset):
      raise ValueError('request normal offset must match the retained step')
    ####
    if self.equation.request is not self.request:
      raise ValueError('equation must retain the exact offset request')
    ####
    if self.audit.result is not self.equation:
      raise ValueError('audit must retain the exact equation result')
    ####
    object.__setattr__(self, 'case_id', case_id)
    object.__setattr__(self, 'normal_offset_m', offset)
  ####

  @property
  def source_closure_fingerprint(self) -> str:
    return moc_reflected_domain_global_physical_closure_fingerprint(
      self.closure
    )
  ####

  @property
  def source_lineage_verified(self) -> bool:
    return bool(
      self.equation.source_closure is self.closure
      and self.equation.request is self.request
      and self.request.closure is self.closure
      and self.equation.target_frame_verified
      and self.equation.source_field_lineage_verified
    )
  ####

  @property
  def equation_consumption_verified(self) -> bool:
    return bool(self.equation.research_state_equation_consumed)
  ####

  @property
  def independent_audit_verified(self) -> bool:
    return bool(
      self.audit.converged
      and self.audit.result is self.equation
      and self.audit.target_boundary_replayed
      and self.audit.source_boundary_replayed
      and self.audit.entropy_target_replayed
      and self.audit.target_boundary_entropy_replayed
      and self.audit.residual_report_verified
    )
  ####

  @property
  def residual_metrics_finite(self) -> bool:
    return bool(
      self.equation.maximum_conservative_euler_residual is not None
      and isfinite(float(self.equation.maximum_conservative_euler_residual))
      and self.equation.maximum_conservative_euler_residual >= 0.0
      and self.equation.maximum_target_boundary_entropy_log_residual is not None
      and isfinite(
        float(self.equation.maximum_target_boundary_entropy_log_residual)
      )
      and self.equation.maximum_target_boundary_entropy_log_residual >= 0.0
      and self.equation.maximum_target_cell_entropy_log_residual is not None
      and isfinite(
        float(self.equation.maximum_target_cell_entropy_log_residual)
      )
      and self.equation.maximum_target_cell_entropy_log_residual >= 0.0
      and self.equation.maximum_entropy_flux_defect is not None
      and isfinite(float(self.equation.maximum_entropy_flux_defect))
      and self.equation.maximum_entropy_flux_defect >= 0.0
    )
  ####

  @property
  def shock_jump_verified(self) -> bool:
    return _shock_jump_diagnostics(self.closure)[2]
  ####

  @property
  def shock_entropy_production_verified(self) -> bool:
    return _shock_jump_diagnostics(self.closure)[3]
  ####

  @property
  def fidelity_isolation_verified(self) -> bool:
    return bool(
      self.equation.chain_promotion_blocked
      and not self.equation.production_claim_allowed
      and not self.equation.canonical_free_boundary_verified
      and not self.equation.global_coupling_verified
      and self.audit.chain_promotion_blocked
      and not self.audit.production_claim_allowed
      and not self.audit.canonical_free_boundary_verified
      and not self.audit.global_coupling_verified
    )
  ####

  @property
  def locally_verified(self) -> bool:
    return bool(
      self.equation.status
      in {
        MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationStatus
        .CONVERGED_LOCAL_RESEARCH_UPSTREAM_STATE_EQUATION,
        MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationStatus
        .COMPLETED_RESEARCH_UPSTREAM_STATE_EQUATION_WITH_OPEN_RESIDUAL,
      }
      and self.source_lineage_verified
      and self.equation_consumption_verified
      and self.independent_audit_verified
      and self.residual_metrics_finite
      and self.shock_jump_verified
      and self.shock_entropy_production_verified
      and self.fidelity_isolation_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'case_id': self.case_id,
      'normal_offset_m': self.normal_offset_m,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'source_lineage_verified': self.source_lineage_verified,
      'equation_consumption_verified': self.equation_consumption_verified,
      'independent_audit_verified': self.independent_audit_verified,
      'residual_metrics_finite': self.residual_metrics_finite,
      'shock_jump_verified': self.shock_jump_verified,
      'shock_entropy_production_verified': (
        self.shock_entropy_production_verified
      ),
      'fidelity_isolation_verified': self.fidelity_isolation_verified,
      'locally_verified': self.locally_verified,
      'maximum_conservative_euler_residual': (
        self.equation.maximum_conservative_euler_residual
      ),
      'maximum_target_boundary_entropy_log_residual': (
        self.equation.maximum_target_boundary_entropy_log_residual
      ),
      'maximum_target_cell_entropy_log_residual': (
        self.equation.maximum_target_cell_entropy_log_residual
      ),
      'maximum_entropy_flux_defect': self.equation.maximum_entropy_flux_defect,
      'maximum_shock_jump_residual': _shock_jump_diagnostics(self.closure)[0],
      'minimum_shock_entropy_production_over_R': (
        _shock_jump_diagnostics(self.closure)[1]
      ),
      'maximum_source_target_state_residual': _source_target_state_residual(
        self.equation
      ),
      'equation_status': self.equation.status.value,
      'audit_status': self.audit.status.value,
      'request': self.request.as_report(),
      'equation': self.equation.as_report(),
      'audit': self.audit.as_report(),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementMeasurement:
  """Cross-case offset evidence below the canonical promotion ceiling."""

  status: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStatus
  steps: tuple[
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStep,
    ...,
  ] = ()
  case_ids: tuple[str, ...] = ()
  normal_offsets_m: tuple[float, ...] = ()
  source_closure_fingerprints: tuple[str, ...] = ()
  maximum_conservative_euler_residuals: tuple[float | None, ...] = ()
  maximum_target_boundary_entropy_log_residuals: tuple[float | None, ...] = ()
  maximum_target_cell_entropy_log_residuals: tuple[float | None, ...] = ()
  maximum_entropy_flux_defects: tuple[float | None, ...] = ()
  target_sides: tuple[str, ...] = ()
  maximum_source_target_state_residuals: tuple[float | None, ...] = ()
  maximum_shock_jump_residuals: tuple[float | None, ...] = ()
  minimum_shock_entropy_production_over_R: tuple[float | None, ...] = ()
  case_ids_verified: bool = False
  source_closure_bindings_verified: bool = False
  distinct_source_closures_verified: bool = False
  offset_ladders_verified: bool = False
  equation_consumption_verified: bool = False
  independent_audits_verified: bool = False
  residual_metrics_finite: bool = False
  entropy_residual_trends_verified: bool = False
  smooth_side_refinement_verified: bool = False
  shock_jump_verified: bool = False
  shock_entropy_production_verified: bool = False
  local_coverage_verified: bool = False
  cross_case_coverage_verified: bool = False
  fidelity_isolation_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  external_validation_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  operator_id: str = (
    MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_OFFSET_REFINEMENT_OPERATOR_ID
  )
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStatus,
    ):
      raise TypeError('status must be a typed offset-refinement status')
    ####
    steps = tuple(self.steps)
    if any(
      not isinstance(
        step,
        MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStep,
      )
      for step in steps
    ):
      raise TypeError('steps must contain typed offset-refinement steps')
    ####
    summaries = {
      'case_ids': tuple(str(value) for value in self.case_ids),
      'normal_offsets_m': tuple(float(value) for value in self.normal_offsets_m),
      'source_closure_fingerprints': tuple(
        str(value) for value in self.source_closure_fingerprints
      ),
      'maximum_conservative_euler_residuals': tuple(
        self.maximum_conservative_euler_residuals
      ),
      'maximum_target_boundary_entropy_log_residuals': tuple(
        self.maximum_target_boundary_entropy_log_residuals
      ),
      'maximum_target_cell_entropy_log_residuals': tuple(
        self.maximum_target_cell_entropy_log_residuals
      ),
      'maximum_entropy_flux_defects': tuple(self.maximum_entropy_flux_defects),
      'target_sides': tuple(str(value) for value in self.target_sides),
      'maximum_source_target_state_residuals': tuple(
        self.maximum_source_target_state_residuals
      ),
      'maximum_shock_jump_residuals': tuple(self.maximum_shock_jump_residuals),
      'minimum_shock_entropy_production_over_R': tuple(
        self.minimum_shock_entropy_production_over_R
      ),
    }
    if any(len(value) != len(steps) for value in summaries.values()):
      raise ValueError('offset-refinement summaries must match the step count')
    ####
    for name in (
      'maximum_conservative_euler_residuals',
      'maximum_target_boundary_entropy_log_residuals',
      'maximum_target_cell_entropy_log_residuals',
      'maximum_entropy_flux_defects',
      'maximum_source_target_state_residuals',
      'maximum_shock_jump_residuals',
    ):
      if any(
        value is not None
        and (not isfinite(float(value)) or float(value) < 0.0)
        for value in summaries[name]
      ):
        raise ValueError(f'{name} must contain finite nonnegative values or None')
      ####
    ####
    if any(
      value is not None
      and (not isfinite(float(value)))
      for value in summaries['minimum_shock_entropy_production_over_R']
    ):
      raise ValueError(
        'minimum_shock_entropy_production_over_R must contain finite values '
        'or None'
      )
    ####
    for name in (
      'case_ids_verified',
      'source_closure_bindings_verified',
      'distinct_source_closures_verified',
      'offset_ladders_verified',
      'equation_consumption_verified',
      'independent_audits_verified',
      'residual_metrics_finite',
      'entropy_residual_trends_verified',
      'smooth_side_refinement_verified',
      'shock_jump_verified',
      'shock_entropy_production_verified',
      'local_coverage_verified',
      'cross_case_coverage_verified',
      'fidelity_isolation_verified',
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
      raise ValueError('offset refinement cannot claim global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('offset refinement must remain promotion-blocked')
    ####
    object.__setattr__(self, 'steps', steps)
    for name, value in summaries.items():
      object.__setattr__(self, name, value)
    ####
    object.__setattr__(self, 'operator_id', str(self.operator_id))
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      in {
        MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStatus
        .CONVERGED_LOCAL_RESEARCH_COVERAGE,
        MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStatus
        .CONVERGED_CROSS_CASE_RESEARCH_COVERAGE,
      }
      and self.local_coverage_verified
      and (
        self.entropy_residual_trends_verified
        or self.smooth_side_refinement_verified
      )
      and self.fidelity_isolation_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': self.operator_id,
      'status': self.status.value,
      'converged': self.converged,
      'case_ids': self.case_ids,
      'normal_offsets_m': self.normal_offsets_m,
      'source_closure_fingerprints': self.source_closure_fingerprints,
      'maximum_conservative_euler_residuals': (
        self.maximum_conservative_euler_residuals
      ),
      'maximum_target_boundary_entropy_log_residuals': (
        self.maximum_target_boundary_entropy_log_residuals
      ),
      'maximum_target_cell_entropy_log_residuals': (
        self.maximum_target_cell_entropy_log_residuals
      ),
      'maximum_entropy_flux_defects': self.maximum_entropy_flux_defects,
      'target_sides': self.target_sides,
      'maximum_source_target_state_residuals': (
        self.maximum_source_target_state_residuals
      ),
      'maximum_shock_jump_residuals': self.maximum_shock_jump_residuals,
      'minimum_shock_entropy_production_over_R': (
        self.minimum_shock_entropy_production_over_R
      ),
      'checks': {
        'case_ids_verified': self.case_ids_verified,
        'source_closure_bindings_verified': (
          self.source_closure_bindings_verified
        ),
        'distinct_source_closures_verified': (
          self.distinct_source_closures_verified
        ),
        'offset_ladders_verified': self.offset_ladders_verified,
        'equation_consumption_verified': self.equation_consumption_verified,
        'independent_audits_verified': self.independent_audits_verified,
        'residual_metrics_finite': self.residual_metrics_finite,
        'entropy_residual_trends_verified': (
          self.entropy_residual_trends_verified
        ),
        'smooth_side_refinement_verified': self.smooth_side_refinement_verified,
        'shock_jump_verified': self.shock_jump_verified,
        'shock_entropy_production_verified': (
          self.shock_entropy_production_verified
        ),
        'local_coverage_verified': self.local_coverage_verified,
        'cross_case_coverage_verified': self.cross_case_coverage_verified,
        'fidelity_isolation_verified': self.fidelity_isolation_verified,
        'canonical_free_boundary_verified': False,
        'global_coupling_verified': False,
        'external_validation_verified': False,
        'chain_promotion_blocked': True,
        'production_claim_allowed': False,
      },
      'steps': tuple(step.as_report() for step in self.steps),
      'claim_status': (
        'research-only normal-offset sensitivity evidence for an explicit '
        'upstream or downstream state/entropy interface strip; canonical '
        'global closure, physical validation, and production promotion remain '
        'open'
      ),
      'message': self.message,
    }
  ####
####


def _summary(
  steps: Sequence[
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStep,
  ],
) -> dict[str, tuple[Any, ...]]:
  return {
    'case_ids': tuple(step.case_id for step in steps),
    'normal_offsets_m': tuple(step.normal_offset_m for step in steps),
    'source_closure_fingerprints': tuple(
      step.source_closure_fingerprint for step in steps
    ),
    'maximum_conservative_euler_residuals': tuple(
      step.equation.maximum_conservative_euler_residual for step in steps
    ),
    'maximum_target_boundary_entropy_log_residuals': tuple(
      step.equation.maximum_target_boundary_entropy_log_residual
      for step in steps
    ),
    'maximum_target_cell_entropy_log_residuals': tuple(
      step.equation.maximum_target_cell_entropy_log_residual
      for step in steps
    ),
    'maximum_entropy_flux_defects': tuple(
      step.equation.maximum_entropy_flux_defect for step in steps
    ),
    'target_sides': tuple(step.request.target_side for step in steps),
    'maximum_source_target_state_residuals': tuple(
      _source_target_state_residual(step.equation) for step in steps
    ),
    'maximum_shock_jump_residuals': tuple(
      _shock_jump_diagnostics(step.closure)[0] for step in steps
    ),
    'minimum_shock_entropy_production_over_R': tuple(
      _shock_jump_diagnostics(step.closure)[1] for step in steps
    ),
  }
####


def _measurement(
  status: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStatus,
  message: str,
  *,
  steps: Sequence[
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStep,
  ] = (),
  **flags: bool,
) -> MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementMeasurement:
  retained = tuple(steps)
  return MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementMeasurement(
    status=status,
    steps=retained,
    **_summary(retained),
    **flags,
    message=message,
  )
####


def _group_indices(
  steps: Sequence[
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStep,
  ],
) -> dict[str, list[int]]:
  grouped: dict[str, list[int]] = {}
  for index, step in enumerate(steps):
    grouped.setdefault(step.case_id, []).append(index)
  ####
  return grouped
####


def measure_reflected_domain_global_mixed_regime_upstream_state_equation_offset_refinement(
  steps: Sequence[
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStep,
  ],
  *,
  expected_case_ids: Sequence[str] | None = None,
) -> MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementMeasurement:
  """Audit exact source lineage and entropy descent across offset ladders."""

  status_type = (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStatus
  )
  try:
    retained = tuple(steps)
  except TypeError:
    return _measurement(status_type.INVALID_INPUT, 'steps must be iterable')
  ####
  if len(retained) < 2:
    return _measurement(
      status_type.INVALID_INPUT,
      'offset refinement requires at least two steps',
    )
  ####
  if any(
    not isinstance(
      step,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStep,
    )
    for step in retained
  ):
    return _measurement(
      status_type.INVALID_INPUT,
      'steps must contain typed offset-refinement steps',
    )
  ####
  grouped = _group_indices(retained)
  actual_case_ids = tuple(grouped)
  expected = (
    None
    if expected_case_ids is None
    else tuple(str(value) for value in expected_case_ids)
  )
  case_ids_verified = bool(
    actual_case_ids
    and all(actual_case_ids)
    and len(actual_case_ids) == len(set(actual_case_ids))
    and (expected is None or actual_case_ids == expected)
  )
  source_bindings = all(step.source_lineage_verified for step in retained)
  distinct_sources = bool(
    len(grouped) >= 2
    and len({
      retained[indices[0]].source_closure_fingerprint
      for indices in grouped.values()
    }) == len(grouped)
  )
  offset_ladders = bool(
    all(
      len(indices) >= 2
      and _offset_ladder_verified(
        tuple(retained[index].normal_offset_m for index in indices)
      )
      for indices in grouped.values()
    )
  )
  equations = all(step.equation_consumption_verified for step in retained)
  audits = all(step.independent_audit_verified for step in retained)
  metrics = all(step.residual_metrics_finite for step in retained)
  shock_jump = all(step.shock_jump_verified for step in retained)
  shock_entropy = all(
    step.shock_entropy_production_verified for step in retained
  )
  fidelity = all(step.fidelity_isolation_verified for step in retained)
  target_sides = tuple(step.request.target_side for step in retained)
  target_side_verified = bool(
    target_sides
    and all(value in {'upstream', 'downstream'} for value in target_sides)
    and len(set(target_sides)) == 1
    and all(
      len({retained[index].request.target_side for index in indices}) == 1
      for indices in grouped.values()
    )
  )
  entropy_trends = bool(
    all(
      _residual_trend_verified(
        tuple(
          retained[index].equation.maximum_target_cell_entropy_log_residual
          for index in indices
        )
      )
      for indices in grouped.values()
    )
  )
  smooth_side_refinement = bool(
    target_side_verified
    and target_sides[0] == 'downstream'
    and all(
      _residual_trend_verified(
        tuple(
          _source_target_state_residual(retained[index].equation)
          for index in indices
        )
      )
      for indices in grouped.values()
    )
  )
  side_gate = (
    entropy_trends
    if target_side_verified and target_sides[0] == 'upstream'
    else smooth_side_refinement
    if target_side_verified and target_sides[0] == 'downstream'
    else False
  )
  local = bool(
    case_ids_verified
    and source_bindings
    and offset_ladders
    and equations
    and audits
    and metrics
    and shock_jump
    and shock_entropy
    and side_gate
    and fidelity
  )
  cross_case = bool(local and distinct_sources)
  if not case_ids_verified:
    status = status_type.CASE_ID_FAILURE
    message = 'offset-refinement case IDs are missing or unexpected'
  elif not target_side_verified:
    status = status_type.TARGET_SIDE_FAILURE
    message = (
      'all offset steps must retain one explicit, consistent target side '
      '(upstream or downstream)'
    )
  elif not offset_ladders:
    status = status_type.OFFSET_FAILURE
    message = 'every named case must retain at least two decreasing offsets'
  elif not source_bindings:
    status = status_type.LINEAGE_FAILURE
    message = 'one or more offset steps lost exact closure lineage'
  elif not equations:
    status = status_type.EQUATION_FAILURE
    message = 'one or more offset steps did not prove equation consumption'
  elif not audits:
    status = status_type.AUDIT_FAILURE
    message = 'one or more offset steps failed independent equation replay'
  elif not metrics:
    status = status_type.METRIC_FAILURE
    message = 'one or more offset steps retained non-finite residual metrics'
  elif not shock_jump:
    status = status_type.SHOCK_JUMP_FAILURE
    message = 'one or more offset steps lost verified Rankine-Hugoniot jump evidence'
  elif not shock_entropy:
    status = status_type.ENTROPY_PRODUCTION_FAILURE
    message = (
      'one or more offset steps lost nonnegative one-sided shock entropy '
      'production evidence'
    )
  elif target_sides[0] == 'upstream' and not entropy_trends:
    status = status_type.TREND_FAILURE
    message = (
      'target-boundary entropy residual did not show strict coarse-to-fine '
      'descent for every named source closure'
    )
  elif target_sides[0] == 'downstream' and not smooth_side_refinement:
    status = status_type.SMOOTH_SIDE_TREND_FAILURE
    message = (
      'downstream smooth-side source/target conservative mismatch did not '
      'show strict coarse-to-fine descent for every named source closure'
    )
  elif not fidelity:
    status = status_type.FIDELITY_FAILURE
    message = 'one or more offset steps weakened the research-only promotion block'
  elif cross_case:
    status = status_type.CONVERGED_CROSS_CASE_RESEARCH_COVERAGE
    message = (
      'fresh upstream state/entropy equations and independent replays show '
      'coarse-to-fine target-entropy descent across distinct source closures; '
      'the zero-width limit and canonical global closure remain open'
    )
  else:
    status = status_type.CONVERGED_LOCAL_RESEARCH_COVERAGE
    message = (
      'fresh upstream state/entropy equations and independent replays show '
      'coarse-to-fine target-entropy descent; no canonical coupling is inferred'
    )
  ####
  return _measurement(
    status,
    message,
    steps=retained,
    case_ids_verified=case_ids_verified,
    source_closure_bindings_verified=source_bindings,
    distinct_source_closures_verified=distinct_sources,
    offset_ladders_verified=offset_ladders,
    equation_consumption_verified=equations,
    independent_audits_verified=audits,
    residual_metrics_finite=metrics,
    shock_jump_verified=shock_jump,
    shock_entropy_production_verified=shock_entropy,
    entropy_residual_trends_verified=entropy_trends,
    smooth_side_refinement_verified=smooth_side_refinement,
    local_coverage_verified=local,
    cross_case_coverage_verified=cross_case,
    fidelity_isolation_verified=fidelity,
  )
####


def run_reflected_domain_global_mixed_regime_upstream_state_equation_offset_refinement(
  cases: Sequence[
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementCase,
  ],
  *,
  expected_case_ids: Sequence[str] | None = None,
) -> MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementMeasurement:
  """Freshly execute every declared source-closure/offset pair."""

  status_type = (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStatus
  )
  try:
    retained_cases = tuple(cases)
  except TypeError:
    return _measurement(status_type.INVALID_INPUT, 'cases must be iterable')
  ####
  if not retained_cases:
    return _measurement(status_type.INVALID_INPUT, 'cases must not be empty')
  ####
  if any(
    not isinstance(
      case,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementCase,
    )
    for case in retained_cases
  ):
    return _measurement(
      status_type.INVALID_INPUT,
      'cases must contain typed offset-refinement cases',
    )
  ####
  case_ids = tuple(case.case_id for case in retained_cases)
  if len(set(case_ids)) != len(case_ids):
    return _measurement(
      status_type.CASE_ID_FAILURE,
      'offset-refinement case IDs must be unique',
    )
  ####
  retained_steps: list[
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStep
  ] = []
  for case in retained_cases:
    for offset in case.normal_offsets_m:
      try:
        request = (
          build_reflected_domain_global_mixed_regime_upstream_state_equation_request_from_global_shock_frontier(
            case.closure,
            reference_total_temperature_K=case.reference_total_temperature_K,
            gas_constant_J_kgK=case.gas_constant_J_kgK,
            sample_start_index=case.sample_start_index,
            normal_offset_m=offset,
            offset_side=case.offset_side,
            max_pseudo_iterations=case.max_pseudo_iterations,
            target_entropy_consistency_tolerance=(
              case.target_entropy_consistency_tolerance
            ),
            target_side=case.target_side,
          )
        )
        equation = solve_reflected_domain_global_mixed_regime_upstream_state_equation(
          request
        )
        audit = audit_reflected_domain_global_mixed_regime_upstream_state_equation(
          equation
        )
        retained_steps.append(
          MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationOffsetRefinementStep(
            case_id=case.case_id,
            normal_offset_m=offset,
            closure=case.closure,
            request=request,
            equation=equation,
            audit=audit,
          )
        )
      except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
        return _measurement(
          status_type.CASE_FAILURE,
          f'case {case.case_id} offset {offset} failed: {error}',
          steps=retained_steps,
        )
      ####
    ####
  ####
  return measure_reflected_domain_global_mixed_regime_upstream_state_equation_offset_refinement(
    retained_steps,
    expected_case_ids=expected_case_ids,
  )
####
