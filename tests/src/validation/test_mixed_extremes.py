"""Outer pressure coverage includes every supported launch, failure and skipped trial."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
import csv
import json

import pytest

from scripts import validate_mixed_extremes as outer


@pytest.fixture(scope='module', params=[False, True], ids=['supersonic', 'choked'])
def sample(request):
  sonic = request.param
  jobs = outer.launches(sonic=sonic)
  entries = outer.read_study(sonic=sonic)
  return sonic, jobs, entries
####


def test_outside_range_partitions_sources_and_never_fills_missing_trials(sample):
  sonic, jobs, entries = sample
  assert len(entries) == len(jobs) == (14 if sonic else 207)
  assert not (set(entries) & {j[2].case_id for j in outer.mixed.launches(outer.trials.protocol())})
  with outer._file(outer.SOURCES, sonic).open(encoding='utf-8') as stream:
    table = list(csv.DictReader(stream))
  ####
  assert sum(r['mismatch'] == 'overexpanded' for r in table) == (0 if sonic else 40)
  for (_, _, cfg, _, p), report in zip(jobs, table, strict=True):
    state = outer.mixed.discharge(cfg)
    assert state.branch == ('sonic' if sonic else 'supersonic')
    assert state.pressure_Pa/cfg.ambient_pressure_Pa > 4. or state.pressure_Pa/cfg.ambient_pressure_Pa < .25
    assert cfg.case_id == report['source_id']
    assert cfg.ambient_knudsen <= cfg.knudsen_limit
    item = entries[cfg.case_id]
    missing, checks = item['unattempted'], item['trials']
    assert checks[0]['trial'] == 'radial-12' and checks[1]['trial'] == 'late'
    assert [z['trial'] for z in checks]+missing == p['extension']['order']
    assert len(checks) == int(report['attempted']) and len(missing) == int(report['unattempted'])
    assert all(report[t] == 'not-run' for t in missing)
    first = next((i for i, z in enumerate(checks) if z['stop'] != outer.trials.DECAY or z['caution']), None)
    if first is not None:
      assert len(checks) == max(2, first+1)
      assert checks[first]['trial'] == report['first_issue_trial']
      assert not item['fields'] and not report['still_complete_cells'] and not report['wind_shock_end_m']
    else:
      assert not missing and item['status'] == 'conditional' and '0' in item['fields']
    ####
    for z in checks:
      for w in ('still', 'wind'):
        assert (z[w+'_decay_m'] is not None) == (z['stop'] == outer.trials.DECAY)
      ####
      if z['maximum_flux_error'] is not None:
        assert z['maximum_flux_error'] <= 1.e-8
      ####
    ####
  ####
####


def test_outer_regions_reproduce_pressure_end_and_shared_cell_boundaries(sample):
  sonic, _, entries = sample
  with outer._file(outer.TRANSFERS, sonic).open(encoding='utf-8') as stream:
    transfers = list(csv.DictReader(stream))
  ####
  with outer._file(outer.REGIONS, sonic).open(encoding='utf-8') as stream:
    regions = list(csv.DictReader(stream))
  ####
  fields = {f['case_id']: f for item in entries.values() for f in item['fields'].values()}
  assert len(transfers) == sum(f['complete_cells'] for f in fields.values())
  # Each field has twelve whole, core, layer and concentration rows
  # plus one region for every completed cycle on its own retained grid.
  assert len(regions) == 12*len(fields)+len(transfers)
  for key, f in fields.items():
    cells = [r for r in transfers if r['case_id'] == key]
    assert [int(r['cell']) for r in cells] == list(range(1, f['complete_cells']+1))
    assert float(cells[-1]['end_m']) == f['shock_end_m']
    assert f['decay_earliest_m'] <= f['shock_end_m'] <= f['decay_latest_m']
    assert [cycle[3] for cycle in f['cycles'][-2:]] == [1, 2]
    for a, b in zip(cells[:-1], cells[1:], strict=True):
      assert a['outlet_station'] == b['inlet_station'] and a['end_m'] == b['start_m']
      assert a['outlet_core_width_m'] == b['inlet_core_width_m']
    ####
    for row, values in zip(cells, f['cell_transfers'], strict=True):
      assert [float(row[k]) for k in outer.mixed.gas.TRANSFERS] == values
      assert max(float(row[k]) for k in outer.mixed.gas.BALANCES) <= 1.e-8
    ####
    cuts = [r for r in regions if r['case_id'] == key]
    assert Counter(r['part'] for r in cuts) == Counter(retained=1, core=1, layer=1, band=5, minimum=4, cell=len(cells))
    assert [(r['cell'], r['start_m'], r['end_m']) for r in cuts if r['part'] == 'cell'] == [
      (r['cell'], r['start_m'], r['end_m']) for r in cells
    ]
    assert all(r['source_digest_sha256'] == f['input_digest_sha256'] and r['production_allowed'] == 'no'
               and r['reference_id'] == f['guide_id'] for r in cuts+cells)
  ####
####


def test_early_exit_cannot_suppress_a_valid_trial_or_retain_a_field(sample):
  _, jobs, entries = sample
  job = next(j for j in jobs if entries[j[2].case_id]['unattempted'])
  item = entries[job[2].case_id]
  short = deepcopy(item)
  short['unattempted'].insert(0, short['trials'].pop()['trial'])
  with pytest.raises(ValueError, match='screening stop|early stop'):
    outer._decision(short, job)
  ####
  with pytest.raises(ValueError, match='early stop'):
    outer._decision(dict(item, fields={'0': {}}), job)
  ####
  changed = deepcopy(item)
  changed['trials'][0]['input_sha256'] = '0'*64
  with pytest.raises(ValueError, match='Changed trial'):
    outer._decision(changed, job)
  ####
####


def test_reject_crosswired_pressure_or_unearned_endpoint(sample):
  _, jobs, entries = sample
  job = next(j for j in jobs if any(r['stop'] != outer.trials.DECAY for r in entries[j[2].case_id]['trials']))
  item = deepcopy(entries[job[2].case_id])
  failed = next(r for r in item['trials'] if r['stop'] != outer.trials.DECAY)
  failed['wind_decay_m'] = 12.
  with pytest.raises(ValueError, match='endpoint on a failed'):
    outer._decision(item, job)
  ####
####


def test_changed_settings_or_tables_invalidate_study(tmp_path, monkeypatch):
  report = json.loads(outer.REPORT.read_bytes())
  report['sha256']['regions.csv'] = 'a'*64
  path = tmp_path/'comparison.json'
  path.write_text(json.dumps(report), encoding='utf-8')
  monkeypatch.setattr(outer, 'REPORT', path)
  with pytest.raises(ValueError, match='pressure screen tables'):
    outer.read_study()
  ####
####


def test_pressure_stage_distinguishes_both_initial_trials_from_later_and_last_refusals():
  good = dict(stop=outer.trials.DECAY, caution=False)
  bad = dict(stop='contact', caution=None)
  assert outer._stage([]) is None
  assert outer._stage([good]*10) == 'passed'
  assert outer._stage([good, bad]) == outer._stage([bad, good]) == outer._stage([bad, bad]) == 'initial'
  assert outer._stage([good]*4+[bad]) == 'later'
  assert outer._stage([good]*9+[dict(good, caution=True)]) == 'last'
  for history in ([good], [bad], [good]*7, [bad, good, good], [good]*11):
    with pytest.raises(ValueError, match='trial history'):
      outer._stage(history)
    ####
  ####
####
