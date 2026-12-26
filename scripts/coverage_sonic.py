"""Conditional pressure trains after a choked opening in a continuum atmosphere.

Retain the unmodified pressure-adjustment control for each input. Test three
short isentropic launches on the seven pressure trials. All wind cases
start from the same audited core on each grid and launch.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import os

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.models.plume.full_source import ConvergentNozzle, FullPlumeCase, discharge
from exhaust_plume.products._visual_full import full_preview, full_record, inventory_rows, render_full_html
from exhaust_plume.products.full_regions import dimensions, solve_full_plume
from exhaust_plume.products.plume_concentration import concentration_regions
from scripts.coverage_full import FIXTURE, PRESSURE_KEYS, _row, _round, _wind_control, full_cases
from scripts.coverage_matrix import COVERAGE, csv_text

DROPS = (.001, .002, .004)
PRIMARY = .002
EXTRA_RATIOS = tuple(i/5 for i in range(11, 25) if i != 15)


def sources(primary=None):
  """Every original sonic-exit stop plus evenly spaced reservoir ratios from 2 to 5."""
  example = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  if primary is None:
    with (COVERAGE/'full_plumes_v1.csv').open(encoding='utf-8') as stream:
      primary = list(csv.DictReader(stream))
    ####
  ####
  ledger = {r['case_id']: r for r in primary if r.get('train_status') == 'sonic-exit'}
  for suite, height, base in full_cases(example.march):
    if not isinstance(base.geometry, ConvergentNozzle) or base.case_id+'-still' not in ledger:
      continue
    ####
    variants = [(base, True)]
    if base.case_id == 'npr-sonic-2':
      variants.extend((base.model_copy(update={
        'case_id': f'npr-sonic-{ratio:g}', 'total_pressure_Pa': base.ambient_pressure_Pa*ratio,
      }), False) for ratio in EXTRA_RATIOS)
    ####
    for sample, original in variants:
      members = []
      winds = ((0., 'still'), (1., 'light'), (5., 'breeze'), (50., 'wind'))
      for speed, suffix in (winds if suite == 'reservoir' else winds[::3]):
        key = sample.case_id+'-'+suffix
        case = sample.model_copy(update={'case_id': key, 'wind_mps': (0., speed, 0.)})
        if original:
          control = ledger.pop(key)
          if control['source_digest_sha256'] != canonical_digest(case) or control['route'] != 'bulk':
            raise ValueError('Rebuild the original sonic case before comparing '+key)
          ####
        ####
        members.append(case)
      ####
      yield sample.case_id, height, original, tuple(members)
    ####
  ####
  if ledger:
    raise ValueError('Missing sonic cases '+repr(sorted(ledger)))
  ####
####


def sonic_case(base, drop):
  """Retain the primary controls, then independently refine spacing and rings."""
  return base.with_sonic_start(drop).with_pressure_checks()
####


def _case(job):
  (name, height, original, members), drop = job
  primary = sonic_case(members[0], drop)
  core = solve_core(primary, discharge(primary))
  trials = tuple(g.rings if g.step_divisor == 1 else f'{g.rings}_half' for g in core.grids)
  if trials != PRESSURE_KEYS or core.route not in ('train', 'bulk'):
    raise ValueError('Missing grid or unfinished pressure march at '+name)
  ####
  rows, records, plots = [], [], []
  for base in members:
    old = solve_full_plume(base)
    if old.core.route != 'bulk' or old.core.stop != 'sonic-exit' or not old.end_m:
      raise ValueError('Expected a choked unmodified control at '+base.case_id)
    ####
    case = sonic_case(base, drop)
    if discharge(case) != core.source or case.march != primary.march or case.ambient_pressure_Pa != primary.ambient_pressure_Pa:
      raise ValueError('Incompatible common pressure solution at '+case.case_id)
    ####
    flow = _couple(case, core)
    regions = concentration_regions(flow)
    r = full_record(flow, regions=regions)
    limits = r['last_ring_extrema']
    if (not flow.end_m or flow.audit.maximum_error > 1.e-7 or limits is None
        or limits['max_relative_speed_mps'] > case.extent.relative_speed_mps+1.e-8
        or limits['max_exhaust_fraction'] > case.extent.exhaust_fraction+1.e-10
        or limits['max_temperature_difference_K'] > case.extent.temperature_difference_K+1.e-8):
      raise ValueError('Incomplete sonic case '+case.case_id)
    ####
    r['wind_control'] = _wind_control(flow)
    source_id = name+f'-sonic{drop}'
    for check in r['radial_checks']:
      check['maximum_flux_error'] = max(check['maximum_flux_error'], 1.e-11)
      item = check['sonic']
      item['maximum_local_stagnation_excess'] = max(item['maximum_local_stagnation_excess'], 1.e-11)
    ####
    for key in ('mass', 'momentum', 'energy', 'exhaust'):
      r['audit'][key] = max(r['audit'][key], 1.e-11)
    ####
    before = dimensions(old.sections)
    control = dict(base_id=base.case_id, physical_source=name, in_main=original, drop=drop,
                   bulk_end_m=old.end_m, bulk_width_m=before.maximum_diameter_m,
                   bulk_axial_m=before.axial_reach_m, bulk_drift_m=before.crosswind_drift_m)
    row = _row(flow, r, 'sonic', height, source_id, 'sonic')
    row.update(control)
    for grid, check in zip(PRESSURE_KEYS, r['radial_checks'], strict=True):
      row.update({f'{k}_{grid}': v for k, v in check['sonic'].items()})
    ####
    rows.append(_round(row))
    del r['claim_limits']
    config = r.pop('config')
    records.append(dict(_round(r), config=config, source_id=source_id, suite='sonic', height_km=height,
                        sonic_control=_round(control)))
    plots.append(full_preview(flow, regions=regions))
  ####
  return rows, records, plots
####


def jobs():
  for group in sources():
    for drop in DROPS:
      yield group, drop
    ####
  ####
####


def _assemble(results):
  rows, records, plots = [], [], []
  indices = {}
  for variants, group, previews in results:
    rows.extend(variants)
    for record, plot in zip(group, previews, strict=True):
      signature = (plot['geometry'], plot['concentration'], str(plot.get('pressure')), str(plot.get('temperature')))
      if signature not in indices:
        indices[signature] = len(plots)
        plots.append(plot)
      ####
      records.append(dict(record, plot=indices[signature]))
    ####
  ####
  if not records or len({r['case_id'] for r in rows}) != len(records):
    raise ValueError('Empty or duplicate sonic study')
  ####
  inventory = [part for record in records for part in inventory_rows(record)]
  return {
    COVERAGE/'sonic_v1.csv': csv_text(rows),
    COVERAGE/'sonic_regions_v1.csv': csv_text(inventory),
    COVERAGE/'sonic.html': render_full_html(records, plots),
  }
####


def build():
  # Each of the finest marches can hold over eight million ring states.
  workers = max(1, min(2, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return _assemble(pool.map(_case, jobs()))
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Check fresh solves without writing')
  args = parser.parse_args()
  for path, data in build().items():
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != data:
        raise SystemExit(f'{path.name} is stale. Run python3 -m scripts.coverage_sonic')
      ####
    else:
      path.write_text(data, encoding='utf-8', newline='\n')
    ####
  ####
  print('Sonic launch comparisons, region data and offline viewer are synchronized.')
####


if __name__ == '__main__':
  main()
####
