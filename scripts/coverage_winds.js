const $=id=>document.getElementById(id),t=(id,value)=>$(id).textContent=value;
const C=JSON.parse($('paired-data').textContent);
const num=(v,n=4)=>!Number.isFinite(v)?'—':v===0?'0':Math.abs(v)<.001||Math.abs(v)>=1e6?v.toExponential(n-1):v.toLocaleString('en-US',{maximumSignificantDigits:n});
const distance=v=>Number.isFinite(v)?num(v)+' m':'—';
const pressure=v=>v>=1e6?num(v/1e6,5)+' MPa':v>=1000?num(v/1000,5)+' kPa':num(v)+' Pa';
const pct=v=>num(100*v,3)+'%';
const label=i=>i?'≥ '+pct(C.levels[i]):'Whole';
const text=(parent,tag,value,cls='')=>{
 const node=document.createElement(tag);node.textContent=value;node.className=cls;parent.append(node);return node
};
function mark(parent,tag,attrs,content){
 const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
 for(const [k,v]of Object.entries(attrs))node.setAttribute(k,v);
 if(content!==undefined)node.textContent=content;
 parent.append(node);return node
}
function grid(id,labels,rows){
 const table=$(id);table.replaceChildren();
 const head=table.createTHead().insertRow();
 for(const name of labels)text(head,'th',name).scope='col';
 const body=table.createTBody();
 for(const [i,line] of rows.entries()){
  const tr=body.insertRow();
  if(i===0)tr.className='marked';
  for(const [j,value] of line.entries()){
   const cell=text(tr,j?'td':'th',value??'—');if(!j)cell.scope='row'
  }
 }
}

function download(value,type,ext,file=prefix()){
 const url=URL.createObjectURL(new Blob([value],{type})),a=document.createElement('a');
 a.href=url;a.download=file+ext;document.body.append(a);a.click();a.remove();
 setTimeout(()=>URL.revokeObjectURL(url),3000)
}

let meshToken=0;
function clearView(){
 $('scene').hidden=true;$('scene').removeAttribute('srcdoc');
 for(const id of ['glb','half','saveView']){$(id).disabled=true;$(id).onclick=null}
}
async function inspect(){
 const serial=++meshToken;
 clearView();
 $('wait').hidden=false;t('wait','Building the selected gas regions…');
 const speed=C.coflow?$('viewWind').value:+$('viewWind').value,mode=$('sliceMode').value,paint=$('sliceGas').value;
 try{
  const parts=pairedMeshes(C,profiles,level,mode,paint,speed,1,false,0);
  const files=await Promise.all(parts.map(encodeMesh));
  if(serial!==meshToken||!$('view').open)return;
  const page=regionView.replace('/* REGION_SOLIDS */',JSON.stringify(files));
  const source=C.coflow?'plume-'+speed+(open?'-rho'+profiles[0].c.window.target:''):'direct-'+study.source.case_id+'-'+speed+'mps';
  const file=source+'-'+mode+(mode==='exhaust-bands'?'-'+C.levels[level]:'')+'-'+paint;
  $('scene').srcdoc=page;
  $('scene').hidden=false;$('wait').hidden=true;
  $('glb').onclick=()=>download(parts[0],'model/gltf-binary','.glb',file);
  $('half').onclick=()=>download(parts[1],'model/gltf-binary','-cutaway.glb',file);
  $('saveView').onclick=()=>download(page,'text/html;charset=utf-8','-3d.html',file);
  for(const id of ['glb','half','saveView'])$(id).disabled=false
 }catch(error){
  if(serial===meshToken)t('wait','Unable to draw the geometry. '+error.message)
 }
}
$('inspect').onclick=()=>{
 const menu=$('viewWind');menu.replaceChildren();
 for(const {c} of profiles){
  const label=C.coflow?c.wind_label:windName(c.crosswind_mps);
  menu.add(new Option(label,C.coflow?c.case_id:String(c.crosswind_mps)))
 }
 menu.selectedIndex=menu.options.length-1;
 $('view').showModal();inspect()
};
$('viewWind').onchange=inspect;
$('close').onclick=()=>$('view').close();
$('view').onclose=()=>{++meshToken;clearView()};
