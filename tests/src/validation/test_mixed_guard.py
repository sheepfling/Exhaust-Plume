"""First-cycle stops have a position and pressure evidence, never an invented endpoint."""

from __future__ import annotations

import csv
import json
from math import ceil

import pytest

from scripts import validate_mixed_guard as guard

outer = guard.outer


@pytest.fixture(scope='module')
def studies():
  return outer.read_study(), guard.read_study()
####


def test_all_and_only_first_sonic_stops_have_positions(studies):
  entries, _ = studies
  positions = []
  for name, entry in entries.items():
    rejected = [r for r in entry['trials'] if r['stop'] == 'axial-sonic-limit' and r['completed_cycles'] == 0]
    for row, trial in zip(entry['first_limits'], rejected, strict=True):
      assert row['source_id'] == name and row['production_allowed'] == 'no'
      assert row['rings'] == trial['rings'] and row['input_sha256'] == trial['input_sha256']
      assert row['transfer_D'] == trial['handoff_D'] <= row['last_station_D']
      assert min(row['minimum_K'], row['last_station_m']) > 0.
      assert trial['still_decay_m'] is None and trial['wind_decay_m'] is None
      positions.append((name, row['trial'], row['last_station_D']))
    ####
  ####
  with outer.GUARDS.open(encoding='utf-8') as stream:
    assert [(r['source_id'], r['trial'], float(r['last_station_D'])) for r in csv.DictReader(stream)] == positions
  ####
####


def test_longer_positions_are_derived_from_the_failed_stations_only(studies):
  original, entries = studies
  expected = [k for k, v in original.items() if v['first_limits']
              and all(t['minimum_K'] >= 100. for t in v['first_limits'])
              and len(v['first_limits']) == sum(r['stop'] != outer.trials.DECAY for r in v['trials'])]
  assert list(entries) == expected
  assert {'T2-roundM136-G2-P1', 'alt-roundM163-05km', 'alt-roundM200-05km'} <= set(entries)
  for key, record in entries.items():
    source = original[key]
    limits = source['first_limits']
    scale = source['scale']
    far = max(r['last_station_D'] for r in limits)
    handoff = (ceil(2.*far/scale)+1)*scale/2.
    assert not source['fields']
    assert record['reference'] == source['reference']
    assert record['placement']['last_station_D'] == far < handoff
    rows = record['trials']
    assert [r['trial'] for r in rows]+record['unattempted'] == guard.specification()['order']
    assert len(rows) >= 2
    for r in rows:
      assert r['handoff_D'] == handoff+(.5*scale if r['trial'].startswith('farther-') else 0.)
      assert r['buffer_D'] == (scale if r['trial'] == 'long-buffer' else .5*scale)
      assert r['axial_refinement'] == pytest.approx((2. if r['trial'] == 'axial' else 1.)/scale)
      assert r['production_allowed'] == 'no'
    ####
    fail = next((i for i, r in enumerate(rows) if r['stop'] != outer.trials.DECAY or r['caution']), None)
    assert len(rows) == (15 if fail is None else max(2, fail+1))
    if fail is not None:
      assert not record['fields']
    else:
      assert set(record['fields']) == {'0', '50'}
    ####
  ####
####


def test_first_cycle_evidence_rejects_a_moved_limit_or_a_changed_control(studies):
  entries, _ = studies
  key = 'alt-roundM200-05km'
  job = next(j for j in outer.launches() if j[2].case_id == key)
  record = entries[key]
  row, = record['first_limits']
  changed = dict(record, first_limits=[dict(row, last_station_D=row['last_station_D']*2.)])
  with pytest.raises(ValueError, match='sonic stop'):
    guard.select(guard.specification(), job, changed)
  ####
  plan = guard.select(guard.specification(), job, record)
  assert plan is not None
  assert plan[-1]['placement']['transfer_D'] == 6.
  assert json.loads(guard.REPORT.read_bytes())['production_claim_allowed'] is False
####
