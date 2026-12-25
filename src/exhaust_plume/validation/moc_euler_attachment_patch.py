"""Fail-closed remesh probe for supported shock/ambient Euler source pairs.

This operator reconstructs a ragged characteristic patch from the exact
shock ``C+`` and ambient ``C-`` sources recorded by the attachment-lattice
audit. It is local research evidence only: an assembled open patch does not
establish reflected-boundary closure, global conservation, or product
eligibility.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite
from typing import Any

from exhaust_plume.models.moc.euler_ambient_field import (
  MocEulerAmbientBoundaryMarchResult,
)
from exhaust_plume.models.moc.euler_shock_boundary import (
  MocEulerShockBoundaryCurveResult,
)
from exhaust_plume.models.moc.primitives import (
  CharacteristicState,
  interior_characteristic_point,
)
from exhaust_plume.models.moc.topology import (
  MocTopologyResult,
  validate_moc_mesh,
)
from exhaust_plume.models.moc.zone import MocCharacteristicCell
from exhaust_plume.validation.moc_euler import _cell_flux_residual
from exhaust_plume.validation.moc_euler_attachment_lattice import (
  MOC_EULER_AMBIENT_ATTACHMENT_LATTICE_AUDIT_OPERATOR_ID,
  MocEulerAmbientAttachmentLatticeAudit,
  MocEulerAmbientAttachmentLatticeAuditStatus,
)

__all__ = (
  'MOC_EULER_AMBIENT_ATTACHMENT_PATCH_OPERATOR_ID',
  'MocEulerAmbientAttachmentPatchStatus',
  'MocEulerAmbientAttachmentPatchNode',
  'MocEulerAmbientAttachmentPatch',
  'build_moc_euler_ambient_attachment_patch',
)

MOC_EULER_AMBIENT_ATTACHMENT_PATCH_OPERATOR_ID = (
  'op.moc.euler-ambient-attachment-patch'
)


class MocEulerAmbientAttachmentPatchStatus(str, Enum):
  """Outcome of reconstructing the supported source-pair cells."""

  CONVERGED_OPEN_PATCH = 'converged_open_euler_attachment_patch'
  INVALID_INPUT = 'invalid_input'
  SOURCE_BOUNDARIES_REQUIRED = 'euler_attachment_source_boundaries_required'
  FIRST_WEDGE_REQUIRED = 'euler_attachment_first_wedge_required'
  ENTROPY_LINEAGE_FAILURE = 'euler_attachment_entropy_lineage_failure'
  SOURCE_PAIR_FAILURE = 'euler_attachment_source_pair_failure'
  CELL_GEOMETRY_FAILURE = 'euler_attachment_cell_geometry_failure'
  TOPOLOGY_FAILURE = 'euler_attachment_patch_topology_failure'
  CELL_EULER_FAILURE = 'euler_attachment_cell_euler_failure'
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientAttachmentPatchNode:
  """One independently reconstructed shock/ambient source intersection."""

  plus_source_index: int
  minus_source_index: int
  point_m: tuple[float, float]
  state: CharacteristicState
  total_pressure_Pa: float
  geometry_residual_m: float
  invariant_residual: float
  relative_total_pressure_residual: float

  def __post_init__(self) -> None:
    for name in ('plus_source_index', 'minus_source_index'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if not isinstance(self.state, CharacteristicState):
      raise TypeError('state must be a CharacteristicState')
    ####
    point = tuple(float(value) for value in self.point_m)
    if len(point) != 2 or not all(isfinite(value) for value in point):
      raise ValueError('point_m must contain two finite coordinates')
    ####
    object.__setattr__(self, 'point_m', point)
    for name in (
      'total_pressure_Pa',
      'geometry_residual_m',
      'invariant_residual',
      'relative_total_pressure_residual',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value < 0.0:
        raise ValueError(f'{name} must be finite and nonnegative')
      ####
      if name == 'total_pressure_Pa' and value == 0.0:
        raise ValueError('total_pressure_Pa must be positive')
      ####
      object.__setattr__(self, name, value)
    ####
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'plus_source_index': self.plus_source_index,
      'minus_source_index': self.minus_source_index,
      'point_m': list(self.point_m),
      'state': {
        'theta_rad': self.state.theta_rad,
        'mach': self.state.mach,
        'gamma': self.state.gamma,
      },
      'total_pressure_Pa': self.total_pressure_Pa,
      'geometry_residual_m': self.geometry_residual_m,
      'invariant_residual': self.invariant_residual,
      'relative_total_pressure_residual': (
        self.relative_total_pressure_residual
      ),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientAttachmentPatch:
  """A ragged, connected local patch with global promotion disabled."""

  status: MocEulerAmbientAttachmentPatchStatus
  lattice_audit: MocEulerAmbientAttachmentLatticeAudit | None
  nodes: tuple[MocEulerAmbientAttachmentPatchNode, ...]
  cells: tuple[MocCharacteristicCell, ...]
  topology: MocTopologyResult
  unsupported_source_pairs: tuple[tuple[int, int], ...]
  cell_euler_residuals: tuple[float, ...]
  maximum_cell_euler_residual: float | None
  position_tolerance_m: float
  invariant_tolerance: float
  pressure_tolerance: float
  cell_residual_tolerance: float
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocEulerAmbientAttachmentPatchStatus):
      raise TypeError('status must be a MocEulerAmbientAttachmentPatchStatus')
    ####
    if self.lattice_audit is not None and not isinstance(
      self.lattice_audit,
      MocEulerAmbientAttachmentLatticeAudit,
    ):
      raise TypeError(
        'lattice_audit must be a MocEulerAmbientAttachmentLatticeAudit or None'
      )
    ####
    nodes = tuple(self.nodes)
    cells = tuple(self.cells)
    residuals = tuple(float(value) for value in self.cell_euler_residuals)
    unsupported = tuple(tuple(pair) for pair in self.unsupported_source_pairs)
    if any(not isinstance(node, MocEulerAmbientAttachmentPatchNode) for node in nodes):
      raise TypeError('nodes must contain MocEulerAmbientAttachmentPatchNode values')
    ####
    if any(not isinstance(cell, MocCharacteristicCell) for cell in cells):
      raise TypeError('cells must contain MocCharacteristicCell values')
    ####
    if not isinstance(self.topology, MocTopologyResult):
      raise TypeError('topology must be a MocTopologyResult')
    ####
    if any(
      len(pair) != 2
      or any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in pair)
      for pair in unsupported
    ):
      raise ValueError('unsupported_source_pairs must contain source-index pairs')
    ####
    if any(not isfinite(value) or value < 0.0 for value in residuals):
      raise ValueError('cell_euler_residuals must be finite and nonnegative')
    ####
    object.__setattr__(self, 'nodes', nodes)
    object.__setattr__(self, 'cells', cells)
    object.__setattr__(self, 'cell_euler_residuals', residuals)
    object.__setattr__(self, 'unsupported_source_pairs', unsupported)
    expected_maximum = max(residuals, default=None)
    if self.maximum_cell_euler_residual is not None:
      maximum = float(self.maximum_cell_euler_residual)
      if not isfinite(maximum) or maximum < 0.0:
        raise ValueError('maximum_cell_euler_residual must be finite and nonnegative')
      ####
      object.__setattr__(self, 'maximum_cell_euler_residual', maximum)
    ####
    if self.maximum_cell_euler_residual != expected_maximum:
      raise ValueError('maximum_cell_euler_residual must match cell_euler_residuals')
    ####
    for name in (
      'position_tolerance_m',
      'invariant_tolerance',
      'pressure_tolerance',
      'cell_residual_tolerance',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    """Whether the local source-supported mesh and its audits passed."""

    return bool(
      self.status is MocEulerAmbientAttachmentPatchStatus.CONVERGED_OPEN_PATCH
      and self.cells
      and self.topology.connected
      and self.topology.nonmanifold_edge_count == 0
      and self.topology.boundary_component_count == 1
      and self.topology.boundary_is_closed_cycle
      and len(self.cell_euler_residuals) == len(self.cells)
      and self.maximum_cell_euler_residual is not None
      and self.maximum_cell_euler_residual <= self.cell_residual_tolerance
      and all(
        node.geometry_residual_m <= self.position_tolerance_m
        and node.invariant_residual <= self.invariant_tolerance
        and node.relative_total_pressure_residual <= self.pressure_tolerance
        for node in self.nodes
      )
    )
  ####

  @property
  def physical_closure_verified(self) -> bool:
    """A local patch never establishes global physical closure."""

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

  def as_report(self) -> dict[str, Any]:
    audit = self.lattice_audit
    return {
      'operator_id': MOC_EULER_AMBIENT_ATTACHMENT_PATCH_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'source_lattice_operator_id': (
        None
        if audit is None
        else MOC_EULER_AMBIENT_ATTACHMENT_LATTICE_AUDIT_OPERATOR_ID
      ),
      'source_sample_count': 0 if audit is None else audit.source_sample_count,
      'candidate_pair_count': (
        0 if audit is None else audit.candidate_pair_count
      ),
      'supported_pair_count': (
        0 if audit is None else audit.supported_pair_count
      ),
      'unsupported_source_pairs': [
        list(pair) for pair in self.unsupported_source_pairs
      ],
      'supported_minus_source_frontier': (
        []
        if audit is None
        else [
          {
            'plus_source_index': plus_index,
            'minimum_supported_minus_source_index': minus_index,
          }
          for plus_index, minus_index in audit.supported_minus_source_frontier
        ]
      ),
      'node_count': len(self.nodes),
      'cell_count': len(self.cells),
      'nodes': [node.as_report() for node in self.nodes],
      'cells': [
        {
          'cell_index': cell.cell_index,
          'cell_kind': cell.cell_kind,
          'centerline_indices': list(cell.centerline_indices),
          'boundary_indices': list(cell.boundary_indices),
          'vertices_xr_m': [list(point) for point in cell.vertices_xr_m],
        }
        for cell in self.cells
      ],
      'topology': {
        'status': self.topology.status.value,
        'connected': self.topology.connected,
        'boundary_edge_count': self.topology.boundary_edge_count,
        'boundary_component_count': self.topology.boundary_component_count,
        'boundary_is_closed_cycle': self.topology.boundary_is_closed_cycle,
        'nonmanifold_edge_count': self.topology.nonmanifold_edge_count,
      },
      'maximum_cell_euler_residual': self.maximum_cell_euler_residual,
      'cell_euler_residuals': list(self.cell_euler_residuals),
      'cell_euler_residual_tolerance': self.cell_residual_tolerance,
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


def _empty_patch(
  status: MocEulerAmbientAttachmentPatchStatus,
  *,
  audit: MocEulerAmbientAttachmentLatticeAudit | None = None,
  position_tolerance_m: float = 1.0e-10,
  invariant_tolerance: float = 1.0e-10,
  pressure_tolerance: float = 1.0e-8,
  cell_residual_tolerance: float = 1.0e-8,
  nodes: tuple[MocEulerAmbientAttachmentPatchNode, ...] = (),
  cells: tuple[MocCharacteristicCell, ...] = (),
  unsupported_pairs: tuple[tuple[int, int], ...] = (),
  cell_residuals: tuple[float, ...] = (),
  topology: MocTopologyResult | None = None,
  message: str,
) -> MocEulerAmbientAttachmentPatch:
  return MocEulerAmbientAttachmentPatch(
    status=status,
    lattice_audit=audit,
    nodes=nodes,
    cells=cells,
    topology=validate_moc_mesh(cells) if topology is None else topology,
    unsupported_source_pairs=unsupported_pairs,
    cell_euler_residuals=cell_residuals,
    maximum_cell_euler_residual=max(cell_residuals, default=None),
    position_tolerance_m=position_tolerance_m,
    invariant_tolerance=invariant_tolerance,
    pressure_tolerance=pressure_tolerance,
    cell_residual_tolerance=cell_residual_tolerance,
    message=message,
  )
####


def build_moc_euler_ambient_attachment_patch(
  audit: MocEulerAmbientAttachmentLatticeAudit,
  *,
  position_tolerance_m: float = 1.0e-10,
  invariant_tolerance: float = 1.0e-10,
  pressure_tolerance: float = 1.0e-8,
  cell_residual_tolerance: float = 1.0e-8,
) -> MocEulerAmbientAttachmentPatch:
  """Recompute supported nodes and assemble their ragged quadrilateral patch.

  Only pairs admitted by the exact attachment-lattice audit are used. Missing
  geometric pairs remain holes in the source lattice and are never filled by
  extrapolation. The patch is accepted only when its shared-edge topology is
  one connected boundary cycle and every independently re-evaluated cell
  Euler residual is within tolerance. Success still reports an open,
  non-promotable physical source.
  """

  defaults = {
    'position_tolerance_m': 1.0e-10,
    'invariant_tolerance': 1.0e-10,
    'pressure_tolerance': 1.0e-8,
    'cell_residual_tolerance': 1.0e-8,
  }
  if not isinstance(audit, MocEulerAmbientAttachmentLatticeAudit):
    return _empty_patch(
      MocEulerAmbientAttachmentPatchStatus.INVALID_INPUT,
      **defaults,
      message='audit must be a MocEulerAmbientAttachmentLatticeAudit',
    )
  ####
  try:
    position_tolerance = float(position_tolerance_m)
    invariant_tolerance_value = float(invariant_tolerance)
    pressure_tolerance_value = float(pressure_tolerance)
    cell_tolerance = float(cell_residual_tolerance)
  except (TypeError, ValueError):
    return _empty_patch(
      MocEulerAmbientAttachmentPatchStatus.INVALID_INPUT,
      audit=audit,
      **defaults,
      message='patch tolerances must be numeric',
    )
  ####
  if any(
    not isfinite(value) or value <= 0.0
    for value in (
      position_tolerance,
      invariant_tolerance_value,
      pressure_tolerance_value,
      cell_tolerance,
    )
  ):
    raise ValueError('patch tolerances must be finite and positive')
  ####

  tolerances = {
    'position_tolerance_m': position_tolerance,
    'invariant_tolerance': invariant_tolerance_value,
    'pressure_tolerance': pressure_tolerance_value,
    'cell_residual_tolerance': cell_tolerance,
  }
  shock = audit.shock_boundary
  march = audit.ambient_march
  if not (
    isinstance(shock, MocEulerShockBoundaryCurveResult)
    and isinstance(march, MocEulerAmbientBoundaryMarchResult)
    and shock.converged
    and shock.local_euler_verified
    and march.converged
  ):
    return _empty_patch(
      MocEulerAmbientAttachmentPatchStatus.SOURCE_BOUNDARIES_REQUIRED,
      audit=audit,
      **tolerances,
      message='a locally Euler-verified shock and converged ambient march are required',
    )
  ####
  if audit.status is MocEulerAmbientAttachmentLatticeAuditStatus.ENTROPY_LINEAGE_FAILURE:
    return _empty_patch(
      MocEulerAmbientAttachmentPatchStatus.ENTROPY_LINEAGE_FAILURE,
      audit=audit,
      **tolerances,
      message='the first forward source pair has incompatible total-pressure lineage',
    )
  ####
  if audit.attachment_wedge is None or not audit.attachment_wedge.converged:
    return _empty_patch(
      MocEulerAmbientAttachmentPatchStatus.FIRST_WEDGE_REQUIRED,
      audit=audit,
      **tolerances,
      message='the first forward attachment wedge must pass before remeshing',
    )
  ####
  if len(audit.pair_audits) != audit.candidate_pair_count:
    return _empty_patch(
      MocEulerAmbientAttachmentPatchStatus.SOURCE_PAIR_FAILURE,
      audit=audit,
      **tolerances,
      message='the source-pair audit is incomplete',
    )
  ####
  if audit.entropy_compatible_pair_count != audit.candidate_pair_count:
    return _empty_patch(
      MocEulerAmbientAttachmentPatchStatus.ENTROPY_LINEAGE_FAILURE,
      audit=audit,
      **tolerances,
      message='one or more candidate source pairs have incompatible total pressure',
    )
  ####
  if audit.status not in (
    MocEulerAmbientAttachmentLatticeAuditStatus.VERIFIED,
    MocEulerAmbientAttachmentLatticeAuditStatus.CHARACTERISTIC_SUPPORT_FAILURE,
  ):
    return _empty_patch(
      MocEulerAmbientAttachmentPatchStatus.SOURCE_PAIR_FAILURE,
      audit=audit,
      **tolerances,
      message=f'attachment-lattice status is not admissible: {audit.status.value}',
    )
  ####

  samples = tuple(march.boundary_samples)
  nodes: dict[tuple[int, int], MocEulerAmbientAttachmentPatchNode] = {}
  unsupported = tuple(
    (pair.plus_source_index, pair.minus_source_index)
    for pair in audit.pair_audits
    if not pair.geometry_supported
  )
  for pair in audit.pair_audits:
    if not pair.geometry_supported:
      continue
    ####
    plus_index = pair.plus_source_index
    minus_index = pair.minus_source_index
    try:
      plus_state = shock.downstream_states[plus_index]
      plus_pressure = shock.downstream_total_pressure_Pa[plus_index]
      minus_sample = samples[minus_index]
    except IndexError:
      return _empty_patch(
        MocEulerAmbientAttachmentPatchStatus.SOURCE_PAIR_FAILURE,
        audit=audit,
        **tolerances,
        unsupported_pairs=unsupported,
        nodes=tuple(nodes.values()),
        message=f'source pair {(plus_index, minus_index)} is outside its boundary arrays',
      )
    ####

    point_result = interior_characteristic_point(
      plus_state,
      minus_sample.state,
      position_tolerance_m=position_tolerance,
      invariant_tolerance=invariant_tolerance_value,
    )
    if not point_result.converged or point_result.point_m is None:
      return _empty_patch(
        MocEulerAmbientAttachmentPatchStatus.SOURCE_PAIR_FAILURE,
        audit=audit,
        **tolerances,
        unsupported_pairs=unsupported,
        nodes=tuple(nodes.values()),
        message=(
          f'supported source pair {(plus_index, minus_index)} failed '
          f'independent intersection: {point_result.message}'
        ),
      )
    ####

    if plus_index == minus_index:
      point = minus_sample.point_m
      state = minus_sample.state
    else:
      point = point_result.point_m
      if point_result.state is None:
        return _empty_patch(
          MocEulerAmbientAttachmentPatchStatus.SOURCE_PAIR_FAILURE,
          audit=audit,
          **tolerances,
          unsupported_pairs=unsupported,
          nodes=tuple(nodes.values()),
          message=f'supported source pair {(plus_index, minus_index)} has no state',
        )
      ####
      state = point_result.state
    ####

    geometry_residual = max(
      hypot(point[0] - pair.point_m[0], point[1] - pair.point_m[1])
      if pair.point_m is not None
      else float('inf'),
      hypot(state.x_m - point[0], state.y_m - point[1]),
    )
    if plus_index == minus_index:
      geometry_residual = max(
        geometry_residual,
        hypot(
          point[0] - minus_sample.point_m[0],
          point[1] - minus_sample.point_m[1],
        ),
      )
    else:
      forward_margin = point[0] - max(plus_state.x_m, minus_sample.state.x_m)
      minimum_y = min(plus_state.y_m, minus_sample.state.y_m)
      maximum_y = max(plus_state.y_m, minus_sample.state.y_m)
      vertical_residual = max(
        minimum_y - point[1],
        point[1] - maximum_y,
        0.0,
      )
      geometry_residual = max(geometry_residual, vertical_residual)
      if forward_margin <= position_tolerance:
        geometry_residual = max(geometry_residual, position_tolerance - forward_margin)
      ####
    ####
    invariant_residual = max(
      abs(state.k_plus - plus_state.k_plus),
      abs(state.k_minus - minus_sample.state.k_minus),
      abs(state.gamma - plus_state.gamma),
    )
    relative_pressure_residual = abs(
      plus_pressure - minus_sample.total_pressure_Pa
    ) / max(abs(plus_pressure), abs(minus_sample.total_pressure_Pa))
    if (
      geometry_residual > position_tolerance
      or invariant_residual > invariant_tolerance_value
      or relative_pressure_residual > pressure_tolerance_value
    ):
      return _empty_patch(
        MocEulerAmbientAttachmentPatchStatus.SOURCE_PAIR_FAILURE,
        audit=audit,
        **tolerances,
        unsupported_pairs=unsupported,
        nodes=tuple(nodes.values()),
        message=(
          f'supported source pair {(plus_index, minus_index)} failed '
          'independent geometry, invariant, or pressure checks'
        ),
      )
    ####
    nodes[(plus_index, minus_index)] = MocEulerAmbientAttachmentPatchNode(
      plus_source_index=plus_index,
      minus_source_index=minus_index,
      point_m=(float(point[0]), float(point[1])),
      state=state,
      total_pressure_Pa=float(plus_pressure),
      geometry_residual_m=geometry_residual,
      invariant_residual=invariant_residual,
      relative_total_pressure_residual=relative_pressure_residual,
    )
  ####

  cells: list[MocCharacteristicCell] = []
  try:
    for plus_index in range(1, audit.source_sample_count - 1):
      for minus_index in range(1, plus_index):
        source_pairs = (
          (plus_index, minus_index),
          (plus_index, minus_index + 1),
          (plus_index + 1, minus_index + 1),
          (plus_index + 1, minus_index),
        )
        if not all(source_pair in nodes for source_pair in source_pairs):
          continue
        ####
        cells.append(
          MocCharacteristicCell(
            cell_index=len(cells) + 1,
            cell_kind='euler-ambient-supported-attachment-quad',
            vertices_xr_m=tuple(nodes[key].point_m for key in source_pairs),
            centerline_indices=(plus_index, plus_index + 1),
            boundary_indices=(minus_index, minus_index + 1),
          )
        )
      ####
    ####
  except ValueError as error:
    return _empty_patch(
      MocEulerAmbientAttachmentPatchStatus.CELL_GEOMETRY_FAILURE,
      audit=audit,
      **tolerances,
      unsupported_pairs=unsupported,
      nodes=tuple(nodes.values()),
      cells=tuple(cells),
      message=f'supported source-pair cell geometry failed: {error}',
    )
  ####

  cell_tuple = tuple(cells)
  node_tuple = tuple(nodes[key] for key in sorted(nodes))
  topology = validate_moc_mesh(
    cell_tuple,
    vertex_tolerance_m=position_tolerance,
  )
  if not (
    cell_tuple
    and topology.connected
    and topology.nonmanifold_edge_count == 0
    and topology.boundary_component_count == 1
    and topology.boundary_is_closed_cycle
  ):
    return _empty_patch(
      MocEulerAmbientAttachmentPatchStatus.TOPOLOGY_FAILURE,
      audit=audit,
      **tolerances,
      unsupported_pairs=unsupported,
      nodes=node_tuple,
      cells=cell_tuple,
      topology=topology,
      message=f'supported source-pair cells do not form one patch: {topology.message}',
    )
  ####

  residuals: list[float] = []
  for cell in cell_tuple:
    plus_index, next_plus_index = cell.centerline_indices
    minus_index, next_minus_index = cell.boundary_indices
    source_pairs = (
      (plus_index, minus_index),
      (plus_index, next_minus_index),
      (next_plus_index, next_minus_index),
      (next_plus_index, minus_index),
    )
    cell_nodes = tuple(nodes[key] for key in source_pairs)
    try:
      residual = _cell_flux_residual(
        cell.vertices_xr_m,
        tuple(node.state for node in cell_nodes),
        tuple(node.total_pressure_Pa for node in cell_nodes),
      )
    except (ArithmeticError, TypeError, ValueError):
      return _empty_patch(
        MocEulerAmbientAttachmentPatchStatus.CELL_EULER_FAILURE,
        audit=audit,
        **tolerances,
        unsupported_pairs=unsupported,
        nodes=node_tuple,
        cells=cell_tuple,
        message=f'cell {cell.cell_index} Euler flux residual could not be evaluated',
      )
    ####
    if not isfinite(residual):
      return _empty_patch(
        MocEulerAmbientAttachmentPatchStatus.CELL_EULER_FAILURE,
        audit=audit,
        **tolerances,
        unsupported_pairs=unsupported,
        nodes=node_tuple,
        cells=cell_tuple,
        cell_residuals=tuple(residuals),
        message=f'cell {cell.cell_index} Euler flux residual is non-finite',
      )
    ####
    residuals.append(residual)
  ####

  residual_tuple = tuple(residuals)
  maximum_residual = max(residual_tuple, default=float('inf'))
  if maximum_residual > cell_tolerance:
    return _empty_patch(
      MocEulerAmbientAttachmentPatchStatus.CELL_EULER_FAILURE,
      audit=audit,
      **tolerances,
      unsupported_pairs=unsupported,
      nodes=node_tuple,
      cells=cell_tuple,
      cell_residuals=residual_tuple,
      message=(
        'one or more supported attachment cells exceed the declared Euler '
        f'flux tolerance ({maximum_residual} > {cell_tolerance})'
      ),
    )
  ####
  return MocEulerAmbientAttachmentPatch(
    status=MocEulerAmbientAttachmentPatchStatus.CONVERGED_OPEN_PATCH,
    lattice_audit=audit,
    nodes=node_tuple,
    cells=cell_tuple,
    topology=topology,
    unsupported_source_pairs=unsupported,
    cell_euler_residuals=residual_tuple,
    maximum_cell_euler_residual=maximum_residual,
    position_tolerance_m=position_tolerance,
    invariant_tolerance=invariant_tolerance_value,
    pressure_tolerance=pressure_tolerance_value,
    cell_residual_tolerance=cell_tolerance,
    message=(
      'supported shock/ambient source pairs form a connected local patch; '
      'reflected closure and physical-source promotion remain open'
    ),
  )
####
