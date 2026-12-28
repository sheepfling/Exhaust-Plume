"""The sizing map must respect the pressure decision and exact survey measurements."""

from copy import deepcopy
import csv
import json
import shutil
import subprocess

import pytest

from scripts import pack_plume_overview as overview


@pytest.fixture(scope='module')
def summary():
  page = overview.render(overview.air.OUTPUT)
  assert all(slot not in page for slot in ('/* SIZING_DATA */', '/* ATLAS */', '/* DRAWING */'))
  payload = json.loads(page.split('id="payload">', 1)[1].split('</script>', 1)[0])
  return page, payload
####


def test_all_settings_keep_standard_and_experimental_measurements_separate(summary):
  data = summary[1]
  assert len(data['standard']) == 441
  assert data['alternatives'].keys() <= data['standard'].keys()
  routes = []
  for key, entry in data['standard'].items():
    alt = data['alternatives'].get(key)
    if 'windows' in entry:
      assert [q['target'] for q in entry['windows']] == list(overview.pairs.RATIOS)
      assert alt is None and 'fields' not in entry
      continue
    ####
    routes.append(entry['fields'][0]['route'])
    if alt is not None:
      assert all(q['route'] == 'train' for q in alt['fields'])
      assert alt['source']['ambient_Pa'] == entry['source']['ambient_Pa']
    ####
    for version in [entry]+([alt] if alt else []):
      assert len(version['fields']) == 4
      for view in version['fields']:
        assert len(view['fields']) == len(view['spans']) == 5
        ends = view['cycle_ends_m']
        if view['route'] == 'train':
          assert len(ends) == len(view['caps']) == view['complete_cells']
          assert ends[-1] == view['shock_end_m']
          assert all(a < b for a, b in zip([0.]+ends[:-1], ends, strict=True))
        elif view['route'] == 'bulk':
          assert not ends and view['complete_cells'] is None and view['shock_end_m'] is None
        else:
          assert not ends and view['complete_cells'] == view['shock_end_m'] == 0
        ####
      ####
    ####
  ####
  assert len(routes) == 369 and routes.count('train') == 49 and routes.count('bulk') == 298
  assert data['standard']['round-4-0/pa-101325']['fields'][0]['route'] == 'bulk'
  assert data['alternatives']['round-4-0/pa-101325']['fields'][0]['route'] == 'train'
####


def test_overview_rejects_detached_cells_changed_winds_and_open_expansion_replacements():
  base = overview.air.read_study(overview.air.OUTPUT)
  example = base['round-9-0/under']
  for key, val in [('complete_cells', 2), ('shock_end_m', None), ('caps', [])]:
    changed = deepcopy(example)
    changed['fields'][1][key] = val
    with pytest.raises(ValueError, match='pressure evidence'):
      overview._entry(changed)
    ####
  ####
  bulk = deepcopy(base['round-4-0/pa-101325'])
  bulk['fields'][0]['complete_cells'] = 0
  with pytest.raises(ValueError, match='pressure evidence'):
    overview._entry(bulk)
  ####
  with pytest.raises(ValueError, match='expansion'):
    overview._entry(base['round-9-0/vacuum'], overview._entry(example))
  ####
  shifted = deepcopy(example)
  shifted['fields'][0]['input']['wind_mps'][1] = 50
  with pytest.raises(ValueError, match='Wrong operating point'):
    overview._entry(shifted)
  ####
  stale = deepcopy(example)
  stale['fields'][3]['cycles'][-1][3] = 1
  with pytest.raises(ValueError, match='last two'):
    overview._entry(stale)
  ####
####


def test_offline_overview_contains_only_inert_data_and_parseable_javascript(summary, tmp_path):
  page = summary[0]
  assert 'const atlas=false;' in page
  assert '<script src' not in page
  assert page.count('<script>') == 1
  node = shutil.which('node')
  if node:
    code = tmp_path/'summary.js'
    code.write_text(page.split('<script>')[1].split('</script>')[0], encoding='utf-8')
    subprocess.run([node, '--check', str(code)], check=True)
  ####
####


def test_signed_guide_preserves_the_four_controls_and_never_closes_a_forward_cut(summary):
  data = summary[1]
  signed = data['axisWind']
  settings = {k for k, s in data['standard'].items() if 'windows' not in s}
  assert settings == signed['cases'].keys() and len(settings) == 369
  assert signed['transverse'] == 50. and signed['speeds'] == [10., 25., 50., 100.]
  success, attempted = 0, 0
  for key, series in signed['cases'].items():
    base = data['standard'][key]['fields']
    for offset, name in enumerate(('fields', 'crossed')):
      for speed, entry in zip(signed['vectors'], series[name], strict=True):
        assert len(entry['fields']) == len(entry['through']) == 5
        assert (entry['status'] == 'mixed-to-thresholds') == (speed >= 0.)
        assert (entry['final_length_m'] is None) == (speed < 0.)
        if speed in (0., 50.):
          ref = base[(2 if speed else 0)+offset]
          assert entry['input_sha256'] == ref['input_digest_sha256']
          assert entry['retained_cells'] == ref['complete_cells']
          for fields, original in zip(entry['fields'], ref['fields'], strict=True):
            assert fields == pytest.approx(original, abs=1.e-12, rel=1.e-7)
          ####
        ####
      ####
    ####
    for speed, entry in zip(signed['speeds'], series['turns'], strict=True):
      attempted += 1
      if entry['status'] == 'mixed-to-thresholds':
        forward = series['crossed'][signed['vectors'].index(-speed)]
        assert entry['input_sha256'] != forward['input_sha256']
        assert 0 < entry['turn_m'] < entry['final_length_m'] == entry['fields'][0][0]
        if not forward['through'][2]:
          assert entry['fields'][2][0] == forward['fields'][2][0]
        ####
        success += 1
      else:
        assert set(entry) == {'status'}
      ####
    ####
  ####
  assert attempted == 1476 and success == 718
####


def test_continuous_axial_balance_reuses_the_primary_discharge_and_uncontracted_cycle_lengths(summary):
  from scripts import pack_axial_sizes as axial

  page, data = summary
  assert 'function straightBalance(' in page and 'id="directProbe"' in page
  with axial.thresholds.TESTS.open(encoding='utf-8') as file:
    primary = {r['setting']: r for r in csv.DictReader(file) if int(r['rings']) == 64
               and int(r['step_divisor']) == int(r['budget_multiplier']) == 1}
  ####
  assert len(primary) == 49
  total = 0
  for key, series in data['axisWind']['cases'].items():
    balance, first = series['balance'], data['standard'][key]['fields'][0]
    cfg = axial.wind.FullPlumeCase.model_validate_json(json.dumps(series['input']), strict=True)
    discharge = axial.discharge(cfg)
    assert cfg.wind_speed == 0
    assert balance['impulse_mps'] == discharge.impulse_mps
    assert balance['mass_flow_kgps'] == discharge.mass_flow_kgps
    assert 0. < balance['development_m'] and balance['scale_m'] > 0.
    assert (balance['transfer_m'] > 0.) == (first['route'] in ('bulk', 'train'))
    ends, peaks, weak = (balance[k] for k in ('cycle_ends_m', 'peak_departures', 'weak_counts'))
    assert len(ends) == len(peaks) == len(weak) == (first['complete_cells'] or 0)
    assert bool(ends) == (first['route'] == 'train')
    if ends:
      measurement = primary.pop(key)
      assert measurement['parent_sha256'] == first['input_digest_sha256']
      assert len(ends) == int(measurement['reference_cells'])
      assert ends[-1] == balance['transfer_m']
      assert ends[-1] == pytest.approx(float(measurement['reference_decay_m']), rel=3.e-7)
      assert all(a < b for a, b in zip(first['cycle_ends_m'], ends, strict=True))
      assert weak[-2:] == [1, 2] and max(peaks[-2:]) <= .01
      total += len(ends)
    ####
  ####
  assert total == 826 and not primary
####


def test_continuous_axial_shortcut_requires_its_profile_and_mixing_limits(summary):
  from scripts import pack_axial_sizes as axial

  data = summary[1]
  key = 'round-9-0/under'
  series = data['axisWind']['cases'][key]
  primary = data['standard'][key]['fields'][0]
  cfg = axial.wind.FullPlumeCase.model_validate_json(json.dumps(series['input']), strict=True)
  with pytest.raises(ValueError, match='shared gas'):
    axial._balance(cfg.with_conditions(crosswind_mps=(50., 0.)), primary)
  ####
  for name in ('temperature_difference_K', 'relative_speed_mps'):
    bounds = cfg.extent.model_copy(update={name: .1})
    with pytest.raises(ValueError, match='does not bound'):
      axial._balance(cfg.model_copy(update={'extent': bounds}), primary)
    ####
  ####
  with pytest.raises(ValueError, match='pressure stations'):
    axial._balance(cfg, dict(primary, cycle_ends_m=primary['cycle_ends_m'][::-1]))
  ####
####


def test_axial_audit_covers_all_straight_winds_and_separates_cuts_from_measured_sections():
  from scripts import pack_axial_sizes as axial

  results = json.loads((axial.wind.COVERAGE/'axial_balance_v1.json').read_bytes())
  assert results['production_claim_allowed'] is False
  assert results['settings'] == 369 and results['fields'] == 3321
  assert results['regions'] == 16605 and results['interrupted'] == 36
  assert results['cells'] == 7334 and results['radii'] == results['disks']*5 > 1200000
  assert results['max_reach_error'] < 2.e-7 and results['max_cell_error'] < 2.e-7
  assert results['max_inner_radius_error'] < 1.e-5 and results['max_rim_error'] < 1.e-5
  assert results['max_native_cut_gap'] < 1.e-4
  assert results['extra_speeds'] == 1845 and results['probes'] > 100000
  assert all(results['max_'+name+'_error'] < 1.e-9 for name in ('momentum', 'exhaust', 'energy'))
  node = shutil.which('node')
  if node:
    check = overview.TEMPLATE.with_name('check_axial_balance.cjs')
    subprocess.run([node, str(check), '--check'], check=True)
  ####
####


def test_extra_straight_winds_compare_real_profiles_at_equal_concentration():
  from scripts import validate_axial_profiles as profiles

  report = json.loads(profiles.OUTPUT.read_bytes())
  reference = json.loads(profiles.OUTPUT.with_name('axial_balance_v1.json').read_bytes())
  for k in ('inputs_sha256', 'calculation_sha256', 'settings'):
    assert report[k] == reference[k]
  ####
  assert report['production_claim_allowed'] is False
  assert tuple(report['velocities_mps']) == profiles.SPEEDS
  assert report['settings'] == 369 and report['fields'] == 1107
  assert (report['comparison_cuts'], report['speed_cuts']) == (355, 383)
  assert report['cycles'] == 2478 and report['regions'] == 5535
  assert report['disks'] == 7749 and report['radii'] == report['probes'] == 38745
  assert report['max_cell_error'] < 5.e-8 and report['max_reach_error'] < 5.e-8
  assert report['max_radius_error'] < 2.9e-6
  for k in ('temperature', 'density', 'velocity', 'mach', 'fraction', 'entrainment'):
    assert report['max_'+k+'_error'] < 1.e-9
  ####
####


def test_profile_audit_extracts_only_gas_in_the_mixed_tail():
  from scripts import validate_axial_profiles as profiles

  job = next(g for g in profiles.wind.air.groups() if g[0] == 'round-4-0/pa-101325')
  r = profiles.run(job)
  assert r['setting'] == job[0] and r['digest'] == job[1][0]['input_digest_sha256']
  assert tuple(q['speed'] for q in r['data']) == profiles.SPEEDS
  assert [q['cut'] is None for q in r['data']] == [True, False, False]
  assert all(q['shock'] is None and not q['ends'] for q in r['data'])
  for q in r['data']:
    assert 0. < q['transfer'] < q['points'][0][0] < q['retained'] == q['points'][-1][0]
    assert len(q['points']) == 7
    for _, mass, diameters, probes in q['points']:
      assert mass > 0. and len(probes) == len(diameters) == 5
      assert 0. <= min(diameters) <= max(diameters) == diameters[0]
      assert all(0. < f <= 1. and min(v, t, d, m) > 0. for f, v, t, d, m in probes)
    ####
  ####
####


def test_signed_maps_use_the_same_sources_and_omit_incomplete_regions_from_comparisons(summary):
  node = shutil.which('node')
  if node:
    check = overview.TEMPLATE.with_name('check_wind_map.cjs')
    subprocess.run([node, str(check), '--stdin'], input=json.dumps(summary[1]), text=True, check=True)
  ####
####
