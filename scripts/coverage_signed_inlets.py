"""Signed relative winds for the independently qualified pressure inlets.

Reuse the original trial sequence. The numerical pressure march is wind
independent in reference coordinates. The occupied disks, transfers,
endpoints and gas inventories in physical space must be recomputed.
"""

from __future__ import annotations

import argparse
from base64 import b64decode, b64encode
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256
import io
import json
from math import isclose
import os
from pathlib import Path
from typing import Any
import zlib

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from scripts import coverage_counterflow as wind, coverage_inlet_winds as inlet, coverage_turnback as turn
from scripts.coverage_extent import _launch
from scripts.coverage_full import _round
from scripts.coverage_matrix import csv_text

ROOT = inlet.ROOT.parent/'signed_inlets_v1'
PROTOCOL = ROOT/'protocol.json'
CASES = ROOT/'cases.csv'
BALANCES = ROOT/'handoffs.csv'
REGIONS = ROOT/'regions.csv'
PRESSURE = ROOT/'pressure.csv'
REPORT = wind.OUTPUT.with_name('signed_inlets.html')
TEMPLATE = Path(__file__).with_suffix('.html')
VECTORS = (*((x, y, False) for y, x in wind.DIRECTIONS), *((-u, turn.OBLIQUE, True) for u in wind.SPEEDS))


def protocol():
  payload = PROTOCOL.read_bytes()
  spec = json.loads(payload)
  if (spec['schema'] != 'signed-inlets-v1' or spec['parent'] != inlet.ROOT.name
      or spec['protocol_sha256'] != inlet.protocol() or spec['production_claim_allowed'] is not False
      or spec['axial_mps'] != list(wind.AXIAL) or spec['transverse_mps'] != [0., turn.OBLIQUE]):
    raise ValueError('Different pressure or signed wind selection')
  ####
  return sha256(payload).hexdigest()
####


def groups():
  """Use exactly the parent controls which passed in all four winds."""
  protocol()
  jobs = list(inlet.groups())
  series = inlet.read_study(jobs)
  for key, model, _, _, _ in jobs:
    record = series[key]
    if record['status'] == 'conditional':
      yield key, model, record
    ####
  ####
####


def _case(point):
  cfg = FullPlumeCase.model_validate_json(json.dumps(point['input']), strict=True)
  if (cfg.wind_speed or not isinstance(cfg.profile, wind.AlignedMixing) or cfg.profile.nodes != 128
      or cfg.march.rings != 32 or point['route'] != 'train' or point['train_status'] != inlet.trials.DECAY
      or canonical_digest(cfg) != point['input_digest_sha256']):
    raise ValueError('Expected a complete still control at 32 rings')
  ####
  return cfg
####


def _ends(case, row, trials):
  """Map all reference endpoints with their respective discharge quadratures."""
  section_cap = row['status'] == 'counterflow-section-limit'
  distances = []
  for check in trials:
    n, x = check['rings'], check['reference_decay_m']
    if isinstance(case, wind.oppose.CounterflowCase):
      y = wind.oppose.counterflow_decay_distance(case, n, x)
      if section_cap and y is not None and y > row['retained_m']*(1.+1.e-9):
        y = None
      ####
    elif isinstance(case, wind.ObliqueTurnCase):
      y = wind.oblique_decay_distance(case, n, x)
    else:
      y = wind.coupled_decay_distance(case, n, x)
    ####
    distances.append(_round(y) if y is not None else None)
  ####
  return distances
####


def _interval(core, row):
  """Keep the two source disks straddling an interrupted direct-wind comparison."""
  if row['crosswind_mps'] or row['axial_mps'] >= 0. or row['shock_end_m'] is not None:
    return None
  ####
  count = row['stations']
  if not 2 <= count < len(core.x_m):
    raise ValueError('No untransported disk after a direct pressure cut')
  ####
  return [float(x) for x in core.x_m[count-1:count+1]]
####


def _check_interval(config, item):
  """Bound the gap from the last physical disk to the continuous reporting cut."""
  from exhaust_plume.models.plume.forward_limits import reference_capacity_m

  row = item['case']
  pair = item['interval']
  if row['crosswind_mps'] or row['axial_mps'] >= 0. or row['shock_end_m'] is not None:
    if pair is not None:
      raise ValueError('Unexpected pressure bracket')
    ####
    return {}
  ####
  left, right = pair
  case = wind.oppose.CounterflowCase.from_still(config, -row['axial_mps'])
  balance = wind.oppose.penetration(case, discharge(config))
  capacity = reference_capacity_m(balance, config.mixing.core_radius_exponent)
  last = wind.oppose.counterflow_decay_distance(case, config.march.rings, left)
  if (not 0. < left <= capacity < right < float('inf') or last is None
      or not isclose(last, row['retained_m'], rel_tol=2.e-7)
      or not isclose(balance.forward_limit_m, row['forward_limit_m'], rel_tol=2.e-7)
      or wind.oppose.counterflow_decay_distance(case, config.march.rings, right) is not None):
    raise ValueError('Forward pressure cut does not lie between adjacent native disks at '+row['setting'])
  ####
  return dict(last_reference_m=left, reference_capacity_m=capacity, next_reference_m=right)
####


def evaluate(group):
  """Return all eighteen transports and the four optional return-flow attempts."""
  key, _, record = group
  points, checks = record['fields'], record['trials']
  base = points[0]
  config = _case(base)
  across = wind.transverse(points)
  core = _launch(config, base)
  if (core.source != discharge(config) or core.route != 'train' or core.stop != inlet.trials.DECAY
      or len(core.cells) != base['complete_cells'] or len(core.grids) != 1 or config.wind_speed):
    raise ValueError('Different reference core at '+key)
  ####
  grid = core.grids[0]
  primary = next(r for r in checks if r['trial'] == inlet.PRIMARY)
  if grid.reference_decay_m != primary['reference_decay_m'] or grid.cells != primary['completed_cycles']:
    raise ValueError('Different reference endpoint at '+key)
  ####
  still = wind._couple(config, core)
  result = []
  for x, y, returning in VECTORS:
    item: dict[str, Any]
    if returning:
      case = turn.configuration(config, -x)
      item = dict(turn._one(key, base, still, -x))
    else:
      case = wind._conditions(config, x, across if y else None)
      item = dict(wind._one(key, base, still, x, across if y else None))
      item['case'].update(axial_mps=x, crosswind_mps=y)
    ####
    if 'parts' in item:
      item['trial_ends'] = _ends(case, item['case'], checks)
      item['interval'] = _interval(core, item['case'])
    ####
    result.append(item)
  ####
  return dict(setting=key, protocol_sha256=protocol(), results=result)
####


def _turn_same(row, trials, before, primary):
  """The turning solver must reproduce every completed primary transfer."""
  if primary != 32 or len(trials) != 1 or len(before['trials']) != 1:
    raise ValueError('Missing primary pressure transfer')
  ####
  a, b = trials[0], before['trials'][0]
  prior = b['axial_decay_m']
  if (not row['shock_end_m'] or a['reference_decay_m'] != b['reference_decay_m']
      or (prior is not None and not isclose(a['axial_decay_m'], prior, rel_tol=2.e-7))):
    raise ValueError('Different pressure transfer before the turn')
  ####
####


def _checks(item, record, before):
  """Keep the original trial names even when two trials have the same resolution."""
  row, checks, ends = item['case'], record['trials'], item['trial_ends']
  x, y = row['axial_mps'], row['crosswind_mps']
  names = [r['trial'] for r in checks]
  i = names.index(inlet.PRIMARY)
  grid, = item['trials']
  primary = checks[i]
  end = row['shock_end_m']
  if (len(names) != len(set(names)) or len(names) != len(ends) or len(names) not in (10, 15)
      or grid['reference_decay_m'] != _round(primary['reference_decay_m'])
      or grid['reference_cells'] != primary['completed_cycles'] or row['source_cells'] != primary['completed_cycles']
      or grid['rings'] != primary['rings'] or grid['axial_decay_m'] != ends[i]
      or (end is None) != (ends[i] is None) or (end and not isclose(end, ends[i], rel_tol=2.e-7))):
    raise ValueError('Different primary pressure trials at '+row['setting'])
  ####
  if x in (0., wind.air.FOLLOWING) and y in (0., turn.OBLIQUE):
    slot = (2 if x else 0)+int(bool(y))
    wind._source_match(record['fields'][slot], item)
    if ends != [r[inlet.WINDS[slot][1]+'_decay_m'] for r in checks]:
      raise ValueError('Pressure endpoints changed on the shared winds')
    ####
  ####
  for j, trial in enumerate(checks):
    d = ends[j]
    if (trial['caution'] is not False or trial['stop'] != inlet.trials.DECAY
        or (d is None and x >= 0.) or (d is not None and not 0. < d < float('inf'))
        or (row['status'] == 'counterflow-section-limit' and d is not None and d > row['retained_m']*(1.+2.e-7))):
      raise ValueError('Inconsistent trial bound at '+row['case_id'])
    ####
    if before:
      prior = before['trial_ends'][j]
      if prior is not None and (d is None or not isclose(prior, d, rel_tol=2.e-7)):
        raise ValueError('Turning flow changed a completed pressure endpoint')
      ####
    ####
  ####
  counts = [r['completed_cycles'] for r in checks]
  complete = None not in ends
  return dict(pressure_trials=len(ends), censored_pressure_trials=ends.count(None),
              decay_earliest_m=min(ends) if complete else None, decay_latest_m=max(ends) if complete else None,
              decay_fewest_cells=min(counts) if complete else None, decay_most_cells=max(counts) if complete else None)
####


def _view(group, item, vector, forward) -> dict[str, Any]:
  key, model, record = group
  controls = record['fields']
  first = controls[0]
  config = _case(first)
  x, y, returning = vector
  row = item['case']
  if (row['setting'] != key or row['parent_case_id'] != config.case_id or row['axial_mps'] != x or row['crosswind_mps'] != y
      or bool(row.get('oblique_turn')) != returning or row['production_claim_allowed'] is not False):
    raise ValueError('Changed nozzle or wind at '+key)
  ####
  result = dict(row, inlet=model)
  if returning:
    turn._validate(key, config, first, item, forward, -x, check_trials=_turn_same)
    prior = forward['case']
    result.update(forward_status=prior['status'], forward_path_m=prior['retained_m'])
    if 'parts' not in item:
      return dict(case=result)
    ####
  else:
    wind._validate(config, first, item, x, wind.transverse(controls) if y else None)
  ####
  if 'parts' not in item:
    raise ValueError('No forward field at '+key)
  ####
  result.update(_checks(item, record, forward))
  result.update(_check_interval(config, item))
  faces = item['cycles']
  if (len(faces) != row['retained_cells'] or any(
      [f['peak_departure'], f['weak_count']] != first['cycles'][i][2:]
      or any(not 0. <= f[k] <= 1.e-7 for k in wind.gas.BALANCES) for i, f in enumerate(faces))):
    raise ValueError('Different pressure cycle sequence after coupling')
  ####
  return dict(case=result, sections=wind.sections.compact_sections(item['sections']),
              through=item['through'], bounds=item['bounds'], caps=item['caps'],
              ends=[f['end_m'] for f in faces], trial_ends=item['trial_ends'],
              parts=[[p[k] for k in wind.DETAILS] for p in item['parts']])
####


def pack(group, batch):
  """Validate the native gas and geometry before compressing one operating point."""
  key, model, record = group
  fields = record['fields']
  if (batch['setting'] != key or batch['protocol_sha256'] != protocol()
      or record['status'] != 'conditional' or record['model'] != model or len(fields) != 4):
    raise ValueError('Different experimental pressure decision at '+key)
  ####
  output = dict(model=model, input=fields[0]['input'], fields=[], crossed=[], turns=[],
                trials=[{k: r[k] for k in ('trial', 'input_sha256', 'rings', 'completed_cycles', 'reference_decay_m',
                                           'minimum_axial_mach')} for r in record['trials']])
  inputs = set()
  for vector, item in zip(VECTORS, batch['results'], strict=True):
    x, y, returning = vector
    before = batch['results'][wind.DIRECTIONS.index((y, x))] if returning else None
    view = _view(group, item, vector, before)
    inputs.add(view['case']['input_sha256'])
    output['turns' if returning else 'crossed' if y else 'fields'].append(view)
  ####
  if len(inputs) != len(VECTORS):
    raise ValueError('Repeated input in signed pressure comparison')
  ####
  return output
####


def _vector_name(index):
  x, y, turning = VECTORS[index]
  prefix = 'turn' if turning else 'against' if x < 0. else 'with' if x else 'zero'
  return f'{prefix}_{abs(x):g}_across_{y:g}_m'
####


def views(field):
  return [*field['fields'], *field['crossed'], *field['turns']]
####


def _tables(field, batch, cases, faces, trials):
  settings = views(field)
  for item, raw in zip(settings, batch['results'], strict=True):
    c = item['case']
    cases.append(c)
    for face in raw.get('cycles', []):
      faces.append(dict(setting=c['setting'], axial_mps=c['axial_mps'], crosswind_mps=c['crosswind_mps'],
                        oblique_turn=c.get('oblique_turn', False), input_sha256=c['input_sha256'], **face))
    ####
  ####
  for i, trial in enumerate(field['trials']):
    record: dict[str, Any] = dict(setting=batch['setting'], inlet=field['model'], **trial, production_allowed='no')
    for j, item in enumerate(settings):
      record[_vector_name(j)] = item['trial_ends'][i] if 'parts' in item else None
    ####
    trials.append(record)
  ####
####


REGION_KEYS = ('setting', 'inlet', 'axial_mps', 'crosswind_mps', 'oblique_turn', 'input_sha256', 'stop', 'touches_last_section')


def _region_rows(field):
  """Retain the same inventory and cut flags as the 3D view, including any incomplete core interval."""
  for view in views(field):
    c = view['case']
    key = (c['setting'], c['inlet'], c['axial_mps'], c['crosswind_mps'], c.get('oblique_turn', False),
           c['input_sha256'], c['status'])
    for values in view.get('parts', []):
      part = dict(zip(wind.DETAILS, values, strict=True))
      touch = view['through'][wind.pairs.LEVELS.index(part['at_least'])] if part['part'] == 'minimum' else None
      yield (*key, touch, *values)
    ####
  ####
####


def _data(groups, batches):
  # Stream the detailed records per setting instead of holding a second copy of every gas state.
  regions = io.StringIO()
  export = csv.writer(regions, lineterminator='\n')
  export.writerow((*REGION_KEYS, *wind.DETAILS))
  encoded = {}
  cases, faces, trials = [], [], []
  for group, batch in zip(groups, batches, strict=True):
    key = group[0]
    if key in encoded:
      raise ValueError('Repeated signed inlet at '+key)
    ####
    field = pack(group, batch)
    _tables(field, batch, cases, faces, trials)
    export.writerows(_region_rows(field))
    encoded[key] = b64encode(zlib.compress(wind.pairs._payload(field).encode('utf-8'))).decode('ascii')
  ####
  if (not encoded or len(cases) != len(encoded)*len(VECTORS)
      or len({c['input_sha256'] for c in cases}) != len(cases)
      or len({r['input_sha256'] for r in trials}) != len(trials)
      or sum(c.get('retained_cells', 0) for c in cases) != len(faces)):
    raise ValueError('Missing or duplicated pressure or wind fields')
  ####
  rows = {CASES: csv_text(wind._columns(cases)), PRESSURE: csv_text(trials), BALANCES: csv_text(faces),
          REGIONS: regions.getvalue()}
  seals = {p.name: sha256(v.encode('utf-8')).hexdigest() for p, v in rows.items()}
  data = dict(speeds=wind.SPEEDS, axial=wind.AXIAL, cross=turn.OBLIQUE,
              levels=wind.pairs.LEVELS, keys=wind.pairs.LEVEL_KEYS, names=wind.DETAILS,
              cases=encoded, production_claim_allowed=False, protocol_sha256=protocol(), sha256=seals)
  return rows, data
####


def render(data, *, template=TEMPLATE):
  """One standalone guide. Decode only the selected nozzle, including its pressure cells."""
  inspector = TEMPLATE.resolve().parents[1]/'src/exhaust_plume/products/plume_parts.html'
  page = wind.geometry_page(template)
  for marker, replacement in (
      ('/* WIND_TOOLS */', TEMPLATE.with_name('coverage_wind_tools.js').read_text(encoding='utf-8').rstrip()),
      ('/* WIND_PARTS */', TEMPLATE.with_name('coverage_counterflow_parts.js').read_text(encoding='utf-8').rstrip()),
      ('/* REGION_VIEWER */', wind.pairs._payload(inspector.read_text(encoding='utf-8'))),
      ('/* SIGNED_INLETS */', wind.pairs._payload(data)),
  ):
    if page.count(marker) != 1:
      raise ValueError('Missing signed inlet template slot '+marker)
    ####
    page = page.replace(marker, replacement)
  ####
  return page
####


def assemble(groups, results):
  rows, payload = _data(groups, results)
  rows[REPORT] = render(payload)
  return rows
####


def publish(files, check):
  for path, text in files.items():
    print(path.name, len(text.encode('utf-8')))
    if check:
      if not path.is_file() or path.read_text(encoding='utf-8') != text:
        raise ValueError('Missing or stale signed inlet file '+path.name)
      ####
    else:
      path.write_text(text, encoding='utf-8')
    ####
  ####
####


def read(path=REPORT):
  document = path.read_text(encoding='utf-8')
  data = json.loads(document.split('id="payload">', 1)[1].split('</script>', 1)[0])
  files = {p.name: sha256(p.read_bytes()).hexdigest() for p in (CASES, BALANCES, PRESSURE, REGIONS)}
  if (data['sha256'] != files or data['protocol_sha256'] != protocol()
      or data['names'] != list(wind.DETAILS) or data['levels'] != list(wind.pairs.LEVELS)
      or data['cross'] != turn.OBLIQUE or data['speeds'] != list(wind.SPEEDS)
      or data['axial'] != list(wind.AXIAL) or data['production_claim_allowed'] is not False):
    raise ValueError('Unbound signed inlet data')
  ####
  # The viewer sorts its JSON keys. Restore the nozzle order of the exported tables.
  inputs: dict[str, list[str]] = {}
  with CASES.open(encoding='utf-8', newline='') as stream:
    for row in csv.DictReader(stream):
      inputs.setdefault(row['setting'], []).append(row['input_sha256'])
    ####
  ####
  if inputs.keys() != data['cases'].keys():
    raise ValueError('Different signed inlet settings in the viewer and table')
  ####
  for key, expected in inputs.items():
    field = json.loads(zlib.decompress(b64decode(data['cases'][key], validate=True)))
    if [v['case']['input_sha256'] for v in views(field)] != expected:
      raise ValueError('Different signed inlet inputs at '+key)
    ####
    for v, (x, y, turning) in zip(views(field), VECTORS, strict=True):
      c = v['case']
      if (c['setting'] != key or c['axial_mps'] != x or c['crosswind_mps'] != y or c['inlet'] != field['model']
          or bool(c.get('oblique_turn')) != turning or c['production_claim_allowed'] is not False):
        raise ValueError('Wrong vector in signed pressure comparison')
      ####
    ####
    yield key, field
  ####
####


def roadmap(groups, opposed, study=None):
  """Keep each experimental alternative beside the original forward and turning decisions."""
  fields = {(r['source'], r['cross'], r['speed']): r for r in opposed}
  if len(fields) != len(opposed):
    raise ValueError('Repeated forward field')
  ####
  by_id = {g['id']: g for g in groups}
  for g in groups:
    g.update(signed_fields=0, signed_additions=0, signed_primary=0, signed_complete=0,
             signed_open=0, signed_turns=0, signed_returned=0)
  ####
  for key, group in read() if study is None else study:
    parent = group['fields'][0]['case']
    n = 15 if group['model'] == 'extended' else 10
    if (parent['input_sha256'] != parent['parent_sha256'] or len(group['trials']) != n
        or len(group['turns']) != len(wind.SPEEDS)):
      raise ValueError('Missing signed pressure reference at '+key)
    ####
    for cross, label in ((0., 'fields'), (turn.OBLIQUE, 'crossed')):
      for i, speed in enumerate(wind.SPEEDS):
        base = fields.get((key, cross, speed))
        if base is None or 'signed' in base:
          raise ValueError('Different or repeated opposing condition at '+key)
        ####
        a, b, c = (group[label][wind.AXIAL.index(v)]['case'] for v in (-speed, 0., speed))
        if (any(row['parent_sha256'] != parent['input_sha256'] or row['source_cells'] != parent['source_cells']
                or row['pressure'] != 'train' or row['pressure_trials'] != n or row['setting'] != key
                or row['axial_mps'] != x or row['crosswind_mps'] != cross or row['production_claim_allowed'] is not False
                for row, x in ((a, -speed), (b, 0.), (c, speed)))
            or a['final_length_m'] is not None or not b['final_length_m'] or not c['final_length_m']
            or not 0 <= a['censored_pressure_trials'] <= n or b['censored_pressure_trials'] or c['censored_pressure_trials']
            or bool(a['shock_end_m']) != (a['retained_cells'] == a['source_cells'])
            or (not a['censored_pressure_trials'] and not a['shock_end_m'])):
          raise ValueError('Inconsistent forward pressure comparison at '+key)
        ####
        result = dict(inlet=group['model'], trials=n, closed=n-a['censored_pressure_trials'],
                      cells=a['retained_cells'], source_cells=a['source_cells'], end_m=a['shock_end_m'],
                      open=a['ten_open'], path_m=a['ten_end_m'], width_m=a['ten_width_m'],
                      zero_m=b['ten_end_m'], following_m=c['ten_end_m'],
                      page=f'signed_inlets.html#{key}/{speed:g}/2/{cross:g}/cut/0/same')
        base['signed'] = result
        g = by_id[base['group']]
        g['signed_fields'] += 1
        g['signed_additions'] += int(base['route'] == 'bulk' and result['closed'] == n)
        g['signed_primary'] += int(bool(a['shock_end_m']))
        g['signed_complete'] += int(result['closed'] == n)
        g['signed_open'] += int(a['ten_open'])
        if cross:
          item = group['turns'][i]
          row = item['case']
          solved = row['status'] == 'mixed-to-thresholds'
          if (row['forward_status'] != a['status'] or row['forward_path_m'] != a['retained_m']
              or row['parent_sha256'] != a['parent_sha256'] or row['axial_mps'] != -speed or row['crosswind_mps'] != cross
              or not row.get('oblique_turn') or solved != ('parts' in item) or solved != bool(row['final_length_m'])
              or (solved and (row['censored_pressure_trials'] or row['ten_open'] or not row['shock_end_m']))
              or (not solved and row['status'] not in ('section-overlap', 'reverse-ring-risk', 'turn-before-transfer'))):
            raise ValueError('Turn does not match its pressure alternative at '+key)
          ####
          result.update(turn_status=row['status'], length_m=row['final_length_m'],
                        turn_page=f'signed_inlets.html#{key}/{speed:g}/0/{cross:g}/turn/0/same')
          g['signed_turns'] += 1
          g['signed_returned'] += int(solved)
        ####
      ####
    ####
  ####
####


def summary(opposed):
  cases = [r for r in opposed if 'signed' in r]
  count = len({r['source'] for r in cases})
  rows = [
    '#### How much of each alternative pressure train fits?',
    '',
    f'The [signed inlet study](coverage/signed_inlets.html) repeats all 18 winds at {count:,} settings with a',
    'conditional pressure inlet. Compare the same 32-ring train with and without axial wind. The trial range',
    'requires all 10 checks, or all 15 for the extended inlet. The added column counts complete trial sets',
    'where the standard calculation gives a bulk estimate. These rows supplement the standard counts.',
    'The [gas table](validation/supplements/signed_inlets_v1/regions.csv) preserves each cell and any',
    'unfinished interval at the cut. Join it to [each wind](validation/supplements/signed_inlets_v1/cases.csv)',
    'using the input digest. A failed turn has no gas rows.',
    '',
    '| Across (m/s) | Against (m/s) | Settings | 10% closed before cut | Primary decay | All checks | Added | Turns to mixing limits |',
    '|---:|---:|---:|---:|---:|---:|---:|---:|',
  ]
  for cross in (0., turn.OBLIQUE):
    for speed in wind.SPEEDS:
      points = [r for r in cases if (r['cross'], r['speed']) == (cross, speed)]
      if len(points) != count:
        raise ValueError('Different signed pressure samples')
      ####
      selected = [r['signed'] for r in points]
      primary = sum(bool(r['end_m']) for r in selected)
      closed = sum(not r['open'] for r in selected)
      all_trials = [r for r in points if r['signed']['closed'] == r['signed']['trials']]
      added = sum(r['route'] == 'bulk' for r in all_trials)
      returned = str(sum(bool(r['length_m']) for r in selected)) if cross else '—'
      rows.append(f'| {cross:g} | {speed:g} | {count} | {closed} | {primary} | {len(all_trials)} | {added} | {returned} |')
    ####
  ####
  return [*rows, '', 'The turn is a separate calculation. The other columns describe the forward portion.',
          'A missing decay distance means that the field ended first. No backward wake is drawn in direct opposition.', '']
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  jobs = list(groups())
  with ProcessPoolExecutor(max_workers=int(os.environ.get('PLUME_STUDY_WORKERS', '2'))) as pool:
    publish(assemble(jobs, pool.map(evaluate, jobs)), args.check)
  ####
####


if __name__ == '__main__':
  main()
####
