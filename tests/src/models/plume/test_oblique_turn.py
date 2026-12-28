"""Free advection through a nozzle-axis reversal with nonzero transverse momentum."""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.models.plume import full_plume as plume
from exhaust_plume.models.plume.counterflow import with_counterflow
from exhaust_plume.models.plume.full_source import FullPlumeCase, ObliqueTurnCase
from exhaust_plume.products import visual_cli
from exhaust_plume.products._visual_full import sizing_summary
from exhaust_plume.products.full_regions import sample_xyz, section_frame
from exhaust_plume.products.plume_inventory import turn_extents

FIXTURE = Path(__file__).resolve().parents[4]/'fixtures/products/visual_full_v1.json'


def _case():
  base = json.loads(FIXTURE.read_bytes())
  base['march']['rings'] = 16
  base['wind_mps'] = [0., 0., 0.]
  base['verification_rings'] = []
  base['profile']['concentration_edges'] = [.5, .1, .05, .01]
  return FullPlumeCase.model_validate_json(json.dumps(base))
####


def _turn(still, opposing=25., transverse=(30., 40.)):
  return ObliqueTurnCase.from_still(still, opposing, crosswind_mps=transverse)
####


@pytest.fixture(scope='module')
def flow():
  return plume.solve_full_plume(_turn(_case()))
####


def test_an_oblique_turn_requires_a_distinct_opt_in_and_nonzero_side_impulse():
  still = _case()
  case = _turn(still)
  assert case.still_case() == still
  assert ObliqueTurnCase.model_validate_json(case.model_dump_json()) == case
  with pytest.raises(ValueError, match='Reverse axial'):
    still.with_conditions(coflow_mps=-25., crosswind_mps=(30., 40.))
  ####
  with pytest.raises(ValueError, match='transverse air'):
    _turn(still, transverse=(0., 0.))
  ####
  with pytest.raises(ValueError, match='positive opposing'):
    _turn(still, -25.)
  ####
  with pytest.raises(ValueError, match='continuum'):
    _turn(still.with_conditions(ambient_pressure_Pa=0.))
  ####
  with pytest.raises(ValueError, match='local mixing'):
    _turn(still.model_copy(update={'profile': None}))
  ####
  with pytest.raises(ValueError, match='entrainment'):
    _turn(still.model_copy(update={'mixing': still.mixing.model_copy(update={'crossflow_coefficient': 0.})}))
  ####
####


def test_turn_is_after_pressure_transfer_and_preserves_each_cell_and_wind_impulse(flow):
  s, case, source = flow.sections, flow.case, flow.core.source
  still = plume.still_air_control(flow)
  cut = with_counterflow(still, 25., crosswind_mps=(30., 40.)).flow
  assert cut.end_m is None and flow.end_m is not None
  assert flow.core is still.core is cut.core and flow.completed_cells == len(flow.core.cells) > 1
  n = len(flow.core.x_m)
  np.testing.assert_allclose(s.center_m[:n], cut.sections.center_m[:n], atol=2.e-9)
  np.testing.assert_allclose(s.radius_m[:n], cut.sections.radius_m[:n], atol=2.e-9)
  assert flow.audit.maximum_error < 1.e-9
  assert s.tangent[-1, 0] < 0. and s.center_m[-1, 0] < 0.
  turn = turn_extents(flow)
  k = np.argmax(s.center_m[:, 0])
  assert turn['turn_reached'] and turn['axial_reversal'] and not turn['recirculation_resolved']
  assert turn['maximum_edge_x_m'] > turn['maximum_center_x_m'] > 0.
  assert turn['minimum_edge_x_m'] < turn['final_center_x_m']
  assert flow.shock_end_m < cut.sections.arc_m[-1] < turn['turn_m'] == s.arc_m[k] < flow.end_m
  assert not np.any(s.core_radius_m[k:])
  b = s.entrained_kgps/source.mass_flow_kgps
  assert b[k] == pytest.approx(source.impulse_mps/25., rel=1.e-10)
  assert np.min(abs(b-source.impulse_mps*25./case.wind_speed**2)) < 1.e-9
  np.testing.assert_allclose(s.tangent[k], [0., .6, .8], atol=1.e-12)
  p = flow.profile
  assert p is not None
  area = np.pi*np.diff(p.outer_radius_m[k:]**2, axis=1, prepend=0.)
  dm = area*p.density_kgpm3[k:]*p.velocity_mps[k:]
  assert np.all(p.velocity_mps[k:][area > 0.] > 0.)
  measured = np.sum(dm*p.velocity_mps[k:], axis=1)[:, None]*s.tangent[k:]
  expected = np.array([source.thrust_N, 0., 0.])+s.entrained_kgps[k:, None]*case.wind_mps
  np.testing.assert_allclose(measured, expected, atol=1.e-7, rtol=1.e-10)
  assert np.all(np.diff(s.center_m[:k+1, 0]) > 0.)
  assert np.all(np.diff(s.center_m[k:, 0]) < 0.)
####


def test_continuous_ramp_stays_within_the_limits_after_advection(flow):
  case, source, s = flow.case, flow.core.source, flow.sections
  mean = np.geomspace(s.layer_exhaust_fraction[-1], 1.e-9, 300)[:, None]
  v = mean*np.array([source.impulse_mps, 0., 0.])+(1-mean)*case.wind_mps
  tangent = v/np.linalg.norm(v, axis=1)[:, None]
  profile = case.profile
  cp = case.gas.specific_heat_pressure_JpkgK
  ca = case.ambient_gas.specific_heat_pressure_JpkgK
  ambient = case.ambient_temperature_K
  f = 2*mean*np.linspace(1., profile.rim_fraction, 201)/(1+profile.rim_fraction)
  jet = source.impulse_mps*tangent[:, :1]
  air = tangent@np.asarray(case.wind_mps)[:, None]
  u = f*jet+(1.-f)*air
  slip = u[:, :, None]*tangent[:, None, :]-case.wind_mps
  t = (f*cp*case.total_temperature_K+(1.-f)*(ca*ambient+.5*case.wind_speed**2)-.5*u**2)/(f*cp+(1.-f)*ca)
  assert u.min() > 0.
  assert f.max() == pytest.approx(case.extent.exhaust_fraction, rel=1.e-9)
  assert np.linalg.norm(slip, axis=2).max() < case.extent.relative_speed_mps
  assert np.max(abs(t-ambient)) < case.extent.temperature_difference_K
####


def test_sampling_and_rotation_through_and_after_the_turn(flow):
  s = flow.sections
  normal, binormal = section_frame(s, flow.case.wind_mps)
  rotated = plume._couple(_turn(_case(), transverse=(50., 0.)), flow.core)
  np.testing.assert_allclose(s.arc_m, rotated.sections.arc_m)
  np.testing.assert_allclose(s.center_m[:, 1:], rotated.sections.center_m[:, 1:2]*[.6, .8], atol=1.e-10)
  i = int(np.argmax(s.center_m[:, 0]))
  for k in (i-1, i, i+1, (len(s.arc_m)+i)//2, len(s.arc_m)-1):
    for offset in (normal[k], -normal[k], binormal):
      r = .72*s.radius_m[k]
      state = sample_xyz(flow, *(s.center_m[k]+offset*r))
      assert state and state.arc_m == pytest.approx(s.arc_m[k]) and state.radial_distance_m == pytest.approx(r)
    ####
    if k == len(s.arc_m)-1:
      continue
    ####
    mid = .5*(s.center_m[k]+s.center_m[k+1])
    at = sample_xyz(flow, *mid)
    assert at and at.arc_m == pytest.approx(.5*(s.arc_m[k]+s.arc_m[k+1]))
  ####
####


def test_block_certificate_agrees_with_pairwise_check_and_protects_against_a_remote_collision(flow, monkeypatch):
  s = flow.sections
  keep = np.unique(np.r_[0, np.arange(len(flow.core.x_m)-1, len(s.arc_m))])
  small = plume.PlumeSections(**{k: v[keep] for k, v in vars(s).items()})
  original = plume._ordered_turn
  calls = []

  def record(*args):
    value = original(*args)
    calls.append(value)
    return value
  ####

  monkeypatch.setattr(plume, '_ordered_turn', record)
  assert plume._sweep_check(small) < 1.
  assert calls == [True]
  monkeypatch.setattr(plume, '_ordered_turn', lambda *args: False)
  assert plume._sweep_check(small) < 1.
  # A straight initial chord can have an arbitrarily large first
  # disk without failing its local test. It collides with the turn.
  radius = np.r_[10.*s.arc_m[-1], small.radius_m]
  c = np.vstack(([-s.arc_m[1], 0., 0.], small.center_m))
  t = np.vstack(([1., 0., 0.], small.tangent))
  extension = {k: np.r_[v[:1], v] for k, v in vars(small).items() if v.ndim == 1}
  extension.update(arc_m=np.r_[-s.arc_m[1], small.arc_m], center_m=c, tangent=t, radius_m=radius)
  collision = replace(small, **extension)
  for test in (record, lambda *args: False):
    monkeypatch.setattr(plume, '_ordered_turn', test)
    with pytest.raises(plume.SweepOverlapError):
      plume._sweep_check(collision)
    ####
  ####
  assert calls[-1] is False
####


def test_do_not_extrapolate_through_a_fold_or_a_live_core(flow):
  with pytest.raises(plume.SweepOverlapError):
    plume._couple(_turn(_case(), 50.), flow.core)
  ####
  active = _turn(_case(), 500.)
  with pytest.raises(ValueError, match='before transfer'):
    plume._couple(active, flow.core)
  ####
  assert plume.oblique_decay_distance(active, 16, flow.core.x_m[-1]) is None
  weak = plume._couple(_turn(_case(), .01), flow.core)
  assert weak.end_m is not None and turn_extents(weak)['turn_m'] is None
  cut = _turn(_case())
  case = cut.model_copy(update={'extent': cut.extent.model_copy(update={'max_arc_length_m': 12.})})
  short = plume._couple(case, flow.core)
  assert short.stop == 'spatial-domain-limit' and short.end_m is None and not turn_extents(short)['axial_reversal']
####


def test_json_and_native_export_preserve_the_choice_and_signed_extents(tmp_path):
  config = tmp_path/'test.json'
  config.write_text(_case().model_dump_json())
  expected = _turn(_case())
  records = []
  for name, extra in (('initial', ['--counterflow', '25', '--crosswind', '30', '40', '--allow-turn', '--compare-still']),
                      ('replay', [])):
    folder = tmp_path/name
    assert visual_cli.main(['--full', '--config', str(config), '--output-dir', str(folder), '--ring-segments', '12',
                            '--split-regions', *extra]) == 0
    record = json.loads((folder/'visual_full.json').read_bytes())
    assert record['config'] == expected.model_dump(mode='json') and 'counterflow' not in record
    assert record['oblique_turn']['turn_reached'] and record['oblique_turn']['final_center_x_m'] < 0.
    assert 'Axial turn at' in sizing_summary(record) and 'Forward gas only' not in sizing_summary(record)
    assert record['plume_end_m'] > record['oblique_turn']['turn_m'] > record['shock_end_m']
    if name == 'initial':
      pair = json.loads((folder/'visual_pair.json').read_bytes())
      assert 'oblique_turn' in json.dumps(pair)
    ####
    raw = (folder/'visual_full_parts.glb').read_bytes()
    scene = json.loads(raw[20:20+int.from_bytes(raw[12:16], 'little')])['scenes'][0]['extras']
    assert scene['oblique_turn'] and not scene['forward_only'] and not scene['recirculation_resolved']
    assert scene['turn_m'] == pytest.approx(record['oblique_turn']['turn_m'])
    records.append(record)
    config.write_text(json.dumps(record['config']))
  ####
  for key in ('oblique_turn', 'source_digest_sha256', 'inventory', 'retained', 'radial_checks'):
    assert records[0][key] == records[1][key]
  ####
####
