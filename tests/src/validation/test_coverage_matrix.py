"""Reproduce the operating-envelope roadmap and guard its claim boundaries."""

from __future__ import annotations

from collections import Counter
import csv
from itertools import product
import json

import pytest

from exhaust_plume import default_validity_cases
from exhaust_plume.models.plume.full_source import PRESSURE_TRIALS
from scripts import coverage_matrix as coverage
from scripts.coverage_full import CHECK_RINGS, FULL_GRIDS, PRESSURE_KEYS
from scripts.coverage_probes import run_probes, study_cases


def _plan():
  return json.loads((coverage.COVERAGE / 'plan_v1.json').read_text(encoding='utf-8'))
####


def _csv(name):
  with (coverage.COVERAGE / name).open(encoding='utf-8', newline='') as stream:
    return list(csv.DictReader(stream))
  ####
####


def test_study_preserves_original_inputs_and_crosses_geometry_and_profiles():
  cases = list(study_cases())
  baseline = {c.case_id: c for suite, c in cases if suite == 'baseline'}
  assert baseline == {c.case_id: c for c in default_validity_cases()}
  assert Counter(suite for suite, _ in cases) == {'baseline': 15, 'crossed': 120, 'ratio': 81}
  assert len({c.case_id for _, c in cases}) == len(cases)
  fixed = {(c.geometry.throat.area_m2, round(c.geometry.area_ratio, 8), c.total_temperature_K, c.ambient_pressure_Pa)
           for suite, c in cases if suite != 'ratio'}
  assert fixed == set(product((0.001, 0.01, 0.1), (4, 9, 25), (500, 800, 1500), (101325, 10000, 100, 1, 0.01)))
####


def test_pressure_bands_keep_exact_vacuum_independent_of_ratio():
  assert [coverage.ambient_band(v) for v in [0, 0.01, 0.1, 10, 1000, 100000]] == ['zero', 'near', 'thin', 'upper', 'lower', 'sea']
  for invalid in (-1, float('nan'), float('inf')):
    with pytest.raises(ValueError):
      coverage.ambient_band(invalid)
    ####
  ####
  vacuum = dict(shape='straight', nozzle='round', gas='perfect', time='steady', ambient_pressure_Pa=0)
  assert coverage.group_key(vacuum)[2:4] == ('zero', 'free')
  assert coverage.expansion_band('overexpanded', 0.499) == 'overHigh'
  assert coverage.expansion_band('overexpanded', 0.5) == 'over'
  assert coverage.expansion_band('matched', 1.00001) == 'matched'
  assert coverage.expansion_band('underexpanded', 4.999) == 'under'
  assert coverage.expansion_band('underexpanded', 5) == 'underHigh'
####


def test_planning_groups_cover_each_valid_axis_tuple_once():
  rows = _csv('matrix_v1.csv')
  plan = _plan()
  axes = plan['axes']
  ids = {'.'.join(key) for key in product(*(axes[k] for k in coverage.AXES)) if (key[2] == 'zero') == (key[3] == 'free')}
  assert {row['id'] for row in rows} == ids
  assert len(ids) == len(rows) == 3276
  for row in rows:
    assert row['id'] == '.'.join(row[key] for key in coverage.AXES)
    assert row['next_gate'] in plan['gates']
    assert all(row['external_' + product_id] == 'Open' for product_id in coverage.PRODUCTS)
    if row['points'] == '0':
      assert all(row[product_id] == 'Unrun' for product_id in coverage.PRODUCTS)
    else:
      assert (row['shape'], row['nozzle'], row['gas'], row['time']) == ('straight', 'round', 'perfect', 'steady')
      assert row['fpa'] == 'No rays'
    ####
  ####
####


def test_count_each_point_once_and_preserve_failures_and_matched_tubes():
  points = _csv('probes_v1.csv')
  rows = _csv('matrix_v1.csv')
  assert Counter(p['group'] for p in points) == {r['id']: int(r['points']) for r in rows if int(r['points'])}
  assert sum(int(r['points']) > 0 for r in rows) == 10
  assert Counter(p['visual'] for p in points) == {'marginal': 114, 'blocked': 102}
  assert Counter(p['signature'] for p in points) == {'synthetic': 87, 'no zones': 27, 'blocked': 102}
  assert sum(int(r['failures']) for r in rows) == 102
  assert sum(int(r['visual_outputs']) for r in rows) == 114
  assert sum(int(r['signature_outputs']) for r in rows) == 87
  assert sum(int(r['fpa_outputs']) for r in rows) == 0
  for p in points:
    if p['solver_status'] == 'numerical_failure':
      assert p['visual'] == p['signature'] == 'blocked'
    ####
    if p['regime'] == 'matched':
      assert p['zone_count'] == '0' and p['signature'] == 'no zones'
    ####
    if p['signature'] == 'synthetic':
      assert int(p['zone_count']) > 0 and p['termination_reason'] == 'max-cell-limit'
    ####
    assert p['fpa'] == 'no resolved rays'
  ####
####


def test_missing_evidence_cannot_be_published():
  plan = _plan()
  plan['products']['visual']['curved'].append('missing-coverage-evidence')
  with pytest.raises(ValueError, match='Missing evidence'):
    coverage.build(plan, [])
  ####
####


def test_committed_roadmap_and_offline_viewer_match_live_probes():
  for path, content in coverage.build(_plan(), list(run_probes())).items():
    if path.read_text(encoding='utf-8') != content:
      pytest.fail(f'{path.name} is stale. Run python3 -m scripts.coverage_matrix and review the case changes.')
    ####
  ####
####


def test_conservation_table_separates_local_gates_from_chain_and_product_approval():
  checks = _csv('first_cell_v1.csv')
  assert len(checks) == 12
  assert Counter(row['samples'] for row in checks) == {'9': 4, '17': 4, '33': 4}
  assert len({(r['case'], r['samples']) for r in checks}) == 12
  for row in checks:
    assert row['production_allowed'] == 'no'
    gate = row['gate']
    assert gate in _plan()['gates']
    assert float(row['limit']) == (0.01 if gate == 'WP3-B' else 1e-7)
    error = float(row['max_cell_euler_residual'])
    if gate == 'WP3-R':
      assert row['local_check'] == 'open' and error > 1e-7
      assert row['solver_status'] == 'euler_audit_shock_jump_failure'
    elif gate == 'WP3-B' and row['samples'] == '33':
      assert row['local_check'] == 'open' and error > 0.01
    else:
      assert row['local_check'] == 'pass' and error < float(row['limit'])
    ####
  ####
  assert all(row['source_gap'] == 'Nonuniform first cell'
             for row in _csv('matrix_v1.csv') if row['next_gate'] == 'WP3-A')
####


def test_wedge_handoffs_stop_at_the_first_mismatch_and_retain_the_ambient_target():
  rows = _csv('wedge_boundaries_v1.csv')
  assert [int(row['samples']) for row in rows] == [9, 17, 33, 65]
  for row in rows:
    assert row['production_allowed'] == 'no' and row['chain_promotion'] == 'blocked'
    assert float(row['ambient_Pa']) == pytest.approx(101626.883, rel=1.e-7)
    n = int(row['samples'])
    if n == 65:
      assert row['ambient_status'] == 'BOUNDARY_FAILURE'
      assert not row['pair_status'] and not row['trial_status']
      continue
    ####
    assert row['pair_status'] == 'ENTROPY_LINEAGE_FAILURE'
    assert (row['plus_index'], row['minus_index']) == ('1', '0')
    a, b = float(row['plus_total_pressure_Pa']), float(row['minus_total_pressure_Pa'])
    assert float(row['relative_mismatch']) == pytest.approx(abs(a-b)/max(a,b), rel=1.e-5)
    assert float(row['relative_mismatch']) > .02 > float(row['pressure_limit'])
    assert float(row['forward_margin_m']) > 0.0 and row['pair_accepted'] == 'False'
    if n == 33:
      assert row['trial_status'] == 'FIELD_REQUIRED' and not row['trial_peak']
      assert row['trial_polygons'] == '0' and not row['trial_conserved']
    else:
      assert row['trial_polygons'] == '7' and row['trial_conserved'] == 'False'
      assert float(row['trial_peak']) > 0.1 and float(row['trial_limit']) == 0.01
    ####
  ####
####


def test_wedge_balance_reports_both_perimeters_without_promoting_the_source():
  rows = _csv('wedge_balance_v1.csv')
  lookup = {(int(r['samples']), int(r['level']), r['treatment']): r for r in rows}
  assert len(rows) == len(lookup) == 24
  for n in (9, 17, 33):
    prior = 0.01
    for level in (1, 2, 3, 4):
      a, b = (lookup[n, level, label] for label in ('interpolated', 'centerline'))
      for row in (a, b):
        assert int(row['triangles']) == 4 * 4**level
        assert int(row['characteristic_edges']) == int(row['perimeter_faces']) == 6 * 2**level
        assert 2*int(row['shared_faces']) + int(row['perimeter_faces']) == 3*int(row['triangles'])
        assert row['overlaps'] == '0' and float(row['limit']) == 0.01
        assert row['chain_promotion'] == 'blocked' and row['production_allowed'] == 'no'
        assert (row['local_check'] == 'pass') == (float(row['local_peak']) < .01)
        assert (row['perimeter_check'] == 'pass') == (max(float(v) for k, v in row.items() if k.startswith('net_')) < .01)
      ####
      assert not a['centerline_offset_Pa'] and float(b['centerline_offset_Pa']) < 0.0
      assert float(a['net_transverse_momentum']) > .01
      assert float(b['net_transverse_momentum']) == 1.e-11
      assert b['local_check'] == b['perimeter_check'] == 'pass'
      assert 0.0 < float(b['local_peak']) < prior
      prior = float(b['local_peak'])
      for key in ('net_mass', 'net_axial_momentum', 'net_energy'):
        assert a[key] == b[key]
      ####
    ####
  ####
####


def test_reflected_shock_tangent_uses_only_the_geometry_and_rejects_irregular_spacing():
  from math import hypot
  from scripts.coverage_first_cell import _five_point_tangent

  points = tuple((20.-y+.05*y**4, y) for y in (k/8. for k in range(8, -1, -1)))
  for i, (_, y) in enumerate(points):
    dx = 1.-.2*y**3
    length = hypot(dx, 1.)
    assert _five_point_tangent(points, i) == pytest.approx((dx/length, -1./length), abs=1.e-12)
  ####
  with pytest.raises(ValueError, match='uniformly descending'):
    _five_point_tangent(points[:2]+points[3:], 1)
  ####
  with pytest.raises(ValueError, match='Five distinct'):
    _five_point_tangent(points[:4], 0)
  ####
####


def test_reflected_perimeter_requires_cancelling_internal_fluxes_and_one_loop():
  from exhaust_plume.models.moc import CharacteristicState
  from scripts.coverage_first_cell import _outer_balance

  def triangle(vertices, total=300000.):
    states = [CharacteristicState(x, y, 0., 2., 1.4) for x, y in vertices]
    return vertices, states, [total]*3
  ####

  a, b, c, d = (0., 0.), (1., 0.), (1., 1.), (0., 1.)
  first = triangle((a, b, c))
  for second in (triangle((a, c, d)), triangle((a, d, c))):
    net, pairs, count = _outer_balance([first, second])
    assert (pairs, count) == (1, 4) and max(net) < 1.e-14
  ####
  with pytest.raises(ValueError, match='Non-cancelling'):
    _outer_balance([first, triangle((a, c, d), total=300100.)])
  ####
  with pytest.raises(ValueError, match='Disconnected'):
    _outer_balance([first, triangle(((2., 0.), (3., 0.), (3., 1.)))])
  ####
####


def test_strip_limit_uses_every_local_scale_and_replaces_only_the_shock_edge():
  from exhaust_plume.models.moc import CharacteristicState
  from scripts.coverage_first_cell import _strip_limits

  a, b, c = (0., 0.), (1., 0.), (0., 1.)
  states = [CharacteristicState(x, y, 0., 2., 1.4) for x, y in (a, b, c)]
  pressure = 300000.
  for vertices, gas in (((a, b, c), states), ((c, b, a), states[::-1])):
    cell = vertices, gas, [pressure]*3
    baseline, upstream = _strip_limits([cell], [b, a], states[1::-1], [2*pressure]*2)
    assert max(baseline) < 1.e-14
    # The horizontal shock adds one static pressure to a reference load of two.
    assert upstream == pytest.approx((0., 0., .5, 0.), abs=1.e-14)
  ####
  with pytest.raises(ValueError, match='Missing shock face'):
    _strip_limits([cell], [a, (1., 1.)], states[:2], [pressure]*2)
  ####
  with pytest.raises(ValueError, match='one polygon'):
    _strip_limits([cell], [a, b, c], states, [pressure]*3)
  ####
####


def test_reflected_ledger_keeps_the_original_jump_and_worst_polygon_separate():
  rows = _csv('reflected_balance_v1.csv')
  assert [(int(r['samples']), int(r['cell'])) for r in rows] == list(product((9, 17, 33, 65), (1, 2, 3)))
  for r in rows:
    assert int(r['shared_faces']) > 0 and int(r['perimeter_faces']) > 0
    assert r['production_allowed'] == 'no'
    if r['cell'] == '1':
      assert r['jump_verified'] == r['local_check'] == 'True'
      assert not r['worst_polygon'] and not r['worst_kind']
      assert not r['strip_mass_bound'] and not r['upstream_energy_bound']
    else:
      assert r['jump_verified'] == r['local_check'] == 'False'
      assert r['worst_kind'] == 'post-shock-shock-strip'
      assert int(r['worst_polygon']) == int(r['samples'])-2
      assert float(r['peak_jump_bound']) > 1.e-8
      assert float(r['peak_transverse_momentum_bound']) > 1.e-7
      assert float(r['peak_transverse_momentum_bound']) > float(r['net_transverse_momentum_bound'])
      for equation in ('mass', 'axial_momentum', 'transverse_momentum', 'energy'):
        assert 0. <= float(r[f'strip_{equation}_bound']) <= float(r[f'peak_{equation}_bound'])
      ####
      assert float(r['strip_transverse_momentum_bound']) > 1.e-7
      assert float(r['upstream_transverse_momentum_bound']) > 1.e-7
      if int(r['samples']) >= 33:
        assert float(r['five_point_jump_bound']) < 1.e-8
      ####
    ####
  ####
####


def _region(zone_id, points, scale=1.0):
  from exhaust_plume.contracts import AxisymmetricZoneData

  return AxisymmetricZoneData(
    zone_id=zone_id, polygon_xr_m=tuple((x * scale, r * scale) for x, r in points),
    static_pressure_Pa=101325.0, static_temperature_K=300.0, density_kgpm3=1.2,
    mach=2.0, phase='test', cell_index=1,
  )
####


@pytest.mark.parametrize('scale', (1.0e-4, 1.0, 1.0e6))
def test_region_overlap_excludes_shared_edges_tips_and_roundoff(scale):
  from math import nextafter
  from exhaust_plume.products._region_geometry import overlap_pairs

  base = _region('base', ((0, 0), (2, 0), (2, 2), (0, 2)), scale)
  below = nextafter(2.0, 0.0)
  for points in (
    ((2, 0), (3, 0), (2, 2)),  # vertical edge
    ((2, 2), (3, 2), (2, 3)),  # tip
    ((below, 0), (3, 0), (below, 2)),
    ((0, below), (2, below), (2, 3), (0, 3)),
    ((0, 2.01), (2, 2.01), (2, 3)),  # gap
  ):
    assert overlap_pairs((base, _region('other', points, scale))) == ()
  ####
  adjacent = _region('adjacent', ((2, 0), (1, 1), (0, 2), (2, 2)), scale)
  triangle = _region('lower', ((0, 0), (2, 0), (0, 2)), scale)
  assert overlap_pairs((triangle, adjacent)) == ()
  steep = _region('steep', ((0, 0), (2, 0), (2.00001, 1)), scale)
  right = _region('right', ((below, 0), (3, 1), (nextafter(2.00001, 0.0), 1)), scale)
  assert overlap_pairs((steep, right)) == ()
  sliver = _region('sliver', ((0, 2 - 1e-8), (2, 2 - 1e-8), (2, 3)), scale)
  assert overlap_pairs((base, sliver)) == (('base', 'sliver'),)
####


def test_region_overlap_detects_crossing_away_from_midpoint_and_containment_in_source_order():
  from exhaust_plume.products._region_geometry import overlap_pairs

  # The two strips have no vertices inside each other and are disjoint at x=5.
  rising = _region('z', ((0, 0), (10, 10), (10, 11), (0, 1)))
  horizontal = _region('m', ((0, 2), (0, 3), (10, 3), (10, 2)))
  inside = _region('a', ((2, 2.2), (2.1, 2.2), (2, 2.3)))
  assert overlap_pairs((rising, horizontal, inside)) == (('z', 'm'), ('z', 'a'), ('m', 'a'))
  assert overlap_pairs((rising, rising.model_copy(update={'zone_id': 'copy'}))) == (('z', 'copy'),)
  notch = _region('notch', ((0, 0), (3, 1), (0, 3), (1, 1)))
  gap = _region('gap', ((0.1, 1), (0.5, 1), (0.1, 1.5)))
  assert overlap_pairs((notch, gap)) == ()
####


@pytest.mark.parametrize(('case_id', 'expected'), (
  ('geometry-1-pressure-1', (('cell-1-zone-7', 'cell-1-zone-9'),)),
  ('T1-A1-G1-under', (('cell-1-zone-5', 'cell-1-zone-7'),)),
  ('T1-A2-G1-P2', ()),
))
def test_region_overlap_on_live_snapshots_preserves_raw_result(case_id, expected):
  from exhaust_plume import AmbientInput, derive_ambient_state
  from exhaust_plume.contracts import AxisymmetricZoneFieldRequest, SPATIAL_AXISYMMETRIC_ZONE_FIELD_V1
  from exhaust_plume.products._region_geometry import overlap_pairs
  from exhaust_plume.products._visual_regions import region_snapshot
  from scripts.coverage_probes import _exit

  case = next(case for _, case in study_cases() if case.case_id == case_id)
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=case.ambient_pressure_Pa, temperature_K=case.ambient_temperature_K), case.gas,
  )
  with region_snapshot(case, _exit(case), ambient) as snapshot:
    result = snapshot.evaluate(SPATIAL_AXISYMMETRIC_ZONE_FIELD_V1, AxisymmetricZoneFieldRequest())
  ####
  raw = result.model_dump()
  assert overlap_pairs(result.zones) == expected
  assert result.model_dump() == raw
####


def _region_cases():
  html = (coverage.COVERAGE / 'regions.html').read_text(encoding='utf-8')
  data = html.split('<script id="cases" type="application/json">', 1)[1].split('</script>', 1)[0]
  return json.loads(data)
####


def test_region_goal_counts_actual_maps_separately_from_tubes():
  plan = _plan()
  assert next(iter(plan['gates'])) == plan['products']['visual']['gate'] == 'WP2-F'
  groups = _csv('matrix_v1.csv')
  assert all(r['region_gate'] == plan['products']['visual']['gate'] for r in groups)
  assert plan['gates']['WP2-R'][1] == 'Local pass'
  assert sum(int(r['regions_outputs']) for r in groups) == 87
  assert sum(int(r['maps_with_overlap']) for r in groups) == 84
  assert sum(int(r['points']) for r in groups if r['regions'] == 'No zones') == 27
  points = _csv('probes_v1.csv')
  assert Counter(p['regions'] for p in points) == {'mapped': 87, 'no zones': 27, 'blocked': 102}
  assert Counter(p['regime'] for p in points if p['regions'] == 'mapped') == {'overexpanded': 51, 'underexpanded': 36}
  cases = _region_cases()
  assert len(cases) == len(points) == 216
  for entry, point in zip(cases, points, strict=True):
    assert entry['case']['case_id'] == entry['point']['case_id'] == point['case_id']
    assert len(entry['overlaps']) == int(point['overlapping_pairs'])
    if point['regions'] == 'mapped':
      assert entry['field']['metadata']['result_id'] == point['region_result_id']
      assert len(entry['field']['zones']) == int(point['zone_count']) > 0
    else:
      assert entry['field'] is None and not entry['overlaps']
      assert point['region_result_id'] == ''
      assert (point['regions'] == 'no zones') == (point['regime'] == 'matched')
      assert (point['regions'] == 'blocked') == (point['solver_status'] == 'numerical_failure')
    ####
  ####
####


def test_polygon_table_joins_the_exact_fields_and_retains_each_overlap_peer():
  rows = _csv('regions_v1.csv')
  by_zone = {(row['case_id'], row['zone_id']): row for row in rows}
  assert len(rows) == len(by_zone) == 627
  for entry in _region_cases():
    if entry['field'] is None:
      continue
    ####
    meta = entry['field']['metadata']
    for zone in entry['field']['zones']:
      row = by_zone.pop((entry['case']['case_id'], zone['zone_id']))
      assert row['result_id'] == meta['result_id']
      assert row['snapshot_id'] == meta['snapshot']['snapshot_id']
      assert row['output_frame_id'] == meta['output_frame_id'] == 'straight-axisymmetric-xr'
      assert row['applicability'] == 'marginal' and row['termination_reason'] == 'max-cell-limit'
      assert json.loads(row['polygon_xr_m']) == zone['polygon_xr_m']
      for key, value in zone.items():
        if key != 'polygon_xr_m':
          assert row[key] == ('' if value is None else str(value))
        ####
      ####
      assert row['overlaps_zone_ids'].split() == [
        peer for pair in entry['overlaps'] if zone['zone_id'] in pair for peer in pair if peer != zone['zone_id']
      ]
    ####
  ####
  assert not by_zone
####


def test_first_view_reproduces_the_command_line_example(tmp_path):
  from exhaust_plume.products.visual_cli import main

  fixture = coverage.ROOT / 'fixtures/products/visual_regions_v1.json'
  example = json.loads(fixture.read_text(encoding='utf-8'))
  entry = next(item for item in _region_cases() if item['case']['case_id'] == example['case_id'])
  assert entry['case'] == example
  assert main(['--regions', '--config', str(fixture), '--output-dir', str(tmp_path)]) == 0
  assert json.loads((tmp_path / 'visual_regions.json').read_bytes()) == entry['field']
  record = json.loads((tmp_path / 'visual_regions_case.json').read_bytes())
  assert record['overlapping_zone_pairs'] == entry['overlaps']
####


def _partitions():
  from exhaust_plume.products.region_partition import RegionPartition

  for entry in _region_cases():
    if entry['partition'] is not None:
      yield entry, RegionPartition.model_validate(entry['partition'])
    ####
  ####
####


def test_partition_inventory_counts_geometry_checks_separately_from_raw_solver():
  rows = _csv('matrix_v1.csv')
  assert sum(int(row['partition_outputs']) for row in rows) == 87
  assert sum(int(row['partition_zones']) for row in rows) == 711
  assert sum(int(row['maps_with_gaps']) for row in rows) == 84
  assert sum(int(row['maps_with_overlap']) for row in rows) == 84
  assert all(row['partitions_with_overlap'] == row['partitions_with_gaps'] == '0' for row in rows)
  points = _csv('probes_v1.csv')
  assert Counter(p['partition'] for p in points) == {'unique': 87, 'no zones': 27, 'blocked': 102}
  for entry, point in zip(_region_cases(), points, strict=True):
    if point['regions'] != 'mapped':
      assert entry['partition'] is None
      assert point['partition_gap_m2'] == point['partition_overlapping_pairs'] == ''
      continue
    ####
    assert point['partition'] == 'unique'
    assert point['partition_gap_m2'] == point['partition_overlapping_pairs'] == '0'
    assert float(point['partition_relative_area_error']) < 1e-12
    assert (float(point['raw_gap_m2']) > 0) == (float(point['raw_overlap_m2']) > 0) == (point['overlapping_pairs'] == '1')
    assert int(point['partition_zone_count']) == (7 if point['regime'] == 'underexpanded' else 9)
  ####
  rows = _csv('regions_partition_v1.csv')
  by_zone = {(row['case_id'], row['zone_id']): row for row in rows}
  assert len(rows) == len(by_zone) == 711
  for entry, part in _partitions():
    assert part.source_result_id == entry['field']['metadata']['result_id']
    for priority, z in enumerate(part.zones, 1):
      row = by_zone.pop((part.case_id, z.zone_id))
      assert int(row['zone_priority']) == priority
      assert row['boundary_rule'] == part.boundary_rule
      assert row['source_result_digest_sha256'] == part.source_result_digest_sha256
      assert json.loads(row['polygon_xr_m']) == z.model_dump(mode='json')['polygon_xr_m']
      assert float(row['static_pressure_Pa']) == z.static_pressure_Pa
    ####
  ####
  assert not by_zone
####


def test_derived_terminal_reflection_is_forward_and_returns_to_axial_flow():
  from math import atan2

  for entry, part in _partitions():
    raw = entry['field']['zones']
    for old, z in zip(raw[:len(part.zones)-2], part.zones[:-2], strict=True):
      for key, value in z.model_dump(mode='json').items():
        if key != 'polygon_xr_m':
          assert old[key] == value
        ####
      ####
    ####
    fan, incident, reflected = part.zones[-3:]
    g, h, i = incident.polygon_xr_m
    assert fan.polygon_xr_m[1:] == (h, g)
    assert reflected.polygon_xr_m == (i, h, (i[0], 0.0))
    assert g[0] < h[0] < i[0] and g[1] > i[1] > h[1] == 0.0
    assert incident.static_pressure_Pa == pytest.approx(entry['case']['ambient_pressure_Pa'], rel=1e-10)
    assert incident.turn_angle_rad == reflected.turn_angle_rad
    assert atan2(g[1], h[0]-g[0]) == pytest.approx(incident.shock_angle_rad, abs=1e-12)
    assert atan2(g[1]-i[1], i[0]-g[0]) == pytest.approx(incident.turn_angle_rad, abs=1e-12)
    assert atan2(i[1], i[0]-h[0]) == pytest.approx(reflected.shock_angle_rad-incident.turn_angle_rad, abs=1e-12)
    assert part.sample(*h) == reflected
    assert part.sample(*i) == reflected
    assert part.sample(*g) == incident
  ####
####


def test_unique_zone_at_each_vertex_edge_and_either_side_of_shared_boundaries():
  from math import hypot
  from itertools import pairwise

  for _, part in _partitions():
    owners = {}
    for z in part.zones:
      points = z.polygon_xr_m
      for a, b in pairwise((*points, points[0])):
        owners[a] = z
        midpoint = ((a[0]+b[0])/2, (a[1]+b[1])/2)
        owners[midpoint] = z
        # Every polygon is counterclockwise, so its interior lies to the left.
        dx, dr = b[0]-a[0], b[1]-a[1]
        assert hypot(dx, dr) > 0
        assert part.sample(midpoint[0]-dr*1e-8, midpoint[1]+dx*1e-8) == z
      ####
    ####
    for pt, z in owners.items():
      assert part.sample(*pt) == z
    ####
    for a, b in pairwise((*part.outline_xr_m, part.outline_xr_m[0])):
      dx, dr = b[0]-a[0], b[1]-a[1]
      assert part.sample((a[0]+b[0])/2+dr*1e-8, (a[1]+b[1])/2-dx*1e-8) is None
    ####
  ####
####


def test_partition_rejects_missing_regions_double_coverage_and_invalid_points():
  from exhaust_plume.products.region_partition import RegionPartition

  _, part = next(_partitions())
  for invalid in (float('nan'), float('inf'), float('-inf')):
    with pytest.raises(ValueError, match='finite'):
      part.sample(invalid, 0.0)
    ####
  ####
  for change in ('gap', 'duplicate', 'reverse', 'moved'):
    data = part.model_dump()
    zones = list(data['zones'])
    if change == 'gap':
      zones.pop(-2)
    elif change == 'duplicate':
      zones.append({**zones[0], 'zone_id': 'another-id'})
    elif change == 'reverse':
      zones[-1]['polygon_xr_m'] = zones[-1]['polygon_xr_m'][::-1]
    else:
      top, axis, end = zones[-1]['polygon_xr_m']
      zones[-1]['polygon_xr_m'] = top, (axis[0]+1e-9, axis[1]), end
    ####
    with pytest.raises(ValueError, match='partition|orientation'):
      RegionPartition.model_validate({**data, 'zones': zones})
    ####
  ####
####


def test_command_and_viewer_agree_inside_original_terminal_gap(tmp_path):
  from exhaust_plume.products.visual_cli import main

  fixture = coverage.ROOT / 'fixtures/products/visual_regions_v1.json'
  assert main(['--partition', '--config', str(fixture), '--output-dir', str(tmp_path), '--sample-xr', '2.3', '0.1']) == 0
  entry, part = next((e, p) for e, p in _partitions() if p.case_id == 'T2-A2-G2-under')
  assert entry['partition'] == json.loads((tmp_path / 'visual_partition.json').read_bytes())
  witness = json.loads((tmp_path / 'visual_partition_case.json').read_bytes())
  assert witness['sample']['zone']['zone_id'] == 'cell-1-zone-6'
  assert witness['sample']['zone'] == part.sample(2.3, 0.1).model_dump(mode='json')
  # A point in the old double-covered sliver now has just the upstream fan state.
  assert part.sample(2.30, 0.001) == part.zones[4]
####


def test_partition_does_not_repair_unrelated_defects_or_rebind_a_different_case():
  from exhaust_plume.contracts import AxisymmetricZoneFieldResult
  from exhaust_plume.products.region_partition import build_region_partition
  from scripts.coverage_probes import _exit

  entry = next(e for e in _region_cases() if e['case']['case_id'] == 'T2-A2-G2-under')
  case = next(c for _, c in study_cases() if c.case_id == entry['case']['case_id'])
  field = AxisymmetricZoneFieldResult.model_validate(entry['field'])
  state = _exit(case)
  different = case.model_copy(update={'ambient_pressure_Pa': case.ambient_pressure_Pa * 1.01})
  with pytest.raises(ValueError, match='does not match'):
    build_region_partition(different, state, field)
  ####
  for index, vertex, message in ((2, 1, 'off the descending edge'), (3, 0, 'Inconsistent upstream')):
    data = field.model_dump(mode='json')
    data['zones'][index]['polygon_xr_m'][vertex][1] += 1e-5
    with pytest.raises(ValueError, match=message):
      build_region_partition(case, state, AxisymmetricZoneFieldResult.model_validate(data))
    ####
  ####
####


def test_swept_maps_bind_each_matched_exit_twice_without_changing_shock_evidence():
  from exhaust_plume.products.washed_regions import WashedPartition
  from scripts.coverage_washed import matched_case

  inputs = json.loads((coverage.COVERAGE / 'washed_inputs_v1.json').read_bytes())
  html = (coverage.COVERAGE / 'washed.html').read_text(encoding='utf-8')
  data = json.loads(html.split('id="cases" type="application/json">', 1)[1].split('</script>', 1)[0])
  maps = {item['case_id']: WashedPartition.model_validate(item) for item in data}
  assert len(data) == len(maps) == 58 and maps.keys() == inputs.keys()
  rows = _csv('washed_regions_v1.csv')
  assert Counter(row['case_id'] for row in rows) == {k: len(v.zones) for k, v in maps.items()}
  groups = {r['id']: r for r in _csv('matrix_v1.csv') if int(r['bulk_outputs'])}
  assert set(groups) == {shape+'.round.lower.matched.perfect.steady' for shape in ('straight', 'curved')}
  assert all(g['bulk'] == 'Unique' and int(g['bulk_outputs']) == 27 and int(g['bulk_zones']) == 891 for g in groups.values())
  assert Counter(row['group'] for row in rows) == {'': 324, **dict.fromkeys(groups, 891)}
  exits = {p['case_id'] for p in _csv('probes_v1.csv') if p['regime'] == 'matched'}
  assert {row['exit_case_id'] for row in rows if row['group']} == exits
  for key in exits:
    still, wind = (maps[key+suffix] for suffix in ('-still', '-wind'))
    assert inputs[still.case_id]['source'] == inputs[wind.case_id]['source']
    assert len(still.zones) == len(wind.zones) == 33
    for a, b in zip(still.zones, wind.zones, strict=True):
      assert a.position_m[1:] == (0., 0.)
      assert a.mass_flow_kgps == pytest.approx(b.mass_flow_kgps)
      assert a.static_pressure_Pa == b.static_pressure_Pa
      assert b.exhaust_mass_fraction*b.mass_flow_kgps == pytest.approx(wind.zones[0].mass_flow_kgps)
    ####
    assert wind.zones[-1].position_m[1] > 0.
    assert wind.zones[-1].velocity_mps[1] == pytest.approx(25.)
  ####
  # Neither a failed pressure study nor an off-design exit may silently enter this lane.
  with pytest.raises(ValueError, match='matched'):
    matched_case(default_validity_cases()[0], crosswind_mps=50.)
  ####
  for a, b in zip(maps['crosswind-positive-y'].zones, maps['crosswind-negative-y'].zones, strict=True):
    assert a.position_m == pytest.approx((b.position_m[0], -b.position_m[1], b.position_m[2]))
    assert a.static_temperature_K == pytest.approx(b.static_temperature_K)
  ####
####


def test_train_handoff_uses_the_display_disk_and_keeps_the_basic_cell_limit():
  from math import sqrt

  rows = _csv('train_handoffs_v1.csv')
  maps = {c['point']['case_id']: c for c in _region_cases() if c['partition']}
  assert len(rows) == len(maps) == 87
  assert {r['case_id'] for r in rows} == set(maps)
  for row in rows:
    assert all(row[f'basic_cells_at_cap_{n}'] == '1' for n in (1, 3, 64))
    assert row['train_stop'] == 'model-validity-exceeded' and row['train_cells'] == '0'
    entry = maps[row['case_id']]
    zones = entry['partition']['zones']
    # Independent mass flux per unit pi using rho*u = M*sqrt(gamma*rho*p).
    def mass(z):
      radius = z['polygon_xr_m'][0][1]
      return z['mach'] * sqrt(z['density_kgpm3'] * z['static_pressure_Pa']) * radius**2
    ####
    ratio = mass(zones[-1]) / mass(zones[0])
    assert float(row['mass_out_in']) == pytest.approx(ratio, rel=1.e-9)
    assert float(row['energy_out_in']) == pytest.approx(ratio, rel=1.e-9)
    assert 0 < float(row['stagnation_pressure_out_in']) < 1
    assert float(row['axial_thrust_out_in']) > 0
    assert abs(ratio - 1) > .01
  ####
####


def test_train_sensitivity_separates_pressure_decay_from_sonic_and_safety_stops():
  rows = _csv('train_cutoffs_v1.csv')
  assert [(float(r['pressure_tolerance']), int(r['max_cells']), int(r['cells']), r['stop']) for r in rows] == [
    (.01, 3, 3, 'max-cell-limit'),
    (.005, 128, 24, 'core-became-subsonic'),
    (.01, 128, 24, 'core-became-subsonic'),
    (.02, 128, 15, 'pressure-oscillation-decayed'),
    (.05, 128, 8, 'pressure-oscillation-decayed'),
  ]
  assert all(r['claim_status'] == 'not_accepted' and r['persistence_cells'] == '2' for r in rows)
  for row in rows:
    if row['stop'] == 'pressure-oscillation-decayed':
      tolerance = float(row['pressure_tolerance'])
      assert max(float(row['last_amplitude_ratio']), abs(float(row['last_mean_residual']))) <= tolerance
    ####
  ####
####


def test_train_march_reuses_sections_and_keeps_pressure_decay_separate_from_limits():
  from math import sinh

  points = {r['case_id']: r for r in _csv('probes_v1.csv') if r['partition'] == 'unique'}
  page = (coverage.COVERAGE / 'train.html').read_text(encoding='utf-8')
  data = json.loads(page.split('id="train-data">')[1].split('</script>')[0])
  assert {r['case_id'] for r in data['cases']} == points.keys()
  assert all(0 < 1 + .01*sinh(p['pressure'][0]) < 1 for p in data['plots'])
  runs = _csv('train_march_v1.csv')
  cycles = _csv('train_cycles_v1.csv')
  groups = _csv('matrix_v1.csv')
  assert {r['case_id'] for r in runs} == points.keys() and len(runs) == 87
  assert sum(int(g['march_attempts']) for g in groups) == len(runs)
  assert sum(int(g['march_outputs']) for g in groups) == 75
  assert sum(int(g['march_cells']) for g in groups) == len(cycles) == 1119
  assert sum(int(r['handoffs']) for r in runs) == 1044
  assert sum(r['stop'] != r['coarse_stop'] for r in runs) == 3
  assert all(g['shape'] == 'straight' for g in groups if int(g['march_attempts']))
  for run in runs:
    key = run['case_id']
    assert run['group'] == points[key]['group'] and run['production_allowed'] == 'no'
    assert max(float(run[k+'_error_bound']) for k in ('mass', 'thrust', 'energy')) <= 1.e-12
    history = [c for c in cycles if c['case_id'] == key]
    assert len(history) == int(run['cells'])
    if run['stop'] == 'axial-sonic-limit':
      assert not history and not run['shock_train_end_x_m'] and not run['shock_train_end_over_D']
      assert float(run['last_station_x_m']) > 0.
      continue
    ####
    assert run['stop'] == 'pressure-oscillation-decayed'
    assert run['shock_train_end_x_m'] == history[-1]['end_x_m'] == run['last_station_x_m']
    assert int(history[-1]['end_station']) == int(run['stations'])-1
    count = 0
    for i, c in enumerate(history):
      assert int(c['index']) == i+1
      assert float(c['minimum_axial_mach']) > 1.001
      assert float(c['outlet_total_pressure_Pa']) <= float(c['inlet_total_pressure_Pa'])
      if i:
        prev = history[i-1]
        assert prev['end_station'] == c['start_station'] and prev['end_x_m'] == c['start_x_m']
        assert prev['outlet_total_pressure_Pa'] == c['inlet_total_pressure_Pa']
      ####
      for quantity in ('mass_flow_kgps', 'axial_thrust_N', 'energy_flow_W'):
        assert float(c['outlet_'+quantity]) == pytest.approx(float(run['inlet_'+quantity]), rel=1.e-7)
      ####
      count = count+1 if float(c['peak_departure_ratio']) <= float(run['pressure_tolerance']) else 0
      assert count == int(c['weak_count'])
      assert (count == int(run['persistence_cells'])) == (i == len(history)-1)
    ####
  ####
####


def test_train_controls_disclose_grid_and_relaxation_sensitivity():
  controls = _csv('train_sensitivity_v1.csv')
  assert [float(r['radial_relaxation']) for r in controls] == [0., .125, .25, .5]
  assert controls[0]['stop'] == 'max-cell-limit' and not controls[0]['shock_train_end_x_m']
  assert float(controls[0]['last_peak_departure']) > .01
  assert [int(r['cells']) for r in controls] == [32, 26, 14, 9]
  grid = _csv('train_refinement_v1.csv')
  assert len(grid) == 12
  for case_id, numbers in [('T2-A2-G2-under', [14, 14, 15, 15]), ('T1-A1-G2-P1', [17, 0, 0, 0]), ('T1-A2-G3-P2', [12, 14, 14, 14])]:
    cases = [r for r in grid if r['case_id'] == case_id]
    assert [int(r['rings']) for r in cases] == [32, 64, 96, 128]
    assert [int(r['cells']) for r in cases] == numbers
    assert cases[-1]['stop'] == cases[-2]['stop']
  ####
####


def test_full_operating_points_pair_still_and_wind_across_geometry_and_altitude():
  from scripts.coverage_full import ALTITUDES_KM, PRESSURE_RATIOS

  runs = _csv('full_plumes_v1.csv')
  by_id = {r['case_id']: r for r in runs}
  assert len(runs) == len(by_id) == 1871
  assert Counter(r['suite'] for r in runs) == {'original': 432, 'contour': 448, 'altitude': 504, 'reservoir': 432, 'vacuum': 55}
  original = {c.case_id for _, c in study_cases()}
  assert {r['source_id'] for r in runs if r['suite'] == 'original'} == original
  groups = {r['id']: r for r in _csv('matrix_v1.csv') if int(r['full_attempts'])}
  assert len(groups) == 94
  assert Counter(r['group'] for r in runs) == {k: int(g['full_attempts']) for k, g in groups.items()}
  for key, g in groups.items():
    assert by_id[g['full_example']]['group'] == key
    assert sum(int(g[k]) for k in ('full_bulk', 'full_windows', 'full_outputs', 'full_rejected')) == int(g['full_attempts'])
    assert g['external_visual'] == 'Open'
  ####
  alt = [r for r in runs if r['suite'] == 'altitude']
  assert {int(r['geopotential_altitude_km']) for r in alt} == set(ALTITUDES_KM)
  assert {(float(r['throat_m2']), float(r['reservoir_K']), float(r['gamma'])) for r in alt} == {(.01, 800., 1.4)}
  for h in ALTITUDES_KM:
    at = [r for r in alt if int(r['geopotential_altitude_km']) == h and r['shape'] == 'straight']
    assert len({(r['nozzle'], r['area_ratio'], r['lip_angle_deg']) for r in at}) == 21
    assert len({float(r['area_ratio']) for r in at}) == 9
    assert {4., 9., 25., 64.} <= {float(r['area_ratio']) for r in at}
    assert {1., 1.36, 1.63, 2., 2.22} == {float(r['design_mach']) for r in at if float(r['area_ratio']) < 4.}
    assert len({(r['ambient_Pa'], r['ambient_K']) for r in at}) == 1
  ####
  power = [r for r in runs if r['suite'] == 'reservoir']
  assert {float(r['reservoir_to_ambient_ratio']) for r in power} == set(PRESSURE_RATIOS)
  assert {float(r['ambient_Pa']) for r in power} == {101325.}
  assert {float(r['ambient_K']) for r in power} == {300.}
  assert {r['discharge'] for r in power} == {'unchoked', 'internal-shock', 'supersonic', 'sonic'}
  assert len({r['source_id'] for r in runs}) == 855
  assert Counter(float(r['crosswind_mps']) for r in power if r['route'] == 'rejected') == {5.: 4, 50.: 21}
  assert Counter(float(r['crosswind_mps']) for r in power) == {0.: 108, 1.: 108, 5.: 108, 50.: 108}
  for row in runs:
    still = by_id[row['source_id']+'-still']
    assert float(still['crosswind_mps']) == float(still['crosswind_drift_m']) == 0.
    if not float(row['ambient_Pa']):
      assert not row['ambient_knudsen'] and row['route'] == 'free'
      assert row['source_id']+'-wind' not in by_id
      continue
    ####
    wind = by_id[row['source_id']+'-wind']
    assert float(wind['crosswind_mps']) == 50.
    if row['suite'] == 'reservoir':
      light = by_id[row['source_id']+'-light']
      breeze = by_id[row['source_id']+'-breeze']
      assert float(light['crosswind_mps']) == 1. and float(breeze['crosswind_mps']) == 5.
      assert light['route'] == still['route'] and float(light['crosswind_drift_m']) > 0.
      if breeze['route'] == 'rejected':
        assert float(breeze['area_ratio']) == 64. and wind['route'] == 'rejected'
      else:
        assert breeze['route'] == still['route'] and float(breeze['crosswind_drift_m']) > 0.
      ####
    ####
    for key in ('exit_mass_flow_kgps', 'exit_temperature_K', 'net_thrust_N', 'ambient_Pa', 'ambient_K', 'discharge'):
      assert row[key] == still[key]
    ####
    if wind['route'] == 'rejected':
      assert still['route'] == 'subsonic' and still['discharge'] == 'internal-shock'
      assert wind['suite'] == 'reservoir' and wind['extent_status'] == 'unresolved-sweep'
      assert wind['wind_coupled'] == 'False'
      continue
    ####
    for key in ('route', 'train_status', 'complete_cells', *(f'stop_{grid}' for grid in PRESSURE_KEYS)):
      assert wind[key] == still[key]
    ####
    coupled = wind['wind_coupled'] == 'True'
    assert (float(wind['crosswind_drift_m']) > 0) == coupled == (row['route'] != 'free')
  ####
####


def test_full_endpoints_require_mixing_and_wave_claims_require_every_grid():
  runs = _csv('full_plumes_v1.csv')
  assert Counter(r['route'] for r in runs) == {
    'train': 436, 'matched': 70, 'subsonic': 223, 'bulk': 850, 'free': 267, 'rejected': 25,
  }
  grids = PRESSURE_KEYS
  assert grids == (32, 64, 96, 128, 192, '192_half', 256)
  reached = 'pressure-oscillation-decayed'
  assert sum(r['train_status'] == 'grid-disagreement' for r in runs) == 312
  assert sum(r['train_status'] == 'axial-sonic-limit' for r in runs) == 460
  assert sum(r['train_status'] == 'sonic-exit' for r in runs) == 78
  assert sum(bool(r['plume_end_m']) for r in runs) == 1579
  assert sum(len({r[f'cells_{n}'] for n in grids}) > 1 for r in runs if r['route'] == 'train') == 364
  assert sum(r['cells_192'] == r['cells_256'] for r in runs if r['route'] == 'train') == 396
  assert sum(int(r['complete_cells']) for r in runs if r['route'] == 'train') == 7248
  first_three = [r for r in runs if all(r[f'stop_{n}'] == reached for n in grids[:3])]
  withheld = [r for r in first_three if r['route'] != 'train']
  assert len(first_three) == 566 and len(withheld) == 130
  first_five = [r for r in first_three if all(r[f'stop_{n}'] == reached for n in FULL_GRIDS)]
  assert len(first_five) == 466 and sum(r['route'] == 'bulk' for r in first_five) == 30
  lost = next(r for r in first_five if r['case_id'] == 'T2-A2-G3-P3-still')
  assert [int(lost[f'cells_{n}']) for n in grids] == [20]*6+[0]
  assert lost['stop_256'] == 'axial-sonic-limit' and not lost['shock_end_m']
  assert all(r['train_status'] == 'grid-disagreement' and r['route'] == 'bulk' for r in withheld)
  at_30 = next(r for r in withheld if r['case_id'] == 'alt-round-30km-wind')
  assert [int(at_30[f'cells_{n}']) for n in grids] == [19, 20, 20, 0, 0, 0, 0]
  assert all(at_30[f'stop_{n}'] == 'axial-sonic-limit' for n in grids[3:])
  for r in runs:
    assert r['production_allowed'] == 'no'
    launched = r['train_status'] in (reached, 'grid-disagreement', 'axial-sonic-limit')
    for n in grids:
      assert bool(r[f'stop_{n}']) == launched
      if launched:
        assert float(r[f'min_axial_mach_{n}']) > 1.
        assert 0 < float(r[f'flux_error_bound_{n}']) <= 1.e-7
        assert bool(r[f'candidate_shock_end_{n}_m']) == (r[f'stop_{n}'] == reached)
        assert int(r[f'rejected_steps_{n}']) >= 0
      ####
    ####
    if r['route'] == 'train':
      counts = [int(r[f'cells_{n}']) for n in grids]
      ends = [float(r[f'candidate_shock_end_{n}_m']) for n in grids]
      assert int(r['decay_minimum_cells']) == min(counts)
      assert int(r['decay_maximum_cells']) == max(counts)
      assert float(r['decay_earliest_m']) == min(ends)
      assert float(r['decay_latest_m']) == max(ends)
      expected = (max(ends)-min(ends))/float(r['shock_end_m'])
      assert float(r['decay_relative_span']) == pytest.approx(expected, abs=2.e-7)
    else:
      assert not any(r['decay_'+key] for key in ('minimum_cells', 'maximum_cells', 'earliest_m', 'latest_m', 'relative_span'))
    ####
    if r['route'] == 'rejected':
      assert int(r['stations']) == int(r['regions']) == 0
      assert not any(r[k] for k in ('complete_cells', 'retained_length_m', 'plume_end_m', 'shock_end_m',
                                    'min_temperature_K', 'relative_error_bound', 'axial_m', 'volume_m3'))
      continue
    ####
    if float(r['area_ratio']) == 1.:
      assert float(r['design_mach']) == 1. and r['discharge'] in ('unchoked', 'sonic')
      assert r['route'] != 'train' and not r['stop_64']
      if r['route'] == 'bulk':
        assert r['train_status'] == 'sonic-exit' and float(r['exit_mach']) == 1.
      ####
    ####
    for fraction in ('90pct', '99pct'):
      width = float(r['max_diameter_carrying_'+fraction+'_m'])
      assert 0 < float(r['tip_diameter_carrying_'+fraction+'_m']) <= width <= float(r['max_diameter_m'])
    ####
    assert float(r['max_diameter_carrying_90pct_m']) < float(r['max_diameter_carrying_99pct_m'])
    assert 0 < float(r['relative_error_bound']) <= 1.e-7 and 0 <= float(r['max_curvature_radius']) < 1
    assert float(r['x_max_m']) >= float(r['axial_m']) > 0 and float(r['y_max_m']) >= float(r['crosswind_drift_m']) >= 0
    assert float(r['z_max_m'])-float(r['z_min_m']) == pytest.approx(float(r['max_diameter_m']), rel=1.e-6)
    for key in ('temperature_K', 'pressure_Pa', 'density_kgpm3', 'mach', 'speed_mps', 'exhaust_fraction'):
      assert 0 < float(r['min_'+key]) <= float(r['max_'+key])
    ####
    if r['route'] == 'train':
      assert all(r[f'stop_{n}'] == 'pressure-oscillation-decayed' and r[f'candidate_shock_end_{n}_m'] for n in grids)
      assert r['complete_cells'] == r['cells_64'] and int(r['complete_cells']) >= 2
      assert float(r['shock_end_m']) == pytest.approx(float(r['candidate_shock_end_64_m']), rel=1.e-6)
      assert 0 < float(r['shock_end_m']) < float(r['plume_end_m'])
    elif r['route'] in ('subsonic', 'matched'):
      assert r['complete_cells'] == '0' and float(r['shock_end_m']) == 0.
    else:
      assert not r['complete_cells'] and not r['shock_end_m']
    ####
    if r['route'] == 'free':
      assert not any(r[k] for k in ('plume_end_m', 'exhaust_m', 'thermal_and_speed_m', 'length_at_1pct_m'))
      assert r['extent_status'] in ('ambient-pressure', 'density-window', 'jet-knudsen-limit')
      continue
    ####
    assert r['extent_status'] == 'mixed-to-thresholds'
    assert r['threshold_scope'] == 'all-rings' and r['mixing_profile'] == 'radial'
    assert float(r['final_max_temperature_difference_K']) <= 10.
    assert float(r['final_max_relative_speed_mps']) <= 20.
    assert float(r['final_max_exhaust_fraction']) <= .01
    end = float(r['plume_end_m'])
    assert 0 < float(r['length_at_10pct_m']) < float(r['length_at_5pct_m']) < float(r['length_at_1pct_m']) < end
    assert end == float(r['retained_length_m']) == max(float(r[k]) for k in ('exhaust_m', 'temperature_m', 'relative_speed_m'))
    assert float(r['thermal_and_speed_m']) == max(float(r['temperature_m']), float(r['relative_speed_m']))
  ####
####


def test_full_viewer_contains_reproducible_inputs_for_every_csv_entry():
  from exhaust_plume.contracts import canonical_digest
  from exhaust_plume.products.full_regions import FullPlumeCase

  from exhaust_plume.products._visual_full import inventory_rows

  html = (coverage.COVERAGE / 'full.html').read_text(encoding='utf-8')
  data = json.loads(html.split('<script id="full-data" type="application/json">')[1].split('</script>')[0])
  rows = {r['case_id']: r for r in _csv('full_plumes_v1.csv')}
  assert len(data['cases']) == len(rows)
  exported = [part for entry in data['cases'] for part in inventory_rows(entry)]
  assert coverage.csv_text(exported) == (coverage.COVERAGE / 'full_regions_v1.csv').read_text(encoding='utf-8')
  assert sum(part['part'] == 'retained' for part in exported) == 1846
  for entry in data['cases']:
    case = FullPlumeCase.model_validate_json(json.dumps(entry['config']), strict=True)
    row = rows.pop(case.case_id)
    assert row['source_digest_sha256'] == entry['source_digest_sha256'] == canonical_digest(case)
    assert entry['case_id'] == case.case_id and entry['group'] == row['group']
    assert not entry['production_claim_allowed']
    expected_grids = (*CHECK_RINGS, *PRESSURE_TRIALS) if row['stop_64'] else CHECK_RINGS
    assert case.march.rings == 64 and case.verification_rings == expected_grids
    assert case.march.max_steps == 75000
    if row['route'] == 'rejected':
      assert entry['plot'] is None and 'retained' not in entry and not entry['cells']
      assert 'inventory' not in entry
      continue
    ####
    assert bool(entry['decay_range']) == (row['route'] == 'train')
    for key, value in (entry['decay_range'] or {}).items():
      assert float(row['decay_'+key]) == value
    ####
    plot = data['plots'][entry['plot']]
    assert plot['geometry'] and plot['concentration']
    regions = entry['concentration_regions']
    parts = entry['inventory']
    total = parts[0]
    assert total['part'] == 'retained'
    assert total['volume_m3'] == entry['retained']['volume_m3']
    assert [p['cell'] for p in parts if p['part'] == 'cell'] == [c['index'] for c in entry['cells']]
    for category in (('band',), ('core', 'layer')):
      subset = [p for p in parts if p['part'] in category]
      for key in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
        assert sum(p[key] for p in subset) == pytest.approx(total[key], rel=2.e-7)
      ####
    ####
    for part in parts:
      assert 0. < part['exhaust_mass_kg'] <= part['gas_mass_kg']
      assert 0. <= part['start_m'] < part['end_m'] <= total['end_m']
      assert len(part['fields']) == 6
      assert all(lo <= mean <= hi for lo, mean, hi in part['fields'].values())
    ####
    minimum = {p['minimum']: p for p in parts if p['part'] == 'minimum'}
    assert [r['mass_fraction'] for r in regions] == [.5, .1, .05, .01]
    for region in regions:
      part = minimum[region['mass_fraction']]
      assert part['volume_m3'] == pytest.approx(region['volume_m3'], rel=2.e-7)
      assert part['end_m'] == region['last_arc_m']
      assert part['maximum_diameter_m'] == region['maximum_diameter_m']
      label = f"at_least_{100*region['mass_fraction']:g}pct"
      assert region['maximum_diameter_m'] == float(row[f'max_diameter_{label}_m'])
      assert region['volume_m3'] == float(row[f'volume_{label}_m3'])
      assert region['last_arc_m'] == float(row[f'last_retained_{label}_m'])
      assert region['widest_at_m'] == float(row[f'widest_{label}_at_m'])
      assert region['touches_last_section'] == (row[f'{label}_touches_last_section'] == 'True')
    ####
    assert bool(entry['wind_control']) == bool(row['control_stop'])
    for key, value in (entry['wind_control'] or {}).items():
      if isinstance(value, (int, float)):
        assert float(row['control_'+key]) == value
      else:
        assert row['control_'+key] == (value or '')
      ####
    ####
    if entry['cells']:
      assert len(entry['cells']) == entry['wave_count']
      assert entry['cells'][-1]['end_m'] == entry['shock_end_m']
      assert entry['cells'][-1]['weak_count'] == case.march.persistence_cells
      for a, b in zip(entry['cells'], entry['cells'][1:], strict=False):
        assert a['end_station'] == b['start_station'] and a['end_m'] == b['start_m']
      ####
    ####
  ####
  assert not rows
####


def test_full_sensitivity_keeps_core_and_mixing_stops_distinct():
  controls = _csv('full_sensitivity_v1.csv')
  assert len(controls) == 29 and all(r['production_allowed'] == 'no' for r in controls)
  assert [int(r['value']) for r in controls if r['changed_parameter'] == 'nodes'] == [16, 64, 128]
  assert [int(r['value']) for r in controls if r['changed_parameter'] == 'tail_stations'] == [641, 1281]
  for control in controls:
    assert 0 < float(control['volume_at_least_1pct_m3']) <= float(control['volume_m3'])
  ####
  mix = [r for r in controls if r['changed_parameter'] == 'crossflow_coefficient']
  assert [float(r['value']) for r in mix] == [.15, .3, .6, 1.5]
  assert float(mix[0]['plume_end_m']) > 3*float(mix[2]['plume_end_m'])
  assert float(mix[1]['plume_end_m']) == pytest.approx(491.1732)
  traces = [r for r in controls if r['changed_parameter'] == 'radial_relaxation']
  assert [r['cells'] for r in traces] == ['26', '9']
  assert traces[0]['plume_end_m'] == traces[1]['plume_end_m']
  assert {'exhaust', 'relative-speed', 'temperature'} == {r['extent_driver'] for r in controls}
####


def test_wind_controls_cover_every_coupled_endpoint_and_preserve_earlier_reference():
  runs = _csv('full_plumes_v1.csv')
  assert sum(bool(r['control_stop']) for r in runs) == 885
  for row in runs:
    assert float(row['crossflow_coefficient']) == 1.
    if not (row['wind_coupled'] == 'True' and row['plume_end_m']):
      assert all(not v for k, v in row.items() if k.startswith('control_'))
      continue
    ####
    assert float(row['control_coefficient']) == .3
    assert row['control_stop'] == 'mixed-to-thresholds'
    assert float(row['control_relative_error_bound']) <= 1.e-7
    for quantity in ('axial_m', 'crosswind_drift_m', 'max_diameter_m', 'volume_m3'):
      assert float(row['control_'+quantity]) > 0.
    ####
    assert float(row['control_plume_end_m']) > float(row['plume_end_m'])
    if row['route'] == 'train':
      assert float(row['control_shock_end_m']) > float(row['shock_end_m'])
    ####
  ####
  example = next(r for r in runs if r['case_id'] == 'T2-A2-G2-under-wind')
  assert float(example['plume_end_m']) == pytest.approx(156.97934)
  assert float(example['control_plume_end_m']) == pytest.approx(491.1732)
  reference = next(r for r in _csv('full_sensitivity_v1.csv') if r['changed_parameter'] == 'crossflow_coefficient' and float(r['value']) == .3)
  for key in ('shock_end_m', 'plume_end_m', 'axial_m', 'crosswind_drift_m', 'max_diameter_m', 'volume_m3'):
    assert example['control_'+key] == reference[key]
  ####
####


def test_local_exhaust_regions_nest_and_stay_inside_each_retained_plume():
  for row in _csv('full_plumes_v1.csv'):
    if row['route'] == 'rejected':
      assert not any(v for k, v in row.items() if 'at_least_' in k)
      continue
    ####
    for prefix, unit, outer in [('volume', 'm3', 'volume_m3'), ('max_diameter', 'm', 'max_diameter_m'),
                                ('last_retained', 'm', 'retained_length_m')]:
      series = [float(row[f'{prefix}_at_least_{q}pct_{unit}']) for q in (50, 10, 5, 1)]
      assert series == sorted(series) and 0 < series[0] <= series[-1] <= float(row[outer])
      if row['route'] == 'free':
        assert set(series) == {float(row[outer])}
      ####
    ####
    for q in (50, 10, 5, 1):
      assert 0 <= float(row[f'widest_at_least_{q}pct_at_m']) <= float(row[f'last_retained_at_least_{q}pct_m'])
    ####
    if row['plume_end_m']:
      assert float(row['last_retained_at_least_1pct_m']) == float(row['exhaust_m'])
    ####
  ####
####
