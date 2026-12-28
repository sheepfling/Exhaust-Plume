"""Separate incomplete convergence from physical limits at a sonic exit.

Repeat the full control set for each selected nozzle. No relaxed
stationarity tolerance or continuation of a subsonic marching step.
Measure contraction sensitivity with the same reference pressure field.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from math import isclose
import os
from pathlib import Path

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import coupled_decay_distance
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts import coverage_mixed as mixed, mixed_trials as trials, validate_sonic_face as face
from scripts.coverage_full import _round
from scripts.coverage_matrix import csv_text
from scripts.coverage_resolution import LEVELS, METRICS

PLAN = face.DIR/'continuation.json'
ORIGINAL = face.DIR.parent/'core_shrinkage_v1/protocol.json'
STUDY = face.DIR/'continuation_fields.json'
TRIALS = face.DIR/'continuation_trials.csv'
REGIONS = face.DIR/'continuation_regions.csv'
TRANSFERS = face.DIR/'continuation_handoffs.csv'
CONTRACTION = face.DIR/'continuation_contraction.csv'
SCORES = face.DIR/'continuation_scores.json'


def specifications():
  protocol = json.loads(PLAN.read_bytes())
  for key, path in (('face', face.PROTOCOL), ('guide', face.GUIDE), ('contraction_protocol', ORIGINAL)):
    if sha256(path.read_bytes()).hexdigest() != protocol[key+'_sha256']:
      raise ValueError('Changed controls in '+path.as_posix())
    ####
  ####
  spec = face.specifications()
  plan = spec[2]
  if (plan['controls']['iteration_limit'] != protocol['baseline_iteration_limit']
      or json.loads(ORIGINAL.read_bytes())['core_radius_exponents'] != protocol['core_radius_exponents']):
    raise ValueError('Changed budget or contraction controls')
  ####
  plan['controls']['iteration_limit'] = protocol['iteration_limit']
  plan['digest'] = sha256(PLAN.read_bytes()).hexdigest()
  return spec
####


def extend(original, spec):
  (suite, height, case, scale, _), ratio, count, winds, members = original
  limit = spec[2]['controls']['iteration_limit']
  raw = case.model_dump()
  raw['case_id'] += f'-n{limit}'
  raw['march']['max_iterations'] = limit
  cfg = FullPlumeCase.model_validate(raw)
  return (suite, height, cfg, scale, spec[2]), ratio, count, winds, members
####


def selected(spec, baseline, inputs=None):
  for original in face.groups(face.specifications(), inputs):
    name = original[0][2].case_id
    control = baseline[name]
    if control['source'] != original[0][2].model_dump(mode='json'):
      raise ValueError('Changed baseline at '+name)
    ####
    if original[1] is not None or any(row['stop'] == 'iteration-limit' for row in control['trials']):
      yield name, extend(original, spec)
    ####
  ####
####


def pressure(spec, ratio, count, label, case):
  if ratio is None:
    return trials.pressure(case, spec[2])
  ####
  return face.predict(spec, (ratio, count, label, case))
####


def _variant(cfg: FullPlumeCase, exponent: float) -> FullPlumeCase:
  if cfg.mixing.core_radius_exponent == exponent:
    return cfg
  ####
  data = cfg.model_dump()
  data['mixing']['core_radius_exponent'] = float(exponent)
  data['case_id'] += f'-contraction{exponent:g}'
  return FullPlumeCase.model_validate(data)
####


def _periods(group, results, exponent):
  """Reuse each trial's reference crossing, before rounding the period."""
  job, _, count, _, _ = group
  if count is None:
    return {}
  ####
  _, _, source, scale, plan = job
  items = {}
  for name, cfg in trials.cases(source, plan['atlas'], scale):
    trial = results[name]
    raw = trial[face.PERIOD[0]]
    if raw is None:
      raise ValueError('No period at '+cfg.case_id)
    ####
    length = count*face.discharge(cfg).diameter_m
    path = coupled_decay_distance(_variant(cfg, exponent), cfg.march.rings, raw*length)
    if exponent == 1. and not isclose(path/length, trial[face.PERIOD[1]], rel_tol=1.e-9):
      raise ValueError('Inconsistent period mapping')
    ####
    items[name] = _round([raw, path/length])
  ####
  return items
####


def _contraction(group, batch, retained):
  """Check all three mixing resolutions at fixed pressure for the cold jets."""
  job, ratio, _, winds, _ = group
  if ratio is None or batch['status'] != 'conditional':
    return []
  ####
  suite, altitude, _, _, plan = job
  cfg, core = retained
  variants = []
  for exponent in json.loads(PLAN.read_bytes())['core_radius_exponents']:
    surveys = []
    for i, (speed, _) in enumerate(winds):
      control = trials.wind_case(cfg, speed)
      case = _variant(control, exponent)
      value = batch['winds'][i] if exponent == 1. else mixed._field(
        case, core, suite, altitude, case.case_id, plan['controls'])
      base = dict(reservoir_ratio=ratio, exponent=exponent, wind_mps=speed, status=value['status'],
                  input_sha256=canonical_digest(case), trial_nodes=value.get('trial_nodes'))
      if value['status'] == 'conditional':
        row = value['row']
        if row['source_digest_sha256'] != base['input_sha256'] or row['complete_cells'] != len(core.cells):
          raise ValueError('Changed pressure field during contraction comparison')
        ####
        inventory = {q['at_least'] or 0.: q for q in value['parts'] if q['part'] in ('retained', 'minimum')}
        for level in LEVELS:
          gas = inventory[level]
          surveys.append(dict(base, minimum_exhaust_fraction=level, complete_cells=row['complete_cells'],
                              shock_end_m=row['shock_end_m'],
                              flux_bound=max(q['flux_bound'] for q in value['checks']),
                              **{k: gas[k] for k in METRICS}))
        ####
      else:
        surveys.append(base)
      ####
    ####
    variants.append(dict(exponent=exponent, periods=_periods(group, batch['trials'], exponent), surveys=surveys))
  ####
  return variants
####


def materialize(group, results, retained):
  batch = mixed.materialize(group[0], results, retained, winds=group[3])
  return batch, _contraction(group, batch, retained)
####


def evaluate(pair):
  _, group = pair
  job, ratio, count, _, _ = group
  spec = specifications()
  if job[4]['digest'] != spec[2]['digest']:
    raise ValueError('Changed continuation control')
  ####
  results = {}
  retained = None
  for label, config in trials.cases(job[2], job[4]['atlas']):
    result, core = pressure(spec, ratio, count, label, config)
    results[label] = result
    if label == 'radial-'+str(job[4]['atlas']['field_rings']):
      retained = config, core
    ####
  ####
  return materialize(group, results, retained)
####


def _compare(old, new):
  """An increased budget cannot change a calculation that had already stopped early."""
  if old['trial'] != new['trial']:
    raise ValueError('Mismatched pressure trials')
  ####
  if old['stop'] != 'iteration-limit':
    for k, v in old.items():
      if k not in ('input_sha256', 'source_id') and v != new[k]:
        raise ValueError('Changed '+k+' in completed pressure trial '+old['source_id'])
      ####
    ####
  ####
####


def assemble(baseline, jobs, batches):
  trials_out, regions, transfers, surveys, studies = [], [], [], [], {}
  for (name, group), (batch, variants) in zip(jobs, batches, strict=True):
    initial = baseline[name]
    study = face.pack(group, batch, regions, transfers)
    previous = initial['trials']
    if name in studies or len(previous) != 10:
      raise ValueError('Incomplete control at '+name)
    ####
    for old, new in zip(previous, study['trials'], strict=True):
      _compare(old, new)
      trials_out.append(dict(original_id=name, original_input_sha256=old['input_sha256'], original_stop=old['stop'],
                             original_reason=old['reason'], **new))
    ####
    study.update(original_status=initial['status'], contraction={})
    for item in variants:
      study['contraction'][str(item['exponent'])] = item['periods']
      surveys.extend(item['surveys'])
    ####
    if initial['status'] == 'conditional':
      for speed, prior in initial['fields'].items():
        field = study['fields'][int(speed)]
        for key in ('fields', 'cycles', 'sections', 'parts', 'cell_transfers'):
          if prior[key] != json.loads(json.dumps(field[key], allow_nan=False)):
            raise ValueError('A completed field changed at '+name+' '+key)
          ####
        ####
      ####
    ####
    studies[name] = study
  ####
  header = dict(protocol_sha256=sha256(PLAN.read_bytes()).hexdigest(),
                original_sha256=sha256(face.SHAPES.read_bytes()).hexdigest(),
                production_claim_allowed=False, studies=studies)
  if not trials_out or not surveys or len({r['input_sha256'] for r in trials_out}) != len(trials_out):
    raise ValueError('Unexpected pressure coverage')
  ####
  # Establish the complete schema even when the first field was withheld.
  keys = dict.fromkeys(key for row in surveys for key in row)
  return {STUDY: json.dumps(header, allow_nan=False, separators=(',', ':'))+'\n',
          TRIALS: csv_text(trials_out), REGIONS: csv_text(regions), TRANSFERS: csv_text(transfers),
          CONTRACTION: csv_text([dict(keys, **r) for r in surveys])}
####


def score(spec, files, targets=None):
  controls = json.loads(PLAN.read_bytes())
  ratios = spec[1]['reservoir_ratios']
  jets = {v['spacing_ratio']: v for v in json.loads(files[STUDY])['studies'].values()
          if v['spacing_ratio'] is not None}
  if list(jets) != ratios:
    raise ValueError('Changed cold-jet setting or order')
  ####
  matched = [r for r in ratios if jets[r]['periods'] is not None]
  accepted = [r for r in matched if jets[r]['status'] == 'conditional' and set(jets[r]['fields']) == {'0', '50'}]
  initial = [r for r in accepted if jets[r]['original_status'] == 'conditional']
  if initial != json.loads(face.RESULTS.read_bytes())['scored_ratios']:
    raise ValueError('Changed eligibility of a completed jet')
  ####
  groups = dict(all=accepted, original=initial, recovered=[r for r in accepted if r not in initial])
  result = dict(source_sha256=spec[1]['source_pdf_sha256'], solver_outputs={
      path.name: sha256(text.encode()).hexdigest() for path, text in files.items()},
    production_claim_allowed=False, ratios=groups, unresolved=[r for r in matched if r not in accepted])
  if targets is None:
    return result
  ####
  if set(targets) != set(matched):
    raise ValueError('Different experiment labels')
  ####
  scores = {}
  primary = 'radial-'+str(spec[2]['atlas']['field_rings'])
  for k in controls['core_radius_exponents']:
    values = {r: jets[r]['contraction'][str(k)] for r in accepted}
    if any(len(trials) != 10 for trials in values.values()):
      raise ValueError('Incomplete contraction sensitivity')
    ####
    scores[str(k)] = {subset: face.metrics(values, primary, selected, targets)
                      for subset, selected in groups.items()}
  ####
  if scores['1']['original'] != json.loads(face.RESULTS.read_bytes())['direct']:
    raise ValueError('Iteration limit changed a previously scored spacing')
  ####
  return dict(result, scores=scores)
####


def build(spec):
  baseline = json.loads(face.SHAPES.read_bytes())['studies']
  jobs = list(selected(spec, baseline))
  workers = max(1, min(6, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    return assemble(baseline, jobs, map(evaluate, jobs))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(baseline, jobs, pool.map(evaluate, jobs))
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--pdf', type=Path, help='Use the original survey to compute period scores')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  if not args.pdf and not args.check:
    parser.error('Use --pdf to compute the comparison or --check to verify solver output')
  ####
  spec = specifications()
  targets = face.spacing._extract(args.pdf, spec[1]) if args.pdf else None
  files = build(spec)
  result = score(spec, files, targets)
  if args.check:
    saved = json.loads(SCORES.read_bytes())
    if (targets and result != saved) or any(saved.get(k) != v for k, v in result.items()):
      raise ValueError('Stale continuation scores')
    ####
    for path, text in files.items():
      if text != path.read_text(encoding='utf-8'):
        raise ValueError('Stale iteration study at '+path.name)
      ####
    ####
  else:
    for path, text in files.items():
      path.write_text(text, encoding='utf-8')
    ####
    SCORES.write_text(json.dumps(result, allow_nan=False, indent=2)+'\n', encoding='utf-8')
  ####
  print('Verified the larger iteration budget and contraction comparison.')
####


if __name__ == '__main__':
  main()
####
