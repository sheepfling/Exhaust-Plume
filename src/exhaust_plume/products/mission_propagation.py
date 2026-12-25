"""Explicit, unvalidated vertical vehicle propagation for mission products.

This lane advances a point mass from declared throttle, engine, drag, and
atmosphere inputs. It is intended to connect time-varying vehicle state to the
Visualization, Signature, and FPA evaluators. It is not flight-qualified and
never sets a production-validation flag.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import isfinite, sqrt
from typing import Protocol, cast

from exhaust_plume.api.v1 import Pose
from exhaust_plume.products.mission_timeline import MissionState, MissionTimeline

__all__ = (
    "MissionAtmosphereProfile",
    "MissionAtmosphereSample",
    "MissionControlPoint",
    "MissionControlSchedule",
    "MissionPropagationResult",
    "PdasMissionAtmosphereProfile",
    "PressureCorrectedRocketEngine",
    "RocketEngineSample",
    "VerticalMissionPropagator",
)


def _finite(name: str, value: object) -> float:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be numeric")
    ####
    try:
        result = float(cast(float, value))
    except (TypeError, ValueError, OverflowError) as error:
        raise TypeError(f"{name} must be numeric") from error
    ####
    if not isfinite(result):
        raise ValueError(f"{name} must be finite")
    ####
    return result
####


@dataclass(frozen=True, slots=True)
class MissionAtmosphereSample:
    """Atmosphere values required by the vertical point-mass equations."""

    pressure_Pa: float
    temperature_K: float
    density_kg_m3: float

    def __post_init__(self) -> None:
        pressure = _finite("pressure_Pa", self.pressure_Pa)
        temperature = _finite("temperature_K", self.temperature_K)
        density = _finite("density_kg_m3", self.density_kg_m3)
        if pressure < 0.0 or density < 0.0 or temperature <= 0.0:
            raise ValueError("atmosphere pressure/density must be nonnegative and temperature positive")
        ####
        object.__setattr__(self, "pressure_Pa", pressure)
        object.__setattr__(self, "temperature_K", temperature)
        object.__setattr__(self, "density_kg_m3", density)
    ####
####


class MissionAtmosphereProfile(Protocol):
    """Versioned atmosphere adapter consumed by mission propagation."""

    profile_id: str
    version: str

    def sample(self, geopotential_altitude_m: float) -> MissionAtmosphereSample:
        """Return atmosphere properties or raise outside the model domain."""
        ...
####


@dataclass(frozen=True, slots=True)
class PdasMissionAtmosphereProfile:
    """Adapter for the repository's bounded US Standard Atmosphere 1976 table."""

    profile_id: str = "ussa-1976-pdas-table"
    version: str = "repository-table-v1"

    def sample(self, geopotential_altitude_m: float) -> MissionAtmosphereSample:
        from exhaust_plume.util.atmosphere.pdas_atmosphere_interpolator import (
            PdasAtmosphereScalarState,
            calculateAtmosphereStateFromGeopotentialAltitude,
        )

        state = cast(
            PdasAtmosphereScalarState,
            calculateAtmosphereStateFromGeopotentialAltitude(
                _finite("geopotential_altitude_m", geopotential_altitude_m)
            ),
        )
        if not state.is_valid:
            raise ValueError(
                "geopotential_altitude_m is outside the PDAS atmosphere table"
            )
        ####
        return MissionAtmosphereSample(
            pressure_Pa=state.pressure_Pa,
            temperature_K=state.temperature_K,
            density_kg_m3=state.density_kgpm3,
        )
    ####
####


@dataclass(frozen=True, slots=True)
class MissionControlPoint:
    """One throttle command and optional operating-point label."""

    time_s: float
    throttle_fraction: float
    operating_point_id: str | None = None

    def __post_init__(self) -> None:
        time_s = _finite("time_s", self.time_s)
        throttle = _finite("throttle_fraction", self.throttle_fraction)
        if not 0.0 <= throttle <= 1.0:
            raise ValueError("throttle_fraction must lie in [0, 1]")
        ####
        if self.operating_point_id is not None and not self.operating_point_id:
            raise ValueError("operating_point_id must be nonempty when supplied")
        ####
        object.__setattr__(self, "time_s", time_s)
        object.__setattr__(self, "throttle_fraction", throttle)
    ####
####


@dataclass(frozen=True, slots=True)
class MissionControlSchedule:
    """Piecewise-linear throttle command with no extrapolation."""

    points: tuple[MissionControlPoint, ...]

    def __post_init__(self) -> None:
        points = tuple(self.points)
        if len(points) < 2:
            raise ValueError("mission control schedule requires at least two points")
        ####
        if any(not isinstance(point, MissionControlPoint) for point in points):
            raise TypeError("mission control schedule must contain MissionControlPoint values")
        ####
        if any(right.time_s <= left.time_s for left, right in zip(points, points[1:])):
            raise ValueError("mission control times must be strictly increasing")
        ####
        object.__setattr__(self, "points", points)
    ####

    @property
    def start_time_s(self) -> float:
        return self.points[0].time_s
    ####

    @property
    def end_time_s(self) -> float:
        return self.points[-1].time_s
    ####

    def command_at(self, time_s: float) -> tuple[float, str | None]:
        time_value = _finite("time_s", time_s)
        if time_value < self.start_time_s or time_value > self.end_time_s:
            raise ValueError("mission control query is outside the declared schedule")
        ####
        if time_value == self.end_time_s:
            final = self.points[-1]
            return final.throttle_fraction, final.operating_point_id
        ####
        index = bisect_right(tuple(point.time_s for point in self.points), time_value) - 1
        lower = self.points[index]
        upper = self.points[index + 1]
        fraction = (time_value - lower.time_s) / (upper.time_s - lower.time_s)
        throttle = lower.throttle_fraction + (
            upper.throttle_fraction - lower.throttle_fraction
        ) * fraction
        return throttle, lower.operating_point_id
    ####

    def next_knot_after(self, time_s: float) -> float | None:
        index = bisect_right(tuple(point.time_s for point in self.points), time_s)
        return self.points[index].time_s if index < len(self.points) else None
    ####
####


@dataclass(frozen=True, slots=True)
class RocketEngineSample:
    """Instantaneous thrust and propellant flow for one commanded throttle."""

    thrust_N: float
    mass_flow_kg_s: float

    def __post_init__(self) -> None:
        thrust = _finite("thrust_N", self.thrust_N)
        mass_flow = _finite("mass_flow_kg_s", self.mass_flow_kg_s)
        if thrust < 0.0 or mass_flow < 0.0:
            raise ValueError("engine thrust and mass flow must be nonnegative")
        ####
        object.__setattr__(self, "thrust_N", thrust)
        object.__setattr__(self, "mass_flow_kg_s", mass_flow)
    ####
####


@dataclass(frozen=True, slots=True)
class PressureCorrectedRocketEngine:
    """Constant full-throttle engine with the ideal exit-pressure correction.

    ``vacuum_thrust_N`` is the declared vacuum thrust. The model applies
    ``F = F_vacuum - p_ambient * exit_area`` and scales thrust and mass flow by
    throttle. It omits transient engine response, mixture changes, nozzle
    separation, and throttle-dependent performance.
    """

    engine_id: str
    version: str
    vacuum_thrust_N: float
    mass_flow_kg_s: float
    exit_area_m2: float = 0.0

    def __post_init__(self) -> None:
        if not self.engine_id or not self.version:
            raise ValueError("engine_id and version must be nonempty")
        ####
        thrust = _finite("vacuum_thrust_N", self.vacuum_thrust_N)
        mass_flow = _finite("mass_flow_kg_s", self.mass_flow_kg_s)
        exit_area = _finite("exit_area_m2", self.exit_area_m2)
        if thrust < 0.0 or mass_flow < 0.0 or exit_area < 0.0:
            raise ValueError("engine thrust, mass flow, and exit area must be nonnegative")
        ####
        if (thrust == 0.0) != (mass_flow == 0.0):
            raise ValueError("vacuum thrust and mass flow must both be zero or both be positive")
        ####
        object.__setattr__(self, "vacuum_thrust_N", thrust)
        object.__setattr__(self, "mass_flow_kg_s", mass_flow)
        object.__setattr__(self, "exit_area_m2", exit_area)
    ####

    def sample(
        self,
        throttle_fraction: float,
        ambient_pressure_Pa: float,
    ) -> RocketEngineSample:
        throttle = _finite("throttle_fraction", throttle_fraction)
        pressure = _finite("ambient_pressure_Pa", ambient_pressure_Pa)
        if not 0.0 <= throttle <= 1.0 or pressure < 0.0:
            raise ValueError("throttle must lie in [0, 1] and ambient pressure be nonnegative")
        ####
        thrust = max(0.0, self.vacuum_thrust_N - pressure * self.exit_area_m2)
        return RocketEngineSample(
            thrust_N=throttle * thrust,
            mass_flow_kg_s=throttle * self.mass_flow_kg_s,
        )
    ####
####


@dataclass(frozen=True, slots=True)
class MissionPropagationResult:
    """Generated mission states and explicit non-production evidence status."""

    states: tuple[MissionState, ...]
    propagator_id: str
    propagator_version: str
    atmosphere_profile_id: str
    atmosphere_profile_version: str
    engine_id: str
    engine_version: str
    integration_substep_count: int
    physical_validation_verified: bool = False
    production_claim_allowed: bool = False

    def __post_init__(self) -> None:
        states = tuple(self.states)
        if not states or any(not isinstance(state, MissionState) for state in states):
            raise ValueError("mission propagation result requires MissionState values")
        ####
        if any(right.time_s <= left.time_s for left, right in zip(states, states[1:])):
            raise ValueError("propagated mission states must have strictly increasing times")
        ####
        if not self.propagator_id or not self.propagator_version:
            raise ValueError("propagator identity must be nonempty")
        ####
        if self.integration_substep_count < 0:
            raise ValueError("integration_substep_count must be nonnegative")
        ####
        if self.physical_validation_verified or self.production_claim_allowed:
            raise ValueError("this unvalidated propagator cannot assert physical or production validation")
        ####
        object.__setattr__(self, "states", states)
    ####

    @property
    def timeline(self) -> MissionTimeline:
        return MissionTimeline(
            self.states,
            linear_dynamic_state_paths=(
                "mission_propagation.vertical_velocity_m_s",
                "mission_propagation.vertical_acceleration_m_s2",
                "mission_propagation.vehicle_mass_kg",
                "mission_propagation.commanded_throttle_fraction",
            ),
            linear_ambient_state_paths=(
                "geopotential_altitude_m",
                "pressure_Pa",
                "temperature_K",
                "density_kg_m3",
            ),
        )
    ####

    def as_report(self) -> dict[str, object]:
        return {
            "schema_id": "plume.mission-propagation@1",
            "status": "unvalidated-engineering-propagation",
            "propagator_id": self.propagator_id,
            "propagator_version": self.propagator_version,
            "integration_method": "classical-runge-kutta-4",
            "integration_substep_count": self.integration_substep_count,
            "state_count": len(self.states),
            "time_range_s": [self.states[0].time_s, self.states[-1].time_s],
            "atmosphere_profile_id": self.atmosphere_profile_id,
            "atmosphere_profile_version": self.atmosphere_profile_version,
            "engine_id": self.engine_id,
            "engine_version": self.engine_version,
            "physical_validation_verified": self.physical_validation_verified,
            "production_claim_allowed": self.production_claim_allowed,
            "limitations": [
                "vertical point-mass motion only; no pitch, steering, Earth rotation, or wind",
                "constant drag coefficient and reference area when drag is enabled",
                "constant engine mass flow and ideal ambient-pressure thrust correction",
                "atmosphere, engine, and vehicle parameters require case-specific validation",
            ],
        }
    ####
####


@dataclass(frozen=True, slots=True)
class VerticalMissionPropagator:
    """RK4 vertical point-mass stepper bound to explicit engine and atmosphere.

    Propellant mass in :class:`MissionState` excludes dry mass. Altitude uses
    the geopotential altitude convention of the supplied atmosphere profile.
    Pose translation advances along ``up_direction`` in the pose's declared
    frame. This model does not change attitude or propagate horizontal motion.
    """

    engine: PressureCorrectedRocketEngine
    controls: MissionControlSchedule
    atmosphere: MissionAtmosphereProfile
    dry_mass_kg: float
    drag_coefficient: float = 0.0
    reference_area_m2: float = 0.0
    maximum_step_s: float = 0.1
    up_direction: tuple[float, float, float] = (0.0, 0.0, 1.0)
    earth_radius_m: float = 6_371_000.0
    earth_gravitational_parameter_m3_s2: float = 3.986004418e14
    propagator_id: str = "vertical-point-mass-rk4-v1"
    propagator_version: str = "1.0.0"

    def __post_init__(self) -> None:
        if not isinstance(self.engine, PressureCorrectedRocketEngine):
            raise TypeError("engine must be PressureCorrectedRocketEngine")
        ####
        if not isinstance(self.controls, MissionControlSchedule):
            raise TypeError("controls must be MissionControlSchedule")
        ####
        if not callable(getattr(self.atmosphere, "sample", None)):
            raise TypeError("atmosphere must provide sample(geopotential_altitude_m)")
        ####
        if not getattr(self.atmosphere, "profile_id", "") or not getattr(
            self.atmosphere, "version", ""
        ):
            raise ValueError("atmosphere profile identity must be nonempty")
        ####
        dry_mass = _finite("dry_mass_kg", self.dry_mass_kg)
        drag_coefficient = _finite("drag_coefficient", self.drag_coefficient)
        area = _finite("reference_area_m2", self.reference_area_m2)
        maximum_step = _finite("maximum_step_s", self.maximum_step_s)
        radius = _finite("earth_radius_m", self.earth_radius_m)
        gravitational_parameter = _finite(
            "earth_gravitational_parameter_m3_s2",
            self.earth_gravitational_parameter_m3_s2,
        )
        if dry_mass <= 0.0 or drag_coefficient < 0.0 or area < 0.0:
            raise ValueError("dry mass must be positive; drag coefficient and area nonnegative")
        ####
        if maximum_step <= 0.0 or radius <= 0.0 or gravitational_parameter <= 0.0:
            raise ValueError("step size and Earth constants must be positive")
        ####
        direction = tuple(_finite(f"up_direction[{i}]", value) for i, value in enumerate(self.up_direction))
        if len(direction) != 3 or abs(sqrt(sum(value * value for value in direction)) - 1.0) > 1.0e-8:
            raise ValueError("up_direction must be a unit 3-vector")
        ####
        if not self.propagator_id or not self.propagator_version:
            raise ValueError("propagator identity must be nonempty")
        ####
        object.__setattr__(self, "dry_mass_kg", dry_mass)
        object.__setattr__(self, "drag_coefficient", drag_coefficient)
        object.__setattr__(self, "reference_area_m2", area)
        object.__setattr__(self, "maximum_step_s", maximum_step)
        object.__setattr__(self, "earth_radius_m", radius)
        object.__setattr__(self, "earth_gravitational_parameter_m3_s2", gravitational_parameter)
        object.__setattr__(self, "up_direction", direction)
    ####

    def propagate(
        self,
        initial_state: MissionState,
        sample_times_s: Sequence[float],
        *,
        initial_vertical_velocity_m_s: float | None = None,
    ) -> MissionPropagationResult:
        """Advance an immutable vehicle state to exact requested sample times."""

        if not isinstance(initial_state, MissionState):
            raise TypeError("initial_state must be MissionState")
        ####
        if initial_state.geopotential_altitude_m is None:
            raise ValueError("initial_state must include geopotential_altitude_m")
        ####
        if initial_state.remaining_propellant_mass_kg is None:
            raise ValueError("initial_state must include remaining_propellant_mass_kg")
        ####
        try:
            requested = tuple(_finite("sample time", value) for value in sample_times_s)
        except TypeError as error:
            raise TypeError("sample_times_s must be a sequence of finite times") from error
        ####
        if not requested:
            raise ValueError("at least one mission sample time is required")
        ####
        if any(right <= left for left, right in zip(requested, requested[1:])):
            raise ValueError("mission sample times must be strictly increasing")
        ####
        if requested[0] < initial_state.time_s:
            raise ValueError("mission propagation cannot start before initial_state")
        ####
        requested_times = tuple(
            time_s for time_s in requested if time_s > initial_state.time_s
        )
        all_times = (initial_state.time_s, *requested_times)
        if all_times[0] < self.controls.start_time_s or all_times[-1] > self.controls.end_time_s:
            raise ValueError("mission propagation interval is outside the control schedule")
        ####

        velocity = self._initial_velocity(
            initial_state,
            initial_vertical_velocity_m_s,
        )
        altitude = initial_state.geopotential_altitude_m
        propellant = initial_state.remaining_propellant_mass_kg
        if propellant < 0.0:
            raise ValueError("remaining propellant mass must be nonnegative")
        ####
        origin_pose = initial_state.source_pose
        origin_altitude = altitude
        fuel_tolerance = max(1.0e-15, propellant * 1.0e-12)
        states = [
            self._make_state(
                initial_state,
                time_s=initial_state.time_s,
                origin_pose=origin_pose,
                origin_altitude_m=origin_altitude,
                altitude_m=altitude,
                velocity_m_s=velocity,
                propellant_mass_kg=propellant,
                fuel_tolerance_kg=fuel_tolerance,
            )
        ]
        substep_count = 0
        current_time = initial_state.time_s

        interior_control_times = tuple(
            point.time_s
            for point in self.controls.points
            if initial_state.time_s < point.time_s < (requested_times[-1] if requested_times else initial_state.time_s)
        )
        integration_targets = tuple(sorted(set((*requested_times, *interior_control_times))))
        last_output_time = initial_state.time_s

        for target_time in integration_targets:
            while current_time < target_time:
                next_knot = self.controls.next_knot_after(current_time)
                step = min(self.maximum_step_s, target_time - current_time)
                if next_knot is not None:
                    step = min(step, next_knot - current_time)
                ####
                throttle_start, _ = self.controls.command_at(current_time)
                throttle_end, _ = self.controls.command_at(current_time + step)
                if propellant <= fuel_tolerance:
                    propellant = 0.0
                ####
                burnout_event = False
                total_throttle_integral = 0.5 * (throttle_start + throttle_end) * step
                if (
                    propellant > fuel_tolerance
                    and self.engine.mass_flow_kg_s > 0.0
                    and self.engine.mass_flow_kg_s * total_throttle_integral
                    >= propellant
                ):
                    lower = 0.0
                    upper = step
                    throttle_slope = (throttle_end - throttle_start) / step
                    for _ in range(64):
                        midpoint = 0.5 * (lower + upper)
                        used = self.engine.mass_flow_kg_s * (
                            throttle_start * midpoint
                            + 0.5 * throttle_slope * midpoint * midpoint
                        )
                        if used < propellant:
                            lower = midpoint
                        else:
                            upper = midpoint
                        ####
                    ####
                    step = upper
                    burnout_event = True
                ####
                time_tolerance = 1.0e-13 * max(1.0, abs(current_time), abs(target_time))
                if step <= time_tolerance:
                    if propellant <= fuel_tolerance:
                        propellant = 0.0
                        step = min(self.maximum_step_s, target_time - current_time)
                    else:
                        raise ArithmeticError("mission propagation produced a zero-length integration step")
                    ####
                ####
                burn_active = propellant > fuel_tolerance
                altitude, velocity, propellant = self._rk4_step(
                    current_time,
                    altitude,
                    velocity,
                    propellant,
                    step,
                    burn_active=burn_active,
                    fuel_tolerance_kg=fuel_tolerance,
                )
                current_time += step
                if target_time - current_time <= time_tolerance:
                    current_time = target_time
                ####
                substep_count += 1
                if burnout_event and current_time > last_output_time:
                    states.append(
                        self._make_state(
                            initial_state,
                            time_s=current_time,
                            origin_pose=origin_pose,
                            origin_altitude_m=origin_altitude,
                            altitude_m=altitude,
                            velocity_m_s=velocity,
                            propellant_mass_kg=propellant,
                            fuel_tolerance_kg=fuel_tolerance,
                        )
                    )
                    last_output_time = current_time
                ####
            ####
            if target_time > last_output_time:
                states.append(
                    self._make_state(
                        initial_state,
                        time_s=target_time,
                        origin_pose=origin_pose,
                        origin_altitude_m=origin_altitude,
                        altitude_m=altitude,
                        velocity_m_s=velocity,
                        propellant_mass_kg=propellant,
                        fuel_tolerance_kg=fuel_tolerance,
                    )
                )
                last_output_time = target_time
            ####
        ####

        return MissionPropagationResult(
            states=tuple(states),
            propagator_id=self.propagator_id,
            propagator_version=self.propagator_version,
            atmosphere_profile_id=self.atmosphere.profile_id,
            atmosphere_profile_version=self.atmosphere.version,
            engine_id=self.engine.engine_id,
            engine_version=self.engine.version,
            integration_substep_count=substep_count,
        )
    ####

    def _initial_velocity(
        self,
        state: MissionState,
        explicit_velocity_m_s: float | None,
    ) -> float:
        if explicit_velocity_m_s is not None:
            return _finite("initial_vertical_velocity_m_s", explicit_velocity_m_s)
        ####
        prior = state.dynamic_state.get("mission_propagation")
        if isinstance(prior, Mapping):
            if (
                prior.get("propagator_id") != self.propagator_id
                or prior.get("propagator_version") != self.propagator_version
            ):
                raise ValueError(
                    "initial state has different propagation lineage; provide an explicit initial velocity"
                )
            ####
            return _finite(
                "mission_propagation.vertical_velocity_m_s",
                prior.get("vertical_velocity_m_s"),
            )
        ####
        return 0.0
    ####

    def _atmosphere(self, altitude_m: float) -> MissionAtmosphereSample:
        sample = self.atmosphere.sample(altitude_m)
        if not isinstance(sample, MissionAtmosphereSample):
            raise TypeError("atmosphere profile must return MissionAtmosphereSample")
        ####
        return sample
    ####

    def _derivative(
        self,
        time_s: float,
        altitude_m: float,
        velocity_m_s: float,
        propellant_mass_kg: float,
        *,
        burn_active: bool,
    ) -> tuple[float, float, float]:
        atmosphere = self._atmosphere(altitude_m)
        throttle, _ = self.controls.command_at(time_s)
        effective_throttle = throttle if burn_active else 0.0
        engine = self.engine.sample(effective_throttle, atmosphere.pressure_Pa)
        total_mass = self.dry_mass_kg + max(0.0, propellant_mass_kg)
        radial_distance = self.earth_radius_m + altitude_m
        if radial_distance <= 0.0:
            raise ValueError("geopotential altitude places the vehicle at or below Earth's center")
        ####
        gravity = self.earth_gravitational_parameter_m3_s2 / radial_distance**2
        drag = (
            0.5
            * atmosphere.density_kg_m3
            * self.drag_coefficient
            * self.reference_area_m2
            * velocity_m_s
            * abs(velocity_m_s)
        )
        acceleration = (engine.thrust_N - drag) / total_mass - gravity
        return velocity_m_s, acceleration, -engine.mass_flow_kg_s
    ####

    def _rk4_step(
        self,
        time_s: float,
        altitude_m: float,
        velocity_m_s: float,
        propellant_mass_kg: float,
        step_s: float,
        *,
        burn_active: bool,
        fuel_tolerance_kg: float,
    ) -> tuple[float, float, float]:
        y0 = (altitude_m, velocity_m_s, propellant_mass_kg)

        def derivative(offset_s: float, values: tuple[float, float, float]) -> tuple[float, float, float]:
            return self._derivative(
                time_s + offset_s,
                values[0],
                values[1],
                values[2],
                burn_active=burn_active,
            )
        ####

        def shifted(
            values: tuple[float, float, float],
            slope: tuple[float, float, float],
            scale: float,
        ) -> tuple[float, float, float]:
            return tuple(value + scale * delta for value, delta in zip(values, slope, strict=True))  # type: ignore[return-value]
        ####

        k1 = derivative(0.0, y0)
        k2 = derivative(step_s / 2.0, shifted(y0, k1, step_s / 2.0))
        k3 = derivative(step_s / 2.0, shifted(y0, k2, step_s / 2.0))
        k4 = derivative(step_s, shifted(y0, k3, step_s))
        final = tuple(
            value + step_s * (a + 2.0 * b + 2.0 * c + d) / 6.0
            for value, a, b, c, d in zip(y0, k1, k2, k3, k4, strict=True)
        )
        altitude_next, velocity_next, propellant_next = final
        propellant_next = max(0.0, propellant_next)
        if propellant_next <= fuel_tolerance_kg:
            propellant_next = 0.0
        ####
        return altitude_next, velocity_next, propellant_next
    ####

    def _make_state(
        self,
        initial_state: MissionState,
        *,
        time_s: float,
        origin_pose: Pose,
        origin_altitude_m: float,
        altitude_m: float,
        velocity_m_s: float,
        propellant_mass_kg: float,
        fuel_tolerance_kg: float,
    ) -> MissionState:
        atmosphere = self._atmosphere(altitude_m)
        commanded_throttle, operating_point_id = self.controls.command_at(time_s)
        effective_throttle = (
            commanded_throttle
            if propellant_mass_kg > fuel_tolerance_kg
            else 0.0
        )
        engine_sample = self.engine.sample(
            effective_throttle,
            atmosphere.pressure_Pa,
        )
        altitude_delta = altitude_m - origin_altitude_m
        translation = (
            origin_pose.translation_m[0] + self.up_direction[0] * altitude_delta,
            origin_pose.translation_m[1] + self.up_direction[1] * altitude_delta,
            origin_pose.translation_m[2] + self.up_direction[2] * altitude_delta,
        )
        pose = Pose(
            frame_id=origin_pose.frame_id,
            translation_m=translation,
            rotation_xyzw=origin_pose.rotation_xyzw,
        )
        dynamic_state = dict(initial_state.dynamic_state)
        dynamic_state["mission_propagation"] = {
            "propagator_id": self.propagator_id,
            "propagator_version": self.propagator_version,
            "integration_method": "classical-runge-kutta-4",
            "vertical_velocity_m_s": velocity_m_s,
            "vertical_acceleration_m_s2": (
                engine_sample.thrust_N
                - 0.5
                * atmosphere.density_kg_m3
                * self.drag_coefficient
                * self.reference_area_m2
                * velocity_m_s
                * abs(velocity_m_s)
            )
            / (self.dry_mass_kg + propellant_mass_kg)
                - self.earth_gravitational_parameter_m3_s2
                / (self.earth_radius_m + altitude_m) ** 2,
            "vehicle_mass_kg": self.dry_mass_kg + propellant_mass_kg,
            "commanded_throttle_fraction": commanded_throttle,
            "effective_throttle_fraction": effective_throttle,
            "engine_thrust_N": engine_sample.thrust_N,
            "engine_mass_flow_kg_s": engine_sample.mass_flow_kg_s,
            "engine_id": self.engine.engine_id,
            "engine_version": self.engine.version,
            "atmosphere_profile_id": self.atmosphere.profile_id,
            "atmosphere_profile_version": self.atmosphere.version,
            "physical_validation_verified": False,
            "production_claim_allowed": False,
        }
        ambient_state = dict(initial_state.ambient_state)
        ambient_state.update({
            "atmosphere_profile_id": self.atmosphere.profile_id,
            "atmosphere_profile_version": self.atmosphere.version,
            "geopotential_altitude_m": altitude_m,
            "pressure_Pa": atmosphere.pressure_Pa,
            "temperature_K": atmosphere.temperature_K,
            "density_kg_m3": atmosphere.density_kg_m3,
        })
        return MissionState(
            time_s=time_s,
            source_pose=pose,
            geopotential_altitude_m=altitude_m,
            throttle_fraction=commanded_throttle,
            remaining_propellant_mass_kg=propellant_mass_kg,
            operating_point_id=(
                operating_point_id
                if operating_point_id is not None
                else initial_state.operating_point_id
            ),
            dynamic_state=dynamic_state,
            ambient_state=ambient_state,
        )
    ####
####
