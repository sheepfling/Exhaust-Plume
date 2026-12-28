"""An inlet retry must repeat earlier good grids in all four winds."""

from __future__ import annotations

import csv
from hashlib import sha256
import json

import pytest

from scripts import coverage_sonic_face as viewer, validate_sonic_contact as run


def _row(label, values):
  return dict(trial='radial-32', rings=32, input_sha256=label, completed_cycles=18,
              stop=run.face.trials.DECAY, caution=False, **{key+'_decay_m': value for key, value in values})
####


def test_every_wind_and_the_original_pressure_count_are_required():
  winds = tuple(run.face.WINDS.items())
  assert {w for w, _ in winds} == {0., 1., 5., 50.}
  original = _row('a', [(name, 2.) for _, name in winds])
  updated = dict(original, input_sha256='b')

  def compare(row):
    return run._comparison('example', 'prior', original, row, winds, .001)['repeatable']
  ####

  assert compare(updated)
  assert not compare(dict(updated, completed_cycles=17))
  assert not compare(dict(updated, caution=True))
  assert not compare(dict(updated, stop='contact'))
  for _, col in winds:
    for value in (None, 1.9979, 2.0021):
      assert not compare(dict(updated, **{col+'_decay_m': value}))
    ####
    assert compare(dict(updated, **{col+'_decay_m': 2.0019}))
    with pytest.raises(ValueError, match='distance'):
      compare(dict(updated, **{col+'_decay_m': float('nan')}))
    ####
  ####
  for changes in (dict(input_sha256='a'), dict(rings=12), dict(trial='axial')):
    with pytest.raises(ValueError, match='Unpaired'):
      compare(dict(updated, **changes))
    ####
  ####
####


def test_every_refused_long_entrance_preserves_the_earlier_source_and_full_grid():
  parents = run.entrance.read_study()
  applied = run.combined()
  selected = dict(run.groups(parents))
  assert applied.keys() == parents.keys()
  assert set(selected) == {k for k, v in parents.items() if any(r['stop'] == 'contact' for r in v['trials'])}
  assert 'npr-sonic-5' in selected
  direct = dict(run.entrance.selected())
  raw = viewer.PAGE.read_text(encoding='utf-8').split('id="paired-data">')[1].split('</script>')[0]
  page = json.loads(raw)
  results = json.loads(run.REPORT.read_bytes())
  assert results['parent_sha256'] == sha256(run.entrance.REPORT.read_bytes()).hexdigest()
  for k, parent in parents.items():
    study = applied[k]
    if k not in selected:
      assert study == parent and 'contact' not in page['entrances'][k]
      continue
    ####
    match, slow = selected[k]
    before = direct[k][0]
    job, ratio, periods, winds, members = match
    assert ratio is None and periods is None
    assert winds == direct[k][3] and members == direct[k][4]
    pilot = study['contact']
    assert page['entrances'][k]['contact'] == pilot
    assert pilot['original'] == parent['trials']
    assert not parent['fields']
    assert len(pilot['attempts']) == 10+len(slow)
    assert set(slow) == {'radial-12', 'radial-32'} | {r['trial'] for r in parent['trials'] if r['stop'] == 'contact'}
    assert {(c['comparison'], c['trial']) for c in pilot['checks']} == (
      {('slower', t) for t in slow} | {('prior', r['trial']) for r in parent['trials'] if run._clear(r)})
    assert pilot['used'] is (all(run._clear(r) for r in pilot['attempts'])
                             and all(r['repeatable'] for r in pilot['checks']))
    assert bool(study['fields']) == pilot['used']
    earlier = dict(run.face.trials.cases(before[2], before[-1]['atlas']))
    fresh = dict(run.face.trials.cases(job[2], job[-1]['atlas']))
    assert earlier.keys() == fresh.keys()
    for count, table in ((40, fresh), (100, slow)):
      for label, cfg in table.items():
        mode = cfg.model_dump(exclude={'case_id'})
        assert mode['march'].pop('axial_relaxation') == 'two-sided'
        assert mode['march'].pop('pressure_ramp_steps_per_ring') == count
        assert mode == earlier[label].model_dump(exclude={'case_id'})
      ####
    ####
  ####
  with run.CHECKS.open(encoding='utf-8') as stream:
    saved = list(csv.DictReader(stream))
  ####
  assert len(saved) == sum(len(applied[k]['contact']['checks']) for k in selected)
####
