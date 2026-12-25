from __future__ import annotations

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc import (
  CharacteristicFamily,
  CharacteristicState,
  MocCellClosureStatus,
  MocChainBoundaryKind,
  MocChainBoundarySample,
  MocChainCell,
  MocChainGeometryFidelity,
  MocCausticSimpleWaveTerminalStatus,
  MocCausticSimpleWaveTraceStatus,
  MocCharacteristicCell,
  MocChainPlannerKind,
  MocChainTerminationReason,
  build_caustic_shock_seed,
  build_caustic_simple_wave_trace,
  extend_source_characteristic_strip_centerline_reflection,
  plan_caustic_simple_wave_terminal_chain,
  prepare_caustic_shock_remesh,
  solve_caustic_simple_wave_terminal_remesh,
  solve_reflected_free_boundary,
  solve_underexpanded_expansion_fan,
)
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)


def _planner_seed_cell(total_pressure_Pa: float) -> MocChainCell:
  """Return a test-only planner contract seed with prescribed boundary data."""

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
        x_m=0.5 + 0.1 * index,
        y_m=0.0,
        theta_rad=0.0,
        mach=2.0,
        gamma=1.4,
      ),
      total_pressure_Pa=total_pressure_Pa,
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
  assert seed.converged
  assert seed.edge_states[1].state is not None
  prepared = prepare_caustic_shock_remesh(
    seed,
    CharacteristicFamily.PLUS,
    seed.edge_states[1].state.k_plus,
    upstream_edge_index=0,
  )
  assert prepared.request is not None
  request = prepared.request

  assert request.seed.total_pressure_Pa is not None
  current = _planner_seed_cell(request.seed.total_pressure_Pa)
  return request, current
####


def test_solver_owned_simple_wave_fails_closed_for_wrong_way_shock_geometry() -> None:
  request, current = _fixture()
  trace = build_caustic_simple_wave_trace(request)

  assert trace.status is MocCausticSimpleWaveTraceStatus.CONVERGED_TRACE
  assert trace.converged
  assert trace.event_point_m == request.event_point_m
  assert trace.event_state == request.upstream_state
  assert trace.static_pressure_at(request.event_point_m) == pytest.approx(
    request.upstream_static_pressure_Pa,
  )
  assert trace.state_at((request.event_point_m[0] - 1.0e-3, request.event_point_m[1])) is None
  assert trace.state_at((request.event_point_m[0] + 1.0e-3, -1.0e-4)) is None

  interior = trace.state_at(
    (request.event_point_m[0] + 0.01, 0.5 * request.event_point_m[1]),
  )
  assert interior is not None
  assert interior.k_minus == pytest.approx(trace.invariant_value)

  result = solve_caustic_simple_wave_terminal_remesh(
    request,
    current.continuation_boundary,
  )

  assert result.status is MocCausticSimpleWaveTerminalStatus.SHOCK_FAILURE
  assert not result.converged
  assert result.event_seam_verified
  assert result.local_bridge_state_verified is False
  assert result.upstream_coupling_verified is False
  assert result.shock_prefix_verified is False
  assert result.downstream_zone_verified is False
  assert result.terminal_verified is False
  assert result.physical_terminal_verified is False
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  assert result.shock is not None
  assert result.shock.status.value == 'geometry_failure'
  assert result.shock.failed_sample_index == 0
  assert 'does not travel toward the centerline' in result.shock.message
  assert result.incoming_handoff_states == tuple(
    sample.state for sample in current.continuation_boundary
  )
  assert result.incoming_handoff_total_pressure_Pa == tuple(
    sample.total_pressure_Pa for sample in current.continuation_boundary
  )

  report = result.as_report()
  assert report['trace']['model'] == 'solver-owned-constant-invariant-simple-wave-trace'
  assert report['chain_termination_decision']['reason'] == (
    MocChainTerminationReason.SOLVER_ERROR.value
  )
####


def test_simple_wave_terminal_planner_records_one_step_without_promotion() -> None:
  request, current = _fixture()

  planner = plan_caustic_simple_wave_terminal_chain(
    current,
    request,
  )

  assert planner.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert planner.production_claim_allowed is False
  assert planner.chain.cell_count == 1
  assert planner.chain.resolved
  assert planner.chain.status.value == 'solver-terminated'
  assert planner.chain.termination_reason is MocChainTerminationReason.SOLVER_ERROR
  assert planner.chain.physical_termination is False
  assert len(planner.steps) == 1
  assert planner.steps[0].incoming_handoff_sample_count == len(
    current.continuation_boundary
  )
  assert planner.steps[0].result_kind == 'termination-returned'
  assert planner.diagnostics['one_step_domain'] is True
  assert planner.diagnostics['upstream_field_model'] == (
    'solver-owned-constant-invariant-simple-wave-trace'
  )
  assert planner.chain.diagnostics['terminal_verified'] is False
  assert planner.chain.diagnostics['chain_promotion_blocked'] is True
####
