const sectionCache=new Map();
function disks(ref){
 const [slot,start,end]=ref,data=ref.source;
 let v=sectionCache.get(data);
 if(!v){
  const [count,spans,blob]=data;
  const view=new DataView(Uint8Array.from(atob(blob),c=>c.charCodeAt(0)).buffer);
  const deltaSize=3*spans.reduce((n,c,i)=>n+(i%2?c:-c),0);
  const scratch=new DataView(new ArrayBuffer(4));
  let offset=0,wide=deltaSize,bits=0;v=[];
  for(let j=0;j<9;j++){
   const col=j>3?v[j-1].slice():new Float32Array(count);
   for(let i=spans[2*j];i<spans[2*j+1];i++,offset+=3){
    let delta=view.getUint16(offset,true)+65536*view.getInt8(offset+2);
    if(delta===-8388608){delta=view.getInt32(wide,true);wide+=4}
    bits=(bits+delta)>>>0;scratch.setUint32(0,bits,true);
    col[i]=scratch.getFloat32(0,true)
   }
   v.push(col)
  }
  if(offset!==deltaSize||wide!==view.byteLength)throw Error('Invalid section data.');
  if(sectionCache.size>=6)sectionCache.delete(sectionCache.keys().next().value);
  sectionCache.set(data,v)
 }
 const list=[];
 for(let i=start;i<=end;i++)list.push([v[0][i],v[1][i],v[2][i],v[3+slot][i]]);
 return list
}
function rims(ref){
 return disks(ref).map(([x,y,theta,r])=>{
  const dx=-r*Math.sin(theta),dy=r*Math.cos(theta);
  return [x+dx,y+dy,x-dx,y-dy]
 })
}
function edges(trace){return trace.map(p=>p.slice(0,2)).concat(trace.slice().reverse().map(p=>p.slice(2)))}
