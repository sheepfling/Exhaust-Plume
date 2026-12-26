"""Size free expansion at selected density ratios and test the geometric approximation.

An unmixed jet is all exhaust throughout the available window. These
distances are sections at specified densities or an earlier model
boundary. They never supply a mixing endpoint or a wash prediction.
"""

from __future__ import annotations

import argparse
from math import isclose, isfinite, log, sqrt

import numpy as np

from exhaust_plume.models.plume.full_core import _expansion
from exhaust_plume.models.plume.full_source import Discharge, FullPlumeCase, discharge
from exhaust_plume.products._visual_full import full_preview, full_record, render_full_html
from exhaust_plume.products.full_regions import solve_full_plume
from exhaust_plume.products.plume_concentration import concentration_regions
from scripts.coverage_full import FIXTURE, _round, _source_columns, full_cases
from scripts.coverage_matrix import COVERAGE, csv_text

RATIOS = (.9, .5, .1, .01, .001, .0001)
REFINEMENTS = ((128, 193), (256, 385))
NODES, WEIGHTS = np.polynomial.legendre.leggauss(64)


def continuous_exit(case: FullPlumeCase, source: Discharge, ratio: float) -> tuple[float, float]:
  """Integrate the parallel launch over annular mass analytically.

  Let t² be log(exit density / density) and b = sqrt(1 + slope²).
  At a given station let V be total speed and q = (p−pa)/rho.
  The uniform initial mass distribution in squared radius integrates
  axial speed to 2V/(b+1) and its reciprocal to B/V, where
  B = (2/3)(b²+b+1)/(b+1). Solve J=2V/(b+1)+qB/V for b. Differentiate
  with respect to t² to obtain dR/dx = slope and integrate dx/dt.
  """
  if source.lip_slope:
    raise ValueError('Analytical check requires a parallel exit')
  ####
  gas = case.gas
  t = .5*sqrt(-log(ratio))*np.r_[NODES+1, 2.]
  y = t*t
  v0 = source.speed_mps
  rt0 = source.pressure_Pa/source.density_kgpm3
  pa = case.ambient_pressure_Pa/source.density_kgpm3
  q0 = rt0-pa
  g = gas.gamma
  delta_t = np.expm1(-(g-1)*y)
  v = np.sqrt(v0*v0-2*g/(g-1)*rt0*delta_t)
  dv = -2*g/(g-1)*rt0*delta_t/(v+v0)
  slope_v = g*rt0*(1+delta_t)/v
  dq = rt0*delta_t-pa*np.expm1(y)
  slope_q = -(g-1)*rt0*(1+delta_t)-pa*np.exp(y)
  # Shift the quadratic to h=b−1, rationalizing the small root near the lip.
  c = (2/3)*(q0+dq)/v
  slope_c = ((2/3)*slope_q-c*slope_v)/v
  linear = 3*c-(v0+q0/v0)
  constant = 2*(dv*(1-q0/(v*v0))+dq/v)
  h = 2*constant/(-linear+np.sqrt(linear**2-4*c*constant))
  b = 1+h
  angular = b*b+b+1
  slope_b = -(slope_c*angular+2*slope_v)/(2*c*h+linear)
  slope_log_area = 1-slope_v/v+slope_b*((2*b+1)/angular-1/(b+1))
  rad = source.diameter_m/2*np.sqrt(v0*np.exp(y)*(2/3)*angular/((b+1)*v))
  differential = rad*t*slope_log_area/np.sqrt(h*(2+h))
  distance = .5*t[-1]*float(differential[:-1]@WEIGHTS)
  return distance, float(2*rad[-1])
####


def windows():
  """Use a single solve where the two requested winds share a straight launch."""
  fixture = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  for _, height, base in full_cases(fixture.march):
    kn = base.ambient_knudsen
    if kn is None or kn > base.knudsen_limit:
      case = base.model_copy(update={'case_id': base.case_id+'-still', 'wind_mps': (0., 0., 0.)})
      yield base.case_id, height, case
    ####
  ####
####


def refinement(case: FullPlumeCase, source: Discharge, ratio: float, length: float, width: float):
  """Vary both quadratures and compare parallel exits to the continuous angular integral."""
  sizes = []
  for rings, stations in REFINEMENTS:
    settings = case.march.model_copy(update={'rings': rings})
    dense = case.model_copy(update={'march': settings, 'verification_rings': ()})
    result = _expansion(dense, discharge(dense), ratio, stations=stations)
    sizes.append((float(result.x_m[-1]), 2*float(result.outer_radius_m[-1, -1])))
  ####
  exact = None if source.lip_slope else continuous_exit(case, source, ratio)
  checks = [*sizes, exact] if exact is not None else sizes
  if not all(isfinite(a) and isfinite(b) and a > 0 and b > 0 for a, b in checks):
    raise ValueError('Nonphysical expansion reference')
  ####
  return {
    'length_128_m': sizes[0][0], 'diameter_128_m': sizes[0][1],
    'length_256_m': sizes[1][0], 'diameter_256_m': sizes[1][1],
    'integral_length_m': exact[0] if exact else None, 'integral_diameter_m': exact[1] if exact else None,
    'relative_length_change': max(abs(length/a-1) for a, _ in checks),
    'relative_diameter_change': max(abs(width/b-1) for _, b in checks),
  }
####


def window_record(name, height, case, plots, samples):
  flow = solve_full_plume(case)
  source = flow.core.source
  requested = case.extent.free_density_ratio
  target = (case.ambient_pressure_Pa/source.pressure_Pa)**(1/case.gas.gamma)
  ratio = max(requested, target)
  core = flow.core.sections
  if flow.core.route != 'free' or core is None or flow.end_m is not None or flow.shock_end_m is not None:
    raise ValueError('Unexpected flow regime for '+case.case_id)
  ####
  # Preserve pressure-limited attempts. A different stop needs its own
  # treatment, e.g. the local jet becoming rarefied before either limit.
  expected = 'density-window' if requested > target else 'ambient-pressure'
  if flow.stop != expected or flow.audit.maximum_error > 1.e-7:
    raise ValueError('Check extent and fluxes for '+case.case_id)
  ####
  if not (np.all(np.diff(core.density_kgpm3[:, 0]) < 0)
          and np.allclose(core.density_kgpm3[-1], ratio*source.density_kgpm3, rtol=1.e-8, atol=0.)
          and np.allclose(core.static_pressure_Pa[-1], ratio**case.gas.gamma*source.pressure_Pa, rtol=1.e-8, atol=0.)
          and np.allclose(core.static_temperature_K[-1], ratio**(case.gas.gamma-1)*source.temperature_K, rtol=1.e-8, atol=0.)):
    raise ValueError('Inconsistent expansion state for '+case.case_id)
  ####
  length, width = float(core.x_m[-1]), float(2*core.outer_radius_m[-1, -1])
  checks = refinement(case, source, ratio, length, width)
  regions = concentration_regions(flow)
  record = full_record(flow, regions=regions)
  if not isclose(record['retained']['maximum_diameter_m'], width) or record['maximum_core_knudsen'] > case.knudsen_limit:
    raise ValueError('Inadmissible section for '+case.case_id)
  ####
  for key in ('mass', 'energy', 'momentum', 'exhaust'):
    record['audit'][key] = max(record['audit'][key], 1.e-11)
  ####
  row = _source_columns(case, record, source, 'expansion', height, name, '')
  del row['group']
  reached = flow.stop == 'density-window'
  row.update(
    in_main_study=case.case_id == name+'-still', requested_density_ratio=requested,
    actual_density_ratio=ratio, reached_density=reached, distance_to_density_m=length if reached else None,
    retained_length_m=length, max_diameter_m=width, volume_m3=record['retained']['volume_m3'],
    terminal_density_kgpm3=float(core.density_kgpm3[-1, 0]), terminal_pressure_Pa=float(core.static_pressure_Pa[-1, 0]),
    terminal_temperature_K=float(core.static_temperature_K[-1, 0]), terminal_mach=float(core.mach[-1, 0]),
    terminal_speed_mps=record['ranges']['speed_mps'][1], low_temperature_caution=record['ranges']['temperature_K'][0] < 100.,
    maximum_core_knudsen=record['maximum_core_knudsen'], relative_error_bound=max(1.e-11, flow.audit.maximum_error),
    plume_end_m=None, shock_end_m=None, **checks,
  )
  plot = full_preview(flow, regions=regions)
  key = (plot['geometry'], plot['concentration'], str(plot['pressure']), str(plot['temperature']))
  if key not in samples:
    samples[key] = len(plots)
    plots.append(plot)
  ####
  record['expansion'] = dict(actual_density_ratio=ratio, **checks)
  del record['claim_limits']
  config = record.pop('config')
  return _round(row), dict(_round(record), plot=samples[key], config=config, suite='expansion', source_id=name, height_km=height)
####


def build():
  rows, records, plots, samples = [], [], [], {}
  for name, height, source in windows():
    for ratio in RATIOS:
      row, record = window_record(name, height, source.with_density_window(ratio), plots, samples)
      rows.append(row)
      records.append(record)
    ####
  ####
  if not plots or len({r['case_id'] for r in rows}) != len(rows):
    raise ValueError('Empty or duplicate expansion study')
  ####
  return {
    COVERAGE/'expansion_v1.csv': csv_text(rows),
    COVERAGE/'expansion.html': render_full_html(records, plots),
  }
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Check fresh solves without writing')
  args = parser.parse_args()
  for path, data in build().items():
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != data:
        raise SystemExit(f'{path.name} is stale. Run python3 -m scripts.coverage_expansion')
      ####
    else:
      path.write_text(data, encoding='utf-8', newline='\n')
    ####
  ####
  print('Expansion windows, regional states and independent size checks are synchronized.')
####


if __name__ == '__main__':
  main()
####
