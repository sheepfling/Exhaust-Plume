from __future__ import annotations

import csv
import hashlib
import json

import pytest

from exhaust_plume.api.visualization_v1 import (
  SPECTRAL_RADIANT_INTENSITY_CAPABILITY,
  SPECTRAL_RAY_TRANSFER_CAPABILITY,
  VISUAL_SECTIONED_TUBE_CAPABILITY,
)
from exhaust_plume.contracts.common_v1 import (
  ApplicabilityReport,
  ApplicabilityStatus,
  ConsistencyLevel,
  Derivation,
  GeometryClaim,
  Pose,
  ProductClaims,
  RadiationClaim,
  ResultMetadata,
  ResultProvenance,
  SampleStatus,
  SampleStatusCode,
  SnapshotMetadata,
  TimeModel,
  canonical_digest,
)
from exhaust_plume.contracts.ray_transfer_v1 import (
  SpectralRayTransferRequest,
  SpectralRayTransferResult,
)
from exhaust_plume.contracts.signature_v1 import (
  SpectralSignatureRequest,
  SpectralSignatureResult,
)
from exhaust_plume.contracts.visual_v1 import (
  VisualBounds,
  VisualSampling,
  VisualSection,
  VisualSectionedTubeRequest,
  VisualSectionedTubeResult,
  VisualTubeSummary,
)
from exhaust_plume.products import render_v1_visualization_gallery


def _metadata(capability, request, frame_id: str) -> ResultMetadata:
  return ResultMetadata(
    capability=capability,
    result_id='canonical-result-1',
    request_digest_sha256=canonical_digest(request),
    snapshot=SnapshotMetadata(
      snapshot_id='snapshot-1',
      session_id='session-1',
      time_s=2.5,
      source_pose=Pose(
        frame_id='world',
        translation_m=(0.0, 0.0, 0.0),
        rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
      ),
      dynamic_state_digest_sha256='a' * 64,
      ambient_state_digest_sha256='b' * 64,
      provider_state_digest_sha256='c' * 64,
    ),
    output_frame_id=frame_id,
    claims=ProductClaims(
      geometry=GeometryClaim.PHYSICS_INFORMED,
      radiation=RadiationClaim.SPECTRAL_ENGINEERING,
      time_model=TimeModel.PRESCRIBED_TRANSIENT,
      derivation=Derivation.NATIVE,
      consistency=ConsistencyLevel.INDEPENDENT,
    ),
    applicability=ApplicabilityReport(status=ApplicabilityStatus.INSIDE),
    provenance=ResultProvenance(
      model_lineage_id='lineage-1',
      provider_id='provider-1',
      provider_version='1.0.0',
      configuration_digest_sha256='d' * 64,
    ),
    warnings=('research fidelity',),
  )
####


def _visual_pair():
  request = VisualSectionedTubeRequest(
    output_frame_id='plume-frame',
    sampling=VisualSampling(maximum_section_count=2),
    requested_channels=('mixing_weight',),
  )
  result = VisualSectionedTubeResult(
    metadata=_metadata(VISUAL_SECTIONED_TUBE_CAPABILITY, request, 'plume-frame'),
    sections=(
      VisualSection(
        arc_length_m=0.0,
        center_m=(0.0, 0.0, 0.0),
        section_to_output_xyzw=(0.0, 2.0**-0.5, 0.0, 2.0**-0.5),
        radius_major_m=0.4,
        radius_minor_m=0.2,
      ),
      VisualSection(
        arc_length_m=1.0,
        center_m=(1.0, 0.0, 0.0),
        section_to_output_xyzw=(0.0, 2.0**-0.5, 0.0, 2.0**-0.5),
        radius_major_m=0.5,
        radius_minor_m=0.3,
      ),
    ),
    channels={'mixing_weight': (0.2, 0.8)},
    visual_bounds=VisualBounds(
      minimum_m=(-0.6, -0.6, -0.6),
      maximum_m=(1.6, 0.6, 0.6),
    ),
    summary=VisualTubeSummary(length_m=1.0, maximum_radius_m=0.5),
  )
  return request, result
####


def _signature_pair():
  request = SpectralSignatureRequest(
    direction_frame_id='observer-frame',
    source_to_observer_directions=((1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
    wavelengths_m=(1.0e-6, 2.5e-6, 7.0e-6),
  )
  result = SpectralSignatureResult(
    metadata=_metadata(SPECTRAL_RADIANT_INTENSITY_CAPABILITY, request, 'observer-frame'),
    spectral_radiant_intensity=((1.0, 2.0, 3.0), (0.0, 0.0, 0.0)),
    validity_mask=((True, True, True), (False, False, False)),
    direction_status=(
      SampleStatus(code=SampleStatusCode.OK),
      SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY),
    ),
    absolute_standard_uncertainty=((0.1, 0.2, 0.3), (0.0, 0.0, 0.0)),
  )
  return request, result
####


def _ray_pair():
  request = SpectralRayTransferRequest(
    ray_frame_id='sensor-frame',
    ray_origins_m=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
    ray_directions=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    ray_t_min_m=(0.0, 0.5),
    ray_t_max_m=(2.0, 3.0),
    wavelengths_m=(2.0e-6, 6.0e-6),
  )
  result = SpectralRayTransferResult(
    metadata=_metadata(SPECTRAL_RAY_TRANSFER_CAPABILITY, request, 'sensor-frame'),
    source_spectral_radiance=((4.0, 5.0), (0.0, 0.0)),
    background_transmittance=((0.8, 0.7), (1.0, 1.0)),
    validity_mask=((True, True), (True, True)),
    ray_status=(SampleStatus(code=SampleStatusCode.OK), SampleStatus(code=SampleStatusCode.OK)),
    hit_mask=(True, False),
    optical_depth=((0.2, 0.3), (0.0, 0.0)),
    plume_intersection_t_m=((0.25, 1.5), None),
  )
  return request, result
####


def _assert_gallery_is_source_bound(manifest, request, result, output_dir):
  from exhaust_plume.products import load_v1_gallery_manifest, verify_v1_gallery_source

  assert verify_v1_gallery_source(load_v1_gallery_manifest(manifest.manifest_path)) == ()
  assert manifest.request_digest_sha256 == result.metadata.request_digest_sha256
  assert manifest.result_digest_sha256 == canonical_digest(result)
  assert manifest.source_context['request'] == request.model_dump(mode='json')
  assert manifest.manifest_path.is_file()
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))
  assert payload['request_digest_sha256'] == result.metadata.request_digest_sha256
  assert payload['result_digest_sha256'] == canonical_digest(result)
  for artifact in manifest.artifacts:
    path = output_dir / artifact.path
    assert path.is_file()
    assert hashlib.sha256(path.read_bytes()).hexdigest() == artifact.sha256
  ####
####


def test_canonical_v1_sectioned_tube_gallery_renders_views_and_source_data(tmp_path):
  request, result = _visual_pair()

  manifest = render_v1_visualization_gallery(request, result, tmp_path / 'tube')

  _assert_gallery_is_source_bound(manifest, request, result, tmp_path / 'tube')
  assert manifest.product == 'sectioned-tube'
  assert {'tube_overview', 'tube_xy', 'tube_xz', 'tube_yz', 'section_samples', 'display_mesh'} <= {
    artifact.view_id for artifact in manifest.artifacts
  }
  assert {
    'tube_plane_slice_00',
    'tube_plane_slice_00_samples',
    'tube_plane_slice_00_channel_mixing_weight',
  } <= {artifact.view_id for artifact in manifest.artifacts}
  assert manifest.view_settings['plane_slices'][0]['plane_origin_m'] == pytest.approx(
    (0.5, 0.0, 0.0)
  )
  assert manifest.view_settings['plane_slices'][0]['plane_source'] == 'centerline_local_tangent'
  assert manifest.view_settings['plane_slices'][0]['plane_normal'] == pytest.approx(
    (1.0, 0.0, 0.0)
  )
  rows = list(csv.DictReader((tmp_path / 'tube' / 'section_samples.csv').open(encoding='utf-8')))
  assert len(rows) == 2
  assert rows[1]['channel_mixing_weight'] == '0.8'
  mesh = json.loads((tmp_path / 'tube' / 'display_mesh.json').read_text(encoding='utf-8'))
  assert mesh['geometry_interpretation'] == 'tessellated-sectioned-tube'
  assert mesh['channel_units'] == {'mixing_weight': '1'}
  slice_rows = list(
    csv.DictReader((tmp_path / 'tube' / 'tube_plane_slice_00_samples.csv').open(encoding='utf-8'))
  )
  assert slice_rows
  assert all(0.2 <= float(row['channel_mixing_weight']) <= 0.8 for row in slice_rows)
####


def test_canonical_v1_gallery_renders_requested_plane_slices(tmp_path):
  request, result = _visual_pair()

  manifest = render_v1_visualization_gallery(
    request,
    result,
    tmp_path / 'tube-slices',
    plane_slices=(
      ((0.5, 0.0, 0.0), (1.0, 0.0, 0.0)),
      ((0.5, 0.0, 0.0), (1.0, 0.0, 1.0)),
    ),
  )

  _assert_gallery_is_source_bound(manifest, request, result, tmp_path / 'tube-slices')
  plane_settings = manifest.view_settings['plane_slices']
  assert len(plane_settings) == 2
  assert all(item['plane_source'] == 'caller_supplied' for item in plane_settings)
  assert plane_settings[0]['plane_normal'] == pytest.approx((1.0, 0.0, 0.0))
  assert plane_settings[1]['plane_normal'] == pytest.approx((2.0**-0.5, 0.0, 2.0**-0.5))
  assert {'tube_plane_slice_00', 'tube_plane_slice_01'} <= {
    artifact.view_id for artifact in manifest.artifacts
  }
####


def test_canonical_v1_signature_gallery_keeps_exact_angular_samples_and_masks(tmp_path):
  request, result = _signature_pair()

  manifest = render_v1_visualization_gallery(request, result, tmp_path / 'signature')

  _assert_gallery_is_source_bound(manifest, request, result, tmp_path / 'signature')
  assert manifest.product == 'signature-spectral-radiant-intensity'
  assert manifest.view_settings['direction_samples_are_binned_or_interpolated'] is False
  assert {
    'signature_spectra',
    'signature_direction_samples',
    'signature_direction_sphere',
    'signature_uncertainty',
  } <= {artifact.view_id for artifact in manifest.artifacts}
  rows = list(csv.DictReader((tmp_path / 'signature' / 'signature_samples.csv').open(encoding='utf-8')))
  assert len(rows) == 6
  assert rows[0]['wavelength_m'] == '1e-06'
  assert rows[3]['valid'] == 'False'
  assert rows[3]['radiant_intensity_W_sr_m'] == ''
  assert manifest.source_context['request']['source_to_observer_directions'] == [
    [1.0, 0.0, 0.0], [0.0, 0.0, 1.0],
  ]
####


def test_canonical_v1_ray_gallery_separates_transfer_fields_and_query_intervals(tmp_path):
  request, result = _ray_pair()

  manifest = render_v1_visualization_gallery(request, result, tmp_path / 'rays')

  _assert_gallery_is_source_bound(manifest, request, result, tmp_path / 'rays')
  assert manifest.product == 'spectral-ray-transfer'
  assert manifest.view_settings['ray_geometry_view'] == (
    'requested query intervals with returned plume intersection overlays'
  )
  assert manifest.view_settings['ray_geometry_colors'] == {
    'requested_query_interval': '#64748b',
    'reported_plume_intersection': '#d97706',
    'ray_origin': '#1d4ed8',
  }
  assert {
    'requested_ray_intervals',
    'ray_source_radiance',
    'ray_background_transmittance',
    'ray_optical_depth',
    'ray_transfer_samples',
  } <= {artifact.view_id for artifact in manifest.artifacts}
  rows = list(csv.DictReader((tmp_path / 'rays' / 'ray_transfer_samples.csv').open(encoding='utf-8')))
  assert rows[0]['source_spectral_radiance_W_m2_sr_m'] == '4.0'
  assert rows[0]['background_transmittance'] == '0.8'
  assert rows[0]['plume_intersection_t_enter_m'] == '0.25'
  assert rows[2]['hit'] == 'False'
  assert rows[2]['plume_intersection_t_enter_m'] == ''
####


def test_canonical_v1_gallery_rejects_mismatched_request_result_pair(tmp_path):
  request, result = _visual_pair()
  signature_request, signature_result = _signature_pair()

  with pytest.raises(TypeError, match='exact matching canonical v1 product pair'):
    render_v1_visualization_gallery(request, signature_result, tmp_path / 'bad')
  ####
  mismatched_signature_request = signature_request.model_copy(update={
    'wavelengths_m': (1.1e-6, 2.5e-6, 7.0e-6),
  })
  with pytest.raises(ValueError, match='request digest'):
    render_v1_visualization_gallery(
      mismatched_signature_request,
      signature_result,
      tmp_path / 'bad',
    )
  ####
  assert not (tmp_path / 'bad').exists()
####


def test_gallery_artifact_verification_rejects_tampering_and_unsafe_paths(tmp_path) -> None:
  from dataclasses import replace

  from exhaust_plume.products import verify_v1_gallery_artifacts
  from exhaust_plume.products.workflow_v1_gallery import (
    V1GalleryArtifact,
    V1VisualizationGalleryManifest,
  )

  path = tmp_path / 'view.csv'
  path.write_text('original')
  artifact = V1GalleryArtifact('view', 'view.csv', 'text/csv', hashlib.sha256(path.read_bytes()).hexdigest())
  manifest = V1VisualizationGalleryManifest(
    schema='test', product='test', capability_id='test', result_id='test',
    request_digest_sha256='a', result_digest_sha256='b', source_context={},
    view_settings={}, artifacts=(artifact,), guardrails=(), manifest_path=tmp_path / 'manifest.json',
  )
  assert verify_v1_gallery_artifacts(manifest) == ()
  path.write_text('changed')
  assert verify_v1_gallery_artifacts(manifest) == ('artifact digest mismatch: view.csv',)
  path.unlink()
  assert verify_v1_gallery_artifacts(manifest) == ('unreadable artifact: view.csv',)
  unsafe = replace(artifact, path='../outside')
  assert verify_v1_gallery_artifacts(replace(manifest, artifacts=(unsafe,))) == (
    'unsafe artifact path: ../outside',
  )
  duplicate = replace(manifest, artifacts=(artifact, artifact))
  assert 'duplicate artifact: view.csv' in verify_v1_gallery_artifacts(duplicate)
  assert verify_v1_gallery_artifacts(replace(manifest, artifacts=())) == ('gallery has no artifacts',)
####


def test_saved_gallery_manifest_can_be_loaded_and_verified(tmp_path) -> None:
  from exhaust_plume.products import load_v1_gallery_manifest, verify_v1_gallery_artifacts
  from exhaust_plume.products.workflow_v1_gallery import (
    V1GalleryArtifact,
    V1VisualizationGalleryManifest,
    V1_VISUALIZATION_GALLERY_SCHEMA,
  )

  artifact = tmp_path / 'view.csv'
  artifact.write_text('x,y\n1,2\n')
  path = tmp_path / 'gallery_manifest.json'
  manifest = V1VisualizationGalleryManifest(
    schema=V1_VISUALIZATION_GALLERY_SCHEMA, product='sectioned-tube',
    capability_id='capability', result_id='result',
    request_digest_sha256='a' * 64, result_digest_sha256='b' * 64,
    source_context={'frame_id': 'frame'}, view_settings={},
    artifacts=(V1GalleryArtifact(
      'view', 'view.csv', 'text/csv', hashlib.sha256(artifact.read_bytes()).hexdigest(),
    ),), guardrails=('diagnostic',), manifest_path=path,
  )
  path.write_text(manifest.canonical_json())
  loaded = load_v1_gallery_manifest(path)
  assert loaded == manifest
  assert verify_v1_gallery_artifacts(loaded) == ()
  artifact.write_text('changed')
  assert verify_v1_gallery_artifacts(loaded) == ('artifact digest mismatch: view.csv',)
  payload = manifest.model_dump()
  for key, value in (('schema', 'unknown'), ('artifacts', []), ('request_digest_sha256', 'bad')):
    path.write_text(json.dumps({**payload, key: value}))
    with pytest.raises(ValueError):
      load_v1_gallery_manifest(path)
    ####
  ####
####


def test_gallery_source_verification_rejects_rehashed_mismatched_source(tmp_path) -> None:
  from dataclasses import replace

  from exhaust_plume.products import verify_v1_gallery_source

  request, result = _visual_pair()
  manifest = render_v1_visualization_gallery(request, result, tmp_path)
  source = next(item for item in manifest.artifacts if item.view_id == 'source_request_result')
  path = tmp_path / source.path
  payload = json.loads(path.read_text())
  payload['request']['time_s'] = 123.0
  path.write_text(json.dumps(payload))
  altered = replace(source, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
  changed = replace(manifest, artifacts=tuple(
    altered if item.view_id == source.view_id else item for item in manifest.artifacts
  ))
  assert verify_v1_gallery_source(changed) == ('gallery source identity or digest mismatch',)
####
