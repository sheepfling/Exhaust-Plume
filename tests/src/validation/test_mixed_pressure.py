"""Check the mixed-inlet comparison against the original digitized pressures."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from math import sqrt

import pytest

from exhaust_plume.contracts import canonical_digest
from scripts import validate_mixed_pressure as study


def read(file):
  with file.open(encoding='utf-8') as stream:
    return list(csv.DictReader(stream))
  ####
####


def rms(values):
  return sqrt(sum(v*v for v in values)/len(values)) if values else None
####


def key(row):
  return float(row['design_mach']), float(row['beta'])
####


def test_design_series_use_the_original_settings_and_controls():
  spec = study.specification()
  launches = list(study.groups(spec))
  assert Counter(item[0]['design_mach'] for item in launches) == {1.: 6, 1.5: 7, 2.: 7}
  assert len({key(item[0]) for item in launches}) == 20
  configs = [case for group in launches for _, case in study.candidates(group)]
  assert len({canonical_digest(c) for c in configs}) == len(configs) == 200
  for case in configs:
    source = study.discharge(case)
    assert source.diameter_m == pytest.approx(1.)
    assert bool(getattr(case.march, 'sonic_inlet', False)) == (source.mach == pytest.approx(1.))
    assert case.march.max_iterations == 60000
    assert case.mixing.core_radius_exponent == 1.
    assert not case.wind_speed
  ####
####


def test_common_grid_scores_keep_stops_and_use_only_complete_groups():
  spec = study.specification()
  report = json.loads(study.REPORT.read_bytes())
  assert report['protocol_sha256'] == sha256(study.PROTOCOL.read_bytes()).hexdigest()
  assert not report['production_claim_allowed']
  for file in (study.TABLE, study.SCORES, study.SIZES):
    assert sha256(file.read_bytes()).hexdigest() == report['sha256'][file.name]
  ####
  pressure = read(study.TABLE)
  assert len(pressure) == 200 and len({t['input_sha256'] for t in pressure}) == 200
  assert Counter(t['stop'] for t in pressure) == report['stops']
  simulations = defaultdict(dict)
  for trial in pressure:
    assert trial['production_allowed'] == 'no'
    if trial['stop'] != study.trials.DECAY:
      assert not trial['still_decay_m'] and not trial['wind_decay_m']
    else:
      assert float(trial['maximum_flux_error']) <= 1.e-8
      assert int(trial['completed_cycles']) >= 2
      assert 0. < float(trial['wind_decay_m']) <= float(trial['still_decay_m'])
    ####
    simulations[key(trial)][trial['trial']] = trial
  ####
  admitted = set()
  assert len(report['surveys']) == len(simulations) == 20
  for item, launch in zip(report['surveys'], study.groups(spec), strict=True):
    assert key(item) == key(launch[0]) and item['source'] == launch[1].model_dump(mode='json')
    rows = simulations[key(item)]
    assert {k: t['input_sha256'] for k, t in rows.items()} == {k: canonical_digest(c) for k, c in study.candidates(launch)}
    assert item['decayed'] == sum(t['stop'] == study.trials.DECAY for t in rows.values())
    allowed = item['decayed'] == 10 and all(t['caution'] == 'False' for t in rows.values())
    assert item['admitted'] == allowed == bool(item['primary'])
    if allowed:
      admitted.add(key(item))
    ####
  ####
  scores = read(study.SCORES)
  sizes = read(study.SIZES)
  assert admitted and Counter(map(key, scores)) == {k: 40 for k in admitted}
  assert Counter(map(key, sizes)) == {k: 60 for k in admitted}
  for row in scores:
    original = simulations[key(row)][row['trial']]
    assert original['completed_cycles'] == row['cells']
    assert 0. <= float(row['coupled_flux_error_bound']) <= 1.e-8
    if float(row['exponent']) == 1.:
      assert original['input_sha256'] == row['input_sha256'] and original['still_decay_m'] == row['decay_D']
    ####
  ####
  primary = {(key(t), t['exponent']): t['input_sha256'] for t in scores if t['primary'] == 'True'}
  assert len(primary) == 4*len(admitted)
  for row in sizes:
    assert row['production_allowed'] == 'no'
    assert row['input_sha256'] == primary[key(row), row['exponent']]
    assert 0. <= float(row['flux_error_bound']) <= 1.e-8
    assert min(float(row[k]) for k in ('length_D', 'width_D', 'volume_D3')) > 0.
  ####
####


def test_measured_columns_and_spacing_errors_are_reproducible():
  report = json.loads(study.REPORT.read_bytes())
  earlier = json.loads(study.ref.RESULT.read_bytes())['surveys']
  summary = report['pressure']
  assert summary['common'][0]['admitted'] == summary['earlier_common'][0]['admitted']
  assert summary['all'][0]['admitted'] == summary['common'][0]['admitted']+summary['newly_supported'][0]['admitted']
  for index, aggregate in enumerate(summary['all']):
    filtered, all_points, spacings = [], [], []
    for row, ref in zip(report['surveys'], earlier, strict=True):
      assert key(row) == key(ref) and row['previous'] == ref['admitted']
      if not row['admitted']:
        continue
      ####
      primary = row['primary'][index]
      assert primary['exponent'] == aggregate['exponent']
      pairs = zip(primary['p_over_pa'], ref['p_over_pa'], ref['eligible'], strict=True)
      values = [(x-y, keep) for x, y, keep in pairs]
      error = rms([d for d, keep in values if keep])
      overall = rms([d for d, _ in values])
      assert primary['all_rms'] == pytest.approx(overall, abs=3.e-7)
      all_points.append(overall)
      if error is not None:
        assert primary['rms'] == pytest.approx(error, abs=3.e-7)
        filtered.append(error)
      else:
        assert primary['rms'] is None
      ####
      n = max(0, min(len(ref['peaks_D']), *(len(u['peaks_D']) for u in row['primary']))-1)
      assert n == primary['common_intervals']
      delta = [x-y for x, y in zip(primary['peaks_D'][:n+1], ref['peaks_D'][:n+1])]
      spacings.extend(b-a for a, b in zip(delta, delta[1:]))
    ####
    assert aggregate['scored'] == len(filtered) and aggregate['admitted'] == len(all_points)
    assert aggregate['equal_survey_rms'] == pytest.approx(rms(filtered), abs=3.e-7)
    assert aggregate['all_equal_survey_rms'] == pytest.approx(rms(all_points), abs=3.e-7)
    assert aggregate['common_intervals'] == len(spacings)
    assert aggregate['spacing_rms_D'] == pytest.approx(rms(spacings), abs=3.e-6)
  ####
####
