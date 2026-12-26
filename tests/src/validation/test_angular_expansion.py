"""Angular free-jet assumptions, fluxes, observation limits and export linkage."""

from base64 import b64decode
from collections import Counter
import csv
from hashlib import sha256
import json
from math import pi
import struct

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import AngularExtent, FullPlumeCase, discharge
from exhaust_plume.products.full_regions import exhaust_radii, sample_sr, sample_xyz, solve_full_plume
from exhaust_plume.products.visual_cli import main
from scripts.coverage_expansion import FIXTURE, windows
from scripts.validate_free_expansion import COVERAGE, DIR, MARKERS, OUTPUT, PROTOCOL, build


def _cases():
  return {name: case for name, _, case in windows()}
####


def _records(name):
  with (COVERAGE/name).open(encoding='utf-8', newline='') as handle:
    return {r['case_id']: r for r in csv.DictReader(handle)}
  ####
####


@pytest.mark.parametrize('name', [
  'T2-A2-G2-vacuum', 'T2-sonic-G2-vacuum', 'T2-roundM222-G2-vacuum', 'T2-wide-G2-vacuum',
  'T2-bell-G2-vacuum', 'T3-slender-G2-P5', 'T2-A1-G1-P4', 'T1-A2-G3-P5',
])
def test_each_angular_ring_carries_nozzle_flux_and_unique_states(name):
  base = _cases()[name]
  case = base.with_angular_expansion()
  assert isinstance(case.extent, AngularExtent)
  assert case == FullPlumeCase.model_validate_json(case.model_dump_json(), strict=True)
  assert case.with_angular_expansion() == case
  assert canonical_digest(case) != canonical_digest(base)
  assert 'free_profile' not in base.extent.model_dump()
  assert base.geometry == case.geometry
  reference = discharge(base)
  flow = solve_full_plume(case)
  s, e, edge = flow.core.sections, flow.core.source, flow.core.angular_edge
  assert s is not None and edge is not None
  assert flow.audit.maximum_error < 1.e-10 and flow.profile is None
  assert flow.shock_end_m is flow.end_m is None
  assert flow.stop in ('density-window', 'ambient-pressure', 'jet-knudsen-limit')
  # The existing area-Mach inversion tolerates a 1.e-10 relative
  # change in Mach, amplified by the log-area derivative. Check the
  # inclined launch against the choked mass directly as well.
  assert e.mass_flow_kgps == pytest.approx(reference.mass_flow_kgps, rel=1.e-9)
  if case.lip_slope:
    g = case.gas.gamma
    throat = case.geometry.throat.area_m2
    gas_r = case.gas.specific_gas_constant_JpkgK
    sonic_mass = throat*case.total_pressure_Pa*np.sqrt(g/(gas_r*case.total_temperature_K))
    sonic_mass *= (2/(g+1))**((g+1)/(2*(g-1)))
    assert e.mass_flow_kgps == pytest.approx(sonic_mass, rel=1.e-11)
  ####
  assert e.thrust_N == pytest.approx(reference.thrust_N, rel=1.e-6)
  assert not s.mach.flags.writeable and not edge.knudsen.flags.writeable
  assert np.all(np.diff(s.outer_radius_m, axis=1) > 0.) and np.all(np.diff(s.x_m) > 0.)
  assert np.all(s.static_pressure_Pa >= case.ambient_pressure_Pa*(1-1.e-8))
  assert edge.knudsen.max() <= case.knudsen_limit
  assert edge.pressure_Pa.min() >= case.ambient_pressure_Pa*(1-1.e-8)
  assert np.all(s.mach >= 1.) and np.all(s.radial_velocity_mps >= 0.)
  assert np.all(s.axial_velocity_mps > 0.)
  area = pi*np.diff(s.outer_radius_m**2, axis=1, prepend=0.)
  dm = area*s.density_kgpm3*s.axial_velocity_mps
  np.testing.assert_allclose(dm/dm[:1], 1., rtol=1.e-8)
  np.testing.assert_allclose(dm.sum(axis=1), e.mass_flow_kgps, rtol=1.e-10)
  impulse = dm*s.axial_velocity_mps+(s.static_pressure_Pa-case.ambient_pressure_Pa)*area
  np.testing.assert_allclose(impulse.sum(axis=1), e.thrust_N, rtol=1.e-10)
  total = case.gas.specific_heat_pressure_JpkgK*s.static_temperature_K+.5*(s.axial_velocity_mps**2+s.radial_velocity_mps**2)
  np.testing.assert_allclose(total, e.energy_W/e.mass_flow_kgps, rtol=1.e-10)
  np.testing.assert_allclose(s.static_pressure_Pa/e.pressure_Pa, (s.density_kgpm3/e.density_kgpm3)**case.gas.gamma,
                             rtol=1.e-8, atol=0.)
  # Independently integrate individual annuli, including the partial
  # area of the ring containing the requested mass fraction.
  fractions = (.01, .1, .5, .9, .99, .99999, 1.)
  for target, radius in zip(fractions, exhaust_radii(flow, fractions).T, strict=True):
    weight = np.clip(1-pi*(s.outer_radius_m**2-radius[:, None]**2)/area, 0., 1.)
    np.testing.assert_allclose((weight*dm).sum(axis=1)/e.mass_flow_kgps, target, rtol=1.e-8)
  ####
  for j in (0, 1, 26, len(s.x_m)-1):
    for i in (0, 1, 31, 62, 63):
      x, r = float(s.x_m[j]), float(s.outer_radius_m[j, i])
      state = sample_sr(flow, x, r)
      assert state is not None and state.ring == i and state.station == j
      assert state == sample_xyz(flow, x, 0., -r)
      assert state.exhaust_mass_fraction == 1. and state.pressure_Pa == s.static_pressure_Pa[j, i]
    ####
  ####
####


def test_edge_limit_is_distinct_from_the_last_occupied_annulus():
  name = 'T3-slender-G2-P5'
  base = _cases()[name].with_angular_expansion()
  flow = solve_full_plume(base)
  assert flow.stop == 'jet-knudsen-limit' and flow.core.sections is not None and flow.core.angular_edge is not None
  assert flow.core.angular_edge.knudsen[-1] == pytest.approx(base.knudsen_limit, rel=1.e-8)
  assert flow.core.angular_edge.pressure_Pa[-1] < flow.core.sections.static_pressure_Pa[-1, -1]
  assert flow.sections.arc_m[-1] < .00001*flow.core.source.diameter_m
  other = solve_full_plume(base.with_density_window(.9))
  np.testing.assert_allclose(flow.sections.arc_m, other.sections.arc_m)
  np.testing.assert_allclose(flow.sections.radius_m, other.sections.radius_m)
  with pytest.raises(ValueError, match='angular expansion'):
    base.with_conditions(ambient_pressure_Pa=101325., crosswind_mps=(0., 0.))
  ####
  with pytest.raises(ValueError, match='angular expansion'):
    FullPlumeCase.model_validate_json(FIXTURE.read_bytes()).with_angular_expansion()
  ####
####


def test_angular_cli_saves_the_nonuniform_field_edge_guard_and_mesh(tmp_path):
  args = ['--config', str(FIXTURE), '--output-dir', str(tmp_path), '--angular-expansion']
  with pytest.raises(SystemExit):
    main(['--washed', *args])
  ####
  with pytest.raises(SystemExit):
    main(['--full', *args])
  ####
  assert main(['--full', *args, '--ambient-pressure', '0', '--crosswind', '0', '0',
               '--free-density-ratio', '.5', '--channel', 'density']) == 0
  record = json.loads((tmp_path/'visual_full.json').read_bytes())
  assert record['stop'] == 'density-window' and record['angular']['axis_density_ratio'] == pytest.approx(.5)
  assert record['angular']['axis_mach'] < record['angular']['rim_mach']
  assert record['angular']['edge_pressure_Pa'] < record['angular']['rim_static_pressure_Pa']
  assert record['plume_end_m'] is None and record['wave_count'] is None
  assert record['retained']['path_length_m'] == pytest.approx(.46204, rel=.0001)
  with np.load(tmp_path/'visual_full.npz', allow_pickle=False) as data:
    assert data['core_mach'].shape == (97, 64)
    assert data['edge_guard_pressure_Pa'][-1] == record['angular']['edge_pressure_Pa']
    assert data['core_static_pressure_Pa'][-1, -1] == record['angular']['rim_static_pressure_Pa']
    assert np.all(data['core_outer_radius_m'][:, -1] == data['radius_m'])
  ####
  for suffix in ('', '_cutaway'):
    mesh = (tmp_path/f'visual_full{suffix}.glb').read_bytes()
    magic, version, size, length = struct.unpack_from('<4sIII', mesh)
    assert magic == b'glTF' and version == 2 and size == len(mesh)
    extras = json.loads(mesh[20:20+length])['meshes'][0]['extras']
    assert extras['free_profile'] == 'angular' and extras['channel'] == 'density_kgpm3'
    assert extras['extent_estimate_m'] is None and not extras['production_claim_allowed']
  ####
####


def test_angular_atlas_requires_all_three_grids_and_ties_to_uniform_launch_inputs():
  rows = _records('angular_v1.csv')
  uniform = _records('expansion_v1.csv')
  html = (COVERAGE/'angular.html').read_text(encoding='utf-8')
  payload = json.loads(html.split('<script id="full-data" type="application/json">')[1].split('</script>')[0])
  assert len(rows) == len(uniform) == len(payload['cases']) == 966
  assert Counter(r['extent_status'] for r in rows.values()) == {
    'ambient-pressure': 393, 'jet-knudsen-limit': 314, 'density-window': 259,
  }
  for r in payload['cases']:
    case = FullPlumeCase.model_validate_json(json.dumps(r['config']), strict=True)
    assert isinstance(case.extent, AngularExtent)
    item = rows.pop(r['case_id'])
    control = uniform.pop(item['uniform_case_id'])
    assert control['source_digest_sha256'] == item['uniform_input_sha256']
    assert canonical_digest(case) == item['source_digest_sha256'] == r['source_digest_sha256']
    assert r['plume_end_m'] is r['shock_end_m'] is r['wave_count'] is None
    assert not r['production_claim_allowed'] and r['ranges']['exhaust_fraction'] == [1., 1.]
    assert r['stop'] == item['extent_status'] == item['stop_128'] == item['stop_256']
    assert bool(item['distance_to_density_m']) == (r['stop'] == 'density-window')
    assert r['angular']['axis_density_ratio'] >= case.extent.free_density_ratio*(1-1.e-8)
    assert r['maximum_core_knudsen'] <= case.knudsen_limit
    assert float(item['relative_length_change']) < .009
    assert float(item['relative_diameter_change']) < .002
    assert float(item['relative_error_bound']) < 1.e-7
    assert 0 < float(item['final_90_diameter_m']) < float(item['final_99_diameter_m']) < float(item['max_diameter_m'])
    plot = payload['plots'][r['plot']]
    radii = np.frombuffer(b64decode(plot['radial']), dtype='<f4').reshape((97, 64))
    assert np.all(np.diff(radii, axis=1) > 0.) and np.all(radii[:, -1] == 1.)
  ####
  assert not rows and not uniform
####


def test_sonic_comparison_preserves_the_primary_check_and_labels_the_new_model():
  for path, data in build().items():
    assert path.read_text(encoding='utf-8') == data
  ####
  with OUTPUT.open(encoding='utf-8', newline='') as stream:
    rows = list(csv.DictReader(stream))
  ####
  assert len(rows) == 2*3*3*(3*7+40)
  for model in ('angular', 'uniform'):
    summary = json.loads((DIR/f'{model}.json').read_bytes())
    assert summary['marker_sha256'] == sha256(MARKERS.read_bytes()).hexdigest()
    assert summary['protocol_sha256'] == sha256(PROTOCOL.read_bytes()).hexdigest()
    for check in summary['checks']:
      selected = [r for r in rows if r['case_id'] == check['case_id'] and int(r['rings']) == check['rings']]
      assert len(selected) == 61 and all(r['model'] == model for r in selected)
      for key, metrics in check['metrics'].items():
        part = [r for r in selected if r['metric'] == key]
        assert len(part) == (40 if key == 'radial_mach' else 7)
        assert all((r['reference'] == 'figure-4') == (key == 'radial_mach') for r in part)
        err = np.array([float(r['predicted'])/float(r['reference_value'])-1 for r in part])
        assert metrics['bias'] == pytest.approx(err.mean(), abs=1.e-7)
        assert metrics['rms'] == pytest.approx(np.sqrt(np.mean(err*err)), abs=1.e-7)
        if key == 'radial_mach':
          assert metrics['rms'] == pytest.approx(.043 if model == 'angular' else .182, abs=.001)
        ####
      ####
    ####
  ####
####
