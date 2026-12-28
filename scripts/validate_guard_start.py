"""Distinguish an inlet startup failure from a physical limit after extending the mixed domain."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json

from exhaust_plume.models.shock_train.mixed import TwoSidedStart
from scripts import validate_mixed_guard as guard, validate_pressure_ramp as ramp

BASE = guard.BASE.with_name('mixed_guard_start_v1')
PROTOCOL = BASE/'protocol.json'


def specification():
  payload = PROTOCOL.read_bytes()
  spec = json.loads(payload)
  startup = ramp.specification()
  if (spec['schema'] != 'mixed-guard-start-v1' or spec['production_claim_allowed'] is not False
      or spec['guard_sha256'] != guard.specification()['digest'] or spec['ramp_sha256'] != startup['digest']
      or spec['original_steps'] != 75000 or spec['relative_endpoint_limit'] != startup['relative_endpoint_limit']):
    raise ValueError('Changed extended inlet startup protocol')
  ####
  return dict(spec, digest=sha256(payload).hexdigest()), startup
####


def select(spec, job, previous):
  controls, startup = spec
  guard.outer._decision(previous, job)
  suite, height, source, scale, plan = job
  if previous['placement'] != plan['placement'] or plan['digest'] != controls['guard_sha256']:
    raise ValueError('Different transfer positions')
  ####
  issues = [r for r in previous['trials'] if r['stop'] != ramp.trials.DECAY or r['caution'] is not False]
  if not issues or any(r['stop'] not in startup['stops'] for r in issues):
    return None
  ####
  if previous['fields'] or source.march.max_steps != controls['original_steps']:
    raise ValueError('Unexpected prior field or step limit')
  ####
  changed = source.with_mixed_start(1., pressure_ramp_steps_per_ring=startup['steps_per_ring'],
                                    axial_relaxation='two-sided').model_copy(update={'case_id': source.case_id})
  expected = source.with_mixed_start(1.).model_dump(exclude={'case_id'})
  expected['march'].update(pressure_ramp_steps_per_ring=startup['steps_per_ring'], axial_relaxation='two-sided')
  if not isinstance(changed.march, TwoSidedStart) or changed.model_dump(exclude={'case_id'}) != expected:
    raise ValueError('Inlet startup changed the physical case')
  ####
  return suite, height, changed, scale, dict(plan, digest=controls['digest'], ramp=startup, restart=controls,
                                            repeat_after=[r['trial'] for r in issues],
                                            history={'longer': ramp._evidence(previous)})
####


def groups():
  spec, jobs, previous = specification(), guard.launches(), guard.read_study()
  if list(previous) != [job[2].case_id for job in jobs]:
    raise ValueError('Incomplete first-cycle trials')
  ####
  return [new for j in jobs if (new := select(spec, j, previous[j[2].case_id])) is not None]
####


def assemble(jobs, results):
  return ramp.assemble_startups(BASE, specification()[0]['digest'], groups(), jobs, results)
####


def read_study():
  return ramp.read_startups(BASE, specification()[0]['digest'], groups())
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
