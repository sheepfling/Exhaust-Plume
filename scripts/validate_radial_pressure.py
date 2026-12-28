"""Compare local pressure and attenuation to all offset traverses of NASA TM-84521."""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256
import json
from math import isfinite, sqrt
import os
from pathlib import Path

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.products.full_regions import sample_sr
from scripts import coverage_mixed as mixed, digitize_nasa_tm_84521_offsets as scans, mixed_trials as trials
from scripts import validate_core_shrinkage as ref, validate_mixed_pressure as axis
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text

BASE = scans.BASE
REPORT = BASE/'comparison.json'
TABLE = BASE/'trials.csv'
SCORES = BASE/'scores.csv'
POINTS = BASE/'profiles.csv'
REGIONS = BASE/'pressure_by_region.csv'
VIEW = COVERAGE/'radial.html'
TEMPLATE = Path(__file__).with_name('coverage_radial.html')


def specification():
  raw = scans.PROTOCOL.read_bytes()
  p = json.loads(raw)
  for name, digest in p['sha256'].items():
    if sha256((BASE.parent/name).read_bytes()).hexdigest() != digest:
      raise ValueError('Changed centerline study at '+name)
    ####
  ####
  parent = axis.specification()
  if (p['source_pdf_sha256'] != scans.pressure.protocol()['source_pdf_sha256']
      or p['schema'] != 'radial-tm-84521-v1' or p['thresholds'] != [.05, .1] or p['span_limit_px'] != 8
      or p['x_start_D'] != .5 or p['production_claim_allowed'] is not False or parent[-1]['atlas']['field_rings'] != 32):
    raise ValueError('Incompatible off-axis survey')
  ####
  return p, parent, sha256(raw).hexdigest()
####


def _key(row):
  return row['design_mach'], row['beta']
####


def groups(spec):
  p, parent, _ = spec
  centers = {_key(r): r for r in ref._measurements()}
  launches = {}
  for curve, panel, anchor in zip(json.loads(scans.SOURCE.read_bytes()), p['panels'], scans.ANCHORS, strict=True):
    page, m, beta, y, high, low = panel
    x, a, thickness = (np.asarray(curve[key]) for key in ('x_over_d', 'p_over_pa', 'span_px'))
    selected = x >= p['x_start_D']-1.e-9
    if (page != curve['pdf_page'] or page != anchor[0] or _key(curve) != (m, beta) or curve['y_over_d'] != y
        or curve['trace_pixels_x_inclusive'] != list(anchor[-2:]) or x.shape != a.shape or x.shape != thickness.shape
        or not np.all(np.isfinite(x+a+thickness)) or not np.allclose(np.diff(x), .1)
        or not np.all((a >= low-.03) & (a <= high+.03)) or not np.all(thickness >= 0.)
        or selected.sum() < 2 or abs(x[selected][0]-p['x_start_D']) > 1.e-9):
      raise ValueError(f'Unexpected off-axis pressure trace on page {page}')
    ####
    group = launches.setdefault((m, beta), dict(design_mach=float(m), beta=float(beta), curves=[], center=centers.get((m, beta))))
    if any(o['y_over_d'] == y for o in group['curves']):
      raise ValueError('Duplicate radial survey')
    ####
    group['curves'].append(curve)
  ####
  if len(launches) != 25 or sum(len(q['curves']) for q in launches.values()) != 29:
    raise ValueError('Incomplete survey coverage')
  ####
  yield from axis.launches(parent, launches.values())
####


def _domain(survey, curve, p):
  x = np.array(curve['x_over_d'])
  selected = x >= p['x_start_D']-1.e-9
  x = x[selected]
  center = survey['center']
  common = {}
  if center is not None:
    common = {round(10*q): v for q, v in zip(center['x_over_d'], center['p_over_pa'], strict=True)}
  ####
  return dict(x_D=x.tolist(), y_D=curve['y_over_d'], page=curve['pdf_page'],
              p_over_pa=np.array(curve['p_over_pa'])[selected].tolist(),
              eligible=(np.array(curve['span_px'])[selected] <= p['span_limit_px']).tolist(),
              center_p_over_pa=[common.get(round(10*q)) for q in x])
####


def _profile(flow, path, full, *, transfer=None):
  if transfer is not None and transfer.parent is not flow:
    raise ValueError('Mismatched pressure reconstruction')
  ####
  field = transfer if transfer is not None else flow
  shape = transfer if transfer is not None else flow.sections
  d, s = flow.core.source.diameter_m, flow.sections
  if not flow.shock_end_m or s.arc_m[-1] < path['x_D'][-1]*d:
    raise ValueError('Incomplete axial pressure field')
  ####
  pa = flow.case.ambient_pressure_Pa
  y = path['y_D']*d
  data = dict(p_over_pa=[], axis_p_over_pa=[])
  if full:
    data.update(zone=[], region=[], cell=[], temperature_K=[], mach=[], exhaust_Y=[], density_kgpm3=[],
                axial_mps=[], radial_mps=[], inner_D=[], outer_D=[])
  ####
  for v in path['x_D']:
    x = float(v*d)
    own = sample_sr(field, x, y)
    center = sample_sr(field, x, 0.)
    if center is None or (own is None and y <= np.interp(x, s.arc_m, shape.radius_m)):
      raise ValueError('Unowned location inside the plume')
    ####
    data['axis_p_over_pa'].append(center.pressure_Pa/pa)
    data['p_over_pa'].append(own.pressure_Pa/pa if own else 1.)
    if full:
      data['zone'].append(own.zone_id if own else None)
      data['region'].append(own.region if own else 'ambient')
      data['cell'].append(own.cell if own else None)
      data['temperature_K'].append(own.temperature_K if own else None)
      data['mach'].append(own.mach if own else None)
      data['exhaust_Y'].append(own.exhaust_mass_fraction if own else 0.)
      data['density_kgpm3'].append(own.density_kgpm3 if own else None)
      data['axial_mps'].append(own.streamwise_velocity_mps if own else None)
      data['radial_mps'].append(own.radial_velocity_mps if own else None)
      data['inner_D'].append(own.inner_radius_m/d if own else None)
      data['outer_D'].append(own.outer_radius_m/d if own else None)
    ####
  ####
  if full:
    data['core_D'] = (np.interp(np.array(path['x_D'])*d, s.arc_m, shape.core_radius_m)/d).tolist()
    data['rim_D'] = (np.interp(np.array(path['x_D'])*d, s.arc_m, shape.radius_m)/d).tolist()
  ####
  return data
####


def compute(group, label, config, spec):
  survey, source, _, plan = group
  p, parent, _ = spec
  record, core = trials.pressure(config, plan)
  row = mixed.pressure_row(source, label, config, record, plan)
  result = dict(row=row, fields=[])
  if core is None or core.route != 'train' or record.get('caution'):
    return result
  ####
  full = label == 'radial-'+str(plan['atlas']['field_rings'])
  for exponent in parent[0]['exponents']:
    case = ref._variant(config, exponent)
    flow = _couple(case, core)
    if (not 0. <= flow.audit.maximum_error <= plan['controls']['flux_limit']
        or not flow.shock_end_m or flow.completed_cells != row['completed_cycles']):
      raise ValueError('Unclosed off-axis comparison field')
    ####
    curves = [_profile(flow, _domain(survey, obs, p), full) for obs in survey['curves']]
    result['fields'].append(dict(exponent=exponent, decay_D=flow.shock_end_m/core.source.diameter_m,
                                 flux_error_bound=max(flow.audit.maximum_error, 1.e-11),
                                 input_sha256=canonical_digest(case), profiles=curves))
  ####
  return result
####


def evaluate(group):
  spec = specification()
  if group[3]['digest'] != spec[1][-1]['digest']:
    raise ValueError('Inconsistent pressure trials')
  ####
  return {k: compute(group, k, cfg, spec) for k, cfg in axis.candidates(group)}
####


def _rms(values):
  return sqrt(float(np.mean(np.square(values)))) if len(values) else None
####


def _departure(x, pressure, threshold):
  # Only departures within the sampled interval are observable.
  found = np.flatnonzero((pressure > 1.+threshold) | (pressure < 1.-threshold))
  return (float(x[found[-1]]) if len(found) else None, bool(len(found) and found[-1] == len(x)-1))
####


def score(path, profile, plan):
  x = np.array(path['x_D'])
  observed = np.array(path['p_over_pa'])
  center = np.array(path['center_p_over_pa'], dtype=float)
  eligible = np.array(path['eligible'], dtype=bool)
  paired = np.isfinite(center)
  modeled = np.array(profile['p_over_pa'])
  axis_pressure = np.array(profile['axis_p_over_pa'])
  for arr in (observed, modeled, axis_pressure):
    if arr.shape != x.shape or not np.all(np.isfinite(arr)) or np.min(arr) <= 0.:
      raise ValueError('Incomplete or invalid pressure measurement or prediction')
    ####
  ####
  delta = modeled-observed
  contrast = (modeled-axis_pressure)-(observed-center)
  result = dict(columns=len(x), eligible=int(eligible.sum()), shared=int(paired.sum()), last_D=float(x[-1]),
                rms=_rms(delta), eligible_rms=_rms(delta[eligible]), bias=float(delta.mean()),
                axis_instead_rms=_rms(axis_pressure-observed), contrast_rms=_rms(contrast[paired]))
  # The chart grid is uniform. Splitting by index avoids a rounding
  # decision when a measured column lies exactly at the midpoint.
  first = np.arange(len(x)) < len(x)//2
  for label, window in (('early', first), ('late', ~first)):
    result[label+'_rms'] = _rms(delta[window])
    for kind, values in (('observed', observed), ('modeled', modeled)):
      result[label+'_'+kind+'_mean'] = float(values[window].mean())
      result[label+'_'+kind+'_sd'] = float(values[window].std())
    ####
  ####
  for limit in plan['thresholds']:
    for kind, values in (('observed', observed), ('modeled', modeled)):
      tag = f'{kind}_{100*limit:g}pct'
      result[tag+'_last_D'], result[tag+'_censored'] = _departure(x, values, limit)
    ####
  ####
  return result
####


def _check_profile(path, profile, full):
  if any(len(seq) != len(path['x_D']) for seq in profile.values()):
    raise ValueError('Unmatched radial coordinates')
  ####
  if not full:
    return
  ####
  for i, region in enumerate(profile['region']):
    y = path['y_D']
    core, rim = profile['core_D'][i], profile['rim_D'][i]
    if not 0. <= core <= rim or not isfinite(rim):
      raise ValueError('Invalid radial geometry')
    ####
    if region == 'ambient':
      if (y <= rim or profile['zone'][i] is not None or profile['p_over_pa'][i] != 1.
          or profile['exhaust_Y'][i] or any(profile[k][i] is not None for k in ('temperature_K', 'mach', 'cell'))):
        raise ValueError('Invalid ambient assignment')
      ####
      continue
    ####
    lo, hi = profile['inner_D'][i], profile['outer_D'][i]
    if (region not in ('core', 'shear-layer', 'mixed') or not profile['zone'][i] or not 0. <= lo < hi <= rim+1.e-10
        or not lo-1.e-10 <= y <= hi+1.e-10 or (region == 'core' and hi > core+1.e-10)
        or (region != 'core' and lo < core-1.e-10) or not 0. <= profile['exhaust_Y'][i] <= 1.
        or not all(0. < profile[k][i] < float('inf') for k in ('temperature_K', 'density_kgpm3', 'mach'))):
      raise ValueError('Pressure point outside the named gas region')
    ####
  ####
####


def _traces(spec, group, run, earlier, tables):
  p, parent, _ = spec
  obs, source, _, plan = group
  key = _key(obs)
  configs = dict(axis.candidates(group))
  if list(run) != list(configs):
    raise ValueError('Unexpected or incomplete trial set')
  ####
  main = 'radial-'+str(plan['atlas']['field_rings'])
  status = mixed.admitted({tag: v['row'] for tag, v in run.items()}, plan['atlas'])
  match = obs['center'] is not None
  for label, batch in run.items():
    row = batch['row']
    if (row['source_id'] != source.case_id or row['trial'] != label or row['production_allowed'] != 'no'
        or canonical_digest(configs[label]) != row['input_sha256'] or row['rings'] != configs[label].march.rings):
      raise ValueError('Unmatched pressure trial')
    ####
    if match:
      # At equal Mach and beta both traverses see exactly the same launch.
      old = earlier[(*key, label)]
      if old['status'] != status or any(old[k] != (str(v) if v is not None else '') for k, v in row.items()):
        raise ValueError('Changed pressure history for '+configs[label].case_id)
      ####
    ####
    tables[TABLE].append(dict(design_mach=key[0], beta=key[1], status=status, has_center=match, **row))
    if status == 'conditional':
      if [field['exponent'] for field in batch['fields']] != parent[0]['exponents']:
        raise ValueError('Missing core contraction')
      ####
      for field in batch['fields']:
        variant = ref._variant(configs[label], field['exponent'])
        if (not 0. <= field['flux_error_bound'] <= plan['controls']['flux_limit']
            or not 0. < field['decay_D'] < float('inf') or len(field['profiles']) != len(obs['curves'])
            or canonical_digest(variant) != field['input_sha256']):
          raise ValueError('Unmatched contraction profile')
        ####
      ####
    ####
  ####
  stops = Counter(a['row']['stop'] for a in run.values())
  for pos, curve in enumerate(obs['curves']):
    path = _domain(obs, curve, p)
    identity = dict(source_id=source.case_id, design_mach=key[0], beta=key[1], y_D=path['y_D'], page=path['page'])
    trace = dict(identity, status=status, stops=stops, exit_to_ambient=run[main]['row']['exit_to_ambient'],
                 observed=path, predictions=[])
    if status == 'conditional':
      for idx, exponent in enumerate(parent[0]['exponents']):
        scores = []
        selected = None
        for label, batch in run.items():
          field = batch['fields'][idx]
          profile = field['profiles'][pos]
          _check_profile(path, profile, label == main)
          errors = score(path, profile, p)
          stats = dict(identity, trial=label, exponent=exponent, input_sha256=field['input_sha256'],
                       decay_D=field['decay_D'], flux_error_bound=field['flux_error_bound'], **errors)
          tables[SCORES].append(stats)
          scores.append(errors['rms'])
          if label != main:
            continue
          ####
          selected = dict(exponent=exponent, decay_D=field['decay_D'], errors=errors, profile=profile,
                          cells=batch['row']['completed_cycles'], input_sha256=field['input_sha256'])
          for i, x in enumerate(path['x_D']):
            values = {k: seq[i] for k, seq in profile.items()}
            tables[POINTS].append(dict(identity, trial=label, exponent=exponent, x_D=x,
                                      observed_p_over_pa=path['p_over_pa'][i], eligible=path['eligible'][i],
                                      observed_axis_p_over_pa=path['center_p_over_pa'][i], **values))
          ####
        ####
        if selected is None:
          raise ValueError('Missing primary field')
        ####
        trace['predictions'].append(dict(selected, trial_rms_range=[min(scores), max(scores)],
                                         regions=_by_region([(path, selected['profile'])], p['thresholds'])))
      ####
    ####
    yield trace
  ####
####


def _by_region(series, thresholds):
  """Post hoc attribution of pressure residuals. Here one column has one vote.

  Use the numbers on disk so the diagnostic can be independently reproduced
  from profiles.csv, including a sample exactly at a threshold.
  """
  region, measured, predicted = [], [], []
  for obs, profile in series:
    region.extend(profile['region'])
    measured.extend(obs['p_over_pa'])
    predicted.extend(profile['p_over_pa'])
  ####
  if not (len(measured) == len(predicted) == len(region)):
    raise ValueError('Pressure diagnostics require matched columns')
  ####
  out = []
  y = np.asarray(_round(measured))
  z = np.asarray(_round(predicted))
  for owner in sorted(set(region)):
    keep = np.array(region) == owner
    v, w = y[keep], z[keep]
    for threshold in thresholds:
      observed = (v > 1.+threshold) | (v < 1.-threshold)
      modeled = (w > 1.+threshold) | (w < 1.-threshold)
      out.append(dict(region=owner, threshold=threshold, columns=len(v), rms=_rms(w-v),
                      observed=int(observed.sum()), modeled=int(modeled.sum()),
                      missed=int((observed & ~modeled).sum()), extra=int((modeled & ~observed).sum()),
                      opposite=int((observed & modeled & ((w-1.)*(v-1.) < 0.)).sum())))
    ####
  ####
  return out
####


def _summary(traces, index, thresholds):
  choices = [t['predictions'][index] for t in traces if t['predictions']]
  stats = [v['errors'] for v in choices]
  result: dict = dict(traces=len(traces), scored=len(stats), paired=sum(bool(r['shared']) for r in stats),
                columns=sum(r['columns'] for r in stats), shared_columns=sum(r['shared'] for r in stats),
                owners=Counter(z for v in choices for z in v['profile']['region']))
  for key in ('rms', 'eligible_rms', 'early_rms', 'late_rms', 'contrast_rms', 'axis_instead_rms'):
    result[key] = _rms([s[key] for s in stats if s[key] is not None])
  ####
  for label in ('early', 'late'):
    for kind in ('observed', 'modeled'):
      k = label+'_'+kind+'_sd'
      result[k] = _rms([s[k] for s in stats])
    ####
  ####
  series = [(t['observed'], t['predictions'][index]['profile']) for t in traces if t['predictions']]
  result['regions'] = _by_region(series, thresholds)
  return result
####


def render(result):
  template = TEMPLATE.read_text(encoding='utf-8')
  data = json.dumps(result, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
  return template.replace('/* RADIAL_DATA */', data)
####


def assemble(spec, jobs, batches):
  _, parent, digest = spec
  with axis.TABLE.open(encoding='utf-8') as stream:
    earlier = {(float(r['design_mach']), float(r['beta']), r['trial']): r for r in csv.DictReader(stream)}
  ####
  tables = {TABLE: [], SCORES: [], POINTS: []}
  traces = [trace for group, run in zip(jobs, batches, strict=True) for trace in _traces(spec, group, run, earlier, tables)]
  if (len(traces) != 29 or len({r['input_sha256'] for r in tables[TABLE]}) != 250
      or sum(r['has_center'] for r in tables[TABLE]) != 150):
    raise ValueError('Incomplete off-axis trial history')
  ####
  sets = {'all': traces}
  sets.update({f'M{m:g}': [t for t in traces if t['design_mach'] == m] for m in (1., 1.5, 2.)})
  metrics = [dict(exponent=k, **{s: _summary(rows, i, spec[0]['thresholds']) for s, rows in sets.items()})
             for i, k in enumerate(parent[0]['exponents'])]
  tables[REGIONS] = [dict(source_id=t['source_id'], design_mach=t['design_mach'], beta=t['beta'], y_D=t['y_D'],
                          exponent=q['exponent'], input_sha256=q['input_sha256'], **row)
                     for t in traces for q in t['predictions'] for row in q['regions']]
  files = {path: csv_text(_round(rows)) for path, rows in tables.items()}
  result = dict(protocol_sha256=digest, observations_sha256=sha256(scans.SOURCE.read_bytes()).hexdigest(),
                production_claim_allowed=False, sha256={f.name: sha256(data.encode()).hexdigest() for f, data in files.items()},
                statuses=Counter(t['status'] for t in traces), stops=Counter(r['stop'] for r in tables[TABLE]),
                summary=metrics, surveys=traces)
  files[REPORT] = json.dumps(_round(result), allow_nan=False, indent=2)+'\n'
  files[VIEW] = render(json.loads(files[REPORT]))
  return files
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
  parser.add_argument('--check', action='store_true', help='Recompute the trial and comparison tables')
  args = parser.parse_args()
  for file, content in build().items():
    scans.pressure._save(file, content, args.check)
    print('Checked', file.name)
  ####
####


if __name__ == '__main__':
  main()
####
