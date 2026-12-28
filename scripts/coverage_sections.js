const sectionCache=new Map();
function sectionWords(blob,size){
 if(blob.startsWith('!')){
  const view=new DataView(Uint8Array.from(atob(blob.slice(1)),c=>c.charCodeAt(0)).buffer);
  if(view.byteLength!==8*size)throw Error('Incorrect double precision section length.');
  const values=new Float64Array(size);
  for(let i=0;i<size;i++)values[i]=view.getFloat64(i*8,true);
  return values
 }
 const compact=blob.startsWith('~'),view=new DataView(Uint8Array.from(atob(compact?blob.slice(1):blob),c=>c.charCodeAt(0)).buffer);
 const scratch=new DataView(new ArrayBuffer(4)),floats=new Float32Array(size);
 let bits=0,delta=0,low=2*size,wide=compact?low:3*size;
 if(wide>view.byteLength)throw Error('Truncated section data.');
 if(compact){
  for(let i=0;i<size;i++){
   const a=view.getUint16(2*i,true);
   if(a>=0xc000&&a<0xffff)wide++;
  }
 }
 for(let i=0;i<size;i++){
  if(compact){
   const prefix=view.getUint16(2*i,true);
   let code=prefix;
   if(prefix===0xffff){code=view.getUint32(wide,true);wide+=4}
   else if(prefix>=0xc000)code=(prefix-0xc000)*256+view.getUint8(low++);
   if(prefix===0xffff?code<0x3fff00:prefix>=0xc000&&code<0xc000)throw Error('Invalid compact section prefix.');
   delta=(delta+((code>>>1)^-(code&1)))>>>0;
  }else{
   delta=view.getUint16(3*i,true)+65536*view.getInt8(3*i+2);
   if(delta===-8388608){delta=view.getInt32(wide,true);wide+=4}
  }
  bits=(bits+delta)>>>0;scratch.setUint32(0,bits,true);
  floats[i]=scratch.getFloat32(0,true);
 }
 if(wide!==view.byteLength)throw Error('Invalid section data.');
 return floats
}
function disks(ref){
 const [slot,start,end]=ref,data=ref.source;
 let v=sectionCache.get(data);
 if(!v){
  const [count,spans,blob]=data;
  if(spans.length!==18||spans.some((n,i)=>!Number.isInteger(n)||n<0||n>count||((i%2)&&n<spans[i-1])))throw Error('Invalid section span.');
  const values=sectionWords(blob,spans.reduce((n,c,i)=>n+(i%2?c:-c),0));
  let offset=0;v=[];
  for(let j=0;j<9;j++){
   const col=j>3?v[j-1].slice():new values.constructor(count);
   const first=spans[2*j],n=spans[2*j+1]-first;
   col.set(values.subarray(offset,offset+n),first);
   offset+=n;v.push(col)
  }
  if(offset!==values.length)throw Error('Invalid section data.');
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
