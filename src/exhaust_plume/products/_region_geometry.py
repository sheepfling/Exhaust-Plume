"""Detect overlapping interiors in the viewer's retained axial/radial polygons."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import combinations, pairwise
from math import ulp

from exhaust_plume.contracts import AxisymmetricZoneData


def _bands(polygon, left, right):
  """Pair boundary crossings from low to high radius in one open axial slab."""

  edges = []
  for first, second in pairwise((*polygon, polygon[0])):
    (x0, r0), (x1, r1) = sorted((first, second))
    if x0 <= left and right <= x1:
      # Evaluate from the nearer endpoint to retain shared vertices exactly.
      edges.append(tuple(
        r0 + (r1 - r0) * ((x - x0) / (x1 - x0))
        if x - x0 <= x1 - x else r1 + (r0 - r1) * ((x1 - x) / (x1 - x0))
        for x in (left, right)
      ))
    ####
  ####
  # Within one simple polygon edges cannot change order between vertex cuts.
  edges.sort(key=sum)
  return tuple(zip(edges[::2], edges[1::2], strict=True))
####


def _overlap(first, second):
  points = first + second
  cuts = sorted({x for x, _ in points})
  # Coordinate-scale roundoff guards keep shared edges and tips out of the
  # report, including edges represented by different numbers of segments.
  dx = 16 * max(ulp(x) for x in cuts)
  dr = 16 * max(ulp(r) for _, r in points)
  for left, right in pairwise(cuts):
    width = right - left
    if width <= dx:
      continue
    ####
    for low_a, high_a in _bands(first, left, right):
      for low_b, high_b in _bands(second, left, right):
        # Intersect the two linear inequalities high_a > low_b and
        # high_b > low_a. Checking just the midpoint would miss crossings.
        start, stop = 0.0, 1.0
        for upper, lower in ((high_a, low_b), (high_b, low_a)):
          # On steep edges an axial ulp can span many radial ulps.
          guard = dr + (dx / width) * (abs(upper[1] - upper[0]) + abs(lower[1] - lower[0]))
          a = upper[0] - lower[0] - guard
          b = upper[1] - lower[1] - guard
          if max(a, b) <= 0.0:
            break
          ####
          if a <= 0.0:
            start = max(start, -a / (b - a))
          elif b <= 0.0:
            stop = min(stop, a / (a - b))
          ####
        else:
          if (stop - start) * width > dx:
            return True
          ####
        ####
      ####
    ####
  ####
  return False
####


def overlap_pairs(zones: Sequence[AxisymmetricZoneData]) -> tuple[tuple[str, str], ...]:
  """Return zone IDs in source order for each positive-area overlap in x/r."""

  return tuple(
    (first.zone_id, second.zone_id)
    for first, second in combinations(zones, 2)
    if _overlap(first.polygon_xr_m, second.polygon_xr_m)
  )
####
