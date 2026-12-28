"""Test gradual inlet relaxation at the failed high-mismatch pressure launches."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import os

from exhaust_plume.models.shock_train.mixed import RampedStart
from scripts import coverage_mixed as mixed, mixed_trials as trials, validate_mixed_extremes as outer
from scripts.coverage_matrix import csv_text

BASE = outer.ROOT.with_name('mixed_ramp_v1')
PROTOCOL = BASE/'protocol.json'
RESULT = BASE/'comparison.json'
TRIALS = BASE/'trials.csv'
STARTUPS = BASE/'repeatability.csv'
SOURCES = BASE/'settings.csv'
REGIONS = BASE/'regions.csv'
TRANSFERS = BASE/'handoffs.csv'


def specification():
  raw = PROTOCOL.read_bytes()
  p = json.loads(raw)
  if (p['schema'] != 'mixed-ramp-v1' or p['production_claim_allowed'] is not False
      or p['steps_per_ring'] != 40 or p['alternate_steps_per_ring'] != 100
      or p['checks'] != ['radial-12', 'radial-32'] or p['relative_endpoint_limit'] != .001
      or set(p['stops']) != {'invalid-volume', 'invalid-wave', 'contact', 'axial-wave', 'iteration-limit'}
      or set(p['parents']) != {'mixed_extremes_v1', 'sonic_extremes_v1', 'inlet_winds_v1'}):
    raise ValueError('Changed pressure startup protocol')
  ####
  for directory, digest in p['parents'].items():
    if sha256((BASE.parent/directory/'protocol.json').read_bytes()).hexdigest() != digest:
      raise ValueError('Changed parent protocol for '+directory)
    ####
  ####
  return dict(p, digest=sha256(raw).hexdigest())
####


def _ramp(source, steps):
  lifted = source.with_mixed_start(1., pressure_ramp_steps_per_ring=steps)
  lifted = lifted.model_copy(update={'case_id': source.case_id})
  reference = source.with_mixed_start(1.).model_dump(exclude={'case_id'})
  reference['march']['pressure_ramp_steps_per_ring'] = steps
  if (not isinstance(lifted.march, RampedStart) or lifted.model_dump(exclude={'case_id'}) != reference):
    raise ValueError('Pressure initialization changed a physical input')
  ####
  return lifted
####


def select(spec, job, previous):
  suite, altitude, source, scale, p = job
  outer._decision(previous, job)
  issues = [r['trial'] for r in previous['trials'] if r['stop'] in spec['stops']]
  if not issues:
    return None
  ####
  if previous['fields'] or previous['status'] == 'conditional':
    raise ValueError('Pressure launch is already supported')
  ####
  lifted = _ramp(source, spec['steps_per_ring'])
  return suite, altitude, lifted, scale, dict(p, digest=spec['digest'], ramp=spec, repeat_after=issues)
####


def parent_jobs():
  return [*outer.launches(), *outer.launches(sonic=True)]
####


def groups(entries=None):
  spec = specification()
  saved = outer.all_studies() if entries is None else entries
  jobs = parent_jobs()
  if list(saved) != [job[2].case_id for job in jobs]:
    raise ValueError('Incomplete high-mismatch screen')
  ####
  return [new for job in jobs if (new := select(spec, job, saved[job[2].case_id])) is not None]
####


def controls(job):
  _, _, source, scale, plan = job
  spec = plan['ramp']
  alternative = _ramp(source, spec['alternate_steps_per_ring'])
  return {k: case for k, case in trials.cases(alternative, plan['atlas'], scale) if k in spec['checks']}
####


def evaluate(job):
  run = outer.evaluate(job)
  repeats = {}
  if 'ramp' in job[-1] and run['status'] == 'conditional':
    repeats = {k: trials.pressure(cfg, job[-1])[0] for k, cfg in controls(job).items()}
  ####
  return run, repeats
####


def _compare(job, study, repeats):
  _, _, source, _, p = job
  if 'ramp' not in p:
    if repeats or 'march_extension' not in p:
      raise ValueError('Missing startup prescription')
    ####
    return []
  ####
  spec = p['ramp']
  inputs = controls(job) if study['status'] in ('conditional', 'startup-sensitive') else {}
  if list(repeats) != list(inputs):
    raise ValueError('Incomplete independent pressure startup controls')
  ####
  first = {r['trial']: r for r in study['trials']}
  comparisons = []
  for key, cfg in inputs.items():
    original = first[key]
    check = mixed.pressure_row(source, key, cfg, repeats[key], p)
    if (original['input_sha256'] == check['input_sha256'] or original['stop'] != trials.DECAY
        or original['caution'] is not False or check['rings'] != original['rings']):
      raise ValueError('Invalid comparison of inlet starts')
    ####
    change = {}
    for _, wind in mixed.gas.WINDS:
      name = wind+'_decay_m'
      change[wind+'_relative_difference'] = abs(check[name]/original[name]-1.) if check[name] else None
    ####
    same = (check['stop'] == trials.DECAY and check['caution'] is False
            and check['completed_cycles'] == original['completed_cycles']
            and all(v is not None and v <= spec['relative_endpoint_limit'] for v in change.values()))
    comparisons.append(dict(**check, **change, first_input_sha256=original['input_sha256'],
                            first_count=original['completed_cycles'], first_still_m=original['still_decay_m'],
                            first_wind_m=original['wind_decay_m'], repeatable=same))
  ####
  return comparisons
####


def pack(job, result, regions, transfers):
  run, controls_raw = result
  gas, ledger = [], []
  record = outer.pack(job, run, [], gas, ledger)
  checks = _compare(job, record, controls_raw)
  if 'restart' in job[-1]:
    from scripts.validate_inlet_restart import compare

    record['prior_checks'] = compare(job[-1]['restart'], job[-1]['history'], record['trials'])
  ####
  if checks and any(not item['repeatable'] for item in checks+record.get('prior_checks', [])):
    record.update(status='startup-sensitive', fields={})
  else:
    regions.extend(gas)
    transfers.extend(ledger)
  ####
  return dict(record, startup_steps_per_ring=job[-1].get('ramp', {}).get('steps_per_ring'),
              repeat_after=job[-1]['repeat_after'], startup_checks=checks, repeat_trials=controls_raw)
####


def _audit(job, entry):
  checks = _compare(job, entry, entry['repeat_trials'])
  plan = job[-1]
  if (checks != entry['startup_checks'] or entry['repeat_after'] != plan['repeat_after']
      or entry['startup_steps_per_ring'] != plan.get('ramp', {}).get('steps_per_ring')):
    raise ValueError('Changed pressure ramp controls')
  ####
  if 'restart' in plan:
    from scripts.validate_inlet_restart import compare

    prior = compare(plan['restart'], plan['history'], entry['trials'])
    if prior != entry['prior_checks']:
      raise ValueError('Changed earlier pressure comparisons')
    ####
    if checks:
      checks = checks+prior
    ####
  ####
  if 'march_extension' in plan:
    from scripts.validate_march_budget import check_previous

    check_previous(plan, entry)
  ####
  if entry['status'] == 'startup-sensitive':
    outer._schedule(entry, job)
    if (entry['fields'] or entry['unattempted'] or outer._stop(entry['trials'], plan['extension'])
        or not any(not check['repeatable'] for check in checks)):
      raise ValueError('Missing evidence of pressure startup sensitivity')
    ####
  else:
    outer._decision(entry, job)
    if any(not check['repeatable'] for check in checks):
      raise ValueError('Unrepeatable pressure field')
    ####
  ####
####


def _tables(entries, regions, transfers):
  rows = [r for e in entries.values() for r in e['trials']]
  repeats = [r for e in entries.values() for r in e['startup_checks']]
  overview = [dict(outer.settings(k, e), repeated_after=' '.join(e['repeat_after']),
                   startup_steps_per_ring=e['startup_steps_per_ring'], repeat_trials=len(e['startup_checks']),
                   repeatable=sum(q['repeatable'] for q in e['startup_checks'])) for k, e in entries.items()]

  def header(path):
    return path.read_text(encoding='utf-8').splitlines()[0]
  ####

  control_names = ['still_relative_difference', 'wind_relative_difference', 'first_input_sha256',
                   'first_count', 'first_still_m', 'first_wind_m', 'repeatable']
  return {TRIALS: csv_text(rows), SOURCES: csv_text(overview),
          STARTUPS: csv_text(repeats) if repeats else header(mixed.PRESSURE)+','+','.join(control_names)+'\n',
          REGIONS: regions, TRANSFERS: transfers}
####


def assemble(jobs, results):
  return assemble_startups(BASE, specification()['digest'], groups(), jobs, results)
####


def assemble_startups(folder, digest, expected, jobs, results):
  entries, regions, transfers = {}, [], []
  for job, result in zip(jobs, results, strict=True):
    key = job[2].case_id
    if key in entries:
      raise ValueError('Repeated ramp launch')
    ####
    entry = pack(job, result, regions, transfers)
    _audit(job, entry)
    entries[key] = entry
  ####
  if list(entries) != [j[2].case_id for j in expected]:
    raise ValueError('Missing pressure startups')
  ####
  gas = csv_text(regions) if regions else mixed.REGIONS.read_text(encoding='utf-8').splitlines()[0]+'\n'
  ledger = csv_text(transfers) if transfers else mixed.TRANSFERS.read_text(encoding='utf-8').splitlines()[0]+'\n'
  files = _tables(entries, gas, ledger)
  if any('prior_checks' in e for e in entries.values()):
    files[folder/'earlier.csv'] = csv_text([row for e in entries.values() for row in e['prior_checks']])
  ####
  report = dict(protocol_sha256=digest, production_claim_allowed=False, launches=entries,
                sha256={path.name: sha256(raw.encode()).hexdigest() for path, raw in files.items()})
  files[RESULT] = json.dumps(report, separators=(',', ':'), allow_nan=False)+'\n'
  return {folder/path.name: raw for path, raw in files.items()}
####


def read_study(entries=None):
  return read_startups(BASE, specification()['digest'], groups(entries))
####


def read_startups(folder, digest, jobs):
  raw = json.loads((folder/RESULT.name).read_bytes())
  saved = raw['launches']
  if (raw['production_claim_allowed'] is not False or raw['protocol_sha256'] != digest
      or list(saved) != [job[2].case_id for job in jobs]):
    raise ValueError('Changed pressure ramp study')
  ####
  for job in jobs:
    _audit(job, saved[job[2].case_id])
  ####
  tables = _tables(saved, (folder/REGIONS.name).read_text(encoding='utf-8'),
                   (folder/TRANSFERS.name).read_text(encoding='utf-8'))
  if any('prior_checks' in e for e in saved.values()):
    tables[folder/'earlier.csv'] = csv_text([row for e in saved.values() for row in e['prior_checks']])
  ####
  if (raw['sha256'] != {path.name: sha256(data.encode()).hexdigest() for path, data in tables.items()}
      or any(data.encode() != (folder/path.name).read_bytes() for path, data in tables.items())):
    raise ValueError('Changed pressure ramp tables')
  ####
  return jobs, saved
####


def _evidence(entry):
  return dict(status=entry['status'], trials=entry['trials'], unattempted=entry['unattempted'],
              checks=entry.get('startup_checks', []))
####


def combine(parents, original, repeats, saved, contacts=(), resolved=None):
  """Select one owner of the experimental field and retain every earlier stop."""
  jobs = {j[2].case_id: j for j in parents}
  selected = dict(original)
  resolved = {} if resolved is None else resolved
  extra = {j[2].case_id: j for j in contacts}
  if (len(jobs) != len(parents) or list(jobs) != list(selected) or list(saved) != [j[2].case_id for j in repeats]
      or len(extra) != len(contacts) or list(resolved) != list(extra)
      or not saved.keys() <= original.keys() or not resolved.keys() <= saved.keys()):
    raise ValueError('Missing pressure launch')
  ####
  for job in repeats:
    name = job[2].case_id
    first, later = original[name], saved[name]
    if first['fields'] or not later['repeat_after'] or first['reference'] != later['reference']:
      raise ValueError('Unrelated pressure startup or duplicate field')
    ####
    candidate = resolved.get(name)
    method = 'original'
    if later['status'] == 'conditional':
      method = 'ramp'
      jobs[name] = job
    ####
    if candidate is not None:
      if (method != 'original' or later['fields'] or not candidate['repeat_after']
          or first['reference'] != candidate['reference']):
        raise ValueError('Unrelated two-sided start or duplicate field')
      ####
      if candidate['status'] == 'conditional':
        method = 'contact'
        jobs[name] = extra[name]
      ####
    ####
    current = resolved[name] if method == 'contact' else later if method == 'ramp' else first
    selected[name] = dict(current, startup=dict(
      used=method != 'original', selected=method, steps_per_ring=later['startup_steps_per_ring'],
      alternate_steps_per_ring=job[-1]['ramp']['alternate_steps_per_ring'],
      original=_evidence(first), ramp=_evidence(later), contact=_evidence(candidate) if candidate else None))
  ####
  return list(jobs.values()), selected
####


def available():
  original = outer.all_studies()
  return combine(parent_jobs(), original, *read_study(original))
####


def build():
  return solve(groups(), assemble)
####


def solve(jobs, assemble_study):
  workers = min(6, max(1, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    return assemble_study(jobs, map(evaluate, jobs))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble_study(jobs, pool.map(evaluate, jobs))
  ####
####


def write_study(files, check):
  for file, content in files.items():
    if check:
      if file.read_text(encoding='utf-8') != content:
        raise ValueError('Stale pressure ramp product '+file.name)
      ####
    else:
      file.write_text(content, encoding='utf-8')
    ####
    print('Checked', file.name)
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Re-run every selected pressure trial')
  args = parser.parse_args()
  write_study(build(), args.check)
####


if __name__ == '__main__':
  main()
####
