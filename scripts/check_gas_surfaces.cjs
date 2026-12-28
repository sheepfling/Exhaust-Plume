#!/usr/bin/env node
// Check the actual GLB bytes exported from every offline gas selection.
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const zlib=require('node:zlib');
const surface=require('./coverage_surfaces.js');

// Pair directed edges independently of the meridian links. An unmatched edge
// indicates a hole. Repeated equal directions indicate nonmanifold geometry.
function closed(faces,n){
 const start=new Uint32Array(n+1);
 for(let i=0;i<faces.length;i++){
  const v=faces[i];if(v>=n)throw Error('Invalid vertex');
  start[v+1]++
 }
 for(let i=0;i<n;i++){
  if(!start[i+1])throw Error('Unused vertex');
  start[i+1]+=start[i]
 }
 const cursor=start.slice(),next=new Uint32Array(faces.length);
 for(let i=0;i<faces.length;i+=3){
  const a=faces[i],b=faces[i+1],c=faces[i+2];
  next[cursor[a]++]=b;next[cursor[b]++]=c;next[cursor[c]++]=a
 }
 for(let a=0;a<n;a++){
  for(let k=start[a];k<start[a+1];k++){
   const b=next[k];
   let count=0;
   for(let j=start[b];j<start[b+1];j++)if(next[j]===a)count++;
   if(count!==1)throw Error('A solid has an unpaired edge')
  }
 }
}
function check(bytes,digest,field,tags){
 const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
 const u=i=>view.getUint32(i,true);
 const length=u(12);
 assert.equal(u(0),0x46546c67);assert.equal(u(4),2);
 assert.equal(u(8),bytes.length);assert.equal(u(16),0x4e4f534a);
 assert.equal(u(20+length),bytes.length-28-length);assert.equal(u(24+length),0x004e4942);
 const doc=JSON.parse(new TextDecoder().decode(bytes.subarray(20,20+length)));
 const data=id=>{
  const a=doc.accessors[id],v=doc.bufferViews[a.bufferView],idx=a.componentType===5125;
  const T=idx?Uint32Array:Float32Array;
  assert.equal(a.type,idx?'SCALAR':'VEC3');assert.equal(v.byteLength,a.count*(idx?4:12));
  return new T(bytes.buffer,bytes.byteOffset+28+length+v.byteOffset,v.byteLength/4)
 };
 const meta=doc.scenes[0].extras;
 assert.equal(meta.source_digest_sha256,digest);
 assert.equal(meta.channel,field);assert.equal(meta.production_claim_allowed,false);
 assert.deepEqual(meta.gas_condition,tags.tag);
 assert.equal(doc.nodes.length,tags.count);
 assert.equal(doc.meshes.length,tags.count);
 assert.equal(meta.region_count,tags.count);
 assert.equal(meta.reaches_retained_edge,tags.atEdge);
 let peak=0,triangles=0,total=0;
 for(const [i,m] of doc.meshes.entries()){
  const p=m.primitives[0],a=data(p.attributes.POSITION),c=data(p.attributes.COLOR_0),ix=data(p.indices);
  assert.equal(a.length,c.length);
  assert.equal(m.extras.component,tags.first+i);
  assert.equal(m.extras.reaches_retained_edge,tags.atEdge&&m.extras.end_m===meta.selection.end_m);
  for(let j=0;j<a.length;j++)if(!Number.isFinite(a[j])||!(c[j]>=0&&c[j]<=1))throw Error('Invalid position or color');
  closed(ix,a.length/3);
  const v=surface.measure(a,ix);
  assert.ok(v>0);
  const difference=Math.abs(v/m.extras.volume_m3-1);
  assert.ok(difference<=.005);
  peak=Math.max(peak,difference);
  total+=m.extras.volume_m3;triangles+=ix.length/3
 }
 assert.ok(Math.abs(total/tags.volume-1)<1e-6);
 return {peak,triangles}
}
function readScript(file,digest){
 const prefix='window.plumeDiskAttach('+JSON.stringify(digest)+',';
 const source=fs.readFileSync(file,'utf8').trim();
 assert.ok(source.startsWith(prefix)&&source.endsWith(');'));
 return JSON.parse(source.slice(prefix.length,-2))
}
function measure(page,{colors=false,individual=false}={}){
 const source=fs.readFileSync(page,'utf8'),group=path.dirname(page);
 const data=JSON.parse(source.split('id="local-data">')[1].split('</script>')[0]);
 const embedded=JSON.parse(source.split('const embedded=')[1].split(';')[0]);
 const results={settings:0,fields:0,empty:0,volumes:0,meshes:0,triangles:0,peak:0,example:null};
 const seen=new Set();
 const column=data.columns.indexOf('volume_m3'),edge=data.columns.indexOf('reaches_edge');
 assert.ok(column>=0&&edge>=0);
 for(const [setting,models] of Object.entries(data.settings)){
  results.settings++;
  for(const [model,points] of Object.entries(models))for(const point of points){
   const id=point.input_digest_sha256;
   assert.match(id,/^[a-f0-9]{64}$/);assert.ok(!seen.has(id));seen.add(id);
   const blobs=embedded?embedded[id]:readScript(path.join(group,'surfaces',id+'.js'),id);
   results.fields++;
   let count=0;
   for(const [tag,[m,intervals,,parts]] of Object.entries(point.readings)){
    if(!intervals.length){assert.equal(blobs[tag],undefined);results.empty++;continue}
    const raw=zlib.inflateSync(Buffer.from(blobs[tag],'base64'));
    const x=surface.read(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.length),id,tag);
    assert.equal(x.scene.case_id,point.case_id);
    const {channel}=x.scene;
    const tags={tag,count:parts.length||1,volume:m[column],first:1,atEdge:m[edge]};
    for(const key of colors?surface.channels:[channel]){
     const result=check(surface.build(x,key),id,key,tags);
     if(key===channel){
      results.triangles+=result.triangles;
      if(result.peak>results.peak){
       results.peak=result.peak;
       results.example={setting,model,wind:point.wind,tag}
      }
     }
    }
    if(individual&&parts.length)for(let i=0;i<parts.length;i++){
     check(surface.build(x,channel,i+1,true),id,channel,{tag,count:1,volume:parts[i][column],first:i+1,atEdge:parts[i][edge]})
    }
    results.meshes+=tags.count;count++;results.volumes++
   }
   assert.equal(count,Object.keys(blobs).length)
  }
 }
 if(embedded)assert.equal(seen.size,Object.keys(embedded).length);
 return results
}
if(require.main===module){
 const [page,...flags]=process.argv.slice(2);
 if(!page||flags.some(x=>!['--colors','--individual'].includes(x)))throw Error('Provide index.html [--colors] [--individual]');
 console.log(JSON.stringify(measure(page,{colors:flags.includes('--colors'),individual:flags.includes('--individual')}),null,2))
}
module.exports={check,measure,closed};
