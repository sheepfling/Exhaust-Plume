"""Directly opposed jets must expose profile errors before their drawing limit."""

from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.models.plume.counterflow import CounterflowCase, solve_counterflow
from exhaust_plume.models.plume.full_source import FullPlumeCase, PlumeMixing
from scripts import validate_counterflow_profiles as jets, validate_counterflow_width as widths

BASE = Path(__file__).resolve().parents[3]/'fixtures/products/visual_full_v1.json'


def _reference(ratio, start, u):
  # Pressure-matched subsonic discharge with the same exit and ambient
  # density. Velocity and length units cancel in this model comparison.
  base = FullPlumeCase.model_validate_json(BASE.read_bytes(), strict=True)
  p, t, diameter = 101325., 300., .005
  gamma = base.gas.gamma
  tr = 1.+.5*(ratio*u)**2/(t*base.gas.specific_heat_pressure_JpkgK)
  data = base.model_dump()
  data.update(ambient_temperature_K=t, ambient_pressure_Pa=p, wind_mps=(0., 0., 0.),
              total_temperature_K=t*tr, total_pressure_Pa=p*tr**(gamma/(gamma-1.)),
              verification_rings=(), tail_stations=257)
  data['geometry'] = dict(throat=data['geometry']['throat'], family='circular-convergent', geometry_id='cold')
  data['geometry']['throat'].update(area_m2=np.pi*diameter**2/4., profile_id='round')
  data['profile'].update(nodes=128, concentration_edges=(.5, .2, .1, .05, .01))
  data['mixing'].update(initial_development=start)
  case = CounterflowCase.from_still(FullPlumeCase.model_validate(data), u)
  solution = solve_counterflow(case)
  flow = solution.flow
  assert flow.core.route == 'subsonic'
  ref = jets.uniform(ratio, PlumeMixing(initial_development=start))
  assert solution.balance.forward_limit_m/diameter == pytest.approx(ref.forward_limit_m, rel=1.e-10)
  return flow, ref, diameter, u
####


@pytest.mark.parametrize('ratio', [2.4, 3.4, 5.5, 7.8])
@pytest.mark.parametrize('start', [.1, 1.])
def test_equal_density_check_matches_the_forward_solver(ratio, start):
  flow, ref, diameter, u = _reference(ratio, start, 20.)
  xs = flow.sections.arc_m/diameter
  assert len(xs) >= 257
  assert flow.profile is not None
  # For each physical ring, compare the exact ramp at that ring's
  # stored concentration. At a pure plateau the first nonempty ring
  # also equals the centerline value.
  for i in range(1, len(xs), 9):
    x = min(xs[i], ref.forward_limit_m)
    a = jets.profile(ref, x)
    b = ref.imported_at(x)
    assert 1./(1.+b) == pytest.approx(flow.sections.layer_exhaust_fraction[i], rel=1.e-9)
    ring = flow.profile
    indices = np.diff(ring.outer_radius_m[i], prepend=0.) > 0.
    f = ring.exhaust_fraction[i, indices]
    v = ring.velocity_mps[i, indices]/(ratio*u)
    assert np.allclose(v, f*(1.-b/ratio), rtol=1.e-9, atol=1.e-10)
    assert max(f) <= a['concentration']+1.e-10
    assert max(v) <= a['velocity']+1.e-10
    if a['concentration'] == 1.:
      assert max(f) == pytest.approx(1.)
      assert max(v) == pytest.approx(a['velocity'])
    ####
  ####
  assert jets.profile(ref, ref.forward_limit_m) == pytest.approx(jets.floor(ratio))
  with pytest.raises(ValueError, match='outside'):
    jets.profile(ref, ref.forward_limit_m*1.01)
  ####
####


def test_observations_remain_distinct_and_withholding_is_explicit():
  data = jets.compare()
  assert not data['production_claim_allowed']
  assert len(data['pairs']) == 794
  assert len(data['summaries']) == 32
  for mode in ('default', 'developed'):
    rows = [r for r in data['pairs'] if r['uptake'] == mode]
    assert len(set((r['signal'], r['stroke']) for r in rows)) == len(rows) == 397
    assert sum(r['shared'] for r in rows) == 152
    assert sum(r['paired'] for r in rows) == (277 if mode == 'default' else 152)
    for r in rows:
      assert not r['production_claim_allowed']
      assert r['paired'] == (r['x_D'] <= min(r['speed_cut_D'], r['observed_zero_D']))
      assert r['paired'] == (r['residual_over_exit'] is not None)
      if r['paired']:
        assert r['predicted_over_exit'] >= r['floor_over_exit']-1.e-12
        assert r['residual_over_exit'] == pytest.approx(r['predicted_over_exit']-r['observed_over_exit'])
      else:
        assert r['predicted_over_exit'] is None and r['symbol_overlaps'] is None
      ####
      if r['below_floor']:
        assert r['symbol_overlaps'] is False
        assert r['observed_over_exit']+r['y_allowance_over_exit'] < r['floor_over_exit']
      ####
    ####
  ####
  for signal, scoped, below in (('velocity', 130, 48), ('concentration', 138, 88)):
    tests = [r for r in data['summaries'] if r['domain'] == 'forward' and r['uptake'] == 'default'
             and r['signal'] == signal]
    assert sum(r['below_floor'] for r in tests) == below
    assert sum(r['fully_inside'] for r in tests) == scoped
    assert all(.21 <= r['mean_absolute'] < .36 and r['mean_residual'] > 0. for r in tests)
  ####
  for path, doc in jets.build().items():
    assert path.read_bytes() == doc.encode('utf-8')
  ####
####


def test_jet_check_refuses_changed_source_and_missing_pressure_head(tmp_path):
  source = tmp_path/'other.pdf'
  source.write_bytes(b'%PDF-')
  with pytest.raises(ValueError, match='2011'):
    jets.study.extract(source)
  ####
  with pytest.raises(ValueError, match='No forward'):
    jets.floor(1.)
  ####
####


@pytest.mark.parametrize('ratio', [2.9, 5.1])
def test_counterflow_20_percent_diameters_agree_with_aligned_low_speed_rings(ratio):
  flow, ref, diameter, _ = _reference(ratio, .1, 1.)
  assert flow.profile is not None
  ring = flow.profile
  previous = 0.
  bound = widths.limit(ratio, .2)
  for i in range(1, len(flow.sections.arc_m), 5):
    case = flow.sections.arc_m[i]/diameter
    b = ref.imported_at(min(case, ref.forward_limit_m))
    expected = widths.width(ratio, min(b, ref.forward_import), .2)
    selected = ring.exhaust_fraction[i] >= .2
    actual = 2.*ring.outer_radius_m[i][selected].max()/diameter
    # The native state uses the ideal gas energy equation at finite speed.
    assert actual == pytest.approx(expected, rel=.0002)
    assert previous <= expected <= bound
    previous = expected
  ####
####


def test_width_bound_for_arbitrary_flux_profiles_and_its_two_exact_limits():
  for ratio in (2.9, 5.1):
    mean = 2./(1.+ratio)
    for threshold in (.1, .2, .5, .8, 1.):
      # Maximum cross section for mean >= threshold comes from two
      # concentrations at the threshold and unity. For smaller means,
      # approach a mix at the threshold and a limiting zero fraction.
      if mean >= threshold:
        share = (1.-mean)/(1.-threshold)
        limit = share/threshold+1.-share
      else:
        limit = mean/threshold**2
      ####
      assert widths.profile_bound(ratio, threshold)**2 == pytest.approx(ratio*limit)
      for b in np.linspace(0., (ratio-1.)/2., 61):
        assert widths.width(ratio, b, threshold) <= widths.profile_bound(ratio, threshold)+1.e-12
      ####
    ####
  ####
  assert widths.width(2.9, 0., .2) == 1.
  assert widths.width(5.1, 2., .9) == 0.
  with pytest.raises(ValueError, match='monotone'):
    widths.limit(7.8, .5)
  ####
  for a, b, c in [(2.9, 1., .2), (1., 0., .5), (2.9, 0., 1.1)]:
    with pytest.raises(ValueError):
      widths.width(a, b, c)
    ####
  ####
####


def test_width_screen_includes_the_published_cuts_and_known_optical_interference():
  data = widths.compare()
  assert len(data['rows']) == 16
  nominal = [r for r in data['rows'] if r['uptake'] == 'default']
  assert [r['panel'] for r in nominal if r['scored']] == ['5a', '5b', '5c', '6b']
  assert [r['panel'] for r in nominal if r['beyond_profile_bound'] and r['scored']] == ['5b', '5c']
  for r in data['rows']:
    assert r['lower_D'] < r['observed_D'] < r['upper_D']
    assert r['inside'] == (r['x_D'] <= min(r['speed_cut_D'], r['observed_zero_D']))
    assert r['scored'] == (r['inside'] and r['labelled'])
    if not r['inside']:
      assert all(r[k] is None for k in ['error_D', 'predicted_D', 'overlaps', 'beyond_profile_bound'])
    elif r['labelled']:
      assert r['predicted_D'] <= r['ceiling_D'] < r['lower_D']
    ####
    assert not r['production_claim_allowed']
  ####
  values = {(r['uptake'], r['selection']): r for r in data['summary']}
  assert values['default', 'labelled']['mean_relative_error'] == pytest.approx(-.6071, abs=.0001)
  assert values['default', 'without-outlet-hump']['stations'] == 3
  assert values['default', 'shared-labels']['panels'] == values['full-uptake', 'shared-labels']['panels'] == '5a/6b'
  for path, content in widths.build().items():
    assert path.read_text(encoding='utf-8') == content
  ####
####
