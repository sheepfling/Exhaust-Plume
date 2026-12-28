"""Recheck a refused sonic contact without changing the settled forward discharge."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import isfinite

from exhaust_plume.models.shock_train.mixed import TwoSidedSonicFaceStart
from scripts import validate_relaxation_contact as contact, validate_sonic_entrance as entrance
from scripts import validate_sonic_face as face
from scripts.coverage_matrix import csv_text

ROOT = entrance.ROOT.with_name('sonic_contact_v1')
PROTOCOL = ROOT/'protocol.json'
REPORT = ROOT/'comparison.json'
TRIALS = ROOT/'trials.csv'
CHECKS = ROOT/'repeatability.csv'
REGIONS = ROOT/'regions.csv'
TRANSFERS = ROOT/'handoffs.csv'


def specification():
  raw = PROTOCOL.read_bytes()
  spec = json.loads(raw)
  if (spec['schema'] != 'sonic-contact-v1' or spec['production_claim_allowed'] is not False
      or spec['entrance_sha256'] != sha256(entrance.PROTOCOL.read_bytes()).hexdigest()
      or spec['contact_sha256'] != contact.specification()['digest']
      or spec['scheme'] != 'two-sided' or spec['trigger'] != 'contact'
      or spec['checks'] != ['radial-12', 'radial-32'] or spec['relative_endpoint_limit'] != .001
      or (spec['steps_per_ring'], spec['alternate_steps_per_ring']) != (40, 100)):
    raise ValueError('Changed sonic contact protocol')
  ####
  return dict(spec, digest=sha256(raw).hexdigest())
####


def select(spec, group, stops):
  job, ratio, count, winds, refs = group
  suite, height, cfg, scale, plan = job
  if list(stops) != [k for k, _ in face.trials.cases(cfg, plan['atlas'])]:
    raise ValueError('Incomplete long entrance history')
  ####
  refused = [k for k, reason in stops.items() if reason == spec['trigger']]
  if not refused:
    return None
  ####
  if ratio is not None or count is not None or scale != 1. or [w for w, _ in winds] != [0, 1, 5, 50]:
    raise ValueError('Changed long entrance settings')
  ####
  primary, slow = [], {}
  for speed in (spec['steps_per_ring'], spec['alternate_steps_per_ring']):
    variant = cfg.with_mixed_start(3., axial_relaxation=spec['scheme'], pressure_ramp_steps_per_ring=speed)
    raw = cfg.model_dump(exclude={'case_id'})
    raw['march'].update(axial_relaxation=spec['scheme'], pressure_ramp_steps_per_ring=speed)
    if (not isinstance(variant.march, TwoSidedSonicFaceStart)
        or raw != variant.model_dump(exclude={'case_id'})):
      raise ValueError('Changed sonic injection or grid')
    ####
    if speed == spec['steps_per_ring']:
      primary.append((suite, height, variant, scale, dict(plan, digest=spec['digest'])))
    else:
      slow = {k: c for k, c in face.trials.cases(variant, plan['atlas']) if k in spec['checks']+refused}
    ####
  ####
  return (primary[0], ratio, count, winds, refs), slow
####


def groups(parents, inputs=None):
  spec = specification()
  for key, group in entrance.selected(inputs):
    study = parents[key]
    chosen = select(spec, group, {r['trial']: r['stop'] for r in study['trials']})
    if chosen is not None:
      if study['fields'] or study['status'] == 'conditional':
        raise ValueError('Long entrance already qualifies')
      ####
      yield key, chosen
    ####
  ####
####


def evaluate(selected):
  group, slow = selected
  return face.evaluate(group), {k: face.trials.pressure(c, group[0][-1])[0] for k, c in slow.items()}
####


def _clear(row):
  return row['stop'] == face.trials.DECAY and row['caution'] is False
####


def _comparison(key, mode, first, second, winds, limit):
  """Compare two starts at one resolution. Every physical wind must match."""
  if (first['trial'] != second['trial'] or first['rings'] != second['rings']
      or first['input_sha256'] == second['input_sha256']):
    raise ValueError('Unpaired sonic startup trials')
  ####
  changes = {}
  for _, name in winds:
    a, b = (r[name+'_decay_m'] for r in (first, second))
    if any(x is not None and (not isfinite(x) or x <= 0.) for x in (a, b)):
      raise ValueError('Invalid sonic decay distance')
    ####
    changes[name+'_relative_difference'] = abs(b/a-1.) if a and b else None
  ####
  same = (_clear(first) and _clear(second) and first['completed_cycles'] == second['completed_cycles']
          and all(x is not None and x <= limit for x in changes.values()))
  return dict(original_id=key, comparison=mode, trial=first['trial'], rings=first['rings'],
              first_input_sha256=first['input_sha256'], second_input_sha256=second['input_sha256'],
              first_stop=first['stop'], second_stop=second['stop'], first_count=first['completed_cycles'],
              second_count=second['completed_cycles'], **changes, repeatable=same)
####


def _review(key, chosen, parent, rows, repeats, *, spec=None, matched=None):
  """Check different startups only at exactly the same grid and transfer."""
  if spec is None:
    spec = specification()
  ####
  (job, _, _, winds, _), slow = chosen
  _, _, cfg, _, plan = job
  inputs = dict(face.trials.cases(cfg, plan['atlas']))
  if list(repeats) != list(slow) or [r['trial'] for r in rows] != list(inputs):
    raise ValueError('Missing sonic contact trials')
  ####
  history, joined = [], []
  limit = spec['relative_endpoint_limit']
  earlier = {r['trial']: r for r in parent['trials']}
  if list(earlier) != list(inputs) or len(earlier) != len(parent['trials']):
    raise ValueError('Incorrect parent pressure grids')
  ####
  identical = {k: k for k in earlier} if matched is None else matched
  for row in rows:
    k = row['trial']
    if (row['input_sha256'] != face.mixed.canonical_digest(inputs[k])
        or row['source_id'] != cfg.case_id or row['rings'] != inputs[k].march.rings):
      raise ValueError('Wrong sonic inlet trial at '+key)
    ####
    if k in identical:
      first = earlier[identical[k]]
      if any(first[m] != row[m] for m in ('rings', 'march_cfl', 'handoff_D', 'buffer_D', 'axial_refinement')):
        raise ValueError('Mismatched startup grids for '+key)
      ####
      if _clear(first) or matched is not None:
        label = 'prior' if identical[k] == k else 'prior-'+identical[k]
        history.append(_comparison(key, label, dict(first, trial=k), row, winds, limit))
      ####
    ####
    joined.append(dict(original_id=key, steps_per_ring=spec['steps_per_ring'], **row))
    if k in slow:
      check = face.mixed.wind_pressure_row(slow[k], k, slow[k], repeats[k], plan, winds)
      check.update(series=row['series'], reservoir_ratio=row['reservoir_ratio'], periods=None,
                   unmixed_period_over_D=None, coupled_period_over_D=None)
      joined.append(dict(original_id=key, steps_per_ring=spec['alternate_steps_per_ring'], **check))
      history.append(_comparison(key, 'slower', row, check, winds, limit))
    ####
  ####
  admitted = all(map(_clear, rows)) and all(r['repeatable'] for r in history)
  return joined, history, admitted
####


def assemble(parents, jobs, results):
  if jobs != list(groups(parents)):
    raise ValueError('Changed sonic contact selection')
  ####
  return assemble_checks(ROOT, specification(), parents, jobs, results)
####


def assemble_checks(root, spec, parents, jobs, results, *, matched=None, sensitivity=None):
  rows, checks, regions, transfers = [], [], [], []
  attempts, studies = {}, {}
  changes = []
  for (key, chosen), (batch, slow) in zip(jobs, results, strict=True):
    gas, faces = [], []
    primary = face.pack(chosen[0], batch, gas, faces)
    joined, controls, passed = _review(key, chosen, parents[key], primary['trials'], slow, spec=spec, matched=matched)
    if sensitivity:
      changes.extend(sensitivity(key, parents[key], primary['trials'], chosen[0][3]))
    ####
    rows.extend(joined)
    checks.extend(controls)
    attempts[key] = dict(trials=primary['trials'], slower=slow, checks=controls, used=passed)
    if passed:
      regions.extend(gas)
      transfers.extend(faces)
      studies[key] = primary
    ####
  ####

  def table(entries, parent):
    if entries:
      return csv_text(entries)
    ####
    return parent.read_text(encoding='utf-8').splitlines()[0]+'\n'
  ####

  files = {TRIALS: csv_text(rows), CHECKS: csv_text(checks), REGIONS: table(regions, face.REGIONS),
           TRANSFERS: table(transfers, face.TRANSFERS)}
  files = {root/p.name: text for p, text in files.items()}
  if sensitivity:
    files[root/'sensitivity.csv'] = csv_text(changes)
  ####
  data = dict(protocol_sha256=spec['digest'], production_claim_allowed=False, attempts=attempts,
              parent_sha256=sha256(entrance.REPORT.read_bytes()).hexdigest(), studies=studies,
              sha256={p.name: sha256(t.encode()).hexdigest() for p, t in files.items()})
  files[root/REPORT.name] = json.dumps(data, allow_nan=False, separators=(',', ':'))+'\n'
  return files
####


def combined(inputs=None):
  """Return one long-entrance decision per physical inlet, with every startup preserved."""
  inputs = list(inputs) if inputs is not None else None
  parents = entrance.read_study(inputs)
  return verify_checks(ROOT, specification(), parents, list(groups(parents, inputs)), 'contact')
####


def verify_checks(root, spec, parents, jobs, label, *, matched=None, sensitivity=None):
  """Recreate comparison decisions from the trials before admitting any gas field."""
  from scripts.coverage_sonic_face import _check_study

  data = json.loads((root/REPORT.name).read_bytes())
  files = [root/p.name for p in (TRIALS, CHECKS, REGIONS, TRANSFERS)]
  if sensitivity:
    files.append(root/'sensitivity.csv')
  ####
  attempts, released = data['attempts'], data['studies']
  if (list(attempts) != [key for key, _ in jobs] or data['production_claim_allowed'] is not False
      or data['protocol_sha256'] != spec['digest']
      or data['parent_sha256'] != sha256(entrance.REPORT.read_bytes()).hexdigest()
      or data['sha256'] != {p.name: sha256(p.read_bytes()).hexdigest() for p in files}
      or list(released) != [k for k, a in attempts.items() if a['used']]):
    raise ValueError('Unbound sonic pressure startup evidence')
  ####
  rows, checks, changes = [], [], []
  output = parents.copy()
  for key, chosen in jobs:
    parent, attempt = parents[key], attempts[key]
    joined, control, passed = _review(
      key, chosen, parent, attempt['trials'], attempt['slower'], spec=spec, matched=matched,
    )
    if sensitivity:
      changes.extend(sensitivity(key, parent, attempt['trials'], chosen[0][3]))
    ####
    if passed is not attempt['used'] or control != attempt['checks']:
      raise ValueError('Changed sonic contact comparison')
    ####
    rows.extend(joined)
    checks.extend(control)
    if passed:
      _check_study(chosen[0], released[key])
      if released[key]['trials'] != attempt['trials'] or released[key]['status'] != 'conditional':
        raise ValueError('Unverified sonic contact field')
      ####
    ####
    history = dict(used=passed, protocol_sha256=spec['digest'], parent_sha256=spec['entrance_sha256'],
                   original=parent['trials'], checks=control, attempts=joined)
    output[key] = {**released.get(key, parent), label: history}
  ####
  if (csv_text(rows).encode() != (root/TRIALS.name).read_bytes()
      or csv_text(checks).encode() != (root/CHECKS.name).read_bytes()
      or (sensitivity and csv_text(changes).encode() != files[-1].read_bytes())):
    raise ValueError('Changed sonic contact ledger')
  ####
  return output
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  parents = entrance.read_study()
  jobs = list(groups(parents))
  for path, text in assemble(parents, jobs, (evaluate(item) for _, item in jobs)).items():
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
