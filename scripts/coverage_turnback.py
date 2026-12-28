"""Free advection beyond the largest nozzle-axis reach in an oblique wind.

Continue the transferred plume only where transverse momentum prevents a
total stop, every ring flows forward on its own section, and separated
disks represent the complete path. Never substitute a forward cutoff.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from math import isclose
import os
from pathlib import Path
from typing import Any

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import ReverseRingError, SweepOverlapError, TurnBeforeTransferError, _couple
from exhaust_plume.models.plume.full_source import FullPlumeCase, ObliqueTurnCase, discharge
from exhaust_plume.products.full_regions import disturbance_limits, sample_xyz
from exhaust_plume.products.plume_inventory import turn_extents
from scripts import coverage_counterflow as wind
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text

OUTPUT = COVERAGE/'turnback.html'
CASES = COVERAGE/'turnback_cases_v1.csv'
REGIONS = COVERAGE/'turnback_regions_v1.csv'
FACES = COVERAGE/'turnback_handoffs_v1.csv'
TRIALS = COVERAGE/'turnback_pressure_v1.csv'
TEMPLATE = Path(__file__).with_suffix('.html')
OBLIQUE = wind.air.FOLLOWING
SPEEDS = wind.SPEEDS


def _terminal(flow):
  """Verify each occupied native ring at the three simultaneous limits."""
  case, s, profile = flow.case, flow.sections, flow.profile
  if profile is None or flow.end_m is None or s.core_radius_m[-1] or not np.any(s.tangent[:, 1] > 0.):
    raise ValueError('Missing a fully transferred tail')
  ####
  active = np.diff(profile.outer_radius_m[-1], prepend=0.) > 0.
  speed = profile.velocity_mps[-1, active, None]*s.tangent[-1]
  slip = float(np.max(np.linalg.norm(speed-case.wind_mps, axis=1)))
  delta = float(np.max(abs(profile.temperature_K[-1, active]-case.ambient_temperature_K)))
  fraction = float(np.max(profile.exhaust_fraction[-1, active]))
  # At exact contact with a concentration level the aligned quadrature
  # samples the first occupied panel from its interior. Also verify the
  # limiting continuous peak on the axis, which has zero area.
  if case.profile is None:
    raise ValueError('Missing radial concentration ramp')
  ####
  peak = min(1., 2.*s.layer_exhaust_fraction[-1]/(1.+case.profile.rim_fraction))
  e = case.extent
  ratios = (slip/e.relative_speed_mps, delta/e.temperature_difference_K, peak/e.exhaust_fraction)
  if fraction > peak*(1.+1.e-10) or not .99999 <= max(ratios) <= 1.000001:
    raise ValueError('Unconfirmed local terminal limit at '+case.case_id)
  ####
  turn = turn_extents(flow)
  k = int(np.argmax(s.center_m[:, 0]))
  state = sample_xyz(flow, *s.center_m[k])
  if state is None or state.arc_m != s.arc_m[k] or not np.all(np.diff(s.center_m[:, 1]) > 0.):
    raise ValueError('Ambiguous turn station at '+case.case_id)
  ####
  limits = disturbance_limits(flow)
  return _round(dict(turn, terminal_ring_fraction=fraction, peak_terminal_fraction=float(peak), terminal_temperature_excess_K=delta,
                     terminal_relative_speed_mps=slip, end_driver='+'.join(flow.extent_driver),
                     core_transfer_m=limits['core_transfer_m'], exhaust_end_m=limits['exhaust_m'],
                     temperature_end_m=limits['temperature_m'], speed_end_m=limits['relative_speed_m']))
####


def configuration(config, speed, *, cross=OBLIQUE):
  return ObliqueTurnCase.from_still(config, speed, crosswind_mps=(cross, 0.))
####


def attempt(case, core):
  """Return a reason only for a physical or geometry guard. Propagate numerical failures."""
  try:
    flow = _couple(case, core)
  except SweepOverlapError:
    status = 'section-overlap'
  except TurnBeforeTransferError:
    status = 'turn-before-transfer'
  except ReverseRingError:
    status = 'reverse-ring-risk'
  else:
    return flow, flow.stop
  ####
  return None, status
####


def _one(key, point, still, speed, *, cross=OBLIQUE):
  base: dict[str, Any] = wind._base(key, point, speed)
  base.update(axial_mps=-speed, crosswind_mps=cross, oblique_turn=True)
  if still is None:
    return dict(case=dict(base, status='expansion-only' if point['ambient_Pa'] else 'vacuum'))
  ####
  case = configuration(still.case, speed, cross=cross)
  if discharge(case) != still.core.source:
    raise ValueError('Different pressure source before the turn')
  ####
  flow, status = attempt(case, still.core)
  if flow is not None:
    metrics = _terminal(flow)
    item = wind._field(base, point, flow, speed)
    item['case'].update(metrics)
    return item
  ####
  return dict(case=dict(base, case_id=case.case_id, input_sha256=canonical_digest(case), status=status))
####


def evaluate(group):
  key, controls, free = group
  point = controls[0] if controls else free
  still = wind._launch(point) if controls else None
  return [_one(key, point, still, speed) for speed in SPEEDS]
####


def reference(path=wind.OUTPUT):
  """Use the exact forward fields already supplied in the signed-wind comparison."""
  document = path.read_text(encoding='utf-8')
  header = '<script type="application/json" id="payload">'
  packed = json.loads(document.split(header)[1].split('</script>', 1)[0])
  for k, expected in (('cross', OBLIQUE), ('speeds', list(SPEEDS)), ('axial', list(wind.AXIAL)), ('names', list(wind.DETAILS))):
    if packed[k] != expected:
      raise ValueError('Incompatible signed-wind data')
    ####
  ####
  return packed['cases']
####


def _check_pressure(row, trials, before, primary, *, expected=10):
  """The reference core is shared. The projected pressure endpoints are independent."""
  original = before.get('trials', [])
  if row['pressure'] != 'train':
    if trials or original:
      raise ValueError('Pressure trial without a train')
    ####
    return
  ####
  shared = []
  for trial, prior in zip(trials, original, strict=True):
    end = prior['axial_decay_m']
    if (trial['reference_decay_m'] != prior['reference_decay_m']
        or (end is not None and (trial['axial_decay_m'] is None or not isclose(end, trial['axial_decay_m'], rel_tol=2.e-7)))):
      raise ValueError('Pressure transfer changed before the turn')
    ####
    shared.append([prior['rings'], prior['step_divisor'], prior['budget_multiplier'], None, prior['reference_cells'],
                   None, None, prior['minimum_axial_mach'], None, None])
  ####
  wind._check_trials(row, trials, shared, primary, expected=expected)
####


def _validate(key, config, point, item, before, speed, *, check_trials=_check_pressure, cross=OBLIQUE):
  prior = before['case']
  row = item['case']
  if (prior['setting'] != key or row['setting'] != key or row['parent_sha256'] != point['input_digest_sha256']
      or prior['parent_sha256'] != row['parent_sha256'] or prior['pressure'] != row['pressure']
      or row['source_cells'] != prior['source_cells'] or row['production_claim_allowed'] or not row['oblique_turn']
      or any(c['crosswind_mps'] != cross or c['axial_mps'] != -speed or c['opposing_mps'] != speed for c in (prior, row))):
    raise ValueError('Different source or wind for the two paths')
  ####
  if config is None:
    if set(item) != {'case'} or row['status'] not in ('expansion-only', 'vacuum') or prior['status'] != row['status']:
      raise ValueError('Turn in an uncoupled atmosphere')
    ####
    return
  ####
  turning = configuration(config, speed, cross=cross)
  if row['input_sha256'] != canonical_digest(turning) or turning.case_id != row['case_id']:
    raise ValueError('Changed turn input')
  ####
  if row['status'] != 'mixed-to-thresholds':
    if (set(item) != {'case'} or row['status'] not in ('section-overlap', 'reverse-ring-risk', 'turn-before-transfer')
        or row['final_length_m'] is not None or row.get('retained_m') or row.get('shock_end_m') or row.get('retained_cells') is not None):
      raise ValueError('An unresolved turn acquired a length or a cell count')
    ####
    return
  ####
  limits = config.extent
  if (row['recirculation_resolved'] or row['retained_cells'] != row['source_cells'] or row['ten_open']
      or row['final_length_m'] != row['retained_m'] or not 0. < row['ten_end_m'] < row['final_length_m']
      or not 0. < row['final_drift_m'] < row['final_length_m']
      or not 0. < row['maximum_center_x_m'] <= row['maximum_edge_x_m']
      or row['maximum_center_x_m'] < row['final_center_x_m'] or row['minimum_edge_x_m'] > row['final_center_x_m']
      or not 0. < row['terminal_ring_fraction'] <= row['peak_terminal_fraction'] <= limits.exhaust_fraction*(1.+1.e-6)
      or not 0. <= row['terminal_relative_speed_mps'] <= limits.relative_speed_mps*(1.+1.e-6)
      or not 0. <= row['terminal_temperature_excess_K'] <= limits.temperature_difference_K*(1.+1.e-6)
      or any(not 0. <= row[k+'_error_bound'] <= 1.e-7 for k in ('mass', 'exhaust', 'momentum', 'energy', 'gas'))
      or not 0. <= row['preview_error_over_width'] <= wind.sections.TOLERANCE):
    raise ValueError('Unconfirmed extent, profile or balance at '+key)
  ####
  if max(row[k+'_end_m'] for k in ('exhaust', 'speed', 'temperature')) != row['final_length_m']:
    raise ValueError('The last local limits do not determine the mixing endpoint')
  ####
  wind._check_pressure(row, item['cycles'], item['parts'])
  check_trials(row, item.get('trials', []), before, config.march.rings)
  wind._check_regions(row, item, crossed=True)
  data = wind.sections.decode_sections(item['sections'])
  i = int(np.argmax(data[:, 0]))
  if (not np.isclose(data[i, 0], row['maximum_center_x_m'], rtol=2.e-7)
      or not isclose(data[-1, 0], row['final_center_x_m'], rel_tol=2.e-7, abs_tol=1.e-9)
      or row['axial_reversal'] != (data[-1, 2] > np.pi/2)
      or row['turn_reached'] != (row['turn_m'] is not None)
      or (row['turn_reached'] and (row['turn_m'] != row['maximum_center_at_m'] or abs(data[i, 2]-np.pi/2) > 1.e-6
                                   or row['turn_m'] <= row['core_transfer_m'] or row['turn_m'] > row['retained_m']))):
    raise ValueError('Incorrect axial reversal or projected reach')
  ####
####


def assemble(jobs, results, *, previous=None):
  if previous is None:
    previous = reference()
  ####
  series: dict[str, Any] = {}
  cases, parts, faces, trials = [], [], [], []
  for (key, controls, free), fields in zip(jobs, results, strict=True):
    point = controls[0] if controls else free
    if key in series or key not in previous or bool(controls) != bool(previous[key]['input']):
      raise ValueError('Different nozzles in the signed and turning studies')
    ####
    ref = previous[key]
    config = FullPlumeCase.model_validate_json(json.dumps(point['input']), strict=True) if controls else None
    pairs = []
    for item, speed in zip(fields, SPEEDS, strict=True):
      prior = ref['crossed'][wind.AXIAL.index(-speed)]
      _validate(key, config, point, item, prior, speed)
      forward = prior['case']
      row = dict(item['case'], forward_status=forward['status'], forward_path_m=forward.get('retained_m'),
                 forward_ten_m=forward.get('ten_end_m'), forward_ten_open=forward.get('ten_open'))
      cases.append(row)
      after: dict[str, Any] = dict(case=row)
      if 'parts' in item:
        tag = dict(setting=key, axial_mps=-speed, crosswind_mps=OBLIQUE, case_id=row['case_id'], input_sha256=row['input_sha256'])
        parts.extend(dict(tag, **p) for p in item['parts'])
        faces.extend(dict(tag, **p) for p in item['cycles'])
        trials.extend(dict(tag, **p) for p in item.get('trials', []))
        after.update(sections=wind.sections.compact_sections(item['sections']), bounds=item['bounds'], through=item['through'],
                     parts=[[p[k] for k in wind.DETAILS] for p in item['parts']], trials=item.get('trials', []),
                     caps=item['caps'], ends=[f['end_m'] for f in item['cycles']])
      ####
      pairs.append([prior, after])
    ####
    series[key] = dict(source=ref['source'], input=ref['input'], pairs=pairs)
  ####
  return series, cases, parts, faces, trials
####


def render(series):
  payload = dict(speeds=SPEEDS, cross=OBLIQUE, levels=wind.pairs.LEVELS, keys=wind.pairs.LEVEL_KEYS,
                 names=wind.DETAILS, cases=series)
  inspector = TEMPLATE.resolve().parents[1]/'src/exhaust_plume/products/plume_parts.html'
  page = wind.sections.with_section_geometry(TEMPLATE.read_text(encoding='utf-8'))
  for marker, replacement in (
      ('/* TURN_DATA */', wind.pairs._payload(payload)),
      ('/* WIND_PARTS */', TEMPLATE.with_name('coverage_counterflow_parts.js').read_text(encoding='utf-8').rstrip()),
      ('/* REGION_VIEWER */', wind.pairs._payload(inspector.read_text(encoding='utf-8'))),
  ):
    if page.count(marker) != 1:
      raise ValueError('Missing turn template slot '+marker)
    ####
    page = page.replace(marker, replacement)
  ####
  return page
####


def publish(data, check):
  series, cases, parts, faces, trials = data
  if len(series) != 441 or len(cases) != 441*len(SPEEDS) or not parts or not faces or not trials:
    raise ValueError('Missing oblique settings or inventories')
  ####
  files = {OUTPUT: render(series), CASES: csv_text(wind._columns(cases)), REGIONS: csv_text(parts),
           FACES: csv_text(faces), TRIALS: csv_text(trials)}
  for path, text in files.items():
    if check:
      if text != path.read_text(encoding='utf-8'):
        raise ValueError('Stale oblique study at '+path.name)
      ####
    else:
      path.write_text(text, encoding='utf-8')
    ####
  ####
####


def build():
  groups = list(wind.air.groups())
  workers = int(os.environ.get('PLUME_STUDY_WORKERS', '1'))
  if workers <= 1:
    return assemble(groups, map(evaluate, groups))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(groups, pool.map(evaluate, groups))
  ####
####


def roadmap(groups, opposed, *, path=CASES):
  """Attach the independent extension to its own oblique forward case."""
  by_group = {g['id']: g for g in groups}
  for g in groups:
    g.update(turn_attempts=0, turn_endpoints=0, turn_held=0, turn_trains=0, turn_reversals=0)
  ####
  with path.open(encoding='utf-8', newline='') as stream:
    rows = list(csv.DictReader(stream))
  ####
  indexed = {(r['setting'], float(r['opposing_mps'])): r for r in rows}
  active = {(r['source'], r['speed']) for r in opposed if r['cross'] == OBLIQUE}
  if (len(indexed) != len(rows) or len(indexed) != len({k for k, _ in indexed})*len(SPEEDS)
      or {v for _, v in indexed} != set(SPEEDS)
      or {k for k, r in indexed.items() if r['status'] not in ('expansion-only', 'vacuum')} != active):
    raise ValueError('Missing or repeated oblique continuation attempts')
  ####
  for item in opposed:
    if not item['cross']:
      continue
    ####
    label = item['source'], item['speed']
    row = indexed[label]
    g = by_group[item['group']]
    status = row['status']
    solved = status == 'mixed-to-thresholds'
    if (float(row['crosswind_mps']) != item['cross'] or float(row['axial_mps']) != -item['speed']
        or row['oblique_turn'] != 'True' or row['production_claim_allowed'] != 'False'
        or row['pressure'] != item['route'] or not isclose(float(row['forward_path_m']), item['retained_m'], rel_tol=1.e-7)
        or row['forward_ten_open'] != str(item['open']) or solved != bool(row['final_length_m'])
        or (not solved and (status not in ('turn-before-transfer', 'reverse-ring-risk', 'section-overlap')
                            or any(row[k] for k in ('turn_m', 'ten_end_m', 'maximum_center_x_m', 'shock_end_m', 'retained_cells'))))):
      raise ValueError('Turn results do not belong to this forward field')
    ####
    item.update(turn_status=status, turn_page=f"turnback.html#{label[0]}/{label[1]:g}/0/1")
    g['turn_attempts'] += 1
    if not solved:
      g['turn_held'] += 1
      continue
    ####
    span = ('turn_m', 'maximum_center_x_m', 'maximum_edge_x_m', 'final_length_m', 'final_center_x_m', 'final_drift_m',
            'ten_end_m', 'ten_width_m', 'shock_end_m')
    data: dict[str, Any] = {k: float(row[k]) if row[k] else None for k in span}
    if any(data[k] is None for k in span if k not in ('turn_m', 'shock_end_m')):
      raise ValueError('Incomplete oblique dimensions at '+label[0])
    ####
    count = int(row['retained_cells']) if row['retained_cells'] else None
    train = item['route'] == 'train'
    if (count != item['source_cells'] or row['recirculation_resolved'] != 'False'
        or not 0. < data['maximum_center_x_m'] <= data['maximum_edge_x_m']
        or not 0. < data['ten_end_m'] < data['final_length_m']
        or (row['turn_reached'] == 'True') != bool(data['turn_m'])
        or (data['turn_m'] and not float(row['core_transfer_m']) < data['turn_m'] <= data['final_length_m'])
        or (train and (int(row['pressure_trials']) != 10 or not data['shock_end_m']))
        or (not item['open'] and not isclose(item['ten_end_m'], data['ten_end_m'], rel_tol=.005))):
      raise ValueError('Inconsistent or unsupported continuation at '+label[0])
    ####
    item['turn'] = data
    g['turn_endpoints'] += 1
    g['turn_trains'] += int(train and int(row['censored_pressure_trials']) == 0)
    g['turn_reversals'] += int(row['axial_reversal'] == 'True')
  ####
####


def summary(opposed):
  total = Counter((r['speed'], r['turn_status']) for r in opposed if r['cross'])
  lines = [
    '#### Can crosswind carry the jet past its furthest axial reach?',
    '',
    'With 50 m/s across the jet, [follow the turn](coverage/turnback.html#round-9-0/under/25/0/1) separately',
    'from the forward comparison. The transverse momentum remains positive even when the axial component',
    'passes through zero. Keep an endpoint only after pressure transfer, section separation and the local',
    'mixing checks. A truly head-on stream has no such continuation. This free plume excludes obstacles,',
    'recirculating wakes and pressure feedback.',
    '',
    '| Against exhaust | Mixing endpoints | Overlap risk | Active core | Reverse flow risk in a ring |',
    '| --- | ---: | ---: | ---: | ---: |',
  ]
  for u in SPEEDS:
    counts = [total[u, k] for k in ('mixed-to-thresholds', 'section-overlap', 'turn-before-transfer', 'reverse-ring-risk')]
    lines.append(f'| {u:g} m/s | '+' | '.join(map(str, counts))+' |')
  ####
  return lines+[
    '',
    '[Cases](coverage/turnback_cases_v1.csv) · [Gas regions](coverage/turnback_regions_v1.csv) ·',
    '[Cell balances](coverage/turnback_handoffs_v1.csv) · [Pressure tests](coverage/turnback_pressure_v1.csv) ·',
    '[Layer resolutions](coverage/turnback_resolution_v1.csv) · [Mesh checks](coverage/turnback_meshes_v1.json)',
    '',
  ]
####

def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  publish(build(), args.check)
####


if __name__ == '__main__':
  main()
####
