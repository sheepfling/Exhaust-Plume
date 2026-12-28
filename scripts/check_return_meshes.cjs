// Verify the cold diagnostic's exported GLBs against the occupied annuli.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {unpack} = require('./check_mixed_meshes.cjs');
const docs = path.join(__dirname, '..', 'docs');
const ledger = path.join(docs, 'validation/supplements/opposed_return_v1/mesh_checks.json');
const template = fs.readFileSync(path.join(__dirname, 'coverage_return_flow.html'), 'utf8');
const [header, footer] = template.split('/* RETURN_FIELDS */');
// Only evaluate checked-in code. Never execute a script from an exported page.
const implementation = template.split('<script>')[1].split('function start()')[0];
const {field, surface, colors, occupied} = Function('document', implementation+'\nreturn {field, surface, colors, occupied};')({
  getElementById: () => ({textContent: '{}'})
});

function inspect(bytes, meta, scale, half) {
  const {gltf, array} = unpack(bytes.buffer);
  const mesh = gltf.meshes[0], part = mesh.primitives[0];
  assert.equal(mesh.extras.case.case_id, meta.case.case_id);
  assert.equal(mesh.extras.production_claim_allowed, false);
  assert.equal(mesh.extras.half, half);
  assert.equal(mesh.extras.diameter_m, scale);
  assert.equal(mesh.extras.threshold, meta.region.threshold ?? meta.region.level);
  assert.equal(part.mode, 4);
  const p = array(part.attributes.POSITION, true);
  const c = gltf.accessors[part.attributes.COLOR_0];
  assert(c.normalized && c.count*3 === p.length && c.type === 'VEC4' && c.componentType === 5121);
  assert.equal(gltf.bufferViews[c.bufferView].byteLength, 4*c.count);
  assert(p.length > 0 && p.length%9 === 0);
  // Weld identical positions across color discontinuities, including
  // the ring seam and the axis. Require one edge in each direction.
  const positions = new Map(), coords = new Map(), edges = new Map();
  function id(map, x) {
    if(!map.has(x)) map.set(x, map.size);
    return map.get(x);
  }
  function vertex(i) {
    const key = (id(coords, p[i])*65536+id(coords, p[i+1]))*65536+id(coords, p[i+2]);
    return id(positions, key);
  }
  function edge(a,b) {
    assert(a !== b);
    const key = Math.min(a,b)*16777216+Math.max(a,b);
    const dir = a<b ? 1 : -1;
    if(edges.has(key)) {
      assert.equal(edges.get(key), -dir, 'Inconsistent winding or more than two incident faces');
      edges.set(key, 0);
    } else edges.set(key, dir);
  }
  let six = 0;
  for(let a=0; a<p.length; a+=9) {
    const b=a+3, d=a+6, i=vertex(a), j=vertex(b), k=vertex(d);
    edge(i,j);edge(j,k);edge(k,i);
    if(half) assert(p[a+2] >= 0 && p[b+2] >= 0 && p[d+2] >= 0);
    six += (p[a]+p[b]+p[d]-3*p[0])*((p[b+1]-p[a+1])*(p[d+2]-p[a+2])-(p[d+1]-p[a+1])*(p[b+2]-p[a+2]));
  }
  assert(coords.size < 65536 && positions.size < 16777216);
  for(const balance of edges.values()) assert.equal(balance, 0, 'Open edge');
  const target = (meta.region.volume_m3 ?? meta.region.volume_D3*scale**3)*(half ? .5 : 1);
  const ratio = six/(6*target);
  const step = Math.PI*2/mesh.extras.ring_segments;
  assert(Math.abs(ratio-Math.sin(step)/step)<2.e-5, meta.case.case_id+' volume ratio '+ratio);
  return {triangles:p.length/9, error:Math.abs(1-ratio)};
}

// Each visible triangle must lead back to the occupied cell that
// supplied its value. Check the radial and axial faces after float32
// rounding. Inspect colors as raw, linear glTF bytes.
function verifyPick(model, f, cut, pal, scale, owns=occupied) {
  const {owners, xyz, color} = model;
  const x = f.x.map(v => Math.fround(v*scale));
  const r2 = f.r.map(v => (v*scale)**2);
  const colors = new Map();
  for(let t=0; t<owners.length; t++) {
    const n=owners[t], i=Math.floor(n/f.nr), j=n%f.nr;
    if(!colors.has(n)) {
      assert(owns(f,i,j,cut));
      const bytes = pal.at(n).map(v => Math.round(255*(v<=10 ? v/3294.6 : ((v/255+.055)/1.055)**2.4)));
      colors.set(n,bytes);
    }
    const rgb = colors.get(n);
    for(let v=3*t; v<3*t+3; v++) {
      const a=3*v, b=4*v;
      const radius2=xyz[a+1]**2+xyz[a+2]**2;
      const close=Math.min(Math.abs(radius2-r2[j]),Math.abs(radius2-r2[j+1]));
      if((xyz[a]!==x[i] && xyz[a]!==x[i+1]) || close>2e-7*r2[j+1]) throw Error('Wrong cell on the picking surface');
      if(color[b]!==rgb[0] || color[b+1]!==rgb[1] || color[b+2]!==rgb[2] || color[b+3]!==255) throw Error('Wrong cell color');
    }
  }
}

function verify(page) {
  assert(page.startsWith(header) && page.endsWith(footer));
  const data = JSON.parse(page.slice(header.length, -footer.length));
  const report = {sha256:createHash('sha256').update(page).digest('hex'), production_claim_allowed:false,
    fields:0, regions:0, open_regions:0, meshes:0, triangles:0, peak_relative_volume_error:0};
  for(const item of data.cases) {
    const parts = item.case_id.split('/'), sc = parts.pop(), key = parts.join('/');
    const loaded = field(data.fields[key], sc);
    const regions = data.regions.filter(r => r.case_id === item.case_id);
    assert.equal(regions.length, data.levels.length);
    report.fields++;
    for(const region of regions) {
      report.regions++;
      if(region.open_back || region.open_front || region.open_side) report.open_regions++;
      const mode = ['sign','dye','u','v','pressure'][report.regions%5];
      const pal = colors(loaded, region.level, mode);
      const meta = {region, case:item, production_claim_allowed:false, threshold:region.level};
      for(const half of [false,true]) {
        const model = surface(loaded, region.level, pal, half, meta, .005);
        verifyPick(model, loaded, region.level, pal, .005);
        const result = inspect(model.bytes, meta, .005, half);
        assert.equal(result.triangles, model.owners.length);
        report.meshes++;
        report.triangles += result.triangles;
        report.peak_relative_volume_error = Math.max(report.peak_relative_volume_error, result.error);
      }
    }
  }
  report.peak_relative_volume_error = Math.ceil(report.peak_relative_volume_error*1.e7)/1.e7;
  assert.equal(report.meshes, 1870);
  return report;
}

module.exports = {inspect, verifyPick};

if(require.main === module) {
  const mode = process.argv[2];
  assert(mode === '--write' || mode === '--check', 'Use --write or --check');
  const report = verify(fs.readFileSync(path.join(docs, 'coverage/return_flow.html'), 'utf8'));
  if(mode === '--write') fs.writeFileSync(ledger, JSON.stringify(report,null,2)+'\n');
  else assert.deepEqual(report, JSON.parse(fs.readFileSync(ledger, 'utf8')));
  console.log(report);
}
