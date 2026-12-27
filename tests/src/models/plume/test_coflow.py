"""Coflow, oblique wind and the orientation of exported circular sections."""

import json
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.models.plume.full_plume import solve_full_plume, terminal_dilution
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products import visual_cli
from exhaust_plume.products.full_regions import sample_xyz, section_frame
from exhaust_plume.products.plume_cells import cell_balances
from exhaust_plume.products.plume_gas import audit_gas

FIXTURE = Path(__file__).resolve().parents[4]/'fixtures/products/visual_full_v1.json'


def _case(wind, profile='aligned'):
  data = json.loads(FIXTURE.read_bytes())
  data['verification_rings'] = []
  data['march']['rings'] = 16
  data['wind_mps'] = wind
  if profile == 'aligned':
    data['profile']['concentration_edges'] = (.5, .1, .05, .01)
  elif profile == 'bulk':
    data['profile'] = None
  ####
  return FullPlumeCase.model_validate_json(json.dumps(data))
####


@pytest.mark.parametrize('wind', [(50., 0., 0.), (50., -30., 40.)])
def test_following_and_oblique_gas_crosses_each_pressure_section_exactly_once(wind):
  case = _case(wind)
  flow = solve_full_plume(case)
  assert flow.end_m is not None and flow.completed_cells > 3
  assert flow.audit.maximum_error < 1.e-10
  frames = cell_balances(flow)
  assert len(frames) == flow.completed_cells
  assert frames[-1]['weak_count'] == 2
  for first, second in zip(frames[:-1], frames[1:], strict=True):
    assert first['outlet'] is second['inlet']
    assert first['added_air_kgps'] > 0.
  ####
  assert audit_gas(flow)['relative_total_enthalpy'] < 1.e-10
  s = flow.sections
  e = flow.core.source
  momentum = s.entrained_kgps[:, None]*np.asarray(wind)
  momentum[:, 0] += e.mass_flow_kgps*e.impulse_mps
  np.testing.assert_allclose(s.tangent, momentum/np.linalg.norm(momentum, axis=1, keepdims=True),
                             atol=4.e-15, rtol=0.)
  normal, binormal = section_frame(s, wind)
  np.testing.assert_allclose(np.linalg.norm(normal, axis=1), 1., atol=4.e-15, rtol=0.)
  np.testing.assert_allclose(np.linalg.norm(binormal), 1., atol=4.e-15, rtol=0.)
  np.testing.assert_allclose(np.cross(normal, binormal), s.tangent, atol=4.e-15, rtol=0.)
  i = len(s.arc_m)//2
  xyz = s.center_m[i]+.8*s.radius_m[i]*normal[i]
  hit = sample_xyz(flow, *xyz)
  assert hit is not None and hit.arc_m == pytest.approx(s.arc_m[i])
  assert hit.radial_distance_m == pytest.approx(.8*s.radius_m[i])
  if case.crosswind_speed:
    np.testing.assert_allclose(s.center_m[:, 1]*4, -s.center_m[:, 2]*3, atol=1.e-12)
    assert s.center_m[-1, 2] > 0.
  else:
    np.testing.assert_array_equal(s.center_m[:, 1:], 0.)
    np.testing.assert_allclose(s.center_m[:, 0], s.arc_m, rtol=1.e-12)
  ####
####


def test_rotating_crosswind_about_coflow_preserves_size_and_recovery():
  first = solve_full_plume(_case((120., 50., 0.)))
  second = solve_full_plume(first.case.with_conditions(crosswind_mps=(-30., 40.)))
  assert second.case.wind_mps == (120., -30., 40.)
  assert second.case.wind_speed == 130. and second.case.crosswind_speed == 50.
  assert second.case.with_conditions(coflow_mps=0.).wind_mps == (0., -30., 40.)
  for key in ('arc_m', 'radius_m', 'layer_velocity_mps', 'layer_temperature_K', 'entrained_kgps'):
    np.testing.assert_allclose(getattr(first.sections, key), getattr(second.sections, key), rtol=1.e-12)
  ####
  assert first.extent_driver == second.extent_driver
  assert first.shock_end_m == second.shock_end_m
####


@pytest.mark.parametrize('profile', ['bulk', 'aligned', 'fixed'])
@pytest.mark.parametrize('wind', [(100., 0., 0.), (100., 120., 160.), (400., 30., 40.)])
def test_last_thermal_and_velocity_crossings_include_axial_wind_energy(profile, wind):
  case = _case(wind, profile)
  e = discharge(case)
  events = terminal_dilution(case, e)
  ambient = np.asarray(wind)
  jet = np.array((e.impulse_mps, 0., 0.))
  cp = case.gas.specific_heat_pressure_JpkgK
  cpa = case.ambient_gas.specific_heat_pressure_JpkgK
  ha = cpa*case.ambient_temperature_K+.5*np.dot(ambient, ambient)

  def excess(q, driver):
    # Evaluate primitive states directly at fixed mixture fractions.
    b = np.exp(-q)
    momentum = b*jet+(1-b)*ambient
    unit = momentum/np.linalg.norm(momentum)
    if case.profile is None:
      f = np.array([b])
    else:
      rim = case.profile.rim_fraction
      peak = min(1., 2*b/(1+rim))
      if profile == 'aligned':
        f = peak*np.linspace(1., rim, 2049)
      else:
        f = peak*np.geomspace(1., rim, case.profile.nodes)
      ####
    ####
    speed = f*np.dot(jet, unit)+(1.-f)*np.dot(ambient, unit)
    if driver == 'relative-speed':
      return np.max(np.linalg.norm(speed[:, None]*unit-ambient, axis=1))-case.extent.relative_speed_mps
    ####
    temp = (f*cp*case.total_temperature_K+(1-f)*ha-.5*speed**2)/(f*cp+(1-f)*cpa)
    return np.max(abs(temp-case.ambient_temperature_K))-case.extent.temperature_difference_K
  ####

  for key in ('relative-speed', 'temperature'):
    q = events[key]
    assert q > 0. and excess(q-1.e-4, key) > 0.
    assert abs(excess(q, key)) < 1.e-5
    assert max(excess(u, key) for u in np.linspace(q+1.e-4, q+12, 73)) < 0.
  ####
####


def test_zero_crossflow_coefficient_and_inapplicable_flow_directions_are_explicit():
  axial = _case((20., 0., 0.))
  with pytest.raises(ValueError, match='Reverse axial'):
    axial.with_conditions(coflow_mps=-1.)
  ####
  with pytest.raises(ValueError, match='transverse'):
    axial.with_bend_limit(2.)
  ####
  with pytest.raises(ValueError, match='vacuum'):
    axial.with_conditions(ambient_pressure_Pa=0.)
  ####
  with pytest.raises(ValueError, match='slower'):
    solve_full_plume(axial.with_conditions(coflow_mps=discharge(axial).impulse_mps))
  ####
  data = axial.model_dump()
  data['mixing']['crossflow_coefficient'] = 0.
  free = FullPlumeCase.model_validate(data)
  assert solve_full_plume(free).end_m is not None
  with pytest.raises(ValueError, match='shear vanishes'):
    solve_full_plume(free.with_conditions(crosswind_mps=(250., 0.)))
  ####
####


def test_coflow_colored_export_records_the_actual_velocity_vector(tmp_path):
  case = _case((0., 0., 0.))
  path = tmp_path/'input.json'
  path.write_text(case.model_dump_json(), encoding='utf-8')
  target = tmp_path/'coflow'
  assert visual_cli.main([
    '--full', '--config', str(path), '--output-dir', str(target), '--coflow', '50',
    '--channel', 'mach', '--ring-segments', '16', '--split-regions',
  ]) == 0
  record = json.loads((target/'visual_full.json').read_bytes())
  assert record['config']['wind_mps'] == [50., 0., 0.]
  assert (target/'visual_full_parts.glb').read_bytes()[:4] == b'glTF'
  assert 'following air' in (target/'visual_full_parts.html').read_text(encoding='utf-8')
####
