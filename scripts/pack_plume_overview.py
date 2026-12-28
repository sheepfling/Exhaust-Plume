"""Pack a portable sizing overview with signed air velocities from the published survey."""

from __future__ import annotations

import argparse
from itertools import product
import json
from math import isfinite
from pathlib import Path

from scripts import coverage_coflow as air, coverage_pairs as pairs

TEMPLATE = Path(__file__).with_suffix('.html')
LAUNCH = (
  'nozzle', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m', 'ambient_Pa', 'ambient_K',
  'exit_temperature_K', 'exit_pressure_Pa', 'exit_speed_mps', 'exit_mach', 'exit_mass_flow_kgps', 'discharge',
)
DETAIL = (
  'case_id', 'input_digest_sha256', 'route', 'low_temperature_caution', 'uniform_atmosphere_caution',
  'complete_cells', 'shock_end_m', 'decay_minimum_cells', 'decay_maximum_cells', 'decay_earliest_m',
  'decay_latest_m', 'sections', 'spans', 'fields', 'caps',
)
WIND = ((0, 0), (0, 50), (50, 0), (50, 50))


def _check_values(values):
  if (len(values) != len(pairs.COLUMNS) or not all(map(isfinite, values)) or min(values[:3]) <= 0.):
    raise ValueError('Incomplete regional measurements')
  ####
####


def _entry(group, original=None):
  """Keep exact regional data and the preview sections. Omit the solver arrays."""
  if 'window' in group:
    if original is not None:
      raise ValueError('An expansion cannot replace a mixing endpoint')
    ####
    launch = group['window']
    items = launch['windows']
    for item in items:
      _check_values(item['fields'])
    ####
    return dict(source={k: launch[k] for k in LAUNCH},
                windows=[{k: entry[k] for k in ('status', 'density', 'target', 'cold', 'fields', 'sections', 'digest')}
                         for entry in items])
  ####
  launch = group['fields'][0]
  common = {k: launch[k] for k in LAUNCH}
  # Reference and alternate studies round derived exit quantities separately.
  identity = ('nozzle', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m', 'ambient_Pa', 'ambient_K', 'discharge')
  if original is not None and (
    any(original['source'][k] != common[k] for k in identity) or 'windows' in original
    or group.get('model') not in ('mixed', 'extended', 'sonic', 'outer')
  ):
    raise ValueError('Mismatched inlet comparison')
  ####
  views = []
  for velocity, point in zip(WIND, group['fields'], strict=True):
    cycles = point['cycles']
    if (tuple(point['input']['wind_mps']) != (*velocity, 0.)
        or point['input']['total_temperature_K'] != 800. or point['input']['gas']['gamma'] != 1.4
        or point['input']['total_pressure_Pa'] != 2026500.
        or (point['coflow_mps'], point['crosswind_mps']) != velocity
        or {k: point[k] for k in LAUNCH} != common
        or point['route'] != launch['route'] or len(point['fields']) != len(pairs.LEVELS)
        or point['route'] not in ('bulk', 'train', 'matched', 'subsonic')):
      raise ValueError('Wrong operating point for sizing')
    ####
    train = point['route'] == 'train'
    unavailable = point['route'] == 'bulk'
    if (len(cycles) != len(point['caps']) or train != bool(cycles)
        or unavailable != (point['complete_cells'] is None) or unavailable != (point['shock_end_m'] is None)
        or (not train and not unavailable and point['shock_end_m'] != 0.)
        or len(cycles) != (point['complete_cells'] or 0) or (original is not None and not train)):
      raise ValueError('Missing pressure evidence')
    ####
    if train and (cycles[-1][1][0] != point['shock_end_m'] or [r[3] for r in cycles[-2:]] != [1, 2]
                  or not point['decay_minimum_cells'] <= len(cycles) <= point['decay_maximum_cells']):
      raise ValueError('Wrong endpoint for the last two pressure cycles')
    ####
    for values, span in zip(point['fields'], point['spans'], strict=True):
      _check_values(values)
      if not 0 <= span[1] < span[2] < point['sections'][0]:
        raise ValueError('Missing preview geometry')
      ####
    ####
    view = {k: point[k] for k in DETAIL}
    # The SVG needs the end of each cycle along the path, in addition to its disk index.
    view['cycle_ends_m'] = [r[1][0] for r in cycles]
    views.append(view)
  ####
  return dict(source=common, fields=views, model=group.get('model', 'standard'))
####


def load(source: Path):
  base = air.read_study(source)
  parts = source.read_text(encoding='utf-8').split('id="inlet-winds">')
  if len(parts) != 2:
    raise ValueError('Missing pressure alternatives')
  ####
  raw = json.loads(parts[1].split('</script>', 1)[0])
  if (raw['columns'] != list(pairs.COLUMNS) or raw['levels'] != list(pairs.LEVELS)
      or (raw['gamma'], raw['temperature']) != (1.4, 800.)):
    raise ValueError('Different comparison inputs')
  ####
  designs, ambient = (set(values) for values in zip(*(k.split('/') for k in base), strict=True))
  if (len(designs), len(ambient)) != (21, 21) or set(base) != {d+'/'+a for d, a in product(designs, ambient)}:
    raise ValueError('Incomplete nozzle and atmosphere grid')
  ####
  main = {key: _entry(group) for key, group in base.items()}
  extra = {key: _entry(group, main[key]) for key, group in raw['coflow'].items()}
  return dict(standard=main, alternatives=extra, columns=pairs.COLUMNS, levels=pairs.LEVELS)
####


def render(source: Path, *, atlas=False):
  from scripts import coverage_wind_angles, pack_axial_sizes

  data = load(source)
  data['axisWind'] = pack_axial_sizes.read(data['standard'])
  data['axisWind']['alternatives'] = pack_axial_sizes.inlets(data['alternatives'])
  data['axisWind']['bearings'] = coverage_wind_angles.sizes(data)
  page = TEMPLATE.read_text(encoding='utf-8')
  programs = [TEMPLATE.with_name('coverage_'+s+'.js').read_text(encoding='utf-8')
              for s in ('bounds', 'sections', 'wind_drawing', 'axial_balance', 'wind_map')]
  for marker, result in (
      ('/* SIZING_DATA */', pairs._payload(data)),
      ('/* DRAWING */', '\n'.join(programs)),
      ('/* ATLAS */', json.dumps(atlas)),
  ):
    if page.count(marker) != 1:
      raise ValueError('Missing sizing template slot '+marker)
    ####
    page = page.replace(marker, result)
  ####
  return page
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--output', required=True, type=Path)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  if args.output.resolve() == air.OUTPUT.resolve():
    parser.error('The output must be separate from the input survey.')
  ####
  payload = render(air.OUTPUT).encode('utf-8')
  if args.check:
    if not args.output.is_file() or args.output.read_bytes() != payload:
      parser.error('Missing or stale overview')
    ####
  else:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(payload)
  ####
####


if __name__ == '__main__':
  main()
####
