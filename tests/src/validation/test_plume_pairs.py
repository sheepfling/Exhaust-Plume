"""Quick comparison retains the measured plumes and separates pressure decisions."""

from __future__ import annotations

from base64 import b64decode
import csv
import json
import shutil
import subprocess
import zlib
from hashlib import sha256
from itertools import product
from math import isclose

import pytest

from scripts import coverage_pairs as pairs
from scripts.coverage_sections import decode_sections


@pytest.fixture(scope='module')
def study():
  page = pairs.OUTPUT.read_text(encoding='utf-8')
  data = json.loads(page.split('id="paired-data">')[1].split('</script>')[0])
  assert page == pairs.comparison(1.4, 800., all_gases=True)
  assert page.count('<script type="application/octet-stream" data-supply="') == 8
  return data
####


def test_changing_supply_preserves_nozzle_and_atmosphere_and_carries_the_selected_gas(study):
  page = pairs.OUTPUT.read_text(encoding='utf-8')
  chunks = page.split('<script type="application/octet-stream" data-supply="')[1:]
  assert len(chunks) == 8
  grid = {(1.4, 800.)}
  observed = {}
  for chunk in chunks:
    key, text = chunk.split('">', 1)
    other = json.loads(zlib.decompress(b64decode(text.split('</script>', 1)[0], validate=True)))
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


def test_standard_trials_keep_candidate_distances_separate_from_the_plume(study):
  rates = set()
  for key, pair in study['pairs'].items():
    left, right = pair['0'], pair.get('50')
    included = left['route'] == 'train' or left['route'] == 'bulk' and left['train_status'] != 'sonic-exit'
    assert (key in study['pressure']) == included
    if not included:
      continue
    ####
    rows = study['pressure'][key]
    grids = pairs.gas.FINE_GRIDS if left['reviewed'] else pairs.gas.GRIDS
    assert [tuple(r[:3]) for r in rows] == grids
    passed = [r[3] == pairs.DECAY for r in rows]
    rates.add((len(passed), all(passed)))
    assert all(passed[:7]) == left['reviewed']
    for ok, row in zip(passed, rows, strict=True):
      assert row[7] > 1. and row[4] >= 0
      if ok:
        assert row[4] >= 2 and min(row[5:7]) > 0.
      else:
        assert row[5:7] == [None, None]
      ####
    ####
    for col, wind in enumerate((left, right), 5):
      assert (wind['route'] == 'train') == all(passed)
      if all(passed):
        assert wind['shock_end_m'] == next(r[col] for r in rows if r[0] == 64)
        assert wind['decay_earliest_m'] == min(r[col] for r in rows)
        assert wind['decay_latest_m'] == max(r[col] for r in rows)
      else:
        assert wind['shock_end_m'] is None and wind['complete_cells'] is None
      ####
    ####
  ####
  fine = len(pairs.gas.FINE_GRIDS)
  assert rates == {(7, False), (fine, False), (fine, True)}
  key = 'round-9-0/under'
  pair = {int(k): v for k, v in study['pairs'][key].items()}
  a = [[n, s, stop, num, x, m] for n, s, _, stop, num, x, _, m in study['pressure'][key]]
  b = [[n, s, stop, num, y, m] for n, s, _, stop, num, _, y, m in study['pressure'][key]]
  assert pairs._pressure_trials(pair, a, b) == study['pressure'][key]
  with pytest.raises(ValueError, match='Mismatched pressure'):
    pairs._pressure_trials(pair, a, b[:-1])
  ####
  b[-1][3] += 1
  with pytest.raises(ValueError, match='Invalid standard'):
    pairs._pressure_trials(pair, a, b)
  ####
####


def test_offline_replay_restores_exact_sources_and_scales_the_nozzle(study):
  from exhaust_plume.contracts import canonical_digest
  from exhaust_plume.models.plume.full_source import FullPlumeCase

  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to verify solver input downloads')
  ####
  code = pairs.TEMPLATE.read_text(encoding='utf-8')
  program = code[code.index('function sizePair('):code.index('const fill=')]
  program += code[code.index('function replayInput('):code.index('function setReplay(')]+"""
const C=JSON.parse(require('node:fs').readFileSync(0,'utf8')), assert=require('node:assert/strict');
const {sources,gamma,temperature}=C, before=JSON.stringify(C);
function verify(pair) {
 const resized=sizePair(pair,.25).pair;
 for(const [wind,c] of Object.entries(pair)){
  if(c.route==='rejected'||(c.route==='free'&&+wind)){
   assert.equal(replayInput(sources,c,gamma,temperature,null,null),null);
   continue;
  }
  for(const w of c.windows||[null]){
   const raw=replayInput(sources,c,gamma,temperature,w?.target,null);
   const scaled=resized?replayInput(sources,resized[wind],gamma,temperature,w?.target,.25):null;
   console.log(JSON.stringify([w?.digest||c.input_digest_sha256,raw,scaled,c.route,!!c.input]));
  }
 }
}
for(const pair of Object.values(C.pairs))verify(pair);
for(const s of Object.values(C.mixed))if(s.fields[0])verify(s.fields);
assert.equal(JSON.stringify(C),before);
"""
  result = subprocess.run([node, '-e', program], input=json.dumps(study), capture_output=True, text=True, check=True)
  seen = set()
  routes = set()
  for line in result.stdout.splitlines():
    digest, source, resized, route, experimental = json.loads(line)
    cfg = FullPlumeCase.model_validate_json(json.dumps(source), strict=True)
    assert canonical_digest(cfg) == digest and digest not in seen
    seen.add(digest)
    routes.add((route, experimental))
    if resized:
      new = FullPlumeCase.model_validate_json(json.dumps(resized), strict=True)
      assert new == cfg.with_exit_diameter(.25)
    ####
  ####
  assert {('matched', False), ('train', False), ('train', True), ('bulk', False), ('free', False)} <= routes
  assert len(seen) > 861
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


def test_two_wind_glbs_use_the_same_scale_and_partition_the_requested_inventories(study):
  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to check the binary geometry')
  ####
  page = pairs.with_section_geometry(pairs.TEMPLATE.read_text(encoding='utf-8'))

  def block(first, last):
    return page[page.index(first):page.index(last, page.index(first))]
  ####

  program = (block('const sectionCache=', 'const $=')+block('function sizePair(', 'const fill=')+
             block('const paints3d=', 'const regionView=')+"""
const assert=require('node:assert/strict');
const C=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const close=(v,n,tol=1e-10)=>assert(Math.abs(v-n)<=tol*Math.max(1e-18,Math.abs(n)),v+' vs '+n);
const adding=['volume_m3','gas_mass_kg','exhaust_mass_kg','total_enthalpy_J','internal_plus_kinetic_energy_J'];
async function check(pair,d,index,kind,paint,n,wind=50,windowIndex=null){
 const {pair:r,factor:f}=sizePair(pair,d);
 const profiles=Object.values(r).map(c=>({c:windowIndex===null?c:{...c,window:c.windows[windowIndex]}}));
 const blobs=pairedMeshes(C,profiles,index,kind,paint,wind,f,d!==null,14);
 const total=[];
 for(const [cut,blob] of blobs.entries()){
  const b=Buffer.from(await blob.arrayBuffer());
  assert.equal(b.toString('ascii',0,4),'glTF');
  assert.equal(b.readUInt32LE(4),2);
  assert.equal(b.readUInt32LE(8),b.length);
  const pos=20+b.readUInt32LE(12);
  const doc=JSON.parse(b.toString('utf8',20,pos));
  const e=doc.scenes[0].extras;
  assert.equal(doc.meshes.length,n);
  assert.equal(e.cutaway,!!cut);
  assert.equal(e.partition,kind);
  assert.equal(e.color_by,paint);
  assert.equal(e.production_claim_allowed,false);
  assert.equal(e.exit_diameter_m,r[wind].exit_diameter_m);
  assert.equal(e.reference_guide_id,r[wind].guide_id);
  if(d!==null){
   assert.equal(e.estimate_method,'diameter-similarity');
   assert(!('source_digest_sha256' in e));
  }else assert.equal(e.source_digest_sha256,e.reference_input_digest_sha256);
  const parts=doc.meshes.map(m=>m.extras);
  if(pair[wind].mixed_rings){
   assert(e.experimental_pressure&&e.minimum_outgoing_axial_mach>1.001);
   assert.equal(e.mixed_rings,32);
   assert.equal(e.pressure_trial_count,10);
   assert.equal(e.minimum_axial_mach,pair[wind].minimum_axial_mach);
   for(const row of parts.filter(p=>p.cell)){
    const [peak,weak,air,mass,p]=pair[wind].cell_transfers[row.cell-1];
    assert.equal(row.peak_departure,peak);
    assert.equal(row.weak_count,weak);
    close(row.added_air_kgps,air*f*f);
    close(row.outlet_core_kgps,mass*f*f);
    close(row.reference_outlet_total_pressure_Pa,p);
   }
  }else assert(!e.experimental_pressure);
  for(const k of adding)close(parts.reduce((s,p)=>s+p[k],0),e.retained[k],3e-7);
  if(kind==='pressure-cells'){
   assert.deepEqual(parts.slice(-2).map(p=>p.weak_count),[1,2]);
   assert.equal(e.initial_region,'cell-14');
   assert.equal(e.color_scale,'log');
   assert.equal(parts.at(-1).end_m,e.shock_end_m);
   assert(parts.slice(1).every((v,i)=>v.start_m===parts[i].end_m));
  }
  if(kind==='exhaust-bands'){
   assert.equal(parts[0].at_least,C.levels[index]);
   assert.equal(e.retained.volume_m3,r[wind].fields[index][C.columns.indexOf('volume_m3')]);
   assert(parts.slice(1).every((v,i)=>v.at_least===parts[i].below));
   if(n===1&&profiles.length===2)assert(e.color_range[0]<e.color_range[1]);
  }
  if(kind==='retained')assert.equal(e.requested_density_ratio,C.ratios[windowIndex]);
  const data=i=>{
   const a=doc.accessors[i],v=doc.bufferViews[a.bufferView];
   const type=a.componentType===5126?Float32Array:Uint32Array;
   return new type(b.buffer,b.byteOffset+pos+8+v.byteOffset,v.byteLength/4)
  };
  for(const [i,m] of doc.meshes.entries()){
   const s=doc.nodes[i].scale??[1,1,1];
   assert.deepEqual(s,[f,f,f]);
   let volume=0;
   for(const p of m.primitives){
    const x=data(p.attributes.POSITION),ids=data(p.indices);
    let six=0;
    for(let k=0;k<ids.length;k+=3){
     const a=3*ids[k],b=3*ids[k+1],c=3*ids[k+2];
     // Integrate the divergence of (x,0,0) over the exported triangles.
     six+=(x[a]+x[b]+x[c]-3*x[0])*((x[b+1]-x[a+1])*(x[c+2]-x[a+2])-(x[c+1]-x[a+1])*(x[b+2]-x[a+2]))
    }
    const piece=six*s[0]*s[1]*s[2]/6;
    close(piece,p.extras.mesh_volume_m3,1e-7);
    volume+=piece
   }
   close(volume,m.extras.mesh_volume_m3,1e-7);
   close(volume*(cut?2:1),m.extras.volume_m3,.005)
  }
  total.push(parts.reduce((s,p)=>s+p.mesh_volume_m3,0));
 }
 close(total[0],2*total[1]);
}
(async()=>{
 const pair=C.pairs['round-9-0/under'];
 await check(pair,.25,2,'pressure-cells','peak_departure',14);
 await check(pair,.25,2,'core-and-layer','max_mach',15,0);
 for(const [i,n] of [5,1,2,3,4].entries())
  await check(pair,.25,i,'exhaust-bands','volume_mean_temperature_K',n);
 const experimental=C.mixed['round-4-0/pa-101325'].fields;
 await check(experimental,.15,0,'core-and-layer','max_pressure_Pa',17);
 await check(experimental,null,2,'pressure-cells','peak_departure',16,0);
 const bulk=Object.values(C.pairs).find(p=>p[50]?.route==='bulk');
 await check(bulk,null,0,'core-and-layer','max_pressure_Pa',bulk[50].core?2:1);
 const launch=Object.values(C.pairs).find(p=>p[0].windows&&!p[50]);
 for(const i of C.ratios.keys())await check(launch,.25,0,'retained','volume_mean_density_kgpm3',1,0,i);
})().catch(e=>{console.error(e);process.exitCode=1});
""")
  subprocess.run([node, '-e', program], input=json.dumps(study), text=True, check=True)
####


def test_section_drawings_match_the_tilted_disks_and_disjoint_inventories(study):
  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to check the drawing geometry')
  ####
  page = pairs.with_section_geometry(pairs.TEMPLATE.read_text(encoding='utf-8'))
  sections = pairs.TEMPLATE.with_name('coverage_slices.js').read_text(encoding='utf-8')
  program = (page[page.index('const sectionCache='):page.index('const $=')]
             +page[page.index('function sizePair('):page.index('const fill=')]
             +page[page.index('const paints3d='):page.index('const regionView=')]
             +sections[:sections.index('function drawSheet(')]+r"""
const assert=require('node:assert/strict');
const C=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const close=(a,b)=>assert(Math.abs(a-b)<=4e-7*Math.max(Math.abs(b),1e-16),a+' vs '+b);
const fields=['volume_m3','gas_mass_kg','exhaust_mass_kg','total_enthalpy_J','internal_plus_kinetic_energy_J'];
function check(pair,diameter,mode,channel,k,window=null){
 const {pair:p,factor:f}=sizePair(pair,diameter);
 const available=window==null?Object.values(p):[{...p[0],window:p[0].windows[window]}];
 const profiles=available.map(c=>({c}));
 const sheet=sectionSheet(C,profiles,k,mode,channel,f);
 const csv=sectionCSV(sheet.rows);
 assert.equal(csv.split('\r\n').length,sheet.rows.length+2);
 assert(!/NaN|undefined|Infinity/.test(csv));
 for(const c of available){
  const group=sheet.rows.filter(row=>row.record.wind_mps===c.crosswind_mps);
  if(!c.fields&&!c.window){assert.equal(group.length,0);continue}
  const {parts,retained}=pairedParts(c,C.columns,C.levels,k,mode);
  assert.equal(group.length,parts.length);
  for(const key of fields)close(group.reduce((s,r)=>s+r.record[key],0),retained[key]);
  for(const [i,{record:r,rings,stop}]of group.entries()){
   assert.equal(r.production_claim_allowed,false);
   assert.equal(r.reference_input_digest_sha256,c.window?.digest||c.input_digest_sha256);
   assert.equal(r.partition,mode);
   assert.equal(r.color_value,parts[i].attrs[channel]);
   assert.equal(r.pressure_model,c.mixed_handoff_diameters?'experimental-mixed':'standard');
   assert(sheet.lo<=r.color_value&&sheet.hi>=r.color_value);
   assert.deepEqual(rings[0],edges(rims(parts[i].outer)));
   assert.equal(rings.length,parts[i].inner?2:1);
   if(parts[i].inner)assert.deepEqual(rings[1],edges(rims(parts[i].inner)));
   if(stop){
    assert.equal(c.route,'train');
    assert.equal(r.primary_cells,c.cycles.length);
    close(f*stop[0],c.cycles.at(-1)[1][C.columns.indexOf('end_x_m')]);
    close(f*stop[1],c.cycles.at(-1)[1][C.columns.indexOf('end_drift_m')]);
   }else assert.notEqual(c.route,'train');
  }
 }
}
const train=C.pairs['round-9-0/under'];
for(const i of C.levels.keys())check(train,.12,'exhaust-bands','volume_mean_temperature_K',i);
check(train,null,'pressure-cells','peak_departure',0);
check(train,.4,'core-and-layer','max_mach',0);
check(C.pairs['round-4-0/pa-101325'],null,'core-and-layer','volume_mean_pressure_Pa',0);
check(C.mixed['round-4-0/pa-101325'].fields,.15,'pressure-cells','peak_departure',2);
for(const i of C.ratios.keys())check(C.pairs['round-9-0/vacuum'],null,'retained','volume_mean_density_kgpm3',0,i);
""")
  subprocess.run([node, '-e', program], input=json.dumps(study), text=True, check=True)
####


def test_nozzle_atmosphere_grid_matches_selected_pair_and_reports_screened_conditions(study):
  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to check the grid comparisons')
  ####
  source = pairs.TEMPLATE.read_text(encoding='utf-8')
  program = (pairs.TEMPLATE.with_name('coverage_bounds.js').read_text(encoding='utf-8')+'\n'+
             source[source.index('function sizePair('):source.index('const fill=')]+
             source[source.index('const pressureCheck='):source.index('function pressureRows(')]+
             source[source.index('const gridMeasures='):source.index('const gridLabel=')]+"""
const C=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const assert=require('node:assert/strict');
const designs=Object.keys(C.designs),num=String,pressure=String;
const airs=[...new Set(Object.keys(C.pairs).map(k=>k.split('/')[1]))].map(v=>[v,v]);
const all=[];
for(const [group,m] of [['alt',12],['pa',5],['design',3],['vacuum',6]]){
 const vacuum=group==='vacuum';
 const {columns,cells}=gridDataset(group,'0','end_m',2,null);
 assert.equal(columns.length,m);
 assert.equal(cells.length,21);
 for(const o of cells.flat()){
  const r=C.pairs[o.design+'/'+o.air][0];
  assert.equal(o.point,r);
  if(vacuum){
   assert.equal(o.value,r.windows[o.slot].fields[0]);
   assert.equal(o.right,null);
   assert.equal(o.mark.target,C.ratios[o.slot]);
  }else if(r.fields)assert.equal(o.value,r.fields[2][0]);
  else assert(o.stop==='Open'||o.stop==='Fold');
  all.push(r.guide_id)
 }
}
assert.equal(new Set(all).size,441);
for(const flow of ['0','50','change']){
 let tested=0,available=0;
 for(const group of ['alt','pa','design']){
  for(const o of gridDataset(group,flow,'end_m',2,null,'mixed').cells.flat()){
   const status=pressureCheck(o.design+'/'+o.air);
   if(status)tested++;
   if(!status?.fields[0]||(flow!=='0'&&!status.fields[50])){
    assert.equal(o.stop,status?'Withheld':'Outside');
    assert.equal(o.value,null);assert.equal(o.left,null);assert.equal(o.right,null);
    continue;
   }
   const a=status.fields[0].fields[2][0],b=status.fields[50]?.fields?.[2][0];
   assert.equal(o.value,flow==='0'?a:flow==='50'?b:b-a);
   available++;
  }
 }
 assert.equal(tested,new Set([...Object.keys(C.mixed),...Object.keys(C.inlets||{})]).size);
 assert(available>0);
 let additions=0;
 for(const group of ['alt','pa','design']){
  for(const o of gridDataset(group,flow,'end_m',2,null,'combined').cells.flat()){
   const id=o.design+'/'+o.air,ref=C.pairs[id],entry=pressureCheck(id);
   const winds=flow==='change'?[0,50]:[+flow];
   const use=winds.some(w=>ref[w].route==='bulk'||ref[w].route==='rejected')
       &&winds.every(w=>entry?.fields[w]?.route==='train');
   assert.equal(o.base,use?entry.fields:ref);
   const suffix=entry?.march_tail?.used?'-tail-'+entry.march_tail.method:
     entry?.restart?.used?'-restart':entry?.budget?.used?'-march-'+entry.budget.method:
     entry?.startup?.used?'-'+entry.startup.selected:'';
   assert.equal(o.method,use?'experimental-'+(entry.model||'mixed')+suffix:'standard');
   if(!use)continue;
   additions++;
   const a=entry.fields[0].fields[2][0],b=entry.fields[50]?.fields?.[2][0];
   assert.equal(o.value,flow==='0'?a:flow==='50'?b:b-a);
  }
 }
 assert(additions>0);
}
const set=gridDataset('alt','50','end_m',2,null,'combined');
for(const omit of [false,true])for(const group of ['air','nozzle']){
 const records=summarizeGrid(set.columns,set.cells,group,omit);
 assert.equal(records.length,group==='air'?12:21);
 for(const [i,r] of records.entries()){
  const all=group==='air'?set.cells.map(row=>row[i]):set.cells[i];
  const values=all.filter(o=>o.value!=null&&(!omit||!o.caution)).map(o=>o.value).sort((a,b)=>a-b);
  assert.equal(r.n,values.length);
  assert.equal(r.total,r.n+r.missing+(omit?r.flagged:0));
  if(!values.length){assert.equal(r.median,null);assert.equal(r.least,undefined);continue}
  assert.equal(r.least.value,values[0]);assert.equal(r.most.value,values.at(-1));
  const j=(values.length-1)/2;
  assert.equal(r.median,(values[Math.floor(j)]+values[Math.ceil(j)])/2)
 }
}
const zero=summarizeGrid([['','one']],[[{value:0}],[{value:null}]],'air',false)[0];
assert.equal(zero.n,1);assert.equal(zero.median,0);
const combo=C.pairs['round-9-0/under'];
const size=.25,d=gridSample(C,combo,2,null,'end_m','change',size);
assert(Math.abs(d.right-13.36)<.01&&Math.abs(d.left-27.27)<.01&&d.value===d.right-d.left);
const cycles=gridSample(C,combo,2,null,'complete_cells','50',size);
assert.equal(cycles.value,14);
for(const [key] of spanMeasures){
 const axis=key[5];
 const ub=C.columns.indexOf('max_'+axis+'_m'),lb=C.columns.indexOf('min_'+axis+'_m');
 const length=fields=>fields[ub]-fields[lb];
 const density=gridDataset('vacuum','0',key,0,null).cells.flat();
 assert.equal(density.length,126);
 for(const row of density)assert.equal(row.value,length(row.mark.fields));
 for(const branch of ['standard','combined']){
  for(const row of gridDataset('alt','change',key,2,null,branch).cells.flat()){
   if(row.value===null)continue;
   const {0:still,50:wind}=row.base;
   assert.equal(row.value,length(wind.fields[2])-length(still.fields[2]));
  }
 }
 const x=gridSample(C,combo,2,null,key,'50',size);
 const a=combo[50];
 assert(Math.abs(x.value-length(a.fields[2])*size/a.reference_diameter_m)<1e-8);
}
const y=gridSample(C,combo,0,null,'span_y_m','50',null).value;
assert(Math.abs(y-141.11)<.01&&y>combo[50].fields[0][1]*4);
assert.throws(()=>spanReader(['min_x_m'],'span_x_m'));
assert.throws(()=>spanReader(['min_x_m','max_x_m'],'span_x_m')([1,0]));
assert.deepEqual(cycles.span,[14,16]);
const bulk=gridSample(C,C.pairs['round-9-0/alt-10'],2,null,'shock_end_m','50',null);
assert.equal(bulk.value,null);
assert.equal(bulk.stop,'Bulk');
const limit=gridSample(C,combo,0,null,'end_m','0',.000001);
assert.equal(limit.stop,'Rerun');
assert.equal(limit.value,null);
assert.equal(gridSettings('vacuum','change','complete_cells').key,'end_m');
assert.equal(gridSettings('vacuum','change','end_m').flow,'0');
for(const [values,delta] of [[[],false],[[0],true],[[1e-10,4],false],[[-84,91],true]]){
 const scale=gridScale(values,delta);
 if(delta)assert(scale.low===-scale.high);
 for(const v of values)assert(!scale.background(v).join().includes('NaN'));
}
""")
  subprocess.run([node, '-e', program], input=json.dumps(study), text=True, check=True)
####


def test_supplementary_inlets_cover_all_pressure_sources_without_overwriting_the_cone_trials(study):
  extra, moderate = study['inlets'], study['mixed']
  assert len(extra) == 224 and len(moderate) == 125
  assert set(extra) & set(moderate) == {'cone-9-15/pa-10000', 'cone-4-15/alt-10'}
  eligible = {k for k, pair in study['pairs'].items() if pair['0']['route'] in ('bulk', 'train')}
  assert set(extra) | set(moderate) == eligible and len(eligible) == 347
  choked = [k for k in eligible if study['pairs'][k]['0']['discharge'] == 'sonic']
  assert len(choked) == 15 and all(k in extra for k in choked)
  for key, group in extra.items():
    delayed = group['model'] == 'extended'
    tests = group['trials']
    assert len(tests)+len(group['unattempted']) == (15 if delayed else 10)
    assert all(r['production_allowed'] == 'no' for r in tests)
    if delayed:
      assert not moderate[key]['fields'] and len(moderate[key]['trials']) == 10
      assert len(group['fields']) == 2
    ####
    if not group['fields']:
      assert any(r['stop'] != pairs.DECAY or r['caution'] for r in tests)
      continue
    ####
    assert not group['unattempted'] and all(r['stop'] == pairs.DECAY and not r['caution'] for r in tests)
    for wind, field in group['fields'].items():
      ref = study['pairs'][key][wind]
      assert field['guide_id'] == ref['guide_id'] and field['crosswind_mps'] == ref['crosswind_mps']
      assert field['pressure_study'] == group['model'] and field['pressure_trial_count'] == len(tests)
      assert field['mixed_handoff_diameters'] == group['scale']
      assert field['mixed_rings'] == 32
      assert bool(field['input']['march'].get('sonic_inlet')) == (key in choked)
      reference, = (t for t in tests if t['trial'] == 'radial-32')
      assert field['complete_cells'] == reference['completed_cycles']
      assert field['shock_end_m'] == reference['wind_decay_m' if int(wind) else 'still_decay_m']
    ####
  ####
####


def test_each_supplementary_pressure_field_has_both_partitions_and_shared_cell_faces(study):
  report = json.loads((pairs.COVERAGE/'inlet_meshes_v1.json').read_bytes())
  payload = pairs.OUTPUT.read_bytes().split(b'id="paired-data">')[1].split(b'</script>')[0]
  assert report['data_sha256'] == sha256(payload).hexdigest()
  fields = [v for r in study['inlets'].values() for v in r['fields'].values()]
  assert report['launches'] == 224
  assert report['fields'] == len(fields) and report['withheld'] == 448-len(fields)
  assert report['files'] == 4*len(fields)
  assert report['cells'] == sum(v['complete_cells'] for v in fields)
  assert report['shared_faces'] == 2*(report['cells']-len(fields))
  assert report['meshes'] == 12*len(fields)+2*report['cells']
  assert report['partition_error'] <= 1.e-8 and report['mirror_error'] <= 1.e-8
  assert report['inventory_error'] <= 3.e-7 and max(v['peak'] for v in report['volumes'].values()) <= .005
####
