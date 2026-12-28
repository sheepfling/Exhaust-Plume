"""Fixed-condition gas comparisons, regional closure and repeatable pressure histories."""

from __future__ import annotations

from collections import Counter
import csv
from itertools import groupby, product
import json
from math import isclose
from types import SimpleNamespace

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import PlumeSections
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products._visual_full import full_record, inventory_rows
from exhaust_plume.products.full_regions import solve_full_plume
from scripts import coverage_gas as g
from scripts import coverage_refined as refined
from scripts import coverage_sections as sections
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE
from scripts.coverage_resolution import LEVELS, METRICS, QUANTITIES
from scripts.coverage_sizes import COLUMNS, size_summary


def _rows(name, study='gas'):
  with (COVERAGE/f'{study}_{name}_v1.csv').open(encoding='utf-8') as stream:
    yield from csv.DictReader(stream)
  ####
####


def _job(name, gamma):
  return next(j for j in g.jobs() if j[2].case_id == name and j[3] == gamma)
####


def _payload(text):
  return json.loads(text.split('id="gas-data">', 1)[1].split('</script>', 1)[0])
####


def _rims(rows, ref):
  slot, first, last = ref
  assert 0 <= first < last < len(rows)
  x, y, angle = rows[first:last+1, :3].T
  radius = rows[first:last+1, 3+slot]
  dx, dy = -radius*np.sin(angle), radius*np.cos(angle)
  return np.column_stack((x+dx, y+dy, x-dx, y-dy))
####


def test_nozzle_and_atmosphere_stay_fixed_when_the_pressure_regime_changes():
  jobs = list(g.jobs())
  assert len(jobs) == 1323
  # The old over/matched/under cases chose a new ambient pressure for
  # each gamma. Those 3 areas × 3 ratios × 2 other gases × 2 winds differ.
  keys = set()
  for _, _, ref, gamma in jobs:
    cfg = ref.model_dump(mode='json')
    cfg['gas']['gamma'] = gamma
    for t, (v, _) in product(g.TEMPERATURES, g.WINDS if ref.ambient_pressure_Pa else g.WINDS[:1]):
      cfg.update(total_temperature_K=t, wind_mps=[0., v, 0.])
      keys.add(g._key(cfg))
    ####
  ####
  known = set(g._references())
  assert len(known-keys) == 36 and len(known & keys) == 927
  assert len(keys) == 7749
  cases = [g.gas_case(_job('T2-A2-G2-matched', gamma)[2], gamma, t)
           for gamma, t in product(g.GAMMAS, g.TEMPERATURES)]
  assert len({g._encode(g._base_input(c.model_dump(mode='json'))) for c in cases}) == 1
  assert all(c.geometry.throat.area_m2 == .01 and c.total_pressure_Pa == 2026500. for c in cases)
  ratios = [discharge(c).design.static_pressure_Pa/c.ambient_pressure_Pa for c in cases]
  assert min(ratios[:3]) > 1.
  assert ratios[3:6] == pytest.approx([1.]*3)
  assert max(ratios[6:]) < 1.
  assert len({c.gas.molar_mass_kg_per_mol for c in cases}) == 1
####


def test_small_gas_study_resolves_still_and_bent_shapes_from_the_published_input():
  results = g.evaluate(_job('T2-A2-G2-matched', 1.4))
  launch = g.evaluate(_job('T2-wide-G2-vacuum', 1.2))
  assert len(results) == 6 and len(launch) == 3
  with pytest.raises(ValueError, match='Incomplete gas study'):
    g._assemble([results])
  ####
  with pytest.raises(ValueError, match='Repeated nozzle'):
    g._assemble([results, results], complete=False)
  ####
  html = g._assemble([results, launch], complete=False)[COVERAGE/'gas.html']
  saved = list(g._entries(html))
  assert sum(bool(ref) for ref, _ in saved) == 2
  for (_, entry), original in zip(saved, results+launch, strict=True):
    assert entry['input'] == original['config']
    assert entry['input_digest_sha256'] == original['row']['source_digest_sha256']
    assert entry['route'] == ('matched' if entry['ambient_Pa'] else 'free')
    if entry['route'] == 'free':
      assert not entry['regions'] and not entry['wind_coupled'] and not entry['crosswind_mps']
      assert entry['window_path_m'] > 0. and set(original['outlines']) == {'all'}
    ####
  ####
  for _, entry in saved[2:4]:
    case = FullPlumeCase.model_validate_json(json.dumps(entry['input']), strict=True)
    flow = solve_full_plume(case)
    record = full_record(flow)
    markers = results[2+bool(case.wind_speed)]['recovery']
    for j, key in enumerate(('temperature_m', 'relative_speed_m', 'exhaust_m')):
      assert markers[j][0] == _round(record['disturbance_limits'][key])
    ####
    assert markers[-1] == _round(record['disturbance_limits']['last_supersonic_bracket_m'])
    measured = [p for p in inventory_rows(record) if p['part'] in ('retained', 'minimum')]
    for vector, part in zip(entry['regions'], measured, strict=True):
      assert vector[:len(METRICS)] == _round([part[k] for k in METRICS])
    ####
    result = results[2+bool(case.wind_speed)]
    outline = _rims(sections.decode_sections(result['sections']), result['outlines']['all'])
    center = (outline[:, :2]+outline[:, 2:])/2
    assert center[:, 1].max() == pytest.approx(measured[0]['end_drift_m'])
    assert (center[:, 1].max() > 0.) == bool(case.wind_speed)
    assert np.allclose(center[-1], flow.sections.center_m[-1, :2])
  ####
  bad = results[0]['row']
  bad['maximum_flux_error_bound'] = 1.e-2
  with pytest.raises(ValueError, match='flux evidence'):
    g._assemble([results], complete=False)
  ####
  with pytest.raises(ValueError, match='Stale gas input'):
    list(g._entries(html.replace('"ambient_temperature_K":300.0,', '"ambient_temperature_K":301.0,', 1)))
  ####
####


def test_rim_simplification_preserves_extrema_and_accounts_for_both_sides():
  arc = np.linspace(0., 1., 130)
  angle = arc*.2
  x, y = np.sin(angle)/.2, (1.-np.cos(angle))/.2
  # A disappearing core, a coincident pair, and a peak on each side of a cell face.
  radii = np.column_stack((np.clip(.07-.1*arc, 0., None), np.full((len(arc), 5), .1)))
  radii[18, 0], radii[49, 0], radii[85, -1] = .09, .035, .13
  keep, _, cells = sections._support(radii, [(0, 30), (30, 70)])
  points = sections._rims(np.column_stack((x, y)), np.column_stack((np.cos(angle), np.sin(angle))), radii)
  widths = 2*radii.max(axis=0)
  picked = sections._select(arc, points, widths, keep, cells)
  assert set(picked) >= {0, 18, 30, 49, 70, 85, len(arc)-1} and len(picked) < len(arc)
  selected = np.column_stack((x, y, angle, radii))[picked].astype('<f4')
  n, spans, text = sections._encode(selected)
  assert spans[10:16] == [0]*6
  rows = sections.decode_sections((n, spans, text))
  assert np.array_equal(rows, selected)
  for i, width in enumerate(widths):
    pair = _rims(rows, (i, 0, n-1))
    recovered = np.array([np.interp(arc, arc[picked], c) for c in pair.T]).T
    distances = np.linalg.norm((points[:, i]-recovered).reshape(-1, 2, 2), axis=2)
    assert np.max(distances)/width <= 1.1*sections.TOLERANCE
    if not i:
      for a, b, scale in cells:
        assert np.max(distances[a:b+1])/scale <= 1.1*sections.TOLERANCE
      ####
    ####
  ####
  with pytest.raises(ValueError, match='span'):
    sections.decode_sections((n, [0, n+1]+spans[2:], text))
  ####
  with pytest.raises(ValueError, match='Truncated'):
    sections.decode_sections((n, spans, ''))
  ####
  # Include jumps in both directions and the signed 24-bit escape itself.
  jumps = np.array([0, 2**23-1, 2**24-1, 2**23-1, 1, 0, 2**30], dtype='<u4').view('<f4')
  assert sections._unpack(sections._pack(jumps), len(jumps)).tobytes() == jumps.tobytes()
  malformed = selected.copy()
  malformed[0, -1] = 0.
  with pytest.raises(ValueError, match='intersecting'):
    sections.decode_sections(sections._encode(malformed))
  ####
####


def test_decoded_rim_limit_restores_an_almost_straight_interval_for_all_surfaces():
  # A 0.1 m radius rounds up in binary32. Both endpoint disks are
  # admissible in double precision, but their stored chord is just too far.
  arc = np.arange(3.)
  radius = np.array([.1, .1-.0002999999, .1])
  center = np.column_stack((arc, np.zeros((3, 2))))
  tangent = np.tile([1., 0., 0.], (3, 1))
  field = PlumeSections(arc, center, tangent, radius, radius, np.ones(3), *(np.zeros(3) for _ in range(5)),
                        np.zeros((3, 3)), np.zeros(3))
  cell = SimpleNamespace(start_station=0, end_station=2)
  flow = SimpleNamespace(sections=field, core=SimpleNamespace(cells=[cell]), end_m=2.,
                         completed_cells=1, stop='mixed-to-thresholds')
  mid = .5*(radius[1:]+radius[:-1])
  cuts = [SimpleNamespace(mass_fraction=q, radius_m=radius, downstream_mid_radius_m=mid,
                          upstream_mid_radius_m=mid) for q in sections.CONCENTRATIONS]
  coarse, _, _, initial = sections.sample_sections(flow, cuts)
  assert coarse[0] == 2 and sections.TOLERANCE < initial < 1.1*sections.TOLERANCE
  saved, outlines, cycles, error = sections.sample_sections(flow, cuts, strict_rims=True)
  assert saved[0] == 3 and error < sections.TOLERANCE
  assert all(end == 2 for _, _, end in outlines.values())
  assert cycles == [([0, 0, 2], error)]
  assert np.all(sections.decode_sections(saved)[:, 3:] == radius[:, None].astype('<f4'))
####


def test_thin_band_contact_preserves_the_first_distinct_station_when_two_radii_round_together():
  # First resolvable edge of the 1% surface for the wide 40 km inlet
  # at a 130 degree bearing. These radii differ by 78 nanometres.
  radius = np.array([3.6849788633711924, 3.687167723983675, 3.6894573530428327])
  inner = np.array([3.6849788633711924, 3.687167645939638, 3.689348248000484])
  assert radius[1] > inner[1] and np.float32(radius[1]) == np.float32(inner[1])
  arc = np.arange(3.)
  center = np.column_stack((arc, np.zeros((3, 2))))
  tangent = np.tile([1., 0., 0.], (3, 1))
  field = PlumeSections(arc, center, tangent, radius, inner, np.ones(3), *(np.zeros(3) for _ in range(5)),
                        np.zeros((3, 3)), np.zeros(3))
  flow = SimpleNamespace(sections=field, core=SimpleNamespace(cells=[]), end_m=None,
                         case=SimpleNamespace(wind_mps=(-34., 76., 0.)), completed_cells=0, stop='counterflow-speed-limit')
  mid = .5*(inner[1:]+inner[:-1])
  cuts = [SimpleNamespace(mass_fraction=q, radius_m=inner, downstream_mid_radius_m=mid,
                          upstream_mid_radius_m=mid) for q in sections.CONCENTRATIONS]
  saved, _, _, error = sections.sample_sections(flow, cuts, retain=(1,), strict_rims=True)
  assert saved[2].startswith('!') and error < sections.TOLERANCE
  data = sections.decode_sections(sections.compact_sections(saved))
  assert np.array_equal(data[:, -2:], np.column_stack((inner, radius)))
  assert sections._openings(data[:, -1], data[:, -2]) == [(0, 2)]
####


def test_compact_sections_preserve_binary32_coordinates_and_reject_bad_prefixes():
  # Exercise the boundary of each code width and the two's complement wrap.
  codes = np.array([0, 1, 2, 0xbfff, 0xc000, 0xc001, 0x3ffeff, 0x3fff00,
                    0x3fff01, 0x80000000, 0xfffffffe, 0xffffffff], dtype='<u4')
  diff = (codes >> 1) ^ -(codes & 1)
  words = diff.cumsum(dtype=np.uint32).cumsum(dtype=np.uint32).astype('<u4')
  x = words.view('<f4')
  buf = sections._compact_words(x)
  assert sections._expand_words(buf, len(x)).tobytes() == words.tobytes()
  for invalid in (buf[:-1], buf[:5], buf+b'x', b'\x00\xc0\x00', b'\xff\xff'+b'\x00'*4):
    with pytest.raises(ValueError):
      sections._expand_words(invalid, 1 if len(invalid) in (3, 6) else len(x))
    ####
  ####
  rows = np.zeros((400, 9), dtype='<f4')
  rows[:, 0] = np.linspace(.1, 5., len(rows))
  rows[:, 2] = np.linspace(-.6, .8, len(rows))
  rows[:, 3:] = np.linspace(.04, .2, len(rows))[:, None]
  original = sections._encode(rows)
  short = sections.compact_sections(original)
  assert short[2].startswith('~') and len(short[2]) < len(original[2])
  assert sections.compact_sections(short) == short
  assert np.array_equal(sections.decode_sections(short), rows)
####


def test_browser_reads_smooth_coordinates_and_large_jumps_bit_for_bit():
  from base64 import b64encode
  from pathlib import Path
  import shutil
  import subprocess

  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to exercise the section reader')
  ####
  x = np.concatenate((np.linspace(.1, .7, 1024),
                      [-.5, -0., 0., np.finfo(np.float32).tiny, -1., 1., 1.e-11, 4., 4096.])).astype('<f4')
  packed = b64encode(sections._pack(x)).decode('ascii')
  short = '~'+b64encode(sections._compact_words(x)).decode('ascii')
  template = Path(sections.__file__).with_suffix('.js').read_text(encoding='utf-8')
  program = template+"""
const [n,expected,original,short]=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const assert=require('node:assert/strict');
for(const data of [original,short]){
  const words=sectionWords(data,n);
  assert.equal(Buffer.from(words.buffer).toString('base64'),expected);
  assert.throws(()=>sectionWords(data.slice(0,-4),n));
}
assert.throws(()=>sectionWords('~AMD/',1));
"""
  args = [len(x), b64encode(x.tobytes()).decode('ascii'), packed, short]
  subprocess.run([node, '-e', program], input=json.dumps(args), text=True, check=True)
####


def test_guide_combines_each_setting_once_and_keeps_a_link_to_every_control():
  text = (COVERAGE/'sizes.html').read_text(encoding='utf-8')
  guide = json.loads(text.split('id="sizes-data">')[1].split('</script>')[0])['cases']
  original = [{k: v for k, v in r.items() if k != 'gas_case_id'} for r in guide if r['suite'] != 'gas']
  assert len(original) == 2910 and len(guide) == 9732
  merged = g.combined(original)
  assert len(merged) == len(guide)
  for current, replay in zip(guide, merged, strict=True):
    assert current == replay, current['case_id']
  ####
  controls = [r for r in guide if r['gas_case_id'] and r['suite'] != 'gas']
  assert Counter(r['gamma'] for r in controls) == {1.2: 33, 1.4: 861, 1.67: 33}
  ids = {r['gas_case_id'] for r in guide if r['gas_case_id']}
  assert ids == {r['case_id'] for r in _rows('cases')}
  assert len(ids) == 7749
  # The roadmap summarizes the accepted fields after the fine trials.
  assert '\n'.join(size_summary(refined.published(guide))) in (COVERAGE.parent/'product_suite_master_plan_v1.md').read_text(encoding='utf-8')
####


def test_viewer_replays_discharge_and_silhouette_for_every_design_at_fixed_atmosphere():
  html = (COVERAGE/'gas.html').read_text(encoding='utf-8')
  data = _payload(html)
  controls = Counter()
  meta = data['meta']
  assert meta['controls'] == 927 and len(meta['bases']) == 861
  assert len(data['records']) == 7749
  assert meta['rows'] == sum(1 for _ in _rows('regions'))
  assert meta['trials'] == sum(1 for _ in _rows('pressure'))
  assert meta['cycles'] == sum(1 for _ in _rows('cells'))
  for (ref, entry), rec, row in zip(g._entries(html), data['records'], _rows('cases'), strict=True):
    assert entry['case_id'] == row['case_id']
    assert bool(rec['recovery']) == (entry['status'] == 'modeled')
    for i, key in enumerate(meta['recovery']):
      for j, variable in enumerate(meta['locations']):
        field = row[f'recovery_{key}_{variable}']
        assert float(field) == rec['recovery'][i][j] if rec['recovery'] else not field
      ####
    ####
    if rec['recovery']:
      *sites, bracket = rec['recovery']
      assert max(site[0] for site in sites) == entry['regions'][0][0]
      assert all(x >= 0. and y >= 0. and width > 0. and np.hypot(x, y) <= s*(1.+2.e-7)
                 for s, x, y, width in sites)
      assert all(site[0] >= (entry['shock_end_m'] or 0.) for site in sites)
      assert not bracket or 0. <= bracket[0] <= bracket[1] <= entry['regions'][0][0]
    ####
    assert row['existing_case_id'] == (ref or '')
    assert row['group'] == entry['group'] and row['production_allowed'] == 'no'
    cfg = FullPlumeCase.model_validate_json(json.dumps(entry['input']), strict=True)
    assert canonical_digest(cfg) == row['source_digest_sha256'] == entry['input_digest_sha256']
    outlet = discharge(cfg)
    for key, value in {
      'exit_pressure_Pa': outlet.pressure_Pa, 'exit_temperature_K': outlet.temperature_K,
      'exit_speed_mps': outlet.speed_mps, 'exit_density_kgpm3': outlet.density_kgpm3, 'exit_mach': outlet.mach,
      'exit_mass_flow_kgps': outlet.mass_flow_kgps, 'net_thrust_N': outlet.thrust_N, 'exit_energy_W': outlet.energy_W,
    }.items():
      assert entry[key] == float(row[key]) == _round(value)
    ####
    assert cfg.profile.nodes == 128 and cfg.tail_stations == 1281
    assert cfg.gas.gamma == float(row['gamma']) and cfg.total_temperature_K == float(row['reservoir_K'])
    assert cfg.wind_speed == float(row['crosswind_mps'])
    assert cfg.geometry.throat.area_m2 == .01 and cfg.total_pressure_Pa == 2026500.
    assert _round(cfg.ambient_pressure_Pa) == float(row['ambient_Pa'])
    assert _round(cfg.ambient_temperature_K) == float(row['ambient_K'])
    controls[row['design'], row['condition'], cfg.wind_speed, cfg.gas.gamma, cfg.total_temperature_K] += 1
    if entry['route'] == 'rejected':
      assert not rec['readings'] and not rec['cells'] and entry['status'] == 'rejected'
      assert rec['sections'] is None
      assert row['crosswind_mps'] == '50.0' and 'False' in (row['sweep_32'], row['sweep_64'], row['sweep_128'])
      assert not row['shock_end_m'] and not row['plume_end_m']
      continue
    ####
    for bound in ('maximum_flux_error_bound', 'local_pressure_error_bound', 'local_mach_error_bound', 'local_enthalpy_error_bound'):
      assert 0. <= float(row[bound]) <= 1.e-7
    ####
    if entry['route'] == 'free':
      assert entry['status'] == 'window' and not row['plume_end_m'] and not row['shock_end_m']
      assert row['wind_coupled'] == 'False' and set(rec['readings']) == {'all'}
    else:
      assert entry['status'] == 'modeled' and row['extent_status'] == 'mixed-to-thresholds'
      assert entry['regions'][0][0] == float(row['plume_end_m']) > 0.
      for level, vector in zip(LEVELS, entry['regions'], strict=True):
        assert vector == rec['readings'][str(level) if level else 'all'][0]
        assert vector[COLUMNS.index('aligned_min_width_m')] <= vector[1] <= vector[COLUMNS.index('aligned_max_width_m')]
      ####
    ####
    assert tuple(meta['surfaces']) == sections.SURFACES and 0. < rec['rimError'] <= 1.1*sections.TOLERANCE
    data = sections.decode_sections(rec['sections'])
    assert np.all(np.diff(data[:, 3:], axis=1) >= 0.)
    assert np.all(np.diff(data[:, 0]) >= 0.) and np.all(np.diff(data[:, 1]) >= 0.)
    for key, (v, outline, h, energy, bounds) in rec['readings'].items():
      slot, a, b = outline
      assert slot == sections.SURFACES.index(key) and a == 0
      assert b == len(data)-1 if key == 'all' else np.all(data[b:, 3+slot] == 0.)
      pair = _rims(data, outline)
      assert np.all(np.isfinite(pair))
      assert h >= energy > 0.
      assert all(lo <= hi for lo, hi in zip(bounds[::2], bounds[1::2], strict=True))
      assert np.max(np.linalg.norm(pair[:, :2]-pair[:, 2:], axis=1)) == pytest.approx(v[1], rel=1.e-5)
      assert np.allclose(pair[-1].reshape((2, 2)).mean(axis=0), v[5:7], rtol=2.e-6, atol=1.e-6*v[1])
    ####
    if rec['portions']:
      assert set(rec['portions']) == {'layer', '0.5', '0.1', '0.05', '0.01', '0.0'}
      # Each shell departs from the preceding surface along a common
      # rim. A compression can close it and open it again downstream.
      inner = np.zeros(len(data))
      for i, label in enumerate(('0.5', '0.1', '0.05', '0.01', '0.0')):
        outer = data[:, 4+i]
        wet = np.flatnonzero(outer > inner)
        assert len(wet)
        for a, b in sections._openings(outer, inner):
          assert a < b and np.any(outer[a:b+1] > inner[a:b+1])
          assert not i or outer[a] == inner[a] > 0.
          assert b == len(outer)-1 or outer[b] == inner[b]
        ####
        assert (i == 4) == (wet[-1] == len(outer)-1)
        values, _, _, _, _, start = rec['portions'][label]
        assert 0. <= start < values[0] and values[2] > 0.
        inner = outer
      ####
    ####
    assert len(rec['cells']) == int(row['complete_cells'] or '0')
    assert len(rec['trials']) in (0, 7)
    last, end = None, 0
    for start, (v, trace, _, _, _), evidence in rec['cells']:
      assert trace[:2] == [0, end]
      end = trace[2]
      pair = _rims(data, trace)
      assert v[0] > start >= 0.
      assert len(evidence) == len(g.TRANSFERS)
      if last is not None:
        assert np.array_equal(last, pair[0])
      ####
      assert np.max(np.linalg.norm(pair[:, :2]-pair[:, 2:], axis=1)) == pytest.approx(v[1], rel=2.e-5)
      last = pair[-1]
    ####
    if last is not None:
      assert rec['readings']['core'][1] == [0, 0, end]
      assert np.array_equal(last[:2], last[2:])
    ####
  ####
  designs, atmospheres = {k[0] for k in controls}, {k[1] for k in controls}
  assert len(designs) == len(atmospheres) == 21
  assert controls == Counter((d, a, w, gamma, t)
                             for d, a, gamma, t in product(designs, atmospheres, g.GAMMAS, g.TEMPERATURES)
                             for w in ((0.,) if a == 'vacuum' else (0., 50.)))
####


def test_density_windows_preserve_controls_and_never_count_as_mixing_lengths():
  from scripts.coverage_density import DENSITY, RATIOS

  with (g.COVERAGE/'expansion_v1.csv').open(encoding='utf-8') as stream:
    original = {(r['source_id']+'-still', float(r['requested_density_ratio'])): r for r in csv.DictReader(stream)}
  ####
  with (COVERAGE/'gas.html').open(encoding='utf-8') as stream:
    for line in stream:
      if 'id="gas-data">' in line:
        break
      ####
    ####
    meta = json.loads(line.split('id="gas-data">')[1].split(',"records":[')[0]+'}')['meta']
    assert tuple(meta['density']) == DENSITY
    assert meta['windows'] == 648*len(RATIOS)
    saved = iter(_rows('density'))
    shown = comparisons = 0
    for line in stream:
      if not line.startswith('{'):
        break
      ####
      item = json.loads(line.rstrip().removesuffix(','))
      data = dict(zip(meta['layout'], item['values'], strict=True))
      if data['route'] != 'free' or data['crosswind_mps']:
        assert not item['windows']
        continue
      ####
      base = g._restore(meta['bases'][item['anchor']], data)
      cfg = FullPlumeCase.model_validate_json(json.dumps(base), strict=True)
      assert data['status'] == 'window' and not data['wind_coupled']
      assert item['windows'][-1][1] == item['sections']
      previous = 0.
      for fraction, (values, trace, digest) in zip(RATIOS, item['windows'], strict=True):
        row = next(saved)
        trial = cfg.with_density_window(fraction)
        assert row['anchor_case_id'] == cfg.case_id and row['case_id'] == trial.case_id
        assert digest == row['source_digest_sha256'] == canonical_digest(trial)
        assert row['wind_coupled'] == 'False' and row['production_allowed'] == 'no'
        assert not row['plume_end_m'] and not row['shock_end_m']
        landmark = dict(zip(DENSITY, values, strict=True))
        assert all(row[k] == str(v) for k, v in landmark.items())
        assert landmark['requested_density_ratio'] == fraction
        mass = landmark['gas_mass_kg']
        assert mass == landmark['exhaust_mass_kg'] > 0.
        assert landmark['volume_m3']*landmark['volume_mean_density_kgpm3'] == pytest.approx(mass, rel=2.e-7)
        assert landmark['total_enthalpy_J'] > landmark['internal_plus_kinetic_energy_J'] > 0.
        assert landmark['end_x_m'] == landmark['max_x_m'] == landmark['retained_length_m']
        assert landmark['min_x_m'] == landmark['end_drift_m'] == 0.
        assert landmark['min_y_m'] == landmark['min_z_m'] == -landmark['max_y_m'] == -landmark['max_z_m']
        assert landmark['min_exhaust_fraction'] == landmark['volume_mean_exhaust_fraction'] == landmark['max_exhaust_fraction'] == 1.
        for key in ('temperature_K', 'pressure_Pa', 'mach', 'speed_mps', 'density_kgpm3'):
          assert 0. < landmark['min_'+key] <= landmark['volume_mean_'+key] <= landmark['max_'+key]
        ####
        assert 0. <= float(row['maximum_flux_error_bound']) <= 1.e-7
        reached = landmark['stop'] == 'density-window'
        assert bool(row['distance_to_density_m']) == reached
        if reached:
          assert landmark['actual_density_ratio'] == fraction and row['retained_length_m'] == row['distance_to_density_m']
        else:
          assert landmark['stop'] in ('ambient-pressure', 'jet-knudsen-limit')
          assert fraction <= landmark['actual_density_ratio']
        ####
        assert landmark['retained_length_m'] >= previous
        previous = landmark['retained_length_m']
        geometry = sections.decode_sections(trace)
        assert np.all(geometry[:, 1:3] == 0.) and np.all(np.diff(geometry[:, 0]) > 0.)
        assert np.all(geometry[:, 3:] == geometry[:, 3, None])
        assert geometry[-1, 0] == pytest.approx(previous)
        assert geometry[-1, -1]*2 == pytest.approx(landmark['max_diameter_m'])
        assert 0. <= landmark['preview_rim_error_over_width'] <= 1.1*sections.TOLERANCE
        if item['existing']:
          prior = original[item['existing'], fraction]
          keys = set(prior) & set(row) - {'source_digest_sha256', 'case_id'}
          assert all(prior[k] == row[k] for k in keys)
          comparisons += 1
        ####
        shown += 1
      ####
    ####
    assert next(saved, None) is None and comparisons > 0 and shown == meta['windows']
  ####
####


@pytest.mark.parametrize('study', ['gas', 'shapes'])
def test_common_scale_drawings_keep_the_native_rims_and_gas_for_each_pair(study):
  from pathlib import Path
  import shutil
  import subprocess

  node = shutil.which('node')
  if node is None:
    pytest.skip('Node.js is required for the profile drawings')
  ####
  template = sections.with_section_geometry(Path(g.__file__).with_suffix('.html').read_text(encoding='utf-8'))

  def block(start, end):
    return template[template.index(start):template.index(end, template.index(start)+1)]
  ####

  program = """
const assert=require('node:assert/strict');
const body=require('node:fs').readFileSync(process.argv[1],'utf8');
const {meta,records}=JSON.parse(body.split('id="gas-data">')[1].split('</script>')[0]);
""" + block('function joinSections(', 'function stationInputs(') + block('const byID=', 'function node(') + block(
    'function reading(', 'const fanMetric=') + block('function profileGroups(', 'function graphic(') + """
const extra=!!meta.supplementary,sources=new Map();
const series=records.filter(c=>!extra||c.suite==='reservoir');
for(const c of series){
 if(!sources.has(c.condition))sources.set(c.condition,[]);
 sources.get(c.condition).push(c);
}
const drawn=new Set(), columns=new Set();
for(const c of series){
 if(c.crosswind_mps)continue;
 selected=c;
 const column=extra?c.reservoir_Pa:[c.condition,c.reservoir_K,c.gamma].join('/');
 if(columns.has(column))continue;
 columns.add(column);
 const pairs=profileGroups(c,'nozzles');
 assert.equal(pairs.length,extra?9:21);
 const seriesRows=[];
 for(const [,a,b] of pairs){
  assert.equal(a.crosswind_mps,0);
  assert.equal(a.reservoir_Pa,c.reservoir_Pa);
  if(b){
   assert.equal(b.crosswind_mps,50);
   for(const k of ['design','condition','ambient_Pa','gamma','reservoir_K','reservoir_Pa'])assert.equal(a[k],b[k]);
  }else assert.equal(a.ambient_Pa,0);
  const pair=[a,b].map(p=>plateProfile(p,'0.1'));
  for(const {c:p,points,v,decay}of pair){
   if(!p)continue;
   assert(!drawn.has(p.case_id));
   drawn.add(p.case_id);
   if(p.status!=='modeled'){assert.equal(points.length,0);continue}
   assert.equal(points.length,2*(p.readings['0.1'][1][2]+1));
   for(const k of ['end_m','maximum_diameter_m','volume_mean_temperature_K','max_pressure_Pa','max_mach'])assert(v(k)>0);
   assert.equal(!!decay,p.route==='train'&&p.shock_end_m<=v('end_m'));
   if(decay)assert(decay.every(Number.isFinite));
  }
  seriesRows.push(...pair)
 }
 const box=plateBounds(seriesRows),s=plateScale(box);
 if(seriesRows.some(p=>p.points.length)){
  assert(Number.isFinite(s)&&s>0);
  for(const {points}of seriesRows)for(const [x,y]of points){
   const x0=25+(x-box[0])*s,y0=120+(.5*(box[2]+box[3])-y)*s;
   assert(x0>=24&&x0<=510&&y0>=42&&y0<=198)
  }
 }
}
assert.equal(drawn.size,extra?216:7749);
selected=series[0];
for(const [dim,n]of (extra?[['supply',12]]:[['altitude',12],['pressure',5]])){
 const list=profileGroups(selected,dim);
 assert.equal(list.length,n);
 assert(list.every(([,a,b])=>a.design===selected.design&&b.design===selected.design))
}
"""
  subprocess.run([node, '-e', program, str(COVERAGE/(study+'.html'))], check=True)
####


def test_browser_solids_close_at_shared_cells_and_the_mirrored_cut_plane():
  import shutil
  import subprocess

  node = shutil.which('node')
  if node is None:
    pytest.skip('Node.js is required to execute the embedded JavaScript')
  ####
  # Only need a handful of records to exercise all cap and wall branches.
  with (COVERAGE/'gas.html').open(encoding='utf-8') as stream:
    for line in stream:
      if 'id="gas-data">' in line:
        break
      ####
    ####
    meta = json.loads(line.split('id="gas-data">')[1].split(',"records":[')[0]+'}')['meta']
    examples = {}
    for line in stream:
      if not line.startswith('{'):
        break
      ####
      candidate = json.loads(line.rstrip().removesuffix(','))
      route = candidate['values'][meta['layout'].index('route')]
      if route in ('free', 'bulk', 'train', 'matched'):
        examples.setdefault((route, bool(candidate['values'][meta['layout'].index('crosswind_mps')])), candidate)
      ####
      if candidate['values'][0] == 'T2-roundM163-G2-over-still-g1.2-t800':
        examples['train', 'reopening'] = candidate
      ####
      if len(examples) == 9:
        break
      ####
    ####
  ####
  assert {k[0] for k in examples} == {'free', 'bulk', 'train', 'matched'}
  assert ('train', True) in examples and ('train', False) in examples
  assert ('train', 'reopening') in examples
  from pathlib import Path
  template = sections.with_section_geometry(Path(g.__file__).with_suffix('.html').read_text(encoding='utf-8'))
  decoder = template[template.index('function joinSections('):template.index('function edges(')]
  meshes = template[template.index('function solid('):template.index('function glb(')]
  program = decoder+meshes+"""
const assert = require('node:assert/strict');
function closed(outer,inside=null,half=false) {
 const {p,indices,volume,components,spans}=measuredSolid(outer,inside,half);
 const out=disks(outer),bore=inside?disks(inside):[];
 const pinched=inside&&inside[2]===outer[2]&&out.at(-1)[3]>0;
 const occupied=out.map((v,i)=>v[3]>(bore[i]?.[3]||0));
 const pieces=occupied.filter((v,i)=>v&&!occupied[i-1]).length;
 assert.equal(components,pieces*(pinched&&!half?2:1));
 assert.equal(spans.length,components);
 for(const s of spans){
  assert(s.volume>0);
  for(let i=s.first;i<s.stop;i++)assert(indices[i]*3>=s.begin&&indices[i]*3<s.limit)
 }
 const parent=Int32Array.from({length:p.length/3},(_,i)=>i);
 function root(i){
  while(i!==parent[i]){parent[i]=parent[parent[i]];i=parent[i]}
  return i
 }
 const n=p.length/3,edges=new Map();
 function add(i,j){
  assert(i<n&&j<n&&i!==j);parent[root(i)]=root(j);
  const key=Math.min(i,j)*n+Math.max(i,j),mask=i<j?1:2;
  const prior=edges.get(key)||0;
  assert(!(prior&mask));edges.set(key,prior|mask)
 }
 for(let i=0;i<indices.length;i+=3){
  const [a,b,c]=indices.subarray(i,i+3);
  add(a,b);add(b,c);add(c,a);
  const x=p[3*b]-p[3*a],y=p[3*b+1]-p[3*a+1],z=p[3*b+2]-p[3*a+2];
  const u=p[3*c]-p[3*a],v=p[3*c+1]-p[3*a+1],w=p[3*c+2]-p[3*a+2];
  assert(x*v-y*u||x*w-z*u||y*w-z*v);
  if(half)assert(p[3*a+2]>=0&&p[3*b+2]>=0&&p[3*c+2]>=0)
 }
 assert.equal(edges.size*2,indices.length);
 assert.equal(new Set(parent.map(root)).size,components);
 assert.equal(n-edges.size+indices.length/3,2*spans.filter(s=>!s.bore).length);
 assert(Number.isFinite(volume)&&volume>0);
 return volume
}
function check(outer,inside=null){
 const volume=closed(outer,inside);
 assert(Math.abs(2*closed(outer,inside,true)/volume-1)<1e-8);
 return volume
}
for(const c of JSON.parse(require('node:fs').readFileSync(0,'utf8'))){
 joinSections(c);
 const {all,core}=c.readings,whole=check(all[1]);
 for(const [key,q] of Object.entries(c.readings)){
  if(key!=='all'&&key!=='core')closed(q[1])
 }
 if(c.portions.layer){
  let shellVolume=0,inner=null;
  for(const k of ['0.5','0.1','0.05','0.01','0.0']){
   const outer=c.readings[k==='0.0'?'all':k][1];
   const volume=check(outer,inner);
   if(c.values[0]==='T2-roundM163-G2-over-still-g1.2-t800'&&k==='0.0'){
    const paths=measuredSolid(outer,inner,true).spans;
    assert.equal(paths.length,2);
    assert(Math.abs(paths[0].to[0]-.71547774)<1e-6&&Math.abs(paths[1].from[0]-.79711982)<1e-6)
   }
   assert(Math.abs(volume/c.portions[k][0][2]-1)<.01);
   shellVolume+=volume;inner=outer
  }
  assert(Math.abs(shellVolume/whole-1)<1e-8)
 }
 if(!core)continue;
 const center=check(core[1]);
 const shell=check(all[1],core[1]);
 assert(Math.abs((center+shell)/whole-1)<1e-8);
 if(c.cells.length){
  const cells=c.cells.map(([,q])=>check(q[1]));
  assert(Math.abs(cells.reduce((s,v)=>s+v,0)/center-1)<1e-8)
 }
}
"""
  result = subprocess.run([node, '-e', program], input=json.dumps(list(examples.values())), capture_output=True, text=True)
  assert result.returncode == 0, result.stderr
####


@pytest.mark.parametrize('study', ['gas', 'shapes'])
def test_every_concentration_band_layer_and_pressure_cell_closes_on_its_parent(study):
  expected = {r['case_id']: r for r in _rows('cases', study) if r['route'] != 'rejected'}
  totals = ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'ambient_mass_kg', 'total_enthalpy_J', 'internal_plus_kinetic_energy_J')
  for key, parts in groupby(_rows('regions', study), key=lambda r: r['case_id']):
    case = expected.pop(key)
    rows = list(parts)
    assert all(r['source_digest_sha256'] == case['source_digest_sha256'] and r['route'] == case['route'] for r in rows)
    whole = rows[0]
    assert whole['part'] == 'retained' and float(whole['volume_m3']) > 0.
    phases = [r for r in rows if r['part'] in ('core', 'layer')]
    bands = [r for r in rows if r['part'] == 'band']
    cells = [r for r in rows if r['part'] == 'cell']
    minima = [r for r in rows if r['part'] == 'minimum']
    assert [float(r['at_least']) for r in minima] == list(LEVELS[1:])
    assert len(cells) == int(case['complete_cells'] or '0')
    audits = [(whole, phases), (whole, bands)]
    if cells:
      assert case['route'] == 'train'
      assert [r['start_m'] for r in cells] == ['0.0']+[r['end_m'] for r in cells[:-1]]
      assert cells[-1]['end_m'] == case['shock_end_m']
      audits.append((next(r for r in phases if r['part'] == 'core'), cells))
    ####
    for m in minima:
      audits.append((m, [r for r in bands if float(r['at_least']) >= float(m['at_least'])]))
    ####
    for parent, children in audits:
      for field in totals:
        assert isclose(float(parent[field]), sum(float(r[field]) for r in children), rel_tol=2.e-7, abs_tol=1.e-12), (key, field)
      ####
    ####
    for row in rows:
      assert isclose(float(row['gas_mass_kg']), float(row['ambient_mass_kg'])+float(row['exhaust_mass_kg']), rel_tol=2.e-7)
      for field in QUANTITIES:
        assert float(row['min_'+field]) <= float(row['volume_mean_'+field]) <= float(row['max_'+field])
      ####
    ####
  ####
  assert not expected
####


@pytest.mark.parametrize('study', ['gas', 'shapes'])
def test_resolution_changes_remain_visible_and_failed_grids_cannot_claim_decay(study):
  claims = {r['case_id']: r for r in _rows('cases', study) if r['route'] in ('train', 'bulk') and r['train_status'] != 'sonic-exit'}
  changes = unresolved = 0
  for key, probes in groupby(_rows('pressure', study), key=lambda r: r['case_id']):
    row, trials = claims.pop(key), list(probes)
    assert [(int(r['rings']), int(r['step_divisor']), int(r['budget_multiplier'])) for r in trials] == g.GRIDS
    assert all(float(r['maximum_flux_error_bound']) <= 1.e-7 for r in trials)
    decayed = [r for r in trials if r['stop'] == 'pressure-oscillation-decayed']
    assert (len(decayed) == 7) == (row['route'] == 'train')
    if row['route'] == 'bulk':
      assert not row['complete_cells'] and not row['shock_end_m']
      unresolved += bool(decayed)
      continue
    ####
    counts = [int(r['cells']) for r in decayed]
    distances = [float(r['coupled_candidate_m']) for r in decayed]
    assert min(counts) == int(row['minimum_cells']) and max(counts) == int(row['maximum_cells'])
    assert min(distances) == float(row['earliest_decay_m']) and max(distances) == float(row['latest_decay_m'])
    assert float(row['shock_end_m']) == distances[1] < float(row['plume_end_m'])
    assert counts[1] == int(row['complete_cells']) > 1
    changes += min(counts) != max(counts)
  ####
  assert not claims and changes > 0 and unresolved > 0
####


@pytest.mark.parametrize('study', ['gas', 'shapes'])
def test_all_shared_faces_close_after_subtracting_the_air_added_by_each_cycle(study):
  sources = {r['case_id']: r for r in _rows('cases', study) if r['route'] == 'train'}
  for name, group in groupby(_rows('cells', study), key=lambda r: r['case_id']):
    row = sources.pop(name)
    cells = list(group)
    assert len(cells) == int(row['complete_cells'])
    assert [int(c['cell']) for c in cells] == list(range(1, len(cells)+1))
    mass = float(row['exit_mass_flow_kgps'])
    wind = float(row['crosswind_mps'])
    air = 0.
    previous = None
    for step in cells:
      inlet, outlet = int(step['inlet_station']), int(step['outlet_station'])
      assert 0 <= inlet < outlet
      assert step['source_digest_sha256'] == row['source_digest_sha256']
      if previous:
        assert inlet == int(previous['outlet_station']) and step['start_m'] == previous['end_m']
        assert step['inlet_core_width_m'] == previous['outlet_core_width_m']
        assert step['reference_inlet_total_pressure_Pa'] == previous['reference_outlet_total_pressure_Pa']
      else:
        assert inlet == 0 and float(step['start_m']) == 0.
      ####
      added = float(step['added_air_kgps'])
      assert added >= 0.
      air += added
      assert isclose(float(step['outlet_exhaust_kgps']), mass, rel_tol=2.e-7)
      assert isclose(float(step['outlet_mass_kgps']), mass+air, rel_tol=2.e-7)
      assert isclose(float(step['outlet_core_kgps'])+float(step['outlet_mixed_kgps']), mass+air, rel_tol=2.e-7)
      assert isclose(float(step['outlet_axial_N']), float(row['net_thrust_N']), rel_tol=2.e-7)
      assert isclose(float(step['outlet_transverse_N']), air*wind, rel_tol=2.e-7)
      assert max(float(step[k]) for k in g.BALANCES) <= 1.e-7
      previous = step
    ####
    assert max(float(r[k]) for r in cells for k in g.BALANCES) == float(row['maximum_cell_error_bound'])
    assert max(float(r['local_total_pressure_excess_bound']) for r in cells) == float(row['local_total_pressure_excess_bound'])
    assert cells[-1]['end_m'] == row['shock_end_m']
    assert float(cells[-1]['outlet_core_kgps']) == 0.
    assert [int(r['weak_count']) for r in cells[-2:]] == [1, 2]
    assert max(float(r['peak_departure']) for r in cells[-2:]) <= .01
  ####
  assert not sources
####
