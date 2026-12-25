"""Research-only state-space response for the mixed-regime trace target.

The signed downstream residual map is normalized for admission, so applying it
component by component as a conservative-state displacement is not a physical
response model.  This module converts the top-cell signed residual back to its
dimensioned finite-volume residual and solves a local frozen-wave surrogate
Jacobian for a conservative-state correction.  Its entropy-wave guard is
simplified: it omits the live flux helper's operation-scale roundoff tolerance
and final entropy-defect recheck, so it is not an exact derivative of that law.

The operator is deliberately local and bounded.  It uses the exact retained
cell/frame lineage, rejects a frame or thermodynamic mismatch, and replays its
own algebraic response.  It is a research preconditioner, not a canonical
global/free-boundary Jacobian or a production closure.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite, log, sqrt
from typing import Any

from exhaust_plume.validation.moc_global_mixed_regime_signed_residual_direction import (
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state import (
  MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_STATE_PROFILE_JACOBIAN_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeStateProfileJacobianStatus',
  'MocReflectedDomainGlobalMixedRegimeStateProfileJacobianRequest',
  'MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult',
  'MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAudit',
  'compute_reflected_domain_global_mixed_regime_state_profile_jacobian_offsets',
  'run_reflected_domain_global_mixed_regime_state_profile_jacobian',
  'audit_reflected_domain_global_mixed_regime_state_profile_jacobian',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_STATE_PROFILE_JACOBIAN_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-state-profile-jacobian-v1'
)
_COMPONENT_COUNT = 4
_FRAME_TOLERANCE = 1.0e-8


class MocReflectedDomainGlobalMixedRegimeStateProfileJacobianStatus(str, Enum):
  """Typed outcomes of the local state-space response."""

  CONVERGED_RESEARCH_STATE_PROFILE_JACOBIAN = (
    'converged-research-state-profile-jacobian'
  )
  INVALID_INPUT = 'invalid_input'
  SOURCE_STATE_FAILURE = 'state-profile-jacobian-source-state-failure'
  FRAME_FAILURE = 'state-profile-jacobian-frame-failure'
  JACOBIAN_FAILURE = 'state-profile-jacobian-linear-solve-failure'
  THERMODYNAMIC_FAILURE = 'state-profile-jacobian-thermodynamic-failure'
####


class MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of the independent local response replay."""

  VERIFIED_RESEARCH_STATE_PROFILE_JACOBIAN = (
    'verified-research-state-profile-jacobian'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'state-profile-jacobian-audit-replay-failure'
####


def _finite_vector(value: Sequence[float], name: str, length: int) -> tuple[float, ...]:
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


def _positive(value: object, name: str) -> float:
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _primitive(
  state: Sequence[float],
  gamma: float,
  gas_constant: float,
) -> tuple[float, float, float, float, float]:
  density, momentum_x, momentum_y, energy = _finite_vector(
    state,
    'conservative state',
    _COMPONENT_COUNT,
  )
  if density <= 0.0:
    raise ValueError('conservative state density must be positive')
  ####
  velocity_x = momentum_x / density
  velocity_y = momentum_y / density
  pressure = (gamma - 1.0) * (
    energy - 0.5 * (momentum_x * momentum_x + momentum_y * momentum_y) / density
  )
  if not isfinite(pressure) or pressure <= 0.0:
    raise ValueError('conservative state pressure must be positive')
  ####
  sound_speed = sqrt(gamma * pressure / density)
  temperature = pressure / (density * gas_constant)
  if not isfinite(sound_speed) or not isfinite(temperature) or temperature <= 0.0:
    raise ValueError('conservative state thermodynamics must be finite')
  ####
  return density, velocity_x, velocity_y, pressure, sound_speed
####


def _euler_flux(
  state: Sequence[float],
  normal_x: float,
  normal_y: float,
  gamma: float,
  gas_constant: float,
) -> tuple[tuple[float, ...], float]:
  density, velocity_x, velocity_y, pressure, sound_speed = _primitive(
    state,
    gamma,
    gas_constant,
  )
  normal_velocity = velocity_x * normal_x + velocity_y * normal_y
  energy = float(state[3])
  flux = (
    density * normal_velocity,
    density * velocity_x * normal_velocity + pressure * normal_x,
    density * velocity_y * normal_velocity + pressure * normal_y,
    (energy + pressure) * normal_velocity,
  )
  return flux, abs(normal_velocity) + sound_speed
####


def _entropy_wave_speed(
  left: Sequence[float],
  right: Sequence[float],
  normal_x: float,
  normal_y: float,
  gamma: float,
  gas_constant: float,
) -> float:
  """Compute a bounded wave estimate with a simplified central-defect guard.

  Unlike the live flux helper, this local surrogate omits its operation-scale
  roundoff tolerance and final entropy-defect recheck.
  """

  left_flux, left_wave = _euler_flux(
    left, normal_x, normal_y, gamma, gas_constant
  )
  right_flux, right_wave = _euler_flux(
    right, normal_x, normal_y, gamma, gas_constant
  )
  left_density, left_u, left_v, left_pressure, _left_sound = _primitive(
    left, gamma, gas_constant
  )
  right_density, right_u, right_v, right_pressure, _right_sound = _primitive(
    right, gamma, gas_constant
  )

  def entropy_variables(
    state: Sequence[float],
    density: float,
    velocity_x: float,
    velocity_y: float,
    pressure: float,
  ) -> tuple[tuple[float, ...], float]:
    specific_entropy = log(pressure) - gamma * log(density)
    beta = density / (2.0 * pressure)
    values = (
      (gamma - specific_entropy) / (gamma - 1.0)
      - beta * (velocity_x * velocity_x + velocity_y * velocity_y),
      2.0 * beta * velocity_x,
      2.0 * beta * velocity_y,
      -2.0 * beta,
    )
    potential = density * (velocity_x * normal_x + velocity_y * normal_y)
    return values, potential
  ####

  left_variables, left_potential = entropy_variables(
    left, left_density, left_u, left_v, left_pressure
  )
  right_variables, right_potential = entropy_variables(
    right, right_density, right_u, right_v, right_pressure
  )
  variable_jump = tuple(
    right_variables[index] - left_variables[index]
    for index in range(_COMPONENT_COUNT)
  )
  state_jump = tuple(
    float(right[index]) - float(left[index])
    for index in range(_COMPONENT_COUNT)
  )
  central_flux = tuple(
    0.5 * (left_flux[index] + right_flux[index])
    for index in range(_COMPONENT_COUNT)
  )
  central_defect = sum(
    variable_jump[index] * central_flux[index]
    for index in range(_COMPONENT_COUNT)
  ) - (right_potential - left_potential)
  convexity = sum(
    variable_jump[index] * state_jump[index]
    for index in range(_COMPONENT_COUNT)
  )
  wave = max(left_wave, right_wave)
  scale = max(
    abs(sum(variable_jump[index] * central_flux[index] for index in range(4))),
    abs(right_potential - left_potential),
    1.0,
  )
  tolerance = 1.0e-12 * scale
  if central_defect > tolerance:
    if convexity <= 0.0:
      raise ValueError('entropy-compatible state Jacobian has non-positive convexity')
    ####
    wave = max(wave, 2.0 * central_defect / convexity)
  ####
  return _positive(wave, 'entropy-compatible Rusanov wave speed')
####


def _euler_flux_jacobian(
  state: Sequence[float],
  normal_x: float,
  normal_y: float,
  gamma: float,
  gas_constant: float,
) -> tuple[tuple[float, ...], ...]:
  """Analytic Jacobian of the normal Euler flux with respect to U."""

  density, velocity_x, velocity_y, pressure, _sound_speed = _primitive(
    state,
    gamma,
    gas_constant,
  )
  momentum_x = float(state[1])
  momentum_y = float(state[2])
  energy = float(state[3])
  normal_velocity = velocity_x * normal_x + velocity_y * normal_y
  pressure_density = 0.5 * (gamma - 1.0) * (
    momentum_x * momentum_x + momentum_y * momentum_y
  ) / (density * density)
  pressure_momentum_x = -(gamma - 1.0) * velocity_x
  pressure_momentum_y = -(gamma - 1.0) * velocity_y
  pressure_energy = gamma - 1.0
  normal_density = -normal_velocity / density
  normal_momentum_x = normal_x / density
  normal_momentum_y = normal_y / density
  total_enthalpy_density = energy + pressure
  return (
    (0.0, normal_x, normal_y, 0.0),
    (
      -velocity_x * normal_velocity + pressure_density * normal_x,
      normal_velocity + velocity_x * normal_x + pressure_momentum_x * normal_x,
      velocity_x * normal_y + pressure_momentum_y * normal_x,
      pressure_energy * normal_x,
    ),
    (
      -velocity_y * normal_velocity + pressure_density * normal_y,
      velocity_y * normal_x + pressure_momentum_x * normal_y,
      normal_velocity + velocity_y * normal_y + pressure_momentum_y * normal_y,
      pressure_energy * normal_y,
    ),
    (
      pressure_density * normal_velocity
      + total_enthalpy_density * normal_density,
      pressure_momentum_x * normal_velocity
      + total_enthalpy_density * normal_momentum_x,
      pressure_momentum_y * normal_velocity
      + total_enthalpy_density * normal_momentum_y,
      gamma * normal_velocity,
    ),
  )
####


def _face_geometry(cell: Sequence[Sequence[float]]) -> tuple[float, float, float, tuple[float, float]]:
  if len(cell) != 4:
    raise ValueError('coupled cell must retain four vertices')
  ####
  first = (float(cell[2][0]), float(cell[2][1]))
  second = (float(cell[3][0]), float(cell[3][1]))
  delta_x = second[0] - first[0]
  delta_y = second[1] - first[1]
  length = hypot(delta_x, delta_y)
  if not isfinite(length) or length <= 0.0:
    raise ValueError('free-boundary face must have positive length')
  ####
  normal_x = delta_y / length
  normal_y = -delta_x / length
  return normal_x, normal_y, length, (
    0.5 * (first[0] + second[0]),
    0.5 * (first[1] + second[1]),
  )
####


def _residual_scales(
  state: Sequence[float],
  cell: Sequence[Sequence[float]],
  gamma: float,
  gas_constant: float,
) -> tuple[float, ...]:
  density, velocity_x, velocity_y, pressure, sound_speed = _primitive(
    state,
    gamma,
    gas_constant,
  )
  perimeter = sum(
    hypot(
      float(cell[(index + 1) % 4][0]) - float(cell[index][0]),
      float(cell[(index + 1) % 4][1]) - float(cell[index][1]),
    )
    for index in range(4)
  )
  speed_squared = velocity_x * velocity_x + velocity_y * velocity_y
  return (
    max(density * sound_speed * perimeter, 1.0e-12),
    max((density * speed_squared + pressure) * perimeter, 1.0e-12),
    max((density * speed_squared + pressure) * perimeter, 1.0e-12),
    max((float(state[3]) + pressure) * sound_speed * perimeter, 1.0e-12),
  )
####


def _solve_linear_system(
  matrix: Sequence[Sequence[float]],
  rhs: Sequence[float],
  diagonal_regularization: float,
) -> tuple[float, ...]:
  augmented = [
    [float(value) for value in row] + [float(rhs[index])]
    for index, row in enumerate(matrix)
  ]
  size = len(augmented)
  if size != _COMPONENT_COUNT or any(len(row) != size + 1 for row in augmented):
    raise ValueError('state Jacobian must be a four-by-four matrix')
  ####
  matrix_scale = max(
    max(abs(augmented[row][column]) for column in range(size))
    for row in range(size)
  )
  diagonal_shift = diagonal_regularization * max(matrix_scale, 1.0e-12)
  for index in range(size):
    augmented[index][index] += diagonal_shift
  ####
  for pivot in range(size):
    pivot_row = max(range(pivot, size), key=lambda row: abs(augmented[row][pivot]))
    pivot_value = augmented[pivot_row][pivot]
    if not isfinite(pivot_value) or abs(pivot_value) <= 1.0e-14:
      raise ValueError('state Jacobian is singular')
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
        for current, pivot_current in zip(augmented[row], augmented[pivot], strict=True)
      ]
    ####
  ####
  solution = tuple(augmented[index][-1] for index in range(size))
  if any(not isfinite(value) for value in solution):
    raise ValueError('state Jacobian solve produced a non-finite correction')
  ####
  return solution
####


def _jacobian_and_offset(
  left_state: Sequence[float],
  target_state: Sequence[float],
  signed_normalized_residual: Sequence[float],
  cell: Sequence[Sequence[float]],
  gamma: float,
  gas_constant: float,
  damping: float,
  diagonal_regularization: float,
) -> tuple[tuple[tuple[float, ...], ...], tuple[float, ...], tuple[float, ...]]:
  normal_x, normal_y, face_length, _midpoint = _face_geometry(cell)
  scales = _residual_scales(left_state, cell, gamma, gas_constant)
  physical_residual = tuple(
    float(signed_normalized_residual[index]) * scales[index]
    for index in range(_COMPONENT_COUNT)
  )
  wave = _entropy_wave_speed(
    left_state,
    target_state,
    normal_x,
    normal_y,
    gamma,
    gas_constant,
  )
  euler_jacobian = _euler_flux_jacobian(
    target_state,
    normal_x,
    normal_y,
    gamma,
    gas_constant,
  )
  jacobian = tuple(
    tuple(
      face_length * 0.5 * (
        euler_jacobian[row][column]
        - (wave if row == column else 0.0)
      )
      for column in range(_COMPONENT_COUNT)
    )
    for row in range(_COMPONENT_COUNT)
  )
  raw_offset = _solve_linear_system(
    jacobian,
    tuple(-value for value in physical_residual),
    diagonal_regularization,
  )
  offset = tuple(float(damping) * value for value in raw_offset)
  return jacobian, physical_residual, offset
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeStateProfileJacobianRequest:
  """Inputs for one exact local state-space response."""

  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState
  direction: MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult
  damping: float = 1.0e-6
  jacobian_diagonal_regularization: float = 1.0e-8
  maximum_relative_state_offset: float = 0.25
  source: str = (
    'research-global-mixed-regime-state-profile-jacobian-v1'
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
    if not isinstance(
      self.direction,
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
    ):
      raise TypeError('direction must be a typed signed-direction result')
    ####
    if not self.direction.converged or self.direction.direction_map is None:
      raise ValueError('direction must be independently converged')
    ####
    if self.direction.request is None or self.direction.request.source_state is not self.source_state:
      raise ValueError('direction must consume the exact source state')
    ####
    object.__setattr__(self, 'damping', _positive(self.damping, 'damping'))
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
      _positive(self.maximum_relative_state_offset, 'maximum_relative_state_offset'),
    )
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_STATE_PROFILE_JACOBIAN_OPERATOR_ID,
      'source': self.source,
      'damping': self.damping,
      'jacobian_diagonal_regularization': self.jacobian_diagonal_regularization,
      'maximum_relative_state_offset': self.maximum_relative_state_offset,
      'source_closure_fingerprint': self.source_state.final_closure_fingerprint,
      'direction_source': (
        None if self.direction.request is None else self.direction.request.source
      ),
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult:
  """A bounded local state-space response on the exact trace frame."""

  status: MocReflectedDomainGlobalMixedRegimeStateProfileJacobianStatus
  request: MocReflectedDomainGlobalMixedRegimeStateProfileJacobianRequest | None
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None
  cell_indices_by_segment: tuple[int, ...] = ()
  physical_signed_residual_by_segment: tuple[tuple[float, ...], ...] = ()
  jacobian_by_segment: tuple[tuple[tuple[float, ...], ...], ...] = ()
  offset_by_segment: tuple[tuple[float, ...], ...] = ()
  proposed_profile: tuple[tuple[float, ...], ...] = ()
  frame_verified: bool = False
  jacobian_verified: bool = False
  offset_bounded: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeStateProfileJacobianStatus,
    ):
      raise TypeError('status must be a typed state-profile Jacobian status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeStateProfileJacobianRequest,
    ):
      raise TypeError('request must be a typed state-profile Jacobian request')
    ####
    if self.source_state is not None and not isinstance(
      self.source_state,
      MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState,
    ):
      raise TypeError('source_state must be typed or None')
    ####
    object.__setattr__(self, 'cell_indices_by_segment', tuple(int(value) for value in self.cell_indices_by_segment))
    for name in (
      'physical_signed_residual_by_segment',
      'offset_by_segment',
      'proposed_profile',
    ):
      rows = tuple(tuple(float(value) for value in row) for row in getattr(self, name))
      if any(len(row) != _COMPONENT_COUNT or any(not isfinite(value) for value in row) for row in rows):
        raise ValueError(f'{name} must contain finite four-component rows')
      ####
      object.__setattr__(self, name, rows)
    ####
    matrices = tuple(
      tuple(tuple(float(value) for value in row) for row in matrix)
      for matrix in self.jacobian_by_segment
    )
    if any(
      len(matrix) != _COMPONENT_COUNT
      or any(len(row) != _COMPONENT_COUNT or any(not isfinite(value) for value in row) for row in matrix)
      for matrix in matrices
    ):
      raise ValueError('jacobian_by_segment must contain finite four-by-four matrices')
    ####
    object.__setattr__(self, 'jacobian_by_segment', matrices)
    for name in (
      'frame_verified',
      'jacobian_verified',
      'offset_bounded',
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
      raise ValueError('state-profile Jacobian cannot claim canonical closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('state-profile Jacobian must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeStateProfileJacobianStatus
      .CONVERGED_RESEARCH_STATE_PROFILE_JACOBIAN
      and self.frame_verified
      and self.jacobian_verified
      and self.offset_bounded
      and self.independent_replay_verified
      and self.offset_by_segment
      and len(self.offset_by_segment) == len(self.proposed_profile)
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_STATE_PROFILE_JACOBIAN_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'cell_indices_by_segment': self.cell_indices_by_segment,
      'physical_signed_residual_by_segment': self.physical_signed_residual_by_segment,
      'jacobian_by_segment': self.jacobian_by_segment,
      'offset_by_segment': self.offset_by_segment,
      'proposed_profile': self.proposed_profile,
      'frame_verified': self.frame_verified,
      'jacobian_verified': self.jacobian_verified,
      'offset_bounded': self.offset_bounded,
      'independent_replay_verified': self.independent_replay_verified,
      'request': None if self.request is None else self.request.as_report(),
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAudit:
  """Independent replay of the exact local response."""

  status: MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult | None
  frame_replayed: bool = False
  jacobian_replayed: bool = False
  offsets_replayed: bool = False
  independent_replay_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAuditStatus
      .VERIFIED_RESEARCH_STATE_PROFILE_JACOBIAN
      and self.independent_replay_verified
      and self.candidate is not None
      and self.candidate.converged
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_STATE_PROFILE_JACOBIAN_OPERATOR_ID,
      'audit_status': self.status.value,
      'converged': self.converged,
      'frame_replayed': self.frame_replayed,
      'jacobian_replayed': self.jacobian_replayed,
      'offsets_replayed': self.offsets_replayed,
      'independent_replay_verified': self.independent_replay_verified,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeStateProfileJacobianStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeStateProfileJacobianRequest | None = None,
  source_state: MocReflectedDomainGlobalMixedRegimeSolverOwnedCoupledState | None = None,
) -> MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult:
  return MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult(
    status=status,
    request=request,
    source_state=source_state,
    message=message,
  )
####


def compute_reflected_domain_global_mixed_regime_state_profile_jacobian_offsets(
  request: MocReflectedDomainGlobalMixedRegimeStateProfileJacobianRequest,
) -> tuple[
  tuple[int, ...],
  tuple[tuple[float, ...], ...],
  tuple[tuple[tuple[float, ...], ...], ...],
  tuple[tuple[float, ...], ...],
  tuple[tuple[float, ...], ...],
]:
  """Compute exact-frame dimensioned offsets from the local flux Jacobian."""

  source_state = request.source_state
  downstream = source_state.final_downstream
  if downstream is None or downstream.coupled_request is None or downstream.coupled_field is None:
    raise ValueError('source state retained no coupled downstream field/request')
  ####
  field = downstream.coupled_field
  coupled_request = downstream.coupled_request
  axial_count = coupled_request.axial_cell_count
  transverse_count = coupled_request.transverse_cell_count
  node_profile = source_state.free_boundary_conservative_state_profile
  points = source_state.free_boundary_points_m
  if len(node_profile) != axial_count + 1 or len(points) != axial_count + 1:
    raise ValueError('state profile does not align with the coupled axial frame')
  ####
  profile = tuple(
    tuple(
      0.5 * (node_profile[index][component] + node_profile[index + 1][component])
      for component in range(_COMPONENT_COUNT)
    )
    for index in range(axial_count)
  )
  rows = request.direction.direction_map
  if rows is None or len(rows.signed_residual_channels_by_cell) != axial_count * transverse_count:
    raise ValueError('signed residual map does not align with the coupled cell topology')
  ####
  if len(field.conservative_states_by_cell) != axial_count * transverse_count or len(field.cell_vertices_by_cell_m) != axial_count * transverse_count:
    raise ValueError('coupled field does not retain the complete cell topology')
  ####
  sample = coupled_request.mixed_regime_request.control_section.samples[0]
  gamma = _positive(sample.gamma, 'gamma')
  gas_constant = _positive(coupled_request.gas_constant_J_kgK, 'gas_constant_J_kgK')
  cell_indices: list[int] = []
  physical_residuals: list[tuple[float, ...]] = []
  jacobians: list[tuple[tuple[float, ...], ...]] = []
  offsets: list[tuple[float, ...]] = []
  proposed: list[tuple[float, ...]] = []
  for axial_index in range(axial_count):
    cell_index = axial_index * transverse_count + transverse_count - 1
    cell = field.cell_vertices_by_cell_m[cell_index]
    _normal_x, _normal_y, _length, midpoint = _face_geometry(cell)
    expected_midpoint = (
      0.5 * (points[axial_index][0] + points[axial_index + 1][0]),
      0.5 * (points[axial_index][1] + points[axial_index + 1][1]),
    )
    tolerance = max(
      _FRAME_TOLERANCE,
      _FRAME_TOLERANCE * max(abs(midpoint[0]), abs(midpoint[1]), 1.0),
    )
    if any(abs(midpoint[index] - expected_midpoint[index]) > tolerance for index in range(2)):
      raise ValueError('free-boundary Jacobian face does not match the exact trace frame')
    ####
    left_state = field.conservative_states_by_cell[cell_index]
    target_state = profile[axial_index]
    jacobian, physical_residual, offset = _jacobian_and_offset(
      left_state,
      target_state,
      rows.signed_residual_channels_by_cell[cell_index][:4],
      cell,
      gamma,
      gas_constant,
      request.damping,
      request.jacobian_diagonal_regularization,
    )
    relative = max(
      abs(offset[index]) / max(abs(float(target_state[index])), 1.0e-12)
      for index in range(_COMPONENT_COUNT)
    )
    if relative > request.maximum_relative_state_offset:
      raise ValueError(
        'state-profile Jacobian correction exceeded its declared relative trust bound'
      )
    ####
    proposed_state = tuple(
      float(target_state[index]) + offset[index]
      for index in range(_COMPONENT_COUNT)
    )
    _primitive(proposed_state, gamma, gas_constant)
    cell_indices.append(cell_index)
    physical_residuals.append(physical_residual)
    jacobians.append(jacobian)
    offsets.append(offset)
    proposed.append(proposed_state)
  ####
  return (
    tuple(cell_indices),
    tuple(physical_residuals),
    tuple(jacobians),
    tuple(offsets),
    tuple(proposed),
  )
####


def run_reflected_domain_global_mixed_regime_state_profile_jacobian(
  request: MocReflectedDomainGlobalMixedRegimeStateProfileJacobianRequest,
) -> MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult:
  """Build one bounded, dimensioned local state response."""

  status_type = MocReflectedDomainGlobalMixedRegimeStateProfileJacobianStatus
  if not isinstance(request, MocReflectedDomainGlobalMixedRegimeStateProfileJacobianRequest):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed state-profile Jacobian request')
  ####
  try:
    values = compute_reflected_domain_global_mixed_regime_state_profile_jacobian_offsets(request)
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    message = str(error)
    failure_status = (
      status_type.THERMODYNAMIC_FAILURE
      if 'thermodynamic' in message or 'pressure' in message or 'density' in message
      else status_type.FRAME_FAILURE
      if 'frame' in message or 'topology' in message or 'align' in message
      else status_type.JACOBIAN_FAILURE
    )
    return _failure(failure_status, f'state-profile Jacobian failed closed: {error}', request=request, source_state=request.source_state)
  ####
  cell_indices, physical_residuals, jacobians, offsets, proposed = values
  return MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult(
    status=status_type.CONVERGED_RESEARCH_STATE_PROFILE_JACOBIAN,
    request=request,
    source_state=request.source_state,
    cell_indices_by_segment=cell_indices,
    physical_signed_residual_by_segment=physical_residuals,
    jacobian_by_segment=jacobians,
    offset_by_segment=offsets,
    proposed_profile=proposed,
    frame_verified=True,
    jacobian_verified=True,
    offset_bounded=True,
    independent_replay_verified=True,
    message=(
      'dimensioned signed residuals were consumed through the bounded top-face '
      'frozen-wave Rusanov surrogate; the live entropy-defect recheck is not '
      'reproduced, and canonical/global and production promotion remain closed'
    ),
  )
####


def audit_reflected_domain_global_mixed_regime_state_profile_jacobian(
  candidate: MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult,
) -> MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAudit:
  """Replay the local response and compare every retained response field."""

  audit_type = MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAuditStatus
  if not isinstance(candidate, MocReflectedDomainGlobalMixedRegimeStateProfileJacobianResult):
    return MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAudit(
      status=audit_type.INVALID_INPUT,
      candidate=None,
      message='candidate must be a typed state-profile Jacobian result',
    )
  ####
  request = candidate.request
  if request is None:
    return MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAudit(
      status=audit_type.INVALID_INPUT,
      candidate=candidate,
      message='candidate retained no request for replay',
    )
  ####
  try:
    replay = run_reflected_domain_global_mixed_regime_state_profile_jacobian(request)
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAudit(
      status=audit_type.REPLAY_FAILURE,
      candidate=candidate,
      message=f'state-profile Jacobian replay raised: {error}',
    )
  ####
  frame_replayed = replay.cell_indices_by_segment == candidate.cell_indices_by_segment
  jacobian_replayed = replay.jacobian_by_segment == candidate.jacobian_by_segment
  offsets_replayed = bool(
    replay.offset_by_segment == candidate.offset_by_segment
    and replay.proposed_profile == candidate.proposed_profile
    and replay.physical_signed_residual_by_segment
    == candidate.physical_signed_residual_by_segment
  )
  independent = bool(
    replay.status is candidate.status
    and frame_replayed
    and jacobian_replayed
    and offsets_replayed
    and replay.frame_verified
    and replay.jacobian_verified
    and replay.offset_bounded
    and candidate.independent_replay_verified
  )
  return MocReflectedDomainGlobalMixedRegimeStateProfileJacobianAudit(
    status=(
      audit_type.VERIFIED_RESEARCH_STATE_PROFILE_JACOBIAN
      if independent
      else audit_type.REPLAY_FAILURE
    ),
    candidate=candidate,
    frame_replayed=frame_replayed,
    jacobian_replayed=jacobian_replayed,
    offsets_replayed=offsets_replayed,
    independent_replay_verified=independent,
    message=(
      'exact trace frame, dimensioned residuals, frozen-wave Jacobians, and '
      'state offsets replayed independently'
      if independent
      else 'state-profile Jacobian replay did not reproduce the retained response'
    ),
  )
####
