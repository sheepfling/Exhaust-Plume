"""Read every experimental wind series from both the guide and its underlying tables."""

from collections import Counter, defaultdict
from copy import deepcopy
import csv
from hashlib import sha256
import json

import pytest

from scripts import coverage_inlet_winds as study


@pytest.fixture(scope='module')
def survey():
  groups = list(study.groups())
  reports = study.read_study(groups)
  return {g[0]: g for g in groups}, reports
####


def _rows(path):
  with path.open(encoding='utf-8') as stream:
    yield from csv.DictReader(stream)
  ####
####


def test_four_winds_share_one_checked_pressure_solution_and_trial_range(survey):
  groups, reports = survey
  counts = Counter()
  seen = set()
  for key, item in reports.items():
    model = item['model']
    counts[model] += 1
    assert key in groups
    trials = item['trials']
    assert len(trials) == (15 if model == 'extended' else 10)
    assert all(r['stop'] == study.trials.DECAY and r['production_allowed'] == 'no' for r in trials)
    if item['status'] == 'overlap':
      assert not item['fields'] and 'overlap' in item['outcomes'][2:]
      continue
    ####
    assert item['status'] == 'conditional' and item['outcomes'] == ['conditional']*4
    assert len(item['fields']) == 4
    for i, point in enumerate(item['fields']):
      assert point['input']['wind_mps'] == [50*(i//2), 50*(i%2), 0]
      assert point['input_digest_sha256'] not in seen
      seen.add(point['input_digest_sha256'])
      assert point['shock_end_m'] == point['cycles'][-1][1][0]
      assert point['complete_cells'] == len(point['cycles']) == len(point['cell_transfers'])
      assert point['decay_minimum_cells'] == min(r['completed_cycles'] for r in trials)
      assert point['decay_maximum_cells'] == max(r['completed_cycles'] for r in trials)
      assert all(v[2] <= .01 for v in point['cycles'][-2:])
      assert all(v[3] < 2 for v in point['cycles'][:-1])
      assert [v[-1] for v in point['cycles'][-2:]] == [1, 2]
      assert [v[2:] for v in point['cycles']] == [v[2:] for v in groups[key][-1][0]['cycles']]
      assert point['fields'][0][0] >= point['recovery'][2][0]
    ####
  ####
  assert counts['mixed'] == 123 and counts['sonic'] == 1 and counts['extended'] == 2 and counts['outer'] > 0
  example = reports['round-4-0/pa-101325']['fields']
  assert [f['complete_cells'] for f in example] == [16]*4
  assert [f['fields'][2][0] for f in example] == pytest.approx([15.263897, 6.8985588, 19.295826, 9.753413])
####


def test_archived_balances_bind_each_actual_cell_to_its_neighbor(survey):
  _, reports = survey
  points = {p['case_id']: p for r in reports.values() for p in r['fields'][2:]}
  levels = set()
  for row in _rows(study.SIZES):
    key = row['design']+'/'+row['condition']
    i = (2*int(float(row['coflow_mps']))+int(float(row['crosswind_mps'])))//50
    point = reports[key]['fields'][i]
    level = study.wind.pairs.LEVELS.index(float(row['minimum_exhaust_fraction']))
    assert (key, i, level) not in levels
    levels.add((key, i, level))
    assert row['input_digest_sha256'] == point['input_digest_sha256']
    assert [float(row[k]) for k in study.wind.pairs.COLUMNS] == point['fields'][level]
    assert row['production_claim_allowed'] == 'False' and row['model'] == reports[key]['model']
  ####
  assert len(levels) == 2*len(points)*len(study.wind.pairs.LEVELS)
  cells = defaultdict(list)
  for row in _rows(study.TRANSFERS):
    point = points[row['case_id']]
    assert row['source_digest_sha256'] == point['input_digest_sha256']
    assert float(row['coflow_mps']) == 50. and row['production_allowed'] == 'no'
    assert max(float(row[k]) for k in study.wind.gas.BALANCES) <= 1.e-8
    cells[row['case_id']].append(row)
  ####
  parts = defaultdict(list)
  for row in _rows(study.REGIONS):
    assert points[row['case_id']]['input_digest_sha256'] == row['source_digest_sha256']
    if row['part'] == 'cell':
      parts[row['case_id']].append(row)
    ####
  ####
  assert cells.keys() == points.keys() == parts.keys()
  for name, point in points.items():
    last = None
    for i, (cycle, face, region) in enumerate(zip(point['cycles'], cells[name], parts[name], strict=True)):
      assert int(region['cell']) == int(face['cell']) == i+1
      assert float(face['start_m']) == float(region['start_m']) == cycle[0]
      assert float(face['end_m']) == float(region['end_m']) == cycle[1][0]
      assert [float(face[k]) for k in study.wind.gas.TRANSFERS] == point['cell_transfers'][i]
      assert [float(region[k]) for k in study.wind.pairs.COLUMNS] == cycle[1]
      if last:
        assert last['end_m'] == face['start_m'] and last['outlet_station'] == face['inlet_station']
      ####
      last = face
    ####
  ####
####


def test_both_mesh_halves_match_the_serialized_fields(survey):
  _, reports = survey
  directory = study.wind.COVERAGE
  page = study.wind.OUTPUT.read_bytes()
  data = page.split(b'id="inlet-winds">', 1)[1].split(b'</script>', 1)[0]
  assert json.loads(data) == json.loads(json.dumps(study.wind.inlet_payload(reports)))
  ledger = json.loads((directory/'inlet_winds_meshes_v1.json').read_bytes())
  assert ledger['data_sha256'] == sha256(data).hexdigest()
  fields = [f for r in reports.values() for f in r['fields']]
  assert ledger['fields'] == len(fields) == ledger['launches']*4
  assert ledger['files'] == len(fields)*4 and ledger['windows'] == 0
  assert ledger['cells'] == sum(f['complete_cells'] for f in fields)
  assert ledger['shared_faces'] == 2*(ledger['cells']-ledger['fields'])
  assert ledger['partition_error'] <= 1.e-8 and ledger['mirror_error'] <= 1.e-8
  assert ledger['inventory_error'] <= 3.e-7 and max(v['peak'] for v in ledger['volumes'].values()) <= .005
####


def test_rejects_changed_reference_or_wind_and_incomplete_transfers(survey):
  groups, reports = survey
  key = 'round-4-0/pa-101325'
  group, valid = groups[key], reports[key]
  bad = deepcopy(valid)
  bad['fields'][2]['cycles'][1][0] += .001
  with pytest.raises(ValueError, match='wind field'):
    study._verify(group, bad)
  ####
  bad = deepcopy(valid)
  bad['fields'][1]['recovery'] = []
  bad['fields'][1]['complete_cells'] -= 1
  with pytest.raises(ValueError, match='experimental reference'):
    study._verify(group, bad)
  ####
  bad = deepcopy(valid)
  bad['fields'][3]['input']['wind_mps'][0] = 0.
  with pytest.raises(ValueError, match='wind field'):
    study._verify(group, bad)
  ####
  bad = deepcopy(valid)
  bad['trials'][0]['oblique_decay_m'] *= .99
  with pytest.raises(ValueError, match='mapped distance'):
    study._verify(group, bad)
  ####
  bad = deepcopy(valid)
  bad['fields'][3]['cell_transfers'].pop()
  with pytest.raises(ValueError, match='wind field'):
    study._verify(group, bad)
  ####
####
