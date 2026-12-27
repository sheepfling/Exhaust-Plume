"""Quick comparison retains the measured plumes and separates pressure decisions."""

from __future__ import annotations

import csv
import json
import shutil
import subprocess
from itertools import product
from math import isclose

import pytest

from scripts import coverage_pairs as pairs
from scripts.coverage_sections import decode_sections


@pytest.fixture(scope='module')
def study():
  page = pairs.OUTPUT.read_text(encoding='utf-8')
  data = json.loads(page.split('id="paired-data">')[1].split('</script>')[0])
  assert page == pairs.render(pairs.study(pairs._records(pairs.SOURCE), 1.4, 800.))
  return data
####


def test_changing_supply_preserves_nozzle_and_atmosphere_and_carries_the_selected_gas(study):
  page = pairs.comparison(1.4, 800., all_gases=True)
  chunks = page.split('<script type="application/json" data-supply="')[1:]
  assert len(chunks) == 8
  grid = {(1.4, 800.)}
  observed = {}
  for chunk in chunks:
    key, text = chunk.split('">', 1)
    other = json.loads(text.split('</script>', 1)[0])
    gamma, temp = other['gamma'], other['temperature']
    assert key == f'{gamma:g}-{temp:g}'
    grid.add((gamma, temp))
    assert other['designs'] == study['designs']
    assert set(other['pairs']) == set(study['pairs'])
    for setting, profiles in other['pairs'].items():
      for wind, profile in profiles.items():
        original = study['pairs'][setting][wind]
        for field in ('ambient_Pa', 'ambient_K', 'exit_diameter_m', 'crosswind_mps'):
          assert original[field] == profile[field]
        ####
        assert profile['guide_id'] != original['guide_id']
        observed[profile['guide_id']] = (gamma, temp, profile['route'], profile['exit_mach'])
      ####
    ####
  ####
  assert grid == set(product(pairs.gas.GAMMAS, pairs.gas.TEMPERATURES))
  assert len(observed) == 8*861
  with (pairs.COVERAGE/'plume_estimates_v1.csv').open(encoding='utf-8') as stream:
    for row in csv.DictReader(stream):
      actual = observed.pop(row['case_id'], None)
      if actual is not None:
        assert actual == (float(row['gamma']), float(row['reservoir_K']), row['route'], float(row['exit_mach']))
      ####
    ####
  ####
  assert not observed
####


def test_diameter_change_scales_both_plumes_and_checks_the_ambient_and_core_regimes(study):
  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to execute the diameter controls')
  ####
  template = pairs.TEMPLATE.read_text(encoding='utf-8')
  program = template[template.index('function sizePair('):template.index('const fill=')]+"""
const assert=require('node:assert/strict');
const C=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const reference=JSON.stringify(C),example=C.pairs['round-9-0/under'];
for(const d of [0,-1,NaN,Infinity,1e-290,1e245])assert(sizePair(example,d).reason);
assert.match(sizePair(example,.000001).reason,/continuum/);
assert.match(sizePair(C.pairs['round-4-0/pa-1'],10).reason,/ambient/);
assert(sizePair(example,10).pair[0].uniform_atmosphere_caution);
assert.strictEqual(sizePair(example,null).pair,example);
const result=sizePair(example,.25);
assert(Math.abs(result.pair[50].fields[0][0]-115.93)<.01);
assert(Math.abs(result.pair[50].fields[2][0]-13.36)<.01);
const aggregate=['volume_m3','gas_mass_kg','exhaust_mass_kg','total_enthalpy_J','internal_plus_kinetic_energy_J'];
const close=(x,y)=>assert(Math.abs(x-y)<=1e-12*Math.max(1,Math.abs(y)));
function compare(a,b){
 for(const [j,k] of C.columns.entries())close(b[j],a[j]*(aggregate.includes(k)?8:k.endsWith('_m')?2:1));
}
let accepted=0,ambient=0,core=0;
for(const group of Object.values(C.pairs)){
 const d=group[0].reference_diameter_m;
 const scaled=sizePair(group,2*d);
 if(!scaled.pair){
  assert.match(scaled.reason,/ambient/);
  assert(group[0].ambient_knudsen>group[0].knudsen_limit);
  ambient++;
  continue
 }
 for(const [w,r] of Object.entries(group)){
  const b=scaled.pair[w];
  close(b.exit_mass_flow_kgps,r.exit_mass_flow_kgps*4);
  assert.equal(r.route,b.route);
  for(const [j,a] of (r.fields||[]).entries())compare(a,b.fields[j]);
  for(const [j,a] of (r.windows||[]).entries())compare(a.fields,b.windows[j].fields);
  for(const [j,[x,a,p,n]] of (r.cycles||[]).entries()){
   const [s,z,q,m]=b.cycles[j];
   compare(a,z);close(s,x*2);assert.equal(p,q);assert.equal(n,m);
   close(b.shock_end_m,r.shock_end_m*2)
  }
  accepted++
 }
 if(group[0].windows&&group[0].ambient_Pa===0){
  const limit=d*group[0].maximum_core_knudsen/group[0].knudsen_limit;
  assert.match(sizePair(group,limit*.99).reason,/core/);core++
 }
}
assert(accepted>700&&ambient>0&&core===21);
assert.equal(JSON.stringify(C),reference);
"""
  subprocess.run([node, '-e', program], input=json.dumps(study), text=True, check=True)
####


def test_every_design_has_the_same_wind_pairs_and_open_windows_are_separate(study):
  assert study['gamma'] == 1.4 and study['temperature'] == 800.
  assert tuple(study['levels']) == pairs.LEVELS and tuple(study['columns']) == pairs.COLUMNS
  assert len(study['designs']) == 21
  grid = {name: set() for name in study['designs']}
  controls = {}
  for name, group in study['pairs'].items():
    nozzle, air = name.split('/')
    grid[nozzle].add(air)
    assert set(group) == ({'0'} if air == 'vacuum' else {'0', '50'})
    for wind, record in group.items():
      assert int(wind) == record['crosswind_mps']
      assert controls.setdefault(record['guide_id'], record) is record
      if record['route'] == 'free':
        assert 'fields' not in record
        if wind == '0':
          for w, target in zip(record['windows'], pairs.RATIOS, strict=True):
            assert w['target'] == target and w['fields'][0] > 0.
            assert w['status'] in ('density-window', 'ambient-pressure', 'jet-knudsen-limit')
            assert w['density'] >= target-1.e-7
            if w['status'] == 'density-window':
              assert isclose(w['density'], target, abs_tol=1.e-7)
            ####
            assert len(decode_sections(w['sections'])) > 1
            assert w['tip']['terminal_temperature_K'] > 0. and w['tip']['terminal_pressure_Pa'] > 0.
            assert isclose(w['tip']['terminal_mach'], w['fields'][pairs.METRICS.index('max_mach')], rel_tol=1.e-5)
          ####
        else:
          assert 'windows' not in record
        ####
      elif record['route'] == 'rejected':
        assert 'fields' not in record and 'sections' not in record
      else:
        assert len(record['fields']) == len(record['spans']) == 5
        sections = decode_sections(record['sections'])
        for fields, (slot, start, stop) in zip(record['fields'], record['spans'], strict=True):
          assert len(fields) == len(pairs.COLUMNS)
          assert 0 <= slot < 6 and 0 <= start < stop < len(sections)
          assert isclose(sections[stop, 0], fields[5], rel_tol=1.e-6, abs_tol=1.e-10)
          assert isclose(sections[stop, 1], fields[6], rel_tol=1.e-6, abs_tol=1.e-10)
        ####
      ####
    ####
  ####
  assert len(controls) == 861 and len({frozenset(a) for a in grid.values()}) == 1
  assert len(next(iter(grid.values()))) == 21
  remaining = {(key, level) for key, c in controls.items() for level in (pairs.LEVELS if 'fields' in c else (None,))}
  with (pairs.COVERAGE/'plume_estimates_v1.csv').open(encoding='utf-8') as stream:
    for row in csv.DictReader(stream):
      record = controls.get(row['case_id'])
      if record is None:
        continue
      ####
      level = float(row['at_least']) if row['at_least'] else None
      remaining.remove((row['case_id'], level))
      assert record['route'] == row['route']
      assert record['train_status'] == row['train_status']
      if level is not None:
        values = record['fields'][pairs.LEVELS.index(level)]
        assert values[:len(pairs.METRICS)] == [float(row[k]) for k in pairs.METRICS]
      ####
    ####
  ####
  assert not remaining
####


def test_cycle_selector_only_uses_retained_trains_and_consecutive_full_pressure_cycles(study):
  for group in study['pairs'].values():
    for p in group.values():
      if p['route'] != 'train':
        assert not p.get('caps') and not p.get('cycles')
        assert p['complete_cells'] == (0 if p['route'] in ('subsonic', 'matched') else None)
        continue
      ####
      assert len(p['caps']) == len(p['cycles']) == p['complete_cells']
      assert p['decay_minimum_cells'] <= p['complete_cells'] <= p['decay_maximum_cells']
      assert p['decay_earliest_m'] <= p['shock_end_m'] <= p['decay_latest_m']
      assert [c[3] for c in p['cycles'][-2:]] == [1, 2]
      sections = decode_sections(p['sections'])
      end, index = 0., 0
      for last, (start, values, peak, weak) in zip(p['caps'], p['cycles'], strict=True):
        assert start == end < values[0] and index < last < len(sections)
        assert peak <= .01 if weak else peak >= .01
        assert isclose(sections[last, 0], values[5], rel_tol=1.e-6, abs_tol=1.e-10)
        assert isclose(sections[last, 1], values[6], rel_tol=1.e-6, abs_tol=1.e-10)
        end, index = values[0], last
      ####
      assert end == p['shock_end_m']
    ####
  ####
  example = study['pairs']['round-9-0/under']
  assert [example[w]['fields'][2][0] for w in ('0', '50')] == [36.92236, 18.085822]
  assert [example[w]['cycles'][-1][1][0] for w in ('0', '50')] == [9.3080401, 8.4644055]
####
