"""Moving a transfer is a separate sensitivity test. Keep earlier fields and failures."""

from __future__ import annotations

from copy import deepcopy
import csv
import json

import pytest

from scripts import coverage_sonic_face as viewer, validate_sonic_transfer as run


def test_the_later_transfer_cannot_replace_an_earlier_qualified_solution():
  parent = dict(status='conditional', trials=['prior'], fields={'0': 'earlier'},
                contact=dict(original=['original'], used=True))
  later = dict(status='conditional', trials=['new'], fields={'0': 'alternative'},
               transfer=dict(original=['original'], used=True))
  chosen = run.combine({'a': parent}, {'a': later})['a']
  assert chosen['fields'] == parent['fields']
  assert chosen['contact'] == parent['contact']
  assert chosen['transfer']['qualified'] and not chosen['transfer']['used']
  assert 'transfer' not in parent and 'qualified' not in later['transfer']
  with pytest.raises(ValueError):
    run.combine({'a': dict(parent, status='incomplete-pressure')}, {'a': later})
  ####
  for other in (dict(original=['different']), dict(used=False)):
    changed = deepcopy(later)
    changed['transfer'].update(other)
    with pytest.raises(ValueError):
      run.combine({'a': parent}, {'a': changed})
    ####
  ####
####


def test_different_transfer_positions_only_give_a_change_between_two_decay_results():
  wind = [(0, 'still'), (50, 'wind')]
  before = dict(trial='axial', input_sha256='parent', rings=16, buffer_D=.5, axial_refinement=2.,
                handoff_D=3., march_cfl=.55, completed_cycles=19, stop=run.face.trials.DECAY, caution=False,
                still_decay_m=2., wind_decay_m=1.5)
  now = dict(before, handoff_D=4.5, input_sha256='new', completed_cycles=20, wind_decay_m=1.6)
  row, = run.sensitivity('jet', dict(trials=[before]), [now], wind)
  assert row['cycle_change'] == 1 and row['still_relative_change'] == 0.
  assert row['wind_relative_change'] == pytest.approx(1.6/1.5-1.)
  for stop in ('axial-sonic-limit', 'contact'):
    prior = dict(before, stop=stop, still_decay_m=None, wind_decay_m=None)
    row, = run.sensitivity('jet', dict(trials=[prior]), [now], wind)
    assert row['cycle_change'] is row['wind_relative_change'] is row['still_relative_change'] is None
  ####
  for change in (dict(handoff_D=3.), dict(march_cfl=.3), dict(axial_refinement=1.), dict(trial='late')):
    with pytest.raises(ValueError):
      list(run.sensitivity('jet', dict(trials=[before]), [dict(now, **change)], wind))
    ####
  ####
####


def _read(path):
  with path.open(encoding='utf-8') as f:
    return list(csv.DictReader(f))
  ####
####


def test_all_transfer_trials_and_startup_checks_keep_the_same_physical_inputs():
  previous = run.entrance.read_study()
  trials = list(run.groups(previous))
  assert [k for k, _ in trials] == ['npr-sonic-4.6', 'npr-sonic-4.8', 'npr-sonic-5']
  assert len(_read(run.TRIALS)) == 39 and len(_read(run.CHECKS)) == 12 and len(_read(run.CHANGES)) == 30
  chosen = run.combined()
  data = json.loads(run.REPORT.read_bytes())
  page = json.loads(viewer.PAGE.read_text(encoding='utf-8').split('id="paired-data">')[1].split('</script>')[0])
  earlier_jobs = dict(run.entrance.selected())
  for key, ((job, _, _, winds, refs), slow) in trials:
    item = chosen[key]
    history = item['transfer']
    assert page['entrances'][key]['transfer'] == history
    assert len(history['attempts']) == 13
    assert history['original'] == previous[key]['trials']
    assert history['qualified'] == (key in data['studies'])
    assert history['used'] == (history['qualified'] and not item.get('contact', {}).get('used'))
    assert len(history['checks']) == 4
    assert {(c['comparison'], c['trial']) for c in history['checks']} == {
      ('prior-late', 'radial-16'), ('slower', 'radial-12'), ('slower', 'radial-32'), ('slower', 'radial-64'),
    }
    assert history['qualified'] == (all(map(run.contact._clear, history['attempts']))
                                    and all(c['repeatable'] for c in history['checks']))
    if history['qualified']:
      branch = data['studies'][key]
      for point in branch['fields'].values():
        assert point['cycles'][-1][3] == 2 and point['cell_error_bound'] <= 1.e-8
        assert point['input']['march']['mixed_handoff_diameters'] == 4.5
      ####
    ####
    original, _, _, older_winds, older_refs = earlier_jobs[key]
    assert winds == older_winds and refs == older_refs
    first = dict(run.face.trials.cases(original[2], original[-1]['atlas']))
    new = dict(run.face.trials.cases(job[2], job[-1]['atlas']))
    assert set(slow) == {'radial-12', 'radial-32', 'radial-64'}
    for rate, table in ((40, new), (100, slow)):
      for label, cfg in table.items():
        expected = first[label].model_dump(exclude={'case_id'})
        expected['march'].update(axial_relaxation='two-sided', pressure_ramp_steps_per_ring=rate,
                                 mixed_handoff_diameters=6. if label == 'late' else 4.5)
        assert cfg.model_dump(exclude={'case_id'}) == expected
      ####
    ####
  ####
####


def test_each_successful_transfer_has_a_complete_chain_even_when_an_earlier_shape_takes_priority():
  data = json.loads(run.REPORT.read_bytes())
  chains = _read(run.TRANSFERS)
  fields = {f['case_id']: f for item in data['studies'].values() for f in item['fields'].values()}
  assert set(fields) == {row['case_id'] for row in chains}
  for key, field in fields.items():
    rows = [r for r in chains if r['case_id'] == key]
    assert len(rows) == field['complete_cells']
    assert [r['weak_count'] for r in rows[-2:]] == ['1', '2']
    assert all(max(float(row[k]) for k in run.face.mixed.gas.BALANCES) <= 1.e-8 for row in rows)
    assert all(row['source_digest_sha256'] == field['input_digest_sha256'] for row in rows)
    for previous, current in zip(rows, rows[1:]):
      assert previous['outlet_station'] == current['inlet_station']
      assert previous['end_m'] == current['start_m']
    ####
  ####
####
