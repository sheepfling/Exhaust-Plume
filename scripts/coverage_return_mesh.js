function shell(f,cut,pal,half,D,meta,owners){
 // Expose each boundary of a retained annulus once. Neighbors share the
 // same face coordinates. Both cut surfaces meet exactly on the axis.
 const count=half?32:64;
 const toLinear=c=>Math.round(255*(c<=10?c/3294.6:((c/255+.055)/1.055)**2.4));
 const cos=range(count+1).map(k=>k%16===0?[1,0,-1,0,1][k/16]:Math.cos(Math.PI*k/32));
 const sin=range(count+1).map(k=>k%16===0?[0,1,0,-1,0][k/16]:Math.sin(Math.PI*k/32));
 const coords=[],rgb=[],min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];
 let tint,owner;
 function vertex(a){
  for(let j=0;j<3;j++){
   const v=Math.fround(a[j]*D);
   coords.push(v);
   min[j]=Math.min(min[j],v);
   max[j]=Math.max(max[j],v)
  }
  rgb.push(tint[0],tint[1],tint[2],255)
 }
 const p=(i,j,k)=>[f.x[i],f.r[j]*cos[k],f.r[j]*sin[k]];
 function quad(a,b,c,d,flip,axis=false){
  if(owners){owners.push(owner);if(!axis)owners.push(owner)}
  vertex(a);vertex(flip?c:b);vertex(flip?b:c);
  if(!axis){vertex(a);vertex(flip?d:c);vertex(flip?c:d)}
 }
 function disk(i,j,flip){
  for(let k=0;k<count;k++)quad(p(i,j,k),p(i,j+1,k),p(i,j+1,k+1),p(i,j,k+1),flip,j===0)
 }
 function tube(i,j,flip){
  for(let k=0;k<count;k++)quad(p(i,j,k),p(i,j,k+1),p(i+1,j,k+1),p(i+1,j,k),flip)
 }
 for(let i=0;i<f.nx;i++)for(let j=0;j<f.nr;j++)if(occupied(f,i,j,cut)){
  owner=i*f.nr+j;
  tint=pal.at(owner).map(toLinear);
  if(!occupied(f,i-1,j,cut))disk(i,j,true);
  if(!occupied(f,i+1,j,cut))disk(i+1,j,false);
  if(j&&!occupied(f,i,j-1,cut))tube(i,j,true);
  if(!occupied(f,i,j+1,cut))tube(i,j+1,false);
  if(half)for(const k of [0,count])quad(p(i,j,k),p(i+1,j,k),p(i+1,j+1,k),p(i,j+1,k),k===0)
 }
 if(!coords.length||!Number.isFinite(D)||D<=0)throw Error("No geometry at this scale");
 const positions=new Float32Array(coords),colors=new Uint8Array(rgb),size=positions.byteLength+colors.byteLength;
 const gltf={asset:{version:"2.0",generator:meshLabels.generator},extensionsUsed:["KHR_materials_unlit"],
  scene:0,scenes:[{nodes:[0]}],nodes:[{mesh:0,name:meshLabels.name}],
  meshes:[{name:half?"Half section":"Complete shell",primitives:[{attributes:{POSITION:0,COLOR_0:1},material:0,mode:4}],
   extras:{...meta,diameter_m:D,ring_segments:64,half,display_caps:true}}],
  materials:[{name:"Local cell colors",extensions:{KHR_materials_unlit:{}},pbrMetallicRoughness:{metallicFactor:0,roughnessFactor:1}}],
  buffers:[{byteLength:size}],bufferViews:[{buffer:0,byteOffset:0,byteLength:positions.byteLength,target:34962},{buffer:0,byteOffset:positions.byteLength,byteLength:colors.byteLength,target:34962}],
  accessors:[{bufferView:0,componentType:5126,count:coords.length/3,type:"VEC3",min,max},{bufferView:1,componentType:5121,normalized:true,count:coords.length/3,type:"VEC4"}]};
 const encoded=new TextEncoder().encode(JSON.stringify(gltf)),pad=(encoded.length+3)&~3;
 const bytes=new Uint8Array(28+pad+size),view=new DataView(bytes.buffer);
 const put=(i,v)=>view.setUint32(i,v,true);
 put(0,0x46546c67);put(4,2);put(8,bytes.length);put(12,pad);put(16,0x4e4f534a);
 bytes.fill(32,20,20+pad);bytes.set(encoded,20);put(20+pad,size);put(24+pad,0x004e4942);
 bytes.set(new Uint8Array(positions.buffer),28+pad);bytes.set(colors,28+pad+positions.byteLength);
 return bytes
}
// Read positions and linear colors from the same binary used for download.
// The side array identifies the fluid cell that contributed each face.
function surface(f,cut,pal,half,meta,D=1){
 const owners=[];
 const bytes=shell(f,cut,pal,half,D,meta,owners);
 const size=new DataView(bytes.buffer).getUint32(12,true),offset=28+size;
 const src=JSON.parse(new TextDecoder().decode(bytes.subarray(20,20+size)));
 const [a,b]=src.bufferViews,N=src.accessors[0].count;
 const xyz=new Float32Array(bytes.buffer,offset+a.byteOffset,a.byteLength/4);
 const color=new Uint8Array(bytes.buffer,offset+b.byteOffset,b.byteLength);
 if(N!==owners.length*3||xyz.length!==3*N||color.length!==4*N)throw Error("Incorrect face count");
 return {bytes,xyz,color,owners,half,rotated:new Float32Array(xyz.length)}
}
const home={yaw:-.47,pitch:-.48,zoom:1};
const camera={...home};
let model, frameBuffer, pending;
const gamma=range(513).map(i=>{
 const c=Math.min(1,i/408);
 return Math.round(255*(c<=.0031308?12.92*c:1.055*c**(1/2.4)-.055))
});
function renderView(){
 const flat=shape==="flat";
 $("plotFrame").hidden=!flat;$("crop").hidden=!flat;$("space").hidden=flat;
 for(const b of $("form").querySelectorAll("button"))b.setAttribute("aria-pressed",b.value===shape);
 if(flat){model=frameBuffer=null;return}
 const half=shape==="cut";
 if(!model||model.f!==flow||model.level!==level||model.mode!==mode||model.half!==half){
  model={...surface(flow,level,palette,half,metadata()),f:flow,level,mode}
 }
 text("meshInfo",(half?"Half":"Full")+" GLB · "+count(model.owners.length)+" triangles");
 $("legend").innerHTML=tags().replace(" →"," (+x)").replace(" ←"," (−x)")+'<span>Lit surface · Axes in nozzle frame</span>';
 text("probe",meshLabels.probe);
 paintSurface()
}
function paintSurface(){
 cancelAnimationFrame(pending);
 if(!model)return;
 const cv=$("orbit"),ctx=cv.getContext("2d",{alpha:false});
 const {width:w,height:h}=cv.getBoundingClientRect();
 const d=Math.min(2.5,Math.sqrt(1550000/(w*h)));
 const W=Math.round(w*d),H=Math.round(h*d);
 if(!W||!H)return;
 if(!frameBuffer||frameBuffer.W!==W||frameBuffer.H!==H){
  cv.width=W;cv.height=H;
  frameBuffer={W,H,layer:ctx.createImageData(W,H),depth:new Float32Array(W*H),ids:new Int32Array(W*H)}
 }
 const {layer,depth,ids}=frameBuffer,{xyz:p,color,rotated:q,owners}=model;
 const A=Math.cos(camera.yaw),B=Math.sin(camera.yaw),C=Math.cos(camera.pitch),E=Math.sin(camera.pitch);
 const pixels=layer.data;
 depth.fill(Infinity);ids.fill(-1);
 for(let k=0;k<pixels.length;k+=4){pixels[k]=244;pixels[k+1]=248;pixels[k+2]=248;pixels[k+3]=255}
 // Look toward positive z so the open half exposes the x,y plane.
 let x0=Infinity,y0=Infinity,x1=-Infinity,y1=-Infinity;
 for(let k=0;k<p.length;k+=3){
  const X=p[k],Y=p[k+1],Z=p[k+2],t=A*Z-B*X;
  const x=A*X+B*Z,y=E*t-C*Y;
  q[k]=x;q[k+1]=y;q[k+2]=C*t+E*Y;
  if(x<x0)x0=x;if(x>x1)x1=x;
  if(y<y0)y0=y;if(y>y1)y1=y
 }
 const scale=Math.min((W-40*d)/(x1-x0),(H-62*d)/(y1-y0))*camera.zoom;
 const u=W/2-(x1+x0)*scale/2,v=H/2-(y1+y0)*scale/2;
 for(let k=0;k<q.length;k+=3){q[k]=u+scale*q[k];q[k+1]=v+scale*q[k+1];q[k+2]*=scale}
 for(let k=0,t=0;k<q.length;k+=9,t++){
  const x=q[k],y=q[k+1],z=q[k+2];
  const ax=q[k+3]-x,ay=q[k+4]-y,az=q[k+5]-z,bx=q[k+6]-x,by=q[k+7]-y,bz=q[k+8]-z;
  const nz=ax*by-ay*bx;
  if(nz<1.e-6)continue;
  const l=Math.max(0,Math.ceil(Math.min(x,q[k+3],q[k+6])-.5)),r=Math.min(W-1,Math.floor(Math.max(x,q[k+3],q[k+6])-.5));
  const top=Math.max(0,Math.ceil(Math.min(y,q[k+4],q[k+7])-.5)),bottom=Math.min(H-1,Math.floor(Math.max(y,q[k+4],q[k+7])-.5));
  if(l>r||top>bottom)continue;
  const nx=ay*bz-az*by,ny=az*bx-ax*bz;
  const weight=.33+.85*Math.max(0,(.36*nx+.54*ny+.76*nz)/Math.hypot(nx,ny,nz));
  const channel=n=>gamma[Math.round(color[t*12+n]*1.6*weight)];
  const red=channel(0),green=channel(1),blue=channel(2);
  for(let j=top;j<=bottom;j++){
   let a=(l+.5-x)*by-(j+.5-y)*bx,b=(j+.5-y)*ax-(l+.5-x)*ay;
   for(let i=l;i<=r;i++,a+=by,b-=ay){
    if(a<0||b<0||a+b>nz)continue;
    const idx=j*W+i,dist=z+(a*az+b*bz)/nz;
    if(dist>=depth[idx])continue;
    ids[idx]=owners[t];depth[idx]=dist;
    const c=idx*4;
    pixels[c]=red;pixels[c+1]=green;pixels[c+2]=blue
   }
  }
 }
 ctx.putImageData(layer,0,0);
 ctx.save();ctx.scale(d,d);ctx.lineWidth=1.6;ctx.font="600 12px sans-serif";
 // Orientation and a projected length, always in diameter units.
 function guide(x,y,x1,y1,c){
  ctx.strokeStyle=c;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x1,y1);ctx.stroke()
 }
 for(const [x,y,s,c]of [[A,-E*B,"x","#7d3827"],[0,-C,"y","#17655c"],[B,E*A,"z","#284978"]]){
  const L=Math.hypot(x,y);
  if(L<.12)continue;
  guide(40,40,40+x*22,40+y*22,c);
  ctx.fillStyle=c;ctx.textAlign="center";
  ctx.fillText(s,40+x*(22+8/L),44+y*(22+8/L))
 }
 const length=nice(32*d/scale),edge=17+scale*length/d;
 const ink="#264a58";
 for(const x of [17,edge])guide(x,h-20,x,h-12,ink);
 guide(17,h-16,edge,h-16,ink);
 ctx.fillStyle=ink;ctx.textAlign="left";
 ctx.fillText(coord(length)+" D",edge+8,h-12);
 ctx.textAlign="right";ctx.fillText(meshLabels.medium+" · "+$("paint").selectedOptions[0].textContent,w-12,20);
 ctx.fillText(meshLabels.caption(),w-12,h-12);
 ctx.restore()
}
function orbitControls(){
 const cv=$("orbit");
 let drag;
 function probe(e){
  if(!frameBuffer)return;
  const box=cv.getBoundingClientRect(),{W,H,ids}=frameBuffer;
  const x=Math.floor(W*(e.clientX-box.left)/box.width),y=Math.floor(H*(e.clientY-box.top)/box.height);
  if(x<0||x>=W||y<0||y>=H)return;
  const n=ids[x+W*y];
  if(n<0){text("probe","Point at a colored surface to inspect a ring.");return}
  const f=flow,i=Math.floor(n/f.nr),j=n%f.nr;
  describe((f.x[i]+f.x[i+1])/2,(f.r[j]+f.r[j+1])/2)
 }
 function move(dx=0,dy=0,gain=1){
  camera.yaw+=dx;camera.pitch+=dy;
  camera.zoom=Math.max(.35,Math.min(7,camera.zoom*gain));
  cancelAnimationFrame(pending);pending=requestAnimationFrame(paintSurface)
 }
 const zoom=inward=>move(0,0,inward?1.25:.8);
 function reset(){Object.assign(camera,home);paintSurface()}
 $("form").onclick=e=>{
  const b=e.target.closest("button");
  if(!b||b.value===shape)return;
  shape=b.value;draw()
 };
 cv.onpointerdown=e=>{
  if(!e.isPrimary)return;
  cv.setPointerCapture(e.pointerId);
  drag=e;probe(e)
 };
 cv.onpointermove=e=>{
  if(!e.isPrimary)return;
  if(!drag){probe(e);return}
  move((drag.clientX-e.clientX)*.009,(drag.clientY-e.clientY)*.009);
  drag=e
 };
 cv.onpointerup=e=>{if(e.isPrimary){drag=null;paintSurface();probe(e)}};
 cv.onlostpointercapture=cv.onpointercancel=e=>{if(e.isPrimary)drag=null};
 cv.ondblclick=reset;
 cv.onkeydown=e=>{
  const fn={ArrowLeft:()=>move(.15),ArrowRight:()=>move(-.15),ArrowUp:()=>move(0,.15),ArrowDown:()=>move(0,-.15),
            "+":()=>zoom(true),"=":()=>zoom(true),"-":()=>zoom(false),Home:reset}[e.key];
  if(typeof fn==="function"){e.preventDefault();fn()}
 };
 $("reset").onclick=reset;$("plus").onclick=()=>zoom(true);$("minus").onclick=()=>zoom(false);
 $("image").onclick=()=>{paintSurface();cv.toBlob(blob=>save("-"+shape+".png",blob,"image/png"),"image/png")}
}
