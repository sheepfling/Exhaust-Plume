from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import csv
import pytest


REPO_ROOT = Path(__file__).resolve().parents[3]
GENERATOR = REPO_ROOT / 'scripts' / 'generate_whitepaper_figures.py'
EXPECTED_FIGURES = {
  'system-architecture',
  'simple-plume',
  'straight-integral',
  'curved-integral',
  'curved-integral-top-hat-profiles',
  'gray-ray-transfer',
  'ray-support-geometry',
  'planar-geometry-diagnostics',
  'gray-model-signature',
  'table-signature',
  'fpa-operator',
  'moc-component-diagnostic',
  'moc-conservative-residual-history',
  'moc-entropy-continuation-projection-residual',
  'moc-open-characteristic-mesh',
  'shock-train-diagnostic',
  'gas-mixture-nozzle-closure',
  'moc-caustic-shock-remesh',
  'curved-swept-mesh-frame',
}


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()
####


def _manifest_path(path_value: str) -> Path:
  path = Path(path_value)
  return path if path.is_absolute() else REPO_ROOT / path
####


def test_whitepaper_dependency_lock_matches_direct_inputs_and_hashes() -> None:
  requirements = REPO_ROOT / 'docs/whitepaper/requirements.in'
  lock = REPO_ROOT / 'docs/whitepaper/requirements.lock'
  direct_pins: dict[str, str] = {}
  for line in requirements.read_text(encoding='utf-8').splitlines():
    line = line.split('#', maxsplit=1)[0].strip()
    if not line:
      continue
    ####
    match = re.fullmatch(r'([A-Za-z0-9_.-]+)==([^\s;]+)', line)
    assert match is not None, f'unexpected unpinned direct requirement: {line}'
    name, version = match.groups()
    normalized = re.sub(r'[-_.]+', '-', name).lower()
    assert normalized not in direct_pins
    direct_pins[normalized] = version
  ####

  lock_text = lock.read_text(encoding='utf-8')
  assert '--python-version 3.12.3' in lock_text
  assert '--python-platform aarch64-apple-darwin' in lock_text
  locked_pins: dict[str, str] = {}
  hash_counts: dict[str, int] = {}
  current_name: str | None = None
  current_version: str | None = None
  current_hash_count = 0
  for line in lock_text.splitlines():
    match = re.fullmatch(r'([A-Za-z0-9_.-]+)==([^\s\\]+)(?:\s+\\)?', line)
    if match is not None:
      if current_name is not None and current_version is not None:
        locked_pins[current_name] = current_version
        hash_counts[current_name] = current_hash_count
      ####
      name, current_version = match.groups()
      current_name = re.sub(r'[-_.]+', '-', name).lower()
      current_hash_count = 0
    elif line.lstrip().startswith('--hash=sha256:'):
      current_hash_count += 1
    ####
  ####
  if current_name is not None and current_version is not None:
    locked_pins[current_name] = current_version
    hash_counts[current_name] = current_hash_count
  ####

  assert direct_pins
  assert direct_pins.items() <= locked_pins.items()
  assert locked_pins
  assert all(count > 0 for count in hash_counts.values())
####


def test_whitepaper_figure_generation_is_source_bound(tmp_path: Path) -> None:
  output = tmp_path / 'whitepaper-figures'
  env = os.environ.copy()
  # Honor an explicit Matplotlib cache, including prebuilt font lists on
  # headless hosts where macOS font discovery can return no inventory.
  env.setdefault('MPLCONFIGDIR', str(tmp_path / 'matplotlib-cache'))
  subprocess.run(
    [sys.executable, str(GENERATOR), '--output-dir', str(output)],
    cwd=REPO_ROOT,
    env=env,
    check=True,
    capture_output=True,
    text=True,
  )

  manifest_path = output / 'figure_manifest.json'
  manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
  assert manifest['schema'] == 'exhaust-plume.whitepaper.figure-manifest@2'
  lock_path = REPO_ROOT / 'docs/whitepaper/requirements.lock'
  assert manifest['environment']['requirements_lock'] == {
    'path': 'docs/whitepaper/requirements.lock',
    'sha256': _sha256(lock_path),
  }
  for name in ('matplotlib', 'numpy', 'pydantic', 'PyYAML', 'scipy'):
    assert manifest['environment']['dependencies'][name.lower()] == importlib.metadata.version(name)
  ####
  assert any(
    record['path'] == 'docs/whitepaper/requirements.lock' and record['sha256'] == _sha256(lock_path)
    for record in manifest['source_files']
  )
  figures = {record['figure_id']: record for record in manifest['figures']}
  assert set(figures) == EXPECTED_FIGURES
  assert sum(len(record['artifacts']) for record in figures.values()) == 60

  for record in figures.values():
    assert record['input_files']
    assert record['implementation_sources']
    assert record['artifacts']
    assert record['view_spec']
    for source in (*record['input_files'], *record['implementation_sources']):
      source_path = _manifest_path(source['path'])
      assert source_path.is_file()
      assert _sha256(source_path) == source['sha256']
    ####
    for artifact in record['artifacts']:
      artifact_path = _manifest_path(artifact['path'])
      assert artifact_path.is_file()
      assert _sha256(artifact_path) == artifact['sha256']
      if artifact['media_type'] == 'text/csv':
        csv_bytes = artifact_path.read_bytes()
        assert b'\r' not in csv_bytes
        assert csv_bytes.endswith(b'\n')
      ####
    ####
  ####

  simple_plume = figures['simple-plume']
  simple_fixture = json.loads(
    (REPO_ROOT / 'tests/fixtures/legacy_baseline/representative_underexpanded_case.json').read_text(encoding='utf-8'),
  )
  simple_expected = simple_fixture['output_summary']
  assert simple_plume['details']['fixture_source_revision'] == simple_fixture['source_revision']
  assert simple_plume['details']['fixture_package_version'] == simple_expected['package_version']
  assert simple_plume['details']['zone_count'] == simple_expected['zone_count']
  assert simple_plume['details']['zone_types'] == simple_expected['zone_types']
  fixture_comparison = simple_plume['details']['fixture_comparison']
  assert fixture_comparison['zone_count_matches'] is True
  assert fixture_comparison['zone_types_match'] is True
  assert fixture_comparison['terminal_state_expected'] == {
    'last_zone_mach': simple_expected['last_zone_mach'],
    'last_zone_static_pressure_Pa': simple_expected['last_zone_static_pressure_Pa'],
    'last_zone_static_temperature_K': simple_expected['last_zone_static_temperature_K'],
  }
  assert fixture_comparison['terminal_state_matches_at_rtol_1e-12_atol_1e-12'] == {
    'last_zone_mach': False,
    'last_zone_static_pressure_Pa': False,
    'last_zone_static_temperature_K': False,
  }
  assert all(value != 0.0 for value in fixture_comparison['terminal_state_delta'].values())
  assert simple_plume['details']['display_mirrored_across_symmetry_axis'] is True
  assert simple_plume['details']['csv_uses_nonnegative_radius_half_plane'] is True
  assert simple_plume['details']['symmetry_axis_roundoff_snap_tolerance_m'] > 0.0
  simple_csv = next(
    _manifest_path(artifact['path'])
    for artifact in simple_plume['artifacts']
    if artifact['media_type'] == 'text/csv'
  )
  with simple_csv.open(encoding='utf-8', newline='') as stream:
    simple_rows = list(csv.DictReader(stream))
  ####
  assert all(float(row['radius_m']) >= 0.0 for row in simple_rows if row['geometry_valid'] == 'True')
  assert {int(row['zone_index_1']) for row in simple_rows} == set(range(1, simple_expected['zone_count'] + 1))
  assert all('plume_index_1' in row and 'group_index_1' in row for row in simple_rows)

  assert figures['table-signature']['details']['invalid_sample_count'] > 0
  assert 'not accepted' in figures['moc-component-diagnostic']['claim_ceiling'].lower()
  assert 'not accepted' in figures['shock-train-diagnostic']['claim_ceiling'].lower()

  residual_history = figures['moc-conservative-residual-history']
  residual_details = residual_history['details']
  assert residual_details['accepted_update_count'] == 1
  assert residual_details['residual_record_count'] == 1
  assert residual_details['residual_rms_after_1'] < residual_details['residual_rms_before_1']
  assert residual_details['audit_local_consistency_verified'] is False
  assert residual_details['physical_closure_verified'] is False
  assert residual_details['shock_closure_verified'] is False
  assert residual_details['chain_promotion_blocked'] is True
  assert residual_details['production_claim_allowed'] is False
  residual_json = next(
    _manifest_path(artifact['path'])
    for artifact in residual_history['artifacts']
    if artifact['media_type'] == 'application/json'
  )
  residual_data = json.loads(residual_json.read_text(encoding='utf-8'))
  assert residual_data['residual_solver']['status'] == (
    'two-sided-conservative-iteration-limit'
  )
  assert residual_data['independent_audit']['status'] == (
    'two-sided-conservative-residual-audit-iteration-limit'
  )
  assert residual_data['request']['downstream_probe_fraction'] == 1.e-5
  assert residual_data['residuals']['after']['energy']['maximum_absolute_over_tolerance_1'] > 100.
  assert residual_data['independent_audit']['local_consistency_verified'] is False
  assert residual_data['global_solver']['physical_closure_verified'] is False
  assert residual_data['global_solver']['shock_closure_verified'] is False
  assert residual_data['global_solver']['chain_promotion_blocked'] is True
  assert residual_data['global_solver']['production_claim_allowed'] is False
  residual_csv = next(
    _manifest_path(artifact['path'])
    for artifact in residual_history['artifacts']
    if artifact['media_type'] == 'text/csv'
  )
  with residual_csv.open(encoding='utf-8', newline='') as stream:
    residual_rows = list(csv.DictReader(stream))
  ####
  assert len(residual_rows) == 18
  assert {row['state'] for row in residual_rows} == {'before', 'after'}
  assert all(row['audit_local_consistency_verified'] == 'False' for row in residual_rows)
  assert all(row['exact_field_resolve_verified'] == 'True' for row in residual_rows)
  after_displacement = [
    abs(float(row['front_normal_displacement_m']))
    for row in residual_rows
    if row['state'] == 'after'
  ]
  assert max(after_displacement) == pytest.approx(
    residual_details['maximum_absolute_front_normal_displacement_m']
  )

  entropy_refinement = figures['moc-entropy-continuation-projection-residual']
  entropy_details = entropy_refinement['details']
  assert entropy_details['source_continuation_cell_count'] == 7
  assert entropy_details['subdivision_side_counts'] == [1, 4, 12, 16]
  assert entropy_details['projected_cell_counts'] == [7, 112, 1008, 1792]
  assert entropy_details['residual_threshold_pass_flags'] == [False, False, True, True]
  assert entropy_details['residual_nonincreasing_verified'] is True
  assert entropy_details['local_consistency_verified'] is True
  assert entropy_details['internal_characteristic_closure_verified'] is False
  assert entropy_details['physical_closure_verified'] is False
  assert entropy_details['chain_promotion_blocked'] is True
  assert entropy_details['production_claim_allowed'] is False
  entropy_json = next(
    _manifest_path(artifact['path'])
    for artifact in entropy_refinement['artifacts']
    if artifact['media_type'] == 'application/json'
  )
  entropy_data = json.loads(entropy_json.read_text(encoding='utf-8'))
  interpretation = entropy_data['metric_interpretation']
  assert interpretation['dimensionally_coherent'] is False
  assert interpretation['threshold_is_physical_error_bound'] is False
  assert interpretation['barycentric_projection_re_solves_characteristics'] is False
  assert interpretation['observed_convergence_order_claimed'] is False
  assert interpretation['physical_closure_verified'] is False
  assert entropy_data['refinement_ladder']['checks']['residual_nonincreasing_verified'] is True
  entropy_csv = next(
    _manifest_path(artifact['path'])
    for artifact in entropy_refinement['artifacts']
    if artifact['media_type'] == 'text/csv'
  )
  with entropy_csv.open(encoding='utf-8', newline='') as stream:
    entropy_rows = list(csv.DictReader(stream))
  ####
  assert len(entropy_rows) == 4
  assert [int(row['projected_cell_count_1']) for row in entropy_rows] == [7, 112, 1008, 1792]
  assert [row['residual_threshold_verified'] for row in entropy_rows] == [
    'False', 'False', 'True', 'True',
  ]
  assert all(row['physical_closure_verified'] == 'False' for row in entropy_rows)
  assert all(row['chain_promotion_blocked'] == 'True' for row in entropy_rows)

  ray_geometry = figures['ray-support-geometry']
  assert ray_geometry['model_status'] == 'geometry-kernel-only'
  assert ray_geometry['details']['tolerance_is_unit_coherent_error_bound'] is False
  ray_geometry_json = next(
    _manifest_path(artifact['path'])
    for artifact in ray_geometry['artifacts']
    if artifact['media_type'] == 'application/json'
  )
  ray_geometry_data = json.loads(ray_geometry_json.read_text(encoding='utf-8'))
  assert ray_geometry_data['supports']['straight_cylinder']['policy'].startswith('exact finite cylinder')
  assert ray_geometry_data['supports']['curved_capsule_union']['policy'].startswith('conservative union')
  assert ray_geometry_data['tolerance_is_unit_coherent_error_bound'] is False
  ray_geometry_csv = next(
    _manifest_path(artifact['path'])
    for artifact in ray_geometry['artifacts']
    if artifact['media_type'] == 'text/csv'
  )
  with ray_geometry_csv.open(encoding='utf-8', newline='') as stream:
    ray_rows = list(csv.DictReader(stream))
  ####
  straight_rows = {row['ray_id']: row for row in ray_rows if row['support_id'] == 'straight_cylinder'}
  assert float(straight_rows['full-center-chord']['path_length_m']) == pytest.approx(4.0)
  assert float(straight_rows['window-clipped']['path_length_m']) == pytest.approx(2.0)
  assert straight_rows['window-clipped']['window_truncated'] == 'True'
  assert straight_rows['outside-radius-miss']['hit'] == 'False'
  assert straight_rows['outside-radius-miss']['path_length_m'] == ''
  assert ray_geometry['details']['hit_count'] == 4
  assert ray_geometry['details']['window_truncation_count'] == 1

  planar_geometry = figures['planar-geometry-diagnostics']
  assert planar_geometry['details']['ray_statuses'] == {
    'orthogonal-forward-crossing': 'success',
    'intersection-behind-first-ray': 'behind_first_ray',
    'near-parallel-condition-rejection': 'ill_conditioned',
  }
  assert planar_geometry['details']['parabola_statuses'] == {
    'two-forward-roots-smallest-selected': 'success',
    'all-parabola-roots-behind-ray': 'no_forward_root',
  }
  assert planar_geometry['details']['forward_parabola_roots_m'] == [1.0, 5.0]
  assert planar_geometry['details']['selected_forward_root_m'] == 1.0
  assert planar_geometry['details']['polygon_statuses'] == {
    'valid-counterclockwise-square': 'valid',
    'valid-clockwise-square': 'valid',
    'self-intersecting-bowtie': 'self_intersection',
    'duplicate-adjacent-vertex': 'duplicate_vertex',
    'zero-area-collinear': 'zero_area',
  }
  assert planar_geometry['details']['polygon_tolerance_is_unit_coherent_error_bound'] is False
  assert planar_geometry['details']['intersection_residual_is_acceptance_gate'] is False
  planar_json = next(
    _manifest_path(artifact['path'])
    for artifact in planar_geometry['artifacts']
    if artifact['media_type'] == 'application/json'
  )
  planar_data = json.loads(planar_json.read_text(encoding='utf-8'))
  assert planar_data['ray_intersections']['results'][1]['returned_point_m'] is None
  assert planar_data['ray_intersections']['results'][1]['supporting_line_crossing_for_display_only_m'] == [-1.0, 0.0]
  assert planar_data['ray_intersections']['results'][2]['condition_number_1'] > 1.0e10
  assert planar_data['parabola']['results'][0]['root_points_m'] == [[-2.0, 4.0], [2.0, 4.0]]
  assert planar_data['parabola']['results'][1]['returned_point_m'] is None
  assert planar_data['polygons']['tolerance_note'].startswith('The same numeric threshold')
  planar_csv = next(
    _manifest_path(artifact['path'])
    for artifact in planar_geometry['artifacts']
    if artifact['media_type'] == 'text/csv'
  )
  with planar_csv.open(encoding='utf-8', newline='') as stream:
    planar_rows = list(csv.DictReader(stream))
  ####
  assert len(planar_rows) == 10
  assert sum(row['geometry_family'] == 'polygon' for row in planar_rows) == 5
  assert all(row['polygon_tolerance_numeric'] == '' for row in planar_rows if row['geometry_family'] != 'polygon')

  mesh_figure = figures['moc-open-characteristic-mesh']
  assert mesh_figure['details']['shock_curve_drawn'] is False
  assert mesh_figure['details']['reflected_cell_count'] > 0
  mesh_csv = next(
    _manifest_path(artifact['path'])
    for artifact in mesh_figure['artifacts']
    if artifact['media_type'] == 'text/csv'
  )
  with mesh_csv.open(encoding='utf-8', newline='') as stream:
    mesh_rows = list(csv.DictReader(stream))
  ####
  mesh_record_types = {row['record_type'] for row in mesh_rows}
  assert {'fan_cell_vertex', 'reflected_cell_vertex', 'open_free_boundary_vertex'} <= mesh_record_types
  assert all(row['shock_closure_status'] == 'not_assembled' for row in mesh_rows)

  top_hat_figure = figures['curved-integral-top-hat-profiles']
  assert top_hat_figure['details']['top_hat_assumption'] is True
  assert top_hat_figure['details']['chemical_species_resolved'] is False
  assert max(top_hat_figure['details']['balance_residuals_max_relative'].values()) < 1e-10
  profile_csv = next(
    _manifest_path(artifact['path'])
    for artifact in top_hat_figure['artifacts']
    if artifact['media_type'] == 'text/csv'
  )
  with profile_csv.open(encoding='utf-8', newline='') as stream:
    profile_rows = list(csv.DictReader(stream))
  ####
  assert len(profile_rows) == 3 * 81
  for station_id in {row['station_index'] for row in profile_rows}:
    station_rows = [row for row in profile_rows if row['station_index'] == station_id]
    assert len(station_rows) == 81
    for field in (
      'speed_mps',
      'temperature_K',
      'density_kgpm3',
      'exhaust_origin_mass_fraction_1',
    ):
      assert len({row[field] for row in station_rows}) == 1
    ####
  ####

  gas_nozzle = figures['gas-mixture-nozzle-closure']
  assert gas_nozzle['details']['nozzle_geometry_case_count'] == 12
  assert gas_nozzle['details']['area_mach_round_trip_count'] == 5
  assert gas_nozzle['details']['frozen_mixture_is_nozzle_gas'] is False
  assert gas_nozzle['details']['reactions_enabled'] is False
  assert gas_nozzle['details']['production_claim_allowed'] is False
  assert gas_nozzle['details']['max_absolute_area_ratio_residual_1'] < 1e-8
  assert gas_nozzle['details']['max_absolute_relative_mass_flow_residual_1'] < 2e-8
  gas_nozzle_json = next(
    _manifest_path(artifact['path'])
    for artifact in gas_nozzle['artifacts']
    if artifact['media_type'] == 'application/json'
  )
  gas_nozzle_data = json.loads(gas_nozzle_json.read_text(encoding='utf-8'))
  assert gas_nozzle_data['frozen_mixture']['state_validation'] == (
    'normalized-composition-and-ideal-gas-identities-verified'
  )
  assert abs(gas_nozzle_data['frozen_mixture']['enthalpy_inverse_residual_K']) <= 1e-7
  assert gas_nozzle_data['nozzle']['curve_sample_count'] == 1560
  assert gas_nozzle_data['nozzle']['branch'] == 'supersonic'
  assert 'not passed into' in gas_nozzle_data['model_lane_separation']
  gas_nozzle_csv = next(
    _manifest_path(artifact['path'])
    for artifact in gas_nozzle['artifacts']
    if artifact['media_type'] == 'text/csv'
    and artifact['path'].endswith('_nozzle.csv')
  )
  with gas_nozzle_csv.open(encoding='utf-8', newline='') as stream:
    gas_nozzle_rows = list(csv.DictReader(stream))
  ####
  gas_nozzle_record_counts = {
    kind: sum(row['record_type'] == kind for row in gas_nozzle_rows)
    for kind in {row['record_type'] for row in gas_nozzle_rows}
  }
  assert gas_nozzle_record_counts == {
    'geometry-test-case': 12,
    'area-mach-round-trip-test': 5,
    'subsonic-curve': 660,
    'supersonic-curve': 900,
  }

  caustic = figures['moc-caustic-shock-remesh']
  caustic_details = caustic['details']
  assert caustic_details['event_status'] == 'caustic_detected'
  assert caustic_details['crossing_edge_indices'] == [[1, 3]]
  assert caustic_details['selected_edge_index'] == 1
  assert caustic_details['downstream_invariant_family'] == 'C+'
  assert caustic_details['attached_shock_branch'] == 'weak'
  assert caustic_details['shock_point_count'] == 0
  assert caustic_details['failed_sample_index'] == 0
  assert caustic_details['shock_tangent_radial_component'] == pytest.approx(.4006928252)
  assert caustic_details['post_shock_cell_count'] == 0
  assert caustic_details['terminal_downstream_mach_1'] is None
  assert caustic_details['event_seam_verified'] is True
  assert caustic_details['shock_prefix_verified'] is False
  assert caustic_details['downstream_zone_verified'] is False
  assert caustic_details['terminal_verified'] is False
  assert caustic_details['mesh_forms_closed_zone'] is False
  assert caustic_details['physical_closure_verified'] is False
  assert caustic_details['chain_promotion_blocked'] is True
  assert caustic_details['simple_wave_is_imposed_boundary_model'] is True
  assert caustic_details['test_reference_handoff_sample_count'] == 3
  caustic_json = next(
    _manifest_path(artifact['path'])
    for artifact in caustic['artifacts']
    if artifact['media_type'] == 'application/json'
  )
  caustic_data = json.loads(caustic_json.read_text(encoding='utf-8'))
  assert len(caustic_data['caustic_event']['one_sided_states']) == 2
  assert {row['family'] for row in caustic_data['caustic_event']['one_sided_states']} == {'C-'}
  assert caustic_data['result']['status'] == 'simple_wave_shock_failure'
  shock = caustic_data['result']['shock']
  assert shock['status'] == 'geometry_failure'
  geometry = shock['geometry_failure']
  assert geometry['sample_index'] == 0
  assert geometry['point_m'] == caustic_data['caustic_event']['crossing_point_m']
  assert geometry['shock_tangent_angle_rad'] == pytest.approx(geometry['upstream_theta_rad'] + geometry['beta_rad'])
  assert geometry['shock_tangent_y_component'] == caustic_details['shock_tangent_radial_component']
  assert caustic_data['post_shock_zone'] is None
  assert caustic_data['result']['chain_termination_decision']['reason'] == 'solver-error'
  assert caustic_data['result']['physical_closure_verified'] is False
  caustic_geometry_csv = next(
    _manifest_path(artifact['path'])
    for artifact in caustic['artifacts']
    if artifact['media_type'] == 'text/csv'
    and artifact['path'].endswith('_geometry.csv')
  )
  with caustic_geometry_csv.open(encoding='utf-8', newline='') as stream:
    caustic_geometry_rows = list(csv.DictReader(stream))
  ####
  assert sum(row['record_type'] == 'source_cell_vertex' for row in caustic_geometry_rows) == 4
  assert sum(row['record_type'] == 'crossing_edge_endpoint' for row in caustic_geometry_rows) == 4
  assert sum(row['record_type'] == 'one_sided_event_state' for row in caustic_geometry_rows) == 2
  caustic_remesh_csv = next(
    _manifest_path(artifact['path'])
    for artifact in caustic['artifacts']
    if artifact['media_type'] == 'text/csv'
    and artifact['path'].endswith('moc_caustic_shock_remesh.csv')
  )
  with caustic_remesh_csv.open(encoding='utf-8', newline='') as stream:
    caustic_remesh_rows = list(csv.DictReader(stream))
  ####
  assert [row['record_type'] for row in caustic_remesh_rows] == ['rejected_tangent'] + ['test_reference_handoff']*3
  tangent = caustic_remesh_rows[0]
  assert float(tangent['shock_tangent_radial_component']) == geometry['shock_tangent_y_component']
  assert float(tangent['shock_tangent_rad']) == geometry['shock_tangent_angle_rad']
  assert [float(row['x_m']) for row in caustic_remesh_rows[1:]] == [.5, .6, .7]

  swept = figures['curved-swept-mesh-frame']
  swept_details = swept['details']
  assert swept_details['case_id'] == 'test-derived-curved-plume-swept-mesh-frame-v1'
  assert swept_details['station_count'] == 31
  assert swept_details['ring_vertex_count'] == 12
  assert swept_details['vertex_count'] == 372
  assert swept_details['triangle_count'] == 720
  assert swept_details['cap_ends'] is False
  assert swept_details['face_indices_valid'] is True
  assert swept_details['minimum_triangle_area_m2'] > 0.0
  assert swept_details['maximum_absolute_ring_radius_error_m'] < 2.e-13
  assert swept_details['maximum_absolute_ring_tangent_projection_m'] < 2.e-13
  assert swept_details['maximum_frame_orthogonality_residual_1'] < 2.e-13
  assert swept_details['maximum_frame_unit_length_residual_1'] < 2.e-13
  assert swept_details['sampled_mesh_geometry_checks_pass'] is True
  assert swept_details['continuous_surface_topology_verified'] is False
  assert swept_details['fluid_field_validated'] is False
  assert swept_details['radiometric_claim'] is False
  swept_tables = {
    name: next(
      _manifest_path(artifact['path'])
      for artifact in swept['artifacts']
      if artifact['media_type'] == 'text/csv' and artifact['path'].endswith(name)
    )
    for name in (
      'curved_swept_mesh_frames.csv',
      'curved_swept_mesh_vertices.csv',
      'curved_swept_mesh_faces.csv',
    )
  }
  with swept_tables['curved_swept_mesh_frames.csv'].open(encoding='utf-8', newline='') as stream:
    swept_frame_rows = list(csv.DictReader(stream))
  ####
  with swept_tables['curved_swept_mesh_vertices.csv'].open(encoding='utf-8', newline='') as stream:
    swept_vertex_rows = list(csv.DictReader(stream))
  ####
  with swept_tables['curved_swept_mesh_faces.csv'].open(encoding='utf-8', newline='') as stream:
    swept_face_rows = list(csv.DictReader(stream))
  ####
  assert len(swept_frame_rows) == 31
  assert len(swept_vertex_rows) == 372
  assert len(swept_face_rows) == 720
  assert all(int(row[f'vertex_{index}']) < 372 for row in swept_face_rows for index in range(3))
####


def test_manifest_captures_git_state_before_writing_into_clean_checkout(
  tmp_path: Path,
  monkeypatch,
) -> None:
  repo = tmp_path / 'snapshot'
  repo.mkdir()
  (repo / 'tracked.txt').write_text('clean source snapshot\n', encoding='utf-8')
  (repo / 'src').symlink_to(REPO_ROOT / 'src', target_is_directory=True)
  subprocess.run(['git', 'init', '-q', str(repo)], check=True)
  subprocess.run(['git', 'add', 'tracked.txt'], cwd=repo, check=True)
  subprocess.run(['git', 'add', 'src'], cwd=repo, check=True)
  subprocess.run(
    [
      'git',
      '-c',
      'user.name=Whitepaper Test',
      '-c',
      'user.email=whitepaper-test@example.invalid',
      'commit',
      '-qm',
      'initial test snapshot',
    ],
    cwd=repo,
    check=True,
  )

  module_spec = importlib.util.spec_from_file_location('whitepaper_figure_generator', GENERATOR)
  assert module_spec is not None and module_spec.loader is not None
  generator = importlib.util.module_from_spec(module_spec)
  module_spec.loader.exec_module(generator)
  monkeypatch.setattr(generator, 'REPO_ROOT', repo)
  # Use the same cache policy as the subprocess run above. A fresh macOS
  # font inventory may be unavailable even when a working cache was supplied.
  if not os.environ.get('MPLCONFIGDIR'):
    monkeypatch.setenv('MPLCONFIGDIR', str(tmp_path / 'matplotlib-cache'))
  ####

  output = repo / 'docs' / 'whitepaper' / 'generated'
  manifest_path = generator.generate(output, ('simple-plume',), ('pytest',))
  manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
  status = subprocess.run(
    ['git', 'status', '--porcelain', '--untracked-files=all'],
    cwd=repo,
    check=True,
    capture_output=True,
    text=True,
  ).stdout

  assert manifest['repository']['worktree_clean'] is True
  assert manifest['repository_state_capture'] == 'before_output_generation'
  assert status
####
