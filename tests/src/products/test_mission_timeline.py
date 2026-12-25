from __future__ import annotations

from exhaust_plume.products import MODEL_VISUALIZATION_TIMELINE_GALLERY_SCHEMA
from exhaust_plume.products import MissionFpaExposure
from exhaust_plume.products import MissionRayRadianceQuery
from exhaust_plume.products import MissionStateStepper
from exhaust_plume.products import MissionVisualizationTimeline
from exhaust_plume.products import ModelVisualizationGallerySpec
from exhaust_plume.products import write_interactive_model_visualization_timeline_gallery
from exhaust_plume.products.workflow_model_timeline_gallery import _timeline_geometry_x_axis_id
from exhaust_plume.validation import integrate_spectral_ray_result_to_fpa
import os
from collections.abc import Callable, Sequence
from copy import copy
from dataclasses import dataclass, replace
import json
from math import sqrt

import pytest

from exhaust_plume.api.v1 import (
    Pose,
    SampleStatus,
    SampleStatusCode,
    SPECTRAL_RAY_TRANSFER_V1,
    SpectralRayTransferRequest,
    SpectralSignatureResult,
    TimeModel,
    VisualSampling,
    VisualSectionedTubeRequest,
    canonical_digest,
)
from exhaust_plume.contracts.ray_transfer_v1 import (
    SpectralRayTransferResult as ProviderSpectralRayTransferResult,
)
from exhaust_plume.geometry import SectionedTubeSupport
from exhaust_plume.products import (
    GrayRadiationProfile,
    GrayOpticalProfile,
    MissionControlPoint,
    MissionControlSchedule,
    MissionFpaEvaluator,
    MissionFpaTimeline,
    MissionProductEvaluator,
    MissionRayTransferSample,
    MissionRayTransferEvaluator,
    MissionRayTransferTimeline,
    MissionSignatureEvaluator,
    MissionSignatureInputs,
    MissionState,
    MissionTimeline,
    MissionTimelineRangeError,
    MissionVisualizationEvaluator,
    ModelSignatureSampling,
    ModelSignatureReadiness,
    ModelVisualizationLane,
    PdasMissionAtmosphereProfile,
    PressureCorrectedRocketEngine,
    SignatureAngularBinning,
    LineRadiationProfile,
    SignatureTimeline,
    SignatureTimelineSample,
    SignatureTimelineQuery,
    SignatureTimelineSelectionError,
    SectionedGrayRadiationProfile,
    StandardizedModelVisualization,
    SpectralLine,
    VerticalMissionPropagator,
    build_signature_angular_heatmap,
    build_signature_direction_series,
    evaluate_model_signature,
    render_mission_signature_timeline_gallery,
    render_signature_timeline_gallery,
    standardize_model_visualization,
)
from exhaust_plume.providers import (
    GrayRayTransferDefinition,
    GrayRayTransferProvider,
    PlanarMocGrayRayTransferDefinition,
    PlanarMocGrayRayTransferProvider,
)
from exhaust_plume.validation import (
    AtmosphericPathLayer,
    DetectorResponse,
    FpaCameraOptics,
    FpaDigitizationPolicy,
    FpaPixelGeometry,
)

from src.products.test_model_signature import _profile, _straight_bundles
from src.products.test_model_visualization import (
    _MocResult,
    _basic_result,
    _curved_result,
    _reduced_result,
    _straight_result,
)


def _pose(
    translation_m: tuple[float, float, float],
    rotation_xyzw: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0),
) -> Pose:
    return Pose(
        frame_id="world",
        translation_m=translation_m,
        rotation_xyzw=rotation_xyzw,
    )
####


def _timeline() -> MissionTimeline:
    return MissionTimeline(
        (
            MissionState(
                time_s=0.0,
                source_pose=_pose((0.0, 0.0, 0.0)),
                geopotential_altitude_m=0.0,
                throttle_fraction=1.0,
                remaining_propellant_mass_kg=100.0,
                operating_point_id="liftoff",
                dynamic_state={"engine_mode": "boost"},
                ambient_state={"atmosphere_model": "standard"},
                continuous_state={
                    "chamber_pressure_Pa": 3.0e6,
                    "oxidizer_mass_fraction": 0.72,
                },
            ),
            MissionState(
                time_s=10.0,
                source_pose=_pose((100.0, 20.0, 1_000.0), (0.0, 0.0, 1.0, 0.0)),
                geopotential_altitude_m=1_000.0,
                throttle_fraction=0.5,
                remaining_propellant_mass_kg=40.0,
                operating_point_id="sustain",
                dynamic_state={"engine_mode": "sustain"},
                ambient_state={"atmosphere_model": "upper-standard"},
                continuous_state={
                    "chamber_pressure_Pa": 1.5e6,
                    "oxidizer_mass_fraction": 0.65,
                },
            ),
        )
    )
####


def _profile_for_state(state: MissionState) -> GrayRadiationProfile:
    throttle = state.throttle_fraction or 0.0
    chemistry_scale = state.continuous_state.get("oxidizer_mass_fraction", 1.0)
    return GrayRadiationProfile(
        wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
        source_function_w_sr_m=(
            2.0 * throttle * chemistry_scale,
            3.0 * throttle * chemistry_scale,
            4.0 * throttle * chemistry_scale,
        ),
        absorption_coefficient_per_m=(0.5, 1.0, 1.5),
        profile_id=f"mission-gray-{state.time_s:g}",
    )
####


def _signature_inputs_for_state(
    visualization: StandardizedModelVisualization,
    optical_profile_at: Callable[[MissionState], GrayOpticalProfile],
    atmospheric_path_layers_at: Callable[
        [MissionState], Sequence[AtmosphericPathLayer] | None
    ] | None = None,
) -> Callable[[MissionState], MissionSignatureInputs]:
    def resolve(state: MissionState) -> MissionSignatureInputs:
        layers = (
            None
            if atmospheric_path_layers_at is None
            else atmospheric_path_layers_at(state)
        )
        return MissionSignatureInputs.for_state(
            state,
            visualization=visualization,
            optical_profile=optical_profile_at(state),
            atmospheric_path_layers=layers,
        )
    ####
    return resolve
####


def _product_signature_inputs_for_state(
    optical_profile_at: Callable[[MissionState], GrayOpticalProfile],
    atmospheric_path_layers_at: Callable[
        [MissionState], Sequence[AtmosphericPathLayer] | None
    ] | None = None,
) -> Callable[[MissionState, StandardizedModelVisualization], MissionSignatureInputs]:
    def resolve(
        state: MissionState,
        visualization: StandardizedModelVisualization,
    ) -> MissionSignatureInputs:
        layers = (
            None
            if atmospheric_path_layers_at is None
            else atmospheric_path_layers_at(state)
        )
        return MissionSignatureInputs.for_state(
            state,
            visualization=visualization,
            optical_profile=optical_profile_at(state),
            atmospheric_path_layers=layers,
        )
    ####
    return resolve
####


def _synthetic_moc_visualization_result():
    """Return a display fixture that does not claim physical MOC closure."""

    result = _MocResult()
    result.field = copy(result.field)
    result.field.physical_closure_verified = False
    result.field.production_claim_allowed = False
    result.status = "synthetic-visualization-test-fixture"
    result.physical_closure_verified = False
    result.production_claim_allowed = False
    result.production_promotion_gates = {
        "physical_closure_verified": False,
        "canonical_free_boundary_verified": False,
        "refinement_verified": False,
    }
    return result
####


def _fpa_geometry(request: SpectralRayTransferRequest) -> FpaPixelGeometry:
    return FpaPixelGeometry(
        width_px=2,
        height_px=1,
        ray_pixel_indices_row_col=((0, 0), (0, 1)),
        ray_collection_weights_m2_sr=(1.0e-6, 2.0e-6),
        ray_request_digest_sha256=canonical_digest(request),
        camera_optics=FpaCameraOptics(
            camera_id="mission-camera",
            focal_length_m=0.05,
            pixel_pitch_m=(5.0e-6, 5.0e-6),
            principal_point_px=(0.5, 0.0),
            aperture_area_m2=1.0e-4,
        ),
    )
####


def _detector_for_mission() -> DetectorResponse:
    return DetectorResponse(
        wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
        quantum_efficiency=(0.5, 0.6, 0.7),
        optical_throughput=(0.8, 0.9, 1.0),
        response_id="mission-detector",
    )
####


def _ray_transfer_for_state(
    state: MissionState,
) -> tuple[SpectralRayTransferRequest, ProviderSpectralRayTransferResult]:
    definition = GrayRayTransferDefinition(
        frame_id="sensor",
        support=SectionedTubeSupport(
            frame_id="sensor",
            centers_m=((0.0, 0.0, 0.0), (2.0, 0.0, 0.0)),
            radii_m=(1.0, 1.0),
        ),
        wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
        source_function_w_sr_m=(2.0, 4.0, 8.0),
        absorption_coefficient_per_m=(0.5, 1.0, 2.0),
    )
    session = GrayRayTransferProvider().create_session(definition=definition)
    try:
        snapshot = session.create_snapshot(
            time_s=state.time_s,
            source_pose=state.source_pose,
            dynamic_state=state.snapshot_dynamic_state(),
            ambient_state=state.snapshot_ambient_state(),
        )
        request = SpectralRayTransferRequest(
            ray_frame_id="sensor",
            ray_origins_m=((-2.0, 0.0, 0.0), (4.0, 0.0, 0.0)),
            ray_directions=((1.0, 0.0, 0.0), (-1.0, 0.0, 0.0)),
            ray_t_min_m=(0.0, 0.0),
            ray_t_max_m=(10.0, 10.0),
            wavelengths_m=definition.wavelengths_m,
        )
        result = snapshot.evaluate(
            SPECTRAL_RAY_TRANSFER_V1,
            request,
        )
    finally:
        session.close()
    ####
    return request, result
####


def _visual_evaluator(visualization) -> MissionVisualizationEvaluator:
    return MissionVisualizationEvaluator(
        timeline=_timeline(),
        visualization_at=lambda _state: visualization,
        request=VisualSectionedTubeRequest(
            output_frame_id=visualization.frame_id,
            sampling=VisualSampling(maximum_section_count=8),
        ),
    )
####


def test_timeline_interpolates_vehicle_state_and_cursor_is_functional() -> None:
    timeline = _timeline()

    midpoint = timeline.sample_at(5.0)
    initial = timeline.cursor_at()
    advanced = initial.advance_by(5.0)

    assert midpoint.time_s == pytest.approx(5.0)
    assert midpoint.source_pose.translation_m == pytest.approx((50.0, 10.0, 500.0))
    assert midpoint.source_pose.rotation_xyzw == pytest.approx((0.0, 0.0, sqrt(0.5), sqrt(0.5)))
    assert midpoint.geopotential_altitude_m == pytest.approx(500.0)
    assert midpoint.throttle_fraction == pytest.approx(0.75)
    assert midpoint.remaining_propellant_mass_kg == pytest.approx(70.0)
    assert midpoint.continuous_state["chamber_pressure_Pa"] == pytest.approx(2.25e6)
    assert midpoint.continuous_state["oxidizer_mass_fraction"] == pytest.approx(0.685)
    assert midpoint.operating_point_id == "liftoff"
    assert dict(midpoint.dynamic_state) == {"engine_mode": "boost"}
    assert initial.state.time_s == pytest.approx(0.0)
    assert advanced.state == midpoint
    with pytest.raises(ValueError, match="cannot advance backward"):
        advanced.advance_to(4.0)
    ####
    with pytest.raises(MissionTimelineRangeError, match="outside"):
        timeline.sample_at(10.1)
    ####
####


def test_propagated_mission_timeline_feeds_three_bound_products() -> None:
    initial_state = MissionState(
        time_s=0.0,
        source_pose=_pose((0.0, 0.0, 1_000.0)),
        geopotential_altitude_m=1_000.0,
        throttle_fraction=0.5,
        remaining_propellant_mass_kg=100.0,
        operating_point_id="boost",
    )
    propagator = VerticalMissionPropagator(
        engine=PressureCorrectedRocketEngine(
            engine_id="test-booster",
            version="1",
            vacuum_thrust_N=10_000.0,
            mass_flow_kg_s=0.1,
            exit_area_m2=0.01,
        ),
        controls=MissionControlSchedule((
            MissionControlPoint(0.0, 0.5, "boost"),
            MissionControlPoint(2.0, 0.5, "boost"),
        )),
        atmosphere=PdasMissionAtmosphereProfile(),
        dry_mass_kg=500.0,
        maximum_step_s=0.2,
    )
    propagation = propagator.propagate(initial_state, (0.0, 1.0, 2.0))
    visualization = _straight_bundles()[0]
    evaluator = MissionSignatureEvaluator(
        timeline=propagation.timeline,
        inputs_at=_signature_inputs_for_state(visualization, _profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )
    visual_evaluator = MissionVisualizationEvaluator(
        timeline=propagation.timeline,
        visualization_at=lambda _state: visualization,
        request=VisualSectionedTubeRequest(
            output_frame_id=visualization.frame_id,
            sampling=VisualSampling(maximum_section_count=8),
        ),
    )
    fpa_evaluator = MissionFpaEvaluator(
        timeline=propagation.timeline,
        ray_transfer_at=_ray_transfer_for_state,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 1.0,
    )

    times_s = (0.0, 0.5, 1.0, 2.0)
    visual_samples = tuple(visual_evaluator.sample_at(time_s) for time_s in times_s)
    signature_timeline = evaluator.evaluate_timeline(times_s)
    fpa_timeline = fpa_evaluator.evaluate_timeline(times_s)

    assert signature_timeline.times_s == times_s
    assert fpa_timeline.times_s == times_s
    assert tuple(sample.state.time_s for sample in visual_samples) == times_s
    for index, (visual_sample, signature_sample, fpa_sample) in enumerate(
        zip(visual_samples, signature_timeline.samples, fpa_timeline.samples, strict=True)
    ):
        state = propagation.timeline.sample_at(times_s[index])
        visual_snapshot = visual_sample.visual_product.metadata.snapshot
        assert visual_snapshot.time_s == state.time_s
        assert visual_snapshot.source_pose == state.source_pose
        assert visual_snapshot.dynamic_state_digest_sha256 == canonical_digest(
            state.snapshot_dynamic_state()
        )
        assert visual_snapshot.ambient_state_digest_sha256 == canonical_digest(
            state.snapshot_ambient_state()
        )

        signature_snapshot = signature_sample.result.metadata.snapshot
        optical_profile = _profile_for_state(state)
        expected_dynamic_state = {
            "flow_model_lane": visualization.lane_id,
            "flow_model_id": visualization.model_id,
            "optical_profile_id": optical_profile.profile_id,
            "caller_dynamic_state": state.snapshot_dynamic_state(),
        }
        assert signature_snapshot.time_s == state.time_s
        assert signature_snapshot.source_pose == state.source_pose
        assert signature_snapshot.dynamic_state_digest_sha256 == canonical_digest(
            expected_dynamic_state
        )
        assert signature_snapshot.ambient_state_digest_sha256 == canonical_digest(
            state.snapshot_ambient_state()
        )
        assert fpa_sample.state == state
        assert fpa_sample.ray_transfer.metadata.snapshot.time_s == state.time_s
        assert fpa_sample.ray_transfer.metadata.snapshot.source_pose == state.source_pose
        assert fpa_sample.ray_transfer.metadata.snapshot.dynamic_state_digest_sha256 == canonical_digest(
            state.snapshot_dynamic_state()
        )
        assert fpa_sample.ray_transfer.metadata.snapshot.ambient_state_digest_sha256 == canonical_digest(
            state.snapshot_ambient_state()
        )
    ####
    assert propagation.physical_validation_verified is False
    assert propagation.production_claim_allowed is False
####


def test_mission_state_deep_freezes_nested_context_values() -> None:
    chemistry = {"h2o_mole_fraction": 0.1}
    calibration_tags = ["nominal", "chamber-a"]
    state = MissionState(
        time_s=0.0,
        source_pose=_pose((0.0, 0.0, 0.0)),
        dynamic_state={
            "chemistry": chemistry,
            "calibration_tags": calibration_tags,
        },
    )

    chemistry["h2o_mole_fraction"] = 0.9
    calibration_tags.append("mutated")

    assert state.dynamic_state["chemistry"]["h2o_mole_fraction"] == pytest.approx(0.1)
    assert state.dynamic_state["calibration_tags"] == ("nominal", "chamber-a")
    with pytest.raises(TypeError):
        state.dynamic_state["chemistry"]["h2o_mole_fraction"] = 0.5
    ####
####


@pytest.mark.parametrize('field', ('dynamic_state', 'ambient_state'))
def test_mission_context_rejects_ambiguous_nested_keys(field: str) -> None:
    with pytest.raises(ValueError, match='context keys must be strings'):
        MissionState(
            time_s=0.0,
            source_pose=_pose((0.0, 0.0, 0.0)),
            **{field: {'nested': [{1: 'numeric', '1': 'text'}]}},
        )
    ####
####


def test_mission_context_rejects_mutable_objects_and_cycles() -> None:
    @dataclass
    class MutableValue:
        value: float
    ####

    cycle: list[object] = []
    cycle.append(cycle)
    for value in (MutableValue(1.0), cycle, float('nan')):
        with pytest.raises(ValueError, match='canonicalizable contract data'):
            MissionState(
                time_s=0.0,
                source_pose=_pose((0.0, 0.0, 0.0)),
                dynamic_state={'value': value},
            )
        ####
    ####
####


def test_timeline_linearly_interpolates_only_declared_nested_context_paths() -> None:
    lower = MissionState(
        time_s=0.0,
        source_pose=_pose((0.0, 0.0, 0.0)),
        throttle_fraction=1.0,
        dynamic_state={
            "engine_mode": "boost",
            "chemistry": {"h2o_mole_fraction": 0.1, "co_mole_fraction": 0.2},
        },
        ambient_state={"atmosphere_model": "lower", "pressure_Pa": 100_000.0},
    )
    upper = MissionState(
        time_s=10.0,
        source_pose=_pose((0.0, 0.0, 1_000.0)),
        throttle_fraction=0.5,
        dynamic_state={
            "engine_mode": "sustain",
            "chemistry": {"h2o_mole_fraction": 0.3, "co_mole_fraction": 0.4},
        },
        ambient_state={"atmosphere_model": "upper", "pressure_Pa": 80_000.0},
    )
    timeline = MissionTimeline(
        (lower, upper),
        linear_dynamic_state_paths=("chemistry.h2o_mole_fraction",),
        linear_ambient_state_paths=("pressure_Pa",),
    )

    midpoint = timeline.cursor_at().advance_to(5.0).state

    assert midpoint.dynamic_state["engine_mode"] == "boost"
    assert midpoint.dynamic_state["chemistry"]["h2o_mole_fraction"] == pytest.approx(0.2)
    assert midpoint.dynamic_state["chemistry"]["co_mole_fraction"] == pytest.approx(0.2)
    assert midpoint.ambient_state["atmosphere_model"] == "lower"
    assert midpoint.ambient_state["pressure_Pa"] == pytest.approx(90_000.0)
    assert timeline.sample_at(10.0) == upper
    assert timeline.sample_at(0.0) == lower
####


def test_interpolated_mission_state_binds_visual_signature_and_fpa_products() -> None:
    timeline = MissionTimeline(
        (
            MissionState(
                time_s=0.0,
                source_pose=_pose((0.0, 0.0, 0.0)),
                operating_point_id="boost",
                dynamic_state={
                    "engine_mode": "boost",
                    "chemistry": {"emission_scale": 0.1},
                },
                ambient_state={"atmosphere_model": "lower", "pressure_Pa": 100_000.0},
            ),
            MissionState(
                time_s=10.0,
                source_pose=_pose((0.0, 0.0, 1_000.0)),
                operating_point_id="sustain",
                dynamic_state={
                    "engine_mode": "sustain",
                    "chemistry": {"emission_scale": 0.3},
                },
                ambient_state={"atmosphere_model": "upper", "pressure_Pa": 80_000.0},
            ),
        ),
        linear_dynamic_state_paths=("chemistry.emission_scale",),
        linear_ambient_state_paths=("pressure_Pa",),
    )
    visualization = _straight_bundles()[0]
    visual_evaluator = MissionVisualizationEvaluator(
        timeline=timeline,
        visualization_at=lambda _state: visualization,
        request=VisualSectionedTubeRequest(
            output_frame_id=visualization.frame_id,
            sampling=VisualSampling(maximum_section_count=8),
        ),
    )
    signature_evaluator = MissionSignatureEvaluator(
        timeline=timeline,
        inputs_at=_signature_inputs_for_state(
            visualization,
            lambda state: GrayRadiationProfile(
                wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
                source_function_w_sr_m=(
                    state.dynamic_state["chemistry"]["emission_scale"],
                    2.0 * state.dynamic_state["chemistry"]["emission_scale"],
                    3.0 * state.dynamic_state["chemistry"]["emission_scale"],
                ),
                absorption_coefficient_per_m=(0.5, 1.0, 1.5),
                profile_id=f"mission-cross-product-{state.time_s:g}",
            ),
            lambda state: (
                AtmosphericPathLayer(
                    source_function_w_sr_m=(0.5, 0.5, 0.5),
                    absorption_coefficient_per_m=(0.0, 0.0, 0.0),
                    length_m=state.ambient_state["pressure_Pa"] / 100_000.0,
                    layer_id=f"pressure-path-{state.time_s:g}",
                ),
            ),
        ),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )
    fpa_evaluator = MissionFpaEvaluator(
        timeline=timeline,
        ray_transfer_at=_ray_transfer_for_state,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda state: (
            1.0
            + state.dynamic_state["chemistry"]["emission_scale"]
            + state.ambient_state["pressure_Pa"] / 200_000.0
        ),
    )

    times_s = (0.0, 5.0, 10.0)
    visual_samples = tuple(visual_evaluator.sample_at(time_s) for time_s in times_s)
    signature_timeline = signature_evaluator.evaluate_timeline(times_s)
    fpa_timeline = fpa_evaluator.evaluate_timeline(times_s)

    assert signature_timeline.times_s == times_s
    assert fpa_timeline.times_s == times_s
    assert tuple(sample.state.time_s for sample in visual_samples) == times_s
    assert len({sample.visual_product.metadata.snapshot.snapshot_id for sample in visual_samples}) == 3
    assert len({sample.result.metadata.result_id for sample in signature_timeline.samples}) == 3
    assert len(
        {sample.ray_transfer.metadata.snapshot.snapshot_id for sample in fpa_timeline.samples}
    ) == 3

    for index, (visual_sample, signature_sample, fpa_sample) in enumerate(
        zip(visual_samples, signature_timeline.samples, fpa_timeline.samples, strict=True)
    ):
        state = visual_sample.state
        signature = signature_sample.result

        assert signature_sample.time_s == state.time_s == fpa_sample.state.time_s
        assert fpa_sample.state == state
        assert visual_sample.visual_product.metadata.snapshot.dynamic_state_digest_sha256 == (
            canonical_digest(state.snapshot_dynamic_state())
        )
        assert visual_sample.visual_product.metadata.snapshot.ambient_state_digest_sha256 == (
            canonical_digest(state.snapshot_ambient_state())
        )
        assert signature.metadata.snapshot.ambient_state_digest_sha256 == (
            canonical_digest(state.snapshot_ambient_state())
        )
        assert all(all(row) for row in signature.validity_mask)
        assert fpa_sample.ray_transfer.metadata.snapshot.dynamic_state_digest_sha256 == (
            canonical_digest(state.snapshot_dynamic_state())
        )
        assert fpa_sample.ray_transfer.metadata.snapshot.ambient_state_digest_sha256 == (
            canonical_digest(state.snapshot_ambient_state())
        )
        assert all(all(row) for row in fpa_sample.image.validity_mask)
        assert fpa_sample.exposure_s == pytest.approx((1.6, 1.65, 1.7)[index])
    ####
    midpoint = visual_samples[1].state
    assert midpoint.dynamic_state["engine_mode"] == "boost"
    assert midpoint.dynamic_state["chemistry"]["emission_scale"] == pytest.approx(0.2)
    assert midpoint.ambient_state["atmosphere_model"] == "lower"
    assert midpoint.ambient_state["pressure_Pa"] == pytest.approx(90_000.0)
    assert signature_timeline.samples[0].result.spectral_radiant_intensity != (
        signature_timeline.samples[-1].result.spectral_radiant_intensity
    )
    assert fpa_timeline.samples[0].image.expected_electrons != (
        fpa_timeline.samples[-1].image.expected_electrons
    )

    query = signature_evaluator.query_at(
        time_s=5.0,
        direction_index=0,
        wavelength_index=1,
    )
    midpoint_signature = signature_timeline.samples[1].result
    assert query.source_result_id == midpoint_signature.metadata.result_id
    assert query.spectral_radiant_intensity_w_sr_m == pytest.approx(
        midpoint_signature.spectral_radiant_intensity[0][1]
    )
####


def test_timeline_rejects_undeclared_or_nonnumeric_interpolated_context_paths() -> None:
    timeline_states = _timeline().states

    with pytest.raises(ValueError, match="must exist at every schedule node"):
        MissionTimeline(
            timeline_states,
            linear_dynamic_state_paths=("chemistry.h2o_mole_fraction",),
        )
    ####
    with pytest.raises(ValueError, match="must be finite numeric data"):
        MissionTimeline(
            timeline_states,
            linear_dynamic_state_paths=("engine_mode",),
        )
    ####
    with pytest.raises(ValueError, match="must be unique"):
        MissionTimeline(
            timeline_states,
            linear_dynamic_state_paths=("engine_mode", "engine_mode"),
        )
    ####
    overflowing_states = (
        MissionState(
            time_s=0.0,
            source_pose=_pose((0.0, 0.0, 0.0)),
            dynamic_state={"chemistry": {"emission_scale": 10**1000}},
        ),
        MissionState(
            time_s=1.0,
            source_pose=_pose((0.0, 0.0, 1.0)),
            dynamic_state={"chemistry": {"emission_scale": 1.0}},
        ),
    )
    with pytest.raises(ValueError, match="must be finite numeric data"):
        MissionTimeline(
            overflowing_states,
            linear_dynamic_state_paths=("chemistry.emission_scale",),
        )
    ####
####


def test_mission_signature_timeline_keeps_invalid_samples_masked_and_uncertainty_bound() -> None:
    visualization = _straight_bundles()[0]
    evaluator = MissionSignatureEvaluator(
        timeline=_timeline(),
        inputs_at=_signature_inputs_for_state(visualization, _profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )
    valid_timeline = evaluator.evaluate_timeline((0.0, 5.0, 10.0))
    initial_sample = valid_timeline.samples[0]
    middle_sample = valid_timeline.samples[1]
    final_sample = valid_timeline.samples[2]

    def with_declared_uncertainty(
        sample: SignatureTimelineSample,
        uncertainty: tuple[float, float, float],
        fixture_id: str,
    ) -> SpectralSignatureResult:
        payload = sample.result.model_dump(mode="python")
        payload["metadata"]["result_id"] = canonical_digest(
            {"parent_result_id": sample.result.metadata.result_id, "fixture": fixture_id}
        )[:24]
        payload["absolute_standard_uncertainty"] = (uncertainty,)
        return SpectralSignatureResult.model_validate(payload)
    ####

    invalid_payload = middle_sample.result.model_dump(mode="python")
    invalid_payload["metadata"]["result_id"] = canonical_digest(
        {"parent_result_id": middle_sample.result.metadata.result_id, "fixture": "invalid-middle"}
    )[:24]
    invalid_payload["spectral_radiant_intensity"] = ((0.0, 0.0, 0.0),)
    invalid_payload["validity_mask"] = ((False, False, False),)
    invalid_payload["absolute_standard_uncertainty"] = ((0.0, 0.0, 0.0),)
    invalid_payload["direction_status"] = (
        SampleStatus(
            code=SampleStatusCode.OUTSIDE_APPLICABILITY,
            message="declared invalid mission sample fixture",
        ),
    )
    invalid_result = SpectralSignatureResult.model_validate(invalid_payload)
    masked_timeline = SignatureTimeline(
        (
            SignatureTimelineSample(
                initial_sample.request,
                with_declared_uncertainty(initial_sample, (0.01, 0.02, 0.03), "initial-uncertainty"),
            ),
            SignatureTimelineSample(middle_sample.request, invalid_result),
            SignatureTimelineSample(
                final_sample.request,
                with_declared_uncertainty(final_sample, (0.03, 0.04, 0.05), "final-uncertainty"),
            ),
        )
    )

    initial_query = masked_timeline.query_at(
        time_s=0.0,
        direction_index=0,
        wavelength_index=1,
    )
    query = masked_timeline.query_at(
        time_s=5.0,
        direction_index=0,
        wavelength_index=1,
    )
    series = build_signature_direction_series(
        masked_timeline,
        direction_index=0,
        wavelength_index=1,
    )

    assert query.valid is False
    assert query.spectral_radiant_intensity_w_sr_m is None
    assert query.absolute_standard_uncertainty_w_sr_m is None
    assert query.status.code is SampleStatusCode.OUTSIDE_APPLICABILITY
    assert initial_query.valid is True
    assert initial_query.absolute_standard_uncertainty_w_sr_m == pytest.approx(0.02)
    assert series.times_s == (0.0, 5.0, 10.0)
    assert series.validity_mask == (True, False, True)
    assert series.spectral_radiant_intensity_w_sr_m[1] is None
    assert series.absolute_standard_uncertainty_w_sr_m == (0.02, None, 0.04)
    assert series.result_ids[1] == invalid_result.metadata.result_id
####


def test_mission_fpa_timeline_propagates_provider_invalid_ray_to_pixel_mask() -> None:
    wavelengths_m = (1.0e-6, 2.0e-6, 3.0e-6)
    definition = PlanarMocGrayRayTransferDefinition(
        frame_id="world",
        polygons_xr_m=(((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)),),
        wavelengths_m=wavelengths_m,
        source_function_w_sr_m_by_cell=((2.0, 3.0, 4.0),),
        absorption_coefficient_per_m_by_cell=((0.5, 1.0, 1.5),),
        extrusion_depth_m=1.0,
        field_id="mission-invalid-mask-fixture",
    )
    provider = PlanarMocGrayRayTransferProvider()

    def ray_transfer_for_state(
        state: MissionState,
    ) -> tuple[SpectralRayTransferRequest, ProviderSpectralRayTransferResult]:
        session = provider.create_session(definition=definition)
        try:
            snapshot = session.create_snapshot(
                time_s=state.time_s,
                source_pose=state.source_pose,
                dynamic_state=state.snapshot_dynamic_state(),
                ambient_state=state.snapshot_ambient_state(),
            )
            first_origin = (2.0, 0.0, 1.0) if state.time_s == 5.0 else (2.0, 0.0, 0.0)
            request = SpectralRayTransferRequest(
                ray_frame_id="world",
                ray_origins_m=(first_origin, (2.0, 0.5, 0.0)),
                ray_directions=((-1.0, 0.0, 0.0), (-1.0, 0.0, 0.0)),
                ray_t_min_m=(0.0, 0.0),
                ray_t_max_m=(4.0, 4.0),
                wavelengths_m=wavelengths_m,
            )
            result = snapshot.evaluate(
                SPECTRAL_RAY_TRANSFER_V1,
                request,
            )
        finally:
            session.close()
        ####
        return request, result
    ####

    evaluator = MissionFpaEvaluator(
        timeline=_timeline(),
        ray_transfer_at=ray_transfer_for_state,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 1.0,
    )

    timeline = evaluator.evaluate_timeline((0.0, 5.0, 10.0))
    initial, invalid, final = timeline.samples

    assert timeline.times_s == (0.0, 5.0, 10.0)
    assert initial.image.validity_mask == ((True, True),)
    assert invalid.ray_transfer.ray_status[0].code is SampleStatusCode.OUTSIDE_APPLICABILITY
    assert invalid.image.validity_mask == ((False, True),)
    assert invalid.image.expected_electrons[0][0] == 0.0
    assert invalid.image.noise_variance_e2[0][0] == 0.0
    assert invalid.image.expected_electrons[0][1] > 0.0
    assert final.image.validity_mask == ((True, True),)
    assert invalid.ray_transfer.metadata.snapshot.dynamic_state_digest_sha256 == canonical_digest(
        invalid.state.snapshot_dynamic_state()
    )
    assert invalid.ray_transfer.metadata.snapshot.ambient_state_digest_sha256 == canonical_digest(
        invalid.state.snapshot_ambient_state()
    )
####


def test_signature_evaluator_binds_interpolated_chemistry_to_exact_snapshot() -> None:
    timeline = MissionTimeline(
        (
            MissionState(
                time_s=0.0,
                source_pose=_pose((0.0, 0.0, 0.0)),
                dynamic_state={"chemistry": {"emission_scale": 0.1}},
            ),
            MissionState(
                time_s=10.0,
                source_pose=_pose((0.0, 0.0, 1_000.0)),
                dynamic_state={"chemistry": {"emission_scale": 0.3}},
            ),
        ),
        linear_dynamic_state_paths=("chemistry.emission_scale",),
    )
    visualization = _straight_bundles()[0]
    evaluator = MissionSignatureEvaluator(
        timeline=timeline,
        inputs_at=_signature_inputs_for_state(
            visualization,
            lambda state: GrayRadiationProfile(
                wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
                source_function_w_sr_m=(
                    state.dynamic_state["chemistry"]["emission_scale"],
                    2.0 * state.dynamic_state["chemistry"]["emission_scale"],
                    3.0 * state.dynamic_state["chemistry"]["emission_scale"],
                ),
                absorption_coefficient_per_m=(0.5, 1.0, 1.5),
                profile_id=f"mission-chemistry-{state.time_s:g}",
            ),
        ),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )

    sample = evaluator.sample_at(5.0)
    expected_snapshot_state = {
        "flow_model_lane": sample.visualization.lane_id,
        "flow_model_id": sample.visualization.model_id,
        "optical_profile_id": sample.optical_profile.profile_id,
        "caller_dynamic_state": sample.state.snapshot_dynamic_state(),
    }

    assert sample.state.dynamic_state["chemistry"]["emission_scale"] == pytest.approx(0.2)
    assert sample.signature.metadata.snapshot.dynamic_state_digest_sha256 == canonical_digest(
        expected_snapshot_state
    )
    assert sample.signature.metadata.snapshot.time_s == pytest.approx(5.0)
    assert sample.signature.spectral_radiant_intensity[0][0] > 0.0
####


def test_mission_evaluator_resolves_and_records_prescribed_time_state() -> None:
    timeline = _timeline()
    visualization = _straight_bundles()[0]
    evaluator = MissionSignatureEvaluator(
        timeline=timeline,
        inputs_at=_signature_inputs_for_state(visualization, _profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )

    initial = evaluator.sample_at(0.0)
    midpoint = evaluator.evaluate_cursor(timeline.cursor_at().advance_by(5.0))
    final = evaluator.sample_at(10.0)

    assert midpoint.signature.metadata.snapshot.time_s == pytest.approx(5.0)
    assert midpoint.signature.metadata.snapshot.source_pose == midpoint.state.source_pose
    assert midpoint.signature.metadata.claims.time_model is TimeModel.PRESCRIBED_TRANSIENT
    assert midpoint.signature.metadata.provenance.metadata["signature_time_model"] == "prescribed_transient"
    expected_inputs = MissionSignatureInputs.for_state(
        midpoint.state,
        visualization=midpoint.visualization,
        optical_profile=midpoint.optical_profile,
    )
    assert midpoint.signature.metadata.provenance.metadata[
        "mission_signature_input_state_digest_sha256"
    ] == expected_inputs.state_digest_sha256
    assert midpoint.signature.metadata.snapshot.dynamic_state_digest_sha256 != (initial.signature.metadata.snapshot.dynamic_state_digest_sha256)
    assert final.signature.metadata.snapshot.ambient_state_digest_sha256 != (initial.signature.metadata.snapshot.ambient_state_digest_sha256)
    assert midpoint.signature.spectral_radiant_intensity != initial.signature.spectral_radiant_intensity
    assert final.signature.spectral_radiant_intensity != initial.signature.spectral_radiant_intensity
####


def test_mission_signature_gallery_binds_state_tracks_to_exact_angular_samples(
    tmp_path,
) -> None:
    import matplotlib

    matplotlib.use('Agg')
    timeline = MissionTimeline(
        (
            MissionState(
                time_s=0.0,
                source_pose=_pose((0.0, 0.0, 0.0)),
                geopotential_altitude_m=0.0,
                throttle_fraction=1.0,
                remaining_propellant_mass_kg=100.0,
                operating_point_id='boost',
                dynamic_state={'chemistry': {'emission_scale': 0.1}},
                ambient_state={'pressure_pa': 101_325.0},
            ),
            MissionState(
                time_s=10.0,
                source_pose=_pose((100.0, 0.0, 1_000.0)),
                geopotential_altitude_m=1_000.0,
                throttle_fraction=0.4,
                remaining_propellant_mass_kg=40.0,
                operating_point_id='sustain',
                dynamic_state={'chemistry': {'emission_scale': 0.3}},
                ambient_state={'pressure_pa': 26_436.0},
            ),
        ),
        linear_dynamic_state_paths=('chemistry.emission_scale',),
        linear_ambient_state_paths=('pressure_pa',),
    )
    visualization = _straight_bundles()[0]
    evaluator = MissionSignatureEvaluator(
        timeline=timeline,
        inputs_at=_signature_inputs_for_state(visualization, _profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
            transverse_sample_count=5,
        ),
    )

    manifest = render_mission_signature_timeline_gallery(
        evaluator,
        (0.0, 5.0, 10.0),
        tmp_path,
        wavelength_index=1,
        binning=SignatureAngularBinning(azimuth_bin_count=4, elevation_bin_count=2),
    )

    payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))
    interactive = (tmp_path / 'signature_timeline_interactive.html').read_text(
        encoding='utf-8'
    )
    state_csv = (tmp_path / 'signature_timeline_mission_states.csv').read_text(
        encoding='utf-8'
    )
    assert manifest.times_s == (0.0, 5.0, 10.0)
    assert len(manifest.mission_state_digests_sha256) == 3
    assert manifest.mission_state_artifact_path == 'signature_timeline_mission_states.csv'
    assert payload['mission_state_digests_sha256'] == list(
        manifest.mission_state_digests_sha256
    )
    assert 'signature.mission-state-inputs' in {
        artifact['view_id'] for artifact in payload['artifacts']
    }
    assert 'signature.mission-state-tracks' in {
        artifact['view_id'] for artifact in payload['artifacts']
    }
    assert 'emission_scale' in interactive
    assert 'pressure_pa' in interactive
    assert '0.2' in interactive
    assert '0.2' in state_csv
    assert 'signature_mission_state.png' in {path.name for path in tmp_path.iterdir()}

    exact_sample = evaluator.sample_at(5.0)
    stale_state = replace(exact_sample.state, throttle_fraction=0.2)
    with pytest.raises(ValueError, match='mission dynamic state must match'):
        render_signature_timeline_gallery(
            SignatureTimeline((
                SignatureTimelineSample(
                    request=exact_sample.request,
                    result=exact_sample.signature,
                ),
            )),
            tmp_path / 'mismatched-state',
            mission_states=(stale_state,),
        )
    ####
####


def test_mission_signature_evaluator_rejects_inputs_bound_to_another_state() -> None:
    timeline = _timeline()
    visualization = _straight_bundles()[0]
    state = timeline.sample_at(5.0)
    stale_state = replace(state, throttle_fraction=0.6)
    stale_inputs = MissionSignatureInputs.for_state(
        stale_state,
        visualization=visualization,
        optical_profile=_profile_for_state(stale_state),
    )
    evaluator = MissionSignatureEvaluator(
        timeline=timeline,
        inputs_at=lambda _state: stale_inputs,
    )

    with pytest.raises(ValueError, match="exact mission state"):
        evaluator.sample_at(5.0)
    ####
####


def test_mission_samples_reject_mixed_visual_and_signature_lineage() -> None:
    visualization = _straight_bundles()[0]
    visual = _visual_evaluator(visualization)
    first_visual, second_visual = visual.sample_at(0.0), visual.sample_at(5.0)
    with pytest.raises(ValueError, match="visual product must bind"):
        replace(first_visual, visual_product=second_visual.visual_product)
    ####
    with pytest.raises(ValueError, match="visual product must bind"):
        replace(first_visual, state=second_visual.state)
    ####

    evaluator = MissionSignatureEvaluator(
        timeline=_timeline(),
        inputs_at=_signature_inputs_for_state(visualization, _profile_for_state),
    )
    first, second = evaluator.sample_at(0.0), evaluator.sample_at(5.0)
    with pytest.raises(ValueError, match="exact mission request"):
        replace(first, request=first.request.model_copy(update={"allow_partial_results": True}))
    ####
    with pytest.raises(ValueError, match="exact mission state"):
        replace(first, state=second.state)
    ####
    with pytest.raises(ValueError, match="flow and optical profile"):
        replace(first, optical_profile=second.optical_profile)
    ####
####


def test_combined_product_rejects_mixed_signature_inputs() -> None:
    visualization = _straight_bundles()[0]
    evaluator = MissionProductEvaluator(
        visualization_evaluator=_visual_evaluator(visualization),
        signature_inputs_at=_product_signature_inputs_for_state(_profile_for_state),
    )
    first, second = evaluator.sample_at(0.0), evaluator.sample_at(5.0)
    with pytest.raises(ValueError, match="flow, optics"):
        replace(first, optical_profile=second.optical_profile)
    ####
    with pytest.raises(ValueError, match="assessment must match"):
        replace(first, optical_profile=None)
    ####
    with pytest.raises(ValueError, match="availability"):
        replace(first, signature=None)
    ####
    with pytest.raises(ValueError, match="exact mission time"):
        replace(first, signature=second.signature)
    ####
    with pytest.raises(ValueError, match="atmospheric path"):
        replace(first, atmospheric_path_layers=(
            AtmosphericPathLayer(
                source_function_w_sr_m=(0.0, 0.0, 0.0),
                absorption_coefficient_per_m=(0.0, 0.0, 0.0),
                length_m=1.0,
                layer_id="other-path",
            ),
        ))
    ####
####


def test_combined_mission_product_rejects_signature_inputs_from_another_state() -> None:
    timeline = _timeline()
    visualization = _straight_bundles()[0]
    state = timeline.sample_at(5.0)
    stale_state = replace(state, throttle_fraction=0.6)
    stale_inputs = MissionSignatureInputs.for_state(
        stale_state,
        visualization=visualization,
        optical_profile=_profile_for_state(stale_state),
    )
    evaluator = MissionProductEvaluator(
        visualization_evaluator=_visual_evaluator(visualization),
        signature_inputs_at=lambda _state, _visualization: stale_inputs,
    )

    with pytest.raises(ValueError, match="exact mission state"):
        evaluator.sample_at(5.0)
    ####
####


def test_mission_signature_resolves_explicit_atmospheric_path_per_state() -> None:
    timeline = _timeline()
    visualization = _straight_bundles()[0]

    def atmospheric_path_for_state(state: MissionState) -> tuple[AtmosphericPathLayer, ...]:
        return (
            AtmosphericPathLayer(
                source_function_w_sr_m=(0.5, 0.5, 0.5),
                absorption_coefficient_per_m=(0.0, 0.0, 0.0),
                length_m=1.0 + state.time_s / 10.0,
                layer_id=f"mission-path-{state.time_s:g}",
            ),
        )
    ####

    evaluator = MissionSignatureEvaluator(
        timeline=timeline,
        inputs_at=_signature_inputs_for_state(
            visualization,
            _profile_for_state,
            atmospheric_path_layers_at=atmospheric_path_for_state,
        ),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )

    initial = evaluator.sample_at(0.0)
    midpoint = evaluator.sample_at(5.0)

    assert initial.atmospheric_path_layers is not None
    assert midpoint.atmospheric_path_layers is not None
    assert initial.atmospheric_path_layers[0].layer_id == "mission-path-0"
    assert midpoint.atmospheric_path_layers[0].layer_id == "mission-path-5"
    assert initial.signature.metadata.provenance.metadata["atmospheric_path_layer_count"] == "1"
    assert midpoint.signature.metadata.provenance.metadata["atmospheric_path_layer_ids"] == "mission-path-5"
    assert initial.signature.metadata.provenance.metadata["atmospheric_path_layer_digest"] != (
        midpoint.signature.metadata.provenance.metadata["atmospheric_path_layer_digest"]
    )
    assert initial.signature.spectral_radiant_intensity != midpoint.signature.spectral_radiant_intensity
####


def test_mission_signature_query_re_evaluates_an_arbitrary_time_without_output_interpolation() -> None:
    timeline = _timeline()
    visualization = _straight_bundles()[0]
    evaluator = MissionSignatureEvaluator(
        timeline=timeline,
        inputs_at=_signature_inputs_for_state(visualization, _profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )

    query = evaluator.query_at(time_s=5.0, direction_index=0, wavelength_index=1)
    evaluated = evaluator.evaluate_at(5.0)

    assert isinstance(query, SignatureTimelineQuery)
    assert query.time_s == pytest.approx(5.0)
    assert query.position_frame_id == "world"
    assert query.position_m == pytest.approx((50.0, 10.0, 500.0))
    assert query.direction == (1.0, 0.0, 0.0)
    assert query.wavelength_m == pytest.approx(2.0e-6)
    assert query.spectral_radiant_intensity_w_sr_m == pytest.approx(
        evaluated.spectral_radiant_intensity[0][1]
    )
    assert query.source_result_id == evaluated.metadata.result_id
    assert query.valid is True
    assert query.status.code is SampleStatusCode.OK
####


def test_mission_signature_value_query_evaluates_an_exact_direction_and_wavelength() -> None:
    timeline = _timeline()
    visualization = _straight_bundles()[0]
    inputs_at = _signature_inputs_for_state(visualization, _profile_for_state)
    evaluator = MissionSignatureEvaluator(
        timeline=timeline,
        inputs_at=inputs_at,
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )
    reference = MissionSignatureEvaluator(
        timeline=timeline,
        inputs_at=inputs_at,
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((0.0, 1.0, 0.0),),
            transverse_sample_count=5,
        ),
    ).query_at(time_s=5.0, direction_index=0, wavelength_index=1)

    query = evaluator.query_values_at(
        time_s=5.0,
        direction=(0.0, 1.0, 0.0),
        wavelength_m=2.0e-6,
    )

    assert query == reference
    assert query.time_s == pytest.approx(5.0)
    assert query.direction == (0.0, 1.0, 0.0)
    assert query.wavelength_m == pytest.approx(2.0e-6)
    assert query.valid is True
####


def test_mission_signature_value_query_rejects_off_grid_wavelength_without_interpolation() -> None:
    visualization = _straight_bundles()[0]
    evaluator = MissionSignatureEvaluator(
        timeline=_timeline(),
        inputs_at=_signature_inputs_for_state(visualization, _profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )

    with pytest.raises(SignatureTimelineSelectionError, match="not an exact sample"):
        evaluator.query_values_at(
            time_s=5.0,
            direction=(0.0, 1.0, 0.0),
            wavelength_m=2.5e-6,
        )
    ####
####


def test_mission_signature_evaluator_builds_exact_timeline_for_angular_views() -> None:
    timeline = _timeline()
    visualization = _straight_bundles()[0]
    evaluator = MissionSignatureEvaluator(
        timeline=timeline,
        inputs_at=_signature_inputs_for_state(visualization, _profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
            transverse_sample_count=5,
        ),
    )

    signature_timeline = evaluator.evaluate_timeline((0.0, 5.0, 10.0))
    heatmap = build_signature_angular_heatmap(
        signature_timeline,
        time_s=5.0,
        wavelength_index=1,
    )

    assert isinstance(signature_timeline, SignatureTimeline)
    assert signature_timeline.times_s == (0.0, 5.0, 10.0)
    assert signature_timeline.sample_at(5.0).result.metadata.snapshot.time_s == pytest.approx(5.0)
    assert heatmap.time_s == pytest.approx(5.0)
    assert heatmap.wavelength_m == pytest.approx(2.0e-6)
    assert heatmap.valid_direction_count == 2
####


def test_mission_signature_evaluator_rejects_empty_or_nonmonotonic_timeline() -> None:
    visualization = _straight_bundles()[0]
    evaluator = MissionSignatureEvaluator(
        timeline=_timeline(),
        inputs_at=_signature_inputs_for_state(visualization, _profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )

    with pytest.raises(ValueError, match="at least one mission time"):
        evaluator.evaluate_timeline(())
    ####
    with pytest.raises(ValueError, match="strictly increasing"):
        evaluator.evaluate_timeline((5.0, 0.0))
    ####
####


def test_mission_fpa_evaluator_composes_explicit_ray_detector_and_adc_at_time() -> None:
    policy = FpaDigitizationPolicy(
        electrons_per_count=1.0e10,
        bit_depth=12,
        policy_id="mission-adc",
    )
    evaluator = MissionFpaEvaluator(
        timeline=_timeline(),
        ray_transfer_at=_ray_transfer_for_state,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda state: 1.0 + state.time_s / 10.0,
        digitization_policy_at=lambda _state: policy,
    )

    initial = evaluator.sample_at(0.0)
    midpoint = evaluator.sample_at(5.0)

    assert initial.ray_transfer.metadata.snapshot.time_s == pytest.approx(0.0)
    assert midpoint.ray_transfer.metadata.snapshot.time_s == pytest.approx(5.0)
    assert midpoint.ray_transfer.metadata.snapshot.source_pose == midpoint.state.source_pose
    assert initial.source.snapshot_id == initial.ray_transfer.metadata.snapshot.snapshot_id
    assert midpoint.source.snapshot_id == midpoint.ray_transfer.metadata.snapshot.snapshot_id
    assert midpoint.image.exposure_s == pytest.approx(1.5)
    assert midpoint.image.expected_electrons[0][0] > initial.image.expected_electrons[0][0]
    assert midpoint.digitized_available
    assert midpoint.inputs.operator_ids == (
        "op.sensor.fpa-pixel-detector",
        "op.sensor.fpa-digitization",
    )
    projection = evaluator.project_at(5.0)
    assert projection.source == midpoint.source
    assert projection.display_layer.value == "expected_electrons"
    assert projection.selected_pixel.valid
####


def test_mission_ray_transfer_queries_exact_radiance_at_interpolated_state() -> None:
    evaluator = MissionRayTransferEvaluator(
        timeline=_timeline(),
        ray_transfer_at=_ray_transfer_for_state,
    )

    initial = evaluator.query_at(
        time_s=0.0,
        ray_index=0,
        wavelength_index=1,
    )
    midpoint = evaluator.query_at(
        time_s=5.0,
        ray_index=0,
        wavelength_index=1,
    )
    interpolated = evaluator.query_at(
        time_s=2.5,
        ray_index=0,
        wavelength_index=1,
    )

    assert initial.valid and midpoint.valid and interpolated.valid
    assert initial.spectral_radiance_W_m2_sr_m is not None
    assert midpoint.spectral_radiance_W_m2_sr_m == pytest.approx(
        initial.spectral_radiance_W_m2_sr_m
    )
    assert midpoint.time_s == pytest.approx(5.0)
    assert midpoint.source_position_m == pytest.approx((50.0, 10.0, 500.0))
    assert midpoint.source_position_frame_id == "world"
    assert midpoint.ray_origin_m == (-2.0, 0.0, 0.0)
    assert midpoint.ray_direction == (1.0, 0.0, 0.0)
    assert midpoint.wavelength_m == pytest.approx(2.0e-6)
    assert midpoint.request_digest_sha256 == initial.request_digest_sha256
    assert midpoint.snapshot_id
    assert midpoint.mission_state_digest_sha256 != initial.mission_state_digest_sha256
    assert interpolated.time_s == pytest.approx(2.5)
    assert interpolated.source_position_m == pytest.approx((25.0, 5.0, 250.0))

    timeline = evaluator.evaluate_timeline((0.0, 5.0, 10.0))
    assert isinstance(timeline, MissionRayTransferTimeline)
    assert timeline.times_s == (0.0, 5.0, 10.0)
    timeline_query = timeline.query_at(
        time_s=5.0,
        ray_index=0,
        wavelength_index=1,
    )
    assert timeline_query.time_s == midpoint.time_s
    assert timeline_query.spectral_radiance_W_m2_sr_m == pytest.approx(
        midpoint.spectral_radiance_W_m2_sr_m
    )
    with pytest.raises(MissionTimelineRangeError, match="exact ray-transfer timeline sample"):
        timeline.sample_at(2.5)
    ####
####


def test_mission_ray_transfer_evaluates_custom_request_at_interpolated_state() -> None:
    timeline = _timeline()
    request = SpectralRayTransferRequest(
        ray_frame_id="sensor",
        ray_origins_m=((-2.0, 0.25, 0.0),),
        ray_directions=((1.0, 0.0, 0.0),),
        ray_t_min_m=(0.0,),
        ray_t_max_m=(10.0,),
        wavelengths_m=(1.5e-6, 2.5e-6),
    )
    resolver_calls: list[tuple[MissionState, SpectralRayTransferRequest]] = []

    def ray_transfer_for_request(
        state: MissionState,
        exact_request: SpectralRayTransferRequest,
    ) -> ProviderSpectralRayTransferResult:
        resolver_calls.append((state, exact_request))
        definition = GrayRayTransferDefinition(
            frame_id="sensor",
            support=SectionedTubeSupport(
                frame_id="sensor",
                centers_m=((0.0, 0.0, 0.0), (2.0, 0.0, 0.0)),
                radii_m=(1.0, 1.0),
            ),
            wavelengths_m=exact_request.wavelengths_m,
            source_function_w_sr_m=tuple(
                2.0 + index for index, _ in enumerate(exact_request.wavelengths_m)
            ),
            absorption_coefficient_per_m=tuple(
                0.5 + index for index, _ in enumerate(exact_request.wavelengths_m)
            ),
        )
        session = GrayRayTransferProvider().create_session(definition=definition)
        try:
            snapshot = session.create_snapshot(
                time_s=state.time_s,
                source_pose=state.source_pose,
                dynamic_state=state.snapshot_dynamic_state(),
                ambient_state=state.snapshot_ambient_state(),
            )
            return snapshot.evaluate(SPECTRAL_RAY_TRANSFER_V1, exact_request)
        finally:
            session.close()
        ####
    ####

    evaluator = MissionRayTransferEvaluator(
        timeline=timeline,
        ray_transfer_at=_ray_transfer_for_state,
        ray_transfer_for_request_at=ray_transfer_for_request,
    )
    sample = evaluator.evaluate_request_at(time_s=2.5, request=request)
    query = sample.query_at(ray_index=0, wavelength_index=1)

    assert resolver_calls == [(timeline.sample_at(2.5), request)]
    assert sample.request == request
    assert sample.state.time_s == pytest.approx(2.5)
    assert sample.result.metadata.request_digest_sha256 == canonical_digest(request)
    assert sample.result.metadata.snapshot.time_s == pytest.approx(2.5)
    assert sample.result.metadata.snapshot.dynamic_state_digest_sha256 == canonical_digest(
        sample.state.snapshot_dynamic_state()
    )
    assert query.valid
    assert query.ray_origin_m == request.ray_origins_m[0]
    assert query.wavelength_m == pytest.approx(2.5e-6)
    assert query.spectral_radiance_W_m2_sr_m is not None
####


def test_mission_ray_transfer_explicit_request_requires_exact_grid_or_resolver() -> None:
    timeline = _timeline()
    state = timeline.sample_at(5.0)
    request, _ = _ray_transfer_for_state(state)
    evaluator = MissionRayTransferEvaluator(
        timeline=timeline,
        ray_transfer_at=_ray_transfer_for_state,
    )

    matching = evaluator.evaluate_request_at(time_s=5.0, request=request)
    assert matching.request == request
    assert matching.state == state

    different_request = request.model_copy(
        update={"quality_profile": "higher-resolution"}
    )
    with pytest.raises(ValueError, match="request-specific ray-transfer resolver"):
        evaluator.evaluate_request_at(time_s=5.0, request=different_request)
    ####

    bad_resolver = MissionRayTransferEvaluator(
        timeline=timeline,
        ray_transfer_at=_ray_transfer_for_state,
        ray_transfer_for_request_at=lambda requested_state, _request: (
            _ray_transfer_for_state(requested_state)[1]
        ),
    )
    with pytest.raises(ValueError, match="exact request"):
        bad_resolver.evaluate_request_at(time_s=5.0, request=different_request)
    ####
####


def test_mission_ray_transfer_rejects_stale_state_and_request_results() -> None:
    timeline = _timeline()
    stale_state_evaluator = MissionRayTransferEvaluator(
        timeline=timeline,
        ray_transfer_at=lambda _state: _ray_transfer_for_state(timeline.states[0]),
    )
    with pytest.raises(ValueError, match="time_s must exactly match"):
        stale_state_evaluator.sample_at(5.0)
    ####

    def mismatched_request(state: MissionState):
        request, result = _ray_transfer_for_state(state)
        return request.model_copy(update={"quality_profile": "different"}), result
    ####

    mismatched_evaluator = MissionRayTransferEvaluator(
        timeline=timeline,
        ray_transfer_at=mismatched_request,
    )
    with pytest.raises(ValueError, match="exact request"):
        mismatched_evaluator.sample_at(5.0)
    ####
####


def test_mission_ray_query_masks_failed_placeholders() -> None:
    state = _timeline().states[0]
    request, result = _ray_transfer_for_state(state)
    payload = result.model_dump(mode="python")
    wavelength_count = len(request.wavelengths_m)
    payload["source_spectral_radiance"] = [
        list(row) for row in payload["source_spectral_radiance"]
    ]
    payload["background_transmittance"] = [
        list(row) for row in payload["background_transmittance"]
    ]
    payload["validity_mask"] = [list(row) for row in payload["validity_mask"]]
    payload["ray_status"] = list(payload["ray_status"])
    payload["hit_mask"] = list(payload["hit_mask"])
    payload["source_spectral_radiance"][0] = [0.0] * wavelength_count
    payload["background_transmittance"][0] = [1.0] * wavelength_count
    payload["validity_mask"][0] = [False] * wavelength_count
    payload["ray_status"][0] = SampleStatus(
        code=SampleStatusCode.BACKEND_FAILURE,
        message="synthetic failed-ray fixture",
    )
    payload["hit_mask"][0] = False
    if payload["optical_depth"] is not None:
        payload["optical_depth"] = [list(row) for row in payload["optical_depth"]]
        payload["optical_depth"][0] = [0.0] * wavelength_count
    ####
    if payload["plume_intersection_t_m"] is not None:
        payload["plume_intersection_t_m"] = list(payload["plume_intersection_t_m"])
        payload["plume_intersection_t_m"][0] = None
    ####
    failed_result = ProviderSpectralRayTransferResult.model_validate(payload)

    query = MissionRayTransferSample(
        state=state,
        request=request,
        result=failed_result,
    ).query_at(0, 1)

    assert not query.valid
    assert query.spectral_radiance_W_m2_sr_m is None
    assert query.background_transmittance is None
    assert query.optical_depth is None
    assert not query.hit
    assert query.plume_intersection_t_m is None
    assert query.status.code is SampleStatusCode.BACKEND_FAILURE
####


def test_mission_fpa_evaluator_resolves_background_and_atmospheric_path_per_state() -> None:
    evaluator = MissionFpaEvaluator(
        timeline=_timeline(),
        ray_transfer_at=_ray_transfer_for_state,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 1.0,
        background_spectral_radiance_at=lambda state: (
            (1.0 + state.time_s, 2.0 + state.time_s, 3.0 + state.time_s),
            (1.0 + state.time_s, 2.0 + state.time_s, 3.0 + state.time_s),
        ),
        atmospheric_path_layers_at=lambda state: (
            AtmosphericPathLayer(
                source_function_w_sr_m=(50.0, 50.0, 50.0),
                absorption_coefficient_per_m=(0.5, 0.5, 0.5),
                length_m=1.0 + state.time_s / 10.0,
                layer_id=f"mission-fpa-path-{state.time_s:g}",
            ),
        ),
    )

    initial = evaluator.sample_at(0.0)
    midpoint = evaluator.sample_at(5.0)

    assert initial.background_spectral_radiance is not None
    assert midpoint.atmospheric_path_layers is not None
    assert midpoint.atmospheric_path_layers[0].layer_id == "mission-fpa-path-5"
    assert midpoint.image.source_semantics == (
        "source-after-explicit-atmospheric-path-plus-transmitted-background"
    )
    assert midpoint.image.atmospheric_path_layer_ids == ("mission-fpa-path-5",)
    assert midpoint.inputs.operator_ids == (
        "op.atmosphere.path-transfer",
        "op.sensor.fpa-pixel-detector",
    )
    assert midpoint.image.expected_electrons != initial.image.expected_electrons
####


def test_mission_fpa_evaluator_builds_exact_compatible_timeline() -> None:
    evaluator = MissionFpaEvaluator(
        timeline=_timeline(),
        ray_transfer_at=_ray_transfer_for_state,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda state: 1.0 + state.time_s / 10.0,
    )

    fpa_timeline = evaluator.evaluate_timeline((0.0, 5.0, 10.0))

    assert isinstance(fpa_timeline, MissionFpaTimeline)
    assert fpa_timeline.times_s == (0.0, 5.0, 10.0)
    assert fpa_timeline.sample_at(5.0).image.exposure_s == pytest.approx(1.5)
    assert fpa_timeline.sample_at(10.0).source.snapshot_id == (
        fpa_timeline.samples[-1].ray_transfer.metadata.snapshot.snapshot_id
    )
    assert fpa_timeline.project_at(5.0).selected_pixel.valid
    with pytest.raises(ValueError, match="exact FPA timeline sample"):
        fpa_timeline.sample_at(2.5)
    ####
####


def test_mission_fpa_sample_rejects_mixed_product_lineage() -> None:
    evaluator = MissionFpaEvaluator(
        timeline=_timeline(),
        ray_transfer_at=_ray_transfer_for_state,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 1.0,
    )
    first, second = evaluator.evaluate_timeline((0.0, 5.0)).samples
    with pytest.raises(ValueError, match="snapshot time_s"):
        replace(first, state=second.state)
    ####
    with pytest.raises(ValueError, match="source must match"):
        replace(first, source=second.source)
    ####
    with pytest.raises(ValueError, match="image must bind"):
        replace(first, image=second.image)
    ####
    with pytest.raises(ValueError, match="exposure"):
        replace(first, exposure_s=2.0)
    ####
    with pytest.raises(ValueError, match="visualization inputs"):
        replace(first, inputs=second.inputs)
    ####
    changed_image = replace(
        first.image,
        expected_electrons=tuple(
            tuple(value + 1.0 for value in row) for row in first.image.expected_electrons
        ),
    )
    with pytest.raises(ValueError, match="exact mission transfer and instrument inputs"):
        replace(first, image=changed_image, inputs=replace(first.inputs, image=changed_image))
    ####
####


def test_mission_fpa_evaluator_rejects_empty_or_nonmonotonic_timeline() -> None:
    evaluator = MissionFpaEvaluator(
        timeline=_timeline(),
        ray_transfer_at=_ray_transfer_for_state,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 1.0,
    )

    with pytest.raises(ValueError, match="at least one mission time"):
        evaluator.evaluate_timeline(())
    ####
    with pytest.raises(ValueError, match="strictly increasing"):
        evaluator.evaluate_timeline((5.0, 0.0))
    ####
####


def test_mission_fpa_timeline_rejects_changed_detector_measurement_space() -> None:
    changed_detector = DetectorResponse(
        wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
        quantum_efficiency=(0.4, 0.6, 0.7),
        optical_throughput=(0.8, 0.9, 1.0),
        response_id="changed-mission-detector",
    )
    evaluator = MissionFpaEvaluator(
        timeline=_timeline(),
        ray_transfer_at=_ray_transfer_for_state,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda state: (
            _detector_for_mission() if state.time_s == 0.0 else changed_detector
        ),
        exposure_s_at=lambda _state: 1.0,
    )

    with pytest.raises(ValueError, match="one detector response"):
        evaluator.evaluate_timeline((0.0, 5.0))
    ####
####


def test_mission_fpa_timeline_rejects_changed_digitization_policy() -> None:
    evaluator = MissionFpaEvaluator(
        timeline=_timeline(),
        ray_transfer_at=_ray_transfer_for_state,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 1.0,
        digitization_policy_at=lambda state: FpaDigitizationPolicy(
            electrons_per_count=1.0 if state.time_s == 0.0 else 2.0,
            bit_depth=8,
        ),
    )
    with pytest.raises(ValueError, match="one digitization policy"):
        evaluator.evaluate_timeline((0.0, 5.0))
    ####
####


def test_mission_fpa_evaluator_rejects_a_ray_snapshot_from_another_mission_time() -> None:
    evaluator = MissionFpaEvaluator(
        timeline=_timeline(),
        ray_transfer_at=lambda _state: _ray_transfer_for_state(_timeline().states[0]),
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 1.0,
    )

    with pytest.raises(ValueError, match="snapshot time_s"):
        evaluator.sample_at(5.0)
    ####
####


def test_mission_fpa_evaluator_rejects_a_ray_snapshot_from_another_dynamic_state() -> None:
    timeline = _timeline()

    def stale_dynamic_ray_transfer(
        state: MissionState,
    ) -> tuple[SpectralRayTransferRequest, ProviderSpectralRayTransferResult]:
        request, result = _ray_transfer_for_state(
            MissionState(
                time_s=state.time_s,
                source_pose=state.source_pose,
                geopotential_altitude_m=state.geopotential_altitude_m,
                throttle_fraction=timeline.states[0].throttle_fraction,
                remaining_propellant_mass_kg=state.remaining_propellant_mass_kg,
                operating_point_id=state.operating_point_id,
                dynamic_state=timeline.states[0].dynamic_state,
                ambient_state=state.ambient_state,
            )
        )
        return request, result
    ####

    evaluator = MissionFpaEvaluator(
        timeline=timeline,
        ray_transfer_at=stale_dynamic_ray_transfer,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 1.0,
    )

    with pytest.raises(ValueError, match="dynamic state"):
        evaluator.sample_at(5.0)
    ####
####


def test_mission_fpa_evaluator_rejects_a_ray_snapshot_from_another_ambient_state() -> None:
    timeline = _timeline()

    def stale_ambient_ray_transfer(
        state: MissionState,
    ) -> tuple[SpectralRayTransferRequest, ProviderSpectralRayTransferResult]:
        request, result = _ray_transfer_for_state(
            MissionState(
                time_s=state.time_s,
                source_pose=state.source_pose,
                geopotential_altitude_m=state.geopotential_altitude_m,
                throttle_fraction=state.throttle_fraction,
                remaining_propellant_mass_kg=state.remaining_propellant_mass_kg,
                operating_point_id=state.operating_point_id,
                dynamic_state=state.dynamic_state,
                continuous_state=state.continuous_state,
                ambient_state=timeline.states[1].ambient_state,
            )
        )
        return request, result
    ####

    evaluator = MissionFpaEvaluator(
        timeline=timeline,
        ray_transfer_at=stale_ambient_ray_transfer,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 1.0,
    )

    with pytest.raises(ValueError, match="ambient state"):
        evaluator.sample_at(5.0)
    ####
####


def test_all_five_lanes_emit_canonical_visual_products_at_mission_time() -> None:
    visualizations = tuple(
        standardize_model_visualization(result, lane=lane)
        for lane, result in (
            (ModelVisualizationLane.BASIC_SHOCK_CELL, _basic_result()),
            (ModelVisualizationLane.REDUCED_ORDER_SHOCK_TRAIN, _reduced_result()),
            (ModelVisualizationLane.STRAIGHT_INTEGRAL, _straight_result()),
            (ModelVisualizationLane.CURVED_INTEGRAL, _curved_result()),
            (ModelVisualizationLane.PLANAR_MOC, _synthetic_moc_visualization_result()),
        )
    )

    for visualization in visualizations:
        sample = _visual_evaluator(visualization).sample_at(5.0)

        assert sample.visual_product.metadata.capability.wire_id == "plume.visual.sectioned-tube@1"
        assert sample.visual_product.metadata.claims.time_model is TimeModel.PRESCRIBED_TRANSIENT
        assert sample.visual_product.metadata.snapshot.time_s == pytest.approx(5.0)
        assert sample.visual_product.metadata.snapshot.source_pose == sample.state.source_pose
        assert sample.visual_product.metadata.provenance.metadata["mission_timeline_schema"] == "plume.mission-timeline@1"
        assert sample.visual_product.metadata.provenance.metadata["model_lane"] == visualization.lane_id
    ####
####


def test_combined_mission_product_evaluator_preserves_visual_when_signature_is_blocked() -> None:
    straight_visualization = _straight_bundles()[0]
    curved_visualization = standardize_model_visualization(
        _curved_result(),
        lane=ModelVisualizationLane.CURVED_INTEGRAL,
    )
    straight_products = MissionProductEvaluator(
        visualization_evaluator=_visual_evaluator(straight_visualization),
        signature_inputs_at=_product_signature_inputs_for_state(_profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )
    curved_products = MissionProductEvaluator(
        visualization_evaluator=_visual_evaluator(curved_visualization),
        signature_inputs_at=_product_signature_inputs_for_state(_profile_for_state),
    )

    straight_sample = straight_products.sample_at(5.0)
    curved_sample = curved_products.sample_at(5.0)

    assert straight_sample.signature_available
    assert straight_sample.signature is not None
    assert straight_sample.optical_profile is not None
    assert straight_sample.signature.metadata.snapshot.time_s == pytest.approx(5.0)
    assert straight_sample.signature.metadata.claims.time_model is TimeModel.PRESCRIBED_TRANSIENT
    expected_signature_inputs = MissionSignatureInputs.for_state(
        straight_sample.state,
        visualization=straight_sample.visualization,
        optical_profile=straight_sample.optical_profile,
    )
    assert straight_sample.signature.metadata.provenance.metadata[
        "mission_signature_input_state_digest_sha256"
    ] == expected_signature_inputs.state_digest_sha256
    assert curved_sample.visual_product.metadata.claims.time_model is TimeModel.PRESCRIBED_TRANSIENT
    assert curved_sample.signature is not None
    assert curved_sample.signature.metadata.claims.radiation.value == "gray_approximate"
    assert curved_sample.signature.metadata.provenance.metadata["production_claim_allowed"] == "false"
    assert curved_sample.signature_assessment.readiness is ModelSignatureReadiness.READY
####


def test_combined_mission_product_evaluator_carries_explicit_atmospheric_path() -> None:
    visualization = _straight_bundles()[0]
    evaluator = MissionProductEvaluator(
        visualization_evaluator=_visual_evaluator(visualization),
        signature_inputs_at=_product_signature_inputs_for_state(
            _profile_for_state,
            atmospheric_path_layers_at=lambda state: (
                AtmosphericPathLayer(
                    source_function_w_sr_m=(0.5, 0.5, 0.5),
                    absorption_coefficient_per_m=(0.0, 0.0, 0.0),
                    length_m=1.0,
                    layer_id=f"combined-path-{state.time_s:g}",
                ),
            ),
        ),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )

    sample = evaluator.sample_at(5.0)

    assert sample.atmospheric_path_layers is not None
    assert sample.atmospheric_path_layers[0].layer_id == "combined-path-5"
    assert sample.signature is not None
    assert sample.signature.metadata.provenance.metadata["atmospheric_path_layer_count"] == "1"
####


def test_mission_signature_evaluator_accepts_section_varying_profile_resolver() -> None:
    visualization = _straight_bundles()[0]
    section_count = len(visualization.sectioned_tube.sections) - 1

    def sectioned_profile_for_state(_state: MissionState) -> SectionedGrayRadiationProfile:
        return SectionedGrayRadiationProfile(
            wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
            source_function_w_sr_m_by_section=tuple(
                (2.0 + index, 3.0 + index, 4.0 + index)
                for index in range(section_count)
            ),
            absorption_coefficient_per_m_by_section=tuple(
                (0.5, 1.0, 1.5)
                for _index in range(section_count)
            ),
            profile_id="mission-sectioned-gray",
        )
    ####

    evaluator = MissionSignatureEvaluator(
        timeline=_timeline(),
        inputs_at=_signature_inputs_for_state(visualization, sectioned_profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )

    sample = evaluator.sample_at(5.0)
    assert isinstance(sample.optical_profile, SectionedGrayRadiationProfile)
    assert sample.signature.metadata.provenance.metadata["optical_profile_mode"] == "piecewise-axial-section"
    assert sample.signature.metadata.claims.time_model is TimeModel.PRESCRIBED_TRANSIENT
####


def test_mission_signature_evaluator_accepts_explicit_lte_line_profile_resolver() -> None:
    visualization = _straight_bundles()[0]

    def line_profile_for_state(_state: MissionState) -> LineRadiationProfile:
        return LineRadiationProfile(
            wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
            lines=(
                SpectralLine.from_thermal_width(
                    center_wavelength_m=2.0e-6,
                    integrated_optical_depth_m=0.4,
                    temperature_K=1_200.0,
                    molecular_mass_kg=4.65e-26,
                    label="mission-line",
                ),
            ),
            source_temperature_K=1_200.0,
            path_length_m=1.0,
            profile_id="mission-lte-line",
        )
    ####

    evaluator = MissionSignatureEvaluator(
        timeline=_timeline(),
        inputs_at=_signature_inputs_for_state(visualization, line_profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )

    sample = evaluator.sample_at(5.0)

    assert isinstance(sample.optical_profile, LineRadiationProfile)
    assert sample.signature.metadata.claims.radiation.value == "spectral_engineering"
    assert sample.signature.metadata.provenance.metadata["optical_profile_mode"] == "lte-line-by-line-voigt"
    assert sample.signature.metadata.provenance.metadata["production_claim_allowed"] == "false"
    assert sample.signature.spectral_radiant_intensity[0][1] > 0.0
####


def test_direct_bridge_accepts_explicit_snapshot_state() -> None:
    source_pose = _pose((4.0, 5.0, 6.0))
    signature = evaluate_model_signature(
        _straight_bundles()[0],
        _profile(),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
        time_s=12.5,
        source_pose=source_pose,
        dynamic_state={"throttle_fraction": 0.8},
        ambient_state={"geopotential_altitude_m": 1_200.0},
        time_model=TimeModel.PRESCRIBED_TRANSIENT,
    )

    assert signature.metadata.snapshot.time_s == pytest.approx(12.5)
    assert signature.metadata.snapshot.source_pose == source_pose
    assert signature.metadata.claims.time_model is TimeModel.PRESCRIBED_TRANSIENT
    assert signature.metadata.provenance.metadata["signature_time_model"] == "prescribed_transient"
####


def test_timeline_rejects_partial_scalar_schedule() -> None:
    with pytest.raises(ValueError, match="throttle_fraction must be supplied"):
        MissionTimeline(
            (
                MissionState(time_s=0.0, source_pose=_pose((0.0, 0.0, 0.0)), throttle_fraction=1.0),
                MissionState(time_s=1.0, source_pose=_pose((0.0, 0.0, 1.0))),
            )
        )
    ####
####


def test_mission_interpolation_handles_large_finite_opposite_endpoints() -> None:
    lower = MissionState(
        time_s=-1.0e308, source_pose=_pose((-1.0e308, 0.0, 0.0)),
        geopotential_altitude_m=-1.0e308, dynamic_state={'value': -1.0e308},
    )
    upper = MissionState(
        time_s=1.0e308, source_pose=_pose((1.0e308, 0.0, 0.0)),
        geopotential_altitude_m=1.0e308, dynamic_state={'value': 1.0e308},
    )
    timeline = MissionTimeline((lower, upper), linear_dynamic_state_paths=('value',))
    midpoint = timeline.sample_at(0.0)
    assert midpoint.source_pose.translation_m == (0.0, 0.0, 0.0)
    assert midpoint.geopotential_altitude_m == 0.0
    assert midpoint.dynamic_state['value'] == 0.0
####


def test_mission_time_rejects_out_of_range_numeric_conversion() -> None:
    with pytest.raises(TypeError, match='time_s must be numeric'):
        MissionState(time_s=10 ** 1000, source_pose=_pose((0.0, 0.0, 0.0)))
    ####
    timeline = _timeline()
    with pytest.raises(TypeError, match='time_s must be numeric'):
        timeline.sample_at(10 ** 1000)
    ####
####


def test_mission_digest_excludes_internal_lookup_cache() -> None:
    timeline = _timeline()
    expected = canonical_digest({
        'states': timeline.states,
        'linear_dynamic_state_paths': timeline.linear_dynamic_state_paths,
        'linear_ambient_state_paths': timeline.linear_ambient_state_paths,
    })
    assert canonical_digest(timeline) == expected
    assert canonical_digest(_timeline()) == expected
####


def test_state_stepper_advances_and_binds_one_state_across_products() -> None:
    initial = _timeline().states[0]

    def transition(state: MissionState, duration_s: float) -> MissionState:
        x_m, y_m, z_m = state.source_pose.translation_m
        assert state.geopotential_altitude_m is not None
        assert state.throttle_fraction is not None
        assert state.remaining_propellant_mass_kg is not None
        return MissionState(
            time_s=state.time_s + duration_s,
            source_pose=_pose((x_m + 12.0 * duration_s, y_m, z_m + 100.0 * duration_s)),
            geopotential_altitude_m=state.geopotential_altitude_m + 100.0 * duration_s,
            throttle_fraction=max(0.0, state.throttle_fraction - 0.02 * duration_s),
            remaining_propellant_mass_kg=max(
                0.0,
                state.remaining_propellant_mass_kg - 1.5 * duration_s,
            ),
            operating_point_id="boost-step",
            dynamic_state={"engine_mode": "boost"},
            ambient_state={"atmosphere_model": "state-resolved"},
            continuous_state={
                "chamber_pressure_Pa": state.continuous_state["chamber_pressure_Pa"]
                * (1.0 - 0.01 * duration_s),
                "oxidizer_mass_fraction": state.continuous_state[
                    "oxidizer_mass_fraction"
                ],
            },
        )
    ####

    stepper = MissionStateStepper(
        stepper_id="test-booster-state-transition",
        stepper_version="1",
        transition=transition,
    )
    initial_cursor = stepper.start(initial)
    first_cursor = initial_cursor.advance_by(2.0)
    final_cursor = first_cursor.advance_to(5.0)
    timeline = stepper.evolve(initial, (2.0, 3.0))

    assert initial.time_s == 0.0
    assert initial.evolution_provenance == {}
    assert initial_cursor.state.time_s == 0.0
    assert first_cursor.state.time_s == 2.0
    assert final_cursor.state.time_s == 5.0
    assert final_cursor.step_index == 2
    assert final_cursor.state.geopotential_altitude_m == pytest.approx(500.0)
    assert final_cursor.state.remaining_propellant_mass_kg == pytest.approx(92.5)
    assert final_cursor.state.fingerprint_sha256 == timeline.states[-1].fingerprint_sha256
    assert (
        final_cursor.state.evolution_provenance[
            "parent_state_fingerprint_sha256"
        ]
        == first_cursor.state.fingerprint_sha256
    )
    assert timeline.sample_at(3.5).evolution_provenance["kind"] == (
        "prescribed-interpolation"
    )

    visualization = _straight_bundles()[0]
    visual_evaluator = MissionVisualizationEvaluator(
        timeline=timeline,
        visualization_at=lambda _state: visualization,
        request=VisualSectionedTubeRequest(
            output_frame_id=visualization.frame_id,
            sampling=VisualSampling(maximum_section_count=8),
        ),
    )
    products = MissionProductEvaluator(
        visualization_evaluator=visual_evaluator,
        signature_inputs_at=_product_signature_inputs_for_state(_profile_for_state),
        sampling=ModelSignatureSampling(
            source_to_observer_directions=((1.0, 0.0, 0.0),),
            transverse_sample_count=5,
        ),
    )
    fpa = MissionFpaEvaluator(
        timeline=timeline,
        ray_transfer_at=_ray_transfer_for_state,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 0.5,
    )

    product_sample = products.sample_at(3.5)
    fpa_sample = fpa.sample_at(3.5)
    assert product_sample.optical_profile is not None
    state_digest = canonical_digest(product_sample.state.snapshot_dynamic_state())
    signature_dynamic_digest = canonical_digest(
        {
            "flow_model_lane": visualization.lane_id,
            "flow_model_id": visualization.model_id,
            "optical_profile_id": product_sample.optical_profile.profile_id,
            "caller_dynamic_state": product_sample.state.snapshot_dynamic_state(),
        }
    )

    assert product_sample.signature is not None
    assert product_sample.state == fpa_sample.state
    assert product_sample.state.evolution_provenance["kind"] == (
        "prescribed-interpolation"
    )
    assert product_sample.state.evolution_provenance[
        "lower_state_fingerprint_sha256"
    ] == timeline.states[1].fingerprint_sha256
    assert product_sample.state.evolution_provenance[
        "upper_state_fingerprint_sha256"
    ] == timeline.states[2].fingerprint_sha256
    assert product_sample.visual_product.metadata.snapshot.dynamic_state_digest_sha256 == state_digest
    assert (
        product_sample.signature.metadata.snapshot.dynamic_state_digest_sha256
        == signature_dynamic_digest
    )
    assert fpa_sample.ray_transfer.metadata.snapshot.dynamic_state_digest_sha256 == state_digest
    assert fpa_sample.ray_transfer.metadata.snapshot.time_s == 3.5
    assert fpa_sample.ray_transfer.metadata.snapshot.source_pose == product_sample.state.source_pose
####



def test_state_stepper_rejects_wrong_time_and_frame_without_advancing_cursor() -> None:
    initial = _timeline().states[0]

    def wrong_time(state: MissionState, duration_s: float) -> MissionState:
        return replace(state, time_s=state.time_s + duration_s + 1.0)
    ####

    stepper = MissionStateStepper(
        stepper_id="invalid-stepper",
        stepper_version="1",
        transition=wrong_time,
    )
    cursor = stepper.start(initial)
    with pytest.raises(ValueError, match="time_s must equal"):
        cursor.advance_by(1.0)
    ####
    assert cursor.state.time_s == 0.0

    def changed_frame(state: MissionState, duration_s: float) -> MissionState:
        return replace(
            state,
            time_s=state.time_s + duration_s,
            source_pose=Pose(
                frame_id="other-frame",
                translation_m=state.source_pose.translation_m,
                rotation_xyzw=state.source_pose.rotation_xyzw,
            ),
        )
    ####

    frame_stepper = MissionStateStepper(
        stepper_id="invalid-frame-stepper",
        stepper_version="1",
        transition=changed_frame,
    )
    with pytest.raises(ValueError, match="preserve the source-pose frame"):
        frame_stepper.start(initial).advance_by(1.0)
    ####
####



def test_mission_state_nested_context_is_detached_and_read_only() -> None:
    declared = {"engine": {"mode": "boost", "history": [1, 2]}}
    state = MissionState(
        time_s=0.0,
        source_pose=_pose((0.0, 0.0, 0.0)),
        dynamic_state=declared,
    )
    declared["engine"]["history"].append(3)

    assert state.dynamic_state["engine"]["history"] == (1, 2)
    assert state.snapshot_dynamic_state()["declared_dynamic_state"] == {
        "engine": {"mode": "boost", "history": [1, 2]}
    }
    with pytest.raises(AttributeError, match="append"):
        state.dynamic_state["engine"]["history"].append(4)
    ####
    with pytest.raises(TypeError):
        state.dynamic_state["engine"]["mode"] = "shutdown"
    ####
####



def test_timeline_requires_matching_continuous_state_schema() -> None:
    with pytest.raises(ValueError, match="continuous_state keys must match"):
        MissionTimeline(
            (
                MissionState(
                    time_s=0.0,
                    source_pose=_pose((0.0, 0.0, 0.0)),
                    continuous_state={"oxidizer_mass_fraction": 0.7},
                ),
                MissionState(
                    time_s=1.0,
                    source_pose=_pose((0.0, 0.0, 1.0)),
                    continuous_state={"fuel_mass_fraction": 0.3},
                ),
            )
        )
    ####
####



def test_mission_ray_radiance_query_binds_exact_time_position_ray_and_wavelength() -> None:
    def changing_source(
        state: MissionState,
    ) -> tuple[SpectralRayTransferRequest, ProviderSpectralRayTransferResult]:
        request, result = _ray_transfer_for_state(state)
        throttle = state.throttle_fraction or 0.0
        payload = result.model_dump(mode="python")
        payload["source_spectral_radiance"] = tuple(
            tuple(value * throttle for value in row)
            for row in result.source_spectral_radiance
        )
        return request, ProviderSpectralRayTransferResult.model_validate(payload)
    ####

    evaluator = MissionRayTransferEvaluator(
        timeline=_timeline(),
        ray_transfer_at=changing_source,
    )
    initial = evaluator.query_at(time_s=0.0, ray_index=0, wavelength_index=1)
    midpoint = evaluator.query_at(time_s=5.0, ray_index=0, wavelength_index=1)
    final = evaluator.query_at(time_s=10.0, ray_index=0, wavelength_index=1)

    assert isinstance(midpoint, MissionRayRadianceQuery)
    assert midpoint.time_s == pytest.approx(5.0)
    assert midpoint.capability_id == "plume.optical.spectral-ray-transfer@1"
    assert midpoint.source_position_frame_id == "world"
    assert midpoint.source_position_m == pytest.approx((50.0, 10.0, 500.0))
    assert midpoint.source_altitude_m == pytest.approx(500.0)
    assert midpoint.ray_frame_id == "sensor"
    assert midpoint.ray_origin_m == (-2.0, 0.0, 0.0)
    assert midpoint.ray_direction == (1.0, 0.0, 0.0)
    assert midpoint.wavelength_m == pytest.approx(2.0e-6)
    assert midpoint.spectral_radiance_W_m2_sr_m is not None
    assert midpoint.absolute_standard_uncertainty_W_m2_sr_m is None
    assert initial.spectral_radiance_W_m2_sr_m > midpoint.spectral_radiance_W_m2_sr_m
    assert midpoint.spectral_radiance_W_m2_sr_m > final.spectral_radiance_W_m2_sr_m
    assert midpoint.valid and midpoint.hit
    assert midpoint.plume_intersection_t_m is not None
    assert midpoint.status.code is SampleStatusCode.OK
    assert midpoint.state_fingerprint_sha256 == _timeline().sample_at(5.0).fingerprint_sha256
    assert midpoint.snapshot_id
    assert midpoint.request_digest_sha256
    miss_state = _timeline().sample_at(5.0)
    original_request, original_result = _ray_transfer_for_state(miss_state)
    miss_request = SpectralRayTransferRequest.model_validate(
        {
            **original_request.model_dump(mode="python"),
            "ray_origins_m": (original_request.ray_origins_m[0], (4.0, 3.0, 0.0)),
        }
    )
    miss_payload = original_result.model_dump(mode="python")
    miss_metadata = dict(miss_payload["metadata"])
    miss_metadata["request_digest_sha256"] = canonical_digest(miss_request)
    miss_payload["metadata"] = miss_metadata
    miss_payload["source_spectral_radiance"] = (
        original_result.source_spectral_radiance[0],
        tuple(0.0 for _ in miss_request.wavelengths_m),
    )
    miss_payload["background_transmittance"] = (
        original_result.background_transmittance[0],
        tuple(1.0 for _ in miss_request.wavelengths_m),
    )
    miss_payload["hit_mask"] = (original_result.hit_mask[0], False)
    if original_result.optical_depth is not None:
        miss_payload["optical_depth"] = (
            original_result.optical_depth[0],
            tuple(0.0 for _ in miss_request.wavelengths_m),
        )
    ####
    if original_result.plume_intersection_t_m is not None:
        miss_payload["plume_intersection_t_m"] = (
            original_result.plume_intersection_t_m[0],
            None,
        )
    ####
    miss_result = ProviderSpectralRayTransferResult.model_validate(miss_payload)
    miss_evaluator = MissionRayTransferEvaluator(
        timeline=MissionTimeline((miss_state,)),
        ray_transfer_at=lambda _state: (miss_request, miss_result),
    )

    miss = miss_evaluator.query_at(time_s=5.0, ray_index=1, wavelength_index=1)
    assert miss.valid and not miss.hit
    assert miss.spectral_radiance_W_m2_sr_m == 0.0
####



def test_mission_ray_query_preserves_exact_provider_uncertainty() -> None:
    state = _timeline().sample_at(5.0)
    request, result = _ray_transfer_for_state(state)
    payload = result.model_dump(mode="python")
    payload["absolute_standard_uncertainty"] = (
        (0.1, 0.2, 0.3),
        (0.4, 0.5, 0.6),
    )
    result_with_uncertainty = ProviderSpectralRayTransferResult.model_validate(
        payload
    )
    sample = MissionRayTransferSample(
        state=state,
        request=request,
        result=result_with_uncertainty,
    )

    query = sample.query_at(ray_index=0, wavelength_index=1)

    assert query.valid
    assert query.spectral_radiance_W_m2_sr_m is not None
    assert query.absolute_standard_uncertainty_W_m2_sr_m == pytest.approx(0.2)
####



def test_mission_ray_radiance_query_returns_none_for_invalid_placeholder() -> None:
    state = _timeline().states[0]
    request, result = _ray_transfer_for_state(state)
    payload = result.model_dump(mode="python")
    wavelength_count = len(request.wavelengths_m)
    payload["ray_status"] = (
        SampleStatus(code=SampleStatusCode.BACKEND_FAILURE, message="ray solve failed"),
        *result.ray_status[1:],
    )
    payload["hit_mask"] = (False, *result.hit_mask[1:])
    payload["validity_mask"] = (
        tuple(False for _ in range(wavelength_count)),
        *result.validity_mask[1:],
    )
    payload["absolute_standard_uncertainty"] = (
        tuple(None for _ in range(wavelength_count)),
        *((None,) * wavelength_count for _ in result.validity_mask[1:]),
    )
    payload["source_spectral_radiance"] = (
        tuple(0.0 for _ in range(wavelength_count)),
        *result.source_spectral_radiance[1:],
    )
    payload["background_transmittance"] = (
        tuple(1.0 for _ in range(wavelength_count)),
        *result.background_transmittance[1:],
    )
    if result.optical_depth is not None:
        payload["optical_depth"] = (
            tuple(0.0 for _ in range(wavelength_count)),
            *result.optical_depth[1:],
        )
    ####
    if result.plume_intersection_t_m is not None:
        payload["plume_intersection_t_m"] = (None, *result.plume_intersection_t_m[1:])
    ####
    failed_result = ProviderSpectralRayTransferResult.model_validate(payload)
    sample = MissionRayTransferSample(state=state, request=request, result=failed_result)

    query = sample.query_at(ray_index=0, wavelength_index=1)

    assert not query.valid
    assert query.spectral_radiance_W_m2_sr_m is None
    assert query.absolute_standard_uncertainty_W_m2_sr_m is None
    assert query.background_transmittance is None
    assert query.status.code is SampleStatusCode.BACKEND_FAILURE
    assert not query.hit
####



def test_mission_ray_transfer_evaluator_rejects_bad_indices_and_snapshot_lineage() -> None:
    evaluator = MissionRayTransferEvaluator(
        timeline=_timeline(),
        ray_transfer_at=_ray_transfer_for_state,
    )
    with pytest.raises(IndexError, match="ray_index"):
        evaluator.query_at(time_s=5.0, ray_index=2, wavelength_index=0)
    ####
    with pytest.raises(TypeError, match="wavelength_index"):
        evaluator.query_at(time_s=5.0, ray_index=0, wavelength_index=True)
    ####

    state = _timeline().states[0]
    request, result = _ray_transfer_for_state(state)
    wrong_snapshot = result.model_copy(
        update={
            "metadata": result.metadata.model_copy(
                update={
                    "snapshot": result.metadata.snapshot.model_copy(
                        update={"time_s": 1.0}
                    )
                }
            )
        }
    )
    with pytest.raises(ValueError, match="snapshot time_s"):
        MissionRayTransferSample(state=state, request=request, result=wrong_snapshot)
    ####
####



def test_mission_fpa_evaluator_integrates_a_changing_source_over_exposure() -> None:
    policy = FpaDigitizationPolicy(
        electrons_per_count=1.0e10,
        bit_depth=12,
        policy_id="mission-exposure-adc",
    )

    def throttled_ray_transfer(
        state: MissionState,
    ) -> tuple[SpectralRayTransferRequest, ProviderSpectralRayTransferResult]:
        request, result = _ray_transfer_for_state(state)
        throttle = state.throttle_fraction or 0.0
        return request, result.model_copy(
            update={
                "source_spectral_radiance": tuple(
                    tuple(value * throttle for value in row)
                    for row in result.source_spectral_radiance
                )
            }
        )
    ####

    evaluator = MissionFpaEvaluator(
        timeline=_timeline(),
        ray_transfer_at=throttled_ray_transfer,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 1.0,
        digitization_policy_at=lambda _state: policy,
    )

    exposure = evaluator.integrate_exposure((0.0, 5.0, 10.0))
    request, initial_ray = _ray_transfer_for_state(_timeline().states[0])
    expected_static = integrate_spectral_ray_result_to_fpa(
        request,
        initial_ray,
        geometry=_fpa_geometry(request),
        detector=_detector_for_mission(),
        exposure_s=7.5,
    )

    assert isinstance(exposure, MissionFpaExposure)
    assert exposure.sample_times_s == (0.0, 5.0, 10.0)
    assert exposure.exposure_s == pytest.approx(10.0)
    assert tuple(sample.image.exposure_s for sample in exposure.samples) == (1.0, 1.0, 1.0)
    assert exposure.image.expected_electrons[0] == pytest.approx(
        expected_static.expected_electrons[0]
    )
    assert exposure.image.dark_electrons[0] == pytest.approx(
        expected_static.dark_electrons[0]
    )
    assert exposure.digitized_available
    assert exposure.inputs.operator_ids == (
        "op.sensor.fpa-pixel-detector",
        "op.sensor.fpa-temporal-exposure-integral",
        "op.sensor.fpa-digitization",
    )
    assert exposure.source.source_provenance["quadrature_rule"] == "composite-trapezoidal"
    assert exposure.image.source_binding == exposure.source.ray_source_binding
    detector_frame = exposure.to_detector_frame_result()
    assert detector_frame.source_times_s == exposure.sample_times_s
    assert detector_frame.temporal_integration_operator_id == (
        "op.sensor.fpa-temporal-exposure-integral"
    )
    assert exposure.digitized is not None
    assert detector_frame.digitized_counts == exposure.digitized.counts
    assert exposure.project().source == exposure.source
####



def test_mission_fpa_evaluator_rejects_same_shape_request_axis_mismatch() -> None:
    def mismatched_ray_transfer(
        state: MissionState,
    ) -> tuple[SpectralRayTransferRequest, ProviderSpectralRayTransferResult]:
        request, result = _ray_transfer_for_state(state)
        return request.model_copy(
            update={
                "wavelengths_m": (1.1e-6, 2.1e-6, 3.1e-6),
            }
        ), result
    ####

    evaluator = MissionFpaEvaluator(
        timeline=_timeline(),
        ray_transfer_at=mismatched_ray_transfer,
        geometry_at=lambda _state, request: _fpa_geometry(request),
        detector_at=lambda _state: _detector_for_mission(),
        exposure_s_at=lambda _state: 1.0,
    )

    with pytest.raises(ValueError, match="must match its exact request"):
        evaluator.sample_at(0.0)
    ####
####



def test_mission_visualization_evaluator_builds_exact_playback_timeline() -> None:
    visualization = standardize_model_visualization(
        _straight_result(),
        lane=ModelVisualizationLane.STRAIGHT_INTEGRAL,
    )
    evaluator = _visual_evaluator(visualization)

    timeline = evaluator.evaluate_timeline((0.0, 5.0, 10.0))

    assert isinstance(timeline, MissionVisualizationTimeline)
    assert timeline.times_s == (0.0, 5.0, 10.0)
    assert timeline.lane_id == visualization.lane_id
    assert timeline.output_frame_id == visualization.frame_id
    assert timeline.source_positions_m == (
        (0.0, 0.0, 0.0),
        (50.0, 10.0, 500.0),
        (100.0, 20.0, 1_000.0),
    )
    assert timeline.visual_products[1].metadata.snapshot.time_s == pytest.approx(5.0)
    assert timeline.sample_at(5.0).state.throttle_fraction == pytest.approx(0.75)
    with pytest.raises(MissionTimelineRangeError, match="exact Visualization timeline sample"):
        timeline.sample_at(2.5)
    ####
    with pytest.raises(ValueError, match="strictly increasing"):
        evaluator.evaluate_timeline((5.0, 0.0))
    ####
####



def test_mission_visualization_timeline_rejects_mixed_model_lanes() -> None:
    basic = standardize_model_visualization(
        _basic_result(),
        lane=ModelVisualizationLane.BASIC_SHOCK_CELL,
    )
    straight = standardize_model_visualization(
        _straight_result(),
        lane=ModelVisualizationLane.STRAIGHT_INTEGRAL,
    )

    first = _visual_evaluator(basic).sample_at(0.0)
    second = _visual_evaluator(straight).sample_at(5.0)

    with pytest.raises(ValueError, match="one model visualization lane"):
        MissionVisualizationTimeline((first, second))
    ####
####



def test_interactive_model_visualization_timeline_gallery_keeps_exact_samples(
    tmp_path,
) -> None:
    os.environ["MPLCONFIGDIR"] = str(tmp_path / "mplconfig")
    import matplotlib

    matplotlib.use("Agg")
    visualization = standardize_model_visualization(
        _straight_result(),
        lane=ModelVisualizationLane.STRAIGHT_INTEGRAL,
    )
    cropped_spec = ModelVisualizationGallerySpec.for_bundle(
        visualization,
        spatial_bounds_m=((-1.0, 1.0), (-10.0, 10.0), (-10.0, 10.0)),
    )
    with pytest.raises(ValueError, match="must enclose all bundle geometry"):
        cropped_spec.validate_for_bundle(visualization)
    ####
    expanded_visualization = replace(
        visualization,
        sectioned_tube=replace(
            visualization.sectioned_tube,
            sections=tuple(
                section.model_copy(
                    update={
                        "radius_major_m": 1.5 * section.radius_major_m,
                        "radius_minor_m": 1.5 * section.radius_minor_m,
                    }
                )
                for section in visualization.sectioned_tube.sections
            ),
        ),
    )
    base_evaluator = _visual_evaluator(visualization)
    evaluator = replace(
        base_evaluator,
        visualization_at=lambda state: (
            expanded_visualization if state.time_s == 10.0 else visualization
        ),
    )
    timeline = evaluator.evaluate_timeline((0.0, 10.0))
    output = tmp_path / "visualization-timeline"

    page_path = write_interactive_model_visualization_timeline_gallery(
        timeline,
        output,
    )

    payload = json.loads(
        (output / "mission_visualization_timeline_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    page = page_path.read_text(encoding="utf-8")
    assert payload["schema"] == MODEL_VISUALIZATION_TIMELINE_GALLERY_SCHEMA
    assert payload["model_lane_id"] == visualization.lane_id
    assert payload["times_s"] == [0.0, 10.0]
    assert payload["source_positions_m"] == [
        [0.0, 0.0, 0.0],
        [100.0, 20.0, 1_000.0],
    ]
    assert payload["samples"][1]["geopotential_altitude_m"] == 1_000.0
    assert payload["samples"][1]["throttle_fraction"] == 0.5
    assert payload["trajectory_geometry_metrics"]["x_axis_id"] == (
        "geopotential_altitude_m"
    )
    assert payload["trajectory_geometry_metrics"]["x_axis_label"] == (
        "Geopotential altitude [m]"
    )
    assert payload["trajectory_geometry_metrics"]["interpolation"] == "none"
    assert payload["trajectory_geometry_metrics"]["series"] == [
        {
            "metric_id": "sectioned_tube_arc_extent_m",
            "label": "Retained sectioned-tube arc-length extent",
            "unit": "m",
        },
        {
            "metric_id": "maximum_section_semiaxis_m",
            "label": "Maximum retained section semiaxis",
            "unit": "m",
        },
    ]
    for index, timeline_sample in enumerate(timeline.samples):
        sections = timeline_sample.visualization.sectioned_tube.sections
        expected_extent_m = max(section.arc_length_m for section in sections) - min(
            section.arc_length_m for section in sections
        )
        expected_max_semiaxis_m = max(
            max(section.radius_major_m, section.radius_minor_m)
            for section in sections
        )
        assert payload["samples"][index]["sectioned_tube_arc_extent_m"] == pytest.approx(
            expected_extent_m
        )
        assert payload["samples"][index]["maximum_section_semiaxis_m"] == pytest.approx(
            expected_max_semiaxis_m
        )
    ####
    assert payload["samples"][1]["maximum_section_semiaxis_m"] == pytest.approx(
        1.5 * payload["samples"][0]["maximum_section_semiaxis_m"]
    )
    fallback_schedule = MissionTimeline(
        tuple(replace(state, geopotential_altitude_m=None) for state in evaluator.timeline.states)
    )
    fallback_timeline = replace(evaluator, timeline=fallback_schedule).evaluate_timeline((0.0, 10.0))
    assert _timeline_geometry_x_axis_id(fallback_timeline) == "time_s"
    assert payload["samples"][0]["snapshot_id"] != payload["samples"][1]["snapshot_id"]
    assert payload["samples"][0]["bundle_digest_sha256"] != payload["samples"][1]["bundle_digest_sha256"]
    assert all(
        axis_bounds[0] < axis_bounds[1]
        for axis_bounds in payload["shared_spatial_bounds_m"]
    )
    expected_view_ids = {
        "model.overview",
        "model.projections",
        "model.channels",
        "model.fields",
        "model.axial-slices",
        "model.regions",
        "model.field-uncertainty",
        "model.diagnostics-and-claims",
    }
    for sample in payload["samples"]:
        gallery = json.loads(
            (output / sample["gallery_manifest_path"]).read_text(encoding="utf-8")
        )
        assert gallery["spec"]["spatial_bounds_m"] == payload["shared_spatial_bounds_m"]
        declared_images = {
            artifact["view_id"]
            for artifact in gallery["artifacts"]
            if artifact["mime_type"].startswith("image/")
        }
        assert declared_images == expected_view_ids
        assert {view["view_id"] for view in sample["views"]} == declared_images
        assert all(
            (output / view["path"]).is_file()
            for view in sample["views"]
        )
    ####
    assert 'type="range"' in page
    assert 'step="1"' in page
    assert "selection_is_limited_to_exact_evaluated_mission_samples" in page
    assert "Retained plume display geometry by mission sample" in page
    assert "no interpolation" in page
    assert "not validated physical plume boundaries" in page
    assert "data-mission-sample-index" in page
    assert "maximum_section_semiaxis_m:item.maximum_section_semiaxis_m" in page
    assert "does not apply the source pose a second time" in page
    assert "innerHTML" not in page
####
