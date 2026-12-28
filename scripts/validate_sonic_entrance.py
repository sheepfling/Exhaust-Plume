"""Continue unresolved choked control cases with a longer two-dimensional entrance."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from math import isclose
import os

from scripts import validate_sonic_continuation as earlier, validate_sonic_face as face
from scripts.coverage_matrix import csv_text

ROOT = face.DIR.parent/'sonic_entrance_v1'
PROTOCOL = ROOT/'protocol.json'
REPORT = ROOT/'comparison.json'
TRIALS = ROOT/'trials.csv'
REGIONS = ROOT/'regions.csv'
TRANSFERS = ROOT/'handoffs.csv'


def specifications():
  raw = PROTOCOL.read_bytes()
  spec = json.loads(raw)
  for key, path in (('plan', earlier.PLAN), ('baseline', face.SHAPES), ('continuation', earlier.STUDY)):
    if spec[key+'_sha256'] != sha256(path.read_bytes()).hexdigest():
      raise ValueError('Changed direct Mach 1 control in '+path.name)
    ####
  ####
  if (spec['schema'] != 'sonic-entrance-v1' or spec['production_claim_allowed'] is not False
      or (spec['handoff_D'], spec['late_handoff_D']) != (3, 4.5)
      or spec['winds_mps'] != [0, 1, 5, 50] or spec['reservoir_ratios'] != [3.8, 4., 4.2, 4.4, 4.6, 4.8, 5.]):
    raise ValueError('Changed sonic entrance controls')
  ####
  base = earlier.specifications()
  plan = base[-1]
  grid = plan['atlas']
  grid['handoff_D'] = float(spec['handoff_D'])
  late, = [item for item in grid['changes'] if item[0] == 'late']
  late[2]['mixed_handoff_diameters'] = spec['late_handoff_D']
  plan['digest'] = sha256(raw).hexdigest()
  return spec, base
####


def selected(inputs=None):
  """Associate each original pressure-limited setting with one explicit follow-up."""
  protocol, setup = specifications()
  baseline = json.loads(face.SHAPES.read_bytes())['studies']
  continuation = json.loads(earlier.STUDY.read_bytes())['studies']
  if not baseline.keys() >= continuation.keys():
    raise ValueError('Unknown continuation source')
  ####
  references = {**baseline, **continuation}
  picked = []
  for original in face.groups(face.specifications(), inputs):
    source = original[0][2]
    key = source.case_id
    if original[1] is not None or references[key]['status'] == 'conditional':
      continue
    ####
    group = earlier.extend(original, setup)
    (suite, altitude, cfg, scale, plan), ratio, count, winds, members = group
    if (baseline[key]['source'] != source.model_dump(mode='json') or ratio is not None or count is not None
        or scale != 1. or [w for w, _ in winds] != protocol['winds_mps']
        or not any(r['stop'] in ('axial-sonic-limit', 'outlet-check', 'contact') for r in references[key]['trials'])):
      raise ValueError('Changed selection for '+key)
    ####
    picked.append(cfg.total_pressure_Pa/cfg.ambient_pressure_Pa)
    data = cfg.model_dump()
    data['case_id'] = key+'-long'
    data['march']['mixed_handoff_diameters'] = plan['atlas']['handoff_D']
    cfg = earlier.FullPlumeCase.model_validate(data)
    job = suite, altitude, cfg, scale, plan
    yield key, (job, None, None, winds, members)
  ####
  if not all(isclose(a, b, rel_tol=1.e-10) for a, b in zip(picked, protocol['reservoir_ratios'], strict=True)):
    raise ValueError('Changed pressure range for sonic entrance')
  ####
####


def _table(series):
  parents = json.loads(face.SHAPES.read_bytes())['studies']
  rows = []
  for key, variant in series.items():
    for trial, control in zip(variant['trials'], parents[key]['trials'], strict=True):
      if trial['trial'] != control['trial'] or trial['handoff_D'] != 3.*control['handoff_D']:
        raise ValueError('Mismatched sonic entrance at '+key)
      ####
      rows.append(dict(original_id=key, original_input_sha256=control['input_sha256'],
                       original_stop=control['stop'], original_handoff_D=control['handoff_D'], **trial))
    ####
  ####
  return csv_text(rows)
####


def assemble(groups, results):
  _, setup = specifications()
  regions, faces, studies = [], [], {}
  for (key, group), run in zip(groups, results, strict=True):
    if key in studies or group[0][-1]['digest'] != setup[-1]['digest']:
      raise ValueError('Duplicate or stale extended source at '+key)
    ####
    studies[key] = face.pack(group, run, regions, faces)
  ####
  if len(studies) != 7:
    raise ValueError('Incomplete extended sonic entrance study')
  ####

  def table(rows, parent):
    if rows:
      return csv_text(rows)
    ####
    return parent.read_text(encoding='utf-8').splitlines()[0]+'\n'
  ####

  files = {TRIALS: _table(studies), REGIONS: table(regions, face.REGIONS), TRANSFERS: table(faces, face.TRANSFERS)}
  data = dict(protocol_sha256=setup[-1]['digest'], production_claim_allowed=False, studies=studies,
              sha256={p.name: sha256(t.encode()).hexdigest() for p, t in files.items()})
  files[REPORT] = json.dumps(data, allow_nan=False, separators=(',', ':'))+'\n'
  return files
####


def read_study(inputs=None):
  """Recheck the discharge, grid membership, parent records, gas and wind before display."""
  from scripts.coverage_sonic_face import _check_study

  data = json.loads(REPORT.read_bytes())
  studies = data['studies']
  groups = list(selected(inputs))
  if (data['protocol_sha256'] != sha256(PROTOCOL.read_bytes()).hexdigest()
      or data['production_claim_allowed'] is not False or list(studies) != [k for k, _ in groups]
      or data['sha256'] != {p.name: sha256(p.read_bytes()).hexdigest() for p in (TRIALS, REGIONS, TRANSFERS)}
      or _table(studies).encode() != TRIALS.read_bytes()):
    raise ValueError('Unbound entrance evidence')
  ####
  for key, group in groups:
    item = studies[key]
    _check_study(group, item)
    for r in item['trials']:
      if (r['stop'] == face.trials.DECAY) != all(r[k+'_decay_m'] is not None for _, k in group[3]):
        raise ValueError('Incomplete pressure record at '+key)
      ####
    ####
  ####
  return studies
####


def main():
  ap = argparse.ArgumentParser(description=__doc__)
  ap.add_argument('--check', action='store_true')
  args = ap.parse_args()
  groups = list(selected())
  with ProcessPoolExecutor(max_workers=int(os.environ.get('PLUME_STUDY_WORKERS', '2'))) as pool:
    files = assemble(groups, pool.map(face.evaluate, (g for _, g in groups)))
  ####
  for path, text in files.items():
    if args.check:
      if path.read_bytes() != text.encode():
        raise SystemExit('Stale '+str(path))
      ####
    else:
      path.write_text(text, encoding='utf-8')
    ####
    print(path)
  ####
####


if __name__ == '__main__':
  main()
####
