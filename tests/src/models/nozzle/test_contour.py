from __future__ import annotations

import pytest
from pydantic import ValidationError

from exhaust_plume.models.nozzle import AxisymmetricNozzleContour


def _contour() -> AxisymmetricNozzleContour:
  return AxisymmetricNozzleContour(
    geometry_id='research-contour',
    x_stations_m=(0.0, 0.04, 0.10, 0.18),
    wall_radii_m=(0.01, 0.012, 0.020, 0.030),
  )
####


def test_contour_interpolates_monotonically_and_retains_exact_knots() -> None:
  contour = _contour()
  samples = tuple(contour.sample(index * 0.001) for index in range(181))

  assert tuple(contour.sample(x).wall_radius_m for x in contour.x_stations_m) == (
    contour.wall_radii_m
  )
  assert all(
    right.wall_radius_m >= left.wall_radius_m
    for left, right in zip(samples, samples[1:])
  )
  assert all(sample.wall_slope_dr_dx >= 0.0 for sample in samples)
  assert all(
    contour.throat_radius_m <= sample.wall_radius_m <= contour.exit_radius_m
    for sample in samples
  )
####


def test_contour_reports_exit_lip_tangent_and_geometry_fingerprint() -> None:
  contour = _contour()
  exit_sample = contour.sample(contour.exit_station_m)
  report = contour.as_report()

  assert contour.exit_area_ratio == pytest.approx(9.0)
  assert contour.exit_lip_tangent_angle_rad == pytest.approx(
    exit_sample.wall_tangent_angle_rad
  )
  assert exit_sample.cross_section_area_m2 == pytest.approx(
    3.141592653589793 * contour.exit_radius_m**2
  )
  assert len(contour.geometry_fingerprint) == 64
  assert report['geometry_fingerprint'] == contour.geometry_fingerprint
  assert report['flow_solution_available'] is False
  assert report['production_claim_allowed'] is False
####


@pytest.mark.parametrize(
  ('xs', 'radii', 'message'),
  (
    ((0.0, 0.0), (0.01, 0.02), 'strictly increasing'),
    ((0.0, 1.0), (0.02, 0.01), 'nondecreasing'),
    ((0.0, 1.0), (0.01, 0.01), 'exceed'),
    ((0.0, 0.5, 1.0), (0.01, 0.02), 'equal lengths'),
  ),
)
def test_contour_rejects_invalid_geometry(
  xs: tuple[float, ...],
  radii: tuple[float, ...],
  message: str,
) -> None:
  with pytest.raises(ValidationError, match=message):
    AxisymmetricNozzleContour(
      geometry_id='invalid',
      x_stations_m=xs,
      wall_radii_m=radii,
    )
  ####
####


@pytest.mark.parametrize('x_m', (-0.001, 0.181, float('nan'), float('inf')))
def test_contour_rejects_out_of_domain_and_nonfinite_queries(x_m: float) -> None:
  with pytest.raises(ValueError):
    _contour().sample(x_m)
  ####
####


def test_contour_rejects_boolean_query_coordinate() -> None:
  with pytest.raises(TypeError, match='not bool'):
    _contour().sample(True)
  ####
####
