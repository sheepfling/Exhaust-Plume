"""Provide the same 3D inspection for size-guide settings outside the fixed-throat gas study.

Read the exact saved guide inputs, including the chosen mixing resolution.
Recompute the field for every supported setting. A rejected turn keeps its
nozzle data and the originating sweep's decision to withhold geometry.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
import os

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products._visual_full import inventory_rows
from exhaust_plume.products.plume_concentration import concentration_regions
from scripts import coverage_gas as gas
from scripts.coverage_density import BOUNDS, DENSITY, density_windows
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE
from scripts.coverage_recovery import LOCATIONS, RECOVERY
from scripts.coverage_resolution import LEVELS, METRICS
from scripts.coverage_sections import SURFACES
from scripts.coverage_sizes import COLUMNS, SOURCE


def guide():
  text = (COVERAGE/'sizes.html').read_text(encoding='utf-8')
  data = json.loads(text.split('id="sizes-data">', 1)[1].split('</script>', 1)[0])
  if data['columns'] != list(COLUMNS) or data['levels'] != list(LEVELS):
    raise ValueError('Size guide schema changed')
  ####
  rows = data['cases']
  if len(rows) != 9732 or len({c['case_id'] for c in rows}) != len(rows):
    raise ValueError('Incomplete or repeated settings in the size guide')
  ####
  return rows
####


def cases():
  rows = [c for c in guide() if not c['gas_case_id']]
  if len(rows) != 1983 or any(c['suite'] == 'gas' for c in rows):
    raise ValueError('Missing size guide controls')
  ####
  return rows
####


def jobs(rows):
  groups = defaultdict(list)
  for row in rows:
    groups[row['source_id']].append(row)
  ####
  for key, group in groups.items():
    members = sorted(group, key=lambda r: r['crosswind_mps'])
    if members[0]['crosswind_mps'] != 0 or len({r['crosswind_mps'] for r in group}) != len(group):
      raise ValueError('Incomplete or repeated wind series for '+key)
    ####
    yield members
  ####
####


def _compare(row, item):
  """Every value in the guide must come from this input, including the 1% tip."""
  name = row['case_id']
  if item['parent'] != name or item['digest'] != row['input_digest_sha256']:
    raise ValueError('Wrong shape or stale input at '+name)
  ####
  if row['status'] == 'rejected':
    if row['route'] != 'rejected' or row['regions'] or item['parts'] or item.get('sections'):
      raise ValueError('Unexpected geometry on a rejected turn')
    ####
    return
  ####
  if (item['route'] != row['route'] or item['stop'] != row['extent_status']
      or item['shock_end_m'] != row['shock_end_m'] or item['complete_cells'] != row['complete_cells']
      or len(item['cycles']) != (row['complete_cells'] or 0)
      or max(item['flux_bound'], *item['state_errors'].values()) > 1.e-7):
    raise ValueError('Unsupported pressure or gas result at '+name)
  ####
  gas._check_pressure(dict(row, minimum_cells=row['decay_minimum_cells'], maximum_cells=row['decay_maximum_cells'],
                           earliest_decay_m=row['decay_earliest_m'], latest_decay_m=row['decay_latest_m']), item['grids'],
                      fine=row.get('conditional_launch', False))
  if row['status'] == 'window':
    q = item['parts'][0]
    if (q['end_m'] != row['window_path_m'] or q['maximum_diameter_m'] != row['window_width_m']
        or item['recovery'] or row['wind_coupled'] or row['regions']):
      raise ValueError('Changed open launch at '+name)
    ####
  elif row['status'] == 'modeled':
    selected = {q['at_least'] or 0.: q for q in item['parts'] if q['part'] in ('retained', 'minimum')}
    for level, vector in zip(LEVELS, row['regions'], strict=True):
      if vector[:len(METRICS)] != [selected[level][k] for k in METRICS]:
        raise ValueError(f'Changed dimensions or gas inventory at {name} for {level}')
      ####
    ####
    if not item['recovery']:
      raise ValueError('Missing recovery thresholds at '+name)
    ####
  else:
    raise ValueError('Unknown guide status at '+name)
  ####
####


def evaluate(members):
  """Solve the same reference launch once for every wind of a given source."""
  checks = []
  core = reference = None
  for row in members:
    cfg = FullPlumeCase.model_validate_json(json.dumps(row['input']), strict=True)
    key = cfg.model_dump(exclude={'case_id', 'wind_mps'})
    item: dict = dict(parent=row['case_id'], digest=canonical_digest(cfg), parts=[], grids=[])
    outlet = discharge(cfg)
    if (cfg.wind_speed != row['crosswind_mps'] or outlet.branch != row['discharge']
        or _round(outlet.mach) != row['exit_mach'] or _round(outlet.speed_mps) != row['exit_speed_mps']):
      raise ValueError('Changed nozzle at '+row['case_id'])
    ####
    if row['status'] != 'rejected':
      if core is None or key != reference:
        core, reference = solve_core(cfg, outlet), key
      ####
      if core.source != outlet:
        raise ValueError('Pressure launch changed with crosswind')
      ####
      flow = _couple(cfg, core)
      record, extra = gas.resolved_record(flow, concentration_regions(flow))
      item.update(route=core.route, stop=flow.stop, shock_end_m=_round(flow.shock_end_m),
                  complete_cells=record['wave_count'], parts=_round(list(inventory_rows(record))),
                  grids=_round(record['radial_checks']), flux_bound=_round(record['peak_flux_error']), **extra)
      del flow, record
    ####
    _compare(row, item)
    checks.append(item)
  ####
  return checks
####


_DETAILS = ('status', 'window_path_m', 'window_width_m', 'uniform_atmosphere_caution',
            'low_temperature_caution', 'grid_family', 'mixed_rings', 'tail_stations', 'input_digest_sha256')
_LAYOUT = (*SOURCE, *_DETAILS)


def _entry(row, values, templates, tables, *, additional=(), launch=()):
  _compare(row, values)
  cases_table, regions, pressure, handoffs, density = tables
  cfg = FullPlumeCase.model_validate_json(json.dumps(row['input']), strict=True)
  if canonical_digest(cfg) != values['digest']:
    raise ValueError('Changed selected resolution for '+row['case_id'])
  ####
  name = cfg.case_id
  data = {k: row[k] for k in (*_LAYOUT, *additional)}
  data.update(case_id=name, source_digest_sha256=values['digest'])
  base = gas._base_input(row['input'])
  if gas._restore(base, data) != row['input'] or name in templates:
    raise ValueError('Non-reproducible or repeated shape '+name)
  ####
  templates[name] = base
  condition = row['source_id']
  design = '-'.join(str(data[k]) for k in ('nozzle', 'area_ratio', 'lip_angle_deg', 'throat_m2'))
  item = dict(values, row=data)
  readings, cells, portions = gas.region_tables(item, row['regions'], regions, handoffs)
  worst = max((c['values'][k] for c in values.get('cycles', ()) for k in gas.BALANCES), default=None)
  trials = []
  for trial, grid in zip(gas._pressure_rows(name, values['grids']), values['grids'], strict=True):
    if launch:
      trial.update(original_case_id=row['original_case_id'], sonic_log_density_drop=row['sonic_log_density_drop'],
                   **{k: grid['sonic'][k] for k in launch})
    ####
    pressure.append(trial)
    trials.append([trial[k] for k in (*gas.COMPARISON, *launch)])
  ####
  windows = []
  if row['route'] == 'free' and not row['crosswind_mps']:
    for landmark, trace in density_windows(cfg):
      density.append(dict(guide_case_id=row['case_id'], **landmark))
      windows.append([[landmark[k] for k in DENSITY], trace, landmark['source_digest_sha256']])
    ####
    if (windows[-1][1] != values['sections'] or windows[-1][2] != values['digest']
        or any(landmark[k] != readings['all'][0][i] for i, k in enumerate(METRICS) if k in landmark)):
      raise ValueError('Inconsistent density history for '+name)
    ####
  ####
  recovery = values.get('recovery')
  gain = max((c['values']['local_total_pressure_excess_bound'] for c in values.get('cycles', ())), default=None)
  errors = values.get('state_errors', {})
  info = dict(guide_case_id=row.get('original_case_id', row['case_id']), **data, maximum_flux_error_bound=values.get('flux_bound'),
              maximum_cell_error_bound=worst, local_total_pressure_excess_bound=gain,
              local_pressure_error_bound=errors.get('relative_pressure'), local_mach_error_bound=errors.get('absolute_mach'),
              local_enthalpy_error_bound=errors.get('relative_total_enthalpy'),
              preview_rim_error_over_width=values.get('plot_error_width'),
              plume_end_m=row['regions'][0][0] if row['regions'] else None)
  for key in ('minimum_cells', 'maximum_cells', 'earliest_decay_m', 'latest_decay_m'):
    info[key] = info.pop('decay_'+key.replace('decay_', ''))
  ####
  for i, label in enumerate(RECOVERY):
    for j, location in enumerate(LOCATIONS):
      info['recovery_'+label+'_'+location] = recovery[i][j] if recovery else None
    ####
  ####
  info['last_supersonic_from_m'] = recovery[-1][0] if recovery else None
  info['last_supersonic_to_m'] = recovery[-1][1] if recovery else None
  cases_table.append(info)
  return {
    'anchor': name, 'existing': row['case_id'], 'design': design, 'condition': condition, 'values': list(data.values()),
    'readings': readings, 'portions': portions, 'cells': cells, 'balance': worst, 'trials': trials,
    'rimError': values.get('plot_error_width'), 'sections': values.get('sections'), 'windows': windows, 'recovery': recovery,
  }
####


def assemble(groups, batches):
  tables = [gas._Table() for _ in range(5)]
  records, templates = [], {}
  for group, results in zip(groups, batches, strict=True):
    for row, values in zip(group, results, strict=True):
      records.append(gas._encode(_entry(row, values, templates, tables)))
    ####
  ####
  files = {COVERAGE/f'shapes_{name}_v1.csv': table.buffer.getvalue()
           for name, table in zip(('cases', 'regions', 'pressure', 'cells', 'density'), tables, strict=True)}
  meta = dict(supplementary=True, surfaces=SURFACES, density=DENSITY, windows=tables[4].count,
              recovery=RECOVERY, locations=LOCATIONS, layout=_LAYOUT, metrics=COLUMNS, bases=templates, levels=LEVELS,
              bounds=BOUNDS, transfers=gas.TRANSFERS, comparison=gas.COMPARISON, cycles=tables[3].count,
              rows=tables[1].count, trials=tables[2].count)
  return {**files, COVERAGE/'shapes.html': gas.viewer(meta, records)}
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  groups = list(jobs(cases()))
  workers = max(1, min(3, int(os.getenv('PLUME_STUDY_WORKERS', '2'))))
  with ProcessPoolExecutor(max_workers=workers) as pool:
    files = assemble(groups, pool.map(evaluate, groups))
  ####
  for path, content in files.items():
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != content:
        raise ValueError('Out-of-date shapes file '+str(path))
      ####
    else:
      path.write_text(content, encoding='utf-8')
    ####
  ####
  print('Verified geometry coverage for 1,983 additional settings.')
####


if __name__ == '__main__':
  main()
####
