from __future__ import annotations

from dataclasses import replace
from math import atan2, tan

import pytest

from exhaust_plume.models.moc import (
  CharacteristicFamily,
  CharacteristicState,
  MocEulerAmbientAttachmentPatchStatus as ModelAttachmentPatchStatus,
  MocEulerAmbientAttachmentReflectionStatus,
  MocEulerAmbientBoundaryMarchStatus,
  MocEulerAmbientAttachmentWedgeStatus,
  MocChainBoundarySample,
  MocChainTerminationReason,
  MocEulerShockBoundaryStatus,
  MocEulerAmbientFirstWedgeRemeshStatus,
  MocEulerAmbientFirstWedgeCharacteristicStatus,
  MocEulerAmbientFirstWedgeCharacteristicFieldStatus,
  MocEulerAmbientFirstWedgeEntropyCarryStatus,
  MocEulerAmbientFirstWedgeEntropyCarryRefinementStatus,
  MocEulerAmbientPhysicalFieldStatus,
  MocEulerTwoSidedInterfaceLawRequest,
  MocPhysicalFieldEulerBoundaryPressureTarget,
  MocReflectedDomainGlobalTwoSidedMovingInterfaceRequest,
  assemble_euler_ambient_physical_field,
  assemble_euler_ambient_attachment_patch,
  continue_euler_ambient_attachment_reflection,
  fit_euler_consistent_shock_boundary,
  fit_euler_consistent_shock_boundary_from_geometry,
  march_euler_ambient_boundary,
  plan_euler_ambient_first_wedge_remesh_mock,
  plan_euler_ambient_first_wedge_characteristic_remesh,
  plan_euler_ambient_first_wedge_characteristic_field,
  plan_euler_ambient_first_wedge_entropy_carry,
  plan_euler_ambient_first_wedge_entropy_carry_refinement,
  refine_euler_ambient_first_wedge_entropy_carry,
  remesh_euler_ambient_first_wedge,
  remesh_euler_ambient_first_wedge_characteristic_field,
  solve_euler_ambient_first_wedge_characteristic_remesh,
  solve_euler_ambient_first_wedge_entropy_carry,
  solve_euler_ambient_attachment_wedge,
  solve_reflected_domain_global_euler_shock_boundary,
  solve_reflected_domain_global_physical_closure,
  solve_reflected_domain_global_two_sided_moving_interface,
  build_solver_owned_euler_two_sided_interface_response,
  solve_attached_compression_to_turn,
  validate_moc_mesh,
)
from exhaust_plume.validation import (
  MocEulerAmbientAttachmentLatticeAuditStatus,
  MocEulerAmbientAttachmentPatchStatus,
  MocEulerAmbientFirstWedgeRemeshRefinementCase,
  MocEulerAmbientFirstWedgeRemeshRefinementMeasurementStatus,
  MocEulerAmbientPhysicalFieldAuditStatus,
  MocEulerAmbientPhysicalFieldRefinementCase,
  MocEulerAmbientPhysicalFieldRefinementStatus,
  MocEulerAmbientFirstWedgeCharacteristicAuditStatus,
  MocEulerAmbientFirstWedgeTerminalCharacteristicAuditStatus,
  MocEulerAmbientFirstWedgeCharacteristicFieldAuditStatus,
  measure_moc_euler_ambient_first_wedge_remesh,
  measure_moc_euler_ambient_first_wedge_characteristic_audit,
  measure_moc_euler_ambient_first_wedge_terminal_characteristic_audit,
  measure_moc_euler_ambient_first_wedge_characteristic_field_audit,
  measure_moc_euler_ambient_first_wedge_entropy_carry,
  MocEulerAmbientFirstWedgeEntropyCarryRefinementCase,
  MocEulerAmbientFirstWedgeEntropyCarryRefinementMeasurementStatus,
  measure_moc_euler_ambient_first_wedge_entropy_carry_refinement,
  measure_moc_euler_ambient_first_wedge_entropy_carry_refinement_ladder,
  measure_moc_euler_ambient_first_wedge_remesh_refinement,
  measure_moc_euler_ambient_attachment_lattice,
  build_moc_euler_ambient_attachment_patch,
  measure_moc_physical_field_euler_audit,
  measure_moc_euler_ambient_physical_field,
  measure_moc_euler_ambient_physical_field_refinement,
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


def _uniform_exact_shock(sample_count: int, *, upstream_mach: float = 2.0):
  turn_rad = 0.2
  compression = solve_attached_compression_to_turn(
    upstream_mach=upstream_mach,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=turn_rad,
  )
  assert compression.beta_rad is not None
  shock_angle = turn_rad - compression.beta_rad
  points = tuple(
    (
      0.5 + index * (-0.1 / (sample_count - 1) / tan(shock_angle)),
      0.5 - index * (0.1 / (sample_count - 1)),
    )
    for index in range(sample_count)
  )
  return fit_euler_consistent_shock_boundary(
    tuple(
      CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=turn_rad,
        mach=upstream_mach,
        gamma=1.4,
      )
      for point in points
    ),
    (100000.0,) * sample_count,
    points,
    (0.0,) * sample_count,
  )
####


def _refined_shaped_exact_shock(sample_count: int):
  """Build a resolution family with a stable terminal shock tangent."""

  base_turns = (
    0.005,
    0.14,
    0.20,
    0.22,
    0.22,
    0.20,
    0.18,
    0.17,
    0.081637491676426,
  )
  terminal_tangent = -0.5118558424318239
  points = [
    (
      0.5 + 4.93 * distance - 3.36 * distance * distance,
      0.5 - distance,
    )
    for distance in (
      index * 0.5 / (sample_count - 1)
      for index in range(sample_count)
    )
  ]
  if sample_count != 9:
    step = 0.5 / (sample_count - 1)
    points[-1] = (
      points[-2][0] - step / tan(terminal_tangent),
      points[-1][1],
    )
  ####
  turns = []
  for index in range(sample_count):
    position = (index / (sample_count - 1)) ** 0.2 * 8.0
    lower = min(int(position), 7)
    fraction = position - lower
    turns.append(
      base_turns[lower] * (1.0 - fraction)
      + base_turns[lower + 1] * fraction
    )
  ####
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
    tuple(points),
    tuple(
      state.theta_rad - turn
      for state, turn in zip(upstream_states, turns, strict=True)
    ),
  )
####


def test_geometry_conditioned_euler_shock_reconciliation_closes_local_curve() -> None:
  shock = _shaped_exact_shock()

  result = fit_euler_consistent_shock_boundary_from_geometry(
    shock.upstream_states,
    shock.upstream_static_pressure_Pa,
    shock.shock_points_m,
  )

  assert result.status is MocEulerShockBoundaryStatus.CONVERGED_LOCAL_SHOCK
  assert result.converged
  assert result.local_euler_verified
  assert result.companion_boundary_required
  assert result.maximum_tangent_residual_rad is not None
  assert result.maximum_tangent_residual_rad < 1.0e-8
  assert result.maximum_shock_jump_residual is not None
  assert result.maximum_shock_jump_residual < 1.0e-8
  assert max(
    abs(first - second)
    for first, second in zip(
      result.target_downstream_flow_angles_rad,
      shock.target_downstream_flow_angles_rad,
      strict=True,
    )
  ) < 1.0e-12
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False
####


def test_geometry_conditioned_euler_shock_reconciliation_rejects_characteristic_geometry() -> None:
  result = fit_euler_consistent_shock_boundary_from_geometry(
    (
      CharacteristicState(
        x_m=0.0,
        y_m=0.0,
        theta_rad=0.0,
        mach=2.0,
        gamma=1.4,
      ),
      CharacteristicState(
        x_m=1.0,
        y_m=0.0,
        theta_rad=0.0,
        mach=2.0,
        gamma=1.4,
      ),
    ),
    (100000.0, 100000.0),
    ((0.0, 0.0), (1.0, 0.0)),
  )

  assert result.status is MocEulerShockBoundaryStatus.GEOMETRY_FAILURE
  assert not result.converged
  assert result.chain_promotion_blocked
####


def test_attachment_wedge_rejects_first_crossing_with_entropy_mismatch() -> None:
  shock = _shaped_exact_shock()
  ambient_pressure = shock.downstream_static_pressure_Pa[0]
  march = march_euler_ambient_boundary(shock, ambient_pressure)
  assert march.converged

  wedge = solve_euler_ambient_attachment_wedge(shock, march)

  assert wedge.status is (
    MocEulerAmbientAttachmentWedgeStatus.ENTROPY_LINEAGE_FAILURE
  )
  assert len(wedge.trials) == 2
  first_forward = wedge.trials[-1]
  assert (first_forward.plus_source_index, first_forward.minus_source_index) == (
    1,
    0,
  )
  assert first_forward.forward_intersection
  assert first_forward.relative_total_pressure_residual > 1.0e-3
  assert not first_forward.entropy_compatible
  assert not first_forward.accepted
  assert wedge.physical_closure_verified is False
  assert wedge.production_claim_allowed is False
####


def test_attachment_lattice_keeps_first_entropy_mismatch_fail_closed() -> None:
  shock = _shaped_exact_shock()
  march = march_euler_ambient_boundary(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )

  audit = measure_moc_euler_ambient_attachment_lattice(shock, march)

  assert audit.status is (
    MocEulerAmbientAttachmentLatticeAuditStatus.ENTROPY_LINEAGE_FAILURE
  )
  assert audit.first_failed_pair == (1, 0)
  assert not audit.pair_audits
  assert audit.attachment_wedge is not None
  wedge_failure = audit.attachment_wedge.trials[-1]
  assert wedge_failure.forward_intersection
  assert not wedge_failure.entropy_compatible
  assert wedge_failure.relative_total_pressure_residual == pytest.approx(
    8.206e-3,
    rel=2.0e-4,
  )
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_attachment_patch_preserves_first_entropy_mismatch() -> None:
  shock = _shaped_exact_shock()
  march = march_euler_ambient_boundary(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  audit = measure_moc_euler_ambient_attachment_lattice(shock, march)

  patch = build_moc_euler_ambient_attachment_patch(audit)

  assert patch.status is (
    MocEulerAmbientAttachmentPatchStatus.ENTROPY_LINEAGE_FAILURE
  )
  assert not patch.converged
  assert not patch.nodes
  assert not patch.cells
  assert patch.lattice_audit is audit
  assert patch.physical_closure_verified is False
  assert patch.chain_promotion_blocked
  assert patch.production_claim_allowed is False
####


@pytest.mark.parametrize('sample_count', (6, 9, 13, 17))
def test_exact_euler_attachment_continues_with_source_gaps_and_pressure_lineage(
  sample_count: int,
) -> None:
  shock = _uniform_exact_shock(sample_count)
  ambient_pressure = shock.downstream_static_pressure_Pa[0]
  march = march_euler_ambient_boundary(shock, ambient_pressure)
  patch = assemble_euler_ambient_attachment_patch(shock, march)
  assert patch.status is ModelAttachmentPatchStatus.CONVERGED_OPEN_PATCH
  assert patch.converged

  continuation = continue_euler_ambient_attachment_reflection(patch)

  assert continuation.status is (
    MocEulerAmbientAttachmentReflectionStatus.CONVERGED_OPEN_RESEARCH
  )
  assert continuation.converged
  assert continuation.terminal_trace_validation is not None
  assert continuation.terminal_trace_validation.converged
  terminal_plus_index = sample_count - 1
  terminal_nodes = tuple(
    sorted(
      (
        node
        for node in patch.nodes
        if node.centerline_index == terminal_plus_index
      ),
      key=lambda node: node.boundary_index,
    )
  )
  assert continuation.supported_terminal_minus_source_indices == tuple(
    node.boundary_index for node in terminal_nodes
  )
  assert continuation.missing_terminal_minus_source_indices == tuple(
    sorted(
      minus_index
      for plus_index, minus_index in patch.unsupported_source_pairs
      if plus_index == terminal_plus_index
    )
  )
  assert continuation.terminal_trace_source_pairs == (
    None,
    *((terminal_plus_index, node.boundary_index) for node in terminal_nodes),
  )
  assert continuation.terminal_trace_samples[0].state == shock.downstream_states[-1]
  assert continuation.terminal_trace_samples[0].total_pressure_Pa == (
    shock.downstream_total_pressure_Pa[-1]
  )
  assert tuple(
    sample.total_pressure_Pa
    for sample in continuation.terminal_trace_samples[1:]
  ) == tuple(float(node.total_pressure_Pa) for node in terminal_nodes)
  assert continuation.reflection_patch is not None
  assert continuation.reflection_patch.converged
  assert continuation.alternating_source_band is not None
  assert continuation.alternating_source_band.converged
  assert continuation.alternating_source_band.centerline_total_pressure_Pa == tuple(
    sample.total_pressure_Pa
    for sample in continuation.reflection_patch.outgoing_trace_samples
  )
  assert continuation.physical_closure_verified is False
  assert continuation.chain_promotion_blocked
  assert continuation.production_claim_allowed is False
  report = continuation.as_report()
  assert report['research_only'] is True
  assert report['terminal_trace_samples'][0]['total_pressure_Pa'] == (
    shock.downstream_total_pressure_Pa[-1]
  )
  assert report['missing_terminal_minus_source_indices'] == list(
    continuation.missing_terminal_minus_source_indices
  )
  assert report['physical_closure_verified'] is False
  assert report['chain_promotion_blocked'] is True
  assert report['production_claim_allowed'] is False
####


def test_attachment_reflection_handoff_preserves_first_entropy_rejection() -> None:
  shock = _shaped_exact_shock()
  march = march_euler_ambient_boundary(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  patch = assemble_euler_ambient_attachment_patch(shock, march)

  continuation = continue_euler_ambient_attachment_reflection(patch)

  assert patch.status is ModelAttachmentPatchStatus.ENTROPY_LINEAGE_FAILURE
  assert continuation.status is (
    MocEulerAmbientAttachmentReflectionStatus.ENTROPY_LINEAGE_FAILURE
  )
  assert not continuation.converged
  assert continuation.trace_source_strip is None
  assert continuation.reflection_patch is None
  assert continuation.alternating_source_band is None
  assert continuation.physical_closure_verified is False
  assert continuation.chain_promotion_blocked
  assert continuation.production_claim_allowed is False
####


def test_exact_ambient_physical_field_closes_local_mesh_but_stops_chain() -> None:
  shock = _shaped_exact_shock()
  assert shock.converged
  assert shock.local_euler_verified
  incoming_handoff = tuple(
    MocChainBoundarySample(state=state, total_pressure_Pa=pressure)
    for state, pressure in zip(
      shock.upstream_states[:3],
      shock.upstream_total_pressure_Pa[:3],
      strict=True,
    )
  )

  result = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
    incoming_handoff=incoming_handoff,
  )

  assert result.status is MocEulerAmbientPhysicalFieldStatus.CONVERGED_AMBIENT_CLOSED
  assert result.converged
  assert result.physical_closure_verified
  assert result.state_sampling_available
  assert result.incoming_handoff == incoming_handoff
  assert result.field is not None
  assert result.field.incoming_handoff == incoming_handoff
  assert result.carries_incoming_handoff
  assert len(result.downstream_handoff) > 1
  assert result.entropy_lineage_verified is False
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False
  decision = result.as_chain_termination_decision()
  assert decision.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert decision.physical_termination is False
####


def test_exact_ambient_physical_field_consumes_solver_generated_geometry_target() -> None:
  shock = _shaped_exact_shock()
  baseline = march_euler_ambient_boundary(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  assert baseline.converged
  samples = baseline.boundary_samples
  target = MocPhysicalFieldEulerBoundaryPressureTarget(
    x_stations_m=tuple(sample.point_m[0] for sample in samples),
    static_pressure_Pa=baseline.ambient_boundary.static_pressure_Pa,
    boundary_points_m=tuple(sample.point_m for sample in samples),
    tangent_rad=tuple(sample.state.theta_rad for sample in samples),
    source_id='test-solver-generated-ambient-geometry-target',
  )

  conditioned = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
    ambient_pressure_target=target,
    consume_ambient_pressure_target_geometry=True,
    ambient_pressure_target_geometry_tolerance_rad=5.0e-3,
    ambient_pressure_target_geometry_position_tolerance_m=5.0e-3,
  )

  assert conditioned.status is (
    MocEulerAmbientPhysicalFieldStatus.CONVERGED_AMBIENT_CLOSED
  )
  assert conditioned.converged
  assert conditioned.ambient_march is not None
  assert conditioned.field is not None
  assert conditioned.ambient_march.ambient_pressure_target_consumed
  assert conditioned.ambient_march.ambient_pressure_target_geometry_consumed
  assert conditioned.physical_closure_verified
  assert all(conditioned.field.physical_closure_gates.values())
  assert conditioned.chain_promotion_blocked
  assert conditioned.production_claim_allowed is False
####


def test_ambient_profile_coverage_failure_retains_aligned_typed_channels() -> None:
  shock = _shaped_exact_shock()
  first_state = shock.downstream_states[0]
  first_pressure = shock.downstream_total_pressure_Pa[0] / (
    1.0 + 0.5 * (first_state.gamma - 1.0) * first_state.mach**2
  ) ** (first_state.gamma / (first_state.gamma - 1.0))
  target = MocPhysicalFieldEulerBoundaryPressureTarget(
    x_stations_m=(
      shock.shock_points_m[0][0],
      shock.shock_points_m[-1][0] + 0.01,
    ),
    static_pressure_Pa=(first_pressure, first_pressure),
    source_id='test-partial-ambient-profile',
  )

  result = march_euler_ambient_boundary(
    shock,
    first_pressure,
    ambient_pressure_target=target,
    maximum_iterations=8,
  )

  assert result.status is MocEulerAmbientBoundaryMarchStatus.BOUNDARY_FAILURE
  assert 'does not cover the solver-produced boundary station' in result.message
  assert len(result.boundary_samples) == len(result.point_results)
  assert len(result.boundary_samples) == len(result.incoming_k_plus_residuals)
####


def test_exact_ambient_physical_field_rejects_short_incoming_handoff() -> None:
  shock = _shaped_exact_shock()
  result = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
    incoming_handoff=(
      MocChainBoundarySample(
        state=shock.upstream_states[0],
        total_pressure_Pa=shock.upstream_total_pressure_Pa[0],
      ),
    ),
  )

  assert result.status is MocEulerAmbientPhysicalFieldStatus.INVALID_INPUT
  assert not result.converged
  assert not result.carries_incoming_handoff
####


def test_exact_ambient_physical_field_audit_exposes_cell_gate() -> None:
  shock = _shaped_exact_shock()
  result = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )

  audit = measure_moc_euler_ambient_physical_field(result)

  assert audit.status is MocEulerAmbientPhysicalFieldAuditStatus.CELL_RESIDUAL_FAILURE
  assert not audit.converged
  assert audit.shock_jump_verified
  assert not audit.cell_euler_residuals_verified
  assert audit.characteristic_net_verified
  assert audit.as_report()['checks']['characteristic_net_verified'] is True
  assert audit.physical_field_verified
  assert audit.physical_closure_verified
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
  assert audit.maximum_shock_jump_mass_residual is not None
  assert audit.maximum_shock_jump_mass_residual < 1.0e-10
  assert audit.maximum_cell_euler_residual is not None
  assert audit.maximum_cell_euler_residual > 1.0e-2

  assert result.field is not None
  detailed_audit = measure_moc_physical_field_euler_audit(result.field)
  assert len(detailed_audit.cell_euler_equation_residuals) == detailed_audit.cell_count
  assert all(
    max(equation_residuals) == cell_residual
    for equation_residuals, cell_residual in zip(
      detailed_audit.cell_euler_equation_residuals,
      detailed_audit.cell_euler_residuals,
      strict=True,
    )
  )
  detailed_report = detailed_audit.as_report()
  assert detailed_report['cell_euler_equation_order'] == [
    'mass',
    'momentum_x',
    'momentum_y',
    'energy',
  ]
  assert len(detailed_report['cell_euler_equation_residuals']) == detailed_audit.cell_count

  misplaced_node = replace(
    result.field.nodes[0],
    boundary_index=len(result.field.ambient_boundary.points_m),
  )
  tampered_field = replace(
    result.field,
    nodes=(misplaced_node, *result.field.nodes[1:]),
  )
  tampered_result = replace(result, field=tampered_field)
  tampered_audit = measure_moc_euler_ambient_physical_field(tampered_result)

  assert tampered_audit.status is (
    MocEulerAmbientPhysicalFieldAuditStatus.CHARACTERISTIC_FAILURE
  )
  assert tampered_audit.shock_jump_verified
  assert not tampered_audit.characteristic_net_verified
  assert tampered_audit.chain_promotion_blocked
  assert tampered_audit.production_claim_allowed is False
####


def test_exact_ambient_physical_field_refinement_requires_first_wedge_remesh() -> None:
  cases = tuple(
    MocEulerAmbientPhysicalFieldRefinementCase(
      resolution=resolution,
      result=(
        assemble_euler_ambient_physical_field(
          shock := _refined_shaped_exact_shock(resolution),
          shock.downstream_static_pressure_Pa[0],
        )
      ),
    )
    for resolution in (9, 17, 33)
  )

  measurement = measure_moc_euler_ambient_physical_field_refinement(
    cases,
    expected_resolutions=(9, 17, 33),
  )

  assert (
    measurement.status
    is MocEulerAmbientPhysicalFieldRefinementStatus.FIRST_WEDGE_REFINEMENT_FAILURE
  )
  assert measurement.resolution_order_verified
  assert measurement.candidate_fields_verified
  assert measurement.shock_jumps_verified
  assert measurement.first_wedge_cell_counts == (1, 1, 1)
  assert not measurement.first_wedge_subdivision_verified
  assert not measurement.refinement_convergence_verified
  assert measurement.chain_promotion_blocked
  assert measurement.production_claim_allowed is False
####


def test_first_wedge_remesh_is_bounded_but_not_a_physical_chain_cell() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )

  remesh = remesh_euler_ambient_first_wedge(
    physical_field,
    subdivision_level=1,
  )
  assert remesh.status is (
    MocEulerAmbientFirstWedgeRemeshStatus.CONVERGED_DIAGNOSTIC_SUBDIVISION
  )
  assert remesh.converged
  assert remesh.cell_count == 4
  assert remesh.state_sample_count == 6
  assert remesh.topology.connected
  assert remesh.topology.forms_closed_zone
  assert remesh.topology.nonmanifold_edge_count == 0
  assert remesh.state_projection_verified
  assert remesh.pressure_lineage_carried
  assert remesh.physical_closure_verified is False
  assert remesh.chain_promotion_blocked
  assert remesh.production_claim_allowed is False
  decision = remesh.as_chain_termination_decision()
  assert decision.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert decision.physical_termination is False
  assert decision.diagnostics['required_next_gate'] == (
    'solver-owned-terminal-wedge-characteristic-remesh-with-'
    'conservative-euler-cell-closure'
  )

  audit = measure_moc_euler_ambient_first_wedge_remesh(remesh)
  assert audit.status.value == (
    'euler_ambient_first_wedge_remesh_cell_residual_failure'
  )
  assert audit.topology_verified
  assert audit.state_projection_verified
  assert audit.pressure_lineage_carried
  assert audit.cell_euler_residuals_finite
  assert not audit.cell_euler_residuals_verified
  assert audit.maximum_cell_euler_residual is not None
  assert audit.maximum_cell_euler_residual > 1.0e-2
####


def test_first_wedge_remesh_refinement_reduces_residual_without_promotion() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  cases = tuple(
    MocEulerAmbientFirstWedgeRemeshRefinementCase(
      subdivision_level=level,
      result=remesh_euler_ambient_first_wedge(
        physical_field,
        subdivision_level=level,
      ),
    )
    for level in (1, 2, 3)
  )

  measurement = measure_moc_euler_ambient_first_wedge_remesh_refinement(
    cases,
    expected_subdivision_levels=(1, 2, 3),
  )

  assert measurement.status is (
    MocEulerAmbientFirstWedgeRemeshRefinementMeasurementStatus
    .CELL_RESIDUAL_FAILURE
  )
  assert measurement.subdivision_levels == (1, 2, 3)
  assert measurement.subdivision_side_counts == (2, 4, 8)
  assert measurement.cell_counts == (4, 16, 64)
  assert measurement.state_sample_counts == (6, 15, 45)
  assert measurement.topology_verified
  assert measurement.state_projection_verified
  assert measurement.pressure_lineage_verified
  assert measurement.cell_residuals_finite
  assert not measurement.cell_residuals_verified
  assert measurement.subdivision_growth_verified
  assert measurement.residual_nonincreasing_verified
  assert not measurement.refinement_convergence_verified
  assert measurement.physical_closure_verified is False
  assert measurement.chain_promotion_blocked
  assert measurement.production_claim_allowed is False
  assert all(
    right < left
    for left, right in zip(
      measurement.maximum_cell_euler_residuals,
      measurement.maximum_cell_euler_residuals[1:],
    )
  )
####


@pytest.mark.parametrize('sample_count', (9, 17, 33))
def test_signed_source_profile_closes_global_field_but_blocks_promotion(
  sample_count: int,
) -> None:
  shock = _uniform_exact_shock(sample_count)
  ambient_pressure = shock.downstream_static_pressure_Pa[0]
  patch = assemble_euler_ambient_attachment_patch(
    shock,
    march_euler_ambient_boundary(shock, ambient_pressure),
  )
  continuation = continue_euler_ambient_attachment_reflection(patch)
  assert continuation.alternating_source_band is not None

  result = solve_reflected_domain_global_physical_closure(
    continuation.alternating_source_band,
    outer_source_indices=(0,),
    target_centerline_indices=(1,),
    compression_amplitude_lower_rad=0.0002,
    compression_amplitude_upper_rad=0.001,
    compression_envelope_skews=(0.0,),
    compression_turn_sign=-1,
    sample_count=sample_count,
    shock_angle_tolerance_rad=0.02,
  )

  assert result.status.value == 'converged_global_reflected_physical_closure'
  assert result.converged
  assert result.physical_closure_verified
  assert result.source_frontier_verified
  assert result.incoming_handoff_verified
  assert result.variable_entropy_transport_verified
  assert result.maximum_entropy_lineage_residual == pytest.approx(0.0, abs=1.0e-12)
  assert result.cell_euler_residuals_verified
  assert result.streamline_total_pressure_transport_verified
  assert result.global_euler is not None
  assert result.global_euler.status.value == 'converged_global_euler_shock_field'
  assert result.global_audit is not None and result.global_audit.converged
  assert result.field_audit is not None and result.field_audit.converged
  assert result.field_audit.local_consistency_verified
  assert result.field_audit.maximum_cell_euler_residual is not None
  assert result.field_audit.maximum_cell_euler_residual < 1.0e-7
  assert result.global_euler.physical_field is not None
  assert result.global_euler.physical_field.field is not None
  assert result.global_euler.physical_field.field.cells
  assert result.canonical_free_boundary_verified is False
  assert result.canonical_euler_verified is False
  assert result.refinement_verified is False
  assert result.external_validation_verified is False
  assert result.downstream_boundary_closure_verified is False
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False

  assert result.global_remesh is not None
  assert result.global_remesh.compression_turn_sign == -1
  assert result.global_remesh.as_report()['compression_turn_sign'] == -1
  assert result.global_remesh.status.value == 'global_reflected_shock_no_endpoint_closure'
  assert not result.global_remesh.converged
  attempt = result.global_remesh.attempts[0].first_cell_result
  assert attempt.compression_turn_sign == -1
  assert attempt.as_report()['compression_turn_sign'] == -1
  assert attempt.status.value == 'solver_owned_first_cell_boundary_bracket_failure'
  assert attempt.closure_residual_m is not None
  assert abs(attempt.closure_residual_m) > 1.0e-6
  assert len(attempt.trials) == 2
  assert all(
    trial.residual_m is not None and trial.residual_m < 0.0
    for trial in attempt.trials
  )
  for trial in attempt.trials:
    physical_field = trial.physical_field
    assert physical_field is not None
    assert physical_field.compression_turn_sign == -1
    assert physical_field.as_report()['compression_turn_sign'] == -1
    assert physical_field.status.value == (
      'converged_alternating_source_ambient_closed_physical_field'
    )
    assert physical_field.field_result is not None
    assert physical_field.field_result.converged
    assert physical_field.production_claim_allowed is False
  ####
  assert attempt.chain_promotion_blocked
  assert result.production_claim_allowed is False
####


@pytest.mark.parametrize('upstream_mach', (1.9, 2.1))
def test_weak_front_balance_retains_incident_frontier_and_improves_cell_flux(
  upstream_mach: float,
) -> None:
  shock = _uniform_exact_shock(9, upstream_mach=upstream_mach)
  patch = assemble_euler_ambient_attachment_patch(
    shock, march_euler_ambient_boundary(shock, shock.downstream_static_pressure_Pa[0]),
  )
  source = continue_euler_ambient_attachment_reflection(patch).alternating_source_band
  assert source is not None
  result = solve_reflected_domain_global_physical_closure(
    source,
    outer_source_indices=(0,),
    target_centerline_indices=(1,),
    compression_amplitude_lower_rad=0.0002,
    compression_amplitude_upper_rad=0.001,
    compression_envelope_skews=(0.0,),
    compression_turn_sign=-1,
    sample_count=9,
    shock_angle_tolerance_rad=0.02,
  )
  assert result.converged and result.global_remesh is not None
  assert result.global_audit.converged and result.streamline_total_pressure_transport_verified
  assert result.global_audit.upstream_sampling_verified
  trial = result.global_euler
  assert trial is not None and trial.candidate_geometry_consumed
  original = solve_reflected_domain_global_euler_shock_boundary(result.global_remesh)
  assert original.converged and original.physical_field is not None
  assert original.initial_shock_points_m == trial.initial_shock_points_m
  assert original.source_frontier_state == trial.source_frontier_state
  for i in (0, 1, -2, -1):
    assert trial.candidate_shock_points_m[i] == original.remeshed_shock_points_m[i]
  ####
  baseline = measure_moc_euler_ambient_physical_field(original.physical_field)
  assert result.field_audit.maximum_cell_euler_residual < baseline.maximum_cell_euler_residual
  assert result.field_audit.maximum_cell_euler_residual < 1.0e-7
  curve = trial.shock_boundary
  assert curve is not None and curve.local_euler_verified
  assert all(
    0.0 < downstream < upstream
    for upstream, downstream in zip(
      curve.upstream_total_pressure_Pa[1:-1],
      curve.downstream_total_pressure_Pa[1:-1],
      strict=True,
    )
  )
  assert result.chain_promotion_blocked and not result.production_claim_allowed
####


@pytest.mark.parametrize('sample_count', (9, 17, 33))
def test_trace_referenced_front_stops_at_retained_centerline_support(
  sample_count: int,
) -> None:
  shock = _uniform_exact_shock(sample_count)
  ambient_pressure = shock.downstream_static_pressure_Pa[0]
  patch = assemble_euler_ambient_attachment_patch(
    shock,
    march_euler_ambient_boundary(shock, ambient_pressure),
  )
  continuation = continue_euler_ambient_attachment_reflection(patch)
  assert continuation.alternating_source_band is not None

  result = solve_reflected_domain_global_physical_closure(
    continuation.alternating_source_band,
    outer_source_indices=(0,),
    target_centerline_indices=(0,),
    compression_amplitude_lower_rad=0.0002,
    compression_amplitude_upper_rad=0.001,
    compression_envelope_skews=(0.0,),
    compression_turn_sign=-1,
    use_trace_referenced_profile=True,
    sample_count=sample_count,
    shock_angle_tolerance_rad=0.02,
  )

  assert result.status.value == 'global_physical_closure_euler_failure'
  assert result.global_euler is not None
  assert result.global_euler.status.value == 'global_euler_source_frontier_failure'
  assert 'outside the retained centerline source edge' in result.global_euler.message
  assert result.global_euler.physical_field is None
  assert result.field_audit is None
  assert result.physical_closure_verified is False
  assert result.refinement_verified is False
  assert result.external_validation_verified is False
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False
####


def test_global_two_sided_path_preserves_trace_tolerance_and_typed_failure() -> None:
  shock = _uniform_exact_shock(9)
  ambient_pressure = shock.downstream_static_pressure_Pa[0]
  patch = assemble_euler_ambient_attachment_patch(
    shock,
    march_euler_ambient_boundary(shock, ambient_pressure),
  )
  continuation = continue_euler_ambient_attachment_reflection(patch)
  assert continuation.alternating_source_band is not None

  closure = solve_reflected_domain_global_physical_closure(
    continuation.alternating_source_band,
    outer_source_indices=(0,),
    target_centerline_indices=(1,),
    compression_amplitude_lower_rad=0.0002,
    compression_amplitude_upper_rad=0.001,
    compression_envelope_skews=(0.0,),
    compression_turn_sign=-1,
    sample_count=9,
    shock_angle_tolerance_rad=0.02,
  )
  assert closure.global_euler is not None
  assert closure.global_euler.physical_field is not None
  physical_field = closure.global_euler.physical_field.field
  assert physical_field is not None

  strip = physical_field.as_open_shock_ambient_strip(
    trace_position_tolerance_m=1.0e-3,
    trace_forward_tolerance_m=1.0e-8,
  )

  assert strip.terminal_trace_forward_tolerance_m == pytest.approx(1.0e-8)
  assert strip.terminal_trace_validation.converged
  report = strip.as_report()
  assert report['terminal_trace_forward_tolerance_m'] == pytest.approx(1.0e-8)
  assert report['terminal_trace_validation']['converged'] is True
  assert closure.chain_promotion_blocked
  assert closure.production_claim_allowed is False

  response = solve_reflected_domain_global_two_sided_moving_interface(
    MocReflectedDomainGlobalTwoSidedMovingInterfaceRequest(
      closure=closure,
      reference_total_temperature_K=1500.0,
      maximum_field_iterations=3,
      maximum_interface_iterations=1,
      consume_global_physical_field_for_downstream_probes=True,
      source_trace_forward_tolerance_m=1.0e-8,
    )
  )
  assert response.status.value == 'global-two-sided-moving-interface-failure'
  assert 'shock density jump is too small at sample 0' not in response.message
  assert 'fixed shock trace cannot close the moving-interface gate' in response.message
  assert 'interface-law probe channels must have equal lengths' not in response.message
  assert response.moving_result is not None
  assert response.moving_result.initial_field_iteration is not None
  assert response.moving_result.initial_field_iteration.field_iteration_verified
  assert len(response.moving_result.records) == 1
  record = response.moving_result.records[0]
  assert record.response is not None
  assert record.response.normal_displacements_m[0] == pytest.approx(0.0)
  assert record.response.normal_displacements_m[-1] == pytest.approx(0.0)
  assert closure.source_band is not None
  assert closure.global_euler is not None
  assert closure.global_euler.physical_field is not None
  law = build_solver_owned_euler_two_sided_interface_response(
    record.field_iteration,
    MocEulerTwoSidedInterfaceLawRequest(
      source_band=closure.source_band,
      reference_total_temperature_K=1500.0,
      downstream_physical_field=closure.global_euler.physical_field,
      downstream_physical_field_source='global-closure-physical-field-v1',
    ),
  )
  assert law.response is not None
  assert law.response.prior_shock_boundary is not None
  front_points = law.response.prior_shock_boundary.shock_points_m
  assert law.probe_points_m[0] == front_points[0]
  assert law.probe_points_m[1] == front_points[1]
  assert law.probe_points_m[2] != front_points[2]
  assert law.probe_points_m[-2] == front_points[-2]
  assert law.probe_points_m[-1] == front_points[-1]
  law_report = law.as_report()
  assert law_report['request']['downstream_probe_mode'] == (
    'interior-cell-diagnostic'
  )
  assert law_report['request']['anchored_endpoint_probe_mode'] == (
    'post-shock-boundary-trace'
  )
  assert response.chain_promotion_blocked
  assert response.production_claim_allowed is False
####


def test_first_wedge_characteristic_audit_keeps_entropy_gate_explicit() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  remesh = remesh_euler_ambient_first_wedge(
    physical_field,
    subdivision_level=1,
  )

  audit = measure_moc_euler_ambient_first_wedge_characteristic_audit(remesh)

  assert audit.status is (
    MocEulerAmbientFirstWedgeCharacteristicAuditStatus.GEOMETRY_FAILURE
  )
  assert audit.characteristic_edges
  assert audit.characteristic_edges_finite
  assert not audit.edge_alignment_verified
  assert not audit.characteristic_compatibility_verified
  assert audit.maximum_compatibility_residual is not None
  assert audit.maximum_compatibility_residual > 1.0e-8
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_solver_owned_terminal_wedge_reconstructs_cminus_reflection() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )

  result = solve_euler_ambient_first_wedge_characteristic_remesh(
    physical_field,
  )

  assert result.status is (
    MocEulerAmbientFirstWedgeCharacteristicStatus.ENTROPY_FAILURE
  )
  assert not result.converged
  assert result.characteristic_geometry_verified
  assert not result.variable_entropy_compatibility_verified
  assert not result.cell_euler_residual_verified
  assert len(result.vertices_xr_m) == 3
  assert len(result.states) == 3
  assert result.topology.connected
  assert result.topology.forms_closed_zone
  assert result.topology.nonmanifold_edge_count == 0
  assert len(result.characteristic_edges) == 2
  assert tuple(edge.family for edge in result.characteristic_edges) == (
    CharacteristicFamily.PLUS,
    CharacteristicFamily.MINUS,
  )
  assert result.maximum_edge_alignment_residual is not None
  assert result.maximum_edge_alignment_residual < 1.0e-3
  assert result.minimum_forward_margin_m is not None
  assert result.minimum_forward_margin_m > 0.0
  assert result.maximum_k_residual is not None
  assert result.maximum_k_residual < 1.0e-8
  assert result.maximum_entropy_compatibility_residual is not None
  assert result.maximum_entropy_compatibility_residual > 1.0e-8
  assert result.cell_euler_residual is not None
  assert result.cell_euler_residual > 1.0e-2
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False
  assert result.as_chain_termination_decision().reason is (
    MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  )
####


def test_terminal_wedge_audit_recomputes_solver_gates_independently() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  candidate = solve_euler_ambient_first_wedge_characteristic_remesh(
    physical_field,
  )

  audit = measure_moc_euler_ambient_first_wedge_terminal_characteristic_audit(
    candidate,
  )

  assert audit.status is (
    MocEulerAmbientFirstWedgeTerminalCharacteristicAuditStatus.ENTROPY_FAILURE
  )
  assert audit.solver_status_consistent
  assert audit.topology_verified
  assert audit.state_samples_finite
  assert audit.pressure_lineage_verified
  assert audit.characteristic_geometry_verified
  assert not audit.variable_entropy_compatibility_verified
  assert audit.cell_euler_residual_finite
  assert not audit.cell_euler_residual_verified
  assert len(audit.characteristic_edges) == 2
  assert audit.maximum_edge_alignment_residual is not None
  assert audit.maximum_edge_alignment_residual < 1.0e-3
  assert audit.maximum_entropy_compatibility_residual is not None
  assert audit.maximum_entropy_compatibility_residual > 1.0e-8
  assert audit.cell_euler_residual is not None
  assert audit.cell_euler_residual > 1.0e-2
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
  assert audit.as_report()['operator_id'] == (
    'op.moc.euler-ambient-first-wedge-terminal-characteristic-audit'
  )

  tampered_candidate = replace(
    candidate,
    status=MocEulerAmbientFirstWedgeCharacteristicStatus.CONVERGED_CHARACTERISTIC_WEDGE,
    topology=validate_moc_mesh(()),
    maximum_entropy_compatibility_residual=0.0,
    cell_euler_residual=0.0,
    characteristic_geometry_verified=False,
    variable_entropy_compatibility_verified=True,
    cell_euler_residual_verified=True,
  )
  tampered_audit = (
    measure_moc_euler_ambient_first_wedge_terminal_characteristic_audit(
      tampered_candidate,
    )
  )
  assert tampered_audit.status is (
    MocEulerAmbientFirstWedgeTerminalCharacteristicAuditStatus.ENTROPY_FAILURE
  )
  assert tampered_audit.topology_verified
  assert tampered_audit.characteristic_geometry_verified
  assert not tampered_audit.variable_entropy_compatibility_verified
  assert tampered_audit.cell_euler_residual is not None
  assert tampered_audit.cell_euler_residual > 1.0e-2
  assert not tampered_audit.solver_status_consistent
####


def test_terminal_wedge_planner_records_candidate_without_chain_promotion() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )

  planner = plan_euler_ambient_first_wedge_characteristic_remesh(
    physical_field,
  )

  assert planner.attempted
  assert planner.resolved
  assert planner.candidate is not None
  assert planner.step is not None
  assert planner.step.result_kind == 'solver-owned-terminal-wedge-candidate'
  assert planner.step.result_status == (
    'euler_ambient_first_wedge_entropy_failure'
  )
  assert planner.step.result_characteristic_edge_count == 2
  assert planner.step.result_topology_verified
  assert planner.step.result_characteristic_geometry_verified
  assert not planner.step.result_variable_entropy_compatibility_verified
  assert not planner.step.result_cell_euler_residual_verified
  assert planner.physical_chain_cell_count == 0
  assert planner.termination.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert planner.as_report()['diagnostics']['candidate_consumed_as_chain_cell'] is False
  assert planner.as_report()['planning_only'] is True
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
####


def test_terminal_characteristic_field_retile_preserves_source_and_blocks_chain() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  original_cells = physical_field.field.cells
  original_centerline = physical_field.field.centerline_boundary_points_m

  result = remesh_euler_ambient_first_wedge_characteristic_field(
    physical_field,
  )

  assert result.status is (
    MocEulerAmbientFirstWedgeCharacteristicFieldStatus.ENTROPY_FAILURE
  )
  assert result.retiled_field is not None
  assert result.replaced_cell_indices == (16, 17)
  assert result.replaced_centerline_index == 1
  assert result.retiled_field.status.value == 'invariant_failure'
  assert result.retiled_field_topology_verified
  assert result.boundary_paths_verified
  assert result.terminal_geometry_verified
  assert not result.variable_entropy_compatibility_verified
  assert not result.cell_euler_residual_verified
  assert all(
    actual == pytest.approx(expected, rel=0.0, abs=1.0e-12)
    for actual, expected in zip(
      result.retiled_field.cells[16].vertices_xr_m,
      (
        (2.125, 0.0),
        (2.2331132751544187, 0.07673569462883911),
        (2.4636587590024055, 0.0),
      ),
      strict=True,
    )
  )
  assert result.retiled_field.cells[17].vertices_xr_m[-1] == pytest.approx((
    2.4636587590024055,
    0.0,
  ), rel=0.0, abs=1.0e-12)
  assert result.retiled_field.centerline_boundary_points_m[1] == pytest.approx((
    2.4636587590024055,
    0.0,
  ), rel=0.0, abs=1.0e-12)
  assert physical_field.field.cells == original_cells
  assert physical_field.field.centerline_boundary_points_m == original_centerline
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False
  assert result.physical_chain_cell_count == 0
  assert result.as_chain_termination_decision().reason is (
    MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  )
####


def test_terminal_characteristic_field_audit_recomputes_raw_retile_and_barrier() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  result = remesh_euler_ambient_first_wedge_characteristic_field(
    physical_field,
  )

  audit = measure_moc_euler_ambient_first_wedge_characteristic_field_audit(
    result,
  )

  assert audit.status is (
    MocEulerAmbientFirstWedgeCharacteristicFieldAuditStatus.ENTROPY_FAILURE
  )
  assert audit.topology_verified
  assert audit.boundary_paths_verified
  assert audit.state_samples_finite
  assert audit.cell_euler_residuals_finite
  assert not audit.cell_euler_residuals_verified
  assert audit.retiled_field_status_barrier_verified
  assert audit.solver_status_consistent
  assert audit.cell_count == 53
  assert audit.sampled_cell_count == 53
  assert audit.maximum_cell_euler_residual is not None
  assert audit.maximum_cell_euler_residual > 1.0e-2
  assert audit.replaced_cell_euler_residuals == (
    result.terminal_wedge.cell_euler_residual,
    audit.maximum_replaced_cell_euler_residual,
  )
  assert audit.terminal_characteristic_audit_status == (
    'euler_ambient_first_wedge_terminal_entropy_failure'
  )
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
  assert audit.as_report()['operator_id'] == (
    'op.moc.euler-ambient-first-wedge-characteristic-field-audit'
  )

  assert result.retiled_field is not None
  tampered = replace(
    result,
    retiled_field=replace(
      result.retiled_field,
      topology=validate_moc_mesh(()),
    ),
  )
  tampered_audit = measure_moc_euler_ambient_first_wedge_characteristic_field_audit(
    tampered,
  )
  assert tampered_audit.topology_verified
  assert tampered_audit.solver_status_consistent
  assert tampered_audit.status is audit.status
####


def test_terminal_characteristic_field_planner_records_retile_without_chain() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )

  planner = plan_euler_ambient_first_wedge_characteristic_field(
    physical_field,
  )

  assert planner.attempted
  assert planner.resolved
  assert planner.field_retile is not None
  assert planner.step is not None
  assert planner.step.result_kind == (
    'solver-owned-terminal-characteristic-field-retile'
  )
  assert planner.step.result_replaced_cell_count == 2
  assert planner.step.result_topology_verified
  assert planner.step.result_boundary_paths_verified
  assert planner.step.result_terminal_geometry_verified
  assert not planner.step.result_variable_entropy_compatibility_verified
  assert not planner.step.result_cell_euler_residual_verified
  assert planner.step.result_retiled_field_status == 'invariant_failure'
  assert planner.physical_chain_cell_count == 0
  assert planner.termination.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert planner.as_report()['diagnostics']['retile_consumed_as_chain_cell'] is False
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
####


def test_entropy_carry_solver_closes_source_equations_and_preserves_axis_lineage() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  candidate = solve_euler_ambient_first_wedge_characteristic_remesh(
    physical_field,
  )
  original_vertices = candidate.vertices_xr_m
  original_pressures = candidate.total_pressure_Pa

  result = solve_euler_ambient_first_wedge_entropy_carry(candidate)

  assert result.status is MocEulerAmbientFirstWedgeEntropyCarryStatus.EULER_RESIDUAL_FAILURE
  assert result.incoming_characteristic_geometry_verified
  assert result.pressure_lineage_verified
  assert result.characteristic_geometry_verified
  assert result.variable_entropy_compatibility_verified
  assert result.axis_streamline_entropy_verified
  assert result.cell_euler_residual_finite
  assert not result.cell_euler_residual_verified
  assert result.maximum_entropy_compatibility_residual is not None
  assert result.maximum_entropy_compatibility_residual < 1.0e-8
  assert result.cell_euler_residual is not None
  assert result.cell_euler_residual > 1.0e-2
  assert result.total_pressure_Pa[0] == result.total_pressure_Pa[2]
  assert result.total_pressure_Pa[2] != original_pressures[2]
  assert candidate.vertices_xr_m == original_vertices
  assert candidate.total_pressure_Pa == original_pressures
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False
  assert result.as_chain_termination_decision().reason is (
    MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  )
####


def test_entropy_carry_audit_recomputes_raw_gates_and_planner_stops() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  candidate = solve_euler_ambient_first_wedge_characteristic_remesh(
    physical_field,
  )
  result = solve_euler_ambient_first_wedge_entropy_carry(candidate)

  audit = measure_moc_euler_ambient_first_wedge_entropy_carry(result)

  assert audit.status.value == (
    'euler_ambient_first_wedge_entropy_euler_residual_failure'
  )
  assert audit.solver_status_consistent
  assert audit.topology_verified
  assert audit.state_samples_finite
  assert audit.pressure_lineage_verified
  assert audit.incoming_characteristic_geometry_verified
  assert audit.characteristic_geometry_verified
  assert audit.variable_entropy_compatibility_verified
  assert audit.axis_streamline_entropy_verified
  assert audit.cell_euler_residual_finite
  assert not audit.cell_euler_residual_verified
  assert audit.maximum_entropy_compatibility_residual is not None
  assert audit.maximum_entropy_compatibility_residual < 1.0e-8
  assert audit.as_report()['operator_id'] == (
    'op.moc.euler-ambient-first-wedge-entropy-carry-audit'
  )

  tampered = replace(
    result,
    status=MocEulerAmbientFirstWedgeEntropyCarryStatus.CONVERGED_LOCAL_ENTROPY_CARRY,
    cell_euler_residual=0.0,
    cell_euler_residual_verified=True,
  )
  tampered_audit = measure_moc_euler_ambient_first_wedge_entropy_carry(tampered)
  assert tampered_audit.status.value == (
    'euler_ambient_first_wedge_entropy_euler_residual_failure'
  )
  assert not tampered_audit.solver_status_consistent
  assert not tampered_audit.cell_euler_residual_verified

  planner = plan_euler_ambient_first_wedge_entropy_carry(candidate)
  assert planner.attempted
  assert planner.resolved
  assert planner.entropy_carry is not None
  assert planner.step is not None
  assert planner.step.result_kind == (
    'solver-owned-terminal-entropy-carrying-trial'
  )
  assert planner.step.result_variable_entropy_compatibility_verified
  assert planner.step.result_axis_streamline_entropy_verified
  assert not planner.step.result_cell_euler_residual_verified
  assert planner.physical_chain_cell_count == 0
  assert planner.termination.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert planner.as_report()['diagnostics']['entropy_carry_consumed_as_chain_cell'] is False
####


def test_entropy_carry_refinement_ladder_reduces_residual_without_moc_promotion() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  candidate = solve_euler_ambient_first_wedge_characteristic_remesh(
    physical_field,
  )
  entropy_carry = solve_euler_ambient_first_wedge_entropy_carry(candidate)
  cases = tuple(
    MocEulerAmbientFirstWedgeEntropyCarryRefinementCase(
      subdivision_level=level,
      result=refine_euler_ambient_first_wedge_entropy_carry(
        entropy_carry,
        subdivision_level=level,
      ),
    )
    for level in (1, 2, 3)
  )

  measurement = (
    measure_moc_euler_ambient_first_wedge_entropy_carry_refinement_ladder(
      cases,
      expected_subdivision_levels=(1, 2, 3),
    )
  )

  assert measurement.status is (
    MocEulerAmbientFirstWedgeEntropyCarryRefinementMeasurementStatus
    .CONVERGED_LOCAL_REFINEMENT
  )
  assert measurement.local_consistency_verified
  assert measurement.subdivision_levels == (1, 2, 3)
  assert measurement.subdivision_side_counts == (2, 4, 8)
  assert measurement.cell_counts == (4, 16, 64)
  assert measurement.state_sample_counts == (6, 15, 45)
  assert measurement.topology_verified
  assert measurement.state_projection_verified
  assert measurement.pressure_lineage_verified
  assert measurement.cell_euler_residuals_finite
  assert measurement.final_cell_euler_residual_verified
  assert measurement.residual_nonincreasing_verified
  assert measurement.residual_reduction_verified
  assert measurement.internal_characteristic_closure_verified is False
  assert measurement.physical_closure_verified is False
  assert measurement.chain_promotion_blocked
  assert measurement.production_claim_allowed is False
  assert measurement.maximum_cell_euler_residuals[0] > measurement.maximum_cell_euler_residuals[1] > measurement.maximum_cell_euler_residuals[2]
  assert measurement.maximum_cell_euler_residuals[-1] < 1.0e-2
  assert all(
    audit.solver_status_consistent
    and audit.source_trial_gates_verified
    and audit.topology_verified
    and audit.state_projection_verified
    and audit.pressure_lineage_carried
    and audit.cell_euler_residuals_finite
    for audit in measurement.audits
  )
  assert measurement.audits[0].cell_euler_residuals_verified is False
  assert measurement.audits[-1].cell_euler_residuals_verified

  planner = plan_euler_ambient_first_wedge_entropy_carry_refinement(candidate)
  assert planner.attempted
  assert planner.resolved
  assert planner.entropy_carry is not None
  assert len(planner.refinements) == 3
  assert len(planner.steps) == 3
  assert [step.subdivision_level for step in planner.steps] == [1, 2, 3]
  assert all(
    step.result_kind == 'solver-owned-entropy-carrying-subcell-projection'
    and step.result_topology_verified
    and step.result_state_projection_verified
    and step.result_pressure_lineage_carried
    and step.result_cell_euler_residuals_finite
    and step.result_internal_characteristic_closure_verified is False
    and step.result_physical_closure_verified is False
    and step.result_chain_promotion_blocked
    and step.result_production_claim_allowed is False
    for step in planner.steps
  )
  assert planner.physical_chain_cell_count == 0
  assert planner.termination.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert planner.as_report()['diagnostics']['refinement_consumed_as_chain_cell'] is False
####


def test_entropy_carry_refinement_audit_recomputes_raw_projection() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )
  candidate = solve_euler_ambient_first_wedge_characteristic_remesh(
    physical_field,
  )
  entropy_carry = solve_euler_ambient_first_wedge_entropy_carry(candidate)
  refinement = refine_euler_ambient_first_wedge_entropy_carry(
    entropy_carry,
    subdivision_level=3,
  )

  audit = measure_moc_euler_ambient_first_wedge_entropy_carry_refinement(
    refinement,
  )

  assert audit.status.value == (
    'converged_euler_ambient_first_wedge_entropy_carry_refinement_audit'
  )
  assert audit.local_consistency_verified
  assert audit.solver_status_consistent
  assert audit.cell_count == 64
  assert audit.sampled_cell_count == 64
  assert audit.state_sample_count == 45
  assert audit.maximum_cell_euler_residual is not None
  assert audit.maximum_cell_euler_residual < 1.0e-2
  assert audit.internal_characteristic_closure_verified is False
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False

  tampered_sample = replace(
    refinement.cell_samples[0],
    total_pressure_Pa=(
      refinement.cell_samples[0].total_pressure_Pa[0] * 1.01,
      *refinement.cell_samples[0].total_pressure_Pa[1:],
    ),
  )
  tampered = replace(
    refinement,
    cell_samples=(tampered_sample, *refinement.cell_samples[1:]),
    status=MocEulerAmbientFirstWedgeEntropyCarryRefinementStatus
    .CONVERGED_DIAGNOSTIC_REFINEMENT,
  )
  tampered_audit = measure_moc_euler_ambient_first_wedge_entropy_carry_refinement(
    tampered,
  )
  assert not tampered_audit.local_consistency_verified
  assert not tampered_audit.state_projection_verified
  assert not tampered_audit.pressure_lineage_carried
  assert not tampered_audit.solver_status_consistent
  assert tampered_audit.status.value in (
    'euler_ambient_first_wedge_entropy_carry_refinement_state_projection_failure',
    'euler_ambient_first_wedge_entropy_carry_refinement_pressure_lineage_failure',
  )
####


def test_first_wedge_remesh_planner_records_ladder_and_stops_before_chain() -> None:
  shock = _shaped_exact_shock()
  physical_field = assemble_euler_ambient_physical_field(
    shock,
    shock.downstream_static_pressure_Pa[0],
  )

  planner = plan_euler_ambient_first_wedge_remesh_mock(physical_field)

  assert planner.resolved
  assert planner.remesh_count == 3
  assert planner.first_wedge_subdivision_verified
  assert [step.result_cell_count for step in planner.steps] == [4, 16, 64]
  assert all(
    step.result_kind == 'diagnostic-remesh-returned'
    and step.result_converged
    and step.result_topology_verified
    and step.result_state_projection_verified
    and step.result_pressure_lineage_carried
    and step.result_physical_closure_verified is False
    and step.result_chain_promotion_blocked
    and step.result_production_claim_allowed is False
    for step in planner.steps
  )
  assert planner.termination.reason is MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  assert planner.termination.physical_termination is False
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
  report = planner.as_report()
  assert report['planning_only'] is True
  assert report['diagnostics']['independent_audit_required'] is True
  assert report['termination']['diagnostics']['required_next_gate'] == (
    'independent-remesh-euler-audit-and-solver-owned-terminal-wedge-'
    'characteristic-closure'
  )
####
