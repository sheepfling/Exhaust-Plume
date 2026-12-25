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
  MocCharacteristicCell,
  MocCausticFamilyBandInvariantShockStatus,
  MocCausticFamilyBandEnvelopeStatus,
  MocCausticFamilyBandShockStatus,
  MocChainTerminationReason,
  build_caustic_shock_seed,
  extend_source_characteristic_strip_centerline_reflection,
  plan_caustic_family_band_chain,
  plan_caustic_family_band_invariant_chain,
  plan_caustic_origin_envelope_chain,
  restart_characteristic_family_from_caustic,
  solve_marched_attached_shock_chain_cell_from_caustic_family_band,
  solve_marched_attached_shock_chain_cell_from_caustic_family_band_or_termination,
  solve_marched_attached_shock_chain_cell_from_caustic_family_band_with_invariant_boundary_or_termination,
  solve_marched_attached_shock_from_caustic_family_band,
  solve_marched_attached_shock_from_caustic_family_band_with_invariant_boundary,
  trace_caustic_family_band_forward_envelope,
  solve_reflected_free_boundary,
  solve_underexpanded_expansion_fan,
)
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)


def _caustic_band_fixtures():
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
  return exit_state, ambient, seed
####


def _synthetic_planner_seed() -> MocChainCell:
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
    diagnostics={
      'fixture': 'synthetic-planner-seed',
      'production_claim_allowed': False,
    },
    continuation_boundary=boundary,
    continuation_boundary_kind=MocChainBoundaryKind.CENTERLINE_TRACE,
  )
####


def test_caustic_band_rejects_inward_anchor_as_a_centerline_shock() -> None:
  exit_state, ambient, seed = _caustic_band_fixtures()

  for anchor_edge_index in (0, 1):
    restart = restart_characteristic_family_from_caustic(
      seed,
      exit_state.total_pressure_Pa,
      ambient.pressure_Pa,
      anchor_edge_index=anchor_edge_index,
      sample_count=6,
    )
    assert restart.family_band is not None
    band = restart.family_band
    start = (
      0.5 * (band.input_edge_points_m[0][0] + band.input_edge_points_m[1][0]),
      0.5 * (band.input_edge_points_m[0][1] + band.input_edge_points_m[1][1]),
    )
    result = solve_marched_attached_shock_from_caustic_family_band(
      band,
      start,
      sample_count=9,
    )

    assert result.status is MocCausticFamilyBandShockStatus.SHOCK_FAILURE
    assert result.converged is False
    assert result.physical_terminal_verified is False
    assert result.physical_closure_verified is False
    assert result.chain_promotion_blocked is True
    assert result.shock is not None
    assert result.shock.status.value == 'geometry_failure'
    assert result.shock.sample_count == 0
    assert 'does not travel toward the centerline' in result.message
    assert result.shock_fit is None
    assert result.continuation is None
    assert result.first_layer is None
    assert result.zone is None
  ####
####


def test_caustic_origin_envelope_retains_the_bounded_remesh_seam() -> None:
  exit_state, ambient, seed = _caustic_band_fixtures()

  for anchor_edge_index in (0, 1):
    restart = restart_characteristic_family_from_caustic(
      seed,
      exit_state.total_pressure_Pa,
      ambient.pressure_Pa,
      anchor_edge_index=anchor_edge_index,
      sample_count=6,
    )
    assert restart.family_band is not None
    result = trace_caustic_family_band_forward_envelope(
      restart.family_band,
      sample_count=17,
    )

    assert result.status is MocCausticFamilyBandEnvelopeStatus.CENTERLINE_UNREACHABLE
    assert result.converged is False
    assert result.centerline_reached is False
    assert result.physical_closure_verified is False
    assert result.chain_promotion_blocked is True
    assert result.first_missing_sample_index == result.sample_count
    assert result.first_missing_point_m is not None
    assert result.last_valid_point_m is not None
    assert result.minimum_lower_boundary_margin_m is not None
    assert result.minimum_lower_boundary_margin_m < 0.0
    assert result.as_chain_termination_decision().reason is MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
    report = result.as_report()
    assert report['research_boundary_condition'] == (
      'weak-attached-zero-turn-forward-envelope'
    )
    assert report['chain_termination_decision']['reason'] == 'characteristic-caustic'
  ####
####


def test_caustic_origin_envelope_planner_carries_the_prior_perimeter() -> None:
  exit_state, ambient, seed = _caustic_band_fixtures()
  restart = restart_characteristic_family_from_caustic(
    seed,
    exit_state.total_pressure_Pa,
    ambient.pressure_Pa,
    sample_count=6,
  )
  assert restart.family_band is not None
  current = _synthetic_planner_seed()

  planner = plan_caustic_origin_envelope_chain(
    current,
    restart.family_band,
    sample_count=17,
  )

  assert planner.planner_kind.value == 'upstream-coupled-research'
  assert planner.production_claim_allowed is False
  assert planner.chain.status.value == 'solver-terminated'
  assert planner.chain.termination_reason is MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
  assert planner.chain.physical_termination is False
  assert planner.chain.cell_count == 1
  assert len(planner.steps) == 1
  assert planner.steps[0].incoming_handoff_sample_count == len(
    current.continuation_boundary
  )
  assert planner.steps[0].incoming_handoff_fingerprint is not None
  assert planner.chain.diagnostics['termination_model'] == (
    'caustic-forward-envelope-domain-boundary'
  )
####


def test_caustic_band_shock_solver_does_not_extrapolate_outside_input_domain() -> None:
  exit_state, ambient, seed = _caustic_band_fixtures()
  restart = restart_characteristic_family_from_caustic(
    seed,
    exit_state.total_pressure_Pa,
    ambient.pressure_Pa,
    sample_count=6,
  )
  assert restart.family_band is not None
  result = solve_marched_attached_shock_from_caustic_family_band(
    restart.family_band,
    (2.0, 0.2),
    sample_count=9,
  )
  assert result.status is MocCausticFamilyBandShockStatus.UPSTREAM_DOMAIN_FAILURE
  assert result.converged is False
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked is True
####


def test_caustic_band_chain_planner_keeps_unsupported_front_nonpromotable() -> None:
  exit_state, ambient, seed = _caustic_band_fixtures()
  restart = restart_characteristic_family_from_caustic(
    seed,
    exit_state.total_pressure_Pa,
    ambient.pressure_Pa,
    sample_count=6,
  )
  assert restart.family_band is not None
  band = restart.family_band
  current = _synthetic_planner_seed()
  start = (
    0.5 * (band.input_edge_points_m[0][0] + band.input_edge_points_m[1][0]),
    0.5 * (band.input_edge_points_m[0][1] + band.input_edge_points_m[1][1]),
  )

  decision = solve_marched_attached_shock_chain_cell_from_caustic_family_band_or_termination(
    current,
    2,
    current.continuation_boundary,
    band,
    start_point_m=start,
    end_x_m=1.4,
  )

  assert decision.physical_termination is False
  assert decision.reason is MocChainTerminationReason.SOLVER_ERROR
  assert decision.diagnostics['termination_model'] == (
    'caustic-family-band-solver-failure'
  )
  assert decision.diagnostics['upstream_field_model'] == (
    'bounded-caustic-family-band'
  )
  assert decision.diagnostics['shock_status'] == 'geometry_failure'
  assert 'does not travel toward the centerline' in decision.diagnostics['message']

  planner = plan_caustic_family_band_chain(
    current,
    band,
    start_point_m=start,
    end_x_m=1.4,
  )

  assert planner.planner_kind.value == 'upstream-coupled-research'
  assert planner.production_claim_allowed is False
  assert planner.chain.status.value == 'solver-terminated'
  assert planner.chain.termination_reason is MocChainTerminationReason.SOLVER_ERROR
  assert planner.chain.cell_count == 1
  assert len(planner.steps) == 1
  assert planner.steps[0].incoming_handoff_sample_count == len(
    current.continuation_boundary
  )
  assert planner.chain.diagnostics['termination_model'] == (
    'caustic-family-band-solver-failure'
  )
  assert planner.chain.diagnostics['shock_status'] == 'geometry_failure'
  assert 'does not travel toward the centerline' in planner.chain.diagnostics['message']

  with pytest.raises(ValueError, match='did not produce a complete open terminal field'):
    solve_marched_attached_shock_chain_cell_from_caustic_family_band(
      current,
      2,
      current.continuation_boundary,
      band,
      start_point_m=start,
      end_x_m=1.4,
    )
  ####
####


def test_invariant_caustic_band_chain_stops_on_unsupported_front_geometry() -> None:
  exit_state, ambient, seed = _caustic_band_fixtures()
  restart = restart_characteristic_family_from_caustic(
    seed,
    exit_state.total_pressure_Pa,
    ambient.pressure_Pa,
    anchor_edge_index=0,
    sample_count=6,
  )
  assert restart.family_band is not None
  band = restart.family_band
  assert band.anchor_point_m is not None
  assert seed.edge_states[1].state is not None
  target_invariant = seed.edge_states[1].state.k_plus

  result = solve_marched_attached_shock_from_caustic_family_band_with_invariant_boundary(
    band,
    band.anchor_point_m,
    CharacteristicFamily.PLUS,
    lambda _index, _point: target_invariant,
    sample_count=9,
  )

  assert result.status is MocCausticFamilyBandInvariantShockStatus.SHOCK_FAILURE
  assert result.converged is False
  assert result.first_missing_sample_index is None
  assert result.shock is not None
  assert result.shock.status.value == 'geometry_failure'
  assert result.shock.sample_count == 0
  assert result.shock_curve_verified is False
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked is True

  current = _synthetic_planner_seed()
  decision = solve_marched_attached_shock_chain_cell_from_caustic_family_band_with_invariant_boundary_or_termination(
    current,
    2,
    current.continuation_boundary,
    band,
    start_point_m=band.anchor_point_m,
    end_x_m=1.4,
    downstream_invariant_family=CharacteristicFamily.PLUS,
    downstream_invariant_at=lambda _index, _point: target_invariant,
    sample_count=9,
  )

  assert decision.physical_termination is False
  assert decision.reason is MocChainTerminationReason.SOLVER_ERROR
  assert decision.diagnostics['termination_model'] == (
    'invariant-caustic-band-solver-failure'
  )
  assert decision.diagnostics['shock_status'] == 'geometry_failure'
  assert 'does not travel toward the centerline' in decision.diagnostics['message']

  planner = plan_caustic_family_band_invariant_chain(
    current,
    band,
    start_point_m=band.anchor_point_m,
    end_x_m=1.4,
    downstream_invariant_family=CharacteristicFamily.PLUS,
    downstream_invariant_at=lambda _index, _point: target_invariant,
    sample_count=9,
  )
  assert planner.planner_kind.value == 'upstream-coupled-research'
  assert planner.production_claim_allowed is False
  assert planner.chain.status.value == 'solver-terminated'
  assert planner.chain.termination_reason is MocChainTerminationReason.SOLVER_ERROR
  assert planner.chain.diagnostics['termination_model'] == (
    'invariant-caustic-band-solver-failure'
  )
  assert planner.chain.diagnostics['shock_status'] == 'geometry_failure'
  assert 'does not travel toward the centerline' in planner.chain.diagnostics['message']
  assert len(planner.steps) == 1
  assert planner.steps[0].incoming_handoff_sample_count == len(
    current.continuation_boundary
  )
####
