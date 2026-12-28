"""The material comparison reuses each measured point and the original inlet, even when scores are worse."""

from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
import csv
from hashlib import sha256
import json
from math import isfinite, sqrt
from statistics import fmean

import pytest

from exhaust_plume.contracts import canonical_digest
from scripts import validate_pressure_transfer as transfer


def _rows(path):
  with path.open(encoding='utf-8', newline='') as stream:
    return list(csv.DictReader(stream))
  ####
####


def _rms(items):
  return sqrt(fmean(v*v for v in items))
####


@pytest.fixture(scope='module')
def source():
  spec = transfer.specification()
  return spec, list(transfer.jobs(spec))
####


def test_exactly_the_same_surveys_on_three_grids(source):
  (plan, original, digest), jobs = source
  assert digest == sha256(transfer.PROTOCOL.read_bytes()).hexdigest()
  assert plan['comparison_sha256'] == sha256(transfer.reference.REPORT.read_bytes()).hexdigest()
  assert not plan['production_claim_allowed'] and not plan['early_drop_allowed']
  assert len(jobs) == len({canonical_digest(c) for c, _, _ in jobs}) == 48
  for n in (16, 32, 64):
    rows = [t for c, _, entries in jobs if c.march.rings == n for t in entries]
    assert len(rows) == 20 and len({t['source_id'] for t in rows}) == 16
    assert rows == [t for t in original['surveys'] if t['status'] == 'conditional']
    assert sum(len(t['observed']['x_D']) for t in rows) == 2396
  ####
####


def test_zero_weight_for_an_improvement_that_costs_one_nozzle_or_one_balance():
  scores = {}
  for n in (32, 16, 64):
    scores[n] = [dict(method=method, all=dict(rms=err, contrast_rms=err),
                      by_nozzle={f'M{m}': dict(rms=err) for m in (1, 1.5, 2)})
                 for method, err in zip(transfer.METHODS, (.2, .15, .1), strict=True)]
  ####
  checks = [dict(method=m, numerical_pass=True) for m in transfer.METHODS]
  assert transfer._decision(scores, checks) == ['carried']
  copy = deepcopy(scores)
  copy[16][2]['by_nozzle']['M2']['rms'] = .21
  assert not transfer._decision(copy, checks)
  copy = deepcopy(scores)
  copy[64][1]['all']['contrast_rms'] = .1
  assert not transfer._decision(copy, checks)
  checks[2]['numerical_pass'] = False
  assert not transfer._decision(scores, checks)
####


@pytest.fixture(scope='module')
def report():
  return json.loads(transfer.REPORT.read_bytes())
####


def test_complete_public_record_and_all_disk_balances(report, source):
  (_, parent, digest), jobs = source
  assert report['protocol_sha256'] == digest and not report['production_claim_allowed']
  for p in (transfer.SCORES, transfer.POINTS, transfer.CHECKS, transfer.REGIONS):
    assert sha256(p.read_bytes()).hexdigest() == report['sha256'][p.name]
  ####
  assert transfer.VIEW.read_text(encoding='utf-8') == transfer.render(report)
  counters = Counter(canonical_digest(case) for case, _, _ in jobs)
  assert Counter(r['input_sha256'] for r in report['checks']) == Counter({k: 3 for k in counters})
  assert len(_rows(transfer.CHECKS)) == len(report['checks']) == 144
  grouped = defaultdict(list)
  for row in report['checks']:
    grouped[row['input_sha256']].append(row)
    assert row['production_allowed'] == 'no'
    assert all(0. <= row[k] <= 1.e-7 for k in ('mass', 'exhaust', 'momentum', 'energy'))
    assert row['terminal_pressure_pass'] == (max(row['weak_layer_peak'], row['weak_core_peak']) <= .01)
    assert row['numerical_pass'] == (row['terminal_pressure_pass'] and row['local_stagnation_excess'] <= .01)
    assert row['parent_cycles'] >= 2 and row['path_to_parent_end_D'] > 0.
    assert row['maximum_train_diameter_D'] >= row['maximum_core_diameter_D'] > 0.
    assert row['peak_layer_departure'] >= row['weak_layer_peak'] >= 0.
    if row['method'] != 'carried':
      assert row['peak_layer_departure'] == 0.
    ####
  ####
  for reference, ordered, carried in grouped.values():
    assert reference['peak_core_shift_D'] == reference['peak_rim_shift_D'] == 0.
    assert ordered['peak_core_shift_D'] == carried['peak_core_shift_D']
    for prop in ('parent_cycles', 'path_to_parent_end_D', 'source_id', 'rings'):
      assert reference[prop] == ordered[prop] == carried[prop]
    ####
  ####
  scored = [v for v in parent['surveys'] if v['status'] == 'conditional']
  for n, rows in report['surveys'].items():
    for trace, old in zip(rows, scored, strict=True):
      assert trace['observed'] == old['observed'] and trace['source_id'] == old['source_id']
      assert trace['page'] == old['page'] and trace['y_D'] == old['y_D']
      assert trace['rings'] == int(n)
      if n == '32':
        assert trace['predictions'][0]['profile'] == old['predictions'][0]['profile']
      ####
    ####
  ####
  assert report['preferred'] == transfer._decision(report['metrics'], report['checks'])
####


def test_scores_and_original_and_moving_probe_owners_from_published_columns(report):
  points = _rows(transfer.POINTS)
  assert len(points) == 2396*9 and len(_rows(transfer.SCORES)) == 180
  groups = defaultdict(list)
  for p in points:
    groups[p['rings'], p['method']].append(p)
    assert p['production_allowed'] == 'no'
    if p['region'] != 'ambient':
      assert float(p['inner_D'])-1.e-7 <= float(p['y_D']) <= float(p['outer_D'])+1.e-7
      assert 0. <= float(p['exhaust_Y']) <= 1.
      assert all(0. < float(p[k]) < float('inf') for k in ('p_over_pa', 'temperature_K', 'mach', 'density_kgpm3'))
    ####
  ####
  assert len(groups) == 9
  for (n, method), rows in groups.items():
    assert len(rows) == 2396
    metrics = next(m for m in report['metrics'][n] if m['method'] == method)
    local, contrast = defaultdict(list), defaultdict(list)
    for p in rows:
      key = (p['source_id'], p['page'], p['y_D'])
      error = float(p['p_over_pa'])-float(p['observed_p_over_pa'])
      local[key].append(error)
      if p['observed_axis_p_over_pa']:
        contrast[key].append(error-(float(p['axis_p_over_pa'])-float(p['observed_axis_p_over_pa'])))
      ####
    ####
    assert len(local) == 20 and len(contrast) == 18 and sum(map(len, contrast.values())) == 1310
    for key, grouped in [('rms', local), ('contrast_rms', contrast)]:
      assert metrics['all'][key] == pytest.approx(_rms(_rms(v) for v in grouped.values()), abs=1.e-7)
    ####
    for attr, stats in [('standard_region', metrics['fixed']), ('region', metrics['all']['regions'])]:
      assert sum(r['columns'] for r in stats) == 2*2396
      for r in stats:
        lo, hi = 1.-r['threshold'], 1.+r['threshold']
        data = [(float(p['observed_p_over_pa']), float(p['p_over_pa'])) for p in rows if p[attr] == r['region']]
        assert r['columns'] == len(data)
        assert r['missed'] == sum((a < lo or a > hi) and lo <= b <= hi for a, b in data)
        assert r['extra'] == sum(lo <= a <= hi and (b < lo or b > hi) for a, b in data)
        assert r['opposite'] == sum((a < lo and b > hi) or (a > hi and b < lo) for a, b in data)
        assert isfinite(r['rms']) and r['rms'] == pytest.approx(_rms(a-b for a, b in data))
      ####
    ####
  ####
####
