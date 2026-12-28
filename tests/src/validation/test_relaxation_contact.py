"""Trace every supplemental pressure field back to an actual contact reversal."""

from __future__ import annotations

from copy import deepcopy
import csv

import pytest

from exhaust_plume.contracts import canonical_digest
from scripts import coverage_pairs as pairs, validate_pressure_ramp as ramp, validate_relaxation_contact as contact


def _read(path):
  with path.open(encoding='utf-8') as stream:
    return list(csv.DictReader(stream))
  ####
####


@pytest.fixture(scope='module')
def data():
  base = ramp.outer.all_studies()
  parents = ramp.parent_jobs()
  trials = ramp.read_study(base)
  final = contact.read_study(trials)
  active = ramp.combine(parents, base, *trials, *final)
  return base, trials, final, active
####


def test_two_sided_operator_changes_neither_the_nozzle_nor_the_trial_controls():
  spec = contact.specification()
  parents = ramp.parent_jobs()
  for i in (0, -1):
    _, _, source, scale, plan = parents[i]
    slow = ramp._ramp(source, ramp.specification()['alternate_steps_per_ring'])
    other = slow.with_mixed_start(1., axial_relaxation=spec['scheme']).model_copy(update={'case_id': source.case_id})
    assert isinstance(other.march, contact.TwoSidedStart)
    assert ramp.outer._boundary(slow) == ramp.outer._boundary(other)
    reference = dict(ramp.trials.cases(slow, plan['atlas'], scale))
    for label, cfg in ramp.trials.cases(other, plan['atlas'], scale):
      copy = cfg.model_dump()
      assert copy['march'].pop('axial_relaxation') == 'two-sided'
      assert copy == reference[label].model_dump()
      assert canonical_digest(cfg) != canonical_digest(reference[label])
    ####
  ####
####


def test_retry_selection_and_study_keep_every_prior_refusal_and_one_field_per_wind(data):
  base, (_, prior), (jobs, latest), (chosen, results) = data
  expected = [k for k, e in prior.items() if any(r['stop'] == 'contact' for r in e['trials']+e['startup_checks'])]
  assert list(latest) == expected == [j[2].case_id for j in jobs]
  assert len(chosen) == len(results) == 221
  assert list(base) == list(results) == [j[2].case_id for j in chosen]
  assert [r['source_id'] for r in _read(contact.BASE/'settings.csv')] == expected
  assert len(_read(contact.BASE/'trials.csv')) == sum(len(v['trials']) for v in latest.values())
  assert len(_read(contact.BASE/'repeatability.csv')) == sum(len(v['startup_checks']) for v in latest.values())
  for key, previous in prior.items():
    active = results[key]
    meta = active['startup']
    assert meta['original']['trials'] == base[key]['trials']
    assert meta['ramp']['trials'] == previous['trials']
    assert (meta['contact'] is not None) == (key in latest)
    possible = [base[key], previous]+([latest[key]] if key in latest else [])
    assert sum(bool(s['fields']) for s in possible) == int(bool(active['fields']))
    pairs._verify_start(key, active, active['fields'], 10)
    if key not in latest:
      continue
    ####
    retry = latest[key]
    assert not previous['fields']
    assert meta['contact']['checks'] == retry['startup_checks']
    assert meta['contact']['trials'] == retry['trials']
    assert meta['contact']['unattempted'] == retry['unattempted']
    good = retry['status'] == 'conditional'
    assert (meta['selected'] == 'contact') == good
    assert active['fields'] == retry['fields']
    if good:
      assert len(retry['trials']) == 10 and len(retry['startup_checks']) == 2
      assert all(s['repeatable'] for s in retry['startup_checks'])
    ####
  ####
  assert sum(bool(e['fields']) for e in results.values()) == sum(
    bool(e['fields']) for src in (base, prior, latest) for e in src.values()
  )
####


def test_join_rejects_an_unrelated_start_and_missing_evidence(data):
  _, _, (_, latest), (_, results) = data
  key = next(iter(latest))
  changed = deepcopy(results[key])
  changed['startup']['contact']['trials'].pop()
  with pytest.raises(ValueError, match='startup'):
    pairs._verify_start(key, changed, changed['fields'], 10)
  ####
  changed = deepcopy(results[key])
  changed['startup']['selected'] = 'unrelated'
  with pytest.raises(ValueError, match='startup'):
    pairs._verify_start(key, changed, changed['fields'], 10)
  ####
####
