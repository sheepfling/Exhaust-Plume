"""An extension can qualify only the stopped 64-ring cases and must preserve both guards."""

from copy import deepcopy
import csv
import json

import pytest

from scripts import coverage_pairs as pairs, validate_march_tail as tail


def test_only_a_64_ring_step_limit_can_enter_the_second_extension():
  earlier = json.loads((tail.march.BASE/'comparison.json').read_bytes())['launches']
  selected = [r for r in earlier.values() if tail.eligible(r)]
  assert len(earlier) == 36 and len(selected) == tail.specification()['launches'] == 9
  assert all(not r['fields'] and len(r['trials']) == 10 for r in selected)
  for r in selected:
    old, = [t for t in r['trials'] if t['stop'] == 'step-limit']
    assert old['trial'] == 'radial-64' and old['rings'] == 64 and old['accepted_steps'] == 300000
    assert old['completed_cycles'] in (14, 15, 16)
    assert not tail.eligible(dict(r, trials=r['trials'][:-1]))
    assert not tail.eligible(dict(r, trials=[dict(q, stop='iteration-limit') if q is old else q for q in r['trials']]))
  ####
####


def test_unchanged_completed_run_still_has_to_match_at_both_budgets():
  spec = tail.specification()
  old = dict(trial='radial-32', input_sha256='old', accepted_steps=107000, max_steps=300000, completed_cycles=19,
             earlier_completed_cycles=14, stop=tail.ramp.trials.DECAY, wind_decay_m=5.)
  new = dict(old, input_sha256='new', max_steps=900000, initial_completed_cycles=14, earlier_completed_cycles=19)
  plan = dict(march_extension=spec, previous=dict(trials=[old], checks=[]))
  tail.march.check_previous(plan, dict(trials=[new], startup_checks=[]))
  for change in (dict(input_sha256='old'), dict(initial_completed_cycles=13), dict(earlier_completed_cycles=18),
                 dict(max_steps=300000), dict(accepted_steps=106999), dict(wind_decay_m=5.01)):
    with pytest.raises(ValueError):
      tail.march.check_previous(plan, dict(trials=[dict(new, **change)], startup_checks=[]))
    ####
  ####
####


@pytest.fixture(scope='module')
def results():
  previous = tail.march.parents()
  extended = tail.march.read_study(previous)
  normal = tail.march.combine(*tail.ramp.combine(*previous), *extended)
  retry = tail.read_study(extended)
  return normal, retry, tail.combine(*normal, *retry)
####


def test_complete_pressure_history_and_unique_geometry(results):
  (jobs, old), (repeats, records), (combined, final) = results
  assert len(repeats) == len(records) == 9
  assert [j[2].case_id for j in combined] == list(final) == list(old)
  for prior, chosen in zip(jobs, combined, strict=True):
    name = chosen[2].case_id
    study = final[name]
    if name not in records:
      assert chosen == prior and study is old[name]
      continue
    ####
    assert study['budget'] == old[name]['budget'] and not old[name]['fields']
    evidence = study['march_tail']
    assert evidence['used'] == (records[name]['status'] == 'conditional')
    assert study['trials'] == (evidence['trials'] if evidence['used'] else old[name]['trials'])
    pairs._verify_history(name, study, study['fields'], 10)
    trial = next(t for t in evidence['trials'] if t['trial'] == 'radial-64')
    assert trial['initial_completed_cycles'] <= trial['earlier_completed_cycles'] <= trial['completed_cycles']
    assert 300000 <= trial['accepted_steps'] <= 900000
    for t in evidence['trials']+evidence['checks']:
      assert t['max_steps'] == 900000 and t['production_allowed'] == 'no'
    ####
    for f in study['fields'].values():
      assert f['input']['march']['max_steps'] == 900000
      assert f['input']['march']['max_cells'] == 64 and f['input']['march']['rings'] == 32
      assert f['complete_cells'] == len(f['cycles']) and f['shock_end_m'] == f['cycles'][-1][1][0]
      assert [c[3] for c in f['cycles'][-2:]] == [1, 2]
      assert len(f['mixing_checks']) == 3 and f['cell_error_bound'] < 1.e-8
    ####
  ####
  with (tail.BASE/'trials.csv').open(encoding='utf-8') as stream:
    rows = list(csv.DictReader(stream))
  ####
  assert len(rows) == len({r['input_sha256'] for r in rows}) == 90
####


def test_incorrect_prior_evidence_cannot_be_used_to_publish_a_train(results):
  _, (_, records), (_, final) = results
  name = next(iter(records))
  for key in ('earlier_completed_cycles', 'initial_completed_cycles'):
    bad = deepcopy(final[name])
    trial = next(t for t in bad['march_tail']['trials'] if t['trial'] == 'radial-64')
    trial[key] -= 1
    with pytest.raises(ValueError):
      pairs._verify_history(name, bad, bad['fields'], 10)
    ####
  ####
####
