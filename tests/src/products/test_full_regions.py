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
from exhaust_plume.products._visual_full import export_full, full_preview, full_record, render_full_html
from exhaust_plume.products.full_regions import (
  FullPlumeCase, axis_and_rim, dimensions, disturbance_limits, radial_edges, sample_sr, sample_xyz,
  section_frame, solve_full_plume, state_ranges,
)

FIXTURE = Path(__file__).resolve().parents[3] / 'fixtures/products/visual_full_v1.json'


def _case(**changes):
  raw = json.loads(FIXTURE.read_bytes())
  raw['march']['rings'] = 16
  raw['verification_rings'] = []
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
  ids = display_indices(washed, per_cell=28, tail=72)
  p = np.frombuffer(b64decode(preview['geometry']), '<f4').reshape(-1, 11)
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
