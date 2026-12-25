from __future__ import annotations

import csv
import json
import os
from pathlib import Path

from exhaust_plume.contracts import (
  SpectralRayTransferRequest,
  VersionedSpectralRayTransferResult,
  canonical_digest,
  extract_spectral_ray_transfer_data,
)
from exhaust_plume.products import (
  CanonicalSpectralRayTransferGallerySpec,
  render_product_gallery,
  write_interactive_product_gallery,
)

ROOT = Path(__file__).resolve().parents[3]


def _ray_data(*, include_uncertainty: bool = True):
  request = SpectralRayTransferRequest(
    ray_frame_id='world',
    ray_origins_m=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
    ray_directions=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    ray_t_min_m=(0.0, 0.0),
    ray_t_max_m=(10.0, 5.0),
    wavelengths_m=(2.0e-6, 4.0e-6),
  )
  fixture = json.loads((ROOT / 'fixtures/contracts/spectral_ray_transfer_with_uncertainty_v1.json').read_text(encoding='utf-8'))
  result = VersionedSpectralRayTransferResult.model_validate(fixture)
  result = result.model_copy(update={
    'metadata': result.metadata.model_copy(update={
      'request_digest_sha256': canonical_digest(request),
    }),
  })
  if not include_uncertainty:
    result = result.model_copy(update={'absolute_standard_uncertainty': None})
  ####
  return extract_spectral_ray_transfer_data(request, result)
####


def test_canonical_ray_static_gallery_renders_supplied_uncertainty_and_exact_intervals(tmp_path: Path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig')
  import matplotlib
  matplotlib.use('Agg')

  data = _ray_data()
  spec = CanonicalSpectralRayTransferGallerySpec.for_data(
    data,
    selected_ray_index=1,
    wavelength_index=1,
    projections=('XY', 'YZ'),
  )

  manifest = render_product_gallery(data, tmp_path, spec=spec)
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))
  artifacts = {artifact['view_id']: artifact['path'] for artifact in payload['artifacts']}

  assert manifest.product == 'spectral-ray-transfer'
  assert payload['product_metadata']['api_contract'] == 'canonical-v1'
  assert payload['product_metadata']['selected_ray_index'] == 1
  assert payload['product_metadata']['uncertainty_matrix_supplied'] is True
  assert payload['product_metadata']['uncertainty_sample_count'] == 2
  assert payload['view_spec']['ray_geometry'] == 'exact-requested-t-min-to-t-max-segment'
  assert all((tmp_path / path).is_file() for path in artifacts.values())

  with (tmp_path / artifacts['canonical-ray-transfer.samples']).open(newline='', encoding='utf-8') as stream:
    rows = list(csv.DictReader(stream))
  ####
  supplied = next(row for row in rows if row['ray_index'] == '1' and row['wavelength_index'] == '0')
  unavailable = next(row for row in rows if row['ray_index'] == '0' and row['wavelength_index'] == '0')
  assert supplied['absolute_standard_uncertainty_W_m2_sr_m'] == '0.20000000000000001'
  assert supplied['uncertainty_status'] == 'supplied'
  assert unavailable['absolute_standard_uncertainty_W_m2_sr_m'] == ''
  assert unavailable['uncertainty_status'] == 'not_estimated'
####


def test_canonical_ray_interactive_gallery_embeds_estimate_and_requested_segment(tmp_path: Path) -> None:
  data = _ray_data()
  spec = CanonicalSpectralRayTransferGallerySpec.for_data(data, selected_ray_index=1)
  output = write_interactive_product_gallery(data, tmp_path / 'canonical-ray.html', spec=spec)
  html = output.read_text(encoding='utf-8')
  payload_text = html.split('const DATA=', 1)[1].split(';\nconst SVG_NS', 1)[0]
  payload = json.loads(payload_text)

  selected = payload['rays'][1]
  assert selected['absolute_standard_uncertainty'] == [0.2, 0.1]
  assert selected['segment_start_m'] == [1.0, 0.0, 0.0]
  assert selected['segment_end_m'] == [1.0, 5.0, 0.0]
  assert payload['uncertainty_matrix_supplied'] is True
  assert 'segments use exact requested t intervals' in html
  assert 'value-uncertainty' in html and 'value+uncertainty' in html
  assert 'fetch(' not in html
####


def test_canonical_ray_gallery_keeps_missing_uncertainty_explicit(tmp_path: Path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig')
  import matplotlib
  matplotlib.use('Agg')

  data = _ray_data(include_uncertainty=False)
  manifest = render_product_gallery(data, tmp_path / 'static')
  output = write_interactive_product_gallery(data, tmp_path / 'interactive.html')
  html = output.read_text(encoding='utf-8')
  payload = json.loads(html.split('const DATA=', 1)[1].split(';\nconst SVG_NS', 1)[0])
  manifest_payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))

  assert manifest_payload['product_metadata']['uncertainty_matrix_supplied'] is False
  assert manifest_payload['product_metadata']['uncertainty_sample_count'] == 0
  assert 'no uncertainty estimate supplied' in html
  assert 'no uncertainty matrix supplied' in html
  assert payload['rays'][1]['absolute_standard_uncertainty'] is None
  assert payload['uncertainty_matrix_supplied'] is False
####
