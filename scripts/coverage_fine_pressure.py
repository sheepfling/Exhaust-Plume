"""Challenge every seven-trial pressure train on 384, 512 and 1024 rings.

Use identical dimensionless launches only once. The pressure history
depends on Mach number, gamma, exit to ambient pressure ratio, slope
and march settings. Radius and the coupled trajectory are specific to
each input. A failed challenge withholds the refined decay distance.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from io import StringIO
import json
from math import isclose, isfinite
import os
from statistics import median

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import _GridLaunch, _verify_grid
from exhaust_plume.models.plume.full_plume import coupled_decay_distance
from exhaust_plume.models.plume.full_source import EXTENDED_PRESSURE_TRIALS, FullPlumeCase, design_exit
from exhaust_plume.models.shock_train.annular import AnnularStop, SonicExit
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_shapes import guide

OUTPUT = COVERAGE/'fine_pressure_v1.csv'
FINE = tuple(g.rings for g in EXTENDED_PRESSURE_TRIALS)
DECAY = AnnularStop.DECAY.value


def launch(config, rings):
  settings = next(g for g in EXTENDED_PRESSURE_TRIALS if g.rings == rings).settings(config.march)
  e = design_exit(config.model_copy(update={'march': settings}))
  if isinstance(e, SonicExit) or settings.max_axial_distance_m is not None:
    raise ValueError('Need a supersonic launch without a distance cap')
  ####
  return _GridLaunch(e, config.ambient_pressure_Pa, settings, config.lip_slope)
####


def key(grid):
  e = grid.exit_state
  return e.gas.gamma, e.mach, e.static_pressure_Pa/grid.pressure_Pa, grid.lip_slope, grid.settings
####


def jobs(rows, rings=FINE):
  """Keep the exact keys used by the dimensionless pressure march."""
  configs = []
  for row in sorted(rows, key=lambda r: r['case_id']):
    if row['route'] != 'train':
      continue
    ####
    c = FullPlumeCase.model_validate_json(json.dumps(row['input']), strict=True)
    if (canonical_digest(c) != row['input_digest_sha256'] or row['status'] != 'modeled'
        or row['train_status'] != DECAY or c.march.rings != 64 or c.march.cfl != .55 or c.march.max_steps != 75000
        or c.march.pressure_tolerance != .01 or c.march.persistence_cells != 2
        or len(c.verification_rings) != 6 or c.with_pressure_checks() != c):
      raise ValueError('Unexpected verified train at '+row['case_id'])
    ####
    configs.append((row['case_id'], row['input_digest_sha256'], c))
  ####
  for n in rings:
    grouped = defaultdict(list)
    for name, digest, config in configs:
      grid = launch(config, n)
      grouped[key(grid)].append((name, digest, config, grid))
    ####
    yield from grouped.values()
  ####
####


def evaluate(group):
  source, _, _, reference = group[0]
  result = _verify_grid(reference)
  end = result.last_station_m/reference.exit_state.radius_m
  decayed = result.stop == DECAY
  if (not 0. <= result.maximum_flux_error <= 1.e-7 or result.minimum_axial_mach <= 1.
      or decayed != (result.reference_decay_m is not None) or (decayed and result.cells < 2)):
    raise ValueError('Invalid pressure verification for '+source)
  ####
  output = []
  for name, digest, config, grid in group:
    if key(grid) != key(reference):
      raise ValueError('Cannot reuse a different pressure launch at '+name)
    ####
    last = end*grid.exit_state.radius_m
    candidate = coupled_decay_distance(config, result.rings, last) if decayed else None
    output.append(_round(dict(
      case_id=name, input_digest_sha256=digest, verification_case_id=source, rings=result.rings,
      stop=result.stop, cells=result.cells, last_reference_m=last,
      coupled_candidate_m=candidate, minimum_axial_mach=result.minimum_axial_mach,
      rejected_steps=result.rejected_steps, verification_flux_error_bound=max(1.e-11, result.maximum_flux_error))))
  ####
  return output
####


def assemble(batches):
  return csv_text(sorted((value for batch in batches for value in batch), key=lambda r: (r['case_id'], r['rings'])))
####


def build(rows):
  workers = max(1, min(3, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    return assemble(map(evaluate, jobs(rows)))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(pool.map(evaluate, jobs(rows)))
  ####
####


def bind(rows, text):
  """Require the same three extra trials on every previously supported train."""
  expected = {(name, grid.settings.rings): (digest, group[0][0], grid)
              for group in jobs(rows) for name, digest, _, grid in group}
  results, reference = defaultdict(dict), {}
  for item in csv.DictReader(StringIO(text)):
    name, n = item['case_id'], int(item['rings'])
    launch_data = expected.pop((name, n), None)
    if not launch_data or launch_data[:2] != (item['input_digest_sha256'], item['verification_case_id']):
      raise ValueError('Missing source, repeated or mismatched fine pressure run for '+name)
    ####
    _, source, grid = launch_data
    stop, count = item['stop'], int(item['cells'])
    ma, last = float(item['minimum_axial_mach']), float(item['last_reference_m'])
    candidate = float(item['coupled_candidate_m']) if item['coupled_candidate_m'] else None
    if (stop not in (DECAY, AnnularStop.SONIC.value, AnnularStop.INVALID.value) or not 0 <= count <= grid.settings.max_cells
        or (stop == DECAY) != (candidate is not None) or not (isfinite(ma) and ma > 1.)
        or not (isfinite(last) and last >= 0.) or int(item['rejected_steps']) < 0
        or not 0. <= float(item['verification_flux_error_bound']) <= 1.e-7
        or (candidate is not None and (not isfinite(candidate) or not 0. < candidate <= last or count < 2))):
      raise ValueError('Invalid or truncated fine pressure run for '+name)
    ####
    # A shared launch has the same dimensionless terminal section. Preserve
    # the eight significant digits of the independently scaled CSV distances.
    outcome = (stop, count, ma, int(item['rejected_steps']), float(item['verification_flux_error_bound']))
    length = last/grid.exit_state.radius_m
    previous, end = reference.setdefault((source, n), (outcome, length))
    if previous != outcome or not isclose(end, length, rel_tol=1.e-7):
      raise ValueError('Inconsistent shared pressure march at '+name)
    ####
    results[name][n] = [n, 1, stop, count, candidate, ma]
  ####
  if expected:
    raise ValueError('Missing fine pressure run for '+next(iter(expected))[0])
  ####
  return {name: [runs[n] for n in FINE] for name, runs in results.items()}
####


def verify_arcs(rows, text):
  """Check the projection of the pressure run into each actual gas and wind."""
  inputs = {r['case_id']: FullPlumeCase.model_validate_json(json.dumps(r['input']), strict=True)
            for r in rows if r['route'] == 'train'}
  for trial in csv.DictReader(StringIO(text)):
    if trial['stop'] == DECAY:
      name, n = trial['case_id'], int(trial['rings'])
      arc = coupled_decay_distance(inputs[name], n, float(trial['last_reference_m']))
      if not isclose(arc, float(trial['coupled_candidate_m']), rel_tol=1.2e-7):
        raise ValueError('Pressure distance belongs to a different trajectory at '+name)
      ####
    ####
  ####
####


def accepted(trials):
  return tuple(t[0] for t in trials) == FINE and all(t[2] == DECAY for t in trials)
####


def _variation(verified, table):
  """Separate successful stopping from agreement on the cycle or its location."""
  trains = [(r, table[r['case_id']]) for r in verified if accepted(table[r['case_id']])]
  if not trains:
    return []
  ####
  lines = [
    'Compare only the trains that pass all ten tests. Each path change is the absolute',
    'difference in pressure decay distance divided by the distance on the coarser grid.',
    'The 64-ring run supplies the displayed field. The comparison includes both winds.',
    '',
    '| Rings | Same cell count | Largest count difference | Median path change | Largest path change |',
    '| --- | ---: | ---: | ---: | ---: |',
  ]
  def percent(fraction):
    return '<0.001%' if 0. < fraction < .00001 else f'{fraction:.3%}'
  ####

  for coarse, finer in ((64, 512), (384, 512), (64, 1024), (512, 1024)):
    counts, paths = [], []
    for row, trials in trains:
      results = {g[0]: g[3:5] for g in trials}
      results[64] = (row['complete_cells'], row['shock_end_m'])
      count, end = results[coarse]
      other_count, other_end = results[finer]
      counts.append(abs(other_count-count))
      paths.append(abs(other_end-end)/end)
    ####
    lines.append(f'| {coarse} to {finer} | {counts.count(0):,} of {len(counts):,} | {max(counts)} | '
                 f'{percent(median(paths))} | {percent(max(paths))} |')
  ####
  return [*lines, '', 'The guide shows the full ten-trial range. Each exported cell belongs to the 64-ring field.',
          'The spread measures numerical sensitivity. It does not bound error against measurements.', '']
####


def summary(rows, table):
  verified = [r for r in rows if r['case_id'] in table]
  retired = sum(not accepted(table[r['case_id']]) for r in verified)
  lines = [
    '#### Which trains survive further pressure refinement?',
    '',
    'The [fine-grid audit](coverage/fine_pressure_v1.csv) repeats the pressure march at 384, 512 and 1,024 rings',
    'where the seven trials through 256 rings all reached decay. A valid distance requires',
    'two entire cycles within 1% of ambient in every ring on every trial. Each column below',
    'retains only the settings that passed all preceding checks. The last column counts',
    'cases that passed through 512 rings and then stopped before one complete cell.',
    '',
    '| Wind | Seven trials | Through 384 | Through 512 | Through 1,024 | New first-cell stops |',
    '| --- | ---: | ---: | ---: | ---: | ---: |',
  ]
  for moving in (False, True, None):
    selected = [table[r['case_id']] for r in verified if moving is None or bool(r['crosswind_mps']) == moving]
    label = 'All' if moving is None else 'Crosswind' if moving else 'Still air'
    counts = [len(selected)]
    for i in range(1, len(FINE)+1):
      counts.append(sum(all(g[2] == DECAY for g in trials[:i]) for trials in selected))
    ####
    counts.append(sum(all(g[2] == DECAY for g in trials[:-1]) and trials[-1][3] == 0 for trials in selected))
    lines.append('| '+label+' | '+' | '.join(f'{n:,}' for n in counts)+' |')
  ####
  reasons = Counter(g[2] for trials in table.values() for g in trials[-1:] if g[2] != DECAY)
  lines.extend([
    '',
    f'Of the {len(verified):,} candidate trains, {retired:,} lose support on further refinement.',
    f'On the 1,024-ring grid alone, {reasons[AnnularStop.SONIC.value]:,} hit the axial sonic guard and',
    f'{reasons[AnnularStop.INVALID.value]:,} lose a physical state. This includes earlier failures.',
    'A bulk estimate supplies size without a shock count for every disputed train.',
    'Numerical agreement cannot establish the attenuation coefficient or rate of core contraction.',
    '',
  ])
  return [*lines, *_variation(verified, table)]
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  inputs = guide()
  data = build(inputs)
  table = bind(inputs, data)
  verify_arcs(inputs, data)
  if args.check:
    if data != OUTPUT.read_text(encoding='utf-8'):
      raise ValueError('Stale fine pressure verification')
    ####
  else:
    OUTPUT.write_text(data, encoding='utf-8')
  ####
  print('\n'.join(summary(inputs, table)))
####


if __name__ == '__main__':
  main()
####
