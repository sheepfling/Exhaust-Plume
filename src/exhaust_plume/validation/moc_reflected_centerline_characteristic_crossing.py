"""State-carrying C+ trace intersection audit for an open reflected MOC zone."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite
from numbers import Real

from exhaust_plume.models.moc.primitives import CharacteristicState
from exhaust_plume.models.moc.zone import MocReflectedCharacteristicZoneResult
from exhaust_plume.validation.moc_reflected_boundary_characteristic_crossing import (
  _segment_intersection,
)

__all__ = (
  'MOC_REFLECTED_CENTERLINE_CHARACTERISTIC_CROSSING_OPERATOR_ID',
  'MocReflectedCenterlineCharacteristicCrossingAudit',
  'MocReflectedCenterlineCharacteristicCrossingStatus',
  'MocReflectedCenterlineCharacteristicIntersection',
  'audit_reflected_centerline_characteristic_crossings',
)

MOC_REFLECTED_CENTERLINE_CHARACTERISTIC_CROSSING_OPERATOR_ID = (
  'op.moc.reflected-centerline-state-carrying-c-plus-crossings-v1'
)


class MocReflectedCenterlineCharacteristicCrossingStatus(str, Enum):
  """Outcome of auditing adjacent centerline-origin C+ traces."""

  NO_INTERSECTIONS_WITHIN_ZONE = 'no-centerline-c-plus-intersections-in-zone'
  INTERSECTIONS_FOUND = 'centerline-c-plus-intersections-found'
  INVALID_ZONE = 'invalid-reflected-characteristic-zone'
  INVALID_INPUT = 'invalid-reflected-centerline-crossing-input'
####


@dataclass(frozen=True, slots=True)
class MocReflectedCenterlineCharacteristicIntersection:
  """One intersection of adjacent state-carrying C+ source traces."""

  centerline_source_indices: tuple[int, int]
  first_trace_segment_start_index: int
  second_trace_segment_start_index: int
  point_m: tuple[float, float]
  transversality: float

  def __post_init__(self) -> None:
    if (
      len(self.centerline_source_indices) != 2
      or any(
        isinstance(index, bool) or not isinstance(index, int) or index < 0
        for index in self.centerline_source_indices
      )
      or self.centerline_source_indices[1]
      != self.centerline_source_indices[0] + 1
    ):
      raise ValueError('centerline_source_indices must identify adjacent sources')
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
class MocReflectedCenterlineCharacteristicCrossingAudit:
  """C+ trace geometry and source-invariant evidence inside an open zone."""

  status: MocReflectedCenterlineCharacteristicCrossingStatus
  characteristic_trace_count: int
  tested_adjacent_trace_pair_count: int
  tested_segment_pair_count: int
  intersections: tuple[MocReflectedCenterlineCharacteristicIntersection, ...]
  maximum_absolute_k_plus_residual_rad: float | None
  maximum_absolute_k_minus_residual_rad: float | None
  position_tolerance_m: float
  invariant_tolerance_rad: float
  message: str

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedCenterlineCharacteristicCrossingStatus,
    ):
      raise TypeError('status must be a centerline characteristic crossing status')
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
    intersections = tuple(self.intersections)
    if any(
      not isinstance(value, MocReflectedCenterlineCharacteristicIntersection)
      for value in intersections
    ):
      raise TypeError('intersections must contain typed centerline crossings')
    ####
    if (
      self.tested_adjacent_trace_pair_count
      != max(0, self.characteristic_trace_count - 1)
      and self.status is not MocReflectedCenterlineCharacteristicCrossingStatus.INVALID_ZONE
    ):
      raise ValueError('tested trace-pair count must cover adjacent source traces')
    ####
    if (
      self.status is MocReflectedCenterlineCharacteristicCrossingStatus.NO_INTERSECTIONS_WITHIN_ZONE
      and intersections
    ):
      raise ValueError('no-intersection status cannot contain intersections')
    ####
    if (
      self.status is MocReflectedCenterlineCharacteristicCrossingStatus.INTERSECTIONS_FOUND
      and not intersections
    ):
      raise ValueError('intersection status requires at least one intersection')
    ####
    object.__setattr__(self, 'intersections', intersections)
    for name in ('position_tolerance_m', 'invariant_tolerance_rad'):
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
      'operator_id': MOC_REFLECTED_CENTERLINE_CHARACTERISTIC_CROSSING_OPERATOR_ID,
      'status': self.status.value,
      'characteristic_trace_count': self.characteristic_trace_count,
      'tested_adjacent_trace_pair_count': self.tested_adjacent_trace_pair_count,
      'tested_segment_pair_count': self.tested_segment_pair_count,
      'intersection_count': len(self.intersections),
      'transverse_intersection_count': self.transverse_intersection_count,
      'intersections': [
        {
          'centerline_source_indices': list(value.centerline_source_indices),
          'first_trace_segment_start_index': (
            value.first_trace_segment_start_index
          ),
          'second_trace_segment_start_index': (
            value.second_trace_segment_start_index
          ),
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
      'checks': {
        'shock_fit_equation_verified': False,
        'physical_closure_verified': False,
        'production_claim_allowed': False,
      },
      'message': self.message,
    }
  ####
####


def audit_reflected_centerline_characteristic_crossings(
    zone: MocReflectedCharacteristicZoneResult,
    *,
    position_tolerance_m: float = 1.0e-10,
    invariant_tolerance_rad: float = 1.0e-10,
) -> MocReflectedCenterlineCharacteristicCrossingAudit:
  """Find intersections of adjacent state-carrying centerline C+ traces.

  Each trace is reconstructed from lattice nodes sharing one centerline
  source index. The audit verifies both source invariants and binds every node
  state to its retained coordinates before intersecting piecewise-linear
  trace segments. It stops at the solved open zone and does not infer shock
  formation or physical closure from a crossing.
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
      return _invalid_result(
        0,
        1.0e-10,
        1.0e-10,
        f'{name} must be a positive finite real number',
        MocReflectedCenterlineCharacteristicCrossingStatus.INVALID_INPUT,
      )
    ####
  ####
  position_tolerance = float(position_tolerance_m)
  invariant_tolerance = float(invariant_tolerance_rad)
  source_count = len(zone.centerline_states)
  expected_keys = {
    (centerline_index, boundary_index)
    for centerline_index in range(source_count)
    for boundary_index in range(centerline_index + 1)
  }
  node_by_key = {}
  for node in zone.nodes:
    key = (node.centerline_index, node.boundary_index)
    if key in node_by_key:
      return _invalid_result(
        source_count,
        position_tolerance,
        invariant_tolerance,
        'reflected characteristic zone has duplicate source-pair nodes',
      )
    ####
    node_by_key[key] = node
  ####
  if (
    not zone.converged
    or source_count < 2
    or len(zone.boundary_states) != source_count
    or set(node_by_key) != expected_keys
  ):
    return _invalid_result(
      source_count,
      position_tolerance,
      invariant_tolerance,
      'a converged complete reflected characteristic lattice is required',
    )
  ####

  k_plus_residuals: list[float] = []
  k_minus_residuals: list[float] = []
  for (centerline_index, boundary_index), node in node_by_key.items():
    if not isinstance(node.state, CharacteristicState):
      return _invalid_result(
        source_count,
        position_tolerance,
        invariant_tolerance,
        'lattice node has no typed characteristic state',
      )
    ####
    if (
      not node.point_result.converged
      or node.point_result.state is None
      or node.point_result.point_m is None
      or node.point_result.state != node.state
      or hypot(node.state.x_m - node.point_m[0], node.state.y_m - node.point_m[1])
      > position_tolerance
      or hypot(node.point_result.state.x_m - node.point_m[0], node.point_result.state.y_m - node.point_m[1])
      > position_tolerance
      or hypot(node.point_result.point_m[0] - node.point_m[0], node.point_result.point_m[1] - node.point_m[1])
      > position_tolerance
    ):
      return _invalid_result(
        source_count,
        position_tolerance,
        invariant_tolerance,
        'lattice node state and point-result geometry do not match its coordinates',
      )
    ####
    centerline_source = zone.centerline_states[centerline_index]
    boundary_source = zone.boundary_states[boundary_index]
    k_plus_residuals.append(abs(node.state.k_plus - centerline_source.k_plus))
    k_minus_residuals.append(abs(node.state.k_minus - boundary_source.k_minus))
  ####
  maximum_k_plus = max(k_plus_residuals, default=0.0)
  maximum_k_minus = max(k_minus_residuals, default=0.0)
  if max(maximum_k_plus, maximum_k_minus) > invariant_tolerance:
    return _invalid_result(
      source_count,
      position_tolerance,
      invariant_tolerance,
      'retained lattice nodes do not reproduce their source invariants',
      maximum_k_plus=maximum_k_plus,
      maximum_k_minus=maximum_k_minus,
    )
  ####

  intersections: list[MocReflectedCenterlineCharacteristicIntersection] = []
  tested_segment_pair_count = 0
  for first_source in range(source_count - 1):
    second_source = first_source + 1
    first_trace = tuple(
      (index, node_by_key[(first_source, index)].point_m)
      for index in range(first_source + 1)
    )
    second_trace = tuple(
      (index, node_by_key[(second_source, index)].point_m)
      for index in range(second_source + 1)
    )
    for first_start, first_end in zip(first_trace, first_trace[1:]):
      for second_start, second_end in zip(second_trace, second_trace[1:]):
        tested_segment_pair_count += 1
        hit = _segment_intersection(
          first_start[1],
          first_end[1],
          second_start[1],
          second_end[1],
          position_tolerance_m=position_tolerance,
        )
        if hit is None:
          continue
        ####
        point, transversality = hit
        if any(
          existing.centerline_source_indices == (first_source, second_source)
          and hypot(existing.point_m[0] - point[0], existing.point_m[1] - point[1])
          <= position_tolerance
          for existing in intersections
        ):
          continue
        ####
        intersections.append(
          MocReflectedCenterlineCharacteristicIntersection(
            centerline_source_indices=(first_source, second_source),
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
    MocReflectedCenterlineCharacteristicCrossingStatus.INTERSECTIONS_FOUND
    if intersections
    else MocReflectedCenterlineCharacteristicCrossingStatus.NO_INTERSECTIONS_WITHIN_ZONE
  )
  return MocReflectedCenterlineCharacteristicCrossingAudit(
    status=status,
    characteristic_trace_count=source_count,
    tested_adjacent_trace_pair_count=source_count - 1,
    tested_segment_pair_count=tested_segment_pair_count,
    intersections=tuple(intersections),
    maximum_absolute_k_plus_residual_rad=maximum_k_plus,
    maximum_absolute_k_minus_residual_rad=maximum_k_minus,
    position_tolerance_m=position_tolerance,
    invariant_tolerance_rad=invariant_tolerance,
    message=(
      'adjacent centerline-origin C+ traces intersect inside the solved open zone'
      if intersections
      else 'no adjacent centerline-origin C+ traces intersect inside the solved open zone'
    ),
  )
####


def _invalid_result(
    source_count: int,
    position_tolerance_m: float,
    invariant_tolerance_rad: float,
    message: str,
    status: MocReflectedCenterlineCharacteristicCrossingStatus = (
      MocReflectedCenterlineCharacteristicCrossingStatus.INVALID_ZONE
    ),
    *,
    maximum_k_plus: float | None = None,
    maximum_k_minus: float | None = None,
) -> MocReflectedCenterlineCharacteristicCrossingAudit:
  return MocReflectedCenterlineCharacteristicCrossingAudit(
    status=status,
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
