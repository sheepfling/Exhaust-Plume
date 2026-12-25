"""Audit whether a source-strip crossing is supported by the solved MOC field."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite
from numbers import Real

from exhaust_plume.models.moc.boundary import MocReflectedBoundaryResult
from exhaust_plume.models.moc.source_strip import MocSourceStripContinuationResult
from exhaust_plume.models.moc.zone import MocReflectedCharacteristicZoneResult
from exhaust_plume.validation._moc_reflected_boundary_domain import (
  ReflectedBoundaryDomainStatus,
  classify_reflected_boundary_domain_point,
)

__all__ = (
  'MOC_REFLECTED_SOURCE_STRIP_CAUSTIC_SUPPORT_OPERATOR_ID',
  'MocReflectedSourceStripCausticSupportStatus',
  'MocReflectedSourceStripCausticEdgeSupport',
  'MocReflectedSourceStripCausticSupportAudit',
  'audit_reflected_source_strip_caustic_support',
)

MOC_REFLECTED_SOURCE_STRIP_CAUSTIC_SUPPORT_OPERATOR_ID = (
  'op.moc.reflected-source-strip-caustic-support-v1'
)


class MocReflectedSourceStripCausticSupportStatus(str, Enum):
  """Whether a geometric remesh event can be checked against its source field."""

  AUDITED = 'source-strip-caustic-support-audited'
  INVALID_INPUT = 'invalid-source-strip-caustic-support-input'
  BOUNDARY_NOT_CONVERGED = 'source-boundary-not-converged'
  ZONE_NOT_CONVERGED = 'source-characteristic-zone-not-converged'
  SOURCE_LINEAGE_MISMATCH = 'source-strip-caustic-lineage-mismatch'
  EVENT_UNAVAILABLE = 'source-strip-caustic-event-unavailable'
####


@dataclass(frozen=True, slots=True)
class MocReflectedSourceStripCausticEdgeSupport:
  """Boundary and solved-field support at three samples on one crossing edge."""

  edge_indices: tuple[int, int]
  sample_points_m: tuple[tuple[float, float], ...]
  boundary_domain_statuses: tuple[ReflectedBoundaryDomainStatus, ...]
  solved_field_supported: tuple[bool, ...]

  def __post_init__(self) -> None:
    indices = tuple(self.edge_indices)
    if (
      len(indices) != 2
      or any(isinstance(index, bool) or not isinstance(index, int) or index < 0 for index in indices)
      or indices[1] != (indices[0] + 1) % 4
    ):
      raise ValueError('edge_indices must identify adjacent vertices of a four-sided cell')
    ####
    points = tuple((float(point[0]), float(point[1])) for point in self.sample_points_m)
    if len(points) != 3 or any(not all(isfinite(value) for value in point) for point in points):
      raise ValueError('sample_points_m must contain three finite points')
    ####
    statuses = tuple(self.boundary_domain_statuses)
    if len(statuses) != 3 or any(
      not isinstance(status, ReflectedBoundaryDomainStatus) for status in statuses
    ):
      raise TypeError('boundary_domain_statuses must contain three typed statuses')
    ####
    supported = tuple(self.solved_field_supported)
    if len(supported) != 3 or any(not isinstance(value, bool) for value in supported):
      raise TypeError('solved_field_supported must contain three booleans')
    ####
    object.__setattr__(self, 'edge_indices', indices)
    object.__setattr__(self, 'sample_points_m', points)
    object.__setattr__(self, 'boundary_domain_statuses', statuses)
    object.__setattr__(self, 'solved_field_supported', supported)
  ####

  @property
  def all_samples_supported_by_solved_field(self) -> bool:
    return all(self.solved_field_supported)
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'edge_indices': list(self.edge_indices),
      'sample_points_m': [list(point) for point in self.sample_points_m],
      'boundary_domain_statuses': [status.value for status in self.boundary_domain_statuses],
      'solved_field_supported': list(self.solved_field_supported),
      'all_samples_supported_by_solved_field': self.all_samples_supported_by_solved_field,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedSourceStripCausticSupportAudit:
  """Compare a remesh-edge crossing with the retained boundary and solved zone."""

  status: MocReflectedSourceStripCausticSupportStatus
  event_point_m: tuple[float, float] | None
  event_boundary_domain_status: ReflectedBoundaryDomainStatus | None
  event_supported_by_solved_field: bool | None
  crossing_edges: tuple[MocReflectedSourceStripCausticEdgeSupport, ...]
  source_count: int
  message: str

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocReflectedSourceStripCausticSupportStatus):
      raise TypeError('status must be a source-strip caustic support status')
    ####
    if self.event_point_m is not None:
      if len(self.event_point_m) != 2 or any(
        isinstance(value, bool)
        or not isinstance(value, Real)
        or not isfinite(float(value))
        for value in self.event_point_m
      ):
        raise ValueError('event_point_m must contain two finite coordinates')
      ####
      object.__setattr__(
        self,
        'event_point_m',
        (float(self.event_point_m[0]), float(self.event_point_m[1])),
      )
    ####
    if self.event_boundary_domain_status is not None and not isinstance(
      self.event_boundary_domain_status,
      ReflectedBoundaryDomainStatus,
    ):
      raise TypeError('event_boundary_domain_status must be a typed domain status')
    ####
    if self.event_supported_by_solved_field is not None and not isinstance(
      self.event_supported_by_solved_field,
      bool,
    ):
      raise TypeError('event_supported_by_solved_field must be bool or None')
    ####
    edges = tuple(self.crossing_edges)
    if any(not isinstance(edge, MocReflectedSourceStripCausticEdgeSupport) for edge in edges):
      raise TypeError('crossing_edges must contain typed edge support')
    ####
    object.__setattr__(self, 'crossing_edges', edges)
    if isinstance(self.source_count, bool) or not isinstance(self.source_count, int) or self.source_count < 0:
      raise ValueError('source_count must be a nonnegative integer')
    ####
    if not isinstance(self.message, str):
      raise TypeError('message must be a string')
    ####
    if self.status is MocReflectedSourceStripCausticSupportStatus.AUDITED:
      if (
        self.event_point_m is None
        or self.event_boundary_domain_status is None
        or self.event_supported_by_solved_field is None
        or len(edges) != 2
        or self.source_count < 2
      ):
        raise ValueError('an audited event must retain its domain and field support evidence')
      ####
    elif any(
      value is not None
      for value in (
        self.event_point_m,
        self.event_boundary_domain_status,
        self.event_supported_by_solved_field,
      )
    ) or edges:
      raise ValueError('a rejected audit cannot retain partial event evidence')
    ####
  ####

  @property
  def event_inside_boundary_domain(self) -> bool:
    return self.event_boundary_domain_status is ReflectedBoundaryDomainStatus.WITHIN_DOMAIN
  ####

  @property
  def event_and_sampled_edges_supported_by_solved_field(self) -> bool:
    return (
      self.event_supported_by_solved_field is True
      and bool(self.crossing_edges)
      and all(edge.all_samples_supported_by_solved_field for edge in self.crossing_edges)
    )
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
      'operator_id': MOC_REFLECTED_SOURCE_STRIP_CAUSTIC_SUPPORT_OPERATOR_ID,
      'status': self.status.value,
      'source_count': self.source_count,
      'event_point_m': None if self.event_point_m is None else list(self.event_point_m),
      'event_boundary_domain_status': (
        None
        if self.event_boundary_domain_status is None
        else self.event_boundary_domain_status.value
      ),
      'event_inside_boundary_domain': self.event_inside_boundary_domain,
      'event_supported_by_solved_field': self.event_supported_by_solved_field,
      'crossing_edges': [edge.as_report() for edge in self.crossing_edges],
      'event_and_sampled_edges_supported_by_solved_field': (
        self.event_and_sampled_edges_supported_by_solved_field
      ),
      'checks': {
        'shock_fit_equation_verified': False,
        'physical_closure_verified': False,
        'production_claim_allowed': False,
      },
      'message': self.message,
    }
  ####
####


def _empty_audit(
  status: MocReflectedSourceStripCausticSupportStatus,
  message: str,
) -> MocReflectedSourceStripCausticSupportAudit:
  return MocReflectedSourceStripCausticSupportAudit(
    status=status,
    event_point_m=None,
    event_boundary_domain_status=None,
    event_supported_by_solved_field=None,
    crossing_edges=(),
    source_count=0,
    message=message,
  )
####


def _point_segment_distance_m(
  point: tuple[float, float],
  start: tuple[float, float],
  end: tuple[float, float],
) -> float:
  direction = (end[0] - start[0], end[1] - start[1])
  length_squared = direction[0] ** 2 + direction[1] ** 2
  if length_squared == 0.0:
    return hypot(point[0] - start[0], point[1] - start[1])
  ####
  fraction = max(
    0.0,
    min(
      1.0,
      (
        (point[0] - start[0]) * direction[0]
        + (point[1] - start[1]) * direction[1]
      )
      / length_squared,
    ),
  )
  projection = (
    start[0] + fraction * direction[0],
    start[1] + fraction * direction[1],
  )
  return hypot(point[0] - projection[0], point[1] - projection[1])
####


def audit_reflected_source_strip_caustic_support(
  boundary_result: MocReflectedBoundaryResult,
  zone: MocReflectedCharacteristicZoneResult,
  continuation: MocSourceStripContinuationResult,
  *,
  position_tolerance_m: float = 1.0e-10,
) -> MocReflectedSourceStripCausticSupportAudit:
  """Check remesh crossing support separately from outer-envelope membership.

  A detected source-strip edge crossing is only a geometric candidate. This
  audit asks whether the event and three samples on each crossing edge lie
  inside the retained state-carrying reflected zone, while independently
  classifying them against the pressure-boundary envelope. It does not infer
  a caustic or shock from a mesh-edge crossing.
  """

  if not isinstance(boundary_result, MocReflectedBoundaryResult):
    raise TypeError('boundary_result must be a MocReflectedBoundaryResult')
  ####
  if not isinstance(zone, MocReflectedCharacteristicZoneResult):
    raise TypeError('zone must be a MocReflectedCharacteristicZoneResult')
  ####
  if not isinstance(continuation, MocSourceStripContinuationResult):
    raise TypeError('continuation must be a MocSourceStripContinuationResult')
  ####
  if (
    isinstance(position_tolerance_m, bool)
    or not isinstance(position_tolerance_m, Real)
    or not isfinite(float(position_tolerance_m))
    or position_tolerance_m <= 0.0
  ):
    raise ValueError('position_tolerance_m must be finite and positive')
  ####
  tolerance = float(position_tolerance_m)
  if not boundary_result.converged or len(boundary_result.boundary_states) < 2:
    return _empty_audit(
      MocReflectedSourceStripCausticSupportStatus.BOUNDARY_NOT_CONVERGED,
      'a converged reflected boundary with aligned source states is required',
    )
  ####
  if not zone.converged:
    return _empty_audit(
      MocReflectedSourceStripCausticSupportStatus.ZONE_NOT_CONVERGED,
      'a converged source-bound reflected characteristic zone is required',
    )
  ####

  source_count = len(boundary_result.boundary_states)
  if (
    len(boundary_result.centerline_states) != source_count
    or zone.centerline_states != boundary_result.centerline_states
    or zone.boundary_states != boundary_result.boundary_states
    or continuation.plus_source_states[:source_count] != boundary_result.centerline_states
    or continuation.minus_source_states[:source_count] != boundary_result.boundary_states
  ):
    return _empty_audit(
      MocReflectedSourceStripCausticSupportStatus.SOURCE_LINEAGE_MISMATCH,
      'boundary, solved zone, and continuation must retain the same exact source prefixes',
    )
  ####

  event = None if continuation.remesh is None else continuation.remesh.caustic_event
  if (
    event is None
    or not event.detected
    or event.caustic_point_m is None
    or len(event.crossing_edge_indices) != 1
    or len(event.crossing_segments_m) != 2
    or len(event.cell_vertices_m) != 4
    or len(event.crossing_edge_states) != 2
  ):
    return _empty_audit(
      MocReflectedSourceStripCausticSupportStatus.EVENT_UNAVAILABLE,
      'continuation did not retain one detected four-edge crossing candidate',
    )
  ####

  crossing_edge_indices = event.crossing_edge_indices[0]
  if (
    len(crossing_edge_indices) != 2
    or any(
      isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < 4
      for index in crossing_edge_indices
    )
    or crossing_edge_indices[1] != (crossing_edge_indices[0] + 2) % 4
  ):
    return _empty_audit(
      MocReflectedSourceStripCausticSupportStatus.INVALID_INPUT,
      'caustic event must identify two opposing edges in a four-vertex remesh cell',
    )
  ####
  edge_vertex_pairs = tuple(
    (edge_index, (edge_index + 1) % 4)
    for edge_index in crossing_edge_indices
  )
  edge_support: list[MocReflectedSourceStripCausticEdgeSupport] = []
  for edge_indices_pair, segment in zip(
    edge_vertex_pairs,
    event.crossing_segments_m,
    strict=True,
  ):
    if len(segment) != 2 or any(
      len(point) != 2 or any(not isfinite(float(value)) for value in point)
      for point in segment
    ):
      return _empty_audit(
        MocReflectedSourceStripCausticSupportStatus.INVALID_INPUT,
        'caustic event contains a malformed crossing segment',
      )
    ####
    start = (float(segment[0][0]), float(segment[0][1]))
    end = (float(segment[1][0]), float(segment[1][1]))
    expected_start = event.cell_vertices_m[edge_indices_pair[0]]
    expected_end = event.cell_vertices_m[edge_indices_pair[1]]
    if (
      hypot(start[0] - expected_start[0], start[1] - expected_start[1]) > tolerance
      or hypot(end[0] - expected_end[0], end[1] - expected_end[1]) > tolerance
      or _point_segment_distance_m(event.caustic_point_m, start, end) > tolerance
    ):
      return _empty_audit(
        MocReflectedSourceStripCausticSupportStatus.INVALID_INPUT,
        'caustic point and crossing segments do not match the source remesh cell',
      )
    ####
    sample_points = tuple(
      (
        start[0] + fraction * (end[0] - start[0]),
        start[1] + fraction * (end[1] - start[1]),
      )
      for fraction in (0.0, 0.5, 1.0)
    )
    domain_statuses = tuple(
      classify_reflected_boundary_domain_point(
        point,
        boundary_result.boundary_points_m,
        position_tolerance_m=tolerance,
      ).status
      for point in sample_points
    )
    solved_support = tuple(zone.state_at(point, position_tolerance_m=tolerance) is not None for point in sample_points)
    edge_support.append(
      MocReflectedSourceStripCausticEdgeSupport(
        edge_indices=edge_indices_pair,
        sample_points_m=sample_points,
        boundary_domain_statuses=domain_statuses,
        solved_field_supported=solved_support,
      )
    )
  ####

  event_point = tuple(float(value) for value in event.caustic_point_m)
  event_domain_status = classify_reflected_boundary_domain_point(
    event_point,
    boundary_result.boundary_points_m,
    position_tolerance_m=tolerance,
  ).status
  event_supported = zone.state_at(event_point, position_tolerance_m=tolerance) is not None
  return MocReflectedSourceStripCausticSupportAudit(
    status=MocReflectedSourceStripCausticSupportStatus.AUDITED,
    event_point_m=event_point,
    event_boundary_domain_status=event_domain_status,
    event_supported_by_solved_field=event_supported,
    crossing_edges=tuple(edge_support),
    source_count=source_count,
    message=(
      'geometric remesh crossing classified against the retained pressure '
      'boundary and state-carrying open-zone support; this does not verify a '
      'physical caustic, shock fit, or closure'
    ),
  )
####
