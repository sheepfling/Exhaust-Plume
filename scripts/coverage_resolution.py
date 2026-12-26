"""Check the resolution of the mixed plume separately from the pressure march.

Rebuild the exact nozzle, wave grids and core from each physical source.
Change only the outer concentration quadrature and downstream station count.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import io
from itertools import groupby
import json
from math import isfinite
import os

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import SweepOverlapError, _couple
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products._visual_full import _last_extrema, inventory_rows
from exhaust_plume.products.plume_inventory import spatial_inventory
from scripts.coverage_full import FIXTURE, _round, grouped_sources
from scripts.coverage_matrix import COVERAGE, csv_text

GRIDS = ((32, 161), (128, 161), (32, 1281), (64, 641), (128, 1281))
TRIALS = tuple(('fixed', *g) for g in GRIDS) + tuple(('aligned', *GRIDS[i]) for i in (0, 3, 4))
RESULT = COVERAGE/'size_checks_v1.csv'
LEVELS = (0., .5, .10, .05, .01)
QUANTITIES = ('temperature_K', 'pressure_Pa', 'density_kgpm3', 'speed_mps', 'mach', 'exhaust_fraction')
METRICS = ('end_m', 'maximum_diameter_m', 'volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'end_x_m', 'end_drift_m',
           *(prefix+key for key in QUANTITIES for prefix in ('min_', 'volume_mean_', 'max_')))


def jobs(primary=None):
  """Use the same nozzle and wind keys, including every original rejection."""
  if primary is None:
    with (COVERAGE/'full_plumes_v1.csv').open(encoding='utf-8') as stream:
      primary = list(csv.DictReader(stream))
    ####
  ####
  ledger = {r['case_id']: r for r in primary if r['route'] != 'free'}
  march = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True).march
  for group in grouped_sources(march):
    work = []
    for suite, _, base in group:
      if base.case_id+'-still' not in ledger:
        continue
      ####
      entries = []
      winds = ((0., 'still'), (1., 'light'), (5., 'breeze'), (50., 'wind'))
      for speed, suffix in (winds if suite == 'reservoir' else winds[::3]):
        name = base.case_id+'-'+suffix
        case = base.model_copy(update={'case_id': name, 'wind_mps': (0., speed, 0.)})
        row = ledger.pop(name)
        if (canonical_digest(case) != row['source_digest_sha256'] or case.profile is None
            or (case.profile.nodes, case.tail_stations) != GRIDS[0]):
          raise ValueError('Stale or incompatible primary input '+name)
        ####
        entries.append((case, row['source_digest_sha256'], row['route']))
      ####
      work.append(entries)
    ####
    if work:
      yield work
    ####
  ####
  if ledger:
    raise ValueError('Missing resolution jobs '+repr(sorted(ledger)))
  ####
####


def trial_case(case, family, nodes, stations):
  config = case.with_mixing_resolution(nodes, stations)
  if family == 'aligned':
    return config.with_concentration_edges(LEVELS[1:])
  ####
  if family != 'fixed':
    raise ValueError('Unknown mixed plume grid '+family)
  ####
  return config
####


def _sample(case, digest, core, expected, trials=TRIALS):
  """Vary only the radial discretization and tail spacing at each input."""
  for family, nodes, stations in trials:
    config = trial_case(case, family, nodes, stations)
    primary = (family, nodes, stations) == TRIALS[0]
    common = {
      'case_id': case.case_id, 'source_digest_sha256': digest, 'rings': nodes, 'tail_stations': stations,
      'trial_digest_sha256': canonical_digest(config), 'grid_family': family,
    }
    try:
      flow = _couple(config, core)
    except SweepOverlapError:
      if primary and expected != 'rejected':
        raise
      ####
      yield dict(common, route='rejected')
      continue
    ####
    if primary and flow.core.route != expected:
      raise ValueError('Changed primary solution for '+case.case_id)
    ####
    e, limits = config.extent, _last_extrema(flow)
    if (not flow.end_m or limits is None or flow.audit.maximum_error > 1.e-7
        or limits['max_relative_speed_mps'] > e.relative_speed_mps+1.e-8
        or limits['max_temperature_difference_K'] > e.temperature_difference_K+1.e-8
        or limits['max_exhaust_fraction'] > e.exhaust_fraction+1.e-10):
      raise ValueError('Incomplete refined field at '+config.case_id)
    ####
    inv = spatial_inventory(flow)
    for part in inv.regions:
      if part['part'] not in ('retained', 'minimum'):
        continue
      ####
      row = dict(common, route=flow.core.route, at_least=part.get('minimum', 0.),
                 max_relative_flux_error_bound=max(flow.audit.maximum_error, 1.e-11))
      for k in ('end_m', 'end_drift_m', 'maximum_diameter_m', 'volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
        row[k] = part[k]
      ####
      row['end_x_m'] = part['end_center_m'][0]
      for key, (lo, avg, hi) in part['fields'].items():
        row['min_'+key], row['volume_mean_'+key], row['max_'+key] = lo, avg, hi
      ####
      yield _round(row)
    ####
    del flow, inv
  ####
####


def _batch(group):
  rows = []
  for members in group:
    base = members[0][0]
    core = solve_core(base, discharge(base))
    for case, digest, expected in members:
      if discharge(case) != core.source or base.march != case.march or base.ambient_pressure_Pa != case.ambient_pressure_Pa:
        raise ValueError('Pressure launch changed while varying wind')
      ####
      rows.extend(_sample(case, digest, core, expected))
    ####
    del core
  ####
  return rows
####


def _validate(rows, primary=None):
  """Require all complete primary regions to reproduce the archived inventory."""
  if primary is None:
    with (COVERAGE/'full_regions_v1.csv').open(encoding='utf-8') as stream:
      ref_rows = list(csv.DictReader(stream))
    ####
  else:
    ref_rows = [row for record in primary for row in inventory_rows(record)]
  ####
  baseline = {(r['case_id'], float(r['at_least'] or '0')): r for r in ref_rows
              if r['part'] in ('retained', 'minimum') and r['route'] != 'free'}
  for r in rows:
    if (r['grid_family'], r['rings'], r['tail_stations']) != TRIALS[0] or r['route'] == 'rejected':
      continue
    ####
    ref = baseline.pop((r['case_id'], r['at_least']))
    if r['trial_digest_sha256'] != r['source_digest_sha256'] or r['source_digest_sha256'] != ref['source_digest_sha256']:
      raise ValueError('Wrong primary digest for '+r['case_id'])
    ####
    for key in r.keys() & ref.keys():
      if key not in ('case_id', 'route', 'source_digest_sha256', 'at_least') and float(ref[key]) != r[key]:
        raise ValueError('Failed to reproduce '+key+' for '+r['case_id'])
      ####
    ####
  ####
  if baseline:
    raise ValueError('Did not reproduce all primary records')
  ####
  return csv_text(rows)
####


def attach_checks(records, text):
  """Bind every trial to the exact solver input and the primary region totals.

  Row order per grid follows LEVELS. Each populated vector follows METRICS.
  A null grid means the sweep was withheld, never a zero-sized plume.
  """
  sources = {r['case_id']: r for r in records if r['route'] != 'free'}
  for name, group in groupby(csv.DictReader(io.StringIO(text)), lambda row: row['case_id']):
    if name not in sources:
      raise ValueError('Unexpected or duplicate resolution case '+name)
    ####
    primary = sources.pop(name)
    config = FullPlumeCase.model_validate_json(json.dumps(primary['config']), strict=True)
    source = canonical_digest(config)
    if config.case_id != name or source != primary['source_digest_sha256']:
      raise ValueError('Stale nozzle or atmosphere for '+name)
    ####
    baseline = {r['at_least'] or 0.: r for r in inventory_rows(primary) if r['part'] in ('retained', 'minimum')}
    trials = []
    for grid, sample in groupby(group, lambda r: (r['grid_family'], int(r['rings']), int(r['tail_stations']))):
      if len(trials) >= len(TRIALS) or TRIALS[len(trials)] != grid:
        raise ValueError('Unexpected trial grid at '+name)
      ####
      digest = canonical_digest(trial_case(config, *grid))
      rows = list(sample)
      if any(r['source_digest_sha256'] != source or r['trial_digest_sha256'] != digest for r in rows):
        raise ValueError('Stale resolution or changed input at '+name)
      ####
      if rows[0]['route'] == 'rejected':
        if (len(rows) != 1 or rows[0]['at_least'] or any(rows[0][k] for k in METRICS)
            or (not trials and primary['route'] != 'rejected')):
          raise ValueError('Invalid rejected grid at '+name)
        ####
        trials.append(None)
        continue
      ####
      if tuple(float(r['at_least']) for r in rows) != LEVELS:
        raise ValueError('Incomplete concentration set for '+name)
      ####
      values = []
      for level, row in zip(LEVELS, rows, strict=True):
        vector = [float(row[key]) for key in METRICS]
        if (row['route'] not in ('train', 'matched', 'subsonic', 'bulk') or row['route'] != rows[0]['route']
            or (primary['route'] != 'rejected' and row['route'] != primary['route'])
            or not 0. <= float(row['max_relative_flux_error_bound']) <= 1.e-7
            or not all(isfinite(x) for x in vector) or min(vector[:5]) <= 0.):
          raise ValueError('Invalid resolved region for '+name)
        ####
        if not trials and (row['route'] != primary['route'] or level not in baseline
                           or vector != [baseline[level][key] for key in METRICS]):
          raise ValueError('Wrong primary dimensions or properties for '+name)
        ####
        values.append(vector)
      ####
      trials.append(values)
    ####
    if len(trials) != len(TRIALS):
      raise ValueError('Missing resolution grid at '+name)
    ####
    primary['resolution'] = trials
  ####
  if sources:
    raise ValueError('Missing resolution data for '+next(iter(sources)))
  ####
####


def build(primary=None):
  workers = max(1, min(4, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return _validate([r for group in pool.map(_batch, jobs(primary)) for r in group], primary)
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Check fresh calculations without writing')
  args = parser.parse_args()
  from scripts.coverage_additional import CHECKS, additional

  with (COVERAGE/'full_plumes_v1.csv').open(encoding='utf-8') as stream:
    primary = list(csv.DictReader(stream))
  ####
  _, extra = additional(primary, refresh=True)
  for path, data in ((CHECKS, extra[CHECKS]), (RESULT, build())):
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != data:
        raise SystemExit('Stale mixed-plume checks at '+str(path)+'. Run python3 -m scripts.coverage_resolution')
      ####
    else:
      path.write_text(data, encoding='utf-8', newline='\n')
    ####
  ####
  print('Reproduced the primary and supplemental eight-grid mixing checks.')
####


if __name__ == '__main__':
  main()
####
