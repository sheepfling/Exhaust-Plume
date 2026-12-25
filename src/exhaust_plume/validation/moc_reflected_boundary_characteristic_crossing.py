"""State-carrying C- trace intersection audit for an open reflected MOC zone."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite
from numbers import Real

from exhaust_plume.models.moc.zone import (
  MocCharacteristicNode,
  MocReflectedCharacteristicZoneResult,
)

__all__ = (
  'MOC_REFLECTED_BOUNDARY_CHARACTERISTIC_CROSSING_OPERATOR_ID',
  'MocReflectedBoundaryCharacteristicCrossingAudit',
  'MocReflectedBoundaryCharacteristicCrossingStatus',
  'MocReflectedBoundaryCharacteristicIntersection',
  'audit_reflected_boundary_characteristic_crossings',
)

MOC_REFLECTED_BOUNDARY_CHARACTERISTIC_CROSSING_OPERATOR_ID = (
  'op.moc.reflected-boundary-state-carrying-c-minus-crossings-v1'
)


class MocReflectedBoundaryCharacteristicCrossingStatus(str, Enum):
  """Outcome of auditing neighboring state-carrying boundary traces."""

  NO_INTERSECTIONS_WITHIN_ZONE = 'no-state-carrying-trace-intersections-in-zone'
  INTERSECTIONS_FOUND = 'state-carrying-trace-intersections-found'
  INVALID_ZONE = 'invalid-reflected-characteristic-zone'
  INVALID_INPUT = 'invalid-reflected-boundary-crossing-input'
####


@dataclass(frozen=True, slots=True)
class MocReflectedBoundaryCharacteristicIntersection:
  """One intersection of adjacent piecewise-linear C- source traces."""

  boundary_source_indices: tuple[int, int]
  first_trace_segment_start_index: int
  second_trace_segment_start_index: int
  point_m: tuple[float, float]
  transversality: float

  def __post_init__(self) -> None:
    if (
      len(self.boundary_source_indices) != 2
      or any(
        isinstance(index, bool) or not isinstance(index, int) or index < 0
        for index in self.boundary_source_indices
      )
      or self.boundary_source_indices[1] != self.boundary_source_indices[0] + 1
    ):
      raise ValueError('boundary_source_indices must identify adjacent sources')
    ####
    for name in (
      'first_trace_segment_start_index',
      'second_trace_segment_start_index',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if len(self.point_m) != 2 or any(
      isinstance(value, bool)
      or not isinstance(value, Real)
      or not isfinite(float(value))
      for value in self.point_m
    ):
      raise ValueError('point_m must contain two finite real coordinates')
    ####
    if (
      isinstance(self.transversality, bool)
      or not isinstance(self.transversality, Real)
      or not isfinite(float(self.transversality))
      or not 0.0 <= self.transversality <= 1.0
    ):
      raise ValueError('transversality must be a finite real number in [0, 1]')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedBoundaryCharacteristicCrossingAudit:
  """Independent trace geometry and characteristic-invariant evidence.

  This checks only the piecewise-linear characteristic traces retained in the
  open MOC zone. A crossing outside that solved zone, a shock jump, and global
  physical closure are all outside the result's claim.
  """

  status: MocReflectedBoundaryCharacteristicCrossingStatus
  characteristic_trace_count: int
  tested_adjacent_trace_pair_count: int
  tested_segment_pair_count: int
  intersections: tuple[MocReflectedBoundaryCharacteristicIntersection, ...]
  maximum_absolute_k_plus_residual_rad: float | None
  maximum_absolute_k_minus_residual_rad: float | None
  position_tolerance_m: float
  invariant_tolerance_rad: float
  message: str

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocReflectedBoundaryCharacteristicCrossingStatus):
      raise TypeError('status must be a reflected-boundary crossing status')
    ####
    for name in (
      'characteristic_trace_count',
      'tested_adjacent_trace_pair_count',
      'tested_segment_pair_count',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if self.tested_adjacent_trace_pair_count != max(
      0, self.characteristic_trace_count - 1
    ) and self.status is not MocReflectedBoundaryCharacteristicCrossingStatus.INVALID_ZONE:
      raise ValueError('tested trace-pair count must cover every adjacent boundary source')
    ####
    intersections = tuple(self.intersections)
    if any(
      not isinstance(value, MocReflectedBoundaryCharacteristicIntersection)
      for value in intersections
    ):
      raise TypeError('intersections must contain typed trace intersections')
    ####
    object.__setattr__(self, 'intersections', intersections)
    for name in (
      'position_tolerance_m',
      'invariant_tolerance_rad',
    ):
      value = getattr(self, name)
      if (
        isinstance(value, bool)
        or not isinstance(value, Real)
        or not isfinite(float(value))
        or value <= 0.0
      ):
        raise ValueError(f'{name} must be a positive finite real number')
      ####
      object.__setattr__(self, name, float(value))
    ####
    for name in (
      'maximum_absolute_k_plus_residual_rad',
      'maximum_absolute_k_minus_residual_rad',
    ):
      value = getattr(self, name)
      if value is not None:
        if (
          isinstance(value, bool)
          or not isinstance(value, Real)
          or not isfinite(float(value))
          or value < 0.0
        ):
          raise ValueError(f'{name} must be finite and nonnegative when supplied')
        ####
        object.__setattr__(self, name, float(value))
      ####
    ####
    if not isinstance(self.message, str):
      raise TypeError('message must be a string')
    ####
    if (
      self.status is MocReflectedBoundaryCharacteristicCrossingStatus.NO_INTERSECTIONS_WITHIN_ZONE
      and intersections
    ):
      raise ValueError('no-intersection status cannot contain intersections')
    ####
    if (
      self.status is MocReflectedBoundaryCharacteristicCrossingStatus.INTERSECTIONS_FOUND
      and not intersections
    ):
      raise ValueError('intersection status requires at least one intersection')
    ####
  ####

  @property
  def transverse_intersection_count(self) -> int:
    return sum(value.transversality > 0.0 for value in self.intersections)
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
      'operator_id': MOC_REFLECTED_BOUNDARY_CHARACTERISTIC_CROSSING_OPERATOR_ID,
      'status': self.status.value,
      'characteristic_trace_count': self.characteristic_trace_count,
      'tested_adjacent_trace_pair_count': self.tested_adjacent_trace_pair_count,
      'tested_segment_pair_count': self.tested_segment_pair_count,
      'intersection_count': len(self.intersections),
      'transverse_intersection_count': self.transverse_intersection_count,
      'intersections': [
        {
          'boundary_source_indices': list(value.boundary_source_indices),
          'first_trace_segment_start_index': value.first_trace_segment_start_index,
          'second_trace_segment_start_index': value.second_trace_segment_start_index,
          'point_m': list(value.point_m),
          'transversality': value.transversality,
        }
        for value in self.intersections
      ],
      'maximum_absolute_k_plus_residual_rad': (
        self.maximum_absolute_k_plus_residual_rad
      ),
      'maximum_absolute_k_minus_residual_rad': (
        self.maximum_absolute_k_minus_residual_rad
      ),
      'position_tolerance_m': self.position_tolerance_m,
      'invariant_tolerance_rad': self.invariant_tolerance_rad,
      'shock_fit_equation_verified': self.shock_fit_equation_verified,
      'physical_closure_verified': self.physical_closure_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def _cross(first: tuple[float, float], second: tuple[float, float]) -> float:
  return first[0] * second[1] - first[1] * second[0]
####


def _segment_intersection(
    first_start: tuple[float, float],
    first_end: tuple[float, float],
    second_start: tuple[float, float],
    second_end: tuple[float, float],
    *,
    position_tolerance_m: float,
) -> tuple[tuple[float, float], float] | None:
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
  denominator_tolerance = position_tolerance_m * max(first_length, second_length)
  offset = (
    second_start[0] - first_start[0],
    second_start[1] - first_start[1],
  )
  if abs(denominator) <= denominator_tolerance:
    if abs(_cross(offset, first_direction)) > position_tolerance_m * first_length:
      return None
    ####
    projection = (
      offset[0] * first_direction[0] + offset[1] * first_direction[1]
    ) / (first_length * first_length)
    second_end_offset = (
      second_end[0] - first_start[0],
      second_end[1] - first_start[1],
    )
    second_projection = (
      second_end_offset[0] * first_direction[0]
      + second_end_offset[1] * first_direction[1]
    ) / (first_length * first_length)
    overlap_start = max(0.0, min(projection, second_projection))
    overlap_end = min(1.0, max(projection, second_projection))
    if overlap_start > overlap_end + position_tolerance_m / first_length:
      return None
    ####
    parameter = min(1.0, max(0.0, 0.5 * (overlap_start + overlap_end)))
    point = (
      first_start[0] + parameter * first_direction[0],
      first_start[1] + parameter * first_direction[1],
    )
    return point, 0.0
  ####

  first_parameter = _cross(offset, second_direction) / denominator
  second_parameter = _cross(offset, first_direction) / denominator
  first_parameter_tolerance = position_tolerance_m / first_length
  second_parameter_tolerance = position_tolerance_m / second_length
  if not (
    -first_parameter_tolerance <= first_parameter <= 1.0 + first_parameter_tolerance
    and -second_parameter_tolerance <= second_parameter <= 1.0 + second_parameter_tolerance
  ):
    return None
  ####
  first_point = (
    first_start[0] + first_parameter * first_direction[0],
    first_start[1] + first_parameter * first_direction[1],
  )
  second_point = (
    second_start[0] + second_parameter * second_direction[0],
    second_start[1] + second_parameter * second_direction[1],
  )
  point = (
    0.5 * (first_point[0] + second_point[0]),
    0.5 * (first_point[1] + second_point[1]),
  )
  transversality = min(
    1.0,
    abs(denominator) / (first_length * second_length),
  )
  return point, transversality
####


def audit_reflected_boundary_characteristic_crossings(
    zone: MocReflectedCharacteristicZoneResult,
    *,
    position_tolerance_m: float = 1.0e-10,
    invariant_tolerance_rad: float = 1.0e-10,
) -> MocReflectedBoundaryCharacteristicCrossingAudit:
  """Find intersections of adjacent state-carrying C- traces inside a zone.

  Each trace is reconstructed from lattice nodes sharing one free-boundary
  source index. The audit rechecks both MOC invariants before intersecting the
  retained piecewise-linear trace segments. It does not extrapolate beyond
  the open lattice or turn geometric contact into a shock claim.
  """

  if not isinstance(zone, MocReflectedCharacteristicZoneResult):
    raise TypeError('zone must be a MocReflectedCharacteristicZoneResult')
  ####
  for name, value in (
    ('position_tolerance_m', position_tolerance_m),
    ('invariant_tolerance_rad', invariant_tolerance_rad),
  ):
    if (
      isinstance(value, bool)
      or not isinstance(value, Real)
      or not isfinite(float(value))
      or value <= 0.0
    ):
      return MocReflectedBoundaryCharacteristicCrossingAudit(
        status=MocReflectedBoundaryCharacteristicCrossingStatus.INVALID_INPUT,
        characteristic_trace_count=0,
        tested_adjacent_trace_pair_count=0,
        tested_segment_pair_count=0,
        intersections=(),
        maximum_absolute_k_plus_residual_rad=None,
        maximum_absolute_k_minus_residual_rad=None,
        position_tolerance_m=1.0e-10,
        invariant_tolerance_rad=1.0e-10,
        message=f'{name} must be a positive finite real number',
      )
    ####
  ####
  position_tolerance_m = float(position_tolerance_m)
  invariant_tolerance_rad = float(invariant_tolerance_rad)

  source_count = len(zone.boundary_states)
  expected_keys = {
    (centerline_index, boundary_index)
    for centerline_index in range(source_count)
    for boundary_index in range(centerline_index + 1)
  }
  node_by_key: dict[tuple[int, int], MocCharacteristicNode] = {}
  for node in zone.nodes:
    key = (node.centerline_index, node.boundary_index)
    if key in node_by_key:
      return _invalid_zone_result(
        source_count,
        position_tolerance_m,
        invariant_tolerance_rad,
        'reflected characteristic zone has duplicate source-pair nodes',
      )
    ####
    node_by_key[key] = node
  ####
  if (
    not zone.converged
    or source_count < 2
    or len(zone.centerline_states) != source_count
    or set(node_by_key) != expected_keys
  ):
    return _invalid_zone_result(
      source_count,
      position_tolerance_m,
      invariant_tolerance_rad,
      'a converged complete reflected characteristic lattice is required',
    )
  ####

  k_plus_residuals: list[float] = []
  k_minus_residuals: list[float] = []
  for (centerline_index, boundary_index), node in node_by_key.items():
    centerline_source = zone.centerline_states[centerline_index]
    boundary_source = zone.boundary_states[boundary_index]
    k_plus_residuals.append(abs(node.state.k_plus - centerline_source.k_plus))
    k_minus_residuals.append(abs(node.state.k_minus - boundary_source.k_minus))
  ####
  maximum_k_plus = max(k_plus_residuals, default=0.0)
  maximum_k_minus = max(k_minus_residuals, default=0.0)
  if max(maximum_k_plus, maximum_k_minus) > invariant_tolerance_rad:
    return _invalid_zone_result(
      source_count,
      position_tolerance_m,
      invariant_tolerance_rad,
      'retained lattice nodes do not reproduce their source characteristic invariants',
      maximum_k_plus=maximum_k_plus,
      maximum_k_minus=maximum_k_minus,
    )
  ####

  intersections: list[MocReflectedBoundaryCharacteristicIntersection] = []
  tested_segment_pair_count = 0
  for first_source in range(source_count - 1):
    second_source = first_source + 1
    first_trace = tuple(
      (index, node_by_key[(index, first_source)].point_m)
      for index in range(first_source, source_count)
    )
    second_trace = tuple(
      (index, node_by_key[(index, second_source)].point_m)
      for index in range(second_source, source_count)
    )
    for first_start, first_end in zip(first_trace, first_trace[1:]):
      for second_start, second_end in zip(second_trace, second_trace[1:]):
        tested_segment_pair_count += 1
        hit = _segment_intersection(
          first_start[1],
          first_end[1],
          second_start[1],
          second_end[1],
          position_tolerance_m=position_tolerance_m,
        )
        if hit is None:
          continue
        ####
        point, transversality = hit
        if any(
          existing.boundary_source_indices == (first_source, second_source)
          and hypot(existing.point_m[0] - point[0], existing.point_m[1] - point[1])
          <= position_tolerance_m
          for existing in intersections
        ):
          continue
        ####
        intersections.append(
          MocReflectedBoundaryCharacteristicIntersection(
            boundary_source_indices=(first_source, second_source),
            first_trace_segment_start_index=first_start[0],
            second_trace_segment_start_index=second_start[0],
            point_m=point,
            transversality=transversality,
          )
        )
      ####
    ####
  ####

  status = (
    MocReflectedBoundaryCharacteristicCrossingStatus.INTERSECTIONS_FOUND
    if intersections
    else MocReflectedBoundaryCharacteristicCrossingStatus.NO_INTERSECTIONS_WITHIN_ZONE
  )
  message = (
    'adjacent state-carrying C- traces intersect inside the solved open zone'
    if intersections
    else 'no adjacent state-carrying C- traces intersect inside the solved open zone'
  )
  return MocReflectedBoundaryCharacteristicCrossingAudit(
    status=status,
    characteristic_trace_count=source_count,
    tested_adjacent_trace_pair_count=source_count - 1,
    tested_segment_pair_count=tested_segment_pair_count,
    intersections=tuple(intersections),
    maximum_absolute_k_plus_residual_rad=maximum_k_plus,
    maximum_absolute_k_minus_residual_rad=maximum_k_minus,
    position_tolerance_m=position_tolerance_m,
    invariant_tolerance_rad=invariant_tolerance_rad,
    message=message,
  )
####


def _invalid_zone_result(
    source_count: int,
    position_tolerance_m: float,
    invariant_tolerance_rad: float,
    message: str,
    *,
    maximum_k_plus: float | None = None,
    maximum_k_minus: float | None = None,
) -> MocReflectedBoundaryCharacteristicCrossingAudit:
  return MocReflectedBoundaryCharacteristicCrossingAudit(
    status=MocReflectedBoundaryCharacteristicCrossingStatus.INVALID_ZONE,
    characteristic_trace_count=max(0, source_count),
    tested_adjacent_trace_pair_count=0,
    tested_segment_pair_count=0,
    intersections=(),
    maximum_absolute_k_plus_residual_rad=maximum_k_plus,
    maximum_absolute_k_minus_residual_rad=maximum_k_minus,
    position_tolerance_m=position_tolerance_m,
    invariant_tolerance_rad=invariant_tolerance_rad,
    message=message,
  )
####
