"""Build a source distribution and exercise its wheel in a temporary environment."""

from __future__ import annotations

import argparse
import base64
import configparser
import csv
from email.parser import BytesParser
import gzip
from hashlib import sha256
import io
import json
import os
import posixpath
import re
import shutil
from stat import S_ISLNK
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_CONSOLE_SCRIPTS = {
  'exhaust-plume': 'exhaust_plume.models.plume.run_plume_solve:main',
  'exhaust-plume-visualize': 'exhaust_plume.products.visual_cli:main',
  'exhaust-plume-signature': 'exhaust_plume.products.signature_cli:main',
  'exhaust-plume-validate': 'exhaust_plume.validation.cli:main',
}
PRODUCT_GUIDE_LINKED_DOCS = (
  'docs/validation/candidate_path_inventory_v1.csv',
  'docs/validation/README.md',
  'docs/validation/source_rights_audit_v1.md',
  'docs/README.md',
  'docs/radiant_plume.md',
  'docs/mvp_product_alignment.md',
  'docs/interface_contracts_v1.md',
  'docs/validity_envelope.md',
  'docs/full_plumes.md',
  'docs/mixed_pressure.md',
  'docs/api_008a_public_symbol_inventory.md',
  'docs/product_suite_master_plan_v1.md',
  'docs/product_suite_execution_roadmap_v1.md',
  'docs/product_suite_completion_plan_v1.md',
  'docs/product_suite_candidate_reconciliation_v1.md',
  'docs/visualization_evaluation_plan_v1.md',
)
PUBLIC_ASSET_VERIFICATION_FILES = (
  'tests/src/contracts/test_public_asset_inventory.py',
  'scripts/check_public_contract_assets.py',
  'scripts/generate_public_contract_assets.py',
  'scripts/generate_fpa_detector_contract_assets.py',
  'scripts/generate_public_contract_fixtures.py',
)
TOOLING_VERIFICATION_FILES = (
  '.github/workflows/ci.yml',
  'tests/src/util/test_numeric.py',
  'scripts/validate_product_lanes.py',
  'scripts/validate_lane_releases.py',
  'tests/src/validation/test_product_lane_validation.py',
  'tests/src/validation/test_lane_release_manifest.py',
  'docs/validation/product_lane_validation_v1.json',
  'docs/validation/lane_release_manifest_v1.json',
  'tests/src/validation/test_build_source_snapshot.py',
  'tests/src/validation/test_ci_runner.py',
  'tests/src/validation/test_pytest_junit_summary.py',
  'scripts/summarize_pytest_junit.py',
)
ROADMAP_VERIFICATION_FILES = (
  'scripts/check_candidate_inventory.py',
  'tests/src/validation/test_candidate_inventory.py',
  'scripts/__init__.py',
  'scripts/coverage_matrix.py',
  'scripts/coverage_matrix.html',
  'docs/coverage/plan_v1.json',
  'docs/coverage/index.html',
  'docs/coverage/matrix_v1.csv',
  'docs/coverage/probes_v1.csv',
  'docs/coverage/wedge_balance_v1.csv',
  'docs/coverage/wedge_boundaries_v1.csv',
  'src/exhaust_plume/products/coverage_regions.html',
  'src/exhaust_plume/products/coverage_washed.html',
  'scripts/coverage_washed.py',
  'tests/src/products/test_washed_regions.py',
  'docs/coverage/washed.html',
  'docs/coverage/washed_inputs_v1.json',
  'docs/coverage/washed_regions_v1.csv',
  'docs/coverage/regions.html',
  'docs/coverage/regions_v1.csv',
  'docs/coverage/regions_partition_v1.csv',
  'tests/src/products/conftest.py',
  'tests/src/products/test_cli_mvp.py',
  'scripts/coverage_probes.py',
  'scripts/coverage_first_cell.py',
  'scripts/coverage_train.py',
  'scripts/coverage_annular.py',
  'scripts/coverage_full.py',
  'scripts/coverage_turns.py',
  'scripts/coverage_sonic.py',
  'scripts/coverage_resolution.py',
  'scripts/coverage_additional.py',
  'scripts/coverage_sizes.py',
  'scripts/coverage_adjustment.py',
  'scripts/coverage_extent.py',
  'scripts/coverage_shear.py',
  'tests/src/validation/test_shear_sensitivity.py',
  'docs/coverage/shear_sensitivity_v1.csv',
  'tests/src/validation/test_mixing_limits.py',
  'docs/coverage/mixing_limits_v1.csv',
  'scripts/check_plume_meshes.cjs',
  'docs/coverage/mesh_checks_v1.json',
  'docs/coverage/pressure_adjustment_v1.csv',
  'tests/src/validation/test_pressure_adjustment.py',
  'docs/coverage/sonic_bulk.html',
  'docs/coverage/additional_plumes_v1.csv',
  'docs/coverage/additional_regions_v1.csv',
  'docs/coverage/additional_size_checks_v1.csv',
  'scripts/coverage_sizes.html',
  'tests/src/validation/test_plume_sizes.py',
  'docs/coverage/plume_sizes_v1.csv',
  'docs/coverage/sizes.html',
  'scripts/coverage_recovery.py',
  'scripts/coverage_density.py',
  'scripts/coverage_sections.py',
  'scripts/coverage_sections.js',
  'scripts/coverage_solids.js',
  'scripts/coverage_pairs.py',
  'scripts/coverage_pairs.html',
  'scripts/coverage_slices.js',
  'scripts/coverage_paired_parts.js',
  'scripts/coverage_bounds.js',
  'scripts/coverage_bounds.css',
  'tests/src/validation/test_plume_pairs.py',
  'docs/coverage/pairs.html',
  'scripts/coverage_mixed.py',
  'scripts/check_mixed_meshes.cjs',
  'docs/coverage/inlet_meshes_v1.json',
  'tests/src/validation/test_mixed_shapes.py',
  'scripts/validate_mixed_cones.py',
  'tests/src/validation/test_mixed_cones.py',
  'scripts/validate_mixed_extremes.py',
  'tests/src/validation/test_mixed_extremes.py',
  'docs/validation/supplements/mixed_extremes_v1/README.md',
  'docs/validation/supplements/mixed_extremes_v1/protocol.json',
  'docs/validation/supplements/mixed_extremes_v1/comparison.json',
  'docs/validation/supplements/mixed_extremes_v1/trials.csv',
  'docs/validation/supplements/mixed_extremes_v1/settings.csv',
  'docs/validation/supplements/mixed_extremes_v1/regions.csv',
  'docs/validation/supplements/mixed_extremes_v1/handoffs.csv',
  'docs/validation/supplements/mixed_extremes_v1/guard_stations.csv',
  'scripts/validate_mixed_guard.py',
  'tests/src/validation/test_mixed_guard.py',
  'docs/validation/supplements/mixed_guard_v1/README.md',
  'docs/validation/supplements/mixed_guard_v1/protocol.json',
  'docs/validation/supplements/mixed_guard_v1/comparison.json',
  'docs/validation/supplements/mixed_guard_v1/trials.csv',
  'docs/validation/supplements/mixed_guard_v1/settings.csv',
  'docs/validation/supplements/mixed_guard_v1/placements.csv',
  'docs/validation/supplements/mixed_guard_v1/regions.csv',
  'docs/validation/supplements/mixed_guard_v1/handoffs.csv',
  'scripts/validate_guard_start.py',
  'tests/src/validation/test_guard_start.py',
  'docs/validation/supplements/mixed_guard_start_v1/README.md',
  'docs/validation/supplements/mixed_guard_start_v1/protocol.json',
  'docs/validation/supplements/mixed_guard_start_v1/comparison.json',
  'docs/validation/supplements/mixed_guard_start_v1/trials.csv',
  'docs/validation/supplements/mixed_guard_start_v1/settings.csv',
  'docs/validation/supplements/mixed_guard_start_v1/earlier.csv',
  'docs/validation/supplements/mixed_guard_start_v1/repeatability.csv',
  'docs/validation/supplements/mixed_guard_start_v1/regions.csv',
  'docs/validation/supplements/mixed_guard_start_v1/handoffs.csv',
  'docs/validation/supplements/sonic_extremes_v1/README.md',
  'docs/validation/supplements/sonic_extremes_v1/protocol.json',
  'docs/validation/supplements/sonic_extremes_v1/comparison.json',
  'docs/validation/supplements/sonic_extremes_v1/trials.csv',
  'docs/validation/supplements/sonic_extremes_v1/settings.csv',
  'docs/validation/supplements/sonic_extremes_v1/regions.csv',
  'docs/validation/supplements/sonic_extremes_v1/handoffs.csv',
  'docs/validation/supplements/mixed_cones_v1/README.md',
  'docs/validation/supplements/mixed_cones_v1/protocol.json',
  'docs/validation/supplements/mixed_cones_v1/comparison.json',
  'docs/validation/supplements/mixed_cones_v1/trials.csv',
  'docs/validation/supplements/mixed_cones_v1/regions.csv',
  'docs/validation/supplements/mixed_cones_v1/handoffs.csv',
  'docs/coverage/mixed_shapes_v1.json',
  'docs/coverage/mixed_trials_v1.csv',
  'docs/coverage/mixed_comparison_v1.csv',
  'docs/coverage/mixed_temperatures_v1.csv',
  'docs/coverage/supply.html',
  'scripts/coverage_supply.html',
  'docs/coverage/mixed_regions_v1.csv',
  'docs/coverage/mixed_handoffs_v1.csv',
  'docs/coverage/mixed_limits_v1.csv',
  'docs/coverage/mixed_meshes_v1.json',
  'scripts/coverage_gas.py',
  'scripts/coverage_gas.html',
  'tests/src/validation/test_gas_study.py',
  'scripts/coverage_inlet_winds.py',
  'tests/src/validation/test_inlet_winds.py',
  'docs/coverage/inlet_winds_meshes_v1.json',
  'docs/validation/supplements/inlet_winds_v1/README.md',
  'docs/validation/supplements/inlet_winds_v1/protocol.json',
  'docs/validation/supplements/inlet_winds_v1/comparison.json',
  'docs/validation/supplements/inlet_winds_v1/trials.csv',
  'docs/validation/supplements/inlet_winds_v1/sizes.csv',
  'docs/validation/supplements/inlet_winds_v1/regions.csv',
  'docs/validation/supplements/inlet_winds_v1/handoffs.csv',
  'scripts/coverage_coflow.py',
  'scripts/check_counterflow_meshes.cjs',
  'scripts/coverage_counterflow_parts.js',
  'scripts/coverage_opposing_limits.py',
  'scripts/coverage_turnback.html',
  'scripts/coverage_turnback.py',
  'scripts/validate_turnback.py',
  'tests/src/models/plume/test_oblique_turn.py',
  'tests/src/validation/test_oblique_turn_study.py',
  'tests/src/validation/test_opposing_limits.py',
  'docs/coverage/counterflow_meshes_v1.json',
  'docs/coverage/turnback_meshes_v1.json',
  'docs/coverage/turnback.html',
  'docs/coverage/turnback_cases_v1.csv',
  'docs/coverage/turnback_pressure_v1.csv',
  'docs/coverage/turnback_regions_v1.csv',
  'docs/coverage/turnback_handoffs_v1.csv',
  'docs/coverage/turnback_resolution_v1.csv',
  'docs/coverage/opposing_limits_v1.csv',
  'docs/coverage/opposing_pressure_limits_v1.csv',
  'docs/validation/supplements/margason_counterflow_v1/turnback_comparison.csv',
  'scripts/coverage_counterflow.py',
  'scripts/coverage_counterflow.html',
  'scripts/coverage_wind_view.js',
  'scripts/coverage_wind_tools.js',
  'scripts/sweep_plume_wind.py',
  'tests/src/validation/test_sweep_wind.py',
  'scripts/coverage_wind_angles.py',
  'scripts/coverage_wind_angles.html',
  'scripts/coverage_wind_models.py',
  'scripts/coverage_wind_models.html',
  'tests/src/validation/test_wind_angles.py',
  'docs/coverage/wind_angles.html',
  'docs/coverage/wind_models.html',
  'docs/validation/supplements/wind_angles_v1/cardinal_winds.csv',
  'docs/coverage/wind_angle_meshes_v1.json',
  'docs/validation/supplements/wind_angles_v1/README.md',
  'docs/validation/supplements/wind_angles_v1/protocol.json',
  'docs/validation/supplements/wind_angles_v1/cases.csv',
  'docs/validation/supplements/wind_angles_v1/handoffs.csv',
  'scripts/coverage_signed_inlets.py',
  'scripts/coverage_wind_sizes.py',
  'docs/coverage/wind_sizes_v1.csv',
  'scripts/coverage_vehicle.py',
  'scripts/coverage_rear_wind.py',
  'scripts/coverage_rear_wind.html',
  'docs/coverage/rear_wind.html',
  'docs/coverage/rear_wind_v1.csv',
  'docs/coverage/rear_wind_trials_v1.csv',
  'scripts/coverage_vehicle_limits.py',
  'docs/coverage/vehicle_limits_v1.csv',
  'docs/coverage/vehicle_standard.html',
  'docs/coverage/vehicle_standard_v1.csv',
  'docs/coverage/vehicle_standard_meshes_v1.json',
  'docs/coverage/vehicle_combined.html',
  'docs/coverage/vehicle_combined_v1.csv',
  'docs/coverage/vehicle_combined_meshes_v1.json',
  'scripts/coverage_signed_inlets.html',
  'tests/src/validation/test_signed_inlets.py',
  'docs/coverage/signed_inlets.html',
  'docs/coverage/signed_inlet_meshes_v1.json',
  'docs/coverage/signed_inlet_balance_v1.json',
  'docs/coverage/signed_inlet_profiles_v1.json',
  'docs/validation/supplements/signed_inlets_v1/README.md',
  'docs/validation/supplements/signed_inlets_v1/protocol.json',
  'docs/validation/supplements/signed_inlets_v1/cases.csv',
  'docs/validation/supplements/signed_inlets_v1/pressure.csv',
  'docs/validation/supplements/signed_inlets_v1/handoffs.csv',
  'docs/validation/supplements/signed_inlets_v1/regions.csv',
  'scripts/validate_counterflow.py',
  'scripts/digitize_bernero_counterflow.py',
  'scripts/digitize_takei_width.py',
  'scripts/validate_counterflow_width.py',
  'scripts/coverage_counter_width.html',
  'docs/validation/supplements/takei_width_v1/README.md',
  'docs/validation/supplements/takei_width_v1/protocol.json',
  'docs/validation/supplements/takei_width_v1/readings.csv',
  'docs/validation/supplements/takei_width_v1/comparison.csv',
  'docs/validation/supplements/takei_width_v1/summary.csv',
  'scripts/digitize_tsunoda_counterflow.py',
  'scripts/validate_counterflow_profiles.py',
  'scripts/coverage_counter_profiles.html',
  'tests/src/validation/test_counter_profiles.py',
  'docs/coverage/counter_profiles.html',
  'scripts/counterflow_return.py',
  'scripts/validate_counterflow_return.py',
  'scripts/check_return_meshes.cjs',
  'scripts/coverage_return_flow.html',
  'docs/coverage/return_flow.html',
  'scripts/gas_return.py',
  'scripts/validate_gas_return.py',
  'scripts/check_gas_return_meshes.cjs',
  'scripts/coverage_return_mesh.js',
  'scripts/coverage_gas_return.html',
  'docs/coverage/gas_return.html',
  'docs/validation/supplements/opposed_gas_v1/README.md',
  'docs/validation/supplements/opposed_gas_v1/fields.csv',
  'docs/validation/supplements/opposed_gas_v1/vehicle.csv',
  'docs/validation/supplements/opposed_gas_v1/regions.csv',
  'docs/validation/supplements/opposed_gas_v1/stations.csv',
  'docs/validation/supplements/opposed_gas_v1/mesh_checks.json',
  'docs/validation/supplements/opposed_return_v1/README.md',
  'docs/validation/supplements/opposed_return_v1/cases.csv',
  'docs/validation/supplements/opposed_return_v1/comparison.csv',
  'docs/validation/supplements/opposed_return_v1/summary.csv',
  'docs/validation/supplements/opposed_return_v1/regions.csv',
  'docs/validation/supplements/opposed_return_v1/mesh_checks.json',
  'docs/validation/supplements/tsunoda_counterflow_v1/README.md',
  'docs/validation/supplements/tsunoda_counterflow_v1/protocol.json',
  'docs/validation/supplements/tsunoda_counterflow_v1/readings.csv',
  'docs/validation/supplements/tsunoda_counterflow_v1/comparison.csv',
  'docs/validation/supplements/tsunoda_counterflow_v1/summary.csv',
  'scripts/digitize_margason_counterflow.py',
  'scripts/validate_oblique_counterflow.py',
  'tests/src/models/plume/test_counterflow.py',
  'tests/src/validation/test_counterflow_study.py',
  'docs/coverage/counterflow_cases_v1.csv',
  'docs/coverage/counterflow_pressure_v1.csv',
  'docs/coverage/counterflow_regions_v1.csv',
  'docs/coverage/counterflow_handoffs_v1.csv',
  'docs/coverage/counterflow.html',
  'docs/validation/supplements/bernero_counterflow_v1/README.md',
  'docs/validation/supplements/bernero_counterflow_v1/lda.csv',
  'docs/validation/supplements/bernero_counterflow_v1/comparison.csv',
  'docs/validation/supplements/margason_counterflow_v1/README.md',
  'docs/validation/supplements/margason_counterflow_v1/wake.csv',
  'docs/validation/supplements/margason_counterflow_v1/oblique_spray.csv',
  'docs/validation/supplements/margason_counterflow_v1/oblique_comparison.csv',
  'docs/validation/supplements/margason_counterflow_v1/comparison.csv',
  'scripts/coverage_coflow.html',
  'scripts/coverage_winds.js',
  'scripts/coverage_wind_ranges.js',
  'scripts/coverage_wind_drawing.js',
  'scripts/coverage_axial_balance.js',
  'scripts/coverage_wind_map.js',
  'scripts/check_axial_balance.cjs',
  'scripts/check_wind_map.cjs',
  'docs/coverage/axial_balance_v1.json',
  'scripts/validate_axial_profiles.py',
  'docs/coverage/axial_profiles_v1.json',
  'scripts/coverage_winds.css',
  'tests/src/validation/test_coflow_study.py',
  'scripts/coverage_local.py',
  'scripts/coverage_local.html',
  'tests/src/validation/test_local_plumes.py',
  'scripts/coverage_pockets.py',
  'scripts/coverage_pockets.html',
  'tests/src/validation/test_pocket_export.py',
  'scripts/coverage_surfaces.py',
  'scripts/coverage_surfaces.js',
  'scripts/coverage_surface_view.js',
  'scripts/coverage_surface_view.html',
  'scripts/check_gas_surfaces.cjs',
  'tests/src/validation/test_local_surfaces.py',
  'docs/coverage/local.html',
  'docs/coverage/local_v1.csv',
  'docs/coverage/pockets_v1.csv',
  'scripts/validate_sonic_contact.py',
  'tests/src/validation/test_sonic_contact.py',
  'docs/validation/supplements/sonic_contact_v1/README.md',
  'docs/validation/supplements/sonic_contact_v1/protocol.json',
  'docs/validation/supplements/sonic_contact_v1/trials.csv',
  'docs/validation/supplements/sonic_contact_v1/repeatability.csv',
  'docs/validation/supplements/sonic_contact_v1/regions.csv',
  'docs/validation/supplements/sonic_contact_v1/handoffs.csv',
  'docs/validation/supplements/sonic_contact_v1/comparison.json',
  'scripts/validate_sonic_transfer.py',
  'tests/src/validation/test_sonic_transfer.py',
  'docs/validation/supplements/sonic_transfer_v1/README.md',
  'docs/validation/supplements/sonic_transfer_v1/protocol.json',
  'docs/validation/supplements/sonic_transfer_v1/trials.csv',
  'docs/validation/supplements/sonic_transfer_v1/repeatability.csv',
  'docs/validation/supplements/sonic_transfer_v1/sensitivity.csv',
  'docs/validation/supplements/sonic_transfer_v1/regions.csv',
  'docs/validation/supplements/sonic_transfer_v1/handoffs.csv',
  'docs/validation/supplements/sonic_transfer_v1/comparison.json',
  'scripts/validate_sonic_entrance.py',
  'tests/src/validation/test_sonic_entrance.py',
  'docs/coverage/sonic_entrance_v1.csv',
  'docs/coverage/sonic_entrance_meshes_v1.json',
  'docs/validation/supplements/sonic_entrance_v1/README.md',
  'docs/validation/supplements/sonic_entrance_v1/protocol.json',
  'docs/validation/supplements/sonic_entrance_v1/trials.csv',
  'docs/validation/supplements/sonic_entrance_v1/regions.csv',
  'docs/validation/supplements/sonic_entrance_v1/handoffs.csv',
  'docs/validation/supplements/sonic_entrance_v1/comparison.json',
  'scripts/validate_sonic_continuation.py',
  'tests/src/validation/test_sonic_continuation.py',
  'docs/coverage/sonic_continuation_v1.csv',
  'docs/coverage/sonic_continuation_meshes_v1.json',
  'docs/validation/supplements/sonic_face_v1/continuation.json',
  'docs/validation/supplements/sonic_face_v1/continuation_fields.json',
  'docs/validation/supplements/sonic_face_v1/continuation_trials.csv',
  'docs/validation/supplements/sonic_face_v1/continuation_regions.csv',
  'docs/validation/supplements/sonic_face_v1/continuation_handoffs.csv',
  'docs/validation/supplements/sonic_face_v1/continuation_contraction.csv',
  'docs/validation/supplements/sonic_face_v1/continuation_scores.json',
  'scripts/validate_mixed_pressure.py',
  'tests/src/validation/test_mixed_pressure.py',
  'scripts/validate_pressure_ramp.py',
  'tests/src/validation/test_pressure_ramp.py',
  'scripts/validate_relaxation_contact.py',
  'tests/src/validation/test_relaxation_contact.py',
  'docs/validation/supplements/mixed_contact_v1/README.md',
  'docs/validation/supplements/mixed_contact_v1/protocol.json',
  'docs/validation/supplements/mixed_contact_v1/comparison.json',
  'docs/validation/supplements/mixed_contact_v1/settings.csv',
  'docs/validation/supplements/mixed_contact_v1/trials.csv',
  'docs/validation/supplements/mixed_contact_v1/repeatability.csv',
  'docs/validation/supplements/mixed_contact_v1/regions.csv',
  'docs/validation/supplements/mixed_contact_v1/handoffs.csv',
  'scripts/validate_march_budget.py',
  'scripts/validate_march_tail.py',
  'tests/src/validation/test_march_tail.py',
  'docs/validation/supplements/mixed_march_tail_v1/README.md',
  'docs/validation/supplements/mixed_march_tail_v1/protocol.json',
  'docs/validation/supplements/mixed_march_tail_v1/comparison.json',
  'docs/validation/supplements/mixed_march_tail_v1/trials.csv',
  'docs/validation/supplements/mixed_march_tail_v1/settings.csv',
  'docs/validation/supplements/mixed_march_tail_v1/regions.csv',
  'docs/validation/supplements/mixed_march_tail_v1/repeatability.csv',
  'docs/validation/supplements/mixed_march_tail_v1/handoffs.csv',
  'tests/src/validation/test_march_budget.py',
  'docs/validation/supplements/mixed_march_v1/README.md',
  'docs/validation/supplements/mixed_march_v1/protocol.json',
  'docs/validation/supplements/mixed_march_v1/comparison.json',
  'docs/validation/supplements/mixed_march_v1/settings.csv',
  'docs/validation/supplements/mixed_march_v1/trials.csv',
  'docs/validation/supplements/mixed_march_v1/repeatability.csv',
  'docs/validation/supplements/mixed_march_v1/regions.csv',
  'docs/validation/supplements/mixed_march_v1/handoffs.csv',
  'scripts/validate_inlet_restart.py',
  'tests/src/validation/test_inlet_restart.py',
  'docs/validation/supplements/mixed_restart_v1/README.md',
  'docs/validation/supplements/mixed_restart_v1/protocol.json',
  'docs/validation/supplements/mixed_restart_v1/comparison.json',
  'docs/validation/supplements/mixed_restart_v1/settings.csv',
  'docs/validation/supplements/mixed_restart_v1/trials.csv',
  'docs/validation/supplements/mixed_restart_v1/repeatability.csv',
  'docs/validation/supplements/mixed_restart_v1/regions.csv',
  'docs/validation/supplements/mixed_restart_v1/handoffs.csv',
  'docs/validation/supplements/mixed_restart_v1/earlier.csv',
  'scripts/digitize_nasa_tm_84521_offsets.py',
  'scripts/validate_radial_pressure.py',
  'scripts/validate_pressure_transfer.py',
  'scripts/validate_scalar_profiles.py',
  'scripts/validate_nozzle_attachment.py',
  'scripts/nozzle_attachment.py',
  'scripts/validate_pressure_relaxation.py',
  'tests/src/validation/test_pressure_relaxation.py',
  'scripts/coverage_relaxation.html',
  'docs/coverage/relaxation.html',
  'docs/validation/supplements/relaxation_tm84521_v1/README.md',
  'docs/validation/supplements/relaxation_tm84521_v1/protocol.json',
  'docs/validation/supplements/relaxation_tm84521_v1/trials.csv',
  'docs/validation/supplements/relaxation_tm84521_v1/scores.csv',
  'docs/validation/supplements/relaxation_tm84521_v1/paired.csv',
  'docs/validation/supplements/relaxation_tm84521_v1/comparison.json',
  'scripts/validate_cell_limit.py',
  'tests/src/validation/test_cell_limit.py',
  'docs/validation/supplements/cell_limit_tm84521_v1/README.md',
  'docs/validation/supplements/cell_limit_tm84521_v1/protocol.json',
  'docs/validation/supplements/cell_limit_tm84521_v1/trials.csv',
  'docs/validation/supplements/cell_limit_tm84521_v1/cycles.csv',
  'docs/validation/supplements/cell_limit_tm84521_v1/comparison.json',
  'scripts/validate_undamped_trains.py',
  'scripts/coverage_undamped.html',
  'tests/src/validation/test_undamped_trains.py',
  'docs/validation/supplements/cell_limit_tm84521_v1/undamped_protocol.json',
  'docs/validation/supplements/cell_limit_tm84521_v1/undamped.json',
  'docs/validation/supplements/cell_limit_tm84521_v1/undamped.csv',
  'docs/validation/supplements/cell_limit_tm84521_v1/undamped_cycles.csv',
  'docs/validation/supplements/cell_limit_tm84521_v1/undamped_pairs.csv',
  'docs/coverage/undamped.html',
  'docs/validation/supplements/relaxation_tm84521_v1/positive_rates.csv',
  'scripts/validate_pressure_tail.py',
  'scripts/coverage_pressure_tail.html',
  'scripts/coverage_pressure_controls.css',
  'docs/coverage/pressure_tail.html',
  'tests/src/validation/test_pressure_tail.py',
  'docs/validation/supplements/cell_limit_tm84521_v1/tail_protocol.json',
  'docs/validation/supplements/cell_limit_tm84521_v1/tail.json',
  'docs/validation/supplements/cell_limit_tm84521_v1/tail_cycles.csv',
  'tests/src/validation/test_radial_pressure.py',
  'tests/src/validation/test_pressure_transfer_study.py',
  'tests/src/validation/test_scalar_profiles.py',
  'tests/src/validation/test_nozzle_attachment.py',
  'scripts/coverage_radial.html',
  'scripts/coverage_pressure_transfer.html',
  'scripts/coverage_scalar_profiles.html',
  'scripts/coverage_attachment.html',
  'docs/coverage/radial.html',
  'docs/coverage/pressure_transfer.html',
  'docs/coverage/scalar_profiles.html',
  'docs/coverage/attachment.html',
  'docs/validation/supplements/radial_tm84521_v1/README.md',
  'docs/validation/supplements/radial_tm84521_v1/protocol.json',
  'docs/validation/supplements/radial_tm84521_v1/observations.json',
  'docs/validation/supplements/radial_tm84521_v1/trials.csv',
  'docs/validation/supplements/radial_tm84521_v1/scores.csv',
  'docs/validation/supplements/radial_tm84521_v1/profiles.csv',
  'docs/validation/supplements/radial_tm84521_v1/pressure_by_region.csv',
  'docs/validation/supplements/radial_tm84521_v1/comparison.json',
  'docs/validation/supplements/transport_tm84521_v1/README.md',
  'docs/validation/supplements/transport_tm84521_v1/protocol.json',
  'docs/validation/supplements/transport_tm84521_v1/comparison.json',
  'docs/validation/supplements/scalar_profile_v1/README.md',
  'docs/validation/supplements/scalar_profile_v1/protocol.json',
  'docs/validation/supplements/scalar_profile_v1/comparison.json',
  'docs/validation/supplements/scalar_profile_v1/trials.csv',
  'docs/validation/supplements/scalar_profile_v1/scores.csv',
  'docs/validation/supplements/scalar_profile_v1/regions.csv',
  'docs/validation/supplements/nozzle_attachment_v1/README.md',
  'docs/validation/supplements/nozzle_attachment_v1/protocol.json',
  'docs/validation/supplements/nozzle_attachment_v1/comparison.json',
  'docs/validation/supplements/nozzle_attachment_v1/conditions.csv',
  'docs/validation/supplements/nozzle_attachment_v1/wall_points.csv',
  'docs/validation/supplements/transport_tm84521_v1/balances.csv',
  'docs/validation/supplements/transport_tm84521_v1/scores.csv',
  'docs/validation/supplements/transport_tm84521_v1/profiles.csv',
  'docs/validation/supplements/transport_tm84521_v1/pressure_by_region.csv',
  'docs/validation/supplements/mixed_ramp_v1/README.md',
  'docs/validation/supplements/mixed_ramp_v1/protocol.json',
  'docs/validation/supplements/mixed_ramp_v1/comparison.json',
  'docs/validation/supplements/mixed_ramp_v1/settings.csv',
  'docs/validation/supplements/mixed_ramp_v1/trials.csv',
  'docs/validation/supplements/mixed_ramp_v1/repeatability.csv',
  'docs/validation/supplements/mixed_ramp_v1/regions.csv',
  'docs/validation/supplements/mixed_ramp_v1/handoffs.csv',
  'docs/validation/supplements/mixed_tm84521_v1/README.md',
  'docs/validation/supplements/mixed_tm84521_v1/protocol.json',
  'docs/validation/supplements/mixed_tm84521_v1/trials.csv',
  'docs/validation/supplements/mixed_tm84521_v1/comparison.json',
  'docs/validation/supplements/mixed_tm84521_v1/sizes.csv',
  'docs/validation/supplements/mixed_tm84521_v1/scores.csv',
  'scripts/coverage_mixed_supplies.py',
  'tests/src/validation/test_mixed_supplies.py',
  'docs/coverage/mixed_supplies_meshes_v1.json',
  'docs/validation/supplements/mixed_supplies_v1/README.md',
  'docs/validation/supplements/mixed_supplies_v1/protocol.json',
  'docs/validation/supplements/mixed_supplies_v1/trials.csv',
  'docs/validation/supplements/mixed_supplies_v1/fields_g1.2_t800.json',
  'docs/validation/supplements/mixed_supplies_v1/fields_g1.67_t800.json',
  'docs/validation/supplements/mixed_supplies_v1/regions.csv',
  'docs/validation/supplements/mixed_supplies_v1/handoffs.csv',
  'docs/validation/supplements/mixed_supplies_v1/mixing_limits.csv',
  'docs/coverage/mixed_temperatures_meshes_v1.json',
  'docs/validation/supplements/mixed_temperatures_v1/README.md',
  'docs/validation/supplements/mixed_temperatures_v1/protocol.json',
  'docs/validation/supplements/mixed_temperatures_v1/trials.csv',
  'docs/validation/supplements/mixed_temperatures_v1/regions.csv',
  'docs/validation/supplements/mixed_temperatures_v1/handoffs.csv',
  'docs/validation/supplements/mixed_temperatures_v1/mixing_limits.csv',
  'docs/validation/supplements/mixed_temperatures_v1/fields_g1.2_t500.json',
  'docs/validation/supplements/mixed_temperatures_v1/fields_g1.2_t1500.json',
  'docs/validation/supplements/mixed_temperatures_v1/fields_g1.4_t500.json',
  'docs/validation/supplements/mixed_temperatures_v1/fields_g1.4_t1500.json',
  'docs/validation/supplements/mixed_temperatures_v1/fields_g1.67_t500.json',
  'docs/validation/supplements/mixed_temperatures_v1/fields_g1.67_t1500.json',
  'docs/coverage/coflow_cases_v1.csv',
  'docs/coverage/coflow_sizes_v1.csv',
  'docs/coverage/coflow_pressure_v1.csv',
  'docs/coverage/coflow_regions_v1.csv',
  'docs/coverage/coflow_handoffs_v1.csv',
  'docs/coverage/coflow.html',
  'docs/coverage/overview.html',
  'docs/coverage/coflow_meshes_v1.json',
  'scripts/validate_coflow.py',
  'tests/src/models/plume/test_coflow.py',
  'tests/src/validation/test_sandia_coflow.py',
  'scripts/validate_helium_jet.py',
  'tests/src/validation/test_helium_jet.py',
  'docs/validation/supplements/helium_jet_v1/README.md',
  'docs/validation/supplements/helium_jet_v1/protocol.json',
  'docs/validation/supplements/helium_jet_v1/comparison.json',
  'docs/validation/supplements/helium_jet_v1/stations.csv',
  'docs/validation/supplements/helium_jet_v1/profiles.csv',
  'docs/validation/supplements/helium_jet_v1/regions.csv',
  'docs/validation/supplements/sandia_coflow_v1/README.md',
  'docs/validation/supplements/sandia_coflow_v1/protocol.json',
  'docs/validation/supplements/sandia_coflow_v1/comparison.json',
  'docs/coverage/gas.html',
  'docs/coverage/gas_cases_v1.csv',
  'docs/coverage/gas_regions_v1.csv',
  'docs/coverage/gas_pressure_v1.csv',
  'docs/coverage/gas_cells_v1.csv',
  'docs/coverage/gas_density_v1.csv',
  'scripts/coverage_shapes.py',
  'tests/src/validation/test_plume_shapes.py',
  'docs/coverage/shapes.html',
  'docs/coverage/shapes_cases_v1.csv',
  'docs/coverage/shapes_regions_v1.csv',
  'docs/coverage/shapes_pressure_v1.csv',
  'docs/coverage/shapes_cells_v1.csv',
  'docs/coverage/shapes_density_v1.csv',
  'scripts/coverage_turn_shapes.py',
  'tests/src/validation/test_turn_shapes.py',
  'docs/coverage/turn_shapes.html',
  'docs/coverage/turn_shapes_cases_v1.csv',
  'docs/coverage/turn_shapes_regions_v1.csv',
  'docs/coverage/turn_shapes_grids_v1.csv',
  'scripts/coverage_sonic_shapes.py',
  'tests/src/validation/test_sonic_shapes.py',
  'docs/coverage/sonic_shapes.html',
  'docs/coverage/sonic_shapes_cases_v1.csv',
  'docs/coverage/sonic_shapes_regions_v1.csv',
  'docs/coverage/sonic_shapes_pressure_v1.csv',
  'docs/coverage/sonic_shapes_cells_v1.csv',
  'scripts/pack_plume_guide.py',
  'scripts/pack_plume_guide.html',
  'scripts/pack_axial_sizes.py',
  'tests/src/validation/test_plume_overview.py',
  'scripts/pack_plume_overview.py',
  'scripts/pack_plume_overview.html',
  'scripts/portable_navigation.html',
  'tests/src/validation/test_portable_plumes.py',
  'scripts/coverage_pressure_limits.py',
  'scripts/coverage_pressure_limits.html',
  'tests/src/validation/test_pressure_limits.py',
  'docs/coverage/pressure_limits_v1.csv',
  'docs/coverage/pressure_limits.html',
  'tests/src/validation/test_coverage_resolution.py',
  'docs/coverage/size_checks_v1.csv',
  'tests/src/validation/test_sonic_starts.py',
  'docs/coverage/sonic.html',
  'docs/coverage/sonic_v1.csv',
  'docs/coverage/sonic_regions_v1.csv',
  'scripts/validate_sonic_spacing.py',
  'scripts/validate_sonic_face.py',
  'scripts/coverage_sonic_face.py',
  'scripts/coverage_sonic_face.html',
  'tests/src/validation/test_sonic_face.py',
  'docs/coverage/sonic_face.html',
  'docs/coverage/sonic_face_v1.csv',
  'docs/coverage/sonic_face_meshes_v1.json',
  'docs/validation/supplements/sonic_face_v1/README.md',
  'docs/validation/supplements/sonic_face_v1/guide.json',
  'docs/validation/supplements/sonic_face_v1/protocol.json',
  'docs/validation/supplements/sonic_face_v1/fields.json',
  'docs/validation/supplements/sonic_face_v1/trials.csv',
  'docs/validation/supplements/sonic_face_v1/regions.csv',
  'docs/validation/supplements/sonic_face_v1/handoffs.csv',
  'docs/validation/supplements/sonic_face_v1/comparison.json',
  'scripts/validate_core_shrinkage.py',
  'scripts/digitize_nasa_tm_84521_nozzles.py',
  'scripts/coverage_shrinkage.html',
  'tests/src/validation/test_core_shrinkage.py',
  'docs/coverage/shrinkage.html',
  'docs/validation/supplements/core_shrinkage_v1/README.md',
  'docs/validation/supplements/core_shrinkage_v1/protocol.json',
  'docs/validation/supplements/core_shrinkage_v1/observations.json',
  'docs/validation/supplements/core_shrinkage_v1/pressure_trials.csv',
  'docs/validation/supplements/core_shrinkage_v1/pressure_scores.csv',
  'docs/validation/supplements/core_shrinkage_v1/spacing_predictions.csv',
  'docs/validation/supplements/core_shrinkage_v1/geometry.csv',
  'docs/validation/supplements/core_shrinkage_v1/comparison.json',
  'docs/validation/supplements/mercier_sonic_spacing_v1/README.md',
  'docs/validation/supplements/mercier_sonic_spacing_v1/protocol.json',
  'docs/validation/supplements/mercier_sonic_spacing_v1/predictions.csv',
  'docs/validation/supplements/mercier_sonic_spacing_v1/comparison.json',
  'scripts/coverage_bends.py',
  'tests/src/validation/test_bend_control.py',
  'docs/coverage/bend_limits.html',
  'docs/coverage/bend_limits_v1.csv',
  'scripts/coverage_expansion.py',
  'scripts/validate_free_expansion.py',
  'scripts/coverage_expansion_reference.html',
  'scripts/coverage_angular.py',
  'tests/src/validation/test_angular_expansion.py',
  'docs/coverage/angular.html',
  'docs/coverage/angular_v1.csv',
  'docs/coverage/expansion_reference.html',
  'docs/coverage/expansion_reference_v1.csv',
  'docs/validation/supplements/ashkenas_sherman_free_expansion_v1/README.md',
  'docs/validation/supplements/ashkenas_sherman_free_expansion_v1/protocol.json',
  'docs/validation/supplements/ashkenas_sherman_free_expansion_v1/markers.json',
  'docs/validation/supplements/ashkenas_sherman_free_expansion_v1/observations.csv',
  'docs/validation/supplements/ashkenas_sherman_free_expansion_v1/uniform.json',
  'docs/validation/supplements/ashkenas_sherman_free_expansion_v1/angular.json',
  'docs/coverage/expansion_v1.csv',
  'docs/coverage/expansion.html',
  'tests/src/validation/test_expansion_windows.py',
  'docs/coverage/wind_limits_v1.csv',
  'docs/coverage/wind_limits.html',
  'docs/coverage/full.html',
  'docs/coverage/full_plumes_v1.csv',
  'docs/coverage/full_regions_v1.csv',
  'docs/coverage/full_sensitivity_v1.csv',
  'scripts/digitize_nasa_tm_84521_series.py',
  'scripts/coverage_pressure.html',
  'scripts/validate_scalar_spreading.py',
  'tests/src/validation/test_scalar_spreading.py',
  'docs/validation/supplements/dowling_round_jets_v1/protocol.json',
  'docs/validation/supplements/dowling_round_jets_v1/comparison.json',
  'docs/validation/supplements/dowling_round_jets_v1/README.md',
  'scripts/validate_mixing_profiles.py',
  'scripts/coverage_mixing.html',
  'tests/src/validation/test_mixing_profiles.py',
  'docs/validation/nasa_eggers_mach222_validation_candidate_v1.json',
  'docs/validation/nasa_thx5_mach2_2001_validation_v1.json',
  'docs/validation/supplements/nasa_eggers_mach222_axisymmetric_v1.zip',
  'docs/validation/supplements/nasa_thx5_smc020_2001_v1.zip',
  'docs/coverage/mixing.html',
  'scripts/digitize_zaman_jets.py',
  'scripts/validate_annular_modes.py',
  'tests/src/validation/test_annular_modes.py',
  'docs/coverage/annular_modes_v1.csv',
  'docs/validation/supplements/annular_modes_v1/README.md',
  'scripts/validate_plume_handoffs.py',
  'tests/src/validation/test_plume_handoffs.py',
  'docs/coverage/train_balance_v1.csv',
  'docs/coverage/sonic_balance_v1.csv',
  'scripts/coverage_fine_pressure.py',
  'tests/src/validation/test_fine_pressure.py',
  'docs/coverage/fine_pressure_v1.csv',
  'scripts/coverage_decay.py',
  'scripts/validate_decay_coupling.py',
  'tests/src/validation/test_pressure_decay.py',
  'docs/coverage/decay_cycles_v1.csv',
  'docs/coverage/decay_limits_v1.csv',
  'docs/coverage/decay_coupled_v1.csv',
  'scripts/coverage_refined.py',
  'tests/src/validation/test_refined_plumes.py',
  'docs/coverage/plume_estimates_v1.csv',
  'docs/coverage/refined_fields_v1.json',
  'docs/coverage/refined_mixing_v1.csv',
  'docs/coverage/refined_shear_v1.csv',
  'docs/coverage/refined_regions_v1.csv',
  'scripts/export_plume_regions.py',
  'tests/src/validation/test_region_archive.py',
  'scripts/extract_thx5_survey.py',
  'scripts/validate_thx5_survey.py',
  'scripts/coverage_thx5.html',
  'tests/src/validation/test_thx5_survey.py',
  'docs/coverage/thx5.html',
  'docs/validation/supplements/nasa_thx5_survey_v1/README.md',
  'docs/validation/supplements/nasa_thx5_survey_v1/protocol.json',
  'docs/validation/supplements/nasa_thx5_survey_v1/observations.json',
  'docs/validation/supplements/nasa_thx5_survey_v1/raman.csv',
  'docs/validation/supplements/nasa_thx5_survey_v1/velocity.csv',
  'docs/validation/supplements/nasa_thx5_survey_v1/comparison.json',
  'scripts/mixed_trials.py',
  'scripts/validate_mixed_start.py',
  'scripts/coverage_mixed_check.html',
  'tests/src/validation/test_mixed_trials.py',
  'docs/coverage/mixed.html',
  'docs/validation/supplements/mixed_start_v1/README.md',
  'docs/validation/supplements/mixed_start_v1/protocol.json',
  'docs/validation/supplements/mixed_start_v1/comparison.json',
  'docs/validation/supplements/mixed_start_v1/sensitivity.csv',
  'scripts/validate_zaman_jets.py',
  'scripts/coverage_round_jets.html',
  'tests/src/validation/test_zaman_jets.py',
  'docs/coverage/round_jets.html',
  'docs/validation/supplements/zaman_round_jets_v1/README.md',
  'docs/validation/supplements/zaman_round_jets_v1/protocol.json',
  'docs/validation/supplements/zaman_round_jets_v1/observations.csv',
  'docs/validation/supplements/zaman_round_jets_v1/comparison.json',
  'scripts/digitize_su_crosswind.py',
  'scripts/validate_wind_dilution.py',
  'scripts/coverage_wind_dilution.html',
  'tests/src/validation/test_wind_dilution.py',
  'docs/coverage/wind_dilution.html',
  'docs/validation/supplements/su_mungal_crosswind_v1/README.md',
  'docs/validation/supplements/su_mungal_crosswind_v1/protocol.json',
  'docs/validation/supplements/su_mungal_crosswind_v1/trajectory.csv',
  'docs/validation/supplements/su_mungal_crosswind_v1/width.csv',
  'docs/validation/supplements/su_mungal_crosswind_v1/concentration.csv',
  'docs/validation/supplements/su_mungal_crosswind_v1/comparison.json',
  'scripts/validate_crosswind.py',
  'scripts/validate_sonic_crosswind.py',
  'scripts/coverage_crosswind.html',
  'tests/src/validation/test_crosswind_profiles.py',
  'docs/coverage/crosswind.html',
  'docs/validation/supplements/nasa_tp_1506_crosswind_v1/README.md',
  'docs/validation/supplements/nasa_tp_1506_crosswind_v1/protocol.json',
  'docs/validation/supplements/nasa_tp_1506_crosswind_v1/observations.csv',
  'docs/validation/supplements/nasa_tp_1506_crosswind_v1/comparison.json',
  'docs/validation/supplements/nasa_tm_20210024918_trajectory_v1/README.md',
  'docs/validation/supplements/nasa_tm_20210024918_trajectory_v1/protocol.json',
  'docs/validation/supplements/nasa_tm_20210024918_trajectory_v1/observations.csv',
  'docs/validation/supplements/nasa_tm_20210024918_trajectory_v1/comparison.json',
  'docs/validation/supplements/full_plume_mixing_v1/README.md',
  'docs/validation/supplements/full_plume_mixing_v1/protocol.json',
  'docs/validation/supplements/full_plume_mixing_v1/comparison.json',
  'docs/coverage/pressure.html',
  'scripts/digitize_nasa_tm_84521_centerline.py',
  'tests/src/validation/test_nasa_tm_pressure.py',
  'docs/validation/supplements/nasa_tm_84521_mach2_series_v1/protocol.json',
  'docs/validation/supplements/nasa_tm_84521_mach2_series_v1/observations.json',
  'docs/validation/supplements/nasa_tm_84521_mach2_series_v1/comparison.json',
  'src/exhaust_plume/products/coverage_train.html',
  'src/exhaust_plume/products/coverage_full.html',
  'src/exhaust_plume/products/plume_parts.html',
  'src/exhaust_plume/products/plume_width.html',
  'src/exhaust_plume/products/plume_pair.html',
  'tests/src/models/plume/test_full_plume.py',
  'tests/src/models/plume/test_pressure_transfer.py',
  'tests/src/models/plume/test_scalar_profile.py',
  'tests/src/products/test_full_regions.py',
  'tests/src/products/test_visual_pair.py',
  'tests/src/products/test_plume_concentration.py',
  'tests/src/products/test_plume_inventory.py',
  'tests/src/products/test_plume_thresholds.py',
  'tests/src/products/test_plume_gas.py',
  'tests/src/products/test_plume_cells.py',
  'tests/src/products/test_plume_parts.py',
  'tests/src/models/shock_train/test_annular.py',
  'tests/src/models/shock_train/test_mixed_start.py',
  'docs/coverage/train.html',
  'docs/coverage/train_march_v1.csv',
  'docs/coverage/train_cycles_v1.csv',
  'docs/coverage/train_sensitivity_v1.csv',
  'docs/coverage/train_refinement_v1.csv',
  'scripts/validate_cj_uej_component.py',
  'scripts/validate_shock_train_component.py',
  'docs/validation/shock_train_component_validation_v1.json',
  'docs/coverage/train_handoffs_v1.csv',
  'docs/coverage/train_cutoffs_v1.csv',
  'scripts/validate_moc_primitives.py',
  'scripts/validate_external_corpus_alignment.py',
  'scripts/verify_validation_corpus.py',
  'tests/fixtures/physics/first_mvp_regression_v1.json',
  'tests/fixtures/legacy_baseline/reflected_boundary.json',
  'docs/solver_fidelity_matrix_v1.json',
  'docs/validation/operator_semantic_crosswalk_v1.json',
  'tests/src/validation/test_coverage_matrix.py',
  'tests/src/validation/test_moc_euler_entropy_characteristic_field.py',
  'tests/src/models/moc/test_first_cell_free_boundary.py',
  'docs/coverage/first_cell_v1.csv',
  'docs/coverage/reflected_balance_v1.csv',
)
PRODUCT_EXAMPLE_ASSETS = (
  'visual_asset_v1.json',
  'visual_regions_v1.json',
  'visual_washed_v1.json',
  'visual_train_v1.json',
  'visual_full_v1.json',
  'visual_mixed_v1.json',
  'visual_sonic_face_v1.json',
  'signature_asset_v1.json',
  'signature_request_v1.json',
  'signature_time_asset_v1.json',
  'signature_time_request_v1.json',
)


def _local_markdown_targets(name: str, content: str) -> set[str]:
  """Resolve inline local links relative to their Markdown document."""
  return {
    posixpath.normpath(posixpath.join(posixpath.dirname(name), destination.split('#', 1)[0]))
    for destination in re.findall(r'\[[^\]]*\]\(([^ )]+)(?:\s+[^)]*)?\)', content)
    if '://' not in destination and not destination.startswith(('#', 'mailto:'))
  }
####
REQUIRED_WHEEL_MODULES = (
  'exhaust_plume/products/_export_staging.py',
  'exhaust_plume/products/_visual_regions.py',
  'exhaust_plume/products/_region_geometry.py',
  'exhaust_plume/products/region_partition.py',
  'exhaust_plume/products/coverage_regions.html',
  'exhaust_plume/products/coverage_washed.html',
  'exhaust_plume/products/washed_regions.py',
  'exhaust_plume/products/_visual_washed.py',
  'exhaust_plume/products/coverage_train.html',
  'exhaust_plume/products/_visual_train.py',
  'exhaust_plume/products/coverage_full.html',
  'exhaust_plume/products/plume_parts.html',
  'exhaust_plume/products/plume_width.html',
  'exhaust_plume/products/plume_pair.html',
  'exhaust_plume/products/_full_mesh.py',
  'exhaust_plume/products/_plume_parts.py',
  'exhaust_plume/products/_visual_full.py',
  'exhaust_plume/products/_visual_pair.py',
  'exhaust_plume/products/full_regions.py',
  'exhaust_plume/products/plume_concentration.py',
  'exhaust_plume/products/plume_inventory.py',
  'exhaust_plume/products/plume_thresholds.py',
  'exhaust_plume/products/_gas_components.py',
  'exhaust_plume/products/_gas_mesh.py',
  'exhaust_plume/products/plume_gas.py',
  'exhaust_plume/products/plume_cells.py',
  'exhaust_plume/models/plume/full_source.py',
  'exhaust_plume/models/plume/forward_limits.py',
  'exhaust_plume/models/plume/counterflow.py',
  'exhaust_plume/models/plume/full_core.py',
  'exhaust_plume/models/plume/full_expansion.py',
  'exhaust_plume/models/plume/full_plume.py',
  'exhaust_plume/models/plume/pressure_transfer.py',
  'exhaust_plume/models/plume/scalar_profile.py',
  'exhaust_plume/models/shock_train/annular.py',
  'exhaust_plume/models/shock_train/mixed.py',
  'exhaust_plume/products/visual_cli.py',
  'exhaust_plume/products/signature_cli.py',
  'exhaust_plume/validation/cli.py',
)


def verify_wheel_contents(path: Path) -> bytes:
  """Verify this project's wheel inventory and return its package metadata."""
  with ZipFile(path) as archive:
    entries = archive.infolist()
    if any(
      '\\' in entry.filename or S_ISLNK(entry.external_attr >> 16)
      or entry.filename.startswith('/')
      or ':' in entry.filename.split('/')[0]
      or any(part in ('', '.', '..') for part in entry.filename.rstrip('/').split('/'))
      for entry in entries
    ):
      raise ValueError('unsafe wheel entry')
    ####
    names = [entry.filename for entry in entries if not entry.is_dir()]
    if len(names) != len(set(names)) or any(
      any(part in ('', '.', '..') for part in name.split('/')) for name in names
    ):
      raise ValueError('duplicate or unsafe wheel paths')
    ####
    if archive.testzip() is not None:
      raise ValueError('wheel CRC mismatch')
    ####
    metadata = [name for name in names if name.endswith('.dist-info/METADATA')]
    if len(metadata) != 1 or 'exhaust_plume/__init__.py' not in names:
      raise ValueError('wheel lacks unique metadata or the package')
    ####
    missing = sorted(set(REQUIRED_WHEEL_MODULES) - set(names))
    if missing:
      raise ValueError(f'wheel lacks required product modules: {missing}')
    ####
    prefix = metadata[0].removesuffix('METADATA')
    record = prefix + 'RECORD'
    if prefix + 'WHEEL' not in names or record not in names:
      raise ValueError('wheel lacks WHEEL or RECORD')
    ####
    entry_points = prefix + 'entry_points.txt'
    if entry_points not in names:
      raise ValueError('wheel lacks console entry points')
    ####
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = lambda optionstr: optionstr  # Console script names are case sensitive.
    try:
      parser.read_string(archive.read(entry_points).decode('utf-8'))
    except (UnicodeError, configparser.Error) as error:
      raise ValueError('invalid wheel entry points') from error
    ####
    scripts = dict(parser['console_scripts']) if parser.has_section('console_scripts') else {}
    if scripts != REQUIRED_CONSOLE_SCRIPTS:
      raise ValueError('wheel console entry points differ from the product contract')
    ####
    rows = csv.reader(io.StringIO(archive.read(record).decode('utf-8'), newline=''))
    seen: set[str] = set()
    for row in rows:
      if len(row) != 3:
        raise ValueError('invalid wheel RECORD row')
      ####
      name, digest, size = row
      if name in seen or name not in names:
        raise ValueError('duplicate or missing wheel RECORD entry')
      ####
      seen.add(name)
      if name == record:
        if digest or size:
          raise ValueError('wheel RECORD must not hash itself')
        ####
        continue
      ####
      data = archive.read(name)
      expected = 'sha256=' + base64.urlsafe_b64encode(sha256(data).digest()).rstrip(b'=').decode('ascii')
      if digest != expected or size != str(len(data)):
        raise ValueError(f'wheel RECORD mismatch: {name}')
      ####
    ####
    if seen != set(names):
      raise ValueError('wheel RECORD inventory differs from archive')
    ####
    return archive.read(metadata[0])
  ####
####


def verify_source_contract_assets(archive_path: Path) -> None:
  """Verify the source distribution carries the published contract files."""
  with tarfile.open(archive_path, 'r:gz') as archive:
    files: dict[str, tarfile.TarInfo] = {}
    roots: set[str] = set()
    for member in archive.getmembers():
      parts = member.name.split('/')
      if (
        not parts or '\\' in member.name or ':' in parts[0]
        or any(part in ('', '.', '..') for part in parts)
      ):
        raise ValueError(f'unsafe source distribution path: {member.name}')
      ####
      roots.add(parts[0])
      if len(roots) != 1:
        raise ValueError('source distribution must have one package root')
      ####
      if member.isdir():
        continue
      ####
      if not member.isfile() or len(parts) < 2:
        raise ValueError(f'unsupported source distribution entry: {member.name}')
      ####
      name = '/'.join(parts[1:])
      if name in files:
        raise ValueError(f'duplicate source distribution entry: {name}')
      ####
      files[name] = member
    ####
    manifest_member = files.get('schemas/public_contract_manifest_v1.json')
    if manifest_member is None:
      raise ValueError('source distribution lacks the public contract manifest')
    ####
    stream = archive.extractfile(manifest_member)
    if stream is None:
      raise ValueError('source distribution contract manifest is unreadable')
    ####
    with stream:
      manifest = json.load(stream)
    ####
    if not isinstance(manifest, dict):
      raise ValueError('source contract manifest must be an object')
    ####
    guide = files.get('docs/product_mvp.md')
    if guide is None:
      raise ValueError('source distribution lacks the product MVP guide')
    ####
    guide_stream = archive.extractfile(guide)
    if guide_stream is None:
      raise ValueError('source product MVP guide is unreadable')
    ####
    with guide_stream:
      guide_content = guide_stream.read().decode('utf-8')
      if not guide_content.strip():
        raise ValueError('source product MVP guide is empty')
      ####
    ####
    missing = sorted(_local_markdown_targets('docs/product_mvp.md', guide_content) - files.keys())
    if missing:
      raise ValueError(f'source product MVP guide references missing file: {missing[0]}')
    ####
    for name in PRODUCT_GUIDE_LINKED_DOCS:
      member = files.get(name)
      if member is None:
        raise ValueError(f'source distribution lacks linked product document: {name}')
      ####
      stream = archive.extractfile(member)
      if stream is None:
        raise ValueError(f'unreadable linked product document: {name}')
      ####
      with stream:
        content = stream.read().decode('utf-8')
        if not content.strip():
          raise ValueError(f'empty linked product document: {name}')
        ####
      ####
      if name in ('docs/product_suite_master_plan_v1.md', 'docs/full_plumes.md', 'docs/mixed_pressure.md'):
        missing = sorted(_local_markdown_targets(name, content) - files.keys())
        if missing:
          raise ValueError(f'linked product document {name} references missing file: {missing[0]}')
        ####
      ####
    ####
    # The documentation index is an entry point in the source distribution.
    index_member = files.get('docs/README.md')
    if index_member is not None:
      index_stream = archive.extractfile(index_member)
      if index_stream is None:
        raise ValueError('source documentation index is unreadable')
      ####
      with index_stream:
        index = index_stream.read().decode('utf-8')
      ####
      for destination in re.findall(r'\[[^\]]*\]\(([^ )]+)(?:\s+[^)]*)?\)', index):
        if '://' in destination or destination.startswith(('#', 'mailto:')):
          continue
        ####
        target = posixpath.normpath(posixpath.join('docs', destination.split('#', 1)[0]))
        if target not in files:
          raise ValueError(f'source documentation index links to missing file: {target}')
        ####
      ####
    ####
    for name in ROADMAP_VERIFICATION_FILES + PUBLIC_ASSET_VERIFICATION_FILES + TOOLING_VERIFICATION_FILES:
      if name not in files:
        raise ValueError(f'source distribution lacks roadmap verification file: {name}')
      ####
    ####
    smoke = files.get('tests/installed_smoke.py')
    if smoke is None:
      raise ValueError('source distribution lacks installed smoke script')
    ####
    smoke_stream = archive.extractfile(smoke)
    if smoke_stream is None:
      raise ValueError('source installed smoke script is unreadable')
    ####
    with smoke_stream:
      if not smoke_stream.read().strip():
        raise ValueError('source installed smoke script is empty')
      ####
    ####
    for name in PRODUCT_EXAMPLE_ASSETS:
      member = files.get(f'fixtures/products/{name}')
      if member is None:
        raise ValueError(f'source distribution lacks product example: {name}')
      ####
      example = archive.extractfile(member)
      if example is None:
        raise ValueError(f'unreadable product example: {name}')
      ####
      with example:
        json.load(example)
      ####
    ####
    # The accepted public manifest stays byte-for-byte frozen. Validate the
    # additive assets against their own manifests in the same archive.
    extra = {'schemas': [], 'fixtures': []}
    extension_name = 'public_contract_extension_manifest_v1.json'
    detector_name = 'fpa_detector_contract_manifest_v1.json'
    for filename in (extension_name, detector_name):
      path = f'schemas/{filename}'
      if path not in files:
        if 'schemas/public_contract_freeze_v1.json' in files:
          raise ValueError(f'source distribution lacks {path}')
        ####
        continue
      ####
      stream = archive.extractfile(files[path])
      if stream is None:
        raise ValueError(f'unreadable source manifest: {filename}')
      ####
      with stream:
        additions = json.load(stream)
      ####
      try:
        if filename == extension_name:
          extra['schemas'].extend(additions['schemas'])
          extra['fixtures'].extend(additions['fixtures'])
          extra['fixtures'].extend(additions['standalone_fixtures'])
          extra['fixtures'].append(additions['ray_uncertainty_extension'])
        else:
          extra['schemas'].append(additions['schema'])
          extra['fixtures'].append(additions['fixture'])
        ####
      except (KeyError, TypeError) as error:
        raise ValueError(f'invalid source manifest: {filename}') from error
      ####
    ####
    for directory, key in (('schemas', 'schemas'), ('fixtures/contracts', 'fixtures')):
      if not isinstance(manifest.get(key), list) or not manifest[key]:
        raise ValueError(f'source contract manifest has no {key}')
      ####
      seen: set[str] = set()
      for record in (*manifest[key], *extra[key]):
        if not isinstance(record, dict):
          raise ValueError('invalid public contract asset record')
        ####
        name = record.get('file')
        digest = record.get('sha256')
        if (not isinstance(name, str) or not name or Path(name).name != name
            or '\\' in name or ':' in name or name in ('.', '..') or name in seen):
          raise ValueError('invalid public contract asset name')
        ####
        if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
          raise ValueError(f'invalid public contract asset digest: {name}')
        ####
        seen.add(name)
        member = files.get(f'{directory}/{name}')
        if member is None:
          raise ValueError(f'source distribution lacks {directory}/{name}')
        ####
        asset = archive.extractfile(member)
        if asset is None:
          raise ValueError(f'unreadable source distribution asset: {name}')
        ####
        with asset:
          if sha256(asset.read()).hexdigest() != digest:
            raise ValueError(f'source distribution asset digest mismatch: {name}')
          ####
        ####
      ####
      archived = {
        name.removeprefix(directory + '/')
        for name in files
        if name.startswith(directory + '/')
      }
      if key == 'schemas':
        archived.discard('public_contract_manifest_v1.json')
        archived.discard('public_contract_freeze_v1.json')
        archived.discard(extension_name)
        archived.discard(detector_name)
      ####
      if archived != seen:
        raise ValueError(f'source distribution {key} inventory differs from the manifest')
      ####
    ####
  ####
####


def verify_package_parity(wheel_path: Path, source_path: Path) -> None:
  """Require identical project package files in the wheel and source archive."""
  with ZipFile(wheel_path) as wheel, tarfile.open(source_path, 'r:gz') as source:
    wheel_files = {
      entry.filename for entry in wheel.infolist()
      if not entry.is_dir() and entry.filename.startswith('exhaust_plume/')
    }
    source_files: dict[str, tarfile.TarInfo] = {}
    for member in source.getmembers():
      parts = member.name.split('/')
      if member.isfile() and len(parts) >= 4 and parts[1:3] == ['src', 'exhaust_plume']:
        name = '/'.join(parts[2:])
        if name in source_files:
          raise ValueError(f'duplicate source package file: {name}')
        ####
        source_files[name] = member
      ####
    ####
    if not wheel_files or wheel_files != source_files.keys():
      raise ValueError('wheel and source package inventories differ')
    ####
    for name, member in source_files.items():
      stream = source.extractfile(member)
      if stream is None:
        raise ValueError(f'unreadable source package file: {name}')
      ####
      with stream:
        if sha256(stream.read()).digest() != sha256(wheel.read(name)).digest():
          raise ValueError(f'wheel and source package bytes differ: {name}')
        ####
      ####
    ####
  ####
####


def verify_distribution_metadata(wheel_metadata: bytes, source_path: Path) -> str:
  """Require matching project identity and dependency metadata in both distributions."""
  with tarfile.open(source_path, 'r:gz') as archive:
    entries = [
      member for member in archive.getmembers()
      if member.isfile() and len(member.name.split('/')) == 2
      and member.name.endswith('/PKG-INFO')
    ]
    if len(entries) != 1:
      raise ValueError('source distribution requires one root package metadata file')
    ####
    stream = archive.extractfile(entries[0])
    if stream is None:
      raise ValueError('source package metadata is unreadable')
    ####
    with stream:
      source_metadata = stream.read()
    ####
  ####
  identities = []
  dependency_metadata = []
  for metadata in (wheel_metadata, source_metadata):
    message = BytesParser().parsebytes(metadata)
    names, versions = message.get_all('Name', []), message.get_all('Version', [])
    if (
      len(names) != 1 or re.sub(r'[-_.]+', '-', names[0]).lower() != 'exhaust-plume'
      or len(versions) != 1 or not versions[0].strip()
    ):
      raise ValueError('invalid distribution package name or version')
    ####
    identities.append(versions[0])
    python_requirements = message.get_all('Requires-Python', [])
    if len(python_requirements) > 1:
      raise ValueError('duplicate Requires-Python metadata')
    ####
    dependency_metadata.append((
      python_requirements, sorted(message.get_all('Requires-Dist', [])),
      sorted(message.get_all('Provides-Extra', [])),
    ))
  ####
  if identities[0] != identities[1]:
    raise ValueError('wheel and source distribution versions differ')
  ####
  if dependency_metadata[0] != dependency_metadata[1]:
    raise ValueError('wheel and source distribution dependency metadata differ')
  ####
  return identities[0]
####


def _file_sha256(path: Path) -> str:
  digest = sha256()
  with path.open('rb') as stream:
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
      digest.update(chunk)
    ####
  ####
  return digest.hexdigest()
####


def _source_state() -> tuple[str | None, bool]:
  """Read the checkout identity and cleanliness for the build record."""
  try:
    head = subprocess.run(
      ['git', '-C', str(ROOT), 'rev-parse', '--verify', 'HEAD'],
      capture_output=True, text=True, check=True,
    ).stdout.strip()
    status = subprocess.run(
      ['git', '-C', str(ROOT), 'status', '--porcelain=v1', '--untracked-files=all'],
      capture_output=True, text=True, check=True,
    ).stdout
  except (OSError, subprocess.CalledProcessError):
    return None, False
  ####
  return head or None, not status
####


def _export_commit(commit: str, destination: Path) -> str:
  """Export a resolved commit without reading files from the working tree."""
  resolved = subprocess.run(
    ['git', '-C', str(ROOT), 'rev-parse', '--verify', '--end-of-options', f'{commit}^{{commit}}'],
    capture_output=True, text=True, check=True,
  ).stdout.strip()
  archive_path = destination.parent / 'source.tar'
  with archive_path.open('wb') as output:
    subprocess.run(
      ['git', '-C', str(ROOT), 'archive', '--format=tar', resolved],
      stdout=output, check=True,
    )
  ####
  destination.mkdir()
  with tarfile.open(archive_path) as archive:
    for member in archive:
      target = destination / member.name
      if not target.resolve().is_relative_to(destination.resolve()):
        raise ValueError('unsafe path in committed archive')
      ####
      if member.isdir():
        target.mkdir(parents=True, exist_ok=True)
      elif member.isfile():
        target.parent.mkdir(parents=True, exist_ok=True)
        stream = archive.extractfile(member)
        if stream is None:
          raise ValueError('unreadable file in committed archive')
        ####
        with stream, target.open('wb') as output:
          shutil.copyfileobj(stream, output)
        ####
        target.chmod(member.mode & 0o777)
      else:
        raise ValueError('unsupported entry in committed archive')
      ####
    ####
  ####
  return resolved
####


def _commit_timestamp(commit: str) -> str:
  """Return the resolved commit's Unix timestamp for reproducible builds."""
  timestamp = subprocess.run(
    ['git', '-C', str(ROOT), 'show', '-s', '--format=%ct', '--end-of-options', commit],
    capture_output=True, text=True, check=True,
  ).stdout.strip()
  if not timestamp.isdecimal():
    raise ValueError('commit timestamp is not a nonnegative integer')
  ####
  return timestamp
####


def _normalize_source_archive(path: Path, epoch: int) -> None:
  """Write deterministic source archive metadata without changing file contents."""
  if not 0 <= epoch <= 0xffffffff:
    raise ValueError('source date epoch is outside the gzip timestamp range')
  ####
  temporary = path.with_name(path.name + '.normalized')
  try:
    with tarfile.open(path, 'r:gz') as source, temporary.open('wb') as output:
      with gzip.GzipFile(filename='', mode='wb', fileobj=output, mtime=epoch) as compressed:
        with tarfile.open(fileobj=compressed, mode='w', format=tarfile.PAX_FORMAT) as target:
          for member in sorted(source.getmembers(), key=lambda entry: entry.name):
            if not (member.isfile() or member.isdir()):
              raise ValueError(f'unsupported source archive entry: {member.name}')
            ####
            member.mtime = epoch
            member.uid = member.gid = 0
            member.uname = member.gname = ''
            member.pax_headers = {}
            if member.isfile():
              stream = source.extractfile(member)
              if stream is None:
                raise ValueError(f'unreadable source archive entry: {member.name}')
              ####
              with stream:
                target.addfile(member, stream)
              ####
            else:
              target.addfile(member)
            ####
          ####
        ####
      ####
    ####
    temporary.replace(path)
  finally:
    temporary.unlink(missing_ok=True)
  ####
####


def _venv_python(environment: Path) -> Path:
  """Return the platform-specific Python executable in a virtualenv."""
  if os.name == "nt":
    return environment / "Scripts" / "python.exe"
  ####
  return environment / "bin" / "python"
####


def _stage_product_examples(source_archive: Path, destination: Path) -> None:
  """Copy the packaged examples for the isolated installation smoke test."""
  destination.mkdir(parents=True, exist_ok=True)
  with tarfile.open(source_archive, 'r:gz') as archive:
    members = archive.getmembers()
    for name in PRODUCT_EXAMPLE_ASSETS:
      matches = [member for member in members
                 if member.name.split('/')[1:] == ['fixtures', 'products', name] and member.isfile()]
      if len(matches) != 1:
        raise ValueError(f'source archive lacks unique product example: {name}')
      ####
      stream = archive.extractfile(matches[0])
      if stream is None:
        raise ValueError(f'unreadable product example: {name}')
      ####
      with stream, (destination / name).open('wb') as output:
        shutil.copyfileobj(stream, output)
      ####
    ####
  ####
####


def _stage_installed_smoke(source_archive: Path, destination: Path) -> None:
  """Run the smoke script shipped with the source distribution."""
  with tarfile.open(source_archive, 'r:gz') as archive:
    matches = [member for member in archive.getmembers()
               if member.name.split('/')[1:] == ['tests', 'installed_smoke.py'] and member.isfile()]
    if len(matches) != 1:
      raise ValueError('source archive lacks unique installed smoke script')
    ####
    stream = archive.extractfile(matches[0])
    if stream is None:
      raise ValueError('unreadable installed smoke script')
    ####
    with stream, destination.open('wb') as output:
      shutil.copyfileobj(stream, output)
    ####
  ####
####



def _retain_build_artifacts(
  destination: Path, wheel: Path, source: Path, *, offline: bool,
  source_commit: str | None, source_mode: str, source_date_epoch: str | None,
  clean_source_checkout: bool,
) -> None:
  """Retain checked artifacts and remove our partial output if publication fails."""
  destination.mkdir(parents=True, exist_ok=False)
  try:
    for artifact in (wheel, source):
      shutil.copy2(artifact, destination / artifact.name)
    ####
    record = {
      'wheel': {'filename': wheel.name, 'sha256': _file_sha256(destination / wheel.name)},
      'sdist': {'filename': source.name, 'sha256': _file_sha256(destination / source.name)},
      'installed_smoke': 'passed',
      'offline': offline,
      'source_commit': source_commit,
      'source_mode': source_mode,
      'source_date_epoch': source_date_epoch,
      'clean_source_checkout': clean_source_checkout,
    }
    (destination / 'build-evidence.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
  except BaseException:
    shutil.rmtree(destination)
    raise
  ####
####


def main(argv: list[str] | None = None) -> int:
  """Build a source distribution, install its wheel, and run the smoke test.

  The default path retains isolated build and online dependency-upgrade
  semantics.  ``--offline`` is an explicit reproducibility path for runners
  that already have the build and runtime dependencies installed: it uses
  the current environment's build backend, a system-site-packages venv, and
  no-index/no-deps wheel installation.
  """
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument(
    '--offline',
    action='store_true',
    help='use locally installed build/runtime packages without contacting an index',
  )
  parser.add_argument(
    '--artifacts',
    type=Path,
    help='new directory in which to retain the smoke-checked distributions and digest record',
  )
  parser.add_argument(
    '--source-commit',
    help='build from a Git archive of this commit, excluding working-tree changes',
  )
  arguments = parser.parse_args(argv)
  if arguments.artifacts is not None and arguments.artifacts.exists():
    parser.error('--artifacts must name a directory that does not already exist')
  ####
  environment = os.environ.copy()
  environment.pop("PYTHONPATH", None)
  source_before = _source_state()
  with TemporaryDirectory(prefix="exhaust-plume-wheel-") as temporary:
    root = Path(temporary)
    source_root = ROOT
    source_commit = source_before[0]
    if arguments.source_commit:
      source_root = root / 'source'
      try:
        source_commit = _export_commit(arguments.source_commit, source_root)
        environment['SOURCE_DATE_EPOCH'] = _commit_timestamp(source_commit)
      except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        print(f'cannot export source commit: {exc}', file=sys.stderr)
        return 1
      ####
    ####
    wheel_directory = root / "wheel"
    wheel_directory.mkdir()
    build_command = [
      sys.executable,
      "-m",
      "build",
      "--outdir",
      str(wheel_directory),
    ]
    if arguments.offline:
      build_command.append('--no-isolation')
    ####
    built = subprocess.run(
        build_command,
        cwd=source_root,
        env=environment,
        check=False,
    )
    if built.returncode:
      return built.returncode
    ####
    # The default build frontend constructs the wheel from the source archive.
    # This catches files available in the checkout but missing from the sdist.
    source_archives = tuple(wheel_directory.glob("*.tar.gz"))
    if len(source_archives) != 1:
      print(f"expected one built source distribution, found {len(source_archives)}", file=sys.stderr)
      return 1
    ####
    if 'SOURCE_DATE_EPOCH' in environment:
      try:
        _normalize_source_archive(source_archives[0], int(environment['SOURCE_DATE_EPOCH']))
      except (OSError, ValueError, tarfile.TarError) as error:
        print(f'cannot normalize source distribution: {error}', file=sys.stderr)
        return 1
      ####
    ####
    try:
      verify_source_contract_assets(source_archives[0])
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError) as error:
      print(f'cannot verify source contract assets: {error}', file=sys.stderr)
      return 1
    ####
    wheels = tuple(wheel_directory.glob("*.whl"))
    if len(wheels) != 1:
      print(f"expected one built wheel, found {len(wheels)}", file=sys.stderr)
      return 1
    ####
    try:
      metadata = verify_wheel_contents(wheels[0])
      verify_distribution_metadata(metadata, source_archives[0])
      verify_package_parity(wheels[0], source_archives[0])
    except (OSError, ValueError, UnicodeError, csv.Error, BadZipFile, tarfile.TarError) as error:
      print(f'cannot verify wheel contents: {error}', file=sys.stderr)
      return 1
    ####

    environment_directory = root / "venv"
    venv_command = [sys.executable, "-m", "venv"]
    if arguments.offline:
      venv_command.append('--system-site-packages')
    ####
    venv_command.append(str(environment_directory))
    created = subprocess.run(
        venv_command,
        cwd=ROOT,
        env=environment,
        check=False,
    )
    if created.returncode:
      return created.returncode
    ####
    python = _venv_python(environment_directory)
    install_commands = []
    if not arguments.offline:
      install_commands.append([python, "-m", "pip", "install", "--upgrade", "pip"])
    ####
    wheel_install = [python, "-m", "pip", "install"]
    if arguments.offline:
      # A system-site-packages environment can expose editable installs from
      # unrelated checkouts.  Do not ask pip to uninstall or replace those
      # globally visible distributions while installing this temporary wheel.
      wheel_install.extend(["--no-index", "--no-deps", "--ignore-installed"])
    ####
    wheel_install.append(str(wheels[0]))
    install_commands.append(wheel_install)
    for command in install_commands:
      installed = subprocess.run(command, cwd=ROOT, env=environment, check=False)
      if installed.returncode:
        return installed.returncode
      ####
    ####

    example_root = root / 'packaged-examples'
    try:
      _stage_product_examples(source_archives[0], example_root)
      smoke_script = root / 'installed_smoke.py'
      _stage_installed_smoke(source_archives[0], smoke_script)
    except (OSError, ValueError, tarfile.TarError) as error:
      print(f'cannot stage source examples: {error}', file=sys.stderr)
      return 1
    ####
    smoke = subprocess.run(
        [python, '-I', str(smoke_script)],
        cwd=root,
        env={
          **environment,
          'EXHAUST_SMOKE_EXAMPLE_ROOT': str(example_root),
          'EXHAUST_SMOKE_CHECKOUT_ROOT': str(ROOT),
        },
        check=False,
    )
    if smoke.returncode:
      return smoke.returncode
    ####
    if arguments.artifacts is not None:
      artifacts = arguments.artifacts.resolve()
      try:
        _retain_build_artifacts(
          artifacts, wheels[0], source_archives[0], offline=arguments.offline,
          source_commit=source_commit,
          source_mode='git-archive' if arguments.source_commit else 'working-tree',
          source_date_epoch=environment.get('SOURCE_DATE_EPOCH'),
          clean_source_checkout=(
            bool(arguments.source_commit)
            or (source_before[0] is not None and source_before[1] and _source_state() == source_before)
          ),
        )
      except OSError as error:
        print(f'cannot retain build artifacts: {error}', file=sys.stderr)
        return 1
      ####
    ####
    return 0
  ####
####


if __name__ == "__main__":
  raise SystemExit(main())
####
