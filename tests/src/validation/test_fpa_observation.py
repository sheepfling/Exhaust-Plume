from __future__ import annotations

from dataclasses import replace
from math import sqrt

import pytest
from pydantic import ValidationError

from exhaust_plume.validation import (
  ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID,
  FPA_DIGITIZATION_OPERATOR_ID,
  FPA_PIXEL_DETECTOR_OPERATOR_ID,
  FpaCountObservation,
  FpaDigitizationPolicy,
  FpaDigitizedExpectation,
  FpaPixelImage,
  FpaPredictionContext,
  compare_fpa_count_observation,
  digitize_expected_electrons,
)


def _expected() -> tuple[FpaPixelImage, FpaDigitizedExpectation]:
  image = FpaPixelImage(
    width_px=2,
    height_px=2,
    wavelengths_m=(1.0e-6, 2.0e-6),
    exposure_s=0.01,
    expected_electrons=((10.0, 20.0), (30.0, 40.0)),
    dark_electrons=((0.0, 0.0), (0.0, 0.0)),
    noise_variance_e2=((10.0, 20.0), (30.0, 40.0)),
    validity_mask=((True, True), (False, True)),
    source_semantics='source-only',
    detector_response_id='detector-response-r3',
    camera_optics_id='camera-optics-r2',
    camera_mapping_model_id='mapping-r4',
  )
  policy = FpaDigitizationPolicy(
    electrons_per_count=1.0,
    bit_depth=8,
    policy_id='adc-calibration-r7',
  )
  return image, digitize_expected_electrons(image, policy=policy)
####


def _observation(**updates: object) -> FpaCountObservation:
  values: dict[str, object] = {
    'observation_id': 'obs-001',
    'benchmark_id': 'bench-01',
    'case_id': 'case-03',
    'sample_id': 'sample-9',
    'source_id': 'camera-run-12',
    'source_data_sha256': 'a' * 64,
    'frame_id': 'camera-frame',
    'time_s': 4.0,
    'width_px': 2,
    'height_px': 2,
    'counts': ((11, 255), (123, 45)),
    'validity_mask': ((True, True), (True, True)),
    'saturated_mask': ((False, True), (False, False)),
    'uncertainty_std_counts': ((1.0, 1.0), (1.0, 2.0)),
    'exposure_s': 0.01,
    'detector_response_id': 'detector-response-r3',
    'camera_optics_id': 'camera-optics-r2',
    'camera_mapping_model_id': 'mapping-r4',
    'digitization_policy_id': 'adc-calibration-r7',
    'digitization_bit_depth': 8,
  }
  values.update(updates)
  return FpaCountObservation(**values)
####


def _prediction_context(
  image: FpaPixelImage | None = None,
  **updates: object,
) -> FpaPredictionContext:
  if image is None:
    image, _ = _expected()
  ####
  values: dict[str, object] = {
    'benchmark_id': 'bench-01',
    'case_id': 'case-03',
    'sample_id': 'sample-9',
    'frame_id': 'camera-frame',
    'time_s': 4.0,
    'provider_id': 'provider-demo',
    'model_lineage_id': 'model-demo-v2',
    'model_state_sha256': 'b' * 64,
    'expected_image_sha256': image.content_sha256,
    'source_result_sha256': image.ray_result_digest_sha256,
    'digitization_bit_depth': 8,
  }
  values.update(updates)
  return FpaPredictionContext(**values)
####


def test_fpa_count_comparison_preserves_masks_lineage_and_count_metrics() -> None:
  image, expected_counts = _expected()
  observation = _observation()
  report = compare_fpa_count_observation(
    observation,
    _prediction_context(),
    image,
    expected_counts,
  )

  assert report.status == 'computed'
  assert report.claim_status == 'diagnostic-only'
  assert report.residual_units == 'ADC-count'
  assert report.comparison_mask == ((True, False), (False, True))
  assert report.residual_counts == ((1.0, None), (None, 5.0))
  assert report.comparable_pixel_count == 2
  assert report.invalid_observation_pixel_count == 0
  assert report.invalid_prediction_pixel_count == 1
  assert report.saturated_observation_pixel_count == 1
  assert report.observation_uncertainty_pixel_count == 4
  assert report.mean_error_counts == pytest.approx(3.0)
  assert report.mean_absolute_error_counts == pytest.approx(3.0)
  assert report.root_mean_square_error_counts == pytest.approx(sqrt(13.0))
  assert report.maximum_absolute_error_counts == pytest.approx(5.0)
  assert report.observation_sha256 == observation.content_sha256
  assert report.expected_image_sha256 == image.content_sha256
  assert report.model_state_sha256 == 'b' * 64
####


@pytest.mark.parametrize(
  ('context_update', 'message'),
  (
    ({'time_s': 4.1}, 'time_s'),
    ({'sample_id': 'different-sample'}, 'sample_id'),
    ({'frame_id': 'different-frame'}, 'frame_id'),
    ({'digitization_bit_depth': 10}, 'digitization_bit_depth'),
  ),
)
def test_fpa_count_comparison_rejects_detached_sample_or_adc_context(
  context_update: dict[str, object],
  message: str,
) -> None:
  image, expected_counts = _expected()
  with pytest.raises(ValueError, match=message):
    compare_fpa_count_observation(
      _observation(),
      _prediction_context(**context_update),
      image,
      expected_counts,
    )
  ####
####


def test_fpa_count_comparison_rejects_changed_detector_or_operator_lineage() -> None:
  image, expected_counts = _expected()
  with pytest.raises(ValueError, match='detector_response_id'):
    compare_fpa_count_observation(
      _observation(detector_response_id='different-detector'),
      _prediction_context(),
      image,
      expected_counts,
    )
  ####
  with pytest.raises(ValidationError, match='supported FPA operator composition'):
    _prediction_context(operator_chain=(
      FPA_PIXEL_DETECTOR_OPERATOR_ID,
      'op.unsupported-remap',
      FPA_DIGITIZATION_OPERATOR_ID,
    ))
  ####
  with pytest.raises(ValueError, match='exact expected image operators'):
    compare_fpa_count_observation(
      _observation(operator_chain=(
        ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID,
        FPA_PIXEL_DETECTOR_OPERATOR_ID,
        FPA_DIGITIZATION_OPERATOR_ID,
      )),
      _prediction_context(image=image),
      image,
      expected_counts,
    )
  ####
####


def test_fpa_count_comparison_returns_no_metrics_when_every_pixel_is_censored() -> None:
  image, expected_counts = _expected()
  observation = _observation(
    counts=((255, 255), (255, 255)),
    saturated_mask=((True, True), (True, True)),
  )
  report = compare_fpa_count_observation(
    observation, _prediction_context(), image, expected_counts,
  )
  assert report.status == 'no-comparable-pixels'
  assert report.comparable_pixel_count == 0
  assert report.root_mean_square_error_counts is None
  assert report.comparison_mask == ((False, False), (False, False))
####


def test_fpa_count_comparison_rejects_prediction_outside_declared_adc_range() -> None:
  image, expected_counts = _expected()
  out_of_range = replace(expected_counts, counts=((256, 20), (0, 40)))
  with pytest.raises(ValueError, match='ADC range'):
    compare_fpa_count_observation(
      _observation(), _prediction_context(), image, out_of_range,
    )
  ####
####


def test_fpa_count_comparison_rejects_counts_from_a_different_expected_image() -> None:
  image, expected_counts = _expected()
  other_image = replace(image, expected_electrons=((11.0, 20.0), (30.0, 40.0)))
  with pytest.raises(ValueError, match='exact expected image'):
    compare_fpa_count_observation(
      _observation(),
      _prediction_context(image=other_image),
      other_image,
      expected_counts,
    )
  ####
####


def test_fpa_count_comparison_rejects_detached_camera_calibration() -> None:
  image, counts = _expected()
  detached = replace(counts, camera_calibration_digest_sha256='c' * 64)
  with pytest.raises(ValueError, match='exact camera calibration'):
    compare_fpa_count_observation(_observation(), _prediction_context(image), image, detached)
  ####
####


def test_fpa_comparison_context_binds_the_exact_expected_image() -> None:
  image, _ = _expected()
  other_image = replace(image, expected_electrons=((11.0, 20.0), (30.0, 40.0)))
  other_counts = digitize_expected_electrons(
    other_image,
    policy=FpaDigitizationPolicy(
      electrons_per_count=1.0,
      bit_depth=8,
      policy_id='adc-calibration-r7',
    ),
  )
  with pytest.raises(ValueError, match='context must bind to the exact expected image'):
    compare_fpa_count_observation(
      _observation(),
      _prediction_context(image=image),
      other_image,
      other_counts,
    )
  ####
####


def test_fpa_comparison_operator_chain_matches_applied_atmospheric_path() -> None:
  image, _ = _expected()
  image = replace(
    image,
    atmospheric_path_operator_id=ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID,
    atmospheric_path_layer_digest='c' * 64,
    atmospheric_path_layer_ids=('atmosphere-01',),
  )
  expected_counts = digitize_expected_electrons(
    image,
    policy=FpaDigitizationPolicy(
      electrons_per_count=1.0,
      bit_depth=8,
      policy_id='adc-calibration-r7',
    ),
  )
  applied_chain = (
    ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID,
    FPA_PIXEL_DETECTOR_OPERATOR_ID,
    FPA_DIGITIZATION_OPERATOR_ID,
  )
  report = compare_fpa_count_observation(
    _observation(operator_chain=applied_chain),
    _prediction_context(image=image, operator_chain=applied_chain),
    image,
    expected_counts,
  )
  assert report.status == 'computed'
  with pytest.raises(ValueError, match='exact expected image operators'):
    compare_fpa_count_observation(
      _observation(operator_chain=(
        FPA_PIXEL_DETECTOR_OPERATOR_ID,
        FPA_DIGITIZATION_OPERATOR_ID,
      )),
      _prediction_context(
        image=image,
        operator_chain=(
          FPA_PIXEL_DETECTOR_OPERATOR_ID,
          FPA_DIGITIZATION_OPERATOR_ID,
        ),
      ),
      image,
      expected_counts,
    )
  ####
####


def test_fpa_count_comparison_binds_prediction_context_to_the_ray_result() -> None:
  image, expected_counts = _expected()
  image = replace(image, ray_result_digest_sha256='a' * 64)
  expected_counts = replace(
    expected_counts,
    source_image_sha256=image.content_sha256,
  )
  context = _prediction_context(image=image, source_result_sha256='a' * 64)
  report = compare_fpa_count_observation(
    _observation(), context, image, expected_counts,
  )
  assert report.source_result_sha256 == 'a' * 64
  with pytest.raises(ValueError, match='same ray-transfer result'):
    compare_fpa_count_observation(
      _observation(),
      _prediction_context(image=image, source_result_sha256='b' * 64),
      image,
      expected_counts,
    )
  ####
####


def test_fpa_count_observation_validates_count_range_and_saturation_semantics() -> None:
  with pytest.raises(ValidationError, match='ADC range'):
    _observation(counts=((256, 255), (123, 45)))
  ####
  with pytest.raises(ValidationError, match='ADC rail'):
    _observation(saturated_mask=((True, False), (False, False)))
  ####
####


def test_fpa_count_observation_digest_is_deterministic_and_input_image_is_unchanged() -> None:
  image, expected_counts = _expected()
  observation = _observation()
  first_digest = observation.content_sha256
  assert _observation().content_sha256 == first_digest
  assert image.validity_mask == ((True, True), (False, True))
  assert expected_counts.counts == ((10, 20), (0, 40))
####
