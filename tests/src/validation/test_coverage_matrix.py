"""Reproduce the operating-envelope roadmap and guard its claim boundaries."""

from __future__ import annotations

from collections import Counter
import csv
from itertools import product
import json

import pytest

from exhaust_plume import default_validity_cases
from scripts import coverage_matrix as coverage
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
