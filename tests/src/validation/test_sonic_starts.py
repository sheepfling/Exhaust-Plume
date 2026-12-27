"""Choked circular openings, their pressure controls and independent flux reconstruction."""

from collections import Counter
import csv
from dataclasses import replace
import json
from math import exp, pi

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import _expansion, _grid, _launch_sonic, _verify_sonic_blocks, _verify_sonic_grid
from exhaust_plume.models.plume.full_source import (
  ConvergentNozzle, FullPlumeCase, SonicStart, design_exit, discharge,
)
from exhaust_plume.models.shock_train.annular import AnnularStop, SonicExit, continue_sonic_expansion
from exhaust_plume.products._visual_full import inventory_rows
from exhaust_plume.products.full_regions import sample_sr, sample_xyz, solve_full_plume
from exhaust_plume.products.visual_cli import main
from scripts import validate_sonic_spacing as spacing
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_full import FULL_GRIDS, PRESSURE_KEYS
from scripts.coverage_sonic import DROPS, FIXTURE, PRIMARY, sonic_case, sources


def _case(ratio=1.2, wind=0., **options):
  source = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  geom = ConvergentNozzle(family='circular-convergent', throat=source.geometry.throat)
  case = source.model_copy(update={'geometry': geom, 'family': 'round', 'contour': None})
  pressure = design_exit(case).static_pressure_Pa
  march = case.march.model_copy(update={'rings': 16, **options})
  return FullPlumeCase.model_validate({**case.model_dump(), 'ambient_pressure_Pa': pressure/ratio,
                                     'march': march, 'verification_rings': (8,), 'wind_mps': (0., wind, 0.)})
####


@pytest.mark.parametrize('wind', [0., 50.])
@pytest.mark.parametrize('drop', DROPS)
def test_conserve_nozzle_state_and_share_stations_through_each_cycle(wind, drop):
  base = _case(wind=wind)
  control = solve_full_plume(base)
  assert control.core.route == 'bulk' and not control.core.grids and control.shock_end_m is None
  case = base.with_sonic_start(drop)
  assert case == case.with_sonic_start(drop) == FullPlumeCase.model_validate_json(case.model_dump_json(), strict=True)
  assert isinstance(case.march, SonicStart)
  assert 'sonic_log_density_drop' not in base.model_dump()['march']
  flow = solve_full_plume(case)
  core, s = flow.core, flow.core.sections
  assert core.route == 'train' and core.source == control.core.source
  assert flow.completed_cells > 2 and flow.end_m > flow.shock_end_m > 0.
  assert flow.audit.maximum_error < 1.e-9
  assert (flow.sections.center_m[-1, 1] > 0.) == bool(wind)
  assert [g.rings for g in core.grids] == [8, 16]
  e = core.source.design
  assert isinstance(e, SonicExit) and e.mach == 1.
  np.testing.assert_allclose(s.mach[0], 1., rtol=1.e-12)
  np.testing.assert_allclose(s.static_pressure_Pa[0], e.static_pressure_Pa, rtol=1.e-12)
  np.testing.assert_allclose(s.outer_radius_m[0], np.linspace(0., e.radius_m, 17)[1:], rtol=1.e-12)
  assert s.x_m[0] == 0. and np.all(np.diff(s.x_m) > 0.)
  for g in core.grids:
    assert g.stop == AnnularStop.DECAY.value and g.maximum_flux_error < 1.e-10
    assert 0. < g.sonic.interface_m < .01*e.radius_m
    assert g.sonic.interface_min_axial_mach > 1.001 and g.minimum_axial_mach == pytest.approx(1.)
    assert g.sonic.maximum_cycle_stagnation_change <= 0.
  ####
  k = np.searchsorted(s.x_m, core.grids[1].sonic.interface_m)
  assert 0 < k < core.cells[0].end_station
  np.testing.assert_allclose(s.density_kgpm3[k], e.density_kgpm3*exp(-drop), rtol=1.e-11)
  np.testing.assert_allclose(s.static_pressure_Pa[k], e.static_pressure_Pa*exp(-e.gas.gamma*drop), rtol=1.e-11)
  area = pi*np.diff(s.outer_radius_m**2, axis=1, prepend=0.)
  mass = area*s.axial_velocity_mps*s.density_kgpm3
  force = mass*s.axial_velocity_mps+area*(s.static_pressure_Pa-case.ambient_pressure_Pa)
  kinetic = .5*(s.axial_velocity_mps**2+s.radial_velocity_mps**2)
  power = mass*(e.gas.specific_heat_pressure_JpkgK*s.static_temperature_K+kinetic)
  np.testing.assert_allclose(mass/np.diff(np.linspace(0., 1., 17)**2), e.mass_flow_rate_kgps, rtol=1.e-10)
  np.testing.assert_allclose(force.sum(axis=1), core.source.thrust_N, rtol=1.e-10)
  np.testing.assert_allclose(power.sum(axis=1), core.source.energy_W, rtol=1.e-10)
  assert core.cells[0].start_station == 0 and core.cells[-1].end_station == len(s.x_m)-1
  assert core.cells[0].peak_departure_ratio >= .2-1.e-12
  assert core.cells[-1].weak_count == case.march.persistence_cells
  for c, d in zip(core.cells, core.cells[1:]):
    assert c.end_station == d.start_station
    assert c.outlet_total_pressure_Pa == d.inlet_total_pressure_Pa
    assert c.outlet_total_pressure_Pa <= c.inlet_total_pressure_Pa
    j = c.end_station
    probe = sample_xyz(flow, *flow.sections.center_m[j])
    point = sample_sr(flow, flow.sections.arc_m[j], 0.)
    assert probe.station == point.station == j
    assert probe.pressure_Pa == pytest.approx(point.pressure_Pa)
  ####
####


@pytest.mark.parametrize(('ratio', 'options'), [
  (1.2, {}), (1.2, {'max_steps': 4}), (1.2, {'max_steps': 10}), (1.2, {'max_cells': 3}),
  (1.4, {'max_axial_distance_m': .08}), (6., {}), (1.2, {'max_axial_distance_m': 1.e-9}),
])
def test_sonic_verification_keeps_the_entrance_and_each_audited_cycle(ratio, options):
  case = _case(ratio, **options).with_sonic_start()
  source = discharge(case)
  expected = _grid(_launch_sonic(case, source))
  assert _verify_sonic_grid(case, source) == expected
  for rows in (7, 128, 1024):
    assert _verify_sonic_blocks(case, source, rows) == expected
  ####
####


def test_sonic_state_and_entropy_guards_do_not_accept_a_discontinuous_handoff():
  case = _case().with_sonic_start()
  src = discharge(case)
  opening = _expansion(case, src, exp(-.002), stations=9)
  for key in ('outer_radius_m', 'static_pressure_Pa', 'axial_velocity_mps', 'static_temperature_K', 'mach'):
    bad = getattr(opening, key).copy()
    bad[-1, -1] *= 1.0001
    with pytest.raises(ValueError, match='Inconsistent sonic expansion'):
      continue_sonic_expansion(src.design, case.ambient_pressure_Pa, case.march, replace(opening, **{key: bad}))
    ####
  ####
  with pytest.raises(ValueError, match='choked nozzle conditions'):
    wrong = src.design.model_copy(update={'total_pressure_Pa': 2*src.design.total_pressure_Pa})
    continue_sonic_expansion(wrong, case.ambient_pressure_Pa, case.march, opening)
  ####
  with pytest.raises(ValueError, match='positive, lower'):
    continue_sonic_expansion(src.design, 0., case.march, opening)
  ####
  with pytest.raises(ValueError, match='requested rings'):
    continue_sonic_expansion(src.design, case.ambient_pressure_Pa, case.march.model_copy(update={'rings': 32}), opening)
  ####
####


@pytest.mark.parametrize(('settings', 'stop'), [
  ({'max_cells': 1}, AnnularStop.CELLS), ({'max_steps': 3}, AnnularStop.STEPS),
  ({'max_steps': 25}, AnnularStop.STEPS), ({'max_axial_distance_m': .000001}, AnnularStop.DOMAIN),
  ({'max_axial_distance_m': .01}, AnnularStop.DOMAIN),
])
def test_launch_still_obeys_domain_and_iteration_guards(settings, stop):
  case = _case(**settings).with_sonic_start()
  flow = solve_full_plume(case)
  assert flow.core.route == 'partial' and flow.core.stop == stop.value
  assert flow.shock_end_m is None and flow.end_m is None
  assert len(flow.sections.arc_m) <= case.march.max_steps+1
  assert flow.core.x_m[-1] <= (case.march.max_axial_distance_m or np.inf)
  assert flow.audit.maximum_error < 1.e-9
####


def test_sonic_limit_or_one_failed_grid_withholds_the_cycle_claim():
  for ratio, reason in ((1.05, 'axial-sonic-limit'), (2.65, 'grid-disagreement')):
    case = _case(ratio=ratio).with_sonic_start()
    result = solve_full_plume(case)
    assert result.core.stop == reason and result.core.route == 'bulk'
    assert result.shock_end_m is None and result.end_m and result.completed_cells == 0
    assert sum(g.reference_decay_m is not None for g in result.core.grids) == (1 if ratio == 2.65 else 0)
    partial = solve_full_plume(case.model_copy(update={'unresolved_envelope': False}))
    assert partial.core.route == 'partial' and partial.core.stop == reason and not partial.end_m
    assert partial.shock_end_m is None
  ####
####


@pytest.mark.parametrize('drop', [0., .0008, .005, float('nan'), float('inf')])
def test_reject_unsupported_launch_interval(drop):
  with pytest.raises(ValueError):
    _case().with_sonic_start(drop)
  ####
####


def test_sonic_option_requires_choked_underexpanded_continuum_flow():
  with pytest.raises(ValueError, match='convergent nozzle'):
    FullPlumeCase.model_validate_json(FIXTURE.read_bytes()).with_sonic_start()
  ####
  for ratio in (1.002, 1., .95):
    with pytest.raises(ValueError, match='underexpanded outlet'):
      _case(ratio=ratio).with_sonic_start()
    ####
  ####
  for pressure in (0., .01):
    with pytest.raises(ValueError, match='continuum atmosphere'):
      _case().with_conditions(ambient_pressure_Pa=pressure).with_sonic_start()
    ####
  ####
####


def test_cli_requires_explicit_sonic_request_and_retains_the_true_exit(tmp_path):
  path = tmp_path/'source.json'
  path.write_text(_case(wind=50.).model_dump_json(), encoding='utf-8')
  out = tmp_path/'selected'
  args = ['--config', str(path), '--output-dir', str(out), '--sonic-start', '.002']
  with pytest.raises(SystemExit):
    main(['--train', *args])
  ####
  assert main(['--full', *args, '--sample-sr', '0', '0', '--channel', 'mach']) == 0
  record = json.loads((out/'visual_full.json').read_bytes())
  assert record['route'] == 'train' and record['config']['march']['sonic_log_density_drop'] == .002
  assert 'Conditional sonic start' in record['claim_limits'][0] and not record['production_claim_allowed']
  assert record['sample']['zone']['mach'] == pytest.approx(1.)
  assert all(check['sonic']['interface_min_axial_mach'] > 1.001 for check in record['radial_checks'])
  with np.load(out/'visual_full.npz', allow_pickle=False) as raw:
    np.testing.assert_allclose(raw['core_mach'][0], 1., rtol=1.e-12)
  ####
  assert len([r for r in record['inventory'] if r['part'] == 'cell']) == record['wave_count']
  assert (out/'visual_full_cutaway.glb').read_bytes()[:4] == b'glTF'
####


def test_atlas_sonic_controls_preserve_every_original_and_refine_the_pressure_sweep():
  inputs = {}
  original_ids = set()
  for name, height, original, members in sources():
    for base in members:
      assert base.case_id not in inputs
      inputs[base.case_id] = base
      if original:
        original_ids.add(base.case_id)
      ####
    ####
  ####
  source_rows = {r['case_id']: r for r in csv.DictReader((COVERAGE/'full_plumes_v1.csv').read_text().splitlines())
                 if r['train_status'] == 'sonic-exit'}
  assert original_ids == set(source_rows) and len(original_ids) == 78
  assert len(inputs) == 130
  rows = list(csv.DictReader((COVERAGE/'sonic_v1.csv').read_text().splitlines()))
  html = (COVERAGE/'sonic.html').read_text(encoding='utf-8')
  data = json.loads(html.split('<script id="full-data" type="application/json">')[1].split('</script>')[0])
  assert len(rows) == len(inputs)*len(DROPS)
  assert len(set(r['case_id'] for r in rows)) == len(rows)
  by_base = {}
  for r, c in zip(rows, data['cases'], strict=True):
    ctrl = c['sonic_control']
    k, drop = ctrl['base_id'], ctrl['drop']
    case = sonic_case(inputs[k], drop)
    assert c['case_id'] == case.case_id == r['case_id']
    assert c['source_digest_sha256'] == canonical_digest(case) == r['source_digest_sha256']
    assert case == FullPlumeCase.model_validate_json(json.dumps(c['config']), strict=True)
    assert c['route'] == r['route'] and not c['production_claim_allowed']
    assert bool(c['cells']) == (c['route'] == 'train') == (c['shock_end_m'] is not None)
    assert len(c['inventory']) > 0 and data['plots'][c['plot']]['geometry']
    assert [g['rings'] for g in c['radial_checks']] == [*FULL_GRIDS, 192, 256]
    assert [g.get('step_divisor', 1) for g in c['radial_checks']] == [1]*5+[2, 1]
    assert (c['route'] == 'train') == all(g['stop'] == AnnularStop.DECAY.value for g in c['radial_checks'])
    if c['route'] == 'train':
      assert c['cells'][-1]['weak_count'] == case.march.persistence_cells
      assert c['cells'][-1]['end_m'] == c['shock_end_m'] < c['plume_end_m']
    else:
      assert c['route'] == 'bulk' and c['wave_count'] is None
    ####
    for rings, g in zip(PRESSURE_KEYS, c['radial_checks'], strict=True):
      a = g['sonic']
      assert g['maximum_flux_error'] <= 1.e-7
      assert g['stop'] == r[f'stop_{rings}']
      assert a['interface_min_axial_mach'] > 1.001 and g['minimum_axial_mach'] == pytest.approx(1.)
      assert 0. < a['interface_m'] == float(r[f'interface_m_{rings}'])
      assert a['maximum_local_stagnation_excess'] >= 0.
      if g['cells']:
        assert a['maximum_cycle_stagnation_change'] <= 1.e-7
      ####
    ####
    assert ctrl['in_main'] == (k in original_ids)
    if k in original_ids:
      assert ctrl['bulk_end_m'] == float(source_rows[k]['plume_end_m'])
      assert ctrl['bulk_width_m'] == float(source_rows[k]['max_diameter_m'])
    ####
    by_base.setdefault(k, {})[drop] = c
  ####
  assert all(set(variants) == set(DROPS) for variants in by_base.values())
  sensitive = {k for k, v in by_base.items() if len({c['train_status'] for c in v.values()}) > 1}
  assert sensitive == {f'npr-sonic-3-{wind}' for wind in ('still', 'light', 'breeze', 'wind')}
  for k in sensitive:
    runs = by_base[k]
    assert [runs[drop]['route'] for drop in DROPS] == ['train', 'train', 'bulk']
    stopped = runs[.004]
    assert stopped['train_status'] == 'grid-disagreement' and stopped['decay_range'] is None
    assert stopped['radial_checks'][-1]['stop'] == 'axial-sonic-limit'
    assert all(g['stop'] == 'pressure-oscillation-decayed' for g in stopped['radial_checks'][:-1])
  ####
  common = {k for k, v in by_base.items() if all(r['route'] == 'train' for r in v.values())}
  assert len(common) == 18 and len(common & original_ids) == 6
  assert sum(k.endswith('-still') for k in common) == 6
  complete = {k for k, v in by_base.items() if v[PRIMARY]['route'] == 'train'}
  assert complete == common | sensitive
  assert len(complete) == 22 and len(complete & original_ids) == 10
  assert Counter(v[PRIMARY]['train_status'] for v in by_base.values()) == {
    'pressure-oscillation-decayed': 22, 'grid-disagreement': 20, 'axial-sonic-limit': 88,
  }
  region_rows = [r for case in data['cases'] for r in inventory_rows(case)]
  assert len(region_rows) == 5988 and sum(r['part'] == 'cell' for r in region_rows) == 1308
  assert (COVERAGE/'sonic_regions_v1.csv').read_text(encoding='utf-8') == csv_text(region_rows)
####


def test_spacing_comparison_keeps_unmatched_and_incomplete_rows_visible(tmp_path):
  protocol = json.loads(spacing.PROTOCOL.read_bytes())
  result = json.loads(spacing.RESULTS.read_bytes())
  data = spacing.PREDICTIONS.read_text(encoding='utf-8')
  for key, value in spacing.binding(protocol, data).items():
    assert result[key] == value
  ####
  assert not result['production_claim_allowed']
  predictions = list(csv.DictReader(data.splitlines()))
  assert len(predictions) == 10*len(DROPS)*len(FULL_GRIDS)
  assert protocol['periods'][-1] is None and result['matched_settings'] == 9
  for r in predictions:
    period = r['periods']
    expected = bool(period) and int(r['complete_cells']) >= int(period)
    assert bool(r['coupled_period_over_D']) == bool(r['unmixed_period_over_D']) == expected
    assert int(r['complete_cells']) <= 4
    assert float(r['max_relative_flux_error_bound']) <= 1.e-7
    assert r['stop'] != AnnularStop.DECAY.value
  ####
  assert result['scored_ratios'] == [2.27, 2.52, 2.84, 2.97]
  assert len(result['unresolved_ratios']) == 5
  assert result['coupled']['shorter'] == result['unmixed']['longer'] == 4
  assert result['coupled']['inside_numerical_span'] == result['unmixed']['inside_numerical_span'] == 0
  assert result['coupled']['mean_absolute_relative_error'] == pytest.approx(.05426, abs=.00001)
  assert {r['complete'] for r in result['coverage']} == {4, 5, 6}
  bad = tmp_path/'wrong.pdf'
  bad.write_bytes(b'other source')
  with pytest.raises(ValueError, match='archived Lyon'):
    spacing._extract(bad, protocol)
  ####
####


def test_spacing_uses_common_settings_for_both_predictions():
  p = dict(radial_grids=[32, 64], log_density_drops=[.002], primary_grid=64, primary_drop=.002,
           reservoir_ratios=[2., 3., 4., 5.], periods=[3, 4, 3, None])
  runs = [dict(reservoir_ratio=k, rings=g, log_density_drop=.002,
               coupled_period_over_D=None if k == 5 or (k == 3 and g == 32) else .9,
               unmixed_period_over_D=None if k == 5 or (k == 3 and g == 32) else 1.2)
          for k in p['reservoir_ratios'] for g in p['radial_grids']]
  summary = spacing.score(p, runs, {2.: 1., 3.: 10., 4.: 1.})
  assert summary['scored_ratios'] == [2., 4.] and summary['unresolved_ratios'] == [3.]
  assert summary['primary_complete'] == 3
  assert summary['coupled']['mean_error_D'] == pytest.approx(-.1)
  assert summary['unmixed']['mean_absolute_relative_error'] == pytest.approx(.2)
####
