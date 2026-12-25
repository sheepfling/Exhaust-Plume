from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from exhaust_plume.contracts import (
  EngineeringFluxSectionResult,
  canonical_digest,
  extract_canonical_visualization_data,
)
from exhaust_plume.products import (
  EngineeringFluxSectionGallerySpec,
  render_engineering_flux_section_gallery,
  render_product_gallery,
  write_interactive_product_gallery,
)


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / 'fixtures' / 'contracts' / 'engineering_flux_section_result_v1.json'


def _result() -> EngineeringFluxSectionResult:
  payload = json.loads(FIXTURE.read_text(encoding='utf-8'))
  payload['request']['centerline_arclength_m'] = [0.0, 0.5, 1.0]
  payload['request']['allow_partial_results'] = True
  payload['metadata']['request_digest_sha256'] = canonical_digest(payload['request'])

  first = json.loads(json.dumps(payload['samples'][0]))
  second = json.loads(json.dumps(first))
  second['station_arclength_m'] = 0.5
  second['centerline_position_m'] = [0.5, 0.0, 0.0]
  second['section']['center_m'] = [0.5, 0.0, 0.0]
  second['section']['section_pose']['translation_m'] = [0.5, 0.0, 0.0]
  failed = {
    'station_arclength_m': 1.0,
    'centerline_position_m': None,
    'centerline_tangent': None,
    'sampling_method': None,
    'status': {
      'code': 'invalid_sample',
      'message': 'provider returned no section at this requested station',
      'retryable': False,
    },
    'section': None,
  }
  payload['samples'] = [first, second, failed]
  return EngineeringFluxSectionResult.model_validate(payload)
####


def test_flux_series_adapter_keeps_exact_result_request_and_source_lineage() -> None:
  result = _result()
  data = extract_canonical_visualization_data(result)
  payload = data.model_dump()

  assert data.result is result
  assert payload['result_digest_sha256'] == canonical_digest(result)
  assert payload['request_digest_sha256'] == result.metadata.request_digest_sha256
  assert payload['frame_id'] == result.metadata.output_frame_id
  assert payload['snapshot_time_s'] == result.metadata.snapshot.time_s
  assert payload['centerline_reference_id'] == result.request.centerline_reference_id
  assert payload['requested_stations_m'] == [0.0, 0.5, 1.0]
  assert payload['result'] == result.model_dump(mode='json')
  assert payload['visualizer_interpolation_performed'] is False
####


def test_flux_series_gallery_dispatches_exact_values_and_masks_failed_samples(
  tmp_path: Path,
  monkeypatch: pytest.MonkeyPatch,
) -> None:
  monkeypatch.setenv('MPLCONFIGDIR', str(tmp_path / 'mplconfig'))
  import matplotlib

  matplotlib.use('Agg')
  result = _result()
  spec = EngineeringFluxSectionGallerySpec.for_result(result)
  manifest = render_product_gallery(result, tmp_path / 'flux', spec=spec)
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))
  spec_export = json.loads((tmp_path / 'flux/visualization_spec.json').read_text(encoding='utf-8'))
  result_export = json.loads((tmp_path / 'flux/engineering_flux_station_series.json').read_text(encoding='utf-8'))
  with (tmp_path / 'flux/engineering_flux_station_series.csv').open(
    encoding='utf-8', newline='',
  ) as stream:
    rows = list(csv.DictReader(stream))
  ####

  artifacts = {artifact['view_id']: artifact['path'] for artifact in payload['artifacts']}
  assert manifest.product == 'engineering-flux-section'
  assert payload['source']['result_digest_sha256'] == canonical_digest(result)
  assert payload['source']['request_digest_sha256'] == result.metadata.request_digest_sha256
  assert payload['source']['snapshot_id'] == result.metadata.snapshot.snapshot_id
  assert payload['source']['time_s'] == result.metadata.snapshot.time_s
  assert payload['source']['frame_id'] == result.metadata.output_frame_id
  assert payload['source']['centerline_reference_id'] == result.request.centerline_reference_id
  assert payload['view_spec_digest_sha256'] == spec.digest_sha256()
  assert spec_export['source']['request_digest_sha256'] == result.metadata.request_digest_sha256
  assert result_export['result'] == result.model_dump(mode='json')
  assert payload['product_metadata']['status_counts'] == {'invalid_sample': 1, 'ok': 2}
  assert payload['product_metadata']['station_interpolation_performed'] is False
  assert len(rows) == 3
  assert [row['station_arclength_m'] for row in rows] == ['0', '0.5', '1']
  assert rows[0]['mass_flow_kg_s'] == '1.5'
  assert rows[0]['stagnation_enthalpy_flux_W'] == '800000'
  assert rows[2]['status_code'] == 'invalid_sample'
  assert rows[2]['status_message'] == 'provider returned no section at this requested station'
  assert rows[2]['mass_flow_kg_s'] == ''
  assert rows[2]['section_center_x'] == ''
  assert rows[2]['species_mass_flows_kg_s_json'] == ''
  assert set(artifacts) == {
    'metadata.visualization-spec',
    'engineering-flux.station-series',
    'engineering-flux.station-samples',
    'engineering-flux.source-result',
  }
  assert all((tmp_path / 'flux' / path).is_file() for path in artifacts.values())
  assert any('without_interpolation' in guardrail for guardrail in payload['guardrails'])
  assert any('failed_sample_quantities_are_masked' in guardrail for guardrail in payload['guardrails'])
####


def test_flux_gallery_rejects_a_spec_bound_to_another_result(tmp_path: Path) -> None:
  result = _result()
  spec = EngineeringFluxSectionGallerySpec.for_result(result)
  changed_payload = result.model_dump(mode='json')
  changed_payload['metadata']['result_id'] = 'different-result'
  changed = EngineeringFluxSectionResult.model_validate(changed_payload)

  with pytest.raises(ValueError, match='bound to a different result'):
    render_engineering_flux_section_gallery(changed, tmp_path / 'stale', spec=spec)
  ####
####


def test_interactive_flux_series_keeps_exact_stations_units_and_failed_gaps(
  tmp_path: Path,
) -> None:
  result = _result()
  path = write_interactive_product_gallery(result, tmp_path / 'flux-series.html')
  html = path.read_text(encoding='utf-8')
  serialized = html.split('const DATA=', 1)[1].split(';\nconst SVG_NS=', 1)[0]
  payload = json.loads(serialized)

  assert payload['product'] == 'engineering-flux-series'
  assert payload['source']['capability_id'] == 'plume.engineering.flux-section@1'
  assert payload['source']['content_sha256'] == canonical_digest(result)
  assert payload['source']['request_digest_sha256'] == result.metadata.request_digest_sha256
  assert payload['source']['snapshot_id'] == result.metadata.snapshot.snapshot_id
  assert payload['source']['frame']['frame_id'] == result.metadata.output_frame_id
  assert payload['view_spec_digest_sha256'] == EngineeringFluxSectionGallerySpec.for_result(result).digest_sha256()
  assert payload['interpolation_performed'] is False
  assert payload['missing_species_policy'] == 'masked-null-no-zero-inference'
  assert [sample['station_arclength_m'] for sample in payload['samples']] == [0.0, 0.5, 1.0]
  assert payload['samples'][2]['status']['code'] == 'invalid_sample'
  series = {item['series_id']: item for item in payload['series']}
  assert series['mass_flow_kg_s']['unit'] == 'kg/s'
  assert series['mass_flow_kg_s']['values'] == [1.5, 1.5, None]
  assert series['pressure_Pa']['values'][2] is None
  assert 'drawEngineeringFluxSeries' in html
  assert 'centerline arc length [m]' in html
  assert 'fetch(' not in html
####
