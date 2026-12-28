"""Compare wind from ahead, across and behind a moving vehicle at fixed ground speed."""

from __future__ import annotations

import argparse
import csv
from base64 import b64decode, b64encode
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
import json
from math import isclose, isfinite
import os
from pathlib import Path
from typing import Any
import zlib

from exhaust_plume.models.plume.full_source import WindFrame
from scripts import coverage_counterflow as wind, coverage_signed_inlets as signed, coverage_turnback as turn
from scripts.coverage_matrix import csv_text

ROOT = signed.ROOT.with_name('wind_angles_v1')
PROTOCOL = ROOT/'protocol.json'
CASES = ROOT/'cases.csv'
FACES = ROOT/'handoffs.csv'
CARDINALS = ROOT/'cardinal_winds.csv'
OUTPUT = wind.OUTPUT.with_name('wind_angles.html')
TEMPLATE = Path(__file__).with_suffix('.html')


def protocol():
  raw = PROTOCOL.read_bytes()
  data = json.loads(raw)
  rows = data['cases']
  if (data['schema'] != 'wind-angles-v1' or data['from_degrees'] != [0, 180] or data['production_claim_allowed'] is not False
      or data['ground_wind_mps'] != [25, 30, 50, 100] or data['vehicle_mps'] != [0, 30]
      or len(rows) != len({row['setting'] for row in rows}) or [r['step_deg'] for r in rows] != [1]+[5]*8
      or [r['inlet'] for r in rows] != ['standard']*8+['mixed']):
    raise ValueError('Unexpected vehicle wind study')
  ####
  return dict(data, digest=sha256(raw).hexdigest())
####


def sources(plan):
  wanted = {row['setting']: row for row in plan['cases']}
  controls = {key: dict(fields=points, model='standard') for key, points, _ in wind.air.groups()
              if key in wanted and wanted[key]['inlet'] == 'standard'}
  for key, model, record in signed.groups():
    if key in wanted and model == wanted[key]['inlet']:
      controls[key] = record
    ####
  ####
  if controls.keys() != wanted.keys():
    raise ValueError('Incomplete nozzle and atmosphere controls')
  ####
  return [controls[k] for k in wanted]
####


def groups(plan, inputs):
  for selection, record in zip(plan['cases'], inputs, strict=True):
    if selection['inlet'] != record['model'] or record['fields'][0]['route'] == 'free':
      raise ValueError('Expected an identified pressure model and a coupled atmosphere')
    ####
    for vehicle in plan['vehicle_mps']:
      for air in plan['ground_wind_mps']:
        yield selection, record, vehicle, air
      ####
    ####
  ####
####


def launch(record):
  point = record['fields'][0]
  if record['model'] == 'standard':
    return wind._launch(point)
  ####
  cfg = signed._case(point)
  core = signed._launch(cfg, point)
  if (core.source != wind.discharge(cfg) or len(core.grids) != 1 or core.route != 'train'
      or core.stop != signed.inlet.trials.DECAY or len(core.cells) != point['complete_cells']):
    raise ValueError('Changed conditional nozzle at '+cfg.case_id)
  ####
  return wind._couple(cfg, core)
####


def _across(config, record, transverse):
  if not transverse:
    return None
  ####
  if transverse == turn.OBLIQUE and len(record['fields']) > 1:
    return wind.transverse(record['fields'])
  ####
  return config.with_conditions(crosswind_mps=(transverse, 0.))
####


def _set_frame(item, case, record):
  # Keep the original velocity and its digest even when the remaining
  # scalar inventories have been rounded to publication precision.
  axial, cross, _ = case.wind_mps
  item['case'].update(axial_mps=axial, crosswind_mps=cross, opposing_mps=max(0., -axial))
  if 'custom' in record:
    item['case'].update(persistence_cells=case.march.persistence_cells, pressure_tolerance=case.march.pressure_tolerance,
                        pressure_inlet=record['custom'])
  ####
  if record['model'] != 'standard' and 'parts' in item:
    item['trial_ends'] = signed._ends(case, item['case'], record['trials'])
  ####
####


def direction(group, still, angle):
  selected, record, vehicle, air = group
  frame = WindFrame.from_heading(air, angle, vehicle)
  x, y, _ = frame.relative_mps
  key = selected['setting']
  point = record['fields'][0]
  across = _across(still.case, record, y)
  case = wind._conditions(still.case, x, across)
  if case.wind_mps != frame.relative_mps:
    raise ValueError('Different relative wind at '+key)
  ####
  try:
    forward = wind._one(key, point, still, x, across)
  except turn.SweepOverlapError:
    # A very weak outlet can fail even the first pair of forward disks.
    # Keep the rejected bearing and still test the independent turning path.
    base = wind._base(key, point, max(0., -x))
    forward = dict(case=dict(base, case_id=case.case_id, input_sha256=wind.canonical_digest(case), status='section-overlap'))
  ####
  _set_frame(forward, case, record)
  row: dict[str, Any] = dict(angle=angle, forward=forward)
  if x < 0. and y > 0.:
    other = turn._one(key, point, still, -x, cross=y)
    _set_frame(other, turn.configuration(still.case, -x, cross=y), record)
    row['turn'] = other
  ####
  return row
####


def evaluate(group):
  still = launch(group[1])
  return [direction(group, still, angle) for angle in range(0, 181, group[0]['step_deg'])]
####


def _baseline(group, point, config, raw, frame, control):
  """Match all common pressure trials. A section cut cannot become a mixing endpoint."""
  selected, record, _, _ = group
  x, y, _ = frame.relative_mps
  across = _across(config, record, y)
  item, after = raw['forward'], raw.get('turn')
  row = item['case']
  if (row['setting'] != selected['setting'] or (x, y) != (row['axial_mps'], row['crosswind_mps'])
      or (after is not None) != (x < 0. and y > 0.) or bool(row.get('oblique_turn'))
      or row['parent_sha256'] != point['input_digest_sha256'] or row['production_claim_allowed'] is not False):
    raise ValueError('Different direction or pressure inlet')
  ####
  if row['status'] == 'section-overlap':
    cfg = wind._conditions(config, x, across)
    if (not y or set(item) != {'case'} or row['final_length_m'] is not None
        or row['input_sha256'] != wind.canonical_digest(cfg)):
      raise ValueError('Uncertified forward geometry at '+selected['setting'])
    ####
  else:
    wind._validate(config, point, item, x, across)
  ####
  if 'parts' not in item:
    if row['status'] in ('no-forward-range', 'outside-coflow-range'):
      cfg = wind._conditions(config, x, across)
      row.update(case_id=cfg.case_id, input_sha256=wind.canonical_digest(cfg))
    ####
    if row['final_length_m'] is not None:
      raise ValueError('No field beyond a rejected wind')
    ####
    if after:
      turn._validate(selected['setting'], config, point, after, item, -x, cross=y)
    ####
    return
  ####
  experimental = record['model'] != 'standard'
  common = y in (0., turn.OBLIQUE)
  custom = 'custom' in record
  if common and not custom and x in (0., wind.air.FOLLOWING):
    wind._source_match(control['fields'][(2 if x else 0)+int(bool(y))], item)
  ####
  if experimental:
    row.update(signed._checks(item, record, None), inlet=record['model'])
  elif row['pressure'] == 'train':
    expected = 1+len(config.verification_rings) if custom else 10
    if custom and [t['reference_decay_m'] for t in item['trials']] != control['reference_decay_m']:
      raise ValueError('The uncoupled pressure solution changed during the sweep')
    ####
    wind._check_trials(row, item['trials'], control['trials'], config.march.rings,
                       check_distances=common and not custom, expected=expected)
  elif item.get('trials'):
    raise ValueError('Unexpected pressure evidence')
  ####
  if after:
    if experimental:
      turn._validate(selected['setting'], config, point, after, item, -x, check_trials=signed._turn_same, cross=y)
      if 'parts' in after:
        after['case'].update(signed._checks(after, record, item), inlet=record['model'])
      ####
    else:
      check = partial(turn._check_pressure, expected=1+len(config.verification_rings)) if custom else turn._check_pressure
      turn._validate(selected['setting'], config, point, after, item, -x, cross=y, check_trials=check)
    ####
  ####
####


def _member(item, record):
  c = item['case']
  if 'parts' not in item:
    return dict(case=c)
  ####
  values = []
  if c['pressure'] == 'train':
    if record['model'] == 'standard':
      for row in item['trials']:
        name = f"{row['rings']} rings · step /{row['step_divisor']} · budget ×{row['budget_multiplier']}"
        values.append([name, row['reference_cells'], row['reference_decay_m'], row['axial_decay_m']])
      ####
    else:
      for trial, end in zip(record['trials'], item['trial_ends'], strict=True):
        values.append([trial['trial'], trial['completed_cycles'], trial['reference_decay_m'], end])
      ####
    ####
    if (len(values) != c['pressure_trials'] or len({r[0] for r in values}) != len(values)
        or sum(v[-1] is None for v in values) != c['censored_pressure_trials']):
      raise ValueError('Missing trial at '+c['setting'])
    ####
  ####
  return dict(case=c, sections=wind.sections.compact_sections(item['sections']),
              bounds=item['bounds'], through=item['through'], caps=item['caps'],
              ends=[f['end_m'] for f in item['cycles']], trials=values,
              parts=[[r[k] for k in wind.DETAILS] for r in item['parts']])
####


def pack(group, control, result, cases, faces):
  """Rebuild the relative velocities, verify the native solutions and keep the omitted directions explicit."""
  selected, record, vehicle, air = group
  point = record['fields'][0]
  config = wind.FullPlumeCase.model_validate_json(json.dumps(point['input']), strict=True)
  parent = wind.canonical_digest(config)
  if (parent != point['input_digest_sha256'] or parent != control['fields'][0]['input_digest_sha256']
      or config.wind_speed or not isinstance(config.profile, wind.AlignedMixing) or config.profile.nodes != 128):
    raise ValueError('Changed discharge or mixing control')
  ####
  compressed = []
  for angle, raw in zip(range(0, 181, selected['step_deg']), result, strict=True):
    frame = WindFrame.from_heading(air, angle, vehicle)
    if raw['angle'] != angle or not isclose(frame.relative_mps[1], frame.air_mps[1]):
      raise ValueError('Wrong ground bearing')
    ####
    _baseline(group, point, config, raw, frame, control)
    tag = dict(vehicle_mps=vehicle, wind_mps=air, from_deg=angle, air_x_mps=frame.air_mps[0], air_y_mps=frame.air_mps[1])
    item: dict[str, Any] = dict(angle=angle)
    for label in ('forward', 'turn'):
      if label not in raw:
        continue
      ####
      field = raw[label]
      row = field['case']
      base = dict(tag, path=label, inlet=record['model'])
      cases.append({**base, **row})
      for face in field.get('cycles', []):
        faces.append(dict(base, setting=row['setting'], input_sha256=row['input_sha256'], **face))
      ####
      item[label] = _member(field, record)
    ####
    compressed.append(item)
  ####
  return compressed
####


def _encode(records):
  packed = wind.pairs._payload(records).encode('utf-8')
  return b64encode(zlib.compress(packed)).decode('ascii')
####


def _decode(encoded):
  return json.loads(zlib.decompress(b64decode(encoded, validate=True)))
####


def _controls(plan, inputs):
  existing = wind.air.read_study()
  return {row['setting']: (existing[row['setting']] if row['inlet'] == 'standard' else record)
          for row, record in zip(plan['cases'], inputs, strict=True)}
####


def _cardinals(job, series, *, sizing=False):
  """One directly comparable row per bearing, including open cuts and refused fields."""
  from scripts import coverage_wind_sizes as sizes

  selected, record, vehicle, air = job
  bearings = {0: 'ahead', 90: 'across', 180: 'behind'}
  status = ('status', 'pressure', 'retained_cells', 'shock_end_m', 'retained_m', 'final_length_m',
            'overexpanded', 'cold', 'scale_caution')
  values = ('maximum_diameter_m', 'end_x_m', 'end_drift_m', 'volume_m3',
            *(name for name in wind.DETAILS if name.startswith('volume_mean_')))
  if sizing:
    status, values = sizes.RESULT, sizes.GAS
  ####
  for row in series:
    angle = row['angle']
    if angle not in bearings:
      continue
    ####
    field = row['forward']
    c = field['case']
    if 'turn' in row or c['setting'] != selected['setting']:
      raise ValueError('Unexpected direction in the three-wind comparison')
    ####
    parts = {p[2]: dict(zip(wind.DETAILS, p, strict=True))
             for p in field.get('parts', []) if p[0] in ('retained', 'minimum')}
    line = {k: c[k] for k in sizes.SOURCE}
    line.update(inlet=record['model'], vehicle_mps=vehicle, wind_mps=air, direction=bearings[angle], from_deg=angle,
                axial_mps=c['axial_mps'], crosswind_mps=c['crosswind_mps'])
    line.update({k: c.get(k) for k in status})
    if sizing:
      line.update(altitude_km=selected['altitude_km'], control_sha256=selected['control_sha256'],
                  path='forward', pressure_status=sizes._pressure_status(line))
      core = {p[0]: dict(zip(wind.DETAILS, p, strict=True)) for p in field.get('parts', []) if p[0] == 'remainder'}
      if field.get('ends'):
        core['cell'] = len(field['ends']), field['ends'][-1]
      ####
      line['last_cell_end_m'], line['partial_cell'] = sizes._last_cell(line, core)
    ####
    line.update(ten_measured_m=c.get('ten_end_m'), ten_open=c.get('ten_open'),
                ten_length_m=c['ten_end_m'] if c.get('ten_open') is False else None)
    for label, limit in (('ten', .1), ('retained', None)):
      part = parts[limit] if 'parts' in field else {}
      line.update({label+'_'+name: part.get(name) for name in values})
    ####
    line.update(input_sha256=c['input_sha256'], production_claim_allowed=False)
    yield line
  ####
####


def _study(plan, inputs, results, *, controls=None):
  if controls is None:
    controls = _controls(plan, inputs)
  ####
  cases, faces, cardinals = [], [], []
  settings = {}
  for row, record in zip(plan['cases'], inputs, strict=True):
    point = record['fields'][0]
    source = {k: point[k] for k in wind.overview.LAUNCH}
    settings[row['setting']] = dict(model=record['model'], input=point['input'], source=source,
                                    step=row['step_deg'], series={})
  ####
  for job, result in zip(groups(plan, inputs), results, strict=True):
    selected, _, vehicle, air = job
    key = selected['setting']
    series = pack(job, controls[key], result, cases, faces)
    cardinals.extend(_cardinals(job, series))
    settings[key]['series'][f'{vehicle}/{air}'] = _encode(series)
  ####
  main = [row for row in cases if row['path'] == 'forward']
  expected = len(plan['ground_wind_mps'])*len(plan['vehicle_mps'])*sum(180//s['step_deg']+1 for s in plan['cases'])
  if (len(main) != expected or len({(c['setting'], c['vehicle_mps'], c['wind_mps'], c['from_deg'], c['path']) for c in cases}) != len(cases)
      or sum(r['axial_mps'] < 0. and r['crosswind_mps'] > 0. for r in main) != len(cases)-expected
      or len(faces) != sum(r.get('retained_cells') or 0 for r in cases)):
    raise ValueError('Missing or repeated bearing, turn or pressure handoff')
  ####
  if len(cardinals) != 3*len(plan['vehicle_mps'])*len(plan['ground_wind_mps'])*len(inputs):
    raise ValueError('Expected three cardinal directions per wind and inlet')
  ####
  tables = {CARDINALS: csv_text(cardinals), CASES: csv_text(wind._columns(cases)), FACES: csv_text(faces) if faces else
            'vehicle_mps,wind_mps,from_deg,air_x_mps,air_y_mps,path,inlet,setting,input_sha256,cell,start_m,end_m\n'}
  data: dict[str, Any] = dict(cases=settings, order=list(settings), speeds=plan['ground_wind_mps'], vehicles=plan['vehicle_mps'],
              levels=wind.pairs.LEVELS, keys=wind.pairs.LEVEL_KEYS, names=wind.DETAILS, protocol_sha256=plan['digest'],
              sha256={k.name: sha256(v.encode('utf-8')).hexdigest() for k, v in tables.items()}, production_claim_allowed=False)
  return tables, data
####


def render(data):
  return signed.render(data, template=TEMPLATE)
####


def _records(path, wanted):
  with path.open(encoding='utf-8', newline='') as stream:
    for row in csv.DictReader(stream):
      if row['setting'] in wanted and row.get('oblique_turn') != 'True':
        yield row
      ####
    ####
  ####
####


def _key(row):
  return row['setting'], float(row['axial_mps']), float(row['crosswind_mps'])
####


def compare_controls(data):
  """Check repeated vectors against the independently stored signed-wind reports, trial by trial."""
  standard = {k for k, group in data['cases'].items() if group['model'] == 'standard'}
  mixed = data['cases'].keys()-standard
  previous, checks = {}, {}
  for path, keys in ((wind.CASES, standard), (signed.CASES, mixed)):
    for r in _records(path, keys):
      key = _key(r)
      if key in previous or r['production_claim_allowed'] != 'False':
        raise ValueError('Ambiguous signed-wind reference')
      ####
      previous[key] = r
    ####
  ####
  for r in _records(wind.PRESSURE, standard):
    name = f"{r['rings']} rings · step /{r['step_divisor']} · budget ×{r['budget_multiplier']}"
    checks.setdefault(_key(r), []).append((name, r['reference_cells'], r['reference_decay_m'], r['axial_decay_m']))
  ####
  for r in _records(signed.PRESSURE, mixed):
    for i, (x, y, returning) in enumerate(signed.VECTORS):
      if not returning:
        values = r['trial'], r['completed_cycles'], r['reference_decay_m'], r[signed._vector_name(i)]
        checks.setdefault((r['setting'], x, y), []).append(values)
      ####
    ####
  ####
  count = 0
  for k, group in data['cases'].items():
    for raw in group['series'].values():
      for item in _decode(raw):
        field = item['forward']
        row = field['case']
        key = _key(row)
        if (key[2], key[1]) not in wind.DIRECTIONS:
          continue
        ####
        record = previous.get(key)
        if record is None or key[0] != k or 'parts' not in field:
          raise ValueError('Missing signed control at '+k)
        ####
        trials = [tuple('' if x is None else str(x) for x in trial) for trial in field['trials']]
        if (trials != checks.get(key, []) or any(record.get(name) != ('' if value is None else str(value))
                                                for name, value in row.items())):
          raise ValueError('Changed shared pressure or flow at '+k)
        ####
        count += 1
      ####
    ####
  ####
  return count
####


def assemble(plan, inputs, results, *, controls=None):
  files, data = _study(plan, inputs, results, controls=controls)
  n = compare_controls(data)
  if plan['digest'] != 'pilot' and n != 8*len(inputs):
    raise ValueError('Incomplete ground-wind controls')
  ####
  files[OUTPUT] = render(data)
  return files
####


def publish(files, check):
  signed.publish(files, check)
####


def read(path=OUTPUT):
  plan = protocol()
  page = path.read_text(encoding='utf-8')
  data = json.loads(page.split('id="payload">', 1)[1].split('</script>', 1)[0])
  if (data['order'] != [r['setting'] for r in plan['cases']] or set(data['order']) != data['cases'].keys()
      or data['protocol_sha256'] != plan['digest'] or data['production_claim_allowed'] is not False
      or data['levels'] != list(wind.pairs.LEVELS) or data['keys'] != list(wind.pairs.LEVEL_KEYS)
      or data['speeds'] != plan['ground_wind_mps'] or data['vehicles'] != plan['vehicle_mps']
      or data['names'] != list(wind.DETAILS)
      or data['sha256'] != {k.name: sha256(k.read_bytes()).hexdigest() for k in (CASES, FACES, CARDINALS)}):
    raise ValueError('Changed ground-wind comparison')
  ####
  for selected in plan['cases']:
    k = selected['setting']
    group = data['cases'][k]
    if (group['model'] != selected['inlet'] or group['step'] != selected['step_deg']
        or group['series'].keys() != {f'{v}/{w}' for v in data['vehicles'] for w in data['speeds']}):
      raise ValueError('Changed operating point at '+k)
    ####
    for vehicle in data['vehicles']:
      for air in data['speeds']:
        rows = _decode(group['series'][f'{vehicle}/{air}'])
        for theta, row in zip(range(0, 181, group['step']), rows, strict=True):
          x, y, _ = WindFrame.from_heading(air, theta, vehicle).relative_mps
          if (row['angle'] != theta or ('turn' in row) != (x < 0. and y > 0.)
              or any((m['case']['axial_mps'], m['case']['crosswind_mps']) != (x, y)
                     or m['case']['setting'] != k or m['case']['production_claim_allowed'] is not False
                     or bool(m['case'].get('oblique_turn')) != (mode == 'turn')
                     for mode, m in row.items() if mode != 'angle')):
            raise ValueError('Wrong relative wind at '+k)
          ####
        ####
        yield k, vehicle, air, rows
      ####
    ####
  ####
####


METRICS = ('end_m', 'maximum_diameter_m', 'volume_mean_temperature_K', 'volume_mean_pressure_Pa',
           'volume_mean_mach', 'end_x_m', 'end_drift_m', 'volume_m3', 'volume_mean_exhaust_fraction')


def _measures(field, parent):
  c = field['case']
  if (c['parent_sha256'] != parent['input_digest_sha256'] or c['pressure'] != parent['route']
      or c['source_cells'] != parent['complete_cells'] or c['production_claim_allowed'] is not False):
    raise ValueError('Unrelated heading or pressure inlet')
  ####
  if 'parts' not in field:
    if c['final_length_m'] is not None or c['status'] not in (
        'outside-coflow-range', 'no-forward-range', 'section-overlap', 'reverse-ring-risk', 'turn-before-transfer'):
      raise ValueError('Unsupported direction has a false endpoint')
    ####
    return dict(status=c['status'])
  ####
  items = [dict(zip(wind.DETAILS, p, strict=True)) for p in field['parts'] if p[0] in ('retained', 'minimum')]
  complete = c['axial_mps'] >= 0. or bool(c.get('oblique_turn'))
  if (len(items) != len(wind.pairs.LEVELS) or complete != (c['status'] == 'mixed-to-thresholds')
      or complete != bool(c['final_length_m']) or c['retained_m'] != items[0]['end_m']
      or (complete and c['retained_m'] != c['final_length_m']) or c['ten_end_m'] != items[2]['end_m']
      or c['ten_width_m'] != items[2]['maximum_diameter_m'] or (complete and c['ten_open'])
      or (not complete and c['ten_open'] != field['through'][2]) or (c['pressure'] == 'train' and (
        len(field['trials']) != c['pressure_trials'] or (complete and (not c['shock_end_m'] or c['censored_pressure_trials']))))):
    raise ValueError('Inconsistent wind measurements')
  ####
  values = []
  for level, part in zip(wind.pairs.LEVELS, items, strict=True):
    if ((level or None) != part['at_least'] or not 0. < part['end_m'] <= c['retained_m']
        or any(not isfinite(part[k]) for k in METRICS)):
      raise ValueError('Invalid concentration measures')
    ####
    values.append([part[k] for k in METRICS])
  ####
  keys = ('status', 'input_sha256', 'retained_cells', 'shock_end_m', 'censored_pressure_trials',
          'final_length_m', 'turn_m', 'cold', 'scale_caution', 'overexpanded')
  return dict({k: c[k] for k in keys if k in c}, fields=values, through=field['through'])
####


def sizes(overview, study=None):
  """Offer exact matches in the velocity calculator while keeping withheld angles explicit."""
  result = {}
  for key, v, w, rows in read() if study is None else study:
    mode = rows[0]['forward']['case'].get('inlet', 'standard')
    inlet = overview['standard' if mode == 'standard' else 'alternatives'][key]
    group = result.setdefault(key, dict(model=mode, step=rows[1]['angle'], series={}))
    pair = f'{v}/{w}'
    if mode != inlet.get('model', 'standard') or mode != group['model'] or pair in group['series']:
      raise ValueError('Inconsistent wind series at '+key)
    ####
    parent = inlet['fields'][0]
    values = []
    for theta, row in zip(range(0, 181, group['step']), rows, strict=True):
      if theta != row['angle']:
        raise ValueError('Incorrect angular spacing')
      ####
      values.append([_measures(row[k], parent) for k in ('forward', 'turn') if k in row])
    ####
    group['series'][pair] = values
  ####
  return dict(columns=METRICS, cases=result)
####


def _counts(rows):
  totals = dict(sampled=len(rows), complete=0, retained=0, held=0, ten_closed=0, attempts=0, allowed=0,
                trains=0, checked=0, turned=0)
  for row in rows:
    extension = row.get('turn')
    valid = extension is not None and 'parts' in extension
    result = row['turn'] if valid else row['forward']
    totals['attempts'] += int(extension is not None)
    totals['allowed'] += int(valid)
    if 'parts' not in result:
      totals['held'] += 1
      continue
    ####
    case = result['case']
    if case.get('turn_m'):
      totals['turned'] += 1
    ####
    if case['final_length_m'] is None:
      totals['retained'] += 1
    else:
      totals['complete'] += 1
    ####
    totals['ten_closed'] += int(not case['ten_open'])
    if case['pressure'] == 'train':
      totals['trains'] += 1
      totals['checked'] += int(not case['censored_pressure_trials'])
    ####
  ####
  if totals['held']+totals['complete']+totals['retained'] != totals['sampled']:
    raise ValueError('Inconsistent classifications for wind directions')
  ####
  return totals
####


def roadmap(groups, opposed, study=None):
  """Count each sampled direction once, retaining links to the matching zero-motion cuts."""
  available = {(r['source'], r['speed']): r for r in opposed if not r['cross']}
  if len(available) != sum(not r['cross'] for r in opposed):
    raise ValueError('Repeated direction control')
  ####
  by_group = {r['id']: r for r in groups}
  for g in groups:
    g.update({'angle_'+name: 0 for name in _counts([])})
  ####
  for key, vehicle, air, rows in read() if study is None else study:
    # 30 m/s is an additional wind chosen so a translating nozzle
    # can exactly match it. Attach that series to the same source.
    parent = available[key, air if air in wind.SPEEDS else 25.]
    g = by_group[parent['group']]
    table = parent.setdefault('directions', [])
    if any(r['vehicle'] == vehicle and r['wind'] == air for r in table):
      raise ValueError('Repeated bearing series for '+key)
    ####
    if not vehicle and air in wind.SPEEDS:
      control = rows[-1]['forward']['case']
      exp = control.get('inlet')
      ref = parent.get('signed') if exp else parent
      if (ref is None or ref.get('inlet') != exp or rows[-1]['angle'] != 180
          or control['axial_mps'] != -air or control['crosswind_mps'] != 0.
          or control['ten_end_m'] != ref['path_m' if exp else 'ten_end_m']
          or control['ten_width_m'] != ref['width_m' if exp else 'ten_width_m']
          or control['ten_open'] != ref['open'] or control['retained_cells'] != ref['cells']
          or control['shock_end_m'] != ref['end_m' if exp else 'pressure_end_m']):
        raise ValueError('Different direction and signed cut for '+key)
      ####
      parent['angle_page'] = f'wind_angles.html#{key}/0/{air:g}/180/2/turn/end_m/gas'
      parent['angle_inlet'] = exp or 'standard'
    ####
    totals = _counts(rows)
    table.append(dict(vehicle=vehicle, wind=air, **totals))
    for name, n in totals.items():
      g['angle_'+name] += n
    ####
  ####
####


def summary(opposed):
  cases = [(r['source'], p) for r in opposed for p in r.get('directions', [])]
  sources = {k for k, _ in cases}
  lines = [
    '#### Wind from ahead, across and behind a moving nozzle',
    '',
    'The [direction sweep](coverage/wind_angles.html) holds the wind speed above ground fixed and changes its',
    'bearing from 0° at the nose to 180° at the tail. The axial component relative to the nozzle equals the',
    'vehicle speed plus wind speed times the cosine of the bearing. Only a negative result opposes the jet.',
    '',
    f'The sweep uses {len(sources)} nozzle and atmosphere settings. The round 9∶1 underexpanded case uses 1° steps,',
    'the others 5°. The 4∶1 sea-level case uses the experimental pressure inlet. Each bearing counts once.',
    'A permitted turn takes precedence. A forward cut can still contain the entire 10% region. Held means',
    'no usable section pair. The last column counts primary trains with all numerical checks through decay.',
    '',
    '| Vehicle (m/s) | Wind (m/s) | Bearings | Mixing limits | Forward only | Held | Closed at 10% | Turns accepted / tried | All checks / trains |',
    '|---:|---:|---:|---:|---:|---:|---:|---:|---:|',
  ]
  for vehicle, air in sorted({(p['vehicle'], p['wind']) for _, p in cases}):
    rows = [p for _, p in cases if (p['vehicle'], p['wind']) == (vehicle, air)]
    if len(rows) != len(sources):
      raise ValueError('Unequal direction coverage')
    ####
    n = {k: sum(p[k] for p in rows) for k in _counts([])}
    lines.append(f"| {vehicle:g} | {air:g} | {n['sampled']} | {n['complete']} | {n['retained']} | {n['held']} | "
                 f"{n['ten_closed']} | {n['allowed']} / {n['attempts']} | {n['checked']} / {n['trains']} |")
  ####
  return [*lines, '', 'An accepted extension can finish mixing before the center turns. Counts describe the sampled angles only.',
          'The free plume ignores body contact, wake flow and recirculation. See the',
          '[calculation and control checks](validation/supplements/wind_angles_v1/README.md).', '']
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  plan = protocol()
  inputs = sources(plan)
  with ProcessPoolExecutor(max_workers=int(os.environ.get('PLUME_STUDY_WORKERS', '2'))) as pool:
    publish(assemble(plan, inputs, pool.map(evaluate, groups(plan, inputs))), args.check)
  ####
####


if __name__ == '__main__':
  main()
####
