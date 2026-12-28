"""Test longer two-dimensional entrances for the two withheld reference cones."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from math import isclose
import os

from scripts import coverage_mixed as mixed, mixed_trials as trials
from scripts.coverage_matrix import csv_text

ROOT = trials.DIR.parent/'mixed_cones_v1'
PROTOCOL = ROOT/'protocol.json'
REPORT = ROOT/'comparison.json'
PRESSURE = ROOT/'trials.csv'
REGIONS = ROOT/'regions.csv'
TRANSFERS = ROOT/'handoffs.csv'


def plan():
  payload = PROTOCOL.read_bytes()
  spec = json.loads(payload)
  original = trials.protocol()
  if (spec['base_sha256'] != original['digest'] or spec['handoff_D'] != 1.5 or spec['check_handoff_D'] != 2
      or spec['production_claim_allowed'] is not False or spec['trial_count'] != 15
      or spec['schema'] != 'mixed-cones-v1' or set(spec['targets']) != {'T2-cone9-G2-P2', 'alt-cone-10km'}):
    raise ValueError('Invalid extended cone protocol')
  ####
  # cases() divides axial_refinement by the original scale. Changing the
  # inlet length here keeps the physical cell spacing and the buffer fixed.
  settings = original['atlas']
  changes = [['double-'+str(n), n, dict(mixed_handoff_diameters=spec['check_handoff_D'])] for n in settings['rings']]
  changes += [change for change in settings['changes'] if change[0] != 'late']
  atlas = dict(settings, handoff_D=spec['handoff_D'], changes=changes)
  return dict(original, digest=sha256(payload).hexdigest(), targets=spec['targets'], atlas=atlas)
####


def launches():
  study = plan()
  targets = study['targets']
  jobs = [j for j in mixed.launches(study) if j[2].case_id in targets]
  if len(jobs) != 2 or {j[2].case_id for j in jobs} != set(targets):
    raise ValueError('Missing reference cone')
  ####
  for _, _, source, scale, _ in jobs:
    target = targets[source.case_id]
    if not isclose(source.geometry.area_ratio, target['area_ratio'], rel_tol=1.e-12) or scale != target['standard_handoff_D']:
      raise ValueError('Changed cone geometry')
    ####
  ####
  return jobs
####


def verify(entry, earlier, job):
  _, _, source, scale, spec = job
  key = source.case_id
  expected = spec['targets'][key]['axial_sonic_rings']
  rejected = [r for r in earlier['trials'] if r['stop'] != trials.DECAY]
  if (earlier['status'] != 'incomplete-pressure' or earlier['fields']
      or [r['rings'] for r in rejected] != expected
      or any(r['stop'] != 'axial-sonic-limit' or r['completed_cycles'] for r in rejected)):
    raise ValueError('Initial cone failure changed at '+key)
  ####
  mixed.check_launch(entry, source, scale, spec, {str(int(w)): key+'-'+suffix for w, suffix in mixed.gas.WINDS})
  if entry['status'] == 'conditional' and len(entry['fields']) != 2:
    raise ValueError('Need both wind solutions at '+key)
  ####
  # The two simulations use different case names and identical physics.
  old, = (t for t in earlier['trials'] if t['trial'] == 'late')
  repeat, = (t for t in entry['trials'] if t['trial'] == 'radial-16')
  if any(old[k] != repeat[k] for k in old if k not in {'input_sha256', 'trial'}):
    raise ValueError('Delayed control did not repeat at '+key)
  ####
####


def assemble(jobs, batches):
  reference = mixed.read_study()
  rows, regions, transfers = [], [], []
  entries = {}
  spec = plan()
  for job, batch in zip(jobs, batches, strict=True):
    key = job[2].case_id
    if key in entries or key not in spec['targets'] or job[4] != spec:
      raise ValueError('Invalid or repeated launch')
    ####
    record = mixed.pack(job, batch, rows, regions, transfers)
    # Verify the string keys used by the persisted study, including the
    # second wind. The in-memory solver indexes its fields by integer.
    entries[key] = dict(record, fields={str(k): v for k, v in record['fields'].items()})
    verify(entries[key], reference['launches'][key], job)
  ####
  if set(entries) != set(spec['targets']) or len(rows) != 30:
    raise ValueError('Missing cone trials')
  ####
  # If neither grid family is admissible, retain the schema and no data.
  def table(data, schema):
    return csv_text(data) if data else schema.read_text(encoding='utf-8').splitlines()[0]+'\n'
  ####

  outputs = {PRESSURE: csv_text(rows), REGIONS: table(regions, mixed.REGIONS),
             TRANSFERS: table(transfers, mixed.TRANSFERS)}
  report = dict(protocol_sha256=spec['digest'], production_claim_allowed=False,
                sha256={path.name: sha256(value.encode()).hexdigest() for path, value in outputs.items()},
                launches=entries)
  outputs[REPORT] = json.dumps(report, separators=(',', ':'), allow_nan=False)+'\n'
  return outputs
####


def read_study():
  """Accept only the original paired failures and their complete delayed controls."""
  results, spec = json.loads(REPORT.read_bytes()), plan()
  digests = {path.name: sha256(path.read_bytes()).hexdigest() for path in (PRESSURE, REGIONS, TRANSFERS)}
  if (results['protocol_sha256'] != spec['digest'] or results['production_claim_allowed'] is not False
      or results['sha256'] != digests or set(results['launches']) != set(spec['targets'])):
    raise ValueError('Changed delayed cone comparison')
  ####
  rows = [r for entry in results['launches'].values() for r in entry['trials']]
  if len(rows) != 30 or csv_text(rows).encode() != PRESSURE.read_bytes():
    raise ValueError('Cone trials differ from their pressure table')
  ####
  reference = mixed.read_study()['launches']
  for job in launches():
    key = job[2].case_id
    verify(results['launches'][key], reference[key], job)
  ####
  return results
####


def summary():
  """Report the sensitivity separately from the original coverage decisions."""
  entries = read_study()['launches']
  lines = [
    '#### Does solving more of the first cycle restore the two cone calculations?',
    '',
    'The [longer entrance check](validation/supplements/mixed_cones_v1/README.md) repeats both cone failures',
    'at two later transfers from the two-dimensional inlet to the downstream solver. The two settings',
    'are diagnostics chosen after the original sweep. They add no coverage credit.',
    '',
    '| Cone | Trials to decay | Cells across trials | Still path to decay | 50 m/s path to decay |',
    '| --- | ---: | ---: | ---: | ---: |',
  ]
  for tag, title, setting in (('T2-cone9-G2-P2', '9∶1 at 10 kPa', 'cone-9-15/pa-10000'),
                              ('alt-cone-10km', '4∶1 at 10 km', 'cone-4-15/alt-10')):
    entry = entries[tag]
    counts = [t['completed_cycles'] for t in entry['trials'] if t['stop'] == trials.DECAY]
    bounds = f'{min(counts)}–{max(counts)}' if counts else '—'
    fields = entry['fields']
    path = [f'{fields[s]["shock_end_m"]:.2f} m' if s in fields else '—' for s in ('0', '50')]
    if fields:
      title = f'[{title}](coverage/local.html#{setting}/pressure/still/extended)'
    ####
    lines.append(f'| {title} | {len(counts)} / 15 | {bounds} | {path[0]} | {path[1]} |')
  ####
  return lines+['', 'Paths use the 32-ring solution at the first of the two transfers. The exhaust extends farther.', '']
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  jobs = launches()
  with ProcessPoolExecutor(max_workers=min(len(jobs), int(os.environ.get('PLUME_STUDY_WORKERS', '1')))) as pool:
    files = assemble(jobs, pool.map(mixed.evaluate, jobs))
  ####
  for path, value in files.items():
    if args.check:
      if not path.is_file() or path.read_bytes() != value.encode():
        raise SystemExit('Stale cone comparison at '+path.name)
      ####
    else:
      path.write_bytes(value.encode())
    ####
  ####
  print('Checked both cone launches and all 30 pressure trials.')
####


if __name__ == '__main__':
  main()
####
