"""Move the mixed inlet beyond first-cycle axial sonic stops at two fixed distances."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from math import ceil
import os

from scripts import validate_mixed_extremes as outer
from scripts.coverage_matrix import csv_text

BASE = outer.ROOT.with_name('mixed_guard_v1')
PROTOCOL = BASE/'protocol.json'
REPORT = BASE/'comparison.json'
OFFSET = BASE/'placements.csv'


def specification():
  raw = PROTOCOL.read_bytes()
  study = json.loads(raw)
  parent = outer.plan()
  order = [f'{name}-{n}' for n in parent['atlas']['rings'] for name in ('radial', 'farther')]
  order[4:4] = ['long-buffer', 'axial', 'march-step']
  if (study['schema'] != 'mixed-guard-v1' or study['production_claim_allowed'] is not False
      or study['parent_sha256'] != parent['digest'] or study['screen'] != 2 or study['order'] != order
      or study['minimum_K'] != 100 or study['half_steps'] != [1, 2]):
    raise ValueError('Changed first-cycle extension protocol')
  ####
  return dict(study, digest=sha256(raw).hexdigest())
####


def select(spec, job, record):
  """Select by numerical failure and temperature before looking at a longer trial."""
  suite, altitude, source, scale, plan = job
  outer._decision(record, job)
  outer.check_first_limits(job, record)
  stops = record['first_limits']
  issues = [r for r in record['trials'] if r['stop'] != outer.trials.DECAY]
  if (not stops or len(issues) != len(stops)
      or min(row['minimum_K'] for row in stops) < spec['minimum_K']):
    return None
  ####
  if record['fields'] or record['status'] == 'conditional' or plan['digest'] != spec['parent_sha256']:
    raise ValueError('Unexpected parent at '+source.case_id)
  ####
  boundary = max(r['last_station_D'] for r in stops)
  offsets = [(ceil(2.*boundary/scale)+k)/2. for k in spec['half_steps']]
  original = plan['atlas']
  checks = [['farther-'+str(n), n, dict(mixed_handoff_diameters=offsets[1])] for n in original['rings']]
  checks.extend(v for v in original['changes'] if v[0] != 'late')
  # cases() applies the original nominal length to both positions,
  # keeping the axial spacing and the width of the outlet buffer fixed.
  atlas = dict(original, handoff_D=offsets[0], changes=checks)
  positions = dict(source_id=source.case_id, scale_D=scale, last_station_D=boundary,
                   minimum_K=min(r['minimum_K'] for r in stops), stops=len(stops),
                   transfer_D=offsets[0]*scale, farther_D=offsets[1]*scale, production_allowed='no')
  return suite, altitude, source, scale, dict(plan, digest=spec['digest'], atlas=atlas,
                                              extension=spec, placement=positions)
####


def launches():
  spec, parents = specification(), outer.read_study()
  jobs = outer.launches()
  if list(parents) != [job[2].case_id for job in jobs]:
    raise ValueError('Incomplete parent screen')
  ####
  return [v for j in jobs if (v := select(spec, j, parents[j[2].case_id])) is not None]
####


def _tables(entries, regions, transfers):
  files = outer._tables(entries, regions, transfers)
  return {**{BASE/k.name: v for k, v in files.items()}, OFFSET: csv_text([x['placement'] for x in entries.values()])}
####


def assemble(jobs, runs):
  if jobs != launches():
    raise ValueError('Incomplete selection for longer mixed inlets')
  ####
  entries, regions, transfers = {}, [], []
  for job, run in zip(jobs, runs, strict=True):
    key = job[2].case_id
    record = outer.pack(job, run, [], regions, transfers)
    entries[key] = dict(record, placement=job[-1]['placement'])
  ####

  def table(rows, template):
    if rows:
      return csv_text(rows)
    ####
    return template.read_text(encoding='utf-8').splitlines()[0]+'\n'
  ####

  files = _tables(entries, table(regions, outer.mixed.REGIONS), table(transfers, outer.mixed.TRANSFERS))
  report = dict(protocol_sha256=specification()['digest'], parent_sha256=sha256(outer.REPORT.read_bytes()).hexdigest(),
                production_claim_allowed=False, sha256={k.name: sha256(v.encode()).hexdigest() for k, v in files.items()},
                launches=entries)
  files[REPORT] = json.dumps(report, separators=(',', ':'), allow_nan=False)+'\n'
  return files
####


def read_study():
  saved, jobs = json.loads(REPORT.read_bytes()), launches()
  entries = saved['launches']
  if (saved['protocol_sha256'] != specification()['digest'] or saved['production_claim_allowed'] is not False
      or saved['parent_sha256'] != sha256(outer.REPORT.read_bytes()).hexdigest()
      or list(entries) != [job[2].case_id for job in jobs]):
    raise ValueError('Changed first-cycle selection')
  ####
  for job in jobs:
    entry = entries[job[2].case_id]
    if entry['placement'] != job[-1]['placement']:
      raise ValueError('Changed transfer placement')
    ####
    outer._decision(entry, job)
  ####
  regions = (BASE/outer.REGIONS.name).read_text(encoding='utf-8')
  transfers = (BASE/outer.TRANSFERS.name).read_text(encoding='utf-8')
  files = _tables(entries, regions, transfers)
  if (saved['sha256'] != {path.name: sha256(data.encode()).hexdigest() for path, data in files.items()}
      or any(data.encode() != path.read_bytes() for path, data in files.items())):
    raise ValueError('Changed first-cycle evidence')
  ####
  return entries
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  jobs = launches()
  workers = min(6, max(1, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    files = assemble(jobs, map(outer.evaluate, jobs))
  else:
    with ProcessPoolExecutor(max_workers=workers) as pool:
      files = assemble(jobs, pool.map(outer.evaluate, jobs))
    ####
  ####
  for path, data in files.items():
    if args.check:
      if data.encode() != path.read_bytes():
        raise ValueError('Stale first-cycle calculation '+path.name)
      ####
    else:
      path.write_text(data, encoding='utf-8')
    ####
    print(path.name)
  ####
####


if __name__ == '__main__':
  main()
####
