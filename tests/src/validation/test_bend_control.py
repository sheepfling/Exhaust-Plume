"""Separate user-prescribed geometry from unrestricted weak-jet predictions."""

from base64 import b64decode
from collections import Counter
import csv
import json
from math import pi
import struct

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import SweepOverlapError, with_crossflow
from exhaust_plume.models.plume.full_source import BendLimitedMixing, FullPlumeCase
from exhaust_plume.products.full_regions import dimensions, sample_sr, sample_xyz, section_frame, solve_full_plume
from exhaust_plume.products.visual_cli import main
from scripts.coverage_bends import COVERAGE, PRIMARY, RADII, RESOLUTIONS, _solve, withheld
from scripts.coverage_resolution import TRIALS, trial_case
from scripts.coverage_turns import FIXTURE, inspect_turn


@pytest.fixture(scope='module')
def weak():
  return next(c for _, c, _, _ in withheld() if c.case_id == 'npr-round64-1.02-wind')
####


def test_turn_limit_is_an_explicit_subsonic_scenario(weak):
  with pytest.raises(SweepOverlapError):
    solve_full_plume(weak)
  ####
  assert 'minimum_bend_radii' not in weak.model_dump()['mixing']
  for value in (0., 1., -1., np.inf, np.nan, True):
    with pytest.raises(ValueError):
      weak.with_bend_limit(value)
    ####
  ####
  ordinary = FullPlumeCase.model_validate_json(FIXTURE.read_bytes())
  with pytest.raises(ValueError, match='subsonic'):
    solve_full_plume(ordinary.with_bend_limit(2.))
  ####
  for changes in ({'crosswind_mps': (0., 0.)}, {'ambient_pressure_Pa': 1.e-4}):
    with pytest.raises(ValueError, match='continuum'):
      weak.with_conditions(**changes).with_bend_limit(2.)
    ####
  ####
  with pytest.raises(ValueError, match='unrestricted'):
    inspect_turn(weak.with_bend_limit(2.))
  ####
  # A nozzle at low wind should keep its trajectory when the limit is inactive.
  slow = weak.with_conditions(crosswind_mps=(0., 1.))
  plain, controlled = solve_full_plume(slow), solve_full_plume(slow.with_bend_limit(2.))
  assert plain.bend is None and controlled.bend.limited_intervals == 0
  assert controlled.bend.minimum_uptake_ratio == 1. and controlled.bend.last_limited_m is None
  assert np.array_equal(plain.sections.center_m[-1], controlled.sections.center_m[-1])
####


@pytest.mark.parametrize('minimum', RADII)
def test_bend_preserves_each_flux_and_point_owner_in_a_signed_wind(weak, minimum):
  case = weak.with_conditions(crosswind_mps=(-30., 40.)).with_bend_limit(minimum)
  assert isinstance(case.mixing, BendLimitedMixing)
  assert FullPlumeCase.model_validate_json(case.model_dump_json(), strict=True) == case
  flow = solve_full_plume(case)
  assert flow.audit.maximum_error < 1.e-10
  assert flow.audit.maximum_turn_radius_ratio == pytest.approx(1/minimum)
  assert flow.end_m and flow.shock_end_m == 0 and flow.completed_cells == 0
  assert flow.bend.extra_path_m > 0 and 0 < flow.bend.minimum_uptake_ratio < .01
  s, p, source = flow.sections, flow.profile, flow.core.source
  area = pi*np.diff(p.outer_radius_m**2, axis=1, prepend=0.)
  assert np.all(area > 0.)
  m = area*p.density_kgpm3*p.velocity_mps
  assert np.allclose((m*p.exhaust_fraction).sum(axis=1), source.mass_flow_kgps, atol=0., rtol=1.e-10)
  assert np.allclose(m.sum(axis=1), s.entrained_kgps+source.mass_flow_kgps, atol=0., rtol=1.e-10)
  net = (m*p.velocity_mps).sum(axis=1)[:, None]*s.tangent-s.entrained_kgps[:, None]*case.wind_mps
  assert np.allclose(net, [source.thrust_N, 0., 0.], atol=1.e-10*source.thrust_N, rtol=0.)
  cp = case.gas.specific_heat_pressure_JpkgK
  assert cp == case.ambient_gas.specific_heat_pressure_JpkgK
  supplied = (cp*case.ambient_temperature_K+.5*case.wind_speed**2)*s.entrained_kgps
  h = (m*(cp*p.temperature_K+.5*p.velocity_mps**2)).sum(axis=1)-supplied
  assert np.allclose(h, source.energy_W, atol=0., rtol=1.e-10)
  assert np.isclose(s.center_m[-1, 1]/s.center_m[-1, 2], -.75)
  a, b = s.tangent[:-1], s.tangent[1:]
  turn = 2*np.linalg.norm(np.cross(a, b), axis=1)/(1+(a*b).sum(axis=1))
  assert np.all(np.diff(s.arc_m) >= minimum*turn*np.maximum.accumulate(s.radius_m)[1:]*(1.-1.e-8))
  normal, _ = section_frame(s, case.wind_mps)
  at = np.searchsorted(s.arc_m, flow.bend.last_limited_m)
  for k in (0, 1, at//2, at, len(s.arc_m)-1):
    for sign in (-1., 1.):
      for i in (0, 15, 31):
        r = p.outer_radius_m[k, i]
        loc = s.center_m[k]+sign*r*normal[k]
        actual = sample_xyz(flow, *loc)
        assert actual is not None and actual.ring == i and actual.station == k
        assert actual.temperature_K == sample_sr(flow, s.arc_m[k], r).temperature_K
      ####
      assert sample_xyz(flow, *(s.center_m[k]+sign*1.0001*s.radius_m[k]*normal[k])) is None
    ####
  ####
  assert (dimensions(s).bounds_min_m[0] < -.001) == (minimum < 2.)
  other = with_crossflow(flow, .3)
  assert other.bend.minimum_bend_radii == minimum
  assert other.audit.maximum_error < 1.e-10
####


def test_drawing_limit_is_applied_after_the_turn_and_keeps_only_retained_diagnostics(weak):
  base = weak.with_bend_limit(PRIMARY)
  complete = solve_full_plume(base)
  for k in (0, 18, 150, len(complete.sections.arc_m)-2):
    arc = complete.sections.arc_m
    stop = (arc[k]+arc[k+1])/2
    case = base.model_copy(update={'extent': base.extent.model_copy(update={'max_arc_length_m': stop})})
    flow = solve_full_plume(case)
    assert np.array_equal(flow.sections.center_m, complete.sections.center_m[:k+1])
    assert np.array_equal(flow.profile.temperature_K, complete.profile.temperature_K[:k+1])
    assert flow.stop == 'spatial-domain-limit' and flow.end_m is None and not flow.extent_driver
    assert flow.bend.limited_intervals <= k and flow.bend.extra_path_m < stop
    assert flow.bend.last_limited_m is None or flow.bend.last_limited_m <= stop
  ####
####


def test_cli_and_mesh_mark_the_geometry_assumption(tmp_path, weak):
  path = tmp_path/'case.json'
  path.write_text(weak.model_dump_json(), encoding='utf-8')
  args = ['--config', str(path), '--output-dir', str(tmp_path), '--minimum-bend-radii', '2']
  with pytest.raises(SystemExit):
    main(['--washed', *args])
  ####
  assert main(['--full', *args, '--channel', 'exhaust', '--minimum-exhaust', '.1']) == 0
  record = json.loads((tmp_path/'visual_full.json').read_bytes())
  assert record['source_digest_sha256'] == canonical_digest(weak.with_bend_limit(2.))
  assert record['config']['mixing']['minimum_bend_radii'] == 2.
  assert record['bend_control']['minimum_uptake_ratio'] < .004
  assert 'Conditional' in record['claim_limits'][0]
  with np.load(tmp_path/'visual_full.npz', allow_pickle=False) as archive:
    assert np.array_equal(archive['center_m'][-1], record['retained']['tip_center_m'])
  ####
  for suffix in ('', '_cutaway'):
    mesh = (tmp_path/f'visual_full{suffix}.glb').read_bytes()
    size, = struct.unpack_from('<I', mesh, 12)
    extras = json.loads(mesh[20:20+size])['meshes'][0]['extras']
    assert extras['bend_control'] == record['bend_control'] and not extras['production_claim_allowed']
    assert extras['minimum_exhaust_fraction'] == .1
  ####
####


def test_all_grid_checks_and_fields_are_bound_to_the_withheld_operating_points():
  with (COVERAGE/'wind_limits_v1.csv').open(encoding='utf-8') as handle:
    missing = {r['case_id']: r for r in csv.DictReader(handle) if r['route'] == 'rejected'}
  ####
  with (COVERAGE/'bend_limits_v1.csv').open(encoding='utf-8') as handle:
    rows = {r['case_id']: r for r in csv.DictReader(handle)}
  ####
  html = (COVERAGE/'bend_limits.html').read_text(encoding='utf-8')
  data = json.loads(html.split('<script id="full-data" type="application/json">')[1].split('</script>')[0])
  assert len(rows) == len(data['cases']) == 2031
  assert len(missing) == len(data['plots']) == 677
  assert Counter(r['original_case_id'] for r in rows.values()) == Counter(dict.fromkeys(missing, 3))
  for r in data['cases']:
    row = rows.pop(r['case_id'])
    case = FullPlumeCase.model_validate_json(json.dumps(r['config']), strict=True)
    assert canonical_digest(case) == row['source_digest_sha256'] == r['source_digest_sha256']
    assert r['route'] == 'subsonic' and r['plume_end_m'] > 0 and r['wave_count'] == 0
    assert not r['production_claim_allowed'] and row['conditional_geometry'] == 'True'
    assert row['original_input_sha256'] == missing[r['turn']['original_id']]['source_digest_sha256']
    assert float(row['relative_error_bound']) <= 1.e-10
    minimum = case.mixing.minimum_bend_radii
    assert r['turn']['default_view'] == (minimum == PRIMARY)
    raw = data['plots'][r['plot']]
    path = np.frombuffer(b64decode(raw['geometry']), '<f4').reshape(-1, 13)[:, :3]
    if 'bend_path' in r:
      path = np.frombuffer(b64decode(r['bend_path']), '<f4').reshape(-1, 3)
    ####
    assert len(path) == r['section_count'] and (np.diff(path[:, 0]) > 0.).all()
    assert path[-1, 0]*r['exit_diameter_m'] == pytest.approx(r['plume_end_m'])
    assert np.allclose(path[-1, 1:]*r['exit_diameter_m'], r['retained']['tip_center_m'][:2], rtol=2.e-7)
    for n, v in zip(RESOLUTIONS, r['turn']['grids'], strict=True):
      assert float(row[f'axial_m_{n}']) == v['axial_m']
      assert abs(v['axial_m']/r['retained']['axial_reach_m']-1) < .002
      assert abs(v['path_m']/r['plume_end_m']-1) < 1.e-5
      assert v['maximum_turn_ratio']*minimum <= 1.000001
      if minimum == PRIMARY:
        assert v['upstream_m'] == 0.
      ####
    ####
  ####
####


def test_aligned_rim_owner_skips_collapsed_bands_on_both_sides():
  source = next(c for _, c, _, _ in withheld() if c.case_id == 'npr-round-1.02-wind')
  cfg = trial_case(source.with_bend_limit(1.05), *TRIALS[-3])
  flow, values = _solve(cfg)
  s, layer = flow.sections, flow.profile
  assert layer is not None and values['upstream_m'] > 0.
  k = int(np.argmax(np.linalg.norm(np.diff(s.tangent, axis=0), axis=1)/np.diff(s.arc_m)))+1
  owner = sample_sr(flow, float(s.arc_m[k]), float(s.radius_m[k]))
  assert owner and owner.station == k and owner.ring is not None and owner.inner_radius_m < owner.outer_radius_m
  assert owner.ring < layer.outer_radius_m.shape[1]-1
  assert np.all(layer.outer_radius_m[k, owner.ring:] == s.radius_m[k])
  normal, _ = section_frame(s, cfg.wind_mps)
  for sign in (-1, 1):
    wall = sign*normal[k]*s.radius_m[k]
    actual = sample_xyz(flow, *(s.center_m[k]+wall))
    assert actual and actual.zone_id == owner.zone_id and actual.temperature_K == owner.temperature_K
    assert sample_xyz(flow, *(s.center_m[k]+1.000001*wall)) is None
  ####
####


@pytest.mark.parametrize('minimum', RADII)
def test_bend_limit_survives_almost_coincident_turn_and_dilution_stations(minimum):
  source = next(c for _, c, _, _ in withheld() if c.case_id == 'npr-round25-3-w36')
  cfg = trial_case(source.with_bend_limit(minimum), *TRIALS[-1])
  flow, values = _solve(cfg)
  s = flow.sections
  a, b = s.tangent[:-1], s.tangent[1:]
  rotation = 2*np.linalg.norm(np.cross(a, b), axis=1)/(1+(a*b).sum(axis=1))
  required = minimum*rotation*np.maximum.accumulate(s.radius_m)[1:]
  ds = np.diff(s.arc_m)
  k = ds.argmin()
  assert 0 < ds[k] < 5.e-9 and ds[k] >= required[k]
  assert abs(np.linalg.norm(s.center_m[k+1]-s.center_m[k])-ds[k]) < 1.e-15
  assert values['maximum_turn_ratio']*minimum <= 1.+1.e-8
  assert flow.audit.maximum_error < 1.e-10
####
