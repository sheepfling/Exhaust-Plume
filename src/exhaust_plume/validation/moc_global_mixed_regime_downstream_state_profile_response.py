"""Research-only complete downstream response from conservative trace controls.

The local state-profile Jacobian differentiates one top-face trace flux.  It
does not represent the five aggregate downstream conservative channels after
the complete coupled-Euler field is re-solved.  This module measures that
missing response explicitly with central finite differences of the exact
entropy-compatible state consumer.

The controls are four dimensionless, uniform conservative-profile modes.  Each
mode uses the retained segment-local state magnitude as its scale, and every
probe is bound to the exact source consumer, closure, frame, and solver
contract.  The result is a bounded research proposal; it is not a canonical
global Jacobian or a production closure.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from itertools import combinations
from math import isfinite
from typing import Any

from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocReflectedDomainCoupledEulerFreeBoundaryResult,
)
from exhaust_plume.models.moc.global_mixed_regime_state_consumer import (
  MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
  build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame,
  solve_reflected_domain_global_mixed_regime_state_consumer,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state import (
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_DOWNSTREAM_STATE_PROFILE_RESPONSE_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseStatus',
  'MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseRequest',
  'MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseProbe',
  'MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult',
  'MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAudit',
  'run_reflected_domain_global_mixed_regime_downstream_state_profile_response',
  'audit_reflected_domain_global_mixed_regime_downstream_state_profile_response',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_DOWNSTREAM_STATE_PROFILE_RESPONSE_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-downstream-state-profile-response-v1'
)
_COMPONENT_COUNT = 4
_RESIDUAL_COUNT = 5


class MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseStatus(
  str,
  Enum,
):
  """Typed outcomes of the complete downstream response measurement."""

  CONVERGED_RESEARCH_DOWNSTREAM_STATE_PROFILE_RESPONSE = (
    'converged-research-downstream-state-profile-response'
  )
  OPEN_COMPONENTWISE_RESPONSE = (
    'downstream-state-profile-response-open-componentwise-response'
  )
  INVALID_INPUT = 'invalid_input'
  SOURCE_STATE_FAILURE = 'downstream-state-profile-response-source-state-failure'
  PROBE_FAILURE = 'downstream-state-profile-response-probe-failure'
  RESPONSE_FAILURE = 'downstream-state-profile-response-linear-solve-failure'
  THERMODYNAMIC_FAILURE = 'downstream-state-profile-response-thermodynamic-failure'
####


class MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of deterministic response replay."""

  VERIFIED_RESEARCH_DOWNSTREAM_STATE_PROFILE_RESPONSE = (
    'verified-research-downstream-state-profile-response'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'downstream-state-profile-response-audit-replay-failure'
####


def _positive(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _bounded(value: object, name: str) -> float:
  numeric = _positive(value, name)
  if numeric > 1.0:
    raise ValueError(f'{name} must be no greater than one')
  ####
  return numeric
####


def _vector(value: Sequence[float], name: str, length: int) -> tuple[float, ...]:
  try:
    result = tuple(float(item) for item in value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric values') from error
  ####
  if len(result) != length or any(not isfinite(item) for item in result):
    raise ValueError(f'{name} must contain {length} finite values')
  ####
  return result
####


def _matrix_vector(
  value: Sequence[Sequence[float]],
  name: str,
  rows: int,
  columns: int,
) -> tuple[tuple[float, ...], ...]:
  result = tuple(_vector(row, f'{name}[{index}]', columns) for index, row in enumerate(value))
  if len(result) != rows:
    raise ValueError(f'{name} must contain {rows} rows')
  ####
  return result
####


def _solve_small_linear_system(
  matrix: Sequence[Sequence[float]],
  rhs: Sequence[float],
) -> tuple[float, ...] | None:
  """Solve one small dense system, returning None for dependent constraints."""

  size = len(rhs)
  if size == 0 or len(matrix) != size or any(len(row) != size for row in matrix):
    return None
  ####
  augmented = [
    [float(value) for value in row] + [float(rhs_value)]
    for row, rhs_value in zip(matrix, rhs, strict=True)
  ]
  scale = max(1.0, *(abs(value) for row in matrix for value in row))
  pivot_tolerance = 1.0e-12 * scale
  for pivot in range(size):
    pivot_row = max(
      range(pivot, size),
      key=lambda row: abs(augmented[row][pivot]),
    )
    pivot_value = augmented[pivot_row][pivot]
    if not isfinite(pivot_value) or abs(pivot_value) <= pivot_tolerance:
      return None
    ####
    if pivot_row != pivot:
      augmented[pivot], augmented[pivot_row] = augmented[pivot_row], augmented[pivot]
    ####
    pivot_value = augmented[pivot][pivot]
    augmented[pivot] = [value / pivot_value for value in augmented[pivot]]
    for row in range(size):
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
          augmented[row], augmented[pivot], strict=True
        )
      ]
    ####
  ####
  solution = tuple(augmented[index][-1] for index in range(size))
  return solution if all(isfinite(value) for value in solution) else None
####


def _solve_regularized_normal_system(
  columns: tuple[tuple[float, ...], ...],
  baseline: tuple[float, ...],
  regularization: float,
  coefficient_limit: float,
) -> tuple[tuple[float, ...], float]:
  """Solve a bounded regularized fit with componentwise descent constraints.

  The profile controls minimize the regularized linearized residual norm while
  requiring every predicted residual channel to be non-worsening. The tiny
  four-control problem is solved by enumerating independent active sets, so
  this research operator does not require an additional optimization package.
  The returned prediction remains only a linear estimate; the caller must
  resolve the downstream field and independently replay the response.
  """

  if len(columns) != _COMPONENT_COUNT:
    raise ValueError('downstream response must retain four control columns')
  ####
  if any(len(column) != len(baseline) for column in columns):
    raise ValueError('downstream response columns must align with the baseline')
  ####
  if any(value < 0.0 for value in baseline):
    raise ValueError('downstream residual baseline must be nonnegative')
  ####
  hessian = [
    [
      sum(
        columns[row][channel] * columns[column][channel]
        for channel in range(len(baseline))
      )
      + (regularization if row == column else 0.0)
      for column in range(_COMPONENT_COUNT)
    ]
    for row in range(_COMPONENT_COUNT)
  ]
  gradient = [
    sum(column[channel] * baseline[channel] for channel in range(len(baseline)))
    for column in columns
  ]
  constraint_rows: list[tuple[float, ...]] = []
  constraint_limits: list[float] = []
  for channel, baseline_value in enumerate(baseline):
    response = tuple(
      columns[component][channel] for component in range(_COMPONENT_COUNT)
    )
    constraint_rows.extend((response, tuple(-value for value in response)))
    # Keep each predicted residual in [0, baseline] so the linearized proposal
    # remains inside the same componentwise envelope as the global updater.
    constraint_limits.extend((0.0, baseline_value))
  ####
  for component in range(_COMPONENT_COUNT):
    positive_bound = tuple(
      1.0 if index == component else 0.0
      for index in range(_COMPONENT_COUNT)
    )
    constraint_rows.extend((positive_bound, tuple(-value for value in positive_bound)))
    constraint_limits.extend((coefficient_limit, coefficient_limit))
  ####
  best_coefficients: tuple[float, ...] | None = None
  best_objective = float('inf')
  feasibility_tolerance = 1.0e-12
  multiplier_tolerance = 1.0e-10
  constraint_count = len(constraint_rows)
  for active_count in range(_COMPONENT_COUNT + 1):
    for active in combinations(range(constraint_count), active_count):
      active_rows = tuple(constraint_rows[index] for index in active)
      active_limits = tuple(constraint_limits[index] for index in active)
      kkt = [
        [
          *(hessian[row][column] for column in range(_COMPONENT_COUNT)),
          *(active_rows[index][row] for index in range(active_count)),
        ]
        for row in range(_COMPONENT_COUNT)
      ]
      kkt.extend(
        [
          *(active_rows[index][column] for column in range(_COMPONENT_COUNT)),
          *(0.0 for _ in range(active_count)),
        ]
        for index in range(active_count)
      )
      solution = _solve_small_linear_system(
        kkt,
        tuple(-value for value in gradient) + active_limits,
      )
      if solution is None:
        continue
      ####
      candidate = solution[:_COMPONENT_COUNT]
      multipliers = solution[_COMPONENT_COUNT:]
      if any(value < -multiplier_tolerance for value in multipliers):
        continue
      ####
      if any(
        sum(row[index] * candidate[index] for index in range(_COMPONENT_COUNT))
        > limit + feasibility_tolerance * max(1.0, abs(limit))
        for row, limit in zip(constraint_rows, constraint_limits, strict=True)
      ):
        continue
      ####
      objective = 0.5 * sum(
        candidate[row] * hessian[row][column] * candidate[column]
        for row in range(_COMPONENT_COUNT)
        for column in range(_COMPONENT_COUNT)
      ) + sum(
        gradient[index] * candidate[index]
        for index in range(_COMPONENT_COUNT)
      )
      if objective < best_objective:
        best_coefficients = tuple(float(value) for value in candidate)
        best_objective = objective
      ####
    ####
  ####
  if best_coefficients is None:
    raise ValueError('bounded componentwise response fit has no KKT solution')
  ####
  coefficients = best_coefficients
  response_delta = tuple(
    sum(
      columns[component][channel] * coefficients[component]
      for component in range(_COMPONENT_COUNT)
    )
    for channel in range(len(baseline))
  )
  lower_bound_scales = tuple(
    baseline[channel] / -delta
    for channel, delta in enumerate(response_delta)
    if delta < 0.0 and baseline[channel] + delta < 0.0
  )
  if lower_bound_scales:
    safe_scale = max(0.0, min(lower_bound_scales) * (1.0 - 1.0e-12))
    coefficients = tuple(value * safe_scale for value in coefficients)
  ####
  predicted = tuple(
    baseline[channel]
    + sum(columns[component][channel] * coefficients[component]
          for component in range(_COMPONENT_COUNT))
    for channel in range(len(baseline))
  )
  if any(not isfinite(value) for value in predicted):
    raise ValueError('downstream response produced a non-finite prediction')
  ####
  return coefficients, predicted
####


def _non_worsening(
  baseline: tuple[float, ...],
  candidate: tuple[float, ...],
) -> tuple[bool, bool]:
  tolerance = 1.0e-12
  non_worsening = all(
    after <= before + tolerance * max(1.0, abs(before))
    for before, after in zip(baseline, candidate, strict=True)
  )
  strict = any(
    after < before - tolerance * max(1.0, abs(before))
    for before, after in zip(baseline, candidate, strict=True)
  )
  return bool(non_worsening), bool(strict)
####


def _field_residual_vector(
  field: MocReflectedDomainCoupledEulerFreeBoundaryResult,
) -> tuple[float, ...]:
  request = field.request
  if request is None:
    raise ValueError('probe retained no coupled-Euler request')
  ####
  tolerance = _positive(request.euler_residual_tolerance, 'euler_residual_tolerance')
  values = (
    field.maximum_conservative_mass_residual,
    field.maximum_conservative_streamwise_momentum_residual,
    field.maximum_conservative_transverse_momentum_residual,
    field.maximum_conservative_energy_residual,
    field.maximum_conservative_euler_residual,
  )
  if any(value is None for value in values):
    raise ValueError('probe retained incomplete conservative residual maxima')
  ####
  return tuple(float(value) / tolerance for value in values)
####


def _profile_offsets(
  profile: tuple[tuple[float, ...], ...],
  component: int,
  coefficient: float,
) -> tuple[tuple[float, ...], ...]:
  return tuple(
    tuple(
      float(coefficient) * max(abs(state[index]), 1.0e-8)
      if index == component
      else 0.0
      for index in range(_COMPONENT_COUNT)
    )
    for state in profile
  )
####


def _validate_profile(
  profile: tuple[tuple[float, ...], ...],
  offsets: tuple[tuple[float, ...], ...],
  gamma: float,
  gas_constant: float,
) -> None:
  if len(profile) != len(offsets) or not profile:
    raise ValueError('proposed downstream profile offsets do not align')
  ####
  for state, offset in zip(profile, offsets, strict=True):
    proposed = tuple(state[index] + offset[index] for index in range(_COMPONENT_COUNT))
    density, momentum_x, momentum_y, energy = proposed
    if density <= 0.0:
      raise ValueError('proposed downstream state density must be positive')
    ####
    pressure = (gamma - 1.0) * (
      energy - 0.5 * (momentum_x * momentum_x + momentum_y * momentum_y) / density
    )
    temperature = pressure / (density * gas_constant)
    if not isfinite(pressure) or pressure <= 0.0:
      raise ValueError('proposed downstream state pressure must be positive')
    ####
    if not isfinite(temperature) or temperature <= 0.0:
      raise ValueError('proposed downstream state temperature must be positive')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseRequest:
  """Controls for one exact complete downstream response measurement."""

  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState
  relative_probe_fraction: float = 1.0e-3
  coefficient_limit: float = 1.0e-3
  regularization: float = 1.0e-8
  source: str = (
    'research-global-mixed-regime-downstream-state-profile-response-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.source_state,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ):
      raise TypeError('source_state must be a typed coupled-state packet')
    ####
    if not self.source_state.state_available:
      raise ValueError('source_state must pass its availability gates')
    ####
    _bounded(self.relative_probe_fraction, 'relative_probe_fraction')
    _bounded(self.coefficient_limit, 'coefficient_limit')
    _positive(self.regularization, 'regularization')
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'relative_probe_fraction', float(self.relative_probe_fraction))
    object.__setattr__(self, 'coefficient_limit', float(self.coefficient_limit))
    object.__setattr__(self, 'regularization', float(self.regularization))
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_DOWNSTREAM_STATE_PROFILE_RESPONSE_OPERATOR_ID
      ),
      'source': self.source,
      'relative_probe_fraction': self.relative_probe_fraction,
      'coefficient_limit': self.coefficient_limit,
      'regularization': self.regularization,
      'source_closure_fingerprint': self.source_state.final_closure_fingerprint,
      'residual_channel_names': (
        'downstream_density',
        'downstream_streamwise_momentum',
        'downstream_transverse_momentum',
        'downstream_energy',
        'downstream_euler',
      ),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseProbe:
  """One central finite-difference response column."""

  component_index: int
  negative_residual_vector: tuple[float, ...]
  positive_residual_vector: tuple[float, ...]
  response_column: tuple[float, ...]

  def __post_init__(self) -> None:
    if (
      isinstance(self.component_index, bool)
      or not isinstance(self.component_index, int)
      or not 0 <= self.component_index < _COMPONENT_COUNT
    ):
      raise ValueError('component_index must identify one conservative component')
    ####
    negative = _vector(
      self.negative_residual_vector,
      'negative_residual_vector',
      _RESIDUAL_COUNT,
    )
    positive = _vector(
      self.positive_residual_vector,
      'positive_residual_vector',
      _RESIDUAL_COUNT,
    )
    response = _vector(
      self.response_column,
      'response_column',
      _RESIDUAL_COUNT,
    )
    object.__setattr__(self, 'negative_residual_vector', negative)
    object.__setattr__(self, 'positive_residual_vector', positive)
    object.__setattr__(self, 'response_column', response)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'component_index': self.component_index,
      'negative_residual_vector': self.negative_residual_vector,
      'positive_residual_vector': self.positive_residual_vector,
      'response_column': self.response_column,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult:
  """A bounded, replayable complete downstream state-response proposal."""

  status: MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseStatus
  request: MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseRequest | None
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None
  baseline_residual_vector: tuple[float, ...] = ()
  response_probes: tuple[
    MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseProbe,
    ...
  ] = ()
  proposed_coefficients: tuple[float, ...] = ()
  proposed_profile_offset_by_segment: tuple[tuple[float, ...], ...] = ()
  predicted_residual_vector: tuple[float, ...] = ()
  componentwise_non_worsening: bool = False
  strict_component_descent: bool = False
  probes_converged: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseStatus,
    ):
      raise TypeError('status must be a typed downstream response status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseRequest,
    ):
      raise TypeError('request must be a typed downstream response request')
    ####
    if self.source_state is not None and not isinstance(
      self.source_state,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ):
      raise TypeError('source_state must be typed or None')
    ####
    baseline = _vector(
      self.baseline_residual_vector,
      'baseline_residual_vector',
      _RESIDUAL_COUNT,
    ) if self.baseline_residual_vector else ()
    predicted = _vector(
      self.predicted_residual_vector,
      'predicted_residual_vector',
      _RESIDUAL_COUNT,
    ) if self.predicted_residual_vector else ()
    coefficients = _vector(
      self.proposed_coefficients,
      'proposed_coefficients',
      _COMPONENT_COUNT,
    ) if self.proposed_coefficients else ()
    offsets = tuple(
      _vector(offset, f'proposed_profile_offset_by_segment[{index}]', _COMPONENT_COUNT)
      for index, offset in enumerate(self.proposed_profile_offset_by_segment)
    )
    probes = tuple(self.response_probes)
    if any(
      not isinstance(
        probe,
        MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseProbe,
      )
      for probe in probes
    ):
      raise TypeError('response_probes must contain typed response probes')
    ####
    for name in (
      'componentwise_non_worsening',
      'strict_component_descent',
      'probes_converged',
      'independent_replay_verified',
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
      raise ValueError('downstream response cannot claim canonical/global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('downstream response must remain promotion-blocked')
    ####
    object.__setattr__(self, 'baseline_residual_vector', baseline)
    object.__setattr__(self, 'predicted_residual_vector', predicted)
    object.__setattr__(self, 'proposed_coefficients', coefficients)
    object.__setattr__(self, 'proposed_profile_offset_by_segment', offsets)
    object.__setattr__(self, 'response_probes', probes)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseStatus
      .CONVERGED_RESEARCH_DOWNSTREAM_STATE_PROFILE_RESPONSE
      and self.probes_converged
      and self.componentwise_non_worsening
      and self.strict_component_descent
      and self.independent_replay_verified
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_DOWNSTREAM_STATE_PROFILE_RESPONSE_OPERATOR_ID
      ),
      'status': self.status.value,
      'converged': self.converged,
      'baseline_residual_vector': self.baseline_residual_vector,
      'response_probes': tuple(probe.as_report() for probe in self.response_probes),
      'proposed_coefficients': self.proposed_coefficients,
      'proposed_profile_offset_by_segment': self.proposed_profile_offset_by_segment,
      'predicted_residual_vector': self.predicted_residual_vector,
      'componentwise_non_worsening': self.componentwise_non_worsening,
      'strict_component_descent': self.strict_component_descent,
      'probes_converged': self.probes_converged,
      'independent_replay_verified': self.independent_replay_verified,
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
class MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAudit:
  """Independent replay of the complete response proposal."""

  status: MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult | None
  response_probes_replayed: bool = False
  proposal_replayed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAuditStatus,
    ):
      raise TypeError('status must be a typed downstream response audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult,
    ):
      raise TypeError('candidate must be a typed downstream response result')
    ####
    for name in (
      'response_probes_replayed',
      'proposal_replayed',
      'independent_replay_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('downstream response audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAuditStatus
      .VERIFIED_RESEARCH_DOWNSTREAM_STATE_PROFILE_RESPONSE
      and self.response_probes_replayed
      and self.proposal_replayed
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_DOWNSTREAM_STATE_PROFILE_RESPONSE_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'response_probes_replayed': self.response_probes_replayed,
      'proposal_replayed': self.proposal_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseRequest | None = None,
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None,
  **values: Any,
) -> MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult:
  return MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult(
    status=status,
    request=request,
    source_state=source_state,
    message=message,
    **values,
  )
####


def _probe(
  consumer: MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
  profile: tuple[tuple[float, ...], ...],
  component: int,
  coefficient: float,
) -> tuple[float, ...]:
  resolved = solve_reflected_domain_global_mixed_regime_state_consumer(
    consumer,
    apply_entropy_compatible_flux=True,
    conservative_state_profile_offset_by_segment=(
      _profile_offsets(profile, component, coefficient)
    ),
  )
  field = resolved.field
  if not (
    resolved.fresh_local_research_state_resolve_verified
    and resolved.consumer is consumer
    and isinstance(field, MocReflectedDomainCoupledEulerFreeBoundaryResult)
    and field.request is resolved.request
    and field.free_boundary_conservative_state_profile_consumed
  ):
    raise ValueError(
      'downstream state-profile response probe did not retain a fresh, '
      f'locally verified field: {resolved.message}'
    )
  ####
  return _field_residual_vector(field)
####


def run_reflected_domain_global_mixed_regime_downstream_state_profile_response(
  request: MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseRequest,
) -> MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult:
  """Measure and solve the bounded complete downstream profile response."""

  status_type = MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed downstream response request')
  ####
  source_state = request.source_state
  consumer = source_state.final_state_consumer
  downstream = source_state.final_downstream
  if not isinstance(consumer, MocReflectedDomainGlobalMixedRegimeStateConsumerResult):
    return _failure(
      status_type.SOURCE_STATE_FAILURE,
      'source state retained no exact state consumer',
      request=request,
      source_state=source_state,
    )
  ####
  if downstream is None or downstream.coupled_field is None or downstream.coupled_request is None:
    return _failure(
      status_type.SOURCE_STATE_FAILURE,
      'source state retained no exact downstream field/request',
      request=request,
      source_state=source_state,
    )
  ####
  try:
    profile, _points = build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame(
      consumer
    )
    baseline = _vector(
      downstream.normalized_coupled_state_residual_vector[:_RESIDUAL_COUNT]
      if downstream.normalized_coupled_state_residual_vector is not None
      else (),
      'baseline_residual_vector',
      _RESIDUAL_COUNT,
    )
    sample = downstream.coupled_request.mixed_regime_request.control_section.samples[0]
    gamma = _positive(sample.gamma, 'gamma')
    gas_constant = _positive(
      downstream.coupled_request.gas_constant_J_kgK,
      'gas_constant_J_kgK',
    )
    probes: list[MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseProbe] = []
    for component in range(_COMPONENT_COUNT):
      negative = _probe(
        consumer,
        profile,
        component,
        -request.relative_probe_fraction,
      )
      positive = _probe(
        consumer,
        profile,
        component,
        request.relative_probe_fraction,
      )
      response_column = tuple(
        (positive[index] - negative[index])
        / (2.0 * request.relative_probe_fraction)
        for index in range(_RESIDUAL_COUNT)
      )
      probes.append(
        MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseProbe(
          component_index=component,
          negative_residual_vector=negative,
          positive_residual_vector=positive,
          response_column=response_column,
        )
      )
    ####
    columns = tuple(probe.response_column for probe in probes)
    coefficients, predicted = _solve_regularized_normal_system(
      columns,
      baseline,
      request.regularization,
      request.coefficient_limit,
    )
    offsets = tuple(
      tuple(
        sum(
          _profile_offsets(profile, component, coefficients[component])[segment][index]
          for component in range(_COMPONENT_COUNT)
        )
        for index in range(_COMPONENT_COUNT)
      )
      for segment in range(len(profile))
    )
    _validate_profile(profile, offsets, gamma, gas_constant)
    non_worsening, strict = _non_worsening(baseline, predicted)
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    failure_status = (
      status_type.THERMODYNAMIC_FAILURE
      if 'pressure' in str(error) or 'density' in str(error) or 'temperature' in str(error)
      else status_type.PROBE_FAILURE
    )
    return _failure(
      failure_status,
      f'downstream state-profile response failed closed: {error}',
      request=request,
      source_state=source_state,
    )
  ####
  status = (
    status_type.CONVERGED_RESEARCH_DOWNSTREAM_STATE_PROFILE_RESPONSE
    if non_worsening and strict
    else status_type.OPEN_COMPONENTWISE_RESPONSE
  )
  return MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult(
    status=status,
    request=request,
    source_state=source_state,
    baseline_residual_vector=baseline,
    response_probes=tuple(probes),
    proposed_coefficients=coefficients,
    proposed_profile_offset_by_segment=offsets,
    predicted_residual_vector=predicted,
    componentwise_non_worsening=non_worsening,
    strict_component_descent=strict,
    probes_converged=True,
    independent_replay_verified=False,
    message=(
      'four central response columns consumed exact fresh entropy-compatible '
      'downstream resolves and proposed complete five-channel descent; '
      'canonical/global and production promotion remain closed'
      if non_worsening and strict
      else (
        'complete downstream response was measured, but its bounded linear '
        'proposal remains open on at least one channel'
      )
    ),
  )
####


def audit_reflected_domain_global_mixed_regime_downstream_state_profile_response(
  candidate: MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult,
) -> MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAudit:
  """Replay every fresh probe and compare the full proposal."""

  audit_type = MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAuditStatus
  if not isinstance(
    candidate,
    MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAudit(
      status=audit_type.INVALID_INPUT,
      candidate=None,
      message='candidate must be a typed downstream response result',
    )
  ####
  request = candidate.request
  if request is None:
    return MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAudit(
      status=audit_type.INVALID_INPUT,
      candidate=candidate,
      message='candidate retained no request for replay',
    )
  ####
  try:
    replay = run_reflected_domain_global_mixed_regime_downstream_state_profile_response(
      request
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAudit(
      status=audit_type.REPLAY_FAILURE,
      candidate=candidate,
      message=f'downstream response replay raised: {error}',
    )
  ####
  probes_replayed = replay.response_probes == candidate.response_probes
  proposal_replayed = bool(
    replay.baseline_residual_vector == candidate.baseline_residual_vector
    and replay.proposed_coefficients == candidate.proposed_coefficients
    and replay.proposed_profile_offset_by_segment
    == candidate.proposed_profile_offset_by_segment
    and replay.predicted_residual_vector == candidate.predicted_residual_vector
    and replay.status is candidate.status
  )
  independent = bool(
    probes_replayed
    and proposal_replayed
    and replay.probes_converged
    and candidate.probes_converged
    and candidate.chain_promotion_blocked
    and not candidate.production_claim_allowed
  )
  return MocReflectedDomainGlobalMixedRegimeDownstreamStateProfileResponseAudit(
    status=(
      audit_type.VERIFIED_RESEARCH_DOWNSTREAM_STATE_PROFILE_RESPONSE
      if independent
      else audit_type.REPLAY_FAILURE
    ),
    candidate=candidate,
    response_probes_replayed=probes_replayed,
    proposal_replayed=proposal_replayed,
    independent_replay_verified=independent,
    message=(
      'all four central downstream response columns and the bounded proposal '
      'replayed independently'
      if independent
      else 'downstream response replay did not reproduce the retained proposal'
    ),
  )
####
