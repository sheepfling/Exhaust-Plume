"""Spatial support and inventories of gas selected by local state.

The shortest native unit is a half interval between two stations. Each
half uses the nearest occupied state. Its annular walls are continuous,
including where a ring begins or ends. A selected interval may have many
disconnected annuli and there may be gaps between selected intervals.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from math import isfinite

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.products._gas_components import _fields, _measure, _planes, components
from exhaust_plume.products.full_regions import PlumeFlow, _FIELDS, radial_edges
from exhaust_plume.products.plume_concentration import _volume_weights
from exhaust_plume.products.plume_inventory import PlumeInventory, _properties, _union, spatial_inventory

OPERATORS = {'gt': np.greater, 'ge': np.greater_equal, 'lt': np.less, 'le': np.less_equal}
QUANTITIES = tuple(name for name, _ in _FIELDS) + ('temperature_excess_K', 'pressure_ratio', 'pressure_departure')


@dataclass(frozen=True)
class GasLimit:
  """Compare a local quantity with an SI value. Fractions and ratios are dimensionless."""

  field: str
  operator: str
  value: float

  def __post_init__(self):
    if self.field not in QUANTITIES:
      raise ValueError('Choose a gas quantity from '+', '.join(QUANTITIES))
    ####
    if self.operator not in OPERATORS:
      raise ValueError('Choose gt, ge, lt or le for each gas comparison')
    ####
    if not isfinite(self.value):
      raise ValueError('Gas thresholds must be finite')
    ####
  ####

  def compare(self, columns, ambient_Pa: float, ambient_K: float):
    if self.field in ('pressure_ratio', 'pressure_departure'):
      if ambient_Pa <= 0.:
        raise ValueError('Relative pressure needs positive ambient pressure')
      ####
      values = columns['pressure_Pa']/ambient_Pa
      if self.field == 'pressure_departure':
        values = np.abs(values-1.)
      ####
    elif self.field == 'temperature_excess_K':
      if ambient_Pa <= 0.:
        raise ValueError('Temperature excess needs an ambient gas')
      ####
      values = columns['temperature_K']-ambient_K
    else:
      values = columns[self.field]
    ####
    return OPERATORS[self.operator](values, self.value)
  ####
####


def _runs(edges: np.ndarray, selected: np.ndarray, layer: int) -> np.ndarray:
  """Merge adjacent passing rings only within the same half chord and phase."""
  occupied = np.diff(edges, axis=1) > 0.
  left, right = occupied[:-1], occupied[1:]
  flags = np.empty((2*len(left), left.shape[1]), dtype=bool)
  # As in sample_sr and the volume quadrature, an opening or closing
  # shell uses its only occupied endpoint for both halves.
  flags[0::2] = np.where(left, selected[:-1], right & selected[1:])
  flags[1::2] = np.where(right, selected[1:], left & selected[:-1])
  changes = np.diff(flags, axis=1, prepend=False, append=False)
  half, ring = np.nonzero(changes)
  first = ring[::2]
  past = ring[1::2]
  half = half[::2]
  station = half//2
  side = half%2

  def radii(columns):
    a = edges[station, columns]
    b = edges[station+1, columns]
    mid = .5*(a+b)
    return np.where(side, mid, a), np.where(side, b, mid)
  ####

  return np.column_stack((half, np.full_like(first, layer), first, past, *radii(first), *radii(past)))
####


def select_gas(flow: PlumeFlow, conditions: Sequence[GasLimit], *, geometry: bool = True,
               inventory: PlumeInventory | None = None) -> dict:
  """Intersect local gas conditions across all retained stations.

  Bounds and volume refer to the sampled solution. end_m is the last
  occupied path coordinate, not a distance to recovery beyond this model.
  Adjacent passing rings share walls. A missing interval contributes zero
  length and volume. Geometry refers to native states in visual_full.npz.
  """
  inventory = inventory if inventory is not None else spatial_inventory(flow, ())
  report, runs = _selection(flow, conditions, inventory)
  if geometry:
    s = flow.sections
    # Half h spans stations h/2 to (h+1)/2. Interpolate center, radii
    # and raw normals linearly on each interval. Normalize before use.
    report['geometry'] = dict(
      stations_columns=['arc_m', 'x_m', 'y_m', 'z_m', 'nx', 'ny', 'nz'],
      stations=np.column_stack((s.arc_m, s.center_m, s.tangent)).tolist(),
      half_intervals='Each half h runs from station h/2 to (h+1)/2. Normalize normals after interpolation.',
      phases=['core', 'layer'],
      annuli_columns=['half', 'phase', 'first_ring', 'past_last_ring', 'inner_a_m', 'inner_b_m', 'outer_a_m', 'outer_b_m'],
      annuli=[[int(h), int(k), int(i), int(j), a, b, c, d] for h, k, i, j, a, b, c, d in runs.tolist()],
    )
    geom = report['geometry']
    geom['component_by_annulus'], report['components'] = components(flow, geom['annuli'], inventory, report['summary'])
  ####
  return report
####


def _selection(flow, conditions, inventory) -> tuple[dict, np.ndarray]:
  """Compute the inventory and contiguous radial runs before serialization."""
  if not conditions:
    raise ValueError('Specify at least one gas condition')
  ####
  case, s, native = flow.case, flow.sections, flow.core.sections
  inventory = inventory if inventory is not None else spatial_inventory(flow, ())
  weights = _volume_weights(flow)

  def band(outer, inner, amounts, fields, layer):
    selected = np.ones(amounts.shape, dtype=bool)
    for limit in conditions:
      selected &= limit.compare(fields, case.ambient_pressure_Pa, case.ambient_temperature_K)
    ####
    return (_runs(np.column_stack((inner, outer)), selected, layer),
            _properties(amounts, fields, selected))
  ####

  layer = flow.profile.outer_radius_m if flow.profile else s.radius_m[:, None]
  runs, totals = band(layer, s.core_radius_m, inventory.layer_volume_m3,
                      _fields(flow, 1, len(s.arc_m)), 1)
  if native is not None:
    outer = radial_edges(flow)
    walls, inner = band(outer, np.zeros(len(outer)), inventory.core_volume_m3, _fields(flow, 0, len(outer)), 0)
    runs = np.vstack((walls, runs))
    totals = _union(inner, totals)
  ####

  summary = _measure(flow, runs, weights, totals)
  report = dict(schema='plume-gas-selection-v1', case_id=case.case_id, input_sha256=canonical_digest(case),
                conditions=[asdict(v) for v in conditions], rule='all', production_claim_allowed=False,
                route=flow.core.route, stop=flow.stop, retained_to_m=float(s.arc_m[-1]),
                reaches_retained_edge=summary['end_m'] == s.arc_m[-1].item(),
                summary=summary)
  return report, runs
####


def _strips(rows):
  """Join shells only across a complete, shared, positive-width edge."""
  strips: list[list[int]] = []
  pending: dict[tuple, list[int]] = {}
  for index, (half, phase, _, _, a, b, c, d) in enumerate(rows):
    part = pending.pop((half, phase, a, c), None) if c > a else None
    if part is None:
      part = []
      strips.append(part)
    ####
    part.append(index)
    if d > b:
      pending[half+1, phase, b, d] = part
    ####
  ####
  return strips
####


def _outline(points, scale):
  """Drop collinear vertices within 0.025 screen pixels, preserving endpoints."""
  if len(points) <= 2:
    return points
  ####
  keep = np.zeros(len(points), dtype=bool)
  keep[0] = keep[-1] = True
  pending = [(0, len(points)-1)]
  limit = (.025/scale)**2
  while pending:
    i, j = pending.pop()
    if j-i < 2:
      continue
    ####
    q = points[i+1:j]-points[i]
    d = points[j]-points[i]
    size = float(d@d)
    if size:
      u = np.clip((q[:, 0]*d[0]+q[:, 1]*d[1])/size, 0., 1.)
      q -= u[:, None]*d
    ####
    distances = q[:, 0]**2+q[:, 1]**2
    k = int(np.argmax(distances))
    if distances[k] > limit:
      k += i+1
      keep[k] = True
      pending.extend(((i, k), (k, j)))
    ####
  ####
  return points[keep]
####


def _section_outline(flow, data):
  """Project the measured annuli to the wind plane in metres for display."""
  _, v, w = flow.case.wind_mps
  wind = float(np.hypot(v, w))
  planes = _planes(flow)
  half = data[:, 0].astype(int)
  projection = np.array(((1., 0., 0.), (0., v/wind, w/wind) if wind else (0., 1., 0.)))
  axes = planes[:, 1:4] @ projection.T
  t = planes[:, 4:] @ projection.T
  side = np.column_stack((-t[:, 1], t[:, 0]))/np.linalg.norm(t, axis=1)[:, None]
  tip = int(half.max())+1
  corners = []
  for sign in (-1., 1.):
    corners.append(np.stack([
      axes[q]+side[q]*(sign*data[:, column:column+1])
      for q, column in ((half, 4), (half+1, 5), (half+1, 7), (half, 6))
    ], axis=1))
  ####
  points = np.vstack((axes[:tip+1], *[f.reshape((-1, 2)) for f in corners]))
  lo, hi = points.min(axis=0), points.max(axis=0)
  scale = 1./max((hi[0]-lo[0])/1040., (hi[1]-lo[1])/255.)
  center = .5*(lo+hi)
  loops: tuple[list, list] = ([], [])
  for indices in _strips(data):
    phase = int(data[indices[0], 1])
    # Split at any missing half, cavity, or change of ring support.
    # Simplification applies only to the preview. The JSON retains
    # every original inlet, outlet and half-interval annulus.
    for block in corners:
      ends = block[indices]
      inner = np.vstack((ends[:, 0], ends[-1, 1]))
      outer = np.vstack((ends[:, 3], ends[-1, 2]))
      loop = np.vstack((_outline(inner, scale), _outline(outer, scale)[::-1]))
      loops[phase].append(loop)
    ####
  ####
  return scale, center, _outline(axes[:tip+1], scale), loops
####


def selection_svg(flow: PlumeFlow, report: dict) -> str:
  """Draw both sides of every selected annulus in the plane of the wind."""
  from html import escape
  from math import floor, log10
  from textwrap import wrap

  if report['input_sha256'] != canonical_digest(flow.case):
    raise ValueError('The selected gas belongs to another input')
  ####
  limits = report['conditions']
  symbols = {'lt': '<', 'le': '≤', 'gt': '>', 'ge': '≥'}
  titles = {
    'temperature_K': 'Static temperature (K)', 'pressure_Pa': 'Static pressure (Pa)', 'mach': 'Mach',
    'temperature_excess_K': 'Temperature above ambient (K)', 'exhaust_fraction': 'Exhaust mass fraction',
    'density_kgpm3': 'Density (kg/m³)', 'speed_mps': 'Speed (m/s)', 'pressure_ratio': 'Pressure / ambient',
    'pressure_departure': '|Pressure / ambient − 1|',
  }
  title = '   and   '.join(f"{titles[v['field']]} {symbols[v['operator']]} {v['value']:g}" for v in limits)
  lines = wrap(title, width=62)
  y = 102 + (len(lines)-1)*36
  metrics = report['summary']
  rows = report['geometry']['annuli']
  u, v, w = flow.case.wind_mps
  wind = float(np.hypot(v, w))
  source = f'{1000*flow.core.source.diameter_m:.3g} mm exit   ·   {flow.case.ambient_pressure_Pa:.4g} Pa ambient'
  source += f'   ·   {u:g} m/s along axis   ·   {wind:g} m/s crosswind'
  result = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="1180" height="{y+546}" viewBox="0 0 1180 {y+546}" role="img">',
    f'<title>{escape(title)} in the retained plume</title>',
    '<style>text{font-family:Arial,sans-serif;fill:#16394b;font-size:18px}.label{font-size:16px;fill:#49626e}'
    '.strong{font-size:29px;font-weight:700}.meta{font-size:16px;fill:#176c68;font-weight:700}</style>',
    '<rect width="100%" height="100%" fill="#f6f9f9"/>',
    '<text class="meta" x="36" y="35">LOCAL GAS CONDITIONS</text>',
    f'<text x="1140" y="35" text-anchor="end" class="label">{escape(source)}</text>',
    *(f'<text class="strong" x="36" y="{75+36*i}">{escape(line)}</text>' for i, line in enumerate(lines)),
    f'<g transform="translate(0 {y})">',
    '<rect x="32" y="0" width="1116" height="355" rx="10" fill="white" stroke="#cddbdc"/>',
  ]
  if rows:
    scale, center, axis, loops = _section_outline(flow, np.asarray(rows))

    def xy(p):
      a, b = (p-center)*scale
      return f'{590.+a:.4f},{157.-b:.4f}'
    ####

    guide = ' '.join(map(xy, axis))
    result.append(f'<polyline points="{guide}" fill="none" stroke="#8196a3" stroke-dasharray="4 5"/>')
    for layer, color in ((0, '#c55217'), (1, '#0d817b')):
      if loops[layer]:
        path = ''.join('M'+' '.join(map(xy, loop))+'Z' for loop in loops[layer])
        result.append(f'<path fill="{color}" d="{path}"/>')
      ####
    ####
    length = 10.**floor(log10(195./scale))
    length *= max(f for f in (1, 2, 5) if f*length*scale <= 195.00001)
    result.extend((
      f'<path d="M58 313v8h{scale*length:.3f}v-8" stroke="#153344" stroke-width="2" fill="none"/>',
      f'<text x="{72+scale*length:.3f}" y="328">{length:g} m</text>',
      '<rect x="412" y="314" width="15" height="15" fill="#c55217"/><text x="436" y="328">Core</text>',
      '<rect x="528" y="314" width="15" height="15" fill="#0d817b"/><text x="552" y="328">Mixing layer</text>',
      '<text class="label" x="1122" y="328" text-anchor="end">Nozzle points right'
      +(' · Crosswind points up' if wind else '')+'</text>',
    ))
    stats = (('Last path coordinate', f"{metrics['end_m']:.4g} m"),
             ('Occupied length', f"{metrics['occupied_path_m']:.4g} m"),
             ('Widest diameter', f"{metrics['maximum_diameter_m']:.4g} m"),
             ('Gas volume', f"{metrics['volume_m3']:.4g} m³"),
             ('Path intervals', str(len(metrics['intervals_m']))))
    for i, (key, value) in enumerate(stats):
      result.append(f'<text x="{40+225*i}" y="397" class="label">{key}</text>')
      result.append(f'<text x="{40+225*i}" y="437" class="strong">{value}</text>')
    ####
  else:
    result.append('<text text-anchor="middle" x="590" y="178">No retained gas volume meets every condition.</text>')
  ####
  note = ('The selection reaches the last retained section. Its continuation is unknown.'
          if report['reaches_retained_edge'] else 'Only the retained plume is included. Thin shells may be below display resolution.')
  result.extend((
    f'<text x="40" y="488">{note}</text>',
    f'<text x="40" y="518" class="label">Model estimate · {escape(report["route"])} · {escape(report["stop"])}'
    f' · retained to {report["retained_to_m"]:.5g} m along the path</text>',
    '</g></svg>\n',
  ))
  return '\n'.join(result)
####
