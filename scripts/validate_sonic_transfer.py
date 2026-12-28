"""Measure sensitivity to carrying the stationary solution through the next sonic pocket."""

from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json

from scripts import validate_sonic_contact as contact, validate_sonic_entrance as entrance
from scripts import validate_sonic_face as face

ROOT = entrance.ROOT.with_name('sonic_transfer_v1')
PROTOCOL = ROOT/'protocol.json'
REPORT = ROOT/'comparison.json'
TRIALS = ROOT/'trials.csv'
CHECKS = ROOT/'repeatability.csv'
CHANGES = ROOT/'sensitivity.csv'
REGIONS = ROOT/'regions.csv'
TRANSFERS = ROOT/'handoffs.csv'


def specification():
  raw = PROTOCOL.read_bytes()
  spec = json.loads(raw)
  setup = contact.specification()
  if (spec['schema'] != 'sonic-transfer-v1' or spec['production_claim_allowed'] is not False
      or spec['entrance_report_sha256'] != sha256(entrance.REPORT.read_bytes()).hexdigest()
      or spec['contact_protocol_sha256'] != setup['digest']
      or spec['reservoir_ratios'] != [4.6, 4.8, 5.] or (spec['handoff_D'], spec['late_handoff_D']) != (4.5, 6.)
      or spec['checks'] != setup['checks']+['radial-64']):
    raise ValueError('Changed downstream transfer controls')
  ####
  return {**setup, **spec, 'digest': sha256(raw).hexdigest()}
####


def groups(parents, inputs=None):
  """Preserve the former late grid as a repeated check, fixed independently of the contact study."""
  spec = specification()
  found = []
  for key, group in entrance.selected(inputs):
    before = parents[key]
    if before['status'] == 'conditional':
      continue
    ####
    job, ratio, count, winds, refs = group
    suite, height, source, scale, plan = job
    if (ratio is not None or count is not None or scale != 1. or [w for w, _ in winds] != [0, 1, 5, 50]
        or before['fields'] or before['source'] != source.model_dump(mode='json')):
      raise ValueError('Unrelated transfer input at '+key)
    ####
    found.append(key)
    original = dict(face.trials.cases(source, plan['atlas']))['late']
    atlas = deepcopy(plan['atlas'])
    atlas['handoff_D'] = spec['handoff_D']
    late, = [item for item in atlas['changes'] if item[0] == 'late']
    late[2]['mixed_handoff_diameters'] = float(spec['late_handoff_D'])
    plan = dict(plan, digest=spec['digest'], atlas=atlas)
    main, slow = [], {}
    for rate in (spec['steps_per_ring'], spec['alternate_steps_per_ring']):
      cfg = source.with_mixed_start(spec['handoff_D'], pressure_ramp_steps_per_ring=rate, axial_relaxation=spec['scheme'])
      trials = dict(face.trials.cases(cfg, atlas))
      expected = original.model_dump(exclude={'case_id'})
      expected['march'].update(pressure_ramp_steps_per_ring=rate, axial_relaxation=spec['scheme'])
      if trials['radial-16'].model_dump(exclude={'case_id'}) != expected:
        raise ValueError('The previous late grid changed at '+key)
      ####
      if rate == spec['steps_per_ring']:
        main.append((suite, height, cfg, scale, plan))
      else:
        slow = {k: trials[k] for k in spec['checks']}
      ####
    ####
    yield key, ((main[0], ratio, count, winds, refs), slow)
  ####
  if found != [f'npr-sonic-{r:g}' for r in spec['reservoir_ratios']]:
    raise ValueError('Changed pressure range for the downstream transfer test')
  ####
####


# All other same-label grids have moved. The earlier late grid alone is identical.
MATCHED = {'radial-16': 'late'}


def sensitivity(key, parent, rows, winds):
  """Distance and count changes on grids with a different handoff are diagnostics."""
  for first, last in zip(parent['trials'], rows, strict=True):
    if (first['trial'] != last['trial'] or first['handoff_D'] >= last['handoff_D']
        or any(first[k] != last[k] for k in ('rings', 'buffer_D', 'axial_refinement', 'march_cfl'))):
      raise ValueError('Changed grid or non-increasing transfer at '+key)
    ####
    both = contact._clear(first) and contact._clear(last)
    changes = {}
    for _, wind in winds:
      k = wind+'_decay_m'
      changes[wind+'_relative_change'] = last[k]/first[k]-1. if both else None
    ####
    yield dict(original_id=key, trial=first['trial'], rings=first['rings'], earlier_D=first['handoff_D'],
               later_D=last['handoff_D'], earlier_input_sha256=first['input_sha256'],
               later_input_sha256=last['input_sha256'], earlier_stop=first['stop'], later_stop=last['stop'],
               cycle_change=last['completed_cycles']-first['completed_cycles'] if both else None,
               **changes, production_allowed='no')
  ####
####


def assemble(parents, jobs, results):
  if jobs != list(groups(parents)):
    raise ValueError('Changed sonic transfer selection')
  ####
  return contact.assemble_checks(
    ROOT, specification(), parents, jobs, results, matched=MATCHED, sensitivity=sensitivity,
  )
####


def combine(previous, alternatives):
  """Keep any earlier qualified field. Show this transfer as a separate sensitivity check."""
  if list(previous) != list(alternatives):
    raise ValueError('Unmatched transfer calculation')
  ####
  output = previous.copy()
  for key, study in alternatives.items():
    if 'transfer' not in study:
      continue
    ####
    prior = previous[key]
    history = study['transfer']
    admitted = history['used']
    use = admitted and prior['status'] != 'conditional'
    if (history['original'] != prior.get('contact', {}).get('original', prior['trials'])
        or admitted != (study['status'] == 'conditional') or (use and prior['fields'])):
      raise ValueError('Unrelated or duplicate sonic transfer estimate at '+key)
    ####
    current = dict(study if use else prior)
    if 'contact' in prior:
      current['contact'] = prior['contact']
    ####
    current['transfer'] = dict(history, qualified=admitted, used=use)
    output[key] = current
  ####
  return output
####


def combined(inputs=None):
  inputs = list(inputs) if inputs is not None else None
  previous = contact.combined(inputs)
  parents = entrance.read_study(inputs)
  alternatives = contact.verify_checks(
    ROOT, specification(), parents, list(groups(parents, inputs)), 'transfer',
    matched=MATCHED, sensitivity=sensitivity,
  )
  return combine(previous, alternatives)
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  parents = entrance.read_study()
  jobs = list(groups(parents))
  for path, text in assemble(parents, jobs, (contact.evaluate(item) for _, item in jobs)).items():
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
