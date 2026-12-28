// Keep the chosen inlet fixed across all three winds at a setting.
// Never interpret a cut as a measured end or a missing train as zero.
function windColumn(){
 return ['against','zero','with'].indexOf($('direction').value.split('-')[0])
}
function changeMap(){
 return $('direction').value.endsWith('-change')
}
function windMeasure(item,key){
 const {r,m}=item;
 if(key==='status'||key==='complete_cells')return r.retained_cells;
 if(key==='shock_end_m')return r.pressure==='train'?r.shock_end_m:null;
 return key==='volume_mean_exhaust_fraction'?100*m[key]:m[key]
}
function windUnit(key,difference){
 return ['status','complete_cells'].includes(key)?'cycles':difference&&key==='volume_mean_exhaust_fraction'?'percentage points':measure[key][1]
}
function signedControls(){
 const col=windColumn(),active=col>=0;
 $('mapSpeedLabel').hidden=!active;
 $('mapAcrossLabel').hidden=$('windKey').hidden=$('triples').hidden=!active;
 $('mapTurnLabel').hidden=!active||!+$('axAcross').value;
 $('mapPressureLabel').hidden=false;
 for(const [name,source]of [['mapSpeed','axSpeed'],['mapAcross','axAcross'],['mapTurn','axMode']]){
  $(name).value=$(source).value
 }
 value('read',active?'View wind comparison ↑':'View selected plume ↑');
 return col
}
function signedPoints(metric,cut,col){
 const pressure=['status','complete_cells','shock_end_m'].includes(metric),delta=changeMap();
 const rows=[],u=+$('axSpeed').value,cross=+$('axAcross').value,v=(col-1)*u;
 const follow=col===0&&cross>0&&$('axMode').value==='turn';
 const label=(v<0?-v+' m/s against':v>0?v+' m/s with':'No axial wind')+(cross?' · '+cross+' m/s across':' · no crosswind');
 for(const d of designs)for(const a of airs){
  const id=d+'/'+a,g=choose(id,$('mode').value),title=nozzle(lead(d))+' · '+airName(a);
  const alt=g!==standard[id];
  const common={id,d,a,g,alt,axial:v,cross,requested:follow,label};
  if(g.windows){
   rows.push({...common,status:'open',full:title+' · Open expansion. Wind is unavailable.',alert:'',
     text:'↗',v:null,c:null});
   continue
  }
  const group=axSelection({id,cut}),item=group.cases[col];
  const {r:c,m,open}=item,turned=col===0&&group.use;
  const cautions=[...new Set(group.cases.flatMap(({r})=>warnings(g,{
    low_temperature_caution:r.cold,uniform_atmosphere_caution:r.scale_caution
  },null)))].join(' ');
  const hidden=$('omit').checked&&!!cautions;
  const lost=c.pressure==='train'&&!c.shock_end_m;
  const limited=!lost&&c.pressure==='train'&&c.censored_pressure_trials>0;
  const decision=lost?'interrupted':limited?'limited':alt?'experimental':c.pressure==='train'?'train':c.pressure==='bulk'?'bulk':'absent';
  const status=hidden?'exclude':decision;
  const partial=pressure?lost:open;
  const mark=pressure?(lost?'+':limited?'†':''):open?'◇':'';
  const reference=group.cases[1];
  const base=windMeasure(reference,metric),selected=windMeasure(item,metric);
  const compare=!partial&&Number.isFinite(base)&&Number.isFinite(selected);
  const change=compare?selected-base:null;
  const number=delta?change:selected;
  const [name,unit]=measure[metric],differenceUnit=windUnit(metric,true);
  const amount=selected==null?'':metric==='status'?selected+' cycles':name+' '+fmt(selected,5)+(unit?' '+unit:'');
  const effect=!delta||!compare?'':'Zero axial '+fmt(base,5)+' · Change '+(change>0?'+':'')+fmt(change,5)+' '+differenceUnit;
  const ending=turned?'Turn included':follow?againstReasons[group.extra.status]:'';
  const where=c.status==='counterflow-section-limit'?'Section limit':!c.final_length_m?'Forward cut':'Mixing limits reached';
  const trials=c.pressure_trials?(c.pressure_trials-c.censored_pressure_trials)+' of '+c.pressure_trials+' pressure checks reached decay.':'';
  const full=[title,label,alt?labels[g.model]+' (experimental)':'',hidden?'Excluded from the map.':'',codes[decision][2],pressure?'':cuts[cut],
   hidden?'':amount,hidden?'':effect,open?'Selected gas reaches the cut.':'',where,ending,trials,cautions].filter(Boolean).join(' · ');
  const missing=lost?'cut':decision==='bulk'?'?':partial?'◇':'—';
  const text=hidden?'·':(number==null?missing:(delta&&number>0?'+':'')+short(number)+mark)+(alt?'*':'');
  rows.push({...common,status,decision,c,m,partial,open,turned,limited,lost,mark,full,text,alert:cautions,
   selected,base,change,reference:reference.r,siblings:group.cases,returned:group.use,
   turnStatus:follow?group.extra.status:null,v:hidden?null:number})
 }
 return rows
}
function windPalette(pts,metric){
 const delta=changeMap(),pressure=['status','complete_cells','shock_end_m'].includes(metric),cycles=metric==='status'&&!delta;
 const active=pts.filter(p=>p.c&&p.status!=='exclude');
 const numbers=active.filter(p=>!p.partial&&Number.isFinite(p.v)).map(p=>p.v).sort((a,b)=>a-b);
 const n=numbers.length,bands=[1,2,3,4].map(k=>numbers[Math.floor(k*n/5)]);
 const magnitude=delta?numbers.filter(v=>v!==0).map(Math.abs).sort((a,b)=>a-b):[];
 const mid=magnitude[Math.floor(magnitude.length/2)];
 const palette=delta?[['#62439c','#fff'],['#ddcff5','#402370'],['#e2eaed','#234353'],['#a4dfd4','#103d3e'],['#096857','#fff']]:ramp;
 const rank=v=>delta?(v===0?2:v<0?(-v>=mid?0:1):(v>=mid?4:3)):bands.filter(b=>v>=b).length;
 const legend=$('legend');
 legend.replaceChildren();
 function swatch([shade,,name]){
  const tag=document.createElement('span'),key=document.createElement('i');
  key.style.background=shade;tag.append(key,name);legend.append(tag)
 }
 if(!cycles){
  for(const [i,entry]of palette.entries()){
   const a=numbers.filter(v=>rank(v)===i);
   if(a.length)swatch([entry[0],entry[1],fmt(a[0],3)+(a[0]===a.at(-1)?'':' – '+fmt(a.at(-1),3))])
  }
 }
 function special(p){return !pressure&&p.partial&&p.c&&p.status!=='exclude'?'retained':
   cycles||p.partial||p.v==null?p.status:''}
 for(const name of ['train','experimental','limited','interrupted','bulk','absent','retained','open','exclude']){
  if(pts.some(p=>special(p)===name))swatch(codes[name])
 }
 const count=f=>active.filter(f).length;
 const filterCount=pts.filter(p=>p.status==='exclude').length;
 const fields=active.length,open=count(p=>p.open),turn=count(p=>p.turned);
 const first=pts[0],turns=first.requested?turn+' fields with a turn. '+(fields-turn)+' forward only. ':'';
 const extra=count(p=>p.alt);
 const prefix=first.label+' · '+(extra?extra+' experimental inlets (*)':'Standard inlet')+' · ';
 const train=count(p=>p.c.pressure==='train'&&!p.lost),interrupted=count(p=>p.lost);
 const census=train+' primary trains reach decay, '+interrupted+' interrupted, '+count(p=>p.decision==='bulk')+
  ' unresolved, '+count(p=>p.decision==='absent')+' without external cells.';
 const regions=pressure?'':cuts[+$('cut').value]+' · '+(fields-open)+' closed, '+open+' at a cut. ';
 const omitted=filterCount?' '+filterCount+' flagged settings excluded.':'';
 const name=metric==='status'?'Pressure cycles':measure[metric][0],unit=windUnit(metric,delta);
 const med=n?fmt(.5*(numbers[Math.floor((n-1)/2)]+numbers[Math.floor(n/2)]))+(unit?' '+unit:''):'';
 const context=delta?' · Median change ':' · Median ';
 const stat=!cycles?(n?name+context+med+' across '+n+(delta?' matched pairs.':' complete values.'):'No complete values for '+name.toLowerCase()+'.'):census;
 value('range',prefix+regions+stat+' '+turns+pts.filter(p=>p.status==='open').length+' open expansions.'+omitted);
 const note=delta?'Change from zero axial velocity with the same crosswind. Violet means lower, green higher. ':
  cycles?'':'Colors group complete values by rank. ';
 const limit=pressure?(delta?'“cut” marks an interrupted train. ':'+ marks an interrupted train. ')+
  '† means a primary result without a full trial range.':delta?'◇ means no comparison because the gas reaches a cut.':
  '◇ marks gas still present at a cut. Its value covers only the retained region and is excluded from the median.';
 const widthTest=!first.cross&&!pressure&&metric==='maximum_diameter_m'?
   ' Opposing-flow widths averaged 61% low at four labelled 20% dye contours in cold water.':'';
 value('windKey',note+limit+(extra?' * identifies an experimental inlet.':'')+' Exclusion uses all three winds. A forward cut omits returning gas.'+widthTest);
 compareThree(pts,metric,+$('cut').value);
 $('mapCutLabel').hidden=pressure;
 return p=>codes[special(p)]||palette[rank(p.v)]
}
function signedSheet(selected,cut,col){
 const pts=mapRows(),delta=changeMap();
 const rows=pts.map(p=>{
  const c=p.c,excluded=p.status==='exclude';
  const v=Number.isFinite(p.v)?p.v:null;
  return {
   setting:p.id,model:p.g.model||'standard',axial_mps:p.axial,crosswind_mps:p.cross,decision:p.status,
   comparison_speed_mps:+$('axSpeed').value,comparison_turn:p.returned,
   request_turn:p.requested,through_turn:p.turned,turn_status:p.turnStatus,
   outcome:c?.status,pressure:c?.pressure,retained_cycles:c?.retained_cells,primary_interrupted:p.lost,
   pressure_trials:c?.pressure_trials,censored_trials:c?.censored_pressure_trials,pressure_end_m:c?.shock_end_m,
   region:c?cuts[cut]:'',exhaust_at_least:c?levels[cut]:null,region_open:p.open,final_length_m:c?.final_length_m,
   measure:selected,display:delta?'difference':'absolute',unit:windUnit(selected,delta),value:p.partial?null:v,
   absolute_unit:windUnit(selected,false),absolute_value:excluded||p.partial?null:p.selected,
   retained_value:excluded||!p.partial?null:p.selected,zero_axial_value:excluded?null:p.base,
   change_unit:windUnit(selected,true),change:excluded?null:p.change,reference_sha256:p.reference?.input_sha256,
   excluded,warning:p.alert,
   ...p.g.source,input_sha256:c?.input_sha256,production_claim_allowed:false
  }
 });
 const tag=pts[0];
 csv(rows,'plume-map-'+['against','neutral','with'][col]+'-'+Math.abs(tag.axial)+'-across-'+tag.cross+
   (tag.requested?'-try-turn':'')+(delta?'-change':'')+'-'+selected+'-'+(levels[cut]?levels[cut]*100:'whole')+($('omit').checked?'-filtered':'')+($('mode').value==='standard'?'':'-'+$('mode').value))
}
function mapTarget(){
 return windColumn()>=0&&axisWind.cases[key()]?'alongAxis':'sizing'
}
function readSelection(){
 const id=mapTarget();
 if(id==='alongAxis')$(id).open=true;
 $(id).scrollIntoView({block:'start'})
}
function showWindMap(){
 $('map').open=true;
 $('direction').value='against';
 $('measure').value='end_m';
 $('mapCut').value=$('cut').value;
 drawMap();link();$('map').scrollIntoView()
}
function presetMap(parts){
 const [_,relative,normal,region,metric,turn,...options]=parts;
 const v=Number(relative),u=Math.abs(v);
 const dir=(v>0?'with':v===0?'zero':'against')+(v&&options.includes('change')?'-change':'');
 return ['round-9-0','under',region||'2','1',
  options.includes('experimental')?'experimental':options.includes('combined')?'combined':'standard','2','volume_mean_',metric&&Object.hasOwn(measure,metric)?metric:'end_m',
  dir,options.includes('filtered')?'1':'0',axisWind.speeds.includes(u)?String(u):'50',normal==='50'?'50':'0',turn==='cut'?'cut':'turn']
}
function compareThree(points,metric,cut){
 // The three columns and both changes must use the same set of nozzles.
 const pressure=['status','complete_cells','shock_end_m'].includes(metric);
 const pctOK=['end_m','maximum_diameter_m','exhaust_mass_kg','volume_m3','span_x_m','span_y_m','span_z_m'].includes(metric);
 const u=+$('axSpeed').value,cross=+$('axAcross').value,request=cross>0&&$('axMode').value==='turn';
 const rows=points.map(p=>{
  const cases=p.siblings,excluded=p.status==='exclude';
  const limit=cases?.some(item=>pressure?item.r.pressure==='train'&&!item.r.shock_end_m:item.open);
  const values=cases?.map(item=>windMeasure(item,metric))||[];
  const [left,middle,right]=values;
  const reason=!cases?'open expansion':excluded?'flagged setting':
    limit?(pressure?'interrupted pressure train':'gas reaches cut'):
    values.some(v=>!Number.isFinite(v))?'unavailable pressure result':'';
  const valid=!reason,percent=valid&&pctOK&&middle>0;
  const actual=v=>valid?v:null;
  return {setting:p.id,model:p.g.model||'standard',area_ratio:p.g.source.area_ratio,ambient_Pa:p.g.source.ambient_Pa,
   axial_magnitude_mps:u,crosswind_mps:cross,request_turn:request,turn_used:p.returned,through_all_three:valid,
   omitted_because:reason,warning:p.alert,region:pressure?'':cuts[cut],measure:metric,
   unit:windUnit(metric,false),against:actual(left),no_axial:actual(middle),with:actual(right),
   difference_unit:windUnit(metric,true),against_minus_zero:valid?left-middle:null,with_minus_zero:valid?right-middle:null,
   against_change_percent:percent?100*(left/middle-1):null,with_change_percent:percent?100*(right/middle-1):null,
   against_input:cases?.[0].r.input_sha256,no_axial_input:cases?.[1].r.input_sha256,
   with_input:cases?.[2].r.input_sha256,production_claim_allowed:false}
 });
 const kept=rows.filter(row=>row.through_all_three),n=kept.length;
 const title=metric==='status'?'Pressure cycles':measure[metric][0];
 value('tripleHead','Compare all three winds · '+n+' shared settings');
 const intro=title+' · '+(pressure?'':cuts[cut]+' · ')+'±'+u+' m/s along the axis, '+cross+' m/s across.';
 const extra=kept.filter(r=>r.model!=='standard').length;
 const missing=(extra?extra+' of these settings use an experimental inlet. ':'')+(pressure?'Only completed primary results enter the comparison.':
   'The selected gas region must close in all three winds. '+(cross?'A forward cut omits returning gas.':'The model leaves returning gas in direct opposition unresolved.'));
 const controls=$('tripleData');
 controls.hidden=!n;
 value('tripleNote',intro+' '+(n?'All columns use the same settings. ':'No settings qualify. ')+missing);
 const file='plume-three-winds-'+u+'-across-'+cross+(request?'-try-turn':'')+'-'+metric+'-'+(levels[cut]?levels[cut]*100:'whole')+($('omit').checked?'-filtered':'')+($('mode').value==='standard'?'':'-'+$('mode').value);
 $('tripleSave').onclick=()=>csv(rows,file);
 if(!n)return;
 const sorted=k=>kept.map(r=>r[k]).sort((a,b)=>a-b);
 const middle=a=>.5*(a[Math.floor((n-1)/2)]+a[Math.floor(n/2)]);
 const table=$('tripleTable');
 table.replaceChildren();
 const head=table.createTHead().insertRow(),body=table.createTBody();
 const suffix=windUnit(metric,false);
 for(const t of [suffix||title,'Against','No axial','With']){
  const th=document.createElement('th');th.textContent=t;th.scope='col';head.append(th)
 }
 function row(name,values,active=false){
  const line=body.insertRow();
  if(active)line.className='accent';
  const th=document.createElement('th');th.textContent=name;th.scope='row';line.append(th);
  for(const t of values)line.insertCell().textContent=t
 }
 const columns=['against','no_axial','with'].map(sorted);
 row('Minimum',columns.map(c=>fmt(c[0],5)));
 row('Median',columns.map(c=>fmt(middle(c),5)),true);
 row('Maximum',columns.map(c=>fmt(c.at(-1),5)));
 function sign(key){const v=middle(sorted(key));return (v>0?'+':'')+fmt(v,5)}
 row(metric==='volume_mean_exhaust_fraction'?'Change · pp':'Change',[sign('against_minus_zero'),'—',sign('with_minus_zero')]);
 if(pctOK&&kept.every(r=>r.against_change_percent!==null)){
  row('Change · %',[sign('against_change_percent')+'%','—',sign('with_change_percent')+'%'])
 }
 value('tripleExplain','For each setting subtract the no-axial case, keeping crosswind fixed. Changes are medians of those differences.'+
  (pctOK?' Percent changes use the same reference for each setting.':'')+
  (metric==='volume_mean_exhaust_fraction'?' The difference is in percentage points (pp).':'')+
  (pressure?' Counts and distances use the primary pressure solution.':''))
}
