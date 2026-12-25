"""Audit whether retained downstream characteristics reach a shock front.

This is a geometric support diagnostic for shock fitting. It follows each
ambient-sourced C- trace through the independently auditable characteristic
mesh and checks its piecewise-linear trace against the shock polyline. A
contact is not, by itself, a shock-fit equation or a physical closure claim.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite
from typing import Any

from exhaust_plume.models.moc.physical_cell import (
  MocCharacteristicNode,
  MocPhysicalPostShockFieldResult,
)

__all__ = (
  'MOC_DOWNSTREAM_CHARACTERISTIC_SHOCK_SUPPORT_OPERATOR_ID',
  'MocDownstreamCharacteristicShockContact',
  'MocDownstreamCharacteristicShockSupportAudit',
  'MocDownstreamCharacteristicShockSupportStatus',
  'audit_moc_downstream_characteristic_shock_support',
)

MOC_DOWNSTREAM_CHARACTERISTIC_SHOCK_SUPPORT_OPERATOR_ID = (
  'op.moc.physical-field.downstream-characteristic-shock-support-v1'
)


class MocDownstreamCharacteristicShockSupportStatus(str, Enum):
  """Geometric contact available from the retained C- trace net."""

  TRANSVERSE_CONTACTS = 'transverse-downstream-shock-contacts'
  GRAZING_OR_ATTACHMENT_ONLY = 'grazing-or-attachment-only'
  NO_SHOCK_CONTACT = 'no-downstream-shock-contact'
  INVALID_FIELD = 'invalid-downstream-characteristic-field'
####


@dataclass(frozen=True, slots=True)
class MocDownstreamCharacteristicShockContact:
  """One approximate intersection of an ambient C- trace and shock segment."""

  ambient_source_index: int
  trace_segment_index: int
  shock_segment_index: int
  point_m: tuple[float, float]
  transversality: float
  attachment_contact: bool

  def __post_init__(self) -> None:
    for name in (
      'ambient_source_index',
      'trace_segment_index',
      'shock_segment_index',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    point = (float(self.point_m[0]), float(self.point_m[1]))
    if not all(isfinite(value) for value in point):
      raise ValueError('point_m must contain finite coordinates')
    ####
    transversality = float(self.transversality)
    if not isfinite(transversality) or not 0.0 <= transversality <= 1.0:
      raise ValueError('transversality must be finite and in [0, 1]')
    ####
    if not isinstance(self.attachment_contact, bool):
      raise TypeError('attachment_contact must be a bool')
    ####
    object.__setattr__(self, 'point_m', point)
    object.__setattr__(self, 'transversality', transversality)
  ####
####


@dataclass(frozen=True, slots=True)
class MocDownstreamCharacteristicShockSupportAudit:
  """Independent geometry-only C- support evidence for a shock front."""

  status: MocDownstreamCharacteristicShockSupportStatus
  ambient_trace_count: int
  contact_count: int
  transverse_contact_count: int
  contacts: tuple[MocDownstreamCharacteristicShockContact, ...]
  covered_shock_segment_indices: tuple[int, ...]
  minimum_trace_to_shock_distance_m: float | None
  grazing_transversality_tolerance: float
  position_tolerance_m: float
  message: str
  shock_fit_equation_verified: bool = False
  global_coupling_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocDownstreamCharacteristicShockSupportStatus):
      raise TypeError('status must be a downstream characteristic support status')
    ####
    for name in ('grazing_transversality_tolerance', 'position_tolerance_m'):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    for name in ('ambient_trace_count', 'contact_count', 'transverse_contact_count'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    contacts = tuple(self.contacts)
    if any(not isinstance(value, MocDownstreamCharacteristicShockContact) for value in contacts):
      raise TypeError('contacts must contain typed shock contacts')
    ####
    if self.contact_count != len(contacts):
      raise ValueError('contact_count must match contacts')
    ####
    if self.transverse_contact_count != sum(
      contact.transversality > self.grazing_transversality_tolerance
      and not contact.attachment_contact
      for contact in contacts
    ):
      raise ValueError('transverse_contact_count must match contact geometry')
    ####
    raw_covered = tuple(self.covered_shock_segment_indices)
    if any(
      isinstance(index, bool) or not isinstance(index, int) or index < 0
      for index in raw_covered
    ):
      raise ValueError('covered_shock_segment_indices must be nonnegative integers')
    ####
    covered = tuple(sorted(set(raw_covered)))
    if self.minimum_trace_to_shock_distance_m is not None:
      distance = float(self.minimum_trace_to_shock_distance_m)
      if not isfinite(distance) or distance < 0.0:
        raise ValueError('minimum_trace_to_shock_distance_m must be finite and nonnegative')
      ####
      object.__setattr__(self, 'minimum_trace_to_shock_distance_m', distance)
    ####
    if self.shock_fit_equation_verified or self.global_coupling_verified or self.production_claim_allowed:
      raise ValueError('geometric contact evidence cannot claim solver closure or promotion')
    ####
    object.__setattr__(self, 'contacts', contacts)
    object.__setattr__(self, 'covered_shock_segment_indices', covered)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def transverse_contact_available(self) -> bool:
    return self.transverse_contact_count > 0
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_DOWNSTREAM_CHARACTERISTIC_SHOCK_SUPPORT_OPERATOR_ID,
      'status': self.status.value,
      'ambient_trace_count': self.ambient_trace_count,
      'contact_count': self.contact_count,
      'transverse_contact_count': self.transverse_contact_count,
      'transverse_contact_available': self.transverse_contact_available,
      'contacts': [
        {
          'ambient_source_index': contact.ambient_source_index,
          'trace_segment_index': contact.trace_segment_index,
          'shock_segment_index': contact.shock_segment_index,
          'point_m': list(contact.point_m),
          'transversality': contact.transversality,
          'attachment_contact': contact.attachment_contact,
        }
        for contact in self.contacts
      ],
      'covered_shock_segment_indices': list(self.covered_shock_segment_indices),
      'minimum_trace_to_shock_distance_m': self.minimum_trace_to_shock_distance_m,
      'grazing_transversality_tolerance': self.grazing_transversality_tolerance,
      'position_tolerance_m': self.position_tolerance_m,
      'checks': {
        'shock_fit_equation_verified': False,
        'global_coupling_verified': False,
        'production_claim_allowed': False,
      },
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
  if abs(denominator) <= position_tolerance_m * max(first_length, second_length):
    return None
  ####
  offset = (
    second_start[0] - first_start[0],
    second_start[1] - first_start[1],
  )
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
  point = (
    first_start[0] + first_parameter * first_direction[0],
    first_start[1] + first_parameter * first_direction[1],
  )
  transversality = abs(denominator) / (first_length * second_length)
  return point, min(1.0, transversality)
####


def _point_segment_distance(
  point: tuple[float, float],
  start: tuple[float, float],
  end: tuple[float, float],
) -> float:
  direction = (end[0] - start[0], end[1] - start[1])
  length_squared = direction[0] ** 2 + direction[1] ** 2
  if length_squared == 0.0:
    return hypot(point[0] - start[0], point[1] - start[1])
  ####
  parameter = (
    (point[0] - start[0]) * direction[0]
    + (point[1] - start[1]) * direction[1]
  ) / length_squared
  parameter = min(1.0, max(0.0, parameter))
  nearest = (
    start[0] + parameter * direction[0],
    start[1] + parameter * direction[1],
  )
  return hypot(point[0] - nearest[0], point[1] - nearest[1])
####


def audit_moc_downstream_characteristic_shock_support(
  field: MocPhysicalPostShockFieldResult,
  *,
  grazing_transversality_tolerance: float = 1.0e-2,
  position_tolerance_m: float = 1.0e-9,
) -> MocDownstreamCharacteristicShockSupportAudit:
  """Trace ambient-sourced C- polylines and audit their shock contacts.

  The path for ambient source ``j`` is the ordered set of retained nodes with
  ``boundary_index == j``. The field's independent characteristic audit must
  still verify the source invariants and node geometry; this routine checks
  only whether those represented paths geometrically reach the fitted shock.
  """

  tolerance = float(grazing_transversality_tolerance)
  position_tolerance = float(position_tolerance_m)
  if not isfinite(tolerance) or not 0.0 < tolerance <= 1.0:
    raise ValueError('grazing_transversality_tolerance must be in (0, 1]')
  ####
  if not isfinite(position_tolerance) or position_tolerance <= 0.0:
    raise ValueError('position_tolerance_m must be finite and positive')
  ####
  if not isinstance(field, MocPhysicalPostShockFieldResult):
    raise TypeError('field must be a MocPhysicalPostShockFieldResult')
  ####
  shock = tuple(field.shock_boundary_points_m)
  ambient = tuple(field.ambient_boundary_points_m)
  sample_count = len(shock)

  def invalid(message: str) -> MocDownstreamCharacteristicShockSupportAudit:
    return MocDownstreamCharacteristicShockSupportAudit(
      status=MocDownstreamCharacteristicShockSupportStatus.INVALID_FIELD,
      ambient_trace_count=0,
      contact_count=0,
      transverse_contact_count=0,
      contacts=(),
      covered_shock_segment_indices=(),
      minimum_trace_to_shock_distance_m=None,
      grazing_transversality_tolerance=tolerance,
      position_tolerance_m=position_tolerance,
      message=message,
    )
  ####

  if sample_count < 2 or len(ambient) != sample_count:
    return invalid('shock and ambient boundary point counts must align')
  ####
  nodes_by_pair: dict[tuple[int, int], tuple[float, float]] = {}
  for node in field.nodes:
    if not isinstance(node, MocCharacteristicNode):
      return invalid('retained characteristic net contains an untyped node')
    ####
    pair = (node.centerline_index, node.boundary_index)
    if pair in nodes_by_pair:
      return invalid(f'duplicate characteristic source pair {pair!r}')
    ####
    nodes_by_pair[pair] = node.point_m
  ####
  expected_pairs = {
    (centerline_index, boundary_index)
    for centerline_index in range(sample_count)
    for boundary_index in range(centerline_index + 1)
  }
  if set(nodes_by_pair) != expected_pairs:
    return invalid('retained characteristic nodes do not cover the triangular C+/C- net')
  ####

  contacts: list[MocDownstreamCharacteristicShockContact] = []
  covered_segments: set[int] = set()
  minimum_distance: float | None = None
  for ambient_index in range(sample_count):
    path = [ambient[ambient_index]]
    path.extend(
      nodes_by_pair[(centerline_index, ambient_index)]
      for centerline_index in range(ambient_index + 1, sample_count)
    )
    for trace_index, (trace_start, trace_end) in enumerate(zip(path, path[1:])):
      for shock_index, (shock_start, shock_end) in enumerate(zip(shock, shock[1:])):
        intersection = _segment_intersection(
          trace_start,
          trace_end,
          shock_start,
          shock_end,
          position_tolerance_m=position_tolerance,
        )
        if intersection is None:
          distance = min(
            _point_segment_distance(trace_start, shock_start, shock_end),
            _point_segment_distance(trace_end, shock_start, shock_end),
            _point_segment_distance(shock_start, trace_start, trace_end),
            _point_segment_distance(shock_end, trace_start, trace_end),
          )
          minimum_distance = (
            distance if minimum_distance is None else min(minimum_distance, distance)
          )
          continue
        ####
        point, transversality = intersection
        minimum_distance = 0.0
        attachment_contact = hypot(
          point[0] - shock[0][0], point[1] - shock[0][1]
        ) <= position_tolerance
        contact = MocDownstreamCharacteristicShockContact(
          ambient_source_index=ambient_index,
          trace_segment_index=trace_index,
          shock_segment_index=shock_index,
          point_m=point,
          transversality=transversality,
          attachment_contact=attachment_contact,
        )
        contacts.append(contact)
        if not attachment_contact and transversality > tolerance:
          covered_segments.add(shock_index)
        ####
      ####
    ####
  ####
  transverse_count = sum(
    contact.transversality > tolerance and not contact.attachment_contact
    for contact in contacts
  )
  if transverse_count:
    status = MocDownstreamCharacteristicShockSupportStatus.TRANSVERSE_CONTACTS
    message = (
      'one or more represented downstream C- traces reach the shock away '
      'from the attachment; this geometric evidence is not a shock-fit equation'
    )
  elif contacts:
    status = MocDownstreamCharacteristicShockSupportStatus.GRAZING_OR_ATTACHMENT_ONLY
    message = (
      'the retained downstream C- traces provide only attachment or grazing '
      'contacts with the shock; no transverse shock-fit data are available'
    )
  else:
    status = MocDownstreamCharacteristicShockSupportStatus.NO_SHOCK_CONTACT
    message = 'no retained downstream C- trace intersects the shock polyline'
  ####
  return MocDownstreamCharacteristicShockSupportAudit(
    status=status,
    ambient_trace_count=sample_count,
    contact_count=len(contacts),
    transverse_contact_count=transverse_count,
    contacts=tuple(contacts),
    covered_shock_segment_indices=tuple(sorted(covered_segments)),
    minimum_trace_to_shock_distance_m=minimum_distance,
    grazing_transversality_tolerance=tolerance,
    position_tolerance_m=position_tolerance,
    message=message,
  )
####
