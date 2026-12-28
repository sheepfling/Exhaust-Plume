let viewVersion=0,files3d=null;
function release3d(){
 ++viewVersion;
 $('volume3d').hidden=true;
 $('volume3d').removeAttribute('srcdoc');
 files3d=null;
 $('page3d').disabled=$('save3d').disabled=true
}
async function update3d(){
 release3d();
 const version=viewVersion;
 const flow=+$('flow3d').value,kind=$('kind3d').value,channel=$('color3d').value;
 $('wait3d').hidden=false;
 put('wait3d','Preparing regions…');
 try{
  const ready=windMeshes({levels,keys,names},group.input,active.map(v=>v.obj),flow,cut,kind,channel);
  const encoded=await Promise.all(ready.map(encodeMesh));
  if(version!==viewVersion||!$('view3d').open)return;
  const html=viewSource.replace('/* REGION_SOLIDS */',JSON.stringify(encoded));
  const limit=kind==='exhaust-bands'&&cut?'-min'+levels[cut]:'';
  files3d={html,glb:ready[0],base:root()+'-axial-'+active[flow].w+limit+'-'+kind+'-'+channel};
  $('volume3d').srcdoc=html;
  $('volume3d').hidden=false;
  $('wait3d').hidden=true;
  $('page3d').disabled=$('save3d').disabled=false
 }catch(e){
  if(version===viewVersion)put('wait3d','Unable to draw this selection. '+e.message)
 }
}
function inspect3d(){
 list('flow3d',group.reference?[[0,'Still air · calculation window']]:
   active.map((q,i)=>[i,labels[i]+' · '+signed(q.w)+' m/s'+(across?' axial · '+across+' across':'')]));
 $('flow3d').value=$('focus').value;
 const kinds=group.reference?[['core-and-layer',group.reference.route==='free'?'Expansion window':'Core and layer']]:
   [['exhaust-bands',cut?cuts[cut]:'All exhaust bands'],['core-and-layer','Core and layer']];
 if(active[0].row.pressure==='train'||group.reference?.reference_cells)kinds.push(['pressure-cells','Pressure cells only']);
 list('kind3d',kinds);
 $('view3d').showModal();
 update3d()
}
list('color3d',windChannels);
for(const id of ['flow3d','kind3d','color3d'])$(id).onchange=update3d;
$('inspect').onclick=$('show3d').onclick=inspect3d;
$('save3d').onclick=()=>{if(files3d)emit('model/gltf-binary',files3d.glb,files3d.base+'.glb')};
$('page3d').onclick=()=>{if(files3d)emit('text/html;charset=utf-8',files3d.html,files3d.base+'.html')};
$('close3d').onclick=()=>$('view3d').close();
$('view3d').onclose=release3d;
