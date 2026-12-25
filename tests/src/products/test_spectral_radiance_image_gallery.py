from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from exhaust_plume.contracts import (
  SpectralRadianceImageResult,
  canonical_digest,
  extract_canonical_visualization_data,
)
from exhaust_plume.products import (
  SpectralRadianceImageGallerySpec,
  render_product_gallery,
  render_spectral_radiance_image_gallery,
  write_interactive_product_gallery,
)


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / 'fixtures/contracts/spectral_radiance_image_result_v1.json'


def _image_with_invalid_pixel() -> SpectralRadianceImageResult:
  payload = json.loads(FIXTURE.read_text(encoding='utf-8'))
  payload['width_px'] = 2
  payload['source_spectral_radiance_W_m2_sr_m'][0].append([0.0, 0.0])
  payload['background_transmittance'][0].append([1.0, 1.0])
  payload['validity_mask'][0].append(False)
  payload['pixel_status'][0].append({
    'code': 'invalid_sample',
    'message': 'no ray samples map to this pixel',
    'retryable': False,
  })
  payload['ray_sample_count'][0].append(0)
  payload['pixel_collection_weight_m2_sr'][0].append(0.0)
  return SpectralRadianceImageResult.model_validate(payload)
####


def test_image_gallery_exports_separate_source_transmittance_and_validity_views(
  tmp_path: Path,
  monkeypatch: pytest.MonkeyPatch,
) -> None:
  monkeypatch.setenv('MPLCONFIGDIR', str(tmp_path / 'mplconfig'))
  import matplotlib

  matplotlib.use('Agg')
  result = _image_with_invalid_pixel()
  spec = SpectralRadianceImageGallerySpec.for_result(result)
  canonical = extract_canonical_visualization_data(result)
  assert canonical is result
  manifest = render_product_gallery(canonical, tmp_path / 'image', spec=spec)

  manifest_payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))
  data_payload = json.loads((tmp_path / 'image/spectral_radiance_image.json').read_text(encoding='utf-8'))
  view_payload = json.loads((tmp_path / 'image/visualization_spec.json').read_text(encoding='utf-8'))
  with (tmp_path / 'image/spectral_radiance_image.csv').open(
    encoding='utf-8', newline=''
  ) as stream:
    rows = list(csv.DictReader(stream))
  ####

  artifacts = {artifact['view_id']: artifact['path'] for artifact in manifest_payload['artifacts']}
  assert manifest_payload['product'] == 'spectral-radiance-image'
  assert manifest_payload['source']['content_sha256'] == canonical_digest(result)
  assert manifest_payload['source']['ray_transfer_result_id'] == result.ray_transfer_result_id
  assert manifest_payload['product_metadata']['invalid_pixel_count'] == 1
  assert view_payload['view_spec_digest_sha256'] == spec.digest_sha256()
  assert data_payload['result']['validity_mask'] == [[True, False]]
  assert data_payload['result_digest_sha256'] == canonical_digest(result)
  assert rows[0]['source_spectral_radiance_W_m2_sr_m'] == '1.3333333333333333'
  assert rows[2]['valid'] == 'false'
  assert rows[2]['source_spectral_radiance_W_m2_sr_m'] == ''
  assert rows[2]['background_transmittance'] == ''
  assert rows[2]['status_code'] == 'invalid_sample'
  assert set(artifacts) == {
    'metadata.visualization-spec',
    'spectral-radiance-image.source-map',
    'spectral-radiance-image.transmittance-map',
    'spectral-radiance-image.validity-map',
    'spectral-radiance-image.selected-spectrum',
    'spectral-radiance-image.selected-transmittance',
    'spectral-radiance-image.values',
    'spectral-radiance-image.source-result',
  }
  assert all((tmp_path / 'image' / path).is_file() for path in artifacts.values())
  assert 'detector_response_exposure_electrons_and_ADC_counts_are_not_in_this_result' in manifest_payload['guardrails']
####


def test_interactive_image_gallery_is_linked_to_exact_result_and_supports_views(
  tmp_path: Path,
) -> None:
  result = _image_with_invalid_pixel()
  path = write_interactive_product_gallery(result, tmp_path / 'image.html')
  html = path.read_text(encoding='utf-8')

  assert "DATA.product==='spectral-radiance-image'" in html
  assert 'background transmittance' in html
  assert 'pixel validity' in html
  assert 'pixel column [zero-based index]' in html
  assert 'image.source_spectral_radiance_W_m2_sr_m' in html
  assert 'DATA.source.frame?.frame_id??DATA.source.output_frame_id??null' in html
  assert canonical_digest(result) in html
  assert 'no ray samples map to this pixel' in html
####


def test_image_gallery_rejects_a_spec_bound_to_another_result(tmp_path: Path) -> None:
  result = _image_with_invalid_pixel()
  spec = SpectralRadianceImageGallerySpec.for_result(result)
  changed_payload = result.model_dump(mode='json')
  changed_payload['pixel_frame_id'] = 'changed-pixel-frame'
  changed_payload['metadata']['output_frame_id'] = 'changed-pixel-frame'
  changed = SpectralRadianceImageResult.model_validate(changed_payload)

  with pytest.raises(ValueError, match='different result'):
    render_spectral_radiance_image_gallery(changed, tmp_path / 'stale', spec=spec)
  ####
####
