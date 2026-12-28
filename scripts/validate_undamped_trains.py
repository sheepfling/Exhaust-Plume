"""Extend every zero-relaxation pressure train that reached the original cell limit."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from statistics import median

from exhaust_plume.contracts import canonical_digest
from scripts import validate_pressure_tail as tail
from scripts.coverage_full import _round
from scripts.coverage_matrix import csv_text
from scripts.digitize_nasa_tm_84521_series import _save

control = tail.control
parent = control.parent
PROTOCOL = control.BASE/'undamped_protocol.json'
RUNS = control.BASE/'undamped.csv'
CYCLES = control.BASE/'undamped_cycles.csv'
PAIRS = control.BASE/'undamped_pairs.csv'
SUMMARY = control.BASE/'undamped.json'
VIEW = tail.VIEW.with_name('undamped.html')
TEMPLATE = tail.TEMPLATE.with_name('coverage_undamped.html')


def specification():
  raw = PROTOCOL.read_bytes()
  p = json.loads(raw)
  settings = tail.specification()
  if (p['schema'] != 'undamped-trains-v1' or p['production_claim_allowed'] is not False
      or p['tail_sha256'] != settings[0]['digest']
      or p['earlier_sha256'] != sha256(parent.TABLE.read_bytes()).hexdigest()):
    raise ValueError('Changed the earlier pressure trials or tail settings')
  ####
  return dict(p, digest=sha256(raw).hexdigest()), settings
####


def _original():
  with parent.TABLE.open(encoding='utf-8') as f:
    return {r['input_sha256']: r for r in csv.DictReader(f) if float(r['relaxation']) == 0.}
  ####
####


def jobs(spec):
  _, (settings, (limits, survey)) = spec
  earlier = _original()
  if len(earlier) != 50:
    raise ValueError('Incomplete set of zero-rate trials')
  ####
  for _, source, label, cfg, plan, _ in parent.jobs(survey):
    if cfg.march.radial_relaxation:
      continue
    ####
    r = earlier.pop(canonical_digest(cfg))
    if r['stop'] != 'max-cell-limit':
      continue
    ####
    if (int(r['completed_cycles']) != cfg.march.max_cells or cfg.march.max_cells != limits['original_cells']
        or cfg.march.max_steps != limits['original_steps']):
      raise ValueError('Incorrect pressure limit')
    ####
    raw = cfg.model_dump()
    raw['march'].update(max_cells=settings['max_cells'], max_steps=settings['max_steps'])
    longer = type(cfg).model_validate(raw)
    if longer.model_dump() != raw:
      raise ValueError('Changed more than the two safety limits')
    ####
    yield source, label, plan, cfg, longer
  ####
  if earlier:
    raise ValueError('Unrecognized original trial')
  ####
####


def compute(job):
  before, _ = control._trial(job, job[3])
  return before, tail.stream(job[4])
####


def _checked(job, result, reference):
  source, label, plan, original, longer = job
  before, run = result
  control._verify_run(before, original)
  if (reference['stop'] != 'max-cell-limit' or any(reference[k] != (str(v) if v is not None else '')
                                                  for k, v in before['row'].items())):
    raise ValueError('Changed original undamped trial')
  ####
  return tail._checked((source, label, plan, longer), run, before)
####


def _pairs(rows):
  pairs = {}
  for entry in rows:
    launch, n = entry['source_id'], entry['rings']
    group = pairs.setdefault(launch, dict(source_id=launch, design_mach=entry['design_mach'], beta=entry['beta']))
    if n not in (32, 64) or 'stop_'+str(n) in group:
      raise ValueError('Unknown or repeated grid')
    ####
    group['stop_'+str(n)] = entry['stop']
    group['cycles_'+str(n)] = entry['completed_cycles'] if entry['decay_D'] else None
    group['decay_D_'+str(n)] = entry['decay_D']
  ####
  for group in pairs.values():
    if 'stop_32' not in group or 'stop_64' not in group:
      raise ValueError('Missing an undamped grid')
    ####
    both = bool(group['decay_D_32'] and group['decay_D_64'])
    group.update(paired=both, decay_ratio=group['decay_D_64']/group['decay_D_32'] if both else None,
                 cycle_ratio=group['cycles_64']/group['cycles_32'] if both else None, production_allowed='no')
  ####
  return list(pairs.values())
####


def render(summary, runs, pairs, history, files):
  """Bind the tables, two-grid comparison and archived cycle data in a single offline file."""
  traces = {}
  for c in history:
    source = traces.setdefault(c['source_id'], {})
    source.setdefault(str(c['rings']), []).append([c[k] for k in (
      'path_D', 'peak', 'minimum_p_over_pa', 'maximum_p_over_pa', 'weak_count', 'reference_end_D',
      'mass_change', 'thrust_change', 'energy_change',
    )])
  ####
  chart = dict(summary=summary, runs=runs, pairs=pairs, traces=traces, csv={p.name: files[p] for p in (RUNS, CYCLES, PAIRS)})
  payload = json.dumps(_round(chart), separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
  page = TEMPLATE.read_text(encoding='utf-8')
  for marker, value in (('/* PRESSURE_CONTROLS */', parent.STYLES.read_text(encoding='utf-8')), ('/* UNDAMPED */', payload)):
    if page.count(marker) != 1:
      raise ValueError('Missing undamped viewer slot '+marker)
    ####
    page = page.replace(marker, value)
  ####
  return page
####


def assemble(spec, cases, results):
  if len(cases) != 28 or cases != list(jobs(spec)):
    raise ValueError('Missing or altered zero-rate cases')
  ####
  earlier = _original()
  history, updates = [], {}
  for job, result in zip(cases, results, strict=True):
    old = canonical_digest(job[3])
    row = _checked(job, result, earlier[old])
    updates[old] = row
    cycles = result[1]['cycles']
    for cell, ratios in zip(cycles, tail._cycle_changes(cycles), strict=True):
      history.append(dict(source_id=row['source_id'], rings=row['rings'], original=cell['index'] <= row['earlier_cycles'],
                          **cell, **ratios, production_allowed='no'))
    ####
  ####
  published = json.loads(tail.SUMMARY.read_bytes())
  index = {r['input_sha256']: r for r in updates.values()}
  if (len(index) != 28 or len(published['runs']) != 2 or published['protocol_sha256'] != spec[0]['tail_sha256']
      or any(_round(index.get(r['input_sha256'])) != dict(r, earlier_cycles=64) for r in published['runs'])):
    raise ValueError('Changed the earlier two-grid control')
  ####
  rows = []
  for key, prior in earlier.items():
    done = key in updates
    extra = updates.get(key, {})
    rows.append(dict(source_id=prior['source_id'], design_mach=float(prior['design_mach']), beta=float(prior['beta']),
                     rings=int(prior['rings']), parent_status=prior['parent_status'], original_sha256=key,
                     earlier_stop=prior['stop'], earlier_cycles=prior['completed_cycles'], extended=done,
                     input_sha256=extra.get('input_sha256'), stop=extra.get('stop', prior['stop']),
                     completed_cycles=extra.get('completed_cycles', prior['completed_cycles']),
                     caution=extra.get('caution', prior['caution']), decay_D=extra.get('decay_D'),
                     last_peak=extra.get('last_peak'), stations=extra.get('stations'),
                     maximum_flux_error=extra.get('maximum_flux_error'), local_stagnation_excess=extra.get('local_stagnation_excess'),
                     max_mass_change=extra.get('max_mass_change'), max_thrust_change=extra.get('max_thrust_change'),
                     max_energy_change=extra.get('max_energy_change'), production_allowed='no'))
  ####
  paired = _pairs(rows)
  complete = [r for r in paired if r['paired']]
  files = {dest: csv_text(_round(data)) for dest, data in ((RUNS, rows), (CYCLES, history), (PAIRS, paired))}
  summary = dict(protocol_sha256=spec[0]['digest'], production_claim_allowed=False,
                 sha256={f.name: sha256(t.encode()).hexdigest() for f, t in files.items()},
                 trials=len(rows), extensions=len(updates), cycles=len(history), paired=len(complete),
                 endpoints=sum(r['decay_D'] is not None for r in rows),
                 median_distance_ratio=median(r['decay_ratio'] for r in complete) if complete else None,
                 median_cycle_ratio=median(r['cycle_ratio'] for r in complete) if complete else None,
                 extended_runs=list(updates.values()))
  files[SUMMARY] = json.dumps(_round(summary), indent=2, allow_nan=False)+'\n'
  files[VIEW] = render(summary, rows, paired, history, files)
  return files
####


def build():
  spec = specification()
  cases = list(jobs(spec))
  return assemble(spec, cases, (compute(j) for j in cases))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, data in build().items():
    _save(path, data, args.check)
    print('Checked', path.name)
  ####
####


if __name__ == '__main__':
  main()
####
