"""State-carrying opposite-family support for reflected-wave origins.

This audit advances each retained centerline ``C+`` / pressure-boundary
``C-`` source pair with the invariant-compatible MOC point solver, then finds
the adjacent boundary-family pair whose resulting segment is nearest the
piecewise-constant-ray origin estimate. It measures local source support; it
does not fit a shock or establish a closed plume solution.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import hypot, isclose, isfinite
from typing import Any

from exhaust_plume.models.moc.primitives import (
  CharacteristicState,
  interior_characteristic_point,
)
from exhaust_plume.models.moc.reflected_wave_origin import (
  MocReflectedWaveOriginResult,
)

__all__ = (
  'MOC_REFLECTED_WAVE_ORIGIN_COMPANION_SUPPORT_OPERATOR_ID',
  'MocReflectedWaveOriginCompanionSupportStatus',
  'MocReflectedWaveOriginCompanionSupportAudit',
  'audit_reflected_wave_origin_opposite_family_support',
)

MOC_REFLECTED_WAVE_ORIGIN_COMPANION_SUPPORT_OPERATOR_ID = (
  'op.moc.reflected-wave-origin-opposite-family-support-v1'
)


class MocReflectedWaveOriginCompanionSupportStatus(str, Enum):
  """Outcome of the state-carrying opposite-family source-pair audit."""

  SUPPORT_PAIR_FOUND = 'opposite-family-support-pair-found'
  ORIGIN_UNAVAILABLE = 'reflected-wave-origin-candidate-unavailable'
  NO_FORWARD_PAIR = 'no-forward-opposite-family-support-pair'
  INVALID_INPUT = 'invalid-reflected-wave-origin-support-input'
####


@dataclass(frozen=True, slots=True)
class MocReflectedWaveOriginCompanionSupportAudit:
  """Nearest adjacent C- pair reconstructed from one common C+ source."""

  status: MocReflectedWaveOriginCompanionSupportStatus
  origin_result: MocReflectedWaveOriginResult = field(repr=False)
  total_pressure_Pa: float | None
  sample_count: int
  tested_pair_count: int
  converged_pair_count: int
  centerline_source_index: int | None
  boundary_source_indices: tuple[int, ...]
  one_sided_points_m: tuple[tuple[float, float], ...]
  one_sided_states: tuple[CharacteristicState, ...]
  support_segment_point_m: tuple[float, float] | None
  support_segment_fraction: float | None
  origin_distance_m: float | None
  source_segment_length_m: float | None
  origin_x_bracketed: bool
  same_plus_invariant_residual_rad: float | None
  one_sided_static_pressures_Pa: tuple[float, ...]
  message: str
  shock_fit_equation_verified: bool = False
  physical_closure_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocReflectedWaveOriginCompanionSupportStatus):
      raise TypeError('status must be a reflected-origin support status')
    ####
    if not isinstance(self.origin_result, MocReflectedWaveOriginResult):
      raise TypeError('origin_result must be a MocReflectedWaveOriginResult')
    ####
    if self.total_pressure_Pa is not None:
      if isinstance(self.total_pressure_Pa, bool):
        raise TypeError('total_pressure_Pa must be a numeric pressure value')
      ####
      value = float(self.total_pressure_Pa)
      if not isfinite(value) or value <= 0.0:
        raise ValueError('total_pressure_Pa must be finite and positive')
      ####
      object.__setattr__(self, 'total_pressure_Pa', value)
    ####
    for name in ('sample_count', 'tested_pair_count', 'converged_pair_count'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if self.converged_pair_count > self.tested_pair_count:
      raise ValueError('converged_pair_count cannot exceed tested_pair_count')
    ####
    if not isinstance(self.origin_x_bracketed, bool):
      raise TypeError('origin_x_bracketed must be a bool')
    ####
    if any(
      getattr(self, name)
      for name in (
        'shock_fit_equation_verified',
        'physical_closure_verified',
        'production_claim_allowed',
      )
    ):
      raise ValueError('origin support evidence cannot claim shock fit or promotion')
    ####

    raw_indices = tuple(self.boundary_source_indices)
    if raw_indices and (
      len(raw_indices) != 2
      or any(
        isinstance(index, bool) or not isinstance(index, int) or index < 0
        for index in raw_indices
      )
      or raw_indices[1] != raw_indices[0] + 1
    ):
      raise ValueError('boundary_source_indices must be an adjacent nonnegative pair')
    ####
    if self.centerline_source_index is not None and (
      isinstance(self.centerline_source_index, bool)
      or not isinstance(self.centerline_source_index, int)
      or self.centerline_source_index < 0
    ):
      raise ValueError('centerline_source_index must be a nonnegative integer or None')
    ####

    points = tuple((float(point[0]), float(point[1])) for point in self.one_sided_points_m)
    if any(not all(isfinite(value) for value in point) for point in points):
      raise ValueError('one_sided_points_m must contain finite coordinate pairs')
    ####
    states = tuple(self.one_sided_states)
    if any(not isinstance(state, CharacteristicState) for state in states):
      raise TypeError('one_sided_states must contain CharacteristicState values')
    ####
    pressures = tuple(float(value) for value in self.one_sided_static_pressures_Pa)
    if any(not isfinite(value) or value <= 0.0 for value in pressures):
      raise ValueError('one_sided_static_pressures_Pa must be finite and positive')
    ####

    if self.status is MocReflectedWaveOriginCompanionSupportStatus.SUPPORT_PAIR_FOUND:
      if (
        not self.origin_result.candidate_found
        or self.sample_count < 2
        or self.tested_pair_count != self.sample_count**2
        or self.centerline_source_index is None
        or len(raw_indices) != 2
        or raw_indices[1] >= self.sample_count
        or self.centerline_source_index >= self.sample_count
        or len(points) != 2
        or len(states) != 2
        or len(pressures) != 2
        or self.total_pressure_Pa is None
        or self.support_segment_point_m is None
        or self.support_segment_fraction is None
        or self.origin_distance_m is None
        or self.source_segment_length_m is None
        or self.same_plus_invariant_residual_rad is None
      ):
        raise ValueError('a support-pair result must retain aligned geometric and state evidence')
      ####
    elif any(
      value is not None
      for value in (
        self.centerline_source_index,
        self.support_segment_point_m,
        self.support_segment_fraction,
        self.origin_distance_m,
        self.source_segment_length_m,
        self.same_plus_invariant_residual_rad,
      )
    ) or raw_indices or points or states or pressures:
      raise ValueError('a result without a support pair cannot retain partial pair data')
    ####

    for name in (
      'support_segment_fraction',
      'origin_distance_m',
      'source_segment_length_m',
      'same_plus_invariant_residual_rad',
    ):
      value = getattr(self, name)
      if value is None:
        continue
      ####
      number = float(value)
      if not isfinite(number) or number < 0.0:
        raise ValueError(f'{name} must be finite and nonnegative')
      ####
      if name == 'support_segment_fraction' and number > 1.0:
        raise ValueError('support_segment_fraction must be in [0, 1]')
      ####
      object.__setattr__(self, name, number)
    ####

    support_point = self.support_segment_point_m
    if support_point is not None:
      support_point = (float(support_point[0]), float(support_point[1]))
      if not all(isfinite(value) for value in support_point):
        raise ValueError('support_segment_point_m must contain finite coordinates')
      ####
    ####
    if self.status is MocReflectedWaveOriginCompanionSupportStatus.SUPPORT_PAIR_FOUND:
      assert self.origin_result.candidate is not None
      assert support_point is not None
      assert self.support_segment_fraction is not None
      assert self.origin_distance_m is not None
      assert self.source_segment_length_m is not None
      assert self.same_plus_invariant_residual_rad is not None
      assert self.total_pressure_Pa is not None
      first_point, second_point = points
      first_state, second_state = states
      expected_support_point = (
        first_point[0]
        + self.support_segment_fraction * (second_point[0] - first_point[0]),
        first_point[1]
        + self.support_segment_fraction * (second_point[1] - first_point[1]),
      )
      origin_point = self.origin_result.candidate.point_m
      expected_distance = hypot(
        origin_point[0] - support_point[0],
        origin_point[1] - support_point[1],
      )
      expected_length = hypot(
        second_point[0] - first_point[0],
        second_point[1] - first_point[1],
      )
      expected_invariant_residual = abs(first_state.k_plus - second_state.k_plus)
      expected_x_bracket = (
        min(first_point[0], second_point[0])
        <= origin_point[0]
        <= max(first_point[0], second_point[0])
      )
      expected_pressures = tuple(
        self.total_pressure_Pa
        / (
          1.0 + 0.5 * (state.gamma - 1.0) * state.mach**2
        ) ** (state.gamma / (state.gamma - 1.0))
        for state in states
      )
      if (
        hypot(
          expected_support_point[0] - support_point[0],
          expected_support_point[1] - support_point[1],
        )
        > 1.0e-10
        or not isclose(self.origin_distance_m, expected_distance, rel_tol=1.0e-9, abs_tol=1.0e-12)
        or not isclose(self.source_segment_length_m, expected_length, rel_tol=1.0e-9, abs_tol=1.0e-12)
        or not isclose(self.same_plus_invariant_residual_rad, expected_invariant_residual, rel_tol=1.0e-9, abs_tol=1.0e-12)
        or self.origin_x_bracketed != expected_x_bracket
        or any(
          not isclose(actual, expected, rel_tol=1.0e-9, abs_tol=1.0e-9)
          for actual, expected in zip(pressures, expected_pressures, strict=True)
        )
      ):
        raise ValueError('support-pair geometry, invariant, or pressure evidence is inconsistent')
      ####
    ####
    object.__setattr__(self, 'boundary_source_indices', raw_indices)
    object.__setattr__(self, 'one_sided_points_m', points)
    object.__setattr__(self, 'one_sided_states', states)
    object.__setattr__(self, 'one_sided_static_pressures_Pa', pressures)
    object.__setattr__(self, 'support_segment_point_m', support_point)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def one_sided_flow_angle_jump_rad(self) -> float | None:
    if len(self.one_sided_states) != 2:
      return None
    ####
    return self.one_sided_states[1].theta_rad - self.one_sided_states[0].theta_rad
  ####

  @property
  def one_sided_mach_jump(self) -> float | None:
    if len(self.one_sided_states) != 2:
      return None
    ####
    return self.one_sided_states[1].mach - self.one_sided_states[0].mach
  ####

  @property
  def one_sided_static_pressure_jump_Pa(self) -> float | None:
    if len(self.one_sided_static_pressures_Pa) != 2:
      return None
    ####
    return self.one_sided_static_pressures_Pa[1] - self.one_sided_static_pressures_Pa[0]
  ####

  def as_report(self) -> dict[str, Any]:
    candidate = self.origin_result.candidate
    return {
      'operator_id': MOC_REFLECTED_WAVE_ORIGIN_COMPANION_SUPPORT_OPERATOR_ID,
      'status': self.status.value,
      'origin_candidate_m': None if candidate is None else list(candidate.point_m),
      'total_pressure_Pa': self.total_pressure_Pa,
      'sample_count': self.sample_count,
      'tested_pair_count': self.tested_pair_count,
      'converged_pair_count': self.converged_pair_count,
      'centerline_source_index': self.centerline_source_index,
      'boundary_source_indices': list(self.boundary_source_indices),
      'one_sided_points_m': [list(point) for point in self.one_sided_points_m],
      'one_sided_states': [
        {
          'theta_rad': state.theta_rad,
          'mach': state.mach,
          'k_plus_rad': state.k_plus,
          'k_minus_rad': state.k_minus,
        }
        for state in self.one_sided_states
      ],
      'one_sided_static_pressures_Pa': list(self.one_sided_static_pressures_Pa),
      'one_sided_flow_angle_jump_rad': self.one_sided_flow_angle_jump_rad,
      'one_sided_mach_jump': self.one_sided_mach_jump,
      'one_sided_static_pressure_jump_Pa': self.one_sided_static_pressure_jump_Pa,
      'support_segment_point_m': (
        None
        if self.support_segment_point_m is None
        else list(self.support_segment_point_m)
      ),
      'support_segment_fraction': self.support_segment_fraction,
      'origin_distance_m': self.origin_distance_m,
      'source_segment_length_m': self.source_segment_length_m,
      'origin_x_bracketed': self.origin_x_bracketed,
      'same_plus_invariant_residual_rad': self.same_plus_invariant_residual_rad,
      'checks': {
        'shock_fit_equation_verified': False,
        'physical_closure_verified': False,
        'production_claim_allowed': False,
      },
      'message': self.message,
    }
  ####
####


def _point_to_segment(
  point: tuple[float, float],
  start: tuple[float, float],
  end: tuple[float, float],
) -> tuple[tuple[float, float], float, float]:
  direction = (end[0] - start[0], end[1] - start[1])
  length_squared = direction[0] ** 2 + direction[1] ** 2
  if length_squared == 0.0:
    nearest = start
    fraction = 0.0
  else:
    fraction = (
      (point[0] - start[0]) * direction[0]
      + (point[1] - start[1]) * direction[1]
    ) / length_squared
    fraction = min(1.0, max(0.0, fraction))
    nearest = (
      start[0] + fraction * direction[0],
      start[1] + fraction * direction[1],
    )
  ####
  return nearest, fraction, hypot(point[0] - nearest[0], point[1] - nearest[1])
####


def audit_reflected_wave_origin_opposite_family_support(
  origin_result: MocReflectedWaveOriginResult,
  *,
  total_pressure_Pa: float,
  position_tolerance_m: float = 1.0e-10,
  invariant_tolerance: float = 1.0e-10,
) -> MocReflectedWaveOriginCompanionSupportAudit:
  """Find the nearest adjacent boundary C- pair on a common centerline C+.

  Each pair is reconstructed by the invariant-compatible MOC point solver,
  rather than by intersecting constant-direction rays. The reported segment
  distance measures source coverage of the origin estimate; even a zero
  distance supplies neither a shock jump equation nor downstream closure.
  The exhaustive source pairing is quadratic in the retained sample count.
  """

  raw_values = (total_pressure_Pa, position_tolerance_m, invariant_tolerance)
  if any(isinstance(value, bool) for value in raw_values):
    total_pressure = float('nan')
    position_tolerance = float('nan')
    resolved_invariant_tolerance = float('nan')
  else:
    try:
      total_pressure = float(total_pressure_Pa)
      position_tolerance = float(position_tolerance_m)
      resolved_invariant_tolerance = float(invariant_tolerance)
    except (TypeError, ValueError, OverflowError):
      total_pressure = float('nan')
      position_tolerance = float('nan')
      resolved_invariant_tolerance = float('nan')
    ####
  ####

  def result(
    status: MocReflectedWaveOriginCompanionSupportStatus,
    message: str,
    *,
    sample_count: int = 0,
    tested_pair_count: int = 0,
    converged_pair_count: int = 0,
  ) -> MocReflectedWaveOriginCompanionSupportAudit:
    return MocReflectedWaveOriginCompanionSupportAudit(
      status=status,
      origin_result=origin_result,
      total_pressure_Pa=(
        total_pressure if isfinite(total_pressure) and total_pressure > 0.0 else None
      ),
      sample_count=sample_count,
      tested_pair_count=tested_pair_count,
      converged_pair_count=converged_pair_count,
      centerline_source_index=None,
      boundary_source_indices=(),
      one_sided_points_m=(),
      one_sided_states=(),
      support_segment_point_m=None,
      support_segment_fraction=None,
      origin_distance_m=None,
      source_segment_length_m=None,
      origin_x_bracketed=False,
      same_plus_invariant_residual_rad=None,
      one_sided_static_pressures_Pa=(),
      message=message,
    )
  ####

  if not isinstance(origin_result, MocReflectedWaveOriginResult):
    raise TypeError('origin_result must be a MocReflectedWaveOriginResult')
  ####
  if not isfinite(total_pressure) or total_pressure <= 0.0:
    return result(
      MocReflectedWaveOriginCompanionSupportStatus.INVALID_INPUT,
      'total_pressure_Pa must be finite and positive',
    )
  ####
  if not isfinite(position_tolerance) or position_tolerance <= 0.0:
    return result(
      MocReflectedWaveOriginCompanionSupportStatus.INVALID_INPUT,
      'position_tolerance_m must be finite and positive',
    )
  ####
  if not isfinite(resolved_invariant_tolerance) or resolved_invariant_tolerance <= 0.0:
    return result(
      MocReflectedWaveOriginCompanionSupportStatus.INVALID_INPUT,
      'invariant_tolerance must be finite and positive',
    )
  ####
  if not origin_result.candidate_found or origin_result.candidate is None:
    return result(
      MocReflectedWaveOriginCompanionSupportStatus.ORIGIN_UNAVAILABLE,
      'a converged reflected-wave origin candidate is required',
    )
  ####

  boundary = origin_result.boundary_result
  candidate_indices = origin_result.candidate.source_indices
  centerline_states = tuple(boundary.centerline_states)
  boundary_states = tuple(boundary.boundary_states)
  if (
    not boundary.converged
    or len(centerline_states) < 2
    or len(centerline_states) != len(boundary_states)
    or len(candidate_indices) != 2
    or any(
      isinstance(index, bool) or not isinstance(index, int)
      for index in candidate_indices
    )
    or candidate_indices[1] != candidate_indices[0] + 1
    or candidate_indices[0] < 0
    or candidate_indices[1] >= len(boundary_states)
    or any(not isinstance(state, CharacteristicState) for state in (*centerline_states, *boundary_states))
    or any(
      abs(state.gamma - centerline_states[0].gamma) > resolved_invariant_tolerance
      for state in (*centerline_states, *boundary_states)
    )
  ):
    return result(
      MocReflectedWaveOriginCompanionSupportStatus.INVALID_INPUT,
      'origin boundary must retain aligned centerline and pressure-boundary states',
    )
  ####

  origin = origin_result.candidate.point_m
  state_grid: list[list[tuple[tuple[float, float], CharacteristicState] | None]] = []
  tested_pair_count = 0
  converged_pair_count = 0
  for plus_source in centerline_states:
    row: list[tuple[tuple[float, float], CharacteristicState] | None] = []
    for minus_source in boundary_states:
      tested_pair_count += 1
      point_result = interior_characteristic_point(
        plus_source,
        minus_source,
        position_tolerance_m=position_tolerance,
        invariant_tolerance=resolved_invariant_tolerance,
      )
      if (
        not point_result.converged
        or point_result.point_m is None
        or point_result.state is None
        or point_result.point_m[1] < -position_tolerance
      ):
        row.append(None)
        continue
      ####
      converged_pair_count += 1
      row.append((point_result.point_m, point_result.state))
    ####
    state_grid.append(row)
  ####

  best: tuple[
    float,
    int,
    int,
    tuple[tuple[float, float], tuple[float, float]],
    tuple[CharacteristicState, CharacteristicState],
    tuple[float, float],
    float,
    float,
  ] | None = None
  for centerline_index, row in enumerate(state_grid):
    for boundary_index in range(len(boundary_states) - 1):
      first = row[boundary_index]
      second = row[boundary_index + 1]
      if first is None or second is None:
        continue
      ####
      first_point, first_state = first
      second_point, second_state = second
      support_point, fraction, distance = _point_to_segment(
        origin,
        first_point,
        second_point,
      )
      segment_length = hypot(
        second_point[0] - first_point[0],
        second_point[1] - first_point[1],
      )
      candidate = (
        distance,
        centerline_index,
        boundary_index,
        (first_point, second_point),
        (first_state, second_state),
        support_point,
        fraction,
        segment_length,
      )
      if best is None or candidate[:3] < best[:3]:
        best = candidate
      ####
    ####
  ####

  if best is None:
    return result(
      MocReflectedWaveOriginCompanionSupportStatus.NO_FORWARD_PAIR,
      'no adjacent boundary C- source pair has a converged common-centerline C+ reconstruction',
      sample_count=len(centerline_states),
      tested_pair_count=tested_pair_count,
      converged_pair_count=converged_pair_count,
    )
  ####

  (
    distance,
    centerline_index,
    boundary_index,
    points,
    states,
    support_point,
    fraction,
    segment_length,
  ) = best
  first_state, second_state = states
  pressures = tuple(
    total_pressure
    / (
      1.0 + 0.5 * (state.gamma - 1.0) * state.mach**2
    ) ** (state.gamma / (state.gamma - 1.0))
    for state in states
  )
  if any(not isfinite(value) or value <= 0.0 for value in pressures):
    return result(
      MocReflectedWaveOriginCompanionSupportStatus.INVALID_INPUT,
      'reconstructed companion static pressure is invalid',
      sample_count=len(centerline_states),
      tested_pair_count=tested_pair_count,
      converged_pair_count=converged_pair_count,
    )
  ####
  x_bracketed = (
    min(points[0][0], points[1][0])
    <= origin[0]
    <= max(points[0][0], points[1][0])
  )
  return MocReflectedWaveOriginCompanionSupportAudit(
    status=MocReflectedWaveOriginCompanionSupportStatus.SUPPORT_PAIR_FOUND,
    origin_result=origin_result,
    total_pressure_Pa=total_pressure,
    sample_count=len(centerline_states),
    tested_pair_count=tested_pair_count,
    converged_pair_count=converged_pair_count,
    centerline_source_index=centerline_index,
    boundary_source_indices=(boundary_index, boundary_index + 1),
    one_sided_points_m=points,
    one_sided_states=states,
    support_segment_point_m=support_point,
    support_segment_fraction=fraction,
    origin_distance_m=distance,
    source_segment_length_m=segment_length,
    origin_x_bracketed=x_bracketed,
    same_plus_invariant_residual_rad=abs(
      first_state.k_plus - second_state.k_plus
    ),
    one_sided_static_pressures_Pa=pressures,
    message=(
      'an adjacent boundary C- pair and one shared centerline C+ source form '
      'an invariant-compatible state segment; the reported distance and '
      'x-bracketing flag determine its relation to the origin estimate, and '
      'this is not a finite shock or a closure result'
    ),
  )
####
