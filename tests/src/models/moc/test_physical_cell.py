from __future__ import annotations

from dataclasses import replace
from math import atan2, pi, tan

import pytest

from exhaust_plume.models.moc import (
  CharacteristicState,
  CharacteristicFamily,
  MocChainBoundarySample,
  MocAmbientClosedChainSourceMode,
  MocAmbientClosedPostShockChainCandidate,
  MocAmbientBoundarySample,
  MocBoundedUpstreamFieldSource,
  MocChainContinuationPolicy,
  MocChainPlannerKind,
  MocChainTerminationDecision,
  MocChainTerminationReason,
  MocCharacteristicCell,
  MocCharacteristicNode,
  MocPhysicalPostShockFieldResult,
  MocPhysicalPostShockFieldStatus,
  MocPhysicalPostShockFieldContinuationSolve,
  MocReflectedTracePolarity,
  MocPhysicalPostShockTerminalPatchTransitionResult,
  MocTerminalReflectionPatchAmbientClosureChainReference,
  MocTerminalReflectionPatchPhysicalFieldStatus,
  MocMixedRegimeControlSection,
  MocMixedRegimeDownstreamConditionKind,
  MocMixedRegimeDownstreamPerimeterSpec,
  MocMixedRegimeFieldSample,
  MocPrescribedMixedRegimeClosureMock,
  MocPrescribedAmbientClosedPostShockChainMock,
  MocSolverGeneratedMixedRegimeClosureReference,
  MocSolverGeneratedVariableEntropyMixedRegimeClosureReference,
  MocSolverGeneratedAmbientClosedPostShockChainReference,
  MocPostShockBoundaryState,
  MocPrimitiveStatus,
  MocShockBoundaryFitResult,
  MocShockBoundaryFitStatus,
  CharacteristicPointResult,
  assemble_ambient_boundary_post_shock_field,
  assemble_ambient_boundary_post_shock_field_with_centerline_reflection,
  assemble_terminal_trace_centerline_patch,
  compare_centerline_seam,
  build_reflected_trace_compression_profile,
  build_terminal_reflection_patch_upstream_source,
  centerline_characteristic_point,
  continue_ambient_closed_post_shock_chain,
  classify_reflected_trace_polarity,
  march_post_shock_ambient_boundary,
  plan_ambient_closed_post_shock_chain,
  plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure,
  plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure_with_mixed_regime,
  plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure_with_planar_handoff,
  plan_solver_generated_ambient_closed_post_shock_chain_reference,
  plan_prescribed_ambient_closed_post_shock_chain_mock,
  plan_ambient_closed_post_shock_chain_terminal_patch,
  plan_ambient_closed_post_shock_chain_terminal_patch_with_planar_handoff,
  plan_ambient_closed_post_shock_chain_terminal_patch_mock,
  plan_ambient_closed_post_shock_chain_terminal_patch_reference,
  solve_marched_attached_shock_field,
  solve_marched_attached_shock_with_ambient_centerline_physical_field,
  solve_marched_attached_shock_with_ambient_centerline_physical_field_from_terminal_reflection_patch,
  solve_attached_compression_to_turn,
  solve_uniform_attached_shock_field,
  solve_ambient_closed_post_shock_chain_cell_from_physical_field_terminal_patch_or_termination,
  solve_ambient_closed_post_shock_chain_cell_from_terminal_reflection_patch_ambient_closure_or_termination,
  solve_ambient_closed_post_shock_chain_cell_from_candidate_or_termination,
  solve_ambient_closed_post_shock_terminal_patch_transition,
  solve_ambient_closed_post_shock_chain_cell_from_physical_field_or_termination,
  validate_ambient_pressure_boundary,
  validate_moc_mesh,
)
from exhaust_plume.models.moc.physical_cell import (
  _CELL_SAMPLES_TOLERANCE_CACHE_LIMIT,
  _build_point_spatial_index,
  _first_point_index_within_tolerance,
)
from exhaust_plume.models.moc.primitives import inverse_prandtl_meyer_angle_rad


def test_cell_sample_point_index_preserves_radius_and_source_order() -> None:
  tolerance = 1.0e-10
  source_points = (
    (tolerance, 0.0),
    (-tolerance, 0.0),
    (0.0, 1.0001 * tolerance),
  )
  spatial_index = _build_point_spatial_index(source_points, tolerance)
  assert spatial_index is not None
  assert _first_point_index_within_tolerance(
    (0.0, 0.0),
    source_points,
    spatial_index,
    tolerance,
  ) == 0
  assert _first_point_index_within_tolerance(
    (0.0, 2.0002 * tolerance),
    source_points,
    spatial_index,
    tolerance,
  ) is None

  unindexable_points = ((1.0, 0.0),)
  tiny_tolerance = 1.0e-309
  unindexable_index = _build_point_spatial_index(
    unindexable_points,
    tiny_tolerance,
  )
  assert unindexable_index is None
  assert _first_point_index_within_tolerance(
    unindexable_points[0],
    unindexable_points,
    unindexable_index,
    tiny_tolerance,
  ) == 0
####


def test_centerline_seam_comparison_reports_pointwise_residuals() -> None:
  expected = tuple(
    MocChainBoundarySample(
      state=CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=0.0,
        mach=2.0,
        gamma=1.4,
      ),
      total_pressure_Pa=1.0e6,
    )
    for point in ((1.0, 0.2), (1.5, 0.1), (2.0, 0.0))
  )
  actual = tuple(
    MocChainBoundarySample(
      state=replace(
        sample.state,
        x_m=sample.state.x_m + (0.004 if index == 1 else 0.0),
      ),
      total_pressure_Pa=sample.total_pressure_Pa,
    )
    for index, sample in enumerate(expected)
  )

  comparison = compare_centerline_seam(
    expected,
    actual,
    position_tolerance_m=3.0e-3,
    state_tolerance=1.0e-8,
  )

  assert comparison.verified is False
  assert comparison.first_mismatch_index == 1
  assert comparison.mismatch_kind == 'position'
  assert comparison.maximum_coordinate_residual_m == pytest.approx(0.004)
  assert comparison.maximum_absolute_state_residual == pytest.approx(0.0)
  assert comparison.maximum_absolute_total_pressure_residual_Pa == pytest.approx(0.0)
  assert comparison.maximum_relative_total_pressure_residual == pytest.approx(0.0)
  assert comparison.as_report()['verified'] is False
####


def _shock_fit() -> MocShockBoundaryFitResult:
  points = ((0.0, 0.5), (0.2, 0.25), (0.4, 0.0))
  states = tuple(
    MocPostShockBoundaryState(
      point_m=point,
      state=CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=0.0,
        mach=2.0,
        gamma=1.4,
      ),
      upstream_total_pressure_Pa=2.0e6,
      downstream_total_pressure_Pa=1.8e6,
    )
    for point in points
  )
  return MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=states,
    shock_angle_residuals_rad=(0.0,) * len(states),
    maximum_shock_angle_residual_rad=0.0,
  )
####


def test_coupled_post_shock_field_rejects_an_outer_boundary_without_axis_end() -> None:
  ambient_pressure = 100000.0
  mach = 2.0
  gamma = 1.4
  total_pressure = ambient_pressure * (
    1.0 + 0.5 * (gamma - 1.0) * mach * mach
  ) ** (gamma / (gamma - 1.0))
  boundary = tuple(
    MocAmbientBoundarySample(
      point_m=(float(index), 0.5),
      state=CharacteristicState(
        x_m=float(index),
        y_m=0.5,
        theta_rad=0.0,
        mach=mach,
        gamma=gamma,
      ),
      total_pressure_Pa=total_pressure,
    )
    for index in range(3)
  )

  result = assemble_ambient_boundary_post_shock_field(
    _shock_fit(),
    boundary,
    ambient_pressure,
  )

  assert result.status is MocPhysicalPostShockFieldStatus.GEOMETRY_FAILURE
  assert not result.converged
  assert 'ambient boundary must terminate' in result.message
####


def test_coupled_post_shock_field_requires_an_accepted_ambient_trace() -> None:
  boundary = tuple(
    MocAmbientBoundarySample(
      point_m=(float(index), 0.5),
      state=CharacteristicState(
        x_m=float(index),
        y_m=0.5,
        theta_rad=pi / 4.0,
        mach=2.0,
        gamma=1.4,
      ),
      total_pressure_Pa=1.8e6,
    )
    for index in range(3)
  )

  result = assemble_ambient_boundary_post_shock_field(
    _shock_fit(),
    boundary,
    100000.0,
  )

  assert result.status is MocPhysicalPostShockFieldStatus.AMBIENT_BOUNDARY_FAILURE
  assert not result.converged
  assert result.ambient_boundary.pressure_residuals
####


def test_legacy_ambient_field_cannot_promote_without_family_orientation_evidence() -> None:
  boundary = tuple(
    MocAmbientBoundarySample(
      point_m=(float(index), 0.5),
      state=CharacteristicState(
        x_m=float(index),
        y_m=0.5,
        theta_rad=pi / 4.0,
        mach=2.0,
        gamma=1.4,
      ),
      total_pressure_Pa=1.8e6,
    )
    for index in range(3)
  )
  result = assemble_ambient_boundary_post_shock_field(
    _shock_fit(),
    boundary,
    100000.0,
  )
  legacy_converged = replace(
    result,
    status=MocPhysicalPostShockFieldStatus.CONVERGED_AMBIENT_CLOSED,
    message='synthetic legacy promotion probe',
  )

  assert legacy_converged.converged
  assert legacy_converged.physical_closure_verified is False
  with pytest.raises(ValueError, match='family orientation'):
    legacy_converged.as_chain_cell(start_x_m=0.0, end_x_m=1.0)
  ####
####


def _uniform_outward_reflected_shock(*, sample_count: int = 9):
  """Build the signed-turn geometry probe for the upper half-plane."""

  upstream = CharacteristicState(0.5, 0.5, 0.2, 2.0, 1.4)
  return solve_marched_attached_shock_field(
    lambda point: replace(upstream, x_m=point[0], y_m=point[1]),
    lambda _point: 100000.0,
    (0.5, 0.5),
    downstream_flow_angle_at=lambda _index, point: 0.05 * point[1] / 0.5,
    sample_count=sample_count,
    allow_negative_turn=True,
  )
####


def test_inward_upper_half_fixture_rejects_centerline_directed_shock_march() -> None:
  shock = solve_marched_attached_shock_field(
    lambda point: CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=-0.2,
      mach=2.0,
      gamma=1.4,
    ),
    lambda _point: 100000.0,
    (0.5, 0.5),
    downstream_flow_angle_at=lambda _index, point: 0.05 * point[1] / 0.5,
    sample_count=9,
  )

  assert shock.status.value == 'geometry_failure'
  assert shock.geometry_failure is not None
  assert shock.geometry_failure.shock_tangent_y_component > 0.0
  assert 'does not travel toward the centerline' in shock.message
####


def test_axis_corner_is_rejected_when_ambient_sample_is_not_downstream() -> None:
  shock = _uniform_outward_reflected_shock()
  assert shock.shock_fit is not None and shock.shock_fit.converged
  assert shock.field is not None and not shock.field.converged
  assert 'behind_first_ray' in shock.field.message
  first = shock.shock_fit.boundary_states[0]
  ambient_pressure = first.downstream_total_pressure_Pa / (
    1.0 + 0.5 * (first.state.gamma - 1.0) * first.state.mach**2
  ) ** (first.state.gamma / (first.state.gamma - 1.0))
  march = march_post_shock_ambient_boundary(
    shock.shock_fit,
    ambient_pressure,
  )
  assert march.converged
  last = march.boundary_samples[-1]
  axis_state = CharacteristicState(
    x_m=last.point_m[0] - last.point_m[1] / tan(0.5 * last.state.theta_rad),
    y_m=0.0,
    theta_rad=0.0,
    mach=last.state.mach,
    gamma=last.state.gamma,
  )
  axis_corner = MocAmbientBoundarySample(
    point_m=(axis_state.x_m, axis_state.y_m),
    state=axis_state,
    total_pressure_Pa=last.total_pressure_Pa,
  )

  result = assemble_ambient_boundary_post_shock_field(
    shock.shock_fit,
    (*march.boundary_samples, axis_corner),
    ambient_pressure,
    position_tolerance_m=1.0e-3,
  )

  assert result.status is MocPhysicalPostShockFieldStatus.AMBIENT_BOUNDARY_FAILURE
  assert not result.physical_closure_verified
  assert 'not strictly downstream in x' in result.message
####


def test_centerline_reflection_blocks_on_unsupported_first_characteristic() -> None:
  shock = _uniform_outward_reflected_shock()
  assert shock.shock_fit is not None and shock.shock_fit.converged
  assert shock.field is not None and not shock.field.converged
  assert 'behind_first_ray' in shock.field.message
  assert shock.shock_fit is not None
  first = shock.shock_fit.boundary_states[0]
  ambient_pressure = first.downstream_total_pressure_Pa / (
    1.0 + 0.5 * (first.state.gamma - 1.0) * first.state.mach**2
  ) ** (first.state.gamma / (first.state.gamma - 1.0))
  march = march_post_shock_ambient_boundary(
    shock.shock_fit,
    ambient_pressure,
  )
  assert march.converged

  result = assemble_ambient_boundary_post_shock_field_with_centerline_reflection(
    shock.shock_fit,
    march.boundary_samples,
    ambient_pressure,
  )

  assert result.status is MocPhysicalPostShockFieldStatus.GEOMETRY_FAILURE
  assert not result.converged
  assert not result.physical_closure_verified
  assert 'behind_first_ray' in result.message
####


def test_ambient_attachment_resolves_pressure_but_blocks_on_first_ray() -> None:
  upstream = CharacteristicState(0.5, 0.5, 0.2, 2.0, 1.4)

  def state_at(point):
    return replace(upstream, x_m=point[0], y_m=point[1])
  ####

  shock = _uniform_outward_reflected_shock()
  assert shock.shock_fit is not None
  first = shock.shock_fit.boundary_states[0]
  gamma = first.state.gamma
  mach = first.state.mach
  ambient_pressure = first.downstream_total_pressure_Pa / (
    1.0 + 0.5 * (gamma - 1.0) * mach**2
  ) ** (gamma / (gamma - 1.0))

  result = solve_marched_attached_shock_with_ambient_centerline_physical_field(
    state_at,
    lambda _point: 100000.0,
    (0.5, 0.5),
    ambient_pressure,
    0.02,
    0.12,
    sample_count=9,
    allow_negative_turn=True,
  )

  assert result.field is None
  assert result.ambient_attachment is not None
  assert result.ambient_attachment.outer_downstream_flow_angle_rad == pytest.approx(
    0.05,
    abs=1.0e-6,
  )
  assert result.ambient_attachment.attachment_pressure_residual == pytest.approx(
    0.0,
    abs=1.0e-7,
  )
  assert 'behind_first_ray' in result.message
####


def test_centerline_reflection_does_not_accept_an_appended_axis_corner() -> None:
  shock = _uniform_outward_reflected_shock()
  assert shock.shock_fit is not None and shock.shock_fit.converged
  first = shock.shock_fit.boundary_states[0]
  ambient_pressure = first.downstream_total_pressure_Pa / (
    1.0 + 0.5 * (first.state.gamma - 1.0) * first.state.mach**2
  ) ** (first.state.gamma / (first.state.gamma - 1.0))
  march = march_post_shock_ambient_boundary(
    shock.shock_fit,
    ambient_pressure,
  )
  assert march.converged
  last = march.boundary_samples[-1]
  axis = centerline_characteristic_point(
    last.state,
    CharacteristicFamily.MINUS,
  )
  assert axis.point_m is not None
  assert axis.state is not None
  axis_corner = MocAmbientBoundarySample(
    point_m=axis.point_m,
    state=axis.state,
    total_pressure_Pa=last.total_pressure_Pa,
  )

  result = assemble_ambient_boundary_post_shock_field_with_centerline_reflection(
    shock.shock_fit,
    (*march.boundary_samples, axis_corner),
    ambient_pressure,
  )

  assert result.status is MocPhysicalPostShockFieldStatus.INVALID_INPUT
  assert 'one physical ambient sample per fitted shock sample' in result.message
####


def _manufactured_ambient_closed_field_for_adapter_tests(
  *,
  terminal_trace_angles: tuple[float, float, float] = (0.0, 0.0, 0.0),
):
  """Build an explicitly manufactured field for downstream API contracts.

  This grid exercises strip, terminal-patch, and chain adapters. It is not a
  solver result, validation case, or production plume claim.
  """

  gamma = 1.4
  mach = 2.0
  ambient_pressure = 100000.0
  pressure_ratio = (1.0 + 0.5 * (gamma - 1.0) * mach**2) ** (
    gamma / (gamma - 1.0)
  )
  ambient_total_pressure = ambient_pressure * pressure_ratio
  downstream_total_pressure = 800000.0
  upstream_total_pressure = 900000.0
  shock_probe = _uniform_outward_reflected_shock(sample_count=9)
  assert shock_probe.shock_fit is not None
  shock_points = tuple(
    (
      shock_probe.shock_fit.boundary_states[index].point_m[0] - 0.4,
      shock_probe.shock_fit.boundary_states[index].point_m[1],
    )
    for index in (0, 4, 8)
  )
  shock_end_x, _ = shock_points[-1]
  terminal_trace_states = [
    CharacteristicState(shock_end_x, 0.0, 0.0, mach, gamma),
  ]
  terminal_trace_points = [shock_points[-1]]
  base_nu_rad = terminal_trace_states[0].nu_rad
  for index, theta_rad in enumerate(terminal_trace_angles, start=1):
    inverse = inverse_prandtl_meyer_angle_rad(
      theta_rad + base_nu_rad,
      gamma,
    )
    assert inverse.converged and inverse.value is not None
    previous = terminal_trace_states[-1]
    state = CharacteristicState(
      x_m=previous.x_m,
      y_m=0.5 * index / 3.0,
      theta_rad=theta_rad,
      mach=inverse.value,
      gamma=gamma,
    )
    direction_angle = 0.5 * (
      previous.theta_rad + previous.mu_rad + state.theta_rad + state.mu_rad
    )
    point = (
      previous.x_m + (state.y_m - previous.y_m) / tan(direction_angle),
      state.y_m,
    )
    state = replace(state, x_m=point[0])
    terminal_trace_states.append(state)
    terminal_trace_points.append(point)
  ####
  ambient_end_x = terminal_trace_points[-1][0]
  ambient_points = (
    shock_points[0],
    (0.5 * (shock_points[0][0] + ambient_end_x), 0.5),
    (ambient_end_x, 0.5),
  )
  axis_results = tuple(
    centerline_characteristic_point(
      state,
      CharacteristicFamily.MINUS,
    )
    for state in terminal_trace_states
  )
  assert all(result.converged and result.point_m is not None for result in axis_results)
  centerline_points = tuple(
    result.point_m for result in axis_results if result.point_m is not None
  )
  centerline_states = tuple(
    result.state for result in axis_results if result.state is not None
  )
  terminal_nodes = tuple(terminal_trace_points[1:-1])

  def state_at(point: tuple[float, float]) -> CharacteristicState:
    return CharacteristicState(point[0], point[1], 0.0, mach, gamma)
  ####

  post_shock_states = tuple(state_at(point) for point in shock_points)
  upstream_states = tuple(
    CharacteristicState(point[0], point[1], 0.2, mach, gamma)
    for point in shock_points
  )
  ambient_samples = tuple(
    MocAmbientBoundarySample(
      point_m=point,
      state=state_at(point),
      total_pressure_Pa=ambient_total_pressure,
    )
    for point in ambient_points
  )
  ambient_boundary = validate_ambient_pressure_boundary(
    ambient_samples,
    ambient_pressure,
  )
  assert ambient_boundary.converged
  nodes = tuple(
    MocCharacteristicNode(
      centerline_index=2,
      boundary_index=index,
      point_m=point,
      state=terminal_trace_states[index + 1],
      point_result=CharacteristicPointResult(
        status=MocPrimitiveStatus.CONVERGED,
        state=terminal_trace_states[index + 1],
        point_m=point,
        invariant_residual_plus=0.0,
        invariant_residual_minus=0.0,
        geometry_residual=0.0,
        iterations=0,
      ),
      total_pressure_Pa=downstream_total_pressure,
    )
    for index, point in enumerate(terminal_nodes)
  )
  outer_vertices = (
    (ambient_points[1], shock_points[0], shock_points[1]),
    (ambient_points[1], shock_points[1], shock_points[2]),
    (ambient_points[1], shock_points[2], terminal_nodes[0]),
    (ambient_points[1], terminal_nodes[0], terminal_nodes[1]),
    (ambient_points[1], terminal_nodes[1], ambient_points[2]),
  )
  inner_vertices = (
    (centerline_points[1], shock_points[2], terminal_nodes[0]),
    (centerline_points[1], terminal_nodes[0], terminal_nodes[1]),
    (centerline_points[1], terminal_nodes[1], ambient_points[2]),
    (centerline_points[1], ambient_points[2], centerline_points[2]),
    (centerline_points[2], ambient_points[2], centerline_points[3]),
  )
  cells = tuple(
    MocCharacteristicCell(
      cell_index=index,
      cell_kind=(
        'post-shock-shock-strip'
        if index < len(outer_vertices)
        else 'post-shock-centerline-reflection'
      ),
      vertices_xr_m=vertices,
      centerline_indices=(),
      boundary_indices=(index, index + 1),
    )
    for index, vertices in enumerate((*outer_vertices, *inner_vertices))
  )
  return MocPhysicalPostShockFieldResult(
    status=MocPhysicalPostShockFieldStatus.CONVERGED_AMBIENT_CLOSED,
    characteristic_layer_count=2,
    nodes=nodes,
    cells=cells,
    topology=validate_moc_mesh(cells),
    shock_boundary_points_m=shock_points,
    ambient_boundary_points_m=ambient_points,
    centerline_boundary_points_m=centerline_points,
    centerline_boundary_states=centerline_states,
    centerline_boundary_total_pressure_Pa=(
      downstream_total_pressure,
      downstream_total_pressure,
      downstream_total_pressure,
      ambient_total_pressure,
    ),
    ambient_boundary=ambient_boundary,
    maximum_geometry_residual_m=0.0,
    maximum_absolute_invariant_residual=0.0,
    minimum_post_shock_total_pressure_ratio=0.88,
    maximum_post_shock_total_pressure_ratio=0.89,
    message='manufactured test-only adapter field; not solver or validation evidence',
    characteristic_family_orientation_verified=True,
    upstream_shock_boundary_states=upstream_states,
    upstream_shock_boundary_total_pressure_Pa=(upstream_total_pressure,) * 3,
    post_shock_boundary_states=post_shock_states,
    post_shock_boundary_total_pressure_Pa=(downstream_total_pressure,) * 3,
  )
####


def _assert_open_physical_prefix(planner):
  prefix = getattr(planner, 'chain_planner', planner)
  assert prefix.chain.resolved
  assert prefix.chain.cell_count == 1
  assert not prefix.chain.physical_termination
  assert prefix.chain.termination_reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
  assert prefix.production_claim_allowed is False
  return prefix
####


def _assert_terminal_handoff_not_attempted(planner):
  _assert_open_physical_prefix(planner)
  assert planner.terminal_planner is None
  assert planner.resolved is False
  assert planner.diagnostics['terminal_attempted'] is False
  assert 'did not accept a new physical field' in (
    planner.diagnostics['terminal_attempt_message']
  )
  assert planner.production_claim_allowed is False
####


def test_manufactured_field_projects_to_a_valid_terminal_source_strip() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()

  strip = field.as_open_shock_ambient_strip()
  assert strip.status.value == 'converged_open_shock_ambient_strip'
  assert strip.converged
  assert strip.chain_promotion_blocked
  assert strip.node_count == 2
  assert strip.cell_count == 5
  assert strip.topology.connected
  assert strip.topology.forms_closed_zone
  assert strip.topology.nonmanifold_edge_count == 0
  assert strip.terminal_trace_validation.converged
  assert strip.terminal_trace_position_tolerance_m == pytest.approx(1.0e-3)

  patch = assemble_terminal_trace_centerline_patch(strip)
  assert patch.converged
  assert len(patch.axis_points_m) == len(field.centerline_boundary_points_m)
  assert all(
    point[0] == pytest.approx(expected[0], abs=3.0e-3)
    and point[1] == pytest.approx(expected[1], abs=3.0e-3)
    and state.mach == pytest.approx(expected_state.mach, abs=1.0e-8)
    and pressure == pytest.approx(expected_pressure, rel=1.0e-8)
    for point, state, pressure, expected, expected_state, expected_pressure in zip(
      patch.axis_points_m,
      patch.axis_states,
      patch.axis_total_pressure_Pa,
      field.centerline_boundary_points_m,
      field.centerline_boundary_states,
      field.centerline_boundary_total_pressure_Pa,
      strict=True,
    )
  )
####


def test_terminal_reflection_patch_exposes_a_bounded_exact_outgoing_source() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()

  source = build_terminal_reflection_patch_upstream_source(field)

  assert isinstance(source, MocBoundedUpstreamFieldSource)
  assert source.model == 'bounded-terminal-reflection-patch'
  assert source.preferred_start_point_m is not None
  assert source.domain_x_extent_m is not None
  assert source.domain_y_extent_m is not None
  start = source.preferred_start_point_m
  state = source.state_at(start)
  pressure = source.static_pressure_at(start)
  assert state is not None
  assert state.x_m == pytest.approx(start[0])
  assert state.y_m == pytest.approx(start[1])
  assert pressure is not None
  assert pressure > 0.0
  assert source.state_at(
    (source.domain_x_extent_m[1] + 0.1, source.domain_y_extent_m[1] + 0.1)
  ) is None
  report = source.as_report()
  assert report['extrapolation_allowed'] is False
  assert report['upstream_coupling_verified'] is False
  assert report['preferred_start_point_m'] == pytest.approx(start)
####


def test_terminal_reflection_patch_blocks_an_unclosed_next_physical_field() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  strip = field.as_open_shock_ambient_strip()
  patch = assemble_terminal_trace_centerline_patch(strip)
  assert patch.converged
  ambient_pressure = field.ambient_boundary.ambient_pressure_Pa
  assert ambient_pressure is not None

  result = solve_marched_attached_shock_with_ambient_centerline_physical_field_from_terminal_reflection_patch(
    patch,
    ambient_pressure,
    -0.2,
    0.2,
    sample_count=9,
  )

  assert result.status is MocTerminalReflectionPatchPhysicalFieldStatus.FIELD_FAILURE
  assert not result.converged
  assert not result.physical_closure_verified
  assert not result.state_sampling_available
  assert not result.upstream_coupling_verified
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False
  assert result.field is None
  assert result.field_result is not None
  assert result.field_result.ambient_attachment is not None
  assert result.field_result.field is None
  report = result.as_report()
  assert report['converged'] is False
  assert report['chain_promotion_blocked'] is True
  assert report['production_claim_allowed'] is False
####


def test_terminal_reflection_patch_ambient_closure_returns_a_typed_open_stop() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  current = field.as_coupled_chain_cell(
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    cell_index=1,
  )

  solved = solve_ambient_closed_post_shock_chain_cell_from_terminal_reflection_patch_ambient_closure_or_termination(
    current,
    2,
    current.continuation_boundary,
    field,
    end_x_m=3.0,
    outer_downstream_flow_angle_lower_rad=-0.2,
    outer_downstream_flow_angle_upper_rad=0.2,
    sample_count=9,
  )

  assert isinstance(solved, MocChainTerminationDecision)
  assert not solved.physical_termination
  assert solved.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert 'did not produce a physically closed next field' in solved.message
####


def test_terminal_reflection_patch_chain_stops_before_a_second_cell() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()

  planner = plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure(
    field,
    start_x_m=0.5,
    end_x_m=3.0,
    reference=MocTerminalReflectionPatchAmbientClosureChainReference(
      total_cell_count=2,
    ),
    policy=MocChainContinuationPolicy(max_cells=4, require_state_carry=True),
  )

  assert planner.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert planner.production_claim_allowed is False
  assert planner.chain.resolved
  assert planner.chain.cell_count == 1
  assert planner.chain.termination_reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
  assert [step.result_kind for step in planner.steps] == ['termination-returned']
  assert planner.production_claim_allowed is False
  report = planner.as_report()
  assert report['diagnostics']['requested_end_x_m'] == pytest.approx(3.0)
  assert report['diagnostics']['endpoint_policy'].startswith(
    'use-next-field-ambient-boundary-endpoint'
  )
####


def test_reflected_trace_profile_records_compression_without_physical_claim() -> None:
  gamma = 1.4
  source = CharacteristicState(0.0, 1.0, 0.15, 2.0, gamma)
  conserved_k_minus = source.k_minus
  trace = tuple(
    MocChainBoundarySample(
      state=CharacteristicState(
        x_m=0.4 * index,
        y_m=(1.0, 2.0 / 3.0, 1.0 / 3.0, 0.0)[index],
        theta_rad=theta,
        mach=(
          inverse_prandtl_meyer_angle_rad(
            conserved_k_minus - theta,
            gamma,
          ).value
        ),
        gamma=gamma,
      ),
      total_pressure_Pa=900000.0,
    )
    for index, theta in enumerate((0.15, 0.07, 0.02, 0.0))
  )
  assert all(sample.state.mach is not None for sample in trace)

  polarity = classify_reflected_trace_polarity(trace)
  assert polarity.status is MocReflectedTracePolarity.COMPRESSION
  assert polarity.compression_sample_count == len(trace) - 2
  assert polarity.expansion_sample_count == 0

  profile = build_reflected_trace_compression_profile(
    trace,
    1.0e-2,
  )
  trace_profile = build_reflected_trace_compression_profile(
    trace,
    1.0e-2,
    use_interpolated_trace_baseline=True,
  )
  middle_index = len(trace) // 2
  middle_point = (trace[middle_index].state.x_m, trace[middle_index].state.y_m)
  assert profile.flow_angle_at(middle_index, middle_point) > (
    profile.baseline_flow_angles_rad[middle_index]
  )
  assert profile.flow_angle_at(0, trace[0].point_m) == pytest.approx(
    trace[0].state.theta_rad
  )
  assert profile.flow_angle_at(
    len(trace) - 1,
    trace[-1].point_m,
  ) == pytest.approx(0.0)
  assert trace_profile.baseline_flow_angles_rad == pytest.approx(
    tuple(sample.state.theta_rad for sample in trace)
  )
  assert trace_profile.as_report()['baseline_reference'] == (
    'piecewise-linear-reflected-trace-flow-angle'
  )
####


def test_terminal_reflection_patch_chain_stops_before_unverified_cells() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()

  planner = plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure(
    field,
    start_x_m=0.5,
    end_x_m=8.0,
    reference=MocTerminalReflectionPatchAmbientClosureChainReference(
      total_cell_count=3,
    ),
    policy=MocChainContinuationPolicy(max_cells=5, require_state_carry=True),
  )

  _assert_open_physical_prefix(planner)
  assert planner.handoff_links_verified is None
  assert [step.result_kind for step in planner.steps] == ['termination-returned']
  reference_report = planner.diagnostics[
    'terminal_reflection_patch_ambient_closure_chain_reference'
  ]
  assert reference_report['polarity_aware'] is True
  assert reference_report['trace_position_tolerance_m'] == pytest.approx(1.0e-3)
####


def test_terminal_mock_is_not_attempted_after_an_open_physical_prefix() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  planner = plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure_with_mixed_regime(
    field,
    start_x_m=0.5,
    end_x_m=8.0,
    terminal_end_x_m=5.0,
    reference=MocTerminalReflectionPatchAmbientClosureChainReference(
      total_cell_count=3,
    ),
    policy=MocChainContinuationPolicy(max_cells=5, require_state_carry=True),
    terminal_policy=MocChainContinuationPolicy(
      max_cells=2,
      require_state_carry=True,
    ),
    mock=MocPrescribedMixedRegimeClosureMock(
      streamwise_length_m=0.02,
      transverse_length_m=0.01,
      radial_divisions=2,
    ),
  )

  _assert_terminal_handoff_not_attempted(planner)
  assert planner.diagnostics['prefix_cell_count'] == 1
  assert planner.diagnostics['prefix_physical_field_audit_accepted'] is True
####


def test_scalar_terminal_reference_is_not_attempted_after_an_open_prefix() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  planner = plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure_with_mixed_regime(
    field,
    start_x_m=0.5,
    end_x_m=8.0,
    terminal_end_x_m=5.0,
    reference=MocTerminalReflectionPatchAmbientClosureChainReference(
      total_cell_count=3,
    ),
    policy=MocChainContinuationPolicy(max_cells=5, require_state_carry=True),
    solver=MocSolverGeneratedMixedRegimeClosureReference(
      ambient_pressure_ratio=0.9,
    ),
    free_boundary_refinement_sample_counts=(5, 7, 9),
  )

  _assert_terminal_handoff_not_attempted(planner)
  assert planner.diagnostics['prefix_cell_count'] == 1
####


def test_integrated_control_section_waits_for_a_closed_physical_prefix() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  gamma = 1.4
  total_pressure = 800000.0
  points = ((1.0, 0.0), (1.0, 0.01), (1.0, 0.02))
  section = MocMixedRegimeControlSection(
    points_m=points,
    samples=tuple(
      MocMixedRegimeFieldSample(
        point_m=point,
        mach=0.8,
        flow_angle_rad=0.0,
        static_pressure_Pa=100000.0,
        total_pressure_Pa=total_pressure,
        gamma=gamma,
      )
      for point in points
    ),
    normal_angle_rad=0.0,
  )
  planner = plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure_with_mixed_regime(
    field,
    start_x_m=0.5,
    end_x_m=8.0,
    terminal_end_x_m=5.0,
    reference=MocTerminalReflectionPatchAmbientClosureChainReference(
      total_cell_count=3,
    ),
    policy=MocChainContinuationPolicy(max_cells=5, require_state_carry=True),
    solver=MocSolverGeneratedMixedRegimeClosureReference(
      ambient_pressure_ratio=0.9,
    ),
    control_section=section,
    use_integrated_flux=True,
  )

  _assert_terminal_handoff_not_attempted(planner)
  assert planner.diagnostics['prefix_cell_count'] == 1
####


def test_variable_entropy_terminal_reference_is_not_attempted_after_open_prefix() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  planner = plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure_with_mixed_regime(
    field,
    start_x_m=0.5,
    end_x_m=8.0,
    terminal_end_x_m=5.0,
    reference=MocTerminalReflectionPatchAmbientClosureChainReference(
      total_cell_count=3,
    ),
    policy=MocChainContinuationPolicy(max_cells=5, require_state_carry=True),
    variable_entropy_solver=(
      MocSolverGeneratedVariableEntropyMixedRegimeClosureReference()
    ),
  )

  _assert_terminal_handoff_not_attempted(planner)
  assert planner.diagnostics['prefix_cell_count'] == 1
####


def test_continued_chain_variable_entropy_mode_preserves_fidelity_boundary() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  variable_entropy_solver = (
    MocSolverGeneratedVariableEntropyMixedRegimeClosureReference()
  )
  planner_call = {
    'start_x_m': 0.5,
    'end_x_m': 8.0,
    'terminal_end_x_m': 5.0,
    'reference': MocTerminalReflectionPatchAmbientClosureChainReference(
      total_cell_count=3,
    ),
    'policy': MocChainContinuationPolicy(max_cells=5, require_state_carry=True),
  }

  with pytest.raises(ValueError, match='only one'):
    plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure_with_mixed_regime(
      field,
      **planner_call,
      mock=MocPrescribedMixedRegimeClosureMock(),
      variable_entropy_solver=variable_entropy_solver,
    )
  ####

  with pytest.raises(ValueError, match='cannot attach'):
    plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure_with_mixed_regime(
      field,
      **planner_call,
      variable_entropy_solver=variable_entropy_solver,
      attach_mixed_regime_field=True,
    )
  ####
####


def test_planar_handoff_is_not_attempted_after_an_open_physical_prefix() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  gamma = 1.4
  points = ((1.0, 0.0), (1.0, 0.01), (1.0, 0.02))
  section = MocMixedRegimeControlSection(
    points_m=points,
    samples=tuple(
      MocMixedRegimeFieldSample(
        point_m=point,
        mach=0.8,
        flow_angle_rad=0.0,
        static_pressure_Pa=100000.0,
        total_pressure_Pa=800000.0,
        gamma=gamma,
      )
      for point in points
    ),
    normal_angle_rad=0.0,
  )
  perimeter = MocMixedRegimeDownstreamPerimeterSpec(
    perimeter_points_m=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0), (0.0, 0.0)),
    condition_kind=MocMixedRegimeDownstreamConditionKind.SLIP_WALL,
  )
  planner = plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure_with_planar_handoff(
    field,
    start_x_m=0.5,
    end_x_m=8.0,
    terminal_end_x_m=5.0,
    control_section=section,
    perimeter_spec=perimeter,
    solve_field=lambda *_args: None,
    reference=MocTerminalReflectionPatchAmbientClosureChainReference(
      total_cell_count=3,
    ),
    policy=MocChainContinuationPolicy(max_cells=5, require_state_carry=True),
  )

  _assert_terminal_handoff_not_attempted(planner)
  assert planner.diagnostics['mixed_regime_planar_handoff_requested'] is True
####


def test_continued_chain_planner_does_not_fabricate_terminal_after_prefix_stop() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()

  planner = (
    plan_ambient_closed_post_shock_chain_terminal_reflection_patch_ambient_closure_with_mixed_regime(
      field,
      start_x_m=0.5,
      end_x_m=8.0,
      terminal_end_x_m=5.0,
      reference=MocTerminalReflectionPatchAmbientClosureChainReference(
        total_cell_count=1,
      ),
      policy=MocChainContinuationPolicy(max_cells=3, require_state_carry=True),
    )
  )

  assert planner.cell_count == 1
  assert planner.chain_planner.chain.resolved
  assert planner.terminal_planner is None
  assert planner.resolved is False
  assert planner.physical_termination is False
  assert planner.diagnostics['prefix_planner_audit_accepted'] is True
  assert planner.diagnostics['prefix_physical_field_audit_accepted'] is True
  assert planner.diagnostics['terminal_attempted'] is False
  assert 'did not accept a new physical field' in (
    planner.diagnostics['terminal_attempt_message']
  )
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
####


def test_terminal_reflection_patch_physical_field_rejects_a_mismatched_handoff() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  patch = assemble_terminal_trace_centerline_patch(
    field.as_open_shock_ambient_strip()
  )
  ambient_pressure = field.ambient_boundary.ambient_pressure_Pa
  assert ambient_pressure is not None
  mismatched = tuple(
    replace(sample, total_pressure_Pa=sample.total_pressure_Pa + 1.0)
    for sample in patch.outgoing_trace_samples
  )

  result = solve_marched_attached_shock_with_ambient_centerline_physical_field_from_terminal_reflection_patch(
    patch,
    ambient_pressure,
    -0.2,
    0.2,
    patch_handoff=mismatched,
    sample_count=9,
  )

  assert result.status is MocTerminalReflectionPatchPhysicalFieldStatus.INVALID_INPUT
  assert result.chain_promotion_blocked
  assert 'exactly match' in result.message
####


def test_generated_chain_does_not_infer_termination_from_an_open_field() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  source = MocBoundedUpstreamFieldSource(
    state_at=lambda point: CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.0,
      mach=2.0,
      gamma=1.4,
    ),
    static_pressure_at=lambda _point: 100000.0,
    model='uniform-normal-shock-terminal-reference-source',
    domain_x_extent_m=(0.0, 10.0),
    domain_y_extent_m=(0.0, 0.5),
  )
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.05,
  )
  assert compression.converged
  assert compression.downstream_pressure_Pa is not None
  reference = MocSolverGeneratedAmbientClosedPostShockChainReference(
    total_cell_count=2,
    shock_start_y_m=0.5,
    ambient_pressure_Pa=compression.downstream_pressure_Pa,
    outer_downstream_flow_angle_lower_rad=0.02,
    outer_downstream_flow_angle_upper_rad=0.12,
    sample_count=9,
    upstream_source_provider=lambda *_args, source=source: source,
  )
  planner = plan_solver_generated_ambient_closed_post_shock_chain_reference(
    field,
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    reference=reference,
    policy=MocChainContinuationPolicy(max_cells=2, require_state_carry=True),
  )

  _assert_open_physical_prefix(planner)
  assert planner.chain.physical_termination is False
  assert planner.chain.diagnostics['upstream_source']['model'] == source.model
####


def test_terminal_patch_rejects_unverified_normal_shock_termination() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  current = field.as_coupled_chain_cell(
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    cell_index=1,
  )
  decision = solve_ambient_closed_post_shock_chain_cell_from_physical_field_terminal_patch_or_termination(
    current,
    2,
    current.continuation_boundary,
    field,
    end_x_m=2.2,
    sample_count=9,
    trace_position_tolerance_m=1.0e-3,
    position_tolerance_m=1.0e-3,
  )

  assert isinstance(decision, MocChainTerminationDecision)
  assert decision.physical_termination is False
  assert decision.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert 'downstream_coupling_status' in decision.diagnostics
  assert decision.diagnostics['downstream_shock_status'] == 'subsonic_terminal_required'
  assert decision.diagnostics['downstream_coupling_status'] == 'invalid_input'
####


def test_terminal_patch_does_not_create_mixed_regime_seam_from_open_closure() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  current = field.as_coupled_chain_cell(
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    cell_index=1,
  )
  transition = solve_ambient_closed_post_shock_terminal_patch_transition(
    current,
    2,
    current.continuation_boundary,
    field,
    end_x_m=2.2,
    sample_count=9,
    trace_position_tolerance_m=1.0e-3,
    position_tolerance_m=1.0e-3,
  )

  assert isinstance(
    transition,
    MocPhysicalPostShockTerminalPatchTransitionResult,
  )
  assert transition.decision.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert transition.physical_terminal_verified is False
  assert transition.physical_closure_verified is False
  assert transition.chain_promotion_blocked
  assert transition.mixed_regime_request is None
  assert transition.terminal_field is None
####


def test_terminal_patch_mock_waits_for_a_verified_terminal_seam() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  planner = plan_ambient_closed_post_shock_chain_terminal_patch_mock(
    field,
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    terminal_end_x_m=2.2,
    mock=MocPrescribedMixedRegimeClosureMock(
      streamwise_length_m=0.02,
      transverse_length_m=0.01,
      radial_divisions=2,
    ),
    sample_count=9,
    trace_position_tolerance_m=1.0e-3,
    position_tolerance_m=1.0e-3,
    policy=MocChainContinuationPolicy(max_cells=2, require_state_carry=True),
  )

  _assert_open_physical_prefix(planner)
  assert planner.transition is not None
  assert planner.transition.mixed_regime_request is None
  assert planner.mixed_regime_closure is None
  assert planner.diagnostics['terminal_closure_audit_accepted'] is False
  assert planner.production_claim_allowed is False
####


def test_terminal_patch_cannot_attach_a_field_without_a_verified_seam() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  planner = plan_ambient_closed_post_shock_chain_terminal_patch_mock(
    field,
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    terminal_end_x_m=2.2,
    mock=MocPrescribedMixedRegimeClosureMock(
      streamwise_length_m=0.02,
      transverse_length_m=0.01,
      radial_divisions=2,
    ),
    attach_mixed_regime_field=True,
    sample_count=9,
    trace_position_tolerance_m=1.0e-3,
    position_tolerance_m=1.0e-3,
    policy=MocChainContinuationPolicy(max_cells=2, require_state_carry=True),
  )

  _assert_open_physical_prefix(planner)
  assert planner.transition is not None
  assert planner.transition.mixed_regime_request is None
  assert planner.transition.mixed_regime_field is None
  assert planner.mixed_regime_closure is None
  assert planner.production_claim_allowed is False
####


def test_terminal_patch_mismatch_check_waits_for_an_exact_seam() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  planner = plan_ambient_closed_post_shock_chain_terminal_patch_mock(
    field,
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    terminal_end_x_m=2.2,
    mock=MocPrescribedMixedRegimeClosureMock(
      streamwise_length_m=0.02,
      transverse_length_m=0.01,
      radial_divisions=2,
    ),
    sample_count=9,
    trace_position_tolerance_m=1.0e-3,
    position_tolerance_m=1.0e-3,
    policy=MocChainContinuationPolicy(max_cells=2, require_state_carry=True),
  )

  _assert_open_physical_prefix(planner)
  assert planner.transition is not None
  assert planner.transition.mixed_regime_request is None
  assert planner.transition.mixed_regime_field is None
  assert planner.mixed_regime_closure is None
####


def test_scalar_free_boundary_reference_waits_for_a_verified_terminal_seam() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  planner = plan_ambient_closed_post_shock_chain_terminal_patch_reference(
    field,
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    terminal_end_x_m=2.2,
    sample_count=9,
    trace_position_tolerance_m=1.0e-3,
    position_tolerance_m=1.0e-3,
    free_boundary_refinement_sample_counts=(5, 7, 9),
    policy=MocChainContinuationPolicy(max_cells=2, require_state_carry=True),
  )

  _assert_open_physical_prefix(planner)
  assert planner.transition is not None
  assert planner.transition.mixed_regime_request is None
  assert planner.mixed_regime_reference is None
  assert planner.diagnostics['terminal_closure_audit_accepted'] is False
####


def test_planar_terminal_handoff_waits_for_a_verified_seam() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  points = ((1.0, 0.0), (1.0, 0.01), (1.0, 0.02))
  section = MocMixedRegimeControlSection(
    points_m=points,
    samples=tuple(
      MocMixedRegimeFieldSample(
        point_m=point,
        mach=0.8,
        flow_angle_rad=0.0,
        static_pressure_Pa=100000.0,
        total_pressure_Pa=800000.0,
        gamma=1.4,
      )
      for point in points
    ),
    normal_angle_rad=0.0,
  )
  perimeter = MocMixedRegimeDownstreamPerimeterSpec(
    perimeter_points_m=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0), (0.0, 0.0)),
    condition_kind=MocMixedRegimeDownstreamConditionKind.SLIP_WALL,
  )
  planner = plan_ambient_closed_post_shock_chain_terminal_patch_with_planar_handoff(
    field,
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    terminal_end_x_m=2.2,
    control_section=section,
    perimeter_spec=perimeter,
    solve_field=lambda *_args: None,
    sample_count=9,
    trace_position_tolerance_m=1.0e-3,
    position_tolerance_m=1.0e-3,
    policy=MocChainContinuationPolicy(max_cells=2, require_state_carry=True),
  )

  _assert_open_physical_prefix(planner)
  assert planner.transition is not None
  assert planner.transition.mixed_regime_request is None
  assert planner.mixed_regime_planar_handoff is None
  assert planner.diagnostics['mixed_regime_planar_handoff_attached'] is False
####


def test_terminal_patch_planner_keeps_one_seed_at_an_open_physical_stop() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  planner = plan_ambient_closed_post_shock_chain_terminal_patch(
    field,
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    terminal_end_x_m=2.2,
    sample_count=9,
    trace_position_tolerance_m=1.0e-3,
    position_tolerance_m=1.0e-3,
    policy=MocChainContinuationPolicy(max_cells=2, require_state_carry=True),
  )

  _assert_open_physical_prefix(planner)
  assert len(planner.steps) == 1
  assert planner.steps[0].result_kind == 'termination-returned'
  assert planner.steps[0].result_termination_reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
  assert planner.diagnostics['physical_cell_promotion'] == (
    'blocked-at-mixed-regime-boundary'
  )
####


def test_terminal_patch_transition_rejects_backward_source_interface() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  current = field.as_coupled_chain_cell(
    start_x_m=0.5,
    end_x_m=field.centerline_boundary_points_m[-1][0],
    cell_index=1,
  )

  decision = solve_ambient_closed_post_shock_chain_cell_from_physical_field_terminal_patch_or_termination(
    current,
    2,
    current.continuation_boundary,
    field,
    end_x_m=4.0,
    sample_count=9,
    trace_position_tolerance_m=1.0e-3,
    position_tolerance_m=1.0e-3,
  )

  assert decision.physical_termination is False
  assert decision.reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert decision.diagnostics['centerline_seam_verified'] is True
  assert decision.diagnostics['first_outgoing_trace_point_m'][0] < current.end_x_m
####


def _manufactured_closed_physical_field(
  incoming_handoff: tuple = (),
  *,
  x_offset_m: float = 0.0,
):
  """Build a small accepted field to exercise the physical chain adapter.

  The characteristic-cell assembler is tested independently above.  This
  manufactured result keeps the chain test focused on its handoff contract;
  it is never used by a product provider or validation report.
  """

  ambient_pressure = 100000.0
  gamma = 1.4
  mach = 2.0
  total_pressure = ambient_pressure * (
    1.0 + 0.5 * (gamma - 1.0) * mach * mach
  ) ** (gamma / (gamma - 1.0))
  centerline_points = tuple(
    (x_m + x_offset_m, y_m)
    for x_m, y_m in ((1.0, 0.0), (1.5, 0.0), (2.0, 0.0))
  )
  centerline_states = tuple(
    CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.0,
      mach=mach,
      gamma=gamma,
    )
    for point in centerline_points
  )
  shock_points = tuple(
    (x_m + x_offset_m, y_m)
    for x_m, y_m in ((0.0, 1.0), (0.5, 0.5), (1.0, 0.0))
  )
  upstream_states = tuple(
    CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=-0.1,
      mach=mach,
      gamma=gamma,
    )
    for point in shock_points
  )
  ambient_points = tuple(
    (x_m + x_offset_m, y_m)
    for x_m, y_m in ((0.0, 1.0), (1.0, 0.5), (2.0, 0.0))
  )
  ambient_angle = atan2(-0.5, 1.0)
  ambient_samples = tuple(
    MocAmbientBoundarySample(
      point_m=point,
      state=CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=ambient_angle,
        mach=mach,
        gamma=gamma,
      ),
      total_pressure_Pa=total_pressure,
    )
    for point in ambient_points
  )
  ambient_boundary = validate_ambient_pressure_boundary(
    ambient_samples,
    ambient_pressure,
  )
  assert ambient_boundary.converged
  cells = (
    MocCharacteristicCell(
      cell_index=0,
      cell_kind='manufactured-physical-chain-test-cell',
      vertices_xr_m=(shock_points[0], shock_points[1], ambient_points[1]),
      centerline_indices=(0,),
      boundary_indices=(0, 1),
    ),
    MocCharacteristicCell(
      cell_index=1,
      cell_kind='manufactured-physical-chain-test-cell',
      vertices_xr_m=(shock_points[1], shock_points[2], ambient_points[1]),
      centerline_indices=(0,),
      boundary_indices=(0, 1),
    ),
    MocCharacteristicCell(
      cell_index=2,
      cell_kind='manufactured-physical-chain-test-cell',
      vertices_xr_m=(shock_points[2], centerline_points[1], ambient_points[1]),
      centerline_indices=(1, 2),
      boundary_indices=(1, 2),
    ),
    MocCharacteristicCell(
      cell_index=3,
      cell_kind='manufactured-physical-chain-test-cell',
      vertices_xr_m=(centerline_points[1], centerline_points[2], ambient_points[1]),
      centerline_indices=(1, 2),
      boundary_indices=(1, 2),
    ),
  )
  node_point = ambient_points[1]
  node_state = CharacteristicState(
    x_m=node_point[0],
    y_m=node_point[1],
    theta_rad=ambient_angle,
    mach=mach,
    gamma=gamma,
  )
  node_result = CharacteristicPointResult(
    status=MocPrimitiveStatus.CONVERGED,
    state=node_state,
    point_m=node_point,
    invariant_residual_plus=0.0,
    invariant_residual_minus=0.0,
    geometry_residual=0.0,
    iterations=0,
  )
  nodes = (
    MocCharacteristicNode(
      centerline_index=1,
      boundary_index=1,
      point_m=node_point,
      state=node_state,
      point_result=node_result,
      total_pressure_Pa=total_pressure,
    ),
  )
  return MocPhysicalPostShockFieldResult(
    status=MocPhysicalPostShockFieldStatus.CONVERGED_AMBIENT_CLOSED,
    characteristic_layer_count=2,
    nodes=nodes,
    cells=cells,
    topology=validate_moc_mesh(cells),
    shock_boundary_points_m=shock_points,
    ambient_boundary_points_m=tuple(sample.point_m for sample in ambient_samples),
    centerline_boundary_points_m=centerline_points,
    centerline_boundary_states=centerline_states,
    centerline_boundary_total_pressure_Pa=(total_pressure, total_pressure, total_pressure),
    ambient_boundary=ambient_boundary,
    maximum_geometry_residual_m=0.0,
    maximum_absolute_invariant_residual=0.0,
    minimum_post_shock_total_pressure_ratio=0.8,
    maximum_post_shock_total_pressure_ratio=0.9,
    characteristic_family_orientation_verified=True,
    incoming_handoff_states=tuple(sample.state for sample in incoming_handoff),
    incoming_handoff_total_pressure_Pa=tuple(
      sample.total_pressure_Pa for sample in incoming_handoff
    ),
    upstream_shock_boundary_states=upstream_states,
    upstream_shock_boundary_total_pressure_Pa=(200000.0, 200000.0, 200000.0),
    post_shock_boundary_states=tuple(
      CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=0.0,
        mach=mach,
        gamma=gamma,
      )
      for point in shock_points
    ),
    post_shock_boundary_total_pressure_Pa=(1.8e6, 1.8e6, 1.8e6),
  )
####


def test_cell_sample_tolerance_cache_is_bounded_and_keeps_default() -> None:
  field = _manufactured_closed_physical_field()
  default_samples = field.cell_state_samples(position_tolerance_m=1.0e-10)

  for tolerance in (1.0e-9, 1.0e-8, 1.0e-7, 1.0e-6):
    samples = field.cell_state_samples(position_tolerance_m=tolerance)
    assert len(samples) == len(field.cells)
  ####

  assert len(field._cell_samples_tolerance_cache) == (
    _CELL_SAMPLES_TOLERANCE_CACHE_LIMIT
  )
  assert 1.0e-10 in field._cell_samples_tolerance_cache
  assert 1.0e-9 not in field._cell_samples_tolerance_cache
  assert field.cell_state_samples(position_tolerance_m=1.0e-10) is default_samples
####


def _prescribed_candidate_outside_manufactured_field() -> MocAmbientClosedPostShockChainCandidate:
  """Return a validly typed candidate whose shock is outside the field."""

  shock_points = ((2.5, 0.4), (2.7, 0.2), (2.9, 0.0))
  ambient_pressure = 100000.0
  gamma = 1.4
  mach = 2.0
  total_pressure = ambient_pressure * (
    1.0 + 0.5 * (gamma - 1.0) * mach * mach
  ) ** (gamma / (gamma - 1.0))
  ambient_samples = tuple(
    MocAmbientBoundarySample(
      point_m=point,
      state=CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=0.0,
        mach=mach,
        gamma=gamma,
      ),
      total_pressure_Pa=total_pressure,
    )
    for point in shock_points
  )
  return MocAmbientClosedPostShockChainCandidate(
    shock_points_m=shock_points,
    downstream_flow_angles_rad=(0.1, 0.1, 0.1),
    ambient_boundary=ambient_samples,
    ambient_pressure_Pa=ambient_pressure,
    end_x_m=3.0,
  )
####


def test_structured_ambient_closed_candidate_preserves_bounded_upstream_stop() -> None:
  field = _manufactured_closed_physical_field()
  current = field.as_coupled_chain_cell(
    start_x_m=0.0,
    end_x_m=2.0,
    cell_index=1,
  )
  candidate = _prescribed_candidate_outside_manufactured_field()

  decision = solve_ambient_closed_post_shock_chain_cell_from_candidate_or_termination(
    current,
    2,
    current.continuation_boundary,
    field,
    candidate,
  )

  assert isinstance(decision, MocChainTerminationDecision)
  assert decision.reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert decision.physical_termination is False
  assert candidate.as_report()['boundary_provenance'] == (
    'explicit-prescribed-next-shock-and-ambient-samples'
  )
####


def test_prescribed_ambient_closed_chain_mock_records_candidate_and_typed_stop() -> None:
  field = _manufactured_closed_physical_field()
  candidate = _prescribed_candidate_outside_manufactured_field()
  planner = plan_prescribed_ambient_closed_post_shock_chain_mock(
    field,
    start_x_m=0.0,
    end_x_m=2.0,
    mock=MocPrescribedAmbientClosedPostShockChainMock(
      candidates=(candidate,),
    ),
    policy=MocChainContinuationPolicy(
      max_cells=2,
      require_state_carry=True,
    ),
  )

  assert planner.planner_kind is MocChainPlannerKind.PRESCRIBED_BOUNDARY_MOCK
  assert planner.production_claim_allowed is False
  assert planner.chain.resolved
  assert planner.chain.cell_count == 1
  assert planner.chain.termination_reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert planner.steps[0].result_kind == 'termination-returned'
  assert planner.steps[0].result_termination_reason is (
    MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  )
  report = planner.as_report()
  fixture_report = report['diagnostics']['prescribed_ambient_closed_chain_mock']
  assert fixture_report['candidate_count'] == 1
  assert fixture_report['total_cell_count_including_seed'] == 2
  assert fixture_report['physical_chain_promotion_allowed'] is False
  assert report['diagnostics']['upstream_field_replacement_policy'] == (
    'replace-only-after-complete-ambient-closed-physical-field-solve'
  )
  assert planner.chain.diagnostics['continuation_model'] == (
    'prescribed-ambient-closed-post-shock-chain-mock'
  )
  assert planner.chain.diagnostics['next_cell_index'] == 2
  assert planner.chain.diagnostics['incoming_handoff_fingerprint'] is not None
####


def test_generated_ambient_closed_chain_reference_preserves_bounded_field_stop() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  mesh_points = tuple(
    point
    for cell in field.cells
    for point in cell.vertices_xr_m
  )
  field_end_x_m = max(point[0] for point in mesh_points)
  reference = MocSolverGeneratedAmbientClosedPostShockChainReference(
    total_cell_count=2,
    shock_start_y_m=0.5,
    ambient_pressure_Pa=101325.0,
  )

  planner = plan_solver_generated_ambient_closed_post_shock_chain_reference(
    field,
    start_x_m=0.5,
    end_x_m=field_end_x_m,
    reference=reference,
    policy=MocChainContinuationPolicy(max_cells=2),
  )

  assert planner.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert planner.production_claim_allowed is False
  assert planner.chain.resolved
  assert planner.chain.cell_count == 1
  assert planner.chain.termination_reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert planner.steps[0].result_kind == 'termination-returned'
  assert planner.steps[0].result_termination_reason is (
    MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  )
  diagnostics = planner.chain.diagnostics
  assert diagnostics['first_missing_sample_index'] == 0
  source = diagnostics['upstream_source']
  assert source['model'] == 'bounded-ambient-closed-physical-field'
  assert source['extrapolation_allowed'] is False
  assert planner.diagnostics['source_provider_policy'] == (
    'bounded-callback-source-or-previous-field; no extrapolation'
  )
####


def test_generated_chain_rejects_a_preferred_source_start_before_the_interface() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  current = field.as_coupled_chain_cell(
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    cell_index=1,
  )
  callback_calls: list[tuple[str, tuple[float, float]]] = []

  def state_at(point: tuple[float, float]) -> CharacteristicState:
    callback_calls.append(('state', point))
    return CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=0.0,
      mach=2.0,
      gamma=1.4,
    )
  ####

  def static_pressure_at(point: tuple[float, float]) -> float:
    callback_calls.append(('pressure', point))
    return 100000.0
  ####

  preferred_start = (current.end_x_m - 0.1, 0.25)
  source = MocBoundedUpstreamFieldSource(
    state_at=state_at,
    static_pressure_at=static_pressure_at,
    model='upstream-preferred-start-contract-test-source',
    preferred_start_point_m=preferred_start,
  )
  reference = MocSolverGeneratedAmbientClosedPostShockChainReference(
    total_cell_count=2,
    shock_start_y_m=0.5,
    upstream_source_provider=lambda *_args, source=source: source,
  )

  decision = reference.solve_next(
    current,
    2,
    current.continuation_boundary,
    field,
  )

  assert isinstance(decision, MocChainTerminationDecision)
  assert decision.reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert decision.physical_termination is False
  assert decision.diagnostics['start_point_provenance'] == (
    'bounded-source-preferred'
  )
  assert decision.diagnostics['start_point_m'] == preferred_start
  assert decision.diagnostics['current_cell_end_x_m'] == current.end_x_m
  assert decision.diagnostics['start_point_downstream_of_current_cell'] is False
  assert callback_calls == []
####


def test_generated_chain_routes_the_reflection_patch_to_an_open_closure_stop() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  source = build_terminal_reflection_patch_upstream_source(
    field,
    trace_position_tolerance_m=1.0e-3,
    trace_invariant_tolerance=1.0e-10,
    sample_position_tolerance_m=1.0e-3,
  )
  assert isinstance(source, MocBoundedUpstreamFieldSource)

  reference = MocSolverGeneratedAmbientClosedPostShockChainReference(
    total_cell_count=2,
    shock_start_y_m=0.5,
    ambient_pressure_Pa=101325.0,
    outer_downstream_flow_angle_lower_rad=0.02,
    outer_downstream_flow_angle_upper_rad=0.12,
    sample_count=9,
    upstream_source_provider=lambda *_args, source=source: source,
  )
  planner = plan_solver_generated_ambient_closed_post_shock_chain_reference(
    field,
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    reference=reference,
    policy=MocChainContinuationPolicy(
      max_cells=2,
      require_state_carry=True,
    ),
  )

  assert planner.resolved
  assert planner.chain.cell_count == 1
  assert planner.chain.physical_termination is False
  assert planner.chain.termination_reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
  assert len(planner.steps) == 1
  assert planner.steps[0].result_kind == 'termination-returned'
  assert planner.steps[0].result_termination_reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
  diagnostics = planner.chain.diagnostics
  assert diagnostics['upstream_source']['model'] == (
    'bounded-terminal-reflection-patch'
  )
  assert diagnostics['start_point_provenance'] == (
    'bounded-source-preferred'
  )
  assert diagnostics['start_point_downstream_of_current_cell'] is True
  assert diagnostics['ambient_physical_field_result']['status'] == (
    'ambient_attachment_failure'
  )
####


def test_generated_chain_can_derive_the_reflection_patch_source_without_callback() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  reference = MocSolverGeneratedAmbientClosedPostShockChainReference(
    total_cell_count=2,
    shock_start_y_m=0.5,
    ambient_pressure_Pa=101325.0,
    outer_downstream_flow_angle_lower_rad=0.02,
    outer_downstream_flow_angle_upper_rad=0.12,
    sample_count=9,
    upstream_source_mode=MocAmbientClosedChainSourceMode.TERMINAL_REFLECTION_PATCH,
  )

  planner = plan_solver_generated_ambient_closed_post_shock_chain_reference(
    field,
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    reference=reference,
    policy=MocChainContinuationPolicy(
      max_cells=2,
      require_state_carry=True,
    ),
  )

  assert planner.resolved
  assert planner.chain.cell_count == 1
  assert planner.chain.physical_termination is False
  assert planner.chain.termination_reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
  assert planner.steps[0].result_kind == 'termination-returned'
  assert planner.steps[0].result_termination_reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
  assert planner.chain.diagnostics['upstream_source']['model'] == (
    'bounded-terminal-reflection-patch'
  )
  reference_report = planner.diagnostics[
    'solver_generated_ambient_closed_chain_reference'
  ]
  assert reference_report['upstream_source_mode'] == (
    'terminal-reflection-patch'
  )
  assert reference_report['upstream_source_model'] == (
    'terminal-reflection-patch'
  )
  assert reference_report['source_trace_position_tolerance_m'] == pytest.approx(
    1.0e-3
  )
####


def test_generated_chain_rejects_mixed_callback_and_source_mode() -> None:
  with pytest.raises(ValueError, match='cannot be combined'):
    MocSolverGeneratedAmbientClosedPostShockChainReference(
      upstream_source_mode=MocAmbientClosedChainSourceMode.TERMINAL_REFLECTION_PATCH,
      upstream_source_provider=lambda *_args: None,
    )
  ####
####


def test_generated_chain_preserves_source_decision_context_and_blocks_physical_source_stop() -> None:
  field = _manufactured_ambient_closed_field_for_adapter_tests()
  current = field.as_coupled_chain_cell(
    start_x_m=0.5,
    end_x_m=field.ambient_boundary_points_m[-1][0],
    cell_index=1,
  )

  source_boundary = MocChainTerminationDecision(
    physical_termination=False,
    reason=MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY,
    message='source strip ended before the next shock',
    diagnostics={'source_stage': 'reflected-strip-probe'},
  )
  reference = MocSolverGeneratedAmbientClosedPostShockChainReference(
    total_cell_count=2,
    upstream_source_provider=lambda *_args: source_boundary,
  )

  decision = reference.solve_next(
    current,
    2,
    current.continuation_boundary,
    field,
  )

  assert decision.reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert decision.physical_termination is False
  assert decision.diagnostics['source_stage'] == 'reflected-strip-probe'
  assert decision.diagnostics['upstream_source_provider_reason'] == (
    MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY.value
  )
  assert decision.diagnostics['upstream_source_provider_physical_termination'] is False
  assert decision.diagnostics['continuation_model'] == reference.model
  assert decision.diagnostics['next_cell_index'] == 2
  assert decision.diagnostics['incoming_handoff_sample_count'] == len(
    current.continuation_boundary
  )
  assert decision.diagnostics['incoming_handoff_fingerprint'] is not None

  physical_source_stop = MocChainTerminationDecision(
    physical_termination=True,
    reason=MocChainTerminationReason.PHYSICAL_TERMINATION,
    message='invalid upstream physical stop',
  )
  physical_stop_reference = MocSolverGeneratedAmbientClosedPostShockChainReference(
    total_cell_count=2,
    upstream_source_provider=lambda *_args: physical_source_stop,
  )

  rejected = physical_stop_reference.solve_next(
    current,
    2,
    current.continuation_boundary,
    field,
  )

  assert rejected.reason is MocChainTerminationReason.INVALID_INPUT
  assert rejected.physical_termination is False
  assert 'only the downstream shock solve' in rejected.message
  assert rejected.diagnostics['source_provider_returned_physical_termination'] is True
  assert rejected.diagnostics['upstream_source_provider_reason'] == (
    MocChainTerminationReason.PHYSICAL_TERMINATION.value
  )
  assert rejected.diagnostics['continuation_model'] == physical_stop_reference.model
####


def test_generated_chain_keeps_only_the_seed_when_next_field_does_not_close() -> None:
  seed = _manufactured_ambient_closed_field_for_adapter_tests()
  uniform_upstream = CharacteristicState(
    x_m=0.5,
    y_m=0.5,
    theta_rad=0.2,
    mach=2.0,
    gamma=1.4,
  )
  uniform_shock = solve_uniform_attached_shock_field(
    uniform_upstream,
    100000.0,
    (0.5, 0.5),
    outer_downstream_flow_angle_rad=0.05,
    sample_count=17,
    allow_negative_turn=True,
  )
  assert uniform_shock.shock_fit is not None
  first = uniform_shock.shock_fit.boundary_states[0]
  ambient_pressure = first.downstream_total_pressure_Pa / (
    1.0 + 0.5 * (first.state.gamma - 1.0) * first.state.mach**2
  ) ** (first.state.gamma / (first.state.gamma - 1.0))
  source = MocBoundedUpstreamFieldSource(
    state_at=lambda point: replace(
      uniform_upstream,
      x_m=point[0],
      y_m=point[1],
    ),
    static_pressure_at=lambda _point: 100000.0,
    model='uniform-reference-upstream-source',
    domain_x_extent_m=(0.0, 10.0),
    domain_y_extent_m=(0.0, 0.5),
  )
  reference = MocSolverGeneratedAmbientClosedPostShockChainReference(
    total_cell_count=3,
    cell_axial_length_m=0.4,
    shock_start_offset_m=0.02,
    shock_start_y_m=0.5,
    ambient_pressure_Pa=ambient_pressure,
    outer_downstream_flow_angle_lower_rad=0.02,
    outer_downstream_flow_angle_upper_rad=0.12,
    sample_count=9,
    upstream_source_provider=lambda *_args: source,
  )
  planner = plan_solver_generated_ambient_closed_post_shock_chain_reference(
    seed,
    start_x_m=0.5,
    end_x_m=0.51,
    reference=reference,
    policy=MocChainContinuationPolicy(max_cells=4),
  )

  _assert_open_physical_prefix(planner)
  assert planner.chain.cell_count == 1
  assert planner.chain.termination_reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert planner.production_claim_allowed is False
####


def test_ambient_closed_physical_field_sampling_is_bounded_and_state_carrying() -> None:
  field = _manufactured_closed_physical_field()

  assert field.state_sampling_available
  state = field.state_at((0.4, 0.6))
  assert state is not None
  assert state.x_m == pytest.approx(0.4)
  assert state.y_m == pytest.approx(0.6)
  assert state.mach > 1.0
  assert field.total_pressure_at((0.4, 0.6)) == pytest.approx(1.8e6)
  assert field.static_pressure_at((0.4, 0.6)) is not None
  assert field.state_at((2.5, 0.1)) is None
  assert field.total_pressure_at((2.5, 0.1)) is None
####


def test_physical_field_next_shock_returns_bounded_upstream_stop_without_extrapolation() -> None:
  field = _manufactured_closed_physical_field()
  current = field.as_coupled_chain_cell(
    start_x_m=0.0,
    end_x_m=2.0,
    cell_index=1,
  )
  ambient_boundary = tuple(
    MocAmbientBoundarySample(
      point_m=point,
      state=state,
      total_pressure_Pa=pressure,
    )
    for point, state, pressure in zip(
      field.ambient_boundary.points_m,
      field.ambient_boundary.states,
      field.ambient_boundary.total_pressure_Pa,
      strict=True,
    )
  )

  decision = solve_ambient_closed_post_shock_chain_cell_from_physical_field_or_termination(
    current,
    2,
    current.continuation_boundary,
    field,
    shock_points_m=((2.5, 0.4), (2.7, 0.2), (2.9, 0.0)),
    downstream_flow_angles_rad=(0.1, 0.1, 0.1),
    ambient_boundary=ambient_boundary,
    ambient_pressure_Pa=100000.0,
    end_x_m=3.0,
  )

  assert isinstance(decision, MocChainTerminationDecision)
  assert not decision.physical_termination
  assert decision.reason is MocChainTerminationReason.UPSTREAM_FIELD_BOUNDARY
  assert decision.diagnostics['first_missing_sample_index'] == 0
  assert decision.diagnostics['sampled_count'] == 0
####


def test_ambient_physical_chain_rejects_an_appended_axis_corner_source() -> None:
  field = _manufactured_closed_physical_field()
  current = field.as_coupled_chain_cell(
    start_x_m=0.0,
    end_x_m=2.0,
    cell_index=1,
  )
  ambient_boundary = tuple(
    MocAmbientBoundarySample(
      point_m=point,
      state=state,
      total_pressure_Pa=pressure,
    )
    for point, state, pressure in zip(
      field.ambient_boundary.points_m,
      field.ambient_boundary.states,
      field.ambient_boundary.total_pressure_Pa,
      strict=True,
    )
  )

  decision = solve_ambient_closed_post_shock_chain_cell_from_physical_field_or_termination(
    current,
    2,
    current.continuation_boundary,
    field,
    shock_points_m=((2.5, 0.4), (2.7, 0.2), (2.9, 0.0)),
    downstream_flow_angles_rad=(0.1, 0.1, 0.1),
    ambient_boundary=(*ambient_boundary, ambient_boundary[-1]),
    ambient_pressure_Pa=100000.0,
    end_x_m=3.0,
  )

  assert isinstance(decision, MocChainTerminationDecision)
  assert decision.reason is MocChainTerminationReason.INVALID_INPUT
  assert 'explicit axis corner is not a C- source' in decision.message
####


def test_ambient_closed_physical_chain_requires_exact_incoming_handoff() -> None:
  seed = _manufactured_closed_physical_field()

  def solve_next(current, _next_index, _incoming):
    wrong_handoff = tuple(
      replace(sample, total_pressure_Pa=sample.total_pressure_Pa + 1.0)
      for sample in current.continuation_boundary
    )
    return MocPhysicalPostShockFieldContinuationSolve(
      field=_manufactured_closed_physical_field(wrong_handoff),
      end_x_m=current.end_x_m + 1.0,
    )
  ####

  result = continue_ambient_closed_post_shock_chain(
    seed,
    solve_next,
    start_x_m=0.0,
    end_x_m=1.0,
    policy=MocChainContinuationPolicy(max_cells=2),
  )

  assert result.status.value == 'solver-failure'
  assert result.termination_reason is MocChainTerminationReason.SOLVER_ERROR
  assert result.cell_count == 1
  assert 'changed consumed total pressure sample' in result.message
####


def test_physical_field_promotion_rechecks_mesh_and_declared_boundary_paths() -> None:
  seed = _manufactured_closed_physical_field()
  tampered = replace(
    seed,
    ambient_boundary_points_m=((0.0, 1.0), (1.0, 0.75), (2.0, 0.0)),
  )

  assert seed.physical_closure_verified
  assert all(seed.physical_closure_gates.values())
  assert tampered.physical_closure_verified is False
  assert tampered.physical_closure_gates['physical_boundary_paths_verified'] is False
  with pytest.raises(ValueError, match='ambient-closed post-shock field'):
    tampered.as_chain_cell(start_x_m=0.0, end_x_m=1.0)
  ####
####


def test_ambient_closed_physical_chain_and_planner_carry_multiple_cells() -> None:
  seed = _manufactured_closed_physical_field()

  def solve_next(current, next_index, incoming_handoff):
    if next_index > 3:
      return MocChainTerminationDecision(
        physical_termination=False,
        reason=MocChainTerminationReason.SOLVER_RETURNED_NO_NEXT_CELL,
        message='manufactured physical-field test chain exhausted',
      )
    ####
    return MocPhysicalPostShockFieldContinuationSolve(
      field=_manufactured_closed_physical_field(
        incoming_handoff,
        x_offset_m=current.end_x_m,
      ),
      end_x_m=current.end_x_m + 1.0,
    )
  ####

  planner = plan_ambient_closed_post_shock_chain(
    seed,
    solve_next,
    start_x_m=0.0,
    end_x_m=1.0,
    policy=MocChainContinuationPolicy(max_cells=8),
  )
  report = planner.as_report()

  assert planner.production_claim_allowed is False
  assert planner.handoff_links_verified is True
  assert planner.chain.resolved is True
  assert planner.chain.cell_count == 3
  assert planner.chain.termination_reason is MocChainTerminationReason.SOLVER_RETURNED_NO_NEXT_CELL
  assert [step.result_kind for step in planner.steps] == [
    'physical-field-solve-returned',
    'physical-field-solve-returned',
    'termination-returned',
  ]
  assert report['steps'][1]['incoming_handoff_link_verified'] is True
####


def test_ambient_closed_physical_chain_rejects_open_seed_before_callback() -> None:
  seed = _manufactured_closed_physical_field()
  open_seed = replace(seed, characteristic_family_orientation_verified=False)
  called = False

  def solve_next(_current, _next_index, _incoming):
    nonlocal called
    called = True
    return None
  ####

  result = continue_ambient_closed_post_shock_chain(
    open_seed,
    solve_next,
    start_x_m=0.0,
    end_x_m=1.0,
  )

  assert result.status.value == 'open-cell'
  assert result.termination_reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert called is False
####
