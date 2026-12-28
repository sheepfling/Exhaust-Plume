'use strict';
// Exercise the actual sizing controls and both downloads with a minimal DOM.
// The only external input is the inert JSON payload of the sizing guide.
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const source=name=>fs.readFileSync(path.join(__dirname,name),'utf8');
const payload=process.argv.includes('--stdin')?fs.readFileSync(0,'utf8'):
  source('../docs/coverage/overview.html').split('id="payload">')[1].split('</script>')[0];
const elements=new Map();
function element(){
  return {
    options:[],value:'',checked:false,add(o){this.options.push(o)},
    append(){},addEventListener(){},replaceChildren(){},querySelectorAll(){return []},
    createTBody:element,createTHead:element,insertRow:element,insertCell:element
  }
}
function field(id){
  if(!elements.has(id))elements.set(id,element());
  return elements.get(id)
}
field('payload').textContent=payload;
const document={getElementById:field,createElement:element,querySelector:element};
const programs=['bounds','sections','wind_drawing','axial_balance','wind_map'].map(k=>source('coverage_'+k+'.js'));
const program=source('pack_plume_overview.html').split('<script>')[1].split('</script>')[0].trim()
  .replace('/* ATLAS */','false').replace('/* DRAWING */',()=>programs.join('\n'));
assert(program.endsWith('\nlocate()'));
let exported;
const api=vm.runInNewContext(program.slice(0,-8)+`
  csv=saveRowsForCheck;
  ({mapRows,saveMap,windColumn,compareThree,presetMap,measure,axisWind,columns,standard,alternatives,
    headingVectors,bearingMatch,describeDirection,oppositionAngles})
`,{document,Option:function(text,value){Object.assign(this,{text,value})},window:element(),
    saveRowsForCheck:rows=>{exported=rows}});
const {axisWind,columns}=api;
// A wind from the tail can cancel exact vehicle motion. A numerical
// trace of crosswind here would offer a false turn to the user.
for(const angle of [0,90,180,270,360]){
  const [x,y,z,v]=api.headingVectors(30,angle,30);
  assert(x===(angle%360===0?30:angle===180?-30:0));
  assert(y===(angle===90?30:angle===270?-30:0));
  assert(z===0&&v===-30)
}
assert(api.headingVectors(60,120,30)[0]===-30);
assert(api.headingVectors(60,210,30)[1]===-30);
for(const args of [[-1,0,0],[5,-1,0],[50,361,0],[50,90,-1],[Infinity,60,0],[1,NaN,1]])assert.equal(api.headingVectors(...args),null);
assert(api.oppositionAngles(100,30).includes('107.46°'));
assert(api.oppositionAngles(25,30).includes('outruns'));
assert(api.oppositionAngles(30,30).includes('matches'));
let directionsChecked=0;
for(const [id,g] of Object.entries(axisWind.bearings.cases)){
  for(const [pair,series]of Object.entries(g.series)){
    const [vehicle,speed]=pair.split('/').map(Number);
    for(const [i,fields]of series.entries()){
      const angle=i*g.step;
      const info={id,method:g.model,cut:i%5};
      assert.equal(api.bearingMatch({...info,method:'other'},[speed,angle,vehicle]),null);
      assert.equal(api.bearingMatch(info,[speed,angle+.5,vehicle]),null);
      for(const theta of [angle,360-angle]){
        const a=api.bearingMatch(info,[speed,theta,vehicle]);
        assert.equal(a.forward,fields[0]);assert.equal(a.turn,fields[1]);
        const [x,y]=api.headingVectors(speed,theta,vehicle);
        assert.equal(!!a.turn,x+vehicle<0&&y!==0);
        for(const [j,result] of fields.entries()){
          if(j&&!result.fields)continue;
          const text=api.describeDirection(info,a,!!j);
          assert(!/NaN|undefined|Infinity|\[object/.test(text));
          assert.equal(text.includes('No dimensions'),!result.fields)
        }
      }
      directionsChecked++
    }
  }
}
if(!process.argv.includes('--stdin'))assert.equal(directionsChecked,3816);
assert(directionsChecked>0);
console.log(directionsChecked+' ground directions and their mirrors verified');
const median=a=>{
  a.sort((x,y)=>x-y);
  return (a[(a.length-1)>>1]+a[a.length>>1])/2
};
function read(row,key,cut){
  if(key==='status'||key==='complete_cells')return row.retained_cells;
  if(key==='shock_end_m')return row.pressure==='train'?row.shock_end_m:null;
  const at=k=>row.fields[cut][columns.indexOf(k)];
  if(key.startsWith('span_')){
    const suffix=key.slice(5);
    return at('max_'+suffix)-at('min_'+suffix)
  }
  const x=at(key);
  return key==='volume_mean_exhaust_fraction'?100*x:x
}
let maps=0,rows=0;
function inspect(speed,cross,cut,mode,detail,direction,filtered,pressure='standard'){
  const region=!['status','complete_cells','shock_end_m'].includes(detail);
  const change=direction.endsWith('-change');
  const index=['against','zero','with'].indexOf(direction.split('-')[0]);
  for(const [name,input]of Object.entries({axSpeed:speed,axAcross:cross,cut,axMode:mode,measure:detail,direction,mode:pressure})){
    field(name).value=String(input)
  }
  field('omit').checked=filtered;
  assert.equal(api.windColumn(),index);
  const points=api.mapRows();
  api.compareThree(points,detail,cut);
  field('tripleSave').onclick();
  const triples=exported;
  api.saveMap();
  const single=exported;
  assert.equal(points.length,441);
  assert.equal(triples.length,441);
  assert.equal(new Set(single.map(c=>c.setting)).size,441);
  maps++;
  for(let i=0;i<441;i++){
    const s=single[i],t=triples[i],id=s.setting;
    const alt=api.alternatives[id];
    const coupled=!!alt&&(pressure==='experimental'||(pressure==='combined'&&api.standard[id].fields[0].route==='bulk'));
    const g=coupled?axisWind.alternatives[id]:axisWind.cases[id];
    assert.equal(s.model,coupled?alt.model:'standard');
    assert.equal(t.model,s.model);
    assert.equal(points[i].alt,coupled);
    if(s.decision!=='exclude')assert.equal(points[i].text.endsWith('*'),coupled);
    assert.equal(t.setting,id);
    assert.equal(s.production_claim_allowed,false);
    assert.equal(t.production_claim_allowed,false);
    assert.equal(s.axial_mps,speed*(index-1));
    assert.equal(s.crosswind_mps,cross);
    if(!g){
      assert(api.standard[id].windows);
      assert.equal(s.decision,'open');
      assert.equal(s.value,null);
      assert.equal(t.omitted_because,'open expansion');
      continue
    }
    rows++;
    const series=cross?g.crossed:g.fields;
    const a=[-speed,0,speed].map(x=>series[axisWind.vectors.indexOf(x)]);
    const special=g.turns[axisWind.speeds.indexOf(speed)];
    const turned=!!(cross&&mode==='turn'&&special?.fields);
    if(turned)a[0]=special;
    const exclude=filtered&&a.some(v=>v.overexpanded||v.scale_caution||v.cold);
    const partial=v=>region?!v.final_length_m&&(!cut||v.through[cut]):
      v.pressure==='train'&&v.shock_end_m==null;
    const values=a.map(v=>read(v,detail,cut));
    const valid=!exclude&&!a.some(partial)&&values.every(Number.isFinite);
    assert.equal(s.input_sha256,a[index].input_sha256);
    assert.equal(s.reference_sha256,a[1].input_sha256);
    assert.equal(s.excluded,exclude);
    assert.equal(s.through_turn,index===0&&turned);
    const actual=values[index];
    const use=!exclude&&!partial(a[index])&&Number.isFinite(actual);
    const diff=use&&Number.isFinite(values[1])?actual-values[1]:null;
    assert.equal(s.value,change?diff:use?actual:null);
    assert.equal(s.absolute_value,use?actual:null);
    assert.equal(s.change,diff);
    assert.equal(s.retained_value,!exclude&&partial(a[index])?actual:null);
    assert.equal(t.through_all_three,valid);
    assert.equal(t.turn_used,turned);
    assert.equal(!t.omitted_because,valid);
    for(const [k,key]of ['against','no_axial','with'].entries()){
      assert.equal(t[key+'_input'],a[k].input_sha256);
      assert.equal(t[key],valid?values[k]:null);
      if(k!==1)assert.equal(t[key+'_minus_zero'],valid?values[k]-values[1]:null)
    }
  }
  return triples.filter(t=>t.through_all_three)
}
assert.deepEqual(Object.keys(api.alternatives).sort(),Object.keys(axisWind.alternatives).sort());
for(const pressure of ['experimental','combined']){
  const preset=api.presetMap(('mapwind/-25/50/2/end_m/turn/'+pressure).split('/'));
  assert.equal(preset[4],pressure);
  for(const [i,speed]of axisWind.speeds.entries()){
    inspect(speed,0,2,'cut','end_m','against',false,pressure);
    inspect(speed,0,0,'cut','status','against-change',false,pressure);
    inspect(speed,50,i,'turn','volume_mean_temperature_K','against-change',true,pressure);
    inspect(speed,50,0,'turn','shock_end_m','with-change',false,pressure)
  }
}
const preset=api.presetMap('mapwind/-25/50/0/end_m/turn/change/compare/filtered'.split('/'));
assert.equal(preset.slice(7).join('/'),'end_m/against-change/1/25/50/turn');
const key=(filtered,metric='end_m')=>inspect(25,0,2,'cut',metric,'against-change',filtered);
const shared=key(true);
assert.equal(key(false).length,254);
assert.equal(shared.length,43);
for(const [i,k]of ['against','no_axial','with','against_minus_zero','with_minus_zero'].entries()){
  assert(Math.abs(median(shared.map(p=>p[k]))-[29.4985,33.8845,37.9534,-4.3777,4.0599][i])<.00006)
}
assert.equal(inspect(25,50,0,'turn','end_m','against',false).length,357);
assert.equal(inspect(25,50,0,'turn','end_m','against',true).length,110);
assert.equal(inspect(25,50,0,'cut','end_m','against',false).length,0);
assert.equal(inspect(50,0,2,'cut','end_m','against',false).length,0);
const directions=['against','zero','with','with-change','against-change'];
for(const [i,k]of Object.keys(api.measure).entries()){
  inspect(axisWind.speeds[i%4],i%3?50:0,i%5,i%3===1?'cut':'turn',k,directions[i%5],!!(i%2))
}
for(const k of ['status','shock_end_m','complete_cells'])inspect(100,0,0,'cut',k,'against-change',false);
if(process.argv.includes('--all')){
  for(const u of axisWind.speeds)for(const [x,m]of [[0,'cut'],[50,'cut'],[50,'turn']]){
    for(const [i,measure]of Object.keys(api.measure).entries()){
      for(const [j,d]of directions.entries()){
        for(const variant of ['standard','combined','experimental']){
          inspect(u,x,(i+j)%5,m,measure,d,!!((i+j+u)%2),variant)
        }
      }
    }
  }
}
console.log(maps+' maps, '+rows+' three-way comparisons verified');
