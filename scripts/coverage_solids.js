const tones=[[24,81,124],[20,152,153],[232,189,83],[180,69,21]];
function shade(f){
 const x=Math.max(0,Math.min(1,f))*(tones.length-1),i=Math.min(tones.length-2,Math.floor(x)),s=x-i;
 return tones[i].map((v,j)=>Math.round(v*(1-s)+tones[i+1][j]*s))
}
function solid(ref,segments=96,inside=null,half=false){
 const vertices=[],indices=[],spans=[];
 const outside=disks(ref),inner=inside?disks(inside):[];
 // An interrupted sweep may end while both radii are still positive.
 // In that case the two rings must end on the same disk.
 if(inside&&(ref.source!==inside.source||inside[1]!==ref[1]||
             (inner.at(-1)[3]!==0&&inside[2]!==ref[2])))
  throw Error('The inner wall must close on the axis or share the final section.');
 // A dilute layer can disappear in a compression and open again. Each
 // contiguous interval has its own closed mesh, even for a single shared
 // rim at the junction. No wall spans the unoccupied portion of a band.
 const ranges=[];
 let open=null;
 for(let i=0;i<outside.length;i++){
  const r=outside[i][3],ri=inner[i]?.[3]||0;
  if(ri>r)throw Error('Crossed gas surfaces.');
  if(r>ri&&open===null)open=Math.max(0,i-1);
  if(open!==null&&(r===ri||i===outside.length-1)){
   ranges.push([open,i]);open=null
  }
 }
 if(!ranges.length)throw Error('Empty solid.');
 // If the inner tip touches the center of the final outer cap, use two
 // closed halves. A single vertex there would have two disconnected fans.
 const contact=inside&&inside[2]===ref[2]&&inner.at(-1)[3]===0&&outside.at(-1)[3]>0;
 const cut=half||contact,n=cut?segments/2:segments;
 function vertex(x,y,z){vertices.push(x,y,z);return vertices.length/3-1}
 const ring=(x,y,t,r)=>{
  if(r===0)return [vertex(x,y,0)];
  const a=-r*Math.sin(t),b=r*Math.cos(t),points=[];
  for(let j=0;j<n+Number(cut);j++){
   const angle=2*Math.PI*Math.min(j,segments-j)/segments,c=Math.cos(angle);
   const z=j===segments/2?0:r*Math.sin(angle);
   points.push(vertex(x+c*a,y+c*b,j>segments/2?-z:z))
  }
  return points
 };
 function face(a,b,c,flip){
  if(a===b||a===c||b===c)return;
  if(flip)indices.push(a,c,b);else indices.push(a,b,c)
 }
 function wall(a,b,flip){
  for(let j=0;j<n;j++){
   const k=(j+1)%segments;
   const p=a[j%a.length],q=a[k%a.length],u=b[j%b.length],v=b[k%b.length];
   // Mirror the diagonal of each warped quad across the cut plane.
   if(j<segments/2){face(p,q,u,flip);face(u,q,v,flip)}
   else{face(p,q,v,flip);face(u,p,v,flip)}
  }
 }
 function cap(edge,center,flip){
  for(let j=0;j<n;j++)face(center,edge[j],edge[(j+1)%segments],flip)
 }
 function piece(start,end,section,cut){
  const begin=vertices.length,first=indices.length;
  let outerWall,innerWall;
  for(let i=start;i<=end;i++){
   const [x,y,t,r]=outside[i],b=ring(x,y,t,r),ri=inner[i]?.[3]||0;
   const d=ri===r?b:cut||i===start||i===end||i<inner.length?ring(x,y,t,ri):null;
   // Every partition of a cut disk uses the same concentric rings.
   // Otherwise float32 rounding of a tilted plane can give different
   // caps to the layer and to the collection of concentration bands.
   const extra=i===end&&i===outside.length-1&&ref.endRadii?
     ref.endRadii.filter(v=>v>ri&&v<r).map(v=>ring(x,y,t,v)):[];
   if(i>start){
    wall(outerWall,b,false);
    if(i<inner.length)wall(innerWall,d,true);
    if(cut){
     for(const j of [0,-1]){
      const a=outerWall.at(j),p=b.at(j),u=innerWall.at(j),v=d.at(j);
      face(a,p,u,j===-1);
      let edge=p;
      for(const row of extra){face(edge,row.at(j),u,j===-1);edge=row.at(j)}
      face(edge,v,u,j===-1)
     }
    }
   }
   if((i===start||i===end)&&b.length>1&&d!==b){
    let edge=b;
    for(const row of extra){wall(edge,row,i===start);edge=row}
    if(d.length===1)cap(edge,d[0],i===start);
    else wall(edge,d,i===start)
   }
   outerWall=b;innerWall=d
  }
  const bore=!cut&&inner[end]?.[3]>0;
  const segment={begin,limit:vertices.length,first,stop:indices.length,bore,section,side:cut?1:0,
   from:outside[start].slice(0,2),to:outside[end].slice(0,2)};
  spans.push(segment);
  if(!half&&cut){
   const {limit,stop}=segment,delta=(limit-begin)/3;
   for(let j=begin;j<limit;j+=3)vertex(vertices[j],vertices[j+1],-vertices[j+2]);
   for(let j=first;j<stop;j+=3)indices.push(indices[j]+delta,indices[j+2]+delta,indices[j+1]+delta);
   spans.push({...segment,begin:limit,limit:vertices.length,first:stop,stop:indices.length,side:-1})
  }
 }
 for(const [section,[a,b]] of ranges.entries())piece(a,b,section,cut);
 return [new Float32Array(vertices),new Uint32Array(indices),spans.length,spans]
}
function measuredSolid(ref,inside=null,half=false){
 const [p,indices,components,spans]=solid(ref,96,inside,half);
 // Each component has its own nearby reference to avoid cancellation.
 let volume=0;
 for(const span of spans){
  const o=span.begin;
  let six=0;
  for(let i=span.first;i<span.stop;i+=3){
   const a=3*indices[i],b=3*indices[i+1],c=3*indices[i+2];
   const x=p[b]-p[a],y=p[b+1]-p[a+1],z=p[b+2]-p[a+2];
   const u=p[c]-p[a],v=p[c+1]-p[a+1],w=p[c+2]-p[a+2];
   six+=(p[a]-p[o])*(y*w-z*v)+(p[a+1]-p[o+1])*(z*u-x*w)+(p[a+2]-p[o+2])*(x*v-y*u)
  }
  if(!(six>0))throw Error('The sampled solid is not oriented outward.');
  span.volume=six/6;volume+=span.volume
 }
 return {p,indices,volume,components,spans}
}
// Preserve the audited vertices at the reference size. One uniform glTF
// node scale keeps neighboring cell faces identical at a new diameter.
// All inventory, volume and position metadata is in physical SI units.
function regionGLB(extras,regions,half,scale=1){
 const cubic=scale**3;
 if(!regions.length||!(cubic>0&&Number.isFinite(cubic)))throw Error('Invalid mesh scale or empty partition.');
 const doc={asset:{version:'2.0',generator:'Radiant Plume'},scene:0,scenes:[{nodes:[],extras}],nodes:[],meshes:[],
  materials:[],accessors:[],bufferViews:[],buffers:[]};
 let length=0;
 const arrays=[];
 const linear=v=>v<=.04045*255?v/255/12.92:((v/255+.055)/1.055)**2.4;
 function append(array,position){
  const k=arrays.length;
  doc.bufferViews.push({buffer:0,byteOffset:length,byteLength:array.byteLength,target:position?34962:34963});
  const attrs={bufferView:k,count:array.length/(position?3:1),componentType:position?5126:5125,type:position?'VEC3':'SCALAR'};
  if(position){
   const low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];
   array.forEach((v,i)=>{low[i%3]=Math.min(low[i%3],v);high[i%3]=Math.max(high[i%3],v)});
   Object.assign(attrs,{min:low,max:high})
  }
  doc.accessors.push(attrs);arrays.push(array);length+=array.byteLength;return k
 }
 regions.forEach(({label,attrs,outer,inner,rgb},i)=>{
  const {p,indices:tri,volume,components,spans}=measuredSolid(outer,inner,half),name=extras.case_id+' · '+label;
  attrs.mesh_volume_m3=volume*cubic;
  attrs.closed_components=components;
  attrs.occupied_intervals=spans.at(-1).section+1;
  if(components>attrs.occupied_intervals)attrs.split='Two closed halves meet at z=0 where the inner tip touches the terminal cap.';
  attrs.mesh_relative_volume_difference=attrs.mesh_volume_m3*(half?2:1)/attrs.volume_m3-1;
  const mat={baseColorFactor:[...rgb.map(linear),1],metallicFactor:0,roughnessFactor:.86};
  doc.materials.push({name:label,pbrMetallicRoughness:mat});
  doc.scenes[0].nodes.push(i);const node={name,mesh:i};
  if(scale!==1)node.scale=[scale,scale,scale];
  doc.nodes.push(node);
  const primitives=[];
  for(const span of spans){
   const positions=p.subarray(span.begin,span.limit),offset=span.begin/3;
   const subset=tri.subarray(span.first,span.stop);
   const extras={interval:span.section+1,start_center_xy_m:span.from.map(x=>x*scale),end_center_xy_m:span.to.map(x=>x*scale),
    z_side:span.side,mesh_volume_m3:span.volume*cubic,through_bore:span.bore};
   primitives.push({attributes:{POSITION:append(positions,true)},indices:append(offset?subset.map(v=>v-offset):subset,false),material:i,extras})
  }
  doc.meshes.push({name,extras:attrs,primitives})
 });
 doc.buffers.push({byteLength:length});
 const encoded=new TextEncoder().encode(JSON.stringify(doc)),description=new Uint8Array(4*Math.ceil(encoded.length/4));
 description.fill(32);description.set(encoded);
 const header=new Uint32Array([0x46546c67,2,28+description.length+length,description.length,0x4e4f534a]);
 return new Blob([header,description,new Uint32Array([length,0x004e4942]),...arrays],{type:'model/gltf-binary'})
}
function encodeMesh(blob){
 return new Promise((resolve,reject)=>{
  const reader=new FileReader();
  reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(reader.error);
  reader.readAsDataURL(blob)
 })
}
