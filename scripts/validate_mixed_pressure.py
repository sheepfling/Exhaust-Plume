"""Compare the modeled centerline to the twenty normalized NASA TM-84521 traces.

The measured profiles test the strength and spacing of the pressure peaks.
Late-cycle extinction, dilution and wind paths have no measured target here.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from math import isclose, sqrt
import os

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.models.plume.full_source import FullPlumeCase, RadialMixing, discharge
from scripts import coverage_mixed as mixed, mixed_trials as trials, validate_core_shrinkage as ref
from scripts.coverage_full import _round
from scripts.coverage_matrix import csv_text
from scripts.coverage_resolution import LEVELS, TRIALS

BASE = ref.BASE.parent/'mixed_tm84521_v1'
PROTOCOL = BASE/'protocol.json'
REPORT = BASE/'comparison.json'
TABLE = BASE/'trials.csv'
SCORES = BASE/'scores.csv'
SIZES = BASE/'sizes.csv'


def specification():
  data = PROTOCOL.read_bytes()
  p = json.loads(data)
  for file, digest in p['sha256'].items():
    if sha256((BASE.parent/file).read_bytes()).hexdigest() != digest:
      raise ValueError('Changed parent for '+file)
    ####
  ####
  plan = trials.protocol()
  parent = ref.protocol()
  if (p['exponents'] != parent['core_radius_exponents']
      or p['iteration_limit'] != json.loads((BASE.parent/'sonic_face_v1/continuation.json').read_bytes())['iteration_limit']):
    raise ValueError('Inconsistent contraction or iteration control')
  ####
  plan['controls']['iteration_limit'] = p['iteration_limit']
  plan['digest'] = sha256(data).hexdigest()
  return p, parent, plan
####


def groups(spec):
  p = spec[0]
  marks = ref._measurements()
  if Counter(q['design_mach'] for q in marks) != {v['mach']: v['settings'] for v in p['series']}:
    raise ValueError('Incorrect number of matched nozzle surveys')
  ####
  yield from launches(spec, marks)
####


def launches(spec, marks):
  """Use identical pressure launches on and off the nozzle axis."""
  p, parent, plan = spec
  shared = ref.pressure.protocol()
  for obs in marks:
    m, beta = obs['design_mach'], obs['beta']
    # Use the parent survey's stagnation ratio and its dimensional scale. Only
    # the converging exit needs a different geometry from screen_case.
    settings = dict(shared, mach=m if m > 1. else 2., radial_grids=[64], primary_grid=64, max_steps=p['max_steps'])
    standard = ref.pressure.screen_case(beta, settings)
    if m == 1.:
      standard = standard.with_nozzle(area_ratio=1., exit_diameter_m=shared['diameter_scale_m'])
    ####
    scale = max(1, round(sqrt(m*m-1.)))
    source = standard.with_mixed_start(float(scale), .5*scale)
    raw = source.model_dump()
    raw.update(case_id=f'tm-84521-mixed-M{m:g}-beta{beta:.2f}', profile=RadialMixing().model_dump(),
               unresolved_envelope=False)
    raw['march'].update(max_iterations=p['iteration_limit'], max_cells=p['max_cells'])
    cfg = FullPlumeCase.model_validate(raw)
    exit_state = discharge(cfg)
    if (not isclose(exit_state.mach, m, rel_tol=1.e-9) or not isclose(exit_state.diameter_m, 1., rel_tol=1.e-12)
        or cfg.verification_rings or cfg.wind_speed or cfg.march.cfl != parent['settings']['cfl']
        or cfg.mixing.core_radius_exponent != parent['control']
        or bool(getattr(cfg.march, 'sonic_inlet', False)) != (m == 1.)):
      raise ValueError('Unmatched survey launch at '+cfg.case_id)
    ####
    yield obs, cfg, scale, plan
  ####
####


def candidates(group):
  _, source, scale, plan = group
  return trials.cases(source, plan['atlas'], scale)
####


def compute(group, label, config, spec):
  """Keep the pressure history fixed across contraction choices."""
  obs, source, _, plan = group
  record, core = trials.pressure(config, plan)
  row = mixed.pressure_row(source, label, config, record, plan)
  result = dict(row=row, axes=[], mix=[])
  if core is None or core.route != 'train' or record.get('caution'):
    return result
  ####
  x = ref._domain(obs)[0]
  diameter = core.source.diameter_m
  for exponent in spec[0]['exponents']:
    case = ref._variant(config, exponent)
    flow = _couple(case, core)
    axis = ref._axis(flow, x, diameter)
    if not axis['coupled_flux_error_bound'] <= plan['controls']['flux_limit']:
      raise ValueError('Unclosed survey profile')
    ####
    result['axes'].append(axis)
    if label == 'radial-'+str(plan['atlas']['field_rings']):
      data = mixed._field(case, core, 'pressure', None, source.case_id, plan['controls'])
      if (data['status'] != 'conditional' or data['row']['source_digest_sha256'] != canonical_digest(case)
          or data['row']['shock_end_m'] != _round(flow.shock_end_m)):
        raise ValueError('Changed primary contraction field')
      ####
      result['mix'].append(dict(exponent=exponent, checks=data['checks'], input_sha256=canonical_digest(case)))
    ####
  ####
  return result
####


def evaluate(group):
  spec = specification()
  if group[3]['digest'] != spec[2]['digest']:
    raise ValueError('Inconsistent mixed study')
  ####
  return {label: compute(group, label, cfg, spec) for label, cfg in candidates(group)}
####



def _sizes(case, source, mix, spec, common):
  p, _, plan = spec
  if [item['exponent'] for item in mix] != p['exponents']:
    raise ValueError('Missing primary size comparison')
  ####
  for variant in mix:
    config = ref._variant(case, variant['exponent'])
    if canonical_digest(config) != variant['input_sha256']:
      raise ValueError('Changed pressure mapping')
    ####
    for check, (_, nodes, stations) in zip(variant['checks'], TRIALS[-3:], strict=True):
      if (check['nodes'] != nodes or check['stations'] != stations
          or not 0. <= check['flux_bound'] <= plan['controls']['flux_limit']):
        raise ValueError('Incorrect coupled resolution')
      ####
      for level, sizes in zip(LEVELS, check['sizes'], strict=True):
        path, width, volume = sizes
        if not min(path, width, volume) > 0.:
          raise ValueError('Unresolved mixed survey dimensions')
        ####
        # Every reference diameter is exactly one metre up to float roundoff.
        yield dict(common, source_id=source.case_id, input_sha256=variant['input_sha256'],
                   exponent=float(variant['exponent']), minimum_exhaust_fraction=level, nodes=nodes, stations=stations,
                   primary=nodes == plan['controls']['nodes'], length_D=path, width_D=width, volume_D3=volume,
                   flux_error_bound=check['flux_bound'], production_allowed='no')
      ####
    ####
  ####
####


def _survey(spec, group, run, earlier, tables) -> dict:
  p, _, plan = spec
  obs, source, _, _ = group
  x, measured, mask = ref._domain(obs)
  peaks = [v['x_over_d'] for v in ref.pressure._features(obs['extrema'], .5, x[-1])['peaks']]
  identity = {k: obs[k] for k in ('design_mach', 'beta', 'pdf_page')}
  if (any(earlier[k] != v for k, v in identity.items()) or earlier['x_over_d'] != _round(x.tolist())
      or earlier['p_over_pa'] != _round(measured.tolist()) or earlier['eligible'] != mask.tolist()
      or earlier['peaks_D'] != _round(peaks)):
    raise ValueError('Changed measured pressure columns')
  ####
  cases = dict(candidates(group))
  labels = [r['row']['trial'] for r in run.values()]
  if list(cases) != labels or list(run) != labels:
    raise ValueError('Wrong sensitivity controls')
  ####
  status = mixed.admitted({k: value['row'] for k, value in run.items()}, plan['atlas'])
  admitted = status == 'conditional'
  main = 'radial-'+str(plan['atlas']['field_rings'])
  predictions = []
  for label, data in run.items():
    config = cases[label]
    trial = data['row']
    if (trial['source_id'] != source.case_id or canonical_digest(config) != trial['input_sha256']
        or not isclose(trial['exit_to_ambient'], earlier['pe_over_pa'], rel_tol=1.e-6)
        or trial['rings'] != config.march.rings or trial['production_allowed'] != 'no'):
      raise ValueError('Unmatched inlet control')
    ####
    tables[TABLE].append(dict(identity, status=status, **trial))
    if not admitted:
      continue
    ####
    axes = data['axes']
    if ([axis['exponent'] for axis in axes] != p['exponents'] or bool(data['mix']) != (label == main)
        or any(len(axis['p_over_pa']) != len(x) or min(axis['p_over_pa']) <= 0.
               or axis['coupled_flux_error_bound'] > plan['controls']['flux_limit'] for axis in axes)
        or _round(axes[0]['decay_D']) != trial['still_decay_m']):
      raise ValueError('Incomplete contraction comparison')
    ####
    if label == main:
      tables[SIZES].extend(_sizes(config, source, data['mix'], spec, identity))
    ####
    # The upstream scorer uses these two metadata fields for the older march.
    # Use the actual mixed-flow trial label on export.
    meta = dict(identity, rings=trial['rings'], cells=trial['completed_cycles'], step_divisor=None, log_density_drop=None)
    values = list(ref._pressure_scores(meta, axes, measured, mask, peaks))
    for row, axis in zip(values, axes, strict=True):
      del row['step_divisor'], row['log_density_drop']
      row.update(trial=label, primary=label == main, input_sha256=canonical_digest(ref._variant(config, row['exponent'])))
      tables[SCORES].append({k: v for k, v in row.items() if k != 'spacing_error_D'})
      if label == main:
        predictions.append(dict(row, p_over_pa=axis['p_over_pa'], peaks_D=axis['peaks_D']))
      ####
    ####
  ####
  for row in predictions:
    sim = [v for v in tables[SCORES] if (v['design_mach'], v['beta'], v['exponent']) ==
           (obs['design_mach'], obs['beta'], row['exponent'])]
    if len(sim) != len(labels):
      raise ValueError('Incomplete pressure sensitivity')
    ####
    for key in ('decay_D', 'rms', 'all_rms', 'spacing_rms_D', 'first_peak_D'):
      numbers = [v[key] for v in sim if v[key] is not None]
      row[key+'_range'] = [min(numbers), max(numbers)] if numbers else None
      row[key+'_trials'] = len(numbers)
    ####
  ####
  return dict(identity, status=status, admitted=admitted, previous=earlier['admitted'],
              source=source.model_dump(mode='json'), primary=predictions,
              decayed=sum(v['row']['stop'] == trials.DECAY for v in run.values()))
####


def assemble(spec, jobs, batches):
  p, parent, plan = spec
  previous = json.loads(ref.RESULT.read_bytes())['surveys']
  tables = {TABLE: [], SCORES: [], SIZES: []}
  records = [_survey(spec, group, batch, prior, tables)
             for group, batch, prior in zip(jobs, batches, previous, strict=True)]
  if len({row['input_sha256'] for row in tables[TABLE]}) != 10*len(previous):
    raise ValueError('Missing or repeated pressure calculation')
  ####
  same = [(v, u) for v, u in zip(records, previous, strict=True) if v['admitted'] and u['admitted']]
  sets = dict(all=records, common=[q[0] for q in same], earlier_common=[q[1] for q in same],
              newly_supported=[q for q in records if not q['previous']])
  sets.update({'M'+format(m, 'g'): [r for r in records if r['design_mach'] == m]
               for m in sorted({row['design_mach'] for row in records})})
  metrics = {k: ref._pressure_summary(parent, rows) for k, rows in sets.items()}
  data = {file: csv_text(_round(rows)) for file, rows in tables.items()}
  result = dict(protocol_sha256=plan['digest'], production_claim_allowed=False,
                sha256={file.name: sha256(raw.encode()).hexdigest() for file, raw in data.items()},
                status=Counter(r['status'] for r in records), stops=Counter(r['stop'] for r in tables[TABLE]),
                pressure=_round(metrics), surveys=records)
  # Round predictions for display. Keep strict source inputs for reproducibility.
  for record in records:
    record['primary'] = _round(record['primary'])
  ####
  data[REPORT] = json.dumps(result, allow_nan=False, indent=2)+'\n'
  return data
####


def build():
  spec = specification()
  jobs = list(groups(spec))
  workers = min(6, max(1, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    return assemble(spec, jobs, map(evaluate, jobs))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(spec, jobs, pool.map(evaluate, jobs))
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Compute and verify all pressure and size tables')
  args = parser.parse_args()
  for file, content in build().items():
    if args.check:
      if content != file.read_text(encoding='utf-8'):
        raise ValueError('Stale mixed pressure comparison in '+file.name)
      ####
    else:
      file.write_text(content, encoding='utf-8')
    ####
  ####
  print('Verified mixed inlet pressure surveys and plume size comparisons.')
####


if __name__ == '__main__':
  main()
####
