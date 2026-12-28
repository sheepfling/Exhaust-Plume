"""Verify signed alternatives against the original pressure evidence and the exported gas fields."""

from collections import Counter
from copy import deepcopy
import csv
import json
import shutil
import subprocess

import pytest

from scripts import coverage_signed_inlets as study, pack_axial_sizes as sizes

KEY = 'round-4-0/pa-101325'


def _records(path):
  with path.open(encoding='utf-8', newline='') as stream:
    yield from csv.DictReader(stream)
  ####
####


@pytest.fixture(scope='module')
def example():
  return next(field for key, field in study.read() if key == KEY)
####


def test_every_wind_maps_each_named_pressure_trial_and_withholds_unavailable_ranges():
  table = {r['input_sha256']: r for r in _records(study.CASES)}
  pressure = {(r['setting'], r['trial']): r for r in _records(study.PRESSURE)}
  counts = Counter()
  for key, field in study.read():
    model = field['model']
    counts[model] += 1
    case = study.FullPlumeCase.model_validate_json(json.dumps(field['input']), strict=True)
    assert not case.wind_speed
    parent = study.canonical_digest(case)
    checks = [pressure.pop((key, r['trial'])) for r in field['trials']]
    assert len(checks) == (15 if model == 'extended' else 10)
    assert all(r['production_allowed'] == 'no' and r['inlet'] == model for r in checks)
    primary = next(i for i, r in enumerate(checks) if r['trial'] == study.inlet.PRIMARY)
    assert checks[primary]['rings'] == '32'
    for i, view in enumerate(study.views(field)):
      row = view['case']
      record = table.pop(row['input_sha256'])
      assert all(v == ('' if row.get(k) is None else str(row[k])) for k, v in record.items())
      assert row['parent_sha256'] == parent and row['pressure'] == 'train'
      assert row['production_claim_allowed'] is False
      u, cross, returning = study.VECTORS[i]
      assert (row['axial_mps'], row['crosswind_mps'], bool(row.get('oblique_turn'))) == (u, cross, returning)
      name = study._vector_name(i)
      terms = [float(v[name]) if v[name] else None for v in checks]
      if 'parts' not in view:
        assert returning and not any(terms) and set(view) == {'case'}
        assert row['status'] in ('section-overlap', 'turn-before-transfer', 'reverse-ring-risk')
        assert row['final_length_m'] is None
        continue
      ####
      assert terms == view['trial_ends'] and len(terms) == row['pressure_trials']
      assert terms.count(None) == row['censored_pressure_trials']
      if terms[primary] is None:
        assert row['shock_end_m'] is None and row['retained_cells'] < row['source_cells']
        if not cross:
          assert row['last_reference_m'] <= row['reference_capacity_m'] < row['next_reference_m']
        ####
      else:
        assert terms[primary] == pytest.approx(row['shock_end_m'], rel=2.e-7)
        assert row['retained_cells'] == row['source_cells'] == int(checks[primary]['completed_cycles'])
      ####
      assert len(view['ends']) == len(view['caps']) == row['retained_cells']
      if None in terms:
        assert row['decay_earliest_m'] is row['decay_latest_m'] is None
      else:
        assert (min(terms), max(terms)) == (row['decay_earliest_m'], row['decay_latest_m'])
      ####
      if u < 0. and not returning:
        assert row['final_length_m'] is None and row['ten_open'] == view['through'][2]
      else:
        assert row['final_length_m'] == row['retained_m'] and not row['ten_open']
        assert all(terms)
      ####
    ####
  ####
  assert not table and not pressure and counts['mixed'] > 0
####


def test_wind_sizes_keep_cuts_turns_and_alternative_pressure_fields_distinct():
  from scripts import coverage_wind_sizes as export

  cases = {}
  for r in _records(export.OUTPUT):
    key = r['setting'], r['inlet'], float(r['axial_mps']), float(r['crosswind_mps']), r['path']
    assert key not in cases and r['production_claim_allowed'] == 'False'
    cases[key] = r
    assert bool(r['final_length_m']) == (r['status'] == 'mixed-to-thresholds')
    assert bool(r['ten_length_m']) == (r['ten_open'] == 'False')
    if r['ten_open'] == 'True':
      assert r['path'] == 'forward' and not r['final_length_m']
      assert r['ten_measured_m'] == r['retained_m']
    ####
    if not r['retained_m']:
      assert not any(r[label+'_'+name] for name in export.GAS for label in ('retained', 'ten'))
      assert not r['ten_open'] and not r['ten_measured_m']
      continue
    ####
    assert float(r['ten_measured_m']) <= float(r['retained_m'])
    for name in ('gas_mass_kg', 'exhaust_mass_kg', 'volume_m3'):
      assert 0. < float(r['ten_'+name]) <= float(r['retained_'+name])*(1.+1.e-7)
    ####
  ####
  assert len(cases) == (441+232)*22
  assert {r['pressure_status'] for r in cases.values()} == {
    'no-field', 'no-external-cells', 'unresolved', 'cut', 'partial-checks', 'all-checks',
  }
  under = 'round-9-0/under'
  ahead = cases[under, 'standard', 50., 0., 'forward']
  behind = cases[under, 'standard', -50., 0., 'forward']
  high = cases[under, 'standard', -100., 0., 'forward']
  assert high['pressure_status'] == 'partial-checks' and high['shock_end_m'] and not high['decay_latest_m']
  assert ahead['pressure_status'] == behind['pressure_status'] == 'all-checks'
  assert float(ahead['ten_length_m']) == pytest.approx(45.54, abs=.01)
  assert behind['ten_open'] == 'True' and not behind['ten_length_m']
  assert float(behind['ten_measured_m']) == pytest.approx(18.21, abs=.01)
  assert cases[under, 'standard', -25., 50., 'turn']['final_length_m']
  assert not cases[under, 'standard', -25., 50., 'forward']['final_length_m']
  assert not cases[KEY, 'standard', -100., 0., 'forward']['retained_cells']
  alt = cases[KEY, 'mixed', -100., 0., 'forward']
  assert alt['pressure_status'] == 'cut' and alt['retained_cells'] == '15' and not alt['shock_end_m']
  assert not cases['round-4-0/vacuum', 'standard', 50., 0., 'forward']['ten_measured_m']
####


def test_pressure_cut_can_end_on_a_whole_cell_face_or_within_a_cell():
  from scripts.coverage_wind_sizes import OUTPUT, _last_cell

  counts = Counter()
  edges = {}
  for r in _records(OUTPUT):
    last = r['last_cell_end_m']
    if not r['retained_m'] or r['pressure'] != 'train':
      assert not last and not r['partial_cell']
    elif r['shock_end_m']:
      assert last == r['shock_end_m'] and r['partial_cell'] == 'False'
    else:
      assert r['pressure_status'] == 'cut' and int(r['retained_cells']) < int(r['source_cells'])
      if r['partial_cell'] == 'True':
        assert float(last or 0.) < float(r['retained_m'])
        counts['standard' if r['inlet'] == 'standard' else 'alternative'] += 1
      else:
        assert r['partial_cell'] == 'False' and last == r['retained_m']
        assert r['inlet'] == 'mixed' and float(r['axial_mps']) == -100.
        edges[r['setting']] = (float(r['crosswind_mps']), int(r['retained_cells']))
      ####
    ####
  ####
  assert counts == {'standard': 86, 'alternative': 475}
  assert edges == {'round-25-0/alt-15': (50., 8), 'cone-4-15/alt-5': (0., 15), 'bell-25-5.16737/alt-25': (0., 14)}
  cut = dict(setting='cut', pressure='train', retained_m='2.5', retained_cells='2', shock_end_m='')
  with pytest.raises(ValueError, match='pressure cut'):
    _last_cell(cut, {'cell': (2, '2.0')})
  ####
  with pytest.raises(ValueError, match='pressure cut'):
    _last_cell(cut, {'cell': (2, '2.5'), 'remainder': dict(start_m='2.5', end_m='2.5')})
  ####
####


@pytest.mark.parametrize(('speed', 'settings'), ((10, 80), (25, 43)))
def test_same_nozzles_have_six_closed_ten_percent_regions(speed, settings):
  from scripts.coverage_wind_sizes import OUTPUT

  samples = {}
  for row in _records(OUTPUT):
    if row[f'compare_at_{speed}_mps'] != 'True':
      continue
    ####
    assert row['inlet'] == 'standard' and row['ten_length_m'] and row['ten_open'] == 'False'
    assert row['cold'] == row['overexpanded'] == row['scale_caution'] == 'False'
    x, y = float(row['axial_mps']), float(row['crosswind_mps'])
    assert row['path'] == ('turn' if x < 0 and y else 'forward')
    sample = samples.setdefault(row['setting'], {})
    assert (x, y) not in sample
    sample[x, y] = float(row['ten_length_m']), float(row['ten_maximum_diameter_m'])
  ####
  assert len(samples) == settings
  for group in samples.values():
    assert len(group) == 6
    for y in (0., 50.):
      against, still, following = (group[x, y] for x in (-speed, 0, speed))
      assert against[0] < still[0] < following[0]
      assert against[1] > still[1] > following[1]
    ####
    for x in (-speed, 0, speed):
      assert group[x, 50.][0] < group[x, 0.][0]
    ####
  ####
####


def test_signed_gas_export_matches_sections_and_partitions_retained_mass_and_volume():
  rows = _records(study.REGIONS)
  for _, field in study.read():
    for view in study.views(field):
      c = view['case']
      if 'parts' not in view:
        continue
      ####
      records = []
      for values in view['parts']:
        row = next(rows)
        assert row['input_sha256'] == c['input_sha256'] and row['stop'] == c['status']
        assert row['oblique_turn'] == str(c.get('oblique_turn', False))
        assert row['setting'] == c['setting'] and row['inlet'] == c['inlet']
        for name in ('crosswind_mps', 'axial_mps'):
          assert float(row[name]) == c[name]
        ####
        for name, value in zip(study.wind.DETAILS, values, strict=True):
          assert row[name] == ('' if value is None else str(value))
        ####
        if row['part'] == 'minimum':
          index = study.wind.pairs.LEVELS.index(float(row['at_least']))
          assert row['touches_last_section'] == str(view['through'][index])
        else:
          assert row['touches_last_section'] == ''
        ####
        records.append(row)
      ####
      parts = Counter(row['part'] for row in records)
      assert parts['cell'] == c['retained_cells'] and parts['minimum'] == 4
      last_disk = view['caps'][-1][0] if view['caps'] else 0
      assert parts['remainder'] == int(last_disk < view['bounds']['core'][2])
      assert parts['core'] == parts['layer'] == parts['retained'] == 1

      def total(column, *names):
        return sum(float(r[column]) for r in records if r['part'] in names)
      ####

      for name in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'total_enthalpy_J', 'internal_plus_kinetic_energy_J'):
        whole = total(name, 'retained')
        assert total(name, 'core', 'layer') == pytest.approx(whole, rel=3.e-7)
        assert total(name, 'band') == pytest.approx(whole, rel=3.e-7)
        assert total(name, 'cell', 'remainder') == pytest.approx(total(name, 'core'), rel=3.e-7)
      ####
    ####
  ####
  assert next(rows, None) is None
####


def test_adjacent_cycles_keep_the_same_face_and_all_four_balances():
  cells = {r['input_sha256']: int(r['retained_cells']) for r in _records(study.CASES) if r['retained_cells']}
  previous = {}
  for r in _records(study.BALANCES):
    key = r['input_sha256']
    i, station, path = previous.get(key, (0, 0, 0.))
    assert (int(r['cell']), int(r['inlet_station']), float(r['start_m'])) == (i+1, station, path)
    assert station < int(r['outlet_station']) and path < float(r['end_m'])
    assert all(0. <= float(r[k]) <= 1.e-7 for k in study.wind.gas.BALANCES)
    previous[key] = i+1, int(r['outlet_station']), float(r['end_m'])
  ####
  assert {k: v[0] for k, v in previous.items()} == cells
####


def test_same_inlet_stops_before_a_cycle_finishes_and_can_turn_only_with_crosswind(example):
  point = example['fields'][0]['case']
  assert point['retained_cells'] == 16 and point['shock_end_m'] == pytest.approx(3.7930997)
  assert point['ten_end_m'] == pytest.approx(15.263897)
  pos = study.wind.AXIAL.index
  against = example['fields'][pos(-50.)]['case']
  assert against['retained_cells'] == 16 and against['ten_open']
  assert against['retained_m'] == pytest.approx(6.6900698)
  assert example['fields'][pos(50.)]['case']['ten_end_m'] == pytest.approx(19.295826)
  cut = example['fields'][pos(-100.)]['case']
  assert cut['retained_cells'] == 15 and cut['shock_end_m'] is None and cut['final_length_m'] is None
  turn = example['turns'][study.wind.SPEEDS.index(25.)]['case']
  assert turn['forward_path_m'] == example['crossed'][pos(-25.)]['case']['retained_m']
  assert 0. < turn['turn_m'] < turn['final_length_m'] == pytest.approx(67.410629)
  assert set(example['turns'][-1]) == {'case'}
  limits = sizes._inlet_limits(KEY, example)
  assert 50. < limits['transfer_limit_mps'] < 100.
  altered = deepcopy(example)
  altered['fields'][pos(-100.)]['trial_ends'][0] = None
  with pytest.raises(ValueError, match='boundaries'):
    sizes._inlet_limits(KEY, altered)
  ####
####


def test_roadmap_supplements_the_standard_decision_and_keeps_forward_cuts(example):
  groups = [dict(id='round')]
  fields = [dict(source=KEY, group='round', route='bulk', cross=y, speed=u)
            for y in (0., 50.) for u in study.wind.SPEEDS]
  study.roadmap(groups, fields, [(KEY, example)])
  assert groups[0]['signed_fields'] == 8 and groups[0]['signed_turns'] == 4 and groups[0]['signed_returned'] == 2
  assert all(r['route'] == 'bulk' and r['signed']['inlet'] == 'mixed' for r in fields)
  assert fields[2]['signed']['open'] and fields[3]['signed']['end_m'] is None
  assert fields[5]['signed']['length_m'] and fields[6]['signed']['length_m'] is None
  assert 'signed_inlets.html' in '\n'.join(study.summary(fields))
  with pytest.raises(ValueError, match='repeated opposing'):
    study.roadmap(groups, fields, [(KEY, example)])
  ####
####


def test_offline_report_and_geometry_refer_to_the_same_fields(tmp_path):
  page = study.REPORT.read_text(encoding='utf-8')
  assert '<script src' not in page
  raw, code = page.split('id="payload">', 1)[1].split('</script>', 1)
  payload = json.loads(raw)
  assert study.render(payload) == page
  assert payload['production_claim_allowed'] is False
  assert payload['protocol_sha256'] == study.protocol()
  node = shutil.which('node')
  if node:
    file = tmp_path/'signed.js'
    file.write_text(code.split('<script>', 1)[1].split('</script>', 1)[0], encoding='utf-8')
    subprocess.run([node, '--check', str(file)], check=True)
  ####
####
