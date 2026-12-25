from __future__ import annotations

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc import (
  CharacteristicFamily,
  CharacteristicState,
  MocBoundedUpstreamFieldSource,
  MocCellClosureStatus,
  MocChainBoundaryKind,
  MocChainBoundarySample,
  MocChainCell,
  MocCausticBridgeSide,
  MocCausticBridgeStatus,
  MocCausticFamilyBandStatus,
  MocCausticUpstreamContinuationPlannerResult,
  MocCausticUpstreamContinuationStatus,
  MocChainTerminationReason,
  MocChainGeometryFidelity,
  MocCharacteristicCell,
  build_caustic_upstream_bridge,
  centerline_characteristic_point,
  extend_source_characteristic_strip_centerline_reflection,
  plan_caustic_upstream_bridge_chain,
  plan_caustic_upstream_bridge_invariant_chain,
  plan_caustic_upstream_continuation,
  prandtl_meyer_angle_rad,
  restart_characteristic_family_from_caustic,
  sample_caustic_upstream_bridge,
  solve_attached_compression_to_turn,
  solve_caustic_upstream_continuation,
  solve_marched_attached_shock_from_caustic_upstream_bridge,
  solve_marched_attached_shock_from_caustic_upstream_bridge_with_invariant_boundary,
  solve_reflected_free_boundary,
  solve_underexpanded_expansion_fan,
  assemble_source_characteristic_strip,
  build_caustic_shock_seed,
  interior_characteristic_point,
)
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)


def _caustic_bridge_fixture(characteristic_count: int = 8):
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
  reflected = solve_reflected_free_boundary(fan, exit_state, ambient)
  old_family = assemble_source_characteristic_strip(
    reflected.centerline_states,
    reflected.boundary_states,
    exit_state.total_pressure_Pa,
  )
  extension = extend_source_characteristic_strip_centerline_reflection(
    reflected.centerline_states,
    reflected.boundary_states,
    exit_state.total_pressure_Pa,
    ambient.pressure_Pa,
    additional_sample_count=1,
  )
  assert extension.remesh is not None
  assert extension.remesh.caustic_event is not None
  seed = build_caustic_shock_seed(
    extension.remesh.caustic_event,
    exit_state.total_pressure_Pa,
  )
  restart = restart_characteristic_family_from_caustic(
    seed,
    exit_state.total_pressure_Pa,
    ambient.pressure_Pa,
    anchor_edge_index=0,
    sample_count=6,
  )
  assert restart.family_band is not None
  assert restart.family_band.status is MocCausticFamilyBandStatus.CONVERGED_OPEN_BAND
  return old_family, restart.family_band, seed
####


def _planner_seed_cell() -> MocChainCell:
  mesh = (
    MocCharacteristicCell(
      cell_index=0,
      cell_kind='synthetic-planner-seed-lower',
      vertices_xr_m=((0.2, 0.0), (0.5, 0.0), (0.5, 0.2)),
      centerline_indices=(0, 1),
      boundary_indices=(0,),
    ),
    MocCharacteristicCell(
      cell_index=1,
      cell_kind='synthetic-planner-seed-upper',
      vertices_xr_m=((0.2, 0.0), (0.5, 0.2), (0.2, 0.2)),
      centerline_indices=(0, 1),
      boundary_indices=(0,),
    ),
  )
  boundary = tuple(
    MocChainBoundarySample(
      state=CharacteristicState(
        x_m=0.5 + index * 0.1,
        y_m=0.0,
        theta_rad=0.0,
        mach=2.0,
        gamma=1.4,
      ),
      total_pressure_Pa=100000.0,
    )
    for index in range(3)
  )
  return MocChainCell(
    cell_index=1,
    start_x_m=0.2,
    end_x_m=0.5,
    mesh=mesh,
    geometry_fidelity=MocChainGeometryFidelity.RESOLVED_PLANAR_MOC,
    physical_closure=MocCellClosureStatus.CLOSED,
    diagnostics={'fixture': 'synthetic-planner-contract-seed'},
    continuation_boundary=boundary,
    continuation_boundary_kind=MocChainBoundaryKind.CENTERLINE_TRACE,
  )
####


@pytest.mark.parametrize('characteristic_count', (8, 16, 32, 64))
def test_reflected_caustic_restart_covers_source_derived_c_minus_trace(
  characteristic_count: int,
) -> None:
  old_family, restarted_family, seed = _caustic_bridge_fixture(
    characteristic_count
  )
  assert seed.event.caustic_point_m is not None
  anchor = seed.edge_states[0]
  assert anchor.state is not None
  assert anchor.point_m == seed.event.caustic_point_m
  caustic_point = seed.event.caustic_point_m
  assert old_family.state_at(caustic_point) is None
  assert restarted_family.state_at(caustic_point) is not None

  c_minus_trace = centerline_characteristic_point(
    anchor.state,
    CharacteristicFamily.MINUS,
  )
  assert c_minus_trace.converged
  assert c_minus_trace.point_m is not None
  restarted_axis_state = restarted_family.centerline_states[0]
  assert (restarted_axis_state.x_m, restarted_axis_state.y_m) == pytest.approx(
    c_minus_trace.point_m,
    abs=1.0e-10,
  )
  traced_path = tuple(
    (
      caustic_point[0]
      + fraction * (c_minus_trace.point_m[0] - caustic_point[0]),
      caustic_point[1]
      + fraction * (c_minus_trace.point_m[1] - caustic_point[1]),
    )
    for fraction in (index / 32.0 for index in range(33))
  )
  bridge = build_caustic_upstream_bridge(old_family, restarted_family)
  coverage = sample_caustic_upstream_bridge(
    bridge,
    traced_path,
  )

  assert coverage.status is MocCausticBridgeStatus.CONVERGED_BOUNDED_PATH
  assert coverage.sampled_count == len(traced_path)
  assert coverage.first_missing_sample_index is None
  assert all(sample.side is MocCausticBridgeSide.RESTARTED_FAMILY for sample in coverage.samples)
  assert all(not sample.old_family_available for sample in coverage.samples)
  assert all(sample.restarted_family_available for sample in coverage.samples)
  assert restarted_family.physical_closure_verified is False
  assert restarted_family.chain_promotion_blocked
####


@pytest.mark.parametrize('characteristic_count', (8, 16, 32, 64))
def test_caustic_restart_has_no_independent_forward_cplus_anchor_support(
  characteristic_count: int,
) -> None:
  old_family, restarted_family, seed = _caustic_bridge_fixture(
    characteristic_count
  )
  assert seed.event.caustic_point_m is not None

  for edge in seed.edge_states:
    assert edge.state is not None
    upstream_results = tuple(
      interior_characteristic_point(source, edge.state)
      for source in old_family.plus_source_states
    )
    assert all(not result.converged for result in upstream_results)

    # Restart centerline states are generated by reflecting this same
    # one-sided caustic anchor. Their first valid C+ intersection is well
    # downstream of the anchor, so it cannot close the missing source seam.
    restart_results = tuple(
      interior_characteristic_point(source, edge.state)
      for source in restarted_family.centerline_states
    )
    valid = tuple(
      (result, index)
      for index, result in enumerate(restart_results)
      if result.converged and result.point_m is not None
    )
    assert valid
    nearest, source_index = min(
      valid,
      key=lambda item: (
        (item[0].point_m[0] - seed.event.caustic_point_m[0]) ** 2
        + (item[0].point_m[1] - seed.event.caustic_point_m[1]) ** 2
      ),
    )
    assert source_index == 0
    assert nearest.point_m is not None
    distance_from_caustic = (
      (nearest.point_m[0] - seed.event.caustic_point_m[0]) ** 2
      + (nearest.point_m[1] - seed.event.caustic_point_m[1]) ** 2
    ) ** 0.5
    assert distance_from_caustic > 0.18
  ####
####


def test_caustic_bridge_accepts_unique_restarted_family_coverage() -> None:
  old_family, restarted_family, _seed = _caustic_bridge_fixture()
  bridge = build_caustic_upstream_bridge(old_family, restarted_family)

  points = tuple(
    (state.x_m, state.y_m)
    for state in restarted_family.boundary_states[:4]
  )
  result = sample_caustic_upstream_bridge(bridge, points)

  assert result.status is MocCausticBridgeStatus.CONVERGED_BOUNDED_PATH
  assert result.converged
  assert result.sampled_count == 4
  assert result.first_missing_sample_index is None
  assert result.first_ambiguous_sample_index is None
  assert result.side_transition_indices == ()
  assert all(sample.side is MocCausticBridgeSide.RESTARTED_FAMILY for sample in result.samples)
  assert all(not sample.old_family_available for sample in result.samples)
  assert all(sample.restarted_family_available for sample in result.samples)
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
####


def test_caustic_continuation_requires_an_explicit_one_sided_branch() -> None:
  old_family, _restarted_family, seed = _caustic_bridge_fixture()

  result = solve_caustic_upstream_continuation(
    old_family,
    seed,
    old_family.total_pressure_Pa,
    101325.0,
    sample_count=6,
  )

  assert result.status is MocCausticUpstreamContinuationStatus.BRANCH_SELECTION_REQUIRED
  assert result.converged is False
  assert result.seam_verified is False
  assert result.bridge is None
  assert len(result.restart_results) == 2
  assert all(restart.converged for restart in result.restart_results)
  assert all(
    restart.caustic_handoff_verified for restart in result.restart_results
  )
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  assert result.as_chain_termination_decision().reason is (
    MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
  )
####


def test_caustic_continuation_builds_exact_selected_branch_seam() -> None:
  old_family, _restarted_family, seed = _caustic_bridge_fixture()

  result = solve_caustic_upstream_continuation(
    old_family,
    seed,
    old_family.total_pressure_Pa,
    101325.0,
    anchor_edge_index=0,
    sample_count=6,
  )

  assert result.status is (
    MocCausticUpstreamContinuationStatus.CONVERGED_BOUNDED_CONTINUATION
  )
  assert result.converged
  assert result.seam_verified
  assert result.state_sampling_available
  assert result.selected_anchor_edge_index == 0
  assert result.bridge is not None
  assert result.event_point_m is not None
  assert result.state_at(result.event_point_m) is not None
  assert result.static_pressure_at(result.event_point_m) is not None
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  assert result.as_chain_termination_decision().reason is (
    MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
  )
####


def test_caustic_continuation_planner_audits_and_retains_nonphysical_stop() -> None:
  old_family, _restarted_family, seed = _caustic_bridge_fixture()

  planner = plan_caustic_upstream_continuation(
    old_family,
    seed,
    old_family.total_pressure_Pa,
    101325.0,
    anchor_edge_index=0,
    sample_count=6,
  )

  assert isinstance(planner, MocCausticUpstreamContinuationPlannerResult)
  assert planner.planner_kind.value == 'upstream-coupled-research'
  assert planner.branch_audit_verified
  assert planner.branch_audit.status is (
    MocCausticUpstreamContinuationStatus.BRANCH_SELECTION_REQUIRED
  )
  assert planner.resolved
  assert planner.continuation.selected_anchor_edge_index == 0
  assert planner.continuation.seam_verified
  assert planner.termination.reason is MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
  assert planner.termination.physical_termination is False
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
  assert planner.diagnostics['chain_cell_appended'] is False
  assert planner.as_report()['branch_audit_verified'] is True
####


def test_caustic_continuation_planner_requires_branch_before_bridge() -> None:
  old_family, _restarted_family, seed = _caustic_bridge_fixture()

  planner = plan_caustic_upstream_continuation(
    old_family,
    seed,
    old_family.total_pressure_Pa,
    101325.0,
    sample_count=6,
  )

  assert planner.continuation is planner.branch_audit
  assert planner.branch_audit_verified
  assert planner.resolved is False
  assert planner.continuation.bridge is None
  assert planner.termination.reason is MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
  assert planner.diagnostics['selected_anchor_edge_index'] is None
####


def test_caustic_continuation_does_not_hide_an_invalid_side_selector() -> None:
  old_family, _restarted_family, seed = _caustic_bridge_fixture()

  result = solve_caustic_upstream_continuation(
    old_family,
    seed,
    old_family.total_pressure_Pa,
    101325.0,
    anchor_edge_index=0,
    sample_count=6,
    side_at=lambda _point: MocCausticBridgeSide.OLD_FAMILY,
  )

  assert result.status is MocCausticUpstreamContinuationStatus.SEAM_FAILURE
  assert result.converged is False
  assert result.seam_verified is False
  assert result.bridge is not None
  assert result.state_sampling_available is False
  assert result.chain_promotion_blocked
####


def test_caustic_bridge_preserves_a_gap_between_one_sided_fields() -> None:
  old_family, restarted_family, _seed = _caustic_bridge_fixture()
  bridge = build_caustic_upstream_bridge(old_family, restarted_family)
  assert restarted_family.anchor_point_m is not None

  result = sample_caustic_upstream_bridge(
    bridge,
    (
      restarted_family.anchor_point_m,
      (0.675, 0.052),
      (0.680, 0.050),
    ),
  )

  assert result.status is MocCausticBridgeStatus.DOMAIN_GAP
  assert result.converged is False
  assert result.sampled_count == 2
  assert result.first_missing_sample_index == 2
  assert result.last_valid_point_m == (0.675, 0.052)
  assert 'extrapolation' in result.message
####


def test_caustic_bridge_selected_side_never_falls_back() -> None:
  old_family, restarted_family, _seed = _caustic_bridge_fixture()
  bridge = build_caustic_upstream_bridge(
    old_family,
    restarted_family,
    side_at=lambda _point: MocCausticBridgeSide.OLD_FAMILY,
  )
  assert restarted_family.anchor_point_m is not None

  result = sample_caustic_upstream_bridge(
    bridge,
    (restarted_family.anchor_point_m,),
  )

  assert result.status is MocCausticBridgeStatus.SELECTED_SIDE_DOMAIN_GAP
  assert result.first_missing_sample_index == 0
  assert result.sampled_count == 0
  assert bridge.state_at(restarted_family.anchor_point_m) is None
####


def test_caustic_bridge_adapts_to_bounded_chain_source_without_extrapolation() -> None:
  old_family, restarted_family, _seed = _caustic_bridge_fixture()
  bridge = build_caustic_upstream_bridge(old_family, restarted_family)
  assert restarted_family.anchor_point_m is not None

  source = MocBoundedUpstreamFieldSource.from_caustic_upstream_bridge(
    bridge,
    sample_position_tolerance_m=1.0e-3,
    preferred_start_point_m=restarted_family.anchor_point_m,
  )
  old_point = old_family.cells[0].vertices_xr_m[0]
  restarted_point = restarted_family.cells[0].vertices_xr_m[0]

  assert source.model == 'bounded-caustic-upstream-bridge'
  assert source.upstream_coupling_verified is False
  assert source.preferred_start_point_m == restarted_family.anchor_point_m
  assert source.domain_x_extent_m is not None
  assert source.domain_y_extent_m is not None
  assert source.state_at(old_point) == bridge.state_at(
    old_point,
    position_tolerance_m=1.0e-3,
  )
  assert source.state_at(restarted_point) == bridge.state_at(
    restarted_point,
    position_tolerance_m=1.0e-3,
  )
  assert source.static_pressure_at(old_point) == bridge.static_pressure_at(
    old_point,
    position_tolerance_m=1.0e-3,
  )
  assert source.static_pressure_at(restarted_point) == bridge.static_pressure_at(
    restarted_point,
    position_tolerance_m=1.0e-3,
  )
  assert source.state_at((0.680, 0.050)) is None
  assert source.static_pressure_at((0.680, 0.050)) is None
  assert source.as_report() == {
    'model': 'bounded-caustic-upstream-bridge',
    'state_sampling_available': True,
    'upstream_coupling_verified': False,
    'domain_x_extent_m': source.domain_x_extent_m,
    'domain_y_extent_m': source.domain_y_extent_m,
    'extrapolation_allowed': False,
    'preferred_start_point_m': restarted_family.anchor_point_m,
  }
####


def test_caustic_bridge_shock_and_planner_keep_open_seam_nonpromotable() -> None:
  old_family, restarted_family, _seed = _caustic_bridge_fixture()
  bridge = build_caustic_upstream_bridge(old_family, restarted_family)
  start = (
    0.5 * (restarted_family.input_edge_points_m[0][0] + restarted_family.input_edge_points_m[1][0]),
    0.5 * (restarted_family.input_edge_points_m[0][1] + restarted_family.input_edge_points_m[1][1]),
  )

  def inward_downstream_angle(
    _index: int,
    point: tuple[float, float],
  ) -> float:
    return -0.12 * max(0.0, min(1.0, point[1] / start[1]))
  ####

  shock = solve_marched_attached_shock_from_caustic_upstream_bridge(
    bridge,
    start,
    downstream_flow_angle_at=inward_downstream_angle,
    sample_count=9,
    shock_angle_tolerance_rad=0.2,
    allow_negative_turn=True,
  )

  assert shock.shock.subsonic_terminal_required
  assert shock.coupling.status is MocCausticBridgeStatus.CONVERGED_BOUNDED_PATH
  assert shock.upstream_coupling_verified
  assert shock.physical_closure_verified is False
  assert shock.chain_promotion_blocked

  current = _planner_seed_cell()
  planner = plan_caustic_upstream_bridge_chain(
    current,
    bridge,
    start_point_m=start,
    end_x_m=1.4,
    downstream_flow_angle_at=inward_downstream_angle,
    sample_count=9,
    shock_angle_tolerance_rad=0.2,
    allow_negative_turn=True,
  )

  assert planner.planner_kind.value == 'upstream-coupled-research'
  assert planner.production_claim_allowed is False
  assert planner.chain.status.value == 'solver-terminated'
  assert planner.chain.termination_reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert planner.chain.physical_termination is False
  assert planner.chain.cell_count == 1
  assert len(planner.steps) == 1
  assert planner.steps[0].incoming_handoff_sample_count == len(
    current.continuation_boundary
  )
  assert planner.chain.diagnostics['bridge_status'] == (
    MocCausticBridgeStatus.CONVERGED_BOUNDED_PATH.value
  )
  assert planner.chain.diagnostics['physical_closure_verified'] is False
####


def test_caustic_bridge_reports_the_first_candidate_point_beyond_the_seam() -> None:
  old_family, restarted_family, _seed = _caustic_bridge_fixture()
  bridge = build_caustic_upstream_bridge(old_family, restarted_family)
  start = old_family.minus_source_states[-1]

  def inward_downstream_angle(
    _index: int,
    point: tuple[float, float],
  ) -> float:
    state = bridge.state_at(point)
    assert state is not None
    return state.theta_rad - 0.03
  ####

  result = solve_marched_attached_shock_from_caustic_upstream_bridge(
    bridge,
    (start.x_m, start.y_m),
    downstream_flow_angle_at=inward_downstream_angle,
    sample_count=17,
    shock_angle_tolerance_rad=0.2,
    allow_negative_turn=True,
  )

  assert result.shock.status.value == 'upstream_field_failure'
  assert result.shock.sample_count == 1
  assert result.shock.failed_sample_index == 1
  assert result.shock.failed_point_m is not None
  assert result.coupling.status is MocCausticBridgeStatus.DOMAIN_GAP
  assert result.coupling.sampled_count == 1
  assert result.coupling.first_missing_sample_index == 1
  assert result.coupling.first_missing_point_m == result.shock.failed_point_m
  assert result.coupling.first_missing_point_m is not None
  assert result.coupling.first_missing_point_m[0] > start.x_m
  assert result.coupling.first_missing_point_m[1] < start.y_m
  assert result.upstream_coupling_verified is False
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
####


def test_caustic_bridge_invariant_api_preserves_bounded_stop_and_handoff() -> None:
  old_family, restarted_family, _seed = _caustic_bridge_fixture()
  bridge = build_caustic_upstream_bridge(old_family, restarted_family)
  assert restarted_family.anchor_point_m is not None
  upstream_state = bridge.state_at(restarted_family.anchor_point_m)
  upstream_pressure = bridge.static_pressure_at(restarted_family.anchor_point_m)
  assert upstream_state is not None
  assert upstream_pressure is not None
  compression = solve_attached_compression_to_turn(
    upstream_mach=upstream_state.mach,
    gamma=upstream_state.gamma,
    upstream_pressure_Pa=upstream_pressure,
    target_turn_rad=0.03,
  )
  assert compression.converged
  assert compression.downstream_mach is not None
  downstream_angle = upstream_state.theta_rad - 0.03
  target_invariant = downstream_angle - prandtl_meyer_angle_rad(
    compression.downstream_mach,
    upstream_state.gamma,
  )

  shock = solve_marched_attached_shock_from_caustic_upstream_bridge_with_invariant_boundary(
    bridge,
    restarted_family.anchor_point_m,
    CharacteristicFamily.PLUS,
    lambda _index, _point: target_invariant,
    sample_count=9,
    allow_negative_turn=True,
  )

  assert shock.shock.status.value == 'upstream_field_failure'
  assert shock.coupling.status is MocCausticBridgeStatus.DOMAIN_GAP
  assert shock.coupling.first_missing_sample_index == 1
  assert shock.upstream_coupling_verified is False
  assert shock.physical_closure_verified is False
  assert shock.chain_promotion_blocked

  current = _planner_seed_cell()
  planner = plan_caustic_upstream_bridge_invariant_chain(
    current,
    bridge,
    start_point_m=restarted_family.anchor_point_m,
    end_x_m=1.4,
    downstream_invariant_family=CharacteristicFamily.PLUS,
    downstream_invariant_at=lambda _index, _point: target_invariant,
    sample_count=9,
    allow_negative_turn=True,
  )

  assert planner.planner_kind.value == 'upstream-coupled-research'
  assert planner.production_claim_allowed is False
  assert planner.chain.termination_reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert planner.chain.cell_count == 1
  assert len(planner.steps) == 1
  assert planner.steps[0].incoming_handoff_sample_count == len(
    current.continuation_boundary
  )
  assert planner.chain.diagnostics['bridge_status'] == (
    MocCausticBridgeStatus.DOMAIN_GAP.value
  )
####
