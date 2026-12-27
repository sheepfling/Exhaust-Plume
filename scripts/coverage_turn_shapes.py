"""Compare assumed bend radii wherever unmodified plume sections would overlap.

All results are conditional sensitivities to an entrainment limit. Preserve
the rejected setting separately in the guide. Resolve the same concentration
bands as the other plume shapes and check against the original wind study.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from dataclasses import asdict
import json
import os

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase, RadialMixing
from exhaust_plume.products._visual_full import inventory_rows
from exhaust_plume.products.plume_concentration import concentration_regions
from scripts import coverage_bends as bends, coverage_gas as gas, coverage_shapes as shapes
from scripts.coverage_density import BOUNDS
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE
from scripts.coverage_recovery import LOCATIONS, RECOVERY
from scripts.coverage_resolution import LEVELS, TRIALS, trial_case
from scripts.coverage_sections import SURFACES
from scripts.coverage_sizes import COLUMNS

CHECKS = (TRIALS[0], *TRIALS[-3:])
EXTRA = ('original_case_id', 'original_input_sha256', 'original_result', 'conditional_geometry', 'minimum_bend_radii',
         'limited_intervals', 'extra_path_m', 'last_limited_m', 'minimum_uptake_ratio', 'maximum_turn_ratio', 'upstream_m')


def cases():
  rows = [r for r in shapes.guide() if r['route'] == 'rejected']
  if (not rows or len([r for r in rows if r['suite'] != 'gas']) != 677
      or any(r['status'] != 'rejected' or r['regions'] or not r['crosswind_mps'] for r in rows)):
    raise ValueError('Inconsistent withheld shapes')
  ####
  return sorted(rows, key=lambda r: (r['source_id'], r['crosswind_mps']))
####


def _input(row):
  cfg = FullPlumeCase.model_validate_json(json.dumps(row['input']), strict=True)
  if (cfg.case_id != row['case_id'] or row['input_digest_sha256'] != canonical_digest(cfg)
      or row['route'] != 'rejected' or row['status'] != 'rejected' or not cfg.wind_speed
      or not cfg.profile or cfg.wind_speed != row['crosswind_mps']):
    raise ValueError('Expected a withheld turn at '+row['case_id'])
  ####
  # The guide stores an aligned input for the gas study. Reconstruct the
  # unaligned control, preserving the physical inputs and rim criterion.
  fixed = RadialMixing(rim_fraction=cfg.profile.rim_fraction, local_limits=cfg.profile.local_limits)
  return cfg.model_copy(update={'profile': fixed, 'tail_stations': CHECKS[0][2]})
####


def _solve(base, minimum):
  seed = base.with_bend_limit(minimum)
  checks, measures = [], []
  for family, nodes, count in CHECKS:
    cfg = trial_case(seed, family, nodes, count)
    flow, values = bends._solve(cfg)
    if not flow.bend or not flow.profile:
      raise ValueError('Missing bend or layer at '+cfg.case_id)
    ####
    regions = concentration_regions(flow)
    measures.append(gas._measure(flow, regions))
    checks.append(_round(dict(case_id=cfg.case_id, input_sha256=canonical_digest(cfg), family=family, rings=nodes,
                              tail_stations=count, **values, **{k: v for k, v in asdict(flow.bend).items() if k not in values},
                              maximum_flux_error_bound=max(1.e-11, flow.audit.maximum_error))))
  ####
  record, extra = gas.resolved_record(flow, regions)
  return dict(parent=cfg.case_id, digest=canonical_digest(cfg), route=flow.core.route, stop=flow.stop,
              train_status=flow.core.stop, shock_end_m=_round(flow.shock_end_m), complete_cells=record['wave_count'],
              parts=_round(list(inventory_rows(record))), grids=_round(record['radial_checks']),
              flux_bound=_round(record['peak_flux_error']), measures=measures, sweep=checks,
              large=record['uniform_atmosphere_caution'], cold=record['ranges']['temperature_K'][0] < 100.,
              **extra)
####


def evaluate(row):
  """Repeat three geometry assumptions on four grids at the same nozzle and wind."""
  base = _input(row)
  return [_solve(base, minimum) for minimum in bends.RADII]
####


def _check_reference(row, fixed, reference):
  if reference is None:
    if row['suite'] != 'gas':
      raise ValueError('Missing original bend at '+row['case_id'])
    ####
    return row['extent_status']
  ####
  columns = ('path_m', 'axial_m', 'drift_m', 'diameter_m', 'volume_m3', 'upstream_m', 'minimum_uptake_ratio',
             'maximum_turn_ratio')
  if (row['case_id'] != reference['original_case_id'] or row['input_digest_sha256'] != reference['original_input_sha256']
      or fixed['input_sha256'] != reference['source_digest_sha256']
      or any(float(reference[k+'_161']) != fixed[k] for k in columns)):
    raise ValueError('Fixed bend differs from the wind study at '+row['case_id'])
  ####
  return reference['original_result']
####


def _entry(original, minimum, values, references, templates, tables, grids):
  base = _input(original).with_bend_limit(minimum)
  name = original['case_id']
  checks = values['sweep']
  source = _check_reference(original, checks[0], references.get(base.case_id))
  for trial, measured, sizes in zip(CHECKS, checks, values['measures'], strict=True):
    cfg = trial_case(base, *trial)
    if (measured['case_id'] != cfg.case_id or measured['input_sha256'] != canonical_digest(cfg)
        or (measured['family'], measured['rings'], measured['tail_stations']) != trial
        or measured['minimum_bend_radii'] != minimum or measured['maximum_turn_ratio']*minimum > 1.+1.e-7
        or measured['maximum_flux_error_bound'] > 1.e-7 or not 0. < measured['minimum_uptake_ratio'] <= 1.
        or sizes[0] != [measured[k] for k in ('path_m', 'diameter_m', 'volume_m3')]):
      raise ValueError('Wrong conditional grid at '+name)
    ####
    grids.append(dict(original_case_id=name, original_result=source, conditional_geometry=True, **measured))
  ####
  if (values['route'] != 'subsonic' or values['grids'] or values['cycles'] or values['complete_cells'] != 0
      or values['shock_end_m'] != 0. or values['stop'] != 'mixed-to-thresholds'
      or any(p['minimum_bend_radii'] != minimum or p['case_id'] != cfg.case_id
             or p['source_digest_sha256'] != values['digest'] for p in values['parts'])):
    raise ValueError('Invalid conditional regions at '+name)
  ####
  row: dict = dict(original, case_id=cfg.case_id, input=cfg.model_dump(mode='json'), input_digest_sha256=values['digest'],
             source_digest_sha256=values['digest'], original_case_id=name, original_input_sha256=original['input_digest_sha256'],
             original_result=source, conditional_geometry=True, status='modeled', route=values['route'],
             extent_status=values['stop'], wind_coupled=True, complete_cells=0, shock_end_m=0., train_status=values['train_status'],
             grid_family=measured['family'], mixed_rings=measured['rings'], tail_stations=measured['tail_stations'],
             uniform_atmosphere_caution=values['large'], low_temperature_caution=values['cold'],
             maximum_core_knudsen=values['core_knudsen'], **{k: measured[k] for k in EXTRA if k in measured})
  row['regions'] = gas.region_vectors(values['parts'], values['measures'], row)
  packed = shapes._entry(row, values, templates, tables, additional=EXTRA)
  # Only one variant should answer a link from an unresolved original.
  packed['existing'] = name if minimum == bends.PRIMARY else None
  return packed
####


def assemble(rows, batches):
  with (COVERAGE/'bend_limits_v1.csv').open(encoding='utf-8') as stream:
    references = {r['case_id']: r for r in csv.DictReader(stream)}
  ####
  tables = [gas._Table() for _ in range(5)]
  grids = gas._Table()
  records, templates, seen = [], {}, set()
  for row, variants in zip(rows, batches, strict=True):
    if row['case_id'] in seen:
      raise ValueError('Repeated turn at '+row['case_id'])
    ####
    seen.add(row['case_id'])
    for minimum, values in zip(bends.RADII, variants, strict=True):
      record = _entry(row, minimum, values, references, templates, tables, grids)
      records.append(gas._encode(record))
    ####
  ####
  if not seen or any(t.count for t in tables[2:]) or grids.count != len(records)*len(CHECKS):
    raise ValueError('Unexpected turn measurements')
  ####
  files = {COVERAGE/f'turn_shapes_{label}_v1.csv': table.buffer.getvalue()
           for label, table in zip(('cases', 'regions', 'grids'), (*tables[:2], grids), strict=True)}
  meta = dict(supplementary=True, conditional=True, bends=bends.RADII, primary=bends.PRIMARY, originals=len(seen),
              surfaces=SURFACES, density=(), windows=0, recovery=RECOVERY, locations=LOCATIONS,
              layout=(*shapes._LAYOUT, *EXTRA), metrics=COLUMNS, bases=templates, levels=LEVELS, bounds=BOUNDS,
              transfers=gas.TRANSFERS, comparison=gas.COMPARISON, cycles=0, rows=tables[1].count, trials=0)
  return {**files, COVERAGE/'turn_shapes.html': gas.viewer(meta, records)}
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  rows = cases()
  workers = max(1, min(3, int(os.getenv('PLUME_STUDY_WORKERS', '2'))))
  with ProcessPoolExecutor(max_workers=workers) as pool:
    files = assemble(rows, pool.map(evaluate, rows))
  ####
  for path, content in files.items():
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != content:
        raise ValueError('Out-of-date turn file '+str(path))
      ####
    else:
      path.write_text(content, encoding='utf-8')
    ####
  ####
  print(f'Verified three conditional bends at {len(rows):,} withheld turns.')
####


if __name__ == '__main__':
  main()
####
