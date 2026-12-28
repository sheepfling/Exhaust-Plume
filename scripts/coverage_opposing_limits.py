"""At what opposing speed would the forward cut hide a pressure or dilution boundary?"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import json
from math import isclose

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.counterflow import CounterflowCase, counterflow_decay_distance
from exhaust_plume.models.plume.forward_limits import forward_limits
from exhaust_plume.models.plume.full_core import _bulk
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from scripts import coverage_counterflow as wind
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.digitize_nasa_tm_84521_series import _save

LIMITS = COVERAGE/'opposing_limits_v1.csv'
TESTS = COVERAGE/'opposing_pressure_limits_v1.csv'
CUTS = wind.pairs.LEVELS[1:]


def _read(path):
  rows = defaultdict(list)
  with path.open(encoding='utf-8', newline='') as stream:
    for r in csv.DictReader(stream):
      if not float(r['crosswind_mps']) and float(r['axial_mps']) < 0.:
        rows[r['setting']].append(r)
      ####
    ####
  ####
  return rows
####


def pressure_bracket(key, case, n, distance, limit):
  # Verify on both sides with independent disk transport. A value
  # exactly on the cut is decided from the actual accepted disks.
  bracket = []
  for factor in (.99999, 1.00001):
    speed = factor*limit.transfer_mps
    opposed = CounterflowCase.from_still(case, speed)
    bracket.append(counterflow_decay_distance(opposed, n, distance))
  ####
  if bracket[0] is None or bracket[1] is not None:
    raise ValueError('Pressure bracket failed at '+key)
  ####
  return bracket
####


def _pressure(key, base, rows):
  """Use the pressure coordinate and actual discharge for each resolution."""
  trials = []
  primary = None
  if len(rows) != 10*len(wind.SPEEDS):
    raise ValueError('Missing pressure checks at '+key)
  ####
  for i, ref in enumerate(rows[:10]):
    n = int(ref['rings'])
    case = base.model_copy(update={'march': base.march.model_copy(update={'rings': n}), 'verification_rings': ()})
    distance = float(ref['reference_decay_m'])
    limit = forward_limits(case, distance)
    matches = rows[i::10]
    for speed, row in zip(wind.SPEEDS, matches, strict=True):
      if (float(row['axial_mps']) != -speed or any(row[k] != ref[k] for k in (
          'rings', 'step_divisor', 'budget_multiplier', 'reference_cells', 'reference_decay_m'))
          or (speed < limit.transfer_mps) != bool(row['axial_decay_m'])):
        raise ValueError('Disagreement between the pressure limit and the forward calculation at '+key)
      ####
    ####
    bracket = pressure_bracket(key, case, n, distance, limit)
    if n == base.march.rings and int(ref['step_divisor']) == int(ref['budget_multiplier']) == 1:
      if primary is not None:
        raise ValueError('Two primary decay trials')
      ####
      primary = limit
    ####
    trials.append(dict(setting=key, parent_sha256=canonical_digest(base), rings=n,
                       step_divisor=int(ref['step_divisor']), budget_multiplier=int(ref['budget_multiplier']),
                       reference_cells=int(ref['reference_cells']), reference_decay_m=distance, impulse_mps=limit.impulse_mps,
                       opposing_limit_mps=limit.transfer_mps, lower_probe_decay_m=bracket[0],
                       upper_probe_decay_m=bracket[1], production_claim_allowed=False))
  ####
  if primary is None:
    raise ValueError('Missing primary decay trial')
  ####
  return primary, trials
####


def _one(key, point, forward, measurements, trials):
  case = FullPlumeCase.model_validate_json(json.dumps(point['input']), strict=True)
  route = point['route']
  pressure = []
  if route == 'train':
    limit, pressure = _pressure(key, case, trials)
  else:
    if trials or route not in ('bulk', 'subsonic', 'matched'):
      raise ValueError('Unexpected pressure trial')
    ####
    end = float(_bulk(case, discharge(case))[0].x_m[-1]) if route == 'bulk' else 0.
    limit = forward_limits(case, end)
  ####
  return check_boundaries(key, case, route, limit, pressure, forward, measurements)
####


def check_boundaries(key, case, route, limit, pressure, forward, measurements):
  """Test the speed formulas against every measured level and pressure cut in a direct opposing wind."""
  by_speed = {(float(r['axial_mps']), float(r['at_least'])): r for r in measurements if r['part'] == 'minimum'}
  if len(by_speed) != len(CUTS)*len(wind.SPEEDS):
    raise ValueError('Missing coverage of gas levels')
  ####
  tests = [r['opposing_limit_mps'] for r in pressure]
  thresholds = [limit.concentration_mps(cut) for cut in CUTS]
  for speed, r in zip(wind.SPEEDS, forward, strict=True):
    if (float(r['axial_mps']) != -speed or r['pressure'] != route or r['parent_sha256'] != canonical_digest(case)
        or not isclose(float(r['impulse_mps']), limit.impulse_mps, rel_tol=1.e-7)
        or (route == 'train' and ((speed < limit.transfer_mps) != bool(r['shock_end_m'])
                                 or sum(speed >= v for v in tests) != int(r['censored_pressure_trials'])))):
      raise ValueError('Changed pressure or discharge at '+key)
    ####
    for cut, boundary in zip(CUTS, thresholds, strict=True):
      item = by_speed[-speed, cut]
      if (item['input_sha256'] != r['input_sha256']
          or item['touches_last_section'] != str(speed >= boundary)):
        raise ValueError(f'{key} at {speed:g} m/s disagrees at {cut:g}, boundary {boundary:.6f}')
      ####
    ####
  ####
  result = dict(setting=key, parent_sha256=canonical_digest(case), pressure=route, impulse_mps=limit.impulse_mps,
                minimum_speed_ratio=limit.minimum_speed_ratio, rim_fraction=limit.rim_fraction,
                transfer_limit_mps=limit.transfer_mps if route in ('bulk', 'train') else None,
                all_grids_limit_mps=min(tests, default=None), last_grid_limit_mps=max(tests, default=None),
                production_claim_allowed=False)
  for f, speed in zip(CUTS, thresholds, strict=True):
    result[f'exhaust_{round(100*f)}_limit_mps'] = speed
  ####
  return result, pressure
####


def build(groups=None):
  cases, gas, trials = map(_read, (wind.CASES, wind.REGIONS, wind.PRESSURE))
  limits, tests = [], []
  for key, controls, _ in wind.air.groups() if groups is None else groups:
    forward = cases.pop(key)
    if not controls:
      if any(r['status'] not in ('expansion-only', 'vacuum') for r in forward):
        raise ValueError('Unexpected wind in open expansion')
      ####
      continue
    ####
    item, checked = _one(key, controls[0], forward, gas.pop(key), trials.pop(key, []))
    limits.append(item)
    tests.extend(checked)
  ####
  if cases or gas or trials or len(limits) != 369 or len(tests) != 490:
    raise ValueError('Missing or detached forward pressure and gas comparisons')
  ####
  return {LIMITS: csv_text(_round(limits)), TESTS: csv_text(_round(tests))}
####


def read_limits(path=LIMITS):
  with path.open(encoding='utf-8', newline='') as stream:
    raw = list(csv.DictReader(stream))
  ####
  result = {}
  for r in raw:
    row: dict = {k: float(v) if v else None for k, v in r.items() if k.endswith('_limit_mps')}
    speeds = [row[f'exhaust_{round(100*f)}_limit_mps'] for f in CUTS]
    if (r['setting'] in result or r['production_claim_allowed'] != 'False'
        or float(r['minimum_speed_ratio']) != 1. or not all(speeds)
        or not 0. < speeds[-1] <= speeds[-2] <= speeds[1] <= speeds[0] < float(r['impulse_mps'])
        or (r['pressure'] == 'train') != bool(row['all_grids_limit_mps'])
        or (r['pressure'] == 'train' and not
            0. < row['all_grids_limit_mps'] <= row['transfer_limit_mps'] <= row['last_grid_limit_mps'])):
      raise ValueError('Invalid opposing air comparison')
    ####
    result[r['setting']] = dict(parent_sha256=r['parent_sha256'], pressure=r['pressure'], **row)
  ####
  return result
####


def roadmap(opposed):
  speeds = read_limits()
  if set(speeds) != {r['source'] for r in opposed if not r['cross']}:
    raise ValueError('Missing direct speed controls')
  ####
  for r in opposed:
    if r['cross']:
      continue
    ####
    ref = speeds[r['source']]
    if (r['route'] != ref['pressure'] or r['open'] != (r['speed'] >= ref['exhaust_10_limit_mps'])
        or (r['route'] == 'train' and (not r['censored']) != (r['speed'] < ref['all_grids_limit_mps']))):
      raise ValueError('Different speed decisions in the matrix')
    ####
    r.update(ten_limit_mps=ref['exhaust_10_limit_mps'], all_grids_limit_mps=ref['all_grids_limit_mps'])
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, data in build().items():
    _save(path, data, args.check)
    print('Checked', path.name)
  ####
####


if __name__ == '__main__':
  main()
####
