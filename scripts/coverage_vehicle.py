"""Bind the moving vehicle examples to the fixed wind controls and the master roadmap."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts import coverage_wind_angles as angles, coverage_wind_models as models, coverage_wind_sizes as sizes
from scripts import sweep_plume_wind as sweep
from scripts.coverage_matrix import COVERAGE, csv_text

WINDS = (20, 30, 80)
VEHICLE = 30
MODES = ('standard', 'combined')
DIRECTIONS = ('ahead', 'across', 'behind')
METRICS = ('sampled', 'complete', 'cut', 'held', 'ten_closed', 'trains', 'cells')
PEAKS = ('handoff_error_bound', 'flux_error_bound', 'gas_error_bound')
CHECKER = Path(__file__).with_name('check_counterflow_meshes.cjs')


def _paths(mode):
  if mode not in MODES:
    raise ValueError('Unrecognized pressure selection')
  ####
  return tuple(COVERAGE/f'vehicle_{mode}{suffix}' for suffix in ('.html', '_v1.csv', '_meshes_v1.json'))
####


def _controls(rows=None):
  """Select only the four relative wind vectors shared with the signed atlas."""
  result = {}
  for r in sizes._read(sizes.OUTPUT) if rows is None else rows:
    if r['path'] != 'forward' or float(r['crosswind_mps']) or float(r['axial_mps']) not in (-50., 0., 10., 50.):
      continue
    ####
    key = r['setting'], r['inlet'], float(r['axial_mps'])
    if key in result:
      raise ValueError('Duplicate signed wind control at '+key[0])
    ####
    result[key] = r
  ####
  return result
####


def _match(r, reference):
  if r['crosswind_mps'] or r['axial_mps'] not in (-50., 0., 10., 50.):
    return 0
  ####
  q = reference.get((r['setting'], r['inlet'], r['axial_mps']))
  if q is None:
    raise ValueError('Missing stationary wind control at '+r['setting'])
  ####
  for name, value in r.items():
    if name not in q:
      continue
    ####
    text = '' if value is None else str(value)
    if text != q[name] and (type(value) not in (float, int) or not q[name] or float(q[name]) != value):
      raise ValueError('Different '+name+' at '+r['setting'])
    ####
  ####
  return 1
####


def _check_mesh(report, raw, results, windows):
  geometry = sum(r['retained_m'] is not None for r in results)
  held = Counter(r['status'] for r in results if not r['retained_m'])
  outcomes = Counter(r['status'] for r in results if r['retained_m'])
  if (report['data_sha256'] != sha256(raw.encode()).hexdigest() or report['fields'] != geometry
      or report['angles']['forward_held'] != held or report['angles']['outcomes'] != outcomes
      or report['forward'] != sum(bool(r['retained_m']) and not r['final_length_m'] for r in results)
      or report['partial'] != sum(bool(r['partial_cell']) for r in results)
      or report['angles']['bearings'] != len(results) or report['angles']['turns']
      or report['angles']['train_fields'] != sum(r['pressure'] == 'train' and bool(r['retained_m']) for r in results)
      or report['open_ten'] != sum(bool(r['ten_open']) for r in results)
      or report['complete_cells'] != sum(r['retained_cells'] or 0 for r in results)
      or report['files'] != 4*geometry+2*windows or report['windows']['free'] != windows
      or report['windows']['meshed'] != windows or report['windows']['partial']
      or not 0. <= report['max_inventory_error'] <= 1.e-6 or not 0. <= report['max_mirror_gap'] <= 1.e-8
      or not 0. <= report['max_partition_gap'] <= 1.e-8 or set(report['volumes']) != {'band', 'layer', 'core', 'cell'}
      or not all(0. <= r['peak'] <= .005 for r in report['volumes'].values())):
    raise ValueError('The moving-nozzle mesh checks do not agree with the region inventories')
  ####
####


def _bounds(field):
  """A complete cell needs a balance, even if a later part of the plume ends at a cut."""
  c = field['case']
  if 'parts' not in field:
    return dict.fromkeys(PEAKS, 0.)
  ####
  flux = [c[k] for k in angles.wind.gas.BALANCES]
  gas = c['gas_error_bound']
  handoff = c['handoff_error_bound']
  if ((handoff is not None) != bool(c['retained_cells'])
      or any(not 0. <= x <= 1.e-7 for x in (*flux, gas, 0. if handoff is None else handoff))):
    raise ValueError('Invalid flow or cell balance at '+c['setting'])
  ####
  return dict(handoff_error_bound=handoff or 0., flux_error_bound=max(flux), gas_error_bound=gas)
####


def _study(mode, controls, files=None):
  """Reconstruct all table rows from the directions and confirm the original controls and cut states."""
  page, table, mesh = _paths(mode)
  if files is None:
    files = {f: f.read_text(encoding='utf-8') for f in (page, table, mesh)}
  ####
  raw = files[page].split('id="payload">', 1)[1].split('</script>', 1)[0]
  data = json.loads(raw)
  groups, order = data['cases'], data['order']
  if (data['guide'] != mode or data['production_claim_allowed'] is not False
      or len(groups) != 441 or set(order) != groups.keys() or data['vehicles'] != [VEHICLE]
      or data['speeds'] != list(WINDS) or data['names'] != list(angles.wind.DETAILS)
      or data['sha256'][sweep.CARDINALS] != sha256(files[table].encode()).hexdigest()
      or order != [r['setting'] for r in data['summaries']] or len(order) != len(groups)
      or any(len({k.split('/')[axis] for k in order}) != 21 for axis in (0, 1))):
    raise ValueError('Different guide settings, velocities or table digest')
  ####
  alternatives = {}
  if mode == 'combined':
    for name, label, speed in controls:
      if label != 'standard' and not speed and controls[name, 'standard', 0.]['pressure'] == 'bulk':
        if name in alternatives:
          raise ValueError('Ambiguous pressure inlet at '+name)
        ####
        alternatives[name] = label
      ####
    ####
  ####
  results, bounds = [], []
  windows = 0
  for summary in data['summaries']:
    key = summary['setting']
    g = groups[key]
    c = FullPlumeCase.model_validate_json(json.dumps(g['input']), strict=True)
    if (g['step'] != 90 or c.wind_speed or canonical_digest(c) != summary['control_sha256']
        or g['model'] != summary['pressure_inlet'] or c.total_pressure_Pa != 2026500.
        or c.total_temperature_K != 800. or c.gas.gamma != 1.4 or summary['production_claim_allowed'] is not False):
      raise ValueError('Different control at '+key)
    ####
    if 'reference' in g:
      w = g['reference']
      if (g['series'] or g['model'] != 'standard' or w['route'] != 'free' or w['wind_coupled'] is not False
          or w['input_sha256'] != summary['control_sha256'] or w['final_length_m'] is not None
          or w['shock_end_m'] is not None or summary['sampled'] or summary['pressure'] != 'free'):
        raise ValueError('Wind or final length attached to an expansion window at '+key)
      ####
      windows += 1
      continue
    ####
    expected = alternatives.get(key, 'standard')
    if (g['model'] != expected or set(g['series']) != {f'{VEHICLE}/{v}' for v in WINDS}
        or controls[key, expected, 0.]['input_sha256'] != summary['control_sha256']):
      raise ValueError('Wrong pressure selection or missing ground wind at '+key)
    ####
    check = Counter()
    for v in WINDS:
      encoded = g['series'][f'{VEHICLE}/{v}']
      series = angles._decode(encoded)
      if [item['angle'] for item in series] != [0, 90, 180]:
        raise ValueError('Unexpected bearing at '+key)
      ####
      for entry in series:
        field = entry['forward']
        r = field['case']
        bounds.append(_bounds(field))
        relative = angles.WindFrame.from_heading(v, entry['angle'], VEHICLE).relative_mps
        across = c.with_conditions(crosswind_mps=(relative[1], 0.)) if relative[1] else None
        actual = angles.wind._conditions(c, relative[0], across)
        if (r['pressure'] != summary['pressure'] or r['parent_sha256'] != summary['control_sha256']
            or canonical_digest(actual) != r['input_sha256'] or r['setting'] != key
            or r['production_claim_allowed'] is not False or (r['axial_mps'], r['crosswind_mps'], 0.) != relative
            or ('parts' in field) != bool(r.get('retained_m'))
            or bool(r['final_length_m']) != (r['status'] == 'mixed-to-thresholds')
            or ('parts' in field and (len(field['caps']) != (r['retained_cells'] or 0)
                or not field['sections'] or not field['parts'] or (r['ten_open'] and r['final_length_m'])))
            or (r.get('retained_m') and not r['final_length_m'] and relative[0] >= 0.)):
          raise ValueError('Inconsistent bearing or plume endpoint at '+key)
        ####
      ####
      check.update(angles._counts(series))
      results.extend(angles._cardinals((summary, g, VEHICLE, v), series, sizing=True))
    ####
    if any(summary[name] != n for name, n in check.items()):
      raise ValueError('Different wind classification at '+key)
    ####
  ####
  if (len(results) != 369*9 or windows != 72 or csv_text(results) != files[table]
      or sum(_match(r, controls) for r in results) != 369*4):
    raise ValueError('Incomplete moving-nozzle guide')
  ####
  _check_mesh(json.loads(files[mesh]), raw, results, windows)
  return [dict(row, **errors) for row, errors in zip(results, bounds, strict=True)]
####


def _metrics(r):
  valid = r['retained_m'] is not None
  return dict(sampled=1, complete=int(bool(r['final_length_m'])), cut=int(valid and not r['final_length_m']),
              held=int(not valid), ten_closed=int(bool(r['ten_length_m'])),
              trains=int(bool(r['shock_end_m']) and r['pressure_status'] == 'all-checks'),
              cells=r['retained_cells'] or 0)
####


def roadmap(groups, following, *, signed_rows=None):
  """Attach axial winds to straight controls and side winds to curved controls, without double counting."""
  reference = _controls(signed_rows)
  target = {g['id']: g for g in groups}
  inputs = {(p['source'], p['shape']): target[p['group']] for p in following}
  if len(inputs) != 369*2 or len(inputs) != len(following):
    raise ValueError('Expected one straight and one curved group per wind control')
  ####
  counts = {}
  for mode in MODES:
    prefix = 'vehicle_'+mode+'_'
    for group in groups:
      group.update({prefix+name: 0 for name in (*METRICS, *PEAKS)})
    ####
    for r in _study(mode, reference):
      shape = 'curved' if r['crosswind_mps'] else 'straight'
      group = inputs[r['setting'], shape]
      if group['shape'] != shape:
        raise ValueError('Wind assigned to the wrong plume shape at '+r['setting'])
      ####
      measures = _metrics(r)
      bucket = counts.setdefault((mode, r['wind_mps'], r['direction']), Counter())
      bucket.update(measures)
      for name in PEAKS:
        group[prefix+name] = max(group[prefix+name], r[name])
        bucket[name] = max(bucket[name], r[name])
      ####
      for name, value in measures.items():
        group[prefix+name] += value
      ####
    ####
  ####
  return counts
####


def summary(counts):
  lines = [
    '#### Moving nozzle across the full 21 × 21 guide', '',
    'The vehicle travels at 30 m/s. Compare the [standard guide](coverage/vehicle_standard.html) with',
    '[additional pressure trains](coverage/vehicle_combined.html). The second view replaces a bulk estimate only',
    'where a conditional inlet gives a train. Each row counts 369 wind inputs once. Another 72 settings have',
    'expansion windows only. The two guides are alternatives and their counts must stay separate.', '',
    '| Ground wind, m/s | From | Axial, m/s | Across, m/s | Mixing ends | Forward cuts | No field | Closed 10% | Checked trains, standard / combined |',
    '| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  for speed in WINDS:
    for angle, direction in zip((0, 90, 180), DIRECTIONS, strict=True):
      a, b = (counts[mode, speed, direction] for mode in MODES)
      if any(a[k] != b[k] for k in ('sampled', 'complete', 'cut', 'held', 'ten_closed')):
        raise ValueError('Separate the two treatments in the vehicle summary')
      ####
      x, y, _ = angles.WindFrame.from_heading(speed, angle, VEHICLE).relative_mps
      lines.append(f"| {speed} | {direction} | {x:g} | {y:g} | {a['complete']} | {a['cut']} | {a['held']} | "
                   f"{a['ten_closed']} | {a['trains']} / {b['trains']} |")
    ####
  ####
  lines.extend(('', '| Pressure treatment | Complete cells | Largest transfer error | Largest flow error | Largest gas error |',
                '| --- | ---: | ---: | ---: | ---: |'))
  for mode in MODES:
    cases = [r for (label, _, _), r in counts.items() if label == mode]
    peaks = ' | '.join(f"{max(r[name] for r in cases):.8g}" for name in PEAKS)
    lines.append(f"| {mode.capitalize()} | {sum(r['cells'] for r in cases):,} | {peaks} |")
  ####
  return [*lines, '',
          'Errors are relative bounds. Transfers compare the two faces of each pressure cell, including the mixed layer.',
          'The flow check covers the retained plume. The gas check verifies the occupied states. Neither measures experimental accuracy.',
          'The [speed map](coverage/rear_wind.html) compares the cut to both the pressure and concentration boundaries.',
          'Checked trains reach decay on every pressure trial before any forward cut. Full-length and',
          '10% lengths remain empty at unresolved endpoints. Compare [standard sizes](coverage/vehicle_standard_v1.csv),',
          '[combined sizes](coverage/vehicle_combined_v1.csv) and the separate [weak-jet sensitivity runs](coverage/vehicle_limits_v1.csv).',
          'The [method and limitations](full_plumes.md#moving-vehicle-across-the-sizing-guide) explain the retained gas.', '']
####


def generate(mode, folder):
  """Read a checked sweep, bind its geometry audit, and retain the viewer and key measurements."""
  page, table, mesh = _paths(mode)
  data, _, _ = models._source(folder)
  if data.get('guide') != mode:
    raise ValueError('Wrong guide in '+str(folder))
  ####
  report = subprocess.check_output(['node', str(CHECKER), '--sweep', str(folder/'wind_angles.html')])
  return {page: (folder/'wind_angles.html').read_text(encoding='utf-8'),
          table: (folder/sweep.CARDINALS).read_text(encoding='utf-8'), mesh: report.decode()}
####


def main(argv=None):
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--guide', choices=MODES, required=True)
  parser.add_argument('--sweep', type=Path, help='Use a directory produced by sweep_plume_wind with this guide')
  parser.add_argument('--check', action='store_true', help='Check the viewer, table and meshes without replacing them')
  args = parser.parse_args(argv)
  mode = args.guide
  with tempfile.TemporaryDirectory() as tmp:
    folder = args.sweep
    if folder is None:
      folder = Path(tmp)
      for name, text in sweep.build_guide(mode, [VEHICLE], WINDS, progress=print).items():
        (folder/name).write_bytes(text.encode())
      ####
    ####
    files = generate(mode, folder)
  ####
  _study(mode, _controls(), files)
  for path, text in files.items():
    if args.check:
      if text.encode() != path.read_bytes():
        raise ValueError('Changed vehicle evidence at '+path.name)
      ####
    else:
      path.write_bytes(text.encode())
    ####
  ####
  print('Verified' if args.check else 'Wrote', mode, 'vehicle comparison')
####


if __name__ == '__main__':
  main()
####
