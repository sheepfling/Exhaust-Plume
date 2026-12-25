"""Source-indexed cross-pair geometry audit for a reflected planar MOC field.

The audit reflects each retained pressure-boundary C- source to the
centerline, pairs those C+ sources with every retained boundary C- source, and
records supported nodes, valid cell topology, and same-family chord crossings.
The chords are finite-mesh diagnostics; they are not integrated physical
characteristics, shock fits, or closed plume fields.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import atan2, hypot, isfinite, pi
from numbers import Real

import numpy as np

from exhaust_plume.geometry.polygons import validate_polygon
from exhaust_plume.models.moc.boundary import MocReflectedBoundaryResult
from exhaust_plume.models.moc.primitives import (
  CharacteristicFamily,
  CharacteristicState,
  centerline_characteristic_point,
  interior_characteristic_point,
  inverse_prandtl_meyer_angle_rad,
)

__all__ = (
  'MOC_REFLECTED_CROSS_PAIR_LATTICE_OPERATOR_ID',
  'MocReflectedCrossPairLatticeStatus',
  'MocReflectedCrossPairNode',
  'MocReflectedCrossPairIntersection',
  'MocReflectedCrossPairLatticeAudit',
  'audit_reflected_cross_pair_lattice',
)

MOC_REFLECTED_CROSS_PAIR_LATTICE_OPERATOR_ID = (
  'op.moc.reflected-source-cross-pair-lattice-audit-v1'
)


class MocReflectedCrossPairLatticeStatus(str, Enum):
  """Whether the source-pair lattice audit could be completed."""

  AUDITED = 'reflected-cross-pair-lattice-audited'
  BOUNDARY_NOT_CONVERGED = 'reflected-cross-pair-boundary-not-converged'
  INVALID_BOUNDARY = 'invalid-reflected-cross-pair-boundary'
  CENTERLINE_REFLECTION_FAILURE = 'cross-pair-centerline-reflection-failure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedCrossPairNode:
  """One supported intersection, bound to both source indices."""

  centerline_source_index: int
  boundary_source_index: int
  point_m: tuple[float, float]
  state: CharacteristicState
  plus_invariant_residual_rad: float
  minus_invariant_residual_rad: float

  def __post_init__(self) -> None:
    for name in ('centerline_source_index', 'boundary_source_index'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if not isinstance(self.state, CharacteristicState):
      raise TypeError('state must be a CharacteristicState')
    ####
    if len(self.point_m) != 2 or any(
      isinstance(value, bool)
      or not isinstance(value, Real)
      or not isfinite(float(value))
      for value in self.point_m
    ):
      raise ValueError('point_m must contain two finite real coordinates')
    ####
    point = (float(self.point_m[0]), float(self.point_m[1]))
    if hypot(point[0] - self.state.x_m, point[1] - self.state.y_m) > 1.0e-10:
      raise ValueError('node coordinates must match the retained state')
    ####
    object.__setattr__(self, 'point_m', point)
    for name in ('plus_invariant_residual_rad', 'minus_invariant_residual_rad'):
      value = getattr(self, name)
      if (
        isinstance(value, bool)
        or not isinstance(value, Real)
        or not isfinite(float(value))
      ):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, float(value))
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedCrossPairIntersection:
  """A chord crossing with its containing lattice-cell topology recorded."""

  family: CharacteristicFamily
  family_source_indices: tuple[int, int]
  opposite_family_segment_indices: tuple[int, int]
  cell_source_indices: tuple[int, int]
  point_m: tuple[float, float]
  segment_fractions: tuple[float, float]
  one_sided_states: tuple[CharacteristicState, CharacteristicState]
  family_invariant_jump_rad: float
  flow_angle_jump_rad: float
  mach_jump: float
  first_chord_tangent_residual_rad: float
  second_chord_tangent_residual_rad: float
  transversality: float
  cell_topology_valid: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.family, CharacteristicFamily):
      raise TypeError('family must be a CharacteristicFamily')
    ####
    for name in ('family_source_indices', 'opposite_family_segment_indices'):
      indices = tuple(getattr(self, name))
      if (
        len(indices) != 2
        or any(isinstance(index, bool) or not isinstance(index, int) or index < 0 for index in indices)
        or indices[1] != indices[0] + 1
      ):
        raise ValueError(f'{name} must identify an adjacent source pair')
      ####
      object.__setattr__(self, name, indices)
    ####
    cell_indices = tuple(self.cell_source_indices)
    if (
      len(cell_indices) != 2
      or any(isinstance(index, bool) or not isinstance(index, int) or index < 0 for index in cell_indices)
    ):
      raise ValueError('cell_source_indices must contain two nonnegative indices')
    ####
    object.__setattr__(self, 'cell_source_indices', cell_indices)
    if len(self.point_m) != 2 or any(
      isinstance(value, bool)
      or not isinstance(value, Real)
      or not isfinite(float(value))
      for value in self.point_m
    ):
      raise ValueError('point_m must contain two finite real coordinates')
    ####
    point = (float(self.point_m[0]), float(self.point_m[1]))
    object.__setattr__(self, 'point_m', point)
    fractions = tuple(float(value) for value in self.segment_fractions)
    if len(fractions) != 2 or any(
      not isfinite(value) or not 0.0 <= value <= 1.0 for value in fractions
    ):
      raise ValueError('segment_fractions must contain values in [0, 1]')
    ####
    object.__setattr__(self, 'segment_fractions', fractions)
    states = tuple(self.one_sided_states)
    if len(states) != 2 or any(not isinstance(state, CharacteristicState) for state in states):
      raise TypeError('one_sided_states must contain two CharacteristicState values')
    ####
    if any(hypot(state.x_m - point[0], state.y_m - point[1]) > 1.0e-9 for state in states):
      raise ValueError('one-sided states must be located at the crossing point')
    ####
    object.__setattr__(self, 'one_sided_states', states)
    for name in (
      'family_invariant_jump_rad',
      'flow_angle_jump_rad',
      'mach_jump',
      'first_chord_tangent_residual_rad',
      'second_chord_tangent_residual_rad',
      'transversality',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(float(value)):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, float(value))
    ####
    if self.family_invariant_jump_rad < 0.0:
      raise ValueError('family_invariant_jump_rad must be nonnegative')
    ####
    if not 0.0 <= self.transversality <= 1.0:
      raise ValueError('transversality must be in [0, 1]')
    ####
    if not isinstance(self.cell_topology_valid, bool):
      raise TypeError('cell_topology_valid must be a bool')
    ####
  ####

  @property
  def absolute_flow_angle_jump_rad(self) -> float:
    return abs(self.flow_angle_jump_rad)
  ####

  @property
  def absolute_mach_jump(self) -> float:
    return abs(self.mach_jump)
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'family': self.family.value,
      'family_source_indices': list(self.family_source_indices),
      'opposite_family_segment_indices': list(self.opposite_family_segment_indices),
      'cell_source_indices': list(self.cell_source_indices),
      'point_m': list(self.point_m),
      'segment_fractions': list(self.segment_fractions),
      'one_sided_states': [
        {
          'theta_rad': state.theta_rad,
          'mach': state.mach,
          'k_plus_rad': state.k_plus,
          'k_minus_rad': state.k_minus,
        }
        for state in self.one_sided_states
      ],
      'family_invariant_jump_rad': self.family_invariant_jump_rad,
      'flow_angle_jump_rad': self.flow_angle_jump_rad,
      'mach_jump': self.mach_jump,
      'first_chord_tangent_residual_rad': self.first_chord_tangent_residual_rad,
      'second_chord_tangent_residual_rad': self.second_chord_tangent_residual_rad,
      'transversality': self.transversality,
      'cell_topology_valid': self.cell_topology_valid,
      'geometry_kind': 'piecewise-linear-source-pair-characteristic-chords',
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedCrossPairLatticeAudit:
  """Sparse source support and topology-labeled same-family chord crossings."""

  status: MocReflectedCrossPairLatticeStatus
  sample_count: int
  tested_pair_count: int
  nodes: tuple[MocReflectedCrossPairNode, ...]
  candidate_cell_count: int
  valid_cell_count: int
  invalid_cell_indices: tuple[tuple[int, int, str], ...]
  node_component_count: int
  cell_component_count: int
  orphan_node_count: int
  intersections: tuple[MocReflectedCrossPairIntersection, ...]
  maximum_absolute_plus_invariant_residual_rad: float | None
  maximum_absolute_minus_invariant_residual_rad: float | None
  position_tolerance_m: float
  invariant_tolerance_rad: float
  failed_centerline_source_index: int | None
  message: str

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocReflectedCrossPairLatticeStatus):
      raise TypeError('status must be a MocReflectedCrossPairLatticeStatus')
    ####
    for name in (
      'sample_count',
      'tested_pair_count',
      'candidate_cell_count',
      'valid_cell_count',
      'node_component_count',
      'cell_component_count',
      'orphan_node_count',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if self.valid_cell_count > self.candidate_cell_count:
      raise ValueError('valid_cell_count cannot exceed candidate_cell_count')
    ####
    nodes = tuple(self.nodes)
    if any(not isinstance(node, MocReflectedCrossPairNode) for node in nodes):
      raise TypeError('nodes must contain MocReflectedCrossPairNode values')
    ####
    if len({(node.centerline_source_index, node.boundary_source_index) for node in nodes}) != len(nodes):
      raise ValueError('source-pair nodes must have unique source indices')
    ####
    object.__setattr__(self, 'nodes', nodes)
    invalid_cells = tuple(
      (int(i), int(j), str(status)) for i, j, status in self.invalid_cell_indices
    )
    if any(i < 0 or j < 0 or not status for i, j, status in invalid_cells):
      raise ValueError('invalid_cell_indices must contain nonnegative indices and statuses')
    ####
    object.__setattr__(self, 'invalid_cell_indices', invalid_cells)
    intersections = tuple(self.intersections)
    if any(not isinstance(value, MocReflectedCrossPairIntersection) for value in intersections):
      raise TypeError('intersections must contain typed cross-pair crossings')
    ####
    invalid_cell_keys = {(i, j) for i, j, _ in invalid_cells}
    for event in intersections:
      cell_key = event.cell_source_indices
      if cell_key[0] >= self.sample_count - 1 or cell_key[1] >= self.sample_count - 1:
        raise ValueError('crossing cell indices must lie within the audited lattice')
      ####
      if event.cell_topology_valid != (cell_key not in invalid_cell_keys):
        raise ValueError('crossing topology status must match its lattice cell')
      ####
    ####
    object.__setattr__(self, 'intersections', intersections)
    for name in (
      'position_tolerance_m',
      'invariant_tolerance_rad',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(float(value)) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, float(value))
    ####
    for name in (
      'maximum_absolute_plus_invariant_residual_rad',
      'maximum_absolute_minus_invariant_residual_rad',
    ):
      value = getattr(self, name)
      if value is not None and (
        isinstance(value, bool)
        or not isinstance(value, Real)
        or not isfinite(float(value))
        or value < 0.0
      ):
        raise ValueError(f'{name} must be finite and nonnegative when supplied')
      ####
      if value is not None:
        object.__setattr__(self, name, float(value))
      ####
    ####
    if self.status is MocReflectedCrossPairLatticeStatus.AUDITED:
      if self.sample_count < 2 or self.tested_pair_count != self.sample_count**2:
        raise ValueError('an audited lattice must test every source pair')
      ####
      if self.failed_centerline_source_index is not None:
        raise ValueError('an audited lattice cannot retain a failed reflection index')
      ####
    ####
    if self.status is MocReflectedCrossPairLatticeStatus.CENTERLINE_REFLECTION_FAILURE:
      if self.failed_centerline_source_index is None:
        raise ValueError('reflection failure must identify its source index')
      ####
    ####
    if not isinstance(self.message, str):
      raise TypeError('message must be a string')
    ####
  ####

  @property
  def unsupported_pair_count(self) -> int:
    return self.tested_pair_count - len(self.nodes)
  ####

  @property
  def same_family_crossing_count(self) -> int:
    return len(self.intersections)
  ####

  @property
  def topology_valid_crossing_count(self) -> int:
    return sum(event.cell_topology_valid for event in self.intersections)
  ####

  @property
  def topology_invalid_crossing_count(self) -> int:
    return self.same_family_crossing_count - self.topology_valid_crossing_count
  ####

  @property
  def characteristic_curve_geometry_verified(self) -> bool:
    """Chord intersections do not independently integrate curved traces."""

    return False
  ####

  @property
  def shock_fit_equation_verified(self) -> bool:
    return False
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
      'operator_id': MOC_REFLECTED_CROSS_PAIR_LATTICE_OPERATOR_ID,
      'status': self.status.value,
      'sample_count': self.sample_count,
      'tested_pair_count': self.tested_pair_count,
      'valid_node_pair_count': len(self.nodes),
      'unsupported_pair_count': self.unsupported_pair_count,
      'candidate_cell_count': self.candidate_cell_count,
      'valid_cell_count': self.valid_cell_count,
      'invalid_cell_count': len(self.invalid_cell_indices),
      'invalid_cell_indices': [
        {'centerline_source_index': i, 'boundary_source_index': j, 'status': status}
        for i, j, status in self.invalid_cell_indices
      ],
      'node_component_count': self.node_component_count,
      'cell_component_count': self.cell_component_count,
      'orphan_node_count': self.orphan_node_count,
      'same_family_crossing_count': self.same_family_crossing_count,
      'topology_valid_crossing_count': self.topology_valid_crossing_count,
      'topology_invalid_crossing_count': self.topology_invalid_crossing_count,
      'intersections': [event.as_report() for event in self.intersections],
      'maximum_absolute_plus_invariant_residual_rad': (
        self.maximum_absolute_plus_invariant_residual_rad
      ),
      'maximum_absolute_minus_invariant_residual_rad': (
        self.maximum_absolute_minus_invariant_residual_rad
      ),
      'position_tolerance_m': self.position_tolerance_m,
      'invariant_tolerance_rad': self.invariant_tolerance_rad,
      'checks': {
        'characteristic_curve_geometry_verified': False,
        'shock_fit_equation_verified': False,
        'physical_closure_verified': False,
        'production_claim_allowed': False,
      },
      'message': self.message,
    }
  ####
####


def _cross(first: tuple[float, float], second: tuple[float, float]) -> float:
  return first[0] * second[1] - first[1] * second[0]
####


def _segment_crossing(
    first_start: tuple[float, float],
    first_end: tuple[float, float],
    second_start: tuple[float, float],
    second_end: tuple[float, float],
    *,
    position_tolerance_m: float,
) -> tuple[float, float, tuple[float, float], float] | None:
  first_direction = (
    first_end[0] - first_start[0],
    first_end[1] - first_start[1],
  )
  second_direction = (
    second_end[0] - second_start[0],
    second_end[1] - second_start[1],
  )
  first_length = hypot(*first_direction)
  second_length = hypot(*second_direction)
  if min(first_length, second_length) <= position_tolerance_m:
    return None
  ####
  denominator = _cross(first_direction, second_direction)
  if abs(denominator) <= position_tolerance_m * max(first_length, second_length):
    return None
  ####
  offset = (
    second_start[0] - first_start[0],
    second_start[1] - first_start[1],
  )
  first_fraction = _cross(offset, second_direction) / denominator
  second_fraction = _cross(offset, first_direction) / denominator
  first_tolerance = position_tolerance_m / first_length
  second_tolerance = position_tolerance_m / second_length
  if not (
    -first_tolerance <= first_fraction <= 1.0 + first_tolerance
    and -second_tolerance <= second_fraction <= 1.0 + second_tolerance
  ):
    return None
  ####
  first_fraction = min(1.0, max(0.0, first_fraction))
  second_fraction = min(1.0, max(0.0, second_fraction))
  first_point = (
    first_start[0] + first_fraction * first_direction[0],
    first_start[1] + first_fraction * first_direction[1],
  )
  second_point = (
    second_start[0] + second_fraction * second_direction[0],
    second_start[1] + second_fraction * second_direction[1],
  )
  point = (
    0.5 * (first_point[0] + second_point[0]),
    0.5 * (first_point[1] + second_point[1]),
  )
  transversality = min(
    1.0,
    abs(denominator) / (first_length * second_length),
  )
  return first_fraction, second_fraction, point, transversality
####


def _state_on_chord(
    first: CharacteristicState,
    second: CharacteristicState,
    fraction: float,
    point: tuple[float, float],
) -> CharacteristicState | None:
  theta = first.theta_rad + fraction * (second.theta_rad - first.theta_rad)
  nu = first.nu_rad + fraction * (second.nu_rad - first.nu_rad)
  mach_result = inverse_prandtl_meyer_angle_rad(nu, first.gamma)
  if not mach_result.converged or mach_result.value is None:
    return None
  ####
  return CharacteristicState(
    x_m=point[0],
    y_m=point[1],
    theta_rad=theta,
    mach=mach_result.value,
    gamma=first.gamma,
  )
####


def _line_tangent_residual_rad(
    first: CharacteristicState,
    second: CharacteristicState,
    family: CharacteristicFamily,
) -> float:
  chord_angle = atan2(second.y_m - first.y_m, second.x_m - first.x_m)
  direction_sign = 1.0 if family is CharacteristicFamily.PLUS else -1.0
  expected_angle = 0.5 * (
    first.theta_rad + direction_sign * first.mu_rad
    + second.theta_rad + direction_sign * second.mu_rad
  )
  difference = chord_angle - expected_angle
  return abs((difference + 0.5 * pi) % pi - 0.5 * pi)
####


def _component_count(indices: set[tuple[int, int]]) -> int:
  unseen = set(indices)
  components = 0
  while unseen:
    components += 1
    seed = unseen.pop()
    stack = [seed]
    while stack:
      i, j = stack.pop()
      for neighbor in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)):
        if neighbor in unseen:
          unseen.remove(neighbor)
          stack.append(neighbor)
        ####
      ####
    ####
  ####
  return components
####


def _event(
    family: CharacteristicFamily,
    family_source_indices: tuple[int, int],
    opposite_family_segment_indices: tuple[int, int],
    cell_source_indices: tuple[int, int],
    first_start: MocReflectedCrossPairNode,
    first_end: MocReflectedCrossPairNode,
    second_start: MocReflectedCrossPairNode,
    second_end: MocReflectedCrossPairNode,
    *,
    position_tolerance_m: float,
    cell_topology_valid: bool,
) -> MocReflectedCrossPairIntersection | None:
  crossing = _segment_crossing(
    first_start.point_m,
    first_end.point_m,
    second_start.point_m,
    second_end.point_m,
    position_tolerance_m=position_tolerance_m,
  )
  if crossing is None:
    return None
  ####
  first_fraction, second_fraction, point, transversality = crossing
  first_state = _state_on_chord(
    first_start.state,
    first_end.state,
    first_fraction,
    point,
  )
  second_state = _state_on_chord(
    second_start.state,
    second_end.state,
    second_fraction,
    point,
  )
  if first_state is None or second_state is None:
    return None
  ####
  if family is CharacteristicFamily.PLUS:
    invariant_jump = abs(first_state.k_plus - second_state.k_plus)
  else:
    invariant_jump = abs(first_state.k_minus - second_state.k_minus)
  ####
  return MocReflectedCrossPairIntersection(
    family=family,
    family_source_indices=family_source_indices,
    opposite_family_segment_indices=opposite_family_segment_indices,
    cell_source_indices=cell_source_indices,
    point_m=point,
    segment_fractions=(first_fraction, second_fraction),
    one_sided_states=(first_state, second_state),
    family_invariant_jump_rad=invariant_jump,
    flow_angle_jump_rad=second_state.theta_rad - first_state.theta_rad,
    mach_jump=second_state.mach - first_state.mach,
    first_chord_tangent_residual_rad=_line_tangent_residual_rad(
      first_start.state,
      first_end.state,
      family,
    ),
    second_chord_tangent_residual_rad=_line_tangent_residual_rad(
      second_start.state,
      second_end.state,
      family,
    ),
    transversality=transversality,
    cell_topology_valid=cell_topology_valid,
  )
####


def _empty_audit(
    status: MocReflectedCrossPairLatticeStatus,
    *,
    sample_count: int,
    message: str,
    position_tolerance_m: float,
    invariant_tolerance_rad: float,
    failed_centerline_source_index: int | None = None,
) -> MocReflectedCrossPairLatticeAudit:
  return MocReflectedCrossPairLatticeAudit(
    status=status,
    sample_count=sample_count,
    tested_pair_count=0,
    nodes=(),
    candidate_cell_count=0,
    valid_cell_count=0,
    invalid_cell_indices=(),
    node_component_count=0,
    cell_component_count=0,
    orphan_node_count=0,
    intersections=(),
    maximum_absolute_plus_invariant_residual_rad=None,
    maximum_absolute_minus_invariant_residual_rad=None,
    position_tolerance_m=position_tolerance_m,
    invariant_tolerance_rad=invariant_tolerance_rad,
    failed_centerline_source_index=failed_centerline_source_index,
    message=message,
  )
####


def audit_reflected_cross_pair_lattice(
    boundary_result: MocReflectedBoundaryResult,
    *,
    position_tolerance_m: float = 1.0e-10,
    invariant_tolerance_rad: float = 1.0e-10,
    condition_limit: float = 1.0e10,
) -> MocReflectedCrossPairLatticeAudit:
  """Build a sparse reflected source-pair lattice and audit its topology.

  Each pressure-boundary source is reflected to the symmetry line to provide
  one C+ source. Every reflected source is then paired with every retained
  boundary C- source. The audit retains source-indexed states, valid and
  invalid quadrilateral cells, and crossings between adjacent same-family
  chords. It stops at the input boundary's support and does not extrapolate.
  """

  if not isinstance(boundary_result, MocReflectedBoundaryResult):
    raise TypeError('boundary_result must be a MocReflectedBoundaryResult')
  ####
  for name, value in (
    ('position_tolerance_m', position_tolerance_m),
    ('invariant_tolerance_rad', invariant_tolerance_rad),
    ('condition_limit', condition_limit),
  ):
    if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(float(value)):
      raise ValueError(f'{name} must be finite')
    ####
  ####
  position_tolerance = float(position_tolerance_m)
  invariant_tolerance = float(invariant_tolerance_rad)
  condition = float(condition_limit)
  if position_tolerance <= 0.0 or invariant_tolerance <= 0.0:
    raise ValueError('position and invariant tolerances must be positive')
  ####
  if condition <= 1.0:
    raise ValueError('condition_limit must exceed one')
  ####

  boundary_states = tuple(boundary_result.boundary_states)
  boundary_points = tuple(boundary_result.boundary_points_m)
  count = len(boundary_states)
  if not boundary_result.converged:
    return _empty_audit(
      MocReflectedCrossPairLatticeStatus.BOUNDARY_NOT_CONVERGED,
      sample_count=count,
      message=f'reflected boundary did not converge: {boundary_result.message}',
      position_tolerance_m=position_tolerance,
      invariant_tolerance_rad=invariant_tolerance,
    )
  ####
  if count < 2 or len(boundary_points) != count:
    return _empty_audit(
      MocReflectedCrossPairLatticeStatus.INVALID_BOUNDARY,
      sample_count=count,
      message='at least two aligned boundary states and points are required',
      position_tolerance_m=position_tolerance,
      invariant_tolerance_rad=invariant_tolerance,
    )
  ####
  for index, (state, point) in enumerate(zip(boundary_states, boundary_points, strict=True)):
    if (
      len(point) != 2
      or not all(isfinite(float(value)) for value in point)
      or hypot(state.x_m - float(point[0]), state.y_m - float(point[1]))
      > position_tolerance
    ):
      return _empty_audit(
        MocReflectedCrossPairLatticeStatus.INVALID_BOUNDARY,
        sample_count=count,
        message=f'boundary source {index} is not aligned with its retained point',
        position_tolerance_m=position_tolerance,
        invariant_tolerance_rad=invariant_tolerance,
      )
    ####
  ####

  centerline_sources: list[CharacteristicState] = []
  for index, source in enumerate(boundary_states):
    result = centerline_characteristic_point(
      source,
      CharacteristicFamily.MINUS,
      position_tolerance_m=position_tolerance,
      invariant_tolerance=invariant_tolerance,
      condition_limit=condition,
    )
    if not result.converged or result.state is None:
      return _empty_audit(
        MocReflectedCrossPairLatticeStatus.CENTERLINE_REFLECTION_FAILURE,
        sample_count=count,
        message=f'centerline reflection failed for boundary source {index}: {result.message}',
        position_tolerance_m=position_tolerance,
        invariant_tolerance_rad=invariant_tolerance,
        failed_centerline_source_index=index,
      )
    ####
    centerline_sources.append(result.state)
  ####

  node_by_key: dict[tuple[int, int], MocReflectedCrossPairNode] = {}
  tested_pair_count = count * count
  for centerline_index, plus_source in enumerate(centerline_sources):
    for boundary_index, minus_source in enumerate(boundary_states):
      result = interior_characteristic_point(
        plus_source,
        minus_source,
        position_tolerance_m=position_tolerance,
        invariant_tolerance=invariant_tolerance,
        condition_limit=condition,
      )
      if (
        not result.converged
        or result.point_m is None
        or result.state is None
        or result.invariant_residual_plus is None
        or result.invariant_residual_minus is None
        or max(
          abs(result.invariant_residual_plus),
          abs(result.invariant_residual_minus),
        )
        > invariant_tolerance
      ):
        continue
      ####
      node_by_key[(centerline_index, boundary_index)] = MocReflectedCrossPairNode(
        centerline_source_index=centerline_index,
        boundary_source_index=boundary_index,
        point_m=result.point_m,
        state=result.state,
        plus_invariant_residual_rad=result.invariant_residual_plus,
        minus_invariant_residual_rad=result.invariant_residual_minus,
      )
    ####
  ####

  candidate_cell_count = 0
  valid_cells: set[tuple[int, int]] = set()
  invalid_cells: list[tuple[int, int, str]] = []
  intersections: list[MocReflectedCrossPairIntersection] = []
  used_node_keys: set[tuple[int, int]] = set()
  for centerline_index in range(count - 1):
    for boundary_index in range(count - 1):
      keys = (
        (centerline_index, boundary_index),
        (centerline_index + 1, boundary_index),
        (centerline_index + 1, boundary_index + 1),
        (centerline_index, boundary_index + 1),
      )
      if not all(key in node_by_key for key in keys):
        continue
      ####
      candidate_cell_count += 1
      nodes = tuple(node_by_key[key] for key in keys)
      geometry = validate_polygon(
        np.asarray(tuple(node.point_m for node in nodes), dtype=float)
      )
      if geometry.is_valid:
        valid_cells.add((centerline_index, boundary_index))
        used_node_keys.update(keys)
      else:
        invalid_cells.append(
          (centerline_index, boundary_index, geometry.status.value)
        )
      ####

      a, b, c, d = nodes
      plus_event = _event(
        CharacteristicFamily.PLUS,
        (centerline_index, centerline_index + 1),
        (boundary_index, boundary_index + 1),
        (centerline_index, boundary_index),
        d,
        a,
        b,
        c,
        position_tolerance_m=position_tolerance,
        cell_topology_valid=geometry.is_valid,
      )
      if plus_event is not None:
        intersections.append(plus_event)
      ####
      minus_event = _event(
        CharacteristicFamily.MINUS,
        (boundary_index, boundary_index + 1),
        (centerline_index, centerline_index + 1),
        (centerline_index, boundary_index),
        a,
        b,
        c,
        d,
        position_tolerance_m=position_tolerance,
        cell_topology_valid=geometry.is_valid,
      )
      if minus_event is not None:
        intersections.append(minus_event)
      ####
    ####
  ####

  node_keys = set(node_by_key)
  maximum_plus = max(
    (abs(node.plus_invariant_residual_rad) for node in node_by_key.values()),
    default=None,
  )
  maximum_minus = max(
    (abs(node.minus_invariant_residual_rad) for node in node_by_key.values()),
    default=None,
  )
  return MocReflectedCrossPairLatticeAudit(
    status=MocReflectedCrossPairLatticeStatus.AUDITED,
    sample_count=count,
    tested_pair_count=tested_pair_count,
    nodes=tuple(node_by_key[key] for key in sorted(node_by_key)),
    candidate_cell_count=candidate_cell_count,
    valid_cell_count=len(valid_cells),
    invalid_cell_indices=tuple(invalid_cells),
    node_component_count=_component_count(node_keys),
    cell_component_count=_component_count(valid_cells),
    orphan_node_count=len(node_keys - used_node_keys),
    intersections=tuple(intersections),
    maximum_absolute_plus_invariant_residual_rad=maximum_plus,
    maximum_absolute_minus_invariant_residual_rad=maximum_minus,
    position_tolerance_m=position_tolerance,
    invariant_tolerance_rad=invariant_tolerance,
    failed_centerline_source_index=None,
    message=(
      'source-pair geometry audited to the retained open boundary; chord '
      'crossings and sparse cell topology do not verify integrated physical '
      'characteristics or a shock'
    ),
  )
####
