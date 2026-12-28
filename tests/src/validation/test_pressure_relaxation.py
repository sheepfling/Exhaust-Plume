"""Damping sensitivities use identical controls, launches and observation points."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
import csv
from hashlib import sha256
import json
from math import sqrt
from statistics import median

import pytest

from scripts import validate_pressure_relaxation as study


def _trial(rate, n, size, errors):
  return dict(rings=n, rate=rate, sizes=dict.fromkeys(study.MEASURES, size), cycles=10,
              scores=[dict(columns=12, **dict.fromkeys(study.PRESSURE, err)) for err in errors])
####


def test_a_failed_alternative_excludes_every_rate_and_both_resolutions():
  trials = [_trial(v, n, 1., [.1]) for n in (32, 64) for v in (0., .125, .25, .5)]
  assert study._admitted('conditional', trials)
  assert not study._admitted('incomplete-pressure', trials)
  for i in range(len(trials)):
    sample = deepcopy(trials)
    sample[i]['sizes'] = None
    assert not study._admitted('conditional', sample)
  ####
####


def test_pair_each_launch_before_combining_distances_and_weight_curves_separately():
  cases = []
  for first, last, errors in ((1., 2., [.1, .2]), (3., 3., [.3]), (12., 9., [.4])):
    runs = [_trial(.25, 32, first, errors), _trial(.125, 32, last, errors)]
    cases.append(dict(paired=True, runs=runs))
  ####
  cases.append(dict(paired=False, runs=[]))
  cases[0]['runs'][1]['sizes'].update(ten_D=.97, width_D=1.01)
  cases[2]['runs'][1]['sizes'].update(ten_D=13., whole_D=15.)
  result = study._summary(cases, 32, .125, .25)
  assert result['launches'] == 3 and result['profiles'] == 4 and result['columns'] == 48
  assert result['decay_D_median'] == 3.
  assert result['relative_decay_change_median'] == 0.
  assert result['relative_decay_change_min'] == -.25 and result['relative_decay_change_max'] == 1.
  assert result['relative_ten_change_min'] == pytest.approx(-.03)
  assert result['relative_ten_change_max'] == pytest.approx(1./12)
  assert result['relative_width_change_max'] == pytest.approx(.01)
  assert result['relative_whole_change_min'] == 0.
  assert result['relative_ten_width_change_min'] == -.25
  assert result['rms'] == pytest.approx(sqrt(.3/4))
  for case in cases:
    case['paired'] = False
  ####
  empty = study._summary(cases, 32, .125, .25)
  assert empty['launches'] == empty['profiles'] == empty['columns'] == 0
  assert empty['rms'] is empty['cycles_median'] is empty['relative_decay_change_median'] is None
####


def test_all_200_runs_retain_the_unheated_survey_conditions():
  spec = study.specification()
  cases = list(study.jobs(spec))
  assert len(cases) == 200
  assert len({study.canonical_digest(j[3]) for j in cases}) == 200
  source = list(study.radial.groups(spec[1]))
  assert len(source) == 25
  for i, group in enumerate(source):
    before = dict(study.radial.axis.candidates(group))
    for j, (_, _, label, cfg, plan, _) in enumerate(cases[i*8:i*8+8]):
      assert label == ('radial-32' if j < 4 else 'radial-64')
      rate = (0., .125, .25, .5)[j % 4]
      expected = before[label].model_dump()
      expected['march']['radial_relaxation'] = rate
      assert expected == cfg.model_dump()
      assert cfg.march.radial_relaxation == plan['controls']['radial_relaxation'] == rate
      assert cfg.mixing.core_radius_exponent == 1.
    ####
  ####
####


def _read(path):
  with path.open(encoding='utf-8') as stream:
    return list(csv.DictReader(stream))
  ####
####


def test_damping_plot_and_pressure_history_reproduce_the_same_pairs():
  data = json.loads(study.STUDY.read_bytes())
  raw = study.VIEW.read_bytes().split(b'id="relaxation-data">')[1].split(b'</script>')[0]
  assert json.loads(raw) == data
  assert data['production_claim_allowed'] is False
  assert data['protocol_sha256'] == sha256(study.PROTOCOL.read_bytes()).hexdigest()
  assert data['parent_sha256'] == sha256(study.radial.TABLE.read_bytes()).hexdigest()
  for path in (study.TABLE, study.SCORES, study.SUMMARY, study.POSITIVE):
    assert data['sha256'][path.name] == sha256(path.read_bytes()).hexdigest()
  ####
  launches = data['launches']
  assert len(launches) == 25 and sum(len(u['measured']) for u in launches) == 29
  assert len(data['summary']) == len(_read(study.SUMMARY)) == 8
  observed = _read(study.TABLE)
  assert Counter(v['stop'] for v in observed) == data['stops']
  assert len(observed) == len({r['input_sha256'] for r in observed}) == 200
  before = {r['input_sha256']: r for r in _read(study.radial.TABLE)}
  assert sum(row['input_sha256'] in before for row in observed) == 50
  for trial in observed:
    if float(trial['relaxation']) == .25:
      ref = before[trial['input_sha256']]
      assert trial['parent_status'] == ref['status']
      for k in ('stop', 'still_decay_m', 'caution', 'completed_cycles', 'maximum_flux_error', 'reason'):
        assert trial[k] == ref[k]
      ####
    ####
  ####
  for launch in launches:
    assert launch['paired'] is (launch['parent_status'] == 'conditional' and all(
      r['stop'] == study.trials.DECAY and r['caution'] is False for r in launch['runs']))
    for r in launch['runs']:
      if r['sizes'] is None:
        assert r['profiles'] == r['scores'] == [] and not launch['paired']
        continue
      ####
      assert r['sizes']['flux_bound'] <= 1.e-8
      assert r['sizes']['whole_D'] >= r['sizes']['ten_D'] > 0.
      assert r['sizes']['width_D'] >= r['sizes']['ten_width_D'] > 0.
      for obs, values, stats in zip(launch['measured'], r['profiles'], r['scores'], strict=True):
        model = values['p_over_pa']
        n = len(model)
        assert n == len(obs['x_D']) == len(obs['p_over_pa']) == stats['columns']
        rms = sqrt(sum((m-p)**2 for m, p in zip(model, obs['p_over_pa'], strict=True))/n)
        assert rms == pytest.approx(stats['rms'], abs=1.e-7)
      ####
    ####
  ####
  pairs = [case for case in launches if case['paired']]
  for i, summary in enumerate(data['summary']):
    assert summary['launches'] == len(pairs)
    assert summary['profiles'] == sum(len(j['measured']) for j in pairs)
    if pairs:
      values = [j['runs'][i]['sizes']['decay_D'] for j in pairs]
      assert summary['decay_D_median'] == pytest.approx(median(values))
      control = next(k for k, row in enumerate(data['summary'])
                     if row['rings'] == summary['rings'] and row['relaxation'] == .25)
      for key in study.MEASURES:
        relative = [j['runs'][i]['sizes'][key]/j['runs'][control]['sizes'][key]-1. for j in pairs]
        for name, f in (('min', min), ('median', median), ('max', max)):
          value = summary['relative_'+key.removesuffix('_D')+'_change_'+name]
          assert value == pytest.approx(f(relative), abs=1.e-6)
        ####
      ####
      if summary['relaxation'] == .25:
        assert summary['relative_decay_change_median'] == summary['cycle_change_median'] == 0.
      ####
    ####
  ####
####


def test_extra_rate_pairs_use_the_same_nozzles_on_both_grids_and_keep_the_original_result():
  data = json.loads(study.STUDY.read_bytes())
  selected = []
  for case in data['launches']:
    valid = [r for r in case['runs'] if r['rate'] and r['sizes']]
    assert case['positive_rates_paired'] is (case['parent_status'] == 'conditional' and len(valid) == 6)
    if case['positive_rates_paired']:
      selected.append(case)
    ####
  ####
  assert len(selected) == 15
  assert all(row['launches'] == 0 and row['rms'] is None for row in data['summary'])
  rows = data['positive_rates']
  assert [(r['rings'], r['relaxation']) for r in rows] == [(n, v) for n in (32, 64) for v in (.125, .25, .5)]
  for summary, record in zip(rows, _read(study.POSITIVE), strict=True):
    assert record == {k: str(v) for k, v in summary.items()}
    grid = summary['rings']
    matched = [dict((r['rate'], r) for r in case['runs'] if r['rings'] == grid) for case in selected]
    chosen = [group[summary['relaxation']] for group in matched]
    scores = [s for r in chosen for s in r['scores']]
    assert len(scores) == summary['profiles'] == 19
    assert sum(s['columns'] for s in scores) == summary['columns'] == 2176
    assert summary['rms'] == pytest.approx(sqrt(sum(s['rms']**2 for s in scores)/len(scores)))
    for k in study.MEASURES:
      change = [r['sizes'][k]/group[.25]['sizes'][k]-1. for r, group in zip(chosen, matched, strict=True)]
      assert summary['relative_'+k.removesuffix('_D')+'_change_median'] == pytest.approx(median(change), abs=1.e-6)
    ####
  ####
####
