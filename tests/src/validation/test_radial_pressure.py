"""Reconstruct radial pressure and contrast errors from the original matched columns."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from math import sqrt
from statistics import fmean, pstdev

import pytest

from exhaust_plume.contracts import canonical_digest
from scripts import validate_radial_pressure as radial


def _read(path):
  with path.open(encoding='utf-8') as stream:
    return list(csv.DictReader(stream))
  ####
####


def _rms(values):
  return sqrt(fmean(v*v for v in values))
####


def test_every_nonzero_traverse_uses_the_pressure_controls_of_its_own_nozzle():
  spec = radial.specification()
  jobs = list(radial.groups(spec))
  assert len(jobs) == 25
  registered = []
  for group in jobs:
    survey, case, *_ = group
    for curve in survey['curves']:
      registered.append((curve['design_mach'], curve['beta'], curve['y_over_d']))
      assert (curve['design_mach'], curve['beta']) == (survey['design_mach'], survey['beta'])
      assert .23 <= curve['y_over_d'] <= .55
      assert 30. < curve['axis']['x_pitch_px'] < 31.
      assert curve['axis']['p_pitch_px'] < 0.
      assert max(curve['axis']['x_rms_px'], curve['axis']['p_rms_px']) <= 2.
      assert 0. < curve['p_reading_over_pa'] < .005
    ####
    assert len(list(radial.axis.candidates(group))) == 10
    assert not case.wind_speed
  ####
  assert len(set(registered)) == len(registered) == 29
  assert Counter(k[0] for k in registered) == {1.: 7, 1.5: 11, 2.: 11}
  assert sum(bool(g[0]['center']) for g in jobs) == 15
####


def test_score_uses_the_same_columns_and_does_not_call_the_last_sample_a_decay_endpoint():
  observed = dict(x_D=[.5, .6, .7, .8, .9], p_over_pa=[1., 1.2, 1.1, 1., .8],
                  center_p_over_pa=[1.1, 1.3, None, None, None], eligible=[True, False, True, True, True])
  modeled = dict(p_over_pa=[1., 1.4, 1.1, 1., 1.], axis_p_over_pa=[1.1, 1.2, 1., 1., 1.])
  scores = radial.score(observed, modeled, dict(thresholds=[.05, .1]))
  assert scores['rms'] == pytest.approx(sqrt(.08/5))
  assert scores['eligible_rms'] == pytest.approx(.1)
  assert scores['early_observed_sd'] == pytest.approx(.1)
  assert scores['late_observed_sd'] == pytest.approx(pstdev([1.1, 1., .8]))
  assert scores['shared'] == 2
  assert scores['contrast_rms'] == pytest.approx(.3/sqrt(2.))
  assert scores['modeled_10pct_last_D'] == .6 and not scores['modeled_10pct_censored']
  assert scores['observed_10pct_last_D'] == .9 and scores['observed_10pct_censored']
  assert scores['modeled_5pct_last_D'] == .7 and not scores['modeled_5pct_censored']
  unknown = dict(observed, center_p_over_pa=[None]*5, eligible=[False]*5)
  scores = radial.score(unknown, modeled, dict(thresholds=[]))
  assert scores['contrast_rms'] is None and scores['eligible_rms'] is None
  for bad in ([1., 1.], [float('nan')]*5, [0.]*5):
    with pytest.raises(ValueError, match='pressure measurement'):
      radial.score(observed, dict(modeled, p_over_pa=bad), dict(thresholds=[]))
    ####
  ####
####


def test_trial_identity_on_shared_settings_and_no_scored_stop():
  spec = radial.specification()
  saved = json.loads(radial.REPORT.read_bytes())
  assert saved['protocol_sha256'] == spec[2] and not saved['production_claim_allowed']
  assert saved['observations_sha256'] == sha256(radial.scans.SOURCE.read_bytes()).hexdigest()
  for path in (radial.SCORES, radial.POINTS, radial.TABLE, radial.REGIONS):
    assert sha256(path.read_bytes()).hexdigest() == saved['sha256'][path.name]
  ####
  assert radial.render(saved) == radial.VIEW.read_text(encoding='utf-8')
  earlier = {c['input_sha256']: c for c in _read(radial.axis.TABLE)}
  data = _read(radial.TABLE)
  assert len({v['input_sha256'] for v in data}) == len(data) == 250
  assert len({v['input_sha256'] for v in data} & earlier.keys()) == 150
  cases = defaultdict(list)
  for trial in data:
    cases[trial['source_id']].append(trial)
    if trial['input_sha256'] in earlier:
      assert trial['has_center'] == 'True'
      parent = earlier[trial['input_sha256']]
      assert all(parent[k] == v for k, v in trial.items() if k != 'has_center')
    ####
  ####
  assert saved['stops'] == Counter(r['stop'] for r in data)
  scores = _read(radial.SCORES)
  assert len(scores) == saved['summary'][0]['all']['scored']*40
  sources = set()
  for job in radial.groups(spec):
    survey, source, *_ = job
    name = source.case_id
    controls = cases[name]
    sources.add(name)
    for (label, cfg), r in zip(radial.axis.candidates(job), controls, strict=True):
      assert r['trial'] == label and r['input_sha256'] == canonical_digest(cfg)
      assert r['production_allowed'] == 'no'
    ####
    accepted = all(z['stop'] == radial.trials.DECAY and z['caution'] == 'False' for z in controls)
    block = [t for t in saved['surveys'] if t['source_id'] == name]
    assert len(block) == len(survey['curves'])
    for trace, curve in zip(block, survey['curves'], strict=True):
      expected = radial._domain(survey, curve, spec[0])
      assert radial._round(expected) == trace['observed']
      assert (trace['status'] == 'conditional') == accepted
      assert len(trace['predictions']) == (4 if accepted else 0)
      assert len([r for r in scores if r['source_id'] == name and float(r['y_D']) == trace['y_D']]) == (
        40 if accepted else 0
      )
    ####
  ####
  assert sources == set(cases)
####


def test_public_profiles_reconstruct_pressure_error_spread_and_local_ownership():
  data = json.loads(radial.REPORT.read_bytes())
  observations = data['surveys']
  assert len(observations) == 29
  assert sum(len(t['observed']['x_D']) for t in observations) == 3592
  assert max(t['observed']['x_D'][-1] for t in observations) == 33.
  points = _read(radial.POINTS)
  assert len(points) == 4*data['summary'][0]['all']['columns']
  csv_lines = iter(points)
  per_survey, contrast = defaultdict(list), defaultdict(list)
  for t in observations:
    o = t['observed']
    for model in t['predictions']:
      e, p, k = model['errors'], model['profile'], model['exponent']
      errors, differences = [], []
      for i, x in enumerate(o['x_D']):
        sample = next(csv_lines)
        assert sample['source_id'] == t['source_id']
        assert (float(sample['x_D']), float(sample['y_D']), float(sample['exponent'])) == (x, t['y_D'], k)
        assert float(sample['p_over_pa']) == p['p_over_pa'][i]
        assert float(sample['observed_p_over_pa']) == o['p_over_pa'][i]
        delta = p['p_over_pa'][i]-o['p_over_pa'][i]
        errors.append(delta)
        if o['center_p_over_pa'][i] is not None:
          differences.append(delta+o['center_p_over_pa'][i]-p['axis_p_over_pa'][i])
        ####
        if p['region'][i] == 'ambient':
          assert t['y_D'] >= p['rim_D'][i] and p['p_over_pa'][i] == 1.
          assert not sample['zone'] and not sample['temperature_K']
        else:
          assert sample['zone'] == p['zone'][i]
          assert p['inner_D'][i]-1.e-7 <= t['y_D'] <= p['outer_D'][i]+1.e-7
          assert float(sample['temperature_K']) > 0. and float(sample['mach']) > 0.
          if p['region'][i] == 'core':
            assert p['core_D'][i] >= t['y_D']-1.e-7 and p['exhaust_Y'][i] == 1.
          else:
            assert p['core_D'][i] <= t['y_D']+1.e-7
          ####
        ####
      ####
      n = len(errors)//2
      assert e['rms'] == pytest.approx(_rms(errors), abs=2.e-7)
      assert e['early_modeled_sd'] == pytest.approx(pstdev(p['p_over_pa'][:n]), abs=2.e-7)
      assert e['late_observed_sd'] == pytest.approx(pstdev(o['p_over_pa'][n:]), abs=2.e-7)
      per_survey[k].append(_rms(errors))
      if differences:
        contrast[k].append(_rms(differences))
        assert e['contrast_rms'] == pytest.approx(contrast[k][-1], abs=2.e-7)
      else:
        assert e['contrast_rms'] is None
      ####
    ####
  ####
  assert next(csv_lines, None) is None
  for summary in data['summary']:
    k = summary['exponent']
    assert summary['all']['rms'] == pytest.approx(_rms(per_survey[k]), abs=2.e-7)
    assert summary['all']['contrast_rms'] == pytest.approx(_rms(contrast[k]), abs=2.e-7)
  ####
####


def test_residual_attribution_counts_columns_once_and_excludes_equality():
  obs = dict(p_over_pa=[.8, 1.05, 1.20, 1.2, .95, .94])
  model = dict(p_over_pa=[1.2, 1.20, 1., 1.06, .95, 1.], region=['core']*4+['shear-layer']*2)
  core, layer = radial._by_region([(obs, model)], [.05])
  assert core['columns'] == 4 and core['observed'] == core['modeled'] == 3
  assert core['missed'] == core['extra'] == core['opposite'] == 1
  assert layer['columns'] == 2 and layer['observed'] == layer['missed'] == 1
  assert layer['modeled'] == 0 and layer['rms'] == pytest.approx(.06/sqrt(2.))
####


def test_each_regional_miss_comes_from_the_recorded_probe_samples():
  saved = json.loads(radial.REPORT.read_bytes())
  points = defaultdict(list)
  for sample in _read(radial.POINTS):
    key = sample['source_id'], sample['y_D'], sample['exponent'], sample['region']
    points[key].append((float(sample['observed_p_over_pa']), float(sample['p_over_pa'])))
  ####
  counts = defaultdict(Counter)
  rows = _read(radial.REGIONS)
  assert len(rows) == len(points)*2
  for row in rows:
    key = row['source_id'], row['y_D'], row['exponent'], row['region']
    data = points[key]
    t = float(row['threshold'])
    assert len(data) == int(row['columns']) and t in (.05, .1)
    assert float(row['rms']) == pytest.approx(_rms([a-b for a, b in data]), rel=1.e-7)
    expected = Counter(columns=len(data))
    for a, b in data:
      seen = not 1.-t <= a <= 1.+t
      predicted = not 1.-t <= b <= 1.+t
      expected.update(dict(observed=int(seen), modeled=int(predicted), missed=int(seen and not predicted),
                           extra=int(predicted and not seen), opposite=int(seen and predicted and (a-1)*(b-1) < 0)))
    ####
    assert all(int(row[k]) == v for k, v in expected.items())
    if key[-1] != 'core':
      assert expected['modeled'] == 0 and expected['missed'] == expected['observed']
    ####
    counts[float(key[2]), key[3], t].update(expected)
  ####
  for run in saved['summary']:
    total = run['all']
    assert sum(r['columns'] for r in total['regions']) == 2*total['columns']
    for r in total['regions']:
      stored = counts[run['exponent'], r['region'], r['threshold']]
      assert stored and all(r[k] == n for k, n in stored.items())
    ####
  ####
####
