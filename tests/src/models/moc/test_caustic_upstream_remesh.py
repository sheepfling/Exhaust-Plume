from __future__ import annotations

from dataclasses import replace
from math import cos, sin, tan

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc import (
  CharacteristicState,
  MocChainBoundarySample,
  MocCausticUpstreamRemeshRequest,
  MocCausticUpstreamRemeshStatus,
  MocChainContinuationPolicy,
  MocChainPlannerKind,
  MocChainStatus,
  MocChainTerminationReason,
  MocReflectedDomainOuterSourceStatus,
  extend_source_characteristic_strip_centerline_reflection,
  assemble_source_characteristic_strip,
  build_caustic_shock_seed,
  inverse_prandtl_meyer_angle_rad,
  plan_caustic_upstream_remesh_shock_chain,
  plan_caustic_upstream_remesh_shock_chain_sequence,
  solve_caustic_upstream_remesh,
  solve_marched_attached_shock_from_source_strip,
  solve_reflected_free_boundary,
  solve_reflected_domain_outer_source_curve,
  solve_uniform_attached_shock_field,
  solve_underexpanded_expansion_fan,
)
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)


def _seed():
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
  return seed, exit_state.total_pressure_Pa
####


def _conditioned_traces(
  seed,
  total_pressure_Pa,
  *,
  invariant_step=0.004,
  theta_step=-0.006,
):
  selected = seed.edge_states[0].state
  assert selected is not None
  event = (selected.x_m, selected.y_m)
  centerline_states = []
  outer_states = []
  for index in range(6):
    k_plus = selected.k_plus + invariant_step * index
    theta = selected.theta_rad + theta_step * index
    inverse_plus = inverse_prandtl_meyer_angle_rad(-k_plus, selected.gamma)
    inverse_outer = inverse_prandtl_meyer_angle_rad(theta - k_plus, selected.gamma)
    assert inverse_plus.value is not None
    assert inverse_outer.value is not None
    centerline_probe = CharacteristicState(
      x_m=0.0,
      y_m=0.0,
      theta_rad=0.0,
      mach=inverse_plus.value,
      gamma=selected.gamma,
    )
    outer_probe = CharacteristicState(
      x_m=0.0,
      y_m=0.0,
      theta_rad=theta,
      mach=inverse_outer.value,
      gamma=selected.gamma,
    )
    characteristic_angle = 0.5 * (
      centerline_probe.theta_rad
      + centerline_probe.mu_rad
      + outer_probe.theta_rad
      + outer_probe.mu_rad
    )
    y = event[1] * (1.0 - 0.12 * index)
    if index == 0:
      centerline_x = event[0] - event[1] * cos(characteristic_angle) / sin(
        characteristic_angle
      )
    else:
      centerline_x = 0.5191348811250018 + 0.027 * index
    ####
    centerline_states.append(
      CharacteristicState(
        x_m=centerline_x,
        y_m=0.0,
        theta_rad=0.0,
        mach=inverse_plus.value,
        gamma=selected.gamma,
      )
    )
    if index == 0:
      outer_states.append(selected)
    else:
      distance = y / sin(characteristic_angle)
      outer_states.append(
        CharacteristicState(
          x_m=centerline_x + distance * cos(characteristic_angle),
          y_m=y,
          theta_rad=theta,
          mach=inverse_outer.value,
          gamma=selected.gamma,
        )
      )
    ####
  ####
  # Keep this helper tied to the actual source-strip primitive.  If the
  # numerical construction changes, the test should fail before the remesh
  # wrapper can hide a geometry regression.
  strip = assemble_source_characteristic_strip(
    centerline_states,
    outer_states,
    total_pressure_Pa,
  )
  assert strip.converged
  return tuple(centerline_states), tuple(outer_states)
####


def _request(*, invariant_step=0.004, theta_step=-0.006):
  seed, total_pressure = _seed()
  centerline, outer = _conditioned_traces(
    seed,
    total_pressure,
    invariant_step=invariant_step,
    theta_step=theta_step,
  )
  return MocCausticUpstreamRemeshRequest(
    seed=seed,
    upstream_edge_index=0,
    centerline_source_states=centerline,
    outer_source_states=outer,
    total_pressure_Pa=total_pressure,
  )
####


def test_caustic_upstream_remesh_request_preserves_legacy_positional_defaults():
  request = _request()

  legacy = MocCausticUpstreamRemeshRequest(
    request.seed,
    request.upstream_edge_index,
    request.centerline_source_states,
    request.outer_source_states,
    request.total_pressure_Pa,
    request.centerline_y_m,
    request.outer_boundary_kind,
    request.position_tolerance_m,
    request.invariant_tolerance,
  )

  assert legacy.centerline_y_m == request.centerline_y_m
  assert legacy.outer_boundary_kind == request.outer_boundary_kind
  assert legacy.position_tolerance_m == request.position_tolerance_m
  assert legacy.invariant_tolerance == request.invariant_tolerance
  assert legacy.incoming_handoff == ()
  assert legacy.centerline_total_pressure_Pa == (
    request.total_pressure_Pa,
  ) * len(request.centerline_source_states)
  assert legacy.outer_total_pressure_Pa == (
    request.total_pressure_Pa,
  ) * len(request.outer_source_states)
####


def test_caustic_upstream_remesh_assembles_an_explicit_bounded_cauchy_field():
  request = _request()

  result = solve_caustic_upstream_remesh(request)

  assert result.status is MocCausticUpstreamRemeshStatus.CONVERGED_BOUNDED_FIELD
  assert result.converged
  assert result.state_sampling_available
  assert result.event_seam_verified
  assert result.centerline_trace_verified
  assert result.outer_trace_verified
  assert result.source_field_verified
  assert result.strip is not None
  assert result.strip.converged
  assert result.strip.state_at(request.event_point_m) is not None
  assert result.strip.static_pressure_at(request.event_point_m) == pytest.approx(
    request.seed.edge_states[0].static_pressure_Pa
  )
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  report = result.as_report()
  assert report['strip']['topology_forms_closed_zone'] is True
  assert report['physical_closure_verified'] is False
  assert report['request']['outer_trace_generation'] == (
    'caller-supplied-coupled-remesher-data'
  )
  assert result.as_chain_termination_decision().reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
####


def test_caustic_upstream_remesh_carries_family_total_pressure_rows():
  request = _request()
  centerline_pressures = tuple(
    request.total_pressure_Pa * (1.0 - 0.002 * index)
    for index in range(len(request.centerline_source_states))
  )
  outer_pressures = tuple(
    request.total_pressure_Pa * (1.0 - 0.003 * index)
    for index in range(len(request.outer_source_states))
  )
  variable_request = replace(
    request,
    centerline_total_pressure_Pa=centerline_pressures,
    outer_total_pressure_Pa=outer_pressures,
  )

  result = solve_caustic_upstream_remesh(variable_request)

  assert result.converged
  assert result.strip is not None
  assert result.strip.total_pressure_model == (
    'source-family-carried-total-pressure'
  )
  assert result.strip.plus_source_total_pressure_Pa == centerline_pressures
  assert result.strip.minus_source_total_pressure_Pa == outer_pressures
  for state, total_pressure in zip(
    variable_request.centerline_source_states,
    centerline_pressures,
    strict=True,
  ):
    assert result.strip.total_pressure_at((state.x_m, state.y_m)) == pytest.approx(
      total_pressure
    )
  ####
  assert result.strip.static_pressure_at(variable_request.event_point_m) == pytest.approx(
    variable_request.seed.edge_states[0].static_pressure_Pa
  )
  for state, total_pressure in zip(
    variable_request.outer_source_states,
    outer_pressures,
    strict=True,
  ):
    expected_static_pressure = total_pressure / (
      1.0 + 0.5 * (state.gamma - 1.0) * state.mach**2
    ) ** (state.gamma / (state.gamma - 1.0))
    assert result.strip.static_pressure_at((state.x_m, state.y_m)) == pytest.approx(
      expected_static_pressure
    )
  ####
  report = variable_request.as_report()
  assert report['total_pressure_model'] == (
    'source-family-carried-total-pressure'
  )
  assert report['centerline_total_pressure_Pa'] == list(centerline_pressures)
  assert report['outer_total_pressure_Pa'] == list(outer_pressures)
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
####


def test_caustic_shock_march_samples_carried_pressure_until_support_ends():
  request = _request()
  centerline_pressures = tuple(
    request.total_pressure_Pa * (1.0 - 0.001 * index)
    for index in range(len(request.centerline_source_states))
  )
  outer_pressures = tuple(
    request.total_pressure_Pa * (1.0 - 0.002 * index)
    for index in range(len(request.outer_source_states))
  )
  variable_request = replace(
    request,
    centerline_total_pressure_Pa=centerline_pressures,
    outer_total_pressure_Pa=outer_pressures,
  )
  remesh = solve_caustic_upstream_remesh(variable_request)
  assert remesh.strip is not None

  shock = solve_marched_attached_shock_from_source_strip(
    remesh.strip,
    variable_request.event_point_m,
    downstream_flow_angle_rad=0.05,
    sample_count=9,
    shock_angle_tolerance_rad=0.2,
    allow_negative_turn=True,
  )

  assert shock.status.value == 'upstream_field_failure'
  assert shock.sample_count == 4
  assert shock.failed_sample_index == 4
  assert len(shock.upstream_pressure_Pa) == len(shock.shock_points_m) == 4
  for point, pressure in zip(
    shock.shock_points_m,
    shock.upstream_pressure_Pa,
    strict=True,
  ):
    assert remesh.strip.static_pressure_at(point) == pytest.approx(pressure)
  ####
  assert remesh.physical_closure_verified is False
  assert remesh.chain_promotion_blocked
####


def test_caustic_upstream_remesh_requires_complete_pressure_rows_and_event_match():
  request = _request()
  pressures = (request.total_pressure_Pa,) * len(
    request.centerline_source_states
  )
  with pytest.raises(ValueError, match='supplied together'):
    replace(
      request,
      centerline_total_pressure_Pa=pressures,
      outer_total_pressure_Pa=(),
    )
  ####
  mismatched_outer = list(request.outer_total_pressure_Pa)
  mismatched_outer[0] *= 0.99
  with pytest.raises(ValueError, match='must match the caustic seed'):
    replace(
      request,
      centerline_total_pressure_Pa=pressures,
      outer_total_pressure_Pa=tuple(mismatched_outer),
    )
  ####
  with pytest.raises(ValueError, match='must match its state trace'):
    replace(
      request,
      centerline_total_pressure_Pa=pressures[:-1],
      outer_total_pressure_Pa=request.outer_total_pressure_Pa,
    )
  ####
####


def test_caustic_upstream_remesh_rejects_an_event_trace_that_does_not_seam():
  request = _request()
  assert request.outer_source_states[0].x_m > 0.0
  changed_outer = (
    replace(request.outer_source_states[0], x_m=request.outer_source_states[0].x_m + 1.0e-3),
    *request.outer_source_states[1:],
  )
  changed_request = replace(
    request,
    outer_source_states=changed_outer,
  )

  result = solve_caustic_upstream_remesh(changed_request)

  assert result.status is MocCausticUpstreamRemeshStatus.EVENT_SEAM_FAILURE
  assert result.converged is False
  assert result.event_seam_verified is False
  assert result.as_chain_termination_decision().reason is (
    MocChainTerminationReason.CHARACTERISTIC_CAUSTIC
  )
####


def test_underpressured_caustic_seed_cannot_seed_ambient_outer_source_curve():
  request = _request()
  ambient_pressure = 101325.0
  edge_pressures = tuple(
    edge.static_pressure_Pa for edge in request.seed.edge_states
  )
  assert all(
    pressure is not None and pressure < ambient_pressure
    for pressure in edge_pressures
  )

  result = solve_reflected_domain_outer_source_curve(
    request.centerline_source_states,
    request.selected_upstream_state,
    ambient_pressure,
    request.total_pressure_Pa,
  )

  assert result.status is MocReflectedDomainOuterSourceStatus.SEED_FAILURE
  assert result.point_results == ()
  assert 'does not match ambient static pressure' in result.message
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
####


def test_caustic_upstream_remesh_rejects_centerline_data_after_the_event():
  request = _request()
  changed_centerline = (
    *request.centerline_source_states[:-1],
    replace(
      request.centerline_source_states[-1],
      x_m=request.outer_source_states[0].x_m + 1.0e-3,
    ),
  )
  changed_request = replace(
    request,
    centerline_source_states=changed_centerline,
  )

  result = solve_caustic_upstream_remesh(changed_request)

  assert result.status is MocCausticUpstreamRemeshStatus.CENTERLINE_TRACE_FAILURE
  assert result.event_seam_verified
  assert result.centerline_trace_verified is False
  assert result.as_chain_termination_decision().reason is (
    MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  )
####


def test_caustic_upstream_remesh_stops_at_bounded_source_domain():
  request = _request()
  remesh = solve_caustic_upstream_remesh(request)
  assert remesh.strip is not None

  direct = solve_marched_attached_shock_from_source_strip(
    remesh.strip,
    request.event_point_m,
    downstream_flow_angle_rad=0.05,
    sample_count=9,
    shock_angle_tolerance_rad=0.2,
    allow_negative_turn=True,
  )
  assert direct.sample_count == 4
  assert direct.failed_sample_index == 4
  assert direct.status.value == 'upstream_field_failure'
  reference = solve_uniform_attached_shock_field(
    CharacteristicState(0.5, 0.5, 0.2, 2.0, 1.4),
    100000.0,
    (0.5, 0.5),
    outer_downstream_flow_angle_rad=0.05,
    sample_count=9,
    allow_negative_turn=True,
  )
  assert reference.field is not None
  assert not reference.field.converged
  assert 'behind_first_ray' in reference.field.message
  planner = plan_caustic_upstream_remesh_shock_chain(
    reference.field,
    remesh,
    start_point_m=request.event_point_m,
    start_x_m=0.2,
    end_x_m=0.6,
    downstream_flow_angle_rad=0.05,
    sample_count=9,
    shock_angle_tolerance_rad=0.2,
    policy=MocChainContinuationPolicy(max_cells=2, require_state_carry=True),
  )

  assert planner.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert planner.production_claim_allowed is False
  assert planner.chain.status is MocChainStatus.INVALID_INPUT
  assert planner.chain.cell_count == 0
  assert planner.chain.termination_reason is MocChainTerminationReason.INVALID_INPUT
  assert planner.chain.physical_termination is False
  assert planner.steps == ()
  assert 'chain seed field is not converged' in planner.chain.message
  assert 'behind_first_ray' in planner.chain.message
####


def test_source_strip_shock_wrapper_accepts_a_bounded_zero_strength_start_trace():
  # This remesh is a prescribed Cauchy contract fixture, not a source-admitted
  # nozzle field; the test only verifies bounded trace plumbing and fail-closed
  # behavior when the later shock leaves the supplied domain.
  request = _request()
  remesh = solve_caustic_upstream_remesh(request)
  assert remesh.strip is not None
  strip = remesh.strip
  start_state = strip.state_at(request.event_point_m)
  assert start_state is not None

  sample_count = 9
  next_y = start_state.y_m * (1.0 - 1.0 / (sample_count - 1))
  dy = next_y - start_state.y_m
  mach_tangent_rad = start_state.theta_rad - start_state.mu_rad
  next_point = (
    start_state.x_m + dy / tan(mach_tangent_rad),
    next_y,
  )
  next_state = strip.state_at(next_point)
  assert next_state is not None
  trace = (
    MocChainBoundarySample(
      state=start_state,
      total_pressure_Pa=request.total_pressure_Pa,
    ),
    MocChainBoundarySample(
      state=next_state,
      total_pressure_Pa=request.total_pressure_Pa,
    ),
  )

  def downstream_angle_at(index: int, point_m: tuple[float, float]) -> float:
    if index == 0:
      return start_state.theta_rad
    ####
    state = strip.state_at(point_m)
    assert state is not None
    return state.theta_rad - 0.01
  ####

  result = solve_marched_attached_shock_from_source_strip(
    strip,
    request.event_point_m,
    downstream_flow_angle_at=downstream_angle_at,
    sample_count=sample_count,
    shock_angle_tolerance_rad=0.2,
    allow_zero_strength_start=True,
    zero_strength_start_trace=trace,
    allow_negative_turn=True,
  )

  assert result.status.value == 'upstream_field_failure'
  assert result.sample_count == 4
  assert result.failed_sample_index == 4
####


def test_caustic_upstream_remesh_sequence_rejects_nonconverged_seed_field():
  initial = solve_caustic_upstream_remesh(_request())
  assert initial.converged

  reference = solve_uniform_attached_shock_field(
    CharacteristicState(0.5, 0.5, 0.2, 2.0, 1.4),
    100000.0,
    (0.5, 0.5),
    outer_downstream_flow_angle_rad=0.05,
    sample_count=9,
    allow_negative_turn=True,
  )
  assert reference.field is not None
  assert not reference.field.converged
  assert 'behind_first_ray' in reference.field.message

  provider_calls = []

  def remesh_at(current, next_cell_index, incoming_handoff):
    provider_calls.append((current, next_cell_index, incoming_handoff))
    return initial
  ####

  planner = plan_caustic_upstream_remesh_shock_chain_sequence(
    reference.field,
    initial,
    remesh_at,
    start_point_at=lambda _current, _index, _remesh: (0.6, 0.25),
    start_x_m=0.5,
    end_x_m=0.6,
    downstream_flow_angle_rad=0.05,
    sample_count=9,
    policy=MocChainContinuationPolicy(max_cells=4, require_state_carry=True),
  )

  assert planner.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert planner.production_claim_allowed is False
  assert planner.chain.status is MocChainStatus.INVALID_INPUT
  assert planner.chain.cell_count == 0
  assert planner.chain.termination_reason is MocChainTerminationReason.INVALID_INPUT
  assert provider_calls == []
  assert 'chain seed field is not converged' in planner.chain.message
  assert 'behind_first_ray' in planner.chain.message
####
