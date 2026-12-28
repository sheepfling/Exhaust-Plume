"""Follow mixed pressure trains interrupted by the accepted-step guard."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json

from scripts import validate_pressure_ramp as ramp, validate_relaxation_contact as contact

BASE = ramp.BASE.with_name('mixed_march_v1')
PROTOCOL = BASE/'protocol.json'


def specification():
  raw = PROTOCOL.read_bytes()
  spec = json.loads(raw)
  if (spec['schema'] != 'mixed-march-v1' or spec['parent_sha256'] != contact.specification()['digest']
      or spec['trigger'] != 'step-limit' or spec['production_claim_allowed'] is not False
      or (spec['original_steps'], spec['extended_steps'], spec['cell_limit']) != (75000, 300000, 64)):
    raise ValueError('Changed march continuation protocol')
  ####
  return dict(spec, digest=sha256(raw).hexdigest())
####


def select(spec, job, previous):
  """Retain the inlet, mesh, physical model and checking limits. Raise only max_steps."""
  suite, height, source, scale, plan = job
  if 'ramp' in plan:
    ramp._audit(job, previous)
  else:
    ramp.outer._decision(previous, job)
  ####
  check = ramp._evidence(previous)
  reasons = [r['trial'] for r in check['trials'] if r['stop'] == spec['trigger']]
  reasons.extend('repeat-'+r['trial'] for r in check['checks'] if r['stop'] == spec['trigger'])
  if not reasons:
    return None
  ####
  if (previous['fields'] or previous['status'] == 'conditional' or source.march.max_steps != spec['original_steps']
      or source.march.max_cells != spec['cell_limit']):
    raise ValueError('Invalid candidate for a longer pressure march')
  ####
  physical = source.model_dump()
  physical['march']['max_steps'] = spec['extended_steps']
  updated = type(source).model_validate(physical)
  if updated.model_dump() != physical:
    raise ValueError('An inlet setting changed with the march budget')
  ####
  return suite, height, updated, scale, dict(plan, digest=spec['digest'], repeat_after=reasons, previous=check,
                                          march_extension=spec)
####


def _check_pair(old, new, spec):
  if new['input_sha256'] == old['input_sha256'] or old['trial'] != new['trial']:
    raise ValueError('Wrong pressure history on the longer march')
  ####
  updated = {'input_sha256', 'first_input_sha256'}
  if 'first_steps' in spec:
    if (old['max_steps'] != spec['original_steps'] or new.get('initial_completed_cycles') != old['earlier_completed_cycles']
        or new['earlier_completed_cycles'] != old['completed_cycles']):
      raise ValueError('Changed cycle count at an earlier pressure step limit')
    ####
    updated.update(('earlier_completed_cycles', 'max_steps'))
  ####
  if old['stop'] == spec['trigger']:
    if (new['accepted_steps'] is None or new['accepted_steps'] < spec['original_steps']
        or new['earlier_completed_cycles'] != old['completed_cycles']
        or new['completed_cycles'] < old['completed_cycles']
        or any(old[k] != new[k] for k in ('iterations', 'stationary_residual', 'subsonic_stations',
                                         'minimum_outgoing_axial_mach', 'local_enthalpy_error'))):
      raise ValueError('An earlier pressure cycle or inlet changed with the march budget')
    ####
  else:
    # A slower startup is paired with a new baseline hash. All its physical
    # outputs, stopping decisions and cycle counts must stay the same.
    if (any(new[k] != v for k, v in old.items() if k not in updated)
        or (new['accepted_steps'] is not None and new['accepted_steps'] > spec['original_steps'])):
      raise ValueError('Changed a trial which finished before the original step limit')
    ####
  ####
####


def check_previous(plan, entry):
  """Verify every previous outcome and the count at the original guard."""
  spec = plan['march_extension']
  prior = plan['previous']
  for old, new in ((prior['trials'], entry['trials']), (prior['checks'], entry['startup_checks'])):
    if len(new) < len(old):
      raise ValueError('An attempted trial disappeared')
    ####
    for i, current in enumerate(new):
      n, cells = current['accepted_steps'], current['completed_cycles']
      before = current['earlier_completed_cycles']
      if (current['max_steps'] != spec['extended_steps']
          or (n is None) != (cells is None) or (before is None) != (cells is None)
          or (n is not None and (not 0 < n <= current['max_steps'] or not 0 <= before <= cells
                                 or (n <= spec['original_steps'] and before != cells)))
          or (current['stop'] == spec['trigger'] and n != current['max_steps'])):
        raise ValueError('Missing or inconsistent step accounting')
      ####
      if 'first_steps' in spec:
        initial = current.get('initial_completed_cycles')
        if ((initial is None) != (cells is None) or (initial is not None and (
            not 0 <= initial <= before or (n <= spec['first_steps'] and initial != cells)))):
          raise ValueError('Missing the original pressure checkpoint')
        ####
      ####
      if i < len(old):
        _check_pair(old[i], current, spec)
      ####
    ####
  ####
####


def parents():
  original = ramp.outer.all_studies()
  regular = ramp.read_study(original)
  signed = contact.read_study(regular)
  return ramp.parent_jobs(), original, *regular, *signed
####


def groups(studies=None):
  values: tuple = parents() if studies is None else studies
  spec = specification()
  candidates = {}
  for jobs, entries in zip(values[::2], values[1::2], strict=True):
    if [j[2].case_id for j in jobs] != list(entries):
      raise ValueError('Missing pressure parent for the longer march')
    ####
    candidates.update({j[2].case_id: (j, entries[j[2].case_id]) for j in jobs})
  ####
  return [trial for job, record in candidates.values() if (trial := select(spec, job, record)) is not None]
####


def assemble(jobs, results):
  return ramp.assemble_startups(BASE, specification()['digest'], groups(), jobs, results)
####


def read_study(studies=None):
  return ramp.read_startups(BASE, specification()['digest'], groups(studies))
####


def combine(jobs, entries, continued, repeats):
  """Keep the shorter calculations, with exactly one pressure field per setting."""
  sources = {j[2].case_id: j for j in jobs}
  merged = dict(entries)
  if (list(entries) != [j[2].case_id for j in jobs] or list(repeats) != [j[2].case_id for j in continued]
      or not repeats.keys() <= entries.keys()):
    raise ValueError('Missing march continuation input')
  ####
  for job in continued:
    key, plan = job[2].case_id, job[-1]
    before, after = entries[key], repeats[key]
    ramp._audit(job, after)
    startup = before.get('startup')
    method = 'contact' if startup and startup['contact'] else 'ramp' if startup else 'original'
    old = startup[method] if startup else ramp._evidence(before)
    if (old != plan['previous'] or before['fields'] or before['reference'] != after['reference']
        or old['status'] == 'conditional'):
      raise ValueError('Changed previous attempt or duplicate pressure field')
    ####
    success = after['status'] == 'conditional'
    budget = dict(ramp._evidence(after), used=success, method=method, protocol_sha256=plan['digest'],
                  previous=ramp._evidence(before), max_steps=job[2].march.max_steps)
    merged[key] = dict(after if success else before, budget=budget)
    if startup:
      merged[key]['startup'] = startup
    ####
    if success:
      sources[key] = job
    ####
  ####
  return list(sources.values()), merged
####


def available():
  studies = parents()
  return combine(*ramp.combine(*studies), *read_study(studies))
####


def build():
  return ramp.solve(groups(), assemble)
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Repeat each extended pressure march')
  args = parser.parse_args()
  ramp.write_study(build(), args.check)
####


if __name__ == '__main__':
  main()
####
