"""Wind sign, forward limits, inventory and replay of the axial comparison."""

from collections import Counter, defaultdict
import csv
import json
from math import isclose
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume import counterflow as oppose
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts import coverage_counterflow as wind, validate_counterflow as cold
from scripts.coverage_matrix import csv_text

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope='module')
def axial():
  data = wind.OUTPUT.read_text(encoding='utf-8').split('id="payload">', 1)[1].split('</script>', 1)[0]
  return json.loads(data)
####


def _records(path):
  with path.open(encoding='utf-8', newline='') as stream:
    yield from csv.DictReader(stream)
  ####
####


def test_cold_penetration_evidence_is_reproducible_and_does_not_qualify_a_handoff(axial):
  rows = cold.compare()
  assert csv_text(rows) == cold.COMPARISON.read_text(encoding='utf-8')
  assert rows == axial['comparison']
  stats = cold.summarize(rows)
  assert stats['observed'] == 22 and stats['compared'] == stats['high'] == 21
  assert stats['beyond'] == 2 and stats['large'] == 15
  assert .220 < stats['median_error'] < .222
  assert all(r['production_claim_allowed'] is False for r in rows)
####


def test_photographic_extent_is_separate_from_the_axis_stagnation_series(axial):
  data = cold.wake()
  assert data == axial['wake']
  assert csv_text(data) == cold.PHOTO_COMPARISON.read_text(encoding='utf-8')
  assert [r['mark'] for r in data] == list(range(1, 8))
  assert sum(r['relative_difference'] > 0 for r in data) == 4
  assert sum(r['forward_before_observed'] for r in data) == 6
  assert Counter(r['zero_sensitivity'] for r in data) == {'longer': 3, 'shorter': 3, 'overlap': 1}
  assert all(r['production_claim_allowed'] is False and r['min_zero_D'] < r['default_zero_impulse_D'] < r['max_zero_D']
             and r['min_forward_D'] < r['default_forward_limit_D'] < r['max_forward_D'] for r in data)
  assert data[-1]['visible_advance_D'] == 1.04
  assert data[-1]['min_forward_D'] > data[-1]['max_advance_D']
####


def test_angled_photographs_are_detached_from_the_axis_stagnation_measurements(axial):
  rows = wind.photos.published()
  assert rows == axial['spray']
  assert len(rows) == 24
  assert sum(r['accepted_readings'] for r in rows if r['nodes'] == 128) == 70
  for index in range(0, 24, 3):
    group = rows[index:index+3]
    assert [(v['nodes'], v['tail_stations']) for v in group] == list(wind.photos.LEVELS)
    assert max(r['edge_upwind_D'] for r in group)-min(r['edge_upwind_D'] for r in group) < .002
    assert all(r['center_turned'] == (r['panel'] in ('14a', '14b')) for r in group)
    assert all(r['production_claim_allowed'] is False for r in group)
  ####
  example = next(r for r in rows if r['nodes'] == 128 and r['panel'] == '15c')
  assert example['min_photo_D'] > example['edge_upwind_D']+2.5
  assert wind.photos.measure(next(wind.photos.observations()), 64, 641) == rows[0]
####


def _winds(series):
  for cross, label in ((0., 'fields'), (50., 'crossed')):
    for velocity, field in zip(wind.AXIAL, series[label], strict=True):
      yield cross, velocity, field
    ####
  ####
####


def test_every_source_carries_the_same_initial_condition_and_explicit_missing_endpoints(axial):
  assert axial['cross'] == 50.
  assert axial['axial'] == list(wind.AXIAL)
  assert axial['names'] == list(wind.DETAILS)
  assert axial['levels'] == list(wind.pairs.LEVELS)
  cases = axial['cases']
  assert len(cases) == 441
  assert all(len({k.split('/')[i] for k in cases}) == 21 for i in (0, 1))
  counts = Counter()
  digests = set()
  prefix = Counter()
  records = {(r['setting'], float(r['crosswind_mps']), float(r['axial_mps'])): r for r in _records(wind.CASES)}
  assert len(records) == 441*18
  for key, series in cases.items():
    base = FullPlumeCase.model_validate_json(json.dumps(series['input']), strict=True) if series['input'] else None
    for cross, velocity, field in _winds(series):
      r = field['case']
      csv_row = records.pop((key, cross, velocity))
      assert r['setting'] == key and r['axial_mps'] == velocity
      assert all(v == ('' if r.get(k) is None else str(r[k])) for k, v in csv_row.items())
      assert r['production_claim_allowed'] is False
      counts[cross, r['status']] += 1
      if not base:
        assert set(field) == {'case'} and r['status'] in ('vacuum', 'expansion-only')
        assert r['final_length_m'] is None
        continue
      ####
      assert base.wind_mps == (0., 0., 0.) and canonical_digest(base) == r['parent_sha256']
      if velocity < 0.:
        cfg = oppose.CounterflowCase.from_still(base, -velocity, crosswind_mps=(cross, 0.))
        assert r['final_length_m'] is None and not r['return_flow_resolved']
        assert 0. < r['retained_m'] <= r['forward_limit_m']
        if cross:
          assert r['zero_impulse_m'] is None
          if r['status'] == 'counterflow-section-limit':
            assert r['retained_m'] < r['forward_limit_m']
          ####
        else:
          assert r['forward_limit_m'] < r['zero_impulse_m']
        ####
        assert r['last_mean_mps'] >= -velocity*(1.-1.e-7)
        # The speed cut can fall between two native pressure stations.
        # Keep the last complete disk without crediting later cycles.
        if r['status'] == 'counterflow-speed-limit' and r['retained_m'] < r['forward_limit_m']:
          assert velocity == -100. and r['last_mean_mps'] > -velocity
          assert r['shock_end_m'] is None and r['pressure'] in ('train', 'bulk')
          prefix[cross, r['pressure']] += 1
        ####
        if r['ten_open']:
          counts[cross, velocity] += 1
        ####
      else:
        parent = base
        if cross:
          parent = base.model_copy(update={'case_id': series['crossed'][0]['case']['case_id'], 'wind_mps': (0., cross, 0.)})
        ####
        cfg = parent.with_conditions(coflow_mps=velocity) if velocity else parent
        assert r['final_length_m'] == r['retained_m'] and not r['ten_open']
        assert r['zero_impulse_m'] is None
      ####
      assert cfg.wind_mps == (velocity, cross, 0.) and cfg.case_id == r['case_id']
      assert canonical_digest(cfg) == r['input_sha256'] not in digests
      digests.add(r['input_sha256'])
      for k in (*wind.gas.BALANCES, 'gas_error_bound'):
        assert 0. <= r[k] <= 1.e-7
      ####
    ####
  ####
  assert not records and len(digests) == 369*18
  pure = {label: n for (u, label), n in counts.items() if u == 0.}
  assert pure == {'vacuum': 21*9, 'expansion-only': 51*9, 'mixed-to-thresholds': 369*5,
                  'counterflow-speed-limit': 369*4, -10.: 20, -25.: 115, -50.: 369, -100.: 369}
  for s in ('vacuum', 'expansion-only', 'mixed-to-thresholds'):
    assert counts[50., s] == pure[s]
  ####
  assert prefix == {(0., 'train'): 36, (50., 'train'): 49, (50., 'bulk'): 8}
  assert counts[50., 'counterflow-section-limit'] == 389
  assert counts[50., 'counterflow-section-limit'] + counts[50., 'counterflow-speed-limit'] == 369*4
####

def test_axial_slices_preserve_each_inventory_and_only_completed_shock_faces(axial):
  cells = defaultdict(list)
  for row in _records(wind.TRANSFERS):
    cells[row['case_id']].append(row)
  ####
  parts = defaultdict(list)
  for row in _records(wind.REGIONS):
    parts[row['case_id']].append(row)
  ####
  clipped = Counter()
  precise = 0
  for series in axial['cases'].values():
    for cross, _, item in _winds(series):
      if 'parts' not in item:
        continue
      ####
      r = item['case']
      faces = cells.pop(r['case_id'], [])
      regions = parts.pop(r['case_id'])
      entries = [dict(zip(wind.DETAILS, a, strict=True)) for a in item['parts']]
      for p, entry in zip(regions, entries, strict=True):
        assert all(p[k] == ('' if v is None else str(v)) for k, v in entry.items())
        assert p['input_sha256'] == r['input_sha256']
        if p['part'] == 'minimum':
          assert p['touches_last_section'] == str(item['through'][axial['levels'].index(entry['at_least'])])
        ####
      ####
      wind._check_regions(r, dict(item, parts=entries), crossed=bool(cross))
      assert 0. <= r['preview_error_over_width'] <= wind.sections.TOLERANCE
      precise += int(item['sections'][2].startswith('!'))
      assert len(faces) == len(item['caps']) == (r['retained_cells'] or 0)
      data = wind.sections.decode_sections(item['sections'])
      errors = wind.volume_errors(data, entries, [p[0] for p in item['caps']])
      assert all(error <= wind.VOLUME_LIMIT for _, error in errors)
      assert [float(f['end_m']) for f in faces] == item['ends']
      if r['pressure'] == 'bulk':
        assert r['shock_end_m'] is None and r['retained_cells'] is None
      elif r['pressure'] == 'train':
        if r['retained_cells'] != r['source_cells']:
          clipped[cross, r['axial_mps']] += 1
          assert r['shock_end_m'] is None and len(faces) < r['source_cells']
        else:
          assert r['shock_end_m'] == item['ends'][-1] and [int(f['weak_count']) for f in faces[-2:]] == [1, 2]
        ####
      else:
        assert r['retained_cells'] == 0 and r['shock_end_m'] == 0.
      ####
      for index, face in enumerate(faces):
        assert int(face['cell']) == index+1 and face['input_sha256'] == r['input_sha256']
        assert max(float(face[k]) for k in wind.gas.BALANCES) <= 1.e-7
        i, peak, weak, error = item['caps'][index]
        assert [peak, weak, error] == [float(face[k]) for k in ('peak_departure', 'weak_count', 'preview_rim_error_over_width')]
        assert np.allclose(data[i, [0, 1, 3, -1]]*[1., 1., 2., 2.],
                           [float(face[k]) for k in ('outlet_x_m', 'outlet_y_m', 'outlet_core_width_m', 'outlet_width_m')],
                           rtol=2.e-7, atol=1.e-12)
        if index:
          assert face['inlet_station'] == faces[index-1]['outlet_station']
          assert face['start_m'] == faces[index-1]['end_m']
        ####
      ####
    ####
  ####
  assert not cells and not parts and precise > 0 and clipped[0., -100.] == 36
  assert sum(n for (u, _), n in clipped.items() if not u) == 36
  assert clipped[50., -100.] > 0
####


def test_forward_routes_in_the_master_matrix_keep_the_mirrored_control_and_reject_an_endpoint(axial, tmp_path):
  groups, following = [], []
  for key, series in axial['cases'].items():
    if not series['input']:
      continue
    ####
    for cross, label in ((0., 'fields'), (50., 'crossed')):
      reference = series[label][0]['case']
      follow = series[label][axial['axial'].index(50.)]['case']
      group = key+'/'+label
      groups.append(dict(id=group))
      following.append(dict(group=group, source=key, case_id=follow['case_id'], shape='curved' if cross else 'straight',
                            route=follow['pressure'], reference_path_m=reference['ten_end_m'], end_m=follow['ten_end_m'],
                            complete_cells=follow['retained_cells']))
    ####
  ####
  rows = wind.roadmap(groups, following)
  assert len(rows) == 2952
  assert all(g['opposed_outputs'] == g['opposed_attempts'] == 4 for g in groups)
  flat = groups[::2]
  assert sum(g['opposed_cells'] for g in flat) == 3*826+726
  assert sum(g['opposed_interrupted'] for g in flat) == 36
  assert sum(g['opposed_open'] for g in flat) == 873
  assert sum(g['opposed_primary'] for g in flat) == 49*4-36
  assert sum(g['opposed_censored'] for g in flat) == 420
  assert sum(g['opposed_trains'] for g in flat) == 49*3
  assert not sum(g['opposed_geometry'] for g in flat)
  oblique = groups[1::2]
  assert sum(g['opposed_geometry'] for g in oblique) == sum(r['geometry_limit'] for r in rows) == 389
  assert sum(g['opposed_primary'] for g in oblique) == sum(g['opposed_trains'] for g in oblique) == 146
  assert sum(g['opposed_censored'] for g in oblique) == 499
  assert sum(g['opposed_cells'] for g in oblique) == 2913
  assert sum(g['opposed_open'] for g in oblique) == 873
  assert all(bool(r['cross']) == (r['zero_impulse_m'] is None) for r in rows)
  data = list(_records(wind.CASES))
  bad = next(r for r in data if r['status'] == 'counterflow-speed-limit')
  bad['final_length_m'] = bad['retained_m']
  path = tmp_path/'bad.csv'
  path.write_text(csv_text(data), encoding='utf-8')
  with pytest.raises(ValueError, match='Unverified opposing'):
    wind.roadmap(groups, following, path=path)
  ####
####


def test_censored_pressure_trials_never_give_a_full_decay_range(axial):
  pressure = defaultdict(list)
  for r in _records(wind.PRESSURE):
    pressure[r['case_id']].append(r)
  ####
  assert len(pressure) == 49*18
  withheld, mixed, primary = 0, 0, 0
  for group in axial['cases'].values():
    for cross, _, item in _winds(group):
      row = item['case']
      if row['pressure'] != 'train':
        assert 'trials' not in item
        continue
      ####
      series = pressure.pop(row['case_id'])
      assert len(series) == row['pressure_trials'] == 10
      primary_rings = group['input']['march']['rings']
      ends = []
      for g, record in zip(item['trials'], series, strict=True):
        assert all(record[k] == ('' if z is None else str(z)) for k, z in g.items())
        assert record['input_sha256'] == row['input_sha256']
        assert g['beyond_forward_limit'] == (g['axial_decay_m'] is None)
        if not g['beyond_forward_limit']:
          ends.append(g['axial_decay_m'])
        ####
        if (g['rings'], g['step_divisor'], g['budget_multiplier']) == (primary_rings, 1, 1):
          assert g['reference_cells'] == row['source_cells']
          if g['beyond_forward_limit']:
            assert row['shock_end_m'] is None
          else:
            assert isclose(g['axial_decay_m'], row['shock_end_m'], rel_tol=2.e-7)
          ####
        ####
      ####
      assert 10-len(ends) == row['censored_pressure_trials']
      if cross and row['axial_mps'] == -100.:
        assert not ends and row['shock_end_m'] is None
      elif cross and row['axial_mps'] == -50.:
        if row['setting'] == 'round-9-0/alt-20':
          assert len(ends) == 1 and row['retained_cells'] == 18 and row['source_cells'] == 19
          assert row['shock_end_m'] is None
        else:
          assert len(ends) == 10
        ####
      ####
      if not cross and row['axial_mps'] == -100.:
        withheld += 10-len(ends)
        mixed += int(0 < len(ends) < 10)
        primary += int(row['shock_end_m'] is not None)
        assert len(ends) < 10
      ####
      if len(ends) < 10:
        assert row['axial_mps'] < 0. and row['decay_earliest_m'] is None and row['decay_latest_m'] is None
        assert row['decay_fewest_cells'] is None and row['decay_most_cells'] is None
      else:
        assert len(ends) == 10 and (min(ends), max(ends)) == (row['decay_earliest_m'], row['decay_latest_m'])
      ####
    ####
  ####
  assert (withheld, mixed, primary) == (420, 20, 13) and not pressure
####


def _node(program):
  node = shutil.which('node')
  if not node:
    pytest.skip('Requires Node for offline browser code')
  ####
  subprocess.run([node, '-'], input=program, text=True, check=True)
####


def test_long_following_fields_use_double_precision_in_both_decoders(axial):
  series = axial['cases']['cone-64-15/alt-0']
  item = series['fields'][axial['axial'].index(100.)]
  encoded = item['sections']
  assert encoded[2].startswith('!')
  assert wind.sections.compact_sections(encoded) == encoded
  decoded = wind.sections.decode_sections(encoded)
  assert isclose(decoded[-1, 0], item['case']['retained_m'], rel_tol=1.e-7)
  assert np.any(decoded[:, 0].astype(np.float32) != decoded[:, 0])
  with pytest.raises(ValueError, match='double precision'):
    wind.sections.decode_sections([encoded[0], encoded[1], '!'])
  ####
  lib = Path(wind.sections.__file__).with_suffix('.js').read_text(encoding='utf-8')
  program = lib+'\nconst encoded='+json.dumps(encoded)+',expected='+json.dumps(decoded.tolist())+r""";
const assert=require('node:assert/strict');
for(let slot=0;slot<6;slot++){
 const ref=[slot,0,encoded[0]-1];ref.source=encoded;
 const got=disks(ref);
 assert.deepEqual(got,expected.map(row=>[...row.slice(0,3),row[3+slot]]))
}
assert.throws(()=>sectionWords('!',1),/double precision/);
"""
  _node(program)
####


def test_browser_mesh_uses_only_the_transverse_direction_for_its_radial_frame():
  page = (ROOT/'src/exhaust_plume/products/coverage_full.html').read_text(encoding='utf-8')
  start = page.index('function mesh(cut)')
  function = page[start:page.index("for(const id of ['surface','cutaway'])", start)]
  program = function+r"""
const assert=require('node:assert/strict');
const config={march:{}},current={config,ranges:{}},selectedRegion=()=>null;
const $=()=>({value:'x'}),at=()=>({x:0}),palette=()=>({rgb:()=>[10,20,30]});
const shape=[{x:0,y:0,r:1,a:0,tx:1,ty:0,s:0},{x:4,y:0,r:2,a:0,tx:1,ty:0,s:4}];
async function run(){
 for(const wind of [[0,0,0],[50,0,0],[-50,0,0],[30,40,50]]){
  config.wind_mps=wind;
  for(const cut of [false,true]){
   const raw=await mesh(cut).arrayBuffer();
   const head=new DataView(raw),length=head.getUint32(12,true);
   const desc=JSON.parse(new TextDecoder().decode(new Uint8Array(raw,20,length)));
   assert.deepEqual(desc.meshes[0].extras.wind_mps,wind);
   const n=(desc.accessors[0].count-2)/2;
   const coords=new Float32Array(raw,28+length,6*n);
   for(let ring=0;ring<2;ring++){
    for(let k=0;k<(cut?25:48);k++){
     const index=(n*ring+k)*3,[x,y,z]=coords.slice(index,index+3);
     assert.equal(x,4*ring);
     assert(Math.abs(Math.hypot(y,z)-shape[ring].r)<1e-6)
    }
   }
  }
 }
}
run().catch(e=>{console.error(e);process.exitCode=1});
"""
  _node(program)
####

def test_tilted_frustum_estimate_matches_the_stored_wall_diagonals():
  # A change of direction and a change of radius on the same chord
  # distinguish the mirrored triangulation from a cone on the centerline.
  data = np.array([[0., 0., -.23, 0., .10, .19, .28, .36, .41],
                   [2., .35, .39, 0., .18, .26, .37, .56, .94],
                   [3., .85, .51, 0., .11, .16, .25, .43, .71]])
  encoded = wind.sections._encode(data, precise=True)
  volumes = wind.polygon_volumes(data).sum(axis=0)
  inputs = json.dumps(dict(sections=encoded, volumes=volumes.tolist()))
  _node('const sample = '+inputs+';'+r"""
const fs=require('node:fs'),assert=require('node:assert/strict');
const code=['coverage_sections','coverage_solids'].map(k=>fs.readFileSync('scripts/'+k+'.js','utf8')).join('\n');
const measure=Function(code+'\nreturn measuredSolid;')();
const check=require('./scripts/check_plume_meshes.cjs').closed;
for(const half of [false,true]){
 const rim=i=>Object.assign([i,0,2],{source:sample.sections});
 for(let i=1;i<6;i++){
  for(const inside of [null,...(i>1?[rim(i-1)]:[])]){
   const solid=measure(rim(i),inside,half);
   check(solid,half);
   const expected=sample.volumes[i]-(inside?sample.volumes[i-1]:0);
   assert(Math.abs(solid.volume*(half?2:1)/expected-1)<2e-6)
  }
 }
 const bad=Object.assign([1,0,1],{source:sample.sections});
 assert.throws(()=>measure(rim(2),bad,half),/inner wall/);
}
""")
####


def test_axial_inspector_keeps_cut_faces_and_empty_shells_out_of_the_cell_count(axial):
  program = r"""
const fs=require('node:fs'),assert=require('node:assert/strict');
const api=require('./scripts/check_counterflow_meshes.cjs');
const page=fs.readFileSync('docs/coverage/counterflow.html','utf8');
const {data,report}=api.inspectPage(page);
async function run(){
 for(const [name,v] of [['round-25-0/pa-101325',100],['round-9-0/under',100],['round-9-0/alt-20',50]]){
  const g=data.cases[name],q=[-v,0,v].map(n=>g.crossed[data.axial.indexOf(n)]);
  await api.inspectField(data,g,q,0,report);
  const c=q[0].case;
  for(const k of c.pressure==='train'?['pressure-cells','exhaust-bands']:['exhaust-bands']){
   const [full,half]=api.make(data,g.input,q,0,2,k,'volume_mean_mach');
   for(const file of [full,half]){
    const {gltf}=require('./scripts/check_mixed_meshes.cjs').unpack(await file.arrayBuffer());
    const info=gltf.scenes[0].extras;
    assert.equal(info.plume_end_m,null);
    assert.equal(info.forward_only,true);
    assert.equal(info.color_velocities_mps.length,3);
    if(k==='pressure-cells'){
     assert.equal(gltf.meshes.at(-1).extras.region_key,'remainder');
     assert.equal(gltf.meshes.length,info.completed_cells+1);
     assert.equal(info.shock_end_m,null)
    }else{
     assert.deepEqual(gltf.meshes.map(m=>m.extras.at_least),[.5,.1]);
     assert.equal(info.minimum_exhaust_fraction,.1)
    }
   }
  }
 }
 assert.equal(report.partial,2);
 assert(report.annular_ends>0&&report.max_partition_gap<1e-8);
}
run().catch(e=>{console.error(e);process.exitCode=1});
"""
  _node(program)
####
