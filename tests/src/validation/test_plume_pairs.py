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
 const bulk=Object.values(C.pairs).find(p=>p[50]?.route==='bulk');
 await check(bulk,null,0,'core-and-layer','max_pressure_Pa',bulk[50].core?2:1);
 const launch=Object.values(C.pairs).find(p=>p[0].windows&&!p[50]);
 for(const i of C.ratios.keys())await check(launch,.25,0,'retained','volume_mean_density_kgpm3',1,0,i);
})().catch(e=>{console.error(e);process.exitCode=1});
""")
  subprocess.run([node, '-e', program], input=json.dumps(study), text=True, check=True)
####


def test_nozzle_atmosphere_grid_matches_selected_pair_and_reports_screened_conditions(study):
  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to check the grid comparisons')
  ####
  source = pairs.TEMPLATE.read_text(encoding='utf-8')
  program = (source[source.index('function sizePair('):source.index('const fill=')]+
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
const combo=C.pairs['round-9-0/under'];
const size=.25,d=gridSample(C,combo,2,null,'end_m','change',size);
assert(Math.abs(d.right-13.36)<.01&&Math.abs(d.left-27.27)<.01&&d.value===d.right-d.left);
const cycles=gridSample(C,combo,2,null,'complete_cells','50',size);
assert.equal(cycles.value,14);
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
