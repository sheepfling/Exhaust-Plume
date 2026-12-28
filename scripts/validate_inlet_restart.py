"""Retry a numerically interrupted inlet with both registered budgets and the two-sided start."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json

from exhaust_plume.models.shock_train.mixed import TwoSidedStart
from scripts import validate_march_budget as march, validate_pressure_ramp as ramp

BASE = march.BASE.with_name('mixed_restart_v1')
PROTOCOL = BASE/'protocol.json'
PRIOR = BASE/'earlier.csv'


def specification():
  raw = PROTOCOL.read_bytes()
  spec = json.loads(raw)
  ext, start = march.specification(), ramp.specification()
  if (spec['schema'] != 'mixed-restart-v1' or spec['production_claim_allowed'] is not False
      or spec['parent_sha256'] != ext['digest'] or spec['step_limit'] != ext['extended_steps']
      or spec['cell_limit'] != ext['cell_limit'] or spec['iteration_limit'] != 60000
      or set(spec['triggers']) != set(start['stops'])
      or spec['control_trials'] != start['checks']
      or any(spec[k] != start[k] for k in ('steps_per_ring', 'alternate_steps_per_ring', 'relative_endpoint_limit'))):
    raise ValueError('Changed inlet restart settings')
  ####
  return dict(spec, digest=sha256(raw).hexdigest(), original_steps=ext['original_steps'])
####


def history(study):
  """The chosen earlier field can still be the initial refusal. Check the last attempt."""
  start, extra = study.get('startup'), study.get('budget')
  if start:
    items = {k: start[k] for k in ('original', 'ramp', 'contact') if start[k] is not None}
  else:
    items = {'original': extra['previous'] if extra else ramp._evidence(study)}
  ####
  if extra:
    items['march'] = {k: extra[k] for k in ('status', 'trials', 'unattempted', 'checks')}
  ####
  return items
####


def triggers(spec, records):
  """A new inlet failure must be exposed by a previous attempt. Ignore physical refusals."""
  if len(records) < 2 or any(r['status'] == 'conditional' for r in records.values()):
    return []
  ####
  last = records[next(reversed(records))]
  if last['status'] == 'startup-sensitive':
    return []
  ####
  issues = []
  for trial in last['trials']+last['checks']:
    stop = trial['stop']
    if stop == ramp.trials.DECAY and trial['caution'] is False:
      continue
    ####
    if stop not in spec['triggers']:
      return []
    ####
    if (stop == 'iteration-limit' or ('march' in records and
        ('ramp' not in records or (stop == 'contact' and 'contact' not in records)))):
      issues.append(trial['trial'])
    ####
  ####
  return list(dict.fromkeys(issues))
####


def select(spec, job, previous):
  records = history(previous)
  issues = triggers(spec, records)
  if not issues:
    return None
  ####
  suite, alt, base, scale, p = job
  if previous['fields'] or 'ramp' in p or 'march_extension' in p or base.march.max_steps != spec['original_steps']:
    raise ValueError('Incorrect original pressure control')
  ####
  cfg = base.with_mixed_start(1., pressure_ramp_steps_per_ring=spec['steps_per_ring'], axial_relaxation='two-sided')
  raw = cfg.model_dump()
  raw.update(case_id=base.case_id)
  raw['march'].update(max_iterations=spec['iteration_limit'], max_steps=spec['step_limit'])
  cfg = type(base).model_validate(raw)
  expected = base.with_mixed_start(1.).model_dump()
  expected['case_id'] = base.case_id
  expected['march'].update(max_iterations=spec['iteration_limit'], max_steps=spec['step_limit'],
                           pressure_ramp_steps_per_ring=spec['steps_per_ring'], axial_relaxation='two-sided')
  if not isinstance(cfg.march, TwoSidedStart) or cfg.model_dump() != expected:
    raise ValueError('A physical inlet setting changed during restart')
  ####
  controls = dict(p['controls'], iteration_limit=spec['iteration_limit'])
  requested = list(dict.fromkeys(spec['control_trials']+issues))
  startup = dict(ramp.specification(), checks=requested)
  return suite, alt, cfg, scale, dict(p, digest=spec['digest'], controls=controls, repeat_after=issues,
                                     ramp=startup, restart=spec, history=records)
####


def compare(spec, previous, trials):
  """Keep every earlier successful endpoint at the same physical mesh."""
  current = {r['trial']: r for r in trials}
  rows = []
  for stage, record in previous.items():
    for block in ('trials', 'checks'):
      for old in record[block]:
        if old['stop'] != ramp.trials.DECAY or old['caution'] is not False or old['trial'] not in current:
          continue
        ####
        new = current[old['trial']]
        if (new['input_sha256'] == old['input_sha256'] or any(new[k] != old[k] for k in
            ('source_id', 'trial', 'rings', 'handoff_D', 'march_cfl', 'buffer_D', 'axial_refinement', 'ambient_Pa'))):
          raise ValueError('Unrelated restart comparison')
        ####
        changes = {}
        for _, name in ramp.mixed.gas.WINDS:
          k = name+'_decay_m'
          changes[name+'_relative_difference'] = abs(new[k]/old[k]-1.) if new[k] else None
        ####
        same = (new['stop'] == ramp.trials.DECAY and new['caution'] is False
                and new['completed_cycles'] == old['completed_cycles']
                and all(v is not None and v <= spec['relative_endpoint_limit'] for v in changes.values()))
        rows.append(dict(source_id=old['source_id'], stage=stage, block=block, trial=old['trial'],
                         original_input_sha256=old['input_sha256'], input_sha256=new['input_sha256'],
                         original_cells=old['completed_cycles'], completed_cycles=new['completed_cycles'],
                         **changes, repeatable=same))
      ####
    ####
  ####
  return rows
####


def groups(entries=None):
  parents = ramp.parent_jobs()
  if entries is None:
    entries = march.available()[1]
  ####
  if list(entries) != [j[2].case_id for j in parents]:
    raise ValueError('Incomplete parent evidence for the inlet restart')
  ####
  spec = specification()
  return [run for j in parents if (run := select(spec, j, entries[j[2].case_id])) is not None]
####


def assemble(jobs, results):
  return ramp.assemble_startups(BASE, specification()['digest'], groups(), jobs, results)
####


def read_study(entries=None):
  return ramp.read_startups(BASE, specification()['digest'], groups(entries))
####


def verify(name, before, retry, fields, expected):
  """Check the trial history even when only the comparison package is loaded."""
  spec = specification()
  records = history(before)
  issues = triggers(spec, records)
  required = set(spec['control_trials']+issues)
  rows, pending, checks = retry['trials'], retry['unattempted'], retry['checks']
  complete = not pending and all(r['stop'] == ramp.trials.DECAY and r['caution'] is False for r in rows)
  prior = compare(spec, records, rows)
  valid = complete and all(c['repeatable'] for c in checks+prior)
  ordered = records['original']
  labels = [r['trial'] for r in ordered['trials']]+ordered['unattempted']
  if (not issues or not rows or len(rows)+len(pending) != expected
      or retry['protocol_sha256'] != spec['digest'] or retry['repeat_after'] != issues
      or retry['max_steps'] != spec['step_limit'] or retry['max_iterations'] != spec['iteration_limit']
      or [r['trial'] for r in rows]+pending != labels
      or prior != retry['prior_checks'] or set(r['trial'] for r in checks) != (required if complete else set())
      or len(checks) != (len(required) if complete else 0)
      or valid != retry['used'] or valid != bool(fields) or valid != (retry['status'] == 'conditional')):
    raise ValueError('Incomplete restarted inlet at '+name)
  ####
  for row in rows+checks:
    count, n, first = row['completed_cycles'], row['accepted_steps'], row['earlier_completed_cycles']
    if (row['source_id'] != name or row['production_allowed'] != 'no'
        or row['max_steps'] != spec['step_limit'] or (n is None) != (count is None) or (first is None) != (count is None)
        or (n is not None and (not 0 < n <= spec['step_limit'] or not 0 <= first <= count
                               or (n <= spec['original_steps'] and first != count)))
        or (row['stop'] == 'step-limit' and n != spec['step_limit'])):
      raise ValueError('Changed inlet restart record at '+name)
    ####
  ####
  for field in fields.values():
    cfg = field['input']['march']
    if (cfg.get('pressure_ramp_steps_per_ring') != spec['steps_per_ring']
        or cfg.get('axial_relaxation') != 'two-sided' or cfg['max_iterations'] != spec['iteration_limit']
        or cfg['max_steps'] != spec['step_limit'] or cfg['max_cells'] != spec['cell_limit']):
      raise ValueError('Changed inlet restart limits at '+name)
    ####
  ####
####


def combine(jobs, entries, retries, saved):
  """Keep all unsuccessful pressure histories and a single owner of any new field."""
  sources = {job[2].case_id: job for job in jobs}
  if (list(entries) != list(sources) or len(jobs) != len(sources)
      or [j[2].case_id for j in retries] != list(saved) or not saved.keys() <= entries.keys()):
    raise ValueError('Missing inlet restart evidence')
  ####
  merged = entries.copy()
  for job in retries:
    name, plan = job[2].case_id, job[-1]
    before, after = entries[name], saved[name]
    ramp._audit(job, after)
    if before['fields'] or before['reference'] != after['reference'] or plan['history'] != history(before):
      raise ValueError('Duplicate field or changed source for '+name)
    ####
    accepted = after['status'] == 'conditional'
    retry = dict(ramp._evidence(after), previous=ramp._evidence(before), used=accepted,
                 protocol_sha256=plan['digest'], prior_checks=after['prior_checks'], repeat_after=after['repeat_after'],
                 max_steps=job[2].march.max_steps, max_iterations=job[2].march.max_iterations)
    verify(name, before, retry, after['fields'], len(plan['extension']['order']))
    merged[name] = dict(after if accepted else before, restart=retry)
    for key in ('startup', 'budget'):
      if key in before:
        merged[name][key] = before[key]
      ####
    ####
    if accepted:
      sources[name] = job
    ####
  ####
  return list(sources.values()), merged
####


def available():
  jobs, entries = march.available()
  return combine(jobs, entries, *read_study(entries))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  ramp.write_study(ramp.solve(groups(), assemble), args.check)
####


if __name__ == '__main__':
  main()
####
