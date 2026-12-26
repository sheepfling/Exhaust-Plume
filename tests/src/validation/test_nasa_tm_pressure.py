"""Protect the nozzle-exit coordinate of the digitized mean pressure survey."""

from __future__ import annotations

import csv
from hashlib import sha256
import json
from pathlib import Path

import pytest

from scripts.digitize_nasa_tm_84521_centerline import DEFAULT_RELATIVE_DIR, digitize

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / DEFAULT_RELATIVE_DIR


def test_nasa_centerline_ticks_match_printed_labels_and_same_point_query():
  crop = SOURCE / 'plot_crop_printed_page_28.png'
  assert sha256(crop.read_bytes()).hexdigest() == 'f819eadd2d26f609f8ac68fb2f2e05a54d4a895f2e79aad64c93f58f22c4ce47'
  result = digitize(crop, .1, None)
  meta = result['metadata']
  axis = meta['axis_calibration']
  for x, pixel in ((0, 161.), (5, 315.), (15, 622.), (30, 1083.)):
    assert axis['x_pixel_intercept_for_x_over_d_zero']+axis['x_pixels_per_diameter']*x == pytest.approx(pixel, abs=2.)
  ####
  # A constant two-tick offset leaves a least-squares tick-spacing check unchanged.
  assert meta['first_centerline_peak_proxy']['x_over_d'] == pytest.approx(2.88266, abs=.00001)
  assert meta['first_post_peak_pressure_minimum']['x_over_d'] == pytest.approx(4.11913, abs=.00001)
  with (SOURCE / 'centerline_pressure_profile.csv').open(newline='') as stream:
    saved = list(csv.DictReader(stream))
  ####
  assert len(saved) == len(result['profile_rows']) == 320
  for new, old in zip(result['profile_rows'], saved, strict=True):
    assert new['x_over_d'] == pytest.approx(float(old['x_over_d']), abs=1.e-10)
    assert new['p_over_pa'] == pytest.approx(float(old['p_over_pa']), abs=1.e-9)
  ####
  comparison = json.loads((SOURCE / 'basic_shock_cell_comparison_candidate.json').read_bytes())
  assert comparison['source_data_sha256'] == sha256((SOURCE / 'pressure_extrema.csv').read_bytes()).hexdigest()
  assert comparison['pressure_amplitude_diagnostic']['query_x_over_d'] == pytest.approx(meta['first_post_peak_pressure_minimum']['x_over_d'])
  assert comparison['predicted_feature']['feature_residual_x_over_d'] == pytest.approx(2.10277, abs=1.e-5)
  assert not comparison['acceptance']['production_claim_allowed']
####


def test_predeclared_cases_keep_original_pressure_coordinates_and_unresolved_outcomes():
  import math

  from scripts.digitize_nasa_tm_84521_series import BASE, RESULT, SOURCE as SURVEYS, _content, compare, protocol

  settings = protocol()
  groups = [set(settings[k+'_beta']) for k in ('development', 'transfer', 'challenge')]
  assert sum(map(len, groups)) == len(set.union(*groups)) == 7
  observations = json.loads(SURVEYS.read_bytes())
  report = json.loads(RESULT.read_bytes())
  assert sha256(SURVEYS.read_bytes()).hexdigest() == report['observations_sha256']
  assert sha256((BASE / 'protocol.json').read_bytes()).hexdigest() == report['protocol_sha256']
  assert not report['production_claim_allowed'] and not settings['production_claim_allowed']
  assert {r['beta'] for r in observations} == set.union(*groups)
  assert [r['pdf_page'] for r in observations] == [27, 28, 29, 30, 30, 31, 32]
  chart = (ROOT / 'docs/coverage/pressure.html').read_text(encoding='utf-8')
  template = (ROOT / 'scripts/coverage_pressure.html').read_text(encoding='utf-8')
  assert chart == template.replace('/* REPORT */', _content(report))
  for row, recorded in zip(observations, report['results'], strict=True):
    assert row['beta'] == recorded['beta']
    if 'axis' in row:
      assert abs(row['axis']['x_zero_px']-row['trace_pixels_x_inclusive'][0]) < 5
      assert 30 < row['axis']['x_pitch_px'] < 31.5 and row['axis']['p_pitch_px'] < 0.
    ####
    fresh = compare(row, settings)
    assert json.loads(_content(fresh)) == recorded
    assert recorded['x_over_d'][0] == .5 and recorded['x_over_d'][-1] == min(20., row['x_over_d'][-1])
    assert recorded['eligible'] == [span <= 8. for x, span in zip(row['x_over_d'], row['span_px'], strict=True) if .5 <= x <= 20.]
    assert [g['rings'] for g in recorded['grids']] == [32, 64, 96]
    if recorded['route'] != 'train':
      assert recorded['prediction'] is recorded['score'] is None
      assert any(g['reference_decay_m'] is None for g in recorded['grids'])
      continue
    ####
    assert all(g['reference_decay_m'] is not None for g in recorded['grids'])
    error = [p-a for p, a, ok in zip(recorded['prediction']['p_over_pa'], recorded['measured_p_over_pa'], recorded['eligible'], strict=True) if ok]
    assert recorded['score']['n'] == len(error)
    assert recorded['score']['rms'] == pytest.approx(math.sqrt(sum(v*v for v in error)/len(error)), abs=1.e-8)
  ####
  results = {r['beta']: r for r in report['results']}
  assert [r['beta'] for r in report['results'] if r['score']] == [1.72, 1.85, 2.]
  assert results[1.6]['status'] == 'grid-disagreement'
  assert results[1.72]['score']['missing_peaks'] == 3
  assert results[1.85]['score']['n'] == 10
  assert results[2.]['score']['n'] == 23
  assert all(v < 0 for v in results[2.]['score']['spacing_error_over_d'])
####


def test_pressure_mesh_extension_scores_every_grid_or_none_with_the_original_observation_mask():
  import math

  from scripts.digitize_nasa_tm_84521_series import RESULT, SOURCE as SURVEYS, _content, protocol, refinement

  settings = protocol()
  observations = json.loads(SURVEYS.read_bytes())
  report = json.loads(RESULT.read_bytes())
  for obs, original, extended in zip(observations, report['results'], report['refinement'], strict=True):
    assert extended['beta'] == obs['beta'] == original['beta']
    assert extended['max_steps'] == 75000
    assert json.loads(_content(refinement(obs, settings))) == extended
    grids = extended['grids']
    assert [g['rings'] for g in grids] == [32, 64, 96, 128, 192]
    passed = all(g['reference_decay_m'] is not None for g in grids)
    assert passed == (extended['status'] == 'pressure-oscillation-decayed')
    if not passed:
      assert all(g['score'] is None and g['prediction'] is None for g in grids)
      continue
    ####
    assert grids[1]['score'] == original['score']
    assert grids[1]['prediction'] == original['prediction']
    measured = original['measured_p_over_pa']
    for g in grids:
      s, p = g['score'], g['prediction']
      assert p['complete_cells'] == g['cells'] and p['shock_end_over_d'] > 0
      residuals = [a-b for a, b, ok in zip(p['p_over_pa'], measured, original['eligible'], strict=True) if ok]
      assert s['n'] == len(residuals) and s['n'] == original['score']['n']
      assert s['rms'] == pytest.approx(math.sqrt(sum(r*r for r in residuals)/len(residuals)), abs=1.e-8)
      assert s['bias'] == pytest.approx(sum(residuals)/len(residuals), abs=1.e-8)
    ####
  ####
####
