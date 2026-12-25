from __future__ import annotations

from dataclasses import replace

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc import (
  CharacteristicFamily,
  CharacteristicState,
  MocCellClosureStatus,
  MocCausticBridgeSide,
  MocCausticBridgeStatus,
  MocCausticShockRemeshStatus,
  MocFreeBoundaryShockStatus,
  MocChainBoundarySample,
  MocChainBoundaryKind,
  MocChainCell,
  MocChainGeometryFidelity,
  MocCharacteristicCell,
  MocChainPlannerKind,
  MocChainTerminationReason,
  plan_caustic_shock_remesh_chain,
  plan_caustic_shock_remesh_chain_from_upstream_bridge,
  assemble_source_characteristic_strip,
  build_caustic_upstream_bridge,
  build_caustic_shock_seed,
  extend_source_characteristic_strip_centerline_reflection,
  prepare_caustic_shock_remesh,
  restart_characteristic_family_from_caustic,
  solve_caustic_shock_remesh,
  solve_caustic_shock_remesh_from_upstream_bridge,
  solve_reflected_free_boundary,
  solve_underexpanded_expansion_fan,
)
from exhaust_plume.models.moc.compression import solve_attached_compression_to_turn
from exhaust_plume.models.moc.primitives import prandtl_meyer_angle_rad
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.validation.moc_measurements import (
  MocCausticRemeshMeasurementStatus,
  MocCausticRemeshObservation,
  measure_moc_caustic_remesh,
)


def _fixture():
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
    characteristic_count=8,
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
  return seed, old_family, restart.family_band
####


def _planner_contract_seed_cell() -> MocChainCell:
  """Return an explicit synthetic seed for planner control-flow tests.

  The test exercises remesh handoff contracts, not a solver-produced closed
  physical cell. Keep this fixture's provenance attached to the cell so it
  cannot be mistaken for physical-source or validation evidence.
  """

  mesh = (
    MocCharacteristicCell(
      cell_index=0,
      cell_kind='synthetic-planner-contract-lower',
      vertices_xr_m=((0.2, 0.0), (0.5, 0.0), (0.5, 0.2)),
      centerline_indices=(0, 1),
      boundary_indices=(0,),
    ),
    MocCharacteristicCell(
      cell_index=1,
      cell_kind='synthetic-planner-contract-upper',
      vertices_xr_m=((0.2, 0.0), (0.5, 0.2), (0.2, 0.2)),
      centerline_indices=(0, 1),
      boundary_indices=(0,),
    ),
  )
  handoff = tuple(
    MocChainBoundarySample(
      state=CharacteristicState(
        x_m=0.5 + 0.05 * index,
        y_m=0.15 - 0.05 * index,
        theta_rad=0.05,
        mach=2.0,
        gamma=1.4,
      ),
      total_pressure_Pa=1.0e6,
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
    diagnostics={
      'fixture': 'synthetic-planner-contract-seed',
      'physical_source_evidence': False,
      'physical_closure_claim': False,
    },
    continuation_boundary=handoff,
    continuation_boundary_kind=MocChainBoundaryKind.POST_SHOCK_FIELD_PERIMETER,
  )
####


def test_caustic_remesh_preserves_unreachable_invariant_stop() -> None:
  seed, _old_family, restarted_family = _fixture()
  assert seed.edge_states[1].state is not None
  target = seed.edge_states[1].state.k_plus
  prepared = prepare_caustic_shock_remesh(
    seed,
    CharacteristicFamily.PLUS,
    target,
    upstream_edge_index=0,
  )
  assert prepared.request is not None
  request = prepared.request
  assert request.local_bridge.downstream_state is not None
  assert restarted_family.anchor_point_m is not None
  current = _planner_contract_seed_cell()

  def upstream_state_at(point: tuple[float, float]) -> CharacteristicState:
    if point == request.event_point_m:
      return request.upstream_state
    ####
    return CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=request.upstream_state.theta_rad,
      mach=request.upstream_state.mach,
      gamma=request.upstream_state.gamma,
    )
  ####

  def invariant_law(_index: int, point: tuple[float, float]) -> float:
    desired_angle = request.local_bridge.downstream_state.theta_rad * max(
      0.0,
      min(1.0, point[1] / request.event_point_m[1]),
    )
    return desired_angle - prandtl_meyer_angle_rad(
      solve_attached_compression_to_turn(
        upstream_mach=request.upstream_state.mach,
        gamma=request.upstream_state.gamma,
        upstream_pressure_Pa=request.upstream_static_pressure_Pa,
        target_turn_rad=desired_angle - request.upstream_state.theta_rad,
      ).downstream_mach,
      request.upstream_state.gamma,
    )
  ####
  result = solve_caustic_shock_remesh(
    request,
    upstream_state_at,
    lambda _point: request.upstream_static_pressure_Pa,
    current.continuation_boundary,
    downstream_invariant_at=invariant_law,
    target_centerline_y_m=0.0,
    sample_count=9,
    shock_angle_tolerance_rad=0.2,
    allow_negative_turn=True,
  )

  assert result.status is MocCausticShockRemeshStatus.INVARIANT_BOUNDARY_FAILURE
  assert result.shock is not None
  assert result.shock.status is MocFreeBoundaryShockStatus.INVARIANT_BOUNDARY_FAILURE
  assert 'target_turn_rad must be finite and non-negative' in result.shock.message
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  decision = result.as_chain_termination_decision()
  assert decision.physical_termination is False
  assert result.as_report()['downstream_field_state_sampling_available'] is False
####


def test_caustic_remesh_rejects_a_changed_event_state() -> None:
  seed, _old_family, _restarted_family = _fixture()
  assert seed.edge_states[1].state is not None
  target = seed.edge_states[1].state.k_plus
  prepared = prepare_caustic_shock_remesh(
    seed,
    CharacteristicFamily.PLUS,
    target,
    upstream_edge_index=0,
  )
  assert prepared.request is not None
  request = prepared.request
  handoff = tuple(
    MocChainBoundarySample(
      state=CharacteristicState(0.5 + 0.01 * index, 0.0, 0.0, 2.0, 1.4),
      total_pressure_Pa=100000.0,
    )
    for index in range(3)
  )
  changed = CharacteristicState(
    x_m=request.upstream_state.x_m,
    y_m=request.upstream_state.y_m,
    theta_rad=request.upstream_state.theta_rad + 0.01,
    mach=request.upstream_state.mach,
    gamma=request.upstream_state.gamma,
  )
  result = solve_caustic_shock_remesh(
    request,
    lambda _point: changed,
    lambda _point: request.upstream_static_pressure_Pa,
    handoff,
  )

  assert result.status is MocCausticShockRemeshStatus.EVENT_SEAM_FAILURE
  assert result.remesh_seam_verified is False
  assert result.as_chain_termination_decision().reason is MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
####


def test_caustic_remesh_uses_the_bounded_old_restarted_family_bridge() -> None:
  seed, old_family, _restarted_family = _fixture()
  assert seed.edge_states[1].state is not None
  restart = restart_characteristic_family_from_caustic(
    seed,
    2.0e6,
    101325.0,
    anchor_edge_index=0,
    sample_count=6,
  )
  assert restart.family_band is not None
  bridge = build_caustic_upstream_bridge(
    old_family,
    restart.family_band,
    side_at=lambda _point: MocCausticBridgeSide.RESTARTED_FAMILY,
  )
  prepared = prepare_caustic_shock_remesh(
    seed,
    CharacteristicFamily.PLUS,
    seed.edge_states[1].state.k_plus,
    upstream_edge_index=0,
  )
  assert prepared.request is not None
  request = prepared.request
  current = _planner_contract_seed_cell()

  result = solve_caustic_shock_remesh_from_upstream_bridge(
    request,
    bridge,
    current.continuation_boundary,
    downstream_invariant_at=lambda _index, _point: request.downstream_invariant_target,
    target_centerline_y_m=0.0,
    sample_count=9,
    shock_angle_tolerance_rad=0.2,
    allow_negative_turn=True,
  )

  assert result.status is MocCausticShockRemeshStatus.UPSTREAM_FIELD_FAILURE
  assert result.upstream_bridge_verified is False
  assert result.upstream_bridge_audit is not None
  assert result.upstream_bridge_audit.status is MocCausticBridgeStatus.DOMAIN_GAP
  assert result.upstream_bridge_audit.sampled_count == 1
  assert result.upstream_bridge_audit.first_missing_sample_index == 1
  assert result.shock is not None
  assert result.shock.failed_sample_index == 1
  assert result.upstream_bridge_audit.first_missing_point_m == result.shock.failed_point_m
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked

  measurement = measure_moc_caustic_remesh(
    MocCausticRemeshObservation(
      remesh_result=result,
      upstream_bridge=bridge,
      incoming_handoff=current.continuation_boundary,
    ),
  )
  assert measurement.status is MocCausticRemeshMeasurementStatus.UPSTREAM_FAILURE
  assert measurement.upstream_bridge_verified is False
  assert measurement.incoming_handoff_verified is False
  assert measurement.first_missing_sample_index == 1
  assert measurement.first_missing_point_m == result.shock.failed_point_m

  planner = plan_caustic_shock_remesh_chain_from_upstream_bridge(
    current,
    request,
    bridge,
    downstream_invariant_at=lambda _index, _point: request.downstream_invariant_target,
    target_centerline_y_m=0.0,
    sample_count=9,
    shock_angle_tolerance_rad=0.2,
    allow_negative_turn=True,
  )
  assert planner.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert planner.production_claim_allowed is False
  assert planner.chain.cell_count == 1
  assert planner.chain.physical_termination is False
  assert planner.chain.termination_reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert planner.diagnostics['strict_bridge_required'] is True
  assert planner.chain.diagnostics['remesh_report']['upstream_bridge_audit']['status'] == (
    MocCausticBridgeStatus.DOMAIN_GAP.value
  )
####


def test_exact_positive_angle_caustic_remesh_allows_signed_centerline_turn() -> None:
  seed, old_family, restarted_family = _fixture()
  assert seed.edge_states[1].state is not None
  prepared = prepare_caustic_shock_remesh(
    seed,
    CharacteristicFamily.PLUS,
    seed.edge_states[1].state.k_plus,
    upstream_edge_index=0,
  )
  assert prepared.request is not None
  request = prepared.request
  assert request.upstream_state.theta_rad > 0.0

  bridge = build_caustic_upstream_bridge(
    old_family,
    restarted_family,
    side_at=lambda _point: MocCausticBridgeSide.RESTARTED_FAMILY,
  )
  incoming_handoff = tuple(
    MocChainBoundarySample(state, old_family.total_pressure_Pa)
    for state in old_family.plus_source_states[:3]
  )
  assert len(incoming_handoff) == 3

  default = solve_caustic_shock_remesh_from_upstream_bridge(
    request,
    bridge,
    incoming_handoff,
    downstream_invariant_at=lambda _index, _point: request.downstream_invariant_target,
    sample_count=9,
    shock_angle_tolerance_rad=0.2,
  )
  signed = solve_caustic_shock_remesh_from_upstream_bridge(
    request,
    bridge,
    incoming_handoff,
    downstream_invariant_at=lambda _index, _point: request.downstream_invariant_target,
    sample_count=9,
    shock_angle_tolerance_rad=0.2,
    allow_negative_turn=True,
  )

  assert default.status is MocCausticShockRemeshStatus.SHOCK_CURVE_FAILURE
  assert default.shock is not None
  assert default.shock.failed_sample_index == 0
  assert 'does not travel toward the centerline' in default.shock.message

  assert signed.status is MocCausticShockRemeshStatus.UPSTREAM_FIELD_FAILURE
  assert signed.shock is not None
  assert signed.shock.status is MocFreeBoundaryShockStatus.UPSTREAM_FIELD_FAILURE
  assert signed.shock.failed_sample_index == 1
  assert len(signed.shock.shock_points_m) == 1
  assert signed.shock.failed_point_m is not None
  assert signed.shock.failed_point_m[0] > request.event_point_m[0]
  assert signed.shock.failed_point_m[1] < request.event_point_m[1]
  assert signed.upstream_bridge_audit is not None
  assert signed.upstream_bridge_audit.status is MocCausticBridgeStatus.DOMAIN_GAP
  assert signed.upstream_bridge_audit.first_missing_sample_index == 1
  assert signed.physical_closure_verified is False
  assert signed.chain_promotion_blocked
  assert signed.as_report()['physical_closure_verified'] is False
####


def test_restarted_family_keeps_the_first_shock_sample_outside_triangle_support() -> None:
  seed, _old_family, _restarted_family = _fixture()
  point = (0.6734670121477765, 0.049849323293640564)

  for anchor_edge_index in (0, 1):
    domain_endpoints: list[float] = []
    for sample_count in (6, 9, 17, 33, 65):
      restart = restart_characteristic_family_from_caustic(
        seed,
        2.0e6,
        101325.0,
        anchor_edge_index=anchor_edge_index,
        sample_count=sample_count,
      )
      assert restart.converged
      assert restart.family_band is not None
      band = restart.family_band
      assert band.domain_x_extent_m is not None
      assert band.domain_x_extent_m[0] < point[0] < band.domain_x_extent_m[1]
      domain_endpoints.append(band.domain_x_extent_m[1])
      assert band.domain_y_extent_m is not None
      assert band.domain_y_extent_m[0] <= point[1] <= band.domain_y_extent_m[1]
      assert band.state_at(point) is None
      assert band.physical_closure_verified is False
      assert band.chain_promotion_blocked
    ####
    assert all(
      downstream > upstream
      for upstream, downstream in zip(
        domain_endpoints,
        domain_endpoints[1:],
        strict=False,
      )
    )
  ####
####


def test_caustic_remesh_planner_carries_exact_perimeter_to_typed_stop() -> None:
  seed, _old_family, _restarted_family = _fixture()
  assert seed.edge_states[1].state is not None
  prepared = prepare_caustic_shock_remesh(
    seed,
    CharacteristicFamily.PLUS,
    seed.edge_states[1].state.k_plus,
    upstream_edge_index=0,
  )
  assert prepared.request is not None
  request = prepared.request
  current = _planner_contract_seed_cell()
  changed = replace(
    request.upstream_state,
    theta_rad=request.upstream_state.theta_rad + 0.01,
  )

  planner = plan_caustic_shock_remesh_chain(
    current,
    request,
    lambda _point: changed,
    lambda _point: request.upstream_static_pressure_Pa,
  )

  assert planner.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert planner.production_claim_allowed is False
  assert planner.chain.cell_count == 1
  assert planner.chain.physical_termination is False
  assert planner.chain.termination_reason is MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
  assert len(planner.steps) == 1
  assert planner.steps[0].boundary_kind.value == 'post-shock-field-perimeter'
  assert planner.steps[0].incoming_handoff_sample_count == len(
    current.continuation_boundary
  )
  assert planner.steps[0].incoming_handoff_fingerprint is not None
  assert planner.chain.diagnostics['remesh_status'] == (
    MocCausticShockRemeshStatus.EVENT_SEAM_FAILURE.value
  )
  assert planner.chain.diagnostics['remesh_report']['status'] == (
    MocCausticShockRemeshStatus.EVENT_SEAM_FAILURE.value
  )
  assert planner.diagnostics['one_step_domain'] is True
####
