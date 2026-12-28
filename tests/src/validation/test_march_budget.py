"""A numerical step guard cannot be evidence of pressure decay."""

from __future__ import annotations

from copy import deepcopy
import csv

import pytest

from scripts import coverage_pairs as pairs, validate_march_budget as longer


def test_march_check_preserves_prior_cycle_count_and_shorter_results():
  spec = longer.specification()
  prior = [dict(trial='radial-12', input_sha256='earlier', completed_cycles=3, stop=pairs.DECAY),
           dict(trial='late', input_sha256='stopped', completed_cycles=10, stop='step-limit',
                iterations=150, stationary_residual=1.e-9, subsonic_stations=0, minimum_outgoing_axial_mach=2.,
                local_enthalpy_error=1.e-12)]
  plan = dict(previous=dict(trials=prior, checks=[]), march_extension=spec)
  new = [dict(prior[0], input_sha256='long1', earlier_completed_cycles=3, accepted_steps=1600, max_steps=300000),
         dict(prior[1], input_sha256='long2', earlier_completed_cycles=10, accepted_steps=94000,
              max_steps=300000, completed_cycles=14, stop=pairs.DECAY)]
  longer.check_previous(plan, dict(trials=new, startup_checks=[]))
  for i, changed in ((0, dict(completed_cycles=4)), (1, dict(earlier_completed_cycles=11)),
                     (1, dict(accepted_steps=4000)), (1, dict(max_steps=75000)),
                     (1, dict(stationary_residual=0.)), (1, dict(input_sha256='stopped'))):
    data = deepcopy(new)
    data[i].update(changed)
    with pytest.raises(ValueError):
      longer.check_previous(plan, dict(trials=data, startup_checks=[]))
    ####
  ####
####


@pytest.fixture(scope='module')
def survey():
  studies = longer.parents()
  previous = longer.ramp.combine(*studies)
  repeated = longer.read_study(studies)
  return previous, repeated, longer.combine(*previous, *repeated)
####


def test_longer_march_is_only_applied_at_a_step_stop(survey):
  (jobs, previous), (new, results), (selected, joined) = survey
  assert len(selected) == len(jobs) == 221
  assert list(joined) == list(previous) == [job[2].case_id for job in selected]
  with (longer.BASE/'trials.csv').open(encoding='utf-8') as stream:
    saved = list(csv.DictReader(stream))
  ####
  assert len(saved) == sum(len(e['trials']) for e in results.values())
  assert all(int(row['max_steps']) == 300000 for row in saved)
  expected = set()
  for key, original in previous.items():
    start = original.get('startup')
    last = (start['contact'] or start['ramp']) if start else longer.ramp._evidence(original)
    if any(t['stop'] == 'step-limit' for t in last['trials']+last['checks']):
      expected.add(key)
    else:
      assert original == joined[key]
    ####
  ####
  assert set(results) == expected
  assert {'T2-roundM222-G2-P3', 'alt-roundM200-40km', 'T2-cone64-G2-P4'} <= expected
  for job in new:
    cfg = job[2]
    name = cfg.case_id
    result = joined[name]
    budget = result['budget']
    assert not previous[name]['fields']
    assert cfg.march.max_steps == 300000 and cfg.march.max_cells == 64
    assert budget['used'] == bool(result['fields']) == (results[name]['status'] == 'conditional')
    assert result['trials'] == (budget['trials'] if budget['used'] else previous[name]['trials'])
    assert budget['previous'] == longer.ramp._evidence(previous[name])
    pairs._verify_history(name, result, result['fields'], 10)
    for record in budget['trials']:
      if record['stop'] != pairs.DECAY:
        assert record['still_decay_m'] is record['wind_decay_m'] is None
        assert not result['fields']
      ####
    ####
    for field in result['fields'].values():
      assert field['cycles'][-1][3] == 2
      assert field['input']['march']['max_steps'] == 300000
      assert all(t['stop'] == pairs.DECAY and t['caution'] is False for t in budget['trials'])
      assert field['cell_error_bound'] <= 1.e-8
    ####
  ####
####


def test_discarded_trial_or_wrong_step_limit_cannot_supply_geometry(survey):
  _, (_, results), (_, joined) = survey
  name = next(iter(results))
  for change in (dict(max_steps=75000), dict(method='other'), dict(trials=[])):
    record = deepcopy(joined[name])
    record['budget'].update(change)
    with pytest.raises(ValueError):
      pairs._verify_history(name, record, record['fields'], 10)
    ####
  ####
####
