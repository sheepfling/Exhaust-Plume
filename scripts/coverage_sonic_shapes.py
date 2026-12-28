"""Explore pressure waves after a choked opening across the entire size guide.

Keep each original pressure-adjustment estimate. For the identical source
and wind, compare three assumed starts on ten pressure trials apiece.
Only report a cross-start decay range when all 30 trials reach decay.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
import os

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_source import FullPlumeCase, RadialMixing, discharge
from exhaust_plume.products._visual_full import inventory_rows
from scripts import coverage_gas as gas, coverage_shapes as shapes
from scripts.coverage_density import BOUNDS
from scripts.coverage_full import PRESSURE_KEYS as ORIGINAL_KEYS, _round
from scripts.coverage_matrix import COVERAGE
from scripts.coverage_recovery import LOCATIONS, RECOVERY
from scripts.coverage_resolution import LEVELS, TRIALS, trial_case
from scripts.coverage_sections import SURFACES
from scripts.coverage_sizes import COLUMNS
from scripts.coverage_sonic import DROPS, PRIMARY, sonic_case

PRESSURE_KEYS = (*ORIGINAL_KEYS, 384, 512, 1024)
DECAY = 'pressure-oscillation-decayed'
LAUNCH = ('interface_m', 'interface_min_axial_mach', 'maximum_local_stagnation_excess', 'maximum_cycle_stagnation_change')
EXTRA = ('original_case_id', 'original_input_sha256', 'sonic_log_density_drop', 'conditional_launch',
         'decayed_trials', 'decayed_starts', 'agreement', 'all_minimum_cells', 'all_maximum_cells',
         'all_earliest_decay_m', 'all_latest_decay_m', 'bulk_path_m', 'bulk_width_m', 'bulk_volume_m3',
         'bulk_ten_percent_path_m', 'bulk_ten_percent_width_m', 'bulk_ten_percent_volume_m3')


def cases(inputs=None):
  rows = [r for r in (shapes.guide() if inputs is None else inputs) if r['train_status'] == 'sonic-exit']
  if (len(rows) != 376 or sum(r['suite'] != 'gas' for r in rows) != 130
      or any(r['status'] != 'modeled' or r['route'] != 'bulk' or r['discharge'] != 'sonic' for r in rows)):
    raise ValueError('Incomplete set of sonic controls')
  ####
  return sorted(rows, key=lambda r: (r['source_id'], r['crosswind_mps']))
####


def _control(row):
  cfg = FullPlumeCase.model_validate_json(json.dumps(row['input']), strict=True)
  if (canonical_digest(cfg) != row['input_digest_sha256'] or not cfg.profile
      or cfg.wind_speed != row['crosswind_mps'] or row['train_status'] != 'sonic-exit' or row['route'] != 'bulk'):
    raise ValueError('Expected a choked starting point at '+row['case_id'])
  ####
  uniform = RadialMixing(rim_fraction=cfg.profile.rim_fraction, local_limits=cfg.profile.local_limits)
  fixed = cfg.model_copy(update={'profile': uniform, 'tail_stations': TRIALS[0][2], 'case_id': row['case_id']})
  aligned = trial_case(fixed, *TRIALS[-1]).model_copy(update={'case_id': cfg.case_id})
  if aligned != cfg:
    raise ValueError('Unexpected mixing grid at '+row['case_id'])
  ####
  return fixed
####


def _resolve(row, seed, core):
  name = trial_case(seed, *TRIALS[-1]).case_id
  cfg, record, checks, extra = gas._point(seed.model_copy(update={'case_id': name}), core)
  if (core.route not in ('train', 'bulk') or record['route'] != core.route or record['stop'] != 'mixed-to-thresholds'
      or len(checks) != 3 or not all(checks) or len(core.grids) != len(PRESSURE_KEYS)):
    raise ValueError('Incomplete sonic-start study at '+name)
  ####
  for grid in record['radial_checks']:
    grid['maximum_flux_error'] = max(grid['maximum_flux_error'], 1.e-11)
    sonic = grid['sonic']
    sonic['maximum_local_stagnation_excess'] = max(sonic['maximum_local_stagnation_excess'], 1.e-11)
    if not sonic['interface_m'] or sonic['interface_min_axial_mach'] <= 1.:
      raise ValueError('Singular start at '+name)
    ####
  ####
  bound = record['decay_range'] or {}
  item = dict(parent=cfg.case_id, digest=canonical_digest(cfg), fixed_digest=canonical_digest(seed),
              route=core.route, stop=record['stop'], train_status=core.stop,
              shock_end_m=_round(record['shock_end_m']), complete_cells=record['wave_count'],
              decay_minimum_cells=bound.get('minimum_cells'), decay_maximum_cells=bound.get('maximum_cells'),
              decay_earliest_m=_round(bound.get('earliest_m')), decay_latest_m=_round(bound.get('latest_m')),
              parts=_round(list(inventory_rows(record))), grids=_round(record['radial_checks']),
              flux_bound=_round(record['peak_flux_error']), large=record['uniform_atmosphere_caution'],
              cold=record['ranges']['temperature_K'][0] < 100., **extra)
  vectors = gas.region_vectors(item['parts'], item['measures'], row)
  if core.route == 'bulk' and vectors != row['regions']:
    raise ValueError('An unresolved launch changed its bulk control at '+name)
  ####
  return item
####


def refined_start(base, drop):
  """Keep the original seven trials and require decay at 384, 512 and 1024 rings too."""
  return sonic_case(base, drop).with_pressure_checks(extended=True)
####


def evaluate(job):
  """Use a common audited reference for every wind at the same source and start."""
  group, drop = job
  seed = refined_start(_control(group[0]), drop)
  core = solve_core(seed, discharge(seed))
  result = []
  for row in group:
    trial = refined_start(_control(row), drop)
    if (trial.model_dump(exclude={'case_id', 'wind_mps'}) != seed.model_dump(exclude={'case_id', 'wind_mps'})
        or discharge(trial) != core.source):
      raise ValueError('Incompatible starting point at '+row['case_id'])
    ####
    result.append(_resolve(row, trial, core))
  ####
  return result
####


def jobs(groups):
  for group in groups:
    for drop in DROPS:
      yield group, drop
    ####
  ####
####


def _agreement(variants):
  checks = [g for variant in variants for g in variant['grids']]
  by_start = [sum(g['stop'] == DECAY for g in v['grids']) for v in variants]
  n = len(PRESSURE_KEYS)
  if (len(variants) != len(DROPS) or any(len(v['grids']) != n for v in variants)
      or any((v['route'] == 'train') != (count == n) for v, count in zip(variants, by_start, strict=True))):
    raise ValueError('Incomplete set of sonic trials')
  ####
  complete = by_start.count(n) == len(DROPS)
  if complete:
    agreement = 'all-trials'
  elif n in by_start:
    agreement = 'start-dependent'
  elif any(by_start):
    agreement = 'grid-dependent'
  elif all(g['stop'] == 'axial-sonic-limit' for g in checks):
    agreement = 'axial-sonic-limit'
  else:
    agreement = 'unresolved'
  ####
  return dict(decayed_trials=sum(by_start), decayed_starts=by_start.count(n), agreement=agreement,
              all_minimum_cells=min(g['cells'] for g in checks) if complete else None,
              all_maximum_cells=max(g['cells'] for g in checks) if complete else None,
              all_earliest_decay_m=min(g['coupled_candidate_m'] for g in checks) if complete else None,
              all_latest_decay_m=max(g['coupled_candidate_m'] for g in checks) if complete else None)
####


def _compare(variants, record, original):
  """The aligned alternative must recover the published fixed-grid pressure evidence."""
  def equal(value, name):
    return (float(record[name]) if record[name] else None) == value
  ####

  prior = variants['grids'][:len(ORIGINAL_KEYS)]
  resolved = all(g['stop'] == DECAY for g in prior)
  main = next(g for g in prior if g['rings'] == 64)
  if (record['source_digest_sha256'] != canonical_digest(original) or resolved != (record['route'] == 'train')
      or not equal(main['coupled_candidate_m'] if resolved else None, 'shock_end_m')
      or not equal(main['cells'] if resolved else None, 'complete_cells')
      or (record['route'] == variants['route'] and not equal(variants['measures'][0][0][0], 'plume_end_m'))):
    raise ValueError('Sonic control changed at '+record['case_id'])
  ####
  for key, grid in zip(ORIGINAL_KEYS, prior, strict=True):
    if (record[f'stop_{key}'] != grid['stop'] or int(record[f'cells_{key}']) != grid['cells']
        or not equal(grid['coupled_candidate_m'], f'candidate_shock_end_{key}_m')
        or any(not equal(grid['sonic'][k], f'{k}_{key}') for k in LAUNCH)):
      raise ValueError('Sonic trial changed at '+record['case_id'])
    ####
  ####
####


def _entry(original, drop, variant, evidence, controls, templates, tables):
  start = refined_start(_control(original), drop)
  cfg = trial_case(start, *TRIALS[-1])
  if (canonical_digest(start) != variant['fixed_digest'] or canonical_digest(cfg) != variant['digest']
      or variant['parent'] != cfg.case_id or variant['stop'] != 'mixed-to-thresholds'):
    raise ValueError('Different sonic input or extent at '+cfg.case_id)
  ####
  if original['suite'] != 'gas':
    _compare(variant, controls[start.case_id], sonic_case(_control(original), drop))
  ####
  if any(p['case_id'] != cfg.case_id or p['source_digest_sha256'] != variant['digest'] for p in variant['parts']):
    raise ValueError('Wrong sonic region at '+cfg.case_id)
  ####
  whole, retained = original['regions'][0], original['regions'][LEVELS.index(.1)]
  columns = ('route', 'train_status', 'shock_end_m', 'complete_cells', 'decay_minimum_cells', 'decay_maximum_cells',
             'decay_earliest_m', 'decay_latest_m')
  row: dict = dict(original, case_id=cfg.case_id, input=cfg.model_dump(mode='json'), input_digest_sha256=variant['digest'],
                   source_digest_sha256=variant['digest'], original_case_id=original['case_id'],
                   original_input_sha256=original['input_digest_sha256'], sonic_log_density_drop=drop, conditional_launch=True,
                   uniform_atmosphere_caution=variant['large'], low_temperature_caution=variant['cold'],
                   maximum_core_knudsen=variant['core_knudsen'], bulk_path_m=whole[0], bulk_width_m=whole[1],
                   bulk_volume_m3=whole[2], bulk_ten_percent_path_m=retained[0], bulk_ten_percent_width_m=retained[1],
                   bulk_ten_percent_volume_m3=retained[2], **evidence, **{k: variant[k] for k in columns})
  row['regions'] = gas.region_vectors(variant['parts'], variant['measures'], row)
  if variant['route'] == 'bulk' and row['regions'] != original['regions']:
    raise ValueError('Different bulk estimate at '+cfg.case_id)
  ####
  packed = shapes._entry(row, variant, templates, tables, additional=EXTRA, launch=LAUNCH)
  packed['existing'] = original['case_id'] if drop == PRIMARY else None
  return packed
####


def assemble(groups, results):
  with (COVERAGE/'sonic_v1.csv').open(encoding='utf-8') as stream:
    controls = {r['case_id']: r for r in csv.DictReader(stream)}
  ####
  tables = [gas._Table() for _ in range(5)]
  records, templates, seen = [], {}, set()
  batches = iter(results)
  for group in groups:
    by_drop = [next(batches) for _ in DROPS]
    for original, *variants in zip(group, *by_drop, strict=True):
      if original['case_id'] in seen:
        raise ValueError('Repeated sonic control at '+original['case_id'])
      ####
      seen.add(original['case_id'])
      evidence = _agreement(variants)
      for drop, variant in zip(DROPS, variants, strict=True):
        record = _entry(original, drop, variant, evidence, controls, templates, tables)
        records.append(gas._encode(record))
      ####
    ####
  ####
  if (not seen or next(batches, None) is not None or tables[-1].count
      or tables[2].count != len(PRESSURE_KEYS)*len(records)):
    raise ValueError('Unexpected sonic trial counts')
  ####
  files = {COVERAGE/f'sonic_shapes_{name}_v1.csv': table.buffer.getvalue()
           for name, table in zip(('cases', 'regions', 'pressure', 'cells'), tables[:-1], strict=True)}
  meta = dict(supplementary=True, sonic=True, starts=DROPS, primary=PRIMARY, originals=len(seen), surfaces=SURFACES,
              density=(), windows=0, recovery=RECOVERY, locations=LOCATIONS, layout=(*shapes._LAYOUT, *EXTRA),
              metrics=COLUMNS, bases=templates, levels=LEVELS, bounds=BOUNDS, transfers=gas.TRANSFERS,
              comparison=(*gas.COMPARISON, *LAUNCH), cycles=tables[3].count, rows=tables[1].count, trials=tables[2].count)
  return {**files, COVERAGE/'sonic_shapes.html': gas.viewer(meta, records)}
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  groups = list(shapes.jobs(cases()))
  workers = max(1, min(3, int(os.getenv('PLUME_STUDY_WORKERS', '2'))))
  with ProcessPoolExecutor(max_workers=workers) as pool:
    files = assemble(groups, pool.map(evaluate, jobs(groups)))
  ####
  for path, content in files.items():
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != content:
        raise ValueError('Out-of-date sonic shape file '+str(path))
      ####
    else:
      path.write_text(content, encoding='utf-8')
    ####
  ####
  print(f'Verified three launch assumptions for {len(groups):,} choked sources with all available winds.')
####


if __name__ == '__main__':
  main()
####
