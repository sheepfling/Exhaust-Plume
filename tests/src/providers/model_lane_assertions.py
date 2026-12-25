"""Assertions for comparing public lane results with raw adapter bundles."""

from exhaust_plume.api.v1 import (
  ModelLaneVisualizationResult,
  SPATIAL_LOCAL_FIELD_CAPABILITY,
  SPATIAL_LOCAL_FIELD_V1,
  SpatialLocalFieldRequest,
)
from exhaust_plume.products.model_visualization import StandardizedModelVisualization


def assert_model_lane_matches_bundle(
    result: ModelLaneVisualizationResult,
    expected: StandardizedModelVisualization,
) -> None:
  assert result.lane_id.value == expected.lane.value
  assert result.model_id == expected.model_id
  assert result.model_version == expected.model_version
  assert result.source_status == expected.source_status
  assert result.applicability.status == expected.applicability_status
  assert result.applicability.reasons == expected.applicability_reasons
  assert result.claims.model_fidelity == expected.claims.model_fidelity
  assert result.claims.validation_level == expected.claims.validation_level
  assert result.claims.geometry_claim == expected.claims.geometry_claim
  assert result.claims.production_claim_allowed == expected.claims.production_claim_allowed
  assert result.claims.claim_notes == expected.claims.claim_notes
  assert result.sectioned_tube.sections == expected.sectioned_tube.sections
  assert result.diagnostics == expected.diagnostics
  assert result.warnings == expected.warnings

  expected_section_channels = {
    channel.channel_id: channel
    for channel in expected.section_channels
    if channel.channel_id in result.sectioned_tube.channels
  }
  actual_section_channels = {channel.channel_id: channel for channel in result.section_channels}
  assert actual_section_channels.keys() == expected_section_channels.keys()
  for channel_id, actual in actual_section_channels.items():
    source = expected_section_channels[channel_id]
    assert actual.semantic == source.semantic
    assert actual.unit == source.unit
    assert actual.values == source.values
    assert actual.uncertainties == source.uncertainties
    assert result.sectioned_tube.channels[channel_id] == source.values
  ####

  expected_paths = {path.path_id: path for path in expected.paths}
  actual_paths = {path.path_id: path for path in result.paths}
  assert actual_paths.keys() == expected_paths.keys()
  for path_id, actual in actual_paths.items():
    source = expected_paths[path_id]
    assert actual.semantic == source.semantic
    assert actual.points_m == source.points_m
  ####

  expected_fields = {field.field_id: field for field in expected.fields}
  actual_fields = {field.field_id: field for field in result.fields}
  assert actual_fields.keys() == expected_fields.keys()
  for field_id, actual in actual_fields.items():
    source = expected_fields[field_id]
    assert actual.semantic == source.semantic
    assert actual.polygons_xr_m == source.polygons_xr_m
    assert actual.region_types == source.region_types
    assert actual.region_labels == source.region_labels
    assert actual.channels.keys() == source.channels.keys()
    for channel_id, values in source.channels.items():
      channel = actual.channels[channel_id]
      assert channel.semantic == source.channel_semantics[channel_id]
      assert channel.unit == source.channel_units[channel_id]
      assert channel.values == values
      assert channel.uncertainties == source.channel_uncertainties.get(channel_id)
    ####
  ####
####


def assert_model_lane_local_field_query(snapshot, result: ModelLaneVisualizationResult) -> None:
  assert snapshot.supports(SPATIAL_LOCAL_FIELD_CAPABILITY)
  assert result.fields and result.fields[0].channels
  field = result.fields[0]
  channel_id = next(iter(field.channels))
  polygon = field.polygons_xr_m[0]
  point = (
    sum(vertex[0] for vertex in polygon) / len(polygon),
    sum(vertex[1] for vertex in polygon) / len(polygon),
    0.0,
  )
  request = SpatialLocalFieldRequest(
    coordinate_frame_id=result.metadata.output_frame_id,
    points_m=(point,),
    field_ids=(f'{field.field_id}/{channel_id}',),
  )
  sampled = snapshot.evaluate(SPATIAL_LOCAL_FIELD_V1, request)
  assert sampled.metadata.snapshot == snapshot.metadata
  assert sampled.metadata.provenance.provider_id == result.metadata.provenance.provider_id
  assert sampled.metadata.provenance.parent_result_ids
  assert sampled.channels[0].values[0] is not None
####
