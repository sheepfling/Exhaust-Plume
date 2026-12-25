"""Independent streamline and entropy transport replay for rotational MOC strips."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import cos, hypot, isfinite, sin
from typing import Sequence

from exhaust_plume.models.moc.rotational_field import (
  MocRotationalCharacteristicFieldResult,
)

__all__ = (
  'MOC_ROTATIONAL_STREAMLINE_ENTROPY_TRANSPORT_OPERATOR_ID',
  'MocRotationalStreamlineAudit',
  'MocRotationalStreamlineAuditStatus',
  'MocRotationalStreamlineTrace',
  'MocRotationalStreamlineTraceStatus',
  'measure_moc_rotational_streamline_entropy_transport',
)

MOC_ROTATIONAL_STREAMLINE_ENTROPY_TRANSPORT_OPERATOR_ID = (
  'op.moc.rotational-streamline-entropy-transport-audit'
)
_MINIMUM_TRACE_POSITION_TOLERANCE_MULTIPLIER = 10.0
_MINIMUM_TRACE_STEP_FRACTION = 1.0e-3


Point = tuple[float, float]


class MocRotationalStreamlineTraceStatus(str, Enum):
  """Outcome for one material path traced through the open field mesh."""

  EXITED_OPEN_FIELD = 'exited-open-field'
  INVALID_START = 'invalid-start'
  NONPOSITIVE_AXIAL_VELOCITY = 'nonpositive-axial-velocity'
  INSUFFICIENT_PATH_LENGTH = 'insufficient-measurable-path-length'
  STEP_LIMIT = 'step-limit'
  GEOMETRY_FAILURE = 'geometry-failure'
####


class MocRotationalStreamlineAuditStatus(str, Enum):
  """Overall outcome of the independent streamline transport replay."""

  SEGMENT_TRANSPORT_VERIFIED = 'observed-segment-entropy-transport-verified'
  ENTROPY_TRANSPORT_FAILURE = 'observed-segment-entropy-transport-failure'
  PARTIAL_FIELD_COVERAGE = 'partial-open-field-streamline-coverage'
  INVALID_INPUT = 'invalid_input'
  GEOMETRY_FAILURE = 'streamline-audit-geometry-failure'
####


@dataclass(frozen=True, slots=True)
class MocRotationalStreamlineTrace:
  """One shock-origin path sampled through the available open strip."""

  shock_sample_index: int
  start_point_m: Point
  end_point_m: Point
  path_points_m: tuple[Point, ...]
  entropy_over_R_samples: tuple[float, ...]
  maximum_absolute_entropy_drift_over_R: float | None
  minimum_required_path_length_m: float
  status: MocRotationalStreamlineTraceStatus
  message: str = ''

  @property
  def completed(self) -> bool:
    """Whether the trace exits the mesh after a measurable path segment."""

    return self.status is MocRotationalStreamlineTraceStatus.EXITED_OPEN_FIELD
  ####

  @property
  def trace_length_m(self) -> float:
    return sum(
      hypot(second[0] - first[0], second[1] - first[1])
      for first, second in zip(self.path_points_m, self.path_points_m[1:])
    )
  ####
####


@dataclass(frozen=True, slots=True)
class MocRotationalStreamlineAudit:
  """Independent entropy replay over traced portions of the open strip."""

  status: MocRotationalStreamlineAuditStatus
  field: MocRotationalCharacteristicFieldResult | None
  traces: tuple[MocRotationalStreamlineTrace, ...]
  entropy_tolerance_over_R: float
  maximum_absolute_entropy_drift_over_R: float | None
  all_requested_traces_completed: bool
  observed_segment_entropy_invariance_verified: bool
  full_physical_streamline_coverage_verified: bool = False
  physical_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  @property
  def audit_completed(self) -> bool:
    return bool(
      self.all_requested_traces_completed
      and self.traces
      and all(trace.completed for trace in self.traces)
    )
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'operator_id': MOC_ROTATIONAL_STREAMLINE_ENTROPY_TRANSPORT_OPERATOR_ID,
      'status': self.status.value,
      'audit_completed': self.audit_completed,
      'trace_count': len(self.traces),
      'completed_trace_count': sum(trace.completed for trace in self.traces),
      'minimum_required_path_length_m': (
        min(
          (trace.minimum_required_path_length_m for trace in self.traces),
          default=None,
        )
      ),
      'entropy_tolerance_over_R': self.entropy_tolerance_over_R,
      'maximum_absolute_entropy_drift_over_R': (
        self.maximum_absolute_entropy_drift_over_R
      ),
      'field_maximum_geometry_update_residual_m': (
        None
        if self.field is None
        else self.field.maximum_geometry_update_residual_m
      ),
      'field_maximum_state_update_residual': (
        None if self.field is None else self.field.maximum_state_update_residual
      ),
      'all_requested_traces_completed': self.all_requested_traces_completed,
      'observed_segment_entropy_invariance_verified': (
        self.observed_segment_entropy_invariance_verified
      ),
      'full_physical_streamline_coverage_verified': (
        self.full_physical_streamline_coverage_verified
      ),
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'traces': [
        {
          'shock_sample_index': trace.shock_sample_index,
          'start_point_m': list(trace.start_point_m),
          'end_point_m': list(trace.end_point_m),
          'path_sample_count': len(trace.path_points_m),
          'trace_length_m': trace.trace_length_m,
          'maximum_absolute_entropy_drift_over_R': (
            trace.maximum_absolute_entropy_drift_over_R
          ),
          'status': trace.status.value,
          'message': trace.message,
        }
        for trace in self.traces
      ],
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class _Triangle:
  points: tuple[Point, Point, Point]
  velocity_u: tuple[float, float, float]
  velocity_v: tuple[float, float, float]
  entropy_over_R: tuple[float, float, float]
####


def _coordinate_key(point: Sequence[float], tolerance_m: float) -> tuple[int, int]:
  return round(float(point[0]) / tolerance_m), round(float(point[1]) / tolerance_m)
####


def _cross(first: Point, second: Point) -> float:
  return first[0] * second[1] - first[1] * second[0]
####


def _barycentric_weights(
    point: Point,
    triangle: _Triangle,
    *,
    tolerance: float,
) -> tuple[float, float, float] | None:
  first, second, third = triangle.points
  edge_first = (second[0] - first[0], second[1] - first[1])
  edge_second = (third[0] - first[0], third[1] - first[1])
  offset = (point[0] - first[0], point[1] - first[1])
  denominator = _cross(edge_first, edge_second)
  if abs(denominator) <= 1.0e-20:
    return None
  ####
  weight_second = _cross(offset, edge_second) / denominator
  weight_third = _cross(edge_first, offset) / denominator
  weight_first = 1.0 - weight_second - weight_third
  weights = (weight_first, weight_second, weight_third)
  if min(weights) < -tolerance or max(weights) > 1.0 + tolerance:
    return None
  ####
  return weights
####


def _sample_field(
    point: Point,
    triangles: tuple[_Triangle, ...],
    *,
    barycentric_tolerance: float,
) -> tuple[float, float, float] | None:
  for triangle in triangles:
    weights = _barycentric_weights(
      point,
      triangle,
      tolerance=barycentric_tolerance,
    )
    if weights is None:
      continue
    ####
    velocity_u = sum(
      weight * value
      for weight, value in zip(weights, triangle.velocity_u, strict=True)
    )
    velocity_v = sum(
      weight * value
      for weight, value in zip(weights, triangle.velocity_v, strict=True)
    )
    entropy = sum(
      weight * value
      for weight, value in zip(weights, triangle.entropy_over_R, strict=True)
    )
    return velocity_u, velocity_v, entropy
  ####
  return None
####


def _build_triangles(
    field: MocRotationalCharacteristicFieldResult,
    *,
    coordinate_tolerance_m: float,
) -> tuple[_Triangle, ...]:
  states_by_key: dict[tuple[int, int], tuple[float, float, float]] = {}
  for front in field.fronts:
    for state in front:
      key = _coordinate_key((state.x_m, state.y_m), coordinate_tolerance_m)
      values = (
        cos(state.theta_rad),
        sin(state.theta_rad),
        state.entropy_over_R,
      )
      previous = states_by_key.get(key)
      if previous is not None and any(
        abs(first - second) > 1.0e-9
        for first, second in zip(previous, values, strict=True)
      ):
        raise ValueError('coincident field vertices carry inconsistent states')
      ####
      states_by_key[key] = values
    ####
  ####

  triangles: list[_Triangle] = []
  for cell in field.cells:
    vertices = tuple(tuple(float(value) for value in point) for point in cell.vertices_xr_m)
    if len(vertices) not in (3, 4):
      raise ValueError('field cells must be triangular or quadrilateral')
    ####
    indices = (
      ((0, 1, 2),)
      if len(vertices) == 3
      else ((0, 1, 2), (0, 2, 3))
    )
    for triangle_indices in indices:
      points = tuple(vertices[index] for index in triangle_indices)
      samples = tuple(
        states_by_key.get(_coordinate_key(point, coordinate_tolerance_m))
        for point in points
      )
      if any(sample is None for sample in samples):
        raise ValueError('field mesh vertex has no retained characteristic state')
      ####
      resolved = tuple(sample for sample in samples if sample is not None)
      triangles.append(
        _Triangle(
          points=points,  # type: ignore[arg-type]
          velocity_u=tuple(sample[0] for sample in resolved),  # type: ignore[arg-type]
          velocity_v=tuple(sample[1] for sample in resolved),  # type: ignore[arg-type]
          entropy_over_R=tuple(sample[2] for sample in resolved),  # type: ignore[arg-type]
        )
      )
    ####
  ####
  if not triangles:
    raise ValueError('rotational field has no cells to trace')
  ####
  return tuple(triangles)
####


def _trace_one(
    shock_sample_index: int,
    start: Point,
    entropy_seed: float,
    triangles: tuple[_Triangle, ...],
    *,
    step_size_m: float,
    maximum_steps: int,
    position_tolerance_m: float,
    minimum_trace_length_m: float,
    barycentric_tolerance: float,
) -> MocRotationalStreamlineTrace:
  path = [start]
  first_sample = _sample_field(
    start,
    triangles,
    barycentric_tolerance=barycentric_tolerance,
  )
  if first_sample is None:
    return MocRotationalStreamlineTrace(
      shock_sample_index=shock_sample_index,
      start_point_m=start,
      end_point_m=start,
      path_points_m=tuple(path),
      entropy_over_R_samples=(),
      maximum_absolute_entropy_drift_over_R=None,
      minimum_required_path_length_m=minimum_trace_length_m,
      status=MocRotationalStreamlineTraceStatus.INVALID_START,
      message='shock sample is outside the triangulated field',
    )
  ####
  entropy_samples = [first_sample[2]]
  current = start
  maximum_drift = abs(first_sample[2] - entropy_seed)
  x_max = max(point[0] for triangle in triangles for point in triangle.points)

  def trace_result(
      status: MocRotationalStreamlineTraceStatus,
      message: str,
  ) -> MocRotationalStreamlineTrace:
    trace_length = sum(
      hypot(second[0] - first[0], second[1] - first[1])
      for first, second in zip(path, path[1:])
    )
    if (
      status is MocRotationalStreamlineTraceStatus.EXITED_OPEN_FIELD
      and trace_length < minimum_trace_length_m
    ):
      status = MocRotationalStreamlineTraceStatus.INSUFFICIENT_PATH_LENGTH
      message = (
        f'{message}; traced length {trace_length:.6g} m is below the '
        f'measurable-segment threshold {minimum_trace_length_m:.6g} m'
      )
    ####
    return MocRotationalStreamlineTrace(
      shock_sample_index=shock_sample_index,
      start_point_m=start,
      end_point_m=current,
      path_points_m=tuple(path),
      entropy_over_R_samples=tuple(entropy_samples),
      maximum_absolute_entropy_drift_over_R=maximum_drift,
      minimum_required_path_length_m=minimum_trace_length_m,
      status=status,
      message=message,
    )
  ####

  for _step_index in range(maximum_steps):
    sample = _sample_field(
      current,
      triangles,
      barycentric_tolerance=barycentric_tolerance,
    )
    if sample is None:
      return trace_result(
        MocRotationalStreamlineTraceStatus.GEOMETRY_FAILURE,
        'trace left the mesh between accepted integration steps',
      )
    ####
    velocity_u, velocity_v, _entropy = sample
    if velocity_u <= 1.0e-12:
      return trace_result(
        MocRotationalStreamlineTraceStatus.NONPOSITIVE_AXIAL_VELOCITY,
        'streamline has no positive downstream velocity component',
      )
    ####
    remaining = x_max - current[0]
    if remaining <= position_tolerance_m:
      return trace_result(
        MocRotationalStreamlineTraceStatus.EXITED_OPEN_FIELD,
        'streamline reached the downstream extent of the open field',
      )
    ####
    step = min(step_size_m, remaining)
    slope_start = velocity_v / velocity_u
    midpoint = (
      current[0] + 0.5 * step,
      current[1] + 0.5 * step * slope_start,
    )
    midpoint_sample = _sample_field(
      midpoint,
      triangles,
      barycentric_tolerance=barycentric_tolerance,
    )
    if midpoint_sample is None:
      low = 0.0
      high = 0.5
      boundary_sample = sample
      for _ in range(48):
        fraction = 0.5 * (low + high)
        probe = (
          current[0] + fraction * step,
          current[1] + fraction * step * slope_start,
        )
        probe_sample = _sample_field(
          probe,
          triangles,
          barycentric_tolerance=barycentric_tolerance,
        )
        if probe_sample is None:
          high = fraction
        else:
          low = fraction
          boundary_sample = probe_sample
        ####
      ####
      if low * step <= position_tolerance_m:
        return trace_result(
          MocRotationalStreamlineTraceStatus.GEOMETRY_FAILURE,
          'streamline immediately exits the open mesh at its current point',
        )
      ####
      current = (
        current[0] + low * step,
        current[1] + low * step * slope_start,
      )
      path.append(current)
      entropy_samples.append(boundary_sample[2])
      maximum_drift = max(maximum_drift, abs(boundary_sample[2] - entropy_seed))
      return trace_result(
        MocRotationalStreamlineTraceStatus.EXITED_OPEN_FIELD,
        'streamline reached an edge of the open characteristic mesh',
      )
    ####
    midpoint_u, midpoint_v, _midpoint_entropy = midpoint_sample
    if midpoint_u <= 1.0e-12:
      return trace_result(
        MocRotationalStreamlineTraceStatus.NONPOSITIVE_AXIAL_VELOCITY,
        'streamline midpoint has no positive downstream velocity component',
      )
    ####
    slope_midpoint = midpoint_v / midpoint_u
    endpoint = (current[0] + step, current[1] + step * slope_midpoint)
    endpoint_sample = _sample_field(
      endpoint,
      triangles,
      barycentric_tolerance=barycentric_tolerance,
    )
    if endpoint_sample is None:
      low = 0.0
      high = 1.0
      boundary_sample = sample
      for _ in range(48):
        fraction = 0.5 * (low + high)
        probe = (
          current[0] + fraction * step,
          current[1] + fraction * step * slope_midpoint,
        )
        probe_sample = _sample_field(
          probe,
          triangles,
          barycentric_tolerance=barycentric_tolerance,
        )
        if probe_sample is None:
          high = fraction
        else:
          low = fraction
          boundary_sample = probe_sample
        ####
      ####
      if low * step > position_tolerance_m:
        current = (
          current[0] + low * step,
          current[1] + low * step * slope_midpoint,
        )
        path.append(current)
        entropy_samples.append(boundary_sample[2])
        maximum_drift = max(maximum_drift, abs(boundary_sample[2] - entropy_seed))
      ####
      return trace_result(
        MocRotationalStreamlineTraceStatus.EXITED_OPEN_FIELD,
        'streamline reached an edge of the open characteristic mesh',
      )
    ####
    current = endpoint
    path.append(current)
    entropy_samples.append(endpoint_sample[2])
    maximum_drift = max(maximum_drift, abs(endpoint_sample[2] - entropy_seed))
  ####
  return trace_result(
    MocRotationalStreamlineTraceStatus.STEP_LIMIT,
    'streamline reached the configured integration step limit',
  )
####


def measure_moc_rotational_streamline_entropy_transport(
    field: MocRotationalCharacteristicFieldResult,
    *,
    entropy_tolerance_over_R: float = 1.0e-8,
    coordinate_tolerance_m: float = 1.0e-10,
    position_tolerance_m: float = 1.0e-10,
    maximum_step_m: float | None = None,
    maximum_steps_per_trace: int = 10000,
    barycentric_tolerance: float = 1.0e-9,
) -> MocRotationalStreamlineAudit:
  """Trace shock-origin streamlines and independently replay entropy drift.

  Velocity direction and entropy are reconstructed from the triangulated
  characteristic states. The audit reports only the streamline segments
  covered by the currently available open mesh; it never claims full plume
  coverage or physical closure. A trace is considered complete only when its
  mesh-edge path is at least
  ``max(10 * position_tolerance_m, 1e-3 * integration_step_m)``.
  """

  if not isinstance(field, MocRotationalCharacteristicFieldResult) or not field.converged:
    return MocRotationalStreamlineAudit(
      status=MocRotationalStreamlineAuditStatus.INVALID_INPUT,
      field=field if isinstance(field, MocRotationalCharacteristicFieldResult) else None,
      traces=(),
      entropy_tolerance_over_R=float(entropy_tolerance_over_R),
      maximum_absolute_entropy_drift_over_R=None,
      all_requested_traces_completed=False,
      observed_segment_entropy_invariance_verified=False,
      message='streamline audit requires a converged open rotational field',
    )
  ####
  for name, value in (
    ('entropy_tolerance_over_R', entropy_tolerance_over_R),
    ('coordinate_tolerance_m', coordinate_tolerance_m),
    ('position_tolerance_m', position_tolerance_m),
    ('barycentric_tolerance', barycentric_tolerance),
  ):
    if not isfinite(float(value)) or value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####
  if maximum_step_m is not None and (
    not isfinite(float(maximum_step_m)) or maximum_step_m <= 0.0
  ):
    raise ValueError('maximum_step_m must be finite and positive when supplied')
  ####
  if (
    isinstance(maximum_steps_per_trace, bool)
    or not isinstance(maximum_steps_per_trace, int)
    or maximum_steps_per_trace < 1
  ):
    raise ValueError('maximum_steps_per_trace must be a positive integer')
  ####
  if len(field.initial_front) < 2 or not field.cells:
    return MocRotationalStreamlineAudit(
      status=MocRotationalStreamlineAuditStatus.INVALID_INPUT,
      field=field,
      traces=(),
      entropy_tolerance_over_R=float(entropy_tolerance_over_R),
      maximum_absolute_entropy_drift_over_R=None,
      all_requested_traces_completed=False,
      observed_segment_entropy_invariance_verified=False,
      message='rotational field has no shock origins or mesh cells',
    )
  ####
  if not field.fronts or field.fronts[0] != field.initial_front:
    return MocRotationalStreamlineAudit(
      status=MocRotationalStreamlineAuditStatus.INVALID_INPUT,
      field=field,
      traces=(),
      entropy_tolerance_over_R=float(entropy_tolerance_over_R),
      maximum_absolute_entropy_drift_over_R=None,
      all_requested_traces_completed=False,
      observed_segment_entropy_invariance_verified=False,
      message='initial shock front is not bound to the first mesh front',
    )
  ####

  try:
    triangles = _build_triangles(
      field,
      coordinate_tolerance_m=coordinate_tolerance_m,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocRotationalStreamlineAudit(
      status=MocRotationalStreamlineAuditStatus.GEOMETRY_FAILURE,
      field=field,
      traces=(),
      entropy_tolerance_over_R=float(entropy_tolerance_over_R),
      maximum_absolute_entropy_drift_over_R=None,
      all_requested_traces_completed=False,
      observed_segment_entropy_invariance_verified=False,
      message=f'rotational field triangulation failed: {error}',
    )
  ####
  positive_x_spans = tuple(
    max(point[0] for point in triangle.points)
    - min(point[0] for point in triangle.points)
    for triangle in triangles
    if max(point[0] for point in triangle.points)
    - min(point[0] for point in triangle.points)
    > position_tolerance_m
  )
  if not positive_x_spans:
    return MocRotationalStreamlineAudit(
      status=MocRotationalStreamlineAuditStatus.GEOMETRY_FAILURE,
      field=field,
      traces=(),
      entropy_tolerance_over_R=float(entropy_tolerance_over_R),
      maximum_absolute_entropy_drift_over_R=None,
      all_requested_traces_completed=False,
      observed_segment_entropy_invariance_verified=False,
      message='rotational field has no downstream extent for streamline integration',
    )
  ####
  step_size = (
    float(maximum_step_m)
    if maximum_step_m is not None
    else 0.25 * min(positive_x_spans)
  )
  minimum_trace_length = max(
    _MINIMUM_TRACE_POSITION_TOLERANCE_MULTIPLIER * position_tolerance_m,
    _MINIMUM_TRACE_STEP_FRACTION * step_size,
  )
  traces = tuple(
    _trace_one(
      sample_index,
      (state.x_m, state.y_m),
      state.entropy_over_R,
      triangles,
      step_size_m=step_size,
      maximum_steps=maximum_steps_per_trace,
      position_tolerance_m=position_tolerance_m,
      minimum_trace_length_m=minimum_trace_length,
      barycentric_tolerance=barycentric_tolerance,
    )
    for sample_index, state in enumerate(field.initial_front)
  )
  all_completed = bool(traces) and all(trace.completed for trace in traces)
  maximum_drift = max(
    (
      trace.maximum_absolute_entropy_drift_over_R
      for trace in traces
      if trace.maximum_absolute_entropy_drift_over_R is not None
    ),
    default=None,
  )
  observed_transport_verified = bool(
    all_completed
    and all(len(trace.path_points_m) >= 2 for trace in traces)
    and maximum_drift is not None
    and maximum_drift <= entropy_tolerance_over_R
  )
  if not all_completed:
    status = MocRotationalStreamlineAuditStatus.PARTIAL_FIELD_COVERAGE
    if any(
      trace.status is MocRotationalStreamlineTraceStatus.INSUFFICIENT_PATH_LENGTH
      for trace in traces
    ):
      message = 'one or more mesh-edge paths are shorter than the measurable-segment threshold'
    else:
      message = 'one or more shock-origin paths did not reach a mesh edge'
    ####
  elif (
    any(len(trace.path_points_m) < 2 for trace in traces)
    or maximum_drift is None
  ):
    status = MocRotationalStreamlineAuditStatus.PARTIAL_FIELD_COVERAGE
    message = 'one or more completed traces contain no measurable path segment'
  elif maximum_drift is not None and maximum_drift > entropy_tolerance_over_R:
    status = MocRotationalStreamlineAuditStatus.ENTROPY_TRANSPORT_FAILURE
    message = 'replayed material streamlines exceed the entropy-invariance tolerance'
  else:
    status = MocRotationalStreamlineAuditStatus.SEGMENT_TRANSPORT_VERIFIED
    message = (
      'entropy invariance holds on every traced segment inside the open mesh; '
      'full physical streamline coverage is not established'
    )
  ####
  return MocRotationalStreamlineAudit(
    status=status,
    field=field,
    traces=traces,
    entropy_tolerance_over_R=float(entropy_tolerance_over_R),
    maximum_absolute_entropy_drift_over_R=maximum_drift,
    all_requested_traces_completed=all_completed,
    observed_segment_entropy_invariance_verified=observed_transport_verified,
    message=message,
  )
####
