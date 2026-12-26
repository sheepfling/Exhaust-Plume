"""Sizing ranges, replayable inputs and withheld full-plume regions."""

from __future__ import annotations

from collections import Counter
import csv
import json
from statistics import median

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase, design_exit, discharge
from exhaust_plume.products._visual_full import full_record, inventory_rows
from exhaust_plume.products.full_regions import solve_full_plume
from scripts.coverage_full import FIXTURE, _compute_batch, _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_resolution import LEVELS, METRICS, _batch, attach_checks
from scripts.coverage_sizes import COLUMNS, record_coverage, render_sizes, size_rows, size_summary, sizes


def _payload(text):
  return json.loads(text.split('<script type="application/json" id="sizes-data">', 1)[1].split('</script>', 1)[0])
####


def test_small_guide_replays_real_regions_and_keeps_launch_windows_out_of_ranges():
  case = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  fixed = case.with_conditions(ambient_pressure_Pa=design_exit(case).static_pressure_Pa)
  empty = case.with_conditions(ambient_pressure_Pa=0., crosswind_mps=(0., 0.))
  inputs, records, _, _ = _compute_batch([('original', None, fixed), ('vacuum', None, empty)])
  work = [(FullPlumeCase.model_validate_json(json.dumps(c['config']), strict=True), c['source_digest_sha256'], c['route'])
          for c in records if c['route'] != 'free']
  attach_checks(records, csv_text(_batch([work])))
  guide = sizes(inputs, records)
  assert _payload(render_sizes(guide))['cases'] == guide
  assert len(list(size_rows(guide))) == len(LEVELS)*2+1
  for item in guide:
    chosen = FullPlumeCase.model_validate_json(json.dumps(item['input']), strict=True)
    assert item['input_digest_sha256'] == canonical_digest(chosen)
    flow = solve_full_plume(chosen)
    assert item['exit_speed_mps'] == _round(flow.core.source.speed_mps)
    if item['route'] == 'free':
      assert item['window_path_m'] == _round(float(flow.sections.arc_m[-1]))
      assert item['window_width_m'] > 0. and item['status'] == 'window' and item['regions'] == []
      continue
    ####
    assert item['grid_family'] == 'aligned'
    assert chosen.profile.nodes == 128 and chosen.profile.concentration_edges == LEVELS[1:]
    assert chosen.tail_stations == 1281 and flow.audit.maximum_error < 1.e-7
    expected = [p for p in inventory_rows(full_record(flow)) if p['part'] in ('minimum', 'retained')]
    for v, p in zip(item['regions'], expected, strict=True):
      assert v[:len(METRICS)] == _round([p[k] for k in METRICS])
      assert v[COLUMNS.index('width_over_D')] == pytest.approx(v[1]/item['exit_diameter_m'])
    ####
  ####
  assert size_summary(guide) == size_summary(guide[:2])
  with pytest.raises(ValueError, match='Inconsistent discharge speed_mps'):
    sizes([dict(inputs[0], exit_speed_mps=None)], records[:1])
  ####
  records[0]['resolution'][-1] = None
  assert sizes(inputs, records)[0]['status'] == 'grid-dependent'
  with pytest.raises(ValueError, match='mismatch'):
    sizes(inputs[::-1], records)
  ####
  records[0]['config']['ambient_temperature_K'] += 1.
  with pytest.raises(ValueError, match='Stale'):
    sizes(inputs, records)
  ####
####


def test_all_guide_metrics_and_inputs_are_bound_to_their_own_primary_and_refinement():
  doc = _payload((COVERAGE/'sizes.html').read_text(encoding='utf-8'))
  assert doc['levels'] == list(LEVELS) and doc['columns'] == list(COLUMNS)
  cases = doc['cases']
  assert len(cases) == 2910
  assert Counter(r['status'] for r in cases) == {'modeled': 1966, 'window': 267, 'rejected': 677}
  assert Counter(r['route'] for r in cases) == {
    'train': 436, 'bulk': 902, 'matched': 70, 'subsonic': 558, 'free': 267, 'rejected': 677,
  }
  assert sum(bool(r['regions']) and not r['low_temperature_caution']
             and not r['uniform_atmosphere_caution'] for r in cases) == 1386
  assert csv_text(list(size_rows(cases))) == (COVERAGE/'plume_sizes_v1.csv').read_text(encoding='utf-8')
  primary, resolved = {}, {}
  for study, grids in (('full_plumes', 'size_checks'), ('additional_plumes', 'additional_size_checks')):
    with (COVERAGE/f'{study}_v1.csv').open(encoding='utf-8') as stream:
      for row in csv.DictReader(stream):
        assert row['case_id'] not in primary
        primary[row['case_id']] = row
      ####
    ####
    with (COVERAGE/f'{grids}_v1.csv').open(encoding='utf-8') as stream:
      for r in csv.DictReader(stream):
        if r['route'] != 'rejected' and r['grid_family'] == 'aligned' and r['rings'] == '128':
          resolved[r['case_id'], float(r['at_least'])] = r
        ####
      ####
    ####
  ####
  for r in cases:
    row = primary.pop(r['case_id'])
    assert row['source_digest_sha256'] == r['source_digest_sha256']
    assert row['route'] == r['route'] and r['production_allowed'] == 'no'
    assert row['source_id'] == r['source_id']
    if r['route'] == 'train':
      assert r['shock_end_m'] == float(row['shock_end_m']) > 0. and r['complete_cells'] > 1
    elif r['route'] in ('matched', 'subsonic'):
      assert r['shock_end_m'] == 0. and r['complete_cells'] == 0
    else:
      assert r['shock_end_m'] is None and r['complete_cells'] is None
    ####
    assert (r['window_width_m'] is not None) == (r['status'] == 'window')
    case = FullPlumeCase.model_validate_json(json.dumps(r['input']), strict=True)
    assert canonical_digest(case) == r['input_digest_sha256']
    src = discharge(case)
    for key, physical in {
      'design_speed_mps': src.design.velocity_mps, 'design_mach': src.design.mach,
      'design_temperature_K': src.design.static_temperature_K, 'design_pressure_Pa': src.design.static_pressure_Pa,
      'design_density_kgpm3': src.design.density_kgpm3, 'design_mass_flow_kgps': src.design.mass_flow_rate_kgps,
      'exit_mach': src.mach, 'exit_speed_mps': src.speed_mps, 'exit_density_kgpm3': src.density_kgpm3,
      'exit_mass_flow_kgps': src.mass_flow_kgps, 'exit_pressure_Pa': src.pressure_Pa,
      'exit_temperature_K': src.temperature_K, 'exit_energy_W': src.energy_W, 'net_thrust_N': src.thrust_N,
    }.items():
      assert float(row[key]) == r[key] == _round(physical) > 0.
    ####
    if r['status'] != 'modeled':
      assert r['input_digest_sha256'] == r['source_digest_sha256'] and r['regions'] == []
      continue
    ####
    for level, vector in zip(LEVELS, r['regions'], strict=True):
      ref = resolved.pop((r['case_id'], level))
      assert ref['trial_digest_sha256'] == r['input_digest_sha256']
      assert [float(ref[k]) for k in METRICS] == vector[:len(METRICS)]
      assert vector[COLUMNS.index('aligned_min_width_m')] <= vector[1] <= vector[COLUMNS.index('aligned_max_width_m')]
    ####
    assert r['regions'][0][COLUMNS.index('primary_end_m')] == float(row['plume_end_m'])
  ####
  # The 28 m/s sweep fails on the primary station grid. Keep the
  # isolated finer-grid result for diagnosis without granting a size.
  assert not primary
  assert set(resolved) == {('npr-round-1.25-w28', level) for level in LEVELS}
  plan = (COVERAGE.parent/'product_suite_master_plan_v1.md').read_text(encoding='utf-8')
  assert '\n'.join(size_summary(cases)) in plan
  paths = [r['regions'][0][0] for r in cases if r['regions'] and not r['crosswind_mps']]
  assert f'{median(paths):,.4g}' in plan
####


def test_supplementary_points_reproduce_the_independent_surveys_and_group_totals():
  def rows(name):
    with (COVERAGE/f'{name}_v1.csv').open(encoding='utf-8') as stream:
      return list(csv.DictReader(stream))
    ####
  ####

  extra = {r['case_id']: r for r in rows('additional_plumes')}
  turns = [r for r in rows('wind_limits') if r['in_main_study'] == 'False']
  assert len(turns) == 987
  for turn in turns:
    r = extra.pop(turn['case_id'])
    assert r['suite'] == 'turns'
    for key in ('route', 'turn_result', 'source_digest_sha256', 'plume_end_m', 'max_diameter_m'):
      assert r[key] == turn[key]
    ####
  ####
  assert len(extra) == 52
  variants = [r for r in rows('sonic') if r['in_main'] == 'False']
  assert Counter(r['base_id'] for r in variants) == {key: 3 for key in extra}
  for launch in variants:
    control = extra[launch['base_id']]
    assert control['suite'] == 'choked' and control['train_status'] == 'sonic-exit'
    assert control['route'] == 'bulk' and not control['complete_cells'] and not control['shock_end_m']
    assert control['plume_end_m'] == launch['bulk_end_m'] and control['max_diameter_m'] == launch['bulk_width_m']
  ####
  text = (COVERAGE/'sonic_bulk.html').read_text(encoding='utf-8')
  controls = json.loads(text.split('<script id="full-data" type="application/json">')[1].split('</script>')[0])['cases']
  assert {r['case_id'] for r in controls} == set(extra)
  assert all(r['choked_control'] and len(r['resolution']) == 8 and r['route'] == 'bulk' for r in controls)
  regions = rows('additional_regions')
  assert sum(r['part'] == 'retained' for r in regions) == 387
  assert not any(r['part'] == 'cell' for r in regions)
  assert csv_text([part for case in controls for part in inventory_rows(case)]) == csv_text(
    [r for r in regions if r['case_id'] in extra])
  guide = _payload((COVERAGE/'sizes.html').read_text(encoding='utf-8'))['cases']
  matrix = rows('matrix')
  groups = [{'id': r['id']} for r in matrix]
  record_coverage(groups, guide)
  for actual, expected in zip(groups, matrix, strict=True):
    assert all(str(v) == expected[k] for k, v in actual.items())
    assert actual['size_attempts'] >= int(expected['full_attempts'])
  ####
  with pytest.raises(ValueError, match='Duplicate setting'):
    record_coverage(groups, [*guide, {**guide[0], 'case_id': 'renamed-duplicate'}])
  ####
####
