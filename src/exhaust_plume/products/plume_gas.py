"""Frozen stream labels and ideal-gas enthalpy for the full plume.

The two input gases have constant heat capacities. Species names are passive
mass labels. They do not set the thermodynamic coefficients. Unspecified
fractions remain unnamed, including in mixtures with a fully named stream.
"""

from __future__ import annotations

from math import fsum, hypot, isclose, isfinite, sqrt

import numpy as np

from exhaust_plume.models.plume.full_source import FullPlumeCase
from exhaust_plume.products.full_regions import PlumeFlow, RegionState, _layer_values
from exhaust_plume.util.physical_constants import R_GAS_CONSTANT


def stream_basis(case: FullPlumeCase) -> dict:
  """Coefficients in exhaust and ambient order for linear mass mixing."""
  gases = (case.gas, case.ambient_gas)
  cp = [g.specific_heat_pressure_JpkgK for g in gases]
  h0 = [cp[0]*case.total_temperature_K, cp[1]*case.ambient_temperature_K+.5*case.wind_speed**2]
  fractions = [{s.species: s.mass_fraction for s in g.species_mass_fractions} for g in gases]
  labels = sorted(set(fractions[0]) | set(fractions[1]))
  return {
    'streams': ['exhaust', 'ambient'],
    'specific_heat_pressure_JpkgK': cp,
    'specific_gas_constant_JpkgK': [g.specific_gas_constant_JpkgK for g in gases],
    'total_enthalpy_Jpkg': h0,
    'species': labels,
    'species_mass_fractions': [[f.get(label, 0.) for label in labels] for f in fractions],
    'unnamed_mass_fraction': [0. if f else 1. for f in fractions],
  }
####


def _blend(basis, key, exhaust, ambient):
  a, b = basis[key]
  return exhaust*a+ambient*b
####


def _labels(basis, exhaust, ambient):
  a, b = basis['species_mass_fractions']
  named = {label: exhaust*x+ambient*y for label, x, y in zip(basis['species'], a, b, strict=True)}
  unnamed = _blend(basis, 'unnamed_mass_fraction', exhaust, ambient)
  if not isclose(fsum(named.values())+unnamed, exhaust+ambient, rel_tol=1.01e-10):
    raise ValueError('The two mass streams do not close over their species labels')
  ####
  return named, unnamed
####


def _thermal(basis, exhaust, temperature, speed_sq):
  """Use mixture R and cp. Blending the two heat-capacity ratios is inconsistent."""
  cp = _blend(basis, 'specific_heat_pressure_JpkgK', exhaust, 1.-exhaust)
  gas_constant = _blend(basis, 'specific_gas_constant_JpkgK', exhaust, 1.-exhaust)
  gamma = cp/(cp-gas_constant)
  h0 = cp*temperature+.5*speed_sq
  return cp, gas_constant, gamma, h0
####


def point_gas(case: FullPlumeCase, state: RegionState) -> dict:
  """Resolve a sampled state, including any radial kinetic energy in the nozzle frame."""
  basis = stream_basis(case)
  f = state.exhaust_mass_fraction
  if not 0. <= f <= 1.:
    raise ValueError('A sampled gas needs a valid exhaust mass fraction')
  ####
  speed = hypot(state.streamwise_velocity_mps, state.radial_velocity_mps)
  cp, r, gamma, h0 = _thermal(basis, f, state.temperature_K, speed**2)
  named, unnamed = _labels(basis, f, 1.-f)
  if (not isclose(h0, _blend(basis, 'total_enthalpy_Jpkg', f, 1.-f), rel_tol=1.e-7)
      or not isclose(state.pressure_Pa, state.density_kgpm3*r*state.temperature_K, rel_tol=1.e-7)
      or not isclose(speed, state.mach*sqrt(gamma*r*state.temperature_K), rel_tol=1.e-7, abs_tol=1.e-10)):
    raise ValueError('Sampled state disagrees with the supplied gas and stream conditions')
  ####
  return {
    'species_mass_fractions': named, 'unnamed_mass_fraction': unnamed,
    'specific_heat_pressure_JpkgK': cp, 'specific_gas_constant_JpkgK': r,
    'gamma': gamma, 'molar_mass_kg_per_mol': R_GAS_CONSTANT/r, 'speed_of_sound_mps': sqrt(gamma*r*state.temperature_K),
    'static_enthalpy_Jpkg': cp*state.temperature_K, 'total_enthalpy_Jpkg': h0, 'total_temperature_K': h0/cp,
  }
####


def region_gas(case: FullPlumeCase, region: dict) -> dict:
  """Integrate passive labels, total enthalpy and internal plus kinetic energy.

  Both the species weights and stagnation enthalpy are affine in the
  conserved tracer. Therefore the two stream masses suffice. To obtain
  internal plus kinetic energy, subtract the pressure integral using the
  region's volume-weighted mean static pressure.
  """
  total, exhaust = region['gas_mass_kg'], region['exhaust_mass_kg']
  if not (isfinite(total) and total > 0. and 0. <= exhaust <= total):
    raise ValueError('Inconsistent stream masses in gas inventory')
  ####
  ambient = total-exhaust
  basis = stream_basis(case)
  named, unnamed = _labels(basis, exhaust, ambient)
  h0 = _blend(basis, 'total_enthalpy_Jpkg', exhaust, ambient)
  pv = region['volume_m3']*region['fields']['pressure_Pa'][1]
  if not (0. < pv < h0 and isfinite(h0)):
    raise ValueError('Inconsistent pressure integral in gas inventory')
  ####
  return {
    'ambient_mass_kg': ambient, 'species_mass_kg': named, 'unnamed_mass_kg': unnamed,
    'total_enthalpy_J': h0, 'internal_plus_kinetic_energy_J': h0-pv,
  }
####


def audit_gas(flow: PlumeFlow) -> dict:
  """Check each occupied annulus, independently of the section flux sum."""
  basis, s = stream_basis(flow.case), flow.sections
  peak = np.zeros(3)
  count = 0

  def check(f, temperature, pressure, density, mach, speed_sq):
    nonlocal count
    if not temperature.size:
      return
    ####
    if np.any((f < 0.) | (f > 1.)):
      raise ValueError('Invalid exhaust fraction in gas field')
    ####
    _, r, gamma, h0 = _thermal(basis, f, temperature, speed_sq)
    reference = _blend(basis, 'total_enthalpy_Jpkg', f, 1.-f)
    errors = (
      density*r*temperature/pressure-1.,
      (mach*np.sqrt(gamma*r*temperature)-np.sqrt(speed_sq))/np.sqrt(gamma*r*temperature),
      h0/reference-1.,
    )
    for i, error in enumerate(errors):
      if not np.isfinite(error).all():
        raise ValueError('Nonfinite gas error')
      ####
      peak[i] = max(peak[i], float(abs(error).max()))
    ####
    count += temperature.size
  ####

  core = flow.core.sections
  if core is not None:
    n = int(np.count_nonzero(s.core_radius_m > 0.))
    for i in range(0, n, 256):
      sl = slice(i, min(i+256, n))
      check(1., core.static_temperature_K[sl], core.static_pressure_Pa[sl], core.density_kgpm3[sl],
            core.mach[sl], core.axial_velocity_mps[sl]**2+core.radial_velocity_mps[sl]**2)
    ####
  ####
  if flow.profile is None:
    occupied = (s.layer_mass_flow_kgps > 0.)[:, None]
  else:
    occupied = np.diff(flow.profile.outer_radius_m, axis=1, prepend=s.core_radius_m[:, None]) > 0.
  ####
  if np.any(occupied):
    def field(key):
      return _layer_values(flow, key)[occupied]
    ####
    check(field('exhaust_fraction'), field('temperature_K'), flow.case.ambient_pressure_Pa, field('density_kgpm3'),
          field('mach'), field('speed_mps')**2)
  ####
  if not count or peak.max() > 1.e-7:
    raise ValueError(f'Local gas consistency failed at {flow.case.case_id} ({peak})')
  ####
  return {'occupied_states': int(count), 'relative_pressure': float(peak[0]),
          'absolute_mach': float(peak[1]), 'relative_total_enthalpy': float(peak[2])}
####


__all__ = ('audit_gas', 'point_gas', 'region_gas', 'stream_basis')
