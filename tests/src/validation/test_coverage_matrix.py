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
