from __future__ import annotations

from dataclasses import replace

import pytest
from pydantic import ValidationError

from exhaust_plume.api import InvalidSamplePolicy
from exhaust_plume.validation import (
  FPA_CLAIM_CEILING,
  FPA_PIXEL_DETECTOR_OPERATOR_ID,
  DetectorResponse,
  FpaCameraOptics,
  FpaDigitizationPolicy,
  FpaDisplayLayer,
  FpaPixelGeometry,
  FpaSourceReference,
  FpaViewSelection,
  FpaVisualizationInput,
  FpaVisualizationSpec,
  digitize_fpa_noise_realization,
  digitize_expected_electrons,
  integrate_ray_transfer_to_fpa,
  project_fpa_view,
  realize_fpa_detector_noise,
)


def _source() -> FpaSourceReference:
  return FpaSourceReference(
    capability_id='plume.optical.spectral-ray-transfer@1',
    schema_version='1.0.0',
    provider_id='provider-test',
    session_id='session-test',
    snapshot_id='snapshot-test',
    content_sha256='a' * 64,
    frame_id='sensor',
    source_status='OK',
    source_fidelity={'model_fidelity': 'PRESCRIBED'},
    source_applicability={'supported': True},
    source_provenance={'model_id': 'test'},
  )
####


def test_fpa_source_metadata_cannot_change_after_capture() -> None:
  source = _source()
  nested = {'chain': [{'provider': 'original'}]}
  payload = source.model_dump()
  payload['source_provenance'] = nested
  captured = FpaSourceReference.model_validate(payload)
  nested['chain'][0]['provider'] = 'changed'
  assert captured.source_provenance['chain'][0]['provider'] == 'original'
  with pytest.raises(TypeError):
    captured.source_provenance['chain'][0]['provider'] = 'changed'
  ####
  with pytest.raises(TypeError):
    captured.source_fidelity['model_fidelity'] = 'changed'
  ####
  assert FpaSourceReference.model_validate_json(captured.model_dump_json()) == captured
####


def _inputs() -> FpaVisualizationInput:
  camera = FpaCameraOptics(
    camera_id='camera-test',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 6.0e-6),
    principal_point_px=(0.5, 0.5),
    aperture_area_m2=1.0e-4,
  )
  geometry = FpaPixelGeometry(
    width_px=2,
    height_px=2,
    ray_pixel_indices_row_col=((0, 0), (0, 1), (1, 0), (1, 1)),
    ray_collection_weights_m2_sr=(1.0e-6, 2.0e-6, 3.0e-6, 4.0e-6),
    camera_optics=camera,
  )
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
    quantum_efficiency=(0.5, 0.6, 0.7),
    optical_throughput=(0.8, 0.9, 1.0),
    response_id='detector-test',
  )
  image = integrate_ray_transfer_to_fpa(
    detector.wavelengths_m,
    ((1.0, 2.0, 3.0),) * 4,
    geometry=geometry,
    detector=detector,
    exposure_s=2.0,
  )
  policy = FpaDigitizationPolicy(
    electrons_per_count=1.0e10,
    bit_depth=12,
    policy_id='adc-test',
  )
  digitized = digitize_expected_electrons(image, policy=policy)
  return FpaVisualizationInput(
    image=image,
    source=_source(),
    detector_response=detector,
    digitized=digitized,
    digitization_policy=policy,
    camera_optics=camera,
  )
####


def test_fpa_projection_preserves_source_identity_and_declared_pixel_coordinates() -> None:
  inputs = _inputs()
  spec = FpaVisualizationSpec.for_source(
    inputs.source,
    view_kind='fpa.pixel-inspector',
    selection=FpaViewSelection(row_index=1, column_index=0),
  )
  projection = project_fpa_view(inputs, spec)

  assert projection.schema == 'plume.visualization.fpa-view@5'
  assert spec.spec_schema == 'plume.visualization.fpa-spec@4'
  assert projection.source.content_sha256 == 'a' * 64
  assert projection.image_content_sha256 == inputs.image.content_sha256
  assert projection.operator_ids == (
    FPA_PIXEL_DETECTOR_OPERATOR_ID,
    'op.sensor.fpa-digitization',
  )
  assert projection.selected_pixel.row_index == 1
  assert projection.selected_pixel.column_index == 0
  assert projection.selected_pixel.image_plane_xy_m == pytest.approx((-2.5e-6, 3.0e-6))
  assert projection.wavelengths_m == inputs.image.wavelengths_m
  assert (
    projection.camera_calibration_digest_sha256
    == inputs.image.camera_calibration_digest_sha256
  )
  assert projection.pixel_signal_spectral_semantics == 'band-integrated'
  assert projection.selected_pixel.expected_electrons == inputs.image.expected_electrons[1][0]
  assert projection.claim_ceiling == FPA_CLAIM_CEILING
  dumped = projection.model_dump()
  assert dumped['source']['content_sha256'] == 'a' * 64
  assert dumped['pixel_signal_spectral_semantics'] == 'band-integrated'
  assert dumped['camera_calibration_digest_sha256'] == (
    inputs.image.camera_calibration_digest_sha256
  )
  assert 'selected_wavelength_m' not in dumped
####


def test_fpa_view_selection_rejects_wavelength_selection_for_band_pixels() -> None:
  with pytest.raises(ValidationError, match='wavelength_index'):
    FpaViewSelection(row_index=0, column_index=0, wavelength_index=1)
  ####
####


def test_fpa_projection_supports_counts_and_detector_response_views() -> None:
  inputs = _inputs()
  counts = project_fpa_view(
    inputs,
    FpaVisualizationSpec.for_source(
      inputs.source,
      view_kind='fpa.counts',
      display_layer=FpaDisplayLayer.DIGITIZED_COUNTS,
    ),
  )
  response = project_fpa_view(
    inputs,
    FpaVisualizationSpec.for_source(
      inputs.source,
      view_kind='fpa.detector-response',
      display_layer=FpaDisplayLayer.DETECTOR_RESPONSE,
    ),
  )

  assert counts.layer_values[0][0] == float(inputs.digitized.counts[0][0])
  assert response.detector_wavelengths_m == inputs.detector_response.wavelengths_m
  assert response.electron_response_per_joule == inputs.detector_response.electron_response_per_joule
####


def test_fpa_projection_binds_and_separates_seeded_detector_and_adc_samples() -> None:
  base = _inputs()
  image = replace(
    base.image,
    expected_electrons=((1_000_000.0, 10.0), (0.0, 0.0)),
    noise_variance_e2=((1_000_000.0, 10.0), (0.0, 0.0)),
    full_well_capacity_e=100,
  )
  detector = replace(base.detector_response, full_well_capacity_e=100)
  policy = FpaDigitizationPolicy(
    electrons_per_count=1000.0,
    bit_depth=8,
    policy_id='seeded-view-test-adc',
  )
  noise = realize_fpa_detector_noise(image, seed=17)
  sampled_digitized = digitize_fpa_noise_realization(noise, policy=policy)
  inputs = FpaVisualizationInput(
    image=image,
    source=base.source,
    detector_response=detector,
    digitized=digitize_expected_electrons(image, policy=policy),
    noise_realization=noise,
    sampled_digitized=sampled_digitized,
    digitization_policy=policy,
    camera_optics=base.camera_optics,
  )
  spec = FpaVisualizationSpec.for_input(
    inputs,
    view_kind='fpa.sampled-electrons',
    selection=FpaViewSelection(row_index=0, column_index=0),
    display_layer=FpaDisplayLayer.SAMPLED_MEASURED_ELECTRONS,
  )
  measured = project_fpa_view(inputs, spec)

  assert measured.image_content_sha256 == image.content_sha256
  assert measured.noise_realization_sha256 == noise.content_sha256
  assert measured.sampled_digitized_sha256 == sampled_digitized.content_sha256
  assert measured.full_well_capacity_e == 100
  assert measured.sampled_charge_e == noise.photo_and_dark_electrons
  assert measured.stored_electrons == noise.stored_electrons
  assert measured.sampled_measured_electrons == noise.measured_electrons
  assert measured.detector_saturated_mask == noise.saturated_mask
  assert measured.sampled_digitized_counts == sampled_digitized.counts
  assert measured.sampled_adc_saturated_mask == sampled_digitized.saturated_mask
  assert noise.saturated_mask[0][0] is True
  assert inputs.digitized.saturated_mask[0][0] is True
  assert sampled_digitized.saturated_mask[0][0] is False
  assert measured.selected_pixel.detector_saturated is True
  assert measured.selected_pixel.sampled_adc_saturated is False
  assert measured.layer_values[0][0] == noise.measured_electrons[0][0]
  dumped = measured.model_dump()
  assert dumped['image_content_sha256'] == image.content_sha256
  assert dumped['noise_realization_sha256'] == noise.content_sha256
  assert dumped['sampled_digitized_sha256'] == sampled_digitized.content_sha256
  assert dumped['selected_pixel']['sampled_digitized_count'] == sampled_digitized.counts[0][0]

  adc_spec = spec.model_copy(update={
    'view_kind': 'fpa.sampled-adc',
    'display_layer': FpaDisplayLayer.SAMPLED_DIGITIZED_COUNTS,
  })
  sampled_counts = project_fpa_view(inputs, adc_spec)
  assert sampled_counts.layer_values[0][0] == float(sampled_digitized.counts[0][0])
####


def test_sampled_fpa_view_rejects_a_spec_bound_to_another_image() -> None:
  inputs = _inputs()
  spec = FpaVisualizationSpec.for_input(inputs, view_kind='fpa.expected')
  other_image = replace(inputs.image, exposure_s=inputs.image.exposure_s * 2.0)
  other_inputs = FpaVisualizationInput(image=other_image, source=inputs.source)

  with pytest.raises(ValueError, match='image_content_sha256 does not match'):
    project_fpa_view(other_inputs, spec)
  ####
####


def test_fpa_view_rejects_detector_full_well_lineage_mismatch() -> None:
  inputs = _inputs()
  detector = replace(inputs.detector_response, full_well_capacity_e=12)
  with pytest.raises(ValueError, match='full-well capacity must match'):
    FpaVisualizationInput(
      image=inputs.image,
      source=inputs.source,
      detector_response=detector,
    )
  ####
####


def test_fpa_visualization_rejects_changed_counts_and_reused_policy_id() -> None:
  inputs = _inputs()
  assert inputs.digitized is not None
  assert inputs.digitization_policy is not None
  counts = inputs.digitized.counts
  changed_counts = ((counts[0][0] + 1, *counts[0][1:]), *counts[1:])
  with pytest.raises(ValueError, match='exact image and digitization policy'):
    replace(inputs, digitized=replace(inputs.digitized, counts=changed_counts))
  ####
  with pytest.raises(ValueError, match='exact image and digitization policy'):
    replace(inputs, digitization_policy=replace(
      inputs.digitization_policy,
      offset_counts=inputs.digitization_policy.offset_counts + 100.0,
    ))
  ####
####


def test_fpa_projection_rejects_unbound_specs_and_missing_deterministic_layers() -> None:
  inputs = _inputs()
  other_source = inputs.source.model_copy(update={'content_sha256': 'b' * 64})
  with pytest.raises(ValueError, match='different source result'):
    project_fpa_view(
      inputs,
      FpaVisualizationSpec.for_source(other_source, view_kind='fpa.overview'),
    )
  ####

  no_counts = FpaVisualizationInput(
    image=inputs.image,
    source=inputs.source,
    detector_response=inputs.detector_response,
    camera_optics=inputs.camera_optics,
  )
  with pytest.raises(ValueError, match='digitized output'):
    project_fpa_view(
      no_counts,
      FpaVisualizationSpec.for_source(
        inputs.source,
        view_kind='fpa.counts',
        display_layer=FpaDisplayLayer.DIGITIZED_COUNTS,
      ),
    )
  ####

  if inputs.camera_optics is None:
    raise AssertionError('test fixture must include camera optics')
  ####
  mismatched_camera = replace(inputs.camera_optics, focal_length_m=0.06)
  with pytest.raises(ValueError, match='image calibration digest'):
    FpaVisualizationInput(
      image=inputs.image,
      source=inputs.source,
      camera_optics=mismatched_camera,
    )
  ####

  legacy_image = replace(
    inputs.image,
    camera_mapping_model_id=None,
    camera_calibration_digest_sha256=None,
  )
  legacy_inputs = FpaVisualizationInput(
    image=legacy_image,
    source=inputs.source,
    camera_optics=inputs.camera_optics,
  )
  assert legacy_inputs.image.camera_calibration_digest_sha256 is None

  other_image = replace(inputs.image, expected_electrons=((1.0, 0.0), (0.0, 0.0)))
  with pytest.raises(ValueError, match='exact source image'):
    FpaVisualizationInput(
      image=other_image,
      source=inputs.source,
      detector_response=inputs.detector_response,
      digitized=inputs.digitized,
      digitization_policy=inputs.digitization_policy,
      camera_optics=inputs.camera_optics,
    )
  ####
####


def test_fpa_projection_rejects_invalid_pixels_when_policy_is_reject() -> None:
  inputs = _inputs()
  invalid_inputs = FpaVisualizationInput(
    image=replace(inputs.image, validity_mask=((True, False), (True, True))),
    source=inputs.source,
    detector_response=inputs.detector_response,
    camera_optics=inputs.camera_optics,
  )
  with pytest.raises(ValueError, match='invalid pixels'):
    project_fpa_view(
      invalid_inputs,
      FpaVisualizationSpec.for_source(
        invalid_inputs.source,
        view_kind='fpa.overview',
        invalid_sample_policy=InvalidSamplePolicy.REJECT,
      ),
    )
  ####
####
