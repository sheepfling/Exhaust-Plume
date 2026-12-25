from __future__ import annotations

from dataclasses import replace

import pytest

from exhaust_plume.models.moc import source_strip as source_strip_module
from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc import (
  CharacteristicFamily,
  MocPrimitiveStatus,
  MocChainTerminationReason,
  MocCausticFamilyRestartStatus,
  MocCausticShockBridgeStatus,
  MocCausticShockRemeshPreparationStatus,
  MocCausticShockResolutionStatus,
  MocSourceStripCausticStatus,
  MocSourceStripCausticSeedStatus,
  MocSourceStripFrontierStatus,
  MocSourceStripRemeshStatus,
  MocSourceStripContinuationStatus,
  extend_source_characteristic_strip_centerline_reflection,
  build_caustic_shock_seed,
  prepare_caustic_shock_remesh,
  resolve_caustic_shock_seed,
  solve_caustic_shock_bridge,
  restart_characteristic_family_from_caustic,
  solve_underexpanded_expansion_fan,
  solve_reflected_free_boundary,
)
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)


def _reflected_boundary_fixture(mach: float = 2.0, characteristic_count: int = 8):
  gas = CaloricallyPerfectGas.dry_air()
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=mach,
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
  reflected = solve_reflected_free_boundary(fan, exit_state, ambient)
  assert reflected.converged
  return exit_state, ambient, reflected
####


def test_centerline_reflection_extension_carries_a_physical_boundary_law() -> None:
  exit_state, ambient, reflected = _reflected_boundary_fixture()

  result = extend_source_characteristic_strip_centerline_reflection(
    reflected.centerline_states,
    reflected.boundary_states,
    exit_state.total_pressure_Pa,
    ambient.pressure_Pa,
    additional_sample_count=1,
  )

  assert result.status in (
    MocSourceStripContinuationStatus.CONVERGED_CENTERLINE_REFLECTION,
    MocSourceStripContinuationStatus.STRIP_FAILURE,
  )
  assert result.continuation_law == (
    'centerline-c-minus-reflection-plus-ambient-pressure'
  )
  assert result.added_sample_count == 1
  assert len(result.plus_source_states) == 10
  assert len(result.minus_source_states) == 10
  assert result.plus_source_states[-1].y_m == 0.0
  assert result.plus_source_states[-1].x_m > result.plus_source_states[-2].x_m
  assert result.minus_source_states[-1].x_m > result.minus_source_states[-2].x_m
  assert result.converged is (
    result.status is MocSourceStripContinuationStatus.CONVERGED_CENTERLINE_REFLECTION
  )
  if result.status is MocSourceStripContinuationStatus.STRIP_FAILURE:
    assert result.frontier is not None
    assert result.frontier.status is MocSourceStripFrontierStatus.CONVERGED
    assert result.frontier.valid_index_ranges == ((0, 2), (8, 9))
    assert result.frontier.first_invalid_index == 3
    assert result.frontier.has_disjoint_ranges is True
    assert result.remesh is not None
    assert result.remesh.status is MocSourceStripRemeshStatus.CAUSTIC_REQUIRES_NEW_FAMILY
    assert result.remesh.failed_boundary_index == 0
    assert result.remesh.patch_cell_count == 2
    assert result.remesh.failed_boundary_indices == (0, 1)
    assert result.remesh.caustic_event is not None
    assert result.remesh.caustic_event.status is MocSourceStripCausticStatus.DETECTED
    assert result.remesh.caustic_event.boundary_interval == 0
    assert result.remesh.caustic_event.caustic_point_m is not None
    assert result.remesh.caustic_event.requires_new_characteristic_family
    assert result.remesh.caustic_event.crossing_edge_indices == ((1, 3),)
    assert len(result.remesh.caustic_event.crossing_edge_states) == 2
    assert all(len(edge) == 2 for edge in result.remesh.caustic_event.crossing_edge_states)
    assert result.remesh.caustic_event.crossing_edge_states[0][0].gamma == 1.4
    seed = build_caustic_shock_seed(
      result.remesh.caustic_event,
      exit_state.total_pressure_Pa,
    )
    assert seed.status is MocSourceStripCausticSeedStatus.CONVERGED_ONE_SIDED_SEED
    assert seed.converged is True
    assert seed.shock_state_solved is False
    assert seed.physical_closure_verified is False
    assert seed.chain_promotion_blocked is True
    assert len(seed.edge_states) == 2
    assert all(edge.family.value == 'C-' for edge in seed.edge_states)
    assert seed.flow_angle_jump_rad is not None and seed.flow_angle_jump_rad > 0.0
    shock_resolution = resolve_caustic_shock_seed(seed)
    assert shock_resolution.status is MocCausticShockResolutionStatus.NO_ENTROPY_ADMISSIBLE_CANDIDATE
    assert shock_resolution.converged is False
    assert shock_resolution.shock_state_solved is False
    assert shock_resolution.physical_closure_verified is False
    assert shock_resolution.chain_promotion_blocked is True
    assert len(shock_resolution.candidates) == 2
    assert shock_resolution.candidates[0].compression is not None
    assert shock_resolution.candidates[0].compression.converged is True
    assert shock_resolution.candidates[0].mach_residual_relative is not None
    assert shock_resolution.candidates[0].mach_residual_relative < -0.06
    assert shock_resolution.candidates[1].flow_turn_rad is not None
    assert shock_resolution.candidates[1].flow_turn_rad < 0.0
    target_invariant = seed.edge_states[1].state.k_plus
    shock_bridge = solve_caustic_shock_bridge(
      seed,
      CharacteristicFamily.PLUS,
      target_invariant,
      upstream_edge_index=0,
    )
    assert shock_bridge.status is MocCausticShockBridgeStatus.CONVERGED_LOCAL_COMPATIBILITY
    assert shock_bridge.converged is True
    assert shock_bridge.entropy_admissible is True
    assert shock_bridge.downstream_state is not None
    assert shock_bridge.compression is not None
    assert shock_bridge.invariant_residual is not None
    assert abs(shock_bridge.invariant_residual) <= 1.0e-10
    assert shock_bridge.downstream_state.k_plus == pytest.approx(
      target_invariant,
      abs=1.0e-10,
    )
    assert shock_bridge.compression.total_pressure_ratio is not None
    assert 0.0 < shock_bridge.compression.total_pressure_ratio < 1.0
    assert shock_bridge.shock_curve_verified is False
    assert shock_bridge.physical_closure_verified is False
    assert shock_bridge.chain_promotion_blocked is True
    remesh = prepare_caustic_shock_remesh(
      seed,
      CharacteristicFamily.PLUS,
      target_invariant,
      upstream_edge_index=0,
    )
    assert remesh.status is MocCausticShockRemeshPreparationStatus.READY_FOR_COUPLED_REMESH
    assert remesh.converged is True
    assert remesh.local_shock_state_ready is True
    assert remesh.request is not None
    assert remesh.request.event_point_m == seed.event.caustic_point_m
    assert remesh.request.upstream_state == seed.edge_states[0].state
    assert remesh.request.upstream_static_pressure_Pa == (
      seed.edge_states[0].static_pressure_Pa
    )
    assert remesh.request.local_bridge is remesh.local_bridge
    assert remesh.shock_curve_verified is False
    assert remesh.downstream_field_verified is False
    assert remesh.physical_closure_verified is False
    assert remesh.chain_promotion_blocked is True
    remesh_report = remesh.as_report()
    assert remesh_report['request']['event_point_m'] == seed.event.caustic_point_m
    termination = remesh.as_chain_termination_decision()
    assert termination.reason is MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
    assert termination.physical_termination is False
    assert termination.diagnostics['remesh_request_ready'] is True
    assert termination.diagnostics['shock_curve_verified'] is False
    unreachable_bridge = solve_caustic_shock_bridge(
      seed,
      CharacteristicFamily.PLUS,
      seed.edge_states[0].state.k_plus,
      upstream_edge_index=0,
    )
    assert unreachable_bridge.status is MocCausticShockBridgeStatus.INVARIANT_BRACKET_FAILURE
    assert unreachable_bridge.converged is False
    assert unreachable_bridge.chain_promotion_blocked is True
    unresolved_remesh = prepare_caustic_shock_remesh(
      seed,
      CharacteristicFamily.PLUS,
      seed.edge_states[0].state.k_plus,
      upstream_edge_index=0,
    )
    assert unresolved_remesh.status is MocCausticShockRemeshPreparationStatus.LOCAL_SHOCK_FAILURE
    assert unresolved_remesh.converged is False
    assert unresolved_remesh.request is None
    assert unresolved_remesh.as_chain_termination_decision().reason is (
      MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
    )
    assert result.remesh.chain_termination_available is True
    termination = result.remesh.as_chain_termination_decision()
    assert termination.physical_termination is False
    assert termination.reason is MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
    assert termination.diagnostics['termination_model'] == (
      'unresolved-characteristic-caustic'
    )
    restart = restart_characteristic_family_from_caustic(
      seed,
      exit_state.total_pressure_Pa,
      ambient.pressure_Pa,
      anchor_edge_index=0,
      sample_count=6,
    )
    assert restart.status is MocCausticFamilyRestartStatus.CONVERGED_OPEN_BOUNDARY
    assert restart.converged
    assert restart.physical_closure_verified is False
    assert restart.chain_promotion_blocked is True
    assert restart.caustic_handoff_verified is True
    assert restart.anchor_edge_index == 0
    assert restart.boundary_sample_count == 6
    assert restart.minimum_forward_progress_m is not None
    assert restart.minimum_forward_progress_m > 0.0
    assert restart.maximum_absolute_pressure_residual is not None
    assert restart.maximum_absolute_pressure_residual <= 1.0e-10
  ####
  assert restart.maximum_absolute_tangent_residual is not None
  assert restart.maximum_absolute_tangent_residual <= 1.0e-10
  assert restart.source_strip is not None
  assert restart.source_strip.converged is False
  assert restart.family_band is not None
  assert restart.family_band.converged
  assert restart.family_band.cell_count == 11
  assert restart.family_band.step_count == 5
  assert restart.family_band.topology.connected
  assert restart.family_band.topology.forms_closed_zone
  assert restart.family_band.anchor_wedge_verified is True
  assert restart.family_band.caustic_handoff_verified is True
  assert restart.family_band.anchor_point_m == restart.anchor_point_m
  assert restart.family_band.anchor_state == restart.anchor_state
  assert restart.family_band.anchor_to_input_min_forward_progress_m is not None
  assert restart.family_band.anchor_to_input_min_forward_progress_m > 0.0
  assert restart.family_band.state_sampling_available is True
  assert restart.family_band.domain_x_extent_m is not None
  assert restart.family_band.domain_y_extent_m is not None
  assert restart.family_band.domain_x_extent_m[1] > restart.family_band.domain_x_extent_m[0]
  assert restart.family_band.domain_y_extent_m[1] > restart.family_band.domain_y_extent_m[0]
  assert restart.family_band.physical_closure_verified is False
  assert restart.family_band.chain_promotion_blocked is True
  band_termination = restart.family_band.as_chain_termination_decision()
  assert band_termination.physical_termination is False
  assert band_termination.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert band_termination.diagnostics['termination_model'] == (
    'caustic-family-open-band'
  )
  restart_termination = restart.as_chain_termination_decision()
  assert restart_termination.physical_termination is False
  assert restart_termination.reason is MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
  assert restart_termination.diagnostics['termination_model'] == (
    'caustic-new-family-open-handoff'
  )
  assert restart_termination.diagnostics['old_family_bridge_verified'] is False
  assert restart_termination.diagnostics['shock_entropy_closure_verified'] is False
  first_triangle = restart.family_band.cells[0].vertices_xr_m
  centroid = tuple(sum(vertex[index] for vertex in first_triangle) / 3.0 for index in (0, 1))
  assert restart.family_band.state_at(centroid) is not None
  assert restart.family_band.static_pressure_at(centroid) is not None
  anchor_cell = next(
    cell
    for cell in restart.family_band.cells
    if cell.cell_kind == 'caustic-restart-anchor-wedge'
  )
  anchor_centroid = tuple(
    sum(vertex[index] for vertex in anchor_cell.vertices_xr_m) / 3.0
    for index in (0, 1)
  )
  anchor_sample = restart.family_band.state_at(anchor_centroid)
  assert anchor_sample is not None
  assert anchor_sample.x_m == anchor_centroid[0]
  assert anchor_sample.y_m == anchor_centroid[1]
  without_anchor_wedge = replace(
    restart.family_band,
    cells=restart.family_band.cells[:-1],
  )
  assert without_anchor_wedge.anchor_wedge_verified is False
  assert without_anchor_wedge.caustic_handoff_verified is False
  assert restart.family_band.state_at((2.0, 0.2)) is None
  report = restart.family_band.as_report()
  assert report['state_sampling_available'] is True
  assert report['state_sampling_model'] == (
    'bounded-triangle-barycentric-no-extrapolation'
  )
  assert report['domain_x_extent_m'] == restart.family_band.domain_x_extent_m
  assert report['domain_y_extent_m'] == restart.family_band.domain_y_extent_m
####


def test_source_strip_remesh_retains_nonuniform_total_pressure_lineage() -> None:
  exit_state, ambient, reflected = _reflected_boundary_fixture(
    mach=2.0,
    characteristic_count=8,
  )
  plus_pressures = tuple(
    2.0e6 - index * 10_000.0
    for index in range(len(reflected.centerline_states))
  )
  minus_pressures = tuple(
    1.9e6 - index * 8_000.0
    for index in range(len(reflected.boundary_states))
  )
  base_strip = source_strip_module.assemble_source_characteristic_strip_with_source_pressures(
    reflected.centerline_states,
    reflected.boundary_states,
    plus_pressures,
    minus_pressures,
  )
  assert base_strip.converged
  assert base_strip.total_pressure_model == 'source-family-carried-total-pressure'

  extension = extend_source_characteristic_strip_centerline_reflection(
    reflected.centerline_states,
    reflected.boundary_states,
    exit_state.total_pressure_Pa,
    ambient.pressure_Pa,
    additional_sample_count=1,
  )
  assert extension.frontier is not None
  assert extension.plus_source_states[-1] is not None
  extended_minus_pressures = (*minus_pressures, minus_pressures[-1] - 8_000.0)
  new_plus_pressure = plus_pressures[-1] - 10_000.0

  missing_pressure_result = source_strip_module.remesh_source_strip_frontier(
    base_strip,
    extension.plus_source_states[-1],
    extension.minus_source_states,
    extension.frontier,
  )
  assert missing_pressure_result.status is MocSourceStripRemeshStatus.INVALID_INPUT
  assert 'nonuniform source strip' in missing_pressure_result.message

  remesh = source_strip_module.remesh_source_strip_frontier(
    base_strip,
    extension.plus_source_states[-1],
    extension.minus_source_states,
    extension.frontier,
    plus_source_total_pressure_Pa=new_plus_pressure,
    minus_source_total_pressure_Pa=extended_minus_pressures,
  )
  assert remesh.status is MocSourceStripRemeshStatus.CAUSTIC_REQUIRES_NEW_FAMILY
  assert remesh.plus_source_total_pressure_Pa == new_plus_pressure
  assert remesh.minus_source_total_pressure_Pa == extended_minus_pressures
  assert remesh.nodes
  assert all(
    node.total_pressure_Pa == extended_minus_pressures[node.boundary_index]
    for node in remesh.nodes
  )
  assert remesh.converged is False
  stop = remesh.as_chain_termination_decision()
  assert stop.physical_termination is False
  assert stop.reason is MocChainTerminationReason.CHARACTERISTIC_CAUSTIC

  mismatched_prefix = (
    minus_pressures[0] - 1.0,
    *minus_pressures[1:],
    extended_minus_pressures[-1],
  )
  rejected_prefix = source_strip_module.remesh_source_strip_frontier(
    base_strip,
    extension.plus_source_states[-1],
    extension.minus_source_states,
    extension.frontier,
    plus_source_total_pressure_Pa=new_plus_pressure,
    minus_source_total_pressure_Pa=mismatched_prefix,
  )
  assert rejected_prefix.status is MocSourceStripRemeshStatus.INVALID_INPUT
  assert 'preserve the base-strip source prefix' in rejected_prefix.message

  boolean_pressure = (*minus_pressures, True)
  rejected_boolean = source_strip_module.remesh_source_strip_frontier(
    base_strip,
    extension.plus_source_states[-1],
    extension.minus_source_states,
    extension.frontier,
    plus_source_total_pressure_Pa=new_plus_pressure,
    minus_source_total_pressure_Pa=boolean_pressure,
  )
  assert rejected_boolean.status is MocSourceStripRemeshStatus.INVALID_INPUT
####


@pytest.mark.parametrize('mach', (1.9, 2.0))
def test_centerline_reflected_caustic_refinement_stays_a_rejected_open_seed(
  mach: float,
) -> None:
  event_points = []
  angle_jumps = []
  mach_jumps = []
  pressure_jumps = []
  bridge_pressure_losses = []
  for count in (8, 16, 32, 64):
    exit_state, ambient, reflected = _reflected_boundary_fixture(mach, count)
    extension = extend_source_characteristic_strip_centerline_reflection(
      reflected.centerline_states,
      reflected.boundary_states,
      exit_state.total_pressure_Pa,
      ambient.pressure_Pa,
      additional_sample_count=1,
    )

    assert extension.status is MocSourceStripContinuationStatus.STRIP_FAILURE
    assert extension.remesh is not None
    assert extension.remesh.status is (
      MocSourceStripRemeshStatus.CAUSTIC_REQUIRES_NEW_FAMILY
    )
    event = extension.remesh.caustic_event
    assert event is not None
    assert event.detected
    assert event.caustic_point_m is not None
    assert event.crossing_edge_indices == ((1, 3),)
    seed = build_caustic_shock_seed(event, exit_state.total_pressure_Pa)
    assert seed.status is MocSourceStripCausticSeedStatus.CONVERGED_ONE_SIDED_SEED
    assert seed.shock_state_solved is False
    assert seed.physical_closure_verified is False
    assert seed.chain_promotion_blocked is True
    assert seed.flow_angle_jump_rad is not None
    assert seed.static_pressure_jump_Pa is not None
    assert all(edge.state is not None for edge in seed.edge_states)
    assert all(edge.family is CharacteristicFamily.MINUS for edge in seed.edge_states)

    shock_resolution = resolve_caustic_shock_seed(seed)
    assert shock_resolution.status is (
      MocCausticShockResolutionStatus.NO_ENTROPY_ADMISSIBLE_CANDIDATE
    )
    assert shock_resolution.physical_closure_verified is False
    assert shock_resolution.chain_promotion_blocked is True

    opposite_state = seed.edge_states[1].state
    assert opposite_state is not None
    bridge = solve_caustic_shock_bridge(
      seed,
      CharacteristicFamily.PLUS,
      opposite_state.k_plus,
      upstream_edge_index=0,
    )
    assert bridge.status is MocCausticShockBridgeStatus.CONVERGED_LOCAL_COMPATIBILITY
    assert bridge.entropy_admissible
    assert bridge.compression is not None
    assert bridge.compression.total_pressure_ratio is not None
    assert 0.0 < bridge.compression.total_pressure_ratio < 1.0
    assert bridge.shock_curve_verified is False
    assert bridge.physical_closure_verified is False
    assert bridge.chain_promotion_blocked is True
    bridge_pressure_losses.append(
      1.0 - bridge.compression.total_pressure_ratio
    )

    first_state = seed.edge_states[0].state
    second_state = seed.edge_states[1].state
    assert first_state is not None and second_state is not None
    event_points.append(event.caustic_point_m)
    angle_jumps.append(seed.flow_angle_jump_rad)
    mach_jumps.append(abs(second_state.mach - first_state.mach))
    pressure_jumps.append(seed.static_pressure_jump_Pa)
  ####

  axial_changes = tuple(
    event_points[index][0] - event_points[index + 1][0]
    for index in range(len(event_points) - 1)
  )
  radial_changes = tuple(
    event_points[index + 1][1] - event_points[index][1]
    for index in range(len(event_points) - 1)
  )
  assert all(change > 0.0 for change in (*axial_changes, *radial_changes))
  assert all(
    0.45 < finer / coarser < 0.55
    for changes in (axial_changes, radial_changes)
    for coarser, finer in zip(changes[:-1], changes[1:], strict=True)
  )
  for jumps in (angle_jumps, mach_jumps, pressure_jumps):
    assert all(
      0.4 < finer / coarser < 0.55
      for coarser, finer in zip(jumps[:-1], jumps[1:], strict=True)
    )
  ####
  assert all(loss > 0.0 for loss in bridge_pressure_losses)
  assert all(
    0.10 < finer / coarser < 0.16
    for coarser, finer in zip(
      bridge_pressure_losses[:-1],
      bridge_pressure_losses[1:],
      strict=True,
    )
  )
####


def test_centerline_reflection_boundary_failure_retains_longest_valid_prefix(
  monkeypatch: pytest.MonkeyPatch,
) -> None:
  exit_state, ambient, reflected = _reflected_boundary_fixture()
  original_solver = source_strip_module.solve_ambient_pressure_free_boundary_point
  call_count = 0

  def fail_on_second_boundary_step(*args, **kwargs):
    nonlocal call_count
    call_count += 1
    result = original_solver(*args, **kwargs)
    if call_count == 2:
      return replace(
        result,
        status=MocPrimitiveStatus.OUTSIDE_DOMAIN,
        state=None,
        point_m=None,
        message='forced boundary failure for prefix-retention test',
      )
    ####
    return result
  ####

  monkeypatch.setattr(
    source_strip_module,
    'solve_ambient_pressure_free_boundary_point',
    fail_on_second_boundary_step,
  )

  result = extend_source_characteristic_strip_centerline_reflection(
    reflected.centerline_states,
    reflected.boundary_states,
    exit_state.total_pressure_Pa,
    ambient.pressure_Pa,
    additional_sample_count=2,
  )

  assert result.status is MocSourceStripContinuationStatus.BOUNDARY_FAILURE
  assert result.added_sample_count == 1
  assert result.last_converged_strip is not None
  assert result.last_converged_strip.source_window_count == 9
  assert result.frontier is not None
  assert result.frontier.source_index == 9
  assert result.remesh is not None
  assert result.remesh.source_index == 9
  assert 'forced boundary failure' in result.message
####
