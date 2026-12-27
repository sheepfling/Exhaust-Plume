"""Connected volumes on the native meridional mesh of a gas selection.

A common wall of positive area connects two bands. A point or circle of
contact alone cannot carry flux between volumes. Cancel common walls
before revolving the boundary, even when an end face is only partly wet.
"""

from __future__ import annotations

from collections import defaultdict
from math import fsum, isclose

import numpy as np

from exhaust_plume.products.full_regions import _FIELDS, _chord_bounds, _layer_values
from exhaust_plume.products.plume_concentration import _volume_weights
from exhaust_plume.products.plume_gas import region_gas
from exhaust_plume.products.plume_inventory import _properties, _union


def _planes(flow):
  s = flow.sections
  main = np.column_stack((s.arc_m, s.center_m, s.tangent))
  planes = np.empty((2*len(main)-1, 7))
  planes[::2] = main
  # Keep unnormalized midplane normals. Normalizing each first would
  # slightly rotate the interpolated disks in a curved plume.
  planes[1::2] = .5*(main[1:]+main[:-1])
  return planes
####


def _measure(flow, runs, weights, totals) -> dict:
  """Compute the actual axial support, allowing cavities and missing intervals."""
  planes = _planes(flow)
  ids = runs[:, 0].astype(int)
  if totals is None:
    if len(ids):
      raise ValueError('A nonempty gas selection has no inventory')
    ####
    return dict(intervals_m=[], occupied_path_m=0., maximum_diameter_m=0., start_m=None, end_m=None,
                bounds_min_m=None, bounds_max_m=None, end_center_m=None, end_drift_m=None,
                volume_m3=0., gas_mass_kg=0., exhaust_mass_kg=0., fields=None, gas=None)
  ####
  support = np.zeros(len(planes)-1, dtype=bool)
  support[ids] = True
  ends = np.flatnonzero(np.diff(support, prepend=False, append=False))
  intervals = planes[ends, 0].reshape((-1, 2))
  tip = planes[ends[-1], 1:4]
  u, v, w = weights[ids%2, :, ids//2].T

  def volume(a, b):
    return (u*a+v*b)*a+w*b*b
  ####

  shells = volume(runs[:, 6], runs[:, 7])-volume(runs[:, 4], runs[:, 5])
  if np.any(shells < 0.) or not isclose(float(shells.sum()), totals['volume_m3'], rel_tol=1.e-8):
    raise ValueError('Selected annuli and the integrated gas inventory disagree')
  ####

  def walls(offset):
    centers = planes[ids+offset]
    return np.column_stack((centers[:, 1:4], runs[:, 6+offset], centers[:, 4:]))
  ####

  low, high = _chord_bounds(walls(0), walls(1))
  return dict(**totals, gas=region_gas(flow.case, totals), intervals_m=intervals.tolist(),
              start_m=float(intervals[0, 0]), end_m=float(intervals[-1, 1]),
              occupied_path_m=float((intervals[:, 1]-intervals[:, 0]).sum()),
              maximum_diameter_m=2.*float(runs[:, 6:8].max()), bounds_min_m=low, bounds_max_m=high,
              end_center_m=tip.tolist(), end_drift_m=float(np.hypot(*tip[1:])))
####


def boundaries(rows):
  """Label connected annuli and orient exposed edges with gas on the right."""
  parent = list(range(len(rows)))
  halves: dict[int, list[int]] = defaultdict(list)
  sides = []
  for i, row in enumerate(rows):
    halves[int(row[0])].append(i)
  ####

  def root(i):
    while i != parent[i]:
      parent[i] = parent[parent[i]]
      i = parent[i]
    ####
    return i
  ####

  def join(i, j):
    a, b = root(i), root(j)
    parent[max(a, b)] = min(a, b)
  ####

  # Each half chord contains disjoint radial bands, in core then layer
  # order. Two consecutive bands may share a wall along the full chord.
  for h, ids in halves.items():
    previous = None
    for i in ids:
      a, b, c, d = rows[i][4:]
      if a > c or b > d or a == c and b == d:
        raise ValueError('Inverted or empty gas band')
      ####
      if previous is not None and (a, b) == tuple(rows[previous][6:]):
        join(previous, i)
        sides.pop()  # Previous outer wall is now internal.
      else:
        if previous is not None and (a < rows[previous][6] or b < rows[previous][7]):
          raise ValueError('Overlapping radial bands')
        ####
        sides.append((i, h+1, b, h, a))
      ####
      sides.append((i, h, c, h+1, d))
      previous = i
    ####
  ####

  # Sweep outward on each plane. Split a partially covered cap at
  # every change of ownership, including a shell opening inside a disk.
  for h in sorted(halves.keys() | {k+1 for k in halves}):
    events = []
    for side, half in enumerate((h, h-1)):
      for i in halves.get(half, []):
        a, b = rows[i][4+side], rows[i][6+side]
        if a < b:
          events.extend(((a, side, i), (b, side, -1)))
        ####
      ####
    ####
    active = [-1, -1]
    lo = 0.
    for r, side, band in sorted(events):
      right, left = active
      if lo < r:
        if left >= 0 and right >= 0:
          join(left, right)
        elif left >= 0:
          sides.append((left, h, r, h, lo))
        elif right >= 0:
          sides.append((right, h, lo, h, r))
        ####
      ####
      active[side] = band
      lo = r
    ####
  ####
  roots = [root(i) for i in range(len(rows))]
  # Stable IDs in path order, then inside out at a common entry plane.
  order = sorted(range(len(rows)), key=lambda i: (rows[i][0], rows[i][4], rows[i][5]))
  labels: dict[int, int] = {}
  for i in order:
    labels.setdefault(roots[i], len(labels)+1)
  ####
  return [labels[r] for r in roots], sides
####


def _owners(bands, numbers, phase, volume):
  """Each positive-volume native state belongs to exactly one component.

  The two halves incident to an occupied station have the same label for
  that ring. When its neighbor is dry the occupied station also owns the
  taper, already included in the native quadrature.
  """
  use = bands[:, 1] == phase
  h, _, first, past = bands[use, :4].astype(int).T
  codes = numbers[use]
  owners = np.zeros_like(volume, dtype=int)
  for parity in (0, 1):
    subset = h%2 == parity
    stations = (h[subset]+1)//2
    changes = np.zeros((len(volume), volume.shape[1]+1), dtype=int)
    np.add.at(changes, (stations, first[subset]), codes[subset])
    np.add.at(changes, (stations, past[subset]), -codes[subset])
    right = np.cumsum(changes[:, :-1], axis=1)
    if np.any((volume > 0) & (owners > 0) & (right > 0) & (owners != right)):
      raise ValueError('An occupied state belongs to two gas regions')
    ####
    np.maximum(owners, right, out=owners)
  ####
  owners[volume <= 0] = 0
  return owners
####


def _fields(flow, phase, n):
  if phase:
    return {k: _layer_values(flow, k) for k, _ in _FIELDS}
  ####
  s = flow.core.sections
  return dict(temperature_K=s.static_temperature_K[:n], pressure_Pa=s.static_pressure_Pa[:n],
              density_kgpm3=s.density_kgpm3[:n], mach=s.mach[:n],
              speed_mps=np.hypot(s.axial_velocity_mps[:n], s.radial_velocity_mps[:n]), exhaust_fraction=1.)
####


def _summaries(flow, bands, ids, inventory):
  """Group occupied state samples once per phase, independently of the display mesh."""
  sums: dict[int, dict | None] = {}
  for phase, volume in enumerate((inventory.core_volume_m3, inventory.layer_volume_m3)):
    if not volume.size or not np.any(bands[:, 1] == phase):
      continue
    ####
    owners = _owners(bands, ids, phase, volume)
    columns = _fields(flow, phase, len(volume))
    # Reductions on each subarray retain extrema without averaging means
    # across components or allocating one full grid for every pocket.
    idx = np.flatnonzero(owners)
    labels = owners.ravel()[idx]
    order = np.argsort(labels, kind='stable')
    ij = np.unravel_index(idx[order], volume.shape)
    weights = volume[ij]
    fields = {k: np.broadcast_to(v, volume.shape)[ij] for k, v in columns.items()}
    for number, span in _spans(labels[order]):
      part = _properties(weights[span], {k: a[span] for k, a in fields.items()})
      sums[number] = _union(sums.get(number), part)
    ####
  ####
  return sums
####


def _spans(sorted_ids):
  if not len(sorted_ids):
    return
  ####
  ids, starts = np.unique(sorted_ids, return_index=True)
  for number, begin, end in zip(ids, starts, [*starts[1:], len(sorted_ids)], strict=True):
    yield int(number), slice(begin, end)
  ####
####


def components(flow, rows, inventory, summary):
  """Return an ownership list and per-component inventories in the native frame."""
  if not rows:
    return [], []
  ####
  labels, _ = boundaries(rows)
  if max(labels) == 1:
    phases = sorted({'layer' if r[1] else 'core' for r in rows})
    return labels, [dict(component=1, phases=phases, **summary)]
  ####
  bands = np.array(rows)
  ids = np.array(labels)
  weights = _volume_weights(flow)
  totals = _summaries(flow, bands, ids, inventory)
  order = np.argsort(ids, kind='stable')
  parts = []
  for number, span in _spans(ids[order]):
    sub = bands[order[span]]
    amounts = _measure(flow, sub, weights, totals[number])
    if len(amounts['intervals_m']) != 1:
      raise ValueError('A connected gas component cannot span a gap')
    ####
    phases = sorted({'layer' if phase else 'core' for phase in sub[:, 1]})
    parts.append(dict(component=number, phases=phases, **amounts))
  ####
  for field in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
    if not isclose(fsum(p[field] for p in parts), summary[field], rel_tol=1.e-9):
      raise ValueError('Gas components do not reproduce the selected '+field)
    ####
  ####
  return labels, parts
####
