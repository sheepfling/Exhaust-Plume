"""A finite mixed-jet profile built from fluxes, in cumulative mass coordinates.

All states are pressure matched. A uniform inner plateau may persist. Outside
it, source fraction falls linearly with cumulative mixed mass. A constant
density still jet then has a Gaussian velocity tail in squared radius. A
finite concentration contrast defines the rim instead of an infinite tail.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import log, pi
from typing import TYPE_CHECKING

import numpy as np

from exhaust_plume.models.plume.full_source import Discharge, FullPlumeCase, RadialMixing

if TYPE_CHECKING:
  from exhaust_plume.models.plume.full_plume import PlumeSections
####


@dataclass(frozen=True, eq=False)
class LayerRings:
  """Outer radii, primitive fields and local exhaust concentrations by station."""

  outer_radius_m: np.ndarray
  temperature_K: np.ndarray
  density_kgpm3: np.ndarray
  velocity_mps: np.ndarray
  mach: np.ndarray
  exhaust_fraction: np.ndarray

  def __post_init__(self):
    for v in vars(self).values():
      if v.shape != self.outer_radius_m.shape or not np.isfinite(v).all():
        raise ValueError('Inconsistent radial plume fields')
      ####
      v.flags.writeable = False
    ####
  ####
####


@lru_cache(maxsize=32)
def _quadrature(n: int, edge: float):
  """Trapezoidal weights for the linear part, clustered toward the rim."""
  ratio = np.geomspace(1., edge, n)
  interval = -np.diff(ratio)/(1-edge)
  weights = .5*(np.r_[interval, 0.] + np.r_[0., interval])
  ratio.flags.writeable = weights.flags.writeable = False
  return ratio, weights
####


def concentration(profile: RadialMixing, mean: np.ndarray):
  """Return the concentration and mass share of each ring.

  Without a plateau the peak is the specified mean divided by the
  mean of the linear ramp. Larger means require a plateau of pure gas.
  Add its mass to the inner node of the quadrature, whose value is one.
  """
  ratio, weight = _quadrature(profile.nodes, profile.rim_fraction)
  critical = .5*(1+profile.rim_fraction)
  peak = np.minimum(1., mean/critical)
  ramp = np.clip((1-mean)/(1-critical), 0., 1.)
  fractions = peak[..., None]*ratio
  shares = ramp[..., None]*weight
  shares[..., 0] += 1-ramp
  # At an unmixed inlet the entire disk is uniform. Assign positive
  # areas to every node, avoiding empty annuli at that single station.
  pure = mean >= 1.
  fractions[pure] = 1.
  shares[pure] = weight
  return fractions, shares
####


def radial_layer(case: FullPlumeCase, source: Discharge, s: PlumeSections) -> LayerRings | None:
  """Project the incoming flows on the tangent and honor the net layer impulse."""
  profile = case.profile
  wet = s.layer_mass_flow_kgps > 0
  if profile is None or not wet.any():
    return None
  ####
  n = profile.nodes
  mean = s.layer_exhaust_fraction[wet, None]
  f, shares = concentration(profile, mean[:, 0])
  jet = source.impulse_mps*s.tangent[wet, :1]
  air = s.tangent[wet] @ np.array(case.wind_mps)[:, None]
  # While the core is present it also turns. The remaining tangential
  # momentum fixes this common multiplier. It becomes one in the tail.
  adjustment = s.layer_velocity_mps[wet, None]/(mean*jet+(1-mean)*air)
  velocity = adjustment*(f*jet+(1-f)*air)
  gas, ambient = case.gas, case.ambient_gas
  re, ra = gas.specific_gas_constant_JpkgK, ambient.specific_gas_constant_JpkgK
  cp, cpa = gas.specific_heat_pressure_JpkgK, ambient.specific_heat_pressure_JpkgK
  h0 = cp*case.total_temperature_K
  ha = cpa*case.ambient_temperature_K+.5*case.wind_speed**2
  local_cp = f*cp+(1-f)*cpa
  r = f*re+(1-f)*ra
  temperature = (f*h0+(1-f)*ha-.5*velocity**2)/local_cp
  if np.any(temperature <= 0) or np.any(velocity <= 0):
    raise ValueError('Invalid local thermodynamic or velocity state in the mixed layer')
  ####
  density = case.ambient_pressure_Pa/(r*temperature)
  mach = velocity/np.sqrt(local_cp/(local_cp-r)*r*temperature)
  increments = s.layer_mass_flow_kgps[wet, None]*shares/(pi*density*velocity)
  radius = np.repeat(s.core_radius_m[:, None], n, axis=1)
  radius[wet] = np.sqrt(s.core_radius_m[wet, None]**2+np.cumsum(increments, axis=1))
  if np.any(np.diff(radius[wet], axis=1, prepend=s.core_radius_m[wet, None]) <= 0):
    raise ValueError('Layer ring width fell below numerical resolution')
  ####

  def field(values):
    if wet.all():
      return values
    ####
    result = np.zeros_like(radius)
    result[wet] = values
    return result
  ####

  return LayerRings(radius, field(temperature), field(density), field(velocity), field(mach), field(f))
####


def _first_positive(poly: np.ndarray, left: float, right: float) -> float:
  """First open interval with a positive polynomial. Tangencies are allowed."""
  roots = np.polynomial.polynomial.polyroots(poly)
  points = [left]+sorted(float(z.real) for z in roots if abs(z.imag) < 1.e-10 and left < z.real < right)+[right]
  for a, b in zip(points, points[1:], strict=False):
    if b > a and np.polynomial.polynomial.polyval(.5*(a+b), poly) > 0:
      return a
    ####
  ####
  return 1.
####


@lru_cache(maxsize=4096)
def _crossings(j: float, wind: float, cp: float, cpa: float, dT: float, speed: float, tol: float,
               nodes: int, rim: float) -> tuple[float, float]:
  """Find last velocity and thermal violations for every occupied tail node.

  In order of increasing source fraction b, use Q = |b J + (1-b) W|²,
  D = b J² - (1-b) W². The local speed is A/sqrt(Q), where
  A = (1-b) W² + f D. On either side of the plateau threshold f is
  linear or constant. All bounds become polynomials of degree at most
  four. Testing intervals between roots avoids a monotonicity assumption.
  """
  col = np.array
  j2, w2 = j*j, wind*wind
  Q = col([w2, -2*w2, w2+j2])
  D = col([-w2, j2+w2])
  critical = (1+rim)/2
  vlimit = tlimit = 1.
  ratios, _ = _quadrature(nodes, rim)
  for left, right in ((0., critical), (critical, 1.)):
    for i, ratio in enumerate(ratios):
      f = col([0., ratio/critical]) if left == 0 else col([ratio, 0.])
      delta = np.convolve(f, D)
      if i == 0 and left < vlimit:
        # Relative speed squared is (b² J² W² + f² D²)/Q. Its maximum
        # over the section is attained at the largest concentration.
        test = np.convolve(delta, delta)
        test[:3] -= speed**2*Q
        test[2] += j2*w2
        vlimit = min(vlimit, _first_positive(test, left, right))
      ####
      if left >= tlimit:
        break
      ####
      delta[:2] += [w2, -w2]
      # Q cp_mix (T-Ta), with the local kinetic contribution subtracted.
      heat = f*(cp*dT)
      heat[0] += .5*w2
      excess = -.5*np.convolve(delta, delta)
      excess[:4] += np.convolve(heat, Q)
      capacity = f*(cp-cpa)
      capacity[0] += cpa
      band = tol*np.convolve(capacity, Q)
      for sign in (-1, 1):
        test = sign*excess
        test[:4] -= band
        tlimit = min(tlimit, _first_positive(test, left, right))
      ####
    ####
  ####
  if min(tlimit, vlimit) <= 0:
    raise ValueError('No finite mixing endpoint for the chosen local limits')
  ####
  return -log(vlimit), -log(tlimit)
####


def local_dilution(case: FullPlumeCase, source: Discharge) -> dict[str, float]:
  """Required log dilution for the last mixed ring to enter each band."""
  profile = case.profile
  if profile is None:
    raise ValueError('A radial profile is required for local limits')
  ####
  speed, temperature = _crossings(
    source.impulse_mps, case.wind_speed, case.gas.specific_heat_pressure_JpkgK,
    case.ambient_gas.specific_heat_pressure_JpkgK, case.total_temperature_K-case.ambient_temperature_K,
    case.extent.relative_speed_mps, case.extent.temperature_difference_K, profile.nodes, profile.rim_fraction,
  )
  return {'exhaust': -log(.5*(1+profile.rim_fraction)*case.extent.exhaust_fraction),
          'relative-speed': speed, 'temperature': temperature}
####
