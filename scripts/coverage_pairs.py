"""An offline comparison for one supply temperature and gas, or all nine.

Select the same two wind inputs for every nozzle and atmosphere. Carry
the final pressure decisions, regional inventory and actual normal
sections from the gas viewer without a new fit or a second rounding.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from itertools import product
from math import isclose, isfinite, pi, sqrt
from pathlib import Path

from scipy.constants import g

from exhaust_plume.util.physical_constants import R_GAS_CONSTANT
from scripts import coverage_gas as gas
from scripts.coverage_density import BOUNDS
from scripts.coverage_expansion import RATIOS
from scripts.coverage_fine_pressure import DECAY
from scripts.coverage_matrix import COVERAGE
from scripts.coverage_resolution import LEVELS, METRICS
from scripts.coverage_sections import SURFACES, with_section_geometry
from scripts.export_plume_regions import _check_total, _records, _staged

TEMPLATE = Path(__file__).with_suffix('.html')
OUTPUT = COVERAGE/'pairs.html'
SOURCE = COVERAGE/'gas.html'
KEYS = ('case_id', 'input_digest_sha256', 'nozzle', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m',
        'crosswind_mps', 'ambient_Pa', 'ambient_K', 'exit_mach', 'exit_speed_mps', 'exit_pressure_Pa',
        'exit_temperature_K', 'exit_mass_flow_kgps', 'discharge', 'route', 'train_status', 'complete_cells',
        'shock_end_m', 'decay_minimum_cells', 'decay_maximum_cells', 'decay_earliest_m', 'decay_latest_m',
        'uniform_atmosphere_caution', 'low_temperature_caution', 'ambient_knudsen', 'maximum_core_knudsen')
LEVEL_KEYS = tuple(str(x) if x else 'all' for x in LEVELS)
COLUMNS = (*METRICS, 'total_enthalpy_J', 'internal_plus_kinetic_energy_J', *BOUNDS)
TIP = ('terminal_temperature_K', 'terminal_pressure_Pa', 'terminal_mach', 'terminal_speed_mps', 'terminal_density_kgpm3')


def _windows(meta, item):
  for target, (row, sections, digest) in zip(RATIOS, item['windows'], strict=True):
    point = dict(zip(meta['density'], row, strict=True))
    fields = [point['retained_length_m'], point['max_diameter_m'], *(point[k] for k in COLUMNS[2:])]
    if (point['requested_density_ratio'] != target or point['actual_density_ratio'] < target-1.e-7
        or point['stop'] not in ('density-window', 'ambient-pressure', 'jet-knudsen-limit')
        or not all(map(isfinite, fields)) or min(fields[:3]) <= 0.):
      raise ValueError('Invalid retained launch')
    ####
    yield dict(status=point['stop'], target=target, density=point['actual_density_ratio'], digest=digest,
               maximum_core_knudsen=point['maximum_core_knudsen'],
               cold=point['min_temperature_K'] < 100., sections=sections, fields=fields, tip={k: point[k] for k in TIP})
  ####
####


def _measurement(reading):
  values, _, enthalpy, energy, bounds = reading[:5]
  measures = [*values[:len(METRICS)], enthalpy, energy, *bounds]
  if len(measures) != len(COLUMNS) or not all(map(isfinite, measures)) or min(measures[:3]) <= 0.:
    raise ValueError('Invalid regional inventory')
  ####
  return measures
####


def _profile(name, meta, data, item):
  result = dict(guide_id=name, **{k: data[k] for k in KEYS})
  route = data['route']
  source = meta['bases'][item['anchor']]
  geometry = source['geometry']
  area = geometry.get('exit_area_m2') or geometry['throat']['area_m2']
  diameter = 2.*sqrt(area/pi)
  if (data['reservoir_Pa'] != 2026500. or data['throat_m2'] != .01 or geometry['throat']['area_m2'] != .01
      or not isclose(data['exit_diameter_m'], diameter, rel_tol=1.e-7)
      or source['extent']['max_arc_length_m'] is not None or source['march']['max_axial_distance_m'] is not None
      or data['extent_status'] == 'jet-knudsen-limit'):
    raise ValueError('Changed source conditions at '+name)
  ####
  result.update(frame_id=source['frame_id'], extent_status=data['extent_status'],
                reference_diameter_m=diameter, knudsen_limit=source['knudsen_limit'],
                scale_height_m=R_GAS_CONSTANT*data['ambient_K']/(g*source['ambient_gas']['molar_mass_kg_per_mol'])
                if data['ambient_Pa'] else None)
  if route == 'free':
    if not data['crosswind_mps']:
      result['windows'] = list(_windows(meta, item))
    ####
    return result
  ####
  if route == 'rejected':
    if item['readings'] or item['cells']:
      raise ValueError('Withheld turn has a displayed field at '+name)
    ####
    return result
  ####
  if data['status'] != 'modeled' or route not in ('train', 'bulk', 'subsonic', 'matched'):
    raise ValueError('Unknown flow at '+name)
  ####
  metrics, cuts = [], []
  for key in LEVEL_KEYS:
    span = item['readings'][key][1]
    slot, first, last = span
    if not 0 <= first < last < item['sections'][0] or SURFACES[slot] != key:
      raise ValueError('Invalid section or property at '+name)
    ####
    metrics.append(_measurement(item['readings'][key]))
    cuts.append(span)
  ####
  caps, cycles = [], []
  if route == 'train':
    trials = item['trials']
    counts = [t[3] for t in trials]
    distances = [t[4] for t in trials]
    if (len(trials) != 9 or any(t[2] != DECAY for t in trials) or len(item['cells']) != data['complete_cells']
        or data['complete_cells'] != counts[1] or data['shock_end_m'] != distances[1]
        or (min(counts), max(counts)) != (data['decay_minimum_cells'], data['decay_maximum_cells'])
        or (min(distances), max(distances)) != (data['decay_earliest_m'], data['decay_latest_m'])):
      raise ValueError('Incomplete evidence for pressure decay at '+name)
    ####
    last, path = 0, 0.
    for start, region, transfer in item['cells']:
      slot, first, stop = region[1]
      state = _measurement(region)
      peak, weak = transfer[:2]
      if (slot or first != last or not last < stop <= cuts[0][2] or start != path or state[0] <= start
          or not isfinite(peak) or peak < 0. or weak not in (0, 1, 2)):
        raise ValueError('Non-contiguous pressure cells at '+name)
      ####
      caps.append(stop)
      cycles.append([start, state, peak, weak])
      last, path = stop, state[0]
    ####
    if path != data['shock_end_m'] or [r[3] for r in cycles[-2:]] != [1, 2]:
      raise ValueError('Last two cycles fail the pressure limit at '+name)
    ####
  elif item['cells'] or (data['complete_cells'], data['shock_end_m']) != ((None, None) if route == 'bulk' else (0, 0.)):
    raise ValueError('Unexpected cell count at '+name)
  ####
  # Each concentration shell uses the same outer and inner disks as
  # the nested 2D profiles. Keep the original integrals for the shell,
  # including its extrema and actual start, even when a tip reopens.
  shells = item['portions']
  parts = {k: [q[5], _measurement(q)] for k, q in shells.items()}
  if set(parts) != {'layer', *map(str, LEVELS)} or any(a < 0. or a >= v[0] for a, v in parts.values()):
    raise ValueError('Incomplete regional partition at '+name)
  ####

  def inventory(values):
    return dict(zip(COLUMNS, values, strict=True))
  ####

  for minimum, values in zip(LEVELS, metrics, strict=True):
    _check_total(inventory(values), [inventory(parts[str(e)][1]) for e in LEVELS if e >= minimum])
  ####
  core = item['readings'].get('core')
  if core:
    span = core[1]
    if span[:2] != [0, 0] or not 0 < span[2] <= cuts[0][2] or (caps and caps[-1] != span[2]):
      raise ValueError('Invalid core extent at '+name)
    ####
    result.update(core=_measurement(core), core_span=span)
  ####
  if cycles:
    _check_total(inventory(result['core']), [inventory(q) for _, q, _, _ in cycles])
  ####
  outer = [inventory(parts['layer'][1])]
  if core:
    outer.append(inventory(result['core']))
  ####
  _check_total(inventory(metrics[0]), outer)
  return dict(result, sections=item['sections'], fields=metrics, spans=cuts, caps=caps, cycles=cycles,
              parts=parts, rim_error_over_width=item['rimError'], cell_error_bound=item['balance'])
####


def study(records, gamma, temperature):
  designs, pairs = {}, {}
  for name, meta, data, item in records:
    if data['gamma'] != gamma or data['reservoir_K'] != temperature:
      continue
    ####
    key, condition, speed = item['design'], item['condition'], data['crosswind_mps']
    signature = tuple(data[k] for k in ('nozzle', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m'))
    pair = pairs.setdefault(key+'/'+condition, {})
    if (designs.setdefault(key, signature) != signature or speed not in (0., 50.)
        or int(speed) in pair):
      raise ValueError('Repeated or incompatible profile at '+name)
    ####
    pair[int(speed)] = _profile(name, meta, data, item)
  ####
  conditions = {k.split('/')[1] for k in pairs}
  if len(designs) != 21 or len(conditions) != 21 or len(pairs) != 441 or 'vacuum' not in conditions:
    raise ValueError('Incomplete nozzle and atmospheric coverage')
  ####
  for key, pair in pairs.items():
    if key.endswith('/vacuum'):
      if set(pair) != {0} or pair[0]['route'] != 'free':
        raise ValueError('Expected an open launch in vacuum')
      ####
      continue
    ####
    shared = ('ambient_Pa', 'ambient_K', 'exit_mach', 'exit_temperature_K', 'exit_pressure_Pa', 'exit_mass_flow_kgps')
    if (set(pair) != {0, 50} or any(pair[0][k] != pair[50][k] for k in shared)
        or (pair[0]['route'] == 'free') != (pair[50]['route'] == 'free')):
      raise ValueError('Incorrect wind pairing at '+key)
    ####
    if pair[50]['route'] == 'train' and (pair[0]['route'] != 'train' or
        [a[2:] for a in pair[0]['cycles']] != [a[2:] for a in pair[50]['cycles']]):
      raise ValueError('Wind changed the peak departures at '+key)
    ####
  ####
  return dict(gamma=gamma, temperature=temperature, levels=LEVELS, ratios=RATIOS, tip=TIP, columns=COLUMNS, designs=designs, pairs=pairs)
####


def _payload(data):
  return json.dumps(data, sort_keys=True, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
####


def render(data, others=()):
  template = with_section_geometry(TEMPLATE.read_text(encoding='utf-8'))
  marker = '/* PAIRED_PLUMES */'
  extra = '<!-- SUPPLY_CASES -->'
  if template.count(marker) != 1 or template.count(extra) != 1:
    raise ValueError('Expected one paired plume marker')
  ####
  # Each script is inert. Parse only the selected gas and temperature,
  # keeping the default comparison usable without fetch or a server.
  seen = {(data['gamma'], data['temperature'])}
  pages = []
  for choice in others:
    key = (choice['gamma'], choice['temperature'])
    if (key in seen or choice['designs'] != data['designs'] or choice['pairs'].keys() != data['pairs'].keys()
        or any(choice[k] != data[k] for k in ('levels', 'ratios', 'tip', 'columns'))):
      raise ValueError('Incompatible supply comparison')
    ####
    seen.add(key)
    for case, pair in choice['pairs'].items():
      if any(pair[0][k] != data['pairs'][case][0][k] for k in ('ambient_Pa', 'ambient_K')):
        raise ValueError('Changing the supply changed the surrounding air at '+case)
      ####
    ####
    tag = f'<script type="application/json" data-supply="{key[0]:g}-{key[1]:g}">'
    pages.append(tag+_payload(choice)+'</script>')
  ####
  if pages and seen != set(product(gas.GAMMAS, gas.TEMPERATURES)):
    raise ValueError('Incomplete gas and temperature comparison')
  ####
  inspector = Path(__file__).resolve().parents[1]/'src/exhaust_plume/products/plume_parts.html'
  view = '/* REGION_VIEWER */'
  if template.count(view) != 1:
    raise ValueError('Expected one region viewer marker')
  ####
  template = template.replace(view, _payload(inspector.read_text(encoding='utf-8')))
  return template.replace(marker, _payload(data)).replace(extra, '\n'.join(pages))
####


def comparison(gamma, temperature, *, all_gases=False):
  if not all_gases:
    return render(study(_records(SOURCE), gamma, temperature))
  ####
  groups = defaultdict(list)
  for record in _records(SOURCE):
    data = record[2]
    groups[data['gamma'], data['reservoir_K']].append(record)
  ####
  first = study(groups.pop((gamma, temperature)), gamma, temperature)
  return render(first, (study(groups.pop(key), *key) for key in sorted(groups)))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  parser.add_argument('--all-gases', action='store_true', help='include selectors for all nine supply settings')
  parser.add_argument('--gamma', type=float, default=1.4, choices=gas.GAMMAS)
  parser.add_argument('--temperature', type=float, default=800., choices=gas.TEMPERATURES)
  parser.add_argument('--output', type=Path, default=OUTPUT)
  args = parser.parse_args()
  dest = args.output.resolve()
  if (dest.suffix != '.html' or dest in (SOURCE.resolve(), TEMPLATE.resolve())
      or (dest == OUTPUT.resolve() and (args.all_gases or (args.gamma, args.temperature) != (1.4, 800.)))):
    parser.error('Use a separate HTML file for additional gases or a different default.')
  ####
  page = comparison(args.gamma, args.temperature, all_gases=args.all_gases)
  if args.check:
    if dest.read_text(encoding='utf-8') != page:
      raise ValueError('Outdated wind comparison')
    ####
  else:
    with _staged(dest) as tmp:
      tmp.write_text(page, encoding='utf-8')
    ####
  ####
  scale = 9 if args.all_gases else 1
  print(f'Compared {420*scale:,} wind pairs and {21*scale} vacuum launches in {dest.name}.')
####


if __name__ == '__main__':
  main()
####
