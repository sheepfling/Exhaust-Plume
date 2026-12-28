const cuts=['Whole modeled region','≥50% exhaust','≥10% exhaust','≥5% exhaust','≥1% exhaust'];
const put=(id,text)=>$(id).textContent=text;
const formats=Array.from({length:8},(_,i)=>new Intl.NumberFormat('en-US',{maximumSignificantDigits:i||1}));
const fmt=(n,k=4)=>!Number.isFinite(n)?'—':n===0?'0':Math.abs(n)<.001||Math.abs(n)>=1e6?n.toExponential(k-1):formats[k].format(n);
const pc=n=>fmt(100*n,3)+'%',m=n=>!Number.isFinite(n)?'—':fmt(n)+' m';
const pa=p=>p>=1e6?fmt(p/1e6,5)+' MPa':p>=1000?fmt(p/1000,5)+' kPa':fmt(p,5)+' Pa';
const airName=k=>({under:'Underexpanded',over:'Overexpanded',matched:'Design pressure',vacuum:'Vacuum'}[k]||
 (k.startsWith('alt-')?k.slice(4)+' km':fmt(+k.slice(3),6)+' Pa'));
const num=k=>k.startsWith('alt-')?+k.slice(4):k.startsWith('pa-')?100-Math.log10(+k.slice(3)):200+['under','matched','over','vacuum'].indexOf(k);
const models={mixed:'Mixed inlet',outer:'Large pressure mismatch',sonic:'Direct sonic face',extended:'Extended cone'};
const reasons={'section-overlap':'Gas sections would overlap.','reverse-ring-risk':'A gas ring could reverse.',
 'turn-before-transfer':'The core would still be active at the turn.'};
const designName=d=>{
 const [k,r,a]=d.split('-');
 return ({round:r==='1'?'Converging':'Round',wide:'Wide bell',cone:'Cone',bell:'Bell'}[k]||k)+
   ' '+fmt(+r)+'∶1'+(+a?' · '+fmt(+a)+'°':'')
};
function list(id,values){$(id).replaceChildren(...values.map(([v,k])=>new Option(k,v)))}
function table(id,header,rows,selected=[]){
 const t=$(id);
 t.replaceChildren();
 const tr=t.createTHead().insertRow(),body=t.createTBody();
 for(const h of header){const th=document.createElement('th');th.textContent=h;th.scope='col';tr.append(th)}
 for(const [i,r]of rows.entries()){
  const line=body.insertRow();
  if(selected.includes(i))line.className='selected';
  for(const [j,x] of r.entries()){
   const cell=document.createElement(j?'td':'th');line.append(cell);cell.textContent=x;if(!j)cell.scope='row'
  }
 }
}
function part(a){return Object.fromEntries(names.map((k,i)=>[k,a[i]]))}
function emit(type,s,filename){
 const url=URL.createObjectURL(new Blob([s],{type}));
 const a=document.createElement('a');a.href=url;a.download=filename;
 document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000)
}
const save=(v,name)=>emit('application/json',JSON.stringify(v,null,2),name+'.json');
function csv(rows,name){
 const quote=x=>x==null?'':'"'+String(x).replaceAll('"','""')+'"';
 const columns=[...new Set(rows.flatMap(v=>Object.keys(v)))];
 emit('text/csv;charset=utf-8',[columns.join(','),...rows.map(r=>columns.map(k=>quote(r[k])).join(','))].join('\r\n')+'\r\n',name+'.csv')
}
function windDownloads(q,rows,trials,meta,stem){
 const r=q.case;
 $('regions').onclick=()=>csv(rows.map(p=>({...meta,...p})),stem+'-regions');
 $('input').onclick=()=>{
  const config={...group.input,case_id:r.case_id,wind_mps:[r.axial_mps,r.crosswind_mps,0]};
  if(r.oblique_turn)config.oblique_turn='after-transfer';
  else if(r.axial_mps<0){config.counterflow=r.crosswind_mps?'oblique-forward':'forward-only';config.minimum_speed_ratio=1}
  save(config,stem+'-input')
 };
 $('geometry').onclick=()=>{
  const n=q.sections[0],cols=['core','0.5','0.1','0.05','0.01','all'];
  const traces=cols.map((id,i)=>disks(Object.assign([i,0,n-1],{source:q.sections})));
  const stations=traces[0].map(([x,y,t],i)=>[x,y,t,...traces.map(a=>a[i][3])]);
  save({...meta,case:r,columns:['x_m','y_m','angle_rad',...cols.map(v=>'radius_'+v+'_m')],stations,
    bounds:q.bounds,completed_cycle_ends_m:q.ends,completed_cycle_faces:q.caps.map(([section,peak_departure,weak_count,error],i)=>
     ({cell:i+1,section_index:section,peak_departure,weak_count,preview_rim_error_over_width:error})),
    pressure_trials:trials,regions:rows},stem+'-sections')
 };
}
