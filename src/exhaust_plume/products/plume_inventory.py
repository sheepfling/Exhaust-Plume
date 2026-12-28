"""Steady gas inventory of spatial regions in a solved circular plume.

Integrate the states chosen by the spatial sampler. Inventory is gas mass
in the retained volume, distinct from the mass flow through an exit.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isclose

import numpy as np

from exhaust_plume.products.full_regions import PlumeFlow, _FIELDS, _chord_bounds, _layer_values, dimensions, radial_edges
from exhaust_plume.products.plume_concentration import ConcentrationRegion, _volume_weights, concentration_regions
from exhaust_plume.products.plume_gas import region_gas


@dataclass(frozen=True, eq=False)
class PlumeInventory:
  """Cubic metres assigned to each native state and summaries of occupied regions."""

  core_volume_m3: np.ndarray
  layer_volume_m3: np.ndarray
  regions: tuple[dict, ...]
####


def _ring_volumes(edges, weights):
  """Integrate each half chord and assign it to its occupied station.

  Edges include the inner boundary. The midplane separates the nearest
  station owners. At the birth or disappearance of a ring the occupied
  neighbor supplies both states, as in sample_sr and sample_xyz.
  """
  result = np.zeros((len(edges), edges.shape[1]-1))
  if len(edges) < 2:
    return result
  ####
  left, right = edges[:-1], edges[1:]
  mid = .5*(left+right)
  occupied = np.diff(edges, axis=1) > 0.
  for side, (a, b) in enumerate(((left, mid), (mid, right))):
    u, v, w = weights[side, :, :, None]
    # Radial differencing of cumulative disk volumes gives the shells.
    annuli = np.diff((u*a+v*b)*a+w*b*b, axis=1)
    use_left = occupied[:-1] if side == 0 else ~occupied[1:]
    result[:-1] += np.where(use_left, annuli, 0.)
    result[1:] += np.where(use_left, 0., annuli)
  ####
  if not np.isfinite(result).all() or np.any(result < 0.) or np.any(result[~occupied]):
    raise ValueError('Invalid spatial volumes for the transported annuli')
  ####
  return result
####


def _properties(volume, fields, mask=None) -> dict | None:
  """Minimum, volume-weighted mean and maximum over positive volumes."""
  included = volume > 0
  if mask is not None:
    included &= mask
  ####
  if not included.any():
    return None
  ####
  v = volume[included]
  total = float(v.sum())
  stats = {}
  for key, column in fields.items():
    values = np.asarray(column)
    if values.ndim == 0:
      stats[key] = (float(values),)*3
    else:
      q = np.broadcast_to(values, volume.shape)[included]
      stats[key] = (float(q.min()), float(np.sum(v*q)/total), float(q.max()))
    ####
  ####
  gas = np.broadcast_to(fields['density_kgpm3'], volume.shape)[included]*v
  fraction = np.broadcast_to(fields['exhaust_fraction'], volume.shape)[included]
  return dict(volume_m3=total, gas_mass_kg=float(gas.sum()), exhaust_mass_kg=float(np.sum(gas*fraction)), fields=stats)
####


def _core_properties(native, volume, span):
  return _properties(volume, {
    'temperature_K': native.static_temperature_K[span], 'pressure_Pa': native.static_pressure_Pa[span],
    'density_kgpm3': native.density_kgpm3[span], 'mach': native.mach[span],
    'speed_mps': np.hypot(native.axial_velocity_mps[span], native.radial_velocity_mps[span]), 'exhaust_fraction': 1.,
  })
####


def _union(a, b) -> dict | None:
  """Combine disjoint subvolumes without averaging their means equally."""
  if a is None or b is None:
    return a or b
  ####
  result = {key: a[key]+b[key] for key in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg')}
  fields = {}
  for key, (lo, mean, hi) in a['fields'].items():
    low, other, high = b['fields'][key]
    weighted = (mean*a['volume_m3']+other*b['volume_m3'])/result['volume_m3']
    fields[key] = (min(lo, low), weighted, max(hi, high))
  ####
  return dict(result, fields=fields)
####


def _envelope(trace):
  """Radii at the ends of each half chord, including concentration steps."""
  if isinstance(trace, ConcentrationRegion):
    r = trace.radius_m
    a, b = trace.upstream_mid_radius_m, trace.downstream_mid_radius_m
  else:
    r = trace
    a = b = .5*(r[:-1]+r[1:])
  ####
  return np.stack((r[:-1], a, b, r[1:]), axis=1).reshape(-1, 2)
####


def _part_bounds(s, shell, ids, *, frame=None):
  """Use only occupied half chords. Keep the two traces of a radial jump distinct."""
  def samples(k, radii):
    left, right = k//2, (k+1)//2
    centers = .5*(s.center_m[left]+s.center_m[right])
    normals = .5*(s.tangent[left]+s.tangent[right])
    if frame is not None:
      centers, normals = centers@frame, normals@frame
    ####
    return np.column_stack((centers, radii, normals))
  ####

  lo, hi = _chord_bounds(samples(ids, shell[ids, 0]), samples(ids+1, shell[ids, 1]))
  return dict(bounds_min_m=lo, bounds_max_m=hi)
####


def projected_bounds(
  flow: PlumeFlow,
  direction: tuple[float, float, float],
  region: ConcentrationRegion | None = None,
) -> tuple[float, float]:
  """Enclose the gas along a unit direction through the nozzle center, in metres.

  Direction is normalized. For the distance into the oncoming air, supply
  the negative of the nozzle-frame wind. Project each tilted disk including
  its radius and the two traces of each concentration jump. Ignore empty
  portions beyond the end of the selected contour.
  """
  v = np.asarray(direction, dtype=float)
  if v.shape != (3,) or not np.isfinite(v).all() or not np.any(v):
    raise ValueError('Choose a finite, nonzero projection direction')
  ####
  s = flow.sections
  if region is not None and not np.array_equal(region.arc_m, s.arc_m):
    raise ValueError('Concentration and plume must share an arc grid')
  ####
  shell = _envelope(s.radius_m if region is None else region)
  ids = np.flatnonzero(np.any(shell > 0., axis=1))
  if not len(ids):
    raise ValueError('No occupied sections in the selected region')
  ####
  v = v/np.max(np.abs(v))
  v /= np.linalg.norm(v)
  side = np.cross(v, np.eye(3)[np.argmin(np.abs(v))])
  side /= np.linalg.norm(side)
  frame = np.column_stack((v, side, np.cross(v, side)))
  limits = _part_bounds(s, shell, ids, frame=frame)
  return limits['bounds_min_m'][0], limits['bounds_max_m'][0]
####


def turn_extents(flow: PlumeFlow) -> dict:
  """Separate the nozzle-axis reversal, the largest reach and final displacement."""
  s, case = flow.sections, flow.case
  if case.wind_mps[0] >= 0. or not case.crosswind_speed:
    raise ValueError('Require simultaneous transverse and opposing air')
  ####
  i = int(np.argmax(s.center_m[:, 0]))
  reached = s.tangent[-1, 0] <= 1.e-10
  if reached and abs(s.tangent[i, 0]) > 1.e-8:
    raise ValueError('The axial turn requires an explicit section')
  ####
  low, high = projected_bounds(flow, (1., 0., 0.))
  return {
    'turn_m': float(s.arc_m[i]) if reached else None, 'turn_reached': bool(reached),
    'turn_drift_m': float(np.linalg.norm(s.center_m[i, 1:])) if reached else None,
    'turn_diameter_m': 2.*float(s.radius_m[i]) if reached else None,
    'maximum_center_x_m': float(s.center_m[i, 0]), 'maximum_center_at_m': float(s.arc_m[i]),
    'minimum_edge_x_m': low, 'maximum_edge_x_m': high,
    'final_center_x_m': float(s.center_m[-1, 0]), 'final_drift_m': float(np.linalg.norm(s.center_m[-1, 1:])),
    'axial_reversal': bool(s.tangent[-1, 0] < -1.e-10), 'recirculation_resolved': False,
  }
####


def upwind_extents(flow: PlumeFlow, regions: tuple[ConcentrationRegion, ...]) -> dict:
  """Separate the furthest center from the edge of gas on the upstream side."""
  if flow.case.wind_mps[0] >= 0.:
    raise ValueError('Choose wind with an opposing component')
  ####
  wind = flow.case.wind_mps
  upstream = (-wind[0], -wind[1], -wind[2])
  unit = np.asarray(upstream)/flow.case.wind_speed
  s = flow.sections
  advance = s.center_m@unit
  i = int(np.argmax(advance))
  if flow.case.crosswind_speed:
    outer = projected_bounds(flow, upstream)[1]
    edges = [projected_bounds(flow, upstream, r)[1] for r in regions]
  else:
    outer = float(s.arc_m[-1])
    edges = [r.last_arc_m for r in regions]
  ####
  return {
    'upwind_direction': unit.tolist(), 'upwind_center_m': float(advance[i]),
    'upwind_center_at_arc_m': float(s.arc_m[i]), 'upwind_center_at_cut': i == len(advance)-1,
    'upwind_edge_m': outer, 'upwind_contours': [
      {'mass_fraction': r.mass_fraction, 'upwind_edge_m': x} for r, x in zip(regions, edges, strict=True)
    ],
  }
####


def _geometry(s, outer, inner=None):
  """Return the outer diameter and axial extent of the occupied half chords."""
  shell = _envelope(outer)
  widths = shell if inner is None else shell-_envelope(inner)
  ids = np.flatnonzero(np.any(widths > 0, axis=1))
  x = s.arc_m

  def at(k):
    return float(.5*(x[k//2]+x[(k+1)//2]))
  ####

  return dict(start_m=at(ids[0]), end_m=at(ids[-1]+1), maximum_diameter_m=float(2*shell[ids].max()),
              **_part_bounds(s, shell, ids))
####


def spatial_inventory(flow: PlumeFlow, regions: tuple[ConcentrationRegion, ...] | None = None, *, include_gas: bool = False) -> PlumeInventory:
  """Measure all gas, core, mixing layer, cells, concentration bands and thresholds.

  Only rows of the same partition can be added. Thresholds are nested.
  Complete cells cover the core only, with the shared disk counted once
  as a boundary of zero volume. A single retained disk has no inventory.
  Set include_gas to add stream and species masses and integrated energy.
  """
  if regions is None:
    regions = concentration_regions(flow)
  ####
  s, p, native = flow.sections, flow.profile, flow.core.sections
  x = s.arc_m
  weights = _volume_weights(flow)
  layer = p.outer_radius_m if p else s.radius_m[:, None]
  mixed_vol = _ring_volumes(np.column_stack((s.core_radius_m, layer)), weights)
  fields = {key: _layer_values(flow, key) for key, _ in _FIELDS}
  mixed = _properties(mixed_vol, fields)
  core_vol = np.empty((0, 0))
  core = None
  cells = []
  if native is not None:
    walls = radial_edges(flow)
    edges = np.column_stack((np.zeros(len(walls)), walls))
    core_vol = np.zeros_like(walls)
    start = 0
    # Split at the actual shock cell interfaces before assigning the
    # two portions of a shared station to their respective cells.
    complete = flow.core.cells[:flow.completed_cells]
    stops = [c.end_station for c in complete]
    if not stops or stops[-1] < len(walls)-1:
      stops.append(len(walls)-1)
    ####
    for i, end in enumerate(stops):
      span = slice(start, end+1)
      v = _ring_volumes(edges[span], weights[:, :, start:end])
      core_vol[span] += v
      segment = _core_properties(native, v, span)
      core = _union(core, segment)
      if segment and complete:
        # Do not count a truncated terminal interval as a completed cycle.
        tag = dict(part='cell', cell=complete[i].index) if i < len(complete) else dict(part='remainder')
        trace = np.column_stack((s.center_m[span], s.core_radius_m[span], s.tangent[span]))
        lo, hi = _chord_bounds(trace[:-1], trace[1:], trace)
        cells.append(dict(**tag, start_m=float(x[start]), end_m=float(x[end]), bounds_min_m=lo, bounds_max_m=hi,
                          maximum_diameter_m=float(2*s.core_radius_m[span].max()), **segment))
      ####
      start = end
    ####
  ####
  core_vol.flags.writeable = mixed_vol.flags.writeable = False
  total = _union(core, mixed)
  if total is None:
    return PlumeInventory(core_vol, mixed_vol, ())
  ####
  size = dimensions(s)
  if not isclose(total['volume_m3'], size.volume_m3, rel_tol=1.e-8):
    raise ValueError('Spatial owner volumes do not close over the full sweep')
  ####
  rows: list[dict] = [dict(part='retained', start_m=0., end_m=float(x[-1]), maximum_diameter_m=size.maximum_diameter_m,
                           bounds_min_m=size.bounds_min_m, bounds_max_m=size.bounds_max_m, **total)]
  if core:
    rows.append(dict(part='core', **_geometry(s, s.core_radius_m), **core))
  ####
  if mixed:
    rows.append(dict(part='layer', **_geometry(s, s.radius_m, s.core_radius_m), **mixed))
  ####
  cuts = {r.mass_fraction: r for r in regions}
  levels = sorted(cuts)
  # Use the same equality convention as concentration_regions.
  bins = np.searchsorted(np.asarray(levels)-32*np.spacing(levels), fields['exhaust_fraction'], side='right')
  cumulative = None
  for i in reversed(range(len(levels)+1)):
    upper = levels[i] if i < len(levels) else None
    lower = levels[i-1] if i else 0.
    part = _properties(mixed_vol, fields, bins == i)
    if upper is None:
      part = _union(core, part)
    ####
    outer = cuts[lower] if i else s.radius_m
    if part:
      rows.append(dict(part='band', minimum=lower, below=upper,
                       **_geometry(s, outer, cuts[upper] if upper is not None else None), **part))
    ####
    cumulative = _union(cumulative, part)
    if i and cumulative:
      if not isclose(cumulative['volume_m3'], cuts[lower].volume_m3, rel_tol=1.e-8):
        raise ValueError('Gas inventory disagrees with the concentration geometry')
      ####
      rows.append(dict(part='minimum', minimum=lower, **_geometry(s, outer), **cumulative))
    ####
  ####
  rows.extend(cells)
  for row in rows:
    tip = [float(np.interp(row['end_m'], x, component)) for component in s.center_m.T]
    row['end_center_m'] = tuple(tip)
    row['end_drift_m'] = float(np.hypot(tip[1], tip[2]))
    if include_gas:
      row['gas'] = region_gas(flow.case, row)
    ####
  ####
  return PlumeInventory(core_vol, mixed_vol, tuple(rows))
####


def inventory_to_stations(flow: PlumeFlow, stations: tuple[int, ...]) -> dict[int, dict]:
  """Cumulative gas to specified station planes, integrated once per interval.

  Successive regions extend a common prefix. Splitting the quadrature
  on either side of an event plane avoids charging any of the *next*
  half chord to the gas already present at that plane.
  """
  s, native = flow.sections, flow.core.sections
  if not stations or any(isinstance(k, bool) or not isinstance(k, (int, np.integer))
                         or k <= 0 or k >= len(s.arc_m) for k in stations):
    raise ValueError('Choose occupied station intervals within the retained plume')
  ####
  layers = flow.profile.outer_radius_m if flow.profile else s.radius_m[:, None]
  edges = np.column_stack((s.core_radius_m, layers))
  fields = {key: _layer_values(flow, key) for key, _ in _FIELDS}
  core = radial_edges(flow)
  core_edges = np.column_stack((np.zeros(len(core)), core))
  weights = _volume_weights(flow)
  start = 0
  total = None
  result = {}
  for end in sorted(set(stations)):
    span = slice(start, end+1)
    v = _ring_volumes(edges[span], weights[:, :, start:end])
    segment = _properties(v, {key: values[span] for key, values in fields.items()})
    if native is not None and start+1 < len(core):
      last = min(end+1, len(core))
      window = slice(start, last)
      v = _ring_volumes(core_edges[window], weights[:, :, start:last-1])
      core_segment = _core_properties(native, v, window)
      segment = _union(segment, core_segment)
    ####
    total = _union(total, segment)
    if total is None or not total['volume_m3'] > 0.:
      raise ValueError('No gas volume upstream of this section')
    ####
    result[end] = total
    start = end
  ####
  return result
####


__all__ = ('PlumeInventory', 'inventory_to_stations', 'spatial_inventory')
