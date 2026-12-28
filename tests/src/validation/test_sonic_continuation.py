"""Budget exhaustion and subsonic stops are distinct evidence at a choked inlet."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json

import pytest

from exhaust_plume.contracts import canonical_digest
from scripts import coverage_sonic_face as view
from scripts import validate_sonic_continuation as experiment


def read(path):
  with path.open(encoding='utf-8') as stream:
    yield from csv.DictReader(stream)
  ####
####


@pytest.fixture(scope='module')
def study():
  original, scores = view.read_study()
  longer, comparison = view.longer_study(original)
  return original, scores, longer, comparison
####


def test_only_the_iteration_limit_and_input_label_change():
  spec = experiment.specifications()
  for launch in experiment.face.groups(experiment.face.specifications()):
    updated = experiment.extend(launch, spec)
    assert updated[1:] == launch[1:]
    old, new = launch[0][2], updated[0][2]
    assert old.march.max_iterations == 30000 and new.march.max_iterations == 60000
    assert old == new.model_copy(update={'case_id': old.case_id, 'march': new.march.model_copy(update={'max_iterations': 30000})})
    assert old.geometry == new.geometry and old.mixing == new.mixing
    assert old.case_id != new.case_id and canonical_digest(old) != canonical_digest(new)
  ####
  row = dict(trial='radial-32', source_id='baseline', stop='axial-sonic-limit', completed_cycles=1)
  with pytest.raises(ValueError, match='Changed'):
    experiment._compare(row, dict(row, completed_cycles=2))
  ####
  with pytest.raises(ValueError, match='Mismatched'):
    experiment._compare(row, dict(row, trial='radial-64'))
  ####
  experiment._compare(dict(row, stop='iteration-limit'), row)
####


def test_all_prior_stops_and_their_replacements_are_traceable(study):
  older, scores, longer, comparison = study
  expected = {key for key, item in older.items() if item['spacing_ratio'] is not None
              or any(t['stop'] == 'iteration-limit' for t in item['trials'])}
  assert set(longer) == expected
  assert len(list(read(experiment.TRIALS))) == 10*len(expected)
  assert comparison['production_claim_allowed'] is False
  assert comparison['scores']['1']['original'] == scores['direct']
  assert comparison['ratios']['original'] == scores['scored_ratios']
  assert comparison['ratios']['recovered'] == [2.06, 2.14]
  assert len(comparison['ratios']['all']) == 9 and not comparison['unresolved']
  assert 3.67 not in comparison['ratios']['all']
  for name, group in longer.items():
    before = older[name]
    assert set(before['conditions']) == set(group['conditions'])
    for old, new in zip(before['trials'], group['trials'], strict=True):
      assert old['input_sha256'] != new['input_sha256']
      if old['stop'] != 'iteration-limit':
        assert old['stop'] == new['stop'] and old['completed_cycles'] == new['completed_cycles']
        assert old['still_decay_m'] == new['still_decay_m'] and old['wind_decay_m'] == new['wind_decay_m']
      elif new['stop'] == experiment.trials.DECAY:
        assert 30000 < new['iterations'] <= 60000
      ####
    ####
    if group['spacing_ratio'] in (2.06, 2.14):
      last = next(r for r in group['trials'] if r['trial'] == 'radial-64')
      assert last['completed_cycles'] == 20 and 30000 < last['iterations'] <= 60000
      assert last['stationary_residual'] <= 1.e-8 and last['minimum_outgoing_axial_mach'] > 1.001
    ####
    for speed, previous in before['fields'].items():
      repeat = group['fields'][speed]
      for key in ('fields', 'cycles', 'sections', 'parts', 'cell_transfers'):
        assert previous[key] == repeat[key]
      ####
    ####
  ####
####


def test_contraction_changes_the_mapping_without_changing_pressure_cycles(study):
  _, _, longer, comparison = study
  experiments = json.loads(experiment.PLAN.read_bytes())['core_radius_exponents']
  assert set(comparison['scores']) == set(map(str, experiments))
  for group in longer.values():
    if group['periods'] is None or not group['contraction']:
      continue
    ####
    variants = group['contraction']
    for t in group['trials']:
      name = t['trial']
      assert variants['1'][name] == [t[k] for k in experiment.face.PERIOD]
      assert len({v[name][0] for v in variants.values()}) == 1
      assert all(0 < v[name][1] <= v[name][0] for v in variants.values())
    ####
  ####
  counts = defaultdict(dict)
  for row in read(experiment.CONTRACTION):
    assert row['status'] == 'conditional'
    assert 0. <= float(row['flux_bound']) <= 1.e-8
    key = (float(row['reservoir_ratio']), float(row['wind_mps']), float(row['minimum_exhaust_fraction']))
    counts[key][float(row['exponent'])] = row
  ####
  assert len(counts) == 10*2*5
  for members in counts.values():
    assert set(members) == set(experiments)
    assert len({q['complete_cells'] for q in members.values()}) == 1
    assert list(sorted(members, key=lambda k: float(members[k]['shock_end_m']))) == [1.5, 1., .5, .25]
  ####
  for rows in comparison['scores'].values():
    for subset, metrics in rows.items():
      assert metrics['unmixed'] == comparison['scores']['1'][subset]['unmixed']
      assert metrics['coupled']['shorter']+metrics['coupled']['longer'] <= len(comparison['ratios'][subset])
    ####
  ####
####


def test_extended_fields_are_kept_separate_in_the_viewer_and_matrix(study):
  _, _, longer, ratings = study
  raw = view.PAGE.read_bytes().split(b'id="paired-data">')[1].split(b'</script>')[0]
  payload = json.loads(raw)
  assert payload['continuationScores'] == ratings
  fields = {f['case_id']: f for item in longer.values() for f in item['fields'].values()}
  conditions = sum(len(v['conditions']) for v in longer.values())
  assert len(list(read(view.CONTINUATION))) == conditions*5
  ledger = json.loads((view.COVERAGE/'sonic_continuation_meshes_v1.json').read_bytes())
  assert ledger['data_sha256'] == sha256(raw).hexdigest() and len(longer) == ledger['launches']
  assert ledger['fields'] == len(fields) and ledger['files'] == 4*len(fields)
  assert ledger['withheld'] == conditions-len(fields)
  assert ledger['cells'] == sum(f['complete_cells'] for f in fields.values())
  assert ledger['shared_faces'] == 2*(ledger['cells']-len(fields))
  assert ledger['inventory_error'] <= 3.e-7 and max(v['peak'] for v in ledger['volumes'].values()) <= .005
  cells = Counter()
  for row in read(experiment.TRANSFERS):
    cells[row['case_id']] += 1
    assert max(float(row[k]) for k in experiment.mixed.gas.BALANCES) <= 1.e-8
  ####
  assert cells == {key: field['complete_cells'] for key, field in fields.items()}
  for name, item in longer.items():
    assert item['fields'] == payload['repeats'][name]['fields']
    assert payload['repeats'][name]['original_status'] == payload['mixed'][name]['status']
  ####
  matrix = list(read(view.COVERAGE/'matrix_v1.csv'))
  guide = [v for v in longer.values() if v['spacing_ratio'] is None]
  assert sum(int(q['face_repeated']) for q in matrix) == sum(len(g['conditions']) for g in guide)
  assert sum(int(q['face_recovered']) for q in matrix) == sum(len(g['fields']) for g in guide)
  assert sum(int(q['face_recovered_cells']) for q in matrix) == sum(
    f['complete_cells'] for g in guide for f in g['fields'].values())
####
