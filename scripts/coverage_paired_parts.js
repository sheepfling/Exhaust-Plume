const paints3d=[
 ['volume_mean_temperature_K','Mean temperature'],['max_temperature_K','Peak temperature'],
 ['volume_mean_pressure_Pa','Mean pressure'],['max_pressure_Pa','Peak pressure'],
 ['volume_mean_mach','Mean Mach'],['max_mach','Peak Mach'],['volume_mean_speed_mps','Mean speed'],
 ['volume_mean_density_kgpm3','Mean density'],['volume_mean_exhaust_fraction','Mean exhaust'],
 ['peak_departure','Peak pressure departure']
];
function pairedParts(c,columns,levels,index,kind){
 const mark=c.window;
 const disk=span=>Object.assign(span.slice(),{source:mark?mark.sections:c.sections});
 const record=(part,key,start,v)=>({part,region_key:key,start_m:start,...Object.fromEntries(columns.map((k,i)=>[k,v[i]]))});
 const parts=[];
 function add(attrs,outer,inner=null){
  if(!attrs.cell&&c.rim_error_over_width!=null)attrs.preview_rim_error_over_width=c.rim_error_over_width;
  parts.push({label:attrs.part,attrs,outer:disk(outer),inner:inner?disk(inner):null})
 }
 let retained,core=null;
 if(mark){
  retained=record('Retained expansion window','all',0,mark.fields);
  add({...retained,...mark.tip,actual_density_ratio:mark.density,requested_density_ratio:mark.target},[5,0,mark.sections[0]-1])
 }else if(kind==='core-and-layer'||kind==='pressure-cells'){
  retained=record('Whole plume','all',0,c.fields[0]);
  const [start,layer]=c.parts.layer;
  if(kind==='core-and-layer')add(record('Mixing layer','band-layer',start,layer),c.spans[0],c.core_span);
  if(c.core)core=record('Unmixed core','core',0,c.core);
  if(c.cycles.length){
   if(kind==='pressure-cells'){
    retained=core;core=null
   }
   c.cycles.forEach(([s,v,peak,count],j)=>{
    const attrs=record('Pressure cell '+(j+1),'cell-'+(j+1),s,v);
    if(c.cell_transfers){
     const [p,n,added,carried,pressure,excess,error]=c.cell_transfers[j];
     if(p!==peak||n!==count)throw Error('Inconsistent boundary data.');
     Object.assign(attrs,{added_air_kgps:added,outlet_core_kgps:carried,reference_outlet_total_pressure_Pa:pressure,
      local_total_pressure_excess_bound:excess,preview_rim_error_over_width:error})
    }
    add({...attrs,cell:j+1,peak_departure:peak,weak_count:count},[0,j?c.caps[j-1]:0,c.caps[j]])
   })
  }else if(core)add({...core},c.core_span)
 }else{
  const minimum=levels[index];
  retained=record(index?'At least '+(100*minimum)+'% exhaust':'Whole plume',index?String(minimum):'all',0,c.fields[index]);
  // Radii for thresholds are nested, while the inventories for adjacent
  // bands are disjoint. Keep the physical cutoffs in increasing order.
  const order=levels.map((_,i)=>i).sort((a,b)=>levels[a]-levels[b]);
  order.forEach((i,j)=>{
   if(levels[i]<minimum)return;
   const next=order[j+1],key=i?String(levels[i]):'0.0',lo=100*levels[i];
   const title=next===undefined?'At least '+lo+'% exhaust':(i?lo+'% to below ':'Below ')+100*levels[next]+'% exhaust';
   const [s,v]=c.parts[key],attrs=record(title,'band-'+key,s,v);
   add({...attrs,at_least:levels[i],below:levels[next]??null},c.spans[i],c.spans[next])
  })
 }
 return {c,parts,retained,core}
}
function regionColors(data,profiles,index,kind,key){
 const sets=profiles.map(p=>p.c).filter(c=>kind==='pressure-cells'?c.cycles?.length:c.fields||c.window)
  .map(c=>pairedParts(c,data.columns,data.levels,index,kind));
 // Compare on one physical color scale, even when a single band is selected.
 const values=sets.flatMap(s=>s.parts.map(p=>p.attrs[key]));
 const lo=Math.min(...values),hi=Math.max(...values),log=lo>0&&(key==='volume_mean_exhaust_fraction'||key==='peak_departure');
 const measure=log?Math.log:v=>v;
 if(!Number.isFinite(lo)||!Number.isFinite(hi))throw Error('Missing gas property.');
 for(const {parts} of sets)for(const p of parts){
  p.rgb=shade(hi===lo ? .5 : (measure(p.attrs[key])-measure(lo))/(measure(hi)-measure(lo)))
 }
 return {sets,lo,hi,log}
}
function pairedMeshes(data,profiles,index,kind,key,wind,scale,custom,cell){
 const {sets,lo,hi,log}=regionColors(data,profiles,index,kind,key);
 const target=sets.filter(s=>s.c.case_id===wind||s.c.crosswind_mps===wind);
 if(target.length!==1)throw Error('Select one wind vector.');
 const [{c,parts,retained,core}]=target;
 const velocity=p=>[p.coflow_mps??0,p.crosswind_mps,0];
 const w=c.window,minimum=kind==='exhaust-bands'?data.levels[index]:null;
 const suffix=w?'-rho'+w.target:minimum?'-min'+minimum:'';
 const base=w&&w.target!==.0001?c.case_id+'-rho'+w.target:c.case_id;
 const id=base+(w?'':suffix)+(custom?'-D'+c.exit_diameter_m:'');
 if(!(scale>0&&Number.isFinite(Math.fround(scale))&&Math.fround(scale)>0&&
    retained.end_m<1e30&&retained.maximum_diameter_m>1e-30))throw Error('This size is outside the 3D coordinate range.');
 const extras={
  case_id:id,frame_id:c.frame_id,reference_guide_id:c.guide_id,reference_case_id:base,
  nozzle:c.nozzle,area_ratio:c.area_ratio,lip_angle_deg:c.lip_angle_deg,
  reference_input_digest_sha256:w?w.digest:c.input_digest_sha256,
  reference_exit_diameter_m:c.reference_diameter_m,diameter_ratio:scale,
  estimate_method:custom?'diameter-similarity':'solver',
  units:'m',route:c.route,stop:w?w.status:c.extent_status,wind_coupled:!w&&velocity(c).some(v=>v!==0),sampled_preview:true,production_claim_allowed:false,
  color_by:key,region_palette:true,partition:kind,minimum_exhaust_fraction:minimum,
  color_range:[lo,hi],color_scale:log?'log':'linear',color_label:paints3d.find(row=>row[0]===key)[1],
  color_winds_mps:sets.map(s=>s.c.crosswind_mps),ambient_pressure_Pa:c.ambient_Pa,ambient_temperature_K:c.ambient_K,
  wind_mps:velocity(c),gamma:data.gamma,reservoir_temperature_K:data.temperature,reservoir_pressure_Pa:c.input?.total_pressure_Pa??2026500,
  exit_diameter_m:c.exit_diameter_m,exit_mass_flow_kgps:c.exit_mass_flow_kgps,
  plume_end_m:w?null:c.fields[0][0],shock_end_m:c.shock_end_m,completed_cells:c.complete_cells,train_status:c.train_status,
  cell_error_bound:c.cell_error_bound??null,temperature_caution:w?w.cold:c.low_temperature_caution,
  scale_caution:c.uniform_atmosphere_caution,retained,core,
  inventories:'SI units for each full region. Cutaway mesh volumes describe only the exported half.'
 };
 if(c.coflow_mps!=null)extras.color_velocities_mps=sets.map(s=>velocity(s.c));
 if(c.mixed_handoff_diameters)Object.assign(extras,{pressure_model:'experimental-mixed',mixed_rings:c.mixed_rings,
  mixed_handoff_diameters:c.mixed_handoff_diameters,experimental_pressure:true,minimum_axial_mach:c.minimum_axial_mach,
  minimum_outgoing_axial_mach:c.minimum_outgoing_axial_mach,pressure_trial_count:c.pressure_trial_count??10});
 if(c.pressure_study)extras.pressure_study=c.pressure_study;
 if(c.input?.march.sonic_inlet)extras.sonic_inlet=true;
 if(!custom)extras.source_digest_sha256=extras.reference_input_digest_sha256;
 if(w)Object.assign(extras,{actual_density_ratio:w.density,requested_density_ratio:w.target});
 if(c.cycles?.length){
  Object.assign(extras,{decay_minimum_cells:c.decay_minimum_cells,decay_maximum_cells:c.decay_maximum_cells,
   decay_earliest_m:c.decay_earliest_m,decay_latest_m:c.decay_latest_m});
  if(kind==='pressure-cells'&&cell>0&&cell<=c.cycles.length)extras.initial_region='cell-'+cell
 }
 return [false,true].map(half=>regionGLB({...extras,cutaway:half,retained_half:half?'z>=0':null},parts,half,scale))
}
