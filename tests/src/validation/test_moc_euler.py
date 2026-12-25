from __future__ import annotations

from dataclasses import replace
from math import tan
from types import SimpleNamespace

import pytest

from exhaust_plume.models.moc import (
  CharacteristicState,
  MocChainBoundarySample,
  MocChainPlannerKind,
  MocChainStatus,
  MocChainTerminationReason,
  MocEulerCompanionFieldChainMock,
  MocAmbientPhysicalFieldStatus,
  MocEulerAmbientBoundaryMarchStatus,
  MocEulerAmbientCompanionBoundaryStatus,
  MocEulerAmbientShockFieldStatus,
  MocEulerAmbientShockFieldChainMock,
  MocEulerAmbientAttachmentWedgeStatus,
  MocEulerCompanionFieldStatus,
  MocEulerShockBoundaryOrientation,
  MocEulerShockBoundaryStatus,
  assemble_euler_ambient_shock_field,
  assemble_euler_ambient_shock_field_from_companion,
  assemble_euler_consistent_companion_characteristic_strip,
  fit_euler_consistent_shock_boundary,
  march_euler_ambient_boundary,
  plan_euler_companion_field_chain_probe,
  plan_euler_companion_field_chain_mock,
  plan_euler_companion_field_reference,
  plan_euler_ambient_shock_field_chain_mock,
  plan_euler_ambient_shock_field_reference,
  solve_euler_ambient_companion_boundary_reference,
  solve_euler_ambient_attachment_wedge,
  solve_attached_compression_to_turn,
  solve_marched_attached_shock_field,
  solve_marched_attached_shock_with_ambient_centerline_physical_field,
  solve_euler_consistent_attached_shock_segment,
  solve_uniform_attached_shock_field,
)
from exhaust_plume.validation import (
  MocEulerAmbientAttachmentLatticeAuditStatus,
  MocEulerAmbientCompanionBoundaryAuditStatus,
  MocEulerAmbientShockFieldAuditStatus,
  MocEulerAmbientShockFieldChainAuditStatus,
  MocEulerCompanionFieldAuditStatus,
  MocEulerCompanionFieldChainAuditStatus,
  MocEulerCompanionFieldChainRefinementCase,
  MocEulerCompanionFieldChainRefinementMeasurementStatus,
  MocPhysicalFieldEulerAuditStatus,
  MocEulerAmbientAttachmentPatchStatus,
  build_moc_euler_ambient_attachment_patch,
  measure_moc_ambient_companion_boundary,
  measure_moc_euler_ambient_shock_field,
  measure_moc_euler_ambient_shock_field_chain,
  measure_moc_euler_ambient_attachment_lattice,
  measure_moc_euler_companion_field,
  measure_moc_euler_companion_field_chain,
  measure_moc_euler_companion_field_chain_refinement,
  measure_moc_physical_field_euler_audit,
)
from exhaust_plume.models.moc.euler_entropy_carry import (
  _cell_euler_residual as _entropy_carry_cell_residual,
)
from exhaust_plume.models.moc.euler_terminal_wedge import (
  _cell_euler_residual as _terminal_wedge_cell_residual,
)
from exhaust_plume.validation.moc_euler import _cell_flux_residual


def _uniform_reference_physical_field_candidate():
  upstream = CharacteristicState(
    x_m=0.5,
    y_m=0.5,
    theta_rad=0.2,
    mach=2.0,
    gamma=1.4,
  )
  shock = solve_marched_attached_shock_field(
    lambda point: replace(upstream, x_m=point[0], y_m=point[1]),
    lambda _point: 100000.0,
    (0.5, 0.5),
    downstream_flow_angle_at=lambda _index, point: 0.05 * point[1] / 0.5,
    sample_count=9,
    allow_negative_turn=True,
  )
  assert shock.shock_fit is not None
  first = shock.shock_fit.boundary_states[0]
  ambient_pressure = first.downstream_total_pressure_Pa / (
    1.0 + 0.5 * (first.state.gamma - 1.0) * first.state.mach**2
  ) ** (first.state.gamma / (first.state.gamma - 1.0))
  return solve_marched_attached_shock_with_ambient_centerline_physical_field(
    lambda point: replace(upstream, x_m=point[0], y_m=point[1]),
    lambda _point: 100000.0,
    (0.5, 0.5),
    ambient_pressure,
    0.02,
    0.12,
    sample_count=9,
    allow_negative_turn=True,
  )
####


def test_cell_euler_residual_is_invariant_to_common_pressure_scale() -> None:
  vertices = ((0.0, 0.0), (1.0, 0.0), (0.2, 0.8))
  states = tuple(
    CharacteristicState(
      x_m=point[0],
      y_m=point[1],
      theta_rad=angle,
      mach=mach,
      gamma=1.4,
    )
    for point, angle, mach in zip(
      vertices,
      (0.04, 0.16, 0.11),
      (2.0, 2.2, 1.9),
      strict=True,
    )
  )
  pressures = (100000.0, 85000.0, 120000.0)
  evaluators = (
    _entropy_carry_cell_residual,
    _terminal_wedge_cell_residual,
    _cell_flux_residual,
  )

  values = tuple(
    evaluator(vertices, states, pressures) for evaluator in evaluators
  )
  assert all(value > 0.0 for value in values)
  assert values[0] == pytest.approx(values[1], rel=1.0e-12)
  assert values[0] == pytest.approx(values[2], rel=1.0e-12)

  for evaluator, baseline in zip(evaluators, values, strict=True):
    for pressure_scale in (1.0e-12, 1.0e12):
      scaled = tuple(pressure * pressure_scale for pressure in pressures)
      assert evaluator(vertices, states, scaled) == pytest.approx(
        baseline,
        rel=1.0e-12,
      )
    ####
  ####
####


def _euler_companion_field_for_resolution(sample_count: int):
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  points = tuple(
    (
      0.5 + index * (-0.5 / (sample_count - 1) / tan(shock_angle)),
      0.5 - index * (0.5 / (sample_count - 1)),
    )
    for index in range(sample_count)
  )
  shock_boundary = fit_euler_consistent_shock_boundary(
    tuple(
      CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=0.2,
        mach=2.0,
        gamma=1.4,
      )
      for point in points
    ),
    (100000.0,) * sample_count,
    points,
    (0.0,) * sample_count,
  )
  ambient_pressure = shock_boundary.downstream_total_pressure_Pa[0] / (
    1.0 + 0.5 * (1.4 - 1.0) * 2.0**2
  ) ** (1.4 / (1.4 - 1.0))
  companion = solve_euler_ambient_companion_boundary_reference(
    shock_boundary,
    ambient_pressure,
    separation_m=0.8,
  )
  return assemble_euler_consistent_companion_characteristic_strip(
    shock_boundary,
    companion.samples,
  )
####


def _euler_exact_ambient_fixture(
  sample_count: int = 6,
  *,
  upstream_mach: float = 2.0,
  turn_rad: float = 0.2,
):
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
  shock_boundary = fit_euler_consistent_shock_boundary(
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
  assert shock_boundary.converged
  return shock_boundary, shock_boundary.downstream_static_pressure_Pa[0]
####


@pytest.mark.parametrize(
  ('pressures', 'expected_residual'),
  (
    ((1.0, 2.0, 3.0, 4.0), 2.0 / (2.0 + 4.0)),
    ((0.1, 0.2, 0.3, 0.4), 0.2 / (0.2 + 0.4)),
  ),
)
def test_polygon_euler_residual_matches_pressure_balance_and_winding(
  pressures: tuple[float, float, float, float],
  expected_residual: float,
) -> None:
  vertices = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
  # At rest the vertical edges balance. The top and bottom pressure averages
  # differ by 2 (or 0.2). Normalize that y-momentum imbalance by the sum of
  # the maximum endpoint pressures on those two edges, independent of units.
  state = SimpleNamespace(gamma=1.4, mach=0.0, theta_rad=0.0)
  states = (state,) * 4

  residual = _cell_flux_residual(vertices, states, pressures)
  reversed_residual = _cell_flux_residual(
    tuple(reversed(vertices)),
    tuple(reversed(states)),
    tuple(reversed(pressures)),
  )

  assert residual == pytest.approx(expected_residual)
  assert reversed_residual == pytest.approx(expected_residual)
####


def test_uniform_reference_retains_behind_first_ray_physical_field_failure() -> None:
  result = _uniform_reference_physical_field_candidate()

  assert result.status is MocAmbientPhysicalFieldStatus.AMBIENT_ATTACHMENT_FAILURE
  assert result.field is None
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  assert 'behind_first_ray' in result.message
####


def test_euler_audit_rejects_an_open_or_incomplete_field() -> None:
  upstream = CharacteristicState(
    x_m=0.5,
    y_m=0.5,
    theta_rad=-0.2,
    mach=2.0,
    gamma=1.4,
  )
  shock = solve_marched_attached_shock_field(
    lambda point: replace(upstream, x_m=point[0], y_m=point[1]),
    lambda _point: 100000.0,
    (0.5, 0.5),
    downstream_flow_angle_at=lambda _index, point: 0.05 * point[1] / 0.5,
    sample_count=9,
  )

  audit = measure_moc_physical_field_euler_audit(shock)

  assert audit.status is MocPhysicalFieldEulerAuditStatus.INVALID_INPUT
####


def test_euler_consistent_shock_segment_closes_its_local_jump() -> None:
  segment = solve_euler_consistent_attached_shock_segment(
    CharacteristicState(
      x_m=0.5,
      y_m=0.5,
      theta_rad=0.2,
      mach=2.0,
      gamma=1.4,
    ),
    100000.0,
    0.0,
  )

  assert segment.status is MocEulerShockBoundaryStatus.CONVERGED_LOCAL_SHOCK
  assert segment.converged
  assert segment.local_euler_verified
  assert segment.shock_end_m is not None
  assert segment.shock_end_m[0] > segment.shock_start_m[0]
  assert segment.shock_end_m[1] == 0.0
  assert segment.maximum_shock_jump_residual is not None
  assert segment.maximum_shock_jump_residual < 1.0e-10
  assert segment.physical_closure_verified is False
  assert segment.chain_promotion_blocked
####


def test_euler_consistent_shock_segment_rejects_the_reference_turn_direction() -> None:
  segment = solve_euler_consistent_attached_shock_segment(
    CharacteristicState(
      x_m=0.5,
      y_m=0.5,
      theta_rad=-0.2,
      mach=2.0,
      gamma=1.4,
    ),
    100000.0,
    0.0,
  )

  assert segment.status is MocEulerShockBoundaryStatus.NONCOMPRESSIVE_TURN
  assert segment.converged is False
  assert segment.chain_promotion_blocked
####


def test_euler_consistent_shock_curve_records_mach_cone_orientation() -> None:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  points = tuple(
    (0.5 + index * (-0.1 / tan(shock_angle)), 0.5 - index * 0.1)
    for index in range(6)
  )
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

  curve = fit_euler_consistent_shock_boundary(
    upstream_states,
    (100000.0,) * len(points),
    points,
    (0.0,) * len(points),
  )

  assert curve.status is MocEulerShockBoundaryStatus.CONVERGED_LOCAL_SHOCK
  assert curve.converged
  assert curve.local_euler_verified
  assert curve.orientation is MocEulerShockBoundaryOrientation.MIXED_CHARACTERISTIC_BOUNDARY
  assert curve.companion_boundary_required
  assert not curve.two_family_cauchy_geometry_verified
  assert curve.maximum_shock_jump_residual is not None
  assert curve.maximum_shock_jump_residual < 1.0e-10
  assert curve.maximum_tangent_residual_rad is not None
  assert curve.maximum_tangent_residual_rad < 1.0e-10
  assert curve.physical_closure_verified is False
  assert curve.chain_promotion_blocked
  report = curve.as_report()
  assert report['orientation'] == 'mixed-characteristic-boundary'
  assert report['companion_boundary_required'] is True
####


def test_euler_consistent_shock_curve_rejects_reference_turn_direction() -> None:
  points = ((0.5, 0.5), (0.7, 0.4))
  result = fit_euler_consistent_shock_boundary(
    tuple(
      CharacteristicState(x_m=x, y_m=y, theta_rad=-0.2, mach=2.0, gamma=1.4)
      for x, y in points
    ),
    (100000.0, 100000.0),
    points,
    (0.0, 0.0),
  )

  assert result.status is MocEulerShockBoundaryStatus.NONCOMPRESSIVE_TURN
  assert not result.converged
  assert result.chain_promotion_blocked
####


def test_exact_euler_ambient_march_closes_pressure_and_tangent_boundary() -> None:
  shock_boundary, ambient_pressure = _euler_exact_ambient_fixture()

  march = march_euler_ambient_boundary(shock_boundary, ambient_pressure)

  assert march.status is MocEulerAmbientBoundaryMarchStatus.CONVERGED
  assert march.converged
  assert march.state_sampling_available
  assert len(march.boundary_samples) == len(shock_boundary.shock_points_m)
  assert march.ambient_boundary.converged
  assert march.maximum_absolute_pressure_residual is not None
  assert march.maximum_absolute_pressure_residual < 1.0e-10
  assert march.maximum_absolute_invariant_residual is not None
  assert march.maximum_absolute_invariant_residual < 1.0e-10
  assert march.physical_closure_verified is False
  assert march.chain_promotion_blocked
  assert march.production_claim_allowed is False
  assert march.as_chain_termination_decision().reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
####


def test_attachment_wedge_defaults_to_full_source_pair_search() -> None:
  shock_boundary, ambient_pressure = _euler_exact_ambient_fixture()
  march = march_euler_ambient_boundary(shock_boundary, ambient_pressure)
  assert march.converged

  bounded = solve_euler_ambient_attachment_wedge(
    shock_boundary,
    march,
    candidate_span=2,
  )
  full = solve_euler_ambient_attachment_wedge(shock_boundary, march)

  assert bounded.status is (
    MocEulerAmbientAttachmentWedgeStatus.NO_FORWARD_INTERSECTION
  )
  assert len(bounded.trials) == 5
  assert full.status is (
    MocEulerAmbientAttachmentWedgeStatus.CONVERGED_FIRST_WEDGE
  )
  assert full.accepted_plus_source_index == 2
  assert full.accepted_minus_source_index == 1
  assert len(full.trials) == 8
####


def test_attachment_lattice_is_supported_at_six_source_samples() -> None:
  shock_boundary, ambient_pressure = _euler_exact_ambient_fixture(6)
  march = march_euler_ambient_boundary(shock_boundary, ambient_pressure)

  audit = measure_moc_euler_ambient_attachment_lattice(shock_boundary, march)

  assert audit.status is MocEulerAmbientAttachmentLatticeAuditStatus.VERIFIED
  assert audit.full_lattice_verified
  assert audit.source_sample_count == 6
  assert audit.candidate_pair_count == 15
  assert len(audit.pair_audits) == 15
  assert audit.supported_pair_count == 15
  assert audit.entropy_compatible_pair_count == 15
  assert audit.first_failed_pair is None
  assert audit.supported_minus_source_frontier == tuple(
    (index, 1) for index in range(1, 6)
  )
  assert audit.unsupported_pair_count == 0
  assert audit.minimum_forward_margin_m is not None
  assert audit.minimum_forward_margin_m > 0.0
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


@pytest.mark.parametrize('sample_count', (9, 13))
def test_attachment_lattice_finds_refined_first_ray_support_loss(
  sample_count: int,
) -> None:
  shock_boundary, ambient_pressure = _euler_exact_ambient_fixture(sample_count)
  march = march_euler_ambient_boundary(shock_boundary, ambient_pressure)

  audit = measure_moc_euler_ambient_attachment_lattice(shock_boundary, march)

  assert audit.status is (
    MocEulerAmbientAttachmentLatticeAuditStatus.CHARACTERISTIC_SUPPORT_FAILURE
  )
  assert not audit.full_lattice_verified
  assert audit.source_sample_count == sample_count
  assert audit.candidate_pair_count == sample_count * (sample_count - 1) // 2
  assert len(audit.pair_audits) == audit.candidate_pair_count
  assert audit.first_failed_pair == (6, 1)
  expected_unsupported = (
    {(6, 1), (7, 1), (8, 1)}
    if sample_count == 9
    else {
      *((index, 1) for index in range(6, 13)),
      (12, 2),
    }
  )
  unsupported_pairs = {
    (pair.plus_source_index, pair.minus_source_index)
    for pair in audit.pair_audits
    if not pair.geometry_supported
  }
  assert unsupported_pairs == expected_unsupported
  assert audit.supported_pair_count == (
    audit.candidate_pair_count - len(expected_unsupported)
  )
  assert audit.entropy_compatible_pair_count == audit.candidate_pair_count
  expected_frontier = (
    tuple((index, 1) for index in range(1, 6))
    + tuple((index, 2) for index in range(6, 9))
    if sample_count == 9
    else tuple((index, 1) for index in range(1, 6))
    + tuple((index, 2) for index in range(6, 12))
    + ((12, 3),)
  )
  assert audit.supported_minus_source_frontier == expected_frontier
  assert audit.unsupported_pair_count == len(expected_unsupported)
  first_unsupported = next(
    pair
    for pair in audit.pair_audits
    if (pair.plus_source_index, pair.minus_source_index) == (6, 1)
  )
  assert (
    first_unsupported.plus_source_index,
    first_unsupported.minus_source_index,
  ) == (6, 1)
  assert not first_unsupported.geometry_supported
  assert first_unsupported.entropy_compatible
  assert 'behind_first_ray' in first_unsupported.point_message
  assert audit.as_report()['operator_id'] == (
    'op.moc.euler-ambient-attachment-lattice-audit'
  )
  assert audit.as_report()['first_failed_pair'] == [6, 1]
  assert audit.as_report()['unsupported_pair_count'] == len(expected_unsupported)
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


@pytest.mark.parametrize(
  ('sample_count', 'frontier_ranges', 'supported_pair_count'),
  (
    (
      17,
      ((1, 5, 1), (6, 11, 2), (12, 16, 3)),
      120,
    ),
    (
      25,
      ((1, 5, 1), (6, 11, 2), (12, 16, 3), (17, 22, 4), (23, 24, 5)),
      258,
    ),
    (
      33,
      (
        (1, 5, 1), (6, 11, 2), (12, 16, 3),
        (17, 22, 4), (23, 27, 5), (28, 32, 6),
      ),
      449,
    ),
    (
      49,
      (
        (1, 5, 1), (6, 11, 2), (12, 16, 3), (17, 22, 4),
        (23, 27, 5), (28, 33, 6), (34, 39, 7), (40, 44, 8),
        (45, 48, 9),
      ),
      989,
    ),
  ),
)
def test_attachment_lattice_frontier_moves_as_resolution_increases(
  sample_count: int,
  frontier_ranges: tuple[tuple[int, int, int], ...],
  supported_pair_count: int,
) -> None:
  shock_boundary, ambient_pressure = _euler_exact_ambient_fixture(sample_count)
  march = march_euler_ambient_boundary(shock_boundary, ambient_pressure)

  audit = measure_moc_euler_ambient_attachment_lattice(shock_boundary, march)

  expected_frontier = tuple(
    (plus_index, minus_index)
    for first_plus, last_plus, minus_index in frontier_ranges
    for plus_index in range(first_plus, last_plus + 1)
  )
  expected_supported_pairs = {
    (plus_index, minus_index)
    for plus_index, minimum_minus_index in expected_frontier
    for minus_index in range(minimum_minus_index, plus_index + 1)
  }
  supported_pairs = {
    (pair.plus_source_index, pair.minus_source_index)
    for pair in audit.pair_audits
    if pair.geometry_supported and pair.entropy_compatible
  }
  unsupported_pairs = tuple(
    pair
    for pair in audit.pair_audits
    if not (pair.geometry_supported and pair.entropy_compatible)
  )

  assert audit.status is (
    MocEulerAmbientAttachmentLatticeAuditStatus.CHARACTERISTIC_SUPPORT_FAILURE
  )
  assert audit.supported_pair_count == supported_pair_count
  assert supported_pairs == expected_supported_pairs
  assert audit.supported_minus_source_frontier == expected_frontier
  assert audit.entropy_compatible_pair_count == audit.candidate_pair_count
  assert all(not pair.geometry_supported for pair in unsupported_pairs)
  assert all('behind_first_ray' in pair.point_message for pair in unsupported_pairs)
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


@pytest.mark.parametrize(
  (
    'upstream_mach',
    'turn_rad',
    'frontier_ranges',
    'supported_pair_count',
    'cell_count',
  ),
  (
    (1.8, 0.12, ((1, 8, 1), (9, 16, 2)), 128, 97),
    (2.2, 0.12, ((1, 9, 1), (10, 16, 2)), 129, 98),
    (2.5, 0.25, ((1, 4, 1), (5, 9, 2), (10, 14, 3), (15, 16, 4)), 115, 84),
  ),
)
def test_attachment_lattice_frontier_depends_on_operating_case(
  upstream_mach: float,
  turn_rad: float,
  frontier_ranges: tuple[tuple[int, int, int], ...],
  supported_pair_count: int,
  cell_count: int,
) -> None:
  shock_boundary, ambient_pressure = _euler_exact_ambient_fixture(
    17,
    upstream_mach=upstream_mach,
    turn_rad=turn_rad,
  )
  march = march_euler_ambient_boundary(shock_boundary, ambient_pressure)

  audit = measure_moc_euler_ambient_attachment_lattice(shock_boundary, march)

  expected_frontier = tuple(
    (plus_index, minus_index)
    for first_plus, last_plus, minus_index in frontier_ranges
    for plus_index in range(first_plus, last_plus + 1)
  )
  assert audit.supported_pair_count == supported_pair_count
  assert audit.supported_minus_source_frontier == expected_frontier
  assert audit.entropy_compatible_pair_count == audit.candidate_pair_count
  assert all(
    not pair.geometry_supported and 'behind_first_ray' in pair.point_message
    for pair in audit.pair_audits
    if not pair.geometry_supported or not pair.entropy_compatible
  )
  patch = build_moc_euler_ambient_attachment_patch(audit)
  assert patch.status is MocEulerAmbientAttachmentPatchStatus.CONVERGED_OPEN_PATCH
  assert patch.converged
  assert len(patch.cells) == cell_count
  assert patch.topology.status.value == 'open'
  assert patch.topology.connected
  assert patch.topology.nonmanifold_edge_count == 0
  assert patch.topology.boundary_component_count == 1
  assert patch.topology.boundary_is_closed_cycle
  assert patch.topology.forms_closed_zone
  assert len(patch.cell_euler_residuals) == cell_count
  assert patch.maximum_cell_euler_residual is not None
  assert patch.maximum_cell_euler_residual <= 2.0e-12
  report = patch.as_report()
  assert report['operator_id'] == 'op.moc.euler-ambient-attachment-patch'
  assert report['cell_count'] == cell_count
  assert report['physical_closure_verified'] is False
  assert report['chain_promotion_blocked'] is True
  assert report['production_claim_allowed'] is False
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
  assert patch.physical_closure_verified is False
  assert patch.chain_promotion_blocked
  assert patch.production_claim_allowed is False
####


@pytest.mark.parametrize(
  ('sample_count', 'cell_count'),
  ((6, 6), (9, 18), (13, 47), (17, 89), (25, 211), (33, 386), (49, 894)),
)
def test_supported_attachment_quads_form_one_open_patch_under_refinement(
  sample_count: int,
  cell_count: int,
) -> None:
  shock_boundary, ambient_pressure = _euler_exact_ambient_fixture(sample_count)
  march = march_euler_ambient_boundary(shock_boundary, ambient_pressure)
  audit = measure_moc_euler_ambient_attachment_lattice(shock_boundary, march)

  patch = build_moc_euler_ambient_attachment_patch(audit)

  assert patch.status is MocEulerAmbientAttachmentPatchStatus.CONVERGED_OPEN_PATCH
  assert patch.converged
  assert len(patch.cells) == cell_count
  assert patch.topology.status.value == 'open'
  assert patch.topology.connected
  assert patch.topology.nonmanifold_edge_count == 0
  assert patch.topology.boundary_component_count == 1
  assert patch.topology.boundary_is_closed_cycle
  assert patch.topology.forms_closed_zone
  assert len(patch.cell_euler_residuals) == cell_count
  assert patch.maximum_cell_euler_residual is not None
  assert patch.maximum_cell_euler_residual <= 2.0e-12
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
  assert patch.physical_closure_verified is False
  assert patch.chain_promotion_blocked
  assert patch.production_claim_allowed is False
####


def test_exact_euler_ambient_field_assembles_supported_attachment_patch() -> None:
  shock_boundary, ambient_pressure = _euler_exact_ambient_fixture()

  field = assemble_euler_ambient_shock_field(
    shock_boundary,
    ambient_pressure,
  )
  audit = measure_moc_euler_ambient_shock_field(field)

  assert field.status is MocEulerAmbientShockFieldStatus.CONVERGED_OPEN
  assert field.converged
  assert not field.state_sampling_available
  assert field.ambient_march is not None
  assert field.ambient_march.converged
  assert field.attachment_wedge is not None
  assert field.attachment_wedge.status is (
    MocEulerAmbientAttachmentWedgeStatus.CONVERGED_FIRST_WEDGE
  )
  assert field.attachment_wedge.accepted_plus_source_index == 2
  assert field.attachment_wedge.accepted_minus_source_index == 1
  assert field.attachment_wedge.accepted_forward_margin_m is not None
  assert field.attachment_wedge.accepted_forward_margin_m > 0.0
  assert len(field.attachment_wedge.trials) == 8
  assert sum(trial.accepted for trial in field.attachment_wedge.trials) == 1
  assert field.ambient_march.boundary_samples[1].total_pressure_Pa == pytest.approx(
    shock_boundary.downstream_total_pressure_Pa[2],
    rel=1.0e-12,
  )
  assert field.attachment_patch is not None
  assert field.attachment_patch.converged
  assert field.attachment_patch.candidate_pair_count == 15
  assert field.attachment_patch.supported_pair_count == 15
  assert field.attachment_patch.unexamined_source_pair_count == 0
  assert len(field.attachment_patch.cells) == 6
  assert field.attachment_patch.topology.connected
  assert field.attachment_patch.topology.nonmanifold_edge_count == 0
  assert field.attachment_patch.physical_closure_verified is False
  assert field.attachment_patch.chain_promotion_blocked
  assert field.attachment_patch.production_claim_allowed is False
  assert field.field is None
  assert field.physical_closure_verified is False
  assert field.chain_promotion_blocked
  assert field.as_chain_termination_decision().reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
  assert audit.status is MocEulerAmbientShockFieldAuditStatus.CONVERGED_LOCAL_AUDIT
  assert audit.converged
  assert audit.shock_geometry_verified
  assert audit.shock_jump_verified
  assert audit.ambient_sample_alignment_verified
  assert audit.ambient_direction_verified
  assert audit.ambient_boundary_verified
  assert audit.entropy_lineage_verified
  assert audit.companion_field_verified
  assert audit.promotion_flags_verified
  assert audit.maximum_shock_jump_mass_residual is not None
  assert audit.maximum_shock_jump_mass_residual < 1.0e-8
  assert audit.maximum_ambient_pressure_residual is not None
  assert audit.maximum_ambient_pressure_residual < 1.0e-10
  assert audit.as_report()['operator_id'] == (
    'op.moc.euler-ambient-shock-field-audit'
  )
####


def test_exact_euler_ambient_field_planner_retains_attachment_stop() -> None:
  shock_boundary, ambient_pressure = _euler_exact_ambient_fixture()
  field = assemble_euler_ambient_shock_field(
    shock_boundary,
    ambient_pressure,
  )

  reference = plan_euler_ambient_shock_field_reference(field)
  chain = plan_euler_ambient_shock_field_chain_mock(
    field,
    mock=MocEulerAmbientShockFieldChainMock(
      total_field_count=3,
      axial_translation_m=2.0,
    ),
  )
  audit = measure_moc_euler_ambient_shock_field_chain(chain)

  assert reference.resolved is True
  assert reference.termination.reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
  assert reference.physical_closure_verified is False
  assert reference.diagnostics['chain_promotion_blocked'] is True
  assert reference.diagnostics['canonical_free_boundary_verified'] is False
  assert reference.diagnostics['continued_cell_callback_invoked'] is False
  assert chain.field_count == 1
  assert chain.continued_field_count == 0
  assert chain.steps == ()
  assert chain.termination.reason is MocChainTerminationReason.STATE_NOT_CARRIED
  assert chain.chain_promotion_blocked
  assert chain.physical_closure_verified is False
  assert chain.production_claim_allowed is False
  assert audit.status is MocEulerAmbientShockFieldChainAuditStatus.HANDOFF_FAILURE
  assert not audit.converged
  assert audit.field_count == 1
  assert audit.field_audits_verified is True
  assert audit.handoff_links_verified is False
  assert audit.chain_promotion_blocked
  assert audit.as_report()['operator_id'] == (
    'op.moc.euler-ambient-shock-field-chain-audit'
  )
####


def test_explicit_companion_exact_field_supports_audited_open_chain_mock() -> None:
  shock_boundary, ambient_pressure = _euler_exact_ambient_fixture()
  companion = solve_euler_ambient_companion_boundary_reference(
    shock_boundary,
    ambient_pressure,
    separation_m=0.8,
  )

  field = assemble_euler_ambient_shock_field_from_companion(
    shock_boundary,
    companion,
  )
  field_audit = measure_moc_euler_ambient_shock_field(field)
  chain = plan_euler_ambient_shock_field_chain_mock(
    field,
    mock=MocEulerAmbientShockFieldChainMock(
      total_field_count=3,
      axial_translation_m=2.0,
    ),
  )
  chain_audit = measure_moc_euler_ambient_shock_field_chain(chain)

  assert field.converged
  assert field.ambient_march is None
  assert field.ambient_companion_boundary is companion
  assert field_audit.converged
  assert field_audit.ambient_boundary_kind == (
    'explicit-separated-companion'
  )
  assert field_audit.ambient_sample_alignment_verified
  assert field_audit.ambient_direction_verified
  assert field_audit.ambient_boundary_verified
  assert chain.resolved
  assert chain.field_count == 3
  assert chain.continued_field_count == 2
  assert chain.handoff_links_verified
  assert chain.termination.reason is (
    MocChainTerminationReason.SOLVER_RETURNED_NO_NEXT_CELL
  )
  assert chain_audit.converged
  assert chain_audit.local_sequence_verified
  assert not chain.physical_closure_verified
  assert chain.chain_promotion_blocked
####


def test_exact_euler_ambient_march_rejects_reference_ambient_attachment() -> None:
  shock_boundary, _ = _euler_exact_ambient_fixture()
  reference_ambient_pressure = shock_boundary.downstream_total_pressure_Pa[0] / (
    1.0 + 0.5 * (1.4 - 1.0) * 2.0**2
  ) ** (1.4 / (1.4 - 1.0))

  march = march_euler_ambient_boundary(
    shock_boundary,
    reference_ambient_pressure,
  )

  assert march.status is MocEulerAmbientBoundaryMarchStatus.ATTACHMENT_FAILURE
  assert not march.converged
  assert march.attachment_relative_pressure_residual is not None
  assert abs(march.attachment_relative_pressure_residual) > 0.1
  assert march.chain_promotion_blocked
####


def test_exact_euler_ambient_field_requires_entropy_transport_for_variable_p0() -> None:
  shock_boundary, ambient_pressure = _euler_exact_ambient_fixture()
  variable_pressure = tuple(
    pressure if index == 0 else pressure * (1.0 - 0.01 * index)
    for index, pressure in enumerate(shock_boundary.downstream_total_pressure_Pa)
  )
  variable_upstream_pressure = tuple(
    pressure * (1.0 - 0.01 * index)
    for index, pressure in enumerate(shock_boundary.upstream_total_pressure_Pa)
  )
  variable_shock = replace(
    shock_boundary,
    upstream_total_pressure_Pa=variable_upstream_pressure,
    downstream_total_pressure_Pa=variable_pressure,
  )

  field = assemble_euler_ambient_shock_field(
    variable_shock,
    ambient_pressure,
  )
  audit = measure_moc_euler_ambient_shock_field(field)

  assert field.status is MocEulerAmbientShockFieldStatus.ENTROPY_TRANSPORT_REQUIRED
  assert field.field is None
  assert field.ambient_march is not None
  assert field.ambient_march.converged
  assert field.as_chain_termination_decision().reason is (
    MocChainTerminationReason.FIDELITY_NOT_ALLOWED
  )
  assert audit.status is MocEulerAmbientShockFieldAuditStatus.ENTROPY_FAILURE
  assert audit.ambient_boundary_verified
  assert not audit.entropy_lineage_verified
  assert audit.maximum_entropy_residual is not None
  assert audit.maximum_entropy_residual > 1.0e-3
  assert audit.chain_promotion_blocked
####


def test_solver_owned_ambient_companion_boundary_feeds_the_open_strip() -> None:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  points = tuple(
    (0.5 + index * (-0.1 / tan(shock_angle)), 0.5 - index * 0.1)
    for index in range(6)
  )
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
  shock_boundary = fit_euler_consistent_shock_boundary(
    upstream_states,
    (100000.0,) * len(points),
    points,
    (0.0,) * len(points),
  )

  ambient_pressure = shock_boundary.downstream_total_pressure_Pa[0] / (
    1.0 + 0.5 * (1.4 - 1.0) * 2.0**2
  ) ** (1.4 / (1.4 - 1.0))
  companion = solve_euler_ambient_companion_boundary_reference(
    shock_boundary,
    ambient_pressure,
    separation_m=0.8,
    seed_flow_angle_rad=0.0,
  )

  assert companion.status is MocEulerAmbientCompanionBoundaryStatus.CONVERGED_AMBIENT_COMPANION_BOUNDARY
  assert companion.converged
  assert companion.state_sampling_available
  assert len(companion.samples) == len(points)
  assert companion.maximum_static_pressure_residual is not None
  assert companion.maximum_static_pressure_residual < 1.0e-12
  assert companion.maximum_companion_invariant_residual is not None
  assert companion.maximum_companion_invariant_residual < 1.0e-12
  assert companion.minimum_shock_clearance_m is not None
  assert companion.minimum_shock_clearance_m > 0.79
  assert companion.physical_closure_verified is False
  assert companion.chain_promotion_blocked
  boundary_audit = measure_moc_ambient_companion_boundary(companion)
  assert boundary_audit.status is (
    MocEulerAmbientCompanionBoundaryAuditStatus.CONVERGED_LOCAL_AUDIT
  )
  assert boundary_audit.local_boundary_consistency_verified
  assert boundary_audit.sampling_verified
  assert boundary_audit.pressure_verified
  assert boundary_audit.invariant_verified
  assert boundary_audit.geometry_verified
  assert boundary_audit.fidelity_flags_verified
  assert boundary_audit.as_report()['operator_id'] == (
    'op.moc.euler-ambient-companion-boundary-audit'
  )

  field = assemble_euler_consistent_companion_characteristic_strip(
    shock_boundary,
    companion.samples,
  )
  assert field.converged
  assert field.companion_boundary_contract_verified
  assert field.pressure_lineage_verified
  audit = measure_moc_euler_companion_field(field)
  assert audit.status is MocEulerCompanionFieldAuditStatus.CONVERGED_LOCAL_AUDIT
  assert audit.cell_euler_residuals_verified
  assert field.as_chain_termination_decision().reason is (
    MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  )
  assert companion.as_report()['status'] == 'converged_ambient_companion_boundary'

  spoofed_boundary = replace(
    companion,
    samples=(
      replace(
        companion.samples[0],
        state=replace(
          companion.samples[0].state,
          y_m=companion.samples[0].state.y_m + 0.01,
        ),
      ),
      *companion.samples[1:],
    ),
  )
  spoofed_boundary_audit = measure_moc_ambient_companion_boundary(
    spoofed_boundary
  )
  assert spoofed_boundary_audit.status is (
    MocEulerAmbientCompanionBoundaryAuditStatus.GEOMETRY_FAILURE
  )
  assert not spoofed_boundary_audit.local_boundary_consistency_verified
####


def test_euler_companion_strip_uses_explicit_second_characteristic_boundary() -> None:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  points = tuple(
    (0.5 + index * (-0.1 / tan(shock_angle)), 0.5 - index * 0.1)
    for index in range(6)
  )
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
  shock_boundary = fit_euler_consistent_shock_boundary(
    upstream_states,
    (100000.0,) * len(points),
    points,
    (0.0,) * len(points),
  )
  companion = tuple(
    MocChainBoundarySample(
      CharacteristicState(
        x_m=point[0],
        y_m=point[1] + 0.5,
        theta_rad=0.0,
        mach=2.0,
        gamma=1.4,
      ),
      pressure,
    )
    for point, pressure in zip(
      points,
      shock_boundary.downstream_total_pressure_Pa,
      strict=True,
    )
  )

  field = assemble_euler_consistent_companion_characteristic_strip(
    shock_boundary,
    companion,
  )

  assert field.status is MocEulerCompanionFieldStatus.CONVERGED_OPEN_COMPANION_FIELD
  assert field.converged
  assert field.node_count == len(points)
  assert field.cell_count == len(points) - 1
  assert field.topology.connected
  assert field.topology.forms_closed_zone
  assert field.shock_boundary_local_euler_verified
  assert field.companion_boundary_contract_verified
  assert field.pressure_lineage_verified
  assert field.state_sampling_available
  assert field.physical_closure_verified is False
  assert field.chain_promotion_blocked
  chain_decision = field.as_chain_termination_decision()
  assert chain_decision.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert chain_decision.physical_termination is False
  assert chain_decision.diagnostics['chain_promotion_blocked'] is True
  report = field.as_report()
  assert report['shock_boundary_orientation'] == 'mixed-characteristic-boundary'
  assert report['topology_forms_closed_zone'] is True
  assert report['chain_termination_decision']['reason'] == 'open-physical-closure'

  audit = measure_moc_euler_companion_field(field)
  assert audit.status is MocEulerCompanionFieldAuditStatus.CONVERGED_LOCAL_AUDIT
  assert audit.converged
  assert audit.local_euler_consistency_verified
  assert audit.shock_jump_verified
  assert audit.cell_euler_residuals_finite
  assert audit.field_topology_verified
  assert audit.boundary_geometry_verified
  assert audit.pressure_lineage_verified
  assert audit.promotion_flags_verified
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.as_report()['operator_id'] == 'op.moc.euler-companion-field-audit'

  spoofed = replace(field, chain_promotion_blocked=False)
  spoofed_audit = measure_moc_euler_companion_field(spoofed)
  assert spoofed_audit.status is MocEulerCompanionFieldAuditStatus.FIELD_FAILURE
  assert not spoofed_audit.local_euler_consistency_verified

  bad_companion = list(companion)
  bad_companion[0] = MocChainBoundarySample(
    bad_companion[0].state,
    bad_companion[0].total_pressure_Pa * 1.01,
  )
  rejected = assemble_euler_consistent_companion_characteristic_strip(
    shock_boundary,
    bad_companion,
  )
  assert rejected.status is MocEulerCompanionFieldStatus.PRESSURE_FAILURE
  assert not rejected.converged
  assert rejected.chain_promotion_blocked
####


def test_euler_companion_field_rejects_a_nonconverged_uniform_chain_seed() -> None:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  points = tuple(
    (0.5 + index * (-0.1 / tan(shock_angle)), 0.5 - index * 0.1)
    for index in range(6)
  )
  shock_boundary = fit_euler_consistent_shock_boundary(
    tuple(
      CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=0.2,
        mach=2.0,
        gamma=1.4,
      )
      for point in points
    ),
    (100000.0,) * len(points),
    points,
    (0.0,) * len(points),
  )
  ambient_pressure = shock_boundary.downstream_total_pressure_Pa[0] / (
    1.0 + 0.5 * (1.4 - 1.0) * 2.0**2
  ) ** (1.4 / (1.4 - 1.0))
  companion = solve_euler_ambient_companion_boundary_reference(
    shock_boundary,
    ambient_pressure,
    separation_m=0.8,
  )
  field = assemble_euler_consistent_companion_characteristic_strip(
    shock_boundary,
    companion.samples,
  )

  field_planner = plan_euler_companion_field_reference(field)
  assert field_planner.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert field_planner.resolved
  assert field_planner.physical_closure_verified is False
  assert field_planner.chain_promotion_blocked
  assert field_planner.termination.reason is MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
  assert field_planner.diagnostics['continued_cell_callback_invoked'] is False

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
  assert not generated.field.converged
  assert 'behind_first_ray' in generated.field.message
  chain_planner = plan_euler_companion_field_chain_probe(
    generated.field,
    field,
    start_x_m=0.5,
    end_x_m=1.0,
  )
  assert chain_planner.planner_kind is MocChainPlannerKind.UPSTREAM_COUPLED_RESEARCH
  assert chain_planner.chain.status is MocChainStatus.INVALID_INPUT
  assert chain_planner.chain.termination_reason is MocChainTerminationReason.INVALID_INPUT
  assert chain_planner.chain.physical_termination is False
  assert chain_planner.chain.cell_count == 0
  assert 'chain seed field is not converged' in chain_planner.chain.message
  assert 'behind_first_ray' in chain_planner.chain.message
  assert chain_planner.steps == ()
  assert chain_planner.diagnostics['euler_field_consumed_as_chain_seed'] is False
  assert chain_planner.diagnostics['upstream_field_replacement_policy'] == (
    'never-replace-on-boundary-probe'
  )
####



def test_euler_companion_field_chain_mock_repeats_open_frontiers_without_promotion() -> None:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  points = tuple(
    (0.5 + index * (-0.1 / tan(shock_angle)), 0.5 - index * 0.1)
    for index in range(6)
  )
  shock_boundary = fit_euler_consistent_shock_boundary(
    tuple(
      CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=0.2,
        mach=2.0,
        gamma=1.4,
      )
      for point in points
    ),
    (100000.0,) * len(points),
    points,
    (0.0,) * len(points),
  )
  ambient_pressure = shock_boundary.downstream_total_pressure_Pa[0] / (
    1.0 + 0.5 * (1.4 - 1.0) * 2.0**2
  ) ** (1.4 / (1.4 - 1.0))
  companion = solve_euler_ambient_companion_boundary_reference(
    shock_boundary,
    ambient_pressure,
    separation_m=0.8,
  )
  field = assemble_euler_consistent_companion_characteristic_strip(
    shock_boundary,
    companion.samples,
  )

  planner = plan_euler_companion_field_chain_mock(
    field,
    mock=MocEulerCompanionFieldChainMock(
      total_field_count=3,
      axial_translation_m=2.0,
    ),
  )
  audit = measure_moc_euler_companion_field_chain(planner)

  assert planner.resolved
  assert planner.field_count == 3
  assert planner.continued_field_count == 2
  assert planner.handoff_links_verified is True
  assert planner.termination.reason is MocChainTerminationReason.SOLVER_RETURNED_NO_NEXT_CELL
  assert [step.result_kind for step in planner.steps] == [
    'field-solve-returned',
    'field-solve-returned',
    'termination-returned',
  ]
  assert [field.shock_boundary_points_m[0][0] for field in planner.fields] == pytest.approx(
    (0.5, 2.5, 4.5)
  )
  assert planner.physical_closure_verified is False
  assert planner.chain_promotion_blocked
  assert planner.production_claim_allowed is False
  assert audit.status is MocEulerCompanionFieldChainAuditStatus.CONVERGED_LOCAL_AUDIT
  assert audit.local_sequence_verified
  assert audit.as_report()['operator_id'] == (
    'op.moc.euler-companion-field-chain-audit'
  )
  assert audit.physical_closure_verified is False
  assert audit.chain_promotion_blocked
  assert audit.production_claim_allowed is False
####


def test_euler_companion_field_chain_refinement_remeasures_topology_and_shape() -> None:
  cases = tuple(
    MocEulerCompanionFieldChainRefinementCase(
      resolution=sample_count,
      chain=plan_euler_companion_field_chain_mock(
        _euler_companion_field_for_resolution(sample_count),
        mock=MocEulerCompanionFieldChainMock(
          total_field_count=3,
          axial_translation_m=2.0,
        ),
      ),
    )
    for sample_count in (9, 17, 33)
  )

  measurement = measure_moc_euler_companion_field_chain_refinement(
    cases,
    expected_resolutions=(9, 17, 33),
  )

  assert measurement.status is (
    MocEulerCompanionFieldChainRefinementMeasurementStatus.CONVERGED
  )
  assert measurement.converged
  assert measurement.resolutions == (9, 17, 33)
  assert measurement.expected_resolutions_verified
  assert measurement.resolution_order_verified
  assert measurement.field_count == 3
  assert measurement.continued_field_count == 2
  assert measurement.field_count_consistent
  assert measurement.continued_field_count_consistent
  assert measurement.step_count_consistent
  assert measurement.sample_resolution_verified
  assert measurement.topology_verified
  assert measurement.geometry_shape_verified
  assert measurement.field_euler_audits_verified
  assert measurement.handoff_links_verified is True
  assert measurement.termination_sensitivity_verified is True
  assert measurement.fidelity_flags_verified
  assert measurement.cell_residual_trend_verified
  assert measurement.refinement_convergence_verified
  assert measurement.field_node_counts == ((9, 9, 9), (17, 17, 17), (33, 33, 33))
  assert measurement.field_cell_counts == ((8, 8, 8), (16, 16, 16), (32, 32, 32))
  assert all(
    residual <= 1.0e-10
    for residual in (
      *measurement.axial_extent_residuals_m,
      *measurement.shock_endpoint_residuals_m,
      *measurement.companion_endpoint_residuals_m,
      *measurement.interior_endpoint_residuals_m,
    )
  )
  assert measurement.maximum_cell_euler_residuals[0] > (
    measurement.maximum_cell_euler_residuals[-1]
  )
  assert measurement.physical_closure_verified is False
  assert measurement.chain_promotion_blocked
  assert measurement.production_claim_allowed is False
  assert measurement.as_report()['operator_id'] == (
    'op.moc.euler-companion-field-chain-refinement'
  )

  out_of_order = measure_moc_euler_companion_field_chain_refinement(
    tuple(reversed(cases)),
    expected_resolutions=(9, 17, 33),
  )
  assert out_of_order.status is (
    MocEulerCompanionFieldChainRefinementMeasurementStatus.RESOLUTION_FAILURE
  )
  assert not out_of_order.converged
####
