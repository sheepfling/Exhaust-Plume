// Full and cutaway solids share the section decoder and the caps used by
// the Wind comparison. Keep a partial core separate from every whole cell.
const windChannels=[
 ['volume_mean_temperature_K','Mean temperature'],['max_temperature_K','Maximum temperature'],
 ['volume_mean_pressure_Pa','Mean pressure'],['max_pressure_Pa','Maximum pressure'],
 ['volume_mean_mach','Mean Mach'],['max_mach','Maximum Mach'],
 ['volume_mean_speed_mps','Mean speed'],['volume_mean_density_kgpm3','Mean density'],
 ['volume_mean_exhaust_fraction','Mean exhaust fraction']
];
function windPartition(data,field,index,kind){
 const {bounds,parts,caps,sections,case:c}=field;
 const {levels,keys,names}=data;
 const records=parts.map(p=>Object.fromEntries(names.map((k,i)=>[k,p[i]])));
 const get=(key,level)=>records.find(p=>p.part===key&&(level==null||p.at_least===level));
 const end=sections[0]-1;
 const radius=slot=>disks(Object.assign([slot,end,end],{source:sections}))[0][3];
 const radii=c.axial_mps<0?[...new Set([4,3,2,1,0].map(radius))]:null;
 const span=v=>Object.assign(v.slice(),{source:sections,endRadii:v[2]===end?radii:null});
 const regions=[];
 function add(p,title,key,outer,inner=null){
  const attrs={...p,inventory_kind:p.part,region_key:key,part:title};
  regions.push({label:title,attrs,outer:span(outer),inner:inner?span(inner):null})
 }
 const minimum=kind==='exhaust-bands'?levels[index]:null;
 const whole=get('retained'),pure=get('core');
 let retained=whole,core=null;
 if(kind==='exhaust-bands'){
  if(minimum)retained=get('minimum',minimum);
  let inner=null,upper=null;
  for(const i of [1,2,3,4,0]){
   const low=levels[i];
   if(low<minimum)break;
   const outer=bounds[keys[i]],p=get('band',low);
   // A forward cut sometimes precedes the first sub-1% gas.
   if(p){
    const label=upper===null?'At least '+(low*100)+'%':(low?(low*100)+'% to below ':'Below ')+(100*upper)+'%';
    add(p,label+' exhaust','band-'+(low||'0.0'),outer,inner)
   }
   inner=outer;upper=low
  }
 }else{
  const cells=c.pressure==='train'||(c.pressure==='partial'&&caps.length);
  if(kind==='core-and-layer'){
   if(get('layer'))add(get('layer'),'Mixing layer','layer',bounds.all,bounds.core);
   core=pure??null
  }else if(kind==='pressure-cells'&&cells)retained=pure;
  else throw Error('No pressure train in this setting.');
  if(cells){
   let previous=0;
   for(const [i,[end,peak,weak,error]] of caps.entries()){
    const p=records.find(r=>r.part==='cell'&&r.cell===i+1);
    add({...p,peak_departure:peak,weak_count:weak,preview_rim_error_over_width:error},
        'Pressure cell '+(i+1),'cell-'+(i+1),[0,previous,end]);
    previous=end
   }
   const tail=get('remainder');
   if(tail)add(tail,'Partial cell','remainder',[0,previous,bounds.core[2]]);
   else if(previous!==bounds.core[2])throw Error('Unaccounted core interval.')
  }else if(pure)add(pure,'Unmixed core','core',bounds.core)
 }
 return {regions,retained,core,minimum}
}
function windReference(data,group){
 const {source:src,reference:r,input:cfg}=group,g=r.parts[0],end=r.sections[0]-1;
 const row={...src,case_id:cfg.case_id,input_sha256:r.input_sha256,axial_mps:0,crosswind_mps:0,
  pressure:r.route,status:r.status,retained_m:g.end_m,final_length_m:null,shock_end_m:null,
  pressure_trials:r.pressure_trials.length,retained_cells:r.reference_cells,cold:g.min_temperature_K<100};
 return {case:row,sections:r.sections,bounds:{all:[5,0,end],core:[0,0,end]},parts:r.parts.map(p=>data.names.map(k=>p[k])),
  caps:r.cycles.map(({outline:a,values:t})=>[a[2],t.peak_departure,t.weak_count,t.preview_rim_error_over_width])}
}
function windMeshes(data,input,fields,choice,index,kind,channel){
 const profiles=fields.map(f=>windPartition(data,f,index,kind));
 const {regions,retained,core,minimum}=profiles[choice];
 const {case:c,through}=fields[choice];
 const values=profiles.flatMap(s=>s.regions.map(p=>p.attrs[channel]));
 if(!values.every(Number.isFinite))throw Error('Missing color property.');
 const lo=Math.min(...values),hi=Math.max(...values);
 const log=channel==='volume_mean_exhaust_fraction'&&lo>0;
 const measure=log?Math.log:x=>x;
 for(const p of regions){
  const v=p.attrs[channel];
  p.rgb=shade(lo===hi?.5:(measure(v)-measure(lo))/(measure(hi)-measure(lo)))
 }
 const velocity=r=>[r.axial_mps,r.crosswind_mps,0];
 const extras={
  case_id:c.case_id,source_digest_sha256:c.input_sha256,frame_id:input.frame_id,
  units:'m',route:c.pressure,stop:c.status,wind_coupled:!!(c.axial_mps||c.crosswind_mps),
  ...(c.inlet?{experimental_inlet:c.inlet,pressure_parent_sha256:c.parent_sha256}:{}),
  sampled_preview:true,production_claim_allowed:false,forward_only:c.axial_mps<0&&!c.oblique_turn,
  ...(c.oblique_turn?{oblique_turn:true,turn_m:c.turn_m,maximum_center_x_m:c.maximum_center_x_m,
                     maximum_edge_x_m:c.maximum_edge_x_m,recirculation_resolved:false}:{}),
  nozzle:c.nozzle,area_ratio:c.area_ratio,lip_angle_deg:c.lip_angle_deg,exit_diameter_m:c.exit_diameter_m,
  gamma:input.gas.gamma,reservoir_temperature_K:input.total_temperature_K,reservoir_pressure_Pa:input.total_pressure_Pa,
  wind_mps:velocity(c),ambient_pressure_Pa:c.ambient_Pa,ambient_temperature_K:c.ambient_K,
  scale_caution:c.scale_caution,temperature_caution:c.cold,overexpanded:c.overexpanded,
  plume_end_m:c.final_length_m,retained_m:c.retained_m,forward_limit_m:c.forward_limit_m,zero_impulse_m:c.zero_impulse_m,
  reaches_retained_edge:c.pressure==='free'||c.pressure==='partial'||c.axial_mps<0&&!c.oblique_turn&&(kind==='exhaust-bands'?through[index]:kind==='core-and-layer'||c.shock_end_m===null),
  completed_cells:c.retained_cells,source_cells:c.source_cells,shock_end_m:c.shock_end_m,
  decay_earliest_m:c.decay_earliest_m,decay_latest_m:c.decay_latest_m,
  pressure_trial_count:c.pressure_trials,censored_pressure_trials:c.censored_pressure_trials,
  partition:kind,minimum_exhaust_fraction:minimum,retained,core,
  region_palette:true,color_by:channel,color_label:windChannels.find(v=>v[0]===channel)[1],
  color_scale:log?'log':'linear',color_range:[lo,hi],color_velocities_mps:fields.map(f=>velocity(f.case)),
  inventories:'SI units for the full gas regions. The mesh volume of a cutaway describes only its half.'
 };
 return [false,true].map(half=>regionGLB({...extras,cutaway:half,retained_half:half?'z>=0':null},regions,half))
}
