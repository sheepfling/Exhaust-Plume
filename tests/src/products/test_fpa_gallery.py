from __future__ import annotations

from exhaust_plume.contracts.common_v1 import ApplicabilityReport
from exhaust_plume.contracts.common_v1 import ApplicabilityStatus
from exhaust_plume.validation import FpaPointSpreadFunction
import csv
import hashlib
import json
import os
from pathlib import Path
from dataclasses import replace

import pytest

from exhaust_plume.products import (
  load_fpa_gallery_manifest,
  render_fpa_gallery,
  verify_fpa_gallery_artifacts,
  verify_fpa_gallery_source,
  write_interactive_fpa_gallery,
)
from exhaust_plume import (
  Pose,
  SPECTRAL_RAY_TRANSFER_V1,
  SpectralRayTransferRequest,
)
from exhaust_plume.api.v1 import canonical_digest
from exhaust_plume.providers import CurvedGrayRayTransferProvider
from exhaust_plume.validation import (
  AtmosphericPathLayer,
  FPA_PINHOLE_RECTILINEAR_PROJECTION_MODEL_ID,
  DetectorResponse,
  FpaCameraOptics,
  FpaCameraPose,
  FpaDigitizationPolicy,
  FpaPixelGeometry,
  FpaSourceReference,
  FpaVisualizationInput,
  build_pinhole_fpa_ray_grid,
  digitize_fpa_noise_realization,
  digitize_expected_electrons,
  integrate_ray_transfer_to_fpa,
  integrate_spectral_ray_result_to_fpa,
  realize_fpa_detector_noise,
)


def _inputs(
    *,
    snapshot_id: str = 'snapshot-gallery-test',
    point_spread_function: FpaPointSpreadFunction | None = None,
) -> FpaVisualizationInput:
  camera = FpaCameraOptics(
    camera_id='camera-gallery-test',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 5.0e-6),
    principal_point_px=(0.5, 0.5),
    aperture_area_m2=1.0e-4,
    angular_projection_model_id=FPA_PINHOLE_RECTILINEAR_PROJECTION_MODEL_ID,
    point_spread_function=point_spread_function,
  )
  geometry = FpaPixelGeometry(
    width_px=2,
    height_px=1,
    ray_pixel_indices_row_col=((0, 0), (0, 1)),
    ray_collection_weights_m2_sr=(1.0e-6, 2.0e-6),
    camera_optics=camera,
  )
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
    quantum_efficiency=(0.5, 0.6, 0.7),
    optical_throughput=(0.8, 0.9, 1.0),
    full_well_capacity_e=25000,
    response_id='detector-gallery-test',
  )
  image = integrate_ray_transfer_to_fpa(
    detector.wavelengths_m,
    ((1.0, 2.0, 3.0), (2.0, 3.0, 4.0)),
    geometry=geometry,
    detector=detector,
    exposure_s=1.0,
  )
  image = replace(
    image,
    expected_electrons=((1000.0, 1_000_000.0),),
    noise_variance_e2=((1000.0, 1_000_000.0),),
  )
  source = FpaSourceReference(
    capability_id='plume.optical.spectral-ray-transfer@1',
    schema_version='1.0.0',
    provider_id='provider-gallery-test',
    session_id='session-gallery-test',
    snapshot_id=snapshot_id,
    content_sha256='c' * 64,
    frame_id='sensor',
    source_status='OK',
    source_applicability={'supported': True},
  )
  image = replace(image, source_binding=source.ray_source_binding)
  policy = FpaDigitizationPolicy(
    electrons_per_count=1.0e10,
    bit_depth=12,
    policy_id='adc-gallery-test',
  )
  noise = realize_fpa_detector_noise(image, seed=29)
  sampled_digitized = digitize_fpa_noise_realization(noise, policy=policy)
  return FpaVisualizationInput(
    image=image,
    source=source,
    detector_response=detector,
    digitized=digitize_expected_electrons(image, policy=policy),
    noise_realization=noise,
    sampled_digitized=sampled_digitized,
    digitization_policy=policy,
    camera_optics=camera,
  )
####


def test_static_fpa_gallery_writes_views_and_guardrails(tmp_path: Path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig')
  import matplotlib
  matplotlib.use('Agg')

  inputs = _inputs()
  manifest = render_fpa_gallery(inputs, tmp_path / 'fpa-gallery')
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))

  assert payload['schema'] == 'plume.visualization.fpa-gallery@2'
  assert payload['source']['source']['content_sha256'] == 'c' * 64
  assert payload['source']['image']['full_well_capacity_e'] == 25000
  assert payload['source']['detector_response']['full_well_capacity_e'] == 25000
  assert payload['source']['noise_realization']['seed'] == 29
  assert payload['source']['noise_realization']['rng_id'] == 'numpy.random.PCG64'
  assert payload['source']['noise_realization']['content_sha256']
  assert any(any(row) for row in inputs.noise_realization.saturated_mask)
  assert not any(any(row) for row in inputs.sampled_digitized.saturated_mask)
  assert payload['source']['sampled_digitization']['source_realization_sha256'] == (
    payload['source']['noise_realization']['content_sha256']
  )
  assert any('not_measured_detector_counts' in guard for guard in payload['guardrails'])
  assert (tmp_path / 'fpa-gallery' / 'fpa_expected_electrons.png').exists()
  assert (tmp_path / 'fpa-gallery' / 'fpa_dark_electrons.png').exists()
  assert (tmp_path / 'fpa-gallery' / 'fpa_noise_variance.png').exists()
  assert (tmp_path / 'fpa-gallery' / 'fpa_digitized_counts.png').exists()
  assert (tmp_path / 'fpa-gallery' / 'fpa_detector_response.png').exists()
  assert (tmp_path / 'fpa-gallery' / 'fpa_sampled_photo_dark_charge.png').exists()
  assert (tmp_path / 'fpa-gallery' / 'fpa_stored_electrons.png').exists()
  assert (tmp_path / 'fpa-gallery' / 'fpa_sampled_measured_electrons.png').exists()
  assert (tmp_path / 'fpa-gallery' / 'fpa_detector_saturated_mask.png').exists()
  assert (tmp_path / 'fpa-gallery' / 'fpa_sampled_digitized_counts.png').exists()
  assert (tmp_path / 'fpa-gallery' / 'fpa_sampled_adc_saturated_mask.png').exists()
  assert (tmp_path / 'fpa-gallery' / 'fpa_pixel_values.csv').exists()
  assert all((tmp_path / 'fpa-gallery' / artifact['path']).exists() for artifact in payload['artifacts'])
  assert set(payload['artifact_sha256']) == {
    artifact['path'] for artifact in payload['artifacts']
  }
  assert all(
    len(digest) == 64
    for digest in payload['artifact_sha256'].values()
  )
  assert all(
    hashlib.sha256(
      (tmp_path / 'fpa-gallery' / artifact_path).read_bytes()
    ).hexdigest() == digest
    for artifact_path, digest in payload['artifact_sha256'].items()
  )
  loaded = load_fpa_gallery_manifest(manifest.manifest_path)
  assert loaded.canonical_json() == manifest.canonical_json()
  assert verify_fpa_gallery_artifacts(loaded) == ()
  assert verify_fpa_gallery_source(loaded, inputs) == ()
  with (tmp_path / 'fpa-gallery' / 'fpa_pixel_values.csv').open(encoding='utf-8') as stream:
    pixel_rows = list(csv.DictReader(stream))
  ####
  assert {
    'sampled_photo_dark_charge_e',
    'stored_electrons',
    'sampled_measured_electrons',
    'detector_saturated',
    'sampled_digitized_count',
    'sampled_adc_saturated',
  } <= set(pixel_rows[0])
  display_layers = {view['display_layer'] for view in payload['view_specs']}
  assert 'dark_electrons' in display_layers
  assert 'noise_variance_e2' in display_layers
  assert 'sampled_photo_dark_electrons' in display_layers
  assert 'stored_electrons' in display_layers
  assert 'sampled_measured_electrons' in display_layers
  assert 'detector_saturated_mask' in display_layers
  assert 'sampled_digitized_counts' in display_layers
  assert 'sampled_adc_saturated_mask' in display_layers
####


def test_fpa_gallery_verification_rejects_changed_files_and_lineage(tmp_path: Path) -> None:
  import matplotlib
  matplotlib.use('Agg')

  inputs = _inputs()
  manifest = render_fpa_gallery(inputs, tmp_path)
  loaded = load_fpa_gallery_manifest(manifest.manifest_path)
  artifact = loaded.artifacts[0]
  (tmp_path / artifact.path).write_bytes(b'changed')
  assert verify_fpa_gallery_artifacts(loaded) == (f'artifact digest mismatch: {artifact.path}',)
  changed = _inputs(snapshot_id='other')
  assert verify_fpa_gallery_source(loaded, changed)
  unsafe = replace(loaded, artifacts=(replace(artifact, path='../outside'),))
  assert any('unsafe artifact path' in error for error in verify_fpa_gallery_artifacts(unsafe))
  payload = json.loads(manifest.manifest_path.read_text())
  payload['view_specs'][0]['digest_sha256'] = '0' * 64
  manifest.manifest_path.write_text(json.dumps(payload))
  with pytest.raises(ValueError, match='view digest mismatch'):
    load_fpa_gallery_manifest(manifest.manifest_path)
  ####
####


def test_interactive_fpa_gallery_is_self_contained_and_exports_view_state(tmp_path: Path) -> None:
  output = write_interactive_fpa_gallery(_inputs(), tmp_path / 'fpa.html')
  html = output.read_text(encoding='utf-8')

  assert '<svg id="plot"' in html
  assert 'plume.visualization.fpa-interactive@2' in html
  assert 'Export current view spec' in html
  assert 'c' * 64 in html
  assert 'fetch(' not in html
  assert 'expected_electrons' in html
  assert 'digitized_counts' in html
  assert 'Wavelength index' not in html
  assert 'source signal is integrated over the declared wavelength grid' in html
  assert 'wavelength_index:state' not in html
  assert 'seeded synthetic sample' in html
  assert 'detector_saturated_mask' in html
  assert 'sampled_adc_saturated_mask' in html
  assert 'numpy.random.PCG64' in html
####


def test_fpa_source_reference_preserves_curved_ray_provider_identity() -> None:
  from tests.src.providers.test_curved_gray_ray_transfer import _definition

  session = CurvedGrayRayTransferProvider().create_session(definition=_definition())
  snapshot = session.create_snapshot(
    time_s=4.0,
    source_pose=Pose(frame_id='world', translation_m=(0.0, 0.0, 0.0), rotation_xyzw=(0.0, 0.0, 0.0, 1.0)),
    dynamic_state={'throttle_fraction': 0.5},
    ambient_state={'altitude_m': 1000.0},
  )
  camera = FpaCameraOptics(
    camera_id='camera-pinhole-integration-test',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 5.0e-6),
    principal_point_px=(0.5, 0.5),
    aperture_area_m2=1.0e-4,
  )
  request, geometry = build_pinhole_fpa_ray_grid(
    camera_pose=FpaCameraPose(
      frame_id='sensor',
      position_m=(-1.0, 0.0, 0.0),
      camera_to_world_xyzw=(0.0, 2.0**-0.5, 0.0, 2.0**-0.5),
    ),
    camera_optics=camera,
    width_px=1,
    height_px=1,
    wavelengths_m=(1.0e-6, 2.0e-6),
    ray_t_min_m=0.0,
    ray_t_max_m=5.0,
    ray_collection_weights_m2_sr=(1.0e-6,),
  )
  result = snapshot.evaluate(
    SPECTRAL_RAY_TRANSFER_V1,
    request,
  )
  source = FpaSourceReference.from_ray_result(result, request=request)
  assert source.provider_id == 'plume.curved-gray-ray-transfer'
  assert source.snapshot_id == result.metadata.snapshot.snapshot_id
  assert len(source.content_sha256) == 64
  assert source.source_provenance['provider_id'] == source.provider_id

  provenance = result.metadata.provenance.model_copy(update={'metadata': {
    'provider_id': 'untrusted-label', 'provider_version': 'untrusted-version',
    'model_lineage_id': 'untrusted-lineage', 'note': 'retained',
  }})
  labelled = result.model_copy(update={'metadata': result.metadata.model_copy(update={'provenance': provenance})})
  labelled_source = FpaSourceReference.from_ray_result(labelled, request=request)
  assert labelled_source.source_provenance['provider_id'] == result.metadata.provenance.provider_id
  assert labelled_source.source_provenance['provider_version'] == result.metadata.provenance.provider_version
  assert labelled_source.source_provenance['model_lineage_id'] == result.metadata.provenance.model_lineage_id
  assert labelled_source.source_provenance['note'] == 'retained'

  integrated = integrate_spectral_ray_result_to_fpa(
    request,
    result,
    geometry=geometry,
    detector=DetectorResponse(
      wavelengths_m=(1.0e-6, 2.0e-6),
      quantum_efficiency=(0.5, 0.5),
      optical_throughput=(1.0, 1.0),
    ),
    exposure_s=1.0,
  )
  assert integrated.width_px == 1
  assert integrated.validity_mask == ((True,),)
  assert integrated.ray_result_digest_sha256 == source.content_sha256
  assert integrated.camera_optics_id == 'camera-pinhole-integration-test'
  assert integrated.camera_mapping_model_id == 'ideal-pinhole-pixel-center-v1'
  FpaVisualizationInput(image=integrated, source=source)
  with pytest.raises(ValueError, match='exact ray-transfer result'):
    FpaVisualizationInput(
      image=replace(integrated, ray_result_digest_sha256=None),
      source=source,
    )
  ####
  mismatched_result_image = replace(
    integrated,
    ray_result_digest_sha256='b' * 64,
  )
  with pytest.raises(ValueError, match='same ray-transfer result'):
    FpaVisualizationInput(image=mismatched_result_image, source=source)
  ####
####


def test_direct_fpa_ray_adapter_composes_result_background_and_explicit_path() -> None:
  from tests.src.providers.test_curved_gray_ray_transfer import _definition

  session = CurvedGrayRayTransferProvider().create_session(definition=_definition())
  snapshot = session.create_snapshot(
    time_s=4.0,
    source_pose=Pose(frame_id='world', translation_m=(0.0, 0.0, 0.0), rotation_xyzw=(0.0, 0.0, 0.0, 1.0)),
    dynamic_state={'throttle_fraction': 0.5},
    ambient_state={'altitude_m': 1000.0},
  )
  try:
    request = SpectralRayTransferRequest(
      ray_frame_id='sensor',
      ray_origins_m=((-1.0, 0.0, 0.0),),
      ray_directions=((1.0, 0.0, 0.0),),
      ray_t_min_m=(0.0,),
      ray_t_max_m=(5.0,),
      wavelengths_m=(1.0e-6, 2.0e-6),
    )
    result = snapshot.evaluate(
      SPECTRAL_RAY_TRANSFER_V1,
      request,
    )
  finally:
    session.close()
  ####
  geometry = FpaPixelGeometry(
    width_px=1,
    height_px=1,
    ray_pixel_indices_row_col=((0, 0),),
    ray_collection_weights_m2_sr=(1.0e-6,),
    ray_request_digest_sha256=canonical_digest(request),
  )
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6),
    quantum_efficiency=(0.5, 0.5),
    optical_throughput=(1.0, 1.0),
  )
  source_only = integrate_spectral_ray_result_to_fpa(
    request,
    result,
    geometry=geometry,
    detector=detector,
    exposure_s=1.0,
  )
  with_background = integrate_spectral_ray_result_to_fpa(
    request,
    result,
    geometry=geometry,
    detector=detector,
    exposure_s=1.0,
    background_spectral_radiance=((10.0, 10.0),),
  )
  with_path = integrate_spectral_ray_result_to_fpa(
    request,
    result,
    geometry=geometry,
    detector=detector,
    exposure_s=1.0,
    atmospheric_path_layers=(
      AtmosphericPathLayer(
        source_function_w_sr_m=(100.0, 100.0),
        absorption_coefficient_per_m=(0.5, 0.5),
        length_m=1.0,
        layer_id='fpa-test-path',
      ),
    ),
  )
  with_path_and_background = integrate_spectral_ray_result_to_fpa(
    request,
    result,
    geometry=geometry,
    detector=detector,
    exposure_s=1.0,
    background_spectral_radiance=((10.0, 10.0),),
    atmospheric_path_layers=(
      AtmosphericPathLayer(
        source_function_w_sr_m=(100.0, 100.0),
        absorption_coefficient_per_m=(0.5, 0.5),
        length_m=1.0,
        layer_id='fpa-test-path',
      ),
    ),
  )

  assert with_background.source_semantics == 'source-plus-transmitted-background'
  assert with_background.expected_electrons[0][0] > source_only.expected_electrons[0][0]
  assert with_path.source_semantics == 'source-after-explicit-atmospheric-path'
  assert with_path.expected_electrons[0][0] != source_only.expected_electrons[0][0]
  assert with_path_and_background.source_semantics == (
    'source-after-explicit-atmospheric-path-plus-transmitted-background'
  )
  assert with_path_and_background.expected_electrons[0][0] > with_path.expected_electrons[0][0]
  assert with_path.atmospheric_path_operator_id == 'op.atmosphere.path-transfer'
  assert with_path.atmospheric_path_layer_ids == ('fpa-test-path',)
  assert with_path.atmospheric_path_layer_digest is not None
  inputs = FpaVisualizationInput(
    image=with_path,
    source=FpaSourceReference.from_ray_result(result, request=request),
  )
  assert inputs.operator_ids == (
    'op.atmosphere.path-transfer',
    'op.sensor.fpa-pixel-detector',
  )
  wrong_axis_request = request.model_copy(
    update={'wavelengths_m': (1.1e-6, 2.0e-6)}
  )
  with pytest.raises(ValueError, match='request digest does not match'):
    integrate_spectral_ray_result_to_fpa(
      wrong_axis_request,
      result,
      geometry=geometry,
      detector=detector,
      exposure_s=1.0,
    )
  ####
  wrong_geometry = FpaPixelGeometry(
    width_px=1,
    height_px=1,
    ray_pixel_indices_row_col=((0, 0),),
    ray_collection_weights_m2_sr=(1.0e-6,),
    ray_request_digest_sha256='0' * 64,
  )
  with pytest.raises(ValueError, match='pixel mapping must bind'):
    integrate_spectral_ray_result_to_fpa(
      request,
      result,
      geometry=wrong_geometry,
      detector=detector,
      exposure_s=1.0,
    )
  ####
####


def test_static_fpa_gallery_exposes_exact_psf_and_operator_lineage(tmp_path: Path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig')
  import matplotlib
  matplotlib.use('Agg')
  psf = FpaPointSpreadFunction(
    model_id='gallery-delta-psf-v1',
    kernel_weights=((1.0,),),
  )

  manifest = render_fpa_gallery(
    _inputs(point_spread_function=psf),
    tmp_path / 'fpa-psf-gallery',
  )
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))

  camera_psf = payload['source']['camera_optics']['point_spread_function']
  assert camera_psf['model_id'] == psf.model_id
  assert camera_psf['digest_sha256'] == psf.digest_sha256
  assert camera_psf['kernel_weights'] == [[1.0]]
  assert camera_psf['spectral_scope'] == 'achromatic'
  assert camera_psf['edge_policy'] == 'mask-incomplete-support'
  assert payload['source']['image']['point_spread_operator_id'] == 'op.sensor.fpa-point-spread'
  assert payload['source']['operator_ids'][:2] == [
    'op.sensor.fpa-point-spread',
    'op.sensor.fpa-pixel-detector',
  ]
####



def test_direct_fpa_ray_adapter_rejects_outside_applicability_result() -> None:
  from tests.src.providers.test_curved_gray_ray_transfer import _definition

  session = CurvedGrayRayTransferProvider().create_session(definition=_definition())
  snapshot = session.create_snapshot(
    time_s=4.0,
    source_pose=Pose(frame_id='world', translation_m=(0.0, 0.0, 0.0), rotation_xyzw=(0.0, 0.0, 0.0, 1.0)),
    dynamic_state={'throttle_fraction': 0.5},
    ambient_state={'altitude_m': 1000.0},
  )
  try:
    request = SpectralRayTransferRequest(
      ray_frame_id='sensor',
      ray_origins_m=((-1.0, 0.0, 0.0),),
      ray_directions=((1.0, 0.0, 0.0),),
      ray_t_min_m=(0.0,),
      ray_t_max_m=(5.0,),
      wavelengths_m=(1.0e-6, 2.0e-6),
    )
    result = snapshot.evaluate(SPECTRAL_RAY_TRANSFER_V1, request)
  finally:
    session.close()
  ####

  outside_metadata = result.metadata.model_copy(
    update={
      'applicability': ApplicabilityReport(
        status=ApplicabilityStatus.OUTSIDE,
        reasons=('outside fixture applicability',),
      )
    }
  )
  outside_result = result.model_copy(update={'metadata': outside_metadata})
  base = _inputs()

  with pytest.raises(ValueError, match='outside-applicability'):
    integrate_spectral_ray_result_to_fpa(
      request,
      outside_result,
      geometry=FpaPixelGeometry(
        width_px=1,
        height_px=1,
        ray_pixel_indices_row_col=((0, 0),),
        ray_collection_weights_m2_sr=(1.0e-6,),
        camera_optics=base.camera_optics,
        ray_request_digest_sha256=canonical_digest(request),
      ),
      detector=DetectorResponse(
        wavelengths_m=(1.0e-6, 2.0e-6),
        quantum_efficiency=(0.5, 0.5),
        optical_throughput=(1.0, 1.0),
      ),
      exposure_s=1.0,
    )
  ####
####
