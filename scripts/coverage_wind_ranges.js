// Compare the same set of nozzle and air inputs in all four winds.
// Keep one pressure source per setting, including for paired differences.
const windRangeMetrics=[
 ['end_m','Path','m'],['maximum_diameter_m','Maximum width','m'],
 ['end_x_m','Forward reach','m'],['end_drift_m','Sideways drift','m'],...spanMeasures,
 ['volume_m3','Volume','m³'],['exhaust_mass_kg','Exhaust mass','kg'],['gas_mass_kg','Total mass','kg'],
 ['shock_end_m','Pressure end','m'],['complete_cells','Pressure cycles','cycles'],
 ...[['temperature_K','Temperature','K'],['pressure_Pa','Pressure','Pa'],['mach','Mach',''],
     ['speed_mps','Speed','m/s'],['density_kgpm3','Density','kg/m³'],['exhaust_fraction','Exhaust fraction','']]
 .flatMap(([field,label,unit])=>[['volume_mean_','volume mean'],['max_','maximum'],['min_','minimum']]
 .map(([prefix,stat])=>[prefix+field,label+' · '+stat,unit]))
];

function windRange(series,alternatives,columns,options){
 const {nozzle,air,model,metric,cut,omit,relation}=options;
 const pressureOnly=metric==='complete_cells'||metric==='shock_end_m';
 const measure=pressureOnly?null:spanReader(columns,metric);
 const selected=[],records=[];
 const totals={matched:0,open:0,unavailable:0,flagged:0,omitted:0,bulk:0,noTrain:0,zeroBase:0,
  used:0,trains:0,unresolved:0,absent:0,experimental:0,retainedFlags:0};
 for(const [id,base]of Object.entries(series)){
  const [d,a]=id.split('/');
  if(nozzle!=='all'&&d!==nozzle)continue;
  if(!(air==='all'||air===a||air==='altitudes'&&a.startsWith('alt-')||
      air==='pressures'&&a.startsWith('pa-')||air==='ratios'&&['over','matched','under'].includes(a)))continue;
  totals.matched++;
  if(base.window){
   totals.open++;
   records.push({id,status:'open-window'});
   continue
  }
  const other=alternatives[id];
  const available=other?.fields?.length===4;
  if(model==='mixed'&&!available){
   totals.unavailable++;
   records.push({id,status:'no-four-wind-alternative'});
   continue
  }
  const use=available&&(model==='mixed'||model==='combined'&&base.fields.some(c=>c.route==='bulk'));
  const chosen=use?other:base,points=chosen.fields,route=points[0].route;
  if(points.length!==4||points.some(c=>c.route!==route))throw Error('Unpaired wind field for '+id);
  const warnings=[];
  if(points.some(c=>c.low_temperature_caution))warnings.push('below-100-K');
  if(points.some(c=>c.uniform_atmosphere_caution))warnings.push('uniform-atmosphere');
  if(points.some(c=>c.discharge==='supersonic'&&c.exit_pressure_Pa<c.ambient_Pa*.9999))
   warnings.push('overexpanded');
  if(warnings.length)totals.flagged++;
  const record={id,model:chosen.model||'standard',points,warnings,status:'included'};
  records.push(record);
  if(omit&&warnings.length){totals.omitted++;record.status='excluded-caution';continue}
  if(pressureOnly&&route!=='train'){
   if(route==='bulk'){totals.bulk++;record.status='unresolved-train'}
   else{totals.noTrain++;record.status='no-external-train'}
   continue
  }
  const raw=points.map(c=>pressureOnly?c[metric]:measure(c.fields[cut]));
  if(!raw.every(Number.isFinite))throw Error('Missing value for '+id+' '+metric);
  if(relation==='percent'&&raw[0]===0){
   totals.zeroBase++;record.status='zero-denominator';continue
  }
  record.values=raw.map(x=>relation==='difference'?x-raw[0]:relation==='percent'?100*(x/raw[0]-1):x);
  if(!record.values.every(Number.isFinite))throw Error('Invalid wind comparison '+id);
  selected.push(record);
  totals.used++;
  if(warnings.length)totals.retainedFlags++;
  if(use)totals.experimental++;
  if(route==='train')totals.trains++;
  else if(route==='bulk')totals.unresolved++;
  else totals.absent++
 }
 const rows=[];
 if(selected.length){
  for(let i=0;i<4;i++){
   const ranked=selected.slice().sort((a,b)=>a.values[i]-b.values[i]);
   const n=ranked.length;
   const mid=(ranked[(n-1)>>1].values[i]+ranked[n>>1].values[i])/2;
   rows.push({i,low:ranked[0],high:ranked[n-1],median:mid})
  }
 }
 return {records,totals,rows,pressureOnly}
}

function windRangeRows(measurements,columns,levels,options){
 const {model,air,nozzle,metric,relation,cut,omit}=options;
 const rows=[];
 for(const row of measurements.records){
  const meta={setting:row.id,status:row.status,pressure_selection:model,pressure_model:row.model,
    air_selection:air,nozzle_selection:nozzle,omit_flagged:omit,warnings:row.warnings?.join(' '),
    measure:metric,comparison:relation,production_claim_allowed:false};
  if(!row.points){
   rows.push(meta);
   continue
  }
  for(const [i,c]of row.points.entries()){
   const vector=c.fields[cut];
   rows.push({...meta,comparison_value:row.values?.[i],case_id:c.case_id,
    source_digest_sha256:c.input_digest_sha256,route:c.route,ambient_Pa:c.ambient_Pa,ambient_K:c.ambient_K,
    nozzle:c.nozzle,area_ratio:c.area_ratio,lip_angle_deg:c.lip_angle_deg,exit_diameter_m:c.exit_diameter_m,
    reservoir_Pa:c.input.total_pressure_Pa,reservoir_K:c.input.total_temperature_K,gamma:c.input.gas.gamma,
    coflow_mps:c.coflow_mps,crosswind_mps:c.crosswind_mps,
    pressure_cells:c.complete_cells,shock_end_m:c.shock_end_m,decay_earliest_m:c.decay_earliest_m,
    decay_latest_m:c.decay_latest_m,minimum_cells:c.decay_minimum_cells,maximum_cells:c.decay_maximum_cells,
    low_temperature_caution:c.low_temperature_caution,uniform_atmosphere_caution:c.uniform_atmosphere_caution,
    minimum_exhaust_fraction:levels[cut],...regionMeasures(columns,vector)})
  }
 }
 return rows
}

function windRangeControls(){
 const panel=$('windRanges'),nozzle=$('rangeDesign'),air=$('rangeAir'),model=$('rangeModel');
 const metric=$('rangeMetric'),cut=$('rangeCut'),relation=$('rangeRelation'),omit=$('rangeOmit');
 const inputs=[nozzle,air,model,metric,cut,relation];
 const defaultOptions=['all','all','standard','end_m','2','absolute'];
 const params=['design','air','model','range','cut','change'];
 for(const d of designs)nozzle.add(new Option(nozzleName(lead(series[d+'/vacuum'])),d));
 for(const a of conditions)air.add(new Option(airName(a),a));
 for(const [i,v]of levels.entries())cut.add(new Option(v,i));
 for(const [value,title,unit] of windRangeMetrics)metric.add(new Option(title+(unit?' ('+unit+')':''),value));
 function read(query){
  const hash=new URLSearchParams(query);
  for(const [i,input] of inputs.entries()){
   const v=hash.get(params[i]);
   input.value=Array.from(input.options).some(o=>o.value===v)?v:defaultOptions[i]
  }
  omit.checked=hash.get('omit')==='1';
  panel.open=hash.has('range');
  if(panel.open)render()
 }
 function write(pressure){
  if(!panel.open)return pressure;
  const q=new URLSearchParams(pressure);
  for(const [i,input] of inputs.entries())q.set(params[i],input.value);
  if(omit.checked)q.set('omit','1');
  return '?'+q
 }
 function visit(row,i){
  level=+cut.value;focus=i;
  choose(row.id,row.model!=='standard');
  $('design').focus({preventScroll:true});
  window.scrollTo(0,0)
 }
 function endpoint(cell,row,i,label,unit){
  const value=num(row.values[i],5);
  const button=text(cell,'button',value);
  const [d,a]=row.id.split('/');
  const title=nozzleName(lead(series[d+'/'+a]))+' · '+airName(a)+' · '+vectorNames[i]+
   ' · '+(labels[row.model]||'Standard')+(row.warnings.length?' · Caution':'');
  button.title=title;
  button.setAttribute('aria-label',label+' '+value+' '+unit+' · '+title);
  button.onfocus=button.onpointerenter=()=>t('rangeRead',title);
  button.onclick=()=>visit(row,i)
 }
 function render(){
  const opt={nozzle:nozzle.value,air:air.value,model:model.value,metric:metric.value,cut:+cut.value,
    omit:omit.checked,relation:relation.value};
  const result=windRange(series,alternatives,C.columns,opt);
  const {totals:n,rows,pressureOnly}=result;
  cut.disabled=pressureOnly;
  const [,name,si]=windRangeMetrics.find(([v])=>v===opt.metric);
  const unit=opt.relation==='percent'?'%':si;
  const transform=opt.relation==='absolute'?'':opt.relation==='percent'?' change from still air':' difference from still air';
  const description=name+transform+(unit?' ('+unit+')':'');
  t('rangeTitle',description);
  const stops=[[n.open,'open'],[n.unavailable,'without four experimental winds'],[n.omitted,'flagged and excluded'],
   [n.bulk,'unresolved'],[n.noTrain,'without an external train'],[n.zeroBase,'with zero still-air value']]
   .filter(v=>v[0]).map(([v,label])=>v+' '+label);
  const counts=n.used+' of '+n.matched+' settings in each wind'+(stops.length?' · '+stops.join(' · '):'');
  t('rangeSummary',counts+'.');
  const info=[n.trains+' with a pressure train',n.unresolved+' with unresolved waves',n.absent+' with no external train'];
  t('rangeMix',n.used?info.join(' · ')+'. '+n.experimental+' experimental. '+n.retainedFlags+' flagged.':'');
  $('rangeExport').disabled=!n.matched;
  $('rangeExport').onclick=()=>csv(windRangeRows(result,C.columns,C.levels,opt),'four-winds-'+opt.metric);
  $('rangeTable').hidden=!n.used;
  if(!n.used){
   $('rangeTable').replaceChildren();
   t('rangeRead',n.open&&n.open===n.matched?'Only initial expansion windows are available in this selection. The final size is unknown.':
    n.zeroBase?'Percentage change needs a nonzero still-air value. Choose Difference or Value.':
    'No common set of four winds meets these conditions. Try another pressure choice or a wider selection.');
   return
  }
  const min=Math.min(...rows.map(r=>r.low.values[r.i])),max=Math.max(...rows.map(r=>r.high.values[r.i]));
  const log=min>0&&max/min>=100&&opt.relation==='absolute';
  const scale=x=>max===min?50:100*(log?Math.log(x/min)/Math.log(max/min):(x-min)/(max-min));
  const change=opt.relation!=='absolute';
  if(change)rows.shift();
  grid('rangeTable',['Air','Lowest','Median','Highest','Range · '+(log?'log':'linear')],
   rows.map(({i,median})=>[vectorNames[i],'',num(median,5),'','']));
  for(const [j,tr] of Array.from($('rangeTable').tBodies[0].rows).entries()){
   const {i,low,median,high}=rows[j],left=scale(low.values[i]),right=scale(high.values[i]);
   tr.className='';
   tr.style.setProperty('--air',windColors[i]);
   endpoint(tr.cells[1],low,i,'Minimum',unit);
   endpoint(tr.cells[3],high,i,'Maximum',unit);
   const plot=text(tr.cells[4],'span','','windBar');
   plot.setAttribute('aria-hidden','true');
   plot.style.setProperty('--start',left+'%');
   plot.style.setProperty('--end',(100-right)+'%');
   plot.style.setProperty('--median',scale(median)+'%')
  }
  t('rangeRead','Select a low or high value to open its plume. The dot marks the median.')
 }
 const update=()=>{if(panel.open)render();saveView()};
 for(const input of [...inputs,omit])input.onchange=update;
 panel.ontoggle=update;
 $('rangeCurrent').onclick=()=>{
  nozzle.value=$('design').value;air.value='all';cut.value=String(level);update()
 };
 $('rangeHere').onclick=()=>{
  nozzle.value='all';air.value=$('air').value;cut.value=String(level);update()
 };
 $('rangeAll').onclick=()=>{nozzle.value='all';air.value='all';update()};
 $('rangeShow').onclick=()=>{
  if(!panel.open){cut.value=String(level);panel.open=true}
  panel.querySelector('summary').focus();
  panel.scrollIntoView({block:'start'})
 };
 return {read,write}
}
