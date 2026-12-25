"""Solver-owned ambient-boundary coupling for the exact Euler shock lane.

The locally conservative Euler shock curve is not, by itself, a downstream
field.  This module adds the next narrow coupling step: it marches a
pressure-matched streamline boundary from the exact post-shock states and
uses that boundary as the second characteristic source for the existing
one-layer Euler strip.

The result remains intentionally open.  A reflected/free-boundary closure,
variable-entropy transport, and a continued physical shock-cell perimeter
are separate gates and are never inferred from the open strip topology.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import atan2, cos, isfinite, sin
from typing import TYPE_CHECKING, Any, Sequence

from exhaust_plume.models.moc.ambient_boundary import (
  MocAmbientBoundarySample,
  MocAmbientBoundaryStatus,
  MocAmbientPressureBoundaryResult,
  validate_ambient_pressure_boundary,
  validate_ambient_pressure_profile_boundary,
)
from exhaust_plume.models.moc.boundary import (
  MocFreeBoundaryPointResult,
  solve_ambient_pressure_free_boundary_point,
)
from exhaust_plume.models.moc.chain import (
  MocChainBoundarySample,
  MocChainTerminationDecision,
  MocChainTerminationReason,
)
from exhaust_plume.models.moc.euler_characteristic_field import (
  MocEulerAmbientCompanionBoundaryResult,
  MocEulerCompanionFieldResult,
  assemble_euler_consistent_companion_characteristic_strip,
)
from exhaust_plume.models.moc.euler_shock_boundary import (
  MocEulerShockBoundaryCurveResult,
  MocEulerShockBoundaryOrientation,
)
from exhaust_plume.models.moc.primitives import (
  CharacteristicFamily,
  CharacteristicPointResult,
  CharacteristicState,
  MocPrimitiveStatus,
  interior_characteristic_point,
  prandtl_meyer_angle_rad,
  supersonic_mach_from_stagnation_pressure_ratio,
)

if TYPE_CHECKING:
  from exhaust_plume.models.moc.physical_field_euler_reconciliation import (
    MocPhysicalFieldEulerBoundaryPressureTarget,
  )
####

__all__ = (
  'MocEulerAmbientBoundaryMarchStatus',
  'MocEulerAmbientBoundaryMarchResult',
  'march_euler_ambient_boundary',
  'MocEulerAmbientAttachmentWedgeStatus',
  'MocEulerAmbientAttachmentWedgeTrial',
  'MocEulerAmbientAttachmentWedgeResult',
  'solve_euler_ambient_attachment_wedge',
  'MocEulerAmbientShockFieldStatus',
  'MocEulerAmbientShockFieldResult',
  'assemble_euler_ambient_shock_field',
  'assemble_euler_ambient_shock_field_from_companion',
)


class MocEulerAmbientBoundaryMarchStatus(str, Enum):
  """Outcome of marching an exact Euler shock trace to ambient pressure."""

  CONVERGED = 'converged_euler_ambient_boundary'
  INVALID_INPUT = 'invalid_input'
  SHOCK_BOUNDARY_REQUIRED = 'euler_shock_boundary_required'
  SHOCK_ORIENTATION_FAILURE = 'euler_shock_orientation_failure'
  ATTACHMENT_FAILURE = 'euler_ambient_attachment_failure'
  BOUNDARY_FAILURE = 'euler_ambient_boundary_failure'
  GEOMETRY_FAILURE = 'euler_ambient_boundary_geometry_failure'
  PRESSURE_FAILURE = 'euler_ambient_boundary_pressure_failure'
  INVARIANT_FAILURE = 'euler_ambient_boundary_invariant_failure'
####


class MocEulerAmbientAttachmentWedgeStatus(str, Enum):
  """Outcome of the one-sided first-wedge characteristic probe."""

  CONVERGED_FIRST_WEDGE = 'converged_euler_ambient_first_wedge'
  NO_FORWARD_INTERSECTION = 'euler_ambient_first_wedge_no_forward_intersection'
  ENTROPY_LINEAGE_FAILURE = 'euler_ambient_first_wedge_entropy_lineage_failure'
  INVALID_INPUT = 'invalid_input'
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientAttachmentWedgeTrial:
  """One ordered ``C+``/``C-`` source pairing tested at the attachment."""

  plus_source_index: int
  minus_source_index: int
  point_result: CharacteristicPointResult
  forward_margin_m: float | None
  forward_intersection: bool
  relative_total_pressure_residual: float
  entropy_compatible: bool
  accepted: bool

  def __post_init__(self) -> None:
    for name in ('plus_source_index', 'minus_source_index'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if not isinstance(self.point_result, CharacteristicPointResult):
      raise TypeError('point_result must be a CharacteristicPointResult')
    ####
    if self.forward_margin_m is not None:
      margin = float(self.forward_margin_m)
      if not isfinite(margin):
        raise ValueError('forward_margin_m must be finite when supplied')
      ####
      object.__setattr__(self, 'forward_margin_m', margin)
    ####
    residual = float(self.relative_total_pressure_residual)
    if not isfinite(residual) or residual < 0.0:
      raise ValueError(
        'relative_total_pressure_residual must be finite and nonnegative'
      )
    ####
    object.__setattr__(self, 'relative_total_pressure_residual', residual)
    for name in ('forward_intersection', 'entropy_compatible', 'accepted'):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.accepted != (self.forward_intersection and self.entropy_compatible):
      raise ValueError(
        'accepted requires a forward intersection and compatible '
        'total-pressure lineage'
      )
    ####
    if self.forward_intersection and (
      not self.point_result.converged
      or self.point_result.point_m is None
      or self.point_result.state is None
      or self.forward_margin_m is None
      or self.forward_margin_m <= 0.0
    ):
      raise ValueError(
        'a forward intersection must retain a converged state and positive '
        'forward margin'
      )
    ####
  ####

  def as_report(self) -> dict[str, Any]:
    result = self.point_result
    return {
      'plus_source_index': self.plus_source_index,
      'minus_source_index': self.minus_source_index,
      'status': result.status.value,
      'point_m': None if result.point_m is None else list(result.point_m),
      'intersection_status': result.intersection_status,
      'forward_margin_m': self.forward_margin_m,
      'forward_intersection': self.forward_intersection,
      'relative_total_pressure_residual': self.relative_total_pressure_residual,
      'entropy_compatible': self.entropy_compatible,
      'accepted': self.accepted,
      'message': result.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientAttachmentWedgeResult:
  """Solver-owned evidence for the first interior wedge at a shared corner."""

  status: MocEulerAmbientAttachmentWedgeStatus
  trials: tuple[MocEulerAmbientAttachmentWedgeTrial, ...]
  accepted_plus_source_index: int | None = None
  accepted_minus_source_index: int | None = None
  accepted_point_m: tuple[float, float] | None = None
  accepted_state: CharacteristicState | None = None
  accepted_forward_margin_m: float | None = None
  position_tolerance_m: float = 1.0e-10
  invariant_tolerance: float = 1.0e-10
  pressure_tolerance: float = 1.0e-8
  physical_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocEulerAmbientAttachmentWedgeStatus):
      raise TypeError(
        'status must be a MocEulerAmbientAttachmentWedgeStatus'
      )
    ####
    trials = tuple(self.trials)
    if any(
      not isinstance(trial, MocEulerAmbientAttachmentWedgeTrial)
      for trial in trials
    ):
      raise TypeError(
        'trials must contain MocEulerAmbientAttachmentWedgeTrial values'
      )
    ####
    if (
      not trials
      and self.status is not MocEulerAmbientAttachmentWedgeStatus.INVALID_INPUT
    ):
      raise ValueError('trials must retain at least one source pairing')
    ####
    object.__setattr__(self, 'trials', trials)
    for name in (
      'position_tolerance_m',
      'invariant_tolerance',
      'pressure_tolerance',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    for name in ('accepted_plus_source_index', 'accepted_minus_source_index'):
      value = getattr(self, name)
      if value is not None and (
        isinstance(value, bool) or not isinstance(value, int) or value < 0
      ):
        raise ValueError(f'{name} must be a nonnegative integer or None')
      ####
    ####
    if self.accepted_point_m is not None:
      if len(self.accepted_point_m) != 2 or not all(
        isfinite(float(value)) for value in self.accepted_point_m
      ):
        raise ValueError('accepted_point_m must contain two finite coordinates')
      ####
      object.__setattr__(
        self,
        'accepted_point_m',
        (float(self.accepted_point_m[0]), float(self.accepted_point_m[1])),
      )
    ####
    if self.accepted_state is not None and not isinstance(
      self.accepted_state,
      CharacteristicState,
    ):
      raise TypeError('accepted_state must be a CharacteristicState or None')
    ####
    if self.accepted_forward_margin_m is not None:
      margin = float(self.accepted_forward_margin_m)
      if not isfinite(margin) or margin <= 0.0:
        raise ValueError(
          'accepted_forward_margin_m must be finite and positive when supplied'
        )
      ####
      object.__setattr__(self, 'accepted_forward_margin_m', margin)
    ####
    if self.status is MocEulerAmbientAttachmentWedgeStatus.CONVERGED_FIRST_WEDGE:
      if (
        self.accepted_plus_source_index is None
        or self.accepted_minus_source_index is None
        or self.accepted_point_m is None
        or self.accepted_state is None
        or self.accepted_forward_margin_m is None
      ):
        raise ValueError(
          'a converged first wedge must retain its accepted source pairing, '
          'state, point, and forward margin'
        )
      ####
      accepted_trials = tuple(trial for trial in trials if trial.accepted)
      if (
        len(accepted_trials) != 1
        or accepted_trials[0].plus_source_index
        != self.accepted_plus_source_index
        or accepted_trials[0].minus_source_index
        != self.accepted_minus_source_index
        or accepted_trials[0].relative_total_pressure_residual
        > self.pressure_tolerance
      ):
        raise ValueError(
          'a converged first wedge must retain exactly one pressure-compatible '
          'accepted source pairing'
        )
      ####
    elif self.status is MocEulerAmbientAttachmentWedgeStatus.ENTROPY_LINEAGE_FAILURE:
      if (
        trials[-1].forward_intersection is False
        or trials[-1].entropy_compatible
        or any(trial.accepted for trial in trials)
        or trials[-1].relative_total_pressure_residual <= self.pressure_tolerance
      ):
        raise ValueError(
          'entropy-lineage failure must retain the first forward pair with '
          'incompatible total pressure'
        )
      ####
    elif self.status is MocEulerAmbientAttachmentWedgeStatus.NO_FORWARD_INTERSECTION:
      if any(trial.forward_intersection for trial in trials):
        raise ValueError(
          'no-forward-intersection status cannot retain a forward intersection'
        )
      ####
    ####
    for name in (
      'physical_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return self.status is MocEulerAmbientAttachmentWedgeStatus.CONVERGED_FIRST_WEDGE
  ####

  @property
  def accepted_trial(self) -> MocEulerAmbientAttachmentWedgeTrial | None:
    for trial in self.trials:
      if trial.accepted:
        return trial
      ####
    ####
    return None
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'trial_count': len(self.trials),
      'trials': [trial.as_report() for trial in self.trials],
      'accepted_plus_source_index': self.accepted_plus_source_index,
      'accepted_minus_source_index': self.accepted_minus_source_index,
      'accepted_point_m': (
        None
        if self.accepted_point_m is None
        else list(self.accepted_point_m)
      ),
      'accepted_forward_margin_m': self.accepted_forward_margin_m,
      'position_tolerance_m': self.position_tolerance_m,
      'invariant_tolerance': self.invariant_tolerance,
      'pressure_tolerance': self.pressure_tolerance,
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def solve_euler_ambient_attachment_wedge(
  shock_boundary: MocEulerShockBoundaryCurveResult,
  ambient_march: MocEulerAmbientBoundaryMarchResult,
  *,
  candidate_span: int | None = None,
  position_tolerance_m: float = 1.0e-10,
  invariant_tolerance: float = 1.0e-10,
  pressure_tolerance: float = 1.0e-8,
) -> MocEulerAmbientAttachmentWedgeResult:
  """Probe one-sided characteristic pairings at a shared boundary corner.

  The generic companion strip pairs shock and companion samples by the same
  index.  That pairing is singular at a shared attachment, where both source
  states and points coincide.  This probe searches cross-index pairs in
  increasing index distance, retaining their exact characteristic results
  and forward margins. By default it searches the full aligned source-pair domain;
  ``candidate_span`` can bound a diagnostic search. The first forward
  intersection is accepted only when its two source states carry matching
  total pressure. A found wedge is evidence for a future remesh, not a
  completed physical cell.
  """

  if not isinstance(shock_boundary, MocEulerShockBoundaryCurveResult):
    return MocEulerAmbientAttachmentWedgeResult(
      status=MocEulerAmbientAttachmentWedgeStatus.INVALID_INPUT,
      trials=(),
      message='shock_boundary must be a MocEulerShockBoundaryCurveResult',
    )
  ####
  if not isinstance(ambient_march, MocEulerAmbientBoundaryMarchResult):
    return MocEulerAmbientAttachmentWedgeResult(
      status=MocEulerAmbientAttachmentWedgeStatus.INVALID_INPUT,
      trials=(),
      message=(
        'ambient_march must be a MocEulerAmbientBoundaryMarchResult'
      ),
    )
  ####
  if candidate_span is not None and (
    isinstance(candidate_span, bool)
    or not isinstance(candidate_span, int)
    or candidate_span < 1
  ):
    raise ValueError('candidate_span must be a positive integer or None')
  ####
  try:
    position_tolerance = float(position_tolerance_m)
    invariant_tolerance_value = float(invariant_tolerance)
    pressure_tolerance_value = float(pressure_tolerance)
  except (TypeError, ValueError):
    return MocEulerAmbientAttachmentWedgeResult(
      status=MocEulerAmbientAttachmentWedgeStatus.INVALID_INPUT,
      trials=(),
      message='attachment-wedge tolerances must be numeric',
    )
  ####
  for name, value in (
    ('position_tolerance_m', position_tolerance),
    ('invariant_tolerance', invariant_tolerance_value),
    ('pressure_tolerance', pressure_tolerance_value),
  ):
    if not isfinite(value) or value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####
  if not (
    shock_boundary.converged
    and shock_boundary.local_euler_verified
    and ambient_march.converged
  ):
    return MocEulerAmbientAttachmentWedgeResult(
      status=MocEulerAmbientAttachmentWedgeStatus.INVALID_INPUT,
      trials=(),
      position_tolerance_m=position_tolerance,
      invariant_tolerance=invariant_tolerance_value,
      message=(
        'attachment-wedge probe requires converged exact shock and ambient '
        'boundary results'
      ),
    )
  ####
  shock_points = tuple(shock_boundary.shock_points_m)
  samples = tuple(ambient_march.boundary_samples)
  if len(shock_points) < 2 or len(samples) != len(shock_points):
    return MocEulerAmbientAttachmentWedgeResult(
      status=MocEulerAmbientAttachmentWedgeStatus.INVALID_INPUT,
      trials=(),
      position_tolerance_m=position_tolerance,
      invariant_tolerance=invariant_tolerance_value,
      message=(
        'attachment-wedge probe requires aligned shock and ambient samples'
      ),
    )
  ####
  search_span = (
    2 * (len(samples) - 1) if candidate_span is None else candidate_span
  )
  first_shock = shock_points[0]
  first_ambient = samples[0].point_m
  if any(
    abs(first_shock[axis] - first_ambient[axis]) > position_tolerance
    for axis in (0, 1)
  ):
    return MocEulerAmbientAttachmentWedgeResult(
      status=MocEulerAmbientAttachmentWedgeStatus.INVALID_INPUT,
      trials=(),
      position_tolerance_m=position_tolerance,
      invariant_tolerance=invariant_tolerance_value,
      message=(
        'attachment-wedge probe requires the first shock and ambient '
        'samples to share a physical attachment point'
      ),
    )
  ####

  pairs: list[tuple[int, int]] = []
  maximum_index = len(samples) - 1
  for distance in range(1, search_span + 1):
    for plus_index in range(distance + 1):
      minus_index = distance - plus_index
      if plus_index <= maximum_index and minus_index <= maximum_index:
        pairs.append((plus_index, minus_index))
      ####
    ####
  ####
  trials: list[MocEulerAmbientAttachmentWedgeTrial] = []
  for plus_index, minus_index in pairs:
    point_result = interior_characteristic_point(
      shock_boundary.downstream_states[plus_index],
      samples[minus_index].state,
      position_tolerance_m=position_tolerance,
      invariant_tolerance=invariant_tolerance_value,
    )
    margin = None
    if point_result.point_m is not None:
      margin = point_result.point_m[0] - max(
        shock_boundary.downstream_states[plus_index].x_m,
        samples[minus_index].state.x_m,
      )
    ####
    forward_intersection = bool(
      point_result.converged
      and point_result.point_m is not None
      and point_result.state is not None
      and margin is not None
      and margin > position_tolerance
      and min(
        shock_boundary.downstream_states[plus_index].y_m,
        samples[minus_index].state.y_m,
      )
      - position_tolerance
      <= point_result.point_m[1]
      <= max(
        shock_boundary.downstream_states[plus_index].y_m,
        samples[minus_index].state.y_m,
      )
      + position_tolerance
    )
    plus_pressure = shock_boundary.downstream_total_pressure_Pa[plus_index]
    minus_pressure = samples[minus_index].total_pressure_Pa
    relative_pressure_residual = abs(plus_pressure - minus_pressure) / max(
      abs(plus_pressure), abs(minus_pressure)
    )
    entropy_compatible = (
      relative_pressure_residual <= pressure_tolerance_value
    )
    accepted = forward_intersection and entropy_compatible
    trials.append(
      MocEulerAmbientAttachmentWedgeTrial(
        plus_source_index=plus_index,
        minus_source_index=minus_index,
        point_result=point_result,
        forward_margin_m=margin,
        forward_intersection=forward_intersection,
        relative_total_pressure_residual=relative_pressure_residual,
        entropy_compatible=entropy_compatible,
        accepted=accepted,
      )
    )
    if forward_intersection:
      if accepted:
        assert point_result.point_m is not None
        assert point_result.state is not None
        assert margin is not None
        return MocEulerAmbientAttachmentWedgeResult(
          status=MocEulerAmbientAttachmentWedgeStatus.CONVERGED_FIRST_WEDGE,
          trials=tuple(trials),
          accepted_plus_source_index=plus_index,
          accepted_minus_source_index=minus_index,
          accepted_point_m=point_result.point_m,
          accepted_state=point_result.state,
          accepted_forward_margin_m=margin,
          position_tolerance_m=position_tolerance,
          invariant_tolerance=invariant_tolerance_value,
          pressure_tolerance=pressure_tolerance_value,
          message=(
            'first forward C+/C- intersection has compatible total-pressure '
            'lineage; full reflected-field remesh remains pending'
          ),
        )
      ####
      return MocEulerAmbientAttachmentWedgeResult(
        status=MocEulerAmbientAttachmentWedgeStatus.ENTROPY_LINEAGE_FAILURE,
        trials=tuple(trials),
        position_tolerance_m=position_tolerance,
        invariant_tolerance=invariant_tolerance_value,
        pressure_tolerance=pressure_tolerance_value,
        message=(
          'the first forward C+/C- intersection has incompatible '
          'total-pressure lineage; variable-entropy characteristic transport '
          'is required before the state can be admitted'
        ),
      )
    ####
  ####

  return MocEulerAmbientAttachmentWedgeResult(
    status=MocEulerAmbientAttachmentWedgeStatus.NO_FORWARD_INTERSECTION,
    trials=tuple(trials),
    position_tolerance_m=position_tolerance,
    invariant_tolerance=invariant_tolerance_value,
    pressure_tolerance=pressure_tolerance_value,
    message=(
      'attachment-aware first-wedge probe found no admissible forward '
      'C+/C- intersection in its candidate source span'
    ),
  )
####


def _empty_ambient_boundary(
  ambient_pressure_Pa: float | None,
  *,
  message: str,
) -> MocAmbientPressureBoundaryResult:
  return MocAmbientPressureBoundaryResult(
    status=MocAmbientBoundaryStatus.INVALID_INPUT,
    points_m=(),
    states=(),
    total_pressure_Pa=(),
    static_pressure_Pa=(),
    pressure_residuals=(),
    tangent_residuals=(),
    ambient_pressure_Pa=ambient_pressure_Pa,
    maximum_absolute_pressure_residual=None,
    maximum_absolute_tangent_residual=None,
    message=message,
  )
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientBoundaryMarchResult:
  """Exact-Euler shock-to-ambient boundary evidence.

  The first sample is a shared shock/ambient attachment.  Later samples are
  obtained by preserving the shock-sourced ``C+`` invariant while solving for
  ambient static pressure and streamline tangency.  This is a physical
  boundary march, but it is not the downstream reflected closure.
  """

  status: MocEulerAmbientBoundaryMarchStatus
  shock_boundary: MocEulerShockBoundaryCurveResult | None
  ambient_pressure_Pa: float | None
  boundary_samples: tuple[MocAmbientBoundarySample, ...]
  point_results: tuple[MocFreeBoundaryPointResult, ...]
  ambient_boundary: MocAmbientPressureBoundaryResult
  incoming_k_plus_residuals: tuple[float, ...]
  attachment_relative_pressure_residual: float | None
  maximum_geometry_residual_m: float | None
  maximum_absolute_pressure_residual: float | None
  maximum_absolute_invariant_residual: float | None
  physical_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  ambient_pressure_target_source: str | None = None
  ambient_pressure_target_consumed: bool = False
  ambient_pressure_target_geometry_consumed: bool = False
  failed_point_result: MocFreeBoundaryPointResult | None = None
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocEulerAmbientBoundaryMarchStatus):
      raise TypeError(
        'status must be a MocEulerAmbientBoundaryMarchStatus'
      )
    ####
    if self.shock_boundary is not None and not isinstance(
      self.shock_boundary,
      MocEulerShockBoundaryCurveResult,
    ):
      raise TypeError(
        'shock_boundary must be a MocEulerShockBoundaryCurveResult or None'
      )
    ####
    if self.ambient_pressure_Pa is not None:
      ambient_pressure = float(self.ambient_pressure_Pa)
      if not isfinite(ambient_pressure) or ambient_pressure <= 0.0:
        raise ValueError(
          'ambient_pressure_Pa must be finite and positive when supplied'
        )
      ####
      object.__setattr__(self, 'ambient_pressure_Pa', ambient_pressure)
    ####
    if self.ambient_pressure_target_source is not None:
      object.__setattr__(
        self,
        'ambient_pressure_target_source',
        str(self.ambient_pressure_target_source),
      )
    ####
    for name in (
      'ambient_pressure_target_consumed',
      'ambient_pressure_target_geometry_consumed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not isinstance(
      self.ambient_boundary,
      MocAmbientPressureBoundaryResult,
    ):
      raise TypeError(
        'ambient_boundary must be a MocAmbientPressureBoundaryResult'
      )
    ####
    if self.failed_point_result is not None and not isinstance(
      self.failed_point_result,
      MocFreeBoundaryPointResult,
    ):
      raise TypeError(
        'failed_point_result must be a MocFreeBoundaryPointResult or None'
      )
    ####
    samples = tuple(self.boundary_samples)
    point_results = tuple(self.point_results)
    residuals = tuple(float(value) for value in self.incoming_k_plus_residuals)
    if any(
      not isinstance(sample, MocAmbientBoundarySample)
      for sample in samples
    ):
      raise TypeError(
        'boundary_samples must contain MocAmbientBoundarySample values'
      )
    ####
    if any(
      not isinstance(result, MocFreeBoundaryPointResult)
      for result in point_results
    ):
      raise TypeError(
        'point_results must contain MocFreeBoundaryPointResult values'
      )
    ####
    if len(samples) != len(point_results) or len(samples) != len(residuals):
      raise ValueError(
        'boundary samples, point results, and invariant residuals must align'
      )
    ####
    if any(not isfinite(value) or value < 0.0 for value in residuals):
      raise ValueError(
        'incoming_k_plus_residuals must contain finite nonnegative values'
      )
    ####
    object.__setattr__(self, 'boundary_samples', samples)
    object.__setattr__(self, 'point_results', point_results)
    object.__setattr__(self, 'incoming_k_plus_residuals', residuals)
    for name in (
      'attachment_relative_pressure_residual',
      'maximum_geometry_residual_m',
      'maximum_absolute_pressure_residual',
      'maximum_absolute_invariant_residual',
    ):
      value = getattr(self, name)
      if value is None:
        continue
      ####
      numeric = float(value)
      if not isfinite(numeric):
        raise ValueError(f'{name} must be finite when supplied')
      ####
      if name != 'attachment_relative_pressure_residual' and numeric < 0.0:
        raise ValueError(f'{name} must be nonnegative when supplied')
      ####
      object.__setattr__(self, name, numeric)
    ####
    for name in (
      'physical_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    """Whether the exact-Euler ambient boundary passed its local gates."""

    return self.status is MocEulerAmbientBoundaryMarchStatus.CONVERGED
  ####

  @property
  def state_sampling_available(self) -> bool:
    return bool(self.converged and len(self.boundary_samples) >= 2)
  ####

  @property
  def points_m(self) -> tuple[tuple[float, float], ...]:
    return tuple(sample.point_m for sample in self.boundary_samples)
  ####

  @property
  def boundary_handoff(self) -> tuple[MocChainBoundarySample, ...]:
    """Return the marched boundary as an explicit state-carrying trace."""

    if not self.state_sampling_available:
      return ()
    ####
    return tuple(
      MocChainBoundarySample(
        state=sample.state,
        total_pressure_Pa=sample.total_pressure_Pa,
      )
      for sample in self.boundary_samples
    )
  ####

  def as_chain_termination_decision(self) -> MocChainTerminationDecision:
    """Expose the open physical boundary to a continued-chain planner."""

    if self.converged:
      return MocChainTerminationDecision(
        physical_termination=False,
        reason=MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE,
        message=(
          'exact-Euler ambient shock field has a local pressure-matched '
          'boundary, but reflected/free-boundary closure remains open'
        ),
        diagnostics={
          'ambient_boundary_status': self.status.value,
          'chain_promotion_blocked': True,
          'physical_closure_verified': False,
        },
      )
    ####
    if self.status is MocEulerAmbientBoundaryMarchStatus.INVALID_INPUT:
      reason = MocChainTerminationReason.INVALID_INPUT
    elif self.status in (
      MocEulerAmbientBoundaryMarchStatus.SHOCK_BOUNDARY_REQUIRED,
      MocEulerAmbientBoundaryMarchStatus.SHOCK_ORIENTATION_FAILURE,
    ):
      reason = MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
    elif self.status is MocEulerAmbientBoundaryMarchStatus.INVARIANT_FAILURE:
      reason = MocChainTerminationReason.FIDELITY_NOT_ALLOWED
    else:
      reason = MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
    ####
    return MocChainTerminationDecision(
      physical_termination=False,
      reason=reason,
      message=self.message,
      diagnostics={
        'ambient_boundary_status': self.status.value,
        'chain_promotion_blocked': True,
        'physical_closure_verified': False,
      },
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'state_sampling_available': self.state_sampling_available,
      'ambient_pressure_Pa': self.ambient_pressure_Pa,
      'ambient_pressure_target_source': self.ambient_pressure_target_source,
      'ambient_pressure_target_consumed': self.ambient_pressure_target_consumed,
      'ambient_pressure_target_geometry_consumed': (
        self.ambient_pressure_target_geometry_consumed
      ),
      'failed_point_result': (
        None
        if self.failed_point_result is None
        else _free_boundary_point_report(self.failed_point_result)
      ),
      'sample_count': len(self.boundary_samples),
      'points_m': [list(point) for point in self.points_m],
      'mach': [sample.state.mach for sample in self.boundary_samples],
      'flow_angles_rad': [
        sample.state.theta_rad for sample in self.boundary_samples
      ],
      'total_pressure_Pa': [
        sample.total_pressure_Pa for sample in self.boundary_samples
      ],
      'incoming_k_plus_residuals': list(self.incoming_k_plus_residuals),
      'attachment_relative_pressure_residual': (
        self.attachment_relative_pressure_residual
      ),
      'maximum_geometry_residual_m': self.maximum_geometry_residual_m,
      'maximum_absolute_pressure_residual': (
        self.maximum_absolute_pressure_residual
      ),
      'maximum_absolute_invariant_residual': (
        self.maximum_absolute_invariant_residual
      ),
      'ambient_boundary': self.ambient_boundary.as_report(),
      'point_statuses': [result.status.value for result in self.point_results],
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'chain_termination_decision': (
        self.as_chain_termination_decision().as_report()
      ),
      'message': self.message,
    }
  ####
####


def _march_failure(
  status: MocEulerAmbientBoundaryMarchStatus,
  shock_boundary: MocEulerShockBoundaryCurveResult | None,
  ambient_pressure_Pa: float | None,
  *,
  samples: Sequence[MocAmbientBoundarySample] = (),
  point_results: Sequence[MocFreeBoundaryPointResult] = (),
  incoming_k_plus_residuals: Sequence[float] = (),
  attachment_relative_pressure_residual: float | None = None,
  ambient_boundary: MocAmbientPressureBoundaryResult | None = None,
  failed_point_result: MocFreeBoundaryPointResult | None = None,
  message: str,
) -> MocEulerAmbientBoundaryMarchResult:
  resolved_samples = tuple(samples)
  resolved_results = tuple(point_results)
  resolved_residuals = tuple(float(value) for value in incoming_k_plus_residuals)
  # A failed point is appended to ``point_results`` before the caller knows
  # whether it can be materialized as a boundary sample.  Keep the retained
  # failure object in the message/status, but normalize the evidence channels
  # to the common accepted-sample prefix so a typed failure can always be
  # serialized and independently inspected.  A malformed failure record must
  # not mask the numerical stop with a dataclass-construction exception.
  aligned_count = min(
    len(resolved_samples),
    len(resolved_results),
    len(resolved_residuals),
  )
  resolved_samples = resolved_samples[:aligned_count]
  resolved_results = resolved_results[:aligned_count]
  resolved_residuals = resolved_residuals[:aligned_count]
  retained_failed_point_result = failed_point_result
  if retained_failed_point_result is None and len(point_results) > aligned_count:
    retained_failed_point_result = point_results[aligned_count]
  ####
  return MocEulerAmbientBoundaryMarchResult(
    status=status,
    shock_boundary=shock_boundary,
    ambient_pressure_Pa=ambient_pressure_Pa,
    boundary_samples=resolved_samples,
    point_results=resolved_results,
    ambient_boundary=(
      _empty_ambient_boundary(ambient_pressure_Pa, message=message)
      if ambient_boundary is None
      else ambient_boundary
    ),
    incoming_k_plus_residuals=resolved_residuals,
    failed_point_result=retained_failed_point_result,
    attachment_relative_pressure_residual=attachment_relative_pressure_residual,
    maximum_geometry_residual_m=max(
      (
        abs(result.geometry_residual)
        for result in resolved_results
        if result.geometry_residual is not None
      ),
      default=None,
    ),
    maximum_absolute_pressure_residual=max(
      (
        abs(result.pressure_residual)
        for result in resolved_results
        if result.pressure_residual is not None
      ),
      default=None,
    ),
    maximum_absolute_invariant_residual=max(resolved_residuals, default=None),
    message=message,
  )
####


def _static_pressure_from_total(
  state: CharacteristicState,
  total_pressure_Pa: float,
) -> float:
  return float(total_pressure_Pa) / (
    1.0 + 0.5 * (state.gamma - 1.0) * state.mach * state.mach
  ) ** (state.gamma / (state.gamma - 1.0))
####


def _free_boundary_point_report(
  result: MocFreeBoundaryPointResult,
) -> dict[str, Any]:
  """Serialize a retained point result, including a failed solver point."""

  return {
    'status': result.status.value,
    'converged': result.converged,
    'family': result.family.value,
    'point_m': None if result.point_m is None else list(result.point_m),
    'pressure_residual': result.pressure_residual,
    'tangent_residual': result.tangent_residual,
    'geometry_residual': result.geometry_residual,
    'iterations': result.iterations,
    'intersection_status': result.intersection_status,
    'incoming_ray_parameter_m': result.incoming_ray_parameter_m,
    'boundary_ray_parameter_m': result.boundary_ray_parameter_m,
    'incoming_ray_angle_rad': result.incoming_ray_angle_rad,
    'boundary_tangent_angle_rad': result.boundary_tangent_angle_rad,
    'message': result.message,
  }
####


def _pressure_target_type() -> type[Any]:
  """Load the optional target type without creating an import cycle."""

  from exhaust_plume.models.moc.physical_field_euler_reconciliation import (
    MocPhysicalFieldEulerBoundaryPressureTarget,
  )

  return MocPhysicalFieldEulerBoundaryPressureTarget
####


def _solve_ambient_pressure_profile_point(
  incoming: CharacteristicState,
  previous_boundary: CharacteristicState,
  family: CharacteristicFamily,
  *,
  total_pressure_Pa: float,
  target: MocPhysicalFieldEulerBoundaryPressureTarget,
  position_tolerance_m: float,
  pressure_tolerance: float,
  maximum_iterations: int,
) -> MocFreeBoundaryPointResult:
  """Solve one free-boundary point against a station-dependent pressure.

  The characteristic intersection determines the boundary ordinate and its
  downstream station.  The target pressure is therefore re-sampled at the
  solver-produced ``x`` coordinate until the pressure and geometry are
  mutually consistent.  Target geometry is never read by this routine.
  """

  target_pressure = target.pressure_at_x(
    previous_boundary.x_m,
    position_tolerance_m=position_tolerance_m,
  )
  if target_pressure is None:
    return MocFreeBoundaryPointResult(
      status=MocPrimitiveStatus.OUTSIDE_DOMAIN,
      family=family,
      state=None,
      point_m=None,
      pressure_residual=None,
      tangent_residual=None,
      geometry_residual=None,
      iterations=0,
      message=(
        'pressure target does not cover the initial free-boundary station; '
        'no extrapolation was attempted'
      ),
    )
  ####
  last_result: MocFreeBoundaryPointResult | None = None
  last_residual: float | None = None
  for _iteration in range(1, maximum_iterations + 1):
    result = solve_ambient_pressure_free_boundary_point(
      incoming,
      previous_boundary,
      family,
      total_pressure_Pa=total_pressure_Pa,
      ambient_pressure_Pa=float(target_pressure),
      position_tolerance_m=position_tolerance_m,
      pressure_tolerance=pressure_tolerance,
      maximum_iterations=maximum_iterations,
    )
    last_result = result
    if not result.converged or result.state is None or result.point_m is None:
      return result
    ####
    sampled_target = target.pressure_at_x(
      result.point_m[0],
      position_tolerance_m=position_tolerance_m,
    )
    if sampled_target is None:
      return replace(
        result,
        status=MocPrimitiveStatus.OUTSIDE_DOMAIN,
        pressure_residual=None,
        message=(
          'pressure target does not cover the solver-produced boundary '
          f'station x={result.point_m[0]:.12g} m; declared target domain is '
          f'[{target.x_stations_m[0]:.12g}, '
          f'{target.x_stations_m[-1]:.12g}] m; no extrapolation was attempted'
        ),
      )
    ####
    actual_pressure = _static_pressure_from_total(
      result.state,
      total_pressure_Pa,
    )
    last_residual = (actual_pressure - sampled_target) / sampled_target
    if abs(last_residual) <= pressure_tolerance:
      return replace(
        result,
        pressure_residual=last_residual,
        message='solver-owned point matched the station-dependent pressure target',
      )
    ####
    target_pressure = sampled_target
  ####
  assert last_result is not None
  return replace(
    last_result,
    status=MocPrimitiveStatus.MAX_ITERATIONS,
    pressure_residual=last_residual,
    message=(
      'solver-owned point did not converge to the station-dependent pressure '
      'target before the bounded profile iteration limit'
    ),
  )
####


@dataclass(frozen=True, slots=True)
class _GeometryTargetBoundaryEvaluation:
  """One trial of the exact-Euler ambient geometry target."""

  state: CharacteristicState
  point_m: tuple[float, float]
  target_pressure_Pa: float
  characteristic_residual_m: float
  boundary_residual_m: float
  target_tangent_residual_rad: float
  state_tangent_residual_rad: float
  signed_characteristic_residual_m: float
####


def _wrapped_geometry_angle_residual(first: float, second: float) -> float:
  return abs(atan2(sin(first - second), cos(first - second)))
####


def _interpolate_geometry_target(
  target: MocPhysicalFieldEulerBoundaryPressureTarget,
  x_m: float,
  *,
  position_tolerance_m: float,
) -> tuple[tuple[float, float], float] | None:
  """Interpolate target geometry without extending its declared frame."""

  if not target.boundary_points_m or not target.tangent_rad:
    return None
  ####
  if (
    len(target.boundary_points_m) != target.sample_count
    or len(target.tangent_rad) != target.sample_count
  ):
    return None
  ####
  x_value = float(x_m)
  tolerance = float(position_tolerance_m)
  if (
    x_value < target.x_stations_m[0] - tolerance
    or x_value > target.x_stations_m[-1] + tolerance
  ):
    return None
  ####
  for index, (first, second) in enumerate(
    zip(target.x_stations_m, target.x_stations_m[1:])
  ):
    if abs(x_value - first) <= tolerance:
      return target.boundary_points_m[index], target.tangent_rad[index]
    ####
    if x_value <= second + tolerance:
      span = second - first
      if span <= tolerance:
        return None
      ####
      fraction = min(max((x_value - first) / span, 0.0), 1.0)
      first_point = target.boundary_points_m[index]
      second_point = target.boundary_points_m[index + 1]
      return (
        (
          first_point[0] + fraction * (second_point[0] - first_point[0]),
          first_point[1] + fraction * (second_point[1] - first_point[1]),
        ),
        target.tangent_rad[index]
        + fraction * (target.tangent_rad[index + 1] - target.tangent_rad[index]),
      )
    ####
  ####
  return target.boundary_points_m[-1], target.tangent_rad[-1]
####


def _solve_ambient_geometry_target_point(
  incoming: CharacteristicState,
  previous_boundary: CharacteristicState,
  *,
  total_pressure_Pa: float,
  target: MocPhysicalFieldEulerBoundaryPressureTarget,
  target_position_tolerance_m: float,
  characteristic_position_tolerance_m: float,
  pressure_tolerance: float,
  tangent_tolerance_rad: float,
  maximum_iterations: int,
) -> MocFreeBoundaryPointResult:
  """Solve one Euler C+ boundary point against a declared target curve."""

  if not isfinite(total_pressure_Pa) or total_pressure_Pa <= 0.0:
    raise ValueError('total_pressure_Pa must be finite and positive')
  ####
  lower_x = (
    max(incoming.x_m, previous_boundary.x_m)
    + characteristic_position_tolerance_m
  )
  upper_x = target.x_stations_m[-1]
  if upper_x <= lower_x:
    return MocFreeBoundaryPointResult(
      status=MocPrimitiveStatus.GEOMETRY_FAILURE,
      family=CharacteristicFamily.PLUS,
      state=None,
      point_m=None,
      pressure_residual=None,
      tangent_residual=None,
      geometry_residual=None,
      iterations=0,
      message=(
        'ambient geometry target does not retain a downstream interval for '
        'the next Euler C+ boundary point'
      ),
    )
  ####

  def evaluate(x_m: float) -> _GeometryTargetBoundaryEvaluation | None:
    geometry = _interpolate_geometry_target(
      target,
      x_m,
      position_tolerance_m=target_position_tolerance_m,
    )
    if geometry is None:
      return None
    ####
    point, target_tangent = geometry
    if abs(point[0] - x_m) > target_position_tolerance_m:
      return None
    ####
    target_pressure = target.pressure_at_x(
      x_m,
      position_tolerance_m=target_position_tolerance_m,
    )
    if target_pressure is None or target_pressure <= 0.0:
      return None
    ####
    inverse = supersonic_mach_from_stagnation_pressure_ratio(
      total_pressure_Pa / target_pressure,
      incoming.gamma,
    )
    if not inverse.converged or inverse.value is None:
      return None
    ####
    boundary_mach = float(inverse.value)
    boundary_theta = incoming.k_plus + prandtl_meyer_angle_rad(
      boundary_mach,
      incoming.gamma,
    )
    state = CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=boundary_theta,
      mach=boundary_mach,
      gamma=incoming.gamma,
    )
    incoming_angle = 0.5 * (
      incoming.theta_rad
      + incoming.mu_rad
      + state.theta_rad
      + state.mu_rad
    )
    boundary_angle = 0.5 * (
      previous_boundary.theta_rad + state.theta_rad
    )
    incoming_direction = (cos(incoming_angle), sin(incoming_angle))
    boundary_direction = (cos(boundary_angle), sin(boundary_angle))
    incoming_delta = (
      point[0] - incoming.x_m,
      point[1] - incoming.y_m,
    )
    boundary_delta = (
      point[0] - previous_boundary.x_m,
      point[1] - previous_boundary.y_m,
    )
    signed_characteristic_residual = (
      incoming_delta[0] * incoming_direction[1]
      - incoming_delta[1] * incoming_direction[0]
    )
    boundary_residual = abs(
      boundary_delta[0] * boundary_direction[1]
      - boundary_delta[1] * boundary_direction[0]
    )
    segment_angle = atan2(boundary_delta[1], boundary_delta[0])
    return _GeometryTargetBoundaryEvaluation(
      state=state,
      point_m=point,
      target_pressure_Pa=float(target_pressure),
      characteristic_residual_m=abs(signed_characteristic_residual),
      boundary_residual_m=boundary_residual,
      target_tangent_residual_rad=_wrapped_geometry_angle_residual(
        state.theta_rad,
        target_tangent,
      ),
      state_tangent_residual_rad=_wrapped_geometry_angle_residual(
        segment_angle,
        boundary_angle,
      ),
      signed_characteristic_residual_m=signed_characteristic_residual,
    )
  ####

  def pressure_residual(evaluation: _GeometryTargetBoundaryEvaluation) -> float:
    return (
      _static_pressure_from_total(
        evaluation.state,
        total_pressure_Pa,
      )
      - evaluation.target_pressure_Pa
    ) / evaluation.target_pressure_Pa
  ####

  def accepted(evaluation: _GeometryTargetBoundaryEvaluation) -> bool:
    return bool(
      abs(pressure_residual(evaluation)) <= pressure_tolerance
      and evaluation.characteristic_residual_m
      <= characteristic_position_tolerance_m
      and evaluation.boundary_residual_m <= characteristic_position_tolerance_m
      and evaluation.target_tangent_residual_rad <= tangent_tolerance_rad
      and evaluation.state_tangent_residual_rad <= tangent_tolerance_rad
    )
  ####

  def as_result(
    evaluation: _GeometryTargetBoundaryEvaluation,
    *,
    iterations: int,
    success: bool,
  ) -> MocFreeBoundaryPointResult:
    return MocFreeBoundaryPointResult(
      status=(
        MocPrimitiveStatus.CONVERGED
        if success
        else MocPrimitiveStatus.GEOMETRY_FAILURE
      ),
      family=CharacteristicFamily.PLUS,
      state=evaluation.state,
      point_m=evaluation.point_m,
      pressure_residual=pressure_residual(evaluation),
      tangent_residual=max(
        evaluation.target_tangent_residual_rad,
        evaluation.state_tangent_residual_rad,
      ),
      geometry_residual=max(
        evaluation.characteristic_residual_m,
        evaluation.boundary_residual_m,
      ),
      iterations=iterations,
      message=(
        'solver-owned Euler ambient geometry target was consumed exactly'
        if success
        else 'Euler ambient geometry target was covered but characteristic '
        'or tangent residuals exceeded the declared tolerances'
      ),
    )
  ####

  scan_count = max(64, min(256, maximum_iterations * 8))
  previous_x: float | None = None
  previous_evaluation: _GeometryTargetBoundaryEvaluation | None = None
  best: _GeometryTargetBoundaryEvaluation | None = None
  best_score = float('inf')
  for scan_index in range(scan_count + 1):
    x_value = lower_x + (upper_x - lower_x) * scan_index / scan_count
    evaluation = evaluate(x_value)
    if evaluation is None:
      continue
    ####
    score = max(
      abs(pressure_residual(evaluation)),
      evaluation.characteristic_residual_m,
      evaluation.boundary_residual_m,
      evaluation.target_tangent_residual_rad,
      evaluation.state_tangent_residual_rad,
    )
    if score < best_score:
      best = evaluation
      best_score = score
    ####
    if accepted(evaluation):
      return as_result(evaluation, iterations=scan_index + 1, success=True)
    ####
    if (
      previous_evaluation is not None
      and previous_x is not None
      and previous_evaluation.signed_characteristic_residual_m
      * evaluation.signed_characteristic_residual_m
      <= 0.0
    ):
      bracket_lower = previous_x
      bracket_upper = x_value
      bracket_evaluation = previous_evaluation
      for iteration in range(1, max(64, maximum_iterations) + 1):
        midpoint = 0.5 * (bracket_lower + bracket_upper)
        midpoint_evaluation = evaluate(midpoint)
        if midpoint_evaluation is None:
          break
        ####
        midpoint_score = max(
          abs(pressure_residual(midpoint_evaluation)),
          midpoint_evaluation.characteristic_residual_m,
          midpoint_evaluation.boundary_residual_m,
          midpoint_evaluation.target_tangent_residual_rad,
          midpoint_evaluation.state_tangent_residual_rad,
        )
        if midpoint_score < best_score:
          best = midpoint_evaluation
          best_score = midpoint_score
        ####
        if accepted(midpoint_evaluation):
          return as_result(
            midpoint_evaluation,
            iterations=scan_count + iteration,
            success=True,
          )
        ####
        if (
          bracket_evaluation.signed_characteristic_residual_m
          * midpoint_evaluation.signed_characteristic_residual_m
          <= 0.0
        ):
          bracket_upper = midpoint
        else:
          bracket_lower = midpoint
          bracket_evaluation = midpoint_evaluation
        ####
      ####
    ####
    previous_x = x_value
    previous_evaluation = evaluation
  ####
  if best is None:
    return MocFreeBoundaryPointResult(
      status=MocPrimitiveStatus.GEOMETRY_FAILURE,
      family=CharacteristicFamily.PLUS,
      state=None,
      point_m=None,
      pressure_residual=None,
      tangent_residual=None,
      geometry_residual=None,
      iterations=scan_count,
      message=(
        'Euler ambient geometry target could not be sampled on the declared '
        'solver interval; no extrapolation was attempted'
      ),
    )
  ####
  return as_result(best, iterations=scan_count, success=False)
####


def march_euler_ambient_boundary(
  shock_boundary: MocEulerShockBoundaryCurveResult,
  ambient_pressure_Pa: float,
  *,
  ambient_pressure_target: MocPhysicalFieldEulerBoundaryPressureTarget | None = None,
  target_centerline_y_m: float = 0.0,
  position_tolerance_m: float = 1.0e-10,
  invariant_tolerance: float = 1.0e-10,
  pressure_tolerance: float = 1.0e-8,
  maximum_iterations: int = 16,
  consume_ambient_pressure_target_geometry: bool = False,
  ambient_pressure_target_geometry_tolerance_rad: float = 1.0e-6,
  ambient_pressure_target_geometry_position_tolerance_m: float | None = None,
) -> MocEulerAmbientBoundaryMarchResult:
  """March the exact post-shock ``C+`` sources to an ambient boundary.

  The attachment is strict: the first downstream shock static pressure must
  equal ``ambient_pressure_Pa``.  When a pressure target is supplied, the
  target value at the attachment station is used instead, and every later
  boundary point is solved against the target value at its solver-owned
  station.  When ``consume_ambient_pressure_target_geometry`` is enabled,
  later points must additionally lie on the declared target curve and satisfy
  its tangent; an unreachable curve returns a typed geometry failure rather
  than projecting the result onto the pressure-only march.
  """

  if not isinstance(shock_boundary, MocEulerShockBoundaryCurveResult):
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.INVALID_INPUT,
      None,
      None,
      message='shock_boundary must be a MocEulerShockBoundaryCurveResult',
    )
  ####
  if ambient_pressure_target is not None and not isinstance(
    ambient_pressure_target,
    _pressure_target_type(),
  ):
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.INVALID_INPUT,
      shock_boundary,
      None,
      message=(
        'ambient_pressure_target must be a '
        'MocPhysicalFieldEulerBoundaryPressureTarget or None'
      ),
    )
  ####
  try:
    ambient_pressure = float(ambient_pressure_Pa)
    target_y = float(target_centerline_y_m)
    position_tolerance = float(position_tolerance_m)
    invariant_tolerance_value = float(invariant_tolerance)
    pressure_tolerance_value = float(pressure_tolerance)
    geometry_tolerance = float(
      ambient_pressure_target_geometry_tolerance_rad
    )
    geometry_position_tolerance = (
      position_tolerance
      if ambient_pressure_target_geometry_position_tolerance_m is None
      else float(ambient_pressure_target_geometry_position_tolerance_m)
    )
  except (TypeError, ValueError):
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.INVALID_INPUT,
      shock_boundary,
      None,
      message=(
        'ambient pressure, target ordinate, and tolerances must be numeric'
      ),
    )
  ####
  if not isfinite(ambient_pressure) or ambient_pressure <= 0.0:
    raise ValueError('ambient_pressure_Pa must be finite and positive')
  ####
  if not isfinite(target_y):
    raise ValueError('target_centerline_y_m must be finite')
  ####
  for name, value in (
    ('position_tolerance_m', position_tolerance),
    ('invariant_tolerance', invariant_tolerance_value),
    ('pressure_tolerance', pressure_tolerance_value),
    ('ambient_pressure_target_geometry_tolerance_rad', geometry_tolerance),
    (
      'ambient_pressure_target_geometry_position_tolerance_m',
      geometry_position_tolerance,
    ),
  ):
    if not isfinite(value) or value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####
  if isinstance(maximum_iterations, bool) or maximum_iterations < 1:
    raise ValueError('maximum_iterations must be a positive integer')
  ####
  if not isinstance(consume_ambient_pressure_target_geometry, bool):
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.INVALID_INPUT,
      shock_boundary,
      ambient_pressure,
      message=(
        'consume_ambient_pressure_target_geometry must be a bool'
      ),
    )
  ####
  if consume_ambient_pressure_target_geometry and (
    ambient_pressure_target is None
    or not ambient_pressure_target.boundary_points_m
    or not ambient_pressure_target.tangent_rad
  ):
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.GEOMETRY_FAILURE,
      shock_boundary,
      ambient_pressure,
      message=(
        'joint Euler ambient geometry consumption requires a pressure target '
        'with declared boundary points and tangents'
      ),
    )
  ####
  if not shock_boundary.converged or not shock_boundary.local_euler_verified:
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.SHOCK_BOUNDARY_REQUIRED,
      shock_boundary,
      ambient_pressure,
      message=(
        'exact Euler ambient march requires a locally Euler-verified shock '
        f'curve: {shock_boundary.message}'
      ),
    )
  ####
  if shock_boundary.orientation is not MocEulerShockBoundaryOrientation.MIXED_CHARACTERISTIC_BOUNDARY:
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.SHOCK_ORIENTATION_FAILURE,
      shock_boundary,
      ambient_pressure,
      message=(
        'exact Euler ambient march requires the mixed-characteristic shock '
        'orientation so the shock supplies C+ sources'
      ),
    )
  ####
  points = tuple(shock_boundary.shock_points_m)
  states = tuple(shock_boundary.downstream_states)
  pressures = tuple(shock_boundary.downstream_total_pressure_Pa)
  if len(points) < 2 or not (len(points) == len(states) == len(pressures)):
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.INVALID_INPUT,
      shock_boundary,
      ambient_pressure,
      message=(
        'exact Euler ambient march requires aligned shock points, states, '
        'and total pressures'
      ),
    )
  ####
  if any(
    abs(state.x_m - point[0]) > position_tolerance
    or abs(state.y_m - point[1]) > position_tolerance
    for state, point in zip(states, points, strict=True)
  ):
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.INVALID_INPUT,
      shock_boundary,
      ambient_pressure,
      message='exact Euler shock states must lie on their shock sample points',
    )
  ####
  if any(
    points[index + 1][0] <= points[index][0] + position_tolerance
    or points[index + 1][1] > points[index][1] + position_tolerance
    for index in range(len(points) - 1)
  ):
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.GEOMETRY_FAILURE,
      shock_boundary,
      ambient_pressure,
      message=(
        'exact Euler shock samples must advance downstream and not increase '
        'in ordinate'
      ),
    )
  ####
  if any(point[1] < target_y - position_tolerance for point in points):
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.GEOMETRY_FAILURE,
      shock_boundary,
      ambient_pressure,
      message='exact Euler shock samples cross below the target centerline',
    )
  ####

  target_pressures_at_shock: tuple[float, ...] = ()
  target_source = None
  if ambient_pressure_target is not None:
    target_source = ambient_pressure_target.source_id
    sampled_target_pressures: list[float] = []
    for point in points:
      target_pressure = ambient_pressure_target.pressure_at_x(
        point[0],
        position_tolerance_m=position_tolerance,
      )
      if target_pressure is None:
        return _march_failure(
          MocEulerAmbientBoundaryMarchStatus.BOUNDARY_FAILURE,
          shock_boundary,
          ambient_pressure,
          message=(
            'pressure target does not cover every retained shock station; '
            'no extrapolation was attempted'
          ),
        )
      ####
      sampled_target_pressures.append(float(target_pressure))
    ####
    target_pressures_at_shock = tuple(sampled_target_pressures)
  ####
  attachment_pressure = (
    ambient_pressure
    if ambient_pressure_target is None
    else target_pressures_at_shock[0]
  )
  first_static_pressure = _static_pressure_from_total(states[0], pressures[0])
  attachment_residual = (
    first_static_pressure - attachment_pressure
  ) / attachment_pressure
  if abs(attachment_residual) > pressure_tolerance_value:
    first_result = MocFreeBoundaryPointResult(
      status=MocPrimitiveStatus.INVARIANT_FAILURE,
      family=CharacteristicFamily.PLUS,
      state=states[0],
      point_m=points[0],
      pressure_residual=attachment_residual,
      tangent_residual=None,
      geometry_residual=0.0,
      iterations=0,
      intersection_status='shared-shock-ambient-attachment',
      message='exact post-shock attachment static pressure does not match ambient',
    )
    first_sample = MocAmbientBoundarySample(
      point_m=points[0],
      state=states[0],
      total_pressure_Pa=pressures[0],
    )
    return _march_failure(
      MocEulerAmbientBoundaryMarchStatus.ATTACHMENT_FAILURE,
      shock_boundary,
      ambient_pressure,
      samples=(first_sample,),
      point_results=(first_result,),
      incoming_k_plus_residuals=(0.0,),
      attachment_relative_pressure_residual=attachment_residual,
      message=(
        'exact post-shock attachment static pressure does not match ambient: '
        f'relative residual={attachment_residual}'
      ),
    )
  ####

  samples: list[MocAmbientBoundarySample] = [
    MocAmbientBoundarySample(
      point_m=points[0],
      state=states[0],
      total_pressure_Pa=pressures[0],
    )
  ]
  point_results: list[MocFreeBoundaryPointResult] = [
    MocFreeBoundaryPointResult(
      status=MocPrimitiveStatus.CONVERGED,
      family=CharacteristicFamily.PLUS,
      state=states[0],
      point_m=points[0],
      pressure_residual=attachment_residual,
      tangent_residual=None,
      geometry_residual=0.0,
      iterations=0,
      intersection_status='shared-shock-ambient-attachment',
    )
  ]
  k_plus_residuals: list[float] = [0.0]
  geometry_target_consumed = False
  previous_boundary = states[0]
  for index, (state, total_pressure, shock_point) in enumerate(
    zip(states[1:], pressures[1:], points[1:], strict=True),
    start=1,
  ):
    result = (
      _solve_ambient_geometry_target_point(
        state,
        previous_boundary,
        total_pressure_Pa=float(total_pressure),
        target=ambient_pressure_target,
        target_position_tolerance_m=geometry_position_tolerance,
        characteristic_position_tolerance_m=position_tolerance,
        pressure_tolerance=pressure_tolerance_value,
        tangent_tolerance_rad=geometry_tolerance,
        maximum_iterations=maximum_iterations,
      )
      if consume_ambient_pressure_target_geometry
      else solve_ambient_pressure_free_boundary_point(
        state,
        previous_boundary,
        CharacteristicFamily.PLUS,
        total_pressure_Pa=float(total_pressure),
        ambient_pressure_Pa=ambient_pressure,
        position_tolerance_m=position_tolerance,
        pressure_tolerance=pressure_tolerance_value,
        maximum_iterations=maximum_iterations,
      )
      if ambient_pressure_target is None
      else _solve_ambient_pressure_profile_point(
        state,
        previous_boundary,
        CharacteristicFamily.PLUS,
        total_pressure_Pa=float(total_pressure),
        target=ambient_pressure_target,
        position_tolerance_m=position_tolerance,
        pressure_tolerance=pressure_tolerance_value,
        maximum_iterations=maximum_iterations,
      )
    )
    point_results.append(result)
    if not result.converged or result.state is None or result.point_m is None:
      return _march_failure(
        (
          MocEulerAmbientBoundaryMarchStatus.GEOMETRY_FAILURE
          if consume_ambient_pressure_target_geometry
          else MocEulerAmbientBoundaryMarchStatus.BOUNDARY_FAILURE
        ),
        shock_boundary,
        ambient_pressure,
        samples=samples,
        point_results=point_results,
        incoming_k_plus_residuals=k_plus_residuals,
        attachment_relative_pressure_residual=attachment_residual,
        message=f'exact Euler ambient boundary sample {index} failed: {result.message}',
      )
    ####
    geometry_target_consumed = bool(
      geometry_target_consumed or consume_ambient_pressure_target_geometry
    )
    if result.point_m[0] <= previous_boundary.x_m + position_tolerance:
      return _march_failure(
        MocEulerAmbientBoundaryMarchStatus.GEOMETRY_FAILURE,
        shock_boundary,
        ambient_pressure,
        samples=samples,
        point_results=point_results,
        incoming_k_plus_residuals=k_plus_residuals,
        attachment_relative_pressure_residual=attachment_residual,
        message=(
          f'exact Euler ambient boundary sample {index} is not strictly '
          'downstream'
        ),
      )
    ####
    if result.point_m[1] < target_y - position_tolerance:
      return _march_failure(
        MocEulerAmbientBoundaryMarchStatus.GEOMETRY_FAILURE,
        shock_boundary,
        ambient_pressure,
        samples=samples,
        point_results=point_results,
        incoming_k_plus_residuals=k_plus_residuals,
        attachment_relative_pressure_residual=attachment_residual,
        message=(
          f'exact Euler ambient boundary sample {index} crossed below the '
          'target centerline'
        ),
      )
    ####
    k_plus_residual = abs(result.state.k_plus - state.k_plus)
    k_plus_residuals.append(k_plus_residual)
    if k_plus_residual > invariant_tolerance_value:
      return _march_failure(
        MocEulerAmbientBoundaryMarchStatus.INVARIANT_FAILURE,
        shock_boundary,
        ambient_pressure,
        samples=samples,
        point_results=point_results,
        incoming_k_plus_residuals=k_plus_residuals,
        attachment_relative_pressure_residual=attachment_residual,
        message=(
          f'exact Euler ambient boundary sample {index} did not preserve '
          'the shock-sourced C+ invariant'
        ),
      )
    ####
    samples.append(
      MocAmbientBoundarySample(
        point_m=result.point_m,
        state=result.state,
        total_pressure_Pa=float(total_pressure),
      )
    )
    previous_boundary = result.state
  ####

  if ambient_pressure_target is None:
    ambient_boundary = validate_ambient_pressure_boundary(
      samples,
      ambient_pressure,
      position_tolerance_m=position_tolerance,
      pressure_tolerance=pressure_tolerance_value,
      tangent_tolerance=pressure_tolerance_value,
    )
  else:
    target_pressures_at_boundary: list[float] = []
    for sample in samples:
      target_pressure = ambient_pressure_target.pressure_at_x(
        sample.point_m[0],
        position_tolerance_m=position_tolerance,
      )
      if target_pressure is None:
        return _march_failure(
          MocEulerAmbientBoundaryMarchStatus.BOUNDARY_FAILURE,
          shock_boundary,
          ambient_pressure,
          samples=samples,
          point_results=point_results,
          incoming_k_plus_residuals=k_plus_residuals,
          attachment_relative_pressure_residual=attachment_residual,
          message=(
            'pressure target does not cover every solver-produced boundary '
            'station; no extrapolation was attempted'
          ),
        )
      ####
      target_pressures_at_boundary.append(float(target_pressure))
    ####
    ambient_boundary = validate_ambient_pressure_profile_boundary(
      samples,
      target_pressures_at_boundary,
      target_source=target_source,
      position_tolerance_m=position_tolerance,
      pressure_tolerance=pressure_tolerance_value,
      tangent_tolerance=(
        geometry_tolerance
        if consume_ambient_pressure_target_geometry
        else pressure_tolerance_value
      ),
    )
  ####
  if not ambient_boundary.converged:
    status = (
      MocEulerAmbientBoundaryMarchStatus.PRESSURE_FAILURE
      if ambient_boundary.status is MocAmbientBoundaryStatus.PRESSURE_FAILURE
      else MocEulerAmbientBoundaryMarchStatus.GEOMETRY_FAILURE
    )
    return _march_failure(
      status,
      shock_boundary,
      ambient_pressure,
      samples=samples,
      point_results=point_results,
      incoming_k_plus_residuals=k_plus_residuals,
      attachment_relative_pressure_residual=attachment_residual,
      ambient_boundary=ambient_boundary,
      message=(
        'exact Euler ambient boundary failed independent pressure/tangent '
        f'acceptance: {ambient_boundary.message}'
      ),
    )
  ####
  return MocEulerAmbientBoundaryMarchResult(
    status=MocEulerAmbientBoundaryMarchStatus.CONVERGED,
    shock_boundary=shock_boundary,
    ambient_pressure_Pa=ambient_pressure,
    ambient_pressure_target_source=target_source,
    ambient_pressure_target_consumed=ambient_pressure_target is not None,
    ambient_pressure_target_geometry_consumed=geometry_target_consumed,
    boundary_samples=tuple(samples),
    point_results=tuple(point_results),
    ambient_boundary=ambient_boundary,
    incoming_k_plus_residuals=tuple(k_plus_residuals),
    attachment_relative_pressure_residual=attachment_residual,
    maximum_geometry_residual_m=max(
      (
        abs(result.geometry_residual)
        for result in point_results
        if result.geometry_residual is not None
      ),
      default=None,
    ),
    maximum_absolute_pressure_residual=(
      ambient_boundary.maximum_absolute_pressure_residual
    ),
    maximum_absolute_invariant_residual=max(k_plus_residuals, default=None),
    message=(
      'exact Euler shock-sourced C+ characteristics generated an accepted '
      'ambient-pressure, streamline-tangent boundary; downstream reflected '
      'closure remains pending'
    ),
  )
####


class MocEulerAmbientShockFieldStatus(str, Enum):
  """Outcome of coupling an exact shock to an ambient open strip."""

  CONVERGED_OPEN = 'converged_open_euler_ambient_shock_field'
  INVALID_INPUT = 'invalid_input'
  SHOCK_BOUNDARY_REQUIRED = 'euler_shock_boundary_required'
  AMBIENT_BOUNDARY_FAILURE = 'euler_ambient_boundary_failure'
  ENTROPY_TRANSPORT_REQUIRED = 'euler_entropy_transport_required'
  ATTACHMENT_GEOMETRY_FAILURE = 'euler_attachment_geometry_failure'
  FIELD_FAILURE = 'euler_ambient_shock_field_failure'
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientShockFieldResult:
  """An exact-Euler ambient-coupled one-layer field with an open stop."""

  status: MocEulerAmbientShockFieldStatus
  shock_boundary: MocEulerShockBoundaryCurveResult | None
  ambient_march: MocEulerAmbientBoundaryMarchResult | None
  field: MocEulerCompanionFieldResult | None
  ambient_pressure_Pa: float | None
  entropy_residuals: tuple[float, ...]
  maximum_entropy_residual: float | None
  ambient_boundary_verified: bool
  entropy_lineage_verified: bool
  local_field_verified: bool
  attachment_wedge: MocEulerAmbientAttachmentWedgeResult | None = None
  ambient_companion_boundary: MocEulerAmbientCompanionBoundaryResult | None = None
  attachment_patch: Any | None = None
  physical_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocEulerAmbientShockFieldStatus):
      raise TypeError('status must be a MocEulerAmbientShockFieldStatus')
    ####
    if self.shock_boundary is not None and not isinstance(
      self.shock_boundary,
      MocEulerShockBoundaryCurveResult,
    ):
      raise TypeError(
        'shock_boundary must be a MocEulerShockBoundaryCurveResult or None'
      )
    ####
    if self.ambient_march is not None and not isinstance(
      self.ambient_march,
      MocEulerAmbientBoundaryMarchResult,
    ):
      raise TypeError(
        'ambient_march must be a MocEulerAmbientBoundaryMarchResult or None'
      )
    ####
    if self.attachment_wedge is not None and not isinstance(
      self.attachment_wedge,
      MocEulerAmbientAttachmentWedgeResult,
    ):
      raise TypeError(
        'attachment_wedge must be a MocEulerAmbientAttachmentWedgeResult or None'
      )
    ####
    if self.ambient_companion_boundary is not None and not isinstance(
      self.ambient_companion_boundary,
      MocEulerAmbientCompanionBoundaryResult,
    ):
      raise TypeError(
        'ambient_companion_boundary must be a '
        'MocEulerAmbientCompanionBoundaryResult or None'
      )
    ####
    if self.attachment_patch is not None:
      from exhaust_plume.models.moc.euler_ambient_attachment import (
        MocEulerAmbientAttachmentPatchResult,
      )

      if not isinstance(self.attachment_patch, MocEulerAmbientAttachmentPatchResult):
        raise TypeError(
          'attachment_patch must be a MocEulerAmbientAttachmentPatchResult or None'
        )
      ####
    ####
    if self.ambient_march is not None and self.ambient_companion_boundary is not None:
      raise ValueError(
        'ambient_march and ambient_companion_boundary are mutually exclusive '
        'ambient-boundary sources'
      )
    ####
    if self.field is not None and not isinstance(
      self.field,
      MocEulerCompanionFieldResult,
    ):
      raise TypeError(
        'field must be a MocEulerCompanionFieldResult or None'
      )
    ####
    if self.ambient_pressure_Pa is not None:
      ambient_pressure = float(self.ambient_pressure_Pa)
      if not isfinite(ambient_pressure) or ambient_pressure <= 0.0:
        raise ValueError(
          'ambient_pressure_Pa must be finite and positive when supplied'
        )
      ####
      object.__setattr__(self, 'ambient_pressure_Pa', ambient_pressure)
    ####
    residuals = tuple(float(value) for value in self.entropy_residuals)
    if any(not isfinite(value) or value < 0.0 for value in residuals):
      raise ValueError('entropy_residuals must contain finite nonnegative values')
    ####
    object.__setattr__(self, 'entropy_residuals', residuals)
    if self.maximum_entropy_residual is not None:
      maximum = float(self.maximum_entropy_residual)
      if not isfinite(maximum) or maximum < 0.0:
        raise ValueError(
          'maximum_entropy_residual must be finite and nonnegative when supplied'
        )
      ####
      object.__setattr__(self, 'maximum_entropy_residual', maximum)
    ####
    for name in (
      'ambient_boundary_verified',
      'entropy_lineage_verified',
      'local_field_verified',
      'physical_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    patch_converged = bool(
      self.attachment_patch is not None and self.attachment_patch.converged
    )
    field_converged = bool(self.field is not None and self.field.converged)
    return bool(
      self.status is MocEulerAmbientShockFieldStatus.CONVERGED_OPEN
      and self.ambient_boundary_verified
      and self.entropy_lineage_verified
      and self.local_field_verified
      and (field_converged or patch_converged)
    )
  ####

  @property
  def state_sampling_available(self) -> bool:
    return bool(self.converged and self.field is not None and self.field.state_sampling_available)
  ####

  @property
  def downstream_handoff(self) -> tuple[MocChainBoundarySample, ...]:
    if not self.state_sampling_available or self.field is None:
      return ()
    ####
    return self.field.downstream_handoff
  ####

  def as_chain_termination_decision(self) -> MocChainTerminationDecision:
    if self.converged:
      return MocChainTerminationDecision(
        physical_termination=False,
        reason=MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE,
        message=(
          'exact-Euler ambient shock field is locally coupled but its '
          'reflected/free-boundary closure is open'
        ),
        diagnostics={
          'ambient_shock_field_status': self.status.value,
          'chain_promotion_blocked': True,
          'physical_closure_verified': False,
        },
      )
    ####
    if self.status is MocEulerAmbientShockFieldStatus.INVALID_INPUT:
      reason = MocChainTerminationReason.INVALID_INPUT
    elif self.status in (
      MocEulerAmbientShockFieldStatus.ENTROPY_TRANSPORT_REQUIRED,
      MocEulerAmbientShockFieldStatus.ATTACHMENT_GEOMETRY_FAILURE,
    ):
      reason = MocChainTerminationReason.FIDELITY_NOT_ALLOWED
    else:
      reason = MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
    ####
    return MocChainTerminationDecision(
      physical_termination=False,
      reason=reason,
      message=self.message,
      diagnostics={
        'ambient_shock_field_status': self.status.value,
        'chain_promotion_blocked': True,
        'physical_closure_verified': False,
      },
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'state_sampling_available': self.state_sampling_available,
      'ambient_pressure_Pa': self.ambient_pressure_Pa,
      'shock_boundary': (
        None
        if self.shock_boundary is None
        else self.shock_boundary.as_report()
      ),
      'ambient_march': (
        None if self.ambient_march is None else self.ambient_march.as_report()
      ),
      'ambient_companion_boundary': (
        None
        if self.ambient_companion_boundary is None
        else self.ambient_companion_boundary.as_report()
      ),
      'attachment_wedge': (
        None
        if self.attachment_wedge is None
        else self.attachment_wedge.as_report()
      ),
      'attachment_patch': (
        None
        if self.attachment_patch is None
        else self.attachment_patch.as_report()
      ),
      'field': None if self.field is None else self.field.as_report(),
      'entropy_residuals': list(self.entropy_residuals),
      'maximum_entropy_residual': self.maximum_entropy_residual,
      'ambient_boundary_verified': self.ambient_boundary_verified,
      'entropy_lineage_verified': self.entropy_lineage_verified,
      'local_field_verified': self.local_field_verified,
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'downstream_handoff_sample_count': len(self.downstream_handoff),
      'chain_termination_decision': (
        self.as_chain_termination_decision().as_report()
      ),
      'message': self.message,
    }
  ####
####


def _field_failure(
  status: MocEulerAmbientShockFieldStatus,
  shock_boundary: MocEulerShockBoundaryCurveResult | None,
  ambient_march: MocEulerAmbientBoundaryMarchResult | None,
  ambient_pressure_Pa: float | None,
  *,
  entropy_residuals: Sequence[float] = (),
  attachment_wedge: MocEulerAmbientAttachmentWedgeResult | None = None,
  ambient_companion_boundary: MocEulerAmbientCompanionBoundaryResult | None = None,
  attachment_patch: Any | None = None,
  ambient_boundary_verified: bool = False,
  entropy_lineage_verified: bool = False,
  local_field_verified: bool = False,
  message: str,
) -> MocEulerAmbientShockFieldResult:
  residuals = tuple(float(value) for value in entropy_residuals)
  return MocEulerAmbientShockFieldResult(
    status=status,
    shock_boundary=shock_boundary,
    ambient_march=ambient_march,
    attachment_wedge=attachment_wedge,
    ambient_companion_boundary=ambient_companion_boundary,
    attachment_patch=attachment_patch,
    field=None,
    ambient_pressure_Pa=ambient_pressure_Pa,
    entropy_residuals=residuals,
    maximum_entropy_residual=max(residuals, default=None),
    ambient_boundary_verified=ambient_boundary_verified,
    entropy_lineage_verified=entropy_lineage_verified,
    local_field_verified=local_field_verified,
    message=message,
  )
####


def assemble_euler_ambient_shock_field_from_companion(
  shock_boundary: MocEulerShockBoundaryCurveResult,
  companion_boundary: MocEulerAmbientCompanionBoundaryResult,
  *,
  position_tolerance_m: float = 1.0e-10,
  invariant_tolerance: float = 1.0e-10,
  pressure_tolerance: float = 1.0e-8,
) -> MocEulerAmbientShockFieldResult:
  """Assemble an exact open field from an explicit companion trace.

  This is the separated-boundary counterpart to
  :func:`assemble_euler_ambient_shock_field`.  The companion trace is a
  solver-owned research reference with a nonzero shock clearance; it is not
  the shared shock/ambient attachment returned by the physical ambient
  marcher.  Keeping the two entry points separate prevents a prescribed
  companion boundary from being mistaken for a solved first-cell free
  boundary while still allowing planner and handoff code to exercise a
  state-carrying exact open field.

  The narrow strip remains limited to a constant downstream total-pressure
  lineage.  Variable shock entropy is retained as an explicit
  ``ENTROPY_TRANSPORT_REQUIRED`` stop rather than being silently assigned to
  the companion cells.
  """

  if not isinstance(shock_boundary, MocEulerShockBoundaryCurveResult):
    return _field_failure(
      MocEulerAmbientShockFieldStatus.INVALID_INPUT,
      None,
      None,
      None,
      message='shock_boundary must be a MocEulerShockBoundaryCurveResult',
    )
  ####
  if not isinstance(companion_boundary, MocEulerAmbientCompanionBoundaryResult):
    return _field_failure(
      MocEulerAmbientShockFieldStatus.INVALID_INPUT,
      shock_boundary,
      None,
      None,
      message=(
        'companion_boundary must be a '
        'MocEulerAmbientCompanionBoundaryResult'
      ),
    )
  ####
  try:
    position_tolerance = float(position_tolerance_m)
    invariant_tolerance_value = float(invariant_tolerance)
    pressure_tolerance_value = float(pressure_tolerance)
  except (TypeError, ValueError):
    return _field_failure(
      MocEulerAmbientShockFieldStatus.INVALID_INPUT,
      shock_boundary,
      None,
      companion_boundary.ambient_pressure_Pa,
      ambient_companion_boundary=companion_boundary,
      message='explicit companion field tolerances must be numeric',
    )
  ####
  for name, value in (
    ('position_tolerance_m', position_tolerance),
    ('invariant_tolerance', invariant_tolerance_value),
    ('pressure_tolerance', pressure_tolerance_value),
  ):
    if not isfinite(value) or value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####

  ambient_pressure = companion_boundary.ambient_pressure_Pa
  if ambient_pressure is None:
    return _field_failure(
      MocEulerAmbientShockFieldStatus.AMBIENT_BOUNDARY_FAILURE,
      shock_boundary,
      None,
      None,
      ambient_companion_boundary=companion_boundary,
      message='explicit companion boundary does not retain ambient pressure',
    )
  ####
  if not shock_boundary.converged or not shock_boundary.local_euler_verified:
    return _field_failure(
      MocEulerAmbientShockFieldStatus.SHOCK_BOUNDARY_REQUIRED,
      shock_boundary,
      None,
      ambient_pressure,
      ambient_companion_boundary=companion_boundary,
      message=(
        'explicit companion field requires a locally Euler-verified shock '
        f'curve: {shock_boundary.message}'
      ),
    )
  ####
  if companion_boundary.shock_boundary is not shock_boundary:
    return _field_failure(
      MocEulerAmbientShockFieldStatus.AMBIENT_BOUNDARY_FAILURE,
      shock_boundary,
      None,
      ambient_pressure,
      ambient_companion_boundary=companion_boundary,
      message=(
        'explicit companion boundary must be derived from the exact shock '
        'boundary object supplied to this field assembly'
      ),
    )
  ####
  samples = tuple(companion_boundary.samples)
  shock_count = len(shock_boundary.shock_points_m)
  if (
    not companion_boundary.converged
    or not companion_boundary.state_sampling_available
    or len(samples) != shock_count
    or shock_count < 2
  ):
    return _field_failure(
      MocEulerAmbientShockFieldStatus.AMBIENT_BOUNDARY_FAILURE,
      shock_boundary,
      None,
      ambient_pressure,
      ambient_companion_boundary=companion_boundary,
      message=(
        'explicit companion boundary must be converged, state-carrying, and '
        'aligned with every shock sample'
      ),
    )
  ####
  if any(
    abs(sample.state.gamma - shock_boundary.downstream_states[0].gamma)
    > invariant_tolerance_value
    for sample in samples
  ):
    return _field_failure(
      MocEulerAmbientShockFieldStatus.AMBIENT_BOUNDARY_FAILURE,
      shock_boundary,
      None,
      ambient_pressure,
      ambient_companion_boundary=companion_boundary,
      message='explicit companion boundary uses a different gamma',
    )
  ####
  if any(
    sample.total_pressure_Pa <= 0.0
    or not isfinite(sample.total_pressure_Pa)
    or abs(
      sample.total_pressure_Pa
      - shock_boundary.downstream_total_pressure_Pa[index]
    )
    > pressure_tolerance_value
    * max(1.0, abs(shock_boundary.downstream_total_pressure_Pa[index]))
    for index, sample in enumerate(samples)
  ):
    return _field_failure(
      MocEulerAmbientShockFieldStatus.AMBIENT_BOUNDARY_FAILURE,
      shock_boundary,
      None,
      ambient_pressure,
      ambient_companion_boundary=companion_boundary,
      message=(
        'explicit companion boundary total pressure does not match the '
        'shock downstream pressure lineage'
      ),
    )
  ####

  shock_pressures = tuple(shock_boundary.downstream_total_pressure_Pa)
  baseline_pressure = shock_pressures[0]
  entropy_residuals = tuple(
    abs(pressure - baseline_pressure) / baseline_pressure
    for pressure in shock_pressures
  )
  maximum_entropy_residual = max(entropy_residuals, default=0.0)
  if maximum_entropy_residual > pressure_tolerance_value:
    return _field_failure(
      MocEulerAmbientShockFieldStatus.ENTROPY_TRANSPORT_REQUIRED,
      shock_boundary,
      None,
      ambient_pressure,
      ambient_companion_boundary=companion_boundary,
      entropy_residuals=entropy_residuals,
      ambient_boundary_verified=True,
      entropy_lineage_verified=False,
      message=(
        'explicit companion field received variable downstream total '
        'pressure; entropy transport is required before this strip can be '
        f'assembled (maximum relative residual={maximum_entropy_residual})'
      ),
    )
  ####

  field = assemble_euler_consistent_companion_characteristic_strip(
    shock_boundary,
    samples,
    position_tolerance_m=position_tolerance,
    invariant_tolerance=invariant_tolerance_value,
    pressure_tolerance=pressure_tolerance_value,
  )
  if not field.converged:
    return _field_failure(
      MocEulerAmbientShockFieldStatus.FIELD_FAILURE,
      shock_boundary,
      None,
      ambient_pressure,
      ambient_companion_boundary=companion_boundary,
      entropy_residuals=entropy_residuals,
      ambient_boundary_verified=True,
      entropy_lineage_verified=True,
      local_field_verified=False,
      message=f'explicit companion strip assembly failed: {field.message}',
    )
  ####
  return MocEulerAmbientShockFieldResult(
    status=MocEulerAmbientShockFieldStatus.CONVERGED_OPEN,
    shock_boundary=shock_boundary,
    ambient_march=None,
    ambient_companion_boundary=companion_boundary,
    field=field,
    ambient_pressure_Pa=ambient_pressure,
    entropy_residuals=entropy_residuals,
    maximum_entropy_residual=maximum_entropy_residual,
    ambient_boundary_verified=True,
    entropy_lineage_verified=True,
    local_field_verified=bool(
      field.shock_boundary_local_euler_verified
      and field.companion_boundary_contract_verified
      and field.pressure_lineage_verified
      and field.state_sampling_available
    ),
    message=(
      'exact Euler shock and an explicit separated companion boundary formed '
      'a state-carrying open characteristic strip; shared-attachment '
      'remeshing, reflected closure, and continued-cell promotion remain '
      'pending'
    ),
  )
####


def assemble_euler_ambient_shock_field(
  shock_boundary: MocEulerShockBoundaryCurveResult,
  ambient_pressure_Pa: float,
  *,
  target_centerline_y_m: float = 0.0,
  position_tolerance_m: float = 1.0e-10,
  invariant_tolerance: float = 1.0e-10,
  pressure_tolerance: float = 1.0e-8,
  maximum_iterations: int = 16,
) -> MocEulerAmbientShockFieldResult:
  """Couple an exact shock curve to a pressure-matched open Euler strip.

  The one-layer strip is only accepted when the shock carries one constant
  total-pressure lineage.  A variable post-shock total pressure requires an
  entropy-aware characteristic field, so this function returns a typed
  ``ENTROPY_TRANSPORT_REQUIRED`` result instead of using the constant-
  entropy assembler outside its domain.
  """

  if not isinstance(shock_boundary, MocEulerShockBoundaryCurveResult):
    return _field_failure(
      MocEulerAmbientShockFieldStatus.INVALID_INPUT,
      None,
      None,
      None,
      message='shock_boundary must be a MocEulerShockBoundaryCurveResult',
    )
  ####
  try:
    ambient_pressure = float(ambient_pressure_Pa)
    pressure_tolerance_value = float(pressure_tolerance)
  except (TypeError, ValueError):
    return _field_failure(
      MocEulerAmbientShockFieldStatus.INVALID_INPUT,
      shock_boundary,
      None,
      None,
      message='ambient pressure and pressure tolerance must be numeric',
    )
  ####
  if not isfinite(ambient_pressure) or ambient_pressure <= 0.0:
    raise ValueError('ambient_pressure_Pa must be finite and positive')
  ####
  if not isfinite(pressure_tolerance_value) or pressure_tolerance_value <= 0.0:
    raise ValueError('pressure_tolerance must be finite and positive')
  ####
  if not shock_boundary.converged or not shock_boundary.local_euler_verified:
    return _field_failure(
      MocEulerAmbientShockFieldStatus.SHOCK_BOUNDARY_REQUIRED,
      shock_boundary,
      None,
      ambient_pressure,
      message=(
        'exact Euler ambient shock field requires a locally Euler-verified '
        f'shock curve: {shock_boundary.message}'
      ),
    )
  ####
  march = march_euler_ambient_boundary(
    shock_boundary,
    ambient_pressure,
    target_centerline_y_m=target_centerline_y_m,
    position_tolerance_m=position_tolerance_m,
    invariant_tolerance=invariant_tolerance,
    pressure_tolerance=pressure_tolerance_value,
    maximum_iterations=maximum_iterations,
  )
  if not march.converged:
    return _field_failure(
      MocEulerAmbientShockFieldStatus.AMBIENT_BOUNDARY_FAILURE,
      shock_boundary,
      march,
      ambient_pressure,
      ambient_boundary_verified=False,
      message=f'exact Euler ambient boundary did not converge: {march.message}',
    )
  ####
  shock_pressures = tuple(shock_boundary.downstream_total_pressure_Pa)
  baseline_pressure = shock_pressures[0]
  entropy_residuals = tuple(
    abs(pressure - baseline_pressure) / baseline_pressure
    for pressure in shock_pressures
  )
  maximum_entropy_residual = max(entropy_residuals, default=0.0)
  entropy_verified = maximum_entropy_residual <= pressure_tolerance_value
  if not entropy_verified:
    return _field_failure(
      MocEulerAmbientShockFieldStatus.ENTROPY_TRANSPORT_REQUIRED,
      shock_boundary,
      march,
      ambient_pressure,
      entropy_residuals=entropy_residuals,
      ambient_boundary_verified=True,
      entropy_lineage_verified=False,
      message=(
        'exact Euler shock has variable downstream total pressure; the '
        'constant-entropy one-layer field is blocked until entropy transport '
        f'is implemented (maximum relative residual={maximum_entropy_residual})'
      ),
    )
  ####
  companion = tuple(
    MocChainBoundarySample(
      state=sample.state,
      total_pressure_Pa=sample.total_pressure_Pa,
    )
    for sample in march.boundary_samples
  )
  if len(companion) < 2:
    return _field_failure(
      MocEulerAmbientShockFieldStatus.FIELD_FAILURE,
      shock_boundary,
      march,
      ambient_pressure,
      entropy_residuals=entropy_residuals,
      ambient_boundary_verified=True,
      entropy_lineage_verified=True,
      local_field_verified=False,
      message='exact Euler ambient boundary did not retain two samples',
    )
  ####
  attachment = companion[0].state
  shock_attachment = shock_boundary.shock_points_m[0]
  if (
    abs(attachment.x_m - shock_attachment[0]) <= position_tolerance_m
    and abs(attachment.y_m - shock_attachment[1]) <= position_tolerance_m
  ):
    attachment_wedge = solve_euler_ambient_attachment_wedge(
      shock_boundary,
      march,
      position_tolerance_m=position_tolerance_m,
      invariant_tolerance=invariant_tolerance,
      pressure_tolerance=pressure_tolerance_value,
    )
    entropy_pairing_failure = (
      attachment_wedge.status
      is MocEulerAmbientAttachmentWedgeStatus.ENTROPY_LINEAGE_FAILURE
    )
    attachment_patch = None
    if entropy_pairing_failure:
      failure_status = MocEulerAmbientShockFieldStatus.ENTROPY_TRANSPORT_REQUIRED
      failure_message = attachment_wedge.message
    elif attachment_wedge.converged:
      from exhaust_plume.models.moc.euler_ambient_attachment import (
        MocEulerAmbientAttachmentPatchStatus,
        assemble_euler_ambient_attachment_patch,
      )

      attachment_patch = assemble_euler_ambient_attachment_patch(
        shock_boundary,
        march,
        position_tolerance_m=position_tolerance_m,
        invariant_tolerance=invariant_tolerance,
        pressure_tolerance=pressure_tolerance_value,
      )
      if attachment_patch.converged:
        return MocEulerAmbientShockFieldResult(
          status=MocEulerAmbientShockFieldStatus.CONVERGED_OPEN,
          shock_boundary=shock_boundary,
          ambient_march=march,
          field=None,
          ambient_pressure_Pa=ambient_pressure,
          entropy_residuals=entropy_residuals,
          maximum_entropy_residual=maximum_entropy_residual,
          ambient_boundary_verified=True,
          entropy_lineage_verified=True,
          local_field_verified=True,
          attachment_wedge=attachment_wedge,
          attachment_patch=attachment_patch,
          message=(
            'exact Euler shock and ambient sources formed a connected '
            'source-supported attachment patch; reflected closure, '
            'state-chain handoff, and production promotion remain open'
          ),
        )
      ####
      failure_status = (
        MocEulerAmbientShockFieldStatus.ENTROPY_TRANSPORT_REQUIRED
        if attachment_patch.status
        is MocEulerAmbientAttachmentPatchStatus.ENTROPY_LINEAGE_FAILURE
        else MocEulerAmbientShockFieldStatus.ATTACHMENT_GEOMETRY_FAILURE
      )
      failure_message = attachment_patch.message
    else:
      failure_status = MocEulerAmbientShockFieldStatus.ATTACHMENT_GEOMETRY_FAILURE
      failure_message = (
        'the exact ambient boundary shares the shock attachment point; the '
        'attachment-aware search found no admissible forward wedge '
        f'({attachment_wedge.status.value})'
      )
    ####
    return _field_failure(
      failure_status,
      shock_boundary,
      march,
      ambient_pressure,
      entropy_residuals=entropy_residuals,
      attachment_wedge=attachment_wedge,
      attachment_patch=attachment_patch,
      ambient_boundary_verified=True,
      entropy_lineage_verified=not entropy_pairing_failure,
      local_field_verified=False,
      message=failure_message,
    )
  ####
  field = assemble_euler_consistent_companion_characteristic_strip(
    shock_boundary,
    companion,
    position_tolerance_m=position_tolerance_m,
    invariant_tolerance=invariant_tolerance,
    pressure_tolerance=pressure_tolerance_value,
  )
  if not field.converged:
    status = (
      MocEulerAmbientShockFieldStatus.ATTACHMENT_GEOMETRY_FAILURE
      if 'no forward margin' in field.message
      else MocEulerAmbientShockFieldStatus.FIELD_FAILURE
    )
    return _field_failure(
      status,
      shock_boundary,
      march,
      ambient_pressure,
      entropy_residuals=entropy_residuals,
      ambient_boundary_verified=True,
      entropy_lineage_verified=True,
      local_field_verified=False,
      message=f'exact Euler ambient strip assembly failed: {field.message}',
    )
  ####
  return MocEulerAmbientShockFieldResult(
    status=MocEulerAmbientShockFieldStatus.CONVERGED_OPEN,
    shock_boundary=shock_boundary,
    ambient_march=march,
    field=field,
    ambient_pressure_Pa=ambient_pressure,
    entropy_residuals=entropy_residuals,
    maximum_entropy_residual=maximum_entropy_residual,
    ambient_boundary_verified=True,
    entropy_lineage_verified=True,
    local_field_verified=bool(
      field.shock_boundary_local_euler_verified
      and field.companion_boundary_contract_verified
      and field.pressure_lineage_verified
      and field.state_sampling_available
    ),
    message=(
      'exact Euler shock and solver-owned ambient boundary form a local '
      'open characteristic strip; reflected/free-boundary closure and '
      'continued physical cell promotion remain pending'
    ),
  )
####
