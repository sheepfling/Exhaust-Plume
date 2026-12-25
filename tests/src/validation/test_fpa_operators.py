from __future__ import annotations

from math import nan, sqrt
from statistics import mean, pvariance
from dataclasses import replace

import pytest

from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.validation import (
  FPA_BROWN_CONRADY_MAPPING_MODEL_ID,
  DetectorResponse,
  FPA_PINHOLE_MAPPING_MODEL_ID,
  FpaBrownConradyDistortion,
  FpaCameraOptics,
  FpaCameraPose,
  FPA_PINHOLE_RECTILINEAR_PROJECTION_MODEL_ID,
  FpaDigitizedExpectation,
  FpaDigitizationPolicy,
  FpaDigitizedSample,
  FpaNoiseRealization,
  FpaPixelImage,
  FpaPixelGeometry,
  build_brown_conrady_fpa_ray_grid,
  build_pinhole_fpa_ray_grid,
  FpaPointSpreadFunction,
  digitize_expected_electrons,
  digitize_fpa_noise_realization,
  integrate_fpa_exposure_samples,
  integrate_ray_transfer_to_fpa,
  realize_fpa_detector_noise,
)


def _geometry() -> FpaPixelGeometry:
  return FpaPixelGeometry(
    width_px=2,
    height_px=1,
    ray_pixel_indices_row_col=((0, 0), (0, 0), (0, 1)),
    ray_collection_weights_m2_sr=(0.25, 0.75, 1.0),
  )
####


def _detector() -> DetectorResponse:
  return DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
    quantum_efficiency=(1.0, 1.0, 1.0),
    optical_throughput=(1.0, 1.0, 1.0),
    dark_current_e_per_s=2.0,
    read_noise_std_e=3.0,
  )
####


def test_fpa_operator_integrates_rays_exposure_and_noise_policy() -> None:
  result = integrate_ray_transfer_to_fpa(
    (1.0e-6, 2.0e-6, 3.0e-6),
    ((2.0, 2.0, 2.0), (2.0, 2.0, 2.0), (1.0, 1.0, 1.0)),
    geometry=_geometry(),
    detector=_detector(),
    exposure_s=2.0,
  )

  expected_pixel_zero_signal = 2.0 * 2.0 * 4.0e-12 / (
    6.62607015e-34 * 299792458.0
  )
  expected_pixel_one_signal = 2.0 * 1.0 * 4.0e-12 / (
    6.62607015e-34 * 299792458.0
  )
  assert result.source_semantics == 'source-only'
  assert result.validity_mask == ((True, True),)
  assert result.expected_electrons[0][0] == pytest.approx(expected_pixel_zero_signal + 4.0)
  assert result.expected_electrons[0][1] == pytest.approx(expected_pixel_one_signal + 4.0)
  assert result.dark_electrons == ((4.0, 4.0),)
  assert result.noise_variance_e2[0][0] == pytest.approx(expected_pixel_zero_signal + 4.0 + 9.0)
  assert result.noise_variance_e2[0][1] == pytest.approx(expected_pixel_one_signal + 4.0 + 9.0)
####


def test_achromatic_psf_blurs_signal_and_masks_incomplete_sensor_support() -> None:
  kernel = tuple(
    tuple(value / 16.0 for value in row)
    for row in ((1.0, 2.0, 1.0), (2.0, 4.0, 2.0), (1.0, 2.0, 1.0))
  )
  psf = FpaPointSpreadFunction(
    model_id='symmetric-test-psf-v1',
    kernel_weights=kernel,
  )
  camera = FpaCameraOptics(
    camera_id='psf-camera',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 5.0e-6),
    principal_point_px=(2.0, 2.0),
    aperture_area_m2=1.0e-4,
    point_spread_function=psf,
  )
  geometry = FpaPixelGeometry(
    width_px=5,
    height_px=5,
    ray_pixel_indices_row_col=tuple(
      (row, column) for row in range(5) for column in range(5)
    ),
    ray_collection_weights_m2_sr=(1.0,) * 25,
    camera_optics=camera,
  )
  no_psf_geometry = FpaPixelGeometry(
    width_px=5,
    height_px=5,
    ray_pixel_indices_row_col=geometry.ray_pixel_indices_row_col,
    ray_collection_weights_m2_sr=geometry.ray_collection_weights_m2_sr,
  )
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
    quantum_efficiency=(1.0, 1.0, 1.0),
    optical_throughput=(1.0, 1.0, 1.0),
    dark_current_e_per_s=0.5,
    read_noise_std_e=2.0,
  )
  source = tuple(
    (1.0, 1.0, 1.0) if (row, column) == (2, 2) else (0.0, 0.0, 0.0)
    for row in range(5) for column in range(5)
  )

  blurred = integrate_ray_transfer_to_fpa(
    detector.wavelengths_m,
    source,
    geometry=geometry,
    detector=detector,
    exposure_s=2.0,
  )
  direct = integrate_ray_transfer_to_fpa(
    detector.wavelengths_m,
    source,
    geometry=no_psf_geometry,
    detector=detector,
    exposure_s=2.0,
  )

  original_signal = direct.expected_electrons[2][2] - direct.dark_electrons[2][2]
  assert blurred.expected_electrons[2][2] - blurred.dark_electrons[2][2] == pytest.approx(
    original_signal * 0.25
  )
  assert blurred.expected_electrons[1][2] - blurred.dark_electrons[1][2] == pytest.approx(
    original_signal * 0.125
  )
  assert sum(
    blurred.expected_electrons[row][column] - blurred.dark_electrons[row][column]
    for row in range(5) for column in range(5)
    if blurred.validity_mask[row][column]
  ) == pytest.approx(original_signal)
  assert blurred.validity_mask[0] == (False,) * 5
  assert blurred.validity_mask[1] == (False, True, True, True, False)
  assert blurred.expected_electrons[0] == (0.0,) * 5
  assert blurred.dark_electrons[2][2] == pytest.approx(1.0)
  assert blurred.noise_variance_e2[2][2] == pytest.approx(
    blurred.expected_electrons[2][2] + 4.0
  )
  assert blurred.point_spread_operator_id == 'op.sensor.fpa-point-spread'
  assert blurred.point_spread_function_id == psf.model_id
  assert blurred.point_spread_function_sha256 == psf.digest_sha256
####


def test_psf_invalidates_pixels_with_missing_or_invalid_kernel_inputs() -> None:
  psf = FpaPointSpreadFunction(
    model_id='mask-test-psf-v1',
    kernel_weights=((0.0, 0.0, 0.0), (0.0, 0.5, 0.5), (0.0, 0.0, 0.0)),
  )
  geometry = FpaPixelGeometry(
    width_px=5,
    height_px=5,
    ray_pixel_indices_row_col=tuple(
      (row, column)
      for row in range(5) for column in range(5)
      if (row, column) != (2, 2)
    ),
    ray_collection_weights_m2_sr=(1.0,) * 24,
    camera_optics=FpaCameraOptics(
      camera_id='mask-camera',
      focal_length_m=0.05,
      pixel_pitch_m=(5.0e-6, 5.0e-6),
      principal_point_px=(2.0, 2.0),
      aperture_area_m2=1.0e-4,
      point_spread_function=psf,
    ),
  )
  source = ((1.0, 1.0, 1.0),) * 24
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
    quantum_efficiency=(1.0, 1.0, 1.0),
    optical_throughput=(1.0, 1.0, 1.0),
  )
  validity = tuple(
    (pixel != (2, 3),) * len(detector.wavelengths_m)
    for pixel in geometry.ray_pixel_indices_row_col
  )

  result = integrate_ray_transfer_to_fpa(
    detector.wavelengths_m,
    source,
    geometry=geometry,
    detector=detector,
    exposure_s=1.0,
    validity_mask=validity,
  )

  assert result.validity_mask[2][2] is False
  assert result.expected_electrons[2][2] == 0.0
  assert result.validity_mask[2][4] is False
####


def test_temporal_fpa_exposure_preserves_one_exact_psf_configuration() -> None:
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
    quantum_efficiency=(1.0, 1.0, 1.0),
    optical_throughput=(1.0, 1.0, 1.0),
    dark_current_e_per_s=0.25,
  )

  def _image(
      model_id: str,
      radiance: float,
  ) -> tuple[FpaPixelImage, FpaPixelGeometry]:
    geometry = FpaPixelGeometry(
      width_px=1,
      height_px=1,
      ray_pixel_indices_row_col=((0, 0),),
      ray_collection_weights_m2_sr=(1.0,),
      camera_optics=FpaCameraOptics(
        camera_id='temporal-psf-camera',
        focal_length_m=0.05,
        pixel_pitch_m=(5.0e-6, 5.0e-6),
        principal_point_px=(0.0, 0.0),
        aperture_area_m2=1.0e-4,
        point_spread_function=FpaPointSpreadFunction(
          model_id=model_id,
          kernel_weights=((1.0,),),
        ),
      ),
    )
    image = integrate_ray_transfer_to_fpa(
      detector.wavelengths_m,
      ((radiance, radiance, radiance),),
      geometry=geometry,
      detector=detector,
      exposure_s=1.0,
    )
    return image, geometry
  ####

  first, _ = _image('temporal-psf-v1', 1.0)
  second, _ = _image('temporal-psf-v1', 2.0)
  integrated = integrate_fpa_exposure_samples(
    (0.0, 2.0),
    (first, second),
    detector=detector,
  )

  assert integrated.point_spread_function_id == 'temporal-psf-v1'
  assert integrated.point_spread_function_sha256 == first.point_spread_function_sha256
  assert integrated.point_spread_operator_id == 'op.sensor.fpa-point-spread'

  different, _ = _image('different-temporal-psf-v1', 2.0)
  with pytest.raises(ValueError, match='share one pixel grid'):
    integrate_fpa_exposure_samples(
      (0.0, 2.0),
      (first, different),
      detector=detector,
    )
  ####
####


@pytest.mark.parametrize(
  ('kernel', 'scope', 'edge_policy'),
  [
    (((1.0, 0.0), (0.0, 0.0)), 'achromatic', 'mask-incomplete-support'),
    (((0.5, 0.5),), 'achromatic', 'mask-incomplete-support'),
    (((0.5,),), 'achromatic', 'mask-incomplete-support'),
    (((1.0,),), 'chromatic', 'mask-incomplete-support'),
    (((1.0,),), 'achromatic', 'renormalize-at-edge'),
  ],
)
def test_psf_rejects_ambiguous_kernel_contract(
    kernel: tuple[tuple[float, ...], ...],
    scope: str,
    edge_policy: str,
) -> None:
  with pytest.raises(ValueError):
    FpaPointSpreadFunction(
      model_id='invalid-psf',
      kernel_weights=kernel,
      spectral_scope=scope,
      edge_policy=edge_policy,
    )
  ####
####


def test_fpa_operator_composes_background_only_when_explicitly_requested() -> None:
  result = integrate_ray_transfer_to_fpa(
    (1.0e-6, 2.0e-6, 3.0e-6),
    ((1.0, 1.0, 1.0), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0)),
    geometry=_geometry(),
    detector=DetectorResponse(
      wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
      quantum_efficiency=(1.0, 1.0, 1.0),
      optical_throughput=(1.0, 1.0, 1.0),
    ),
    exposure_s=1.0,
    background_transmittance=((0.5, 0.5, 0.5),) * 3,
    background_spectral_radiance=((2.0, 2.0, 2.0),) * 3,
  )
  source_only = integrate_ray_transfer_to_fpa(
    (1.0e-6, 2.0e-6, 3.0e-6),
    ((2.0, 2.0, 2.0),) * 3,
    geometry=_geometry(),
    detector=DetectorResponse(
      wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
      quantum_efficiency=(1.0, 1.0, 1.0),
      optical_throughput=(1.0, 1.0, 1.0),
    ),
    exposure_s=1.0,
  )
  assert result.source_semantics == 'source-plus-transmitted-background'
  assert result.expected_electrons[0][0] == pytest.approx(source_only.expected_electrons[0][0])
  assert result.expected_electrons[0][1] == pytest.approx(source_only.expected_electrons[0][1])
####


def test_fpa_operator_propagates_invalid_rays_and_rejects_partial_background() -> None:
  invalid = integrate_ray_transfer_to_fpa(
    (1.0e-6, 2.0e-6, 3.0e-6),
    ((1.0, 1.0, 1.0), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0)),
    geometry=_geometry(),
    detector=_detector(),
    exposure_s=1.0,
    validity_mask=((True, True, True), (False, False, False), (True, True, True)),
  )
  assert invalid.validity_mask == ((False, True),)
  assert invalid.expected_electrons[0][0] == 0.0
  with pytest.raises(ValueError, match='must be supplied together'):
    integrate_ray_transfer_to_fpa(
      (1.0e-6, 2.0e-6, 3.0e-6),
      ((1.0, 1.0, 1.0),) * 3,
      geometry=_geometry(),
      detector=_detector(),
      exposure_s=1.0,
      background_transmittance=((1.0, 1.0, 1.0),) * 3,
    )
  ####
####


def test_fpa_operator_requires_detector_response_coverage() -> None:
  with pytest.raises(ValueError, match='does not cover'):
    integrate_ray_transfer_to_fpa(
      (1.0e-6, 2.0e-6, 3.0e-6),
      ((1.0, 1.0, 1.0),) * 3,
      geometry=_geometry(),
      detector=DetectorResponse(
        wavelengths_m=(1.5e-6, 2.5e-6),
        quantum_efficiency=(1.0, 1.0),
        optical_throughput=(1.0, 1.0),
      ),
      exposure_s=1.0,
    )
  ####
####


def test_fpa_operator_is_deterministic() -> None:
  kwargs = {
    'geometry': _geometry(),
    'detector': _detector(),
    'exposure_s': 1.0,
  }
  first = integrate_ray_transfer_to_fpa(
    (1.0e-6, 2.0e-6, 3.0e-6),
    ((1.0, 2.0, 3.0),) * 3,
    **kwargs,
  )
  second = integrate_ray_transfer_to_fpa(
    (1.0e-6, 2.0e-6, 3.0e-6),
    ((1.0, 2.0, 3.0),) * 3,
    **kwargs,
  )
  assert first == second
####


def test_fpa_operator_preserves_declared_camera_optics_identity() -> None:
  camera = FpaCameraOptics(
    camera_id='camera-synthetic-01',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 5.0e-6),
    principal_point_px=(0.5, 0.5),
    aperture_area_m2=1.0e-4,
  )
  geometry = FpaPixelGeometry(
    width_px=1,
    height_px=1,
    ray_pixel_indices_row_col=((0, 0),),
    ray_collection_weights_m2_sr=(1.0e-6,),
    camera_optics=camera,
  )
  result = integrate_ray_transfer_to_fpa(
    (1.0e-6, 2.0e-6, 3.0e-6),
    ((1.0, 1.0, 1.0),),
    geometry=geometry,
    detector=DetectorResponse(
      wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
      quantum_efficiency=(1.0, 1.0, 1.0),
      optical_throughput=(1.0, 1.0, 1.0),
    ),
    exposure_s=1.0,
  )
  assert result.camera_optics_id == 'camera-synthetic-01'
  assert result.camera_mapping_model_id == 'declared-ray-to-pixel-mapping-v1'
  assert result.camera_calibration_digest_sha256 == canonical_digest(camera)
####


def test_pinhole_camera_projection_builds_pose_bound_pixel_center_rays() -> None:
  camera = FpaCameraOptics(
    camera_id='camera-pinhole-01',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-3, 5.0e-3),
    principal_point_px=(1.0, 1.0),
    aperture_area_m2=1.0e-4,
  )
  pose = FpaCameraPose(
    frame_id='world',
    position_m=(1.0, 2.0, 3.0),
    camera_to_world_xyzw=(0.0, 0.0, 0.0, 1.0),
  )

  request, geometry = build_pinhole_fpa_ray_grid(
    camera_pose=pose,
    camera_optics=camera,
    width_px=2,
    height_px=2,
    wavelengths_m=(2.0e-6, 4.0e-6),
    ray_t_min_m=0.0,
    ray_t_max_m=100.0,
    ray_collection_weights_m2_sr=(1.0e-6,) * 4,
  )

  expected_norm = sqrt(0.0025**2 + 0.0025**2 + 0.05**2)
  assert request.ray_frame_id == 'world'
  assert request.ray_origins_m == ((1.0, 2.0, 3.0),) * 4
  assert request.ray_directions[0] == pytest.approx(
    (-0.0025 / expected_norm, 0.0025 / expected_norm, 0.05 / expected_norm)
  )
  assert request.ray_directions[3] == pytest.approx(
    (0.0025 / expected_norm, -0.0025 / expected_norm, 0.05 / expected_norm)
  )
  assert geometry.ray_pixel_indices_row_col == (
    (0, 0), (0, 1), (1, 0), (1, 1),
  )
  assert geometry.camera_optics_id == 'camera-pinhole-01'
  assert geometry.camera_mapping_model_id == FPA_PINHOLE_MAPPING_MODEL_ID
  assert geometry.ray_request_digest_sha256 == canonical_digest(request)
####


def test_pinhole_camera_projection_rotates_rays_into_the_declared_world_frame() -> None:
  camera = FpaCameraOptics(
    camera_id='camera-pinhole-rotated',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 5.0e-6),
    principal_point_px=(0.5, 0.5),
    aperture_area_m2=1.0e-4,
  )
  pose = FpaCameraPose(
    frame_id='vehicle-world',
    position_m=(4.0, -2.0, 8.0),
    camera_to_world_xyzw=(0.0, sqrt(0.5), 0.0, sqrt(0.5)),
  )

  request, _ = build_pinhole_fpa_ray_grid(
    camera_pose=pose,
    camera_optics=camera,
    width_px=1,
    height_px=1,
    wavelengths_m=(2.0e-6,),
    ray_t_min_m=1.0,
    ray_t_max_m=20.0,
    ray_collection_weights_m2_sr=(1.0e-6,),
  )

  assert request.ray_frame_id == 'vehicle-world'
  assert request.ray_origins_m == ((4.0, -2.0, 8.0),)
  assert request.ray_directions[0] == pytest.approx((1.0, 0.0, 0.0), abs=1.0e-12)
####


def test_pinhole_camera_projection_rejects_invalid_pose_and_mapping_model() -> None:
  with pytest.raises(ValueError, match='unit quaternion'):
    FpaCameraPose(
      frame_id='world',
      position_m=(0.0, 0.0, 0.0),
      camera_to_world_xyzw=(0.0, 0.0, 0.0, 0.0),
    )
  ####
  with pytest.raises(ValueError, match='numeric, not boolean'):
    FpaCameraPose(
      frame_id='world',
      position_m=(True, 0.0, 0.0),
      camera_to_world_xyzw=(0.0, 0.0, 0.0, 1.0),
    )
  ####
  camera = FpaCameraOptics(
    camera_id='camera-distorted',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 5.0e-6),
    principal_point_px=(0.5, 0.5),
    aperture_area_m2=1.0e-4,
    mapping_model_id='calibrated-distortion-model-v2',
  )
  with pytest.raises(ValueError, match='different camera mapping model'):
    build_pinhole_fpa_ray_grid(
      camera_pose=FpaCameraPose(
        frame_id='world',
        position_m=(0.0, 0.0, 0.0),
        camera_to_world_xyzw=(0.0, 0.0, 0.0, 1.0),
      ),
      camera_optics=camera,
      width_px=1,
      height_px=1,
      wavelengths_m=(2.0e-6,),
      ray_t_min_m=0.0,
      ray_t_max_m=10.0,
      ray_collection_weights_m2_sr=(1.0,),
    )
  ####
####


def test_brown_conrady_camera_mapping_inverts_calibrated_pixel_centers() -> None:
  distortion = FpaBrownConradyDistortion(
    radial_k1=0.12,
    radial_k2=-0.015,
    radial_k3=0.002,
    tangential_p1=0.006,
    tangential_p2=-0.004,
    max_normalized_radius=0.5,
  )
  camera = FpaCameraOptics(
    camera_id='camera-brown-conrady-test',
    focal_length_m=1.0,
    pixel_pitch_m=(0.1, 0.1),
    principal_point_px=(1.5, 0.5),
    aperture_area_m2=1.0e-4,
    mapping_model_id=FPA_BROWN_CONRADY_MAPPING_MODEL_ID,
    distortion=distortion,
  )
  pose = FpaCameraPose(
    frame_id='world',
    position_m=(0.0, 0.0, 0.0),
    camera_to_world_xyzw=(0.0, 0.0, 0.0, 1.0),
  )

  request, geometry = build_brown_conrady_fpa_ray_grid(
    camera_pose=pose,
    camera_optics=camera,
    width_px=3,
    height_px=1,
    wavelengths_m=(2.0e-6,),
    ray_t_min_m=0.0,
    ray_t_max_m=10.0,
    ray_collection_weights_m2_sr=(1.0e-6,) * 3,
  )

  for column, direction in enumerate(request.ray_directions):
    distorted_x = (column + 0.5 - camera.principal_point_px[0]) * 0.1
    distorted_y = 0.0
    ideal_x = direction[0] / direction[2]
    ideal_y = direction[1] / direction[2]
    assert distortion.distort_normalized(ideal_x, ideal_y) == pytest.approx(
      (distorted_x, distorted_y),
      abs=1.0e-12,
    )
  ####
  assert geometry.camera_mapping_model_id == FPA_BROWN_CONRADY_MAPPING_MODEL_ID
  assert geometry.camera_optics == camera
  assert geometry.camera_calibration_digest_sha256 == canonical_digest(camera)
  assert geometry.ray_request_digest_sha256 == canonical_digest(request)
  assert request.ray_directions[1] == pytest.approx((0.0, 0.0, 1.0))
####


def test_brown_conrady_mapping_rejects_pixels_outside_calibration_domain() -> None:
  distortion = FpaBrownConradyDistortion(
    radial_k1=0.0,
    radial_k2=0.0,
    radial_k3=0.0,
    tangential_p1=0.0,
    tangential_p2=0.0,
    max_normalized_radius=0.1,
  )
  camera = FpaCameraOptics(
    camera_id='camera-brown-conrady-limited',
    focal_length_m=1.0,
    pixel_pitch_m=(1.0, 1.0),
    principal_point_px=(0.3, 0.5),
    aperture_area_m2=1.0e-4,
    mapping_model_id=FPA_BROWN_CONRADY_MAPPING_MODEL_ID,
    distortion=distortion,
  )
  pose = FpaCameraPose(
    frame_id='world',
    position_m=(0.0, 0.0, 0.0),
    camera_to_world_xyzw=(0.0, 0.0, 0.0, 1.0),
  )

  with pytest.raises(ValueError, match='outside the calibrated distortion domain'):
    build_brown_conrady_fpa_ray_grid(
      camera_pose=pose,
      camera_optics=camera,
      width_px=1,
      height_px=1,
      wavelengths_m=(2.0e-6,),
      ray_t_min_m=0.0,
      ray_t_max_m=10.0,
      ray_collection_weights_m2_sr=(1.0e-6,),
    )
  ####
####


def test_brown_conrady_inverse_stays_in_domain_for_distorted_edge_pixels() -> None:
  distortion = FpaBrownConradyDistortion(
    radial_k1=0.5,
    radial_k2=0.0,
    radial_k3=0.0,
    tangential_p1=0.0,
    tangential_p2=0.0,
    max_normalized_radius=1.0,
  )
  distorted_x, distorted_y = distortion.distort_normalized(0.9, 0.0)
  assert distorted_x > distortion.max_normalized_radius
  assert (distorted_x, distorted_y) == pytest.approx((1.2645, 0.0))
  assert distortion.undistort_normalized(distorted_x, distorted_y) == pytest.approx(
    (0.9, 0.0),
    abs=1.0e-12,
  )
  with pytest.raises(ValueError, match='outside the calibrated distortion domain'):
    distortion.distort_normalized(1.01, 0.0)
  ####

  camera = FpaCameraOptics(
    camera_id='camera-brown-conrady-distorted-edge',
    focal_length_m=1.0,
    pixel_pitch_m=(2.0 * distorted_x, 1.0),
    principal_point_px=(0.0, 0.5),
    aperture_area_m2=1.0e-4,
    mapping_model_id=FPA_BROWN_CONRADY_MAPPING_MODEL_ID,
    distortion=distortion,
  )
  request, _ = build_brown_conrady_fpa_ray_grid(
    camera_pose=FpaCameraPose(
      frame_id='world',
      position_m=(0.0, 0.0, 0.0),
      camera_to_world_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
    camera_optics=camera,
    width_px=1,
    height_px=1,
    wavelengths_m=(2.0e-6,),
    ray_t_min_m=0.0,
    ray_t_max_m=10.0,
    ray_collection_weights_m2_sr=(1.0e-6,),
  )
  expected_norm = (1.0 + 0.9**2) ** 0.5
  assert request.ray_directions[0] == pytest.approx(
    (0.9 / expected_norm, 0.0, 1.0 / expected_norm),
    abs=1.0e-12,
  )
####


def test_brown_conrady_calibration_requires_matching_model_and_coefficients() -> None:
  with pytest.raises(ValueError, match='requires calibrated distortion'):
    FpaCameraOptics(
      camera_id='camera-without-coefficients',
      focal_length_m=0.05,
      pixel_pitch_m=(5.0e-6, 5.0e-6),
      principal_point_px=(0.5, 0.5),
      aperture_area_m2=1.0e-4,
      mapping_model_id=FPA_BROWN_CONRADY_MAPPING_MODEL_ID,
    )
  ####
  with pytest.raises(ValueError, match='require the Brown-Conrady mapping model id'):
    FpaCameraOptics(
      camera_id='distortion-without-model',
      focal_length_m=0.05,
      pixel_pitch_m=(5.0e-6, 5.0e-6),
      principal_point_px=(0.5, 0.5),
      aperture_area_m2=1.0e-4,
      distortion=FpaBrownConradyDistortion(
        radial_k1=0.0,
        radial_k2=0.0,
        radial_k3=0.0,
        tangential_p1=0.0,
        tangential_p2=0.0,
        max_normalized_radius=1.0,
      ),
    )
  ####
####


@pytest.mark.parametrize(
  ('field_name', 'field_value'),
  (
    ('focal_length_m', True),
    ('pixel_pitch_m', (True, 5.0e-6)),
    ('principal_point_px', (0.5, False)),
    ('aperture_area_m2', True),
  ),
)
def test_camera_optics_rejects_boolean_numeric_aliases(
  field_name: str,
  field_value: object,
) -> None:
  fields: dict[str, object] = {
    'camera_id': 'camera-strict-numeric-test',
    'focal_length_m': 0.05,
    'pixel_pitch_m': (5.0e-6, 5.0e-6),
    'principal_point_px': (0.5, 0.5),
    'aperture_area_m2': 1.0e-4,
  }
  fields[field_name] = field_value
  with pytest.raises(ValueError, match='numeric, not boolean'):
    FpaCameraOptics(**fields)
  ####
####


def test_fpa_pixel_geometry_rejects_boolean_collection_weights() -> None:
  with pytest.raises(ValueError, match='numeric, not boolean'):
    FpaPixelGeometry(
      width_px=1,
      height_px=1,
      ray_pixel_indices_row_col=((0, 0),),
      ray_collection_weights_m2_sr=(True,),
    )
  ####
####


def test_fpa_detector_rejects_boolean_and_string_numeric_aliases() -> None:
  with pytest.raises(ValueError, match='numeric, not boolean'):
    DetectorResponse(
      wavelengths_m=(1.0e-6, 2.0e-6),
      quantum_efficiency=(1.0, True),
      optical_throughput=(1.0, 1.0),
    )
  ####
  with pytest.raises(ValueError, match='real numeric values'):
    DetectorResponse(
      wavelengths_m=(1.0e-6, 2.0e-6),
      quantum_efficiency=(1.0, 1.0),
      optical_throughput=(1.0, '1.0'),
    )
  ####
  with pytest.raises(ValueError, match='numeric, not boolean'):
    DetectorResponse(
      wavelengths_m=(1.0e-6, 2.0e-6),
      quantum_efficiency=(1.0, 1.0),
      optical_throughput=(1.0, 1.0),
      dark_current_e_per_s=True,
    )
  ####
####


def test_fpa_image_and_adc_reject_boolean_or_string_physical_inputs() -> None:
  image_fields = {
    'width_px': 1,
    'height_px': 1,
    'wavelengths_m': (1.0e-6, 2.0e-6),
    'exposure_s': 1.0,
    'expected_electrons': ((0.0,),),
    'dark_electrons': ((0.0,),),
    'noise_variance_e2': ((0.0,),),
    'validity_mask': ((True,),),
    'source_semantics': 'source-only',
    'detector_response_id': 'detector-test',
  }
  with pytest.raises(ValueError, match='numeric, not boolean'):
    FpaPixelImage(**{**image_fields, 'exposure_s': True})
  ####
  with pytest.raises(ValueError, match='numeric, not boolean'):
    FpaPixelImage(**{**image_fields, 'expected_electrons': ((True,),)})
  ####
  with pytest.raises(ValueError, match='real numeric values'):
    FpaPixelImage(**{**image_fields, 'noise_variance_e2': (('0.0',),)})
  ####
  with pytest.raises(ValueError, match='numeric, not boolean'):
    FpaDigitizationPolicy(electrons_per_count=True)
  ####
  with pytest.raises(ValueError, match='real numeric values'):
    FpaDigitizationPolicy(electrons_per_count=1.0, offset_counts='0')
  ####
####


def test_fpa_composition_rejects_boolean_exposure() -> None:
  with pytest.raises(ValueError, match='numeric, not boolean'):
    integrate_ray_transfer_to_fpa(
      (1.0e-6, 2.0e-6, 3.0e-6),
      ((1.0, 1.0, 1.0),) * 3,
      geometry=_geometry(),
      detector=_detector(),
      exposure_s=True,
    )
  ####
####


def test_camera_ifov_and_sensor_field_of_view_require_declared_pinhole_model() -> None:
  camera_without_projection = FpaCameraOptics(
    camera_id='camera-without-angular-model',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 6.0e-6),
    principal_point_px=(0.5, 0.0),
    aperture_area_m2=1.0e-4,
  )
  assert camera_without_projection.on_axis_pixel_ifov_rad is None
  assert camera_without_projection.field_of_view_rad(width_px=2, height_px=1) is None

  camera = FpaCameraOptics(
    camera_id='camera-pinhole',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 6.0e-6),
    principal_point_px=(0.5, 0.0),
    aperture_area_m2=1.0e-4,
    angular_projection_model_id=FPA_PINHOLE_RECTILINEAR_PROJECTION_MODEL_ID,
  )
  geometry = FpaPixelGeometry(
    width_px=2,
    height_px=1,
    ray_pixel_indices_row_col=((0, 0), (0, 1)),
    ray_collection_weights_m2_sr=(1.0e-6, 1.0e-6),
    camera_optics=camera,
  )
  assert camera.on_axis_pixel_ifov_rad == pytest.approx((1.0e-4, 1.2e-4))
  assert geometry.field_of_view_rad == pytest.approx((2.0e-4, 1.2e-4))
####


def test_fpa_pixel_geometry_rejects_coercible_shape_and_index_values() -> None:
  with pytest.raises(ValueError, match='positive integer'):
    FpaPixelGeometry(
      width_px=1.5,
      height_px=1,
      ray_pixel_indices_row_col=((0, 0),),
      ray_collection_weights_m2_sr=(1.0,),
    )
  ####
  with pytest.raises(ValueError, match='indices must contain integers'):
    FpaPixelGeometry(
      width_px=1,
      height_px=1,
      ray_pixel_indices_row_col=((0.5, 0),),
      ray_collection_weights_m2_sr=(1.0,),
    )
  ####
  with pytest.raises(ValueError, match='indices must contain integers'):
    FpaPixelGeometry(
      width_px=1,
      height_px=1,
      ray_pixel_indices_row_col=((True, 0),),
      ray_collection_weights_m2_sr=(1.0,),
    )
  ####
####


def test_fpa_digitization_is_deterministic_and_preserves_invalid_pixels() -> None:
  image = FpaPixelImage(
    width_px=4,
    height_px=1,
    wavelengths_m=(1.0e-6, 2.0e-6),
    exposure_s=1.0,
    expected_electrons=((0.5, 2.5, 300.0, 5.0),),
    dark_electrons=((0.0, 0.0, 0.0, 0.0),),
    noise_variance_e2=((0.5, 2.5, 300.0, 5.0),),
    validity_mask=((True, True, True, False),),
    source_semantics='source-only',
    detector_response_id='detector-test',
    camera_optics_id='camera-synthetic-01',
    camera_mapping_model_id='declared-ray-to-pixel-mapping-v1',
  )
  policy = FpaDigitizationPolicy(
    electrons_per_count=1.0,
    bit_depth=8,
    invalid_count=9,
  )
  first = digitize_expected_electrons(image, policy=policy)
  second = digitize_expected_electrons(image, policy=policy)
  assert first == second
  assert first.counts == ((0, 2, 255, 9),)
  assert first.saturated_mask == ((False, False, True, False),)
  assert first.validity_mask == image.validity_mask
  assert first.source_image_sha256 == image.content_sha256
  assert first.source_image_sha256 == second.source_image_sha256
  assert first.camera_optics_id == 'camera-synthetic-01'
  assert first.camera_mapping_model_id == 'declared-ray-to-pixel-mapping-v1'
####


def test_fpa_pixel_image_rejects_malformed_ray_result_digest() -> None:
  with pytest.raises(ValueError, match='ray_result_digest_sha256'):
    FpaPixelImage(
      width_px=1,
      height_px=1,
      wavelengths_m=(1.0e-6, 2.0e-6),
      exposure_s=1.0,
      expected_electrons=((0.0,),),
      dark_electrons=((0.0,),),
      noise_variance_e2=((0.0,),),
      validity_mask=((True,),),
      source_semantics='source-only',
      detector_response_id='detector-test',
      ray_result_digest_sha256='invalid',
    )
  ####
####


def test_fpa_digitization_rejects_unsupported_adc_conventions() -> None:
  with pytest.raises(ValueError, match='nearest_even'):
    FpaDigitizationPolicy(electrons_per_count=1.0, rounding_mode='floor')
  ####
  with pytest.raises(ValueError, match='clip'):
    FpaDigitizationPolicy(electrons_per_count=1.0, saturation_mode='wrap')
  ####
####


def test_fpa_exposure_integration_accumulates_rates_and_one_read_noise_term() -> None:
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6),
    quantum_efficiency=(1.0, 1.0),
    optical_throughput=(1.0, 1.0),
    dark_current_e_per_s=0.0,
    read_noise_std_e=3.0,
    response_id='temporal-detector',
  )

  def image(expected: float, dark: float) -> FpaPixelImage:
    return FpaPixelImage(
      width_px=1,
      height_px=1,
      wavelengths_m=(1.0e-6, 2.0e-6),
      exposure_s=1.0,
      expected_electrons=((expected + dark,),),
      dark_electrons=((dark,),),
      noise_variance_e2=((expected + dark + 9.0,),),
      validity_mask=((True,),),
      source_semantics='source-only',
      detector_response_id=detector.response_id,
    )
  ####

  integrated = integrate_fpa_exposure_samples(
    (0.0, 2.0, 5.0),
    (image(10.0, 1.0), image(20.0, 3.0), image(30.0, 5.0)),
    detector=detector,
  )

  assert integrated.exposure_s == pytest.approx(5.0)
  assert integrated.expected_electrons == ((121.0,),)
  assert integrated.dark_electrons == ((16.0,),)
  assert integrated.noise_variance_e2 == ((130.0,),)
  assert integrated.validity_mask == ((True,),)
####


def test_fpa_exposure_rejects_detector_settings_that_only_reuse_an_id() -> None:
  geometry = FpaPixelGeometry(
    width_px=1,
    height_px=1,
    ray_pixel_indices_row_col=((0, 0),),
    ray_collection_weights_m2_sr=(1.0,),
  )
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6),
    quantum_efficiency=(0.5, 0.5),
    optical_throughput=(1.0, 1.0),
    response_id='reused-detector-id',
  )
  changed_detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6),
    quantum_efficiency=(0.25, 0.25),
    optical_throughput=(1.0, 1.0),
    response_id='reused-detector-id',
  )
  first = integrate_ray_transfer_to_fpa(
    detector.wavelengths_m,
    ((1.0, 1.0),),
    geometry=geometry,
    detector=detector,
    exposure_s=1.0,
  )
  second = integrate_ray_transfer_to_fpa(
    changed_detector.wavelengths_m,
    ((1.0, 1.0),),
    geometry=geometry,
    detector=changed_detector,
    exposure_s=1.0,
  )

  with pytest.raises(ValueError, match='measurement-operator digest'):
    integrate_fpa_exposure_samples(
      (0.0, 1.0),
      (first, second),
      detector=detector,
    )
  ####

  missing_digest = replace(first, measurement_operator_sha256=None)
  with pytest.raises(ValueError, match='both geometry and measurement-operator digests'):
    integrate_fpa_exposure_samples(
      (0.0, 1.0),
      (first, missing_digest),
      detector=detector,
    )
  ####
####


def test_fpa_exposure_integration_invalidates_pixels_invalid_at_any_sample() -> None:
  detector = _detector()

  def image(valid: bool) -> FpaPixelImage:
    return FpaPixelImage(
      width_px=1,
      height_px=1,
      wavelengths_m=(1.0e-6, 2.0e-6),
      exposure_s=1.0,
      expected_electrons=((10.0,),),
      dark_electrons=((2.0,),),
      noise_variance_e2=((19.0,),),
      validity_mask=((valid,),),
      source_semantics='source-only',
      detector_response_id=detector.response_id,
    )
  ####

  integrated = integrate_fpa_exposure_samples(
    (1.0, 4.0),
    (image(True), image(False)),
    detector=detector,
  )

  assert integrated.validity_mask == ((False,),)
  assert integrated.expected_electrons == ((0.0,),)
  assert integrated.dark_electrons == ((0.0,),)
  assert integrated.noise_variance_e2 == ((0.0,),)
####


def test_fpa_images_reject_malformed_direct_construction() -> None:
  common = {
    'width_px': 1,
    'height_px': 1,
    'wavelengths_m': (1.0e-6, 2.0e-6),
    'exposure_s': 1.0,
    'expected_electrons': ((0.0,),),
    'dark_electrons': ((0.0,),),
    'noise_variance_e2': ((0.0,),),
    'validity_mask': ((True,),),
    'source_semantics': 'source-only',
    'detector_response_id': 'detector-test',
  }
  with pytest.raises(ValueError, match='finite'):
    FpaPixelImage(**{**common, 'expected_electrons': ((nan,),)})
  ####
  with pytest.raises(ValueError, match='shape'):
    FpaPixelImage(**{**common, 'validity_mask': ((True, False),)})
  ####
  with pytest.raises(ValueError, match='positive integer'):
    FpaPixelImage(**{**common, 'width_px': 0})
  ####
  with pytest.raises(ValueError, match='dark_electrons cannot exceed'):
    FpaPixelImage(**{**common, 'dark_electrons': ((1.0,),)})
  ####
####


def test_seeded_fpa_noise_sample_preserves_lineage_and_invalid_pixels() -> None:
  image = FpaPixelImage(
    width_px=3,
    height_px=1,
    wavelengths_m=(1.0e-6, 2.0e-6),
    exposure_s=1.0,
    expected_electrons=((20.0, 0.0, 30.0),),
    dark_electrons=((2.0, 0.0, 3.0),),
    noise_variance_e2=((24.0, 0.0, 35.0),),
    validity_mask=((True, False, True),),
    source_semantics='source-only',
    detector_response_id='detector-noise-test',
  )
  first = realize_fpa_detector_noise(image, seed=812)
  second = realize_fpa_detector_noise(image, seed=812)

  assert first == second
  assert first.content_sha256 == second.content_sha256
  assert first.source_image_sha256 == image.content_sha256
  assert first.rng_id == 'numpy.random.PCG64'
  assert first.numpy_version
  assert first.validity_mask == image.validity_mask
  assert first.photo_and_dark_electrons[0][1] == 0
  assert first.additive_noise_electrons[0][1] == 0.0
  assert first.measured_electrons[0][1] == 0.0
  assert first.measured_electrons[0][0] == (
    first.photo_and_dark_electrons[0][0] + first.additive_noise_electrons[0][0]
  )
####


def test_fpa_noise_sample_has_declared_poisson_plus_gaussian_moments() -> None:
  pixel_count = 10_000
  mean_electrons = 20.0
  read_variance = 16.0
  image = FpaPixelImage(
    width_px=pixel_count,
    height_px=1,
    wavelengths_m=(1.0e-6, 2.0e-6),
    exposure_s=1.0,
    expected_electrons=((mean_electrons,) * pixel_count,),
    dark_electrons=((0.0,) * pixel_count,),
    noise_variance_e2=((mean_electrons + read_variance,) * pixel_count,),
    validity_mask=((True,) * pixel_count,),
    source_semantics='source-only',
    detector_response_id='detector-statistics-test',
  )
  realization = realize_fpa_detector_noise(image, seed=20261117)
  samples = realization.measured_electrons[0]

  assert abs(mean(samples) - mean_electrons) < 0.25
  assert abs(pvariance(samples) - (mean_electrons + read_variance)) < 1.5
####


def test_fpa_noise_realization_digitizes_sampled_charge_and_adc_rails() -> None:
  realization = FpaNoiseRealization(
    width_px=5,
    height_px=1,
    photo_and_dark_electrons=((0, 2, 300, 0, 0),),
    additive_noise_electrons=((0.0, 0.5, 0.0, -2.0, 0.0),),
    measured_electrons=((0.0, 2.5, 300.0, -2.0, 0.0),),
    validity_mask=((True, True, True, True, False),),
    source_image_sha256='a' * 64,
    detector_response_id='detector-digitization-test',
    seed=17,
    numpy_version='test',
  )
  policy = FpaDigitizationPolicy(
    electrons_per_count=1.0,
    bit_depth=8,
    invalid_count=9,
    policy_id='sample-adc-test',
  )
  result = digitize_fpa_noise_realization(realization, policy=policy)

  assert isinstance(result, FpaDigitizedSample)
  assert result.counts == ((0, 2, 255, 0, 9),)
  assert result.saturated_mask == ((False, False, True, True, False),)
  assert result.validity_mask == realization.validity_mask
  assert result.invalid_count == 9
  assert result.source_realization_sha256 == realization.content_sha256
  assert result.digitization_policy_id == policy.policy_id
  assert result.digitization_policy_sha256 == canonical_digest(policy)
####


def test_fpa_noise_sampling_rejects_inconsistent_variance_and_seed() -> None:
  image = FpaPixelImage(
    width_px=1,
    height_px=1,
    wavelengths_m=(1.0e-6, 2.0e-6),
    exposure_s=1.0,
    expected_electrons=((3.0,),),
    dark_electrons=((0.0,),),
    noise_variance_e2=((2.0,),),
    validity_mask=((True,),),
    source_semantics='source-only',
    detector_response_id='detector-invalid-noise-test',
  )
  with pytest.raises(ValueError, match='at least expected_electrons'):
    realize_fpa_detector_noise(image, seed=1)
  ####
  with pytest.raises(ValueError, match='nonnegative integer'):
    realize_fpa_detector_noise(image, seed=True)
  ####
####


def test_fpa_full_well_capacity_clips_sampled_charge_and_retains_saturation() -> None:
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
    quantum_efficiency=(0.0, 0.0, 0.0),
    optical_throughput=(1.0, 1.0, 1.0),
    dark_current_e_per_s=20.0,
    full_well_capacity_e=5,
    response_id='detector-full-well-test',
  )
  image = integrate_ray_transfer_to_fpa(
    (1.0e-6, 2.0e-6, 3.0e-6),
    ((0.0, 0.0, 0.0),) * 3,
    geometry=_geometry(),
    detector=detector,
    exposure_s=1.0,
  )

  assert image.full_well_capacity_e == 5
  assert image.expected_electrons == ((20.0, 20.0),)
  realization = realize_fpa_detector_noise(image, seed=44)
  assert realization.full_well_capacity_e == 5
  assert realization.source_image_sha256 == image.content_sha256
  assert realization.saturated_mask is not None
  assert realization.stored_electrons is not None
  assert any(realization.saturated_mask[0])
  for raw, stored, saturated, additive, measured in zip(
    realization.photo_and_dark_electrons[0],
    realization.stored_electrons[0],
    realization.saturated_mask[0],
    realization.additive_noise_electrons[0],
    realization.measured_electrons[0],
    strict=True,
  ):
    assert stored == min(raw, 5)
    assert saturated is (raw >= 5)
    assert measured == stored + additive
  ####
  digitized = digitize_fpa_noise_realization(
    realization,
    policy=FpaDigitizationPolicy(
      electrons_per_count=100.0,
      bit_depth=8,
      policy_id='full-well-adc-test',
    ),
  )
  assert digitized.detector_saturated_mask == realization.saturated_mask
  assert digitized.saturated_mask == ((False, False),)
####


def test_detector_response_rejects_invalid_full_well_capacity() -> None:
  with pytest.raises(ValueError, match='positive integer'):
    DetectorResponse(
      wavelengths_m=(1.0e-6, 2.0e-6),
      quantum_efficiency=(1.0, 1.0),
      optical_throughput=(1.0, 1.0),
      full_well_capacity_e=True,
    )
  ####
####


def test_fpa_runtime_numeric_contract_rejects_boolean_values() -> None:
  with pytest.raises(ValueError, match='numeric, not boolean'):
    DetectorResponse(
      wavelengths_m=(True, 2.0e-6),
      quantum_efficiency=(1.0, 1.0),
      optical_throughput=(1.0, 1.0),
    )
  ####

  with pytest.raises(ValueError, match='numeric, not boolean'):
    FpaCameraOptics(
      camera_id='boolean-camera',
      focal_length_m=True,
      pixel_pitch_m=(5.0e-6, 5.0e-6),
      principal_point_px=(0.0, 0.0),
      aperture_area_m2=1.0e-4,
    )
  ####

  with pytest.raises(ValueError, match='numeric, not boolean'):
    FpaPixelGeometry(
      width_px=1,
      height_px=1,
      ray_pixel_indices_row_col=((0, 0),),
      ray_collection_weights_m2_sr=(True,),
    )
  ####

  with pytest.raises(ValueError, match='numeric, not boolean'):
    FpaPixelImage(
      width_px=1,
      height_px=1,
      wavelengths_m=(1.0e-6, 2.0e-6),
      exposure_s=1.0,
      expected_electrons=((True,),),
      dark_electrons=((0.0,),),
      noise_variance_e2=((0.0,),),
      validity_mask=((True,),),
      source_semantics='source-only',
      detector_response_id='boolean-image-detector',
    )
  ####

  with pytest.raises(ValueError, match='numeric, not boolean'):
    integrate_ray_transfer_to_fpa(
      (1.0e-6, 2.0e-6),
      ((1.0, 1.0),),
      geometry=FpaPixelGeometry(
        width_px=1,
        height_px=1,
        ray_pixel_indices_row_col=((0, 0),),
        ray_collection_weights_m2_sr=(1.0,),
      ),
      detector=DetectorResponse(
        wavelengths_m=(1.0e-6, 2.0e-6),
        quantum_efficiency=(1.0, 1.0),
        optical_throughput=(1.0, 1.0),
      ),
      exposure_s=True,
    )
  ####

  with pytest.raises(ValueError, match='numeric, not boolean'):
    FpaDigitizationPolicy(electrons_per_count=True)
  ####
####


def test_fpa_digitized_expectation_rejects_malformed_direct_construction() -> None:
  common = {
    'width_px': 1,
    'height_px': 1,
    'counts': ((0,),),
    'validity_mask': ((True,),),
    'saturated_mask': ((False,),),
    'source_operator_id': 'op.sensor.fpa-pixel-detector',
    'digitization_policy_id': 'policy-test',
    'source_image_sha256': 'a' * 64,
  }
  with pytest.raises(ValueError, match='nonnegative integers'):
    FpaDigitizedExpectation(**{**common, 'counts': ((-1,),)})
  ####
  with pytest.raises(ValueError, match='boolean'):
    FpaDigitizedExpectation(**{**common, 'saturated_mask': ((0,),)})
  ####
  with pytest.raises(ValueError, match='operator_id'):
    FpaDigitizedExpectation(**{**common, 'operator_id': 'other'})
  ####
  with pytest.raises(ValueError, match='source_image_sha256'):
    FpaDigitizedExpectation(**{**common, 'source_image_sha256': 'invalid'})
  ####
####


def test_fpa_integration_preserves_interior_detector_breakpoints() -> None:
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
    quantum_efficiency=(0.0, 1.0, 0.0),
    optical_throughput=(1.0, 1.0, 1.0),
  )
  image = integrate_ray_transfer_to_fpa(
    (1.0e-6, 3.0e-6), ((1.0, 1.0),) * 3,
    geometry=_geometry(), detector=detector, exposure_s=1.0,
  )
  expected = 1.0e-6 * 2.0e-6 / (6.62607015e-34 * 299792458.0)
  assert image.expected_electrons[0] == pytest.approx((expected, expected))
####


def test_fpa_combines_background_and_transmission_on_merged_grid() -> None:
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
    quantum_efficiency=(0.0, 1.0, 0.0),
    optical_throughput=(1.0, 1.0, 1.0),
  )
  image = integrate_ray_transfer_to_fpa(
    (1.0e-6, 3.0e-6), ((0.0, 0.0),) * 3,
    geometry=_geometry(), detector=detector, exposure_s=1.0,
    background_spectral_radiance=((0.0, 2.0),) * 3,
    background_transmittance=((1.0, 0.0),) * 3,
  )
  expected = 0.5 * 1.0e-6 * 2.0e-6 / (6.62607015e-34 * 299792458.0)
  assert image.expected_electrons[0] == pytest.approx((expected, expected))
####
