"""Recheck the stop rule, unchanged prefix and conserved outlets of long zero-rate controls."""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import discharge
from exhaust_plume.models.shock_train import mixed
from scripts import validate_undamped_trains as study


def _rows(path):
  with path.open(encoding='utf-8', newline='') as stream:
    return list(csv.DictReader(stream))
  ####
####


def test_zero_rate_extensions_change_only_the_two_limits_and_keep_every_failed_launch():
  spec = study.specification()
  old = study._original()
  assert Counter(r['stop'] for r in old.values()) == {
    'max-cell-limit': 28, 'axial-sonic-limit': 13, 'contact': 7, 'outlet-check': 2,
  }
  jobs = list(study.jobs(spec))
  assert len(jobs) == 28
  assert {canonical_digest(j[3]) for j in jobs} == {k for k, v in old.items() if v['stop'] == 'max-cell-limit'}
  for source, label, _, before, after in jobs:
    record = old[canonical_digest(before)]
    assert source.case_id == record['source_id'] and label == record['trial']
    assert before.march.max_cells == 64 and before.march.radial_relaxation == 0.
    assert before.march.rings in (32, 64)
    assert after.march.max_cells == 16384 and after.march.max_steps == 10_000_000
    data = after.model_dump()
    data['march'].update(max_cells=before.march.max_cells, max_steps=before.march.max_steps)
    assert data == before.model_dump()
  ####
  with pytest.raises(ValueError, match='Missing or altered'):
    study.assemble(spec, jobs[:-1], [])
  ####
####


def test_streamed_pressure_repeats_a_sonic_face_start_without_artificial_expansion():
  first = next(j[3] for j in study.jobs(study.specification()) if isinstance(j[3].march, mixed.SonicFaceStart))
  data = first.model_dump()
  data['march'].update(max_cells=3, rings=12)
  cfg = type(first).model_validate(data)
  source = discharge(cfg)
  original, _ = mixed.solve_mixed_train(source.design, cfg.ambient_pressure_Pa, cfg.march)
  new = study.tail.stream(cfg, rows=7)
  assert new['stop'] == original.stop.value == 'max-cell-limit'
  assert new['stations'] == len(original.sections.x_m)
  assert new['completed_cycles'] == len(original.cells) == 3
  for record, cell in zip(new['cycles'], original.cells, strict=True):
    assert record['end_station'] == cell.end_station
    assert record['weak_count'] == cell.weak_count
    assert record['peak'] == pytest.approx(cell.peak_departure_ratio)
    assert record['outlet_total_Pa'] == pytest.approx(cell.outlet_total_pressure_Pa)
    assert record['outlet_mass_kgps'] == pytest.approx(cell.outlet_mass_flow_kgps)
    assert record['outlet_thrust_N'] == pytest.approx(cell.outlet_axial_thrust_N)
    assert record['outlet_energy_W'] == pytest.approx(cell.outlet_energy_flow_W)
  ####
####


def test_incomplete_or_cautioned_pairs_cannot_establish_a_distance_ratio():
  row = dict(source_id='test', design_mach=2., beta=1.85, rings=32, stop='pressure-oscillation-decayed',
             decay_D=10., completed_cycles=79)
  fine = dict(row, rings=64, decay_D=15., completed_cycles=237)
  a, = study._pairs([row, fine])
  assert a['paired'] and a['cycle_ratio'] == 3. and a['decay_ratio'] == 1.5
  for reason in ('pressure-oscillation-decayed', 'step-limit', 'max-cell-limit'):
    b, = study._pairs([dict(fine, stop=reason, decay_D=None), row])
    assert b['paired'] is False and b['stop_64'] == reason and b['cycles_64'] is None
    assert b['cycle_ratio'] is None and b['decay_ratio'] is None
  ####
  with pytest.raises(ValueError, match='Missing'):
    study._pairs([row])
  ####
  with pytest.raises(ValueError, match='repeated'):
    study._pairs([row, row])
  ####
####


def test_archived_extension_conserves_each_face_and_never_labels_a_budget_stop_as_decay():
  summary = json.loads(study.SUMMARY.read_bytes())
  spec = study.specification()
  assert summary['protocol_sha256'] == spec[0]['digest'] and summary['production_claim_allowed'] is False
  assert summary['sha256'] == {p.name: sha256(p.read_bytes()).hexdigest() for p in (study.RUNS, study.PAIRS, study.CYCLES)}
  jobs = list(study.jobs(spec))
  rows = _rows(study.RUNS)
  by_key = {r['original_sha256']: r for r in rows}
  prior = study._original()
  assert summary['trials'] == len(rows) == len(by_key) == len(prior) == 50
  assert summary['extensions'] == sum(r['extended'] == 'True' for r in rows) == len(jobs)
  assert len(summary['extended_runs']) == len(jobs)
  for original, r in prior.items():
    item = by_key[original]
    assert item['source_id'] == r['source_id'] and item['rings'] == r['rings']
    assert item['earlier_stop'] == r['stop'] and item['earlier_cycles'] == r['completed_cycles']
    assert item['production_allowed'] == 'no'
    if r['stop'] != 'max-cell-limit':
      assert item['extended'] == 'False' and not item['input_sha256']
      assert item['stop'] == r['stop'] and item['completed_cycles'] == r['completed_cycles']
      assert not item['decay_D']
    ####
  ####
  histories = defaultdict(list)
  for c in _rows(study.CYCLES):
    histories[c['source_id'], int(c['rings'])].append(c)
  ####
  assert len(histories) == len(jobs)
  assert summary['cycles'] == sum(len(c) for c in histories.values())
  for job, run in zip(jobs, summary['extended_runs'], strict=True):
    source, label, bounds, before, after = job
    item = by_key[canonical_digest(before)]
    assert canonical_digest(after) == item['input_sha256'] == run['input_sha256']
    assert item['source_id'] == source.case_id and label == run['trial']
    assert item['stop'] == run['stop'] and run['earlier_cycles'] == 64
    assert run['maximum_flux_error'] <= bounds['controls']['flux_limit']
    cells = histories[source.case_id, after.march.rings]
    assert len(cells) == int(item['completed_cycles']) == run['completed_cycles']
    e = discharge(after)
    original_flux = dict(mass=e.mass_flow_kgps, thrust=e.impulse_mps*e.mass_flow_kgps, energy=e.energy_W)
    weak, last, path = 0, 0, 0.
    for i, c in enumerate(cells, 1):
      assert c['production_allowed'] == 'no' and int(c['index']) == i
      assert (c['original'] == 'True') == (i <= 64)
      assert last < int(c['end_station']) < int(item['stations'])
      assert path < float(c['path_D']) <= float(c['reference_end_D'])
      last, path = int(c['end_station']), float(c['path_D'])
      for k, unit in (('mass', 'kgps'), ('thrust', 'N'), ('energy', 'W')):
        assert float(c['outlet_'+k+'_'+unit]) == pytest.approx(original_flux[k], rel=2.e-7)
        jump = c[k+'_change']
        assert (jump == '') if i == 1 else 0. <= float(jump) <= 2.*bounds['controls']['flux_limit']
      ####
      assert weak < after.march.persistence_cells
      peak = max(abs(float(c[k])-1.) for k in ('minimum_p_over_pa', 'maximum_p_over_pa'))
      assert peak == pytest.approx(float(c['peak']), abs=1.e-7)
      weak = weak+1 if float(c['peak']) <= after.march.pressure_tolerance else 0
      assert weak == int(c['weak_count'])
    ####
    reached = weak == after.march.persistence_cells
    assert reached == (item['stop'] == 'pressure-oscillation-decayed')
    assert bool(item['decay_D']) == (reached and not run['caution'])
    if item['decay_D']:
      assert float(item['decay_D']) == pytest.approx(path)
    ####
  ####
  pairs = _rows(study.PAIRS)
  assert len(pairs) == len({r['source_id'] for r in pairs}) == 25
  assert summary['paired'] == sum(r['paired'] == 'True' for r in pairs)
  assert summary['endpoints'] == sum(bool(r['decay_D']) for r in rows)
  for r in pairs:
    for n in ('32', '64'):
      run, = [v for v in rows if v['source_id'] == r['source_id'] and v['rings'] == n]
      assert r['decay_D_'+n] == run['decay_D'] and r['stop_'+n] == run['stop']
    ####
    if r['paired'] == 'True':
      assert float(r['cycle_ratio']) == pytest.approx(int(r['cycles_64'])/int(r['cycles_32']))
      assert float(r['decay_ratio']) == pytest.approx(float(r['decay_D_64'])/float(r['decay_D_32']))
    else:
      assert not r['cycle_ratio'] and not r['decay_ratio']
    ####
  ####
####
