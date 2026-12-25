from __future__ import annotations

from dataclasses import dataclass, replace

import pytest

from exhaust_plume.api.v1 import Pose
from exhaust_plume.products.mission_propagation import (
    MissionAtmosphereSample,
    MissionControlPoint,
    MissionControlSchedule,
    PdasMissionAtmosphereProfile,
    PressureCorrectedRocketEngine,
    VerticalMissionPropagator,
)
from exhaust_plume.products.mission_timeline import MissionState


@dataclass(frozen=True, slots=True)
class _TestAtmosphere:
    profile_id: str = "test-atmosphere"
    version: str = "1"
    pressure_Pa: float = 0.0
    density_kg_m3: float = 0.0
    pressure_gradient_Pa_per_m: float = 0.0

    def sample(self, altitude_m: float) -> MissionAtmosphereSample:
        return MissionAtmosphereSample(
            pressure_Pa=self.pressure_Pa + self.pressure_gradient_Pa_per_m * altitude_m,
            temperature_K=280.0,
            density_kg_m3=self.density_kg_m3,
        )
    ####
####


def _initial_state(
    *,
    time_s: float = 0.0,
    altitude_m: float = 100.0,
    propellant_kg: float = 10.0,
) -> MissionState:
    return MissionState(
        time_s=time_s,
        source_pose=Pose(
            frame_id="local-world",
            translation_m=(2.0, 3.0, altitude_m),
            rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
        ),
        geopotential_altitude_m=altitude_m,
        remaining_propellant_mass_kg=propellant_kg,
        ambient_state={"scenario": "test"},
    )
####


def _propagator(
    *,
    atmosphere: _TestAtmosphere | None = None,
    controls: MissionControlSchedule | None = None,
    maximum_step_s: float = 0.1,
    vacuum_thrust_N: float = 1000.0,
    mass_flow_kg_s: float = 2.0,
    exit_area_m2: float = 0.0,
    dry_mass_kg: float = 100.0,
) -> VerticalMissionPropagator:
    return VerticalMissionPropagator(
        engine=PressureCorrectedRocketEngine(
            engine_id="test-engine",
            version="1",
            vacuum_thrust_N=vacuum_thrust_N,
            mass_flow_kg_s=mass_flow_kg_s,
            exit_area_m2=exit_area_m2,
        ),
        controls=controls
        or MissionControlSchedule((
            MissionControlPoint(0.0, 0.5, "boost"),
            MissionControlPoint(3.0, 0.5, "boost"),
        )),
        atmosphere=atmosphere or _TestAtmosphere(),
        dry_mass_kg=dry_mass_kg,
        maximum_step_s=maximum_step_s,
    )
####


def test_vertical_mission_propagator_advances_position_burn_and_ambient() -> None:
    propagator = _propagator(maximum_step_s=0.2)
    result = propagator.propagate(
        _initial_state(),
        (0.0, 1.0, 2.0),
        initial_vertical_velocity_m_s=20.0,
    )

    initial, middle, final = result.states
    assert result.integration_substep_count == 10
    assert initial.time_s == 0.0
    assert middle.time_s == 1.0
    assert final.time_s == 2.0
    assert middle.remaining_propellant_mass_kg == pytest.approx(9.0, abs=1.0e-12)
    assert final.remaining_propellant_mass_kg == pytest.approx(8.0, abs=1.0e-12)
    assert middle.geopotential_altitude_m > initial.geopotential_altitude_m
    assert final.source_pose.translation_m[2] == pytest.approx(
        final.geopotential_altitude_m
    )
    assert final.throttle_fraction == pytest.approx(0.5)
    assert final.operating_point_id == "boost"
    assert final.ambient_state["pressure_Pa"] == 0.0
    propagation = final.dynamic_state["mission_propagation"]
    assert propagation["vehicle_mass_kg"] == pytest.approx(108.0)
    assert propagation["engine_thrust_N"] == pytest.approx(500.0)
    assert propagation["physical_validation_verified"] is False
    assert result.timeline.states == result.states
    assert result.physical_validation_verified is False
    assert result.production_claim_allowed is False
    report = result.as_report()
    assert report["status"] == "unvalidated-engineering-propagation"
    assert report["physical_validation_verified"] is False
    assert report["production_claim_allowed"] is False
####


def test_pressure_correction_and_burnout_are_recorded_without_negative_fuel() -> None:
    atmosphere = _TestAtmosphere(pressure_Pa=100_000.0)
    controls = MissionControlSchedule((
        MissionControlPoint(0.0, 1.0, "full-thrust"),
        MissionControlPoint(1.0, 1.0, "full-thrust"),
    ))
    propagator = _propagator(
        atmosphere=atmosphere,
        controls=controls,
        maximum_step_s=0.05,
        vacuum_thrust_N=2000.0,
        mass_flow_kg_s=1.0,
        exit_area_m2=0.01,
    )
    result = propagator.propagate(
        _initial_state(propellant_kg=10.0),
        (0.0, 0.5, 1.0),
    )

    at_half = result.states[1]
    assert at_half.dynamic_state["mission_propagation"]["engine_thrust_N"] == pytest.approx(1000.0)

    burnout = propagator.propagate(
        _initial_state(propellant_kg=0.1),
        (0.0, 0.5, 1.0),
    )
    burnout_event = burnout.states[1]
    assert burnout_event.time_s == pytest.approx(0.1, abs=1.0e-13)
    assert burnout.timeline.sample_at(0.1) == burnout_event
    final = burnout.states[-1]
    assert final.remaining_propellant_mass_kg == 0.0
    assert final.dynamic_state["mission_propagation"]["vehicle_mass_kg"] == pytest.approx(100.0)
    assert final.dynamic_state["mission_propagation"]["effective_throttle_fraction"] == 0.0
    assert final.dynamic_state["mission_propagation"]["engine_thrust_N"] == 0.0
    assert final.dynamic_state["mission_propagation"]["engine_mass_flow_kg_s"] == 0.0
    assert burnout.timeline.sample_at(0.2).remaining_propellant_mass_kg == 0.0
####


def test_control_knots_are_retained_and_interpolated_timeline_state_is_bound() -> None:
    controls = MissionControlSchedule((
        MissionControlPoint(0.0, 0.0, "ramp"),
        MissionControlPoint(1.0, 1.0, "full"),
        MissionControlPoint(2.0, 0.0, "coast"),
    ))
    propagator = _propagator(
        atmosphere=_TestAtmosphere(pressure_gradient_Pa_per_m=3.0),
        controls=controls,
        maximum_step_s=0.4,
        mass_flow_kg_s=2.0,
    )
    result = propagator.propagate(_initial_state(), (0.0, 2.0))

    assert tuple(state.time_s for state in result.states) == (0.0, 1.0, 2.0)
    assert result.states[1].operating_point_id == "full"
    assert result.states[1].remaining_propellant_mass_kg == pytest.approx(9.0)
    midpoint = result.timeline.sample_at(0.5)
    midpoint_dynamic = midpoint.dynamic_state["mission_propagation"]
    assert midpoint.throttle_fraction == pytest.approx(0.5)
    assert midpoint_dynamic["commanded_throttle_fraction"] == pytest.approx(0.5)
    assert midpoint.operating_point_id == "ramp"
    assert midpoint.ambient_state["pressure_Pa"] == pytest.approx(
        0.5 * (result.states[0].ambient_state["pressure_Pa"] + result.states[1].ambient_state["pressure_Pa"])
    )
####


def test_vertical_rk4_state_converges_as_maximum_step_is_reduced() -> None:
    controls = MissionControlSchedule((
        MissionControlPoint(0.0, 0.0),
        MissionControlPoint(20.0, 0.0),
    ))
    initial_state = _initial_state(altitude_m=1000.0, propellant_kg=0.0)
    propagated = []
    for maximum_step_s in (2.0, 1.0, 0.5, 0.125):
        propagator = VerticalMissionPropagator(
            engine=PressureCorrectedRocketEngine(
                engine_id="ballistic",
                version="1",
                vacuum_thrust_N=0.0,
                mass_flow_kg_s=0.0,
            ),
            controls=controls,
            atmosphere=_TestAtmosphere(),
            dry_mass_kg=100.0,
            maximum_step_s=maximum_step_s,
        )
        state = propagator.propagate(
            initial_state,
            (0.0, 10.0),
            initial_vertical_velocity_m_s=100.0,
        ).states[-1]
        propagated.append((
            state.geopotential_altitude_m,
            state.dynamic_state["mission_propagation"]["vertical_velocity_m_s"],
        ))
    ####

    reference = propagated[-1]
    altitude_errors = [abs(value[0] - reference[0]) for value in propagated[:-1]]
    velocity_errors = [abs(value[1] - reference[1]) for value in propagated[:-1]]
    assert altitude_errors[0] > altitude_errors[1] > altitude_errors[2] > 0.0
    assert velocity_errors[0] > velocity_errors[1] > velocity_errors[2] > 0.0
####


def test_pdas_atmosphere_adapter_rejects_altitudes_outside_its_table() -> None:
    atmosphere = PdasMissionAtmosphereProfile()
    sea_level = atmosphere.sample(0.0)

    assert sea_level.pressure_Pa == pytest.approx(101_325.0)
    assert sea_level.temperature_K == pytest.approx(288.15)
    with pytest.raises(ValueError, match="outside the PDAS atmosphere table"):
        atmosphere.sample(-1.0)
    ####
    with pytest.raises(ValueError, match="outside the PDAS atmosphere table"):
        atmosphere.sample(84_853.0)
    ####
####


def test_mission_propagator_requires_supported_schedule_and_lineage() -> None:
    propagator = _propagator()
    with pytest.raises(ValueError, match="outside the control schedule"):
        propagator.propagate(_initial_state(), (3.1,))
    ####

    prior_state = _initial_state()
    prior_state = replace(
        prior_state,
        dynamic_state={
            "mission_propagation": {
                "propagator_id": "different-provider",
                "propagator_version": "9",
                "vertical_velocity_m_s": 1.0,
            }
        },
    )
    with pytest.raises(ValueError, match="different propagation lineage"):
        propagator.propagate(prior_state, (1.0,))
    ####
####
