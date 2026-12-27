"""Export all distinct size-guide settings as ordinary region and disk data.

Use --case-id for one JSON file or omit it for a ZIP with an index. No
new solver runs, WebGL, browser, interpolation or network are required.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts import coverage_bends as bends
from scripts import coverage_fine_pressure as fine
from scripts import coverage_gas as gas
from scripts import coverage_refined as refined
from scripts import coverage_sonic as sonic
from scripts import coverage_sonic_shapes as starts
from scripts import coverage_turn_shapes as turns
from scripts.coverage_density import BOUNDS, DENSITY
from scripts.coverage_expansion import RATIOS
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_resolution import LEVELS, METRICS, TRIALS, trial_case
from scripts.coverage_sections import SURFACES, decode_sections
from scripts.coverage_shapes import guide

SCHEMA = 'exhaust-plume.regions@1'
RADII = dict(zip(SURFACES, ('core_m', 'exhaust_50_m', 'exhaust_10_m', 'exhaust_05_m', 'exhaust_01_m', 'outer_m'), strict=True))
COLUMNS = ('x_m', 'y_m', 'tangent_rad', *RADII.values())
TOTALS = ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'total_enthalpy_J', 'internal_plus_kinetic_energy_J')
INFO = ('case_id', 'source_id', 'shape', 'nozzle', 'throat_m2', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m',
        'ambient_Pa', 'ambient_K', 'geopotential_altitude_km', 'crosswind_mps', 'gamma', 'reservoir_Pa', 'reservoir_K',
        'reservoir_to_ambient_ratio', 'design_mach', 'design_pressure_Pa', 'design_temperature_K', 'design_speed_mps',
        'design_density_kgpm3', 'design_mass_flow_kgps', 'discharge', 'exit_mach', 'exit_pressure_Pa', 'exit_temperature_K',
        'exit_speed_mps', 'exit_density_kgpm3', 'exit_mass_flow_kgps', 'net_thrust_N', 'exit_energy_W',
        'status', 'route', 'extent_status', 'train_status', 'wind_coupled', 'complete_cells',
        'decay_minimum_cells', 'decay_maximum_cells', 'shock_end_m', 'decay_earliest_m', 'decay_latest_m',
        'window_path_m', 'window_width_m', 'uniform_atmosphere_caution', 'low_temperature_caution', 'input_digest_sha256')

VOLUME_FIELDS = ('total_enthalpy_J', 'internal_plus_kinetic_energy_J', *BOUNDS)
OPERATING_POINT = ('nozzle', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m', 'gamma', 'reservoir_K', 'reservoir_Pa',
                   'ambient_Pa', 'ambient_K', 'geopotential_altitude_km', 'crosswind_mps', 'wind_coupled', 'status',
                   'route', 'train_status', 'complete_cells', 'shock_end_m', 'uniform_atmosphere_caution',
                   'low_temperature_caution')

DOCUMENT = """# Full plume geometry and gas properties

Open index.csv to find an input, then open its file under cases/.
Each file uses exhaust-plume.regions@1. Inputs are distinct operating
points. The two winds for a nozzle and atmosphere share a source_id.

Open regions.csv to compare all primary regions without reading JSON.
Filter guide_case_id to one input and partition to bands or core_and_layer.
Either partition fills the whole modeled plume. A row labeled summary
overlaps other regions. For pressure cells, sort numerically by cell.
Match region_key to regions in the JSON file. The path coordinate runs
from start_m to end_m. first and last are indices into geometry.rows
and can include empty disks at the edges of a band. Bounds and span_x_m,
span_y_m and span_z_m describe the gas in nozzle coordinates including
tilted rims. The box enclosing a curved jet can be wider than any disk.

conditional_regions.csv contains only alternatives for choked openings
or sharp bends. Use guide_case_id to find the main case and case_id
to select exactly one alternative in its conditional_models array.
A window row in regions.csv is a finite launch with no mixing endpoint.
Rejected cases stay in index.csv and have no primary region rows.

## Read the result first

* modeled reaches the selected mixing limits. end_m follows the
  centerline, end_x_m is axial reach and end_drift_m is transverse.
  The outer diameter is measured normal to the centerline.
* window retains only initial expansion. Its region named all is
  just that window. These rows have no mixing endpoint or wind coupling.
* rejected has no section or region. The computed turn would overlap.
* train means the pressure trials all reached the decay criterion.
  Listed cells are the 64-ring reference. bulk withholds the count
  and distance. Zero cells means the discharge needs no external train.

The exit_ fields give the modeled discharge before mixing. The design_
fields describe ideal choked flow at this geometry and supply pressure.
Use exit_pressure_Pa with ambient_Pa to check the initial pressure
mismatch. In vacuum the reservoir_to_ambient_ratio is null. The nozzle
model does not predict wall separation. An internal shock or an
overexpanded discharge may therefore give unreliable dimensions.

## Separate assumptions for sharp bends and sonic starts

Some cases contain conditional_models, a list of three alternative
calculations. They describe the same operating point and do not
replace the main result. Use only one calculation at a time. Every
alternative includes its own input, geometry, regions and assumptions.

* A rejected turn still has no primary geometry. minimum_bend_radii
  limits curvature by reducing air uptake. A positive upstream_m
  means part of the rim extends behind the nozzle exit plane.
* An unresolved sonic exit keeps its bulk estimate. Each alternative
  assumes a small sonic_log_density_drop and runs nine pressure
  checks from that start. Any resulting cells are conditional. The
  agreement field summarizes all 27 trials across the three starts.

## Thin-air and vacuum windows

For an open launch, end_m is null. Use window_path_m and window_width_m
for its retained envelope. In initial_expansion.windows each requested
density is relative to the exit. Select one entry. Its straight disks
are [x_m, outer_m] with zero lateral displacement and zero tangent
angle. The gas is all exhaust. A null distance_to_density_m means the
run reached ambient pressure or its continuum limit first. In that case
retained_length_m gives the supported portion only. Each window has
its own still-air input, terminal gas, integrated inventory and limits.
The two wind settings share this calculation. Do not add the windows
together or treat any of them as a mixing endpoint.

## Draw the surfaces

The geometry table gives sampled circular disks in metres. The center
is (x_m, y_m, 0). Positive x points out of the nozzle. Wind is along
positive y. For a disk with tangent angle a, radius r and azimuth b,
add the following vector to its center.

    r * (-sin(a)*cos(b), cos(a)*cos(b), sin(b))

Connect matching azimuths at consecutive sections. Use each region's
outer and inner radius column names. A null inner column means the
axis. Section indices start at zero and include both ends. Equal inner
and outer radii mean zero thickness there. Skip empty spans, collapse
zero-radius rings to tips and cap exposed ends. Consecutive pressure
cells share a disk. A drawing may have separate coincident cap faces.

Use exactly one list under partitions for a volume sum or assembly.
core_and_layer uses individual pressure cells where resolved. bands
uses nonoverlapping local exhaust mass fractions from outside inward.
Each band includes its lower limit and excludes its upper limit. Null
means through pure exhaust. The remaining region keys are overlapping
summaries. An isosurface can end before the whole plume.

## Gas and limitations

Minima, maxima, volume means, masses present and energies come from
the native calculation. Pressure is absolute. The measurements are
not point values on the drawing mesh. The source field 'input' can be
saved on its own for exhaust-plume-visualize --full --config input.json
--split-regions --output-dir result. The input identifier may include
the numerical resolution. Join the guide by the top-level case_id.

These are steady estimates in uniform air with prescribed pressure
damping and air uptake. Cold flags gas below 100 K. Scale warns of a
plume larger than 10% of a local atmospheric scale height. Neither
the model nor the selected mixing limits establish visibility or safety.
"""


def _records(path):
  """Stream one case at a time from the same inputs as the GLB viewer."""
  with path.open(encoding='utf-8') as stream:
    for line in stream:
      if 'id="gas-data">' in line:
        head = line.split('id="gas-data">', 1)[1].removesuffix(',"records":[\n')
        meta = json.loads(head+'}')['meta']
        break
      ####
    else:
      raise ValueError('Missing region study in '+path.name)
    ####
    if meta['surfaces'] != list(SURFACES) or meta['metrics'][:len(METRICS)] != list(METRICS):
      raise ValueError('Changed section or gas columns in '+path.name)
    ####
    for line in stream:
      if line.startswith(']}'):
        return
      ####
      record = json.loads(line.rstrip().removesuffix(','))
      data = dict(zip(meta['layout'], record.pop('values'), strict=True))
      name = record.get('existing') or data['case_id']
      review = meta.get('review', {}).get('changes', {}).get(data['case_id'])
      if review:
        changes, trials, replacement = review
        data.update(changes)
        record['trials'].extend(trials)
        record.update(replacement or {})
      ####
      yield name, meta, data, record
    ####
    raise ValueError('Truncated region study in '+path.name)
  ####
####


def _check_total(whole, parts):
  for k in TOTALS:
    if not isclose(fsum(p[k] for p in parts), whole[k], rel_tol=2.e-7):
      raise ValueError('Region partition fails to recover '+k)
    ####
  ####
####


def _region(meta, q, outer, last, *, inner=None, start=0., first=0):
  fields, ref, enthalpy, energy, bounds, *begin = q
  if ref and ref != [SURFACES.index(outer), first, last]:
    raise ValueError('Wrong region boundaries')
  ####
  if not 0 <= first < last or not enthalpy > energy > 0.:
    raise ValueError('Invalid region extent or energy')
  ####
  return dict(outer=RADII[outer], inner=RADII[inner] if inner else None, first=first, last=last,
              start_m=begin[0] if begin else start, **dict(zip(METRICS, fields[:len(METRICS)], strict=True)),
              **dict(zip(meta['bounds'], bounds, strict=True)),
              total_enthalpy_J=enthalpy, internal_plus_kinetic_energy_J=energy)
####


def regions(meta, item, entry):
  """Attach each gas inventory to the exact disks that bound its preview."""
  readings, cells, portions = item['readings'], item['cells'], item['portions']
  if not readings:
    if item.get('sections') or cells or portions or entry['status'] != 'rejected':
      raise ValueError('Unexpected or missing withheld region')
    ####
    return None, {}, {}
  ####
  sections = decode_sections(item['sections'])
  boundary = len(sections)-1
  if entry['status'] == 'rejected' or readings['all'][1][2] != boundary:
    raise ValueError('Incomplete outer envelope')
  ####
  geometry = dict(columns=COLUMNS, rows=sections.tolist(), maximum_rim_error_over_width=item['rimError'])
  data = {}
  for key, q in readings.items():
    end = q[1][2]
    if end > boundary or (end < boundary and sections[end+1:, 3+SURFACES.index(key)].any()):
      raise ValueError('Region extends beyond last disk')
    ####
    data[key] = _region(meta, q, key, end)
  ####
  if entry['status'] == 'window':
    if cells or portions or set(data) != {'all'} or entry['wind_coupled'] or entry['regions']:
      raise ValueError('Open window cannot have a mixing region')
    ####
    return geometry, data, dict(window=['all'])
  ####
  for f, v in zip(LEVELS, entry['regions'], strict=True):
    key = str(f) if f else 'all'
    if readings[key][0] != v:
      raise ValueError('Gas or geometry differs from the size guide at '+key)
    ####
  ####
  if bool(cells) != (entry['route'] == 'train') or len(cells) != (entry['complete_cells'] or 0):
    raise ValueError('Wrong number of pressure cells')
  ####
  first, arc = 0, 0.
  core = []
  for i, (start, q, transfer) in enumerate(cells, 1):
    last = q[1][2]
    if start != arc or last > boundary:
      raise ValueError('Gap in pressure cell sequence')
    ####
    name = f'cell-{i}'
    part = _region(meta, q, 'core', last, start=start, first=first)
    data[name] = dict(part, **dict(zip(meta['transfers'], transfer, strict=True)))
    first, arc = last, part['end_m']
    core.append(name)
  ####
  if cells:
    if first != data['core']['last'] or arc != entry['shock_end_m']:
      raise ValueError('Pressure cells do not fill the core')
    ####
    _check_total(data['core'], [data[k] for k in core])
  elif 'core' in data:
    core = ['core']
  ####
  data['layer'] = _region(meta, portions['layer'], 'all', boundary, inner='core' if core else None)
  bands = []
  edges = [0., .01, .05, .1, .5]
  for low, high in zip(edges, [*edges[1:], None], strict=True):
    name = f'band-{low:g}'
    outer = str(low) if low else 'all'
    part = _region(meta, portions[str(low)], outer, data[outer]['last'], inner=str(high) if high else None)
    data[name] = dict(part, at_least=low, below=high)
    bands.append(name)
  ####
  partitions = dict(core_and_layer=[*core, 'layer'], bands=bands)
  for keys in partitions.values():
    _check_total(data['all'], [data[k] for k in keys])
  ####
  return geometry, data, partitions
####


def document(entry, meta, data, item) -> dict:
  """Retain the guide input, including its finer trials and the exact guide ID."""
  cfg = FullPlumeCase.model_validate_json(json.dumps(entry['input']), strict=True)
  source = gas._restore(meta['bases'][item['anchor']], data)
  other = FullPlumeCase.model_validate_json(json.dumps(source), strict=True)
  if data['case_id'] in meta.get('review', {}).get('changes', {}):
    if meta['review']['additional'] != refined.additional_trials():
      raise ValueError('Changed resolution of the extra pressure trials')
    ####
    other = other.with_pressure_checks(fine=True)
  ####
  if (canonical_digest(cfg) != entry['input_digest_sha256'] or canonical_digest(other) != data['input_digest_sha256']
      or gas._key(entry['input']) != gas._key(source)
      or any(entry[k] != data[k] for k in ('route', 'status', 'train_status', 'complete_cells', 'shock_end_m'))):
    raise ValueError('Wrong source or pressure result for '+entry['case_id'])
  ####
  trials = [dict(zip(meta['comparison'], t, strict=True)) for t in item['trials']]
  if entry['route'] == 'train' and (len(trials) != 9 or any(t['stop'] != fine.DECAY for t in trials)):
    raise ValueError('Unconfirmed train in published guide')
  ####
  geometry, parts, partitions = regions(meta, item, entry)
  readings = item.get('recovery')
  recovery: dict | None = None
  if readings:
    events = {k: dict(zip(meta['locations'], values, strict=True))
              for k, values in zip(meta['recovery'], readings[:3], strict=True)}
    recovery = dict(events, last_supersonic_bracket_m=readings[3])
  ####
  return dict(schema=SCHEMA, **{k: entry[k] for k in INFO}, production_allowed=False, input=entry['input'],
              end_m=parts['all']['end_m'] if entry['regions'] else None, pressure_trials=trials, recovery=recovery,
              geometry=geometry, regions=parts, partitions=partitions)
####


def _launch_windows(meta, data, item):
  """Keep the original terminal gas and disk geometry at each density request."""
  source = gas._restore(meta['bases'][item['anchor']], data)
  cfg = FullPlumeCase.model_validate_json(json.dumps(source), strict=True)
  if (cfg.wind_speed or canonical_digest(cfg) != data['input_digest_sha256']
      or tuple(meta['density']) != DENSITY or len(item['windows']) != len(RATIOS)
      or item['windows'][-1][1] != item['sections']):
    raise ValueError('Mismatched straight launch')
  ####
  windows = []
  previous = 0.
  for ratio, (values, encoded, digest) in zip(RATIOS, item['windows'], strict=True):
    fields = dict(zip(DENSITY, values, strict=True))
    trial = cfg.with_density_window(ratio)
    rows = decode_sections(encoded)
    length, width = fields['retained_length_m'], fields['max_diameter_m']
    actual, stop = fields['actual_density_ratio'], fields['stop']
    reached = stop == 'density-window'
    if (fields['requested_density_ratio'] != ratio or canonical_digest(trial) != digest
        or stop not in ('density-window', 'ambient-pressure', 'jet-knudsen-limit')
        or not 0. < actual < 1. or (reached and not isclose(actual, ratio, rel_tol=1.e-7))
        or (not reached and actual < ratio*(1.-1.e-7)) or fields['exhaust_mass_kg'] != fields['gas_mass_kg']
        or length < previous or rows[0, 0] != 0. or rows[:, 1:3].any()
        or not (rows[1:, 0] > rows[:-1, 0]).all() or not (rows[:, -1] > 0.).all()
        or not isclose(rows[-1, 0], length, rel_tol=2.e-7)
        or not isclose(2.*max(rows[:, -1]), width, rel_tol=2.e-7)):
      raise ValueError('Inconsistent inventory or density limit at '+str(ratio))
    ####
    windows.append(dict(**fields, distance_to_density_m=length if reached else None,
                        low_temperature_caution=fields['min_temperature_K'] < 100.,
                        input=trial.model_dump(mode='json'), input_digest_sha256=digest,
                        geometry=dict(columns=('x_m', 'outer_m'), rows=rows[:, (0, -1)].tolist())))
    previous = length
  ####
  return windows
####


def _launch(entry, meta, data, item, previous):
  """Wind shares the still-air launch at the same physical source, even for a single-case export."""
  raw = entry['input']
  key = gas._key(dict(raw, wind_mps=(0., 0., 0.)))
  if not data['crosswind_mps']:
    history = _launch_windows(meta, data, item)
    record = dict(still_case_id=entry['case_id'], wind_coupled=False, windows=history)
    return key, item['sections'], record
  ####
  if (item['windows'] or previous is None or key != previous[0] or item['sections'] != previous[1]):
    raise ValueError('Wind setting has no matching straight launch')
  ####
  return previous
####


def _alternatives(entries, folder=COVERAGE):
  """Index separate bend and sonic sensitivity runs by their unmodified guide input."""
  targets = {c['case_id']: c for c in entries if c['route'] == 'rejected' or c['train_status'] == 'sonic-exit'}
  options = {key: {} for key in targets}
  for is_turn, page in ((True, 'turn_shapes.html'), (False, 'sonic_shapes.html')):
    column = 'minimum_bend_radii' if is_turn else 'sonic_log_density_drop'
    expected = {key for key, c in targets.items() if (c['route'] == 'rejected') == is_turn}
    if not expected:
      continue
    ####
    parameters = bends.RADII if is_turn else sonic.DROPS
    for _, meta, data, item in _records(folder/page):
      key = data['original_case_id']
      if key not in expected:
        continue
      ####
      parameter = data[column]
      orig = targets[key]
      if (parameter not in parameters or parameter in options[key] or data['status'] != 'modeled'
          or data['original_input_sha256'] != orig['input_digest_sha256']
          or data['source_id'] != orig['source_id'] or not data['conditional_geometry' if is_turn else 'conditional_launch']
          or bool(meta.get('conditional')) != is_turn or bool(meta.get('sonic')) == is_turn):
        raise ValueError('Unidentified or repeated conditional field for '+key)
      ####
      options[key][parameter] = meta, data, item
    ####
    for key in expected:
      if set(options[key]) != set(parameters):
        raise ValueError('Missing conditional geometry for '+key)
      ####
    ####
  ####
  return options
####


def _variant(entry, meta, data, item):
  """Recreate exactly the assumed parameter change and verify the conditional pressure treatment."""
  if meta.get('conditional'):
    seed = turns._input(entry).with_bend_limit(data['minimum_bend_radii'])
    fields = turns.EXTRA
    if data['route'] != 'subsonic' or item['trials'] or not 0. < data['minimum_uptake_ratio'] <= 1.:
      raise ValueError('Invalid assumed bend')
    ####
  else:
    seed = starts.refined_start(starts._control(entry), data['sonic_log_density_drop'])
    fields = starts.EXTRA
    if (data['route'] not in ('bulk', 'train') or len(item['trials']) != 9
        or (data['route'] == 'train') != all(t[2] == fine.DECAY for t in item['trials'])):
      raise ValueError('Invalid assumed sonic launch')
    ####
  ####
  cfg = trial_case(seed, *TRIALS[-1])
  if (canonical_digest(cfg) != data['input_digest_sha256'] or cfg.case_id != data['case_id']
      or data['original_case_id'] != entry['case_id']):
    raise ValueError('Changed conditional input at '+entry['case_id'])
  ####
  values = [item['readings'][str(f) if f else 'all'][0] for f in LEVELS]
  case = dict(data, input=cfg.model_dump(mode='json'), regions=values)
  value = document(case, meta, data, item)
  value['assumptions'] = {k: data[k] for k in fields}
  return value
####


def documents(case_id=None):
  indexed = {r['case_id']: r for r in refined.published(guide())}
  if case_id is not None and case_id not in indexed:
    raise ValueError('Unknown guide case '+case_id)
  ####
  selected = indexed.get(case_id)
  options = _alternatives([selected] if selected else indexed.values())
  for page in ('gas.html', 'shapes.html'):
    previous = None
    for name, meta, data, item in _records(COVERAGE/page):
      if selected and name != case_id:
        # Load the paired straight launch before its wind case.
        if (selected['status'] != 'window' or data['crosswind_mps']
            or indexed.get(name, {}).get('source_id') != selected['source_id']):
          continue
        ####
      ####
      if name not in indexed:
        raise ValueError('Unexpected or duplicated geometry '+name)
      ####
      try:
        entry = indexed.pop(name)
        value = document(entry, meta, data, item)
        if entry['status'] == 'window':
          previous = _launch(entry, meta, data, item, previous)
          value['initial_expansion'] = previous[2]
        ####
        if case_id is not None and case_id != name:
          continue
        ####
        if name in options:
          value['conditional_models'] = [_variant(entry, *record) for _, record in sorted(options.pop(name).items())]
        ####
        yield value
      except (KeyError, ValueError) as exc:
        raise ValueError(f'{name} has inconsistent geometry: {exc}') from exc
      ####
      if case_id is not None:
        return
      ####
    ####
  ####
  if indexed:
    raise ValueError('Missing geometry for '+(case_id or next(iter(indexed))))
  ####
####


def _encoded(data):
  return (json.dumps(data, separators=(',', ':'), allow_nan=False, sort_keys=True)+'\n').encode()
####


def _spans(region):
  return {f'span_{axis}_m': gas._round(region[f'max_{axis}_m']-region[f'min_{axis}_m']) if region else None
          for axis in 'xyz'}
####


def region_rows(case):
  """One row per named volume. Separate alternatives and identify additive partitions."""
  levels = {str(f): f for f in LEVELS if f}
  for model in (case, *case.get('conditional_models', ())):
    assumptions = model.get('assumptions', {})
    groups = {key: part for part, keys in model['partitions'].items() for key in keys}
    info = {k: model[k] for k in OPERATING_POINT}
    for key, part in model['regions'].items():
      yield dict(guide_case_id=case['case_id'], case_id=model['case_id'], source_id=case['source_id'],
                 conditional=bool(assumptions), minimum_bend_radii=assumptions.get('minimum_bend_radii'),
                 sonic_log_density_drop=assumptions.get('sonic_log_density_drop'),
                 partition=groups.get(key, 'summary'), region_key=key,
                 cell=int(key[5:]) if key.startswith('cell-') else None,
                 at_least=part.get('at_least', levels.get(key)), below=part.get('below'),
                 **info, **{k: part[k] for k in ('start_m', *METRICS, *VOLUME_FIELDS)},
                 **_spans(part), **{k: part[k] for k in ('first', 'last', 'inner', 'outer')},
                 **{k: part.get(k) for k in gas.TRANSFERS})
    ####
  ####
####


def members(records):
  summary, seen = [], set()
  primary, conditional = gas._Table(), gas._Table()
  yield 'README.md', DOCUMENT.encode()
  for case in records:
    name = case['case_id']
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', name) or name.lower() in seen:
      raise ValueError('Invalid or repeated filename '+name)
    ####
    seen.add(name.lower())
    path, content = 'cases/'+name+'.json', _encoded(case)
    region = case['regions'].get('all', {}) if case['end_m'] else {}
    summary.append(dict(file=path, sha256=sha256(content).hexdigest(),
                        conditional_models=len(case.get('conditional_models', [])), **{k: case[k] for k in INFO},
                        **{k: region.get(k) for k in (*METRICS, *VOLUME_FIELDS)}, **_spans(region)))
    for row in region_rows(case):
      (conditional if row['conditional'] else primary).append(row)
    ####
    yield path, content
  ####
  if not summary:
    raise ValueError('No plume data to export')
  ####
  yield 'index.csv', csv_text(summary).encode()
  for name, table in (('regions.csv', primary), ('conditional_regions.csv', conditional)):
    if table.count:
      yield name, table.buffer.getvalue().encode()
      table.buffer.close()
    ####
  ####
####


@contextmanager
def _staged(dest):
  dest.parent.mkdir(exist_ok=True, parents=True)
  temp = None
  try:
    with NamedTemporaryFile(dir=dest.parent, delete=False) as f:
      temp = Path(f.name)
    ####
    yield temp
    temp.replace(dest)
  finally:
    if temp is not None:
      temp.unlink(missing_ok=True)
    ####
  ####
####


def export(dest, *, case_id=None, check=False):
  if dest.suffix != ('.json' if case_id else '.zip'):
    raise ValueError('Use .json for one case and .zip for the complete guide')
  ####
  if case_id:
    content = _encoded(next(documents(case_id)))
    if check:
      if dest.read_bytes() != content:
        raise ValueError('Out-of-date case '+case_id)
      ####
    else:
      with _staged(dest) as tmp:
        tmp.write_bytes(content)
      ####
    ####
    return
  ####
  files = members(documents())
  if check:
    with ZipFile(dest) as archive:
      for info, (name, content) in zip(archive.infolist(), files, strict=True):
        if info.filename != name or archive.read(info) != content:
          raise ValueError('Stale or incorrect file '+name)
        ####
      ####
    ####
  else:
    with _staged(dest) as tmp:
      with ZipFile(tmp, 'w') as archive:
        for name, content in files:
          archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED, compresslevel=5)
        ####
      ####
    ####
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--output', type=Path, required=True)
  parser.add_argument('--case-id', help='Write only this size-guide case to a .json file')
  parser.add_argument('--check', action='store_true', help='Compare the existing file to the guide without writing')
  args = parser.parse_args()
  export(args.output, case_id=args.case_id, check=args.check)
  print(('Checked' if args.check else 'Exported')+f' {args.output} ({args.output.stat().st_size:,} bytes)')
####


if __name__ == '__main__':
  main()
####
