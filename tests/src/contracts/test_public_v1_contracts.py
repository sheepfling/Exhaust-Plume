from __future__ import annotations

import pickle

import pytest

from exhaust_plume.contracts import (
  ApplicabilityReport,
  ApplicabilityStatus,
  CapabilityIdentity,
  CapabilitySpec,
  ConsistencyLevel,
  Derivation,
  GeometryClaim,
  ImmutableProductSnapshot,
  InvalidProductRequestError,
  LodProfile,
  Pose,
  ProductClaims,
  RadiationClaim,
  ResultMetadata,
  ResultProvenance,
  SampleStatus,
  SampleStatusCode,
  SessionMetadata,
  SnapshotMetadata,
  SpectralSignatureRequest,
  SpectralSignatureResult,
  SPECTRAL_RADIANT_INTENSITY_CAPABILITY,
  SPECTRAL_RAY_TRANSFER_CAPABILITY,
  SPECTRAL_RAY_TRANSFER_V1,
  SpectralRayTransferRequest,
  VersionedSpectralRayTransferResult,
  TimeModel,
  UnsupportedProductCapabilityError,
  UnsupportedProductVersionError,
  VISUAL_SECTIONED_TUBE_CAPABILITY,
  VisualBounds,
  VisualSampling,
  VisualSection,
  VisualSectionedTubeRequest,
  VisualSectionedTubeResult,
  VisualChannelId,
  VisualTubeSummary,
  canonical_digest,
)
from exhaust_plume.contracts.common_v1 import ApiError, ErrorCode
from exhaust_plume.contracts.errors import ProductSnapshotExpiredError


def test_contract_mappings_are_immutable_and_serializable() -> None:
  source = {'nested': [{'value': 1}]}
  error = ApiError(code=ErrorCode.INVALID_REQUEST, message='example', details=source)
  source['nested'][0]['value'] = 2
  assert error.details['nested'][0]['value'] == 1
  with pytest.raises(TypeError):
    error.details['nested'][0]['value'] = 3
  ####
  with pytest.raises(TypeError):
    error.details['new'] = 1
  ####
  assert ApiError.model_validate_json(error.model_dump_json()) == error
  restored = pickle.loads(pickle.dumps(error))
  assert restored == error
  with pytest.raises(TypeError):
    restored.details['nested'][0]['value'] = 3
  ####
  assert canonical_digest(error.model_copy(deep=True)) == canonical_digest(error)
####


@pytest.mark.parametrize('value', [float('nan'), float('inf'), {1: 'bad'}, {1, 2}, bytearray(b'x')])
def test_error_details_reject_non_json_values(value) -> None:
  with pytest.raises(ValueError):
    ApiError(code=ErrorCode.INVALID_REQUEST, message='example', details={'value': value})
  ####
####


def test_error_details_reject_cycles_and_allow_shared_values() -> None:
  cycle: list = []
  cycle.append(cycle)
  with pytest.raises(ValueError, match='cycles'):
    ApiError(code=ErrorCode.INVALID_REQUEST, message='example', details={'value': cycle})
  ####
  shared = [1, 2]
  error = ApiError(code=ErrorCode.INVALID_REQUEST, message='example', details={'a': shared, 'b': shared})
  assert error.details['a'] == error.details['b'] == (1, 2)
####


def _snapshot_metadata() -> SnapshotMetadata:
  return SnapshotMetadata(
    snapshot_id='snapshot-1',
    session_id='session-1',
    time_s=0.0,
    source_pose=Pose(
      frame_id='world',
      translation_m=(0.0, 0.0, 0.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
    dynamic_state_digest_sha256='dynamic',
    ambient_state_digest_sha256='ambient',
    provider_state_digest_sha256='provider',
  )
####


def _result_metadata(capability: CapabilityIdentity) -> ResultMetadata:
  return ResultMetadata(
    capability=capability,
    result_id='result-1',
    request_digest_sha256='request',
    snapshot=_snapshot_metadata(),
    output_frame_id='world',
    claims=ProductClaims(
      geometry=GeometryClaim.ILLUSTRATIVE,
      radiation=RadiationClaim.APPEARANCE_ONLY,
      time_model=TimeModel.STEADY,
      derivation=Derivation.NATIVE,
      consistency=ConsistencyLevel.INDEPENDENT,
    ),
    applicability=ApplicabilityReport(status=ApplicabilityStatus.INSIDE),
    provenance=ResultProvenance(
      model_lineage_id='lineage-1',
      provider_id='provider.fixture',
      provider_version='1.0.0',
      configuration_digest_sha256='configuration',
    ),
  )
####


def _visual_result() -> VisualSectionedTubeResult:
  return VisualSectionedTubeResult(
    metadata=_result_metadata(VISUAL_SECTIONED_TUBE_CAPABILITY),
    sections=(
      VisualSection(
        arc_length_m=0.0,
        center_m=(0.0, 0.0, 0.0),
        section_to_output_xyzw=(0.0, 0.0, 0.0, 1.0),
        radius_major_m=0.5,
        radius_minor_m=0.25,
      ),
      VisualSection(
        arc_length_m=1.0,
        center_m=(1.0, 0.0, 0.0),
        section_to_output_xyzw=(0.0, 0.0, 0.0, 1.0),
        radius_major_m=0.6,
        radius_minor_m=0.3,
      ),
    ),
    channels={'mixing_weight': (0.0, 1.0)},
    visual_bounds=VisualBounds(
      minimum_m=(-0.6, -0.6, -0.6),
      maximum_m=(1.6, 0.6, 0.6),
    ),
    summary=VisualTubeSummary(length_m=1.0, maximum_radius_m=0.6),
  )
####


def test_visual_bounds_use_oriented_ellipse_extents() -> None:
  result = _visual_result()
  payload = result.model_dump()
  # Identity sections occupy the XY plane and have zero extent along Z.
  payload['visual_bounds'] = {'minimum_m': (-0.5, -0.3, 0.0), 'maximum_m': (1.6, 0.3, 0.0)}
  assert VisualSectionedTubeResult.model_validate(payload).visual_bounds is not None
  # Rotating the sections 90 degrees about X moves their minor axis onto Z.
  from math import sqrt
  for section in payload['sections']:
    section['section_to_output_xyzw'] = (sqrt(0.5), 0.0, 0.0, sqrt(0.5))
  ####
  with pytest.raises(ValueError, match='bounds'):
    VisualSectionedTubeResult.model_validate(payload)
  ####
  payload['visual_bounds'] = {'minimum_m': (-0.5, 0.0, -0.3), 'maximum_m': (1.6, 0.0, 0.3)}
  assert VisualSectionedTubeResult.model_validate(payload).visual_bounds is not None
####


def test_capability_identity_is_parseable_and_digest_is_stable() -> None:
  capability = CapabilityIdentity.parse('plume.visual.sectioned-tube@1')
  assert capability == VISUAL_SECTIONED_TUBE_CAPABILITY
  assert capability.wire_id == 'plume.visual.sectioned-tube@1'
  assert canonical_digest({'b': 2, 'a': 1}) == canonical_digest({'a': 1, 'b': 2})
  for major in ('0', '01', '+1', ' 1', '١', '1.0'):
    with pytest.raises(ValueError):
      CapabilityIdentity.parse(f'plume.visual.sectioned-tube@{major}')
    ####
  ####
  with pytest.raises(ValueError, match='string keys'):
    canonical_digest({1: 'first', '1': 'second'})
  ####
####


def test_visual_contract_validates_geometry_and_channels() -> None:
  request = VisualSectionedTubeRequest(
    output_frame_id='world',
    sampling=VisualSampling(maximum_section_count=32, lod_profile=LodProfile.STANDARD),
    requested_channels=('mixing_weight',),
  )
  assert request.sampling.maximum_section_count == 32
  result = _visual_result()
  assert len(result.sections) == len(result.channels['mixing_weight'])
  with pytest.raises(TypeError):
    result.channels['mixing_weight'] = (1.0, 1.0)
  ####
  with pytest.raises(TypeError):
    result.metadata.provenance.metadata['new'] = 'value'
  ####
  assert VisualChannelId.MIXING_WEIGHT.unit == '1'
  assert VisualChannelId.SHOCK_PHASE_RAD.unit == 'rad'
  with pytest.raises(ValueError, match='strictly increasing'):
    VisualSectionedTubeResult(
      metadata=result.metadata,
      sections=(result.sections[0], result.sections[0]),
      summary=result.summary,
    )
  ####
  with pytest.raises(ValueError, match='normalized channel'):
    VisualSectionedTubeResult(
      metadata=result.metadata,
      sections=result.sections,
      channels={'mixing_weight': (0.0, 2.0)},
      summary=result.summary,
    )
  ####
####


def test_signature_contract_requires_neutral_placeholders_for_failed_rows() -> None:
  request = SpectralSignatureRequest(
    direction_frame_id='source',
    source_to_observer_directions=((1.0, 0.0, 0.0),),
    wavelengths_m=(2.0e-6, 4.0e-6),
  )
  assert request.wavelengths_m == (2.0e-6, 4.0e-6)
  result = SpectralSignatureResult(
    metadata=_result_metadata(SPECTRAL_RADIANT_INTENSITY_CAPABILITY),
    spectral_radiant_intensity=((0.0, 0.0),),
    validity_mask=((False, False),),
    direction_status=(SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY),),
  )
  assert result.direction_status[0].code is SampleStatusCode.OUTSIDE_APPLICABILITY
  with pytest.raises(ValueError, match='zero placeholder'):
    SpectralSignatureResult(
      metadata=result.metadata,
      spectral_radiant_intensity=((1.0, 0.0),),
      validity_mask=((False, False),),
      direction_status=(SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY),),
    )
  ####
####


def test_ray_contract_distinguishes_valid_miss_from_failed_sample() -> None:
  request = SpectralRayTransferRequest(
    ray_frame_id='sensor',
    ray_origins_m=((0.0, 0.0, 0.0),),
    ray_directions=((1.0, 0.0, 0.0),),
    ray_t_min_m=(0.0,),
    ray_t_max_m=(10.0,),
    wavelengths_m=(2.0e-6,),
  )
  assert request.ray_t_max_m == (10.0,)
  miss = VersionedSpectralRayTransferResult(
    metadata=_result_metadata(SPECTRAL_RAY_TRANSFER_CAPABILITY),
    source_spectral_radiance=((0.0,),),
    background_transmittance=((1.0,),),
    validity_mask=((True,),),
    ray_status=(SampleStatus(code=SampleStatusCode.OK),),
    hit_mask=(False,),
  )
  assert miss.hit_mask == (False,)
  with pytest.raises(ValueError, match='miss ray'):
    VersionedSpectralRayTransferResult(
      metadata=miss.metadata,
      source_spectral_radiance=((1.0,),),
      background_transmittance=((1.0,),),
      validity_mask=((True,),),
      ray_status=(SampleStatus(code=SampleStatusCode.OK),),
      hit_mask=(False,),
    )
  ####
####


def test_immutable_snapshot_dispatches_by_capability_and_version() -> None:
  class _Evaluator:
    def evaluate(self, request: VisualSectionedTubeRequest, snapshot: SnapshotMetadata) -> VisualSectionedTubeResult:
      assert request.output_frame_id == snapshot.source_pose.frame_id
      result = _visual_result()
      return result.model_copy(update={'metadata': result.metadata.model_copy(update={
        'snapshot': snapshot, 'request_digest_sha256': canonical_digest(request),
      })})
    ####
  ####

  snapshot = ImmutableProductSnapshot(
    metadata=_snapshot_metadata(),
    _evaluators={VISUAL_SECTIONED_TUBE_CAPABILITY: _Evaluator()},
  )
  result = snapshot.evaluate(
    CapabilitySpec(
      capability=VISUAL_SECTIONED_TUBE_CAPABILITY,
      request_type=VisualSectionedTubeRequest,
      result_type=VisualSectionedTubeResult,
    ),
    VisualSectionedTubeRequest(
      output_frame_id='world',
      sampling=VisualSampling(maximum_section_count=2),
    ),
  )
  assert result.metadata.capability == VISUAL_SECTIONED_TUBE_CAPABILITY
  with pytest.raises(UnsupportedProductCapabilityError):
    snapshot.evaluate(SPECTRAL_RAY_TRANSFER_V1, SpectralRayTransferRequest(
      ray_frame_id='sensor',
      ray_origins_m=((0.0, 0.0, 0.0),),
      ray_directions=((1.0, 0.0, 0.0),),
      ray_t_min_m=(0.0,),
      ray_t_max_m=(1.0,),
      wavelengths_m=(2.0e-6,),
    ))
  ####
  with pytest.raises(UnsupportedProductVersionError):
    snapshot.evaluate(
      CapabilitySpec(
        capability=CapabilityIdentity(name='plume.visual.sectioned-tube', major=2),
        request_type=VisualSectionedTubeRequest,
        result_type=VisualSectionedTubeResult,
      ),
      VisualSectionedTubeRequest(
        output_frame_id='world',
        sampling=VisualSampling(maximum_section_count=2),
      ),
    )
  ####
  with pytest.raises(InvalidProductRequestError):
    snapshot.evaluate(  # type: ignore[arg-type]
      CapabilitySpec(
        capability=VISUAL_SECTIONED_TUBE_CAPABILITY,
        request_type=VisualSectionedTubeRequest,
        result_type=VisualSectionedTubeResult,
      ),
      request='not-a-request',
    )
  ####
####


def test_snapshot_expiration_is_validated_and_enforced() -> None:
  from exhaust_plume.contracts import VISUAL_SECTIONED_TUBE_V1

  metadata = _snapshot_metadata()
  for invalid in ('not-a-time', '2026-01-01T00:00:00', '2026-01-01T00:00:00+01:00'):
    with pytest.raises(ValueError, match='expires_at_utc'):
      SnapshotMetadata.model_validate({**metadata.model_dump(), 'expires_at_utc': invalid})
    ####
  ####
  expired = SnapshotMetadata.model_validate({**metadata.model_dump(), 'expires_at_utc': '2000-01-01T00:00:00Z'})
  snapshot = ImmutableProductSnapshot(metadata=expired, _evaluators={})
  request = VisualSectionedTubeRequest(output_frame_id='world', sampling=VisualSampling(maximum_section_count=2))
  with pytest.raises(ProductSnapshotExpiredError, match='snapshot expired'):
    snapshot.evaluate(VISUAL_SECTIONED_TUBE_V1, request)
  ####
####


def test_session_metadata_is_a_distinct_lifecycle_object() -> None:
  metadata = SessionMetadata(
    session_id='session-1',
    provider_id='provider.fixture',
    provider_version='1.0.0',
    configuration_digest_sha256='configuration',
  )
  assert metadata.provider_id == 'provider.fixture'
####


def test_public_capability_constants_are_separate_products() -> None:
  assert VISUAL_SECTIONED_TUBE_CAPABILITY != SPECTRAL_RADIANT_INTENSITY_CAPABILITY
  assert SPECTRAL_RADIANT_INTENSITY_CAPABILITY != SPECTRAL_RAY_TRANSFER_CAPABILITY
  assert SPECTRAL_RAY_TRANSFER_V1.capability == SPECTRAL_RAY_TRANSFER_CAPABILITY
####


def test_snapshot_rejects_misbound_result_lineage() -> None:
  from exhaust_plume.contracts import VISUAL_SECTIONED_TUBE_V1

  request = VisualSectionedTubeRequest(
    output_frame_id='world', sampling=VisualSampling(maximum_section_count=2),
  )
  metadata = _snapshot_metadata()
  result = _visual_result()

  class _Evaluator:
    def evaluate(self, request: VisualSectionedTubeRequest, snapshot: SnapshotMetadata) -> VisualSectionedTubeResult:
      return result
    ####
  ####

  snapshot = ImmutableProductSnapshot(metadata=metadata, _evaluators={VISUAL_SECTIONED_TUBE_CAPABILITY: _Evaluator()})
  with pytest.raises(TypeError, match='request digest'):
    snapshot.evaluate(VISUAL_SECTIONED_TUBE_V1, request)
  ####
  result = result.model_copy(update={'metadata': result.metadata.model_copy(update={
    'request_digest_sha256': canonical_digest(request),
    'snapshot': metadata.model_copy(update={'snapshot_id': 'other'}),
  })})
  with pytest.raises(TypeError, match='snapshot'):
    snapshot.evaluate(VISUAL_SECTIONED_TUBE_V1, request)
  ####
  result = result.model_copy(update={'metadata': result.metadata.model_copy(update={
    'snapshot': metadata, 'capability': SPECTRAL_RADIANT_INTENSITY_CAPABILITY,
  })})
  with pytest.raises(TypeError, match='capability'):
    snapshot.evaluate(VISUAL_SECTIONED_TUBE_V1, request)
  ####
####


def test_snapshot_rejects_redefined_canonical_capability_types() -> None:
  class _Evaluator:
    def evaluate(self, request, snapshot):
      raise AssertionError('invalid specification must not reach evaluator')
    ####
  ####

  snapshot = ImmutableProductSnapshot(
    metadata=_snapshot_metadata(), _evaluators={VISUAL_SECTIONED_TUBE_CAPABILITY: _Evaluator()},
  )
  forged = CapabilitySpec(
    capability=VISUAL_SECTIONED_TUBE_CAPABILITY,
    request_type=SpectralSignatureRequest,
    result_type=SpectralSignatureResult,
  )
  request = SpectralSignatureRequest(
    direction_frame_id='world', source_to_observer_directions=((1.0, 0.0, 0.0),),
    wavelengths_m=(1e-6,),
  )
  with pytest.raises(InvalidProductRequestError, match='canonical request and result'):
    snapshot.evaluate(forged, request)
  ####
####
