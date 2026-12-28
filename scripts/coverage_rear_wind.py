"""Connect ground winds to the forward reporting limits for both nozzle pressure treatments."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import io
import json
from math import isclose
from pathlib import Path

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.forward_limits import forward_limits
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts import coverage_opposing_limits as direct, coverage_signed_inlets as signed
from scripts import coverage_vehicle as vehicle, coverage_wind_sizes as sizes
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.digitize_nasa_tm_84521_series import _save

REPORT = COVERAGE/'rear_wind.html'
LIMITS = COVERAGE/'rear_wind_v1.csv'
TRIALS = COVERAGE/'rear_wind_trials_v1.csv'
TEMPLATE = Path(__file__).with_suffix('.html')
WINDS = direct.wind.SPEEDS
FRACTIONS = tuple(round(f*100) for f in direct.CUTS)


def _conditional_limits(key, model, case, rows):
  """Test each of the original conditional pressure coordinates against disk transport on its own grid."""
  trials = []
  primary = None
  if (len(rows) != (15 if model == 'extended' else 10)
      or len({r['trial'] for r in rows}) != len(rows)):
    raise ValueError('Incomplete pressure history at '+key)
  ####
  for row in rows:
    n, x = int(row['rings']), float(row['reference_decay_m'])
    if (row['setting'] != key or row['inlet'] != model or row['production_allowed'] != 'no'
        or int(row['completed_cycles']) < 1 or x <= 0.):
      raise ValueError('Changed pressure history at '+key)
    ####
    cfg = case.model_copy(update={'march': case.march.model_copy(update={'rings': n}), 'verification_rings': ()})
    limit = forward_limits(cfg, x)
    for speed in WINDS:
      if (speed < limit.transfer_mps) != bool(row[f'against_{speed:g}_across_0_m']):
        raise ValueError('Conditional pressure cut disagrees at '+key)
      ####
    ####
    bracket = direct.pressure_bracket(key, cfg, n, x, limit)
    if row['trial'] == signed.inlet.PRIMARY:
      if n != case.march.rings:
        raise ValueError('Unexpected primary resolution at '+key)
      ####
      primary = limit
    ####
    trials.append(dict(setting=key, inlet=model, trial=row['trial'], input_sha256=row['input_sha256'],
                       parent_sha256=canonical_digest(case), rings=n, reference_cells=int(row['completed_cycles']),
                       reference_decay_m=x, impulse_mps=limit.impulse_mps, opposing_limit_mps=limit.transfer_mps,
                       lower_probe_decay_m=bracket[0], upper_probe_decay_m=bracket[1], production_claim_allowed=False))
  ####
  if primary is None:
    raise ValueError('Missing conditional reference at '+key)
  ####
  return primary, trials
####


def _controls(mode):
  page, table, _ = vehicle._paths(mode)
  raw = page.read_text(encoding='utf-8').split('id="payload">', 1)[1].split('</script>', 1)[0]
  data = json.loads(raw)
  if (data['guide'] != mode or len(data['cases']) != 441 or data['production_claim_allowed'] is not False
      or sha256(table.read_bytes()).hexdigest() != data['sha256'][vehicle.sweep.CARDINALS]):
    raise ValueError('Different moving-nozzle guide')
  ####
  return data['cases']
####


def _additional(groups):
  """Add a conditional inlet only where the combined study actually replaced a bulk result."""
  rows = defaultdict(list)
  for r in sizes._read(signed.PRESSURE):
    rows[r['setting']].append(r)
  ####
  cases = direct._read(signed.CASES)
  gas = direct._read(signed.REGIONS)
  for key, item in groups.items():
    model = item['model']
    if model == 'standard':
      continue
    ####
    case = FullPlumeCase.model_validate_json(json.dumps(item['input']), strict=True)
    limit, trials = _conditional_limits(key, model, case, rows[key])
    summary, checked = direct.check_boundaries(key, case, 'train', limit, trials, cases[key], gas[key])
    yield summary, checked
  ####
####


def _with_speeds(base, source, model):
  if (base['parent_sha256'] != source['input_sha256'] or base['pressure'] != source['pressure']
      or base['production_claim_allowed'] not in (False, 'False') or float(base['minimum_speed_ratio']) != 1.):
    raise ValueError('Different still air source at '+base['setting'])
  ####
  row = {k: source[k] for k in (*sizes.SOURCE, 'inlet')}
  row.update(base)
  row['combined'] = model == source['inlet']
  row['vehicle_mps'] = vehicle.VEHICLE
  # Add the vehicle speed to a direct opposing speed. No crosswind is present.
  for label in ('exhaust_50', 'exhaust_10', 'exhaust_5', 'exhaust_1', 'all_grids', 'last_grid'):
    relative = base[label+'_limit_mps']
    row['rear_'+label+'_mps'] = vehicle.VEHICLE+float(relative) if relative else None
  ####
  return row
####


def build_tables():
  groups = _controls('combined')
  ref = vehicle._controls()
  rows, tests = [], []
  for r in sizes._read(direct.LIMITS):
    key = r['setting']
    rows.append(_with_speeds(r, ref[key, 'standard', 0.], groups[key]['model']))
  ####
  for summary, checked in _additional(groups):
    key = summary['setting']
    model = groups[key]['model']
    if ref[key, 'standard', 0.]['pressure'] != 'bulk':
      raise ValueError('Replacement of a standard count at '+key)
    ####
    rows.append(_with_speeds(summary, ref[key, model, 0.], model))
    tests.extend(checked)
  ####
  if len(rows) != 552 or len(tests) != 1840:
    raise ValueError('Expected 369 standard and 183 additional settings')
  ####
  return {LIMITS: csv_text(_round(rows)), TRIALS: csv_text(_round(tests))}
####


def _read(text):
  return csv.DictReader(io.StringIO(text))
####


def _verify_limits(tables):
  """Tie each limit to its pressure trials, parent digest and signed wind controls."""
  trials = defaultdict(list)
  for sequence in (sizes._read(direct.TESTS), _read(tables[TRIALS])):
    for t in sequence:
      if (not t['lower_probe_decay_m'] or float(t['lower_probe_decay_m']) <= 0. or t['upper_probe_decay_m']
          or t['production_claim_allowed'] != 'False'):
        raise ValueError('Missing pressure bracket at '+t['setting'])
      ####
      trials[t['setting'], t['parent_sha256']].append(float(t['opposing_limit_mps']))
    ####
  ####
  baseline = direct.read_limits()
  selected = {}
  for r in _read(tables[LIMITS]):
    key, model = r['setting'], r['inlet']
    checks = trials.pop((key, r['parent_sha256']), [])
    expected = 15 if model == 'extended' else 10
    same = baseline[key]['parent_sha256'] == r['parent_sha256']
    if (same != (model == 'standard') or r['production_claim_allowed'] != 'False'
        or (model != 'standard' and (r['combined'] != 'True' or baseline[key]['pressure'] != 'bulk'))
        or (key, model) in selected or int(r['vehicle_mps']) != vehicle.VEHICLE
        or (r['pressure'] == 'train' and len(checks) != expected)
        or bool(checks) != (r['pressure'] == 'train')
        or (checks and (float(r['all_grids_limit_mps']) != min(checks)
                        or float(r['last_grid_limit_mps']) != max(checks)
                        or float(r['transfer_limit_mps']) not in checks))):
      raise ValueError('Invalid pressure decision at '+key)
    ####
    limits = {k: float(v) if v else None for k, v in r.items() if k.endswith('_limit_mps')}
    levels = [limits[f'exhaust_{f}_limit_mps'] for f in FRACTIONS]
    if (not 0. < levels[-1] <= levels[-2] <= levels[1] <= levels[0] < float(r['impulse_mps'])
        or any(not isclose(float(v)-vehicle.VEHICLE, limits[k[5:-4]+'_limit_mps'], abs_tol=1.e-5, rel_tol=2.e-7)
               for k, v in r.items() if k.startswith('rear_') and v)):
      raise ValueError('Invalid ground speeds at '+key)
    ####
    if model == 'standard' and (baseline[key]['pressure'] != r['pressure']
                                or any(baseline[key][k] != v for k, v in limits.items())):
      raise ValueError('Changed standard speed at '+key)
    ####
    selected[key, model] = r
  ####
  if (trials or len(selected) != 552 or len(baseline) != 369
      or Counter(k for (k, _), r in selected.items() if r['combined'] == 'True') != Counter(baseline.keys())):
    raise ValueError('Detached pressure trials or changed speed selection')
  ####
  return selected
####


SAMPLES = ('axial_mps', 'pressure_status', 'status', 'retained_cells', 'shock_end_m', 'retained_m',
           'final_length_m', 'ten_measured_m', 'ten_open', 'ten_length_m', 'ten_maximum_diameter_m',
           'ten_volume_mean_temperature_K', 'ten_volume_mean_pressure_Pa', 'ten_volume_mean_mach',
           'ten_volume_m3', 'ten_gas_mass_kg', 'cold', 'overexpanded', 'scale_caution',
           'decay_earliest_m', 'decay_latest_m', 'pressure_trials', 'censored_pressure_trials', 'input_sha256')
SAMPLE_SPEEDS = (-100, -50, -25, -10, 0, 10, 25, 50, 60, 100, 110)


def _samples(selected, signed_rows):
  """Only directly solved sizes. Do not interpolate at a pressure cut or a high coflow refusal."""
  groups = defaultdict(dict)
  for series in (signed_rows, *(sizes._read(vehicle._paths(mode)[1]) for mode in vehicle.MODES)):
    for r in series:
      pair = r['setting'], r['inlet']
      if pair not in selected or float(r['crosswind_mps']) or r['path'] != 'forward':
        continue
      ####
      v = float(r['axial_mps'])
      limit = selected[pair]
      def read(k):
        raw = r[k]
        if raw in ('True', 'False'):
          return raw == 'True'
        ####
        return raw if k in ('pressure_status', 'status', 'input_sha256') else float(raw) if raw else None
      ####
      values = [read(k) for k in SAMPLES]
      if (groups[pair].setdefault(v, values) != values or r['production_claim_allowed'] != 'False'
          or (v == 0. and r['input_sha256'] != limit['parent_sha256'])
          or bool(r['retained_m']) != (abs(v) < float(limit['impulse_mps']))
          or r['pressure'] != limit['pressure']
          or (v < 0. and (r['ten_open'] == 'True') != (-v >= float(limit['exhaust_10_limit_mps'])))
          or (limit['pressure'] == 'train' and (r['pressure_status'] == 'all-checks')
              != (-v < float(limit['all_grids_limit_mps'])))):
        raise ValueError(f'Changed size or speed limit at {pair} with {v:g} m/s')
      ####
    ####
  ####
  if selected.keys() != groups.keys() or any(sorted(d) != list(SAMPLE_SPEEDS) for d in groups.values()):
    raise ValueError('Missing solved speeds')
  ####
  return {k: [group[v] for v in SAMPLE_SPEEDS] for k, group in groups.items()}
####


def render(tables, *, signed_rows=None):
  selected = _verify_limits(tables)
  tracks = _samples(selected, sizes._read(sizes.OUTPUT) if signed_rows is None else signed_rows)
  settings = {}
  for key, item in _controls('combined').items():
    state = {k: item['source'][k] for k in sizes.SOURCE if k != 'setting'}
    if 'reference' in item:
      window = item['reference']
      if window['route'] != 'free' or window['wind_coupled'] or window['final_length_m'] is not None:
        raise ValueError('Wind response assigned to an expansion window at '+key)
      ####
      state['window'] = dict(status=window['status'], end_m=window['parts'][0]['end_m'],
                             maximum_diameter_m=window['parts'][0]['maximum_diameter_m'])
    ####
    settings[key] = state
  ####
  for (key, model), r in selected.items():
    levels = {k: float(v) if v else None for k, v in r.items() if k.endswith('_limit_mps')}
    fields = dict(inlet=model, impulse_mps=float(r['impulse_mps']), pressure=r['pressure'],
                  samples=tracks[key, model], **levels)
    if model == 'standard':
      settings[key]['standard'] = fields
    else:
      settings[key]['alternative'] = fields
    ####
  ####
  if any(('standard' in v) == ('window' in v) for v in settings.values()):
    raise ValueError('Expected one reference or one control per nozzle and atmosphere')
  ####
  data = dict(settings=settings, columns=SAMPLES, fractions=FRACTIONS, default_vehicle=vehicle.VEHICLE,
              production_claim_allowed=False, sha256={p.name: sha256(t.encode()).hexdigest() for p, t in tables.items()})
  source = TEMPLATE.read_text(encoding='utf-8')
  marker = '/* SPEEDS */'
  if source.count(marker) != 1:
    raise ValueError('Expected one rear wind data marker')
  ####
  payload = json.dumps(data, allow_nan=False, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
  return source.replace(marker, payload)
####


def main(argv=None):
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Recalculate the limits and verify the offline guide')
  args = parser.parse_args(argv)
  tables = build_tables()
  for path, text in {**tables, REPORT: render(tables)}.items():
    _save(path, text, args.check)
    print('Verified' if args.check else 'Wrote', path)
  ####
####


if __name__ == '__main__':
  main()
####
