// Slice the same tilted disks and disjoint gas inventories as the GLB.
// The normal disks already include the bend. A similarity estimate scales
// these reference coordinates once. Its inventories were scaled in sizePair.
function sectionSheet(data,profiles,index,kind,key,factor){
 const {sets,lo,hi,log}=regionColors(data,profiles,index,kind,key);
 const rows=[];
 let left=0,right=0;
 for(const {c,parts} of sets){
  let bottom=0,top=0;
  const expansion=c.window;
  const wind=c.crosswind_mps;
  const name=c.wind_label??(expansion?'Expansion':wind?wind+' m/s wind':'Still air');
  for(const part of parts){
   const {attrs,rgb,outer,inner}=part;
   const rings=[outer,inner].filter(Boolean).map(ref=>edges(rims(ref)));
   for(const [x,y] of rings[0]){
    left=Math.min(left,x);right=Math.max(right,x);
    bottom=Math.min(bottom,y);top=Math.max(top,y)
   }
   const record={
    reference_guide_id:c.guide_id,reference_input_digest_sha256:expansion?expansion.digest:c.input_digest_sha256,
    nozzle:c.nozzle,area_ratio:c.area_ratio,lip_angle_deg:c.lip_angle_deg,
    reference_exit_diameter_m:c.reference_diameter_m,exit_diameter_m:c.exit_diameter_m,diameter_ratio:factor,
    wind_mps:wind,ambient_Pa:c.ambient_Pa,ambient_K:c.ambient_Pa?c.ambient_K:null,
    gamma:data.gamma,reservoir_K:data.temperature,reservoir_Pa:c.input?.total_pressure_Pa??2026500,
    route:c.route,stop:expansion?expansion.status:c.extent_status,
    train_status:c.train_status,primary_cells:c.complete_cells,primary_pressure_end_m:c.shock_end_m,
    cells_min:c.decay_minimum_cells,cells_max:c.decay_maximum_cells,
    pressure_end_min_m:c.decay_earliest_m,pressure_end_max_m:c.decay_latest_m,
    pressure_model:c.mixed_handoff_diameters?'experimental-mixed':'standard',
    minimum_exhaust_fraction:kind==='exhaust-bands'?data.levels[index]:null,
    partition:kind,color_by:key,color_value:attrs[key],color_min:lo,color_max:hi,color_scale:log?'log':'linear',
    red:rgb[0],green:rgb[1],blue:rgb[2],production_claim_allowed:false,...attrs
   };
   if(c.coflow_mps!=null)Object.assign(record,{wind_mps:Math.hypot(wind,c.coflow_mps),coflow_mps:c.coflow_mps,
    crosswind_mps:wind,case_id:c.case_id});
   if(c.input?.march.sonic_inlet)record.sonic_inlet=true;
   rows.push({name,rings,record});
  }
  // A common vertical origin across both panels would make a straight
  // section hard to see beside a sharp turn. Translate only, never stretch.
  const last=c.caps?.at(-1);
  const stop=last==null?null:disks(Object.assign([0,last,last],{source:c.sections}))[0];
  for(const row of rows)if(row.name===name)Object.assign(row,{bottom,top,stop})
 }
 return {rows,lo,hi,log,left,right}
}
function sectionCSV(rows){
 const columns=[...new Set(rows.flatMap(({record})=>Object.keys(record)))];
 const quote=v=>v==null?'':'"'+String(v).replaceAll('"','""')+'"';
 return [columns,...rows.map(({record})=>columns.map(col=>record[col]))]
  .map(row=>row.map(quote).join(',')).join('\r\n')+'\r\n'
}
function sectionUnit(key){
 if(key.endsWith('_K'))return 'K';
 if(key.endsWith('_Pa'))return 'Pa';
 if(key.endsWith('_mps'))return 'm/s';
 if(key.endsWith('_kgpm3'))return 'kg/m³';
 if(key.endsWith('_fraction')||key==='peak_departure')return '%';
 return ''
}
function drawSheet(sheet,mode,property,caption){
 const {rows,lo,hi,log,left,right}=sheet;
 const svg=$('slicePlot'),table=$('sliceTable');
 svg.replaceChildren();table.replaceChildren();
 const panes=[...new Set(rows.map(r=>r.name))].map(name=>rows.filter(r=>r.name===name));
 const height=group=>group[0].top-group[0].bottom;
 const compact=narrowSection.matches;
 const width=compact?444:1000,margin=compact?23:48;
 const scale=Math.min((width-2*margin)/(right-left),...panes.map(p=>(compact?205:285)/height(p)));
 const ox=margin-left*scale;
 const bands=rows[0].record.partition==='exhaust-bands';
 const cells=rows[0].record.partition==='pressure-cells';
 const space=p=>Math.max(73,height(p)*scale);
 const header=compact?172:98,extra=compact?27:0;
 const bandLines=compact&&bands?Math.ceil(panes[0].length/2)-1:0;
 const gap=(bands||cells?98:64)+extra+25*bandLines;
 const bottom=header+panes.reduce((h,p)=>h+space(p)+gap,0);
 const total=Math.ceil(bottom+(compact?92:78));
 svg.setAttribute('viewBox','0 0 '+width+' '+total);
 const lead=profiles[0].c,unit=sectionUnit(property);
 const name=paints3d.find(([key])=>key===property)[1]+(unit?' ('+unit+')':'');
 const value=v=>num(v*(unit==='%'?100:1),5);
 const title=setting()+' · '+mode;
 const desc='Longitudinal sections through the nozzle axis and wind direction. '+caption;
 mark(svg,'title',{id:'sliceTitle'},title);
 mark(svg,'desc',{id:'sliceDesc'},desc);
 mark(svg,'rect',{width,height:total,fill:'#fff'});
 const plot=mark(svg,'g',{'font-size':15,'font-family':'Arial, sans-serif',fill:'#365567'});
 const label=(x,y,v,opts={})=>mark(plot,'text',{x,y,...opts},v);
 const end={'text-anchor':'end'};
 const ambient=lead.ambient_Pa?pressure(lead.ambient_Pa)+' at '+num(lead.ambient_K)+' K':'Vacuum';
 const head={'font-size':compact?17:19,'font-weight':650,fill:'#112f40'};
 if(compact){
  const inlet=lead.input?.march.sonic_inlet;
  label(14,24,(inlet?'Converging nozzle':$('design').selectedOptions[0].text)+'  ·  Ø '+distance(lead.exit_diameter_m),head);
  const air=inlet?'Ratio '+num(lead.input.total_pressure_Pa/lead.ambient_Pa,5):$('air').selectedOptions[0].text;
  label(14,47,air+'  ·  '+ambient);
  label(14,69,supply);
  label(14,98,mode,head)
 }else{
  label(20,26,title,head);
  label(20,51,'Exit Ø '+distance(lead.exit_diameter_m)+'  ·  '+supply+'  ·  '+ambient)
 }
 const gy=compact?138:66,gx=compact?125:465,stepWidth=compact?2:4;
 label(compact?14:20,compact?122:81,name+(log?' · log scale':''),{'font-weight':650});
 if(lo===hi){
  mark(plot,'rect',{x:gx,y:gy,width:56,height:16,fill:'rgb('+shade(.5)+')'});
  label(gx+71,gy+14,value(lo)+' throughout')
 }else{
  label(gx-13,gy+14,value(lo),end);
  for(let step=0;step<96;step++){
   mark(plot,'rect',{x:gx+stepWidth*step,y:gy,width:stepWidth+.2,height:16,fill:'rgb('+shade(step/95)+')'})
  }
  label(gx+96*stepWidth+11,gy+14,value(hi))
 }
 const line=(x1,y1,x2,y2,attributes={})=>mark(plot,'line',{x1,y1,x2,y2,stroke:'#b5c9d0',...attributes});
 const tr=table.createTHead().insertRow(),body=table.createTBody();
 for(const h of ['Region',...(!open?['Air']:[]),name,'Start (m)','End (m)','Width (m)','Volume (m³)']){
  text(tr,'th',h).scope='col'
 }
 let y=header,clearHighlight=null;
 for(const group of panes){
  const {name:flow,top,bottom:low}=group[0],span=space(group);
  const oy=y+extra+39+span/2+(top+low)*scale/2;
  mark(plot,'rect',{x:2,y,width:width-4,height:span+gap-8,rx:9,fill:'#f3f7f8'});
  label(20,y+24,flow,{'font-weight':650,fill:'#112f40'});
  const reference=group[0].record;
  const stop=group[0].stop;
  const pathLength=Math.max(...group.map(row=>row.record.end_m));
  const maxWidth=Math.max(...group.map(row=>row.record.maximum_diameter_m));
  const info=stop?reference.primary_cells+' cells to '+distance(reference.primary_pressure_end_m):
   reference.route==='bulk'?'Pressure cells unresolved':
    open?num(100*reference.actual_density_ratio)+'% of exit density':'No external train';
  if(compact)label(width-18,y+24,info,end);
  else label(170,y+24,info);
  label(compact?20:978,y+extra+24,'Path '+distance(pathLength)+'  ·  Max. width '+distance(maxWidth),compact?{}:end);
  line(18,oy,width-18,oy,{'stroke-dasharray':'5 5'});
  line(ox,y+extra+33,ox,y+extra+span+46);
  const labels=[];
  for(const [j,{record:r,rings}] of group.entries()){
   const color='rgb('+[r.red,r.green,r.blue]+')';
   const shape=rings.map(pts=>'M'+pts.map(([a,b])=>(ox+a*scale).toFixed(4)+','+(oy-b*scale).toFixed(4)).join(' ')+'Z').join('');
   const part=mark(plot,'path',{d:shape,fill:color,'fill-rule':'evenodd','data-region':r.region_key,'data-wind':r.wind_mps});
   mark(part,'title',{},flow+' · '+r.part+' · '+name+' '+value(r.color_value));
   if(bands){
    const l=r.at_least,h=r.below,percent=h==null?'≥'+num(l*100)+'%':l?num(l*100)+'–'+num(h*100)+'%':'<'+num(h*100)+'%';
    const x=compact?20+211*(j%2):23+Math.min(260,960/group.length)*j;
    const baseline=y+extra+span+70+(compact?25*Math.floor(j/2):0);
    mark(plot,'rect',{x,y:baseline-13,rx:2,width:14,height:14,fill:color});
    label(x+21,baseline,percent+'  ·  '+value(r.color_value),{'font-size':14})
   }
   if(cells){
    // At the cell boundary the next polygon starts at the same rim.
    // Put numbers outside the section even when the core becomes thin.
    const n=rings[0].length/2,[u,v]=rings[0][n-1],[w,z]=rings[0][n];
    const [first]=rings[0][0],[last]=rings[0].at(-1);
    const x=ox+.25*(first+last+u+w)*scale;
    const py=oy-rings[0].reduce((h,p)=>Math.min(h,p[1]),v)*scale;
    labels.push({x,n:r.cell,py});
    if(j+1<group.length)line(ox+u*scale,oy-v*scale,ox+w*scale,oy-z*scale,
     {stroke:'#f3f7f8','stroke-width':.85,'pointer-events':'none'})
   }
   const row=body.insertRow();
   const head=text(row,'th',r.part);head.scope='row';
   const swatch=document.createElement('i');swatch.style.background=color;head.prepend(swatch);
   if(!open)text(row,'td',r.coflow_mps!=null?flow:r.wind_mps?r.wind_mps+' m/s':'Still');
   text(row,'td',value(r.color_value)).dataset.property=name;
   const metrics=['start_m','end_m','maximum_diameter_m','volume_m3'];
   for(const [i,k] of metrics.entries())text(row,'td',num(r[k])).dataset.label=['Start (m)','End (m)','Width (m)','Vol. (m³)'][i];
   row.tabIndex=0;
   function clear(){
    row.removeAttribute('data-active');
    part.removeAttribute('stroke');part.removeAttribute('stroke-width')
   }
   function light(){
    clearHighlight?.();clearHighlight=clear;
    row.setAttribute('data-active','');
    part.setAttribute('stroke','#0b2032');part.setAttribute('stroke-width','1.5')
   }
   for(const target of [part,row]){
    target.onpointerenter=light;
    target.onpointerleave=()=>{if(row!==document.activeElement)clear()}
   }
   row.onfocus=light;row.onblur=clear
  }
  mark(plot,'circle',{cx:ox,cy:oy,r:3.4,fill:'#112f40',stroke:'#fff'});
  if(stop&&reference.primary_pressure_end_m<=pathLength*(1+1e-8)){
   const [sx,sy]=stop;
   const dot=mark(plot,'circle',{cx:ox+sx*scale,cy:oy-sy*scale,r:4,fill:'#fff',stroke:'#112f40',
    'stroke-width':1.6,'data-decay':flow});
   mark(dot,'title',{},'Last pressure cell at '+distance(reference.primary_pressure_end_m))
  }
  let previous=Infinity;
  for(const {x,n,py} of labels.reverse()){
   if(previous-x<30)continue;
   previous=x;
   const base=y+extra+span+73;
   line(x,py+5,x,base-17,{stroke:'#96adb7','stroke-dasharray':'2 4','pointer-events':'none'});
   label(x,base,n,{'text-anchor':'middle','font-size':14})
  }
  y+=span+gap
 }
 // A single metre scale serves the two translations.
 const span=(compact?92:172)/scale*factor,basis=10**Math.floor(Math.log10(span));
 const metres=[5,2,1].find(v=>v*basis<=span)*basis;
 const ax=21+metres/factor*scale;
 line(21,bottom+23,ax,bottom+23,{stroke:'#122f40','stroke-width':2});
 for(const x of [21,ax])line(x,bottom+15,x,bottom+24,{stroke:'#122f40','stroke-width':2});
 label(ax+12,bottom+25,distance(metres));
 const model=experimental?'Experimental pressure':'Standard model';
 const estimate=diameter===null?'Solver dimensions':'Diameter similarity estimate';
 const extent=open?'Expansion only':profiles.some(p=>p.c.route==='rejected')?'Wind turn withheld':'Uniform atmosphere';
 const axis=(open?'':lead.coflow_mps!=null?'Crosswind ↑  ·  ':'Wind ↑  ·  ')+'Nozzle →';
 if(compact){
  label(width-17,bottom+25,axis,end);
  label(15,bottom+51,model+'  ·  '+estimate);
  label(15,bottom+72,extent+'  ·  Same scale in both directions')
 }else{
  label(977,bottom+25,axis+'  ·  Same scale in both directions',end);
  label(22,bottom+55,[model,estimate,extent,'One color per gas region'].join('  ·  '))
 }
}
let sectionChoice=null,colorChoice=null;
const narrowSection=matchMedia('(max-width:760px)');
narrowSection.addEventListener('change',showSections);
function showSections(){
 if(!$('sections').open||!profiles.length)return;
 const modes=$('sliceMode'),palette=$('sliceGas');
 const cells=profiles.some(p=>p.c.cycles?.length);
 const options=open?[['retained','Retained expansion']]:[
  ['exhaust-bands',level?label(level)+' exhaust by mass':'All exhaust bands'],
  ['core-and-layer','Core and mixing layer'],
  ...(cells?[['pressure-cells','Pressure cells only']]:[])
 ];
 modes.replaceChildren();
 for(const [id,label] of options)modes.add(new Option(label,id));
 modes.disabled=open;
 if(options.some(([id])=>id===sectionChoice))modes.value=sectionChoice;
 else if(cells&&focusCells)modes.value='pressure-cells';
 const kind=modes.value;
 const byCell=kind==='pressure-cells';
 palette.replaceChildren();
 for(const [id,label] of paints3d)if(id!=='peak_departure'||byCell)palette.add(new Option(label,id));
 if(colorChoice&&Array.from(palette.options).some(o=>o.value===colorChoice))palette.value=colorChoice;
 else if(byCell)palette.value='peak_departure';
 const key=palette.value;
 const caption={
  'retained':'This straight expansion ends at a density target or a model limit. A mixing endpoint is unavailable.',
  'exhaust-bands':'Each band spans a separate range of local exhaust mass fraction. The selected minimum applies to every plume.',
  'core-and-layer':'The whole plume includes the mixing layer and any unmixed core. When a pressure train is available, its cells divide the core.',
  'pressure-cells':'Only the unmixed core is shown. The last two cycles stay within 1% of ambient pressure. Peak departure is relative to ambient.'
 }[kind]+(cells?' A hollow circle marks the end of the last pressure cell where it lies inside the drawn region.':'');
 t('sliceNote',caption);
 const sheet=sectionSheet(C,profiles,level,kind,key,factor);
 drawSheet(sheet,modes.selectedOptions[0].text,key,caption);
 const file=prefix()+'-'+kind+'-'+key;
 $('sliceCSV').onclick=()=>download(sectionCSV(sheet.rows),'text/csv;charset=utf-8','.csv',file);
 $('sliceSVG').onclick=()=>{
  const svg=$('slicePlot').cloneNode(true);
  svg.setAttribute('width','1500');svg.setAttribute('height',String(svg.viewBox.baseVal.height*1500/svg.viewBox.baseVal.width));
  for(const path of svg.querySelectorAll('path')){
   path.removeAttribute('stroke');path.removeAttribute('stroke-width')
  }
  download(new XMLSerializer().serializeToString(svg),'image/svg+xml','.svg',file)
 }
}
function refreshSections(){
 if(!profiles.length)return;
 showSections();
 saveView($('design').value+'/'+$('air').value)
}
$('sections').ontoggle=refreshSections;
$('sliceMode').onchange=()=>{
 sectionChoice=$('sliceMode').value;
 if(!colorChoice||colorChoice==='peak_departure')colorChoice=null;
 refreshSections()
};
$('sliceGas').onchange=()=>{colorChoice=$('sliceGas').value;refreshSections()};
