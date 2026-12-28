"""Vary only the pressure stopping rule on extended 64-ring reference histories.

This diagnostic is confined to trains supported by all ten pressure trials
at the guide's original criterion. The additional distances describe the
pressure calculation alone. They are not recoupled full-plume estimates.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from io import StringIO
import json
from math import isclose, isfinite
import os
from statistics import median

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import _GridLaunch
from exhaust_plume.models.plume.full_plume import coupled_decay_distance
from exhaust_plume.models.plume.full_source import FullPlumeCase, design_exit
from exhaust_plume.models.shock_train.annular import AnnularStop, SonicExit, solve_annular_train
from scripts import coverage_fine_pressure as fine
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text

REFERENCE = (.01, 2)
RULES = ((.05, 2), (.02, 2), (.01, 1), REFERENCE, (.01, 3), (.005, 2), (.001, 2))
STRICT = (min(v[0] for v in RULES), max(v[1] for v in RULES))
HISTORY = COVERAGE/'decay_cycles_v1.csv'
OUTPUT = COVERAGE/'decay_limits_v1.csv'


def jobs(rows):
  """Wind and size enter when mapping each reference length to the coupled path."""
  launches = defaultdict(list)
  for item in sorted(rows, key=lambda r: r['case_id']):
    if item['route'] != 'train':
      continue
    ####
    config = FullPlumeCase.model_validate_json(json.dumps(item['input']), strict=True)
    march = config.march
    if (canonical_digest(config) != item['input_digest_sha256'] or item['train_status'] != fine.DECAY
        or march.rings != 64 or (march.pressure_tolerance, march.persistence_cells) != REFERENCE
        or march.max_axial_distance_m is not None or config.with_pressure_checks(extended=True) != config):
      raise ValueError('Expected a reviewed reference train at '+item['case_id'])
    ####
    source = design_exit(config)
    if isinstance(source, SonicExit):
      raise ValueError('A sonic start would need a separate series')
    ####
    options = march.model_copy(update=dict(pressure_tolerance=STRICT[0], persistence_cells=STRICT[1]))
    grid = _GridLaunch(source, config.ambient_pressure_Pa, options, config.lip_slope)
    launches[fine.key(grid)].append((item, config, grid))
  ####
  yield from launches.values()
####


def first_decay(peaks, tolerance, persistence):
  """Return the end of the first uninterrupted run of weak, complete cycles."""
  count = 0
  for i, peak in enumerate(peaks, 1):
    if not isfinite(peak) or peak < 0.:
      raise ValueError('Invalid pressure departure')
    ####
    count = count+1 if peak <= tolerance else 0
    if count == persistence:
      return i
    ####
  ####
  return None
####


def march(grid):
  """Keep the original step, distance and cycle guards. Only the stopping rule changes."""
  train = solve_annular_train(grid.exit_state, grid.pressure_Pa, grid.settings,
                              pressure_match_rtol=1.e-10, exit_lip_slope=grid.lip_slope)
  residual = max(train.fluxes.max_relative_errors)
  if not 0. <= residual <= 1.e-7:
    raise ValueError('Unbalanced pressure continuation')
  ####
  cycles = []
  previous = 0
  for cell in train.cells:
    if (cell.start_station != previous or cell.end_station <= previous or cell.index != len(cycles)+1
        or cell.minimum_axial_mach <= 1.):
      raise ValueError('Broken cycle handoff')
    ####
    previous = cell.end_station
    cycles.append(dict(cell=cell.index, end_station=previous, end_over_radius=float(cell.end_x_m/grid.exit_state.radius_m),
                       peak_departure=float(cell.peak_departure_ratio), minimum_axial_mach=float(cell.minimum_axial_mach)))
  ####
  return train.stop.value, max(1.e-11, float(residual)), cycles
####


def evaluate(group):
  item, _, grid = group[0]
  stop, flux, cycles = march(grid)
  return [dict(verification_case_id=item['case_id'], input_digest_sha256=item['input_digest_sha256'],
               rings=grid.settings.rings, **cycle, extended_stop=stop, flux_error_bound=flux)
          for cycle in cycles]
####


def build(rows):
  workers = int(os.environ.get('PLUME_STUDY_WORKERS', min(2, os.cpu_count() or 1)))
  if workers == 1:
    return csv_text([v for g in jobs(rows) for v in evaluate(g)])
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return csv_text([v for batch in pool.map(evaluate, jobs(rows)) for v in batch])
  ####
####


def check_history(group, history):
  item, _, launch = group[0]
  reference = item['case_id']
  if not history:
    raise ValueError('Missing extended pressure history at '+reference)
  ####
  reason = history[-1]['extended_stop']
  allowed = {AnnularStop.DECAY, AnnularStop.STEPS, AnnularStop.CELLS, AnnularStop.SONIC, AnnularStop.INVALID}
  if reason not in {s.value for s in allowed} or len(history) > launch.settings.max_cells:
    raise ValueError('Invalid continuation stop at '+reference)
  ####
  peaks = []
  station, end = 0, 0.
  for i, cycle in enumerate(history, 1):
    position = float(cycle['end_over_radius'])
    if (cycle['verification_case_id'] != reference or cycle['input_digest_sha256'] != item['input_digest_sha256']
        or cycle['extended_stop'] != reason or int(cycle['rings']) != launch.settings.rings or int(cycle['cell']) != i
        or not station < int(cycle['end_station']) <= launch.settings.max_steps
        or not end < position < float('inf') or not 1. < float(cycle['minimum_axial_mach']) < float('inf')
        or not 0. <= float(cycle['flux_error_bound']) <= 1.e-7 or not float(cycle['peak_departure']) >= 0.
        or not isfinite(float(cycle['peak_departure']))):
      raise ValueError('Invalid extended cycle at '+reference)
    ####
    station, end = int(cycle['end_station']), position
    peaks.append(float(cycle['peak_departure']))
  ####
  stop = first_decay(peaks, *STRICT)
  if stop != (len(peaks) if reason == fine.DECAY else None):
    raise ValueError('Incorrect final pressure stop at '+reference)
  ####
  counts = {rule: first_decay(peaks, *rule) for rule in RULES}
  if not counts[REFERENCE] or any(row['complete_cells'] != counts[REFERENCE] for row, _, _ in group):
    raise ValueError('Extended trace changed the guide count at '+reference)
  ####
  return counts
####


def distances(member, history, counts):
  """Map confirmed cycles only. Recompute the default end as a control."""
  item, config, grid = member
  name = item['case_id']
  arcs = {}
  for n in counts.values():
    if n and n not in arcs:
      x = grid.exit_state.radius_m*float(history[n-1]['end_over_radius'])
      arcs[n] = coupled_decay_distance(config, grid.settings.rings, x)
    ####
  ####
  reference = arcs[counts[REFERENCE]]
  lengths = [arcs[k] for k in sorted(arcs)]
  if (not isclose(reference, item['shock_end_m'], rel_tol=2.e-7)
      or any(not 0 < v < float('inf') for v in lengths)
      or any(b <= a for a, b in zip(lengths, lengths[1:]))):
    raise ValueError('Bad coupled pressure distance at '+name)
  ####
  for (tolerance, persistence), n in counts.items():
    path = arcs.get(n)
    confirmed = history[n-persistence:n] if n else []
    yield _round(dict(
      case_id=name, input_digest_sha256=item['input_digest_sha256'], verification_case_id=history[0]['verification_case_id'],
      rings=grid.settings.rings, pressure_tolerance=tolerance, persistence_cells=persistence,
      stop=fine.DECAY if n else history[-1]['extended_stop'], cells=n, path_m=path,
      max_confirmed_departure=max((float(r['peak_departure']) for r in confirmed), default=None),
      change_percent=100.*(path/reference-1) if path else None,
    ))
  ####
####


def project(rows, text):
  histories = defaultdict(list)
  for v in csv.DictReader(StringIO(text)):
    histories[v['verification_case_id']].append(v)
  ####
  records, series = [], {}
  for group in jobs(rows):
    key = group[0][0]['case_id']
    trace = histories.pop(key, [])
    counts = check_history(group, trace)
    for member in group:
      name = member[0]['case_id']
      if name in series:
        raise ValueError('Repeated pressure case '+name)
      ####
      trials = list(distances(member, trace, counts))
      series[name] = [[q['cells'], q['path_m'], q['max_confirmed_departure'], q['change_percent'],
                       q['stop'] if q['cells'] is None else None] for q in trials]
      records.extend(trials)
    ####
  ####
  if histories or not series:
    raise ValueError('Unused or empty pressure history')
  ####
  return csv_text(records), dict(rules=RULES, cases=series)
####


def audit_prefixes(rows, text):
  """Compare every cell up to the guide stop with the independent regional exports."""
  from scripts.validate_plume_handoffs import trains
  histories = defaultdict(list)
  for cycle in csv.DictReader(StringIO(text)):
    histories[cycle['verification_case_id']].append(cycle)
  ####
  expected = {}
  for group in jobs(rows):
    history = histories.pop(group[0][0]['case_id'])
    counts = check_history(group, history)
    for entry, _, _ in group:
      expected[entry['case_id']] = history[:counts[REFERENCE]]
    ####
  ####
  for page in ('gas', 'shapes'):
    for case, cells, _, _ in trains(page):
      key = case.get('existing_case_id') or case.get('guide_case_id') or case['case_id']
      if key not in expected:
        continue
      ####
      for rec, extended in zip(cells, expected.pop(key), strict=True):
        if (rec['cell'] != extended['cell'] or rec['outlet_station'] != extended['end_station']
            or not isclose(float(rec['peak_departure']), float(extended['peak_departure']), rel_tol=2.e-7, abs_tol=1.e-12)):
          raise ValueError(f"Extended pressure history changed {key} cell {rec['cell']}")
        ####
      ####
    ####
  ####
  if histories or expected:
    raise ValueError('Guide exports and pressure continuations do not correspond')
  ####
####


def summary(study):
  cases = list(study['cases'].values())
  lines = [
    '### How much does the pressure cutoff change the train?', '',
    'The guide requires a pressure departure of at most 1% in every ring for two complete cycles.',
    f'For the {len(cases):,} settings that meet this criterion on ten trials, extend the 64-ring',
    'reference to test seven ways of declaring decay. The table gives medians over the settings',
    'that reach each limit. Each percentage compares the same setting with its guide value.', '',
    '| All rings within | Consecutive cycles | Reached | Cells | Path (m) | Change |',
    '| ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  for i, (threshold, cycles) in enumerate(study['rules']):
    complete = [r[i] for r in cases if r[i][0] is not None]
    line = f'| {threshold:.1%} | {cycles} | {len(complete):,} |'
    if complete:
      cells, length, change = (median(v[k] for v in complete) for k in (0, 1, 3))
      line += f' {cells:g} | {length:,.3g} | {change:+.1f}% |'
    else:
      line += ' — | — | — |'
    ####
    lines.append(line)
  ####
  return [*lines, '', 'The alternative distances use the same attenuation, grid and entrainment. They',
          'measure sensitivity to a stopping rule. The guide keeps its original cells, gas fields and',
          'mixing endpoints. See the [extended cycles](coverage/decay_cycles_v1.csv) and',
          '[results by setting](coverage/decay_limits_v1.csv).', '']
####


def main():
  from scripts.coverage_refined import published
  from scripts.coverage_shapes import guide
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='repeat the study and verify the cell histories against the inspectors')
  opts = parser.parse_args()
  rows = published(guide())
  text = build(rows)
  limits, study = project(rows, text)
  if opts.check:
    audit_prefixes(rows, text)
  ####
  for path, body in ((HISTORY, text), (OUTPUT, limits)):
    if opts.check:
      if path.read_text(encoding='utf-8') != body:
        raise ValueError('Outdated pressure continuation at '+path.name)
      ####
    else:
      path.write_text(body, encoding='utf-8')
    ####
  ####
  print('\n'.join(summary(study)))
####


if __name__ == '__main__':
  main()
####
