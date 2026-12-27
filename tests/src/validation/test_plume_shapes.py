"""The 3D inspector covers every supported row of the size guide exactly once."""

from __future__ import annotations

from collections import Counter
import csv
from hashlib import sha256
import json
import shutil
import subprocess

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import SweepOverlapError
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts import coverage_gas as gas
from scripts import coverage_sections as sections
from scripts import coverage_shapes as shapes
from scripts.coverage_density import DENSITY, RATIOS
from scripts.coverage_matrix import COVERAGE
from scripts.coverage_resolution import LEVELS
from scripts.coverage_sections import SURFACES, decode_sections


def _rows(name):
  with (COVERAGE/f'shapes_{name}_v1.csv').open(encoding='utf-8') as stream:
    yield from csv.DictReader(stream)
  ####
####


def test_mesh_ledger_is_bound_to_the_inspected_geometry_and_inventory():
  report = json.loads((COVERAGE/'mesh_checks_v1.json').read_text(encoding='utf-8'))
  assert set(report) == {'gas', 'shapes', 'turn_shapes', 'sonic_shapes'}
  for name, stats in report.items():
    with (COVERAGE/(name+'.html')).open('rb') as stream:
      first = next(line for line in stream if b'id="gas-data">' in line).split(b'id="gas-data">')[1]
      meta = json.loads(first.split(b',"records":')[0]+b'}')['meta']
      checksum = sha256(first)
      count = 0
      for line in stream:
        if line.startswith(b']}'):
          checksum.update(b']}')
          break
        ####
        checksum.update(line)
        count += 1
      ####
    ####
    assert checksum.hexdigest() == stats['data_sha256']
    assert stats['settings'] == count == stats['mixed']+stats['launches']+stats['withheld']
    assert stats['cells'] == meta['cycles'] and stats['density_windows'] == meta['windows']
    assert stats['meshes'] == sum(q['count'] for q in stats['volume_errors'].values()) > 0
    if name in ('gas', 'shapes'):
      review = meta['review']['changes']
      refreshed = stats['refined']
      assert len(review) == refreshed['checked'] == refreshed['retained_trains']+refreshed['bulk']
      assert refreshed['bulk'] == sum(bool(v[2]) for v in review.values())
      assert refreshed['cells']-refreshed['shared_cell_faces'] == refreshed['retained_trains']
      assert refreshed['meshes'] == stats['meshes']-2*(stats['shared_cell_faces']-refreshed['shared_cell_faces'])
      if refreshed['bulk']:
        redo = refreshed['replacements']
        assert redo['mixed'] == redo['settings'] == refreshed['bulk']
        assert redo['meshes'] == 21*redo['settings'] and redo['cells'] == 0
        assert max(redo[k] for k in ('max_core_layer_gap', 'max_band_gap', 'max_mirror_gap')) <= 1.e-8
      ####
    ####
    assert stats['triangles'] > stats['meshes']
    assert stats['volume_errors']['band']['count'] == 10*stats['mixed']
    assert max(stats[k] for k in ('max_core_layer_gap', 'max_band_gap', 'max_mirror_gap')) <= 1.e-8
  ####
####


def test_mesh_audit_distinguishes_a_closed_surface_from_a_pinched_vertex_or_open_face():
  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required for mesh topology checks')
  ####
  program = """
const {closed}=require('./scripts/check_plume_meshes.cjs');
const assert=require('node:assert/strict');
const p=[0,0,0,1,0,0,0,1,0,0,0,1];
const tri=[0,2,1,0,1,3,1,2,3,2,0,3];
function shape(p,indices) {
 const spans=[{volume:1/6,begin:0,limit:p.length,first:0,stop:indices.length,bore:false}];
 return {p,indices,spans,components:1};
}
closed(shape(p,tri),true);
assert.throws(()=>closed(shape(p,tri.slice(3)),false),/Unclosed/);
assert.throws(()=>closed(shape(p,[...tri,0,2,1]),false),/Repeated/);
// Two closed tetrahedra with just one shared vertex have paired edges
// but two disconnected triangle fans at the common vertex.
const pinched=shape([...p,...p.slice(3).map(x=>-x)],[...tri,...tri.map(i=>i?i+3:0)]);
assert.throws(()=>closed(pinched,false),/Disconnected/);
"""
  subprocess.run([node, '-e', program], cwd=COVERAGE.parents[1], check=True)
####


def test_preview_refines_a_real_turn_and_refuses_an_uncertified_native_sweep(monkeypatch):
  with (COVERAGE/'sizes.html').open(encoding='utf-8') as stream:
    record = next(line for line in stream if line.startswith('{"case_id":"npr-round25-3-w24"'))
  ####
  row = json.loads(record.rstrip().removesuffix(','))
  check = sections._sweep_check
  attempts = []

  def monitor(s):
    attempts.append(s)
    return check(s)
  ####

  monkeypatch.setattr(sections, '_sweep_check', monitor)
  result, = shapes.evaluate([row])
  assert result['route'] == 'subsonic'
  with pytest.raises(SweepOverlapError):
    check(attempts[0])
  ####
  first, last = attempts[0], attempts[-1]
  assert len(last.arc_m) > len(first.arc_m) and set(first.arc_m).issubset(last.arc_m)
  check(last)
  decoded = decode_sections(result['sections'])
  np.testing.assert_array_equal(decoded[:, :2], last.center_m[:, :2])
  np.testing.assert_array_equal(decoded[:, -1], last.radius_m)
  assert result['plot_error_width'] < sections.TOLERANCE
  assert np.all(np.diff(decoded[:, 3:], axis=1) >= 0.)

  def refuse(s):
    raise SweepOverlapError('Uncertified section data')
  ####

  monkeypatch.setattr(sections, '_sweep_check', refuse)
  with pytest.raises(SweepOverlapError, match='Uncertified'):
    shapes.evaluate([row])
  ####
####


def test_every_guide_setting_has_a_unique_destination_and_every_wind_series_has_a_baseline():
  rows = shapes.cases()
  groups = list(shapes.jobs(rows))
  assert len(groups) == 391 and len(rows) == 1983
  assert Counter(map(len, groups)) == {1: 28, 2: 242, 4: 100, 51: 21}
  assert Counter(r['status'] for r in rows) == {'window': 114, 'modeled': 1192, 'rejected': 677}
  assert len([r for r in rows if r['route'] == 'train']) == 212
  all_ids = {r['case_id'] for r in rows}
  with (COVERAGE/'gas_cases_v1.csv').open(encoding='utf-8') as stream:
    for row in csv.DictReader(stream):
      key = row['existing_case_id'] or row['case_id']
      assert key not in all_ids
      all_ids.add(key)
    ####
  ####
  assert len(all_ids) == 9732
  guide = (COVERAGE/'sizes.html').read_text(encoding='utf-8')
  data = json.loads(guide.split('id="sizes-data">', 1)[1].split('</script>', 1)[0])
  assert {c['case_id'] for c in data['cases']} == all_ids
  assert 'id="open3d"' in guide and 'id="openBands"' in guide and 'shapes.html#' in guide
  for group in groups:
    assert group[0]['crosswind_mps'] == 0.
    assert len({r['source_id'] for r in group}) == 1
    if len(group) == 51:
      assert [r['crosswind_mps'] for r in group] == list(range(51))
    ####
  ####
  with pytest.raises(ValueError, match='wind series'):
    list(shapes.jobs([rows[0], rows[0]]))
  ####
####


def test_case_by_case_regional_properties_and_cross_section_ownership_match_guide_inputs():
  by_id = {row['case_id']: row for row in shapes.cases()}
  launches = iter(_rows('density'))
  cases = iter(_rows('cases'))
  with (COVERAGE/'shapes.html').open(encoding='utf-8') as stream:
    header = next(line for line in stream if 'id="gas-data">' in line)
    meta = json.loads(header.split('id="gas-data">')[1].split(',"records":[')[0]+'}')['meta']
    assert meta['supplementary'] and tuple(meta['surfaces']) == SURFACES
    assert len(meta['bases']) == len(by_id)
    for line in stream:
      if not line.startswith('{'):
        break
      ####
      entry = json.loads(line.rstrip().removesuffix(','))
      case = next(cases)
      row = by_id.pop(entry['existing'])
      info = dict(zip(meta['layout'], entry['values'], strict=True))
      assert info['case_id'] == case['case_id'] == entry['anchor'] == row['input']['case_id']
      assert case['guide_case_id'] == row['case_id'] and entry['condition'] == row['source_id']
      raw = gas._restore(meta['bases'][entry['anchor']], info)
      assert raw == row['input']
      cfg = FullPlumeCase.model_validate_json(json.dumps(raw), strict=True)
      assert canonical_digest(cfg) == info['source_digest_sha256'] == case['source_digest_sha256'] == row['input_digest_sha256']
      assert all(v == row[k] for k, v in info.items() if k not in ('case_id', 'source_digest_sha256'))
      assert len(entry['cells']) == (row['complete_cells'] or 0)
      if row['route'] == 'rejected':
        assert entry['sections'] is None
        assert not any(entry[k] for k in ('readings', 'portions', 'cells', 'trials', 'recovery', 'windows'))
        assert not case['plume_end_m'] and not case['shock_end_m']
        continue
      ####
      assert max(float(case[k]) for k in ('maximum_flux_error_bound', 'local_pressure_error_bound',
                                          'local_enthalpy_error_bound', 'local_mach_error_bound')) <= 1.e-7
      samples = decode_sections(entry['sections'])
      assert np.all(np.diff(samples[:, :2], axis=0) >= 0.)
      assert np.all(np.diff(samples[:, 3:], axis=1) >= 0.)
      readings = entry['readings']
      for tag, (_, path, _, _, _) in readings.items():
        slot, first, last = path
        assert 0 == first < last < len(samples) and SURFACES[slot] == tag
        if tag != 'all':
          assert np.all(samples[last:, 3+slot] == 0.)
        ####
      ####
      if row['status'] == 'window':
        assert set(readings) == {'all'} and not entry['recovery']
        assert readings['all'][0][:2] == [row['window_path_m'], row['window_width_m']]
        if cfg.wind_speed:
          assert not entry['windows'] and cfg.ambient_pressure_Pa > 0.
          continue
        ####
        for (values, trace, digest), fraction in zip(entry['windows'], RATIOS, strict=True):
          r = next(launches)
          assert r['guide_case_id'] == row['case_id'] and r['source_digest_sha256'] == digest
          assert canonical_digest(cfg.with_density_window(fraction)) == digest
          assert all(str(v) == r[k] for k, v in zip(DENSITY, values, strict=True))
          assert bool(r['distance_to_density_m']) == (r['stop'] == 'density-window')
          assert decode_sections(trace)[-1, 0] == pytest.approx(float(r['retained_length_m']))
        ####
        continue
      ####
      assert not entry['windows'] and entry['recovery'] and set(entry['portions']) == {'layer', '0.0', '0.01', '0.05', '0.1', '0.5'}
      for f, vector in zip(LEVELS, row['regions'], strict=True):
        assert readings[str(f) if f else 'all'][0] == vector
      ####
    ####
  ####
  assert not by_id and next(launches, None) is None and next(cases, None) is None
####


def test_weak_turns_and_a_free_launch_replay_without_guessing_the_missing_shape():
  rows = shapes.cases()
  series = next(group for group in shapes.jobs(rows) if len(group) == 51)
  withheld = next(r for r in series if r['route'] == 'rejected')
  good = next(r for r in series if r['crosswind_mps'] and r['status'] == 'modeled')
  settings = [series[0], good, withheld]
  still, swept, missing = shapes.evaluate(settings)
  assert still['parts'] and swept['parts'] and still['sections'] != swept['sections']
  assert not missing['parts'] and 'sections' not in missing
  with pytest.raises(ValueError, match='Wrong shape'):
    shapes._compare(good, still)
  ####
  broken = [v.copy() for v in good['regions']]
  broken[2][0] += .1
  with pytest.raises(ValueError, match='Changed dimensions'):
    shapes._compare(dict(good, regions=broken), swept)
  ####
  vacuum = next(r for r in rows if r['suite'] == 'vacuum')
  one, = shapes.evaluate([vacuum])
  assert one['parts'] and one['stop'] in ('density-window', 'jet-knudsen-limit')
  assert not one['cycles'] and not one['recovery']
####
