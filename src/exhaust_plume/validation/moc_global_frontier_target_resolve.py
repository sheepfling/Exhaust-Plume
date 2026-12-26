"""Bounded global-frontier target-guided re-solve evidence.

The downstream feedback lane can now produce an exact, solver-owned target
packet.  This module consumes that packet by re-solving the retained global
closure for each declared compression-envelope candidate and selecting the
candidate with the smallest measured target residual.

This is deliberately a bounded research seam.  The default target-guided
mode scores candidate selection without changing the source field.  An
explicit opt-in mode consumes the target through the solver-owned ambient
pressure path before a fresh global solve, with a second opt-in for the
stricter target-geometry/tangent seam.  Neither mode is a mixed-regime
boundary condition or a production claim: global-coupling, canonical-
boundary, and promotion gates remain closed until the downstream field is
iterated back and independently verified.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import isfinite
from typing import Any, Mapping, Sequence

from exhaust_plume.models.moc.global_frontier_reconciliation import (
  MocReflectedDomainGlobalFrontierReconciliationRequest,
  moc_reflected_domain_global_frontier_proposal_fingerprint,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  solve_reflected_domain_global_physical_closure,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.models.moc.physical_field_euler_reconciliation import (
  MocPhysicalFieldEulerBoundaryPressureTarget,
)
from exhaust_plume.models.moc.reflected_domain import ShockBranch
from exhaust_plume.validation.moc_global_frontier_target_pressure_reconciliation import (
  MocReflectedDomainGlobalFrontierTargetPressureReconciliationResult,
  run_reflected_domain_global_frontier_target_pressure_reconciliation,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_FRONTIER_TARGET_RESOLVE_OPERATOR_ID',
  'MOC_REFLECTED_DOMAIN_GLOBAL_FRONTIER_EXACT_AMBIENT_FRAME_TARGET_MODEL',
  'MocReflectedDomainGlobalFrontierTargetResolveStatus',
  'MocReflectedDomainGlobalFrontierTargetResolveCandidate',
  'MocReflectedDomainGlobalFrontierTargetResolveResult',
  'run_reflected_domain_global_frontier_target_guided_resolve',
)


MOC_REFLECTED_DOMAIN_GLOBAL_FRONTIER_TARGET_RESOLVE_OPERATOR_ID = (
  'op.moc.reflected-domain.global-frontier-target-guided-resolve'
)
MOC_REFLECTED_DOMAIN_GLOBAL_FRONTIER_EXACT_AMBIENT_FRAME_TARGET_MODEL = (
  'research-global-frontier-exact-ambient-frame-target-v1'
)


class MocReflectedDomainGlobalFrontierTargetResolveStatus(str, Enum):
  """Outcome of one bounded target-guided global re-solve ladder."""

  CONVERGED_TARGET_GUIDED_RESEARCH_RESOLVE = (
    'converged-target-guided-research-global-resolve'
  )
  INVALID_INPUT = 'invalid_input'
  SOURCE_CLOSURE_FAILURE = 'global-frontier-source-closure-failure'
  CANDIDATE_RESOLVE_FAILURE = 'global-frontier-candidate-resolve-failure'
  TARGET_COVERAGE_FAILURE = 'global-frontier-target-coverage-failure'
  TARGET_MISMATCH = 'global-frontier-target-mismatch'
  TARGET_PRESSURE_FAILURE = 'global-frontier-target-pressure-failure'
  FIDELITY_FAILURE = 'global-frontier-fidelity-isolation-failure'
####


def _sample_boundary_at_x(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  x_m: float,
  *,
  position_tolerance_m: float,
) -> tuple[float, float, float] | None:
  """Interpolate one retained global boundary sample without extrapolation."""

  boundary = closure.downstream_boundary
  if boundary is None or not boundary.samples_available:
    return None
  ####
  points = boundary.boundary_points_m
  states = boundary.boundary_states
  pressures = boundary.boundary_static_pressure_Pa
  if not (len(points) == len(states) == len(pressures) >= 2):
    return None
  ####
  if any(
    second[0] <= first[0] + position_tolerance_m
    for first, second in zip(points, points[1:])
  ):
    return None
  ####
  if (
    x_m < points[0][0] - position_tolerance_m
    or x_m > points[-1][0] + position_tolerance_m
  ):
    return None
  ####
  for index, (first, second) in enumerate(zip(points, points[1:])):
    if abs(x_m - first[0]) <= position_tolerance_m:
      return (
        float(first[1]),
        float(states[index].theta_rad),
        float(pressures[index]),
      )
    ####
    if x_m <= second[0] + position_tolerance_m:
      span = second[0] - first[0]
      if span <= position_tolerance_m:
        return None
      ####
      fraction = min(max((x_m - first[0]) / span, 0.0), 1.0)
      return (
        float(first[1] + fraction * (second[1] - first[1])),
        float(
          states[index].theta_rad
          + fraction * (states[index + 1].theta_rad - states[index].theta_rad)
        ),
        float(
          pressures[index]
          + fraction * (pressures[index + 1] - pressures[index])
        ),
      )
    ####
  ####
  if abs(x_m - points[-1][0]) <= position_tolerance_m:
    return (
      float(points[-1][1]),
      float(states[-1].theta_rad),
      float(pressures[-1]),
    )
  ####
  return None
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalFrontierTargetResolveCandidate:
  """One fresh global closure and its exact target residual measurement."""

  compression_envelope_skew: float
  closure: MocReflectedDomainGlobalPhysicalClosureResult | None
  global_target: MocPhysicalFieldEulerBoundaryPressureTarget | None = None
  global_target_consumed: bool = False
  global_target_geometry_consumed: bool = False
  target_pressure_reconciliation: (
    MocReflectedDomainGlobalFrontierTargetPressureReconciliationResult | None
  ) = None
  target_coordinate_residuals_m: tuple[float, ...] = ()
  target_tangent_residuals_rad: tuple[float, ...] = ()
  target_pressure_residuals_Pa: tuple[float, ...] = ()
  target_coverage_verified: bool = False
  target_residuals_finite: bool = False
  target_match_verified: bool = False
  fresh_global_solve_attempted: bool = True
  message: str = ''

  def __post_init__(self) -> None:
    skew = float(self.compression_envelope_skew)
    if not isfinite(skew) or abs(skew) > 1.0:
      raise ValueError(
        'compression_envelope_skew must be finite and within [-1, 1]'
      )
    ####
    if self.closure is not None and not isinstance(
      self.closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError(
        'closure must be a MocReflectedDomainGlobalPhysicalClosureResult or None'
      )
    ####
    if self.target_pressure_reconciliation is not None and not isinstance(
      self.target_pressure_reconciliation,
      MocReflectedDomainGlobalFrontierTargetPressureReconciliationResult,
    ):
      raise TypeError(
        'target_pressure_reconciliation must be a typed target-pressure '
        'reconciliation or None'
      )
    ####
    if self.global_target is not None and not isinstance(
      self.global_target,
      MocPhysicalFieldEulerBoundaryPressureTarget,
    ):
      raise TypeError(
        'global_target must be a '
        'MocPhysicalFieldEulerBoundaryPressureTarget or None'
      )
    ####
    for name in (
      'target_coordinate_residuals_m',
      'target_tangent_residuals_rad',
      'target_pressure_residuals_Pa',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if any(not isfinite(value) or value < 0.0 for value in values):
        raise ValueError(f'{name} must contain finite nonnegative values')
      ####
      object.__setattr__(self, name, values)
    ####
    lengths = {
      len(self.target_coordinate_residuals_m),
      len(self.target_tangent_residuals_rad),
      len(self.target_pressure_residuals_Pa),
    }
    if len(lengths) != 1:
      raise ValueError('target residual channels must have equal lengths')
    ####
    for name in (
      'target_coverage_verified',
      'target_residuals_finite',
      'target_match_verified',
      'fresh_global_solve_attempted',
      'global_target_consumed',
      'global_target_geometry_consumed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.global_target_geometry_consumed and not self.global_target_consumed:
      raise ValueError(
        'global_target_geometry_consumed requires global_target_consumed'
      )
    ####
    if self.target_match_verified and not (
      self.target_coverage_verified and self.target_residuals_finite
    ):
      raise ValueError(
        'target_match_verified requires covered finite target residuals'
      )
    ####
    object.__setattr__(self, 'compression_envelope_skew', skew)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def global_closure_verified(self) -> bool:
    return bool(
      self.closure is not None and self.closure.physical_closure_verified
    )
  ####

  @property
  def target_pressure_consumption_verified(self) -> bool:
    """Whether the optional fixed-front pressure consumer passed."""

    return bool(
      self.target_pressure_reconciliation is not None
      and self.target_pressure_reconciliation.converged_research_reconciliation
    )
  ####

  @property
  def target_residual_magnitude(self) -> float:
    """Return the largest unscaled residual channel for inspection."""

    if not (
      self.target_coverage_verified
      and self.target_residuals_finite
      and self.target_coordinate_residuals_m
    ):
      return float('inf')
    ####
    return max(
      max(self.target_coordinate_residuals_m),
      max(self.target_tangent_residuals_rad),
      max(self.target_pressure_residuals_Pa),
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'compression_envelope_skew': self.compression_envelope_skew,
      'global_target': (
        None if self.global_target is None else self.global_target.as_report()
      ),
      'global_target_consumed': self.global_target_consumed,
      'global_target_geometry_consumed': self.global_target_geometry_consumed,
      'global_closure_verified': self.global_closure_verified,
      'target_pressure_consumption_verified': (
        self.target_pressure_consumption_verified
      ),
      'target_coordinate_residuals_m': self.target_coordinate_residuals_m,
      'target_tangent_residuals_rad': self.target_tangent_residuals_rad,
      'target_pressure_residuals_Pa': self.target_pressure_residuals_Pa,
      'maximum_coordinate_residual_m': max(
        self.target_coordinate_residuals_m,
        default=None,
      ),
      'maximum_tangent_residual_rad': max(
        self.target_tangent_residuals_rad,
        default=None,
      ),
      'maximum_pressure_residual_Pa': max(
        self.target_pressure_residuals_Pa,
        default=None,
      ),
      'target_residual_magnitude': self.target_residual_magnitude,
      'target_coverage_verified': self.target_coverage_verified,
      'target_residuals_finite': self.target_residuals_finite,
      'target_match_verified': self.target_match_verified,
      'fresh_global_solve_attempted': self.fresh_global_solve_attempted,
      'closure': None if self.closure is None else self.closure.as_report(),
      'target_pressure_reconciliation': (
        None
        if self.target_pressure_reconciliation is None
        else self.target_pressure_reconciliation.as_report()
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalFrontierTargetResolveResult:
  """Measured result of a bounded target-guided global re-solve."""

  status: MocReflectedDomainGlobalFrontierTargetResolveStatus
  request: MocReflectedDomainGlobalFrontierReconciliationRequest
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult
  candidates: tuple[
    MocReflectedDomainGlobalFrontierTargetResolveCandidate,
    ...
  ] = ()
  selected_candidate_index: int | None = None
  target_lineage_verified: bool = False
  fresh_global_solve_invocation_verified: bool = False
  target_consumption_verified: bool = False
  target_coverage_verified: bool = False
  target_match_verified: bool = False
  target_pressure_consumption_requested: bool = False
  target_pressure_consumption_verified: bool = False
  global_target_consumption_requested: bool = False
  global_target_consumption_verified: bool = False
  global_target_geometry_consumption_requested: bool = False
  global_target_geometry_frame_mapping_requested: bool = False
  global_target_geometry_consumed: bool = False
  global_coupling_verified: bool = False
  downstream_boundary_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalFrontierTargetResolveStatus,
    ):
      raise TypeError(
        'status must be a '
        'MocReflectedDomainGlobalFrontierTargetResolveStatus'
      )
    ####
    if not isinstance(
      self.request,
      MocReflectedDomainGlobalFrontierReconciliationRequest,
    ):
      raise TypeError(
        'request must be a '
        'MocReflectedDomainGlobalFrontierReconciliationRequest'
      )
    ####
    if not isinstance(
      self.source_closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError(
        'source_closure must be a '
        'MocReflectedDomainGlobalPhysicalClosureResult'
      )
    ####
    candidates = tuple(self.candidates)
    if any(
      not isinstance(
        candidate,
        MocReflectedDomainGlobalFrontierTargetResolveCandidate,
      )
      for candidate in candidates
    ):
      raise TypeError(
        'candidates must contain typed target-resolve candidate values'
      )
    ####
    if self.selected_candidate_index is not None and (
      isinstance(self.selected_candidate_index, bool)
      or not isinstance(self.selected_candidate_index, int)
      or not 0 <= self.selected_candidate_index < len(candidates)
    ):
      raise ValueError('selected_candidate_index must select a retained candidate')
    ####
    for name in (
      'target_lineage_verified',
      'fresh_global_solve_invocation_verified',
      'target_consumption_verified',
      'target_coverage_verified',
      'target_match_verified',
      'target_pressure_consumption_requested',
      'target_pressure_consumption_verified',
      'global_target_consumption_requested',
      'global_target_consumption_verified',
      'global_target_geometry_consumption_requested',
      'global_target_geometry_frame_mapping_requested',
      'global_target_geometry_consumed',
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
      raise ValueError(
        'target-guided research resolves cannot claim canonical global closure'
      )
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError(
        'target-guided research resolves must remain blocked from production'
      )
    ####
    if self.target_match_verified and not self.target_consumption_verified:
      raise ValueError(
        'target_match_verified requires a verified target consumption seam'
      )
    ####
    if (
      self.target_pressure_consumption_verified
      and not self.target_pressure_consumption_requested
    ):
      raise ValueError(
        'target_pressure_consumption_verified requires an explicit request'
      )
    ####
    if (
      self.global_target_geometry_consumption_requested
      and not self.global_target_consumption_requested
    ):
      raise ValueError(
        'global target geometry consumption requires an explicit global '
        'target consumption request'
      )
    ####
    if (
      self.global_target_geometry_frame_mapping_requested
      and not self.global_target_geometry_consumption_requested
    ):
      raise ValueError(
        'global target geometry frame mapping requires an explicit geometry '
        'consumption request'
      )
    ####
    if self.global_target_geometry_consumed and not (
      self.global_target_consumption_requested
      and self.global_target_consumption_verified
    ):
      raise ValueError(
        'global_target_geometry_consumed requires a verified global target '
        'consumption request'
      )
    ####
    object.__setattr__(self, 'candidates', candidates)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def selected_candidate(self) -> (
    MocReflectedDomainGlobalFrontierTargetResolveCandidate | None
  ):
    if self.selected_candidate_index is None:
      return None
    ####
    return self.candidates[self.selected_candidate_index]
  ####

  @property
  def converged_research_resolve(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalFrontierTargetResolveStatus
      .CONVERGED_TARGET_GUIDED_RESEARCH_RESOLVE
      and self.target_lineage_verified
      and self.fresh_global_solve_invocation_verified
      and self.target_consumption_verified
      and self.target_coverage_verified
      and self.target_match_verified
      and (
        not self.target_pressure_consumption_requested
        or self.target_pressure_consumption_verified
      )
      and (
        not self.global_target_consumption_requested
        or self.global_target_consumption_verified
      )
      and (
        not self.global_target_geometry_consumption_requested
        or self.global_target_geometry_consumed
      )
      and self.selected_candidate is not None
      and self.selected_candidate.global_closure_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': MOC_REFLECTED_DOMAIN_GLOBAL_FRONTIER_TARGET_RESOLVE_OPERATOR_ID,
      'status': self.status.value,
      'converged_research_resolve': self.converged_research_resolve,
      'target_lineage_verified': self.target_lineage_verified,
      'fresh_global_solve_invocation_verified': (
        self.fresh_global_solve_invocation_verified
      ),
      'target_consumption_verified': self.target_consumption_verified,
      'target_coverage_verified': self.target_coverage_verified,
      'target_match_verified': self.target_match_verified,
      'target_pressure_consumption_requested': (
        self.target_pressure_consumption_requested
      ),
      'target_pressure_consumption_verified': (
        self.target_pressure_consumption_verified
      ),
      'global_target_consumption_requested': (
        self.global_target_consumption_requested
      ),
      'global_target_consumption_verified': (
        self.global_target_consumption_verified
      ),
      'global_target_geometry_consumption_requested': (
        self.global_target_geometry_consumption_requested
      ),
      'global_target_geometry_frame_mapping_requested': (
        self.global_target_geometry_frame_mapping_requested
      ),
      'global_target_geometry_consumed': self.global_target_geometry_consumed,
      'selected_candidate_index': self.selected_candidate_index,
      'selected_candidate': (
        None
        if self.selected_candidate is None
        else self.selected_candidate.as_report()
      ),
      'candidate_count': len(self.candidates),
      'candidates': tuple(candidate.as_report() for candidate in self.candidates),
      'source_closure_fingerprint': (
        moc_reflected_domain_global_physical_closure_fingerprint(
          self.source_closure
        )
      ),
      'source_proposal_fingerprint': (
        moc_reflected_domain_global_frontier_proposal_fingerprint(
          self.request.proposal
        )
      ),
      'global_coupling_verified': self.global_coupling_verified,
      'downstream_boundary_closure_verified': (
        self.downstream_boundary_closure_verified
      ),
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'claim_status': (
        'research-only-target-guided-global-candidate-selection; the exact '
        'target guided fresh global solves but was not imposed as a canonical '
        'mixed-regime boundary condition'
      ),
      'request': self.request.as_report(),
      'message': self.message,
    }
  ####
####


def _invalid_result(
  status: MocReflectedDomainGlobalFrontierTargetResolveStatus,
  request: MocReflectedDomainGlobalFrontierReconciliationRequest,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult,
  message: str,
) -> MocReflectedDomainGlobalFrontierTargetResolveResult:
  return MocReflectedDomainGlobalFrontierTargetResolveResult(
    status=status,
    request=request,
    source_closure=source_closure,
    target_lineage_verified=request.lineage_verified,
    message=message,
  )
####


def _measure_candidate_target(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  request: MocReflectedDomainGlobalFrontierReconciliationRequest,
  *,
  position_tolerance_m: float,
  tangent_tolerance_rad: float,
  pressure_tolerance_fraction: float,
) -> tuple[
  tuple[float, ...],
  tuple[float, ...],
  tuple[float, ...],
  bool,
  bool,
  bool,
  str,
]:
  coordinate_residuals: list[float] = []
  tangent_residuals: list[float] = []
  pressure_residuals: list[float] = []
  for x_m, target_point, target_tangent, target_pressure in zip(
    request.target_x_stations_m,
    request.target_boundary_points_m,
    request.target_tangent_rad,
    request.target_static_pressure_Pa,
    strict=True,
  ):
    sample = _sample_boundary_at_x(
      closure,
      x_m,
      position_tolerance_m=position_tolerance_m,
    )
    if sample is None:
      return (), (), (), False, False, False, (
        'target station lies outside the retained fresh global boundary; '
        'no extrapolation or endpoint hold was attempted'
      )
    ####
    boundary_y, boundary_tangent, boundary_pressure = sample
    coordinate_residuals.append(abs(boundary_y - target_point[1]))
    tangent_residuals.append(abs(boundary_tangent - target_tangent))
    pressure_residuals.append(abs(boundary_pressure - target_pressure))
  ####
  residuals = (
    *coordinate_residuals,
    *tangent_residuals,
    *pressure_residuals,
  )
  finite = bool(residuals) and all(isfinite(value) for value in residuals)
  match = bool(
    finite
    and max(coordinate_residuals, default=float('inf')) <= position_tolerance_m
    and max(tangent_residuals, default=float('inf')) <= tangent_tolerance_rad
    and all(
      pressure_residual / max(abs(target_pressure), 1.0)
      <= pressure_tolerance_fraction
      for pressure_residual, target_pressure in zip(
        pressure_residuals,
        request.target_static_pressure_Pa,
        strict=True,
      )
    )
  )
  return (
    tuple(coordinate_residuals),
    tuple(tangent_residuals),
    tuple(pressure_residuals),
    True,
    finite,
    match,
    (
      'fresh global boundary covered the exact target and met the bounded '
      'research tolerances'
      if match
      else 'fresh global boundary covered the exact target but exceeded at '
      'least one bounded research tolerance'
    ),
  )
####


def _build_global_frontier_target(
  request: MocReflectedDomainGlobalFrontierReconciliationRequest,
) -> MocPhysicalFieldEulerBoundaryPressureTarget:
  """Build the exact solver target carried by one frontier request."""

  proposal_fingerprint = moc_reflected_domain_global_frontier_proposal_fingerprint(
    request.proposal
  )
  return MocPhysicalFieldEulerBoundaryPressureTarget(
    x_stations_m=request.target_x_stations_m,
    static_pressure_Pa=request.target_static_pressure_Pa,
    boundary_points_m=request.target_boundary_points_m,
    tangent_rad=request.target_tangent_rad,
    source_id=f'global-frontier-reconciliation-target:{proposal_fingerprint}',
    model='research-global-frontier-target-consumer-v1',
    source_closure_fingerprint=request.source_closure_fingerprint,
    source_proposal_fingerprint=proposal_fingerprint,
  )
####


def _interpolate_frame_value(
  stations: tuple[float, ...],
  values: tuple[float, ...],
  x_m: float,
  *,
  position_tolerance_m: float,
) -> float | None:
  """Interpolate one value in a declared station frame without extrapolation."""

  if len(stations) != len(values) or len(stations) < 2:
    return None
  ####
  x_value = float(x_m)
  tolerance = float(position_tolerance_m)
  if not isfinite(x_value) or not isfinite(tolerance) or tolerance <= 0.0:
    return None
  ####
  if (
    x_value < stations[0] - tolerance
    or x_value > stations[-1] + tolerance
  ):
    return None
  ####
  for index, (first, second) in enumerate(zip(stations, stations[1:])):
    if abs(x_value - first) <= tolerance:
      return values[index]
    ####
    if x_value <= second + tolerance:
      span = second - first
      if span <= 0.0:
        return None
      ####
      fraction = min(max((x_value - first) / span, 0.0), 1.0)
      return values[index] + fraction * (values[index + 1] - values[index])
    ####
  ####
  return values[-1]
####


def _build_global_frontier_exact_ambient_frame_target(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  request: MocReflectedDomainGlobalFrontierReconciliationRequest,
  *,
  position_tolerance_m: float,
  tangent_tolerance_rad: float,
  pressure_tolerance_fraction: float,
) -> MocPhysicalFieldEulerBoundaryPressureTarget:
  """Map a partial frontier correction onto the exact ambient station frame.

  The downstream response is measured on a smaller, often different station
  grid than the retained Euler ambient boundary.  Passing that sparse grid as
  geometry makes the boundary target a chordal approximation and can destroy
  the solver-owned characteristic/tangent seam even when the correction is
  zero.  This explicit research mapping preserves the exact source ambient
  samples and interpolates only the declared correction channels inside the
  response interval.  It never extrapolates outside either frame.
  """

  if not isinstance(
    closure,
    MocReflectedDomainGlobalPhysicalClosureResult,
  ):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if not isinstance(
    request,
    MocReflectedDomainGlobalFrontierReconciliationRequest,
  ):
    raise TypeError(
      'request must be a MocReflectedDomainGlobalFrontierReconciliationRequest'
    )
  ####
  if closure.global_euler is None or closure.global_euler.physical_field is None:
    raise ValueError(
      'exact ambient-frame mapping requires the retained global Euler field'
    )
  ####
  field = closure.global_euler.physical_field.field
  if field is None or not field.physical_closure_verified:
    raise ValueError(
      'exact ambient-frame mapping requires a verified physical field'
    )
  ####
  boundary = field.ambient_boundary
  base_points = tuple(boundary.points_m)
  base_states = tuple(boundary.states)
  base_pressures = tuple(float(value) for value in boundary.static_pressure_Pa)
  base_stations = tuple(float(point[0]) for point in base_points)
  base_ordinates = tuple(float(point[1]) for point in base_points)
  base_tangents = tuple(float(state.theta_rad) for state in base_states)
  if not (
    len(base_stations) == len(base_ordinates) == len(base_tangents)
    == len(base_pressures)
    and len(base_stations) >= 2
  ):
    raise ValueError(
      'exact ambient boundary does not retain aligned station, geometry, '
      'tangent, and pressure channels'
    )
  ####
  if any(
    second <= first + position_tolerance_m
    for first, second in zip(base_stations, base_stations[1:])
  ):
    raise ValueError(
      'exact ambient boundary station frame is not strictly increasing'
    )
  ####
  target_stations = tuple(request.target_x_stations_m)
  target_points = tuple(request.target_boundary_points_m)
  target_tangents = tuple(request.target_tangent_rad)
  target_pressures = tuple(request.target_static_pressure_Pa)
  reference_points = tuple(request.proposal.reference_boundary_points_m)
  reference_tangents = tuple(request.proposal.reference_tangent_rad)
  reference_pressures = tuple(request.proposal.reference_static_pressure_Pa)
  expected_count = len(target_stations)
  if expected_count < 2 or any(
    len(values) != expected_count
    for values in (
      target_points,
      target_tangents,
      target_pressures,
      reference_points,
      reference_tangents,
      reference_pressures,
    )
  ):
    raise ValueError(
      'frontier target and reference channels must be aligned for exact '
      'ambient-frame mapping'
    )
  ####
  if any(
    second <= first
    for first, second in zip(target_stations, target_stations[1:])
  ):
    raise ValueError('frontier target stations must be strictly increasing')
  ####
  target_min = target_stations[0]
  target_max = target_stations[-1]
  if (
    target_min < base_stations[0] - position_tolerance_m
    or target_max > base_stations[-1] + position_tolerance_m
  ):
    raise ValueError(
      'frontier target interval lies outside the exact ambient station frame; '
      'no extrapolation was attempted'
    )
  ####
  correction_ordinates: list[float] = []
  correction_tangents: list[float] = []
  correction_pressures: list[float] = []
  for (
    x_value,
    proposed_point,
    proposed_tangent,
    proposed_pressure,
    reference_point,
    reference_tangent,
    reference_pressure,
  ) in zip(
    target_stations,
    target_points,
    target_tangents,
    target_pressures,
    reference_points,
    reference_tangents,
    reference_pressures,
    strict=True,
  ):
    if abs(proposed_point[0] - x_value) > position_tolerance_m or abs(
      reference_point[0] - x_value
    ) > position_tolerance_m:
      raise ValueError(
        'frontier target/reference points do not retain their declared '
        'station frame'
      )
    ####
    base_ordinate = _interpolate_frame_value(
      base_stations,
      base_ordinates,
      x_value,
      position_tolerance_m=position_tolerance_m,
    )
    base_tangent = _interpolate_frame_value(
      base_stations,
      base_tangents,
      x_value,
      position_tolerance_m=position_tolerance_m,
    )
    base_pressure = _interpolate_frame_value(
      base_stations,
      base_pressures,
      x_value,
      position_tolerance_m=position_tolerance_m,
    )
    if base_ordinate is None or base_tangent is None or base_pressure is None:
      raise ValueError(
        'frontier target station is not covered by the exact ambient frame'
      )
    ####
    if (
      abs(reference_point[1] - base_ordinate) > position_tolerance_m
      or abs(reference_tangent - base_tangent) > tangent_tolerance_rad
      or abs(reference_pressure - base_pressure)
      / max(abs(base_pressure), 1.0)
      > pressure_tolerance_fraction
    ):
      raise ValueError(
        'frontier reference channels do not match the exact ambient frame; '
        'no translation or regridding was attempted'
      )
    ####
    if not isfinite(proposed_pressure) or proposed_pressure <= 0.0:
      raise ValueError('frontier target pressure must be finite and positive')
    ####
    correction_ordinates.append(proposed_point[1] - reference_point[1])
    correction_tangents.append(proposed_tangent - reference_tangent)
    correction_pressures.append(proposed_pressure - reference_pressure)
  ####
  mapped_points: list[tuple[float, float]] = []
  mapped_tangents: list[float] = []
  mapped_pressures: list[float] = []
  for x_value, base_ordinate, base_tangent, base_pressure in zip(
    base_stations,
    base_ordinates,
    base_tangents,
    base_pressures,
    strict=True,
  ):
    inside_interval = bool(
      target_min - position_tolerance_m <= x_value <= target_max + position_tolerance_m
    )
    if inside_interval:
      ordinate_correction = _interpolate_frame_value(
        target_stations,
        tuple(correction_ordinates),
        x_value,
        position_tolerance_m=position_tolerance_m,
      )
      tangent_correction = _interpolate_frame_value(
        target_stations,
        tuple(correction_tangents),
        x_value,
        position_tolerance_m=position_tolerance_m,
      )
      pressure_correction = _interpolate_frame_value(
        target_stations,
        tuple(correction_pressures),
        x_value,
        position_tolerance_m=position_tolerance_m,
      )
      if (
        ordinate_correction is None
        or tangent_correction is None
        or pressure_correction is None
      ):
        raise ValueError(
          'exact ambient-frame mapping could not interpolate an in-range '
          'frontier correction'
        )
      ####
    else:
      ordinate_correction = 0.0
      tangent_correction = 0.0
      pressure_correction = 0.0
    ####
    mapped_pressure = base_pressure + pressure_correction
    if not isfinite(mapped_pressure) or mapped_pressure <= 0.0:
      raise ValueError(
        'exact ambient-frame mapping produced a non-positive pressure target'
      )
    ####
    mapped_points.append((x_value, base_ordinate + ordinate_correction))
    mapped_tangents.append(base_tangent + tangent_correction)
    mapped_pressures.append(mapped_pressure)
  ####
  proposal_fingerprint = moc_reflected_domain_global_frontier_proposal_fingerprint(
    request.proposal
  )
  return MocPhysicalFieldEulerBoundaryPressureTarget(
    x_stations_m=base_stations,
    static_pressure_Pa=tuple(mapped_pressures),
    boundary_points_m=tuple(mapped_points),
    tangent_rad=tuple(mapped_tangents),
    source_id=(
      'global-frontier-exact-ambient-frame:'
      f'{proposal_fingerprint}'
    ),
    model=MOC_REFLECTED_DOMAIN_GLOBAL_FRONTIER_EXACT_AMBIENT_FRAME_TARGET_MODEL,
    source_closure_fingerprint=request.source_closure_fingerprint,
    source_proposal_fingerprint=request.source_proposal_fingerprint,
  )
####


def _global_frontier_target_consumption(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  target: MocPhysicalFieldEulerBoundaryPressureTarget,
) -> tuple[bool, bool]:
  """Verify exact target lineage after a fresh global solve."""

  source_band = closure.source_band
  consumed_target = (
    None if source_band is None else source_band.ambient_pressure_target
  )
  consumed = bool(
    closure.source_pressure_target_consumed
    and consumed_target is not None
    and consumed_target.source_closure_fingerprint
    == target.source_closure_fingerprint
    and consumed_target.source_proposal_fingerprint
    == target.source_proposal_fingerprint
    and consumed_target.composition_overlay_source_id == target.source_id
  )
  ambient_march = (
    None
    if closure.global_euler is None
    or closure.global_euler.physical_field is None
    else closure.global_euler.physical_field.ambient_march
  )
  geometry_consumed = bool(
    consumed
    and ambient_march is not None
    and ambient_march.ambient_pressure_target_consumed
    and ambient_march.ambient_pressure_target_source == consumed_target.source_id
    and ambient_march.ambient_pressure_target_geometry_consumed
  )
  return consumed, geometry_consumed
####


def _candidate_ambient_pressure_target(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
) -> MocPhysicalFieldEulerBoundaryPressureTarget:
  """Build the fresh candidate's full ambient base target without extrapolation."""

  if closure.global_euler is None or closure.global_euler.physical_field is None:
    raise ValueError('candidate closure retained no global physical field')
  ####
  field = closure.global_euler.physical_field.field
  if field is None or not field.physical_closure_verified:
    raise ValueError('candidate closure retained no verified physical field')
  ####
  boundary = field.ambient_boundary
  fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(closure)
  return MocPhysicalFieldEulerBoundaryPressureTarget(
    x_stations_m=tuple(point[0] for point in boundary.points_m),
    static_pressure_Pa=tuple(boundary.static_pressure_Pa),
    boundary_points_m=tuple(boundary.points_m),
    tangent_rad=tuple(state.theta_rad for state in boundary.states),
    source_id=f'candidate-global-ambient-boundary:{fingerprint}',
  )
####


def _candidate_target_score(
  candidate: MocReflectedDomainGlobalFrontierTargetResolveCandidate,
  request: MocReflectedDomainGlobalFrontierReconciliationRequest,
  *,
  position_tolerance_m: float,
  tangent_tolerance_rad: float,
  pressure_tolerance_fraction: float,
) -> float:
  if not (
    candidate.target_coverage_verified
    and candidate.target_residuals_finite
  ):
    return float('inf')
  ####
  return max(
    max(candidate.target_coordinate_residuals_m, default=float('inf'))
    / position_tolerance_m,
    max(candidate.target_tangent_residuals_rad, default=float('inf'))
    / tangent_tolerance_rad,
    max(
      (
        residual / max(abs(target_pressure), 1.0)
        for residual, target_pressure in zip(
          candidate.target_pressure_residuals_Pa,
          request.target_static_pressure_Pa,
          strict=True,
        )
      ),
      default=float('inf'),
    )
    / pressure_tolerance_fraction,
  )
####


def run_reflected_domain_global_frontier_target_guided_resolve(
  request: MocReflectedDomainGlobalFrontierReconciliationRequest,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  candidate_compression_envelope_skews: Sequence[float] | None = None,
  shock_angle_tolerance_rad: float = 0.02,
  position_tolerance_m: float = 5.0e-3,
  tangent_tolerance_rad: float = 5.0e-3,
  pressure_tolerance_fraction: float = 0.02,
  maximum_candidate_count: int = 8,
  consume_target_pressure: bool = False,
  target_pressure_reference_total_temperature_K: float = 1500.0,
  target_pressure_options: Mapping[str, Any] | None = None,
  compose_target_pressure_with_candidate_boundary: bool = False,
  target_pressure_composition_seam_tolerance_fraction: float = 0.25,
  consume_target_in_global_closure: bool = False,
  consume_target_geometry_in_global_closure: bool = False,
  reframe_target_geometry_to_source_ambient_boundary: bool = False,
) -> MocReflectedDomainGlobalFrontierTargetResolveResult:
  """Fresh-solve bounded global candidates against one exact target packet.

  The source band, outer/centerline source indices, and amplitude bracket come
  from the retained global solver result.  The target changes only candidate
  selection within that explicit family; it never changes the source field,
  extrapolates a state, or promotes the selected candidate.  When
  ``consume_target_pressure`` is enabled, the selected fresh candidate is also
  passed through the fixed-front conservative target-pressure consumer.  That
  optional step is a separate research gate and is never treated as canonical
  global boundary closure.  When
  ``compose_target_pressure_with_candidate_boundary`` is enabled, the fresh
  candidate's complete ambient boundary is supplied as an explicit base
  profile and the partial frontier packet is overlaid only on its declared
  station interval.  This opt-in composition still remains fixed-front
  research evidence.  When ``consume_target_in_global_closure`` is enabled,
  each fresh candidate consumes the exact frontier target through the
  solver-owned ambient pressure target path before the global remesh and
  Euler solve.  When
  ``consume_target_geometry_in_global_closure`` is also enabled, the stricter
  target coordinates and tangents are consumed by the solver-owned global
  Euler ambient-boundary seam.  The alternating source-band geometry remains
  solver-owned; an unreachable geometry target remains a typed failure and
  never falls back to pressure-only consumption.  These are real
  target-consumption re-solves, but they remain research evidence until the
  downstream mixed-regime field is iterated to a verified global fixed point.
  ``reframe_target_geometry_to_source_ambient_boundary`` is an explicit
  research mapping for downstream proposals whose station grid is coarser or
  different from the retained exact-Euler ambient boundary.  It preserves the
  source boundary's exact stations and applies only the proposal's declared
  in-range correction channels.  It requires target-geometry consumption and
  rejects a reference frame that does not match the source boundary; it never
  silently treats a sparse chordal target as solver-owned geometry.
  """

  if not isinstance(
    request,
    MocReflectedDomainGlobalFrontierReconciliationRequest,
  ):
    raise TypeError(
      'request must be a '
      'MocReflectedDomainGlobalFrontierReconciliationRequest'
    )
  ####
  if not isinstance(
    source_closure,
    MocReflectedDomainGlobalPhysicalClosureResult,
  ):
    raise TypeError(
      'source_closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  if not request.lineage_verified:
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'frontier request lineage is not verified',
    )
  ####
  source_fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(
    source_closure
  )
  if source_fingerprint != request.source_closure_fingerprint:
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'source closure does not match the exact frontier request fingerprint',
    )
  ####
  if not source_closure.converged or not source_closure.physical_closure_verified:
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.SOURCE_CLOSURE_FAILURE,
      request,
      source_closure,
      'target-guided global re-solving requires a locally verified source closure',
    )
  ####
  try:
    resolved_position_tolerance = float(position_tolerance_m)
    resolved_tangent_tolerance = float(tangent_tolerance_rad)
    resolved_pressure_tolerance = float(pressure_tolerance_fraction)
    resolved_shock_angle_tolerance = float(shock_angle_tolerance_rad)
  except (TypeError, ValueError) as error:
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      f'target-guided resolve tolerances must be numeric: {error}',
    )
  ####
  if not all(
    isfinite(value) and value > 0.0
    for value in (
      resolved_position_tolerance,
      resolved_tangent_tolerance,
      resolved_pressure_tolerance,
      resolved_shock_angle_tolerance,
    )
  ):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'target-guided resolve tolerances must be finite and positive',
    )
  ####
  if (
    isinstance(maximum_candidate_count, bool)
    or not isinstance(maximum_candidate_count, int)
    or maximum_candidate_count < 1
  ):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'maximum_candidate_count must be a positive integer',
    )
  ####
  remesh = source_closure.global_remesh
  selected_attempt = None if remesh is None else remesh.selected_attempt
  if remesh is None or selected_attempt is None or source_closure.source_band is None:
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.SOURCE_CLOSURE_FAILURE,
      request,
      source_closure,
      'source closure retained no complete remesh, selected attempt, or source band',
    )
  ####
  bracket = selected_attempt.first_cell_result.compression_amplitude_bracket
  selected_field = selected_attempt.first_cell_result.selected_physical_field
  if (
    bracket is None
    or len(bracket) != 2
    or selected_field is None
    or selected_field.field is None
  ):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.SOURCE_CLOSURE_FAILURE,
      request,
      source_closure,
      'source closure retained no solver-owned amplitude bracket or field sample count',
    )
  ####
  sample_count = len(selected_field.field.shock_boundary_points_m)
  if sample_count < 3:
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.SOURCE_CLOSURE_FAILURE,
      request,
      source_closure,
      'source closure retained too few shock samples for a fresh global resolve',
    )
  ####
  try:
    raw_skews = (
      remesh.compression_envelope_skews
      if candidate_compression_envelope_skews is None
      else tuple(candidate_compression_envelope_skews)
    )
    skews = tuple(float(value) for value in raw_skews)
  except (TypeError, ValueError) as error:
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      f'candidate_compression_envelope_skews must be numeric: {error}',
    )
  ####
  if (
    not skews
    or len(skews) > maximum_candidate_count
    or any(not isfinite(value) or abs(value) > 1.0 for value in skews)
    or len(set(skews)) != len(skews)
  ):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'candidate_compression_envelope_skews must be unique, bounded, and '
      f'contain at most {maximum_candidate_count} values',
    )
  ####
  if not isinstance(consume_target_pressure, bool):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'consume_target_pressure must be a bool',
    )
  ####
  if not isinstance(consume_target_in_global_closure, bool):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'consume_target_in_global_closure must be a bool',
    )
  ####
  if not isinstance(consume_target_geometry_in_global_closure, bool):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'consume_target_geometry_in_global_closure must be a bool',
    )
  ####
  if not isinstance(reframe_target_geometry_to_source_ambient_boundary, bool):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'reframe_target_geometry_to_source_ambient_boundary must be a bool',
    )
  ####
  if (
    consume_target_geometry_in_global_closure
    and not consume_target_in_global_closure
  ):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'target-geometry consumption requires consume_target_in_global_closure',
    )
  ####
  if (
    reframe_target_geometry_to_source_ambient_boundary
    and not consume_target_geometry_in_global_closure
  ):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'exact ambient-frame target mapping requires global target consumption',
    )
  ####
  if not isinstance(compose_target_pressure_with_candidate_boundary, bool):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'compose_target_pressure_with_candidate_boundary must be a bool',
    )
  ####
  if (
    compose_target_pressure_with_candidate_boundary
    and not consume_target_pressure
  ):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'target-pressure boundary composition requires consume_target_pressure',
    )
  ####
  if target_pressure_options is not None and not isinstance(
    target_pressure_options,
    Mapping,
  ):
    return _invalid_result(
      MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
      request,
      source_closure,
      'target_pressure_options must be a mapping when supplied',
    )
  ####
  global_target: MocPhysicalFieldEulerBoundaryPressureTarget | None = None
  if consume_target_in_global_closure:
    try:
      global_target = (
        _build_global_frontier_exact_ambient_frame_target(
          source_closure,
          request,
          position_tolerance_m=resolved_position_tolerance,
          tangent_tolerance_rad=resolved_tangent_tolerance,
          pressure_tolerance_fraction=resolved_pressure_tolerance,
        )
        if reframe_target_geometry_to_source_ambient_boundary
        else _build_global_frontier_target(request)
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _invalid_result(
        MocReflectedDomainGlobalFrontierTargetResolveStatus.INVALID_INPUT,
        request,
        source_closure,
        f'global frontier target construction failed: {error}',
      )
    ####
  ####
  candidates: list[MocReflectedDomainGlobalFrontierTargetResolveCandidate] = []
  for skew in skews:
    try:
      fresh_closure = solve_reflected_domain_global_physical_closure(
        source_closure.source_band,
        outer_source_indices=remesh.outer_source_indices,
        target_centerline_indices=remesh.target_centerline_indices,
        compression_turn_sign=remesh.compression_turn_sign,
        use_trace_referenced_profile=remesh.use_trace_referenced_profile,
        compression_amplitude_lower_rad=float(bracket[0]),
        compression_amplitude_upper_rad=float(bracket[1]),
        compression_envelope_skews=(skew,),
        incoming_handoff=source_closure.source_band.incoming_handoff,
        sample_count=sample_count,
        branch=ShockBranch.WEAK,
        shock_angle_tolerance_rad=resolved_shock_angle_tolerance,
        ambient_pressure_target=global_target,
        # A downstream frontier target describes the global ambient boundary;
        # the alternating source-band geometry remains solver-owned.  Route
        # the stricter geometry contract to the exact Euler ambient seam.
        consume_ambient_pressure_target_geometry=False,
        ambient_pressure_target_geometry_tolerance_rad=(
          resolved_tangent_tolerance
        ),
        ambient_pressure_target_geometry_position_tolerance_m=(
          resolved_position_tolerance
        ),
        use_composed_source_pressure_target_for_global_euler=(
          consume_target_in_global_closure
        ),
        consume_ambient_pressure_target_geometry_at_global_boundary=(
          consume_target_geometry_in_global_closure
        ),
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      candidates.append(
        MocReflectedDomainGlobalFrontierTargetResolveCandidate(
          compression_envelope_skew=skew,
          closure=None,
          global_target=global_target,
          fresh_global_solve_attempted=True,
          message=f'fresh global re-solve raised: {error}',
        )
      )
      continue
    ####
    if not fresh_closure.converged or not fresh_closure.physical_closure_verified:
      target_consumed, target_geometry_consumed = (
        _global_frontier_target_consumption(fresh_closure, global_target)
        if global_target is not None
        else (False, False)
      )
      candidates.append(
        MocReflectedDomainGlobalFrontierTargetResolveCandidate(
          compression_envelope_skew=skew,
          closure=fresh_closure,
          global_target=global_target,
          global_target_consumed=target_consumed,
          global_target_geometry_consumed=target_geometry_consumed,
          fresh_global_solve_attempted=True,
          message=(
            'fresh global re-solve retained a typed non-converged closure: '
            f'{fresh_closure.message}'
          ),
        )
      )
      continue
    ####
    (
      coordinate_residuals,
      tangent_residuals,
      pressure_residuals,
      coverage_verified,
      residuals_finite,
      match_verified,
      measurement_message,
    ) = _measure_candidate_target(
      fresh_closure,
      request,
      position_tolerance_m=resolved_position_tolerance,
      tangent_tolerance_rad=resolved_tangent_tolerance,
      pressure_tolerance_fraction=resolved_pressure_tolerance,
    )
    target_consumed, target_geometry_consumed = (
      _global_frontier_target_consumption(fresh_closure, global_target)
      if global_target is not None
      else (False, False)
    )
    candidates.append(
      MocReflectedDomainGlobalFrontierTargetResolveCandidate(
        compression_envelope_skew=skew,
        closure=fresh_closure,
        global_target=global_target,
        global_target_consumed=target_consumed,
        global_target_geometry_consumed=target_geometry_consumed,
        target_coordinate_residuals_m=coordinate_residuals,
        target_tangent_residuals_rad=tangent_residuals,
        target_pressure_residuals_Pa=pressure_residuals,
        target_coverage_verified=coverage_verified,
        target_residuals_finite=residuals_finite,
        target_match_verified=match_verified,
        fresh_global_solve_attempted=True,
        message=measurement_message,
      )
    )
  ####
  fresh_invocation_verified = bool(
    candidates and all(candidate.fresh_global_solve_attempted for candidate in candidates)
  )
  valid_indices = tuple(
    index
    for index, candidate in enumerate(candidates)
    if candidate.global_closure_verified
    and candidate.target_coverage_verified
    and candidate.target_residuals_finite
  )
  selected_index = (
    None
    if not valid_indices
    else min(
      valid_indices,
      key=lambda index: _candidate_target_score(
        candidates[index],
        request,
        position_tolerance_m=resolved_position_tolerance,
        tangent_tolerance_rad=resolved_tangent_tolerance,
        pressure_tolerance_fraction=resolved_pressure_tolerance,
      ),
    )
  )
  selected = None if selected_index is None else candidates[selected_index]
  target_coverage_verified = bool(
    selected is not None and selected.target_coverage_verified
  )
  target_match_verified = bool(
    selected is not None and selected.target_match_verified
  )
  target_consumption_verified = bool(
    request.lineage_verified
    and fresh_invocation_verified
    and selected is not None
    and target_coverage_verified
  )
  global_target_consumption_verified = bool(
    not consume_target_in_global_closure
    or (
      selected is not None
      and selected.global_target_consumed
    )
  )
  global_target_geometry_consumed = bool(
    selected is not None and selected.global_target_geometry_consumed
  )
  target_pressure_consumption_verified = False
  target_pressure_message: str | None = None
  if consume_target_pressure:
    if selected is None or selected.closure is None:
      target_pressure_message = (
        'fixed-front target-pressure consumption had no selected fresh '
        'candidate closure'
      )
    elif not target_match_verified:
      target_pressure_message = (
        'fixed-front target-pressure consumption requires a candidate that '
        'matches the exact frontier target'
      )
    else:
      try:
        base_target = None
        if compose_target_pressure_with_candidate_boundary:
          base_target = _candidate_ambient_pressure_target(selected.closure)
        ####
        target_pressure = (
          run_reflected_domain_global_frontier_target_pressure_reconciliation(
            request,
            source_closure,
            candidate_closure=selected.closure,
            reference_total_temperature_K=(
              target_pressure_reference_total_temperature_K
            ),
            request_options=target_pressure_options,
            base_target=base_target,
            target_composition_seam_pressure_tolerance_fraction=(
              target_pressure_composition_seam_tolerance_fraction
            ),
          )
        )
      except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
        target_pressure = None
        target_pressure_message = (
          f'fixed-front target-pressure consumer raised: {error}'
        )
      ####
      if target_pressure is not None:
        target_pressure_consumption_verified = bool(
          target_pressure.converged_research_reconciliation
        )
        if not target_pressure_consumption_verified:
          target_pressure_message = target_pressure.message
        ####
        selected = replace(
          selected,
          target_pressure_reconciliation=target_pressure,
        )
        assert selected_index is not None
        candidates[selected_index] = selected
      ####
    ####
  ####
  if selected is None:
    status = (
      MocReflectedDomainGlobalFrontierTargetResolveStatus.TARGET_COVERAGE_FAILURE
      if candidates
      else MocReflectedDomainGlobalFrontierTargetResolveStatus.CANDIDATE_RESOLVE_FAILURE
    )
    message = (
      'fresh global candidates did not produce a covered, locally verified '
      'boundary for the exact frontier target'
    )
  elif (
    consume_target_in_global_closure
    and (
      not global_target_consumption_verified
      or (
        consume_target_geometry_in_global_closure
        and not global_target_geometry_consumed
      )
    )
  ):
    status = MocReflectedDomainGlobalFrontierTargetResolveStatus.FIDELITY_FAILURE
    if not global_target_consumption_verified:
      message = (
        'the selected fresh global candidate did not retain exact '
        'solver-owned frontier target pressure consumption; no target was '
        'silently treated as consumed'
      )
    else:
      message = (
        'the selected fresh global candidate consumed frontier pressure but '
        'did not retain the requested solver-owned target geometry/tangent '
        'consumption; no geometry target was silently treated as consumed'
      )
    ####
  elif target_match_verified and (
    (not consume_target_pressure or target_pressure_consumption_verified)
  ):
    status = (
      MocReflectedDomainGlobalFrontierTargetResolveStatus
      .CONVERGED_TARGET_GUIDED_RESEARCH_RESOLVE
    )
    message = (
      'fresh global closure candidates were measured against the exact '
      'frontier target and the selected candidate passed bounded research '
      'tolerances'
      + (
        '; the exact target was consumed through the solver-owned global '
        'ambient path; canonical mixed-regime coupling remains open'
        if consume_target_in_global_closure
        else '; canonical global coupling remains open'
      )
    )
  elif target_match_verified and consume_target_pressure:
    status = MocReflectedDomainGlobalFrontierTargetResolveStatus.TARGET_PRESSURE_FAILURE
    message = (
      'fresh global candidate matched the frontier target, but the optional '
      'fixed-front target-pressure consumer did not converge: '
      f'{target_pressure_message or "no consumer result was retained"}'
    )
  else:
    status = MocReflectedDomainGlobalFrontierTargetResolveStatus.TARGET_MISMATCH
    message = (
      'fresh global closure candidates covered the exact frontier target, '
      'but none met all bounded target tolerances'
    )
  ####
  return MocReflectedDomainGlobalFrontierTargetResolveResult(
    status=status,
    request=request,
    source_closure=source_closure,
    candidates=tuple(candidates),
    selected_candidate_index=selected_index,
    target_lineage_verified=request.lineage_verified,
    fresh_global_solve_invocation_verified=fresh_invocation_verified,
    target_consumption_verified=target_consumption_verified,
    target_coverage_verified=target_coverage_verified,
    target_match_verified=target_match_verified,
    target_pressure_consumption_requested=consume_target_pressure,
    target_pressure_consumption_verified=target_pressure_consumption_verified,
    global_target_consumption_requested=consume_target_in_global_closure,
    global_target_consumption_verified=global_target_consumption_verified,
    global_target_geometry_consumption_requested=(
      consume_target_geometry_in_global_closure
    ),
    global_target_geometry_frame_mapping_requested=(
      reframe_target_geometry_to_source_ambient_boundary
    ),
    global_target_geometry_consumed=global_target_geometry_consumed,
    message=message,
  )
####
