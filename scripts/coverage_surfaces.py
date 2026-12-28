"""Pack local gas volumes for offline rotation and GLB export across the guide.

The payload is the oriented boundary of each connected meridional region,
in the original wind plane. The browser revolves it on demand. All fields
in this guide bend in the x,y plane. The general native exporter also
supports other wind planes.
"""

from __future__ import annotations

import argparse
from base64 import b64encode
from collections import Counter
from dataclasses import asdict
from concurrent.futures import ProcessPoolExecutor
import json
from math import isclose, pi, sin
from pathlib import Path
from struct import pack, unpack_from
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import zlib

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.products import _gas_mesh as mesh
from exhaust_plume.products.plume_thresholds import select_gas
from scripts import coverage_local as local, coverage_pockets as pockets

SEGMENTS = 48
COLUMNS = list(mesh.CHANNELS.values())
# Five doubles for the center, in-plane unit normal and radius, followed
# by six state values and a uint32 index for the other end of the wall.
STRIDE = 8*(5+len(COLUMNS))+4
SCHEMA = 'local-surfaces-v1'


def _json(data):
  return json.dumps(data, separators=(',', ':'), allow_nan=False)
####


def _wall(edges, planes, axes, samples):
  run, h, r, k, s = np.asarray(edges).T
  h = h.astype(int)
  side = ((k > h) | ((k == h) & (r > s))).astype(int)
  gas = samples[run.astype(int), side]
  if not np.isfinite(gas).all():
    raise ValueError('Nonfinite gas sample')
  ####
  return np.column_stack((planes[h, 1:3], axes[h, :2], r, gas)).T
####


def _volume(edges, planes, axes, samples, binormal, expected):
  pos, _, faces = mesh._solid(edges, samples[:, :, 0], planes, axes, binormal, SEGMENTS)
  volume = mesh._measure(pos, faces)
  if abs(volume/expected-1.) > .005:
    raise ValueError('Stored gas solid misses the measured gas volume by over 0.5%')
  ####
  return volume
####


def surface(flow, tag, report):
  """Encode complete oriented loops. Omit empty selections and preserve hollows."""
  if not report['components']:
    if report['summary']['volume_m3'] != 0.:
      raise ValueError('Nonempty gas volume has no connected regions')
    ####
    return None
  ####
  rows, groups, planes, axes, binormal = mesh._surfaces(flow, report)
  if not np.array_equal(binormal, [0., 0., 1.]) or planes[:, 3].any() or axes[:, 2].any():
    raise ValueError('The gas guide needs an x,y wind plane')
  ####
  key = mesh.CHANNELS[pockets.CHANNELS[tag]]
  fields = report['summary']['fields']
  info = mesh._descriptor(flow, report, key, fields[key][::2], SEGMENTS)
  samples = mesh._sample_columns(flow, rows, COLUMNS)
  limits = np.array([fields[k][::2] for k in COLUMNS]).T
  keep = mesh._display_stations(groups, samples, planes, axes, flow.core.source.diameter_m, limits)
  scene = mesh._scene(flow, report, info)
  scene.update(surface_format=SCHEMA, color_channels=COLUMNS, gas_condition=tag)
  components = []
  chunks = []
  targets = []
  factor = sin(2*pi/SEGMENTS)/(2*pi/SEGMENTS)
  for part in report['components']:
    full = groups[part['component']]
    edges = mesh._coarsen(full, keep)
    try:
      volume = _volume(edges, planes, axes, samples, binormal, part['volume_m3'])
      if abs(volume/(factor*part['volume_m3'])-1.) > .001:
        edges = full
      ####
    except ValueError:
      edges = full
    ####
    if edges is full:
      volume = _volume(full, planes, axes, samples, binormal, part['volume_m3'])
    ####
    links = mesh._links(edges)
    if not np.array_equal(np.sort(links), np.arange(len(edges))):
      raise ValueError('Gas pocket boundary must consist of closed loops')
    ####
    data = _wall(edges, planes, axes, samples)
    chunks.append(data.astype('<f8').tobytes())
    components.append(dict(**part, mesh_volume_m3=volume, simplified_surface=len(edges) < len(full),
                           rings=len(edges)))
    # Store indices after all double columns to keep the next block aligned.
    targets.append(links.astype('<u4').tobytes())
  ####
  chunks.extend(targets)
  header = _json(dict(scene=scene, parts=components)).encode()
  header += b' '*(-len(header) % 8)
  payload = b''.join((pack('<4sI', b'WALL', len(header)), header, *chunks))
  return zlib.compress(payload)
####


def evaluate_field(point, core):
  flow = local._replay(point, core)
  inventory = local.spatial_inventory(flow, ())
  selections = {}
  for tag, limit in local.LIMITS.items():
    if tag in local.RELATIVE and not point['ambient_Pa']:
      continue
    ####
    report = select_gas(flow, [limit], inventory=inventory)
    if tag in ('whole', 'exhaust'):
      local._verify_total(point, dict(tag=tag, metrics=local._metrics(report['summary'], report['reaches_retained_edge'])))
    ####
    selections[tag] = surface(flow, tag, report)
  ####
  return selections
####


def evaluate(job):
  first = job[2][0]
  prepared = dict(first, complete_cells=first['complete_cells'] or 0)
  core = local.extent._launch(local._load(first['input']), prepared)
  return [evaluate_field(pt, core) for pt in job[2]]
####


def read_selection(payload, point, tag):
  """Verify reference identity, closure of the loops and the pocket inventories."""
  raw = zlib.decompress(payload)
  sig, start = unpack_from('<4sI', raw)
  if sig != b'WALL' or start % 8:
    raise ValueError('Invalid pocket header')
  ####
  data = json.loads(raw[8:8+start])
  scene, parts = data['scene'], data['parts']
  n = sum(x['rings'] for x in parts)
  expected = point['input_digest_sha256']
  if (scene['surface_format'] != SCHEMA or scene['source_digest_sha256'] != expected
      or scene['gas_condition'] != tag or scene['ring_segments'] != SEGMENTS
      or scene['case_id'] != point['case_id'] or scene['wind_mps'] != point['input']['wind_mps']
      or scene['color_channels'] != COLUMNS or scene['production_claim_allowed'] is not False
      or scene['route'] != point['route'] or scene['completed_cells'] != (point['complete_cells'] or 0)
      or scene['region_count'] != len(parts) or len(raw) != 8+start+STRIDE*n or not parts):
    raise ValueError('Wrong pocket data at '+point['case_id']+'/'+tag)
  ####
  end = scene['plume_end_m']
  if end is not None and scene['reaches_retained_edge'] != (scene['selection']['end_m'] == end):
    raise ValueError('Contradictory extent in gas volume')
  ####
  link = 8+start+(STRIDE-4)*n
  walls = np.frombuffer(raw, dtype='<f8', count=(STRIDE-4)*n//8, offset=8+start)
  if not np.isfinite(walls).all():
    raise ValueError('Nonfinite surface coordinates or gas values')
  ####
  counts = Counter()
  for index, part in enumerate(parts, start=1):
    m = part['rings']
    indices = np.frombuffer(raw, dtype='<u4', count=m, offset=link)
    link += 4*m
    if (part['component'] != index or m < 3 or not np.array_equal(np.sort(indices), np.arange(m))
        or not part['volume_m3'] > 0. or not part['gas_mass_kg'] > 0. or not part['exhaust_mass_kg'] >= 0.
        or not abs(part['mesh_volume_m3']/part['volume_m3']-1.) <= .005):
      raise ValueError('Incomplete pocket '+str(index))
    ####
    for key in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
      counts[key] += part[key]
    ####
  ####
  if any(not isclose(v, scene['selection'][key], rel_tol=1.e-8) for key, v in counts.items()):
    raise ValueError('Disconnected gas volumes do not add up')
  ####
  return data
####


def _field_data(point, result, columns):
  cuts = point['readings']
  if set(cuts) != set(result):
    raise ValueError('Missing conditions at '+point['case_id'])
  ####
  files = {}
  for tag, (values, intervals, _, pockets_data) in cuts.items():
    payload = result[tag]
    if not intervals:
      if payload is not None:
        raise ValueError('Unexpected gas volume at '+point['case_id'])
      ####
      continue
    ####
    data = read_selection(payload, point, tag)
    scene = data['scene']
    summary = local._metrics(scene['selection'], scene['reaches_retained_edge'])
    rows = pockets_data or [values]
    if ([summary[k] for k in columns] != values or len(data['parts']) != len(rows)
        or scene['conditions'] != [asdict(local.LIMITS[tag])]):
      raise ValueError('Wrong selection at '+point['case_id']+'/'+tag)
    ####
    for part, row in zip(data['parts'], rows, strict=True):
      reaches = scene['reaches_retained_edge'] and part['end_m'] == scene['selection']['end_m']
      p = local._metrics(part, reaches)
      if [p[k] for k in columns] != row:
        raise ValueError('Changed pocket inventory at '+point['case_id']+'/'+tag)
      ####
    ####
    files[tag] = b64encode(payload).decode('ascii')
  ####
  return files
####


def _render(data, embedded):
  template = Path(__file__).with_name
  js = template('coverage_surfaces.js').read_text(encoding='utf-8')
  controller = template('coverage_surface_view.js').read_text(encoding='utf-8')
  for marker, value in (('/* GAS_VIEWER */', pockets.VIEWER.read_text(encoding='utf-8')),
                        ('/* EMBEDDED_FIELDS */', embedded)):
    if controller.count(marker) != 1:
      raise ValueError('Missing gas viewer marker '+marker)
    ####
    controller = controller.replace(marker, local.wind.pairs._payload(value))
  ####
  return local.render(
    data,
    button='<button id="inspectGas" class="primary" aria-haspopup="dialog">Inspect in 3D</button>',
    tools=template('coverage_surface_view.html').read_text(encoding='utf-8'),
    logic=js+'\n'+controller,
    standalone=True,
  )
####


def local_data():
  html = local.OUTPUT.read_text(encoding='utf-8')
  return json.loads(html.split('id="local-data">', 1)[1].split('</script>', 1)[0])
####


def assemble(data, jobs, results, *, embedded=False):
  """Write one script per wind field, or embed everything for a small selection."""
  files = {} if embedded else None
  pending = {(key, label, p['wind']) for key, models in data['settings'].items()
             for label, controls in models.items() for p in controls}
  seen = set()
  for (key, label, points), fields in zip(jobs, results, strict=True):
    rows = data['settings'][key][label]
    for point, reference, result in zip(points, rows, fields, strict=True):
      source = point['input_digest_sha256']
      if (source != reference['input_digest_sha256'] or source in seen
          or canonical_digest(local._load(reference['input'])) != source):
        raise ValueError('Repeated or changed input at '+key)
      ####
      seen.add(source)
      pending.remove((key, label, reference['wind']))
      cuts = _field_data(reference, result, data['columns'])
      if files is None:
        script = 'window.plumeDiskAttach('+_json(source)+','+_json(cuts)+');\n'
        yield 'surfaces/'+source+'.js', script
      else:
        files[source] = cuts
      ####
    ####
  ####
  if pending or not seen:
    raise ValueError('Missing one or more plume settings')
  ####
  yield 'index.html', _render(data, files)
####


def restrict(data, settings):
  if not settings:
    return data
  ####
  missing = sorted(set(settings)-set(data['settings']))
  if missing:
    raise ValueError('Unknown nozzle/atmosphere setting '+', '.join(missing))
  ####
  return dict(data, settings={k: v for k, v in data['settings'].items() if k in settings})
####


def write(files, output, *, check=False):
  """Use a fixed ZIP date. Keep all resources relative to the opening page."""
  if not check:
    if output.exists():
      raise FileExistsError(output)
    ####
    with TemporaryDirectory(dir=output.parent) as folder:
      target = Path(folder)/output.name
      _write_files(files, target, check=False)
      # Publish only after every calculation, inventory check and write succeeded.
      # Linking fails if a competing writer has already published the same file.
      output.hardlink_to(target)
    ####
    return
  ####
  _write_files(files, output, check=True)
####


def _write_files(files, output, *, check):
  single = output.suffix == '.html'
  if check and not output.is_file():
    raise ValueError('Missing output '+str(output))
  ####
  if single:
    ((name, page),) = files
    if name != 'index.html':
      raise ValueError('Single file output needs embedded volumes')
    ####
    payload = page.encode('utf-8')
    if check:
      if output.read_bytes() != payload:
        raise ValueError('Changed 3D guide')
      ####
    else:
      with output.open('xb') as target:
        target.write(payload)
      ####
    ####
    return
  ####
  with ZipFile(output, 'r' if check else 'x') as archive:
    names = []
    for name, data in files:
      names.append(name)
      raw = data.encode('utf-8')
      if check:
        if archive.read(name) != raw:
          raise ValueError('Different gas volume data in '+name)
        ####
      else:
        info = ZipInfo(name)
        info.external_attr = 0o100644 << 16
        archive.writestr(info, raw, compress_type=ZIP_DEFLATED)
      ####
    ####
    if archive.namelist() != names or not names or names[-1] != 'index.html':
      raise ValueError('Unexpected archive contents')
    ####
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--output', required=True, type=Path, help='A .zip for the full atlas or .html for selected settings')
  parser.add_argument('--setting', action='append', default=[], help='Select a nozzle/atmosphere such as round-9-0/under')
  parser.add_argument('--check', action='store_true', help='Recalculate and compare every file with the saved guide')
  parser.add_argument('--workers', type=int, default=1)
  args = parser.parse_args()
  if args.output.suffix not in ('.zip', '.html') or (args.output.suffix == '.html' and not args.setting):
    parser.error('Use .zip for a directory of surfaces or .html with --setting for a small standalone guide.')
  ####
  if args.workers < 1 or args.output.exists() != args.check:
    parser.error('Use positive workers and an unused path, or --check with an existing output.')
  ####
  data = restrict(local_data(), args.setting)
  groups = [job for job in local.jobs() if job[0] in data['settings']]
  with ProcessPoolExecutor(max_workers=args.workers) as pool:
    files = assemble(data, groups, pool.map(evaluate, groups), embedded=args.output.suffix == '.html')
    write(files, args.output, check=args.check)
  ####
  print('Checked' if args.check else 'Wrote', len(groups), 'nozzle, atmosphere and pressure combinations in', args.output)
####


if __name__ == '__main__':
  main()
####
