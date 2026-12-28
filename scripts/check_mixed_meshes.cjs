// Check the full and cutaway GLBs for pressure studies and four-way air comparisons.
// Decode exactly the binary arrays that leave the browser.
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {createHash}=require('node:crypto');
const {closed}=require('./check_plume_meshes.cjs');

const root=path.join(__dirname,'..','docs','coverage');
const source=name=>fs.readFileSync(path.join(__dirname,name),'utf8');
const generator=['coverage_sections.js','coverage_solids.js','coverage_paired_parts.js'].map(name=>source(name).trimEnd());
// Execute only repository code. Compare the packed viewer bytes before reading any data.
const make=Function("'use strict';\n"+generator.join('\n')+'\nreturn pairedMeshes;')();
const totals=['volume_m3','gas_mass_kg','exhaust_mass_kg','total_enthalpy_J','internal_plus_kinetic_energy_J'];

function gap(a,b,limit) {
  const d=Math.abs(a/b-1);
  assert(d<=limit,'Relative discrepancy '+d+' for '+a+' versus '+b);
  return d;
}

function unpack(buffer) {
  const bytes=Buffer.from(buffer);
  assert.equal(bytes.readUInt32LE(0),0x46546c67);
  assert.equal(bytes.readUInt32LE(4),2);
  assert.equal(bytes.readUInt32LE(8),bytes.length);
  const stop=20+bytes.readUInt32LE(12);
  assert.equal(bytes.readUInt32LE(16),0x4e4f534a);
  const gltf=JSON.parse(bytes.toString('utf8',20,stop));
  assert.equal(bytes.readUInt32LE(stop+4),0x004e4942);
  assert.equal(bytes.readUInt32LE(stop),bytes.length-stop-8);
  assert.equal(gltf.buffers[0].byteLength,bytes.length-stop-8);
  function array(index,positions) {
    const a=gltf.accessors[index],view=gltf.bufferViews[a.bufferView];
    const type=positions?Float32Array:Uint32Array;
    assert.equal(a.componentType,positions?5126:5125);
    assert.equal(view.byteLength,a.count*4*(positions?3:1));
    return new type(bytes.buffer,bytes.byteOffset+stop+8+view.byteOffset,view.byteLength/4);
  }
  return {gltf,array};
}

// Use a different volume integral from the tetrahedra in the mesh writer.
function inspectPiece(part,array,half,report) {
  const p=array(part.attributes.POSITION,true),indices=array(part.indices,false);
  let six=0;
  for(let i=0;i<indices.length;i+=3) {
    const a=3*indices[i],b=3*indices[i+1],c=3*indices[i+2];
    six+=(p[a]+p[b]+p[c]-3*p[0])*((p[b+1]-p[a+1])*(p[c+2]-p[a+2])-(p[c+1]-p[a+1])*(p[b+2]-p[a+2]));
  }
  const volume=six/6;
  gap(volume,part.extras.mesh_volume_m3,1e-8);
  const span={begin:0,limit:p.length,first:0,stop:indices.length,bore:part.extras.through_bore,volume};
  closed({p,indices,components:1,spans:[span]},half);
  report.components++;
  report.triangles+=indices.length/3;
  return volume;
}

async function inspectBlob(blob,c,kind,half,report) {
  const {gltf:g,array}=unpack(await blob.arrayBuffer());
  const e=g.scenes[g.scene].extras;
  assert.equal(e.partition,kind);
  assert.equal(e.cutaway,half);
  assert.equal(e.production_claim_allowed,false);
  assert.equal(e.source_digest_sha256,c.window?.digest??c.input_digest_sha256);
  assert.equal(e.reference_guide_id,c.guide_id);
  if(c.mixed_handoff_diameters){
    assert.equal(e.pressure_model,'experimental-mixed');
    assert.equal(e.mixed_rings,32);
    assert.equal(e.sonic_inlet,c.input.march.sonic_inlet);
    assert.equal(e.pressure_trial_count,c.pressure_study==='extended'?15:10);
    assert.equal(e.pressure_study,c.pressure_study);
    assert(e.minimum_outgoing_axial_mach>1.001)
  }else{
    assert.equal(e.pressure_model,undefined);
    if(c.window)assert.equal(e.plume_end_m,null);
    else assert.deepEqual(e.color_velocities_mps,[[0,0,0],[0,50,0],[50,0,0],[50,50,0]]);
  }
  assert.equal(e.reservoir_pressure_Pa,c.input.total_pressure_Pa);
  assert.equal(e.reservoir_temperature_K,c.input.total_temperature_K);
  assert.equal(e.gamma,c.input.gas.gamma);
  assert.deepEqual(e.wind_mps,c.input.wind_mps);
  assert.equal(e.wind_coupled,c.input.wind_mps.some(w=>w!==0));
  assert.equal(e.completed_cells,c.complete_cells);
  assert.equal(e.shock_end_m,c.shock_end_m);
  const bands=kind==='exhaust-bands';
  assert.equal(g.meshes.length,bands?5:1+(c.cycles?.length||Number(!!c.core)));
  assert.equal(g.nodes.length,g.meshes.length);
  const parts=g.meshes.map(m=>m.extras);
  for(const key of totals) {
    const sum=parts.reduce((v,p)=>v+p[key],0);
    report.inventory_error=Math.max(report.inventory_error,gap(sum,e.retained[key],3e-7));
  }
  // At the full, nonzero core disks a rim is followed by its single center.
  const face=(half?50:97)*3;
  let previous,volume=0;
  for(const [i,m] of g.meshes.entries()) {
    const region=m.extras;
    assert.equal(g.nodes[i].mesh,i);
    assert(!g.nodes[i].scale);
    assert.equal(m.primitives.length,region.closed_components);
    const sum=m.primitives.reduce((s,p)=>s+inspectPiece(p,array,half,report),0);
    gap(sum,region.mesh_volume_m3,1e-8);
    const delta=gap(sum*(half?2:1),region.volume_m3,.005);
    const group=c.window?'window':bands?'band':i?(c.cycles.length?'cell':'core'):'layer';
    const record=report.volumes[group]??={meshes:0,peak:0,case_id:''};
    record.meshes++;
    if(delta>record.peak) {record.peak=delta;record.case_id=c.case_id}
    volume+=sum;
    if(bands) {
      if(i)assert.equal(parts[i-1].below,region.at_least);
    } else if(i&&c.cycles.length) {
      const [start,values,peak,weak]=c.cycles[i-1];
      assert.equal(region.cell,i);
      assert.equal(region.start_m,start);
      assert.equal(region.end_m,values[0]);
      assert.equal(region.peak_departure,peak);
      assert.equal(region.weak_count,weak);
      assert.equal(region.outlet_core_kgps,c.cell_transfers[i-1][3]);
      assert.equal(m.primitives.length,1);
      const p=array(m.primitives[0].attributes.POSITION,true);
      if(previous) {
        assert.equal(start,parts[i-1].end_m);
        assert.deepEqual(p.subarray(0,face),previous);
        report.shared_faces++;
      }
      previous=p.slice(-face);
    }
    report.meshes++;
  }
  if(!bands&&c.cycles?.length) {
    assert.equal(parts.at(-1).end_m,e.shock_end_m);
    assert.deepEqual(parts.slice(-2).map(p=>p.weak_count),[1,2]);
  }
  report.files++;
  return volume;
}

async function airStudy(C,report){
  const flows=[[0,0,0],[0,50,0],[50,0,0],[50,50,0]];
  let trains=0,cores=0;
  report.windows=0;
  for(const group of Object.values(C.coflow)){
    report.launches++;
    if(group.window){
      assert.equal(group.window.route,'free');
      assert.equal(group.window.windows.length,6);
      for(const window of group.window.windows){
        const c={...group.window,window,input:window.input};
        const pair=make(C,[{c}],0,'retained','volume_mean_temperature_K',c.case_id,1,false,0);
        const full=await inspectBlob(pair[0],c,'retained',false,report);
        const half=await inspectBlob(pair[1],c,'retained',true,report);
        report.mirror_error=Math.max(report.mirror_error,gap(half*2,full,1e-8));
        report.windows++;
      }
      continue
    }
    const profiles=group.fields.map(c=>({c}));
    assert.deepEqual(profiles.map(p=>p.c.input.wind_mps),flows);
    for(const {c} of profiles){
      report.fields++;
      report.cells+=c.cycles.length;
      if(c.cycles.length){
        assert.equal(c.cycles.length,c.complete_cells);
        assert.equal(group.trials.length,group.model==='extended'?15:10);
        if(group.model){
          assert(['mixed','sonic','extended','outer'].includes(group.model));
          assert(c.mixed_handoff_diameters>0);
          const primary=group.trials.find(row=>row[1]==='radial-32');
          assert.equal(primary[4],c.cycles.length);
          assert.equal(primary[[5,6,8,9][group.fields.indexOf(c)]],c.shock_end_m);
        }
        assert(group.trials.every(t=>t[3]==='pressure-oscillation-decayed'&&t.length===10));
        trains++
      }else if(c.core)cores++;
      try{
        let whole;
        for(const kind of ['exhaust-bands','core-and-layer']){
          const pair=make(C,profiles,0,kind,'volume_mean_temperature_K',c.case_id,1,false,0);
          const full=await inspectBlob(pair[0],c,kind,false,report);
          const half=await inspectBlob(pair[1],c,kind,true,report);
          report.mirror_error=Math.max(report.mirror_error,gap(2*half,full,1e-8));
          if(whole)report.partition_error=Math.max(report.partition_error,gap(whole,full,1e-8));
          whole=full
        }
      }catch(error){throw Error(c.case_id+' '+error.message,{cause:error})}
    }
  }
  assert.equal(report.shared_faces,2*(report.cells-trains));
  assert.equal(report.meshes,12*report.fields+2*(report.cells+cores+report.windows));
  assert.equal(report.files,4*report.fields+2*report.windows)
}

async function inspect(page,supply=null,repeat=false,inlets=false,windInlets=false,entrance=false) {
  for(const block of generator)assert(page.includes(block),'Out-of-date paired geometry code');
  const marker=supply?'data-supply="'+supply+'">':windInlets?'id="inlet-winds">':'id="paired-data">';
  const pos=page.indexOf(marker);
  assert.notEqual(pos,-1,marker);
  const first=pos+marker.length;
  const content=page.slice(first,page.indexOf('</script>',first));
  const raw=supply?require('node:zlib').inflateSync(Buffer.from(content,'base64')).toString('utf8'):content;
  const C=JSON.parse(raw);
  if(supply)assert.equal(C.gamma+'-'+C.temperature,supply);
  if(inlets){
    assert(C.inlets&&C.mixed&&!repeat&&!supply);
    for(const [key,t]of Object.entries(C.inlets)){
      assert(['extended','outer','sonic'].includes(t.model));
      const previous=C.mixed[key];
      if(t.model==='extended'){
        assert(previous&&!Object.keys(previous.fields).length);
      }else assert(!previous);
      const count=t.model==='extended'?15:10;
      assert.equal(t.trials.length+t.unattempted.length,count);
      const f=t.fields[0];
      if(f){
        assert(!t.unattempted.length);
        assert.equal(f.mixed_handoff_diameters,t.scale);
        for(const c of Object.values(t.fields)){
          assert.equal(c.pressure_study,t.model);
          assert.equal(c.pressure_trial_count,count);
        }
        assert.equal(f.guide_id,C.pairs[key][0].guide_id);
      }
    }
    C.mixed=C.inlets;
  }
  if(entrance){
    assert(C.entrances&&Object.keys(C.entrances).length===7);
    for(const [name,study]of Object.entries(C.entrances)){
      assert(!C.repeats[name]&&C.mixed[name].status!=='conditional');
      assert.equal(study.source.march.max_iterations,60000);
      const later=study.transfer?.used;
      assert.equal(study.source.march.mixed_handoff_diameters,later?4.5:3);
      if(study.transfer){
        const trial=study.transfer;
        assert.equal(trial.attempts.length,13);
        assert.equal(trial.checks.length,4);
        assert.equal(trial.qualified,trial.checks.every(c=>c.repeatable)&&trial.attempts.every(
          t=>t.stop==='pressure-oscillation-decayed'&&t.caution===false));
        assert.equal(trial.used,trial.qualified&&!study.contact?.used);
        assert(trial.attempts.every(t=>t.handoff_D===(t.trial==='late'?6:4.5)));
      }
      assert.equal(study.trials.length,10);
      assert(study.trials.every(t=>t.handoff_D===(later?4.5:3)+(t.trial==='late'?1.5:0)));
    }
    C.mixed=C.entrances;
  }
  if(repeat){
    assert(C.repeats&&C.continuationScores&&Object.keys(C.repeats).length>=10);
    for(const [name,study]of Object.entries(C.repeats)){
      assert.equal(study.original_status,C.mixed[name].status);
      assert.equal(study.source.march.max_iterations,60000);
    }
    C.mixed=C.repeats;
  }
  const report={data_sha256:createHash('sha256').update(raw).digest('hex'),launches:0,withheld:0,fields:0,
    files:0,meshes:0,components:0,triangles:0,cells:0,shared_faces:0,inventory_error:0,partition_error:0,
    mirror_error:0,volumes:{}};
  if(C.coflow)await airStudy(C,report);
  else {
    for(const study of Object.values(C.mixed)) {
      report.launches++;
      const profiles=Object.values(study.fields).map(c=>({c}));
      const count=study.conditions?Object.keys(study.conditions).length:2;
      report.withheld+=count-profiles.length;
      if(study.conditions)for(const [speed,d] of Object.entries(study.conditions)){
        assert.equal(!!study.fields[speed],d.status==='conditional');
        if(d.status==='conditional')assert.equal(study.fields[speed].input.march.sonic_inlet,true)
      }
      if(!profiles.length) {assert.notEqual(study.status,'conditional');continue}
      assert.equal(study.status,'conditional');
      assert.equal(study.trials.length,inlets&&study.model==='extended'?15:10);
      assert(study.trials.every(t=>t.stop==='pressure-oscillation-decayed'&&!t.caution));
      for(const {c} of profiles) {
        report.fields++;
        report.cells+=c.complete_cells;
        let whole;
        try {
          for(const kind of ['exhaust-bands','core-and-layer']) {
            const config=study.source?{...C,gamma:study.source.gas.gamma,temperature:study.source.total_temperature_K}:C;
            const pair=make(config,profiles,0,kind,'volume_mean_temperature_K',c.crosswind_mps,1,false,0);
            const full=await inspectBlob(pair[0],c,kind,false,report);
            const half=await inspectBlob(pair[1],c,kind,true,report);
            report.mirror_error=Math.max(report.mirror_error,gap(2*half,full,1e-8));
            if(whole)report.partition_error=Math.max(report.partition_error,gap(whole,full,1e-8));
            whole=full;
          }
        } catch(error) {throw Error(c.case_id+' '+error.message,{cause:error})}
      }
    }
    assert((report.fields>0||entrance) && report.shared_faces===2*(report.cells-report.fields));
    assert.equal(report.meshes,12*report.fields+2*report.cells);
  }
  for(const key of ['inventory_error','mirror_error','partition_error'])
    report[key]=Math.max(1e-11,Math.ceil(report[key]*1e11)/1e11);
  for(const record of Object.values(report.volumes))record.peak=Number(record.peak.toPrecision(6));
  return report;
}

async function extraChecks(page,thermal=false){
  const result={};
  const gases=thermal?[1.2,1.4,1.67].flatMap(g=>[g+'-500',g+'-1500']):['1.2-800','1.67-800'];
  for(const gas of gases){
    const item=await inspect(page,gas);
    assert.equal(item.launches,gas.startsWith('1.4-')?125:136);
    assert.equal(item.fields+item.withheld,2*item.launches);
    result[gas]=item;
  }
  return result;
}
module.exports={inspect,extraChecks,unpack,inspectPiece,gap,totals};
if(require.main===module) {
  const sonic=process.argv.includes('--sonic');
  const air=process.argv.includes('--coflow');
  const supplies=process.argv.includes('--supplies');
  const repeat=process.argv.includes('--continuation');
  const thermal=process.argv.includes('--temperatures');
  const inlets=process.argv.includes('--inlets');
  const windInlets=process.argv.includes('--wind-inlets');
  const entrance=process.argv.includes('--entrance');
  assert([sonic,air,supplies,repeat,thermal,inlets,windInlets,entrance].filter(Boolean).length<=1);
  const args=process.argv.slice(2).filter(v=>!['--sonic','--coflow','--supplies','--temperatures','--continuation','--inlets','--wind-inlets','--entrance'].includes(v));
  const ledger=path.join(root,(entrance?'sonic_entrance':windInlets?'inlet_winds':inlets?'inlet':air?'coflow':sonic?'sonic_face':repeat?'sonic_continuation':supplies?'mixed_supplies':thermal?'mixed_temperatures':'mixed')+'_meshes_v1.json');
  assert(args.length<=1 && (!args.length||['--check','--write'].includes(args[0])));
  const page=fs.readFileSync(path.join(root,air||windInlets?'coflow.html':sonic||repeat||entrance?'sonic_face.html':'pairs.html'),'utf8');
  (supplies||thermal?extraChecks(page,thermal):inspect(page,null,repeat,inlets,windInlets,entrance)).then(result=>{
    if(entrance){
      assert.equal(result.launches,7);
      assert.equal(result.fields+result.withheld,28);
    }else if(repeat){
      assert(result.launches>=10&&result.launches<=40);
      assert(result.fields+result.withheld>=20&&result.fields+result.withheld<=112);
    }else if(inlets){
      assert.equal(result.launches,224);
      assert.equal(result.fields+result.withheld,448);
    }else if(windInlets){
      assert(result.launches>0&&result.fields===4*result.launches&&result.windows===0);
      assert(result.shared_faces===2*(result.cells-result.fields));
    }else if(!supplies&&!thermal){
      assert.equal(result.launches,air?441:sonic?40:125);
      if(air)assert.equal(result.windows,432);
      assert.equal(result.fields+result.withheld,air?1476:sonic?112:250);
    }
    if(args[0]==='--check')assert.deepEqual(result,JSON.parse(fs.readFileSync(ledger,'utf8')));
    const text=JSON.stringify(result,null,2)+'\n';
    if(args[0]==='--write')fs.writeFileSync(ledger,text);
    else process.stdout.write(text);
  }).catch(error=>{console.error(error);process.exitCode=1});
}
