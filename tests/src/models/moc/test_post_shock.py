from __future__ import annotations

from dataclasses import replace
from math import asin, cos, sin

import pytest

from exhaust_plume.models.moc import (
  CharacteristicPointResult,
  CharacteristicState,
  MocCharacteristicCell,
  MocCharacteristicNode,
  MocCellClosureStatus,
  MocChainBoundaryKind,
  MocChainBoundarySample,
  MocChainGeometryFidelity,
  MocChainPlannerKind,
  MocChainTerminationDecision,
  MocChainStatus,
  MocChainTerminationReason,
  MocFreeBoundaryShockStatus,
  MocPostShockBoundaryState,
  MocAmbientBoundaryStatus,
  MocPostShockChainCellSolve,
  MocPostShockClosureStatus,
  MocPostShockCharacteristicFieldResult,
  MocPostShockFieldStatus,
  MocPostShockCharacteristicZoneResult,
  MocPostShockFirstLayerStatus,
  MocPostShockContinuationStatus,
  MocPostShockZoneStatus,
  MocPostShockZoneSamplingStatus,
  MocPostShockZoneShockSolveResult,
  MocShockBoundaryFitStatus,
  MocShockBoundaryFitResult,
  MocPrescribedPostShockChainMock,
  MocSolverGeneratedPostShockChainReference,
  MocFieldCoupledPostShockChainReference,
  MocPrimitiveStatus,
  assemble_post_shock_characteristic_zone,
  assemble_post_shock_characteristic_field,
  assemble_post_shock_first_layer,
  continue_post_shock_characteristics_to_centerline,
  continue_post_shock_characteristics_to_centerline_open,
  continue_post_shock_characteristic_chain,
  plan_post_shock_characteristic_chain,
  plan_post_shock_zone_chain,
  plan_solver_generated_post_shock_chain_reference,
  plan_field_coupled_post_shock_chain_reference,
  plan_prescribed_post_shock_chain_mock,
  fit_attached_shock_boundary,
  sample_post_shock_zone_along_shock_path,
  solve_marched_attached_shock_from_post_shock_zone,
  solve_marched_attached_shock_chain_cell_from_post_shock_zone_or_termination,
  solve_uniform_attached_shock_field,
  solve_attached_compression_to_turn,
  validate_closed_post_shock_field,
  validate_post_shock_ambient_boundary,
)


def _prescribed_boundary() -> tuple[MocPostShockBoundaryState, ...]:
  points = (
    (0.76, 0.165),
    (0.78, 0.110),
    (0.80, 0.055),
    (0.82, 0.0),
  )
  return tuple(
    MocPostShockBoundaryState(
      point_m=point,
      state=CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=-0.1 * (3 - index),
        mach=2.0,
        gamma=1.4,
      ),
      upstream_total_pressure_Pa=2.0e6,
      downstream_total_pressure_Pa=1.8e6,
    )
    for index, point in enumerate(points)
  )
####


def _open_post_shock_zone_fixture() -> MocPostShockCharacteristicZoneResult:
  samples = list(_prescribed_boundary())
  samples[-1] = MocPostShockBoundaryState(
    point_m=(0.82, 0.02),
    state=CharacteristicState(
      x_m=0.82,
      y_m=0.02,
      theta_rad=-0.05,
      mach=2.0,
      gamma=1.4,
    ),
    upstream_total_pressure_Pa=2.0e6,
    downstream_total_pressure_Pa=1.8e6,
  )
  continuation = continue_post_shock_characteristics_to_centerline_open(tuple(samples))
  first_layer = assemble_post_shock_first_layer(continuation)
  return assemble_post_shock_characteristic_zone(
    continuation,
    first_layer,
    tuple(samples),
  )
####


def _fitted_attached_boundary() -> tuple[tuple[float, float], ...]:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  start = (0.5, 0.5)
  step = 0.5 / (3.0 * abs(sin(shock_angle)))
  return tuple(
    (
      start[0] + index * step * cos(shock_angle),
      start[1] + index * step * sin(shock_angle),
    )
    for index in range(4)
  )
####


def _closed_post_shock_candidate(
  upstream_total_pressure_Pa: tuple[float, ...] = (100000.0,) * 4,
):
  points = _fitted_attached_boundary()
  upstream_states = tuple(
    CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.2,
      mach=2.0,
      gamma=1.4,
    )
    for point in points
  )
  shock_fit = fit_attached_shock_boundary(
    upstream_states,
    upstream_total_pressure_Pa,
    points,
    (0.0,) * 4,
    allow_negative_turn=True,
  )
  continuation = continue_post_shock_characteristics_to_centerline(
    shock_fit.boundary_states,
  )
  axis_points = tuple(segment.centerline_point_m for segment in continuation.segments)
  cells = [
    MocCharacteristicCell(
      cell_index=index,
      cell_kind='closed-post-shock-strip',
      vertices_xr_m=(
        points[index],
        points[index + 1],
        axis_points[index + 1],
        axis_points[index],
      ),
      centerline_indices=(index, index + 1),
      boundary_indices=(index, index + 1),
    )
    for index in range(2)
  ]
  cells.append(
    MocCharacteristicCell(
      cell_index=2,
      cell_kind='closed-post-shock-terminal',
      vertices_xr_m=(points[2], points[3], axis_points[2]),
      centerline_indices=(2, 3),
      boundary_indices=(2, 3),
    )
  )
  states_by_point = {
    sample.point_m: sample.state
    for sample in shock_fit.boundary_states
  }
  states_by_point.update(
    {
      segment.centerline_point_m: segment.centerline_state
      for segment in continuation.segments
    }
  )
  pressure_by_point = {
    sample.point_m: sample.downstream_total_pressure_Pa
    for sample in shock_fit.boundary_states
  }
  pressure_by_point.update(
    {
      segment.centerline_point_m: shock_fit.boundary_states[index].downstream_total_pressure_Pa
      for index, segment in enumerate(continuation.segments)
    }
  )
  nodes = tuple(
    MocCharacteristicNode(
      centerline_index=index,
      boundary_index=index,
      point_m=point,
      state=state,
        point_result=CharacteristicPointResult(
          status=MocPrimitiveStatus.CONVERGED,
          state=state,
          point_m=point,
          invariant_residual_plus=0.0,
          invariant_residual_minus=0.0,
          geometry_residual=0.0,
          iterations=0,
        ),
        total_pressure_Pa=pressure_by_point[point],
      )
    for index, (point, state) in enumerate(states_by_point.items())
  )
  return shock_fit, continuation, nodes, tuple(cells)
####


def test_prescribed_post_shock_c_minus_traces_reach_centerline() -> None:
  result = continue_post_shock_characteristics_to_centerline(_prescribed_boundary())

  assert result.status is MocPostShockContinuationStatus.CONVERGED_PRESCRIBED_BOUNDARY
  assert result.converged
  assert len(result.segments) == 4
  assert len(result.centerline_states) == 4
  assert result.maximum_geometry_residual_m == pytest.approx(0.0, abs=1.0e-12)
  assert result.maximum_absolute_invariant_residual is not None
  assert result.maximum_absolute_invariant_residual < 1.0e-10
  assert result.segments[-1].centerline_point_m == pytest.approx((0.82, 0.0))
  assert all(segment.centerline_state.theta_rad == pytest.approx(0.0) for segment in result.segments)
  assert 'shock fitting' in result.message
####


def test_open_post_shock_c_minus_traces_keep_a_terminal_shock_interface() -> None:
  samples = list(_prescribed_boundary())
  samples[-1] = MocPostShockBoundaryState(
    point_m=(0.82, 0.02),
    state=CharacteristicState(
      x_m=0.82,
      y_m=0.02,
      theta_rad=-0.05,
      mach=2.0,
      gamma=1.4,
    ),
    upstream_total_pressure_Pa=2.0e6,
    downstream_total_pressure_Pa=1.8e6,
  )

  result = continue_post_shock_characteristics_to_centerline_open(tuple(samples))

  assert result.status is MocPostShockContinuationStatus.CONVERGED_OPEN_BOUNDARY
  assert result.converged
  assert result.segments[-1].shock_point_m == pytest.approx((0.82, 0.02))
  assert result.segments[-1].centerline_point_m[1] == pytest.approx(0.0)
  assert result.segments[-1].centerline_state.theta_rad == pytest.approx(0.0)
  assert 'separate terminal model' in result.message

  first_layer = assemble_post_shock_first_layer(result)
  zone = assemble_post_shock_characteristic_zone(result, first_layer, tuple(samples))
  assert first_layer.converged
  assert zone.status is MocPostShockZoneStatus.CONVERGED_OPEN
  assert zone.physical_closure_status == 'open'
  assert zone.state_sampling_available

  first_cell = zone.cells[0]
  sample_point = tuple(
    sum(vertex[coordinate] for vertex in first_cell.vertices_xr_m)
    / len(first_cell.vertices_xr_m)
    for coordinate in (0, 1)
  )
  sampled_state = zone.state_at(sample_point)
  sampled_total_pressure = zone.total_pressure_at(sample_point)
  sampled_static_pressure = zone.static_pressure_at(sample_point)
  assert sampled_state is not None
  assert sampled_state.mach > 1.0
  assert sampled_total_pressure is not None
  assert sampled_total_pressure > 0.0
  assert sampled_static_pressure is not None
  assert sampled_static_pressure > 0.0
  assert zone.state_at((10.0, 10.0)) is None
  assert zone.total_pressure_at((10.0, 10.0)) is None
####


def test_open_post_shock_zone_path_probe_is_bounded_and_pressure_aware() -> None:
  zone = _open_post_shock_zone_fixture()
  first_cell = zone.cells[0]
  centroid = tuple(
    sum(vertex[coordinate] for vertex in first_cell.vertices_xr_m)
    / len(first_cell.vertices_xr_m)
    for coordinate in (0, 1)
  )
  path = (
    (centroid[0] - 2.0e-4, centroid[1]),
    centroid,
  )

  result = sample_post_shock_zone_along_shock_path(zone, path)

  assert result.status is MocPostShockZoneSamplingStatus.CONVERGED_POST_SHOCK_ZONE_FIELD
  assert result.converged
  assert result.sampled_count == 2
  assert result.first_missing_sample_index is None
  assert all(pressure > 0.0 for pressure in result.upstream_pressure_Pa)

  bounded = sample_post_shock_zone_along_shock_path(
    zone,
    (*path, (centroid[0] + 0.2, centroid[1])),
  )
  assert bounded.status is MocPostShockZoneSamplingStatus.OUTSIDE_DOMAIN
  assert bounded.sampled_count == 2
  assert bounded.first_missing_sample_index == 2
####


def test_post_shock_zone_next_shock_blocks_on_invalid_tangent_geometry() -> None:
  zone = _open_post_shock_zone_fixture()
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)
  current = seed_field.as_chain_cell(start_x_m=0.5, end_x_m=0.85)

  def downstream_flow_angle_at(
    _index: int,
    point: tuple[float, float],
  ) -> float:
    return 0.02 * max(0.0, min(1.0, point[1] / 0.001))
  ####

  solved = solve_marched_attached_shock_from_post_shock_zone(
    zone,
    (0.854, 0.001),
    downstream_flow_angle_at=downstream_flow_angle_at,
    sample_count=5,
  )
  assert isinstance(solved, MocPostShockZoneShockSolveResult)
  assert solved.shock.status is MocFreeBoundaryShockStatus.GEOMETRY_FAILURE
  assert solved.shock.failed_sample_index == 0
  assert solved.coupling.status is MocPostShockZoneSamplingStatus.INVALID_INPUT
  assert not solved.upstream_coupling_verified
  assert not solved.physical_closure_verified

  decision = solve_marched_attached_shock_chain_cell_from_post_shock_zone_or_termination(
    current,
    2,
    current.continuation_boundary,
    zone,
    start_point_m=(0.854, 0.001),
    end_x_m=1.35,
    downstream_flow_angle_at=downstream_flow_angle_at,
    sample_count=5,
  )
  assert isinstance(decision, MocChainTerminationDecision)
  assert not decision.physical_termination
  assert decision.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert decision.diagnostics['termination_model'] == 'bounded-open-post-shock-zone-solver-failure'
  assert decision.diagnostics['shock_status'] == 'geometry_failure'
  assert decision.diagnostics['failed_sample_index'] == 0
  assert decision.diagnostics['physical_closure_verified'] is False
  assert decision.diagnostics['chain_promotion_blocked'] is True
  assert decision.diagnostics['production_claim_allowed'] is False
####


def test_post_shock_zone_partial_shock_march_stops_before_unsupported_geometry() -> None:
  zone = _open_post_shock_zone_fixture()
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)
  current = seed_field.as_chain_cell(start_x_m=0.5, end_x_m=0.85)

  solved = solve_marched_attached_shock_from_post_shock_zone(
    zone,
    (0.9, 0.01),
    downstream_flow_angle_rad=0.0,
    sample_count=5,
    position_tolerance_m=1.0e-8,
  )

  assert solved.shock.status is MocFreeBoundaryShockStatus.GEOMETRY_FAILURE
  assert solved.shock.failed_sample_index == 0
  assert solved.shock.shock_points_m == ()
  assert solved.coupling.status is MocPostShockZoneSamplingStatus.INVALID_INPUT
  assert solved.coupling.sampled_count == 0
  assert solved.coupling.first_missing_sample_index is None

  decision = solve_marched_attached_shock_chain_cell_from_post_shock_zone_or_termination(
    current,
    2,
    current.continuation_boundary,
    zone,
    start_point_m=(0.9, 0.01),
    end_x_m=1.35,
    downstream_flow_angle_rad=0.0,
    sample_count=5,
    position_tolerance_m=1.0e-8,
  )
  assert isinstance(decision, MocChainTerminationDecision)
  assert not decision.physical_termination
  assert decision.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert decision.diagnostics['coupling_status'] == 'invalid_input'
  assert decision.diagnostics['shock_status'] == 'geometry_failure'
  assert decision.diagnostics['failed_sample_index'] == 0
  assert decision.diagnostics['physical_closure_verified'] is False
####


def test_post_shock_zone_planner_records_open_closure_stop() -> None:
  zone = _open_post_shock_zone_fixture()
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)
  seed = seed_field.as_chain_cell(start_x_m=0.5, end_x_m=0.85)

  planner = plan_post_shock_zone_chain(
    seed,
    zone,
    start_point_m=(0.854, 0.001),
    end_x_m=1.35,
    downstream_flow_angle_at=lambda _index, point: (
      0.02 * max(0.0, min(1.0, point[1] / 0.001))
    ),
    sample_count=5,
  )

  assert planner.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert planner.production_claim_allowed is False
  assert not planner.chain.physical_termination
  assert planner.chain.termination_reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert planner.chain.cell_count == 1
  assert len(planner.steps) == 1
  assert planner.steps[0].result_kind == 'termination-returned'
  assert planner.steps[0].result_termination_reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert planner.steps[0].result_physical_termination is False
  assert planner.steps[0].result_status == 'open-physical-closure'
  assert 'geometry_failure' in planner.chain.message
  assert planner.production_claim_allowed is False
####


def test_sampled_attached_shock_fit_produces_pressure_losing_boundary_states() -> None:
  points = _fitted_attached_boundary()
  upstream_states = tuple(
    CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.2,
      mach=2.0,
      gamma=1.4,
    )
    for point in points
  )

  result = fit_attached_shock_boundary(
    upstream_states,
    (100000.0,) * 4,
    points,
    (0.0,) * 4,
    allow_negative_turn=True,
  )

  assert result.status is MocShockBoundaryFitStatus.CONVERGED_FITTED
  assert result.converged
  assert len(result.boundary_states) == 4
  assert result.maximum_shock_angle_residual_rad is not None
  assert result.maximum_shock_angle_residual_rad < 1.0e-10
  assert all(
    sample.downstream_total_pressure_Pa < sample.upstream_total_pressure_Pa
    for sample in result.boundary_states
  )
  assert result.boundary_states[-1].point_m[1] == pytest.approx(0.0, abs=1.0e-12)
####


def test_zero_strength_start_normalizes_signed_roundoff_for_mach_wave_side() -> None:
  mach_angle = asin(0.5)
  points = (
    (0.5, 0.5),
    (1.5, 0.5 + sin(-mach_angle) / cos(-mach_angle)),
  )
  upstream_states = tuple(
    CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.0,
      mach=2.0,
      gamma=1.4,
    )
    for point in points
  )

  result = fit_attached_shock_boundary(
    upstream_states,
    (100000.0,) * 2,
    points,
    (5.0e-11, 0.0),
    allow_zero_strength_start=True,
    allow_zero_strength_endpoints=True,
  )

  assert result.status is MocShockBoundaryFitStatus.CONVERGED_FITTED
  assert result.converged
  assert result.maximum_shock_angle_residual_rad == pytest.approx(0.0, abs=1.0e-10)
  assert all(
    sample.downstream_total_pressure_Pa == sample.upstream_total_pressure_Pa
    for sample in result.boundary_states
  )
####


def test_attached_shock_fit_rejects_a_tangent_mismatch() -> None:
  points = list(_fitted_attached_boundary())
  points[1] = (points[1][0], points[1][1] + 0.01)
  upstream_states = tuple(
    CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.2,
      mach=2.0,
      gamma=1.4,
    )
    for point in points
  )

  result = fit_attached_shock_boundary(
    upstream_states,
    (100000.0,) * 4,
    tuple(points),
    (0.0,) * 4,
    allow_negative_turn=True,
  )

  assert result.status is MocShockBoundaryFitStatus.GEOMETRY_FAILURE
  assert not result.converged
  assert 'tangent disagrees' in result.message
####


def test_closed_post_shock_field_requires_explicit_boundary_edges() -> None:
  shock_fit, continuation, nodes, cells = _closed_post_shock_candidate()

  result = validate_closed_post_shock_field(
    continuation,
    shock_fit,
    nodes,
    cells,
  )

  assert result.status is MocPostShockClosureStatus.CONVERGED_CLOSED
  assert result.converged
  assert result.physical_closure_verified
  assert result.topology.forms_closed_zone
  assert result.pressure_loss_verified
  assert result.state_sampling_available
  assert len(result.shock_boundary_states) == len(result.shock_boundary_points_m)
  assert len(result.axis_boundary_states) == len(result.axis_boundary_points_m)
  chain_cell = result.as_chain_cell(start_x_m=0.5, end_x_m=1.2)
  assert chain_cell.geometry_fidelity is MocChainGeometryFidelity.RESOLVED_PLANAR_MOC
  assert chain_cell.physical_closure is MocCellClosureStatus.CLOSED
  assert chain_cell.continuation_boundary_kind is MocChainBoundaryKind.CENTERLINE_TRACE
  assert len(chain_cell.continuation_boundary) == len(result.axis_boundary_states)
  assert chain_cell.resolved
  report = result.as_report()
  assert report['state_sampling_available'] is True
  assert report['topology_forms_closed_zone'] is True
####


def test_closed_post_shock_field_rejects_pressure_outside_fitted_shock_loss():
  shock_fit, continuation, nodes, cells = _closed_post_shock_candidate()
  tampered_nodes = (
    replace(
      nodes[0],
      total_pressure_Pa=nodes[0].total_pressure_Pa * 1.01,
    ),
    *nodes[1:],
  )

  result = validate_closed_post_shock_field(
    continuation,
    shock_fit,
    tampered_nodes,
    cells,
  )

  assert result.status is MocPostShockClosureStatus.PRESSURE_FAILURE
  assert result.physical_closure_verified is False
  assert result.state_sampling_available is False
  assert 'outside the fitted downstream boundary pressure range' in result.message
####


def test_closed_post_shock_field_binds_nonuniform_boundary_pressure_lineage():
  shock_fit, continuation, nodes, cells = _closed_post_shock_candidate(
    (100000.0, 110000.0, 120000.0, 130000.0),
  )
  result = validate_closed_post_shock_field(
    continuation,
    shock_fit,
    nodes,
    cells,
  )

  expected_pressure = tuple(
    sample.downstream_total_pressure_Pa
    for sample in shock_fit.boundary_states
  )
  assert result.status is MocPostShockClosureStatus.CONVERGED_CLOSED
  assert result.shock_boundary_total_pressure_Pa == pytest.approx(
    expected_pressure
  )
  assert result.axis_boundary_total_pressure_Pa == pytest.approx(
    expected_pressure
  )

  wrong_pressure = 0.5 * (expected_pressure[0] + expected_pressure[1])
  tampered_nodes = tuple(
    replace(node, total_pressure_Pa=wrong_pressure)
    if node.point_m == shock_fit.boundary_states[0].point_m
    else node
    for node in nodes
  )
  rejected = validate_closed_post_shock_field(
    continuation,
    shock_fit,
    tampered_nodes,
    cells,
  )
  assert rejected.status is MocPostShockClosureStatus.PRESSURE_FAILURE
  assert 'shock boundary sample 0 total pressure' in rejected.message
####


def test_shock_seeded_post_shock_field_closes_a_characteristic_fan() -> None:
  samples = _prescribed_boundary()
  shock_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=samples,
    shock_angle_residuals_rad=(0.0,) * len(samples),
    maximum_shock_angle_residual_rad=0.0,
  )

  result = assemble_post_shock_characteristic_field(shock_fit)

  assert isinstance(result, MocPostShockCharacteristicFieldResult)
  assert result.status is MocPostShockFieldStatus.CONVERGED_CLOSED
  assert result.converged
  assert result.physical_closure_verified
  assert result.characteristic_layer_count == 3
  assert result.node_count == 7
  assert result.cell_count == 9
  assert result.topology.connected
  assert result.topology.forms_closed_zone
  assert result.topology.nonmanifold_edge_count == 0
  assert result.minimum_forward_margin_m is not None
  assert result.minimum_forward_margin_m > 0.0
  assert result.pressure_loss_verified
  assert not result.upstream_shock_coupling_verified
  assert result.state_sampling_available
  assert result.domain_x_extent_m is not None
  assert result.domain_x_extent_m[1] > result.domain_x_extent_m[0]
  assert result.domain_y_extent_m == pytest.approx((0.0, 0.165), abs=1.0e-10)
  report = result.as_report()
  assert report['topology_forms_closed_zone'] is True
  assert report['domain_x_extent_m'] == pytest.approx(result.domain_x_extent_m)
  assert report['continuation_boundary_sample_count'] == len(
    result.continuation_boundary_states
  )
  assert all(node.total_pressure_Pa is not None for node in result.nodes)
  assert result.terminal_centerline_state is not None
  chain_cell = result.as_chain_cell(start_x_m=samples[0].point_m[0], end_x_m=1.5)
  assert chain_cell.resolved
  with pytest.raises(ValueError, match='upstream shock states'):
    result.as_coupled_chain_cell(start_x_m=samples[0].point_m[0], end_x_m=1.5)
  ####
  with pytest.raises(ValueError, match='reserved closure keys'):
    result.as_chain_cell(
      start_x_m=samples[0].point_m[0],
      end_x_m=1.5,
      diagnostics={'physical_closure_verified': False},
    )
  ####
####


def test_shock_seeded_field_does_not_promote_internal_characteristic_as_ambient_edge() -> None:
  samples = _prescribed_boundary()
  shock_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=samples,
    shock_angle_residuals_rad=(0.0,) * len(samples),
    maximum_shock_angle_residual_rad=0.0,
  )
  field = assemble_post_shock_characteristic_field(shock_fit)

  result = validate_post_shock_ambient_boundary(field, shock_fit, 101325.0)

  assert result.status is MocAmbientBoundaryStatus.PRESSURE_FAILURE
  assert not result.converged
  assert len(result.points_m) == 5
  assert result.maximum_absolute_pressure_residual is not None
  assert result.maximum_absolute_pressure_residual > 1.0
  assert 'outer perimeter validation failed' in result.message
####


def test_shock_seeded_field_rejects_nonforward_signed_shock_characteristics() -> None:
  points = _fitted_attached_boundary()
  upstream_states = tuple(
    CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.2,
      mach=2.0,
      gamma=1.4,
    )
    for point in points
  )
  shock_fit = fit_attached_shock_boundary(
    upstream_states,
    (100000.0,) * 4,
    points,
    (0.0,) * 4,
    allow_negative_turn=True,
  )

  result = assemble_post_shock_characteristic_field(shock_fit)

  assert result.status is MocPostShockFieldStatus.GEOMETRY_FAILURE
  assert not result.converged
  assert 'behind_first_ray' in result.message
  assert result.failed_layer_index == 0
  assert result.failed_boundary_index == 0
  diagnostic = result.failed_point_result
  assert diagnostic is not None
  assert diagnostic.intersection_status == 'behind_first_ray'
  assert diagnostic.ray_parameter_a_m is not None
  assert diagnostic.ray_parameter_a_m < 0.0
  assert diagnostic.ray_parameter_b_m is not None
  assert diagnostic.ray_parameter_b_m > 0.0
  assert diagnostic.ray_angle_a_rad is not None
  assert diagnostic.ray_angle_b_rad is not None
####


def test_shock_seeded_post_shock_field_rejects_nonconverged_fit() -> None:
  result = assemble_post_shock_characteristic_field(
    fit_attached_shock_boundary(
      (),
      (),
      (),
      (),
    )
  )

  assert result.status is MocPostShockFieldStatus.SHOCK_FIT_REQUIRED
  assert not result.converged
  assert 'converged shock fit' in result.message
####


def _next_chain_field(handoff) -> MocPostShockChainCellSolve:
  points = (
    (1.20, 0.20),
    (1.22, 0.14),
    (1.24, 0.08),
    (1.26, 0.04),
    (1.28, 0.0),
  )
  angles = (-0.30, -0.20, -0.10, -0.05, 0.0)
  samples = tuple(
    MocPostShockBoundaryState(
      point_m=point,
      state=CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=angle,
        mach=2.0,
        gamma=1.4,
      ),
      upstream_total_pressure_Pa=1.8e6,
      downstream_total_pressure_Pa=1.6e6,
    )
    for point, angle in zip(points, angles, strict=True)
  )
  fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=samples,
    shock_angle_residuals_rad=(0.0,) * len(samples),
    maximum_shock_angle_residual_rad=0.0,
    upstream_states=tuple(
      CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=-0.35 + 0.08 * index,
        mach=2.0,
        gamma=1.4,
      )
      for index, point in enumerate(points)
    ),
    upstream_total_pressure_Pa=(1.8e6,) * len(samples),
  )
  return MocPostShockChainCellSolve(
    field=assemble_post_shock_characteristic_field(
      fit,
      incoming_handoff=handoff,
    ),
    end_x_m=2.0,
  )
####


def test_post_shock_chain_re_solves_with_state_and_pressure_handoff() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)
  assert seed_field.as_chain_cell(
    start_x_m=0.7,
    end_x_m=1.0,
  ).continuation_boundary_kind is MocChainBoundaryKind.POST_SHOCK_FIELD_PERIMETER
  calls: list[tuple[int, int, float]] = []

  def solve_next(current, index, handoff):
    calls.append((index, len(handoff), handoff[0].total_pressure_Pa))
    if index == 3:
      return None
    ####
    return _next_chain_field(handoff)
  ####

  result = continue_post_shock_characteristic_chain(
    seed_field,
    solve_next,
    start_x_m=0.7,
    end_x_m=1.0,
  )

  assert result.status is MocChainStatus.SOLVER_TERMINATED
  assert result.termination_reason is MocChainTerminationReason.SOLVER_RETURNED_NO_NEXT_CELL
  assert result.cell_count == 2
  assert result.resolved
  assert all(cell.carries_state for cell in result.cells)
  assert calls == [
    (2, 5, pytest.approx(1.8e6)),
    (3, 6, pytest.approx(1.6e6)),
  ]
####


def test_post_shock_planner_records_exact_handoff_steps_without_promotion_claim() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)

  planner = plan_post_shock_characteristic_chain(
    seed_field,
    lambda _current, index, handoff: (
      None if index == 3 else _next_chain_field(handoff)
    ),
    start_x_m=0.7,
    end_x_m=1.0,
    planner_kind=MocChainPlannerKind.PRESCRIBED_BOUNDARY_MOCK,
  )

  assert planner.chain.resolved
  assert planner.chain.cell_count == 2
  assert planner.planner_kind is MocChainPlannerKind.PRESCRIBED_BOUNDARY_MOCK
  assert planner.production_claim_allowed is False
  assert [step.next_cell_index for step in planner.steps] == [2, 3]
  assert [step.incoming_handoff_sample_count for step in planner.steps] == [5, 6]
  assert all(step.incoming_handoff_fingerprint for step in planner.steps)
  assert len({step.incoming_handoff_fingerprint for step in planner.steps}) == 2
  assert all(
    step.boundary_kind is MocChainBoundaryKind.POST_SHOCK_FIELD_PERIMETER
    for step in planner.steps
  )
  assert planner.handoff_links_verified is True
  assert all(
    step.result_handoff_fingerprint
    for step in planner.steps[:1]
  )
  assert all(
    step.incoming_handoff_link_verified is True
    for step in planner.steps[1:]
  )
  assert [step.result_kind for step in planner.steps] == [
    'field-solve-returned',
    'no-cell-returned',
  ]
  assert [step.result_status for step in planner.steps] == [
    'converged_closed',
    'none',
  ]
  assert planner.steps[0].result_end_x_m == pytest.approx(2.0)
  assert planner.steps[1].result_end_x_m is None
####


def test_prescribed_post_shock_chain_mock_is_reusable_and_nonproduction() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)
  mock = MocPrescribedPostShockChainMock()

  planner = plan_prescribed_post_shock_chain_mock(
    seed_field,
    start_x_m=0.7,
    end_x_m=1.0,
    mock=mock,
  )

  assert planner.resolved
  assert planner.chain.status is MocChainStatus.SOLVER_TERMINATED
  assert planner.chain.termination_reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert planner.chain.cell_count == 1
  assert [step.next_cell_index for step in planner.steps] == [2]
  assert planner.steps[0].result_kind == 'termination-returned'
  assert planner.steps[0].result_status == 'open-physical-closure'
  assert planner.steps[0].result_physical_termination is False
  assert planner.planner_kind is MocChainPlannerKind.PRESCRIBED_BOUNDARY_MOCK
  assert planner.production_claim_allowed is False
  assert planner.diagnostics['prescribed_chain_mock']['planning_only'] is True
  assert planner.diagnostics['prescribed_chain_mock']['production_claim_allowed'] is False
  assert planner.diagnostics['prescribed_chain_mock']['claim_fidelity_ceiling'] == (
    MocChainGeometryFidelity.PRESCRIBED_BOUNDARY_DIAGNOSTIC.value
  )
  assert planner.diagnostics['prescribed_chain_mock']['free_boundary_verified'] is False
  assert planner.diagnostics['prescribed_chain_mock']['physical_chain_promotion_allowed'] is False
  assert planner.handoff_links_verified is None
  assert planner.chain.diagnostics['post_shock_field_status'] == 'geometry_failure'
  assert 'behind_first_ray' in planner.chain.diagnostics['post_shock_field_message']
  assert planner.chain.diagnostics['chain_promotion_blocked'] is True
  assert planner.chain.diagnostics['production_claim_allowed'] is False
####


def test_prescribed_post_shock_chain_mock_scales_without_changing_its_claim_ceiling() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)
  mock = MocPrescribedPostShockChainMock(total_cell_count=5)

  planner = plan_prescribed_post_shock_chain_mock(
    seed_field,
    start_x_m=0.7,
    end_x_m=1.0,
    mock=mock,
  )

  assert planner.resolved
  assert planner.chain.cell_count == 1
  assert planner.chain.termination_reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert [step.next_cell_index for step in planner.steps] == [2]
  assert planner.steps[0].result_kind == 'termination-returned'
  assert planner.handoff_links_verified is None
  fixture_report = planner.diagnostics['prescribed_chain_mock']
  assert fixture_report['total_cell_count_including_seed'] == 5
  assert fixture_report['claim_fidelity_ceiling'] == (
    MocChainGeometryFidelity.PRESCRIBED_BOUNDARY_DIAGNOSTIC.value
  )
  assert fixture_report['free_boundary_verified'] is False
  assert fixture_report['physical_chain_promotion_allowed'] is False
  assert planner.production_claim_allowed is False
####


def test_prescribed_post_shock_chain_mock_reports_height_schedule_before_closure_block() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)
  mock = MocPrescribedPostShockChainMock(
    total_cell_count=4,
    shock_geometry_scale_per_cell=0.10,
  )

  planner = plan_prescribed_post_shock_chain_mock(
    seed_field,
    start_x_m=0.7,
    end_x_m=1.0,
    mock=mock,
  )

  assert planner.resolved
  assert planner.chain.cell_count == 1
  assert planner.chain.termination_reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  fixture_report = planner.diagnostics['prescribed_chain_mock']
  assert fixture_report['shock_geometry_scale_per_cell'] == pytest.approx(0.10)
  assert fixture_report['shock_geometry_scale_schedule'] == [
    {'cell_index': 2, 'scale': pytest.approx(1.0)},
    {'cell_index': 3, 'scale': pytest.approx(1.1)},
    {'cell_index': 4, 'scale': pytest.approx(1.2)},
  ]
  assert fixture_report['upstream_pressure_model'] == (
    'normalized-index-resampling-of-exact-incoming-handoff'
  )
  assert fixture_report['claim_fidelity_ceiling'] == (
    MocChainGeometryFidelity.PRESCRIBED_BOUNDARY_DIAGNOSTIC.value
  )
  assert fixture_report['free_boundary_verified'] is False
  assert fixture_report['physical_chain_promotion_allowed'] is False
  assert planner.handoff_links_verified is None
  assert planner.production_claim_allowed is False
  assert mock.shock_geometry_scale_for_cell(2) == pytest.approx(1.0)
  assert mock.shock_geometry_scale_for_cell(3) == pytest.approx(1.1)
  assert mock.shock_geometry_scale_for_cell(4) == pytest.approx(1.2)
  assert planner.chain.diagnostics['pressure_loss_verified'] is True
  assert planner.chain.diagnostics['chain_promotion_blocked'] is True
####


def test_prescribed_post_shock_chain_mock_accepts_an_explicit_geometry_schedule() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)
  mock = MocPrescribedPostShockChainMock(
    total_cell_count=4,
    cell_axial_lengths_m=(0.45, 0.55, 0.65),
    shock_start_offsets_m=(0.12, 0.16, 0.20),
    shock_geometry_scales_per_cell=(1.0, 0.8, 0.6),
    # An explicit schedule must take precedence over the legacy linear law.
    shock_geometry_scale_per_cell=-1.0,
  )

  planner = plan_prescribed_post_shock_chain_mock(
    seed_field,
    start_x_m=0.7,
    end_x_m=1.0,
    mock=mock,
  )

  assert planner.resolved
  assert planner.chain.cell_count == 1
  assert planner.chain.termination_reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert tuple(cell.end_x_m for cell in planner.chain.cells) == pytest.approx((1.0,))
  assert mock.cell_axial_length_for_cell(3) == pytest.approx(0.55)
  assert mock.shock_start_offset_for_cell(4) == pytest.approx(0.20)
  assert mock.shock_geometry_scale_for_cell(2) == pytest.approx(1.0)
  report = mock.as_report()
  assert report['geometry_schedule_model'] == 'explicit-per-cell-schedule'
  assert report['cell_axial_lengths_m'] == pytest.approx((0.45, 0.55, 0.65))
  assert report['shock_start_offsets_m'] == pytest.approx((0.12, 0.16, 0.20))
  assert report['shock_geometry_scales_per_cell'] == pytest.approx((1.0, 0.8, 0.6))
  assert report['per_cell_geometry_schedule'] == [
    {
      'cell_index': 2,
      'axial_length_m': pytest.approx(0.45),
      'shock_start_offset_m': pytest.approx(0.12),
      'shock_geometry_scale': pytest.approx(1.0),
    },
    {
      'cell_index': 3,
      'axial_length_m': pytest.approx(0.55),
      'shock_start_offset_m': pytest.approx(0.16),
      'shock_geometry_scale': pytest.approx(0.8),
    },
    {
      'cell_index': 4,
      'axial_length_m': pytest.approx(0.65),
      'shock_start_offset_m': pytest.approx(0.20),
      'shock_geometry_scale': pytest.approx(0.6),
    },
  ]
  assert planner.production_claim_allowed is False
####


def test_prescribed_post_shock_chain_mock_exposes_explicit_pressure_mapping() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)
  seed_cell = seed_field.as_chain_cell(start_x_m=0.7, end_x_m=1.0)
  mock = MocPrescribedPostShockChainMock(
    shock_pressure_coordinates=(0.0, 0.10, 0.45, 0.80, 1.0),
  )
  incoming_pressures = (1.8e6, 1.7e6, 1.5e6, 1.2e6, 1.0e6)
  incoming_handoff = tuple(
    replace(sample, total_pressure_Pa=pressure)
    for sample, pressure in zip(
      seed_cell.continuation_boundary,
      incoming_pressures,
      strict=True,
    )
  )

  mapped = mock.incoming_total_pressure_at_shock_samples(incoming_handoff)

  assert mapped == pytest.approx((1.8e6, 1.76e6, 1.54e6, 1.16e6, 1.0e6))
  report = mock.as_report()
  assert report['shock_pressure_coordinates'] == pytest.approx(
    (0.0, 0.10, 0.45, 0.80, 1.0)
  )
  assert report['upstream_pressure_coordinate_model'] == (
    'explicit-normalized-shock-sample-coordinate-from-exact-incoming-handoff'
  )
####


def test_prescribed_post_shock_chain_mock_rejects_invalid_pressure_coordinates() -> None:
  with pytest.raises(ValueError, match='must match the shock sample count'):
    MocPrescribedPostShockChainMock(
      shock_pressure_coordinates=(0.0, 0.5, 1.0),
    )
  ####
  with pytest.raises(ValueError, match='start at zero and end at one'):
    MocPrescribedPostShockChainMock(
      shock_pressure_coordinates=(0.1, 0.4, 0.6, 0.8, 1.0),
    )
  ####
  with pytest.raises(ValueError, match='strictly increasing'):
    MocPrescribedPostShockChainMock(
      shock_pressure_coordinates=(0.0, 0.2, 0.2, 0.8, 1.0),
    )
  ####
####


def test_prescribed_post_shock_chain_mock_rejects_an_incomplete_geometry_schedule() -> None:
  with pytest.raises(ValueError, match='cell_axial_lengths_m must contain one value'):
    MocPrescribedPostShockChainMock(
      total_cell_count=4,
      cell_axial_lengths_m=(0.45, 0.55),
    )
  ####

  with pytest.raises(ValueError, match='continued-cell shock geometry must fit'):
    MocPrescribedPostShockChainMock(
      total_cell_count=2,
      cell_axial_lengths_m=(0.20,),
      shock_start_offsets_m=(0.19,),
    )
  ####
####


def test_solver_generated_post_shock_reference_blocks_unclosed_seed() -> None:
  generated = solve_uniform_attached_shock_field(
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
    sample_count=9,
    allow_negative_turn=True,
  )
  seed_field = generated.field
  assert seed_field is not None
  assert seed_field.status is MocPostShockFieldStatus.GEOMETRY_FAILURE
  assert not seed_field.upstream_shock_coupling_verified
  assert 'behind_first_ray' in seed_field.message
  assert seed_field.physical_closure_status == 'not_closed'

  reference = MocSolverGeneratedPostShockChainReference(total_cell_count=5)
  planner = plan_solver_generated_post_shock_chain_reference(
    seed_field,
    start_x_m=0.5,
    end_x_m=1.0,
    reference=reference,
  )

  assert not planner.resolved
  assert planner.chain.status is MocChainStatus.INVALID_INPUT
  assert planner.chain.termination_reason is MocChainTerminationReason.INVALID_INPUT
  assert planner.chain.cell_count == 0
  assert 'seed field is not converged' in planner.chain.message
  assert planner.planner_kind is MocChainPlannerKind.SOLVER_GENERATED_REFERENCE
  assert planner.production_claim_allowed is False
  assert planner.handoff_links_verified is None
  assert planner.steps == ()
  assert planner.diagnostics['solver_generated_chain_reference']['planning_only'] is True
  assert planner.diagnostics['solver_generated_chain_reference']['production_claim_allowed'] is False
  assert planner.diagnostics['solver_generated_chain_reference']['claim_fidelity_ceiling'] == (
    MocChainGeometryFidelity.RESOLVED_PLANAR_MOC.value
  )
  assert planner.diagnostics['solver_generated_chain_reference']['free_boundary_verified'] is False
  assert planner.diagnostics['solver_generated_chain_reference']['physical_chain_promotion_allowed'] is False
  assert planner.diagnostics['solver_generated_chain_reference']['upstream_pressure_model'] == (
    'normalized-shock-height-resampling-of-exact-incoming-handoff'
  )
  assert planner.chain.as_report()['cell_geometry'] == []
####


def test_solver_generated_reference_resamples_pressure_without_promoting_open_seed() -> None:
  generated = solve_uniform_attached_shock_field(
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
    sample_count=9,
    allow_negative_turn=True,
  )
  assert generated.field is not None
  assert generated.field.status is MocPostShockFieldStatus.GEOMETRY_FAILURE
  with pytest.raises(ValueError, match='only a converged closed post-shock'):
    generated.field.as_chain_cell(start_x_m=0.5, end_x_m=1.0, cell_index=1)
  ####

  reference = MocSolverGeneratedPostShockChainReference(total_cell_count=2)
  incoming_handoff = tuple(
    MocChainBoundarySample(
      state=CharacteristicState(
        x_m=0.5 + 0.1 * index,
        y_m=0.5 - 0.1 * index,
        theta_rad=0.0,
        mach=2.0,
        gamma=1.4,
      ),
      total_pressure_Pa=1.0e6 + 0.25e6 * index,
    )
    for index in range(4)
  )
  pressure_trace = reference._resample_incoming_total_pressure(incoming_handoff)
  assert len(pressure_trace) == reference.sample_count
  assert pressure_trace[0] == pytest.approx(1.0e6)
  assert pressure_trace[4] == pytest.approx(1.375e6)
  assert pressure_trace[-1] == pytest.approx(1.75e6)
  assert reference._upstream_pressure_at((2.0, 0.25), pressure_trace) == pytest.approx(
    1.375e6
  )
  assert reference.as_report()['target_centerline_y_m'] == pytest.approx(0.0)
####


def test_field_coupled_post_shock_reference_uses_the_bounded_prior_field() -> None:
  generated = solve_uniform_attached_shock_field(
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
  assert generated.field is not None
  assert generated.field.status is MocPostShockFieldStatus.GEOMETRY_FAILURE
  reference = MocFieldCoupledPostShockChainReference()

  planner = plan_field_coupled_post_shock_chain_reference(
    generated.field,
    start_x_m=0.5,
    end_x_m=0.9,
    reference=reference,
  )

  assert planner.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert planner.production_claim_allowed is False
  assert planner.chain.cell_count == 0
  assert planner.chain.physical_termination is False
  assert planner.chain.termination_reason is MocChainTerminationReason.INVALID_INPUT
  assert planner.steps == ()
  assert planner.diagnostics['field_coupled_chain_reference']['upstream_state_model'] == (
    'bounded-previous-post-shock-field'
  )
  assert planner.diagnostics['upstream_field_replacement_policy'] == (
    'replace-only-after-complete-field-coupled-solve'
  )
####


def test_prescribed_chain_mock_keeps_fitted_shock_but_blocks_open_field() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)
  seed_cell = seed_field.as_chain_cell(start_x_m=0.7, end_x_m=1.0)
  mock = MocPrescribedPostShockChainMock()

  solved = mock.solve_next(seed_cell, 2, seed_cell.continuation_boundary)

  assert isinstance(solved, MocChainTerminationDecision)
  assert solved.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert solved.physical_termination is False
  assert solved.diagnostics['shock_fit_status'] == 'converged_fitted'
  assert solved.diagnostics['shock_fit_converged'] is True
  assert solved.diagnostics['maximum_shock_angle_residual_rad'] < 1.0e-8
  assert solved.diagnostics['post_shock_field_status'] == 'geometry_failure'
  assert 'behind_first_ray' in solved.diagnostics['post_shock_field_message']
  assert solved.diagnostics['pressure_loss_verified'] is True
  assert solved.diagnostics['incoming_handoff_total_pressure_Pa'] == [
    sample.total_pressure_Pa for sample in seed_cell.continuation_boundary
  ]
  assert solved.diagnostics['chain_promotion_blocked'] is True
  assert solved.diagnostics['production_claim_allowed'] is False
####


def test_prescribed_chain_mock_rejects_geometry_without_attached_fit() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)
  seed_cell = seed_field.as_chain_cell(start_x_m=0.7, end_x_m=1.0)
  mock = MocPrescribedPostShockChainMock(
    shock_ordinates_m=(0.20, 0.14, 0.08, 0.04, 0.0),
  )

  with pytest.raises(ValueError, match='rejected its shock geometry'):
    mock.solve_next(seed_cell, 2, seed_cell.continuation_boundary)
  ####
####


def test_post_shock_chain_accepts_explicit_physical_termination() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)

  result = continue_post_shock_characteristic_chain(
    seed_field,
    lambda _current, _index, _handoff: MocChainTerminationDecision(
      physical_termination=True,
      message='post-shock pressure and angle tolerances reached',
    ),
    start_x_m=0.7,
    end_x_m=1.0,
  )

  assert result.status is MocChainStatus.PHYSICALLY_TERMINATED
  assert result.termination_reason is MocChainTerminationReason.PHYSICAL_TERMINATION
  assert result.physical_termination is True
  assert result.cell_count == 1
  assert result.resolved
####


def test_post_shock_chain_rejects_a_changed_state_handoff() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)

  def solve_next(_current, _index, handoff):
    solved = _next_chain_field(handoff)
    field = solved.field
    changed_states = list(field.incoming_handoff_states)
    changed_states[0] = CharacteristicState(
      x_m=changed_states[0].x_m,
      y_m=changed_states[0].y_m,
      theta_rad=changed_states[0].theta_rad + 0.01,
      mach=changed_states[0].mach,
      gamma=changed_states[0].gamma,
    )
    return MocPostShockChainCellSolve(
      field=replace(field, incoming_handoff_states=tuple(changed_states)),
      end_x_m=2.0,
    )
  ####

  result = continue_post_shock_characteristic_chain(
    seed_field,
    solve_next,
    start_x_m=0.7,
    end_x_m=1.0,
  )

  assert result.status is MocChainStatus.SOLVER_FAILURE
  assert result.termination_reason is MocChainTerminationReason.SOLVER_ERROR
  assert 'changed consumed state sample' in result.message
####


def test_post_shock_chain_rejects_a_reused_upstream_field_domain() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)

  def solve_next(_current, _index, handoff):
    solved = _next_chain_field(handoff)
    reused_points = tuple(
      (point[0] - 0.25, point[1])
      for point in solved.field.shock_boundary_points_m
    )
    return MocPostShockChainCellSolve(
      field=replace(solved.field, shock_boundary_points_m=reused_points),
      end_x_m=2.0,
    )
  ####

  result = continue_post_shock_characteristic_chain(
    seed_field,
    solve_next,
    start_x_m=0.7,
    end_x_m=1.0,
  )

  assert result.status is MocChainStatus.SOLVER_FAILURE
  assert result.termination_reason is MocChainTerminationReason.SOLVER_ERROR
  assert 'start strictly downstream' in result.message
####


def test_post_shock_chain_rejects_a_total_pressure_reset() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)

  def solve_next(_current, _index, handoff):
    solved = _next_chain_field(handoff)
    return MocPostShockChainCellSolve(
      field=replace(
        solved.field,
        upstream_boundary_total_pressure_Pa=(2.0e6,) * 5,
      ),
      end_x_m=2.0,
    )
  ####

  result = continue_post_shock_characteristic_chain(
    seed_field,
    solve_next,
    start_x_m=0.7,
    end_x_m=1.0,
  )

  assert result.status is MocChainStatus.SOLVER_FAILURE
  assert result.termination_reason is MocChainTerminationReason.SOLVER_ERROR
  assert 'reset total pressure' in result.message
####


def test_open_post_shock_zone_is_rejected_when_its_first_layer_is_unclosed() -> None:
  shock_fit, continuation, _nodes, _cells = _closed_post_shock_candidate()
  first_layer = assemble_post_shock_first_layer(continuation)
  open_zone = assemble_post_shock_characteristic_zone(
    continuation,
    first_layer,
    shock_fit.boundary_states,
  )

  result = validate_closed_post_shock_field(
    continuation,
    shock_fit,
    open_zone.nodes,
    open_zone.cells,
  )

  assert first_layer.status is MocPostShockFirstLayerStatus.GEOMETRY_FAILURE
  assert open_zone.status is MocPostShockZoneStatus.INVALID_INPUT
  assert open_zone.nodes == ()
  assert open_zone.cells == ()
  assert result.status is MocPostShockClosureStatus.INVALID_INPUT
  assert not result.converged
  assert 'requires characteristic nodes' in result.message
####


def test_post_shock_first_downstream_cross_layer_is_explicitly_partial() -> None:
  continuation = continue_post_shock_characteristics_to_centerline(_prescribed_boundary())

  result = assemble_post_shock_first_layer(continuation)

  assert result.status is MocPostShockFirstLayerStatus.CONVERGED_FIRST_LAYER
  assert result.converged
  assert len(result.crossings) == 3
  assert result.minimum_forward_margin_m is not None
  assert result.minimum_forward_margin_m > 0.0
  assert result.maximum_absolute_invariant_residual is not None
  assert result.maximum_absolute_invariant_residual < 1.0e-10
  assert 'physical closure remain pending' in result.message
####


def test_signed_uniform_first_layer_rejects_upstream_side_pairing() -> None:
  source = solve_uniform_attached_shock_field(
    CharacteristicState(0.5, 0.5, 0.2, 2.0, 1.4),
    100000.0,
    (0.5, 0.5),
    outer_downstream_flow_angle_rad=0.05,
    sample_count=9,
    allow_negative_turn=True,
  )
  assert source.shock_fit is not None
  assert source.field is not None
  continuation = continue_post_shock_characteristics_to_centerline(
    source.shock_fit.boundary_states
  )
  assert continuation.converged
  assert continuation.segments[-1].point_result.intersection_status == (
    'prescribed_centerline_endpoint'
  )

  first_layer = assemble_post_shock_first_layer(continuation)

  assert first_layer.status is MocPostShockFirstLayerStatus.GEOMETRY_FAILURE
  assert len(first_layer.crossings) == 1
  assert first_layer.crossings[0].point_result.point_m is not None
  assert first_layer.crossings[0].point_result.status is MocPrimitiveStatus.GEOMETRY_FAILURE
  assert first_layer.crossings[0].axis_source_state == (
    continuation.segments[0].centerline_state
  )
  assert first_layer.crossings[0].shock_source_state == (
    continuation.segments[1].shock_state
  )
  assert 'upstream side of the fitted shock' in first_layer.message
  assert not source.field.physical_closure_verified
####


def test_declared_zero_strength_centerline_endpoint_clears_pressure_gate_only() -> None:
  shock_fit, _continuation, _nodes, _cells = _closed_post_shock_candidate()
  terminal = shock_fit.boundary_states[-1]
  zero_strength_terminal = replace(
    terminal,
    downstream_total_pressure_Pa=terminal.upstream_total_pressure_Pa,
  )
  endpoint_fit = replace(
    shock_fit,
    boundary_states=(*shock_fit.boundary_states[:-1], zero_strength_terminal),
  )

  undeclared = assemble_post_shock_characteristic_field(endpoint_fit)
  declared = assemble_post_shock_characteristic_field(
    endpoint_fit,
    allow_zero_strength_endpoints=True,
  )

  assert undeclared.status is MocPostShockFieldStatus.PRESSURE_FAILURE
  assert declared.status is MocPostShockFieldStatus.GEOMETRY_FAILURE
  assert not declared.converged
  assert declared.maximum_post_shock_total_pressure_ratio == pytest.approx(1.0)
  assert 'intersection' in declared.message
  assert declared.physical_closure_status != 'closed'
####


def test_post_shock_characteristic_zone_assembles_connected_open_field() -> None:
  samples = _prescribed_boundary()
  continuation = continue_post_shock_characteristics_to_centerline(samples)
  first_layer = assemble_post_shock_first_layer(continuation)

  result = assemble_post_shock_characteristic_zone(
    continuation,
    first_layer,
    samples,
  )

  assert isinstance(result, MocPostShockCharacteristicZoneResult)
  assert result.status is MocPostShockZoneStatus.CONVERGED_OPEN
  assert result.converged
  assert result.characteristic_count == 2
  assert result.node_count == 6
  assert result.cell_count == 5
  assert result.topology.connected
  assert result.topology.forms_closed_zone
  assert result.topology.nonmanifold_edge_count == 0
  assert result.physical_closure_status == 'open'
  assert result.shock_closure_status == 'prescribed-boundary-first-layer'
  assert result.pressure_loss_verified
  assert result.minimum_post_shock_total_pressure_ratio == pytest.approx(0.9)
  assert result.maximum_post_shock_total_pressure_ratio == pytest.approx(0.9)
  assert 'fitted shock closure' in result.message
####


def test_post_shock_zone_preserves_samplewise_total_pressure_ratios() -> None:
  samples = tuple(
    MocPostShockBoundaryState(
      point_m=sample.point_m,
      state=sample.state,
      upstream_total_pressure_Pa=upstream,
      downstream_total_pressure_Pa=downstream,
    )
    for sample, upstream, downstream in zip(
      _prescribed_boundary(),
      (2.0e6, 2.1e6, 2.0e6, 1.9e6),
      (1.8e6, 1.7e6, 1.6e6, 1.5e6),
      strict=True,
    )
  )
  continuation = continue_post_shock_characteristics_to_centerline(samples)
  first_layer = assemble_post_shock_first_layer(continuation)

  result = assemble_post_shock_characteristic_zone(continuation, first_layer, samples)

  assert result.status is MocPostShockZoneStatus.CONVERGED_OPEN
  assert result.minimum_post_shock_total_pressure_ratio == pytest.approx(1.5 / 1.9)
  assert result.maximum_post_shock_total_pressure_ratio == pytest.approx(0.9)
####


def test_post_shock_continuation_requires_total_pressure_loss() -> None:
  samples = list(_prescribed_boundary())
  samples[-1] = MocPostShockBoundaryState(
    point_m=samples[-1].point_m,
    state=samples[-1].state,
    upstream_total_pressure_Pa=1.8e6,
    downstream_total_pressure_Pa=1.8e6,
  )

  result = continue_post_shock_characteristics_to_centerline(samples)

  assert result.status is MocPostShockContinuationStatus.INVALID_INPUT
  assert 'strict total-pressure loss' in result.message
####


def test_post_shock_continuation_requires_centerline_terminal_sample() -> None:
  samples = list(_prescribed_boundary())
  samples[-1] = MocPostShockBoundaryState(
    point_m=(0.82, 0.01),
    state=CharacteristicState(
      x_m=0.82,
      y_m=0.01,
      theta_rad=0.0,
      mach=2.0,
      gamma=1.4,
    ),
    upstream_total_pressure_Pa=2.0e6,
    downstream_total_pressure_Pa=1.8e6,
  )

  result = continue_post_shock_characteristics_to_centerline(samples)

  assert result.status is MocPostShockContinuationStatus.INVALID_INPUT
  assert 'final post-shock boundary sample must lie on the symmetry line' in result.message
####


def test_strict_chain_mode_rejects_a_prescribed_upstream_boundary() -> None:
  seed_fit = MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=_prescribed_boundary(),
    shock_angle_residuals_rad=(0.0,) * 4,
    maximum_shock_angle_residual_rad=0.0,
  )
  seed_field = assemble_post_shock_characteristic_field(seed_fit)

  result = continue_post_shock_characteristic_chain(
    seed_field,
    lambda _current, _index, _handoff: None,
    start_x_m=0.7,
    end_x_m=1.0,
    require_upstream_shock_coupling=True,
  )

  assert result.status is MocChainStatus.STATE_BOUNDARY
  assert result.termination_reason is MocChainTerminationReason.STATE_NOT_CARRIED
  assert 'upstream shock states' in result.message
####
