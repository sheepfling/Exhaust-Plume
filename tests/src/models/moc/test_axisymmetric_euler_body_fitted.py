from dataclasses import replace
from math import pi, sqrt

import pytest

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.moc import (
  AxisymmetricBodyFittedEulerResidual,
  advance_axisymmetric_contact_shape_from_kinematics,
  evaluate_axisymmetric_body_fitted_euler_residual,
)
from exhaust_plume.models.moc.axisymmetric_euler_boundary import (
  resolve_axisymmetric_euler_pressure_outlet_state,
)
from exhaust_plume.models.moc.axisymmetric_euler_body_fitted_solver import (
  AxisymmetricBodyFittedCoupledRootStatus,
  AxisymmetricBodyFittedOutletBoundaryMode,
  AxisymmetricBodyFittedPseudoTimeRequest,
  AxisymmetricBodyFittedPseudoTimeStatus,
  _coupled_root_jacobian_sparsity,
  _coupled_root_residual_vector,
  _decode_coupled_root_variables,
  _encode_coupled_root_variables,
  _evaluate_request,
  _fixed_cell_balance_scales,
  solve_axisymmetric_body_fitted_euler_coupled_root,
  solve_axisymmetric_body_fitted_euler_pseudo_time,
)
from exhaust_plume.models.moc.euler_source_boundary import (
  build_moc_euler_uniform_nozzle_exit_profile,
)
from exhaust_plume.models.nozzle import (
  NozzleGeometry,
  ThroatConfiguration,
  derive_nozzle_exit_from_geometry,
)


def _source_profile(*, total_pressure_Pa=500_000.0, radial_cell_count=2):
  gas = CaloricallyPerfectGas.dry_air()
  geometry = NozzleGeometry(
    geometry_id='axisymmetric-body-fitted-test',
    throat=ThroatConfiguration(area_m2=0.002),
    exit_area_m2=0.01,
  )
  exit_state = derive_nozzle_exit_from_geometry(
    geometry,
    total_pressure_Pa=total_pressure_Pa,
    total_temperature_K=1200.0,
    gas=gas,
  )
  radial_edges = tuple(
    exit_state.radius_m * index / radial_cell_count
    for index in range(radial_cell_count + 1)
  )
  profile = build_moc_euler_uniform_nozzle_exit_profile(
    exit_state,
    nozzle_geometry=geometry,
    transverse_face_edges_m=radial_edges,
  )
  return exit_state, profile
####


def _state(*, density=1.4, velocity_x=400.0, velocity_r=0.0, pressure=80_000.0):
  gamma = 1.4
  momentum_x = density * velocity_x
  momentum_r = density * velocity_r
  energy = pressure / (gamma - 1.0) + 0.5 * density * (
    velocity_x**2 + velocity_r**2
  )
  return density, momentum_x, momentum_r, energy
####


def _solve(
  *,
  exit_state,
  profile,
  x_edges=(0.0, 0.1, 0.3),
  contact_radii=None,
  states=None,
  outlet_states=None,
  ambient_pressure=None,
  volumetric_sources=None,
):
  radial_count = profile.face_count
  axial_count = len(x_edges) - 1
  if contact_radii is None:
    radius = profile.transverse_face_edges_m[-1]
    contact_radii = tuple(
      radius * (1.0 + 0.15 * index)
      for index in range(axial_count + 1)
    )
  ####
  if states is None:
    state = _state(pressure=exit_state.static_pressure_Pa)
    states = tuple(state for _ in range(axial_count * radial_count))
  ####
  if outlet_states is None:
    outlet_states = profile.conservative_states_by_face
  ####
  if ambient_pressure is None:
    ambient_pressure = exit_state.static_pressure_Pa
  ####
  return evaluate_axisymmetric_body_fitted_euler_residual(
    x_edges_m=x_edges,
    contact_radii_by_axial_station_m=contact_radii,
    conservative_states_by_axial_radial_cell=states,
    source_profile=profile,
    outlet_states_by_radial_cell=outlet_states,
    ambient_pressure_Pa=ambient_pressure,
    volumetric_source_by_axial_radial_cell=volumetric_sources,
  )
####


def _pseudo_time_request(
  *,
  exit_state,
  profile,
  initial_states=None,
  contact_radii=None,
  outlet_states=None,
  ambient_pressure=None,
  outlet_boundary_mode=(
    AxisymmetricBodyFittedOutletBoundaryMode.FIXED_CONSERVATIVE_TRACE
  ),
  outlet_static_pressure=None,
  **kwargs,
):
  x_edges = kwargs.pop('x_edges_m', (profile.x_station_m, 0.1, 0.3))
  axial_count = len(x_edges) - 1
  inlet_radius = profile.transverse_face_edges_m[-1]
  if contact_radii is None:
    contact_radii = tuple(inlet_radius for _ in range(axial_count + 1))
  ####
  if initial_states is None:
    initial_states = tuple(
      state
      for _ in range(axial_count)
      for state in profile.conservative_states_by_face
    )
  ####
  if (
    outlet_states is None
    and outlet_boundary_mode
    is AxisymmetricBodyFittedOutletBoundaryMode.FIXED_CONSERVATIVE_TRACE
  ):
    outlet_states = profile.conservative_states_by_face
  ####
  if ambient_pressure is None:
    ambient_pressure = exit_state.static_pressure_Pa
  ####
  return AxisymmetricBodyFittedPseudoTimeRequest(
    x_edges_m=x_edges,
    initial_contact_radii_by_axial_station_m=contact_radii,
    initial_conservative_states_by_axial_radial_cell=initial_states,
    source_profile=profile,
    outlet_states_by_radial_cell=outlet_states,
    ambient_pressure_Pa=ambient_pressure,
    outlet_boundary_mode=outlet_boundary_mode,
    outlet_static_pressure_Pa=outlet_static_pressure,
    **kwargs,
  )
####


def _primitive_pressure(state, gamma=1.4):
  density, momentum_x, momentum_r, total_energy = state
  return (gamma - 1.0) * (
    total_energy
    - 0.5 * (momentum_x * momentum_x + momentum_r * momentum_r) / density
  )
####


def _primitive_properties(state, gamma=1.4):
  density, momentum_x, momentum_r, total_energy = state
  velocity_x = momentum_x / density
  velocity_r = momentum_r / density
  pressure = _primitive_pressure(state, gamma)
  sound_speed = sqrt(gamma * pressure / density)
  return density, velocity_x, velocity_r, pressure, sound_speed
####


def test_subsonic_characteristic_outlet_consumes_pressure_and_preserves_outgoing_data():
  interior = _state(
    density=1.0,
    velocity_x=200.0,
    velocity_r=35.0,
    pressure=100_000.0,
  )
  resolved = resolve_axisymmetric_euler_pressure_outlet_state(
    interior,
    gamma=1.4,
    requested_static_pressure_Pa=99_000.0,
  )

  assert resolved.pressure_consumed
  assert resolved.interior_normal_mach < 1.0
  assert resolved.boundary_normal_mach < 1.0
  assert _primitive_pressure(resolved.boundary_conservative_state) == pytest.approx(
    99_000.0
  )
  boundary_density = resolved.boundary_conservative_state[0]
  assert resolved.boundary_conservative_state[2] / boundary_density == pytest.approx(
    35.0
  )
  inner = _primitive_properties(interior)
  boundary = _primitive_properties(resolved.boundary_conservative_state)
  assert inner[3] / inner[0] ** 1.4 == pytest.approx(
    boundary[3] / boundary[0] ** 1.4
  )
  assert inner[1] + 2.0 * inner[4] / 0.4 == pytest.approx(
    boundary[1] + 2.0 * boundary[4] / 0.4
  )
  assert resolved.outgoing_riemann_invariant_m_s is not None
  assert resolved.as_report()['production_claim_allowed'] is False
####


def test_supersonic_characteristic_outlet_extrapolates_without_consuming_pressure():
  interior = _state(
    density=1.4,
    velocity_x=600.0,
    velocity_r=35.0,
    pressure=100_000.0,
  )
  resolved = resolve_axisymmetric_euler_pressure_outlet_state(
    interior,
    gamma=1.4,
    requested_static_pressure_Pa=20_000.0,
  )

  assert resolved.interior_normal_mach > 1.0
  assert resolved.boundary_conservative_state == interior
  assert not resolved.pressure_consumed
  assert resolved.outgoing_riemann_invariant_m_s is None
####


def test_characteristic_outlet_rejects_reverse_flow_and_unreachable_pressure():
  with pytest.raises(ValueError, match='positive axial outflow'):
    resolve_axisymmetric_euler_pressure_outlet_state(
      _state(velocity_x=-10.0),
      gamma=1.4,
      requested_static_pressure_Pa=80_000.0,
    )
  ####
  with pytest.raises(ValueError, match='no outward subsonic characteristic'):
    resolve_axisymmetric_euler_pressure_outlet_state(
      _state(density=1.0, velocity_x=200.0, pressure=100_000.0),
      gamma=1.4,
      requested_static_pressure_Pa=300_000.0,
    )
  ####
####


def test_body_fitted_solver_reports_supersonic_pressure_outlet_as_unconsumed():
  exit_state, profile = _source_profile()
  request = _pseudo_time_request(
    exit_state=exit_state,
    profile=profile,
    outlet_states=None,
    outlet_boundary_mode=(
      AxisymmetricBodyFittedOutletBoundaryMode.CHARACTERISTIC_STATIC_PRESSURE
    ),
    outlet_static_pressure=0.5 * exit_state.static_pressure_Pa,
  )

  result = solve_axisymmetric_body_fitted_euler_pseudo_time(request)
  report = result.as_report()
  audits = report['outlet_boundary_audit_by_radial_cell']

  assert result.status is AxisymmetricBodyFittedPseudoTimeStatus.CONVERGED
  assert report['outlet_boundary_mode'] == 'characteristic-static-pressure'
  assert len(audits) == profile.face_count
  assert all(audit['interior_normal_mach'] > 1.0 for audit in audits)
  assert all(audit['pressure_consumed'] is False for audit in audits)
  assert report['global_coupling_verified'] is False
  assert report['production_claim_allowed'] is False
####


def test_body_fitted_solver_resolves_pressure_per_subsonic_and_supersonic_face():
  exit_state, profile = _source_profile()
  subsonic = _state(
    density=1.0,
    velocity_x=200.0,
    pressure=100_000.0,
  )
  supersonic = _state(
    density=1.4,
    velocity_x=600.0,
    pressure=100_000.0,
  )
  request = _pseudo_time_request(
    exit_state=exit_state,
    profile=profile,
    initial_states=(subsonic, supersonic, subsonic, supersonic),
    outlet_states=None,
    outlet_boundary_mode=(
      AxisymmetricBodyFittedOutletBoundaryMode.CHARACTERISTIC_STATIC_PRESSURE
    ),
    outlet_static_pressure=99_000.0,
    max_iterations=0,
  )

  result = solve_axisymmetric_body_fitted_euler_pseudo_time(request)
  audits = result.as_report()['outlet_boundary_audit_by_radial_cell']

  assert result.status is AxisymmetricBodyFittedPseudoTimeStatus.MAX_ITERATIONS
  assert len(audits) == 2
  assert [audit['pressure_consumed'] for audit in audits] == [True, False]
  assert audits[0]['boundary_normal_mach'] < 1.0
  assert audits[1]['boundary_normal_mach'] > 1.0
  assert audits[0]['requested_static_pressure_Pa'] == 99_000.0
####


def test_body_fitted_residual_builds_conical_shells_and_counts_shape_rows():
  exit_state, profile = _source_profile()
  result = _solve(exit_state=exit_state, profile=profile)

  assert isinstance(result, AxisymmetricBodyFittedEulerResidual)
  assert result.axial_cell_count == 2
  assert result.radial_cell_count == 2
  assert result.field_unknown_count == 16
  assert result.contact_shape_unknown_count == 2
  assert result.contact_kinematic_residual_count == 2
  assert result.radial_face_edges_by_axial_station_m[0] == (
    profile.transverse_face_edges_m
  )
  assert result.contact_panel_results_by_axial_cell[0].panel.radius_start_m == (
    profile.transverse_face_edges_m[-1]
  )
  assert result.source_profile_flux_replay_verified
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
####


def test_body_fitted_mesh_cell_volumes_reconcile_to_integrated_frustum_volume():
  exit_state, profile = _source_profile()
  inlet_radius = profile.transverse_face_edges_m[-1]
  result = _solve(
    exit_state=exit_state,
    profile=profile,
    x_edges=(0.0, 2.0),
    contact_radii=(inlet_radius, 2.0 * inlet_radius),
  )

  integrated_volume = sum(
    volume
    for row in result.cell_volumes_m3_by_axial_radial_index
    for volume in row
  )
  expected_volume = (
    pi
    * 2.0
    / 3.0
    * (inlet_radius**2 + 2.0 * inlet_radius**2 + 4.0 * inlet_radius**2)
  )
  assert integrated_volume == pytest.approx(expected_volume, rel=2.0e-14)
####


def test_body_fitted_static_pressure_contact_cancels_radial_geometric_source():
  exit_state, profile = _source_profile()
  pressure = exit_state.static_pressure_Pa
  result = _solve(
    exit_state=exit_state,
    profile=profile,
    states=tuple(_state(velocity_x=0.0, pressure=pressure) for _ in range(4)),
    outlet_states=tuple(
      _state(velocity_x=0.0, pressure=pressure)
      for _ in range(profile.face_count)
    ),
    ambient_pressure=pressure,
  )

  radial_residuals = tuple(
    state[2]
    for row in result.cell_residuals_by_axial_radial_index
    for state in row
  )
  assert radial_residuals == pytest.approx((0.0, 0.0, 0.0, 0.0), abs=2.0e-8)
  assert tuple(
    panel.pressure_residual_Pa
    for panel in result.contact_panel_results_by_axial_cell
  ) == pytest.approx((0.0, 0.0))
  assert tuple(
    panel.interior_normal_velocity_m_s
    for panel in result.contact_panel_results_by_axial_cell
  ) == pytest.approx((0.0, 0.0))
####


def test_body_fitted_cell_residuals_reconcile_with_global_boundary_balance():
  exit_state, profile = _source_profile()
  states = (
    _state(pressure=exit_state.static_pressure_Pa),
    _state(velocity_x=390.0, velocity_r=3.0, pressure=90_000.0),
    _state(velocity_x=410.0, velocity_r=-2.0, pressure=75_000.0),
    _state(velocity_x=420.0, velocity_r=4.0, pressure=82_000.0),
  )
  result = _solve(
    exit_state=exit_state,
    profile=profile,
    states=states,
    volumetric_sources=(
      (0.1, 0.2, -0.3, 0.4),
      (0.2, -0.1, 0.5, 0.3),
      (-0.2, 0.4, -0.1, 0.2),
      (0.3, -0.2, 0.2, -0.1),
    ),
  )
  integrated_cell_residual = [0.0] * 4
  for axial_index, row in enumerate(result.cell_residuals_by_axial_radial_index):
    for radial_index, residual in enumerate(row):
      volume = result.cell_volumes_m3_by_axial_radial_index[axial_index][radial_index]
      for component in range(4):
        integrated_cell_residual[component] += residual[component] * volume
      ####
    ####
  ####

  assert integrated_cell_residual == pytest.approx(
    result.integrated_global_balance_by_component,
    rel=3.0e-12,
    abs=2.0e-8,
  )
  assert result.integrated_global_balance_by_component == pytest.approx(
    tuple(
      result.integrated_boundary_flux_by_component[index]
      - result.integrated_geometric_source_by_component[index]
      - result.integrated_volumetric_source_by_component[index]
      for index in range(4)
    ),
    rel=2.0e-12,
    abs=2.0e-10,
  )
####


def test_body_fitted_balance_replay_allows_only_assembly_scale_roundoff():
  exit_state, profile = _source_profile()
  result = _solve(exit_state=exit_state, profile=profile)
  legacy_construction = replace(
    result,
    integrated_cell_assembly_term_abs_sum_by_component=None,
  )
  assert (
    legacy_construction.integrated_cell_assembly_term_abs_sum_by_component
    is not None
  )
  assert (
    len(legacy_construction.integrated_cell_assembly_term_abs_sum_by_component)
    == 4
  )
  component = 3
  scale = result.integrated_cell_assembly_term_abs_sum_by_component[component]
  current = result.integrated_global_balance_by_component[component]
  tolerance = max(5.0e-10, 5.0e-12 * max(scale, abs(current)))

  def with_energy_boundary_offset(offset):
    boundary = list(result.integrated_boundary_flux_by_component)
    balance = list(result.integrated_global_balance_by_component)
    boundary[component] += offset
    balance[component] = (
      boundary[component]
      - result.integrated_geometric_source_by_component[component]
      - result.integrated_volumetric_source_by_component[component]
    )
    return replace(
      result,
      integrated_boundary_flux_by_component=tuple(boundary),
      integrated_global_balance_by_component=tuple(balance),
    )
  ####

  tolerated_roundoff = with_energy_boundary_offset(0.1 * tolerance)
  assert tolerated_roundoff.production_claim_allowed is False

  with pytest.raises(ValueError, match='cell residuals must reconcile'):
    with_energy_boundary_offset(20.0 * tolerance)
  ####
####


@pytest.mark.parametrize(
  ('kwargs', 'message'),
  (
    ({'contact_radii': (0.9, 1.0, 1.1)}, 'exactly match the source profile'),
    ({'contact_radii': (1.0,)}, 'one contact radius is required'),
    ({'outlet_states': ()}, 'one outlet boundary state is required'),
    ({'ambient_pressure': 0.0}, 'ambient_pressure_Pa must be finite and positive'),
  ),
)
def test_body_fitted_residual_rejects_inconsistent_boundary_geometry(kwargs, message):
  exit_state, profile = _source_profile()
  with pytest.raises(ValueError, match=message):
    _solve(exit_state=exit_state, profile=profile, **kwargs)
  ####
####


def test_contact_shape_update_integrates_the_no_penetration_slope():
  exit_state, profile = _source_profile()
  inlet_radius = profile.transverse_face_edges_m[-1]
  state = _state(
    velocity_x=400.0,
    velocity_r=20.0,
    pressure=exit_state.static_pressure_Pa,
  )
  residual = _solve(
    exit_state=exit_state,
    profile=profile,
    x_edges=(0.0, 0.1, 0.3),
    contact_radii=(inlet_radius, 1.15 * inlet_radius, 1.3 * inlet_radius),
    states=tuple(state for _ in range(4)),
  )

  update = advance_axisymmetric_contact_shape_from_kinematics(residual)

  assert update.updated_contact_radii_m == pytest.approx(
    (inlet_radius, inlet_radius + 0.005, inlet_radius + 0.015)
  )
  assert update.contact_radius_change_by_station_m[0] == pytest.approx(0.0)
  assert update.normal_velocity_after_by_panel_m_s == pytest.approx(
    (0.0, 0.0), abs=1.0e-12
  )
  assert max(abs(value) for value in update.normal_velocity_before_by_panel_m_s) > 1.0
  assert update.global_coupling_verified is False
  assert update.production_claim_allowed is False
####


def test_contact_shape_update_under_relaxation_replays_the_partial_step():
  exit_state, profile = _source_profile()
  inlet_radius = profile.transverse_face_edges_m[-1]
  state = _state(
    velocity_x=400.0,
    velocity_r=20.0,
    pressure=exit_state.static_pressure_Pa,
  )
  residual = _solve(
    exit_state=exit_state,
    profile=profile,
    contact_radii=(inlet_radius, inlet_radius, inlet_radius),
    states=tuple(state for _ in range(4)),
  )

  update = advance_axisymmetric_contact_shape_from_kinematics(
    residual,
    relaxation=0.5,
  )

  assert update.updated_contact_radii_m == pytest.approx(
    (inlet_radius, inlet_radius + 0.0025, inlet_radius + 0.00625)
  )
  assert all(abs(value) > 0.0 for value in update.normal_velocity_after_by_panel_m_s)
####


@pytest.mark.parametrize(
  ('velocity_x', 'velocity_r', 'relaxation', 'message'),
  (
    (0.0, 0.0, 1.0, 'no positive downstream axial velocity'),
    (400.0, -1000.0, 1.0, 'leaves positive radius'),
    (400.0, 20.0, 0.0, 'relaxation must be finite and in'),
  ),
)
def test_contact_shape_update_rejects_invalid_kinematic_steps(
  velocity_x,
  velocity_r,
  relaxation,
  message,
):
  exit_state, profile = _source_profile()
  state = _state(
    velocity_x=velocity_x,
    velocity_r=velocity_r,
    pressure=exit_state.static_pressure_Pa,
  )
  residual = _solve(
    exit_state=exit_state,
    profile=profile,
    states=tuple(state for _ in range(4)),
  )

  with pytest.raises(ValueError, match=message):
    advance_axisymmetric_contact_shape_from_kinematics(
      residual,
      relaxation=relaxation,
    )
  ####
####


def test_body_fitted_pseudo_time_accepts_an_exact_uniform_fixed_point():
  exit_state, profile = _source_profile()
  request = _pseudo_time_request(exit_state=exit_state, profile=profile)

  result = solve_axisymmetric_body_fitted_euler_pseudo_time(request)

  assert result.status is AxisymmetricBodyFittedPseudoTimeStatus.CONVERGED
  assert result.iteration_count == 0
  assert result.normalized_field_residual <= request.normalized_field_residual_tolerance
  assert result.global_relative_balance_residual <= request.global_balance_tolerance
  assert (
    result.max_relative_contact_pressure_residual
    <= request.relative_contact_pressure_tolerance
  )
  assert (
    result.max_contact_normal_velocity_fraction
    <= request.contact_normal_velocity_fraction_tolerance
  )
  assert (
    result.max_relative_contact_shape_change
    <= request.relative_contact_shape_change_tolerance
  )
  assert result.global_coupling_verified is False
  assert result.source_output_match_verified is False
  assert result.production_claim_allowed is False
####


def test_body_fitted_pseudo_time_updates_state_and_contact_together():
  exit_state, profile = _source_profile()
  inlet_radius = profile.transverse_face_edges_m[-1]
  initial_state = _state(
    velocity_x=400.0,
    velocity_r=20.0,
    pressure=exit_state.static_pressure_Pa,
  )
  initial_states = tuple(initial_state for _ in range(4))
  initial_radii = (inlet_radius, inlet_radius, inlet_radius)
  request = _pseudo_time_request(
    exit_state=exit_state,
    profile=profile,
    initial_states=initial_states,
    contact_radii=initial_radii,
    max_iterations=1,
    cfl_number=0.1,
    contact_shape_relaxation=0.2,
  )

  result = solve_axisymmetric_body_fitted_euler_pseudo_time(request)

  assert result.status is AxisymmetricBodyFittedPseudoTimeStatus.MAX_ITERATIONS
  assert result.iteration_count == 1
  assert result.conservative_states_by_axial_radial_cell != initial_states
  assert result.contact_radii_by_axial_station_m != initial_radii
  assert len(result.residual_history) == result.iteration_count + 1
  assert result.final_residual.source_profile_fingerprint == (
    profile.source_result_fingerprint
  )
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
####


def test_body_fitted_pseudo_time_converges_a_perturbed_fixed_boundary_field():
  exit_state, profile = _source_profile()
  source_density = profile.conservative_states_by_face[0][0]
  initial_state = _state(
    density=1.05 * source_density,
    velocity_x=0.95 * exit_state.axial_velocity_mps,
    pressure=0.98 * exit_state.static_pressure_Pa,
  )
  request = _pseudo_time_request(
    exit_state=exit_state,
    profile=profile,
    initial_states=tuple(initial_state for _ in range(4)),
    cfl_number=0.1,
    contact_shape_relaxation=0.2,
    max_iterations=1000,
    normalized_field_residual_tolerance=1.0e-5,
    global_balance_tolerance=1.0e-5,
    relative_contact_pressure_tolerance=1.0e-4,
    contact_normal_velocity_fraction_tolerance=1.0e-4,
    relative_contact_shape_change_tolerance=1.0e-5,
  )

  result = solve_axisymmetric_body_fitted_euler_pseudo_time(request)

  assert result.status is AxisymmetricBodyFittedPseudoTimeStatus.CONVERGED
  assert result.iteration_count <= request.max_iterations
  assert result.normalized_field_residual <= request.normalized_field_residual_tolerance
  assert result.global_relative_balance_residual <= request.global_balance_tolerance
  assert (
    result.max_relative_contact_pressure_residual
    <= request.relative_contact_pressure_tolerance
  )
  assert (
    result.max_contact_normal_velocity_fraction
    <= request.contact_normal_velocity_fraction_tolerance
  )
  assert (
    result.max_relative_contact_shape_change
    <= request.relative_contact_shape_change_tolerance
  )
  assert result.final_residual.source_profile_flux_replay_verified
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
####


def test_underexpanded_body_fitted_case_passes_roundoff_replay_but_stays_research_only():
  exit_state, profile = _source_profile(total_pressure_Pa=10_000_000.0)
  request = _pseudo_time_request(
    exit_state=exit_state,
    profile=profile,
    x_edges_m=(0.0, 0.05, 0.1, 0.15, 0.2),
    ambient_pressure=101_325.0,
    outlet_boundary_mode=(
      AxisymmetricBodyFittedOutletBoundaryMode.CHARACTERISTIC_STATIC_PRESSURE
    ),
    outlet_static_pressure=101_325.0,
    cfl_number=0.1,
    contact_shape_relaxation=0.2,
    max_iterations=1200,
  )

  result = solve_axisymmetric_body_fitted_euler_pseudo_time(request)

  assert result.status is AxisymmetricBodyFittedPseudoTimeStatus.MAX_ITERATIONS
  assert result.iteration_count == request.max_iterations
  reported_scale = result.final_residual.as_report()[
    'integrated_cell_assembly_term_abs_sum_by_component'
  ]
  assert (
    reported_scale
    == result.final_residual.integrated_cell_assembly_term_abs_sum_by_component
  )
  assert result.max_relative_contact_pressure_residual > (
    request.relative_contact_pressure_tolerance
  )
  assert result.converged is False
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
####


def test_coupled_root_solves_a_perturbed_pressure_matched_field_and_contact():
  exit_state, profile = _source_profile()
  gamma = profile.gamma_by_face[0]
  perturbed_states = []
  for source_state in profile.conservative_states_by_face:
    density = source_state[0] * 1.02
    velocity_x = source_state[1] / source_state[0] * 0.99
    velocity_r = 4.0
    source_pressure = (gamma - 1.0) * (
      source_state[3]
      - 0.5
      * (source_state[1] ** 2 + source_state[2] ** 2)
      / source_state[0]
    )
    pressure = source_pressure * 1.01
    energy = pressure / (gamma - 1.0) + 0.5 * density * (
      velocity_x**2 + velocity_r**2
    )
    perturbed_states.append(
      (density, density * velocity_x, density * velocity_r, energy)
    )
  ####
  x_edges = (0.0, 0.1, 0.2)
  radius = profile.transverse_face_edges_m[-1]
  request = _pseudo_time_request(
    exit_state=exit_state,
    profile=profile,
    x_edges_m=x_edges,
    initial_states=tuple(perturbed_states * 2),
    contact_radii=(radius, 1.03 * radius, 1.06 * radius),
    ambient_pressure=exit_state.static_pressure_Pa,
  )

  result = solve_axisymmetric_body_fitted_euler_coupled_root(request)

  assert result.status is AxisymmetricBodyFittedCoupledRootStatus.CONVERGED
  assert result.optimizer_success
  assert result.variable_count == result.equation_count == 18
  assert result.max_scaled_equation_residual <= result.residual_tolerance
  assert result.normalized_field_residual <= request.normalized_field_residual_tolerance
  assert result.global_relative_balance_residual <= request.global_balance_tolerance
  assert (
    result.max_relative_contact_pressure_residual
    <= request.relative_contact_pressure_tolerance
  )
  assert (
    result.max_contact_normal_velocity_fraction
    <= request.contact_normal_velocity_fraction_tolerance
  )
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
####


def test_coupled_root_sparse_jacobian_pattern_covers_numerical_stencil():
  import numpy as np

  exit_state, profile = _source_profile(radial_cell_count=3)
  gamma = profile.gamma_by_face[0]
  initial_states = []
  for index in range(6):
    base = profile.conservative_states_by_face[index % profile.face_count]
    base_density = base[0]
    density = base_density * (1.0 + 0.01 * (index + 1))
    velocity_x = (base[1] / base_density) * (1.0 + 0.002 * (index + 1))
    velocity_r = 0.25 * (index - 2)
    base_pressure = (gamma - 1.0) * (
      base[3] - 0.5 * (base[1] ** 2 + base[2] ** 2) / base_density
    )
    pressure = base_pressure * (1.0 + 0.005 * (index + 1))
    energy = pressure / (gamma - 1.0) + 0.5 * density * (
      velocity_x**2 + velocity_r**2
    )
    initial_states.append(
      (density, density * velocity_x, density * velocity_r, energy)
    )
  ####
  inlet_radius = profile.transverse_face_edges_m[-1]
  request = _pseudo_time_request(
    exit_state=exit_state,
    profile=profile,
    x_edges_m=(0.0, 0.1, 0.2),
    initial_states=tuple(initial_states),
    contact_radii=(inlet_radius, 1.01 * inlet_radius, 1.02 * inlet_radius),
    ambient_pressure=exit_state.static_pressure_Pa,
  )
  initial_states = request.initial_conservative_states_by_axial_radial_cell
  initial_radii = request.initial_contact_radii_by_axial_station_m
  initial_residual = _evaluate_request(request, initial_states, initial_radii)
  scales = _fixed_cell_balance_scales(
    request,
    initial_residual,
    initial_states,
  )
  variables = np.asarray(
    _encode_coupled_root_variables(request, initial_states, initial_radii),
    dtype=float,
  )
  sparsity = _coupled_root_jacobian_sparsity(request).toarray()

  def evaluate(candidate):
    states, radii = _decode_coupled_root_variables(request, candidate)
    residual = _evaluate_request(request, states, radii)
    return np.asarray(
      _coupled_root_residual_vector(request, residual, states, scales),
      dtype=float,
    )
  ####

  assert sparsity.shape == (len(variables), len(variables))
  assert sparsity.dtype == np.bool_
  assert int(sparsity.sum()) < sparsity.size
  for column in range(len(variables)):
    step = 1.0e-6 * max(1.0, abs(variables[column]))
    plus = variables.copy()
    minus = variables.copy()
    plus[column] += step
    minus[column] -= step
    derivative = (evaluate(plus) - evaluate(minus)) / (2.0 * step)
    omitted = np.abs(derivative[~sparsity[:, column]])
    assert np.max(omitted, initial=0.0) <= 1.0e-7
  ####
####


def test_coupled_root_keeps_underexpanded_contact_pressure_gate_closed():
  exit_state, profile = _source_profile(total_pressure_Pa=10_000_000.0)
  request = _pseudo_time_request(
    exit_state=exit_state,
    profile=profile,
    x_edges_m=(0.0, 0.05, 0.1, 0.15, 0.2),
    ambient_pressure=101_325.0,
    outlet_boundary_mode=(
      AxisymmetricBodyFittedOutletBoundaryMode.CHARACTERISTIC_STATIC_PRESSURE
    ),
    outlet_static_pressure=101_325.0,
  )

  result = solve_axisymmetric_body_fitted_euler_coupled_root(request)

  assert result.status is AxisymmetricBodyFittedCoupledRootStatus.PHYSICAL_GATES_FAILED
  assert result.optimizer_success
  assert result.variable_count == result.equation_count == 36
  assert result.max_scaled_equation_residual <= result.residual_tolerance
  assert result.max_contact_normal_velocity_fraction <= (
    request.contact_normal_velocity_fraction_tolerance
  )
  assert result.max_relative_contact_pressure_residual > (
    request.relative_contact_pressure_tolerance
  )
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
####


def test_coupled_root_pressure_defect_refines_monotonically_but_stays_open():
  pressures = []
  axial_cell_count = 4
  previous_result = None
  previous_radial_cell_count = None
  for radial_cell_count in (2, 4, 8, 16, 32):
    exit_state, profile = _source_profile(
      total_pressure_Pa=10_000_000.0,
      radial_cell_count=radial_cell_count,
    )
    initial_states = None
    contact_radii = None
    if previous_result is not None:
      initial_states = tuple(
        previous_result.conservative_states_by_axial_radial_cell[
          axial_index * previous_radial_cell_count
          + min(
            previous_radial_cell_count - 1,
            radial_index * previous_radial_cell_count // radial_cell_count,
          )
        ]
        for axial_index in range(axial_cell_count)
        for radial_index in range(radial_cell_count)
      )
      contact_radii = previous_result.contact_radii_by_axial_station_m
    ####
    request = _pseudo_time_request(
      exit_state=exit_state,
      profile=profile,
      x_edges_m=tuple(0.05 * index for index in range(axial_cell_count + 1)),
      initial_states=initial_states,
      contact_radii=contact_radii,
      ambient_pressure=101_325.0,
      outlet_boundary_mode=(
        AxisymmetricBodyFittedOutletBoundaryMode.CHARACTERISTIC_STATIC_PRESSURE
      ),
      outlet_static_pressure=101_325.0,
    )

    result = solve_axisymmetric_body_fitted_euler_coupled_root(
      request,
      max_function_evaluations=180,
    )

    assert result.status is AxisymmetricBodyFittedCoupledRootStatus.PHYSICAL_GATES_FAILED
    assert result.optimizer_success
    assert result.variable_count == result.equation_count == (
      4 * axial_cell_count * radial_cell_count + axial_cell_count
    )
    assert result.max_scaled_equation_residual <= result.residual_tolerance
    assert result.global_relative_balance_residual <= request.global_balance_tolerance
    assert (
      result.max_contact_normal_velocity_fraction
      <= request.contact_normal_velocity_fraction_tolerance
    )
    assert (
      result.max_relative_contact_pressure_residual
      > request.relative_contact_pressure_tolerance
    )
    pressures.append(result.max_relative_contact_pressure_residual)
    previous_result = result
    previous_radial_cell_count = radial_cell_count
  ####

  assert all(
    coarser > finer
    for coarser, finer in zip(pressures, pressures[1:])
  )
  assert pressures[-1] > 0.1
####


def test_coupled_root_axial_refinement_does_not_close_contact_pressure():
  radial_cell_count = 8
  pressure_errors = []
  previous_result = None
  previous_axial_cell_count = None
  for axial_cell_count in (2, 4, 8):
    exit_state, profile = _source_profile(
      total_pressure_Pa=10_000_000.0,
      radial_cell_count=radial_cell_count,
    )
    x_edges = tuple(
      0.2 * index / axial_cell_count
      for index in range(axial_cell_count + 1)
    )
    initial_states = None
    contact_radii = None
    if previous_result is not None:
      initial_states = tuple(
        previous_result.conservative_states_by_axial_radial_cell[
          min(
            previous_axial_cell_count - 1,
            axial_index * previous_axial_cell_count // axial_cell_count,
          )
          * radial_cell_count
          + radial_index
        ]
        for axial_index in range(axial_cell_count)
        for radial_index in range(radial_cell_count)
      )
      interpolated_radii = []
      for station_index in range(axial_cell_count + 1):
        old_station = (
          station_index * previous_axial_cell_count / axial_cell_count
        )
        left_index = min(previous_axial_cell_count, int(old_station))
        right_index = min(previous_axial_cell_count, left_index + 1)
        fraction = old_station - left_index
        left_radius = previous_result.contact_radii_by_axial_station_m[
          left_index
        ]
        right_radius = previous_result.contact_radii_by_axial_station_m[
          right_index
        ]
        interpolated_radii.append(
          left_radius + fraction * (right_radius - left_radius)
        )
      ####
      contact_radii = tuple(interpolated_radii)
    ####

    request = _pseudo_time_request(
      exit_state=exit_state,
      profile=profile,
      x_edges_m=x_edges,
      initial_states=initial_states,
      contact_radii=contact_radii,
      ambient_pressure=101_325.0,
      outlet_boundary_mode=(
        AxisymmetricBodyFittedOutletBoundaryMode.CHARACTERISTIC_STATIC_PRESSURE
      ),
      outlet_static_pressure=101_325.0,
    )
    result = solve_axisymmetric_body_fitted_euler_coupled_root(
      request,
      max_function_evaluations=180,
    )

    assert result.status is AxisymmetricBodyFittedCoupledRootStatus.PHYSICAL_GATES_FAILED
    assert result.optimizer_success
    assert result.variable_count == result.equation_count == (
      4 * axial_cell_count * radial_cell_count + axial_cell_count
    )
    assert result.max_scaled_equation_residual <= result.residual_tolerance
    assert result.global_relative_balance_residual <= request.global_balance_tolerance
    assert (
      result.max_contact_normal_velocity_fraction
      <= request.contact_normal_velocity_fraction_tolerance
    )
    assert (
      result.max_relative_contact_pressure_residual
      > request.relative_contact_pressure_tolerance
    )
    pressure_errors.append(result.max_relative_contact_pressure_residual)
    previous_result = result
    previous_axial_cell_count = axial_cell_count
  ####

  assert pressure_errors[-1] > pressure_errors[0]
  assert pressure_errors[-1] > 0.5
####


def test_body_fitted_pseudo_time_fails_closed_when_contact_update_crosses_axis():
  exit_state, profile = _source_profile()
  initial_state = _state(
    velocity_x=400.0,
    velocity_r=-1000.0,
    pressure=exit_state.static_pressure_Pa,
  )
  request = _pseudo_time_request(
    exit_state=exit_state,
    profile=profile,
    initial_states=tuple(initial_state for _ in range(4)),
    max_iterations=1,
  )

  result = solve_axisymmetric_body_fitted_euler_pseudo_time(request)

  assert result.status is AxisymmetricBodyFittedPseudoTimeStatus.KINEMATIC_FAILURE
  assert result.converged is False
  assert result.iteration_count == 0
  assert result.contact_radii_by_axial_station_m == (
    request.initial_contact_radii_by_axial_station_m
  )
  assert result.production_claim_allowed is False
####
