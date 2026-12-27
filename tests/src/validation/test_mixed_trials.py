"""Check experimental pressure trials independently of the primary plume counts."""

import csv
from dataclasses import replace
from hashlib import sha256
import json
from math import sqrt

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts import mixed_trials as trials
from scripts import validate_mixed_start as study
from scripts import validate_thx5_survey as thx


@pytest.fixture(scope='module')
def material():
  return trials.protocol(), *thx.records()
####


@pytest.fixture(scope='module')
def small(material):
  plan, protocol, obs = material
  c = thx.launch(protocol, '1404', obs['1404']['optical'])
  name, cfg = next(trials.cases(c, plan['survey']))
  result, core = trials.pressure(cfg, plan)
  assert name == 'radial-8' and core and result['stop'] == trials.DECAY
  return cfg, result, core
####


def test_independent_cell_balance_and_stop_guards(material, small):
  limits = material[0]['controls']
  cfg, result, core = small
  assert result['input_sha256'] == canonical_digest(cfg)
  assert len(core.cells) == 13 and core.cells[-1].weak_count == 2
  assert result['maximum_cycle_change'] < 0. and not result['caution']
  assert result['grid']['mixed']['minimum_outgoing_axial_mach'] > 1.001
  assert result['path_m'][0] > result['path_m'][1] > .4
  grid, = core.grids
  start = grid.mixed
  one, two, *later = core.cells

  def audit(field):
    return trials.audit_reference(cfg, field, limits)
  ####

  for name in ('outlet_mass_flow_kgps', 'outlet_axial_thrust_N', 'outlet_energy_flow_W',
               'outlet_total_pressure_Pa'):
    changed = replace(one, **{name: getattr(one, name)*1.01})
    with pytest.raises(ValueError, match='boundary state'):
      audit(replace(core, cells=(changed, two, *later)))
    ####
  ####
  with pytest.raises(ValueError, match='cell handoff'):
    audit(replace(core, cells=(one, replace(two, start_x_m=two.start_x_m+.001), *later)))
  ####
  with pytest.raises(ValueError, match='loss or cycle'):
    audit(replace(core, cells=(*core.cells[:-1], replace(core.cells[-1], weak_count=1))))
  ####
  rho = core.sections.density_kgpm3.copy()
  rho[1, 0] *= 1.01
  with pytest.raises(ValueError, match='disk flux'):
    audit(replace(core, sections=replace(core.sections, density_kgpm3=rho)))
  ####
  for name, value in [('stationary_residual', 1.e-7), ('maximum_flux_error', float('nan')),
                      ('maximum_local_enthalpy_deviation', 1.e-8), ('minimum_outgoing_axial_mach', 1.)]:
    with pytest.raises(ValueError):
      audit(replace(core, grids=(replace(grid, mixed=replace(start, **{name: value})),)))
    ####
  ####
  high = replace(start, maximum_local_stagnation_excess=.0101)
  assert audit(replace(core, grids=(replace(grid, mixed=high),)))['caution']
####


def test_failed_or_ineligible_trial_cannot_get_a_size(material, small, monkeypatch):
  plan, protocol, obs = material
  cfg, _, core = small
  wind = trials.wind_case(cfg, 50.)
  with pytest.raises(ValueError, match='control'):
    trials.pressure(wind, plan)
  ####
  with pytest.raises(ValueError, match='straight plume'):
    study.sample(plan, protocol, '1404', obs['1404'], study._couple(wind, core))
  ####
  with pytest.raises(ValueError, match='handoff scale'):
    next(trials.cases(cfg, plan['survey'], 0.))
  ####

  def unavailable(*_):
    raise ValueError('Need forward flow and a supersonic handoff')
  ####

  monkeypatch.setattr(trials, 'solve_core', unavailable)
  refused = study.evaluate(plan, protocol, '1404', obs['1404'], 'radial-8', cfg)
  assert refused['stop'] == 'outlet-check' and refused['input_sha256'] == canonical_digest(cfg)
  assert not {'still', 'wind', 'cycles', 'path_m', 'scores'}.intersection(refused)
  with pytest.raises(ValueError, match='flux'):
    trials._refusal(ValueError('Unexpected flux mismatch'))
  ####
####


@pytest.fixture(scope='module')
def comparison():
  return json.loads(study.REPORT.read_bytes())
####


def test_sensitivity_ledger_preserves_successes_and_refusals(material, comparison):
  plan, protocol, observations = material
  assert comparison['protocol_sha256'] == sha256(trials.PROTOCOL.read_bytes()).hexdigest()
  assert comparison['control_sha256'] == sha256(thx.REPORT.read_bytes()).hexdigest()
  control = {r['point']: r for r in json.loads(thx.REPORT.read_bytes())['cases']}
  assert list(comparison['cases']) == ['1404', '1664']
  assert study.render(comparison) == study.PAGE.read_text(encoding='utf-8')
  assert thx.as_json(comparison) == study.REPORT.read_text(encoding='utf-8')
  assert study.table(comparison) == study.TABLE.read_text(encoding='utf-8')
  with study.TABLE.open(encoding='utf-8') as stream:
    table = list(csv.DictReader(stream))
  ####
  assert len(table) == 50
  for point, case in comparison['cases'].items():
    launch = thx.launch(protocol, point, observations[point]['optical'])
    assert FullPlumeCase.model_validate_json(json.dumps(case['input']), strict=True) == launch
    bulk = case['runs'][0]
    assert bulk['label'] == 'bulk' and bulk['cycles'] == []
    assert bulk['still']['cells'] is bulk['wind']['pressure_end_m'] is None
    study._verify_control(bulk, control[point])
    with pytest.raises(ValueError, match='Bulk reference'):
      study._verify_control(dict(bulk, stop='changed'), control[point])
    ####
    expected = [('bulk', launch), *trials.cases(launch, plan['survey'])]
    rows = [r for r in table if r['point'] == point]
    assert len(rows) == len(expected) == len({cfg.case_id for _, cfg in expected}) == 25
    for (key, cfg), r, line in zip(expected, case['runs'], rows, strict=True):
      assert key == r['label'] == line['trial']
      assert canonical_digest(cfg) == line['input_sha256'] == r['input_sha256']
      assert r['settings'] == thx._rounded(cfg.march.model_dump(mode='json'))
      if key == 'bulk':
        continue
      ####
      if r['stop'] != trials.DECAY:
        assert 'path_m' not in r and 'still' not in r and 'wind' not in r
        assert not line['still_path_m'] and not line['cells'] and not line['rms_pressure_ratio']
        continue
      ####
      m = r['grid']['mixed']
      assert m['stationary_residual'] <= 1.e-8 and m['maximum_flux_error'] <= 1.e-8
      assert m['maximum_local_enthalpy_deviation'] <= 1.e-10 and m['minimum_outgoing_axial_mach'] > 1.001
      assert r['maximum_cycle_change'] <= 1.e-7 and r['caution'] == (r['local_stagnation_excess'] > .01)
      assert r['grid']['cells'] == len(r['cycles']) == int(line['cells'])
      assert r['cycles'][-1][1] == r['path_m'][0] and r['cycles'][-1][-1] == 2
      weak, last = 0, 0.
      for i, (index, arc, peak, weak_count) in enumerate(r['cycles'], 1):
        assert i == index and arc > last and weak < 2
        weak = weak+1 if peak <= .01 else 0
        assert weak == weak_count
        last = arc
      ####
      assert 0. < r['path_m'][1] < r['path_m'][0]
      for suffix, distance in zip(('still', 'wind'), r['path_m'], strict=True):
        region = r[suffix]
        assert distance == region['pressure_end_m'] < region['ten_path_m'] < region['path_m']
        assert region['balance_error_bound'] <= 1.e-8 and region['cells'] == len(r['cycles'])
        assert 0. < region['ten_width_m'] < region['width_m'] and region['ten_volume_m3'] > 0.
        assert region['ten_temperature_K'] > 300. and region['ten_mach'] > 0.
      ####
    ####
  ####
####


def test_recompute_one_pair_from_its_registered_input(material, small, comparison):
  plan, protocol, obs = material
  cfg, pressure, core = small
  result = study.coupled(plan, protocol, '1404', obs['1404'], cfg, core, pressure)
  assert thx._rounded(dict(label='radial-8', **pressure, **result)) == comparison['cases']['1404']['runs'][1]
####


def test_proxy_coordinates_and_quality_metrics(material, comparison):
  plan, _, obs = material
  for point, case in comparison['cases'].items():
    spec = plan['points'][point]
    readings = [r for r in obs[point]['optical'] if r['survey'] == 'centerline' and r['date'] == spec['date']]
    assert len(readings) == spec['proxy_pairs']
    for run in case['runs']:
      if 'profiles' not in run:
        continue
      ####
      profiles, scores = run['profiles'], run['scores']
      assert len(profiles['raman']) == spec['raman'] and len(profiles['velocity']) == spec['piv_planes']
      assert len(profiles['axis']) == (927 if point == '1664' else 0)
      assert len(profiles['detail']) == 481
      assert [v[0] for v in profiles['detail']] == pytest.approx(np.linspace(0., 6., 481))
      assert scores['pressure_ratio']['pairs'] == len(readings)
      errors = []
      for row, (x, value, model, bound) in zip(readings, profiles['pressure'], strict=True):
        assert x == float(row['x_D'])
        reference, limit = thx.pressure_proxy(row)
        assert value == pytest.approx(reference, rel=5.e-9) and bound == pytest.approx(limit, rel=5.e-9)
        errors.append(model-reference)
      ####
      assert scores['pressure_ratio']['rms'] == pytest.approx(sqrt(np.mean(np.square(errors))), abs=1.e-8)
    ####
    by_name = {r['label']: r for r in case['runs']}
    fine = by_name['radial-64']
    bulk = by_name['bulk']
    assert fine['scores']['hot_radius_D']['rms'] > bulk['scores']['hot_radius_D']['rms']
    if point == '1664':
      x, observed, predicted, _ = fine['profiles']['pressure'][2]
      assert x == .375 and 1.66 < observed < 1.68 and predicted > 1.5
      assert bulk['profiles']['pressure'][2][2] < .9
      assert fine['scores']['pressure_ratio']['rms'] < .5*bulk['scores']['pressure_ratio']['rms']
      assert fine['grid']['mixed']['subsonic_stations'] > 0
    else:
      assert fine['scores']['pressure_ratio']['rms'] > bulk['scores']['pressure_ratio']['rms']
      assert fine['grid']['mixed']['subsonic_stations'] == 0
    ####
  ####
####
