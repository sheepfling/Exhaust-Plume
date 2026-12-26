"""Reproduce pressure coverage and keep incomplete trials out of contraction scores."""

from __future__ import annotations

from collections import Counter
import csv
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path

import numpy as np
import pytest

from scripts import validate_core_shrinkage as study
from scripts.coverage_full import _round


def _csv(name):
  with (study.BASE/name).open(encoding='utf-8') as stream:
    return list(csv.DictReader(stream))
  ####
####


def test_recorded_surveys_use_the_fixed_geometry_source_and_peak_operator(tmp_path):
  p = study.protocol()
  settings = p['pressure']
  observed = study._measurements()
  expected = [(s['design_mach'], beta, page) for s in settings['new_surveys']
              for beta, page in zip(s['beta'], s['pdf_pages'], strict=True)]
  assert len(expected) == 13 and len(observed) == 20
  assert [(r['design_mach'], r['beta'], r['pdf_page']) for r in observed[:13]] == expected
  assert len({(r['design_mach'], r['beta']) for r in observed}) == 20
  empty = []
  for r in observed[:13]:
    assert 0. < r['axis']['x_rms_px'] < .5 and 0. <= r['axis']['p_rms_px'] < .6
    assert r['axis']['x_pitch_px'] > 0. and r['axis']['p_pitch_px'] < 0.
    x, y, mask = study._domain(r)
    assert np.allclose(np.diff(x), .1) and min(x) >= .5 and max(x) <= 20.
    assert np.all(y > 0.) and len(x) == len(y) == len(mask)
    if not np.any(mask):
      empty.append((r['design_mach'], r['beta']))
    ####
  ####
  assert empty == [(1.5, .8), (1.5, 1.5)]
  fake = tmp_path/'invalid.pdf'
  fake.write_bytes(b'no source')
  with pytest.raises(ValueError, match='archived NASA'):
    study.nozzles.extract(fake)
  ####
####


def test_pressure_tests_share_grid_conditions_and_are_independent_of_core_erosion():
  p = study.protocol()
  jobs = list(study.jobs(p))
  assert Counter(r[0] for r in jobs) == {'pressure': 224, 'spacing': 210}
  assert len(study._grids(p)) == 7
  observed = next(r for r in study._measurements() if r['design_mach'] == 1. and r['beta'] == .7)
  grid = study._grids(p)[0]
  trial, alternatives = study._pressure(p, observed, grid, .001)
  assert trial['stop'] == 'pressure-oscillation-decayed' and trial['consecutive_weak'] == 2
  assert trial['min_axial_mach'] >= 1.-1.e-8 and trial['max_relative_flux_error_bound'] <= 1.e-7
  assert [a['exponent'] for a in alternatives] == p['core_radius_exponents']
  assert all(a['coupled_flux_error_bound'] <= 1.e-7 for a in alternatives)
  assert all(a['decay_D'] < b['decay_D'] for a, b in zip(
    sorted(alternatives, key=lambda v: -v['exponent']), sorted(alternatives, key=lambda v: -v['exponent'])[1:]))
  stopped = next(r for r in study._measurements() if r['design_mach'] == 1.5 and r['beta'] == .4)
  failed, axes = study._pressure(p, stopped, grid, None)
  assert failed['stop'] == 'axial-sonic-limit' and not axes and failed['reference_decay_D'] is None
  with pytest.raises(ValueError, match='Incomplete pressure'):
    study._survey(p, observed, [(trial, alternatives)])
  ####
  with pytest.raises(ValueError, match='Wrong pressure trial'):
    study.assemble(p, [(dict(trial, rings=100), alternatives)], [])
  ####
####


def test_pressure_errors_use_identical_intervals_and_flag_missing_measurements():
  trial = dict(design_mach=1.5, beta=1., rings=64, step_divisor=1, log_density_drop=None, cells=5)
  predictions = [dict(exponent=k, decay_D=12., p_over_pa=[1., .9, 1.1], peaks_D=peaks, coupled_flux_error_bound=1.e-11)
                 for k, peaks in [(1., [2., 4.1, 6., 8.2]), (.5, [2.2, 4.4])]]
  values = list(study._pressure_scores(trial, predictions, np.ones(3), np.zeros(3, dtype=bool), [2., 4., 6.]))
  a, b = values
  assert a['extra_peaks'] == b['missing_peaks'] == 1
  assert a['common_intervals'] == b['common_intervals'] == 1
  assert a['spacing_rms_D'] == pytest.approx(.1) and b['spacing_rms_D'] == pytest.approx(.2)
  assert a['rms'] is None and b['rms'] is None
  assert a['all_rms'] == pytest.approx(sqrt(.02/3))
####


def test_published_pressure_and_spacing_scores_are_bound_to_both_inputs_and_all_trials():
  report = json.loads(study.RESULT.read_bytes())
  p = study.protocol()
  assert not report['production_claim_allowed']
  assert report['protocol_sha256'] == sha256(study.nozzles.PROTOCOL.read_bytes()).hexdigest()
  assert report['observations_sha256'] == sha256(study.nozzles.SOURCE.read_bytes()).hexdigest()
  for name, digest in report['files'].items():
    assert sha256((study.BASE/name).read_bytes()).hexdigest() == digest
  ####
  assert len(_csv('pressure_trials.csv')) == 224
  expected = 0
  for survey in report['surveys']:
    trials = survey['trials']
    assert len(trials) == (21 if survey['design_mach'] == 1. else 7)
    assert all(t['max_relative_flux_error_bound'] <= 1.e-7 for t in trials)
    complete = [t for t in trials if t['stop'] == 'pressure-oscillation-decayed']
    assert len(complete) == survey['decayed']
    assert all(t['consecutive_weak'] == 2 and t['last_peak_departure'] <= .01 for t in complete)
    assert (len(trials) == len(complete)) == survey['admitted'] == bool(survey['primary'])
    if survey['admitted']:
      expected += 4*len(trials)
      assert [r['exponent'] for r in survey['primary']] == p['core_radius_exponents']
      y, mask = np.array(survey['p_over_pa']), np.array(survey['eligible'])
      for variant in survey['primary']:
        error = np.array(variant['p_over_pa'])-y
        if np.any(mask):
          assert variant['rms'] == pytest.approx(np.sqrt(np.mean(error[mask]**2)), abs=1.e-7)
        else:
          assert variant['rms'] is None and variant['rms_range'] is None
        ####
        assert variant['all_rms'] == pytest.approx(np.sqrt(np.mean(error**2)), abs=1.e-7)
      ####
    ####
  ####
  assert len(_csv('pressure_scores.csv')) == expected
  periods = _csv('spacing_predictions.csv')
  assert len(periods) == 210
  parent = _csv_from_control()
  assert [dict((key, row[key]) for key in parent[0]) for row in periods
          if row['step_divisor'] == '1' and row['rings'] in {r['rings'] for r in parent}] == parent
  original = json.loads(study.spacing.RESULTS.read_bytes())
  for key, limit in [('parent', 15), ('extended', 21)]:
    scores = report['spacing'][key]
    assert len(scores['coverage']) == limit and scores['matched_settings'] == 9
    assert set(scores['scored_ratios']).isdisjoint(scores['unresolved_ratios'])
    assert len(scores['scored_ratios'])+len(scores['unresolved_ratios']) == 9
    assert [v['exponent'] for v in scores['variants']] == p['core_radius_exponents']
  ####
  reference = report['spacing']['parent']
  assert reference['variants'][0]['metrics'] == original['coupled']
  assert reference['scored_ratios'] == original['scored_ratios']
  assert all(row['period_k1_D'] == row['coupled_period_over_D'] for row in periods)
  for key in ('target', 'observation', 'measured'):
    assert not any(key in column for column in periods[0])
  ####
  template = Path(study.__file__).with_name('coverage_shrinkage.html').read_text(encoding='utf-8')
  assert template.replace('/* REPORT */', study.RESULT.read_text(encoding='utf-8')) == study.VIEW.read_text(encoding='utf-8')
####


def _csv_from_control():
  with study.spacing.PREDICTIONS.open(encoding='utf-8') as stream:
    return list(csv.DictReader(stream))
  ####
####


def test_weakening_contraction_changes_core_extent_without_moving_the_mixing_endpoint():
  report = json.loads(study.RESULT.read_bytes())
  assert len(report['example']) == 8
  for wind in (0., 50.):
    cases = {r['exponent']: r for r in report['example'] if r['crosswind_mps'] == wind}
    assert {r['cycles'] for r in cases.values()} == {14}
    assert len({r['retained_end_m'] for r in cases.values()}) == 1
    assert cases[.5]['decay_m'] > cases[1.]['decay_m'] > cases[1.5]['decay_m']
    assert cases[.5]['core_volume_m3'] > cases[1.]['core_volume_m3']
    for c in cases.values():
      assert c['decay_m'] == c['core_end_m'] < c['ten_end_m'] < c['retained_end_m']
      assert max(c['inventory_error_bound'], c['cell_error_bound'], c['coupled_flux_error_bound']) <= 1.e-7
      assert _round(c['layer_gas_mass_kg']+c['core_gas_mass_kg']) == pytest.approx(c['retained_gas_mass_kg'], rel=2.e-7)
    ####
  ####
####
