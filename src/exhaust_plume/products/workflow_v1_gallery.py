"""Static galleries for the exact canonical v1 request/result contracts.

These galleries consume only public canonical DTOs and their renderer-neutral
visualization adapters. They preserve request/result lineage and do not infer
plume regions, ray paths, or measurements absent from those contracts.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
import hashlib
import json
from math import isfinite, sqrt
from pathlib import Path
from typing import Any, Mapping, Sequence

from exhaust_plume.api.visualization_v1 import (
  V1RayTransferVisualization,
  V1SectionedTubePlaneSlice,
  V1SectionedTubeVisualization,
  V1SignatureVisualization,
  V1VisualizationSourceContext,
  build_v1_sectioned_tube_mesh,
  project_v1_sectioned_tube_orthographic,
  slice_v1_sectioned_tube_plane,
  visualize_spectral_ray_transfer,
  visualize_spectral_signature,
  visualize_sectioned_tube,
)
from exhaust_plume.contracts.common_v1 import CapabilityIdentity, canonical_digest
from exhaust_plume.contracts.ray_transfer_v1 import (
  SpectralRayTransferRequest,
  SpectralRayTransferResult,
)
from exhaust_plume.contracts.signature_v1 import (
  SpectralSignatureRequest,
  SpectralSignatureResult,
)
from exhaust_plume.contracts.visual_v1 import (
  VisualSectionedTubeRequest,
  VisualSectionedTubeResult,
)

V1_VISUALIZATION_GALLERY_SCHEMA = 'plume.visualization.canonical-v1-gallery@1'


@dataclass(frozen=True, slots=True)
class V1GalleryArtifact:
  """A source-bound static gallery file with its content digest."""

  view_id: str
  path: str
  mime_type: str
  sha256: str

  def model_dump(self) -> dict[str, str]:
    return {
      'view_id': self.view_id,
      'path': self.path,
      'mime_type': self.mime_type,
      'sha256': self.sha256,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class V1VisualizationGalleryManifest:
  """Manifest tying canonical v1 views to their exact source request/result."""

  schema: str
  product: str
  capability_id: str
  result_id: str
  request_digest_sha256: str
  result_digest_sha256: str
  source_context: Mapping[str, Any]
  view_settings: Mapping[str, Any]
  artifacts: tuple[V1GalleryArtifact, ...]
  guardrails: tuple[str, ...]
  manifest_path: Path

  def model_dump(self) -> dict[str, Any]:
    return {
      'schema': self.schema,
      'product': self.product,
      'capability_id': self.capability_id,
      'result_id': self.result_id,
      'request_digest_sha256': self.request_digest_sha256,
      'result_digest_sha256': self.result_digest_sha256,
      'source_context': dict(self.source_context),
      'view_settings': dict(self.view_settings),
      'artifacts': [artifact.model_dump() for artifact in self.artifacts],
      'guardrails': list(self.guardrails),
    }
  ####

  def canonical_json(self) -> str:
    return json.dumps(
      self.model_dump(),
      allow_nan=False,
      ensure_ascii=True,
      indent=2,
      sort_keys=True,
    ) + '\n'
  ####
####


def _matplotlib() -> tuple[Any, Any, Any]:
  try:
    import matplotlib
    matplotlib.use('Agg', force=True)
    from matplotlib import pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    import numpy as np
  except ImportError as error:
    raise RuntimeError(
      'canonical v1 galleries require the optional plot dependency: pip install .[plot]'
    ) from error
  ####
  return plt, np, Poly3DCollection
####


def _write_json(path: Path, payload: Mapping[str, Any]) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(
    json.dumps(payload, allow_nan=False, ensure_ascii=True, indent=2, sort_keys=True) + '\n',
    encoding='utf-8',
  )
  return path
####


def _write_rows(path: Path, fieldnames: Sequence[str], rows: Sequence[Mapping[str, Any]]) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  with path.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction='raise')
    writer.writeheader()
    writer.writerows(rows)
  ####
  return path
####


def _save_figure(
  plt: Any,
  figure: Any,
  path: Path,
  *,
  tight_layout: bool = True,
) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  if tight_layout:
    figure.tight_layout()
  ####
  figure.savefig(path, dpi=140, metadata={'Software': 'exhaust-plume'})
  plt.close(figure)
  return path
####


def _set_3d_bounds(axis: Any, points: Any, np: Any) -> None:
  lower = np.min(points, axis=0)
  upper = np.max(points, axis=0)
  spans = upper - lower
  maximum_span = max(float(np.max(spans)), 1.0e-9)
  safe_spans = np.maximum(spans, maximum_span * 0.08)
  center = 0.5 * (lower + upper)
  limits = (axis.set_xlim, axis.set_ylim, axis.set_zlim)
  ticks = (axis.set_xticks, axis.set_yticks, axis.set_zticks)
  for dimension, (setter, tick_setter) in enumerate(zip(limits, ticks, strict=True)):
    half_span = 0.55 * float(safe_spans[dimension])
    low = float(center[dimension]) - half_span
    high = float(center[dimension]) + half_span
    setter(low, high)
    if float(spans[dimension]) <= maximum_span * 1.0e-6:
      tick_setter((float(center[dimension]),))
    else:
      tick_setter(np.linspace(low, high, 5))
    ####
  ####
  axis.set_box_aspect(tuple(float(value) for value in safe_spans))
  axis.view_init(elev=22, azim=-58)
  axis.tick_params(labelsize=8, pad=0)
####


def _artifact(path: Path, root: Path, view_id: str, mime_type: str) -> V1GalleryArtifact:
  digest = hashlib.sha256(path.read_bytes()).hexdigest()
  return V1GalleryArtifact(
    view_id=view_id,
    path=path.relative_to(root).as_posix(),
    mime_type=mime_type,
    sha256=digest,
  )
####


def load_v1_gallery_manifest(path: str | Path) -> V1VisualizationGalleryManifest:
  """Load a saved canonical gallery manifest relative to its location."""
  location = Path(path)
  payload = json.loads(location.read_text(encoding='utf-8'))
  if not isinstance(payload, dict) or payload.get('schema') != V1_VISUALIZATION_GALLERY_SCHEMA:
    raise ValueError('unsupported canonical gallery manifest schema')
  ####
  def required_text(record: Mapping[str, Any], key: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value:
      raise ValueError(f'gallery manifest requires nonempty {key}')
    ####
    return value
  ####
  def digest(record: Mapping[str, Any], key: str) -> str:
    value = required_text(record, key)
    if len(value) != 64 or any(char not in '0123456789abcdef' for char in value):
      raise ValueError(f'gallery manifest requires a SHA-256 {key}')
    ####
    return value
  ####
  artifacts = payload.get('artifacts')
  guards = payload.get('guardrails')
  context = payload.get('source_context')
  settings = payload.get('view_settings')
  if (
    not isinstance(artifacts, list) or not artifacts
    or not all(isinstance(item, dict) for item in artifacts)
    or not isinstance(guards, list) or not all(isinstance(item, str) for item in guards)
    or not isinstance(context, dict) or not isinstance(settings, dict)
  ):
    raise ValueError('invalid canonical gallery manifest fields')
  ####
  return V1VisualizationGalleryManifest(
    schema=V1_VISUALIZATION_GALLERY_SCHEMA,
    product=required_text(payload, 'product'),
    capability_id=required_text(payload, 'capability_id'),
    result_id=required_text(payload, 'result_id'),
    request_digest_sha256=digest(payload, 'request_digest_sha256'),
    result_digest_sha256=digest(payload, 'result_digest_sha256'),
    source_context=context,
    view_settings=settings,
    artifacts=tuple(V1GalleryArtifact(
      view_id=required_text(item, 'view_id'), path=required_text(item, 'path'),
      mime_type=required_text(item, 'mime_type'), sha256=digest(item, 'sha256'),
    ) for item in artifacts),
    guardrails=tuple(guards),
    manifest_path=location,
  )
####


def verify_v1_gallery_artifacts(manifest: V1VisualizationGalleryManifest) -> tuple[str, ...]:
  """Check exported files against a gallery manifest without rendering again.

  Return errors for missing, changed, duplicate or out-of-directory artifacts.
  This checks file integrity and does not qualify the underlying model.
  """
  root = manifest.manifest_path.parent.resolve()
  errors: list[str] = []
  seen_paths: set[Path] = set()
  seen_views: set[str] = set()
  for artifact in manifest.artifacts:
    relative = Path(artifact.path)
    path = (root / relative).resolve()
    if relative.is_absolute() or '..' in relative.parts or not path.is_relative_to(root):
      errors.append(f'unsafe artifact path: {artifact.path}')
      continue
    ####
    if path in seen_paths or artifact.view_id in seen_views:
      errors.append(f'duplicate artifact: {artifact.path}')
      continue
    ####
    seen_paths.add(path)
    seen_views.add(artifact.view_id)
    try:
      digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
      errors.append(f'unreadable artifact: {artifact.path}')
      continue
    ####
    if digest != artifact.sha256:
      errors.append(f'artifact digest mismatch: {artifact.path}')
    ####
  ####
  if not manifest.artifacts:
    errors.append('gallery has no artifacts')
  ####
  return tuple(errors)
####


def verify_v1_gallery_source(manifest: V1VisualizationGalleryManifest) -> tuple[str, ...]:
  """Verify artifact integrity and the source request/result identity."""
  errors = list(verify_v1_gallery_artifacts(manifest))
  if errors:
    return tuple(errors)
  ####
  root = manifest.manifest_path.parent.resolve()
  source = [item for item in manifest.artifacts if item.view_id == 'source_request_result']
  if len(source) != 1:
    errors.append('gallery requires one source request/result artifact')
  else:
    try:
      payload = json.loads((root / source[0].path).read_text(encoding='utf-8'))
      if not isinstance(payload, dict) or not isinstance(payload.get('request'), dict) or not isinstance(
        payload.get('result'), dict,
      ):
        raise ValueError('source request/result fields are missing')
      ####
      request_digest = canonical_digest(payload['request'])
      result_digest = canonical_digest(payload['result'])
      metadata = payload['result'].get('metadata')
      capability = (
        CapabilityIdentity.model_validate(metadata.get('capability')).wire_id
        if isinstance(metadata, dict) else None
      )
      if (
        request_digest != manifest.request_digest_sha256
        or result_digest != manifest.result_digest_sha256
        or payload.get('request_digest_sha256') != request_digest
        or payload.get('result_digest_sha256') != result_digest
        or manifest.source_context.get('request') != payload['request']
        or manifest.source_context.get('request_digest_sha256') != request_digest
        or manifest.source_context.get('result_id') != manifest.result_id
        or manifest.source_context.get('capability_id') != manifest.capability_id
        or capability != manifest.capability_id
        or not isinstance(metadata, dict)
        or metadata.get('result_id') != manifest.result_id
        or metadata.get('request_digest_sha256') != request_digest
      ):
        errors.append('gallery source identity or digest mismatch')
      ####
    except (OSError, ValueError, TypeError) as error:
      errors.append(f'invalid gallery source: {error}')
    ####
  ####
  return tuple(errors)
####


def _finalize_gallery(
  *,
  request: Any,
  result: Any,
  source_context: V1VisualizationSourceContext,
  output_dir: Path,
  product: str,
  view_settings: Mapping[str, Any],
  rendered_files: Sequence[tuple[Path, str, str]],
  guardrails: Sequence[str],
) -> V1VisualizationGalleryManifest:
  output_dir.mkdir(parents=True, exist_ok=True)
  result_digest = canonical_digest(result)
  source_path = _write_json(output_dir / 'source_request_result.json', {
    'request': request.model_dump(mode='json'),
    'result': result.model_dump(mode='json'),
    'request_digest_sha256': result.metadata.request_digest_sha256,
    'result_digest_sha256': result_digest,
  })
  view_spec = {
    'schema': V1_VISUALIZATION_GALLERY_SCHEMA,
    'product': product,
    'capability_id': result.metadata.capability.wire_id,
    'result_id': result.metadata.result_id,
    'request_digest_sha256': result.metadata.request_digest_sha256,
    'result_digest_sha256': result_digest,
    'settings': dict(view_settings),
    'source_context': source_context.model_dump(),
  }
  spec_path = _write_json(output_dir / 'canonical_view_spec.json', view_spec)
  files = [
    (source_path, 'source_request_result', 'application/json'),
    (spec_path, 'canonical_view_spec', 'application/json'),
    *rendered_files,
  ]
  manifest = V1VisualizationGalleryManifest(
    schema=V1_VISUALIZATION_GALLERY_SCHEMA,
    product=product,
    capability_id=result.metadata.capability.wire_id,
    result_id=result.metadata.result_id,
    request_digest_sha256=result.metadata.request_digest_sha256,
    result_digest_sha256=result_digest,
    source_context=source_context.model_dump(),
    view_settings=dict(view_settings),
    artifacts=tuple(
      _artifact(path, output_dir, view_id, mime_type)
      for path, view_id, mime_type in files
    ),
    guardrails=tuple(guardrails),
    manifest_path=output_dir / 'gallery_manifest.json',
  )
  manifest.manifest_path.write_text(manifest.canonical_json(), encoding='utf-8')
  return manifest
####


def _section_rows(visualization: V1SectionedTubeVisualization) -> list[dict[str, Any]]:
  rows: list[dict[str, Any]] = []
  for index, section in enumerate(visualization.sections):
    row: dict[str, Any] = {
      'section_index': index,
      'arc_length_m': section.arc_length_m,
      'center_x_m': section.center_m[0],
      'center_y_m': section.center_m[1],
      'center_z_m': section.center_m[2],
      'section_qx': section.section_to_output_xyzw[0],
      'section_qy': section.section_to_output_xyzw[1],
      'section_qz': section.section_to_output_xyzw[2],
      'section_qw': section.section_to_output_xyzw[3],
      'radius_major_m': section.radius_major_m,
      'radius_minor_m': section.radius_minor_m,
    }
    row.update({f'channel_{name}': values[index] for name, values in visualization.channels.items()})
    rows.append(row)
  ####
  return rows
####


PlaneSliceInput = tuple[
  tuple[float, float, float],
  tuple[float, float, float],
]


def _default_plane_slice_input(
  visualization: V1SectionedTubeVisualization,
) -> tuple[PlaneSliceInput, str]:
  middle_position = 0.5 * (len(visualization.sections) - 1)
  lower_index = int(middle_position)
  upper_index = min(len(visualization.sections) - 1, lower_index + 1)
  fraction = middle_position - lower_index
  lower = visualization.sections[lower_index]
  upper = visualization.sections[upper_index]
  origin = tuple(
    lower.center_m[axis] + fraction * (upper.center_m[axis] - lower.center_m[axis])
    for axis in range(3)
  )
  previous = visualization.sections[max(0, lower_index - 1)].center_m
  following = visualization.sections[min(len(visualization.sections) - 1, upper_index + 1)].center_m
  normal = tuple(following[index] - previous[index] for index in range(3))
  length = sqrt(sum(value * value for value in normal))
  if length <= 1.0e-12:
    x, y, z, w = lower.section_to_output_xyzw
    normal = (2.0 * (w * y + x * z), 2.0 * (y * z - w * x), 1.0 - 2.0 * (x * x + y * y))
    length = sqrt(sum(value * value for value in normal))
    source = 'section_orientation_normal'
  else:
    source = 'centerline_local_tangent'
  ####
  return (
    (origin, tuple(value / length for value in normal)),  # type: ignore[arg-type]
    source,
  )
####


def _plane_display_basis(
  normal: tuple[float, float, float],
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
  reference_axis = min(range(3), key=lambda index: abs(normal[index]))
  reference = tuple(1.0 if index == reference_axis else 0.0 for index in range(3))
  first = (
    normal[1] * reference[2] - normal[2] * reference[1],
    normal[2] * reference[0] - normal[0] * reference[2],
    normal[0] * reference[1] - normal[1] * reference[0],
  )
  first_length = sqrt(sum(value * value for value in first))
  first = tuple(value / first_length for value in first)
  second = (
    normal[1] * first[2] - normal[2] * first[1],
    normal[2] * first[0] - normal[0] * first[2],
    normal[0] * first[1] - normal[1] * first[0],
  )
  return first, second  # type: ignore[return-value]
####


def _plane_local_coordinates(
  points: Sequence[tuple[float, float, float]],
  origin: tuple[float, float, float],
  basis: tuple[tuple[float, float, float], tuple[float, float, float]],
) -> tuple[tuple[float, float], ...]:
  return tuple(
    tuple(
      sum((point[axis] - origin[axis]) * basis[component][axis] for axis in range(3))
      for component in range(2)
    )
    for point in points
  )  # type: ignore[return-value]
####


def _render_plane_slice(
  request: VisualSectionedTubeRequest,
  result: VisualSectionedTubeResult,
  output_dir: Path,
  slice_index: int,
  plane_input: PlaneSliceInput,
  radial_segments: int,
  plt: Any,
) -> tuple[V1SectionedTubePlaneSlice, list[tuple[Path, str, str]]]:
  plane_slice = slice_v1_sectioned_tube_plane(
    request,
    result,
    plane_origin_m=plane_input[0],
    plane_normal=plane_input[1],
    radial_segments=radial_segments,
  )
  plane_id = f'tube_plane_slice_{slice_index:02d}'
  basis = _plane_display_basis(plane_slice.plane_normal)
  local_lines = tuple(
    _plane_local_coordinates(line, plane_slice.plane_origin_m, basis)
    for line in plane_slice.polylines_m
  )
  artifacts: list[tuple[Path, str, str]] = []

  figure, axis = plt.subplots(figsize=(7.5, 6.0))
  for polyline_index, line in enumerate(local_lines):
    axis.plot(
      [point[0] for point in line],
      [point[1] for point in line],
      color='#2878b5',
      linewidth=1.4,
      label=f'contour {polyline_index}' if len(local_lines) > 1 else None,
    )
  ####
  if not local_lines:
    axis.text(0.5, 0.5, 'Plane does not intersect the display mesh', ha='center', va='center')
  ####
  axis.set_aspect('equal', adjustable='datalim')
  axis.set_xlabel('plane coordinate u [m]')
  axis.set_ylabel('plane coordinate v [m]')
  axis.set_title(f'Display-mesh slice {slice_index}: {plane_slice.frame_id} at {plane_slice.time_s:g} s')
  if len(local_lines) > 1:
    axis.legend(loc='best', fontsize=8)
  ####
  geometry_path = _save_figure(
    plt,
    figure,
    output_dir / f'{plane_id}.png',
  )
  artifacts.append((geometry_path, plane_id, 'image/png'))

  channel_names = tuple(plane_slice.channel_values_by_polyline)
  fields = [
    'polyline_index', 'point_index', 'x_m', 'y_m', 'z_m',
    'plane_u_m', 'plane_v_m',
    *(f'channel_{name}' for name in channel_names),
  ]
  rows: list[dict[str, Any]] = []
  for polyline_index, (points, local_points) in enumerate(
    zip(plane_slice.polylines_m, local_lines, strict=True)
  ):
    for point_index, (point, local_point) in enumerate(zip(points, local_points, strict=True)):
      row: dict[str, Any] = {
        'polyline_index': polyline_index,
        'point_index': point_index,
        'x_m': point[0],
        'y_m': point[1],
        'z_m': point[2],
        'plane_u_m': local_point[0],
        'plane_v_m': local_point[1],
      }
      row.update({
        f'channel_{name}': plane_slice.channel_values_by_polyline[name][polyline_index][point_index]
        for name in channel_names
      })
      rows.append(row)
    ####
  ####
  samples_path = _write_rows(output_dir / f'{plane_id}_samples.csv', fields, rows)
  artifacts.append((samples_path, f'{plane_id}_samples', 'text/csv'))

  for channel_name in channel_names:
    figure, axis = plt.subplots(figsize=(7.5, 6.0))
    color_artist = None
    for line, values_by_line in zip(
      local_lines,
      plane_slice.channel_values_by_polyline[channel_name],
      strict=True,
    ):
      color_artist = axis.scatter(
        [point[0] for point in line],
        [point[1] for point in line],
        c=values_by_line,
        cmap='viridis',
        s=12,
      )
    ####
    if color_artist is None:
      axis.text(0.5, 0.5, 'Plane does not intersect the display mesh', ha='center', va='center')
    else:
      unit = plane_slice.channel_units.get(channel_name)
      figure.colorbar(color_artist, ax=axis, label=f'{channel_name} [{unit}]' if unit else f'{channel_name} [unit unspecified]')
    ####
    axis.set_aspect('equal', adjustable='datalim')
    axis.set_xlabel('plane coordinate u [m]')
    axis.set_ylabel('plane coordinate v [m]')
    axis.set_title(f'Display-mesh slice channel: {channel_name}')
    channel_path = _save_figure(
      plt,
      figure,
      output_dir / f'{plane_id}_channel_{channel_name}.png',
    )
    artifacts.append((channel_path, f'{plane_id}_channel_{channel_name}', 'image/png'))
  ####
  return plane_slice, artifacts
####


def render_v1_sectioned_tube_gallery(
  request: VisualSectionedTubeRequest,
  result: VisualSectionedTubeResult,
  output_dir: str | Path,
  *,
  radial_segments: int = 24,
  cap_ends: bool = True,
  plane_slices: Sequence[PlaneSliceInput] | None = None,
) -> V1VisualizationGalleryManifest:
  """Render canonical sectioned-tube geometry with exact source lineage."""

  visualization = visualize_sectioned_tube(request, result)
  mesh = build_v1_sectioned_tube_mesh(
    request,
    result,
    radial_segments=radial_segments,
    cap_ends=cap_ends,
  )
  plt, np, poly3d_collection = _matplotlib()
  root = Path(output_dir)
  root.mkdir(parents=True, exist_ok=True)
  rendered: list[tuple[Path, str, str]] = []
  if plane_slices is None:
    default_plane, default_plane_source = _default_plane_slice_input(visualization)
    slice_inputs = (default_plane,)
  else:
    slice_inputs = tuple(plane_slices)
    default_plane_source = 'caller_supplied'
  ####
  plane_slice_settings: list[dict[str, Any]] = []

  figure = plt.figure(figsize=(9, 7))
  axis = figure.add_subplot(111, projection='3d')
  polygons = [[mesh.vertices_m[index] for index in face] for face in mesh.faces]
  collection = poly3d_collection(polygons, facecolor='#2878b5', edgecolor='#19324a', alpha=0.72)
  axis.add_collection3d(collection)
  points = np.asarray(mesh.vertices_m)
  _set_3d_bounds(axis, points, np)
  axis.set_xlabel('x [m]', labelpad=6)
  axis.set_ylabel('y [m]', labelpad=6)
  axis.set_zlabel('z [m]', labelpad=6)
  axis.set_title('Canonical sectioned-tube geometry')
  figure.subplots_adjust(left=0.02, right=0.88, bottom=0.02, top=0.92)
  overview_path = _save_figure(
    plt, figure, root / 'tube_overview.png', tight_layout=False,
  )
  rendered.append((overview_path, 'tube_overview', 'image/png'))

  for plane in ('xy', 'xz', 'yz'):
    projection = project_v1_sectioned_tube_orthographic(
      request,
      result,
      plane=plane,
      radial_samples=max(radial_segments, 3),
    )
    figure, axis = plt.subplots(figsize=(8, 6))
    for section in projection.sections:
      x_values, y_values = zip(*section.points_m, strict=True)
      axis.plot(x_values, y_values, color='#2878b5', alpha=0.75, linewidth=0.9)
    ####
    axis.set_aspect('equal', adjustable='datalim')
    axis.set_xlabel(f'{plane[0]} [m]')
    axis.set_ylabel(f'{plane[1]} [m]')
    axis.set_title(f'Exact section rings projected on {plane.upper()}')
    path = _save_figure(plt, figure, root / f'tube_{plane}.png')
    rendered.append((path, f'tube_{plane}', 'image/png'))
  ####

  for slice_index, plane_input in enumerate(slice_inputs):
    plane_slice, slice_artifacts = _render_plane_slice(
      request,
      result,
      root,
      slice_index,
      plane_input,
      radial_segments,
      plt,
    )
    rendered.extend(slice_artifacts)
    plane_slice_settings.append({
      'view_id': f'tube_plane_slice_{slice_index:02d}',
      'plane_source': default_plane_source,
      'plane_origin_m': plane_slice.plane_origin_m,
      'plane_normal': plane_slice.plane_normal,
      'frame_id': plane_slice.frame_id,
      'time_s': plane_slice.time_s,
      'radial_segments': plane_slice.radial_segments,
      'geometry_interpretation': plane_slice.geometry_interpretation,
      'channel_interpretation': plane_slice.channel_interpretation,
      'channel_units': dict(plane_slice.channel_units),
    })
  ####

  section_fields = [
    'section_index', 'arc_length_m', 'center_x_m', 'center_y_m', 'center_z_m',
    'section_qx', 'section_qy', 'section_qz', 'section_qw',
    'radius_major_m', 'radius_minor_m',
    *(f'channel_{name}' for name in visualization.channels),
  ]
  sections_path = _write_rows(
    root / 'section_samples.csv',
    section_fields,
    _section_rows(visualization),
  )
  rendered.append((sections_path, 'section_samples', 'text/csv'))
  mesh_path = _write_json(root / 'display_mesh.json', {
    'geometry_interpretation': 'tessellated-sectioned-tube',
    'frame_id': mesh.frame_id,
    'vertices_m': mesh.vertices_m,
    'faces': mesh.faces,
    'face_section_indices': mesh.face_section_indices,
    'channel_units': dict(mesh.channel_units),
    'summary': mesh.summary.model_dump(mode='json'),
    'visual_bounds': None if mesh.visual_bounds is None else mesh.visual_bounds.model_dump(mode='json'),
  })
  rendered.append((mesh_path, 'display_mesh', 'application/json'))
  return _finalize_gallery(
    request=request,
    result=result,
    source_context=visualization.source_context,
    output_dir=root,
    product='sectioned-tube',
    view_settings={
      'radial_segments': radial_segments,
      'cap_ends': cap_ends,
      'orthographic_planes': ['xy', 'xz', 'yz'],
      'projection_radial_samples': max(radial_segments, 3),
      'section_channel_units': dict(visualization.channel_units),
      'plane_slices': plane_slice_settings,
    },
    rendered_files=rendered,
    guardrails=(
      'The mesh and orthographic rings are derived only from the exact sectioned-tube result.',
      'Plane-slice contours and channels are interpolated from the declared display mesh, not a physical flow field.',
      'Display geometry does not infer shock diamonds, plume regions, or a physical flow-field boundary.',
      'Custom channel units remain unspecified unless defined by the canonical channel ID.',
    ),
  )
####


def _wavelength_edges(wavelengths_um: Sequence[float]) -> tuple[float, ...] | None:
  if any(not isfinite(value) or value <= 0.0 for value in wavelengths_um):
    raise ValueError('gallery wavelength coordinates must be finite and positive')
  ####
  if any(right <= left for left, right in zip(wavelengths_um, wavelengths_um[1:])):
    raise ValueError('gallery wavelength coordinates must be strictly increasing')
  ####
  if len(wavelengths_um) < 2:
    return None
  ####
  edges = [wavelengths_um[0] - 0.5 * (wavelengths_um[1] - wavelengths_um[0])]
  edges.extend(
    0.5 * (left + right)
    for left, right in zip(wavelengths_um, wavelengths_um[1:])
  )
  edges.append(wavelengths_um[-1] + 0.5 * (wavelengths_um[-1] - wavelengths_um[-2]))
  edges[0] = max(edges[0], 0.0)
  return tuple(edges)
####


def _render_spectral_matrix(
  plt: Any,
  np: Any,
  *,
  path: Path,
  wavelengths_um: Sequence[float],
  rows: Sequence[Sequence[float | None]],
  title: str,
  value_label: str,
) -> Path:
  matrix = np.asarray([
    [np.nan if value is None else value for value in row]
    for row in rows
  ], dtype=float)
  valid_rows, valid_columns = np.where(np.isfinite(matrix))
  figure, axis = plt.subplots(figsize=(9, 5.5))
  if len(valid_rows) == 0:
    axis.text(0.5, 0.5, 'No valid samples', ha='center', va='center', transform=axis.transAxes)
  else:
    values = matrix[valid_rows, valid_columns]
    if len(wavelengths_um) == 1:
      artist = axis.scatter(
        np.full(len(valid_rows), wavelengths_um[0]),
        valid_rows,
        c=values,
        cmap='viridis',
      )
    else:
      edges = _wavelength_edges(wavelengths_um)
      if edges is None:
        raise ValueError('a multi-sample wavelength grid must have display edges')
      ####
      artist = axis.pcolormesh(
        edges,
        np.arange(matrix.shape[0] + 1) - 0.5,
        np.ma.masked_invalid(matrix),
        shading='flat',
        cmap='viridis',
      )
    ####
    figure.colorbar(artist, ax=axis, label=value_label)
  ####
  axis.set_xlabel('Wavelength [μm]')
  axis.set_ylabel('Direction or ray index (0-based)')
  axis.set_yticks(np.arange(matrix.shape[0]))
  axis.set_title(title)
  return _save_figure(plt, figure, path)
####


def _signature_rows(visualization: V1SignatureVisualization) -> list[dict[str, Any]]:
  rows: list[dict[str, Any]] = []
  for direction_index, direction in enumerate(visualization.directions):
    for wavelength_index, wavelength in enumerate(visualization.wavelengths_m):
      rows.append({
        'direction_index': direction_index,
        'direction_x': direction[0],
        'direction_y': direction[1],
        'direction_z': direction[2],
        'direction_status': visualization.direction_status[direction_index].code.value,
        'wavelength_m': wavelength,
        'radiant_intensity_W_sr_m': visualization.radiant_intensity_W_sr_m[direction_index][wavelength_index],
        'valid': visualization.validity_mask[direction_index][wavelength_index],
        'absolute_standard_uncertainty_W_sr_m': (
          None if visualization.absolute_standard_uncertainty is None
          else visualization.absolute_standard_uncertainty[direction_index][wavelength_index]
        ),
      })
    ####
  ####
  return rows
####


def render_v1_signature_gallery(
  request: SpectralSignatureRequest,
  result: SpectralSignatureResult,
  output_dir: str | Path,
  *,
  direction_sphere_wavelength_index: int = 0,
) -> V1VisualizationGalleryManifest:
  """Render exact-direction spectra and angular samples without interpolation."""

  visualization = visualize_spectral_signature(request, result)
  if (
    isinstance(direction_sphere_wavelength_index, bool)
    or not isinstance(direction_sphere_wavelength_index, int)
    or not 0 <= direction_sphere_wavelength_index < len(visualization.wavelengths_m)
  ):
    raise ValueError('direction_sphere_wavelength_index is outside the exact request')
  ####
  plt, np, _ = _matplotlib()
  root = Path(output_dir)
  root.mkdir(parents=True, exist_ok=True)
  wavelengths_um = tuple(value * 1.0e6 for value in visualization.wavelengths_m)
  rendered: list[tuple[Path, str, str]] = []

  figure, axis = plt.subplots(figsize=(9, 5.5))
  for direction_index, values in enumerate(visualization.radiant_intensity_W_sr_m):
    plotted = [np.nan if value is None else value for value in values]
    axis.plot(wavelengths_um, plotted, linewidth=1.0, label=f'direction {direction_index}')
  ####
  if len(visualization.directions) <= 12:
    axis.legend(loc='best', fontsize='small')
  ####
  axis.set_xlabel('Wavelength [μm]')
  axis.set_ylabel('Spectral radiant intensity [W sr⁻¹ m⁻¹]')
  axis.set_title('Exact requested direction spectra')
  path = _save_figure(plt, figure, root / 'signature_spectra.png')
  rendered.append((path, 'signature_spectra', 'image/png'))

  path = _render_spectral_matrix(
    plt,
    np,
    path=root / 'signature_direction_samples.png',
    wavelengths_um=wavelengths_um,
    rows=visualization.radiant_intensity_W_sr_m,
    title='Signature at exact direction indices',
    value_label='Spectral radiant intensity [W sr⁻¹ m⁻¹]',
  )
  rendered.append((path, 'signature_direction_samples', 'image/png'))

  figure = plt.figure(figsize=(7, 6))
  axis = figure.add_subplot(111, projection='3d')
  directions = np.asarray(visualization.directions)
  axis.scatter(directions[:, 0], directions[:, 1], directions[:, 2], color='#aaaaaa', label='invalid')
  values = [
    visualization.radiant_intensity_W_sr_m[index][direction_sphere_wavelength_index]
    for index in range(len(visualization.directions))
  ]
  valid = np.asarray([value is not None for value in values], dtype=bool)
  if valid.any():
    artist = axis.scatter(
      directions[valid, 0], directions[valid, 1], directions[valid, 2],
      c=np.asarray([value for value in values if value is not None]), cmap='viridis',
      label='valid',
    )
    figure.colorbar(artist, ax=axis, label='Spectral radiant intensity [W sr⁻¹ m⁻¹]')
  ####
  axis.set_box_aspect((1.0, 1.0, 1.0))
  axis.set_xlabel('direction x')
  axis.set_ylabel('direction y')
  axis.set_zlabel('direction z')
  axis.set_title(f'Exact direction samples at {wavelengths_um[direction_sphere_wavelength_index]:g} μm')
  path = _save_figure(plt, figure, root / 'signature_direction_sphere.png')
  rendered.append((path, 'signature_direction_sphere', 'image/png'))

  if visualization.absolute_standard_uncertainty is not None:
    path = _render_spectral_matrix(
      plt,
      np,
      path=root / 'signature_uncertainty.png',
      wavelengths_um=wavelengths_um,
      rows=visualization.absolute_standard_uncertainty,
      title='Supplied absolute standard uncertainty',
      value_label='Uncertainty [W sr⁻¹ m⁻¹]',
    )
    rendered.append((path, 'signature_uncertainty', 'image/png'))
  ####

  samples_path = _write_rows(
    root / 'signature_samples.csv',
    (
      'direction_index', 'direction_x', 'direction_y', 'direction_z',
      'direction_status', 'wavelength_m', 'radiant_intensity_W_sr_m', 'valid',
      'absolute_standard_uncertainty_W_sr_m',
    ),
    _signature_rows(visualization),
  )
  rendered.append((samples_path, 'signature_samples', 'text/csv'))
  return _finalize_gallery(
    request=request,
    result=result,
    source_context=visualization.source_context,
    output_dir=root,
    product='signature-spectral-radiant-intensity',
    view_settings={
      'direction_sphere_wavelength_index': direction_sphere_wavelength_index,
      'direction_sphere_wavelength_m': visualization.wavelengths_m[direction_sphere_wavelength_index],
      'direction_samples_are_binned_or_interpolated': False,
      'wavelength_display_unit': 'μm',
      'single_wavelength_is_rendered_as_a_point': True,
    },
    rendered_files=rendered,
    guardrails=(
      'Direction samples are the exact requested 3D vectors; the gallery does not interpolate or assign angular bins.',
      'Invalid samples remain gaps or masked cells and are not replaced by zero.',
      'Only supplied absolute standard uncertainty is rendered as numeric uncertainty.',
    ),
  )
####


def _ray_rows(visualization: V1RayTransferVisualization) -> list[dict[str, Any]]:
  rows: list[dict[str, Any]] = []
  for line in visualization.lines:
    for wavelength_index, wavelength in enumerate(line.wavelengths_m):
      interval = line.plume_intersection_t_m
      rows.append({
        'ray_index': line.ray_index,
        'origin_x_m': line.origin_m[0],
        'origin_y_m': line.origin_m[1],
        'origin_z_m': line.origin_m[2],
        'direction_x': line.direction[0],
        'direction_y': line.direction[1],
        'direction_z': line.direction[2],
        'ray_t_min_m': line.interval_m[0],
        'ray_t_max_m': line.interval_m[1],
        'hit': line.hit,
        'status': line.status.code.value,
        'wavelength_m': wavelength,
        'source_spectral_radiance_W_m2_sr_m': line.source_spectral_radiance_W_m2_sr_m[wavelength_index],
        'background_transmittance': line.background_transmittance[wavelength_index],
        'valid': line.validity_mask[wavelength_index],
        'optical_depth': None if line.optical_depth is None else line.optical_depth[wavelength_index],
        'plume_intersection_t_enter_m': None if interval is None else interval[0],
        'plume_intersection_t_exit_m': None if interval is None else interval[1],
      })
    ####
  ####
  return rows
####


def render_v1_ray_transfer_gallery(
  request: SpectralRayTransferRequest,
  result: SpectralRayTransferResult,
  output_dir: str | Path,
) -> V1VisualizationGalleryManifest:
  """Render ray-query intervals and transfer fields as separate views."""

  visualization = visualize_spectral_ray_transfer(request, result)
  plt, np, _ = _matplotlib()
  root = Path(output_dir)
  root.mkdir(parents=True, exist_ok=True)
  wavelengths_um = tuple(value * 1.0e6 for value in visualization.wavelengths_m)
  rendered: list[tuple[Path, str, str]] = []

  figure = plt.figure(figsize=(9, 7))
  axis = figure.add_subplot(111, projection='3d')
  requested_points: list[tuple[float, ...]] = []
  intersection_label_used = False
  for line_index, line in enumerate(visualization.lines):
    start = tuple(
      line.origin_m[index] + line.interval_m[0] * line.direction[index]
      for index in range(3)
    )
    end = tuple(
      line.origin_m[index] + line.interval_m[1] * line.direction[index]
      for index in range(3)
    )
    requested_points.extend((start, end, line.origin_m))
    axis.plot(
      (start[0], end[0]), (start[1], end[1]), (start[2], end[2]),
      color='#64748b', alpha=0.7, linewidth=1.0,
      label='requested query interval' if line_index == 0 else '_nolegend_',
    )
    if line.plume_intersection_t_m is not None:
      intersection_start, intersection_end = line.plume_intersection_t_m
      intersection_points = tuple(
        tuple(
          line.origin_m[axis_index] + distance * line.direction[axis_index]
          for axis_index in range(3)
        )
        for distance in (intersection_start, intersection_end)
      )
      requested_points.extend(intersection_points)
      axis.plot(
        tuple(point[0] for point in intersection_points),
        tuple(point[1] for point in intersection_points),
        tuple(point[2] for point in intersection_points),
        color='#d97706', alpha=1.0, linewidth=3.0,
        label=(
          'reported plume intersection'
          if not intersection_label_used
          else '_nolegend_'
        ),
      )
      intersection_label_used = True
    ####
    axis.scatter(
      *line.origin_m,
      color='#1d4ed8',
      s=10,
      label='ray origin' if line_index == 0 else '_nolegend_',
    )
  ####
  _set_3d_bounds(axis, np.asarray(requested_points), np)
  axis.set_xlabel('x [m]', labelpad=6)
  axis.set_ylabel('y [m]', labelpad=6)
  axis.set_zlabel('z [m]', labelpad=6)
  axis.set_title('Requested ray query intervals')
  axis.legend(loc='upper left', fontsize='small')
  figure.subplots_adjust(left=0.02, right=0.88, bottom=0.02, top=0.92)
  path = _save_figure(
    plt, figure, root / 'requested_ray_intervals.png', tight_layout=False,
  )
  rendered.append((path, 'requested_ray_intervals', 'image/png'))

  radiance_rows = [line.source_spectral_radiance_W_m2_sr_m for line in visualization.lines]
  path = _render_spectral_matrix(
    plt,
    np,
    path=root / 'ray_source_radiance.png',
    wavelengths_um=wavelengths_um,
    rows=radiance_rows,
    title='Ray source spectral radiance',
    value_label='Source spectral radiance [W m⁻² sr⁻¹ m⁻¹]',
  )
  rendered.append((path, 'ray_source_radiance', 'image/png'))
  transmittance_rows = [line.background_transmittance for line in visualization.lines]
  path = _render_spectral_matrix(
    plt,
    np,
    path=root / 'ray_background_transmittance.png',
    wavelengths_um=wavelengths_um,
    rows=transmittance_rows,
    title='Background transmittance',
    value_label='Transmittance [1]',
  )
  rendered.append((path, 'ray_background_transmittance', 'image/png'))
  if visualization.lines and visualization.lines[0].optical_depth is not None:
    path = _render_spectral_matrix(
      plt,
      np,
      path=root / 'ray_optical_depth.png',
      wavelengths_um=wavelengths_um,
      rows=[line.optical_depth or () for line in visualization.lines],
      title='Returned optical depth',
      value_label='Optical depth [1]',
    )
    rendered.append((path, 'ray_optical_depth', 'image/png'))
  ####

  samples_path = _write_rows(
    root / 'ray_transfer_samples.csv',
    (
      'ray_index', 'origin_x_m', 'origin_y_m', 'origin_z_m',
      'direction_x', 'direction_y', 'direction_z', 'ray_t_min_m', 'ray_t_max_m',
      'hit', 'status', 'wavelength_m', 'source_spectral_radiance_W_m2_sr_m',
      'background_transmittance', 'valid', 'optical_depth',
      'plume_intersection_t_enter_m', 'plume_intersection_t_exit_m',
    ),
    _ray_rows(visualization),
  )
  rendered.append((samples_path, 'ray_transfer_samples', 'text/csv'))
  return _finalize_gallery(
    request=request,
    result=result,
    source_context=visualization.source_context,
    output_dir=root,
    product='spectral-ray-transfer',
    view_settings={
      'wavelength_display_unit': 'μm',
      'ray_geometry_view': 'requested query intervals with returned plume intersection overlays',
      'ray_geometry_colors': {
        'requested_query_interval': '#64748b',
        'reported_plume_intersection': '#d97706',
        'ray_origin': '#1d4ed8',
      },
      'source_radiance_and_background_transmittance_are_separate': True,
      'single_wavelength_is_rendered_as_a_point': True,
    },
    rendered_files=rendered,
    guardrails=(
      'The 3D segments show the requested ray intervals, not inferred plume paths.',
      'Orange segments show only plume-intersection intervals returned by the result contract.',
      'Source radiance and background transmittance are rendered separately.',
      'Hit, optical depth, and plume intersections are shown only when returned by the result contract.',
      'Invalid samples remain masked and are not replaced by zero.',
    ),
  )
####


def render_v1_visualization_gallery(
  request: (
    VisualSectionedTubeRequest | SpectralSignatureRequest | SpectralRayTransferRequest
  ),
  result: (
    VisualSectionedTubeResult | SpectralSignatureResult | SpectralRayTransferResult
  ),
  output_dir: str | Path,
  *,
  plane_slices: Sequence[PlaneSliceInput] | None = None,
) -> V1VisualizationGalleryManifest:
  """Dispatch an exact canonical v1 request/result pair to its static gallery."""

  if isinstance(request, VisualSectionedTubeRequest) and isinstance(result, VisualSectionedTubeResult):
    return render_v1_sectioned_tube_gallery(
      request,
      result,
      output_dir,
      plane_slices=plane_slices,
    )
  ####
  if plane_slices is not None:
    raise TypeError('plane_slices are only supported for sectioned-tube visualization')
  ####
  if isinstance(request, SpectralSignatureRequest) and isinstance(result, SpectralSignatureResult):
    return render_v1_signature_gallery(request, result, output_dir)
  ####
  if isinstance(request, SpectralRayTransferRequest) and isinstance(result, SpectralRayTransferResult):
    return render_v1_ray_transfer_gallery(request, result, output_dir)
  ####
  raise TypeError('request and result must be an exact matching canonical v1 product pair')
####


__all__ = (
  'V1GalleryArtifact',
  'V1VisualizationGalleryManifest',
  'V1_VISUALIZATION_GALLERY_SCHEMA',
  'load_v1_gallery_manifest',
  'render_v1_ray_transfer_gallery',
  'render_v1_sectioned_tube_gallery',
  'render_v1_signature_gallery',
  'render_v1_visualization_gallery',
  'verify_v1_gallery_artifacts',
  'verify_v1_gallery_source',
)
