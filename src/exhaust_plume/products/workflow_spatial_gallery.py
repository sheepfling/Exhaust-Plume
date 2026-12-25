"""Static gallery for the public axisymmetric-zone capability view."""

from __future__ import annotations

import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any

from exhaust_plume.api import (
  AxisymmetricZoneFieldVisualization,
  ProjectedAreaVisualization,
  SpatialSupportVisualization,
)
from exhaust_plume.contracts.common_v1 import canonical_digest

AXISYMMETRIC_ZONE_FIELD_GALLERY_SCHEMA = 'plume.visual.axisymmetric-zone-field-gallery@1'
SPATIAL_SUPPORT_GALLERY_SCHEMA = 'plume.visual.spatial-support-gallery@1'
PROJECTED_AREA_GALLERY_SCHEMA = 'plume.visual.projected-area-gallery@1'

__all__ = (
  'AXISYMMETRIC_ZONE_FIELD_GALLERY_SCHEMA',
  'PROJECTED_AREA_GALLERY_SCHEMA',
  'SPATIAL_SUPPORT_GALLERY_SCHEMA',
  'AxisymmetricZoneFieldGalleryArtifact',
  'AxisymmetricZoneFieldGalleryManifest',
  'ProjectedAreaGalleryManifest',
  'SpatialCapabilityGalleryManifest',
  'SpatialCapabilityGalleryArtifact',
  'SpatialSupportGalleryManifest',
  'render_axisymmetric_zone_field_gallery',
  'render_projected_area_gallery',
  'render_spatial_support_gallery',
)


@dataclass(frozen=True, slots=True)
class SpatialCapabilityGalleryArtifact:
  """One file emitted by a typed spatial-capability gallery."""

  name: str
  media_type: str
  sha256: str
  size_bytes: int

  def __post_init__(self) -> None:
    if not self.name or not self.media_type:
      raise ValueError('gallery artifact name and media_type must not be empty')
    ####
    if len(self.sha256) != 64 or any(character not in '0123456789abcdef' for character in self.sha256):
      raise ValueError('gallery artifact sha256 must be lowercase SHA-256')
    ####
    if isinstance(self.size_bytes, bool) or self.size_bytes < 0:
      raise ValueError('gallery artifact size_bytes must be nonnegative')
    ####
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'name': self.name,
      'media_type': self.media_type,
      'sha256': self.sha256,
      'size_bytes': self.size_bytes,
    }
  ####
####


AxisymmetricZoneFieldGalleryArtifact = SpatialCapabilityGalleryArtifact


@dataclass(frozen=True, slots=True)
class AxisymmetricZoneFieldGalleryManifest:
  """Bind gallery files to the exact provider snapshot and field view."""

  schema: str
  provider_id: str
  snapshot_id: str
  field_content_sha256: str
  visualization_digest_sha256: str
  artifacts: tuple[SpatialCapabilityGalleryArtifact, ...]

  def __post_init__(self) -> None:
    if self.schema != AXISYMMETRIC_ZONE_FIELD_GALLERY_SCHEMA:
      raise ValueError(f'unsupported gallery schema: {self.schema!r}')
    ####
    if not self.provider_id or not self.snapshot_id:
      raise ValueError('gallery provider and snapshot identity must not be empty')
    ####
    for name in ('field_content_sha256', 'visualization_digest_sha256'):
      value = getattr(self, name)
      if len(value) != 64 or any(character not in '0123456789abcdef' for character in value):
        raise ValueError(f'{name} must be lowercase SHA-256')
      ####
    ####
    artifacts = tuple(self.artifacts)
    if not artifacts or len({item.name for item in artifacts}) != len(artifacts):
      raise ValueError('gallery requires uniquely named artifacts')
    ####
    object.__setattr__(self, 'artifacts', artifacts)
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'schema': self.schema,
      'provider_id': self.provider_id,
      'snapshot_id': self.snapshot_id,
      'field_content_sha256': self.field_content_sha256,
      'visualization_digest_sha256': self.visualization_digest_sha256,
      'artifacts': [item.model_dump() for item in self.artifacts],
      'guardrails': [
        'zone polygons are displayed in the source x-r meridional plane',
        'no revolution or 3-D field reconstruction is applied',
        'scalar colors represent stored zone values, not interpolated flow states',
      ],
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


@dataclass(frozen=True, slots=True)
class SpatialCapabilityGalleryManifest:
  """Hashed files bound to one typed spatial capability view."""

  schema: str
  capability_id: str
  provider_id: str
  snapshot_id: str
  source_content_sha256: str
  visualization_digest_sha256: str
  artifacts: tuple[SpatialCapabilityGalleryArtifact, ...]

  def __post_init__(self) -> None:
    if self.schema not in (SPATIAL_SUPPORT_GALLERY_SCHEMA, PROJECTED_AREA_GALLERY_SCHEMA):
      raise ValueError(f'unsupported spatial capability gallery schema: {self.schema!r}')
    ####
    if not self.capability_id or not self.provider_id or not self.snapshot_id:
      raise ValueError('gallery capability, provider, and snapshot identity must not be empty')
    ####
    for name in ('source_content_sha256', 'visualization_digest_sha256'):
      digest = getattr(self, name)
      if len(digest) != 64 or any(character not in '0123456789abcdef' for character in digest):
        raise ValueError(f'{name} must be lowercase SHA-256')
      ####
    ####
    artifacts = tuple(self.artifacts)
    if not artifacts or len({artifact.name for artifact in artifacts}) != len(artifacts):
      raise ValueError('spatial capability gallery needs uniquely named artifacts')
    ####
    object.__setattr__(self, 'artifacts', artifacts)
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'schema': self.schema,
      'capability_id': self.capability_id,
      'provider_id': self.provider_id,
      'snapshot_id': self.snapshot_id,
      'source_content_sha256': self.source_content_sha256,
      'visualization_digest_sha256': self.visualization_digest_sha256,
      'artifacts': [artifact.model_dump() for artifact in self.artifacts],
      'guardrails': [
        'bounds and projected-area values are the declared capability data',
        'no plume surface or shape is reconstructed from these values',
      ],
    }
  ####

  def canonical_json(self) -> str:
    return json.dumps(self.model_dump(), allow_nan=False, ensure_ascii=True, indent=2, sort_keys=True) + '\n'
  ####
####


SpatialSupportGalleryManifest = SpatialCapabilityGalleryManifest
ProjectedAreaGalleryManifest = SpatialCapabilityGalleryManifest


def _matplotlib() -> tuple[Any, Any, Any, Any]:
  try:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import Normalize
    from matplotlib.collections import PolyCollection
    from matplotlib.figure import Figure
  except ImportError as error:
    raise RuntimeError('zone-field galleries require the optional plot dependency: pip install .[plot]') from error
  ####
  return Figure, FigureCanvasAgg, Normalize, PolyCollection
####


def _artifact(path: Path, media_type: str) -> SpatialCapabilityGalleryArtifact:
  payload = path.read_bytes()
  return SpatialCapabilityGalleryArtifact(
    name=path.name,
    media_type=media_type,
    sha256=hashlib.sha256(payload).hexdigest(),
    size_bytes=len(payload),
  )
####


def _write_scalar_gallery(view: AxisymmetricZoneFieldVisualization, path: Path) -> None:
  Figure, FigureCanvasAgg, Normalize, PolyCollection = _matplotlib()
  figure = Figure(figsize=(14.0, 10.5))
  FigureCanvasAgg(figure)
  axes = figure.subplots(4, 1, squeeze=False)
  figure.suptitle(
    f"Axisymmetric zone field — {view.source.provider_id} / {view.source.snapshot_id}\n"
    'Exact x-r meridional polygons · no 3-D revolution',
    fontsize=13,
  )
  channels = {channel.channel_id: channel for channel in view.scalar_channels}
  x_min = x_max = r_min = r_max = x_padding = 0.0
  if view.zones:
    all_points = tuple(point for zone in view.zones for point in zone.polygon_xr_m)
    x_min = min(point[0] for point in all_points)
    x_max = max(point[0] for point in all_points)
    r_min = min(point[1] for point in all_points)
    r_max = max(point[1] for point in all_points)
    x_padding = max((x_max - x_min) * 0.015, 1.0e-9)
  ####
  for axis, channel_id in zip(
    axes[:, 0],
    ('static_pressure', 'static_temperature', 'density', 'mach'),
    strict=True,
  ):
    channel = channels[channel_id]
    axis.set_xlabel('axial x [m]')
    axis.set_ylabel('radius r [m]')
    axis.set_title(f'{channel.semantic} [{channel.unit}]')
    axis.set_aspect('equal', adjustable='box')
    axis.grid(True, alpha=0.18)
    if not view.zones:
      axis.text(0.5, 0.5, 'No zones in this snapshot', transform=axis.transAxes, ha='center', va='center')
      axis.set_axis_off()
      continue
    ####
    values = channel.values
    minimum = min(values)
    maximum = max(values)
    if minimum == maximum:
      padding = max(abs(minimum) * 0.05, 0.5)
      normalization = Normalize(vmin=minimum - padding, vmax=maximum + padding)
    else:
      normalization = Normalize(vmin=minimum, vmax=maximum)
    ####
    polygons = [zone.polygon_xr_m for zone in view.zones]
    collection = PolyCollection(
      polygons,
      array=values,
      cmap='viridis',
      norm=normalization,
      edgecolors='#344255',
      linewidths=0.7,
    )
    axis.add_collection(collection)
    axis.autoscale_view()
    axis.set_xlim(x_min - x_padding, x_max + x_padding)
    axis.set_ylim(r_min, r_max)
    figure.colorbar(collection, ax=axis, label=f'{channel_id} [{channel.unit}]')
    if len(view.zones) <= 18:
      for zone in view.zones:
        center_x = sum(point[0] for point in zone.polygon_xr_m) / len(zone.polygon_xr_m)
        center_r = sum(point[1] for point in zone.polygon_xr_m) / len(zone.polygon_xr_m)
        axis.text(
          center_x,
          center_r,
          zone.zone_id,
          ha='center',
          va='center',
          fontsize=6.5,
          bbox={'facecolor': 'white', 'edgecolor': 'none', 'alpha': 0.65, 'pad': 1.0},
        )
      ####
    ####
  ####
  figure.tight_layout(rect=(0, 0, 1, 0.94))
  figure.savefig(path, dpi=160, bbox_inches='tight', metadata={'Software': 'Exhaust-Plume'})
  figure.clear()
####


def render_axisymmetric_zone_field_gallery(
  view: AxisymmetricZoneFieldVisualization,
  output_dir: str | Path,
) -> AxisymmetricZoneFieldGalleryManifest:
  """Render four scalar fields and source-bound JSON/CSV artifacts."""

  if not isinstance(view, AxisymmetricZoneFieldVisualization):
    raise TypeError('view must be an AxisymmetricZoneFieldVisualization')
  ####
  output = Path(output_dir)
  output.mkdir(parents=True, exist_ok=True)
  image_path = output / 'axisymmetric_zone_fields.png'
  json_path = output / 'axisymmetric_zone_field.json'
  csv_path = output / 'axisymmetric_zone_field.csv'
  manifest_path = output / 'axisymmetric_zone_field_manifest.json'

  _write_scalar_gallery(view, image_path)
  json_path.write_text(
    json.dumps(view.model_dump(), allow_nan=False, ensure_ascii=True, indent=2, sort_keys=True) + '\n',
    encoding='utf-8',
  )
  with csv_path.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=(
      'zone_id',
      'cell_index',
      'phase',
      'geometry_status',
      'polygon_xr_m_json',
      'static_pressure_Pa',
      'static_temperature_K',
      'density_kgpm3',
      'mach',
    ))
    writer.writeheader()
    for zone in view.zones:
      writer.writerow({
        'zone_id': zone.zone_id,
        'cell_index': zone.cell_index,
        'phase': zone.phase,
        'geometry_status': zone.geometry_status.value,
        'polygon_xr_m_json': json.dumps(zone.model_dump()['polygon_xr_m'], separators=(',', ':'), allow_nan=False),
        'static_pressure_Pa': zone.static_pressure_Pa,
        'static_temperature_K': zone.static_temperature_K,
        'density_kgpm3': zone.density_kgpm3,
        'mach': zone.mach,
      })
    ####
  ####

  artifacts = (
    _artifact(image_path, 'image/png'),
    _artifact(json_path, 'application/json'),
    _artifact(csv_path, 'text/csv'),
  )
  manifest = AxisymmetricZoneFieldGalleryManifest(
    schema=AXISYMMETRIC_ZONE_FIELD_GALLERY_SCHEMA,
    provider_id=view.source.provider_id,
    snapshot_id=view.source.snapshot_id,
    field_content_sha256=view.source.content_sha256,
    visualization_digest_sha256=canonical_digest(view.model_dump()),
    artifacts=artifacts,
  )
  manifest_path.write_text(manifest.canonical_json(), encoding='utf-8')
  return manifest
####


def _write_spatial_capability_files(
  *,
  output: Path,
  stem: str,
  view: SpatialSupportVisualization | ProjectedAreaVisualization,
  schema: str,
  csv_fieldnames: tuple[str, ...],
  csv_rows: tuple[dict[str, Any], ...],
  image_path: Path,
) -> SpatialCapabilityGalleryManifest:
  json_path = output / f'{stem}.json'
  csv_path = output / f'{stem}.csv'
  manifest_path = output / f'{stem}_manifest.json'
  json_path.write_text(
    json.dumps(view.model_dump(), allow_nan=False, ensure_ascii=True, indent=2, sort_keys=True) + '\n',
    encoding='utf-8',
  )
  with csv_path.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=csv_fieldnames)
    writer.writeheader()
    writer.writerows(csv_rows)
  ####
  source = view.source
  manifest = SpatialCapabilityGalleryManifest(
    schema=schema,
    capability_id=source.capability_id,
    provider_id=source.provider_id,
    snapshot_id=source.snapshot_id,
    source_content_sha256=source.content_sha256,
    visualization_digest_sha256=canonical_digest(view.model_dump()),
    artifacts=(
      _artifact(image_path, 'image/png'),
      _artifact(json_path, 'application/json'),
      _artifact(csv_path, 'text/csv'),
    ),
  )
  manifest_path.write_text(manifest.canonical_json(), encoding='utf-8')
  return manifest
####


def render_spatial_support_gallery(
  view: SpatialSupportVisualization,
  output_dir: str | Path,
) -> SpatialSupportGalleryManifest:
  """Render the provider-declared AABB in XY, XZ, and YZ projections."""

  if not isinstance(view, SpatialSupportVisualization):
    raise TypeError('view must be a SpatialSupportVisualization')
  ####
  output = Path(output_dir)
  output.mkdir(parents=True, exist_ok=True)
  image_path = output / 'spatial_support_aabb.png'
  Figure, FigureCanvasAgg, _Normalize, _PolyCollection = _matplotlib()
  figure = Figure(figsize=(13.0, 5.0))
  FigureCanvasAgg(figure)
  axes = figure.subplots(1, 3, squeeze=False)[0]
  figure.suptitle(
    f"Provider-declared spatial support AABB — {view.source.provider_id} / {view.source.snapshot_id}",
    fontsize=12,
  )
  for axis, projection in zip(axes, view.projections, strict=True):
    horizontal, vertical = projection.plane_id
    corners = projection.corners_m
    closed = (*corners, corners[0])
    width = projection.maximum_m[0] - projection.minimum_m[0]
    height = projection.maximum_m[1] - projection.minimum_m[1]
    if width == 0.0 and height == 0.0:
      axis.scatter((projection.minimum_m[0],), (projection.minimum_m[1],), color='#1d4ed8', s=36)
    elif width == 0.0 or height == 0.0:
      axis.plot(
        tuple(point[0] for point in closed),
        tuple(point[1] for point in closed),
        color='#1d4ed8',
        linewidth=2.0,
      )
    else:
      axis.fill(
        tuple(point[0] for point in corners),
        tuple(point[1] for point in corners),
        facecolor='#93c5fd',
        edgecolor='#1d4ed8',
        alpha=0.35,
      )
    ####
    padding = max(width, height, 1.0e-3) * 0.08
    axis.set_xlim(projection.minimum_m[0] - padding, projection.maximum_m[0] + padding)
    axis.set_ylim(projection.minimum_m[1] - padding, projection.maximum_m[1] + padding)
    axis.set_aspect('equal', adjustable='box')
    axis.set_xlabel(f'{horizontal} [m]')
    axis.set_ylabel(f'{vertical} [m]')
    axis.set_title(f'{projection.plane_id.upper()} projection of AABB')
    axis.grid(True, alpha=0.2)
  ####
  conservative_label = 'provider declares conservative' if view.is_conservative else 'provider does not declare conservative'
  figure.text(
    0.5,
    0.02,
    f'{view.support_definition} · extent {view.characteristic_extent_m:.6g} m · {conservative_label} · bounds only, not plume surface',
    ha='center',
    fontsize=9,
  )
  figure.tight_layout(rect=(0, 0.08, 1, 0.92))
  figure.savefig(image_path, dpi=160, bbox_inches='tight', metadata={'Software': 'Exhaust-Plume'})
  figure.clear()

  csv_rows = tuple({
    'plane_id': projection.plane_id,
    'horizontal_axis': projection.plane_id[0],
    'vertical_axis': projection.plane_id[1],
    'minimum_horizontal_m': projection.minimum_m[0],
    'minimum_vertical_m': projection.minimum_m[1],
    'maximum_horizontal_m': projection.maximum_m[0],
    'maximum_vertical_m': projection.maximum_m[1],
  } for projection in view.projections)
  return _write_spatial_capability_files(
    output=output,
    stem='spatial_support',
    view=view,
    schema=SPATIAL_SUPPORT_GALLERY_SCHEMA,
    csv_fieldnames=(
      'plane_id',
      'horizontal_axis',
      'vertical_axis',
      'minimum_horizontal_m',
      'minimum_vertical_m',
      'maximum_horizontal_m',
      'maximum_vertical_m',
    ),
    csv_rows=csv_rows,
    image_path=image_path,
  )
####


def render_projected_area_gallery(
  view: ProjectedAreaVisualization,
  output_dir: str | Path,
) -> ProjectedAreaGalleryManifest:
  """Render numeric projected-area metadata without creating a shape."""

  if not isinstance(view, ProjectedAreaVisualization):
    raise TypeError('view must be a ProjectedAreaVisualization')
  ####
  output = Path(output_dir)
  output.mkdir(parents=True, exist_ok=True)
  image_path = output / 'projected_area_summary.png'
  Figure, FigureCanvasAgg, _Normalize, _PolyCollection = _matplotlib()
  figure = Figure(figsize=(8.5, 4.8))
  FigureCanvasAgg(figure)
  axis = figure.subplots()
  axis.set_axis_off()
  axis.text(0.5, 0.82, 'Provider-declared reference projected area', ha='center', va='center', fontsize=16, transform=axis.transAxes)
  axis.text(0.5, 0.58, f'{view.reference_area_m2:.9g} m²', ha='center', va='center', fontsize=26, fontweight='bold', transform=axis.transAxes)
  axis.text(0.5, 0.38, f'Closed-zone count: {view.closed_zone_count}', ha='center', va='center', fontsize=14, transform=axis.transAxes)
  axis.text(
    0.5,
    0.12,
    f'{view.source.provider_id} / {view.source.snapshot_id}\nNumeric capability only; no plume shape is inferred',
    ha='center',
    va='center',
    fontsize=9,
    transform=axis.transAxes,
  )
  figure.savefig(image_path, dpi=160, bbox_inches='tight', metadata={'Software': 'Exhaust-Plume'})
  figure.clear()
  return _write_spatial_capability_files(
    output=output,
    stem='projected_area',
    view=view,
    schema=PROJECTED_AREA_GALLERY_SCHEMA,
    csv_fieldnames=('reference_area_m2', 'closed_zone_count'),
    csv_rows=({'reference_area_m2': view.reference_area_m2, 'closed_zone_count': view.closed_zone_count},),
    image_path=image_path,
  )
####
