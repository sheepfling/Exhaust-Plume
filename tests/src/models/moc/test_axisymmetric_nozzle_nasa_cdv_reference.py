"""Verify the quasi-1D nozzle implementation against NASA's CDV table."""

from __future__ import annotations

import json
from math import cos, pi, sqrt
from pathlib import Path

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import (
  AxisymmetricNozzleContour,
  solve_axisymmetric_nozzle_quasi_1d,
)


_REFERENCE_PATH = (
  Path(__file__).resolve().parents[3]
  / 'fixtures'
  / 'validity'
  / 'nasa_cdv_supersonic_centerline_v1.json'
)
_INCH_M = 0.0254
_PSI_PA = 6894.757293168


def test_axisymmetric_nozzle_quasi1d_matches_nasa_cdv_supersonic_profile():
  reference = json.loads(_REFERENCE_PATH.read_text())
  points = reference['reference_points']
  assert reference['source']['not_experimental_data'] is True
  assert reference['source']['wind_cfd_solution_used'] is False
  assert len(points) == 26

  x_control_inches = tuple(5.0 + 0.1 * index for index in range(51))

  def area_in2(x_in: float) -> float:
    return 1.25 - 0.25 * cos((0.2 * x_in - 1.0) * pi)
  ####

  contour = AxisymmetricNozzleContour(
    geometry_id=reference['case_id'],
    x_stations_m=tuple(x_in * _INCH_M for x_in in x_control_inches),
    wall_radii_m=tuple(
      sqrt(area_in2(x_in) / pi) * _INCH_M for x_in in x_control_inches
    ),
  )
  total_pressure_psi = float(reference['conditions']['total_pressure_psi'])
  total_pressure_Pa = total_pressure_psi * _PSI_PA
  profile = solve_axisymmetric_nozzle_quasi_1d(
    contour=contour,
    gas=CaloricallyPerfectGas.dry_air(gamma=1.4),
    total_pressure_Pa=total_pressure_Pa,
    total_temperature_K=(
      float(reference['conditions']['total_temperature_rankine']) * 5.0 / 9.0
    ),
    station_x_m=tuple(float(point['x_in']) * _INCH_M for point in points),
  )

  pressure_relative_errors = tuple(
    abs(
      station.static_pressure_Pa / total_pressure_Pa
      - float(point['static_pressure_psi']) / total_pressure_psi
    )
    / (float(point['static_pressure_psi']) / total_pressure_psi)
    for station, point in zip(profile.stations, points, strict=True)
  )
  mach_relative_errors = tuple(
    abs(station.mach - float(point['axial_mach']))
    / float(point['axial_mach'])
    for station, point in zip(profile.stations, points, strict=True)
  )

  assert max(pressure_relative_errors) <= 1.0e-3
  assert max(mach_relative_errors) <= 5.0e-4
  assert profile.mass_flow_closure_verified
  assert profile.as_report()['production_claim_allowed'] is False
####
