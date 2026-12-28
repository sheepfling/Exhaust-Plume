"""Audit each published train from its exported pressure, cell and gas tables.

Follow the whole flow through each section, including the moving annulus
and ingested air. The core alone loses mass. Its individual regions must
also add up to the reported core, including the last eroded tip.
"""

from __future__ import annotations

import argparse
import csv
from itertools import groupby
import json
from math import fsum, isfinite
from operator import itemgetter

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from exhaust_plume.models.shock_train.annular import AnnularSettings, AnnularStop
from scripts import coverage_fine_pressure as fine
from scripts import coverage_sonic_shapes as starts
from scripts.coverage_full import _round
from scripts.coverage_gas import BALANCES, FINE_GRIDS, GRIDS
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_refined import ESTIMATES
from scripts.coverage_resolution import LEVELS, TRIALS, trial_case
from scripts.coverage_shapes import guide
from scripts.export_plume_regions import _records

RESULT = COVERAGE/'train_balance_v1.csv'
SONIC = COVERAGE/'sonic_balance_v1.csv'
# Eight significant digits per exported value. A positive sum carries
# through the worst relative rounding error of its terms. Allow for
# rounding both sides, including the gas enthalpy and the input rates.
CSV_LIMIT = 2.e-7
DECAY = AnnularStop.DECAY.value
SPREAD = ('decay_minimum_cells', 'decay_maximum_cells', 'decay_earliest_m', 'decay_latest_m')
INVENTORY = ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'total_enthalpy_J', 'internal_plus_kinetic_energy_J')


def _relative(value, target):
  if not (isfinite(value) and isfinite(target) and value >= 0. and target >= 0.):
    raise ValueError('Invalid flow or inventory')
  ####
  if target == 0.:
    if value != 0.:
      raise ValueError('Nonzero flux without a source')
    ####
    return 0.
  ####
  return abs(value/target-1.)
####


def _pressure(case, grids, *, conditional=False):
  expected = FINE_GRIDS if conditional else GRIDS
  if ([(int(g['rings']), int(g['step_divisor']), int(g['budget_multiplier'])) for g in grids] != expected or
      any(g['stop'] != DECAY or not 0. <= float(g['maximum_flux_error_bound']) <= 1.e-7 for g in grids)):
    raise ValueError('Missing or unconfirmed pressure trial')
  ####
  count = [int(g['cells']) for g in grids]
  ends = [float(g['coupled_candidate_m']) for g in grids]
  if (case['train_status'] != DECAY or min(count) < 2 or not all(0. < x < float(case['plume_end_m']) for x in ends)
      or (min(count), max(count)) != (int(case['minimum_cells']), int(case['maximum_cells']))
      or (min(ends), max(ends)) != (float(case['earliest_decay_m']), float(case['latest_decay_m']))
      or count[1] != int(case['complete_cells']) or ends[1] != float(case['shock_end_m'])):
    raise ValueError('Inconsistent pressure envelope')
  ####
  return max(float(g['maximum_flux_error_bound']) for g in grids)
####


def _regions(case, cells, regions):
  if (len(regions) != len(cells)+1 or regions[0]['part'] != 'core'
      or any(p['source_digest_sha256'] != case['source_digest_sha256'] or p['route'] != 'train'
             or p['stop'] != 'mixed-to-thresholds' for p in regions)):
    raise ValueError('Incomplete core region inventory')
  ####
  core, parts = regions[0], regions[1:]
  for face, part in zip(cells, parts, strict=True):
    if (part['part'] != 'cell' or any(part[k] != face[k] for k in ('cell', 'start_m', 'end_m')) or
        part['end_x_m'] != face['outlet_x_m'] or part['end_y_m'] != face['outlet_y_m'] or float(part['end_z_m']) != 0.):
      raise ValueError('Cell gas and geometry on different intervals')
    ####
  ####
  if (float(core['start_m']) != 0. or core['end_m'] != case['shock_end_m']
      or any(core[k] != parts[-1][k] for k in ('end_x_m', 'end_y_m', 'end_z_m'))
      or any(float(part[k]) <= 0. for part in parts for k in INVENTORY)):
    raise ValueError('Invalid core interval or inventory')
  ####
  return max(_relative(fsum(float(p[k]) for p in parts), float(core[k])) for k in INVENTORY)
####


def _transfers(case, cells, air_enthalpy):
  """Compare each outlet to the nozzle and *all* air admitted to this point."""
  mass = float(case['exit_mass_flow_kgps'])
  force = float(case['net_thrust_N'])
  power = float(case['exit_energy_W'])
  wind = float(case['crosswind_mps'])
  supply = float(case['reservoir_Pa'])
  previous = 0, 0., float(case['exit_diameter_m']), supply
  weak, core, gain, residual = 0, mass, 0., 0.
  added = []
  native = dict.fromkeys(BALANCES, 0.)
  for i, row in enumerate(cells, 1):
    inlet = (int(row['inlet_station']), float(row['start_m']), float(row['inlet_core_width_m']),
             float(row['reference_inlet_total_pressure_Pa']))
    outlet = (int(row['outlet_station']), float(row['end_m']), float(row['outlet_core_width_m']),
              float(row['reference_outlet_total_pressure_Pa']))
    if (row['source_digest_sha256'] != case['source_digest_sha256'] or int(row['cell']) != i or inlet != previous
        or outlet[0] <= inlet[0] or not outlet[1] > inlet[1] or not 0. <= outlet[2] <= float(row['outlet_width_m'])
        or not 0. < outlet[3] <= inlet[3]):
      raise ValueError(f'Broken pressure-cell handoff at cell {i}')
    ####
    previous = outlet
    peak = float(row['peak_departure'])
    if not isfinite(peak) or peak < 0. or weak >= 2:
      raise ValueError('Invalid pressure departure or continuation after decay')
    ####
    weak = weak+1 if peak <= .01 else 0
    if weak != int(row['weak_count']):
      raise ValueError('Inconsistent weak-cycle count')
    ####
    air = float(row['added_air_kgps'])
    remaining = float(row['outlet_core_kgps'])
    layer = float(row['outlet_mixed_kgps'])
    if (not 0. <= remaining <= core or not air >= 0. or not layer >= 0.
        or (remaining == 0.) != (outlet[2] == 0.) or (remaining == 0.) != (i == len(cells))):
      raise ValueError('Invalid transfer from core to layer')
    ####
    added.append(air)
    core = remaining
    entrained = fsum(added)
    total = float(row['outlet_mass_kgps'])
    residual = max(residual,
                   _relative(total, core+layer),
                   _relative(total, mass+entrained),
                   _relative(float(row['outlet_exhaust_kgps']), mass),
                   _relative(float(row['outlet_axial_N']), force),
                   _relative(float(row['outlet_transverse_N']), entrained*wind),
                   _relative(float(row['outlet_energy_W']), power+entrained*air_enthalpy))
    for key in native:
      value = float(row[key])
      if not 0. <= value <= 1.e-7:
        raise ValueError('Native cell flux outside limit')
      ####
      native[key] = max(native[key], value)
    ####
    excess = float(row['local_total_pressure_excess_bound'])
    if not isfinite(excess) or excess < 0.:
      raise ValueError('Invalid local total pressure diagnostic')
    ####
    gain = max(gain, excess)
  ####
  if (len(cells) != int(case['complete_cells']) or weak != 2 or previous[1] != float(case['shock_end_m'])
      or gain != float(case['local_total_pressure_excess_bound'])
      or max(native.values()) != float(case['maximum_cell_error_bound'])):
    raise ValueError('Missing final decay or inconsistent transfer bounds')
  ####
  if residual > CSV_LIMIT:
    raise ValueError('Serialized fluxes do not balance against the nozzle and added air')
  ####
  return dict(added_air_kgps=fsum(added), **native, csv_flux_error=residual,
              reference_total_pressure_loss=1.-previous[3]/supply, local_total_pressure_excess_bound=gain)
####


def _rows(study, table):
  with (COVERAGE/f'{study}_{table}_v1.csv').open(encoding='utf-8', newline='') as stream:
    yield from csv.DictReader(stream)
  ####
####


def trains(study):
  """Stream the tables together. Reject missing, extra and reordered sections."""
  cases = {}
  for row in _rows(study, 'cases'):
    if row['route'] != 'train':
      continue
    ####
    key = row['case_id']
    if key in cases:
      raise ValueError('Duplicate train '+key)
    ####
    cases[key] = row
  ####
  regions = (r for r in _rows(study, 'regions') if r['part'] == 'cell' or
             (r['part'] == 'core' and r['case_id'] in cases))
  grids = (g for g in _rows(study, 'pressure') if g['case_id'] in cases)
  groups = (groupby(table, itemgetter('case_id')) for table in (_rows(study, 'cells'), regions, grids))
  for name, (a, faces), (b, parts), (c, trials) in zip(cases, *groups, strict=True):
    if name != a or name != b or name != c:
      raise ValueError('Disconnected pressure, region and balance records for '+name)
    ####
    yield cases[name], list(faces), list(parts), list(trials)
  ####
####


def audit(study, entry, case, cells, regions, trials):
  """Check the nominal train and every required alternative pressure run."""
  name = entry['case_id']
  source = case['case_id']
  config = FullPlumeCase.model_validate_json(json.dumps(entry['input']), strict=True)
  settings = config.march
  if (entry['route'] != 'train' or entry['status'] != 'modeled' or case['extent_status'] != 'mixed-to-thresholds'
      or (study == 'gas' and entry['gas_case_id'] != source)
      or (study == 'shapes' and (entry['gas_case_id'] or config.case_id != source))
      or canonical_digest(config) != entry['input_digest_sha256'] or not isinstance(settings, AnnularSettings)
      or settings.rings != 64 or settings.pressure_tolerance != .01 or settings.persistence_cells != 2
      or config.wind_mps != (0., float(case['crosswind_mps']), 0.)
      or any(entry[k] != float(case[k]) for k in ('exit_mass_flow_kgps', 'exit_diameter_m', 'ambient_K', 'net_thrust_N',
                                                 'exit_energy_W', 'complete_cells', 'shock_end_m', 'crosswind_mps'))
      or entry['regions'][0][0] != float(case['plume_end_m'])
      or any(entry['decay_'+k] != float(case[k]) for k in ('minimum_cells', 'maximum_cells'))
      or any(entry['decay_'+k+'_m'] != float(case[k+'_decay_m']) for k in ('earliest', 'latest'))):
    raise ValueError('Pressure train does not match the selected size-guide setting')
  ####
  # Repeated controls carry an independent name and sampling digest.
  if not case.get('existing_case_id') and entry['input_digest_sha256'] != case['source_digest_sha256']:
    raise ValueError('Changed source for the transferred field')
  ####
  air = config.ambient_gas.specific_heat_pressure_JpkgK*config.ambient_temperature_K+.5*config.wind_speed**2
  trial_error = _pressure(case, trials, conditional=study == 'sonic_shapes')
  totals = _transfers(case, cells, air)
  error = _regions(case, cells, regions)
  if error > CSV_LIMIT:
    raise ValueError('Cell inventories do not reconstruct the core')
  ####
  return _round(dict(guide_case_id=name, study=study, case_id=source, source_digest_sha256=case['source_digest_sha256'],
                     guide_input_digest_sha256=entry['input_digest_sha256'], crosswind_mps=config.wind_speed,
                     complete_cells=len(cells), internal_handoffs=len(cells)-1, shock_end_m=entry['shock_end_m'],
                     pressure_trials=len(trials), trial_flux_error_bound=trial_error, **totals,
                     csv_inventory_error=error))
####


def sonic_balances(inputs):
  """Link the conditional inventories to the choked control without promoting its train."""
  controls = {r['case_id']: r for r in inputs if r['train_status'] == 'sonic-exit'}
  pending = {(name, drop) for name in controls for drop in starts.DROPS}
  tables = iter(trains('sonic_shapes'))
  for _, meta, data, item in _records(COVERAGE/'sonic_shapes.html'):
    key, drop = data['original_case_id'], data['sonic_log_density_drop']
    if ((key, drop) not in pending or not meta.get('sonic') or not data['conditional_launch']
        or data['original_input_sha256'] != controls[key]['input_digest_sha256']
        or controls[key]['route'] != 'bulk' or data['route'] not in ('train', 'bulk')):
      raise ValueError('Unidentified sonic control at '+key)
    ####
    pending.remove((key, drop))
    passed = all(t[2] == DECAY for t in item['trials'])
    if (len(item['trials']) != len(FINE_GRIDS) or passed != (data['route'] == 'train')
        or passed != bool(item['cells'])):
      raise ValueError('Conditional pressure decision disagrees with its trials at '+key)
    ####
    if not passed:
      continue
    ####
    seed = starts.refined_start(starts._control(controls[key]), drop)
    cfg = trial_case(seed, *TRIALS[-1])
    case, cells, regions, trials = next(tables, (None, (), (), ()))
    if (not case or data['case_id'] != case['case_id'] or cfg.case_id != case['case_id']
        or key != case['guide_case_id'] or key != case['original_case_id']
        or float(case['sonic_log_density_drop']) != drop or len(cells) != len(item['cells'])
        or len(trials) != len(item['trials'])
        or any(t['original_case_id'] != key or float(t['sonic_log_density_drop']) != drop
               or any(t[k] != ('' if v is None else str(v))
                      for k, v in zip(meta['comparison'], seq, strict=True))
               for t, seq in zip(trials, item['trials'], strict=True))):
      raise ValueError('Disconnected sonic train and source at '+key)
    ####
    entry = dict(data, input=cfg.model_dump(mode='json'), regions=[item['readings']['all'][0]])
    row = audit('sonic_shapes', entry, case, cells, regions, trials)
    yield dict(row, guide_case_id=key, guide_input_digest_sha256=data['original_input_sha256'],
               conditional_launch=True, sonic_log_density_drop=drop, agreement=data['agreement'])
  ####
  if pending or next(tables, None) is not None:
    raise ValueError('Incomplete conditional handoff audit')
  ####
####


def balances(inputs):
  expected = {r['case_id']: r for r in inputs if r['route'] == 'train'}
  for study in ('gas', 'shapes'):
    for case, cells, regions, trials in trains(study):
      key = case.get('existing_case_id') or case.get('guide_case_id') or case['case_id']
      if key not in expected:
        raise ValueError('Repeated or unexpected train '+key)
      ####
      try:
        yield audit(study, expected.pop(key), case, cells, regions, trials)
      except ValueError as exc:
        raise ValueError(f'{key} {exc}') from exc
      ####
    ####
  ####
  if expected:
    raise ValueError('Missing train '+next(iter(expected)))
  ####
####


def reviewed(inputs, checks):
  """Keep every seven-trial candidate visible. Count only the surviving trains in the guide."""
  entries = {r['case_id']: r for r in inputs if r['route'] == 'train'}
  if checks.keys() != entries.keys():
    raise ValueError('Fine verification does not cover all and only the candidate trains')
  ####
  for row in balances(inputs):
    name = row['guide_case_id']
    entry, trials = entries[name], checks[name]
    retained = fine.accepted(trials)
    cfg = FullPlumeCase.model_validate_json(json.dumps(entry['input']), strict=True).with_pressure_checks(extended=True)
    for _, _, _, _, arc, _ in trials:
      if arc is not None and not 0. < arc < entry['regions'][0][0]:
        raise ValueError('Pressure arc outside the plume at '+name)
      ####
    ####
    spread = {key: None for key in SPREAD}
    if retained:
      quantities = (3, 3, 4, 4)
      for key, index, compare in zip(SPREAD, quantities, (min, max, min, max), strict=True):
        spread[key] = compare(entry[key], *(trial[index] for trial in trials))
      ####
    ####
    yield dict(row, **{'guide_'+key: v for key, v in spread.items()},
               **{f'stop_{trial[0]}': trial[2] for trial in trials},
               guide_pressure_trials=row['pressure_trials']+len(trials),
               guide_selected_digest_sha256=canonical_digest(cfg),
               guide_result='train' if retained else 'bulk',
               guide_cells=row['complete_cells'] if retained else None,
               guide_internal_handoffs=row['internal_handoffs'] if retained else None)
  ####
####


def confirm(rows, fine_trials, estimates):
  """Join the ten-trial decision to each published size, including disputed trains."""
  decisions = {row['guide_case_id']: row for row in rows}
  remaining = {(k, n) for k in decisions for n in fine.FINE}
  worst = {k: v['trial_flux_error_bound'] for k, v in decisions.items()}
  for check in fine_trials:
    key, n = check['case_id'], int(check['rings'])
    error = float(check['verification_flux_error_bound'])
    if ((key, n) not in remaining or not 0. <= error <= 1.e-7
        or check['input_digest_sha256'] != decisions[key]['guide_input_digest_sha256']
        or check['stop'] != decisions[key][f'stop_{n}']):
      raise ValueError('Inconsistent fine trial at '+key)
    ####
    remaining.remove((key, n))
    worst[key] = max(worst[key], error)
  ####
  if remaining:
    raise ValueError('Missing fine trial')
  ####
  pending = {(k, level) for k in decisions for level in LEVELS}
  for item in estimates:
    key = item['case_id']
    if key not in decisions:
      if item['fine_pressure'] or item['route'] == 'train':
        raise ValueError('Unverified train at '+key)
      ####
      continue
    ####
    row, level = decisions[key], float(item['at_least'])
    retained = row['guide_result'] == 'train'
    expected = 'ten-trial-decay' if retained else 'lost-on-refinement'
    if ((key, level) not in pending or item['fine_pressure'] != expected or item['route'] != row['guide_result']
        or item['input_digest_sha256'] != row['guide_selected_digest_sha256']
        or item['source_digest_sha256'] != row['guide_selected_digest_sha256']
        or any(item[f'stop_{n}'] != row[f'stop_{n}'] for n in fine.FINE)
        or item['complete_cells'] != (str(row['guide_cells']) if retained else '')
        or item['shock_end_m'] != (str(row['shock_end_m']) if retained else '')
        or any(item[k] != (str(row['guide_'+k]) if retained else '') for k in SPREAD)):
      raise ValueError('Size and cell audit disagree at '+key)
    ####
    pending.remove((key, level))
  ####
  if pending:
    raise ValueError('Missing audited plume size')
  ####
  return [dict(row, guide_trial_flux_error_bound=worst[row['guide_case_id']]) for row in rows]
####


def published(inputs, checks):
  with (fine.OUTPUT.open(encoding='utf-8') as trials, ESTIMATES.open(encoding='utf-8') as sizes):
    return confirm(list(reviewed(inputs, checks)), csv.DictReader(trials), csv.DictReader(sizes))
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  inputs = guide()
  evidence = fine.OUTPUT.read_text(encoding='utf-8')
  checks = fine.bind(inputs, evidence)
  fine.verify_arcs(inputs, evidence)
  rows = published(inputs, checks)
  conditional = list(sonic_balances(inputs))
  for path, data in ((RESULT, csv_text(rows)), (SONIC, csv_text(conditional))):
    if args.check:
      if data != path.read_text(encoding='utf-8'):
        raise ValueError('Stale plume transfer audit '+path.name)
      ####
    else:
      path.write_text(data, encoding='utf-8')
    ####
  ####
  count = sum(r['complete_cells'] for r in conditional)
  print(f'{len(conditional)} conditional sonic trains, {count} cells, {count-len(conditional)} internal transfers')
  cells = sum(r['complete_cells'] for r in rows)
  print(f'{len(rows)} candidate trains, {cells} cells, {cells-len(rows)} internal transfers')
  count = sum(r['guide_result'] == 'train' for r in rows)
  final = sum(r['guide_cells'] or 0 for r in rows)
  print(f'{count} retained trains, {final} cells, {final-count} internal transfers')
  for field in (*BALANCES, 'trial_flux_error_bound', 'guide_trial_flux_error_bound', 'csv_flux_error', 'csv_inventory_error',
                'local_total_pressure_excess_bound'):
    print(f'{field} {max(r[field] for r in rows):.8g}')
  ####
####


if __name__ == '__main__':
  main()
####
