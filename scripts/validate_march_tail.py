"""Continue only the pressure marches still cut at 300,000 accepted steps."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json

from scripts import validate_march_budget as march, validate_pressure_ramp as ramp

BASE = march.BASE.with_name('mixed_march_tail_v1')
PROTOCOL = BASE/'protocol.json'


def specification():
  raw = PROTOCOL.read_bytes()
  spec = json.loads(raw)
  old = march.specification()
  if (spec['schema'] != 'mixed-march-tail-v1' or spec['production_claim_allowed'] is not False
      or spec['parent_sha256'] != old['digest'] or spec['trigger'] != old['trigger']
      or spec['first_steps'] != old['original_steps'] or spec['original_steps'] != old['extended_steps']
      or spec['cell_limit'] != old['cell_limit'] or spec['extended_steps'] != 900000 or spec['launches'] != 9):
    raise ValueError('Changed 64-ring continuation')
  ####
  return dict(spec, digest=sha256(raw).hexdigest())
####


def eligible(record):
  if record['status'] != 'incomplete-pressure' or len(record['trials']) != 10 or record['unattempted']:
    return False
  ####
  stopped = [t for t in record['trials'] if t['stop'] != ramp.trials.DECAY or t['caution'] is not False]
  return (len(stopped) == 1 and stopped[0]['trial'] == 'radial-64' and stopped[0]['stop'] == 'step-limit'
          and stopped[0]['accepted_steps'] == 300000)
####


def select(spec, job, record):
  if not eligible(record):
    return None
  ####
  ramp._audit(job, record)
  new = march.select(spec, job, record)
  if not new or new[-1]['repeat_after'] != ['radial-64']:
    raise ValueError('Unexpected pressure stop before continuing the finest grid')
  ####
  return new
####


def groups(studies=None):
  jobs, previous = march.read_study() if studies is None else studies
  spec = specification()
  candidates = [j for job in jobs if (j := select(spec, job, previous[job[2].case_id])) is not None]
  if len(candidates) != spec['launches']:
    raise ValueError('Incomplete set of 64-ring step stops')
  ####
  return candidates
####


def assemble(jobs, results):
  return ramp.assemble_startups(BASE, specification()['digest'], groups(), jobs, results)
####


def read_study(studies=None):
  return ramp.read_startups(BASE, specification()['digest'], groups(studies))
####


def verify(name, previous, tail, fields, expected):
  """Preserve both checkpoints when an exported pair has no native solver arrays."""
  spec = specification()
  old = previous['budget']
  if (not eligible(old) or old['used'] or 'restart' in previous or 'march_tail' in previous
      or tail['protocol_sha256'] != spec['digest'] or tail['method'] != old['method']
      or tail['max_steps'] != spec['extended_steps'] or tail['previous'] != ramp._evidence(previous)):
    raise ValueError('Different parent at the 64-ring step limit')
  ####
  attempts, checks = tail['trials'], tail['checks']
  complete = all(t['stop'] == ramp.trials.DECAY and t['caution'] is False for t in attempts)
  accepted = complete and all(t['repeatable'] for t in checks)
  slow = ['radial-12', 'radial-32'] if complete and tail['method'] != 'original' else []
  if (len(attempts) != expected or expected != 10 or tail['unattempted']
      or [t['trial'] for t in checks] != slow or any(
        t['source_id'] != name or t['production_allowed'] != 'no' for t in attempts+checks)
      or tail['used'] != accepted or bool(fields) != accepted or (tail['status'] == 'conditional') != accepted):
    raise ValueError('Invalid continuation at '+name)
  ####
  march.check_previous(dict(previous=old, march_extension=spec), dict(tail, startup_checks=checks))
  for point in fields.values():
    settings = point['input']['march']
    if (settings['max_steps'] != spec['extended_steps'] or settings['max_cells'] != spec['cell_limit']
        or settings.get('pressure_ramp_steps_per_ring') != (None if tail['method'] == 'original' else 40)
        or settings.get('axial_relaxation') != ('two-sided' if tail['method'] == 'contact' else None)):
      raise ValueError('Changed inlet or guard on the 64-ring replay')
    ####
  ####
####


def combine(jobs, entries, retries, results):
  """Keep both earlier decisions and a single selected gas field for each wind."""
  sources = {job[2].case_id: job for job in jobs}
  if (list(sources) != list(entries) or len(sources) != len(jobs)
      or [j[2].case_id for j in retries] != list(results) or not results.keys() <= entries.keys()):
    raise ValueError('Incomplete 64-ring continuation evidence')
  ####
  merged = entries.copy()
  for job in retries:
    name, plan = job[2].case_id, job[-1]
    before, after = entries[name], results[name]
    first = before['budget']
    ramp._audit(job, after)
    if (before['fields'] or before['reference'] != after['reference']
        or any(plan['previous'][k] != first[k] for k in plan['previous'])):
      raise ValueError('Unpaired 64-ring continuation at '+name)
    ####
    used = after['status'] == 'conditional'
    tail = dict(ramp._evidence(after), previous=ramp._evidence(before), used=used, method=first['method'],
                protocol_sha256=plan['digest'], max_steps=job[2].march.max_steps)
    verify(name, before, tail, after['fields'], 10)
    selected = dict(after if used else before, budget=first, march_tail=tail)
    if 'startup' in before:
      selected['startup'] = before['startup']
    ####
    merged[name] = selected
    if used:
      sources[name] = job
    ####
  ####
  return list(sources.values()), merged
####


def available():
  from scripts import validate_inlet_restart as restart

  previous = march.parents()
  extended = march.read_study(previous)
  jobs, records = march.combine(*ramp.combine(*previous), *extended)
  before = restart.combine(jobs, records, *restart.read_study(records))
  return combine(*before, *read_study(extended))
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
