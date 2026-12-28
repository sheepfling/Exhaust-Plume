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

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from exhaust_plume.models.shock_train.mixed import MixedStart, SonicFaceStart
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

conditional_regions.csv contains alternatives for choked openings,
sharp turns and experimental pressure calculations. Use guide_case_id to find the main case and case_id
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
  Primary cells use 64 rings. The bulk model withholds the count
  and distance. Zero cells means the discharge needs no external train.

The exit_ fields give the modeled discharge before mixing. The design_
fields describe ideal choked flow at this geometry and supply pressure.
Use exit_pressure_Pa with ambient_Pa to check the initial pressure
mismatch. In vacuum the reservoir_to_ambient_ratio is null. The nozzle
model does not predict wall separation. An internal shock or an
overexpanded discharge may therefore give unreliable dimensions.

## Separate assumptions for turns, choked exits and pressure recovery

Some cases contain conditional_models, a list of alternative
calculations. They describe the same operating point and do not
replace the main result. Use only one calculation at a time. Every
alternative includes its own input, geometry, regions and assumptions.

* A rejected turn still has no primary geometry. minimum_bend_radii
  limits curvature by reducing air uptake. A positive upstream_m
  means part of the rim extends behind the nozzle exit plane.
* An unresolved sonic exit keeps its bulk estimate. Each of three
  initial expansions assumes a small sonic_log_density_drop and runs ten pressure
  checks from that start. Any resulting cells are conditional. The
  agreement field summarizes all 30 trials across the three starts.
* An experimental pressure result has conditional_pressure set to true.
  Its 32-ring field follows a two-dimensional calculation through the
  near field. mixed_handoff_diameters and buffer_diameters are multiples
  of the exit diameter. Each test must reach pressure decay. The standard
  comparison uses six radial tests from 12 through 64 rings. Four others
  change the handoff, buffer, axial resolution and downstream step individually.
  All use the uncalibrated loss law. Read mixed_start in the main JSON
  for all trial outcomes, including failed calculations with no geometry.
  still_decay_m and wind_decay_m use the same reference pressure solution.
  A sonic_inlet flag identifies direct Mach 1 injection, without a density
  drop. These are additional trials. Preserve the original sonic estimates.
  light_decay_m and breeze_decay_m give paths in 1 and 5 m/s crosswind
  where those controls exist. mixed_continuation records a follow-up
  at a larger iteration limit. The original outcome stays in mixed_start.
  mixed_entrance records the longer direct entrance test or the delayed
  handoff at two cone settings. A delayed cone must pass all 15 trials.
  For large pressure mismatches a failed screen can leave some tests
  unattempted. The startup record keeps the initial trials, any retries
  with gradually applied pressure, and the slower repeats. Two-sided
  iteration may admit transient reverse flow. Every retained solution
  must pass the forward-flow checks. The pressure_model, iteration_limit,
  pressure_ramp_steps_per_ring and axial_relaxation fields identify the
  calculation in conditional_regions.csv. Each field includes its own
  pressure_trials and identifies the selected path_column in assumptions.
  A budget record compares the 75,000 and 300,000 step limits. The
  earlier_completed_cycles field checks the original count at step 75,000.
  A step limit by itself never establishes the end of a train.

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


COFLOW_DOCUMENT = """# Plume regions under four air velocities

Each setting has four independent plume calculations. Use source_id to
match them. coflow_mps is the +x air speed and crosswind_mps is the +y
air speed. The input array wind_mps contains all three components.
reference_guide_id identifies the original still or transverse case.
The additional following stream changes the input and has its own
case_id and digest. The input is a dry-air jet at 800 K total temperature
and 2,026,500 Pa total pressure, with a throat area of 0.01 m².

Use index.csv to find a case under cases/ and regions.csv for all gas
measurements. Join on case_id. The schema is exhaust-plume.regions@1.
The archive covers 369 coupled settings. Use the main guide archive for
the 72 open launches in vacuum or thin atmospheres.

For repeated inlet studies, mixed_start records all four wind outcomes.
A retained conditional_models entry has its own disks, recovery, trials
and gas inventories. The wind outcomes are ordered by still, crosswind,
following and oblique air. Use the selected path_column in assumptions
to read the corresponding pressure end. Each alternative requires all
ten pressure tests, or all 15 for the extended cone. Use guide_case_id
to join conditional_regions.csv to the main case. Select one model
before adding any masses, volumes or energies.

A primary train requires all ten pressure trials. The standard field uses
64 pressure rings. For bulk flow, the solver estimates the geometry
and withholds the pressure count and end. Zero cells denotes a
matched or subsonic exit. Failed pressure trials retain their actual
status. Candidate positions from a single grid do not establish a
pressure endpoint. No new candidates are assigned to a bulk flow.
The final Mach 1 interval refers to the centerline in the nozzle
frame. A pair of zeros means there was no supersonic station.

The whole plume reaches the dilution, temperature and relative speed
limits throughout the section. The 50%, 10%, 5% and 1% summaries are
nested subsets by local mass fraction. Width is normal to the path.
Bounds include the tilted rims. Choose a single partition to add
volumes, masses and energies. The CSV fields first and last are
inclusive indices into the corresponding geometry rows.

""" + '## Draw the surfaces'+DOCUMENT.split('## Draw the surfaces', 1)[1].replace(
    'Wind is along\npositive y.', 'Air moves along +x, +y or both.').replace(
    'Join the guide by the top-level case_id.', 'Use reference_guide_id to locate the related guide case.')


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
    other = other.with_pressure_checks(extended=True)
  ####
  if (canonical_digest(cfg) != entry['input_digest_sha256'] or canonical_digest(other) != data['input_digest_sha256']
      or gas._key(entry['input']) != gas._key(source)
      or any(entry[k] != data[k] for k in ('route', 'status', 'train_status', 'complete_cells', 'shock_end_m'))):
    raise ValueError('Wrong source or pressure result for '+entry['case_id'])
  ####
  trials = [dict(zip(meta['comparison'], t, strict=True)) for t in item['trials']]
  if entry['route'] == 'train' and (len(trials) != len(starts.PRESSURE_KEYS) or any(t['stop'] != fine.DECAY for t in trials)):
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
  # The wind entry may store the same disk coordinates in compact form
  # while the six still-air windows retain their original encoding.
  if (item['windows'] or previous is None or key != previous[0]
      or not np.array_equal(decode_sections(item['sections']), decode_sections(previous[1]))):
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
    if (data['route'] not in ('bulk', 'train') or len(item['trials']) != len(starts.PRESSURE_KEYS)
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


def _field_regions(result, field, cfg):
  """Rebuild both partitions from the same compact measurements as the 3D views."""
  def reading(values, span):
    k = len(METRICS)
    if len(values) != k+len(VOLUME_FIELDS):
      raise ValueError('Changed gas columns')
    ####
    return [values[:k], span, *values[k:k+2], values[k+2:]]
  ####

  readings = {str(f) if f else 'all': reading(v, span)
              for f, v, span in zip(LEVELS, field['fields'], field['spans'], strict=True)}
  if 'core' in field:
    readings['core'] = reading(field['core'], field['core_span'])
  ####
  portions = {k: [*reading(v, None), start] for k, (start, v) in field['parts'].items()}
  cells = []
  first = weak = 0
  for (arc, v, peak, count), last, face in zip(field['cycles'], field['caps'], field['cell_transfers'], strict=True):
    if weak >= 2 or face[:2] != [peak, count] or peak < 0.:
      raise ValueError('Inconsistent pressure history')
    ####
    weak = weak+1 if peak <= cfg.march.pressure_tolerance else 0
    if weak != count:
      raise ValueError('Inconsistent decay count')
    ####
    cells.append([arc, reading(v, [0, first, last]), face])
    first = last
  ####
  if cells and weak != cfg.march.persistence_cells:
    raise ValueError('Incomplete pressure decay')
  ####
  item = dict(readings=readings, portions=portions, cells=cells, sections=field['sections'],
              rimError=field['rim_error_over_width'])
  meta = dict(bounds=BOUNDS, transfers=gas.TRANSFERS)
  geometry, parts, partitions = regions(meta, item, dict(result, regions=[v[:len(METRICS)] for v in field['fields']]))
  return geometry, parts, partitions
####


def _recovery(field):
  events = {k: dict(zip(gas.LOCATIONS, v, strict=True))
            for k, v in zip(gas.RECOVERY, field['recovery'][:3], strict=True)}
  return dict(events, last_supersonic_bracket_m=field['recovery'][3])
####


def _mixed_variant(entry, field, study):
  """Decode the retained inlet calculation only with its own wind and pressure history."""
  from exhaust_plume.models.shock_train.mixed import RampedStart, TwoSidedStart

  cfg = FullPlumeCase.model_validate_json(json.dumps(field['input']), strict=True)
  reference = entry.get('reference_guide_id', entry['case_id'])
  trials = study['pressure_trials']
  count = 15 if study['model'] == 'extended' else 10
  if (not isinstance(cfg.march, MixedStart) or field['guide_id'] != reference
      or field['input_digest_sha256'] != canonical_digest(cfg) or field['case_id'] != cfg.case_id
      or gas._key(entry['input']) != gas._key(field['input']) or entry['status'] != 'modeled'
      or study['status'] != 'conditional' or field['route'] != 'train' or study.get('unattempted')
      or len(trials) != count or len({t['trial'] for t in trials}) != count
      or any(t['stop'] != fine.DECAY or t['caution'] is not False or t['production_allowed'] != 'no' for t in trials)):
    raise ValueError('Changed experimental pressure input at '+reference)
  ####

  paths = [t[study['path_column']] for t in trials]
  counts = [t['completed_cycles'] for t in trials]
  primary, = (t for t in trials if t['trial'] == 'radial-32')
  if (cfg.march.rings != primary['rings'] or cfg.march.rings != 32
      or primary['handoff_D'] != field['mixed_handoff_diameters']
      or (min(paths), max(paths)) != (field['decay_earliest_m'], field['decay_latest_m'])
      or (min(counts), max(counts)) != (field['decay_minimum_cells'], field['decay_maximum_cells'])
      or primary[study['path_column']] != field['shock_end_m'] or len(field['cycles']) != field['complete_cells']
      or primary['completed_cycles'] != field['complete_cells'] or len(field['mixing_checks']) != 3
      or not 0. <= field['cell_error_bound'] <= 1.e-8
      or any(not 0. <= r['flux_bound'] <= 1.e-8 for r in field['mixing_checks'])):
    raise ValueError('Unconfirmed experimental pressure end at '+reference)
  ####

  combined = {**entry, **field, **field['discharge_data']}
  result = {k: combined[k] for k in INFO}
  recovery = None
  if 'coflow_mps' in entry:
    if field['coflow_mps'] != entry['coflow_mps'] or cfg.wind_mps != (entry['coflow_mps'], entry['crosswind_mps'], 0.):
      raise ValueError('Changed air velocity at '+reference)
    ####
    result.update(coflow_mps=cfg.wind_mps[0], wind_coupled=any(cfg.wind_mps), reference_guide_id=reference)
    recovery = _recovery(field)
  ####
  geometry, parts, partitions = _field_regions(result, field, cfg)
  assumptions: dict = dict(conditional_pressure=True, original_input_sha256=entry['input_digest_sha256'],
                     pressure_model=study['model'], protocol_sha256=study['protocol_sha256'],
                     path_column=study['path_column'], iteration_limit=cfg.march.max_iterations,
                     march_step_limit=cfg.march.max_steps,
                     mixed_handoff_diameters=cfg.march.mixed_handoff_diameters, pressure_rings=cfg.march.rings,
                     buffer_diameters=cfg.march.buffer_diameters, cell_error_bound=field['cell_error_bound'])
  if isinstance(cfg.march, SonicFaceStart):
    assumptions.update(sonic_inlet=True)
  ####
  if isinstance(cfg.march, RampedStart):
    assumptions.update(pressure_ramp_steps_per_ring=cfg.march.pressure_ramp_steps_per_ring)
  ####
  if isinstance(cfg.march, TwoSidedStart):
    assumptions.update(axial_relaxation=cfg.march.axial_relaxation)
  ####
  return dict(schema=SCHEMA, **result, input=field['input'], production_allowed=False,
              end_m=parts['all']['end_m'], assumptions=assumptions, pressure_trials=trials,
              mixing_checks=field['mixing_checks'], recovery=recovery, geometry=geometry, regions=parts,
              partitions=partitions)
####


def _attach(value, key, study, field):
  if (field is not None) != (study['status'] == 'conditional') or key in value:
    raise ValueError('Missing or duplicate experimental result for '+value['case_id'])
  ####
  value[key] = study
  if field is not None:
    alternative = _mixed_variant(value, field, study)
    value.setdefault('conditional_models', []).append(alternative)
  ####
####


def _sonic_faces(indexed):
  """Use the original input labels even for gas variants and intermediate wind speeds."""
  from scripts import validate_sonic_entrance as longer, validate_sonic_face as face, validate_sonic_transfer as checked
  from scripts.coverage_sonic_face import longer_study, read_study
  from scripts.validate_sonic_continuation import PLAN as repeat_plan

  data, checks = read_study(indexed.values())
  after, _ = longer_study(data, indexed.values())
  entrances = checked.combined(indexed.values())
  results, repeats, extended = {}, {}, {}
  studies = (('sonic', data, checks['guide_sha256'], results),
             ('continuation', after, sha256(repeat_plan.read_bytes()).hexdigest(), repeats),
             ('entrance', entrances, sha256(longer.PROTOCOL.read_bytes()).hexdigest(), extended))
  if after.keys() & entrances.keys() or not data.keys() >= after.keys() | entrances.keys():
    raise ValueError('Unmatched direct sonic follow-up')
  ####
  for label, tests, digest, target in studies:
    for study in tests.values():
      if study['spacing_ratio'] is not None:
        continue
      ####
      for key, control in study['conditions'].items():
        name = control['case_id']
        entry = indexed[name]
        if (name in target or entry['crosswind_mps'] != int(key) or entry['train_status'] != 'sonic-exit'
            or control['input_sha256'] != entry['input_digest_sha256'] or entry['regions'] != control['bulk']):
          raise ValueError('Unmatched direct sonic control at '+name)
        ####
        record = dict(status=control['status'], sonic_inlet=True, protocol_sha256=digest, model=label,
                      path_column=face.WINDS[int(key)]+'_decay_m', pressure_trials=study['trials'],
                      iteration_limit=study['source']['march']['max_iterations'])
        record['handoff_D'] = study['source']['march']['mixed_handoff_diameters']
        for attempt in ('contact', 'transfer'):
          if attempt in study:
            history = study[attempt]
            record[attempt] = history
            if history['used']:
              record['protocol_sha256'] = history['protocol_sha256']
            ####
          ####
        ####
        target[name] = record, study['fields'].get(key)
      ####
    ####
  ####
  return results, repeats, extended
####


def _mixed_starts(indexed):
  from scripts import coverage_mixed as mixed, coverage_pairs as pairs
  from scripts import validate_mixed_cones as cones, validate_mixed_extremes as outer

  results, extended = {}, {}

  def add(target, source, study, label, digest):
    for speed, suffix in gas.WINDS:
      name = mixed.guide_name(source, study, speed, suffix)
      if name in target or name not in indexed or not mixed.matches_guide(source, study, speed, indexed[name]):
        raise ValueError('Missing experimental reference '+name)
      ####
      field = study['fields'].get(str(int(speed)))
      state = study['status']
      if field is None and state == 'conditional':
        state = 'overlap'
      ####
      check = dict(status=state, protocol_sha256=digest, model=label, path_column=suffix+'_decay_m',
                   pressure_trials=study['trials'])
      for key in ('unattempted', 'startup', 'budget', 'restart'):
        if key in study:
          check[key] = study[key]
        ####
      ####
      target[name] = check, field
    ####
  ####

  digest = mixed.trials.protocol()['digest']
  for source, study in mixed.all_studies():
    add(results, source, study, 'mixed', digest)
  ####
  jobs, entries = outer.available()
  for job in jobs:
    source = job[2].case_id
    study = entries[source]
    pairs._verify_history(source, study, study['fields'], 10)
    add(results, source, study, 'outer', job[-1]['digest'])
  ####
  delayed = cones.read_study()
  for source, study in delayed['launches'].items():
    add(extended, source, study, 'extended', delayed['protocol_sha256'])
  ####
  if any(name not in results or results[name][1] is not None for name in extended):
    raise ValueError('A delayed cone must retain its original failed start')
  ####
  return results, extended
####


def _following_region(entry, field, trials, slot):
  """Keep the wind vector and warped core far boundary attached to their own field."""
  cfg = FullPlumeCase.model_validate_json(json.dumps(field['input']), strict=True)
  ref = field['guide_id']
  if (canonical_digest(cfg) != field['input_digest_sha256'] or field['case_id'] != cfg.case_id
      or cfg.wind_mps != (field['coflow_mps'], field['crosswind_mps'], 0.)
      or (cfg.gas.gamma, cfg.total_temperature_K) != (1.4, 800.)
      or any(entry[k] != field[k] for k in ('nozzle', 'ambient_Pa', 'ambient_K', 'exit_speed_mps',
                                          'crosswind_mps', 'train_status', 'route', 'complete_cells'))
      or (not cfg.wind_mps[0] and entry['input_digest_sha256'] != field['input_digest_sha256'])):
    raise ValueError('Unmatched wind field for '+ref)
  ####
  trial_data = []
  for t in trials:
    mapped = t[(5, 6, 8, 9)[slot]] if slot < 2 or field['route'] == 'train' else None
    trial_data.append(dict(zip(gas.COMPARISON, [*t[:2], *t[3:5], mapped, t[7]], strict=True)))
  ####
  if field['route'] == 'train' and (len(trials) != 10 or any(t['stop'] != fine.DECAY for t in trial_data)
                                   or trial_data[1]['coupled_candidate_m'] != field['shock_end_m']):
    raise ValueError('Unconfirmed pressure end at '+ref)
  ####
  merged = dict(entry, **field)
  result = {k: merged[k] for k in INFO}
  result.update(coflow_mps=cfg.wind_mps[0], wind_coupled=any(cfg.wind_mps), reference_guide_id=ref)
  geometry, parts, partitions = _field_regions(result, field, cfg)
  return dict(schema=SCHEMA, **result, production_allowed=False, input=field['input'],
              end_m=parts['all']['end_m'], pressure_trials=trial_data,
              recovery=_recovery(field),
              cell_error_bound=field['cell_error_bound'], geometry=geometry, regions=parts, partitions=partitions)
####


def wind_documents(case_id=None):
  from scripts import coverage_coflow as study, coverage_inlet_winds as alternatives

  pages = study.read_study()
  comparison = alternatives.read_study(list(alternatives.groups(pages)))
  digest = alternatives.protocol()
  originals = {name: data for name, _, data, _ in _records(study.pairs.SOURCE)
               if data['gamma'] == 1.4 and data['reservoir_K'] == 800.}
  for key, group in pages.items():
    if 'window' in group:
      continue
    ####
    for slot, field in enumerate(group['fields']):
      if case_id and field['case_id'] != case_id:
        continue
      ####
      parent = group['fields'][slot % 2]
      launch = originals[field['guide_id']]
      cfg = FullPlumeCase.model_validate_json(json.dumps(parent['input']), strict=True)
      if (canonical_digest(cfg) != launch['input_digest_sha256']
          or (slot >= 2 and study.following(parent).model_dump(mode='json') != field['input'])):
        raise ValueError('Changed wind reference for '+key)
      ####
      value = _following_region(dict(launch, source_id=key), field, group['trials'], slot)
      if key in comparison:
        attempt = comparison[key]
        check = dict(status=attempt['status'], protocol_sha256=digest, model=attempt['model'],
                     path_column=alternatives.WINDS[slot][1]+'_decay_m', pressure_trials=attempt['trials'],
                     wind_outcomes=attempt['outcomes'])
        _attach(value, 'mixed_start', check, attempt['fields'][slot] if attempt['fields'] else None)
      ####
      yield value
      if case_id:
        return
      ####
    ####
  ####
  if case_id:
    raise ValueError('Unknown four-wind case '+case_id)
  ####
####


def documents(case_id=None):
  indexed = {r['case_id']: r for r in refined.published(guide())}
  if case_id is not None and case_id not in indexed:
    raise ValueError('Unknown guide case '+case_id)
  ####
  selected = indexed.get(case_id)
  options = _alternatives([selected] if selected else indexed.values())
  mixed, extended = _mixed_starts(indexed)
  faces, repeats, entrances = _sonic_faces(indexed)
  if faces.keys() & mixed.keys():
    raise ValueError('A nozzle cannot be both sonic and supersonic')
  ####
  mixed.update(faces)
  extended.update(entrances)
  studies = (('mixed_start', mixed), ('mixed_continuation', repeats), ('mixed_entrance', extended))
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
        for key, records in studies:
          if name in records:
            _attach(value, key, *records.pop(name))
          ####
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
  if any(records for _, records in studies) or options:
    raise ValueError('Unmatched conditional geometry in the archive')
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
    if 'coflow_mps' in model:
      info.update(coflow_mps=model['coflow_mps'], reference_guide_id=model['reference_guide_id'])
    ####
    for key, part in model['regions'].items():
      yield dict(guide_case_id=case['case_id'], case_id=model['case_id'], source_id=case['source_id'],
                 conditional=bool(assumptions), minimum_bend_radii=assumptions.get('minimum_bend_radii'),
                 sonic_log_density_drop=assumptions.get('sonic_log_density_drop'),
                 mixed_handoff_diameters=assumptions.get('mixed_handoff_diameters'),
                 mixed_pressure_rings=assumptions.get('pressure_rings'), sonic_inlet=assumptions.get('sonic_inlet'),
                 iteration_limit=assumptions.get('iteration_limit'), pressure_model=assumptions.get('pressure_model'),
                 march_step_limit=assumptions.get('march_step_limit'),
                 pressure_ramp_steps_per_ring=assumptions.get('pressure_ramp_steps_per_ring'),
                 axial_relaxation=assumptions.get('axial_relaxation'), protocol_sha256=assumptions.get('protocol_sha256'),
                 partition=groups.get(key, 'summary'), region_key=key,
                 cell=int(key[5:]) if key.startswith('cell-') else None,
                 at_least=part.get('at_least', levels.get(key)), below=part.get('below'),
                 **info, **{k: part[k] for k in ('start_m', *METRICS, *VOLUME_FIELDS)},
                 **_spans(part), **{k: part[k] for k in ('first', 'last', 'inner', 'outer')},
                 **{k: part.get(k) for k in gas.TRANSFERS})
    ####
  ####
####


def members(records, *, coflow=False):
  summary, seen = [], set()
  primary, conditional = gas._Table(), gas._Table()
  yield 'README.md', (COFLOW_DOCUMENT if coflow else DOCUMENT).encode()
  columns = (*INFO, 'coflow_mps', 'reference_guide_id') if coflow else INFO
  for case in records:
    name = case['case_id']
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', name) or name.lower() in seen:
      raise ValueError('Invalid or repeated filename '+name)
    ####
    seen.add(name.lower())
    path, content = 'cases/'+name+'.json', _encoded(case)
    region = case['regions'].get('all', {}) if case['end_m'] else {}
    summary.append(dict(file=path, sha256=sha256(content).hexdigest(),
                        conditional_models=len(case.get('conditional_models', [])),
                        mixed_start=case.get('mixed_start', {}).get('status'),
                        mixed_continuation=case.get('mixed_continuation', {}).get('status'),
                        mixed_entrance=case.get('mixed_entrance', {}).get('status'), **{k: case[k] for k in columns},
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


def export(dest, *, case_id=None, check=False, coflow=False):
  source = wind_documents if coflow else documents
  if dest.suffix != ('.json' if case_id else '.zip'):
    raise ValueError('Use .json for one case and .zip for the complete guide')
  ####
  if case_id:
    content = _encoded(next(source(case_id)))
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
  write_archive(dest, members(source(), coflow=coflow), check=check)
####


def write_archive(dest, files, *, check=False):
  """Write a deterministic archive or compare the file names, order and uncompressed contents."""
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
  parser.add_argument('--case-id', help='Write only this solver case to a .json file')
  parser.add_argument('--coflow', action='store_true', help='Use the four-way wind study instead of the main size guide')
  parser.add_argument('--check', action='store_true', help='Compare the existing file to the guide without writing')
  args = parser.parse_args()
  export(args.output, case_id=args.case_id, check=args.check, coflow=args.coflow)
  print(('Checked' if args.check else 'Exported')+f' {args.output} ({args.output.stat().st_size:,} bytes)')
####


if __name__ == '__main__':
  main()
####
