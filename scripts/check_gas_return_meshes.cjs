// Reconstruct state from the numerical archive with the checked-in viewer.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {inspect, verifyPick} = require('./check_return_meshes.cjs');
const docs = path.join(__dirname, '..', 'docs');
const ledger = path.join(docs, 'validation/supplements/opposed_gas_v1/mesh_checks.json');
const template = fs.readFileSync(path.join(__dirname, 'coverage_gas_return.html'), 'utf8')
  .replace('/* RETURN_MESH */', fs.readFileSync(path.join(__dirname, 'coverage_return_mesh.js'), 'utf8').trimEnd());
const [header, footer] = template.split('/* GAS_RETURN_DATA */');

function compare(a,b) {
  assert(Math.abs(a-b) < 1.e-9*Math.max(1,Math.abs(a),Math.abs(b)), a+' differs from '+b);
}

function inventory(f,r,keys,occupied) {
  const d = f.stream.diameter;
  let cells=0, volume=0, returning=0, gas=0, exhaust=0;
  const sums = Object.fromEntries(keys.map(key=>[key,0]));
  for(let i=0;i<f.nx;i++)for(let j=0;j<f.nr;j++)if(occupied(f,i,j,r.threshold)){
    const n=i*f.nr+j;
    const v=Math.PI*(f.x[i+1]-f.x[i])*(f.r[j+1]**2-f.r[j]**2)*d**3;
    volume+=v;
    if(f.axial_mps[n]<0)returning+=v;
    gas+=v*f.density_kgpm3[n];
    exhaust+=v*f.density_kgpm3[n]*f.exhaust_fraction[n];
    for(const key of keys)sums[key]+=v*f[key][n];
    cells++;
  }
  assert.equal(cells,r.cells??0);
  assert.equal(r.occupied,cells>0);
  if(!cells)return;
  compare(volume,r.volume_m3);
  compare(returning,r.return_volume_m3);
  compare(gas,r.mass_kg);
  compare(exhaust,r.exhaust_mass_kg);
  for(const key of keys)compare(sums[key]/volume,r['mean_'+key]);
}

function verify(page) {
  assert(page.startsWith(header) && page.endsWith(footer));
  // Execute only the source template. The archive contributes data alone.
  const implementation = template.split('<script>')[1].split('function start()')[0];
  const {data, field, surface, colors, occupied, physical} = Function('document', implementation+
    '\nreturn {data,field,surface,colors,occupied,physical};')({
      getElementById: () => ({textContent:page.slice(header.length, -footer.length)})
    });
  const report = {sha256:createHash('sha256').update(page).digest('hex'), production_claim_allowed:false,
    fields:0, selections:0, empty:0, open:0, closed:0, meshes:0, triangles:0, peak_relative_volume_error:0};
  const keys=Object.keys(physical), modes=['sign',...keys];
  for(const [key, entry] of Object.entries(data.fields)) {
    const item=entry.summary, source=data.inputs[item.source], scale=source.stream.diameter;
    const f=field(entry,source.stream), regions=data.regions.filter(r=>r.case_id===key);
    assert.equal(regions.length,data.fractions.length+data.warming_K.length);
    report.fields++;
    for(const region of regions) {
      report.selections++;
      f.dye=f[region.signal];
      inventory(f,region,keys,occupied);
      if(!region.occupied){ report.empty++; continue; }
      if(region.open_back || region.open_front || region.open_wall)report.open++;
      else report.closed++;
      const mode=modes[report.selections%modes.length], threshold=region.threshold;
      const pal=colors(f,threshold,mode);
      const meta={region,case:item,source,production_claim_allowed:false,threshold,mode,signal:region.signal};
      for(const half of [false,true]){
        const model=surface(f,threshold,pal,half,meta,scale);
        verifyPick(model,f,threshold,pal,scale,occupied);
        const result=inspect(model.bytes,meta,scale,half);
        assert.equal(result.triangles,model.owners.length);
        report.meshes++;
        report.triangles+=result.triangles;
        report.peak_relative_volume_error=Math.max(report.peak_relative_volume_error,result.error);
      }
    }
  }
  report.peak_relative_volume_error=Math.ceil(report.peak_relative_volume_error*1.e7)/1.e7;
  assert.deepEqual([report.fields,report.closed,report.open,report.empty,report.meshes],[113,741,446,169,2374]);
  return report;
}
if(require.main===module){
  const mode=process.argv[2];
  assert(mode==='--write'||mode==='--check','Use --write or --check');
  const report=verify(fs.readFileSync(path.join(docs,'coverage/gas_return.html'),'utf8'));
  if(mode==='--write')fs.writeFileSync(ledger,JSON.stringify(report,null,2)+'\n');
  else assert.deepEqual(report,JSON.parse(fs.readFileSync(ledger,'utf8')));
  console.log(report);
}
