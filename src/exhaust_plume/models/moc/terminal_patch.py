"""Centerline-reflected continuation from an open shock/ambient trace.

The correctly oriented shock/ambient strip ends on a shock-sourced ``C+``
trace.  This module consumes that trace as the ``C-`` source boundary of the
next compatible patch, reflects each source characteristic to the centerline,
and assembles the triangular net between the incoming trace and centerline.

The patch is deliberately open at its downstream front.  Its value is the
typed outgoing trace and the combined topology check: a future shock-fitting
solver can consume that front without treating an arbitrary line or a
reduced-order cell as a resolved boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Sequence

from exhaust_plume.models.moc.ambient_shock_strip import (
  MocAmbientShockStripResult,
  MocAmbientShockStripStatus,
)
from exhaust_plume.models.moc.chain import (
  MocChainBoundarySample,
  MocCharacteristicTraceResult,
  validate_characteristic_trace,
)
from exhaust_plume.models.moc.primitives import (
  CharacteristicFamily,
  CharacteristicPointResult,
  CharacteristicState,
  MocPrimitiveStatus,
  centerline_characteristic_point,
  interior_characteristic_point,
  inverse_prandtl_meyer_angle_rad,
)
from exhaust_plume.models.moc.topology import MocTopologyResult, validate_moc_mesh
from exhaust_plume.models.moc.zone import MocCharacteristicCell, MocCharacteristicNode

__all__ = (
  'MocReflectedTracePolarity',
  'MocReflectedTracePolarityResult',
  'MocReflectedTraceCompressionProfile',
  'classify_reflected_trace_polarity',
  'build_reflected_trace_compression_profile',
  'MocTerminalReflectionPatchStatus',
  'MocTerminalReflectionPatchResult',
  'assemble_terminal_trace_centerline_patch',
)


class MocReflectedTracePolarity(str, Enum):
  """Turn character required by a reflected trace's reference law."""

  COMPRESSION = 'compression-required'
  EXPANSION = 'expansion-required'
  MIXED = 'mixed-polarity'
  NEUTRAL = 'neutral'
  INVALID_INPUT = 'invalid-input'
####


@dataclass(frozen=True, slots=True)
class MocReflectedTracePolarityResult:
  """Polarity evidence for an exact reflected characteristic trace.

  The reference turn is the difference between a linearly interpolated
  downstream angle and the carried trace angle at the same ordinate.  It is
  a classification of the selected reference law, not a claim that the
  canonical plume has a linear downstream boundary.
  """

  status: MocReflectedTracePolarity
  source_flow_angles_rad: tuple[float, ...] = ()
  reference_flow_angles_rad: tuple[float, ...] = ()
  reference_turns_rad: tuple[float, ...] = ()
  minimum_interior_turn_rad: float | None = None
  maximum_interior_turn_rad: float | None = None
  compression_sample_count: int = 0
  expansion_sample_count: int = 0
  neutral_sample_count: int = 0
  message: str = ''

  @property
  def converged(self) -> bool:
    """Whether the trace supplied enough finite evidence to classify."""

    return self.status is not MocReflectedTracePolarity.INVALID_INPUT
  ####

  @property
  def requires_trace_referenced_profile(self) -> bool:
    """Whether the old affine law would request an expansion or mix signs."""

    return self.status in (
      MocReflectedTracePolarity.EXPANSION,
      MocReflectedTracePolarity.MIXED,
    )
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'source_flow_angles_rad': list(self.source_flow_angles_rad),
      'reference_flow_angles_rad': list(self.reference_flow_angles_rad),
      'reference_turns_rad': list(self.reference_turns_rad),
      'minimum_interior_turn_rad': self.minimum_interior_turn_rad,
      'maximum_interior_turn_rad': self.maximum_interior_turn_rad,
      'compression_sample_count': self.compression_sample_count,
      'expansion_sample_count': self.expansion_sample_count,
      'neutral_sample_count': self.neutral_sample_count,
      'requires_trace_referenced_profile': self.requires_trace_referenced_profile,
      'reference_law': 'linear-endpoint-flow-angle-reference',
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedTraceCompressionProfile:
  """A bounded, trace-referenced compression turn law.

  The default profile retains the established affine endpoint baseline.  An
  explicit opt-in can instead use the retained reflected trace as a
  piecewise-linear baseline in ordinate.  A non-negative ``4*s*(1-s)``
  envelope supplies a signed interior compression while retaining zero-strength
  Mach-wave endpoints. ``compression_turn_sign`` selects the signed shock side.
  This is an explicit research closure
  for a continued-chain experiment; it is not the missing canonical
  expansion/remeshing solution.
  """

  source_trace: tuple[MocChainBoundarySample, ...]
  target_centerline_y_m: float
  target_centerline_flow_angle_rad: float
  compression_amplitude_rad: float
  baseline_flow_angles_rad: tuple[float, ...]
  envelope_skew: float = 0.0
  use_interpolated_trace_baseline: bool = False
  compression_turn_sign: int = 1

  def __post_init__(self) -> None:
    if len(self.source_trace) < 3:
      raise ValueError('compression profile requires at least three trace samples')
    ####
    if len(self.baseline_flow_angles_rad) != len(self.source_trace):
      raise ValueError('compression profile baseline must match the source trace')
    ####
    if not all(isfinite(float(value)) for value in (
      self.target_centerline_y_m,
      self.target_centerline_flow_angle_rad,
      self.compression_amplitude_rad,
      *self.baseline_flow_angles_rad,
    )):
      raise ValueError('compression profile values must be finite')
    ####
    if self.compression_amplitude_rad <= 0.0:
      raise ValueError('compression_amplitude_rad must be finite and positive')
    ####
    if not isfinite(float(self.envelope_skew)) or abs(self.envelope_skew) > 1.0:
      raise ValueError('envelope_skew must be finite and within [-1, 1]')
    ####
    if not isinstance(self.use_interpolated_trace_baseline, bool):
      raise TypeError('use_interpolated_trace_baseline must be a bool')
    ####
    if (
      isinstance(self.compression_turn_sign, bool)
      or not isinstance(self.compression_turn_sign, int)
      or self.compression_turn_sign not in (-1, 1)
    ):
      raise ValueError('compression_turn_sign must be either -1 or 1')
    ####
    if any(
      not isinstance(sample, MocChainBoundarySample)
      for sample in self.source_trace
    ):
      raise TypeError('source_trace must contain MocChainBoundarySample values')
    ####
    for left, right in zip(self.source_trace, self.source_trace[1:]):
      if right.state.y_m >= left.state.y_m:
        raise ValueError(
          'source_trace ordinates must strictly decrease toward the centerline'
        )
      ####
    ####
  ####

  @property
  def model(self) -> str:
    return 'reflected-trace-referenced-compression-envelope'
  ####

  @property
  def start_y_m(self) -> float:
    return float(self.source_trace[0].state.y_m)
  ####

  @property
  def end_y_m(self) -> float:
    return float(self.source_trace[-1].state.y_m)
  ####

  def flow_angle_at(
    self,
    _index: int,
    point_m: tuple[float, float],
  ) -> float:
    """Evaluate the bounded target angle at a marched shock point."""

    if len(point_m) != 2 or not all(isfinite(float(value)) for value in point_m):
      raise ValueError('point_m must contain two finite coordinates')
    ####
    denominator = self.start_y_m - self.target_centerline_y_m
    if denominator <= 0.0:
      raise ValueError('compression profile source must lie above its target centerline')
    ####
    ordinate = float(point_m[1])
    fraction = (self.start_y_m - ordinate) / denominator
    if fraction < -1.0e-8 or fraction > 1.0 + 1.0e-8:
      raise ValueError('shock point ordinate lies outside the reflected trace profile')
    ####
    fraction = max(0.0, min(1.0, fraction))
    baseline = (
      self._interpolated_trace_baseline_at(ordinate)
      if self.use_interpolated_trace_baseline
      else self.target_centerline_flow_angle_rad + (
        self.source_trace[0].state.theta_rad
        - self.target_centerline_flow_angle_rad
      ) * (1.0 - fraction)
    )
    envelope = 4.0 * fraction * (1.0 - fraction)
    envelope *= 1.0 + self.envelope_skew * (2.0 * fraction - 1.0)
    return float(
      baseline
      + self.compression_turn_sign * self.compression_amplitude_rad * envelope
    )
  ####

  def _interpolated_trace_baseline_at(self, ordinate: float) -> float:
    """Interpolate the retained trace baseline at one ordinate."""

    first = self.source_trace[0].state.y_m
    last = self.source_trace[-1].state.y_m
    if ordinate >= first:
      return float(self.baseline_flow_angles_rad[0])
    ####
    if ordinate <= last:
      return float(self.baseline_flow_angles_rad[-1])
    ####
    for left_index, (left, right) in enumerate(
      zip(self.source_trace, self.source_trace[1:])
    ):
      left_y = left.state.y_m
      right_y = right.state.y_m
      if right_y <= ordinate <= left_y:
        fraction = (left_y - ordinate) / (left_y - right_y)
        return float(
          self.baseline_flow_angles_rad[left_index]
          + fraction * (
            self.baseline_flow_angles_rad[left_index + 1]
            - self.baseline_flow_angles_rad[left_index]
          )
        )
      ####
    ####
    raise ValueError('shock point ordinate lies outside the reflected trace baseline')
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': self.model,
      'source_trace_sample_count': len(self.source_trace),
      'source_trace_start_m': self.source_trace[0].point_m,
      'source_trace_end_m': self.source_trace[-1].point_m,
      'target_centerline_y_m': self.target_centerline_y_m,
      'target_centerline_flow_angle_rad': self.target_centerline_flow_angle_rad,
      'compression_amplitude_rad': self.compression_amplitude_rad,
      'compression_turn_sign': self.compression_turn_sign,
      'envelope_skew': self.envelope_skew,
      'baseline_flow_angles_rad': list(self.baseline_flow_angles_rad),
      'endpoint_turns_are_zero': True,
      'baseline_reference': (
        'piecewise-linear-reflected-trace-flow-angle'
        if self.use_interpolated_trace_baseline
        else 'linear-endpoint-flow-angle-reference'
      ),
      'use_interpolated_trace_baseline': self.use_interpolated_trace_baseline,
      'interior_turn_envelope': '4*s*(1-s)*(1+skew*(2*s-1))',
      'canonical_expansion_remesh_solved': False,
      'production_claim_allowed': False,
    }
  ####
####


def _polarity_failure(message: str) -> MocReflectedTracePolarityResult:
  return MocReflectedTracePolarityResult(
    status=MocReflectedTracePolarity.INVALID_INPUT,
    message=message,
  )
####


def classify_reflected_trace_polarity(
  samples: Sequence[MocChainBoundarySample],
  *,
  target_centerline_y_m: float = 0.0,
  target_centerline_flow_angle_rad: float = 0.0,
  position_tolerance_m: float = 1.0e-10,
  forward_position_tolerance_m: float = 1.0e-12,
  invariant_tolerance: float = 1.0e-10,
  polarity_tolerance_rad: float = 1.0e-8,
) -> MocReflectedTracePolarityResult:
  """Classify an outgoing ``C-`` trace against an affine endpoint law."""

  try:
    trace = tuple(samples)
  except TypeError:
    return _polarity_failure('samples must be an iterable of chain samples')
  ####
  if len(trace) < 3:
    return _polarity_failure('reflected trace polarity requires at least three samples')
  ####
  if any(not isinstance(sample, MocChainBoundarySample) for sample in trace):
    return _polarity_failure('reflected trace polarity requires typed chain samples')
  ####
  for name, value in (
    ('target_centerline_y_m', target_centerline_y_m),
    ('target_centerline_flow_angle_rad', target_centerline_flow_angle_rad),
    ('position_tolerance_m', position_tolerance_m),
    ('forward_position_tolerance_m', forward_position_tolerance_m),
    ('invariant_tolerance', invariant_tolerance),
    ('polarity_tolerance_rad', polarity_tolerance_rad),
  ):
    try:
      numeric_value = float(value)
    except (TypeError, ValueError):
      return _polarity_failure(f'{name} must be numeric')
    ####
    if not isfinite(numeric_value) or (
      numeric_value <= 0.0
      and name in (
        'position_tolerance_m',
        'forward_position_tolerance_m',
        'invariant_tolerance',
        'polarity_tolerance_rad',
      )
    ):
      return _polarity_failure(f'{name} must be finite and valid')
    ####
  ####
  target_y = float(target_centerline_y_m)
  target_angle = float(target_centerline_flow_angle_rad)
  position_tolerance = float(position_tolerance_m)
  forward_tolerance = float(forward_position_tolerance_m)
  invariant_tolerance = float(invariant_tolerance)
  polarity_tolerance = float(polarity_tolerance_rad)
  first = trace[0].state
  last = trace[-1].state
  if first.y_m <= target_y + position_tolerance:
    return _polarity_failure('reflected trace source must lie above the target centerline')
  ####
  if abs(last.y_m - target_y) > position_tolerance:
    return _polarity_failure('reflected trace endpoint must lie on the target centerline')
  ####
  if abs(last.theta_rad - target_angle) > polarity_tolerance:
    return _polarity_failure(
      'reflected trace endpoint flow angle must match the target centerline angle'
    )
  ####
  reference_invariant = first.k_minus
  for index, (left, right) in enumerate(zip(trace, trace[1:])):
    if right.state.x_m <= left.state.x_m + forward_tolerance:
      return _polarity_failure(
        f'reflected trace sample {index + 1} is not strictly downstream'
      )
    ####
    if right.state.y_m >= left.state.y_m - forward_tolerance:
      return _polarity_failure(
        f'reflected trace sample {index + 1} is not strictly toward the centerline'
      )
    ####
    if abs(right.state.gamma - first.gamma) > invariant_tolerance:
      return _polarity_failure(
        f'reflected trace sample {index + 1} uses a different gamma'
      )
    ####
    if abs(right.state.k_minus - reference_invariant) > invariant_tolerance:
      return _polarity_failure(
        f'reflected trace sample {index + 1} does not preserve the C- invariant'
      )
    ####
  ####
  source_angles = tuple(float(sample.state.theta_rad) for sample in trace)
  reference_angles = tuple(
    target_angle + (source_angles[0] - target_angle) * (
      (sample.state.y_m - target_y) / (first.y_m - target_y)
    )
    for sample in trace
  )
  turns = tuple(
    reference - source
    for reference, source in zip(reference_angles, source_angles, strict=True)
  )
  interior_turns = turns[1:-1]
  compression_count = sum(turn > polarity_tolerance for turn in interior_turns)
  expansion_count = sum(turn < -polarity_tolerance for turn in interior_turns)
  neutral_count = len(interior_turns) - compression_count - expansion_count
  if compression_count and expansion_count:
    status = MocReflectedTracePolarity.MIXED
  elif compression_count:
    status = MocReflectedTracePolarity.COMPRESSION
  elif expansion_count:
    status = MocReflectedTracePolarity.EXPANSION
  else:
    status = MocReflectedTracePolarity.NEUTRAL
  ####
  return MocReflectedTracePolarityResult(
    status=status,
    source_flow_angles_rad=source_angles,
    reference_flow_angles_rad=reference_angles,
    reference_turns_rad=turns,
    minimum_interior_turn_rad=min(interior_turns, default=None),
    maximum_interior_turn_rad=max(interior_turns, default=None),
    compression_sample_count=compression_count,
    expansion_sample_count=expansion_count,
    neutral_sample_count=neutral_count,
    message=(
      'reflected trace is compression-compatible with the affine reference law'
      if status is MocReflectedTracePolarity.COMPRESSION
      else (
        'reflected trace requires a trace-referenced or canonical expansion '
        'treatment; the affine law requests a non-compressive turn'
        if status in (
          MocReflectedTracePolarity.EXPANSION,
          MocReflectedTracePolarity.MIXED,
        )
        else 'reflected trace is neutral relative to the affine reference law'
      )
    ),
  )
####


def build_reflected_trace_compression_profile(
  samples: Sequence[MocChainBoundarySample],
  compression_amplitude_rad: float,
  *,
  target_centerline_y_m: float = 0.0,
  target_centerline_flow_angle_rad: float = 0.0,
  envelope_skew: float = 0.0,
  use_interpolated_trace_baseline: bool = False,
  compression_turn_sign: int = 1,
) -> MocReflectedTraceCompressionProfile:
  """Build the explicit signed-turn profile used by the research lane.

  The established affine endpoint baseline remains the default for
  compatibility.  The retained-trace baseline is reserved for callers that
  explicitly opt into the trace-referenced global research lane. The positive
  amplitude is a magnitude; ``compression_turn_sign`` selects the compression
  side and defaults to the established positive-turn convention.
  """

  trace = tuple(samples)
  amplitude = float(compression_amplitude_rad)
  if len(trace) < 3:
    raise ValueError('reflected trace profile requires at least three samples')
  ####
  if any(not isinstance(sample, MocChainBoundarySample) for sample in trace):
    raise TypeError('samples must contain MocChainBoundarySample values')
  ####
  target_y = float(target_centerline_y_m)
  target_angle = float(target_centerline_flow_angle_rad)
  if not all(isfinite(value) for value in (target_y, target_angle, amplitude)):
    raise ValueError('reflected trace profile inputs must be finite')
  ####
  if amplitude <= 0.0:
    raise ValueError('compression_amplitude_rad must be finite and positive')
  ####
  skew = float(envelope_skew)
  if not isfinite(skew) or abs(skew) > 1.0:
    raise ValueError('envelope_skew must be finite and within [-1, 1]')
  ####
  if not isinstance(use_interpolated_trace_baseline, bool):
    raise TypeError('use_interpolated_trace_baseline must be a bool')
  ####
  start_y = trace[0].state.y_m
  if start_y <= target_y:
    raise ValueError('reflected trace source must lie above the target centerline')
  ####
  if abs(trace[-1].state.y_m - target_y) > 1.0e-8:
    raise ValueError('reflected trace endpoint must lie on the target centerline')
  ####
  if abs(trace[-1].state.theta_rad - target_angle) > 1.0e-8:
    raise ValueError(
      'reflected trace endpoint flow angle must match the target centerline angle'
    )
  ####
  baseline = (
    tuple(float(sample.state.theta_rad) for sample in trace)
    if use_interpolated_trace_baseline
    else tuple(
      target_angle + (trace[0].state.theta_rad - target_angle) * (
        (sample.state.y_m - target_y) / (start_y - target_y)
      )
      for sample in trace
    )
  )
  return MocReflectedTraceCompressionProfile(
    source_trace=trace,
    target_centerline_y_m=target_y,
    target_centerline_flow_angle_rad=target_angle,
    compression_amplitude_rad=amplitude,
    baseline_flow_angles_rad=baseline,
    envelope_skew=skew,
    use_interpolated_trace_baseline=use_interpolated_trace_baseline,
    compression_turn_sign=compression_turn_sign,
  )
####


class MocTerminalReflectionPatchStatus(str, Enum):
  """Outcome of reflecting an open terminal trace to the centerline."""

  CONVERGED_OPEN = 'converged_open_terminal_reflection_patch'
  INVALID_INPUT = 'invalid_input'
  STRIP_FAILURE = 'open_strip_failure'
  AXIS_FAILURE = 'centerline_reflection_failure'
  GEOMETRY_FAILURE = 'geometry_failure'
  INVARIANT_FAILURE = 'invariant_failure'
  TRACE_FAILURE = 'outgoing_trace_failure'
  TOPOLOGY_FAILURE = 'topology_failure'
####


@dataclass(frozen=True, slots=True)
class MocTerminalReflectionPatchResult:
  """An open compatible patch generated from a terminal ``C+`` trace."""

  status: MocTerminalReflectionPatchStatus
  source_strip_status: MocAmbientShockStripStatus | None
  nodes: tuple[MocCharacteristicNode, ...]
  cells: tuple[MocCharacteristicCell, ...]
  topology: MocTopologyResult
  combined_topology: MocTopologyResult
  input_trace_validation: MocCharacteristicTraceResult | None
  outgoing_trace_validation: MocCharacteristicTraceResult | None
  axis_points_m: tuple[tuple[float, float], ...]
  axis_states: tuple[CharacteristicState, ...]
  axis_total_pressure_Pa: tuple[float, ...]
  outgoing_trace_points_m: tuple[tuple[float, float], ...]
  outgoing_trace_states: tuple[CharacteristicState, ...]
  outgoing_trace_total_pressure_Pa: tuple[float, ...]
  maximum_geometry_residual_m: float | None
  maximum_absolute_invariant_residual: float | None
  minimum_forward_margin_m: float | None
  message: str = ''

  @property
  def converged(self) -> bool:
    return self.status is MocTerminalReflectionPatchStatus.CONVERGED_OPEN
  ####

  @property
  def physical_closure_verified(self) -> bool:
    """The outgoing characteristic front still needs a physical boundary."""

    return False
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    """An open transition cannot become a resolved shock-cell by itself."""

    return True
  ####

  @property
  def node_count(self) -> int:
    return len(self.nodes)
  ####

  @property
  def cell_count(self) -> int:
    return len(self.cells)
  ####

  @property
  def outgoing_trace_samples(self) -> tuple[MocChainBoundarySample, ...]:
    return tuple(
      MocChainBoundarySample(state=state, total_pressure_Pa=pressure)
      for state, pressure in zip(
        self.outgoing_trace_states,
        self.outgoing_trace_total_pressure_Pa,
        strict=True,
      )
    )
  ####

  def state_at(
    self,
    point_m: tuple[float, float],
    *,
    position_tolerance_m: float = 1.0e-10,
  ) -> CharacteristicState | None:
    """Interpolate a state inside the reflected patch without extrapolation."""

    sample = self._sample_at(point_m, position_tolerance_m=position_tolerance_m)
    return None if sample is None else sample[0]
  ####

  def total_pressure_at(
    self,
    point_m: tuple[float, float],
    *,
    position_tolerance_m: float = 1.0e-10,
  ) -> float | None:
    """Return the carried total pressure at a point inside the patch."""

    sample = self._sample_at(point_m, position_tolerance_m=position_tolerance_m)
    return None if sample is None else sample[1]
  ####

  def static_pressure_at(
    self,
    point_m: tuple[float, float],
    *,
    position_tolerance_m: float = 1.0e-10,
  ) -> float | None:
    """Return the isentropic static pressure at a sampled patch state."""

    sample = self._sample_at(point_m, position_tolerance_m=position_tolerance_m)
    if sample is None:
      return None
    ####
    state, total_pressure = sample
    pressure_ratio = (
      1.0 + 0.5 * (state.gamma - 1.0) * state.mach * state.mach
    ) ** (state.gamma / (state.gamma - 1.0))
    return total_pressure / pressure_ratio
  ####

  def _sample_at(
    self,
    point_m: tuple[float, float],
    *,
    position_tolerance_m: float,
  ) -> tuple[CharacteristicState, float] | None:
    if len(point_m) != 2 or not all(isfinite(float(value)) for value in point_m):
      raise ValueError('point_m must contain two finite coordinates')
    ####
    if not isfinite(float(position_tolerance_m)) or position_tolerance_m <= 0.0:
      raise ValueError('position_tolerance_m must be finite and positive')
    ####
    point = (float(point_m[0]), float(point_m[1]))
    node_by_key = {
      (node.centerline_index, node.boundary_index): node
      for node in self.nodes
    }
    for node in self.nodes:
      if (
        abs(node.point_m[0] - point[0]) <= position_tolerance_m
        and abs(node.point_m[1] - point[1]) <= position_tolerance_m
      ):
        if node.total_pressure_Pa is None:
          return None
        ####
        return (
          CharacteristicState(
            x_m=point[0],
            y_m=point[1],
            theta_rad=node.state.theta_rad,
            mach=node.state.mach,
            gamma=node.state.gamma,
          ),
          float(node.total_pressure_Pa),
        )
      ####
    ####
    for cell in self.cells:
      samples = _terminal_cell_samples(cell, node_by_key)
      if samples is None:
        continue
      ####
      vertices, states, pressures = samples
      weights = _polygon_interpolation_weights(
        point,
        vertices,
        tolerance_m=position_tolerance_m,
      )
      if weights is None:
        continue
      ####
      theta = sum(
        weight * state.theta_rad
        for weight, state in zip(weights, states, strict=True)
      )
      nu = sum(
        weight * state.nu_rad
        for weight, state in zip(weights, states, strict=True)
      )
      inverse = inverse_prandtl_meyer_angle_rad(nu, states[0].gamma)
      if not inverse.converged or inverse.value is None:
        return None
      ####
      return (
        CharacteristicState(
          x_m=point[0],
          y_m=point[1],
          theta_rad=theta,
          mach=inverse.value,
          gamma=states[0].gamma,
        ),
        sum(weight * pressure for weight, pressure in zip(weights, pressures, strict=True)),
      )
    ####
    return None
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'source_strip_status': (
        None if self.source_strip_status is None else self.source_strip_status.value
      ),
      'node_count': self.node_count,
      'cell_count': self.cell_count,
      'topology_status': self.topology.status.value,
      'topology_connected': self.topology.connected,
      'topology_forms_closed_zone': self.topology.forms_closed_zone,
      'topology_boundary_edge_count': self.topology.boundary_edge_count,
      'topology_nonmanifold_edge_count': self.topology.nonmanifold_edge_count,
      'combined_topology_status': self.combined_topology.status.value,
      'combined_topology_connected': self.combined_topology.connected,
      'combined_topology_forms_closed_zone': self.combined_topology.forms_closed_zone,
      'combined_topology_boundary_edge_count': self.combined_topology.boundary_edge_count,
      'combined_topology_nonmanifold_edge_count': self.combined_topology.nonmanifold_edge_count,
      'input_trace_family': CharacteristicFamily.PLUS.value,
      'input_trace_validation': (
        None
        if self.input_trace_validation is None
        else self.input_trace_validation.as_report()
      ),
      'outgoing_trace_family': CharacteristicFamily.MINUS.value,
      'outgoing_trace_kind': 'terminal-characteristic-trace',
      'outgoing_trace_sample_count': len(self.outgoing_trace_points_m),
      'outgoing_trace_validation': (
        None
        if self.outgoing_trace_validation is None
        else self.outgoing_trace_validation.as_report()
      ),
      'axis_sample_count': len(self.axis_points_m),
      'axis_start_m': self.axis_points_m[0] if self.axis_points_m else None,
      'axis_end_m': self.axis_points_m[-1] if self.axis_points_m else None,
      'maximum_geometry_residual_m': self.maximum_geometry_residual_m,
      'maximum_absolute_invariant_residual': self.maximum_absolute_invariant_residual,
      'minimum_forward_margin_m': self.minimum_forward_margin_m,
      'message': self.message,
    }
  ####
####


def _empty_topology() -> MocTopologyResult:
  return validate_moc_mesh(())
####


def _failure(
  status: MocTerminalReflectionPatchStatus,
  *,
  source_strip_status: MocAmbientShockStripStatus | None,
  nodes: tuple[MocCharacteristicNode, ...] = (),
  cells: tuple[MocCharacteristicCell, ...] = (),
  topology: MocTopologyResult | None = None,
  combined_topology: MocTopologyResult | None = None,
  input_trace_validation: MocCharacteristicTraceResult | None = None,
  outgoing_trace_validation: MocCharacteristicTraceResult | None = None,
  axis_points: tuple[tuple[float, float], ...] = (),
  axis_states: tuple[CharacteristicState, ...] = (),
  axis_pressures: tuple[float, ...] = (),
  outgoing_points: tuple[tuple[float, float], ...] = (),
  outgoing_states: tuple[CharacteristicState, ...] = (),
  outgoing_pressures: tuple[float, ...] = (),
  maximum_geometry_residual_m: float | None = None,
  maximum_absolute_invariant_residual: float | None = None,
  minimum_forward_margin_m: float | None = None,
  message: str,
) -> MocTerminalReflectionPatchResult:
  return MocTerminalReflectionPatchResult(
    status=status,
    source_strip_status=source_strip_status,
    nodes=nodes,
    cells=cells,
    topology=_empty_topology() if topology is None else topology,
    combined_topology=(
      _empty_topology() if combined_topology is None else combined_topology
    ),
    input_trace_validation=input_trace_validation,
    outgoing_trace_validation=outgoing_trace_validation,
    axis_points_m=axis_points,
    axis_states=axis_states,
    axis_total_pressure_Pa=axis_pressures,
    outgoing_trace_points_m=outgoing_points,
    outgoing_trace_states=outgoing_states,
    outgoing_trace_total_pressure_Pa=outgoing_pressures,
    maximum_geometry_residual_m=maximum_geometry_residual_m,
    maximum_absolute_invariant_residual=maximum_absolute_invariant_residual,
    minimum_forward_margin_m=minimum_forward_margin_m,
    message=message,
  )
####


def _residual_maxima(
  nodes: tuple[MocCharacteristicNode, ...],
) -> tuple[float | None, float | None]:
  return (
    max(
      (
        abs(node.point_result.geometry_residual)
        for node in nodes
        if node.point_result.geometry_residual is not None
      ),
      default=None,
    ),
    max(
      (
        abs(value)
        for node in nodes
        for value in (
          node.point_result.invariant_residual_plus,
          node.point_result.invariant_residual_minus,
        )
        if value is not None
      ),
      default=None,
    ),
  )
####


def _terminal_cell_samples(
  cell: MocCharacteristicCell,
  node_by_key: dict[tuple[int, int], MocCharacteristicNode],
) -> tuple[
  tuple[tuple[float, float], ...],
  tuple[CharacteristicState, ...],
  tuple[float, ...],
] | None:
  """Return ordered state and pressure samples for one patch cell."""

  if cell.cell_kind == 'terminal-reflection-interior':
    if len(cell.centerline_indices) != 2 or len(cell.boundary_indices) != 2:
      return None
    ####
    first_axis, second_axis = cell.centerline_indices
    first_boundary, second_boundary = cell.boundary_indices
    keys = (
      (first_axis, first_boundary),
      (first_axis, second_boundary),
      (second_axis, second_boundary),
      (second_axis, first_boundary),
    )
  elif cell.cell_kind == 'terminal-reflection-axis-strip':
    if len(cell.centerline_indices) != 2:
      return None
    ####
    first_row, second_row = cell.centerline_indices
    keys = (
      (first_row, first_row),
      (first_row, second_row),
      (second_row, second_row),
    )
  else:
    return None
  ####
  nodes = tuple(node_by_key.get(key) for key in keys)
  if any(node is None or node.total_pressure_Pa is None for node in nodes):
    return None
  ####
  resolved = tuple(node for node in nodes if node is not None)
  return (
    tuple(cell.vertices_xr_m),
    tuple(node.state for node in resolved),
    tuple(float(node.total_pressure_Pa) for node in resolved if node.total_pressure_Pa is not None),
  )
####


def _triangle_interpolation_weights(
  point: tuple[float, float],
  vertices: tuple[tuple[float, float], ...],
  *,
  tolerance_m: float,
) -> tuple[float, ...] | None:
  (ax, ay), (bx, by), (cx, cy) = vertices
  denominator = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
  if abs(denominator) <= max(tolerance_m * tolerance_m, 1.0e-24):
    return None
  ####
  px, py = point
  first = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / denominator
  second = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / denominator
  third = 1.0 - first - second
  if min(first, second, third) < -1.0e-10 or max(first, second, third) > 1.0 + 1.0e-10:
    return None
  ####
  return first, second, third
####


def _polygon_interpolation_weights(
  point: tuple[float, float],
  vertices: tuple[tuple[float, float], ...],
  *,
  tolerance_m: float,
) -> tuple[float, ...] | None:
  if len(vertices) == 3:
    return _triangle_interpolation_weights(point, vertices, tolerance_m=tolerance_m)
  ####
  first = _triangle_interpolation_weights(
    point,
    (vertices[0], vertices[1], vertices[2]),
    tolerance_m=tolerance_m,
  )
  if first is not None:
    return first[0], first[1], first[2], 0.0
  ####
  second = _triangle_interpolation_weights(
    point,
    (vertices[0], vertices[2], vertices[3]),
    tolerance_m=tolerance_m,
  )
  if second is not None:
    return second[0], 0.0, second[1], second[2]
  ####
  return None
####


def assemble_terminal_trace_centerline_patch(
  strip: MocAmbientShockStripResult,
  *,
  trace_position_tolerance_m: float | None = None,
  trace_forward_tolerance_m: float | None = None,
  invariant_tolerance: float = 1.0e-10,
) -> MocTerminalReflectionPatchResult:
  """Reflect an open shock/ambient ``C+`` trace into a centerline patch.

  The incoming trace is used as the ``C-`` source boundary for this patch.
  Each source state is first sent to the centerline with a ``C-``
  characteristic, producing the ``C+`` source state on the axis.  Compatible
  intersections are then assembled with the axis source indexed before the
  trace source.  The final row is retained as an outgoing ``C-`` trace.

  The returned mesh is a connected open transition.  Its incoming trace is
  shared with the supplied strip and its outgoing front is a new typed
  boundary; neither a shock nor a physical termination is invented here.
  When the position tolerance is omitted, the trace tolerance recorded by
  the source strip is reused; standard strips retain their strict default,
  while projected physical fields retain their declared mesh tolerance.
  """

  if not isinstance(strip, MocAmbientShockStripResult):
    return _failure(
      MocTerminalReflectionPatchStatus.INVALID_INPUT,
      source_strip_status=None,
      message='strip must be a MocAmbientShockStripResult',
    )
  ####
  if trace_position_tolerance_m is None:
    trace_position_tolerance_m = strip.terminal_trace_position_tolerance_m
  ####
  for name, value in (
    ('trace_position_tolerance_m', trace_position_tolerance_m),
    ('invariant_tolerance', invariant_tolerance),
  ):
    numeric_value = float(value)
    if not isfinite(numeric_value) or numeric_value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####
  trace_position_tolerance_m = float(trace_position_tolerance_m)
  invariant_tolerance = float(invariant_tolerance)
  if trace_forward_tolerance_m is None:
    trace_forward_tolerance = float(trace_position_tolerance_m)
  else:
    trace_forward_tolerance = float(trace_forward_tolerance_m)
    if not isfinite(trace_forward_tolerance) or trace_forward_tolerance <= 0.0:
      raise ValueError('trace_forward_tolerance_m must be finite and positive')
    ####
  ####
  if (
    strip.status is not MocAmbientShockStripStatus.CONVERGED_OPEN
    or not strip.topology.connected
    or not strip.topology.forms_closed_zone
    or strip.topology.nonmanifold_edge_count
  ):
    return _failure(
      MocTerminalReflectionPatchStatus.STRIP_FAILURE,
      source_strip_status=strip.status,
      message=(
        'terminal reflection requires a converged connected open strip; '
        f'received {strip.status.value}: {strip.topology.message}'
      ),
    )
  ####

  input_trace = validate_characteristic_trace(
    strip.terminal_trace_samples,
    CharacteristicFamily.PLUS,
    position_tolerance_m=trace_position_tolerance_m,
    forward_position_tolerance_m=trace_forward_tolerance,
    invariant_tolerance=invariant_tolerance,
  )
  if not input_trace.converged:
    return _failure(
      MocTerminalReflectionPatchStatus.TRACE_FAILURE,
      source_strip_status=strip.status,
      input_trace_validation=input_trace,
      message=f'incoming terminal C+ trace failed: {input_trace.message}',
    )
  ####
  trace = input_trace.samples
  if len(trace) < 3:
    return _failure(
      MocTerminalReflectionPatchStatus.INVALID_INPUT,
      source_strip_status=strip.status,
      input_trace_validation=input_trace,
      message='terminal reflection requires at least three trace samples',
    )
  ####

  axis_results: list[CharacteristicPointResult] = []
  axis_states: list[CharacteristicState] = []
  axis_points: list[tuple[float, float]] = []
  axis_pressures: list[float] = []
  for index, sample in enumerate(trace):
    result = centerline_characteristic_point(
      sample.state,
      CharacteristicFamily.MINUS,
      position_tolerance_m=trace_position_tolerance_m,
      invariant_tolerance=invariant_tolerance,
    )
    if not result.converged or result.state is None or result.point_m is None:
      status = (
        MocTerminalReflectionPatchStatus.INVARIANT_FAILURE
        if result.status is MocPrimitiveStatus.INVARIANT_FAILURE
        else MocTerminalReflectionPatchStatus.AXIS_FAILURE
      )
      return _failure(
        status,
        source_strip_status=strip.status,
        input_trace_validation=input_trace,
        axis_points=tuple(axis_points),
        axis_states=tuple(axis_states),
        axis_pressures=tuple(axis_pressures),
        message=f'terminal trace sample {index} did not reach the centerline: {result.message}',
      )
    ####
    if abs(result.point_m[1]) > trace_position_tolerance_m or abs(result.state.theta_rad) > invariant_tolerance:
      return _failure(
        MocTerminalReflectionPatchStatus.AXIS_FAILURE,
        source_strip_status=strip.status,
        input_trace_validation=input_trace,
        axis_points=tuple(axis_points),
        axis_states=tuple(axis_states),
        axis_pressures=tuple(axis_pressures),
        message=f'centerline reflection sample {index} does not satisfy y=0 and theta=0',
      )
    ####
    if axis_points and result.point_m[0] <= axis_points[-1][0] + trace_position_tolerance_m:
      return _failure(
        MocTerminalReflectionPatchStatus.GEOMETRY_FAILURE,
        source_strip_status=strip.status,
        input_trace_validation=input_trace,
        axis_points=tuple(axis_points),
        axis_states=tuple(axis_states),
        axis_pressures=tuple(axis_pressures),
        message=f'centerline reflection sample {index} is not strictly downstream',
      )
    ####
    axis_results.append(result)
    axis_states.append(result.state)
    axis_points.append(result.point_m)
    axis_pressures.append(sample.total_pressure_Pa)
  ####

  node_by_index: dict[tuple[int, int], MocCharacteristicNode] = {}
  for trace_index, trace_sample in enumerate(trace):
    for axis_index in range(trace_index + 1):
      if trace_index == axis_index:
        point_result = axis_results[trace_index]
        point = axis_points[trace_index]
        state = axis_states[trace_index]
      else:
        point_result = interior_characteristic_point(
          axis_states[axis_index],
          trace_sample.state,
          position_tolerance_m=trace_position_tolerance_m,
          invariant_tolerance=invariant_tolerance,
        )
        if not point_result.converged or point_result.state is None or point_result.point_m is None:
          status = (
            MocTerminalReflectionPatchStatus.INVARIANT_FAILURE
            if point_result.status is MocPrimitiveStatus.INVARIANT_FAILURE
            else MocTerminalReflectionPatchStatus.GEOMETRY_FAILURE
          )
          nodes = tuple(node_by_index.values())
          maximum_geometry, maximum_invariant = _residual_maxima(nodes)
          return _failure(
            status,
            source_strip_status=strip.status,
            nodes=nodes,
            input_trace_validation=input_trace,
            axis_points=tuple(axis_points),
            axis_states=tuple(axis_states),
            axis_pressures=tuple(axis_pressures),
            maximum_geometry_residual_m=maximum_geometry,
            maximum_absolute_invariant_residual=maximum_invariant,
            message=(
              f'terminal reflection node ({trace_index}, {axis_index}) failed: '
              f'{point_result.message}'
            ),
          )
        ####
        if axis_index == 0:
          point = trace_sample.point_m
          state = trace_sample.state
        else:
          point = point_result.point_m
          state = point_result.state
        ####
      ####
      node_by_index[(trace_index, axis_index)] = MocCharacteristicNode(
        centerline_index=axis_index,
        boundary_index=trace_index,
        point_m=(float(point[0]), float(point[1])),
        state=state,
        point_result=point_result,
        total_pressure_Pa=trace_sample.total_pressure_Pa,
      )
    ####
  ####

  def node_point(trace_index: int, axis_index: int) -> tuple[float, float]:
    return node_by_index[(trace_index, axis_index)].point_m
  ####

  cells_list: list[MocCharacteristicCell] = []
  try:
    for row in range(len(trace) - 1):
      for column in range(row):
        cells_list.append(
          MocCharacteristicCell(
            cell_index=len(cells_list),
            cell_kind='terminal-reflection-interior',
            vertices_xr_m=(
              node_point(row, column),
              node_point(row + 1, column),
              node_point(row + 1, column + 1),
              node_point(row, column + 1),
            ),
            centerline_indices=(column, column + 1),
            boundary_indices=(row, row + 1),
          )
        )
      ####
      cells_list.append(
        MocCharacteristicCell(
          cell_index=len(cells_list),
          cell_kind='terminal-reflection-axis-strip',
          vertices_xr_m=(
            node_point(row, row),
            node_point(row + 1, row),
            node_point(row + 1, row + 1),
          ),
          centerline_indices=(row, row + 1),
          boundary_indices=(row + 1,),
        )
      )
    ####
  except ValueError as error:
    nodes = tuple(node_by_index.values())
    maximum_geometry, maximum_invariant = _residual_maxima(nodes)
    return _failure(
      MocTerminalReflectionPatchStatus.GEOMETRY_FAILURE,
      source_strip_status=strip.status,
      nodes=nodes,
      cells=tuple(cells_list),
      input_trace_validation=input_trace,
      axis_points=tuple(axis_points),
      axis_states=tuple(axis_states),
      axis_pressures=tuple(axis_pressures),
      maximum_geometry_residual_m=maximum_geometry,
      maximum_absolute_invariant_residual=maximum_invariant,
      message=f'terminal reflection cell geometry failed: {error}',
    )
  ####

  nodes = tuple(node_by_index.values())
  cells = tuple(cells_list)
  topology = validate_moc_mesh(cells)
  combined_topology = validate_moc_mesh((*strip.cells, *cells))
  if (
    not topology.connected
    or not topology.forms_closed_zone
    or topology.nonmanifold_edge_count
    or not combined_topology.connected
    or not combined_topology.forms_closed_zone
    or combined_topology.nonmanifold_edge_count
  ):
    maximum_geometry, maximum_invariant = _residual_maxima(nodes)
    return _failure(
      MocTerminalReflectionPatchStatus.TOPOLOGY_FAILURE,
      source_strip_status=strip.status,
      nodes=nodes,
      cells=cells,
      topology=topology,
      combined_topology=combined_topology,
      input_trace_validation=input_trace,
      axis_points=tuple(axis_points),
      axis_states=tuple(axis_states),
      axis_pressures=tuple(axis_pressures),
      maximum_geometry_residual_m=maximum_geometry,
      maximum_absolute_invariant_residual=maximum_invariant,
      message=(
        'terminal reflection topology failed: '
        f'patch={topology.message}; combined={combined_topology.message}'
      ),
    )
  ####

  outgoing_nodes = tuple(
    node_by_index[(len(trace) - 1, axis_index)]
    for axis_index in range(len(trace))
  )
  outgoing_points = tuple(node.point_m for node in outgoing_nodes)
  outgoing_states = tuple(node.state for node in outgoing_nodes)
  outgoing_pressures = (trace[-1].total_pressure_Pa,) * len(outgoing_nodes)
  outgoing_trace = validate_characteristic_trace(
    tuple(
      MocChainBoundarySample(state=state, total_pressure_Pa=pressure)
      for state, pressure in zip(outgoing_states, outgoing_pressures, strict=True)
    ),
    CharacteristicFamily.MINUS,
    position_tolerance_m=trace_position_tolerance_m,
    forward_position_tolerance_m=trace_forward_tolerance,
    invariant_tolerance=invariant_tolerance,
  )
  maximum_geometry, maximum_invariant = _residual_maxima(nodes)
  minimum_forward = min(
    (
      node.point_m[0]
      - max(
        axis_states[node.centerline_index].x_m,
        trace[node.boundary_index].state.x_m,
      )
      for node in nodes
      if node.centerline_index not in (0, node.boundary_index)
    ),
    default=None,
  )
  if not outgoing_trace.converged:
    return _failure(
      MocTerminalReflectionPatchStatus.TRACE_FAILURE,
      source_strip_status=strip.status,
      nodes=nodes,
      cells=cells,
      topology=topology,
      combined_topology=combined_topology,
      input_trace_validation=input_trace,
      outgoing_trace_validation=outgoing_trace,
      axis_points=tuple(axis_points),
      axis_states=tuple(axis_states),
      axis_pressures=tuple(axis_pressures),
      outgoing_points=outgoing_points,
      outgoing_states=outgoing_states,
      outgoing_pressures=outgoing_pressures,
      maximum_geometry_residual_m=maximum_geometry,
      maximum_absolute_invariant_residual=maximum_invariant,
      minimum_forward_margin_m=minimum_forward,
      message=f'outgoing reflected C- trace failed: {outgoing_trace.message}',
    )
  ####
  return MocTerminalReflectionPatchResult(
    status=MocTerminalReflectionPatchStatus.CONVERGED_OPEN,
    source_strip_status=strip.status,
    nodes=nodes,
    cells=cells,
    topology=topology,
    combined_topology=combined_topology,
    input_trace_validation=input_trace,
    outgoing_trace_validation=outgoing_trace,
    axis_points_m=tuple(axis_points),
    axis_states=tuple(axis_states),
    axis_total_pressure_Pa=tuple(axis_pressures),
    outgoing_trace_points_m=outgoing_points,
    outgoing_trace_states=outgoing_states,
    outgoing_trace_total_pressure_Pa=outgoing_pressures,
    maximum_geometry_residual_m=maximum_geometry,
    maximum_absolute_invariant_residual=maximum_invariant,
    minimum_forward_margin_m=minimum_forward,
    message=(
      'terminal shock-sourced C+ trace reflected to a centerline-compatible '
      'patch; outgoing C- characteristic front remains open for the next '
      'shock/boundary solve'
    ),
  )
####
