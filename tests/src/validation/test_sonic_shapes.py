"""Choked openings keep the original bulk result and the launch sensitivity separate."""

from __future__ import annotations

from collections import Counter
import csv
import json

import pytest

from exhaust_plume.contracts import canonical_digest
from scripts import coverage_sonic_shapes as study
from scripts.coverage_matrix import COVERAGE
from scripts.coverage_resolution import TRIALS, trial_case
from scripts.coverage_sections import decode_sections
from scripts.coverage_sonic import DROPS, PRIMARY


def _read(suffix):
  with (COVERAGE/f'sonic_shapes_{suffix}_v1.csv').open(encoding='utf-8') as stream:
    yield from csv.DictReader(stream)
  ####
####


def test_every_pressure_trial_and_start_is_traceable_to_a_choked_control():
  rows = study.cases()
  controls = {r['case_id']: r for r in rows}
  assert len(controls) == 376 and len(list(study.shapes.jobs(rows))) == 167
  assert sum(r['suite'] != 'gas' for r in rows) == 130
  cases, trials, cells = iter(_read('cases')), iter(_read('pressure')), iter(_read('cells'))
  outcomes, checked = {}, {}
  with (COVERAGE/'sonic_shapes.html').open(encoding='utf-8') as stream:
    header = next(line for line in stream if 'id="gas-data">' in line)
    meta = json.loads(header.split('id="gas-data">')[1].split(',"records":[')[0]+'}')['meta']
    assert meta['sonic'] and list(DROPS) == meta['starts'] and PRIMARY == meta['primary']
    assert meta['originals'] == len(controls) and meta['trials'] == 30*len(controls)
    for line in stream:
      if not line.startswith('{'):
        break
      ####
      item = json.loads(line.rstrip().removesuffix(','))
      row = dict(zip(meta['layout'], item['values'], strict=True))
      case = next(cases)
      name, drop = row['original_case_id'], row['sonic_log_density_drop']
      control = controls[name]
      assert control['route'] == 'bulk' and control['train_status'] == 'sonic-exit'
      assert control['input_digest_sha256'] == row['original_input_sha256']
      assert item['existing'] == (name if drop == PRIMARY else None)
      assert row['conditional_launch'] and case['conditional_launch'] == 'True' and case['production_allowed'] == 'no'
      assert name == case['guide_case_id'] == case['original_case_id']
      assert row['case_id'] == case['case_id'] == item['anchor'] != name
      assert row['bulk_path_m'] == control['regions'][0][0]
      assert row['bulk_ten_percent_path_m'] == control['regions'][study.LEVELS.index(.1)][0]
      seed = study.refined_start(study._control(control), drop)
      cfg = trial_case(seed, *TRIALS[-1])
      assert cfg.case_id == row['case_id']
      assert canonical_digest(cfg) == row['input_digest_sha256'] == case['source_digest_sha256']
      assert cfg.model_dump(mode='json') == study.gas._restore(meta['bases'][item['anchor']], row)
      assert len(item['trials']) == 10
      values = []
      for seq, expected in zip(item['trials'], study.gas.FINE_GRIDS, strict=True):
        grid = next(trials)
        assert grid['case_id'] == row['case_id'] and grid['original_case_id'] == name
        assert tuple(int(grid[k]) for k in ('rings', 'step_divisor', 'budget_multiplier')) == expected
        assert all(('' if v is None else str(v)) == grid[k] for k, v in zip(meta['comparison'], seq, strict=True))
        assert float(grid['sonic_log_density_drop']) == drop
        assert float(grid['maximum_flux_error_bound']) <= 1.e-7
        assert float(grid['interface_min_axial_mach']) > 1. and float(grid['interface_m']) > 0.
        assert float(grid['maximum_local_stagnation_excess']) >= 0.
        if grid['maximum_cycle_stagnation_change']:
          assert float(grid['maximum_cycle_stagnation_change']) <= 1.e-7
        ####
        assert (grid['stop'] == study.DECAY) == bool(grid['coupled_candidate_m'])
        values.append(grid)
      ####
      assert (name, drop) not in checked
      checked[name, drop] = values
      result = tuple(row[k] for k in ('agreement', 'decayed_trials', 'decayed_starts', 'all_minimum_cells', 'all_maximum_cells',
                                      'all_earliest_decay_m', 'all_latest_decay_m'))
      assert outcomes.setdefault(name, result) == result
      train = row['route'] == 'train'
      assert train == all(t['stop'] == study.DECAY for t in values)
      assert bool(item['cells']) == train
      assert item['readings']['all'][0][0] == float(case['plume_end_m'])
      if not train:
        assert row['complete_cells'] is row['shock_end_m'] is None
        assert item['readings']['all'][0] == control['regions'][0]
        continue
      ####
      assert len(item['cells']) == row['complete_cells'] == int(values[1]['cells'])
      assert item['balance'] <= 1.e-7 and row['shock_end_m'] == float(values[1]['coupled_candidate_m'])
      sections = decode_sections(item['sections'])
      previous = 0.
      for i, (start, q, _) in enumerate(item['cells'], 1):
        cell = next(cells)
        assert cell['case_id'] == row['case_id'] and int(cell['cell']) == i
        assert float(cell['start_m']) == start == previous
        assert 0 <= q[1][1] < q[1][2] < len(sections)
        assert max(float(cell[k]) for k in study.gas.BALANCES) <= 1.e-7
        previous = float(cell['end_m'])
      ####
      assert previous == row['shock_end_m']
    ####
  ####
  assert all(next(it, None) is None for it in (cases, trials, cells))
  assert set(outcomes) == set(controls)
  prior = {}
  for name, result in outcomes.items():
    groups = [checked[name, d] for d in DROPS]
    decayed = [t for g in groups for t in g if t['stop'] == study.DECAY]
    full_count = sum(all(t['stop'] == study.DECAY for t in g) for g in groups)
    assert (len(decayed), full_count) == result[1:3]
    original = [q[:len(study.ORIGINAL_KEYS)] for q in groups]
    accepted = sum(all(t['stop'] == study.DECAY for t in checks) for checks in original)
    assert full_count <= accepted
    if accepted:
      prior[name] = 'all-trials' if accepted == len(DROPS) else 'start-dependent'
    elif any(t['stop'] == study.DECAY for g in original for t in g):
      prior[name] = 'grid-dependent'
    else:
      assert all(t['stop'] == 'axial-sonic-limit' for g in original for t in g)
      prior[name] = 'axial-sonic-limit'
    ####
    if full_count == 3:
      counts = [int(t['cells']) for t in decayed]
      length = [float(t['coupled_candidate_m']) for t in decayed]
      assert result[0] == 'all-trials' and result[3:] == (min(counts), max(counts), min(length), max(length))
    else:
      assert all(v is None for v in result[3:]) and result[0] != 'all-trials'
    ####
  ####
  references = [n for n, r in controls.items() if r['suite'] != 'gas']
  assert Counter(prior[n] for n in references) == {
    'all-trials': 18, 'start-dependent': 4, 'grid-dependent': 20, 'axial-sonic-limit': 88,
  }
  assert Counter(outcomes[n][0] for n in references) == {
    'all-trials': 14, 'start-dependent': 4, 'grid-dependent': 24, 'axial-sonic-limit': 88,
  }
  assert Counter(v[0] for v in outcomes.values()) == {
    'all-trials': 24, 'start-dependent': 4, 'grid-dependent': 24, 'axial-sonic-limit': 324,
  }
  changed = {name for name, old in prior.items() if old != outcomes[name][0]}
  sensitive = {r['case_id'] for r in rows if r['source_id'] == 'npr-sonic-2.8'}
  disputed = {r['case_id'] for r in rows if r['source_id'] == 'npr-sonic-3'}
  assert len(sensitive) == len(disputed) == 4
  assert changed == sensitive | disputed
  for name in sensitive:
    assert prior[name] == 'all-trials'
    assert outcomes[name][:3] == ('start-dependent', 29, 2)
    worst = checked[name, DROPS[-1]]
    assert all(g['stop'] == study.DECAY for g in worst[:-1])
    assert int(worst[-1]['rings']) == 1024
    assert worst[-1]['stop'] == 'axial-sonic-limit' and int(worst[-1]['cells']) == 0
  ####
  for name in disputed:
    assert prior[name] == 'start-dependent' and outcomes[name][0] == 'grid-dependent'
    for drop in DROPS[:2]:
      assert all(g['stop'] == study.DECAY for g in checked[name, drop][:7])
      assert all(g['stop'] == 'axial-sonic-limit' for g in checked[name, drop][7:])
    ####
  ####
####


def test_success_on_one_launch_or_one_grid_cannot_establish_a_common_endpoint():
  def attempt(n):
    passed = [dict(stop=study.DECAY, cells=15, coupled_candidate_m=2.) for _ in range(n)]
    failed = [dict(stop='axial-sonic-limit', cells=1, coupled_candidate_m=None) for _ in range(10-n)]
    return dict(route='train' if n == 10 else 'bulk', grids=passed+failed)
  ####

  for counts, expected in [((10, 10, 9), 'start-dependent'), ((0, 1, 7), 'grid-dependent'), ((0, 0, 0), 'axial-sonic-limit')]:
    evidence = study._agreement([attempt(n) for n in counts])
    assert evidence['agreement'] == expected and evidence['decayed_trials'] == sum(counts)
    assert evidence['all_minimum_cells'] is evidence['all_latest_decay_m'] is None
  ####
  with pytest.raises(ValueError, match='Incomplete'):
    study._agreement([attempt(10), attempt(10)])
  ####
####


def test_replay_a_new_gas_source_in_both_winds_and_reject_an_exchanged_grid():
  rows = [r for r in study.cases() if r['source_id'] == 'T2-sonic-G2-P1-g1.2-t500']
  assert len(rows) == 2
  results = [study.evaluate(job) for job in study.jobs([rows])]
  for group in results:
    assert all(v['route'] == 'bulk' and not v['cycles'] for v in group)
  ####
  files = study.assemble([rows], results)
  cases = list(csv.DictReader(files[study.COVERAGE/'sonic_shapes_cases_v1.csv'].splitlines()))
  assert len(cases) == 6 and {c['agreement'] for c in cases} == {'axial-sonic-limit'}
  with pytest.raises(ValueError, match='Different sonic'):
    study.assemble([rows], results[::-1])
  ####
  results[0][0]['grids'][0]['rings'] = 64
  with pytest.raises(ValueError, match='pressure evidence'):
    study.assemble([rows], results)
  ####
####
