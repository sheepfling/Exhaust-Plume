// The oriented meridian is stored once. Every ring is a disk in the
// local normal plane, including at the halfway cuts of a curved plume.
'use strict';
const PlumeSurfaces=(()=>{
 const segments=48;
 const channels=['temperature_K','pressure_Pa','density_kgpm3','mach','speed_mps','exhaust_fraction'];
 const cos=Float64Array.from({length:segments},(_,i)=>Math.cos(i*(2*Math.PI/segments)));
 const sin=Float64Array.from({length:segments},(_,i)=>Math.sin(i*(2*Math.PI/segments)));
 const warm=[[25,33,82],[33,92,149],[19,151,151],[123,205,137],[252,215,90],[223,76,37]];
 const cool=[[26,56,129],[51,141,189],[211,237,234],[248,164,69],[173,43,28]];
 function read(buffer,source,tag){
  const v=new DataView(buffer);
  if(v.getUint32(0,true)!==0x4c4c4157)throw Error('Invalid gas surface header.');
  const h=v.getUint32(4,true);
  const {scene,parts}=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,8,h)));
  const n=parts.reduce((a,p)=>a+p.rings,0);
  if(scene.surface_format!=='local-surfaces-v1'||scene.ring_segments!==segments||
     scene.source_digest_sha256!==source||scene.gas_condition!==tag||scene.production_claim_allowed!==false||
     scene.region_count!==parts.length||!parts.length||scene.color_channels.join()!==channels.join()||
     8+h+n*92!==buffer.byteLength)throw Error('The stored surfaces do not match this selection.');
  let cursor=8+h,indices=cursor+88*n;
  const chunks=parts.map((part,i)=>{
   const q=part.rings;
   if(part.component!==i+1||!(part.volume_m3>0)||!Number.isInteger(q)||q<3)throw Error('Invalid pocket.');
   const cols=Array.from({length:11},()=>{const out=new Float64Array(buffer,cursor,q);cursor+=q*8;return out});
   const links=new Uint32Array(buffer,indices,q);
   indices+=4*q;
   return {cols,links,part}
  });
  return {scene,chunks}
 }
 function colorMap(key,limits,pa){
  const [lo,hi]=limits;
  const pressure=key==='pressure_Pa'&&pa>0;
  const log=!pressure&&['pressure_Pa','density_kgpm3','exhaust_fraction'].includes(key)&&lo>0;
  const palette=pressure?cool:warm;
  const scale=log?Math.log(hi/lo):hi-lo;
  const left=pressure?Math.max(.01,Math.asinh((1-lo/pa)*100)):1;
  const right=pressure?Math.max(.01,Math.asinh((hi/pa-1)*100)):1;
  return value=>{
   let f=.5;
   if(pressure){
    const delta=Math.asinh((value/pa-1)*100);
    f=.5*(1+delta/(delta<0?left:right))
   }else if(hi!==lo)f=(log?Math.log(value/lo):value-lo)/scale;
   if(!Number.isFinite(f))throw Error('Invalid boundary color.');
   f=Math.max(0,Math.min(1,f))*(palette.length-1);
   const j=Math.min(palette.length-2,Math.floor(f));
   return palette[j].map((v,i)=>{
    const u=(v+(palette[j+1][i]-v)*(f-j))/255;
    return u<=.04045?u/12.92:((u+.055)/1.055)**2.4
   })
  }
 }
 function solid(chunk,key,paint){
  const {cols,links,part}=chunk,[x,y,u,v,r]=cols,gas=cols[5+channels.indexOf(key)];
  const offsets=new Int32Array(links.length),use=new Uint8Array(links.length);
  let points=0,n=0;
  for(let i=0;i<links.length;i++){
   const j=links[i];
   if(j>=links.length||use[j]||!(r[i]>=0)||!Number.isFinite(x[i]+y[i]+r[i])||
      !(Math.abs(Math.hypot(u[i],v[i])-1)<1e-10))throw Error('Invalid boundary loop.');
   use[j]=1;
   if(r[i])n+=6*segments;
  }
  // A tip is one vertex. An interior axis segment has no exposed triangles.
  use.fill(0);
  for(let i=0;i<links.length;i++)if(r[i]||r[links[i]])use[i]=use[links[i]]=1;
  for(let i=0;i<links.length;i++){
   offsets[i]=points;
   if(use[i])points+=r[i]?segments:1
  }
  const pos=new Float32Array(3*points),colors=new Float32Array(3*points),indices=new Uint32Array(n);
  let at=0;
  for(let i=0;i<links.length;i++){
   if(!use[i])continue;
   const color=paint(gas[i]),start=offsets[i],j=links[i],end=offsets[j],q=r[i]?segments:1;
   for(let z=0;z<q;z++){
    const k=(start+z)*3;
    pos[k]=x[i]+r[i]*(u[i]*cos[z]);
    pos[k+1]=y[i]+r[i]*(v[i]*cos[z]);
    pos[k+2]=r[i]*sin[z];
    colors[k]=color[0];colors[k+1]=color[1];colors[k+2]=color[2]
   }
   if(!r[i]&&!r[j])continue;
   for(let z=0;z<segments;z++){
    const d=z+1===segments?0:z+1;
    const b=start+(r[i]?d:0),c=end+(r[j]?z:0);
    if(r[i]){indices[at++]=start+z;indices[at++]=b;indices[at++]=c}
    if(r[j]){indices[at++]=b;indices[at++]=end+d;indices[at++]=c}
   }
  }
  if(!n||at!==n)throw Error('Missing triangles in a gas surface.');
  const volume=measure(pos,indices);
  if(!(Math.abs(volume/part.volume_m3-1)<=.005&&Math.abs(volume/part.mesh_volume_m3-1)<1.e-6)){
   throw Error('Mesh volume does not reproduce the gas inventory.')
  }
  return {pos,colors,indices,volume}
 }
 function measure(p,index){
  let sum=0;
  for(let i=0;i<index.length;i+=3){
   const a=3*index[i],b=3*index[i+1],c=3*index[i+2];
   const bx=p[b]-p[a],by=p[b+1]-p[a+1],bz=p[b+2]-p[a+2];
   const cx=p[c]-p[a],cy=p[c+1]-p[a+1],cz=p[c+2]-p[a+2];
   const x=by*cz-bz*cy,y=bz*cx-bx*cz,z=bx*cy-by*cx;
   if(x===0&&y===0&&z===0)throw Error('Float32 cannot resolve this boundary.');
   sum+=x*(p[a]-p[0])+y*(p[a+1]-p[1])+z*(p[a+2]-p[2])
  }
  return sum/6
 }
 function build({scene,chunks},key=scene.channel,focus=0,only=false){
  if(!channels.includes(key))throw Error('Unknown gas channel.');
  const items=only?chunks.filter(c=>c.part.component===focus):chunks;
  if(!items.length)throw Error('Unknown gas pocket.');
  const limits=scene.selection.fields[key],range=[limits[0],limits[2]];
  const paint=colorMap(key,range,scene.ambient_pressure_Pa);
  const meta={...scene,channel:key,range,region_count:items.length};
  const atEdge=part=>scene.reaches_retained_edge&&part.end_m===scene.selection.end_m;
  if(focus)meta.initial_region='pocket-'+focus;
  if(only){
   meta.full_selection=scene.selection;
   meta.selection=items[0].part;
   meta.reaches_retained_edge=atEdge(meta.selection);
   meta.selected_component=focus
  }
  const doc={asset:{version:'2.0',generator:'Exhaust-Plume'},scene:0,scenes:[{nodes:[],extras:meta}],
   nodes:[],meshes:[],accessors:[],bufferViews:[],buffers:[],
   materials:[{pbrMetallicRoughness:{metallicFactor:0,roughnessFactor:.86}}]};
  const arrays=[];
  let length=0;
  function append(a,position=false){
   const i=arrays.length,idx=a instanceof Uint32Array;
   const accessor={bufferView:i,count:idx?a.length:a.length/3,componentType:idx?5125:5126,type:idx?'SCALAR':'VEC3'};
   if(position){
    const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];
    for(let j=0;j<a.length;j++){
     const k=j%3;min[k]=Math.min(min[k],a[j]);max[k]=Math.max(max[k],a[j])
    }
    Object.assign(accessor,{min,max})
   }
   doc.bufferViews.push({buffer:0,byteOffset:length,byteLength:a.byteLength,target:idx?34963:34962});
   doc.accessors.push(accessor);length+=a.byteLength;arrays.push(a);return i
  }
  let inventory=0;
  for(const item of items){
   const {pos,colors,indices,volume}=solid(item,key,paint);
   const name='Gas pocket '+String(item.part.component).padStart(2,'0');
   inventory+=item.part.volume_m3;
   const attributes={POSITION:append(pos,true),COLOR_0:append(colors)};
   const primitives=[{attributes,indices:append(indices),material:0}];
   doc.scenes[0].nodes.push(doc.nodes.length);
   doc.nodes.push({name,mesh:doc.meshes.length});
   doc.meshes.push({name,primitives,extras:{...item.part,channel:key,range,mesh_volume_m3:volume,reaches_retained_edge:atEdge(item.part),
    units:'m',case_id:meta.case_id,source_digest_sha256:meta.source_digest_sha256,production_claim_allowed:false}})
  }
  if(!(Math.abs(inventory/meta.selection.volume_m3-1)<1e-8))throw Error('Missing gas volume.');
  doc.buffers.push({byteLength:length});
  const json=new TextEncoder().encode(JSON.stringify(doc));
  const padded=4*Math.ceil(json.byteLength/4),size=28+padded+length;
  const data=new Uint8Array(size);
  new Uint32Array(data.buffer,0,5).set([0x46546c67,2,size,padded,0x4e4f534a]);
  data.fill(32,20,20+padded);data.set(json,20);
  new Uint32Array(data.buffer,20+padded,2).set([length,0x004e4942]);
  let offset=28+padded;
  for(const a of arrays){
   data.set(new Uint8Array(a.buffer,a.byteOffset,a.byteLength),offset);
   offset+=a.byteLength
  }
  if(offset!==size)throw Error('Invalid binary glTF size.');
  return data
 }
 return {read,build,measure,channels,colorMap}
})();
if(typeof module!=='undefined'&&module.exports)module.exports=PlumeSurfaces;
