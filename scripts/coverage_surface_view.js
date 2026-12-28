// The card above owns the active nozzle, wind, pressure treatment and condition.
// Load one surface set at a time, including when opened directly from disk.
(()=>{
 const viewer=/* GAS_VIEWER */;
 const embedded=/* EMBEDDED_FIELDS */;
 const frame=$('gasViewport'),dialog=$('surfaceDialog'),trigger=$('inspectGas'),color=$('surfaceColor');
 const wait=$('surfaceStatus'),download=$('gasGLB'),html=$('gasPage');
 let request=0,reader=null,chosen=null;
 const pending=new Map();
 window.plumeDiskAttach=(id,payload)=>pending.get(id)?.(payload);
 function fieldData(id){
  if(!/^[0-9a-f]{64}$/.test(id))throw Error('Invalid gas source.');
  if(embedded)return embedded[id];
  return new Promise((resolve,reject)=>{
   const node=document.createElement('script');
   node.src='surfaces/'+id+'.js';
   let value;
   pending.set(id,parts=>{if(document.currentScript===node)value=parts});
   node.onload=node.onerror=()=>{
    pending.delete(id);node.remove();
    if(value)resolve(value);
    else reject(Error('Keep the surfaces folder beside this page. Extract the entire archive before opening it.'))
   };
   document.head.append(node)
  })
 }
 function clear(){
  reader=null;
  frame.hidden=true;frame.removeAttribute('srcdoc');
  download.disabled=html.disabled=true;
  download.onclick=html.onclick=null;
 }
 function encode(bytes){
  let out='';
  for(let j=0;j<bytes.length;j+=24576)out+=btoa(String.fromCharCode(...bytes.subarray(j,j+24576)));
  return out
 }
 async function open(tag,point){
  const i=++request;
  clear();color.disabled=true;
  wait.hidden=false;wait.textContent='Reading gas volumes…';
  try{
   const source=point.input_digest_sha256;
   const files=await fieldData(source);
   if(request!==i)return;
   if(!files?.[tag])throw Error('No gas volumes are stored for this condition.');
   const raw=Uint8Array.from(atob(files[tag]),s=>s.charCodeAt(0));
   const stream=new Blob([raw]).stream().pipeThrough(new DecompressionStream('deflate'));
   const buffer=await new Response(stream).arrayBuffer();
   if(request!==i)return;
   reader=PlumeSurfaces.read(buffer,source,tag);
   const {scene}=reader;
   const measured=stats(point,tag);
   if(scene.case_id!==point.case_id||scene.region_count!==count(point,tag)||
      !(Math.abs(scene.selection.volume_m3/measured.volume_m3-1)<1e-6))throw Error('The volume differs from the gas selection.');
   // The controls accompany the standalone GLB and the saved page.
   Object.assign(scene,{pressure_model:chosen.model,temperature_caution:point.low_temperature_caution,
    scale_caution:point.uniform_atmosphere_caution,pressure_trials:[point.decay_minimum_cells,
     point.decay_maximum_cells,point.decay_earliest_m,point.decay_latest_m]});
   put('surfaceColor',PlumeSurfaces.channels.map(k=>[k,names[k]]),scene.channel);
   color.disabled=false;
   drawMesh()
  }catch(err){if(request===i)wait.textContent=err.message}
 }
 function drawMesh(){
  const i=++request;
  const key=color.value;
  wait.hidden=false;wait.textContent='Revolving the pocket boundaries…';
  download.disabled=html.disabled=true;download.onclick=html.onclick=null;
  frame.hidden=true;
  requestAnimationFrame(()=>requestAnimationFrame(()=>{
   if(request!==i||!reader)return;
   try{
    const {filename,part}=chosen;
    const glb=PlumeSurfaces.build(reader,key,part,part>0);
    const source=viewer.replace('/* REGION_SOLIDS */',()=>JSON.stringify([encode(glb)]));
    const name=filename+'-'+key;
    download.onclick=()=>save(glb,'model/gltf-binary',name+'.glb');
    html.onclick=()=>save(source,'text/html',name+'.html');
    frame.onload=()=>{
     if(request!==i||!frame.contentDocument?.getElementById('view'))return;
     wait.hidden=true
    };
    // The viewer sizes its canvas on load, so give it a visible frame.
    frame.hidden=false;frame.srcdoc=source;
    download.disabled=html.disabled=false
   }catch(err){wait.textContent=err.message}
  }))
 }
 function close(){
  request++;clear();chosen=null;
  if(dialog.open)dialog.close()
 }
 $('closeSurface').onclick=close;
 dialog.addEventListener('cancel',close);
 color.onchange=drawMesh;
 window.plumeGasMenu=(point,s,filename)=>{
  if(dialog.open)close();
  const n=count(point,s.tag);
  trigger.disabled=!n;
  trigger.textContent=s.part?'Inspect pocket in 3D':'Inspect in 3D';
  trigger.onclick=n?()=>{
   chosen={...s,filename};
   set('surfaceTitle',nozzle(s.d)+' · '+airName(s.a)+' · '+speedNames[s.wind]);
   set('surfaceNotes',cuts[s.tag]+' · '+modelNames[s.model]+' · '+
    (s.part?'Pocket '+s.part+' of '+n:n===1?'One gas volume':n+' gas pockets')+
    '. Surface colors use local samples. Measurements use the original annuli.'+
    (point.route==='free'?' Open expansion window. No finite plume end.':'')+
    (point.low_temperature_caution?' Some modeled gas falls below 100 K.':'')+
    (point.uniform_atmosphere_caution?' Uniform atmosphere assumed over a long path.':''));
   dialog.showModal();
   open(s.tag,point)
  }:null
 };
})();
