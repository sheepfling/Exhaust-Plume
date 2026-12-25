from __future__ import annotations

import pytest

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import (
  AxisymmetricNozzleContour,
  solve_axisymmetric_nozzle_quasi_1d,
)
from exhaust_plume.models.nozzle.area_mach import calc_area_mach_ratio


def _contour() -> AxisymmetricNozzleContour:
  return AxisymmetricNozzleContour(
    geometry_id='isentropic-test-contour',
    x_stations_m=(0.0, 0.04, 0.10, 0.18),
    wall_radii_m=(0.01, 0.012, 0.020, 0.030),
  )
####


def test_quasi1d_profile_solves_area_mach_and_conserves_choked_mass_flow() -> None:
  gas = CaloricallyPerfectGas.dry_air(gamma=1.4)
  profile = solve_axisymmetric_nozzle_quasi_1d(
    contour=_contour(),
    gas=gas,
    total_pressure_Pa=2.0e6,
    total_temperature_K=1200.0,
  )

  assert tuple(station.x_m for station in profile.stations) == _contour().x_stations_m
  assert profile.stations[0].mach == 1.0
  assert all(station.mach > 1.0 for station in profile.stations[1:])
  assert all(
    right.mach > left.mach
    for left, right in zip(profile.stations, profile.stations[1:])
  )
  assert all(
    calc_area_mach_ratio(station.mach, gas.gamma)
    == pytest.approx(station.area_ratio_to_throat, rel=2.0e-9)
    for station in profile.stations
  )
  assert profile.mass_flow_closure_verified
  assert profile.maximum_relative_mass_flow_residual < 2.0e-8
  assert profile.as_report()['resolved_radial_profile_available'] is False
  assert profile.as_report()['production_claim_allowed'] is False
####


def test_quasi1d_profile_samples_intermediate_contour_stations() -> None:
  profile = solve_axisymmetric_nozzle_quasi_1d(
    contour=_contour(),
    gas=CaloricallyPerfectGas.dry_air(),
    total_pressure_Pa=1.0e6,
    total_temperature_K=900.0,
    station_x_m=(0.0, 0.02, 0.07, 0.14, 0.18),
  )

  assert tuple(station.x_m for station in profile.stations) == (
    0.0,
    0.02,
    0.07,
    0.14,
    0.18,
  )
  assert profile.stations[0].mass_flow_rate_kg_s == pytest.approx(
    profile.expected_choked_mass_flow_rate_kg_s,
    rel=2.0e-8,
  )
  assert len(profile.profile_fingerprint) == 64
####


@pytest.mark.parametrize(
  ('stations', 'message'),
  (
    ((0.01, 0.18), 'exact sonic-throat'),
    ((0.0, 0.17), 'exact nozzle-exit'),
    ((0.0, 0.18, 0.18), 'strictly increasing'),
    ((0.0, 0.181), 'exact nozzle-exit'),
  ),
)
def test_quasi1d_profile_requires_ordered_stations_with_exact_endpoints(
  stations: tuple[float, ...],
  message: str,
) -> None:
  with pytest.raises(ValueError, match=message):
    solve_axisymmetric_nozzle_quasi_1d(
      contour=_contour(),
      gas=CaloricallyPerfectGas.dry_air(),
      total_pressure_Pa=1.0e6,
      total_temperature_K=900.0,
      station_x_m=stations,
    )
  ####
####
