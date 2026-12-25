from __future__ import annotations

import pytest
from pydantic import ValidationError

from exhaust_plume.api.v1 import (
  IMAGE_SPECTRAL_RADIANCE_CAPABILITY,
  SpectralRadianceImageRequest,
  SpectralRadianceImageResult,
  get_supporting_capability_spec,
  make_spectral_radiance_image_request,
  to_spectral_radiance_image,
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
  SPECTRAL_RAY_TRANSFER_CAPABILITY,
  SpectralRayTransferRequest,
  SpectralRayTransferResult,
)
from exhaust_plume.validation.fpa_operators import FpaPixelGeometry


def _ray_request(ray_count: int = 3) -> SpectralRayTransferRequest:
  return SpectralRayTransferRequest(
    ray_frame_id='sensor-rays',
    ray_origins_m=tuple((0.0, float(index), 0.0) for index in range(ray_count)),
    ray_directions=((1.0, 0.0, 0.0),) * ray_count,
    ray_t_min_m=(0.0,) * ray_count,
    ray_t_max_m=(10.0,) * ray_count,
    wavelengths_m=(1.0e-6, 2.0e-6),
  )
####


def _metadata(request: SpectralRayTransferRequest, *, result_id: str = 'ray-result') -> ResultMetadata:
  return ResultMetadata(
    capability=SPECTRAL_RAY_TRANSFER_CAPABILITY,
    result_id=result_id,
    request_digest_sha256=canonical_digest(request),
    snapshot=SnapshotMetadata(
      snapshot_id='snapshot-17',
      session_id='session-4',
      time_s=5.0,
      source_pose=Pose(
        frame_id='world',
        translation_m=(0.0, 0.0, 0.0),
        rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
      ),
      dynamic_state_digest_sha256='dynamic-state',
      ambient_state_digest_sha256='ambient-state',
      provider_state_digest_sha256='provider-state',
    ),
    output_frame_id=request.ray_frame_id,
    claims=ProductClaims(
      geometry=GeometryClaim.PHYSICS_INFORMED,
      radiation=RadiationClaim.GRAY_APPROXIMATE,
      time_model=TimeModel.STEADY,
      derivation=Derivation.NATIVE,
      consistency=ConsistencyLevel.CO_GENERATED,
    ),
    applicability=ApplicabilityReport(status=ApplicabilityStatus.INSIDE),
    provenance=ResultProvenance(
      model_lineage_id='model-lineage',
      provider_id='provider.gray-transfer',
      provider_version='1.2.0',
      configuration_digest_sha256='configuration-digest',
    ),
  )
####


def _ray_result(
    request: SpectralRayTransferRequest,
    *,
    source: tuple[tuple[float, ...], ...] = ((1.0, 2.0), (3.0, 6.0), (4.0, 8.0)),
    transmittance: tuple[tuple[float, ...], ...] = ((0.5, 0.4), (0.9, 0.8), (0.25, 0.5)),
    validity: tuple[tuple[bool, ...], ...] | None = None,
    statuses: tuple[SampleStatus, ...] | None = None,
    hits: tuple[bool, ...] | None = None,
) -> SpectralRayTransferResult:
  count = len(request.ray_origins_m)
  valid = validity or ((True, True),) * count
  ray_status = statuses or (SampleStatus(code=SampleStatusCode.OK),) * count
  hit_mask = hits or (True,) * count
  return SpectralRayTransferResult(
    metadata=_metadata(request),
    source_spectral_radiance=source,
    background_transmittance=transmittance,
    validity_mask=valid,
    ray_status=ray_status,
    hit_mask=hit_mask,
  )
####


def _geometry() -> FpaPixelGeometry:
  return FpaPixelGeometry(
    width_px=2,
    height_px=1,
    ray_pixel_indices_row_col=((0, 0), (0, 0), (0, 1)),
    ray_collection_weights_m2_sr=(1.0e-6, 3.0e-6, 2.0e-6),
  )
####


def test_image_adapter_uses_exact_collection_weighted_ray_means() -> None:
  ray_request = _ray_request()
  ray_result = _ray_result(ray_request)
  geometry = _geometry()
  request = make_spectral_radiance_image_request(
    ray_request,
    ray_result,
    geometry=geometry,
    pixel_frame_id='sensor-pixels',
  )

  result = to_spectral_radiance_image(request, ray_request, ray_result, geometry=geometry)

  assert isinstance(request, SpectralRadianceImageRequest)
  assert isinstance(result, SpectralRadianceImageResult)
  assert result.metadata.capability == IMAGE_SPECTRAL_RADIANCE_CAPABILITY
  assert result.metadata.claims.derivation is Derivation.ADAPTED
  assert result.metadata.output_frame_id == 'sensor-pixels'
  assert result.metadata.request_digest_sha256 == canonical_digest(request)
  assert result.metadata.provenance.parent_result_ids == ('ray-result',)
  assert result.ray_transfer_result_digest_sha256 == canonical_digest(ray_result)
  assert result.wavelengths_m == ray_request.wavelengths_m
  assert all(
    actual == pytest.approx(expected)
    for row, expected_row in zip(
      result.source_spectral_radiance_W_m2_sr_m,
      (((2.5, 5.0), (4.0, 8.0)),),
      strict=True,
    )
    for actual_pixel, expected_pixel in zip(row, expected_row, strict=True)
    for actual, expected in zip(actual_pixel, expected_pixel, strict=True)
  )
  assert all(
    actual == pytest.approx(expected)
    for row, expected_row in zip(
      result.background_transmittance,
      (((0.8, 0.7), (0.25, 0.5)),),
      strict=True,
    )
    for actual_pixel, expected_pixel in zip(row, expected_row, strict=True)
    for actual, expected in zip(actual_pixel, expected_pixel, strict=True)
  )
  assert result.pixel_collection_weight_m2_sr == ((4.0e-6, 2.0e-6),)
  assert result.ray_sample_count == ((2, 1),)
  assert result.validity_mask == ((True, True),)
####


@pytest.mark.parametrize(
  ('field_name', 'value'),
  (
    ('wavelengths_m', (True, 2.0e-6)),
    (
      'source_spectral_radiance_W_m2_sr_m',
      (((True, 2.0), (4.0, 8.0)),),
    ),
    (
      'background_transmittance',
      (((True, 0.7), (0.25, 0.5)),),
    ),
    ('pixel_collection_weight_m2_sr', ((True, 2.0e-6),)),
    ('validity_mask', ((1, True),)),
  ),
)
def test_spectral_image_contract_rejects_boolean_numeric_fields(
  field_name: str,
  value: object,
) -> None:
  ray_request = _ray_request()
  ray_result = _ray_result(ray_request)
  geometry = _geometry()
  request = make_spectral_radiance_image_request(
    ray_request,
    ray_result,
    geometry=geometry,
    pixel_frame_id='sensor-pixels',
  )
  result = to_spectral_radiance_image(request, ray_request, ray_result, geometry=geometry)
  payload = result.model_dump(mode='python')
  payload[field_name] = value

  with pytest.raises(ValidationError, match='boolean'):
    SpectralRadianceImageResult.model_validate(payload)
  ####
####


def test_image_request_rejects_boolean_collection_weights() -> None:
  ray_request = _ray_request()
  ray_result = _ray_result(ray_request)
  geometry = _geometry()
  request = make_spectral_radiance_image_request(
    ray_request,
    ray_result,
    geometry=geometry,
    pixel_frame_id='sensor-pixels',
  )
  payload = request.model_dump(mode='python')
  payload['ray_collection_weights_m2_sr'] = (True, 3.0e-6, 2.0e-6)

  with pytest.raises(ValidationError, match='not booleans'):
    SpectralRadianceImageRequest.model_validate(payload)
  ####
####


def test_image_contract_reconciles_lineage_metadata_with_result_fields() -> None:
  ray_request = _ray_request()
  ray_result = _ray_result(ray_request)
  geometry = _geometry()
  request = make_spectral_radiance_image_request(
    ray_request,
    ray_result,
    geometry=geometry,
    pixel_frame_id='sensor-pixels',
  )
  result = to_spectral_radiance_image(request, ray_request, ray_result, geometry=geometry)

  payload = result.model_dump(mode='python')
  payload['ray_transfer_result_digest_sha256'] = '0' * 64
  with pytest.raises(ValidationError, match='provenance metadata'):
    SpectralRadianceImageResult.model_validate(payload)
  ####

  payload = result.model_dump(mode='python')
  payload['metadata']['request_digest_sha256'] = '0' * 64
  with pytest.raises(ValidationError, match='exact request digest'):
    SpectralRadianceImageResult.model_validate(payload)
  ####

  payload = result.model_dump(mode='python')
  payload['metadata']['claims']['derivation'] = 'native'
  with pytest.raises(ValidationError, match='derivation must be adapted'):
    SpectralRadianceImageResult.model_validate(payload)
  ####
####


def test_invalid_or_unmapped_ray_samples_fail_pixels_closed() -> None:
  ray_request = _ray_request(ray_count=2)
  ray_result = _ray_result(
    ray_request,
    source=((1.0, 2.0), (0.0, 0.0)),
    transmittance=((0.5, 0.4), (1.0, 1.0)),
    validity=((True, True), (False, False)),
    statuses=(
      SampleStatus(code=SampleStatusCode.OK),
      SampleStatus(code=SampleStatusCode.BACKEND_FAILURE, message='transport failed'),
    ),
    hits=(True, False),
  )
  geometry = FpaPixelGeometry(
    width_px=2,
    height_px=1,
    ray_pixel_indices_row_col=((0, 0), (0, 0)),
    ray_collection_weights_m2_sr=(1.0e-6, 3.0e-6),
  )
  request = make_spectral_radiance_image_request(
    ray_request,
    ray_result,
    geometry=geometry,
    pixel_frame_id='sensor-pixels',
  )

  result = to_spectral_radiance_image(request, ray_request, ray_result, geometry=geometry)

  assert result.validity_mask == ((False, False),)
  assert result.source_spectral_radiance_W_m2_sr_m == (((0.0, 0.0), (0.0, 0.0)),)
  assert result.background_transmittance == (((1.0, 1.0), (1.0, 1.0)),)
  assert result.pixel_status[0][0].code is SampleStatusCode.BACKEND_FAILURE
  assert result.pixel_status[0][1].code is SampleStatusCode.INVALID_SAMPLE
  assert result.ray_sample_count == ((2, 0),)
  assert result.pixel_collection_weight_m2_sr == ((4.0e-6, 0.0),)
####


def test_adapter_rejects_changed_ray_request_result_or_pixel_geometry() -> None:
  ray_request = _ray_request()
  ray_result = _ray_result(ray_request)
  geometry = _geometry()
  request = make_spectral_radiance_image_request(
    ray_request,
    ray_result,
    geometry=geometry,
    pixel_frame_id='sensor-pixels',
  )
  changed_geometry = FpaPixelGeometry(
    width_px=2,
    height_px=1,
    ray_pixel_indices_row_col=((0, 1), (0, 0), (0, 1)),
    ray_collection_weights_m2_sr=(1.0e-6, 3.0e-6, 2.0e-6),
  )
  with pytest.raises(ValueError, match='does not bind the exact ray and pixel inputs'):
    to_spectral_radiance_image(request, ray_request, ray_result, geometry=changed_geometry)
  ####
  changed_request = request.model_copy(update={'ray_transfer_result_digest_sha256': 'f' * 64})
  with pytest.raises(ValueError, match='does not bind the exact ray and pixel inputs'):
    to_spectral_radiance_image(changed_request, ray_request, ray_result, geometry=geometry)
  ####
  wrong_digest_metadata = ray_result.metadata.model_copy(update={
    'request_digest_sha256': '0' * 64,
  })
  wrong_digest_result = ray_result.model_copy(update={'metadata': wrong_digest_metadata})
  with pytest.raises(ValueError, match='request digest'):
    make_spectral_radiance_image_request(
      ray_request,
      wrong_digest_result,
      geometry=geometry,
      pixel_frame_id='sensor-pixels',
    )
  ####
  wrong_frame_metadata = ray_result.metadata.model_copy(update={'output_frame_id': 'wrong-frame'})
  wrong_frame_result = ray_result.model_copy(update={'metadata': wrong_frame_metadata})
  with pytest.raises(ValueError, match='frame does not match'):
    make_spectral_radiance_image_request(
      ray_request,
      wrong_frame_result,
      geometry=geometry,
      pixel_frame_id='sensor-pixels',
    )
  ####
####


def test_contract_validates_status_placeholders_and_supporting_spec() -> None:
  request_spec = get_supporting_capability_spec(IMAGE_SPECTRAL_RADIANCE_CAPABILITY.wire_id)
  assert request_spec.request_type is SpectralRadianceImageRequest
  assert request_spec.result_type is SpectralRadianceImageResult

  ray_request = _ray_request()
  ray_result = _ray_result(ray_request)
  geometry = _geometry()
  request = make_spectral_radiance_image_request(
    ray_request,
    ray_result,
    geometry=geometry,
    pixel_frame_id='sensor-pixels',
  )
  result = to_spectral_radiance_image(request, ray_request, ray_result, geometry=geometry)
  payload = result.model_dump(mode='python')
  payload['validity_mask'] = ((False, True),)
  payload['pixel_status'] = ((
    SampleStatus(code=SampleStatusCode.INVALID_SAMPLE),
    SampleStatus(code=SampleStatusCode.OK),
  ),)
  with pytest.raises(ValidationError, match='zero source-radiance placeholders'):
    SpectralRadianceImageResult.model_validate(payload)
  ####
  request_payload = request.model_dump(mode='python')
  request_payload['ray_pixel_indices_row_col'] = ((True, 0), (0, 0), (0, 1))
  with pytest.raises(ValidationError):
    SpectralRadianceImageRequest.model_validate(request_payload)
  ####
####
