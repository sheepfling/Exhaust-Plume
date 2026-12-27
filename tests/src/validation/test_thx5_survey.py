"""Numerical and source checks for the optical plume width comparison."""

import collections
from hashlib import sha256
import json
from math import sqrt
from zipfile import ZipFile

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts import extract_thx5_survey as extract
from scripts import validate_thx5_survey as study


@pytest.fixture(scope='module')
def review():
  protocol, observations = study.records()
  report = json.loads(study.REPORT.read_bytes())
  return protocol, observations, report
####


def test_surveys_match_the_observation_register_and_prior_subset(review):
  protocol, records, report = review
  index = extract.verify_tables()
  assert report['protocol_sha256'] == sha256(extract.PROTOCOL.read_bytes()).hexdigest()
  assert report['observations_sha256'] == sha256(extract.INDEX.read_bytes()).hexdigest()
  assert len(index['members']) == len({m['path'] for m in index['members']}) == 80
  assert len(protocol['points']) == len(records) == len(report['cases']) == 13
  assert index['velocity_rows'] == 48134
  assert index['paired_raman_rows'] == 1364
  assert {k for k, v in records.items() if not v['piv']} == {'1404'}
  assert {k for k, v in records.items() if not v['optical']} == {'2004'}
  assert {r['survey'] for r in records['1405']['optical']} == {'centerline2', 'centerline', 'radial', 'lipline'}
  assert all(r['target_D'] not in ('16', '20') for group in records['2004']['piv'].values() for r in group)
  subset = extract.DIR.parent/'nasa_thx5_smc020_2001_v1.zip'
  present = []
  with ZipFile(subset) as archive:
    for source in index['members']:
      name = 'source_members/'+source['path']
      if name in archive.namelist():
        assert source['sha256'] == sha256(archive.read(name)).hexdigest()
        present.append(name)
      ####
    ####
  ####
  assert len(present) == 3
  assert study.render(report) == study.PAGE.read_text(encoding='utf-8')
  assert study.as_json(report) == study.REPORT.read_text(encoding='utf-8')
####


def test_only_complete_pressure_comparisons_can_display_counts(review):
  protocol, observations, report = review
  for item in report['cases']:
    ident = item['point']
    case = FullPlumeCase.model_validate_json(json.dumps(item['input']), strict=True)
    assert case == study.launch(protocol, ident, observations[ident]['optical'])
    assert canonical_digest(case) == item['digest']
    assert case.ambient_temperature_K == (293. if ident == '2004' else np.median([
      float(r['ambient_K']) for r in observations[ident]['optical'] if r['survey'] == 'radial']))
    assert [(v['nodes'], v['stations']) for v in item['runs']] == [(32, 161), (64, 641), (128, 1281)]
    assert all(v['flux_error_bound'] <= 1.e-11 for v in item['runs'])
    geo = [v['geometry'] for v in item['runs']]
    assert all(v['whole_path_D'] > v['ten_path_D'] > 24. for v in geo)
    assert all(v['ten_width_m'] < v['width_m'] for v in geo)
    trials = item['trials']
    if ident in ('1404', '1664'):
      assert (item['route'], len(trials)) == ('bulk', 9)
      assert all(v['cells'] is None and v['pressure_end_m'] is None for v in geo)
      stops = collections.Counter(t['stop'] for t in trials)
      assert stops['axial-sonic-limit'] == (1 if ident == '1404' else 9)
      local = item['initial']
      assert len(local) == 11 and {t['rings'] for t in local} == {384, 448, 512, 640, 768, 1024}
      assert all(t['reference_decay_m'] is None and t['cells'] == 0 for t in local)
      assert all(t['flux_error_bound'] <= 1.e-11 and t['final_min_axial_mach'] > 1.001 for t in local)
      stopped = [t for t in local if t['stop'] == 'axial-sonic-limit']
      if ident == '1404':
        assert len(stopped) == 7
        assert all(t['rings'] >= 512 and t['final_ring_from_axis'] == 1 for t in stopped)
        assert all(1.0755 < t['last_reference_D'] < 1.0764 for t in stopped)
        assert {t['cells'] for t in trials if t['decay_reference_D'] is not None} == {18, 19}
        assert next(t for t in trials if t['rings'] == 512)['decay_reference_D'] is None
      else:
        assert len(stopped) == 11
        assert all(.351 < t['last_reference_D'] < .352 for t in stopped)
        assert all(.18 < t['final_outer_r_over_R'] < .20 and t['final_ring_mach'] > 1.03 for t in stopped)
      ####
    else:
      assert (item['route'], trials, item['initial']) == ('matched', [], [])
      assert all(v['cells'] == v['pressure_end_m'] == 0 for v in geo)
    ####
  ####
####


def test_velocity_and_temperature_crossings_are_distinct_and_right_censored():
  # Interpolate independently on both sides. A weak secondary maximum gives two crossings.
  v = [[-2, 0, 0], [-1, 10, 10], [0, 10, 10], [1, 0, 0], [2, 6, 0], [3, 0, 0]]
  assert study.velocity_width(v, 1) == pytest.approx(1.5+2.+1./6)
  assert study.velocity_width(v, 2) == pytest.approx(2.)
  assert study.velocity_width(v[:-1], 1) is None
  v[-1][1] = None
  assert study.velocity_width(v, 1) is None
  assert study.hot_radius([(0, 600), (1, 500), (2, 300)], 300) == 1.25
  assert study.hot_radius([(0, 600), (1, 500)], 300) is None
  assert study.hot_radius([(0, 270), (1, 290)], 300) is None
  with pytest.raises(ValueError, match='Non-increasing'):
    study.hot_radius([(0, 600), (1, 500), (1, 350)], 300)
  ####
####


def test_pressure_product_uses_only_the_dense_acquisition(review):
  _, observations, report = review
  dense = [r for r in observations['1664']['optical'] if r['date'] == '20Nov19' and r['survey'] == 'centerline']
  trace = next(c for c in report['cases'] if c['point'] == '1664')['profiles']['pressure']
  assert len(dense) == len(trace) == 65
  for row, (x, value, model, bound) in zip(dense, trace, strict=True):
    assert x == float(row['x_D'])
    ref = float(row['ambient_K'])*float(row['ambient_kgm3'])
    assert value == pytest.approx(float(row['mean_K'])*float(row['mean_kgm3'])/ref, rel=5.e-9)
    assert bound == pytest.approx(float(row['std_K'])*float(row['std_kgm3'])/ref, rel=5.e-9)
    assert 0 < model <= 1.000001
  ####
  assert trace[2][0] == .375 and trace[2][1] > 1.65 and trace[2][2] < .9
  assert not any(c['profiles']['pressure'] for c in report['cases'] if c['point'] != '1664')
####


def test_summary_uses_equal_weight_per_setting_and_carries_missing_pairs(review):
  _, _, report = review
  matched = [c for c in report['cases'] if c['route'] == 'matched' and c['point'] != '2001']
  assert len(matched) == 10
  for channel, key in [('velocity_width_D', 'speed_width'), ('hot_radius_D', 'hot_radius'), ('axis_mps', 'axis')]:
    scores = report['comparison']['additional_matched'][channel]
    arrays = [c['profiles'][key] for c in matched if c['profiles'][key]]
    errors = [[b-a for _, a, b in rows if a is not None and b is not None] for rows in arrays]
    assert scores['settings'] == len(errors)
    assert scores['requested'] == sum(map(len, arrays))
    assert scores['pairs'] == sum(map(len, errors))
    assert scores['bias'] == pytest.approx(np.mean([np.mean(e) for e in errors]), abs=1.e-5)
    assert scores['rms'] == pytest.approx(sqrt(np.mean([np.mean(np.square(e)) for e in errors])), abs=1.e-5)
  ####
  widths = report['comparison']['additional_matched']['velocity_width_D']
  assert widths['pairs'] == 87 and widths['requested'] == 88
  assert widths['rms'] == pytest.approx(.348, abs=.001)
####


def test_recompute_a_heated_comparison_on_the_finest_mixing_grid(review):
  protocol, observations, report = review
  live = study.evaluate(protocol, '1402', observations['1402'], finest_only=True)
  saved = next(c for c in report['cases'] if c['point'] == '1402')
  assert study._rounded(live) == {**saved, 'runs': saved['runs'][-1:]}
####
