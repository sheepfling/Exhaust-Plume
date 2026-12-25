from __future__ import annotations

from src.products.test_model_visualization import _MocResearchResult
import pytest

from exhaust_plume import (
  MODEL_LANE_VISUALIZATION_CAPABILITY,
  MODEL_LANE_VISUALIZATION_V1,
  MocVisualDefinition,
  MocVisualProvider,
  ModelLaneVisualizationRequest,
  Pose,
  VISUAL_SECTIONED_TUBE_V1,
  VisualSampling,
  VisualSectionedTubeRequest,
)
from exhaust_plume.contracts import extract_canonical_visualization_data
from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.contracts.errors import ProviderConfigurationError
from src.models.moc.test_reflected_domain import _patch
from exhaust_plume.products.workflow_model_gallery import render_model_visualization_gallery
from exhaust_plume.products.model_visualization import ModelVisualizationLane, standardize_model_visualization
from src.providers.model_lane_assertions import (
  assert_model_lane_local_field_query,
  assert_model_lane_matches_bundle,
)


def test_moc_visual_provider_exposes_research_envelope(tmp_path) -> None:
  raw_result = _patch()[0]
  field_digest = canonical_digest(raw_result)
  raw_result.cell_state_samples(position_tolerance_m=1.0e-9)
  assert canonical_digest(raw_result) == field_digest
  session = MocVisualProvider().create_session(definition=MocVisualDefinition(frame_id='source-local', result=raw_result))
  snapshot = session.create_snapshot(
    time_s=0.0,
    source_pose=Pose(frame_id='world', translation_m=(0.0, 0.0, 0.0), rotation_xyzw=(0.0, 0.0, 0.0, 1.0)),
    dynamic_state={},
    ambient_state={},
  )
  result = snapshot.evaluate(
    VISUAL_SECTIONED_TUBE_V1,
    VisualSectionedTubeRequest(
      output_frame_id='source-local',
      sampling=VisualSampling(maximum_section_count=8),
      requested_channels=('mach',),
    ),
  )
  assert result.metadata.provenance.provider_id == 'plume.visual.planar-moc'
  assert result.metadata.claims.geometry.value == 'illustrative'
  assert result.metadata.provenance.metadata['validation_level'] == 'RESEARCH_ONLY'
  assert result.metadata.provenance.metadata['production_claim_allowed'] == 'false'
  assert len(result.sections) <= 8
  assert snapshot.supports(MODEL_LANE_VISUALIZATION_CAPABILITY)

  lane_request = ModelLaneVisualizationRequest(
    visual_request=VisualSectionedTubeRequest(
      output_frame_id='source-local',
      sampling=VisualSampling(maximum_section_count=8),
      requested_channels=('mach',),
    ),
  )
  bundle = snapshot.evaluate(
    MODEL_LANE_VISUALIZATION_V1,
    lane_request,
  )
  raw_bundle = standardize_model_visualization(
    raw_result,
    lane=ModelVisualizationLane.PLANAR_MOC,
    frame_id='source-local',
    section_count=lane_request.visual_request.sampling.maximum_section_count,
    maximum_axial_extent_m=lane_request.visual_request.sampling.maximum_axial_extent_m,
  )
  assert_model_lane_matches_bundle(bundle, raw_bundle)
  assert bundle.lane_id.value == 'planar-moc-primitives-v1'
  assert bundle.metadata.capability == MODEL_LANE_VISUALIZATION_CAPABILITY
  assert bundle.sectioned_tube.metadata.snapshot == bundle.metadata.snapshot
  assert bundle.sectioned_tube.metadata.request_digest_sha256 == bundle.visual_request_digest_sha256
  assert bundle.fields
  assert bundle.fields[0].polygons_xr_m
  assert bundle.paths
  assert bundle.claims.production_claim_allowed is False
  assert extract_canonical_visualization_data(bundle) is bundle
  assert_model_lane_local_field_query(snapshot, bundle)

  gallery = render_model_visualization_gallery(bundle, tmp_path, render_plots=True)
  assert gallery.source['source_result']['capability_id'] == 'plume.visual.model-lane@1'
  assert gallery.source['source_result']['result_id'] == bundle.metadata.result_id
  assert gallery.source['source_result']['snapshot_id'] == snapshot.metadata.snapshot_id
  assert gallery.spec.source_result_digest_sha256 == gallery.source['source_result']['result_digest_sha256']
  assert 'metadata.model-lane-result' in {artifact.view_id for artifact in gallery.artifacts}
  assert any(artifact.path.endswith('.png') for artifact in gallery.artifacts)
####


def test_moc_visual_provider_rejects_non_moc_result() -> None:
  with pytest.raises(ProviderConfigurationError, match='retained planar-MOC'):
    MocVisualDefinition(frame_id='source-local', result=object())
  ####
####


def test_moc_visual_provider_rejects_invalid_snapshot_inputs() -> None:
  session = MocVisualProvider().create_session(definition=MocVisualDefinition(frame_id='source-local', result=_MocResearchResult()))
  with pytest.raises(ProviderConfigurationError, match='finite'):
    session.create_snapshot(
      time_s=float('nan'),
      source_pose=Pose(frame_id='world', translation_m=(0.0, 0.0, 0.0), rotation_xyzw=(0.0, 0.0, 0.0, 1.0)),
      dynamic_state={},
      ambient_state={},
    )
  ####
####
