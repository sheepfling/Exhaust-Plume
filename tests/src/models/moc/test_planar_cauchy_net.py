from __future__ import annotations

from dataclasses import replace
from math import tan

import pytest

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.moc import (
    MocPlanarCauchyNetStatus,
    MocPlanarNozzleStartlineResult,
    MocPlanarNozzleStartlineStatus,
    build_planar_nozzle_startline,
    march_planar_nozzle_cauchy_net,
)
from exhaust_plume.models.nozzle import (
    PlanarNozzleExitProfile,
    PlanarNozzleExitProfileStation,
)


def _planar_startline(
    *,
    mach: float = 2.0,
) -> tuple[PlanarNozzleExitProfile, MocPlanarNozzleStartlineResult]:
    gas = CaloricallyPerfectGas.dry_air(gamma=1.4)
    positions = (-0.2, -0.1, 0.0, 0.1, 0.2)
    profile = PlanarNozzleExitProfile(
        profile_id="planar-cauchy-uniform-fixture",
        source_reference="synthetic test fixture",
        source_sha256="d" * 64,
        exit_half_height_m=0.2,
        stations=tuple(
            PlanarNozzleExitProfileStation(
                transverse_position_m=y_m,
                mach=mach,
                flow_angle_rad=0.0,
                static_pressure_Pa=100_000.0,
                static_temperature_K=300.0,
                gas=gas,
            )
            for y_m in positions
        ),
    )
    return profile, build_planar_nozzle_startline(profile, x_m=0.0)
####


def _nonuniform_planar_startline() -> MocPlanarNozzleStartlineResult:
    gas = CaloricallyPerfectGas.dry_air(gamma=1.4)
    positions = (-0.2, -0.1, 0.0, 0.1, 0.2)
    mach_values = (2.1, 2.05, 2.0, 2.05, 2.1)
    flow_angles = (-0.02, -0.01, 0.0, 0.01, 0.02)
    stations = tuple(
        PlanarNozzleExitProfileStation(
            transverse_position_m=y_m,
            mach=mach,
            flow_angle_rad=theta,
            static_pressure_Pa=100_000.0,
            static_temperature_K=600.0 / (1.0 + 0.5 * (gas.gamma - 1.0) * mach**2),
            gas=gas,
        )
        for y_m, mach, theta in zip(positions, mach_values, flow_angles, strict=True)
    )
    profile = PlanarNozzleExitProfile(
        profile_id="planar-cauchy-nonuniform-fixture",
        source_reference="synthetic nonuniform test fixture",
        source_sha256="e" * 64,
        exit_half_height_m=0.2,
        stations=stations,
    )
    return build_planar_nozzle_startline(profile, x_m=0.0)
####


def test_planar_cauchy_net_preserves_source_pairs_and_uniform_state() -> None:
    profile, startline = _planar_startline()

    result = march_planar_nozzle_cauchy_net(startline)

    assert result.status is MocPlanarCauchyNetStatus.CONVERGED_OPEN_NET
    assert result.converged
    assert result.profile_digest_sha256 == startline.profile_digest_sha256
    assert result.source_sha256 == profile.source_sha256
    assert tuple(len(front) for front in result.fronts) == (5, 4, 3, 2, 1)
    assert len(result.nodes) == 10
    assert len(result.cells) == 10
    assert result.topology.connected
    assert result.topology.forms_closed_zone
    assert tuple((node.plus_source_index, node.minus_source_index) for node in result.nodes) == (
        (0, 1),
        (1, 2),
        (2, 3),
        (3, 4),
        (0, 2),
        (1, 3),
        (2, 4),
        (0, 3),
        (1, 4),
        (0, 4),
    )
    assert tuple((node.plus_parent_layer_index, node.plus_parent_front_index, node.minus_parent_layer_index, node.minus_parent_front_index) for node in result.nodes) == tuple(
        (layer_index - 1, interval, layer_index - 1, interval + 1) for layer_index, front_width in enumerate((5, 4, 3, 2)) for interval in range(front_width - 1)
    )
    lineage = result.as_report()["node_lineage"]
    assert isinstance(lineage, list)
    assert lineage[0]["plus_parent"] == [-1, 0]
    assert lineage[0]["minus_parent"] == [-1, 1]
    assert lineage[4]["plus_parent"] == [0, 0]
    assert lineage[4]["minus_parent"] == [0, 1]
    mismatched_parent_lineage = replace(result.nodes[4], plus_source_index=1)
    with pytest.raises(ValueError, match="must follow parent-family lineage"):
        replace(result, nodes=(*result.nodes[:4], mismatched_parent_lineage, *result.nodes[5:]))
    ####
    first_node = result.nodes[0]
    assert first_node.point_m == pytest.approx(
        (0.1 / (2.0 * tan(first_node.state.mu_rad)), -0.15),
    )
    assert all(node.state.mach == pytest.approx(2.0) for node in result.nodes)
    assert all(node.state.theta_rad == pytest.approx(0.0) for node in result.nodes)
    assert result.physical_validation_verified is False
    assert result.physical_closure_verified is False
    assert result.production_claim_allowed is False
####


def test_planar_cauchy_net_preserves_nonuniform_thermodynamic_compatibility() -> None:
    startline = _nonuniform_planar_startline()
    assert startline.converged
    assert startline.total_temperature_K == pytest.approx(600.0)

    result = march_planar_nozzle_cauchy_net(startline)

    assert result.status is MocPlanarCauchyNetStatus.CONVERGED_OPEN_NET
    assert result.topology.connected
    assert len(result.nodes) == 10
    assert max(node.state.entropy_over_R for node in result.nodes) - min(node.state.entropy_over_R for node in result.nodes) > 1.0e-5
    for node in result.nodes:
        residual_plus = node.point_result.compatibility_residual_plus_rad
        residual_minus = node.point_result.compatibility_residual_minus_rad
        entropy_mismatch = node.point_result.entropy_gradient_mismatch_over_R_per_m
        assert residual_plus is not None
        assert residual_minus is not None
        assert entropy_mismatch is not None
        assert abs(residual_plus) <= 1.0e-8
        assert abs(residual_minus) <= 1.0e-8
        assert entropy_mismatch <= 1.0e-8
    ####
    assert result.physical_validation_verified is False
    assert result.physical_closure_verified is False
    assert result.production_claim_allowed is False
####


def test_planar_cauchy_net_can_stop_at_a_bounded_open_prefix() -> None:
    _, startline = _planar_startline()

    result = march_planar_nozzle_cauchy_net(startline, maximum_layers=2)

    assert result.status is MocPlanarCauchyNetStatus.CONVERGED_OPEN_NET
    assert tuple(len(front) for front in result.fronts) == (5, 4, 3)
    assert result.completed_layer_count == 2
    assert result.requested_layer_count == 2
    assert len(result.cells) == 7
    assert result.topology.forms_closed_zone
    assert result.production_claim_allowed is False
####


def test_planar_cauchy_net_rejects_a_startline_with_a_subsonic_station() -> None:
    _, rejected_startline = _planar_startline(mach=0.8)

    assert rejected_startline.status is MocPlanarNozzleStartlineStatus.SUBSONIC_STATION_UNSUPPORTED
    result = march_planar_nozzle_cauchy_net(rejected_startline)

    assert result.status is MocPlanarCauchyNetStatus.UNSUPPORTED_STARTLINE
    assert result.fronts == ()
    assert result.nodes == ()
    assert result.cells == ()
    assert result.physical_closure_verified is False
####
