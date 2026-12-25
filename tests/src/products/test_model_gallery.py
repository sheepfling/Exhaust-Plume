from __future__ import annotations

import hashlib
import csv
import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from exhaust_plume.api import AxisScale
from exhaust_plume.api.v1 import ApplicabilityStatus, GeometryClaim, VisualSection
from exhaust_plume.products import (
  MODEL_GALLERY_MANIFEST_SCHEMA,
  MODEL_GALLERY_SET_MANIFEST_SCHEMA,
  ModelVisualizationClaims,
  ModelVisualizationGallerySpec,
  ModelVisualizationLane,
  ModelVisualChannel,
  ModelVisualField,
  ModelVisualPath,
  StandardizedModelVisualization,
  render_model_visualization_gallery,
  render_model_visualization_gallery_set,
)
from exhaust_plume.providers.prescribed_visual import PrescribedVisualDefinition


def _bundle() -> StandardizedModelVisualization:
  sections = tuple(
    VisualSection(
      arc_length_m=float(index),
      center_m=(float(index), 0.0, 0.0),
      section_to_output_xyzw=(0.0, 0.0, 0.0, 1.0),
      radius_major_m=0.5 + 0.1 * index,
      radius_minor_m=0.4 + 0.1 * index,
    )
    for index in range(3)
  )
  channel = ModelVisualChannel(
    channel_id='mach',
    semantic='display Mach number',
    unit='1',
    values=(3.0, 2.5, 2.0),
    uncertainties=(0.1, None, 0.2),
  )
  return StandardizedModelVisualization(
    lane=ModelVisualizationLane.BASIC_SHOCK_CELL,
    model_id='gallery-test-model',
    model_version='1.0.0',
    source_status='converged',
    applicability_status=ApplicabilityStatus.INSIDE,
    applicability_reasons=(),
    claims=ModelVisualizationClaims(
      model_fidelity='ENGINEERING_APPROXIMATE',
      validation_level='UNIT_TESTED',
      geometry_claim=GeometryClaim.ENGINEERING_APPROXIMATE,
      production_claim_allowed=False,
      claim_notes=('gallery fixture only',),
    ),
    sectioned_tube=PrescribedVisualDefinition(
      frame_id='source-local',
      sections=sections,
      channels={'mach': channel.values},
    ),
    section_channels=(channel,),
    paths=(ModelVisualPath(
      path_id='shock-boundary',
      semantic='declared shock boundary',
      points_m=((0.0, 0.5, 0.0), (1.0, 0.7, 0.0), (2.0, 0.9, 0.0)),
    ),),
    fields=(ModelVisualField(
      field_id='cells',
      semantic='declared model cells',
      polygons_xr_m=(
        ((0.0, 0.0), (1.0, 0.0), (0.5, 0.6)),
        ((1.0, 0.0), (2.0, 0.0), (1.5, 0.8)),
      ),
      channels={'mach': (2.8, 2.2)},
      channel_units={'mach': '1'},
      channel_semantics={'mach': 'cell Mach number'},
      channel_uncertainties={'mach': (0.05, None)},
      region_types=('core', 'shock-cell'),
      region_labels=('fixture-core', 'fixture-cell-1'),
    ),),
    diagnostics={'cell_count': 2, 'production_claim_allowed': False},
    warnings=('fixture warning',),
  )
####


def test_model_gallery_writes_bundle_bound_views_and_metadata(tmp_path: Path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig')
  import matplotlib
  matplotlib.use('Agg')

  bundle = _bundle()
  spec = ModelVisualizationGallerySpec.for_bundle(
    bundle,
    view_kind='model.field-inspector',
    station_index=1,
    field_id='cells',
    field_channel_id='mach',
    path_ids=('shock-boundary',),
    x_scale=AxisScale.LINEAR,
    spatial_bounds_m=((-0.6, 3.0), (-1.0, 1.0), (-1.0, 1.0)),
  )
  manifest = render_model_visualization_gallery(bundle, tmp_path / 'gallery', spec=spec)
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))

  assert manifest.schema == MODEL_GALLERY_MANIFEST_SCHEMA
  assert manifest.lane_id == 'shock-cell-basic-v1'
  assert payload['spec_digest_sha256'] == spec.digest_sha256()
  assert payload['spec']['spatial_bounds_m'] == [
    [-0.6, 3.0],
    [-1.0, 1.0],
    [-1.0, 1.0],
  ]
  assert payload['spec']['axial_station_fractions'] == [0.25, 0.5, 0.75]
  assert payload['source']['bundle_digest_sha256'] == bundle.digest_sha256()
  assert payload['source']['claims']['production_claim_allowed'] is False
  assert json.loads(
    (tmp_path / 'gallery' / 'model_bundle.json').read_text(encoding='utf-8')
  )['section_channels'][0]['uncertainties'] == [0.1, None, 0.2]
  assert json.loads(
    (tmp_path / 'gallery' / 'model_bundle.json').read_text(encoding='utf-8')
  )['fields'][0]['channels']['mach']['uncertainties'] == [0.05, None]
  assert {artifact['view_id'] for artifact in payload['artifacts']} >= {
    'metadata.model-bundle',
    'metadata.model-gallery-spec',
    'model.station-inspector',
    'model.overview',
    'model.projections',
    'model.channels',
    'model.fields',
    'model.axial-slices',
    'model.axial-slice-values',
    'model.regions',
    'model.field-uncertainty',
    'model.diagnostics-and-claims',
  }
  assert all((tmp_path / 'gallery' / artifact['path']).exists() for artifact in payload['artifacts'])
  regions = next(
    artifact for artifact in payload['artifacts']
    if artifact['view_id'] == 'model.regions'
  )
  assert (tmp_path / 'gallery' / regions['path']).name == 'model_regions.png'
  slice_values = next(
    artifact for artifact in payload['artifacts']
    if artifact['view_id'] == 'model.axial-slice-values'
  )
  with (tmp_path / 'gallery' / slice_values['path']).open(
    encoding='utf-8', newline=''
  ) as stream:
    slice_rows = list(csv.DictReader(stream))
  ####
  assert [row['station_index'] for row in slice_rows] == ['0', '1', '2']
  assert [float(row['station_x_m']) for row in slice_rows] == [0.5, 1.0, 1.5]
  assert [row['value'] for row in slice_rows] == ['2.8', '', '2.2']
  assert slice_rows[0]['uncertainty'] == '0.05'
  assert slice_rows[1]['polygon_index'] == ''
  assert slice_rows[1]['validity_status'] == 'no_region_intersection'
  assert [row['validity_status'] for row in slice_rows] == [
    'valid',
    'no_region_intersection',
    'valid',
  ]
  assert json.loads((tmp_path / 'gallery' / 'model_bundle.json').read_text(encoding='utf-8'))['lane_id'] == 'shock-cell-basic-v1'
  station = json.loads(
    (tmp_path / 'gallery' / 'model_station_inspector.json').read_text(encoding='utf-8')
  )
  assert station['station_index'] == 1
  assert station['section_channels'][0]['channel_id'] == 'mach'
  assert station['section_channels'][0]['uncertainty'] is None
  assert station['claims']['production_claim_allowed'] is False
####


def test_model_gallery_can_export_json_without_plot_dependency(tmp_path: Path) -> None:
  bundle = _bundle()
  manifest = render_model_visualization_gallery(bundle, tmp_path / 'json-only', render_plots=False)
  assert {artifact.view_id for artifact in manifest.artifacts} == {
    'metadata.model-bundle', 'metadata.model-gallery-spec', 'model.field-samples', 'model.station-inspector',
  }
  assert all((tmp_path / 'json-only' / artifact.path).exists() for artifact in manifest.artifacts)
####


def test_model_gallery_set_renders_exactly_one_independent_bundle_per_lane(tmp_path: Path) -> None:
  bundles = tuple(replace(_bundle(), lane=lane) for lane in ModelVisualizationLane)
  manifest = render_model_visualization_gallery_set(
    bundles,
    tmp_path / 'all-five',
    render_plots=False,
  )
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))

  assert manifest.schema == MODEL_GALLERY_SET_MANIFEST_SCHEMA
  assert payload['lane_count'] == 5
  assert payload['lane_ids'] == [lane.value for lane in ModelVisualizationLane]
  assert payload['comparison_intake']['status'] == 'contract-ready-provider-data-pending'
  assert payload['comparison_intake']['series_schema'] == 'exhaust-plume.visual-feature-series@1'
  assert payload['comparison_intake']['comparison_operator_id'] == 'op.visual.feature-series.no-extrapolation-v1'
  assert payload['comparison_intake']['lane_count'] == 5
  assert 'coordinate_frame_id' in payload['comparison_intake']['required_series_metadata']
  assert len({lane['bundle_digest_sha256'] for lane in payload['lanes']}) == 5
  assert all(
    (tmp_path / 'all-five' / lane['manifest_path']).exists()
    for lane in payload['lanes']
  )
  assert all(
    all((tmp_path / 'all-five' / artifact['path']).exists() for artifact in lane['artifacts'])
    for lane in payload['lanes']
  )
  assert any('independently rendered bundle' in guardrail for guardrail in payload['guardrails'])
####


def test_model_gallery_set_rejects_missing_or_rebound_lanes(tmp_path: Path) -> None:
  bundle = _bundle()
  with pytest.raises(ValueError, match='exactly the five model lanes'):
    render_model_visualization_gallery_set((bundle,), tmp_path / 'missing', render_plots=False)
  ####
  with pytest.raises(ValueError, match='does not match bundle lane'):
    render_model_visualization_gallery_set(
      {ModelVisualizationLane.CURVED_INTEGRAL: bundle},
      tmp_path / 'rebound',
      render_plots=False,
    )
  ####
####


@pytest.mark.parametrize('lane', ModelVisualizationLane)
def test_model_gallery_accepts_each_declared_model_lane(lane: ModelVisualizationLane, tmp_path: Path) -> None:
  bundle = replace(_bundle(), lane=lane)
  manifest = render_model_visualization_gallery(
    bundle,
    tmp_path / lane.value,
    render_plots=False,
  )
  assert manifest.lane_id == lane.value
  assert manifest.source['bundle_digest_sha256'] == bundle.digest_sha256()
####


def test_model_gallery_rejects_rebound_and_unknown_field_or_path(tmp_path: Path) -> None:
  bundle = _bundle()
  with pytest.raises(ValueError, match='different bundle'):
    render_model_visualization_gallery(
      bundle,
      tmp_path,
      spec=ModelVisualizationGallerySpec(
        bundle_digest_sha256='f' * 64,
      ),
      render_plots=False,
    )
  ####
  with pytest.raises(KeyError, match='unknown field_id'):
    render_model_visualization_gallery(
      bundle,
      tmp_path / 'bad-field',
      spec=ModelVisualizationGallerySpec.for_bundle(bundle, field_id='missing'),
      render_plots=False,
    )
  ####
  with pytest.raises(KeyError, match='unknown model visualization path'):
    render_model_visualization_gallery(
      bundle,
      tmp_path / 'bad-path',
      spec=ModelVisualizationGallerySpec.for_bundle(bundle, path_ids=('missing',)),
      render_plots=False,
    )
  ####
####


def test_model_gallery_spatial_bounds_are_serialized_and_enclose_geometry() -> None:
  bundle = _bundle()
  bounds = ((-0.6, 3.0), (-1.0, 1.0), (-1.0, 1.0))
  spec = ModelVisualizationGallerySpec.for_bundle(
    bundle,
    spatial_bounds_m=bounds,
  )

  assert spec.model_dump()['spatial_bounds_m'] == [list(axis) for axis in bounds]
  spec.validate_for_bundle(bundle)

  cropped = ModelVisualizationGallerySpec.for_bundle(
    bundle,
    spatial_bounds_m=((-0.4, 3.0), (-1.0, 1.0), (-1.0, 1.0)),
  )
  with pytest.raises(ValueError, match='must enclose all bundle geometry'):
    cropped.validate_for_bundle(bundle)
  ####
####


@pytest.mark.parametrize(
  'fractions',
  (
    (),
    (0.0, 0.5),
    (0.5, 1.0),
    (0.25, 0.25),
    (float('nan'), 0.5),
  ),
)
def test_model_gallery_rejects_invalid_axial_station_fractions(
  fractions: tuple[float, ...],
) -> None:
  with pytest.raises(ValueError, match='axial_station_fractions'):
    ModelVisualizationGallerySpec.for_bundle(
      _bundle(),
      axial_station_fractions=fractions,
    )
  ####
####


@pytest.mark.parametrize(
  'bounds',
  (
    ((0.0, 1.0), (0.0, 0.0), (0.0, 1.0)),
    ((0.0, float('nan')), (0.0, 1.0), (0.0, 1.0)),
    ((0.0, 1.0), (0.0, 1.0)),
  ),
)
def test_model_gallery_rejects_invalid_spatial_bounds(bounds: tuple[object, ...]) -> None:
  with pytest.raises(ValueError, match='three finite increasing intervals'):
    ModelVisualizationGallerySpec.for_bundle(
      _bundle(),
      spatial_bounds_m=bounds,
    )
  ####
####


def test_model_gallery_set_renders_one_contract_fixture_per_lane(tmp_path: Path) -> None:
  bundles = tuple(replace(_bundle(), lane=lane) for lane in ModelVisualizationLane)
  manifest = render_model_visualization_gallery_set(
    bundles,
    tmp_path / 'all-five',
  )
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))

  assert manifest.schema == MODEL_GALLERY_SET_MANIFEST_SCHEMA
  assert payload['lane_count'] == 5
  assert payload['lane_ids'] == [lane.value for lane in ModelVisualizationLane]
  assert payload['comparison_intake']['status'] == 'contract-ready-provider-data-pending'
  assert payload['comparison_intake']['series_schema'] == 'exhaust-plume.visual-feature-series@1'
  assert payload['comparison_intake']['comparison_operator_id'] == 'op.visual.feature-series.no-extrapolation-v1'
  assert payload['comparison_intake']['lane_count'] == 5
  assert 'coordinate_frame_id' in payload['comparison_intake']['required_series_metadata']
  assert len({lane['bundle_digest_sha256'] for lane in payload['lanes']}) == 5
  assert all(
    (tmp_path / 'all-five' / lane['manifest_path']).exists()
    for lane in payload['lanes']
  )
  assert all(
    all(
      (tmp_path / 'all-five' / artifact['path']).exists()
      and hashlib.sha256(
        (tmp_path / 'all-five' / artifact['path']).read_bytes()
      ).hexdigest() == artifact['sha256']
      for artifact in lane['artifacts']
    )
    for lane in payload['lanes']
  )
  assert all(len(lane['artifacts']) == 13 for lane in payload['lanes'])
  assert all(
    {artifact['view_id'] for artifact in lane['artifacts']} >= {
      'metadata.model-bundle',
      'metadata.model-gallery-spec',
      'model.field-samples',
      'model.overview',
      'model.projections',
      'model.channels',
      'model.fields',
    }
    for lane in payload['lanes']
  )
  assert any('independently rendered bundle' in guardrail for guardrail in payload['guardrails'])
####
