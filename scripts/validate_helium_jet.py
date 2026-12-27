"""Check far-field dilution, velocity and spreading in the measured range of a light jet."""

from __future__ import annotations

import argparse
from functools import lru_cache
from hashlib import sha256
import json
from math import isclose, pi, sqrt
from statistics import fmean

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.gas import CaloricallyPerfectGas, SpeciesMassFraction
from exhaust_plume.models.nozzle import ThroatConfiguration
from exhaust_plume.models.plume.full_plume import PlumeFlow, solve_full_plume
from exhaust_plume.models.plume.full_source import AlignedMixing, ConvergentNozzle, FullPlumeCase, PlumeMixing
from exhaust_plume.models.shock_train import AnnularSettings
from exhaust_plume.products.full_regions import sample_sr
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_gas import audit_gas
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.validate_scalar_spreading import analytical_crossing, analytical_dilution

BASE = COVERAGE.parent/'validation/supplements/helium_jet_v1'
PROTOCOL = BASE/'protocol.json'
RESULT = BASE/'comparison.json'
AXIS = BASE/'stations.csv'
REGIONS = BASE/'regions.csv'
PROFILE = BASE/'profiles.csv'


def launch(plan, shear, nodes, stations) -> FullPlumeCase:
  """Match the reported bulk speed and density ratio with an unchoked inlet."""
  jet, model, controls = plan['jet'], plan['assumptions'], plan['controls']
  air = CaloricallyPerfectGas.dry_air()
  gas = CaloricallyPerfectGas(
    gamma=5./3., molar_mass_kg_per_mol=air.molar_mass_kg_per_mol/jet['air_over_exit_density'],
    species_mass_fractions=(SpeciesMassFraction(species='helium', mass_fraction=1.),),
  )
  outlet = ConvergentNozzle(family='circular-convergent',
                            throat=ThroatConfiguration(area_m2=pi*jet['diameter_m']**2/4.))
  te = model['ambient_K']
  t0 = te+.5*jet['speed_mps']**2/gas.specific_heat_pressure_JpkgK
  p0 = model['ambient_Pa']*(t0/te)**(gas.gamma/(gas.gamma-1.))
  return FullPlumeCase(
    case_id=f'helium-{shear:g}-{nodes}-{stations}', geometry=outlet, gas=gas, ambient_gas=air,
    total_temperature_K=t0, total_pressure_Pa=p0, ambient_pressure_Pa=model['ambient_Pa'], ambient_temperature_K=te,
    march=AnnularSettings(rings=64, radial_relaxation=.25), tail_stations=stations,
    mixing=PlumeMixing(shear_coefficient=shear), profile=AlignedMixing(
      nodes=nodes, rim_fraction=controls['rim_fraction'], concentration_edges=tuple(controls['concentrations']),
    ),
  )
####


def _source_check(flow: PlumeFlow, plan):
  case, e = flow.case, flow.core.source
  jet = plan['jet']
  rho = case.ambient_gas.density_from_pressure_temperature(case.ambient_pressure_Pa, case.ambient_temperature_K)
  if (flow.core.route != 'subsonic' or flow.end_m is None or flow.shock_end_m != 0.
      or case.wind_speed or e.pressure_Pa != case.ambient_pressure_Pa or e.lip_slope
      or not isclose(e.speed_mps, jet['speed_mps']) or not isclose(e.diameter_m, jet['diameter_m'])
      or not isclose(case.ambient_temperature_K, e.temperature_K)
      or not isclose(rho/e.density_kgpm3, jet['air_over_exit_density'])
      or not flow.audit.maximum_error <= plan['controls']['flux_limit']):
    raise ValueError('Invalid unchoked helium control at '+case.case_id)
  ####
  audit_gas(flow)
####


def fit_distance(jet, fraction):
  """No target for any crossing outside the instrumented section of the jet."""
  x = 1./(fraction*jet['inverse_fraction_slope'])
  start, end = jet['axis_interval_D']
  return x if start <= x <= end else None
####


def regions(flow: PlumeFlow, plan):
  jet = plan['jet']
  d = jet['diameter_m']
  for cut in concentration_regions(flow, tuple(plan['controls']['concentrations'])):
    fraction = cut.mass_fraction
    integrated = analytical_crossing(flow, fraction)
    if not integrated or not isclose(cut.last_arc_m, integrated, rel_tol=1.e-7):
      raise ValueError('Aligned endpoint disagrees with the integrated shear law')
    ####
    target = fit_distance(jet, fraction)
    length = cut.last_arc_m/d
    yield dict(fraction=fraction, path_m=cut.last_arc_m, path_D=length, max_width_m=float(2*cut.radius_m.max()),
               fit_path_D=target, relative_error=length/target-1. if target else None)
  ####
####


def stations(flow: PlumeFlow, plan):
  """Use the same owner rules and radial boundaries as the gas product."""
  jet = plan['jet']
  d = jet['diameter_m']
  start, end = jet['axis_interval_D']
  lo, hi = jet['radial_interval_D']
  for ratio in range(start, end+1, plan['controls']['axis_step_D']):
    x = ratio*d
    state = sample_sr(flow, x, 0.)
    if not state or state.streamwise_velocity_mps <= 0.:
      raise ValueError('Plume ends before the measurement')
    ####
    speed = state.streamwise_velocity_mps/jet['speed_mps']
    fraction = state.exhaust_mass_fraction
    if not isclose(fraction, speed, rel_tol=1.e-9):
      raise ValueError('Recheck the common scalar and speed shape in this control')
    ####
    # The native model uses one profile for both normalized fields. This
    # identity is specific to the still, unchoked control with no core.
    width = concentration_regions(flow, (.5*fraction,))[0].radius_at(x)/x if lo <= ratio <= hi else None
    yield dict(x_D=ratio, x_m=x, fraction=fraction, speed_ratio=speed, fraction_over_speed=fraction/speed,
               fit_fraction=1./(jet['inverse_fraction_slope']*ratio), fit_speed_ratio=1./(jet['inverse_speed_ratio_slope']*ratio),
               half_fraction_radius_over_x=width, half_velocity_radius_over_x=width,
               surveyed_fraction_radius_over_x=jet['half_fraction_radius_over_x'] if width else None,
               surveyed_velocity_radius_over_x=jet['half_velocity_radius_over_x'] if width else None)
  ####
####


@lru_cache(maxsize=1)
def _nodes():
  return np.polynomial.legendre.leggauss(64)
####


def dilute_section(flow: PlumeFlow, x: float, exponent: float):
  """Use q proportional to speed and uniform in cumulative flowing mass.

  In the fully mixed part of the jet the plateau has vanished. The mean
  source fraction b and velocity b Ue then fix both peak amplitudes.
  Changing the scalar redistributes heat and changes density, so the
  half-radii require new areas even when the speed law stays fixed.
  """
  case, e = flow.case, flow.core.source
  if (not isinstance(case.profile, AlignedMixing) or case.wind_speed or e.pressure_Pa != case.ambient_pressure_Pa
      or flow.core.route != 'subsonic' or not 0. < exponent <= 1.):
    raise ValueError('Expected a still unchoked control')
  ####
  rim = case.profile.rim_fraction
  b = 1./analytical_dilution(flow, x)
  z_peak = b*(1.+exponent)*(1.-rim)/(1.-rim**(1.+exponent))
  u_peak = 2.*b*e.speed_mps/(1.+rim)
  half = .5**(1./exponent)
  if z_peak >= 1. or u_peak >= e.speed_mps or half <= rim:
    raise ValueError('The dilute profile requires a vanishing plateau and both half-radii')
  ####
  cp, ca = (gas.specific_heat_pressure_JpkgK for gas in (case.gas, case.ambient_gas))
  r, ra = (gas.specific_gas_constant_JpkgK for gas in (case.gas, case.ambient_gas))
  h0, ha = cp*case.total_temperature_K, ca*case.ambient_temperature_K
  nodes, weights = _nodes()

  def integrate(low):
    q = low+.5*(1.+nodes)*(1.-low)
    z, u = z_peak*q**exponent, u_peak*q
    enthalpy = ha+(h0-ha)*z
    specific_heat = ca+(cp-ca)*z
    temperature = (enthalpy-.5*u*u)/specific_heat
    if not np.all(temperature > 0.):
      raise ValueError('Invalid dilute section temperature')
    ####
    rho = case.ambient_pressure_Pa/((ra+(r-ra)*z)*temperature)
    da = .5*weights*(1.-low)*e.mass_flow_kgps/(b*(1.-rim)*rho*u)
    mass = rho*u*da
    return (float(da.sum()), float(mass.sum()), float(mass@z), float(mass@u),
            float(mass@(specific_heat*temperature+.5*u*u)))
  ####

  area, mass, exhaust, impulse, energy = integrate(rim)
  expected = e.mass_flow_kgps/b
  bound = max(abs(mass/expected-1.), abs(exhaust/e.mass_flow_kgps-1.),
              abs(impulse/e.thrust_N-1.), abs((energy-(expected-e.mass_flow_kgps)*ha)/e.energy_W-1.))
  if not bound <= 1.e-8:
    raise ValueError('Dilute section violates a flux balance')
  ####
  return dict(exponent=exponent, x_D=x/e.diameter_m, fraction=z_peak, speed_ratio=u_peak/e.speed_mps,
              half_fraction_radius_over_x=sqrt(integrate(half)[0]/pi)/x,
              half_velocity_radius_over_x=sqrt(integrate(.5)[0]/pi)/x,
              diameter_m=2.*sqrt(area/pi), balance_error_bound=max(1.e-11, bound))
####


def _errors(rows, key):
  relative = [row[key]/row['fit_'+key]-1. for row in rows]
  return dict(relative_bias=fmean(relative), relative_rms=sqrt(fmean(v*v for v in relative)))
####


def compare(plan):
  jet, controls = plan['jet'], plan['controls']
  axis, cuts, profiles, cases = [], [], [], []
  for shear in controls['shears']:
    for nodes, count in controls['radial_and_axial']:
      case = launch(plan, shear, nodes, count)
      flow = solve_full_plume(case)
      _source_check(flow, plan)
      key = dict(shear=shear, nodes=nodes, stations=count, input_sha256=canonical_digest(case))
      points = list(stations(flow, plan))
      limits = list(regions(flow, plan))
      axis.extend(dict(key, **p) for p in points)
      cuts.extend(dict(key, **r) for r in limits)
      widths = [p['half_fraction_radius_over_x'] for p in points if p['half_fraction_radius_over_x'] is not None]
      cases.append(dict(key, center_fraction=_errors(points, 'fraction'), speed_ratio=_errors(points, 'speed_ratio'),
                        mean_half_radius_over_x=fmean(widths), balance_error_bound=max(1.e-11, flow.audit.maximum_error),
                        mixing_end_m=flow.end_m, one_percent_m=limits[-1]['path_m']))
    ####
    for point in points:
      x = point['x_m']
      if x is None:
        raise ValueError('Missing station coordinate')
      ####
      for power in (1., .7):
        variant = dilute_section(flow, x, power)
        profiles.append(dict(shear=shear, **variant))
      ####
    ####
  ####
  summary = dict(production_claim_allowed=False, observed_one_percent_D=fit_distance(jet, .01),
                 fit_fraction_at_last_station=1./(jet['axis_interval_D'][1]*jet['inverse_fraction_slope']),
                 fit_fraction_over_speed=jet['inverse_speed_ratio_slope']/jet['inverse_fraction_slope'],
                 half_radius_ratio=jet['half_fraction_radius_over_x']/jet['half_velocity_radius_over_x'], cases=cases)
  return {AXIS: csv_text(_round(axis)), REGIONS: csv_text(_round(cuts)), PROFILE: csv_text(_round(profiles))}, summary
####


def build():
  spec = PROTOCOL.read_bytes()
  files, summary = compare(json.loads(spec))
  report = dict(protocol_sha256=sha256(spec).hexdigest(),
                sha256={path.name: sha256(raw.encode()).hexdigest() for path, raw in files.items()}, **_round(summary))
  return {**files, RESULT: json.dumps(report, indent=2, allow_nan=False)+'\n'}
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Repeat all jet and profile checks')
  args = parser.parse_args()
  for path, content in build().items():
    if args.check:
      if content != path.read_text(encoding='utf-8'):
        raise ValueError('Stale helium comparison at '+path.name)
      ####
    else:
      path.write_text(content, encoding='utf-8', newline='\n')
    ####
  ####
  print('Checked dilute jet concentrations, velocities, widths and section balances.')
####


if __name__ == '__main__':
  main()
####
