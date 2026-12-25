"""Local perfect-gas expansion state at an underexpanded nozzle lip.

This boundary condition derives the initial free-jet turning state from the
nozzle-exit state and ambient pressure. It is a source condition for a later
characteristic-net solve; it does not construct the downstream plume field.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isclose, isfinite
from sys import float_info

from exhaust_plume.models.moc.primitives import (
  CharacteristicFamily,
  CharacteristicState,
  inverse_prandtl_meyer_angle_rad,
  prandtl_meyer_angle_rad,
  supersonic_mach_from_stagnation_pressure_ratio,
)

__all__ = (
  'MocNozzleLipExpansionFanResult',
  'MocNozzleLipExpansionFanSample',
  'MocNozzleLipExpansionFanStatus',
  'MocNozzleLipExpansionResult',
  'MocNozzleLipExpansionStatus',
  'sample_moc_nozzle_lip_expansion_fan',
  'solve_moc_nozzle_lip_expansion',
)


class MocNozzleLipExpansionStatus(str, Enum):
  """Outcome of the isentropic nozzle-lip pressure-relief calculation."""

  CONVERGED = 'converged-nozzle-lip-expansion'
  INVALID_INPUT = 'invalid-input'
  NOT_UNDEREXPANDED = 'not-underexpanded'
  MACH_INVERSION_FAILURE = 'nozzle-lip-mach-inversion-failure'
  NUMERICAL_FAILURE = 'nozzle-lip-expansion-numerical-failure'
####


@dataclass(frozen=True, slots=True)
class MocNozzleLipExpansionResult:
  """Ambient-matched state and turning angle at the nozzle lip.

  The boundary state shares the nozzle-exit coordinates. Its flow angle is
  advanced by the Prandtl--Meyer change while the simple-wave invariant
  ``theta - nu`` remains constant. The model assumes a calorically perfect gas,
  constant stagnation pressure, and an isentropic expansion before any shock
  or mixing interaction.
  """

  status: MocNozzleLipExpansionStatus
  exit_state: CharacteristicState | None = None
  boundary_state: CharacteristicState | None = None
  exit_total_pressure_Pa: float | None = None
  ambient_pressure_Pa: float | None = None
  exit_static_pressure_Pa: float | None = None
  boundary_static_pressure_Pa: float | None = None
  exit_prandtl_meyer_angle_rad: float | None = None
  boundary_prandtl_meyer_angle_rad: float | None = None
  initial_turning_angle_rad: float | None = None
  k_plus_residual_rad: float | None = None
  relative_pressure_residual: float | None = None
  message: str = ''

  @property
  def converged(self) -> bool:
    return self.status is MocNozzleLipExpansionStatus.CONVERGED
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
      'status': self.status.value,
      'converged': self.converged,
      'exit_total_pressure_Pa': self.exit_total_pressure_Pa,
      'ambient_pressure_Pa': self.ambient_pressure_Pa,
      'exit_static_pressure_Pa': self.exit_static_pressure_Pa,
      'boundary_static_pressure_Pa': self.boundary_static_pressure_Pa,
      'exit_prandtl_meyer_angle_rad': self.exit_prandtl_meyer_angle_rad,
      'boundary_prandtl_meyer_angle_rad': self.boundary_prandtl_meyer_angle_rad,
      'initial_turning_angle_rad': self.initial_turning_angle_rad,
      'k_plus_residual_rad': self.k_plus_residual_rad,
      'relative_pressure_residual': self.relative_pressure_residual,
      'physical_closure_verified': self.physical_closure_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


class MocNozzleLipExpansionFanStatus(str, Enum):
  """Outcome of sampling the source-owned isentropic lip fan."""

  CONVERGED = 'converged-nozzle-lip-expansion-fan'
  INVALID_INPUT = 'invalid-nozzle-lip-expansion-fan-input'
  LIP_EXPANSION_REQUIRED = 'converged-nozzle-lip-expansion-required'
  NO_EXPANSION = 'no-nozzle-lip-expansion-fan'
  STATE_RECONSTRUCTION_FAILURE = 'nozzle-lip-fan-state-reconstruction-failure'
####


@dataclass(frozen=True, slots=True)
class MocNozzleLipExpansionFanSample:
  """One state and characteristic ray in the centered lip expansion fan."""

  sample_index: int
  expansion_fraction: float
  state: CharacteristicState
  static_pressure_Pa: float
  total_pressure_Pa: float

  def __post_init__(self) -> None:
    if (
      isinstance(self.sample_index, bool)
      or not isinstance(self.sample_index, int)
      or self.sample_index < 0
    ):
      raise ValueError('sample_index must be a nonnegative integer')
    ####
    if not isinstance(self.state, CharacteristicState):
      raise TypeError('state must be a CharacteristicState')
    ####
    fraction = float(self.expansion_fraction)
    static_pressure = float(self.static_pressure_Pa)
    total_pressure = float(self.total_pressure_Pa)
    if not isfinite(fraction) or not 0.0 <= fraction <= 1.0:
      raise ValueError('expansion_fraction must be finite and between zero and one')
    ####
    if not isfinite(static_pressure) or static_pressure <= 0.0:
      raise ValueError('static_pressure_Pa must be finite and positive')
    ####
    if not isfinite(total_pressure) or total_pressure <= static_pressure:
      raise ValueError('total_pressure_Pa must exceed finite static pressure')
    ####
    object.__setattr__(self, 'expansion_fraction', fraction)
    object.__setattr__(self, 'static_pressure_Pa', static_pressure)
    object.__setattr__(self, 'total_pressure_Pa', total_pressure)
  ####

  @property
  def characteristic_family(self) -> CharacteristicFamily:
    """The source fan preserves ``theta - nu`` along C+ in this convention."""

    return CharacteristicFamily.PLUS
  ####

  @property
  def characteristic_angle_rad(self) -> float:
    return self.state.theta_rad + self.state.mu_rad
  ####

  @property
  def characteristic_direction(self) -> tuple[float, float]:
    return self.state.direction(self.characteristic_family)
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'sample_index': self.sample_index,
      'expansion_fraction': self.expansion_fraction,
      'source_point_m': [self.state.x_m, self.state.y_m],
      'mach': self.state.mach,
      'flow_angle_rad': self.state.theta_rad,
      'prandtl_meyer_angle_rad': self.state.nu_rad,
      'k_plus_rad': self.state.k_plus,
      'characteristic_family': self.characteristic_family.value,
      'characteristic_angle_rad': self.characteristic_angle_rad,
      'characteristic_direction': list(self.characteristic_direction),
      'static_pressure_Pa': self.static_pressure_Pa,
      'total_pressure_Pa': self.total_pressure_Pa,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocNozzleLipExpansionFanResult:
  """Sampled centered simple-wave source data, not a downstream plume field."""

  status: MocNozzleLipExpansionFanStatus
  lip_expansion: MocNozzleLipExpansionResult
  samples: tuple[MocNozzleLipExpansionFanSample, ...] = ()
  maximum_k_plus_residual_rad: float | None = None
  maximum_pressure_residual: float | None = None
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocNozzleLipExpansionFanStatus):
      raise TypeError('status must be a MocNozzleLipExpansionFanStatus')
    ####
    if not isinstance(self.lip_expansion, MocNozzleLipExpansionResult):
      raise TypeError('lip_expansion must be a MocNozzleLipExpansionResult')
    ####
    samples = tuple(self.samples)
    if any(not isinstance(sample, MocNozzleLipExpansionFanSample) for sample in samples):
      raise TypeError('samples must contain MocNozzleLipExpansionFanSample values')
    ####
    if tuple(sample.sample_index for sample in samples) != tuple(range(len(samples))):
      raise ValueError('fan sample indices must be contiguous from zero')
    ####
    for name in ('maximum_k_plus_residual_rad', 'maximum_pressure_residual'):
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
    if self.status is MocNozzleLipExpansionFanStatus.CONVERGED:
      if len(samples) < 2 or not self.lip_expansion.converged:
        raise ValueError('a converged fan needs a converged lip state and at least two samples')
      ####
      if (
        self.maximum_k_plus_residual_rad is None
        or self.maximum_k_plus_residual_rad > 1.0e-10
        or self.maximum_pressure_residual is None
        or self.maximum_pressure_residual > 1.0e-10
      ):
        raise ValueError('a converged fan must pass its invariant and pressure gates')
      ####
      assert self.lip_expansion.exit_state is not None
      assert self.lip_expansion.boundary_state is not None
      assert self.lip_expansion.exit_total_pressure_Pa is not None
      assert self.lip_expansion.ambient_pressure_Pa is not None
      assert self.lip_expansion.exit_static_pressure_Pa is not None
      source_state = self.lip_expansion.exit_state
      expected_fractions = tuple(
        index / (len(samples) - 1) for index in range(len(samples))
      )
      actual_fractions = tuple(sample.expansion_fraction for sample in samples)
      maximum_invariant_residual = max(
        abs(sample.state.k_plus - source_state.k_plus) for sample in samples
      )
      endpoint_pressure_residual = max(
        abs(samples[0].static_pressure_Pa - self.lip_expansion.exit_static_pressure_Pa)
        / max(self.lip_expansion.exit_static_pressure_Pa, 1.0),
        abs(samples[-1].static_pressure_Pa - self.lip_expansion.ambient_pressure_Pa)
        / max(self.lip_expansion.ambient_pressure_Pa, 1.0),
      )
      if (
        samples[0].state != self.lip_expansion.exit_state
        or samples[-1].state != self.lip_expansion.boundary_state
        or any(actual != expected for actual, expected in zip(actual_fractions, expected_fractions, strict=True))
        or any(
          sample.state.x_m != source_state.x_m
          or sample.state.y_m != source_state.y_m
          or sample.state.gamma != source_state.gamma
          or not isclose(
            sample.total_pressure_Pa,
            self.lip_expansion.exit_total_pressure_Pa,
            rel_tol=1.0e-12,
            abs_tol=1.0e-12,
          )
          for sample in samples
        )
        or any(
          previous.static_pressure_Pa <= current.static_pressure_Pa
          for previous, current in zip(samples, samples[1:])
        )
        or maximum_invariant_residual > 1.0e-10
        or endpoint_pressure_residual > 1.0e-10
        or not isclose(
          maximum_invariant_residual,
          self.maximum_k_plus_residual_rad,
          rel_tol=1.0e-9,
          abs_tol=1.0e-12,
        )
        or not isclose(
          endpoint_pressure_residual,
          self.maximum_pressure_residual,
          rel_tol=1.0e-9,
          abs_tol=1.0e-12,
        )
      ):
        raise ValueError(
          'fan sample order, simple-wave invariant, source, or pressure lineage is inconsistent'
        )
      ####
    ####
    object.__setattr__(self, 'samples', samples)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return self.status is MocNozzleLipExpansionFanStatus.CONVERGED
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
      'status': self.status.value,
      'converged': self.converged,
      'sample_count': len(self.samples),
      'source_point_m': (
        None
        if self.lip_expansion.exit_state is None
        else [self.lip_expansion.exit_state.x_m, self.lip_expansion.exit_state.y_m]
      ),
      'characteristic_family': CharacteristicFamily.PLUS.value,
      'maximum_k_plus_residual_rad': self.maximum_k_plus_residual_rad,
      'maximum_pressure_residual': self.maximum_pressure_residual,
      'physical_closure_verified': self.physical_closure_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'samples': [sample.as_report() for sample in self.samples],
      'message': self.message,
    }
  ####
####


def sample_moc_nozzle_lip_expansion_fan(
  lip_expansion: MocNozzleLipExpansionResult,
  *,
  sample_count: int = 17,
) -> MocNozzleLipExpansionFanResult:
  """Sample isentropic C+ states between the nozzle exit and ambient match.

  Samples are uniform in Prandtl--Meyer angle. Each state remains at the exact
  nozzle-lip source point and carries constant total pressure. The returned
  characteristic rays are initial source data only; this function does not
  march them through the plume or reflect them from the free boundary.
  """

  if not isinstance(lip_expansion, MocNozzleLipExpansionResult):
    raise TypeError('lip_expansion must be a MocNozzleLipExpansionResult')
  ####
  if (
    isinstance(sample_count, bool)
    or not isinstance(sample_count, int)
    or sample_count < 2
  ):
    return MocNozzleLipExpansionFanResult(
      status=MocNozzleLipExpansionFanStatus.INVALID_INPUT,
      lip_expansion=lip_expansion,
      message='sample_count must be an integer of at least two',
    )
  ####
  if not lip_expansion.converged:
    return MocNozzleLipExpansionFanResult(
      status=MocNozzleLipExpansionFanStatus.LIP_EXPANSION_REQUIRED,
      lip_expansion=lip_expansion,
      message='fan sampling requires a converged ambient-matched lip expansion',
    )
  ####
  exit_state = lip_expansion.exit_state
  boundary_state = lip_expansion.boundary_state
  total_pressure = lip_expansion.exit_total_pressure_Pa
  ambient_pressure = lip_expansion.ambient_pressure_Pa
  exit_pressure = lip_expansion.exit_static_pressure_Pa
  exit_nu = lip_expansion.exit_prandtl_meyer_angle_rad
  boundary_nu = lip_expansion.boundary_prandtl_meyer_angle_rad
  if (
    exit_state is None
    or boundary_state is None
    or total_pressure is None
    or ambient_pressure is None
    or exit_pressure is None
    or exit_nu is None
    or boundary_nu is None
  ):
    return MocNozzleLipExpansionFanResult(
      status=MocNozzleLipExpansionFanStatus.LIP_EXPANSION_REQUIRED,
      lip_expansion=lip_expansion,
      message='converged lip result is missing its source or endpoint data',
    )
  ####
  if boundary_nu <= exit_nu:
    return MocNozzleLipExpansionFanResult(
      status=MocNozzleLipExpansionFanStatus.NO_EXPANSION,
      lip_expansion=lip_expansion,
      message='pressure-matched lip state has no expansion fan to sample',
    )
  ####

  samples: list[MocNozzleLipExpansionFanSample] = []
  maximum_invariant_residual = 0.0
  maximum_pressure_residual = 0.0
  for index in range(sample_count):
    fraction = index / (sample_count - 1)
    if index == 0:
      state = exit_state
    elif index == sample_count - 1:
      state = boundary_state
    else:
      nu = exit_nu + fraction * (boundary_nu - exit_nu)
      inversion = inverse_prandtl_meyer_angle_rad(nu, exit_state.gamma)
      if not inversion.converged or inversion.value is None:
        return MocNozzleLipExpansionFanResult(
          status=MocNozzleLipExpansionFanStatus.STATE_RECONSTRUCTION_FAILURE,
          lip_expansion=lip_expansion,
          samples=tuple(samples),
          maximum_k_plus_residual_rad=maximum_invariant_residual,
          maximum_pressure_residual=maximum_pressure_residual,
          message=f'Prandtl-Meyer inversion failed at fan sample {index}: {inversion.message}',
        )
      ####
      state = CharacteristicState(
        x_m=exit_state.x_m,
        y_m=exit_state.y_m,
        theta_rad=exit_state.theta_rad + nu - exit_nu,
        mach=inversion.value,
        gamma=exit_state.gamma,
      )
    ####
    factor = 1.0 + 0.5 * (state.gamma - 1.0) * state.mach**2
    static_pressure = total_pressure / factor ** (state.gamma / (state.gamma - 1.0))
    invariant_residual = abs(state.k_plus - exit_state.k_plus)
    expected_endpoint_pressure = (
      exit_pressure
      if index == 0
      else ambient_pressure
      if index == sample_count - 1
      else static_pressure
    )
    pressure_residual = abs(static_pressure - expected_endpoint_pressure) / max(
      expected_endpoint_pressure,
      1.0,
    )
    maximum_invariant_residual = max(maximum_invariant_residual, invariant_residual)
    maximum_pressure_residual = max(maximum_pressure_residual, pressure_residual)
    try:
      samples.append(
        MocNozzleLipExpansionFanSample(
          sample_index=index,
          expansion_fraction=fraction,
          state=state,
          static_pressure_Pa=static_pressure,
          total_pressure_Pa=total_pressure,
        )
      )
    except (TypeError, ValueError) as error:
      return MocNozzleLipExpansionFanResult(
        status=MocNozzleLipExpansionFanStatus.STATE_RECONSTRUCTION_FAILURE,
        lip_expansion=lip_expansion,
        samples=tuple(samples),
        maximum_k_plus_residual_rad=maximum_invariant_residual,
        maximum_pressure_residual=maximum_pressure_residual,
        message=f'fan sample {index} is invalid: {error}',
      )
    ####
  ####

  if maximum_invariant_residual > 1.0e-10 or maximum_pressure_residual > 1.0e-10:
    return MocNozzleLipExpansionFanResult(
      status=MocNozzleLipExpansionFanStatus.STATE_RECONSTRUCTION_FAILURE,
      lip_expansion=lip_expansion,
      samples=tuple(samples),
      maximum_k_plus_residual_rad=maximum_invariant_residual,
      maximum_pressure_residual=maximum_pressure_residual,
      message='fan samples did not preserve the simple-wave invariant or endpoint pressure',
    )
  ####

  return MocNozzleLipExpansionFanResult(
    status=MocNozzleLipExpansionFanStatus.CONVERGED,
    lip_expansion=lip_expansion,
    samples=tuple(samples),
    maximum_k_plus_residual_rad=maximum_invariant_residual,
    maximum_pressure_residual=maximum_pressure_residual,
  )
####


def solve_moc_nozzle_lip_expansion(
  exit_state: CharacteristicState,
  exit_total_pressure_Pa: float,
  ambient_pressure_Pa: float,
) -> MocNozzleLipExpansionResult:
  r"""Compute the pressure-matched initial turning state for an underexpanded lip.

  The boundary Mach number follows the isentropic ``p0/p`` relation at
  ambient static pressure. The simple-wave turn is
  ``theta_boundary = theta_exit + nu_boundary - nu_exit``. This derives the
  local lip state without a prescribed seed angle or an arbitrary spatial
  offset. Overexpanded inputs are rejected because their lip compression or
  separation physics is outside this model.

  The result is one local boundary state, not a companion curve, shock fit,
  closed characteristic net, or production plume solution.
  """

  if not isinstance(exit_state, CharacteristicState):
    return MocNozzleLipExpansionResult(
      status=MocNozzleLipExpansionStatus.INVALID_INPUT,
      message='exit_state must be a CharacteristicState',
    )
  ####
  if isinstance(exit_total_pressure_Pa, bool) or isinstance(ambient_pressure_Pa, bool):
    return MocNozzleLipExpansionResult(
      status=MocNozzleLipExpansionStatus.INVALID_INPUT,
      exit_state=exit_state,
      message='total and ambient pressures must be numeric pressure values',
    )
  ####
  try:
    total_pressure = float(exit_total_pressure_Pa)
    ambient_pressure = float(ambient_pressure_Pa)
  except (TypeError, ValueError, OverflowError):
    return MocNozzleLipExpansionResult(
      status=MocNozzleLipExpansionStatus.INVALID_INPUT,
      exit_state=exit_state,
      message='total and ambient pressures must be numeric pressure values',
    )
  ####
  if (
    not isfinite(total_pressure)
    or not isfinite(ambient_pressure)
    or total_pressure <= 0.0
    or ambient_pressure <= 0.0
  ):
    return MocNozzleLipExpansionResult(
      status=MocNozzleLipExpansionStatus.INVALID_INPUT,
      exit_state=exit_state,
      exit_total_pressure_Pa=total_pressure,
      ambient_pressure_Pa=ambient_pressure,
      message='total and ambient pressures must be finite and positive',
    )
  ####

  gamma = exit_state.gamma
  try:
    exit_factor = 1.0 + 0.5 * (gamma - 1.0) * exit_state.mach**2
    exit_static_pressure = total_pressure / exit_factor ** (gamma / (gamma - 1.0))
  except (OverflowError, ValueError, ZeroDivisionError) as error:
    return MocNozzleLipExpansionResult(
      status=MocNozzleLipExpansionStatus.NUMERICAL_FAILURE,
      exit_state=exit_state,
      exit_total_pressure_Pa=total_pressure,
      ambient_pressure_Pa=ambient_pressure,
      message=f'nozzle-exit static pressure evaluation failed: {error}',
    )
  ####
  if not isfinite(exit_static_pressure) or exit_static_pressure <= 0.0:
    return MocNozzleLipExpansionResult(
      status=MocNozzleLipExpansionStatus.NUMERICAL_FAILURE,
      exit_state=exit_state,
      exit_total_pressure_Pa=total_pressure,
      ambient_pressure_Pa=ambient_pressure,
      message='nozzle-exit static pressure is not finite and positive',
    )
  ####

  pressure_scale = max(exit_static_pressure, ambient_pressure)
  pressure_tolerance = 32.0 * float_info.epsilon * pressure_scale
  pressure_difference = exit_static_pressure - ambient_pressure
  if pressure_difference < -pressure_tolerance:
    return MocNozzleLipExpansionResult(
      status=MocNozzleLipExpansionStatus.NOT_UNDEREXPANDED,
      exit_state=exit_state,
      exit_total_pressure_Pa=total_pressure,
      ambient_pressure_Pa=ambient_pressure,
      exit_static_pressure_Pa=exit_static_pressure,
      relative_pressure_residual=abs(pressure_difference) / pressure_scale,
      message='ambient pressure exceeds nozzle-exit static pressure; lip compression is unsupported',
    )
  ####

  exit_nu = prandtl_meyer_angle_rad(exit_state.mach, gamma)
  if abs(pressure_difference) <= pressure_tolerance:
    boundary_mach = exit_state.mach
  else:
    try:
      inversion = supersonic_mach_from_stagnation_pressure_ratio(
        total_pressure / ambient_pressure,
        gamma,
      )
    except (ArithmeticError, FloatingPointError, OverflowError, TypeError, ValueError) as error:
      return MocNozzleLipExpansionResult(
        status=MocNozzleLipExpansionStatus.MACH_INVERSION_FAILURE,
        exit_state=exit_state,
        exit_total_pressure_Pa=total_pressure,
        ambient_pressure_Pa=ambient_pressure,
        exit_static_pressure_Pa=exit_static_pressure,
        exit_prandtl_meyer_angle_rad=exit_nu,
        message=f'ambient-pressure Mach inversion raised: {error}',
      )
    ####
    if not inversion.converged or inversion.value is None:
      return MocNozzleLipExpansionResult(
        status=MocNozzleLipExpansionStatus.MACH_INVERSION_FAILURE,
        exit_state=exit_state,
        exit_total_pressure_Pa=total_pressure,
        ambient_pressure_Pa=ambient_pressure,
        exit_static_pressure_Pa=exit_static_pressure,
        exit_prandtl_meyer_angle_rad=exit_nu,
        message=inversion.message,
      )
    ####
    boundary_mach = inversion.value
  ####

  boundary_nu = prandtl_meyer_angle_rad(boundary_mach, gamma)
  turn = boundary_nu - exit_nu
  boundary_state = CharacteristicState(
    x_m=exit_state.x_m,
    y_m=exit_state.y_m,
    theta_rad=exit_state.theta_rad + turn,
    mach=boundary_mach,
    gamma=gamma,
  )
  try:
    boundary_factor = 1.0 + 0.5 * (gamma - 1.0) * boundary_mach**2
    boundary_static_pressure = total_pressure / boundary_factor ** (
      gamma / (gamma - 1.0)
    )
  except (OverflowError, ValueError, ZeroDivisionError) as error:
    return MocNozzleLipExpansionResult(
      status=MocNozzleLipExpansionStatus.NUMERICAL_FAILURE,
      exit_state=exit_state,
      boundary_state=boundary_state,
      exit_total_pressure_Pa=total_pressure,
      ambient_pressure_Pa=ambient_pressure,
      exit_static_pressure_Pa=exit_static_pressure,
      exit_prandtl_meyer_angle_rad=exit_nu,
      boundary_prandtl_meyer_angle_rad=boundary_nu,
      initial_turning_angle_rad=turn,
      message=f'ambient-matched static pressure evaluation failed: {error}',
    )
  ####
  pressure_residual = abs(boundary_static_pressure - ambient_pressure) / pressure_scale
  k_plus_residual = boundary_state.k_plus - exit_state.k_plus
  if not all(
    isfinite(value)
    for value in (
      boundary_static_pressure,
      pressure_residual,
      k_plus_residual,
      turn,
    )
  ):
    return MocNozzleLipExpansionResult(
      status=MocNozzleLipExpansionStatus.NUMERICAL_FAILURE,
      exit_state=exit_state,
      boundary_state=boundary_state,
      exit_total_pressure_Pa=total_pressure,
      ambient_pressure_Pa=ambient_pressure,
      exit_static_pressure_Pa=exit_static_pressure,
      boundary_static_pressure_Pa=boundary_static_pressure,
      exit_prandtl_meyer_angle_rad=exit_nu,
      boundary_prandtl_meyer_angle_rad=boundary_nu,
      initial_turning_angle_rad=turn,
      k_plus_residual_rad=k_plus_residual,
      relative_pressure_residual=pressure_residual,
      message='nozzle-lip expansion produced a non-finite diagnostic',
    )
  ####
  if pressure_residual > 1.0e-10 or abs(k_plus_residual) > 1.0e-10:
    return MocNozzleLipExpansionResult(
      status=MocNozzleLipExpansionStatus.NUMERICAL_FAILURE,
      exit_state=exit_state,
      boundary_state=boundary_state,
      exit_total_pressure_Pa=total_pressure,
      ambient_pressure_Pa=ambient_pressure,
      exit_static_pressure_Pa=exit_static_pressure,
      boundary_static_pressure_Pa=boundary_static_pressure,
      exit_prandtl_meyer_angle_rad=exit_nu,
      boundary_prandtl_meyer_angle_rad=boundary_nu,
      initial_turning_angle_rad=turn,
      k_plus_residual_rad=k_plus_residual,
      relative_pressure_residual=pressure_residual,
      message='nozzle-lip pressure or simple-wave invariant residual exceeded tolerance',
    )
  ####
  return MocNozzleLipExpansionResult(
    status=MocNozzleLipExpansionStatus.CONVERGED,
    exit_state=exit_state,
    boundary_state=boundary_state,
    exit_total_pressure_Pa=total_pressure,
    ambient_pressure_Pa=ambient_pressure,
    exit_static_pressure_Pa=exit_static_pressure,
    boundary_static_pressure_Pa=boundary_static_pressure,
    exit_prandtl_meyer_angle_rad=exit_nu,
    boundary_prandtl_meyer_angle_rad=boundary_nu,
    initial_turning_angle_rad=turn,
    k_plus_residual_rad=k_plus_residual,
    relative_pressure_residual=pressure_residual,
  )
####
