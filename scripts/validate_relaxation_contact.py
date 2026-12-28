"""Admit transient contact reversal only under the original forward-flow exit checks."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json

from exhaust_plume.models.shock_train.mixed import TwoSidedStart
from scripts import validate_pressure_ramp as ramp

BASE = ramp.BASE.with_name('mixed_contact_v1')
PROTOCOL = BASE/'protocol.json'


def specification():
  raw = PROTOCOL.read_bytes()
  data = json.loads(raw)
  if (data['schema'] != 'mixed-contact-v1' or data['parent_sha256'] != ramp.specification()['digest']
      or data['scheme'] != 'two-sided' or data['trigger'] != 'contact' or data['production_claim_allowed'] is not False):
    raise ValueError('Changed two-sided relaxation protocol')
  ####
  return dict(data, digest=sha256(raw).hexdigest())
####


def select(spec, job, previous):
  ramp._audit(job, previous)
  reasons = [r['trial'] for r in previous['trials'] if r['stop'] == spec['trigger']]
  reasons.extend('repeat-'+r['trial'] for r in previous['startup_checks'] if r['stop'] == spec['trigger'])
  if not reasons:
    return None
  ####
  if previous['fields'] or previous['status'] == 'conditional':
    raise ValueError('Earlier pressure ramp is already supported')
  ####
  suite, height, source, scale, plan = job
  new = source.with_mixed_start(1., axial_relaxation=spec['scheme']).model_copy(update={'case_id': source.case_id})
  physical = new.model_dump()
  if (not isinstance(new.march, TwoSidedStart) or physical['march'].pop('axial_relaxation') != 'two-sided'
      or physical != source.model_dump()):
    raise ValueError('Relaxation changed the inlet prescription')
  ####
  return suite, height, new, scale, dict(plan, digest=spec['digest'], repeat_after=reasons)
####


def groups(parents=None):
  jobs, earlier = ramp.read_study() if parents is None else parents
  spec = specification()
  if list(earlier) != [job[2].case_id for job in jobs]:
    raise ValueError('Incomplete pressure ramp study')
  ####
  return [new for job in jobs if (new := select(spec, job, earlier[job[2].case_id])) is not None]
####



def assemble(jobs, results):
  return ramp.assemble_startups(BASE, specification()['digest'], groups(), jobs, results)
####


def read_study(parents=None):
  return ramp.read_startups(BASE, specification()['digest'], groups(parents))
####


def available():
  full = ramp.outer.all_studies()
  previous = ramp.read_study(full)
  return ramp.combine(ramp.parent_jobs(), full, *previous, *read_study(previous))
####


def build():
  return ramp.solve(groups(), assemble)
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Repeat each two-sided pressure startup')
  args = parser.parse_args()
  ramp.write_study(build(), args.check)
####


if __name__ == '__main__':
  main()
####
