from __future__ import annotations

import pickle

from dataclasses import replace

import numpy as np
import pytest

from exhaust_plume.contracts import (
  AxisymmetricZone,
  AxisymmetricZoneField,
  ApplicabilityReport,
  ApplicabilityStatus,
  CapabilityIdentity,
  CapabilitySpec,
  CanonicalAxisymmetricZoneData,
  CanonicalAxisymmetricZoneFieldData,
  CanonicalEngineeringFluxSectionData,
  CanonicalProjectedAreaData,
  CanonicalSpatialSupportData,
  CanonicalSpectralIntensityData,
  CanonicalSpectralRayTransferData,
  CanonicalVisualSectionedTubeData,
  CanonicalVisualizationSourceContext,
  ConsistencyLevel,
  Derivation,
  GeometryClaim,
  ImmutableProductSnapshot,
  InvalidProductRequestError,
  LodProfile,
  Pose,
  PlumeFluxSection,
  ProductClaims,
  ProjectedAreaCapability,
  ProjectedAreaResult,
  RadiationClaim,
  ResultMetadata,
  ResultProvenance,
  SampleStatus,
  SampleStatusCode,
  SessionMetadata,
  SnapshotMetadata,
  SpatialSupport,
  SpatialSupportResult,
  SpectralSignatureRequest,
  SpectralSignatureResult,
  SPECTRAL_RADIANT_INTENSITY_CAPABILITY,
  SPECTRAL_RAY_TRANSFER_CAPABILITY,
  SPECTRAL_RAY_TRANSFER_V1,
  SPATIAL_PROJECTED_AREA_CAPABILITY,
  SPATIAL_SUPPORT_CAPABILITY,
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
  bind_projected_area_result,
  bind_spatial_support_result,
  canonical_digest,
  extract_canonical_visualization_data,
  extract_projected_area_data,
  extract_spatial_support_data,
  extract_spectral_ray_transfer_data,
  extract_spectral_signature_data,
  extract_visual_sectioned_tube_data,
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


def _result_metadata(
  capability: CapabilityIdentity,
  *,
  output_frame_id: str = 'world',
  request_digest_sha256: str = 'request',
) -> ResultMetadata:
  return ResultMetadata(
    capability=capability,
    result_id='result-1',
    request_digest_sha256=request_digest_sha256,
    snapshot=_snapshot_metadata(),
    output_frame_id=output_frame_id,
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


def test_canonical_visual_adapter_retains_frame_channels_and_lineage() -> None:
  result = _visual_result()

  data = extract_visual_sectioned_tube_data(result)

  assert isinstance(data, CanonicalVisualSectionedTubeData)
  assert data.frame_id == 'world'
  assert data.arc_length_m == (0.0, 1.0)
  assert data.channel_values('mixing_weight') == (0.0, 1.0)
  assert data.source_context.metadata == result.metadata
  assert data.model_dump()['source_context']['metadata'] == result.metadata.model_dump(mode='json')
  assert extract_canonical_visualization_data(result) == data
####


def test_supporting_spatial_adapters_retain_matching_result_context() -> None:
  support = SpatialSupport(
    plume_frame_aabb_min_m=(0.0, -0.4, 0.0),
    plume_frame_aabb_max_m=(1.5, 0.4, 0.0),
    characteristic_extent_m=1.5,
    support_definition='finite set of provider-declared sections',
    is_conservative=True,
  )
  support_context = CanonicalVisualizationSourceContext(_result_metadata(
    SPATIAL_SUPPORT_CAPABILITY,
    output_frame_id='plume-local',
  ))
  support_data = extract_spatial_support_data(support, source_context=support_context)
  assert support_data.source_context == support_context
  assert support_data.model_dump()['source_context']['result_id'] == 'result-1'
  assert 'source_context' not in support_data.payload_model_dump()
  assert extract_canonical_visualization_data(support, source_context=support_context) == support_data

  projected_area = ProjectedAreaCapability(reference_area_m2=0.5, closed_zone_count=2)
  area_context = CanonicalVisualizationSourceContext(_result_metadata(
    SPATIAL_PROJECTED_AREA_CAPABILITY,
    output_frame_id='plume-local',
  ))
  area_data = extract_projected_area_data(projected_area, source_context=area_context)
  assert area_data.source_context == area_context
  assert area_data.model_dump()['source_context']['snapshot_id'] == 'snapshot-1'
  assert extract_canonical_visualization_data(projected_area, source_context=area_context) == area_data

  with pytest.raises(ValueError, match='canonical spatial-support capability'):
    extract_spatial_support_data(support, source_context=area_context)
  ####
  with pytest.raises(ValueError, match='canonical projected-area capability'):
    extract_projected_area_data(projected_area, source_context=support_context)
  ####
  with pytest.raises(ValueError, match='spatial-support payload major version'):
    extract_spatial_support_data(replace(support, major_version=2))
  ####
  with pytest.raises(ValueError, match='projected-area payload major version'):
    extract_projected_area_data(replace(projected_area, major_version=2))
  ####
  with pytest.raises(TypeError, match='only accepted for spatial-support'):
    extract_canonical_visualization_data(AxisymmetricZoneField(zones=()), source_context=support_context)
  ####
####


def test_source_bound_spatial_result_contracts_adapt_without_losing_metadata() -> None:
  support_metadata = _result_metadata(
    SPATIAL_SUPPORT_CAPABILITY,
    output_frame_id='plume-local',
  )
  support_result = SpatialSupportResult(
    metadata=support_metadata,
    plume_frame_aabb_min_m=(0.0, -0.5, -0.5),
    plume_frame_aabb_max_m=(2.0, 0.5, 0.5),
    characteristic_extent_m=2.0,
    support_definition='finite provider-declared support bounds',
    is_conservative=True,
  )
  legacy_support = SpatialSupport(
    plume_frame_aabb_min_m=(0.0, -0.5, -0.5),
    plume_frame_aabb_max_m=(2.0, 0.5, 0.5),
    characteristic_extent_m=2.0,
    support_definition='finite provider-declared support bounds',
    is_conservative=True,
  )
  assert bind_spatial_support_result(legacy_support, support_metadata) == support_result
  with pytest.raises(ValueError, match='major version is not supported'):
    bind_spatial_support_result(replace(legacy_support, major_version=2), support_metadata)
  ####
  support_data = extract_canonical_visualization_data(support_result)
  assert isinstance(support_data, CanonicalSpatialSupportData)
  assert support_data.source_context is not None
  assert support_data.source_context.metadata == support_metadata
  assert support_data.support.plume_frame_aabb_max_m == (2.0, 0.5, 0.5)

  with pytest.raises(ValueError, match='minimum must not exceed maximum'):
    SpatialSupportResult(
      metadata=support_metadata,
      plume_frame_aabb_min_m=(1.0, -0.5, -0.5),
      plume_frame_aabb_max_m=(0.0, 0.5, 0.5),
      characteristic_extent_m=2.0,
      support_definition='invalid bounds',
      is_conservative=True,
    )
  ####
  with pytest.raises(ValueError, match='identify plume.spatial.support@1'):
    SpatialSupportResult(
      metadata=_result_metadata(SPATIAL_PROJECTED_AREA_CAPABILITY),
      plume_frame_aabb_min_m=(0.0, 0.0, 0.0),
      plume_frame_aabb_max_m=(1.0, 1.0, 1.0),
      characteristic_extent_m=1.0,
      support_definition='mismatched capability',
      is_conservative=True,
    )
  ####

  area_metadata = _result_metadata(
    SPATIAL_PROJECTED_AREA_CAPABILITY,
    output_frame_id='plume-local',
  )
  area_result = ProjectedAreaResult(
    metadata=area_metadata,
    reference_area_m2=0.75,
    closed_zone_count=3,
  )
  assert bind_projected_area_result(
    ProjectedAreaCapability(reference_area_m2=0.75, closed_zone_count=3),
    area_metadata,
  ) == area_result
  with pytest.raises(ValueError, match='major version is not supported'):
    bind_projected_area_result(
      replace(ProjectedAreaCapability(reference_area_m2=0.75, closed_zone_count=3), major_version=2),
      area_metadata,
    )
  ####
  area_data = extract_canonical_visualization_data(area_result)
  assert isinstance(area_data, CanonicalProjectedAreaData)
  assert area_data.source_context is not None
  assert area_data.source_context.metadata == area_metadata
  assert area_data.projected_area.reference_area_m2 == 0.75
  with pytest.raises(ValueError, match='finite and positive'):
    ProjectedAreaResult(
      metadata=area_metadata,
      reference_area_m2=float('inf'),
      closed_zone_count=0,
    )
  ####
####


def test_canonical_signature_adapter_requires_exact_request_axes() -> None:
  request = SpectralSignatureRequest(
    direction_frame_id='world',
    source_to_observer_directions=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    wavelengths_m=(2.0e-6, 4.0e-6),
  )
  result = SpectralSignatureResult(
    metadata=_result_metadata(
      SPECTRAL_RADIANT_INTENSITY_CAPABILITY,
      output_frame_id='world',
      request_digest_sha256=canonical_digest(request),
    ),
    spectral_radiant_intensity=((1.0, 2.0), (3.0, 4.0)),
    validity_mask=((True, True), (True, True)),
    direction_status=(
      SampleStatus(code=SampleStatusCode.OK),
      SampleStatus(code=SampleStatusCode.OK),
    ),
    absolute_standard_uncertainty=((0.1, 0.2), (0.3, 0.4)),
  )

  data = extract_spectral_signature_data(request, result)

  assert isinstance(data, CanonicalSpectralIntensityData)
  assert data.frame_id == 'world'
  assert data.wavelengths_m == (2.0e-6, 4.0e-6)
  assert data.line_for_direction(1).values_W_sr_m == (3.0, 4.0)
  assert data.line_for_direction(0).uncertainty_W_sr_m == (0.1, 0.2)
  assert data.model_dump()['schema'] == 'plume.visualization.canonical.spectral-intensity@1'

  with pytest.raises(TypeError, match='exact request'):
    extract_canonical_visualization_data(result)
  ####

  mismatched_request = request.model_copy(
    update={'wavelengths_m': (3.0e-6, 4.0e-6)}
  )
  with pytest.raises(ValueError, match='exact visualization request'):
    extract_spectral_signature_data(mismatched_request, result)
  ####

  altered_line = replace(data.lines[0], values_W_sr_m=(9.0, 8.0))
  with pytest.raises(ValueError, match='exact result data'):
    replace(data, lines=(altered_line, data.lines[1]))
  ####

  changed_frame_request = request.model_copy(
    update={'direction_frame_id': 'sensor'}
  )
  changed_frame_result = result.model_copy(
    update={
      'metadata': result.metadata.model_copy(
        update={
          'request_digest_sha256': canonical_digest(changed_frame_request),
        }
      )
    }
  )
  with pytest.raises(ValueError, match='output frames must match'):
    extract_spectral_signature_data(
      changed_frame_request,
      changed_frame_result,
    )
  ####
####


def test_canonical_ray_and_spatial_adapters_preserve_geometry_and_masks() -> None:
  ray_request = SpectralRayTransferRequest(
    ray_frame_id='world',
    ray_origins_m=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
    ray_directions=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    ray_t_min_m=(0.0, 0.0),
    ray_t_max_m=(10.0, 5.0),
    wavelengths_m=(2.0e-6, 4.0e-6),
  )
  ray_result = VersionedSpectralRayTransferResult(
    metadata=_result_metadata(
      SPECTRAL_RAY_TRANSFER_CAPABILITY,
      request_digest_sha256=canonical_digest(ray_request),
    ),
    source_spectral_radiance=((1.0, 2.0), (0.0, 0.0)),
    absolute_standard_uncertainty=((0.1, None), (None, None)),
    background_transmittance=((0.5, 0.6), (1.0, 1.0)),
    validity_mask=((True, True), (True, True)),
    ray_status=(
      SampleStatus(code=SampleStatusCode.OK),
      SampleStatus(code=SampleStatusCode.OK),
    ),
    hit_mask=(True, False),
    optical_depth=((0.7, 0.8), (0.0, 0.0)),
    plume_intersection_t_m=((1.0, 2.0), None),
  )

  ray_data = extract_spectral_ray_transfer_data(ray_request, ray_result)

  assert isinstance(ray_data, CanonicalSpectralRayTransferData)
  assert ray_data.frame_id == 'world'
  assert ray_data.line_for_ray(0).hit is True
  assert ray_data.line_for_ray(0).plume_intersection_t_m == (1.0, 2.0)
  assert ray_data.line_for_ray(0).absolute_standard_uncertainty_W_m2_sr_m == (
    0.1,
    None,
  )
  assert ray_data.line_for_ray(1).absolute_standard_uncertainty_W_m2_sr_m == (
    None,
    None,
  )
  assert ray_data.model_dump()['lines'][0][
    'absolute_standard_uncertainty_W_m2_sr_m'
  ] == [0.1, None]
  assert ray_data.line_for_ray(1).hit is False
  assert ray_data.model_dump()['schema'] == 'plume.visualization.canonical.spectral-ray-transfer@1'

  mismatched_ray_request = ray_request.model_copy(
    update={'ray_t_max_m': (10.0, 4.0)}
  )
  with pytest.raises(ValueError, match='exact visualization request'):
    extract_spectral_ray_transfer_data(mismatched_ray_request, ray_result)
  ####

  altered_ray = replace(
    ray_data.lines[0],
    source_spectral_radiance_W_m2_sr_m=(9.0, 8.0),
  )
  with pytest.raises(ValueError, match='exact result data'):
    replace(ray_data, lines=(altered_ray, ray_data.lines[1]))
  ####

  zone = AxisymmetricZone(
    zone_id='zone-0',
    polygon_xr_m=np.array(((0.0, 0.1), (1.0, 0.2), (1.0, 0.1))),
    static_pressure_Pa=101325.0,
    static_temperature_K=300.0,
    density_kgpm3=1.2,
    mach=2.0,
    phase='core',
    cell_index=0,
  )
  field = AxisymmetricZoneField(zones=(zone,))
  field_data = extract_canonical_visualization_data(field)
  zone_data = extract_canonical_visualization_data(zone)
  support_data = extract_canonical_visualization_data(SpatialSupport(
    plume_frame_aabb_min_m=(0.0, -1.0, -1.0),
    plume_frame_aabb_max_m=(2.0, 1.0, 1.0),
    characteristic_extent_m=2.0,
    support_definition='finite provider support',
    is_conservative=True,
  ))
  area_data = extract_canonical_visualization_data(ProjectedAreaCapability(
    reference_area_m2=0.5,
    closed_zone_count=1,
  ))
  flux_data = extract_canonical_visualization_data(PlumeFluxSection(
    center_plume_m=(0.0, 0.0, 0.0),
    normal_plume=(1.0, 0.0, 0.0),
    area_m2=0.5,
    mass_flow_kg_s=2.0,
    momentum_flux_plume_n=(3.0, 4.0, 0.0),
    total_enthalpy_flux_w=1.0e6,
    species_mass_flow_rates_kg_s=(('air', 2.0),),
    pressure_Pa=101325.0,
    characteristic_radius_m=0.4,
    provider_metadata={'source': 'canonical-fixture'},
  ))

  assert isinstance(field_data, CanonicalAxisymmetricZoneFieldData)
  assert isinstance(zone_data, CanonicalAxisymmetricZoneFieldData)
  assert isinstance(support_data, CanonicalSpatialSupportData)
  assert isinstance(area_data, CanonicalProjectedAreaData)
  assert isinstance(flux_data, CanonicalEngineeringFluxSectionData)
  assert isinstance(field_data.zones[0], CanonicalAxisymmetricZoneData)
  assert field_data.bounds_xr_m == ((0.0, 0.1), (1.0, 0.2))
  assert area_data.model_dump()['geometry_inferred'] is False
  assert flux_data.capability_id == 'plume.engineering.flux-section@1'
  assert flux_data.momentum_flux_magnitude_N == pytest.approx(5.0)
  assert flux_data.model_dump()['provider_metadata'] == {
    'source': 'canonical-fixture',
  }

  with pytest.raises(ValueError, match='ray axes must match'):
    extract_spectral_ray_transfer_data(
      ray_request,
      ray_result.model_copy(update={
        'source_spectral_radiance': ((1.0, 2.0),),
        'background_transmittance': ((0.5, 0.6),),
        'validity_mask': ((True, True),),
        'ray_status': (SampleStatus(code=SampleStatusCode.OK),),
        'hit_mask': (True,),
        'optical_depth': ((0.7, 0.8),),
        'plume_intersection_t_m': ((1.0, 2.0),),
      }),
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


def test_ray_contract_validates_optional_per_sample_standard_uncertainty() -> None:
  metadata = _result_metadata(SPECTRAL_RAY_TRANSFER_CAPABILITY)
  common = {
    'metadata': metadata,
    'source_spectral_radiance': ((1.0, 2.0),),
    'background_transmittance': ((0.5, 0.4),),
    'validity_mask': ((True, True),),
    'ray_status': (SampleStatus(code=SampleStatusCode.OK),),
    'hit_mask': (True,),
  }
  result = VersionedSpectralRayTransferResult(
    **common,
    absolute_standard_uncertainty=((0.1, None),),
  )
  assert result.absolute_standard_uncertainty == ((0.1, None),)
  with pytest.raises(ValueError, match='matching rectangular shapes'):
    VersionedSpectralRayTransferResult(
      **common,
      absolute_standard_uncertainty=((0.1,),),
    )
  ####
  with pytest.raises(ValueError, match='finite and nonnegative'):
    VersionedSpectralRayTransferResult(
      **common,
      absolute_standard_uncertainty=((0.1, -0.2),),
    )
  ####
  with pytest.raises(ValueError, match='invalid ray samples'):
    VersionedSpectralRayTransferResult(
      metadata=metadata,
      source_spectral_radiance=((0.0, 0.0),),
      background_transmittance=((1.0, 1.0),),
      validity_mask=((False, False),),
      ray_status=(
        SampleStatus(
          code=SampleStatusCode.BACKEND_FAILURE,
          message='fixture failure',
        ),
      ),
      hit_mask=(False,),
      absolute_standard_uncertainty=((0.1, None),),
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
