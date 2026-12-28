"""Closed solids, shared contacts and gas identities in the split plume export."""

from __future__ import annotations

import json
from base64 import b64decode
from math import pi
from struct import unpack_from

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.counterflow import with_counterflow
from exhaust_plume.models.plume.full_source import FullPlumeCase, design_exit
from exhaust_plume.products._gas_components import boundaries
from exhaust_plume.products._gas_mesh import selection_glb
from exhaust_plume.products._plume_parts import parts_glb
from exhaust_plume.products._visual_full import export_full
from exhaust_plume.products.full_regions import solve_full_plume
from exhaust_plume.products.plume_inventory import spatial_inventory
from exhaust_plume.products.plume_thresholds import GasLimit, select_gas
from exhaust_plume.products.visual_cli import main
from scripts.coverage_full import FIXTURE


def _case():
  case = FullPlumeCase.model_validate_json(FIXTURE.read_bytes())
  return case.model_copy(update={'march': case.march.model_copy(update={'rings': 16}), 'verification_rings': ()})
####


def _decode(blob):
  assert unpack_from('<4sII', blob) == (b'glTF', 2, len(blob))
  size, chunk = unpack_from('<I4s', blob, 12)
  assert chunk == b'JSON'
  doc = json.loads(blob[20:20+size])
  assert unpack_from('<I4s', blob, 20+size) == (doc['buffers'][0]['byteLength'], b'BIN\x00')
  scene = doc['scenes'][doc['scene']]
  assert scene['nodes'] == list(range(len(doc['nodes'])))
  parts = {}
  for node in doc['nodes']:
    mesh = doc['meshes'][node['mesh']]
    assert mesh['name'] == node['name'] and mesh['name'] not in parts
    info = mesh['extras']
    assert all(info[key] == v for key, v in node['extras'].items())
    primitive, = mesh['primitives']
    a = primitive['attributes']
    arrays = []
    for k, dtype in ((a['POSITION'], '<f4'), (a['COLOR_0'], '<f4'), (primitive['indices'], '<u4')):
      accessor = doc['accessors'][k]
      view = doc['bufferViews'][accessor['bufferView']]
      raw = np.frombuffer(blob, dtype, count=view['byteLength']//4, offset=28+size+view['byteOffset'])
      assert np.isfinite(raw).all()
      arrays.append(raw.reshape(-1, 3))
    ####
    pos, colors, indices = arrays
    assert pos.shape == colors.shape and colors.min() >= 0. and colors.max() <= 1.
    tol = 2.e-7*max(info['maximum_diameter_m'], info['end_m'])
    assert np.all(pos >= np.asarray(info['bounds_min_m'])-tol) and np.all(pos <= np.asarray(info['bounds_max_m'])+tol)
    assert np.array_equal(np.unique(indices), np.arange(len(pos)))
    parts[node['name']] = info, pos.astype(float), indices
  ####
  return scene['extras'], parts
####


def _closed(piece, segments, cut):
  """Check actual positions and every oriented edge in the binary payload."""
  info, pos, tri = piece
  edges = np.vstack([tri[:, [k, (k+1) % 3]] for k in range(3)]).astype(np.int64)
  forward = edges[:, 0]*len(pos)+edges[:, 1]
  back = edges[:, 1]*len(pos)+edges[:, 0]
  assert len(np.unique(forward)) == len(forward)
  np.testing.assert_array_equal(np.sort(forward), np.sort(back))
  a, b, c = (pos-pos[0])[tri].transpose(1, 0, 2)
  normal = np.cross(b-a, c-a)
  assert np.all(np.linalg.norm(normal, axis=1) > 0.)
  measured = np.sum(a*normal)/6
  assert measured > 0 and measured == pytest.approx(info['mesh_volume_m3'], rel=1.e-10)
  delta = pi/(segments//2) if cut else 2*pi/segments
  expected = info['volume_m3']*(.5 if cut else 1.)*np.sin(delta)/delta
  assert measured == pytest.approx(expected, rel=.01)
####


def _contact(piece, other):
  """Shared surfaces must match byte for byte with opposing windings."""
  _, p, faces = piece
  _, q, triangles = other
  lookup = {tuple(x): i for i, x in enumerate(p)}
  paired = {i: lookup[tuple(x)] for i, x in enumerate(q) if tuple(x) in lookup}
  assert len(paired) >= 8

  def orientations(f):
    return {tuple(np.roll(t, -int(np.argmin(t)))) for t in f}
  ####

  common = faces[np.isin(faces, list(paired.values())).all(axis=1)]
  inverse = triangles[np.isin(triangles, list(paired)).all(axis=1)]
  assert len(common) == len(inverse) > 0
  flipped = [[paired[i] for i in t[::-1]] for t in inverse]
  assert orientations(common) == orientations(flipped)
####


@pytest.mark.parametrize('cut', (True, False))
@pytest.mark.parametrize('wind', ((0., 0.), (-30., 40.)))
def test_named_cells_join_without_holes_or_intruding_into_the_mixing_layer(cut, wind):
  flow = solve_full_plume(_case().with_conditions(crosswind_mps=wind))
  inv = spatial_inventory(flow)
  segments = 16
  scene, parts = _decode(parts_glb(flow, channel='pressure', cutaway=cut, segments=segments, inventory=inv))
  assert scene['source_digest_sha256'] == canonical_digest(flow.case)
  assert scene['channel'] == 'pressure_Pa' and scene['cutaway'] == cut
  assert scene['inventory_scope'] == 'full-circumference' and not scene['production_claim_allowed']
  assert len(parts) == flow.completed_cells+1 == scene['region_count']
  assert len(parts) > 3
  for key in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
    assert sum(p[0][key] for p in parts.values()) == pytest.approx(inv.regions[0][key], rel=1.e-9)
  ####
  layer = parts.pop('Mixing layer')
  assert scene['core']['volume_m3'] == pytest.approx(sum(p[0]['volume_m3'] for p in parts.values()))
  _closed(layer, segments, cut)
  prev = None
  for number, (name, mesh) in enumerate(parts.items(), 1):
    assert name == f'Core cell {number:02d}'
    info = mesh[0]
    assert info['cell'] == number and info['fields']['exhaust_fraction'] == [1., 1., 1.]
    assert info['gas_mass_kg'] == info['exhaust_mass_kg']
    _closed(mesh, segments, cut)
    _contact(mesh, layer)
    if prev:
      assert info['start_m'] == prev[0]['end_m']
      _contact(mesh, prev)
    ####
    prev = mesh
  ####
####


@pytest.mark.parametrize('kind', ['bulk', 'free', 'matched', 'partial', 'plain'])
def test_only_occupied_parts_are_written_including_an_unfinished_interval(kind):
  c = _case()
  if kind == 'bulk':
    c = c.with_conditions(ambient_pressure_Pa=101325.)
  elif kind == 'free':
    c = c.with_conditions(ambient_pressure_Pa=0., crosswind_mps=(0., 0.)).with_density_window(.5).with_angular_expansion()
  elif kind == 'matched':
    c = c.with_conditions(ambient_pressure_Pa=design_exit(c).static_pressure_Pa)
  elif kind == 'partial':
    c = c.model_copy(update={'extent': c.extent.model_copy(update={'max_arc_length_m': 2.11})})
  elif kind == 'plain':
    c = c.model_copy(update={'profile': None})
  ####
  f = solve_full_plume(c)
  for cut in (True, False):
    scene, parts = _decode(parts_glb(f, channel='exhaust', segments=13, cutaway=cut))
    if kind == 'partial':
      assert scene['stop'] == 'spatial-domain-limit'
      assert 'Unfinished core interval' in parts and f.completed_cells
      assert parts['Unfinished core interval'][0]['end_m'] == pytest.approx(f.sections.arc_m[-1])
    elif kind != 'plain':
      expected = {'bulk': ['Unmixed core', 'Mixing layer'], 'free': ['Unmixed core'], 'matched': ['Mixing layer']}
      assert list(parts) == expected[kind]
    ####
    for mesh in parts.values():
      _closed(mesh, 13, cut)
    ####
  ####
####


def test_cli_optional_solids_use_full_domain_and_preserve_cumulative_selection(tmp_path):
  config = tmp_path/'case.json'
  config.write_text(_case().model_dump_json(), encoding='utf-8')
  dest = tmp_path/'view'
  args = ['--config', str(config), '--split-regions', '--output-dir', str(dest)]
  with pytest.raises(SystemExit):
    main(['--train', *args])
  ####
  assert main(['--full', *args, '--channel', 'density', '--minimum-exhaust', '.1',
               '--mixing-resolution', '64', '641', '--no-preview']) == 0
  report = json.loads((dest/'visual_full.json').read_bytes())
  assert report['mesh_minimum_exhaust'] == .1
  assert report['split_regions']['preview'] is None and not list(dest.glob('*.html'))
  assert report['config']['profile']['nodes'] == 64 and report['config']['tail_stations'] == 641
  assert report['split_regions']['files'] == ['visual_full_parts.glb', 'visual_full_parts_cutaway.glb']
  for name in report['split_regions']['files']:
    scene, parts = _decode((dest/name).read_bytes())
    assert scene['retained'] == report['inventory'][0] and scene['channel'] == 'density_kgpm3'
    assert len(parts) == report['wave_count']+1
  ####
  reserved = tmp_path/'old'
  reserved.mkdir()
  (reserved/'visual_full_parts.glb').write_bytes(b'keep existing')
  with pytest.raises(FileExistsError):
    export_full(config, reserved, preview=False)
  ####
  assert (reserved/'visual_full_parts.glb').read_bytes() == b'keep existing'
####


def test_zero_length_split_fails_without_writing_partial_files(tmp_path):
  c = _case()
  c = c.model_copy(update={'extent': c.extent.model_copy(update={'max_arc_length_m': 1.e-13})})
  cfg = tmp_path/'input.json'
  cfg.write_text(c.model_dump_json(), encoding='utf-8')
  out = tmp_path/'view'
  with pytest.raises(ValueError, match='two retained sections'):
    export_full(cfg, out, preview=True, split_regions=True)
  ####
  assert not out.exists() or not list(out.iterdir())
####


def test_split_preview_embeds_byte_identical_geometry_and_links_from_profiles(tmp_path):
  config = tmp_path/'source.json'
  config.write_text(_case().model_dump_json(), encoding='utf-8')
  dest = tmp_path/'assembly'
  paths = export_full(config, dest, preview=True, split_regions=True, segments=14)
  report = json.loads((dest/'visual_full.json').read_bytes())
  page = dest/report['split_regions']['preview']
  assert page in paths
  html = page.read_text(encoding='utf-8')
  payload = json.loads(html.split('const encoded=', 1)[1].split(';', 1)[0])
  assert len(payload) == 2
  for item, name in zip(payload, report['split_regions']['files'], strict=True):
    assert b64decode(item, validate=True) == (dest/name).read_bytes()
  ####
  assert 'visual_full_parts.html' in (dest/'visual_full.html').read_text(encoding='utf-8')
  assert 'href="visual_full.html"' in html and 'src="http' not in html
  assert 'function software()' in html and 'function hardware(gl)' in html
####


def test_gas_contacts_require_positive_area_and_cancel_only_the_shared_surface():
  # First disk, followed by two disjoint bands. The second band just
  # touches the disk at r=2. Its entire front cap must remain visible.
  rows = [
    [0, 0, 0, 3, 0., 0., 2., 2.],
    [1, 0, 1, 2, 1., 1., 1.5, 1.5],
    [1, 1, 0, 1, 2., 2., 3., 3.],
    [2, 0, 1, 2, 1., 1., 1.5, 1.5],
    [2, 1, 0, 1, 1.5, 1.5, 2., 2.],
    [4, 1, 0, 1, 1., 1., 3., 3.],
  ]
  labels, edges = boundaries(rows)
  assert labels == [1, 1, 2, 1, 1, 3]
  assert {(a, b) for _, h, a, k, b in edges if h == k == 1} == {(1., 0.), (2., 1.5), (2., 3.)}
  assert not any(a == b == 1.5 and {h, k} == {2, 3} for _, h, a, k, b in edges)
  with pytest.raises(ValueError, match='Overlapping radial bands'):
    boundaries([rows[1], [1, 1, 0, 1, 1.4, 1.4, 2., 2.]])
  ####
####


@pytest.mark.parametrize('wind', ((0., 0.), (-30., 40.)))
def test_local_solids_preserve_per_pocket_state_integrals_and_watertight_edges(wind):
  flow = solve_full_plume(_case().with_conditions(crosswind_mps=wind))
  inventory = spatial_inventory(flow)
  for channel, limit in (
      ('mach', GasLimit('mach', 'gt', 1.)),
      ('temperature', GasLimit('temperature_excess_K', 'ge', 50.)),
      ('pressure', GasLimit('pressure_departure', 'gt', .01)),
      ('exhaust', GasLimit('density_kgpm3', 'gt', 0.))):
    sel = select_gas(flow, [limit], inventory=inventory)
    parts, total = sel['components'], sel['summary']
    assert len(parts) >= len(total['intervals_m']) >= 1
    if channel == 'pressure':
      assert len(parts) > 1
    elif channel == 'exhaust':
      assert len(parts) == 1 and parts[0]['phases'] == ['core', 'layer']
    ####
    assert set(sel['geometry']['component_by_annulus']) == set(range(1, len(parts)+1))
    scene, solids = _decode(selection_glb(flow, sel, channel=channel, segments=24))
    assert len(solids) == scene['region_count'] == len(parts)
    assert scene['conditions'] == sel['conditions'] and scene['production_claim_allowed'] is False
    for index, part in enumerate(parts, 1):
      item = solids[f'Gas pocket {index:02d}']
      _closed(item, 24, False)
      assert len(part['intervals_m']) == 1
      assert item[0]['component'] == index and item[0]['volume_m3'] == part['volume_m3']
      assert item[0]['reaches_retained_edge'] is (part['end_m'] == sel['retained_to_m'])
      assert item[0]['gas'] == part['gas']
    ####
    for name in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
      assert sum(p[name] for p in parts) == pytest.approx(total[name], rel=1.e-9)
    ####
    for k, (low, mean, high) in total['fields'].items():
      assert min(p['fields'][k][0] for p in parts) == low
      assert max(p['fields'][k][2] for p in parts) == high
      assert sum(p['volume_m3']*p['fields'][k][1] for p in parts) == pytest.approx(mean*total['volume_m3'], rel=1.e-9)
    ####
    for name in ('total_enthalpy_J', 'internal_plus_kinetic_energy_J'):
      assert sum(p['gas'][name] for p in parts) == pytest.approx(total['gas'][name], rel=1.e-9)
    ####
  ####
####


def test_cli_selection_mesh_uses_all_conditions_and_leaves_empty_geometry_absent(tmp_path):
  cfg = tmp_path/'input.json'
  cfg.write_text(_case().model_dump_json())
  root = tmp_path/'local'
  cmd = ['--full', '--config', str(cfg), '--selection-glb', '--output-dir']
  with pytest.raises(SystemExit):
    main(cmd+[str(root)])
  ####
  assert main(cmd+[str(root), '--where', 'pressure_ratio', 'gt', '1.08', '--where', 'mach', 'gt', '1']) == 0
  record = json.loads((root/'visual_full.json').read_bytes())
  info, solids = _decode((root/'visual_full_selection.glb').read_bytes())
  assert info['rule'] == 'all' and len(info['conditions']) == 2
  assert len(solids) == record['gas_selection']['component_count'] > 1
  assert 'visual_full_selection.glb' in record['gas_selection']['files']
  assert 'visual_full_selection.html' in record['gas_selection']['files']
  assert 'href="visual_full_selection.html"' in (root/'visual_full.html').read_text(encoding='utf-8')
  preview = (root/'visual_full_selection.html').read_text(encoding='utf-8')
  data, = json.loads(preview.split('const encoded=', 1)[1].split(';', 1)[0])
  assert b64decode(data, validate=True) == (root/'visual_full_selection.glb').read_bytes()
  empty = tmp_path/'empty'
  assert main(cmd+[str(empty), '--where', 'mach', 'gt', '100']) == 0
  assert not (empty/'visual_full_selection.glb').exists() and (empty/'visual_full.glb').is_file()
  result = json.loads((empty/'visual_full_selection.json').read_bytes())
  assert result['components'] == [] and result['geometry']['component_by_annulus'] == []
####


def test_only_the_last_pressure_pocket_reaches_the_opposing_wind_cut():
  still = solve_full_plume(_case().still_case())
  flow = with_counterflow(still, 140.).flow
  report = select_gas(flow, [GasLimit('pressure_departure', 'gt', .01)])
  scene, solids = _decode(selection_glb(flow, report, channel='pressure', segments=12))
  assert scene['plume_end_m'] is None and scene['shock_end_m'] is None
  assert scene['reaches_retained_edge'] is True and len(solids) > 1
  touched = []
  for metadata, _, _ in solids.values():
    at_cut = metadata['end_m'] == report['retained_to_m']
    assert metadata['reaches_retained_edge'] is at_cut
    if at_cut:
      touched.append(metadata['component'])
    ####
  ####
  assert len(touched) == 1
####
