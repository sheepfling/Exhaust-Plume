from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.contracts.spatial import AxisymmetricZone, AxisymmetricZoneField
from exhaust_plume.contracts.visualization import (
  CanonicalAxisymmetricZoneFieldData,
  extract_canonical_visualization_data,
)
from exhaust_plume.products import (
  AXISYMMETRIC_ZONE_GALLERY_SCHEMA,
  AxisymmetricZoneGallerySpec,
  render_axisymmetric_zone_gallery,
)


def _field() -> AxisymmetricZoneField:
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
      zone_id='zone-shear',
      polygon_xr_m=np.asarray(((1.0, 0.0), (2.0, 0.0), (2.0, 0.35), (1.0, 0.2))),
      static_pressure_Pa=115_000.0,
      static_temperature_K=950.0,
      density_kgpm3=0.27,
      mach=2.8,
      phase='shear',
      cell_index=1,
    ),
  ))
####


def test_axisymmetric_zone_gallery_writes_separate_physical_views_and_lineage(
  tmp_path: Path,
  monkeypatch: pytest.MonkeyPatch,
) -> None:
  monkeypatch.setenv('MPLCONFIGDIR', str(tmp_path / 'mplconfig'))
  import matplotlib

  matplotlib.use('Agg')
  field = _field()
  data = extract_canonical_visualization_data(field)
  assert isinstance(data, CanonicalAxisymmetricZoneFieldData)
  spec = AxisymmetricZoneGallerySpec.for_data(data)

  manifest = render_axisymmetric_zone_gallery(
    field,
    tmp_path / 'zone-gallery',
    spec=spec,
  )
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))
  data_payload = json.loads(
    (tmp_path / 'zone-gallery' / 'axisymmetric_zone_field.json').read_text(
      encoding='utf-8'
    )
  )
  artifacts = {artifact['view_id']: artifact['path'] for artifact in payload['artifacts']}

  assert manifest.model_dump()['schema'] == AXISYMMETRIC_ZONE_GALLERY_SCHEMA
  assert payload['zone_field_digest_sha256'] == spec.zone_field_digest_sha256
  assert payload['zone_field']['zone_count'] == 2
  assert payload['zone_field']['source_provenance'] == (
    'not supplied by the axisymmetric-zone-field contract'
  )
  assert data_payload['axis_definition'] == field.axis_definition
  assert data_payload['zones'][0]['zone_id'] == 'zone-core'
  assert set(artifacts) == {
    'metadata.axisymmetric-zone-field',
    'zone.values',
    'zone.field.static_pressure_Pa',
    'zone.field.static_temperature_K',
    'zone.field.density_kgpm3',
    'zone.field.mach',
    'zone.phase-map',
  }
  assert all((tmp_path / 'zone-gallery' / path).is_file() for path in artifacts.values())
  with (tmp_path / 'zone-gallery' / artifacts['zone.values']).open(
    encoding='utf-8', newline=''
  ) as handle:
    rows = list(csv.DictReader(handle))
  ####
  assert [row['zone_id'] for row in rows] == ['zone-core', 'zone-shear']
  assert rows[0]['static_pressure_Pa'] == '180000.0'
  assert json.loads(rows[1]['polygon_xr_m_json']) == [
    [1.0, 0.0],
    [2.0, 0.0],
    [2.0, 0.35],
    [1.0, 0.2],
  ]
  assert 'the renderer does not revolve zones into three-dimensional plume geometry' in payload['guardrails']
####


def test_axisymmetric_zone_gallery_accepts_one_zone_and_has_json_only_mode(
  tmp_path: Path,
) -> None:
  zone = _field().zones[0]
  manifest = render_axisymmetric_zone_gallery(
    zone,
    tmp_path / 'single-zone',
    render_plots=False,
  )
  assert len(manifest.artifacts) == 2
  assert all((tmp_path / 'single-zone' / artifact.path).is_file() for artifact in manifest.artifacts)
####


def test_axisymmetric_zone_gallery_rejects_rebound_specs_and_unknown_fields(
  tmp_path: Path,
) -> None:
  field = _field()
  data = extract_canonical_visualization_data(field)
  assert isinstance(data, CanonicalAxisymmetricZoneFieldData)
  rebound = AxisymmetricZoneGallerySpec(zone_field_digest_sha256='f' * 64)
  with pytest.raises(ValueError, match='different zone-field payload'):
    render_axisymmetric_zone_gallery(
      data,
      tmp_path / 'rebound',
      spec=rebound,
      render_plots=False,
    )
  ####
  with pytest.raises(ValueError, match='display_fields must use declared zone fields'):
    AxisymmetricZoneGallerySpec(
      zone_field_digest_sha256='a' * 64,
      display_fields=('temperature',),
    )
  ####
####
