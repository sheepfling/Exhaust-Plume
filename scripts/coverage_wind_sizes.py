"""Compare signed plume lengths and gas properties from the original region inventories."""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv

from scripts import coverage_counterflow as wind, coverage_signed_inlets as signed, coverage_turnback as turn
from scripts.coverage_matrix import COVERAGE, csv_text

OUTPUT = COVERAGE/'wind_sizes_v1.csv'
SOURCE = ('setting', 'nozzle', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m', 'ambient_Pa', 'ambient_K')
RESULT = ('status', 'pressure', 'source_cells', 'retained_cells', 'shock_end_m', 'pressure_trials',
          'censored_pressure_trials', 'decay_earliest_m', 'decay_latest_m', 'decay_fewest_cells', 'decay_most_cells',
          'retained_m', 'final_length_m', 'overexpanded', 'cold', 'scale_caution')
GAS = ('maximum_diameter_m', 'end_x_m', 'end_drift_m', 'volume_m3', 'gas_mass_kg', 'exhaust_mass_kg',
       *(k for k in wind.DETAILS if k.startswith('volume_mean_')),
       'min_x_m', 'max_x_m', 'min_y_m', 'max_y_m', 'min_z_m', 'max_z_m')
FORWARD = {(x, y, 'forward') for y, x in wind.DIRECTIONS}
TURNS = {(-u, turn.OBLIQUE, 'turn') for u in wind.SPEEDS}


def _read(path):
  with path.open(encoding='utf-8', newline='') as stream:
    yield from csv.DictReader(stream)
  ####
####


def _select(path):
  """Join only like regions. A partial core, a cell and a concentration band are distinct parts."""
  by_input: dict[str, dict] = defaultdict(dict)
  for r in _read(path):
    key = r['input_sha256']
    if r['part'] == 'cell':
      count, end = by_input[key].get('cell', (0, '0.0'))
      if not key or int(r['cell']) != count+1 or float(r['start_m']) != float(end) or float(r['end_m']) <= float(end):
        raise ValueError('Disconnected pressure cells at '+r['setting'])
      ####
      by_input[key]['cell'] = count+1, r['end_m']
      continue
    ####
    if r['part'] in ('retained', 'remainder'):
      label = r['part']
    elif r['part'] == 'minimum' and float(r['at_least']) == .1:
      label = 'ten'
    else:
      continue
    ####
    if not key or label in by_input[key]:
      raise ValueError('Duplicate or unbound gas region')
    ####
    by_input[key][label] = r
  ####
  return by_input
####


def _pressure_status(c):
  if not c['retained_m']:
    return 'no-field'
  ####
  if c['pressure'] == 'bulk':
    return 'unresolved'
  ####
  if c['pressure'] in ('matched', 'subsonic'):
    return 'no-external-cells'
  ####
  if c['pressure'] != 'train' or not c['pressure_trials']:
    raise ValueError('Unknown pressure decision at '+c['setting'])
  ####
  if not c['shock_end_m']:
    return 'cut'
  ####
  return 'partial-checks' if int(c['censored_pressure_trials']) else 'all-checks'
####


def _last_cell(c, parts):
  """A speed limit can leave the last retained disk exactly on a completed cell face."""
  count, end = parts.get('cell', (0, None))
  tail = parts.get('remainder')
  if c['pressure'] != 'train' or not c['retained_m']:
    if count or tail:
      raise ValueError('Pressure geometry without a train at '+c['setting'])
    ####
    return None, None
  ####
  last = c['shock_end_m'] or c['retained_m']
  if (count != int(c['retained_cells'])
      or (tail is None and end != last)
      or (tail is not None and (c['shock_end_m'] or tail['end_m'] != last
                                or float(tail['start_m']) != float(end or 0.) or float(last) <= float(end or 0.)))):
    raise ValueError('Inconsistent pressure cut at '+c['setting'])
  ####
  return end, tail is not None
####


def _row(c, parts):
  """A path to the final disk and a resolved length are different measurements."""
  turn_path = c.get('oblique_turn') == 'True'
  inlet = c.get('inlet', 'standard')
  present = bool(c['retained_m'])
  mixed = c['status'] == 'mixed-to-thresholds'
  cut = c['status'] in ('counterflow-speed-limit', 'counterflow-section-limit')
  if (present != (mixed or cut) or present != bool(parts) or bool(c['final_length_m']) != mixed
      or (mixed and c['retained_m'] != c['final_length_m']) or (cut and turn_path)
      or (present and (not {'ten', 'retained'} <= parts.keys() or c['ten_open'] not in ('True', 'False')))
      or (not cut and c['ten_open'] == 'True') or (not present and (c['ten_open'] or c['ten_end_m']))
      or (cut and float(c['axial_mps']) >= 0.) or c['production_claim_allowed'] != 'False'):
    raise ValueError('Inconsistent gas closure at '+c['setting'])
  ####
  line = {k: c[k] for k in SOURCE}
  line.update(inlet=inlet, axial_mps=c['axial_mps'], crosswind_mps=c['crosswind_mps'],
              path='turn' if turn_path else 'forward', pressure_status=_pressure_status(c))
  line.update({k: c[k] for k in RESULT})
  line['last_cell_end_m'], line['partial_cell'] = _last_cell(c, parts)
  line.update(ten_open=c['ten_open'], ten_measured_m=c['ten_end_m'],
              ten_length_m=c['ten_end_m'] if c['ten_open'] == 'False' else None)
  for label, length in (('ten', 'ten_end_m'), ('retained', 'retained_m')):
    r = parts.get(label, {})
    if r and (any(c[k] != r[k] for k in ('setting', 'input_sha256', 'axial_mps', 'crosswind_mps'))
              or c[length] != r['end_m'] or c['ten_width_m' if label == 'ten' else 'maximum_diameter_m'] != r['maximum_diameter_m']
              or r.get('inlet', 'standard') != inlet or r.get('stop', c['status']) != c['status']
              or (label == 'ten' and r.get('touches_last_section', c['ten_open']) != c['ten_open'])):
      raise ValueError('Unmatched signed gas inventory at '+c['setting'])
    ####
    line.update({label+'_'+name: r.get(name) for name in GAS})
  ####
  line.update(input_sha256=c['input_sha256'], production_claim_allowed=False)
  return line
####


def _compare(rows, settings, speed):
  """Mark the same standard settings in three axial winds, with and without a crosswind."""
  name = f'compare_at_{speed}_mps'
  for row in rows.values():
    row[name] = False
  ####
  vectors = [(x, y, 'turn' if y and x < 0 else 'forward')
             for y in (0., turn.OBLIQUE) for x in (-speed, 0, speed)]
  for key in settings:
    sample = [rows[key, 'standard', v] for v in vectors]
    if all(r['ten_length_m'] and r['cold'] == r['overexpanded'] == r['scale_caution'] == 'False' for r in sample):
      for row in sample:
        row[name] = True
      ####
    ####
  ####
####


def build():
  """Keep alternatives beside their controls. Include open windows and refused turns."""
  rows = {}
  sources = {}
  vectors = defaultdict(set)
  for model in (wind, turn, signed):
    selected = _select(model.REGIONS)
    for c in _read(model.CASES):
      r = _row(c, selected.pop(c['input_sha256'], {}))
      key = r['setting']
      vector = (float(r['axial_mps']), float(r['crosswind_mps']), r['path'])
      item = key, r['inlet'], vector
      source = tuple(r[k] for k in SOURCE)
      if model is wind:
        sources.setdefault(key, source)
      ####
      if item in rows or sources.get(key) != source:
        raise ValueError('Repeated or unrelated nozzle and wind at '+key)
      ####
      rows[item] = r
      vectors[key, r['inlet']].add(vector)
    ####
    if selected:
      raise ValueError('Gas without a signed wind setting')
    ####
  ####
  expected = {(r['setting'], r['model']) for r in _read(signed.inlet.TABLE) if r['status'] == 'conditional'}
  expected.update((k, 'standard') for k in sources)
  if len(sources) != 441 or vectors.keys() != expected or any(samples != FORWARD | TURNS for samples in vectors.values()):
    raise ValueError('Missing signed wind cases')
  ####
  for speed in (10, 25):
    _compare(rows, sources, speed)
  ####
  # Put both signs together at a fixed magnitude. Each attempted turn follows its own forward cut.
  order = {k: i for i, k in enumerate(sources)}

  def position(item):
    k, inlet, (x, y, path) = item
    return order[k], inlet != 'standard', inlet, y, abs(x), x < 0., path
  ####

  return csv_text([rows[k] for k in sorted(rows, key=position)])
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  data = build()
  if args.check:
    if not OUTPUT.exists() or OUTPUT.read_text(encoding='utf-8') != data:
      raise ValueError('Rebuild '+OUTPUT.name)
    ####
  else:
    OUTPUT.write_text(data, encoding='utf-8')
  ####
  print(f'{len(data.splitlines())-1:,} wind comparisons in {OUTPUT.name}')
####


if __name__ == '__main__':
  main()
####
