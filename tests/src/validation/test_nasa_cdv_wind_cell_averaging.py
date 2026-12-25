from __future__ import annotations

import numpy as np
import pytest

from scripts.compare_axisymmetric_nozzle_wind_cells import (
  _axial_face_flux_physical_split,
  _local_explicit_pseudotime_update_response,
  _terminal_patch_newton_response,
  _solver_residual_audit,
  _wall_frustum_relative_difference,
  volume_average_mapped_field,
)
from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.moc.axisymmetric_nozzle_euler import (
  AxisymmetricNozzleEulerSolveRequest,
  solve_axisymmetric_nozzle_euler,
)
from exhaust_plume.models.nozzle import AxisymmetricNozzleContour


def test_mapped_volume_average_reproduces_affine_state_and_frustum_volume():
  source_x = np.asarray((0.0, 1.0, 2.0))
  base_eta = np.asarray((0.0, 0.2, 0.5, 0.8, 1.0))
  eta = np.column_stack((base_eta, base_eta**1.1, base_eta**0.9))
  state = np.empty((2, len(base_eta), len(source_x)))
  for axial_index, x in enumerate(source_x):
    state[0, :, axial_index] = 1.3 + 0.4 * x + 2.1 * eta[:, axial_index]
    state[1, :, axial_index] = 7.25
  ####

  target_x = np.asarray((0.2, 1.8))
  wall_radii = np.asarray((1.1, 1.7))
  radial_faces = np.asarray((0.0, 0.35, 0.72, 1.0))
  averages, volumes = volume_average_mapped_field(
    source_x_m=source_x,
    source_eta_by_radial_axial_node=eta,
    source_states_by_component_radial_axial_node=state,
    target_x_edges_m=target_x,
    target_wall_radii_m_by_edge=wall_radii,
    target_radial_face_fractions=radial_faces,
  )

  gauss_nodes, gauss_weights = np.polynomial.legendre.leggauss(8)
  for radial_index, (eta0, eta1) in enumerate(
    zip(radial_faces[:-1], radial_faces[1:], strict=True)
  ):
    numerator = 0.0
    denominator = 0.0
    for gx, wx in zip(gauss_nodes, gauss_weights, strict=True):
      x = 0.5 * (target_x[0] + target_x[1]) + 0.5 * (target_x[1] - target_x[0]) * gx
      x_weight = 0.5 * (target_x[1] - target_x[0]) * wx
      wall = wall_radii[0] + (x - target_x[0]) / (
        target_x[1] - target_x[0]
      ) * (wall_radii[1] - wall_radii[0])
      for ge, we in zip(gauss_nodes, gauss_weights, strict=True):
        mapped_eta = 0.5 * (eta0 + eta1) + 0.5 * (eta1 - eta0) * ge
        eta_weight = 0.5 * (eta1 - eta0) * we
        jacobian_weight = 2.0 * np.pi * mapped_eta * wall**2
        numerator += (
          (1.3 + 0.4 * x + 2.1 * mapped_eta)
          * jacobian_weight
          * x_weight
          * eta_weight
        )
        denominator += jacobian_weight * x_weight * eta_weight
      ####
    ####

    assert averages[0, radial_index, 0] == pytest.approx(
      numerator / denominator,
      rel=1.0e-12,
    )
    assert averages[0, radial_index, 1] == pytest.approx(7.25, abs=1.0e-12)
    assert volumes[0, radial_index] == pytest.approx(denominator, rel=1.0e-12)
  ####
####


def test_mapped_volume_average_rejects_target_domain_outside_source_grid():
  eta = np.tile(np.asarray((0.0, 0.5, 1.0))[:, np.newaxis], (1, 2))
  states = np.ones((1, 3, 2))
  with pytest.raises(ValueError, match='inside the source grid'):
    volume_average_mapped_field(
      source_x_m=(0.0, 1.0),
      source_eta_by_radial_axial_node=eta,
      source_states_by_component_radial_axial_node=states,
      target_x_edges_m=(-0.1, 0.5),
      target_wall_radii_m_by_edge=(1.0, 1.1),
      target_radial_face_fractions=(0.0, 1.0),
    )
  ####
####


def test_mapped_volume_average_requires_exact_axis_and_wall_nodes():
  eta = np.asarray(((0.01, 0.01), (0.5, 0.5), (0.99, 0.99)))
  states = np.ones((1, 3, 2))
  with pytest.raises(ValueError, match='exact axis and wall'):
    volume_average_mapped_field(
      source_x_m=(0.0, 1.0),
      source_eta_by_radial_axial_node=eta,
      source_states_by_component_radial_axial_node=states,
      target_x_edges_m=(0.1, 0.9),
      target_wall_radii_m_by_edge=(1.0, 1.0),
      target_radial_face_fractions=(0.0, 1.0),
    )
  ####
####


def test_wall_frustum_geometry_check_is_zero_for_linear_source_wall():
  assert _wall_frustum_relative_difference(
    source_x_m=(0.0, 0.5, 1.0, 1.5, 2.0),
    source_wall_radii_m=(1.0, 1.25, 1.5, 1.75, 2.0),
    target_x_edges_m=(0.25, 1.25, 1.75),
    target_wall_radii_m_by_edge=(1.125, 1.625, 1.875),
  ) == pytest.approx(0.0, abs=1.0e-15)
####


def test_nozzle_residual_audit_reports_localized_balance_decomposition():
  contour = AxisymmetricNozzleContour(
    geometry_id='nozzle-residual-audit-test',
    x_stations_m=(0.0, 0.01, 0.02),
    wall_radii_m=(0.01, 0.0105, 0.011),
  )
  request = AxisymmetricNozzleEulerSolveRequest(
    contour=contour,
    gas=CaloricallyPerfectGas.dry_air(),
    total_pressure_Pa=1_000_000.0,
    total_temperature_K=900.0,
    x_edges_m=(0.0, 0.01, 0.02),
    radial_face_fractions=(0.0, 0.5, 1.0),
    cfl_number=0.1,
    max_iterations=1,
    normalized_field_tolerance=1.0e6,
    global_balance_tolerance=1.0e6,
  )

  result = solve_axisymmetric_nozzle_euler(request)
  audit = _solver_residual_audit(result)

  assert audit['maximum_normalized_residual_replays_reported_field_metric'] is True
  patch = audit['near_exit_axis_adjacent_residual_patch']
  assert len(patch) == 4
  for cell in patch:
    assert cell['residual_replayed_from_balance_terms_by_component']
    assert set(cell['residual_normalized_by_component']) == {
      'density_kg_m3_s',
      'axial_momentum_kg_m2_s2',
      'radial_momentum_kg_m2_s2',
      'total_energy_density_w_m3',
    }
    for name in cell['axial_flux_in_integral_by_component']:
      assert cell['axial_flux_out_integral_by_component'][name] - cell[
        'axial_flux_in_integral_by_component'
      ][name] == pytest.approx(
        cell['axial_flux_divergence_integral_by_component'][name],
      )
      assert cell['radial_flux_out_integral_by_component'][name] - cell[
        'radial_flux_in_integral_by_component'
      ][name] == pytest.approx(
        cell['radial_flux_divergence_integral_by_component'][name],
      )
    ####
  ####
  for component in audit['peak_cell_residuals'].values():
    peak = component['peak_cell']
    assert peak['residual_replayed_from_balance_terms'] == pytest.approx(
      peak['residual'],
      rel=1.0e-12,
      abs=1.0e-12,
    )
  ####

  split = _axial_face_flux_physical_split(
    result,
    axial_face_indices=(1,),
    radial_cell_indices=(0, 1),
  )
  assert split['model'] == 'axisymmetric-nozzle-axial-face-flux-split-v1'
  assert len(split['face_records']) == 2
  for face in split['face_records']:
    assert face['face_kind'] == 'interior-rusanov-flux'
    assert face['maximum_relative_recomposition_difference'] < 1.0e-12
    for component in face['retained_solver_flux_integral_by_component']:
      assert face['recomposed_numerical_flux_integral_by_component'][
        component
      ] == pytest.approx(
        face['retained_solver_flux_integral_by_component'][component],
        rel=1.0e-12,
        abs=1.0e-12,
      )
    ####
  ####

  response = _local_explicit_pseudotime_update_response(
    result,
    axial_cell_indices=(0, 1),
    radial_cell_indices=(0, 1),
  )
  assert response['solver_state_advanced'] is False
  assert response['terminal_solution_fingerprint'] == result.solution_fingerprint
  assert response['evaluated_relaxation_factors'] == (
    1.0,
    0.5,
    0.25,
    0.125,
    0.0625,
  )
  assert len(response['global_response_ladder']) == 5
  assert response['global_response_ladder'][0]['global_metrics'] == response[
    'global_metrics_after_one_local_step'
  ]
  assert len(response['cell_records']) == 4
  assert response[
    'maximum_axial_flux_split_replay_relative_difference_over_patch'
  ] < 1.0e-12
  assert response['maximum_update_replay_relative_difference'] < 1.0e-12
  for cell in response['cell_records']:
    assert cell['local_update_replay_maximum_relative_difference'] < 1.0e-12
    assert len(cell['relaxation_factor_responses']) == 5
    for component, increment in cell['local_state_increment_by_component'].items():
      replayed = sum(
        update[component]
        for update in cell[
          'local_update_by_balance_term_and_component'
        ].values()
      )
      assert increment == pytest.approx(replayed, rel=1.0e-12, abs=1.0e-12)
    ####
  ####

  patch_response = _terminal_patch_newton_response(
    result,
    axial_cell_indices=(0, 1),
    radial_cell_indices=(0, 1),
  )
  assert patch_response['solver_state_advanced'] is False
  assert patch_response['terminal_solution_fingerprint'] == result.solution_fingerprint
  assert patch_response['jacobian_dimension'] == 16
  assert patch_response['finite_difference_evaluator_count'] == 32
  assert patch_response['jacobian_numerical_rank'] <= 16
  assert len(patch_response['relaxed_correction_responses']) == 5
  assert patch_response['global_metrics_before']['field_residual_peak']['value'] == pytest.approx(
    result.normalized_field_residual,
    rel=1.0e-12,
  )
  assert patch_response['global_metrics_before']['global_max_merit'] == pytest.approx(
    max(
      result.normalized_field_residual / request.normalized_field_tolerance,
      result.global_balance_relative_residual / request.global_balance_tolerance,
    ),
    rel=1.0e-12,
  )
  assert patch_response['source_output_match_verified'] is False
  assert patch_response['global_coupling_verified'] is False
  assert patch_response['production_claim_allowed'] is False
  for candidate in patch_response['relaxed_correction_responses']:
    if candidate['status'] == 'physical-candidate':
      assert np.isfinite(candidate['normalized_field_residual'])
      assert candidate['field_residual_peak']['value'] == pytest.approx(
        candidate['normalized_field_residual'],
        rel=1.0e-12,
      )
      assert np.isfinite(candidate['global_balance_relative_residual'])
      assert candidate['global_max_merit'] == pytest.approx(
        max(
          candidate['normalized_field_residual'] / request.normalized_field_tolerance,
          candidate['global_balance_relative_residual'] / request.global_balance_tolerance,
        ),
        rel=1.0e-12,
      )
    ####
  ####
####
