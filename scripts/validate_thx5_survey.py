"""Compare the aligned full plume to NASA Glenn measurements at thirteen operating points."""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from math import isfinite, pi, sqrt
from statistics import median
from typing import Any

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import NozzleGeometry, ThroatConfiguration
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import PlumeFlow, _couple
from exhaust_plume.models.plume.full_source import AlignedMixing, FullPlumeCase, PlumeMixing, discharge
from exhaust_plume.models.shock_train import AnnularSettings
from exhaust_plume.products.full_regions import dimensions, sample_sr
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_gas import audit_gas
from scripts.coverage_pressure_limits import _solve, trial_case
from scripts.extract_thx5_survey import DIR, INDEX, PIV, PROTOCOL, RAMAN, ROOT, verify_tables

REPORT = DIR/'comparison.json'
PAGE = ROOT/'docs/coverage/thx5.html'
TEMPLATE = ROOT/'scripts/coverage_thx5.html'


def records():
  """Check the source selection separately from numerical results."""
  index = verify_tables()
  protocol = json.loads(PROTOCOL.read_text(encoding='utf-8'))
  cases = {key: {'optical': [], 'piv': defaultdict(list)} for key in protocol['points']}
  with RAMAN.open(newline='', encoding='ascii') as stream:
    for row in csv.DictReader(stream):
      point = row['point']
      if row['nozzle'] != protocol['points'][point]['nozzle']:
        raise ValueError('Measurement attached to the wrong nozzle')
      ####
      cases[point]['optical'].append(row)
    ####
  ####
  with PIV.open(newline='', encoding='ascii') as stream:
    for row in csv.DictReader(stream):
      cases[row['point']]['piv'][int(row['i'])].append(row)
    ####
  ####
  if (sum(len(c['optical']) for c in cases.values()) != index['paired_raman_rows']
      or sum(len(v) for c in cases.values() for v in c['piv'].values()) != index['velocity_rows']):
    raise ValueError('Unexpected THX5 observation count')
  ####
  return protocol, cases
####


def launch(protocol, point: str, optical) -> FullPlumeCase:
  """Use design Mach for the nozzle, ideal expansion Mach for ambient pressure."""
  spec, options = protocol['points'][point], protocol['controls']
  gas = CaloricallyPerfectGas.dry_air()
  g = options['gamma']
  if gas.gamma != g:
    raise ValueError('The nominal THX5 calculation assumes dry air')
  ####
  mach, ideal = spec['design_Mach'], spec['ideal_Mach']
  ratio = ((2+(g-1)*mach*mach)/(g+1))**((g+1)/(2*(g-1)))/mach
  area = pi*(protocol['diameter_mm']*.001)**2/4
  ambient = [float(r['ambient_K']) for r in optical if r['survey'] == 'radial']
  if not ambient and point != '2004':
    raise ValueError('Missing radial ambient temperature')
  ####
  pa = spec['plenum_Pa']/(1+.5*(g-1)*ideal*ideal)**(g/(g-1))
  ta = median(ambient) if ambient else spec['ideal_static_K']-spec['delta_K']
  nodes, stations = options['grids'][-1]
  case = FullPlumeCase(
    case_id='thx5-'+point, gas=gas, ambient_gas=gas,
    geometry=NozzleGeometry(throat=ThroatConfiguration(area_m2=area/ratio), exit_area_m2=area),
    total_pressure_Pa=spec['plenum_Pa'], total_temperature_K=spec['plenum_K'],
    ambient_pressure_Pa=pa, ambient_temperature_K=ta,
    march=AnnularSettings(
      rings=64, radial_relaxation=options['radial_relaxation'], max_steps=options['max_steps'],
      max_cells=options['max_cells'], pressure_tolerance=options['pressure_tolerance'],
      persistence_cells=options['persistence']),
    mixing=PlumeMixing(
      shear_coefficient=options['shear'], crossflow_coefficient=options['crossflow_coefficient'],
      initial_development=options['initial_development'], development_diameters=options['development_diameters'],
      core_radius_exponent=options['core_radius_exponent']),
    tail_stations=stations, unresolved_envelope=options['allow_bulk'],
    profile=AlignedMixing(nodes=nodes, rim_fraction=options['rim_fraction'], concentration_edges=tuple(options['edges'])),
  )
  return case.with_pressure_checks(fine=True)
####


def _sample(flow: PlumeFlow, x: float, radius: float):
  """Return axial speed, temperature, density and pressure for the unique owner or ambient."""
  if not 0 <= x <= flow.sections.arc_m[-1]:
    raise ValueError('Survey outside the modeled axial range')
  ####
  state = sample_sr(flow, x, abs(radius))
  if state is None:
    case = flow.case
    t, p = case.ambient_temperature_K, case.ambient_pressure_Pa
    return 0., t, case.ambient_gas.density_from_pressure_temperature(p, t), p
  ####
  return state.streamwise_velocity_mps, state.temperature_K, state.density_kgpm3, state.pressure_Pa
####


def _outer_edge(samples, threshold):
  """Require a final in-range to out-of-range pair. A missing row breaks a bracket."""
  if len(samples) < 2 or samples[-1][1] is None or samples[-1][1] >= threshold:
    return None
  ####
  for (a, va), (b, vb) in zip(samples[-2::-1], samples[:0:-1], strict=True):
    if va is None or vb is None:
      return None
    ####
    if va >= threshold > vb:
      return a+(b-a)*(va-threshold)/(va-vb)
    ####
  ####
  return None
####


def _axis(rows, index):
  """Interpolate both fields across the same two PIV rows on opposite sides of zero."""
  active = next((j for j, row in enumerate(rows) if row[0] >= 0), None)
  if active is None or active == 0:
    raise ValueError('Velocity traverse must straddle the axis')
  ####
  a, b = rows[active-1], rows[active]
  if a[index] is None or b[index] is None:
    return None
  ####
  return a[index]+(b[index]-a[index])*(-a[0])/(b[0]-a[0])
####


def velocity_width(rows, index, fraction=.5):
  """The two sides need not be symmetric."""
  center = _axis(rows, index)
  if center is None or center <= 0:
    return None
  ####
  left = [(-r[0], r[index]) for r in reversed(rows) if r[0] < 0]
  right = [(r[0], r[index]) for r in rows if r[0] >= 0]
  lo, hi = (_outer_edge([(0., center), *side], fraction*center) for side in (left, right))
  return None if lo is None or hi is None else lo+hi
####


def hot_radius(profile, ambient, fraction=.5):
  """Find the positive-radius crossing of half the local axial temperature excess."""
  if not profile or profile[0][0] != 0. or profile[0][1] <= ambient:
    return None
  ####
  if any(p[0] >= q[0] for p, q in zip(profile, profile[1:], strict=False)):
    raise ValueError('Non-increasing hot profile radius')
  ####
  return _outer_edge(profile, ambient+fraction*(profile[0][1]-ambient))
####


def pressure_proxy(row):
  """Product of reported means, with a separate bound on the unknown covariance contribution."""
  ref = float(row['ambient_K'])*float(row['ambient_kgm3'])
  return (float(row['mean_K'])*float(row['mean_kgm3'])/ref,
          float(row['std_K'])*float(row['std_kgm3'])/ref)
####


def _score(pairs):
  errors = [b-a for a, b in pairs if a is not None and b is not None]
  if not all(isfinite(value) for value in errors):
    raise ValueError('Invalid error in THX5 comparison')
  ####
  return {
    'pairs': len(errors), 'requested': len(pairs),
    'observation_missing': sum(a is None for a, _ in pairs), 'model_missing': sum(b is None for _, b in pairs),
    'bias': float(np.mean(errors)) if errors else None, 'rms': sqrt(np.mean(np.square(errors))) if errors else None,
  }
####


def _raman(protocol, point, rows, flow, errors):
  diameter = protocol['diameter_mm']*.001
  case = flow.case
  results, proxy, widths = [], [], []
  radial = defaultdict(list)
  for row in rows:
    x, r = float(row['x_D']), float(row['radius_D'])
    _, t, rho, p = _sample(flow, x*diameter, r*diameter)
    observed = float(row['mean_K']), float(row['mean_kgm3'])
    profile = row['survey']
    group = 'axis' if profile.startswith('centerline') else profile
    errors[group+'_K'].append((observed[0], t))
    errors[group+'_kgm3'].append((observed[1], rho))
    results.append([row['date'], profile, x, r, observed[0], t, observed[1], rho])
    if point == '1664' and row['date'] == '20Nov19' and profile == 'centerline':
      value, covariance = pressure_proxy(row)
      proxy.append([x, value, p/case.ambient_pressure_Pa, covariance])
      errors['pressure_ratio'].append((value, p/case.ambient_pressure_Pa))
    ####
    if group == 'radial' and protocol['points'][point]['delta_K'] > 0:
      radial[x].append((r, observed[0], t, float(row['ambient_K'])))
    ####
  ####
  for x, plane in sorted(radial.items()):
    if any(item[3] != plane[0][3] for item in plane):
      raise ValueError('Changing ambient reference inside a heated profile')
    ####
    f = protocol['controls']['edge_fraction']
    a = hot_radius([(v[0], v[1]) for v in plane], plane[0][3], f)
    b = hot_radius([(v[0], v[2]) for v in plane], case.ambient_temperature_K, f)
    errors['hot_radius_D'].append((a, b))
    widths.append([x, a, b])
  ####
  return {'raman': results, 'pressure': proxy, 'hot_radius': widths}
####


def _piv(protocol, planes, flow, errors):
  diameter = protocol['diameter_mm']
  options = protocol['controls']
  axis, profiles, widths = [], [], []
  for group in planes.values():
    x = float(group[0]['x_mm'])
    target = group[0]['target_D']
    if x > options['max_PIV_x_D']*diameter and not target:
      continue
    ####
    rows = []
    for raw in reversed(group):
      y = float(raw['y_mm'])
      measured, predicted = None, None
      if int(raw['count']) > 0:
        measured = float(raw['axial_mps'])
        predicted = _sample(flow, x*.001, y*.001)[0]
      ####
      rows.append([y/diameter, measured, predicted])
      if target:
        errors['radial_mps'].append((measured, predicted))
      ####
    ####
    a, b = _axis(rows, 1), _axis(rows, 2)
    if x <= options['max_PIV_x_D']*diameter:
      errors['axis_mps'].append((a, b))
      axis.append([x/diameter, a, b])
    ####
    if target:
      f = options['edge_fraction']
      a, b = velocity_width(rows, 1, f), velocity_width(rows, 2, f)
      widths.append([x/diameter, a, b])
      profiles.append({'x': x/diameter, 'target': int(target), 'samples': rows})
      errors['velocity_width_D'].append((a, b))
    ####
  ####
  return {'velocity': profiles, 'axis': axis, 'speed_width': widths}
####


def _geometry(flow):
  """Keep the extrapolated dilution boundary separate from the measured profile widths."""
  d = flow.core.source.diameter_m
  whole = dimensions(flow.sections)
  ten, = concentration_regions(flow, (.1,))
  return {
    'path_m': whole.path_length_m, 'width_m': whole.maximum_diameter_m,
    'ten_path_m': ten.last_arc_m, 'ten_width_m': ten.maximum_diameter_m,
    'ten_path_D': ten.last_arc_m/d, 'whole_path_D': whole.path_length_m/d,
    'pressure_end_m': flow.shock_end_m,
    'cells': flow.completed_cells if flow.shock_end_m is not None else None,
  }
####


def initial_interval(case: FullPlumeCase, limit_D: float):
  """Post-comparison check of the first sonic limit, with a short spatial cap.

  These truncated runs can show whether the first compression still stops the
  supersonic march. Neither reaching the cap nor hitting the guard is decay.
  """
  limit = limit_D*2*case.geometry.exit_radius_m
  result = []
  for rings in (384, 448, 512, 640, 768, 1024):
    for step in ((1,) if rings == 1024 else (1, 2)):
      probe = trial_case(case, rings, step)
      options = probe.march.model_copy(update={'max_axial_distance_m': limit})
      row = _solve(probe.model_copy(update={'march': options}))
      if (row['cells'] or row['reference_decay_m'] is not None or row['flux_error_bound'] > 1.e-11
          or row['stop'] not in ('axial-sonic-limit', 'spatial-domain-limit')
          or not 0 < row['last_reference_D'] <= limit_D+1.e-7):
        raise ValueError(f'Unexpected pressure event in the short launch comparison at {case.case_id}')
      ####
      result.append({'cap_D': limit_D, 'step_divisor': step, **row})
    ####
  ####
  return result
####


def evaluate(protocol, point: str, observations, *, finest_only: bool = False):
  """Use exactly one pressure solution for all three mixing resolutions."""
  case = launch(protocol, point, observations['optical'])
  core = solve_core(case, discharge(case))
  design = protocol['points'][point]
  matched = design['design_Mach'] == design['ideal_Mach']
  if matched != (core.route == 'matched') or (not matched and len(core.grids) != 9):
    raise ValueError('Unexpected pressure classification or trial count')
  ####
  if core.route not in ('matched', 'train', 'bulk') or any(g.maximum_flux_error > 1.e-11 for g in core.grids):
    raise ValueError('Unusable pressure solution')
  ####
  scores, samples = [], {}
  grids = protocol['controls']['grids']
  for nodes, stations in (grids[-1:] if finest_only else grids):
    flow = _couple(case.with_mixing_resolution(nodes, stations), core)
    if flow.end_m is None or flow.audit.maximum_error > 1.e-11:
      raise ValueError(f'Unclosed gas calculation at {point}')
    ####
    audit_gas(flow)
    errors = defaultdict(list)
    samples = {**_raman(protocol, point, observations['optical'], flow, errors),
               **_piv(protocol, observations['piv'], flow, errors)}
    scores.append({
      'nodes': nodes, 'stations': stations, 'flux_error_bound': 1.e-11,
      'scores': {key: _score(values) for key, values in sorted(errors.items())},
      'geometry': _geometry(flow),
    })
  ####
  return {
    'point': point, 'condition': design, 'ambient_K': case.ambient_temperature_K, 'ambient_Pa': case.ambient_pressure_Pa,
    'input': case.model_dump(mode='json'), 'digest': canonical_digest(case), 'route': core.route, 'stop': core.stop,
    'trials': [{'rings': g.rings, 'step_divisor': g.step_divisor, 'stop': g.stop, 'cells': g.cells,
                'last_reference_D': g.last_station_m/core.source.diameter_m,
                'decay_reference_D': None if g.reference_decay_m is None else g.reference_decay_m/core.source.diameter_m,
                'flux_error_bound': 1.e-11} for g in core.grids],
    'runs': scores, 'profiles': samples,
    'initial': [] if matched else initial_interval(case, 1.2 if point == '1404' else .45),
  }
####


def aggregate(items):
  """Weight settings equally and report missing crossings separately from errors."""
  channels = defaultdict(list)
  for item in items:
    for key, score in item['runs'][-1]['scores'].items():
      channels[key].append(score)
    ####
  ####
  results = {}
  for key, scores in sorted(channels.items()):
    valid = [s for s in scores if s['pairs'] > 0]
    results[key] = {
      'settings': len(valid), 'requested_settings': len(scores),
      **{k: sum(s[k] for s in scores) for k in ('pairs', 'requested', 'model_missing', 'observation_missing')},
      'rms': sqrt(sum(s['rms']**2 for s in valid)/len(valid)) if valid else None,
      'bias': sum(s['bias'] for s in valid)/len(valid) if valid else None,
    }
  ####
  return results
####


def _rounded(value: Any) -> Any:
  if isinstance(value, (float, np.floating)):
    return float(format(value, '.9g'))
  ####
  if isinstance(value, dict):
    # Preserve the canonical solver input, including its floating-point precision.
    return {k: v if k == 'input' else _rounded(v) for k, v in value.items()}
  ####
  if isinstance(value, (list, tuple)):
    return [_rounded(v) for v in value]
  ####
  return value
####


def comparison():
  protocol, observations = records()
  items = []
  for point, data in observations.items():
    item = evaluate(protocol, point, data)
    print(point, item['route'], item['stop'], len(item['trials']), flush=True)
    items.append(item)
  ####
  groups = {
    'additional_matched': [item for item in items if item['route'] == 'matched' and item['point'] != '2001'],
    'prior': [item for item in items if item['point'] == '2001'],
    'off_design': [item for item in items if item['route'] != 'matched'],
  }
  return _rounded({
    'protocol_sha256': sha256(PROTOCOL.read_bytes()).hexdigest(),
    'observations_sha256': sha256(INDEX.read_bytes()).hexdigest(),
    'comparison': {group: aggregate(subset) for group, subset in groups.items()},
    'layout': {
      'raman': ['date', 'traverse', 'x_D', 'r_D', 'observed_K', 'predicted_K', 'observed_kgm3', 'predicted_kgm3'],
      'axis': ['x_D', 'observed_mps', 'predicted_mps'],
      'velocity_samples': ['y_D', 'observed_mps', 'predicted_mps'],
      'pressure': ['x_D', 'product_ratio', 'pressure_ratio', 'covariance_bound'],
      'speed_width': ['x_D', 'observed_width_D', 'predicted_width_D'],
      'hot_radius': ['x_D', 'observed_radius_D', 'predicted_radius_D'],
    },
    'cases': items,
  })
####


def as_json(report):
  return json.dumps(report, separators=(',', ':'), allow_nan=False)+'\n'
####


def render(report):
  template = TEMPLATE.read_text(encoding='utf-8')
  if template.count('::THX5::') != 1:
    raise ValueError('Missing survey insertion point')
  ####
  return template.replace('::THX5::', as_json(report).replace('</', '<\\/'))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  report = comparison()
  for dest, text in ((REPORT, as_json(report)), (PAGE, render(report))):
    if args.check:
      if dest.read_text(encoding='utf-8') != text:
        raise SystemExit(f'Stale {dest.name}')
      ####
    else:
      dest.write_text(text, encoding='utf-8')
    ####
  ####
  print('Verified observations, pressure routes, native balances and geometry for all 13 points')
####


if __name__ == '__main__':
  main()
####
