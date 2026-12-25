"""Renderer-neutral views and an offline gallery for open rotational MOC fields.

The views retain solved node values and source interpolation lineage. Cell
polygons are geometry only: the adapter does not invent cell-center values,
axisymmetric geometry, or physical-closure claims.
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
from exhaust_plume.models.moc.rotational_source_strip import (
  MocRotationalSourceStripResult,
)

__all__ = (
  'MOC_ROTATIONAL_VISUALIZATION_SCHEMA',
  'MOC_ROTATIONAL_GALLERY_SCHEMA',
  'MocRotationalVisualPath',
  'MocRotationalVisualCell',
  'MocRotationalVisualNode',
  'MocRotationalFieldVisualization',
  'MocRotationalGalleryArtifact',
  'MocRotationalGalleryManifest',
  'visualize_moc_rotational_source_strip',
  'render_moc_rotational_source_strip_gallery',
)

MOC_ROTATIONAL_VISUALIZATION_SCHEMA = 'plume.visual.planar-rotational-moc@1'
MOC_ROTATIONAL_GALLERY_SCHEMA = 'plume.visual.planar-rotational-moc-gallery@1'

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


def _point(name: str, value: object) -> Vector2:
  try:
    point = tuple(value)  # type: ignore[arg-type]
  except TypeError as error:
    raise ValueError(f'{name} must be a two-coordinate point') from error
  ####
  if len(point) != 2:
    raise ValueError(f'{name} must be a two-coordinate point')
  ####
  return (_finite(f'{name}[0]', point[0]), _finite(f'{name}[1]', point[1]))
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


@dataclass(frozen=True, slots=True)
class MocRotationalVisualPath:
  """An exact sampled front or characteristic path in the declared 2-D frame."""

  path_id: str
  semantic: str
  points_xr_m: tuple[Vector2, ...]

  def __post_init__(self) -> None:
    if not self.path_id or not self.semantic:
      raise ValueError('rotational visualization paths need an id and semantic')
    ####
    points = tuple(_point('path point', point) for point in self.points_xr_m)
    if len(points) < 2:
      raise ValueError('rotational visualization paths need at least two points')
    ####
    object.__setattr__(self, 'points_xr_m', points)
  ####

  def model_dump(self) -> dict[str, object]:
    return {
      'path_id': self.path_id,
      'semantic': self.semantic,
      'points_xr_m': [list(point) for point in self.points_xr_m],
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocRotationalVisualCell:
  """Open-field cell geometry linked to its exact adjacent solved nodes."""

  cell_index: int
  polygon_xr_m: tuple[Vector2, ...]
  node_indices: tuple[int, int]

  def __post_init__(self) -> None:
    if isinstance(self.cell_index, bool) or not isinstance(self.cell_index, int) or self.cell_index < 0:
      raise ValueError('cell_index must be a nonnegative integer')
    ####
    polygon = tuple(_point('cell vertex', point) for point in self.polygon_xr_m)
    if len(polygon) < 3:
      raise ValueError('cell polygons need at least three vertices')
    ####
    indices = tuple(self.node_indices)
    if (
      len(indices) != 2
      or any(isinstance(index, bool) or not isinstance(index, int) or index < 0 for index in indices)
      or indices[1] != indices[0] + 1
    ):
      raise ValueError('cell node indices must be an adjacent nonnegative pair')
    ####
    object.__setattr__(self, 'polygon_xr_m', polygon)
    object.__setattr__(self, 'node_indices', indices)
  ####

  def model_dump(self) -> dict[str, object]:
    return {
      'cell_index': self.cell_index,
      'polygon_xr_m': [list(point) for point in self.polygon_xr_m],
      'node_indices': list(self.node_indices),
      'cell_values_available': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocRotationalVisualNode:
  """An exact solver node and its retained local compatibility diagnostics."""

  node_index: int
  layer_index: int
  interval_index: int
  x_m: float
  y_m: float
  flow_angle_rad: float
  mach: float
  entropy_over_R: float
  gamma: float
  entropy_gradient_mismatch_over_R_per_m: float | None
  compatibility_residual_plus_rad: float | None
  compatibility_residual_minus_rad: float | None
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
    for name in ('x_m', 'y_m', 'flow_angle_rad', 'mach', 'entropy_over_R', 'gamma'):
      object.__setattr__(self, name, _finite(name, getattr(self, name)))
    ####
    if self.mach <= 1.0 or self.gamma <= 1.0:
      raise ValueError('rotational visualization nodes require M > 1 and gamma > 1')
    ####
    for name in (
      'entropy_gradient_mismatch_over_R_per_m',
      'compatibility_residual_plus_rad',
      'compatibility_residual_minus_rad',
      'geometry_residual',
      'geometry_update_residual_m',
      'state_update_residual',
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
      'y_m': self.y_m,
      'flow_angle_rad': self.flow_angle_rad,
      'mach': self.mach,
      'entropy_over_R': self.entropy_over_R,
      'gamma': self.gamma,
      'entropy_gradient_mismatch_over_R_per_m': self.entropy_gradient_mismatch_over_R_per_m,
      'compatibility_residual_plus_rad': self.compatibility_residual_plus_rad,
      'compatibility_residual_minus_rad': self.compatibility_residual_minus_rad,
      'geometry_residual': self.geometry_residual,
      'geometry_update_residual_m': self.geometry_update_residual_m,
      'state_update_residual': self.state_update_residual,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocRotationalFieldVisualization:
  """Source-bound 2-D view data with an explicit research-only claim ceiling."""

  schema: str
  frame_id: str
  source_result_digest_sha256: str
  source_status: str
  field_status: str | None
  paths: tuple[MocRotationalVisualPath, ...]
  nodes: tuple[MocRotationalVisualNode, ...]
  cells: tuple[MocRotationalVisualCell, ...]
  interpolation_lineage: tuple[Mapping[str, object], ...]
  diagnostics: Mapping[str, object]
  source_result_report: Mapping[str, object]
  model_fidelity: str = 'REFERENCE_NUMERICAL'
  validation_level: str = 'RESEARCH_ONLY'
  geometry_claim: str = 'illustrative'
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if self.schema != MOC_ROTATIONAL_VISUALIZATION_SCHEMA:
      raise ValueError('unsupported rotational visualization schema')
    ####
    if not self.frame_id:
      raise ValueError('frame_id must not be empty')
    ####
    if not _valid_sha256(self.source_result_digest_sha256):
      raise ValueError('source_result_digest_sha256 must be a SHA-256 digest')
    ####
    if self.model_fidelity != 'REFERENCE_NUMERICAL' or self.validation_level != 'RESEARCH_ONLY':
      raise ValueError('rotational source-strip views must retain their research fidelity ceiling')
    ####
    if self.geometry_claim != 'illustrative' or self.production_claim_allowed:
      raise ValueError('rotational source-strip views cannot claim validated or production geometry')
    ####
    paths = tuple(self.paths)
    nodes = tuple(self.nodes)
    cells = tuple(self.cells)
    if any(not isinstance(path, MocRotationalVisualPath) for path in paths):
      raise TypeError('paths must contain MocRotationalVisualPath values')
    ####
    if any(not isinstance(node, MocRotationalVisualNode) for node in nodes):
      raise TypeError('nodes must contain MocRotationalVisualNode values')
    ####
    if any(not isinstance(cell, MocRotationalVisualCell) for cell in cells):
      raise TypeError('cells must contain MocRotationalVisualCell values')
    ####
    if len({path.path_id for path in paths}) != len(paths):
      raise ValueError('path IDs must be unique')
    ####
    if tuple(node.node_index for node in nodes) != tuple(range(len(nodes))):
      raise ValueError('node indices must be contiguous and match tuple order')
    ####
    if any(cell.node_indices[1] >= len(nodes) for cell in cells):
      raise ValueError('each visual cell must reference two retained solved nodes')
    ####
    if not isinstance(self.source_result_report, Mapping):
      raise TypeError('source_result_report must be a mapping')
    ####
    report = _freeze_json(self.source_result_report)
    if canonical_digest(report) != self.source_result_digest_sha256:
      raise ValueError('source result report does not match its retained digest')
    ####
    diagnostics = _freeze_json(self.diagnostics)
    lineage = tuple(_freeze_json(record) for record in self.interpolation_lineage)
    canonical_digest(diagnostics)
    canonical_digest(lineage)
    object.__setattr__(self, 'paths', paths)
    object.__setattr__(self, 'nodes', nodes)
    object.__setattr__(self, 'cells', cells)
    object.__setattr__(self, 'interpolation_lineage', lineage)
    object.__setattr__(self, 'diagnostics', diagnostics)
    object.__setattr__(self, 'source_result_report', report)
  ####

  @property
  def physical_closure_verified(self) -> bool:
    return False
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    return True
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'schema': self.schema,
      'frame_id': self.frame_id,
      'source_result_digest_sha256': self.source_result_digest_sha256,
      'source_status': self.source_status,
      'field_status': self.field_status,
      'model_fidelity': self.model_fidelity,
      'validation_level': self.validation_level,
      'geometry_claim': self.geometry_claim,
      'production_claim_allowed': self.production_claim_allowed,
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'paths': [path.model_dump() for path in self.paths],
      'nodes': [node.model_dump() for node in self.nodes],
      'cells': [cell.model_dump() for cell in self.cells],
      'interpolation_lineage': _thaw_json(self.interpolation_lineage),
      'diagnostics': _thaw_json(self.diagnostics),
      'source_result_report': _thaw_json(self.source_result_report),
    }
  ####

  def digest_sha256(self) -> str:
    return canonical_digest(self.model_dump())
  ####
####


def visualize_moc_rotational_source_strip(
  result: MocRotationalSourceStripResult,
  *,
  frame_id: str = 'source-local',
) -> MocRotationalFieldVisualization:
  """Adapt exact rotational source-strip data without spatial extrapolation."""

  if not isinstance(result, MocRotationalSourceStripResult):
    raise TypeError('result must be a MocRotationalSourceStripResult')
  ####
  if not isinstance(frame_id, str) or not frame_id.strip():
    raise ValueError('frame_id must be a non-empty string')
  ####

  report = result.as_report()
  field = result.field
  raw_nodes = () if field is None else tuple(field.nodes)
  nodes = tuple(
    MocRotationalVisualNode(
      node_index=index,
      layer_index=node.layer_index,
      interval_index=node.interval_index,
      x_m=node.state.x_m,
      y_m=node.state.y_m,
      flow_angle_rad=node.state.theta_rad,
      mach=node.state.mach,
      entropy_over_R=node.state.entropy_over_R,
      gamma=node.state.gamma,
      entropy_gradient_mismatch_over_R_per_m=node.point_result.entropy_gradient_mismatch_over_R_per_m,
      compatibility_residual_plus_rad=node.point_result.compatibility_residual_plus_rad,
      compatibility_residual_minus_rad=node.point_result.compatibility_residual_minus_rad,
      geometry_residual=node.point_result.geometry_residual,
      geometry_update_residual_m=node.point_result.geometry_update_residual_m,
      state_update_residual=node.point_result.state_update_residual,
    )
    for index, node in enumerate(raw_nodes)
  )

  cells: list[MocRotationalVisualCell] = []
  if field is not None:
    for cell in field.cells:
      index = cell.cell_index
      if index + 1 >= len(nodes):
        raise ValueError('rotational field cell has no adjacent solved-node pair')
      ####
      cells.append(MocRotationalVisualCell(
        cell_index=index,
        polygon_xr_m=tuple(cell.vertices_xr_m),
        node_indices=(index, index + 1),
      ))
    ####
  ####

  paths: list[MocRotationalVisualPath] = []
  if result.shock_front_result is not None:
    shock_states = result.shock_front_result.states
  elif field is not None:
    shock_states = field.initial_front
  else:
    shock_states = ()
  ####
  if len(shock_states) >= 2:
    paths.append(MocRotationalVisualPath(
      'shock-front',
      'source-bound shock-front samples; local research input',
      tuple((state.x_m, state.y_m) for state in shock_states),
    ))
  ####
  if len(result.companion_front) >= 2:
    paths.append(MocRotationalVisualPath(
      'ambient-companion-front',
      'source-bound ambient companion samples; closure not established',
      tuple((state.x_m, state.y_m) for state in result.companion_front),
    ))
  ####
  if field is not None:
    for layer_index, front in enumerate(field.fronts[1:]):
      if len(front) >= 2:
        paths.append(MocRotationalVisualPath(
          f'characteristic-front-{layer_index}',
          'solved rotational characteristic nodes; discrete samples',
          tuple((state.x_m, state.y_m) for state in front),
        ))
      ####
    ####
  ####

  lineage = tuple({
    'shock_sample_index': item.shock_sample_index,
    'ambient_lower_sample_index': item.ambient_lower_sample_index,
    'ambient_upper_sample_index': item.ambient_upper_sample_index,
    'interpolation_fraction': item.interpolation_fraction,
    'target_x_m': item.target_x_m,
    'lower_source_x_m': item.lower_source_x_m,
    'upper_source_x_m': item.upper_source_x_m,
    'lower_total_pressure_Pa': item.lower_total_pressure_Pa,
    'upper_total_pressure_Pa': item.upper_total_pressure_Pa,
  } for item in result.interpolation_lineage)
  diagnostics: dict[str, object] = {
    'node_count': len(nodes),
    'cell_count': len(cells),
    'interpolation_count': len(lineage),
    'physical_closure_verified': False,
    'chain_promotion_blocked': True,
    'production_claim_allowed': False,
    'ambient_pressure_Pa': result.ambient_pressure_Pa,
    'ambient_pressure_target_source': report.get('ambient_pressure_target_source'),
  }
  if field is not None:
    diagnostics.update({
      'field_status': field.status.value,
      'topology_connected': field.topology.connected,
      'topology_nonmanifold_edge_count': field.topology.nonmanifold_edge_count,
      'maximum_entropy_gradient_mismatch_over_R_per_m': field.maximum_entropy_gradient_mismatch_over_R_per_m,
      'maximum_compatibility_residual_rad': field.maximum_compatibility_residual_rad,
      'maximum_geometry_update_residual_m': field.maximum_geometry_update_residual_m,
      'minimum_forward_margin_m': field.minimum_forward_margin_m,
    })
  ####

  return MocRotationalFieldVisualization(
    schema=MOC_ROTATIONAL_VISUALIZATION_SCHEMA,
    frame_id=frame_id,
    source_result_digest_sha256=canonical_digest(report),
    source_status=result.status.value,
    field_status=None if field is None else field.status.value,
    paths=tuple(paths),
    nodes=nodes,
    cells=tuple(cells),
    interpolation_lineage=lineage,
    diagnostics=diagnostics,
    source_result_report=report,
  )
####


@dataclass(frozen=True, slots=True)
class MocRotationalGalleryArtifact:
  """One hashed offline rotational-field gallery artifact."""

  name: str
  media_type: str
  digest_sha256: str
  size_bytes: int

  def __post_init__(self) -> None:
    if not self.name or not self.media_type:
      raise ValueError('gallery artifacts require a name and media type')
    ####
    if not _valid_sha256(self.digest_sha256):
      raise ValueError('gallery artifact digest must be a SHA-256 digest')
    ####
    if isinstance(self.size_bytes, bool) or not isinstance(self.size_bytes, int) or self.size_bytes < 0:
      raise ValueError('gallery artifact size must be a nonnegative integer')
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
class MocRotationalGalleryManifest:
  """Manifest binding gallery files to the exact open-field result."""

  schema: str
  frame_id: str
  source_result_digest_sha256: str
  visualization_digest_sha256: str
  artifacts: tuple[MocRotationalGalleryArtifact, ...]
  physical_closure_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if self.schema != MOC_ROTATIONAL_GALLERY_SCHEMA:
      raise ValueError('unsupported rotational gallery schema')
    ####
    if not self.frame_id:
      raise ValueError('gallery frame_id must not be empty')
    ####
    if not _valid_sha256(self.source_result_digest_sha256):
      raise ValueError('gallery source digest must be a SHA-256 digest')
    ####
    if not _valid_sha256(self.visualization_digest_sha256):
      raise ValueError('gallery visualization digest must be a SHA-256 digest')
    ####
    artifacts = tuple(self.artifacts)
    if any(not isinstance(item, MocRotationalGalleryArtifact) for item in artifacts):
      raise TypeError('artifacts must contain MocRotationalGalleryArtifact values')
    ####
    if len({item.name for item in artifacts}) != len(artifacts):
      raise ValueError('gallery artifact names must be unique')
    ####
    if self.physical_closure_verified or self.production_claim_allowed:
      raise ValueError('rotational research gallery cannot claim closure or production')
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


def _gallery_html(view: MocRotationalFieldVisualization) -> str:
  payload = json.dumps(view.model_dump(), sort_keys=True, separators=(',', ':'), allow_nan=False)
  payload = payload.replace('</', '<\\/')
  title = html.escape(f'Planar rotational MOC — {view.source_status}')
  template = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
body{font:15px system-ui,sans-serif;margin:0;background:#f4f7fb;color:#142033}main{max-width:1120px;margin:auto;padding:24px}
h1{font-size:1.45rem;margin:0 0 8px}.badge{display:inline-block;padding:5px 9px;border-radius:14px;background:#fff0c2;color:#654900;font-weight:650}
.controls{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin:16px 0}label{display:flex;gap:7px;align-items:center}
select{padding:7px;border:1px solid #aab7c8;border-radius:5px;background:white}svg{width:100%;height:auto;background:white;border:1px solid #d6deea;border-radius:8px}
.meta{font-size:.86rem;color:#46566d;overflow-wrap:anywhere}.legend{display:flex;gap:18px;flex-wrap:wrap;margin:10px 0}.key{display:flex;gap:7px;align-items:center}
.swatch{width:18px;height:4px;background:#c43b35}.swatch.ambient{background:#2463a6}.swatch.node{width:11px;height:11px;border-radius:50%;background:#555}
.note{padding:12px 14px;background:#fff;border-left:4px solid #d69b1c;margin:14px 0}
</style></head><body><main>
<h1>__TITLE__</h1><span class="badge">Research only · open field · no production claim</span>
<p class="meta">Frame: <b id="frame"></b> · source digest: <code id="digest"></code></p>
<div class="note">The plot shows a planar rotational-MOC strip with equal physical x–y scale. Cell polygons carry geometry only and have no solved cell-center values; colored samples are exact solved characteristic nodes. The ambient target may be pressure-matched rather than independently specified.</div>
<div class="controls"><label>View <select id="view"><option value="space">x–y field</option><option value="trace">axial sample trace</option></select></label>
<label>Node quantity <select id="channel"></select></label><span id="range" class="meta"></span></div>
<div class="legend"><span class="key"><i class="swatch"></i>shock front</span><span class="key"><i class="swatch ambient"></i>ambient companion</span><span class="key"><i class="swatch node"></i>solved node</span></div>
<svg id="plot" viewBox="0 0 1000 600" role="img" aria-label="Planar rotational MOC field and exact solved nodes"></svg>
<p id="summary" class="meta"></p><details><summary>Source interpolation brackets</summary><pre id="lineage"></pre></details><details><summary>Numerical diagnostics</summary><pre id="diagnostics"></pre></details>
<script type="application/json" id="payload">__PAYLOAD__</script><script>
const D=JSON.parse(document.getElementById('payload').textContent);const svg=document.getElementById('plot');
document.getElementById('frame').textContent=D.frame_id;document.getElementById('digest').textContent=D.source_result_digest_sha256;
document.getElementById('diagnostics').textContent=JSON.stringify(D.diagnostics,null,2);
document.getElementById('lineage').textContent=JSON.stringify(D.interpolation_lineage,null,2);
document.getElementById('summary').textContent=`${D.nodes.length} exact solved nodes · ${D.cells.length} open cells · ${D.interpolation_lineage.length} ambient source brackets · physical closure: ${D.physical_closure_verified} · production: ${D.production_claim_allowed}`;
const channels=[['mach','Mach','1'],['flow_angle_rad','Flow angle','rad'],['entropy_over_R','Entropy / R','1'],['entropy_gradient_mismatch_over_R_per_m','Entropy-gradient mismatch','m⁻¹'],['compatibility_residual_plus_rad','C+ compatibility residual','rad'],['compatibility_residual_minus_rad','C− compatibility residual','rad'],['geometry_update_residual_m','Geometry update residual','m'],['state_update_residual','State update residual','1']];
const select=document.getElementById('channel');for(const [id,label,unit] of channels){if(D.nodes.some(n=>Number.isFinite(n[id]))){const o=document.createElement('option');o.value=id;o.textContent=`${label} (${unit})`;select.append(o)}}
function color(t){const hue=240*(1-Math.max(0,Math.min(1,t)));return `hsl(${hue},72%,48%)`}
function draw(){const mode=document.getElementById('view').value;const key=select.value;const values=D.nodes.map(n=>n[key]).filter(Number.isFinite);const lo=Math.min(...values),hi=Math.max(...values);document.getElementById('range').textContent=values.length?`range ${lo.toPrecision(5)} … ${hi.toPrecision(5)}`:'no valid samples';
let all=[];for(const c of D.cells)all.push(...c.polygon_xr_m);for(const p of D.paths)all.push(...p.points_xr_m);for(const n of D.nodes)all.push([n.x_m,n.y_m]);
if(!all.length){svg.innerHTML='<text x="40" y="70">No geometric samples are available for this result.</text>';return}
const x0=Math.min(...all.map(p=>p[0])),x1=Math.max(...all.map(p=>p[0])),y0=Math.min(...all.map(p=>p[1])),y1=Math.max(...all.map(p=>p[1]));const L=78,R=24,T=32,B=58,W=1000-L-R,H=600-T-B;
const xRange=x1-x0||1,yRange=y1-y0||1;const spatialScale=Math.min(W/xRange,H/yRange);const spatialW=xRange*spatialScale,spatialH=yRange*spatialScale;const sxSpace=x=>L+(W-spatialW)/2+(x-x0)*spatialScale;const sySpace=y=>T+(H-spatialH)/2+spatialH-(y-y0)*spatialScale;const sxTrace=x=>L+(x-x0)/xRange*W;const syTrace=v=>T+H-(v-lo)/(hi-lo||1)*H;let out=[];
out.push(`<rect x="${L}" y="${T}" width="${W}" height="${H}" fill="white"/>`);
for(let i=0;i<=5;i++){const x=L+W*i/5,y=T+H*i/5;out.push(`<path d="M ${x} ${T} V ${T+H} M ${L} ${y} H ${L+W}" stroke="#e8edf4"/>`)}
if(mode==='space'){for(const c of D.cells){const pts=c.polygon_xr_m.map(p=>`${sxSpace(p[0])},${sySpace(p[1])}`).join(' ');out.push(`<polygon points="${pts}" fill="#cbd5e1" fill-opacity=".34" stroke="#93a1b4" stroke-width="1"/>`)}
for(const p of D.paths){const pts=p.points_xr_m.map(q=>`${sxSpace(q[0])},${sySpace(q[1])}`).join(' ');const stroke=p.path_id==='shock-front'?'#c43b35':p.path_id==='ambient-companion-front'?'#2463a6':'#6d5aa8';const dash=p.path_id.startsWith('characteristic')?'stroke-dasharray="7 5"':'';out.push(`<polyline points="${pts}" fill="none" stroke="${stroke}" stroke-width="2.6" ${dash}/>`)}
for(const n of D.nodes){const v=n[key];const t=Number.isFinite(v)?(v-lo)/(hi-lo||1):0.5;out.push(`<circle cx="${sxSpace(n.x_m)}" cy="${sySpace(n.y_m)}" r="5" fill="${Number.isFinite(v)?color(t):'#9ca3af'}" stroke="white" stroke-width="1.2"><title>node ${n.node_index}: ${key}=${v}</title></circle>`)}
}else{const finite=D.nodes.filter(n=>Number.isFinite(n[key]));for(let i=0;i<=5;i++){const y=T+H*i/5;out.push(`<path d="M ${L} ${y} H ${L+W}" stroke="#e8edf4"/>`)}if(finite.length>1){const pts=finite.map(n=>`${sxTrace(n.x_m)},${syTrace(n[key])}`).join(' ');out.push(`<polyline points="${pts}" fill="none" stroke="#46566d" stroke-width="1.5" stroke-dasharray="5 4"/>`)}for(const n of finite)out.push(`<circle cx="${sxTrace(n.x_m)}" cy="${syTrace(n[key])}" r="5" fill="${color((n[key]-lo)/(hi-lo||1))}"><title>exact node ${n.node_index}: ${key}=${n[key]}</title></circle>`)}
out.push(`<path d="M ${L} ${T+H} H ${L+W} M ${L} ${T} V ${T+H}" stroke="#28364a" fill="none"/>`);
out.push(`<text x="${L+W/2}" y="590" text-anchor="middle" fill="#28364a">${mode==='space'?'x (m)':'x (m) · exact node samples'}</text>`);
const channelLabel=channels.find(c=>c[0]===key)?.[1]||key;out.push(`<text transform="translate(22 ${T+H/2}) rotate(-90)" text-anchor="middle" fill="#28364a">${mode==='space'?'y (m)':channelLabel}</text>`);
svg.innerHTML=out.join('');}
document.getElementById('view').addEventListener('change',draw);select.addEventListener('change',draw);if(!select.value&&select.options.length)select.selectedIndex=0;draw();
</script></main></body></html>'''
  return template.replace('__TITLE__', title).replace('__PAYLOAD__', payload)
####


def render_moc_rotational_source_strip_gallery(
  result: MocRotationalSourceStripResult,
  output_dir: str | Path,
  *,
  frame_id: str = 'source-local',
) -> MocRotationalGalleryManifest:
  """Write an offline spatial/axial gallery and hash every data artifact."""

  view = visualize_moc_rotational_source_strip(result, frame_id=frame_id)
  directory = Path(output_dir)
  directory.mkdir(parents=True, exist_ok=True)
  base = 'rotational-source-strip'
  payloads: tuple[tuple[str, str, bytes], ...] = (
    (
      f'{base}.json',
      'application/json',
      json.dumps(view.model_dump(), sort_keys=True, indent=2, allow_nan=False).encode('utf-8'),
    ),
    (
      f'{base}-nodes.csv',
      'text/csv',
      _nodes_csv(view.nodes),
    ),
    (
      f'{base}.html',
      'text/html',
      _gallery_html(view).encode('utf-8'),
    ),
  )
  artifacts: list[MocRotationalGalleryArtifact] = []
  for name, media_type, payload in payloads:
    (directory / name).write_bytes(payload)
    artifacts.append(MocRotationalGalleryArtifact(
      name=name,
      media_type=media_type,
      digest_sha256=hashlib.sha256(payload).hexdigest(),
      size_bytes=len(payload),
    ))
  ####
  return MocRotationalGalleryManifest(
    schema=MOC_ROTATIONAL_GALLERY_SCHEMA,
    frame_id=frame_id,
    source_result_digest_sha256=view.source_result_digest_sha256,
    visualization_digest_sha256=view.digest_sha256(),
    artifacts=tuple(artifacts),
  )
####


def _nodes_csv(nodes: tuple[MocRotationalVisualNode, ...]) -> bytes:
  from io import StringIO

  buffer = StringIO(newline='')
  fieldnames = (
    'node_index', 'layer_index', 'interval_index', 'x_m', 'y_m',
    'flow_angle_rad', 'mach', 'entropy_over_R', 'gamma',
    'entropy_gradient_mismatch_over_R_per_m',
    'compatibility_residual_plus_rad', 'compatibility_residual_minus_rad',
    'geometry_residual', 'geometry_update_residual_m', 'state_update_residual',
  )
  writer = csv.DictWriter(buffer, fieldnames=fieldnames, lineterminator='\n')
  writer.writeheader()
  for node in nodes:
    writer.writerow(cast(Any, node.model_dump()))
  ####
  return buffer.getvalue().encode('utf-8')
####
