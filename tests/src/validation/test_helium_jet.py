"""Dilute tracer checks must keep the observed interval separate from the prediction."""

from __future__ import annotations

import csv
from hashlib import sha256
import json

import pytest

from scripts import validate_helium_jet as study


def _rows(path):
  with path.open(encoding='utf-8') as stream:
    return list(csv.DictReader(stream))
  ####
####


def test_helium_grid_and_distances_remain_bound_to_the_fit_interval():
  report = json.loads(study.RESULT.read_bytes())
  assert sha256(study.PROTOCOL.read_bytes()).hexdigest() == report['protocol_sha256']
  for path in (study.AXIS, study.REGIONS, study.PROFILE):
    assert sha256(path.read_bytes()).hexdigest() == report['sha256'][path.name]
  ####
  spec = json.loads(study.PROTOCOL.read_bytes())
  jet = spec['jet']
  assert study.fit_distance(jet, .0125) == pytest.approx(109.5890411)
  for cut in (.50, .10, .05, .01):
    assert study.fit_distance(jet, cut) is None
  ####
  assert report['observed_one_percent_D'] is None
  assert report['production_claim_allowed'] is False
  assert report['fit_fraction_at_last_station'] == pytest.approx(1./(.73*120))
  assert report['fit_fraction_over_speed'] == pytest.approx(.414/.73)
  assert report['half_radius_ratio'] == pytest.approx(.138/.116)
  cases = report['cases']
  assert len(cases) == len({row['input_sha256'] for row in cases}) == 16
  rows = _rows(study.REGIONS)
  points = _rows(study.AXIS)
  assert len(rows) == len(points) == 128
  for case in cases:
    key = case['input_sha256']
    assert case['balance_error_bound'] <= 1.e-8
    selected = [q for q in rows if q['input_sha256'] == key]
    assert [float(q['fraction']) for q in selected if q['fit_path_D']] == [.025, .02, .015, .0125]
    assert float(selected[-1]['path_m']) == pytest.approx(case['one_percent_m'])
    for region in selected:
      if region['fit_path_D']:
        assert float(region['relative_error']) == pytest.approx(float(region['path_D'])/float(region['fit_path_D'])-1.)
      else:
        assert not region['relative_error']
      ####
    ####
    section = [p for p in points if p['input_sha256'] == key]
    assert [int(p['x_D']) for p in section] == list(range(50, 121, 10))
    assert all(float(p['fraction_over_speed']) == pytest.approx(1.) for p in section)
    assert [int(p['x_D']) for p in section if p['surveyed_velocity_radius_over_x']] == [90, 100, 110, 120]
  ####
####


def test_helium_native_field_and_dilute_profile_have_independent_balances():
  spec = json.loads(study.PROTOCOL.read_bytes())
  case = study.launch(spec, .06, 128, 1281)
  flow = study.solve_full_plume(case)
  study._source_check(flow, spec)
  cuts = list(study.regions(flow, spec))
  assert cuts[-1]['path_m'] == pytest.approx(1.9002, abs=.0001)
  assert cuts[-2]['relative_error'] == pytest.approx(1.27361, abs=.0001)
  point = list(study.stations(flow, spec))[-1]
  standard, separate = [study.dilute_section(flow, point['x_m'], power) for power in (1., .7)]
  assert standard['fraction'] == pytest.approx(point['fraction'], rel=.001)
  assert standard['half_fraction_radius_over_x'] == pytest.approx(point['half_fraction_radius_over_x'], rel=.01)
  assert standard['half_velocity_radius_over_x'] == standard['half_fraction_radius_over_x']
  assert separate['speed_ratio'] == standard['speed_ratio']
  assert separate['fraction'] < standard['fraction']
  assert separate['half_fraction_radius_over_x'] > separate['half_velocity_radius_over_x']
  assert max(standard['balance_error_bound'], separate['balance_error_bound']) <= 1.e-8
  with pytest.raises(ValueError, match='plateau'):
    study.dilute_section(flow, 0., .7)
  ####
  with pytest.raises(ValueError, match='unchoked'):
    study.dilute_section(flow, point['x_m'], 0.)
  ####
####
