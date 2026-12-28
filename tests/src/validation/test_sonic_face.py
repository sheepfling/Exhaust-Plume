"""A sonic face comparison retains controls, failed pressure attempts and independently supported fields."""

from collections import Counter
import csv
from hashlib import sha256
import json
from math import isclose

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.models.shock_train.mixed import SonicFaceStart
from scripts import coverage_sonic_face as view
from scripts import export_plume_regions as archive
from scripts import validate_sonic_face as face


@pytest.fixture(scope='module')
def spec():
  return face.specifications()
####


@pytest.fixture(scope='module')
def study():
  return view.read_study()
####


def test_controls_are_true_sonic_sources_with_distinct_wind_assumptions(spec):
  launches = list(face.groups(spec))
  count = Counter()
  labels = set()
  for (_, _, source, scale, plan), ratio, periods, winds, members in launches:
    exit_state = discharge(source)
    assert exit_state.branch == 'sonic' and exit_state.mach == scale == 1.
    assert 1. < exit_state.pressure_Pa/source.ambient_pressure_Pa <= 4.
    assert isinstance(source.march, SonicFaceStart) and source.march.sonic_inlet
    assert source.geometry.area_ratio == 1.
    points = dict(face.trials.cases(source, plan['atlas']))
    assert len(points) == 10
    labels.update(canonical_digest(c) for c in points.values())
    if ratio is not None:
      assert bool(periods) == (ratio != 3.67)
      assert source.mixing.crossflow_coefficient == .3 and not members
      assert source.total_pressure_Pa == source.ambient_pressure_Pa*ratio
      assert [w for w, _ in winds] == [0, 50]
      if ratio == 3.67:
        path = view.COVERAGE.parents[1]/'fixtures/products/visual_sonic_face_v1.json'
        assert points['radial-32'] == FullPlumeCase.model_validate_json(path.read_bytes(), strict=True)
      ####
    else:
      assert source.mixing.crossflow_coefficient == 1.
      for (speed, _), member in zip(winds, members, strict=True):
        assert member['route'] == 'bulk' and member['train_status'] == 'sonic-exit'
        assert speed == member['crosswind_mps']
        count[speed] += 1
      ####
    ####
  ####
  assert len(labels) == 400 and len(launches) == 40
  assert count == {0: 30, 1: 16, 5: 16, 50: 30}
####


def test_fresh_pressure_and_first_few_periods(spec):
  job = next(face.launches(spec))
  ratio, count, label, cfg = job
  result, core = face.predict(spec, job)
  assert ratio == 2.06 and label == 'radial-12'
  assert core and len(core.cells) >= count and result['stop'] == face.trials.DECAY
  assert result['unmixed_period_over_D'] == core.cells[count-1].end_x_m/(count*.038)
  assert 0. < result['coupled_period_over_D'] < result['unmixed_period_over_D']
  assert result['input_sha256'] == canonical_digest(cfg)
  assert core.grids[0].mixed.minimum_outgoing_axial_mach > 1.001
  with face.PREDICTIONS.open(encoding='utf-8') as stream:
    row = next(csv.DictReader(stream))
  ####
  for key in face.PERIOD:
    assert float(row[key]) == pytest.approx(result[key], rel=1.e-7)
  ####
####


def test_period_scores_keep_unsupported_ratios_out():
  estimates = {1.: {'p': (.7, .6), 'q': (1.2, 1.1)}, 2.: {'p': (2.4, 2.2), 'q': (2.1, 1.9)}}
  fake = {1.: 1., 2.: 2.}
  scores = face.metrics(estimates, 'p', [1., 2.], fake)
  raw, coupled = scores['unmixed'], scores['coupled']
  assert raw['mean_error_D'] == .05 and raw['rms_error_D'] == pytest.approx(.125**.5)
  assert raw['mean_absolute_relative_error'] == .25
  assert raw['inside_numerical_span'] == 1 and raw['shorter'] == raw['longer'] == 1
  assert coupled['inside_numerical_span'] == 2 and coupled['mean_error_D'] == -.1
  assert face.metrics(estimates, 'p', [], fake) is None
  estimates[2.]['q'] = (2., None)
  with pytest.raises(ValueError, match='Incomplete early'):
    face.metrics(estimates, 'p', [2.], fake)
  ####
####


def test_score_scope_and_unmatched_pressure(study):
  data, scores = study
  jets = {s['spacing_ratio']: s for s in data.values() if s['spacing_ratio']}
  assert len(jets) == 10 and len(data) == 40
  assert len(jets[3.67]['fields']) == 2 and not jets[3.67]['periods']
  assert all(t[k] is None for t in jets[3.67]['trials'] for k in face.PERIOD)
  assert jets[2.06]['status'] == 'incomplete-pressure' and not jets[2.06]['fields']
  assert scores['production_claim_allowed'] is False and scores['matched_settings'] == 9
  assert scores['unresolved_ratios'] == [2.06, 2.14]
  assert scores['direct']['coupled']['shorter'] == scores['direct']['unmixed']['longer'] == 7
  assert scores['direct']['coupled']['mean_absolute_relative_error'] == pytest.approx(.05261, abs=1.e-5)
  assert scores['direct']['unmixed']['mean_absolute_relative_error'] == pytest.approx(.02859, abs=1.e-5)
  assert set(scores['scored_ratios']).isdisjoint(scores['unresolved_ratios'])
  assert set(scores['scored_ratios']+scores['unresolved_ratios']) == set(jets)-{3.67}
  assert set(scores['shared_ratios']) == set(scores['scored_ratios']) & {2.27, 2.52, 2.84, 2.97}
  for key, group in (('direct', 'scored_ratios'), ('shared_direct', 'shared_ratios'), ('shared_control', 'shared_ratios')):
    total = len(scores[group])
    if not total:
      assert scores[key] is None
      continue
    ####
    for item in scores[key].values():
      assert 0. <= abs(item['mean_error_D']) <= item['rms_error_D']
      assert 0 <= item['inside_numerical_span'] <= total
      assert item['shorter']+item['longer'] <= total
    ####
  ####
####


def test_complete_direct_fields_and_flux_handoffs(study):
  data, _ = study
  fields = {}
  for case in data.values():
    assert len(case['trials']) == 10
    for wind, control in case['conditions'].items():
      if control['status'] != 'conditional':
        assert wind not in case['fields']
        continue
      ####
      assert all(t['stop'] == face.trials.DECAY and not t['caution'] for t in case['trials'])
      f = case['fields'][wind]
      cfg = FullPlumeCase.model_validate_json(json.dumps(f['input']), strict=True)
      assert isinstance(cfg.march, SonicFaceStart) and canonical_digest(cfg) == f['input_digest_sha256']
      assert f['case_id'] == cfg.case_id and cfg.case_id not in fields
      fields[cfg.case_id] = f
      assert cfg.wind_speed == int(wind) and cfg.march.rings == 32
      assert f['exit_mach'] == 1. and f['minimum_outgoing_axial_mach'] > 1.001
      assert f['cell_error_bound'] <= 1.e-8
      assert [q['nodes'] for q in f['mixing_checks']] == [32, 64, 128]
      assert f['shock_end_m'] < f['fields'][0][0]
      assert [b[2:] for b in f['cycles']] == [b[2:] for b in case['fields']['0']['cycles']]
      assert len(archive.decode_sections(f['sections']))-1 == f['spans'][0][2]
      for key in archive.TOTALS:
        k = view.pairs.COLUMNS.index(key)
        total = f['fields'][0][k]
        assert isclose(sum(v[k] for name, (_, v) in f['parts'].items() if name != 'layer'), total, rel_tol=3.e-7)
        assert isclose(sum(q[1][k] for q in f['cycles'])+f['parts']['layer'][1][k], total, rel_tol=3.e-7)
      ####
    ####
  ####
  last = {}
  with face.TRANSFERS.open(encoding='utf-8') as stream:
    for row in csv.DictReader(stream):
      key = row['case_id']
      f = fields[key]
      n = int(row['cell'])
      assert row['source_digest_sha256'] == f['input_digest_sha256']
      assert int(row['wind_mps']) == f['crosswind_mps']
      start, quantities, peak, weak = f['cycles'][n-1]
      assert float(row['start_m']) == start and float(row['end_m']) == quantities[0]
      assert float(row['peak_departure']) == peak and int(row['weak_count']) == weak
      assert (peak <= .01) == (weak > 0)
      if key in last:
        prev = last[key]
        assert int(prev['cell'])+1 == n
        for end, begin in (('outlet_station', 'inlet_station'), ('end_m', 'start_m'),
                           ('outlet_core_width_m', 'inlet_core_width_m'),
                           ('reference_outlet_total_pressure_Pa', 'reference_inlet_total_pressure_Pa')):
          assert prev[end] == row[begin]
        ####
      else:
        assert n == 1 and start == 0.
      ####
      for quantity in ('mass', 'exhaust', 'momentum', 'energy'):
        assert 0. <= float(row[quantity+'_error_bound']) <= 1.e-8
      ####
      last[key] = row
    ####
  ####
  assert last.keys() == fields.keys()
  assert all(int(v['cell']) == fields[k]['complete_cells'] and v['weak_count'] == '2' for k, v in last.items())
####


def test_direct_table_matches_all_models_and_control_inputs(study):
  data, scores = study
  with view.TABLE.open(encoding='utf-8') as stream:
    records = list(csv.DictReader(stream))
  ####
  assert len(records) == len({(r['source_id'], r['model'], r['wind_mps'], r['at_least']) for r in records}) == 2400
  assert all(row['production_allowed'] == 'no' for row in records)
  for row in records:
    wind = row['wind_mps']
    control = data[row['source_id']]['conditions'][wind]
    assert row['guide_case_id'] == control.get('case_id', '')
    if row['model'] == 'direct':
      assert row['pressure_status'] == control['status']
      if control['status'] != 'conditional':
        assert all(not row[k] for k in (*view.NAMES, *view.METRICS))
        continue
      ####
      choice = data[row['source_id']]['fields'][wind]
      assert int(row['complete_cells']) == choice['complete_cells']
      fields = choice['fields']
    elif row['model'] == 'original':
      assert row['route'] == 'bulk' and not row['complete_cells']
      fields = control['bulk']
    else:
      assert row['model'] in view.MODELS[2:] and row['series'] == 'guide'
      continue
    ####
    expected = fields[view.LEVELS.index(float(row['at_least']))]
    assert [float(row[k]) for k in view.METRICS] == expected[:len(view.METRICS)]
  ####
  raw = view.PAGE.read_bytes().split(b'id="paired-data">')[1].split(b'</script>')[0]
  payload = json.loads(raw)
  assert payload['scores'] == scores
  assert all(set(c['starts']) == set(view.MODELS[2:]) for s in payload['mixed'].values()
             for c in s['conditions'].values() if 'case_id' in c)
  ledger = json.loads((view.COVERAGE/'sonic_face_meshes_v1.json').read_bytes())
  assert ledger['data_sha256'] == sha256(raw).hexdigest() and ledger['launches'] == 40
  assert ledger['fields'] == sum(len(v['fields']) for v in data.values())
  assert ledger['withheld'] == 112-ledger['fields'] and ledger['files'] == 4*ledger['fields']
  assert ledger['cells'] == sum(f['complete_cells'] for v in data.values() for f in v['fields'].values())
  assert ledger['shared_faces'] == 2*(ledger['cells']-ledger['fields'])
  assert ledger['meshes'] == 2*(6*ledger['fields']+ledger['cells'])
  assert ledger['partition_error'] <= 1.e-8 and ledger['mirror_error'] <= 1.e-8
  assert ledger['inventory_error'] <= 3.e-7 and max(v['peak'] for v in ledger['volumes'].values()) <= .005
####


def test_guide_only_counts_the_existing_choked_settings(study):
  data, _ = study
  with (view.COVERAGE/'matrix_v1.csv').open(encoding='utf-8') as stream:
    groups = list(csv.DictReader(stream))
  ####
  assert sum(int(r['size_attempts']) for r in groups) == 9732
  assert sum(int(r['face_attempts']) for r in groups) == 92
  assert sum(int(r['face_attempts']) for r in groups if r['shape'] == 'straight') == 30
  assert all(int(r['face_outputs'])+int(r['face_withheld']) == int(r['face_attempts']) <= int(r['size_bulk'])
             for r in groups)
  guide = [s for s in data.values() if s['spacing_ratio'] is None]
  fields = [f for s in guide for f in s['fields'].values()]
  assert sum(int(r['face_outputs']) for r in groups) == len(fields)
  assert sum(int(r['face_cells']) for r in groups) == sum(f['complete_cells'] for f in fields)
  assert len({c['case_id'] for s in guide for c in s['conditions'].values()}) == 92
####
