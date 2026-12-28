// The measured bounds come from all stations. The preview rims only draw the outlines.
function windDrawingPanels(views,columns,levels,cut){
 const expansion=!!views[0].window;
 if(views.length!==(expansion?1:4)||!Number.isFinite(levels[cut]))throw Error('Invalid drawing selection');
 const shape=(ref,source)=>{
  const span=ref.slice();
  span.source=source;
  return {rim:edges(rims(span)),axis:disks(span)};
 };
 const panels=views.map(c=>{
  const w=c.window;
  const data=(w?[w.fields]:c.fields).map(row=>regionMeasures(columns,row));
  const rows=data.map((m,index)=>({m,index})).sort((a,b)=>levels[a.index]-levels[b.index]);
  const selected=w?0:cut;
  const layers=rows.filter(r=>levels[r.index]>=levels[selected]).map(({index})=>({
   index,...(w?shape([5,0,w.sections[0]-1],w.sections):shape(c.spans[index],c.sections))
  }));
  const m=data[selected],axis=layers[0].axis;
  const caps=c.route==='train'?c.caps.map(k=>axis[k-c.spans[cut][1]]):[];
  if(caps.some(p=>!p)||caps.length!==(c.route==='train'?c.complete_cells:0))throw Error('Unmatched pressure stations');
  const points=layers.flatMap(v=>v.rim);
  // Include the origin and all preview points. Roundoff can put them just outside the exact box.
  const extent=(i,a,b)=>points.reduce(([lo,hi],p)=>[Math.min(lo,p[i]),Math.max(hi,p[i])],[Math.min(a,0),Math.max(b,0)]);
  return {c,m,rows,selected,layers,axis,caps,x:extent(0,m.min_x_m,m.max_x_m),y:extent(1,m.min_y_m,m.max_y_m)}
 });
 const maxSpan=k=>Math.max(...panels.map(p=>p[k][1]-p[k][0]));
 const scale=Math.min(660/maxSpan('x'),245/maxSpan('y'));
 if(!Number.isFinite(scale)||scale<=0)throw Error('Invalid plume scale');
 return {panels,scale,expansion}
}

function windDrawingSVG(views,columns,levels,cut,description){
 const {panels,scale,expansion}=windDrawingPanels(views,columns,levels,cut);
 const num=v=>v===0?'0':(Math.abs(v)<.001||Math.abs(v)>=1e6)?v.toExponential(2):String(+v.toPrecision(4));
 const pct=v=>num(100*v)+'%';
 const ink='#102f41',muted='#45616f',rust='#914617',teal='#00685f';
 const palette=['#cce3ef','#104761','#118c88','#5ab3ab','#93cecb'];
 const tone=i=>expansion?'#64bab5':palette[i];
 const width=expansion?800:1568,height=expansion?734:1468;
 const xml=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
 const page=[];
 const rect=(x,y,w,h,color,r=0)=>page.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${color}"/>`);
 const text=(x,y,value,size=15,color=ink,bold=400,anchor='start')=>page.push(
  `<text x="${x}" y="${y}" font-size="${size}" fill="${color}" font-weight="${bold}" text-anchor="${anchor}">${xml(value)}</text>`);
 const line=(x1,y1,x2,y2,color,w=1)=>page.push(
  `<path d="M${x1} ${y1}L${x2} ${y2}" stroke="${color}" stroke-width="${w}" fill="none"/>`);
 const title=description.title;
 page.push(`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" font-family="Arial, Helvetica, sans-serif">`,
  `<title>${xml(title)}</title><desc>${xml(description.source)}</desc>`);
 rect(0,0,width,height,'#edf3f4');
 text(30,31,'RADIANT PLUME    /    '+(expansion?'OPEN EXPANSION':'FOUR WINDS')+'    /    '+description.model,14,teal,700);
 text(30,70,title,29,ink,700);
 text(30,99,description.source,expansion?14:17,muted);
 text(30,124,description.exit,expansion?14:16,muted);
 if(!expansion){
  const limit=levels[cut];
  text(width-36,45,cut?'≥ '+pct(limit)+' exhaust by mass':'Entire mixing envelope',23,ink,700,'end');
  text(width-36,73,'Common scale   /   +x forward   /   +y across   /   z out of plane',16,muted,400,'end');
  text(width-36,103,'Orange marks show pressure cycle ends where resolved.',15,rust,400,'end');
 }
 const ids=['Still air','Across 50 m/s','Along 50 m/s','Along 50 + across 50 m/s'];
 const xs=[145,213,289,357,439,521,590,657,732];
 const keys=['end_m','maximum_diameter_m','volume_m3','volume_mean_temperature_K','volume_mean_pressure_Pa',
  'volume_mean_density_kgpm3','volume_mean_mach','volume_mean_speed_mps','volume_mean_exhaust_fraction'];
 const headings=['Path m','Ø m','Vol m³','Temp K','P Pa','ρ kg/m³','Mach','m/s','Exhaust'];
 for(const [i,p] of panels.entries()){
  const {c,m,axis,caps,rows,selected,layers,x,y}=p;
  page.push(`<g id="flow-${i}" transform="translate(${24+768*(i%2)} ${144+590*Math.floor(i/2)})">`);
  rect(0,0,752,expansion?452:574,'white',14);
  text(20,34,expansion?'Retained expansion':ids[i],22,ink,700);
  const pressure=c.window?
   'Exit density retained  '+pct(c.window.density):
   caps.length?caps.length+' cells to '+num(c.shock_end_m)+' m   /   trials '+c.decay_minimum_cells+'–'+c.decay_maximum_cells:
   c.route==='bulk'?'Bulk estimate   /   pressure cells unresolved':'No external train';
  text(732,32,pressure,17,caps.length||c.route==='bulk'?rust:muted,700,'end');
  const spans=['x','y','z'].map(k=>num(m['span_'+k+'_m'])).join('  ×  ');
  text(20,63,'Spans x, y, z    '+spans+' m',16,muted);
  text(732,63,'Axis end  ('+num(m.end_x_m)+', '+num(m.end_drift_m)+') m',16,muted,400,'end');
  const project=([a,b])=>[+(376+(a-(x[0]+x[1])/2)*scale).toFixed(3),+(207- (b-(y[0]+y[1])/2)*scale).toFixed(3)];
  const curve=points=>'M'+points.map(project).join('L');
  const [ox,oy]=project([0,0]);
  line(31,oy,721,oy,'#b9cdd4');
  line(ox,76,ox,338,'#b9cdd4');
  for(const {index,rim} of layers){
   page.push(`<path id="outline-${i}-${index}" d="${curve(rim)}Z" fill="${tone(index)}" stroke="#266277" stroke-width=".65" stroke-linejoin="round"/>`);
  }
  page.push(`<path d="${curve(axis)}" fill="none" stroke="${ink}" stroke-dasharray="4 3" stroke-width=".9"/>`);
  for(const [j,pt] of caps.entries()){
   const [cx,cy]=project(pt),r=j===caps.length-1?4:1.6;
   page.push(`<circle cx="${cx}" cy="${cy}" r="${r}" fill="#e97926" stroke="#813f1e" stroke-width=".55"><title>Cycle ${j+1} · ${num(c.cycles[j][1][0])} m</title></circle>`);
  }
  const base=10**Math.floor(Math.log10(120/scale));
  const bar=base*[5,2,1].find(n=>base*n<=120/scale);
  const right=22+bar*scale;
  line(22,357,right,357,ink,2);
  for(const u of [22,right])line(u,351,u,360,ink,2);
  text(right+10,362,num(bar)+' m',15,ink,700);
  const flags=[];
  if(c.window?.cold||c.low_temperature_caution)flags.push('Gas below 100 K');
  if(c.uniform_atmosphere_caution)flags.push('Long uniform atmosphere');
  text(732,362,flags.join('   /   '),15,rust,700,'end');
  line(20,376,732,376,'#b9cdd4');
  text(20,397,expansion?'ρ / ρ exit':'Region',14,muted,700);
  headings.forEach((h,j)=>text(xs[j],397,h,14,muted,700,'end'));
  for(const [n,{index,m:v}] of rows.entries()){
   const pos=424+29*n;
   const active=selected===index;
   if(active)rect(12,pos-20,728,27,'#e2f2ef',4);
   if(levels[index]>=levels[selected])rect(20,pos-11,11,11,tone(index),2);
   text(37,pos,expansion?pct(c.window.density):index?'≥'+pct(levels[index]):'Whole',14,ink,active?700:400);
   keys.forEach((k,j)=>text(xs[j],pos,j===8?pct(v[k]):num(v[k]),14,ink,active?700:400,'end'));
  }
  page.push('</g>')
 }
 if(expansion){
  text(26,627,description.stop+'   /   Final size unknown. No wind or pressure cycle count.',16,rust,700);
  text(26,656,'Only the retained gas is included. The path follows the axis. Ø is peak width.',15,muted);
  text(26,679,'Properties are volume means. The calculated end depends on the window or model limit.',15,muted);
  text(26,706,'Uniform expansion model   /   Schematic rim   /   x forward, y and z transverse',14,teal,700);
 }else{
  text(30,1343,'The shaded row sets the drawing limit. Darker regions have more exhaust. Each row includes all higher concentration contours.',17,ink,700);
  text(30,1371,'The path follows the axis. Ø is the largest local diameter. Gas properties are volume means. Spans include the rims of tilted cross sections.',16,muted);
  text(30,1396,'Use the measured spans for sizing. The outlines use fewer stations. Pressure decay requires two complete cycles within 1% of ambient pressure.',16,muted);
  text(30,1421,'The full mixing endpoint depends on dilution, temperature and velocity thresholds. Estimates assume uniform ambient air and constant heat capacities.',16,muted);
  const attached=views[0].discharge==='supersonic'&&views[0].exit_pressure_Pa<views[0].ambient_Pa*.9999;
  const warning=(description.conditional?'Experimental inlet.   ':'')+(attached?'Overexpanded exit. Internal separation could change the effective outlet.   ':'');
  text(30,1448,warning+'Exploratory estimates only. Visibility and safe distances require separate evidence.',15,warning?rust:teal,700)
 }
 page.push('</svg>');
 return page.join('\n')
}

function showWindDrawing(){
 if(!$('drawing').open)return;
 const c=profiles[0].c;
 const ambient=c.ambient_Pa?pressure(c.ambient_Pa)+' at '+num(c.ambient_K,5)+' K':'Vacuum';
 const description={
  title:setting(),source:'Exit Ø '+distance(c.exit_diameter_m)+'     /     Supply '+supply+'     /     Ambient '+ambient,
  exit:'Exit   '+c.discharge+'     /     '+num(c.exit_mass_flow_kgps)+' kg/s     /     Mach '+num(c.exit_mach)+
   '     /     '+num(c.exit_speed_mps)+' m/s     /     '+num(c.exit_temperature_K)+' K     /     '+pressure(c.exit_pressure_Pa),
  model:study.model?labels[study.model].toUpperCase()+'   ·   EXPERIMENTAL':'STANDARD',
  conditional:!!study.model,stop:open?stopNames[c.window.status]:''
 };
 const svg=windDrawingSVG(profiles.map(p=>p.c),C.columns,C.levels,level,description);
 $('drawingPreview').src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);
 $('drawingPreview').alt=description.title+' · '+(open?'Retained expansion':levels[level]+' in four winds');
 $('drawingSave').onclick=()=>download(svg,'image/svg+xml;charset=utf-8','.svg',prefix()+'-dimensions');
 t('drawingNote',open?'Only the retained expansion is shown. The final plume size is unknown.':
  'Use Exhaust by mass to set the outer contour. Each panel uses the same scale. The tables include the full plume and every exhaust cut.')
}
