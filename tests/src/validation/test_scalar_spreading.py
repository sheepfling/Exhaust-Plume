"""The mass fraction fit checks interpolation, the grid checks conservation separately."""

from hashlib import sha256
import json
from math import sqrt

import numpy as np
import pytest

from scripts import validate_mixing_profiles as velocity
from scripts import validate_scalar_spreading as scalar


@pytest.fixture(scope='module')
def run():
  data = scalar.PROTOCOL.read_bytes()
  digest = sha256(data).hexdigest()
  assert digest == 'd765d4d6eab1a8f4a662f3f34ef54b56b67434ac95af9857346551440a01c565'
  result = scalar.study(data)
  assert result['protocol_sha256'] == digest
  assert not result['production_claim_allowed']
  assert scalar.render(result) == scalar.RESULT.read_text()
  return json.loads(data), result
####


def test_no_extrapolation_of_reported_fit(run):
  protocol, report = run
  assert [r['reynolds'] for r in report['cases']] == [5000, 16000]
  for spec, case, expected in zip(protocol['cases'], report['cases'], (45.356, 48.0365), strict=True):
    low, middle, high = case['reference_10_D']
    assert middle == pytest.approx(expected)
    assert low < middle < high
    assert high-middle == pytest.approx(10*spec['decay_plus_minus']*spec['momentum_over_exit'])
    # Truncate the survey before the fitted crossing. Disallow a comparison.
    assert scalar.reported_crossing(dict(spec, x_over_D=[20., 40.]), .1) is None
    for level in (.5, .05, .01):
      assert scalar.reported_crossing(spec, level) is None
    ####
  ####
####


def test_recover_all_observation_scores_and_grid_checks(run):
  params, report = run
  settings = params['controls']
  expected = {(mode, shear, n, k)
              for mode in ('physical', 'momentum')
              for shear in (settings['reference_shear'], *settings['shear_sensitivity'])
              for n, k in settings['aligned_ring_and_station_trials']}
  for spec, case in zip(params['cases'], report['cases'], strict=True):
    keys = {(t['diameter'], t['shear'], t['rings'], t['stations']) for t in case['trials']}
    assert keys == expected
    assert len(case['trials']) == len(keys)
    for t in case['trials']:
      diameter = spec['exit_in']*.0254
      if t['diameter'] == 'momentum':
        jet, ambient = spec['molar_mass_gpmol']
        diameter *= spec['momentum_over_exit']*sqrt(ambient/jet)
      ####
      assert t['modeled_diameter_m'] == pytest.approx(diameter)
      assert t['balance_error_bound'] <= 1.e-9
      assert t['analytical_length_error_bound'] <= 1.e-7
      lengths = [t['length_D'][key] for key in ('0.5', '0.1', '0.05', '0.01')]
      assert np.all(np.diff(lengths) > 0)
      assert t['length_10_relative_error'] == pytest.approx(lengths[1]/case['reference_10_D'][1]-1)
      assert [s['x_D'] for s in t['samples']] == spec['x_over_D']
      x = np.asarray(spec['x_over_D'])-spec['origin_D']
      diff = np.array([s['center'] for s in t['samples']])-spec['decay']*spec['momentum_over_exit']/x
      assert t['center_fraction_errors']['bias'] == pytest.approx(np.mean(diff))
      assert t['center_fraction_errors']['rms'] == pytest.approx(np.linalg.norm(diff)/sqrt(len(x)))
      if spec['reynolds'] == 5000:
        error = np.array([s['half_radius_D'] for s in t['samples']])-params['half_width']['eta']*x
        assert t['half_radius_errors_D']['bias'] == pytest.approx(np.mean(error))
        assert t['half_radius_errors_D']['rms'] == pytest.approx(np.linalg.norm(error)/sqrt(len(x)))
      else:
        assert t['half_radius_errors_D'] is None
      ####
    ####
  ####
####


def test_fast_jet_control_retains_all_ten_original_channels(run):
  params, report = run
  check = report['velocity_check']
  assert check['protocol_sha256'] == sha256(velocity.PROTOCOL.read_bytes()).hexdigest()
  original = json.loads(velocity.RESULT.read_bytes())['runs']['radial-32']
  assert len(check['trials']) == 8
  trial = next(t for t in check['trials'] if t['shear'] == params['controls']['reference_shear'] and not t['aligned'])
  for key, group in [('eggers', 'development'), ('thx5', 'transfer')]:
    for channel, stats in original[group]['scores'].items():
      assert trial[key][channel] == pytest.approx(stats)
      assert all(t[key][channel]['points'] == stats['points'] for t in check['trials'])
    ####
  ####
  for t in check['trials']:
    assert (t['rings'], t['stations']) == ((128, 1281) if t['aligned'] else (32, 1601))
  ####
####


def test_constant_shear_improvement_does_not_transfer(run):
  _, report = run
  for case in report['cases']:
    rows = sorted((r for r in case['trials'] if r['diameter'] == 'physical' and r['rings'] == 128),
                  key=lambda r: r['shear'])
    errors = [r['length_10_relative_error'] for r in rows]
    assert np.all(np.diff(errors) < 0.)
    assert .78 < errors[0] < .85
    assert .06 < errors[-1] < .11
  ####
  fast = [r for r in report['velocity_check']['trials'] if r['aligned']]
  assert np.all(np.diff([r['thx5']['u_mps']['rms'] for r in fast]) > 0.)
  assert np.all(np.diff([r['eggers']['r5_over_R']['rms'] for r in fast]) > 0.)
  assert fast[0]['thx5']['u_mps']['rms'] < 31
  assert fast[-1]['thx5']['u_mps']['rms'] > 74
####


def test_scalar_chart_uses_the_saved_calculations():
  text = (scalar.ROOT/'docs/coverage/mixing.html').read_text()
  data = json.loads(text.split('id="scalarData">')[1].split('</script>')[0])
  assert data == json.loads(scalar.RESULT.read_bytes())
####
