"""Add a following flow to the paired still-air and crosswind survey.

The pressure solver works in the reference jet. Recompute a supported
train once per source. Keep a bulk decision when any reference grid
failed. Advect both new fields, including their final mixing stations.
No entrainment or wind is inferred for open expansion windows.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_source import AlignedMixing, FullPlumeCase, RadialMixing, discharge
from exhaust_plume.products._visual_full import inventory_rows
from scripts import coverage_extent as extent
from scripts import coverage_gas as gas
from scripts import coverage_pairs as pairs
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.export_plume_regions import _records

FOLLOWING = 50.
SPEEDS = (0, 50)
TEMPLATE = Path(__file__).with_suffix('.html')
OUTPUT = COVERAGE/'coflow.html'
CASES = COVERAGE/'coflow_cases_v1.csv'
SIZES = COVERAGE/'coflow_sizes_v1.csv'
REGIONS = COVERAGE/'coflow_regions_v1.csv'
PRESSURE = COVERAGE/'coflow_pressure_v1.csv'
TRANSFERS = COVERAGE/'coflow_handoffs_v1.csv'


def groups():
  """Restore both exact baseline inputs, including extended verification grids."""
  study = pairs.reference_study(_records(pairs.SOURCE), 1.4, 800., include_transfers=True)
  sources = study['sources']
  for key, pair in study['pairs'].items():
    controls = []
    free = pair[0]['route'] == 'free'
    for speed in ((0,) if free else SPEEDS):
      point = pair[speed]
      raw: dict = dict(sources['common'], **sources['settings'][point['anchor']])
      raw = gas._restore(raw, dict(point, reservoir_K=study['temperature'], gamma=study['gamma']))
      if point['reviewed']:
        raw['verification_rings'] = [*raw['verification_rings'], *sources['additional']]
      ####
      cfg = FullPlumeCase.model_validate_json(json.dumps(raw), strict=True)
      if (canonical_digest(cfg) != point['input_digest_sha256'] or cfg.wind_mps != (0., speed, 0.)
          or point['route'] not in ('train', 'bulk', 'matched', 'subsonic', 'free')):
        raise ValueError('Invalid still or transverse control at '+point['case_id'])
      ####
      if free:
        windows = []
        for window in point['windows']:
          case = cfg.with_density_window(window['target'])
          if canonical_digest(case) != window['digest']:
            raise ValueError('Unexpected density control at '+key)
          ####
          windows.append(dict(window, input=case.model_dump(mode='json')))
        ####
        yield key, [], dict(point, windows=windows)
      else:
        controls.append(dict(point, input=raw, coflow_mps=0.))
      ####
    ####
    if controls:
      yield key, controls, study['pressure'].get(key, [])
    ####
  ####
####


def following(point):
  config = FullPlumeCase.model_validate_json(json.dumps(point['input']), strict=True)
  return config.with_conditions(coflow_mps=FOLLOWING)
####


def launch(point):
  config = following(point)
  if point['route'] == 'train':
    return solve_core(config, discharge(config))
  ####
  return extent._launch(config, point)
####


def _profile(point, core, reference):
  config = following(point)
  if (not isinstance(config.profile, AlignedMixing) or core.source != discharge(config)
      or point['route'] != core.route or point['train_status'] != core.stop):
    raise ValueError('Different outlet for '+config.case_id)
  ####
  fixed = RadialMixing.model_validate(config.profile.model_dump(exclude={'concentration_edges'}))
  cfg, result, checks, extra = gas._point(config.model_copy(update={'profile': fixed}), core)
  digest = canonical_digest(config)
  errors = extra.get('state_errors')
  recovery = extra.get('recovery')
  if (cfg != config or digest != result['source_digest_sha256'] or result['route'] != core.route
      or result['stop'] != 'mixed-to-thresholds' or result['wave_count'] != point['complete_cells']
      or not all(checks) or not result['wind_coupled'] or result['peak_flux_error'] > 1.e-7
      or not errors or max(errors.values()) > 1.e-7 or not recovery):
    raise ValueError('Unverified following field at '+config.case_id)
  ####
  claim = result.get('decay_range') or {}
  row = {k: point[k] for k in pairs.KEYS}
  row.update(case_id=cfg.case_id, input_digest_sha256=digest, source_digest_sha256=digest, coflow_mps=FOLLOWING,
             shock_end_m=_round(result['shock_end_m']), decay_earliest_m=_round(claim.get('earliest_m')),
             decay_latest_m=_round(claim.get('latest_m')), maximum_core_knudsen=extra['core_knudsen'],
             uniform_atmosphere_caution=result['uniform_atmosphere_caution'],
             low_temperature_caution=result['ranges']['temperature_K'][0] < 100.)
  parts = _round(list(inventory_rows(result)))
  vectors = gas.region_vectors(parts, extra['measures'], row)
  regions, faces = [], []
  readings, cells, portions = gas.region_tables(dict(extra, parts=parts, row=row), vectors, regions, faces)
  worst = max((f[k] for f in faces for k in gas.BALANCES), default=None)
  pressure = list(gas._pressure_rows(cfg.case_id, _round(result['radial_checks'])))
  trials = [[g[k] for k in gas.COMPARISON] for g in pressure]
  if core.route == 'train' and ([g[:4]+g[5:] for g in trials] != [g[:2]+g[3:5]+g[7:] for g in reference]
                                or [f[2][:2] for f in cells] != [c[2:] for c in point['cycles']]):
    raise ValueError('Reference pressure changed at '+cfg.case_id)
  ####
  owner = dict(readings=readings, cells=cells, portions=portions, sections=extra['sections'], trials=trials,
               rimError=extra['plot_error_width'], balance=worst)
  shared = ('frame_id', 'reference_diameter_m', 'knudsen_limit', 'scale_height_m', 'extent_status')
  base = dict(row, input=result['config'], guide_id=point['guide_id'], **{k: point[k] for k in shared})
  profile = pairs.retained(cfg.case_id, row, owner, base, [g[:2] for g in gas.FINE_GRIDS], 1)
  summary = dict(row, parent_case_id=point['case_id'], parent_input_sha256=point['input_digest_sha256'],
                 max_flux_error_bound=_round(result['peak_flux_error']), max_cell_error_bound=worst,
                 max_gas_error_bound=max(errors.values()), preview_error_over_width=owner['rimError'],
                 driver='+'.join(result['extent_driver']), production_claim_allowed=False)
  for name, positions in zip(gas.RECOVERY, recovery[:-1], strict=True):
    for axis, value in zip(gas.LOCATIONS, positions, strict=True):
      summary[f'recovery_{name}_{axis}'] = value
    ####
  ####
  bracket = recovery[-1]
  summary.update(last_supersonic_from_m=bracket[0] if bracket else None,
                 last_supersonic_to_m=bracket[1] if bracket else None)
  _mixing_measurements(summary, checks)
  return dict(profile=profile, case=summary, regions=regions, handoffs=faces, pressure=pressure, trials=trials)
####


def _mixing_measurements(summary, checks):
  for (_, nodes, _), dims in zip(gas.TRIALS[-3:], checks, strict=True):
    if not dims:
      raise ValueError('Missing aligned mixing result')
    ####
    path, width = dims
    summary[f'path_{nodes}_m'] = _round(path)
    summary[f'width_{nodes}_m'] = _round(width)
  ####
####


def evaluate(group):
  key, controls, reference = group
  if not controls:
    return key, []
  ####
  core = launch(controls[0])
  return key, [_profile(point, core, reference) for point in controls]
####


def _size_rows(key, fields):
  design, condition = key.split('/')
  for c in fields:
    case = c['case_id']
    inputs = FullPlumeCase.model_validate_json(json.dumps(c['input']), strict=True)
    if canonical_digest(inputs) != c['input_digest_sha256'] or inputs.case_id != case:
      raise ValueError('Stale field input for '+case)
    ####
    row = dict(design=design, condition=condition, **{k: c[k] for k in pairs.KEYS}, coflow_mps=c['coflow_mps'])
    row.update(reservoir_K=inputs.total_temperature_K, reservoir_Pa=inputs.total_pressure_Pa,
               gamma=inputs.gas.gamma, production_claim_allowed=False)
    for name, position in zip(gas.RECOVERY, c['recovery'][:3], strict=True):
      row[f'recovery_{name}_path_m'] = position[0]
    ####
    bracket = c['recovery'][3]
    row.update(last_supersonic_from_m=bracket[0] if bracket else None,
               last_supersonic_to_m=bracket[1] if bracket else None)
    if max(p[0] for p in c['recovery'][:3]) != c['fields'][0][0]:
      raise ValueError('Wrong last crossing at '+case)
    ####
    for level, values in zip(pairs.LEVELS, c['fields'], strict=True):
      yield dict(row, minimum_exhaust_fraction=level, **dict(zip(pairs.COLUMNS, values, strict=True)))
    ####
  ####
####


def _join(controls, reference, results):
  if len(results) != len(controls):
    raise ValueError('Missing wind field')
  ####
  fields = list(controls)
  trials = [list(t) for t in reference]
  for parent, item in zip(controls, results, strict=True):
    case = item['case']
    profile = item['profile']
    if (case['parent_case_id'] != parent['case_id'] or case['parent_input_sha256'] != parent['input_digest_sha256']
        or profile['input'] != following(parent).model_dump(mode='json') or case['case_id'] != profile['case_id']
        or profile['input_digest_sha256'] != case['input_digest_sha256']
        or any(profile[k] != parent[k] for k in ('route', 'train_status', 'complete_cells', 'crosswind_mps'))
        or len(item['handoffs']) != (case['complete_cells'] or 0)
        or case['path_128_m'] != profile['fields'][0][0] or case['width_128_m'] != profile['fields'][0][1]):
      raise ValueError('Incorrect parent or geometry for '+case['case_id'])
    ####
    if profile['route'] == 'train':
      for combined, trial in zip(trials, item['trials'], strict=True):
        combined.append(trial[4])
      ####
    elif item['trials'] or item['handoffs']:
      raise ValueError('Unexpected pressure claim for '+case['case_id'])
    ####
    recovered: list[list | None] = [[case[f'recovery_{name}_{axis}'] for axis in gas.LOCATIONS] for name in gas.RECOVERY]
    lower, upper = case['last_supersonic_from_m'], case['last_supersonic_to_m']
    recovered.append([lower, upper] if lower is not None else None)
    faces = [[row[k] for k in gas.TRANSFERS] for row in item['handoffs']]
    fields.append(dict(profile, recovery=recovered, cell_transfers=faces))
  ####
  for profile in fields:
    for cycle, face in zip(profile['cycles'], profile['cell_transfers'], strict=True):
      if cycle[2:] != face[:2]:
        raise ValueError('Mismatched transfer for '+profile['case_id'])
      ####
    ####
  ####
  return dict(fields=fields, trials=trials)
####


def inlet_payload(alternatives):
  """Use the same disk and gas schema. Keep all four trial paths traceable to the inlet."""
  compact = {}
  for name, result in alternatives.items():
    if not result['fields']:
      continue
    ####
    rows = [[r[k] for k in ('rings', 'trial', 'handoff_D', 'stop', 'completed_cycles', 'still_decay_m',
                            'wind_decay_m', 'minimum_axial_mach', 'following_decay_m', 'oblique_decay_m')]
            for r in result['trials']]
    compact[name] = dict(model=result['model'], trials=rows, fields=result['fields'])
  ####
  return dict(coflow=compact, gamma=1.4, temperature=800., levels=pairs.LEVELS, columns=pairs.COLUMNS)
####


def render(series, *, alternatives=None):
  payload = dict(coflow=series, gamma=1.4, temperature=800., levels=pairs.LEVELS, columns=pairs.COLUMNS)
  page = pairs.render_winds(TEMPLATE, payload)
  marker = '/* WIND_INLETS */'
  if page.count(marker) != 1:
    raise ValueError('Missing alternate wind comparison')
  ####
  controls = '/* WIND_RANGES */'
  if page.count(controls) != 1:
    raise ValueError('Missing four-wind comparison ranges')
  ####
  sketch = '/* WIND_DRAWING */'
  if page.count(sketch) != 1:
    raise ValueError('Missing dimensioned drawing')
  ####
  page = page.replace(sketch, TEMPLATE.with_name('coverage_wind_drawing.js').read_text(encoding='utf-8'))
  script = TEMPLATE.with_name('coverage_wind_ranges.js').read_text(encoding='utf-8')
  return page.replace(controls, script).replace(marker, pairs._payload(inlet_payload(alternatives or {})))
####


def read_study(path=OUTPUT, *, complete=True):
  """Read only inert data. Match the wind vectors to their exact solver identifiers."""
  text = path.read_text(encoding='utf-8')
  raw = text.split('id="paired-data">', 1)[1].split('</script>', 1)[0]
  data = json.loads(raw)
  if (data['columns'] != list(pairs.COLUMNS) or data['levels'] != list(pairs.LEVELS)
      or (data['gamma'], data['temperature']) != (1.4, 800.)):
    raise ValueError('Incorrect plume columns or gas')
  ####
  study = data['coflow']
  names = set()
  windows = 0
  for key, group in study.items():
    if 'window' in group:
      windows += 1
      if (group['window']['route'] != 'free' or 'fields' in group
          or [v['target'] for v in group['window']['windows']] != list(pairs.RATIOS)):
        raise ValueError('Wrong open launch for '+key)
      ####
      continue
    ####
    for point, velocity in zip(group['fields'], ((0, 0), (0, 50), (50, 0), (50, 50)), strict=True):
      name = point['case_id']
      if (name in names or tuple(point['input']['wind_mps']) != (*velocity, 0.)
          or (point['coflow_mps'], point['crosswind_mps']) != velocity
          or name != point['input']['case_id'] or len(point['recovery']) != 4):
        raise ValueError('Wrong wind identity for '+key)
      ####
      names.add(name)
    ####
  ####
  if complete and (len(names), windows) != (1476, 72):
    raise ValueError('Missing wind comparison')
  ####
  return study
####


def roadmap(groups, estimates, *, study=None):
  """Count following air separately without relabeling any main guide decisions."""
  by_id = {r['case_id']: r for r in estimates}
  by_group = {r['id']: r for r in groups}
  for g in groups:
    g.update(coflow_attempts=0, coflow_outputs=0, coflow_trains=0, coflow_cells=0, coflow_bulk=0)
  ####
  cases = []
  ten = pairs.LEVELS.index(.1)
  if study is None:
    study = read_study()
  ####
  for source, item in study.items():
    if 'window' in item:
      guide = by_id[item['window']['guide_id']]
      if guide['status'] != 'window' or guide['route'] != 'free':
        raise ValueError('Wind applied to an open atmosphere at '+source)
      ####
      continue
    ####
    for i, field in enumerate(item['fields'][2:]):
      control = item['fields'][i]
      tag = field['guide_id']
      guide = by_id[tag]
      shape = 'curved' if i else 'straight'
      if (guide['status'] != 'modeled' or not field['fields'] or guide['shape'] != shape
          or control['guide_id'] != tag or field['route'] != guide['route']
          or field['complete_cells'] != guide['complete_cells']
          or control['shock_end_m'] != guide['shock_end_m']
          or gas._key(control['input']) != gas._key(guide['input'])
          or following(control).model_dump(mode='json') != field['input']
          or any(a[:len(gas.METRICS)] != b[:len(gas.METRICS)]
                 for a, b in zip(guide['regions'], control['fields'], strict=True))):
        raise ValueError('Wind field differs from its original guide setting at '+tag)
      ####
      g = by_group[guide['group']]
      g['coflow_attempts'] += 1
      g['coflow_outputs'] += 1
      g['coflow_trains'] += int(field['route'] == 'train')
      g['coflow_cells'] += field['complete_cells'] or 0
      g['coflow_bulk'] += int(field['route'] == 'bulk')
      values = dict(zip(pairs.COLUMNS, field['fields'][ten], strict=True))
      cases.append(dict(group=guide['group'], guide_id=tag, case_id=field['case_id'], shape=shape,
                        comparison=f'coflow.html#{source}/{ten}/{i+2}', source=source, route=field['route'],
                        complete_cells=field['complete_cells'], shock_end_m=field['shock_end_m'],
                        reference_shock_end_m=guide['shock_end_m'], reference_path_m=guide['regions'][ten][0],
                        reference_width_m=guide['regions'][ten][1], uniform_caution=field['uniform_atmosphere_caution'],
                        cold=field['low_temperature_caution'], whole_path_m=field['fields'][0][0],
                        whole_width_m=field['fields'][0][1], **{k: values[k] for k in (
                          'end_m', 'maximum_diameter_m', 'volume_mean_temperature_K', 'volume_mean_pressure_Pa', 'max_mach')}))
    ####
  ####
  return cases
####


def summary(cases):
  from statistics import median

  lines = [
    '#### What changes in a following stream?',
    '',
    'The [four-way comparison](coverage/coflow.html) keeps the reference supply at 800 K, 2,026,500 Pa and γ = 1.4.',
    'It covers 21 nozzle designs and 21 atmospheric settings. The [matrix](coverage/index.html#coflow) counts only',
    'the additional flows at 50 m/s along the nozzle axis. The two corresponding controls use zero axial air speed.',
    'All four [region sizes and gas properties](coverage/coflow_sizes_v1.csv) use the same 369 coupled sources.',
    'The other 72 settings show only the initial expansion in thin air or vacuum.',
    '',
    '| Additional stream | Inputs | Trains | Bulk | No train needed | Median 10% path change | 10% width change |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  for shape, label in [('straight', 'Along only'), ('curved', 'Along and across')]:
    selected = [c for c in cases if c['shape'] == shape]
    n = len(selected)
    trains = sum(c['route'] == 'train' for c in selected)
    bulk = sum(c['route'] == 'bulk' for c in selected)
    length = median(c['end_m']/c['reference_path_m']-1 for c in selected)
    width = median(c['maximum_diameter_m']/c['reference_width_m']-1 for c in selected)
    lines.append(f'| {label} | {n:,} | {trains} | {bulk} | {n-trains-bulk} | {length:+.1%} | {width:+.1%} |')
  ####
  trains = [c for c in cases if c['route'] == 'train']
  count = sum(c['complete_cells'] for c in trains)
  lines.extend([
    '',
    'The added air changes advection and entrainment. Reference pressure cycles retain their original amplitudes.',
    f"There are {count:,} [cells](coverage/coflow_handoffs_v1.csv) with {count-len(trains):,} shared internal faces.",
    'The [pressure trials](coverage/coflow_pressure_v1.csv) report the distance to decay for each coupled path.',
    'A bulk estimate withholds the cell count. The [recovery distances](coverage/coflow_cases_v1.csv) separate',
    'the final Mach 1 crossing from thermal, velocity and concentration limits. The [regional inventory](coverage/coflow_regions_v1.csv)',
    'includes both partitions. Add one partition at a time. The [Sandia comparison](validation/supplements/sandia_coflow_v1/README.md)',
    'shows excess centerline concentration and a change in sign of the width error. Longer tails are unverified.',
    '',
  ])
  return lines
####


def assemble(jobs, results):
  settings = {}
  cases, sizes, regions, faces, pressure = [], [], [], [], []
  for (key, controls, reference), (name, items) in zip(jobs, results, strict=True):
    if key != name or name in settings or bool(controls) != bool(items):
      raise ValueError('Invalid wind group at '+key)
    ####
    if not controls:
      settings[name] = dict(window=reference)
      continue
    ####
    settings[name] = _join(controls, reference, items)
    sizes.extend(_size_rows(name, settings[name]['fields']))
    design, condition = name.split('/')
    for item in items:
      cases.append(dict(design=design, condition=condition, **item['case']))
      regions.extend(item['regions'])
      faces.extend(item['handoffs'])
      pressure.extend(item['pressure'])
    ####
  ####
  counts = Counter(row['route'] for row in cases)
  if (len(settings) != 441 or len({row['case_id'] for row in sizes}) != 1476
      or counts != dict(train=98, bulk=596, subsonic=26, matched=18) or len(pressure) != 980):
    raise ValueError('Reference nozzle or atmospheric coverage changed')
  ####
  from scripts import coverage_inlet_winds as inlets

  other = inlets.read_study(list(inlets.groups(settings)))
  return {CASES: csv_text(cases), SIZES: csv_text(sizes), REGIONS: csv_text(regions), PRESSURE: csv_text(pressure),
          TRANSFERS: csv_text(faces), OUTPUT: render(settings, alternatives=other)}
####


def build():
  jobs = list(groups())
  workers = max(1, min(6, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    return assemble(jobs, map(evaluate, jobs))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(jobs, pool.map(evaluate, jobs))
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, content in build().items():
    if args.check:
      if path.read_text(encoding='utf-8') != content:
        raise ValueError('Outdated coflow study '+path.name)
      ####
    else:
      path.write_text(content, encoding='utf-8')
    ####
  ####
####


if __name__ == '__main__':
  main()
####
