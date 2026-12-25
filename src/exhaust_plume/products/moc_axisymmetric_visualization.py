"""Renderer-neutral views for the open axisymmetric rotational MOC field.

The view keeps the solver's meridional x-radius coordinates and exact node
states. It does not revolve the section into a 3-D volume, reflect values
through the symmetry axis, or infer cell-center states or physical closure.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
import hashlib
import html
import json
from math import isfinite
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping, cast

from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.models.moc.axisymmetric_rotational_characteristics import (
  MocAxisymmetricRotationalFieldResult,
)

__all__ = (
  'MOC_AXISYMMETRIC_VISUALIZATION_SCHEMA',
  'MOC_AXISYMMETRIC_GALLERY_SCHEMA',
  'MocAxisymmetricVisualFront',
  'MocAxisymmetricVisualCell',
  'MocAxisymmetricVisualNode',
  'MocAxisymmetricFieldVisualization',
  'MocAxisymmetricGalleryArtifact',
  'MocAxisymmetricGalleryManifest',
  'visualize_axisymmetric_rotational_field',
  'render_axisymmetric_rotational_field_gallery',
)

MOC_AXISYMMETRIC_VISUALIZATION_SCHEMA = 'plume.visual.axisymmetric-rotational-moc@1'
MOC_AXISYMMETRIC_GALLERY_SCHEMA = 'plume.visual.axisymmetric-rotational-moc-gallery@1'

Vector2 = tuple[float, float]


def _finite(name: str, value: object) -> float:
  if isinstance(value, bool):
    raise ValueError(f'{name} must be finite numeric data')
  ####
  number = float(cast(Any, value))
  if not isfinite(number):
    raise ValueError(f'{name} must be finite numeric data')
  ####
  return number
####


def _point(value: object) -> Vector2:
  try:
    coordinates = tuple(value)  # type: ignore[arg-type]
  except TypeError as error:
    raise ValueError('axisymmetric visual points must have two coordinates') from error
  ####
  if len(coordinates) != 2:
    raise ValueError('axisymmetric visual points must have two coordinates')
  ####
  return (
    _finite('point x', coordinates[0]),
    _finite('point radius', coordinates[1]),
  )
####


def _valid_sha256(value: str) -> bool:
  return len(value) == 64 and all(character in '0123456789abcdef' for character in value)
####


def _freeze_json(value: Any) -> Any:
  if isinstance(value, Mapping):
    return MappingProxyType({str(key): _freeze_json(item) for key, item in value.items()})
  ####
  if isinstance(value, (list, tuple)):
    return tuple(_freeze_json(item) for item in value)
  ####
  return value
####


def _thaw_json(value: Any) -> Any:
  if isinstance(value, Mapping):
    return {str(key): _thaw_json(item) for key, item in value.items()}
  ####
  if isinstance(value, tuple):
    return [_thaw_json(item) for item in value]
  ####
  return value
####


def _state_payload(state: Any) -> dict[str, object]:
  return {
    'x_m': state.x_m,
    'radius_m': state.radius_m,
    'theta_rad': state.theta_rad,
    'mach': state.mach,
    'entropy_over_R': state.entropy_over_R,
    'gamma': state.gamma,
    'total_temperature_K': state.total_temperature_K,
    'specific_gas_constant_JpkgK': state.specific_gas_constant_JpkgK,
    'entropy_reference_pressure_Pa': state.entropy_reference_pressure_Pa,
    'entropy_reference_temperature_K': state.entropy_reference_temperature_K,
    'static_pressure_Pa': state.static_pressure_Pa,
    'static_temperature_K': state.static_temperature_K,
    'density_kgpm3': state.density_kgpm3,
    'speed_mps': state.speed_mps,
    'axial_velocity_mps': state.axial_velocity_mps,
    'radial_velocity_mps': state.radial_velocity_mps,
    'total_pressure_Pa': state.total_pressure_Pa,
  }
####


def _source_payload(result: MocAxisymmetricRotationalFieldResult) -> dict[str, object]:
  return {
    'report': result.as_report(),
    'centerline_state': (
      None
      if result.centerline_state is None
      else {
        'x_m': result.centerline_state.x_m,
        'mach': result.centerline_state.mach,
        'entropy_over_R': result.centerline_state.entropy_over_R,
        'gamma': result.centerline_state.gamma,
        'static_pressure_Pa': result.centerline_state.static_pressure_Pa,
        'static_temperature_K': result.centerline_state.static_temperature_K,
        'total_temperature_K': result.centerline_state.total_temperature_K,
        'specific_gas_constant_JpkgK': result.centerline_state.specific_gas_constant_JpkgK,
      }
    ),
    'initial_front': [_state_payload(state) for state in result.initial_front],
    'fronts': [
      [_state_payload(state) for state in front]
      for front in result.fronts
    ],
    'nodes': [
      {
        'layer_index': node.layer_index,
        'interval_index': node.interval_index,
        'inner_source': _state_payload(node.inner_source),
        'outer_source': _state_payload(node.outer_source),
        'point': list(node.point_m),
        'state': _state_payload(node.state),
        'point_result': {
          'status': node.point_result.status.value,
          'entropy_gradient_plus_over_R_per_m': node.point_result.entropy_gradient_plus_over_R_per_m,
          'entropy_gradient_minus_over_R_per_m': node.point_result.entropy_gradient_minus_over_R_per_m,
          'entropy_gradient_mismatch_over_R_per_m': node.point_result.entropy_gradient_mismatch_over_R_per_m,
          'compatibility_residual_plus': node.point_result.compatibility_residual_plus,
          'compatibility_residual_minus': node.point_result.compatibility_residual_minus,
          'geometry_residual': node.point_result.geometry_residual,
          'intersection_status': node.point_result.intersection_status,
          'geometry_iteration_count': node.point_result.geometry_iteration_count,
          'geometry_update_residual_m': node.point_result.geometry_update_residual_m,
          'state_update_residual': node.point_result.state_update_residual,
          'message': node.point_result.message,
        },
      }
      for node in result.nodes
    ],
    'cells': [
      {
        'cell_index': cell.cell_index,
        'cell_kind': cell.cell_kind,
        'vertices_xr_m': [list(point) for point in cell.vertices_xr_m],
        'centerline_indices': list(cell.centerline_indices),
        'boundary_indices': list(cell.boundary_indices),
        'geometry_status': cell.geometry_status.value,
      }
      for cell in result.cells
    ],
  }
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricVisualFront:
  """One exact source or marched front in the meridional x-radius plane."""

  front_index: int
  semantic: str
  points_xr_m: tuple[Vector2, ...]

  def __post_init__(self) -> None:
    if isinstance(self.front_index, bool) or not isinstance(self.front_index, int) or self.front_index < 0:
      raise ValueError('front_index must be a nonnegative integer')
    ####
    if not self.semantic:
      raise ValueError('front semantic must not be empty')
    ####
    points = tuple(_point(point) for point in self.points_xr_m)
    if not points:
      raise ValueError('a visual front must retain at least one exact point')
    ####
    object.__setattr__(self, 'points_xr_m', points)
  ####

  def model_dump(self) -> dict[str, object]:
    return {
      'front_index': self.front_index,
      'semantic': self.semantic,
      'points_xr_m': [list(point) for point in self.points_xr_m],
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricVisualCell:
  """Geometry-only cell polygon from the axisymmetric MOC mesh."""

  cell_index: int
  cell_kind: str
  polygon_xr_m: tuple[Vector2, ...]
  boundary_indices: tuple[int, ...]
  geometry_status: str

  def __post_init__(self) -> None:
    if isinstance(self.cell_index, bool) or not isinstance(self.cell_index, int) or self.cell_index < 0:
      raise ValueError('cell_index must be a nonnegative integer')
    ####
    if not self.cell_kind or not self.geometry_status:
      raise ValueError('visual cells require kind and geometry status')
    ####
    polygon = tuple(_point(point) for point in self.polygon_xr_m)
    if len(polygon) not in (3, 4):
      raise ValueError('axisymmetric visual cells require triangular or quadrilateral geometry')
    ####
    boundaries = tuple(self.boundary_indices)
    if any(isinstance(index, bool) or not isinstance(index, int) or index < 0 for index in boundaries):
      raise ValueError('cell boundary indices must be nonnegative integers')
    ####
    object.__setattr__(self, 'polygon_xr_m', polygon)
    object.__setattr__(self, 'boundary_indices', boundaries)
  ####

  def model_dump(self) -> dict[str, object]:
    return {
      'cell_index': self.cell_index,
      'cell_kind': self.cell_kind,
      'polygon_xr_m': [list(point) for point in self.polygon_xr_m],
      'boundary_indices': list(self.boundary_indices),
      'geometry_status': self.geometry_status,
      'cell_values_available': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricVisualNode:
  """Exact axisymmetric solver node, state, and local residuals."""

  node_index: int
  layer_index: int
  interval_index: int
  x_m: float
  radius_m: float
  flow_angle_rad: float
  mach: float
  entropy_over_R: float
  gamma: float
  static_pressure_Pa: float | None
  static_temperature_K: float | None
  density_kgpm3: float | None
  speed_mps: float | None
  axial_velocity_mps: float | None
  radial_velocity_mps: float | None
  entropy_gradient_plus_over_R_per_m: float | None
  entropy_gradient_minus_over_R_per_m: float | None
  entropy_gradient_mismatch_over_R_per_m: float | None
  compatibility_residual_plus: float | None
  compatibility_residual_minus: float | None
  geometry_residual: float | None
  geometry_update_residual_m: float | None
  state_update_residual: float | None

  def __post_init__(self) -> None:
    for name in ('node_index', 'layer_index', 'interval_index'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    for name in ('x_m', 'radius_m', 'flow_angle_rad', 'mach', 'entropy_over_R', 'gamma'):
      object.__setattr__(self, name, _finite(name, getattr(self, name)))
    ####
    if self.radius_m <= 0.0 or self.mach <= 1.0 or self.gamma <= 1.0:
      raise ValueError('axisymmetric visual nodes require radius > 0, M > 1, and gamma > 1')
    ####
    for name in (
      'static_pressure_Pa', 'static_temperature_K', 'density_kgpm3', 'speed_mps',
      'axial_velocity_mps', 'radial_velocity_mps',
      'entropy_gradient_plus_over_R_per_m', 'entropy_gradient_minus_over_R_per_m',
      'entropy_gradient_mismatch_over_R_per_m', 'compatibility_residual_plus',
      'compatibility_residual_minus', 'geometry_residual',
      'geometry_update_residual_m', 'state_update_residual',
    ):
      value = getattr(self, name)
      if value is not None:
        object.__setattr__(self, name, _finite(name, value))
      ####
    ####
  ####

  def model_dump(self) -> dict[str, object]:
    return {
      'node_index': self.node_index,
      'layer_index': self.layer_index,
      'interval_index': self.interval_index,
      'x_m': self.x_m,
      'radius_m': self.radius_m,
      'flow_angle_rad': self.flow_angle_rad,
      'mach': self.mach,
      'entropy_over_R': self.entropy_over_R,
      'gamma': self.gamma,
      'static_pressure_Pa': self.static_pressure_Pa,
      'static_temperature_K': self.static_temperature_K,
      'density_kgpm3': self.density_kgpm3,
      'speed_mps': self.speed_mps,
      'axial_velocity_mps': self.axial_velocity_mps,
      'radial_velocity_mps': self.radial_velocity_mps,
      'entropy_gradient_plus_over_R_per_m': self.entropy_gradient_plus_over_R_per_m,
      'entropy_gradient_minus_over_R_per_m': self.entropy_gradient_minus_over_R_per_m,
      'entropy_gradient_mismatch_over_R_per_m': self.entropy_gradient_mismatch_over_R_per_m,
      'compatibility_residual_plus': self.compatibility_residual_plus,
      'compatibility_residual_minus': self.compatibility_residual_minus,
      'geometry_residual': self.geometry_residual,
      'geometry_update_residual_m': self.geometry_update_residual_m,
      'state_update_residual': self.state_update_residual,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricFieldVisualization:
  """Source-bound meridional view with an explicit research-only ceiling."""

  schema: str
  frame_id: str
  source_result_digest_sha256: str
  source_status: str
  profile_id: str | None
  profile_digest_sha256: str | None
  source_reference: str | None
  source_sha256: str | None
  axis_state: Mapping[str, object] | None
  fronts: tuple[MocAxisymmetricVisualFront, ...]
  nodes: tuple[MocAxisymmetricVisualNode, ...]
  cells: tuple[MocAxisymmetricVisualCell, ...]
  diagnostics: Mapping[str, object]
  source_result: Mapping[str, object]
  model_fidelity: str = 'REFERENCE_NUMERICAL'
  validation_level: str = 'RESEARCH_ONLY'
  geometry_claim: str = 'illustrative'
  physical_closure_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if self.schema != MOC_AXISYMMETRIC_VISUALIZATION_SCHEMA:
      raise ValueError('unsupported axisymmetric visualization schema')
    ####
    if not self.frame_id:
      raise ValueError('frame_id must not be empty')
    ####
    if not _valid_sha256(self.source_result_digest_sha256):
      raise ValueError('source result digest must be SHA-256')
    ####
    if (
      self.model_fidelity != 'REFERENCE_NUMERICAL'
      or self.validation_level != 'RESEARCH_ONLY'
      or self.geometry_claim != 'illustrative'
      or self.physical_closure_verified
      or self.production_claim_allowed
    ):
      raise ValueError('axisymmetric open-field views must remain research-only and non-promotable')
    ####
    fronts = tuple(self.fronts)
    nodes = tuple(self.nodes)
    cells = tuple(self.cells)
    if any(not isinstance(front, MocAxisymmetricVisualFront) for front in fronts):
      raise TypeError('fronts must contain MocAxisymmetricVisualFront values')
    ####
    if any(not isinstance(node, MocAxisymmetricVisualNode) for node in nodes):
      raise TypeError('nodes must contain MocAxisymmetricVisualNode values')
    ####
    if any(not isinstance(cell, MocAxisymmetricVisualCell) for cell in cells):
      raise TypeError('cells must contain MocAxisymmetricVisualCell values')
    ####
    if tuple(node.node_index for node in nodes) != tuple(range(len(nodes))):
      raise ValueError('node indices must be contiguous and match tuple order')
    ####
    if tuple(front.front_index for front in fronts) != tuple(range(len(fronts))):
      raise ValueError('front indices must be contiguous and match tuple order')
    ####
    source = _freeze_json(self.source_result)
    if not isinstance(source, Mapping) or canonical_digest(source) != self.source_result_digest_sha256:
      raise ValueError('source result payload does not match its digest')
    ####
    report = source.get('report')
    if not isinstance(report, Mapping):
      raise ValueError('source result payload must retain its solver report')
    ####
    for field_name, source_name in (
      ('source_status', 'status'),
      ('profile_id', 'profile_id'),
      ('profile_digest_sha256', 'profile_digest_sha256'),
      ('source_reference', 'source_reference'),
      ('source_sha256', 'source_sha256'),
    ):
      if getattr(self, field_name) != report.get(source_name):
        raise ValueError(f'{field_name} does not match the retained source result')
      ####
    ####

    raw_fronts = source.get('fronts')
    if not isinstance(raw_fronts, tuple):
      raise ValueError('source result payload must retain its characteristic fronts')
    ####
    if not raw_fronts:
      raw_initial_front = source.get('initial_front')
      if not isinstance(raw_initial_front, tuple):
        raise ValueError('source result payload must retain its initial front')
      ####
      raw_fronts = (raw_initial_front,) if raw_initial_front else ()
    ####
    if len(raw_fronts) != len(fronts):
      raise ValueError('visual fronts do not match the retained source result')
    ####
    for index, (front, source_front) in enumerate(zip(fronts, raw_fronts, strict=True)):
      if not isinstance(source_front, tuple):
        raise ValueError('source result fronts must be sequences of states')
      ####
      expected_points = tuple(
        (_finite('source front x', state.get('x_m')), _finite('source front radius', state.get('radius_m')))
        for state in source_front
        if isinstance(state, Mapping)
      )
      if len(expected_points) != len(source_front):
        raise ValueError('source front states must retain their coordinates')
      ####
      expected_semantic = (
        'exact nozzle source-profile stations'
        if index == 0
        else 'exact marched characteristic front'
      )
      if front.semantic != expected_semantic or front.points_xr_m != expected_points:
        raise ValueError('visual front does not match the retained source result')
      ####
    ####

    raw_nodes = source.get('nodes')
    if not isinstance(raw_nodes, tuple) or len(raw_nodes) != len(nodes):
      raise ValueError('visual nodes do not match the retained source result')
    ####
    node_fields = (
      ('layer_index', 'layer_index'),
      ('interval_index', 'interval_index'),
    )
    state_fields = (
      ('x_m', 'x_m'),
      ('radius_m', 'radius_m'),
      ('flow_angle_rad', 'theta_rad'),
      ('mach', 'mach'),
      ('entropy_over_R', 'entropy_over_R'),
      ('gamma', 'gamma'),
      ('static_pressure_Pa', 'static_pressure_Pa'),
      ('static_temperature_K', 'static_temperature_K'),
      ('density_kgpm3', 'density_kgpm3'),
      ('speed_mps', 'speed_mps'),
      ('axial_velocity_mps', 'axial_velocity_mps'),
      ('radial_velocity_mps', 'radial_velocity_mps'),
    )
    residual_fields = (
      ('entropy_gradient_plus_over_R_per_m', 'entropy_gradient_plus_over_R_per_m'),
      ('entropy_gradient_minus_over_R_per_m', 'entropy_gradient_minus_over_R_per_m'),
      ('entropy_gradient_mismatch_over_R_per_m', 'entropy_gradient_mismatch_over_R_per_m'),
      ('compatibility_residual_plus', 'compatibility_residual_plus'),
      ('compatibility_residual_minus', 'compatibility_residual_minus'),
      ('geometry_residual', 'geometry_residual'),
      ('geometry_update_residual_m', 'geometry_update_residual_m'),
      ('state_update_residual', 'state_update_residual'),
    )
    for index, (node, source_node) in enumerate(zip(nodes, raw_nodes, strict=True)):
      if not isinstance(source_node, Mapping):
        raise ValueError('source result nodes must retain their solver records')
      ####
      state = source_node.get('state')
      point_result = source_node.get('point_result')
      if not isinstance(state, Mapping) or not isinstance(point_result, Mapping):
        raise ValueError('source result nodes must retain state and residual records')
      ####
      expected: dict[str, object] = {'node_index': index}
      expected.update({name: source_node.get(source_name) for name, source_name in node_fields})
      expected.update({name: state.get(source_name) for name, source_name in state_fields})
      expected.update({name: point_result.get(source_name) for name, source_name in residual_fields})
      if node.model_dump() != expected:
        raise ValueError('visual node does not match the retained source result')
      ####
    ####

    raw_cells = source.get('cells')
    if not isinstance(raw_cells, tuple) or len(raw_cells) != len(cells):
      raise ValueError('visual cells do not match the retained source result')
    ####
    for cell, source_cell in zip(cells, raw_cells, strict=True):
      if not isinstance(source_cell, Mapping):
        raise ValueError('source result cells must retain their solver records')
      ####
      expected = {
        'cell_index': source_cell.get('cell_index'),
        'cell_kind': source_cell.get('cell_kind'),
        'polygon_xr_m': _thaw_json(source_cell.get('vertices_xr_m')),
        'boundary_indices': _thaw_json(source_cell.get('boundary_indices')),
        'geometry_status': source_cell.get('geometry_status'),
        'cell_values_available': False,
      }
      if cell.model_dump() != expected:
        raise ValueError('visual cell does not match the retained source result')
      ####
    ####

    expected_axis = source.get('centerline_state')
    if _thaw_json(self.axis_state) != _thaw_json(expected_axis):
      raise ValueError('axis boundary state does not match the retained source result')
    ####
    diagnostics = _freeze_json(self.diagnostics)
    canonical_digest(diagnostics)
    if not isinstance(diagnostics, Mapping):
      raise ValueError('visual diagnostics must be a mapping')
    ####
    if (
      diagnostics.get('node_count') != len(nodes)
      or diagnostics.get('cell_count') != len(cells)
      or diagnostics.get('front_count') != len(fronts)
      or diagnostics.get('physical_closure_verified') is not False
      or diagnostics.get('production_claim_allowed') is not False
    ):
      raise ValueError('visual diagnostics do not match the source-bound view')
    ####
    axis = None if self.axis_state is None else _freeze_json(self.axis_state)
    object.__setattr__(self, 'fronts', fronts)
    object.__setattr__(self, 'nodes', nodes)
    object.__setattr__(self, 'cells', cells)
    object.__setattr__(self, 'source_result', source)
    object.__setattr__(self, 'diagnostics', diagnostics)
    object.__setattr__(self, 'axis_state', axis)
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'schema': self.schema,
      'frame_id': self.frame_id,
      'source_result_digest_sha256': self.source_result_digest_sha256,
      'source_status': self.source_status,
      'profile_id': self.profile_id,
      'profile_digest_sha256': self.profile_digest_sha256,
      'source_reference': self.source_reference,
      'source_sha256': self.source_sha256,
      'model_fidelity': self.model_fidelity,
      'validation_level': self.validation_level,
      'geometry_claim': self.geometry_claim,
      'physical_closure_verified': self.physical_closure_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'axis_state': _thaw_json(self.axis_state),
      'fronts': [front.model_dump() for front in self.fronts],
      'nodes': [node.model_dump() for node in self.nodes],
      'cells': [cell.model_dump() for cell in self.cells],
      'diagnostics': _thaw_json(self.diagnostics),
      'source_result': _thaw_json(self.source_result),
    }
  ####

  def digest_sha256(self) -> str:
    return canonical_digest(self.model_dump())
  ####
####


def visualize_axisymmetric_rotational_field(
    result: MocAxisymmetricRotationalFieldResult,
    *,
    frame_id: str = 'nozzle-local-meridional',
) -> MocAxisymmetricFieldVisualization:
  """Adapt exact open-field nodes, fronts, cells, and source identity."""

  if not isinstance(result, MocAxisymmetricRotationalFieldResult):
    raise TypeError('result must be a MocAxisymmetricRotationalFieldResult')
  ####
  if not isinstance(frame_id, str) or not frame_id.strip():
    raise ValueError('frame_id must be a non-empty string')
  ####

  source_payload = _source_payload(result)
  nodes = tuple(
    MocAxisymmetricVisualNode(
      node_index=index,
      layer_index=node.layer_index,
      interval_index=node.interval_index,
      x_m=node.state.x_m,
      radius_m=node.state.radius_m,
      flow_angle_rad=node.state.theta_rad,
      mach=node.state.mach,
      entropy_over_R=node.state.entropy_over_R,
      gamma=node.state.gamma,
      static_pressure_Pa=node.state.static_pressure_Pa,
      static_temperature_K=node.state.static_temperature_K,
      density_kgpm3=node.state.density_kgpm3,
      speed_mps=node.state.speed_mps,
      axial_velocity_mps=node.state.axial_velocity_mps,
      radial_velocity_mps=node.state.radial_velocity_mps,
      entropy_gradient_plus_over_R_per_m=node.point_result.entropy_gradient_plus_over_R_per_m,
      entropy_gradient_minus_over_R_per_m=node.point_result.entropy_gradient_minus_over_R_per_m,
      entropy_gradient_mismatch_over_R_per_m=node.point_result.entropy_gradient_mismatch_over_R_per_m,
      compatibility_residual_plus=node.point_result.compatibility_residual_plus,
      compatibility_residual_minus=node.point_result.compatibility_residual_minus,
      geometry_residual=node.point_result.geometry_residual,
      geometry_update_residual_m=node.point_result.geometry_update_residual_m,
      state_update_residual=node.point_result.state_update_residual,
    )
    for index, node in enumerate(result.nodes)
  )
  source_fronts = result.fronts or ((result.initial_front,) if result.initial_front else ())
  fronts = tuple(
    MocAxisymmetricVisualFront(
      front_index=index,
      semantic=('exact nozzle source-profile stations' if index == 0 else 'exact marched characteristic front'),
      points_xr_m=tuple((state.x_m, state.radius_m) for state in front),
    )
    for index, front in enumerate(source_fronts)
  )
  cells = tuple(
    MocAxisymmetricVisualCell(
      cell_index=cell.cell_index,
      cell_kind=cell.cell_kind,
      polygon_xr_m=tuple(cell.vertices_xr_m),
      boundary_indices=tuple(cell.boundary_indices),
      geometry_status=cell.geometry_status.value,
    )
    for cell in result.cells
  )
  axis_state = (
    None
    if result.centerline_state is None
    else {
      'x_m': result.centerline_state.x_m,
      'mach': result.centerline_state.mach,
      'entropy_over_R': result.centerline_state.entropy_over_R,
      'gamma': result.centerline_state.gamma,
      'static_pressure_Pa': result.centerline_state.static_pressure_Pa,
      'static_temperature_K': result.centerline_state.static_temperature_K,
      'total_temperature_K': result.centerline_state.total_temperature_K,
      'specific_gas_constant_JpkgK': result.centerline_state.specific_gas_constant_JpkgK,
    }
  )
  diagnostics = {
    'node_count': len(nodes),
    'cell_count': len(cells),
    'front_count': len(fronts),
    'topology_status': result.topology.status.value,
    'topology_connected': result.topology.connected,
    'topology_boundary_edge_count': result.topology.boundary_edge_count,
    'topology_nonmanifold_edge_count': result.topology.nonmanifold_edge_count,
    'requested_layer_count': result.requested_layer_count,
    'completed_layer_count': result.completed_layer_count,
    'maximum_entropy_gradient_mismatch_over_R_per_m': result.maximum_entropy_gradient_mismatch_over_R_per_m,
    'maximum_compatibility_residual': result.maximum_compatibility_residual,
    'minimum_forward_margin_m': result.minimum_forward_margin_m,
    'physical_closure_verified': False,
    'production_claim_allowed': False,
    'axis_state_is_boundary_data_not_a_solved_node': True,
  }
  return MocAxisymmetricFieldVisualization(
    schema=MOC_AXISYMMETRIC_VISUALIZATION_SCHEMA,
    frame_id=frame_id,
    source_result_digest_sha256=canonical_digest(source_payload),
    source_status=result.status.value,
    profile_id=result.profile_id,
    profile_digest_sha256=result.profile_digest_sha256,
    source_reference=result.source_reference,
    source_sha256=result.source_sha256,
    axis_state=axis_state,
    fronts=fronts,
    nodes=nodes,
    cells=cells,
    diagnostics=diagnostics,
    source_result=source_payload,
  )
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricGalleryArtifact:
  """One hashed offline axisymmetric gallery artifact."""

  name: str
  media_type: str
  digest_sha256: str
  size_bytes: int

  def __post_init__(self) -> None:
    if not self.name or not self.media_type:
      raise ValueError('gallery artifacts require name and media type')
    ####
    if not _valid_sha256(self.digest_sha256):
      raise ValueError('artifact digest must be SHA-256')
    ####
    if isinstance(self.size_bytes, bool) or not isinstance(self.size_bytes, int) or self.size_bytes < 0:
      raise ValueError('artifact size must be a nonnegative integer')
    ####
  ####

  def model_dump(self) -> dict[str, object]:
    return {
      'name': self.name,
      'media_type': self.media_type,
      'digest_sha256': self.digest_sha256,
      'size_bytes': self.size_bytes,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricGalleryManifest:
  """Bind offline gallery artifacts to the exact open field and view."""

  schema: str
  frame_id: str
  source_result_digest_sha256: str
  visualization_digest_sha256: str
  artifacts: tuple[MocAxisymmetricGalleryArtifact, ...]
  physical_closure_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if self.schema != MOC_AXISYMMETRIC_GALLERY_SCHEMA:
      raise ValueError('unsupported axisymmetric gallery schema')
    ####
    if not self.frame_id:
      raise ValueError('gallery frame must not be empty')
    ####
    if not _valid_sha256(self.source_result_digest_sha256) or not _valid_sha256(self.visualization_digest_sha256):
      raise ValueError('gallery digests must be SHA-256')
    ####
    artifacts = tuple(self.artifacts)
    if any(not isinstance(item, MocAxisymmetricGalleryArtifact) for item in artifacts):
      raise TypeError('artifacts must contain MocAxisymmetricGalleryArtifact values')
    ####
    if len({item.name for item in artifacts}) != len(artifacts):
      raise ValueError('gallery artifact names must be unique')
    ####
    if self.physical_closure_verified or self.production_claim_allowed:
      raise ValueError('axisymmetric open-field gallery cannot claim closure or production')
    ####
    object.__setattr__(self, 'artifacts', artifacts)
  ####

  def model_dump(self) -> dict[str, object]:
    return {
      'schema': self.schema,
      'frame_id': self.frame_id,
      'source_result_digest_sha256': self.source_result_digest_sha256,
      'visualization_digest_sha256': self.visualization_digest_sha256,
      'artifacts': [artifact.model_dump() for artifact in self.artifacts],
      'physical_closure_verified': self.physical_closure_verified,
      'production_claim_allowed': self.production_claim_allowed,
    }
  ####
####


def _gallery_html(view: MocAxisymmetricFieldVisualization) -> str:
  payload = json.dumps(view.model_dump(), sort_keys=True, separators=(',', ':'), allow_nan=False)
  payload = payload.replace('</', '<\\/')
  title = html.escape(f'Axisymmetric rotational MOC — {view.source_status}')
  template = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title><style>
body{font:15px system-ui,sans-serif;margin:0;background:#f4f7fb;color:#142033}main{max-width:1120px;margin:auto;padding:24px}
h1{font-size:1.4rem;margin:0 0 8px}.badge{display:inline-block;padding:5px 9px;border-radius:14px;background:#fff0c2;color:#654900;font-weight:650}
.controls{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin:16px 0}label{display:flex;gap:7px;align-items:center}select{padding:7px;border:1px solid #aab7c8;border-radius:5px;background:white}
svg{width:100%;height:auto;background:white;border:1px solid #d6deea;border-radius:8px}.meta{font-size:.86rem;color:#46566d;overflow-wrap:anywhere}.note{padding:12px 14px;background:white;border-left:4px solid #d69b1c;margin:14px 0}
</style></head><body><main><h1>__TITLE__</h1><span class="badge">Research only · open field · no production claim</span>
<p class="meta">Frame: <b id="frame"></b> · profile: <b id="profile"></b> · source digest: <code id="digest"></code></p>
<div class="note">This is an axial-radius meridional section with equal physical scale. Cell polygons carry geometry only; colored markers are exact solved nodes. The retained axis state is boundary data and is not inserted at r=0 into the singular axisymmetric update. The section is not revolved into a 3-D plume and does not establish ambient matching or global closure.</div>
<div class="controls"><label>View <select id="view"><option value="space">x–r field</option><option value="trace">exact node samples</option></select></label><label>Quantity <select id="channel"></select></label><span id="range" class="meta"></span></div>
<svg id="plot" viewBox="0 0 1000 600" role="img" aria-label="Axisymmetric rotational MOC meridional field"></svg><p id="summary" class="meta"></p>
<details><summary>Axis boundary state</summary><pre id="axis"></pre></details><details><summary>Numerical diagnostics</summary><pre id="diagnostics"></pre></details>
<script type="application/json" id="payload">__PAYLOAD__</script><script>
const D=JSON.parse(document.getElementById('payload').textContent),S=document.getElementById('plot');
document.getElementById('frame').textContent=D.frame_id;document.getElementById('profile').textContent=D.profile_id||'unavailable';document.getElementById('digest').textContent=D.source_result_digest_sha256;
document.getElementById('axis').textContent=JSON.stringify(D.axis_state,null,2);document.getElementById('diagnostics').textContent=JSON.stringify(D.diagnostics,null,2);
document.getElementById('summary').textContent=`${D.nodes.length} exact nodes · ${D.fronts.length} exact fronts · ${D.cells.length} geometry-only cells · physical closure: ${D.physical_closure_verified} · production: ${D.production_claim_allowed}`;
const channels=[['mach','Mach','1'],['flow_angle_rad','Flow angle','rad'],['entropy_over_R','Entropy / R','1'],['static_pressure_Pa','Static pressure','Pa'],['static_temperature_K','Static temperature','K'],['density_kgpm3','Density','kg m⁻³'],['axial_velocity_mps','Axial velocity','m s⁻¹'],['radial_velocity_mps','Radial velocity','m s⁻¹'],['entropy_gradient_mismatch_over_R_per_m','Entropy-gradient mismatch','m⁻¹'],['compatibility_residual_plus','C+ compatibility residual','1'],['compatibility_residual_minus','C− compatibility residual','1'],['geometry_update_residual_m','Geometry update residual','m'],['state_update_residual','State update residual','1']];
const sel=document.getElementById('channel');for(const [id,label,unit] of channels){if(D.nodes.some(n=>Number.isFinite(n[id]))){const o=document.createElement('option');o.value=id;o.textContent=`${label} (${unit})`;sel.append(o)}}
function color(t){return `hsl(${240*(1-Math.max(0,Math.min(1,t)))},72%,48%)`}
function draw(){const key=sel.value,mode=document.getElementById('view').value,values=D.nodes.map(n=>n[key]).filter(Number.isFinite);const lo=values.length?Math.min(...values):0,hi=values.length?Math.max(...values):1;
document.getElementById('range').textContent=values.length?`range ${lo.toPrecision(5)} … ${hi.toPrecision(5)}`:'no valid samples';let all=[];for(const c of D.cells)all.push(...c.polygon_xr_m);for(const f of D.fronts)all.push(...f.points_xr_m);for(const n of D.nodes)all.push([n.x_m,n.radius_m]);
const L=78,R=24,T=32,B=58,W=1000-L-R,H=600-T-B;let out=[];out.push(`<rect x="${L}" y="${T}" width="${W}" height="${H}" fill="white"/>`);
if(!all.length){S.innerHTML='<text x="40" y="70">No geometric samples are available.</text>';return}
const x0=Math.min(...all.map(p=>p[0])),x1=Math.max(...all.map(p=>p[0])),r0=Math.min(0,...all.map(p=>p[1])),r1=Math.max(...all.map(p=>p[1]));const xr=x1-x0||1,rr=r1-r0||1;
const scale=Math.min(W/xr,H/rr),pw=xr*scale,ph=rr*scale,sx=x=>L+(W-pw)/2+(x-x0)*scale,sy=r=>T+(H-ph)/2+ph-(r-r0)*scale,tx=x=>L+(x-x0)/xr*W,ty=v=>T+H-(v-lo)/(hi-lo||1)*H;
for(let i=0;i<=5;i++){const x=L+W*i/5,y=T+H*i/5;out.push(`<path d="M ${x} ${T} V ${T+H} M ${L} ${y} H ${L+W}" stroke="#e8edf4"/>`)}
if(mode==='space'){for(const c of D.cells){const pts=c.polygon_xr_m.map(p=>`${sx(p[0])},${sy(p[1])}`).join(' ');out.push(`<polygon points="${pts}" fill="#cbd5e1" fill-opacity=".32" stroke="#93a1b4"/>`)}
for(const f of D.fronts){if(f.points_xr_m.length<2)continue;const pts=f.points_xr_m.map(p=>`${sx(p[0])},${sy(p[1])}`).join(' ');const stroke=f.front_index===0?'#14804a':'#6d5aa8';out.push(`<polyline points="${pts}" fill="none" stroke="${stroke}" stroke-width="2.5" stroke-dasharray="${f.front_index===0?'':'7 5'}"/>`)}
for(const n of D.nodes){const v=n[key],t=Number.isFinite(v)?(v-lo)/(hi-lo||1):.5;out.push(`<circle cx="${sx(n.x_m)}" cy="${sy(n.radius_m)}" r="5" fill="${Number.isFinite(v)?color(t):'#9ca3af'}" stroke="white"><title>node ${n.node_index}, layer ${n.layer_index}, interval ${n.interval_index}: ${key}=${v}</title></circle>`)}
const axisY=sy(0);out.push(`<path d="M ${L} ${axisY} H ${L+W}" stroke="#344054" stroke-dasharray="3 5"/><text x="${L+W-4}" y="${axisY-5}" text-anchor="end" fill="#344054">symmetry axis · no downstream state samples</text>`)
}else{for(let i=0;i<=5;i++){const y=T+H*i/5;out.push(`<path d="M ${L} ${y} H ${L+W}" stroke="#e8edf4"/>`)}for(const n of D.nodes){const v=n[key];if(!Number.isFinite(v))continue;const t=(v-lo)/(hi-lo||1);out.push(`<circle cx="${tx(n.x_m)}" cy="${ty(v)}" r="5" fill="${color(t)}"><title>exact node ${n.node_index}, layer ${n.layer_index}, interval ${n.interval_index}: ${key}=${v}</title></circle>`)}}
out.push(`<path d="M ${L} ${T+H} H ${L+W} M ${L} ${T} V ${T+H}" stroke="#28364a" fill="none"/><text x="${L+W/2}" y="590" text-anchor="middle">${mode==='space'?'axial distance x (m)':'axial distance x (m), exact samples'}</text>`);
const label=channels.find(c=>c[0]===key)?.[1]||key;out.push(`<text transform="translate(22 ${T+H/2}) rotate(-90)" text-anchor="middle">${mode==='space'?'radius r (m)':label}</text>`);S.innerHTML=out.join('')}
document.getElementById('view').addEventListener('change',draw);sel.addEventListener('change',draw);if(sel.options.length)sel.selectedIndex=0;draw();
</script></main></body></html>'''
  return template.replace('__TITLE__', title).replace('__PAYLOAD__', payload)
####


def _nodes_csv(nodes: tuple[MocAxisymmetricVisualNode, ...]) -> bytes:
  from io import StringIO

  buffer = StringIO(newline='')
  names = tuple(MocAxisymmetricVisualNode.__dataclass_fields__)
  writer = csv.DictWriter(buffer, fieldnames=names, lineterminator='\n')
  writer.writeheader()
  for node in nodes:
    writer.writerow(cast(Any, node.model_dump()))
  ####
  return buffer.getvalue().encode('utf-8')
####


def render_axisymmetric_rotational_field_gallery(
    result: MocAxisymmetricRotationalFieldResult,
    output_dir: str | Path,
    *,
    frame_id: str = 'nozzle-local-meridional',
) -> MocAxisymmetricGalleryManifest:
  """Write an offline x-radius/trace gallery and hash each artifact."""

  view = visualize_axisymmetric_rotational_field(result, frame_id=frame_id)
  directory = Path(output_dir)
  directory.mkdir(parents=True, exist_ok=True)
  base = 'axisymmetric-rotational-field'
  payloads = (
    (f'{base}.json', 'application/json', json.dumps(view.model_dump(), sort_keys=True, indent=2, allow_nan=False).encode('utf-8')),
    (f'{base}-nodes.csv', 'text/csv', _nodes_csv(view.nodes)),
    (f'{base}.html', 'text/html', _gallery_html(view).encode('utf-8')),
  )
  artifacts: list[MocAxisymmetricGalleryArtifact] = []
  for name, media_type, payload in payloads:
    (directory / name).write_bytes(payload)
    artifacts.append(MocAxisymmetricGalleryArtifact(
      name=name,
      media_type=media_type,
      digest_sha256=hashlib.sha256(payload).hexdigest(),
      size_bytes=len(payload),
    ))
  ####
  return MocAxisymmetricGalleryManifest(
    schema=MOC_AXISYMMETRIC_GALLERY_SCHEMA,
    frame_id=frame_id,
    source_result_digest_sha256=view.source_result_digest_sha256,
    visualization_digest_sha256=view.digest_sha256(),
    artifacts=tuple(artifacts),
  )
####
