from __future__ import annotations

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc import (
  MocReflectedZoneShockCouplingStatus,
  assemble_reflected_characteristic_zone,
  locate_reflected_wave_origin_candidate,
  sample_reflected_zone_along_shock_path,
  solve_reflected_free_boundary,
  solve_underexpanded_expansion_fan,
)
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.validation import (
  MOC_REFLECTED_BOUNDARY_RAY_ENVELOPE_OPERATOR_ID,
  MocReflectedBoundaryRayEnvelopeStatus,
  trace_reflected_boundary_ray_envelope,
)


def _envelope_proxy_case(mach: float, characteristic_count: int):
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
  return origin
####


@pytest.mark.parametrize(
  ('mach', 'expected_sample_count', 'expected_last_point_m'),
  (
    (1.9, 29, (0.9134172896, 0.0322442122)),
    (2.0, 22, (0.7402178619, 0.0404019479)),
  ),
)
def test_envelope_proxy_front_retains_adjacent_source_pairs_and_unbridged_gaps(
  mach: float,
  expected_sample_count: int,
  expected_last_point_m: tuple[float, float],
) -> None:
  origin = _envelope_proxy_case(mach, 64)

  result = trace_reflected_boundary_ray_envelope(origin)

  assert origin.candidate_found
  assert result.status is MocReflectedBoundaryRayEnvelopeStatus.PARTIAL_ENVELOPE
  assert result.sample_count == expected_sample_count
  assert result.tested_adjacent_pair_count == 64
  assert result.rejected_pair_count == 64 - expected_sample_count
  assert tuple(sample.source_indices for sample in result.samples) == tuple(
    (index, index + 1) for index in range(expected_sample_count)
  )
  assert tuple(rejection.source_indices for rejection in result.rejected_pairs) == tuple(
    (index, index + 1) for index in range(expected_sample_count, 64)
  )
  assert result.samples[0].source_indices == origin.candidate.source_indices
  assert result.samples[0].point_m == pytest.approx(origin.candidate.point_m, abs=1.0e-10)
  assert result.samples[-1].point_m == pytest.approx(expected_last_point_m, abs=2.0e-8)
  assert all(
    first.point_m[0] < second.point_m[0]
    and first.point_m[1] > second.point_m[1]
    for first, second in zip(result.samples, result.samples[1:])
  )
  assert result.origin_candidate_consistent
  assert result.as_report()['operator_id'] == MOC_REFLECTED_BOUNDARY_RAY_ENVELOPE_OPERATOR_ID
  assert result.shock_fit_equation_verified is False
  assert result.physical_closure_verified is False
  assert result.production_claim_allowed is False
####


def test_envelope_proxy_front_is_bounded_and_source_order_stable_under_refinement() -> None:
  results = tuple(
    trace_reflected_boundary_ray_envelope(_envelope_proxy_case(1.9, count))
    for count in (32, 64, 128)
  )

  assert all(result.origin_candidate_consistent for result in results)
  assert all(
    result.tested_adjacent_pair_count == count
    for result, count in zip(results, (32, 64, 128), strict=True)
  )
  assert all(result.sample_count > 0 for result in results)
  retained_fractions = tuple(
    result.sample_count / result.tested_adjacent_pair_count
    for result in results
  )
  assert max(retained_fractions) - min(retained_fractions) < 0.02
  origin_points = tuple(result.samples[0].point_m for result in results)
  assert origin_points[0][0] > origin_points[1][0] > origin_points[2][0]
  assert origin_points[0][1] < origin_points[1][1] < origin_points[2][1]
  assert all(
    all(
      sample.source_indices[1] == sample.source_indices[0] + 1
      for sample in result.samples
    )
    for result in results
  )
  assert all(not result.production_claim_allowed for result in results)
####


@pytest.mark.parametrize(
  (
    'mach',
    'characteristic_count',
    'expected_front_count',
    'expected_node_count',
    'expected_cell_count',
    'expected_supported_count',
    'expected_first_missing',
    'expected_last_supported_point_m',
  ),
  (
    (1.9, 64, 29, 2145, 2144, 5, 5, (0.6435102938, 0.1004271665)),
    (1.9, 128, 57, 8385, 8384, 10, 10, (0.6462956615, 0.1000462858)),
    (2.0, 64, 22, 2145, 2144, 0, 0, None),
  ),
)
def test_source_lattice_stops_at_first_unsupported_envelope_proxy_sample(
  mach: float,
  characteristic_count: int,
  expected_front_count: int,
  expected_node_count: int,
  expected_cell_count: int,
  expected_supported_count: int,
  expected_first_missing: int,
  expected_last_supported_point_m: tuple[float, float] | None,
) -> None:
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
  zone = assemble_reflected_characteristic_zone(
    fan,
    boundary,
    total_pressure_Pa=exit_state.total_pressure_Pa,
  )
  origin = locate_reflected_wave_origin_candidate(
    boundary,
    total_pressure_Pa=exit_state.total_pressure_Pa,
    ambient_pressure_Pa=ambient.pressure_Pa,
  )
  front = trace_reflected_boundary_ray_envelope(origin)

  coupling = sample_reflected_zone_along_shock_path(zone, front.points_m)

  assert front.sample_count == expected_front_count
  assert zone.node_count == expected_node_count
  assert zone.cell_count == expected_cell_count
  assert coupling.status is MocReflectedZoneShockCouplingStatus.OUTSIDE_DOMAIN
  assert coupling.sampled_count == expected_supported_count
  assert coupling.first_missing_sample_index == expected_first_missing
  if expected_last_supported_point_m is None:
    assert coupling.upstream_states == ()
  else:
    assert coupling.upstream_states[-1].x_m == pytest.approx(
      expected_last_supported_point_m[0]
    )
    assert coupling.upstream_states[-1].y_m == pytest.approx(
      expected_last_supported_point_m[1]
    )
  ####
  assert zone.physical_closure_verified is False
  assert zone.chain_promotion_blocked is True
####


def test_envelope_proxy_front_keeps_unavailable_origin_typed_and_nonpromotable() -> None:
  result = trace_reflected_boundary_ray_envelope(_envelope_proxy_case(2.2, 32))

  assert result.status is MocReflectedBoundaryRayEnvelopeStatus.ORIGIN_UNAVAILABLE
  assert result.samples == ()
  assert result.rejected_pairs == ()
  assert result.tested_adjacent_pair_count == 0
  assert result.production_claim_allowed is False
####


def test_envelope_proxy_front_rejects_boolean_tolerances_without_geometry_output() -> None:
  origin = _envelope_proxy_case(1.9, 16)

  result = trace_reflected_boundary_ray_envelope(
    origin,
    position_tolerance_m=True,
  )

  assert result.status is MocReflectedBoundaryRayEnvelopeStatus.INVALID_INPUT
  assert result.samples == ()
  assert result.production_claim_allowed is False
####
