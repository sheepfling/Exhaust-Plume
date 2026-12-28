"""Headings, signed controls, conserved faces and explicit limits on opposite winds."""

from collections import Counter
from copy import deepcopy
import csv
import json
from math import hypot
import shutil
import subprocess

import pytest

from scripts import coverage_wind_angles as angles, coverage_wind_models as models

KEY = 'round-9-0/under'


def _table(path):
  with path.open(encoding='utf-8', newline='') as stream:
    yield from csv.DictReader(stream)
  ####
####


def _data():
  return json.loads(angles.OUTPUT.read_text(encoding='utf-8').split('id="payload">', 1)[1].split('</script>', 1)[0])
####


def _series(key, v, w):
  return {r['angle']: r for r in angles._decode(_data()['cases'][key]['series'][f'{v}/{w}'])}
####


def _key(row):
  return row['setting'], int(row['vehicle_mps']), int(row['wind_mps']), int(row['from_deg']), row['path']
####


def test_three_direction_table_distinguishes_closed_contours_measured_prefixes_and_refusals():
  rows = list(_table(angles.CARDINALS))
  records = {(r['setting'], int(r['vehicle_mps']), int(r['wind_mps']), int(r['from_deg'])): r for r in rows}
  assert len(rows) == len(records) == 216
  assert Counter(r['direction'] for r in rows) == {'ahead': 72, 'across': 72, 'behind': 72}
  assert Counter(r['ten_open'] for r in rows if r['direction'] == 'behind') == {'True': 39, 'False': 33}
  assert sum(not r['retained_m'] for r in rows) == 3
  page = angles.OUTPUT.with_name('wind_models.html').read_text(encoding='utf-8')
  assert '<script src' not in page and page == models.build()
  study, = json.loads(page.split('id="models">')[1].split('</script>')[0])['studies']
  assert study['fixed'] and len(study['groups']) == 9
  triples = {(g['setting'], p['vehicle'], p['wind']): p['fields'] for g in study['groups'] for p in g['series']}
  assert len(triples) == 72
  for setting, vehicle, wind, series in angles.read():
    assert triples[setting, vehicle, wind] == [r['forward'] for r in series if r['angle'] in (0, 90, 180)]
    for row in series:
      if row['angle'] not in (0, 90, 180):
        continue
      ####
      result = records[setting, vehicle, wind, row['angle']]
      item = row['forward']
      c = item['case']
      assert result['status'] == c['status'] and result['input_sha256'] == c['input_sha256']
      assert result['production_claim_allowed'] == 'False'
      assert result['final_length_m'] == (str(c['final_length_m']) if c['final_length_m'] else '')
      if 'parts' not in item:
        assert not any(result[k] for k in result if k.startswith(('ten_', 'retained_')))
        continue
      ####
      assert result['ten_open'] == str(c['ten_open'])
      assert result['ten_length_m'] == ('' if c['ten_open'] else str(c['ten_end_m']))
      assert float(result['ten_measured_m']) == c['ten_end_m']
      for p in item['parts']:
        part = dict(zip(angles.wind.DETAILS, p, strict=True))
        if part['part'] == 'retained':
          prefix = 'retained_'
        elif part['part'] == 'minimum' and part['at_least'] == .1:
          prefix = 'ten_'
        else:
          continue
        ####
        for key in ('maximum_diameter_m', 'volume_m3', 'end_x_m', 'end_drift_m', 'volume_mean_speed_mps',
                    'volume_mean_mach', 'volume_mean_temperature_K', 'volume_mean_pressure_Pa',
                    'volume_mean_density_kgpm3', 'volume_mean_exhaust_fraction'):
          assert float(result[prefix+key]) == part[key]
        ####
      ####
    ####
  ####
####


def test_each_bearing_and_turn_preserves_the_relative_air_and_the_stopping_decision():
  table = list(_table(angles.CASES))
  source = {_key(r): r for r in table}
  seen = Counter()
  assert len(source) == len(table) == 3816+1217
  for key, v, w, rows in angles.read():
    count = angles._counts(rows)
    assert count['turned'] <= count['allowed'] <= count['attempts']
    assert count['complete'] <= count['ten_closed'] <= len(rows)-count['held']
    for r in rows:
      theta = r['angle']
      for path in ('forward', 'turn'):
        if path not in r:
          continue
        ####
        view = r[path]
        c = view['case']
        ref = source.pop((key, v, w, theta, path))
        assert all(ref[k] == ('' if val is None else str(val)) for k, val in c.items())
        assert c['production_claim_allowed'] is False and len(c['input_sha256']) == 64
        x, y = c['axial_mps'], c['crosswind_mps']
        assert hypot(x-v, y) == pytest.approx(w) and y >= 0.
        assert y == float(ref['air_y_mps']) and x == float(ref['air_x_mps']) + v
        if theta in (0, 90, 180):
          assert (x, y) == {0: (v+w, 0.), 90: (v, w), 180: (v-w, 0.)}[theta]
        ####
        seen[path] += 1
        if 'parts' not in view:
          assert c['status'] in ('outside-coflow-range', 'no-forward-range', 'turn-before-transfer',
                                 'section-overlap', 'reverse-ring-risk')
          assert set(view) == {'case'} and c['final_length_m'] is None and not ref['retained_m']
          seen['held', path] += 1
          continue
        ####
        assert all(0. <= c[k] <= 1.e-7 for k in (*angles.wind.gas.BALANCES, 'gas_error_bound'))
        assert len(view['ends']) == len(view['caps']) == (c['retained_cells'] or 0)
        assert c['occupied_states'] > 0 and c['retained_m'] >= c['ten_end_m'] > 0.
        if path == 'turn':
          assert x < 0. < y and c['oblique_turn'] and c['recirculation_resolved'] is False
          if c['turn_m']:
            assert c['core_transfer_m'] <= c['turn_m'] < c['final_length_m']
          ####
        ####
        if path == 'forward' and x < 0.:
          assert c['final_length_m'] is None and c['ten_open'] == view['through'][2]
          assert not c['return_flow_resolved']
        else:
          assert c['final_length_m'] == c['retained_m'] and not c['ten_open']
        ####
        if c['pressure'] == 'train':
          terms = [r[-1] for r in view['trials']]
          assert len(terms) == c['pressure_trials'] == 10
          assert terms.count(None) == c['censored_pressure_trials']
          if None in terms:
            assert c['decay_earliest_m'] is c['decay_latest_m'] is None
          else:
            assert (c['decay_earliest_m'], c['decay_latest_m']) == (min(terms), max(terms))
          ####
          if not c['shock_end_m']:
            assert c['retained_cells'] < c['source_cells'] and c['final_length_m'] is None
            seen['partial'] += 1
          ####
        else:
          assert not view['trials'] and not view['ends']
        ####
      ####
    ####
  ####
  assert not source and seen['forward'] == 3816 and seen['turn'] == 1217
  assert seen['held', 'turn'] and seen['held', 'forward'] and seen['partial']
####


def test_cycle_handoffs_share_sections_and_conserve_all_four_fluxes():
  cells = {_key(r): (r['input_sha256'], int(r['retained_cells'])) for r in _table(angles.CASES)
           if int(r['retained_cells'] or 0)}
  previous = {}
  for r in _table(angles.FACES):
    key = _key(r)
    i, station, distance = previous.get(key, (0, 0, 0.))
    assert r['input_sha256'] == cells[key][0]
    assert (int(r['cell']), int(r['inlet_station']), float(r['start_m'])) == (i+1, station, distance)
    assert station < int(r['outlet_station']) and distance < float(r['end_m'])
    assert all(0. <= float(r[k]) <= 1.e-7 for k in angles.wind.gas.BALANCES)
    previous[key] = i+1, int(r['outlet_station']), float(r['end_m'])
  ####
  assert {k: v[0] for k, v in previous.items()} == {k: v[1] for k, v in cells.items()}
####


def test_turn_closes_the_dilute_plume_while_the_selected_region_ends_before_reversal():
  wind = _series(KEY, 30, 100)
  forward, after = (wind[120][k]['case'] for k in ('forward', 'turn'))
  assert forward['axial_mps'] == -20. and forward['crosswind_mps'] == pytest.approx(86.60254)
  assert forward['final_length_m'] is None and forward['retained_m'] == pytest.approx(16.378435)
  assert forward['ten_end_m'] == after['ten_end_m'] == pytest.approx(12.497573)
  assert forward['shock_end_m'] == after['shock_end_m'] == pytest.approx(7.2164595)
  assert after['turn_m'] == pytest.approx(33.338661)
  assert after['final_length_m'] == pytest.approx(187.1796)
  assert wind[126]['turn']['case']['turn_m'] and set(wind[146]['turn']) == {'case'}
  assert 'parts' in wind[146]['forward']
  assert 'turn' not in wind[180] and wind[180]['forward']['case']['ten_open']
  assert not wind[107].get('turn') and wind[108]['forward']['case']['axial_mps'] < 0.
####


def test_matching_speed_cancels_tailwind_and_a_weak_jet_can_have_no_field():
  data = _data()['cases']
  def row(key, pair, i):
    return angles._decode(data[key]['series'][pair])[i]['forward']
  ####
  assert row(KEY, '30/25', -1)['case']['axial_mps'] == 5.
  tail = row(KEY, '30/30', -1)['case']
  assert tail['input_sha256'] == tail['parent_sha256'] and tail['ten_end_m'] == pytest.approx(36.92, abs=.01)
  weak = 'round-64-0/pa-101325'
  assert row(weak, '30/100', 0)['case']['status'] == 'outside-coflow-range'
  held = row(weak, '30/100', 24)
  assert held['case']['status'] == 'section-overlap' and set(held) == {'case'}
  other = row('round-4-0/pa-101325', '0/100', -1)['case']
  assert other['inlet'] == 'mixed' and other['retained_cells'] == 15 and other['shock_end_m'] is None
####


def test_offline_render_and_all_shared_pressure_controls(tmp_path):
  page = angles.OUTPUT.read_text(encoding='utf-8')
  data = _data()
  assert '<script src' not in page and angles.render(data) == page
  assert angles.compare_controls(data) == 72
  node = shutil.which('node')
  if node:
    file = tmp_path/'directions.js'
    file.write_text(page.split('<script>', 1)[1].split('</script>', 1)[0], encoding='utf-8')
    subprocess.run([node, '--check', str(file)], check=True)
  ####
  series = data['cases'][KEY]['series']
  batch = angles._decode(series['0/50'])
  batch[0]['forward']['trials'][0][-1] = None
  series['0/50'] = angles._encode(batch)
  with pytest.raises(ValueError, match='Changed shared pressure'):
    angles.compare_controls(data)
  ####
####


def test_roadmap_keeps_the_direction_study_separate_from_the_forward_cut():
  rows = list(_series(KEY, 0, 50).values())
  c = rows[-1]['forward']['case']
  groups = [dict(id='one')]
  fields = [dict(source=KEY, group='one', cross=0., speed=50., ten_end_m=c['ten_end_m'],
                 ten_width_m=c['ten_width_m'], open=c['ten_open'], cells=c['retained_cells'],
                 pressure_end_m=c['shock_end_m'])]
  study = [(KEY, 0, 50, rows)]
  angles.roadmap(groups, fields, study)
  assert fields[0]['angle_page'] == 'wind_angles.html#round-9-0/under/0/50/180/2/turn/end_m/gas'
  assert fields[0]['open'] and groups[0]['angle_sampled'] == 181
  assert groups[0]['angle_complete']+groups[0]['angle_retained'] == 181
  assert 'wind_angles.html' in '\n'.join(angles.summary(fields))
  with pytest.raises(ValueError, match='Repeated bearing series'):
    angles.roadmap(groups, fields, study)
  ####
  other = deepcopy(fields)
  del other[0]['directions']
  other[0]['open'] = False
  with pytest.raises(ValueError, match='Different direction'):
    angles.roadmap(groups, other, study)
  ####
####

def test_sizing_guide_retains_held_bearings_and_both_forward_and_turn_measurements():
  overview = angles.wind.OUTPUT.with_name('overview.html')
  payload = json.loads(overview.read_text(encoding='utf-8').split('id="payload">', 1)[1].split('</script>', 1)[0])
  packed = payload['axisWind']['bearings']
  assert packed['columns'] == list(angles.METRICS)
  assert len(packed['cases']) == 9
  compared = 0
  for k, vehicle, speed, rows in angles.read():
    g = packed['cases'][k]
    original = payload['standard' if g['model'] == 'standard' else 'alternatives'][k]
    assert original['model'] == g['model']
    condensed = g['series'][f'{vehicle}/{speed}']
    for actual, expected in zip(condensed, rows, strict=True):
      reference = [expected[name] for name in ('forward', 'turn') if name in expected]
      for field, detailed in zip(actual, reference, strict=True):
        c = detailed['case']
        assert c['parent_sha256'] == original['fields'][0]['input_digest_sha256']
        assert field['status'] == c['status']
        if 'parts' in detailed:
          summary = [p for p in detailed['parts'] if p[0] in ('minimum', 'retained')]
          assert field['fields'] == [[p[angles.wind.DETAILS.index(k)] for k in packed['columns']] for p in summary]
          assert field['through'] == detailed['through']
          assert field['input_sha256'] == c['input_sha256']
        else:
          assert set(field) == {'status'}
        ####
        compared += 1
      ####
    ####
  ####
  assert compared == 3816+1217
####
