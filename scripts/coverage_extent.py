"""Bracket full plume size under three independent choices of each mixing limit.

The same outlet and primary pressure solution feed one conservative
trajectory to the tightest endpoint. Keep every recovery event on that
grid and integrate the actual occupied regions up to each event. The
last of three selected events determines the endpoint for that choice.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from io import StringIO
import json
from math import hypot, isclose, isfinite
import os
from statistics import median

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import CoreFlow, _bulk, solve_core
from exhaust_plume.models.plume.full_plume import SweepOverlapError, _couple, terminal_dilution
from exhaust_plume.models.plume.full_source import AlignedMixing, FullPlumeCase, discharge
from exhaust_plume.products.plume_inventory import inventory_to_stations
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_shapes import guide, jobs
from scripts.coverage_sizes import COLUMNS

OUTPUT = COVERAGE/'mixing_limits_v1.csv'
CRITERIA = ('exhaust', 'temperature', 'relative-speed')
GOALS = ((.02, 20., 40.), (.01, 10., 20.), (.005, 5., 10.))
FIELDS = ('end_m', 'maximum_diameter_m', 'end_x_m', 'end_drift_m', 'volume_m3', 'gas_mass_kg', 'exhaust_mass_kg',
          'volume_mean_temperature_K', 'volume_mean_pressure_Pa', 'volume_mean_density_kgpm3', 'max_mach',
          'tip_diameter_m', 'tip_max_exhaust', 'tip_max_temperature_difference_K', 'tip_max_relative_speed_mps')
BASIS = ('case_id', 'input_digest_sha256', 'route', 'status', 'maximum_flux_error_bound')


def eligible(rows):
  return [r for r in rows if r['status'] == 'modeled']
####


def _launch(case, row):
  """Replay the selected field. Never grant a failed pressure trial a new train."""
  source = discharge(case)
  if row['route'] == 'bulk':
    sections, fade = _bulk(case, source)
    return CoreFlow(source, 'bulk', row['train_status'], sections, fade_start_m=fade)
  ####
  core = solve_core(case.model_copy(update={'verification_rings': ()}), source)
  if core.route != row['route'] or len(core.cells) != row['complete_cells']:
    raise ValueError('Pressure control changed at '+row['case_id'])
  ####
  return core
####


def _measure(flow, targets):
  """Use the last crossing after the complete transfer of the unmixed core."""
  s, p, case = flow.sections, flow.profile, flow.case
  if p is None or not flow.end_m:
    raise ValueError('Expected a radial solution to the tightest mixing endpoint')
  ####
  q = np.log1p(s.entrained_kgps/flow.core.source.mass_flow_kgps)
  start = int(np.flatnonzero(s.core_radius_m == 0.)[0])
  targets = np.maximum(targets, q[start])
  indices = [int(np.argmin(abs(q-goal))) for goal in targets]
  if (not np.allclose(q[indices], targets, rtol=0., atol=2.e-10) or min(indices) < start
      or max(indices) != len(q)-1):
    raise ValueError('Missing a mixing recovery event at '+case.case_id)
  ####
  dev = abs(p.temperature_K-case.ambient_temperature_K)
  velocity = p.velocity_mps
  speed = np.hypot(velocity*s.tangent[:, :1], velocity*s.tangent[:, 1:2]-case.wind_speed)
  peaks = np.stack([field.max(axis=1) for field in (p.exhaust_fraction, dev, speed)])
  for i, k in enumerate(indices):
    if peaks[i % 3, k:].max() > GOALS[i//3][i % 3]*(1.+1.e-8):
      raise ValueError('A ring exceeded its recovery limit at '+case.case_id)
    ####
  ####
  inventory = inventory_to_stations(flow, tuple(k for k in indices if k))
  rows = []
  for k in indices:
    # A weak jet can already meet the speed criterion at its exit.
    # The disk has a diameter and a state but encloses no gas volume.
    if not k:
      diameter = float(2*s.radius_m[0])
      rows.append(_round([0., diameter, 0., 0., 0., 0., 0., None, None, None, None, diameter,
                          *[float(x) for x in peaks[:, 0]]]))
      continue
    ####
    props = inventory[k]
    fields = props['fields']
    rows.append(_round([float(v) for v in (
      s.arc_m[k], 2*s.radius_m[:k+1].max(), s.center_m[k, 0], s.center_m[k, 1], props['volume_m3'],
      props['gas_mass_kg'], props['exhaust_mass_kg'], fields['temperature_K'][1], fields['pressure_Pa'][1],
      fields['density_kgpm3'][1], fields['mach'][2], 2*s.radius_m[k], *peaks[:, k],
    )]))
  ####
  return rows
####


def evaluate(group):
  """Share an identical reference core across the wind speeds of this source."""
  core = control = None
  results = []
  for row in group:
    case = FullPlumeCase.model_validate_json(json.dumps(row['input']), strict=True)
    ext = case.extent
    if (not isinstance(case.profile, AlignedMixing) or not case.profile.local_limits
        or (ext.exhaust_fraction, ext.temperature_difference_K, ext.relative_speed_mps) != GOALS[1]
        or case.wind_mps != (0., case.wind_speed, 0.) or ext.max_arc_length_m is not None
        or case.profile.nodes != 128 or case.tail_stations != 1281 or case.march.rings != 64
        or row['status'] != 'modeled' or canonical_digest(case) != row['input_digest_sha256']):
      raise ValueError('Invalid mixing control '+row['case_id'])
    ####
    key = (row['route'], case.model_dump(exclude={'case_id', 'wind_mps'}))
    if core is None or control != key:
      core, control = _launch(case, row), key
    ####
    if discharge(case) != core.source:
      raise ValueError('Exit state changed within a source')
    ####
    events = [terminal_dilution(case.with_mixing_limits(*goal), core.source) for goal in GOALS]
    targets = tuple(e[k] for e in events for k in CRITERIA)
    trial = case.with_mixing_limits(*GOALS[-1])
    record = {k: row[k] for k in BASIS[:3]}
    try:
      flow = _couple(trial, core, extra_dilutions=targets)
    except SweepOverlapError:
      results.append(dict(record, status='withheld', maximum_flux_error_bound=None, events=[]))
      continue
    ####
    if core.route == 'train' and _round(flow.shock_end_m) != row['shock_end_m']:
      raise ValueError('Pressure endpoint changed in the mixing comparison')
    ####
    peak = max(1.e-11, flow.audit.maximum_error)
    values = _measure(flow, targets)
    results.append(dict(record, status='measured', maximum_flux_error_bound=_round(peak), events=values))
  ####
  return results
####


def assemble(groups, batches):
  ledger = []
  for group, items in zip(groups, batches, strict=True):
    for row, item in zip(group, items, strict=True):
      if any(row[k] != item[k] for k in BASIS[:3]):
        raise ValueError('Mixing control changed at '+row['case_id'])
      ####
      source = {k: item[k] for k in BASIS}
      for i, event in enumerate(item['events'] or [None]):
        values = event if event else [None]*len(FIELDS)
        ledger.append(dict(source, criterion=CRITERIA[i % 3] if event else None, limit=GOALS[i//3][i % 3] if event else None,
                           **dict(zip(FIELDS, values, strict=True))))
      ####
    ####
  ####
  return csv_text(ledger)
####


def build(rows):
  groups = list(jobs(eligible(rows)))
  workers = max(1, min(3, int(os.getenv('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    return assemble(groups, map(evaluate, groups))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(groups, pool.map(evaluate, groups))
  ####
####


def _verify(row, events):
  name = row['case_id']
  if len(events) != 9:
    raise ValueError('Missing recovery observations at '+name)
  ####
  previous = [0.]*3
  sizes = (0, 1, 2, 3, 4, 5, 6, 10)
  for i, event in enumerate(events):
    empty = event[0] == 0.
    target = GOALS[i//3][i % 3]
    if (any(v is not None and (not isfinite(v) or v < 0) for v in event)
        or any((v is None) != (empty and 7 <= j <= 10) for j, v in enumerate(event))
        or (not empty and any(not v for v in (*event[:3], *event[4:12])))
        or (empty and (any(event[2:7]) or i % 3 == 0))
        or event[0] < previous[i % 3] or event[11] > event[1] or event[6] > event[5]
        or hypot(*event[2:4]) > event[0]*(1.+2.e-7) or event[12] > 1.
        or (not empty and not isclose(event[4]*event[9], event[5], rel_tol=2.e-7))
        or event[12+i % 3] > target*(1.+1.e-7)):
      raise ValueError('Invalid recovery event at '+name)
    ####
    previous[i % 3] = event[0]
  ####
  # Each selected endpoint must satisfy all earlier criteria. A later
  # endpoint contains every earlier volume, including its highest Mach.
  previous_event = None
  limits = [float('inf')]*3
  for i, event in sorted(enumerate(events), key=lambda pair: pair[1][0]):
    limits[i % 3] = min(limits[i % 3], GOALS[i//3][i % 3])
    if any(v > t*(1.+1.e-7) for v, t in zip(event[12:], limits, strict=True)):
      raise ValueError('Recovery reversed at '+name)
    ####
    if previous_event and any((event[j] or 0.) < (previous_event[j] or 0.) for j in sizes):
      raise ValueError('Non-nested mixing volumes at '+name)
    ####
    previous_event = event
  ####
  # Resampling the extended trajectory moves interpolation panels.
  # Verify agreement with the original, independently meshed endpoint.
  control = max(events[3:6], key=lambda e: e[0])
  for i, field in enumerate(FIELDS[:11]):
    expected = row['regions'][0][COLUMNS.index(field)]
    if not isclose(control[i], expected, abs_tol=1.e-9, rel_tol=1.e-5 if 4 <= i <= 10 else 1.e-6):
      raise ValueError(f'Changed mixing control {name} {field} {expected} vs {control[i]}')
    ####
  ####
####


def bind(rows, text):
  """Keep the input, closure, numerical checks and nine measured landmarks together."""
  expected = {r['case_id']: r for r in eligible(rows)}
  result: dict[str, list] = {}
  bounds = {}
  for item in csv.DictReader(StringIO(text)):
    name = item['case_id']
    src = expected.get(name)
    if src is None or any(item[k] != src[k] for k in BASIS[:3]):
      raise ValueError('Stale mixing input at '+name)
    ####
    status, error = item['status'], item['maximum_flux_error_bound']
    if status == 'withheld':
      if name in result or error or item['criterion'] or item['limit'] or any(item[k] for k in FIELDS):
        raise ValueError('Unexpected size for a failed sweep at '+name)
      ####
      result[name] = []
      continue
    ####
    if (status != 'measured' or not 0 < float(error) <= 1.e-7 or (name in result and name not in bounds)
        or bounds.setdefault(name, error) != error):
      raise ValueError('Invalid mixing audit at '+name)
    ####
    events = result.setdefault(name, [])
    i = len(events)
    if i >= 9 or item['criterion'] != CRITERIA[i % 3] or float(item['limit']) != GOALS[i//3][i % 3]:
      raise ValueError('Invalid recovery criterion at '+name)
    ####
    events.append([float(item[k]) if item[k] else None for k in FIELDS])
  ####
  if result.keys() != expected.keys():
    raise ValueError('Incomplete mixing study')
  ####
  for name in bounds:
    _verify(expected[name], result[name])
  ####
  return dict(columns=FIELDS, goals=GOALS, cases=result)
####


def summary(rows, table):
  retained = [r for r in eligible(rows) if table['cases'][r['case_id']]]
  count = len(retained)
  skipped = len(table['cases'])-count
  lines = [
    '#### How much does the chosen endpoint matter?', '',
    f'The [recovery table](coverage/mixing_limits_v1.csv) has nine recovery events at each of {count:,}',
    'settings. Choose the last of three events to combine the exhaust, temperature and speed limits.',
    'All 27 combinations use the same pressure treatment and one extended mixing calculation.',
    (f'The extension failed verification for {skipped:,} settings.' if skipped else
     'All extensions passed the numerical checks.'), '',
    'Each percentage is the median of per-setting ratios to the usual endpoint at 1%, 10 K and 20 m/s.',
    'Widths are maxima across the entire retained plume. The table includes runs flagged for cold gas',
    'or uniform-atmosphere extrapolation. These distances depend on the mixing model.', '',
    '| Air | Exhaust | Temperature | Speed | Settings | Path | Width | Volume |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  drivers = Counter()
  for wind in (False, True):
    groups = [table['cases'][r['case_id']] for r in retained if bool(r['crosswind_mps']) == wind]
    label = 'Crosswind' if wind else 'Still'
    if not groups:
      continue
    ####
    base = [max(g[3:6], key=lambda v: v[0]) for g in groups]
    drivers.update(' + '.join(c for c, e in zip(CRITERIA, g[3:6], strict=True) if e[0] == b[0])
                   for g, b in zip(groups, base, strict=True))
    for i, (f, t, v) in enumerate(GOALS):
      selected = [max(g[i*3:i*3+3], key=lambda r: r[0]) for g in groups]
      measures = [median(r[k]/b[k] for r, b in zip(selected, base, strict=True)) for k in (0, 1, 4)]
      lines.append(f'| {label} | {f:.1%} | {t:g} K | {v:g} m/s | {len(groups):,} | '+
                   ' | '.join(f'{x:.1%}' for x in measures)+' |')
    ####
  ####
  last = ', '.join(f'{key.replace("-", " ")} in {n:,}' for key, n in drivers.most_common())
  return [*lines, '', f'At the usual endpoint the last criterion is {last}. Ties use the recorded precision. '
          'These alternatives add no new operating points.', '']
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  rows = guide()
  content = build(rows)
  table = bind(rows, content)
  if args.check:
    if OUTPUT.read_text(encoding='utf-8') != content:
      raise ValueError('Mixing-limit results have changed')
    ####
  else:
    OUTPUT.write_text(content, encoding='utf-8')
  ####
  print('\n'.join(summary(rows, table)))
####


if __name__ == '__main__':
  main()
####
