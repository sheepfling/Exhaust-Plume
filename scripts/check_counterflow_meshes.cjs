// Audit the actual binary meshes and both partitions of each signed-wind field.
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {createHash}=require('node:crypto');
const {unpack,inspectPiece,gap,totals}=require('./check_mixed_meshes.cjs');
const source=['coverage_sections','coverage_solids','coverage_counterflow_parts']
  .map(k=>fs.readFileSync(path.join(__dirname,k+'.js'),'utf8').trimEnd());
// Do not execute downloaded HTML. Require the local mesh generator to
// occur unchanged in the viewer, then run that generator against its data.
const {make,reference}=Function("'use strict';\n"+source.join('\n')+'\nreturn {make:windMeshes,reference:windReference};')();
const velocity=c=>[c.axial_mps,c.crosswind_mps,0];
const {inflateSync}=require('node:zlib');
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');

function inspectPage(page){
  for(const js of source)assert(page.includes(js),'Stale geometry routine');
  const raw=page.split('id="payload">')[1].split('</script>',1)[0];
  const report={data_sha256:hash(raw),geometry_sha256:hash(source.join('\n')),
    fields:0,forward:0,open_ten:0,partial:0,complete_cells:0,shared_faces:0,files:0,
    components:0,annular_ends:0,triangles:0,meshes:0,max_inventory_error:0,
    max_mirror_gap:0,max_partition_gap:0,volumes:{}};
  return {data:JSON.parse(raw),report}
}

// A truncated pressure history can end on the last completed disk.
// Only count a partial cell when the retained core extends past it.
function hasRemainder(field){
  const {bounds,caps,case:c}=field;
  assert.equal(caps.length,c.retained_cells);
  const last=caps.at(-1)?.[0]??0,stop=bounds.core[2];
  assert(stop>=last);
  if(c.shock_end_m)assert.equal(stop,last);
  return stop>last
}

async function geometry(blob,profiles,id,kind,half,report){
  const {gltf:g,array}=unpack(await blob.arrayBuffer()),e=g.scenes[0].extras,c=profiles[id].case;
  assert.equal(e.case_id,c.case_id);
  assert.equal(e.source_digest_sha256,c.input_sha256);
  assert.equal(e.partition,kind);
  assert.equal(e.cutaway,half);
  assert.equal(e.production_claim_allowed,false);
  if(c.inlet){
    assert.equal(e.experimental_inlet,c.inlet);
    assert.equal(e.pressure_parent_sha256,c.parent_sha256);
    assert.equal(e.pressure_trial_count,c.pressure_trials);
    assert.equal(e.censored_pressure_trials,c.censored_pressure_trials);
    assert.equal(e.decay_earliest_m,c.decay_earliest_m);
    assert.equal(e.decay_latest_m,c.decay_latest_m)
  }
  assert.equal(e.forward_only,c.axial_mps<0&&!c.oblique_turn);
  if(c.oblique_turn){
    assert.equal(e.oblique_turn,true);
    assert.equal(e.recirculation_resolved,false);
    assert.equal(e.turn_m,c.turn_m);
    assert.equal(e.maximum_center_x_m,c.maximum_center_x_m);
    assert.equal(e.maximum_edge_x_m,c.maximum_edge_x_m);
    assert(c.final_length_m&&c.final_length_m===c.retained_m);
    assert.equal(e.reaches_retained_edge,false)
  }
  assert.equal(e.plume_end_m,c.final_length_m);
  assert.equal(e.retained_m,c.retained_m);
  assert.equal(e.shock_end_m,c.shock_end_m);
  assert.equal(e.completed_cells,c.retained_cells);
  assert.deepEqual(e.wind_mps,velocity(c));
  assert.deepEqual(e.color_velocities_mps,profiles.map(v=>velocity(v.case)));
  assert.equal(g.nodes.length,g.meshes.length);
  const parts=g.meshes.map(m=>m.extras);
  const bands=kind==='exhaust-bands';
  for(const key of totals){
    const sum=parts.reduce((s,x)=>s+x[key],0);
    report.max_inventory_error=Math.max(report.max_inventory_error,gap(sum,e.retained[key],2e-6))
  }
  if(c.pressure==='free'||c.pressure==='partial'){
    assert.equal(e.wind_coupled,false);
    assert.equal(e.reaches_retained_edge,true);
    assert.equal(e.plume_end_m,null);
    assert.equal(e.shock_end_m,null);
    assert.equal(parts.filter(p=>p.inventory_kind==='cell').length,c.retained_cells||0);
    assert.equal(parts.at(-1).end_m,c.retained_m);
    if(c.pressure==='free')assert.deepEqual(parts.map(p=>p.inventory_kind),['core'])
  }else if(bands){
    assert.equal(parts[0].at_least,.5);
    for(let i=1;i<parts.length;i++)assert.equal(parts[i].below,parts[i-1].at_least)
  }else if(c.pressure==='train'){
    const cells=parts.filter(p=>p.inventory_kind==='cell');
    assert.equal(cells.length,c.retained_cells);
    const partial=hasRemainder(profiles[id]);
    assert.equal(parts.filter(p=>p.inventory_kind==='remainder').length,Number(partial));
    assert.equal(parts.at(-1).inventory_kind,partial?'remainder':'cell');
    assert.equal(parts.at(-1).end_m,c.shock_end_m||c.retained_m)
  }
  if(!bands&&c.pressure!=='free')assert.equal(parts[0].inventory_kind,'layer');
  let total=0,prior;
  for(const [i,m] of g.meshes.entries()){
    const p=parts[i];
    assert.equal(g.nodes[i].mesh,i);
    assert.equal(m.primitives.length,p.closed_components);
    assert(p[e.color_by]>=e.color_range[0]&&p[e.color_by]<=e.color_range[1]);
    let volume=0;
    for(const piece of m.primitives){
      volume+=inspectPiece(piece,array,half,report);
      if(piece.extras.through_bore)report.annular_ends++;
    }
    gap(volume,p.mesh_volume_m3,1e-8);
    total+=volume;
    const delta=gap(volume*(half?2:1),p.volume_m3,.005);
    const record=report.volumes[p.inventory_kind]??={meshes:0,peak:0,case_id:''};
    record.meshes++;
    if(delta>record.peak){record.peak=delta;record.case_id=e.case_id}
    if(!bands&&['train','partial'].includes(c.pressure)&&i&&c.retained_cells){
      // A cap is the same rim and center in both neighbors, including
      // the interface with gas in an unfinished final cell.
      const face=(half?50:97)*3;
      assert.equal(m.primitives.length,1);
      const points=array(m.primitives[0].attributes.POSITION,true);
      if(prior){
        assert.deepEqual(points.subarray(0,face),prior);
        report.shared_faces++
      }
      prior=points.slice(-face)
    }
    report.meshes++
  }
  report.files++;
  return total
}

async function inspectField(data,group,vectors,index,report){
  const c=vectors[index].case;
  try{
    const volumes=[];
    for(const kind of ['exhaust-bands','core-and-layer']){
      const pair=make(data,group.input,vectors,index,0,kind,'volume_mean_temperature_K');
      const a=await geometry(pair[0],vectors,index,kind,false,report);
      const b=await geometry(pair[1],vectors,index,kind,true,report);
      report.max_mirror_gap=Math.max(report.max_mirror_gap,gap(a,b*2,1e-8));
      volumes.push(a)
    }
    report.max_partition_gap=Math.max(report.max_partition_gap,gap(volumes[0],volumes[1],1e-8));
    report.fields++;
    if(c.axial_mps<0&&!c.oblique_turn)report.forward++;
    if(c.ten_open)report.open_ten++;
    if(c.pressure==='train'&&!c.shock_end_m){
      if(hasRemainder(vectors[index]))report.partial++;
      else report.cuts_at_cell_end=(report.cuts_at_cell_end||0)+1
    }
    report.complete_cells+=c.retained_cells||0
  }catch(error){
    error.message=c.case_id+' · '+error.message;
    console.error('Failed on',c.case_id);
    throw error
  }
}

async function inspectWindow(data,group,name,report){
  const r=group.reference;
  assert.equal(Object.keys(group.series).length,0);
  assert(['partial','free'].includes(r.route));
  assert.equal(r.wind_coupled,false);
  assert.equal(r.production_claim_allowed,false);
  assert.equal(r.final_length_m,null);
  assert.equal(r.shock_end_m,null);
  assert.equal(r.input_sha256,data.summaries.find(x=>x.setting===name).control_sha256);
  const windows=(report.windows??={free:0,partial:0,meshed:0,cells:0});
  windows[r.route]++;
  if(!r.sections){
    assert.equal(r.reference_cells,0);
    return
  }
  assert.equal(r.cycles.length,r.reference_cells||0);
  const field=reference(data,group);
  const pair=make(data,group.input,[field],0,0,'core-and-layer','volume_mean_temperature_K');
  const a=await geometry(pair[0],[field],0,'core-and-layer',false,report);
  const b=await geometry(pair[1],[field],0,'core-and-layer',true,report);
  report.max_mirror_gap=Math.max(report.max_mirror_gap,gap(a,b*2,1e-8));
  windows.meshed++;
  windows.cells+=r.reference_cells||0
}

async function inspectDirections(data,group,name,report){
  assert.equal(data.production_claim_allowed,false);
  assert(group.input);
  const counts=(report.angles??={bearings:0,turns:0,train_fields:0,forward_held:{},turn_held:{},outcomes:{}});
  const add=(table,label)=>{table[label]=(table[label]||0)+1};
  assert.equal(Object.keys(group.series).length,data.vehicles.length*data.speeds.length);
  for(const v of data.vehicles)for(const w of data.speeds){
    const match=Object.keys(group.series).filter(pair=>{
      const [x,y]=pair.split('/').map(Number);
      return x===v&&y===w
    });
    assert.equal(match.length,1);
    const raw=group.series[match[0]];
    const series=JSON.parse(inflateSync(Buffer.from(raw,'base64')));
    assert.equal(series.length,180/group.step+1);
    for(const [i,r] of series.entries()){
      assert.equal(r.angle,i*group.step);
      const direction=velocity(r.forward.case);
      assert.equal(!!r.turn,direction[0]<0&&direction[1]>0);
      counts.bearings++;
      if(r.turn)counts.turns++;
      for(const field of r.turn?[r.forward,r.turn]:[r.forward]){
        const c=field.case;
        assert.equal(c.setting,name);
        assert.equal(c.production_claim_allowed,false);
        assert.equal(!!c.oblique_turn,field===r.turn);
        assert.deepEqual(velocity(c),direction);
        if(!field.parts){
          assert.deepEqual(Object.keys(field),['case']);
          assert.equal(c.final_length_m,null);
          add(c.oblique_turn?counts.turn_held:counts.forward_held,c.status);
          continue
        }
        assert.equal(c.inlet||'standard',group.model);
        if(c.pressure==='train')counts.train_fields++;
        add(counts.outcomes,c.status);
        await inspectField(data,group,[field],0,report)
      }
    }
  }
}

async function inspect(page,accept=()=>true){
  const {data,report}=inspectPage(page);
  for(const [name,raw] of Object.entries(data.cases)){
    if(!accept(name))continue;
    const group=typeof raw==='string'?JSON.parse(inflateSync(Buffer.from(raw,'base64'))):raw;
    if(group.reference){
      await inspectWindow(data,group,name,report);
      continue
    }
    if(group.series){
      await inspectDirections(data,group,name,report);
      continue
    }
    if(typeof raw==='string'){
      assert.equal(data.production_claim_allowed,false);
      assert.equal(group.turns.length,data.speeds.length);
      assert.equal(group.fields.length,data.axial.length);
      assert.equal(group.crossed.length,data.axial.length);
      assert(group.input);
      const counts=(report.inlets??={});
      counts[group.model]=(counts[group.model]||0)+1;
      for(const v of [...group.fields,...group.crossed,...group.turns]){
        assert.equal(v.case.setting,name);
        assert.equal(v.case.inlet,group.model);
        assert.equal(v.case.pressure,'train');
        assert.equal(v.case.production_claim_allowed,false)
      }
    }
    if(!group.input)continue;
    const pairs=group.pairs||group.turns?.map((turn,i)=>[group.crossed[data.axial.indexOf(-data.speeds[i])],turn]);
    if(pairs){
      for(const [before,after] of pairs){
        assert.equal(before.case.setting,name);
        assert.equal(after.case.setting,name);
        assert.equal(after.case.oblique_turn,true);
        assert.deepEqual(velocity(before.case),velocity(after.case));
        const counts=(report.outcomes??={});
        counts[after.case.status]=(counts[after.case.status]||0)+1;
        if(!after.sections){
          assert.equal(after.case.final_length_m,null);
          assert(!after.parts);
          continue
        }
        if(group.turns){
          const list=[after,...[0,after.case.opposing_mps].map(v=>group.crossed[data.axial.indexOf(v)])];
          await inspectField(data,group,list,0,report)
        }else await inspectField(data,group,[after],0,report)
      }
      if(group.pairs)continue
    }
    for(const list of [group.fields,group.crossed]){
      for(const speed of data.speeds){
        const fields=[-speed,0,speed].map(v=>list[data.axial.indexOf(v)]);
        for(const i of [0,1,2]){
          if(i!==1||speed===data.speeds[0])await inspectField(data,group,fields,i,report)
        }
      }
    }
  }
  return report
}
module.exports={inspect,inspectField,inspectPage,make};
if(require.main===module&&process.argv[2]==='--sweep'){
  assert.equal(process.argv.length,4);
  const page=fs.readFileSync(process.argv[3],'utf8');
  const {data}=inspectPage(page);
  assert(data.summaries&&data.summaries.length===data.order.length);
  inspect(page).then(r=>{
    const sum=k=>data.summaries.reduce((n,s)=>n+s[k],0);
    assert.equal(r.files,4*r.fields+2*(r.windows?.meshed||0));
    assert.equal(r.angles?.bearings||0,sum('sampled'));
    assert.equal(r.angles?.turns||0,sum('attempts'));
    const refused=Object.values(r.angles?.forward_held||{}).reduce((n,m)=>n+m,0);
    assert.equal(r.fields,sum('sampled')-refused+sum('allowed'));
    assert.equal(sum('sampled'),sum('complete')+sum('retained')+sum('held'));
    assert.equal((r.windows?.free||0)+(r.windows?.partial||0),data.summaries.filter(s=>s.window_stop).length);
    process.stdout.write(JSON.stringify(r,null,2)+'\n')
  }).catch(error=>{console.error(error);process.exitCode=1})
}else if(require.main===module){
  const root=path.join(__dirname,'..','docs','coverage');
  const turn=process.argv.includes('--turn');
  const inlets=process.argv.includes('--inlets');
  const angles=process.argv.includes('--angles');
  assert([turn,inlets,angles].filter(Boolean).length<=1);
  const args=process.argv.slice(2).filter(v=>!['--turn','--inlets','--angles'].includes(v));
  assert(args.length<=1&&(!args.length||['--check','--write'].includes(args[0])));
  const name=angles?'wind_angles':inlets?'signed_inlets':turn?'turnback':'counterflow';
  const page=fs.readFileSync(path.join(root,name+'.html'),'utf8');
  const result=path.join(root,(angles?'wind_angle':inlets?'signed_inlet':name)+'_meshes_v1.json');
  inspect(page).then(r=>{
    assert.equal(r.files,4*r.fields);
    const total=counts=>Object.values(counts).reduce((a,b)=>a+b,0);
    if(angles){
      const a=r.angles;
      assert.equal(a.bearings,3816);
      assert.equal(a.bearings+a.turns,r.fields+total(a.forward_held)+total(a.turn_held));
      assert.equal(total(a.outcomes),r.fields);
      assert(a.turns>0&&a.train_fields>0&&a.forward_held['section-overlap']>0);
      assert.equal(r.shared_faces,2*(r.complete_cells+r.partial-a.train_fields))
    }else if(inlets){
      const n=total(r.inlets);
      assert(n>0);
      assert.equal(total(r.outcomes),n*4);
      assert.equal(r.fields,n*18+r.outcomes['mixed-to-thresholds']);
      assert.equal(r.forward,n*8);
      assert.equal(r.shared_faces,2*(r.complete_cells+r.partial-r.fields))
    }else if(turn){
      assert.equal(Object.values(r.outcomes).reduce((a,b)=>a+b,0),369*4);
      assert.equal(r.fields,r.outcomes['mixed-to-thresholds']);
      assert(r.fields>0&&r.outcomes['section-overlap']>0&&r.outcomes['turn-before-transfer']>0);
      assert.equal(r.forward,0);
      assert.equal(r.partial,0);
      assert.equal(r.open_ten,0);
      assert.equal(r.shared_faces,2*(r.complete_cells-49*2))
    }else{
      assert.equal(r.fields,369*18);
      assert.equal(r.forward,369*8);
      assert.equal(r.partial,86);
      assert.equal(r.complete_cells,14377);
      assert.equal(r.shared_faces,2*(r.complete_cells+r.partial-49*18))
    }
    const text=JSON.stringify(r,null,2)+'\n';
    if(args.includes('--check'))assert.equal(fs.readFileSync(result,'utf8'),text);
    else if(args.includes('--write'))fs.writeFileSync(result,text);
    else process.stdout.write(text)
  }).catch(error=>{console.error(error);process.exitCode=1})
}
