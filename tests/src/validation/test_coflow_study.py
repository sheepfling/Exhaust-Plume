"""Four wind vectors at fixed supply, including refusals in thin air and vacuum."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import shutil
import subprocess

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts import coverage_coflow as air, export_plume_regions as archive


@pytest.fixture(scope='module')
def survey():
  return air.read_study()
####


def _rows(path):
  with path.open(encoding='utf-8') as stream:
    yield from csv.DictReader(stream)
  ####
####


def test_wind_cases_share_one_launch_and_only_one_pressure_evidence_set(survey):
  assert len(survey) == 441
  for index in range(2):
    assert len({key.split('/')[index] for key in survey}) == 21
  ####
  routes = Counter()
  digests = set()
  for key, item in survey.items():
    if 'window' in item:
      assert not item['window']['crosswind_mps'] and not item.get('trials')
      assert 'fields' not in item and len(item['window']['windows']) == 6
      for window in item['window']['windows']:
        cfg = FullPlumeCase.model_validate_json(json.dumps(window['input']), strict=True)
        assert canonical_digest(cfg) == window['digest'] and not any(cfg.wind_mps)
      ####
      routes['free'] += 1
      continue
    ####
    fields = item['fields']
    route = fields[0]['route']
    routes[route] += 1
    for i, field in enumerate(fields):
      parent = fields[i % 2]
      cfg = FullPlumeCase.model_validate_json(json.dumps(field['input']), strict=True)
      assert canonical_digest(cfg) == field['input_digest_sha256'] not in digests
      digests.add(field['input_digest_sha256'])
      assert cfg.wind_mps == ((i//2)*50., (i%2)*50., 0.)
      assert (cfg.total_pressure_Pa, cfg.total_temperature_K, cfg.gas.gamma) == (2026500., 800., 1.4)
      if i >= 2:
        assert cfg == air.following(parent) and field['guide_id'] == parent['guide_id']
      ####
      assert field['route'] == route and len(field['fields']) == len(air.pairs.LEVELS)
      assert max(q[0] for q in field['recovery'][:3]) == field['fields'][0][0]
      assert [v[2:] for v in field['cycles']] == [v[2:] for v in fields[0]['cycles']]
      assert len(field['cycles']) == len(field['cell_transfers']) == (field['complete_cells'] or 0)
      if route != 'train':
        assert not field['cycles']
        if route == 'bulk':
          assert field['complete_cells'] is None and field['shock_end_m'] is None
        else:
          assert route in ('matched', 'subsonic')
          assert field['complete_cells'] == 0 and field['shock_end_m'] == 0.
        ####
        continue
      ####
      assert len(item['trials']) == 10 and item['trials'][-1][0] == 1024
      assert all(row[3] == 'pressure-oscillation-decayed' and row[7] > 1. for row in item['trials'])
      assert item['trials'][1][(5, 6, 8, 9)[i]] == field['shock_end_m']
      assert field['cycles'][-1][1][0] == field['shock_end_m']
      assert [c[3] for c in field['cycles'][-2:]] == [1, 2]
      assert all(c[2] <= .01 for c in field['cycles'][-2:])
      assert all(c[3] < 2 for c in field['cycles'][:-1])
      assert 0 <= field['cell_error_bound'] <= 1.e-7
    ####
  ####
  assert routes == dict(train=49, bulk=298, matched=9, subsonic=13, free=72)
  assert len(digests) == 1476
####


def test_spatial_levels_and_handoffs_match_the_interactive_guide(survey):
  seen = set()
  for row in _rows(air.SIZES):
    key = row['design']+'/'+row['condition']
    i = (2*int(float(row['coflow_mps']))+int(float(row['crosswind_mps'])))//50
    point = survey[key]['fields'][i]
    level = air.pairs.LEVELS.index(float(row['minimum_exhaust_fraction']))
    assert (key, i, level) not in seen
    seen.add((key, i, level))
    assert row['case_id'] == point['case_id'] and row['input_digest_sha256'] == point['input_digest_sha256']
    assert [float(row[k]) for k in air.pairs.COLUMNS] == point['fields'][level]
    assert row['production_claim_allowed'] == 'False'
  ####
  assert len(seen) == 1476*len(air.pairs.LEVELS)
  cells = defaultdict(list)
  for row in _rows(air.TRANSFERS):
    cells[row['case_id']].append(row)
    assert max(float(row[k]) for k in air.gas.BALANCES) <= 1.e-7
  ####
  trials = Counter(row['case_id'] for row in _rows(air.PRESSURE))
  assert len(trials) == len(cells) == 98 and set(trials.values()) == {10}
  cases = list(_rows(air.CASES))
  assert len(cases) == len({q['case_id'] for q in cases}) == 738
  for row in cases:
    point = survey[row['design']+'/'+row['condition']]['fields'][2+int(float(row['crosswind_mps'])/50)]
    assert row['input_digest_sha256'] == point['input_digest_sha256']
    assert float(row['max_flux_error_bound']) <= 1.e-7 and float(row['max_gas_error_bound']) <= 1.e-7
    faces = cells.pop(row['case_id'], [])
    assert len(faces) == (point['complete_cells'] or 0)
    for (start, metrics, peak, weak), face in zip(point['cycles'], faces, strict=True):
      assert [start, metrics[0], peak, weak] == [float(face[k]) for k in ('start_m', 'end_m', 'peak_departure', 'weak_count')]
      assert face['source_digest_sha256'] == row['input_digest_sha256']
    ####
    for left, right in zip(faces, faces[1:]):
      assert left['end_m'] == right['start_m'] and left['outlet_station'] == right['inlet_station']
    ####
  ####
  assert not cells
####


def test_full_and_mirrored_wind_meshes_use_the_same_region_evidence(survey):
  ledger = json.loads((air.COVERAGE/'coflow_meshes_v1.json').read_bytes())
  raw = air.OUTPUT.read_bytes().split(b'id="paired-data">')[1].split(b'</script>')[0]
  assert ledger['data_sha256'] == sha256(raw).hexdigest()
  assert ledger['launches'] == len(survey) and ledger['fields'] == 1476
  assert ledger['windows'] == 72*6 and ledger['files'] == 4*1476+2*72*6
  fields = [p for q in survey.values() for p in q.get('fields', ())]
  assert ledger['cells'] == sum(len(p['cycles']) for p in fields)
  assert ledger['shared_faces'] == 2*(ledger['cells']-4*49)
  assert ledger['partition_error'] <= 1.e-8 and ledger['mirror_error'] <= 1.e-8
  assert ledger['inventory_error'] <= 3.e-7 and max(v['peak'] for v in ledger['volumes'].values()) <= .005
####


def test_oblique_archive_keeps_transfers_cutoffs_and_late_recovery(survey, tmp_path):
  point = survey['round-9-0/under']['fields'][3]
  path = tmp_path/'oblique.json'
  archive.export(path, coflow=True, case_id=point['case_id'])
  saved = json.loads(path.read_bytes())
  assert saved['reference_guide_id'] == 'T2-A2-G2-under-wind'
  assert saved['input'] == point['input'] and saved['input']['wind_mps'] == [50., 50., 0.]
  assert saved['complete_cells'] == 14 and len(saved['pressure_trials']) == 10
  assert saved['regions']['cell-14']['end_m'] == saved['shock_end_m'] == pytest.approx(8.778598)
  assert saved['recovery']['last_supersonic_bracket_m'] == point['recovery'][-1]
  assert saved['end_m'] == saved['recovery']['exhaust']['path_m'] == pytest.approx(283.50529)
  appreciable = saved['regions']['0.1']
  assert appreciable['end_m'] == pytest.approx(24.799675)
  assert appreciable['volume_mean_temperature_K'] == pytest.approx(353.86, abs=.01)
  mixed, = saved['conditional_models']
  assert mixed['reference_guide_id'] == saved['reference_guide_id']
  assert (mixed['coflow_mps'], mixed['crosswind_mps']) == (50., 50.)
  assert mixed['input']['wind_mps'] == saved['input']['wind_mps']
  assert mixed['assumptions']['path_column'] == 'oblique_decay_m'
  check = next(t for t in mixed['pressure_trials'] if t['trial'] == 'radial-32')
  assert mixed['shock_end_m'] == check['oblique_decay_m'] == pytest.approx(8.7789933)
  assert check['wind_decay_m'] != mixed['shock_end_m'] != saved['shock_end_m']
  assert mixed['recovery']['exhaust']['path_m'] == mixed['end_m']
  assert mixed['regions']['cell-14']['end_m'] == mixed['shock_end_m']
  assert mixed['assumptions']['original_input_sha256'] == saved['input_digest_sha256']
  assert {r['coflow_mps'] for r in archive.region_rows(saved)} == {50.}
  assert all(r['reference_guide_id'] == saved['reference_guide_id'] for r in archive.region_rows(saved))
  for parts in saved['partitions'].values():
    for prop in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'total_enthalpy_J'):
      assert sum(saved['regions'][p][prop] for p in parts) == pytest.approx(saved['regions']['all'][prop], rel=3.e-7)
    ####
  ####
  assert not saved['production_allowed']
####



def test_four_wind_ranges_keep_a_common_denominator_and_replayable_extremes():
  node = shutil.which('node')
  if not node:
    pytest.skip('Node required for the interactive range calculation')
  ####
  program = air.TEMPLATE.with_name('coverage_bounds.js').read_text(encoding='utf-8')+'\n'
  program += air.TEMPLATE.with_name('coverage_wind_ranges.js').read_text(encoding='utf-8')+r"""
const fs=require('node:fs'), assert=require('node:assert/strict');
const page=fs.readFileSync(process.argv[1],'utf8');
function load(name){return JSON.parse(page.split('id="'+name+'">')[1].split('</script>')[0])}
const {coflow:series,columns,levels}=load('paired-data');
const alternatives=load('inlet-winds').coflow;
const controls={nozzle:'all',air:'all',model:'standard',metric:'end_m',cut:2,omit:false,relation:'absolute'};
function run(overrides={}){
 const opts={...controls,...overrides};
 return windRange(series,alternatives,columns,opts)
}
const all=run();
assert.equal(all.totals.used,369);
assert.equal(all.totals.open,72);
assert.equal(all.totals.trains,49);
assert.equal(all.totals.unresolved,298);
assert.equal(all.totals.absent,22);
for(const [metric]of spanMeasures){
 const axis=metric[5];
 const hi=columns.indexOf('max_'+axis+'_m'),lo=columns.indexOf('min_'+axis+'_m');
 const span=c=>c.fields[0][hi]-c.fields[0][lo];
 for(const model of ['standard','combined']){
  const result=run({model,metric,cut:0,relation:'difference'});
  assert.equal(result.totals.used,369);
  for(const record of result.records){
   if(!record.points)continue;
   const values=record.points.map(span);
   assert(values.every(x=>x>0));
   assert.deepEqual(record.values,values.map(x=>x-values[0]));
  }
 }
}
const space=run({nozzle:'round-9-0',air:'under',metric:'span_x_m',cut:0});
assert(Math.abs(space.rows[1].median-63.86)<.01);
const clean=run({omit:true});
assert.equal(clean.totals.used,53);
assert.equal(clean.totals.trains,12);
assert.equal(clean.totals.unresolved,33);
assert.equal(clean.totals.absent,8);
assert.equal(new Set(clean.records.filter(v=>v.status==='included').map(r=>r.id.split('/')[0])).size,13);
for(const [metric,cut,expected]of [
 ['end_m',2,[19.07,8.60,23.90,12.14]],['maximum_diameter_m',2,[1.51,1.48,1.30,1.28]],
 ['end_m',0,[187.92,82.50,463.16,148.74]],['maximum_diameter_m',0,[69.13,14.16,13.55,11.65]],
 ['end_x_m',2,[19.07,7.97,23.90,11.64]],['end_drift_m',2,[0,2.60,0,2.98]],
 ['volume_m3',2,[20.76,8.08,19.89,9.38]],
 ['volume_mean_temperature_K',2,[359,362,352,355]],
 ['volume_mean_pressure_Pa',2,[54030,54060,54030,54050]],['volume_mean_mach',2,[.404,.459,.523,.564]],
]){
 const tol=metric==='volume_mean_temperature_K'?.5:metric==='volume_mean_pressure_Pa'?5:metric==='volume_mean_mach'?.0005:.005;
 const summary=run({metric,cut,omit:true});
 assert.equal(summary.totals.used,53);
 for(const {i,median}of summary.rows)assert(Math.abs(median-expected[i])<=tol,[metric,i,median])
}
for(const [air,n] of Object.entries({altitudes:252,pressures:105,ratios:63,vacuum:21})){
 assert.equal(run({air}).totals.matched,n)
}
assert.equal(run({air:'vacuum'}).totals.used,0);
assert.equal(run({air:'vacuum'}).rows.length,0);
assert.equal(run({nozzle:'round-9-0'}).totals.matched,21);
for(const {i,low,median,high} of all.rows){
 const sorted=Object.values(series).filter(r=>r.fields).map(r=>r.fields[i].fields[2][0]).sort((a,b)=>a-b);
 assert.equal(low.values[i],sorted[0]);
 assert.equal(high.values[i],sorted.at(-1));
 assert.equal(median,sorted[184])
}
const counts=run({metric:'complete_cells'});
assert.equal(counts.totals.used,49);
assert.equal(counts.totals.noTrain,22);
assert.equal(counts.totals.bulk,298);
const maps=Object.entries(alternatives);
assert.ok(maps.length);
const additions=maps.filter(([k])=>series[k].fields[0].route==='bulk');
const combined=run({model:'combined',metric:'shock_end_m'});
assert.equal(combined.totals.trains,49+additions.length);
assert.equal(combined.totals.experimental,additions.length);
assert.equal(run({model:'mixed'}).totals.used,maps.length);
const gaps=run({metric:'end_drift_m',relation:'percent'});
assert.equal(gaps.totals.used,0);
assert.equal(gaps.totals.zeroBase,369);
for(const [metric]of windRangeMetrics){
 const q=run({metric,model:'combined',omit:true});
 assert.equal(q.totals.matched,q.totals.open+q.totals.used+q.totals.omitted+q.totals.bulk+q.totals.noTrain);
 assert.equal(q.totals.retainedFlags,0);
 for(const entry of q.records.filter(r=>r.values)){
  assert.equal(entry.points.length,4);
  assert.ok(entry.values.every(Number.isFinite));
  assert.ok(entry.points.every(c=>!c.low_temperature_caution&&!c.uniform_atmosphere_caution&&
   !(c.discharge==='supersonic'&&c.exit_pressure_Pa<c.ambient_Pa*.9999)))
 }
}
for(const relation of ['difference','percent']){
 const opts={...controls,relation,model:'combined',metric:'volume_mean_temperature_K',cut:0};
 const values=run(opts),files=windRangeRows(values,columns,levels,opts);
 assert.equal(files.length,1476+72);
 assert.equal(files.filter(c=>c.status==='open-window').length,72);
 for(const row of files.filter(c=>c.status==='included')){
  const key=row.setting;
  const original=series[key].fields[0];
  const expected=original.route==='bulk'&&alternatives[key]?alternatives[key]:series[key];
  const index=Number(row.coflow_mps===50)*2+Number(row.crosswind_mps===50);
  const base=expected.fields[0].fields[0][8], local=expected.fields[index].fields[0][8];
  assert.equal(row.pressure_model,expected.model||'standard');
  assert.equal(row.source_digest_sha256,expected.fields[index].input_digest_sha256);
  assert.equal(row.volume_mean_temperature_K,local);
  assert.equal(row.comparison_value,relation==='difference'?local-base:100*(local/base-1));
  assert.equal(row.production_claim_allowed,false)
 }
}
const q=run({model:'combined',air:'under',nozzle:'round-9-0',metric:'complete_cells'});
assert.equal(q.totals.used,1);
assert.equal(q.totals.experimental,0);
for(const entry of q.rows)assert.equal(entry.median,14);
"""
  subprocess.run([node, '-e', program, str(air.OUTPUT)], check=True)
####


def test_sizing_drawing_uses_nested_rims_and_pressure_caps_on_one_metric_scale():
  node = shutil.which('node')
  if not node:
    pytest.skip('Node required to check the vector drawing')
  ####
  program = '\n'.join(
    air.TEMPLATE.with_name(name).read_text(encoding='utf-8')
    for name in ('coverage_bounds.js', 'coverage_sections.js', 'coverage_wind_drawing.js')
  ) + r"""
const fs=require('node:fs'),assert=require('node:assert/strict');
const page=fs.readFileSync(process.argv[2],'utf8');
const load=name=>JSON.parse(page.split('id="'+name+'">')[1].split('</script>')[0]);
const {coflow:series,columns,levels}=load('paired-data'),alternatives=load('inlet-winds').coflow;
const help={title:'A < B & C',source:'Supply',exit:'Exit',model:'STANDARD',stop:'Initial'};
let n=0,m=0,k=0,p=0;
assert.equal(Object.keys(series).length,441);
for(const groups of [series,alternatives])for(const [key,study]of Object.entries(groups)){
 try{
  const w=study.window;
  for(const [ix,row]of (w?w.windows:levels).entries()){
   const views=w?[{...w,window:row}]:study.fields;
   const selected=w?2:ix;
   const {panels,scale,expansion}=windDrawingPanels(views,columns,levels,selected);
   assert.equal(expansion,!!w);
   assert.equal(panels.length,w?1:4);
   for(const [j,plot]of panels.entries()){
    const c=views[j],values=w?row.fields:c.fields[ix];
    assert.equal(plot.m.end_m,values[0]);
    assert.equal(plot.m.maximum_diameter_m,values[1]);
    assert.equal(plot.m.volume_m3,values[2]);
    assert.equal(plot.selected,w?0:ix);
    assert.equal(plot.layers[0].index,plot.selected);
    assert(plot.layers.every(q=>levels[q.index]>=levels[plot.selected]));
    assert((plot.x[1]-plot.x[0])*scale<=660.000001);
    assert((plot.y[1]-plot.y[0])*scale<=245.000001);
    if(c.route==='train'){
     assert.equal(plot.caps.length,c.complete_cells);
     assert.deepEqual(plot.caps.at(-1),plot.axis[c.core_span[2]-c.spans[selected][1]]);
     p+=plot.caps.length;
    }else assert.deepEqual(plot.caps,[]);
    m++;
   }
   if(n%19===0||key==='round-9-0/under'||key==='round-9-0/vacuum'){
    const svg=windDrawingSVG(views,columns,levels,selected,help);
    assert(svg.includes('<title>A &lt; B &amp; C</title>'));
    assert(!/NaN|undefined|Infinity/.test(svg));
    assert.equal((svg.match(/<circle /g)||[]).length,panels.reduce((a,b)=>a+b.caps.length,0));
    assert.equal(svg.includes('Final size unknown'),!!w);
    k++;
   }
   n++;
  }
 }catch(e){console.log('failed',key,study.model);throw e}
}
assert.equal(n,369*5+72*6+5*Object.keys(alternatives).length);
assert.equal(m,369*4*5+72*6+4*5*Object.keys(alternatives).length);
assert(k>100&&p>0);
const bad=structuredClone(series["round-9-0/under"].fields);
bad[0].caps[0]=1e6;
assert.throws(()=>windDrawingPanels(bad,columns,levels,2),/Unmatched pressure/);

"""
  subprocess.run([node, '-', str(air.OUTPUT)], input=program, text=True, check=True)
####
