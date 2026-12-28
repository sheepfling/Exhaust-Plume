// Compare continuous straight winds with every sampled field, including
// interrupted pressure trains. Run only the local code, never a saved page.
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {createHash}=require('node:crypto');
const folder=path.join(__dirname,'..','docs','coverage');
const {inflateSync}=require('node:zlib');
const source=['axial_balance','sections'].map(id=>
  fs.readFileSync(path.join(__dirname,'coverage_'+id+'.js'),'utf8').trimEnd());
const [straightBalance,disks]=Function("'use strict';\n"+source.join('\n')+'\nreturn [straightBalance,disks];')();
const digest=v=>createHash('sha256').update(v).digest('hex');
const data=page=>JSON.parse(page.split('id="payload">')[1].split('</script>',1)[0]);
const relative=(a,b)=>Math.abs(a/b-1);
const peak=(r,k,z,limit)=>{
  assert(Number.isFinite(z)&&z>=0&&z<=limit,k+' error '+z+' exceeds '+limit);
  r[k]=Math.max(r[k]||0,z)
};

// Independently integrate mass-coordinate samples over a pure plateau
// and a linear concentration ramp. Compare the integral with the gas
// fluxes and area recovered by the same radius probe as the reader uses.
function fluxes(r,g,a,x){
  const b=a.imported(x),s=a.section(x);
  const {impulse_mps:j,cp_JkgK:cp,mass_flow_kgps:mass}=g.balance;
  const input=g.input,rim=input.profile.rim_fraction;
  const p=input.ambient_pressure_Pa,d=input.ambient_temperature_K,t0=input.total_temperature_K;
  const ramp=Math.min(1,2*b/((1+b)*(1-rim)));
  const top=Math.min(1,2/((1+rim)*(1+b)));
  const R=s.diameter(0)/2;
  assert.equal(s.atRadius(-1),null);
  assert.equal(s.atRadius(2*R),null);
  assert.equal(s.atRadius(0).fraction,s.peak);
  assert.equal(s.atRadius(R).fraction,s.edge);
  let area=0,exhaust=0,momentum=0,energy=0;
  function sum(f,share){
    const radius=s.diameter(f)/2;
    const t=s.atRadius(radius);
    assert(t.temperature>0&&t.density>0&&t.velocity>0&&t.mach>0&&t.pressure===p);
    peak(r,'max_fraction_error',Math.abs(t.fraction-f),1e-10);
    peak(r,'max_mach_error',relative(t.mach,t.velocity/Math.sqrt(input.gas.gamma*p/t.density)),1e-10);
    const w=share*(1+b);
    area+=mass*w/(t.density*t.velocity);
    exhaust+=w*t.fraction;
    momentum+=w*t.velocity;
    energy+=w*(cp*t.temperature+.5*t.velocity*t.velocity);
    r.probes++
  }
  if(ramp<1)sum(1,1-ramp);
  // Four-point quadrature in 16 intervals, clustered towards the rim.
  const nodes=[-.8611363115940526,-.3399810435848563,.3399810435848563,.8611363115940526];
  const weights=[.3478548451374539,.6521451548625461,.6521451548625461,.3478548451374539];
  if(ramp)for(let i=0;i<16;i++){
    const lo=rim**(1-i/16),hi=rim**(1-(i+1)/16);
    for(const [k,w]of weights.entries()){
      sum(.5*(lo+hi+(hi-lo)*nodes[k])*top,.5*ramp*(hi-lo)*w/(1-rim))
    }
  }
  peak(r,'max_area_error',relative(area,Math.PI*R*R),1e-8);
  peak(r,'max_exhaust_error',Math.abs(exhaust-1),1e-9);
  peak(r,'max_momentum_error',relative(momentum,j+b*a.axial),1e-9);
  peak(r,'max_energy_error',relative(energy,cp*t0+b*(cp*d+.5*a.axial*a.axial)),1e-9);
  r.sections++
}

// Each input radius is stored with the float32 position of its section.
// Snap only the contacts identifiable within coordinate rounding.
function widths(r,w,a,levels,regions){
  const arcs=w.sections;
  const columns=levels.map((_,i)=>disks(Object.assign([i||5,0,arcs[0]-1],{source:arcs})));
  for(const [i,[x,y,theta,radius]]of columns[0].entries()){
    assert.equal(y,0);
    assert.equal(theta,0);
    if(x<a.transfer*(1-1e-7))continue;
    const at=Math.max(a.transfer,Math.min(x,a.stop));
    const s=a.section(at);
    assert(s&&radius>0);
    for(const [n,f]of levels.entries()){
      const end=regions[n].end;
      const closed=f&&!regions[n].open&&Math.abs(end-at)<2e-7*at;
      const predicted=closed?0:s.diameter(f)/2;
      const error=Math.abs(predicted-columns[n][i][3])/radius;
      peak(r,n?'max_inner_radius_error':'max_rim_error',error,1e-5);
      r.radii++
    }
    r.disks++
  }
}

function inspect(guide,comparison,inlets=false){
  for(const js of source)assert(guide.includes(js),'Stale straight wind calculation');
  assert(comparison.includes(source[1]),'Stale comparison geometry');
  const {axisWind:d,levels,alternatives}=data(guide),other=data(comparison);
  if(inlets){
    assert.equal(other.production_claim_allowed,false);
    assert.deepEqual(Object.keys(alternatives).sort(),Object.keys(other.cases).sort());
    d.cases=d.alternatives;
    assert.deepEqual(Object.keys(d.cases).sort(),Object.keys(other.cases).sort());
    assert(Object.keys(d.cases).length>0)
  }
  assert.deepEqual(other.levels,levels);
  assert.deepEqual(other.axial,d.vectors);
  const report={
    inputs_sha256:digest(JSON.stringify(Object.fromEntries(Object.entries(d.cases).map(([k,v])=>[k,[v.input,v.balance]])))),
    calculation_sha256:digest(source.join('\n')),
    production_claim_allowed:false,settings:0,fields:0,regions:0,open:0,interrupted:0,cells:0,
    disks:0,radii:0,extra_speeds:0,sections:0,probes:0
  };
  for(const [key,g]of Object.entries(d.cases)){
    const raw=other.cases[key],j=g.balance.impulse_mps;
    const otherCase=inlets?JSON.parse(inflateSync(Buffer.from(raw,'base64'))):raw;
    if(inlets)assert.equal(otherCase.model,alternatives[key].model);
    assert.deepEqual(g.input,otherCase.input);
    for(const v of [-j,j,NaN,Infinity])assert.equal(straightBalance(g,v),null);
    report.settings++;
    for(const [i,v]of d.vectors.entries()){
      const row=g.fields[i],a=straightBalance(g,v),w=otherCase.fields[i];
      const c=w.case;
      assert(a&&row.input_sha256===c.input_sha256&&c.axial_mps===v&&c.crosswind_mps===0);
      assert.equal(c.production_claim_allowed,false);
      assert.equal(a.ends.length,w.ends.length);
      assert.equal(a.ends.length,c.retained_cells||0);
      assert.deepEqual(w.caps.map(row=>row[1]),g.balance.peak_departures.slice(0,a.ends.length));
      assert.deepEqual(w.caps.map(row=>row[2]),g.balance.weak_counts.slice(0,a.ends.length));
      for(const [k,end]of a.ends.entries()){
        peak(report,'max_cell_error',relative(end,w.ends[k]),2e-7);
        report.cells++
      }
      if(a.transfer===null){
        assert(a.cut>0&&a.section(a.stop)===null&&!c.shock_end_m&&c.retained_m<=a.cut);
        if(inlets){
          // ds/dx <= 1. The last native disk and its immediate successor
          // bracket the speed cut in uncontracted pressure coordinates.
          const {last_reference_m:left,reference_capacity_m:limit,next_reference_m:right}=c;
          assert(0<left&&left<=limit&&limit<right);
          peak(report,'max_native_cut_gap',relative(a.cut,c.retained_m),(limit-left)/c.retained_m+2e-7)
        }else peak(report,'max_native_cut_gap',relative(a.cut,c.retained_m),1e-4);
        report.interrupted++
      }else if(c.pressure==='train'){
        peak(report,'max_decay_error',relative(a.transfer,c.shock_end_m),2e-7);
      }
      const regions=levels.map(f=>a.region(f));
      for(const [n,region]of regions.entries()){
        const open=!c.final_length_m&&(!n||w.through[n]);
        assert.equal(region.open,open);
        // A pre-transfer speed cut lies between the last stored disk
        // and the first discarded one. Compare with the continuous cut.
        const expected=a.transfer===null?c.forward_limit_m:row.fields[n][0];
        peak(report,'max_reach_error',relative(region.end,expected),2e-7);
        report.regions++;
        if(open)report.open++
      }
      if(a.transfer!==null){
        const b=a.imported(a.stop),gas=a.section(a.stop);
        peak(report,'max_final_air_error',relative(b*g.balance.mass_flow_kgps,c.last_imported_kgps),2e-7);
        peak(report,'max_final_speed_error',relative((j+v*b)/(1+b),c.last_mean_mps),2e-7);
        const last=disks(Object.assign([5,w.sections[0]-1,w.sections[0]-1],{source:w.sections}))[0];
        peak(report,'max_final_width_error',relative(gas.diameter(0),2*last[3]),1e-5);
        widths(report,w,a,levels,regions)
      }
      report.fields++
    }
    for(const v of [-.75,37.5,-37.5,.5*j,-.2*j]){
      const a=straightBalance(g,v);
      assert(a&&a.stop>0&&Number.isFinite(a.stop));
      if(v<0){
        assert(a.region(0).open);
        for(const f of levels.slice(1)){
          const boundary=g.limits['exhaust_'+Math.round(f*100)+'_limit_mps'];
          if(Math.abs(-v/boundary-1)>1e-6)assert.equal(a.region(f).open,-v>boundary);
        }
        if(v===-.75)assert.equal(a.comparison,g.limits.exhaust_1_limit_mps>.75)
      }
      if(a.transfer!==null)fluxes(report,g,a,(a.stop+a.transfer)/2);
      report.extra_speeds++
    }
  }
  if(inlets){
    assert.equal(report.fields,report.settings*9);
    assert.equal(report.regions,report.fields*levels.length);
    assert.equal(report.extra_speeds,report.settings*5);
    assert(report.cells>0&&report.disks>0&&report.radii===report.disks*levels.length);
    return report
  }
  assert.equal(report.settings,369);
  assert.equal(report.fields,3321);
  assert.equal(report.interrupted,36);
  assert.equal(report.cells,7334);
  assert.equal(report.regions,16605);
  assert.equal(report.extra_speeds,1845);
  assert(report.disks>240000&&report.radii===report.disks*5);
  return report
}

// Read the independent native fields from validate_axial_profiles.py.
// These velocities do not enter the pressure coordinates or gas scales.
function profiles(guide,readings,inlets=false){
  for(const js of source)assert(guide.includes(js),'Stale straight wind calculation');
  const {axisWind:d,levels,alternatives}=data(guide);
  if(inlets){
    d.cases=d.alternatives;
    assert.deepEqual(Object.keys(d.cases).sort(),Object.keys(alternatives).sort())
  }
  const speeds=[37.5,-37.5,-.75],remaining=new Set(Object.keys(d.cases));
  if(!inlets)assert.equal(remaining.size,369);
  assert(remaining.size>0);
  assert(speeds.every(v=>!d.vectors.includes(v)));
  const r={
    inputs_sha256:digest(JSON.stringify(Object.fromEntries(Object.entries(d.cases).map(([k,v])=>[k,[v.input,v.balance]])))),
    calculation_sha256:digest(source.join('\n')),
    production_claim_allowed:false,velocities_mps:speeds,settings:0,fields:0,comparison_cuts:0,speed_cuts:0,
    cycles:0,regions:0,disks:0,radii:0,probes:0
  };
  for(const rec of readings){
    assert(remaining.delete(rec.setting),'Unexpected or repeated inlet '+rec.setting);
    const g=d.cases[rec.setting];
    assert.equal(g.limits.parent_sha256,rec.digest);
    assert.equal(g.fields[0].pressure,rec.kind);
    assert.deepEqual(rec.data.map(row=>row.speed),speeds);
    r.settings++;
    for(const row of rec.data){
      const a=straightBalance(g,row.speed),mass=g.balance.mass_flow_kgps;
      assert(a&&a.transfer!==null);
      assert.equal(a.ends.length,row.ends.length);
      assert.equal(row.stop,row.speed>0?'mixed-to-thresholds':
        a.comparison?'counterflow-comparison-limit':'counterflow-speed-limit');
      if(a.comparison)r.comparison_cuts++;
      else if(a.cut!==null)r.speed_cuts++;
      if(row.speed<0)peak(r,'max_cut_error',relative(a.cut,row.cut),2e-10);
      else assert.equal(row.cut,null);
      if(row.transfer)peak(r,'max_transfer_error',relative(a.transfer,row.transfer),3e-7);
      else assert.equal(a.transfer,row.transfer);
      assert.equal(row.shock,rec.kind==='bulk'?null:row.transfer);
      for(const [k,x]of a.ends.entries()){
        peak(r,'max_cell_error',relative(x,row.ends[k]),3e-7);
        r.cycles++
      }
      assert.equal(row.paths.length,levels.length-1);
      for(const [i,end]of [row.retained,...row.paths].entries()){
        peak(r,'max_reach_error',relative(a.region(levels[i]).end,end),3e-7);
        r.regions++
      }
      assert.equal(row.points.length,7);
      let previous=row.transfer;
      for(const [x,air,diameters,probes]of row.points){
        assert(x>previous&&x<=row.retained);
        previous=x;
        const at=Math.min(a.stop,x),s=a.section(at);
        assert(s&&air>0&&diameters[0]>0);
        peak(r,'max_entrainment_error',relative(a.imported(at)*mass,air),4e-7);
        assert.equal(diameters.length,levels.length);
        for(const [i,v]of diameters.entries()){
          peak(r,'max_radius_error',Math.abs(s.diameter(levels[i])-v)/diameters[0],1e-5);
          r.radii++
        }
        assert.equal(probes.length,5);
        for(const [fraction,velocity,temperature,density,mach]of probes){
          assert(fraction>0&&fraction<=1);
          const gas=s.atRadius(s.diameter(fraction)/2);
          assert(gas&&gas.pressure===g.input.ambient_pressure_Pa);
          peak(r,'max_fraction_error',Math.abs(gas.fraction-fraction),1e-7);
          for(const [k,v]of Object.entries({temperature,density,mach,velocity})){
            peak(r,'max_'+k+'_error',relative(gas[k],v),1e-7)
          }
          r.probes++
        }
        r.disks++
      }
      assert.equal(previous,row.retained);
      r.fields++
    }
  }
  assert.equal(remaining.size,0);
  assert.equal(r.fields,r.settings*speeds.length);
  assert.equal(r.probes,r.disks*5);
  return r
}

const inlets=process.argv.includes('--inlets');
if(require.main===module&&process.argv[2]==='--profiles'){
  const guide=fs.readFileSync(path.join(folder,'overview.html'),'utf8');
  process.stdout.write(JSON.stringify(profiles(guide,JSON.parse(fs.readFileSync(0,'utf8')),inlets))+'\n')
}else if(require.main===module){
  const args=process.argv.slice(2).filter(a=>a!=='--inlets'),flag=args[0];
  assert(args.length<=1&&(!flag||flag==='--check'||flag==='--write'));
  const ledger=path.join(folder,inlets?'signed_inlet_balance_v1.json':'axial_balance_v1.json');
  const read=f=>fs.readFileSync(path.join(folder,f+'.html'),'utf8');
  const r=inspect(read('overview'),read(inlets?'signed_inlets':'counterflow'),inlets);
  const text=JSON.stringify(r,null,2)+'\n';
  if(flag==='--write')fs.writeFileSync(ledger,text);
  else if(flag==='--check')assert.deepEqual(r,JSON.parse(fs.readFileSync(ledger,'utf8')));
  else process.stdout.write(text)
}
module.exports={inspect,profiles,straightBalance};
