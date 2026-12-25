"""Audit how one-sided MOC caustic states change under source refinement.

This research screen compares the two bounded states reconstructed on the
crossing C- edges. It asks whether those sampled states can be treated as the
two sides of one stationary perfect-gas jump. It does not fit a shock or
admit a physical source.
"""

from __future__ import annotations

import argparse
import json
from math import atan2, cos, hypot, isfinite, sin, sqrt
from pathlib import Path
from typing import Any

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc.boundary import solve_reflected_free_boundary
from exhaust_plume.models.moc.fan import solve_underexpanded_expansion_fan
from exhaust_plume.models.moc.source_strip import (
    build_caustic_shock_seed,
    extend_source_characteristic_strip_centerline_reflection,
)
from exhaust_plume.models.nozzle.exit_state import (
    derive_ambient_state,
    derive_uniform_nozzle_exit,
)


DEFAULT_OUTPUT = Path("docs/validation/moc_caustic_branch_refinement_candidate_v1.json")
MACH_VALUES = (1.9, 2.0)
SAMPLE_COUNTS = (8, 16, 32, 64, 128, 256)
TOTAL_PRESSURE_PA = 2.0e6
TOTAL_TEMPERATURE_K = 900.0
EXIT_RADIUS_M = 0.05
AMBIENT_PRESSURE_PA = 101325.0
AMBIENT_TEMPERATURE_K = 300.0


def _state_primitive(
    edge_state: Any,
    total_temperature_K: float,
    gas: CaloricallyPerfectGas,
) -> dict[str, float]:
    gamma = gas.gamma
    mach = edge_state.state.mach
    temperature = total_temperature_K / (1.0 + 0.5 * (gamma - 1.0) * mach**2)
    pressure = float(edge_state.static_pressure_Pa)
    density = gas.density_from_pressure_temperature(pressure, temperature)
    speed = gas.velocity_mps(mach, temperature)
    theta = edge_state.state.theta_rad
    return {
        "mach": mach,
        "theta_rad": theta,
        "static_pressure_Pa": pressure,
        "static_temperature_K": temperature,
        "density_kg_m3": density,
        "velocity_x_m_s": speed * cos(theta),
        "velocity_y_m_s": speed * sin(theta),
        "total_enthalpy_J_kg": (gas.specific_heat_pressure_JpkgK * temperature + 0.5 * speed**2),
    }
####


def _direct_jump_residuals(
    first: dict[str, float],
    second: dict[str, float],
) -> dict[str, float]:
    """Evaluate necessary stationary-jump residuals for two sampled states."""

    upstream, downstream = sorted((first, second), key=lambda state: state["static_pressure_Pa"])
    velocity_delta = (
        downstream["velocity_x_m_s"] - upstream["velocity_x_m_s"],
        downstream["velocity_y_m_s"] - upstream["velocity_y_m_s"],
    )
    delta_speed = hypot(*velocity_delta)
    if delta_speed <= 1.0e-12:
        return {
            "normal_defined": False,
            "mass_flux_relative_residual": 1.0,
            "normal_momentum_relative_residual": 1.0,
            "total_enthalpy_relative_residual": abs(downstream["total_enthalpy_J_kg"] - upstream["total_enthalpy_J_kg"])
            / max(
                abs(downstream["total_enthalpy_J_kg"]),
                abs(upstream["total_enthalpy_J_kg"]),
            ),
            "tangential_velocity_residual_m_s": delta_speed,
        }
    ####

    normal = (velocity_delta[0] / delta_speed, velocity_delta[1] / delta_speed)
    upstream_normal_velocity = upstream["velocity_x_m_s"] * normal[0] + upstream["velocity_y_m_s"] * normal[1]
    if upstream_normal_velocity < 0.0:
        normal = (-normal[0], -normal[1])
    ####
    tangent = (-normal[1], normal[0])

    def components(state: dict[str, float]) -> tuple[float, float]:
        return (
            state["velocity_x_m_s"] * normal[0] + state["velocity_y_m_s"] * normal[1],
            state["velocity_x_m_s"] * tangent[0] + state["velocity_y_m_s"] * tangent[1],
        )
    ####

    upstream_normal, upstream_tangent = components(upstream)
    downstream_normal, downstream_tangent = components(downstream)
    upstream_mass_flux = upstream["density_kg_m3"] * upstream_normal
    downstream_mass_flux = downstream["density_kg_m3"] * downstream_normal
    upstream_normal_momentum = upstream["static_pressure_Pa"] + upstream["density_kg_m3"] * upstream_normal**2
    downstream_normal_momentum = downstream["static_pressure_Pa"] + downstream["density_kg_m3"] * downstream_normal**2
    return {
        "normal_defined": True,
        "shock_normal_rad": atan2(normal[1], normal[0]),
        "mass_flux_relative_residual": abs(downstream_mass_flux - upstream_mass_flux) / max(abs(upstream_mass_flux), abs(downstream_mass_flux)),
        "normal_momentum_relative_residual": abs(downstream_normal_momentum - upstream_normal_momentum) / max(abs(upstream_normal_momentum), abs(downstream_normal_momentum)),
        "total_enthalpy_relative_residual": abs(downstream["total_enthalpy_J_kg"] - upstream["total_enthalpy_J_kg"])
        / max(
            abs(downstream["total_enthalpy_J_kg"]),
            abs(upstream["total_enthalpy_J_kg"]),
        ),
        "tangential_velocity_residual_m_s": abs(downstream_tangent - upstream_tangent),
    }
####


def _case(mach: float, sample_count: int) -> dict[str, object]:
    gas = CaloricallyPerfectGas.dry_air()
    exit_state = derive_uniform_nozzle_exit(
        NozzleExitInput(
            mach=mach,
            total_pressure_Pa=TOTAL_PRESSURE_PA,
            total_temperature_K=TOTAL_TEMPERATURE_K,
            exit_radius_m=EXIT_RADIUS_M,
        ),
        gas,
    )
    ambient = derive_ambient_state(
        AmbientInput(
            pressure_Pa=AMBIENT_PRESSURE_PA,
            temperature_K=AMBIENT_TEMPERATURE_K,
        ),
        gas,
    )
    fan = solve_underexpanded_expansion_fan(
        exit_state,
        ambient,
        characteristic_count=sample_count,
    )
    boundary = solve_reflected_free_boundary(fan, exit_state, ambient)
    continuation = extend_source_characteristic_strip_centerline_reflection(
        boundary.centerline_states,
        boundary.boundary_states,
        exit_state.total_pressure_Pa,
        ambient.pressure_Pa,
        additional_sample_count=1,
    )
    event = None if continuation.remesh is None else continuation.remesh.caustic_event
    if not fan.converged or not boundary.converged or event is None:
        return {
            "mach": mach,
            "source_sample_count": sample_count,
            "status": "upstream-or-event-failure",
            "fan_converged": fan.converged,
            "boundary_converged": boundary.converged,
            "caustic_event_available": event is not None,
        }
    ####

    seed = build_caustic_shock_seed(event, exit_state.total_pressure_Pa)
    if not seed.converged or len(seed.edge_states) != 2:
        return {
            "mach": mach,
            "source_sample_count": sample_count,
            "status": "one-sided-seed-failure",
            "caustic_point_m": event.caustic_point_m,
            "seed_status": seed.status.value,
        }
    ####

    primitives = tuple(_state_primitive(edge, TOTAL_TEMPERATURE_K, gas) for edge in seed.edge_states)
    state_delta = {
        "flow_angle_abs_difference_rad": abs(primitives[0]["theta_rad"] - primitives[1]["theta_rad"]),
        "static_pressure_abs_difference_Pa": abs(primitives[0]["static_pressure_Pa"] - primitives[1]["static_pressure_Pa"]),
        "mach_abs_difference": abs(primitives[0]["mach"] - primitives[1]["mach"]),
    }
    return {
        "mach": mach,
        "source_sample_count": sample_count,
        "status": "audited-research-case",
        "fan_converged": fan.converged,
        "boundary_converged": boundary.converged,
        "caustic_point_m": event.caustic_point_m,
        "edge_families": [None if edge.family is None else edge.family.value for edge in seed.edge_states],
        "edge_states": primitives,
        "edge_state_difference": state_delta,
        "direct_stationary_jump_residuals": _direct_jump_residuals(*primitives),
        "seed_status": seed.status.value,
    }
####


def _verify_refinement_halving(cases: list[dict[str, object]]) -> dict[str, object]:
    metrics = (
        ("edge_state_difference", "flow_angle_abs_difference_rad"),
        ("edge_state_difference", "static_pressure_abs_difference_Pa"),
        ("direct_stationary_jump_residuals", "mass_flux_relative_residual"),
        (
            "direct_stationary_jump_residuals",
            "normal_momentum_relative_residual",
        ),
    )
    by_mach: dict[str, object] = {}
    for mach in MACH_VALUES:
        selected = sorted(
            (case for case in cases if case.get("mach") == mach),
            key=lambda case: int(case["source_sample_count"]),
        )
        if len(selected) != len(SAMPLE_COUNTS) or any(case.get("status") != "audited-research-case" or case.get("edge_families") != ["C-", "C-"] for case in selected):
            raise SystemExit(f"M={mach} did not retain the expected C- event pair")
        ####

        ratios: dict[str, list[float]] = {}
        for group_name, metric_name in metrics:
            ratio_key = f"{group_name}.{metric_name}"
            ratios[ratio_key] = []
            for coarse, fine in zip(selected, selected[1:]):
                coarse_value = float(coarse[group_name][metric_name])
                fine_value = float(fine[group_name][metric_name])
                ratio = fine_value / coarse_value
                if not 0.4 <= ratio <= 0.65:
                    raise SystemExit(f"M={mach} {ratio_key} did not halve under refinement: ratio={ratio}")
                ####
                ratios[ratio_key].append(ratio)
            ####
        ####
        by_mach[str(mach)] = ratios
    ####
    return {"passed": True, "ratios_by_mach": by_mach}
####


def _fit_linear_inverse_count(
    selected: list[dict[str, object]],
    value_for_case: Any,
) -> dict[str, float]:
    inverse_counts = [1.0 / int(case["source_sample_count"]) for case in selected]
    values = [float(value_for_case(case)) for case in selected]
    mean_x = sum(inverse_counts) / len(inverse_counts)
    mean_y = sum(values) / len(values)
    variance_x = sum((value - mean_x) ** 2 for value in inverse_counts)
    slope = sum((x_value - mean_x) * (y_value - mean_y) for x_value, y_value in zip(inverse_counts, values)) / variance_x
    intercept = mean_y - slope * mean_x
    residual_rms = sqrt(sum((value - (intercept + slope * x_value)) ** 2 for x_value, value in zip(inverse_counts, values)) / len(values))
    return {
        "limit_intercept": intercept,
        "slope_per_inverse_sample_count": slope,
        "fit_residual_rms": residual_rms,
    }
####


def _estimate_caustic_limits(cases: list[dict[str, object]]) -> dict[str, object]:
    estimates: dict[str, object] = {}
    for mach in MACH_VALUES:
        selected = sorted(
            (case for case in cases if case.get("mach") == mach),
            key=lambda case: int(case["source_sample_count"]),
        )

        def event_coordinate(axis: int) -> Any:
            return lambda case: case["caustic_point_m"][axis]
        ####

        def mean_edge_value(field_name: str) -> Any:
            return lambda case: sum(edge[field_name] for edge in case["edge_states"]) / 2.0
        ####

        def edge_difference(group_name: str, field_name: str) -> Any:
            return lambda case: case[group_name][field_name]
        ####

        quantities = {
            "caustic_x_m": event_coordinate(0),
            "caustic_y_m": event_coordinate(1),
            "mean_edge_theta_rad": mean_edge_value("theta_rad"),
            "mean_edge_mach": mean_edge_value("mach"),
            "mean_edge_static_pressure_Pa": mean_edge_value("static_pressure_Pa"),
            "edge_angle_difference_rad": edge_difference("edge_state_difference", "flow_angle_abs_difference_rad"),
            "edge_pressure_difference_Pa": edge_difference("edge_state_difference", "static_pressure_abs_difference_Pa"),
        }
        estimates[str(mach)] = {
            name: {
                "all_counts": _fit_linear_inverse_count(selected, value_fn),
                "last_three_counts": _fit_linear_inverse_count(selected[-3:], value_fn),
            }
            for name, value_fn in quantities.items()
        }
    ####
    return {
        "method": "linear least-squares fit against inverse source sample count",
        "interpretation_limit": ("Exploratory extrapolation for locating a zero-strength event only; not an error bound, converged physical state, or shock solution."),
        "by_mach": estimates,
    }
####


def build_report() -> dict[str, object]:
    cases = [_case(mach, sample_count) for mach in MACH_VALUES for sample_count in SAMPLE_COUNTS]
    return {
        "schema": "exhaust-plume.moc-caustic-branch-refinement.v1",
        "claim_status": "research-diagnostic-only",
        "physical_source_admitted": False,
        "production_shock_fit_admitted": False,
        "release_ready": False,
        "model_scope": {
            "source": "uniform planar MOC reflected-boundary fixture",
            "gas": "calorically-perfect dry air",
            "mach_values": list(MACH_VALUES),
            "source_sample_counts": list(SAMPLE_COUNTS),
            "total_pressure_Pa": TOTAL_PRESSURE_PA,
            "total_temperature_K": TOTAL_TEMPERATURE_K,
            "ambient_pressure_Pa": AMBIENT_PRESSURE_PA,
            "ambient_temperature_K": AMBIENT_TEMPERATURE_K,
        },
        "method": (
            "Reconstruct both source-owned crossing-edge states without extrapolation. "
            "Order them by static pressure and select the unique normal that makes "
            "their tangential velocities equal. Evaluate steady mass, normal-momentum, "
            "and total-enthalpy residuals for that direct pair. This compatibility "
            "screen is not a shock solver or a physical-source validation."
        ),
        "interpretation": (
            "Both sampled branches are C- and their state separation and direct-jump "
            "residuals decrease under refinement. Do not treat the finite-resolution "
            "pair as a finite-strength shock. A downstream solution still requires a "
            "refinement-aware caustic limit and a separately coupled entropy/shock "
            "continuation with independent closure."
        ),
        "cases": cases,
        "refinement_halving_checks": _verify_refinement_halving(cases),
        "caustic_limit_estimates": _estimate_caustic_limits(cases),
    }
####


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = build_report()
    if any(case.get("status") != "audited-research-case" for case in report["cases"]):
        raise SystemExit("one or more refinement cases did not complete")
    ####
    for case in report["cases"]:
        residuals = case["direct_stationary_jump_residuals"]
        for key in (
            "mass_flux_relative_residual",
            "normal_momentum_relative_residual",
            "total_enthalpy_relative_residual",
            "tangential_velocity_residual_m_s",
        ):
            if not isfinite(float(residuals[key])):
                raise SystemExit(f"non-finite residual {key}")
            ####
        ####
    ####
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output} ({len(report['cases'])} cases)")
    return 0
####


if __name__ == "__main__":
    raise SystemExit(main())
####
