"""Reproduce the registered still-air comparison and its sampling rules."""

from hashlib import sha256
import json

import numpy as np
import pytest

from scripts import validate_mixing_profiles as check


@pytest.fixture(scope='module')
def report():
  assert sha256(check.PROTOCOL.read_bytes()).hexdigest() == 'd40ac8d8a28f03cb18de75e84cb60daff83516768c0af96b7f4c9788450a81b9'
  return check._rounded(check.comparison())
####


def test_offline_report_and_chart_are_reproducible(report):
  assert report == json.loads(check.RESULT.read_bytes())
  chart = check.ROOT/'docs/coverage/mixing.html'
  assert check.render_chart(report) == chart.read_text(encoding='utf-8')
  assert report['protocol_sha256'] == sha256(check.PROTOCOL.read_bytes()).hexdigest()
  assert not report['production_claim_allowed']
  for name, run in report['runs'].items():
    for trial in run.values():
      assert 0 < trial['maximum_flux_error_bound'] <= 1.e-8
      config = trial['config']
      assert config['tail_stations'] == 1601 and config['wind_mps'] == [0., 0., 0.]
      if name == 'uniform':
        assert config['profile'] is None
      else:
        assert config['profile']['nodes'] == int(name.split('-')[1])
        assert config['profile']['rim_fraction'] == .01
      ####
    ####
  ####
####


def _score_again(rows, score):
  samples = np.asarray(rows)
  errors = samples[:, 2]-samples[:, 1]
  assert score['points'] == len(rows)
  assert score['rms'] == pytest.approx(np.linalg.norm(errors)/np.sqrt(len(rows)), abs=1.e-7)
  assert score['bias'] == pytest.approx(np.mean(errors), abs=1.e-7)
  assert score['max_abs'] == pytest.approx(max(abs(errors)), abs=1.e-7)
####


def test_eggers_uses_original_stations_repeated_radii_and_boundary_samples(report):
  params = json.loads(check.PROTOCOL.read_bytes())
  raw = check._load(params['development'], check.load_nasa_eggers_subset)
  for key in ('uniform', 'radial-32'):
    result = report['runs'][key]['development']
    assert len(result['centerline']) == len(result['half_radius']) == 30
    assert [r[:2] for r in result['centerline']] == [[x, u] for x, u, _ in raw.axial.rows]
    assert [r[:2] for r in result['half_radius']] == [[x, r] for x, _, r in raw.axial.rows]
    _score_again(result['centerline'], result['scores']['centerline_U_over_Ue'])
    _score_again(result['half_radius'], result['scores']['r5_over_R'])
    radial = []
    for (x, *_), station in zip(raw.axial.rows, result['profiles'], strict=True):
      assert station['x_over_radius'] == x
      actual = raw.exact_profile_station(x)
      assert [r[:2] for r in station['u_over_ue']] == [list(r[:2]) for r in actual.rows]
      radial.extend(station['u_over_ue'])
    ####
    assert len(radial) == 919
    assert sum(r[-1] for r in radial) == result['radial_inside']
    _score_again(radial, result['scores']['u'])
  ####
####


def test_thx5_includes_ambient_rows_and_uses_actual_piv_planes(report):
  run = report['runs']['radial-32']['transfer']
  for key, count, inside in (('u_mps', 2196, 1181), ('temperature_K', 97, 95), ('density_kgpm3', 97, 95)):
    sections = run['profiles'][key]
    assert len(sections) == 9
    samples = [r for station in sections for r in station['values']]
    assert len(samples) == count
    assert sum(r[-1] for r in samples) == inside == run['scores'][key]['inside']
    _score_again(samples, run['scores'][key])
    if key == 'u_mps':
      assert all(not p['omitted'] for p in sections)
      assert all(u == 0. for _, _, u, wet in samples if not wet)
      for p in sections:
        assert p['offset_over_d'] == pytest.approx(p['x_over_d']-p['target_over_d'], abs=1.e-7)
        assert 0 < abs(p['offset_over_d']) < .013
      ####
    else:
      assert [p['x_over_d'] for p in sections] == [1, 2, 4, 6, 8, 10, 12, 16, 20]
    ####
  ####
####


def test_diagnostics_compare_ten_channels_and_report_nonmonotone_width_error(report):
  runs = report['runs']
  scores = [(kind, name) for kind, run in runs['uniform'].items() for name in run['scores']]
  assert len(scores) == 10
  for kind, key in scores:
    assert runs['radial-32'][kind]['scores'][key]['rms'] < runs['uniform'][kind]['scores'][key]['rms']
  ####
  width = [runs[f'radial-{n}']['development']['scores']['r5_over_R']['rms'] for n in (16, 32, 64)]
  assert width[0] > width[1] < width[2]
  assert runs['radial-32']['transfer']['scores']['u_mps']['max_abs'] > 160.
####
