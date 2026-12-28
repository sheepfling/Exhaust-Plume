"""Run the repository's focused, fidelity-scoped test lanes.

The normal full suite remains the integration gate.  This manifest is the
faster development routing layer: every test module belongs to exactly one
lane, so a focused pass cannot silently borrow coverage or a validation claim
from a different model/product lane.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
import shlex
import subprocess
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
TEST_LANE_SCHEMA = "plume.test-lanes@1"


@dataclass(frozen=True, slots=True)
class TestLane:
    """One non-overlapping focused test selection and its claim boundary."""

    lane_id: str
    purpose: str
    claim_boundary: str
    patterns: tuple[str, ...]
    exclude_patterns: tuple[str, ...] = ()
####


TEST_LANES = (
    TestLane(
        lane_id="shared-contracts-v1",
        purpose="Shared API, contract, geometry, utility, and provider-lifecycle invariants.",
        claim_boundary="Contract correctness only; it does not validate any individual flow or signature lane.",
        patterns=(
            "tests/conformance/test_*.py",
            "tests/installed_smoke.py",
            "tests/src/api/test_*.py",
            "tests/src/compat/test_*.py",
            "tests/src/contracts/test_*.py",
            "tests/src/geometry/test_*.py",
            "tests/src/log/test_*.py",
            "tests/src/util/**/test_*.py",
            "tests/src/models/gas/test_calorically_perfect.py",
            "tests/src/models/nozzle/test_*.py",
            "tests/src/products/test_cli_mvp.py",
            "tests/src/products/test_product_contracts.py",
            "tests/src/products/test_products.py",
            "tests/src/providers/test_existing_model_adapters.py",
            "tests/src/providers/test_product_fixtures.py",
            "tests/src/providers/test_provider_alignment.py",
            "tests/src/providers/test_provider_lifecycle.py",
        ),
    ),
    TestLane(
        lane_id="thermochemistry-chem0-v1",
        purpose="CHEM-0 frozen-mixture properties, composition conversion, and state provenance.",
        claim_boundary="Research-only thermochemical source evidence; no reaction, population, radiation, or production claim.",
        patterns=("tests/src/models/gas/test_frozen_mixture.py",),
    ),
    TestLane(
        lane_id="shock-cell-basic-v1",
        purpose="Fast, steady analytical shock-cell and straight visual behavior.",
        claim_boundary="Engineering geometry/flow checks only; no signature, ray-transfer, detector, or high-fidelity promotion.",
        patterns=(
            "tests/src/models/shock_cells/test_*.py",
            "tests/src/models/plume/test_motor_parameters.py",
            "tests/src/models/plume/test_overexpanded_precursor.py",
            "tests/src/models/plume/test_plot_projected_areas.py",
            "tests/src/models/plume/test_plume_solver.py",
            "tests/src/models/plume/test_run_plume_solve.py",
            "tests/src/providers/test_shock_cell_visual.py",
            "tests/src/providers/test_shock_diamond.py",
            "tests/src/providers/test_straight_analytical.py",
            "tests/src/providers/test_straight_visual.py",
            "tests/src/validation/test_phase_0_gate.py",
            "tests/src/validation/test_validity_matrix.py",
        ),
    ),
    TestLane(
        lane_id="shock-cell-reduced-order-v1",
        purpose="Resolved-first-cell plus reduced-order shock-train continuation.",
        claim_boundary="Calibrated reduced-order continuation only; it is not downstream resolved-MOC evidence.",
        patterns=(
            "tests/src/models/shock_train/test_*.py",
            "tests/src/providers/test_shock_train_visual.py",
            "tests/src/validation/test_shock_train_comparisons.py",
            "tests/src/validation/test_shock_train_external_comparisons.py",
            "tests/src/validation/test_nasa_tm_pressure.py",
        ),
    ),
    TestLane(
        lane_id="straight-integral-v1",
        purpose="Straight integral plume conservation and bounded-domain behavior.",
        claim_boundary="Integral/reference flow evidence only; it does not create a radiation or detector claim.",
        patterns=(
            "tests/src/models/integral/test_*.py",
            "tests/src/providers/test_straight_integral_visual.py",
        ),
    ),
    TestLane(
        lane_id="washed-integral-v1",
        purpose="Curved, washed, entraining integral plume behavior.",
        claim_boundary="Curved visual/engineering flow evidence only; no automatic ray-transfer or signature promotion.",
        patterns=("tests/src/models/plume/test_curved_*.py", "tests/src/models/plume/test_full_plume.py",
                  "tests/src/models/plume/test_pressure_transfer.py",
                  "tests/src/models/plume/test_scalar_profile.py",
                  "tests/src/models/plume/test_counterflow.py",
                  "tests/src/models/plume/test_oblique_turn.py",
                  "tests/src/models/plume/test_coflow.py"),
    ),
    TestLane(
        lane_id="planar-moc-primitives-v1",
        purpose="Planar MOC primitives, coupled closure, chains, and refinement evidence.",
        claim_boundary="Planar research/foundation evidence only; it is not an axisymmetric visual or signature provider claim.",
        patterns=(
            "tests/src/models/moc/test_*.py",
            "tests/src/validation/test_cj_uej_component_validation.py",
            "tests/src/validation/test_moc_*.py",
        ),
        exclude_patterns=(
            "tests/src/models/moc/test_axisymmetric_*.py",
        ),
    ),
    TestLane(
        lane_id="axisymmetric-moc-research-v1",
        purpose="Axisymmetric perfect-gas rotational MOC primitives and meridional characteristic residuals.",
        claim_boundary="Local research primitive evidence only; no source-profile consumption, field closure, plume provider, or production claim.",
        patterns=(
            "tests/src/validation/test_nasa_cdv_wind_cell_averaging.py",
            "tests/src/models/moc/test_axisymmetric_*.py",
        ),
    ),
    TestLane(
        lane_id="visual-product-v1",
        purpose="Renderer-neutral visual products, standardization, and galleries.",
        claim_boundary="Visualization integrity only; tests retain source-lane claim ceilings.",
        patterns=(
            "tests/src/products/test_axisymmetric_zone_interactive_gallery.py",
            "tests/src/products/test_canonical_ray_transfer_gallery.py",
            "tests/src/products/test_engineering_flux_section_gallery.py",
            "tests/src/products/test_expansion_fan_visualization.py",
            "tests/src/products/test_model_lane_local_field.py",
            "tests/src/products/test_spatial_local_field_gallery.py",
            "tests/src/products/test_spectral_radiance_image_gallery.py",
            "tests/src/products/test_zone_gallery.py",
            "tests/src/products/test_model_visualization.py",
            "tests/src/products/test_model_gallery.py",
            "tests/src/products/test_moc_axisymmetric_visualization.py",
            "tests/src/products/test_moc_rotational_visualization.py",
            "tests/src/products/test_spatial_capability_gallery.py",
            "tests/src/products/test_visual_mvp.py",
            "tests/src/products/test_washed_regions.py",
            "tests/src/products/test_full_regions.py",
            "tests/src/products/test_visual_pair.py",
            "tests/src/products/test_plume_concentration.py",
            "tests/src/products/test_plume_inventory.py",
            "tests/src/products/test_plume_thresholds.py",
            "tests/src/products/test_plume_gas.py",
            "tests/src/products/test_plume_cells.py",
            "tests/src/products/test_plume_parts.py",
            "tests/src/products/test_visualization_gallery.py",
            "tests/src/products/test_workflow_v1_gallery.py",
            "tests/src/providers/test_prescribed_visual.py",
            "tests/src/providers/test_curved_visual.py",
            "tests/src/providers/test_moc_visual.py",
            "tests/src/validation/test_visual_comparisons.py",
        ),
    ),
    TestLane(
        lane_id="signature-product-v1",
        purpose="Spectral lookup, gray ray transfer, far-field integration, and guarded model bridges.",
        claim_boundary="Signature/ray contract evidence only; optical profile and transport readiness remain explicit.",
        patterns=(
            "tests/src/products/test_model_signature.py",
            "tests/src/products/test_ray_transfer_gallery.py",
            "tests/src/products/test_signature_mvp.py",
            "tests/src/products/test_signature_timeline.py",
            "tests/src/providers/test_gray_ray_transfer.py",
            "tests/src/providers/test_curved_gray_ray_transfer.py",
            "tests/src/providers/test_planar_moc_gray_ray_transfer.py",
            "tests/src/providers/test_signature_table.py",
            "tests/src/radiation/test_*.py",
            "tests/src/validation/test_measurement_operators.py",
            "tests/src/validation/test_sensor_operators.py",
            "tests/src/validation/test_spectral_comparisons.py",
        ),
    ),
    TestLane(
        lane_id="mission-time-v1",
        purpose="Prescribed trajectory/state advancement plus visual/signature snapshot lineage.",
        claim_boundary="Scheduling and reproducibility only; physical engine, atmosphere, and chemistry closures remain resolver-owned.",
        patterns=(
            "tests/src/products/test_mission_timeline.py",
            "tests/src/products/test_mission_propagation.py",
        ),
    ),
    TestLane(
        lane_id="focal-plane-array-v1",
        purpose="Downstream camera, detector, and focal-plane integration behavior.",
        claim_boundary="Detector-adapter evidence only; it never upgrades an upstream plume or ray-transfer claim.",
        patterns=(
            "tests/src/products/test_fpa_gallery.py",
            "tests/src/validation/test_fpa_*.py",
        ),
    ),
    TestLane(
        lane_id="governance-and-validation-v1",
        purpose="Lane boundaries, release evidence, reproducible whitepaper artifacts, validation corpus, and cross-product governance.",
        claim_boundary="Governance and artifact reproducibility only; it does not replace lane-local physics validation.",
        patterns=(
            "tests/src/products/test_whitepaper_figure_workflow.py",
            "tests/src/products/test_whitepaper_sensitivity_workflow.py",
            "tests/test_whitepaper_tex_integrity.py",
            "tests/src/providers/test_solver_fidelity_boundaries.py",
            "tests/src/validation/test_api_freeze.py",
            "tests/src/validation/test_build_source_snapshot.py",
            "tests/src/validation/test_ci_runner.py",
            "tests/src/validation/test_markdown_policy.py",
            "tests/src/validation/test_candidate_inventory.py",
            "tests/src/validation/test_coverage_matrix.py",
            "tests/src/validation/test_external_corpus_alignment.py",
            "tests/src/validation/test_interface_v1_gate.py",
            "tests/src/validation/test_implementation_packet.py",
            "tests/src/validation/test_lane_*.py",
            "tests/src/validation/test_nasa_eggers_subset.py",
            "tests/src/validation/test_scalar_spreading.py",
            "tests/src/validation/test_wind_dilution.py",
            "tests/src/validation/test_annular_modes.py",
            "tests/src/validation/test_plume_handoffs.py",
            "tests/src/validation/test_fine_pressure.py",
            "tests/src/validation/test_pressure_decay.py",
            "tests/src/validation/test_refined_plumes.py",
            "tests/src/validation/test_region_archive.py",
            "tests/src/validation/test_zaman_jets.py",
            "tests/src/validation/test_core_shrinkage.py",
            "tests/src/validation/test_mixing_profiles.py",
            "tests/src/validation/test_crosswind_profiles.py",
            "tests/src/validation/test_bend_control.py",
            "tests/src/validation/test_sonic_starts.py",
            "tests/src/validation/test_coverage_resolution.py",
            "tests/src/validation/test_plume_sizes.py",
            "tests/src/validation/test_pressure_adjustment.py",
            "tests/src/validation/test_mixing_limits.py",
            "tests/src/validation/test_shear_sensitivity.py",
            "tests/src/validation/test_gas_study.py",
            "tests/src/validation/test_sandia_coflow.py",
            "tests/src/validation/test_helium_jet.py",
            "tests/src/validation/test_plume_pairs.py",
            "tests/src/validation/test_mixed_shapes.py",
            "tests/src/validation/test_mixed_cones.py",
            "tests/src/validation/test_mixed_extremes.py",
            "tests/src/validation/test_mixed_guard.py",
            "tests/src/validation/test_guard_start.py",
            "tests/src/validation/test_plume_shapes.py",
            "tests/src/validation/test_turn_shapes.py",
            "tests/src/validation/test_sonic_shapes.py",
            "tests/src/validation/test_sonic_face.py",
            "tests/src/validation/test_counterflow_study.py",
            "tests/src/validation/test_counter_profiles.py",
            "tests/src/validation/test_oblique_turn_study.py",
            "tests/src/validation/test_opposing_limits.py",
            "tests/src/validation/test_coflow_study.py",
            "tests/src/validation/test_inlet_winds.py",
            "tests/src/validation/test_signed_inlets.py",
            "tests/src/validation/test_wind_angles.py",
            "tests/src/validation/test_sweep_wind.py",
            "tests/src/validation/test_plume_overview.py",
            "tests/src/validation/test_local_plumes.py",
            "tests/src/validation/test_local_surfaces.py",
            "tests/src/validation/test_pocket_export.py",
            "tests/src/validation/test_sonic_continuation.py",
            "tests/src/validation/test_mixed_pressure.py",
            "tests/src/validation/test_sonic_entrance.py",
            "tests/src/validation/test_sonic_contact.py",
            "tests/src/validation/test_sonic_transfer.py",
            "tests/src/validation/test_pressure_ramp.py",
            "tests/src/validation/test_relaxation_contact.py",
            "tests/src/validation/test_march_budget.py",
            "tests/src/validation/test_march_tail.py",
            "tests/src/validation/test_inlet_restart.py",
            "tests/src/validation/test_radial_pressure.py",
            "tests/src/validation/test_pressure_transfer_study.py",
            "tests/src/validation/test_scalar_profiles.py",
            "tests/src/validation/test_nozzle_attachment.py",
            "tests/src/validation/test_pressure_relaxation.py",
            "tests/src/validation/test_cell_limit.py",
            "tests/src/validation/test_pressure_tail.py",
            "tests/src/validation/test_undamped_trains.py",
            "tests/src/validation/test_mixed_supplies.py",
            "tests/src/validation/test_portable_plumes.py",
            "tests/src/validation/test_pressure_limits.py",
            "tests/src/validation/test_expansion_windows.py",
            "tests/src/validation/test_angular_expansion.py",
            "tests/src/validation/test_nasa_thx5.py",
            "tests/src/validation/test_thx5_survey.py",
            "tests/src/validation/test_mixed_trials.py",
            "tests/src/validation/test_product_lane_validation.py",
            "tests/src/validation/test_pytest_junit_summary.py",
            "tests/src/validation/test_provider_comparisons.py",
            "tests/src/validation/test_validation_claims.py",
            "tests/src/validation/test_validation_corpus_intake.py",
            "tests/src/validation/test_test_lanes.py",
        ),
    ),
)


def lane_by_id(lane_id: str) -> TestLane:
    """Return one declared lane or fail with the available lane IDs."""

    for lane in TEST_LANES:
        if lane.lane_id == lane_id:
            return lane
        ####
    ####
    available = ", ".join(lane.lane_id for lane in TEST_LANES)
    raise ValueError(f"unknown test lane {lane_id!r}; expected one of: {available}")
####


def lane_test_paths(lane: TestLane, *, root: Path = REPO_ROOT) -> tuple[Path, ...]:
    """Expand a lane's declared test patterns deterministically."""

    paths = {path for pattern in lane.patterns for path in root.glob(pattern) if path.is_file()}
    excluded = {
        path
        for pattern in lane.exclude_patterns
        for path in root.glob(pattern)
        if path.is_file()
    }
    return tuple(sorted(paths - excluded))
####


def all_test_paths(*, root: Path = REPO_ROOT) -> tuple[Path, ...]:
    """Return all repository test modules that must have one focus lane."""

    paths = set((root / "tests").rglob("test_*.py"))
    installed_smoke = root / "tests" / "installed_smoke.py"
    if installed_smoke.is_file():
        paths.add(installed_smoke)
    ####
    return tuple(sorted(path for path in paths if path.is_file()))
####


def lane_partition_report(*, root: Path = REPO_ROOT) -> dict[str, object]:
    """Report empty patterns, overlaps, and unassigned test modules."""

    assignments: dict[Path, list[str]] = {}
    empty_patterns: dict[str, list[str]] = {}
    for lane in TEST_LANES:
        lane_paths = lane_test_paths(lane, root=root)
        for path in lane_paths:
            assignments.setdefault(path, []).append(lane.lane_id)
        ####
        unmatched = [pattern for pattern in lane.patterns if not tuple(root.glob(pattern))]
        if unmatched:
            empty_patterns[lane.lane_id] = unmatched
        ####
    ####
    expected = set(all_test_paths(root=root))
    assigned = set(assignments)
    return {
        "schema": TEST_LANE_SCHEMA,
        "lane_ids": tuple(lane.lane_id for lane in TEST_LANES),
        "test_count": len(expected),
        "assigned_test_count": len(assigned),
        "empty_patterns": empty_patterns,
        "overlaps": {str(path.relative_to(root)): tuple(lane_ids) for path, lane_ids in assignments.items() if len(lane_ids) != 1},
        "unassigned": tuple(str(path.relative_to(root)) for path in sorted(expected - assigned)),
        "unexpected": tuple(str(path.relative_to(root)) for path in sorted(assigned - expected)),
        "duplicate_lane_ids": tuple(sorted({
            lane.lane_id for lane in TEST_LANES
            if sum(other.lane_id == lane.lane_id for other in TEST_LANES) > 1
        })),
    }
####


def assert_lane_partition(*, root: Path = REPO_ROOT) -> None:
    """Raise when the focused test-lane manifest no longer partitions tests."""

    report = lane_partition_report(root=root)
    problems: list[str] = []
    empty_patterns = report["empty_patterns"]
    overlaps = report["overlaps"]
    unassigned = report["unassigned"]
    if empty_patterns:
        problems.append(f"empty patterns: {empty_patterns}")
    ####
    if overlaps:
        problems.append(f"overlapping test assignments: {overlaps}")
    ####
    if unassigned:
        problems.append(f"unassigned tests: {unassigned}")
    ####
    if report['unexpected']:
        problems.append(f"non-test assignments: {report['unexpected']}")
    ####
    if report['duplicate_lane_ids']:
        problems.append(f"duplicate lane IDs: {report['duplicate_lane_ids']}")
    ####
    if problems:
        raise ValueError("test-lane manifest is invalid: " + "; ".join(problems))
    ####
####


def pytest_command(
    lane_ids: Iterable[str],
    *,
    python: str = sys.executable,
    extra_pytest_args: Sequence[str] = (),
) -> tuple[str, ...]:
    """Build a deterministic focused pytest command for one or more lanes."""

    selected = tuple(lane_by_id(lane_id) for lane_id in dict.fromkeys(lane_ids))
    if not selected:
        raise ValueError("at least one test lane is required")
    ####
    paths = tuple(dict.fromkeys(path for lane in selected for path in lane_test_paths(lane)))
    if not paths:
        raise ValueError("selected test lanes contain no test modules")
    ####
    targets = tuple(str(path.relative_to(REPO_ROOT)) for path in paths)
    # argparse retains the separator for REMAINDER. Pytest would treat all
    # subsequent options as filenames if it received that separator.
    options = tuple(extra_pytest_args)
    if options[:1] == ('--',):
        options = options[1:]
    ####
    return (python, "-m", "pytest", "-q", *options, *targets)
####


def lane_pytest_commands(
    lane_ids: Iterable[str],
    *,
    python: str = sys.executable,
    extra_pytest_args: Sequence[str] = (),
) -> tuple[tuple[str, ...], ...]:
    """Build one pytest command per lane, preserving the claim boundary."""

    selected = tuple(lane_ids)
    if not selected:
        raise ValueError("at least one test lane is required")
    ####
    return tuple(
        pytest_command(
            (lane_id,),
            python=python,
            extra_pytest_args=extra_pytest_args,
        )
        for lane_id in selected
    )
####


def run_test_lanes(
    lane_ids: Iterable[str],
    *,
    python: str = sys.executable,
    extra_pytest_args: Sequence[str] = (),
) -> int:
    """Run each selected lane independently and return the first failure code."""

    selected = tuple(lane_ids)
    commands = lane_pytest_commands(
        selected,
        python=python,
        extra_pytest_args=extra_pytest_args,
    )
    failures: list[tuple[str, int]] = []
    for lane_id, command in zip(selected, commands, strict=True):
        print(f"\n[{lane_id}] $ {shlex.join(command)}", flush=True)
        result = subprocess.run(command, cwd=REPO_ROOT, check=False)
        if result.returncode:
            failures.append((lane_id, result.returncode))
        ####
    ####
    if failures:
        summary = ", ".join(f"{lane_id}={code}" for lane_id, code in failures)
        print(f"\nlane failures: {summary}", flush=True)
        return failures[0][1]
    ####
    print(f"\nall {len(commands)} selected test lanes passed", flush=True)
    return 0
####


def _print_lanes() -> None:
    for lane in TEST_LANES:
        print(f"{lane.lane_id}: {lane.purpose}")
        print(f"  boundary: {lane.claim_boundary}")
        print(f"  tests: {len(lane_test_paths(lane))}")
    ####
####


def main(argv: Sequence[str] = ()) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--lane", action="append", choices=tuple(lane.lane_id for lane in TEST_LANES))
    selection.add_argument("--all", action="store_true", help="run every focused lane in manifest order")
    selection.add_argument("--list", action="store_true", help="list lanes, boundaries, and test counts")
    selection.add_argument("--check", action="store_true", help="verify exact test-module partitioning without running pytest")
    parser.add_argument("pytest_args", nargs=argparse.REMAINDER, help="extra pytest arguments after --")
    args = parser.parse_args(argv)
    if (args.list or args.check) and args.pytest_args:
        parser.error('pytest arguments require --lane or --all')
    ####
    try:
        assert_lane_partition()
    except ValueError as error:
        parser.error(str(error))
    ####
    if args.list:
        _print_lanes()
        return 0
    ####
    if args.check:
        print(f"{TEST_LANE_SCHEMA}: {len(TEST_LANES)} lanes partition {len(all_test_paths())} test modules")
        return 0
    ####
    lane_ids = tuple(lane.lane_id for lane in TEST_LANES) if args.all else tuple(args.lane or ())
    if not lane_ids:
        parser.error("choose --lane, --all, --list, or --check")
    ####
    return run_test_lanes(lane_ids, extra_pytest_args=tuple(args.pytest_args))
####


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
####
