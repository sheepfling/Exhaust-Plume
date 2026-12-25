from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from math import atan
from pathlib import Path

import pytest
from pydantic import ValidationError

from exhaust_plume.api.v1 import FpaDetectorFrameResult as PublicFpaDetectorFrameResult
from exhaust_plume.api.v1 import to_fpa_detector_frame as public_to_fpa_detector_frame
from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.contracts.fpa_detector_v1 import (
  FpaCameraOpticsContract,
  FpaDetectorFrameResult,
  FpaDetectorResponseContract,
  FpaDigitizationPolicyContract,
  FpaPointSpreadFunctionContract,
)
from exhaust_plume.validation.fpa_operators import (
  DetectorResponse,
  FPA_PINHOLE_RECTILINEAR_PROJECTION_MODEL_ID,
  FPA_PIXEL_DETECTOR_OPERATOR_ID,
  FpaCameraOptics,
  FpaDigitizationPolicy,
  FpaPixelGeometry,
  FpaPointSpreadFunction,
  digitize_expected_electrons,
  integrate_ray_transfer_to_fpa,
)
from exhaust_plume.validation.fpa_visualization import (
  FpaSourceReference,
  FpaVisualizationInput,
)
from scripts.generate_fpa_detector_contract_assets import (
  detector_frame_fixture,
  generate_assets,
)
from exhaust_plume.validation.fpa_detector_frame import to_fpa_detector_frame


def _composed_inputs(
    *,
    point_spread_function: FpaPointSpreadFunction | None = None,
) -> tuple[FpaVisualizationInput, FpaPixelGeometry]:
  camera = FpaCameraOptics(
    camera_id='contract-camera',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 6.0e-6),
    principal_point_px=(0.5, 0.5),
    aperture_area_m2=1.0e-4,
    mapping_model_id='contract-mapping-v1',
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
    dark_current_e_per_s=0.2,
    read_noise_std_e=2.0,
    response_id='contract-detector-v1',
  )
  image = integrate_ray_transfer_to_fpa(
    detector.wavelengths_m,
    ((1.0, 2.0, 3.0), (3.0, 2.0, 1.0)),
    geometry=geometry,
    detector=detector,
    exposure_s=2.0,
  )
  source = FpaSourceReference(
    capability_id='plume.optical.spectral-ray-transfer@1',
    schema_version='1.0.0',
    provider_id='contract-provider',
    session_id='contract-session',
    snapshot_id='contract-snapshot',
    source_time_s=14.25,
    content_sha256='d' * 64,
    frame_id='contract-ray-frame',
    source_status='inside',
    source_fidelity={'radiation': 'engineering-approximate'},
    source_applicability={'supported': True, 'status': 'inside'},
    source_provenance={'request_digest_sha256': 'e' * 64},
    operator_chain=(FPA_PIXEL_DETECTOR_OPERATOR_ID,),
  )
  image = replace(image, source_binding=source.ray_source_binding)
  policy = FpaDigitizationPolicy(
    electrons_per_count=1.0,
    bit_depth=12,
    policy_id='contract-adc-v1',
  )
  digitized = digitize_expected_electrons(image, policy=policy)
  inputs = FpaVisualizationInput(
    image=image,
    source=source,
    detector_response=detector,
    digitized=digitized,
    digitization_policy=policy,
    camera_optics=camera,
  )
  return inputs, geometry
####


def test_detector_frame_public_adapter_preserves_layers_and_exact_lineage() -> None:
  inputs, geometry = _composed_inputs()

  frame = to_fpa_detector_frame(inputs, geometry=geometry)

  assert frame.schema_id == 'plume.fpa.detector-frame@1'
  assert frame.source.capability_id == 'plume.optical.spectral-ray-transfer@1'
  assert frame.source.content_sha256 == inputs.source.content_sha256
  assert frame.source_times_s == (14.25,)
  assert frame.operator_input_sha256 == inputs.image.operator_input_sha256
  assert frame.digitization_input_sha256 is not None
  assert frame.pixel_geometry_sha256 == canonical_digest(geometry)
  assert frame.measurement_operator_sha256 == inputs.image.measurement_operator_sha256
  assert frame.width_px == 2 and frame.height_px == 1
  assert frame.pixel_indexing == 'zero-based-row-column'
  assert frame.expected_electrons_e == inputs.image.expected_electrons
  assert frame.dark_electrons_e == inputs.image.dark_electrons
  assert frame.noise_variance_e2 == inputs.image.noise_variance_e2
  assert frame.digitized_counts == inputs.digitized.counts
  assert frame.claim_ceiling.startswith('Expected detector electrons')
  assert frame.camera_optics is not None
  assert frame.camera_optics.angular_projection_model_id == 'pinhole-rectilinear-v1'
  assert frame.camera_optics.on_axis_pixel_ifov_rad == pytest.approx(
    (1.0e-4, 1.2e-4)
  )
  assert frame.camera_optics.field_of_view_rad == pytest.approx(
    (2.0 * atan(1.0e-4), atan(1.2e-4))
  )
  assert frame.content_digest_sha256() == frame.content_digest_sha256()
  assert PublicFpaDetectorFrameResult is FpaDetectorFrameResult
  assert public_to_fpa_detector_frame(inputs, geometry=geometry) == frame
####


def test_detector_frame_binds_psf_operator_kernel_and_edge_policy() -> None:
  psf = FpaPointSpreadFunction(
    model_id='contract-delta-psf-v1',
    kernel_weights=((1.0,),),
  )
  inputs, geometry = _composed_inputs(point_spread_function=psf)

  frame = to_fpa_detector_frame(inputs, geometry=geometry)

  assert frame.point_spread_operator_id == 'op.sensor.fpa-point-spread'
  assert frame.camera_optics is not None
  assert frame.camera_optics.point_spread_function is not None
  assert frame.camera_optics.point_spread_function.model_id == psf.model_id
  assert frame.camera_optics.point_spread_function.kernel_weights == psf.kernel_weights
  assert frame.camera_optics.point_spread_function.digest_sha256 == psf.digest_sha256
  assert frame.camera_optics.point_spread_function.spectral_scope == 'achromatic'
  assert frame.camera_optics.point_spread_function.edge_policy == 'mask-incomplete-support'

  normalized_model_id = FpaPointSpreadFunctionContract(
    model_id=' contract-delta-psf-v1 ',
    kernel_weights=((1.0,),),
    spectral_scope='achromatic',
    edge_policy='mask-incomplete-support',
    digest_sha256=canonical_digest({
      'model_id': 'contract-delta-psf-v1',
      'kernel_weights': ((1.0,),),
      'spectral_scope': 'achromatic',
      'edge_policy': 'mask-incomplete-support',
    }),
  )
  assert normalized_model_id.model_id == psf.model_id
  assert normalized_model_id.digest_sha256 == psf.digest_sha256

  invalid_payload = frame.model_dump(mode='json')
  invalid_payload['point_spread_operator_id'] = None
  with pytest.raises(ValidationError, match='point-spread operator identity'):
    FpaDetectorFrameResult.model_validate(invalid_payload)
  ####

  with pytest.raises(ValidationError, match='numeric, not booleans'):
    FpaPointSpreadFunctionContract(
      model_id='boolean-kernel-psf',
      kernel_weights=((True,),),
      spectral_scope='achromatic',
      edge_policy='mask-incomplete-support',
      digest_sha256='0' * 64,
    )
  ####
####


def test_detector_frame_requires_source_binding_geometry_and_time() -> None:
  inputs, geometry = _composed_inputs()

  wrong_geometry = FpaPixelGeometry(
    width_px=2,
    height_px=1,
    ray_pixel_indices_row_col=((0, 1), (0, 0)),
    ray_collection_weights_m2_sr=(1.0e-6, 2.0e-6),
    camera_optics=geometry.camera_optics,
  )
  with pytest.raises(ValueError, match='pixel geometry'):
    to_fpa_detector_frame(inputs, geometry=wrong_geometry)
  ####

  untimed_source = inputs.source.model_copy(update={'source_time_s': None})
  untimed_inputs = replace(inputs, source=untimed_source)
  with pytest.raises(ValueError, match='exact source or exposure times'):
    to_fpa_detector_frame(untimed_inputs, geometry=geometry)
  ####

  unbound_image = replace(inputs.image, source_binding=None)
  with pytest.raises(ValueError, match='exact source result'):
    replace(inputs, image=unbound_image)
  ####
####


def test_detector_frame_contract_rejects_inconsistent_units_and_adc_layers() -> None:
  payload = detector_frame_fixture().model_dump(mode='json')
  payload['detector']['read_noise_std_e'] += 1.0
  with pytest.raises(ValidationError, match='measurement operator digest'):
    FpaDetectorFrameResult.model_validate(payload)
  ####

  payload = detector_frame_fixture().model_dump(mode='json')
  payload['noise_variance_e2'][0][0] = 1.0
  with pytest.raises(ValidationError, match='noise variance'):
    FpaDetectorFrameResult.model_validate(payload)
  ####

  payload = detector_frame_fixture().model_dump(mode='json')
  payload['digitized_counts'][0][0] = 4096
  with pytest.raises(ValidationError, match='ADC range'):
    FpaDetectorFrameResult.model_validate(payload)
  ####

  payload = detector_frame_fixture().model_dump(mode='json')
  payload['camera_optics']['angular_projection_model_id'] = 'pinhole-rectilinear-v1'
  payload['camera_optics']['on_axis_pixel_ifov_rad'] = [1.0e-4, 1.0e-4]
  payload['camera_optics']['field_of_view_rad'] = [9.0e-4, 9.0e-4]
  with pytest.raises(ValidationError, match='match its pinhole geometry'):
    FpaDetectorFrameResult.model_validate(payload)
  ####
####


def test_fpa_public_contracts_reject_boolean_numeric_inputs() -> None:
  with pytest.raises(ValidationError, match='numeric, not booleans'):
    FpaDetectorResponseContract(
      response_id='boolean-detector',
      wavelengths_m=(True, 2.0e-6),
      quantum_efficiency=(0.5, 0.6),
      optical_throughput=(0.8, 0.9),
      dark_current_e_per_s=0.0,
      read_noise_std_e=0.0,
    )
  ####

  with pytest.raises(ValidationError, match='numeric, not booleans'):
    FpaCameraOpticsContract(
      camera_id='boolean-camera',
      focal_length_m=0.05,
      pixel_pitch_m=(5.0e-6, 6.0e-6),
      principal_point_px=(0.5, 0.5),
      aperture_area_m2=True,
      mapping_model_id='boolean-camera-map',
    )
  ####

  with pytest.raises(ValidationError, match='numeric, not booleans'):
    FpaDigitizationPolicyContract(
      policy_id='boolean-adc',
      electrons_per_count=1.0,
      offset_counts=0.0,
      bit_depth=True,
      rounding_mode='nearest_even',
      saturation_mode='clip',
      invalid_count=0,
    )
  ####

  mutations = (
    lambda payload: payload['source'].update({'source_time_s': True}),
    lambda payload: payload['source'].update({
      'source_provenance': {'sample_times_s': [True]},
    }),
    lambda payload: payload.update({'source_times_s': [True]}),
    lambda payload: payload.update({'width_px': True}),
    lambda payload: payload.update({'exposure_s': True}),
    lambda payload: payload.update({'wavelengths_m': [True, 2.0e-6]}),
    lambda payload: payload.update({'expected_electrons_e': [[True]]}),
    lambda payload: payload.update({'digitized_counts': [[True]]}),
  )
  for mutate in mutations:
    payload = detector_frame_fixture().model_dump(mode='python')
    mutate(payload)
    with pytest.raises(ValidationError, match='not booleans'):
      FpaDetectorFrameResult.model_validate(payload)
    ####
  ####
####


def test_detector_frame_schema_and_fixture_are_generated_and_valid(tmp_path: Path) -> None:
  root = Path(__file__).resolve().parents[3]
  schema_path = root / 'schemas/fpa_detector_frame_v1.schema.json'
  manifest_path = root / 'schemas/fpa_detector_contract_manifest_v1.json'
  fixture_path = root / 'fixtures/contracts/fpa_detector_frame_v1.json'
  generated_schema = tmp_path / schema_path.name
  generated_manifest = tmp_path / manifest_path.name
  generated_fixture = tmp_path / fixture_path.name
  generate_assets(generated_schema, generated_fixture, generated_manifest)

  assert generated_schema.read_bytes() == schema_path.read_bytes()
  assert generated_manifest.read_bytes() == manifest_path.read_bytes()
  assert generated_fixture.read_bytes() == fixture_path.read_bytes()
  manifest = json.loads(manifest_path.read_text())
  assert manifest['contract_id'] == 'plume.fpa.detector-frame@1'
  assert manifest['schema']['sha256'] == hashlib.sha256(schema_path.read_bytes()).hexdigest()
  fixture = FpaDetectorFrameResult.model_validate_json(fixture_path.read_text())
  assert fixture.schema_id == 'plume.fpa.detector-frame@1'
  assert json.loads(fixture_path.read_text())['claim_ceiling'] == fixture.claim_ceiling
####
