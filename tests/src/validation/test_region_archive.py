"""Keep the portable disk data and gas inventory bound to the selected pressure result."""

from __future__ import annotations

from copy import deepcopy
import csv
from hashlib import sha256
from io import StringIO
import json
from zipfile import ZipFile

import pytest

from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from scripts import export_plume_regions as archive


@pytest.fixture(scope='module')
def sample():
  ids = {'T2-A2-G2-under-wind', 'T1-A1-G1-over-still', 'alt-round64-30km-wind-g1.67-t1500',
         'T2-A1-G1-P4-still', 'T2-A1-G1-P4-wind', 'npr-round-1.02-wind', 'T2-sonic-G2-under-wind'}
  selected = {}
  for case in archive.documents():
    if case['case_id'] in ids or case['route'] not in selected:
      selected[case['route']] = case
      if case['case_id'] in ids:
        selected[case['case_id']] = case
      ####
    ####
    if len(selected) == len(ids)+6:
      break
    ####
  ####
  assert len(selected) == len(ids)+6
  return selected
####


def test_exit_properties_match_the_discharge_even_when_the_geometry_is_withheld(sample):
  for case in sample.values():
    cfg = FullPlumeCase.model_validate_json(json.dumps(case['input']), strict=True)
    exit_state = discharge(cfg)
    assert case['discharge'] == exit_state.branch
    for prefix in ('design', 'exit'):
      density, temperature = (case[prefix+field] for field in ('_density_kgpm3', '_temperature_K'))
      pressure = density*temperature*cfg.gas.specific_gas_constant_JpkgK
      speed = case[prefix+'_mach']*cfg.gas.sound_speed_mps(temperature)
      assert case[prefix+'_pressure_Pa'] == pytest.approx(pressure, rel=2.e-7)
      assert case[prefix+'_speed_mps'] == pytest.approx(speed, rel=2.e-7)
    ####
    assert case['exit_pressure_Pa'] == pytest.approx(exit_state.pressure_Pa, rel=2.e-7)
    assert case['exit_mass_flow_kgps'] == pytest.approx(exit_state.mass_flow_kgps, rel=2.e-7)
    assert case['exit_energy_W'] == pytest.approx(exit_state.energy_W, rel=2.e-7)
    assert case['net_thrust_N'] == pytest.approx(exit_state.thrust_N, rel=2.e-7)
    if not case['ambient_Pa']:
      assert case['reservoir_to_ambient_ratio'] is None
    ####
  ####
####


def test_pressure_and_concentration_partitions_share_the_same_centers(sample):
  case = sample['T2-A2-G2-under-wind']
  assert len(case['pressure_trials']) == 9
  sections = case['geometry']
  assert tuple(sections['columns']) == archive.COLUMNS
  assert len(sections['rows']) > case['complete_cells']
  assert all(row[3:] == sorted(row[3:]) for row in sections['rows'])
  assert sections['rows'][-1][1] > sections['rows'][-1][0] > 0.
  parts = case['regions']
  assert parts['all']['end_m'] == case['end_m']
  core = case['partitions']['core_and_layer']
  assert len(core) == 1+case['complete_cells']
  assert core[-1] == 'layer' and parts['layer']['inner'] == parts['core']['outer']
  last = 0
  for key in core[:-1]:
    cell = parts[key]
    assert cell['first'] == last and cell['outer'] == 'core_m'
    last = cell['last']
  ####
  assert last == parts['core']['last']
  bands = [parts[k] for k in case['partitions']['bands']]
  assert [b['at_least'] for b in bands] == [0., .01, .05, .1, .5]
  assert [b['inner'] for b in bands] == [b['outer'] for b in bands[1:]]+[None]
  for k in archive.TOTALS:
    assert sum(b[k] for b in bands) == pytest.approx(parts['all'][k], rel=2.e-7)
    assert sum(parts[b][k] for b in core) == pytest.approx(parts['all'][k], rel=2.e-7)
  ####
  bands = deepcopy(bands)
  bands[-1]['gas_mass_kg'] += 10.
  with pytest.raises(ValueError, match='gas_mass_kg'):
    archive._check_total(parts['all'], bands)
  ####
####


def test_export_distinguishes_bulk_absent_and_withheld_results(sample):
  for key in ('T1-A1-G1-over-still', 'alt-round64-30km-wind-g1.67-t1500'):
    case = sample[key]
    assert case['route'] == 'bulk' and case['complete_cells'] is case['shock_end_m'] is None
    assert case['partitions']['core_and_layer'] == ['core', 'layer']
    assert len(case['pressure_trials']) == 9 and case['pressure_trials'][-1]['stop'] == 'axial-sonic-limit'
    assert not any(k.startswith('cell-') for k in case['regions'])
  ####
  for key in ('matched', 'subsonic'):
    assert sample[key]['complete_cells'] == 0
    assert sample[key]['partitions']['core_and_layer'] == ['layer']
    assert sample[key]['regions']['layer']['inner'] is None
  ####
  free, turn = sample['free'], sample['rejected']
  assert not free['wind_coupled'] and free['end_m'] is None
  assert free['geometry']['rows'] and free['partitions'] == {'window': ['all']}
  assert turn['end_m'] is turn['geometry'] is None
  assert not turn['regions'] and not turn['partitions']
####


def test_wind_and_still_share_one_straight_launch_with_separate_density_requests(sample):
  left, right = (sample['T2-A1-G1-P4-'+suffix] for suffix in ('still', 'wind'))
  assert left['crosswind_mps'] == 0 and right['crosswind_mps'] == 50
  history = left['initial_expansion']
  assert history == right['initial_expansion']
  assert history['still_case_id'] == left['case_id'] and not history['wind_coupled']
  requests = history['windows']
  assert requests[-1]['retained_length_m'] == left['window_path_m'] == right['window_path_m']
  assert requests[-1]['max_diameter_m'] == left['window_width_m'] == right['window_width_m']
  assert requests[0]['distance_to_density_m'] > 0.
  for ratio, window in zip(archive.RATIOS, requests, strict=True):
    assert window['requested_density_ratio'] == ratio
    assert window['input']['wind_mps'] == [0., 0., 0.]
    cfg = archive.FullPlumeCase.model_validate_json(json.dumps(window['input']), strict=True)
    assert window['input_digest_sha256'] == archive.canonical_digest(cfg)
    assert window['gas_mass_kg'] == window['exhaust_mass_kg'] > 0.
    assert window['terminal_mach'] > 1. and window['terminal_pressure_Pa'] > 0.
    disks = window['geometry']['rows']
    assert disks[-1][0] == pytest.approx(window['retained_length_m'], rel=2.e-7)
    assert 2.*max(row[1] for row in disks) == pytest.approx(window['max_diameter_m'], rel=2.e-7)
    if window['stop'] == 'density-window':
      assert window['distance_to_density_m'] == window['retained_length_m']
    else:
      assert window['distance_to_density_m'] is None
    ####
  ####
####


def test_alternatives_preserve_the_limits_of_the_original_solution(sample):
  assert 'conditional_models' not in sample['T2-A2-G2-under-wind']
  bent = sample['npr-round-1.02-wind']
  assert bent['end_m'] is bent['geometry'] is None
  variants = bent['conditional_models']
  assert [q['assumptions']['minimum_bend_radii'] for q in variants] == list(archive.bends.RADII)
  for q in variants:
    assert q['assumptions']['original_input_sha256'] == bent['input_digest_sha256']
    assert q['assumptions']['conditional_geometry'] and not q['pressure_trials']
    assert q['end_m'] > 0. and q['geometry']['rows'] and q['route'] == 'subsonic'
    assert len(q['partitions']['bands']) == 5
  ####
  start = sample['T2-sonic-G2-under-wind']
  assert start['route'] == 'bulk' and start['complete_cells'] is None
  variants = start['conditional_models']
  assert [q['assumptions']['sonic_log_density_drop'] for q in variants] == list(archive.sonic.DROPS)
  assert [q['complete_cells'] for q in variants] == [21, 21, 22]
  for q in variants:
    assert q['assumptions']['original_input_sha256'] == start['input_digest_sha256']
    assert q['assumptions']['conditional_launch'] and q['assumptions']['agreement'] == 'all-trials'
    assert len(q['pressure_trials']) == 9
    assert len(q['partitions']['core_and_layer']) == q['complete_cells']+1
  ####
####


def test_indexed_archive_and_standalone_case_are_identical_and_reproducible(tmp_path, sample, monkeypatch):
  cases = [sample[k] for k in ('train', 'bulk', 'matched', 'subsonic', 'free', 'rejected')]
  name = cases[0]['case_id']
  path, single = tmp_path/'data.zip', tmp_path/'one.json'
  monkeypatch.setattr(archive, 'documents', lambda case_id=None: (c for c in cases if not case_id or c['case_id'] == case_id))
  archive.export(path)
  archive.export(path, check=True)
  archive.export(single, case_id=name)
  archive.export(single, case_id=name, check=True)
  with ZipFile(path) as files:
    assert files.testzip() is None
    index = list(csv.DictReader(StringIO(files.read('index.csv').decode())))
    assert files.read(index[0]['file']) == single.read_bytes()
    assert len(index) == len(cases)
    assert len(files.namelist()) == len(cases)+3+int(any(c.get('conditional_models') for c in cases))
    rows = list(csv.DictReader(StringIO(files.read('regions.csv').decode())))
    assert len(rows) == sum(len(c['regions']) for c in cases)
    assert all(row['guide_case_id'] == row['case_id'] and row['conditional'] == 'False' for row in rows)
    for row, actual in zip(index, cases, strict=True):
      value = files.read(row['file'])
      assert row['sha256'] == sha256(value).hexdigest()
      assert json.loads(value)['case_id'] == actual['case_id']
      assert bool(row['end_m']) == (actual['status'] == 'modeled')
      assert bool(row['span_y_m']) == bool(row['end_m'])
      regions = [r for r in rows if r['case_id'] == row['case_id']]
      assert {r['region_key'] for r in regions} == actual['regions'].keys()
      for partition, keys in actual['partitions'].items():
        chosen = [r for r in regions if r['partition'] == partition]
        assert {r['region_key'] for r in chosen} == set(keys)
        for field in archive.TOTALS:
          total = sum(float(r[field]) for r in chosen)
          assert total == pytest.approx(actual['regions']['all'][field], rel=2.e-7)
        ####
      ####
    ####
  ####
  single.write_text('{}', encoding='utf-8')
  with pytest.raises(ValueError, match='Out-of-date'):
    archive.export(single, case_id=name, check=True)
  ####
  before = path.read_bytes()
  cases.append(cases[0])
  with pytest.raises(ValueError, match='repeated'):
    archive.export(path)
  ####
  assert before == path.read_bytes()
####


def test_regions_table_preserves_nested_summaries_and_separates_assumptions(sample):
  cases = [sample[name] for name in ('T2-A2-G2-under-wind', 'T2-sonic-G2-under-wind', 'npr-round-1.02-wind')]
  files = dict(archive.members(cases))
  primary = list(csv.DictReader(StringIO(files['regions.csv'].decode())))
  other = list(csv.DictReader(StringIO(files['conditional_regions.csv'].decode())))
  assert {row['guide_case_id'] for row in primary} == {case['case_id'] for case in cases[:2]}
  assert {row['guide_case_id'] for row in other} == {case['case_id'] for case in cases[1:]}
  assert all(row['conditional'] == 'True' for row in other)
  assert len({row['case_id'] for row in other}) == 6
  assert all(bool(row['minimum_bend_radii']) != bool(row['sonic_log_density_drop']) for row in other)
  train = cases[0]
  included = [row for row in primary if row['case_id'] == train['case_id']]
  cells = [r for r in included if r['cell']]
  assert [int(r['cell']) for r in cells] == list(range(1, train['complete_cells']+1))
  assert float(cells[-1]['end_m']) == train['shock_end_m']
  for row in included:
    part = train['regions'][row['region_key']]
    assert int(row['first']) == part['first'] and int(row['last']) == part['last']
    for name in (*archive.METRICS, *archive.VOLUME_FIELDS):
      assert float(row[name]) == part[name]
    ####
    for axis in 'xyz':
      delta = part[f'max_{axis}_m']-part[f'min_{axis}_m']
      assert float(row[f'span_{axis}_m']) == pytest.approx(delta, rel=1.e-7)
    ####
    if row['partition'] == 'summary' and row['at_least']:
      assert row['at_least'] == row['region_key']
    ####
  ####
####
