from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from exhaust_plume.contracts import (
  CanonicalSpatialLocalFieldData,
  SampleStatusCode,
  SpatialLocalFieldResult,
  canonical_digest,
  extract_canonical_visualization_data,
)
from exhaust_plume.products import (
  SpatialLocalFieldGallerySpec,
  render_product_gallery,
  render_spatial_local_field_gallery,
  write_interactive_product_gallery,
)


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / 'fixtures/contracts/spatial_local_field_result_v1.json'


def _result_with_invalid_pressure_sample() -> SpatialLocalFieldResult:
  payload = json.loads(FIXTURE.read_text(encoding='utf-8'))
  payload['channels'][0]['values'][1] = None
  payload['channels'][0]['sample_status'][1] = {
    'code': SampleStatusCode.OUTSIDE_APPLICABILITY.value,
    'message': 'point lies outside the provider field support',
    'retryable': False,
  }
  payload['channels'][0]['absolute_standard_uncertainty'][1] = None
  return SpatialLocalFieldResult.model_validate(payload)
####


def test_local_field_gallery_renders_exact_point_views_and_preserves_invalids(
  tmp_path: Path,
  monkeypatch: pytest.MonkeyPatch,
) -> None:
  monkeypatch.setenv('MPLCONFIGDIR', str(tmp_path / 'mplconfig'))
  import matplotlib

  matplotlib.use('Agg')
  result = _result_with_invalid_pressure_sample()
  data = extract_canonical_visualization_data(result)
  assert isinstance(data, CanonicalSpatialLocalFieldData)
  spec = SpatialLocalFieldGallerySpec.for_data(
    data,
    display_field_ids=('static-pressure',),
    projections=('XY', 'XZ', 'YZ'),
  )

  manifest = render_product_gallery(result, tmp_path / 'local-field', spec=spec)
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))
  spec_export = json.loads((tmp_path / 'local-field/visualization_spec.json').read_text(encoding='utf-8'))
  field_export = json.loads((tmp_path / 'local-field/spatial_local_field.json').read_text(encoding='utf-8'))
  with (tmp_path / 'local-field/spatial_local_field_points.csv').open(
    encoding='utf-8', newline=''
  ) as stream:
    rows = list(csv.DictReader(stream))
  ####

  artifact_paths = {artifact['view_id']: artifact['path'] for artifact in payload['artifacts']}
  assert payload['product'] == 'spatial-local-field'
  assert payload['source']['result_id'] == result.metadata.result_id
  assert payload['source']['request_digest_sha256'] == result.metadata.request_digest_sha256
  assert spec_export['view_spec_digest_sha256'] == spec.digest_sha256()
  assert field_export['result_digest_sha256'] == canonical_digest(result.model_dump(mode='json'))
  assert field_export['interpolation_performed_by_visualizer'] is False
  assert field_export['result']['channels'][0]['values'] == [180000.0, None]
  assert rows[1]['static-pressure.value[Pa]'] == ''
  assert rows[1]['static-pressure.status'] == 'outside_applicability'
  assert rows[1]['static-pressure.absolute_standard_uncertainty[Pa]'] == ''
  assert set(artifact_paths) == {
    'metadata.visualization-spec',
    'spatial-local-field.samples',
    'spatial-local-field.samples-table',
    'spatial-local-field.field.static-pressure.orthographic-and-query-order',
  }
  assert all((tmp_path / 'local-field' / path).is_file() for path in artifact_paths.values())
  assert 'query_order_is_not_a_time_axis_or_physical_path' in payload['guardrails']
  assert 'no_interpolation_surface_or_plume_boundary_is_inferred' in payload['guardrails']
####


def test_local_field_gallery_rejects_a_spec_bound_to_another_result(tmp_path: Path) -> None:
  result = _result_with_invalid_pressure_sample()
  data = extract_canonical_visualization_data(result)
  assert isinstance(data, CanonicalSpatialLocalFieldData)
  spec = SpatialLocalFieldGallerySpec.for_data(data)
  changed = result.model_copy(update={'points_m': ((9.0, 9.0, 9.0), (10.0, 10.0, 10.0))})
  changed_data = extract_canonical_visualization_data(changed)
  assert isinstance(changed_data, CanonicalSpatialLocalFieldData)

  with pytest.raises(ValueError, match='different result'):
    render_spatial_local_field_gallery(changed_data, tmp_path / 'mismatched', spec=spec)
  ####
####


def test_interactive_local_field_gallery_keeps_exact_points_and_sample_masks(
  tmp_path: Path,
) -> None:
  result = _result_with_invalid_pressure_sample()
  data = extract_canonical_visualization_data(result)
  assert isinstance(data, CanonicalSpatialLocalFieldData)
  spec = SpatialLocalFieldGallerySpec.for_data(
    data,
    display_field_ids=('static-pressure',),
    projections=('XY', 'XZ', 'YZ'),
  )
  path = write_interactive_product_gallery(result, tmp_path / 'local-field.html', spec=spec)
  html = path.read_text(encoding='utf-8')
  serialized = html.split('const DATA=', 1)[1].split(';\nconst SVG_NS=', 1)[0]
  payload = json.loads(serialized)

  assert payload['product'] == 'spatial-local-field'
  assert payload['source']['capability_id'] == 'plume.spatial.local-field@1'
  assert payload['source']['content_sha256'] == canonical_digest(result)
  assert payload['source']['request_digest_sha256'] == result.metadata.request_digest_sha256
  assert payload['source']['frame']['frame_id'] == result.coordinate_frame_id
  assert payload['view_spec_digest_sha256'] == spec.digest_sha256()
  assert payload['result_digest_sha256'] == canonical_digest(result.model_dump(mode='json'))
  assert payload['interpolation_performed'] is False
  assert payload['query_order_is_path_or_time'] is False
  assert payload['points_m'] == [list(point) for point in result.points_m]
  assert payload['channels'][0]['values'] == [180000.0, None]
  assert payload['channels'][0]['sample_status'][1]['code'] == 'outside_applicability'
  assert payload['channels'][0]['absolute_standard_uncertainty'][1] is None
  assert "addControl('projection','projection'" in html
  assert "addControl('exact query point','point'" in html
  assert 'drawSpatialLocalField' in html
  assert 'no connecting surface or spatial interpolation' in html
  assert 'fetch(' not in html
####


def test_interactive_local_field_gallery_rejects_a_stale_view_spec(tmp_path: Path) -> None:
  result = _result_with_invalid_pressure_sample()
  data = extract_canonical_visualization_data(result)
  assert isinstance(data, CanonicalSpatialLocalFieldData)
  spec = SpatialLocalFieldGallerySpec.for_data(data)
  changed = result.model_copy(update={'points_m': ((9.0, 9.0, 9.0), (10.0, 10.0, 10.0))})

  with pytest.raises(ValueError, match='different result'):
    write_interactive_product_gallery(changed, tmp_path / 'stale.html', spec=spec)
  ####
####
