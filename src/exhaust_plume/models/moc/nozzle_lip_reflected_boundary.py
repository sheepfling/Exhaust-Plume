"""Source-bound continuation from a nozzle-lip fan to its open free boundary.

The continuation reflects each source state from the centerline and marches
the resulting characteristic to an ambient-pressure streamline. It retains
the exact fan and independently audits the boundary. This is an open research
field foundation: it does not locate a shock or establish plume closure.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite

from exhaust_plume.models.moc.ambient_boundary import (
  MocAmbientBoundarySample,
  MocAmbientPressureBoundaryResult,
  validate_ambient_pressure_boundary,
)
from exhaust_plume.models.moc.boundary import (
  MocFreeBoundaryPointResult,
  MocReflectedBoundaryResult,
  solve_ambient_pressure_free_boundary_point,
)
from exhaust_plume.models.moc.nozzle_lip_expansion import (
  MocNozzleLipExpansionFanResult,
)
from exhaust_plume.models.moc.primitives import (
  CharacteristicFamily,
  CharacteristicPointResult,
  CharacteristicState,
  MocPrimitiveStatus,
  centerline_characteristic_point,
)

__all__ = (
  'MocNozzleLipReflectedBoundaryResult',
  'MocNozzleLipReflectedBoundaryStatus',
  'march_nozzle_lip_fan_to_reflected_boundary',
)


class MocNozzleLipReflectedBoundaryStatus(str, Enum):
  """Outcome of the source-bound open reflected-boundary march."""

  CONVERGED_OPEN = 'converged-open-nozzle-lip-reflected-boundary'
  INVALID_INPUT = 'invalid-nozzle-lip-reflected-boundary-input'
  FAN_REQUIRED = 'converged-nozzle-lip-fan-required'
  CENTERLINE_FAILURE = 'nozzle-lip-centerline-reflection-failure'
  FREE_BOUNDARY_FAILURE = 'nozzle-lip-reflected-free-boundary-failure'
  BOUNDARY_AUDIT_FAILURE = 'nozzle-lip-reflected-boundary-audit-failure'
####


@dataclass(frozen=True, slots=True)
class MocNozzleLipReflectedBoundaryResult:
  """Exact fan lineage, reflected open boundary, and independent audit."""

  status: MocNozzleLipReflectedBoundaryStatus
  source_fan: MocNozzleLipExpansionFanResult
  reflected_boundary: MocReflectedBoundaryResult | None = None
  ambient_boundary_audit: MocAmbientPressureBoundaryResult | None = None
  failed_sample_index: int | None = None
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocNozzleLipReflectedBoundaryStatus):
      raise TypeError('status must be a MocNozzleLipReflectedBoundaryStatus')
    ####
    if not isinstance(self.source_fan, MocNozzleLipExpansionFanResult):
      raise TypeError('source_fan must be a MocNozzleLipExpansionFanResult')
    ####
    if self.reflected_boundary is not None and not isinstance(
      self.reflected_boundary,
      MocReflectedBoundaryResult,
    ):
      raise TypeError('reflected_boundary must be a MocReflectedBoundaryResult or None')
    ####
    if self.ambient_boundary_audit is not None and not isinstance(
      self.ambient_boundary_audit,
      MocAmbientPressureBoundaryResult,
    ):
      raise TypeError(
        'ambient_boundary_audit must be a MocAmbientPressureBoundaryResult or None'
      )
    ####
    if self.failed_sample_index is not None and (
      isinstance(self.failed_sample_index, bool)
      or not isinstance(self.failed_sample_index, int)
      or self.failed_sample_index < 0
    ):
      raise ValueError('failed_sample_index must be a nonnegative integer')
    ####
    if self.status is MocNozzleLipReflectedBoundaryStatus.CONVERGED_OPEN:
      assert self.reflected_boundary is not None
      assert self.ambient_boundary_audit is not None
      fan_states = tuple(sample.state for sample in self.source_fan.samples)
      boundary = self.reflected_boundary
      audit = self.ambient_boundary_audit
      seed = self.source_fan.lip_expansion.boundary_state
      if (
        not boundary.converged
        or not audit.converged
        or self.failed_sample_index is not None
        or len(boundary.centerline_results) != len(fan_states)
        or len(boundary.centerline_states) != len(fan_states)
        or len(boundary.point_results) != len(fan_states)
        or len(boundary.boundary_states) != len(fan_states)
        or len(boundary.boundary_points_m) != len(fan_states)
        or seed is None
        or boundary.seed_boundary_state != seed
        or any(
          result.state != state
          for result, state in zip(
            boundary.centerline_results,
            boundary.centerline_states,
            strict=True,
          )
        )
        or any(
          result.state != state or result.point_m != point
          for result, state, point in zip(
            boundary.point_results,
            boundary.boundary_states,
            boundary.boundary_points_m,
            strict=True,
          )
        )
        or audit.states != (seed, *boundary.boundary_states)
        or audit.points_m
        != ((seed.x_m, seed.y_m), *boundary.boundary_points_m)
      ):
        raise ValueError(
          'a converged open boundary must retain aligned source, march, and audit lineage'
        )
      ####
    elif self.failed_sample_index is not None and self.failed_sample_index >= len(
      self.source_fan.samples
    ):
      raise ValueError('failed_sample_index must refer to a source fan sample')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return self.status is MocNozzleLipReflectedBoundaryStatus.CONVERGED_OPEN
  ####

  @property
  def physical_closure_verified(self) -> bool:
    return False
  ####

  @property
  def shock_fitted(self) -> bool:
    return False
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, object]:
    boundary = self.reflected_boundary
    audit = self.ambient_boundary_audit
    return {
      'status': self.status.value,
      'converged': self.converged,
      'source_fan': self.source_fan.as_report(),
      'reflected_boundary_status': (
        None if boundary is None else boundary.status.value
      ),
      'boundary_point_count': 0 if boundary is None else len(boundary.boundary_points_m),
      'boundary_points_m': (
        [] if boundary is None else [list(point) for point in boundary.boundary_points_m]
      ),
      'boundary_states': (
        []
        if boundary is None
        else [
          {
            'x_m': state.x_m,
            'y_m': state.y_m,
            'theta_rad': state.theta_rad,
            'mach': state.mach,
            'gamma': state.gamma,
            'k_plus_rad': state.k_plus,
            'k_minus_rad': state.k_minus,
          }
          for state in boundary.boundary_states
        ]
      ),
      'ambient_boundary_audit': None if audit is None else audit.as_report(),
      'failed_sample_index': self.failed_sample_index,
      'physical_closure_verified': False,
      'shock_fitted': False,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def _validate_positive_finite(name: str, value: float) -> float:
  if isinstance(value, bool):
    raise ValueError(f'{name} must be finite and positive')
  ####
  numeric = float(value)
  if not isfinite(numeric) or numeric <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return numeric
####


def _partial_boundary(
  status: MocPrimitiveStatus,
  seed: CharacteristicState | None,
  centerline_results: list[CharacteristicPointResult],
  centerline_states: list[CharacteristicState],
  point_results: list[MocFreeBoundaryPointResult],
  boundary_states: list[CharacteristicState],
  boundary_points: list[tuple[float, float]],
  message: str,
) -> MocReflectedBoundaryResult:
  return MocReflectedBoundaryResult(
    status=status,
    seed_boundary_state=seed,
    centerline_results=tuple(centerline_results),
    centerline_states=tuple(centerline_states),
    point_results=tuple(point_results),
    boundary_states=tuple(boundary_states),
    boundary_points_m=tuple(boundary_points),
    message=message,
  )
####


def march_nozzle_lip_fan_to_reflected_boundary(
  fan: MocNozzleLipExpansionFanResult,
  *,
  position_tolerance_m: float = 1.0e-10,
  invariant_tolerance: float = 1.0e-10,
  pressure_tolerance: float = 1.0e-10,
  tangent_tolerance: float = 1.0e-8,
  maximum_iterations: int = 16,
) -> MocNozzleLipReflectedBoundaryResult:
  """Reflect each source fan state at the centerline and reach ambient pressure.

  For every exact nozzle-lip state, the C- characteristic is continued to the
  symmetry line. Its compatible reflected C+ state is then marched to the
  previous ambient-pressure boundary point using the pressure and streamline
  conditions. The complete ordered boundary is independently audited.
  """

  if not isinstance(fan, MocNozzleLipExpansionFanResult):
    raise TypeError('fan must be a MocNozzleLipExpansionFanResult')
  ####
  position_tolerance = _validate_positive_finite(
    'position_tolerance_m', position_tolerance_m
  )
  invariant_tolerance_value = _validate_positive_finite(
    'invariant_tolerance', invariant_tolerance
  )
  pressure_tolerance_value = _validate_positive_finite(
    'pressure_tolerance', pressure_tolerance
  )
  tangent_tolerance_value = _validate_positive_finite(
    'tangent_tolerance', tangent_tolerance
  )
  if (
    isinstance(maximum_iterations, bool)
    or not isinstance(maximum_iterations, int)
    or maximum_iterations < 1
  ):
    raise ValueError('maximum_iterations must be a positive integer')
  ####

  if not fan.converged:
    return MocNozzleLipReflectedBoundaryResult(
      status=MocNozzleLipReflectedBoundaryStatus.FAN_REQUIRED,
      source_fan=fan,
      message='reflected-boundary marching requires a converged source fan',
    )
  ####

  lip = fan.lip_expansion
  seed = lip.boundary_state
  total_pressure = lip.exit_total_pressure_Pa
  ambient_pressure = lip.ambient_pressure_Pa
  if seed is None or total_pressure is None or ambient_pressure is None:
    return MocNozzleLipReflectedBoundaryResult(
      status=MocNozzleLipReflectedBoundaryStatus.INVALID_INPUT,
      source_fan=fan,
      message='converged source fan is missing its lip state or pressure lineage',
    )
  ####

  centerline_results: list[CharacteristicPointResult] = []
  centerline_states: list[CharacteristicState] = []
  point_results: list[MocFreeBoundaryPointResult] = []
  boundary_states: list[CharacteristicState] = []
  boundary_points: list[tuple[float, float]] = []
  previous_boundary = seed

  for index, source_sample in enumerate(fan.samples):
    centerline_result = centerline_characteristic_point(
      source_sample.state,
      CharacteristicFamily.MINUS,
      position_tolerance_m=position_tolerance,
      invariant_tolerance=invariant_tolerance_value,
    )
    centerline_results.append(centerline_result)
    if not centerline_result.converged or centerline_result.state is None:
      partial = _partial_boundary(
        centerline_result.status,
        seed,
        centerline_results,
        centerline_states,
        point_results,
        boundary_states,
        boundary_points,
        f'centerline reflection failed at source sample {index}: {centerline_result.message}',
      )
      return MocNozzleLipReflectedBoundaryResult(
        status=MocNozzleLipReflectedBoundaryStatus.CENTERLINE_FAILURE,
        source_fan=fan,
        reflected_boundary=partial,
        failed_sample_index=index,
        message=partial.message,
      )
    ####
    centerline_states.append(centerline_result.state)

    point_result = solve_ambient_pressure_free_boundary_point(
      centerline_result.state,
      previous_boundary,
      CharacteristicFamily.PLUS,
      total_pressure_Pa=total_pressure,
      ambient_pressure_Pa=ambient_pressure,
      position_tolerance_m=position_tolerance,
      pressure_tolerance=pressure_tolerance_value,
      maximum_iterations=maximum_iterations,
    )
    point_results.append(point_result)
    if not point_result.converged or point_result.state is None or point_result.point_m is None:
      partial = _partial_boundary(
        point_result.status,
        seed,
        centerline_results,
        centerline_states,
        point_results,
        boundary_states,
        boundary_points,
        f'ambient-pressure boundary failed at source sample {index}: {point_result.message}',
      )
      return MocNozzleLipReflectedBoundaryResult(
        status=MocNozzleLipReflectedBoundaryStatus.FREE_BOUNDARY_FAILURE,
        source_fan=fan,
        reflected_boundary=partial,
        failed_sample_index=index,
        message=partial.message,
      )
    ####
    if point_result.point_m[0] <= previous_boundary.x_m + position_tolerance:
      partial = _partial_boundary(
        MocPrimitiveStatus.GEOMETRY_FAILURE,
        seed,
        centerline_results,
        centerline_states,
        point_results,
        boundary_states,
        boundary_points,
        f'ambient-pressure boundary point {index} is not strictly downstream',
      )
      return MocNozzleLipReflectedBoundaryResult(
        status=MocNozzleLipReflectedBoundaryStatus.FREE_BOUNDARY_FAILURE,
        source_fan=fan,
        reflected_boundary=partial,
        failed_sample_index=index,
        message=partial.message,
      )
    ####
    boundary_states.append(point_result.state)
    boundary_points.append(point_result.point_m)
    previous_boundary = point_result.state
  ####

  reflected = _partial_boundary(
    MocPrimitiveStatus.CONVERGED,
    seed,
    centerline_results,
    centerline_states,
    point_results,
    boundary_states,
    boundary_points,
    '',
  )
  boundary_samples = (
    MocAmbientBoundarySample(
      point_m=(seed.x_m, seed.y_m),
      state=seed,
      total_pressure_Pa=total_pressure,
    ),
    *(
      MocAmbientBoundarySample(
        point_m=point,
        state=state,
        total_pressure_Pa=total_pressure,
      )
      for point, state in zip(boundary_points, boundary_states, strict=True)
    ),
  )
  audit = validate_ambient_pressure_boundary(
    boundary_samples,
    ambient_pressure,
    position_tolerance_m=position_tolerance,
    pressure_tolerance=pressure_tolerance_value,
    tangent_tolerance=tangent_tolerance_value,
  )
  if not audit.converged:
    return MocNozzleLipReflectedBoundaryResult(
      status=MocNozzleLipReflectedBoundaryStatus.BOUNDARY_AUDIT_FAILURE,
      source_fan=fan,
      reflected_boundary=reflected,
      ambient_boundary_audit=audit,
      message=f'open reflected boundary failed its independent audit: {audit.message}',
    )
  ####
  return MocNozzleLipReflectedBoundaryResult(
    status=MocNozzleLipReflectedBoundaryStatus.CONVERGED_OPEN,
    source_fan=fan,
    reflected_boundary=reflected,
    ambient_boundary_audit=audit,
  )
####
