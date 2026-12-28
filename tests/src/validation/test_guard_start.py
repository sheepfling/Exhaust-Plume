"""Check that a failed numerical startup can be retried without changing the inlet domain."""

from __future__ import annotations

import csv
from copy import deepcopy

import pytest

from exhaust_plume.models.shock_train.mixed import TwoSidedStart
from scripts import validate_guard_start as retry


@pytest.fixture(scope='module')
def recorded():
  return retry.guard.read_study(), retry.read_study()
####


def test_only_numerical_startup_stops_are_retried_and_physics_stays_fixed(recorded):
  earlier, (jobs, saved) = recorded
  spec, startup = retry.specification()
  names = []
  for key, entry in earlier.items():
    issues = [r for r in entry['trials'] if r['stop'] != retry.ramp.trials.DECAY or r['caution'] is not False]
    if issues and all(r['stop'] in startup['stops'] for r in issues):
      names.append(key)
    ####
  ####
  assert [job[2].case_id for job in jobs] == list(saved) == names
  assert 'T2-roundM136-G2-P1' in names and 'alt-roundM136-05km' in names
  assert 'alt-roundM163-05km' not in names
  for job in jobs:
    _, _, source, scale, plan = job
    key = source.case_id
    assert not earlier[key]['fields']
    assert earlier[key]['placement'] == plan['placement']
    assert earlier[key]['reference'] == saved[key]['reference']
    assert source.march.max_steps == spec['original_steps']
    for label, cfg in retry.ramp.trials.cases(source, plan['atlas'], scale):
      m = cfg.march
      target = 'farther_D' if label.startswith('farther-') else 'transfer_D'
      assert m.mixed_handoff_diameters == plan['placement'][target]
      assert isinstance(m, TwoSidedStart) and m.pressure_ramp_steps_per_ring == 40
      assert m.max_steps == source.march.max_steps
    ####
    assert all(other.march.pressure_ramp_steps_per_ring == 100 for other in retry.ramp.controls(job).values())
  ####
####


def test_every_earlier_success_is_checked_and_a_changed_result_cannot_hide(recorded):
  earlier, (jobs, saved) = recorded
  rows = []
  for job in jobs:
    key = job[2].case_id
    entry = saved[key]
    requested = {r['trial'] for r in entry['trials']}
    expected = [r['trial'] for r in earlier[key]['trials']
                if r['trial'] in requested and r['stop'] == retry.ramp.trials.DECAY and r['caution'] is False]
    assert [c['trial'] for c in entry['prior_checks']] == expected
    if expected:
      broken = deepcopy(entry)
      broken['prior_checks'][0]['original_cells'] += 1
      with pytest.raises(ValueError, match='earlier'):
        retry.ramp._audit(job, broken)
      ####
    ####
    if entry['fields']:
      assert set(entry['fields']) == {'0', '50'}
      assert len(entry['trials']) == 15
      assert [c['rings'] for c in entry['startup_checks']] == [12, 32]
      for c in [*entry['prior_checks'], *entry['startup_checks']]:
        assert c['repeatable'] is True
        assert max(c['still_relative_difference'], c['wind_relative_difference']) <= .001
      ####
    ####
    rows.extend(entry['prior_checks'])
  ####
  with (retry.BASE/'earlier.csv').open(encoding='utf-8') as stream:
    assert len(rows) == len(list(csv.DictReader(stream))) > 0
  ####
####
