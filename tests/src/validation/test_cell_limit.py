"""Verify the numerical effect of extending the zero-relaxation cell and step budgets."""

from __future__ import annotations

from copy import deepcopy
import csv
from hashlib import sha256
import json
from types import SimpleNamespace

import numpy as np
import pytest

from scripts import validate_cell_limit as limits


def test_cell_budget_retains_the_pressure_inputs_on_both_grids():
  spec = limits.specification()
  jobs = list(limits.jobs(spec))
  assert [j[3].march.rings for j in jobs] == [32, 64]
  for _, _, _, before, after in jobs:
    assert before.march.radial_relaxation == after.march.radial_relaxation == 0.
    assert before.march.max_cells == 64 and before.march.max_steps == 75000
    data = before.model_dump()
    data['march'].update(max_cells=256, max_steps=300000)
    assert data == after.model_dump()
  ####
####


def test_prefix_check_covers_the_full_original_disks_including_the_shared_boundary():
  section = SimpleNamespace(x_m=np.arange(5.), pressure=np.ones((5, 4)), radius=np.ones((5, 4)))
  token = limits._fingerprint(section, 3)
  section.pressure[3, 0] += .1
  assert token == limits._fingerprint(section, 3)
  for name in vars(section):
    copy = deepcopy(section)
    vars(copy)[name][2] += .00001
    assert token != limits._fingerprint(copy, 3)
  ####
  with pytest.raises(ValueError, match='Missing accepted'):
    limits._fingerprint(section, 6)
  ####
####


def _run(cfg, n, *, weak=False):
  stop = 'pressure-oscillation-decayed' if weak else 'max-cell-limit'
  row = dict(input_sha256=limits.canonical_digest(cfg), rings=cfg.march.rings, stop=stop, completed_cycles=n,
             still_decay_m=n*.5 if weak else None, caution=False, production_allowed='no')
  cycles = []
  for i in range(1, n+1):
    count = max(0, i-(n-2)) if weak else 0
    peak = .009 if count else .02
    cycles.append(dict(index=i, start_station=2*i-2, end_station=2*i, path_D=.5*i, reference_end_D=float(i),
                       minimum_p_over_pa=1.-peak, maximum_p_over_pa=1.+peak, peak=peak, weak_count=count))
  ####
  return dict(row=row, stations=n*2+1, cell_limit=cfg.march.max_cells,
              step_limit=cfg.march.max_steps, cycles=cycles, decay_D=row['still_decay_m'])
####


def test_two_weak_cycles_can_follow_a_limit_but_a_limit_is_not_decay():
  job = list(limits.jobs(limits.specification()))[0]
  capped = _run(job[3], 64)
  more = _run(job[4], 66, weak=True)
  limits._verify(job, capped, more)
  limits._verify(job, capped, _run(job[4], 256))
  capped['decay_D'] = 32.
  with pytest.raises(ValueError, match='safety limit'):
    limits._verify(job, capped, more)
  ####
  capped['decay_D'] = None
  with pytest.raises(ValueError, match='original cycle'):
    limits._verify(job, capped, _run(job[4], 65, weak=True))
  ####
  more['cycles'][-1]['maximum_p_over_pa'] = 1.025
  with pytest.raises(ValueError, match='Invalid cycle'):
    limits._verify(job, capped, more)
  ####
####


def test_registered_cell_limit_histories_reproduce_the_first_controls():
  data = json.loads(limits.COMPARISON.read_bytes())
  assert data['production_claim_allowed'] is False
  assert data['protocol_sha256'] == sha256(limits.PROTOCOL.read_bytes()).hexdigest()
  assert data['reference_sha256'] == sha256(limits.parent.TABLE.read_bytes()).hexdigest()
  for path in (limits.TABLE, limits.CELLS):
    assert data['sha256'][path.name] == sha256(path.read_bytes()).hexdigest()
  ####
  with limits.parent.TABLE.open(encoding='utf-8') as f:
    parent = {r['input_sha256']: r for r in csv.DictReader(f)}
  ####
  with limits.TABLE.open(encoding='utf-8') as f:
    rows = list(csv.DictReader(f))
  ####
  with limits.CELLS.open(encoding='utf-8') as f:
    history = list(csv.DictReader(f))
  ####
  assert len(rows) == 4 and len({r['input_sha256'] for r in rows}) == 4
  assert all(r['production_allowed'] == 'no' for r in rows+history)
  assert len(history) == sum(len(pair['extended']['cycles']) for pair in data['pairs'])
  for i, (job, pair) in enumerate(zip(limits.jobs(limits.specification()), data['pairs'], strict=True)):
    capped, more = pair['original'], pair['extended']
    assert pair['identical_stations'] == capped['stations'] <= more['stations']
    baseline = parent[limits.canonical_digest(job[3])]
    for k, value in capped['row'].items():
      assert baseline[k] == (str(value) if value is not None else '')
    ####
    assert rows[2*i]['input_sha256'] == limits.canonical_digest(job[3])
    assert rows[2*i+1]['input_sha256'] == limits.canonical_digest(job[4])
    for run in (capped, more):
      check = run['row']
      assert check['maximum_flux_error'] <= job[2]['controls']['flux_limit']
      assert check['completed_cycles'] == len(run['cycles'])
      assert bool(run['decay_D']) == (check['stop'] == limits.parent.trials.DECAY and not check['caution'])
      if run['decay_D']:
        assert run['cycles'][-1]['weak_count'] == 2
        assert run['decay_D'] == pytest.approx(check['still_decay_m'])
      ####
    ####
    for a, b in zip(capped['cycles'], more['cycles'][:len(capped['cycles'])], strict=True):
      assert a == pytest.approx(b)
    ####
  ####
####
