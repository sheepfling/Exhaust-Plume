"""Constant-direction boundary-ray envelope approximation for reflected C- rays.

The result traces constant-direction rays from adjacent retained
ambient-pressure states. It approximates the envelope of those straight rays;
it is not the caustic of the curved state-carrying characteristic field, a
shock fit, or a closed flow solution.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite
from numbers import Real

from exhaust_plume.geometry.contracts import Ray2D
from exhaust_plume.geometry.intersections import intersect_rays
from exhaust_plume.models.moc.primitives import CharacteristicFamily, CharacteristicState
from exhaust_plume.models.moc.reflected_wave_origin import MocReflectedWaveOriginResult

__all__ = (
  'MOC_REFLECTED_BOUNDARY_RAY_ENVELOPE_OPERATOR_ID',
  'MocReflectedBoundaryRayEnvelopeResult',
  'MocReflectedBoundaryRayEnvelopeSample',
  'MocReflectedBoundaryRayEnvelopeStatus',
  'MocReflectedBoundaryRayPairRejection',
  'trace_reflected_boundary_ray_envelope',
)

MOC_REFLECTED_BOUNDARY_RAY_ENVELOPE_OPERATOR_ID = (
  'op.moc.reflected-boundary-ray-envelope-approximation-v1'
)


class MocReflectedBoundaryRayEnvelopeStatus(str, Enum):
  """Outcome of the source-indexed boundary-ray envelope approximation."""

  ENVELOPE_FOUND = 'reflected-boundary-ray-envelope-approximation-found'
  PARTIAL_ENVELOPE = 'partial-reflected-boundary-ray-envelope-approximation'
  ORIGIN_UNAVAILABLE = 'reflected-wave-origin-candidate-unavailable'
  NO_ADJACENT_INTERSECTIONS = 'no-adjacent-reflected-characteristic-intersections'
  INVALID_INPUT = 'invalid-reflected-boundary-ray-envelope-input'
  ORIGIN_CANDIDATE_MISMATCH = 'boundary-ray-envelope-origin-candidate-mismatch'
####


@dataclass(frozen=True, slots=True)
class MocReflectedBoundaryRayEnvelopeSample:
  """One accepted intersection, retaining its adjacent boundary sources."""

  source_indices: tuple[int, int]
  point_m: tuple[float, float]
  source_states: tuple[CharacteristicState, CharacteristicState]
  ray_parameters_m: tuple[float, float]

  def __post_init__(self) -> None:
    if (
      len(self.source_indices) != 2
      or any(isinstance(index, bool) or not isinstance(index, int) for index in self.source_indices)
      or self.source_indices[1] != self.source_indices[0] + 1
      or self.source_indices[0] < 0
    ):
      raise ValueError('source_indices must identify an adjacent ordered source pair')
    ####
    if len(self.point_m) != 2 or any(
      isinstance(value, bool)
      or not isinstance(value, Real)
      or not isfinite(float(value))
      for value in self.point_m
    ):
      raise ValueError('point_m must contain two finite coordinates')
    ####
    if len(self.source_states) != 2 or any(
      not isinstance(state, CharacteristicState) for state in self.source_states
    ):
      raise TypeError('source_states must contain two CharacteristicState values')
    ####
    if len(self.ray_parameters_m) != 2 or any(
      isinstance(value, bool)
      or not isinstance(value, Real)
      or not isfinite(float(value))
      or value <= 0.0
      for value in self.ray_parameters_m
    ):
      raise ValueError('ray_parameters_m must contain two positive finite values')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedBoundaryRayPairRejection:
  """A tested adjacent source pair that did not yield an interior crossing."""

  source_indices: tuple[int, int]
  reason: str
  message: str

  def __post_init__(self) -> None:
    if (
      len(self.source_indices) != 2
      or any(isinstance(index, bool) or not isinstance(index, int) for index in self.source_indices)
      or self.source_indices[1] != self.source_indices[0] + 1
      or self.source_indices[0] < 0
    ):
      raise ValueError('source_indices must identify an adjacent ordered source pair')
    ####
    if not self.reason:
      raise ValueError('reason must be non-empty')
    ####
    if not isinstance(self.message, str):
      raise TypeError('message must be a string')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedBoundaryRayEnvelopeResult:
  """Source-indexed constant-direction boundary-ray envelope samples with explicit gaps.

  Consumers must split plotted segments wherever adjacent source-pair indices
  are discontinuous. The result never bridges rejected pairs.
  """

  status: MocReflectedBoundaryRayEnvelopeStatus
  origin_result: MocReflectedWaveOriginResult
  samples: tuple[MocReflectedBoundaryRayEnvelopeSample, ...]
  rejected_pairs: tuple[MocReflectedBoundaryRayPairRejection, ...]
  tested_adjacent_pair_count: int
  position_tolerance_m: float
  condition_limit: float
  origin_candidate_consistent: bool
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocReflectedBoundaryRayEnvelopeStatus):
      raise TypeError('status must be a MocReflectedBoundaryRayEnvelopeStatus')
    ####
    if not isinstance(self.origin_result, MocReflectedWaveOriginResult):
      raise TypeError('origin_result must be a MocReflectedWaveOriginResult')
    ####
    if (
      isinstance(self.tested_adjacent_pair_count, bool)
      or not isinstance(self.tested_adjacent_pair_count, int)
      or self.tested_adjacent_pair_count < 0
    ):
      raise ValueError('tested_adjacent_pair_count must be a non-negative integer')
    ####
    if (
      isinstance(self.position_tolerance_m, bool)
      or not isinstance(self.position_tolerance_m, Real)
      or not isfinite(float(self.position_tolerance_m))
      or self.position_tolerance_m <= 0.0
    ):
      raise ValueError('position_tolerance_m must be a positive finite real number')
    ####
    if not _valid_condition_limit(self.condition_limit):
      raise ValueError('condition_limit must be a finite real number greater than one')
    ####
    if not isinstance(self.origin_candidate_consistent, bool):
      raise TypeError('origin_candidate_consistent must be a bool')
    ####
    if not isinstance(self.message, str):
      raise TypeError('message must be a string')
    ####

    pair_indices = tuple(
      sample.source_indices for sample in self.samples
    ) + tuple(rejection.source_indices for rejection in self.rejected_pairs)
    expected = tuple(
      (index, index + 1) for index in range(self.tested_adjacent_pair_count)
    )
    if len(set(pair_indices)) != len(pair_indices) or set(pair_indices) != set(expected):
      raise ValueError('samples and rejections must partition every tested adjacent source pair')
    ####
    if tuple(sample.source_indices for sample in self.samples) != tuple(
      sorted(sample.source_indices for sample in self.samples)
    ):
      raise ValueError('samples must remain in source-pair order')
    ####
    if tuple(rejection.source_indices for rejection in self.rejected_pairs) != tuple(
      sorted(rejection.source_indices for rejection in self.rejected_pairs)
    ):
      raise ValueError('rejected_pairs must remain in source-pair order')
    ####

    if self.status in (
      MocReflectedBoundaryRayEnvelopeStatus.INVALID_INPUT,
      MocReflectedBoundaryRayEnvelopeStatus.ORIGIN_UNAVAILABLE,
    ) and (self.samples or self.rejected_pairs or self.tested_adjacent_pair_count):
      raise ValueError('invalid or unavailable results cannot contain tested geometry')
    ####
    if self.status is MocReflectedBoundaryRayEnvelopeStatus.ENVELOPE_FOUND and (
      not self.samples or self.rejected_pairs or not self.origin_candidate_consistent
    ):
      raise ValueError('a complete locus requires samples, no gaps, and a matching origin')
    ####
    if self.status is MocReflectedBoundaryRayEnvelopeStatus.PARTIAL_ENVELOPE and (
      not self.samples or not self.rejected_pairs or not self.origin_candidate_consistent
    ):
      raise ValueError('a partial locus requires samples, explicit gaps, and a matching origin')
    ####
    if self.status is MocReflectedBoundaryRayEnvelopeStatus.NO_ADJACENT_INTERSECTIONS and (
      self.samples or not self.rejected_pairs
    ):
      raise ValueError('a no-intersection result requires rejected pairs and no samples')
    ####
    if (
      self.status is MocReflectedBoundaryRayEnvelopeStatus.ORIGIN_CANDIDATE_MISMATCH
      and self.origin_candidate_consistent
    ):
      raise ValueError('origin-candidate mismatch status requires a failed consistency check')
    ####
  ####

  @property
  def sample_count(self) -> int:
    return len(self.samples)
  ####

  @property
  def rejected_pair_count(self) -> int:
    return len(self.rejected_pairs)
  ####

  @property
  def points_m(self) -> tuple[tuple[float, float], ...]:
    return tuple(sample.point_m for sample in self.samples)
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
      'operator_id': MOC_REFLECTED_BOUNDARY_RAY_ENVELOPE_OPERATOR_ID,
      'status': self.status.value,
      'sample_count': self.sample_count,
      'tested_adjacent_pair_count': self.tested_adjacent_pair_count,
      'rejected_pair_count': self.rejected_pair_count,
      'position_tolerance_m': self.position_tolerance_m,
      'condition_limit': self.condition_limit,
      'origin_candidate_consistent': self.origin_candidate_consistent,
      'samples': [
        {
          'source_indices': list(sample.source_indices),
          'point_m': list(sample.point_m),
          'source_flow_angles_rad': [
            state.theta_rad for state in sample.source_states
          ],
          'source_mach_numbers': [state.mach for state in sample.source_states],
          'ray_parameters_m': list(sample.ray_parameters_m),
        }
        for sample in self.samples
      ],
      'rejected_pairs': [
        {
          'source_indices': list(rejection.source_indices),
          'reason': rejection.reason,
          'message': rejection.message,
        }
        for rejection in self.rejected_pairs
      ],
      'shock_fit_equation_verified': self.shock_fit_equation_verified,
      'physical_closure_verified': self.physical_closure_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def _boundary_height_at_x(
    points: tuple[tuple[float, float], ...],
    x_m: float,
    *,
    position_tolerance_m: float,
) -> float | None:
  for first, second in zip(points, points[1:]):
    if first[0] - position_tolerance_m <= x_m <= second[0] + position_tolerance_m:
      width = second[0] - first[0]
      if width <= 0.0:
        return None
      ####
      fraction = min(1.0, max(0.0, (x_m - first[0]) / width))
      return first[1] + fraction * (second[1] - first[1])
    ####
  ####
  return None
####


def trace_reflected_boundary_ray_envelope(
    origin_result: MocReflectedWaveOriginResult,
    *,
    position_tolerance_m: float = 1.0e-10,
    condition_limit: float = 1.0e10,
) -> MocReflectedBoundaryRayEnvelopeResult:
  """Trace adjacent constant-direction inward ``C-`` rays inside the retained boundary.

  Only the exact boundary states already accepted by the independent origin
  audit are used as constant-direction ray origins. Failed, non-forward, or
  out-of-domain pairs are retained as explicit gaps. Because the ray directions
  are not integrated through the curved characteristic field, the output is an
  envelope approximation, not a physical characteristic caustic, shock
  surface, or downstream state.
  """

  if not isinstance(origin_result, MocReflectedWaveOriginResult):
    raise TypeError('origin_result must be a MocReflectedWaveOriginResult')
  ####
  if (
    isinstance(position_tolerance_m, bool)
    or not isinstance(position_tolerance_m, Real)
    or not isfinite(float(position_tolerance_m))
    or position_tolerance_m <= 0.0
  ):
    return _invalid_result(
      origin_result,
      'position_tolerance_m must be a positive finite real number',
      position_tolerance_m=1.0e-10,
      condition_limit=condition_limit if _valid_condition_limit(condition_limit) else 1.0e10,
    )
  ####
  if not _valid_condition_limit(condition_limit):
    return _invalid_result(
      origin_result,
      'condition_limit must be a finite real number greater than one',
      position_tolerance_m=float(position_tolerance_m),
      condition_limit=1.0e10,
    )
  ####
  position_tolerance_m = float(position_tolerance_m)
  condition_limit = float(condition_limit)

  if not origin_result.candidate_found or origin_result.candidate is None:
    return MocReflectedBoundaryRayEnvelopeResult(
      status=MocReflectedBoundaryRayEnvelopeStatus.ORIGIN_UNAVAILABLE,
      origin_result=origin_result,
      samples=(),
      rejected_pairs=(),
      tested_adjacent_pair_count=0,
      position_tolerance_m=position_tolerance_m,
      condition_limit=condition_limit,
      origin_candidate_consistent=False,
      message='a validated adjacent reflected-wave origin candidate is required',
    )
  ####

  boundary = origin_result.boundary_result
  states = boundary.boundary_states
  points = boundary.boundary_points_m
  if not boundary.converged or len(states) < 2 or len(states) != len(points):
    return _invalid_result(
      origin_result,
      'the retained converged boundary must contain at least two aligned states and points',
      position_tolerance_m=position_tolerance_m,
      condition_limit=condition_limit,
    )
  ####

  rays: list[Ray2D] = []
  for index, (state, point) in enumerate(zip(states, points, strict=True)):
    if (
      not all(isfinite(value) for value in point)
      or hypot(state.x_m - point[0], state.y_m - point[1]) > position_tolerance_m
      or point[1] < -position_tolerance_m
      or (index > 0 and point[0] <= points[index - 1][0] + position_tolerance_m)
    ):
      return _invalid_result(
        origin_result,
        f'retained boundary state or geometry is invalid at source index {index}',
        position_tolerance_m=position_tolerance_m,
        condition_limit=condition_limit,
      )
    ####
    direction = state.direction(CharacteristicFamily.MINUS)
    if direction[0] <= 0.0 or direction[1] >= 0.0:
      return _invalid_result(
        origin_result,
        f'boundary source {index} does not emit an inward downstream C- ray',
        position_tolerance_m=position_tolerance_m,
        condition_limit=condition_limit,
      )
    ####
    rays.append(Ray2D(origin=point, direction=direction))
  ####

  samples: list[MocReflectedBoundaryRayEnvelopeSample] = []
  rejected: list[MocReflectedBoundaryRayPairRejection] = []
  for first_index in range(len(rays) - 1):
    second_index = first_index + 1
    crossing = intersect_rays(
      rays[first_index],
      rays[second_index],
      condition_limit=condition_limit,
      parameter_tolerance=position_tolerance_m,
    )
    pair = (first_index, second_index)
    if not crossing.is_success or crossing.point is None:
      rejected.append(
        MocReflectedBoundaryRayPairRejection(
          source_indices=pair,
          reason=crossing.status.value,
          message=crossing.message or 'adjacent rays do not have a usable forward intersection',
        )
      )
      continue
    ####
    if crossing.parameter_a is None or crossing.parameter_b is None:
      rejected.append(
        MocReflectedBoundaryRayPairRejection(
          source_indices=pair,
          reason='missing-ray-parameter',
          message='successful intersection did not retain both ray parameters',
        )
      )
      continue
    ####
    if min(crossing.parameter_a, crossing.parameter_b) <= position_tolerance_m:
      rejected.append(
        MocReflectedBoundaryRayPairRejection(
          source_indices=pair,
          reason='non-forward-intersection',
          message='intersection is not strictly forward of both source states',
        )
      )
      continue
    ####

    point = (float(crossing.point[0]), float(crossing.point[1]))
    if point[1] <= position_tolerance_m:
      rejection_reason = 'on-or-below-symmetry-line'
      rejection_message = 'intersection does not lie in the open upper half-domain'
    else:
      boundary_height = _boundary_height_at_x(
        points,
        point[0],
        position_tolerance_m=position_tolerance_m,
      )
      if boundary_height is None:
        rejection_reason = 'outside-boundary-axial-support'
        rejection_message = 'intersection axial coordinate is outside retained boundary support'
      elif point[1] >= boundary_height - position_tolerance_m:
        rejection_reason = 'on-or-outside-free-boundary'
        rejection_message = 'intersection is not strictly inside the retained free boundary'
      else:
        samples.append(
          MocReflectedBoundaryRayEnvelopeSample(
            source_indices=pair,
            point_m=point,
            source_states=(states[first_index], states[second_index]),
            ray_parameters_m=(crossing.parameter_a, crossing.parameter_b),
          )
        )
        continue
      ####
    ####
    rejected.append(
      MocReflectedBoundaryRayPairRejection(
        source_indices=pair,
        reason=rejection_reason,
        message=rejection_message,
      )
    )
  ####

  candidate = origin_result.candidate
  first_sample = samples[0] if samples else None
  candidate_consistent = (
    first_sample is not None
    and first_sample.source_indices == candidate.source_indices
    and hypot(
      first_sample.point_m[0] - candidate.point_m[0],
      first_sample.point_m[1] - candidate.point_m[1],
    )
    <= position_tolerance_m
  )
  tested_count = len(rays) - 1
  if not candidate_consistent:
    status = MocReflectedBoundaryRayEnvelopeStatus.ORIGIN_CANDIDATE_MISMATCH
    message = 'first accepted boundary-ray envelope sample does not match the audited origin candidate'
  elif not samples:
    status = MocReflectedBoundaryRayEnvelopeStatus.NO_ADJACENT_INTERSECTIONS
    message = 'no adjacent inward C- intersection lies inside the retained half-domain'
  elif rejected:
    status = MocReflectedBoundaryRayEnvelopeStatus.PARTIAL_ENVELOPE
    message = 'partial constant-direction boundary-ray envelope approximation retained; rejected source pairs remain explicit gaps'
  else:
    status = MocReflectedBoundaryRayEnvelopeStatus.ENVELOPE_FOUND
    message = 'all adjacent inward C- boundary rays form an interior envelope-approximation sample'
  ####
  return MocReflectedBoundaryRayEnvelopeResult(
    status=status,
    origin_result=origin_result,
    samples=tuple(samples),
    rejected_pairs=tuple(rejected),
    tested_adjacent_pair_count=tested_count,
    position_tolerance_m=position_tolerance_m,
    condition_limit=condition_limit,
    origin_candidate_consistent=candidate_consistent,
    message=message,
  )
####


def _valid_condition_limit(value: object) -> bool:
  return (
    not isinstance(value, bool)
    and isinstance(value, Real)
    and isfinite(float(value))
    and value > 1.0
  )
####


def _invalid_result(
    origin_result: MocReflectedWaveOriginResult,
    message: str,
    *,
    position_tolerance_m: float,
    condition_limit: float,
) -> MocReflectedBoundaryRayEnvelopeResult:
  return MocReflectedBoundaryRayEnvelopeResult(
    status=MocReflectedBoundaryRayEnvelopeStatus.INVALID_INPUT,
    origin_result=origin_result,
    samples=(),
    rejected_pairs=(),
    tested_adjacent_pair_count=0,
    position_tolerance_m=position_tolerance_m,
    condition_limit=condition_limit,
    origin_candidate_consistent=False,
    message=message,
  )
####
