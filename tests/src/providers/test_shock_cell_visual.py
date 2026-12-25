from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import pytest

from exhaust_plume import (
  AmbientInput,
  CaloricallyPerfectGas,
  NozzleExitInput,
  VISUAL_SECTIONED_TUBE_V1,
  VisualSampling,
  VisualSectionedTubeRequest,
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.contracts import (
  GeometryClaim,
  Pose,
  MODEL_LANE_VISUALIZATION_CAPABILITY,
  MODEL_LANE_VISUALIZATION_V1,
  ModelLaneVisualizationRequest,
  AxisymmetricZoneFieldRequest,
  ProjectedAreaRequest,
  SPATIAL_AXISYMMETRIC_ZONE_FIELD_CAPABILITY,
  SPATIAL_AXISYMMETRIC_ZONE_FIELD_V1,
  SPATIAL_LOCAL_FIELD_CAPABILITY,
  SPATIAL_LOCAL_FIELD_V1,
  SPATIAL_PROJECTED_AREA_CAPABILITY,
  SPATIAL_PROJECTED_AREA_V1,
  SPATIAL_SUPPORT_CAPABILITY,
  SPATIAL_SUPPORT_V1,
  SpatialSupportRequest,
  SpatialLocalFieldRequest,
  VISUAL_SECTIONED_TUBE_CAPABILITY,
  canonical_digest,
  extract_canonical_visualization_data,
  get_supporting_capability_spec,
)
from exhaust_plume.contracts.errors import (
  InvalidProductRequestError,
  OperatingStateDomainError,
  ProviderClosedError,
  UnsupportedProductVersionError,
  UnsupportedProductCapabilityError,
)
from exhaust_plume.models.shock_cells import solve_shock_cells
from exhaust_plume.products import render_axisymmetric_zone_gallery
from exhaust_plume.products.model_visualization import standardize_model_visualization
from src.providers.model_lane_assertions import assert_model_lane_matches_bundle
from exhaust_plume.providers import (
  ShockCellVisualConfiguration,
  ShockCellVisualDefinition,
  ShockCellVisualOperatingState,
  ShockCellVisualProvider,
)

ROOT = Path(__file__).resolve().parents[3]
_POSE = Pose(
  frame_id='world',
  translation_m=(0.0, 0.0, 0.0),
  rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
)


def _state(exit_to_ambient_pressure_ratio: float):
  values = json.loads(
    (ROOT / 'tests/fixtures/physics/first_mvp_regression_v1.json').read_text(encoding='utf-8')
  )['gas']
  gas = CaloricallyPerfectGas.dry_air(gamma=values['gamma'])
  factor = 1.0 + (gas.gamma - 1.0) * values['mach']**2 / 2.0
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=values['mach'],
      total_pressure_Pa=values['ambient_pressure_Pa'] * exit_to_ambient_pressure_ratio * factor**(
        gas.gamma / (gas.gamma - 1.0)
      ),
      total_temperature_K=values['total_temperature_K'],
      exit_radius_m=values['exit_radius_m'],
    ),
    gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(
      pressure_Pa=values['ambient_pressure_Pa'],
      temperature_K=values['ambient_temperature_K'],
    ),
    gas,
  )
  return exit_state, ambient
####


def _request(*, maximum_axial_extent_m: float | None = 8.0) -> VisualSectionedTubeRequest:
  return VisualSectionedTubeRequest(
    output_frame_id='straight-axisymmetric-xr',
    sampling=VisualSampling(
      maximum_section_count=16,
      maximum_axial_extent_m=maximum_axial_extent_m,
    ),
    requested_channels=('core_radius_fraction', 'opacity_weight'),
  )
####


def _snapshot(ratio: float):
  exit_state, ambient = _state(ratio)
  session = ShockCellVisualProvider().create_session(
    definition=ShockCellVisualDefinition(nozzle_radius_m=1.0),
  )
  snapshot = session.create_snapshot(
    time_s=0.0,
    source_pose=_POSE,
    dynamic_state={'nozzle_exit': exit_state},
    ambient_state={'ambient': ambient},
  )
  return session, snapshot
####


def test_shock_cell_visual_provider_advertises_visual_and_spatial_capabilities() -> None:
  provider = ShockCellVisualProvider()
  assert provider.descriptor.supported_capabilities == (
    VISUAL_SECTIONED_TUBE_CAPABILITY,
    MODEL_LANE_VISUALIZATION_CAPABILITY,
    SPATIAL_LOCAL_FIELD_CAPABILITY,
    SPATIAL_AXISYMMETRIC_ZONE_FIELD_CAPABILITY,
    SPATIAL_SUPPORT_CAPABILITY,
    SPATIAL_PROJECTED_AREA_CAPABILITY,
  )
  assert provider.descriptor.provider_id == 'plume.shock-cell-analytical'
####


def test_basic_shock_cell_provider_samples_its_retained_model_lane_field() -> None:
  _, snapshot = _snapshot(1.2)
  model_lane = snapshot.evaluate(
    MODEL_LANE_VISUALIZATION_V1,
    ModelLaneVisualizationRequest(visual_request=_request()),
  )
  field = model_lane.fields[0]
  channel_id = next(iter(field.channels))
  polygon = field.polygons_xr_m[0]
  point = (
    sum(vertex[0] for vertex in polygon) / len(polygon),
    sum(vertex[1] for vertex in polygon) / len(polygon),
    0.0,
  )
  request = SpatialLocalFieldRequest(
    coordinate_frame_id=model_lane.metadata.output_frame_id,
    points_m=(point,),
    field_ids=(f'{field.field_id}/{channel_id}',),
  )

  assert snapshot.supports(SPATIAL_LOCAL_FIELD_CAPABILITY)
  local_field = snapshot.evaluate(SPATIAL_LOCAL_FIELD_V1, request)

  assert local_field.metadata.snapshot == snapshot.metadata
  assert local_field.metadata.provenance.provider_id == model_lane.metadata.provenance.provider_id
  assert local_field.metadata.provenance.parent_result_ids
  assert local_field.channels[0].values[0] is not None
####


def test_shock_cell_supporting_results_keep_exact_snapshot_and_basic_lane_claims() -> None:
  _, snapshot = _snapshot(1.2)
  support_request = SpatialSupportRequest()
  area_request = ProjectedAreaRequest()
  zone_request = AxisymmetricZoneFieldRequest()
  model_lane_request = ModelLaneVisualizationRequest(visual_request=_request())

  assert get_supporting_capability_spec(SPATIAL_SUPPORT_CAPABILITY) is SPATIAL_SUPPORT_V1
  assert get_supporting_capability_spec(SPATIAL_PROJECTED_AREA_CAPABILITY) is SPATIAL_PROJECTED_AREA_V1
  assert (
    get_supporting_capability_spec(SPATIAL_AXISYMMETRIC_ZONE_FIELD_CAPABILITY)
    is SPATIAL_AXISYMMETRIC_ZONE_FIELD_V1
  )

  support = snapshot.evaluate(SPATIAL_SUPPORT_V1, support_request)
  area = snapshot.evaluate(SPATIAL_PROJECTED_AREA_V1, area_request)
  zones = snapshot.evaluate(SPATIAL_AXISYMMETRIC_ZONE_FIELD_V1, zone_request)
  model_lane = snapshot.evaluate(MODEL_LANE_VISUALIZATION_V1, model_lane_request)

  assert support.metadata.snapshot == snapshot.metadata
  assert support.metadata.request_digest_sha256 == canonical_digest(support_request)
  assert support.metadata.output_frame_id == 'straight-axisymmetric-xr'
  assert support.is_conservative is True
  assert support.plume_frame_aabb_max_m[0] > 0.0
  assert support.metadata.claims.geometry.value == 'engineering_approximate'
  assert support.metadata.claims.radiation.value == 'not_applicable'
  assert 'not a physical 3D boundary' in support.metadata.warnings[1]
  support_view = extract_canonical_visualization_data(support)
  assert support_view.source_context.metadata == support.metadata

  assert area.metadata.snapshot == snapshot.metadata
  assert area.metadata.request_digest_sha256 == canonical_digest(area_request)
  assert area.reference_area_m2 == pytest.approx(3.141592653589793)
  assert area.closed_zone_count > 0
  assert 'not view-direction dependent' in area.metadata.warnings[0]
  area_view = extract_canonical_visualization_data(area)
  assert area_view.source_context.metadata == area.metadata

  assert zones.metadata.snapshot == snapshot.metadata
  assert zones.metadata.request_digest_sha256 == canonical_digest(zone_request)
  assert zones.metadata.output_frame_id == 'straight-axisymmetric-xr'
  assert zones.metadata.provenance.model_lineage_id == 'shock-cell-basic-v1'
  assert zones.metadata.claims.geometry.value == 'engineering_approximate'
  assert zones.metadata.claims.radiation.value == 'not_applicable'
  assert len(zones.zones) > 0
  assert any(zone.region_type is not None and zone.region_label is not None for zone in zones.zones)
  assert any(zone.shock_angle_rad is not None for zone in zones.zones)
  zone_view = extract_canonical_visualization_data(zones)
  assert zone_view.source_context.metadata == zones.metadata
  assert tuple(zone.polygon_xr_m for zone in zone_view.zones) == tuple(
    tuple((float(point[0]), float(point[1])) for point in zone.polygon_xr_m)
    for zone in zones.zones
  )
  assert model_lane.metadata.snapshot == snapshot.metadata
  assert model_lane.metadata.request_digest_sha256 == canonical_digest(model_lane_request)
  assert model_lane.sectioned_tube.metadata.snapshot == snapshot.metadata
  assert model_lane.sectioned_tube.metadata.request_digest_sha256 == canonical_digest(_request())
  assert model_lane.lane_id.value == 'shock-cell-basic-v1'
  assert model_lane.claims.production_claim_allowed is False
  assert len(model_lane.fields) == 1
  assert model_lane.fields[0].polygons_xr_m == tuple(zone.polygon_xr_m for zone in zones.zones)

  inconsistent_claims = model_lane.model_dump(mode='python')
  inconsistent_claims['claims']['model_fidelity'] = 'VALIDATED'
  inconsistent_claims['claims']['validation_level'] = 'VALIDATED'
  inconsistent_claims['claims']['geometry_claim'] = GeometryClaim.VALIDATED
  inconsistent_claims['claims']['production_claim_allowed'] = True
  with pytest.raises(ValueError, match='geometry claim must match canonical result metadata'):
    type(model_lane).model_validate(inconsistent_claims)
  ####

  with pytest.raises(ValueError):
    SpatialSupportRequest(unexpected='value')
  ####
  with pytest.raises(UnsupportedProductVersionError):
    get_supporting_capability_spec('plume.spatial.support@2')
  ####
####


def test_source_bound_zone_result_matches_raw_solver_visualization_and_gallery(
  tmp_path: Path,
) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig-zone-result')
  import matplotlib

  matplotlib.use('Agg', force=True)
  exit_state, ambient = _state(1.2)
  operating_state = ShockCellVisualOperatingState(
    nozzle_exit=exit_state,
    ambient=ambient,
    time_s=0.0,
  )
  configuration = ShockCellVisualConfiguration()
  solution = solve_shock_cells(configuration.solver_config(operating_state))
  raw_field = standardize_model_visualization(solution).fields[0]

  _, snapshot = _snapshot(1.2)
  visual_request = _request()
  model_lane_request = ModelLaneVisualizationRequest(visual_request=visual_request)
  model_lane = snapshot.evaluate(MODEL_LANE_VISUALIZATION_V1, model_lane_request)
  expected_bundle = standardize_model_visualization(
    solution,
    lane='shock-cell-basic-v1',
    frame_id=visual_request.output_frame_id,
    section_count=visual_request.sampling.maximum_section_count,
    maximum_axial_extent_m=visual_request.sampling.maximum_axial_extent_m,
  )
  zone_result = snapshot.evaluate(
    SPATIAL_AXISYMMETRIC_ZONE_FIELD_V1,
    AxisymmetricZoneFieldRequest(),
  )
  zone_data = extract_canonical_visualization_data(zone_result)
  assert_model_lane_matches_bundle(model_lane, expected_bundle)

  assert tuple(zone.polygon_xr_m for zone in zone_data.zones) == raw_field.polygons_xr_m
  assert tuple(zone.region_type for zone in zone_data.zones) == raw_field.region_types
  assert tuple(zone.region_label for zone in zone_data.zones) == raw_field.region_labels
  assert tuple(zone.static_pressure_Pa for zone in zone_data.zones) == raw_field.channels['pressure']
  assert tuple(zone.static_temperature_K for zone in zone_data.zones) == raw_field.channels['temperature']
  assert tuple(zone.density_kgpm3 for zone in zone_data.zones) == raw_field.channels['density']
  assert tuple(zone.mach for zone in zone_data.zones) == raw_field.channels['mach']
  assert tuple(zone.shock_angle_rad for zone in zone_data.zones) == raw_field.channels['shock_angle_rad']
  assert tuple(zone.turn_angle_rad for zone in zone_data.zones) == raw_field.channels['turn_angle_rad']

  manifest = render_axisymmetric_zone_gallery(zone_result, tmp_path / 'source-bound-zone-gallery')
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))
  artifacts = {item['view_id']: item['path'] for item in payload['artifacts']}
  assert payload['zone_field']['source_provenance']['metadata'] == zone_result.metadata.model_dump(mode='json')
  assert 'zone.field.shock_angle_rad' in artifacts
  assert 'zone.field.turn_angle_rad' in artifacts
  assert 'zone.phase-map' in artifacts
  gallery_data = json.loads(
    (tmp_path / 'source-bound-zone-gallery' / artifacts['metadata.axisymmetric-zone-field'])
    .read_text(encoding='utf-8')
  )
  assert gallery_data['zones'][0]['region_type'] == zone_data.zones[0].region_type
  assert gallery_data['zones'][0]['region_label'] == zone_data.zones[0].region_label
  with (tmp_path / 'source-bound-zone-gallery' / artifacts['zone.values']).open(
    encoding='utf-8', newline=''
  ) as handle:
    rows = list(csv.DictReader(handle))
  ####
  assert len(rows) == len(zone_data.zones)
  for row, zone in zip(rows, zone_data.zones, strict=True):
    assert row['region_type'] == (zone.region_type or '')
    assert row['region_label'] == (zone.region_label or '')
    assert row['shock_angle_rad'] == (
      '' if zone.shock_angle_rad is None else str(zone.shock_angle_rad)
    )
    assert row['turn_angle_rad'] == (
      '' if zone.turn_angle_rad is None else str(zone.turn_angle_rad)
    )
  ####
####


def test_shock_cell_matched_flow_support_does_not_infer_downstream_extent() -> None:
  _, snapshot = _snapshot(1.0)
  support = snapshot.evaluate(SPATIAL_SUPPORT_V1, SpatialSupportRequest())
  assert not snapshot.supports(SPATIAL_AXISYMMETRIC_ZONE_FIELD_CAPABILITY)
  assert not snapshot.supports(MODEL_LANE_VISUALIZATION_CAPABILITY)
  with pytest.raises(UnsupportedProductCapabilityError, match='unsupported capability'):
    snapshot.evaluate(SPATIAL_AXISYMMETRIC_ZONE_FIELD_V1, AxisymmetricZoneFieldRequest())
  ####
  assert support.plume_frame_aabb_min_m[0] == 0.0
  assert support.plume_frame_aabb_max_m[0] == 0.0
  assert 'no downstream plume extent is inferred' in support.support_definition
####


@pytest.mark.parametrize(
  ('ratio', 'expected_radius'),
  ((1.0, 1.0), (1.2, None), (0.85, None)),
)
def test_shock_cell_visual_provider_returns_canonical_sections(
  ratio: float,
  expected_radius: float | None,
) -> None:
  _, snapshot = _snapshot(ratio)
  result = snapshot.evaluate(VISUAL_SECTIONED_TUBE_V1, _request())
  assert result.metadata.capability == VISUAL_SECTIONED_TUBE_CAPABILITY
  assert result.metadata.provenance.provider_id == 'plume.shock-cell-analytical'
  assert result.metadata.claims.radiation.value == 'appearance_only'
  assert len(result.sections) == 16
  if expected_radius is not None:
    assert {section.radius_major_m for section in result.sections} == {expected_radius}
  else:
    assert result.summary.length_m <= 8.0 + 1.0e-12
  ####
####


def test_shock_cell_matched_flow_requires_an_explicit_visual_extent() -> None:
  _, snapshot = _snapshot(1.0)
  with pytest.raises(InvalidProductRequestError, match='maximum_axial_extent_m'):
    snapshot.evaluate(VISUAL_SECTIONED_TUBE_V1, _request(maximum_axial_extent_m=None))
  ####
####


def test_shock_cell_visual_session_enforces_operating_state_and_close() -> None:
  session, _ = _snapshot(1.0)
  exit_state, ambient = _state(1.0)
  with pytest.raises(OperatingStateDomainError, match='radius'):
    session.create_snapshot(
      time_s=0.0,
      source_pose=_POSE,
      dynamic_state={'nozzle_exit': exit_state.model_copy(update={'radius_m': 2.0})},
      ambient_state={'ambient': ambient},
    )
  ####
  session.close()
  with pytest.raises(ProviderClosedError):
    session.create_snapshot(
      time_s=0.0,
      source_pose=_POSE,
      dynamic_state={'nozzle_exit': exit_state},
      ambient_state={'ambient': ambient},
    )
  ####
####


def test_shock_cell_visual_provider_rejects_outside_model_states() -> None:
  with pytest.raises(OperatingStateDomainError, match='exceeds attached maximum'):
    _snapshot(0.1)
  ####
####


def test_shock_cell_visual_exposes_explicit_diagnostic_feature_series() -> None:
  session, _ = _snapshot(1.2)
  exit_state, ambient = _state(1.1)
  series = session.build_mach_disk_feature_series(
    (ShockCellVisualOperatingState(
      nozzle_exit=exit_state,
      ambient=ambient,
    ),),
    scenario_id='repository-local-feature-case',
    branch_ids=('loading',),
  )
  assert series.feature_id == 'centerline_compression_endpoint_proxy_m'
  assert series.coordinate_id == 'nozzle_exit_total_pressure_Pa'
  assert series.measurement_space == 'physical-geometry-diagnostic'
  assert series.branch_ids == ('loading',)
  assert series.model_lane_id == 'shock-cell-basic-v1'
  assert series.uncertainties is None
  assert series.values[0] > 0.0
  assert 'diagnostic' in series.operator_id
####
