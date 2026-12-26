"""Check both registered trajectory comparisons and the model selection criterion."""

from hashlib import sha256
import json
from math import cos, radians, sin

import numpy as np
import pytest

from exhaust_plume.models.plume.full_source import ConvergentNozzle, FullPlumeCase, discharge
from scripts import validate_crosswind as air
from scripts import validate_sonic_crosswind as sonic
from scripts.validate_mixing_profiles import _rounded


@pytest.fixture(scope='module')
def reports():
  assert sha256(air.PROTOCOL.read_bytes()).hexdigest() == '3caa067209cdd92b0fe861e1cb522fac7f59da6e924e20b9dad69c104e4ed2d7'
  assert sha256(sonic.PROTOCOL.read_bytes()).hexdigest() == '74b4aa53ed0b27a94d78b49db37d22536d74c17f29d9787718ef5e3252fa4d6a'
  return _rounded(air.comparison()), _rounded(sonic.comparison())
####


def test_trajectory_comparisons_and_offline_viewer_rebuild(reports):
  first, second = reports
  assert first == json.loads(air.RESULT.read_bytes()) and second == json.loads(sonic.RESULT.read_bytes())
  assert not first['production_claim_allowed'] and not second['production_claim_allowed']
  chart = air.ROOT/'docs/coverage/crosswind.html'
  assert air.render_chart(first, second) == chart.read_text(encoding='utf-8')
####


def test_tp1506_intersection_uses_measured_normal_and_signed_projection(reports):
  report, _ = reports
  params = json.loads(air.PROTOCOL.read_bytes())
  points = air.measurements(params)
  assert set(report['runs']) == {
    'stations-161', 'stations-1601', 'stations-3201', 'equal-temperature', 'crossflow-0.15', 'crossflow-0.6',
    'projected-161', 'projected-1601', 'projected-3201',
  }
  for tag, coefficient in [('primary', .3), ('projected', 1.)]:
    run = report['runs'][report[tag]]
    assert [p['observed'] for p in run['points']] == points
    for p in run['points']:
      row = p['observed']
      case = FullPlumeCase.model_validate_json(json.dumps(p['config']))
      e = discharge(case)
      assert e.branch == 'unchoked' and e.pressure_Pa == case.ambient_pressure_Pa and 0 < p['exit_mach'] < 1
      assert case.mixing.crossflow_coefficient == coefficient
      assert e.mach == pytest.approx(row['ratio']*row['wind_mps']/case.gas.sound_speed_mps(case.ambient_temperature_K))
      phi = radians(row['phi_deg'])
      x, z = p['X_D']-row['X_D'], p['Z_D']-row['Z_D']
      assert x*cos(phi)+z*sin(phi) == pytest.approx(0., abs=2.e-6)
      assert -x*sin(phi)+z*cos(phi) == pytest.approx(p['normal_displacement_D'], abs=2.e-6)
      assert p['projected_ratio'] == pytest.approx(p['speed_ratio']*cos(radians(p['angle_error_deg'])))
      assert p['speed_ratio_error'] == pytest.approx(p['projected_ratio']-row['Uc_Uinf'], abs=1.e-7)
      assert p['maximum_flux_error_bound'] <= 1.e-7
    ####
  ####
  with pytest.raises(ValueError, match='Unbracketed'):
    air.evaluate(air.launch(params, points[0], 161), dict(points[0], X_D=-.1))
  ####
####


def test_glenn_uses_sonic_opening_and_interpolates_all_45_locations(reports):
  _, report = reports
  params = json.loads(sonic.PROTOCOL.read_bytes())
  points = np.loadtxt(sonic.OBSERVATIONS, delimiter=',', skiprows=1)
  assert points.shape == (45, 5) and np.max(abs(points[:, 1:3]-points[:, 3:])) <= .01
  for run in report['runs']:
    if run['tail_stations'] != report['reference_stations']:
      continue
    ####
    assert [g['mach'] for g in run['groups']] == params['fully_expanded_mach']
    for group in run['groups']:
      case = FullPlumeCase.model_validate_json(json.dumps(group['config']))
      source = discharge(case)
      assert isinstance(case.geometry, ConvergentNozzle)
      assert source.mach == 1 and source.branch == 'sonic'
      assert source.diameter_m == pytest.approx(params['diameter_m'])
      assert case.total_pressure_Pa/case.ambient_pressure_Pa == pytest.approx((1+.2*group['mach']**2)**3.5)
      assert case.mixing.crossflow_coefficient == run['coefficient']
      assert group['maximum_flux_error_bound'] <= 1.e-7
      x, z = np.asarray(group['path_XZ_D']).T
      assert np.all(np.diff(x) > 0)
      expected = points[points[:, 0] == group['mach'], 1:3]
      for p, (downwind, height) in zip(group['observations'], expected, strict=True):
        assert (p['X_D'], p['Z_D']) == (downwind, height) and x[0] < downwind < x[-1]
        assert p['axis_Z_D'] == pytest.approx(np.interp(downwind, x, z))
        assert p['peak']['min_D'] <= p['peak']['mid_D'] <= p['peak']['max_D']
      ####
    ####
  ####
####


def test_crossflow_selection_improves_both_experiments_at_every_resolution(reports):
  first, second = reports
  assert len(second['runs']) == 6
  for count in (161, 1601, 3201):
    a, b = (first['runs'][f'{name}-{count}'] for name in ('stations', 'projected'))
    assert (a['inside'], b['inside']) == (5, 16)
    for channel in air.FIELDS:
      assert b['scores']['all'][channel]['rms'] < a['scores']['all'][channel]['rms']
    ####
    older, current = [r for r in second['runs'] if r['tail_stations'] == count]
    assert (older['coefficient'], current['coefficient']) == (.3, 1.)
    assert (older['scores']['inside'], current['scores']['inside']) == (2, 30)
    for baseline, revised in zip([older, *older['groups']], [current, *current['groups']], strict=True):
      assert revised['scores']['axis_D']['rms'] < baseline['scores']['axis_D']['rms']
    ####
    assert current['scores']['axis_D']['points'] == current['scores']['speed_peak_D']['points'] == 45
    # Preserve the negative result. Grid refinement leaves substantial bias.
    assert current['scores']['axis_D']['bias'] > 9.
  ####
####


def test_weak_jet_wind_study_keeps_failed_geometry_out_of_every_export():
  from collections import Counter
  import csv

  from exhaust_plume.contracts import canonical_digest
  from scripts.coverage_turns import ANCHORS, COVERAGE, RESOLUTIONS

  html = (COVERAGE/'wind_limits.html').read_text(encoding='utf-8')
  data = json.loads(html.split('<script id="full-data" type="application/json">')[1].split('</script>')[0])
  with (COVERAGE/'wind_limits_v1.csv').open(encoding='utf-8', newline='') as stream:
    rows = {r['case_id']: r for r in csv.DictReader(stream)}
  ####
  with (COVERAGE/'full_plumes_v1.csv').open(encoding='utf-8', newline='') as stream:
    main = {r['case_id']: r for r in csv.DictReader(stream)}
  ####
  assert len(rows) == len(data['cases']) == 1071
  assert len(data['plots']) == 394
  assert Counter(r['turn_result'] for r in rows.values()) == {
    'unique': 394, 'lip-fold': 587, 'downstream-fold': 89, 'grid-sensitive': 1,
  }
  assert set(rows).intersection(main) == {key for key, r in rows.items() if r['in_main_study'] == 'True'}
  assert len(set(rows).intersection(main)) == 84
  assert {k for k, r in main.items() if r['route'] == 'rejected'} == {
    k for k in rows if k in main and rows[k]['route'] == 'rejected'
  }
  for rec in data['cases']:
    row = rows.pop(rec['case_id'])
    case = FullPlumeCase.model_validate_json(json.dumps(rec['config']), strict=True)
    assert canonical_digest(case) == row['source_digest_sha256'] == rec['source_digest_sha256']
    assert not rec['production_claim_allowed']
    speed = float(row['crosswind_mps'])
    assert speed.is_integer()
    checks = rec['turn']['checks']
    assert [c['stations_requested'] for c in checks] == list(RESOLUTIONS)
    assert row['turn_result'] == rec['turn']['status']
    verified = all(c['separated'] and c['largest_ratio'] < 1 for c in checks)
    assert verified == (speed <= int(row['highest_verified_wind_mps']))
    if speed in ANCHORS:
      other = main[rec['case_id']]
      for k in ('route', 'exit_mass_flow_kgps', 'plume_end_m', 'max_diameter_m', 'volume_m3', 'crosswind_drift_m'):
        assert other[k] == row[k]
      ####
    ####
    if verified:
      assert row['turn_result'] == 'unique'
      assert float(row['relative_error_bound']) <= 1.e-7
      assert data['plots'][rec['plot']]['geometry']
      assert rec['plume_end_m'] > 0 and rec['wave_count'] == 0
    else:
      assert rec['route'] == 'rejected' and rec['plot'] is None
      assert rec['plume_end_m'] is None and rec['wave_count'] is None
      assert 'retained' not in rec and 'ranges' not in rec
      assert all(not row[k] for k in ('plume_end_m', 'max_diameter_m', 'volume_m3', 'max_temperature_K'))
    ####
  ####
  assert not rows
####


def test_local_fold_diagnostic_does_not_replace_the_disk_certificate():
  from exhaust_plume.products.full_regions import sample_sr, sample_xyz, section_frame
  from scripts.coverage_turns import RESOLUTIONS, inspect_turn, turn_status, weak_sources, wind_case

  sources = {r.case_id: r for r in weak_sources()}
  assert len(sources) == 21
  base = sources['npr-round-1.25']
  for speed, result in ((27, 'unique'), (28, 'grid-sensitive'), (29, 'downstream-fold'), (50, 'lip-fold')):
    pairs = [inspect_turn(wind_case(base, speed, n)) for n in RESOLUTIONS]
    checks = [p[0] for p in pairs]
    assert turn_status(checks) == result
    assert all((c.lip_ratio > 1) == (speed > c.lip_limit_mps) for c in checks)
    if speed == 28:
      assert all(c.first_fold_over_d is None for c in checks)
      assert [c.separated for c in checks] == [False, False, True]
    elif speed == 27:
      assert all(c.usable for c in checks)
    else:
      assert all(c.first_fold_over_d is not None and c.largest_ratio >= 1. for c in checks)
      assert all(flow is None for _, flow in pairs)
    ####
  ####
  check, flow = inspect_turn(wind_case(base, 27))
  assert check.usable and check.largest_ratio > .95 and flow is not None
  s = flow.sections
  normal, _ = section_frame(s, flow.case.wind_mps)
  for k in range(len(s.arc_m)):
    for sign in (-1., 1.):
      p = s.center_m[k]+sign*.99*s.radius_m[k]*normal[k]
      a, b = sample_xyz(flow, *p), sample_sr(flow, s.arc_m[k], .99*s.radius_m[k])
      assert a is not None and b is not None and a.zone_id == b.zone_id
    ####
  ####
####
