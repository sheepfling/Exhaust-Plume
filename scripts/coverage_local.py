"""Find gas by local state on the same fields as the wind and pressure comparisons.

Each sweep has one primary field. Experimental inlets are additional
choices for two or four wind vectors. The last open expansion window supplies
a finite observation domain, without a claim of recovery. Every replay
must reproduce the parent input, geometry and integrated gas quantities.
"""

from __future__ import annotations

import argparse
from base64 import b64encode
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from dataclasses import asdict
import json
from math import isclose
import os
from pathlib import Path
import zlib

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products._gas_components import components
from exhaust_plume.products.full_regions import _FIELDS
from exhaust_plume.products.plume_inventory import spatial_inventory
from exhaust_plume.products.plume_thresholds import GasLimit, _section_outline, _selection, _strips
from scripts import coverage_coflow as wind, coverage_inlet_winds as inlets
from scripts import validate_mixed_extremes as outer
from scripts import coverage_extent as extent
from scripts import coverage_mixed as mixed
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_resolution import LEVELS

OUTPUT = COVERAGE/'local.html'
TABLE = COVERAGE/'local_v1.csv'
POCKETS = COVERAGE/'pockets_v1.csv'
TEMPLATE = Path(__file__).with_suffix('.html')
LIMITS = {
  'whole': GasLimit('density_kgpm3', 'gt', 0.),
  'exhaust': GasLimit('exhaust_fraction', 'ge', .1),
  'mach': GasLimit('mach', 'gt', 1.),
  'hot': GasLimit('temperature_K', 'ge', 500.),
  'warm': GasLimit('temperature_excess_K', 'ge', 100.),
  'heated': GasLimit('temperature_excess_K', 'gt', 10.),
  'cold': GasLimit('temperature_excess_K', 'lt', -10.),
  'pressure': GasLimit('pressure_departure', 'gt', .01),
  'compression': GasLimit('pressure_ratio', 'gt', 1.08),
}
RELATIVE = ('pressure', 'compression', 'warm', 'heated', 'cold')
FIELDS = [k for k, _ in _FIELDS]
WINDS = ('still', 'cross', 'following', 'oblique')
ENVELOPE = ('decay_minimum_cells', 'decay_maximum_cells', 'decay_earliest_m', 'decay_latest_m',
            'discharge', 'exit_mach', 'exit_pressure_Pa', 'ambient_knudsen', 'maximum_core_knudsen')


def _load(value):
  return FullPlumeCase.model_validate_json(json.dumps(value), strict=True)
####


def _controls(key, group):
  if 'window' in group:
    item = group['window']
    final = item['windows'][-1]
    if item['route'] != 'free' or final['target'] != .0001:
      raise ValueError('Missing retained density window at '+key)
    ####
    return [dict(item, input=final['input'], case_id=final['input']['case_id'],
                 input_digest_sha256=final['digest'], fields=[final['fields']],
                 low_temperature_caution=final['cold'], extent_status=final['status'])]
  ####
  return group['fields']
####


def _cell_data(point):
  """Carry pressure boundaries and the unmixed cell inventories on the same arc as the gas cuts."""
  cells = point.get('cycles') or []
  handoffs = point.get('cell_transfers') or []
  expected = point['complete_cells'] or 0
  if (expected != len(cells) or expected != len(handoffs) or bool(cells) != (point['route'] == 'train')
      or (cells and ([c[-1] for c in cells[-2:]] != [1, 2] or cells[-1][1][0] != point['shock_end_m']))):
    raise ValueError('Missing pressure boundaries at '+point['case_id'])
  ####
  path = 0.
  result = []
  for (start, state, peak, quiet), transfer in zip(cells, handoffs, strict=True):
    if (start != path or state[0] <= start or len(state) != len(wind.pairs.COLUMNS)
        or len(transfer) != len(wind.gas.TRANSFERS) or [peak, quiet] != list(transfer[:2])):
      raise ValueError('Mismatched pressure transfer at '+point['case_id'])
    ####
    result.append([start, state, transfer])
    path = state[0]
  ####
  return result
####


def _job(key, label, points):
  info = ('case_id', 'guide_id', 'input_digest_sha256', 'input', 'route', 'train_status', 'complete_cells', 'shock_end_m',
          'ambient_Pa', 'ambient_K', 'area_ratio', 'nozzle', 'exit_diameter_m', 'uniform_atmosphere_caution',
          'low_temperature_caution', 'extent_status', 'crosswind_mps', *ENVELOPE)
  return key, label, [dict({k: r[k] for k in info}, whole=r['fields'][0][:7], cells=_cell_data(r),
                           exhaust=r['fields'][LEVELS.index(.1)][:7] if r['route'] != 'free' else None) for r in points]
####


def _choices(primary, references):
  """Only attach an alternative to the same discharge, atmosphere and wind."""
  for label, data in references:
    for tag, study in data.items():
      fields = study['fields']
      if not fields or tag+'-still' not in primary:
        continue
      ####
      key, controls = primary[tag+'-still']
      alternatives = []
      for speed, base in zip(('0', '50'), controls[:2], strict=True):
        if speed not in fields:
          continue
        ####
        other = fields[speed]
        if (study['status'] != 'conditional' or len(study['trials']) != (15 if label == 'extended' else 10)
            or any(t['stop'] != mixed.trials.DECAY for t in study['trials'])
            or wind.gas._key(other['input']) != wind.gas._key(base['input'])
            or other['route'] != 'train' or other['crosswind_mps'] != int(speed)):
          raise ValueError('Invalid alternate pressure solution at '+key)
        ####
        alternatives.append(other)
      ####
      yield _job(key, label, alternatives)
    ####
  ####
####


def jobs():
  study = wind.read_study()
  for key, group in study.items():
    yield _job(key, 'standard', _controls(key, group))
  ####
  eligible = list(inlets.groups(study))
  series = inlets.read_study(eligible)
  for key, label, _, _, controls in eligible:
    yield _job(key, label, series[key]['fields'] or controls)
  ####
####


def _outline(flow, runs, owners):
  if not len(runs):
    return None
  ####
  scale, _, axis, loops = _section_outline(flow, runs)
  # The plot stores integer projected coordinates. The maximum rounding
  # in either direction is 1/64 px at each plot's native scale.
  step = 1./(32.*scale)

  def encode(points):
    return np.rint(points/step).astype(int).ravel().tolist()
  ####

  drawing = [step, encode(axis), *[[encode(loop) for loop in region] for region in loops]]
  if max(owners) > 1:
    labels = [[], []]
    for indices in _strips(runs):
      i = indices[0]
      labels[int(runs[i, 1])].extend([owners[i], owners[i]])
    ####
    drawing.append(labels)
  ####
  return drawing
####


def _metrics(s, reaches_edge, *, full_precision=False):
  row = {k: s[k] for k in ('start_m', 'end_m', 'occupied_path_m', 'maximum_diameter_m', 'volume_m3', 'gas_mass_kg',
                            'exhaust_mass_kg', 'end_drift_m')}
  last = s['end_center_m']
  row.update(end_x_m=last[0] if last else None, intervals=len(s['intervals_m']), reaches_edge=reaches_edge)
  for side in ('min', 'max'):
    bounds = s['bounds_'+side+'_m']
    row.update({side+'_'+axis+'_m': bounds[i] if bounds else None for i, axis in enumerate('xyz')})
  ####
  for name in FIELDS:
    vals = s['fields'][name] if s['fields'] else (None, None, None)
    row.update({stat+'_'+name: val for stat, val in zip(('min', 'volume_mean', 'max'), vals, strict=True)})
  ####
  return row if full_precision else _round(row)
####


def _measure(flow, tag, limit, inventory):
  report, runs = _selection(flow, (limit,), inventory)
  s = report['summary']
  owners, pieces = components(flow, runs.tolist(), inventory, s)
  pockets = [_metrics(part, part['end_m'] == report['retained_to_m']) for part in pieces] if len(pieces) > 1 else []
  row = _metrics(s, report['reaches_retained_edge'])
  return dict(tag=tag, metrics=row, spans=_round(s['intervals_m']), plot=_outline(flow, runs, owners), pockets=pockets)
####


def _verify_total(point, selection):
  tag, row = selection['tag'], selection['metrics']
  expected = point[tag]
  if expected is None:
    expected = point['whole']
  ####
  keys = ('end_m', 'maximum_diameter_m', 'volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'end_x_m', 'end_drift_m')
  for k, control in zip(keys, expected, strict=True):
    if row[k] is None or not isclose(control, row[k], rel_tol=3.e-7, abs_tol=1.e-10):
      raise ValueError(f'Changed {tag} {k} at {point["case_id"]} ({row[k]} vs {control})')
    ####
  ####
####


def _replay(point, core):
  case = _load(point['input'])
  if (case.case_id != point['case_id'] or canonical_digest(case) != point['input_digest_sha256']
      or core.source != discharge(case) or core.route != point['route'] or core.stop != point['train_status']
      or len(core.cells) != (point['complete_cells'] or 0)):
    raise ValueError('Cannot reproduce '+point['case_id'])
  ####
  flow = _couple(case, core)
  if (core.route != 'free' and not flow.end_m) or (
      core.route == 'free' and (flow.stop != point['extent_status'] or case.wind_speed)):
    raise ValueError('Incomplete gas recovery or window at '+point['case_id'])
  ####
  if core.route == 'train' and (not flow.shock_end_m or not isclose(flow.shock_end_m, point['shock_end_m'], rel_tol=3.e-7)):
    raise ValueError('Changed last pressure cycle at '+point['case_id'])
  ####
  return flow
####


def _field(point, core):
  flow = _replay(point, core)
  case = flow.case
  inventory = spatial_inventory(flow, ())
  selections = {}
  for tag, limit in LIMITS.items():
    if not case.ambient_pressure_Pa and tag in RELATIVE:
      continue
    ####
    selection = _measure(flow, tag, limit, inventory)
    if tag in ('whole', 'exhaust'):
      _verify_total(point, selection)
    ####
    selections[tag] = selection
  ####
  index = int(bool(case.crosswind_speed))+2*int(bool(case.wind_mps[0]))
  return dict(wind=WINDS[index], input_sha256=point['input_digest_sha256'], stop=flow.stop, selections=selections)
####


def evaluate(job):
  key, label, points = job
  point = points[0]
  # An open expansion has an unknown pressure count in the guide.
  # It contains zero *computed* cycles in this finite density window.
  replay = dict(point, complete_cells=point['complete_cells'] or 0)
  core = extent._launch(_load(point['input']), replay)
  return key, label, [_field(item, core) for item in points]
####


def _check_pockets(choice):
  parts, plot, total = choice['pockets'], choice['plot'], choice['metrics']
  if not parts:
    if total['intervals'] > 1 or (plot and len(plot) != 4):
      raise ValueError('Missing gas components')
    ####
    return
  ####
  if (not plot or len(plot) != 5 or len(parts) < max(2, total['intervals'])
      or list(map(len, plot[4])) != list(map(len, plot[2:4]))
      or {i for ids in plot[4] for i in ids} != set(range(1, len(parts)+1))):
    raise ValueError('Incomplete component ownership')
  ####
  for m in parts:
    if (m['intervals'] != 1 or not total['start_m'] <= m['start_m'] < m['end_m'] <= total['end_m']
        or not 0 < m['maximum_diameter_m'] <= total['maximum_diameter_m']
        or not 0. < m['volume_m3'] <= total['volume_m3'] or not 0. <= m['exhaust_mass_kg'] <= m['gas_mass_kg']
        or any(not total['min_'+k] <= m['min_'+k] <= m['volume_mean_'+k] <= m['max_'+k] <= total['max_'+k] for k in FIELDS)):
      raise ValueError('Invalid gas component')
    ####
  ####
  for k in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
    if not isclose(sum(m[k] for m in parts), total[k], rel_tol=2.e-7):
      raise ValueError('Disconnected components disagree on '+k)
    ####
  ####
####


def _verify(point, item):
  """Check the geometry, cut, mass and field ranges before assembling any table."""
  case = _load(point['input'])
  expected = tuple(k for k in LIMITS if case.ambient_pressure_Pa or k not in RELATIVE)
  data = item['selections']
  if (tuple(data) != expected or item['input_sha256'] != canonical_digest(case)
      or canonical_digest(case) != point['input_digest_sha256'] or case.case_id != point['case_id']
      or item['stop'] != point['extent_status'] or point['ambient_Pa'] != _round(case.ambient_pressure_Pa)
      or point['ambient_K'] != _round(case.ambient_temperature_K)):
    raise ValueError('Wrong gas selections or state at '+point['case_id'])
  ####
  for name in ('whole', 'exhaust'):
    _verify_total(point, data[name])
  ####
  full = data['whole']['metrics']
  for tag, choice in data.items():
    m, spans, plot = choice['metrics'], choice['spans'], choice['plot']
    if (choice['tag'] != tag or m['intervals'] != len(spans) or bool(plot) != bool(spans)
        or m['volume_m3'] < 0. or m['volume_m3'] > full['volume_m3']
        or m['gas_mass_kg'] > full['gas_mass_kg'] or m['exhaust_mass_kg'] > m['gas_mass_kg']):
      raise ValueError('Incorrect gas partition at '+point['case_id'])
    ####
    _check_pockets(choice)
    if not spans:
      if (any(m[k] for k in ('reaches_edge', 'volume_m3', 'gas_mass_kg', 'exhaust_mass_kg',
                             'maximum_diameter_m', 'occupied_path_m'))
          or any(m[k] is not None for k in ('end_m', 'start_m', 'end_drift_m', 'volume_mean_mach'))):
        raise ValueError('An empty selection has a state')
      ####
      continue
    ####
    duration = sum(y-x for x, y in spans)
    if (any(a < 0 or b <= a or b > full['end_m'] for a, b in spans)
        or any(x[1] > y[0] for x, y in zip(spans, spans[1:]))
        or m['start_m'] != spans[0][0] or m['end_m'] != spans[-1][1]
        or not isclose(duration, m['occupied_path_m'], abs_tol=full['end_m']*len(spans)*2.e-7)
        or not 0. < m['maximum_diameter_m'] <= full['maximum_diameter_m']
        or m['volume_m3'] <= 0. or m['gas_mass_kg'] <= 0. or m['exhaust_mass_kg'] < 0.
        or (m['reaches_edge'] and m['end_m'] != full['end_m'])
        or any(not m['min_'+k] <= m['volume_mean_'+k] <= m['max_'+k] for k in FIELDS)
        or not plot or len(plot) not in (4, 5) or plot[0] <= 0. or len(plot[1]) < 4
        or not (plot[2] or plot[3]) or any(len(chain) < 8 or len(chain)%2 for paths in plot[2:4] for chain in paths)):
      raise ValueError('Invalid volume, plot or intervals at '+point['case_id']+' '+tag)
    ####
  ####
  for subset, superset in (('compression', 'pressure'), ('warm', 'heated')):
    if subset in data and data[subset]['metrics']['volume_m3'] > data[superset]['metrics']['volume_m3']:
      raise ValueError('Inconsistent nested selections')
    ####
  ####
####


def _encode(data):
  """Delta-code each integer path independently before compressing the section."""

  def path(points):
    return points[:2]+[a-b for a, b in zip(points[2:], points[:-2], strict=True)]
  ####

  # Do not difference the scale or the component numbers. Reset both
  # coordinates at every loop so distant pockets remain independent.
  drawing = [data[0], path(data[1]), *[[path(loop) for loop in region] for region in data[2:4]], *data[4:]]
  raw = json.dumps({'deltas': drawing}, separators=(',', ':'), allow_nan=False).encode()
  return b64encode(zlib.compress(raw)).decode('ascii')
####


def render(data, *, button='', tools='', logic='', standalone=False):
  links = (
    ' · <a href="pairs.html" id="pair">Nozzle comparison</a>'
    ' · <a href="coflow.html" id="flow">Air motion and 3D sections</a>'
    ' · <a href="index.html">Coverage matrix</a>'
  )
  page = TEMPLATE.read_text(encoding='utf-8')
  for marker, value in (
      ('/* WIND_STYLES */', TEMPLATE.with_name('coverage_winds.css').read_text(encoding='utf-8').rstrip()),
      ('<!-- GUIDE_LINKS -->', ' · Offline 3D edition' if standalone else links),
      ('<!-- SURFACE_BUTTON -->', button), ('<!-- SURFACE_TOOLS -->', tools), ('/* SURFACE_LOGIC */', logic),
      ('/* LOCAL_DATA */', wind.pairs._payload(data))):
    if page.count(marker) != 1:
      raise ValueError('Unexpected number of '+marker+' markers')
    ####
    page = page.replace(marker, value)
  ####
  if len(page.encode('utf-8')) >= 100*1024**2:
    raise ValueError('Local section viewer exceeds the distribution size limit')
  ####
  return page
####


def assemble(groups, results, *, complete=True):
  series: dict[str, dict] = {}
  rows: list[dict] = []
  components_table: list[dict] = []
  counts: Counter = Counter()
  columns: list[str] = []
  flags = ('case_id', 'input_digest_sha256', 'route', 'train_status', 'complete_cells', 'shock_end_m',
           'ambient_Pa', 'ambient_K', 'exit_diameter_m', 'uniform_atmosphere_caution', 'low_temperature_caution', *ENVELOPE)
  for (key, label, controls), (name, model, fields) in zip(groups, results, strict=True):
    samples = series.setdefault(key, {})
    if name != key or label != model or label in samples or not fields:
      raise ValueError('Repeated or mismatched local study at '+key)
    ####
    design, atmosphere = key.split('/')
    values = []
    for i, (point, item) in enumerate(zip(controls, fields, strict=True)):
      _verify(point, item)
      if item['wind'] != WINDS[i] or point['input']['wind_mps'] != [50.*(i//2), 50.*(i%2), 0.]:
        raise ValueError('Wrong wind vector for '+point['case_id'])
      ####
      if point['route'] == 'train':
        if (not point['decay_minimum_cells'] <= point['complete_cells'] <= point['decay_maximum_cells']
            or not 0. < point['decay_earliest_m'] <= point['shock_end_m'] <= point['decay_latest_m']):
          raise ValueError('Pressure field outside its trial range at '+key)
        ####
      elif any(point[k] is not None for k in ENVELOPE[:4]):
        raise ValueError('Unsupported pressure endpoints at '+key)
      ####
      description = dict(wind=item['wind'], coflow_mps=50*(i//2), crosswind_mps=50*(i%2),
                         **{k: point[k] for k in flags}, stop=item['stop'])
      entries = {}
      for tag, part in item['selections'].items():
        row = part['metrics']
        if not columns:
          columns = list(row)
        ####
        if columns != list(row):
          raise ValueError('Inconsistent local gas columns')
        ####
        parts = part['pockets']
        desc = dict(design=design, atmosphere=atmosphere, model=label, **description, selection=tag, **asdict(LIMITS[tag]))
        inventory = parts or ([row] if part['spans'] else [])
        rows.append(dict(**desc, components=len(inventory), **row, production_claim_allowed=False))
        for number, pocket in enumerate(inventory, 1):
          components_table.append(dict(**desc, component=number, **pocket, production_claim_allowed=False))
        ####
        entries[tag] = [list(row.values()), part['spans'], _encode(part['plot']) if part['plot'] else None,
                        [[p[k] for k in columns] for p in parts]]
      ####
      values.append(dict(description, input=point['input'], readings=entries, cells=point['cells']))
      counts[label] += 1
    ####
    samples[label] = values
  ####
  if complete:
    sources = Counter(k for launch in series.values() for k in launch)
    expected = sum(bool(r['fields']) for r in outer.available()[1].values())
    if (counts['standard'] != 1548 or sources != Counter(standard=441, mixed=123, sonic=1, extended=2, outer=expected)
        or len(series) != 441 or len(rows) != sum(counts.values())*len(LIMITS)-21*len(RELATIVE)
        or any(len(data) not in (2, 4) for v in series.values() for k, data in v.items() if k != 'standard')):
      raise ValueError('The nozzle, wind or atmosphere coverage changed')
    ####
  ####
  data = dict(settings=series, columns=columns, cell_columns=wind.pairs.COLUMNS, transfer_columns=wind.gas.TRANSFERS,
              limits={k: asdict(lim) for k, lim in LIMITS.items()},
              gamma=1.4, temperature_K=800., release=False)
  return {TABLE: csv_text(rows), POCKETS: csv_text(components_table), OUTPUT: render(data)}
####


def roadmap(groups, estimates, *, inputs=None, table=TABLE):
  """Attach gas cuts to their parent settings without counting the same nozzle twice."""
  by_id = {r['case_id']: r for r in estimates}
  index = {g['id']: g for g in groups}
  for g in groups:
    g.update(local_fields=0, local_alternatives=0, local_attempts=0, local_outputs=0, local_gaps=0, local_components=0, local_disjoint=0)
  ####
  if inputs is None:
    inputs = jobs()
  ####
  parents = {}
  records = []
  with table.open(encoding='utf-8') as stream:
    rows = csv.DictReader(stream)
    for key, label, controls in inputs:
      for slot, point in enumerate(controls):
        if label == 'standard':
          guide = by_id[point['guide_id']]
          if (guide['shape'] != ('curved' if slot%2 else 'straight') or guide['route'] != point['route']
              or guide['status'] != ('window' if point['route'] == 'free' else 'modeled')):
            raise ValueError('Changed local field parent at '+key)
          ####
          parents[key, slot] = guide['group']
        ####
        g = index[parents[key, slot]]
        # The two diagnostic cones share primary settings. Verify every
        # row but leave their after-the-fact trials out of coverage totals.
        if label == 'extended':
          g = g.copy()
        ####
        g['local_fields'] += 1
        g['local_alternatives'] += int(label != 'standard')
        item: dict = dict(group=g['id'], setting=key, model=label, wind=WINDS[slot], route=point['route'],
                    cells=point['complete_cells'], shock_end_m=point['shock_end_m'],
                    mach_m=None, warm_m=None, pressure_m=None, peak_mach=None, peak_temperature_K=None,
                    max_intervals=0, max_pockets=0, pocket_cut=None)
        for tag, limit in LIMITS.items():
          if tag in RELATIVE and not point['ambient_Pa']:
            continue
          ####
          r = next(rows, None)
          if (not r or r['selection'] != tag or r['model'] != label or r['wind'] != WINDS[slot]
              or r['design']+'/'+r['atmosphere'] != key or r['route'] != point['route']
              or r['case_id'] != point['case_id'] or r['input_digest_sha256'] != point['input_digest_sha256']
              or r['operator'] != limit.operator or r['field'] != limit.field or float(r['value']) != limit.value
              or r['production_claim_allowed'] != 'False'):
            raise ValueError('Missing or stale gas selection at '+key+' '+tag)
          ####
          count = int(r['intervals'])
          size = int(r['components'])
          if (size < count or (size > 0) != (count > 0) or count < 0 or (count > 0) != bool(r['end_m']) or (count > 0) != (float(r['volume_m3']) > 0.)
              or float(r['occupied_path_m']) > float(r['end_m'] or 0.)):
            raise ValueError('Invalid selection support at '+key)
          ####
          g['local_attempts'] += 1
          g['local_outputs'] += int(count > 0)
          g['local_gaps'] += int(count > 1)
          g['local_components'] += size
          g['local_disjoint'] += int(size > 1)
          if size > item['max_pockets']:
            item.update(max_pockets=size, pocket_cut=tag)
          ####
          item['max_intervals'] = max(item['max_intervals'], count)
          if tag in ('mach', 'warm', 'pressure') and count:
            item[tag+'_m'] = float(r['end_m'])
          elif tag == 'whole':
            if float(r['end_m']) != point['whole'][0]:
              raise ValueError('Changed whole plume at '+key)
            ####
            item.update(peak_mach=float(r['max_mach']), peak_temperature_K=float(r['max_temperature_K']))
          ####
        ####
        if label != 'extended':
          records.append(item)
        ####
      ####
    ####
    if next(rows, None) is not None:
      raise ValueError('Extra local selection')
    ####
  ####
  return records
####


def summary(results, groups):
  totals = Counter(r['model'] for r in results)
  examined = sum(g['local_attempts'] for g in groups)
  occupied = sum(g['local_outputs'] for g in groups)
  gaps = sum(g['local_gaps'] for g in groups)
  volumes = sum(g['local_components'] for g in groups)
  separate = sum(g['local_disjoint'] for g in groups)
  return [
    '#### Where do local gas conditions hold?',
    '',
    'The [gas sections](coverage/local.html) cover the 21 designs and 21 atmospheric settings at 800 K and γ = 1.4.',
    f'There are {totals["standard"]:,} standard fields, including the last retained window in thin air or vacuum.',
    f'An additional {totals["mixed"]:,} moderate and {totals["outer"]:,} large pressure mismatch solutions',
    f'and {totals["sonic"]:,} direct Mach 1 fields show the effect of changing the pressure calculation.',
    'These choices reuse the same nozzle and atmospheric settings. The extended cone views are',
    'listed separately above and excluded from all counts here. The [wind comparison](validation/supplements/inlet_winds_v1/README.md)',
    'tests both additional wind vectors for every retained experimental pressure solution.',
    '',
    f'Of {examined:,} [local selections](coverage/local_v1.csv), {occupied:,} include gas with positive volume.',
    f'In {gaps:,} the gas occupies more than one stretch of the path. A missing interval adds no volume.',
    f'The [pocket table](coverage/pockets_v1.csv) has {volumes:,} connected volumes across the selections.',
    f'In {separate:,} selections there is more than one pocket. Two pockets may overlap in axial extent.',
    'An empty selection can be a valid result. Vacuum has no relative pressure or temperature comparison.',
    'Check the modeled pressures before interpreting an absence of high pressure gas in a bulk field.',
    '',
  ]
####


def build():
  groups = list(jobs())
  workers = max(1, min(6, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    return assemble(groups, map(evaluate, groups))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(groups, pool.map(evaluate, groups))
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, content in build().items():
    if args.check:
      if path.read_text(encoding='utf-8') != content:
        raise ValueError('Outdated local gas study '+path.name)
      ####
    else:
      path.write_text(content, encoding='utf-8')
    ####
  ####
####


if __name__ == '__main__':
  main()
####
