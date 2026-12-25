from __future__ import annotations

from dataclasses import replace
import json

import pytest

from exhaust_plume.models.moc import solve_source_point_expansion_fan
from exhaust_plume.models.moc.primitives import CharacteristicState
from exhaust_plume.products import (
  ModelVisualizationLane,
  ModelVisualizationGallerySpec,
  render_model_visualization_gallery,
  standardize_moc_expansion_fan_visualization,
)


def _fan():
  source = CharacteristicState(
    x_m=1.0,
    y_m=0.2,
    theta_rad=0.0,
    mach=2.0,
    gamma=1.4,
  )
  return solve_source_point_expansion_fan(
    source,
    total_pressure_Pa=1_000_000.0,
    ambient_pressure_Pa=100_000.0,
    characteristic_count=8,
  )
####


def test_expansion_fan_visualization_retains_physical_cells_and_claim_ceiling(
  tmp_path,
) -> None:
  import matplotlib
  matplotlib.use('Agg')

  fan = _fan()
  bundle = standardize_moc_expansion_fan_visualization(
    fan,
    reference_total_temperature_K=1200.0,
    gas_constant_J_kgK=287.05,
    frame_id='fan-source-frame',
  )

  assert bundle.lane is ModelVisualizationLane.PLANAR_MOC
  assert bundle.frame_id == 'fan-source-frame'
  assert bundle.claims.production_claim_allowed is False
  assert bundle.claims.validation_level == 'RESEARCH_ONLY'
  assert bundle.diagnostics['global_coupling_verified'] is False
  assert len(bundle.fields) == 1
  field = bundle.fields[0]
  assert field.semantic == 'centered Prandtl-Meyer fan sectors'
  assert len(field.polygons_xr_m) == len(fan.cells)
  assert field.region_types == ('source_point_expansion_fan',) * len(fan.cells)
  assert field.channels['mach'] == pytest.approx(
    tuple(cell.state.mach for cell in fan.cells)
  )
  assert field.channels['total_pressure'] == pytest.approx(
    (fan.total_pressure_Pa,) * len(fan.cells)
  )
  assert all(value > 0.0 for value in field.channels['density'])
  assert all(value > 0.0 for value in field.channels['temperature'])
  assert len(bundle.sectioned_tube.sections) == len(fan.centerline_points_m)
  assert len(bundle.section_channels) == 8
  assert len(bundle.paths) == 4
  assert any('open source-expansion region' in warning for warning in bundle.warnings)

  spec = ModelVisualizationGallerySpec.for_bundle(
    bundle,
    field_id=field.field_id,
    field_channel_id='static_pressure',
    path_ids=(
      'fan-inner-boundary-characteristic-ray',
      'fan-outer-boundary-characteristic-ray',
    ),
  )
  manifest = render_model_visualization_gallery(
    bundle,
    tmp_path / 'fan-gallery',
    spec=spec,
  )
  assert (tmp_path / 'fan-gallery' / 'model_fields.png').is_file()
  payload = json.loads(
    (tmp_path / 'fan-gallery' / 'model_bundle.json').read_text(encoding='utf-8')
  )
  assert payload['fields'][0]['channels']['static_pressure']['unit'] == 'Pa'
  assert payload['fields'][0]['region_labels'] == [
    f'fan-sector-{cell.cell_index}' for cell in fan.cells
  ]
  assert manifest.source['bundle_digest_sha256'] == bundle.digest_sha256()
####


def test_expansion_fan_visualization_requires_explicit_thermodynamic_state() -> None:
  fan = _fan()
  with pytest.raises(ValueError, match='total temperature and gas constant must be positive'):
    standardize_moc_expansion_fan_visualization(
      fan,
      reference_total_temperature_K=0.0,
    )
  ####

  missing_pressure = replace(fan, total_pressure_Pa=None)
  with pytest.raises(ValueError, match='source and total-pressure lineage'):
    standardize_moc_expansion_fan_visualization(
      missing_pressure,
      reference_total_temperature_K=1200.0,
    )
  ####
####
