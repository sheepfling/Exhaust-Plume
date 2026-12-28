"""Completed turns must stand on their own beside the shorter forward model."""

from collections import Counter, defaultdict
import csv
import json

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts import coverage_turnback as turn, validate_turnback as layers


def _records(path):
  with path.open(encoding='utf-8', newline='') as handle:
    return list(csv.DictReader(handle))
  ####
####


def _by_input(path):
  data = defaultdict(list)
  for record in _records(path):
    data[record['input_sha256']].append(record)
  ####
  return data
####


def test_viewer_contains_one_result_or_reason_for_each_oblique_flow():
  raw = turn.OUTPUT.read_text(encoding='utf-8').split('id="payload">', 1)[1].split('</script>', 1)[0]
  viewer = json.loads(raw)
  assert viewer['speeds'] == list(turn.SPEEDS) and viewer['cross'] == 50.
  assert len(viewer['cases']) == 441
  results = _records(turn.CASES)
  records = {(r['setting'], float(r['opposing_mps'])): r for r in results}
  assert len(results) == len(records) == 1764
  counts, held = Counter(), Counter()
  closed, complete, later, returning = 0, 0, 0, 0
  for key, series in viewer['cases'].items():
    base = FullPlumeCase.model_validate_json(json.dumps(series['input']), strict=True) if series['input'] else None
    for speed, (before, field) in zip(turn.SPEEDS, series['pairs'], strict=True):
      row = field['case']
      ref = before['case']
      stated = records.pop((key, speed))
      assert all(v == ('' if row.get(k) is None else str(row[k])) for k, v in stated.items())
      assert row['axial_mps'] == ref['axial_mps'] == -speed
      assert row['crosswind_mps'] == ref['crosswind_mps'] == 50.
      assert row['production_claim_allowed'] is False and row['oblique_turn'] is True
      assert row['forward_status'] == ref['status']
      assert row['forward_path_m'] == ref.get('retained_m')
      if base is None:
        assert row['status'] == ref['status'] and row['status'] in ('vacuum', 'expansion-only')
        assert set(field) == {'case'}
        continue
      ####
      case = turn.configuration(base, speed)
      assert canonical_digest(base) == row['parent_sha256']
      assert canonical_digest(case) == row['input_sha256'] != ref['input_sha256']
      assert case.still_case() == base
      if row['status'] != 'mixed-to-thresholds':
        held[speed, row['status']] += 1
        assert set(field) == {'case'}
        assert not any(row.get(k) for k in ('turn_m', 'retained_m', 'ten_end_m', 'final_length_m', 'shock_end_m'))
        continue
      ####
      counts[speed] += 1
      assert row['axial_reversal'] and row['turn_reached'] and not row['recirculation_resolved']
      assert row['maximum_center_at_m'] == row['turn_m'] < row['final_length_m']
      assert row['final_center_x_m'] < row['maximum_center_x_m'] <= row['maximum_edge_x_m']
      assert row['minimum_edge_x_m'] <= row['final_center_x_m']
      assert row['final_length_m'] == max(row[k+'_end_m'] for k in ('temperature', 'speed', 'exhaust'))
      assert row['terminal_relative_speed_mps'] <= 20. and row['terminal_temperature_excess_K'] <= 10.
      assert 0. < row['terminal_ring_fraction'] <= row['peak_terminal_fraction'] == .01
      if ref['ten_open']:
        complete += 1
        assert row['ten_end_m'] > ref['retained_m']
      else:
        closed += 1
        assert row['ten_end_m'] == ref['ten_end_m']
      ####
      later += row['ten_end_m'] > row['turn_m']
      returning += row['final_center_x_m'] < 0.
    ####
  ####
  assert not records and counts == {10.: 361, 25.: 357}
  assert (closed, complete, later, returning) == (603, 115, 9, 377)
  assert held == {(10., 'section-overlap'): 8, (25., 'section-overlap'): 12, (50., 'section-overlap'): 369,
                  (100., 'section-overlap'): 335, (100., 'reverse-ring-risk'): 12, (100., 'turn-before-transfer'): 22}
####


def test_turn_fields_preserve_both_partitions_and_every_pressure_handoff():
  regions, jumps, trials = (_by_input(p) for p in (turn.REGIONS, turn.FACES, turn.TRIALS))
  assert len(regions) == 718 and len(jumps) == len(trials) == 98
  assert sum(map(len, jumps.values())) == 1652
  for row in _records(turn.CASES):
    if not row['final_length_m']:
      continue
    ####
    key = row['input_sha256']
    items = regions.pop(key)
    assert all(p['case_id'] == row['case_id'] and p['setting'] == row['setting'] for p in items)
    field, = [p for p in items if p['part'] == 'retained']
    assert field['end_m'] == row['final_length_m']
    for quantity in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'total_enthalpy_J', 'internal_plus_kinetic_energy_J'):
      expected = float(field[quantity])
      for parts in (('band',), ('core', 'layer')):
        assert sum(float(p[quantity]) for p in items if p['part'] in parts) == pytest.approx(expected, rel=2.e-6)
      ####
    ####
    for name in ('mass', 'exhaust', 'energy', 'momentum', 'gas'):
      assert float(row[name+'_error_bound']) <= 1.e-8
    ####
    if row['pressure'] != 'train':
      assert not row['handoff_error_bound']
      assert row['shock_end_m'] == ('' if row['pressure'] == 'bulk' else '0.0')
      assert key not in jumps and key not in trials
      continue
    ####
    assert float(row['handoff_error_bound']) <= 1.e-8
    cells, tests = jumps.pop(key), trials.pop(key)
    assert len(tests) == 10 and all(t['beyond_forward_limit'] == 'False' for t in tests)
    assert min(float(t['axial_decay_m']) for t in tests) == float(row['decay_earliest_m'])
    assert max(float(t['axial_decay_m']) for t in tests) == float(row['decay_latest_m'])
    assert [c['weak_count'] for c in cells[-2:]] == ['1', '2']
    assert int(row['retained_cells']) == len(cells)
    assert cells[-1]['end_m'] == row['shock_end_m']
    assert float(row['shock_end_m']) <= float(row['core_transfer_m']) < float(row['turn_m'])
    for j, c in enumerate(cells):
      assert j+1 == int(c['cell'])
      assert all(float(c[k+'_error_bound']) <= 1.e-8 for k in ('mass', 'energy', 'exhaust', 'momentum'))
      if j:
        assert cells[j-1]['outlet_station'] == c['inlet_station']
        assert cells[j-1]['end_m'] == c['start_m']
        assert cells[j-1]['reference_outlet_total_pressure_Pa'] == c['reference_inlet_total_pressure_Pa']
      ####
    ####
  ####
  assert not regions and not jumps and not trials
####


def test_resolution_sweep_keeps_all_attempts_and_the_photographed_spray_separate():
  original = _by_input(turn.CASES)
  coverage = _records(layers.RESOLUTION)
  assert len(coverage) == 1476*3
  for record in coverage:
    assert record['production_claim_allowed'] == 'False'
    if int(record['nodes']) == 128:
      ref, = original.pop(record['input_sha256'])
      for k in ('setting', 'axial_mps', 'status', 'final_length_m', 'maximum_edge_x_m', 'turn_m'):
        assert ref[k] == record[k]
      ####
    ####
  ####
  assert set(original) == {''}
  for i in range(0, len(coverage), 3):
    lo, mid, hi = coverage[i:i+3]
    assert (lo['nodes'], mid['nodes'], hi['nodes']) == ('64', '128', '256')
    for field in ('setting', 'axial_mps', 'status', 'final_length_m', 'turn_m', 'ten_end_m'):
      assert lo[field] == mid[field] == hi[field]
    ####
    if mid['final_length_m']:
      for k in ('ten_width_m', 'maximum_diameter_m', 'maximum_edge_x_m', 'upwind_total_edge_m'):
        assert float(lo[k]) == pytest.approx(float(hi[k]), rel=2.e-5)
        assert float(mid[k]) == pytest.approx(float(hi[k]), rel=5.e-6)
      ####
    ####
  ####
  camera = _records(layers.CAMERA)
  assert len(camera) == 24 and all(r['production_claim_allowed'] == 'False' for r in camera)
  assert Counter(r['panel'] for r in camera if r['status'] == 'mixed-to-thresholds') == {'14a': 3, '14b': 3}
  for r in camera:
    assert bool(r['upwind_total_edge_D']) == (r['status'] == 'mixed-to-thresholds')
  ####
####
