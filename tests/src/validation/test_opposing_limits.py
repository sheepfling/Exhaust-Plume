"""Direct wind limits reproduce the signed pressure and concentration decisions."""

from collections import defaultdict
import csv

import pytest

from scripts import coverage_opposing_limits as speed


def test_concentration_limits_and_pressure_grids_are_traced_to_the_same_source():
  by_case = speed.read_limits()
  assert len(by_case) == 369
  pressure = defaultdict(list)
  with speed.TESTS.open(encoding='utf-8', newline='') as stream:
    for r in csv.DictReader(stream):
      assert r['production_claim_allowed'] == 'False'
      assert float(r['lower_probe_decay_m']) > 0. and r['upper_probe_decay_m'] == ''
      assert r['parent_sha256'] == by_case[r['setting']]['parent_sha256']
      pressure[r['setting']].append(float(r['opposing_limit_mps']))
    ####
  ####
  assert len(pressure) == 49
  for key, r in by_case.items():
    critical = r['exhaust_10_limit_mps']
    if key in pressure:
      assert len(pressure[key]) == 10
      assert min(pressure[key]) == r['all_grids_limit_mps']
      assert max(pressure[key]) == r['last_grid_limit_mps']
      assert r['exhaust_50_limit_mps'] == r['transfer_limit_mps']
    else:
      assert r['all_grids_limit_mps'] is r['last_grid_limit_mps'] is None
    ####
    assert 2.6 < critical < 31.5
  ####
  example = by_case['round-9-0/under']
  assert example['exhaust_10_limit_mps'] == pytest.approx(28.550406)
  assert example['all_grids_limit_mps'] == pytest.approx(99.558876)
  assert example['transfer_limit_mps'] == pytest.approx(107.66488)
####


def test_forward_speed_screen_matches_all_independently_calculated_cuts():
  by_case = speed.read_limits()
  volumes = speed._read(speed.wind.REGIONS)
  count = 0
  for key, records in volumes.items():
    for r in records:
      if r['part'] != 'minimum':
        continue
      ####
      level = round(100*float(r['at_least']))
      predicted = -float(r['axial_mps']) >= by_case[key][f'exhaust_{level}_limit_mps']
      assert r['touches_last_section'] == str(predicted)
      count += 1
    ####
  ####
  assert count == 5904
  assert [sum(r['exhaust_10_limit_mps'] > u for r in by_case.values()) for u in speed.wind.SPEEDS] == [349, 254, 0, 0]
####
