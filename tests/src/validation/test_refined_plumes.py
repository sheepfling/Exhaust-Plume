"""Check the nine-trial estimates, independent bulk controls and both region viewers."""

from __future__ import annotations

from copy import deepcopy
import csv
from io import StringIO
import json

import pytest

from exhaust_plume.contracts import canonical_digest
from scripts import coverage_refined as study
from scripts.coverage_matrix import COVERAGE, MASTER, csv_text
from scripts.coverage_shapes import guide


def _records(names, path):
  with path.open(encoding='utf-8') as stream:
    return [r for r in csv.DictReader(stream) if r['case_id'] in names]
  ####
####


def test_a_finer_sonic_stop_changes_the_field_and_keeps_the_old_train_as_a_comparison():
  rows = [r for r in guide() if r['source_id'] == 'T1-A1-G1-over']
  names = {r['case_id'] for r in rows}
  assert len(names) == 2
  checks = study.fine.bind(rows, csv_text(_records(names, study.fine.OUTPUT)))
  assert len(study.disputed(rows, checks)) == 2
  comparisons = study.adjustment.bind(rows, csv_text(_records(names, study.adjustment.OUTPUT)))
  before = deepcopy(rows)
  files = study.assemble(rows, checks, map(study.evaluate, rows), comparisons)
  selected, review = study.projection(rows, checks, files, comparisons)
  impact = study.replacement_summary(rows, selected)
  assert 'For these 2 settings' in '\n'.join(impact)
  assert sum(line.startswith('| ≥') for line in impact) == 4
  assert not study.replacement_summary(rows, rows)
  with pytest.raises(ValueError, match='Mismatched plume'):
    study.replacement_summary(rows, selected[::-1])
  ####
  assert before == rows and set(review['limits']) == set(review['shear']) == names
  parts = list(csv.DictReader(StringIO(files[study.REGIONS])))
  assert len(parts) == 24 and {r['guide_case_id'] for r in parts} == names
  assert all(r['route'] == 'bulk' and not r['cell'] for r in parts)
  fields = json.loads(files[study.FIELDS])
  saved = json.loads(study.FIELDS.read_bytes())
  for original, new in zip(rows, selected, strict=True):
    key = new['case_id']
    cfg = study.configuration(original)
    assert new['input'] == cfg.model_dump(mode='json')
    assert canonical_digest(cfg) == new['input_digest_sha256'] == new['source_digest_sha256']
    assert saved[key] == fields[key] and not fields[key]['shape']['cells']
    assert original['complete_cells'] and original['regions'] != new['regions']
    assert new['route'] == 'bulk' and new['train_status'] == 'grid-disagreement'
    assert new['complete_cells'] is new['shock_end_m'] is None
    assert review['changes'][key]['regions'] == new['regions']
    for index, readings in enumerate(original['regions']):
      assert review['adjustment'][key][2][index] == [readings[study.METRICS.index(k)] for k in study.adjustment.MEASURES]
    ####
  ####
  key = selected[0]['case_id']
  fields[key]['changes']['complete_cells'] = 2
  with pytest.raises(ValueError, match='Unsupported pressure claim'):
    study.apply(rows, checks, fields)
  ####
  fields[key]['physics'] = 'different source'
  with pytest.raises(ValueError, match='detached'):
    study.apply(rows, checks, fields)
  ####
####


def test_every_published_size_has_the_preferred_field_and_its_own_grid_evidence():
  payload = (COVERAGE/'sizes.html').read_text(encoding='utf-8').split('id="sizes-data">')[1].split('</script>', 1)[0]
  data = json.loads(payload)
  rows = data['cases']
  checks = study.fine.bind(rows, study.fine.OUTPUT.read_text(encoding='utf-8'))
  inputs = {p: p.read_text(encoding='utf-8') for p in (study.FIELDS, study.LIMITS, study.INTAKE)}
  preferred, review = study.projection(rows, checks, inputs, data['adjustment'])
  assert data['review'] == review
  assert study.estimates(preferred, checks) == study.ESTIMATES.read_text(encoding='utf-8')
  assert '\n'.join(study.fine.summary(rows, checks)).strip() in MASTER.read_text(encoding='utf-8')
  assert '\n'.join(study.replacement_summary(rows, preferred)).strip() in MASTER.read_text(encoding='utf-8')
  lost = set(review['adjustment'])
  assert lost == set(review['limits']) == set(review['shear'])
  assert 'alt-round64-30km-wind-g1.67-t1500' in lost
  assert 'T2-A2-G2-under-wind' not in lost
  for orig, new in zip(rows, preferred, strict=True):
    key = new['case_id']
    if key not in checks:
      assert orig == new
      continue
    ####
    assert new['input']['verification_rings'] == orig['input']['verification_rings']+review['additional']
    assert new['input_digest_sha256'] != orig['input_digest_sha256']
    if key in lost:
      assert new['route'] == 'bulk' and new['train_status'] == 'grid-disagreement'
      assert all(new[k] is None for k in ('shock_end_m', 'complete_cells', 'decay_earliest_m', 'decay_latest_m',
                                         'decay_minimum_cells', 'decay_maximum_cells'))
    else:
      assert new['route'] == 'train' and new['regions'] == orig['regions']
      for _, _, stop, n, end, _ in checks[key]:
        assert stop == study.fine.DECAY
        assert new['decay_minimum_cells'] <= n <= new['decay_maximum_cells']
        assert new['decay_earliest_m'] <= end <= new['decay_latest_m']
      ####
    ####
  ####
####


@pytest.mark.parametrize('viewer', ['gas.html', 'shapes.html'])
def test_both_region_inspectors_agree_with_their_own_inputs_and_all_pressure_replacements(viewer):
  text = (COVERAGE/viewer).read_text(encoding='utf-8')
  fields = json.loads(study.FIELDS.read_bytes())
  assert text == study.reviewed_viewer(text, fields)
  header = text.split('id="gas-data">', 1)[1].split(',"records":[\n', 1)[0]
  review = json.loads(header+'}')['meta']['review']
  assert any(entry[2] for entry in review['changes'].values())
  assert any(not entry[2] for entry in review['changes'].values())
####
