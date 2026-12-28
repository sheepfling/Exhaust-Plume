"""Only failures of the inlet relaxation are eligible for the second pressure start."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
import csv

import pytest

from exhaust_plume.contracts import canonical_digest
from scripts import validate_pressure_ramp as ramp, validate_relaxation_contact as contact


def _read(file):
  with file.open(encoding='utf-8') as stream:
    return list(csv.DictReader(stream))
  ####
####


@pytest.fixture(scope='module')
def studies():
  base = ramp.outer.all_studies()
  parents = ramp.parent_jobs()
  repeats, reruns = ramp.read_study(base)
  jobs, selected = ramp.combine(parents, base, repeats, reruns)
  return parents, base, repeats, reruns, jobs, selected
####


def test_only_the_initial_guess_changes_across_both_nozzle_types():
  spec = ramp.specification()
  parents = ramp.parent_jobs()
  for job in (parents[0], parents[-1]):
    _, _, source, scale, plan = job
    original = dict(ramp.trials.cases(source, plan['atlas'], scale))
    alternative = ramp._ramp(source, spec['steps_per_ring'])
    lifted = (*job[:2], alternative, scale, dict(plan, ramp=spec))
    primary = dict(ramp.trials.cases(alternative, plan['atlas'], scale))
    longer = ramp.controls(lifted)
    assert set(primary) == set(original)
    assert len(primary) == 10
    assert list(longer) == ['radial-12', 'radial-32']
    for steps, group in ((40, primary), (100, longer)):
      for name, cfg in group.items():
        actual = cfg.model_dump()
        assert actual['march'].pop('pressure_ramp_steps_per_ring') == steps
        assert actual == original[name].model_dump()
        assert canonical_digest(cfg) != canonical_digest(original[name])
      ####
    ####
  ####
####


def test_preserve_every_original_screen_and_all_ten_checks_for_a_recovered_field(studies):
  parents, base, repeats, reruns, jobs, selected = studies
  assert list(base) == list(selected) == [j[2].case_id for j in parents] == [j[2].case_id for j in jobs]
  assert len(selected) == len(set(selected)) == 221
  stops = set(ramp.specification()['stops'])
  rows = _read(ramp.SOURCES)
  assert list(reruns) == [key for key, src in base.items() if any(r['stop'] in stops for r in src['trials'])]
  assert list(reruns) == [r['source_id'] for r in rows]
  assert len(_read(ramp.TRIALS)) == sum(len(e['trials']) for e in reruns.values())
  assert len(_read(ramp.STARTUPS)) == sum(len(e['startup_checks']) for e in reruns.values())
  for parent, active in zip(parents, jobs, strict=True):
    name = parent[2].case_id
    old, new = base[name], selected[name]
    if name not in reruns:
      assert old == new and active == parent
      continue
    ####
    entry = reruns[name]
    meta = new['startup']
    retained = entry['status'] == 'conditional'
    assert not old['fields'] and 'startup' not in old
    assert entry['repeat_after'] == [r['trial'] for r in old['trials'] if r['stop'] in stops]
    assert entry['reference'] == old['reference'] and entry['scale'] == old['scale']
    assert meta['used'] == retained == bool(new['fields'])
    assert meta['steps_per_ring'] == 40 and meta['alternate_steps_per_ring'] == 100
    primary = entry if retained else old
    assert new['trials'] == primary['trials'] and meta['original']['trials'] == old['trials']
    assert meta['ramp']['status'] == entry['status'] and meta['ramp']['trials'] == entry['trials']
    assert meta['selected'] == ('ramp' if retained else 'original')
    assert meta['contact'] is None and meta['ramp']['unattempted'] == entry['unattempted']
    assert new['fields'] == primary['fields']
    assert (active != parent) == retained
    assert [r['trial'] for r in entry['trials']]+entry['unattempted'] == parent[-1]['extension']['order']
    if retained or entry['status'] == 'startup-sensitive':
      assert len(entry['trials']) == 10
      assert all(r['stop'] == ramp.trials.DECAY and not r['caution'] for r in entry['trials'])
      assert [r['trial'] for r in meta['ramp']['checks']] == ['radial-12', 'radial-32']
      assert all(r['repeatable'] for r in meta['ramp']['checks']) == retained
      if retained:
        assert set(new['fields']) == {'0', '50'}
      ####
    else:
      assert not meta['ramp']['checks'] and not entry['repeat_trials']
    ####
  ####
  assert len(repeats) == len(reruns) > 0
####


@pytest.fixture(scope='module', params=['forward', 'two-sided'])
def outcomes(request, studies):
  jobs, saved = studies[2:4]
  if request.param == 'forward':
    return ramp.BASE, jobs, saved
  ####
  return contact.BASE, *contact.read_study((jobs, saved))
####


def test_startup_repeatability_uses_both_distances_and_the_actual_completed_counts(outcomes):
  _, jobs, saved = outcomes
  for job in jobs:
    entry = saved[job[2].case_id]
    if not entry['startup_checks']:
      continue
    ####
    reference = {r['trial']: r for r in entry['trials']}
    controls = ramp.controls(job)
    for r in entry['startup_checks']:
      original = reference[r['trial']]
      assert canonical_digest(controls[r['trial']]) == r['input_sha256'] != original['input_sha256']
      good = r['stop'] == ramp.trials.DECAY and r['caution'] is False
      good &= r['completed_cycles'] == original['completed_cycles']
      for name in ('still', 'wind'):
        end = r[name+'_decay_m']
        expected = original[name+'_decay_m']
        assert expected == r['first_'+name+'_m']
        error = abs(end-expected)/expected if end is not None else None
        assert r[name+'_relative_difference'] == pytest.approx(error)
        good &= error is not None and error <= .001
      ####
      assert good == r['repeatable']
    ####
    with pytest.raises(ValueError, match='Incomplete independent'):
      ramp._audit(job, dict(entry, repeat_trials={}))
    ####
    corrupted = deepcopy(entry)
    corrupted['startup_checks'][0]['repeatable'] = not corrupted['startup_checks'][0]['repeatable']
    with pytest.raises(ValueError, match='Changed pressure ramp'):
      ramp._audit(job, corrupted)
    ####
  ####
####


def test_no_orphan_cells_and_no_unsupported_field_at_the_handoff(outcomes):
  base, jobs, saved = outcomes
  fields = {f['case_id']: f for e in saved.values() for f in e['fields'].values()}
  transfers = _read(base/ramp.TRANSFERS.name)
  regions = _read(base/ramp.REGIONS.name)
  assert len(transfers) == sum(f['complete_cells'] for f in fields.values())
  # Each field has twelve whole, core, layer and concentration rows
  # plus one region for every completed cycle on its own retained grid.
  assert len(regions) == 12*len(fields)+len(transfers)
  for key, field in fields.items():
    cuts = [r for r in regions if r['case_id'] == key]
    handoffs = [r for r in transfers if r['case_id'] == key]
    assert field['input']['march']['pressure_ramp_steps_per_ring'] == 40
    assert field['input']['march'].get('axial_relaxation') == ('two-sided' if base == contact.BASE else None)
    assert len(handoffs) == field['complete_cells'] >= 2
    assert Counter(r['part'] for r in cuts) == Counter(retained=1, core=1, layer=1, band=5, minimum=4, cell=len(handoffs))
    assert [(r['cell'], r['start_m'], r['end_m']) for r in cuts if r['part'] == 'cell'] == [
      (r['cell'], r['start_m'], r['end_m']) for r in handoffs
    ]
    assert all(r['source_digest_sha256'] == field['input_digest_sha256'] and r['production_allowed'] == 'no'
               for r in cuts+handoffs)
    assert float(handoffs[-1]['end_m']) == field['shock_end_m']
    assert [c[3] for c in field['cycles'][-2:]] == [1, 2]
    for a, b in zip(handoffs[:-1], handoffs[1:], strict=True):
      assert a['end_m'] == b['start_m'] and a['outlet_station'] == b['inlet_station']
      assert a['outlet_core_width_m'] == b['inlet_core_width_m']
    ####
    for r, values in zip(handoffs, field['cell_transfers'], strict=True):
      assert [float(r[k]) for k in ramp.mixed.gas.TRANSFERS] == values
      assert max(float(r[k]) for k in ramp.mixed.gas.BALANCES) <= 1.e-8
    ####
  ####
  job = jobs[0]
  entry = saved[job[2].case_id]
  with pytest.raises(ValueError, match='Changed pressure ramp'):
    ramp._audit(job, dict(entry, repeat_after=[]))
  ####
####
