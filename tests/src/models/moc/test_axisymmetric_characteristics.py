from dataclasses import replace
from math import asin, pi, tan

import pytest

from exhaust_plume.models.moc.axisymmetric_characteristics import (
  AxisymmetricCharacteristicNode,
  AxisymmetricCharacteristicSourceAdmission,
  audit_axisymmetric_characteristic_source_profile,
  build_axisymmetric_characteristic_nodes_from_source_profile,
  solve_axisymmetric_characteristic_intersection,
)
from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryGeometry,
  MocEulerSourceBoundaryProfile,
)


def _node(*, x=0.0, radius=0.5, mach=2.0, theta=0.0, fingerprint='a' * 64):
  return AxisymmetricCharacteristicNode(
    x_m=x,
    radius_m=radius,
    mach=mach,
    flow_angle_rad=theta,
    gamma=1.4,
    total_pressure_Pa=1_000_000.0,
    total_temperature_K=900.0,
    gas_constant_J_kgK=287.05,
    source_profile_fingerprint=fingerprint,
  )
####


def test_uniform_axisymmetric_intersection_reduces_to_straight_mach_lines():
  c_plus = _node(radius=0.5, mach=2.0, theta=0.0)
  c_minus = _node(radius=1.0, mach=2.0, theta=0.0)

  result = solve_axisymmetric_characteristic_intersection(c_plus, c_minus)

  expected_x = (c_minus.radius_m - c_plus.radius_m) / (
    2.0 * tan(asin(1.0 / c_plus.mach))
  )
  assert result.downstream.x_m == pytest.approx(expected_x, rel=2.0e-10)
  assert result.downstream.radius_m == pytest.approx(0.75, abs=2.0e-10)
  assert result.downstream.mach == pytest.approx(2.0, abs=2.0e-10)
  assert result.downstream.flow_angle_rad == pytest.approx(0.0, abs=2.0e-10)
  assert result.axisymmetric_source_c_plus == pytest.approx(0.0, abs=1.0e-14)
  assert result.axisymmetric_source_c_minus == pytest.approx(0.0, abs=1.0e-14)
  assert result.global_coupling_verified is False
  assert result.shock_closure_verified is False
  assert result.source_profile_binding_verified is False
  assert result.production_claim_allowed is False
####


def test_oblique_intersection_consumes_cylindrical_compatibility_terms():
  c_plus = _node(radius=0.5, mach=2.5, theta=0.08)
  c_minus = _node(radius=0.9, mach=2.2, theta=0.11)

  result = solve_axisymmetric_characteristic_intersection(c_plus, c_minus)

  assert result.axisymmetric_source_c_plus > 0.0
  assert result.axisymmetric_source_c_minus > 0.0
  assert abs(result.compatibility_residual_c_plus) < 1.0e-10
  assert abs(result.compatibility_residual_c_minus) < 1.0e-10
  assert abs(result.geometry_residual_c_plus_m) < 1.0e-10
  assert abs(result.geometry_residual_c_minus_m) < 1.0e-10
  assert result.downstream.x_m > max(c_plus.x_m, c_minus.x_m)
  assert result.downstream.radius_m > 0.0
  assert result.as_report()['unsupported_physics']
####


def test_intersection_rejects_mismatched_source_or_stagnation_state():
  c_plus = _node(radius=0.5)
  with pytest.raises(ValueError, match='fingerprint'):
    solve_axisymmetric_characteristic_intersection(
      c_plus,
      _node(radius=1.0, fingerprint='b' * 64),
    )
  ####

  with pytest.raises(ValueError, match='total_pressure'):
    solve_axisymmetric_characteristic_intersection(
      c_plus,
      AxisymmetricCharacteristicNode(
        x_m=0.0,
        radius_m=1.0,
        mach=2.0,
        flow_angle_rad=0.0,
        gamma=1.4,
        total_pressure_Pa=900_000.0,
        total_temperature_K=900.0,
        gas_constant_J_kgK=287.05,
        source_profile_fingerprint='a' * 64,
      ),
    )
  ####
####


def test_intersection_result_replays_retained_equations():
  result = solve_axisymmetric_characteristic_intersection(
    _node(radius=0.5, mach=2.5, theta=0.08),
    _node(radius=0.9, mach=2.2, theta=0.11),
  )

  with pytest.raises(ValueError, match='does not replay'):
    replace(
      result,
      compatibility_residual_c_plus=result.compatibility_residual_c_plus + 1.0e-5,
    )
  ####

  with pytest.raises(ValueError, match='cannot verify or promote'):
    replace(result, shock_closure_verified=True)
  ####
####


def test_characteristic_nodes_reject_subsonic_boolean_or_invalid_lineage():
  with pytest.raises(ValueError, match='supersonic'):
    _node(mach=1.0)
  ####
  with pytest.raises(TypeError, match='not bool'):
    _node(mach=True)
  ####
  with pytest.raises(ValueError, match='SHA-256'):
    _node(fingerprint='not-a-digest')
  ####
####


def _conservative_state(pressure, density, velocity_x, velocity_r):
  gamma = 1.4
  return (
    density,
    density * velocity_x,
    density * velocity_r,
    pressure / (gamma - 1.0)
    + 0.5 * density * (velocity_x**2 + velocity_r**2),
  )
####


def _profile_from_states(states):
  gamma = 1.4
  gas_constant = 287.05
  edges = (0.0, 0.5, 1.0)
  areas = tuple(
    pi * (right**2 - left**2)
    for left, right in zip(edges, edges[1:])
  )
  fluxes = []
  for state in states:
    density, momentum_x, momentum_r, energy = state
    velocity_x = momentum_x / density
    velocity_r = momentum_r / density
    pressure = (gamma - 1.0) * (
      energy - 0.5 * (momentum_x**2 + momentum_r**2) / density
    )
    fluxes.append((
      momentum_x,
      momentum_x * velocity_x + pressure,
      momentum_x * velocity_r,
      velocity_x * (energy + pressure),
    ))
  ####
  integrated_fluxes = tuple(
    sum(area * flux[index] for area, flux in zip(areas, fluxes))
    for index in range(4)
  )
  return MocEulerSourceBoundaryProfile(
    source_solver_id='axisymmetric-characteristic-test-source-v1',
    source_result_fingerprint='a' * 64,
    equation_of_state_id='calorically-perfect-gas-v1',
    geometry=MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL,
    x_station_m=0.25,
    transverse_face_edges_m=edges,
    conservative_states_by_face=tuple(states),
    gamma_by_face=(gamma, gamma),
    gas_constant_J_kgK_by_face=(gas_constant, gas_constant),
    reported_integrated_fluxes=integrated_fluxes,
  )
####


def test_source_profile_audit_builds_bound_nodes_only_for_uniform_state():
  state = _conservative_state(100_000.0, 1.0, 500.0, 50.0)
  profile = _profile_from_states((state, state))

  audit = audit_axisymmetric_characteristic_source_profile(profile)
  nodes = build_axisymmetric_characteristic_nodes_from_source_profile(profile)
  result = solve_axisymmetric_characteristic_intersection(
    nodes[0],
    nodes[1],
    source_profile=profile,
  )

  assert audit.status is AxisymmetricCharacteristicSourceAdmission.ADMITTED
  assert audit.source_flux_replay_verified
  assert audit.uniform_thermodynamics_admitted
  assert audit.relative_span_total_pressure < 1.0e-14
  assert audit.relative_span_total_temperature < 1.0e-14
  assert audit.relative_span_entropy_parameter < 1.0e-14
  assert tuple(node.source_profile_cell_index for node in nodes) == (0, 1)
  assert tuple(node.source_profile_cell_average_state for node in nodes) == (state, state)
  assert result.source_profile is profile
  assert result.source_profile_binding_verified
  assert result.as_report()['source_profile_binding_verified'] is True
  assert result.as_report()['unsupported_physics']
####


def test_source_profile_audit_rejects_radial_stagnation_and_entropy_variation():
  profile = _profile_from_states((
    _conservative_state(100_000.0, 1.0, 500.0, 50.0),
    _conservative_state(92_000.0, 0.9, 520.0, 40.0),
  ))

  audit = audit_axisymmetric_characteristic_source_profile(profile)

  assert audit.status is (
    AxisymmetricCharacteristicSourceAdmission.NONUNIFORM_THERMODYNAMICS
  )
  assert not audit.uniform_thermodynamics_admitted
  assert audit.relative_span_total_pressure > 1.0e-3
  assert audit.relative_span_entropy_parameter > 1.0e-3
  with pytest.raises(ValueError, match='does not admit'):
    build_axisymmetric_characteristic_nodes_from_source_profile(profile)
  ####
####


def test_source_audit_replays_cells_spreads_and_flux_admission():
  state = _conservative_state(100_000.0, 1.0, 500.0, 50.0)
  profile = _profile_from_states((state, state))
  audit = audit_axisymmetric_characteristic_source_profile(profile)

  with pytest.raises(ValueError, match='spread metrics must replay'):
    replace(audit, relative_span_total_pressure=0.1)
  ####
  altered_cell = replace(audit.cells[0], mach=audit.cells[0].mach + 0.01)
  with pytest.raises(ValueError, match='cells must replay'):
    replace(audit, cells=(altered_cell, audit.cells[1]))
  ####

  bad_flux_profile = replace(
    profile,
    reported_integrated_fluxes=(
      profile.reported_integrated_fluxes[0] * 1.001,
      *profile.reported_integrated_fluxes[1:],
    ),
  )
  bad_audit = audit_axisymmetric_characteristic_source_profile(bad_flux_profile)
  assert bad_audit.status is (
    AxisymmetricCharacteristicSourceAdmission.SOURCE_FLUX_REPLAY_FAILED
  )
  assert bad_audit.source_flux_replay_verified is False
  assert bad_audit.uniform_thermodynamics_admitted is True
  assert bad_audit.characteristic_source_admitted is False
  with pytest.raises(ValueError, match='does not admit'):
    build_axisymmetric_characteristic_nodes_from_source_profile(bad_flux_profile)
  ####
####


def test_intersection_rejects_nodes_that_do_not_bind_to_supplied_profile():
  source_state = _conservative_state(100_000.0, 1.0, 500.0, 50.0)
  other_state = _conservative_state(101_000.0, 1.0, 500.0, 50.0)
  source_profile = _profile_from_states((source_state, source_state))
  mismatched_profile = _profile_from_states((other_state, other_state))
  nodes = build_axisymmetric_characteristic_nodes_from_source_profile(source_profile)

  with pytest.raises(ValueError, match='do not bind'):
    solve_axisymmetric_characteristic_intersection(
      nodes[0],
      nodes[1],
      source_profile=mismatched_profile,
    )
  ####
####
