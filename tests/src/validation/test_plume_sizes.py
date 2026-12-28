"""Sizing ranges, replayable inputs and withheld full-plume regions."""

from __future__ import annotations

from collections import Counter
import csv
import json
import shutil
from statistics import median
import subprocess

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase, design_exit, discharge
from exhaust_plume.products._visual_full import full_record, inventory_rows
from exhaust_plume.products.full_regions import solve_full_plume
from exhaust_plume.util.atmosphere.pdas_atmosphere_interpolator import calculateAtmosphereStateFromGeopotentialAltitude as atmosphere
from scripts.coverage_full import FIXTURE, _compute_batch, _round
from scripts.coverage_matrix import COVERAGE, MASTER, csv_text
from scripts.coverage_refined import published
from scripts.coverage_resolution import LEVELS, METRICS, _batch, attach_checks
from scripts.coverage_sizes import COLUMNS, record_coverage, render_sizes, size_rows, size_summary, sizes, survey_overview


def _payload(text):
  return json.loads(text.split('<script type="application/json" id="sizes-data">', 1)[1].split('</script>', 1)[0])
####


def test_map_preserves_every_controlled_setting_and_distinguishes_zero_from_no_result():
  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to execute the operating map')
  ####
  template = render_sizes([])
  program = (template[template.index('function mapSlice('):template.index('const mapMetrics=')]+
             template[template.index('function pairedSlice('):template.index('const pairedTables=')]+"""
const assert=require('node:assert/strict');
const guide=require('node:fs').readFileSync(process.argv[1],'utf8');
const {cases,levels,columns,adjustment,limitsStudy,shearStudy,review}=JSON.parse(guide.split('id="sizes-data">')[1].split('</script>')[0]);
"""+template[template.index('const refinedMark='):template.index('const sourceFamilies=')]+"""
assert.equal(cases.filter(c=>c.fineTrials).length,1994);
assert.ok(cases.filter(c=>c.fineTrials).every(c=>c.fineTrials.length===3 && c.stop_1024===c.fineTrials[2][2]));
assert.ok(cases.some(c=>c.fine_pressure==='ten-trial-decay'&&c.stop_1024==='pressure-oscillation-decayed'));
assert.ok(cases.some(c=>c.fine_pressure===refinedMark&&c.complete_cells===null&&c.stop_512==='pressure-oscillation-decayed'&&c.stop_1024==='axial-sonic-limit'));
assert.ok(cases.some(c=>c.fine_pressure===refinedMark&&c.complete_cells===null&&c.stop_512==='axial-sonic-limit'));
const compared=new Set();
const finite=Number.isFinite,val=(c,k,i)=>c.regions[i][columns.indexOf(k)];
const ids=new Set();
function testAxis(axis,gamma,T,wind,n,m){
 const {cols,rows}=mapSlice(cases,axis,gamma,T,wind);
 assert.equal(rows.length,n);
 assert.equal(cols.length,m);
 if(!wind)for(const tier of cols.filter(v=>finite(v)&&(axis!=='ambient'||v>0))){
  const pairs=pairedSlice(cases,axis,tier,gamma,T);
  assert.equal(pairs.length,n);
  for(const [a,b] of pairs){
   assert.equal(a.source_id,b.source_id);
   assert.equal(a.crosswind_mps,0);
   assert.equal(b.crosswind_mps,50);
   for(const k of ['ambient_Pa','ambient_K','reservoir_Pa','reservoir_K','gamma','throat_m2'])assert.equal(a[k],pairs[0][0][k]);
   for(const c of [a,b]){
    assert.ok(!compared.has(c.case_id));
    compared.add(c.case_id);
   }
  }
 }
 if(axis==='ambient'){
  assert.deepEqual(cols,[101325,10000,100,1,.01,...(wind?[]:[0]),'over','matched','under']);
 }
 for(const row of rows){
  assert.equal(row.cells.size,cols.length);
  for(const h of cols){
   const c=row.cells.get(h);
   assert.ok(!ids.has(c.case_id));
   ids.add(c.case_id);
   assert.equal(c.crosswind_mps,wind);
   assert.equal(c.gamma,gamma);
   assert.equal(c.reservoir_K,T);
   if(axis==='height')assert.equal(c.geopotential_altitude_km,h);
   else if(axis==='supply')assert.equal(c.reservoir_to_ambient_ratio,h);
   else if(finite(h))assert.equal(c.ambient_Pa,h);
   else if(gamma===1.4)assert.ok(Math.abs(c.design_pressure_Pa/c.ambient_Pa-({over:.85,matched:1,under:1.2})[h])<1e-6);
   for(const [i] of levels.entries()){
    assert.equal(mapValue(c,'end_m',i),c.regions.length?c.regions[i][0]:null);
    assert.equal(mapValue(c,'volume_mean_exhaust_fraction',i),c.regions.length?100*val(c,'volume_mean_exhaust_fraction',i):null);
    assert.equal(mapValue(c,'cycles',i),c.complete_cells);
    assert.equal(mapValue(c,'shock_end_m',i),c.route==='train'?c.shock_end_m:null);
   }
  }
 }
}
for(const g of [1.2,1.4,1.67])for(const t of [500,800,1500])for(const w of [0,50]){
 testAxis('height',g,t,w,21,12);
 testAxis('ambient',g,t,w,21,w?8:9);
}
for(const w of [0,1,5,50])testAxis('supply',1.4,800,w,9,12);
assert.equal(ids.size,7749+432);
assert.equal(compared.size,2*(21*17*9+9*12));
""")
  subprocess.run([node, '-e', program, str(COVERAGE/'sizes.html')], check=True)
####


def test_guide_pressure_crossings_use_the_local_atmosphere_and_actual_exit_diameter():
  doc = _payload((COVERAGE/'sizes.html').read_text(encoding='utf-8'))
  assert doc['landmarks'].keys() == {r['case_id'] for r in doc['cases']}
  for row in doc['cases']:
    point = doc['landmarks'][row['case_id']]
    choke, normal = point['choking_Pa'], point['exit_shock_Pa']
    if row['area_ratio'] == 1.:
      assert normal is None and choke == row['design_pressure_Pa']
      assert row['discharge'] == ('sonic' if row['ambient_Pa'] <= choke else 'unchoked')
    else:
      assert row['design_pressure_Pa'] < normal < choke < row['reservoir_Pa']
      branch = 'supersonic' if row['ambient_Pa'] < normal else 'internal-shock'
      assert row['discharge'] == (branch if row['ambient_Pa'] <= choke else 'unchoked')
    ####
    assert (row['ambient_Pa'] < point['ambient_floor_Pa']) == (row['status'] == 'window')
    for key in ('choking', 'exit_shock', 'design', 'ambient_floor'):
      pressure = row['design_pressure_Pa'] if key == 'design' else point[key+'_Pa']
      h = point[key+'_km']
      scale = pressure/row['ambient_K'] if key == 'ambient_floor' else None
      if h is None:
        if pressure is not None:
          sea, top = atmosphere(0.), atmosphere(80000.)
          low, high = ((top.pressure_Pa/top.temperature_K, sea.pressure_Pa/sea.temperature_K) if scale else
                       (top.pressure_Pa, sea.pressure_Pa))
          assert not low <= (scale or pressure) <= high
        ####
        continue
      ####
      at = atmosphere(h*1000.)
      assert at.is_valid and 0. <= h <= 80.
      assert at.pressure_Pa == pytest.approx(scale*at.temperature_K if scale else pressure, rel=3.e-7)
    ####
  ####
####


def test_size_guide_resizes_the_nozzle_and_checks_flow_limits_before_showing_a_field():
  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to execute the size guide')
  ####
  ids = ['T2-A2-G2-under-wind', 'T2-bell-G2-vacuum-still', 'T2-sonic-G2-P1-still',
         'T2-A1-G2-P4-still', 'npr-round64-5-wind']
  with (COVERAGE/'sizes.html').open(encoding='utf-8') as stream:
    data = {r['case_id']: r for line in stream if line.startswith(tuple('{"case_id":"'+i+'"' for i in ids))
            for r in [json.loads(line.rstrip().removesuffix(','))]}
  ####
  template = render_sizes([])
  program = template[template.index('function resized('):template.index('function showSize(')]+"""
const {cases,levels,columns}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const [train,vacuum,bulk,thin,rejected]=cases;
const raw=JSON.stringify(cases);
const finite=Number.isFinite,val=(c,key,k)=>c.regions[k][columns.indexOf(key)];
const blocked=[resized(train,.000001),resized(thin,10),resized(rejected,.25),
  resized({...train,extent_status:'jet-knudsen-limit'},.25),
  resized({...train,input:{...train.input,extent:{max_arc_length_m:1}}},.25)];
const output=[cases.slice(0,3).map(c=>resized(c,.25)),blocked,resized(train,10),
  [0,NaN,-1,1e-305,Infinity].map(d=>resized(train,d))];
if(JSON.stringify(cases)!==raw)throw Error('Resizing mutated source evidence');
console.log(JSON.stringify(output))
"""
  result = subprocess.run([node, '-e', program], check=True, capture_output=True, text=True,
                          input=json.dumps(dict(cases=[data[i] for i in ids], levels=LEVELS, columns=COLUMNS)))
  selected, blocked, large, invalid = json.loads(result.stdout)
  assert all(r['block'] and 'regions' not in r and 'input' in r and 'shock' not in r for r in blocked)
  assert large['large'] and not selected[0]['large'] and invalid == [None]*5
  for item, name in zip(selected, ids[:3], strict=True):
    original = data[name]
    config = FullPlumeCase.model_validate_json(json.dumps(original['input']), strict=True)
    target = config.with_exit_diameter(.25)
    output = FullPlumeCase.model_validate_json(json.dumps(item['input']), strict=True)
    assert output.geometry.throat.area_m2 == pytest.approx(target.geometry.throat.area_m2)
    assert output.geometry.area_ratio == pytest.approx(target.geometry.area_ratio)
    assert output.lip_slope == pytest.approx(target.lip_slope)
    assert item['flow'] == pytest.approx(discharge(output).mass_flow_kgps)
    assert item['thrust'] == pytest.approx(discharge(output).thrust_N)
    factor = .25/(2*config.geometry.exit_radius_m)
    if original['route'] == 'free':
      assert item['regions'] == [[None, pytest.approx(original['window_path_m']*factor),
                                 pytest.approx(original['window_width_m']*factor)]]
      assert item['shock'] is None
      continue
    ####
    if original['route'] == 'train':
      assert item['shock'] == pytest.approx([original[key]*factor for key in ('decay_earliest_m', 'decay_latest_m')])
    else:
      assert item['shock'] is None
    ####
    for row, src, level in zip(item['regions'], original['regions'], LEVELS, strict=True):
      dims = [src[COLUMNS.index(k)]*factor for k in ('end_m', 'maximum_diameter_m', 'end_x_m', 'end_drift_m')]
      amounts = [src[COLUMNS.index(k)]*factor**3 for k in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg')]
      assert row == pytest.approx([level, *dims, *amounts])
    ####
  ####
####


def test_small_guide_replays_real_regions_and_keeps_launch_windows_out_of_ranges():
  case = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  fixed = case.with_conditions(ambient_pressure_Pa=design_exit(case).static_pressure_Pa)
  empty = case.with_conditions(ambient_pressure_Pa=0., crosswind_mps=(0., 0.))
  inputs, records, _, _ = _compute_batch([('original', None, fixed), ('vacuum', None, empty)])
  work = [(FullPlumeCase.model_validate_json(json.dumps(c['config']), strict=True), c['source_digest_sha256'], c['route'])
          for c in records if c['route'] != 'free']
  attach_checks(records, csv_text(_batch([work])))
  guide = sizes(inputs, records)
  assert _payload(render_sizes(guide))['cases'] == guide
  assert len(list(size_rows(guide))) == len(LEVELS)*2+1
  for item in guide:
    chosen = FullPlumeCase.model_validate_json(json.dumps(item['input']), strict=True)
    assert item['input_digest_sha256'] == canonical_digest(chosen)
    flow = solve_full_plume(chosen)
    assert item['exit_speed_mps'] == _round(flow.core.source.speed_mps)
    if item['route'] == 'free':
      assert item['window_path_m'] == _round(float(flow.sections.arc_m[-1]))
      assert item['window_width_m'] > 0. and item['status'] == 'window' and item['regions'] == []
      continue
    ####
    assert item['grid_family'] == 'aligned'
    assert chosen.profile.nodes == 128 and chosen.profile.concentration_edges == LEVELS[1:]
    assert chosen.tail_stations == 1281 and flow.audit.maximum_error < 1.e-7
    expected = [p for p in inventory_rows(full_record(flow)) if p['part'] in ('minimum', 'retained')]
    for v, p in zip(item['regions'], expected, strict=True):
      assert v[:len(METRICS)] == _round([p[k] for k in METRICS])
      assert v[COLUMNS.index('width_over_D')] == pytest.approx(v[1]/item['exit_diameter_m'])
    ####
  ####
  assert size_summary(guide) == size_summary(guide[:2])
  with pytest.raises(ValueError, match='Inconsistent discharge speed_mps'):
    sizes([dict(inputs[0], exit_speed_mps=None)], records[:1])
  ####
  records[0]['resolution'][-1] = None
  assert sizes(inputs, records)[0]['status'] == 'grid-dependent'
  with pytest.raises(ValueError, match='mismatch'):
    sizes(inputs[::-1], records)
  ####
  records[0]['config']['ambient_temperature_K'] += 1.
  with pytest.raises(ValueError, match='Stale'):
    sizes(inputs, records)
  ####
####


def test_all_guide_metrics_and_inputs_are_bound_to_their_own_primary_and_refinement():
  doc = _payload((COVERAGE/'sizes.html').read_text(encoding='utf-8'))
  assert doc['levels'] == list(LEVELS) and doc['columns'] == list(COLUMNS)
  guide = doc['cases']
  cases = [case for case in guide if case['suite'] != 'gas']
  assert len(guide) == 9732
  assert Counter(r['status'] for r in guide) == dict(modeled=7826, window=1221, rejected=685)
  assert Counter(r['route'] for r in guide) == dict(train=1994, bulk=4916, matched=106, subsonic=810, free=1221, rejected=685)
  assert sum(r['complete_cells'] or 0 for r in guide) == 35014
  bands = json.loads((COVERAGE/'plan_v1.json').read_bytes())['axes']['ambient']
  overview = '\n'.join(survey_overview(guide, bands))
  assert '| **Still** | 4,360 | 3,641 | 988 | 255 | 2,398 | 719 | 0 |' in overview
  assert '| **Wind** | 5,372 | 4,185 | 1,006 | 661 | 2,518 | 502 | 685 |' in overview
  assert 'sizes.html#T2-A2-G2-under-wind?min=10) | ≥ 10% | 18.09 | 2.899 | 63.69' in overview
  assert '\n'.join(survey_overview(published(guide), bands)).strip() in MASTER.read_text(encoding='utf-8')
  with pytest.raises(ValueError, match='Unclassified'):
    survey_overview([dict(guide[0], status='uncertain')], bands)
  ####
  assert len(cases) == 2910
  assert Counter(r['status'] for r in cases) == {'modeled': 1966, 'window': 267, 'rejected': 677}
  assert Counter(r['route'] for r in cases) == {
    'train': 436, 'bulk': 902, 'matched': 70, 'subsonic': 558, 'free': 267, 'rejected': 677,
  }
  assert sum(bool(r['regions']) and not r['low_temperature_caution']
             and not r['uniform_atmosphere_caution'] for r in cases) == 1386
  assert csv_text(list(size_rows(guide))) == (COVERAGE/'plume_sizes_v1.csv').read_text(encoding='utf-8')
  primary, resolved = {}, {}
  for study, grids in (('full_plumes', 'size_checks'), ('additional_plumes', 'additional_size_checks')):
    with (COVERAGE/f'{study}_v1.csv').open(encoding='utf-8') as stream:
      for row in csv.DictReader(stream):
        assert row['case_id'] not in primary
        primary[row['case_id']] = row
      ####
    ####
    with (COVERAGE/f'{grids}_v1.csv').open(encoding='utf-8') as stream:
      for r in csv.DictReader(stream):
        if r['route'] != 'rejected' and r['grid_family'] == 'aligned' and r['rings'] == '128':
          resolved[r['case_id'], float(r['at_least'])] = r
        ####
      ####
    ####
  ####
  for r in cases:
    row = primary.pop(r['case_id'])
    assert row['source_digest_sha256'] == r['source_digest_sha256']
    assert row['route'] == r['route'] and r['production_allowed'] == 'no'
    assert row['source_id'] == r['source_id']
    if r['route'] == 'train':
      assert r['shock_end_m'] == float(row['shock_end_m']) > 0. and r['complete_cells'] > 1
    elif r['route'] in ('matched', 'subsonic'):
      assert r['shock_end_m'] == 0. and r['complete_cells'] == 0
    else:
      assert r['shock_end_m'] is None and r['complete_cells'] is None
    ####
    assert (r['window_width_m'] is not None) == (r['status'] == 'window')
    case = FullPlumeCase.model_validate_json(json.dumps(r['input']), strict=True)
    assert canonical_digest(case) == r['input_digest_sha256']
    src = discharge(case)
    for key, physical in {
      'design_speed_mps': src.design.velocity_mps, 'design_mach': src.design.mach,
      'design_temperature_K': src.design.static_temperature_K, 'design_pressure_Pa': src.design.static_pressure_Pa,
      'design_density_kgpm3': src.design.density_kgpm3, 'design_mass_flow_kgps': src.design.mass_flow_rate_kgps,
      'exit_mach': src.mach, 'exit_speed_mps': src.speed_mps, 'exit_density_kgpm3': src.density_kgpm3,
      'exit_mass_flow_kgps': src.mass_flow_kgps, 'exit_pressure_Pa': src.pressure_Pa,
      'exit_temperature_K': src.temperature_K, 'exit_energy_W': src.energy_W, 'net_thrust_N': src.thrust_N,
    }.items():
      assert float(row[key]) == r[key] == _round(physical) > 0.
    ####
    if r['status'] != 'modeled':
      assert r['input_digest_sha256'] == r['source_digest_sha256'] and r['regions'] == []
      continue
    ####
    for level, vector in zip(LEVELS, r['regions'], strict=True):
      ref = resolved.pop((r['case_id'], level))
      assert ref['trial_digest_sha256'] == r['input_digest_sha256']
      assert [float(ref[k]) for k in METRICS] == vector[:len(METRICS)]
      assert vector[COLUMNS.index('aligned_min_width_m')] <= vector[1] <= vector[COLUMNS.index('aligned_max_width_m')]
    ####
    assert r['regions'][0][COLUMNS.index('primary_end_m')] == float(row['plume_end_m'])
  ####
  # The 28 m/s sweep fails on the primary station grid. Keep the
  # isolated finer-grid result for diagnosis without granting a size.
  assert not primary
  assert set(resolved) == {('npr-round-1.25-w28', level) for level in LEVELS}
  plan = (COVERAGE.parent/'product_suite_master_plan_v1.md').read_text(encoding='utf-8')
  preferred = published(guide)
  assert '\n'.join(size_summary(preferred)) in plan
  paths = [r['regions'][0][0] for r in preferred if r['regions'] and not r['crosswind_mps']]
  assert f'{median(paths):,.4g}' in plan
####


def test_supplementary_points_reproduce_the_independent_surveys_and_group_totals():
  def rows(name):
    with (COVERAGE/f'{name}_v1.csv').open(encoding='utf-8') as stream:
      return list(csv.DictReader(stream))
    ####
  ####

  extra = {r['case_id']: r for r in rows('additional_plumes')}
  turns = [r for r in rows('wind_limits') if r['in_main_study'] == 'False']
  assert len(turns) == 987
  for turn in turns:
    r = extra.pop(turn['case_id'])
    assert r['suite'] == 'turns'
    for key in ('route', 'turn_result', 'source_digest_sha256', 'plume_end_m', 'max_diameter_m'):
      assert r[key] == turn[key]
    ####
  ####
  assert len(extra) == 52
  variants = [r for r in rows('sonic') if r['in_main'] == 'False']
  assert Counter(r['base_id'] for r in variants) == {key: 3 for key in extra}
  for launch in variants:
    control = extra[launch['base_id']]
    assert control['suite'] == 'choked' and control['train_status'] == 'sonic-exit'
    assert control['route'] == 'bulk' and not control['complete_cells'] and not control['shock_end_m']
    assert control['plume_end_m'] == launch['bulk_end_m'] and control['max_diameter_m'] == launch['bulk_width_m']
  ####
  text = (COVERAGE/'sonic_bulk.html').read_text(encoding='utf-8')
  controls = json.loads(text.split('<script id="full-data" type="application/json">')[1].split('</script>')[0])['cases']
  assert {r['case_id'] for r in controls} == set(extra)
  assert all(r['choked_control'] and len(r['resolution']) == 8 and r['route'] == 'bulk' for r in controls)
  regions = rows('additional_regions')
  assert sum(r['part'] == 'retained' for r in regions) == 387
  assert not any(r['part'] == 'cell' for r in regions)
  assert csv_text([part for case in controls for part in inventory_rows(case)]) == csv_text(
    [r for r in regions if r['case_id'] in extra])
  guide = _payload((COVERAGE/'sizes.html').read_text(encoding='utf-8'))['cases']
  matrix = rows('matrix')
  groups = [{'id': r['id']} for r in matrix]
  record_coverage(groups, published(guide))
  for actual, expected in zip(groups, matrix, strict=True):
    assert all(str(v) == expected[k] for k, v in actual.items())
    assert actual['size_attempts'] >= int(expected['full_attempts'])
  ####
  with pytest.raises(ValueError, match='Duplicate setting'):
    record_coverage(groups, [*guide, {**guide[0], 'case_id': 'renamed-duplicate'}])
  ####
####


def test_occupied_spans_follow_the_chosen_concentration_and_include_tilted_rims():
  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to execute the profile comparison')
  ####
  template = render_sizes([])
  program = template[template.index('const directions='):template.index('function showSpace(')]+"""
const {levels,geometry}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const result=[];
for(let i=0;i<levels.length;i++){
 level=i;
 result.push(spaceValues({geometry}));
}
process.stdout.write(JSON.stringify(result));
"""
  with (COVERAGE/'gas_regions_v1.csv').open(encoding='utf-8') as stream:
    bounds = {}
    for row in csv.DictReader(stream):
      if row['case_id'] != 'T2-A2-G2-under-wind-g1.4-t800' or row['part'] not in ('minimum', 'retained'):
        continue
      ####
      key = str(float(row['at_least'])) if row['part'] == 'minimum' else 'all'
      bounds[key] = {k: float(row[k]) for axis in 'xyz' for k in (f'min_{axis}_m', f'max_{axis}_m')}
    ####
  ####
  assert len(bounds) == len(LEVELS)
  payload = json.dumps(dict(levels=LEVELS, geometry=dict(bounds=bounds)))
  checked = subprocess.run([node, '-e', 'let level;\n'+program], input=payload, text=True, capture_output=True, check=True)
  values = json.loads(checked.stdout)
  for level, result in zip(LEVELS, values, strict=True):
    original = bounds[str(level) if level else 'all']
    assert all(result[key] == v for key, v in original.items())
    for axis in 'xyz':
      distance = original[f'max_{axis}_m']-original[f'min_{axis}_m']
      assert result[f'span_{axis}_m'] == pytest.approx(distance, rel=1.e-7)
    ####
  ####
  retained = values[LEVELS.index(.1)]
  assert retained['span_y_m'] > retained['span_z_m'] and retained['min_y_m'] < 0.
####
