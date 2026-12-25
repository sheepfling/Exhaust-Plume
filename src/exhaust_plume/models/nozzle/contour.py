"""Resolved axisymmetric divergent-nozzle wall geometry.

This geometry starts at the sonic throat and describes the divergent wall to
the exit lip.  It is kept separate from ``NozzleGeometry``: the latter is an
equivalent-area quasi-one-dimensional input and does not resolve a wall
contour or an internal Euler solution.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from hashlib import sha256
from json import dumps
from math import atan, isfinite, pi

from pydantic import BaseModel, ConfigDict, Field, model_validator

__all__ = (
  'AxisymmetricNozzleContour',
  'AxisymmetricNozzleContourSample',
)


@dataclass(frozen=True, slots=True)
class AxisymmetricNozzleContourSample:
  """Wall geometry sampled at one axial station, with angle from +x."""

  x_m: float
  wall_radius_m: float
  wall_slope_dr_dx: float
  wall_tangent_angle_rad: float
  cross_section_area_m2: float
  area_ratio_to_throat: float

  def as_report(self) -> dict[str, float]:
    return {
      'x_m': self.x_m,
      'wall_radius_m': self.wall_radius_m,
      'wall_slope_dr_dx': self.wall_slope_dr_dx,
      'wall_tangent_angle_rad': self.wall_tangent_angle_rad,
      'cross_section_area_m2': self.cross_section_area_m2,
      'area_ratio_to_throat': self.area_ratio_to_throat,
    }
  ####
####


class AxisymmetricNozzleContour(BaseModel):
  """Monotone, shape-preserving wall contour from sonic throat to exit.

  ``x_stations_m`` and ``wall_radii_m`` are exact control points. Between
  them, a monotone piecewise-cubic Hermite interpolant is used. The model
  supplies geometry and the exit-lip tangent only; it does not solve nozzle
  flow, boundary layers, separation, or a plume.
  """

  model_config = ConfigDict(frozen=True, extra='forbid', allow_inf_nan=False)

  geometry_id: str = Field(min_length=1)
  x_stations_m: tuple[float, ...] = Field(min_length=2)
  wall_radii_m: tuple[float, ...] = Field(min_length=2)

  @model_validator(mode='after')
  def validate_contour(self) -> AxisymmetricNozzleContour:
    xs = tuple(float(value) for value in self.x_stations_m)
    radii = tuple(float(value) for value in self.wall_radii_m)
    if len(xs) != len(radii):
      raise ValueError('x_stations_m and wall_radii_m must have equal lengths')
    ####
    if any(not isfinite(value) for value in (*xs, *radii)):
      raise ValueError('contour coordinates must be finite')
    ####
    if any(right <= left for left, right in zip(xs, xs[1:])):
      raise ValueError('x_stations_m must be strictly increasing')
    ####
    if any(radius <= 0.0 for radius in radii):
      raise ValueError('wall radii must be positive')
    ####
    if any(right < left for left, right in zip(radii, radii[1:])):
      raise ValueError('divergent wall radii must be nondecreasing')
    ####
    if radii[-1] <= radii[0]:
      raise ValueError('exit radius must exceed the sonic-throat radius')
    ####
    object.__setattr__(self, 'x_stations_m', xs)
    object.__setattr__(self, 'wall_radii_m', radii)
    return self
  ####

  @property
  def throat_station_m(self) -> float:
    return self.x_stations_m[0]
  ####

  @property
  def exit_station_m(self) -> float:
    return self.x_stations_m[-1]
  ####

  @property
  def throat_radius_m(self) -> float:
    return self.wall_radii_m[0]
  ####

  @property
  def exit_radius_m(self) -> float:
    return self.wall_radii_m[-1]
  ####

  @property
  def exit_area_ratio(self) -> float:
    return (self.exit_radius_m / self.throat_radius_m) ** 2
  ####

  @property
  def geometry_fingerprint(self) -> str:
    canonical = dumps(
      {
        'model': 'axisymmetric-nozzle-contour-pchip-v1',
        'geometry_id': self.geometry_id,
        'x_stations_m': self.x_stations_m,
        'wall_radii_m': self.wall_radii_m,
      },
      sort_keys=True,
      separators=(',', ':'),
      allow_nan=False,
    ).encode('utf-8')
    return sha256(canonical).hexdigest()
  ####

  @property
  def exit_lip_tangent_angle_rad(self) -> float:
    return self.sample(self.exit_station_m).wall_tangent_angle_rad
  ####

  def sample(self, x_m: float) -> AxisymmetricNozzleContourSample:
    """Sample the wall and its analytic segment derivative in-domain only."""

    if isinstance(x_m, bool):
      raise TypeError('x_m must be a real axial coordinate, not bool')
    ####
    x = float(x_m)
    if not isfinite(x):
      raise ValueError('x_m must be finite')
    ####
    if x < self.throat_station_m or x > self.exit_station_m:
      raise ValueError('x_m lies outside the retained nozzle contour')
    ####

    xs = self.x_stations_m
    radii = self.wall_radii_m
    slopes = _pchip_slopes(xs, radii)
    segment = min(bisect_right(xs, x) - 1, len(xs) - 2)
    segment = max(segment, 0)
    width = xs[segment + 1] - xs[segment]
    t = (x - xs[segment]) / width
    t2 = t * t
    t3 = t2 * t
    radius = (
      (2.0 * t3 - 3.0 * t2 + 1.0) * radii[segment]
      + (t3 - 2.0 * t2 + t) * width * slopes[segment]
      + (-2.0 * t3 + 3.0 * t2) * radii[segment + 1]
      + (t3 - t2) * width * slopes[segment + 1]
    )
    slope = (
      (6.0 * t2 - 6.0 * t) * radii[segment] / width
      + (3.0 * t2 - 4.0 * t + 1.0) * slopes[segment]
      + (-6.0 * t2 + 6.0 * t) * radii[segment + 1] / width
      + (3.0 * t2 - 2.0 * t) * slopes[segment + 1]
    )
    if x == xs[segment]:
      radius = radii[segment]
    elif x == xs[segment + 1]:
      radius = radii[segment + 1]
    ####
    throat_radius = self.throat_radius_m
    return AxisymmetricNozzleContourSample(
      x_m=x,
      wall_radius_m=radius,
      wall_slope_dr_dx=slope,
      wall_tangent_angle_rad=atan(slope),
      cross_section_area_m2=pi * radius * radius,
      area_ratio_to_throat=(radius / throat_radius) ** 2,
    )
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-nozzle-contour-pchip-v1',
      'geometry_id': self.geometry_id,
      'geometry_fingerprint': self.geometry_fingerprint,
      'x_stations_m': self.x_stations_m,
      'wall_radii_m': self.wall_radii_m,
      'throat_radius_m': self.throat_radius_m,
      'exit_radius_m': self.exit_radius_m,
      'exit_area_ratio': self.exit_area_ratio,
      'exit_lip_tangent_angle_rad': self.exit_lip_tangent_angle_rad,
      'flow_solution_available': False,
      'production_claim_allowed': False,
    }
  ####
####


def _pchip_slopes(
  xs: tuple[float, ...],
  ys: tuple[float, ...],
) -> tuple[float, ...]:
  """Return Fritsch-Carlson shape-preserving derivatives at the knots."""

  widths = tuple(right - left for left, right in zip(xs, xs[1:]))
  secants = tuple(
    (ys[index + 1] - ys[index]) / widths[index]
    for index in range(len(widths))
  )
  if len(secants) == 1:
    return (secants[0], secants[0])
  ####

  derivatives = [0.0] * len(xs)
  for index in range(1, len(xs) - 1):
    left = secants[index - 1]
    right = secants[index]
    if left == 0.0 or right == 0.0:
      continue
    ####
    left_width = widths[index - 1]
    right_width = widths[index]
    weight_left = 2.0 * right_width + left_width
    weight_right = right_width + 2.0 * left_width
    derivatives[index] = (weight_left + weight_right) / (
      weight_left / left + weight_right / right
    )
  ####

  first = _endpoint_slope(widths[0], widths[1], secants[0], secants[1])
  last = _endpoint_slope(widths[-1], widths[-2], secants[-1], secants[-2])
  derivatives[0] = first
  derivatives[-1] = last
  return tuple(derivatives)
####


def _endpoint_slope(
  first_width: float,
  second_width: float,
  first_secant: float,
  second_secant: float,
) -> float:
  estimate = (
    (2.0 * first_width + second_width) * first_secant
    - first_width * second_secant
  ) / (first_width + second_width)
  if estimate <= 0.0:
    return 0.0
  ####
  if first_secant == 0.0:
    return 0.0
  ####
  return min(estimate, 3.0 * first_secant)
####
