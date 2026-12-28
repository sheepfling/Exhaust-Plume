"""Keep every earlier inlet result and refuse spurious pressure estimates."""

from __future__ import annotations

from copy import deepcopy
import csv

import pytest

from scripts import coverage_pairs as pairs, validate_inlet_restart as restart


def test_only_numerical_stops_can_trigger_the_inlet_restart():
  spec = restart.specification()

  def record(stop, trial='late', status='screened-out'):
    return dict(status=status, trials=[dict(stop=stop, trial=trial, caution=False)], checks=[])
  ####

  initial = record('invalid-volume')
  failed = record('iteration-limit', 'radial-64')
  assert not restart.triggers(spec, dict(original=initial))
  assert not restart.triggers(spec, dict(original=initial, ramp=initial))
  assert restart.triggers(spec, dict(original=record('step-limit'), march=initial)) == ['late']
  assert restart.triggers(spec, dict(original=initial, ramp=failed)) == ['radial-64']
  check = record(pairs.DECAY, status='startup-sensitive')
  check['checks'].extend(failed['trials'])
  assert not restart.triggers(spec, dict(original=initial, ramp=check))
  for cause in ('axial-sonic-limit', 'outlet-check', 'step-limit', 'cell-limit'):
    blocked = dict(failed, checks=record(cause)['trials'])
    assert not restart.triggers(spec, dict(original=initial, ramp=blocked))
  ####
####


def test_restart_disagrees_if_one_wind_or_an_earlier_slow_run_disagrees():
  spec = restart.specification()
  first = dict(source_id='jet', trial='late', input_sha256='prior', rings=16, handoff_D=4., march_cfl=.5,
               axial_refinement=1, buffer_D=2., ambient_Pa=100., completed_cycles=10, stop=pairs.DECAY,
               caution=False, still_decay_m=4., wind_decay_m=5.)
  before = dict(ramp=dict(trials=[first], checks=[dict(first, input_sha256='slow', wind_decay_m=5.1)]))
  after = dict(first, input_sha256='restart')
  comparisons = restart.compare(spec, before, [after])
  assert [t['repeatable'] for t in comparisons] == [True, False]
  for change in (dict(wind_decay_m=5.01), dict(still_decay_m=3.99), dict(completed_cycles=9),
                 dict(stop='step-limit', still_decay_m=None, wind_decay_m=None), dict(caution=True)):
    assert not any(t['repeatable'] for t in restart.compare(spec, before, [dict(after, **change)]))
  ####
  for change in (dict(input_sha256='slow'), dict(handoff_D=3.), dict(rings=32), dict(ambient_Pa=101.)):
    with pytest.raises(ValueError):
      restart.compare(spec, before, [dict(after, **change)])
    ####
  ####
####


@pytest.fixture(scope='module')
def survey():
  previous = restart.march.available()
  repeated = restart.read_study(previous[1])
  return previous, repeated, restart.combine(*previous, *repeated)
####


def test_restart_keeps_the_original_sources_and_checks_all_earlier_trials(survey):
  (parents, old), (retries, results), (selected, merged) = survey
  assert len(parents) == len(selected) == 221
  assert list(old) == list(merged) == [job[2].case_id for job in selected]
  assert {'T2-roundM222-G2-P3', 'alt-roundM200-40km', 'geometry-2-pressure-1'} <= set(results)
  assert [job[2].case_id for job in retries] == list(results)
  with restart.PRIOR.open(encoding='utf-8') as stream:
    earlier = list(csv.DictReader(stream))
  ####
  assert len(earlier) == sum(len(r['prior_checks']) for r in results.values()) > 0
  for key, source in old.items():
    result = merged[key]
    if key not in results:
      assert result == source
      continue
    ####
    retry = result['restart']
    records = restart.history(source)
    assert not source['fields']
    assert retry['previous'] == restart.ramp._evidence(source)
    assert retry['used'] == bool(result['fields']) == (results[key]['status'] == 'conditional')
    assert retry['max_steps'] == 300000 and retry['max_iterations'] == 60000
    assert retry['repeat_after'] == restart.triggers(restart.specification(), records)
    assert retry['prior_checks'] == restart.compare(restart.specification(), records, retry['trials'])
    pairs._verify_history(key, result, result['fields'], 10)
    if retry['used']:
      assert not retry['unattempted']
      assert len(retry['trials']) == 10 and all(r['stop'] == pairs.DECAY for r in retry['trials'])
      assert all(r['repeatable'] for r in retry['checks']+retry['prior_checks'])
      assert {r['trial'] for r in retry['checks']} == {'radial-12', 'radial-32', *retry['repeat_after']}
      for field in result['fields'].values():
        assert field['cycles'][-1][3] == 2 and field['cell_error_bound'] <= 1.e-8
      ####
    else:
      assert result['trials'] == source['trials']
    ####
  ####
####


def test_restart_cannot_lose_prior_evidence_or_change_budgets(survey):
  _, (_, results), (_, joined) = survey
  key = next(k for k, r in results.items() if r['prior_checks'])
  for change in (dict(max_steps=75000), dict(max_iterations=12000), dict(trials=[]),
                 dict(prior_checks=[]), dict(repeat_after=[]), dict(protocol_sha256='other')):
    record = deepcopy(joined[key])
    record['restart'].update(change)
    with pytest.raises(ValueError):
      pairs._verify_history(key, record, record['fields'], 10)
    ####
  ####
####
