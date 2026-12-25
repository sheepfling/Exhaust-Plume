from __future__ import annotations

import csv
import hashlib
import json
from math import pow

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput, derive_ambient_state, derive_uniform_nozzle_exit
from exhaust_plume.api import visualize_axisymmetric_zone_field, visualize_projected_area, visualize_spatial_support
from exhaust_plume.products import (
  render_axisymmetric_zone_field_gallery,
  render_projected_area_gallery,
  render_spatial_support_gallery,
)
from exhaust_plume.providers import (
  ShockCellAnalyticalConfiguration,
  ShockCellAnalyticalDefinition,
  ShockCellAnalyticalOperatingState,
  ShockCellAnalyticalProvider,
)


def _snapshot(exit_pressure_ratio: float = 1.1):
  gas = CaloricallyPerfectGas.dry_air()
  mach = 3.0
  ambient_pressure = 100_000.0
  total_pressure = ambient_pressure * exit_pressure_ratio * pow(
    1.0 + (gas.gamma - 1.0) / 2.0 * mach**2,
    gas.gamma / (gas.gamma - 1.0),
  )
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=mach,
      total_pressure_Pa=total_pressure,
      total_temperature_K=800.0,
      exit_radius_m=1.0,
    ),
    gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=ambient_pressure, temperature_K=300.0),
    gas,
  )
  provider = ShockCellAnalyticalProvider()
  session = provider.create_session(
    ShockCellAnalyticalDefinition(nozzle_radius_m=1.0),
    ShockCellAnalyticalConfiguration(maximum_construction_passes=1),
  )
  return session.snapshot(ShockCellAnalyticalOperatingState(nozzle_exit=exit_state, ambient=ambient))
####


def test_axisymmetric_zone_gallery_keeps_exact_polygons_and_hashed_lineage(tmp_path) -> None:
  snapshot = _snapshot()
  view = visualize_axisymmetric_zone_field(snapshot)
  manifest = render_axisymmetric_zone_field_gallery(view, tmp_path)

  assert manifest.provider_id == snapshot.descriptor.provider_id
  assert manifest.snapshot_id == snapshot.snapshot_id
  assert manifest.field_content_sha256 == view.source.content_sha256
  assert manifest.visualization_digest_sha256

  artifacts = {artifact.name: artifact for artifact in manifest.artifacts}
  assert set(artifacts) == {
    'axisymmetric_zone_fields.png',
    'axisymmetric_zone_field.json',
    'axisymmetric_zone_field.csv',
  }
  for name, artifact in artifacts.items():
    payload = (tmp_path / name).read_bytes()
    assert hashlib.sha256(payload).hexdigest() == artifact.sha256
    assert len(payload) == artifact.size_bytes
  ####
  assert (tmp_path / 'axisymmetric_zone_fields.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')

  exported = json.loads((tmp_path / 'axisymmetric_zone_field.json').read_text(encoding='utf-8'))
  assert exported['revolution_applied'] is False
  assert len(exported['zones']) == len(view.zones)
  with (tmp_path / 'axisymmetric_zone_field.csv').open(encoding='utf-8', newline='') as stream:
    rows = tuple(csv.DictReader(stream))
  ####
  assert len(rows) == len(view.zones)
  for row, zone in zip(rows, view.zones, strict=True):
    assert row['zone_id'] == zone.zone_id
    assert json.loads(row['polygon_xr_m_json']) == [list(point) for point in zone.polygon_xr_m]
  ####

  on_disk_manifest = json.loads((tmp_path / 'axisymmetric_zone_field_manifest.json').read_text(encoding='utf-8'))
  assert on_disk_manifest['field_content_sha256'] == view.source.content_sha256
  assert on_disk_manifest['visualization_digest_sha256'] == manifest.visualization_digest_sha256
  assert 'no revolution' in ' '.join(on_disk_manifest['guardrails'])
####


def test_axisymmetric_zone_gallery_renders_an_empty_snapshot(tmp_path) -> None:
  view = visualize_axisymmetric_zone_field(_snapshot(exit_pressure_ratio=1.0))
  manifest = render_axisymmetric_zone_field_gallery(view, tmp_path)

  assert view.zones == ()
  assert manifest.artifacts
  assert (tmp_path / 'axisymmetric_zone_fields.png').is_file()
  with (tmp_path / 'axisymmetric_zone_field.csv').open(encoding='utf-8', newline='') as stream:
    assert tuple(csv.DictReader(stream)) == ()
  ####
####


def test_spatial_support_gallery_exports_exact_orthographic_bounds(tmp_path) -> None:
  snapshot = _snapshot()
  view = visualize_spatial_support(snapshot)
  manifest = render_spatial_support_gallery(view, tmp_path)

  assert manifest.capability_id == view.source.capability_id
  assert manifest.provider_id == snapshot.descriptor.provider_id
  assert manifest.snapshot_id == snapshot.snapshot_id
  assert manifest.source_content_sha256 == view.source.content_sha256
  assert {artifact.name for artifact in manifest.artifacts} == {
    'spatial_support_aabb.png',
    'spatial_support.json',
    'spatial_support.csv',
  }
  for artifact in manifest.artifacts:
    payload = (tmp_path / artifact.name).read_bytes()
    assert hashlib.sha256(payload).hexdigest() == artifact.sha256
  ####
  exported = json.loads((tmp_path / 'spatial_support.json').read_text(encoding='utf-8'))
  assert exported['minimum_m'] == list(view.minimum_m)
  assert exported['maximum_m'] == list(view.maximum_m)
  assert len(exported['projections']) == 3
  assert 'not a plume surface' in exported['geometry_interpretation']
  with (tmp_path / 'spatial_support.csv').open(encoding='utf-8', newline='') as stream:
    rows = tuple(csv.DictReader(stream))
  ####
  assert tuple(row['plane_id'] for row in rows) == ('xy', 'xz', 'yz')
####


def test_projected_area_gallery_exports_numeric_summary_only(tmp_path) -> None:
  view = visualize_projected_area(_snapshot())
  manifest = render_projected_area_gallery(view, tmp_path)

  assert manifest.capability_id == view.source.capability_id
  assert manifest.source_content_sha256 == view.source.content_sha256
  assert {artifact.name for artifact in manifest.artifacts} == {
    'projected_area_summary.png',
    'projected_area.json',
    'projected_area.csv',
  }
  exported = json.loads((tmp_path / 'projected_area.json').read_text(encoding='utf-8'))
  assert exported['reference_area_m2'] == view.reference_area_m2
  assert exported['closed_zone_count'] == view.closed_zone_count
  assert 'no plume shape' in exported['geometry_interpretation']
  with (tmp_path / 'projected_area.csv').open(encoding='utf-8', newline='') as stream:
    rows = tuple(csv.DictReader(stream))
  ####
  assert len(rows) == 1
  assert float(rows[0]['reference_area_m2']) == view.reference_area_m2
####
