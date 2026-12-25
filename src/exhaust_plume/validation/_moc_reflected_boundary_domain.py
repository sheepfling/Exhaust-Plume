"""No-extrapolation point classification against a retained reflected boundary."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from numbers import Real
from typing import Sequence


class ReflectedBoundaryDomainStatus(str, Enum):
  """Geometric relation of a point to the retained half-plume envelope."""

  WITHIN_DOMAIN = 'within-retained-reflected-boundary-domain'
  OUTSIDE_AXIAL_SUPPORT = 'outside-retained-reflected-boundary-axial-support'
  BELOW_CENTERLINE = 'below-centerline'
  ABOVE_PRESSURE_BOUNDARY = 'above-retained-pressure-boundary'
  INVALID_BOUNDARY_TRACE = 'invalid-retained-pressure-boundary-trace'
####


@dataclass(frozen=True, slots=True)
class ReflectedBoundaryDomainClassification:
  """No-extrapolation classification and interpolated local boundary height."""

  status: ReflectedBoundaryDomainStatus
  boundary_height_m: float | None

  @property
  def within_domain(self) -> bool:
    return self.status is ReflectedBoundaryDomainStatus.WITHIN_DOMAIN
  ####
####


def classify_reflected_boundary_domain_point(
    point_m: tuple[float, float],
    boundary_points_m: Sequence[tuple[float, float]],
    *,
    position_tolerance_m: float,
) -> ReflectedBoundaryDomainClassification:
  """Classify a point inside ``0 <= y <= y_boundary(x)`` without extrapolation."""

  if (
    len(point_m) != 2
    or any(
      isinstance(value, bool)
      or not isinstance(value, Real)
      or not isfinite(float(value))
      for value in point_m
    )
    or isinstance(position_tolerance_m, bool)
    or not isinstance(position_tolerance_m, Real)
    or not isfinite(float(position_tolerance_m))
    or position_tolerance_m <= 0.0
  ):
    raise ValueError('point and position tolerance must be finite real values')
  ####
  if len(boundary_points_m) < 2:
    return ReflectedBoundaryDomainClassification(
      ReflectedBoundaryDomainStatus.INVALID_BOUNDARY_TRACE,
      None,
    )
  ####
  points = tuple((float(x), float(y)) for x, y in boundary_points_m)
  if any(not isfinite(x) or not isfinite(y) or y < 0.0 for x, y in points):
    return ReflectedBoundaryDomainClassification(
      ReflectedBoundaryDomainStatus.INVALID_BOUNDARY_TRACE,
      None,
    )
  ####
  x_values = tuple(point[0] for point in points)
  if any(second <= first for first, second in zip(x_values, x_values[1:])):
    return ReflectedBoundaryDomainClassification(
      ReflectedBoundaryDomainStatus.INVALID_BOUNDARY_TRACE,
      None,
    )
  ####

  x_m, y_m = float(point_m[0]), float(point_m[1])
  tolerance = float(position_tolerance_m)
  if x_m < x_values[0] - tolerance or x_m > x_values[-1] + tolerance:
    return ReflectedBoundaryDomainClassification(
      ReflectedBoundaryDomainStatus.OUTSIDE_AXIAL_SUPPORT,
      None,
    )
  ####
  clamped_x = min(x_values[-1], max(x_values[0], x_m))
  segment_index = max(
    0,
    min(len(points) - 2, bisect_right(x_values, clamped_x) - 1),
  )
  x0, y0 = points[segment_index]
  x1, y1 = points[segment_index + 1]
  fraction = (clamped_x - x0) / (x1 - x0)
  boundary_height = y0 + fraction * (y1 - y0)
  if y_m < -tolerance:
    status = ReflectedBoundaryDomainStatus.BELOW_CENTERLINE
  elif y_m > boundary_height + tolerance:
    status = ReflectedBoundaryDomainStatus.ABOVE_PRESSURE_BOUNDARY
  else:
    status = ReflectedBoundaryDomainStatus.WITHIN_DOMAIN
  ####
  return ReflectedBoundaryDomainClassification(status, boundary_height)
####
