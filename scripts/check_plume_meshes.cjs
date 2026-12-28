// Exhaustive audit of the actual 96-sided geometry emitted by the offline viewers.
// Run with Node.js from any directory. No third-party packages are required.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const assert = require('node:assert/strict');
const root = path.join(__dirname, '..', 'docs', 'coverage');
const studies = ['gas', 'shapes', 'sonic_shapes', 'turn_shapes'];
const sectionGeometry = fs.readFileSync(path.join(__dirname, 'coverage_sections.js'), 'utf8').trimEnd();
const source = fs.readFileSync(path.join(__dirname, 'coverage_gas.html'), 'utf8')
  .replace('/* SECTION_GEOMETRY */', () => sectionGeometry)
  .replace('/* SECTION_SOLIDS */', () => fs.readFileSync(path.join(__dirname, 'coverage_solids.js'), 'utf8').trimEnd());

function block(begin, end) {
  const a = source.indexOf(begin), b = source.indexOf(end, a+1);
  assert(a >= 0 && b > a, 'Missing viewer function '+begin);
  return source.slice(a, b);
}

// Execute only the known repository template. Each packed page must
// contain these identical routines for the evidence to apply to it.
const pieces = [
  block('function joinSections(', 'function edges('),
  block('function applyReview(', 'function stationInputs('),
  block('const bandOrder=', 'function assemblyColors('),
  block('function solid(', 'function glb('),
];
const viewer = Function("'use strict';\n"+pieces.join('\n')+
    '\nreturn {joinSections, disks, shell, bandOrder, measuredSolid, applyReview}')();

function next(i) {return i%3===2 ? i-2 : i+1}

// Each directed edge needs exactly one opposite edge. Walk the triangles
// around each vertex to exclude pinches that pass a simple edge count.
function closed({p,indices,components,spans}, half) {
  const n = p.length/3, m = indices.length;
  const head = new Uint32Array(n), link = new Uint32Array(m), twin = new Uint32Array(m);
  if (!n || m%3 || !m || components!==spans.length) throw Error('Empty or malformed mesh');
  for (let i=0;i<m;i++) {
    const a=indices[i], b=indices[next(i)];
    if (a>=n || b>=n || a===b) throw Error('Invalid triangle index');
    const lo=Math.min(a,b);
    let k=head[lo];
    while (k) {
      const j=k-1;
      if ((indices[j]===a && indices[next(j)]===b) || (indices[j]===b && indices[next(j)]===a)) {
        if (indices[j]===a || twin[j]) throw Error('Repeated directed edge');
        twin[i]=k;
        twin[j]=i+1;
        break;
      }
      k=link[j];
    }
    if (!k) {
      link[i]=head[lo];
      head[lo]=i+1;
    }
  }
  head.fill(0);
  link.fill(0);
  let fans=0;
  for (let i=0;i<m;i++) {
    if (link[i]) continue;
    const v=indices[i];
    if (head[v]) throw Error('Disconnected fans at a vertex');
    head[v]=1;
    fans++;
    let j=i;
    do {
      if (!twin[j] || link[j] || indices[j]!==v) throw Error('Unclosed vertex fan');
      link[j]=1;
      j=next(twin[j]-1);
    } while (j!==i);
  }
  if (fans!==n) throw Error('Unused vertices');
  let high=0, stop=0;
  for (const s of spans) {
    if (!(s.volume>0 && Number.isFinite(s.volume)) || s.begin!==high || s.first!==stop)
      throw Error('Unoriented or missing component');
    if ((s.limit-s.begin)/3-(s.stop-s.first)/6!==(s.bore?0:2)) throw Error('Wrong surface topology');
    for (let i=s.first;i<s.stop;i+=3) {
      const a=indices[i]*3, b=indices[i+1]*3, c=indices[i+2]*3;
      if (Math.min(a,b,c)<s.begin || Math.max(a,b,c)>=s.limit) throw Error('Crossed component boundary');
      if (half && Math.min(p[a+2],p[b+2],p[c+2])<0) throw Error('Cutaway crosses z=0');
      const x=p[b]-p[a], y=p[b+1]-p[a+1], z=p[b+2]-p[a+2];
      const u=p[c]-p[a], v=p[c+1]-p[a+1], w=p[c+2]-p[a+2];
      if (!(x*v-y*u || x*w-z*u || y*w-z*v)) throw Error('Degenerate triangle');
    }
    high=s.limit;
    stop=s.stop;
  }
  if (high!==p.length || stop!==m) throw Error('Incomplete component list');
}

function audit({meta,records}) {
  const results = {settings:records.length, withheld:0, mixed:0, launches:0, density_windows:0,
    cells:0, shared_cell_faces:0, split_tips:0, reopened_shells:0, meshes:0, triangles:0,
    max_core_layer_gap:0, max_band_gap:0, max_mirror_gap:0, volume_errors:{}};
  const col=meta.metrics.indexOf('volume_m3');
  const start=meta.layout.indexOf('case_id');
  assert(col>=0 && start>=0 && records.length>0);
  for (const c of records) {
    const name=c.values[start];
    let part='';
    function measure(key, field, outer, inner=null, half=false) {
      part=key;
      const solid=viewer.measuredSolid(outer,inner,half);
      closed(solid,half);
      const native=field[0][col], ratio=solid.volume*(half?2:1)/native;
      if (!(ratio>0 && Number.isFinite(ratio))) throw Error('Invalid volume ratio');
      const error=Math.abs(ratio-1);
      const bucket=results.volume_errors[key]??={count:0,peak:0,at:name};
      bucket.count++;
      if (error>bucket.peak) {
        bucket.peak=error;
        bucket.at=name;
      }
      results.meshes++;
      results.triangles+=solid.indices.length/3;
      if (!half) {
        const count=solid.spans.at(-1).section+1;
        if (count>1) results.reopened_shells++;
        if (solid.components>count) results.split_tips++;
      }
      return solid.volume;
    }
    function compare(key,a,b,limit=1e-8) {
      const gap=Math.abs(a/b-1);
      if (!(gap<=limit)) throw Error(key+' failed with '+gap);
      results[key]=Math.max(results[key],gap);
    }
    try {
      viewer.joinSections(c);
      const {all,core}=c.readings;
      if (!all) {
        assert(!c.sections && !c.cells.length && !Object.keys(c.portions).length);
        results.withheld++;
        continue;
      }
      if (!c.portions.layer) results.launches++;
      else results.mixed++;
      const surface=(key,q,half)=>measure(key,q,q[1],null,half);
      const whole=surface('envelope',all,false);
      compare('max_mirror_gap',2*surface('envelope',all,true),whole);
      for (const [key,q] of Object.entries(c.readings)) {
        if (key!=='all') surface(key==='core'?'core':'threshold',q,false);
      }
      for (const [values,data] of c.windows) {
        const ref=[meta.surfaces.indexOf('all'),0,data[0]-1];
        ref.source=data;
        const trial=[[]];
        trial[0][col]=values[meta.density.indexOf('volume_m3')];
        const volume=measure('density',trial,ref);
        compare('max_mirror_gap',2*measure('density',trial,ref,null,true),volume);
        results.density_windows++;
      }
      if (!c.portions.layer) continue;
      if (c.cells.length) {
        let face=core[1][1];
        for (const [,q] of c.cells) {
          const ref=q[1];
          if (ref.source!==core[1].source || ref[0]!==core[1][0] || ref[1]!==face || ref[2]<=face)
            throw Error('Broken cell junction');
          face=ref[2];
        }
        assert.equal(face,core[1][2]);
        results.shared_cell_faces+=c.cells.length-1;
        results.cells+=c.cells.length;
      }
      function shell(key,half) {
        const [outer,inner]=viewer.shell(c,'band-'+key);
        return measure(key==='layer'?'layer':'band',c.portions[key],outer,inner,half);
      }
      for (const half of [false,true]) {
        let first=shell('layer',half),second=0;
        if (c.cells.length) {
          for (const [,q] of c.cells) first+=surface('cell',q,half);
        } else if (core) first+=surface('core',core,half);
        for (const key of viewer.bandOrder) second+=shell(key,half);
        compare('max_core_layer_gap',first*(half?2:1),whole);
        compare('max_band_gap',second*(half?2:1),whole);
      }
    } catch (error) {
      throw Error(name+' '+part+': '+error.message, {cause:error});
    }
  }
  assert.equal(results.cells,meta.cycles);
  assert.equal(results.density_windows,meta.windows);
  for (const k of ['max_core_layer_gap','max_band_gap','max_mirror_gap']) {
    // Report a reproducible upper bound on floating-point cancellation.
    results[k]=Math.max(1e-11,Math.ceil(results[k]*1e11)/1e11);
  }
  for (const summary of Object.values(results.volume_errors)) summary.peak=Number(summary.peak.toPrecision(6));
  return results;
}

function inspect(page) {
  for (const src of pieces) assert(page.includes(src),'Out-of-date geometry routines');
  const text=page.split('id="gas-data">')[1].split('</script>')[0];
  const input=JSON.parse(text);
  const {meta,records}=input;
  const review=meta.review;
  const replacements=[];
  let removedCells=0,removedInternal=0,checked=0;
  if (review) {
    const start=meta.layout.indexOf('case_id');
    for (const c of records) {
      const name=c.values[start];
      if (!c.cells.length) {
        assert(!review.changes[name]);
        continue;
      }
      const revised={...c,case_id:name,trials:[...c.trials],route:'train'};
      viewer.applyReview(revised,review);
      assert.equal(revised.trials.length,10);
      assert.deepEqual(revised.trials.slice(-3).map(t=>t[0]),[384,512,1024]);
      checked++;
      if (revised.route==='train') {
        assert(revised.trials.every(t=>t[2]==='pressure-oscillation-decayed' && t[4]>0));
        assert.equal(revised.cells,c.cells);
      } else {
        assert.equal(revised.route,'bulk');
        assert(!revised.cells.length && revised.trials.some(t=>!t[4]));
        removedCells+=c.cells.length;
        removedInternal+=c.cells.length-1;
        assert.deepEqual(Object.keys(revised.readings).sort(),Object.keys(c.readings).sort());
        assert(c.readings.core && revised.readings.core && !c.windows.length);
        replacements.push(revised);
      }
    }
    assert.equal(checked,Object.keys(review.changes).length);
  }
  const result={data_sha256:createHash('sha256').update(text).digest('hex'), ...audit(input)};
  if (review) {
    const other=replacements.length?audit({meta:{...meta,cycles:0,windows:0},records:replacements}):null;
    result.refined={checked,retained_trains:checked-replacements.length,bulk:replacements.length,
      cells:result.cells-removedCells,shared_cell_faces:result.shared_cell_faces-removedInternal,
      // Each former train is replaced by one core in both the
      // complete and half views. The other region counts are unchanged.
      meshes:result.meshes-2*removedInternal,replacements:other};
  }
  return result;
}

module.exports={audit,closed,inspect};

if (require.main===module) {
  const options=process.argv.slice(2);
  const args=options.filter(n=>n!=='--check' && n!=='--write');
  const write=options.includes('--write'), check=options.includes('--check');
  const archive=path.join(root,'mesh_checks_v1.json');
  assert(!(write && (args.length || check)), 'Use --write for all four studies together');
  const pages=args.length?args:studies;
  const report={};
  const reference=check ? JSON.parse(fs.readFileSync(archive,'utf8')) : null;
  for (const name of pages) {
    assert(studies.includes(name),'Choose a geometry study by name');
    report[name]=inspect(fs.readFileSync(path.join(root,name+'.html'),'utf8'));
    if (check) assert.deepEqual(report[name],reference[name],name+' mesh results changed');
    console.error(name,report[name].meshes,'meshes verified');
  }
  if (write) fs.writeFileSync(archive,JSON.stringify(report,null,2)+'\n');
  if (!check && !write) console.log(JSON.stringify(report,null,2));
}
