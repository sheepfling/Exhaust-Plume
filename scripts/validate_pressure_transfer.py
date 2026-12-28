"""Does carrying part of the pressure force into mixed gas help at the actual probe radii?"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.models.plume.pressure_transfer import transport
from scripts import validate_radial_pressure as reference
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text


BASE = reference.BASE.parent/'transport_tm84521_v1'
PROTOCOL = BASE/'protocol.json'
REPORT = BASE/'comparison.json'
CHECKS = BASE/'balances.csv'
SCORES = BASE/'scores.csv'
POINTS = BASE/'profiles.csv'
REGIONS = BASE/'pressure_by_region.csv'
TEMPLATE = Path(__file__).with_name('coverage_pressure_transfer.html')
VIEW = COVERAGE/'pressure_transfer.html'
METHODS = ('standard', 'ordered', 'carried')


def specification():
  data = PROTOCOL.read_bytes()
  spec = json.loads(data)
  original = reference.REPORT.read_bytes()
  if (spec['comparison_sha256'] != sha256(original).hexdigest() or spec['source'] != reference.BASE.name
      or spec['thresholds'] != [.05, .1] or spec['rings'] != [32, 16, 64] or tuple(spec['methods']) != METHODS
      or spec['core_radius_exponent'] != 1 or spec['early_drop_allowed'] or spec['production_claim_allowed']
      or spec['flux_tolerance'] != 1.e-7 or spec['stagnation_caution'] != .01):
    raise ValueError('Changed transfer controls or original pressure data')
  ####
  parent = json.loads(original)
  return spec, parent, sha256(data).hexdigest()
####


def jobs(spec):
  plan, original, _ = spec
  data = reference.specification()
  selected = [t for t in original['surveys'] if t['status'] == 'conditional']
  if len(selected) != 20 or len({t['source_id'] for t in selected}) != 16:
    raise ValueError('Missing original offset survey')
  ####
  for group in reference.groups(data):
    _, source, _, settings = group
    surveys = [t for t in selected if t['source_id'] == source.case_id]
    if not surveys:
      continue
    ####
    trials = dict(reference.axis.candidates(group))
    for rings in plan['rings']:
      case = trials[f'radial-{rings}']
      if (case.mixing.core_radius_exponent != plan['core_radius_exponent'] or case.wind_speed
          or case.profile is None or case.march.rings != rings):
        raise ValueError('Wrong resolved train for the transfer comparison')
      ####
      yield case, settings, surveys
    ####
  ####
####


def _peak(p, mach, gamma, keep, supply):
  if not np.any(keep):
    return 0.
  ####
  total = p*(1.+.5*(gamma-1.)*mach**2)**(gamma/(gamma-1.))
  return max(0., float(np.max(total[keep])/supply-1.))
####


def measures(flow, field):
  """Use the occupied rings, including both end disks of each terminal cycle."""
  native, case, s = flow.core.sections, flow.case, flow.sections
  if native is None or flow.profile is None or not flow.shock_end_m:
    raise ValueError('Incomplete reference train')
  ####
  d = flow.core.source.diameter_m
  n = len(native.x_m)
  if field is None:
    edges = native.outer_radius_m*s.core_scale[:n, None]
    shape, layer, audit = s, flow.profile, flow.audit
    pressure = np.full_like(layer.temperature_K, case.ambient_pressure_Pa)
  else:
    edges = field.core_edges_m
    shape, layer, audit = field, field.layer, field.audit
    pressure = field.layer.pressure_Pa
  ####
  start = flow.core.cells[-case.march.persistence_cells].start_station
  core = np.diff(edges, axis=1, prepend=0.) > 0.
  wet = np.diff(layer.outer_radius_m, axis=1, prepend=shape.core_radius_m[:, None]) > 0.
  gas, air, f = case.gas, case.ambient_gas, layer.exhaust_fraction
  cp = gas.specific_heat_pressure_JpkgK*f+air.specific_heat_pressure_JpkgK*(1.-f)
  r = gas.specific_gas_constant_JpkgK*f+air.specific_gas_constant_JpkgK*(1.-f)
  pa = case.ambient_pressure_Pa
  supply = case.total_pressure_Pa
  primary = _peak(native.static_pressure_Pa, native.mach, gas.gamma, core, supply)
  mixed = _peak(pressure, layer.mach, cp/(cp-r), wet, supply)
  core_peak = float(np.max(np.abs(native.static_pressure_Pa[start:][core[start:]]/pa-1.), initial=0.))
  last = float(np.max(np.abs(pressure[start:n][wet[start:n]]/pa-1.), initial=0.))
  original = np.abs(pressure[wet]/pa-1.)
  ok = max(last, core_peak) <= case.march.pressure_tolerance
  return dict(**asdict(audit), local_stagnation_excess=max(primary, mixed), layer_stagnation_excess=mixed,
              weak_core_peak=core_peak, weak_layer_peak=last, peak_layer_departure=float(np.max(original, initial=0.)),
              terminal_pressure_pass=ok, parent_cycles=flow.completed_cells, path_to_parent_end_D=flow.shock_end_m/d,
              peak_core_shift_D=float(np.max(np.abs(shape.core_radius_m-s.core_radius_m)))/d,
              peak_rim_shift_D=float(np.max(np.abs(shape.radius_m-s.radius_m)))/d,
              maximum_core_diameter_D=float(2.*np.max(shape.core_radius_m)/d),
              maximum_train_diameter_D=float(2.*np.max(shape.radius_m[:n])/d))
####


def compare(case, core, surveys):
  flow = _couple(case, core)
  if not flow.shock_end_m or flow.core.route != 'train' or flow.completed_cells != len(core.cells):
    raise ValueError('Unresolved parent pressure solution')
  ####
  rows = []
  for method in METHODS:
    field = None if method == 'standard' else transport(flow, method)
    checks = measures(flow, field)
    profiles = []
    for trace in surveys:
      path = trace['observed']
      result = reference._profile(flow, path, True, transfer=field)
      reference._check_profile(path, result, True)
      if method == 'standard' and case.march.rings == 32:
        parent = trace['predictions'][0]
        if canonical_digest(case) != parent['input_sha256'] or _round(result) != parent['profile']:
          raise ValueError('Pressure control does not reproduce the original observations and geometry')
        ####
      ####
      profiles.append(result)
    ####
    rows.append(dict(method=method, checks=checks, profiles=profiles))
  ####
  return dict(input_sha256=canonical_digest(case), source_id=surveys[0]['source_id'], rings=case.march.rings, controls=rows)
####


def evaluate(job):
  case, settings, surveys = job
  row, core = reference.trials.pressure(case, settings)
  if core is None or row.get('caution'):
    raise ValueError('Missing source train or stagnation pressure warning at the original inlet')
  ####
  return compare(case, core, surveys)
####


def _scores(plan, surveys):
  results = []
  for i, name in enumerate(METHODS):
    by_nozzle = {}
    for m in (1., 1.5, 2.):
      traces = [t for t in surveys if t['design_mach'] == m]
      by_nozzle[f'M{m:g}'] = reference._summary(traces, i, plan['thresholds'])
    ####
    fixed = [(t['observed'], dict(t['predictions'][i]['profile'], region=t['predictions'][0]['profile']['region']))
             for t in surveys]
    results.append(dict(method=name, all=reference._summary(surveys, i, plan['thresholds']), by_nozzle=by_nozzle,
                        fixed=reference._by_region(fixed, plan['thresholds'])))
  ####
  return results
####


def _decision(scores, checks):
  """Any refusal, disagreement or loss by family withholds preference."""
  passed = []
  for name in METHODS[1:]:
    comparisons = []
    for rows in scores.values():
      target = next(r for r in rows if r['method'] == name)
      others = [r for r in rows if r['method'] != name]
      local = all(target['all'][k] < r['all'][k] for r in others for k in ('rms', 'contrast_rms'))
      nozzle = all(v['rms'] <= rows[0]['by_nozzle'][key]['rms'] for key, v in target['by_nozzle'].items())
      comparisons.append(local and nozzle)
    ####
    if all(comparisons) and all(row['numerical_pass'] for row in checks if row['method'] in ('standard', name)):
      passed.append(name)
    ####
  ####
  return passed
####

def _validate(case, surveys, batch):
  if (batch.get('source_id') != surveys[0]['source_id'] or batch.get('rings') != case.march.rings
      or batch.get('input_sha256') != canonical_digest(case) or tuple(q['method'] for q in batch['controls']) != METHODS):
    raise ValueError('Missing or reordered transfer trial')
  ####
  initial = batch['controls'][0]['checks']
  for row in batch['controls']:
    m = row['checks']
    if (m['parent_cycles'] != initial['parent_cycles'] or m['path_to_parent_end_D'] != initial['path_to_parent_end_D']
        or m['parent_cycles'] < case.march.persistence_cells or m['path_to_parent_end_D'] <= 0.
        or len(row['profiles']) != len(surveys) or not all(isfinite(v) and v >= 0. for v in m.values())
        or m['terminal_pressure_pass'] != (max(m['weak_core_peak'], m['weak_layer_peak']) <= case.march.pressure_tolerance)
        or m['peak_layer_departure'] < m['weak_layer_peak'] or m['local_stagnation_excess'] < m['layer_stagnation_excess']
        or (row['method'] != 'carried' and m['peak_layer_departure'] != 0.)):
      raise ValueError('Invalid transfer checks')
    ####
    for trace, profile in zip(surveys, row['profiles'], strict=True):
      reference._check_profile(trace['observed'], profile, True)
      if row['method'] == 'standard' and case.march.rings == 32 and _round(profile) != trace['predictions'][0]['profile']:
        raise ValueError('Changed reference curve')
      ####
    ####
  ####
####


def _tables(plan, case, surveys, run, tables):
  _validate(case, surveys, run)
  identity = dict(source_id=run['source_id'], design_mach=surveys[0]['design_mach'], beta=surveys[0]['beta'],
                  rings=case.march.rings, input_sha256=run['input_sha256'])
  for result in run['controls']:
    m = result['checks']
    if max(m[k] for k in ('mass', 'momentum', 'energy', 'exhaust')) > plan['flux_tolerance']:
      raise ValueError('Transfer cannot be scored with an open balance')
    ####
    passed = m['terminal_pressure_pass'] and m['local_stagnation_excess'] <= plan['stagnation_caution']
    tables[CHECKS].append(dict(**identity, method=result['method'], **m, numerical_pass=passed, production_allowed='no'))
  ####
  traces = []
  for i, t in enumerate(surveys):
    path = t['observed']
    trace = dict(**identity, y_D=t['y_D'], page=t['page'], observed=path, predictions=[])
    original = run['controls'][0]['profiles'][i]
    for result in run['controls']:
      method, profile = result['method'], result['profiles'][i]
      score = reference.score(path, profile, plan)
      trial = dict(**identity, y_D=t['y_D'], page=t['page'], method=method)
      tables[SCORES].append(dict(**trial, **score, production_allowed='no'))
      for j, x in enumerate(path['x_D']):
        values = {k: v[j] for k, v in profile.items()}
        tables[POINTS].append(dict(**trial, x_D=x, observed_p_over_pa=path['p_over_pa'][j],
                                   observed_axis_p_over_pa=path['center_p_over_pa'][j], standard_region=original['region'][j],
                                   **values, production_allowed='no'))
      ####
      trace['predictions'].append(dict(method=method, profile=profile, errors=score))
    ####
    traces.append(trace)
  ####
  return traces
####


def assemble(spec, configs, runs):
  plan, parent, digest = spec
  tables = {p: [] for p in (CHECKS, SCORES, POINTS, REGIONS)}
  groups = {n: [] for n in plan['rings']}
  for (case, _, surveys), batch in zip(configs, runs, strict=True):
    groups[case.march.rings].extend(_tables(plan, case, surveys, batch, tables))
  ####
  expected = Counter((t['source_id'], t['page'], t['y_D']) for t in parent['surveys'] if t['status'] == 'conditional')
  metrics = {}
  for rings, rows in groups.items():
    if Counter((t['source_id'], t['page'], t['y_D']) for t in rows) != expected:
      raise ValueError('Incomplete material transfer survey')
    ####
    metrics[rings] = _scores(plan, rows)
    for result in metrics[rings]:
      for group, attribution in (('standard', result['fixed']), ('local', result['all']['regions'])):
        tables[REGIONS].extend(dict(rings=rings, method=result['method'], classify_by=group, **r, production_allowed='no')
                               for r in attribution)
      ####
    ####
  ####
  if len(tables[CHECKS]) != 144 or len(tables[SCORES]) != 180 or len(tables[POINTS]) != 9*2396:
    raise ValueError('Unexpected counts in material transfer comparison')
  ####
  files = {p: csv_text(_round(rows)) for p, rows in tables.items()}
  result = dict(protocol_sha256=digest, sha256={p.name: sha256(v.encode()).hexdigest() for p, v in files.items()},
                preferred=_decision(metrics, tables[CHECKS]), production_claim_allowed=False, metrics=metrics,
                checks=tables[CHECKS], surveys=groups)
  files[REPORT] = json.dumps(_round(result), separators=(',', ':'), allow_nan=False)+'\n'
  files[VIEW] = render(json.loads(files[REPORT]))
  return files
####


def render(result):
  template = TEMPLATE.read_text(encoding='utf-8')
  key = '/* PRESSURE_TRANSFER */'
  if template.count(key) != 1:
    raise ValueError('Missing pressure data slot')
  ####
  data = json.dumps(result, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
  return template.replace(key, data)
####


def build():
  spec = specification()
  configs = list(jobs(spec))
  workers = int(os.environ.get('PLUME_STUDY_WORKERS', '1'))
  if workers > 1:
    with ProcessPoolExecutor(max_workers=workers) as pool:
      return assemble(spec, configs, pool.map(evaluate, configs))
    ####
  ####
  return assemble(spec, configs, map(evaluate, configs))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, text in build().items():
    if args.check:
      if not path.is_file() or path.read_bytes() != text.encode():
        raise SystemExit(f'Stale material transfer result in {path}')
      ####
    else:
      path.write_text(text, encoding='utf-8')
    ####
  ####
####


if __name__ == '__main__':
  main()
####
