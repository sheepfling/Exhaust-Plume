"""Free-boundary closure probe for a bounded characteristic continuation remesh.

The solver-owned remesh is a diagnostic upstream band, not an accepted Euler
field. This module gives that band an explicit, bounded callback seam for a
reflected/free-boundary shock attempt. Leaving the remesh is reported as a
domain boundary by default; the opt-in outgoing C+ layer marches across the
exact C− frontier and admits only locally residual-gated cells. No
extrapolated upstream state or physical shock-cell-chain cell is created.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import Enum
from math import exp, isfinite, log
from typing import Any

from exhaust_plume.models.moc.chain import (
  MocChainBoundarySample,
  MocChainTerminationDecision,
  MocChainTerminationReason,
)
from exhaust_plume.models.moc.coupled import (
  MocAmbientPhysicalFieldResult,
  solve_marched_attached_shock_with_ambient_centerline_physical_field,
)
from exhaust_plume.models.moc.euler_entropy_characteristic_continuation import (
  MocEulerAmbientFirstWedgeEntropyCharacteristicSegmentResult,
  _solve_ambient_segment,
  _triangle_weights,
)
from exhaust_plume.models.moc.euler_entropy_characteristic_continuation_remesh import (
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshResult,
  _boundary_state,
)
from exhaust_plume.models.moc.euler_entropy_characteristic_frontier import (
  MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierCoverageResult,
  audit_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier_path,
  extract_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier,
)
from exhaust_plume.models.moc.euler_entropy_carry import _cell_euler_residual
from exhaust_plume.models.moc.euler_first_wedge_remesh import (
  MocEulerAmbientFirstWedgeCellSample,
)
from exhaust_plume.models.moc.free_boundary import (
  MocFreeBoundaryShockResult,
  MocFreeBoundaryShockStatus,
)
from exhaust_plume.models.moc.primitives import (
  CharacteristicState,
  inverse_prandtl_meyer_angle_rad,
)
from exhaust_plume.util.aero.shock_validity import ShockBranch

__all__ = (
  'MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus',
  'MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryResult',
  'solve_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary',
)


class MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus(
  str,
  Enum,
):
  """Outcome of a reflected/free-boundary attempt from a bounded remesh."""

  CONVERGED_CLOSURE_PROBE = (
    'converged_entropy_characteristic_remesh_free_boundary_closure_probe'
  )
  INVALID_INPUT = 'invalid_input'
  REMESH_REQUIRED = 'entropy_characteristic_remesh_required'
  HANDOFF_FAILURE = 'entropy_characteristic_remesh_free_boundary_handoff_failure'
  UPSTREAM_REMESH_BOUNDARY = (
    'entropy_characteristic_remesh_free_boundary_upstream_remesh_boundary'
  )
  AMBIENT_ATTACHMENT_FAILURE = (
    'entropy_characteristic_remesh_free_boundary_ambient_attachment_failure'
  )
  REFLECTED_FIELD_FAILURE = (
    'entropy_characteristic_remesh_free_boundary_reflected_field_failure'
  )
####


def _finite_point(point_m: Sequence[float]) -> tuple[float, float] | None:
  try:
    point = (float(point_m[0]), float(point_m[1]))
  except (IndexError, TypeError, ValueError):
    return None
  ####
  return point if all(isfinite(value) for value in point) else None
####


@dataclass(frozen=True, slots=True)
class _FrontierBridgeDiagnosticSampler:
  """Sample a bounded outgoing layer followed by the retained remesh."""

  samples: tuple[MocEulerAmbientFirstWedgeCellSample, ...]
  _bounds: tuple[tuple[float, float, float, float], ...] = field(
    init=False,
    repr=False,
    compare=False,
  )

  def __post_init__(self) -> None:
    samples = tuple(self.samples)
    if any(
      not isinstance(sample, MocEulerAmbientFirstWedgeCellSample)
      for sample in samples
    ):
      raise TypeError('frontier bridge samples must be typed cell samples')
    ####
    object.__setattr__(self, 'samples', samples)
    object.__setattr__(
      self,
      '_bounds',
      tuple(
        (
          min(point[0] for point in sample.vertices_xr_m),
          max(point[0] for point in sample.vertices_xr_m),
          min(point[1] for point in sample.vertices_xr_m),
          max(point[1] for point in sample.vertices_xr_m),
        )
        for sample in samples
      ),
    )
  ####

  def _weights_at(
    self,
    point_m: Sequence[float],
    *,
    position_tolerance_m: float,
  ) -> tuple[tuple[float, float, float], MocEulerAmbientFirstWedgeCellSample] | None:
    try:
      point = (float(point_m[0]), float(point_m[1]))
      tolerance = float(position_tolerance_m)
    except (IndexError, TypeError, ValueError):
      return None
    ####
    if not all(isfinite(value) for value in point):
      return None
    ####
    if not isfinite(tolerance) or tolerance <= 0.0:
      raise ValueError('position_tolerance_m must be finite and positive')
    ####
    selected: tuple[
      tuple[float, float, float],
      MocEulerAmbientFirstWedgeCellSample,
    ] | None = None
    reference_signature: tuple[float, float, float, float] | None = None
    for sample, bounds in zip(self.samples, self._bounds, strict=True):
      if (
        point[0] < bounds[0] - tolerance
        or point[0] > bounds[1] + tolerance
        or point[1] < bounds[2] - tolerance
        or point[1] > bounds[3] + tolerance
      ):
        continue
      ####
      weights = _triangle_weights(
        point,
        sample.vertices_xr_m,
        tolerance,
      )
      if weights is not None:
        signature = (
          sum(
            weight * state.theta_rad
            for weight, state in zip(weights, sample.states, strict=True)
          ),
          sum(
            weight * state.nu_rad
            for weight, state in zip(weights, sample.states, strict=True)
          ),
          sum(
            weight * log(pressure)
            for weight, pressure in zip(
              weights,
              sample.total_pressure_Pa,
              strict=True,
            )
          ),
          sample.states[0].gamma,
        )
        if reference_signature is None:
          selected = (weights, sample)
          reference_signature = signature
        elif any(
          abs(value - reference) > 1.0e-8
          for value, reference in zip(
            signature,
            reference_signature,
            strict=True,
          )
        ):
          # A point covered by conflicting remesh triangles has no unique
          # source state. Never make mesh ordering choose the upstream flow.
          return None
        ####
      ####
    ####
    return selected
  ####

  def state_at(
    self,
    point_m: Sequence[float],
    *,
    position_tolerance_m: float,
  ) -> CharacteristicState | None:
    sampled = self._weights_at(
      point_m,
      position_tolerance_m=position_tolerance_m,
    )
    if sampled is None:
      return None
    ####
    weights, sample = sampled
    try:
      point = (float(point_m[0]), float(point_m[1]))
      theta = sum(
        weight * state.theta_rad
        for weight, state in zip(weights, sample.states, strict=True)
      )
      nu = sum(
        weight * state.nu_rad
        for weight, state in zip(weights, sample.states, strict=True)
      )
      inversion = inverse_prandtl_meyer_angle_rad(nu, sample.states[0].gamma)
      if not inversion.converged or inversion.value is None:
        return None
      ####
      return CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=theta,
        mach=inversion.value,
        gamma=sample.states[0].gamma,
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError):
      return None
    ####
  ####

  def total_pressure_at(
    self,
    point_m: Sequence[float],
    *,
    position_tolerance_m: float,
  ) -> float | None:
    sampled = self._weights_at(
      point_m,
      position_tolerance_m=position_tolerance_m,
    )
    if sampled is None:
      return None
    ####
    weights, sample = sampled
    try:
      return exp(
        sum(
          weight * log(pressure)
          for weight, pressure in zip(
            weights,
            sample.total_pressure_Pa,
            strict=True,
          )
        )
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError):
      return None
    ####
  ####

  def static_pressure_at(
    self,
    point_m: Sequence[float],
    *,
    position_tolerance_m: float,
  ) -> float | None:
    state = self.state_at(
      point_m,
      position_tolerance_m=position_tolerance_m,
    )
    total_pressure = self.total_pressure_at(
      point_m,
      position_tolerance_m=position_tolerance_m,
    )
    if state is None or total_pressure is None:
      return None
    ####
    try:
      return total_pressure / (
        1.0 + 0.5 * (state.gamma - 1.0) * state.mach * state.mach
      ) ** (state.gamma / (state.gamma - 1.0))
    except (ArithmeticError, FloatingPointError, TypeError, ValueError):
      return None
    ####
  ####
####


def _layer_sources(
  samples: tuple[MocChainBoundarySample, ...],
  midpoints: bool,
) -> tuple[MocChainBoundarySample, ...]:
  """Launch extra C+ rays on the retained piecewise linear C- trace.

  Keep all original corners, including the final steep turn. Interpolate
  theta, nu and log total pressure exactly as the triangular field does
  on a shared edge. The physical handoff still uses the original trace.
  """

  if not midpoints or len(samples) < 2:
    return samples
  ####
  dense = [samples[0]]
  for left, right in zip(samples, samples[1:]):
    _, state, pressure = _boundary_state(
      left.state, right.state, left.total_pressure_Pa, right.total_pressure_Pa, .5,
    )
    dense.append(MocChainBoundarySample(state=state, total_pressure_Pa=pressure))
    dense.append(right)
  ####
  return tuple(dense)
####


def _solve_outgoing_frontier_bridge(
  remesh: MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshResult,
  frontier: Any,
  ambient_pressure_Pa: float,
  target_centerline_y_m: float,
  *,
  position_tolerance_m: float,
  characteristic_residual_tolerance: float,
  maximum_iterations: int,
  use_frontier_midpoints: bool = False,
) -> tuple[
  tuple[MocEulerAmbientFirstWedgeEntropyCharacteristicSegmentResult, ...],
  tuple[MocEulerAmbientFirstWedgeCellSample, ...],
  tuple[float, ...],
  bool,
]:
  """March a connected ambient C+ layer from the exact C- frontier."""

  if (
    not frontier.converged
    or len(frontier.samples) < 2
    or remesh.source_pressure_gradient is None
  ):
    return (), (), (), False
  ####
  try:
    source = _layer_sources(frontier.samples, use_frontier_midpoints)
  except (ArithmeticError, TypeError, ValueError):
    return (), (), (), False
  ####
  outer = source[0]
  try:
    outer_static_pressure = outer.total_pressure_Pa / (
      1.0
      + 0.5 * (outer.state.gamma - 1.0) * outer.state.mach * outer.state.mach
    ) ** (outer.state.gamma / (outer.state.gamma - 1.0))
    ambient_pressure_residual = abs(
      log(outer_static_pressure / ambient_pressure_Pa)
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError):
    return (), (), (), False
  ####
  if ambient_pressure_residual > characteristic_residual_tolerance:
    return (), (), (), False
  ####

  def make_cell(
    vertices: tuple[tuple[float, float], ...],
    states: tuple[CharacteristicState, ...],
    total_pressure: tuple[float, ...],
  ) -> tuple[MocEulerAmbientFirstWedgeCellSample, float, float] | None:
    signed_area = 0.5 * sum(
      first[0] * second[1] - second[0] * first[1]
      for first, second in zip(vertices, (*vertices[1:], vertices[0]))
    )
    if not isfinite(signed_area) or abs(signed_area) <= 1.0e-24:
      return None
    ####
    try:
      sample = MocEulerAmbientFirstWedgeCellSample(
        vertices_xr_m=vertices,
        states=states,
        total_pressure_Pa=total_pressure,
      )
      residual = _cell_euler_residual(vertices, states, total_pressure)
    except (ArithmeticError, FloatingPointError, TypeError, ValueError):
      return None
    ####
    return sample, residual, signed_area
  ####

  segments: list[MocEulerAmbientFirstWedgeEntropyCharacteristicSegmentResult] = []
  cells: list[MocEulerAmbientFirstWedgeCellSample] = []
  residuals: list[float] = []
  boundary = [outer]
  orientation = 0.0
  residual_tolerance = remesh.cell_residual_tolerance
  for index in range(1, len(source)):
    current = source[index]
    segment = _solve_ambient_segment(
      current.state,
      current.total_pressure_Pa,
      boundary[-1].state,
      remesh.source_pressure_gradient,
      ambient_pressure_Pa,
      target_centerline_y_m,
      position_tolerance_m=position_tolerance_m,
      characteristic_residual_tolerance=characteristic_residual_tolerance,
      maximum_iterations=maximum_iterations,
    )
    segments.append(segment)
    if (
      not segment.converged
      or segment.end_state is None
      or segment.end_total_pressure_Pa is None
      or segment.end_state.x_m
      <= boundary[-1].point_m[0] + position_tolerance_m
    ):
      return tuple(segments), tuple(cells), tuple(residuals), False
    ####
    endpoint = MocChainBoundarySample(
      state=segment.end_state,
      total_pressure_Pa=segment.end_total_pressure_Pa,
    )
    previous_source = source[index - 1]
    if index == 1:
      candidate = make_cell(
        (
          previous_source.point_m,
          current.point_m,
          endpoint.point_m,
        ),
        (previous_source.state, current.state, endpoint.state),
        (
          previous_source.total_pressure_Pa,
          current.total_pressure_Pa,
          endpoint.total_pressure_Pa,
        ),
      )
      if candidate is None:
        return tuple(segments), tuple(cells), tuple(residuals), False
      ####
      sample, residual, signed_area = candidate
      orientation = 1.0 if signed_area > 0.0 else -1.0
      if residual > residual_tolerance:
        return tuple(segments), tuple(cells), tuple(residuals), False
      ####
      cells.append(sample)
      residuals.append(residual)
      boundary.append(endpoint)
      continue
    ####
    previous_boundary = boundary[-1]
    candidates = (
      (
        (
          (
            previous_source.point_m,
            current.point_m,
            endpoint.point_m,
          ),
          (
            previous_source.state,
            current.state,
            endpoint.state,
          ),
          (
            previous_source.total_pressure_Pa,
            current.total_pressure_Pa,
            endpoint.total_pressure_Pa,
          ),
        ),
        (
          (
            previous_source.point_m,
            endpoint.point_m,
            previous_boundary.point_m,
          ),
          (
            previous_source.state,
            endpoint.state,
            previous_boundary.state,
          ),
          (
            previous_source.total_pressure_Pa,
            endpoint.total_pressure_Pa,
            previous_boundary.total_pressure_Pa,
          ),
        ),
      ),
      (
        (
          (
            previous_source.point_m,
            current.point_m,
            previous_boundary.point_m,
          ),
          (
            previous_source.state,
            current.state,
            previous_boundary.state,
          ),
          (
            previous_source.total_pressure_Pa,
            current.total_pressure_Pa,
            previous_boundary.total_pressure_Pa,
          ),
        ),
        (
          (
            current.point_m,
            endpoint.point_m,
            previous_boundary.point_m,
          ),
          (
            current.state,
            endpoint.state,
            previous_boundary.state,
          ),
          (
            current.total_pressure_Pa,
            endpoint.total_pressure_Pa,
            previous_boundary.total_pressure_Pa,
          ),
        ),
      ),
    )
    diagonal_options: list[
      tuple[
        float,
        tuple[
          tuple[MocEulerAmbientFirstWedgeCellSample, float, float],
          tuple[MocEulerAmbientFirstWedgeCellSample, float, float],
        ],
      ]
    ] = []
    for candidate_triangles in candidates:
      built = tuple(
        make_cell(vertices, states, total_pressure)
        for vertices, states, total_pressure in candidate_triangles
      )
      if any(triangle is None for triangle in built):
        continue
      ####
      resolved = (built[0], built[1])
      assert resolved[0] is not None and resolved[1] is not None
      if any(
        (1.0 if triangle[2] > 0.0 else -1.0) != orientation
        or triangle[1] > residual_tolerance
        for triangle in resolved
      ):
        continue
      ####
      diagonal_options.append(
        (max(triangle[1] for triangle in resolved), resolved)
      )
    ####
    if not diagonal_options:
      return tuple(segments), tuple(cells), tuple(residuals), False
    ####
    _, selected = min(diagonal_options, key=lambda option: option[0])
    for sample, residual, _ in selected:
      cells.append(sample)
      residuals.append(residual)
    ####
    boundary.append(endpoint)
  ####
  expected_cell_count = 2 * len(source) - 3
  verified = bool(
    len(segments) == len(source) - 1
    and len(cells) == expected_cell_count
    and len(residuals) == expected_cell_count
    and all(residual <= residual_tolerance for residual in residuals)
  )
  return tuple(segments), tuple(cells), tuple(residuals), verified
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryResult:
  """A bounded closure attempt that never promotes a remesh to a chain cell."""

  status: MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
  remesh: MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshResult | None
  physical_field: MocAmbientPhysicalFieldResult | None
  incoming_handoff: tuple[MocChainBoundarySample, ...]
  start_point_m: tuple[float, float] | None
  ambient_pressure_Pa: float | None
  outer_flow_angle_bracket: tuple[float, float] | None
  target_centerline_y_m: float | None
  target_centerline_flow_angle_rad: float | None
  allow_zero_strength_attachment: bool
  shock_sample_count: int
  covered_sample_count: int
  first_missing_sample_index: int | None
  source_maximum_cell_euler_residual: float | None
  source_cell_euler_residuals_verified: bool
  message: str = ''
  position_tolerance_m: float = 1.0e-8
  frontier_coverage: (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierCoverageResult
    | None
  ) = None
  allow_zero_strength_endpoints: bool = False
  outgoing_frontier_bridge_enabled: bool = False
  outgoing_frontier_bridge: (
    MocEulerAmbientFirstWedgeEntropyCharacteristicSegmentResult | None
  ) = None
  outgoing_frontier_layer_segments: tuple[
    MocEulerAmbientFirstWedgeEntropyCharacteristicSegmentResult, ...
  ] = ()
  outgoing_frontier_layer_cells: tuple[MocEulerAmbientFirstWedgeCellSample, ...] = ()
  outgoing_frontier_layer_cell_euler_residuals: tuple[float, ...] = ()
  allow_negative_turn: bool = False
  use_frontier_midpoints: bool = False

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus,
    ):
      raise TypeError('status must be a remesh free-boundary status')
    ####
    if self.remesh is not None and not isinstance(
      self.remesh,
      MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshResult,
    ):
      raise TypeError('remesh must be a typed continuation remesh or None')
    ####
    if self.frontier_coverage is not None and not isinstance(
      self.frontier_coverage,
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierCoverageResult,
    ):
      raise TypeError('frontier_coverage must be typed or None')
    ####
    if not isinstance(self.allow_zero_strength_endpoints, bool):
      raise TypeError('allow_zero_strength_endpoints must be a bool')
    ####
    if not isinstance(self.outgoing_frontier_bridge_enabled, bool):
      raise TypeError('outgoing_frontier_bridge_enabled must be a bool')
    ####
    if not isinstance(self.allow_negative_turn, bool):
      raise TypeError('allow_negative_turn must be a bool')
    ####
    if not isinstance(self.use_frontier_midpoints, bool):
      raise TypeError('use_frontier_midpoints must be a bool')
    ####
    if self.outgoing_frontier_bridge is not None and not isinstance(
      self.outgoing_frontier_bridge,
      MocEulerAmbientFirstWedgeEntropyCharacteristicSegmentResult,
    ):
      raise TypeError('outgoing_frontier_bridge must be typed or None')
    ####
    layer_segments = tuple(self.outgoing_frontier_layer_segments)
    if any(
      not isinstance(
        segment,
        MocEulerAmbientFirstWedgeEntropyCharacteristicSegmentResult,
      )
      for segment in layer_segments
    ):
      raise TypeError('outgoing_frontier_layer_segments must be typed')
    ####
    layer_cells = tuple(self.outgoing_frontier_layer_cells)
    if any(
      not isinstance(cell, MocEulerAmbientFirstWedgeCellSample)
      for cell in layer_cells
    ):
      raise TypeError('outgoing_frontier_layer_cells must be typed')
    ####
    layer_residuals = tuple(
      float(value) for value in self.outgoing_frontier_layer_cell_euler_residuals
    )
    if any(not isfinite(value) or value < 0.0 for value in layer_residuals):
      raise ValueError(
        'outgoing_frontier_layer_cell_euler_residuals must be finite and nonnegative'
      )
    ####
    if len(layer_cells) != len(layer_residuals):
      raise ValueError(
        'outgoing frontier layer cells and Euler residuals must align'
      )
    ####
    object.__setattr__(self, 'outgoing_frontier_layer_segments', layer_segments)
    object.__setattr__(self, 'outgoing_frontier_layer_cells', layer_cells)
    object.__setattr__(
      self,
      'outgoing_frontier_layer_cell_euler_residuals',
      layer_residuals,
    )
    if self.physical_field is not None and not isinstance(
      self.physical_field,
      MocAmbientPhysicalFieldResult,
    ):
      raise TypeError('physical_field must be a MocAmbientPhysicalFieldResult or None')
    ####
    handoff = tuple(self.incoming_handoff)
    if any(not isinstance(sample, MocChainBoundarySample) for sample in handoff):
      raise TypeError('incoming_handoff must contain MocChainBoundarySample values')
    ####
    object.__setattr__(self, 'incoming_handoff', handoff)
    if self.start_point_m is not None:
      point = _finite_point(self.start_point_m)
      if point is None:
        raise ValueError('start_point_m must contain two finite coordinates')
      ####
      object.__setattr__(self, 'start_point_m', point)
    ####
    if self.ambient_pressure_Pa is not None:
      pressure = float(self.ambient_pressure_Pa)
      if not isfinite(pressure) or pressure <= 0.0:
        raise ValueError('ambient_pressure_Pa must be finite and positive')
      ####
      object.__setattr__(self, 'ambient_pressure_Pa', pressure)
    ####
    if self.outer_flow_angle_bracket is not None:
      bracket = tuple(float(value) for value in self.outer_flow_angle_bracket)
      if len(bracket) != 2 or not all(isfinite(value) for value in bracket):
        raise ValueError('outer_flow_angle_bracket must contain two finite values')
      ####
      object.__setattr__(self, 'outer_flow_angle_bracket', bracket)
    ####
    for name in (
      'target_centerline_y_m',
      'target_centerline_flow_angle_rad',
    ):
      value = getattr(self, name)
      if value is not None:
        numeric = float(value)
        if not isfinite(numeric):
          raise ValueError(f'{name} must be finite when supplied')
        ####
        object.__setattr__(self, name, numeric)
      ####
    ####
    if not isinstance(self.allow_zero_strength_attachment, bool):
      raise TypeError('allow_zero_strength_attachment must be a bool')
    ####
    for name in ('shock_sample_count', 'covered_sample_count'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if self.first_missing_sample_index is not None and (
      isinstance(self.first_missing_sample_index, bool)
      or not isinstance(self.first_missing_sample_index, int)
      or self.first_missing_sample_index < 0
    ):
      raise ValueError(
        'first_missing_sample_index must be a nonnegative integer or None'
      )
    ####
    if self.source_maximum_cell_euler_residual is not None:
      residual = float(self.source_maximum_cell_euler_residual)
      if not isfinite(residual) or residual < 0.0:
        raise ValueError(
          'source_maximum_cell_euler_residual must be finite and nonnegative'
        )
      ####
      object.__setattr__(self, 'source_maximum_cell_euler_residual', residual)
    ####
    if not isinstance(self.source_cell_euler_residuals_verified, bool):
      raise TypeError('source_cell_euler_residuals_verified must be a bool')
    ####
    tolerance = float(self.position_tolerance_m)
    if not isfinite(tolerance) or tolerance <= 0.0:
      raise ValueError('position_tolerance_m must be finite and positive')
    ####
    object.__setattr__(self, 'position_tolerance_m', tolerance)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def shock(self) -> MocFreeBoundaryShockResult | None:
    if self.physical_field is None or self.physical_field.ambient_attachment is None:
      return None
    ####
    return self.physical_field.ambient_attachment.shock
  ####

  @property
  def expansion_required(self) -> bool:
    """Whether the attached-shock attempt encountered a signed expansion."""

    return bool(self.shock is not None and self.shock.expansion_required)
  ####

  @property
  def attachment_status(self) -> str | None:
    if self.physical_field is None or self.physical_field.ambient_attachment is None:
      return None
    ####
    return self.physical_field.ambient_attachment.status.value
  ####

  @property
  def physical_field_status(self) -> str | None:
    return None if self.physical_field is None else self.physical_field.status.value
  ####

  @property
  def source_remesh_verified(self) -> bool:
    return bool(
      self.remesh is not None
      and self.remesh.local_characteristic_remesh_verified
      and self.remesh.diagnostic_sampling_available
    )
  ####

  @property
  def outgoing_frontier_verified(self) -> bool:
    return bool(
      self.frontier_coverage is not None
      and self.frontier_coverage.frontier is not None
      and self.frontier_coverage.frontier.converged
    )
  ####

  @property
  def outgoing_frontier_bridge_verified(self) -> bool:
    """Whether the complete optional characteristic layer was locally solved."""

    return bool(
      self.outgoing_frontier_bridge_enabled
      and self.outgoing_frontier_bridge is not None
      and self.outgoing_frontier_bridge.converged
      and self.outgoing_frontier_layer_segments
      and self.outgoing_frontier_bridge
      is self.outgoing_frontier_layer_segments[0]
      and self.outgoing_frontier_layer_verified
    )
  ####

  @property
  def outgoing_frontier_layer_verified(self) -> bool:
    frontier = (
      None
      if self.frontier_coverage is None
      else self.frontier_coverage.frontier
    )
    if (
      not self.outgoing_frontier_bridge_enabled
      or frontier is None
      or not frontier.converged
      or self.remesh is None
      or len(frontier.samples) < 2
    ):
      return False
    ####
    try:
      sources = _layer_sources(frontier.samples, self.use_frontier_midpoints)
    except (ArithmeticError, TypeError, ValueError):
      return False
    ####
    expected_segment_count = len(sources) - 1
    expected_cell_count = 2 * len(sources) - 3
    if (
      len(self.outgoing_frontier_layer_segments) != expected_segment_count
      or len(self.outgoing_frontier_layer_cells) != expected_cell_count
      or len(self.outgoing_frontier_layer_cell_euler_residuals)
      != expected_cell_count
    ):
      return False
    ####
    boundary_x = frontier.samples[0].point_m[0]
    for source_sample, segment in zip(
      sources[1:],
      self.outgoing_frontier_layer_segments,
      strict=True,
    ):
      if (
        not segment.converged
        or segment.family.value != 'C+'
        or segment.start_state != source_sample.state
        or segment.start_total_pressure_Pa != source_sample.total_pressure_Pa
        or segment.end_state is None
        or segment.end_total_pressure_Pa is None
        or segment.end_state.x_m <= boundary_x + self.position_tolerance_m
      ):
        return False
      ####
      boundary_x = segment.end_state.x_m
    ####
    if any(
      residual > self.remesh.cell_residual_tolerance
      for residual in self.outgoing_frontier_layer_cell_euler_residuals
    ):
      return False
    ####
    areas = tuple(
      0.5
      * sum(
        first[0] * second[1] - second[0] * first[1]
        for first, second in zip(
          cell.vertices_xr_m,
          (*cell.vertices_xr_m[1:], cell.vertices_xr_m[0]),
        )
      )
      for cell in self.outgoing_frontier_layer_cells
    )
    if any(abs(area) <= 1.0e-24 for area in areas):
      return False
    ####
    orientation = 1.0 if areas[0] > 0.0 else -1.0
    return all(
      (1.0 if area > 0.0 else -1.0) == orientation for area in areas
    )
  ####

  @property
  def frontier_coverage_status(self) -> str | None:
    return (
      None
      if self.frontier_coverage is None
      else self.frontier_coverage.status.value
    )
  ####

  @property
  def path_coverage_verified(self) -> bool:
    return bool(
      self.shock is not None
      and self.shock.converged
      and self.shock_sample_count == self.covered_sample_count
      and self.first_missing_sample_index is None
    )
  ####

  @property
  def reflected_free_boundary_verified(self) -> bool:
    if self.physical_field is None or self.physical_field.field is None:
      return False
    ####
    expected_handoff = self.incoming_handoff
    if (
      self.outgoing_frontier_bridge_enabled
      and self.frontier_coverage is not None
      and self.frontier_coverage.frontier is not None
    ):
      expected_handoff = self.frontier_coverage.frontier.samples
    ####
    field = self.physical_field.field
    return bool(
      self.physical_field.physical_closure_verified
      and field.incoming_handoff_states == tuple(
        sample.state for sample in expected_handoff
      )
      and field.incoming_handoff_total_pressure_Pa == tuple(
        sample.total_pressure_Pa for sample in expected_handoff
      )
      and (
        not self.outgoing_frontier_bridge_enabled
        or self.outgoing_frontier_bridge_verified
      )
    )
  ####

  @property
  def closure_probe_converged(self) -> bool:
    return bool(
      self.status
      is MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .CONVERGED_CLOSURE_PROBE
      and self.reflected_free_boundary_verified
    )
  ####

  @property
  def converged(self) -> bool:
    return self.closure_probe_converged
  ####

  @property
  def physical_closure_verified(self) -> bool:
    """Require both source Euler acceptance and reflected closure."""

    return bool(
      self.source_remesh_verified
      and self.source_cell_euler_residuals_verified
      and self.reflected_free_boundary_verified
      and (
        not self.outgoing_frontier_bridge_enabled
        or self.outgoing_frontier_bridge_verified
      )
    )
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
  def external_validation_required(self) -> bool:
    return True
  ####

  @property
  def local_consistency_verified(self) -> bool:
    return bool(
      self.source_remesh_verified
      and self.incoming_handoff
      and (
        self.path_coverage_verified
        or self.status
        is MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
        .UPSTREAM_REMESH_BOUNDARY
      )
      and (
        not self.outgoing_frontier_bridge_enabled
        or self.outgoing_frontier_bridge_verified
      )
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  @property
  def coupled_handoff_sample_count(self) -> int:
    """Number of samples actually handed to the reflected-field assembler."""

    if (
      self.outgoing_frontier_bridge_enabled
      and self.frontier_coverage is not None
      and self.frontier_coverage.frontier is not None
    ):
      return self.frontier_coverage.frontier.sample_count
    ####
    return len(self.incoming_handoff)
  ####

  def as_chain_termination_decision(self) -> MocChainTerminationDecision:
    if self.status is (
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .INVALID_INPUT
    ):
      reason = MocChainTerminationReason.INVALID_INPUT
    elif self.status in (
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .REMESH_REQUIRED,
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .HANDOFF_FAILURE,
    ):
      reason = MocChainTerminationReason.STATE_NOT_CARRIED
    elif self.status is (
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .UPSTREAM_REMESH_BOUNDARY
    ):
      reason = MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
    elif self.status is (
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .CONVERGED_CLOSURE_PROBE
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
        'remesh_free_boundary_status': self.status.value,
        'physical_field_status': self.physical_field_status,
        'attachment_status': self.attachment_status,
        'expansion_required': self.expansion_required,
        'shock_sample_count': self.shock_sample_count,
        'covered_sample_count': self.covered_sample_count,
        'first_missing_sample_index': self.first_missing_sample_index,
        'path_coverage_verified': self.path_coverage_verified,
        'outgoing_frontier_verified': self.outgoing_frontier_verified,
        'outgoing_frontier_bridge_enabled': (
          self.outgoing_frontier_bridge_enabled
        ),
        'allow_negative_turn': self.allow_negative_turn,
        'use_frontier_midpoints': self.use_frontier_midpoints,
        'outgoing_frontier_bridge_verified': (
          self.outgoing_frontier_bridge_verified
        ),
        'outgoing_frontier_layer_verified': (
          self.outgoing_frontier_layer_verified
        ),
        'outgoing_frontier_layer_segment_count': (
          len(self.outgoing_frontier_layer_segments)
        ),
        'outgoing_frontier_layer_cell_count': (
          len(self.outgoing_frontier_layer_cells)
        ),
        'outgoing_frontier_layer_maximum_cell_euler_residual': (
          None
          if not self.outgoing_frontier_layer_cell_euler_residuals
          else max(self.outgoing_frontier_layer_cell_euler_residuals)
        ),
        'outgoing_frontier_bridge_status': (
          None
          if self.outgoing_frontier_bridge is None
          else self.outgoing_frontier_bridge.status.value
        ),
        'frontier_coverage_status': self.frontier_coverage_status,
        'frontier_coverage_requested_sample_count': (
          None
          if self.frontier_coverage is None
          else self.frontier_coverage.requested_sample_count
        ),
        'frontier_coverage_covered_sample_count': (
          None
          if self.frontier_coverage is None
          else self.frontier_coverage.covered_sample_count
        ),
        'frontier_first_exterior_sample_index': (
          None
          if self.frontier_coverage is None
          else self.frontier_coverage.first_exterior_sample_index
        ),
        'frontier_first_exterior_signed_offset_m': (
          None
          if self.frontier_coverage is None
          else self.frontier_coverage.first_exterior_signed_offset_m
        ),
        'source_remesh_verified': self.source_remesh_verified,
        'source_maximum_cell_euler_residual': (
          self.source_maximum_cell_euler_residual
        ),
        'source_cell_euler_residuals_verified': (
          self.source_cell_euler_residuals_verified
        ),
        'reflected_free_boundary_verified': self.reflected_free_boundary_verified,
        'physical_closure_verified': self.physical_closure_verified,
        'chain_promotion_blocked': True,
        'production_claim_allowed': False,
        'external_validation_required': True,
        'synthetic_downstream_field_created': False,
        'physical_chain_cell_count': 0,
        'required_next_gate': (
          'source-euler-acceptance-reflected-free-boundary-closure-and-'
          'external-validation-before-continued-shock-cell-chain'
        ),
      },
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'closure_probe_converged': self.closure_probe_converged,
      'local_consistency_verified': self.local_consistency_verified,
      'source_remesh_verified': self.source_remesh_verified,
      'source_maximum_cell_euler_residual': self.source_maximum_cell_euler_residual,
      'source_cell_euler_residuals_verified': (
        self.source_cell_euler_residuals_verified
      ),
      'path_coverage_verified': self.path_coverage_verified,
      'outgoing_frontier_verified': self.outgoing_frontier_verified,
      'outgoing_frontier_bridge_enabled': self.outgoing_frontier_bridge_enabled,
      'outgoing_frontier_bridge_verified': self.outgoing_frontier_bridge_verified,
      'outgoing_frontier_bridge': (
        None
        if self.outgoing_frontier_bridge is None
        else self.outgoing_frontier_bridge.as_report()
      ),
      'outgoing_frontier_layer_verified': self.outgoing_frontier_layer_verified,
      'outgoing_frontier_layer': {
        'segment_count': len(self.outgoing_frontier_layer_segments),
        'cell_count': len(self.outgoing_frontier_layer_cells),
        'maximum_cell_euler_residual': (
          None
          if not self.outgoing_frontier_layer_cell_euler_residuals
          else max(self.outgoing_frontier_layer_cell_euler_residuals)
        ),
      },
      'frontier_coverage_status': self.frontier_coverage_status,
      'frontier_coverage': (
        None
        if self.frontier_coverage is None
        else self.frontier_coverage.as_report()
      ),
      'reflected_free_boundary_verified': self.reflected_free_boundary_verified,
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'external_validation_required': True,
      'incoming_handoff_sample_count': len(self.incoming_handoff),
      'coupled_handoff_sample_count': self.coupled_handoff_sample_count,
      'start_point_m': self.start_point_m,
      'ambient_pressure_Pa': self.ambient_pressure_Pa,
      'outer_flow_angle_bracket': self.outer_flow_angle_bracket,
      'target_centerline_y_m': self.target_centerline_y_m,
      'target_centerline_flow_angle_rad': self.target_centerline_flow_angle_rad,
      'allow_zero_strength_attachment': self.allow_zero_strength_attachment,
      'allow_zero_strength_endpoints': self.allow_zero_strength_endpoints,
      'allow_negative_turn': self.allow_negative_turn,
      'use_frontier_midpoints': self.use_frontier_midpoints,
      'shock_sample_count': self.shock_sample_count,
      'covered_sample_count': self.covered_sample_count,
      'first_missing_sample_index': self.first_missing_sample_index,
      'attachment_status': self.attachment_status,
      'expansion_required': self.expansion_required,
      'physical_field_status': self.physical_field_status,
      'shock': None if self.shock is None else self.shock.as_report(),
      'physical_field': (
        None if self.physical_field is None else self.physical_field.as_report()
      ),
      'chain_termination_decision': self.as_chain_termination_decision().as_report(),
      'message': self.message,
    }
  ####
####


def _result(
  status: MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus,
  remesh: MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshResult | None,
  *,
  physical_field: MocAmbientPhysicalFieldResult | None = None,
  incoming_handoff: Sequence[MocChainBoundarySample] = (),
  start_point_m: tuple[float, float] | None = None,
  ambient_pressure_Pa: float | None = None,
  outer_flow_angle_bracket: tuple[float, float] | None = None,
  target_centerline_y_m: float | None = None,
  target_centerline_flow_angle_rad: float | None = None,
  allow_zero_strength_attachment: bool = False,
  shock_sample_count: int = 0,
  covered_sample_count: int = 0,
  first_missing_sample_index: int | None = None,
  source_maximum_cell_euler_residual: float | None = None,
  source_cell_euler_residuals_verified: bool = False,
  position_tolerance_m: float = 1.0e-8,
  frontier_coverage: (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierCoverageResult
    | None
  ) = None,
  allow_zero_strength_endpoints: bool = False,
  outgoing_frontier_bridge_enabled: bool = False,
  outgoing_frontier_bridge: (
    MocEulerAmbientFirstWedgeEntropyCharacteristicSegmentResult | None
  ) = None,
  outgoing_frontier_layer_segments: Sequence[
    MocEulerAmbientFirstWedgeEntropyCharacteristicSegmentResult
  ] = (),
  outgoing_frontier_layer_cells: Sequence[MocEulerAmbientFirstWedgeCellSample] = (),
  outgoing_frontier_layer_cell_euler_residuals: Sequence[float] = (),
  allow_negative_turn: bool = False,
  use_frontier_midpoints: bool = False,
  message: str,
) -> MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryResult:
  return MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryResult(
    status=status,
    remesh=remesh,
    physical_field=physical_field,
    incoming_handoff=tuple(incoming_handoff),
    start_point_m=start_point_m,
    ambient_pressure_Pa=ambient_pressure_Pa,
    outer_flow_angle_bracket=outer_flow_angle_bracket,
    target_centerline_y_m=target_centerline_y_m,
    target_centerline_flow_angle_rad=target_centerline_flow_angle_rad,
    allow_zero_strength_attachment=allow_zero_strength_attachment,
    shock_sample_count=shock_sample_count,
    covered_sample_count=covered_sample_count,
    first_missing_sample_index=first_missing_sample_index,
    source_maximum_cell_euler_residual=source_maximum_cell_euler_residual,
    source_cell_euler_residuals_verified=source_cell_euler_residuals_verified,
    position_tolerance_m=position_tolerance_m,
    frontier_coverage=frontier_coverage,
    allow_zero_strength_endpoints=allow_zero_strength_endpoints,
    outgoing_frontier_bridge_enabled=outgoing_frontier_bridge_enabled,
    outgoing_frontier_bridge=outgoing_frontier_bridge,
    outgoing_frontier_layer_segments=tuple(outgoing_frontier_layer_segments),
    outgoing_frontier_layer_cells=tuple(outgoing_frontier_layer_cells),
    outgoing_frontier_layer_cell_euler_residuals=tuple(
      outgoing_frontier_layer_cell_euler_residuals
    ),
    allow_negative_turn=allow_negative_turn,
    use_frontier_midpoints=use_frontier_midpoints,
    message=message,
  )
####


def solve_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary(
  remesh: MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshResult,
  incoming_handoff: Sequence[MocChainBoundarySample],
  start_point_m: tuple[float, float],
  ambient_pressure_Pa: float,
  outer_downstream_flow_angle_lower_rad: float,
  outer_downstream_flow_angle_upper_rad: float,
  *,
  target_centerline_y_m: float = 0.0,
  target_centerline_flow_angle_rad: float = 0.0,
  sample_count: int = 17,
  branch: ShockBranch = ShockBranch.WEAK,
  position_tolerance_m: float = 1.0e-8,
  invariant_tolerance: float = 1.0e-10,
  attachment_pressure_tolerance: float = 1.0e-8,
  pressure_tolerance: float = 1.0e-8,
  tangent_tolerance: float = 1.0e-8,
  shock_angle_tolerance_rad: float = 1.0e-2,
  maximum_segment_iterations: int = 24,
  maximum_boundary_iterations: int = 16,
  maximum_shooting_iterations: int = 40,
  allow_zero_strength_attachment: bool = False,
  allow_zero_strength_endpoints: bool = False,
  allow_negative_turn: bool = False,
  use_frontier_midpoints: bool = False,
  zero_strength_start_trace: Sequence[MocChainBoundarySample] | None = None,
  use_outgoing_frontier_bridge: bool = False,
) -> MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryResult:
  """Probe reflected closure without treating the remesh as a physical field.

  When ``use_outgoing_frontier_bridge`` is enabled, the exact dense outgoing
  ``C-`` frontier seeds a connected, locally solved ambient ``C+`` layer.
  Its cells remain a bounded diagnostic source; they do not alter the remesh
  or authorize promotion into a physical shock-cell chain.

  ``allow_negative_turn`` explicitly selects the reflected descending-shock
  convention implemented by the low-level marcher. It remains disabled by
  default and does not construct an expansion fan.
  """

  if not isinstance(allow_negative_turn, bool):
    raise ValueError('allow_negative_turn must be a bool')
  ####
  if not isinstance(use_frontier_midpoints, bool) or (use_frontier_midpoints and not use_outgoing_frontier_bridge):
    raise ValueError('use_frontier_midpoints must be bool and requires the outgoing frontier bridge')
  ####
  source_residual = None if remesh is None else remesh.maximum_cell_euler_residual
  source_euler_verified = bool(
    remesh is not None and remesh.cell_euler_residuals_verified
  )
  if not isinstance(
    remesh,
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshResult,
  ):
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .INVALID_INPUT,
      None,
      message='remesh must be a typed continuation remesh result',
      allow_negative_turn=allow_negative_turn,
      use_frontier_midpoints=use_frontier_midpoints,
    )
  ####
  try:
    handoff = tuple(incoming_handoff)
  except TypeError:
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .INVALID_INPUT,
      remesh,
      message='incoming_handoff must be iterable',
    )
  ####
  common = {
    'incoming_handoff': handoff,
    'source_maximum_cell_euler_residual': source_residual,
    'source_cell_euler_residuals_verified': source_euler_verified,
    'position_tolerance_m': position_tolerance_m,
    'allow_negative_turn': allow_negative_turn,
    'use_frontier_midpoints': use_frontier_midpoints,
  }
  if any(not isinstance(sample, MocChainBoundarySample) for sample in handoff):
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .INVALID_INPUT,
      remesh,
      message='incoming_handoff must contain MocChainBoundarySample values',
      **common,
    )
  ####
  if not remesh.local_characteristic_remesh_verified or not remesh.diagnostic_sampling_available:
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .REMESH_REQUIRED,
      remesh,
      message=(
        'remesh free-boundary closure requires a locally verified bounded '
        'characteristic remesh diagnostic sampler'
      ),
      **common,
    )
  ####
  if handoff != remesh.continuation_boundary or not handoff:
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .HANDOFF_FAILURE,
      remesh,
      message='incoming_handoff must exactly match the remesh continuation boundary',
      **common,
    )
  ####
  point = _finite_point(start_point_m)
  if point is None:
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .INVALID_INPUT,
      remesh,
      message='start_point_m must contain two finite coordinates',
      **common,
    )
  ####
  try:
    ambient_pressure = float(ambient_pressure_Pa)
    lower_angle = float(outer_downstream_flow_angle_lower_rad)
    upper_angle = float(outer_downstream_flow_angle_upper_rad)
    target_y = float(target_centerline_y_m)
    target_angle = float(target_centerline_flow_angle_rad)
    tolerance = float(position_tolerance_m)
  except (TypeError, ValueError):
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .INVALID_INPUT,
      remesh,
      message='free-boundary inputs must be numeric',
      **common,
    )
  ####
  base = {
    **common,
    'start_point_m': point,
    'ambient_pressure_Pa': ambient_pressure,
    'outer_flow_angle_bracket': (lower_angle, upper_angle),
    'target_centerline_y_m': target_y,
    'target_centerline_flow_angle_rad': target_angle,
    'allow_zero_strength_attachment': allow_zero_strength_attachment,
    'allow_zero_strength_endpoints': allow_zero_strength_endpoints,
    'outgoing_frontier_bridge_enabled': use_outgoing_frontier_bridge,
    'outgoing_frontier_bridge': None,
    'outgoing_frontier_layer_segments': (),
    'outgoing_frontier_layer_cells': (),
    'outgoing_frontier_layer_cell_euler_residuals': (),
  }
  if not all(
    isfinite(value)
    for value in (
      *point,
      ambient_pressure,
      lower_angle,
      upper_angle,
      target_y,
      target_angle,
      tolerance,
    )
  ) or ambient_pressure <= 0.0 or lower_angle >= upper_angle or target_y >= point[1]:
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .INVALID_INPUT,
      remesh,
      message=(
        'free-boundary inputs must be finite, pressure positive, angle '
        'bracket ordered, and centerline below the shock start'
      ),
      **base,
    )
  ####
  if not isinstance(allow_zero_strength_attachment, bool) or not isinstance(
    allow_zero_strength_endpoints,
    bool,
  ):
    raise ValueError('zero-strength options must be bool values')
  ####
  if not isinstance(use_outgoing_frontier_bridge, bool):
    raise ValueError('use_outgoing_frontier_bridge must be a bool')
  ####
  if not isinstance(branch, ShockBranch):
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .INVALID_INPUT,
      remesh,
      message='branch must be a ShockBranch',
      **base,
    )
  ####
  frontier = extract_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier(
    remesh,
    position_tolerance_m=tolerance,
  )
  bridge_sampler = None
  if use_outgoing_frontier_bridge:
    if not frontier.converged or len(frontier.samples) < 2:
      frontier_coverage = (
        audit_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier_path(
          frontier,
          (point,),
          position_tolerance_m=tolerance,
        )
      )
      return _result(
        MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
        .REFLECTED_FIELD_FAILURE,
        remesh,
        message=(
          'outgoing frontier bridge requires an exact, locally verified C- '
          'frontier with at least two samples'
        ),
        frontier_coverage=frontier_coverage,
        **base,
      )
    ####
    if any(
      abs(point[index] - frontier.samples[0].point_m[index]) > tolerance
      for index in (0, 1)
    ):
      frontier_coverage = (
        audit_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier_path(
          frontier,
          (point,),
          position_tolerance_m=tolerance,
        )
      )
      return _result(
        MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
        .HANDOFF_FAILURE,
        remesh,
        message=(
          'outgoing frontier bridge requires start_point_m to equal the '
          'outer point of the exact C- frontier'
        ),
        frontier_coverage=frontier_coverage,
        **base,
      )
    ####
    (
      layer_segments,
      layer_cells,
      layer_residuals,
      layer_verified,
    ) = _solve_outgoing_frontier_bridge(
      remesh,
      frontier,
      ambient_pressure,
      target_y,
      position_tolerance_m=tolerance,
      characteristic_residual_tolerance=pressure_tolerance,
      maximum_iterations=maximum_segment_iterations,
      use_frontier_midpoints=use_frontier_midpoints,
    )
    bridge_segment = layer_segments[0] if layer_segments else None
    base['outgoing_frontier_bridge'] = bridge_segment
    base['outgoing_frontier_layer_segments'] = layer_segments
    base['outgoing_frontier_layer_cells'] = layer_cells
    base['outgoing_frontier_layer_cell_euler_residuals'] = layer_residuals
    if not layer_verified or bridge_segment is None:
      frontier_coverage = (
        audit_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier_path(
          frontier,
          (point,),
          position_tolerance_m=tolerance,
        )
      )
      failed_segment = next(
        (segment for segment in layer_segments if not segment.converged),
        None,
      )
      bridge_status = None if failed_segment is None else failed_segment.status.value
      return _result(
        MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
        .REFLECTED_FIELD_FAILURE,
        remesh,
        message=(
          'outgoing frontier ambient C+ layer did not close its ordered '
          'characteristic cells within the local Euler gate '
          f'(status={bridge_status})'
        ),
        frontier_coverage=frontier_coverage,
        **base,
      )
    ####
    bridge_sampler = _FrontierBridgeDiagnosticSampler(
      (*layer_cells, *remesh.cell_samples),
    )
  ####

  def state_at(sample_point: tuple[float, float]) -> CharacteristicState | None:
    if bridge_sampler is not None:
      return bridge_sampler.state_at(
        sample_point,
        position_tolerance_m=tolerance,
      )
    ####
    return remesh.diagnostic_state_at(
      sample_point,
      position_tolerance_m=tolerance,
    )
  ####

  def static_pressure_at(sample_point: tuple[float, float]) -> float | None:
    if bridge_sampler is not None:
      return bridge_sampler.static_pressure_at(
        sample_point,
        position_tolerance_m=tolerance,
      )
    ####
    return remesh.diagnostic_static_pressure_at(
      sample_point,
      position_tolerance_m=tolerance,
    )
  ####

  try:
    start_pressure = static_pressure_at(point)
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    start_pressure = None
    sampler_error = str(error)
  else:
    sampler_error = ''
  ####
  if start_pressure is None:
    frontier_coverage = (
      audit_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier_path(
        frontier,
        (point,),
        position_tolerance_m=tolerance,
      )
    )
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .UPSTREAM_REMESH_BOUNDARY,
      remesh,
      message=(
        'shock start point is outside the bounded characteristic remesh; '
        f'no upstream state was extrapolated{": " + sampler_error if sampler_error else ""}'
      ),
      frontier_coverage=frontier_coverage,
      **base,
    )
  ####

  try:
    physical_field = solve_marched_attached_shock_with_ambient_centerline_physical_field(
      state_at,
      static_pressure_at,
      point,
      ambient_pressure,
      lower_angle,
      upper_angle,
      target_centerline_y_m=target_y,
      target_centerline_flow_angle_rad=target_angle,
      incoming_handoff=(frontier.samples if use_outgoing_frontier_bridge else handoff),
      sample_count=sample_count,
      branch=branch,
      position_tolerance_m=tolerance,
      invariant_tolerance=invariant_tolerance,
      attachment_pressure_tolerance=attachment_pressure_tolerance,
      pressure_tolerance=pressure_tolerance,
      tangent_tolerance=tangent_tolerance,
      shock_angle_tolerance_rad=shock_angle_tolerance_rad,
      maximum_segment_iterations=maximum_segment_iterations,
      maximum_boundary_iterations=maximum_boundary_iterations,
      maximum_shooting_iterations=maximum_shooting_iterations,
      allow_zero_strength_attachment=allow_zero_strength_attachment,
      zero_strength_start_trace=zero_strength_start_trace,
      allow_zero_strength_endpoints=allow_zero_strength_endpoints,
      allow_negative_turn=allow_negative_turn,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    frontier_coverage = (
      audit_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier_path(
        frontier,
        (point,),
        position_tolerance_m=tolerance,
      )
    )
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .REFLECTED_FIELD_FAILURE,
      remesh,
      message=f'remesh free-boundary coupling raised: {error}',
      physical_field=None,
      frontier_coverage=frontier_coverage,
      **base,
    )
  ####
  shock = physical_field.ambient_attachment
  shock_result = None if shock is None else shock.shock
  shock_sample_count = 0 if shock_result is None else len(shock_result.shock_points_m)
  covered_sample_count = (
    0 if shock_result is None else len(shock_result.upstream_states)
  )
  first_missing_sample_index = (
    None if shock_result is None else shock_result.failed_sample_index
  )
  candidate_path = (
    [] if shock_result is None else list(shock_result.shock_points_m)
  )
  if shock_result is not None and shock_result.failed_point_m is not None:
    failed_point = shock_result.failed_point_m
    if not candidate_path or any(
      abs(failed_point[index] - candidate_path[-1][index]) > tolerance
      for index in (0, 1)
    ):
      candidate_path.append(failed_point)
    ####
  ####
  if not candidate_path:
    candidate_path.append(point)
  ####
  frontier_coverage = (
    audit_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier_path(
      frontier,
      tuple(candidate_path),
      position_tolerance_m=tolerance,
    )
  )
  if (
    shock_result is not None
    and shock_result.status is MocFreeBoundaryShockStatus.UPSTREAM_FIELD_FAILURE
  ):
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .UPSTREAM_REMESH_BOUNDARY,
      remesh,
      physical_field=physical_field,
      shock_sample_count=shock_sample_count,
      covered_sample_count=covered_sample_count,
      first_missing_sample_index=first_missing_sample_index,
      frontier_coverage=frontier_coverage,
      message=(
        'reflected/free-boundary shock left the bounded characteristic remesh '
        'before closure; no extrapolation or physical endpoint was inferred'
      ),
      **base,
    )
  ####
  if not physical_field.converged or not physical_field.physical_closure_verified:
    return _result(
      MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
      .REFLECTED_FIELD_FAILURE,
      remesh,
      physical_field=physical_field,
      shock_sample_count=shock_sample_count,
      covered_sample_count=covered_sample_count,
      first_missing_sample_index=first_missing_sample_index,
      frontier_coverage=frontier_coverage,
      message=(
        'reflected/free-boundary closure did not pass its physical field '
        f'gates: {physical_field.message}'
      ),
      **base,
    )
  ####
  return _result(
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
    .CONVERGED_CLOSURE_PROBE,
    remesh,
    physical_field=physical_field,
    shock_sample_count=shock_sample_count,
    covered_sample_count=covered_sample_count,
    first_missing_sample_index=first_missing_sample_index,
    frontier_coverage=frontier_coverage,
    message=(
      'reflected/free-boundary closure converged over the bounded remesh, but '
      'source Euler acceptance and external validation remain required before '
      'any physical shock-cell-chain promotion'
    ),
    **base,
  )
####
