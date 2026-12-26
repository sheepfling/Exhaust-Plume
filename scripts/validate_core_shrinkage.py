"""Compare alternative core contraction rates on fixed pressure solutions.

The NASA observations are local. The external spacing paper is needed
only to regenerate the aggregate spacing scores. No measured spacings
are written by this program.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from math import sqrt
import os
from pathlib import Path

import numpy as np

from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import _couple, coupled_decay_distance
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products.full_regions import axis_and_rim, sample_sr
from exhaust_plume.products.plume_cells import cell_balances
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_inventory import spatial_inventory
from scripts import digitize_nasa_tm_84521_nozzles as nozzles
from scripts import digitize_nasa_tm_84521_series as pressure
from scripts import validate_sonic_spacing as spacing
from scripts.coverage_full import FIXTURE, _round, full_cases
from scripts.coverage_matrix import COVERAGE, csv_text

BASE = nozzles.BASE
RESULT = BASE/'comparison.json'
VIEW = COVERAGE/'shrinkage.html'


def protocol():
  p = json.loads(nozzles.PROTOCOL.read_bytes())
  for key, paths in [('pressure', (pressure.BASE/'protocol.json', pressure.SOURCE)),
                     ('spacing', (spacing.PROTOCOL, spacing.PREDICTIONS))]:
    for path in paths:
      if sha256(path.read_bytes()).hexdigest() != p[key][path.stem+'_sha256']:
        raise ValueError('Changed parent input '+str(path))
      ####
    ####
  ####
  return p
####


def _grids(p):
  s = p['settings']
  return list(zip(s['rings'], s['step_divisors'], s['max_steps'], strict=True))
####


def _measurements():
  parent = [dict(design_mach=2., **r) for r in json.loads(pressure.SOURCE.read_bytes())]
  return json.loads(nozzles.SOURCE.read_bytes())+parent
####


def jobs(p):
  s = p['settings']
  for obs in _measurements():
    for grid in _grids(p):
      for drop in s['sonic_log_density_drops'] if obs['design_mach'] == 1. else (None,):
        yield 'pressure', p, obs, grid, drop
      ####
    ####
  ####
  q = json.loads(spacing.PROTOCOL.read_bytes())
  for label in zip(q['reservoir_ratios'], q['periods'], strict=True):
    for grid in _grids(p):
      for drop in s['sonic_log_density_drops']:
        yield 'spacing', p, label, grid, drop
      ####
    ####
  ####
####


def _variant(case, exponent):
  mixing = case.mixing.model_copy(update={'core_radius_exponent': float(exponent)})
  return case.model_copy(update={'mixing': mixing})
####


def _pressure_case(p, obs, grid, drop):
  s, parent = p['settings'], pressure.protocol()
  n, divisor, budget = grid
  m = obs['design_mach']
  settings = dict(parent, mach=m if m > 1 else 2., primary_grid=n, radial_grids=[n], max_steps=budget)
  for key in ('shear_coefficient', 'initial_development', 'development_diameters', 'pressure_tolerance',
              'persistence_cells', 'radial_relaxation'):
    if settings[key] != s[key]:
      raise ValueError('Inconsistent pressure controls')
    ####
  ####
  case = pressure.screen_case(obs['beta'], settings)
  if m == 1.:
    # The original constructor requires a divergent nozzle. Replace it
    # with a choked opening at the same exit diameter, then validate.
    case = case.with_nozzle(area_ratio=1., exit_diameter_m=parent['diameter_scale_m']).with_sonic_start(drop)
  ####
  march = case.march.model_copy(update={'cfl': s['cfl']/divisor})
  return case.model_copy(update={'march': march, 'unresolved_envelope': False})
####


def _domain(obs):
  lo, hi = pressure.protocol()['domain_over_d']
  x = np.array(obs['x_over_d'])
  take = (x >= lo-1.e-9) & (x <= hi+1.e-9)
  return x[take], np.array(obs['p_over_pa'])[take], np.array(obs['span_px'])[take] <= 8.
####


def _axis(flow, x, d):
  if flow.shock_end_m is None or flow.audit.maximum_error > 1.e-7 or flow.sections.arc_m[-1] < x[-1]*d:
    raise ValueError('Incomplete or nonconservative comparison field')
  ####
  pa = flow.case.ambient_pressure_Pa
  samples = [sample_sr(flow, float(loc*d), 0.) for loc in x]
  if any(r is None for r in samples):
    raise ValueError('Missing centerline owner')
  ####
  y = [r.pressure_Pa/pa for r in samples if r is not None]
  native = axis_and_rim(flow)['axis_pressure_Pa']/pa
  extrema = pressure._extrema(flow.sections.arc_m/d, native, pressure.protocol()['minimum_prominence'])
  return {
    'exponent': flow.case.mixing.core_radius_exponent, 'decay_D': flow.shock_end_m/d,
    'coupled_flux_error_bound': max(flow.audit.maximum_error, 1.e-11), 'p_over_pa': y,
    'peaks_D': [v['x_over_d'] for v in pressure._features(extrema, .5, x[-1])['peaks']],
  }
####


def _pressure(p, obs, grid, drop):
  case = _pressure_case(p, obs, grid, drop)
  source = discharge(case)
  core = solve_core(case, source)
  d = pressure.protocol()['diameter_scale_m']
  if abs(source.diameter_m/d-1.) > 1.e-12 or len(core.grids) != 1:
    raise ValueError('Expected one fixed-diameter pressure launch')
  ####
  g, = core.grids
  if g.maximum_flux_error > 1.e-7:
    raise ValueError('Nonconservative pressure march')
  ####
  last = core.cells[-1] if core.cells else None
  row = {
    'design_mach': obs['design_mach'], 'beta': obs['beta'], 'p0_over_pa': case.total_pressure_Pa/case.ambient_pressure_Pa,
    'pe_over_pa': source.pressure_Pa/case.ambient_pressure_Pa,
    'rings': g.rings, 'step_divisor': grid[1], 'log_density_drop': drop, 'stop': g.stop,
    'cells': g.cells, 'last_D': g.last_station_m/d, 'reference_decay_D': g.reference_decay_m/d if g.reference_decay_m else None,
    'last_peak_departure': last.peak_departure_ratio if last else None, 'consecutive_weak': last.weak_count if last else 0,
    'min_axial_mach': g.minimum_axial_mach, 'min_static_K': g.minimum_temperature_K, 'rejected_steps': g.rejected_steps,
    'max_relative_flux_error_bound': max(g.maximum_flux_error, 1.e-11),
    'max_local_stagnation_excess': max(g.sonic.maximum_local_stagnation_excess, 1.e-11) if g.sonic else None,
  }
  axes = []
  if core.route == 'train':
    if last is None or last.weak_count != case.march.persistence_cells:
      raise ValueError('Premature pressure termination')
    ####
    x, _, _ = _domain(obs)
    axes = [_axis(_couple(_variant(case, k), core), x, d) for k in p['core_radius_exponents']]
  ####
  return row, axes
####


def _periods(p, label, grid, drop):
  q = json.loads(spacing.PROTOCOL.read_bytes())
  n, divisor, budget = grid
  q.update(cfl=p['settings']['cfl']/divisor, max_steps=budget)
  case, end, row = spacing._solve((q, *label, n, drop))
  if row['max_relative_flux_error_bound'] > 1.e-7:
    raise ValueError('Nonconservative sonic march')
  ####
  periods = []
  for k in p['core_radius_exponents']:
    period = None
    if end is not None:
      period = coupled_decay_distance(_variant(case, k), n, end)/(label[1]*q['diameter_m'])
      if k == p['control'] and period != row['coupled_period_over_D']:
        raise ValueError('Inconsistent control period')
      ####
    ####
    periods.append(period)
  ####
  return dict(row, step_divisor=divisor), periods
####


def evaluate(job):
  kind, p, source, grid, drop = job
  return (_pressure if kind == 'pressure' else _periods)(p, source, grid, drop)
####


def _example_fields(flow):
  parts = spatial_inventory(flow, concentration_regions(flow)).regions
  regions = {r['part']: r for r in parts if r['part'] in ('retained', 'core', 'layer')}
  regions['ten'] = next(r for r in parts if r['part'] == 'minimum' and r['minimum'] == .1)
  cells = [r for r in parts if r['part'] == 'cell']
  checks = cell_balances(flow)
  error = max(v for c in checks for key, v in c.items() if key.startswith('relative_'))
  discrepancy = 0.
  for key in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
    core = regions['core'][key]
    discrepancy = max(discrepancy, abs(sum(c[key] for c in cells)/core-1.),
                      abs((core+regions['layer'][key])/regions['retained'][key]-1.))
  ####
  if (len(cells) != len(checks) or flow.shock_end_m is None or flow.end_m is None
      or max(discrepancy, flow.audit.maximum_error, error) > 1.e-7):
    raise ValueError('Incomplete example or failed conservation check')
  ####
  data = {
    'crosswind_mps': flow.case.wind_speed, 'exponent': flow.case.mixing.core_radius_exponent,
    'cycles': len(cells), 'decay_m': flow.shock_end_m, 'inventory_error_bound': max(discrepancy, 1.e-11),
    'cell_error_bound': max(error, 1.e-11), 'coupled_flux_error_bound': max(flow.audit.maximum_error, 1.e-11),
  }
  for name, part in regions.items():
    for key in ('end_m', 'end_drift_m', 'maximum_diameter_m', 'volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
      data[name+'_'+key] = part[key]
    ####
    data[name+'_axial_m'] = part['end_center_m'][0]
    for key, field in part['fields'].items():
      data[name+'_mean_'+key] = field[1]
    ####
  ####
  return _round(data)
####


def examples(p):
  spec = p['example']
  seed = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  case = next(c for _, _, c in full_cases(seed.march) if c.case_id == spec['case'])
  case = case.with_mixing_resolution(spec['mixing_rings'], spec['tail_stations'])
  case = case.with_concentration_edges(tuple(spec['concentrations'])).with_pressure_checks()
  core = solve_core(case, discharge(case))
  if (core.route != 'train' or max(g.maximum_flux_error for g in core.grids) > 1.e-7
      or [(g.rings, g.step_divisor, case.march.max_steps*g.budget_multiplier) for g in core.grids] != _grids(p)):
    raise ValueError('Incomplete example pressure grids')
  ####
  results = []
  for wind in spec['wind_mps']:
    fixed = case.with_conditions(crosswind_mps=(float(wind), 0.))
    for exponent in p['core_radius_exponents']:
      results.append(_example_fields(_couple(_variant(fixed, exponent), core)))
    ####
  ####
  return results
####


def _rms(errors):
  return sqrt(sum(e*e for e in errors)/len(errors)) if len(errors) else None
####


def _pressure_scores(trial, predictions, measured, mask, peaks):
  """Use one common prefix of measured intervals across all alternatives."""
  count = max(0, min([len(peaks)]+[len(a['peaks_D']) for a in predictions])-1)
  for forecast in predictions:
    error = np.asarray(forecast['p_over_pa'])-measured
    predicted = forecast['peaks_D']
    spacing_error = np.diff(predicted[:count+1])-np.diff(peaks[:count+1])
    yield {
      **{k: trial[k] for k in ('design_mach', 'beta', 'rings', 'step_divisor', 'log_density_drop')},
      'exponent': forecast['exponent'], 'cells': trial['cells'], 'decay_D': forecast['decay_D'],
      'coupled_flux_error_bound': forecast['coupled_flux_error_bound'],
      'kept': int(mask.sum()), 'all_columns': len(measured),
      'rms': _rms(error[mask]), 'all_rms': _rms(error),
      'measured_peaks': len(peaks), 'predicted_peaks': len(predicted),
      'missing_peaks': max(0, len(peaks)-len(predicted)), 'extra_peaks': max(0, len(predicted)-len(peaks)),
      'first_peak_D': predicted[0] if predicted else None,
      'first_peak_error_D': predicted[0]-peaks[0] if predicted and peaks else None,
      'common_intervals': count, 'spacing_error_D': spacing_error.tolist(),
      'spacing_rms_D': _rms(spacing_error),
    }
  ####
####


def _survey(p, obs, batch):
  trials = []
  scores = []
  x, y, mask = _domain(obs)
  peaks = [v['x_over_d'] for v in pressure._features(obs['extrema'], .5, x[-1])['peaks']]
  drops = p['settings']['sonic_log_density_drops'] if obs['design_mach'] == 1. else (None,)
  expected = [(n, d, v) for n, d, _ in _grids(p) for v in drops]
  if [(t['rings'], t['step_divisor'], t['log_density_drop']) for t, _ in batch] != expected:
    raise ValueError('Incomplete pressure verification group')
  ####
  decayed = sum(bool(predictions) for trial, predictions in batch)
  admitted = decayed == len(batch)
  s = p['settings']
  primary = []
  for trial, axes in batch:
    if bool(axes) != (trial['stop'] == 'pressure-oscillation-decayed'):
      raise ValueError('Inconsistent pressure gate')
    ####
    trials.append(dict(trial, admitted=admitted))
    if not admitted:
      continue
    ####
    if [v['exponent'] for v in axes] != p['core_radius_exponents']:
      raise ValueError('Missing contraction alternative')
    ####
    rows = list(_pressure_scores(trial, axes, y, mask, peaks))
    scores.extend(rows)
    if trial['rings'] == s['primary_grid'] and trial['step_divisor'] == 1 and trial['log_density_drop'] in (None, s['primary_drop']):
      primary = [dict(**row, p_over_pa=a['p_over_pa'], peaks_D=a['peaks_D']) for row, a in zip(rows, axes, strict=True)]
    ####
  ####
  if bool(primary) != admitted:
    raise ValueError('Missing primary pressure score')
  ####
  for row in primary:
    same = [r for r in scores if r['exponent'] == row['exponent']]
    for key in ('decay_D', 'rms', 'all_rms', 'first_peak_D', 'spacing_rms_D'):
      values = [v[key] for v in same if v[key] is not None]
      row[key+'_range'] = [min(values), max(values)] if values else None
      row[key+'_trials'] = len(values)
    ####
  ####
  control, candidate = p['control'], p['candidate']
  comparisons = {}
  for key in ('rms', 'all_rms', 'spacing_rms_D'):
    old = [r[key] for r in scores if r['exponent'] == control]
    new = [r[key] for r in scores if r['exponent'] == candidate]
    pairs = [(a, b) for a, b in zip(old, new, strict=True) if a is not None and b is not None]
    comparisons[key] = dict(pairs=len(pairs), improved=sum(b < a for a, b in pairs), worse=sum(b > a for a, b in pairs))
  ####
  report = {
    **{k: obs[k] for k in ('design_mach', 'beta', 'pdf_page', 'x_reading_over_d', 'p_reading_over_pa')},
    'pe_over_pa': trials[0]['pe_over_pa'], 'p0_over_pa': trials[0]['p0_over_pa'],
    'x_over_d': x.tolist(), 'p_over_pa': y.tolist(), 'eligible': mask.tolist(), 'peaks_D': peaks,
    'decayed': decayed, 'admitted': admitted, 'primary': primary, 'comparison': comparisons, 'trials': trials,
  }
  return report, scores
####


def _pressure_summary(p, reports):
  """Compare equal-weight surveys and also pool the individual samples."""
  resolved = [q for q in reports if q['admitted']]
  metrics = []
  for index, exponent in enumerate(p['core_radius_exponents']):
    rows = [q['primary'][index] for q in resolved]
    filtered = [r['rms'] for r in rows if r['rms'] is not None]
    first = [r['first_peak_error_D'] for r in rows if r['first_peak_error_D'] is not None]
    intervals = [e for r in rows for e in r['spacing_error_D']]
    n = sum(r['kept'] for r in rows)
    metrics.append({
      'exponent': exponent, 'admitted': len(rows), 'scored': len(filtered), 'kept': n,
      'equal_survey_rms': _rms(filtered), 'all_equal_survey_rms': _rms([r['all_rms'] for r in rows]),
      'pooled_rms': sqrt(sum(r['kept']*r['rms']**2 for r in rows if r['kept'])/n) if n else None,
      'first_pairs': len(first), 'first_rms_D': _rms(first), 'common_intervals': len(intervals),
      'spacing_rms_D': _rms(intervals), 'shorter': sum(x < 0. for x in intervals), 'longer': sum(x > 0. for x in intervals),
      'missed': sum(r['missing_peaks'] for r in rows), 'extra': sum(r['extra_peaks'] for r in rows),
    })
  ####
  return metrics
####


def _spacing_rows(p, batch):
  q = json.loads(spacing.PROTOCOL.read_bytes())
  rows, controls = [], []
  for item, periods in batch:
    r = dict(item)
    if r['rings'] in q['radial_grids'] and r['step_divisor'] == 1:
      controls.append({k: v for k, v in r.items() if k != 'step_divisor'})
    ####
    for k, value in zip(p['core_radius_exponents'], periods, strict=True):
      r[f'period_k{k:g}_D'] = value
    ####
    rows.append(r)
  ####
  if csv_text(_round(controls)) != spacing.PREDICTIONS.read_text(encoding='utf-8'):
    raise ValueError('The 150 original sonic control runs changed')
  ####
  return _round(rows)
####


def _spacing_scores(p, rows, targets):
  # Use the exact same pressure pairing and aggregation as the original
  # screen. Give the second 192-ring setting a unique trial identifier.
  q = json.loads(spacing.PROTOCOL.read_bytes())
  info = {}
  for group, grids in (('parent', q['radial_grids']), ('extended', [n if d == 1 else f'{n}/{d}' for n, d, _ in _grids(p)])):
    runs = [dict(r, rings=r['rings'] if r['step_divisor'] == 1 else f"{r['rings']}/{r['step_divisor']}") for r in rows]
    runs = [r for r in runs if r['rings'] in grids]
    scores = []
    for k in p['core_radius_exponents']:
      conditions = [dict(r, coupled_period_over_D=r[f'period_k{k:g}_D']) for r in runs]
      result = spacing.score(dict(q, radial_grids=grids), conditions, targets)
      if group == 'parent' and k == p['control']:
        prior = json.loads(spacing.RESULTS.read_bytes())
        if any(prior[key] != value for key, value in result.items()):
          raise ValueError('Original sonic aggregate did not reproduce')
        ####
      ####
      coupled = result.pop('coupled')
      if scores and info[group] != result:
        raise ValueError('Sonic runs are not paired at the same settings')
      ####
      info[group] = result
      scores.append({'exponent': k, 'metrics': coupled})
    ####
    info[group]['variants'] = scores
  ####
  return info
####


def assemble(p, results, geometries, targets=None):
  """Reject missing trials before admitting any survey or comparing alternatives."""
  groups = {}
  early = []
  for job, pair in zip(jobs(p), results, strict=True):
    kind, _, label, (n, divisor, _), drop = job
    trial, _ = pair
    if (trial['rings'], trial['step_divisor'], trial['log_density_drop']) != (n, divisor, drop):
      raise ValueError('Wrong pressure trial')
    ####
    if kind == 'spacing':
      if label != (trial['reservoir_ratio'], trial['periods']):
        raise ValueError('Wrong period label')
      ####
      early.append(pair)
    else:
      if not isinstance(label, dict):
        raise ValueError('Missing pressure survey label')
      ####
      key = (label['design_mach'], label['beta'])
      if key != (trial['design_mach'], trial['beta']):
        raise ValueError('Wrong pressure survey')
      ####
      groups.setdefault(key, []).append(pair)
    ####
  ####
  reports, scores, trials = [], [], []
  for obs in _measurements():
    survey, rows = _survey(p, obs, groups.pop((obs['design_mach'], obs['beta'])))
    reports.append(survey)
    scores.extend(rows)
    trials.extend(survey['trials'])
  ####
  periods = _spacing_rows(p, early)
  samples = _round(scores)
  for r in samples:
    r['spacing_error_D'] = json.dumps(r['spacing_error_D'], separators=(',', ':'), allow_nan=False)
  ####
  files = {
    BASE/'pressure_trials.csv': csv_text(_round(trials)), BASE/'pressure_scores.csv': csv_text(samples),
    BASE/'spacing_predictions.csv': csv_text(periods), BASE/'geometry.csv': csv_text(geometries),
  }
  evidence = {
    'protocol_sha256': sha256(nozzles.PROTOCOL.read_bytes()).hexdigest(),
    'observations_sha256': sha256(nozzles.SOURCE.read_bytes()).hexdigest(),
    'production_claim_allowed': False, 'files': {path.name: sha256(data.encode()).hexdigest() for path, data in files.items()},
    'surveys': reports, 'pressure': _pressure_summary(p, reports),
    'new_surveys': _pressure_summary(p, [r for r in reports if r['design_mach'] != 2.]),
    'example': geometries,
  }
  if targets is not None:
    evidence['spacing'] = _spacing_scores(p, periods, targets)
  else:
    archived = json.loads(RESULT.read_bytes())
    if archived['files'] != evidence['files'] or archived['protocol_sha256'] != evidence['protocol_sha256']:
      raise ValueError('Stale predictions. Supply the spacing source to recompute aggregate scores.')
    ####
    evidence['spacing'] = archived['spacing']
  ####
  payload = json.dumps(_round(evidence), indent=2, allow_nan=False)+'\n'
  template = Path(__file__).with_name('coverage_shrinkage.html').read_text(encoding='utf-8')
  files[RESULT] = payload
  files[VIEW] = template.replace('/* REPORT */', payload.replace('<', r'\u003c'))
  return files
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--pdf', type=Path, help='Spacing source specified in the Mercier protocol')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  if not args.check and not args.pdf:
    parser.error('Use --pdf to recompute the spacing scores or --check to verify predictions only')
  ####
  targets = spacing._extract(args.pdf, json.loads(spacing.PROTOCOL.read_bytes())) if args.pdf else None
  p = protocol()
  workers = max(1, min(3, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  with ProcessPoolExecutor(max_workers=workers) as pool:
    results = list(pool.map(evaluate, jobs(p)))
  ####
  for path, data in assemble(p, results, examples(p), targets).items():
    pressure._save(path, data, args.check)
  ####
  print('Verified model predictions and NASA pressure comparisons.')
  print('Rescored early periods against the original tables.' if args.pdf else 'Use --pdf to recompute early spacing scores.')
####


if __name__ == '__main__':
  main()
####
