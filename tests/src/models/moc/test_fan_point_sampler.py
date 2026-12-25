from __future__ import annotations

from dataclasses import replace

import pytest

from exhaust_plume.models.moc import (
  sample_source_point_expansion_fan,
  solve_source_point_expansion_fan,
)
from exhaust_plume.models.moc.primitives import (
  CharacteristicState,
  MocPrimitiveStatus,
)


def _fan():
  source = CharacteristicState(
    x_m=1.0,
    y_m=0.2,
    theta_rad=0.0,
    mach=2.0,
    gamma=1.4,
  )
  return solve_source_point_expansion_fan(
    source,
    total_pressure_Pa=1_000_000.0,
    ambient_pressure_Pa=100_000.0,
    characteristic_count=8,
  )
####


def test_point_sampler_recovers_simple_wave_state_on_retained_rays() -> None:
  fan = _fan()
  assert fan.converged
  assert fan.matches_source_ray_geometry()
  assert fan.total_pressure_Pa == 1_000_000.0

  for ray_index in (1, 4, 7):
    source_point = fan.source_point_m
    ray_endpoint = fan.lip_ray_centerline_points_m[ray_index]
    sample_fraction = 0.4
    point = (
      source_point[0] + sample_fraction * (ray_endpoint[0] - source_point[0]),
      source_point[1] + sample_fraction * (ray_endpoint[1] - source_point[1]),
    )
    result = sample_source_point_expansion_fan(fan, point)
    retained_ray_state = fan.source_states[ray_index]

    assert result.converged
    assert result.state is not None
    assert result.total_pressure_Pa == fan.total_pressure_Pa
    assert result.state.mach == pytest.approx(retained_ray_state.mach, abs=2.0e-11)
    assert result.state.theta_rad == pytest.approx(
      retained_ray_state.theta_rad,
      abs=2.0e-11,
    )
    assert result.state.gamma == retained_ray_state.gamma
    assert result.ray_angle_residual_rad <= 1.0e-12
  ####
####


def test_fan_geometry_audit_rejects_cell_outside_exact_ray_support() -> None:
  fan = _fan()
  assert fan.converged
  cell = fan.cells[0]
  source_point = fan.source_point_m
  first_ray_point = fan.lip_ray_centerline_points_m[0]
  second_ray_point = fan.lip_ray_centerline_points_m[1]
  displaced_point = (first_ray_point[0] + 1.0e-6, first_ray_point[1])
  displaced_cell = replace(
    cell,
    vertices_xr_m=(source_point, displaced_point, second_ray_point),
  )
  tampered_fan = replace(
    fan,
    cells=(displaced_cell, *fan.cells[1:]),
  )

  assert not tampered_fan.matches_source_ray_geometry()
####


@pytest.mark.parametrize('point_selector', ('axis', 'above-source', 'upstream'))
def test_point_sampler_rejects_points_outside_open_fan(point_selector: str) -> None:
  fan = _fan()
  assert fan.converged
  if point_selector == 'axis':
    point = fan.lip_ray_centerline_points_m[3]
  elif point_selector == 'above-source':
    point = (fan.source_point_m[0] + 0.01, fan.source_point_m[1] + 0.01)
  else:
    point = (fan.source_point_m[0] - 0.01, fan.source_point_m[1] - 0.01)
  ####

  result = sample_source_point_expansion_fan(fan, point)

  assert result.status is MocPrimitiveStatus.OUTSIDE_DOMAIN
  assert result.state is None
  assert result.total_pressure_Pa is None
####


def test_point_sampler_requires_total_pressure_lineage() -> None:
  fan = _fan()
  assert fan.converged

  result = sample_source_point_expansion_fan(
    replace(fan, total_pressure_Pa=None),
    (1.1, 0.15),
  )

  assert result.status is MocPrimitiveStatus.INVALID_INPUT
  assert result.state is None
####
