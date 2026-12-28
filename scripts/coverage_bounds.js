// Project the full numerical sections, including the outer edge of a tilted
// disk. The drawing has fewer stations and is unsuitable for measuring them.
const spanMeasures=[
 ['span_x_m','Axial span (x)','m'],['span_y_m','Downwind span (y)','m'],['span_z_m','Out-of-plane span (z)','m']
];
function spanReader(columns,key){
 const match=/^span_([xyz])_m$/.exec(key);
 if(!match){
  const i=columns.indexOf(key);
  if(i<0)throw Error('Unknown region measurement '+key);
  return row=>row[i]
 }
 const low=columns.indexOf('min_'+match[1]+'_m'),high=columns.indexOf('max_'+match[1]+'_m');
 if(low<0||high<0)throw Error('Missing coordinates for '+key);
 return row=>{
  const a=row[low],b=row[high];
  if(!Number.isFinite(a)||!Number.isFinite(b)||b<a)throw Error('Invalid coordinate interval for '+key);
  return b-a
 }
}
function regionMeasures(columns,values){
 const result=Object.fromEntries(columns.map((k,i)=>[k,values[i]]));
 for(const [key]of spanMeasures)result[key]=spanReader(columns,key)(values);
 return result
}

function showBounds(title,regions){
 const panel=document.getElementById('coordinateLimits'),layout=panel.querySelector('.axes');
 layout.replaceChildren();
 panel.hidden=!regions.some(r=>r.data);
 if(panel.hidden)return;
 panel.querySelector('summary').textContent='Space occupied · '+title;
 const tag=(parent,name,value='',cls='')=>{
  const element=document.createElement(name);
  if(cls)element.className=cls;
  element.textContent=value;parent.append(element);return element
 };
 for(const [axis,label]of [['x','X · Along the nozzle'],['y','Y · Downwind'],['z','Z · Out of plane']]){
  const low='min_'+axis+'_m',high='max_'+axis+'_m',span='span_'+axis+'_m';
  const valid=regions.filter(r=>r.data);
  const min=Math.min(0,...valid.map(r=>r.data[low])),max=Math.max(0,...valid.map(r=>r.data[high]));
  const percent=v=>100*v/(max-min||1)+'%';
  const side=tag(layout,'div','','axis');
  tag(side,'h3',label);
  const axisHeader=tag(side,'div','','lineup');
  tag(axisHeader,'span','Limits from exit (m)');tag(axisHeader,'span','Span (m)');
  for(const {name,color,data}of regions){
   const row=tag(side,'div','','coordinateRow');
   const item=tag(row,'div','','lineup');
   tag(item,'strong',name);
   if(!data){
    tag(item,'span','Withheld');continue
   }
   tag(item,'strong',num(data[span],5));
   const scale=tag(row,'div','','coordinateScale');
   scale.setAttribute('aria-hidden','true');
   const band=tag(scale,'div','','coordinateRange');
   band.style.left=percent(data[low]-min);
   band.style.width=percent(data[span]);
   band.style.backgroundColor=color;
   tag(scale,'div','','coordinateZero').style.left=percent(-min);
   // The enclosing chord calculation resolves each edge to 1e-8 radii.
   // Preserve the exact signed bound in the CSV and on hover.
   const edge=v=>v!==0&&Math.abs(v)<=5.e-9*data.maximum_diameter_m?'≈0':num(v,5);
   const interval=tag(row,'div',edge(data[low])+' to '+edge(data[high]),'interval');
   interval.title=String(data[low])+' to '+String(data[high])+' m'
  }
 }
}
