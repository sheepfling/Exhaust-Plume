from __future__ import annotations

from exhaust_plume.validation import digitize_fpa_noise_realization
from exhaust_plume.validation import realize_fpa_detector_noise
from pydantic import ValidationError
from dataclasses import replace
from math import atan

import pytest

from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.api import InvalidSamplePolicy
from exhaust_plume.api.v1 import (
  CanonicalFpaVisualizationData as PublicCanonicalFpaVisualizationData,
  extract_canonical_visualization_data as public_extract_canonical_visualization_data,
  extract_fpa_visualization_data as public_extract_fpa_visualization_data,
)
from exhaust_plume.contracts import (
  CanonicalFpaVisualizationData,
  extract_canonical_visualization_data,
  extract_fpa_visualization_data,
)
from exhaust_plume.validation import (
  FPA_CLAIM_CEILING,
  FPA_PIXEL_DETECTOR_OPERATOR_ID,
  FPA_PINHOLE_RECTILINEAR_PROJECTION_MODEL_ID,
  DetectorResponse,
  FpaCameraOptics,
  FpaDigitizationPolicy,
  FpaDisplayLayer,
  FpaPixelGeometry,
  FpaPointSpreadFunction,
  FpaSourceReference,
  FpaSourceAdmissionRule,
  FpaSourceAdmissionStatus,
  FpaViewSelection,
  FpaVisualizationInput,
  FpaVisualizationSpec,
  digitize_expected_electrons,
  evaluate_fpa_source_admission,
  integrate_ray_transfer_to_fpa,
  project_fpa_view,
)
import exhaust_plume.validation.fpa_visualization as fpa_visualization_module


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


def _inputs(
    *,
    point_spread_function: FpaPointSpreadFunction | None = None,
) -> FpaVisualizationInput:
  camera = FpaCameraOptics(
    camera_id='camera-test',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 6.0e-6),
    principal_point_px=(0.5, 0.5),
    aperture_area_m2=1.0e-4,
    angular_projection_model_id=FPA_PINHOLE_RECTILINEAR_PROJECTION_MODEL_ID,
    point_spread_function=point_spread_function,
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
  source = _source()
  image = replace(image, source_binding=source.ray_source_binding)
  policy = FpaDigitizationPolicy(
    electrons_per_count=1.0e10,
    bit_depth=12,
    policy_id='adc-test',
  )
  digitized = digitize_expected_electrons(image, policy=policy)
  return FpaVisualizationInput(
    image=image,
    source=source,
    detector_response=detector,
    digitized=digitized,
    digitization_policy=policy,
    camera_optics=camera,
  )
####


def test_source_admission_is_exact_and_keeps_preview_available(monkeypatch) -> None:
  source = _source()
  closed_decision = evaluate_fpa_source_admission(source)
  assert closed_decision.status is FpaSourceAdmissionStatus.BLOCKED_NO_QUALIFIED_RULE
  assert closed_decision.source_fidelity_sha256 == canonical_digest(
    dict(source.source_fidelity)
  )
  assert _inputs().source == source

  rule = FpaSourceAdmissionRule(
    rule_id='reviewed-test-rule',
    capability_id=source.capability_id,
    provider_id=source.provider_id,
    source_fidelity_sha256=canonical_digest(dict(source.source_fidelity)),
    applicability_domain_sha256=canonical_digest({}),
    evidence_id='reviewed-test-evidence',
    evidence_sha256='c' * 64,
  )
  monkeypatch.setattr(
    fpa_visualization_module,
    'FPA_SOURCE_ADMISSION_RULES',
    (rule,),
  )
  admitted = evaluate_fpa_source_admission(source)
  assert admitted.admitted
  assert admitted.admission_rule_id == 'reviewed-test-rule'
  assert admitted.evidence_id == 'reviewed-test-evidence'
  failed_source = source.model_copy(update={'source_status': 'FAILED'})
  assert (
    evaluate_fpa_source_admission(failed_source).status
    is FpaSourceAdmissionStatus.BLOCKED_SOURCE_NOT_ELIGIBLE
  )
  outside_source = source.model_copy(
    update={
      'source_applicability': {
        'supported': False,
        'status': 'outside',
        'domain': {},
      }
    }
  )
  assert (
    evaluate_fpa_source_admission(outside_source).status
    is FpaSourceAdmissionStatus.BLOCKED_SOURCE_NOT_ELIGIBLE
  )

  changed_fidelity = source.model_copy(
    update={'source_fidelity': {'model_fidelity': 'DIFFERENT'}}
  )
  assert (
    evaluate_fpa_source_admission(changed_fidelity).status
    is FpaSourceAdmissionStatus.BLOCKED_NO_QUALIFIED_RULE
  )
  changed_domain = source.model_copy(
    update={
      'source_applicability': {
        'supported': True,
        'domain': {'altitude_km': (10.0, 20.0)},
      }
    }
  )
  assert (
    evaluate_fpa_source_admission(changed_domain).status
    is FpaSourceAdmissionStatus.BLOCKED_NO_QUALIFIED_RULE
  )
####


def test_fpa_projection_preserves_source_identity_and_declared_pixel_coordinates() -> None:
  inputs = _inputs()
  spec = FpaVisualizationSpec.for_input(
    inputs,
    view_kind='fpa.pixel-inspector',
    selection=FpaViewSelection(row_index=1, column_index=0),
  )
  projection = project_fpa_view(inputs, spec)

  assert projection.schema == 'plume.visualization.fpa-view@5'
  assert projection.source.content_sha256 == 'a' * 64
  assert projection.operator_ids == (
    FPA_PIXEL_DETECTOR_OPERATOR_ID,
    'op.sensor.fpa-digitization',
  )
  assert projection.selected_pixel.row_index == 1
  assert projection.selected_pixel.column_index == 0
  assert projection.selected_pixel.image_plane_xy_m == pytest.approx((-2.5e-6, 3.0e-6))
  assert projection.detector_wavelengths_m == inputs.detector_response.wavelengths_m
  assert projection.layer_quantity == 'expected_photoelectrons'
  assert projection.layer_unit == 'electron'
  assert projection.layer_axes == ('row_px', 'column_px')
  assert projection.angular_projection_model_id == 'pinhole-rectilinear-v1'
  assert projection.on_axis_pixel_ifov_rad == pytest.approx((1.0e-4, 1.2e-4))
  assert projection.field_of_view_rad == pytest.approx(
    (2.0 * atan(1.0e-4), 2.0 * atan(1.2e-4))
  )
  assert projection.view_spec_digest_sha256 == spec.digest_sha256()
  assert projection.input_content_sha256 == spec.input_content_sha256
  assert projection.claim_ceiling == FPA_CLAIM_CEILING
  assert projection.model_dump()['source']['content_sha256'] == 'a' * 64
  assert projection.model_dump()['input_content_sha256'] == spec.input_content_sha256
####


def test_fpa_projection_reports_exact_psf_configuration_and_lineage() -> None:
  psf = FpaPointSpreadFunction(
    model_id='projection-delta-psf-v1',
    kernel_weights=((1.0,),),
  )
  inputs = _inputs(point_spread_function=psf)
  spec = FpaVisualizationSpec.for_input(
    inputs,
    view_kind='fpa.psf-inspector',
  )

  projection = project_fpa_view(inputs, spec)
  dumped = projection.model_dump()

  assert projection.operator_ids[:2] == (
    'op.sensor.fpa-point-spread',
    FPA_PIXEL_DETECTOR_OPERATOR_ID,
  )
  assert projection.point_spread_operator_id == 'op.sensor.fpa-point-spread'
  assert projection.point_spread_function_id == psf.model_id
  assert projection.point_spread_function_sha256 == psf.digest_sha256
  assert projection.point_spread_spectral_scope == 'achromatic'
  assert projection.point_spread_edge_policy == 'mask-incomplete-support'
  assert projection.point_spread_kernel_weights == ((1.0,),)
  assert dumped['point_spread_kernel_weights'] == [[1.0]]
####


def test_fpa_uses_shared_canonical_visualization_dispatch_with_exact_view_spec() -> None:
  inputs = _inputs()
  spec = FpaVisualizationSpec.for_input(
    inputs,
    view_kind='fpa.pixel-inspector',
    selection=FpaViewSelection(row_index=1, column_index=0),
    display_layer=FpaDisplayLayer.DIGITIZED_COUNTS,
  )

  data = extract_canonical_visualization_data(inputs, fpa_view_spec=spec)
  direct_data = extract_fpa_visualization_data(inputs, view_spec=spec)
  via_public_api = public_extract_canonical_visualization_data(
    inputs,
    fpa_view_spec=spec,
  )
  via_public_direct = public_extract_fpa_visualization_data(
    inputs,
    view_spec=spec,
  )

  assert isinstance(data, CanonicalFpaVisualizationData)
  assert direct_data == data
  assert via_public_direct == data
  assert isinstance(via_public_api, PublicCanonicalFpaVisualizationData)
  assert data.view_spec == spec
  assert data.projection.source == inputs.source
  assert data.projection.selected_pixel.row_index == 1
  assert data.projection.selected_pixel.column_index == 0
  assert data.projection.detector_wavelengths_m == inputs.detector_response.wavelengths_m
  assert data.projection.layer_values[0][0] == float(inputs.digitized.counts[0][0])
  assert data.projection.layer_quantity == 'digitized_counts'
  assert data.projection.layer_unit == 'count'
  assert data.projection.layer_axes == ('row_px', 'column_px')
  assert data.projection.validity_mask == inputs.image.validity_mask
  assert data.projection.input_content_sha256 == spec.input_content_sha256
  dumped = data.model_dump()
  assert dumped['schema'] == 'plume.visualization.canonical.fpa@1'
  assert dumped['view_spec_digest_sha256'] == spec.digest_sha256()
  assert dumped['projection'] == data.projection.model_dump()

  with pytest.raises(TypeError, match='exact view spec'):
    extract_canonical_visualization_data(inputs)
  ####

  mismatched_spec = FpaVisualizationSpec.for_source(
    inputs.source.model_copy(update={'content_sha256': 'b' * 64}),
    view_kind='fpa.pixel-inspector',
  )
  with pytest.raises(ValueError, match='different source result'):
    extract_canonical_visualization_data(inputs, fpa_view_spec=mismatched_spec)
  ####

  changed_image = replace(
    inputs.image,
    expected_electrons=(
      (inputs.image.expected_electrons[0][0] + 1.0, inputs.image.expected_electrons[0][1]),
      inputs.image.expected_electrons[1],
    ),
  )
  changed_inputs = replace(
    inputs,
    image=changed_image,
    digitized=digitize_expected_electrons(changed_image, policy=inputs.digitization_policy),
  )
  with pytest.raises(ValueError, match='image_content_sha256 does not match'):
    project_fpa_view(changed_inputs, spec)
  ####

  other_view_spec = FpaVisualizationSpec.for_input(
    inputs,
    view_kind='fpa.pixel-inspector',
    selection=FpaViewSelection(row_index=0, column_index=1),
    display_layer=FpaDisplayLayer.EXPECTED_ELECTRONS,
  )
  with pytest.raises(ValueError, match='exact view spec identity'):
    CanonicalFpaVisualizationData(
      view_spec=other_view_spec,
      projection=data.projection,
    )
  ####
####


def test_fpa_visualization_requires_success_and_explicit_in_domain_source() -> None:
  inputs = _inputs()
  ineligible_sources = (
    inputs.source.model_copy(
      update={
        'source_status': 'outside',
        'source_applicability': {'status': 'outside'},
      }
    ),
    inputs.source.model_copy(
      update={
        'source_status': 'FAILED',
        'source_applicability': {'supported': True},
      }
    ),
    inputs.source.model_copy(
      update={'source_applicability': {}}
    ),
  )

  for source in ineligible_sources:
    with pytest.raises(ValueError, match='FPA|applicability|ineligible'):
      replace(inputs, source=source)
    ####
  ####
####


def test_fpa_projection_supports_counts_and_detector_response_views() -> None:
  inputs = _inputs()
  counts = project_fpa_view(
    inputs,
    FpaVisualizationSpec.for_input(
      inputs,
      view_kind='fpa.counts',
      display_layer=FpaDisplayLayer.DIGITIZED_COUNTS,
    ),
  )
  response = project_fpa_view(
    inputs,
    FpaVisualizationSpec.for_input(
      inputs,
      view_kind='fpa.detector-response',
      display_layer=FpaDisplayLayer.DETECTOR_RESPONSE,
    ),
  )

  assert counts.layer_values[0][0] == float(inputs.digitized.counts[0][0])
  assert counts.layer_unit == 'count'
  assert counts.layer_axes == ('row_px', 'column_px')
  assert response.detector_wavelengths_m == inputs.detector_response.wavelengths_m
  assert response.electron_response_per_joule == inputs.detector_response.electron_response_per_joule
  assert response.layer_unit == 'electron/J'
  assert response.layer_axes == ('wavelength_m', 'response_sample')
  assert response.validity_mask == ((True,), (True,), (True,))
####


def test_fpa_projection_rejects_unbound_specs_and_missing_deterministic_layers() -> None:
  inputs = _inputs()
  with pytest.raises(ValueError, match='bind exact input content'):
    project_fpa_view(
      inputs,
      FpaVisualizationSpec.for_source(inputs.source, view_kind='fpa.overview'),
    )
  ####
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
      FpaVisualizationSpec.for_input(
        no_counts,
        view_kind='fpa.counts',
        display_layer=FpaDisplayLayer.DIGITIZED_COUNTS,
      ),
    )
  ####
####


def test_fpa_visualization_rejects_bound_image_paired_with_another_source() -> None:
  inputs = _inputs()
  unbound_image = replace(inputs.image, source_binding=None)
  with pytest.raises(ValueError, match='requires an image bound to its exact source result'):
    FpaVisualizationInput(image=unbound_image, source=inputs.source)
  ####

  bound_image = replace(
    inputs.image,
    source_binding=inputs.source.ray_source_binding,
  )
  FpaVisualizationInput(image=bound_image, source=inputs.source)

  wrong_source = inputs.source.model_copy(update={'snapshot_id': 'other-snapshot'})
  with pytest.raises(ValueError, match='binding must match'):
    FpaVisualizationInput(image=bound_image, source=wrong_source)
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
      FpaVisualizationSpec.for_input(
        invalid_inputs,
        view_kind='fpa.overview',
        invalid_sample_policy=InvalidSamplePolicy.REJECT,
      ),
    )
  ####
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



def test_fpa_view_selection_rejects_wavelength_selection_for_band_pixels() -> None:
  with pytest.raises(ValidationError, match='wavelength_index'):
    FpaViewSelection(row_index=0, column_index=0, wavelength_index=1)
  ####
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
