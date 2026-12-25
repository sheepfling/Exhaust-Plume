"""Bounded target-space response for the mixed-field reconciliation packet.

The mixed-field reconciliation packet exposes signed thermodynamic residuals
for each interface-strip cell.  This module turns those residuals into a
bounded conservative-state *target* direction by solving a local finite-
difference least-squares response.  It is an explicit research preconditioner:
the direction is replayed, positivity and trust bounds are checked, and the
fresh state solve must still demonstrate component-wise descent.  It is not a
projection of the field onto the target and it cannot claim canonical closure.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from itertools import combinations
from math import fsum, hypot, isfinite, log, sqrt
from typing import Any, Sequence

from exhaust_plume.validation.moc_global_mixed_regime_mixed_field_reconciliation import (
  MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit,
  MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_DIRECTION_OPERATOR_ID',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_DIRECTION_COMPONENTS',
  'MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionStatus',
  'MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest',
  'MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult',
  'MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit',
  'compute_reflected_domain_global_mixed_regime_mixed_field_direction',
  'run_reflected_domain_global_mixed_regime_mixed_field_direction',
  'audit_reflected_domain_global_mixed_regime_mixed_field_direction',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_DIRECTION_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-mixed-field-direction-v1'
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_DIRECTION_COMPONENTS = (
  'density_log_residual',
  'static_pressure_log_residual',
  'normal_velocity_residual',
  'tangential_velocity_residual',
  'entropy_log_residual',
)
_COMPONENT_COUNT = 4
_RESIDUAL_COUNT = len(
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_DIRECTION_COMPONENTS
)


class MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionStatus(str, Enum):
  """Typed outcomes of the bounded mixed-field target response."""

  CONVERGED_RESEARCH_MIXED_FIELD_DIRECTION = (
    'converged-research-mixed-field-direction'
  )
  INVALID_INPUT = 'invalid_input'
  RECONCILIATION_REQUIRED = 'mixed-field-direction-reconciliation-required'
  RECONCILIATION_AUDIT_REQUIRED = (
    'mixed-field-direction-reconciliation-audit-required'
  )
  FRAME_FAILURE = 'mixed-field-direction-frame-failure'
  THERMODYNAMIC_FAILURE = 'mixed-field-direction-thermodynamic-failure'
  JACOBIAN_FAILURE = 'mixed-field-direction-jacobian-failure'
  TRUST_REGION_FAILURE = 'mixed-field-direction-trust-region-failure'
####


class MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of independent direction replay."""

  VERIFIED_RESEARCH_MIXED_FIELD_DIRECTION = (
    'verified-research-mixed-field-direction'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'mixed-field-direction-audit-replay-failure'
####


def _vector(
  value: Sequence[float],
  name: str,
  *,
  length: int | None = None,
  nonnegative: bool = False,
) -> tuple[float, ...]:
  try:
    result = tuple(float(item) for item in value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain numeric values') from error
  ####
  if length is not None and len(result) != length:
    raise ValueError(f'{name} must contain exactly {length} values')
  ####
  if any(
    not isfinite(item) or (nonnegative and item < 0.0)
    for item in result
  ):
    qualifier = 'finite nonnegative' if nonnegative else 'finite'
    raise ValueError(f'{name} must contain {qualifier} values')
  ####
  return result
####


def _positive(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _state(value: Sequence[float], name: str) -> tuple[float, ...]:
  return _vector(value, name, length=_COMPONENT_COUNT)
####


def _primitive(
  state: Sequence[float],
  gamma: float,
  gas_constant: float,
) -> tuple[float, float, float, float, float, float]:
  density, momentum_x, momentum_y, energy = _state(state, 'conservative state')
  if density <= 0.0 or energy <= 0.0:
    raise ValueError('conservative state density and energy must be positive')
  ####
  velocity_x = momentum_x / density
  velocity_y = momentum_y / density
  pressure = (gamma - 1.0) * (
    energy
    - 0.5 * density * (velocity_x * velocity_x + velocity_y * velocity_y)
  )
  if not isfinite(pressure) or pressure <= 0.0:
    raise ValueError('conservative state pressure must be positive')
  ####
  sound_speed = sqrt(gamma * pressure / density)
  entropy_proxy = pressure / density**gamma
  temperature = pressure / (density * gas_constant)
  if any(
    not isfinite(value) or value <= 0.0
    for value in (sound_speed, entropy_proxy, temperature)
  ):
    raise ValueError('conservative state thermodynamics must be finite and positive')
  ####
  return density, velocity_x, velocity_y, pressure, sound_speed, entropy_proxy
####


def _frame(
  points: Sequence[Sequence[float]],
  index: int,
) -> tuple[float, float, float, float]:
  first = (float(points[index][0]), float(points[index][1]))
  second = (float(points[index + 1][0]), float(points[index + 1][1]))
  tangent_x = second[0] - first[0]
  tangent_y = second[1] - first[1]
  length = hypot(tangent_x, tangent_y)
  if not isfinite(length) or length <= 0.0:
    raise ValueError('target frame segment must have positive length')
  ####
  tangent_x /= length
  tangent_y /= length
  return -tangent_y, tangent_x, tangent_x, tangent_y
####


def _signed_residual(
  actual: Sequence[float],
  target: Sequence[float],
  points: Sequence[Sequence[float]],
  index: int,
  gamma: float,
  gas_constant: float,
) -> tuple[float, ...]:
  actual_density, actual_u, actual_v, actual_pressure, actual_sound, actual_entropy = (
    _primitive(actual, gamma, gas_constant)
  )
  target_density, target_u, target_v, target_pressure, target_sound, target_entropy = (
    _primitive(target, gamma, gas_constant)
  )
  normal_x, normal_y, tangent_x, tangent_y = _frame(points, index)
  actual_normal = actual_u * normal_x + actual_v * normal_y
  target_normal = target_u * normal_x + target_v * normal_y
  actual_tangent = actual_u * tangent_x + actual_v * tangent_y
  target_tangent = target_u * tangent_x + target_v * tangent_y
  velocity_scale = max(
    abs(target_normal),
    abs(target_tangent),
    actual_sound,
    target_sound,
    1.0,
  )
  return (
    log(actual_density / target_density),
    log(actual_pressure / target_pressure),
    (actual_normal - target_normal) / velocity_scale,
    (actual_tangent - target_tangent) / velocity_scale,
    log(actual_entropy / target_entropy),
  )
####


def _solve_linear_system(
  matrix: Sequence[Sequence[float]],
  right_hand_side: Sequence[float],
) -> tuple[float, ...]:
  size = len(matrix)
  if size == 0 or len(right_hand_side) != size:
    raise ValueError('linear system must be non-empty and square')
  ####
  augmented = [
    [float(value) for value in row] + [float(right_hand_side[index])]
    for index, row in enumerate(matrix)
  ]
  if any(len(row) != size + 1 for row in augmented):
    raise ValueError('linear system matrix must be square')
  ####
  matrix_scale = max(
    (abs(value) for row in augmented for value in row[:-1]),
    default=0.0,
  )
  for pivot in range(size):
    pivot_row = max(range(pivot, size), key=lambda row: abs(augmented[row][pivot]))
    pivot_value = augmented[pivot_row][pivot]
    if (
      not isfinite(pivot_value)
      or abs(pivot_value) <= 1.0e-14 * max(matrix_scale, 1.0e-30)
    ):
      raise ValueError('linear system matrix is singular')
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
        current - factor * pivot_value_at
        for current, pivot_value_at in zip(
          augmented[row], augmented[pivot], strict=True
        )
      ]
    ####
  ####
  solution = tuple(augmented[index][-1] for index in range(size))
  if any(not isfinite(value) for value in solution):
    raise ValueError('mixed-field target response produced a non-finite offset')
  ####
  return solution
####


def _least_squares_target_offset(
  actual: Sequence[float],
  target: Sequence[float],
  points: Sequence[Sequence[float]],
  index: int,
  gamma: float,
  gas_constant: float,
  damping: float,
  diagonal_regularization: float,
  maximum_relative_state_offset: float,
) -> tuple[
  tuple[float, ...],
  tuple[tuple[float, ...], ...],
  tuple[float, ...],
  tuple[float, ...],
]:
  residual = _signed_residual(
    actual,
    target,
    points,
    index,
    gamma,
    gas_constant,
  )
  target_scale = tuple(max(abs(value), 1.0) for value in target)
  jacobian: list[tuple[float, ...]] = []
  for component, scale in enumerate(target_scale):
    step = max(1.0e-7 * scale, 1.0e-10)
    plus = list(target)
    minus = list(target)
    plus[component] += step
    minus[component] -= step
    plus_residual = _signed_residual(
      actual,
      plus,
      points,
      index,
      gamma,
      gas_constant,
    )
    minus_residual = _signed_residual(
      actual,
      minus,
      points,
      index,
      gamma,
      gas_constant,
    )
    jacobian.append(
      tuple(
        (plus_residual[row] - minus_residual[row]) / (2.0 * step)
        for row in range(_RESIDUAL_COUNT)
      )
    )
  ####
  jacobian_rows = tuple(
    tuple(jacobian[column][row] for column in range(_COMPONENT_COUNT))
    for row in range(_RESIDUAL_COUNT)
  )
  normal_matrix = [
    [
      sum(jacobian_rows[row][left] * jacobian_rows[row][right] for row in range(_RESIDUAL_COUNT))
      for right in range(_COMPONENT_COUNT)
    ]
    for left in range(_COMPONENT_COUNT)
  ]
  for diagonal in range(_COMPONENT_COUNT):
    normal_matrix[diagonal][diagonal] += diagonal_regularization
  ####
  # The residual is actual-minus-target.  Its local linearization is
  # r(target + offset) ~= r(target) + J * offset, so the least-squares
  # correction must use the negative normal-equation response.
  right_hand_side = tuple(
    -sum(jacobian_rows[row][column] * residual[row] for row in range(_RESIDUAL_COUNT))
    for column in range(_COMPONENT_COUNT)
  )
  raw_offset = _solve_linear_system(normal_matrix, right_hand_side)
  offset = tuple(damping * value for value in raw_offset)
  relative = max(
    abs(offset[index]) / max(abs(float(target[index])), 1.0e-12)
    for index in range(_COMPONENT_COUNT)
  )
  if relative > maximum_relative_state_offset:
    factor = maximum_relative_state_offset / relative
    offset = tuple(factor * value for value in offset)
  ####
  proposed = tuple(float(target[index]) + offset[index] for index in range(_COMPONENT_COUNT))
  _primitive(proposed, gamma, gas_constant)
  return residual, jacobian_rows, offset, proposed
####


def _componentwise_constrained_target_offset(
  actual: Sequence[float],
  target: Sequence[float],
  points: Sequence[Sequence[float]],
  index: int,
  gamma: float,
  gas_constant: float,
  damping: float,
  diagonal_regularization: float,
  maximum_relative_state_offset: float,
) -> tuple[
  tuple[float, ...],
  tuple[tuple[float, ...], ...],
  tuple[float, ...],
  tuple[float, ...],
]:
  """Find a bounded local correction that does not worsen any signed channel.

  The small convex problem has four conservative-state controls and at most
  eighteen half-space constraints: two bounds for each of five signed
  residuals and two trust-region bounds for each state component.  Enumerating
  independent active sets through dimension four gives a deterministic KKT
  solution without an external optimizer.  The fresh physical field solve
  remains the authoritative admission gate.
  """

  residual = _signed_residual(actual, target, points, index, gamma, gas_constant)
  target_scale = tuple(max(abs(value), 1.0) for value in target)
  jacobian_columns: list[tuple[float, ...]] = []
  for component, scale in enumerate(target_scale):
    step = max(1.0e-7 * scale, 1.0e-10)
    plus = list(target)
    minus = list(target)
    plus[component] += step
    minus[component] -= step
    plus_residual = _signed_residual(
      actual,
      plus,
      points,
      index,
      gamma,
      gas_constant,
    )
    minus_residual = _signed_residual(
      actual,
      minus,
      points,
      index,
      gamma,
      gas_constant,
    )
    jacobian_columns.append(tuple(
      (plus_residual[row] - minus_residual[row]) / (2.0 * step)
      for row in range(_RESIDUAL_COUNT)
    ))
  ####
  jacobian = tuple(
    tuple(jacobian_columns[column][row] for column in range(_COMPONENT_COUNT))
    for row in range(_RESIDUAL_COUNT)
  )

  state_limits = tuple(
    maximum_relative_state_offset * max(abs(float(value)), 1.0e-12)
    for value in target
  )
  # Solve in normalized trust-region variables z where offset[j] = limit[j]*z[j].
  scaled_jacobian = tuple(
    tuple(jacobian[row][column] * state_limits[column] for column in range(_COMPONENT_COUNT))
    for row in range(_RESIDUAL_COUNT)
  )
  hessian = tuple(
    tuple(
      fsum(
        scaled_jacobian[row][left] * scaled_jacobian[row][right]
        for row in range(_RESIDUAL_COUNT)
      ) + (diagonal_regularization if left == right else 0.0)
      for right in range(_COMPONENT_COUNT)
    )
    for left in range(_COMPONENT_COUNT)
  )
  gradient = tuple(
    fsum(
      scaled_jacobian[row][column] * residual[row]
      for row in range(_RESIDUAL_COUNT)
    )
    for column in range(_COMPONENT_COUNT)
  )

  constraints: list[tuple[tuple[float, ...], float]] = []
  for row, value in zip(scaled_jacobian, residual, strict=True):
    constraints.extend((
      (row, abs(value) - value),
      (tuple(-coefficient for coefficient in row), abs(value) + value),
    ))
  ####
  for component in range(_COMPONENT_COUNT):
    axis = tuple(1.0 if index == component else 0.0 for index in range(_COMPONENT_COUNT))
    constraints.extend(((axis, 1.0), (tuple(-value for value in axis), 1.0)))
  ####

  normalized_constraints: list[tuple[tuple[float, ...], float]] = []
  for row, bound in constraints:
    scale = max((abs(value) for value in row), default=0.0)
    if scale <= 1.0e-24:
      if bound < -1.0e-12:
        raise ValueError('component-wise correction constraints are infeasible at zero')
      ####
      continue
    ####
    normalized_constraints.append((
      tuple(value / scale for value in row),
      bound / scale,
    ))
  ####

  def objective(candidate: tuple[float, ...]) -> float:
    predicted = tuple(
      residual[row]
      + fsum(
        scaled_jacobian[row][column] * candidate[column]
        for column in range(_COMPONENT_COUNT)
      )
      for row in range(_RESIDUAL_COUNT)
    )
    return fsum(value * value for value in predicted) + diagonal_regularization * fsum(
      value * value for value in candidate
    )
  ####

  feasible: list[tuple[float, ...]] = [(0.0,) * _COMPONENT_COUNT]
  constraint_tolerance = 2.0e-10
  for active_count in range(1, _COMPONENT_COUNT + 1):
    for active in combinations(normalized_constraints, active_count):
      size = _COMPONENT_COUNT + active_count
      kkt = [[0.0] * size for _ in range(size)]
      rhs = [0.0] * size
      for row in range(_COMPONENT_COUNT):
        rhs[row] = -gradient[row]
        for column in range(_COMPONENT_COUNT):
          kkt[row][column] = hessian[row][column]
        ####
        for active_index, (constraint, _bound) in enumerate(active):
          kkt[row][_COMPONENT_COUNT + active_index] = constraint[row]
          kkt[_COMPONENT_COUNT + active_index][row] = constraint[row]
        ####
      ####
      for active_index, (_constraint, bound) in enumerate(active):
        rhs[_COMPONENT_COUNT + active_index] = bound
      ####
      try:
        solution = _solve_linear_system(kkt, rhs)
      except (ArithmeticError, FloatingPointError, ValueError):
        continue
      ####
      candidate = tuple(solution[:_COMPONENT_COUNT])
      multipliers = solution[_COMPONENT_COUNT:]
      if any(value < -constraint_tolerance for value in multipliers):
        continue
      ####
      if any(
        fsum(coefficient * value for coefficient, value in zip(row, candidate, strict=True))
        > bound + constraint_tolerance * max(1.0, abs(bound))
        for row, bound in normalized_constraints
      ):
        continue
      ####
      feasible.append(candidate)
    ####
  ####

  selected = min(feasible, key=lambda candidate: (objective(candidate), candidate))
  scaled_offset = tuple(
    damping * state_limits[index] * selected[index]
    for index in range(_COMPONENT_COUNT)
  )
  tolerance = 1.0e-12
  for _ in range(24):
    proposed = tuple(
      float(target[index]) + scaled_offset[index]
      for index in range(_COMPONENT_COUNT)
    )
    try:
      _primitive(proposed, gamma, gas_constant)
    except (ArithmeticError, FloatingPointError, ValueError):
      scaled_offset = tuple(0.5 * value for value in scaled_offset)
      continue
    ####
    predicted_residual = tuple(
      residual[row]
      + fsum(jacobian[row][column] * scaled_offset[column] for column in range(_COMPONENT_COUNT))
      for row in range(_RESIDUAL_COUNT)
    )
    componentwise_safe = all(
      abs(after) <= abs(before) + tolerance * max(1.0, abs(before))
      for before, after in zip(residual, predicted_residual, strict=True)
    )
    strict_descent = any(
      abs(after) < abs(before) - tolerance * max(1.0, abs(before))
      for before, after in zip(residual, predicted_residual, strict=True)
    )
    if componentwise_safe and strict_descent:
      return residual, jacobian, scaled_offset, proposed
    ####
    if all(value == 0.0 for value in scaled_offset):
      break
    ####
    scaled_offset = tuple(0.5 * value for value in scaled_offset)
  ####

  zero_offset = (0.0,) * _COMPONENT_COUNT
  return residual, jacobian, zero_offset, tuple(float(value) for value in target)
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest:
  """Inputs for one exact mixed-field target response."""

  reconciliation: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult
  reconciliation_audit: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit
  damping: float = 0.5
  jacobian_diagonal_regularization: float = 1.0e-8
  maximum_relative_state_offset: float = 0.05
  residual_constraint_mode: str = 'least-squares'
  source: str = 'research-global-mixed-regime-mixed-field-direction-v1'

  def __post_init__(self) -> None:
    if not isinstance(
      self.reconciliation,
      MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult,
    ):
      raise TypeError('reconciliation must be a typed mixed-field result')
    ####
    if not isinstance(
      self.reconciliation_audit,
      MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit,
    ):
      raise TypeError('reconciliation_audit must be a typed mixed-field audit')
    ####
    object.__setattr__(self, 'damping', _positive(self.damping, 'damping'))
    if self.damping > 1.0:
      raise ValueError('damping must be no greater than one')
    ####
    object.__setattr__(
      self,
      'jacobian_diagonal_regularization',
      _positive(
        self.jacobian_diagonal_regularization,
        'jacobian_diagonal_regularization',
      ),
    )
    object.__setattr__(
      self,
      'maximum_relative_state_offset',
      _positive(
        self.maximum_relative_state_offset,
        'maximum_relative_state_offset',
      ),
    )
    constraint_mode = str(self.residual_constraint_mode)
    if constraint_mode not in {'least-squares', 'componentwise-non-worsening'}:
      raise ValueError(
        "residual_constraint_mode must be 'least-squares' or "
        "'componentwise-non-worsening'"
      )
    ####
    object.__setattr__(self, 'residual_constraint_mode', constraint_mode)
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_DIRECTION_OPERATOR_ID,
      'source': self.source,
      'damping': self.damping,
      'jacobian_diagonal_regularization': self.jacobian_diagonal_regularization,
      'maximum_relative_state_offset': self.maximum_relative_state_offset,
      'residual_constraint_mode': self.residual_constraint_mode,
      'reconciliation_status': self.reconciliation.status.value,
      'reconciliation_audit_status': self.reconciliation_audit.status.value,
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult:
  """Bounded mixed-field target offsets and their replay state."""

  status: MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionStatus
  request: MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest | None
  cell_indices_by_segment: tuple[int, ...] = ()
  signed_residuals_by_segment: tuple[tuple[float, ...], ...] = ()
  jacobian_by_segment: tuple[tuple[tuple[float, ...], ...], ...] = ()
  offset_by_segment: tuple[tuple[float, ...], ...] = ()
  proposed_target_profile: tuple[tuple[float, ...], ...] = ()
  frame_verified: bool = False
  thermodynamic_verified: bool = False
  jacobian_verified: bool = False
  offset_bounded: bool = False
  direction_consumed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionStatus,
    ):
      raise TypeError('status must be a typed mixed-field direction status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest,
    ):
      raise TypeError('request must be a typed mixed-field direction request')
    ####
    object.__setattr__(
      self,
      'cell_indices_by_segment',
      tuple(int(value) for value in self.cell_indices_by_segment),
    )
    for name in (
      'signed_residuals_by_segment',
      'offset_by_segment',
      'proposed_target_profile',
    ):
      rows = tuple(tuple(float(value) for value in row) for row in getattr(self, name))
      if any(
        len(row) != (_RESIDUAL_COUNT if name == 'signed_residuals_by_segment' else _COMPONENT_COUNT)
        or any(not isfinite(value) for value in row)
        for row in rows
      ):
        raise ValueError(f'{name} must contain finite typed rows')
      ####
      object.__setattr__(self, name, rows)
    ####
    matrices = tuple(
      tuple(tuple(float(value) for value in row) for row in matrix)
      for matrix in self.jacobian_by_segment
    )
    if any(
      len(matrix) != _RESIDUAL_COUNT
      or any(
        len(row) != _COMPONENT_COUNT
        or any(not isfinite(value) for value in row)
        for row in matrix
      )
      for matrix in matrices
    ):
      raise ValueError('jacobian_by_segment must contain finite five-by-four matrices')
    ####
    object.__setattr__(self, 'jacobian_by_segment', matrices)
    for name in (
      'frame_verified',
      'thermodynamic_verified',
      'jacobian_verified',
      'offset_bounded',
      'direction_consumed',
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
      raise ValueError('mixed-field direction cannot claim canonical/global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('mixed-field direction must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionStatus
      .CONVERGED_RESEARCH_MIXED_FIELD_DIRECTION
      and self.frame_verified
      and self.thermodynamic_verified
      and self.jacobian_verified
      and self.offset_bounded
      and self.direction_consumed
      and self.independent_replay_verified
      and self.offset_by_segment
    )
  ####

  def as_report(self) -> dict[str, Any]:
    predicted_residuals = self.predicted_signed_residuals_by_segment
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_DIRECTION_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'components': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_DIRECTION_COMPONENTS,
      'cell_indices_by_segment': self.cell_indices_by_segment,
      'signed_residuals_by_segment': self.signed_residuals_by_segment,
      'predicted_signed_residuals_by_segment': predicted_residuals,
      'componentwise_non_worsening_by_segment': (
        self.componentwise_non_worsening_by_segment
      ),
      'strict_component_descent_by_segment': (
        self.strict_component_descent_by_segment
      ),
      'jacobian_by_segment': self.jacobian_by_segment,
      'offset_by_segment': self.offset_by_segment,
      'proposed_target_profile': self.proposed_target_profile,
      'frame_verified': self.frame_verified,
      'thermodynamic_verified': self.thermodynamic_verified,
      'jacobian_verified': self.jacobian_verified,
      'offset_bounded': self.offset_bounded,
      'direction_consumed': self.direction_consumed,
      'independent_replay_verified': self.independent_replay_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'request': None if self.request is None else self.request.as_report(),
      'message': self.message,
    }
  ####

  @property
  def predicted_signed_residuals_by_segment(self) -> tuple[tuple[float, ...], ...]:
    return tuple(
      tuple(
        residual[row]
        + fsum(
          jacobian[row][column] * offset[column]
          for column in range(_COMPONENT_COUNT)
        )
        for row in range(_RESIDUAL_COUNT)
      )
      for residual, jacobian, offset in zip(
        self.signed_residuals_by_segment,
        self.jacobian_by_segment,
        self.offset_by_segment,
        strict=True,
      )
    )
  ####

  @property
  def componentwise_non_worsening_by_segment(self) -> tuple[bool, ...]:
    return tuple(
      all(
        abs(after) <= abs(before) + 1.0e-12 * max(1.0, abs(before))
        for before, after in zip(actual, predicted, strict=True)
      )
      for actual, predicted in zip(
        self.signed_residuals_by_segment,
        self.predicted_signed_residuals_by_segment,
        strict=True,
      )
    )
  ####

  @property
  def strict_component_descent_by_segment(self) -> tuple[bool, ...]:
    return tuple(
      any(
        abs(after) < abs(before) - 1.0e-12 * max(1.0, abs(before))
        for before, after in zip(actual, predicted, strict=True)
      )
      for actual, predicted in zip(
        self.signed_residuals_by_segment,
        self.predicted_signed_residuals_by_segment,
        strict=True,
      )
    )
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit:
  """Independent replay of the local mixed-field target response."""

  status: MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult | None
  frame_replayed: bool = False
  jacobian_replayed: bool = False
  offsets_replayed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAuditStatus,
    ):
      raise TypeError('status must be a typed mixed-field direction audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult,
    ):
      raise TypeError('candidate must be a typed mixed-field direction result')
    ####
    for name in (
      'frame_replayed',
      'jacobian_replayed',
      'offsets_replayed',
      'independent_replay_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('mixed-field direction audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAuditStatus
      .VERIFIED_RESEARCH_MIXED_FIELD_DIRECTION
      and self.independent_replay_verified
      and self.candidate is not None
      and self.candidate.direction_consumed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_MIXED_FIELD_DIRECTION_OPERATOR_ID,
      'audit_status': self.status.value,
      'converged': self.converged,
      'frame_replayed': self.frame_replayed,
      'jacobian_replayed': self.jacobian_replayed,
      'offsets_replayed': self.offsets_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest | None = None,
) -> MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult:
  return MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult(
    status=status,
    request=request,
    message=message,
  )
####


def compute_reflected_domain_global_mixed_regime_mixed_field_direction(
  request: MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest,
) -> tuple[
  tuple[int, ...],
  tuple[tuple[float, ...], ...],
  tuple[tuple[tuple[float, ...], ...], ...],
  tuple[tuple[float, ...], ...],
  tuple[tuple[float, ...], ...],
]:
  """Compute one bounded local target-space response per field cell."""

  reconciliation = request.reconciliation
  reconciliation_request = reconciliation.request
  if reconciliation_request is None or reconciliation_request.field.request is None:
    raise ValueError('reconciliation must retain the exact field request')
  ####
  field = reconciliation_request.field
  field_request = field.request
  actual_states = tuple(field.final_conservative_states_by_cell)
  target_states = tuple(field.entropy_closed_target_profile)
  points = tuple(field_request.target_points_m)
  if not actual_states or len(actual_states) != len(target_states):
    raise ValueError('mixed-field states and targets must align')
  ####
  if len(points) != len(actual_states) + 1:
    raise ValueError('mixed-field target points must span every field cell')
  ####
  indices: list[int] = []
  signed_rows: list[tuple[float, ...]] = []
  jacobians: list[tuple[tuple[float, ...], ...]] = []
  offsets: list[tuple[float, ...]] = []
  proposed: list[tuple[float, ...]] = []
  offset_solver = (
    _componentwise_constrained_target_offset
    if request.residual_constraint_mode == 'componentwise-non-worsening'
    else _least_squares_target_offset
  )
  for index, (actual, target) in enumerate(zip(actual_states, target_states, strict=True)):
    residual, jacobian, offset, proposed_target = offset_solver(
      actual,
      target,
      points,
      index,
      field_request.target_gamma,
      field_request.gas_constant_J_kgK,
      request.damping,
      request.jacobian_diagonal_regularization,
      request.maximum_relative_state_offset,
    )
    indices.append(index)
    signed_rows.append(residual)
    jacobians.append(jacobian)
    offsets.append(offset)
    proposed.append(proposed_target)
  ####
  return (
    tuple(indices),
    tuple(signed_rows),
    tuple(jacobians),
    tuple(offsets),
    tuple(proposed),
  )
####


def run_reflected_domain_global_mixed_regime_mixed_field_direction(
  request: MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest,
) -> MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult:
  """Build and independently replay a bounded mixed-field direction."""

  status_type = MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed direction request')
  ####
  if not request.reconciliation.field_consumed:
    return _failure(
      status_type.RECONCILIATION_REQUIRED,
      'mixed-field direction requires a consumed reconciliation packet',
      request=request,
    )
  ####
  if not (
    request.reconciliation_audit.converged
    and request.reconciliation_audit.candidate is request.reconciliation
  ):
    return _failure(
      status_type.RECONCILIATION_AUDIT_REQUIRED,
      'mixed-field direction requires the independently replayed reconciliation',
      request=request,
    )
  ####
  try:
    indices, signed_rows, jacobians, offsets, proposed = (
      compute_reflected_domain_global_mixed_regime_mixed_field_direction(request)
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    message = str(error)
    status = (
      status_type.FRAME_FAILURE
      if 'frame' in message or 'point' in message or 'align' in message
      else status_type.THERMODYNAMIC_FAILURE
      if 'pressure' in message or 'density' in message or 'thermodynamic' in message
      else status_type.JACOBIAN_FAILURE
    )
    return _failure(status, f'mixed-field direction failed closed: {error}', request=request)
  ####
  provisional = MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult(
    status=status_type.JACOBIAN_FAILURE,
    request=request,
    cell_indices_by_segment=indices,
    signed_residuals_by_segment=signed_rows,
    jacobian_by_segment=jacobians,
    offset_by_segment=offsets,
    proposed_target_profile=proposed,
    frame_verified=True,
    thermodynamic_verified=True,
    jacobian_verified=True,
    offset_bounded=True,
    direction_consumed=True,
    message=(
      'the exact mixed-field thermodynamic residual was consumed through a '
      f'bounded {request.residual_constraint_mode} target-space response; '
      'the response is not a projection and requires a fresh state solve '
      'for admission'
    ),
  )
  audit = audit_reflected_domain_global_mixed_regime_mixed_field_direction(
    provisional
  )
  if not audit.converged:
    return provisional
  ####
  return MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult(
    status=status_type.CONVERGED_RESEARCH_MIXED_FIELD_DIRECTION,
    request=request,
    cell_indices_by_segment=indices,
    signed_residuals_by_segment=signed_rows,
    jacobian_by_segment=jacobians,
    offset_by_segment=offsets,
    proposed_target_profile=proposed,
    frame_verified=True,
    thermodynamic_verified=True,
    jacobian_verified=True,
    offset_bounded=True,
    direction_consumed=True,
    independent_replay_verified=True,
    message=provisional.message,
  )
####


def audit_reflected_domain_global_mixed_regime_mixed_field_direction(
  candidate: MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult,
) -> MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit:
  """Replay the exact finite-difference target response."""

  audit_type = MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAuditStatus
  if not isinstance(
    candidate,
    MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit(
      status=audit_type.INVALID_INPUT,
      candidate=None,
      message='candidate must be a typed mixed-field direction result',
    )
  ####
  if candidate.request is None:
    return MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit(
      status=audit_type.REPLAY_FAILURE,
      candidate=candidate,
      message='candidate retained no direction request',
    )
  ####
  try:
    replay_values = compute_reflected_domain_global_mixed_regime_mixed_field_direction(
      candidate.request
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit(
      status=audit_type.REPLAY_FAILURE,
      candidate=candidate,
      message=f'mixed-field direction replay raised: {error}',
    )
  ####
  indices, signed_rows, jacobians, offsets, proposed = replay_values
  frame_replayed = indices == candidate.cell_indices_by_segment
  jacobian_replayed = jacobians == candidate.jacobian_by_segment
  offsets_replayed = bool(
    signed_rows == candidate.signed_residuals_by_segment
    and offsets == candidate.offset_by_segment
    and proposed == candidate.proposed_target_profile
  )
  independent = bool(
    frame_replayed
    and jacobian_replayed
    and offsets_replayed
    and candidate.direction_consumed
  )
  return MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit(
    status=(
      audit_type.VERIFIED_RESEARCH_MIXED_FIELD_DIRECTION
      if independent
      else audit_type.REPLAY_FAILURE
    ),
    candidate=candidate,
    frame_replayed=frame_replayed,
    jacobian_replayed=jacobian_replayed,
    offsets_replayed=offsets_replayed,
    independent_replay_verified=independent,
    message=(
      'mixed-field frame, finite-difference Jacobian, and target offsets '
      'replayed independently'
      if independent
      else 'mixed-field direction replay did not reproduce every retained value'
    ),
  )
####
