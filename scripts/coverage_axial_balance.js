// Straight, pressure-matched entrainment on the same aligned survey inlets as the full solver.
// All speeds are in the nozzle frame. Negative air velocity gives the forward portion only.
function straightBalance(group, axial) {
  const input=group.input, math=group.balance, j=math.impulse_mps;
  if(!Number.isFinite(axial)||!(Math.abs(axial)<j))return null;
  const L=math.development_m,A=math.scale_m,initial=input.mixing.initial_development;
  const u=axial/j,margin=(j-axial)/j;
  const step=x=>x+(1-initial)*L*Math.expm1(-x/L);
  // With b kilograms of imported air per kilogram of exhaust,
  // G'(x) dx/db = A sqrt(1+u b)/(1-u). Use divided differences near zero wind.
  function distance(b){
    const r=Math.sqrt(1+u*b);
    const target=(2/3)*A*b/margin*(1+r+r*r)/(1+r);
    if(!b||initial===1)return target;
    let lo=target,hi=target+Math.min(target/initial,(1-initial)*L);
    for(let n=0;n<53;n++){
      const x=.5*(lo+hi);
      if(step(x)<target)lo=x;else hi=x;
    }
    return .5*(lo+hi)
  }
  function imported(x){
    const v=step(x)*margin/A;
    const y=Math.cbrt(1+1.5*u*v);
    return 1.5*v*(1+y)/(1+y+y*y)
  }
  const opposed=axial<0;
  const cutMass=opposed?(j+axial)/(-2*axial):Infinity;
  const cut=opposed&&cutMass<Number.MAX_VALUE/(4*A)?distance(cutMass):Infinity;
  if(!(cut>0))return null;

  // Map actual axial distance to the reference pressure grid by integrating
  // 1+b. Refine the 8-point Gauss rule before inverting the monotone map.
  const nodes=[.1834346424956498,.525532409916329,.7966664774136267,.9602898564975363];
  const weights=[.362683783378362,.3137066458778873,.2223810344533745,.1012285362903763];
  function reference(x){
    if(!x)return 0;
    if(!axial)return x+(.5*x*x-(1-initial)*L*(x+L*Math.expm1(-x/L)))/A;
    let prev=0;
    for(let parts=1;parts<=256;parts*=2){
      const h=x/(2*parts);
      let sum=0;
      for(let k=0;k<parts;k++){
        const m=(2*k+1)*h;
        for(let i=0;i<4;i++)sum+=weights[i]*(imported(m-h*nodes[i])+imported(m+h*nodes[i]))
      }
      const cur=x+h*sum;
      if(Math.abs(cur-prev)<=2e-10*cur)return cur;
      prev=cur
    }
    return NaN
  }
  // No need to integrate a very remote cut in a weak opposing flow.
  const maxRef=math.transfer_m;
  const capacity=cut<maxRef?reference(cut):maxRef;
  if(!Number.isFinite(capacity))return null;
  function project(target){
    if(target>capacity)return null;
    if(!target)return 0;
    let x=Math.min(target,cut);
    for(let n=0;n<32;n++){
      const err=reference(x)-target;
      if(Math.abs(err)<1e-10*target)return x;
      x-=err/(1+imported(x))
    }
    return NaN
  }
  const ends=math.cycle_ends_m.filter(end=>end<=capacity).map(project);
  const transfer=project(maxRef);
  if(ends.some(x=>!Number.isFinite(x))||Number.isNaN(transfer))return null;
  const rim=input.profile.rim_fraction,critical=.5*(1+rim);
  const stillMass=1/(critical*input.extent.exhaust_fraction)-1;
  const comparison=opposed&&transfer!==null&&stillMass<cutMass;
  const stop=transfer===null?cut:Math.max(transfer,distance(Math.min(stillMass,cutMass)));
  function region(level){
    // In following or still air the packaged controls certify that 1%
    // exhaust also satisfies the speed and temperature bounds.
    const b=1/(critical*(level||input.extent.exhaust_fraction))-1;
    const open=transfer===null||b>=cutMass||(!level&&opposed);
    const end=open?stop:Math.max(transfer,distance(b));
    return {end,open,level}
  }
  // Integrate the linear profile in mass coordinates over [lo,hi].
  // Radius comes from mass flux divided by rho*speed, with constant p.
  const cp=math.cp_JkgK,R=math.gas_constant_JkgK,m=math.mass_flow_kgps;
  const Ta=input.ambient_temperature_K,pa=input.ambient_pressure_Pa,T0=input.total_temperature_K;
  const Ha=Ta+.5*axial*axial/cp;
  function section(x){
    if(transfer===null||x<transfer||x>stop||!Number.isFinite(x))return null;
    const b=imported(x),fraction=1/(1+b);
    const peak=Math.min(1,fraction/critical),edge=rim*peak;
    const ramp=Math.min(1,2*(1-fraction)/(1-rim));
    const intercept=opposed?0:axial,slope=opposed?j+axial*b:j-axial;
    const speed=f=>intercept+slope*f;
    const enthalpy=f=>Ha+(T0-Ha)*f;
    const temp=f=>enthalpy(f)-.5*speed(f)**2/cp;
    // The two averages integrate 1/(1+zt) and t/(1+zt) over t in [0,1].
    function specificArea(lo,hi){
      const v=speed(lo),z=slope*(hi-lo)/v;
      const m0=z?Math.log1p(z)/z:1;
      const m1=z<1e-4?.5-z*(1/3-z*(.25-z/5)):(1-m0)/z;
      return R/pa*((enthalpy(lo)*m0+(T0-Ha)*(hi-lo)*m1)/v-(v+speed(hi))/(4*cp))
    }
    const mass=m*(1+b);
    const plateau=ramp===1?0:(1-ramp)*specificArea(1,1);
    function diameter(level){
      if(level>=peak-32*Number.EPSILON*peak&&ramp===1)return 0;
      const lo=level<=edge*(1+32*Number.EPSILON)?edge:Math.min(peak,level);
      const portion=ramp*(peak-lo)/(peak-edge);
      return 2*Math.sqrt(mass*(plateau+portion*specificArea(lo,peak))/Math.PI)
    }
    function local(f){
      const velocity=speed(f),temperature=temp(f);
      return {fraction:f,velocity,temperature,pressure:pa,density:pa/(R*temperature),
              mach:velocity/Math.sqrt(R*cp/(cp-R)*temperature),diameter:diameter(f)}
    }
    // Radius increases continuously through the ramp. The inner plateau
    // and outer rim each have their own one-sided value.
    function atRadius(radius){
      if(!(radius>=0&&radius<=diameter(0)/2))return null;
      if(!ramp||2*radius<=diameter(peak))return local(peak);
      if(2*radius===diameter(0))return local(edge);
      let lo=edge,hi=peak;
      for(let i=0;i<48;i++){
        const f=.5*(lo+hi);
        if(diameter(f)>2*radius)lo=f;else hi=f;
      }
      return local(.5*(lo+hi))
    }
    return {x,mass,peak,edge,diameter,atRadius}
  }
  return {axial,cut:Number.isFinite(cut)?cut:null,comparison,stop,transfer,ends,region,section,imported}
}
