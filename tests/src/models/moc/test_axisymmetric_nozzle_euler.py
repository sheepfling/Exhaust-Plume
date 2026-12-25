from __future__ import annotations

from dataclasses import replace
from math import pi

import pytest

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.moc import (
  AxisymmetricNozzleEulerSolveRequest,
  AxisymmetricNozzleEulerSolveStatus,
  AxisymmetricNozzleInteriorReconstruction,
  AxisymmetricNozzleOutletTracePolicy,
  AxisymmetricNozzleWallTracePolicy,
  build_axisymmetric_nozzle_throat_boundary,
  evaluate_axisymmetric_nozzle_euler_residual,
  solve_axisymmetric_nozzle_euler,
)
from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryProfileAuditStatus,
  measure_moc_euler_source_boundary_profile,
)
from exhaust_plume.models.moc.axisymmetric_euler_body_fitted_solver import (
  AxisymmetricBodyFittedOutletBoundaryMode,
  AxisymmetricBodyFittedCoupledRootStatus,
  AxisymmetricBodyFittedPseudoTimeRequest,
  AxisymmetricBodyFittedPseudoTimeStatus,
  solve_axisymmetric_body_fitted_euler_coupled_root,
  solve_axisymmetric_body_fitted_euler_pseudo_time,
)
from exhaust_plume.models.nozzle import AxisymmetricNozzleContour


def _request() -> AxisymmetricNozzleEulerSolveRequest:
  contour = AxisymmetricNozzleContour(
    geometry_id='nozzle-euler-replay-test',
    x_stations_m=(0.0, 0.01, 0.02),
    wall_radii_m=(0.01, 0.0105, 0.011),
  )
  return AxisymmetricNozzleEulerSolveRequest(
    contour=contour,
    gas=CaloricallyPerfectGas.dry_air(),
    total_pressure_Pa=1_000_000.0,
    total_temperature_K=900.0,
    x_edges_m=(0.0, 0.005, 0.01, 0.015, 0.02),
    radial_face_fractions=(0.0, 0.5, 1.0),
    cfl_number=0.1,
    max_iterations=4000,
    normalized_field_tolerance=1.0e-6,
    global_balance_tolerance=1.0e-6,
  )
####


def test_sonic_throat_boundary_replays_state_flux_and_fingerprint():
  request = _request()
  boundary = request.throat_boundary
  replay = build_axisymmetric_nozzle_throat_boundary(
    contour=request.contour,
    gas=request.gas,
    total_pressure_Pa=request.total_pressure_Pa,
    total_temperature_K=request.total_temperature_K,
    radial_face_fractions=request.radial_face_fractions,
  )

  assert boundary == replay
  assert boundary.boundary_fingerprint == replay.boundary_fingerprint
  assert boundary.annulus_count == 2
  for state in boundary.conservative_states_by_annulus:
    density, momentum_x, momentum_r, energy = state
    velocity_x = momentum_x / density
    pressure = (request.gas.gamma - 1.0) * (
      energy - 0.5 * (momentum_x**2 + momentum_r**2) / density
    )
    temperature = pressure / (density * request.gas.specific_gas_constant_JpkgK)
    assert velocity_x / request.gas.sound_speed_mps(temperature) == pytest.approx(1.0)
  ####

  total_area = pi * request.contour.throat_radius_m**2
  state = boundary.conservative_states_by_annulus[0]
  density, momentum_x, _, energy = state
  velocity_x = momentum_x / density
  pressure = (request.gas.gamma - 1.0) * (
    energy - 0.5 * momentum_x**2 / density
  )
  assert boundary.integrated_flux_by_component == pytest.approx(
    (
      density * velocity_x * total_area,
      (density * velocity_x**2 + pressure) * total_area,
      0.0,
      (energy + pressure) * velocity_x * total_area,
    )
  )
  assert boundary.as_report()['production_claim_allowed'] is False
  assert boundary.as_report()['global_coupling_verified'] is False

  with pytest.raises(ValueError, match='throat'):
    replace(boundary, total_pressure_Pa=boundary.total_pressure_Pa * 1.01)
  ####
####


def test_nozzle_residual_replays_wall_fluxes_and_rejects_tampering():
  request = _request()
  boundary = request.throat_boundary
  states = tuple(
    boundary.conservative_states_by_annulus[radial_index]
    for _ in range(len(request.x_edges_m) - 1)
    for radial_index in range(boundary.annulus_count)
  )

  residual = evaluate_axisymmetric_nozzle_euler_residual(
    contour=request.contour,
    throat_boundary=boundary,
    x_edges_m=request.x_edges_m,
    radial_face_fractions=request.radial_face_fractions,
    conservative_states_by_axial_radial_cell=states,
  )

  assert len(residual.wall_panel_results_by_axial_cell) == len(request.x_edges_m) - 1
  assert all(
    flux[0] == 0.0 and flux[3] == 0.0
    for flux in residual.wall_numerical_flux_by_axial_cell
  )
  assert all(
    panel.integrated_boundary_flux_by_component[0] == 0.0
    and panel.integrated_boundary_flux_by_component[3] == 0.0
    for panel in residual.wall_panel_results_by_axial_cell
  )
  assert residual.as_report()['wall_normal_velocity_fraction_is_cell_average_diagnostic'] is True
  assert residual.as_report()['production_claim_allowed'] is False
  assert residual.as_report()['global_coupling_verified'] is False
  report = residual.as_report()
  assert 'cell_axial_flux_divergence_integral_by_axial_radial_index' in report
  assert 'cell_radial_flux_divergence_integral_by_axial_radial_index' in report
  assert 'cell_geometric_source_integral_by_axial_radial_index' in report
  assert 'integrated_axial_flux_by_face_and_radial_cell' in report
  assert 'integrated_radial_flux_by_axial_cell_and_face' in report
  for axial_index, row in enumerate(residual.cell_residuals_by_axial_radial_index):
    for radial_index, cell_residual in enumerate(row):
      volume = residual.cell_volumes_m3_by_axial_radial_index[axial_index][
        radial_index
      ]
      axial_divergence = (
        residual.cell_axial_flux_divergence_integral_by_axial_radial_index[
          axial_index
        ][radial_index]
      )
      radial_divergence = (
        residual.cell_radial_flux_divergence_integral_by_axial_radial_index[
          axial_index
        ][radial_index]
      )
      geometric_source = (
        residual.cell_geometric_source_integral_by_axial_radial_index[
          axial_index
        ][radial_index]
      )
      axial_flux_in = residual.integrated_axial_flux_by_face_and_radial_cell[
        axial_index
      ][radial_index]
      axial_flux_out = residual.integrated_axial_flux_by_face_and_radial_cell[
        axial_index + 1
      ][radial_index]
      radial_flux_in = (
        residual.integrated_radial_flux_by_axial_cell_and_face[axial_index][
          radial_index
        ]
      )
      radial_flux_out = (
        residual.integrated_radial_flux_by_axial_cell_and_face[axial_index][
          radial_index + 1
        ]
      )
      assert tuple(axial_flux_out[k] - axial_flux_in[k] for k in range(4)) == (
        residual.cell_axial_flux_divergence_integral_by_axial_radial_index[
          axial_index
        ][radial_index]
      )
      assert tuple(radial_flux_out[k] - radial_flux_in[k] for k in range(4)) == (
        residual.cell_radial_flux_divergence_integral_by_axial_radial_index[
          axial_index
        ][radial_index]
      )
      assert cell_residual == pytest.approx(tuple(
        (axial_divergence[index] + radial_divergence[index]
         - geometric_source[index]) / volume
        for index in range(4)
      ))
    ####
  ####

  altered_axial_terms = [
    list(row)
    for row in residual.cell_axial_flux_divergence_integral_by_axial_radial_index
  ]
  first_term = altered_axial_terms[0][0]
  altered_axial_terms[0][0] = (first_term[0] + 1.0, *first_term[1:])
  with pytest.raises(
    ValueError,
    match='cell_axial_flux_divergence_integral_by_axial_radial_index',
  ):
    replace(
      residual,
      cell_axial_flux_divergence_integral_by_axial_radial_index=tuple(
        tuple(row) for row in altered_axial_terms
      ),
    )
  ####
  altered_axial_fluxes = [
    list(row)
    for row in residual.integrated_axial_flux_by_face_and_radial_cell
  ]
  first_flux = altered_axial_fluxes[0][0]
  altered_axial_fluxes[0][0] = (first_flux[0] + 1.0, *first_flux[1:])
  with pytest.raises(
    ValueError,
    match='integrated_axial_flux_by_face_and_radial_cell',
  ):
    replace(
      residual,
      integrated_axial_flux_by_face_and_radial_cell=tuple(
        tuple(row) for row in altered_axial_fluxes
      ),
    )
  ####

  with pytest.raises(ValueError, match='integrated_inlet_flux_by_component'):
    replace(
      residual,
      integrated_inlet_flux_by_component=(
        residual.integrated_inlet_flux_by_component[0] + 1.0,
        *residual.integrated_inlet_flux_by_component[1:],
      ),
    )
  ####
  flux = residual.wall_numerical_flux_by_axial_cell[0]
  with pytest.raises(ValueError, match='wall_numerical_flux_by_axial_cell'):
    replace(
      residual,
      wall_numerical_flux_by_axial_cell=((flux[0] + 1.0, *flux[1:]),
                                         *residual.wall_numerical_flux_by_axial_cell[1:]),
    )
  ####
  with pytest.raises(ValueError, match='must remain false'):
    replace(residual, global_coupling_verified=True)
  ####
####


def test_cell_average_supersonic_outlet_trace_is_explicit_and_replayable():
  request = _request()
  assert 'outlet_trace_policy' not in request.as_report()
  assert 'wall_trace_policy' not in request.as_report()
  boundary = request.throat_boundary
  states = tuple(
    tuple((1.0 + 0.02 * axial_index) * value for value in state)
    for axial_index in range(len(request.x_edges_m) - 1)
    for state in boundary.conservative_states_by_annulus
  )
  common = {
    'contour': request.contour,
    'throat_boundary': boundary,
    'x_edges_m': request.x_edges_m,
    'radial_face_fractions': request.radial_face_fractions,
    'conservative_states_by_axial_radial_cell': states,
    'interior_reconstruction': (
      AxisymmetricNozzleInteriorReconstruction.LOG_ENTROPY_PARAMETER_MINMOD
    ),
    'wall_trace_policy': AxisymmetricNozzleWallTracePolicy.RECONSTRUCTED,
  }

  reconstructed = evaluate_axisymmetric_nozzle_euler_residual(**common)
  piecewise_constant = evaluate_axisymmetric_nozzle_euler_residual(
    **{
      **common,
      'interior_reconstruction': (
        AxisymmetricNozzleInteriorReconstruction.PIECEWISE_CONSTANT
      ),
    }
  )
  cell_average_request = replace(
    request,
    interior_reconstruction=(
      AxisymmetricNozzleInteriorReconstruction.LOG_ENTROPY_PARAMETER_MINMOD
    ),
    outlet_trace_policy=AxisymmetricNozzleOutletTracePolicy.CELL_AVERAGE,
    wall_trace_policy=AxisymmetricNozzleWallTracePolicy.RECONSTRUCTED,
  )
  assert cell_average_request.as_report()['outlet_trace_policy'] == (
    AxisymmetricNozzleOutletTracePolicy.CELL_AVERAGE.value
  )
  assert cell_average_request.as_report()['wall_trace_policy'] == (
    AxisymmetricNozzleWallTracePolicy.RECONSTRUCTED.value
  )
  cell_average = evaluate_axisymmetric_nozzle_euler_residual(
    **common,
    outlet_trace_policy=AxisymmetricNozzleOutletTracePolicy.CELL_AVERAGE,
  )

  assert reconstructed.outlet_trace_policy is (
    AxisymmetricNozzleOutletTracePolicy.RECONSTRUCTED
  )
  assert cell_average.outlet_trace_policy is (
    AxisymmetricNozzleOutletTracePolicy.CELL_AVERAGE
  )
  assert reconstructed.wall_trace_policy is (
    AxisymmetricNozzleWallTracePolicy.RECONSTRUCTED
  )
  assert reconstructed.integrated_outlet_flux_by_component != (
    cell_average.integrated_outlet_flux_by_component
  )
  assert reconstructed.wall_numerical_flux_by_axial_cell != (
    piecewise_constant.wall_numerical_flux_by_axial_cell
  )
  assert len(
    reconstructed.wall_trace_max_normal_velocity_fraction_by_axial_cell
  ) == len(request.x_edges_m) - 1
  assert reconstructed.max_wall_trace_normal_velocity_fraction == max(
    reconstructed.wall_trace_max_normal_velocity_fraction_by_axial_cell
  )
  assert all(
    flux[0] == 0.0 and flux[3] == 0.0
    for flux in reconstructed.wall_numerical_flux_by_axial_cell
  )
  assert cell_average.as_report()['outlet_trace_policy'] == (
    AxisymmetricNozzleOutletTracePolicy.CELL_AVERAGE.value
  )
  with pytest.raises(ValueError, match='cell_residuals_by_axial_radial_index'):
    replace(
      cell_average,
      outlet_trace_policy=AxisymmetricNozzleOutletTracePolicy.RECONSTRUCTED,
    )
  ####
  with pytest.raises(ValueError, match='cell_residuals_by_axial_radial_index'):
    replace(
      reconstructed,
      wall_trace_policy=AxisymmetricNozzleWallTracePolicy.CELL_AVERAGE,
    )
  ####
  with pytest.raises(ValueError, match='wall_trace_max_normal_velocity_fraction'):
    replace(
      reconstructed,
      wall_trace_max_normal_velocity_fraction_by_axial_cell=(
        reconstructed.wall_trace_max_normal_velocity_fraction_by_axial_cell[0] + 0.01,
        *reconstructed.wall_trace_max_normal_velocity_fraction_by_axial_cell[1:],
      ),
    )
  ####
####


def test_local_nozzle_solve_produces_replayable_supersonic_exit_only():
  request = _request()

  result = solve_axisymmetric_nozzle_euler(request)

  assert result.status is AxisymmetricNozzleEulerSolveStatus.CONVERGED_LOCAL
  assert result.iteration_count > 0
  assert result.normalized_field_residual <= request.normalized_field_tolerance
  assert result.global_balance_relative_residual <= request.global_balance_tolerance
  assert result.minimum_outlet_axial_mach > 1.0
  assert result.max_wall_normal_velocity_fraction > 0.0
  assert result.maximum_relative_entropy_parameter_deviation > 0.0
  assert result.final_residual.integrated_inlet_flux_by_component == pytest.approx(
    result.throat_boundary.integrated_flux_by_component
  )
  for component in (0, 3):
    assert result.final_residual.integrated_outlet_flux_by_component[component] == pytest.approx(
      result.throat_boundary.integrated_flux_by_component[component],
      rel=3.0e-6,
    )
  ####
  assert result.final_residual.integrated_wall_numerical_flux_by_component[0] == 0.0
  assert result.final_residual.integrated_wall_numerical_flux_by_component[3] == 0.0
  assert result.final_residual.as_report()['integrated_boundary_flux_sign_convention'] == (
    'negative inlet flux plus positive outlet and outward numerical wall flux'
  )
  assert result.production_claim_allowed is False
  assert result.global_coupling_verified is False

  profile = result.to_exit_source_profile()
  audit = measure_moc_euler_source_boundary_profile(profile)
  assert profile.source_solver_id == 'axisymmetric-nozzle-euler-cell-average-exit-v1'
  assert profile.source_result_fingerprint == result.solution_fingerprint
  assert profile.face_count == 2
  assert audit.status is MocEulerSourceBoundaryProfileAuditStatus.VERIFIED
  assert audit.converged
  assert audit.source_output_match_verified is False
  assert audit.global_coupling_verified is False
  assert audit.production_claim_allowed is False

  with pytest.raises(ValueError, match='diagnostics must replay'):
    replace(result, max_wall_normal_velocity_fraction=result.max_wall_normal_velocity_fraction + 0.01)
  ####
####


def test_solve_result_replay_binds_reconstructed_wall_trace_policy():
  request = replace(
    _request(),
    max_iterations=1,
    normalized_field_tolerance=1.0e6,
    global_balance_tolerance=1.0e6,
    wall_trace_policy=AxisymmetricNozzleWallTracePolicy.RECONSTRUCTED,
  )

  result = solve_axisymmetric_nozzle_euler(request)

  assert result.request.wall_trace_policy is (
    AxisymmetricNozzleWallTracePolicy.RECONSTRUCTED
  )
  assert result.final_residual.wall_trace_policy is (
    AxisymmetricNozzleWallTracePolicy.RECONSTRUCTED
  )
####


def test_nozzle_exit_profile_is_consumed_by_body_fitted_plume_solver_without_promotion():
  nozzle_result = solve_axisymmetric_nozzle_euler(_request())
  profile = nozzle_result.to_exit_source_profile()
  radius = profile.transverse_face_edges_m[-1]
  request = AxisymmetricBodyFittedPseudoTimeRequest(
    x_edges_m=(profile.x_station_m, profile.x_station_m + 0.01),
    initial_contact_radii_by_axial_station_m=(radius, 1.05 * radius),
    initial_conservative_states_by_axial_radial_cell=(
      *profile.conservative_states_by_face,
    ),
    source_profile=profile,
    outlet_states_by_radial_cell=profile.conservative_states_by_face,
    ambient_pressure_Pa=101_325.0,
    cfl_number=0.1,
    max_iterations=1,
  )

  plume_result = solve_axisymmetric_body_fitted_euler_pseudo_time(request)

  assert plume_result.status is AxisymmetricBodyFittedPseudoTimeStatus.MAX_ITERATIONS
  assert plume_result.iteration_count == 1
  assert plume_result.final_residual.source_profile_fingerprint == (
    nozzle_result.solution_fingerprint
  )
  assert plume_result.final_residual.source_profile_flux_replay_verified
  assert plume_result.source_output_match_verified is False
  assert plume_result.global_coupling_verified is False
  assert plume_result.production_claim_allowed is False
####


def test_nozzle_source_reaches_body_fitted_equation_root_but_fails_contact_pressure_gate():
  nozzle_request = replace(
    _request(),
    radial_face_fractions=(0.0, 0.25, 0.5, 0.75, 1.0),
    max_iterations=25_000,
  )
  nozzle_result = solve_axisymmetric_nozzle_euler(nozzle_request)
  assert nozzle_result.status is AxisymmetricNozzleEulerSolveStatus.CONVERGED_LOCAL
  profile = nozzle_result.to_exit_source_profile()
  radius = profile.transverse_face_edges_m[-1]
  axial_count = 3
  plume_request = AxisymmetricBodyFittedPseudoTimeRequest(
    x_edges_m=(
      profile.x_station_m,
      profile.x_station_m + 0.01,
      profile.x_station_m + 0.02,
      profile.x_station_m + 0.03,
    ),
    initial_contact_radii_by_axial_station_m=tuple(
      radius * (1.0 + 0.05 * index)
      for index in range(axial_count + 1)
    ),
    initial_conservative_states_by_axial_radial_cell=tuple(
      state
      for _ in range(axial_count)
      for state in profile.conservative_states_by_face
    ),
    source_profile=profile,
    outlet_states_by_radial_cell=profile.conservative_states_by_face,
    ambient_pressure_Pa=101_325.0,
    cfl_number=0.1,
    max_iterations=1,
  )

  result = solve_axisymmetric_body_fitted_euler_coupled_root(
    plume_request,
    max_function_evaluations=100,
    residual_tolerance=1.0e-8,
  )

  assert result.status is AxisymmetricBodyFittedCoupledRootStatus.PHYSICAL_GATES_FAILED
  assert result.optimizer_success
  assert max(abs(value) for value in result.field_contact_residual_vector) <= 1.0e-8
  assert result.global_relative_balance_residual <= plume_request.global_balance_tolerance
  assert result.max_contact_normal_velocity_fraction <= (
    plume_request.contact_normal_velocity_fraction_tolerance
  )
  assert result.max_relative_contact_pressure_residual > (
    plume_request.relative_contact_pressure_tolerance
  )
  assert result.final_residual.source_profile_fingerprint == (
    nozzle_result.solution_fingerprint
  )
  assert result.final_residual.source_profile_flux_replay_verified
  assert result.production_claim_allowed is False
####


def test_characteristic_outlet_keeps_underexpanded_lip_pressure_gate_open():
  nozzle_request = replace(
    _request(),
    radial_face_fractions=(0.0, 0.25, 0.5, 0.75, 1.0),
    max_iterations=25_000,
  )
  nozzle_result = solve_axisymmetric_nozzle_euler(nozzle_request)
  assert nozzle_result.status is AxisymmetricNozzleEulerSolveStatus.CONVERGED_LOCAL
  profile = nozzle_result.to_exit_source_profile()
  radius = profile.transverse_face_edges_m[-1]
  axial_count = 3
  plume_request = AxisymmetricBodyFittedPseudoTimeRequest(
    x_edges_m=(
      profile.x_station_m,
      profile.x_station_m + 0.01,
      profile.x_station_m + 0.02,
      profile.x_station_m + 0.03,
    ),
    initial_contact_radii_by_axial_station_m=tuple(
      radius * (1.0 + 0.05 * index)
      for index in range(axial_count + 1)
    ),
    initial_conservative_states_by_axial_radial_cell=tuple(
      state
      for _ in range(axial_count)
      for state in profile.conservative_states_by_face
    ),
    source_profile=profile,
    outlet_states_by_radial_cell=None,
    ambient_pressure_Pa=101_325.0,
    cfl_number=0.1,
    max_iterations=1,
    outlet_boundary_mode=(
      AxisymmetricBodyFittedOutletBoundaryMode.CHARACTERISTIC_STATIC_PRESSURE
    ),
    outlet_static_pressure_Pa=101_325.0,
  )

  result = solve_axisymmetric_body_fitted_euler_coupled_root(
    plume_request,
    max_function_evaluations=300,
    residual_tolerance=1.0e-8,
  )

  assert result.status is AxisymmetricBodyFittedCoupledRootStatus.PHYSICAL_GATES_FAILED
  assert result.optimizer_success
  assert max(abs(value) for value in result.field_contact_residual_vector) <= 1.0e-8
  assert result.global_relative_balance_residual <= plume_request.global_balance_tolerance
  assert result.max_contact_normal_velocity_fraction <= (
    plume_request.contact_normal_velocity_fraction_tolerance
  )
  assert result.max_relative_contact_pressure_residual > (
    plume_request.relative_contact_pressure_tolerance
  )
  assert abs(result.contact_trace_audits[0].relative_pressure_residual) > (
    plume_request.relative_contact_pressure_tolerance
  )
  assert result.final_residual.source_profile_fingerprint == (
    nozzle_result.solution_fingerprint
  )
  assert result.final_residual.source_profile_flux_replay_verified
  assert result.production_claim_allowed is False
####
