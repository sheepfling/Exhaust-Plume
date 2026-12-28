"""Check the paired profiles, original measurement coverage and finite comparison windows."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
import csv
from hashlib import sha256
import json

import pytest

from scripts import validate_scalar_profiles as study


@pytest.fixture(scope='module')
def report():
  return json.loads(study.REPORT.read_bytes())
####


def _csv(path):
  with path.open(encoding='utf-8') as f:
    return list(csv.DictReader(f))
  ####
####


def test_registered_profiles_and_every_source_are_accounted_for(report):
  plan = study.specification()
  assert not report['production_claim_allowed']
  assert report['protocol_sha256'] == sha256(study.PROTOCOL.read_bytes()).hexdigest()
  assert study.render(report) == study.VIEW.read_text(encoding='utf-8')
  for p in (study.TRIALS, study.SCORES, study.REGIONS):
    assert sha256(p.read_bytes()).hexdigest() == report['sha256'][p.name]
  ####
  runs = report['trials']
  assert len(runs) == len({r['input_sha256'] for r in runs}) == 60
  expected = {
    'helium', 'sandia', 'stanford', 'slow-5000', 'slow-16000', *('thx5-'+k for k in plan['thx5']),
    *('train-'+k for k in ('still', 'across', 'following', 'oblique')),
  }
  assert Counter(r['source'] for r in runs) == Counter({k: 3 for k in expected})
  for nodes, count in plan['grids']:
    assert {r['source'] for r in runs if r['nodes'] == nodes and r['stations'] == count} == expected
  ####
  trials = _csv(study.TRIALS)
  profiles = _csv(study.REGIONS)
  assert len(trials) == 180
  assert len(profiles) == 4*sum(r['status'] == 'computed' for r in trials)
  assert all(r['production_allowed'] == 'no' for r in [*trials, *profiles, *_csv(study.SCORES)])
  for r in runs:
    assert tuple(k['method'] for k in r['profiles']) == study.METHODS
    for v in r['profiles']:
      if v['status'] != 'computed':
        assert v['status'] == 'withheld' and v['reason'] and not (v['regions'] or v['checks'] or v['observations'])
        continue
      ####
      assert v['checks']['occupied_states'] > 0
      assert all(0 <= v['checks'][k] <= 1.e-7 for k in (
        'mass', 'energy', 'exhaust', 'momentum', 'relative_pressure', 'absolute_mach', 'relative_total_enthalpy'))
      assert [z['level'] for z in v['regions']] == plan['levels']
      previous = 0.
      for z in v['regions']:
        assert 0 < z['width_m'] and 0 < z['volume_m3'] and 0 < z['exhaust_kg'] <= z['gas_kg']
        assert z['censored'] == (z['end_m'] == r['window_m'])
        assert previous <= z['end_m'] <= r['window_m']
        assert z['minimum_exhaust_fraction'] >= z['level']
        for k in ('temperature_K', 'pressure_Pa', 'mach', 'density_kgpm3', 'speed_mps', 'exhaust_fraction'):
          assert 0. < z['minimum_'+k] <= z['mean_'+k] <= z['maximum_'+k]
        ####
        previous = z['end_m']
      ####
    ####
  ####
####


def test_velocity_and_concentration_evidence_are_not_interchangeable(report):
  runs = report['trials']
  for v in runs:
    name = v['source']
    a, _, b = v['profiles']
    if name.startswith('train-'):
      assert v['cycles'] > 1 and 0 < v['pressure_end_m'] < v['window_m']
      assert all(not q['observations'] for q in v['profiles'])
      continue
    ####
    assert v['pressure_end_m'] == v['cycles'] == 0
    assert all(q['status'] == 'computed' for q in v['profiles'])
    assert set(a['observations']) == set(b['observations'])
    for metric, old in a['observations'].items():
      assert b['observations'][metric]['requested'] == old['requested']
    ####
    if name == 'stanford':
      assert len(a['crossings']) == 6
      for part, measured in (('flush', 20.78), ('projecting', 19.87)):
        i, = (i for i, e in enumerate(a['crossings']) if e['level'] == .10 and e['kind'].startswith(part))
        assert a['crossings'][i]['measured_D'] == pytest.approx(measured, abs=.01)
        assert b['crossings'][i]['calculated_D'] < a['crossings'][i]['calculated_D']
        assert b['observations'][part+'_peak_tracer']['rms'] < a['observations'][part+'_peak_tracer']['rms']
        assert b['observations'][part+'_width_D']['rms'] > a['observations'][part+'_width_D']['rms']
      ####
    elif name == 'helium':
      assert a['crossings'][0]['level'] == .0125
      assert a['observations']['speed_radius_over_x']['pairs'] == 4
      assert b['observations']['axis_fraction']['pairs'] == 8
    elif name == 'sandia':
      assert sum(x['requested'] for k, x in a['observations'].items() if k != 'width_D') == 454
      assert a['observations']['width_D']['pairs'] == 6
      assert next(e for e in b['crossings'] if e['level'] == .1)['measured_D'] is None
    elif name.startswith('thx5-'):
      assert a['observations']['axis_mps']['pairs'] > 0
    ####
  ####
  result = study._decision(runs)
  assert result == report['decision'] and not result['eligible_to_review']
  assert len(result['tracer_wins']) == 21
####


def test_cannot_omit_one_trial_or_count_a_censored_cut_as_a_new_endpoint(report):
  plan = study.specification()
  spec = json.loads(study.slow.PROTOCOL.read_bytes())
  original = study.slow.launch(spec, spec['cases'][0], False, plan['shear'], *plan['grids'][0])
  row = next(r for r in report['trials'] if r['nodes'] == 64 and r['source'] == 'slow-5000')
  study._validate(plan, row, row['source'], original.case)
  with pytest.raises(ValueError, match='controls'):
    study._validate(plan, dict(row, profiles=row['profiles'][1:]), row['source'], original.case)
  ####
  broken = deepcopy(row)
  last = broken['profiles'][0]['regions'][-1]
  assert last['censored']
  last['censored'] = False
  with pytest.raises(ValueError, match='nested'):
    study._validate(plan, broken, row['source'], original.case)
  ####
####
