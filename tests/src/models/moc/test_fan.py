from __future__ import annotations

from math import isclose

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc import (
  CharacteristicState,
  MocPrimitiveStatus,
  solve_source_point_expansion_fan,
  solve_underexpanded_expansion_fan,
)
from exhaust_plume.models.nozzle.exit_state import derive_ambient_state, derive_uniform_nozzle_exit


def _case(*, exit_mach: float = 2.0, exit_total_pressure: float = 2000000.0):
  gas = CaloricallyPerfectGas.dry_air()
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=exit_mach,
      total_pressure_Pa=exit_total_pressure,
      total_temperature_K=900.0,
      exit_radius_m=0.05,
    ),
    gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=101325.0, temperature_K=300.0),
    gas,
  )
  return exit_state, ambient
####


def test_underexpanded_fan_reaches_ambient_pressure_and_validates_cells() -> None:
  exit_state, ambient = _case()
  result = solve_underexpanded_expansion_fan(exit_state, ambient, characteristic_count=8)

  assert result.converged
  assert len(result.states) == 9
  assert len(result.centerline_states) == 9
  assert len(result.lip_states) == 9
  assert len(result.centerline_points_m) == 9
  assert len(result.lip_ray_centerline_points_m) == 9
  assert len(result.cells) == 8
  assert result.terminal_pressure_residual == pytest.approx(0.0, abs=1.0e-12)
  assert all(cell.geometry_status.value == 'valid' for cell in result.cells)
  assert all(state.x_m == pytest.approx(0.0) and state.y_m == pytest.approx(0.05) for state in result.lip_states)
  assert all(state.y_m == pytest.approx(0.0) for state in result.states)
  assert all(state.theta_rad == pytest.approx(0.0, abs=1.0e-12) for state in result.centerline_states)
  assert all(
    state.x_m == pytest.approx(point[0], abs=1.0e-12)
    for state, point in zip(result.centerline_states, result.centerline_points_m, strict=True)
  )
  assert all(
    right[0] > left[0]
    for left, right in zip(result.centerline_points_m, result.centerline_points_m[1:])
  )
  assert isclose(result.states[-1].theta_rad - result.states[0].theta_rad, result.terminal_turn_rad)
  assert result.lip_ray_centerline_points_m[-1][0] > result.centerline_points_m[-1][0]
####


def test_fan_rejects_matched_or_overexpanded_exit() -> None:
  exit_state, ambient = _case(exit_total_pressure=80000.0)
  result = solve_underexpanded_expansion_fan(exit_state, ambient)

  assert result.status is MocPrimitiveStatus.OUTSIDE_DOMAIN
  assert not result.cells
####


def test_fan_requires_multiple_characteristics() -> None:
  exit_state, ambient = _case()
  with pytest.raises(ValueError, match='at least two'):
    solve_underexpanded_expansion_fan(exit_state, ambient, characteristic_count=1)
  ####
####


def test_source_point_fan_preserves_exact_source_and_closes_local_pressure() -> None:
  source = CharacteristicState(
    x_m=6.274515088765302,
    y_m=0.06929848868959038,
    theta_rad=-0.006996875271675526,
    mach=1.4024615118942165,
    gamma=1.4,
  )
  source_total_pressure_Pa = 764819.1792800319
  source_static_pressure_Pa = 239505.58149503343
  ambient_pressure_Pa = 212165.99747295343

  result = solve_source_point_expansion_fan(
    source,
    source_total_pressure_Pa,
    ambient_pressure_Pa,
    characteristic_count=8,
    source_static_pressure_Pa=source_static_pressure_Pa,
  )

  assert result.converged
  assert result.source_point_m == (source.x_m, source.y_m)
  assert result.exit_pressure_Pa == pytest.approx(source_static_pressure_Pa, rel=1e-10)
  assert result.terminal_pressure_Pa == pytest.approx(ambient_pressure_Pa, rel=1e-10)
  assert result.terminal_pressure_residual == pytest.approx(0.0, abs=1e-10)
  assert len(result.source_states) == 9
  assert len(result.centerline_states) == 9
  assert len(result.cells) == 8
  source_k_plus = result.source_states[0].k_plus
  assert all(state.k_plus == pytest.approx(source_k_plus, abs=1e-10) for state in result.source_states)
  assert all(
    centerline.k_minus == pytest.approx(source_state.k_minus, abs=1e-10)
    for source_state, centerline in zip(
      result.source_states,
      result.centerline_states,
      strict=True,
    )
  )
  assert all(
    point[0] > source.x_m and point[1] == 0.0
    for point in result.centerline_points_m
  )
  assert all(
    cell.vertices_xr_m[0] == (source.x_m, source.y_m)
    for cell in result.cells
  )
  assert all(
    cell.vertices_xr_m
    == (
      (source.x_m, source.y_m),
      result.lip_ray_centerline_points_m[index],
      result.lip_ray_centerline_points_m[index + 1],
    )
    for index, cell in enumerate(result.cells)
  )
  assert all(
    cell.state.x_m
    == pytest.approx(
      sum(point[0] for point in cell.vertices_xr_m) / 3.0,
      abs=1.0e-12,
    )
    and cell.state.y_m
    == pytest.approx(
      sum(point[1] for point in cell.vertices_xr_m) / 3.0,
      abs=1.0e-12,
    )
    for cell in result.cells
  )
####


def test_source_point_fan_reports_degenerate_near_axis_cell_as_geometry_failure() -> None:
  source = CharacteristicState(
    x_m=0.0,
    y_m=1.0e-6,
    theta_rad=-0.006,
    mach=2.0,
    gamma=1.4,
  )

  result = solve_source_point_expansion_fan(
    source,
    2000000.0,
    200000.0,
    characteristic_count=8,
  )

  assert result.status is MocPrimitiveStatus.GEOMETRY_FAILURE
  assert not result.cells
  assert result.source_point_m == (source.x_m, source.y_m)
  assert 'zero_area' in result.message
####
