from __future__ import annotations

from dataclasses import replace

import pytest

from exhaust_plume.models.moc import (
  CharacteristicState,
  MocCellClosureStatus,
  MocChainBoundaryKind,
  MocChainBoundarySample,
  MocChainCell,
  MocChainGeometryFidelity,
  MocChainPlannerKind,
  MocAmbientShockBoundaryMarchStatus,
  MocAmbientAxisClosureStatus,
  MocAmbientAxisClosureShootStatus,
  MocAmbientPhysicalFieldStatus,
  MocAmbientShockStripStatus,
  MocFreeBoundaryShockStatus,
  MocTerminalPatchShockCouplingStatus,
  MocTerminalCompressionStatus,
  MocTerminalReflectionPatchStatus,
  MocCharacteristicCell,
  assemble_ambient_shock_characteristic_strip,
  assemble_terminal_trace_centerline_patch,
  march_post_shock_ambient_boundary,
  probe_post_shock_ambient_axis_closure,
  solve_marched_attached_shock_with_ambient_axis_closure,
  solve_marched_attached_shock_with_ambient_centerline_physical_field,
  solve_marched_attached_shock_with_ambient_physical_field,
  plan_terminal_reflection_patch_chain,
  solve_terminal_compression_candidate,
  solve_marched_attached_shock_chain_cell_from_terminal_reflection_patch,
  solve_marched_attached_shock_chain_cell_from_terminal_reflection_patch_or_termination,
  solve_marched_attached_shock_from_terminal_reflection_patch,
  solve_marched_attached_shock_field,
  solve_uniform_attached_shock_field,
)
from exhaust_plume.util.aero.shock_validity import ShockBranch


def _shock_reference():
  result = solve_marched_attached_shock_field(
    lambda point: CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.2,
      mach=2.0,
      gamma=1.4,
    ),
    lambda _point: 2.0e6,
    (0.5, 0.5),
    downstream_flow_angle_at=lambda _index, point: 0.05 * point[1] / 0.5,
    sample_count=9,
    allow_negative_turn=True,
  )
  assert not result.converged
  assert result.status is MocFreeBoundaryShockStatus.FIELD_FAILURE
  assert result.shock_fit is not None
  assert 'behind_first_ray' in result.message
  return result.shock_fit
####


def _ambient_pressure(shock_fit) -> float:
  sample = shock_fit.boundary_states[0]
  state = sample.state
  return sample.downstream_total_pressure_Pa / (
    1.0 + 0.5 * (state.gamma - 1.0) * state.mach * state.mach
  ) ** (state.gamma / (state.gamma - 1.0))
####


def _axis_shoot_ambient_pressure() -> float:
  result = solve_uniform_attached_shock_field(
    CharacteristicState(
      x_m=0.5,
      y_m=0.5,
      theta_rad=0.2,
      mach=2.0,
      gamma=1.4,
    ),
    100000.0,
    (0.5, 0.5),
    outer_downstream_flow_angle_rad=0.05,
    sample_count=17,
    allow_negative_turn=True,
  )
  assert result.shock_fit is not None
  return _ambient_pressure(result.shock_fit)
####


def test_shock_sourced_ambient_march_closes_the_boundary_conditions() -> None:
  shock_fit = _shock_reference()
  result = march_post_shock_ambient_boundary(
    shock_fit,
    _ambient_pressure(shock_fit),
  )

  assert result.status is MocAmbientShockBoundaryMarchStatus.CONVERGED
  assert result.converged
  assert len(result.boundary_samples) == 9
  assert result.ambient_boundary.converged
  assert result.maximum_absolute_pressure_residual is not None
  assert result.maximum_absolute_pressure_residual < 1.0e-8
  assert result.maximum_absolute_invariant_residual is not None
  assert result.maximum_absolute_invariant_residual < 1.0e-8
####


def test_ambient_axis_probe_retains_the_centerline_pressure_gap() -> None:
  shock_fit = _shock_reference()
  ambient_pressure = _ambient_pressure(shock_fit)
  march = march_post_shock_ambient_boundary(
    shock_fit,
    ambient_pressure,
  )

  result = probe_post_shock_ambient_axis_closure(
    march,
    ambient_pressure,
  )

  assert result.status is MocAmbientAxisClosureStatus.PRESSURE_FAILURE
  assert not result.converged
  assert result.axis_candidate_verified
  assert not result.ambient_pressure_verified
  assert result.axis_point_m is not None
  assert result.axis_point_m[1] == pytest.approx(0.0, abs=1.0e-12)
  assert result.axis_state is not None
  assert result.axis_state.theta_rad == pytest.approx(0.0, abs=1.0e-12)
  assert result.axis_static_pressure_Pa is not None
  assert result.relative_pressure_residual is not None
  assert abs(result.relative_pressure_residual) > 1.0e-8
  assert result.axis_boundary is not None
  assert result.axis_boundary.status.value == 'pressure_failure'
  assert result.axis_boundary_verified is False
  assert result.axis_boundary_tangent_residual is not None
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked is True
  assert result.as_report()['axis_candidate_verified'] is True
####


def test_global_axis_shoot_stops_before_root_search_without_source_support() -> None:
  ambient_pressure = _axis_shoot_ambient_pressure()

  def upstream_state_at(point: tuple[float, float]) -> CharacteristicState:
    return CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.2,
      mach=2.0 + (point[0] - 0.5),
      gamma=1.4,
    )
  ####

  result = solve_marched_attached_shock_with_ambient_axis_closure(
    upstream_state_at,
    lambda _point: 100000.0,
    lambda parameter: (parameter, 0.5),
    0.7,
    0.8,
    ambient_pressure,
    0.02,
    0.12,
    sample_count=9,
    maximum_attachment_shooting_iterations=30,
    allow_negative_turn=True,
  )

  assert result.status is MocAmbientAxisClosureShootStatus.ATTACHMENT_FAILURE
  assert not result.converged
  assert result.axis_pressure_closure_verified is False
  assert result.axis_boundary_verified is False
  assert 'behind_first_ray' in result.message
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked is True
  report = result.as_report()
  assert report['axis_pressure_closure_verified'] is False
  assert report['physical_closure_verified'] is False
  assert report['chain_promotion_blocked'] is True
####


def test_global_axis_shoot_keeps_uniform_no_bracket_as_a_typed_failure() -> None:
  ambient_pressure = _axis_shoot_ambient_pressure()
  result = solve_marched_attached_shock_with_ambient_axis_closure(
    lambda point: CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.2,
      mach=2.0,
      gamma=1.4,
    ),
    lambda _point: 100000.0,
    lambda parameter: (parameter, 0.5),
    0.7,
    0.8,
    ambient_pressure,
    0.02,
    0.12,
    sample_count=9,
    allow_negative_turn=True,
  )

  assert result.status is MocAmbientAxisClosureShootStatus.ATTACHMENT_FAILURE
  assert not result.converged
  assert 'behind_first_ray' in result.message
  assert result.axis_pressure_closure_verified is False
  assert result.axis_boundary_verified is False
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked is True
####


def test_physical_field_bridge_blocks_scalar_axis_root_before_tangency_gate() -> None:
  ambient_pressure = _axis_shoot_ambient_pressure()

  def upstream_state_at(point: tuple[float, float]) -> CharacteristicState:
    return CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.2,
      mach=2.0 + (point[0] - 0.5),
      gamma=1.4,
    )
  ####

  result = solve_marched_attached_shock_with_ambient_physical_field(
    upstream_state_at,
    lambda _point: 100000.0,
    lambda parameter: (parameter, 0.5),
    0.7,
    0.8,
    ambient_pressure,
    0.02,
    0.12,
    sample_count=9,
    maximum_attachment_shooting_iterations=30,
    allow_negative_turn=True,
  )

  assert result.status is MocAmbientPhysicalFieldStatus.AXIS_SHOOT_FAILURE
  assert result.axis_closure_shoot is not None
  assert result.axis_closure_shoot.status is MocAmbientAxisClosureShootStatus.ATTACHMENT_FAILURE
  assert result.axis_closure_shoot.axis_pressure_closure_verified is False
  assert result.axis_closure_shoot.axis_boundary_verified is False
  assert result.field is None
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked is True
  report = result.as_report()
  assert report['production_claim_allowed'] is False
  assert report['chain_promotion_blocked'] is True
####


def test_ambient_centerline_physical_field_keeps_unsupported_attachment_open() -> None:
  ambient_pressure = _axis_shoot_ambient_pressure()

  def upstream_state_at(point: tuple[float, float]) -> CharacteristicState:
    return CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.2,
      mach=2.0,
      gamma=1.4,
    )
  ####

  result = solve_marched_attached_shock_with_ambient_centerline_physical_field(
    upstream_state_at,
    lambda _point: 100000.0,
    (0.5, 0.5),
    ambient_pressure,
    0.02,
    0.12,
    sample_count=9,
    allow_negative_turn=True,
  )

  assert result.status is MocAmbientPhysicalFieldStatus.AMBIENT_ATTACHMENT_FAILURE
  assert not result.converged
  assert result.physical_closure_verified is False
  assert result.state_sampling_available is False
  assert result.upstream_coupling_verified is False
  assert result.chain_promotion_blocked is True
  assert result.production_claim_allowed is False
  assert result.axis_closure_shoot is None
  assert result.ambient_attachment is not None
  assert result.ambient_attachment.converged is False
  assert 'behind_first_ray' in result.ambient_attachment.message
  assert result.field is None
  assert result.as_report()['physical_closure_verified'] is False
####


def test_shock_and_ambient_characteristic_strip_keeps_terminal_trace_open() -> None:
  shock_fit = _shock_reference()
  march = march_post_shock_ambient_boundary(
    shock_fit,
    _ambient_pressure(shock_fit),
  )
  strip = assemble_ambient_shock_characteristic_strip(
    shock_fit,
    march.boundary_samples,
    _ambient_pressure(shock_fit),
  )

  assert strip.status is MocAmbientShockStripStatus.GEOMETRY_FAILURE
  assert not strip.converged
  assert 'node (1, 0)' in strip.message
  assert 'behind_first_ray' in strip.message
  assert strip.node_count == 1
  assert strip.cell_count == 0
  assert strip.topology.connected is False
  assert strip.physical_closure_verified is False
  assert strip.chain_promotion_blocked is True
  assert strip.terminal_trace_points_m == ()
####


def test_terminal_compression_candidate_is_explicitly_not_a_closed_cell() -> None:
  shock_fit = _shock_reference()
  ambient_pressure = _ambient_pressure(shock_fit)
  march = march_post_shock_ambient_boundary(shock_fit, ambient_pressure)
  strip = assemble_ambient_shock_characteristic_strip(
    shock_fit,
    march.boundary_samples,
    ambient_pressure,
  )

  result = solve_terminal_compression_candidate(
    strip,
    ambient_pressure_Pa=ambient_pressure,
    # The diagonal terminal trace is a coarse polyline approximation. Keep
    # the strict validator above, and make this research tolerance explicit.
    trace_position_tolerance_m=1.0e-3,
  )

  assert result.status is MocTerminalCompressionStatus.STRIP_FAILURE
  assert not result.converged
  assert result.compression is None
  assert 'converged connected open strip' in result.message
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked is True
  assert result.accepted_for_chain is False
####


def test_terminal_compression_candidate_keeps_strict_trace_failure_visible() -> None:
  shock_fit = _shock_reference()
  ambient_pressure = _ambient_pressure(shock_fit)
  march = march_post_shock_ambient_boundary(shock_fit, ambient_pressure)
  strip = assemble_ambient_shock_characteristic_strip(
    shock_fit,
    march.boundary_samples,
    ambient_pressure,
  )

  result = solve_terminal_compression_candidate(
    strip,
    ambient_pressure_Pa=ambient_pressure,
  )

  assert result.status is MocTerminalCompressionStatus.STRIP_FAILURE
  assert result.compression is None
  assert 'converged connected open strip' in result.message
  assert result.chain_promotion_blocked is True
####


def test_terminal_trace_centerline_patch_emits_a_typed_open_c_minus_front() -> None:
  shock_fit = _shock_reference()
  ambient_pressure = _ambient_pressure(shock_fit)
  march = march_post_shock_ambient_boundary(shock_fit, ambient_pressure)
  strip = assemble_ambient_shock_characteristic_strip(
    shock_fit,
    march.boundary_samples,
    ambient_pressure,
  )

  result = assemble_terminal_trace_centerline_patch(
    strip,
    trace_position_tolerance_m=1.0e-3,
  )

  assert result.status is MocTerminalReflectionPatchStatus.STRIP_FAILURE
  assert not result.converged
  assert result.node_count == 0
  assert result.cell_count == 0
  assert result.axis_points_m == ()
  assert result.outgoing_trace_points_m == ()
  assert 'converged connected open strip' in result.message
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked is True
####


def test_terminal_reflection_patch_is_domain_bounded_and_reaches_typed_mixed_regime_gate() -> None:
  shock_fit = _shock_reference()
  ambient_pressure = _ambient_pressure(shock_fit)
  march = march_post_shock_ambient_boundary(shock_fit, ambient_pressure)
  strip = assemble_ambient_shock_characteristic_strip(
    shock_fit,
    march.boundary_samples,
    ambient_pressure,
  )
  patch = assemble_terminal_trace_centerline_patch(
    strip,
    trace_position_tolerance_m=1.0e-3,
  )
  assert patch.status is MocTerminalReflectionPatchStatus.STRIP_FAILURE
  assert not patch.converged

  result = solve_marched_attached_shock_from_terminal_reflection_patch(
    patch,
    (1.0, 0.2),
    downstream_flow_angle_rad=0.0,
    sample_count=len(patch.outgoing_trace_points_m),
    position_tolerance_m=1.0e-3,
  )

  assert result.shock.converged is False
  assert result.coupling.status is MocTerminalPatchShockCouplingStatus.PATCH_FAILURE
  assert result.upstream_coupling_verified is False
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked is True
  assert result.physical_terminal_verified is False
####


def test_terminal_reflection_patch_retains_a_strong_subsonic_branch_seam() -> None:
  shock_fit = _shock_reference()
  ambient_pressure = _ambient_pressure(shock_fit)
  march = march_post_shock_ambient_boundary(shock_fit, ambient_pressure)
  strip = assemble_ambient_shock_characteristic_strip(
    shock_fit,
    march.boundary_samples,
    ambient_pressure,
  )
  patch = assemble_terminal_trace_centerline_patch(
    strip,
    trace_position_tolerance_m=1.0e-3,
  )
  assert patch.converged is False

  result = solve_marched_attached_shock_from_terminal_reflection_patch(
    patch,
    (1.0, 0.2),
    downstream_flow_angle_rad=0.0,
    branch=ShockBranch.STRONG,
    sample_count=len(patch.outgoing_trace_points_m),
    position_tolerance_m=1.0e-3,
  )

  assert result.shock_branch is ShockBranch.STRONG
  assert result.shock.converged is False
  assert result.coupling.status is MocTerminalPatchShockCouplingStatus.PATCH_FAILURE
  assert result.physical_terminal_verified is False
  assert result.chain_promotion_blocked is True
  assert result.as_report()['shock_branch'] == 'strong'
####


def _terminal_patch_chain_fixture():
  """Return a synthetic resolved seed and the currently unsupported patch."""

  shock_fit = _shock_reference()
  ambient_pressure = _ambient_pressure(shock_fit)
  march = march_post_shock_ambient_boundary(shock_fit, ambient_pressure)
  strip = assemble_ambient_shock_characteristic_strip(
    shock_fit,
    march.boundary_samples,
    ambient_pressure,
  )
  patch = assemble_terminal_trace_centerline_patch(
    strip,
    trace_position_tolerance_m=1.0e-3,
  )
  assert patch.status is MocTerminalReflectionPatchStatus.STRIP_FAILURE

  handoff = tuple(
    MocChainBoundarySample(
      state=CharacteristicState(
        x_m=0.9 + index * 0.1,
        y_m=0.3 - index * 0.04,
        theta_rad=-0.1,
        mach=2.0,
        gamma=1.4,
      ),
      total_pressure_Pa=2.0e5,
    )
    for index in range(3)
  )
  seed_mesh = MocCharacteristicCell(
    cell_index=0,
    cell_kind='synthetic-test-seed',
    vertices_xr_m=((0.1, 0.0), (0.8, 0.0), (0.8, 0.5)),
    centerline_indices=(),
    boundary_indices=(),
  )
  current = MocChainCell(
    cell_index=1,
    start_x_m=0.1,
    end_x_m=0.8,
    mesh=(seed_mesh,),
    geometry_fidelity=MocChainGeometryFidelity.RESOLVED_PLANAR_MOC,
    physical_closure=MocCellClosureStatus.CLOSED,
    continuation_boundary=handoff,
    continuation_boundary_kind=MocChainBoundaryKind.TERMINAL_CHARACTERISTIC_TRACE,
  )
  return current, patch
####


def test_terminal_patch_chain_adapter_rejects_the_unsupported_source_patch() -> None:
  current, patch = _terminal_patch_chain_fixture()
  handoff = current.continuation_boundary

  with pytest.raises(ValueError, match='terminal reflection patch is not usable'):
    solve_marched_attached_shock_chain_cell_from_terminal_reflection_patch_or_termination(
      current,
      2,
      handoff,
      patch,
      start_point_m=(1.2, 0.2),
      end_x_m=2.0,
      downstream_flow_angle_rad=0.0,
      sample_count=len(handoff),
      position_tolerance_m=1.0e-3,
    )
  ####
####


def test_terminal_patch_planner_records_unsupported_patch_validation_failure() -> None:
  current, patch = _terminal_patch_chain_fixture()

  result = plan_terminal_reflection_patch_chain(
    current,
    patch,
    start_point_m=(1.2, 0.2),
    end_x_m=2.0,
    downstream_flow_angle_rad=0.0,
    sample_count=len(current.continuation_boundary),
    position_tolerance_m=1.0e-3,
    allow_zero_strength_start=True,
    zero_strength_start_trace=current.continuation_boundary,
    allow_zero_strength_endpoints=True,
    allow_negative_turn=True,
  )

  assert result.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert result.production_claim_allowed is False
  assert result.chain.status.value == 'solver-failure'
  assert result.chain.physical_termination is False
  assert result.chain.cell_count == 1
  assert len(result.steps) == 1
  assert result.steps[0].boundary_kind is MocChainBoundaryKind.TERMINAL_CHARACTERISTIC_TRACE
  assert result.steps[0].incoming_handoff_sample_count == len(
    current.continuation_boundary
  )
  assert result.steps[0].result_kind == 'solver-error'
  assert result.steps[0].result_status == 'ValueError'
  assert result.steps[0].result_physical_termination is None
  assert 'terminal reflection patch is not usable' in result.chain.message
  assert result.as_report()['planning_only'] is True
####


def test_terminal_patch_chain_adapter_rejects_mismatched_handoff_before_solving() -> None:
  current, patch = _terminal_patch_chain_fixture()
  changed = replace(
    current.continuation_boundary[0].state,
    theta_rad=current.continuation_boundary[0].state.theta_rad + 0.01,
  )
  bad_handoff = (
    replace(current.continuation_boundary[0], state=changed),
    *current.continuation_boundary[1:],
  )

  with pytest.raises(ValueError, match='exactly match the current cell boundary'):
    solve_marched_attached_shock_chain_cell_from_terminal_reflection_patch(
      current,
      2,
      bad_handoff,
      patch,
      start_point_m=(1.2, 0.2),
      end_x_m=2.0,
      downstream_flow_angle_rad=0.0,
      sample_count=len(current.continuation_boundary),
      position_tolerance_m=1.0e-3,
    )
  ####
####


def test_ambient_strip_rejects_a_boundary_trace_with_wrong_family_geometry() -> None:
  shock_fit = _shock_reference()
  ambient_pressure = _ambient_pressure(shock_fit)
  march = march_post_shock_ambient_boundary(shock_fit, ambient_pressure)
  assert march.converged
  samples = list(march.boundary_samples)
  samples[3] = replace(
    samples[3],
    state=replace(samples[3].state, theta_rad=samples[3].state.theta_rad + 0.02),
  )

  result = assemble_ambient_shock_characteristic_strip(
    shock_fit,
    tuple(samples),
    ambient_pressure,
  )

  assert result.status is not MocAmbientShockStripStatus.CONVERGED_OPEN
  assert not result.converged
  assert 'ambient boundary' in result.message
####


def test_ambient_boundary_march_requires_a_compatible_attachment_state() -> None:
  shock_fit = _shock_reference()
  first = shock_fit.boundary_states[0].state
  result = march_post_shock_ambient_boundary(
    shock_fit,
    _ambient_pressure(shock_fit),
    seed_boundary_state=replace(first, theta_rad=first.theta_rad + 0.01),
  )

  assert result.status is MocAmbientShockBoundaryMarchStatus.SEED_FAILURE
  assert not result.converged
  assert 'attachment state' in result.message
####
