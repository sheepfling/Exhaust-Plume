from __future__ import annotations

import json
from pathlib import Path
import re

import numpy as np
import pytest

from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.contracts.spatial import AxisymmetricZone, AxisymmetricZoneField
from exhaust_plume.contracts.spatial_v1 import AxisymmetricZoneFieldResult
from exhaust_plume.contracts.visualization import extract_canonical_visualization_data
from exhaust_plume.products import (
  AxisymmetricZoneGallerySpec,
  render_capability_gallery,
  render_product_gallery,
  write_interactive_product_gallery,
)


def _raw_field() -> AxisymmetricZoneField:
  return AxisymmetricZoneField(zones=(
    AxisymmetricZone(
      zone_id='zone-core',
      polygon_xr_m=np.asarray(((0.0, 0.0), (1.0, 0.0), (1.0, 0.2), (0.0, 0.2))),
      static_pressure_Pa=180_000.0,
      static_temperature_K=1200.0,
      density_kgpm3=0.4,
      mach=2.1,
      phase='core',
      cell_index=0,
    ),
    AxisymmetricZone(
      zone_id='zone-shock',
      polygon_xr_m=np.asarray(((1.0, 0.0), (2.0, 0.0), (2.0, 0.35), (1.0, 0.2))),
      static_pressure_Pa=220_000.0,
      static_temperature_K=1350.0,
      density_kgpm3=0.5,
      mach=1.8,
      phase='shock',
      cell_index=1,
      shock_angle_rad=0.347,
      turn_angle_rad=0.0106,
    ),
  ))
####


def _payload_from_html(html: str) -> dict[str, object]:
  match = re.search(r'const DATA=(.*?);\nconst SVG_NS=', html, re.DOTALL)
  assert match is not None
  return json.loads(match.group(1))
####


def test_interactive_zone_gallery_retains_exact_raw_zones_and_exports(
  tmp_path: Path,
) -> None:
  path = write_interactive_product_gallery(_raw_field(), tmp_path / 'zones.html')
  html = path.read_text(encoding='utf-8')
  payload = _payload_from_html(html)

  assert payload['product'] == 'axisymmetric-zone-field'
  assert payload['source']['source_metadata_available'] is False
  assert payload['source']['result_id'] is None
  assert payload['source']['frame']['frame_id'] is None
  assert payload['interpolation_performed'] is False
  assert payload['revolution_performed'] is False
  assert payload['zones'][0]['polygon_xr_m'] == [
    [0.0, 0.0], [1.0, 0.0], [1.0, 0.2], [0.0, 0.2],
  ]
  assert payload['zones'][1]['shock_angle_rad'] == 0.347
  assert [field['field_id'] for field in payload['fields']] == [
    'static_pressure_Pa', 'static_temperature_K', 'density_kgpm3', 'mach',
    'shock_angle_rad', 'turn_angle_rad', 'phase',
  ]
  assert 'data-zone-index' in html
  # Long, thin regions occupy only a fraction of the panel's height.
  # Both axes must use the same metric transform as the polygon vertices.
  assert 'gx=toX(axial)' in html
  assert 'gy=toY(radius)' in html
  assert 'bottom=toY(rMin),right=toX(xMax)' in html
  assert 'Export exact zone data JSON' in html
  assert 'Export exact zone values CSV' in html
  assert 'role="status" aria-live="polite"' in html
  assert '#identity{display:block;overflow-wrap:anywhere;}' in html
  assert "selectionBox.classList.add('zone-selection')" in html
  assert 'zone-inspector' in html
  assert 'Selected quantity' in html
  assert 'Static pressure' in html
  assert 'Static temperature' in html
  assert 'Shock angle' in html
  assert 'Exact polygon vertices (x, r) [m]' in html
  assert 'source metadata unavailable' in html
  assert 'no between-zone interpolation or 3-D revolution' in html
####


def test_interactive_zone_gallery_binds_source_result_and_spec(
  tmp_path: Path,
) -> None:
  fixture = Path('fixtures/contracts/axisymmetric_zone_field_result_v1.json')
  result = AxisymmetricZoneFieldResult.model_validate_json(fixture.read_text(encoding='utf-8'))
  data = extract_canonical_visualization_data(result)
  spec = AxisymmetricZoneGallerySpec.for_data(data)

  path = write_interactive_product_gallery(
    result,
    tmp_path / 'source-bound-zones.html',
    spec=spec,
  )
  payload = _payload_from_html(path.read_text(encoding='utf-8'))

  assert payload['source']['source_metadata_available'] is True
  assert payload['source']['result_id'] == 'fixture-zone-field-result'
  assert payload['source']['snapshot_id'] == 'fixture-snapshot-1'
  assert payload['source']['frame']['frame_id'] == 'world'
  assert payload['source']['content_sha256'] == canonical_digest(result)
  assert payload['view_spec_digest_sha256'] == spec.digest_sha256()
  assert payload['zone_field_digest_sha256'] == spec.zone_field_digest_sha256
  assert payload['zones'][1]['region_label'] == 'Centerline compression'
  assert payload['zones'][1]['shock_angle_rad'] is not None
####


def test_interactive_zone_gallery_rejects_a_stale_view_spec(
  tmp_path: Path,
) -> None:
  field = _raw_field()
  stale_spec = AxisymmetricZoneGallerySpec(zone_field_digest_sha256='0' * 64)

  with pytest.raises(ValueError, match='different zone-field payload'):
    write_interactive_product_gallery(
      field,
      tmp_path / 'stale.html',
      spec=stale_spec,
    )
  ####
####


def test_shared_static_dispatch_routes_zone_result_and_canonical_data(
  tmp_path: Path,
  monkeypatch: pytest.MonkeyPatch,
) -> None:
  monkeypatch.setenv('MPLCONFIGDIR', str(tmp_path / 'mplconfig'))
  import matplotlib

  matplotlib.use('Agg')
  fixture = Path('fixtures/contracts/axisymmetric_zone_field_result_v1.json')
  result = AxisymmetricZoneFieldResult.model_validate_json(fixture.read_text(encoding='utf-8'))
  data = extract_canonical_visualization_data(result)
  spec = AxisymmetricZoneGallerySpec.for_data(data)

  result_manifest = render_product_gallery(
    result,
    tmp_path / 'result-gallery',
    spec=spec,
  )
  canonical_manifest = render_capability_gallery(
    data,
    tmp_path / 'canonical-gallery',
    spec=spec,
  )

  assert result_manifest.model_dump()['schema'] == 'plume.visualization.axisymmetric-zone-gallery@1'
  assert canonical_manifest.model_dump()['schema'] == 'plume.visualization.axisymmetric-zone-gallery@1'
  assert result_manifest.zone_field['data_digest_sha256'] == spec.zone_field_digest_sha256
  assert canonical_manifest.zone_field['source_provenance']['result_id'] == 'fixture-zone-field-result'
####
