"""Compare direct sonic injection with the corresponding pressure and bulk controls."""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path

from exhaust_plume.contracts import canonical_digest
from scripts import coverage_pairs as pairs, validate_sonic_face as face
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_resolution import LEVELS, METRICS

TEMPLATE = Path(__file__).with_suffix('.html')
PAGE = COVERAGE/'sonic_face.html'
TABLE = COVERAGE/'sonic_face_v1.csv'
CONTINUATION = COVERAGE/'sonic_continuation_v1.csv'
ENTRANCE = COVERAGE/'sonic_entrance_v1.csv'
MODELS = ('direct', 'original', *(str(drop) for drop in face.sonic.DROPS))
NAMES = ('complete_cells', 'shock_end_m', 'decay_minimum_cells', 'decay_maximum_cells', 'decay_earliest_m', 'decay_latest_m')


def _check_study(group, item):
  job, ratio, periods, winds, controls = group
  _, _, cfg, _, plan = job
  launches = dict(face.trials.cases(cfg, plan['atlas']))
  checks = item['trials']
  if (item['source'] != cfg.model_dump(mode='json') or item['spacing_ratio'] != ratio or item['periods'] != periods
      or item['status'] != face.mixed.admitted({r['trial']: r for r in checks}, plan['atlas'])
      or list(item['conditions']) != [str(w) for w, _ in winds]
      or set(item['fields']) != {w for w, d in item['conditions'].items() if d['status'] == 'conditional'}):
    raise ValueError('Invalid study or wind controls at '+cfg.case_id)
  ####
  for result, (tag, trial) in zip(checks, launches.items(), strict=True):
    if result['trial'] != tag or result['input_sha256'] != canonical_digest(trial):
      raise ValueError('Input mismatch at '+cfg.case_id)
    ####
  ####
  primary = launches['radial-'+str(plan['atlas']['field_rings'])]
  for i, (speed, suffix) in enumerate(winds):
    condition = item['conditions'][str(speed)]
    if controls and (condition['case_id'] != controls[i]['case_id'] or condition['bulk'] != controls[i]['regions']
                     or condition['input_sha256'] != controls[i]['input_digest_sha256']):
      raise ValueError('Bulk input mismatch at '+cfg.case_id)
    ####
    point = item['fields'].get(str(speed))
    if not point:
      if condition['status'] == 'conditional' or (condition['status'] != item['status'] and (
          not speed or condition['status'] != 'overlap' or item['status'] != 'conditional')):
        raise ValueError('Unsupported field at '+cfg.case_id)
      ####
      continue
    ####
    c = face.trials.wind_case(primary, speed)
    ends = [d[suffix+'_decay_m'] for d in checks]
    if (item['status'] != 'conditional' or c.model_dump(mode='json') != point['input']
        or (controls and point['guide_id'] != controls[i]['case_id'])
        or canonical_digest(c) != point['input_digest_sha256'] or point['complete_cells'] != len(point['cycles'])
        or (point['decay_earliest_m'], point['decay_latest_m']) != (min(ends), max(ends))
        or len(point['fields']) != len(LEVELS) or point['shock_end_m'] != point['cycles'][-1][1][0]
        or [v[3] for v in point['cycles'][-2:]] != [1, 2]):
      raise ValueError('Unverified direct field at '+cfg.case_id)
    ####
  ####
####


def read_study(inputs=None):
  """Reject mismatched controls or fields before using any measured scores."""
  spec = face.specifications()
  paths = (face.SHAPES, face.PREDICTIONS, face.REGIONS, face.TRANSFERS)
  files = {p: p.read_text(encoding='utf-8') for p in paths}
  results = json.loads(face.RESULTS.read_bytes())
  expected = face.score(spec, files)
  if any(results.get(k) != v for k, v in expected.items()):
    raise ValueError('Unbound direct inlet results or controls')
  ####
  capture = json.loads(files[face.SHAPES])
  if (capture['controls_sha256'] != sha256(face.PROTOCOL.read_bytes()).hexdigest()
      or capture['guide_sha256'] != sha256(face.GUIDE.read_bytes()).hexdigest()
      or capture['production_claim_allowed'] is not False):
    raise ValueError('Inlet protocol changed')
  ####
  data = capture['studies']
  rows = []
  groups = list(face.groups(spec, inputs))
  if [group[0][2].case_id for group in groups] != list(data):
    raise ValueError('Incorrect direct inlet sources')
  ####
  for group in groups:
    item = data[group[0][2].case_id]
    _check_study(group, item)
    rows.extend(item['trials'])
  ####
  if csv_text(rows) != files[face.PREDICTIONS]:
    raise ValueError('Inconsistent pressure ledger')
  ####
  return data, results
####


def longer_study(baseline, inputs=None):
  """Verify the larger budget against every unchanged control and original case."""
  from scripts import validate_sonic_continuation as longer

  spec = longer.specifications()
  files = {file: file.read_text(encoding='utf-8') for file in (
    longer.STUDY, longer.TRIALS, longer.REGIONS, longer.TRANSFERS, longer.CONTRACTION)}
  capture = json.loads(files[longer.STUDY])
  ratings = json.loads(longer.SCORES.read_bytes())
  if (capture['protocol_sha256'] != spec[2]['digest'] or capture['production_claim_allowed'] is not False
      or capture['original_sha256'] != sha256(face.SHAPES.read_bytes()).hexdigest()
      or any(ratings.get(k) != v for k, v in longer.score(spec, files).items())
      or ratings['scores']['1']['original'] != json.loads(face.RESULTS.read_bytes())['direct']):
    raise ValueError('Stale continuation inputs or comparison')
  ####
  data = capture['studies']
  groups = list(longer.selected(spec, baseline, inputs))
  if [key for key, _ in groups] != list(data):
    raise ValueError('Wrong cases repeated with increased budget')
  ####
  rows = []
  for key, group in groups:
    item, control = data[key], baseline[key]
    _check_study(group, item)
    if item['original_status'] != control['status']:
      raise ValueError('Incorrect initial decision at '+key)
    ####
    for first, last in zip(control['trials'], item['trials'], strict=True):
      longer._compare(first, last)
      rows.append(dict(original_id=key, original_input_sha256=first['input_sha256'], original_stop=first['stop'],
                       original_reason=first['reason'], **last))
    ####
  ####
  if csv_text(rows) != files[longer.TRIALS]:
    raise ValueError('Changed longer pressure ledger')
  ####
  return data, ratings
####


def _records(name):
  with (COVERAGE/f'sonic_shapes_{name}_v1.csv').open(encoding='utf-8') as stream:
    yield from csv.DictReader(stream)
  ####
####


def bind_starts(data):
  """Attach all earlier assumptions at each exact guide input, including failed starts."""
  controls = {c['case_id']: c for study in data.values() for c in study['conditions'].values() if 'case_id' in c}
  cases = {}
  for row in _records('cases'):
    reference = row['original_case_id']
    if reference not in controls:
      continue
    ####
    control = controls[reference]
    key = row['sonic_log_density_drop']
    if (key not in MODELS[2:] or row['original_input_sha256'] != control['input_sha256']
        or key in control.setdefault('starts', {}) or row['case_id'] in cases):
      raise ValueError('Invalid isentropic control at '+reference)
    ####
    item = dict(status=row['train_status'], route=row['route'], digest=row['input_digest_sha256'],
                complete_cells=int(row['complete_cells']) if row['complete_cells'] else None,
                shock_end_m=float(row['shock_end_m']) if row['shock_end_m'] else None)
    cases[row['case_id']] = item
    control['starts'][key] = item
  ####
  checks, regions = defaultdict(list), defaultdict(dict)
  for row in _records('pressure'):
    if row['case_id'] in cases:
      checks[row['case_id']].append(row)
    ####
  ####
  for row in _records('regions'):
    name = row['case_id']
    if name in cases and row['part'] in ('retained', 'minimum'):
      k = float(row['at_least'] or 0.)
      if row['source_digest_sha256'] != cases[name]['digest'] or k in regions[name]:
        raise ValueError('Mismatched gas inventory at '+name)
      ####
      regions[name][k] = [float(row[f]) for f in METRICS]
    ####
  ####
  if any(set(d.get('starts', {})) != set(MODELS[2:]) for d in controls.values()):
    raise ValueError('Missing choked expansion assumption')
  ####
  grid = {(192, 2) if n == '192_half' else (n, 1) for n in face.sonic.PRESSURE_KEYS}
  for key, item in cases.items():
    trials = checks[key]
    passed = [t for t in trials if t['stop'] == face.trials.DECAY]
    if (len(trials) != len(grid) or {(int(t['rings']), int(t['step_divisor'])) for t in trials} != grid
        or (len(trials) == len(passed)) != (item['route'] == 'train') or set(regions[key]) != set(LEVELS)):
      raise ValueError('Incorrect number of pressure trials or inventories at '+key)
    ####
    item.update(decayed=len(passed), fields=[regions[key][k] for k in LEVELS])
    if item['route'] == 'train':
      cells = [int(t['cells']) for t in trials]
      ends = [float(t['coupled_candidate_m']) for t in trials]
      item.update(decay_minimum_cells=min(cells), decay_maximum_cells=max(cells),
                  decay_earliest_m=min(ends), decay_latest_m=max(ends))
    ####
  ####
####


def roadmap(groups, estimates):
  """Overlay direct sonic tests on the existing bulk cases. The spacing jets remain a separate set."""
  from scripts.coverage_gas import _key
  from scripts import validate_sonic_transfer as extended

  studies, scores = read_study(estimates)
  entrances = extended.combined(estimates)
  repeats, follow = longer_study(studies, estimates)
  refs = {r['case_id']: r for r in estimates}
  index = {g['id']: g for g in groups}
  for group in groups:
    group.update(face_attempts=0, face_outputs=0, face_withheld=0, face_cells=0,
                 face_repeated=0, face_recovered=0, face_recovered_cells=0,
                 face_long_attempts=0, face_long_outputs=0, face_long_cells=0)
  ####
  decisions = []
  keys = ('area_ratio', 'nozzle', 'lip_angle_deg', 'ambient_Pa', 'geopotential_altitude_km', 'shape',
          'crosswind_mps', 'exit_diameter_m', 'gamma', 'reservoir_Pa', 'reservoir_K')
  quantities = ('end_m', 'maximum_diameter_m', 'volume_mean_temperature_K', 'volume_mean_pressure_Pa', 'max_mach')
  for name, study in studies.items():
    if study['spacing_ratio'] is not None:
      continue
    ####
    for speed, condition in study['conditions'].items():
      key = condition['case_id']
      ref = refs[key]
      field = study['fields'].get(speed)
      group = index[ref['group']]
      if (ref['route'] != 'bulk' or ref['status'] != 'modeled' or ref['train_status'] != 'sonic-exit'
          or ref['source_id'] != name or ref['crosswind_mps'] != int(speed)
          or ref['input_digest_sha256'] != condition['input_sha256'] or ref['regions'] != condition['bulk']
          or (field and (_key(field['input']) != _key(ref['input']) or field['input']['mixing'] != ref['input']['mixing']))):
        raise ValueError('Changed sonic guide control at '+key)
      ####
      group['face_attempts'] += 1
      if field:
        group['face_outputs'] += 1
        group['face_cells'] += field['complete_cells']
      else:
        group['face_withheld'] += 1
      ####
      # The viewer compares still air to one wind. Show 50 m/s for the straight row.
      link = f"sonic_face.html#{name}/{int(speed) or 50}/0.1/pressure-cells/peak_departure"
      row = dict(group=ref['group'], guide_id=key, **{k: ref[k] for k in keys}, standard='bulk',
                 experimental=condition['status'], comparison=link,
                 trials_decayed=sum(t['stop'] == face.trials.DECAY for t in study['trials']),
                 balance_bound=field['cell_error_bound'] if field else None)
      more = repeats.get(name)
      continued = more['fields'].get(speed) if more else None
      if more:
        group['face_repeated'] += 1
        if continued and not field:
          group['face_recovered'] += 1
          group['face_recovered_cells'] += continued['complete_cells']
        ####
      ####
      row.update({'mixed_'+k: field[k] if field else None for k in NAMES})
      row.update(continuation=more['conditions'][speed]['status'] if more else None,
                 continuation_link=link+'/60000' if more else None,
                 continuation_decayed=sum(t['stop'] == face.trials.DECAY for t in more['trials']) if more else None,
                 continuation_10pct_m=continued['fields'][LEVELS.index(.1)][0] if continued else None,
                 continuation_width_m=continued['fields'][LEVELS.index(.1)][1] if continued else None,
                 **{'continuation_'+k: continued[k] if continued else None for k in NAMES})
      extended_study = entrances.get(name)
      chosen = extended_study['fields'].get(speed) if extended_study else None
      if extended_study:
        if field or more:
          raise ValueError('Repeated Mach 1 follow-up at '+name)
        ####
        group['face_long_attempts'] += 1
        if chosen:
          group['face_long_outputs'] += 1
          group['face_long_cells'] += chosen['complete_cells']
        ####
      ####
      contact = (extended_study or {}).get('contact')
      transfer = (extended_study or {}).get('transfer')
      row.update(entrance_contact=contact['used'] if contact else None,
                 transfer_used=transfer['used'] if transfer else None,
                 transfer_qualified=transfer['qualified'] if transfer else None,
                 entrance_handoff_D=extended_study['source']['march']['mixed_handoff_diameters'] if extended_study else None,
                 entrance_comparisons=len(contact['checks']) if contact else None,
                 entrance_unchanged=sum(c['repeatable'] for c in contact['checks']) if contact else None,
                 entrance=extended_study['conditions'][speed]['status'] if extended_study else None,
                 entrance_link=link+'/long' if extended_study else None,
                 entrance_decayed=(sum(t['stop'] == face.trials.DECAY for t in extended_study['trials'])
                                   if extended_study else None),
                 entrance_10pct_m=chosen['fields'][LEVELS.index(.1)][0] if chosen else None,
                 entrance_width_m=chosen['fields'][LEVELS.index(.1)][1] if chosen else None,
                 **{'entrance_'+k: chosen[k] if chosen else None for k in NAMES})
      for label, values in (('standard_', ref['regions']), ('mixed_', field['fields'] if field else None)):
        vector = values[LEVELS.index(.1)] if values else None
        row.update({label+'ten_'+k: vector[METRICS.index(k)] if vector else None for k in quantities})
      ####
      decisions.append(row)
    ####
  ####
  if (len({d['guide_id'] for d in decisions}) != len(decisions)
      or any(g['face_attempts'] > g['size_bulk'] or g['face_outputs']+g['face_withheld'] != g['face_attempts']
             for g in groups)):
    raise ValueError('Missing or repeated sonic controls')
  ####
  return decisions, dict(scores, follow=follow)
####


def summary(decisions, scores):
  """Distinguish pressure decay, spatial admission and evidence for the early periods."""
  lines = [
    '#### How much of a choked plume can we resolve from the nozzle face?',
    '',
    'The [direct inlet comparison](coverage/sonic_face.html) starts at Mach 1 with no prescribed expansion.',
    'These controls already have a bulk size in the guide. They have exit pressure above ambient and at most',
    'four times ambient. The [table](coverage/sonic_face_v1.csv) also gives the three assumed expansions.',
    'Use the [matrix](coverage/index.html#inlet) to find these tests by nozzle and atmosphere.',
    '',
    '| Shape | Inputs | Fields | Withheld | Cells per train | Pressure end, m |',
    '| --- | ---: | ---: | ---: | ---: | ---: |',
  ]
  for shape, name in (('straight', 'Straight'), ('curved', 'Washed')):
    rows = [r for r in decisions if r['shape'] == shape]
    ok = [r for r in rows if r['experimental'] == 'conditional']
    cells = f"{min(r['mixed_decay_minimum_cells'] for r in ok)}–{max(r['mixed_decay_maximum_cells'] for r in ok)}" if ok else '—'
    end = (f"{min(r['mixed_decay_earliest_m'] for r in ok):.3g}–"
           f"{max(r['mixed_decay_latest_m'] for r in ok):.3g}") if ok else '—'
    lines.append(f'| {name} | {len(rows)} | {len(ok)} | {len(rows)-len(ok)} | {cells} | {end} |')
  ####
  fields = [r for r in decisions if r['experimental'] == 'conditional']
  total = sum(r['mixed_complete_cells'] for r in fields)
  repeated = [r for r in decisions if r['continuation']]
  added = [r for r in repeated if r['continuation'] == 'conditional' and r['experimental'] != 'conditional']
  longer = scores['follow']
  tested = [r for r in decisions if r['entrance']]
  qualified = [r for r in tested if r['entrance'] == 'conditional']
  lines.extend([
    '',
    f'This adds {total:,} experimental cells with {total-len(fields):,} interior handoffs to inspect.',
    'Ranges span all ten pressure checks for admitted fields. Missing fields keep the original bulk estimate.',
    f"Separately, {len(scores['scored_ratios'])} of {scores['matched_settings']} cold-jet settings with measurements",
    'meet the [conditions for comparing early spacing](validation/supplements/sonic_face_v1/README.md).',
    'Those measurements do not test wind, late pressure decay or full plume dimensions.',
    '',
    f"The [60,000-iteration repeat](coverage/sonic_continuation_v1.csv) covers {len(repeated)} existing guide cases.",
    f"It gives {len(added)} additional fields with {sum(r['continuation_complete_cells'] for r in added):,} cycles.",
    f"The separate cold-jet comparison now admits {len(longer['ratios']['all'])} of {scores['matched_settings']} measured settings.",
    f"The [longer entrance](coverage/sonic_entrance_v1.csv) gives {len(qualified)} of {len(tested)} more fields.",
    f"These add {sum(r['entrance_complete_cells'] for r in qualified):,} cycles. Across all three calculations,",
    f"{len(fields)+len(added)+len(qualified)} of {len(decisions)} guide controls have a direct Mach 1 result.",
    f"Of these, {sum(r['entrance_contact'] is True and r['entrance'] == 'conditional' for r in tested)} fields use the",
    '[two-sided startup](validation/supplements/sonic_contact_v1/README.md) with repeatability checks.',
    f"Another {sum(r['transfer_used'] is True and r['entrance'] == 'conditional' for r in tested)} fields use the",
    '[4.5 diameter handoff](validation/supplements/sonic_transfer_v1/README.md).',
    'Count each setting once. Transferring to downstream marching at a different point changes the calculation.',
    '',
  ])
  return lines
####


def comparison(data):
  """Long form in SI. Repeat labels and explicit stops for spreadsheet filtering."""
  for name, study in data.items():
    cfg = study['source']
    for wind, control in study['conditions'].items():
      fields = study['fields'].get(wind, {})
      options = {'direct': dict(fields, status=control['status'])}
      if 'starts' in control:
        options.update(original=dict(fields=control['bulk'], status='sonic-exit', route='bulk'), **control['starts'])
      ####
      for model, choice in options.items():
        for i, level in enumerate(LEVELS):
          values = choice.get('fields')
          gas = values[i][:len(METRICS)] if values else [None]*len(METRICS)
          row = dict(series='spacing' if study['spacing_ratio'] else 'guide', source_id=name,
                     guide_case_id=control.get('case_id'), model=model, wind_mps=int(wind), at_least=level,
                     exit_diameter_m=study['diameter_m'], gamma=cfg['gas']['gamma'],
                     reservoir_Pa=cfg['total_pressure_Pa'], reservoir_K=cfg['total_temperature_K'],
                     ambient_Pa=cfg['ambient_pressure_Pa'], ambient_K=cfg['ambient_temperature_K'],
                     route=choice.get('route'), pressure_status=choice['status'], production_allowed='no')
          yield dict(row, **{k: choice.get(k) for k in NAMES}, **dict(zip(METRICS, gas, strict=True)))
        ####
      ####
    ####
  ####
####


def render(data, scores, *, repeats=None, comparison_scores=None, entrances=None):
  """Use the same full and half meshes, color scales and tilted disks as the primary comparison."""
  from math import pi, sqrt

  additions = {**(repeats or {}), **(entrances or {})}
  if len(additions) != len(repeats or {})+len(entrances or {}):
    raise ValueError('Two follow-ups for the same sonic source')
  ####
  for study in [*data.values(), *additions.values()]:
    study['diameter_m'] = 2.*sqrt(study['source']['geometry']['throat']['area_m2']/pi)
  ####
  payload: dict[str, object] = dict(mixed=data, scores=scores, levels=LEVELS, columns=pairs.COLUMNS)
  files = {TABLE: csv_text(list(comparison(data)))}
  if additions:
    for name, item in additions.items():
      for speed, condition in item['conditions'].items():
        parent = data[name]['conditions'][speed]
        if 'starts' in parent:
          condition['starts'] = parent['starts']
        ####
      ####
    ####
  ####
  if repeats:
    payload.update(repeats=repeats, continuationScores=comparison_scores)
    files[CONTINUATION] = csv_text([r for r in comparison(repeats) if r['model'] == 'direct'])
  ####
  if entrances:
    payload.update(entrances=entrances)
    table = []
    for row in comparison(entrances):
      if row['model'] == 'direct':
        contact = entrances[row['source_id']].get('contact')
        transfer = entrances[row['source_id']].get('transfer')
        table.append(dict(row, contact_startup_used=contact['used'] if contact else None,
                          handoff_D=entrances[row['source_id']]['source']['march']['mixed_handoff_diameters'],
                          transfer_qualified=transfer['qualified'] if transfer else None,
                          transfer_used=transfer['used'] if transfer else None,
                          repeatability_checks=len(contact['checks']) if contact else None))
      ####
    ####
    files[ENTRANCE] = csv_text(table)
  ####
  files[PAGE] = pairs.render_winds(TEMPLATE, payload)
  return files
####


def build():
  from scripts import validate_sonic_transfer as extended

  data, scores = read_study()
  repeated, extra = longer_study(data)
  bind_starts(data)
  return render(data, scores, repeats=repeated, comparison_scores=extra, entrances=extended.combined())
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  opts = parser.parse_args()
  for path, content in build().items():
    if opts.check:
      if path.read_text(encoding='utf-8') != content:
        raise ValueError('Stale sonic inlet comparison at '+path.name)
      ####
    else:
      path.write_text(content, encoding='utf-8', newline='\n')
    ####
  ####
####


if __name__ == '__main__':
  main()
####
