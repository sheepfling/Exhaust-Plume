"""Separate the primary pressure trial from the seven-trial sizing decision."""

from __future__ import annotations

import csv
from io import StringIO
import json

import pytest

from scripts import coverage_adjustment as study
from scripts.coverage_matrix import COVERAGE, MASTER, csv_text
from scripts.coverage_resolution import LEVELS


def _rows():
  ids = ('T2-A2-G2-under-still', 'T2-A2-G2-under-wind', 'T2-A1-G2-P1-still', 'alt-round-30km-still')
  keys = tuple('{"case_id":"'+s+'"' for s in ids)
  with (COVERAGE/'sizes.html').open(encoding='utf-8') as stream:
    saved = {}
    for line in stream:
      if line.startswith(keys):
        row = json.loads(line.rstrip().removesuffix(','))
        saved[row['case_id']] = row
      ####
    ####
  ####
  return [saved[name] for name in ids]
####


def test_bulk_and_train_sensitivity_keep_wave_stops_and_ownership_separate():
  rows = _rows()
  assert [r['route'] for r in rows] == ['train', 'train', 'bulk', 'bulk']
  before = json.dumps(rows)
  groups = list(study.jobs(study.eligible(rows)))
  text = study.assemble(groups, map(study.evaluate, groups))
  assert before == json.dumps(rows)
  comparison = study.bind(rows, text)
  table = comparison['cases']
  assert len(table) == 4
  for r in rows[:2]:
    status, stop, parts = table[r['case_id']]
    assert status == 'paired' and stop == study.DECAY and len(parts) == len(LEVELS)
    assert abs(study.changes(r, comparison, 0, 'end_m')) < 1.e-6
    assert study.changes(r, comparison, 1, 'end_m') < -.1
    assert study.changes(r, comparison, 2, 'max_mach') < -.1
  ####
  assert study.changes(rows[0], comparison, 0, 'end_drift_m') is None
  assert table[rows[2]['case_id']] == ['no-decay', 'axial-sonic-limit', []]
  assert table[rows[3]['case_id']][:2] == ['paired', study.DECAY]
  assert rows[3]['complete_cells'] is None and rows[3]['shock_end_m'] is None
  records = list(csv.DictReader(StringIO(text)))
  assert len(records) == 3*len(LEVELS)+1
  with pytest.raises(ValueError, match='stale'):
    study.bind(rows, text.replace(rows[0]['input_digest_sha256'], 'other'))
  ####
  with pytest.raises(ValueError, match='Incomplete'):
    study.bind(rows, csv_text(records[:-1]))
  ####
  with pytest.raises(ValueError, match='reproduce'):
    study.bind(rows, csv_text([dict(records[0], train_volume_m3='123'), *records[1:]]))
  ####
  gap = next(s for s in records if s['comparison'] == 'no-decay')
  assert not gap['at_least'] and not gap['bulk_end_m'] and not gap['train_end_m']
  gap['train_end_m'] = '0'
  with pytest.raises(ValueError, match='Unsupported'):
    study.bind(rows, csv_text(records))
  ####
  with pytest.raises(ValueError, match='Invalid sensitivity'):
    study.evaluate([dict(rows[0], input_digest_sha256='stale')])
  ####
####


def test_every_adjustment_compares_the_same_launch_and_preserves_the_64_ring_trial():
  data = (COVERAGE/'sizes.html').read_text(encoding='utf-8').split('id="sizes-data">')[1].split('</script>', 1)[0]
  doc = json.loads(data)
  rows = doc['cases']
  text = study.OUTPUT.read_text(encoding='utf-8')
  table = study.bind(rows, text)
  assert json.loads(json.dumps(table, allow_nan=False)) == doc['adjustment']
  checks = {}
  for path in ('gas_pressure_v1.csv', 'shapes_pressure_v1.csv'):
    with (COVERAGE/path).open(encoding='utf-8') as stream:
      for grid in csv.DictReader(stream):
        if grid['rings'] == '64':
          assert grid['case_id'] not in checks
          checks[grid['case_id']] = grid['stop'], int(grid['cells'])
        ####
      ####
    ####
  ####
  outcomes = {r['case_id']: (r['primary_stop'], int(r['primary_cells'])) for r in csv.DictReader(StringIO(text))}
  assert set(outcomes) == {r['case_id'] for r in rows if r['route'] == 'train' or r['train_status'] == 'grid-disagreement'}
  for r in study.eligible(rows):
    assert outcomes[r['case_id']] == checks[r['gas_case_id'] or r['input']['case_id']]
  ####
  assert '\n'.join(study.summary(rows, table)) in MASTER.read_text(encoding='utf-8')
####
