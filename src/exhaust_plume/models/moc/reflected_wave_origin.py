"""Research-only straight-ray onset diagnostics for the reflected planar MOC.

NASA NTRS report 19740003928 describes an embedded-shock origin where
same-family characteristics reflected from a constant-pressure free-jet
boundary first intersect. This module approximates that onset by intersecting
constant-direction rays launched from retained pressure-boundary states. It
does not integrate the curved, state-carrying characteristic field, fit a
shock, construct the downstream field, or establish physical closure.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import atan2, hypot, isfinite, sin

from exhaust_plume.geometry.contracts import Ray2D
from exhaust_plume.geometry.intersections import intersect_rays
from exhaust_plume.models.moc.boundary import MocReflectedBoundaryResult
from exhaust_plume.models.moc.primitives import CharacteristicFamily, CharacteristicState

__all__ = (
  'MocReflectedWaveOriginCandidate',
  'MocReflectedWaveOriginResult',
  'MocReflectedWaveOriginStatus',
  'locate_reflected_wave_origin_candidate',
)


class MocReflectedWaveOriginStatus(str, Enum):
  """Outcome of the same-family free-boundary boundary-ray probe."""

  ORIGIN_CANDIDATE = 'reflected-boundary-ray-onset-proxy'
  NO_INTERSECTION = 'no-forward-boundary-ray-intersection'
  BOUNDARY_FAILURE = 'reflected-free-boundary-not-converged'
  BOUNDARY_AUDIT_FAILURE = 'reflected-free-boundary-independent-audit-failure'
  INVALID_INPUT = 'invalid-reflected-wave-origin-input'
  NONLOCAL_FIRST_INTERSECTION = 'underresolved-nonlocal-first-intersection'
####


@dataclass(frozen=True, slots=True)
class MocReflectedWaveOriginCandidate:
  """A first straight-ray envelope sample and its one-sided source states."""

  source_indices: tuple[int, int]
  point_m: tuple[float, float]
  source_states: tuple[CharacteristicState, CharacteristicState]
  ray_parameters_m: tuple[float, float]

  @property
  def flow_angle_jump_rad(self) -> float:
    return self.source_states[1].theta_rad - self.source_states[0].theta_rad
  ####

  @property
  def mach_jump(self) -> float:
    return self.source_states[1].mach - self.source_states[0].mach
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedWaveOriginResult:
  """Independent boundary checks and an optional straight-ray onset proxy."""

  status: MocReflectedWaveOriginStatus
  boundary_result: MocReflectedBoundaryResult
  candidate: MocReflectedWaveOriginCandidate | None
  forward_intersection_count: int
  maximum_relative_ambient_pressure_residual: float | None
  maximum_boundary_tangent_residual: float | None
  message: str = ''

  @property
  def candidate_found(self) -> bool:
    return (
      self.status is MocReflectedWaveOriginStatus.ORIGIN_CANDIDATE
      and self.candidate is not None
    )
  ####

  @property
  def shock_fitted(self) -> bool:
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

  @property
  def candidate_geometry_kind(self) -> str:
    return 'constant-direction-boundary-ray-envelope-approximation'
  ####

  @property
  def state_carrying_caustic_verified(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, object]:
    candidate = self.candidate
    return {
      'status': self.status.value,
      'candidate_found': self.candidate_found,
      'forward_intersection_count': self.forward_intersection_count,
      'maximum_relative_ambient_pressure_residual': (
        self.maximum_relative_ambient_pressure_residual
      ),
      'maximum_boundary_tangent_residual': self.maximum_boundary_tangent_residual,
      'candidate_geometry_kind': self.candidate_geometry_kind,
      'state_carrying_caustic_verified': self.state_carrying_caustic_verified,
      'candidate': (
        None
        if candidate is None
        else {
          'source_indices': list(candidate.source_indices),
          'point_m': list(candidate.point_m),
          'source_flow_angles_rad': [
            state.theta_rad for state in candidate.source_states
          ],
          'source_mach_numbers': [state.mach for state in candidate.source_states],
          'flow_angle_jump_rad': candidate.flow_angle_jump_rad,
          'mach_jump': candidate.mach_jump,
          'ray_parameters_m': list(candidate.ray_parameters_m),
        }
      ),
      'shock_fitted': self.shock_fitted,
      'physical_closure_verified': self.physical_closure_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def _result(
    status: MocReflectedWaveOriginStatus,
    boundary_result: MocReflectedBoundaryResult,
    message: str,
    *,
    candidate: MocReflectedWaveOriginCandidate | None = None,
    forward_intersection_count: int = 0,
    pressure_residual: float | None = None,
    tangent_residual: float | None = None,
) -> MocReflectedWaveOriginResult:
  return MocReflectedWaveOriginResult(
    status=status,
    boundary_result=boundary_result,
    candidate=candidate,
    forward_intersection_count=forward_intersection_count,
    maximum_relative_ambient_pressure_residual=pressure_residual,
    maximum_boundary_tangent_residual=tangent_residual,
    message=message,
  )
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


def locate_reflected_wave_origin_candidate(
    boundary_result: MocReflectedBoundaryResult,
    *,
    total_pressure_Pa: float,
    ambient_pressure_Pa: float,
    position_tolerance_m: float = 1.0e-10,
    pressure_tolerance: float = 1.0e-9,
    tangent_tolerance: float = 1.0e-8,
    condition_limit: float = 1.0e10,
) -> MocReflectedWaveOriginResult:
  """Construct a straight-ray onset proxy from the free-boundary states.

  The routine independently checks ambient pressure and streamline
  tangency, then launches one constant-direction inward ``C-`` ray from each
  ordered free-boundary state. Only forward intersections inside the retained
  half-domain qualify. A nonadjacent earliest crossing is reported as
  underresolved because the discrete source front did not resolve its first
  local straight-ray envelope sample.

  Each launched ray holds its boundary source state fixed along a straight
  line. The open-zone solve does not establish that this line matches the
  curved, state-carrying characteristic after it leaves the boundary. The
  returned angle jump measures finite source spacing; no physical onset or
  Rankine--Hugoniot shock is inferred from it.
  """

  if not isinstance(boundary_result, MocReflectedBoundaryResult):
    raise TypeError('boundary_result must be a MocReflectedBoundaryResult')
  ####
  for name, value in (
    ('total_pressure_Pa', total_pressure_Pa),
    ('ambient_pressure_Pa', ambient_pressure_Pa),
    ('position_tolerance_m', position_tolerance_m),
    ('pressure_tolerance', pressure_tolerance),
    ('tangent_tolerance', tangent_tolerance),
    ('condition_limit', condition_limit),
  ):
    if not isfinite(float(value)):
      raise ValueError(f'{name} must be finite')
    ####
  ####
  if total_pressure_Pa <= 0.0 or ambient_pressure_Pa <= 0.0:
    raise ValueError('pressures must be positive')
  ####
  if position_tolerance_m <= 0.0 or pressure_tolerance <= 0.0 or tangent_tolerance <= 0.0:
    raise ValueError('position, pressure, and tangent tolerances must be positive')
  ####
  if condition_limit <= 1.0:
    raise ValueError('condition_limit must exceed one')
  ####

  if not boundary_result.converged:
    return _result(
      MocReflectedWaveOriginStatus.BOUNDARY_FAILURE,
      boundary_result,
      'reflected free-boundary solve did not converge',
    )
  ####

  states = boundary_result.boundary_states
  points = boundary_result.boundary_points_m
  if len(states) < 2 or len(states) != len(points):
    return _result(
      MocReflectedWaveOriginStatus.INVALID_INPUT,
      boundary_result,
      'at least two aligned boundary states and points are required',
    )
  ####
  gamma = states[0].gamma
  pressure_residuals: list[float] = []
  tangent_residuals: list[float] = []
  for index, (state, point) in enumerate(zip(states, points, strict=True)):
    if abs(state.gamma - gamma) > pressure_tolerance:
      return _result(
        MocReflectedWaveOriginStatus.INVALID_INPUT,
        boundary_result,
        f'boundary state {index} uses a different gamma',
      )
    ####
    if hypot(state.x_m - point[0], state.y_m - point[1]) > position_tolerance_m:
      return _result(
        MocReflectedWaveOriginStatus.BOUNDARY_AUDIT_FAILURE,
        boundary_result,
        f'boundary state {index} is not located at its retained boundary point',
      )
    ####
    if point[1] < -position_tolerance_m:
      return _result(
        MocReflectedWaveOriginStatus.BOUNDARY_AUDIT_FAILURE,
        boundary_result,
        f'boundary point {index} crosses the symmetry line',
      )
    ####
    factor = 1.0 + 0.5 * (gamma - 1.0) * state.mach**2
    static_pressure = total_pressure_Pa / factor ** (gamma / (gamma - 1.0))
    pressure_residuals.append(abs(static_pressure - ambient_pressure_Pa) / ambient_pressure_Pa)
    if index:
      previous = states[index - 1]
      previous_point = points[index - 1]
      delta_x = point[0] - previous_point[0]
      if delta_x <= position_tolerance_m:
        return _result(
          MocReflectedWaveOriginStatus.BOUNDARY_AUDIT_FAILURE,
          boundary_result,
          f'boundary segment {index - 1} is not strictly downstream ordered',
        )
      ####
      boundary_angle = atan2(point[1] - previous_point[1], delta_x)
      mean_flow_angle = 0.5 * (previous.theta_rad + state.theta_rad)
      tangent_residuals.append(abs(sin(boundary_angle - mean_flow_angle)))
    ####
  ####

  maximum_pressure_residual = max(pressure_residuals)
  maximum_tangent_residual = max(tangent_residuals, default=0.0)
  if maximum_pressure_residual > pressure_tolerance:
    return _result(
      MocReflectedWaveOriginStatus.BOUNDARY_AUDIT_FAILURE,
      boundary_result,
      'independent ambient-pressure residual exceeded tolerance',
      pressure_residual=maximum_pressure_residual,
      tangent_residual=maximum_tangent_residual,
    )
  ####
  if maximum_tangent_residual > tangent_tolerance:
    return _result(
      MocReflectedWaveOriginStatus.BOUNDARY_AUDIT_FAILURE,
      boundary_result,
      'independent boundary streamline-tangency residual exceeded tolerance',
      pressure_residual=maximum_pressure_residual,
      tangent_residual=maximum_tangent_residual,
    )
  ####

  rays: list[Ray2D] = []
  for index, state in enumerate(states):
    direction = state.direction(CharacteristicFamily.MINUS)
    if direction[0] <= 0.0 or direction[1] >= 0.0:
      return _result(
        MocReflectedWaveOriginStatus.BOUNDARY_AUDIT_FAILURE,
        boundary_result,
        f'boundary state {index} does not emit an inward, downstream C- ray',
        pressure_residual=maximum_pressure_residual,
        tangent_residual=maximum_tangent_residual,
      )
    ####
    rays.append(Ray2D(origin=points[index], direction=direction))
  ####

  intersections: list[tuple[float, int, int, tuple[float, float], float, float]] = []
  for first_index in range(len(rays)):
    for second_index in range(first_index + 1, len(rays)):
      crossing = intersect_rays(
        rays[first_index],
        rays[second_index],
        condition_limit=condition_limit,
        parameter_tolerance=position_tolerance_m,
      )
      if not crossing.is_success or crossing.point is None:
        continue
      ####
      first_parameter = crossing.parameter_a
      second_parameter = crossing.parameter_b
      if first_parameter is None or second_parameter is None:
        continue
      ####
      if min(first_parameter, second_parameter) <= position_tolerance_m:
        continue
      ####
      point = (float(crossing.point[0]), float(crossing.point[1]))
      if point[1] <= position_tolerance_m:
        continue
      ####
      boundary_height = _boundary_height_at_x(
        points,
        point[0],
        position_tolerance_m=position_tolerance_m,
      )
      if boundary_height is None or point[1] >= boundary_height - position_tolerance_m:
        continue
      ####
      intersections.append(
        (
          point[0],
          first_index,
          second_index,
          point,
          first_parameter,
          second_parameter,
        )
      )
    ####
  ####

  if not intersections:
    return _result(
      MocReflectedWaveOriginStatus.NO_INTERSECTION,
      boundary_result,
      'no forward constant-direction boundary-ray crossing lies inside the retained half-domain',
      pressure_residual=maximum_pressure_residual,
      tangent_residual=maximum_tangent_residual,
    )
  ####

  _, first_index, second_index, point, first_parameter, second_parameter = min(
    intersections,
    key=lambda item: item[0],
  )
  if second_index != first_index + 1:
    return _result(
      MocReflectedWaveOriginStatus.NONLOCAL_FIRST_INTERSECTION,
      boundary_result,
      'the earliest boundary-ray crossing skips a source; refine the source front before interpreting its envelope proxy',
      forward_intersection_count=len(intersections),
      pressure_residual=maximum_pressure_residual,
      tangent_residual=maximum_tangent_residual,
    )
  ####

  candidate = MocReflectedWaveOriginCandidate(
    source_indices=(first_index, second_index),
    point_m=point,
    source_states=(states[first_index], states[second_index]),
    ray_parameters_m=(first_parameter, second_parameter),
  )
  return _result(
    MocReflectedWaveOriginStatus.ORIGIN_CANDIDATE,
    boundary_result,
    'adjacent constant-direction reflected C- rays intersect inside the pressure-bounded half-domain; this is a boundary-ray onset proxy, not a physical caustic or fitted shock',
    candidate=candidate,
    forward_intersection_count=len(intersections),
    pressure_residual=maximum_pressure_residual,
    tangent_residual=maximum_tangent_residual,
  )
####
