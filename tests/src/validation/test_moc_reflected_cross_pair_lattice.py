from __future__ import annotations

from dataclasses import replace

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc.boundary import solve_reflected_free_boundary
from exhaust_plume.models.moc.fan import solve_underexpanded_expansion_fan
from exhaust_plume.models.moc.primitives import CharacteristicFamily, MocPrimitiveStatus
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.validation import (
  MOC_REFLECTED_CROSS_PAIR_LATTICE_OPERATOR_ID,
  MocReflectedCrossPairLatticeStatus,
  audit_reflected_cross_pair_lattice,
)


def _reflected_boundary(characteristic_count: int):
  gas = CaloricallyPerfectGas.dry_air()
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=2.0,
      total_pressure_Pa=2.0e6,
      total_temperature_K=900.0,
      exit_radius_m=0.05,
    ),
    gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=101325.0, temperature_K=300.0),
    gas,
  )
  fan = solve_underexpanded_expansion_fan(
    exit_state,
    ambient,
    characteristic_count=characteristic_count,
  )
  boundary = solve_reflected_free_boundary(fan, exit_state, ambient)
  assert fan.converged
  assert boundary.converged
  return boundary
####


@pytest.mark.parametrize(
  ('characteristic_count', 'valid_nodes', 'candidate_cells', 'valid_cells', 'invalid_cells', 'plus_crossings', 'minus_crossings'),
  (
    (16, 207, 159, 157, 2, 1, 1),
    (32, 764, 668, 664, 4, 3, 1),
    (64, 2934, 2741, 2733, 8, 8, 0),
  ),
)
def test_cross_pair_lattice_records_sparse_support_and_source_bound_crossings(
    characteristic_count: int,
    valid_nodes: int,
    candidate_cells: int,
    valid_cells: int,
    invalid_cells: int,
    plus_crossings: int,
    minus_crossings: int,
):
  audit = audit_reflected_cross_pair_lattice(
    _reflected_boundary(characteristic_count)
  )

  assert audit.status is MocReflectedCrossPairLatticeStatus.AUDITED
  assert audit.sample_count == characteristic_count + 1
  assert audit.tested_pair_count == audit.sample_count**2
  assert len(audit.nodes) == valid_nodes
  assert audit.unsupported_pair_count == audit.tested_pair_count - valid_nodes
  assert audit.candidate_cell_count == candidate_cells
  assert audit.valid_cell_count == valid_cells
  assert len(audit.invalid_cell_indices) == invalid_cells
  assert audit.node_component_count == 1
  assert audit.cell_component_count == 2
  assert audit.orphan_node_count > 0
  assert sum(event.family is CharacteristicFamily.PLUS for event in audit.intersections) == plus_crossings
  assert sum(event.family is CharacteristicFamily.MINUS for event in audit.intersections) == minus_crossings
  invalid_cell_keys = {
    (centerline_index, boundary_index)
    for centerline_index, boundary_index, _ in audit.invalid_cell_indices
  }
  assert all(
    event.cell_topology_valid == (event.cell_source_indices not in invalid_cell_keys)
    for event in audit.intersections
  )
  assert audit.topology_valid_crossing_count == 0
  assert audit.topology_invalid_crossing_count == len(audit.intersections)
  assert audit.maximum_absolute_plus_invariant_residual_rad is not None
  assert audit.maximum_absolute_plus_invariant_residual_rad <= 1.0e-10
  assert audit.maximum_absolute_minus_invariant_residual_rad is not None
  assert audit.maximum_absolute_minus_invariant_residual_rad <= 1.0e-10
  assert audit.characteristic_curve_geometry_verified is False
  assert audit.shock_fit_equation_verified is False
  assert audit.physical_closure_verified is False
  assert audit.production_claim_allowed is False

  report = audit.as_report()
  assert report['operator_id'] == MOC_REFLECTED_CROSS_PAIR_LATTICE_OPERATOR_ID
  assert report['topology_valid_crossing_count'] == 0
  assert report['topology_invalid_crossing_count'] == len(audit.intersections)
  assert report['checks']['characteristic_curve_geometry_verified'] is False
  assert report['checks']['production_claim_allowed'] is False
####


def test_same_family_crossing_jump_tracks_source_spacing_without_geometry_promotion():
  medium = audit_reflected_cross_pair_lattice(_reflected_boundary(16))
  fine = audit_reflected_cross_pair_lattice(_reflected_boundary(32))
  medium_plus = tuple(
    event for event in medium.intersections
    if event.family is CharacteristicFamily.PLUS
  )
  fine_plus = tuple(
    event for event in fine.intersections
    if event.family is CharacteristicFamily.PLUS
  )

  assert len(medium_plus) == 1
  assert len(fine_plus) == 3
  assert all(not event.cell_topology_valid for event in medium_plus + fine_plus)
  assert medium_plus[0].family_invariant_jump_rad == pytest.approx(
    2.0 * fine_plus[0].family_invariant_jump_rad,
    rel=1.0e-7,
  )
  assert medium_plus[0].absolute_flow_angle_jump_rad > fine_plus[0].absolute_flow_angle_jump_rad
  assert all(event.first_chord_tangent_residual_rad > 0.02 for event in medium_plus + fine_plus)
  assert all(event.second_chord_tangent_residual_rad > 0.02 for event in medium_plus + fine_plus)
  assert all(
    not audit.characteristic_curve_geometry_verified
    and not audit.physical_closure_verified
    and not audit.production_claim_allowed
    for audit in (medium, fine)
  )
####


def test_cross_pair_lattice_fails_closed_for_boundary_state_geometry_mismatch():
  boundary = _reflected_boundary(8)
  shifted = replace(
    boundary,
    boundary_points_m=(
      (boundary.boundary_points_m[0][0] + 0.1, boundary.boundary_points_m[0][1]),
      *boundary.boundary_points_m[1:],
    ),
  )

  audit = audit_reflected_cross_pair_lattice(shifted)

  assert audit.status is MocReflectedCrossPairLatticeStatus.INVALID_BOUNDARY
  assert audit.nodes == ()
  assert audit.tested_pair_count == 0
  assert audit.production_claim_allowed is False
####


def test_cross_pair_lattice_reports_nonconverged_boundary_without_pairing():
  boundary = _reflected_boundary(8)
  failed = replace(boundary, status=MocPrimitiveStatus.GEOMETRY_FAILURE)

  audit = audit_reflected_cross_pair_lattice(failed)

  assert audit.status is MocReflectedCrossPairLatticeStatus.BOUNDARY_NOT_CONVERGED
  assert audit.nodes == ()
  assert audit.tested_pair_count == 0
  assert audit.production_claim_allowed is False
####
