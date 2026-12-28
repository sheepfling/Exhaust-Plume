"""Exploratory direct Mach-one inlet on the predeclared sonic spacing cases."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256
from itertools import product
import json
from math import isfinite, pi, sqrt
import os
from pathlib import Path

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import ThroatConfiguration
from exhaust_plume.models.plume.full_plume import coupled_decay_distance
from exhaust_plume.models.plume.full_source import ConvergentNozzle, FullPlumeCase, PlumeMixing, RadialMixing, discharge
from exhaust_plume.models.shock_train.annular import AnnularSettings
from exhaust_plume.models.shock_train.mixed import SonicFaceStart
from scripts import coverage_mixed as mixed, coverage_sonic_shapes as sonic
from scripts import mixed_trials as trials, validate_sonic_spacing as spacing
from scripts.coverage_full import _round
from scripts.coverage_matrix import csv_text

DIR = spacing.SUPPLEMENT.parent/'sonic_face_v1'
PROTOCOL = DIR/'protocol.json'
GUIDE = DIR/'guide.json'
SHAPES = DIR/'fields.json'
PREDICTIONS = DIR/'trials.csv'
REGIONS = DIR/'regions.csv'
TRANSFERS = DIR/'handoffs.csv'
RESULTS = DIR/'comparison.json'
WINDS = {0: 'still', 1: 'light', 5: 'breeze', 50: 'wind'}
PERIOD = ('unmixed_period_over_D', 'coupled_period_over_D')


def specifications():
  protocol = json.loads(PROTOCOL.read_bytes())
  data = spacing.PROTOCOL.read_bytes()
  plan = trials.protocol()
  if (sha256(data).hexdigest() != protocol['experiment_sha256'] or plan['digest'] != protocol['numerics_sha256']
      or plan['atlas']['winds_mps'] != protocol['winds_mps']):
    raise ValueError('Changed sonic comparison controls')
  ####
  return protocol, json.loads(data), plan
####


def source(spec, ratio):
  protocol, p, _ = spec
  geom = ConvergentNozzle(family='circular-convergent', throat=ThroatConfiguration(area_m2=pi*p['diameter_m']**2/4))
  march = AnnularSettings(
    cfl=p['cfl'], max_cells=protocol['max_cells'], max_steps=p['max_steps'], pressure_tolerance=p['pressure_tolerance'],
    persistence_cells=p['persistence_cells'], radial_relaxation=p['radial_relaxation'],
  )
  case = FullPlumeCase(
    case_id=f'sonic-face-{ratio}', geometry=geom, gas=CaloricallyPerfectGas.dry_air(), profile=RadialMixing(),
    total_pressure_Pa=p['ambient_pressure_Pa']*ratio, ambient_pressure_Pa=p['ambient_pressure_Pa'],
    total_temperature_K=p['total_temperature_K'], ambient_temperature_K=p['ambient_temperature_K'], march=march,
    mixing=PlumeMixing(crossflow_coefficient=.3, **{key: p[key] for key in (
      'shear_coefficient', 'initial_development', 'development_diameters', 'core_radius_exponent',
    )}),
  ).with_mixed_start(1.)
  if case.gas.gamma != p['gamma'] or not isinstance(case.march, SonicFaceStart):
    raise ValueError('Expected dry air at the sonic face')
  ####
  return case
####


def launches(spec):
  _, p, plan = spec
  for ratio, periods in zip(p['reservoir_ratios'], p['periods'], strict=True):
    for label, config in trials.cases(source(spec, ratio), plan['atlas']):
      yield ratio, periods, label, config
    ####
  ####
####


def predict(spec, job):
  _, p, plan = spec
  ratio, periods, label, config = job
  evidence, core = trials.pressure(config, plan)
  raw = coupled = None
  if core is not None and periods is not None and len(core.cells) >= periods:
    end = core.cells[periods-1].end_x_m
    scale = periods*p['diameter_m']
    raw = end/scale
    coupled = coupled_decay_distance(config, config.march.rings, end)/scale
  ####
  return dict(reservoir_ratio=ratio, periods=periods, label=label, unmixed_period_over_D=raw,
              coupled_period_over_D=coupled, **evidence), core
####




def guide_cases(inputs=None):
  """Use the exact choked controls, with no exclusion based on the wave results."""
  criteria = json.loads(GUIDE.read_bytes())
  if criteria['controls_sha256'] != sha256(PROTOCOL.read_bytes()).hexdigest():
    raise ValueError('Changed conditions for direct inlet study')
  ####
  groups = []
  for members in sonic.shapes.jobs(sonic.cases(inputs)):
    ref = sonic._control(members[0])
    state = discharge(ref)
    if not 1. < state.pressure_Pa/ref.ambient_pressure_Pa <= criteria['maximum_exit_ratio']:
      continue
    ####
    name = members[0]['source_id']
    speeds = criteria['reservoir_winds_mps' if members[0]['suite'] in ('reservoir', 'choked') else 'winds_mps']
    if [row['crosswind_mps'] for row in members] != speeds or state.branch != 'sonic':
      raise ValueError('Incomplete choked controls at '+name)
    ####
    for row in members:
      case = sonic._control(row)
      trial = trials.wind_case(ref, row['crosswind_mps'])
      if case != trial.model_copy(update={'case_id': case.case_id}) or discharge(case) != state:
        raise ValueError('Inconsistent nozzle or gas at '+name)
      ####
    ####
    source = ref.with_mixed_start(1.).model_copy(update={'case_id': name, 'verification_rings': ()})
    groups.append((source, members))
  ####
  if len(groups) != criteria['sources'] or sum(len(g) for _, g in groups) != criteria['conditions']:
    raise ValueError('Changed scope for sonic guide comparison')
  ####
  return groups
####


def groups(spec, inputs=None):
  """Keep the ten independent settings and matched guide controls separate."""
  protocol, p, plan = spec
  for ratio, periods in zip(p['reservoir_ratios'], p['periods'], strict=True):
    cfg = source(spec, ratio)
    winds = tuple((speed, WINDS[speed]) for speed in protocol['winds_mps'])
    yield ('spacing', None, cfg, 1., plan), ratio, periods, winds, []
  ####
  for cfg, members in guide_cases(inputs):
    winds = tuple((int(v['crosswind_mps']), WINDS[v['crosswind_mps']]) for v in members)
    source_id = members[0]['source_id']
    if source_id != cfg.case_id or [w for w, _ in winds if w in (0, 50)] != protocol['winds_mps']:
      raise ValueError('Incorrect sonic guide group '+source_id)
    ####
    ref = members[0]
    yield (ref['suite'], ref['geopotential_altitude_km'], cfg, 1., plan), None, None, winds, members
  ####
####


def evaluate(group):
  job, ratio, periods, winds, _ = group
  plan = job[-1]
  spec = specifications()
  predictions = {}
  retained = None
  for label, cfg in trials.cases(job[2], plan['atlas']):
    if ratio is None:
      item, core = trials.pressure(cfg, plan)
    else:
      item, core = predict(spec, (ratio, periods, label, cfg))
    ####
    predictions[label] = item
    if label == 'radial-'+str(plan['atlas']['field_rings']):
      retained = cfg, core
    ####
  ####
  return mixed.materialize(job, predictions, retained, winds=winds)
####


def _evidence(decisions, group, batch):
  job, ratio, periods, _, _ = group
  for d in decisions:
    result = batch['trials'][d['trial']]
    raw, coupled = (result.get(k) for k in PERIOD)
    if (ratio is not None and (result['reservoir_ratio'], result['periods'], result['label']) != (ratio, periods, d['trial'])
        or not result['settings'].get('sonic_inlet') or d['exit_mach'] != 1. or d['area_ratio'] != 1.):
      raise ValueError('Incorrect sonic inlet or period controls')
    ####
    complete = bool(periods and (d['completed_cycles'] or 0) >= periods)
    if complete:
      if not 0. < coupled <= raw < float('inf'):
        raise ValueError('Invalid period length')
      ####
    elif raw is not None or coupled is not None:
      raise ValueError('Unresolved or unmatched period')
    ####
    d.update(series='spacing' if ratio is not None else 'guide', reservoir_ratio=ratio or _round(
      job[2].total_pressure_Pa/job[2].ambient_pressure_Pa), periods=periods,
      unmixed_period_over_D=_round(raw), coupled_period_over_D=_round(coupled))
    for key in ('light_decay_m', 'breeze_decay_m'):
      d.setdefault(key, None)
    ####
  ####
####


def pack(group, batch, regions, transfers):
  """Require the exact face state, common pressure grid and matching source labels."""
  job, ratio, periods, winds, members = group
  decisions, inventories, faces = [], [], []
  study = mixed.pack(job, batch, decisions, inventories, faces, winds=winds)
  _evidence(decisions, group, batch)
  names = {row['crosswind_mps']: row['case_id'] for row in members}
  for destination, records in ((regions, inventories), (transfers, faces)):
    for record in records:
      if members:
        record['reference_id'] = names[record['wind_mps']]
      ####
      destination.append(record)
    ####
  ####
  conditions = {}
  for index, (speed, _) in enumerate(winds):
    state = batch['winds'][index]['status'] if batch['winds'] else batch['status']
    field = study['fields'].get(speed)
    if bool(field) != (state == 'conditional') or (field and not field['input']['march']['sonic_inlet']):
      raise ValueError('Invalid Mach 1 field')
    ####
    data = dict(status=state)
    if members:
      row = members[index]
      data.update(case_id=row['case_id'], input_sha256=row['input_digest_sha256'], bulk=row['regions'])
      if field:
        field['guide_id'] = row['case_id']
      ####
    ####
    conditions[speed] = data
  ####
  study.update(conditions=conditions, suite=job[0], spacing_ratio=ratio, periods=periods,
               source=job[2].model_dump(mode='json'))
  return study
####


def assemble(spec, jobs, batches):
  """Record gas only where all the pressure and spatial controls support it."""
  rows, regions, transfers, studies = [], [], [], {}
  for group, batch in zip(jobs, batches, strict=True):
    name = group[0][2].case_id
    if name in studies:
      raise ValueError('Duplicate launch '+name)
    ####
    studies[name] = pack(group, batch, regions, transfers)
    rows.extend(studies[name]['trials'])
  ####
  guide = json.loads(GUIDE.read_bytes())
  if (len(studies) != guide['sources']+len(spec[1]['reservoir_ratios']) or len(rows) != 10*len(studies)
      or len({r['input_sha256'] for r in rows}) != len(rows)):
    raise ValueError('Incomplete sonic trials')
  ####
  fields = dict(controls_sha256=sha256(PROTOCOL.read_bytes()).hexdigest(),
                guide_sha256=sha256(GUIDE.read_bytes()).hexdigest(), production_claim_allowed=False, studies=studies)
  return {SHAPES: json.dumps(fields, separators=(',', ':'), allow_nan=False)+'\n', PREDICTIONS: csv_text(rows),
          REGIONS: csv_text(regions), TRANSFERS: csv_text(transfers)}
####


def controls(p):
  """Use the archived predictions for the earlier 15-launch comparison."""
  text = spacing.PREDICTIONS.read_text(encoding='utf-8')
  outcome = json.loads(spacing.RESULTS.read_bytes())
  if any(outcome[k] != v for k, v in spacing.binding(p, text).items()):
    raise ValueError('Earlier spacing comparison is stale')
  ####
  old = {}
  for r in csv.DictReader(text.splitlines()):
    key = float(r['reservoir_ratio'])
    trial = int(r['rings']), float(r['log_density_drop'])
    values = old.setdefault(key, {})
    if trial in values:
      raise ValueError('Repeated early-period control')
    ####
    values[trial] = tuple(float(r[k]) if r[k] else None for k in PERIOD)
  ####
  keys = set(product(p['radial_grids'], p['log_density_drops']))
  if set(old) != set(p['reservoir_ratios']) or any(set(v) != keys for v in old.values()):
    raise ValueError('Missing early-period controls')
  ####
  return old
####


def metrics(values, primary, ratios, targets):
  """Aggregate errors in exit diameters. No observed periods enter the released files."""
  if not ratios:
    return None
  ####
  scores = {}
  for i, key in enumerate(('unmixed', 'coupled')):
    error, inside = [], 0
    for ratio in ratios:
      trial = values[ratio]
      observed = targets[ratio]
      samples = [y[i] for y in trial.values()]
      if not all(v is not None and isfinite(v) and v > 0. for v in [*samples, observed]):
        raise ValueError('Incomplete early measurements or predictions')
      ####
      error.append(trial[primary][i]-observed)
      inside += min(samples) <= observed <= max(samples)
    ####
    n = len(error)
    scores[key] = dict(
      mean_error_D=sum(error)/n, rms_error_D=sqrt(sum(e*e for e in error)/n),
      mean_absolute_relative_error=sum(abs(e)/targets[r] for r, e in zip(ratios, error, strict=True))/n,
      shorter=sum(e < 0 for e in error), longer=sum(e > 0 for e in error), inside_numerical_span=inside,
    )
  ####
  return _round(scores)
####


def score(spec, files, targets=None):
  _, p, plan = spec
  saved = json.loads(files[SHAPES])
  runs = saved['studies'].values()
  jets = {v['spacing_ratio']: v for v in runs if v['spacing_ratio'] is not None}
  if list(jets) != p['reservoir_ratios']:
    raise ValueError('Missing or repeated nozzle pressures')
  ####
  supported = {}
  matched = []
  for ratio, periods in zip(p['reservoir_ratios'], p['periods'], strict=True):
    entry = jets[ratio]
    if entry['periods'] != periods:
      raise ValueError('Incorrect period count')
    ####
    if periods is None:
      continue
    ####
    matched.append(ratio)
    if entry['status'] != 'conditional' or set(entry['fields']) != {'0', '50'}:
      continue
    ####
    predictions = {row['trial']: tuple(row[k] for k in PERIOD) for row in entry['trials']}
    if len(predictions) != 10:
      raise ValueError('Expected ten trials')
    ####
    if all(None not in y for y in predictions.values()):
      supported[ratio] = predictions
    ####
  ####
  old = controls(p)
  admitted = list(supported)
  both = [k for k in admitted if all(None not in v for v in old[k].values())]
  results = {
    'schema': 'sonic-face-comparison-v1', 'production_claim_allowed': False,
    'protocol_sha256': saved['controls_sha256'], 'guide_sha256': saved['guide_sha256'],
    'source_sha256': p['source_pdf_sha256'], 'control_predictions_sha256': sha256(spacing.PREDICTIONS.read_bytes()).hexdigest(),
    'solver_outputs': {path.name: sha256(text.encode()).hexdigest() for path, text in files.items()},
    'matched_settings': len(matched), 'scored_ratios': admitted, 'shared_ratios': both,
    'unresolved_ratios': [r for r in matched if r not in admitted],
  }
  if targets is not None:
    if set(matched) != set(targets):
      raise ValueError('Different experimental pressure labels')
    ####
    tag = 'radial-'+str(plan['atlas']['field_rings'])
    results.update(direct=metrics(supported, tag, admitted, targets), shared_direct=metrics(supported, tag, both, targets),
                   shared_control=metrics(old, (p['primary_grid'], p['primary_drop']), both, targets))
  ####
  return results
####


def build(spec):
  jobs = list(groups(spec))
  workers = max(1, min(6, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    return assemble(spec, jobs, map(evaluate, jobs))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(spec, jobs, pool.map(evaluate, jobs))
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Repeat pressure and geometry calculations without writing')
  parser.add_argument('--pdf', type=Path, help='Use the registered source to recompute aggregate early-period scores')
  args = parser.parse_args()
  if not args.check and not args.pdf:
    parser.error('Use --pdf to refresh the results or --check for verification without the source paper')
  ####
  spec = specifications()
  targets = spacing._extract(args.pdf, spec[1]) if args.pdf else None
  files = build(spec)
  result = score(spec, files, targets)
  if args.check:
    saved = json.loads(RESULTS.read_bytes())
    if any(saved.get(k) != v for k, v in result.items()) or (targets and result != saved):
      raise ValueError('Stale sonic inlet study or scores')
    ####
    for path, text in files.items():
      if text != path.read_text(encoding='utf-8'):
        raise ValueError('Stale direct inlet calculation at '+path.name)
      ####
    ####
  else:
    for path, text in files.items():
      path.write_text(text, encoding='utf-8', newline='\n')
    ####
    RESULTS.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n', encoding='utf-8')
  ####
  print('Verified sonic inlet study and scores.' if targets else 'Verified sonic inlet study. Use --pdf to recompute scores.')
####


if __name__ == '__main__':
  main()
####
