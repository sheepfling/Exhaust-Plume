"""Challenge the seven pressure trials without treating a sonic stop as decay."""

from __future__ import annotations

import csv
from io import StringIO

import pytest

from scripts import coverage_fine_pressure as study
from scripts.coverage_matrix import csv_text
from scripts.coverage_shapes import guide


def test_512_ring_sonic_stop_withholds_distance_for_both_winds():
  rows = [r for r in guide() if r['source_id'] == 'T1-A1-G1-over']
  assert len(rows) == 2
  group, = study.jobs(rows, (512,))
  assert group[0][0] == 'T1-A1-G1-over-still'
  assert group[0][3].settings.max_steps == 300000
  pair = study.evaluate(group)
  assert len(pair) == 2
  assert pair[0]['input_digest_sha256'] != pair[1]['input_digest_sha256']
  for result in pair:
    assert result['stop'] == 'axial-sonic-limit' and result['cells'] == 0
    assert result['minimum_axial_mach'] > 1. and result['rejected_steps'] > 0
    assert result['last_reference_m'] > 0. and result['coupled_candidate_m'] is None
    assert result['verification_flux_error_bound'] <= 1.e-7
  ####
  recorded = study.OUTPUT.read_text(encoding='utf-8').splitlines()
  assert all(line in recorded for line in study.assemble([pair]).splitlines())
  with pytest.raises(ValueError, match='Unexpected verified train'):
    list(study.jobs([dict(rows[0], input_digest_sha256='stale')]))
  ####
####


def test_1024_grid_disqualifies_an_apparent_train_on_both_trajectories():
  rows = [r for r in guide() if r['source_id'] == 'T2-A1-G1-P1']
  assert {r['crosswind_mps'] for r in rows} == {0., 50.}
  group, = study.jobs(rows, (1024,))
  assert group[0][-1].settings.max_steps == 600000
  pair = study.evaluate(group)
  assert all(r['stop'] == 'axial-sonic-limit' and r['cells'] == 0 and r['coupled_candidate_m'] is None for r in pair)
  saved = study.OUTPUT.read_text(encoding='utf-8').splitlines()
  assert all(line in saved for line in study.assemble([pair]).splitlines())
  original = [r for r in csv.DictReader(saved) if r['case_id'] in {v['case_id'] for v in rows}]
  checks = study.bind(rows, csv_text(original))
  for entry in checks.values():
    assert all(t[2] == study.DECAY for t in entry[:2]) and not study.accepted(entry)
  ####
####


def test_passing_the_pressure_stop_does_not_imply_agreement_on_cell_count_or_length():
  rows = [dict(case_id='example', complete_cells=14, shock_end_m=8., crosswind_mps=0.)]
  trial = {'example': [[384, 1, study.DECAY, 16, 10., 2.], [512, 1, study.DECAY, 16, 10.1, 2.],
                       [1024, 1, study.DECAY, 15, 10., 1.9]]}
  report = study.summary(rows, trial)
  assert '| 64 to 512 | 0 of 1 | 2 | 26.250% | 26.250% |' in report
  assert '| 384 to 512 | 1 of 1 | 0 | 1.000% | 1.000% |' in report
  assert '| 64 to 1024 | 0 of 1 | 1 | 25.000% | 25.000% |' in report
  assert '| 512 to 1024 | 0 of 1 | 1 | 0.990% | 0.990% |' in report
  trial['example'][2][2:5] = ['axial-sonic-limit', 0, None]
  assert '| All | 1 | 1 | 1 | 0 | 1 |' in study.summary(rows, trial)
  trial['example'][1][2] = 'axial-sonic-limit'
  assert not any('to 512' in line for line in study.summary(rows, trial))
####


def test_the_three_finer_grids_remain_attached_to_every_candidate():
  rows = guide()
  text = study.OUTPUT.read_text(encoding='utf-8')
  table = study.bind(rows, text)
  assert len(table) == 1994
  assert set(table) == {r['case_id'] for r in rows if r['route'] == 'train'}
  assert not study.accepted([])
  assert not study.accepted(table['T2-A2-G2-under-still'][:1])
  for wind in ('still', 'wind'):
    lost = table['T1-A1-G1-over-'+wind]
    assert not study.accepted(lost) and lost[0][2] == study.DECAY and lost[1][4] is None
    assert not study.accepted(table['alt-round64-30km-'+wind+'-g1.67-t1500'])
    success = table['T2-A2-G2-under-'+wind]
    assert study.accepted(success)
    assert [(v[0], v[1], v[3]) for v in success] == [(384, 1, 16), (512, 1, 16), (1024, 1, 16)]
    lo = 10. if wind == 'still' else 9.
    assert all(lo < v[4] < lo+.05 for v in success)
  ####
  records = list(csv.DictReader(StringIO(text)))
  assert len(records) == 3*len(table)
  assert len({(r['verification_case_id'], r['rings']) for r in records}) == 990
  # The two-wind pair is its own dimensionless launch. Test truncated,
  # mislabeled and physically inconsistent data on this small subset.
  sample = [row for row in rows if row['source_id'] == 'T1-A1-G1-over']
  pair = [row for row in records if row['case_id'].startswith('T1-A1-G1-over-')]
  assert len(study.bind(sample, csv_text(pair))) == 2
  study.verify_arcs(sample, csv_text(pair))
  with pytest.raises(ValueError, match='different trajectory'):
    study.verify_arcs(sample, csv_text([dict(pair[0], coupled_candidate_m=pair[3]['coupled_candidate_m'])]))
  ####
  with pytest.raises(ValueError, match='shared pressure march'):
    study.bind(sample, csv_text([dict(pair[0], last_reference_m='4'), *pair[1:]]))
  ####
  with pytest.raises(ValueError, match='Missing fine'):
    study.bind(sample, csv_text(pair[:-1]))
  ####
  with pytest.raises(ValueError, match='repeated or mismatched'):
    study.bind(sample, csv_text(pair+[pair[-1]]))
  ####
  with pytest.raises(ValueError, match='repeated or mismatched'):
    study.bind(sample, csv_text([dict(pair[0], input_digest_sha256='other'), *pair[1:]]))
  ####
  for values in ({'stop': 'step-limit'}, {'coupled_candidate_m': '2'}, {'minimum_axial_mach': 'nan'},
                 {'verification_flux_error_bound': '.1'}, {'cells': '-1'}):
    with pytest.raises(ValueError, match='Invalid or truncated'):
      study.bind(sample, csv_text([*pair[:-1], {**pair[-1], **values}]))
    ####
  ####
####
