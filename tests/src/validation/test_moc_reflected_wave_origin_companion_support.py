from __future__ import annotations

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc import (
  locate_reflected_wave_origin_candidate,
  solve_reflected_free_boundary,
  solve_underexpanded_expansion_fan,
)
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.validation import (
  MOC_REFLECTED_WAVE_ORIGIN_COMPANION_SUPPORT_OPERATOR_ID,
  MocReflectedWaveOriginCompanionSupportStatus,
  audit_reflected_wave_origin_opposite_family_support,
)


def _origin_support_case(mach: float, characteristic_count: int):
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
  boundary = solve_reflected_free_boundary(fan, exit_state, ambient)
  assert fan.converged
  assert boundary.converged
  origin = locate_reflected_wave_origin_candidate(
    boundary,
    total_pressure_Pa=exit_state.total_pressure_Pa,
    ambient_pressure_Pa=ambient.pressure_Pa,
  )
  support = audit_reflected_wave_origin_opposite_family_support(
    origin,
    total_pressure_Pa=exit_state.total_pressure_Pa,
  )
  return origin, support
####


def test_origin_companion_support_retains_state_carrying_adjacent_pair():
  origin, support = _origin_support_case(1.9, 64)

  assert origin.candidate_found
  assert support.status is (
    MocReflectedWaveOriginCompanionSupportStatus.SUPPORT_PAIR_FOUND
  )
  assert support.sample_count == 65
  assert support.tested_pair_count == 65 * 65
  assert support.converged_pair_count > 0
  assert support.centerline_source_index is not None
  assert support.boundary_source_indices[1] == support.boundary_source_indices[0] + 1
  assert len(support.one_sided_states) == 2
  assert len(support.one_sided_points_m) == 2
  assert support.origin_distance_m is not None
  assert support.origin_distance_m < 0.005
  assert support.source_segment_length_m is not None
  assert support.origin_x_bracketed
  assert support.same_plus_invariant_residual_rad is not None
  assert support.same_plus_invariant_residual_rad < 1.0e-10
  assert support.one_sided_flow_angle_jump_rad is not None
  assert support.one_sided_flow_angle_jump_rad < 0.0
  assert support.one_sided_mach_jump is not None
  assert support.one_sided_static_pressure_jump_Pa is not None
  assert support.shock_fit_equation_verified is False
  assert support.physical_closure_verified is False
  assert support.production_claim_allowed is False
  report = support.as_report()
  assert report['operator_id'] == MOC_REFLECTED_WAVE_ORIGIN_COMPANION_SUPPORT_OPERATOR_ID
  assert report['checks']['shock_fit_equation_verified'] is False
  assert report['checks']['production_claim_allowed'] is False
####


def test_opposite_family_support_is_case_specific_and_state_carrying():
  _, near_origin = _origin_support_case(1.9, 64)
  _, remote = _origin_support_case(2.0, 64)

  assert near_origin.origin_distance_m is not None
  assert remote.origin_distance_m is not None
  assert near_origin.origin_distance_m < 0.005
  assert remote.origin_distance_m > 0.01
  assert near_origin.same_plus_invariant_residual_rad is not None
  assert remote.same_plus_invariant_residual_rad is not None
  assert near_origin.same_plus_invariant_residual_rad < 1.0e-10
  assert remote.same_plus_invariant_residual_rad < 1.0e-10
  assert not near_origin.production_claim_allowed
  assert not remote.production_claim_allowed
####


def test_mach_two_support_gap_persists_while_one_sided_jump_vanishes():
  supports = tuple(
    _origin_support_case(2.0, count)[1]
    for count in (64, 128, 256)
  )
  distances = tuple(support.origin_distance_m for support in supports)
  segment_lengths = tuple(support.source_segment_length_m for support in supports)
  angle_jumps = tuple(support.one_sided_flow_angle_jump_rad for support in supports)
  pressure_jumps = tuple(support.one_sided_static_pressure_jump_Pa for support in supports)

  assert all(value is not None for value in distances + segment_lengths + angle_jumps + pressure_jumps)
  numeric_distances = tuple(float(value) for value in distances)
  numeric_lengths = tuple(float(value) for value in segment_lengths)
  numeric_angles = tuple(abs(float(value)) for value in angle_jumps)
  numeric_pressures = tuple(abs(float(value)) for value in pressure_jumps)

  assert all(not support.origin_x_bracketed for support in supports)
  assert all(value > 0.01 for value in numeric_distances)
  assert numeric_distances[0] > numeric_distances[1] > numeric_distances[2]
  assert numeric_distances[0] - numeric_distances[1] == pytest.approx(
    2.0 * (numeric_distances[1] - numeric_distances[2]),
    rel=0.01,
  )
  for values in (numeric_lengths, numeric_angles, numeric_pressures):
    assert values[0] > values[1] > values[2] > 0.0
    assert values[0] / values[1] == pytest.approx(2.0, rel=0.01)
    assert values[1] / values[2] == pytest.approx(2.0, rel=0.01)
  ####
  assert all(
    not support.shock_fit_equation_verified
    and not support.physical_closure_verified
    and not support.production_claim_allowed
    for support in supports
  )
####


def test_opposite_family_support_keeps_zero_strength_origin_distinct_from_shock():
  _, coarse = _origin_support_case(1.9, 64)
  _, medium = _origin_support_case(1.9, 128)
  _, refined = _origin_support_case(1.9, 256)

  assert coarse.status is MocReflectedWaveOriginCompanionSupportStatus.SUPPORT_PAIR_FOUND
  assert medium.status is MocReflectedWaveOriginCompanionSupportStatus.SUPPORT_PAIR_FOUND
  assert refined.status is MocReflectedWaveOriginCompanionSupportStatus.SUPPORT_PAIR_FOUND
  assert coarse.one_sided_flow_angle_jump_rad is not None
  assert medium.one_sided_flow_angle_jump_rad is not None
  assert refined.one_sided_flow_angle_jump_rad is not None
  assert abs(medium.one_sided_flow_angle_jump_rad) == pytest.approx(
    0.5 * abs(coarse.one_sided_flow_angle_jump_rad),
    rel=1.0e-8,
  )
  assert abs(refined.one_sided_flow_angle_jump_rad) == pytest.approx(
    0.5 * abs(medium.one_sided_flow_angle_jump_rad),
    rel=1.0e-8,
  )
  assert coarse.origin_distance_m is not None
  assert medium.origin_distance_m is not None
  assert refined.origin_distance_m is not None
  assert medium.origin_distance_m == pytest.approx(
    0.5 * coarse.origin_distance_m,
    rel=0.02,
  )
  assert refined.origin_distance_m == pytest.approx(
    0.5 * medium.origin_distance_m,
    rel=0.02,
  )
  assert coarse.origin_x_bracketed
  assert medium.origin_x_bracketed
  assert refined.origin_x_bracketed
  assert all(
    support.shock_fit_equation_verified is False
    and support.physical_closure_verified is False
    and support.production_claim_allowed is False
    for support in (coarse, medium, refined)
  )
####


def test_opposite_family_support_reports_unavailable_origin_without_promoting():
  _, support = _origin_support_case(2.2, 32)

  assert support.status is MocReflectedWaveOriginCompanionSupportStatus.ORIGIN_UNAVAILABLE
  assert support.total_pressure_Pa is not None
  assert support.one_sided_states == ()
  assert support.origin_distance_m is None
  assert support.shock_fit_equation_verified is False
  assert support.physical_closure_verified is False
  assert support.production_claim_allowed is False
####


def test_opposite_family_support_rejects_invalid_total_pressure_without_fabricating_it():
  origin, _ = _origin_support_case(1.9, 16)

  result = audit_reflected_wave_origin_opposite_family_support(
    origin,
    total_pressure_Pa=0.0,
  )

  assert result.status is MocReflectedWaveOriginCompanionSupportStatus.INVALID_INPUT
  assert result.total_pressure_Pa is None
  assert result.one_sided_static_pressures_Pa == ()
  assert result.production_claim_allowed is False
####


def test_opposite_family_support_rejects_boolean_pressure():
  origin, _ = _origin_support_case(1.9, 16)

  result = audit_reflected_wave_origin_opposite_family_support(
    origin,
    total_pressure_Pa=True,
  )

  assert result.status is MocReflectedWaveOriginCompanionSupportStatus.INVALID_INPUT
  assert result.total_pressure_Pa is None
  assert result.one_sided_states == ()
####
