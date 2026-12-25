from __future__ import annotations

from dataclasses import replace
from math import pi, sqrt

import pytest

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.moc import (
  AxisymmetricEulerReconstruction,
  AxisymmetricEulerPseudoTimeStatus,
  evaluate_axisymmetric_euler_finite_volume_residual,
  solve_axisymmetric_euler_pseudo_time,
)
from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryGeometry,
  MocEulerSourceBoundaryProfile,
  build_moc_euler_uniform_nozzle_exit_profile,
)
from exhaust_plume.models.nozzle import (
  NozzleGeometry,
  ThroatConfiguration,
  derive_nozzle_exit_from_geometry,
)


def _uniform_source_profile():
  gas = CaloricallyPerfectGas.dry_air()
  geometry = NozzleGeometry(
    geometry_id='axisymmetric-euler-uniform-flow-test',
    throat=ThroatConfiguration(area_m2=0.002),
    exit_area_m2=0.01,
  )
  exit_state = derive_nozzle_exit_from_geometry(
    geometry,
    total_pressure_Pa=500_000.0,
    total_temperature_K=1200.0,
    gas=gas,
  )
  radial_edges = (0.0, 0.25 * exit_state.radius_m, exit_state.radius_m)
  profile = build_moc_euler_uniform_nozzle_exit_profile(
    exit_state,
    nozzle_geometry=geometry,
    transverse_face_edges_m=radial_edges,
  )
  return radial_edges, profile
####


@pytest.mark.parametrize(
  'reconstruction',
  tuple(AxisymmetricEulerReconstruction),
)
def test_axisymmetric_euler_residual_preserves_uniform_state_and_pressure_source(
  reconstruction,
):
  radial_edges, profile = _uniform_source_profile()
  radial_count = len(radial_edges) - 1
  axial_count = 3
  states_by_cell = tuple(
    profile.conservative_states_by_face[radial_index]
    for _axial_index in range(axial_count)
    for radial_index in range(radial_count)
  )

  result = evaluate_axisymmetric_euler_finite_volume_residual(
    x_edges_m=(0.0, 0.02, 0.07, 0.12),
    radial_edges_m=radial_edges,
    conservative_states_by_axial_radial_cell=states_by_cell,
    source_profile=profile,
    outlet_states_by_radial_cell=profile.conservative_states_by_face,
    outer_radial_states_by_axial_cell=tuple(
      profile.conservative_states_by_face[-1]
      for _ in range(axial_count)
    ),
    reconstruction=reconstruction,
  )

  assert result.axial_cell_count == axial_count
  assert result.radial_cell_count == radial_count
  assert result.reconstruction is reconstruction
  assert result.reconstruction_fallback_count == 0
  assert result.source_profile_flux_replay_verified
  assert result.max_absolute_residual_by_component == pytest.approx(
    (0.0, 0.0, 0.0, 0.0),
    abs=2.0e-8,
  )
  assert result.integrated_global_balance_by_component == pytest.approx(
    (0.0, 0.0, 0.0, 0.0),
    abs=2.0e-8,
  )
  assert result.integrated_boundary_flux_by_component[2] == pytest.approx(
    result.integrated_geometric_source_by_component[2],
    rel=2.0e-14,
  )
  assert result.source_output_match_verified is False
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
####


def test_axisymmetric_euler_residual_rejects_radial_profile_grid_mismatch():
  radial_edges, profile = _uniform_source_profile()
  states_by_cell = tuple(profile.conservative_states_by_face)
  with pytest.raises(ValueError, match='exactly match the mesh'):
    evaluate_axisymmetric_euler_finite_volume_residual(
      x_edges_m=(0.0, 0.1),
      radial_edges_m=(0.0, radial_edges[-1]),
      conservative_states_by_axial_radial_cell=states_by_cell[:1],
      source_profile=profile,
      outlet_states_by_radial_cell=(profile.conservative_states_by_face[-1],),
      outer_radial_states_by_axial_cell=(profile.conservative_states_by_face[-1],),
    )
  ####
####


def test_axisymmetric_euler_residual_rejects_invalid_source_flux_profile():
  radial_edges, profile = _uniform_source_profile()
  invalid_profile = replace(
    profile,
    reported_integrated_fluxes=(
      profile.reported_integrated_fluxes[0] * 1.02,
      *profile.reported_integrated_fluxes[1:],
    ),
  )
  with pytest.raises(ValueError, match='flux replay did not pass'):
    evaluate_axisymmetric_euler_finite_volume_residual(
      x_edges_m=(0.0, 0.1),
      radial_edges_m=radial_edges,
      conservative_states_by_axial_radial_cell=profile.conservative_states_by_face,
      source_profile=invalid_profile,
      outlet_states_by_radial_cell=profile.conservative_states_by_face,
      outer_radial_states_by_axial_cell=(profile.conservative_states_by_face[-1],),
    )
  ####
####


def test_axisymmetric_euler_linear_reconstruction_falls_back_from_nonphysical_faces():
  radial_edges, profile = _uniform_source_profile()
  states = tuple(
    (1.0, momentum_x, 0.0, 2.5 + 0.5 * momentum_x**2)
    for momentum_x in (10.0, 100.0, 1_000.0)
    for _radial_index in range(len(radial_edges) - 1)
  )

  result = evaluate_axisymmetric_euler_finite_volume_residual(
    x_edges_m=(0.0, 0.1, 0.2, 0.3),
    radial_edges_m=radial_edges,
    conservative_states_by_axial_radial_cell=states,
    source_profile=profile,
    outlet_states_by_radial_cell=profile.conservative_states_by_face,
    outer_radial_states_by_axial_cell=tuple(
      profile.conservative_states_by_face[-1] for _ in range(3)
    ),
    reconstruction=AxisymmetricEulerReconstruction.LINEAR_MINMOD,
  )

  assert result.reconstruction_fallback_count > 0
  assert all(
    len(state) == 4
    for row in result.cell_residuals_by_axial_radial_index
    for state in row
  )
  assert result.source_output_match_verified is False
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
####


def test_axisymmetric_euler_requires_matching_equation_of_state_contract():
  radial_edges, profile = _uniform_source_profile()
  incompatible_profile = replace(
    profile,
    equation_of_state_id='unsupported-reacting-mixture-v1',
  )
  with pytest.raises(ValueError, match='calorically-perfect gas'):
    evaluate_axisymmetric_euler_finite_volume_residual(
      x_edges_m=(0.0, 0.1),
      radial_edges_m=radial_edges,
      conservative_states_by_axial_radial_cell=profile.conservative_states_by_face,
      source_profile=incompatible_profile,
      outlet_states_by_radial_cell=profile.conservative_states_by_face,
      outer_radial_states_by_axial_cell=(profile.conservative_states_by_face[-1],),
    )
  ####
####


@pytest.mark.parametrize(
  'reconstruction',
  tuple(AxisymmetricEulerReconstruction),
)
def test_axisymmetric_euler_cell_residuals_reconcile_to_global_boundary_balance(
  reconstruction,
):
  radial_edges, profile = _uniform_source_profile()
  axial_edges = (0.0, 0.03, 0.08)
  axial_count = len(axial_edges) - 1
  radial_count = len(radial_edges) - 1
  base_states = profile.conservative_states_by_face
  field_states = tuple(
    (
      base_states[radial_index][0] * (1.0 + 0.01 * axial_index),
      base_states[radial_index][1] * (1.0 + 0.015 * axial_index),
      base_states[radial_index][2] + 0.001 * base_states[radial_index][1],
      base_states[radial_index][3] * (1.0 + 0.01 * radial_index),
    )
    for axial_index in range(axial_count)
    for radial_index in range(radial_count)
  )

  result = evaluate_axisymmetric_euler_finite_volume_residual(
    x_edges_m=axial_edges,
    radial_edges_m=radial_edges,
    conservative_states_by_axial_radial_cell=field_states,
    source_profile=profile,
    outlet_states_by_radial_cell=base_states,
    outer_radial_states_by_axial_cell=tuple(
      base_states[-1] for _ in range(axial_count)
    ),
    reconstruction=reconstruction,
  )

  integrated_cell_residual = [0.0, 0.0, 0.0, 0.0]
  for axial_index, residual_row in enumerate(
    result.cell_residuals_by_axial_radial_index
  ):
    dx = axial_edges[axial_index + 1] - axial_edges[axial_index]
    for radial_index, residual in enumerate(residual_row):
      inner_radius = radial_edges[radial_index]
      outer_radius = radial_edges[radial_index + 1]
      volume = 3.141592653589793 * (
        outer_radius**2 - inner_radius**2
      ) * dx
      for component in range(4):
        integrated_cell_residual[component] += residual[component] * volume
      ####
    ####
  ####

  assert result.axial_cell_count == axial_count
  assert result.radial_cell_count == radial_count
  assert result.reconstruction is reconstruction
  assert integrated_cell_residual == pytest.approx(
    result.integrated_global_balance_by_component,
    rel=2.0e-12,
    abs=2.0e-8,
  )
####


def _radial_manufactured_state(
  inner_radius: float,
  outer_radius: float,
  *,
  point_radius: float | None = None,
):
  density = 1.0
  pressure = 100_000.0
  velocity_x = 1_100.0
  radial_rate = 20.0
  gamma = 1.4
  if point_radius is None:
    mean_radius = (2.0 / 3.0) * (
      outer_radius**3 - inner_radius**3
    ) / (outer_radius**2 - inner_radius**2)
    mean_radius_squared = 0.5 * (outer_radius**2 + inner_radius**2)
  else:
    mean_radius = point_radius
    mean_radius_squared = point_radius**2
  ####
  velocity_r = radial_rate * mean_radius
  total_energy = pressure / (gamma - 1.0) + 0.5 * density * (
    velocity_x**2 + radial_rate**2 * mean_radius_squared
  )
  return (
    density,
    density * velocity_x,
    density * velocity_r,
    total_energy,
  )
####


def _radial_manufactured_source(inner_radius: float, outer_radius: float):
  density = 1.0
  pressure = 100_000.0
  velocity_x = 1_100.0
  radial_rate = 20.0
  gamma = 1.4
  mean_radius = (2.0 / 3.0) * (
    outer_radius**3 - inner_radius**3
  ) / (outer_radius**2 - inner_radius**2)
  mean_radius_squared = 0.5 * (outer_radius**2 + inner_radius**2)
  energy_constant = gamma * pressure / (gamma - 1.0) + 0.5 * density * velocity_x**2
  energy_radial_coefficient = 0.5 * density * radial_rate**2
  return (
    2.0 * density * radial_rate,
    2.0 * density * velocity_x * radial_rate,
    3.0 * density * radial_rate**2 * mean_radius,
    2.0 * radial_rate * energy_constant
    + 4.0 * radial_rate * energy_radial_coefficient * mean_radius_squared,
  )
####


def _radial_manufactured_profile(radial_edges):
  gamma = 1.4
  face_states = tuple(
    _radial_manufactured_state(left, right)
    for left, right in zip(radial_edges, radial_edges[1:])
  )
  integrated_fluxes = [0.0, 0.0, 0.0, 0.0]
  for left, right, state in zip(
    radial_edges,
    radial_edges[1:],
    face_states,
  ):
    density, momentum_x, momentum_r, total_energy = state
    velocity_x = momentum_x / density
    velocity_r = momentum_r / density
    pressure = (gamma - 1.0) * (
      total_energy
      - 0.5 * (momentum_x**2 + momentum_r**2) / density
    )
    area = pi * (right**2 - left**2)
    face_flux = (
      momentum_x,
      momentum_x * velocity_x + pressure,
      momentum_x * velocity_r,
      velocity_x * (total_energy + pressure),
    )
    for component in range(4):
      integrated_fluxes[component] += area * face_flux[component]
    ####
  ####
  profile = MocEulerSourceBoundaryProfile(
    source_solver_id='manufactured-axisymmetric-no-swirl-v1',
    source_result_fingerprint='d' * 64,
    equation_of_state_id='calorically-perfect-gas-v1',
    geometry=MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL,
    x_station_m=0.0,
    transverse_face_edges_m=tuple(radial_edges),
    conservative_states_by_face=face_states,
    gamma_by_face=tuple(gamma for _ in face_states),
    gas_constant_J_kgK_by_face=tuple(287.05 for _ in face_states),
    reported_integrated_fluxes=tuple(integrated_fluxes),
  )
  return profile
####


def _radial_manufactured_relative_residual(
  radial_cell_count: int,
) -> tuple[tuple[float, float, float, float], tuple[float, float, float, float]]:
  exit_radius = 0.1
  radial_edges = tuple(
    exit_radius * index / radial_cell_count
    for index in range(radial_cell_count + 1)
  )
  profile = _radial_manufactured_profile(radial_edges)
  cell_states = tuple(
    _radial_manufactured_state(left, right)
    for left, right in zip(radial_edges, radial_edges[1:])
  )
  source_vectors = tuple(
    _radial_manufactured_source(left, right)
    for left, right in zip(radial_edges, radial_edges[1:])
  )
  outer_trace = _radial_manufactured_state(
    exit_radius,
    exit_radius,
    point_radius=exit_radius,
  )
  result = evaluate_axisymmetric_euler_finite_volume_residual(
    x_edges_m=(0.0, 0.05),
    radial_edges_m=radial_edges,
    conservative_states_by_axial_radial_cell=cell_states,
    source_profile=profile,
    outlet_states_by_radial_cell=cell_states,
    outer_radial_states_by_axial_cell=(outer_trace,),
    reconstruction=AxisymmetricEulerReconstruction.LINEAR_MINMOD,
    volumetric_source_by_axial_radial_cell=source_vectors,
  )
  squared_error_integral = [0.0, 0.0, 0.0, 0.0]
  squared_source_integral = [0.0, 0.0, 0.0, 0.0]
  for index, residual in enumerate(
    result.cell_residuals_by_axial_radial_index[0]
  ):
    volume = pi * (
      radial_edges[index + 1] ** 2 - radial_edges[index] ** 2
    ) * 0.05
    source = source_vectors[index]
    for component in range(4):
      squared_error_integral[component] += volume * residual[component] ** 2
      squared_source_integral[component] += volume * source[component] ** 2
    ####
  ####
  integrated_cell_residual = tuple(
    sum(
      residual[component]
      * pi
      * (radial_edges[index + 1] ** 2 - radial_edges[index] ** 2)
      * 0.05
      for index, residual in enumerate(
        result.cell_residuals_by_axial_radial_index[0]
      )
    )
    for component in range(4)
  )
  assert integrated_cell_residual == pytest.approx(
    result.integrated_global_balance_by_component,
    rel=2.0e-11,
    abs=1.0e-8,
  )
  relative_norms = tuple(
    sqrt(error / source)
    for error, source in zip(
      squared_error_integral,
      squared_source_integral,
      strict=True,
    )
  )
  assert result.reconstruction is AxisymmetricEulerReconstruction.LINEAR_MINMOD
  return relative_norms, result.max_absolute_residual_by_component  # type: ignore[return-value]
####


def test_axisymmetric_euler_manufactured_radial_residual_decreases_under_refinement():
  coarse_error, coarse_max = _radial_manufactured_relative_residual(8)
  medium_error, medium_max = _radial_manufactured_relative_residual(16)
  fine_error, fine_max = _radial_manufactured_relative_residual(32)

  assert max(coarse_error[:2] + medium_error[:2] + fine_error[:2]) < 1.0e-12
  assert all(
    medium_error[index] < coarse_error[index]
    and fine_error[index] < medium_error[index]
    for index in (2, 3)
  ), (coarse_error, medium_error, fine_error)
  assert max(coarse_max[:2] + medium_max[:2] + fine_max[:2]) < 1.0e-6
  assert all(
    medium_max[index] < coarse_max[index]
    and fine_max[index] < medium_max[index]
    for index in (2, 3)
  ), (coarse_max, medium_max, fine_max)
####


def _axial_manufactured_state(pressure: float):
  gamma = 1.4
  density = 1.0
  velocity_x = 1_000.0
  return (
    density,
    density * velocity_x,
    0.0,
    pressure / (gamma - 1.0) + 0.5 * density * velocity_x**2,
  )
####


def _axial_manufactured_profile(radial_edges, pressure_at_inlet: float):
  gamma = 1.4
  gas_constant = 287.05
  inlet_state = _axial_manufactured_state(pressure_at_inlet)
  reported_fluxes = [0.0, 0.0, 0.0, 0.0]
  for left, right in zip(radial_edges, radial_edges[1:]):
    area = pi * (right**2 - left**2)
    rho, momentum_x, _momentum_r, total_energy = inlet_state
    pressure = (gamma - 1.0) * (
      total_energy - 0.5 * momentum_x**2 / rho
    )
    flux = (
      momentum_x,
      momentum_x**2 / rho + pressure,
      0.0,
      (total_energy + pressure) * momentum_x / rho,
    )
    for component in range(4):
      reported_fluxes[component] += area * flux[component]
    ####
  ####
  return MocEulerSourceBoundaryProfile(
    source_solver_id='manufactured-axisymmetric-axial-v1',
    source_result_fingerprint='e' * 64,
    equation_of_state_id='calorically-perfect-gas-v1',
    geometry=MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL,
    x_station_m=0.0,
    transverse_face_edges_m=tuple(radial_edges),
    conservative_states_by_face=tuple(
      inlet_state for _ in range(len(radial_edges) - 1)
    ),
    gamma_by_face=tuple(
      gamma for _ in range(len(radial_edges) - 1)
    ),
    gas_constant_J_kgK_by_face=tuple(
      gas_constant for _ in range(len(radial_edges) - 1)
    ),
    reported_integrated_fluxes=tuple(reported_fluxes),
  )
####


@pytest.mark.parametrize('axial_cell_count', (4, 8, 16))
def test_axisymmetric_euler_linear_reconstruction_reproduces_axial_manufactured_field(
  axial_cell_count,
):
  length = 0.2
  pressure_at_inlet = 100_000.0
  pressure_gradient = 5_000.0
  velocity_x = 1_000.0
  gamma = 1.4
  radial_edges = (0.0, 0.025, 0.06, 0.1)
  x_edges = tuple(
    length * (index / axial_cell_count) ** 1.25
    for index in range(axial_cell_count + 1)
  )
  x_centers = tuple(
    0.5 * (left + right) for left, right in zip(x_edges, x_edges[1:])
  )
  profile = _axial_manufactured_profile(radial_edges, pressure_at_inlet)
  states = tuple(
    _axial_manufactured_state(
      pressure_at_inlet + pressure_gradient * x_centers[axial_index]
    )
    for axial_index in range(axial_cell_count)
    for _radial_index in range(len(radial_edges) - 1)
  )
  outlet_state = _axial_manufactured_state(
    pressure_at_inlet + pressure_gradient * length
  )
  source = (
    0.0,
    pressure_gradient,
    0.0,
    velocity_x * gamma / (gamma - 1.0) * pressure_gradient,
  )
  result = evaluate_axisymmetric_euler_finite_volume_residual(
    x_edges_m=x_edges,
    radial_edges_m=radial_edges,
    conservative_states_by_axial_radial_cell=states,
    source_profile=profile,
    outlet_states_by_radial_cell=tuple(
      outlet_state for _ in range(len(radial_edges) - 1)
    ),
    outer_radial_states_by_axial_cell=tuple(
      states[(index + 1) * (len(radial_edges) - 1) - 1]
      for index in range(axial_cell_count)
    ),
    reconstruction=AxisymmetricEulerReconstruction.LINEAR_MINMOD,
    volumetric_source_by_axial_radial_cell=tuple(
      source for _ in states
    ),
  )

  assert result.reconstruction is AxisymmetricEulerReconstruction.LINEAR_MINMOD
  assert result.reconstruction_fallback_count == 0
  for row in result.cell_residuals_by_axial_radial_index:
    for residual in row:
      assert abs(residual[0]) < 1.0e-8
      assert abs(residual[1] / source[1]) < 1.0e-8
      assert abs(residual[2]) < 1.0e-8
      assert abs(residual[3] / source[3]) < 1.0e-8
    ####
  ####
####


def test_axisymmetric_euler_pseudo_time_solves_axial_manufactured_field():
  length = 0.2
  pressure_at_inlet = 100_000.0
  pressure_gradient = 5_000.0
  velocity_x = 1_000.0
  gamma = 1.4
  radial_edges = (0.0, 0.025, 0.06, 0.1)
  x_edges = (0.0, 0.2**1.25 * length, 0.65**1.25 * length, length)
  x_centers = tuple(
    0.5 * (left + right) for left, right in zip(x_edges, x_edges[1:])
  )
  profile = _axial_manufactured_profile(radial_edges, pressure_at_inlet)
  expected_states = tuple(
    _axial_manufactured_state(
      pressure_at_inlet + pressure_gradient * x_centers[axial_index]
    )
    for axial_index in range(len(x_edges) - 1)
    for _radial_index in range(len(radial_edges) - 1)
  )
  initial_state = _axial_manufactured_state(pressure_at_inlet)
  outlet_state = _axial_manufactured_state(
    pressure_at_inlet + pressure_gradient * length
  )
  source = (
    0.0,
    pressure_gradient,
    0.0,
    velocity_x * gamma / (gamma - 1.0) * pressure_gradient,
  )

  solver_inputs = {
    'x_edges_m': x_edges,
    'radial_edges_m': radial_edges,
    'initial_conservative_states_by_axial_radial_cell': tuple(
      initial_state for _ in expected_states
    ),
    'source_profile': profile,
    'outlet_states_by_radial_cell': tuple(
      outlet_state for _ in range(len(radial_edges) - 1)
    ),
    'outer_radial_states_by_axial_cell': tuple(
      expected_states[(index + 1) * (len(radial_edges) - 1) - 1]
      for index in range(len(x_edges) - 1)
    ),
    'reconstruction': AxisymmetricEulerReconstruction.LINEAR_MINMOD,
    'volumetric_source_by_axial_radial_cell': tuple(
      source for _ in expected_states
    ),
    'cfl_number': 0.3,
    'normalized_residual_tolerance': 1.0e-8,
  }
  result = solve_axisymmetric_euler_pseudo_time(
    **solver_inputs,
    max_iterations=2_000,
  )

  assert result.status is AxisymmetricEulerPseudoTimeStatus.CONVERGED
  assert result.converged
  assert result.iteration_count > 0
  assert len(result.residual_history) == result.iteration_count + 1
  assert result.residual_history[-1] < result.residual_history[0]
  assert result.max_normalized_residual <= 1.0e-8
  assert result.global_relative_balance_residual <= 1.0e-8
  for actual, expected in zip(
    result.conservative_states_by_axial_radial_cell,
    expected_states,
    strict=True,
  ):
    assert actual[0] == pytest.approx(expected[0], rel=2.0e-7)
    assert actual[1] == pytest.approx(expected[1], rel=2.0e-7)
    assert actual[2] == pytest.approx(expected[2], abs=1.0e-5)
    assert actual[3] == pytest.approx(expected[3], rel=2.0e-7)
  ####
  assert result.source_output_match_verified is False
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
  exhausted = solve_axisymmetric_euler_pseudo_time(
    **solver_inputs,
    max_iterations=0,
  )
  assert exhausted.status is AxisymmetricEulerPseudoTimeStatus.MAX_ITERATIONS
  assert exhausted.iteration_count == 0
  assert not exhausted.converged
  assert len(exhausted.residual_history) == 1
####


def test_axisymmetric_euler_pseudo_time_solves_radial_manufactured_field():
  exit_radius = 0.1
  radial_cell_count = 4
  radial_edges = tuple(
    exit_radius * index / radial_cell_count
    for index in range(radial_cell_count + 1)
  )
  profile = _radial_manufactured_profile(radial_edges)
  states = tuple(
    _radial_manufactured_state(left, right)
    for left, right in zip(radial_edges, radial_edges[1:])
  )
  sources = tuple(
    _radial_manufactured_source(left, right)
    for left, right in zip(radial_edges, radial_edges[1:])
  )
  outer_state = _radial_manufactured_state(
    exit_radius,
    exit_radius,
    point_radius=exit_radius,
  )

  result = solve_axisymmetric_euler_pseudo_time(
    x_edges_m=(0.0, 0.05),
    radial_edges_m=radial_edges,
    initial_conservative_states_by_axial_radial_cell=states,
    source_profile=profile,
    outlet_states_by_radial_cell=states,
    outer_radial_states_by_axial_cell=(outer_state,),
    reconstruction=AxisymmetricEulerReconstruction.LINEAR_MINMOD,
    volumetric_source_by_axial_radial_cell=sources,
    cfl_number=0.25,
    max_iterations=2_000,
    normalized_residual_tolerance=1.0e-10,
  )

  assert result.status is AxisymmetricEulerPseudoTimeStatus.CONVERGED
  assert result.iteration_count > 0
  assert result.residual_history[-1] < result.residual_history[0]
  assert result.max_normalized_residual <= 1.0e-10
  assert result.global_relative_balance_residual <= 1.0e-10
  for state in result.conservative_states_by_axial_radial_cell:
    assert state[0] > 0.0
    assert state[3] - 0.5 * (state[1] ** 2 + state[2] ** 2) / state[0] > 0.0
  ####
  assert result.source_output_match_verified is False
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
####


@pytest.mark.parametrize(
  ('axial_cell_count', 'cfl_number'),
  (
    (2, 0.2),
    (2, 0.4),
    (4, 0.2),
    (4, 0.4),
    (8, 0.2),
    (8, 0.4),
  ),
)
def test_axisymmetric_euler_pseudo_time_axial_mesh_and_cfl_sensitivity(
  axial_cell_count,
  cfl_number,
):
  length = 0.2
  pressure_at_inlet = 100_000.0
  pressure_gradient = 5_000.0
  velocity_x = 1_000.0
  gamma = 1.4
  radial_edges = (0.0, 0.025, 0.06, 0.1)
  x_edges = tuple(
    length * (index / axial_cell_count) ** 1.25
    for index in range(axial_cell_count + 1)
  )
  x_centers = tuple(
    0.5 * (left + right) for left, right in zip(x_edges, x_edges[1:])
  )
  profile = _axial_manufactured_profile(radial_edges, pressure_at_inlet)
  expected_states = tuple(
    _axial_manufactured_state(
      pressure_at_inlet + pressure_gradient * x_centers[axial_index]
    )
    for axial_index in range(axial_cell_count)
    for _radial_index in range(len(radial_edges) - 1)
  )
  initial_state = _axial_manufactured_state(pressure_at_inlet)
  outlet_state = _axial_manufactured_state(
    pressure_at_inlet + pressure_gradient * length
  )
  source = (
    0.0,
    pressure_gradient,
    0.0,
    velocity_x * gamma / (gamma - 1.0) * pressure_gradient,
  )

  result = solve_axisymmetric_euler_pseudo_time(
    x_edges_m=x_edges,
    radial_edges_m=radial_edges,
    initial_conservative_states_by_axial_radial_cell=tuple(
      initial_state for _ in expected_states
    ),
    source_profile=profile,
    outlet_states_by_radial_cell=tuple(
      outlet_state for _ in range(len(radial_edges) - 1)
    ),
    outer_radial_states_by_axial_cell=tuple(
      expected_states[(index + 1) * (len(radial_edges) - 1) - 1]
      for index in range(axial_cell_count)
    ),
    reconstruction=AxisymmetricEulerReconstruction.LINEAR_MINMOD,
    volumetric_source_by_axial_radial_cell=tuple(
      source for _ in expected_states
    ),
    cfl_number=cfl_number,
    max_iterations=2_000,
    normalized_residual_tolerance=1.0e-8,
  )

  assert result.status is AxisymmetricEulerPseudoTimeStatus.CONVERGED
  assert result.residual_history[-1] < result.residual_history[0]
  assert result.max_normalized_residual <= 1.0e-8
  assert result.global_relative_balance_residual <= 1.0e-8
  for actual, expected in zip(
    result.conservative_states_by_axial_radial_cell,
    expected_states,
    strict=True,
  ):
    for component in (0, 1, 3):
      assert actual[component] == pytest.approx(expected[component], rel=1.0e-6)
    ####
    assert actual[2] == pytest.approx(expected[2], abs=2.0e-5)
  ####
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
####
