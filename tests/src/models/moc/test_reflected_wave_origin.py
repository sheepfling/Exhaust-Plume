from __future__ import annotations

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc import (
  MocReflectedWaveOriginStatus,
  locate_reflected_wave_origin_candidate,
  solve_reflected_free_boundary,
  solve_underexpanded_expansion_fan,
)
from exhaust_plume.models.nozzle.exit_state import derive_ambient_state, derive_uniform_nozzle_exit


def _reflected_boundary(characteristic_count: int):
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
  boundary = solve_reflected_free_boundary(fan, exit_state, ambient)
  assert fan.converged
  assert boundary.converged
  return exit_state, ambient, boundary
####


def test_reflected_free_boundary_locates_first_inward_same_family_intersection():
  exit_state, ambient, boundary = _reflected_boundary(64)

  result = locate_reflected_wave_origin_candidate(
    boundary,
    total_pressure_Pa=exit_state.total_pressure_Pa,
    ambient_pressure_Pa=ambient.pressure_Pa,
  )

  assert result.status is MocReflectedWaveOriginStatus.ORIGIN_CANDIDATE
  assert result.candidate is not None
  assert result.candidate.source_indices == (0, 1)
  assert result.candidate.point_m[0] == pytest.approx(0.568975764, abs=1.0e-7)
  assert result.candidate.point_m[1] > 0.0
  assert result.candidate.flow_angle_jump_rad < 0.0
  assert result.candidate.mach_jump == pytest.approx(0.0, abs=1.0e-12)
  assert result.maximum_relative_ambient_pressure_residual is not None
  assert result.maximum_relative_ambient_pressure_residual <= 1.0e-9
  assert result.maximum_boundary_tangent_residual is not None
  assert result.maximum_boundary_tangent_residual <= 1.0e-8
  assert (
    result.candidate_geometry_kind
    == 'constant-direction-boundary-ray-envelope-approximation'
  )
  assert result.as_report()['status'] == 'reflected-boundary-ray-onset-proxy'
  assert result.state_carrying_caustic_verified is False
  assert result.as_report()['state_carrying_caustic_verified'] is False
  assert not result.shock_fitted
  assert not result.physical_closure_verified
  assert not result.production_claim_allowed
####


def test_reflected_wave_origin_and_angular_jump_refine_separately():
  results = []
  for count in (8, 16, 32, 64):
    exit_state, ambient, boundary = _reflected_boundary(count)
    result = locate_reflected_wave_origin_candidate(
      boundary,
      total_pressure_Pa=exit_state.total_pressure_Pa,
      ambient_pressure_Pa=ambient.pressure_Pa,
    )
    assert result.candidate_found
    assert result.candidate is not None
    results.append(result.candidate)
  ####

  coordinate_changes = tuple(
    results[index].point_m[0] - results[index + 1].point_m[0]
    for index in range(len(results) - 1)
  )
  assert all(change > 0.0 for change in coordinate_changes)
  assert coordinate_changes[1] / coordinate_changes[0] == pytest.approx(0.4914, abs=0.01)
  assert coordinate_changes[2] / coordinate_changes[1] == pytest.approx(0.4956, abs=0.01)

  angular_jumps = tuple(abs(result.flow_angle_jump_rad) for result in results)
  assert all(
    angular_jumps[index + 1] / angular_jumps[index] == pytest.approx(0.5, abs=1.0e-9)
    for index in range(len(angular_jumps) - 1)
  )
####
