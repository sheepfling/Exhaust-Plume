"""Repeat the *coupling* of a qualified experimental inlet with air flowing along the nozzle.

Each pressure field is defined in reference coordinates. Carry one
solution into all four wind conditions and independently check the
two previous controls before retaining additional regions.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import os

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import coupled_decay_distance
from scripts import coverage_coflow as wind, coverage_mixed as mixed, coverage_sonic_face as sonic
from scripts import mixed_trials as trials, validate_mixed_cones as cones, validate_mixed_extremes as outer
from scripts.coverage_full import _round
from scripts.coverage_matrix import csv_text

ROOT = trials.DIR.parent/'inlet_winds_v1'
PROTOCOL = ROOT/'protocol.json'
REPORT = ROOT/'comparison.json'
TABLE = ROOT/'trials.csv'
SIZES = ROOT/'sizes.csv'
REGIONS = ROOT/'regions.csv'
TRANSFERS = ROOT/'handoffs.csv'
WINDS = ((0, 'still'), (50, 'wind'), (0, 'following'), (50, 'oblique'))
PRIMARY = 'radial-32'


def protocol():
  payload = PROTOCOL.read_bytes()
  spec = json.loads(payload)
  if (spec['schema'] != 'inlet-winds-v1' or spec['production_claim_allowed'] is not False
      or set(spec['parents']) != {'mixed_start_v1', 'mixed_cones_v1', 'mixed_extremes_v1',
                                  'sonic_extremes_v1', 'sonic_face_v1'}
      or spec['winds_mps'] != [[50, 0, 0], [50, 50, 0]] or wind.FOLLOWING != 50.):
    raise ValueError('Changed experimental wind study')
  ####
  for name, expected in spec['parents'].items():
    if sha256((ROOT.parent/name/'protocol.json').read_bytes()).hexdigest() != expected:
      raise ValueError('Changed source protocol for '+name)
    ####
  ####
  return sha256(payload).hexdigest()
####


def _cases(job):
  _, _, source, scale, plan = job
  return dict(trials.cases(source, plan['atlas'], scale))
####


def select(primary, label, job, study):
  """Limit the experiment to the two-wind controls in the reference atlas."""
  tag = job[2].case_id
  if tag+'-still' not in primary or study['status'] != 'conditional':
    return None
  ####
  if not all(k in study['fields'] for k in ('0', '50')):
    return None
  ####
  key, baseline = primary[tag+'-still']
  cases = _cases(job)
  old = {r['trial']: r for r in study['trials']}
  if (len(old) != len(study['trials']) or set(old) != set(cases) or len(old) != (15 if label == 'extended' else 10)
      or any(r['source_id'] != tag or r['stop'] != trials.DECAY or r['caution'] is not False
             or r['input_sha256'] != canonical_digest(cases[k]) for k, r in old.items())):
    raise ValueError('Unconfirmed pressure series for '+key)
  ####
  controls = []
  for i, (speed, _) in enumerate(WINDS[:2]):
    point = study['fields'][str(speed)]
    cfg = trials.wind_case(cases[PRIMARY], speed)
    if (cfg.wind_mps != (0., speed, 0.) or point['route'] != 'train'
        or point['input_digest_sha256'] != canonical_digest(cfg) or cfg.model_dump(mode='json') != point['input']
        or wind.gas._key(point['input']) != wind.gas._key(baseline[i]['input'])):
      raise ValueError('Different reference condition for '+key)
    ####
    controls.append(point)
  ####
  return key, label, job, old, controls
####


def groups(study=None):
  protocol()
  if study is None:
    primary = {v[0]['guide_id']: (k, v) for k, v, _ in wind.groups() if v}
  else:
    primary = {v['fields'][0]['guide_id']: (k, v['fields']) for k, v in study.items() if 'fields' in v}
  ####
  sonic_jobs = (g[0] for g in sonic.face.groups(sonic.face.specifications()) if g[1] is None)
  sources = (
    ('mixed', mixed.launches(trials.protocol()), mixed.read_study()['launches']),
    ('sonic', sonic_jobs, sonic.read_study()[0]),
    ('extended', cones.launches(), cones.read_study()['launches']),
    ('outer', *outer.available()),
  )
  seen = set()
  for label, jobs, saved in sources:
    for job in jobs:
      choice = select(primary, label, job, saved[job[2].case_id])
      if choice:
        if choice[0] in seen:
          raise ValueError('Multiple experimental pressure solutions at '+choice[0])
        ####
        seen.add(choice[0])
        yield choice
      ####
    ####
  ####
####


def _paths(cfg, end, row):
  """Use the individual projected lip and the full-precision reference endpoint."""
  values = []
  for i, (speed, _) in enumerate(WINDS):
    case = trials.wind_case(cfg, speed)
    if i >= 2:
      case = case.with_conditions(coflow_mps=wind.FOLLOWING)
    ####
    values.append(_round(coupled_decay_distance(case, case.march.rings, end)))
  ####
  if (values[:2] != [row['still_decay_m'], row['wind_decay_m']]
      or not all(0. < v <= end*(1.+1.e-7) for v in values)):
    raise ValueError('Inconsistent reference distances at '+cfg.case_id)
  ####
  return values[2:]
####


def evaluate(group, *, pressure=None):
  """Allow the registered pressure sweep to supply its actual results during assembly."""
  key, label, job, old, controls = group
  suite, altitude, source, _, plan = job
  cases = _cases(job)
  endpoints = {}
  retained = None
  for tag, cfg in cases.items():
    raw: dict
    if tag == PRIMARY or pressure is None:
      raw, core = trials.pressure(cfg, plan)
      if tag == PRIMARY:
        retained = core
      ####
    else:
      raw = pressure[tag]
    ####
    row = mixed.pressure_row(source, tag, cfg, raw, plan)
    if any(old[tag][k] != v for k, v in row.items()) or row['stop'] != trials.DECAY or row['caution']:
      raise ValueError('Pressure trial does not reproduce at '+key+'/'+tag)
    ####
    endpoints[tag] = raw['grid']['reference_decay_m']
  ####
  if retained is None or retained.route != 'train':
    raise ValueError('Missing 32-ring control at '+key)
  ####
  data = []
  for i, (_, suffix) in enumerate(WINDS):
    cfg = _input(controls, i)
    item = mixed._field(cfg, retained, suite, altitude, source.case_id+'-'+suffix, plan['controls'])
    data.append(item)
  ####
  return dict(key=key, model=label, source=canonical_digest(source), reference=endpoints, data=data)
####


def _input(controls, i):
  point = controls[i % 2]
  if i >= 2:
    return wind.following(point)
  ####
  return mixed.FullPlumeCase.model_validate_json(json.dumps(point['input']), strict=True)
####


def _decisions(group, result):
  key, label, job, old, _ = group
  cases = _cases(job)
  if (result['key'] != key or result['model'] != label or result['source'] != canonical_digest(job[2])
      or set(result['reference']) != set(cases) or len(result['data']) != 4):
    raise ValueError('Wrong source or trials at '+key)
  ####
  rows = []
  for tag, cfg in cases.items():
    end = result['reference'][tag]
    following, oblique = _paths(cfg, end, old[tag])
    rows.append(dict(old[tag], model=label, reference_decay_m=end, following_decay_m=following, oblique_decay_m=oblique))
  ####
  return rows
####


def _handoffs(point, transfers):
  """Match the actual material disks and all four integral balances to each pressure interval."""
  last = None
  pairs = zip(point['cycles'], point['cell_transfers'], transfers, strict=True)
  for i, (cycle, transfer, face) in enumerate(pairs, 1):
    if (face['case_id'] != point['case_id'] or i != face['cell']
        or cycle[0] != face['start_m'] or cycle[1][0] != face['end_m']
        or (i == 1 and (cycle[0] != 0. or face['inlet_station'] != 0))
        or face['outlet_station'] <= face['inlet_station'] or face['end_m'] <= face['start_m']
        or list(transfer) != [face[k] for k in wind.gas.TRANSFERS]
        or cycle[2:] != [face['peak_departure'], face['weak_count']]
        or face['source_digest_sha256'] != point['input_digest_sha256']
        or any(not 0. <= face[k] <= 1.e-8 for k in wind.gas.BALANCES)
        or (last and (last['end_m'] != face['start_m'] or last['outlet_station'] != face['inlet_station']))):
      raise ValueError('Inconsistent pressure handoff for '+point['case_id'])
    ####
    last = face
  ####
  if last is None or last['weak_count'] != 2 or last['end_m'] != point['shock_end_m']:
    raise ValueError('Missing decay at '+point['case_id'])
  ####
####


def pack(group, result, regions, transfers):
  key, label, job, _, controls = group
  decisions = _decisions(group, result)
  fields = []
  status = [item['status'] for item in result['data']]
  if status[:2] != ['conditional', 'conditional'] or any(v not in ('conditional', 'overlap') for v in status):
    raise ValueError('Changed control geometry for '+key)
  ####
  keep = 'overlap' not in status
  for i, ((speed, name), item) in enumerate(zip(WINDS, result['data'], strict=True)):
    if item['status'] == 'overlap':
      continue
    ####
    cfg = _input(controls, i)
    ledgers, faces = [], []
    point: dict = mixed._profile(cfg, item, decisions, job[-1], (speed, name), ledgers, faces)
    original = controls[i % 2]
    point['guide_id'] = original['guide_id']
    if i < 2 and json.loads(json.dumps(point)) != original:
      raise ValueError('Changed experimental control geometry at '+key)
    ####
    if [x[2:] for x in point['cycles']] != [x[2:] for x in original['cycles']]:
      raise ValueError('Wind changed the pressure sequence at '+key)
    ####
    _handoffs(point, faces)
    point.update(coflow_mps=cfg.wind_mps[0], recovery=item['recovery'])
    fields.append(point)
    if i >= 2 and keep:
      for destination, rows in ((regions, ledgers), (transfers, faces)):
        destination.extend(dict(model=label, coflow_mps=wind.FOLLOWING, **row) for row in rows)
      ####
    ####
  ####
  return dict(model=label, status='conditional' if keep else 'overlap', outcomes=status,
              trials=decisions, fields=fields if keep else [])
####


def _tables(series, regions, transfers):
  rows, sizes = [], []
  common = ('source_id', 'model', 'trial', 'rings', 'input_sha256', 'completed_cycles', 'reference_decay_m',
            'still_decay_m', 'wind_decay_m', 'following_decay_m', 'oblique_decay_m', 'stop',
            'maximum_flux_error', 'stationary_residual', 'production_allowed')
  for key, study in series.items():
    rows.extend(dict(setting=key, status=study['status'], **{k: r[k] for k in common}) for r in study['trials'])
    for row in wind._size_rows(key, study['fields']):
      sizes.append(dict(model=study['model'], **row))
    ####
  ####
  return {TABLE: csv_text(rows), SIZES: csv_text(sizes), REGIONS: regions, TRANSFERS: transfers}
####


def assemble(jobs, results):
  series = {}
  regions, transfers = [], []
  for group, result in zip(jobs, results, strict=True):
    if group[0] in series:
      raise ValueError('Duplicate wind comparison')
    ####
    series[group[0]] = pack(group, result, regions, transfers)
  ####
  tables = _tables(series, csv_text(regions), csv_text(transfers))
  report = dict(protocol_sha256=protocol(), production_claim_allowed=False,
                sha256={p.name: sha256(s.encode()).hexdigest() for p, s in tables.items()}, settings=series)
  tables[REPORT] = json.dumps(report, separators=(',', ':'), allow_nan=False)+'\n'
  return tables
####


def _verify(group, study):
  key, label, job, old, controls = group
  status = study['outcomes']
  rows, fields = study['trials'], study['fields']
  keep = study['status'] == 'conditional'
  cases = _cases(job)
  if (study['model'] != label or len(status) != 4 or status[:2] != ['conditional']*2
      or any(v not in ('conditional', 'overlap') for v in status) or keep != ('overlap' not in status)
      or (not keep and study['status'] != 'overlap') or len(fields) != (4 if keep else 0)
      or [r['trial'] for r in rows] != list(cases)):
    raise ValueError('Changed wind selection for '+key)
  ####
  for row in rows:
    tag = row['trial']
    if row['model'] != label or any(row[k] != v for k, v in old[tag].items()):
      raise ValueError('Changed inlet evidence for '+key)
    ####
    if _paths(cases[tag], row['reference_decay_m'], row) != [row['following_decay_m'], row['oblique_decay_m']]:
      raise ValueError('Changed mapped distance for '+key)
    ####
  ####
  for i, point in enumerate(fields):
    case = _input(controls, i)
    base = controls[i % 2]
    paths = [row[WINDS[i][1]+'_decay_m'] for row in rows]
    primary = list(cases).index(PRIMARY)
    if i < 2 and any(point[k] != v for k, v in base.items()):
      raise ValueError('Stale experimental reference for '+key)
    ####
    if (case.model_dump(mode='json') != point['input'] or canonical_digest(case) != point['input_digest_sha256']
        or point['case_id'] != case.case_id or point['coflow_mps'] != case.wind_mps[0]
        or point['crosswind_mps'] != case.wind_mps[1] or point['guide_id'] != base['guide_id']
        or point['train_status'] != trials.DECAY or point['route'] != 'train'
        or point['complete_cells'] != base['complete_cells'] or len(point['cycles']) != point['complete_cells']
        or point['cycles'][0][0] != 0. or any(a[1][0] != b[0] for a, b in zip(point['cycles'], point['cycles'][1:]))
        or any(c[1][0] <= c[0] for c in point['cycles'])
        or [v[3] for v in point['cycles'][-2:]] != [1, 2]
        or [v['nodes'] for v in point['mixing_checks']] != [v['nodes'] for v in base['mixing_checks']]
        or point['shock_end_m'] != paths[primary] or point['cycles'][-1][1][0] != paths[primary]
        or point['decay_earliest_m'] != min(paths) or point['decay_latest_m'] != max(paths)
        or [c[2:] for c in point['cycles']] != [c[2:] for c in base['cycles']]
        or [c[2:] for c in point['cycles']] != [v[:2] for v in point['cell_transfers']]
        or not 0. <= point['cell_error_bound'] <= 1.e-8 or len(point['mixing_checks']) != 3
        or any(not 0. <= r['flux_bound'] <= 1.e-8 for r in point['mixing_checks'])):
      raise ValueError('Inconsistent experimental wind field at '+key)
    ####
  ####
####


def read_study(jobs=None):
  data = json.loads(REPORT.read_bytes())
  series = data['settings']
  if jobs is None:
    jobs = list(groups())
  ####
  if (data['protocol_sha256'] != protocol() or data['production_claim_allowed'] is not False
      or list(series) != [group[0] for group in jobs]):
    raise ValueError('Changed scope of experimental wind coverage')
  ####
  for group in jobs:
    _verify(group, series[group[0]])
  ####
  files = _tables(series, REGIONS.read_text(encoding='utf-8'), TRANSFERS.read_text(encoding='utf-8'))
  if (any(path.read_bytes() != text.encode() for path, text in files.items())
      or data['sha256'] != {path.name: sha256(s.encode()).hexdigest() for path, s in files.items()}):
    raise ValueError('Unbound wind evidence')
  ####
  return series
####


def main():
  ap = argparse.ArgumentParser(description=__doc__)
  ap.add_argument('--check', action='store_true')
  args = ap.parse_args()
  jobs = list(groups())
  with ProcessPoolExecutor(max_workers=int(os.environ.get('PLUME_STUDY_WORKERS', '2'))) as pool:
    files = assemble(jobs, pool.map(evaluate, jobs))
  ####
  for path, content in files.items():
    if args.check:
      if path.read_bytes() != content.encode():
        raise SystemExit('Out of date '+str(path))
      ####
    else:
      path.write_text(content, encoding='utf-8')
    ####
    print(path)
  ####
####


if __name__ == '__main__':
  main()
####
