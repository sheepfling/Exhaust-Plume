"""Use a bulk estimate if a candidate train fails the finer pressure trials.

The seven-trial survey remains reproducible. Replace only the disputed
fields in the user-facing estimates. Recalculate the three mixing grids,
volumes, gas, recovery, intake sensitivity and geometry for each one.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from statistics import median

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import EXTENDED_PRESSURE_TRIALS, AlignedMixing, FullPlumeCase, RadialMixing
from exhaust_plume.products._visual_full import inventory_rows
from scripts import coverage_adjustment as adjustment
from scripts import coverage_extent as extent
from scripts import coverage_fine_pressure as fine
from scripts import coverage_gas as gas
from scripts import coverage_shear as shear
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_resolution import LEVELS, METRICS
from scripts.coverage_shapes import guide, jobs
from scripts.coverage_sizes import size_rows

FIELDS = COVERAGE/'refined_fields_v1.json'
REGIONS = COVERAGE/'refined_regions_v1.csv'
LIMITS = COVERAGE/'refined_mixing_v1.csv'
INTAKE = COVERAGE/'refined_shear_v1.csv'
ESTIMATES = COVERAGE/'plume_estimates_v1.csv'


def configuration(row):
  config = FullPlumeCase.model_validate_json(json.dumps(row['input']), strict=True)
  if (row['route'] != 'train' or canonical_digest(config) != row['input_digest_sha256']
      or not config.unresolved_envelope or not isinstance(config.profile, AlignedMixing)
      or config.profile.nodes != 128 or config.tail_stations != 1281):
    raise ValueError('Incompatible fine pressure control at '+row['case_id'])
  ####
  return config.with_pressure_checks(extended=True)
####


def _physics(cfg):
  """A repeated control may use different case and geometry identifiers."""
  raw = cfg.model_dump(mode='json')
  settings = {key: value for key, value in raw.items() if key not in ('case_id', 'geometry', 'contour')}
  return canonical_digest([gas._key(raw), settings])
####


def _bulk_row(row, cfg, values):
  name = row['case_id']
  digest = canonical_digest(cfg)
  if values['digest'] != digest or values['case_id'] != name:
    raise ValueError('Stale fine pressure estimate at '+name)
  ####
  return dict(row, input=cfg.model_dump(mode='json'), input_digest_sha256=digest, source_digest_sha256=digest,
              route='bulk', train_status='grid-disagreement', complete_cells=None, shock_end_m=None,
              decay_minimum_cells=None, decay_maximum_cells=None, decay_earliest_m=None, decay_latest_m=None,
              maximum_core_knudsen=values['core_knudsen'], uniform_atmosphere_caution=values['large'],
              low_temperature_caution=values['cold'], regions=gas.region_vectors(values['parts'], values['measures'], row))
####


def evaluate(row):
  """Use the ordinary bulk branch following a separately verified pressure disagreement."""
  config = configuration(row)
  assert isinstance(config.profile, AlignedMixing)
  fixed = RadialMixing.model_validate(config.profile.model_dump(exclude={'concentration_edges'}))
  base = config.model_copy(update={'profile': fixed})
  core = extent._launch(config, dict(route='bulk', train_status='grid-disagreement'))
  cfg, result, checks, extra = gas._point(base, core)
  errors = extra.get('state_errors')
  if (cfg != config or result['route'] != 'bulk' or result['stop'] != 'mixed-to-thresholds'
      or not all(checks) or result['wave_count'] is not None or result['shock_end_m'] is not None
      or result['peak_flux_error'] > 1.e-7 or not errors or max(errors.values()) > 1.e-7 or extra['cycles']):
    raise ValueError('Invalid bulk estimate following fine pressure check at '+row['case_id'])
  ####
  values = dict(case_id=row['case_id'], digest=canonical_digest(cfg),
                flux_bound=_round(result['peak_flux_error']), large=result['uniform_atmosphere_caution'],
                cold=result['ranges']['temperature_K'][0] < 100., parts=_round(list(inventory_rows(result))), **extra)
  chosen = _bulk_row(row, cfg, values)
  return values, extent.evaluate([chosen])[0], shear.evaluate([chosen])[0]
####


def _train_row(row, config, checks):
  counts = [g[3] for g in checks]
  arcs = [g[4] for g in checks]
  digest = canonical_digest(config)
  if not fine.accepted(checks):
    raise ValueError('A failed pressure trial cannot supply a train')
  ####
  return dict(row, input=config.model_dump(mode='json'), input_digest_sha256=digest,
              source_digest_sha256=digest,
              decay_minimum_cells=min(row['decay_minimum_cells'], *counts),
              decay_maximum_cells=max(row['decay_maximum_cells'], *counts),
              decay_earliest_m=min(row['decay_earliest_m'], *arcs), decay_latest_m=max(row['decay_latest_m'], *arcs))
####


def _pack(row, values, table, comparisons):
  """Retain the same region measurements and outlines as in the shape inspector."""
  name = row['case_id']
  parts = values['parts']
  for part in parts:
    if (part['case_id'] != row['input']['case_id'] or part['source_digest_sha256'] != row['input_digest_sha256']
        or part['route'] != 'bulk' or part['stop'] != 'mixed-to-thresholds' or part['cell'] is not None):
      raise ValueError('Mismatched bulk region at '+name)
    ####
  ####
  if (values['cycles'] or len(values['measures']) != 4 or any(not m for m in values['measures'][1:])
      or max(values['flux_bound'], *values['state_errors'].values()) > 1.e-7):
    raise ValueError('Invalid bulk transfer or mixing checks at '+name)
  ####
  rows = []
  readings, cells, portions = gas.region_tables(dict(values, row=row), row['regions'], rows, [])
  if (cells or any(k not in readings for k in ('all', 'core', '0.5', '0.1', '0.05', '0.01'))
      or set(portions) != {'layer', *(str(level) for level in LEVELS)}):
    raise ValueError('Incomplete replacement geometry at '+name)
  ####
  if comparisons is not None:
    old = comparisons['cases'][name]
    stated = [[r[METRICS.index(k)] for k in adjustment.MEASURES] for r in row['regions']]
    if old[0] != 'paired' or old[2] != stated:
      raise ValueError('Bulk estimate differs from independent pressure sensitivity at '+name)
    ####
  ####
  for part in rows:
    table.append(dict(guide_case_id=name, **part))
  ####
  return dict(readings=readings, cells=[], portions=portions, balance=None, sections=values['sections'],
              rimError=values['plot_error_width'], recovery=values['recovery'])
####


def disputed(rows, checks):
  return [r for r in rows if r['route'] == 'train' and not fine.accepted(checks[r['case_id']])]
####


def _delta(old, new):
  keys = ('input_digest_sha256', 'source_digest_sha256', 'route', 'train_status', 'complete_cells', 'shock_end_m',
          'decay_minimum_cells', 'decay_maximum_cells', 'decay_earliest_m', 'decay_latest_m', 'maximum_core_knudsen',
          'uniform_atmosphere_caution', 'low_temperature_caution')
  return {k: new[k] for k in keys if new[k] != old[k]}
####


def assemble(rows, checks, batches, comparisons):
  """Prepare only the changed fields. Keep the raw seven-trial study intact for audit."""
  replacements = disputed(rows, checks)
  computed = {r['case_id']: data for r, data in zip(replacements, batches, strict=True)}
  tables, updates, new_cases = gas._Table(), {}, []
  for row in rows:
    if row['route'] != 'train':
      continue
    ####
    name = row['case_id']
    cfg = configuration(row)
    evidence = checks[name]
    if name in computed:
      fields = computed[name][0]
      updated = _bulk_row(row, cfg, fields)
      shape = _pack(updated, fields, tables, comparisons)
      new_cases.append(updated)
    else:
      updated = _train_row(row, cfg, evidence)
      shape = None
    ####
    updates[name] = dict(original=row['input_digest_sha256'], gas=row['gas_case_id'], physics=_physics(cfg),
                         checks=evidence,
                         changes=_delta(row, updated), shape=shape)
  ####
  if set(updates) != checks.keys():
    raise ValueError('Pressure coverage does not match the size guide')
  ####
  groups = list(jobs(new_cases))
  mixing, uptake = ([[computed[r['case_id']][i] for r in group] for group in groups] for i in (1, 2))
  limits, intake = extent.assemble(groups, mixing), shear.assemble(groups, uptake)
  extent.bind(new_cases, limits)
  shear.bind(new_cases, intake)
  return {FIELDS: gas._encode(updates)+'\n', REGIONS: tables.buffer.getvalue(), LIMITS: limits, INTAKE: intake}
####


def build(rows, checks, comparisons):
  workers = max(1, min(4, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  replaced = disputed(rows, checks)
  if workers == 1:
    return assemble(rows, checks, map(evaluate, replaced), comparisons)
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(rows, checks, pool.map(evaluate, replaced), comparisons)
  ####
####


def _regions(shape):
  return [shape['readings'][str(x) if x else 'all'][0] for x in LEVELS]
####


def apply(rows, checks, fields):
  """Bind the upgraded pressure evidence and rebuild exact rerunnable inputs."""
  revised, changes = [], {}
  for row in rows:
    name = row['case_id']
    if row['route'] != 'train':
      revised.append(row)
      continue
    ####
    field = fields[name]
    cfg = configuration(row)
    digest = canonical_digest(cfg)
    evidence = field['checks']
    raw = cfg.model_dump(mode='json')
    update = field['changes']
    if (field['original'] != row['input_digest_sha256'] or field['gas'] != row['gas_case_id']
        or field['physics'] != _physics(cfg) or evidence != checks[name] or digest != update['input_digest_sha256']
        or raw['verification_rings'] != [*row['input']['verification_rings'], *additional_trials()]):
      raise ValueError('Pressure evidence detached from its input at '+name)
    ####
    if fine.accepted(evidence):
      updated = _train_row(row, cfg, evidence)
      if field['shape'] is not None or _delta(row, updated) != update:
        raise ValueError('Inconsistent ten-trial train at '+name)
      ####
    else:
      updated = dict(row, **update, input=raw, regions=_regions(field['shape']))
      if (updated['route'] != 'bulk' or updated['train_status'] != 'grid-disagreement'
          or updated['source_digest_sha256'] != digest or any(updated[k] is not None for k in
              ('complete_cells', 'shock_end_m', 'decay_minimum_cells', 'decay_maximum_cells',
               'decay_earliest_m', 'decay_latest_m'))):
        raise ValueError('Unsupported pressure claim after refinement at '+name)
      ####
    ####
    changes[name] = dict(update, fine_trials=evidence)
    if updated['route'] == 'bulk':
      changes[name]['regions'] = updated['regions']
    ####
    revised.append(updated)
  ####
  if changes.keys() != fields.keys() or checks.keys() != fields.keys():
    raise ValueError('Unexpected or missing fine pressure trials')
  ####
  return revised, changes
####


def additional_trials():
  return [trial.model_dump(mode='json') for trial in EXTENDED_PRESSURE_TRIALS]
####


def update_comparisons(original, revised, comparisons, limits, uptake, files):
  """Keep the sizing choices on the selected physical model including the paired train."""
  updates = []
  for old, new in zip(original, revised, strict=True):
    if old['route'] != 'train' or new['route'] != 'bulk':
      continue
    ####
    name = old['case_id']
    updates.append(new)
    status, stop, paired = comparisons['cases'][name]
    if (status != 'paired' or stop != fine.DECAY
        or paired != [[v[METRICS.index(k)] for k in adjustment.MEASURES] for v in new['regions']]):
      raise ValueError('Missing bulk comparison for '+name)
    ####
    alternative = [[v[METRICS.index(k)] for k in adjustment.MEASURES] for v in old['regions']]
    comparisons['cases'][name] = [status, stop, alternative]
  ####
  limits['cases'].update(extent.bind(updates, files[LIMITS])['cases'])
  uptake['cases'].update(shear.bind(updates, files[INTAKE])['cases'])
####


def replacement_summary(original, preferred):
  """Report the impact of using the replacement field at disputed settings only."""
  pairs = []
  for old, new in zip(original, preferred, strict=True):
    if old['case_id'] != new['case_id']:
      raise ValueError('Mismatched plume comparison at '+old['case_id'])
    ####
    if old['route'] == 'train' and new['route'] == 'bulk':
      pairs.append((old, new))
    ####
  ####
  if not pairs:
    return []
  ####
  lines = [
    '#### What changes when a candidate train loses support?',
    '',
    f'For these {len(pairs):,} settings the [preferred estimate](coverage/plume_estimates_v1.csv) replaces',
    'the [seven-trial train](coverage/plume_sizes_v1.csv) with a bulk adjustment. Each entry gives the',
    'median and maximum absolute percentage change from that train. Each pair uses the same wind,',
    'discharge and mixing grid. Temperature is the volume mean. Peaks are over the indicated gas.',
    '',
    '| Local exhaust | Path | Width | Volume | Exhaust mass | Temperature | Peak pressure | Peak Mach |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  for i, level in enumerate(LEVELS):
    values = []
    for key in ('end_m', 'maximum_diameter_m', 'volume_m3', 'exhaust_mass_kg',
                'volume_mean_temperature_K', 'max_pressure_Pa', 'max_mach'):
      k = METRICS.index(key)
      diffs = [abs(b['regions'][i][k]/a['regions'][i][k]-1.) for a, b in pairs]
      values.append(' / '.join('<0.01%' if 0. < v < .0001 else f'{v:.2%}' for v in (median(diffs), max(diffs))))
    ####
    region = f'≥ {level:.0%}' if level else 'Whole plume'
    lines.append('| '+region+' | '+' | '.join(values)+' |')
  ####
  return [*lines, '', 'Open **What changes without the cells?** in the [size guide](coverage/sizes.html)',
          'to compare the two predictions at one setting.', '']
####


def estimates(rows, checks):
  """Keep the actual pressure evidence beside every physical region."""
  table = []
  for entry in size_rows(rows):
    trials = checks.get(entry['case_id'])
    state = ''
    if trials:
      state = 'ten-trial-decay' if fine.accepted(trials) else 'lost-on-refinement'
    ####
    table.append(dict(entry, fine_pressure=state, **{f'stop_{g[0]}': g[2] for g in trials or []}))
  ####
  for record in table:
    for n in fine.FINE:
      record.setdefault(f'stop_{n}', None)
    ####
  ####
  return csv_text(table)
####


def projection(rows, checks, files, comparisons):
  """Resolve the public fields while leaving all seven-trial controls available."""
  fields = json.loads(files[FIELDS])
  selected, changes = apply(rows, checks, fields)
  control = dict(cases=comparisons['cases'].copy())
  limits, intake = dict(cases={}), dict(cases={})
  update_comparisons(rows, selected, control, limits, intake, files)
  alternative = {name: control['cases'][name] for name in limits['cases']}
  return selected, dict(changes=changes, additional=additional_trials(), adjustment=alternative,
                        limits=limits['cases'], shear=intake['cases'])
####


def published(rows):
  """Reconstruct only the size guide rows from the archived pressure evidence."""
  checks = fine.bind(rows, fine.OUTPUT.read_text(encoding='utf-8'))
  return apply(rows, checks, json.loads(FIELDS.read_bytes()))[0]
####


def inspector_review(meta, records, fields):
  """Use each viewer's own input identifier and preserve separate repeated controls."""
  study = bool(meta.get('supplementary'))
  targets = {name for name, item in fields.items() if bool(item['gas']) != study}
  updates = {}
  for encoded in records:
    record = json.loads(encoded)
    data = dict(zip(meta['layout'], record['values'], strict=True))
    if data['route'] != 'train':
      continue
    ####
    name = record.get('existing') or data['case_id']
    if name not in targets or (not study and data['case_id'] != fields[name]['gas']):
      raise ValueError('Unknown or repeated pressure control at '+name)
    ####
    targets.remove(name)
    field = fields[name]
    cfg = FullPlumeCase.model_validate_json(json.dumps(gas._restore(meta['bases'][record['anchor']], data)), strict=True)
    if canonical_digest(cfg) != data['input_digest_sha256'] or len(record['trials']) != 7:
      raise ValueError('Changed viewer input at '+name)
    ####
    new = cfg.with_pressure_checks(extended=True)
    digest = canonical_digest(new)
    if (new.model_dump(mode='json')['verification_rings'] !=
        [*cfg.model_dump(mode='json')['verification_rings'], *additional_trials()]):
      raise ValueError('Unexpected additional grids for '+name)
    ####
    if (_physics(new) != field['physics']
        or ((study or not record.get('existing')) and digest != field['changes']['input_digest_sha256'])):
      raise ValueError('Mismatched fine pressure input at '+name)
    ####
    changes = dict(field['changes'], source_digest_sha256=digest, input_digest_sha256=digest)
    updates[data['case_id']] = [changes, field['checks'], field['shape']]
  ####
  if targets:
    raise ValueError('Missing pressure controls in the viewer')
  ####
  return dict(changes=updates, additional=additional_trials())
####


def reviewed_viewer(text, fields):
  """Apply updated trials to an existing gas or geometry study without rerunning the controls."""
  header, body = text.split('id="gas-data">', 1)[1].split('</script>', 1)[0].split(',"records":[\n', 1)
  meta = json.loads(header+'}')['meta']
  meta.pop('review', None)
  records = [line.removesuffix(',') for line in body.removesuffix('\n]}').splitlines()]
  review = inspector_review(meta, records, fields)
  return gas.viewer(meta, records, review=review)
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  rows = guide()
  table = fine.bind(rows, fine.OUTPUT.read_text(encoding='utf-8'))
  comparisons = adjustment.bind(rows, adjustment.OUTPUT.read_text(encoding='utf-8'))
  results = build(rows, table, comparisons)
  revised, _ = apply(rows, table, json.loads(results[FIELDS]))
  results[ESTIMATES] = estimates(revised, table)
  for path, body in results.items():
    if args.check:
      if path.read_text(encoding='utf-8') != body:
        raise ValueError('Stale refined study in '+path.name)
      ####
    else:
      path.write_text(body, encoding='utf-8')
    ####
  ####
  print(f'{len(table)} pressure candidates, {len(disputed(rows, table))} bulk replacements')
####


if __name__ == '__main__':
  main()
####
