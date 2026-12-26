"""Numerical coverage of the mixed plume, separate from the pure core grids."""

from __future__ import annotations

import csv
import json

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase, design_exit
from exhaust_plume.products._visual_full import full_record, inventory_rows
from exhaust_plume.products.full_regions import solve_full_plume
from scripts.coverage_full import FIXTURE, _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_resolution import GRIDS, LEVELS, METRICS, RESULT, TRIALS, _batch, _validate, attach_checks, jobs, trial_case


def _source():
  source = FullPlumeCase.model_validate_json(FIXTURE.read_bytes())
  return source.with_conditions(ambient_pressure_Pa=design_exit(source).static_pressure_Pa, crosswind_mps=(-3., 4.))
####


def test_refinement_changes_only_mixing_and_respects_input_limits():
  base = _source()
  original = base.model_dump()
  assert base.with_mixing_resolution(*GRIDS[0]) is base
  for rings, stations in GRIDS[1:]:
    trial = base.with_mixing_resolution(rings, stations)
    assert trial.case_id == f'{base.case_id}-mix{rings}x{stations}'
    assert trial.profile.nodes == rings and trial.tail_stations == stations
    assert trial.model_dump(exclude={'profile', 'case_id', 'tail_stations'}) == base.model_dump(
      exclude={'profile', 'case_id', 'tail_stations'})
    assert trial.march == base.march and trial.verification_rings == base.verification_rings
  ####
  for bad in ((0, 161), (True, 641), (64, 1), (257, 161), (128, 10001)):
    with pytest.raises(ValueError):
      base.with_mixing_resolution(*bad)
    ####
  ####
  with pytest.raises(ValueError, match='radial mixing'):
    base.model_copy(update={'profile': None}).with_mixing_resolution(32, 161)
  ####
  assert base.model_dump() == original
####


def test_each_table_matches_a_fresh_angled_wind_solve_and_refuses_stale_sources():
  case = _source()
  primary = full_record(solve_full_plume(case))
  assert primary['route'] == 'matched'
  primary['inventory'] = _round(primary['inventory'])
  rows = _batch([[(case, canonical_digest(case), primary['route'])]])
  assert len(rows) == len(TRIALS)*len(LEVELS)
  attach_checks([primary], _validate(rows, [primary]))
  for grid, trial in zip(TRIALS, primary['resolution'], strict=True):
    resolved = solve_full_plume(trial_case(case, *grid))
    report = full_record(resolved)
    assert resolved.audit.maximum_error < 1.e-8
    assert report['plume_end_m'] == pytest.approx(primary['plume_end_m'], rel=1.e-5)
    targets = [r for r in inventory_rows(report) if r['part'] in ('retained', 'minimum')]
    assert [r['at_least'] or 0. for r in targets] == list(LEVELS)
    assert [_round([r[k] for k in METRICS]) for r in targets] == trial
  ####
  for change in ({'grid_family': 'other'}, {'end_m': 0.}, {'at_least': .99}, {'trial_digest_sha256': 'invalid'}, {'rings': 127},
                 {'route': 'rejected'}, {'max_mach': float('nan')}, {'max_relative_flux_error_bound': 1.}):
    with pytest.raises(ValueError):
      attach_checks([primary], csv_text([{**rows[0], **change}, *rows[1:]]))
    ####
  ####
  with pytest.raises(ValueError, match='Missing resolution grid'):
    attach_checks([primary], csv_text(rows[:-len(LEVELS)]))
  ####
  with pytest.raises(ValueError, match='Wrong primary'):
    attach_checks([primary], csv_text([{**rows[0], 'end_m': 2*rows[0]['end_m']}, *rows[1:]]))
  ####
  with pytest.raises(ValueError, match='Failed to reproduce'):
    _validate([{**rows[0], 'end_m': 2*rows[0]['end_m']}, *rows[1:]], [primary])
  ####
####


def test_alternate_rejection_keeps_the_hole_without_fabricating_a_zero_size():
  case = _source()
  rec = full_record(solve_full_plume(case))
  rec['inventory'] = _round(rec['inventory'])
  rows = _batch([[(case, canonical_digest(case), rec['route'])]])
  last = {k: rows[-1][k] for k in ('case_id', 'grid_family', 'rings', 'tail_stations', 'source_digest_sha256', 'trial_digest_sha256')}
  rows[-len(LEVELS):] = [{**last, 'route': 'rejected'}]
  attach_checks([rec], csv_text(rows))
  assert rec['resolution'][-1] is None and rec['resolution'][0]
  rows[-1]['end_m'] = 0.
  with pytest.raises(ValueError, match='rejected grid'):
    attach_checks([rec], csv_text(rows))
  ####
####


def test_all_archived_grids_are_bound_to_the_sources_and_their_native_properties():
  text = (COVERAGE/'full.html').read_text(encoding='utf-8')
  raw = text.split('<script id="full-data" type="application/json">', 1)[1].split('</script>', 1)[0]
  records = json.loads(raw)['cases']
  cached = {r['case_id']: r.pop('resolution') for r in records if r['route'] != 'free'}
  assert len(cached) == 1604 and all('resolution' not in r for r in records)
  assert {case.case_id for batch in jobs() for group in batch for case, _, _ in group} == set(cached)
  attach_checks(records, RESULT.read_text(encoding='utf-8'))
  assert cached == {r['case_id']: r['resolution'] for r in records if r['route'] != 'free'}
  with RESULT.open(encoding='utf-8') as stream:
    counts = {g: [0, 0] for g in TRIALS}
    for row in csv.DictReader(stream):
      trial = counts[row['grid_family'], int(row['rings']), int(row['tail_stations'])]
      if row['route'] == 'rejected':
        trial[1] += 1
      elif float(row['at_least']) == 0.:
        trial[0] += 1
      ####
    ####
  ####
  assert all(outcomes == [1579, 25] for outcomes in counts.values())
  for trials in cached.values():
    if trials[0]:
      # The same concentration boundaries should keep the two finest
      # aligned grids close, even for the narrowest high-exhaust regions.
      assert all(trials)
      for coarse, fine in zip(trials[-2], trials[-1], strict=True):
        assert coarse[0] == fine[0]
        assert coarse[1] == pytest.approx(fine[1], rel=5.e-5)
        for key in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'volume_mean_temperature_K', 'volume_mean_mach'):
          i = METRICS.index(key)
          assert coarse[i] == pytest.approx(fine[i], rel=5.e-4)
        ####
      ####
    else:
      assert not any(trials)
    ####
    for levels in trials:
      if levels is None:
        continue
      ####
      ordered = [levels[0], *reversed(levels[1:])]
      for outer, inner in zip(ordered, ordered[1:]):
        assert all(inner[j] <= outer[j]*(1.+1.e-7) for j in range(5))
      ####
    ####
  ####
####
