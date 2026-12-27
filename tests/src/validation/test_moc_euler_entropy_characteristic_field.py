from __future__ import annotations

from dataclasses import replace
from math import atan2

import pytest

from exhaust_plume.models.moc import (
  CharacteristicState,
  MocChainTerminationReason,
  MocFreeBoundaryShockStatus,
  MocChainTerminationDecision,
  MocEulerAmbientFirstWedgeEntropyCharacteristicFieldStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicFieldChainMock,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationChainMock,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationClosureStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationClosureChainMock,
  MocEulerAmbientFirstWedgeEntropyCharacteristicShockCouplingStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicFreeBoundaryStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRefinementStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierCoverageStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicFrontierReconciliationStatus,
  reconcile_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain,
  MocEulerAmbientFirstWedgeEntropyCarryStatus,
  assemble_euler_ambient_physical_field,
  plan_euler_ambient_first_wedge_entropy_characteristic_field,
  plan_euler_ambient_first_wedge_entropy_characteristic_field_chain,
  plan_euler_ambient_first_wedge_entropy_characteristic_field_chain_mock,
  plan_euler_ambient_first_wedge_entropy_characteristic_continuation_chain,
  plan_euler_ambient_first_wedge_entropy_characteristic_continuation_chain_mock,
  plan_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain_mock,
  plan_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain_reference,
  plan_euler_ambient_first_wedge_entropy_characteristic_shock_coupling_probe,
  plan_euler_ambient_first_wedge_entropy_characteristic_free_boundary_probe,
  plan_euler_ambient_first_wedge_entropy_characteristic_continuation_probe,
  plan_euler_ambient_first_wedge_entropy_characteristic_continuation_refinement_probe,
  plan_euler_ambient_first_wedge_entropy_characteristic_continuation_remesh_probe,
  plan_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary_probe,
  refine_euler_ambient_first_wedge_entropy_characteristic_continuation,
  remesh_euler_ambient_first_wedge_entropy_characteristic_continuation,
  solve_euler_ambient_first_wedge_characteristic_remesh,
  solve_euler_ambient_first_wedge_entropy_carry,
  solve_euler_ambient_first_wedge_entropy_characteristic_field,
  solve_euler_ambient_first_wedge_entropy_characteristic_shock_coupling,
  solve_euler_ambient_first_wedge_entropy_characteristic_free_boundary,
  solve_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary,
  solve_euler_ambient_first_wedge_entropy_characteristic_continuation,
  solve_euler_ambient_first_wedge_entropy_characteristic_continuation_closure,
  extract_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier,
  audit_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier_path,
  solve_attached_compression_to_turn,
  fit_euler_consistent_shock_boundary,
)
from exhaust_plume.models.moc.euler_entropy_characteristic_field_refinement import (
  MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus,
  refine_euler_ambient_first_wedge_entropy_characteristic_field,
)
from exhaust_plume.models.moc.euler_entropy_characteristic_remesh_free_boundary import (
  _FrontierBridgeDiagnosticSampler,
)
from exhaust_plume.models.moc.euler_first_wedge_remesh import (
  MocEulerAmbientFirstWedgeCellSample,
)
from exhaust_plume.validation.moc_euler_entropy_characteristic_continuation_remesh import (
  _triangle_overlap_penetration,
)
from exhaust_plume.validation import (
  MocEulerAmbientFirstWedgeEntropyCharacteristicFieldAuditStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicFieldChainAuditStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicShockCouplingAuditStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicFreeBoundaryAuditStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationAuditStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationChainAuditStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRefinementAuditStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRefinementCase,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRefinementMeasurementStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshAuditStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryAuditStatus,
  MocEulerAmbientFirstWedgeEntropyCharacteristicFrontierReconciliationRefinementCase,
  MocEulerAmbientFirstWedgeEntropyCharacteristicFrontierReconciliationRefinementStatus,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_field,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_chain,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_shock_coupling,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_free_boundary,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_chain,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_refinement,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_refinement_ladder,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_remesh,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_frontier_reconciliation,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_frontier_reconciliation_refinement_ladder,
)
from exhaust_plume.validation.moc_euler_entropy_characteristic_field_refinement import (
  MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_refinement,
)


def _shaped_exact_shock():
  sample_count = 9
  points = tuple(
    (
      0.5 + 4.93 * distance - 3.36 * distance * distance,
      0.5 - distance,
    )
    for distance in (
      index * 0.5 / (sample_count - 1)
      for index in range(sample_count)
    )
  )
  turns = (0.005, 0.14, 0.20, 0.22, 0.22, 0.20, 0.18, 0.17, 0.081637491676426)
  tangent_angles = tuple(
    atan2(second[1] - first[1], second[0] - first[0])
    for first, second in (
      (points[0], points[1]),
      *zip(points[:-2], points[2:]),
      (points[-2], points[-1]),
    )
  )
  upstream_states = []
  for point, turn, tangent_angle in zip(
    points,
    turns,
    tangent_angles,
    strict=True,
  ):
    compression = solve_attached_compression_to_turn(
      upstream_mach=2.0,
      gamma=1.4,
      upstream_pressure_Pa=100000.0,
      target_turn_rad=turn,
    )
    assert compression.beta_rad is not None
    upstream_states.append(
      CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=tangent_angle + compression.beta_rad,
        mach=2.0,
        gamma=1.4,
      )
    )
  ####
  return fit_euler_consistent_shock_boundary(
    tuple(upstream_states),
    (100000.0,) * sample_count,
    points,
    tuple(
      state.theta_rad - turn
      for state, turn in zip(upstream_states, turns, strict=True)
    ),
  )
####


def _internal_field():
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  candidate = solve_euler_ambient_first_wedge_characteristic_remesh(
    physical_field,
  )
  entropy_trial = solve_euler_ambient_first_wedge_entropy_carry(candidate)
  return entropy_trial, solve_euler_ambient_first_wedge_entropy_characteristic_field(
    entropy_trial,
  )
####


def test_characteristic_field_refinement_level_two_passes_independent_local_audit() -> None:
  _, source = _internal_field()
  refined = refine_euler_ambient_first_wedge_entropy_characteristic_field(
    source,
    refinement_level=2,
  )
  audit = (
    measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_refinement(
      refined,
    )
  )

  assert refined.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus
    .CONVERGED_LOCAL_REFINEMENT
  )
  assert refined.local_consistency_verified
  assert refined.node_count == 45
  assert refined.cell_count == 64
  assert refined.maximum_cell_euler_residual is not None
  assert refined.maximum_cell_euler_residual < 0.01
  assert refined.maximum_entropy_compatibility_residual is not None
  assert refined.maximum_entropy_compatibility_residual < 1.0e-8
  assert refined.maximum_pressure_lineage_residual is not None
  assert refined.maximum_pressure_lineage_residual < 1.0e-8

  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus
    .CONVERGED_LOCAL_AUDIT
  )
  assert audit.local_consistency_verified
  assert audit.maximum_cell_euler_residual == refined.maximum_cell_euler_residual
  assert audit.maximum_characteristic_compatibility_residual is not None
  assert audit.maximum_characteristic_compatibility_residual < 1.0e-8
  assert audit.cell_overlap_pair_count == 0
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked is True
  assert audit.production_claim_allowed is False
####


def test_centerline_pressure_balance_retains_the_unmodified_characteristics() -> None:
  from scripts.coverage_first_cell import _outer_balance
  from scripts.validate_moc_primitives import _euler_ambient_physical_field_fixture

  shock = _euler_ambient_physical_field_fixture(33)
  source = assemble_euler_ambient_physical_field(shock, shock.downstream_static_pressure_Pa[0])
  field = solve_euler_ambient_first_wedge_entropy_characteristic_field(
    solve_euler_ambient_first_wedge_entropy_carry(
      solve_euler_ambient_first_wedge_characteristic_remesh(source),
    ),
  )
  assert field.status is MocEulerAmbientFirstWedgeEntropyCharacteristicFieldStatus.EULER_RESIDUAL_FAILURE
  refine = refine_euler_ambient_first_wedge_entropy_characteristic_field
  invalid = refine(field, balance_centerline_pressure=1)
  assert invalid.status is MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.INVALID_INPUT
  control = refine(field, refinement_level=2)
  result = refine(field, refinement_level=2, balance_centerline_pressure=True)
  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_refinement(result)
  assert audit.local_consistency_verified and audit.solver_status_consistent
  assert audit.cell_overlap_pair_count == 0 and audit.maximum_cell_euler_residual < 0.007
  assert audit.maximum_characteristic_compatibility_residual < 1.e-8
  assert audit.maximum_pressure_lineage_residual < 1.e-8
  assert not audit.physical_closure_verified and audit.chain_promotion_blocked
  assert not audit.production_claim_allowed
  assert control.centerline_pressure_offset_Pa is None
  assert result.as_report()['centerline_pressure_offset_Pa'] == pytest.approx(-2890.3865, rel=2.e-5)
  assert control.cells == result.cells
  assert control.cell_node_indices == result.cell_node_indices
  assert control.edge_vertex_indices == result.edge_vertex_indices
  assert result.nodes[:len(field.nodes)] == field.nodes
  for first, second, _ in result.edge_vertex_indices:
    assert control.nodes[first] == result.nodes[first]
    assert control.nodes[second] == result.nodes[second]
  ####
  for initial, changed in zip(control.nodes, result.nodes, strict=True):
    assert initial.point_m == changed.point_m
    assert initial.state.theta_rad == changed.state.theta_rad
    assert initial.total_pressure_Pa == changed.total_pressure_Pa
    assert changed.state.mach > 1.0
  ####

  def net(mesh):
    values, pairs, exterior = _outer_balance(
      (s.vertices_xr_m, s.states, s.total_pressure_Pa) for s in mesh.cell_samples
    )
    assert (pairs, exterior) == (84, 24)
    return values
  ####

  before, after = net(control), net(result)
  assert before[2] > 0.012 and after[2] < 1.e-12
  assert max(after) < 0.007
  for k in (0, 1, 3):
    assert before[k] == pytest.approx(after[k], abs=1.e-12)
  ####
  # Replacing the cells with the uncorrected samples must fail an
  # independent lineage check even though the coordinates still match.
  forged = replace(result, cell_samples=control.cell_samples)
  bad = measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_refinement(forged)
  assert not bad.cell_sample_lineage_verified and not bad.local_consistency_verified
  assert audit.centerline_pressure_consistent
  for altered in (replace(result, centerline_pressure_offset_Pa=None),
                  replace(result, centerline_pressure_offset_Pa=0.0),
                  replace(control, centerline_pressure_offset_Pa=-2890.)):
    mismatch = measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_refinement(altered)
    assert not mismatch.centerline_pressure_consistent and not mismatch.converged
  ####
####


def test_characteristic_field_refinement_level_one_fails_euler_gate_closed() -> None:
  _, source = _internal_field()
  refined = refine_euler_ambient_first_wedge_entropy_characteristic_field(
    source,
    refinement_level=1,
  )
  audit = (
    measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_refinement(
      refined,
    )
  )

  assert refined.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus
    .EULER_RESIDUAL_FAILURE
  )
  assert refined.maximum_cell_euler_residual == pytest.approx(0.0109035744, abs=1.0e-8)
  assert refined.maximum_cell_euler_residual > 0.01
  assert audit.maximum_cell_euler_residual == refined.maximum_cell_euler_residual
  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus
    .EULER_RESIDUAL_FAILURE
  )
  assert audit.cell_euler_residuals_verified is False
  assert audit.solver_status_consistent
  assert audit.production_claim_allowed is False
####


def test_characteristic_field_refinement_rejects_boolean_level() -> None:
  _, source = _internal_field()
  refined = refine_euler_ambient_first_wedge_entropy_characteristic_field(
    source,
    refinement_level=True,
  )

  assert refined.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus
    .INVALID_INPUT
  )
  assert refined.production_claim_allowed is False
####


def test_frontier_sampler_rejects_conflicting_overlapping_source_cells() -> None:
  large_triangle = ((0.0, 0.0), (2.0, 0.0), (0.0, 2.0))
  nested_triangle = ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0))
  point = (0.25, 0.25)

  def cell_sample(
    vertices: tuple[tuple[float, float], ...],
    *,
    theta_rad: float,
    mach: float,
    total_pressure_Pa: float,
  ) -> MocEulerAmbientFirstWedgeCellSample:
    states = tuple(
      CharacteristicState(
        x_m=x,
        y_m=y,
        theta_rad=theta_rad,
        mach=mach,
        gamma=1.4,
      )
      for x, y in vertices
    )
    return MocEulerAmbientFirstWedgeCellSample(
      vertices_xr_m=vertices,
      states=states,
      total_pressure_Pa=(total_pressure_Pa,) * 3,
    )
  ####

  conflicting = _FrontierBridgeDiagnosticSampler(
    (
      cell_sample(
        large_triangle,
        theta_rad=0.02,
        mach=2.0,
        total_pressure_Pa=100000.0,
      ),
      cell_sample(
        nested_triangle,
        theta_rad=0.03,
        mach=2.1,
        total_pressure_Pa=110000.0,
      ),
    ),
  )
  assert conflicting.state_at(point, position_tolerance_m=1.0e-10) is None
  assert conflicting.static_pressure_at(point, position_tolerance_m=1.0e-10) is None
  assert conflicting.total_pressure_at(point, position_tolerance_m=1.0e-10) is None

  consistent = _FrontierBridgeDiagnosticSampler(
    (
      cell_sample(
        large_triangle,
        theta_rad=0.02,
        mach=2.0,
        total_pressure_Pa=100000.0,
      ),
      cell_sample(
        nested_triangle,
        theta_rad=0.02,
        mach=2.0,
        total_pressure_Pa=100000.0,
      ),
    ),
  )
  state = consistent.state_at(point, position_tolerance_m=1.0e-10)
  assert state is not None
  assert state.theta_rad == 0.02
  total_pressure = consistent.total_pressure_at(
    point,
    position_tolerance_m=1.0e-10,
  )
  assert total_pressure is not None
  assert abs(total_pressure - 100000.0) < 1.0e-8
####


def test_remesh_overlap_audit_counts_interior_intersection_but_ignores_shared_edge() -> None:
  nested = _triangle_overlap_penetration(
    ((0.0, 0.0), (2.0, 0.0), (0.0, 2.0)),
    ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0)),
    1.0e-10,
  )
  assert nested is not None
  assert nested > 0.0

  shared_edge = _triangle_overlap_penetration(
    ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0)),
    ((1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
    1.0e-10,
  )
  assert shared_edge is None
####


def test_internal_entropy_characteristic_field_closes_local_subcells() -> None:
  entropy_trial, result = _internal_field()

  assert entropy_trial.status is MocEulerAmbientFirstWedgeEntropyCarryStatus.EULER_RESIDUAL_FAILURE
  assert result.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldStatus
    .CONVERGED_INTERNAL_CHARACTERISTIC_FIELD
  )
  assert result.converged
  assert result.local_consistency_verified
  assert result.node_count == 6
  assert result.cell_count == 4
  assert len(result.characteristic_edges) == 6
  assert result.continuation_boundary_node_indices == (1, 4, 2)
  assert len(result.continuation_boundary) == 3
  assert result.continuation_boundary_verified
  assert result.topology.connected
  assert result.topology.forms_closed_zone
  assert result.topology.nonmanifold_edge_count == 0
  assert result.pressure_lineage_verified
  assert result.characteristic_geometry_verified
  assert result.variable_entropy_compatibility_verified
  assert result.cell_euler_residuals_verified
  assert result.internal_characteristic_closure_verified
  assert result.maximum_entropy_compatibility_residual is not None
  assert result.maximum_entropy_compatibility_residual < 1.0e-8
  assert result.maximum_cell_euler_residual is not None
  assert result.maximum_cell_euler_residual < 1.0e-2
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False
####


def test_conservative_split_retains_source_and_respects_a_stricter_flux_gate() -> None:
  source, field = _internal_field()
  assert field.states[:3] == source.states
  assert field.total_pressure_Pa[:3] == source.total_pressure_Pa
  assert field.total_pressure_Pa[5] == source.total_pressure_Pa[0]
  assert field.maximum_cell_euler_residual == pytest.approx(0.009694421, abs=1.0e-8)
  assert field.cell_euler_residuals[0] == pytest.approx(field.cell_euler_residuals[3], abs=1.0e-8)
  assert field.maximum_entropy_compatibility_residual < 1.0e-8

  strict = solve_euler_ambient_first_wedge_entropy_characteristic_field(
    source, cell_residual_tolerance=1.0e-3,
  )
  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_field(
    strict, cell_residual_tolerance=1.0e-3,
  )
  assert strict.status is MocEulerAmbientFirstWedgeEntropyCharacteristicFieldStatus.EULER_RESIDUAL_FAILURE
  assert strict.maximum_cell_euler_residual == field.maximum_cell_euler_residual
  assert strict.variable_entropy_compatibility_verified
  assert strict.pressure_lineage_verified
  assert not strict.state_sampling_available
  assert audit.status is MocEulerAmbientFirstWedgeEntropyCharacteristicFieldAuditStatus.EULER_RESIDUAL_FAILURE
  assert audit.solver_status_consistent
  assert not audit.cell_euler_residuals_verified
  assert not audit.physical_closure_verified
  assert not audit.production_claim_allowed
####


@pytest.mark.parametrize(
  ('sample_count', 'expected_error'),
  ((9, 0.009694421), (17, 0.009971697), (33, 0.010108090)),
)
def test_conservative_split_audits_each_shaped_shock_resolution(
  sample_count: int,
  expected_error: float,
) -> None:
  from scripts.validate_moc_primitives import _euler_ambient_physical_field_fixture

  shock = _euler_ambient_physical_field_fixture(sample_count)
  source = assemble_euler_ambient_physical_field(shock, shock.downstream_static_pressure_Pa[0])
  remesh = solve_euler_ambient_first_wedge_characteristic_remesh(source)
  trial = solve_euler_ambient_first_wedge_entropy_carry(remesh)
  field = solve_euler_ambient_first_wedge_entropy_characteristic_field(trial)
  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_field(field)

  assert audit.maximum_cell_euler_residual == pytest.approx(expected_error, abs=1.0e-8)
  assert audit.maximum_cell_euler_residual == field.maximum_cell_euler_residual
  assert audit.solver_status_consistent
  assert audit.characteristic_geometry_verified
  assert audit.variable_entropy_compatibility_verified
  assert audit.pressure_lineage_verified
  assert audit.converged == (expected_error <= 0.01)
  assert field.state_sampling_available == audit.converged
  assert audit.chain_promotion_blocked
  assert not audit.physical_closure_verified
  assert not audit.production_claim_allowed
####


def test_failed_conservative_split_preserves_the_rejected_seed(monkeypatch) -> None:
  from exhaust_plume.models.moc import euler_entropy_characteristic_field as solver

  def stop_optimization(*args, **kwargs):
    raise ArithmeticError('failed trial')
  ####

  monkeypatch.setattr(solver, 'minimize', stop_optimization)
  _, seed = _internal_field()
  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_field(seed)
  assert seed.status is MocEulerAmbientFirstWedgeEntropyCharacteristicFieldStatus.EULER_RESIDUAL_FAILURE
  assert seed.maximum_cell_euler_residual == pytest.approx(0.0161275712, abs=1.0e-8)
  assert seed.variable_entropy_compatibility_verified
  assert not seed.state_sampling_available
  assert audit.status is MocEulerAmbientFirstWedgeEntropyCharacteristicFieldAuditStatus.EULER_RESIDUAL_FAILURE
  assert audit.solver_status_consistent
  assert not audit.physical_closure_verified
  assert not audit.production_claim_allowed
####


def test_internal_entropy_characteristic_field_exposes_bounded_sampler() -> None:
  _, field = _internal_field()

  for sample in field.cell_samples:
    centroid = tuple(
      sum(point[index] for point in sample.vertices_xr_m) / 3.0
      for index in (0, 1)
    )
    state = field.state_at(centroid)
    pressure = field.static_pressure_at(centroid)
    total_pressure = field.total_pressure_at(centroid)
    assert state is not None
    assert state.x_m == centroid[0]
    assert state.y_m == centroid[1]
    assert state.mach > 1.0
    assert pressure is not None and pressure > 0.0
    assert total_pressure is not None and total_pressure > 0.0
  ####

  assert field.state_sampling_available
  assert field.state_at((2.0, 0.2)) is None
  assert field.static_pressure_at((2.0, 0.2)) is None
  assert field.total_pressure_at((2.0, 0.2)) is None
####


def test_internal_entropy_characteristic_shock_coupling_stops_at_bounded_field() -> None:
  _, field = _internal_field()
  handoff = field.continuation_boundary

  coupling = solve_euler_ambient_first_wedge_entropy_characteristic_shock_coupling(
    field,
    handoff,
    handoff[0].point_m,
    downstream_flow_angle_rad=0.19,
    allow_negative_turn=True,
    sample_count=9,
    position_tolerance_m=1.0e-8,
  )

  assert coupling.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicShockCouplingStatus
    .UPSTREAM_FIELD_BOUNDARY
  )
  assert coupling.shock is not None
  assert coupling.allow_negative_turn is True
  assert coupling.as_report()['allow_negative_turn'] is True
  assert coupling.converged is False
  assert coupling.path_coverage_verified is False
  assert coupling.first_missing_sample_index is not None
  decision = coupling.as_chain_termination_decision()
  assert decision.reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert decision.physical_termination is False
  assert decision.diagnostics['path_coverage_verified'] is False
  assert decision.diagnostics['required_next_gate'] == (
    'reflected-free-boundary-coupling-and-independent-euler-validation-'
    'before-continued-shock-cell-chain'
  )
####


def test_internal_entropy_characteristic_chain_probe_records_bounded_shock_attempt() -> None:
  _, field = _internal_field()

  planner = (
    plan_euler_ambient_first_wedge_entropy_characteristic_shock_coupling_probe(
      field,
      downstream_flow_angle_rad=0.19,
      allow_negative_turn=True,
      sample_count=9,
      position_tolerance_m=1.0e-8,
    )
  )

  assert planner.field_count == 1
  assert planner.continued_field_count == 0
  assert planner.termination.reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert planner.termination.physical_termination is False
  assert planner.diagnostics['shock_coupling_attempt_count'] == 1
  attempt = planner.diagnostics['shock_coupling_attempts'][0]
  assert attempt['status'] == (
    MocEulerAmbientFirstWedgeEntropyCharacteristicShockCouplingStatus
    .UPSTREAM_FIELD_BOUNDARY.value
  )
  assert attempt['allow_negative_turn'] is True
  assert planner.diagnostics['synthetic_downstream_field_created'] is False
####


def test_internal_entropy_characteristic_shock_coupling_has_independent_audit() -> None:
  _, field = _internal_field()
  coupling = solve_euler_ambient_first_wedge_entropy_characteristic_shock_coupling(
    field,
    field.continuation_boundary,
    field.continuation_boundary[0].point_m,
    downstream_flow_angle_rad=0.19,
    allow_negative_turn=True,
    sample_count=9,
    position_tolerance_m=1.0e-8,
  )

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_shock_coupling(
    coupling,
    position_tolerance_m=1.0e-8,
  )

  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicShockCouplingAuditStatus
    .CONVERGED_LOCAL_BOUNDARY_AUDIT
  )
  assert audit.converged
  assert audit.allow_negative_turn is True
  assert audit.as_report()['allow_negative_turn'] is True
  assert audit.local_consistency_verified
  assert audit.incoming_handoff_verified
  assert audit.path_coverage_verified is False
  assert audit.status_consistent
  assert audit.fidelity_flags_verified
  assert audit.field_audit is not None
  assert audit.field_audit.local_consistency_verified
  assert audit.termination_reason == (
    MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY.value
  )
####


def test_internal_entropy_characteristic_shock_coupling_rejects_negative_turn_by_default() -> None:
  _, field = _internal_field()

  coupling = solve_euler_ambient_first_wedge_entropy_characteristic_shock_coupling(
    field,
    field.continuation_boundary,
    field.continuation_boundary[0].point_m,
    downstream_flow_angle_rad=0.19,
    sample_count=9,
    position_tolerance_m=1.0e-8,
  )

  assert coupling.allow_negative_turn is False
  assert coupling.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicShockCouplingStatus
    .SHOCK_SOLVER_FAILURE
  )
  assert coupling.shock is not None
  assert field.continuation_boundary[0].state.theta_rad > 0.19
  assert coupling.shock.status is MocFreeBoundaryShockStatus.EXPANSION_REQUIRED
  assert coupling.shock.failed_sample_index == 0
  assert coupling.shock.shock_fit is None
  assert coupling.physical_closure_verified is False
  assert coupling.chain_promotion_blocked
  assert coupling.production_claim_allowed is False
####


def test_internal_entropy_characteristic_free_boundary_stops_at_bounded_field() -> None:
  _, field = _internal_field()
  handoff = field.continuation_boundary
  start = handoff[0]
  ambient_pressure = field.static_pressure_at(start.point_m)
  assert ambient_pressure is not None
  attempt = solve_euler_ambient_first_wedge_entropy_characteristic_free_boundary(
    field,
    handoff,
    start.point_m,
    ambient_pressure,
    start.state.theta_rad - 1.0e-6,
    start.state.theta_rad + 1.0e-6,
    sample_count=9,
    position_tolerance_m=1.0e-8,
    allow_zero_strength_attachment=True,
  )

  assert attempt.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFreeBoundaryStatus
    .UPSTREAM_FIELD_BOUNDARY
  )
  assert attempt.physical_field is not None
  assert attempt.physical_field.ambient_attachment is not None
  assert attempt.shock is not None
  assert attempt.shock.status.value == 'upstream_field_failure'
  assert attempt.shock_sample_count == 1
  assert attempt.covered_sample_count == 1
  assert attempt.first_missing_sample_index == 1
  assert attempt.path_coverage_verified is False
  assert attempt.reflected_free_boundary_verified is False
  assert attempt.physical_closure_verified is False
  assert attempt.chain_promotion_blocked
  assert attempt.production_claim_allowed is False
  assert attempt.as_chain_termination_decision().reason is (
    MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  )
####


def test_internal_entropy_characteristic_free_boundary_planner_and_audit_keep_stop_typed() -> None:
  _, field = _internal_field()
  start = field.continuation_boundary[0]
  ambient_pressure = field.static_pressure_at(start.point_m)
  assert ambient_pressure is not None
  planner = plan_euler_ambient_first_wedge_entropy_characteristic_free_boundary_probe(
    field,
    ambient_pressure_Pa=ambient_pressure,
    outer_downstream_flow_angle_lower_rad=start.state.theta_rad - 1.0e-6,
    outer_downstream_flow_angle_upper_rad=start.state.theta_rad + 1.0e-6,
    sample_count=9,
    position_tolerance_m=1.0e-8,
    allow_zero_strength_attachment=True,
  )
  attempt = solve_euler_ambient_first_wedge_entropy_characteristic_free_boundary(
    field,
    field.continuation_boundary,
    start.point_m,
    ambient_pressure,
    start.state.theta_rad - 1.0e-6,
    start.state.theta_rad + 1.0e-6,
    sample_count=9,
    position_tolerance_m=1.0e-8,
    allow_zero_strength_attachment=True,
  )
  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_free_boundary(
    attempt,
    position_tolerance_m=1.0e-8,
  )

  assert planner.field_count == 1
  assert planner.continued_field_count == 0
  assert planner.termination.reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert planner.termination.physical_termination is False
  assert planner.diagnostics['reflected_free_boundary_attempt_count'] == 1
  assert planner.diagnostics['external_validation_required'] is True
  assert planner.diagnostics['synthetic_downstream_field_created'] is False
  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFreeBoundaryAuditStatus
    .CONVERGED_LOCAL_BOUNDARY_AUDIT
  )
  assert audit.local_consistency_verified
  assert audit.incoming_handoff_verified
  assert audit.path_coverage_verified is False
  assert audit.status_consistent
  assert audit.external_validation_required
  assert audit.fidelity_flags_verified
  assert audit.shock_sample_count == 1
  assert audit.covered_sample_count == 1
  assert audit.first_missing_sample_index == 1
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_internal_entropy_characteristic_continuation_builds_bounded_cell_band() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None

  result = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )

  assert result.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationStatus
    .CONVERGED_BOUNDED_CONTINUATION
  )
  assert result.converged
  assert result.local_consistency_verified
  assert result.state_sampling_available
  assert result.ambient_pressure_Pa == ambient_pressure
  assert len(result.centerline_states) == 4
  assert len(result.outer_states) == 4
  assert len(result.centerline_segments) == 4
  assert len(result.outer_segments) == 4
  assert result.terminal_segment is not None
  assert len(result.cells) == 7
  assert len(result.cell_samples) == 7
  assert result.topology.connected
  assert result.topology.forms_closed_zone
  assert result.topology.nonmanifold_edge_count == 0
  assert result.continuation_boundary_verified
  assert len(result.continuation_boundary) == 2
  assert result.cell_euler_residuals_finite
  assert result.maximum_cell_euler_residual is not None
  assert result.maximum_cell_euler_residual > 1.0e-2
  assert result.cell_euler_residuals_verified is False
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False

  for sample in result.cell_samples:
    centroid = tuple(
      sum(point[index] for point in sample.vertices_xr_m) / 3.0
      for index in (0, 1)
    )
    assert result.state_at(centroid) is not None
    assert result.total_pressure_at(centroid) is not None
    assert result.static_pressure_at(centroid) is not None
  ####
  assert result.state_at((2.0, 0.2)) is None
####


def test_internal_entropy_characteristic_continuation_audit_keeps_euler_gate_separate() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  result = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation(
    result,
  )

  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationAuditStatus
    .CONVERGED_LOCAL_CONTINUATION_AUDIT
  )
  assert audit.converged
  assert audit.local_consistency_verified
  assert audit.field_audit is not None
  assert audit.field_audit.local_consistency_verified
  assert audit.incoming_handoff_verified
  assert audit.segment_links_verified
  assert audit.reflection_anchor_verified
  assert audit.alternating_seams_verified
  assert audit.pressure_lineage_verified
  assert audit.ambient_boundary_verified
  assert audit.continuation_boundary_verified
  assert audit.topology_verified
  assert audit.cell_samples_verified
  assert audit.cell_euler_residuals_finite
  assert audit.cell_euler_residuals_verified is False
  assert audit.maximum_cell_euler_residual is not None
  assert audit.maximum_cell_euler_residual > 1.0e-2
  assert audit.status_consistent
  assert audit.fidelity_flags_verified
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_internal_entropy_characteristic_continuation_chain_carries_multiple_bands() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  solve_count = 0

  def solve_next(current, _next_index, incoming_handoff):
    nonlocal solve_count
    if solve_count == 2:
      return None
    ####
    solve_count += 1
    return solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
      current,
      incoming_handoff,
      ambient_pressure,
      cycle_count=4,
    )
  ####

  planner = plan_euler_ambient_first_wedge_entropy_characteristic_continuation_chain(
    field,
    solve_next,
    total_continuation_count=3,
  )
  audit = (
    measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_chain(
      planner,
    )
  )

  assert solve_count == 2
  assert planner.continuation_count == 2
  assert planner.resolved
  assert planner.local_sequence_verified
  assert planner.handoff_links_verified is True
  assert planner.source_links_verified
  assert planner.fresh_domains_verified
  assert planner.termination.reason is MocChainTerminationReason.SOLVER_RETURNED_NO_NEXT_CELL
  assert audit.converged
  assert audit.local_sequence_verified
  assert audit.accepted_continuation_count == 2
  assert audit.incoming_handoff_links_verified
  assert audit.source_links_verified
  assert audit.gradient_links_verified
  assert audit.fresh_domains_verified
  assert audit.step_records_verified
  assert audit.termination_verified
  assert audit.physical_chain_cell_count == 0
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_internal_entropy_characteristic_continuation_chain_mock_replays_typed_bands() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  first = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )
  second = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    first,
    first.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )
  mock = MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationChainMock(
    next_continuations=(first, second),
  )
  planner = plan_euler_ambient_first_wedge_entropy_characteristic_continuation_chain_mock(
    field,
    mock=mock,
  )
  audit = (
    measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_chain(
      planner,
    )
  )

  assert planner.continuation_count == 2
  assert planner.resolved
  assert planner.termination.reason is MocChainTerminationReason.SOLVER_RETURNED_NO_NEXT_CELL
  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationChainAuditStatus
    .CONVERGED_LOCAL_CONTINUATION_CHAIN_AUDIT
  )
  assert audit.local_sequence_verified
  assert audit.step_records_verified
  assert audit.physical_chain_cell_count == 0
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_internal_entropy_characteristic_continuation_planner_records_typed_stop() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None

  planner = plan_euler_ambient_first_wedge_entropy_characteristic_continuation_probe(
    field,
    ambient_pressure_Pa=ambient_pressure,
    cycle_count=4,
  )

  assert planner.field_count == 1
  assert planner.continued_field_count == 0
  assert planner.termination.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert planner.termination.physical_termination is False
  assert planner.diagnostics['continuation_attempt_count'] == 1
  assert planner.diagnostics['continuation_attempts'][0]['cell_count'] == 7
  assert planner.diagnostics['external_validation_required'] is True
  assert planner.diagnostics['synthetic_downstream_field_created'] is False
  assert planner.physical_chain_cell_count == 0
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
####


def test_internal_entropy_characteristic_continuation_refinement_keeps_gate_and_planner_separate() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  continuation = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )

  refinement = refine_euler_ambient_first_wedge_entropy_characteristic_continuation(
    continuation,
    subdivision_side_count=12,
  )
  assert refinement.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRefinementStatus
    .CONVERGED_DIAGNOSTIC_REFINEMENT
  )
  assert refinement.converged
  assert refinement.local_projection_verified
  assert refinement.cell_count == 1008
  assert refinement.state_sample_count > 0
  assert refinement.state_sample_count < refinement.cell_count
  assert refinement.maximum_cell_euler_residual is not None
  assert refinement.maximum_cell_euler_residual < 1.0e-2
  assert refinement.topology.connected
  assert refinement.topology.forms_closed_zone
  assert refinement.topology.nonmanifold_edge_count == 0
  assert refinement.continuation_boundary_verified
  assert refinement.cell_euler_residuals_finite
  assert refinement.cell_euler_residuals_verified
  assert refinement.physical_closure_verified is False
  assert refinement.chain_promotion_blocked
  assert refinement.production_claim_allowed is False

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_refinement(
    refinement,
  )
  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRefinementAuditStatus
    .CONVERGED_LOCAL_AUDIT
  )
  assert audit.converged
  assert audit.local_consistency_verified
  assert audit.structural_consistency_verified
  assert audit.source_continuation_gates_verified
  assert audit.topology_verified
  assert audit.state_projection_verified
  assert audit.pressure_lineage_carried
  assert audit.continuation_boundary_verified
  assert audit.cell_euler_residuals_verified
  assert audit.solver_status_consistent
  assert audit.external_validation_required
  assert audit.fidelity_flags_verified
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False

  planner = plan_euler_ambient_first_wedge_entropy_characteristic_continuation_refinement_probe(
    field,
    ambient_pressure_Pa=ambient_pressure,
    cycle_count=4,
  )
  assert planner.field_count == 1
  assert planner.continued_field_count == 0
  assert planner.termination.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert planner.termination.physical_termination is False
  assert planner.physical_chain_cell_count == 0
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
  assert planner.diagnostics['refinement_side_counts'] == (1, 4, 12, 16)
  assert len(planner.diagnostics['refinement_ladder']) == 4
  assert planner.diagnostics['refinement_consumed_as_chain_cell'] is False
####


def test_internal_entropy_characteristic_continuation_refinement_ladder_audits_resolution_trend() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  continuation = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )
  cases = tuple(
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRefinementCase(
      subdivision_side_count=side_count,
      result=refine_euler_ambient_first_wedge_entropy_characteristic_continuation(
        continuation,
        subdivision_side_count=side_count,
      ),
    )
    for side_count in (1, 4, 12, 16)
  )
  measurement = measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_refinement_ladder(
    cases,
    expected_subdivision_side_counts=(1, 4, 12, 16),
  )
  assert measurement.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRefinementMeasurementStatus
    .CONVERGED_LOCAL_REFINEMENT
  )
  assert measurement.converged
  assert measurement.local_consistency_verified
  assert measurement.subdivision_side_counts == (1, 4, 12, 16)
  assert measurement.cell_counts == (7, 112, 1008, 1792)
  assert measurement.levels_verified
  assert measurement.audits_verified
  assert measurement.topology_verified
  assert measurement.state_projection_verified
  assert measurement.pressure_lineage_verified
  assert measurement.continuation_boundary_verified
  assert measurement.cell_euler_residuals_finite
  assert measurement.final_cell_euler_residual_verified
  assert measurement.residual_nonincreasing_verified
  assert measurement.residual_reduction_verified
  assert measurement.maximum_cell_euler_residuals[-1] < 1.0e-2
  assert measurement.audits[0].status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRefinementAuditStatus
    .EULER_RESIDUAL_FAILURE
  )
  assert measurement.audits[0].structural_consistency_verified
  assert measurement.audits[0].local_consistency_verified is False
  assert measurement.physical_closure_verified is False
  assert measurement.chain_promotion_blocked
  assert measurement.production_claim_allowed is False
####


def test_internal_entropy_characteristic_continuation_remesh_solves_shared_edges_but_keeps_euler_gate_separate() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  continuation = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )

  remesh = remesh_euler_ambient_first_wedge_entropy_characteristic_continuation(
    continuation,
    subdivision_side_count=2,
  )
  assert remesh.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshStatus
    .CONVERGED_LOCAL_CHARACTERISTIC_REMESH
  )
  assert remesh.converged
  assert remesh.local_characteristic_remesh_verified
  assert remesh.cell_count == 28
  assert remesh.state_sample_count == 24
  assert len(remesh.characteristic_edges) == 8
  assert remesh.maximum_geometry_residual is not None
  assert remesh.maximum_geometry_residual <= 1.0e-6
  assert remesh.maximum_compatibility_residual is not None
  assert remesh.maximum_compatibility_residual <= 1.0e-6
  assert remesh.maximum_pressure_residual is not None
  assert remesh.maximum_pressure_residual <= 1.0e-8
  assert remesh.topology.connected
  assert remesh.topology.forms_closed_zone
  assert remesh.topology.nonmanifold_edge_count == 0
  assert remesh.continuation_boundary_verified
  assert remesh.cell_euler_residuals_finite
  assert remesh.maximum_cell_euler_residual is not None
  assert remesh.maximum_cell_euler_residual > 1.0e-2
  assert remesh.cell_euler_residuals_verified is False
  assert remesh.physical_closure_verified is False
  assert remesh.chain_promotion_blocked
  assert remesh.production_claim_allowed is False

  frontier = extract_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier(
    remesh,
  )
  assert frontier.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierStatus
    .CONVERGED_BOUNDED_FRONTIER
  )
  assert frontier.converged
  assert frontier.edge_index == 7
  assert frontier.family is not None
  assert frontier.family.value == 'C-'
  assert frontier.sample_count == 3
  assert frontier.samples[0].point_m == remesh.characteristic_edges[7].points_xr_m[0]
  assert frontier.samples[-1].point_m == remesh.characteristic_edges[7].points_xr_m[-1]
  assert frontier.physical_closure_verified is False
  assert frontier.chain_promotion_blocked
  assert frontier.production_claim_allowed is False

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_remesh(
    remesh,
  )
  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshAuditStatus
    .CONVERGED_LOCAL_AUDIT
  )
  assert audit.converged
  assert audit.local_consistency_verified
  assert audit.structural_consistency_verified
  assert audit.source_continuation_gates_verified
  assert audit.topology_verified
  assert audit.cell_samples_verified
  assert audit.edge_points_covered
  assert audit.edge_traces_verified
  assert audit.characteristic_geometry_verified
  assert audit.variable_entropy_compatibility_verified
  assert audit.pressure_lineage_carried
  assert audit.continuation_boundary_verified
  assert audit.cell_euler_residuals_finite
  assert audit.cell_euler_residuals_verified is False
  assert audit.solver_status_consistent
  assert audit.external_validation_required
  assert audit.fidelity_flags_verified
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_internal_entropy_characteristic_continuation_remesh_conforms_folded_patches() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  continuation = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )

  remesh = remesh_euler_ambient_first_wedge_entropy_characteristic_continuation(
    continuation,
    subdivision_side_count=4,
  )
  assert remesh.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshStatus
    .CONVERGED_LOCAL_CHARACTERISTIC_REMESH
  )
  assert remesh.converged
  assert remesh.local_characteristic_remesh_verified
  assert remesh.cell_count == 112
  assert remesh.state_sample_count == 75
  assert len(remesh.characteristic_edges) == 8
  assert all(len(edge.points_xr_m) == 5 for edge in remesh.characteristic_edges)
  assert len(remesh.interior_characteristic_intersections) == 21
  assert remesh.interior_characteristic_rows_required
  assert remesh.interior_characteristic_intersections_verified
  assert remesh.maximum_intersection_geometry_residual is not None
  assert remesh.maximum_intersection_geometry_residual <= 1.0e-6
  assert remesh.maximum_intersection_compatibility_residual is not None
  assert remesh.maximum_intersection_compatibility_residual <= 1.0e-6
  assert remesh.maximum_intersection_pressure_residual is not None
  assert remesh.maximum_intersection_pressure_residual <= 1.0e-8
  assert all(
    intersection.forward_verified
    for intersection in remesh.interior_characteristic_intersections
  )
  assert remesh.topology.connected
  assert remesh.topology.forms_closed_zone
  assert remesh.topology.nonmanifold_edge_count == 0
  assert remesh.cell_euler_residuals_finite
  assert remesh.maximum_cell_euler_residual is not None
  assert remesh.maximum_cell_euler_residual > 1.0e-2
  assert remesh.cell_euler_residuals_verified is False
  assert remesh.interior_characteristic_closure_verified is False
  assert remesh.physical_closure_verified is False
  assert remesh.chain_promotion_blocked
  assert remesh.production_claim_allowed is False

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_remesh(
    remesh,
  )
  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshAuditStatus
    .CONVERGED_LOCAL_AUDIT
  )
  assert audit.converged
  assert audit.local_consistency_verified
  assert audit.structural_consistency_verified
  assert audit.cell_overlap_pair_count == 0
  assert audit.cell_overlaps_verified
  assert audit.characteristic_network_verified
  assert audit.interior_characteristic_intersection_count == 21
  assert audit.interior_characteristic_rows_required
  assert audit.interior_characteristic_intersections_verified
  assert audit.maximum_intersection_geometry_residual is not None
  assert audit.maximum_intersection_geometry_residual <= 1.0e-6
  assert audit.maximum_intersection_compatibility_residual is not None
  assert audit.maximum_intersection_compatibility_residual <= 1.0e-6
  assert audit.maximum_intersection_pressure_residual is not None
  assert audit.maximum_intersection_pressure_residual <= 1.0e-8
  assert audit.cell_euler_residuals_verified is False
  assert audit.external_validation_required
  assert audit.fidelity_flags_verified
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_entropy_continuation_remesh_accepts_side64_diagnostic_resolution() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  continuation = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )
  rejected_source = replace(
    continuation,
    status=(
      MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationStatus
      .EULER_RESIDUAL_FAILURE
    ),
  )

  remesh = remesh_euler_ambient_first_wedge_entropy_characteristic_continuation(
    rejected_source,
    subdivision_side_count=64,
  )

  assert remesh.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshStatus
    .SOURCE_REQUIRED
  )
  assert 'requires a converged locally consistent continuation' in remesh.message
####


def test_32_side_characteristic_remesh_has_unique_topology_but_fails_euler_gate() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  continuation = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )

  coarse_remesh = remesh_euler_ambient_first_wedge_entropy_characteristic_continuation(
    continuation,
    subdivision_side_count=16,
  )
  remesh = remesh_euler_ambient_first_wedge_entropy_characteristic_continuation(
    continuation,
    subdivision_side_count=32,
  )

  assert coarse_remesh.converged
  assert coarse_remesh.maximum_cell_euler_residual is not None
  assert coarse_remesh.maximum_cell_euler_residual > 1.0e-2
  assert remesh.converged
  assert remesh.local_characteristic_remesh_verified
  assert remesh.subdivision_side_count == 32
  assert remesh.maximum_cell_euler_residual is not None
  assert remesh.maximum_cell_euler_residual > 1.0e-2
  assert remesh.cell_euler_residuals_finite
  assert remesh.cell_euler_residuals_verified is False
  assert remesh.interior_characteristic_rows_required
  assert remesh.interior_characteristic_intersections_verified
  assert remesh.interior_characteristic_closure_verified is False
  assert remesh.physical_closure_verified is False
  assert remesh.chain_promotion_blocked
  assert remesh.production_claim_allowed is False

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_remesh(
    remesh,
  )
  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRemeshAuditStatus
    .CONVERGED_LOCAL_AUDIT
  )
  assert audit.local_consistency_verified
  assert audit.cell_overlap_pair_count == 0
  assert audit.cell_overlaps_verified
  assert audit.characteristic_network_verified
  assert audit.cell_euler_residuals_verified is False
  assert audit.interior_characteristic_intersections_verified
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_internal_entropy_characteristic_continuation_remesh_planner_records_ladder_without_consuming_cells() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  planner = plan_euler_ambient_first_wedge_entropy_characteristic_continuation_remesh_probe(
    field,
    ambient_pressure_Pa=ambient_pressure,
    cycle_count=4,
  )
  assert planner.field_count == 1
  assert planner.continued_field_count == 0
  assert planner.termination.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert planner.termination.physical_termination is False
  assert planner.physical_chain_cell_count == 0
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
  assert planner.diagnostics['remesh_side_counts'] == (1, 2, 4, 8, 16, 32)
  assert len(planner.diagnostics['remesh_ladder']) == 6
  assert [
    entry['cell_count'] for entry in planner.diagnostics['remesh_ladder']
  ] == [7, 28, 112, 448, 1792, 7168]
  assert all(
    entry['local_characteristic_remesh_verified']
    for entry in planner.diagnostics['remesh_ladder']
  )
  assert planner.diagnostics['remesh_ladder'][-1][
    'interior_characteristic_intersection_count'
  ] == 3255
  assert planner.diagnostics['remesh_ladder'][-1][
    'interior_characteristic_intersections_verified'
  ]
  assert not planner.diagnostics['remesh_ladder'][-1][
    'cell_euler_residuals_verified'
  ]
  assert planner.diagnostics['remesh_ladder'][-1][
    'maximum_cell_euler_residual'
  ] > 1.0e-2
  assert planner.diagnostics['remesh_consumed_as_chain_cell'] is False
  assert planner.diagnostics['external_validation_required'] is True
####


def test_internal_entropy_characteristic_remesh_free_boundary_probe_stops_at_remesh_boundary() -> None:
  _, field = _internal_field()
  continuation_ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert continuation_ambient_pressure is not None
  continuation = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    continuation_ambient_pressure,
    cycle_count=4,
  )
  remesh = remesh_euler_ambient_first_wedge_entropy_characteristic_continuation(
    continuation,
    subdivision_side_count=4,
  )
  handoff = remesh.continuation_boundary
  ambient_pressure = remesh.diagnostic_static_pressure_at(handoff[0].point_m)
  assert ambient_pressure is not None

  attempt = solve_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary(
    remesh,
    handoff,
    handoff[0].point_m,
    ambient_pressure,
    handoff[0].state.theta_rad - 1.0e-6,
    handoff[0].state.theta_rad + 1.0e-6,
    sample_count=9,
    position_tolerance_m=1.0e-8,
    allow_zero_strength_attachment=True,
  )

  assert attempt.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
    .UPSTREAM_REMESH_BOUNDARY
  )
  assert attempt.shock is not None
  assert attempt.shock.status.value == 'upstream_field_failure'
  assert attempt.shock_sample_count == 1
  assert attempt.covered_sample_count == 1
  assert attempt.first_missing_sample_index == 1
  assert attempt.outgoing_frontier_verified
  assert attempt.frontier_coverage is not None
  assert attempt.frontier_coverage.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierCoverageStatus
    .FRONTIER_EXTERIOR
  )
  assert attempt.frontier_coverage.first_missing_sample_index == 1
  assert attempt.frontier_coverage.first_exterior_sample_index == 1
  assert attempt.frontier_coverage.first_exterior_signed_offset_m is not None
  assert attempt.frontier_coverage.first_exterior_signed_offset_m > 0.0
  assert attempt.shock.failed_point_m is not None
  direct_frontier_audit = (
    audit_euler_ambient_first_wedge_entropy_characteristic_remesh_frontier_path(
      attempt.frontier_coverage.frontier,
      (*attempt.shock.shock_points_m, attempt.shock.failed_point_m),
    )
  )
  assert direct_frontier_audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierCoverageStatus
    .FRONTIER_EXTERIOR
  )
  assert direct_frontier_audit.first_exterior_sample_index == 1
  assert attempt.source_remesh_verified
  assert attempt.source_cell_euler_residuals_verified is False
  assert attempt.reflected_free_boundary_verified is False
  assert attempt.physical_closure_verified is False
  assert attempt.chain_promotion_blocked
  assert attempt.production_claim_allowed is False
  assert attempt.as_chain_termination_decision().reason is (
    MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  )

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary(
    attempt,
    position_tolerance_m=1.0e-8,
  )
  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryAuditStatus
    .CONVERGED_LOCAL_BOUNDARY_AUDIT
  )
  assert audit.converged
  assert audit.local_consistency_verified
  assert audit.source_remesh_verified
  assert audit.source_cell_euler_residuals_verified is False
  assert audit.source_cell_euler_residuals_flag_consistent
  assert audit.path_coverage_verified is False
  assert audit.frontier_coverage_verified
  assert audit.frontier_coverage_status == (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierCoverageStatus
    .FRONTIER_EXTERIOR.value
  )
  assert audit.frontier_sample_count == 5
  assert audit.frontier_first_exterior_sample_index == 1
  assert audit.frontier_first_exterior_signed_offset_m is not None
  assert audit.frontier_first_exterior_signed_offset_m > 0.0
  assert audit.status_consistent
  assert audit.external_validation_required
  assert audit.fidelity_flags_verified
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_internal_entropy_characteristic_frontier_bridge_keeps_missing_support_blocked() -> None:
  _, field = _internal_field()
  start = field.continuation_boundary[0]
  ambient_pressure = field.static_pressure_at(start.point_m)
  assert ambient_pressure is not None
  continuation = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )
  remesh = remesh_euler_ambient_first_wedge_entropy_characteristic_continuation(
    continuation,
    subdivision_side_count=32,
  )
  handoff = remesh.continuation_boundary
  remesh_ambient_pressure = remesh.diagnostic_static_pressure_at(
    handoff[0].point_m,
  )
  assert remesh_ambient_pressure is not None

  attempt = solve_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary(
    remesh,
    handoff,
    handoff[0].point_m,
    remesh_ambient_pressure,
    handoff[0].state.theta_rad - 1.0e-6,
    handoff[0].state.theta_rad + 1.0e-6,
    sample_count=9,
    position_tolerance_m=1.0e-8,
    allow_zero_strength_attachment=True,
    allow_zero_strength_endpoints=True,
    use_outgoing_frontier_bridge=True,
  )

  assert attempt.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
    .REFLECTED_FIELD_FAILURE
  )
  assert attempt.outgoing_frontier_bridge_enabled
  assert attempt.outgoing_frontier_bridge_verified
  assert attempt.outgoing_frontier_bridge is not None
  assert attempt.outgoing_frontier_bridge.converged
  assert attempt.outgoing_frontier_bridge.family.value == 'C+'
  assert attempt.outgoing_frontier_layer_verified
  assert len(attempt.outgoing_frontier_layer_segments) == 32
  assert len(attempt.outgoing_frontier_layer_cells) == 63
  assert max(attempt.outgoing_frontier_layer_cell_euler_residuals) < 1.0e-2
  assert attempt.shock is not None
  assert not attempt.shock.converged
  assert attempt.shock.status is MocFreeBoundaryShockStatus.GEOMETRY_FAILURE
  assert attempt.shock.failed_sample_index == 1
  assert attempt.shock_sample_count == 1
  assert attempt.covered_sample_count == 1
  assert attempt.first_missing_sample_index == 1
  assert not attempt.path_coverage_verified
  assert attempt.frontier_coverage is not None
  assert attempt.frontier_coverage.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierCoverageStatus
    .FRONTIER_EXTERIOR
  )
  assert attempt.frontier_coverage.covered_points_m == (
    attempt.frontier_coverage.requested_points_m[:1]
  )
  assert attempt.frontier_coverage.requested_sample_count == 2
  assert attempt.frontier_coverage.covered_sample_count == 1
  assert attempt.frontier_coverage.first_exterior_sample_index == 1
  assert attempt.frontier_coverage.first_exterior_signed_offset_m > 1.0e-8
  assert not attempt.reflected_free_boundary_verified
  assert not attempt.physical_closure_verified
  assert attempt.chain_promotion_blocked
  assert attempt.production_claim_allowed is False
  assert attempt.as_chain_termination_decision().reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary(
    attempt,
    position_tolerance_m=1.0e-8,
  )
  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryAuditStatus
    .REFLECTED_FIELD_FAILURE
  )
  assert not audit.converged
  assert not audit.local_consistency_verified
  assert not audit.path_coverage_verified
  assert audit.remesh_audit is not None
  assert audit.remesh_audit.local_consistency_verified
  assert audit.remesh_audit.cell_overlap_pair_count == 0
  assert audit.remesh_audit.cell_overlaps_verified
  assert audit.remesh_audit.characteristic_network_verified
  assert audit.remesh_audit.cell_euler_residuals_verified is False
  assert audit.outgoing_frontier_bridge_enabled
  assert audit.outgoing_frontier_bridge_verified
  assert audit.outgoing_frontier_bridge_status == (
    'converged_variable_entropy_characteristic_segment'
  )
  assert audit.frontier_coverage_verified
  assert not audit.reflected_free_boundary_verified
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.external_validation_required

  tampered = replace(
    attempt,
    outgoing_frontier_bridge=replace(
      attempt.outgoing_frontier_bridge,
      geometry_residual=0.5,
    ),
  )
  tampered_audit = (
    measure_moc_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary(
      tampered,
      position_tolerance_m=1.0e-8,
    )
  )
  assert not tampered_audit.converged
  assert tampered_audit.outgoing_frontier_bridge_enabled
  assert not tampered_audit.outgoing_frontier_bridge_verified
####


def test_internal_entropy_characteristic_remesh_free_boundary_planner_frontier_bridge_remains_nonphysical() -> None:
  _, field = _internal_field()
  start = field.continuation_boundary[0]
  ambient_pressure = field.static_pressure_at(start.point_m)
  assert ambient_pressure is not None

  planner = plan_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary_probe(
    field,
    ambient_pressure_Pa=ambient_pressure,
    outer_downstream_flow_angle_lower_rad=start.state.theta_rad - 1.0e-6,
    outer_downstream_flow_angle_upper_rad=start.state.theta_rad + 1.0e-6,
    sample_count=9,
    position_tolerance_m=1.0e-8,
    allow_zero_strength_attachment=True,
    allow_zero_strength_endpoints=True,
    use_outgoing_frontier_bridge=True,
  )

  assert planner.field_count == 1
  assert planner.continued_field_count == 0
  assert planner.termination.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert planner.termination.physical_termination is False
  assert planner.physical_chain_cell_count == 0
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
  assert planner.diagnostics['outgoing_frontier_bridge_enabled'] is True
  assert planner.diagnostics['outgoing_frontier_bridge_verified'] is True
  attempt = planner.diagnostics['remesh_free_boundary_attempts'][0]
  assert attempt['outgoing_frontier_bridge_enabled'] is True
  assert attempt['outgoing_frontier_bridge_verified'] is True
  assert attempt['outgoing_frontier_bridge']['status'] == (
    'converged_variable_entropy_characteristic_segment'
  )
  assert attempt['status'] == (
    'entropy_characteristic_remesh_free_boundary_reflected_field_failure'
  )
  assert attempt['path_coverage_verified'] is False
  assert attempt['frontier_coverage']['requested_sample_count'] == 2
  assert attempt['frontier_coverage']['covered_sample_count'] == 1
  assert attempt['frontier_coverage']['first_missing_sample_index'] == 1
  assert attempt['physical_field']['status'] == 'ambient_attachment_failure'
  assert attempt['attachment_status'] == 'ambient_attachment_shock_failure'
  assert attempt['shock']['failed_sample_index'] == 1
  assert 'does not travel toward the centerline' in (
    attempt['shock']['message']
  )
  geometry_failure = attempt['shock']['geometry_failure']
  assert geometry_failure['sample_index'] == 1
  assert geometry_failure['upstream_mach'] > 2.0
  assert abs(geometry_failure['upstream_theta_rad'] - 0.16316827848815235) < 1.0e-8
  assert abs(geometry_failure['downstream_flow_angle_rad'] - 0.17089862691160207) < 1.0e-8
  assert geometry_failure['signed_turn_rad'] == pytest.approx(
    geometry_failure['downstream_flow_angle_rad'] - geometry_failure['upstream_theta_rad'],
    abs=1.0e-12,
  )
  assert abs(geometry_failure['signed_turn_rad'] - 0.007730348423449718) < 1.0e-8
  assert geometry_failure['beta_rad'] > 0.0
  assert geometry_failure['shock_tangent_y_component'] > 0.0
  assert geometry_failure['geometry_gate'] == (
    'tangent-must-travel-toward-centerline'
  )
  assert attempt['physical_closure_verified'] is False
  assert attempt['chain_promotion_blocked'] is True
  assert attempt['external_validation_required'] is True
  assert planner.diagnostics['synthetic_downstream_field_created'] is False
  assert planner.diagnostics['physical_chain_cell_count'] == 0
####


def test_internal_remesh_free_boundary_negative_turn_stops_without_pressure_root() -> None:
  _, field = _internal_field()
  start = field.continuation_boundary[0]
  ambient_pressure = field.static_pressure_at(start.point_m)
  assert ambient_pressure is not None

  planner = plan_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary_probe(
    field,
    ambient_pressure_Pa=ambient_pressure,
    outer_downstream_flow_angle_lower_rad=start.state.theta_rad - 1.0e-2,
    outer_downstream_flow_angle_upper_rad=start.state.theta_rad - 1.0e-3,
    sample_count=9,
    position_tolerance_m=1.0e-8,
    allow_zero_strength_attachment=True,
    allow_zero_strength_endpoints=True,
    allow_negative_turn=True,
    use_outgoing_frontier_bridge=True,
  )

  assert planner.diagnostics['allow_negative_turn'] is True
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
  attempt = planner.diagnostics['remesh_free_boundary_attempts'][0]
  assert attempt['allow_negative_turn'] is True
  assert attempt['status'] == (
    'entropy_characteristic_remesh_free_boundary_reflected_field_failure'
  )
  assert attempt['physical_field_status'] == 'ambient_attachment_failure'
  assert attempt['attachment_status'] == 'ambient_attachment_bracket_failure'
  assert 'does not straddle the ambient attachment pressure residual' in (
    attempt['message']
  )
  assert attempt['shock_sample_count'] == 0
  assert attempt['physical_closure_verified'] is False
  assert attempt['chain_promotion_blocked'] is True
  assert attempt['production_claim_allowed'] is False
####


def test_internal_remesh_free_boundary_negative_turn_opt_in_keeps_geometry_gate() -> None:
  _, field = _internal_field()
  start = field.continuation_boundary[0]
  ambient_pressure = field.static_pressure_at(start.point_m)
  assert ambient_pressure is not None

  planner = plan_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary_probe(
    field,
    ambient_pressure_Pa=ambient_pressure,
    outer_downstream_flow_angle_lower_rad=start.state.theta_rad - 2.0e-2,
    outer_downstream_flow_angle_upper_rad=start.state.theta_rad,
    sample_count=9,
    position_tolerance_m=1.0e-8,
    allow_zero_strength_attachment=True,
    allow_zero_strength_endpoints=True,
    allow_negative_turn=True,
    use_outgoing_frontier_bridge=True,
  )

  attempt = planner.diagnostics['remesh_free_boundary_attempts'][0]
  assert planner.diagnostics['allow_negative_turn'] is True
  assert attempt['allow_negative_turn'] is True
  assert attempt['shock']['failed_sample_index'] == 1
  geometry_failure = attempt['shock']['geometry_failure']
  assert geometry_failure['signed_turn_rad'] == pytest.approx(
    geometry_failure['downstream_flow_angle_rad'] - geometry_failure['upstream_theta_rad'],
    abs=1.0e-12,
  )
  assert abs(geometry_failure['signed_turn_rad'] - 0.007730348423449718) < 1.0e-8
  assert geometry_failure['shock_tangent_y_component'] > 0.0
  assert geometry_failure['geometry_gate'] == (
    'tangent-must-travel-toward-centerline'
  )
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
  assert attempt['physical_closure_verified'] is False
  assert attempt['chain_promotion_blocked'] is True
  assert attempt['production_claim_allowed'] is False
####


def test_internal_entropy_characteristic_layer_keeps_shock_closure_blocked() -> None:
  _, field = _internal_field()
  start = field.continuation_boundary[0]
  ambient_pressure = field.static_pressure_at(start.point_m)
  assert ambient_pressure is not None
  continuation = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=4,
  )
  remesh = remesh_euler_ambient_first_wedge_entropy_characteristic_continuation(
    continuation,
    subdivision_side_count=32,
  )
  source_sampler = _FrontierBridgeDiagnosticSampler(remesh.cell_samples)
  sampled_state = source_sampler.state_at(
    (3.740023843, 0.023953863),
    position_tolerance_m=1.0e-8,
  )
  assert sampled_state is not None
  assert abs(sampled_state.x_m - 3.740023843) < 1.0e-8
  assert abs(sampled_state.y_m - 0.023953863) < 1.0e-8
  assert sampled_state.mach > 1.0
  handoff = remesh.continuation_boundary
  remesh_ambient_pressure = remesh.diagnostic_static_pressure_at(
    handoff[0].point_m,
  )
  assert remesh_ambient_pressure is not None
  attempt = solve_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary(
    remesh,
    handoff,
    handoff[0].point_m,
    remesh_ambient_pressure,
    handoff[0].state.theta_rad - 1.0e-6,
    handoff[0].state.theta_rad + 1.0e-6,
    sample_count=9,
    position_tolerance_m=1.0e-8,
    allow_zero_strength_attachment=True,
    allow_zero_strength_endpoints=True,
    use_outgoing_frontier_bridge=True,
  )
  assert attempt.physical_field is not None
  assert attempt.physical_field.field is None
  assert attempt.shock is not None
  assert attempt.shock.failed_sample_index == 1
  assert attempt.shock.status is MocFreeBoundaryShockStatus.GEOMETRY_FAILURE
  assert attempt.outgoing_frontier_layer_verified
  assert attempt.physical_closure_verified is False
  assert attempt.chain_promotion_blocked
  assert attempt.production_claim_allowed is False
####


def test_internal_entropy_characteristic_remesh_free_boundary_planner_keeps_boundary_typed() -> None:
  _, field = _internal_field()
  start = field.continuation_boundary[0]
  ambient_pressure = field.static_pressure_at(start.point_m)
  assert ambient_pressure is not None
  planner = plan_euler_ambient_first_wedge_entropy_characteristic_remesh_free_boundary_probe(
    field,
    ambient_pressure_Pa=ambient_pressure,
    outer_downstream_flow_angle_lower_rad=start.state.theta_rad - 1.0e-6,
    outer_downstream_flow_angle_upper_rad=start.state.theta_rad + 1.0e-6,
    sample_count=9,
    position_tolerance_m=1.0e-8,
    allow_zero_strength_attachment=True,
  )

  assert planner.field_count == 1
  assert planner.continued_field_count == 0
  assert planner.termination.reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert planner.termination.physical_termination is False
  assert planner.physical_chain_cell_count == 0
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
  assert planner.diagnostics['remesh_free_boundary_attempt_count'] == 1
  attempt = planner.diagnostics['remesh_free_boundary_attempts'][0]
  assert attempt['status'] == (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFreeBoundaryStatus
    .UPSTREAM_REMESH_BOUNDARY.value
  )
  assert attempt['first_missing_sample_index'] == 1
  assert attempt['outgoing_frontier_verified'] is True
  assert attempt['frontier_coverage_status'] == (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierCoverageStatus
    .FRONTIER_EXTERIOR.value
  )
  assert attempt['frontier_coverage']['first_exterior_sample_index'] == 1
  assert attempt['frontier_coverage']['first_exterior_signed_offset_m'] > 0.0
  assert planner.diagnostics['outgoing_frontier_verified'] is True
  assert planner.diagnostics['outgoing_frontier_sample_count'] == 33
  assert planner.diagnostics['frontier_path_coverage_status'] == (
    MocEulerAmbientFirstWedgeEntropyCharacteristicRemeshFrontierCoverageStatus
    .FRONTIER_EXTERIOR.value
  )
  assert planner.diagnostics['frontier_first_exterior_sample_index'] == 1
  assert planner.diagnostics['remesh_free_boundary_consumed_as_chain_cell'] is False
  assert planner.diagnostics['external_validation_required'] is True
  assert planner.diagnostics['synthetic_downstream_field_created'] is False
####


def test_internal_entropy_characteristic_field_has_independent_audit() -> None:
  _, result = _internal_field()

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_field(
    result,
  )

  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldAuditStatus
    .CONVERGED_LOCAL_AUDIT
  )
  assert audit.converged
  assert audit.local_consistency_verified
  assert audit.source_trial_gates_verified
  assert audit.topology_verified
  assert audit.state_samples_finite
  assert audit.continuation_boundary_verified
  assert audit.pressure_lineage_verified
  assert audit.characteristic_geometry_verified
  assert audit.variable_entropy_compatibility_verified
  assert audit.cell_euler_residuals_finite
  assert audit.cell_euler_residuals_verified
  assert audit.internal_characteristic_closure_verified
  assert audit.solver_status_consistent
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_internal_entropy_characteristic_audit_rejects_tampered_node() -> None:
  _, result = _internal_field()
  node = result.nodes[3]
  tampered_state = replace(node.state, theta_rad=node.state.theta_rad + 0.01)
  tampered_node = replace(node, state=tampered_state)
  tampered = replace(
    result,
    nodes=(result.nodes[0], result.nodes[1], result.nodes[2], tampered_node, *result.nodes[4:]),
  )

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_field(
    tampered,
  )

  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldAuditStatus.STATE_FAILURE
  )
  assert not audit.converged
  assert not audit.local_consistency_verified
####


def test_internal_entropy_characteristic_audit_rejects_weakened_cached_flag() -> None:
  _, result = _internal_field()
  tampered = replace(result, internal_characteristic_closure_verified=False)

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_field(
    tampered,
  )

  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldAuditStatus.FLAG_FAILURE
  )
  assert audit.internal_characteristic_closure_verified
  assert not audit.solver_status_consistent
  assert not audit.local_consistency_verified
####


def test_internal_entropy_characteristic_planner_stops_before_chain_promotion() -> None:
  entropy_trial, _ = _internal_field()
  planner = plan_euler_ambient_first_wedge_entropy_characteristic_field(
    entropy_trial,
  )

  assert planner.attempted
  assert planner.resolved
  assert planner.field is not None
  assert planner.step is not None
  assert planner.step.result_internal_characteristic_closure_verified
  assert planner.step.result_continuation_boundary_sample_count == 3
  assert planner.step.result_continuation_boundary_verified
  assert planner.physical_chain_cell_count == 0
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
  assert planner.termination.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert planner.termination.physical_termination is False
  assert planner.termination.diagnostics['required_next_gate'] == (
    'reflected-free-boundary-coupling-and-external-validation-before-'
    'continued-shock-cell-chain'
  )
####


def test_internal_entropy_characteristic_chain_has_typed_nonphysical_stop() -> None:
  _, field = _internal_field()

  planner = plan_euler_ambient_first_wedge_entropy_characteristic_field_chain_mock(
    field,
  )
  audit = (
    measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_chain(
      planner,
    )
  )

  assert planner.resolved
  assert planner.local_sequence_verified
  assert planner.field_count == 1
  assert planner.continued_field_count == 0
  assert planner.handoff_links_verified is True
  assert planner.physical_chain_cell_count == 0
  assert planner.termination.reason is (
    MocChainTerminationReason.SOLVER_RETURNED_NO_NEXT_CELL
  )
  assert planner.termination.physical_termination is False
  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldChainAuditStatus
    .CONVERGED_LOCAL_CHAIN_AUDIT
  )
  assert audit.converged
  assert audit.local_consistency_verified
  assert audit.handoff_links_verified
  assert audit.fresh_domains_verified
  assert audit.termination_verified
  assert audit.planner_resolved_consistent
  assert audit.physical_chain_cell_count == 0
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_internal_entropy_characteristic_chain_downgrades_physical_stop() -> None:
  _, field = _internal_field()

  def physical_stop(current, next_field_index, incoming_handoff):
    assert incoming_handoff == current.continuation_boundary
    return MocChainTerminationDecision(
      physical_termination=True,
      reason=MocChainTerminationReason.PHYSICAL_TERMINATION,
      message='fixture attempted a physical stop',
    )
  ####

  planner = plan_euler_ambient_first_wedge_entropy_characteristic_field_chain(
    field,
    physical_stop,
    total_field_count=1,
  )

  assert planner.termination.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert planner.termination.physical_termination is False
  assert planner.field_count == 1
  assert planner.physical_chain_cell_count == 0
  assert planner.chain_promotion_blocked
  assert planner.steps[-1].result_termination_reason is (
    MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  )
####


def test_internal_entropy_characteristic_chain_rejects_replayed_seed() -> None:
  _, field = _internal_field()

  planner = plan_euler_ambient_first_wedge_entropy_characteristic_field_chain_mock(
    field,
    mock=MocEulerAmbientFirstWedgeEntropyCharacteristicFieldChainMock(
      next_fields=(field,),
    ),
  )

  assert planner.field_count == 1
  assert planner.termination.reason is MocChainTerminationReason.STATE_NOT_CARRIED
  assert planner.steps[-1].result_kind == 'field-reuse-rejected'
  assert planner.physical_chain_cell_count == 0
####


def test_internal_entropy_characteristic_chain_audit_rejects_tampered_link() -> None:
  _, field = _internal_field()
  planner = plan_euler_ambient_first_wedge_entropy_characteristic_field_chain_mock(
    field,
  )
  tampered_step = replace(
    planner.steps[0],
    incoming_handoff_fingerprint='tampered',
  )
  tampered = replace(planner, steps=(tampered_step,))

  audit = (
    measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_chain(
      tampered,
    )
  )

  assert audit.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldChainAuditStatus
    .HANDOFF_FAILURE
  )
  assert not audit.converged
  assert not audit.local_consistency_verified
####


def test_internal_entropy_characteristic_continuation_closure_chain_blocks_euler_residual_failure() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None

  planner = plan_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain_reference(
    field,
    ambient_pressure_Pa=ambient_pressure,
    total_closure_count=1,
    cycle_count=4,
    subdivision_side_count=32,
  )

  assert planner.closure_count == 0
  assert planner.local_physical_closure_count == 0
  assert planner.termination.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert not planner.resolved
  assert planner.local_sequence_verified
  assert planner.steps[-1].result_kind == 'closure-rejected'
  assert planner.steps[-1].result_status == (
    'entropy_characteristic_continuation_closure_euler_residual_failure'
  )
  assert planner.steps[-1].result_source_cell_euler_residuals_verified is False
  assert planner.closures == ()
  assert planner.physical_chain_cell_count == 0
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain(
    planner,
  )
  assert not audit.converged
  assert not audit.local_consistency_verified
  assert audit.accepted_closure_count == 0
  assert audit.local_closure_gates_verified
  assert not audit.termination_verified
  assert audit.fidelity_flags_verified
  assert audit.physical_chain_cell_count == 0
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_internal_entropy_characteristic_frontiers_reconcile_and_audit_without_promotion() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  planner = plan_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain_reference(
    field,
    ambient_pressure_Pa=ambient_pressure,
    total_closure_count=2,
    cycle_count=4,
    subdivision_side_count=32,
  )

  reconciliation = reconcile_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain(
    planner,
  )

  assert reconciliation.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFrontierReconciliationStatus
    .CHAIN_REQUIRED
  )
  assert not reconciliation.converged
  assert not reconciliation.global_reconciled
  assert reconciliation.frontier_count == 0
  assert reconciliation.anchors == ()
  assert reconciliation.seams == ()
  assert reconciliation.seam_count == 0
  assert reconciliation.frontier_sample_counts == ()
  assert reconciliation.physical_chain_cell_count == 0
  assert reconciliation.physical_closure_verified is False
  assert reconciliation.chain_promotion_blocked
  assert reconciliation.production_claim_allowed is False

  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_frontier_reconciliation(
    reconciliation,
  )
  assert not audit.converged
  assert not audit.local_consistency_verified
  assert audit.reextracted_frontier_count == 0
  assert not audit.termination_verified
  assert not audit.fidelity_flags_verified
  assert audit.physical_chain_cell_count == 0
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####



def test_internal_entropy_characteristic_frontier_reconciliation_records_orientation_stop() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  cases = []
  for angle in (1.0e-6, 2.0e-6, 5.0e-6):
    planner = plan_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain_reference(
      field,
      ambient_pressure_Pa=ambient_pressure,
      total_closure_count=2,
      cycle_count=4,
      subdivision_side_count=32,
      outer_flow_angle_half_width_rad=angle,
    )
    reconciliation = reconcile_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain(
      planner,
    )
    cases.append(
      MocEulerAmbientFirstWedgeEntropyCharacteristicFrontierReconciliationRefinementCase(
        case_id=f'angle-{angle:g}',
        outer_flow_angle_half_width_rad=angle,
        cycle_count=4,
        subdivision_side_count=32,
        closure_count=reconciliation.frontier_count,
        result=reconciliation,
      )
    )
    assert planner.termination.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
    assert 'Euler residual gate' in planner.termination.message
    assert planner.closures == ()
    assert reconciliation.frontier_count == 0
  ####

  measurement = (
    measure_moc_euler_ambient_first_wedge_entropy_characteristic_frontier_reconciliation_refinement_ladder(
      cases,
      expected_case_ids=('angle-1e-06', 'angle-2e-06', 'angle-5e-06'),
    )
  )

  assert measurement.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicFrontierReconciliationRefinementStatus
    .CASE_FAILURE
  )
  assert not measurement.converged
  assert not measurement.local_consistency_verified
  assert measurement.case_ids_verified
  assert measurement.parameter_refinement_verified
  assert measurement.closure_counts == (0, 0, 0)
  assert measurement.frontier_counts == (0, 0, 0)
  assert measurement.seam_counts == (0, 0, 0)
  assert not measurement.audits_verified
  assert measurement.physical_chain_cell_count == 0
  assert measurement.physical_closure_verified is False
  assert measurement.chain_promotion_blocked
  assert measurement.production_claim_allowed is False
####


def test_internal_entropy_characteristic_continuation_closure_chain_mock_replays_typed_candidate() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  incoming = field.continuation_boundary
  candidate = solve_euler_ambient_first_wedge_entropy_characteristic_continuation_closure(
    field,
    incoming,
    ambient_pressure,
    incoming[0].state.theta_rad - 1.0e-6,
    incoming[0].state.theta_rad + 1.0e-6,
    cycle_count=4,
    subdivision_side_count=32,
  )
  assert not candidate.converged
  assert candidate.source_euler_gate_verified is False
  assert candidate.status is (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationClosureStatus
    .EULER_RESIDUAL_FAILURE
  )

  planner = plan_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain_mock(
    field,
    mock=MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationClosureChainMock(
      next_closures=(candidate,),
    ),
  )

  assert planner.closures == ()
  assert not planner.resolved
  assert planner.local_sequence_verified
  assert planner.termination.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert planner.steps[-1].result_kind == 'closure-rejected'
  assert planner.steps[-1].result_status == candidate.status.value
  assert planner.physical_chain_cell_count == 0
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain(
    planner,
  )
  assert not audit.converged
  assert not audit.local_consistency_verified
  assert audit.step_records_verified
  assert not audit.termination_verified
####


def test_internal_entropy_characteristic_continuation_closure_chain_keeps_euler_gate_explicit() -> None:
  _, field = _internal_field()
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  assert ambient_pressure is not None
  planner = plan_euler_ambient_first_wedge_entropy_characteristic_continuation_closure_chain_reference(
    field,
    ambient_pressure_Pa=ambient_pressure,
    total_closure_count=1,
    cycle_count=4,
    subdivision_side_count=16,
  )

  assert planner.closure_count == 0
  assert planner.termination.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert planner.termination.physical_termination is False
  assert planner.steps[-1].result_kind == 'closure-rejected'
  assert planner.steps[-1].result_status == (
    'entropy_characteristic_continuation_closure_euler_residual_failure'
  )
  assert planner.physical_chain_cell_count == 0
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
####
