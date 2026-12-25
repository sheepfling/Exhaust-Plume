"""Model-owned remeshing at an exact-Euler shock/ambient attachment.

The attachment can lie behind the first interior characteristic ray. This
assembler therefore starts from the accepted forward wedge and builds only
supported shock ``C+``/ambient ``C-`` intersections. Unsupported source pairs
remain holes; they are never extrapolated. The result is a local open patch,
not a globally closed plume field or a production shock-cell source.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite
from typing import Any

from exhaust_plume.models.moc.euler_ambient_field import (
  MocEulerAmbientAttachmentWedgeResult,
  MocEulerAmbientAttachmentWedgeStatus,
  MocEulerAmbientBoundaryMarchResult,
  MocEulerShockBoundaryCurveResult,
  solve_euler_ambient_attachment_wedge,
)
from exhaust_plume.models.moc.primitives import (
  interior_characteristic_point,
)
from exhaust_plume.models.moc.topology import (
  MocTopologyResult,
  validate_moc_mesh,
)
from exhaust_plume.models.moc.zone import (
  MocCharacteristicCell,
  MocCharacteristicNode,
)

__all__ = (
  'MocEulerAmbientAttachmentPatchStatus',
  'MocEulerAmbientAttachmentPatchResult',
  'assemble_euler_ambient_attachment_patch',
)


class MocEulerAmbientAttachmentPatchStatus(str, Enum):
  """Outcome of assembling the model-owned attachment patch."""

  CONVERGED_OPEN_PATCH = 'converged_open_euler_attachment_patch'
  INVALID_INPUT = 'invalid_input'
  SOURCE_BOUNDARIES_REQUIRED = 'euler_attachment_source_boundaries_required'
  FIRST_WEDGE_REQUIRED = 'euler_attachment_first_wedge_required'
  ENTROPY_LINEAGE_FAILURE = 'euler_attachment_entropy_lineage_failure'
  SOURCE_PAIR_FAILURE = 'euler_attachment_source_pair_failure'
  CELL_GEOMETRY_FAILURE = 'euler_attachment_cell_geometry_failure'
  TOPOLOGY_FAILURE = 'euler_attachment_patch_topology_failure'
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientAttachmentPatchResult:
  """A connected local patch assembled from exact model source boundaries."""

  status: MocEulerAmbientAttachmentPatchStatus
  shock_boundary: MocEulerShockBoundaryCurveResult | None
  ambient_march: MocEulerAmbientBoundaryMarchResult | None
  attachment_wedge: MocEulerAmbientAttachmentWedgeResult | None
  nodes: tuple[MocCharacteristicNode, ...]
  cells: tuple[MocCharacteristicCell, ...]
  topology: MocTopologyResult
  unsupported_source_pairs: tuple[tuple[int, int], ...]
  candidate_pair_count: int
  supported_pair_count: int
  unexamined_source_pair_count: int
  minimum_forward_margin_m: float | None
  maximum_geometry_residual_m: float | None
  maximum_invariant_residual: float | None
  maximum_relative_total_pressure_residual: float | None
  position_tolerance_m: float
  invariant_tolerance: float
  pressure_tolerance: float
  message: str = ''
  physical_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocEulerAmbientAttachmentPatchStatus):
      raise TypeError('status must be a MocEulerAmbientAttachmentPatchStatus')
    ####
    for name, expected in (
      ('shock_boundary', MocEulerShockBoundaryCurveResult),
      ('ambient_march', MocEulerAmbientBoundaryMarchResult),
      ('attachment_wedge', MocEulerAmbientAttachmentWedgeResult),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must be {expected.__name__} or None')
      ####
    ####
    nodes = tuple(self.nodes)
    cells = tuple(self.cells)
    unsupported = tuple(tuple(pair) for pair in self.unsupported_source_pairs)
    if any(not isinstance(node, MocCharacteristicNode) for node in nodes):
      raise TypeError('nodes must contain MocCharacteristicNode values')
    ####
    if any(not isinstance(cell, MocCharacteristicCell) for cell in cells):
      raise TypeError('cells must contain MocCharacteristicCell values')
    ####
    if not isinstance(self.topology, MocTopologyResult):
      raise TypeError('topology must be a MocTopologyResult')
    ####
    if any(
      len(pair) != 2
      or any(isinstance(index, bool) or not isinstance(index, int) or index < 0
             for index in pair)
      for pair in unsupported
    ):
      raise ValueError('unsupported_source_pairs must contain index pairs')
    ####
    object.__setattr__(self, 'nodes', nodes)
    object.__setattr__(self, 'cells', cells)
    object.__setattr__(self, 'unsupported_source_pairs', unsupported)
    for name in (
      'candidate_pair_count',
      'supported_pair_count',
      'unexamined_source_pair_count',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if self.supported_pair_count != len(nodes):
      raise ValueError('supported_pair_count must equal the retained node count')
    ####
    if self.candidate_pair_count != (
      self.supported_pair_count
      + len(unsupported)
      + self.unexamined_source_pair_count
    ):
      raise ValueError(
        'candidate pairs must be supported, unsupported, or unexamined'
      )
    ####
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
    for name in (
      'minimum_forward_margin_m',
      'maximum_geometry_residual_m',
      'maximum_invariant_residual',
      'maximum_relative_total_pressure_residual',
    ):
      value = getattr(self, name)
      if value is not None:
        numeric = float(value)
        if not isfinite(numeric) or (name != 'minimum_forward_margin_m' and numeric < 0.0):
          raise ValueError(f'{name} must be finite and valid when supplied')
        ####
        object.__setattr__(self, name, numeric)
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
    if self.physical_closure_verified or self.production_claim_allowed:
      raise ValueError('a local attachment patch cannot claim physical closure or production')
    ####
    if not self.chain_promotion_blocked:
      raise ValueError('a local attachment patch must block chain promotion')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    """Whether the supported local patch is a connected manifold mesh."""

    return bool(
      self.status is MocEulerAmbientAttachmentPatchStatus.CONVERGED_OPEN_PATCH
      and self.cells
      and self.topology.connected
      and self.topology.nonmanifold_edge_count == 0
      and self.topology.boundary_component_count == 1
      and self.topology.boundary_is_closed_cycle
      and self.maximum_geometry_residual_m is not None
      and self.maximum_geometry_residual_m <= self.position_tolerance_m
      and self.maximum_invariant_residual is not None
      and self.maximum_invariant_residual <= self.invariant_tolerance
      and self.maximum_relative_total_pressure_residual is not None
      and self.maximum_relative_total_pressure_residual <= self.pressure_tolerance
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'shock_boundary_status': (
        None if self.shock_boundary is None else self.shock_boundary.status.value
      ),
      'ambient_march_status': (
        None if self.ambient_march is None else self.ambient_march.status.value
      ),
      'attachment_wedge_status': (
        None if self.attachment_wedge is None else self.attachment_wedge.status.value
      ),
      'candidate_pair_count': self.candidate_pair_count,
      'supported_pair_count': self.supported_pair_count,
      'unexamined_source_pair_count': self.unexamined_source_pair_count,
      'unsupported_source_pairs': [list(pair) for pair in self.unsupported_source_pairs],
      'node_count': len(self.nodes),
      'cell_count': len(self.cells),
      'topology_status': self.topology.status.value,
      'topology_connected': self.topology.connected,
      'topology_nonmanifold_edge_count': self.topology.nonmanifold_edge_count,
      'topology_boundary_component_count': self.topology.boundary_component_count,
      'topology_boundary_is_closed_cycle': self.topology.boundary_is_closed_cycle,
      'minimum_forward_margin_m': self.minimum_forward_margin_m,
      'maximum_geometry_residual_m': self.maximum_geometry_residual_m,
      'maximum_invariant_residual': self.maximum_invariant_residual,
      'maximum_relative_total_pressure_residual': (
        self.maximum_relative_total_pressure_residual
      ),
      'position_tolerance_m': self.position_tolerance_m,
      'invariant_tolerance': self.invariant_tolerance,
      'pressure_tolerance': self.pressure_tolerance,
      'physical_closure_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocEulerAmbientAttachmentPatchStatus,
  *,
  shock: MocEulerShockBoundaryCurveResult | None,
  march: MocEulerAmbientBoundaryMarchResult | None,
  wedge: MocEulerAmbientAttachmentWedgeResult | None,
  candidate_pair_count: int,
  position_tolerance_m: float,
  invariant_tolerance: float,
  pressure_tolerance: float,
  nodes: tuple[MocCharacteristicNode, ...] = (),
  cells: tuple[MocCharacteristicCell, ...] = (),
  unsupported: tuple[tuple[int, int], ...] = (),
  topology: MocTopologyResult | None = None,
  margins: tuple[float, ...] = (),
  geometry_residuals: tuple[float, ...] = (),
  invariant_residuals: tuple[float, ...] = (),
  pressure_residuals: tuple[float, ...] = (),
  message: str,
) -> MocEulerAmbientAttachmentPatchResult:
  return MocEulerAmbientAttachmentPatchResult(
    status=status,
    shock_boundary=shock,
    ambient_march=march,
    attachment_wedge=wedge,
    nodes=nodes,
    cells=cells,
    topology=validate_moc_mesh(()) if topology is None else topology,
    unsupported_source_pairs=unsupported,
    candidate_pair_count=candidate_pair_count,
    supported_pair_count=len(nodes),
    unexamined_source_pair_count=max(
      0,
      candidate_pair_count - len(nodes) - len(unsupported),
    ),
    minimum_forward_margin_m=min(margins, default=None),
    maximum_geometry_residual_m=max(geometry_residuals, default=None),
    maximum_invariant_residual=max(invariant_residuals, default=None),
    maximum_relative_total_pressure_residual=max(pressure_residuals, default=None),
    position_tolerance_m=position_tolerance_m,
    invariant_tolerance=invariant_tolerance,
    pressure_tolerance=pressure_tolerance,
    message=message,
  )
####


def assemble_euler_ambient_attachment_patch(
  shock_boundary: MocEulerShockBoundaryCurveResult,
  ambient_march: MocEulerAmbientBoundaryMarchResult,
  *,
  position_tolerance_m: float = 1.0e-10,
  invariant_tolerance: float = 1.0e-10,
  pressure_tolerance: float = 1.0e-8,
) -> MocEulerAmbientAttachmentPatchResult:
  """Assemble the ragged local field at the first supported attachment wedge."""

  try:
    position_tolerance = float(position_tolerance_m)
    invariant_tolerance_value = float(invariant_tolerance)
    pressure_tolerance_value = float(pressure_tolerance)
  except (TypeError, ValueError):
    position_tolerance = 1.0e-10
    invariant_tolerance_value = 1.0e-10
    pressure_tolerance_value = 1.0e-8
    return _failure(
      MocEulerAmbientAttachmentPatchStatus.INVALID_INPUT,
      shock=shock_boundary if isinstance(shock_boundary, MocEulerShockBoundaryCurveResult) else None,
      march=ambient_march if isinstance(ambient_march, MocEulerAmbientBoundaryMarchResult) else None,
      wedge=None,
      candidate_pair_count=0,
      position_tolerance_m=position_tolerance,
      invariant_tolerance=invariant_tolerance_value,
      pressure_tolerance=pressure_tolerance_value,
      message='attachment patch tolerances must be numeric',
    )
  ####
  if any(
    not isfinite(value) or value <= 0.0
    for value in (position_tolerance, invariant_tolerance_value, pressure_tolerance_value)
  ):
    raise ValueError('attachment patch tolerances must be finite and positive')
  ####

  shock = shock_boundary if isinstance(shock_boundary, MocEulerShockBoundaryCurveResult) else None
  march = ambient_march if isinstance(ambient_march, MocEulerAmbientBoundaryMarchResult) else None
  samples = () if march is None else tuple(march.boundary_samples)
  sample_count = 0 if shock is None else len(shock.shock_points_m)
  candidate_pair_count = sample_count * (sample_count - 1) // 2
  common = {
    'shock': shock,
    'march': march,
    'wedge': None,
    'candidate_pair_count': candidate_pair_count,
    'position_tolerance_m': position_tolerance,
    'invariant_tolerance': invariant_tolerance_value,
    'pressure_tolerance': pressure_tolerance_value,
  }
  if shock is None or not shock.converged or not shock.local_euler_verified:
    return _failure(
      MocEulerAmbientAttachmentPatchStatus.SOURCE_BOUNDARIES_REQUIRED,
      **common,
      message='a locally Euler-verified shock boundary is required',
    )
  ####
  if march is None or not march.converged or len(samples) != sample_count:
    return _failure(
      MocEulerAmbientAttachmentPatchStatus.SOURCE_BOUNDARIES_REQUIRED,
      **common,
      message='a converged ambient march aligned with the shock samples is required',
    )
  ####
  if sample_count < 3:
    return _failure(
      MocEulerAmbientAttachmentPatchStatus.INVALID_INPUT,
      **common,
      message='attachment patch requires at least three aligned source samples',
    )
  ####

  wedge = solve_euler_ambient_attachment_wedge(
    shock,
    march,
    position_tolerance_m=position_tolerance,
    invariant_tolerance=invariant_tolerance_value,
    pressure_tolerance=pressure_tolerance_value,
  )
  common['wedge'] = wedge
  if wedge.status is MocEulerAmbientAttachmentWedgeStatus.ENTROPY_LINEAGE_FAILURE:
    return _failure(
      MocEulerAmbientAttachmentPatchStatus.ENTROPY_LINEAGE_FAILURE,
      **common,
      message='the first forward attachment pair has incompatible total pressure',
    )
  ####
  if not wedge.converged:
    return _failure(
      MocEulerAmbientAttachmentPatchStatus.FIRST_WEDGE_REQUIRED,
      **common,
      message=f'the first forward attachment wedge failed: {wedge.message}',
    )
  ####

  nodes_by_pair: dict[tuple[int, int], MocCharacteristicNode] = {}
  unsupported: list[tuple[int, int]] = []
  margins: list[float] = []
  geometry_residuals: list[float] = []
  invariant_residuals: list[float] = []
  pressure_residuals: list[float] = []
  for plus_index in range(1, sample_count):
    plus_state = shock.downstream_states[plus_index]
    plus_pressure = shock.downstream_total_pressure_Pa[plus_index]
    for minus_index in range(1, plus_index + 1):
      minus_sample = samples[minus_index]
      pressure_residual = abs(plus_pressure - minus_sample.total_pressure_Pa) / max(
        abs(plus_pressure), abs(minus_sample.total_pressure_Pa)
      )
      pressure_residuals.append(pressure_residual)
      if pressure_residual > pressure_tolerance_value:
        return _failure(
          MocEulerAmbientAttachmentPatchStatus.ENTROPY_LINEAGE_FAILURE,
          **common,
          unsupported=tuple(unsupported),
          margins=tuple(margins),
          geometry_residuals=tuple(geometry_residuals),
          invariant_residuals=tuple(invariant_residuals),
          pressure_residuals=tuple(pressure_residuals),
          nodes=tuple(nodes_by_pair[key] for key in sorted(nodes_by_pair)),
          message=(
            f'source pair ({plus_index}, {minus_index}) has incompatible '
            'total-pressure lineage'
          ),
        )
      ####

      point_result = interior_characteristic_point(
        plus_state,
        minus_sample.state,
        position_tolerance_m=position_tolerance,
        invariant_tolerance=invariant_tolerance_value,
      )
      if not point_result.converged or point_result.point_m is None or point_result.state is None:
        unsupported.append((plus_index, minus_index))
        continue
      ####
      point = point_result.point_m
      margin = point[0] - max(plus_state.x_m, minus_sample.state.x_m)
      margins.append(margin)
      if plus_index == minus_index:
        point = minus_sample.point_m
        state = minus_sample.state
        geometry_residual = hypot(
          point[0] - minus_sample.point_m[0],
          point[1] - minus_sample.point_m[1],
        )
      else:
        low_y = min(plus_state.y_m, minus_sample.state.y_m)
        high_y = max(plus_state.y_m, minus_sample.state.y_m)
        vertical_residual = max(low_y - point[1], point[1] - high_y, 0.0)
        geometry_residual = max(vertical_residual, 0.0 if margin > position_tolerance else position_tolerance - margin)
        state = point_result.state
      ####
      geometry_residuals.append(geometry_residual)
      invariant_residual = max(
        abs(state.k_plus - plus_state.k_plus),
        abs(state.k_minus - minus_sample.state.k_minus),
        abs(state.gamma - plus_state.gamma),
      )
      invariant_residuals.append(invariant_residual)
      if (
        geometry_residual > position_tolerance
        or invariant_residual > invariant_tolerance_value
      ):
        unsupported.append((plus_index, minus_index))
        continue
      ####
      nodes_by_pair[(plus_index, minus_index)] = MocCharacteristicNode(
        centerline_index=plus_index,
        boundary_index=minus_index,
        point_m=(float(point[0]), float(point[1])),
        state=state,
        point_result=point_result,
        total_pressure_Pa=float(plus_pressure),
      )
    ####
  ####

  cells: list[MocCharacteristicCell] = []
  try:
    for plus_index in range(1, sample_count - 1):
      for minus_index in range(1, plus_index):
        pairs = (
          (plus_index, minus_index),
          (plus_index, minus_index + 1),
          (plus_index + 1, minus_index + 1),
          (plus_index + 1, minus_index),
        )
        if all(pair in nodes_by_pair for pair in pairs):
          cells.append(
            MocCharacteristicCell(
              cell_index=len(cells) + 1,
              cell_kind='euler-ambient-supported-attachment-quad',
              vertices_xr_m=tuple(nodes_by_pair[pair].point_m for pair in pairs),
              centerline_indices=(plus_index, plus_index + 1),
              boundary_indices=(minus_index, minus_index + 1),
            )
          )
        ####
      ####
    ####
  except ValueError as error:
    return _failure(
      MocEulerAmbientAttachmentPatchStatus.CELL_GEOMETRY_FAILURE,
      **common,
      unsupported=tuple(unsupported),
      margins=tuple(margins),
      geometry_residuals=tuple(geometry_residuals),
      invariant_residuals=tuple(invariant_residuals),
      pressure_residuals=tuple(pressure_residuals),
      nodes=tuple(nodes_by_pair[key] for key in sorted(nodes_by_pair)),
      cells=tuple(cells),
      message=f'attachment patch cell geometry failed: {error}',
    )
  ####

  node_tuple = tuple(nodes_by_pair[key] for key in sorted(nodes_by_pair))
  cell_tuple = tuple(cells)
  topology = validate_moc_mesh(cell_tuple, vertex_tolerance_m=position_tolerance)
  if not (
    cell_tuple
    and topology.connected
    and topology.nonmanifold_edge_count == 0
    and topology.boundary_component_count == 1
    and topology.boundary_is_closed_cycle
  ):
    return _failure(
      MocEulerAmbientAttachmentPatchStatus.TOPOLOGY_FAILURE,
      **common,
      unsupported=tuple(unsupported),
      margins=tuple(margins),
      geometry_residuals=tuple(geometry_residuals),
      invariant_residuals=tuple(invariant_residuals),
      pressure_residuals=tuple(pressure_residuals),
      nodes=node_tuple,
      cells=cell_tuple,
      topology=topology,
      message=f'attachment patch is not one connected manifold: {topology.message}',
    )
  ####

  return _failure(
    MocEulerAmbientAttachmentPatchStatus.CONVERGED_OPEN_PATCH,
    **common,
    unsupported=tuple(unsupported),
    margins=tuple(margins),
    geometry_residuals=tuple(geometry_residuals),
    invariant_residuals=tuple(invariant_residuals),
    pressure_residuals=tuple(pressure_residuals),
    nodes=node_tuple,
    cells=cell_tuple,
    topology=topology,
    message=(
      'model-owned shock/ambient characteristic remesh formed a connected '
      'local patch; reflected closure and production cell promotion remain open'
    ),
  )
####
