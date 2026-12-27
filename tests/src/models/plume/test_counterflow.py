"""A forward-only counterflow calculation must never masquerade as final dilution."""

from __future__ import annotations

import json
from math import expm1, log1p, pi, sqrt
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from exhaust_plume.models.plume.counterflow import CounterflowCase, penetration, solve_counterflow, with_counterflow
from exhaust_plume.models.plume.full_plume import solve_full_plume
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products import visual_cli
from exhaust_plume.products.full_regions import sample_xyz
from exhaust_plume.products.plume_cells import cell_balances
from exhaust_plume.products.plume_gas import audit_gas
from exhaust_plume.products.plume_inventory import spatial_inventory

FIXTURE = Path(__file__).resolve().parents[4]/'fixtures/products/visual_full_v1.json'


def _case():
  base = json.loads(FIXTURE.read_bytes())
  base['march']['rings'] = 16
  base['wind_mps'] = [0., 0., 0.]
  base['verification_rings'] = []
  base['profile']['concentration_edges'] = [.5, .1, .05, .01]
  return FullPlumeCase.model_validate_json(json.dumps(base))
####


@pytest.fixture(scope='module')
def still():
  return solve_full_plume(_case())
####


def test_counterflow_is_opt_in_and_rejects_unmodeled_inlets():
  base = _case()
  with pytest.raises(ValueError, match='Reverse axial'):
    base.with_conditions(coflow_mps=-10.)
  ####
  for speed in (-20., 0., float('nan'), float('inf')):
    with pytest.raises(ValueError, match='positive opposing'):
      CounterflowCase.from_still(base, speed)
    ####
  ####
  opposed = CounterflowCase.from_still(base, 50.)
  assert CounterflowCase.model_validate_json(opposed.model_dump_json()) == opposed
  assert opposed.wind_mps == (-50., 0., 0.)
  with pytest.raises(ValueError, match='solve_counterflow'):
    solve_full_plume(opposed)
  ####
  with pytest.raises(ValueError, match='straight back'):
    CounterflowCase.model_validate(dict(opposed.model_dump(), wind_mps=(-50., 1., 0.)))
  ####
  with pytest.raises(ValueError, match='still air'):
    CounterflowCase.from_still(base.with_conditions(coflow_mps=20.), 50.)
  ####
  for pa in (0., 1.e-6):
    with pytest.raises(ValueError, match='continuum'):
      CounterflowCase.from_still(base.with_conditions(ambient_pressure_Pa=pa), 50.)
    ####
  ####
  with pytest.raises(ValueError, match='No forward interval'):
    solve_counterflow(CounterflowCase.from_still(base, 100., minimum_speed_ratio=20.))
  ####
####


def test_closed_integral_recovers_the_shear_law_and_a_finite_stopping_scale():
  base = _case()
  source = discharge(base)
  j, m = source.impulse_mps, source.mass_flow_kgps
  for u in (.01, 10., 50., 100.):
    case = CounterflowCase.from_still(base, u)
    z = penetration(case, source)
    assert z.zero_impulse_m > z.forward_limit_m > 0.
    assert z.stall_import*u == pytest.approx(j)
    assert (j-u*z.forward_import)/(1.+z.forward_import) == pytest.approx(u)
    assert z.imported_at(z.forward_limit_m) == pytest.approx(z.forward_import)
    with pytest.raises(ValueError, match='zero axial'):
      z.distance_m(z.stall_import*1.01)
    ####
    with pytest.raises(ValueError, match='outside'):
      z.imported_at(z.zero_impulse_m*1.01)
    ####
    ta, pa = case.ambient_temperature_K, case.ambient_pressure_Pa
    cp = case.gas.specific_heat_pressure_JpkgK
    cpa = case.ambient_gas.specific_heat_pressure_JpkgK
    ra = case.ambient_gas.specific_gas_constant_JpkgK
    r = case.gas.specific_gas_constant_JpkgK
    mix = case.mixing

    def integrate(q, state):
      ratio = expm1(q)
      v = (j-u*ratio)/(1.+ratio)
      h = source.energy_W/m+ratio*(cpa*ta+.5*u*u)
      temp = (h-.5*(1.+ratio)*v*v)/(cp+ratio*cpa)
      density = pa*(1.+ratio)/((r+ratio*ra)*temp)
      radius = sqrt(m*(1.+ratio)/(pi*density*v))
      alpha = mix.shear_coefficient*(1.-(1.-mix.initial_development)*np.exp(-state[0]/z.development_m))
      imported = 2*pi*radius*sqrt(density*pa/(ra*ta))*alpha*(v+u)
      return [m*(1.+ratio)/imported]
    ####
    points = np.linspace(0., log1p(z.forward_import), 25)
    ref = solve_ivp(integrate, (0., points[-1]), [0.], t_eval=points, rtol=1.e-11, atol=1.e-13, method='DOP853')
    assert ref.success
    np.testing.assert_allclose([z.distance_m(expm1(q)) for q in points], ref.y[0], atol=1.e-9, rtol=2.e-9)
  ####
####


def test_all_forward_disks_conserve_opposing_momentum_energy_and_exhaust(still):
  item = with_counterflow(still, 50.)
  flow, z = item.flow, item.balance
  s, p, e = flow.sections, flow.profile, flow.core.source
  assert flow.core is still.core
  assert flow.stop == 'counterflow-speed-limit' and flow.end_m is None
  assert flow.completed_cells == len(flow.core.cells) > 2 and flow.shock_end_m is not None
  assert item.retained_m == pytest.approx(z.forward_limit_m)
  assert s.entrained_kgps[-1] == pytest.approx(e.mass_flow_kgps*z.forward_import)
  assert s.layer_velocity_mps[-1] == pytest.approx(50.)
  assert p is not None and s.core_radius_m[-1] == 0.
  assert np.all(s.tangent[:, 0] == 1.)
  assert np.all(p.velocity_mps[np.diff(p.outer_radius_m, axis=1, prepend=s.core_radius_m[:, None]) > 0] > 0.)
  assert flow.audit.maximum_error < 1.e-10 and audit_gas(flow)['relative_total_enthalpy'] < 1.e-10
  area = pi*np.diff(p.outer_radius_m[-1]**2, prepend=0.)
  impulse = np.sum(area*p.density_kgpm3[-1]*p.velocity_mps[-1]**2)
  assert impulse == pytest.approx(e.thrust_N-50.*s.entrained_kgps[-1], rel=1.e-10)
  cells = cell_balances(flow)
  assert len(cells) == len(flow.core.cells)
  assert all(a['outlet'] is b['inlet'] for a, b in zip(cells[:-1], cells[1:], strict=True))
  hit = sample_xyz(flow, item.retained_m, .25*s.radius_m[-1], 0.)
  assert hit is not None and hit.arc_m == pytest.approx(item.retained_m)
  assert sample_xyz(flow, z.zero_impulse_m, 0., 0.) is None
  assert len(spatial_inventory(flow, include_gas=True).regions) > len(cells)
####


def test_speed_and_drawing_limits_cannot_invent_decay_or_a_return_flow(still):
  result = with_counterflow(still, 150.)
  p = result.flow
  assert p.end_m is None and p.shock_end_m is None
  assert result.retained_m <= result.balance.forward_limit_m
  assert 0 < p.completed_cells < len(still.core.cells)
  assert len(cell_balances(p)) == p.completed_cells
  assert any(r['part'] == 'remainder' for r in spatial_inventory(p).regions)
  assert p.audit.maximum_error < 1.e-10
  earlier = with_counterflow(still, 150., minimum_speed_ratio=2.)
  assert earlier.retained_m < result.retained_m
  assert earlier.balance.zero_impulse_m == result.balance.zero_impulse_m
  assert earlier.flow.completed_cells <= p.completed_cells
  assert with_counterflow(still, .1).flow.stop == 'counterflow-comparison-limit'
  settings = CounterflowCase.from_still(still.case, 50.).model_dump()
  settings['extent']['max_arc_length_m'] = 1.
  truncated = solve_counterflow(CounterflowCase.model_validate(settings))
  assert 0. < truncated.retained_m <= 1.
  assert truncated.flow.stop == 'spatial-domain-limit'
  assert truncated.flow.end_m is None and truncated.flow.shock_end_m is None
####


def test_native_counterflow_exports_replay_and_keep_censored_trials_separate(tmp_path):
  config = _case()
  raw = config.model_dump()
  raw['verification_rings'] = (12,)
  raw['extent']['max_arc_length_m'] = 2.
  original = FullPlumeCase.model_validate(raw)
  input_path = tmp_path/'start.json'
  input_path.write_text(original.model_dump_json(), encoding='utf-8')
  target = tmp_path/'opposed'
  assert visual_cli.main([
    '--full', '--config', str(input_path), '--output-dir', str(target), '--counterflow', '50',
    '--compare-still', '--channel', 'temperature', '--split-regions', '--ring-segments', '12',
  ]) == 0
  record = json.loads((target/'visual_full.json').read_bytes())
  assert record['config']['wind_mps'] == [-50., 0., 0.]
  assert record['counterflow']['forward_only'] and record['counterflow']['censored_pressure_trials'] == 2
  assert all(g['coupled_candidate_m'] is None and g['beyond_forward_limit'] for g in record['radial_checks'])
  assert record['shock_end_m'] is record['plume_end_m'] is record['decay_range'] is None
  assert record['counterflow']['zero_impulse_m'] > record['counterflow']['forward_limit_m'] > 2.
  still = json.loads((target/'visual_still.json').read_bytes())
  assert still['config']['wind_mps'] == [0., 0., 0.] and 'counterflow' not in still
  for path in ('visual_full.glb', 'visual_full_parts.glb', 'visual_still.glb', 'visual_still_parts_cutaway.glb'):
    assert (target/path).read_bytes()[:4] == b'glTF'
  ####
  assert 'Forward gas only' in (target/'visual_pair.html').read_text(encoding='utf-8')
  replay = tmp_path/'rerun'
  input_path.write_text(json.dumps(record['config']), encoding='utf-8')
  assert visual_cli.main(['--full', '--config', str(input_path), '--output-dir', str(replay), '--ring-segments', '12']) == 0
  restored = json.loads((replay/'visual_full.json').read_bytes())
  for key in ('config', 'counterflow', 'radial_checks', 'source_digest_sha256', 'audit', 'retained'):
    assert restored[key] == record[key]
  ####
####
