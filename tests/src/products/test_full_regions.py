"""Full-plume ownership, operational endpoints and portable product checks."""

from __future__ import annotations

from base64 import b64decode
import csv
import json
from math import pi
from pathlib import Path
from struct import unpack_from

import numpy as np
import pytest

from exhaust_plume.products import visual_cli
from exhaust_plume.products._full_mesh import CHANNELS, display_indices, plume_glb
from exhaust_plume.products._visual_full import export_full, full_preview, full_record, render_full_html, sizing_summary
from exhaust_plume.products.full_regions import (
  FullPlumeCase, axis_and_rim, dimensions, disturbance_limits, radial_edges, sample_sr, sample_xyz,
  section_frame, solve_full_plume, state_ranges,
)

FIXTURE = Path(__file__).resolve().parents[3] / 'fixtures/products/visual_full_v1.json'


def _case(**changes):
  raw = json.loads(FIXTURE.read_bytes())
  raw['march']['rings'] = 16
  raw['verification_rings'] = []
  raw['profile'] = None  # Retain the uniform mixed-layer controls.
  raw.update(changes)
  return FullPlumeCase.model_validate_json(json.dumps(raw))
####


@pytest.fixture(scope='module')
def washed():
  return solve_full_plume(_case(wind_mps=(0., -30., 40.)))
####


def test_one_state_at_ring_walls_cell_transitions_and_flat_caps(washed):
  s, cells = washed.sections, washed.core.cells
  edges = radial_edges(washed)
  normal, side = section_frame(s, washed.case.wind_mps)
  core_end = cells[-1].end_station
  for k in (0, 1, cells[0].end_station, cells[-2].end_station, core_end-1, core_end, core_end+1, len(s.arc_m)-1):
    arc, r = s.arc_m[k], s.radius_m[k]
    center = s.center_m[k]
    assert sample_xyz(washed, *center) == sample_sr(washed, arc, 0.)
    assert sample_sr(washed, arc, r*1.000001) is None
    for direct in (side, -normal[k], .6*side+.8*normal[k]):
      if k < core_end:
        for i, radius in enumerate(edges[k]):
          actual = sample_xyz(washed, *(center+direct*radius))
          expected = sample_sr(washed, arc, radius)
          assert actual.zone_id == expected.zone_id and actual.ring == i
          assert actual.region == 'core' and actual.outer_radius_m == pytest.approx(radius)
        ####
      ####
      rim = sample_xyz(washed, *(center+direct*r))
      assert rim.zone_id == sample_sr(washed, arc, r).zone_id
      assert rim.region == ('core' if k == 0 else 'shear-layer' if k < core_end else 'mixed')
      assert sample_xyz(washed, *(center+direct*r*1.000001)) is None
    ####
  ####
  assert sample_sr(washed, s.arc_m[cells[0].end_station], 0.).cell == cells[1].index
  assert sample_xyz(washed, -.0001, 0., 0.) is None
  assert sample_xyz(washed, *(s.center_m[-1]+.0001*s.tangent[-1])) is None
  with pytest.raises(ValueError):
    sample_sr(washed, 0., float('nan'))
  ####
  with pytest.raises(ValueError):
    sample_xyz(washed, 0., 0., float('inf'))
  ####
####


def test_interpolated_spans_and_midpoint_tie_are_single_valued(washed):
  s = washed.sections
  _, side = section_frame(s, washed.case.wind_mps)
  for i in (0, 24, washed.core.cells[-1].end_station-1, len(s.arc_m)-3):
    for t in (.001, .499, .5, .501, .99):
      def interp(a):
        return (1-t)*a[i]+t*a[i+1]
      ####
      center, tangent, arc = interp(s.center_m), interp(s.tangent), interp(s.arc_m)
      normal = np.cross(side, tangent/np.linalg.norm(tangent))
      for radius in (0., interp(s.core_radius_m), interp(s.radius_m)):
        point = center+radius*(.6*side-.8*normal)
        a, b = sample_sr(washed, arc, radius), sample_xyz(washed, *point)
        assert a.zone_id == b.zone_id
        if i == 24:
          assert a.station == i+int(t >= .5)
        ####
      ####
    ####
  ####
####


def test_distinct_thresholds_and_conservative_extent(washed):
  end = disturbance_limits(washed)
  s, e = washed.sections, washed.case.extent
  assert 0 < end['core_transfer_m'] == washed.shock_end_m < end['temperature_m'] < end['relative_speed_m'] < washed.end_m
  assert end['exhaust_m'] == pytest.approx(washed.end_m)
  assert end['thermal_and_speed_m'] == end['relative_speed_m']
  i = int(np.argmin(abs(s.arc_m-end['temperature_m'])))
  j = int(np.argmin(abs(s.arc_m-end['relative_speed_m'])))
  assert s.layer_temperature_K[i] == pytest.approx(washed.case.ambient_temperature_K+e.temperature_difference_K)
  assert np.linalg.norm(s.tangent[j]*s.layer_velocity_mps[j]-washed.case.wind_mps) == pytest.approx(e.relative_speed_mps)
  a, b = end['last_supersonic_bracket_m']
  assert sample_sr(washed, a, 0.).mach > 1 >= sample_sr(washed, b, 0.).mach
  assert not any(value is None for value in end.values())
  for case in (_case(wind_mps=(0., 0., 0.), ambient_pressure_Pa=0.), _case(extent={'max_arc_length_m': 1.})):
    flow = solve_full_plume(case)
    assert all(x is None for x in disturbance_limits(flow).values())
    assert full_record(flow)['plume_end_m'] is None and flow.shock_end_m is None
  ####
####


def test_exact_frusta_in_still_air_and_axis_and_rim_states():
  flow = solve_full_plume(_case(wind_mps=(0., 0., 0.)))
  s = flow.sections
  size = dimensions(s)
  a, b = s.radius_m[:-1], s.radius_m[1:]
  assert size.volume_m3 == pytest.approx(pi/3*np.dot(a*a+a*b+b*b, np.diff(s.arc_m)), rel=1.e-12)
  assert size.crosswind_drift_m == 0 and size.axial_reach_m == pytest.approx(size.path_length_m)
  fields, span = axis_and_rim(flow), state_ranges(flow)
  for i in (0, 1, 73, len(s.arc_m)-1):
    for name, r in (('axis', 0.), ('rim', s.radius_m[i])):
      z = sample_sr(flow, s.arc_m[i], r)
      for prop in ('pressure_Pa', 'temperature_K', 'mach', 'density_kgpm3'):
        actual = getattr(z, prop)
        assert fields[name+'_'+prop][i] == actual
        assert span[prop][0] <= actual <= span[prop][1]
      ####
    ####
  ####
####


def _unpack_mesh(blob):
  assert unpack_from('<4sII', blob) == (b'glTF', 2, len(blob))
  n, kind = unpack_from('<I4s', blob, 12)
  assert kind == b'JSON'
  spec = json.loads(blob[20:20+n])
  assert unpack_from('<I4s', blob, 20+n) == (len(blob)-28-n, b'BIN\x00')
  arrays = []
  for v, dtype in zip(spec['bufferViews'], ('<f4', '<f4', '<u4'), strict=True):
    arrays.append(np.frombuffer(blob, dtype=dtype, count=v['byteLength']//4, offset=28+n+v['byteOffset']).reshape(-1, 3))
  ####
  return spec['meshes'][0]['extras'], *arrays
####


@pytest.mark.parametrize('cut', [False, True])
def test_closed_oriented_colored_mesh(washed, cut):
  extras, points, rgb, faces = _unpack_mesh(plume_glb(washed, channel='pressure', cutaway=cut))
  assert extras['cutaway'] == cut and extras['channel'] == 'pressure_Pa'
  assert extras['extent_estimate_m'] == washed.end_m and not extras['production_claim_allowed']
  assert points.shape == rgb.shape and np.all((0 <= rgb) & (rgb <= 1))
  assert len(np.unique(rgb, axis=0)) > (20 if cut else 1)
  assert faces.max()+1 == len(points)
  edges = np.vstack((faces[:, :2], faces[:, 1:], faces[:, [2, 0]])).astype(np.int64)
  lookup = len(points)*edges[:, 0]+edges[:, 1]
  opposite = len(points)*edges[:, 1]+edges[:, 0]
  assert len(np.unique(lookup)) == len(lookup)
  np.testing.assert_array_equal(np.sort(lookup), np.sort(opposite))
  a, b, c = points[faces].astype(float).transpose(1, 0, 2)
  normals = np.cross(b-a, c-a)
  assert np.all(np.linalg.norm(normals, axis=1) > 0)
  volume = (a*normals).sum()/6
  assert volume == pytest.approx(dimensions(washed.sections).volume_m3*(.5 if cut else 1.), rel=.01)
####


def test_sampled_view_encodes_the_actual_core_and_does_not_expose_markup(washed):
  preview, record = full_preview(washed), full_record(washed)
  from exhaust_plume.products._visual_full import _concentration_samples
  from exhaust_plume.products.plume_concentration import concentration_regions

  regions = concentration_regions(washed)
  ids, counts = _concentration_samples(washed, regions)
  assert set(display_indices(washed, per_cell=28, tail=72)) <= set(ids)
  packed = np.frombuffer(b64decode(preview['concentration']), '<u2').reshape(-1, len(regions))
  np.testing.assert_array_equal(packed, counts)
  for i, region in enumerate(regions):
    s = washed.sections
    np.testing.assert_array_equal(np.where(counts[:, i], s.radius_m[ids], s.core_radius_m[ids]), region.radius_m[ids])
  ####
  p = np.frombuffer(b64decode(preview['geometry']), '<f4').reshape(-1, 13)
  np.testing.assert_allclose(p[:, 3]*record['exit_diameter_m'], washed.sections.radius_m[ids], rtol=2.e-7)
  lo, hi, raw = preview['pressure']
  field = np.exp(lo+np.frombuffer(b64decode(raw), '<u2').astype(float)*(hi-lo)/65535).reshape(-1, preview['depth'])
  np.testing.assert_allclose(field[:, 0], washed.core.sections.static_pressure_Pa[ids[:len(field)], 0], rtol=3.e-5)
  html = render_full_html([{**record, 'plot': 0, 'case_id': '</script><img>'}], [preview])
  assert '</script><img>' not in html and '/* FULL_PLUMES */' not in html and 'https://' not in html
####


def test_cli_roundtrip_station_table_archive_and_collision_checks(tmp_path):
  case = _case()
  config = tmp_path/'input.json'
  config.write_text(case.model_dump_json(), encoding='utf-8')
  out = tmp_path/'result'
  args = ['--full', '--config', str(config), '--output-dir', str(out)]
  assert visual_cli.main(args+['--sample-sr', '2', '.001', '--channel', 'mach', '--ring-segments', '24']) == 0
  record = json.loads((out/'visual_full.json').read_bytes())
  assert record['config'] == case.model_dump(mode='json') and record['sample']['zone']['region'] == 'core'
  assert record['mesh_channel'] == 'mach'
  with (out/'visual_full.csv').open(newline='') as stream:
    rows = list(csv.DictReader(stream))
  ####
  with np.load(out/'visual_full.npz', allow_pickle=False) as raw:
    assert len(rows) == len(raw['arc_m']) == record['section_count']
    assert raw['core_outer_radius_m'].shape[1] == case.march.rings
    assert raw['layer_pressure_Pa'][0] == 0 and raw['layer_pressure_Pa'][-1] == case.ambient_pressure_Pa
    assert float(rows[-1]['radius_m']) == raw['radius_m'][-1]
    assert float(rows[0]['axis_temperature_K']) == raw['core_static_temperature_K'][0, 0]
  ####
  assert '/* FULL_PLUMES */' not in (out/'visual_full.html').read_text()
  with pytest.raises(FileExistsError):
    export_full(config, out, preview=False)
  ####
  for bad in (['--sample-xr', '1', '0'], ['--time-s', '2'], ['--channel', 'unknown'], ['--maximum-section-count', '5']):
    with pytest.raises(SystemExit):
      visual_cli.main(args+bad)
    ####
  ####
####


def test_empty_mesh_stops_and_no_wind_expansion_mesh_channels(tmp_path):
  f = solve_full_plume(_case(wind_mps=(0., 0., 0.), ambient_pressure_Pa=0.))
  for key in CHANNELS:
    metadata, _, colors, _ = _unpack_mesh(plume_glb(f, channel=key))
    assert np.isfinite(colors).all() and metadata['extent_estimate_m'] is None
  ####
  config = tmp_path/'input.json'
  config.write_text(_case(extent={'max_arc_length_m': 1.e-14}).model_dump_json())
  paths = export_full(config, tmp_path/'cut', preview=True, sample_xyz=(-1., 0., 0.))
  assert len(paths) == 4 and not any(p.suffix == '.glb' for p in paths)
  summary = json.loads(paths[0].read_bytes())
  assert summary['sample']['status'] == 'outside' and summary['mesh_channel'] is None
  assert summary['retained']['volume_m3'] == 0. and summary['plume_end_m'] is None
####


def test_coordinate_bounds_enclose_disks_between_stations(washed):
  s = washed.sections
  size = dimensions(s)
  low, high = np.array(size.bounds_min_m), np.array(size.bounds_max_m)
  # The tip's oblique end cap extends beyond the last center coordinate.
  assert high[0] > size.axial_reach_m
  assert low[1] < size.tip_center_m[1] < 0 < size.tip_center_m[2] < high[2]
  for t in np.linspace(0., 1., 41):
    def interpolate(a):
      return (1-t)*a[:-1]+t*a[1:]
    ####
    center = interpolate(s.center_m)
    normal = interpolate(s.tangent)
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    half = np.sqrt(np.maximum(0., 1.-normal**2))*interpolate(s.radius_m)[:, None]
    assert np.all(center-half >= low-1.e-9)
    assert np.all(center+half <= high+1.e-9)
  ####
####


def test_mixed_rings_own_their_rims_and_exhaust_disks_contain_the_reported_mass(tmp_path):
  from exhaust_plume.products.full_regions import exhaust_radii

  case = _case(profile={'nodes': 32}, wind_mps=(0., -30., 40.))
  flow = solve_full_plume(case)
  s, p = flow.sections, flow.profile
  assert p is not None
  normal, _ = section_frame(s, case.wind_mps)
  r90, r99, full = exhaust_radii(flow, (.9, .99, 1.)).T
  assert np.all((0 < r90) & (r90 < r99) & (r99 < full))
  np.testing.assert_array_equal(full, s.radius_m)
  for fraction in ((), (0.,), (-.1,), (1.01,), (np.nan,)):
    with pytest.raises(ValueError):
      exhaust_radii(flow, fraction)
    ####
  ####
  data = axis_and_rim(flow)
  for i in (1, 18, len(s.arc_m)//2, len(s.arc_m)-15, len(s.arc_m)-1):
    for k, r in enumerate(p.outer_radius_m[i]):
      region = sample_sr(flow, float(s.arc_m[i]), r)
      assert region.ring == k and region.region != 'core'
      assert region.temperature_K == p.temperature_K[i, k]
      assert sample_xyz(flow, *(s.center_m[i]+normal[i]*r)).zone_id == region.zone_id
    ####
    assert data['rim_temperature_K'][i] == p.temperature_K[i, -1]
    core = flow.core.sections
    for target, radius in ((.9, r90[i]), (.99, r99[i])):
      gas = 0.
      if s.core_radius_m[i] > 0:
        walls = core.outer_radius_m[i]*s.core_scale[i]
        section = pi*np.diff(np.minimum(walls, radius)**2, prepend=0.)
        gas = float((section*core.density_kgpm3[i]*core.axial_velocity_mps[i]).sum())
      ####
      section = pi*np.diff(np.minimum(p.outer_radius_m[i], radius)**2, prepend=min(radius, s.core_radius_m[i])**2)
      gas += float((section*p.density_kgpm3[i]*p.velocity_mps[i]*p.exhaust_fraction[i]).sum())
      assert gas/flow.core.source.mass_flow_kgps == pytest.approx(target, abs=1.e-10)
    ####
  ####
  path = tmp_path / 'radial.json'
  path.write_text(case.model_dump_json())
  files = export_full(path, tmp_path/'radial', preview=True, sample_sr_point=(flow.end_m, 0.))
  summary = json.loads(files[0].read_bytes())
  assert summary['mixing_profile'] == 'radial' and summary['limits_apply_to'] == 'all-rings'
  assert summary['sample']['zone']['exhaust_mass_fraction'] == pytest.approx(.01)
  assert summary['last_ring_extrema']['max_temperature_difference_K'] <= 10
  with np.load(files[2], allow_pickle=False) as archive:
    np.testing.assert_array_equal(archive['exhaust_90_radius_m'], r90)
    for key, a in vars(p).items():
      np.testing.assert_array_equal(archive['mixed_'+key], a)
    ####
  ####
####


@pytest.mark.parametrize('wind', [(0., 50., 0.), (0., -30., 40.)])
def test_weak_jet_keeps_only_certified_sweeps_through_a_tight_turn(wind):
  from exhaust_plume.models.plume.full_plume import SweepOverlapError

  # In this pressure range the internal-shock solution leaves a slow,
  # subsonic jet. The all-future-angle bound alone would reject both.
  initial = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  case = initial.model_copy(update={
    'total_pressure_Pa': 101325.*1.1, 'ambient_pressure_Pa': 101325., 'wind_mps': wind,
    'mixing': initial.mixing.model_copy(update={'crossflow_coefficient': .3}),
  })
  result = solve_full_plume(case)
  s = result.sections
  assert result.core.route == 'subsonic' and result.end_m
  assert .90 < result.audit.maximum_turn_radius_ratio < .95
  assert result.audit.maximum_error < 1.e-10
  # Use a transported normal independently of the station inverse.
  binormal = np.cross([1., 0., 0.], np.array(wind)/50.)
  for i in range(len(s.arc_m)-1):
    for f in (.2, .7):
      center = (1-f)*s.center_m[i]+f*s.center_m[i+1]
      tangent = (1-f)*s.tangent[i]+f*s.tangent[i+1]
      normal = np.cross(binormal, tangent)/np.linalg.norm(tangent)
      radius = (1-f)*s.radius_m[i]+f*s.radius_m[i+1]
      length = (1-f)*s.arc_m[i]+f*s.arc_m[i+1]
      for sign in (-1., 1.):
        state = sample_xyz(result, *(center+sign*.999*radius*normal))
        assert state and state.arc_m == pytest.approx(length, abs=1.e-10)
        assert state.radial_distance_m == pytest.approx(.999*radius, abs=1.e-10)
      ####
    ####
  ####
  with pytest.raises(SweepOverlapError, match='single-valued'):
    solve_full_plume(case.model_copy(update={'total_pressure_Pa': 101325.*1.02}))
  ####
####


@pytest.mark.parametrize('threshold', [.01, .05, .10, .5, 1.])
@pytest.mark.parametrize('cut', [False, True])
def test_mesh_of_one_concentration_is_closed_and_matches_the_measured_volume(threshold, cut):
  from exhaust_plume.products.plume_concentration import concentration_regions

  flow = solve_full_plume(_case(profile={'nodes': 32}, wind_mps=(0., -30., 40.)))
  extras, points, rgb, faces = _unpack_mesh(plume_glb(flow, channel='exhaust', cutaway=cut, minimum_exhaust=threshold))
  region, = concentration_regions(flow, (threshold,))
  assert extras['minimum_exhaust_fraction'] == threshold
  assert extras['concentration_region'] == region.summary()
  assert extras['displayed_length_m'] == pytest.approx(region.last_arc_m)
  assert extras['extent_estimate_m'] == flow.end_m
  assert np.all(np.isfinite(points)) and np.all((0. <= rgb) & (rgb <= 1.))
  edges = np.vstack((faces[:, :2], faces[:, 1:], faces[:, [2, 0]])).astype(np.int64)
  directed = len(points)*edges[:, 0]+edges[:, 1]
  reverse = len(points)*edges[:, 1]+edges[:, 0]
  assert len(np.unique(directed)) == len(directed)
  np.testing.assert_array_equal(np.sort(directed), np.sort(reverse))
  a, b, c = points[faces].astype(float).transpose(1, 0, 2)
  normals = np.cross(b-a, c-a)
  assert np.all(np.linalg.norm(normals, axis=1) > 0.)
  volume = (a*normals).sum()/6
  assert volume == pytest.approx(region.volume_m3*(.5 if cut else 1.), rel=.006)
####


def test_minimum_exhaust_option_retains_whole_gas_field_and_exact_concentration_steps(tmp_path):
  config, out = tmp_path/'input.json', tmp_path/'output'
  case = _case(profile={'nodes': 32})
  config.write_text(case.model_dump_json(), encoding='utf-8')
  args = ['--full', '--config', str(config), '--output-dir', str(out)]
  for bad in ('0', '-.01', '2', 'nan', 'inf'):
    with pytest.raises(SystemExit):
      visual_cli.main([*args, '--minimum-exhaust', bad])
    ####
  ####
  with pytest.raises(SystemExit):
    visual_cli.main(['--train', *args[1:], '--minimum-exhaust', '.1'])
  ####
  assert visual_cli.main([*args, '--minimum-exhaust', '.075']) == 0
  data = json.loads((out/'visual_full.json').read_bytes())
  assert data['mesh_minimum_exhaust'] == .075
  assert [r['mass_fraction'] for r in data['concentration_regions']] == [.5, .1, .05, .01, .075]
  selected = data['concentration_regions'][-1]
  assert 0 < selected['last_arc_m'] < data['plume_end_m']
  for name in ('visual_full.glb', 'visual_full_cutaway.glb'):
    extra, *_ = _unpack_mesh((out/name).read_bytes())
    assert extra['concentration_region'] == selected
  ####
  with (out/'visual_full.csv').open(newline='') as stream:
    rows = list(csv.DictReader(stream))
  ####
  with np.load(out/'visual_full.npz', allow_pickle=False) as arrays:
    assert arrays['arc_m'][-1] == data['plume_end_m']
    np.testing.assert_allclose(arrays['concentration_fractions'], [.5, .1, .05, .01, .075])
    radii = arrays['concentration_radius_m']
    assert radii.shape == (len(rows), 5)
    assert np.all(radii <= arrays['radius_m'][:, None])
    np.testing.assert_array_equal(radii[:, 1], [float(row['radius_at_least_10pct_m']) for row in rows])
    np.testing.assert_array_equal(radii[:, -1], [float(row['custom_concentration_radius_m']) for row in rows])
    assert radii[-1, -1] == 0 and radii[-1, 3] > 0
    a, b = arrays['concentration_upstream_mid_radius_m'], arrays['concentration_downstream_mid_radius_m']
    assert a.shape == b.shape == (len(rows)-1, 5) and np.any(a != b)
  ####
####


def test_cli_diameter_triggers_new_calculation_and_records_resized_geometry(tmp_path):
  case = _case()
  src = tmp_path/'nozzle.json'
  src.write_text(case.model_dump_json(), encoding='utf-8')
  out = tmp_path/'resized'
  args = ['--config', str(src), '--output-dir', str(out), '--exit-diameter']
  for invalid in ('nan', '-0.3', '0', 'inf'):
    with pytest.raises(SystemExit):
      visual_cli.main(['--full', *args, invalid])
    ####
  ####
  with pytest.raises(SystemExit):
    visual_cli.main(['--washed', *args, '.25'])
  ####
  assert visual_cli.main(['--full', *args, '.25', '--minimum-exhaust', '.1']) == 0
  record = json.loads((out/'visual_full.json').read_text())
  direct = full_record(solve_full_plume(case.with_exit_diameter(.25)))
  assert record['config'] == direct['config'] and record['source_digest_sha256'] == direct['source_digest_sha256']
  assert record['exit_diameter_m'] == pytest.approx(.25)
  assert record['concentration_regions'] == direct['concentration_regions']
  with np.load(out/'visual_full.npz', allow_pickle=False) as arrays:
    assert arrays['radius_m'][0] == pytest.approx(.125)
  ####
  assert src.read_text() == case.model_dump_json()
####


def test_browser_similarity_matches_native_resolve_and_blocks_regime_changes():
  import shutil
  import subprocess

  node = shutil.which('node')
  if node is None:
    pytest.skip('Node.js is required to execute the embedded JavaScript')
  ####
  case = _case(profile={'nodes': 16, 'local_limits': True, 'rim_fraction': .01}, verification_rings=[12])
  original = full_record(solve_full_plume(case))
  thin = full_record(solve_full_plume(_case(ambient_pressure_Pa=1.)))
  vacuum = full_record(solve_full_plume(_case(ambient_pressure_Pa=0., wind_mps=[0., 0., 0.])))
  expected = full_record(solve_full_plume(case.with_exit_diameter(.25)))
  html = render_full_html([], [])
  area = html[html.index('const speed=c=>'):html.index('const num=')]
  helpers = html[html.index('const exactRatio='):html.index('function atSize(')]
  program = area+helpers+"""
const [a,b,c] = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const before=JSON.stringify(a);
const r=resizeCase(a,Math.PI*.125**2/9);
const blocked=[resizeCase(b,1),resizeCase(a,1e-11),resizeCase({...a,stop:'jet-knudsen-limit'},.01),
  resizeCase({...a,config:{...a.config,extent:{max_arc_length_m:2}}},.02)];
if (JSON.stringify(a)!==before) throw new Error('mutated reference case');
console.log(JSON.stringify([r,blocked,resizeCase(c,.02)]));
"""
  result = subprocess.run([node, '-e', program], input=json.dumps([original, thin, vacuum]),
                          capture_output=True, text=True, check=True)
  actual, blocked, window = json.loads(result.stdout)
  assert 'source_digest_sha256' not in actual
  assert actual['similarity']['reference_digest_sha256'] == original['source_digest_sha256']
  assert actual['wave_count'] == expected['wave_count']
  for key, bounds in expected['ranges'].items():
    assert actual['ranges'][key] == pytest.approx(bounds)
  ####
  assert actual['config']['geometry']['exit_area_m2'] == pytest.approx(expected['config']['geometry']['exit_area_m2'])
  assert actual['ambient_knudsen'] == pytest.approx(expected['ambient_knudsen'])
  assert actual['maximum_core_knudsen'] == pytest.approx(expected['maximum_core_knudsen'])
  assert actual['decay_range'] == pytest.approx(expected['decay_range'])
  assert actual['shock_end_m'] == pytest.approx(expected['shock_end_m'])
  assert actual['plume_end_m'] == pytest.approx(expected['plume_end_m'])
  for key in ('retained', 'disturbance_limits'):
    for field, value in expected[key].items():
      assert actual[key][field] == pytest.approx(value)
    ####
  ####
  for key in ('concentration_regions', 'radial_checks', 'cells', 'dilution'):
    for scaled, solved in zip(actual[key], expected[key], strict=True):
      for field, value in solved.items():
        if field.endswith(('_m', '_m3')):
          assert scaled[field] == pytest.approx(value)
        ####
      ####
    ####
  ####
  for entry in blocked:
    assert entry['route'] == 'recompute' and entry['plot'] is None and entry['reason']
    assert entry['plume_end_m'] is None and entry['wave_count'] is None and 'retained' not in entry
    FullPlumeCase.model_validate_json(json.dumps(entry['config']), strict=True)
  ####
  assert window['decay_range'] is None
  assert window['route'] == 'free' and window['plume_end_m'] is None
  assert window['retained']['path_length_m'] == pytest.approx(vacuum['retained']['path_length_m']*2**.5)
####


def test_resolution_interval_uses_each_mapped_grid_and_excludes_partial_and_unresolved_runs():
  case = _case(verification_rings=[8, 12, 24])
  record = full_record(solve_full_plume(case))
  checks = record['radial_checks']
  assert [r['rings'] for r in checks] == [8, 12, 16, 24]
  counts = [r['cells'] for r in checks]
  lengths = [r['coupled_candidate_m'] for r in checks]
  assert record['decay_range'] == pytest.approx({
    'minimum_cells': min(counts), 'maximum_cells': max(counts), 'earliest_m': min(lengths), 'latest_m': max(lengths),
    'relative_span': (max(lengths)-min(lengths))/record['shock_end_m'],
  })
  for grid in checks:
    refined = case.model_copy(update={'march': case.march.model_copy(update={'rings': grid['rings']}), 'verification_rings': ()})
    actual = solve_full_plume(refined)
    assert actual.shock_end_m == pytest.approx(grid['coupled_candidate_m'], rel=2.e-8)
    assert full_record(actual)['decay_range'] is None
  ####
  limit = case.extent.model_copy(update={'max_arc_length_m': 1.5})
  cropped = full_record(solve_full_plume(case.model_copy(update={'extent': limit})))
  assert cropped['shock_end_m'] is None and cropped['decay_range'] is None
  disputed = full_record(solve_full_plume(_case(ambient_pressure_Pa=100., verification_rings=[64])))
  assert disputed['route'] == 'bulk' and disputed['decay_range'] is None
  assert any(g['coupled_candidate_m'] is not None for g in disputed['radial_checks'])
####


def test_cli_summary_measures_actual_regions_with_changed_gas_and_mixing_targets(tmp_path, capsys):
  case = _case(profile={'nodes': 16})
  src = tmp_path/'ref.json'
  src.write_text(case.model_dump_json(), encoding='utf-8')
  out = tmp_path/'new'
  opts = ['--config', str(src), '--output-dir', str(out), '--ring-segments', '8', '--no-preview']
  for extra in (['--summary'], ['--gamma', '1.21'], ['--mixing-limits', '.005', '5', '15']):
    with pytest.raises(SystemExit):
      visual_cli.main(['--washed', *opts, *extra])
    ####
  ####
  for err in ('--gamma 1', '--gamma nan', '--mixing-limits 0 5 10', '--mixing-limits .5 -1 20',
              '--mixing-limits .1 5 inf', '--ambient-pressure 0 --crosswind 0 0 --mixing-limits .1 5 10'):
    with pytest.raises(SystemExit):
      visual_cli.main(['--full', *opts, *err.split()])
    ####
  ####
  assert not out.exists()
  capsys.readouterr()
  assert visual_cli.main(['--full', *opts, '--summary', '--gamma', '1.3', '--mixing-limits', '.005', '5', '12',
                          '--minimum-exhaust', '.17', '--align-exhaust']) == 0
  text = capsys.readouterr().out
  state = json.loads((out/'visual_full.json').read_bytes())
  actual = FullPlumeCase.model_validate_json(json.dumps(state['config']), strict=True)
  assert actual.gas.gamma == 1.3 and actual.ambient_gas == case.ambient_gas
  assert actual.gas.molar_mass_kg_per_mol == case.gas.molar_mass_kg_per_mol
  assert actual.gas.species_mass_fractions == case.gas.species_mass_fractions
  assert actual.extent == case.with_mixing_limits(.005, 5., 12.).extent
  assert state['plume_end_m'] is not None and state['mesh_minimum_exhaust'] == .17
  assert 'Every ring' in text and 'exhaust <= 0.5%' in text and 'within 5 K and 12 m/s' in text
  assert f"{state['plume_end_m']:.5g} m path" in text and 'Mixing endpoint' in text
  assert '>=17%' in text
  for part in state['inventory']:
    if part['part'] != 'minimum':
      continue
    ####
    marker = f">={100*part['minimum']:g}%"
    line = next(s for s in text.splitlines() if s.startswith(marker))
    data = [part['end_m'], part['maximum_diameter_m'], part['volume_m3']]
    data.extend(part['fields'][field][1] for field in ('temperature_K', 'pressure_Pa', 'density_kgpm3'))
    data.append(part['fields']['mach'][2])
    assert line.split()[1:] == [f'{x:.4g}' for x in data]
  ####
  assert src.read_text() == case.model_dump_json()
####


def test_summary_does_not_turn_windows_and_early_stops_into_complete_plumes(washed):
  report = sizing_summary(full_record(washed))
  assert 'Pressure decay' in report and 'on one grid' in report
  vacuum = _case(ambient_pressure_Pa=0., wind_mps=(0., 0., 0.))
  window = sizing_summary(full_record(solve_full_plume(vacuum)))
  assert 'Expansion window' in window and 'No mixing endpoint' in window and '>=10%' not in window
  limit = washed.case.extent.model_copy(update={'max_arc_length_m': 1.e-6})
  short = sizing_summary(full_record(solve_full_plume(washed.case.model_copy(update={'extent': limit}))))
  assert 'Retained segment' in short and 'Pressure decay unconfirmed' in short
  assert 'Volume-weighted means' not in short
  bulk = sizing_summary(full_record(solve_full_plume(_case(ambient_pressure_Pa=100., verification_rings=[64]))))
  assert 'Bulk adjustment' in bulk and 'unresolved' in bulk and '0 cycles' not in bulk
####


def test_cli_new_operating_conditions_recompute_all_outputs_and_preserve_the_input(tmp_path):
  case = _case()
  src = tmp_path/'nozzle.json'
  src.write_text(case.model_dump_json(), encoding='utf-8')
  common = ['--config', str(src), '--output-dir', str(tmp_path/'changed')]
  for key, value in (
    ('--altitude-km', '12.5'), ('--ambient-pressure', '8000'), ('--ambient-temperature', '300'),
    ('--crosswind', '0 0'), ('--total-pressure', '300000'), ('--total-temperature', '1000'),
  ):
    with pytest.raises(SystemExit):
      visual_cli.main(['--washed', *common, key, *value.split()])
    ####
  ####
  for invalid in (
    '--altitude-km 10 --ambient-pressure 0', '--altitude-km 100', '--crosswind nan 5',
    '--ambient-pressure 0', '--total-pressure 100', '--ambient-temperature -1',
  ):
    with pytest.raises(SystemExit):
      visual_cli.main(['--full', *common, *invalid.split()])
    ####
  ####
  assert not (tmp_path/'changed').exists()
  assert visual_cli.main(['--full', *common, '--altitude-km', '12.5', '--crosswind', '-15', '20',
                          '--total-temperature', '900', '--exit-diameter', '.23', '--ring-segments', '8']) == 0
  record = json.loads((tmp_path/'changed'/'visual_full.json').read_text())
  direct = full_record(solve_full_plume(case.with_exit_diameter(.23).with_conditions(
    altitude_km=12.5, crosswind_mps=(-15., 20.), total_temperature_K=900.,
  )))
  for k in ('config', 'source_digest_sha256', 'retained', 'concentration_regions', 'ranges', 'route'):
    assert record[k] == json.loads(json.dumps(direct[k], allow_nan=False))
  ####
  with np.load(tmp_path/'changed'/'visual_full.npz') as arrays:
    tip = arrays['center_m'][-1]
    assert tip[1] < 0 < tip[2] and tip[1]/tip[2] == pytest.approx(-.75)
  ####
  assert visual_cli.main(['--full', '--config', str(src), '--output-dir', str(tmp_path/'vacuum'),
                          '--ambient-pressure', '0', '--ambient-temperature', '230', '--crosswind', '0', '0',
                          '--total-pressure', '1800000', '--ring-segments', '8', '--no-preview']) == 0
  window = json.loads((tmp_path/'vacuum'/'visual_full.json').read_text())
  assert window['route'] == 'free' and window['plume_end_m'] is None
  assert window['config']['total_pressure_Pa'] == 1800000. and window['config']['ambient_temperature_K'] == 230.
  assert src.read_text() == case.model_dump_json()
####


@pytest.mark.parametrize('wind', [(0., 0., 0.), (0., -30., 40.)])
def test_aligned_rings_collapse_at_dilution_without_leaving_empty_point_owners(wind):
  from exhaust_plume.products.full_regions import exhaust_radii
  from exhaust_plume.products.plume_concentration import concentration_regions
  from exhaust_plume.products.plume_inventory import spatial_inventory

  cuts = (.5, .1, .075, .05, .01)
  base = _case(profile={'nodes': 32}, wind_mps=wind).with_concentration_edges(cuts)
  flow = solve_full_plume(base)
  s, p = flow.sections, flow.profile
  assert flow.audit.maximum_error < 1.e-8
  assert np.isfinite(exhaust_radii(flow, (.9, .99, np.nextafter(1., 0.)))).all()
  regions = concentration_regions(flow, cuts)
  inventory = spatial_inventory(flow, regions)
  widths = np.diff(p.outer_radius_m, axis=1, prepend=s.core_radius_m[:, None])
  assert np.all(inventory.layer_volume_m3[widths == 0.] == 0.)
  assert np.all(inventory.layer_volume_m3[widths > 0.] > 0.)
  expected = np.count_nonzero(widths) + np.count_nonzero(s.core_radius_m)*base.march.rings
  assert full_record(flow, regions=regions, inventory=inventory)['region_count'] == expected
  for r in regions:
    # The moving boundary uses the same slot on both sides of the
    # midplane. It closes at the last station where the peak equals it.
    mid = .5*(r.radius_m[:-1]+r.radius_m[1:])
    np.testing.assert_allclose(r.upstream_mid_radius_m, mid, atol=1.e-12)
    np.testing.assert_allclose(r.downstream_mid_radius_m, mid, atol=1.e-12)
    tip = np.searchsorted(s.arc_m, r.last_arc_m)
    assert r.radius_m[tip] == 0. and s.arc_m[tip] == r.last_arc_m
    if s.core_radius_m[tip-1] == 0.:
      assert s.layer_exhaust_fraction[tip] == pytest.approx(.505*r.mass_fraction)
    ####
    for offset in (.25, .5, .75):
      arc = (1.-offset)*s.arc_m[tip-1]+offset*s.arc_m[tip]
      radius = r.radius_at(arc)
      assert radius > 0.
      inside = sample_sr(flow, arc, radius*.999)
      outside = sample_sr(flow, arc, radius*1.001)
      assert inside.exhaust_mass_fraction >= r.mass_fraction > outside.exhaust_mass_fraction
    ####
  ####
  for k in np.flatnonzero((s.core_radius_m == 0.) & (widths[:, 0] == 0.))[::8]:
    assert sample_sr(flow, s.arc_m[k], 0.).ring == np.argmax(widths[k] > 0.)
    for radius in np.unique(p.outer_radius_m[k]):
      owner = sample_sr(flow, s.arc_m[k], radius)
      assert owner.outer_radius_m > owner.inner_radius_m
      assert widths[owner.station, owner.ring] > 0.
    ####
    assert sample_xyz(flow, *s.center_m[k]).zone_id == sample_sr(flow, s.arc_m[k], 0.).zone_id
  ####
  refined = solve_full_plume(base.with_mixing_resolution(128, 1281))
  for a, b in zip(regions, concentration_regions(refined, cuts), strict=True):
    assert a.maximum_diameter_m == pytest.approx(b.maximum_diameter_m, rel=.002)
    assert a.last_arc_m == pytest.approx(b.last_arc_m, rel=1.e-8)
    assert a.volume_m3 == pytest.approx(b.volume_m3, rel=.006)
  ####
####


def test_aligned_exhaust_cli_retains_panel_geometry_in_json_arrays_view_and_cutaway(tmp_path):
  config, out = tmp_path/'input.json', tmp_path/'output'
  case = _case(profile={'nodes': 32})
  config.write_text(case.model_dump_json(), encoding='utf-8')
  args = ['--config', str(config), '--align-exhaust', '--minimum-exhaust', '.075', '--output-dir', str(out)]
  with pytest.raises(SystemExit):
    visual_cli.main(['--train', *args])
  ####
  assert visual_cli.main(['--full', *args, '--mixing-resolution', '64', '641', '--split-regions']) == 0
  data = json.loads((out/'visual_full.json').read_bytes())
  assert data['config']['profile']['concentration_edges'] == [.5, .1, .075, .05, .01]
  assert data['config']['profile']['nodes'] == 64
  flow = solve_full_plume(FullPlumeCase.model_validate_json(json.dumps(data['config']), strict=True))
  from exhaust_plume.products.plume_concentration import concentration_regions
  preview = full_preview(flow, regions=concentration_regions(
    flow, tuple(r['mass_fraction'] for r in data['concentration_regions'])))
  packed = np.frombuffer(b64decode(preview['layer']), '<f4').reshape(-1, 64, 4)
  np.testing.assert_allclose(packed[-1, :, 0], flow.profile.outer_radius_m[-1]/flow.core.source.diameter_m, rtol=1.e-6)
  assert preview['layer'] in (out/'visual_full.html').read_text(encoding='utf-8')
  with np.load(out/'visual_full.npz') as archive:
    np.testing.assert_allclose(archive['mixed_exhaust_fraction'], flow.profile.exhaust_fraction)
    np.testing.assert_allclose(archive['mixed_outer_radius_m'], flow.profile.outer_radius_m)
  ####
  for name in ('visual_full.glb', 'visual_full_cutaway.glb'):
    extra, *_ = _unpack_mesh((out/name).read_bytes())
    assert extra['minimum_exhaust_fraction'] == .075
    assert extra['displayed_length_m'] == pytest.approx(data['concentration_regions'][-1]['last_arc_m'])
  ####
####


def test_cli_pressure_rule_changes_the_last_cell_without_relaxing_the_guards(tmp_path, capsys):
  config, out = tmp_path/'in.json', tmp_path/'out'
  base = _case(profile={'nodes': 16})
  config.write_text(base.model_dump_json(), encoding='utf-8')
  args = ['--config', str(config), '--output-dir', str(out), '--no-preview', '--ring-segments', '8']
  for arg in ('--pressure-tolerance', '--persistence-cells'):
    with pytest.raises(SystemExit):
      visual_cli.main(['--washed', *args, arg, '1'])
    ####
  ####
  for bad in ('--pressure-tolerance 0', '--pressure-tolerance 1', '--pressure-tolerance nan',
              '--persistence-cells 0', '--persistence-cells 1.5'):
    with pytest.raises(SystemExit):
      visual_cli.main(['--full', *args, *bad.split()])
    ####
  ####
  assert not out.exists()
  capsys.readouterr()
  assert visual_cli.main(['--full', *args, '--pressure-tolerance', '.005', '--persistence-cells', '3', '--summary']) == 0
  assert 'every ring within 0.5% of ambient for 3 consecutive complete cycles' in capsys.readouterr().out
  payload = json.loads((out/'visual_full.json').read_bytes())
  new = base.with_pressure_decay(pressure_tolerance=.005, persistence_cells=3)
  assert payload['config'] == new.model_dump(mode='json')
  assert new.march == base.march.model_copy(update={'pressure_tolerance': .005, 'persistence_cells': 3})
  assert payload['wave_count'] > len(solve_full_plume(base).core.cells)
  assert new.with_pressure_decay(pressure_tolerance=.005) is new
  assert new.with_pressure_decay(persistence_cells=2).march.pressure_tolerance == .005
  assert config.read_text(encoding='utf-8') == base.model_dump_json()
####


@pytest.mark.parametrize('extended', [False, True])
def test_cli_fine_checks_add_high_resolution_trials_and_respect_the_full_mode(tmp_path, extended):
  config, out = tmp_path/'in.json', tmp_path/'out'
  base = _case(profile={'nodes': 32})
  config.write_text(base.model_dump_json(), encoding='utf-8')
  flag = '--extended-pressure-checks' if extended else '--fine-pressure-checks'
  args = ['--config', str(config), '--output-dir', str(out), flag]
  # A subsonic discharge needs no external march even when extra checks are enabled.
  assert visual_cli.main(['--full', *args, '--ambient-pressure', '1000000', '--crosswind', '0', '0', '--no-preview']) == 0
  payload = json.loads((out/'visual_full.json').read_bytes())
  case = FullPlumeCase.model_validate_json(json.dumps(payload['config']), strict=True)
  assert case.verification_rings == base.with_pressure_checks(fine=True, extended=extended).verification_rings
  assert not payload['radial_checks']
  with pytest.raises(SystemExit):
    visual_cli.main(['--train', *args])
  ####
####


def test_cli_combines_custom_contour_atmosphere_and_concentration_and_rejects_an_inconsistent_throat(tmp_path):
  config, out = tmp_path/'input.json', tmp_path/'output'
  base = _case(profile={'nodes': 32})
  config.write_text(base.model_dump_json(), encoding='utf-8')
  args = ['--config', str(config), '--output-dir', str(out), '--nozzle-family', 'bell', '--lip-angle', '6.5',
          '--area-ratio', '6.5', '--throat-area', '.002', '--ambient-pressure', '1000000', '--crosswind', '-3', '4']
  assert visual_cli.main(['--full', *args, '--align-exhaust', '--minimum-exhaust', '.075', '--split-regions',
                          '--pressure-checks']) == 0
  input_path = out/'visual_full.json'
  record = input_path.read_bytes()
  case = FullPlumeCase.model_validate_json(json.dumps(json.loads(record)['config']), strict=True)
  assert case.geometry.area_ratio == pytest.approx(6.5) and case.geometry.throat.area_m2 == .002
  assert case.family == 'bell' and case.lip_slope == pytest.approx(np.tan(np.deg2rad(6.5)))
  assert case.profile.concentration_edges == (.5, .1, .075, .05, .01)
  assert case.verification_rings == base.with_pressure_checks().verification_rings
  assert case.wind_mps == (0., -3., 4.) and case.ambient_pressure_Pa == 1.e6
  assert solve_full_plume(case).end_m == pytest.approx(json.loads(record)['plume_end_m'])
  with pytest.raises(SystemExit):
    visual_cli.main(['--full', *args, '--exit-diameter', '1.'])
  ####
  with pytest.raises(SystemExit):
    visual_cli.main(['--train', *args])
  ####
  with pytest.raises(SystemExit):
    visual_cli.main(['--train', '--config', str(config), '--output-dir', str(out), '--pressure-checks'])
  ####
  assert input_path.read_bytes() == record
####
