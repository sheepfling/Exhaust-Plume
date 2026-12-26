"""Localize the supersonic limit, check marching step and radial sensitivity.

These are independent unmixed reference calculations. They do not replace
a retained pressure solution, infer a subsonic state or change cell claims.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from math import cos, degrees, isclose, radians, sin, sqrt
import os
from pathlib import Path

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.nozzle import NozzleExitState
from exhaust_plume.models.plume.full_core import _grid
from exhaust_plume.models.plume.full_source import FullPlumeCase, design_exit
from exhaust_plume.models.shock_train.annular import AnnularStop, _march, solve_annular_train
from exhaust_plume.util.aero.expansion_fan import calcPmExpansionAngle
from exhaust_plume.util.aero.isentropic_flow import calcIsentropicMachFromPressure
from exhaust_plume.util.aero.shock_validity import solve_shock_to_pressure
from scripts.coverage_full import FIXTURE, FULL_GRIDS, PRESSURE_KEYS, _round, grouped_sources
from scripts.coverage_matrix import COVERAGE, csv_text

# The last standard grid, half its CFL step, then more annuli at regular CFL.
# Scale only the protective iteration budget. No change in the relaxation,
# number of weak periods, pressure tolerance or axial Mach cutoff.
TRIALS = ((192, 1), (192, 2), (256, 1))
OUTPUT = COVERAGE/'pressure_limits_v1.csv'
PAGE = COVERAGE/'pressure_limits.html'
STANDARD = FULL_GRIDS
DECAY, LIMIT = AnnularStop.DECAY.value, AnnularStop.SONIC.value


def jobs():
  """Obtain one actual nozzle per source, independent of transverse wind."""
  with (COVERAGE/'full_plumes_v1.csv').open(encoding='utf-8') as stream:
    primary = {r['source_id']: r for r in csv.DictReader(stream) if r['shape'] == 'straight' and r['stop_192']}
  ####
  march = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True).march
  for group in grouped_sources(march):
    batch = []
    for _, _, base in group:
      if base.case_id not in primary:
        continue
      ####
      row = primary.pop(base.case_id)
      case = base.model_copy(update={'case_id': base.case_id+'-still', 'wind_mps': (0., 0., 0.)})
      if (row['case_id'] != case.case_id or row['source_digest_sha256'] != canonical_digest(case)
          or case.march.max_axial_distance_m is not None or case.march.cfl != .55):
        raise ValueError('Changed pressure input for '+base.case_id)
      ####
      batch.append((case, row))
    ####
    if batch:
      yield batch
    ####
  ####
  if primary:
    raise ValueError('Missing pressure sources '+repr(sorted(primary)))
  ####
####


def trial_case(case, rings, divisor):
  budget = case.march.max_steps*divisor*(2 if rings > 192 else 1)
  settings = case.march.model_copy(update={'rings': rings, 'cfl': case.march.cfl/divisor, 'max_steps': budget})
  return case.model_copy(update={'march': settings, 'verification_rings': ()})
####


def _solve(case):
  e = design_exit(case)
  if not isinstance(e, NozzleExitState):
    raise ValueError('Expected a supersonic nozzle')
  ####
  result = solve_annular_train(e, case.ambient_pressure_Pa, case.march,
                               pressure_match_rtol=1.e-10, exit_lip_slope=case.lip_slope)
  grid = _grid(result)
  if grid.maximum_flux_error > 1.e-7:
    raise ValueError('Unclosed boundary flux at '+case.case_id)
  ####
  s, gamma = result.sections, case.gas.gamma
  # Inspect the minimum of the last *accepted* section. The rejected
  # predictor is inadmissible and cannot locate a physical sonic point.
  last = s.axial_velocity_mps[-1]/np.sqrt(gamma*s.static_pressure_Pa[-1]/s.density_kgpm3[-1])
  i, radius = int(np.argmin(last)), s.outer_radius_m[-1]
  pressure = s.static_pressure_Pa[-1, i]
  p0 = pressure*(1+.5*(gamma-1)*s.mach[-1, i]**2)**(gamma/(gamma-1))
  # Log any local total-pressure gain, including when cycle means decrease.
  peak = 0.
  for start in range(0, len(s.x_m), 256):
    span = slice(start, start+256)
    total = s.static_pressure_Pa[span]*(1+.5*(gamma-1)*s.mach[span]**2)**(gamma/(gamma-1))
    peak = max(peak, float(total.max()/e.total_pressure_Pa-1.))
  ####
  return _round({
    'exit_mach': e.mach, 'exit_to_ambient': e.static_pressure_Pa/case.ambient_pressure_Pa,
    'rings': case.march.rings, 'cfl': case.march.cfl, 'max_steps': case.march.max_steps,
    'stop': grid.stop, 'accepted_steps': len(s.x_m)-1, 'rejected_steps': grid.rejected_steps,
    'last_reference_m': grid.last_station_m, 'last_reference_D': grid.last_station_m/(2*e.radius_m),
    'reference_decay_m': grid.reference_decay_m, 'cells': grid.cells,
    'flux_error_bound': max(1.e-11, grid.maximum_flux_error),
    'min_axial_mach': grid.minimum_axial_mach, 'minimum_temperature_K': grid.minimum_temperature_K,
    'final_min_axial_mach': float(last[i]), 'final_ring_from_axis': i+1,
    'final_inner_r_over_R': float(radius[i-1]/radius[-1]) if i else 0.,
    'final_outer_r_over_R': float(radius[i]/radius[-1]),
    'final_ring_mach': float(s.mach[-1, i]), 'final_ring_pressure_ratio': float(pressure/case.ambient_pressure_Pa),
    'final_ring_total_pressure_ratio': float(p0/e.total_pressure_Pa),
    'max_local_total_pressure_gain_bound': max(peak, 1.e-11),
    'max_cycle_total_pressure_ratio': max((c.outlet_total_pressure_Pa/c.inlet_total_pressure_Pa for c in result.cells),
                                          default=None),
  })
####


def _check_primary(ref, trial, divisor):
  key = '192_half' if divisor == 2 else str(trial['rings'])
  if (trial['stop'] != ref['stop_'+key] or trial['cells'] != int(ref['cells_'+key])
      or trial['last_reference_m'] != float(ref[f'last_reference_{key}_m'])
      or trial['min_axial_mach'] != float(ref['min_axial_mach_'+key])):
    raise ValueError('Pressure solution changed at '+ref['case_id']+' on trial '+key)
  ####
####


def _metadata(ref, case):
  return {**{k: ref[k] for k in ('source_id', 'case_id', 'source_digest_sha256')},
          'trial_digest_sha256': canonical_digest(case),
          **{k: ref[k] for k in ('nozzle', 'area_ratio', 'gamma', 'lip_angle_deg')},
          'primary_status': ref['train_status']}
####


def _batch(group):
  checks = []
  # The solver itself keys its cache by exact dimensionless inputs.
  # Audit fluxes and dimensionalize separately for every nozzle.
  for rings, divisor in TRIALS:
    for base, ref in group:
      case = trial_case(base, rings, divisor)
      trial = _solve(case)
      _check_primary(ref, trial, divisor)
      checks.append({**_metadata(ref, case), **trial})
    ####
    _march.cache_clear()
  ####
  return checks
####


def planar_lip(mach: float, gamma: float, ratio: float, lip_deg: float) -> dict:
  """Local inviscid turn to ambient pressure in a meridional plane.

  Use only as a comparator. This omits axisymmetric focusing, subsequent
  reflection, entrainment and crossflow. The annular march is unchanged.
  """
  if not (mach > 1. and gamma > 1. and ratio > 0. and 0. <= lip_deg < 90.):
    raise ValueError('Require a supersonic exit, positive pressure ratio and outward flow')
  ####
  if isclose(ratio, 1., rel_tol=1.e-10):
    kind, turned, theta = 'matched', mach, 0.
  elif ratio > 1.:
    p0 = ratio*(1+.5*(gamma-1)*mach**2)**(gamma/(gamma-1))
    turned = float(calcIsentropicMachFromPressure(static_pressure=1., total_pressure=p0, gamma=gamma))
    theta = float(calcPmExpansionAngle(mach_upstream=mach, mach_downstream=turned, gamma=gamma))
    kind = 'expansion'
  else:
    shock = solve_shock_to_pressure(mach=mach, gamma=gamma, upstream_pressure_Pa=ratio, target_pressure_Pa=1.)
    if not shock.is_attached or shock.beta_rad is None or shock.theta_rad is None:
      return dict(lip_wave='unavailable', lip_turn_deg=None, lip_result_deg=None,
                  lip_mach=None, lip_axial_mach=None, lip_axial_supersonic=None)
    ####
    kind = shock.branch.value+'-shock'
    theta = -degrees(shock.theta_rad)
    normal2 = (mach*sin(shock.beta_rad))**2
    downstream2 = (2+(gamma-1)*normal2)/(2*gamma*normal2-(gamma-1))
    turned = sqrt(downstream2)/sin(shock.beta_rad-shock.theta_rad)
  ####
  axial = turned*cos(radians(lip_deg+theta))
  return _round(dict(lip_wave=kind, lip_turn_deg=theta, lip_result_deg=lip_deg+theta,
                     lip_mach=turned, lip_axial_mach=axial, lip_axial_supersonic=axial > 1.001))
####


def _assess(ref, checks):
  """Label observed outcomes without interpolating a pressure or an endpoint."""
  original = [ref[f'stop_{i}'] for i in STANDARD]
  revised = [trial['stop'] for trial in checks]
  if original[-1] != revised[0]:
    raise ValueError('Pressure control no longer matches the archived solution')
  ####
  if set(original) == {DECAY}:
    status = 'all-decay' if set(revised) == {DECAY} else 'additional-stop'
  elif DECAY in original:
    status = 'grid-split'
  elif set(original+revised) == {LIMIT}:
    status = 'axial-limit'
  elif DECAY in revised:
    status = 'additional-decay'
  else:
    status = 'other-stop'
  ####
  return dict(decision=status, primary_decay_grids=original.count(DECAY),
              decay_grids=(original+revised[1:]).count(DECAY),
              step_changes_stop=revised[0] != revised[1], rings_change_stop=revised[0] != revised[2])
####


def _assemble(rows):
  groups = defaultdict(list)
  for r in rows:
    groups[r['source_id']].append(r)
  ####
  with (COVERAGE/'full_plumes_v1.csv').open(encoding='utf-8') as stream:
    controls = defaultdict(list)
    for row in csv.DictReader(stream):
      if row['stop_192']:
        controls[row['source_id']].append(row)
      ####
    ####
  ####
  report, sources = [], []
  for group in jobs():
    for case, ref in group:
      key = ref['source_id']
      checks = groups.pop(key)
      variants = controls.pop(key)
      if (len(checks) != len(TRIALS) or not variants
          or len({r['case_id'] for r in variants}) != len(variants)
          or any(r['train_status'] != ref['train_status'] for r in variants)
          or any(r[f'{field}_{n}'] != ref[f'{field}_{n}']
                 for r in variants for n in PRESSURE_KEYS for field in ('stop', 'cells'))):
        raise ValueError('Missing trials or inconsistent pressure solution at '+key)
      ####
      for trial, (rings, divisor) in zip(checks, TRIALS, strict=True):
        cfg = trial_case(case, rings, divisor)
        _check_primary(ref, trial, divisor)
        if (any(trial[k] != v for k, v in _metadata(ref, cfg).items())
            or trial['rings'] != rings or trial['cfl'] != cfg.march.cfl or trial['max_steps'] != cfg.march.max_steps
            or not 0 < trial['flux_error_bound'] <= 1.e-7 or trial['min_axial_mach'] < 1.001
            or trial['minimum_temperature_K'] <= 0.
            or (trial['stop'] == DECAY) != (trial['reference_decay_m'] is not None)):
          raise ValueError('Wrong pressure input or inadmissible result at '+key)
        ####
      ####
      assessment = _assess(ref, checks)
      if any((r['route'] == 'train') != (assessment['decision'] == 'all-decay') for r in variants):
        raise ValueError('The atlas does not enforce every trial at '+key)
      ####
      exit_state = design_exit(case)
      ratio = exit_state.static_pressure_Pa/case.ambient_pressure_Pa
      lip = planar_lip(exit_state.mach, case.gas.gamma, ratio, float(ref['lip_angle_deg']))
      for trial in checks:
        report.append({**trial, **assessment, **lip})
      ####
      sources.append(dict(
        key=key, family=case.family, ar=float(ref['area_ratio']), gamma=case.gas.gamma,
        angle=float(ref['lip_angle_deg']), mach=float(ref['exit_mach']), diameter=float(ref['exit_diameter_m']),
        pressure=float(ref['ambient_Pa']), ratio=_round(ratio), primary=ref['train_status'], **assessment, **lip,
        cases=[[r['case_id'], float(r['crosswind_mps'])] for r in variants],
        original=[dict(stop=ref[f'stop_{i}'], cells=int(ref[f'cells_{i}']),
                       last=float(ref[f'last_reference_{i}_m']), minimum=float(ref[f'min_axial_mach_{i}']))
                  for i in STANDARD],
        checks=checks,
      ))
    ####
  ####
  if groups or controls or not sources:
    raise ValueError('Pressure-source coverage mismatch')
  ####
  template = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
  marker = '/* PRESSURE_LIMITS */'
  if template.count(marker) != 1:
    raise ValueError('Expected one pressure-limit marker')
  ####
  payload = json.dumps(sources, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
  print('Supersonic pressure sources', len(sources), Counter(r['decision'] for r in sources))
  return {OUTPUT: csv_text(report), PAGE: template.replace(marker, payload)}
####


def build():
  workers = max(1, min(2, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return _assemble([row for group in pool.map(_batch, jobs()) for row in group])
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Repeat the three pressure trials and compare both outputs')
  args = parser.parse_args()
  for path, data in build().items():
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != data:
        raise SystemExit('Stale pressure limits at '+str(path))
      ####
    else:
      path.write_text(data, encoding='utf-8', newline='\n')
    ####
  ####
  print('Pressure limits, stopping positions and radial checks are synchronized.')
####


if __name__ == '__main__':
  main()
####
