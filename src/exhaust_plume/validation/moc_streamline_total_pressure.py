"""Independent total-pressure transport audit along retained MOC streamlines.

For the calorically perfect, adiabatic, shock-free field between a fitted
shock and the retained downstream mesh boundary, each streamline must retain
its own post-shock total pressure. Different streamlines may carry different
total pressures. This measurement traces the interpolated flow direction and
compares each sampled pressure with that streamline's exact shock sample. It
also checks total pressure along the validated tangent ambient boundary, which
is itself one streamline.

The audit checks one necessary entropy-transport invariant. The MOC state does
not carry dimensional total temperature, so a passing result is not by itself
a complete entropy or Euler-closure proof.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import cos, hypot, isfinite, log, tan
from typing import Any, Sequence

from exhaust_plume.models.moc.physical_cell import (
  MocPhysicalPostShockFieldResult,
)

__all__ = (
  'MOC_STREAMLINE_TOTAL_PRESSURE_TRANSPORT_OPERATOR_ID',
  'MocStreamlineTotalPressureTransportStatus',
  'MocStreamlineTotalPressureTrace',
  'MocStreamlineTotalPressureTransportAudit',
  'measure_moc_streamline_total_pressure_transport',
)

MOC_STREAMLINE_TOTAL_PRESSURE_TRANSPORT_OPERATOR_ID = (
  'op.moc.euler-streamline-total-pressure-transport-audit'
)


class MocStreamlineTotalPressureTransportStatus(str, Enum):
  """Outcome of the bounded streamline transport measurement."""

  VERIFIED = 'verified_streamline_total_pressure_transport'
  INVALID_INPUT = 'invalid_input'
  FIELD_UNAVAILABLE = 'streamline_transport_field_unavailable'
  TRACE_FAILURE = 'streamline_transport_trace_failure'
  TRANSPORT_FAILURE = 'streamline_total_pressure_transport_failure'
####


@dataclass(frozen=True, slots=True)
class MocStreamlineTotalPressureTrace:
  """Transport evidence for one exact post-shock sample lineage."""

  source_sample_index: int
  source_total_pressure_Pa: float
  sample_count: int
  trace_length_m: float
  maximum_absolute_log_pressure_residual: float | None
  signed_terminal_log_pressure_residual: float | None
  terminal_total_pressure_Pa: float | None
  terminal_point_m: tuple[float, float] | None
  terminal_boundary_kind: str | None
  completed_to_mesh_boundary: bool
  verified: bool
  message: str = ''

  def __post_init__(self) -> None:
    if (
      isinstance(self.source_sample_index, bool)
      or not isinstance(self.source_sample_index, int)
      or self.source_sample_index < 0
    ):
      raise ValueError('source_sample_index must be a nonnegative integer')
    ####
    if (
      isinstance(self.sample_count, bool)
      or not isinstance(self.sample_count, int)
      or self.sample_count < 0
    ):
      raise ValueError('sample_count must be a nonnegative integer')
    ####
    for name in ('source_total_pressure_Pa', 'trace_length_m'):
      value = float(getattr(self, name))
      if not isfinite(value) or (name.endswith('_Pa') and value <= 0.0) or value < 0.0:
        raise ValueError(f'{name} must be finite and nonnegative')
      ####
      object.__setattr__(self, name, value)
    ####
    for name in (
      'maximum_absolute_log_pressure_residual',
      'signed_terminal_log_pressure_residual',
      'terminal_total_pressure_Pa',
    ):
      value = getattr(self, name)
      if value is None:
        continue
      ####
      numeric = float(value)
      if not isfinite(numeric):
        raise ValueError(f'{name} must be finite when supplied')
      ####
      if name == 'maximum_absolute_log_pressure_residual' and numeric < 0.0:
        raise ValueError(f'{name} must be nonnegative')
      ####
      if name == 'terminal_total_pressure_Pa' and numeric <= 0.0:
        raise ValueError(f'{name} must be positive')
      ####
      object.__setattr__(self, name, numeric)
    ####
    if self.terminal_point_m is not None:
      point = tuple(float(value) for value in self.terminal_point_m)
      if len(point) != 2 or any(not isfinite(value) for value in point):
        raise ValueError('terminal_point_m must contain two finite coordinates')
      ####
      object.__setattr__(self, 'terminal_point_m', point)
    ####
    if not isinstance(self.completed_to_mesh_boundary, bool):
      raise TypeError('completed_to_mesh_boundary must be a bool')
    ####
    if not isinstance(self.verified, bool):
      raise TypeError('verified must be a bool')
    ####
    if self.verified and (
      not self.completed_to_mesh_boundary
      or self.terminal_boundary_kind is None
      or self.maximum_absolute_log_pressure_residual is None
      or self.signed_terminal_log_pressure_residual is None
    ):
      raise ValueError('a verified trace requires a complete bounded pressure path')
    ####
    if self.terminal_boundary_kind is not None:
      object.__setattr__(
        self,
        'terminal_boundary_kind',
        str(self.terminal_boundary_kind),
      )
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'source_sample_index': self.source_sample_index,
      'source_total_pressure_Pa': self.source_total_pressure_Pa,
      'sample_count': self.sample_count,
      'trace_length_m': self.trace_length_m,
      'maximum_absolute_log_pressure_residual': (
        self.maximum_absolute_log_pressure_residual
      ),
      'signed_terminal_log_pressure_residual': (
        self.signed_terminal_log_pressure_residual
      ),
      'terminal_total_pressure_Pa': self.terminal_total_pressure_Pa,
      'terminal_point_m': self.terminal_point_m,
      'terminal_boundary_kind': self.terminal_boundary_kind,
      'completed_to_mesh_boundary': self.completed_to_mesh_boundary,
      'verified': self.verified,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocStreamlineTotalPressureTransportAudit:
  """Bounded shock, ambient, and symmetry-streamline pressure evidence."""

  status: MocStreamlineTotalPressureTransportStatus
  field_status: str | None
  shock_sample_count: int
  skipped_singular_attachment_indices: tuple[int, ...]
  traces: tuple[MocStreamlineTotalPressureTrace, ...]
  cross_streamline_log_pressure_spread: float | None
  maximum_absolute_log_pressure_residual: float | None
  ambient_boundary_streamline_log_pressure_spread: float | None
  maximum_absolute_ambient_boundary_streamline_log_pressure_residual: float | None
  pressure_tolerance: float
  maximum_step_m: float
  minimum_step_m: float
  message: str = ''
  operator_id: str = MOC_STREAMLINE_TOTAL_PRESSURE_TRANSPORT_OPERATOR_ID
  centerline_boundary_streamline_log_pressure_spread: float | None = None
  maximum_absolute_centerline_boundary_streamline_log_pressure_residual: float | None = None

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocStreamlineTotalPressureTransportStatus):
      raise TypeError(
        'status must be a MocStreamlineTotalPressureTransportStatus'
      )
    ####
    for name in ('shock_sample_count',):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    skipped = tuple(self.skipped_singular_attachment_indices)
    if any(
      isinstance(index, bool) or not isinstance(index, int) or index < 0
      for index in skipped
    ):
      raise ValueError(
        'skipped_singular_attachment_indices must contain nonnegative integers'
      )
    ####
    object.__setattr__(self, 'skipped_singular_attachment_indices', skipped)
    traces = tuple(self.traces)
    if any(not isinstance(trace, MocStreamlineTotalPressureTrace) for trace in traces):
      raise TypeError('traces must contain MocStreamlineTotalPressureTrace values')
    ####
    object.__setattr__(self, 'traces', traces)
    for name in (
      'cross_streamline_log_pressure_spread',
      'maximum_absolute_log_pressure_residual',
      'ambient_boundary_streamline_log_pressure_spread',
      'maximum_absolute_ambient_boundary_streamline_log_pressure_residual',
      'centerline_boundary_streamline_log_pressure_spread',
      'maximum_absolute_centerline_boundary_streamline_log_pressure_residual',
    ):
      value = getattr(self, name)
      if value is None:
        continue
      ####
      numeric = float(value)
      if not isfinite(numeric) or numeric < 0.0:
        raise ValueError(f'{name} must be finite and nonnegative')
      ####
      object.__setattr__(self, name, numeric)
    ####
    for name in ('pressure_tolerance', 'maximum_step_m', 'minimum_step_m'):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    if self.minimum_step_m >= self.maximum_step_m:
      raise ValueError('minimum_step_m must be smaller than maximum_step_m')
    ####
    if (
      self.status is MocStreamlineTotalPressureTransportStatus.VERIFIED
      and (
        not traces
        or any(not trace.verified for trace in traces)
        or (
          self.maximum_absolute_ambient_boundary_streamline_log_pressure_residual
          is None
        )
        or (
          self.maximum_absolute_ambient_boundary_streamline_log_pressure_residual
          > self.pressure_tolerance
        )
        or (
          self.maximum_absolute_centerline_boundary_streamline_log_pressure_residual
          is None
        )
        or (
          self.maximum_absolute_centerline_boundary_streamline_log_pressure_residual
          > self.pressure_tolerance
        )
      )
    ):
      raise ValueError(
        'a verified audit requires complete shock, ambient-boundary, and '
        'centerline streamline total-pressure conservation'
      )
    ####
    if self.field_status is not None:
      object.__setattr__(self, 'field_status', str(self.field_status))
    ####
    operator = str(self.operator_id)
    if not operator:
      raise ValueError('operator_id must be non-empty')
    ####
    object.__setattr__(self, 'operator_id', operator)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return self.status is MocStreamlineTotalPressureTransportStatus.VERIFIED
  ####

  @property
  def total_pressure_transport_verified(self) -> bool:
    return bool(
      self.converged
      and self.traces
      and all(trace.verified for trace in self.traces)
      and self.ambient_boundary_streamline_verified
      and self.centerline_boundary_streamline_verified
    )
  ####

  @property
  def ambient_boundary_streamline_verified(self) -> bool:
    residual = (
      self.maximum_absolute_ambient_boundary_streamline_log_pressure_residual
    )
    return bool(
      residual is not None
      and residual <= self.pressure_tolerance
    )
  ####

  @property
  def centerline_boundary_streamline_verified(self) -> bool:
    residual = (
      self.maximum_absolute_centerline_boundary_streamline_log_pressure_residual
    )
    return bool(
      residual is not None
      and residual <= self.pressure_tolerance
    )
  ####

  @property
  def physical_closure_verified(self) -> bool:
    return False
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    return True
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  @property
  def terminal_cross_streamline_log_pressure_spread(self) -> float | None:
    """Return the pressure spread remaining across completed exits."""

    if not self.traces or any(
      trace.terminal_total_pressure_Pa is None for trace in self.traces
    ):
      return None
    ####
    terminal_log_pressures = tuple(
      log(float(trace.terminal_total_pressure_Pa))
      for trace in self.traces
      if trace.terminal_total_pressure_Pa is not None
    )
    return max(terminal_log_pressures) - min(terminal_log_pressures)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'operator_id': self.operator_id,
      'converged': self.converged,
      'total_pressure_transport_verified': self.total_pressure_transport_verified,
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'field_status': self.field_status,
      'shock_sample_count': self.shock_sample_count,
      'skipped_singular_attachment_indices': list(
        self.skipped_singular_attachment_indices
      ),
      'cross_streamline_log_pressure_spread': (
        self.cross_streamline_log_pressure_spread
      ),
      'ambient_boundary_streamline_log_pressure_spread': (
        self.ambient_boundary_streamline_log_pressure_spread
      ),
      'maximum_absolute_ambient_boundary_streamline_log_pressure_residual': (
        self.maximum_absolute_ambient_boundary_streamline_log_pressure_residual
      ),
      'ambient_boundary_streamline_verified': (
        self.ambient_boundary_streamline_verified
      ),
      'centerline_boundary_streamline_log_pressure_spread': (
        self.centerline_boundary_streamline_log_pressure_spread
      ),
      'maximum_absolute_centerline_boundary_streamline_log_pressure_residual': (
        self.maximum_absolute_centerline_boundary_streamline_log_pressure_residual
      ),
      'centerline_boundary_streamline_verified': (
        self.centerline_boundary_streamline_verified
      ),
      'terminal_cross_streamline_log_pressure_spread': (
        self.terminal_cross_streamline_log_pressure_spread
      ),
      'maximum_absolute_log_pressure_residual': (
        self.maximum_absolute_log_pressure_residual
      ),
      'pressure_tolerance': self.pressure_tolerance,
      'maximum_step_m': self.maximum_step_m,
      'minimum_step_m': self.minimum_step_m,
      'traces': [trace.as_report() for trace in self.traces],
      'message': self.message,
    }
  ####
####


def _point_to_segment_distance(
  point: tuple[float, float],
  first: tuple[float, float],
  second: tuple[float, float],
) -> float:
  dx = second[0] - first[0]
  dy = second[1] - first[1]
  length_squared = dx * dx + dy * dy
  if length_squared <= 0.0:
    return hypot(point[0] - first[0], point[1] - first[1])
  ####
  fraction = max(
    0.0,
    min(
      1.0,
      ((point[0] - first[0]) * dx + (point[1] - first[1]) * dy)
      / length_squared,
    ),
  )
  return hypot(
    point[0] - (first[0] + fraction * dx),
    point[1] - (first[1] + fraction * dy),
  )
####


def _polyline_distance(
  point: tuple[float, float],
  polyline: Sequence[tuple[float, float]],
) -> float:
  if len(polyline) == 1:
    return hypot(point[0] - polyline[0][0], point[1] - polyline[0][1])
  ####
  return min(
    (
      _point_to_segment_distance(point, first, second)
      for first, second in zip(polyline, polyline[1:])
    ),
    default=float('inf'),
  )
####


def _terminal_boundary_kind(
  field: MocPhysicalPostShockFieldResult,
  point: tuple[float, float],
  *,
  tolerance_m: float,
) -> str | None:
  boundaries: list[tuple[str, tuple[tuple[float, float], ...]]] = [
    ('shock', tuple(field.shock_boundary_points_m)),
    ('ambient', tuple(field.ambient_boundary_points_m)),
    ('centerline', tuple(field.centerline_boundary_points_m)),
  ]
  if field.ambient_boundary_points_m and field.centerline_boundary_points_m:
    boundaries.append((
      'terminal_connector',
      (
        field.ambient_boundary_points_m[-1],
        field.centerline_boundary_points_m[-1],
      ),
    ))
  ####
  distances = tuple(
    (name, _polyline_distance(point, path))
    for name, path in boundaries
  )
  if not distances:
    return None
  ####
  name, distance = min(distances, key=lambda item: item[1])
  return name if distance <= tolerance_m else None
####


def _trace_post_shock_streamline(
  field: MocPhysicalPostShockFieldResult,
  source_index: int,
  *,
  pressure_tolerance: float,
  maximum_step_m: float,
  minimum_step_m: float,
  position_tolerance_m: float,
  maximum_steps: int,
) -> MocStreamlineTotalPressureTrace:
  start = field.shock_boundary_points_m[source_index]
  source_pressure = field.post_shock_boundary_total_pressure_Pa[source_index]
  message = 'streamline trace did not complete'
  x, y = start
  state = field.state_at(start, position_tolerance_m=position_tolerance_m)
  sampled_pressure = field.total_pressure_at(
    start,
    position_tolerance_m=position_tolerance_m,
  )
  if state is None or sampled_pressure is None:
    return MocStreamlineTotalPressureTrace(
      source_sample_index=source_index,
      source_total_pressure_Pa=source_pressure,
      sample_count=0,
      trace_length_m=0.0,
      maximum_absolute_log_pressure_residual=None,
      signed_terminal_log_pressure_residual=None,
      terminal_total_pressure_Pa=None,
      terminal_point_m=None,
      terminal_boundary_kind=None,
      completed_to_mesh_boundary=False,
      verified=False,
      message='bounded field sampler could not reproduce the shock sample',
    )
  ####
  initial_residual = log(sampled_pressure / source_pressure)
  max_residual = abs(initial_residual)
  sample_count = 1
  trace_length = 0.0
  step = maximum_step_m
  completed = False
  terminal_kind: str | None = None
  for _ in range(maximum_steps):
    theta = state.theta_rad
    if not isfinite(theta) or cos(theta) <= 1.0e-8:
      message = 'flow direction does not advance downstream in x'
      break
    ####
    slope = tan(theta)
    midpoint = (x + 0.5 * step, y + 0.5 * step * slope)
    midpoint_state = field.state_at(
      midpoint,
      position_tolerance_m=position_tolerance_m,
    )
    if midpoint_state is None:
      step *= 0.5
      if step < minimum_step_m:
        terminal_kind = _terminal_boundary_kind(
          field,
          (x, y),
          tolerance_m=10.0 * minimum_step_m,
        )
        completed = terminal_kind is not None
        message = (
          'trace reached a recognized retained mesh boundary'
          if completed
          else 'trace left the sampler away from a recognized field boundary'
        )
        break
      ####
      continue
    ####
    next_point = (
      x + step,
      y + step * tan(midpoint_state.theta_rad),
    )
    next_state = field.state_at(
      next_point,
      position_tolerance_m=position_tolerance_m,
    )
    if next_state is None:
      step *= 0.5
      if step < minimum_step_m:
        terminal_kind = _terminal_boundary_kind(
          field,
          (x, y),
          tolerance_m=10.0 * minimum_step_m,
        )
        completed = terminal_kind is not None
        message = (
          'trace reached a recognized retained mesh boundary'
          if completed
          else 'trace left the sampler away from a recognized field boundary'
        )
        break
      ####
      continue
    ####
    pressure = field.total_pressure_at(
      next_point,
      position_tolerance_m=position_tolerance_m,
    )
    if pressure is None or not isfinite(pressure) or pressure <= 0.0:
      message = 'bounded field sampler returned no positive pressure on trace'
      break
    ####
    trace_length += hypot(next_point[0] - x, next_point[1] - y)
    residual = log(pressure / source_pressure)
    max_residual = max(max_residual, abs(residual))
    sample_count += 1
    x, y = next_point
    state = next_state
    step = min(maximum_step_m, step * 1.25)
  else:
    message = 'trace exceeded maximum_steps before reaching a mesh boundary'
  ####
  terminal_point = (x, y)
  terminal_pressure = field.total_pressure_at(
    terminal_point,
    position_tolerance_m=position_tolerance_m,
  )
  terminal_residual = (
    None
    if terminal_pressure is None
    else log(terminal_pressure / source_pressure)
  )
  verified = bool(
    completed
    and terminal_pressure is not None
    and terminal_residual is not None
    and max_residual <= pressure_tolerance
  )
  if completed and not verified:
    message = (
      'bounded streamline total pressure changed beyond the declared '
      'transport tolerance'
    )
  ####
  return MocStreamlineTotalPressureTrace(
    source_sample_index=source_index,
    source_total_pressure_Pa=source_pressure,
    sample_count=sample_count,
    trace_length_m=trace_length,
    maximum_absolute_log_pressure_residual=max_residual,
    signed_terminal_log_pressure_residual=terminal_residual,
    terminal_total_pressure_Pa=terminal_pressure,
    terminal_point_m=terminal_point,
    terminal_boundary_kind=terminal_kind,
    completed_to_mesh_boundary=completed,
    verified=verified,
    message=message,
  )
####


def measure_moc_streamline_total_pressure_transport(
  field: MocPhysicalPostShockFieldResult,
  *,
  pressure_tolerance: float = 1.0e-8,
  maximum_step_m: float = 1.0e-2,
  minimum_step_m: float = 1.0e-8,
  position_tolerance_m: float = 1.0e-10,
  maximum_steps_per_streamline: int = 30_000,
) -> MocStreamlineTotalPressureTransportAudit:
  """Trace shock-seeded paths and audit both retained material boundaries.

  The shared shock/ambient attachment is skipped because its first wedge is
  singular and has no interior streamline seed. All other shock samples must
  produce complete traces to a recognized shock, ambient, centerline, or
  terminal-connector edge. Total pressure is compared with each trace's own
  shock sample; cross-streamline pressure differences are measured but are not
  themselves treated as transport error. The ambient boundary's total
  pressure must also remain constant along its tangent path. The reflected
  centerline is a symmetry streamline anchored at the shock endpoint and is
  checked against that endpoint's own total pressure.
  """

  try:
    pressure_limit = float(pressure_tolerance)
    step_limit = float(maximum_step_m)
    minimum_step = float(minimum_step_m)
    position_tolerance = float(position_tolerance_m)
  except (TypeError, ValueError):
    pressure_limit = 1.0e-8
    step_limit = 1.0e-2
    minimum_step = 1.0e-8
    position_tolerance = 1.0e-10
    return MocStreamlineTotalPressureTransportAudit(
      status=MocStreamlineTotalPressureTransportStatus.INVALID_INPUT,
      field_status=None,
      shock_sample_count=0,
      skipped_singular_attachment_indices=(),
      traces=(),
      cross_streamline_log_pressure_spread=None,
      maximum_absolute_log_pressure_residual=None,
      ambient_boundary_streamline_log_pressure_spread=None,
      maximum_absolute_ambient_boundary_streamline_log_pressure_residual=None,
      pressure_tolerance=pressure_limit,
      maximum_step_m=step_limit,
      minimum_step_m=minimum_step,
      message='transport tolerances must be numeric',
    )
  ####
  integer_valid = (
    isinstance(maximum_steps_per_streamline, int)
    and not isinstance(maximum_steps_per_streamline, bool)
    and maximum_steps_per_streamline > 0
  )
  if (
    not all(
      isfinite(value) and value > 0.0
      for value in (
        pressure_limit,
        step_limit,
        minimum_step,
        position_tolerance,
      )
    )
    or minimum_step >= step_limit
    or not integer_valid
  ):
    return MocStreamlineTotalPressureTransportAudit(
      status=MocStreamlineTotalPressureTransportStatus.INVALID_INPUT,
      field_status=None if not isinstance(field, MocPhysicalPostShockFieldResult) else field.status.value,
      shock_sample_count=0,
      skipped_singular_attachment_indices=(),
      traces=(),
      cross_streamline_log_pressure_spread=None,
      maximum_absolute_log_pressure_residual=None,
      ambient_boundary_streamline_log_pressure_spread=None,
      maximum_absolute_ambient_boundary_streamline_log_pressure_residual=None,
      pressure_tolerance=pressure_limit if isfinite(pressure_limit) and pressure_limit > 0.0 else 1.0e-8,
      maximum_step_m=step_limit if isfinite(step_limit) and step_limit > 0.0 else 1.0e-2,
      minimum_step_m=minimum_step if isfinite(minimum_step) and minimum_step > 0.0 else 1.0e-8,
      message='transport tolerances and maximum steps must be finite and positive',
    )
  ####
  if not isinstance(field, MocPhysicalPostShockFieldResult):
    return MocStreamlineTotalPressureTransportAudit(
      status=MocStreamlineTotalPressureTransportStatus.INVALID_INPUT,
      field_status=None,
      shock_sample_count=0,
      skipped_singular_attachment_indices=(),
      traces=(),
      cross_streamline_log_pressure_spread=None,
      maximum_absolute_log_pressure_residual=None,
      ambient_boundary_streamline_log_pressure_spread=None,
      maximum_absolute_ambient_boundary_streamline_log_pressure_residual=None,
      pressure_tolerance=pressure_limit,
      maximum_step_m=step_limit,
      minimum_step_m=minimum_step,
      message='field must be a MocPhysicalPostShockFieldResult',
    )
  ####
  shock_points = tuple(field.shock_boundary_points_m)
  source_states = tuple(field.post_shock_boundary_states)
  source_pressures = tuple(field.post_shock_boundary_total_pressure_Pa)
  if not (
    field.converged
    and field.state_sampling_available
    and len(shock_points) >= 3
    and len(shock_points) == len(source_states) == len(source_pressures)
    and all(isfinite(value) and value > 0.0 for value in source_pressures)
  ):
    return MocStreamlineTotalPressureTransportAudit(
      status=MocStreamlineTotalPressureTransportStatus.FIELD_UNAVAILABLE,
      field_status=field.status.value,
      shock_sample_count=len(shock_points),
      skipped_singular_attachment_indices=(),
      traces=(),
      cross_streamline_log_pressure_spread=None,
      maximum_absolute_log_pressure_residual=None,
      ambient_boundary_streamline_log_pressure_spread=None,
      maximum_absolute_ambient_boundary_streamline_log_pressure_residual=None,
      pressure_tolerance=pressure_limit,
      maximum_step_m=step_limit,
      minimum_step_m=minimum_step,
      message='field lacks a converged bounded sampler and aligned shock pressure data',
    )
  ####
  pressures = tuple(log(value) for value in source_pressures)
  cross_streamline_spread = max(pressures) - min(pressures)
  ambient_boundary_pressures = tuple(field.ambient_boundary.total_pressure_Pa)
  if (
    len(ambient_boundary_pressures) < 2
    or len(ambient_boundary_pressures) != len(field.ambient_boundary.points_m)
    or any(not isfinite(value) or value <= 0.0 for value in ambient_boundary_pressures)
  ):
    return MocStreamlineTotalPressureTransportAudit(
      status=MocStreamlineTotalPressureTransportStatus.FIELD_UNAVAILABLE,
      field_status=field.status.value,
      shock_sample_count=len(shock_points),
      skipped_singular_attachment_indices=(),
      traces=(),
      cross_streamline_log_pressure_spread=cross_streamline_spread,
      maximum_absolute_log_pressure_residual=None,
      ambient_boundary_streamline_log_pressure_spread=None,
      maximum_absolute_ambient_boundary_streamline_log_pressure_residual=None,
      pressure_tolerance=pressure_limit,
      maximum_step_m=step_limit,
      minimum_step_m=minimum_step,
      message=(
        'field lacks a complete positive-pressure ambient boundary for the '
        'free-streamline transport check'
      ),
    )
  ####
  ambient_boundary_log_pressures = tuple(
    log(value) for value in ambient_boundary_pressures
  )
  if hypot(
    shock_points[0][0] - field.ambient_boundary.points_m[0][0],
    shock_points[0][1] - field.ambient_boundary.points_m[0][1],
  ) > position_tolerance:
    return MocStreamlineTotalPressureTransportAudit(
      status=MocStreamlineTotalPressureTransportStatus.FIELD_UNAVAILABLE,
      field_status=field.status.value,
      shock_sample_count=len(shock_points),
      skipped_singular_attachment_indices=(),
      traces=(),
      cross_streamline_log_pressure_spread=cross_streamline_spread,
      maximum_absolute_log_pressure_residual=None,
      ambient_boundary_streamline_log_pressure_spread=(
        max(ambient_boundary_log_pressures) - min(ambient_boundary_log_pressures)
      ),
      maximum_absolute_ambient_boundary_streamline_log_pressure_residual=None,
      pressure_tolerance=pressure_limit,
      maximum_step_m=step_limit,
      minimum_step_m=minimum_step,
      message=(
        'ambient boundary does not begin at the retained shock attachment; '
        'its material-source pressure cannot be identified'
      ),
    )
  ####
  ambient_boundary_streamline_spread = (
    max(ambient_boundary_log_pressures)
    - min(ambient_boundary_log_pressures)
  )
  maximum_ambient_boundary_streamline_residual = max(
    abs(value - log(source_pressures[0]))
    for value in ambient_boundary_log_pressures
  )
  ambient_boundary_streamline_verified = (
    maximum_ambient_boundary_streamline_residual <= pressure_limit
  )
  centerline_points = tuple(field.centerline_boundary_points_m)
  centerline_pressures = tuple(field.centerline_boundary_total_pressure_Pa)
  if (
    len(centerline_points) < 2
    or len(centerline_pressures) != len(centerline_points)
    or any(not isfinite(value) or value <= 0.0 for value in centerline_pressures)
    or min(
      hypot(
        endpoint[0] - shock_points[-1][0],
        endpoint[1] - shock_points[-1][1],
      )
      for endpoint in (centerline_points[0], centerline_points[-1])
    ) > position_tolerance
  ):
    return MocStreamlineTotalPressureTransportAudit(
      status=MocStreamlineTotalPressureTransportStatus.FIELD_UNAVAILABLE,
      field_status=field.status.value,
      shock_sample_count=len(shock_points),
      skipped_singular_attachment_indices=(),
      traces=(),
      cross_streamline_log_pressure_spread=cross_streamline_spread,
      maximum_absolute_log_pressure_residual=None,
      ambient_boundary_streamline_log_pressure_spread=(
        ambient_boundary_streamline_spread
      ),
      maximum_absolute_ambient_boundary_streamline_log_pressure_residual=(
        maximum_ambient_boundary_streamline_residual
      ),
      pressure_tolerance=pressure_limit,
      maximum_step_m=step_limit,
      minimum_step_m=minimum_step,
      message=(
        'reflected field lacks an attached, complete centerline pressure '
        'trace for symmetry-streamline transport'
      ),
    )
  ####
  centerline_log_pressures = tuple(log(value) for value in centerline_pressures)
  centerline_streamline_spread = (
    max(centerline_log_pressures) - min(centerline_log_pressures)
  )
  maximum_centerline_streamline_residual = max(
    abs(value - log(source_pressures[-1]))
    for value in centerline_log_pressures
  )
  centerline_streamline_verified = (
    maximum_centerline_streamline_residual <= pressure_limit
  )
  skipped: tuple[int, ...] = ()
  if field.ambient_boundary_points_m and hypot(
    shock_points[0][0] - field.ambient_boundary_points_m[0][0],
    shock_points[0][1] - field.ambient_boundary_points_m[0][1],
  ) <= position_tolerance:
    skipped = (0,)
  ####
  traces = tuple(
    _trace_post_shock_streamline(
      field,
      index,
      pressure_tolerance=pressure_limit,
      maximum_step_m=step_limit,
      minimum_step_m=minimum_step,
      position_tolerance_m=position_tolerance,
      maximum_steps=maximum_steps_per_streamline,
    )
    for index in range(len(shock_points))
    if index not in skipped
  )
  maximum_shock_streamline_residual = max(
    (
      trace.maximum_absolute_log_pressure_residual
      for trace in traces
      if trace.maximum_absolute_log_pressure_residual is not None
    ),
    default=None,
  )
  maximum_residual = max(
    (
      value
      for value in (
        maximum_shock_streamline_residual,
        maximum_ambient_boundary_streamline_residual,
        maximum_centerline_streamline_residual,
      )
      if value is not None
    ),
    default=None,
  )
  if not traces or any(not trace.completed_to_mesh_boundary for trace in traces):
    status = MocStreamlineTotalPressureTransportStatus.TRACE_FAILURE
    message = 'one or more post-shock streamlines did not reach a recognized mesh edge'
  elif (
    any(not trace.verified for trace in traces)
    or not ambient_boundary_streamline_verified
    or not centerline_streamline_verified
  ):
    status = MocStreamlineTotalPressureTransportStatus.TRANSPORT_FAILURE
    failures = []
    if any(not trace.verified for trace in traces):
      failures.append(
        'post-shock total pressure changed along one or more bounded streamlines'
      )
    ####
    if not ambient_boundary_streamline_verified:
      failures.append(
        'total pressure changed along the verified tangent ambient-boundary '
        'streamline'
      )
    ####
    if not centerline_streamline_verified:
      failures.append(
        'total pressure changed along the reflected centerline symmetry '
        'streamline'
      )
    ####
    message = '; '.join(failures)
  else:
    status = MocStreamlineTotalPressureTransportStatus.VERIFIED
    message = (
      'each bounded post-shock streamline, the tangent ambient-boundary '
      'streamline, and the reflected centerline symmetry streamline retained '
      'their source total pressure; '
      'this necessary transport check is not a complete entropy/Euler proof'
    )
  ####
  return MocStreamlineTotalPressureTransportAudit(
    status=status,
    field_status=field.status.value,
    shock_sample_count=len(shock_points),
    skipped_singular_attachment_indices=skipped,
    traces=traces,
    cross_streamline_log_pressure_spread=cross_streamline_spread,
    maximum_absolute_log_pressure_residual=maximum_residual,
    ambient_boundary_streamline_log_pressure_spread=(
      ambient_boundary_streamline_spread
    ),
    maximum_absolute_ambient_boundary_streamline_log_pressure_residual=(
      maximum_ambient_boundary_streamline_residual
    ),
    pressure_tolerance=pressure_limit,
    maximum_step_m=step_limit,
    minimum_step_m=minimum_step,
    message=message,
    centerline_boundary_streamline_log_pressure_spread=(
      centerline_streamline_spread
    ),
    maximum_absolute_centerline_boundary_streamline_log_pressure_residual=(
      maximum_centerline_streamline_residual
    ),
  )
####
