"""Check what a following-flow observation can actually bound."""

from __future__ import annotations

from hashlib import sha256
from itertools import product
import json

import numpy as np
import pytest

from scripts import validate_coflow as comparison
from scripts.coverage_recovery import recoveries


def test_last_crossing_and_full_width_require_bracketed_observations():
  assert comparison.crossing([3, 1, 2, 4], [.2, .7, 0, 0], .1) == pytest.approx(3.5)
  assert comparison.crossing([1, 2, 3], [.2, .1, .15], .1) is None
  assert comparison.crossing([1, 2, 3], [.2, .15, .1], .1) == 3.
  assert comparison.crossing([1, 2], [0, .05], .1) is None
  rows = np.array([[15., y, f] for y, f in [(-2, 0), (-1, .2), (0, .5), (1, .1), (2, .03)]])
  assert comparison.observed_width(rows, .1) == pytest.approx(2.5)
  assert comparison.observed_width(rows[1:], .1) is None
  assert comparison.observed_width(rows[:-1], .05) is None
####


def test_protocol_and_all_coflow_runs():
  plan = json.loads(comparison.PLAN.read_bytes())
  result = json.loads(comparison.RESULT.read_bytes())
  assert result['protocol_sha256'] == sha256(comparison.PLAN.read_bytes()).hexdigest()
  assert result['slow_protocol_sha256'] == sha256(comparison.slow.PROTOCOL.read_bytes()).hexdigest()
  assert result['observations_sha256'] == plan['source']['data_sha256']
  with pytest.raises(ValueError, match='archive'):
    comparison.measurements(b'unregistered', plan['source'])
  ####
  runs = result['sandia']
  choices = plan['controls']
  assert [(r['coflow_mps'], r['shear'], [r['nodes'], r['stations']]) for r in runs] == list(product(
    plan['source_model']['coflow_mps'], choices['shear'], choices['grids']))
  assert len(runs) == 36 and len(result['dowling']) == 5
  for row in [*runs, *result['dowling']]:
    assert row['maximum_flux_error'] < 1.e-9
    assert row['integrated_entrainment_error'] < 1.e-8
  ####
  for row in runs:
    scores = row['scores']
    for survey, counts in [('axis', [15, 15, 28, 24]), ('radial', [101, 80, 80, 111])]:
      assert [scores[survey+'_'+c]['count'] for c in comparison.CHANNELS] == counts
    ####
    sites = row['geometry']['regions']
    assert sum(a['measured_D'] is not None for r in sites.values() for a in r['sections'].values()) == 6
    assert sites['0.5']['measured_D'] == pytest.approx(15.879231)
    assert all(sites[level]['measured_D'] is None for level in ('0.1', '0.05', '0.01'))
  ####
  for row in result['dowling']:
    endpoint = row['regions']['0.1']
    assert endpoint['predicted_D'] > endpoint['measured_D']
  ####
####


def test_model_replay_for_primary_jet_with_separate_recovery_checks():
  plan = json.loads(comparison.PLAN.read_bytes())
  result = json.loads(comparison.RESULT.read_bytes())
  cases = [r for r in result['sandia'] if r['coflow_mps'] == 9.2 and r['shear'] == .060]
  record = next(r for r in cases if r['nodes'] == 128)
  geom = record['geometry']
  assert geom['last_axis_station_D'] == 62.42 and geom['predicted_at_last'] > .24
  cuts = geom['regions']
  assert cuts['0.5']['predicted_D'] == pytest.approx(25.9394, abs=1.e-4)
  assert cuts['0.1']['predicted_D'] > 3*geom['last_axis_station_D']
  for name, section in cuts['0.1']['sections'].items():
    if name == '04':
      assert section['measured_D'] is None
    else:
      assert (section['predicted_D'] > section['measured_D']) == (name == '50')
    ####
  ####
  for case in cases:
    assert case['geometry']['regions']['0.5']['predicted_D'] == pytest.approx(cuts['0.5']['predicted_D'])
  ####
  flow = comparison.solve_full_plume(comparison.launch(plan, 9.2, .060, 128, 1281))
  d = flow.core.source.diameter_m
  assert flow.end_m is not None
  assert flow.end_m/d == pytest.approx(geom['length_D'])
  assert max(v[0] for v in recoveries(flow)[:-1]) == pytest.approx(flow.end_m)
  assert comparison.dilution_check(flow) < 1.e-8
  table = {('mass_fraction', 'ax'): np.array([[62.42, 0., 0.]]),
           ('air_seed_mps', '50'): np.array([[50., 500., 9.2]])}
  scores = comparison.score(flow, table)
  assert scores['axis_mass_fraction']['bias'] == pytest.approx(geom['predicted_at_last'])
  assert scores['radial_air_seed_mps']['rms'] == 0.
  assert scores['radial_air_seed_mps']['outside_rim'] == 1
####
