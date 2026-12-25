"""Source-bound interpolation for open planar rotational characteristic strips.

This adapter binds a fitted shock trace to the ambient-boundary march derived
from that same trace. It records every interpolation bracket and fraction,
then assembles one open shock-C+/ambient-C- strip. The pressure-matched
boundary may still be only a research reference; this result never asserts
global physical closure or production eligibility.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from enum import Enum
from math import exp, isfinite, log
from typing import Any

from exhaust_plume.models.moc.ambient_boundary import (
  MocAmbientBoundarySample,
  validate_ambient_pressure_boundary,
)
from exhaust_plume.models.moc.ambient_shock_strip import (
  MocAmbientShockBoundaryMarchResult,
)
from exhaust_plume.models.moc.post_shock import MocShockBoundaryFitResult
from exhaust_plume.models.moc.primitives import inverse_prandtl_meyer_angle_rad
from exhaust_plume.models.moc.rotational_characteristics import (
  MocRotationalCharacteristicState,
)
from exhaust_plume.models.moc.rotational_field import (
  MocRotationalCharacteristicFieldResult,
  MocRotationalCharacteristicFieldStatus,
  MocRotationalShockFrontBuildResult,
  assemble_rotational_companion_characteristic_strip,
  build_rotational_shock_front,
)

__all__ = (
  'MocRotationalAmbientInterpolation',
  'MocRotationalSourceStripConfiguration',
  'MocRotationalSourceStripResult',
  'MocRotationalSourceStripStatus',
  'assemble_source_bound_rotational_shock_ambient_strip',
)


class MocRotationalSourceStripStatus(str, Enum):
  """Outcome of binding a shock fit and its ambient companion march."""

  CONVERGED_OPEN = 'converged-open-source-bound-rotational-strip'
  INVALID_INPUT = 'invalid_input'
  SHOCK_FRONT_FAILURE = 'shock-front-source-failure'
  AMBIENT_MARCH_FAILURE = 'ambient-companion-march-failure'
  ATTACHMENT_MISMATCH = 'shock-ambient-attachment-mismatch'
  COMPANION_COVERAGE_FAILURE = 'ambient-companion-coverage-failure'
  COMPANION_STATE_FAILURE = 'ambient-companion-state-failure'
  STRIP_FAILURE = 'rotational-strip-assembly-failure'
####


@dataclass(frozen=True, slots=True)
class MocRotationalSourceStripConfiguration:
  """Numerical tolerances used to build one source-bound open strip."""

  position_tolerance_m: float = 1.0e-10
  shock_angle_tolerance_rad: float = 1.0e-5
  entropy_source_tolerance_over_R: float = 1.0e-8
  ambient_boundary_tolerance: float = 1.0e-8
  compatibility_tolerance: float = 1.0e-10
  orientation_tolerance: float = 1.0e-8

  def __post_init__(self) -> None:
    for name in (
      'position_tolerance_m',
      'shock_angle_tolerance_rad',
      'entropy_source_tolerance_over_R',
      'ambient_boundary_tolerance',
      'compatibility_tolerance',
      'orientation_tolerance',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isfinite(float(value)) or float(value) <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, float(value))
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class MocRotationalAmbientInterpolation:
  """One interpolated ambient state and its exact source-sample bracket."""

  shock_sample_index: int
  ambient_lower_sample_index: int
  ambient_upper_sample_index: int
  interpolation_fraction: float
  target_x_m: float
  lower_source_x_m: float
  upper_source_x_m: float
  lower_total_pressure_Pa: float
  upper_total_pressure_Pa: float
  state: MocRotationalCharacteristicState

  def __post_init__(self) -> None:
    for name in (
      'shock_sample_index',
      'ambient_lower_sample_index',
      'ambient_upper_sample_index',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a non-negative integer')
      ####
    ####
    if self.ambient_upper_sample_index < self.ambient_lower_sample_index:
      raise ValueError('ambient interpolation indices must be ordered')
    ####
    if not isfinite(float(self.interpolation_fraction)) or not (
      0.0 <= self.interpolation_fraction <= 1.0
    ):
      raise ValueError('interpolation_fraction must be finite and within [0, 1]')
    ####
    for name in (
      'target_x_m',
      'lower_source_x_m',
      'upper_source_x_m',
      'lower_total_pressure_Pa',
      'upper_total_pressure_Pa',
    ):
      value = float(getattr(self, name))
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, value)
    ####
    if self.lower_total_pressure_Pa <= 0.0 or self.upper_total_pressure_Pa <= 0.0:
      raise ValueError('ambient source total pressures must be positive')
    ####
    if not isinstance(self.state, MocRotationalCharacteristicState):
      raise TypeError('state must be a MocRotationalCharacteristicState')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class MocRotationalSourceStripResult:
  """A source-bound, connected local strip whose global closure is unproven."""

  status: MocRotationalSourceStripStatus
  shock_front_result: MocRotationalShockFrontBuildResult | None
  ambient_march: MocAmbientShockBoundaryMarchResult | None
  interpolation_lineage: tuple[MocRotationalAmbientInterpolation, ...]
  companion_front: tuple[MocRotationalCharacteristicState, ...]
  field: MocRotationalCharacteristicFieldResult | None
  reference_total_pressure_Pa: float | None
  ambient_pressure_Pa: float | None
  configuration: MocRotationalSourceStripConfiguration
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocRotationalSourceStripStatus):
      raise TypeError('status must be a MocRotationalSourceStripStatus')
    ####
    if self.shock_front_result is not None and not isinstance(
      self.shock_front_result,
      MocRotationalShockFrontBuildResult,
    ):
      raise TypeError('shock_front_result has an invalid type')
    ####
    if self.ambient_march is not None and not isinstance(
      self.ambient_march,
      MocAmbientShockBoundaryMarchResult,
    ):
      raise TypeError('ambient_march has an invalid type')
    ####
    if self.field is not None and not isinstance(
      self.field,
      MocRotationalCharacteristicFieldResult,
    ):
      raise TypeError('field has an invalid type')
    ####
    if not isinstance(self.configuration, MocRotationalSourceStripConfiguration):
      raise TypeError('configuration must be a MocRotationalSourceStripConfiguration')
    ####
    lineage = tuple(self.interpolation_lineage)
    if any(not isinstance(item, MocRotationalAmbientInterpolation) for item in lineage):
      raise TypeError('interpolation_lineage contains an invalid record')
    ####
    object.__setattr__(self, 'interpolation_lineage', lineage)
    companion = tuple(self.companion_front)
    if any(not isinstance(state, MocRotationalCharacteristicState) for state in companion):
      raise TypeError('companion_front contains an invalid state')
    ####
    object.__setattr__(self, 'companion_front', companion)
    for name in ('reference_total_pressure_Pa', 'ambient_pressure_Pa'):
      value = getattr(self, name)
      if value is not None and (not isfinite(float(value)) or float(value) <= 0.0):
        raise ValueError(f'{name} must be finite and positive when supplied')
      ####
    ####
    if self.status is MocRotationalSourceStripStatus.CONVERGED_OPEN and (
      self.field is None or not self.field.converged
    ):
      raise ValueError('CONVERGED_OPEN requires a converged open field')
    ####
  ####

  @property
  def converged_open(self) -> bool:
    return self.status is MocRotationalSourceStripStatus.CONVERGED_OPEN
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

  def as_report(self) -> dict[str, object]:
    return {
      'status': self.status.value,
      'converged_open': self.converged_open,
      'shock_front_status': (
        None if self.shock_front_result is None else self.shock_front_result.status.value
      ),
      'ambient_march_status': (
        None if self.ambient_march is None else self.ambient_march.status.value
      ),
      'ambient_pressure_Pa': self.ambient_pressure_Pa,
      'ambient_pressure_target_source': (
        None
        if self.ambient_march is None
        else self.ambient_march.ambient_boundary.ambient_pressure_target_source
      ),
      'reference_total_pressure_Pa': self.reference_total_pressure_Pa,
      'configuration': {
        'position_tolerance_m': self.configuration.position_tolerance_m,
        'shock_angle_tolerance_rad': self.configuration.shock_angle_tolerance_rad,
        'entropy_source_tolerance_over_R': self.configuration.entropy_source_tolerance_over_R,
        'ambient_boundary_tolerance': self.configuration.ambient_boundary_tolerance,
        'compatibility_tolerance': self.configuration.compatibility_tolerance,
        'orientation_tolerance': self.configuration.orientation_tolerance,
      },
      'interpolation_count': len(self.interpolation_lineage),
      'interpolation_lineage': [
        {
          'shock_sample_index': item.shock_sample_index,
          'ambient_lower_sample_index': item.ambient_lower_sample_index,
          'ambient_upper_sample_index': item.ambient_upper_sample_index,
          'interpolation_fraction': item.interpolation_fraction,
          'target_x_m': item.target_x_m,
          'source_x_bracket_m': [
            item.lower_source_x_m,
            item.upper_source_x_m,
          ],
          'source_total_pressure_bracket_Pa': [
            item.lower_total_pressure_Pa,
            item.upper_total_pressure_Pa,
          ],
          'state': {
            'x_m': item.state.x_m,
            'y_m': item.state.y_m,
            'theta_rad': item.state.theta_rad,
            'mach': item.state.mach,
            'entropy_over_R': item.state.entropy_over_R,
            'gamma': item.state.gamma,
          },
        }
        for item in self.interpolation_lineage
      ],
      'field': None if self.field is None else self.field.as_report(),
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def _result(
  status: MocRotationalSourceStripStatus,
  message: str,
  *,
  shock_front_result: MocRotationalShockFrontBuildResult | None = None,
  ambient_march: MocAmbientShockBoundaryMarchResult | None = None,
  interpolation_lineage: tuple[MocRotationalAmbientInterpolation, ...] = (),
  companion_front: tuple[MocRotationalCharacteristicState, ...] = (),
  field: MocRotationalCharacteristicFieldResult | None = None,
  reference_total_pressure_Pa: float | None = None,
  ambient_pressure_Pa: float | None = None,
  configuration: MocRotationalSourceStripConfiguration | None = None,
) -> MocRotationalSourceStripResult:
  return MocRotationalSourceStripResult(
    status=status,
    shock_front_result=shock_front_result,
    ambient_march=ambient_march,
    interpolation_lineage=interpolation_lineage,
    companion_front=companion_front,
    field=field,
    reference_total_pressure_Pa=reference_total_pressure_Pa,
    ambient_pressure_Pa=ambient_pressure_Pa,
    configuration=(
      MocRotationalSourceStripConfiguration()
      if configuration is None
      else configuration
    ),
    message=message,
  )
####


def _relative_mismatch(first: float, second: float) -> float:
  return abs(float(first) - float(second)) / max(abs(float(first)), abs(float(second)), 1.0)
####


def _ambient_interpolation_bracket(
  target_x_m: float,
  source_x: tuple[float, ...],
  *,
  position_tolerance_m: float,
) -> tuple[int, int, float] | None:
  if target_x_m < source_x[0] - position_tolerance_m:
    return None
  ####
  if target_x_m > source_x[-1] + position_tolerance_m:
    return None
  ####
  insertion = bisect_right(source_x, target_x_m)
  lower = max(0, min(insertion - 1, len(source_x) - 1))
  upper = max(0, min(insertion, len(source_x) - 1))
  if abs(target_x_m - source_x[lower]) <= position_tolerance_m:
    return lower, lower, 0.0
  ####
  if abs(target_x_m - source_x[upper]) <= position_tolerance_m:
    return upper, upper, 0.0
  ####
  if lower == upper or source_x[upper] <= source_x[lower]:
    return None
  ####
  fraction = (target_x_m - source_x[lower]) / (source_x[upper] - source_x[lower])
  if not 0.0 < fraction < 1.0:
    return None
  ####
  return lower, upper, fraction
####


def assemble_source_bound_rotational_shock_ambient_strip(
  shock_fit: MocShockBoundaryFitResult,
  ambient_march: MocAmbientShockBoundaryMarchResult,
  *,
  position_tolerance_m: float = 1.0e-10,
  shock_angle_tolerance_rad: float = 1.0e-5,
  entropy_source_tolerance_over_R: float = 1.0e-8,
  ambient_boundary_tolerance: float = 1.0e-8,
  compatibility_tolerance: float = 1.0e-10,
  orientation_tolerance: float = 1.0e-8,
) -> MocRotationalSourceStripResult:
  """Resample a matched ambient march onto the fitted shock's x coordinates.

  Flow angle, Prandtl-Meyer angle, and log total pressure are linearly
  interpolated in x. Mach is reconstructed from the interpolated
  Prandtl-Meyer angle, and entropy is derived from the same total-pressure
  reference used by the fitted shock. The common attachment point is checked
  and omitted from the zero-width strip. No ambient extrapolation or global
  physical-closure claim is allowed.
  """

  configuration = MocRotationalSourceStripConfiguration(
    position_tolerance_m=position_tolerance_m,
    shock_angle_tolerance_rad=shock_angle_tolerance_rad,
    entropy_source_tolerance_over_R=entropy_source_tolerance_over_R,
    ambient_boundary_tolerance=ambient_boundary_tolerance,
    compatibility_tolerance=compatibility_tolerance,
    orientation_tolerance=orientation_tolerance,
  )
  position_tolerance_m = configuration.position_tolerance_m
  shock_angle_tolerance_rad = configuration.shock_angle_tolerance_rad
  entropy_source_tolerance_over_R = configuration.entropy_source_tolerance_over_R
  ambient_boundary_tolerance = configuration.ambient_boundary_tolerance
  compatibility_tolerance = configuration.compatibility_tolerance
  orientation_tolerance = configuration.orientation_tolerance

  def fail(
    status: MocRotationalSourceStripStatus,
    message: str,
    **kwargs: Any,
  ) -> MocRotationalSourceStripResult:
    return _result(
      status,
      message,
      configuration=configuration,
      **kwargs,
    )
  ####

  if not isinstance(shock_fit, MocShockBoundaryFitResult):
    return fail(
      MocRotationalSourceStripStatus.INVALID_INPUT,
      'shock_fit must be a MocShockBoundaryFitResult',
    )
  ####
  if not isinstance(ambient_march, MocAmbientShockBoundaryMarchResult):
    return fail(
      MocRotationalSourceStripStatus.INVALID_INPUT,
      'ambient_march must be a MocAmbientShockBoundaryMarchResult',
    )
  ####
  shock_front = build_rotational_shock_front(
    shock_fit,
    shock_angle_tolerance_rad=shock_angle_tolerance_rad,
    entropy_source_tolerance_over_R=entropy_source_tolerance_over_R,
    position_tolerance_m=position_tolerance_m,
  )
  if not shock_front.converged:
    return fail(
      MocRotationalSourceStripStatus.SHOCK_FRONT_FAILURE,
      shock_front.message,
      shock_front_result=shock_front,
      ambient_march=ambient_march,
    )
  ####
  if not ambient_march.converged or not ambient_march.ambient_boundary.converged:
    return fail(
      MocRotationalSourceStripStatus.AMBIENT_MARCH_FAILURE,
      ambient_march.message or ambient_march.ambient_boundary.message,
      shock_front_result=shock_front,
      ambient_march=ambient_march,
    )
  ####

  shock_samples = tuple(shock_fit.boundary_states)
  ambient_samples = tuple(ambient_march.boundary_samples)
  ambient_boundary = ambient_march.ambient_boundary
  if (
    len(shock_front.states) < 3
    or len(shock_samples) != len(shock_front.states)
    or len(ambient_samples) != len(shock_samples)
    or len(ambient_march.point_results) != len(ambient_samples)
    or len(ambient_boundary.points_m) != len(ambient_samples)
    or len(ambient_boundary.states) != len(ambient_samples)
    or len(ambient_boundary.total_pressure_Pa) != len(ambient_samples)
    or len(ambient_boundary.static_pressure_Pa) != len(ambient_samples)
  ):
    return fail(
      MocRotationalSourceStripStatus.INVALID_INPUT,
      'shock, ambient march, and accepted boundary sample arrays must align',
      shock_front_result=shock_front,
      ambient_march=ambient_march,
    )
  ####

  reference_total_pressure = shock_samples[0].downstream_total_pressure_Pa
  if not isfinite(reference_total_pressure) or reference_total_pressure <= 0.0:
    return fail(
      MocRotationalSourceStripStatus.INVALID_INPUT,
      'first shock downstream total pressure must be finite and positive',
      shock_front_result=shock_front,
      ambient_march=ambient_march,
    )
  ####
  ambient_pressure = ambient_boundary.ambient_pressure_Pa
  if ambient_pressure is None:
    return fail(
      MocRotationalSourceStripStatus.INVALID_INPUT,
      'accepted ambient boundary must retain its pressure target',
      shock_front_result=shock_front,
      ambient_march=ambient_march,
    )
  ####
  if any(not isinstance(sample, MocAmbientBoundarySample) for sample in ambient_samples):
    return fail(
      MocRotationalSourceStripStatus.INVALID_INPUT,
      'ambient march contains an untyped boundary sample',
      shock_front_result=shock_front,
      ambient_march=ambient_march,
      reference_total_pressure_Pa=reference_total_pressure,
      ambient_pressure_Pa=ambient_pressure,
    )
  ####
  rechecked_boundary = validate_ambient_pressure_boundary(
    ambient_samples,
    ambient_pressure,
    position_tolerance_m=position_tolerance_m,
    pressure_tolerance=ambient_boundary_tolerance,
    tangent_tolerance=ambient_boundary_tolerance,
  )
  if not rechecked_boundary.converged:
    return fail(
      MocRotationalSourceStripStatus.AMBIENT_MARCH_FAILURE,
      f'independent ambient-boundary audit failed: {rechecked_boundary.message}',
      shock_front_result=shock_front,
      ambient_march=ambient_march,
      reference_total_pressure_Pa=reference_total_pressure,
      ambient_pressure_Pa=ambient_pressure,
    )
  ####

  gamma = shock_front.states[0].gamma
  source_x = tuple(float(sample.point_m[0]) for sample in ambient_samples)
  if any(
    not isfinite(x)
    or abs(sample.state.x_m - x) > position_tolerance_m
    or abs(sample.state.y_m - sample.point_m[1]) > position_tolerance_m
    or abs(sample.state.gamma - gamma) > entropy_source_tolerance_over_R
    for x, sample in zip(source_x, ambient_samples, strict=True)
  ) or any(second <= first for first, second in zip(source_x, source_x[1:])):
    return fail(
      MocRotationalSourceStripStatus.INVALID_INPUT,
      'ambient source samples must be finite, aligned, and strictly downstream',
      shock_front_result=shock_front,
      ambient_march=ambient_march,
      reference_total_pressure_Pa=reference_total_pressure,
      ambient_pressure_Pa=ambient_pressure,
    )
  ####

  for index, (shock_sample, ambient_sample, accepted_point, accepted_state, accepted_p0) in enumerate(
    zip(
      shock_samples,
      ambient_samples,
      ambient_boundary.points_m,
      ambient_boundary.states,
      ambient_boundary.total_pressure_Pa,
      strict=True,
    )
  ):
    point_res = ambient_march.point_results[index]
    if (
      any(
        abs(float(first) - float(second)) > position_tolerance_m
        for first, second in zip(ambient_sample.point_m, accepted_point, strict=True)
      )
      or abs(ambient_sample.state.theta_rad - accepted_state.theta_rad)
      > compatibility_tolerance
      or abs(ambient_sample.state.mach - accepted_state.mach) > compatibility_tolerance
      or abs(ambient_sample.total_pressure_Pa - accepted_p0)
      > entropy_source_tolerance_over_R * accepted_p0
      or abs(ambient_sample.state.k_plus - shock_sample.state.k_plus)
      > compatibility_tolerance
      or abs(ambient_sample.total_pressure_Pa - shock_sample.downstream_total_pressure_Pa)
      > entropy_source_tolerance_over_R * shock_sample.downstream_total_pressure_Pa
      or point_res.state is None
      or point_res.point_m is None
      or abs(point_res.state.theta_rad - ambient_sample.state.theta_rad)
      > compatibility_tolerance
      or abs(point_res.state.mach - ambient_sample.state.mach) > compatibility_tolerance
      or abs(point_res.state.gamma - ambient_sample.state.gamma)
      > entropy_source_tolerance_over_R
      or abs(point_res.point_m[0] - ambient_sample.point_m[0]) > position_tolerance_m
      or abs(point_res.point_m[1] - ambient_sample.point_m[1]) > position_tolerance_m
    ):
      return fail(
        MocRotationalSourceStripStatus.ATTACHMENT_MISMATCH,
        f'ambient sample {index} does not retain its shock C+ source lineage',
        shock_front_result=shock_front,
        ambient_march=ambient_march,
        reference_total_pressure_Pa=reference_total_pressure,
        ambient_pressure_Pa=ambient_pressure,
      )
    ####
  ####

  attachment_shock = shock_front.states[0]
  attachment_ambient = ambient_samples[0]
  if (
    abs(attachment_shock.x_m - attachment_ambient.point_m[0]) > position_tolerance_m
    or abs(attachment_shock.y_m - attachment_ambient.point_m[1]) > position_tolerance_m
    or abs(attachment_shock.theta_rad - attachment_ambient.state.theta_rad)
    > compatibility_tolerance
    or abs(attachment_shock.mach - attachment_ambient.state.mach)
    > compatibility_tolerance
    or abs(attachment_shock.gamma - attachment_ambient.state.gamma)
    > entropy_source_tolerance_over_R
    or _relative_mismatch(
      reference_total_pressure,
      attachment_ambient.total_pressure_Pa,
    )
    > entropy_source_tolerance_over_R
  ):
    return fail(
      MocRotationalSourceStripStatus.ATTACHMENT_MISMATCH,
      'shock and ambient traces do not share the same attached state',
      shock_front_result=shock_front,
      ambient_march=ambient_march,
      reference_total_pressure_Pa=reference_total_pressure,
      ambient_pressure_Pa=ambient_pressure,
    )
  ####

  lineage: list[MocRotationalAmbientInterpolation] = []
  for shock_index, shock_state in enumerate(shock_front.states[1:], start=1):
    bracket = _ambient_interpolation_bracket(
      shock_state.x_m,
      source_x,
      position_tolerance_m=position_tolerance_m,
    )
    if bracket is None:
      return fail(
        MocRotationalSourceStripStatus.COMPANION_COVERAGE_FAILURE,
        f'ambient boundary does not cover shock sample {shock_index} without extrapolation',
        shock_front_result=shock_front,
        ambient_march=ambient_march,
        interpolation_lineage=tuple(lineage),
        reference_total_pressure_Pa=reference_total_pressure,
        ambient_pressure_Pa=ambient_pressure,
      )
    ####
    lower, upper, fraction = bracket
    lower_sample = ambient_samples[lower]
    upper_sample = ambient_samples[upper]
    try:
      theta = _interpolate(
        lower_sample.state.theta_rad,
        upper_sample.state.theta_rad,
        fraction,
      )
      nu = _interpolate(lower_sample.state.nu_rad, upper_sample.state.nu_rad, fraction)
      y_m = _interpolate(lower_sample.point_m[1], upper_sample.point_m[1], fraction)
      total_pressure = exp(
        _interpolate(
          log(lower_sample.total_pressure_Pa),
          log(upper_sample.total_pressure_Pa),
          fraction,
        )
      )
      inverse = inverse_prandtl_meyer_angle_rad(nu, gamma)
      if not inverse.converged or inverse.value is None:
        raise ValueError(inverse.message or 'interpolated Prandtl-Meyer angle is outside domain')
      ####
      state = MocRotationalCharacteristicState(
        x_m=shock_state.x_m,
        y_m=y_m,
        theta_rad=theta,
        mach=inverse.value,
        entropy_over_R=-log(total_pressure / reference_total_pressure),
        gamma=gamma,
      )
    except (ArithmeticError, FloatingPointError, ValueError) as error:
      return fail(
        MocRotationalSourceStripStatus.COMPANION_STATE_FAILURE,
        f'ambient interpolation at shock sample {shock_index} failed: {error}',
        shock_front_result=shock_front,
        ambient_march=ambient_march,
        interpolation_lineage=tuple(lineage),
        reference_total_pressure_Pa=reference_total_pressure,
        ambient_pressure_Pa=ambient_pressure,
      )
    ####
    record = MocRotationalAmbientInterpolation(
      shock_sample_index=shock_index,
      ambient_lower_sample_index=lower,
      ambient_upper_sample_index=upper,
      interpolation_fraction=fraction,
      target_x_m=shock_state.x_m,
      lower_source_x_m=source_x[lower],
      upper_source_x_m=source_x[upper],
      lower_total_pressure_Pa=lower_sample.total_pressure_Pa,
      upper_total_pressure_Pa=upper_sample.total_pressure_Pa,
      state=state,
    )
    lineage.append(record)
  ####

  shock_for_strip = tuple(shock_front.states[1:])
  companion_for_strip = tuple(record.state for record in lineage)
  field = assemble_rotational_companion_characteristic_strip(
    shock_for_strip,
    companion_for_strip,
    position_tolerance_m=position_tolerance_m,
    compatibility_tolerance=compatibility_tolerance,
    orientation_tolerance=orientation_tolerance,
  )
  if field.status is not MocRotationalCharacteristicFieldStatus.CONVERGED_OPEN:
    return fail(
      MocRotationalSourceStripStatus.STRIP_FAILURE,
      field.message,
      shock_front_result=shock_front,
      ambient_march=ambient_march,
      interpolation_lineage=tuple(lineage),
      companion_front=companion_for_strip,
      field=field,
      reference_total_pressure_Pa=reference_total_pressure,
      ambient_pressure_Pa=ambient_pressure,
    )
  ####
  return fail(
    MocRotationalSourceStripStatus.CONVERGED_OPEN,
    'source-bound one-layer strip assembled; global physical closure remains open',
    shock_front_result=shock_front,
    ambient_march=ambient_march,
    interpolation_lineage=tuple(lineage),
    companion_front=companion_for_strip,
    field=field,
    reference_total_pressure_Pa=reference_total_pressure,
    ambient_pressure_Pa=ambient_pressure,
  )
####


def _interpolate(first: float, second: float, fraction: float) -> float:
  return float(first) + float(fraction) * (float(second) - float(first))
####
