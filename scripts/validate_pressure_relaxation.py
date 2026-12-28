"""Compare fixed radial velocity relaxation settings against the same off-axis pressure traverses."""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256
import json
from math import isclose, isfinite, sqrt
import os
from pathlib import Path
from statistics import median

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.products.plume_concentration import concentration_regions
from scripts import coverage_mixed as mixed, mixed_trials as trials, validate_radial_pressure as radial
from scripts.coverage_adjustment import audited_parts
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.digitize_nasa_tm_84521_series import _save

BASE = radial.BASE.with_name('relaxation_tm84521_v1')
PROTOCOL = BASE/'protocol.json'
STUDY = BASE/'comparison.json'
TABLE = BASE/'trials.csv'
SCORES = BASE/'scores.csv'
SUMMARY = BASE/'paired.csv'
POSITIVE = BASE/'positive_rates.csv'
VIEW = COVERAGE/'relaxation.html'
TEMPLATE = Path(__file__).with_name('coverage_relaxation.html')
STYLES = TEMPLATE.with_name('coverage_pressure_controls.css')


def specification():
  raw = PROTOCOL.read_bytes()
  p = json.loads(raw)
  parent = radial.specification()
  if (p['schema'] != 'relaxation-tm-84521-v1' or p['production_claim_allowed'] is not False
      or p['parent_sha256'] != parent[-1]
      or p['observations_sha256'] != sha256((radial.BASE/'observations.json').read_bytes()).hexdigest()
      or p['reference'] != .25 or p['rates'] != [0., .125, .25, .5]
      or p['rings'] != [32, 64] or p['contraction'] != 1):
    raise ValueError('Changed relaxation controls')
  ####
  return dict(p, digest=sha256(raw).hexdigest()), parent
####


def jobs(spec):
  """Use exactly the two original grids for each pressure setting, with no reclassification."""
  p, parent = spec
  for group in radial.groups(parent):
    survey, source, _, plan = group
    inputs = dict(radial.axis.candidates(group))
    for rings in p['rings']:
      label = f'radial-{rings}'
      original = inputs[label]
      if (original.march.radial_relaxation != p['reference'] or original.march.rings != rings
          or plan['controls']['radial_relaxation'] != p['reference']
          or original.mixing.core_radius_exponent != p['contraction']):
        raise ValueError('Unmatched parent pressure calculation')
      ####
      for rate in p['rates']:
        raw = original.model_dump()
        raw['march']['radial_relaxation'] = float(rate)
        cfg = type(original).model_validate(raw)
        if cfg.model_dump() != raw:
          raise ValueError('The relaxation test cannot change other settings')
        ####
        controls = dict(plan['controls'], radial_relaxation=rate)
        yield survey, source, label, cfg, dict(plan, controls=controls), parent[0]
      ####
    ####
  ####
####


def compute(job):
  """Recompute both the stationary domain and the downstream calculation at each rate."""
  survey, source, label, cfg, plan, parent = job
  record, core = trials.pressure(cfg, plan)
  row = mixed.pressure_row(source, label, cfg, record, plan)
  result = dict(row=row, rate=cfg.march.radial_relaxation, dimensions=None, profiles=[])
  if core is None or core.route != 'train' or record.get('caution'):
    return result
  ####
  flow = _couple(cfg, core)
  error, _ = audited_parts(flow)
  d = core.source.diameter_m
  if (not 0. <= error <= plan['controls']['flux_limit'] or not flow.shock_end_m or not flow.end_m
      or not isclose(d, 1., rel_tol=1.e-12) or flow.completed_cells != row['completed_cycles']
      or not isclose(flow.shock_end_m, row['still_decay_m'], rel_tol=1.e-6)):
    raise ValueError('Unclosed pressure history at '+cfg.case_id)
  ####
  ten, = concentration_regions(flow, (.1,))
  width = mixed.gas.dimensions(flow.sections).maximum_diameter_m
  result['dimensions'] = dict(decay_D=flow.shock_end_m/d, whole_D=flow.end_m/d, width_D=width/d,
                              ten_D=ten.last_arc_m/d, ten_width_D=ten.maximum_diameter_m/d, flux_bound=error)
  for obs in survey['curves']:
    path = radial._domain(survey, obs, parent)
    result['profiles'].append(radial._profile(flow, path, False))
  ####
  return result
####


MEASURES = ('decay_D', 'ten_D', 'ten_width_D', 'whole_D', 'width_D')
PRESSURE = ('rms', 'early_rms', 'late_rms', 'early_observed_sd', 'early_modeled_sd',
            'late_observed_sd', 'late_modeled_sd')


def _check(job, result):
  survey, source, label, cfg, plan, parent = job
  row, sizes = result['row'], result['dimensions']
  usable = row['stop'] == trials.DECAY and row['caution'] is False
  if (row['source_id'] != source.case_id or row['trial'] != label or row['production_allowed'] != 'no'
      or row['input_sha256'] != canonical_digest(cfg) or row['rings'] != cfg.march.rings
      or result['rate'] != cfg.march.radial_relaxation or result['rate'] != plan['controls']['radial_relaxation']
      or (sizes is not None) != usable or len(result['profiles']) != (len(survey['curves']) if usable else 0)):
    raise ValueError('Mismatched relaxation trial or incomplete gas field')
  ####
  if not usable:
    return []
  ####
  if (not all(isfinite(sizes[k]) and sizes[k] > 0. for k in MEASURES)
      or not isclose(sizes['decay_D'], row['still_decay_m'], rel_tol=1.e-6)
      or not 0. <= sizes['flux_bound'] <= plan['controls']['flux_limit']
      or sizes['ten_D'] > sizes['whole_D'] or sizes['ten_width_D'] > sizes['width_D']
      or sizes['decay_D'] > sizes['whole_D'] or row['completed_cycles'] < cfg.march.persistence_cells):
    raise ValueError('Invalid plume dimensions or pressure endpoint')
  ####
  scores = []
  for obs, field in zip(survey['curves'], result['profiles'], strict=True):
    path = radial._domain(survey, obs, parent)
    scores.append(dict(y_D=path['y_D'], page=path['page'], **radial.score(path, field, parent)))
  ####
  return scores
####


def _range(values):
  return [min(values), median(values), max(values)] if values else [None]*3
####


def _summary(launches, n, rate, reference, *, cohort='paired'):
  """Sizes are paired by launch. Pressure profiles have equal weight, irrespective of length."""
  prior = next(i for i, t in enumerate(launches[0]['runs']) if t['rings'] == n and t['rate'] == reference)
  current = next(i for i, t in enumerate(launches[0]['runs']) if t['rings'] == n and t['rate'] == rate)
  controls = [entry['runs'][prior] for entry in launches if entry[cohort]]
  rows = [entry['runs'][current] for entry in launches if entry[cohort]]
  matched = list(zip(rows, controls, strict=True))
  measures = {'cycles': [r['cycles'] for r in rows],
              'cycle_change': [v['cycles']-old['cycles'] for v, old in matched]}
  for key in MEASURES:
    measures[key] = [r['sizes'][key] for r in rows]
    measures['relative_'+key.removesuffix('_D')+'_change'] = [
      v['sizes'][key]/old['sizes'][key]-1. for v, old in matched]
  ####
  errors = [r for v in rows for r in v['scores']]
  result: dict[str, int | float | str | None] = dict(
    rings=n, relaxation=rate, launches=len(rows), profiles=len(errors),
    columns=sum(e['columns'] for e in errors), production_allowed='no')
  for name, values in measures.items():
    low, middle, high = _range(values)
    result.update({name+'_min': low, name+'_median': middle, name+'_max': high})
  ####
  for name in PRESSURE:
    result[name] = sqrt(sum(r[name]**2 for r in errors)/len(errors)) if errors else None
  ####
  return result
####


def _admitted(status, runs):
  return status == 'conditional' and all(r['sizes'] is not None for r in runs)
####


def _compare(spec, cases, results, parent_rows):
  p, parent = spec
  measures, scores = [], []
  grouped = {}
  for job, result in zip(cases, results, strict=True):
    survey, source, label, cfg, _, _ = job
    row = result['row']
    errors = _check(job, result)
    m, beta = radial._key(survey)
    n, rate = row['rings'], result['rate']
    first = parent_rows[m, beta, label]
    if rate == p['reference'] and any(first[k] != (str(v) if v is not None else '') for k, v in row.items()):
      raise ValueError('Reference relaxation disagrees with the original survey at '+cfg.case_id)
    ####
    case = grouped.setdefault(source.case_id, dict(source=source.case_id, design_mach=m, beta=beta,
                              parent_status=first['status'], measured=[], runs=[]))
    if first['status'] != case['parent_status']:
      raise ValueError('Inconsistent parent release')
    ####
    if not case['measured']:
      case['measured'] = [radial._domain(survey, curve, parent[0]) for curve in survey['curves']]
    ####
    sizes = result['dimensions']
    case['runs'].append(dict(rings=n, rate=rate, input_sha256=row['input_sha256'], stop=row['stop'],
                             reason=row['reason'], caution=row['caution'], cycles=row['completed_cycles'],
                             sizes=sizes, scores=errors, profiles=result['profiles']))
    measures.append(dict(design_mach=m, beta=beta, parent_status=first['status'], relaxation=rate, **row,
                         **{k: sizes[k] if sizes else None for k in (*MEASURES, 'flux_bound')}))
    for err in errors:
      scores.append(dict(source_id=source.case_id, design_mach=m, beta=beta, rings=n, relaxation=rate,
                         input_sha256=row['input_sha256'], production_allowed='no', **err))
    ####
  ####
  expected = [(n, v) for n in p['rings'] for v in p['rates']]
  for launch in grouped.values():
    if [(r['rings'], r['rate']) for r in launch['runs']] != expected:
      raise ValueError('Incomplete relaxation and resolution study')
    ####
    launch['paired'] = _admitted(launch['parent_status'], launch['runs'])
    # Preserve the planned comparison and add a separate, post hoc
    # comparison. Both grids still have to qualify at all three rates.
    positive = [r for r in launch['runs'] if r['rate'] > 0.]
    launch['positive_rates_paired'] = _admitted(launch['parent_status'], positive)
  ####
  for table in (measures, scores):
    for record in table:
      record['paired'] = grouped[record['source_id']]['paired']
    ####
  ####
  launches = list(grouped.values())
  summary = [_summary(launches, n, rate, p['reference']) for n, rate in expected]
  supplemental = [_summary(launches, n, rate, p['reference'], cohort='positive_rates_paired')
                  for n, rate in expected if rate > 0.]
  return launches, {TABLE: measures, SCORES: scores, SUMMARY: summary, POSITIVE: supplemental}
####


def render(data):
  page = TEMPLATE.read_text(encoding='utf-8').replace('/* PRESSURE_CONTROLS */', STYLES.read_text(encoding='utf-8'))
  payload = json.dumps(data, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
  return page.replace('/* RELAXATION_DATA */', payload)
####


def assemble(spec, cases, results):
  if len(cases) != 200 or cases != list(jobs(spec)):
    raise ValueError('Missing or altered relaxation settings')
  ####
  with radial.TABLE.open(encoding='utf-8') as f:
    earlier = {(float(q['design_mach']), float(q['beta']), q['trial']): q for q in csv.DictReader(f)}
  ####
  launches, tables = _compare(spec, cases, results, earlier)
  if (len(earlier) != 250 or len(launches) != 25 or sum(len(r['measured']) for r in launches) != 29
      or len({r['input_sha256'] for r in tables[TABLE]}) != 200):
    raise ValueError('Changed launch or profile coverage')
  ####
  files = {f: csv_text(_round(rows)) for f, rows in tables.items()}
  study = dict(protocol_sha256=spec[0]['digest'], parent_sha256=sha256(radial.TABLE.read_bytes()).hexdigest(),
               production_claim_allowed=False, reference=spec[0]['reference'],
               sha256={p.name: sha256(data.encode()).hexdigest() for p, data in files.items()},
               stops=Counter(r['stop'] for r in tables[TABLE]), launches=launches, summary=tables[SUMMARY],
               positive_rates=tables[POSITIVE])
  files[STUDY] = json.dumps(_round(study), allow_nan=False, separators=(',', ':'))+'\n'
  files[VIEW] = render(json.loads(files[STUDY]))
  return files
####


def build():
  spec = specification()
  cases = list(jobs(spec))
  workers = min(6, max(1, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    return assemble(spec, cases, map(compute, cases))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(spec, cases, pool.map(compute, cases))
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for file, data in build().items():
    _save(file, data, args.check)
    print('Checked', file.name)
  ####
####


if __name__ == '__main__':
  main()
####
