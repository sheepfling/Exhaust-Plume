"""Watertight, independently selectable GLB solids for a local gas query.

Every exposed meridional edge sweeps a wall or cap. The shared part
of adjacent end faces never appears in the mesh. Positions are sampled
on the actual half planes, colors on the occupied side of each surface.
"""

from __future__ import annotations

from base64 import b64encode
from collections import defaultdict
from math import atan2, degrees, pi
from pathlib import Path

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.products._full_mesh import CHANNELS, _binary_parts, _colors, wind_metadata
from exhaust_plume.products._gas_components import _fields, _planes, boundaries
from exhaust_plume.products._plume_parts import _join, _measure
from exhaust_plume.products.full_regions import PlumeFlow, radial_edges, section_frame


def _links(edges):
  """Pair edge ends to starts, preserving separate fans at a point of contact."""
  outgoing = defaultdict(list)
  for i, (_, h, r, _, _) in enumerate(edges):
    outgoing[h, r].append(i)
  ####
  other = []
  for _, h, r, k, s in edges:
    choices = outgoing[k, s]
    if not choices:
      raise ValueError('Open gas contour')
    ####
    if len(choices) > 1:
      # Walk around the occupied sector, counterclockwise from the
      # reverse incoming edge. A touching loop keeps its own vertex.
      start = atan2(r-s, h-k)
      partner = min(choices, key=lambda j: (atan2(edges[j][4]-s, edges[j][3]-k)-start)%(2*pi))
      choices.remove(partner)
    else:
      partner = choices.pop()
    ####
    other.append(partner)
  ####
  return np.asarray(other)
####


def _sample_columns(flow, rows, keys):
  """Return one-sided inner and outer values, including a vanishing ring."""
  runs = np.asarray(rows)
  values = np.zeros((len(rows), 2, len(keys)))
  s = flow.sections
  for phase in (0, 1):
    use = runs[:, 1] == phase
    if not np.any(use):
      continue
    ####
    if phase:
      radii = flow.profile.outer_radius_m if flow.profile else s.radius_m[:, None]
      widths = np.diff(radii, prepend=s.core_radius_m[:, None], axis=1)
    else:
      widths = np.diff(radial_edges(flow), prepend=0., axis=1)
    ####
    fields = _fields(flow, phase, len(widths))
    h, _, first, past = runs[use, :4].astype(int).T
    i, j = (h+1)//2, h//2+1-h%2
    for side, r in enumerate((first, past-1)):
      station = np.where(widths[i, r] > 0., i, j)
      if not np.all(widths[station, r] > 0.):
        raise ValueError('Boundary ring has no occupied state')
      ####
      for index, key in enumerate(keys):
        field = np.broadcast_to(fields[key], widths.shape)
        values[use, side, index] = field[station, r]
      ####
    ####
  ####
  return values
####


def _samples(flow, rows, key):
  return _sample_columns(flow, rows, (key,))[:, :, 0]
####


def _display_stations(groups, samples, planes, axes, diameter, limits):
  """Coarsen only smooth parts of the walls, jointly across every pocket.

  Keep every cap, tip and change in connectivity. All walls use the
  same subset of planes so an inner wall cannot overtake an outer one.
  Check the center, both radial directions and the boundary state along
  every resulting chord. Volumes are checked again on encoded triangles.
  """
  edges = [e for group in groups.values() for e in group]
  next_edge = np.empty(len(edges), dtype=int)
  first = 0
  for group in groups.values():
    next_edge[first:first+len(group)] = first+_links(group)
    first += len(group)
  ####
  run, h, r, k, s = np.asarray(edges).T
  h, k = h.astype(int), k.astype(int)
  pin = np.zeros(len(planes), dtype=bool)
  direction = np.sign(k-h)
  turn = (direction == 0) | (direction != direction[next_edge])
  pin[k[turn]] = True
  tip = (r > 0.) != (s > 0.)
  pin[h[tip]], pin[k[tip]] = True, True
  # Distinct contours that touch at a single circle keep that plane.
  order = np.lexsort((r, h))
  radial = np.where(np.diff(h[order]) == 0, np.diff(r[order]), np.inf)
  pin[h[order[:-1][radial == 0.]]] = True
  pin[::64] = True
  gap = np.full(len(edges), diameter)
  gap[order] = np.minimum(np.r_[np.inf, radial], np.r_[radial, np.inf])
  space = np.minimum(np.where(r > 0., r, diameter), np.minimum(diameter, gap))
  tol = np.maximum(5.e-4*space, 1.e-14*diameter)
  values = samples[run.astype(int), ((k > h) | ((k == h) & (r > s))).astype(int)]
  scale = np.maximum((limits[1]-limits[0])*.01, np.finfo(float).tiny)
  data = np.column_stack((planes[h, 1:4], axes[h]*r[:, None], r, values))
  x = planes[h, 0]
  keep = pin.copy()
  for begin in np.flatnonzero(pin[h] & ~pin[k]):
    chain = [begin]
    while True:
      end = next_edge[chain[-1]]
      chain.append(end)
      if pin[h[end]]:
        break
      ####
    ####
    chain = np.array(chain)
    pending = [(0, len(chain)-1)]
    while pending:
      a, b = pending.pop()
      if b-a <= 1:
        continue
      ####
      left, right = chain[a], chain[b]
      inside = chain[a+1:b]
      # Axis segments contribute no triangles or colors.
      if r[left] == r[right] == 0.:
        continue
      ####
      t = (x[inside]-x[left])/(x[right]-x[left])
      error = np.abs(data[inside]-data[left]-t[:, None]*(data[right]-data[left]))
      color = error[:, 7:]/scale
      score = np.maximum(error[:, :7].sum(axis=1)/tol[inside], color.max(axis=1))
      j = int(np.argmax(score))
      if score[j] > 1.:
        pivot = a+1+j
        keep[h[chain[pivot]]] = True
        pending.extend(((a, pivot), (pivot, b)))
      ####
    ####
  ####
  return keep
####


def _coarsen(edges, keep):
  """Skip unneeded planes without changing the orientation or the endcaps."""
  links = _links(edges)
  result = []
  for i, (owner, h, r, k, s) in enumerate(edges):
    if not keep[h]:
      continue
    ####
    while not keep[k]:
      i = links[i]
      k, s = edges[i][3:]
    ####
    result.append((owner, h, r, k, s))
  ####
  return result
####


def _solid(edges, samples, planes, axes, binormal, segments):
  targets = _links(edges)
  run, h, r, k, s = np.asarray(edges).T
  h = h.astype(int)
  outer = (k > h) | ((k == h) & (r > s))
  values = samples[run.astype(int), outer.astype(int)]
  # Rotate one directed segment per edge. Collapsed circles use a
  # single index. Axis-to-axis edges have no physical surface area.
  angle = np.arange(segments)*(2*pi/segments)
  c, t = np.cos(angle)[:, None], np.sin(angle)[:, None]
  positions = planes[h, 1:4][:, None]+r[:, None, None]*(axes[h, None]*c+binormal*t)
  rings = np.arange(len(edges)*segments).reshape(-1, segments)
  rings[r == 0.] = rings[r == 0., :1]
  rings = np.column_stack((rings, rings[:, 0]))
  tri = _join(rings, rings[targets])
  a, b, d = tri.T
  tri = tri[(a != b) & (b != d) & (a != d)]
  used = np.zeros(len(edges)*segments, dtype=bool)
  used[tri.ravel()] = True
  indices = np.flatnonzero(used)
  remap = np.cumsum(used)-1
  return positions.reshape(-1, 3)[indices], values[indices//segments], remap[tri]
####


def _surfaces(flow, report):
  """Match exposed sides and the local frame once for all display channels."""
  if report['input_sha256'] != canonical_digest(flow.case):
    raise ValueError('The selected gas belongs to another input')
  ####
  if not report.get('geometry') or not report.get('components'):
    raise ValueError('The selection needs occupied annuli for a 3D surface')
  ####
  geom = report['geometry']
  rows = geom['annuli']
  owners, sides = boundaries(rows)
  groups = defaultdict(list)
  for edge in sides:
    groups[owners[edge[0]]].append(edge)
  ####
  parts = report['components']
  if owners != geom['component_by_annulus'] or sorted(groups) != [part['component'] for part in parts]:
    raise ValueError('Changed component ownership')
  ####
  planes = _planes(flow)
  _, binormal = section_frame(flow.sections, flow.case.wind_mps)
  axes = np.cross(binormal, planes[:, 4:])
  axes /= np.linalg.norm(axes, axis=1)[:, None]
  return rows, groups, planes, axes, binormal
####


def _descriptor(flow, report, key, limits, segments):
  info = {k: report[k] for k in ('case_id', 'route', 'stop', 'conditions', 'rule', 'reaches_retained_edge')}
  info.update(wind_metadata(flow))
  info.update(source_digest_sha256=report['input_sha256'], units='m', frame_id=flow.case.frame_id,
              model='full-plume-v1', applicability='exploratory', production_claim_allowed=False,
              channel=key, range=limits, sampled_preview=True, ring_segments=segments, part='selection')
  return info
####


def _scene(flow, report, info):
  return {
    **info, 'region_count': len(report['components']), 'selection': report['summary'], 'wind_mps': flow.case.wind_mps,
    'ambient_pressure_Pa': flow.case.ambient_pressure_Pa, 'ambient_temperature_K': flow.case.ambient_temperature_K,
    'exit_diameter_m': flow.core.source.diameter_m, 'area_ratio': flow.case.geometry.area_ratio, 'nozzle': flow.case.family,
    'lip_angle_deg': degrees(flow.case.contour.exit_lip_tangent_angle_rad) if flow.case.contour else 0.,
    'reservoir_temperature_K': flow.case.total_temperature_K, 'gamma': flow.case.gas.gamma,
    'wind_coupled': bool(flow.case.wind_speed and flow.core.route != 'free'), 'conditional_bend': flow.bend is not None,
    'completed_cells': flow.completed_cells, 'shock_end_m': flow.shock_end_m, 'plume_end_m': flow.end_m,
  }
####


def selection_glb(flow: PlumeFlow, report: dict, *, channel: str = 'temperature', segments: int = 40,
                  compact: bool = True) -> bytes:
  """Revolve all connected gas components with one shared color scale in SI units."""
  if channel not in CHANNELS or not 8 <= segments <= 512:
    raise ValueError('Choose a supported scalar and 8 to 512 ring segments')
  ####
  rows, groups, planes, axes, binormal = _surfaces(flow, report)
  parts = report['components']
  key = CHANNELS[channel]
  limits = report['summary']['fields'][key][::2]
  samples = _samples(flow, rows, key)
  info = _descriptor(flow, report, key, limits, segments)

  keep = _display_stations(groups, samples, planes, axes, flow.core.source.diameter_m, limits) if compact else None
  angle = 2*pi/segments
  polygon = np.sin(angle)/angle

  def pieces():
    for part in parts:
      idx = part['component']
      edges = _coarsen(groups[idx], keep) if keep is not None else groups[idx]
      reduced = len(edges) < len(groups[idx])
      expected = polygon*part['volume_m3']
      pos, scalar, tri = _solid(edges, samples, planes, axes, binormal, segments)
      volume = _measure(pos, tri)
      if reduced and abs(volume/expected-1.) > .001:
        pos, scalar, tri = _solid(groups[idx], samples, planes, axes, binormal, segments)
        volume = _measure(pos, tri)
        reduced = False
      ####
      colors = _colors(scalar, key, limits, flow.case.ambient_pressure_Pa)
      name = f'Gas pocket {idx:02d}'
      # A cut through the final pocket does not truncate earlier, disconnected volumes.
      reaches = part['end_m'] == report['retained_to_m']
      yield name, pos, colors, tri, {**info, **part, 'reaches_retained_edge': reaches,
                                     'mesh_volume_m3': volume, 'simplified_surface': reduced}
    ####
  ####

  return _binary_parts(pieces(), scene=_scene(flow, report, info))
####


def selection_preview(path: Path) -> str:
  """Inspect and download the exact selected solids without an external viewer."""
  marker = '/* REGION_SOLIDS */'
  template = Path(__file__).with_name('plume_parts.html').read_text(encoding='utf-8')
  if template.count(marker) != 1:
    raise ValueError('Expected a single region solids marker')
  ####
  if path.name == 'visual_still_selection.glb':
    template = template.replace("'visual_full_selection'", "'visual_still_selection'")
  ####
  return template.replace(marker, '["'+b64encode(path.read_bytes()).decode('ascii')+'"]')
####
