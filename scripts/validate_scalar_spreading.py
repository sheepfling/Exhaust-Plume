"""Check downstream dilution against two published straight-jet concentration fits.

Use the reported fit inside the measured interval. The 1% endpoint is
a prediction only. Keep coefficient sensitivity separate from evidence.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import expm1, isclose, pi, sqrt
from pathlib import Path
from statistics import fmean
from typing import Any

from scipy.constants import inch
from scipy.optimize import brentq

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import ThroatConfiguration
from exhaust_plume.models.plume.full_source import AlignedMixing, ConvergentNozzle, FullPlumeCase, PlumeMixing
from exhaust_plume.models.shock_train import AnnularSettings
from exhaust_plume.products.full_regions import sample_sr, solve_full_plume
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_gas import audit_gas

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT/'docs/validation/supplements/dowling_round_jets_v1'
PROTOCOL = DIR/'protocol.json'
RESULT = DIR/'comparison.json'


def launch(protocol, spec, corrected, shear, nodes, stations):
  """Prescribe the unchoked exit from the measured speed, diameter and gas pair."""
  source = protocol['source_model']
  options = protocol['controls']
  nozzle, ambient = (CaloricallyPerfectGas(gamma=g, molar_mass_kg_per_mol=.001*m)
                     for g, m in zip(spec['assumed_gamma'], spec['molar_mass_gpmol'], strict=True))
  diameter = spec['exit_in']*inch
  if corrected:
    ratio = nozzle.molar_mass_kg_per_mol/ambient.molar_mass_kg_per_mol
    diameter *= spec['momentum_over_exit']/sqrt(ratio)
  ####
  outlet = ConvergentNozzle(family='circular-convergent', throat=ThroatConfiguration(area_m2=pi*diameter**2/4))
  pa, ta = source['pressure_Pa'], source['temperature_K']
  speed = spec['exit_mps']
  t0 = ta+.5*speed**2/nozzle.specific_heat_pressure_JpkgK
  p0 = pa*(t0/ta)**(nozzle.gamma/(nozzle.gamma-1))
  settings = PlumeMixing(shear_coefficient=shear, crossflow_coefficient=1.,
                         initial_development=options['initial_development'],
                         development_diameters=options['development_diameters'])
  profile = AlignedMixing(nodes=nodes, concentration_edges=tuple(options['levels']), rim_fraction=options['rim_fraction'])
  mode = 'momentum' if corrected else 'physical'
  case = FullPlumeCase(
    case_id=f"dowling-{spec['reynolds']}-{mode}-{shear}-{nodes}-{stations}", geometry=outlet, gas=nozzle,
    total_pressure_Pa=p0, total_temperature_K=t0, ambient_gas=ambient, ambient_pressure_Pa=pa, ambient_temperature_K=ta,
    march=AnnularSettings(rings=64, radial_relaxation=.25), tail_stations=stations, mixing=settings, profile=profile,
  )
  flow = solve_full_plume(case)
  e = flow.core.source
  if (flow.core.route != 'subsonic' or e.branch != 'unchoked' or flow.end_m is None or e.pressure_Pa != pa
      or not isclose(e.speed_mps, speed, rel_tol=1.e-9) or not isclose(e.temperature_K, ta, rel_tol=1.e-9)
      or not isclose(e.diameter_m, diameter) or flow.profile is None or flow.shock_end_m != 0.):
    raise ValueError('Could not reproduce the straight pressure-matched source')
  ####
  audit_gas(flow)
  return flow
####


def reported_crossing(spec, level):
  """Allow a reference crossing only within the measured span, including the K variation."""
  fit = spec['decay']
  shift = spec['decay_plus_minus']
  points = [spec['origin_D']+k*spec['momentum_over_exit']/level for k in (fit-shift, fit, fit+shift)]
  if points[0] < min(spec['x_over_D']) or points[-1] > max(spec['x_over_D']):
    return None
  ####
  return points
####


def analytical_dilution(flow, x_m):
  """For a pressure-matched, still top-hat discharge the density cancels from dm/dx.

  Integrate the developing shear term with respect to physical distance.
  This test uses only the inlet, ambient and mixing assumptions.
  """
  e, case = flow.core.source, flow.case
  law = case.mixing
  if (case.wind_speed or e.pressure_Pa != case.ambient_pressure_Pa or e.lip_slope
      or flow.core.route not in ('subsonic', 'matched') or x_m < 0.):
    raise ValueError('Expected a still pressure-matched parallel jet and a nonnegative distance')
  ####
  rho = case.ambient_gas.density_from_pressure_temperature(case.ambient_pressure_Pa, case.ambient_temperature_K)
  equivalent = e.diameter_m*sqrt(e.density_kgpm3/rho)
  scale = law.development_diameters*e.diameter_m
  integral = x_m+(1.-law.initial_development)*scale*expm1(-x_m/scale)
  return 1.+4.*law.shear_coefficient*integral/equivalent
####


def analytical_crossing(flow, fraction):
  """Downstream crossing of a specified peak in the continuous layer profile."""
  profile = flow.case.profile
  if profile is None or not 0 < fraction < 1:
    raise ValueError('Expected a radial profile and a fraction between zero and one')
  ####
  target = 2./((1.+profile.rim_fraction)*fraction)
  end = float(flow.sections.arc_m[-1])
  if analytical_dilution(flow, end) < target*(1.-1.e-8):
    return None
  ####
  return brentq(lambda x: analytical_dilution(flow, x)-target, 0., end*(1.+2.e-8))
####


def _errors(differences):
  return dict(bias=fmean(differences), rms=sqrt(fmean(v*v for v in differences)))
####


def compare(protocol, spec, corrected, shear, nodes, stations):
  flow = launch(protocol, spec, corrected, shear, nodes, stations)
  d = spec['exit_in']*inch
  fitted = reported_crossing(spec, .10)
  if fitted is None:
    raise ValueError('10% is outside the registered measurement range')
  ####
  limits, deviations = {}, []
  for cut in concentration_regions(flow, tuple(protocol['controls']['levels'])):
    length = analytical_crossing(flow, cut.mass_fraction)
    if length is None:
      raise ValueError('Model ends before the concentration boundary')
    ####
    deviations.append(abs(cut.last_arc_m-length)/length)
    limits[str(cut.mass_fraction)] = cut.last_arc_m/d
  ####
  if max(deviations) > 1.e-7:
    raise ValueError('The concentration grid disagrees with the integrated shear law')
  ####
  samples = []
  width_errors, center_errors = [], []
  for x_d in spec['x_over_D']:
    state = sample_sr(flow, d*x_d, 0.)
    if state is None:
      raise ValueError('Measurement outside modeled axial range')
    ####
    center = state.exhaust_mass_fraction
    radius = concentration_regions(flow, (.5*center,))[0].radius_at(d*x_d)
    samples.append(dict(x_D=x_d, center=center, half_radius_D=radius/d))
    offset = x_d-spec['origin_D']
    center_errors.append(center-spec['decay']*spec['momentum_over_exit']/offset)
    if spec['reynolds'] == 5000:
      width_errors.append(radius/d-protocol['half_width']['eta']*offset)
    ####
  ####
  return dict(
    diameter='momentum' if corrected else 'physical', shear=shear, rings=nodes, stations=stations,
    modeled_diameter_m=flow.core.source.diameter_m, length_D=limits, samples=samples,
    length_10_relative_error=limits['0.1']/fitted[1]-1., center_fraction_errors=_errors(center_errors),
    half_radius_errors_D=_errors(width_errors) if width_errors else None,
    analytical_length_error_bound=max(1.e-8, *deviations), balance_error_bound=max(1.e-11, flow.audit.maximum_error),
  )
####


def check_velocities(rules):
  """Apply the shear trials to the existing Mach 2.22 and Mach 2 survey coordinates.

  This follow-up is a check for adverse changes on known experiments.
  The initial mixing comparison and its registered 32-ring score stay unchanged.
  """
  from scripts import validate_mixing_profiles as velocity

  data = velocity.PROTOCOL.read_bytes()
  params = json.loads(data)
  eggers = velocity._load(params['development'], velocity.load_nasa_eggers_subset)
  thx5 = velocity._load(params['transfer'], velocity.load_nasa_thx5_subset)
  ta = thx5.temperature.stations[0].points[0].ambient_reference
  planes = [thx5.piv.nearest_plane(s.x_over_d) for s in thx5.temperature.stations]
  results = []
  for shear in (rules['reference_shear'], *rules['shear_sensitivity']):
    controls = dict(params, shear_coefficient=shear)
    for nodes, stations in [(params['radial_nodes'], None), rules['atlas_trial']]:
      cases = []
      for group in ('development', 'transfer'):
        flow = velocity.launch(controls, group, nodes, ambient=ta)
        if stations is not None:
          source = flow.case.with_mixing_resolution(nodes, stations).with_concentration_edges(tuple(rules['levels']))
          flow = solve_full_plume(source)
        ####
        cases.append(flow)
      ####
      dev = velocity._eggers(eggers, cases[0])
      test = velocity._thx5(thx5, cases[1], planes)
      results.append(dict(shear=shear, aligned=stations is not None, rings=nodes,
                          stations=stations or params['tail_stations'], eggers=dev['scores'], thx5=test['scores']))
    ####
  ####
  return dict(protocol_sha256=sha256(data).hexdigest(), trials=results)
####


def study(protocol: bytes) -> dict[str, Any]:
  params = json.loads(protocol)
  scale = params['half_width']
  for fit in scale['figure_checks']:
    a, b = fit['x_limits_px']
    eta = (fit['x_px']-a)/(b-a)*scale['eta_limits'][1]
    lo, hi = scale['reading_range']
    if not lo <= eta <= hi:
      raise ValueError('Inconsistent normalized half-width reading')
    ####
  ####
  rules = params['controls']
  results = []
  for spec in params['cases']:
    trials = [
      compare(params, spec, corr, shear, n, k)
      for corr in (False, True)
      for shear in (rules['reference_shear'], *rules['shear_sensitivity'])
      for n, k in rules['aligned_ring_and_station_trials']
    ]
    results.append(dict(reynolds=spec['reynolds'], reference_10_D=reported_crossing(spec, .1), trials=trials))
  ####
  return dict(schema='full-plume-scalar-results-v1', protocol_sha256=sha256(protocol).hexdigest(),
              production_claim_allowed=False, cases=results, velocity_check=check_velocities(rules))
####


def render(report):
  """Allow last-bit solver variation, keep the comparison and grid checks distinct."""
  def reduce_numbers(x):
    if isinstance(x, float):
      return float(f'{x:.8g}')
    ####
    if isinstance(x, dict):
      return {k: reduce_numbers(v) for k, v in x.items()}
    ####
    if isinstance(x, list):
      return [reduce_numbers(v) for v in x]
    ####
    return x
  ####
  return json.dumps(reduce_numbers(report), indent=2, allow_nan=False)+'\n'
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  parser.add_argument('--thesis', type=Path, help='verify a local copy against the registered source')
  args = parser.parse_args()
  protocol = PROTOCOL.read_bytes()
  if args.thesis and sha256(args.thesis.read_bytes()).hexdigest() != json.loads(protocol)['source']['sha256']:
    raise SystemExit('Wrong source document')
  ####
  report = study(protocol)
  body = render(report)
  if args.check:
    if RESULT.read_text(encoding='utf-8') != body:
      raise SystemExit('Stale straight-jet scalar comparison')
    ####
  else:
    RESULT.write_text(body, encoding='utf-8')
  ####
  for group in report['cases']:
    ref = group['reference_10_D'][1]
    for trial in group['trials']:
      if trial['rings'] == 128 and trial['diameter'] == 'physical':
        predicted = trial['length_D']['0.1']
        print(f"Re {group['reynolds']}, shear {trial['shear']:.3f}, length {predicted:.2f} D, reported fit {ref:.2f} D")
      ####
    ####
  ####
####


if __name__ == '__main__':
  main()
####
