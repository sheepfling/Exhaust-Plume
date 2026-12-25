from __future__ import annotations

from dataclasses import replace
from math import isclose, pi

import pytest

from exhaust_plume.api.v1 import (
  ENGINEERING_FLUX_SECTION_CAPABILITY,
  ENGINEERING_FLUX_SECTION_V1,
  MODEL_LANE_VISUALIZATION_CAPABILITY,
  MODEL_LANE_VISUALIZATION_V1,
  ModelLaneVisualizationRequest,
  Pose,
  ProductOutsideApplicabilityError,
  ProviderConfigurationError,
  SPATIAL_LOCAL_FIELD_CAPABILITY,
  VISUAL_SECTIONED_TUBE_CAPABILITY,
  VISUAL_SECTIONED_TUBE_V1,
  VisualSampling,
  VisualSectionedTubeRequest,
  canonical_digest,
  EngineeringFluxSectionRequest,
  UnsupportedProductCapabilityError,
)
from exhaust_plume import (
  STRAIGHT_INTEGRAL_CENTERLINE_REFERENCE_ID,
  StraightIntegralVisualDefinition,
  StraightIntegralVisualProvider,
)
from exhaust_plume.products.model_visualization import ModelVisualizationLane, standardize_model_visualization
from exhaust_plume.providers.straight_integral_visual import StraightIntegralVisualConfiguration
from src.providers.model_lane_assertions import (
  assert_model_lane_local_field_query,
  assert_model_lane_matches_bundle,
)

from src.products.test_model_visualization import _straight_result


def _request(frame_id: str = 'source-local') -> VisualSectionedTubeRequest:
  return VisualSectionedTubeRequest(
    output_frame_id=frame_id,
    sampling=VisualSampling(maximum_section_count=12),
    requested_channels=('temperature', 'pressure'),
  )
####


def test_straight_integral_provider_binds_the_retained_integral_result() -> None:
  provider = StraightIntegralVisualProvider()
  definition = StraightIntegralVisualDefinition(frame_id='source-local', result=_straight_result())
  session = provider.create_session(definition=definition)
  snapshot = session.create_snapshot(
    time_s=2.5,
    source_pose=Pose(
      frame_id='world',
      translation_m=(1.0, 2.0, 3.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
    dynamic_state={'throttle_fraction': 0.6},
    ambient_state={'altitude_m': 12000.0},
  )
  request = _request()

  tube = snapshot.evaluate(VISUAL_SECTIONED_TUBE_V1, request)
  lane = snapshot.evaluate(
    MODEL_LANE_VISUALIZATION_V1,
    ModelLaneVisualizationRequest(visual_request=request),
  )
  raw_bundle = standardize_model_visualization(
    definition.result,
    lane=ModelVisualizationLane.STRAIGHT_INTEGRAL,
    frame_id=definition.frame_id,
    section_count=request.sampling.maximum_section_count,
    maximum_axial_extent_m=request.sampling.maximum_axial_extent_m,
  )

  assert provider.descriptor.supported_capabilities == (
    VISUAL_SECTIONED_TUBE_CAPABILITY,
    MODEL_LANE_VISUALIZATION_CAPABILITY,
    SPATIAL_LOCAL_FIELD_CAPABILITY,
  )
  assert tube.metadata.snapshot == snapshot.metadata
  assert tube.metadata.request_digest_sha256 == canonical_digest(request)
  assert lane.metadata.snapshot == snapshot.metadata
  assert lane.metadata.request_digest_sha256 == canonical_digest(
    ModelLaneVisualizationRequest(visual_request=request)
  )
  assert lane.sectioned_tube.metadata == tube.metadata
  assert lane.lane_id.value == 'straight-integral-v1'
  assert lane.fields[0].field_id == 'straight-integral-top-hat'
  assert lane.paths
  assert lane.claims.production_claim_allowed is False
  assert lane.claims.validation_level == 'UNVERIFIED'
  assert_model_lane_matches_bundle(lane, raw_bundle)
  assert_model_lane_local_field_query(snapshot, lane)
####


def test_straight_integral_provider_rejects_wrong_frame() -> None:
  session = StraightIntegralVisualProvider().create_session(
    definition=StraightIntegralVisualDefinition(frame_id='source-local', result=_straight_result())
  )
  snapshot = session.create_snapshot(
    time_s=0.0,
    source_pose=Pose(
      frame_id='world',
      translation_m=(0.0, 0.0, 0.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
    dynamic_state={},
    ambient_state={},
  )

  with pytest.raises(ProviderConfigurationError, match='output frame'):
    snapshot.evaluate(VISUAL_SECTIONED_TUBE_V1, _request('wrong-frame'))
  ####
  with pytest.raises(ProviderConfigurationError, match='output frame'):
    snapshot.evaluate(
      MODEL_LANE_VISUALIZATION_V1,
      ModelLaneVisualizationRequest(visual_request=_request('wrong-frame')),
    )
  ####
####


def _flux_ready_result(*, retain_species: bool = True):
  result = _straight_result()
  states = tuple(
    replace(
      state,
      species_mass_fractions=(('N2', 0.7), ('O2', 0.3)) if retain_species else (),
    )
    for state in result.states
  )
  return replace(result, states=states)
####


def _flux_provider(*, code_revision: str | None = 'test-revision', retain_species: bool = True):
  provider = StraightIntegralVisualProvider(
    StraightIntegralVisualConfiguration(code_revision=code_revision)
  )
  definition = StraightIntegralVisualDefinition(
    frame_id='source-local',
    result=_flux_ready_result(retain_species=retain_species),
  )
  session = provider.create_session(definition=definition)
  snapshot = session.create_snapshot(
    time_s=12.5,
    source_pose=Pose(
      frame_id='world',
      translation_m=(1.0, 2.0, 3.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
    dynamic_state={'throttle_fraction': 0.6},
    ambient_state={'altitude_m': 12000.0},
  )
  return provider, snapshot
####


def _flux_request(
    stations: tuple[float, ...],
    *,
    allow_interpolation: bool = False,
    allow_partial_results: bool = False,
) -> EngineeringFluxSectionRequest:
  return EngineeringFluxSectionRequest(
    output_frame_id='source-local',
    centerline_reference_id=STRAIGHT_INTEGRAL_CENTERLINE_REFERENCE_ID,
    centerline_arclength_m=stations,
    allow_interpolation=allow_interpolation,
    allow_partial_results=allow_partial_results,
  )
####


def test_engineering_flux_requires_explicit_provider_code_revision() -> None:
  provider, snapshot = _flux_provider(code_revision=None)

  assert ENGINEERING_FLUX_SECTION_CAPABILITY not in provider.descriptor.supported_capabilities
  assert not snapshot.supports(ENGINEERING_FLUX_SECTION_CAPABILITY)
  with pytest.raises(UnsupportedProductCapabilityError):
    snapshot.evaluate(ENGINEERING_FLUX_SECTION_V1, _flux_request((1.0,)))
  ####
####


def test_engineering_flux_native_station_preserves_source_values_and_lineage() -> None:
  provider, snapshot = _flux_provider()
  request = _flux_request((1.0,))
  result = snapshot.evaluate(ENGINEERING_FLUX_SECTION_V1, request)
  sample = result.samples[0]
  assert sample.section is not None
  section = sample.section

  assert ENGINEERING_FLUX_SECTION_CAPABILITY in provider.descriptor.supported_capabilities
  assert result.request == request
  assert result.metadata.snapshot == snapshot.metadata
  assert result.metadata.request_digest_sha256 == canonical_digest(request)
  assert result.metadata.claims.geometry.value == 'engineering_approximate'
  assert result.metadata.claims.time_model.value == 'steady'
  assert result.metadata.provenance.metadata['centerline_reference_id'] == STRAIGHT_INTEGRAL_CENTERLINE_REFERENCE_ID
  assert sample.sampling_method == 'native'
  assert sample.centerline_position_m == (1.0, 0.0, 0.0)
  assert sample.centerline_tangent == (1.0, 0.0, 0.0)
  assert section.time_s == snapshot.metadata.time_s
  assert section.frame.frame_id == 'source-local'
  assert section.provenance.code_revision == 'test-revision'
  assert section.provenance.producer_metadata['result_definition_digest_sha256']
  assert section.mass_flow_kg_s == 2.0
  assert section.momentum_flux_N == (101.0, 0.0, 0.0)
  assert section.stagnation_enthalpy_flux_W == 1001.0
  assert section.species_mass_flows_kg_s[0].species_id == 'N2'
  assert section.species_mass_flows_kg_s[0].mass_flow_kg_s == pytest.approx(1.4)
  assert section.species_mass_flows_kg_s[1].species_id == 'O2'
  assert section.species_mass_flows_kg_s[1].mass_flow_kg_s == pytest.approx(0.6)
  assert section.area_m2 == pytest.approx(pi * 0.6**2)
  assert section.pressure_Pa == section.ambient_pressure_Pa == 100_000.0
  assert section.pressure_thrust_N == (0.0, 0.0, 0.0)
  expected_second_moment = 0.6**2 / 4.0
  assert isclose(section.cross_section_second_moment_m2[0][0], expected_second_moment, rel_tol=0.0, abs_tol=1.0e-15)
  assert isclose(section.cross_section_second_moment_m2[1][1], expected_second_moment, rel_tol=0.0, abs_tol=1.0e-15)
  assert section.cross_section_second_moment_m2[0][1] == 0.0
  assert section.cross_section_second_moment_m2[1][0] == 0.0
  assert result.metadata.warnings
  with pytest.raises(ProductOutsideApplicabilityError, match='frame'):
    snapshot.evaluate(
      ENGINEERING_FLUX_SECTION_V1,
      request.model_copy(update={'output_frame_id': 'other-frame'}),
    )
  ####
  with pytest.raises(ProductOutsideApplicabilityError, match='centerline reference'):
    snapshot.evaluate(
      ENGINEERING_FLUX_SECTION_V1,
      request.model_copy(update={'centerline_reference_id': 'other-centerline'}),
    )
  ####
####


def test_engineering_flux_interpolation_is_explicit_conservative_and_bounded() -> None:
  _, snapshot = _flux_provider()
  with pytest.raises(ProductOutsideApplicabilityError, match='interpolation was not requested'):
    snapshot.evaluate(ENGINEERING_FLUX_SECTION_V1, _flux_request((0.5,)))
  ####

  request = _flux_request((0.5, 1.0 + 5.0e-13), allow_interpolation=True)
  result = snapshot.evaluate(ENGINEERING_FLUX_SECTION_V1, request)
  first, near_native = result.samples

  assert first.sampling_method == near_native.sampling_method == 'provider-interpolated'
  assert first.section is not None and near_native.section is not None
  assert first.section.mass_flow_kg_s == pytest.approx(1.5)
  assert first.section.momentum_flux_N == pytest.approx((100.5, 0.0, 0.0))
  assert first.section.stagnation_enthalpy_flux_W == pytest.approx(1000.5)
  assert first.section.species_mass_flows_kg_s[0].mass_flow_kg_s == pytest.approx(1.05)
  assert result.metadata.applicability.status.value == 'marginal'
  assert 'provider interpolation was explicitly requested' in result.metadata.applicability.reasons
  with pytest.raises(ProductOutsideApplicabilityError, match='outside the retained'):
    snapshot.evaluate(
      ENGINEERING_FLUX_SECTION_V1,
      _flux_request((2.1,), allow_interpolation=True),
    )
  ####
####


def test_engineering_flux_partial_failures_carry_no_section_values() -> None:
  _, missing_species_snapshot = _flux_provider(retain_species=False)
  request = _flux_request((0.0, 1.0), allow_partial_results=True)
  result = missing_species_snapshot.evaluate(ENGINEERING_FLUX_SECTION_V1, request)

  assert all(sample.section is None for sample in result.samples)
  assert all(sample.centerline_position_m is None for sample in result.samples)
  assert all(sample.centerline_tangent is None for sample in result.samples)
  assert all(sample.sampling_method is None for sample in result.samples)
  assert all(sample.status.code.value == 'outside_applicability' for sample in result.samples)
  assert result.metadata.applicability.status.value == 'outside'
####
