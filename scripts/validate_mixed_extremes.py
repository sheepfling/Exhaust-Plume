"""Test both supersonic and Mach 1 inlets outside the moderate pressure range."""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from math import isclose
import os

from scripts import coverage_mixed as mixed, mixed_trials as trials
from scripts.coverage_matrix import csv_text

ROOT = trials.DIR.parent/'mixed_extremes_v1'
SONIC = ROOT.with_name('sonic_extremes_v1')
PROTOCOL = ROOT/'protocol.json'
REPORT = ROOT/'comparison.json'
PRESSURE = ROOT/'trials.csv'
SOURCES = ROOT/'settings.csv'
GUARDS = ROOT/'guard_stations.csv'
REGIONS = ROOT/'regions.csv'
TRANSFERS = ROOT/'handoffs.csv'


def _file(path, sonic):
  return SONIC/path.name if sonic else path
####


def plan(*, sonic=False):
  payload = _file(PROTOCOL, sonic).read_bytes()
  spec = json.loads(payload)
  base = trials.protocol()
  expected = ('sonic-extremes-v1', 14) if sonic else ('mixed-extremes-v1', 207)
  if ((spec['schema'], spec['launches']) != expected or spec['base_sha256'] != base['digest']
      or spec['production_claim_allowed'] is not False or spec['screen'] != 2
      or spec['order'][:2] != ['radial-12', 'late'] or len(set(spec['order'])) != 10
      or len(spec['order']) != 10):
    raise ValueError('Invalid settings for the outer pressure range')
  ####
  return dict(base, digest=sha256(payload).hexdigest(), extension=spec)
####


def _supersonic(p):
  spec = p['extension']
  existing = {j[2].case_id for j in mixed.launches(p)}
  both = dict(p, atlas=dict(p['atlas'], ratio=[0., 1.e100], launches=len(existing)+spec['launches']))
  low, high = p['atlas']['ratio']
  for suite, alt, source, scale, _ in mixed.launches(both):
    if source.case_id in existing:
      continue
    ####
    ratio = mixed.discharge(source).pressure_Pa/source.ambient_pressure_Pa
    if not (0. < ratio < low or ratio > high):
      raise ValueError('Inconsistent reference range')
    ####
    yield suite, alt, source, scale, p
  ####
####


def _choked(p):
  """Use the Mach 1 face of the actual nozzle at the same stagnation state."""
  for suite, alt, source in mixed.gas.anchor_cases():
    if source.ambient_knudsen is None or source.ambient_knudsen > source.knudsen_limit:
      continue
    ####
    e = mixed.discharge(source)
    if e.branch == 'sonic' and e.pressure_Pa > p['atlas']['ratio'][1]*source.ambient_pressure_Pa:
      inlet = source.with_mixed_start(1.).model_copy(update={'case_id': source.case_id, 'verification_rings': ()})
      yield suite, alt, inlet, 1., p
    ####
  ####
####


def launches(*, sonic=False):
  """The outside and middle lists partition the same sources by actual exit pressure."""
  p = plan(sonic=sonic)
  spec = p['extension']
  result = list(_choked(p) if sonic else _supersonic(p))
  keys = [(source.case_id, mixed.canonical_digest(source)) for _, _, source, _, _ in result]
  over = sum(mixed.discharge(source).pressure_Pa < source.ambient_pressure_Pa for _, _, source, _, _ in result)
  manifest = json.dumps(sorted(keys), separators=(',', ':')).encode()
  if (len(set(keys)) != spec['launches'] or len(result) != spec['launches']
      or over != spec['overexpanded'] or len(result)-over != spec['underexpanded']
      or sha256(manifest).hexdigest() != spec['source_sha256']):
    raise ValueError('Outer pressure range does not reproduce its registered sources')
  ####
  return result
####


def _stop(rows, spec):
  """The two screening trials are mandatory. Later trials depend on all previous ones."""
  return (len(rows) >= spec['screen']
          and any(r['stop'] != trials.DECAY or r['caution'] is not False for r in rows))
####


def evaluate(job):
  _, _, source, scale, p = job
  spec = p['extension']
  settings = dict(trials.cases(source, p['atlas'], scale))
  measured = {}
  retained = None
  for label in spec['order']:
    config = settings[label]
    row, core = trials.pressure(config, p)
    measured[label] = row
    if label == 'radial-'+str(p['atlas']['field_rings']):
      retained = config, core
    ####
    if _stop(list(measured.values()), spec):
      break
    ####
  ####
  if len(measured) == len(settings):
    # Materialization requires the original declared order, independent
    # of the cheaper execution order used for the screening calculation.
    run = mixed.materialize(job, {k: measured[k] for k in settings}, retained)
  else:
    run = dict(source=source.case_id, digest=mixed.canonical_digest(source), protocol=p['digest'],
               scale=scale, status='screened-out', trials=measured, winds=[])
  ####
  return run
####


def _boundary(source):
  # The area projection at a tilted lip depends on radial resolution.
  # Use the original anchor for selection and each trial for its own exit.
  e = mixed.discharge(source)
  return mixed._round(dict(nozzle=source.family, area_ratio=source.geometry.area_ratio, gamma=source.gas.gamma,
                           exit_to_ambient=e.pressure_Pa/source.ambient_pressure_Pa, exit_mach=e.mach,
                           ambient_Pa=source.ambient_pressure_Pa))
####


def _schedule(study, job):
  _, _, source, scale, p = job
  key = source.case_id
  order = p['extension']['order']
  rows = study['trials']
  settings = dict(trials.cases(source, p['atlas'], scale))
  if (study['scale'] != scale or not 2 <= len(rows) <= len(order) or set(order) != set(settings)
      or [r['trial'] for r in rows] != order[:len(rows)] or study['unattempted'] != order[len(rows):]
      or _stop(rows[:-1], p['extension'])):
    raise ValueError('Invalid order or screening stop at '+key)
  ####
  if study['reference'] != _boundary(source):
    raise ValueError('Changed anchor discharge at '+key)
  ####
  limits = p['controls']
  for r in rows:
    cfg = settings[r['trial']]
    physical = _boundary(cfg)
    if (any(r[k] != v for k, v in physical.items()) or r['input_sha256'] != mixed.canonical_digest(cfg)
        or r['source_id'] != key or r['production_allowed'] != 'no' or r['rings'] != cfg.march.rings):
      raise ValueError('Changed trial or discharge at '+key)
    ####
    paths = [r[tag+'_decay_m'] for _, tag in mixed.gas.WINDS]
    if r['stop'] == trials.DECAY:
      if (not all(v is not None and v > 0. for v in paths) or (r['completed_cycles'] or 0) < limits['persistence']
          or not isinstance(r['caution'], bool)):
        raise ValueError('Unverified pressure end at '+key)
      ####
    elif any(v is not None for v in paths):
      raise ValueError('Pressure endpoint on a failed trial at '+key)
    ####
    if r['reason'] is not None:
      if (r['completed_cycles'] is not None or r['maximum_flux_error'] is not None or r['caution'] is not None
          or r['stop'] != trials._refusal(ValueError(r['reason']))):
        raise ValueError('Unexpected refusal at '+key)
      ####
    elif (r['stop'] not in (trials.DECAY, 'axial-sonic-limit', 'nonphysical-state', 'max-cell-limit', 'step-limit')
          or not isinstance(r['caution'], bool) or not 0. <= r['maximum_flux_error'] <= limits['flux_limit']
          or not 0. <= r['local_enthalpy_error'] <= limits['local_enthalpy_limit']
          or not 0. <= r['stationary_residual'] <= limits['stationarity_limit']):
      raise ValueError('Unverified pressure balance at '+key)
    ####
  ####
  return settings
####


def _decision(study, job):
  settings = _schedule(study, job)
  _, _, source, scale, p = job
  key, rows = source.case_id, study['trials']
  if len(rows) < len(settings):
    if not _stop(rows, p['extension']) or study['fields'] or study['status'] != 'screened-out':
      raise ValueError('Unsupported early stop at '+key)
    ####
  else:
    ordered = {r['trial']: r for r in rows}
    original = dict(study, trials=[ordered[k] for k in settings])
    mixed.check_launch(original, source, scale, p, {str(int(w)): key+'-'+kind for w, kind in mixed.gas.WINDS})
  ####
####


def pack(job, run, pressure, regions, transfers):
  _, _, source, scale, p = job
  order = p['extension']['order']
  if (run['source'] != source.case_id or run['protocol'] != p['digest'] or run['digest'] != mixed.canonical_digest(source)
      or run['scale'] != scale):
    raise ValueError('Unrelated pressure run')
  ####
  if len(run['trials']) == len(order):
    record = mixed.pack(job, run, [], regions, transfers)
    by_label = {r['trial']: r for r in record['trials']}
    rows = [by_label[tag] for tag in order]
    fields = {str(k): v for k, v in record['fields'].items()}
  else:
    if run['winds']:
      raise ValueError('An early stop cannot retain wind results')
    ####
    settings = dict(trials.cases(source, p['atlas'], scale))
    rows = [mixed.pressure_row(source, tag, settings[tag], v, p) for tag, v in run['trials'].items()]
    fields = {}
  ####
  study = dict(scale=scale, status=run['status'], trials=rows, unattempted=order[len(rows):], fields=fields,
               reference=_boundary(source))
  _decision(study, job)
  pressure.extend(rows)
  return study
####


def settings(key, entry):
  """Keep completed pressure cycles distinct from a supported end of the train."""
  sample = entry['reference']
  failed = next((r for r in entry['trials'] if r['stop'] != trials.DECAY or r['caution']), None)
  order = {r['trial']: r for r in entry['trials']}
  reason = None
  if failed:
    reason = 'local-pressure-gain' if failed['caution'] and failed['stop'] == trials.DECAY else failed['stop']
  ####
  decisions = dict(
    source_id=key, nozzle=sample['nozzle'], area_ratio=sample['area_ratio'], ambient_Pa=sample['ambient_Pa'],
    exit_mach=sample['exit_mach'], exit_to_ambient=sample['exit_to_ambient'],
    mismatch='overexpanded' if sample['exit_to_ambient'] < 1. else 'underexpanded',
    scale_D=entry['scale'], status=entry['status'], attempted=len(order), unattempted=len(entry['unattempted']),
    first_issue_trial=failed['trial'] if failed else None, first_issue=reason,
    reached_decay=sum(r['stop'] == trials.DECAY for r in order.values()),
  )
  for label in (*order, *entry['unattempted']):
    decisions[label] = order[label]['stop'] if label in order else 'not-run'
  ####
  for w, tag in mixed.gas.WINDS:
    field = entry['fields'].get(str(int(w)), {})
    for column in ('complete_cells', 'shock_end_m', 'decay_minimum_cells', 'decay_maximum_cells',
                   'decay_earliest_m', 'decay_latest_m', 'input_digest_sha256'):
      decisions[tag+'_'+column] = field.get(column)
    ####
  ####
  return dict(**decisions, production_allowed='no')
####


def first_limits(job, run):
  """Record the last accepted reference disk before each first-cycle sonic stop."""
  source = job[2]
  diameter = mixed.discharge(source).diameter_m
  rows = []
  for label, r in run['trials'].items():
    if r['stop'] != 'axial-sonic-limit' or r['grid']['cells']:
      continue
    ####
    grid = r['grid']
    rows.append(mixed._round(dict(
      source_id=source.case_id, trial=label, input_sha256=r['input_sha256'], rings=grid['rings'],
      transfer_D=r['settings']['mixed_handoff_diameters'], last_station_m=grid['last_station_m'],
      last_station_D=grid['last_station_m']/diameter, minimum_K=grid['minimum_temperature_K'],
      rejected_steps=grid['rejected_steps'], production_allowed='no')))
  ####
  return rows
####


def check_first_limits(job, record):
  source = job[2]
  expected = [r for r in record['trials'] if r['stop'] == 'axial-sonic-limit' and r['completed_cycles'] == 0]
  if not expected and record.get('first_limits') == []:
    return
  ####
  diameter = mixed.discharge(source).diameter_m
  for trial, row in zip(expected, record['first_limits'], strict=True):
    if (row['source_id'] != source.case_id or row['trial'] != trial['trial'] or row['rings'] != trial['rings']
        or row['input_sha256'] != trial['input_sha256'] or row['production_allowed'] != 'no'
        or not 0. < row['minimum_K'] < float('inf') or row['rejected_steps'] < 0
        or row['transfer_D'] != trial['handoff_D'] or not row['transfer_D'] <= row['last_station_D'] < float('inf')
        or not isclose(row['last_station_D']*diameter, row['last_station_m'], rel_tol=1.e-7)):
      raise ValueError('Changed first-cycle sonic stop at '+source.case_id)
    ####
  ####
####


def _tables(entries, regions, transfers):
  rows = [r for record in entries.values() for r in record['trials']]
  overview = [settings(k, v) for k, v in entries.items()]
  files = {PRESSURE: csv_text(rows), SOURCES: csv_text(overview), REGIONS: regions, TRANSFERS: transfers}
  stops = [r for entry in entries.values() for r in entry.get('first_limits', ())]
  if stops:
    files[GUARDS] = csv_text(stops)
  ####
  return files
####


def assemble(jobs, batches, *, sonic=False):
  entries = {}
  regions, transfers = [], []
  for job, run in zip(jobs, batches, strict=True):
    key = job[2].case_id
    if key in entries:
      raise ValueError('Repeated pressure source')
    ####
    entries[key] = pack(job, run, [], regions, transfers)
    if not sonic:
      entries[key]['first_limits'] = first_limits(job, run)
      check_first_limits(job, entries[key])
    ####
  ####
  if list(entries) != [job[2].case_id for job in launches(sonic=sonic)]:
    raise ValueError('Missing or reordered pressure sources')
  ####

  def table(rows, schema):
    return csv_text(rows) if rows else schema.read_text(encoding='utf-8').splitlines()[0]+'\n'
  ####

  files = _tables(entries, table(regions, mixed.REGIONS), table(transfers, mixed.TRANSFERS))
  result = dict(protocol_sha256=plan(sonic=sonic)['digest'], production_claim_allowed=False,
                sha256={p.name: sha256(s.encode()).hexdigest() for p, s in files.items()}, launches=entries)
  files[REPORT] = json.dumps(result, separators=(',', ':'), allow_nan=False)+'\n'
  return {_file(k, sonic): v for k, v in files.items()}
####


def read_study(*, sonic=False):
  saved, p = json.loads(_file(REPORT, sonic).read_bytes()), plan(sonic=sonic)
  entries = saved['launches']
  jobs = launches(sonic=sonic)
  if (saved['production_claim_allowed'] is not False or saved['protocol_sha256'] != p['digest']
      or list(entries) != [j[2].case_id for j in jobs]):
    raise ValueError('Changed pressure screen')
  ####
  for job in jobs:
    _decision(entries[job[2].case_id], job)
    if not sonic:
      check_first_limits(job, entries[job[2].case_id])
    ####
  ####
  files = _tables(entries, _file(REGIONS, sonic).read_text(encoding='utf-8'),
                  _file(TRANSFERS, sonic).read_text(encoding='utf-8'))
  if (saved['sha256'] != {path.name: sha256(data.encode()).hexdigest() for path, data in files.items()}
      or any(data.encode() != _file(path, sonic).read_bytes() for path, data in files.items())):
    raise ValueError('Changed pressure screen tables')
  ####
  return entries
####


def all_studies():
  a, b = read_study(), read_study(sonic=True)
  if a.keys() & b.keys():
    raise ValueError('Shared choked and supersonic launch')
  ####
  return {**a, **b}
####


def available():
  """Select one qualifying field while preserving the earlier pressure attempts."""
  from scripts import validate_march_tail

  return validate_march_tail.available()
####


def _stage(rows):
  """Describe pressure trials alone, independently of the following wind solution."""
  if not rows:
    return None
  ####
  issue = next((i for i, r in enumerate(rows) if r['stop'] != trials.DECAY or r['caution'] is not False), None)
  if not 2 <= len(rows) <= 10 or len(rows) != (10 if issue is None else max(2, issue+1)):
    raise ValueError('Pressure trial history is incomplete or continued after a mandatory stop')
  ####
  if issue is None:
    return 'passed'
  ####
  if issue < 2:
    return 'initial'
  ####
  return 'later' if len(rows) < 10 else 'last'
####


def roadmap(groups, estimates, following, *, entries=None):
  """Compare outer and primary solutions without changing either count."""
  if entries is None:
    _, entries = available()
  ####
  index, points = {g['id']: g for g in groups}, {p['case_id']: p for p in estimates}
  controls = {r['guide_id']: r['source'] for r in following}
  for group in groups:
    group.update(outer_attempts=0, outer_trials=0, outer_outputs=0, outer_cells=0, outer_from_bulk=0,
                 ramp_attempts=0, ramp_trials=0, ramp_repeats=0, ramp_outputs=0,
                 contact_attempts=0, contact_trials=0, contact_repeats=0, contact_outputs=0,
                 march_tail_attempts=0, march_tail_trials=0, march_tail_repeats=0, march_tail_outputs=0,
                 extended_march_attempts=0, extended_march_trials=0, extended_march_repeats=0, extended_march_outputs=0,
                 outer_restart_attempts=0, outer_restart_trials=0, outer_restart_repeats=0,
                 outer_restart_checks=0, outer_restart_outputs=0)
  ####
  records = []
  for key, entry in entries.items():
    report = settings(key, entry)
    startup = entry.get('startup')
    method = startup['selected'] if startup else 'original'
    march = entry.get('budget')
    more = march['trials'] if march else []
    confirmations = march['checks'] if march else []
    extended = bool(march and march['used'])
    tail = entry.get('march_tail') or {}
    restart = entry.get('restart') or {}
    resumed = bool(restart.get('used'))
    first = (startup['original'] if startup else march['previous'] if march else entry)['trials']
    ramp = startup['ramp'] if startup else None
    contact = startup['contact'] if startup else None
    retry = ramp['trials'] if ramp else []
    repeated = ramp['checks'] if ramp else []
    final = contact['trials'] if contact else []
    checks = contact['checks'] if contact else []
    for speed, tag in mixed.gas.WINDS:
      ref = points[key+'-'+tag]
      current = entry['fields'].get(str(int(speed)))
      if (ref['source_id'] != key or ref['status'] != 'modeled' or ref['route'] not in ('bulk', 'train')
          or ref['crosswind_mps'] != speed or ref['discharge'] != ('sonic' if report['exit_mach'] == 1. else 'supersonic')
          or ref['nozzle'] != report['nozzle'] or ref['ambient_Pa'] != report['ambient_Pa']
          or ref['area_ratio'] != report['area_ratio'] or ref['gamma'] != 1.4 or ref['reservoir_K'] != 800.
          or controls[key+'-still'] != controls[key+'-wind']
          or ref['shape'] != ('curved' if speed else 'straight')
          or current and mixed.gas._key(current['input']) != mixed.gas._key(ref['input'])):
        raise ValueError('Unrelated pressure control at '+key)
      ####
      group = index[ref['group']]
      group['outer_attempts'] += 1
      group['outer_trials'] += len(first)
      group['ramp_attempts'] += int(bool(retry))
      group['ramp_trials'] += len(retry)
      group['ramp_repeats'] += len(repeated)
      group['ramp_outputs'] += int(method == 'ramp' and bool(current))
      group['contact_attempts'] += int(bool(final))
      group['contact_trials'] += len(final)
      group['contact_repeats'] += len(checks)
      group['contact_outputs'] += int(method == 'contact' and bool(current))
      group['extended_march_attempts'] += int(bool(more))
      group['extended_march_trials'] += len(more)
      group['extended_march_repeats'] += len(confirmations)
      group['extended_march_outputs'] += int(extended and bool(current))
      group['march_tail_attempts'] += int(bool(tail))
      group['march_tail_trials'] += len(tail.get('trials', []))
      group['march_tail_repeats'] += len(tail.get('checks', []))
      group['march_tail_outputs'] += int(bool(tail.get('used') and current))
      group['outer_restart_attempts'] += int(bool(restart))
      group['outer_restart_trials'] += len(restart.get('trials', []))
      group['outer_restart_repeats'] += len(restart.get('checks', []))
      group['outer_restart_checks'] += len(restart.get('prior_checks', []))
      group['outer_restart_outputs'] += int(resumed and bool(current))
      if current:
        group['outer_outputs'] += 1
        group['outer_cells'] += current['complete_cells']
        group['outer_from_bulk'] += int(ref['route'] == 'bulk')
      ####
      records.append(dict(group=ref['group'], key=key, wind=tag, source=controls[key+'-'+tag],
                          route=ref['route'], discharge=ref['discharge'], retained=bool(current), ratio=report['exit_to_ambient'],
                          primary_cells=ref['complete_cells'], primary_end_m=ref['shock_end_m'],
                          stop_m=current['shock_end_m'] if current else None, issue_tag=report['first_issue_trial'],
                          cells=current['complete_cells'] if current else None, trial_count=len(entry['trials']),
                          first_issue=report['first_issue'], mismatch=report['mismatch'], direct_count=len(first),
                          direct_stage=_stage(first), ramp_stage=_stage(retry),
                          ramp_count=len(retry), repeat_count=len(repeated), ramp_retained=method == 'ramp' and bool(current),
                          ramp_status=ramp['status'] if ramp else None, contact_status=contact['status'] if contact else None,
                          contact_count=len(final), contact_checks=len(checks), contact_stage=_stage(final),
                          contact_retained=method == 'contact' and bool(current), march_count=len(more),
                          march_checks=len(confirmations), march_stage=_stage(more),
                          march_status=march['status'] if march else None, march_retained=extended and bool(current),
                          restart_count=len(restart.get('trials', [])), restart_checks=len(restart.get('checks', [])),
                          restart_compared=len(restart.get('prior_checks', [])), restart_status=restart.get('status'),
                          restart_retained=resumed and bool(current),
                          tail_count=len(tail.get('trials', [])), tail_checks=len(tail.get('checks', [])),
                          tail_status=tail.get('status'), tail_retained=bool(tail.get('used') and current)))
    ####
  ####
  return records
####


def summary(records):
  totals = Counter(r['first_issue'] for r in records if r['wind'] == 'still' and r['first_issue'])
  sources = [r for r in records if r['wind'] == 'still']
  tests = sum(r['direct_count'] for r in sources)
  retries = [r for r in sources if r['ramp_count']]
  recovered = sum(r['ramp_retained'] for r in retries)
  two_sided = [r for r in retries if r['contact_count']]
  additional = sum(r['contact_retained'] for r in two_sided)
  marches = [r for r in sources if r['march_count']]
  longer = sum(r['march_retained'] for r in marches)
  tails = [r for r in sources if r['tail_count']]
  restarts = [r for r in sources if r['restart_count']]
  supersonic = sum(r['discharge'] == 'supersonic' for r in sources)
  n = len(sources)
  lines = [
    '#### How far outside the moderate pressure range can the calculation continue?',
    '',
    'The [outer pressure study](validation/supplements/mixed_extremes_v1/README.md) covers the other',
    f'{supersonic} supersonic continuum launches that need a pressure adjustment at γ = 1.4 and 800 K.',
    f'The [direct inlet study](validation/supplements/sonic_extremes_v1/README.md) adds {n-supersonic} choked exits.',
    'The actual exit pressure is below ¼ or above 4 times ambient. Each launch has a nominal',
    'and a delayed inlet test. Each subsequent trial requires every earlier check to pass.',
    f'Of {10*n:,} planned trials, {tests:,} ran across [supersonic](validation/supplements/mixed_extremes_v1/settings.csv)',
    'and [choked](validation/supplements/sonic_extremes_v1/settings.csv) controls',
    f'and {10*n-tests:,} remained unattempted. The same pressure solution drives both wind calculations.',
    '',
    'The table counts original attempts once per launch. The two required checks always run.',
    'A stop at trial ten leaves a complete history and no supported pressure train.',
    '',
    '| Exit | Trials run | Failed at 1 or 2 | Failed at 3–9 | Failed at 10 | Passed all ten |',
    '| --- | ---: | ---: | ---: | ---: | ---: |',
  ]
  for mode in ('supersonic', 'sonic'):
    series = [r for r in sources if r['discharge'] == mode]
    steps = Counter(r['direct_stage'] for r in series)
    lines.append(f'| {mode.capitalize()} | {sum(r["direct_count"] for r in series):,} | {steps["initial"]} | '
                 f'{steps["later"]} | {steps["last"]} | {steps["passed"]} |')
  ####
  lines += [
    '',
    'The four outcome columns count launches. A failure at both initial checks counts once.',
    '',
    f'The [startup study](validation/supplements/mixed_ramp_v1/README.md) repeated {len(retries)} inlets after numerical stops.',
    f'It ran {sum(r["ramp_count"] for r in retries):,} more trials and {sum(r["repeat_count"] for r in retries):,} slower starts.',
    f'The forward ramp added {recovered} still-air fields. After a reversing contact,',
    f'the [two-sided iteration](validation/supplements/mixed_contact_v1/README.md) tested {len(two_sided)} of these launches again.',
    f'This required {sum(r["contact_count"] for r in two_sided):,} trials and {sum(r["contact_checks"] for r in two_sided):,} slower starts.',
    f'It added {additional} more still-air fields. Both starts must reproduce the count and endpoints on two grids.',
    'The original attempts stay in the record. Each physical launch has one row per wind.',
    '',
    f'The [longer march](validation/supplements/mixed_march_v1/README.md) repeated {len(marches)} launches',
    f'after a step limit. Of {sum(r["march_count"] for r in marches):,} pressure trials and',
    f'{sum(r["march_checks"] for r in marches):,} slower starts, {longer} launches supplied a new still-air field.',
    'The limit increased from 75,000 to 300,000 accepted steps. The decay test and 64-cycle limit stayed fixed.',
    '',
    f'The [inlet restart](validation/supplements/mixed_restart_v1/README.md) covers {len(restarts)} unresolved launches.',
    f'The run includes {sum(r["restart_count"] for r in restarts)} trials, {sum(r["restart_checks"] for r in restarts)}',
    f'slower starts and {sum(r["restart_compared"] for r in restarts)} comparisons with earlier results.',
    f'{sum(r["restart_retained"] for r in restarts)} more still-air fields qualify.',
    '',
    'The [64-ring continuation](validation/supplements/mixed_march_tail_v1/README.md) repeats',
    f'{len(tails)} launches with a 900,000-step ceiling. Of {sum(r["tail_count"] for r in tails)} pressure trials',
    f'and {sum(r["tail_checks"] for r in tails)} slower starts, {sum(r["tail_retained"] for r in tails)} more',
    'launches have a still-air field. Both previous step limits are checked.',
    '',
    '| Pressure mismatch | Launches | All ten pass | Still fields | Curved fields | From bulk |',
    '| --- | ---: | ---: | ---: | ---: | ---: |',
  ]
  for tag in ('overexpanded', 'underexpanded', 'choked'):
    both = [r for r in records if ('choked' if r['discharge'] == 'sonic' else r['mismatch']) == tag]
    still = [r for r in both if r['wind'] == 'still']
    passed = sum(r['trial_count'] == 10 and not r['first_issue'] for r in still)
    retained = [r for r in both if r['retained']]
    winds = Counter(r['wind'] for r in retained)
    bulk = sum(r['route'] == 'bulk' for r in retained)
    lines.append(f'| {tag.capitalize()} | {len(still)} | {passed} | {winds["still"]} | {winds["wind"]} | {bulk} |')
  ####
  if totals:
    lines += ['', 'First reasons for stopping by launch include '+', '.join(f'{c} `{k}`' for k, c in totals.most_common())+'.']
  ####
  return lines+['', 'These are alternate pressure calculations at existing settings. A stop leaves the physical cell count unknown.', '']
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  parser.add_argument('--sonic', action='store_true', help='Test the Mach 1 boundary at large pressure ratios')
  args = parser.parse_args()
  sonic = args.sonic
  jobs = launches(sonic=sonic)
  workers = max(1, min(6, int(os.environ.get('PLUME_STUDY_WORKERS', '1'))))
  with ProcessPoolExecutor(max_workers=workers) as pool:
    files = assemble(jobs, pool.map(evaluate, jobs), sonic=sonic)
  ####
  for path, content in files.items():
    if args.check:
      if not path.is_file() or path.read_bytes() != content.encode():
        raise SystemExit('Outdated pressure comparison in '+path.name)
      ####
    else:
      path.write_bytes(content.encode())
    ####
  ####
  print(f'Checked {len(jobs)} launches outside the original interval.')
####


if __name__ == '__main__':
  main()
####
