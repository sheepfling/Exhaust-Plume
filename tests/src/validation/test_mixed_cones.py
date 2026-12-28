"""Delayed transfer through the two failed cone entrances is a separate sensitivity study."""

from __future__ import annotations

from copy import deepcopy
import csv
import json

import pytest

from scripts import validate_mixed_cones as cones


@pytest.fixture(scope='module')
def studies():
  return cones.read_study()['launches']
####


def test_both_handoff_choices_converge_on_the_fine_grids_with_fixed_spacing(studies):
  original = cones.mixed.read_study()['launches']
  assert set(studies) == {'T2-cone9-G2-P2', 'alt-cone-10km'}
  assert all(not original[k]['fields'] for k in studies)
  for key, result in studies.items():
    trials = result['trials']
    assert result['status'] == 'conditional'
    assert len(trials) == 15 and set(result['fields']) == {'0', '50'}
    assert min(t['completed_cycles'] for t in trials) == (16 if key == 'T2-cone9-G2-P2' else 17)
    assert max(t['completed_cycles'] for t in trials) == 19
    base = 4. if key == 'T2-cone9-G2-P2' else 3.
    for i, rings in enumerate((12, 16, 24, 32, 48, 64)):
      for t, multiple in ((trials[i], 1.5), (trials[i+6], 2.)):
        assert t['rings'] == rings and t['handoff_D'] == base*multiple
        assert t['buffer_D'] == base/2 and t['axial_refinement']*base == pytest.approx(1.)
        if rings >= 48:
          assert t['completed_cycles'] == 19
        ####
      ####
    ####
    for t in trials:
      assert t['stop'] == cones.trials.DECAY and not t['caution']
      assert t['maximum_flux_error'] < 1.e-8 and t['stationary_residual'] < 1.e-8
      assert t['minimum_outgoing_axial_mach'] > 1.001 and t['maximum_cycle_change'] <= 1.e-7
      assert t['local_enthalpy_error'] <= 1.e-10 and t['local_stagnation_excess'] < .01
    ####
  ####
####


def test_cones_close_all_72_transfers_and_record_dilution_after_decay(studies):
  fields = {f['case_id']: f for record in studies.values() for f in record['fields'].values()}
  with cones.TRANSFERS.open(encoding='utf-8') as stream:
    rows = list(csv.DictReader(stream))
  ####
  with cones.REGIONS.open(encoding='utf-8') as stream:
    regions = list(csv.DictReader(stream))
  ####
  assert len(rows) == 76 and len(regions) == 124
  assert len(fields) == 4
  for f in fields.values():
    cells = [r for r in rows if r['case_id'] == f['case_id']]
    assert [int(r['cell']) for r in cells] == list(range(1, 20))
    assert float(cells[-1]['end_m']) == f['shock_end_m']
    for prev, current in zip(cells[:-1], cells[1:], strict=True):
      assert prev['outlet_station'] == current['inlet_station']
      assert prev['end_m'] == current['start_m']
      assert prev['outlet_core_width_m'] == current['inlet_core_width_m']
    ####
    for row, transfers in zip(cells, f['cell_transfers'], strict=True):
      assert [float(row[k]) for k in cones.mixed.gas.TRANSFERS] == transfers
      assert max(float(row[k]) for k in cones.mixed.gas.BALANCES) <= 1.e-8
    ####
    cuts = [r for r in regions if r['case_id'] == f['case_id']]
    for r in cuts+cells:
      assert r['production_allowed'] == 'no' and r['reference_id'] == f['guide_id']
      assert r['source_digest_sha256'] == f['input_digest_sha256']
    ####
    paths = {float(r['at_least']): float(r['end_m']) for r in cuts if r['part'] == 'minimum'}
    assert f['shock_end_m'] == paths[.5] < paths[.1] < paths[.05] < paths[.01]
  ####
####


def test_delayed_solution_requires_both_winds_and_exact_repeat_of_previous_control(studies):
  job = cones.launches()[0]
  key = job[2].case_id
  previous = cones.mixed.read_study()['launches'][key]
  changed = deepcopy(studies[key])
  changed['fields'].pop('50')
  with pytest.raises(ValueError, match='both wind'):
    cones.verify(changed, previous, job)
  ####
  changed = deepcopy(previous)
  late, = (r for r in changed['trials'] if r['trial'] == 'late')
  late['iterations'] += 1
  with pytest.raises(ValueError, match='did not repeat'):
    cones.verify(studies[key], changed, job)
  ####
####


def test_reject_changed_trial_in_persisted_comparison(monkeypatch, tmp_path):
  new = tmp_path/'result.json'
  data = json.loads(cones.REPORT.read_bytes())
  data['launches']['alt-cone-10km']['trials'][0]['completed_cycles'] += 1
  new.write_text(json.dumps(data), encoding='utf-8')
  monkeypatch.setattr(cones, 'REPORT', new)
  with pytest.raises(ValueError, match='pressure table'):
    cones.read_study()
  ####
####
