"""Compare measured gas, speed and widths when scalar and momentum spread independently."""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import asdict
from hashlib import sha256
import json
from math import isclose, isfinite
from pathlib import Path

import numpy as np
from scipy.constants import inch

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_source import AlignedMixing, FullPlumeCase, discharge
from exhaust_plume.models.plume.scalar_profile import comparison_parent, redistribute
from exhaust_plume.products.full_regions import sample_sr
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_gas import audit_gas
from exhaust_plume.products.plume_inventory import spatial_inventory
from scripts import validate_coflow as sandia
from scripts import validate_helium_jet as helium
from scripts import validate_scalar_spreading as slow
from scripts import validate_thx5_survey as thx
from scripts import validate_wind_dilution as wind
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text


BASE = slow.DIR.parent/'scalar_profile_v1'
PROTOCOL = BASE/'protocol.json'
EXAMPLE = slow.ROOT/'fixtures/products/visual_full_v1.json'
TRIALS = BASE/'trials.csv'
SCORES = BASE/'scores.csv'
REGIONS = BASE/'regions.csv'
REPORT = BASE/'comparison.json'
VIEW = COVERAGE/'scalar_profiles.html'
TEMPLATE = Path(__file__).with_name('coverage_scalar_profiles.html')
METHODS = ('native', 'linear', 'spread')


def specification():
  raw = PROTOCOL.read_bytes()
  plan = json.loads(raw)
  if (plan['production_claim_allowed'] or plan['exponents'] != [1., .7] or plan['levels'] != [.5, .1, .05, .01]
      or plan['shear'] != .06 or plan['grids'] != [[64, 641], [128, 1281], [256, 2561]] or plan['primary_nodes'] != 128
      or tuple(plan['methods']) != METHODS or plan['flux_tolerance'] != 1.e-7
      or plan['full_sha256'] != sha256(EXAMPLE.read_bytes()).hexdigest()
      or plan['winds_mps'] != [[0, 0, 0], [0, 50, 0], [50, 0, 0], [40, 30, 0]]):
    raise ValueError('Changed controls for the scalar comparison')
  ####
  for key in plan['materials']:
    if sha256((BASE.parent/key/'protocol.json').read_bytes()).hexdigest() != plan['sha256'][key]:
      raise ValueError('Changed source conditions for '+key)
    ####
  ####
  return plan
####


def reference_case(plan):
  data = json.loads(EXAMPLE.read_bytes())
  data['profile']['concentration_edges'] = plan['levels']
  case = FullPlumeCase.model_validate_json(json.dumps(data), strict=True)
  if not isinstance(case.profile, AlignedMixing):
    raise ValueError('Missing reference gas boundaries')
  ####
  return case
####


def inputs(plan, archive):
  controls = json.loads(slow.PROTOCOL.read_bytes())
  for spec in controls['cases']:
    case = slow.launch(controls, spec, False, plan['shear'], *plan['grids'][0]).case
    yield f"slow-{spec['reynolds']}", case, (controls, spec)
  ####
  settings = json.loads(helium.PROTOCOL.read_bytes())
  yield 'helium', helium.launch(settings, plan['shear'], *plan['grids'][0]), settings
  coflow = json.loads(sandia.PLAN.read_bytes())
  yield 'sandia', sandia.launch(coflow, 9.2, plan['shear'], *plan['grids'][0]), sandia.measurements(archive, coflow['source'])
  across = json.loads(wind.PROTOCOL.read_bytes())
  yield 'stanford', wind.source(across, 'seeded', grid=plan['grids'][0]), (across, wind._observations(across))
  nasa, data = thx.records()
  points = [k for k, v in nasa['points'].items() if v['design_Mach'] == v['ideal_Mach']]
  if points != plan['thx5']:
    raise ValueError('Incomplete set of pressure-matched THX5 sources')
  ####
  for point in points:
    yield 'thx5-'+point, thx.launch(nasa, point, data[point]['optical']), (nasa, data[point])
  ####
  example = reference_case(plan).model_dump()
  for kind, speed in zip(('still', 'across', 'following', 'oblique'), plan['winds_mps'], strict=True):
    key = 'train-'+kind
    yield key, FullPlumeCase.model_validate(dict(example, case_id=key, wind_mps=tuple(speed))), None
  ####
####

def _half(flow, path, value, key):
  """Follow a monotone half-value disk through the same point ownership code used in the product."""
  lo, hi = 0., float(np.interp(path, flow.sections.arc_m, flow.sections.radius_m))
  for _ in range(48):
    mid = .5*(lo+hi)
    state = sample_sr(flow, path, mid)
    if state is None:
      raise ValueError('Hole in the sampled disk')
    ####
    if getattr(state, key) >= .5*value:
      lo = mid
    else:
      hi = mid
    ####
  ####
  return lo
####


def _round_jet(flow, key, data, errors, events):
  """Use the reported fit only at the published axial positions."""
  if key == 'helium':
    jet = data['jet']
    d = jet['diameter_m']
    start, end = jet['axis_interval_D']
    lo, hi = jet['radial_interval_D']
    for ratio in range(start, end+1, data['controls']['axis_step_D']):
      x = ratio*d
      state = sample_sr(flow, x, 0.)
      if state is None:
        raise ValueError('Missing helium center state')
      ####
      f, u = state.exhaust_mass_fraction, state.streamwise_velocity_mps
      errors['axis_fraction'].append((1./(jet['inverse_fraction_slope']*ratio), f))
      errors['axis_speed_ratio'].append((1./(jet['inverse_speed_ratio_slope']*ratio), u/jet['speed_mps']))
      if lo <= ratio <= hi:
        fr = _half(flow, x, f, 'exhaust_mass_fraction')
        ur = _half(flow, x, u, 'streamwise_velocity_mps')
        errors['fraction_radius_over_x'].append((jet['half_fraction_radius_over_x'], fr/x))
        errors['speed_radius_over_x'].append((jet['half_velocity_radius_over_x'], ur/x))
      ####
    ####
    level = .0125
    duration = concentration_regions(flow, (level,))[0]
    events.append(dict(kind='mass', level=level, measured_D=helium.fit_distance(jet, level),
                       calculated_D=duration.last_arc_m/d))
  else:
    protocol, spec = data
    d = spec['exit_in']*inch
    for ratio in spec['x_over_D']:
      state = sample_sr(flow, d*ratio, 0.)
      if state is None:
        raise ValueError('Missing measured center station')
      ####
      offset = ratio-spec['origin_D']
      f = state.exhaust_mass_fraction
      errors['axis_fraction'].append((spec['decay']*spec['momentum_over_exit']/offset, f))
      if spec['reynolds'] == 5000:
        radius = _half(flow, d*ratio, f, 'exhaust_mass_fraction')
        errors['fraction_radius_D'].append((protocol['half_width']['eta']*offset, radius/d))
      ####
    ####
    limit = slow.reported_crossing(spec, .1)
    if limit is None:
      raise ValueError('Missing the registered 10% crossing')
    ####
    events.append(dict(kind='mass', level=.1, measured_D=limit[1],
                       calculated_D=concentration_regions(flow, (.1,))[0].last_arc_m/d))
  ####
####


def _scores(flow, key, data, regions):
  errors, scores, events = defaultdict(list), {}, []
  if key.startswith('slow-') or key == 'helium':
    _round_jet(flow, key, data, errors, events)
  elif key == 'stanford':
    protocol, observed = data
    curves = wind.signal_curves(protocol, flow)
    groups = wind.compare(protocol, observed, curves, protocol['observed']['velocity_ratio'])
    for source, item in groups.items():
      for field, r in item['metrics'].items():
        scores[source+'_'+field] = dict(pairs=r['n'], requested=r['n'], rms=r['rms'], bias=r['bias'])
      ####
      for q in item['crossings']:
        events.append(dict(kind=source+' tracer', level=q['level'],
                           measured_D=q['observed_D'][1] if q['observed_D'] else None,
                           calculated_D=q['predicted_D'][1] if q['predicted_D'] else None))
      ####
    ####
  elif key == 'sandia':
    for name, r in sandia.score_window(flow, data).items():
      scores[name] = dict(pairs=r['count'], requested=r['count'], rms=r['rms'], bias=r['bias'])
    ####
    channel = sandia.CHANNELS[0]
    axis, _, y = data[channel, 'ax'].T
    d = flow.core.source.diameter_m
    for region in regions:
      level = region.mass_fraction
      events.append(dict(kind='mass', level=level, measured_D=sandia.crossing(axis, y, level),
                         calculated_D=region.last_arc_m/d))
      for (name, tag), values in data.items():
        if name == channel and tag != 'ax':
          section = float(np.median(values[:, 0]))
          size = 2.*region.radius_at(section*d)/d
          errors['width_D'].append((sandia.observed_width(values, level), size))
        ####
      ####
    ####
  elif key.startswith('thx5-'):
    protocol, rows = data
    thx._raman(protocol, key.split('-')[1], rows['optical'], flow, errors)
    thx._piv(protocol, rows['piv'], flow, errors)
  elif not key.startswith('train-'):
    raise ValueError('Unknown scalar source')
  ####
  for name, pairs in errors.items():
    result = thx._score(pairs)
    scores[name] = {k: result[k] for k in ('pairs', 'requested', 'rms', 'bias')}
  ####
  return scores, events
####


def _geometry(flow, regions):
  """Read widths, occupied volumes and volume-weighted gas from the actual annuli."""
  result = []
  s = flow.sections
  for row in spatial_inventory(flow, regions).regions:
    if row['part'] != 'minimum':
      continue
    ####
    fields = {}
    for name, values in row['fields'].items():
      for prefix, value in zip(('minimum', 'mean', 'maximum'), values, strict=True):
        fields[prefix+'_'+name] = value
      ####
    ####
    bounds = {f'span_{axis}_m': float(b-a) for axis, a, b in zip(
        'xyz', row['bounds_min_m'], row['bounds_max_m'], strict=True)}
    selected = next(r for r in regions if r.mass_fraction == row['minimum'])
    if not isclose(row['end_m'], selected.last_arc_m, rel_tol=1.e-9):
      raise ValueError('Mismatch between sampled gas extent and inventory')
    ####
    result.append(dict(level=row['minimum'], end_m=row['end_m'], censored=row['end_m'] >= s.arc_m[-1].item(),
                       width_m=row['maximum_diameter_m'], volume_m3=row['volume_m3'], gas_kg=row['gas_mass_kg'],
                       exhaust_kg=row['exhaust_mass_kg'], **bounds, **fields))
  ####
  return result
####


def _evaluate(flow, key, data, plan):
  gas = audit_gas(flow)
  if max(flow.audit.maximum_error, *(v for k, v in gas.items() if k != 'occupied_states')) > plan['flux_tolerance']:
    raise ValueError('Open disk or local gas balance')
  ####
  regions = concentration_regions(flow, tuple(plan['levels']))
  scores, events = _scores(flow, key, data, regions)
  details = _geometry(flow, regions)
  return dict(status='computed', reason=None, checks=dict(**asdict(flow.audit), **gas),
              observations=scores, crossings=events, regions=details)
####


def evaluate(plan, key, case, data, core):
  if (case.mixing.shear_coefficient != plan['shear'] or case.profile is None
      or not isinstance(case.profile, AlignedMixing) or not set(plan['levels']) <= set(case.profile.concentration_edges)):
    raise ValueError('Unaligned or changed reference setup')
  ####
  parent = comparison_parent(case, core, plan['exponents'][-1])
  if parent.end_m is None or parent.shock_end_m is None or (key.startswith('train-') and parent.completed_cells < 2):
    raise ValueError('Incomplete parent solution')
  ####
  if key.startswith('thx5-') and core.route != 'matched':
    raise ValueError('Unexpected NASA discharge')
  ####
  rows = [dict(method='native', **_evaluate(parent, key, data, plan))]
  for name, exponent in zip(METHODS[1:], plan['exponents'], strict=True):
    try:
      changed = redistribute(parent, exponent)
    except ValueError as error:
      if name == 'linear':
        raise
      ####
      rows.append(dict(method=name, status='withheld', reason=str(error), checks={}, observations={}, crossings=[], regions=[]))
      continue
    ####
    if (changed.completed_cells != parent.completed_cells or changed.shock_end_m != parent.shock_end_m
        or changed.core is not core or changed.end_m is not None):
      raise ValueError('Changed reference cycles or an unqualified endpoint')
    ####
    rows.append(dict(method=name, **_evaluate(changed, key, data, plan)))
  ####
  return dict(source=key, input_sha256=canonical_digest(case), nodes=case.profile.nodes, stations=case.tail_stations,
              diameter_m=core.source.diameter_m, wind_mps=list(case.wind_mps), pressure_route=core.route,
              cycles=parent.completed_cells, pressure_end_m=parent.shock_end_m, window_m=parent.end_m, profiles=rows)
####

def _decision(samples):
  """Require improvement across families and grids, without losing an observable."""
  wins, vetoes = [], []
  for row in samples:
    control, linear, spread = row['profiles']
    if spread['status'] != 'computed':
      vetoes.append(dict(source=row['source'], nodes=row['nodes'], observable='inadmissible'))
      continue
    ####
    for field, stat in spread['observations'].items():
      base, other = (p['observations'][field] for p in (control, linear))
      same = stat['pairs'] == base['pairs'] == other['pairs']
      if same and not stat['pairs']:
        continue
      ####
      tracer = field.endswith(('axis_fraction', 'mass_fraction', 'peak_tracer'))
      record = dict(source=row['source'], nodes=row['nodes'], observable=field)
      if same and stat['rms'] < min(base['rms'], other['rms']):
        if tracer:
          wins.append(record)
        ####
      elif not same or tracer or stat['rms'] > min(base['rms'], other['rms']):
        vetoes.append(record)
      ####
    ####
  ####
  return dict(eligible_to_review=bool(wins and not vetoes), tracer_wins=wins, vetoes=vetoes)
####


def _validate(plan, sample, key, case):
  if (sample['input_sha256'] != canonical_digest(case) or sample['source'] != key or sample['nodes'] != case.profile.nodes
      or sample['stations'] != case.tail_stations or sample['wind_mps'] != list(case.wind_mps)
      or tuple(p['method'] for p in sample['profiles']) != METHODS
      or not isclose(sample['diameter_m'], discharge(case).diameter_m)
      or not 0. <= sample['pressure_end_m'] <= sample['window_m'] < float('inf')
      or sample['cycles'] < 0 or bool(sample['cycles']) != key.startswith('train-')
      or sample['pressure_route'] != ('train' if key.startswith('train-') else 'matched' if key.startswith('thx5-') else 'subsonic')):
    raise ValueError('Wrong discharge or changed controls for '+key)
  ####
  first = sample['profiles'][0]
  for p in sample['profiles']:
    if p['status'] == 'withheld':
      if (p['method'] != 'spread' or not p['reason'] or p['checks'] or p['regions'] or p['observations'] or p['crossings']):
        raise ValueError('Withheld scalar field supplied gas or scores')
      ####
      continue
    ####
    if (p['status'] != 'computed' or p['reason'] or not p['checks']['occupied_states']
        or [q['level'] for q in p['regions']] != plan['levels']
        or not all(0. <= p['checks'][k] <= plan['flux_tolerance'] for k in (
            'mass', 'exhaust', 'energy', 'momentum', 'absolute_mach', 'relative_pressure', 'relative_total_enthalpy'))
        or bool(p['observations']) == key.startswith('train-') or p['observations'].keys() != first['observations'].keys()):
      raise ValueError('Invalid gas or measurements for '+key)
    ####
    for field, scores in p['observations'].items():
      n = scores['pairs']
      if (not 0 <= n <= scores['requested'] or scores['requested'] != first['observations'][field]['requested']
          or (n and not 0. <= abs(scores['bias']) <= scores['rms']+1.e-11)
          or (not n and (scores['bias'] is not None or scores['rms'] is not None))):
        raise ValueError('Unpaired measurement '+field)
      ####
    ####
    for hit, ref in zip(p['crossings'], first['crossings'], strict=True):
      if (any(hit[k] != ref[k] for k in ('kind', 'level', 'measured_D'))
          or not 0. < hit['level'] <= 1.
          or any(v is not None and not 0. < v < float('inf') for v in (hit['measured_D'], hit['calculated_D']))):
        raise ValueError('Inconsistent measured or calculated crossover')
      ####
    ####
    last = width = volume = mass = 0.
    for r in p['regions']:
      if (not all(map(isfinite, r.values())) or not last <= r['end_m'] <= sample['window_m']
          or r['censored'] != (r['end_m'] == sample['window_m']) or r['width_m'] < width
          or r['volume_m3'] < volume or not mass <= r['exhaust_kg'] <= r['gas_kg']*(1.+1.e-12)
          or not r['level']-1.e-12 <= r['minimum_exhaust_fraction'] <= r['maximum_exhaust_fraction'] <= 1.):
        raise ValueError('Invalid nested exhaust regions for '+key)
      ####
      last, width, volume, mass = r['end_m'], r['width_m'], r['volume_m3'], r['exhaust_kg']
    ####
  ####
####


def assemble(plan, cases, batches):
  if len(cases) != 20 or len({k for k, _, _ in cases}) != len(cases):
    raise ValueError('Missing a scalar comparison family')
  ####
  configs = [(k, case.with_mixing_resolution(n, r)) for k, case, _ in cases for n, r in plan['grids']]
  rows, trials, scores, regions = [], [], [], []
  for (key, case), result in zip(configs, batches, strict=True):
    _validate(plan, result, key, case)
    rows.append(result)
    for p in result['profiles']:
      ident = dict(source=key, nodes=result['nodes'], stations=result['stations'], method=p['method'],
                   input_sha256=result['input_sha256'], production_allowed='no')
      obs = dict(**ident, status=p['status'], reason=p['reason'], pressure_route=result['pressure_route'],
                 cycles=result['cycles'], pressure_end_m=result['pressure_end_m'], window_m=result['window_m'],
                 diameter_m=result['diameter_m'])
      trials.append(dict(**obs, **p['checks']))
      scores.extend(dict(**ident, field=field, **q) for field, q in sorted(p['observations'].items()))
      regions.extend(dict(**ident, **q) for q in p['regions'])
    ####
  ####
  files = {p: csv_text(_round(values)) for p, values in ((TRIALS, trials), (SCORES, scores), (REGIONS, regions))}
  report = dict(protocol_sha256=sha256(PROTOCOL.read_bytes()).hexdigest(), production_claim_allowed=False,
                sha256={p.name: sha256(t.encode()).hexdigest() for p, t in files.items()},
                decision=_decision(rows), trials=rows)
  files[REPORT] = json.dumps(_round(report), separators=(',', ':'), allow_nan=False)+'\n'
  files[VIEW] = render(json.loads(files[REPORT]))
  return files
####


def render(result):
  page = TEMPLATE.read_text(encoding='utf-8')
  marker = '/* SCALAR_COMPARISON */'
  if page.count(marker) != 1:
    raise ValueError('Scalar comparison data slot missing')
  ####
  return page.replace(marker, json.dumps(result, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c'))
####


def build(archive):
  plan = specification()
  cases = list(inputs(plan, archive))

  def trials():
    example = None
    for key, case, data in cases:
      if key.startswith('train-'):
        if example is None:
          ref = reference_case(plan)
          example = solve_core(ref, discharge(ref))
        ####
        core = example
      else:
        core = solve_core(case, discharge(case))
      ####
      for n, r in plan['grids']:
        yield evaluate(plan, key, case.with_mixing_resolution(n, r), data, core)
      ####
    ####
  ####
  return assemble(plan, cases, trials())
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--archive', type=Path, required=True, help='Original Sandia propane measurements ZIP')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, content in build(args.archive.read_bytes()).items():
    if args.check:
      if not path.is_file() or path.read_bytes() != content.encode():
        raise SystemExit(f'Stale scalar comparison in {path}')
      ####
    else:
      path.write_text(content, encoding='utf-8')
    ####
  ####
####


if __name__ == '__main__':
  main()
####
