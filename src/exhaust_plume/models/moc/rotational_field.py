"""Shock-seeded open characteristic layers for rotational planar flow.

This module connects the local entropy-aware characteristic primitive to the
existing attached-shock fit data. It builds an open shock-to-axis fan strip;
ambient closure, a material-streamline replay, and global Euler closure remain
separate admission gates.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import atan2, cos, hypot, isfinite, log, pi, sin
from typing import Sequence

from exhaust_plume.models.moc.compression import solve_attached_compression_to_turn
from exhaust_plume.models.moc.post_shock import MocShockBoundaryFitResult
from exhaust_plume.models.moc.rotational_characteristics import (
  MocRotationalCharacteristicPointResult,
  MocRotationalCharacteristicState,
  MocRotationalCharacteristicStatus,
  rotational_interior_characteristic_point,
  shock_entropy_jump_from_total_pressures_and_mach,
)
from exhaust_plume.models.moc.topology import MocTopologyResult, validate_moc_mesh
from exhaust_plume.models.moc.zone import MocCharacteristicCell

__all__ = (
  'MocRotationalCharacteristicFieldResult',
  'MocRotationalCharacteristicFieldStatus',
  'MocRotationalCharacteristicOrientation',
  'MocRotationalCharacteristicNode',
  'MocRotationalShockFrontBuildResult',
  'MocRotationalShockFrontBuildStatus',
  'assemble_rotational_companion_characteristic_strip',
  'build_rotational_shock_front',
  'classify_rotational_characteristic_front',
  'march_rotational_characteristic_layers',
)


class MocRotationalShockFrontBuildStatus(str, Enum):
  """Outcome of deriving downstream entropy on a fitted shock boundary."""

  CONVERGED_SOURCE_PROFILE = 'converged-rotational-shock-entropy-profile'
  INVALID_INPUT = 'invalid_input'
  SOURCE_MISMATCH = 'shock-entropy-source-mismatch'
  SHOCK_JUMP_FAILURE = 'shock-entropy-jump-failure'
####


@dataclass(frozen=True, slots=True)
class MocRotationalShockFrontBuildResult:
  """Shock-sampled rotational states plus entropy-source consistency data."""

  status: MocRotationalShockFrontBuildStatus
  states: tuple[MocRotationalCharacteristicState, ...]
  entropy_jumps_over_R: tuple[float, ...]
  maximum_stagnation_entropy_mismatch_over_R: float | None
  message: str = ''

  @property
  def converged(self) -> bool:
    return self.status is MocRotationalShockFrontBuildStatus.CONVERGED_SOURCE_PROFILE
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'shock_sample_count': len(self.states),
      'entropy_jumps_over_R': list(self.entropy_jumps_over_R),
      'maximum_stagnation_entropy_mismatch_over_R': (
        self.maximum_stagnation_entropy_mismatch_over_R
      ),
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


class MocRotationalCharacteristicFieldStatus(str, Enum):
  """Outcome for a shock-seeded, physically open rotational characteristic strip."""

  CONVERGED_OPEN = 'converged-open-rotational-characteristic-strip'
  INVALID_INPUT = 'invalid_input'
  COMPANION_BOUNDARY_REQUIRED = 'companion-characteristic-boundary-required'
  CHARACTERISTIC_ORIENTATION_FAILURE = 'characteristic-orientation-failure'
  ENTROPY_FAILURE = 'rotational-field-entropy-failure'
  GEOMETRY_FAILURE = 'rotational-field-geometry-failure'
  TOPOLOGY_FAILURE = 'rotational-field-topology-failure'
####


class MocRotationalCharacteristicOrientation(str, Enum):
  """Initial-front characteristic count from its tangent and downstream state."""

  MIXED_CHARACTERISTIC = 'mixed-characteristic-boundary'
  TWO_FAMILY_FORWARD_CAUCHY = 'two-family-forward-cauchy'
  CHARACTERISTIC_DEGENERATE = 'characteristic-degenerate'
  ORIENTATION_CROSSING = 'orientation-crossing'
####


@dataclass(frozen=True, slots=True)
class MocRotationalCharacteristicNode:
  """One interior state and its source pair in a characteristic layer."""

  layer_index: int
  interval_index: int
  point_result: MocRotationalCharacteristicPointResult

  @property
  def state(self) -> MocRotationalCharacteristicState:
    if self.point_result.state is None:
      raise ValueError('failed rotational node has no state')
    ####
    return self.point_result.state
  ####

  @property
  def point_m(self) -> tuple[float, float]:
    if self.point_result.point_m is None:
      raise ValueError('failed rotational node has no point')
    ####
    return self.point_result.point_m
  ####
####


@dataclass(frozen=True, slots=True)
class MocRotationalCharacteristicFieldResult:
  """All successfully marched fronts and cells for an open rotational strip."""

  status: MocRotationalCharacteristicFieldStatus
  initial_front: tuple[MocRotationalCharacteristicState, ...]
  fronts: tuple[tuple[MocRotationalCharacteristicState, ...], ...]
  nodes: tuple[MocRotationalCharacteristicNode, ...]
  cells: tuple[MocCharacteristicCell, ...]
  topology: MocTopologyResult
  maximum_entropy_gradient_mismatch_over_R_per_m: float | None
  maximum_compatibility_residual_rad: float | None
  maximum_geometry_update_residual_m: float | None
  maximum_state_update_residual: float | None
  minimum_forward_margin_m: float | None
  message: str = ''
  companion_front: tuple[MocRotationalCharacteristicState, ...] = ()
  initial_front_orientation: MocRotationalCharacteristicOrientation | None = None
  initial_boundary_kind: str = 'shock-only'

  @property
  def converged(self) -> bool:
    return self.status is MocRotationalCharacteristicFieldStatus.CONVERGED_OPEN
  ####

  def __post_init__(self) -> None:
    for name in ('initial_front', 'companion_front'):
      states = tuple(getattr(self, name))
      if any(not isinstance(state, MocRotationalCharacteristicState) for state in states):
        raise TypeError(f'{name} must contain rotational characteristic states')
      ####
      object.__setattr__(self, name, states)
    ####
    fronts = tuple(tuple(front) for front in self.fronts)
    if any(
      not isinstance(state, MocRotationalCharacteristicState)
      for front in fronts
      for state in front
    ):
      raise TypeError('fronts must contain sequences of rotational characteristic states')
    ####
    object.__setattr__(self, 'fronts', fronts)
    if self.initial_front_orientation is not None and not isinstance(
      self.initial_front_orientation,
      MocRotationalCharacteristicOrientation,
    ):
      raise TypeError(
        'initial_front_orientation must be a rotational characteristic orientation or None'
      )
    ####
    if self.initial_boundary_kind not in ('shock-only', 'shock-and-companion'):
      raise ValueError('initial_boundary_kind must identify the supplied boundary data')
    ####
  ####

  @property
  def physical_closure_verified(self) -> bool:
    return False
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'front_count': len(self.fronts),
      'characteristic_layer_count': max(0, len(self.fronts) - 1),
      'initial_sample_count': len(self.initial_front),
      'companion_sample_count': len(self.companion_front),
      'initial_front_orientation': (
        None
        if self.initial_front_orientation is None
        else self.initial_front_orientation.value
      ),
      'initial_boundary_kind': self.initial_boundary_kind,
      'node_count': len(self.nodes),
      'cell_count': len(self.cells),
      'topology': {
        'status': self.topology.status.value,
        'connected': self.topology.connected,
        'nonmanifold_edge_count': self.topology.nonmanifold_edge_count,
      },
      'maximum_entropy_gradient_mismatch_over_R_per_m': (
        self.maximum_entropy_gradient_mismatch_over_R_per_m
      ),
      'maximum_compatibility_residual_rad': self.maximum_compatibility_residual_rad,
      'maximum_geometry_update_residual_m': self.maximum_geometry_update_residual_m,
      'maximum_state_update_residual': self.maximum_state_update_residual,
      'minimum_forward_margin_m': self.minimum_forward_margin_m,
      'physical_closure_verified': self.physical_closure_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def _shock_front_failure(
    status: MocRotationalShockFrontBuildStatus,
    message: str,
    *,
    jumps: tuple[float, ...] = (),
    mismatch: float | None = None,
) -> MocRotationalShockFrontBuildResult:
  return MocRotationalShockFrontBuildResult(
    status=status,
    states=(),
    entropy_jumps_over_R=jumps,
    maximum_stagnation_entropy_mismatch_over_R=mismatch,
    message=message,
  )
####


def build_rotational_shock_front(
    shock_fit: MocShockBoundaryFitResult,
    *,
    shock_angle_tolerance_rad: float = 1.0e-8,
    entropy_source_tolerance_over_R: float = 1.0e-8,
    position_tolerance_m: float = 1.0e-10,
) -> MocRotationalShockFrontBuildResult:
  """Seed each post-shock characteristic state with shock-derived entropy.

  Entropy jumps are recomputed from the retained upstream/downstream total
  pressures and Mach numbers. The reconstructed shock profile is cross-checked
  against the equivalent perfect-gas stagnation-pressure entropy relation at
  constant total temperature.
  """

  if not isinstance(shock_fit, MocShockBoundaryFitResult):
    return _shock_front_failure(
      MocRotationalShockFrontBuildStatus.INVALID_INPUT,
      'shock_fit must be a MocShockBoundaryFitResult',
    )
  ####
  for name, value in (
    ('shock_angle_tolerance_rad', shock_angle_tolerance_rad),
    ('entropy_source_tolerance_over_R', entropy_source_tolerance_over_R),
    ('position_tolerance_m', position_tolerance_m),
  ):
    if not isfinite(float(value)) or value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####
  if not shock_fit.converged:
    return _shock_front_failure(
      MocRotationalShockFrontBuildStatus.INVALID_INPUT,
      f'shock entropy seeding requires a converged shock fit: {shock_fit.message}',
    )
  ####
  samples = tuple(shock_fit.boundary_states)
  upstream_states = tuple(shock_fit.upstream_states)
  if len(samples) < 3 or len(upstream_states) != len(samples):
    return _shock_front_failure(
      MocRotationalShockFrontBuildStatus.INVALID_INPUT,
      'shock entropy seeding requires matching downstream and upstream samples',
    )
  ####
  if (
    shock_fit.maximum_shock_angle_residual_rad is None
    or shock_fit.maximum_shock_angle_residual_rad > shock_angle_tolerance_rad
  ):
    return _shock_front_failure(
      MocRotationalShockFrontBuildStatus.INVALID_INPUT,
      'shock entropy seeding requires an admitted shock-tangent residual',
    )
  ####
  gamma = samples[0].state.gamma
  if any(
    abs(sample.state.gamma - gamma) > entropy_source_tolerance_over_R
    or abs(upstream.gamma - gamma) > entropy_source_tolerance_over_R
    for sample, upstream in zip(samples, upstream_states, strict=True)
  ):
    return _shock_front_failure(
      MocRotationalShockFrontBuildStatus.INVALID_INPUT,
      'upstream and downstream shock states must use one gamma',
    )
  ####
  for index, (sample, upstream) in enumerate(
    zip(samples, upstream_states, strict=True)
  ):
    if (
      abs(sample.state.x_m - sample.point_m[0]) > position_tolerance_m
      or abs(sample.state.y_m - sample.point_m[1]) > position_tolerance_m
      or abs(upstream.x_m - sample.point_m[0]) > position_tolerance_m
      or abs(upstream.y_m - sample.point_m[1]) > position_tolerance_m
    ):
      return _shock_front_failure(
        MocRotationalShockFrontBuildStatus.INVALID_INPUT,
        f'shock sample {index} has an unbound upstream or downstream state',
      )
    ####
  ####
  if abs(samples[-1].point_m[1]) > position_tolerance_m:
    return _shock_front_failure(
      MocRotationalShockFrontBuildStatus.INVALID_INPUT,
      'shock entropy source profile must terminate on the symmetry line',
    )
  ####
  if abs(samples[-1].state.theta_rad) > shock_angle_tolerance_rad:
    return _shock_front_failure(
      MocRotationalShockFrontBuildStatus.INVALID_INPUT,
      'terminal post-shock source state must satisfy centerline tangency',
    )
  ####

  jumps: list[float] = []
  try:
    for sample, upstream in zip(samples, upstream_states, strict=True):
      target_turn = abs(sample.state.theta_rad - upstream.theta_rad)
      if target_turn <= shock_angle_tolerance_rad:
        pressure_loss_residual = abs(
          log(
            sample.downstream_total_pressure_Pa
            / sample.upstream_total_pressure_Pa
          )
        )
        mach_residual = abs(log(sample.state.mach / upstream.mach))
        if max(pressure_loss_residual, mach_residual) > entropy_source_tolerance_over_R:
          return _shock_front_failure(
            MocRotationalShockFrontBuildStatus.SOURCE_MISMATCH,
            f'shock sample {len(jumps)} zero-strength attachment changes '
            'total pressure or Mach',
            jumps=tuple(jumps),
            mismatch=max(pressure_loss_residual, mach_residual),
          )
        ####
        jumps.append(0.0)
        continue
      ####
      upstream_factor = 1.0 + 0.5 * (gamma - 1.0) * upstream.mach**2
      upstream_static_pressure = sample.upstream_total_pressure_Pa / (
        upstream_factor ** (gamma / (gamma - 1.0))
      )
      compression = solve_attached_compression_to_turn(
        upstream_mach=upstream.mach,
        gamma=gamma,
        upstream_pressure_Pa=upstream_static_pressure,
        target_turn_rad=target_turn,
      )
      if (
        not compression.converged
        or compression.downstream_mach is None
        or compression.downstream_total_pressure_Pa is None
        or compression.total_pressure_ratio is None
      ):
        return _shock_front_failure(
          MocRotationalShockFrontBuildStatus.SHOCK_JUMP_FAILURE,
          f'shock sample {len(jumps)} could not be independently re-solved: '
          f'{compression.message}',
          jumps=tuple(jumps),
        )
      ####
      pressure_loss_residual = abs(
        log(
          sample.downstream_total_pressure_Pa
          / compression.downstream_total_pressure_Pa
        )
      )
      mach_residual = abs(log(sample.state.mach / compression.downstream_mach))
      if max(pressure_loss_residual, mach_residual) > entropy_source_tolerance_over_R:
        return _shock_front_failure(
          MocRotationalShockFrontBuildStatus.SOURCE_MISMATCH,
          f'shock sample {len(jumps)} total-pressure loss or downstream Mach '
          'does not match the independently re-solved attached shock',
          jumps=tuple(jumps),
          mismatch=max(pressure_loss_residual, mach_residual),
        )
      ####
      entropy_jump = -log(compression.total_pressure_ratio)
      thermodynamic_jump = shock_entropy_jump_from_total_pressures_and_mach(
        sample.upstream_total_pressure_Pa,
        sample.downstream_total_pressure_Pa,
        upstream.mach,
        sample.state.mach,
        gamma,
      )
      if abs(entropy_jump - thermodynamic_jump) > entropy_source_tolerance_over_R:
        return _shock_front_failure(
          MocRotationalShockFrontBuildStatus.SOURCE_MISMATCH,
          f'shock sample {len(jumps)} RH entropy and stagnation-pressure '
          'entropy disagree',
          jumps=tuple(jumps),
          mismatch=abs(entropy_jump - thermodynamic_jump),
        )
      ####
      jumps.append(entropy_jump)
    ####
  except (ArithmeticError, FloatingPointError, ValueError) as error:
    return _shock_front_failure(
      MocRotationalShockFrontBuildStatus.SHOCK_JUMP_FAILURE,
      f'shock entropy jump could not be reconstructed: {error}',
      jumps=tuple(jumps),
    )
  ####
  if any(jump < -entropy_source_tolerance_over_R for jump in jumps):
    return _shock_front_failure(
      MocRotationalShockFrontBuildStatus.SHOCK_JUMP_FAILURE,
      'shock sample produced a negative entropy jump',
      jumps=tuple(jumps),
    )
  ####

  upstream_reference = samples[0].upstream_total_pressure_Pa
  downstream_reference = samples[0].downstream_total_pressure_Pa
  shock_reference_jump = jumps[0]
  seeded_entropy: list[float] = []
  mismatch_values: list[float] = []
  for sample, jump in zip(samples, jumps, strict=True):
    # At fixed total enthalpy, s/R differs from -log(p0) only by a
    # state-independent constant.  Equation 53's shock entropy jump and the
    # stagnation-pressure reconstruction must therefore use the same physical
    # s/R normalization, without an extra (gamma - 1) factor.
    upstream_entropy_change = -log(
      sample.upstream_total_pressure_Pa / upstream_reference
    )
    shock_seed = upstream_entropy_change + jump - shock_reference_jump
    stagnation_entropy_change = -log(
      sample.downstream_total_pressure_Pa / downstream_reference
    )
    seeded_entropy.append(shock_seed)
    mismatch_values.append(abs(shock_seed - stagnation_entropy_change))
  ####
  maximum_mismatch = max(mismatch_values, default=0.0)
  if maximum_mismatch > entropy_source_tolerance_over_R:
    return _shock_front_failure(
      MocRotationalShockFrontBuildStatus.SOURCE_MISMATCH,
      'shock-jump entropy and stagnation-pressure entropy profiles disagree',
      jumps=tuple(jumps),
      mismatch=maximum_mismatch,
    )
  ####
  states = tuple(
    MocRotationalCharacteristicState(
      x_m=sample.point_m[0],
      y_m=sample.point_m[1],
      theta_rad=sample.state.theta_rad,
      mach=sample.state.mach,
      entropy_over_R=entropy,
      gamma=gamma,
    )
    for sample, entropy in zip(samples, seeded_entropy, strict=True)
  )
  return MocRotationalShockFrontBuildResult(
    status=MocRotationalShockFrontBuildStatus.CONVERGED_SOURCE_PROFILE,
    states=states,
    entropy_jumps_over_R=tuple(jumps),
    maximum_stagnation_entropy_mismatch_over_R=maximum_mismatch,
  )
####


def _field_result(
    status: MocRotationalCharacteristicFieldStatus,
    *,
    initial_front: tuple[MocRotationalCharacteristicState, ...],
    fronts: tuple[tuple[MocRotationalCharacteristicState, ...], ...],
    nodes: tuple[MocRotationalCharacteristicNode, ...],
    cells: tuple[MocCharacteristicCell, ...],
    minimum_forward_margin_m: float | None,
    message: str,
    companion_front: tuple[MocRotationalCharacteristicState, ...] = (),
    initial_front_orientation: MocRotationalCharacteristicOrientation | None = None,
    initial_boundary_kind: str = 'shock-only',
) -> MocRotationalCharacteristicFieldResult:
  retained_initial_front = tuple(
    state
    for state in initial_front
    if isinstance(state, MocRotationalCharacteristicState)
  )
  retained_companion_front = tuple(
    state
    for state in companion_front
    if isinstance(state, MocRotationalCharacteristicState)
  )
  retained_fronts = tuple(
    tuple(
      state
      for state in front
      if isinstance(state, MocRotationalCharacteristicState)
    )
    for front in fronts
  )
  topology = validate_moc_mesh(cells)
  return MocRotationalCharacteristicFieldResult(
    status=status,
    initial_front=retained_initial_front,
    fronts=retained_fronts,
    nodes=nodes,
    cells=cells,
    topology=topology,
    maximum_entropy_gradient_mismatch_over_R_per_m=max(
      (
        node.point_result.entropy_gradient_mismatch_over_R_per_m
        for node in nodes
        if node.point_result.entropy_gradient_mismatch_over_R_per_m is not None
      ),
      default=None,
    ),
    maximum_compatibility_residual_rad=max(
      (
        abs(value)
        for node in nodes
        for value in (
          node.point_result.compatibility_residual_plus_rad,
          node.point_result.compatibility_residual_minus_rad,
        )
        if value is not None
      ),
      default=None,
    ),
    maximum_geometry_update_residual_m=max(
      (
        node.point_result.geometry_update_residual_m
        for node in nodes
        if node.point_result.geometry_update_residual_m is not None
      ),
      default=None,
    ),
    maximum_state_update_residual=max(
      (
        node.point_result.state_update_residual
        for node in nodes
        if node.point_result.state_update_residual is not None
      ),
      default=None,
    ),
    minimum_forward_margin_m=minimum_forward_margin_m,
    message=message,
    companion_front=retained_companion_front,
    initial_front_orientation=initial_front_orientation,
    initial_boundary_kind=initial_boundary_kind,
  )
####


def _wrapped_angle_difference(first: float, second: float) -> float:
  difference = first - second
  while difference > pi:
    difference -= 2.0 * pi
  ####
  while difference < -pi:
    difference += 2.0 * pi
  ####
  return difference
####


def _front_tangent(front: Sequence[MocRotationalCharacteristicState], index: int) -> tuple[float, float]:
  first_index = max(0, index - 1)
  last_index = min(len(front) - 1, index + 1)
  first = front[first_index]
  last = front[last_index]
  dx = last.x_m - first.x_m
  dy = last.y_m - first.y_m
  length = hypot(dx, dy)
  if length <= 0.0:
    raise ValueError('characteristic front tangent is degenerate')
  ####
  return dx / length, dy / length
####


def classify_rotational_characteristic_front(
    front: Sequence[MocRotationalCharacteristicState],
    *,
    angle_tolerance_rad: float = 1.0e-8,
) -> MocRotationalCharacteristicOrientation:
  """Classify whether a front can provide both forward characteristic families.

  The front is sampled in its supplied order. A tangent inside the downstream
  Mach cone is a mixed-characteristic boundary: one family must be supplied
  from a second boundary. This geometry-only classification does not verify
  that such a companion boundary is physically closed.
  """

  samples = tuple(front)
  tolerance = float(angle_tolerance_rad)
  if not isfinite(tolerance) or tolerance <= 0.0:
    raise ValueError('angle_tolerance_rad must be finite and positive')
  ####
  if len(samples) < 2 or any(
    not isinstance(state, MocRotationalCharacteristicState)
    for state in samples
  ):
    raise ValueError('front must contain at least two rotational states')
  ####
  orientations: list[MocRotationalCharacteristicOrientation] = []
  for index, state in enumerate(samples):
    tangent_x, tangent_y = _front_tangent(samples, index)
    tangent_angle = atan2(tangent_y, tangent_x)
    relative_angle = _wrapped_angle_difference(tangent_angle, state.theta_rad)
    if abs(abs(relative_angle) - state.mu_rad) <= tolerance:
      orientations.append(
        MocRotationalCharacteristicOrientation.CHARACTERISTIC_DEGENERATE
      )
    elif -state.mu_rad < relative_angle < state.mu_rad:
      orientations.append(MocRotationalCharacteristicOrientation.MIXED_CHARACTERISTIC)
    else:
      orientations.append(
        MocRotationalCharacteristicOrientation.TWO_FAMILY_FORWARD_CAUCHY
      )
    ####
  ####
  if any(
    value is MocRotationalCharacteristicOrientation.CHARACTERISTIC_DEGENERATE
    for value in orientations
  ):
    return MocRotationalCharacteristicOrientation.CHARACTERISTIC_DEGENERATE
  ####
  if any(value is not orientations[0] for value in orientations[1:]):
    return MocRotationalCharacteristicOrientation.ORIENTATION_CROSSING
  ####
  return orientations[0]
####


def assemble_rotational_companion_characteristic_strip(
    shock_front: Sequence[MocRotationalCharacteristicState],
    companion_front: Sequence[MocRotationalCharacteristicState],
    *,
    position_tolerance_m: float = 1.0e-10,
    compatibility_tolerance: float = 1.0e-10,
    orientation_tolerance: float = 1.0e-8,
) -> MocRotationalCharacteristicFieldResult:
  """Assemble one entropy-aware layer from shock C+ and companion C- data.

  The two fronts must be aligned sample-for-sample in x. The shock front is
  ordered downstream and toward the symmetry line; the companion is on its
  left-normal side. C+ must enter the strip from the shock and C- must enter
  from the companion boundary. This produces an open local characteristic
  strip only; it does not establish ambient, Euler, centerline, or global
  closure.
  """

  shock = tuple(shock_front)
  companion = tuple(companion_front)
  if (
    len(shock) < 2
    or len(companion) != len(shock)
    or any(
      not isinstance(state, MocRotationalCharacteristicState)
      for state in (*shock, *companion)
    )
  ):
    return _field_result(
      MocRotationalCharacteristicFieldStatus.INVALID_INPUT,
      initial_front=shock,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message='aligned shock and companion fronts need at least two typed states',
      companion_front=companion,
      initial_boundary_kind='shock-and-companion',
    )
  ####
  for name, value in (
    ('position_tolerance_m', position_tolerance_m),
    ('compatibility_tolerance', compatibility_tolerance),
    ('orientation_tolerance', orientation_tolerance),
  ):
    if not isfinite(float(value)) or value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####
  position_tolerance = float(position_tolerance_m)
  compatibility_tolerance_value = float(compatibility_tolerance)
  orientation_tolerance_value = float(orientation_tolerance)
  try:
    orientation = classify_rotational_characteristic_front(
      shock,
      angle_tolerance_rad=orientation_tolerance_value,
    )
  except ValueError as error:
    return _field_result(
      MocRotationalCharacteristicFieldStatus.INVALID_INPUT,
      initial_front=shock,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message=str(error),
      companion_front=companion,
      initial_boundary_kind='shock-and-companion',
    )
  ####
  if orientation is not MocRotationalCharacteristicOrientation.MIXED_CHARACTERISTIC:
    return _field_result(
      MocRotationalCharacteristicFieldStatus.CHARACTERISTIC_ORIENTATION_FAILURE,
      initial_front=shock,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message='companion strip requires a consistently mixed-characteristic shock front',
      companion_front=companion,
      initial_front_orientation=orientation,
      initial_boundary_kind='shock-and-companion',
    )
  ####
  gamma = shock[0].gamma
  if any(
    abs(state.gamma - gamma) > compatibility_tolerance_value
    for state in (*shock, *companion)
  ):
    return _field_result(
      MocRotationalCharacteristicFieldStatus.INVALID_INPUT,
      initial_front=shock,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message='shock and companion states must use one gamma',
      companion_front=companion,
      initial_front_orientation=orientation,
      initial_boundary_kind='shock-and-companion',
    )
  ####
  if any(
    shock[index + 1].x_m <= shock[index].x_m + position_tolerance
    or companion[index + 1].x_m <= companion[index].x_m + position_tolerance
    for index in range(len(shock) - 1)
  ):
    return _field_result(
      MocRotationalCharacteristicFieldStatus.INVALID_INPUT,
      initial_front=shock,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message='shock and companion fronts must advance strictly in x',
      companion_front=companion,
      initial_front_orientation=orientation,
      initial_boundary_kind='shock-and-companion',
    )
  ####
  if any(
    abs(shock[index].x_m - companion[index].x_m) > position_tolerance
    for index in range(len(shock))
  ):
    return _field_result(
      MocRotationalCharacteristicFieldStatus.INVALID_INPUT,
      initial_front=shock,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message='shock and companion samples must be exactly aligned in x',
      companion_front=companion,
      initial_front_orientation=orientation,
      initial_boundary_kind='shock-and-companion',
    )
  ####

  for index, (shock_state, companion_state) in enumerate(
    zip(shock, companion, strict=True)
  ):
    tangent_x, tangent_y = _front_tangent(shock, index)
    offset_x = companion_state.x_m - shock_state.x_m
    offset_y = companion_state.y_m - shock_state.y_m
    shock_side = tangent_x * offset_y - tangent_y * offset_x
    if shock_side <= position_tolerance:
      return _field_result(
        MocRotationalCharacteristicFieldStatus.CHARACTERISTIC_ORIENTATION_FAILURE,
        initial_front=shock,
        fronts=(),
        nodes=(),
        cells=(),
        minimum_forward_margin_m=None,
        message=f'companion sample {index} is not on the declared downstream side of the shock',
        companion_front=companion,
        initial_front_orientation=orientation,
        initial_boundary_kind='shock-and-companion',
      )
    ####
    normal_left = (-tangent_y, tangent_x)
    shock_plus_angle = shock_state.theta_rad + shock_state.mu_rad
    shock_plus_direction = (cos(shock_plus_angle), sin(shock_plus_angle))
    shock_plus_into_strip = (
      shock_plus_direction[0] * normal_left[0]
      + shock_plus_direction[1] * normal_left[1]
    )
    companion_tangent_x, companion_tangent_y = _front_tangent(companion, index)
    normal_right = (companion_tangent_y, -companion_tangent_x)
    companion_minus_angle = companion_state.theta_rad - companion_state.mu_rad
    companion_minus_direction = (
      cos(companion_minus_angle),
      sin(companion_minus_angle),
    )
    companion_minus_into_strip = (
      companion_minus_direction[0] * normal_right[0]
      + companion_minus_direction[1] * normal_right[1]
    )
    if min(shock_plus_into_strip, companion_minus_into_strip) <= orientation_tolerance_value:
      return _field_result(
        MocRotationalCharacteristicFieldStatus.CHARACTERISTIC_ORIENTATION_FAILURE,
        initial_front=shock,
        fronts=(),
        nodes=(),
        cells=(),
        minimum_forward_margin_m=None,
        message=(
          f'sample {index} does not provide shock C+ and companion C- '
          'characteristics directed into the intervening strip'
        ),
        companion_front=companion,
        initial_front_orientation=orientation,
        initial_boundary_kind='shock-and-companion',
      )
    ####
  ####

  nodes: list[MocRotationalCharacteristicNode] = []
  interior: list[MocRotationalCharacteristicState] = []
  forward_margins: list[float] = []
  for index, (shock_state, companion_state) in enumerate(
    zip(shock, companion, strict=True)
  ):
    result = rotational_interior_characteristic_point(
      shock_state,
      companion_state,
      position_tolerance_m=position_tolerance,
      compatibility_tolerance=compatibility_tolerance_value,
    )
    if not result.converged or result.state is None or result.point_m is None:
      return _field_result(
        MocRotationalCharacteristicFieldStatus.ENTROPY_FAILURE,
        initial_front=shock,
        fronts=(shock, tuple(interior)),
        nodes=tuple(nodes),
        cells=(),
        minimum_forward_margin_m=min(forward_margins, default=None),
        message=f'companion characteristic node {index} failed: {result.message}',
        companion_front=companion,
        initial_front_orientation=orientation,
        initial_boundary_kind='shock-and-companion',
      )
    ####
    point = result.point_m
    shock_tangent = _front_tangent(shock, index)
    shock_side = shock_tangent[0] * (point[1] - shock_state.y_m) - shock_tangent[1] * (point[0] - shock_state.x_m)
    companion_tangent = _front_tangent(companion, index)
    companion_side = companion_tangent[0] * (point[1] - companion_state.y_m) - companion_tangent[1] * (point[0] - companion_state.x_m)
    if shock_side < -position_tolerance or companion_side > position_tolerance:
      return _field_result(
        MocRotationalCharacteristicFieldStatus.GEOMETRY_FAILURE,
        initial_front=shock,
        fronts=(shock, tuple(interior)),
        nodes=tuple(nodes),
        cells=(),
        minimum_forward_margin_m=min(forward_margins, default=None),
        message=f'companion characteristic node {index} lies outside the shock/companion strip',
        companion_front=companion,
        initial_front_orientation=orientation,
        initial_boundary_kind='shock-and-companion',
      )
    ####
    margin = point[0] - max(shock_state.x_m, companion_state.x_m)
    if margin <= position_tolerance:
      return _field_result(
        MocRotationalCharacteristicFieldStatus.GEOMETRY_FAILURE,
        initial_front=shock,
        fronts=(shock, tuple(interior)),
        nodes=tuple(nodes),
        cells=(),
        minimum_forward_margin_m=min(forward_margins, default=None),
        message=f'companion characteristic node {index} has no forward margin',
        companion_front=companion,
        initial_front_orientation=orientation,
        initial_boundary_kind='shock-and-companion',
      )
    ####
    forward_margins.append(margin)
    interior.append(result.state)
    nodes.append(
      MocRotationalCharacteristicNode(
        layer_index=0,
        interval_index=index,
        point_result=result,
      )
    )
  ####
  if any(
    interior[index + 1].y_m >= interior[index].y_m - position_tolerance
    for index in range(len(interior) - 1)
  ):
    return _field_result(
      MocRotationalCharacteristicFieldStatus.GEOMETRY_FAILURE,
      initial_front=shock,
      fronts=(shock, tuple(interior)),
      nodes=tuple(nodes),
      cells=(),
      minimum_forward_margin_m=min(forward_margins, default=None),
      message='companion characteristic nodes do not preserve front ordering',
      companion_front=companion,
      initial_front_orientation=orientation,
      initial_boundary_kind='shock-and-companion',
    )
  ####
  cells: list[MocCharacteristicCell] = []
  try:
    for index in range(len(interior) - 1):
      cells.append(
        MocCharacteristicCell(
          cell_index=index,
          cell_kind='rotational-shock-companion-characteristic-strip',
          vertices_xr_m=(
            (shock[index].x_m, shock[index].y_m),
            (shock[index + 1].x_m, shock[index + 1].y_m),
            (interior[index + 1].x_m, interior[index + 1].y_m),
            (interior[index].x_m, interior[index].y_m),
          ),
          centerline_indices=(0,),
          boundary_indices=(index, index + 1),
        )
      )
    ####
  except ValueError as error:
    return _field_result(
      MocRotationalCharacteristicFieldStatus.GEOMETRY_FAILURE,
      initial_front=shock,
      fronts=(shock, tuple(interior)),
      nodes=tuple(nodes),
      cells=tuple(cells),
      minimum_forward_margin_m=min(forward_margins, default=None),
      message=f'companion strip cell geometry failed: {error}',
      companion_front=companion,
      initial_front_orientation=orientation,
      initial_boundary_kind='shock-and-companion',
    )
  ####
  cell_tuple = tuple(cells)
  topology = validate_moc_mesh(cell_tuple)
  result = _field_result(
    MocRotationalCharacteristicFieldStatus.CONVERGED_OPEN,
    initial_front=shock,
    fronts=(shock, tuple(interior)),
    nodes=tuple(nodes),
    cells=cell_tuple,
    minimum_forward_margin_m=min(forward_margins, default=None),
    message=(
      'entropy-aware shock C+/companion C- data formed an open one-layer '
      'strip; global physical closure remains unevaluated'
    ),
    companion_front=companion,
    initial_front_orientation=orientation,
    initial_boundary_kind='shock-and-companion',
  )
  if not topology.connected or topology.nonmanifold_edge_count or not topology.forms_closed_zone:
    return _field_result(
      MocRotationalCharacteristicFieldStatus.TOPOLOGY_FAILURE,
      initial_front=shock,
      fronts=(shock, tuple(interior)),
      nodes=tuple(nodes),
      cells=cell_tuple,
      minimum_forward_margin_m=min(forward_margins, default=None),
      message=f'rotational companion strip topology failed: {topology.message}',
      companion_front=companion,
      initial_front_orientation=orientation,
      initial_boundary_kind='shock-and-companion',
    )
  ####
  return result
####


def march_rotational_characteristic_layers(
    initial_front: Sequence[MocRotationalCharacteristicState],
    *,
    position_tolerance_m: float = 1.0e-10,
    compatibility_tolerance: float = 1.0e-10,
) -> MocRotationalCharacteristicFieldResult:
  """March shock-seeded C+/C- layers into an open triangular field strip.

  The initial front is ordered from the outer boundary toward the symmetry
  line. Each new front is formed from C+ of the later source and C- of the
  earlier source. The terminal point remains open; no centerline or ambient
  closure is inferred by this marcher.
  """

  front = tuple(initial_front)
  if len(front) < 3 or any(
    not isinstance(state, MocRotationalCharacteristicState) for state in front
  ):
    return _field_result(
      MocRotationalCharacteristicFieldStatus.INVALID_INPUT,
      initial_front=front,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message='rotational layer march requires at least three typed source states',
    )
  ####
  if not isfinite(position_tolerance_m) or position_tolerance_m <= 0.0:
    raise ValueError('position_tolerance_m must be finite and positive')
  ####
  if not isfinite(compatibility_tolerance) or compatibility_tolerance <= 0.0:
    raise ValueError('compatibility_tolerance must be finite and positive')
  ####
  gamma = front[0].gamma
  if any(abs(state.gamma - gamma) > compatibility_tolerance for state in front):
    return _field_result(
      MocRotationalCharacteristicFieldStatus.INVALID_INPUT,
      initial_front=front,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message='all rotational source states must use the same gamma',
    )
  ####
  if any(
    front[index].y_m <= front[index + 1].y_m + position_tolerance_m
    for index in range(len(front) - 1)
  ):
    return _field_result(
      MocRotationalCharacteristicFieldStatus.INVALID_INPUT,
      initial_front=front,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message='initial front must be strictly ordered toward the symmetry line',
    )
  ####
  if abs(front[-1].y_m) > position_tolerance_m or abs(front[-1].theta_rad) > compatibility_tolerance:
    return _field_result(
      MocRotationalCharacteristicFieldStatus.INVALID_INPUT,
      initial_front=front,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message='initial front must end on the symmetric centerline with theta=0',
    )
  ####

  orientation = classify_rotational_characteristic_front(front)
  if orientation is MocRotationalCharacteristicOrientation.MIXED_CHARACTERISTIC:
    return _field_result(
      MocRotationalCharacteristicFieldStatus.COMPANION_BOUNDARY_REQUIRED,
      initial_front=front,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message=(
        'shock front lies inside the downstream Mach cone; one family enters '
        'from the companion boundary, so shock-only two-family marching is invalid'
      ),
      initial_front_orientation=orientation,
    )
  ####
  if orientation in (
    MocRotationalCharacteristicOrientation.CHARACTERISTIC_DEGENERATE,
    MocRotationalCharacteristicOrientation.ORIENTATION_CROSSING,
  ):
    return _field_result(
      MocRotationalCharacteristicFieldStatus.CHARACTERISTIC_ORIENTATION_FAILURE,
      initial_front=front,
      fronts=(),
      nodes=(),
      cells=(),
      minimum_forward_margin_m=None,
      message=f'shock-only characteristic march rejects front orientation {orientation.value}',
      initial_front_orientation=orientation,
    )
  ####

  fronts: list[tuple[MocRotationalCharacteristicState, ...]] = [front]
  nodes: list[MocRotationalCharacteristicNode] = []
  cells: list[MocCharacteristicCell] = []
  forward_margins: list[float] = []
  layer_index = 0
  while len(fronts[-1]) > 1:
    current_front = fronts[-1]
    next_front: list[MocRotationalCharacteristicState] = []
    for interval_index in range(len(current_front) - 1):
      point_result = rotational_interior_characteristic_point(
        current_front[interval_index + 1],
        current_front[interval_index],
        position_tolerance_m=position_tolerance_m,
        compatibility_tolerance=compatibility_tolerance,
      )
      if not point_result.converged or point_result.state is None or point_result.point_m is None:
        status = (
          MocRotationalCharacteristicFieldStatus.GEOMETRY_FAILURE
          if point_result.status is MocRotationalCharacteristicStatus.GEOMETRY_FAILURE
          else MocRotationalCharacteristicFieldStatus.ENTROPY_FAILURE
        )
        return _field_result(
          status,
          initial_front=front,
          fronts=tuple(fronts),
          nodes=tuple(nodes),
          cells=tuple(cells),
          minimum_forward_margin_m=min(forward_margins, default=None),
          message=(
            f'rotational characteristic layer {layer_index}, interval '
            f'{interval_index} failed: {point_result.message}'
          ),
        )
      ####
      point = point_result.point_m
      if point[1] < -position_tolerance_m:
        return _field_result(
          MocRotationalCharacteristicFieldStatus.GEOMETRY_FAILURE,
          initial_front=front,
          fronts=tuple(fronts),
          nodes=tuple(nodes),
          cells=tuple(cells),
          minimum_forward_margin_m=min(forward_margins, default=None),
          message=(
            f'rotational characteristic layer {layer_index}, interval '
            f'{interval_index} crossed below the symmetry line'
          ),
        )
      ####
      margin = point[0] - max(
        current_front[interval_index].x_m,
        current_front[interval_index + 1].x_m,
      )
      if margin <= position_tolerance_m:
        return _field_result(
          MocRotationalCharacteristicFieldStatus.GEOMETRY_FAILURE,
          initial_front=front,
          fronts=tuple(fronts),
          nodes=tuple(nodes),
          cells=tuple(cells),
          minimum_forward_margin_m=min(forward_margins, default=None),
          message=(
            f'rotational characteristic layer {layer_index}, interval '
            f'{interval_index} has no forward axial margin'
          ),
        )
      ####
      forward_margins.append(margin)
      next_front.append(point_result.state)
      nodes.append(
        MocRotationalCharacteristicNode(
          layer_index=layer_index,
          interval_index=interval_index,
          point_result=point_result,
        )
      )
    ####
    if any(
      next_front[index].y_m <= next_front[index + 1].y_m + position_tolerance_m
      for index in range(len(next_front) - 1)
    ):
      return _field_result(
        MocRotationalCharacteristicFieldStatus.GEOMETRY_FAILURE,
        initial_front=front,
        fronts=tuple(fronts),
        nodes=tuple(nodes),
        cells=tuple(cells),
        minimum_forward_margin_m=min(forward_margins, default=None),
        message=f'rotational characteristic layer {layer_index} changed front ordering',
      )
    ####
    try:
      for interval_index in range(len(next_front) - 1):
        cells.append(
          MocCharacteristicCell(
            cell_index=len(cells),
            cell_kind=f'rotational-characteristic-layer-{layer_index}',
            vertices_xr_m=(
              (current_front[interval_index].x_m, current_front[interval_index].y_m),
              (current_front[interval_index + 1].x_m, current_front[interval_index + 1].y_m),
              (next_front[interval_index + 1].x_m, next_front[interval_index + 1].y_m),
              (next_front[interval_index].x_m, next_front[interval_index].y_m),
            ),
            centerline_indices=(layer_index,),
            boundary_indices=(interval_index, interval_index + 1),
          )
        )
      ####
      cells.append(
        MocCharacteristicCell(
          cell_index=len(cells),
          cell_kind=f'rotational-characteristic-terminal-{layer_index}',
          vertices_xr_m=(
            (current_front[-2].x_m, current_front[-2].y_m),
            (current_front[-1].x_m, current_front[-1].y_m),
            (next_front[-1].x_m, next_front[-1].y_m),
          ),
          centerline_indices=(layer_index,),
          boundary_indices=(len(next_front) - 1, len(next_front)),
        )
      )
    except ValueError as error:
      return _field_result(
        MocRotationalCharacteristicFieldStatus.GEOMETRY_FAILURE,
        initial_front=front,
        fronts=tuple(fronts),
        nodes=tuple(nodes),
        cells=tuple(cells),
        minimum_forward_margin_m=min(forward_margins, default=None),
        message=f'rotational characteristic cell geometry failed: {error}',
      )
    ####
    fronts.append(tuple(next_front))
    layer_index += 1
  ####

  result = _field_result(
    MocRotationalCharacteristicFieldStatus.CONVERGED_OPEN,
    initial_front=front,
    fronts=tuple(fronts),
    nodes=tuple(nodes),
    cells=tuple(cells),
    minimum_forward_margin_m=min(forward_margins, default=None),
    message=(
      'shock-seeded rotational characteristic layers converged as an open '
      'field strip; physical closure is not evaluated'
    ),
      initial_front_orientation=orientation,
  )
  if not result.topology.connected or result.topology.nonmanifold_edge_count:
    return _field_result(
      MocRotationalCharacteristicFieldStatus.TOPOLOGY_FAILURE,
      initial_front=front,
      fronts=tuple(fronts),
      nodes=tuple(nodes),
      cells=tuple(cells),
      minimum_forward_margin_m=min(forward_margins, default=None),
      message=f'rotational characteristic strip topology failed: {result.topology.message}',
      initial_front_orientation=orientation,
    )
  ####
  return result
####
