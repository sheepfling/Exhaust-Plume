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


@pytest.fixture(scope='module')
def cold_archive():
  from scripts import validate_counterflow_return as study
  return study.saved_fields()
####


@pytest.fixture(scope='module')
def return_field(cold_archive):
  from scripts import validate_counterflow_return as study
  grid, _, re, state = study.unpack_flow(cold_archive['2.9/16/1/linked'])
  return grid.dye(state, re)
####


def test_cold_pressure_continuation_recomputes_the_flow_and_the_tracer(cold_archive):
  from scripts.counterflow_return import ReturnGrid, conditioned, continuation
  from scripts import validate_counterflow_return as study

  grid = ReturnGrid(2.4)
  anchors = {}
  for re, state in continuation(grid):
    _, _, _, old = study.unpack_flow(cold_archive[f'2.4/8/1/{re}'])
    assert np.allclose(state, old, rtol=1.e-7, atol=1.e-7)
    anchors[re] = state
    result = grid.dye(state, re)
    assert result.audit()['tracer_error'] < 1.e-9
    assert result.zero == pytest.approx(grid.penetration(old), rel=1.e-7)
  ####
  for target in (0., 99.):
    with pytest.raises(ValueError, match='outside'):
      conditioned(grid, target, anchors[32], anchors[64])
    ####
  ####
  target = study.measured_target(2.4, study.observations())
  re, state = conditioned(grid, target, anchors[32], anchors[64])
  assert 32. < re < 64.
  assert abs(grid.penetration(state)-target) < 1.e-5
  assert grid.dye(state, re).audit()['volume_error'] < 1.e-8
####


def test_cold_pressure_and_advection_share_the_discrete_derivative():
  from scripts.counterflow_return import ReturnGrid
  for ratio, cells in [(0., 8), (1., 3), (float('inf'), 8), (1., 5)]:
    with pytest.raises(ValueError):
      ReturnGrid(ratio, cells)
    ####
  ####
  grid = ReturnGrid(2., 4)
  rng = np.random.default_rng(184)
  base = rng.normal(size=grid.speeds+grid.volumes)
  step = rng.normal(size=base.shape)
  residual, jac = grid.system(base, 32.)
  assert np.isfinite(residual).all()
  eps = 3.e-6
  plus, _ = grid.system(base+eps*step, 32.)
  minus, _ = grid.system(base-eps*step, 32.)
  assert np.allclose(jac@step, (plus-minus)/(2.*eps), rtol=3.e-7, atol=1.e-7)
  assert (jac[:grid.speeds, grid.speeds:]+grid.div.T).nnz == 0
  assert (jac[grid.speeds:, :grid.speeds]-grid.div).nnz == 0
  assert grid.injection.sum() == pytest.approx(.5*np.pi)
  with pytest.raises(ValueError):
    grid.solve(0.)
  ####
  with pytest.raises(ValueError):
    grid.solve(32., np.zeros(5))
  ####
####


def test_return_grid_excludes_the_body_and_gives_each_point_one_owner(return_field):
  f = return_field
  g = f.grid
  assert f.at(-1., .2) is None
  assert f.at(g.x[0]-.01, 0.) is None
  assert f.at(1., g.r[-1]+1.e-9) is None
  assert f.at(g.x[-1], g.r[-1])['returning']
  with pytest.raises(ValueError):
    f.at(.5, -.1)
  ####
  assert f.at(0., 0.)['i'] == g.lip
  assert f.at(-.1, .5)['j'] == g.nozzle
  assert f.at(0., 0.)['axial'] > 0.
  # The returning annulus and lip-side entrainment share this station.
  assert f.at(-.1, .55)['axial'] > 0.
  assert f.at(-.1, 1.3)['axial'] < 0.
  assert f.at(-.1, 1.3)['tracer'] > .1
  sections = f.sections()
  assert all(np.array_equal(np.isfinite(field), g.fluid) for field in sections)
  for i, j in zip(*np.where(g.fluid), strict=True):
    # Interior faces follow the same half-open rule on both axes.
    owner = f.at(g.x[i], g.r[j])
    assert owner['i'] == i and owner['j'] == j
    assert all(owner[k] == q[i, j] for k, q in zip(('tracer', 'axial', 'radial', 'pressure'), sections, strict=True))
    assert owner['production_claim_allowed'] is False
  ####
####


def test_return_resolves_both_flow_directions_but_an_open_dye_region_stays_open(return_field):
  f = return_field
  q = f.volume(.1)
  assert 7. < f.zero < q['x_max_D']
  assert q['x_min_D'] < 0. and not q['open_back']
  assert .66 < q['returning_D3']/q['volume_D3'] < .69
  assert f.volume(.01)['open_back']
  assert f.width(4.) == pytest.approx(4.2, abs=.02)
  assert f.width(8.) == 0.
  assert f.value('velocity', f.zero) == pytest.approx(0., abs=1.e-12)
  assert f.value('concentration', f.zero) > 0.
  for fun in [lambda: f.value('velocity', -1.), lambda: f.width(-1.), lambda: f.width(2., 0.), lambda: f.volume(0.)]:
    with pytest.raises(ValueError):
      fun()
    ####
  ####
####


def test_a_mismatched_signed_field_cannot_pass_the_budget(return_field):
  from dataclasses import replace
  f = return_field
  assert all(0. <= e < 1.e-7 for k, e in f.audit().items() if k.endswith('_error'))
  with pytest.raises(ArithmeticError):
    replace(f, tracer=f.tracer*.95).audit()
  ####
  with pytest.raises(ArithmeticError):
    replace(f, reynolds=f.reynolds*1.1).audit()
  ####
  wrong = f.state.copy()
  wrong[f.grid.u[0, -1]] = .5
  with pytest.raises(ValueError, match='incoming stream'):
    replace(f, state=wrong).audit()
  ####
  wrong = f.state.copy()
  wrong[-1] += .1
  with pytest.raises(ArithmeticError):
    replace(f, state=wrong).audit()
  ####
  with pytest.raises(ValueError):
    replace(f, tracer=np.full_like(f.tracer, 1.1)).audit()
  ####
####


def test_cold_study_preserves_the_measured_axes_and_keeps_penetration_inputs_out_of_the_score(cold_archive):
  from scripts import validate_counterflow_return as study
  obs = study.observations()
  assert study.measured_target(5., obs) == 13.4
  for ratio in (.5, 31.):
    with pytest.raises(ValueError, match='extrapolation'):
      study.measured_target(ratio, obs)
    ####
  ####
  records, points = study.replay(cold_archive)
  assert records['production_claim_allowed'] is False
  assert len(records['fields']) == 93 and len(records['cases']) == 187
  assert len(records['regions']) == 935 and len(points) == 9020
  assert not any(r['production_claim_allowed'] for r in points)
  assert all(r['treatment'] != 'linked' for r in points if r['signal'] == 'penetration')
  summary = {r['signal']: r for r in records['summary'] if r['resolution'] == 16 and r['treatment'] == 'linked' and r['schmidt'] == .7}
  assert {k: s['samples'] for k, s in summary.items()} == {'velocity': 204, 'concentration': 193, 'width': 6, 'inferred': 2}
  assert summary['width']['zero_values'] == 2
  assert .42 < summary['width']['mean_absolute'] < .43
  assert [sum(r['open_back'] for r in records['regions'] if r['level'] == level)
          for level in study.LEVELS] == [0, 0, 15, 72, 183]
  for path, content in study.outputs(records, points).items():
    assert path.read_text(encoding='utf-8') == content
  ####
####


def test_cold_glbs_are_bound_to_the_pressure_and_tracer_inventory():
  import json
  from hashlib import sha256
  from scripts import validate_counterflow_return as study

  mesh = json.loads((study.OUTPUT/'mesh_checks.json').read_text(encoding='utf-8'))
  assert mesh['sha256'] == sha256(study.PAGE.read_bytes()).hexdigest()
  assert mesh['production_claim_allowed'] is False
  assert mesh['fields'] == 187
  assert mesh['meshes'] == 2*mesh['regions'] == 1870
  assert mesh['open_regions'] == 270
  assert mesh['triangles'] == 27838752
  assert mesh['peak_relative_volume_error'] < .00161
####


@pytest.fixture(scope='module')
def gas_archive():
  from scripts import validate_gas_return as study
  return study.read_archive()
####


def test_gas_admission_keeps_the_opposing_stream_subsonic_and_the_jet_hotter_in_total():
  from scripts.gas_return import GasGrid, Stream
  for args in ((0., 100., 800.), (100., 100., 800.), (50., 700., 800.), (400., 500., 800.), (50., 100., 200.)):
    with pytest.raises(ValueError):
      Stream(*args)
    ####
  ####
  with pytest.raises(ValueError):
    GasGrid.external(Stream(50., 100., 800.), 5)
  ####
  with pytest.raises(ValueError):
    GasGrid.external(Stream(50., 100., 800.), 4, tube=.4)
  ####
####


def test_gas_newton_step_includes_transport_and_both_inlet_density_conditions(gas_archive):
  from scripts import validate_gas_return as study
  for key in ('alt-0/4/base', 'cold-150/4/base'):
    f = study.load_field(gas_archive, key)
    g = f.grid
    residual, matrix = g.system(f.state, f.reynolds)
    assert abs(residual).max() < 1.e-9
    d = np.random.default_rng(102).normal(size=f.state.shape)
    delta = 1.e-6
    minus, plus = (g.system(f.state+sign*delta*d, f.reynolds, step=False)[0] for sign in (-1, 1))
    np.testing.assert_allclose(matrix @ d, (plus-minus)/(2.*delta), rtol=2.e-6, atol=2.e-7)
  ####
####


def test_gas_recomputes_the_reference_solution_and_checks_excess_heat(gas_archive):
  from scripts import validate_gas_return as study
  f = study.load_field(gas_archive, 'alt-0/4/base')
  state = None
  for re in (8., 16., 24., 32., study.reference()):
    state = f.grid.solve(re, state)
  ####
  np.testing.assert_allclose(state, f.state, rtol=1.e-7, atol=1.e-7)
  equal = f.grid.field(state, f.reynolds, 1.)
  np.testing.assert_allclose(equal.fraction, equal.values[2], rtol=0., atol=1.e-8)
  assert equal.audit()['energy_error'] < 1.e-8
####


def test_gas_rejects_unbalanced_heat_and_tracer_even_with_forward_momentum_intact(gas_archive):
  from dataclasses import replace
  from scripts import validate_gas_return as study
  f = study.load_field(gas_archive, 'alt-0/8/base')
  state = f.state.copy()
  h = f.grid.split(state)[2]
  h[h.argmax()] *= .95
  with pytest.raises(ArithmeticError):
    replace(f, state=state).audit()
  ####
  with pytest.raises(ArithmeticError):
    replace(f, fraction=.95*f.fraction).audit()
  ####
  with pytest.raises(ValueError):
    replace(f, fraction=f.fraction[:-1]).audit()
  ####
  with pytest.raises(ValueError):
    f.audit(float('nan'))
  ####
####


def test_returning_gas_has_unique_points_and_distinguishes_open_empty_and_closed(gas_archive):
  from scripts import validate_gas_return as study
  f = study.load_field(gas_archive, 'alt-0/8/base')
  g, s = f.grid, f.grid.stream
  assert f.at(-s.diameter, 0.) is None
  assert f.at(g.x[-1]*s.diameter, g.r[-1]*s.diameter)['i'] == len(g.dx)-1
  assert f.at(-s.diameter, g.r[g.body]*s.diameter)['j'] == g.body
  assert f.at(0., 0.)['i'] == g.lip
  assert f.at(0., 0.)['axial_mps'] > 0.
  with pytest.raises(ValueError):
    f.at(0., -.1)
  ####
  q = f.region('exhaust_fraction', .1)
  assert not any(q[k] for k in ('open_back', 'open_front', 'open_wall'))
  assert 1.08 < q['x_max_m'] < 1.09 and -4.88 < q['x_min_m'] < -4.86
  assert .86 < q['return_volume_m3']/q['volume_m3'] < .88
  assert 401. < q['mean_temperature_K'] < 402.
  assert f.region('temperature_K', s.ambient+10.)['open_back']
  assert f.region('temperature_K', 2.*s.temperature) is None
  with pytest.raises(ValueError):
    f.region('exhaust_fraction', 0.)
  ####
####


def test_gas_return_uses_exactly_the_prescribed_discharge_and_keeps_lip_reaction(gas_archive):
  from scripts import validate_gas_return as study
  sources = study.inputs()
  assert sources == gas_archive['inputs']
  records = list(study.primary_results(gas_archive))
  assert len(records) == 13
  assert {r['group'] for r in records} == set(study.PRIMARY)
  for row in records:
    f = study.load_field(gas_archive, row['case_id'])
    audit = f.audit()
    assert audit['exhaust_return_kgps'] == pytest.approx(row['mass_kgps'], rel=1.e-8)
    assert row['handoff_error'] < 1.e-8
    assert abs(row['reaction_ratio']) > .01
    assert not (row['ten_open_front'] or row['ten_open_wall'] or row['ten_open_back'])
    assert not row['production_claim_allowed']
  ####
  incompatible = dict(sources['alt-0'], flux=dict(sources['alt-0']['flux'], mass_kgps=1.))
  with pytest.raises(ValueError, match='discharge'):
    study.verify_datum(incompatible, f, audit)
  ####
####


def test_opposing_gas_measurements_remain_indirect_and_mesh_sensitive(gas_archive):
  from scripts import validate_gas_return as study
  fields = gas_archive['fields']
  assert fields['cold-150/8/base']['summary']['station_test'] == 'inside'
  assert fields['cold-150/16/base']['summary']['station_test'] == 'near'
  assert fields['warm-150/16/base']['summary']['station_test'] == 'short'
  assert fields['heat-150/8/base']['summary']['station_test'] == 'unscored'
  assert study.NEAR_D < study.FAR_D
  assert all(not v['summary']['production_claim_allowed'] for v in fields.values())
####


def test_opposing_gas_archive_is_bound_to_each_glb_and_threshold(gas_archive):
  import json
  from hashlib import sha256
  from scripts import validate_gas_return as study
  checks = json.loads((study.OUTPUT/'mesh_checks.json').read_text(encoding='utf-8'))
  assert checks['sha256'] == sha256(study.PAGE.read_bytes()).hexdigest()
  assert not checks['production_claim_allowed']
  assert checks['fields'] == len(gas_archive['fields']) == 113
  assert checks['selections'] == len(gas_archive['regions']) == 1356
  assert checks['empty'] == 169 and checks['open'] == 446 and checks['closed'] == 741
  assert checks['meshes'] == 2*(checks['open']+checks['closed']) == 2374
  assert checks['peak_relative_volume_error'] < .00161
  for p, text in study.outputs(gas_archive).items():
    assert p.read_text(encoding='utf-8') == text
  ####
####
