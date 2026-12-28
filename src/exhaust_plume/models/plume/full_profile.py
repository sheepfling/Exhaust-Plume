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

from exhaust_plume.models.plume.full_source import AlignedMixing, Discharge, FullPlumeCase, RadialMixing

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


@lru_cache(maxsize=128)
def _panel_coordinates(nodes: int, rim: float, cuts: tuple[float, ...]):
  """Reserve the same indices for every boundary along the whole path."""
  panels = nodes//2
  span = np.r_[-np.diff(np.log([1., *cuts])), -log(rim)]
  # One panel per interval, distribute the rest by log width. Give
  # the terminal interval room for the ramp when its peak is low.
  count = np.ones(len(span), dtype=int)
  for _ in range(panels-len(span)):
    count[int(np.argmax(span/count))] += 1
  ####
  which = np.repeat(np.arange(len(count)), count)
  t = np.concatenate([np.arange(n)/n for n in count])
  return which, t
####


def _aligned_concentration(profile: AlignedMixing, mean: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
  """Anchor radial panels to the same concentration interval along the path.

  When a whole band vanishes, its panels collapse together. Moving a
  boundary to a different ring index would create an artificial bulge
  between neighboring sections. Two points per panel exactly integrate
  the mass share and the linear ramp's tracer flux.
  """
  shape = mean.shape+(profile.nodes,)
  mean = mean.reshape(-1)
  rim = profile.rim_fraction
  critical = .5*(1+rim)
  peak = np.minimum(1., mean/critical)
  ramp = np.clip(2*(1-mean)/(1-rim), 0., 1.)
  cuts = tuple(sorted(profile.concentration_edges, reverse=True))
  which, t = _panel_coordinates(profile.nodes, rim, cuts)
  targets = np.asarray(cuts)
  relative = targets[None, :]/np.maximum(peak[:, None], np.finfo(float).tiny)
  slack = 32*np.spacing(targets)
  relative[targets >= peak[:, None]-slack] = 1.
  relative[targets <= rim*peak[:, None]+slack] = rim
  edges = np.column_stack((np.ones(len(mean)), relative, np.full(len(mean), rim)))
  left, right = edges[:, which], edges[:, which+1]
  # A ratio of one stays exactly constant across a collapsed interval.
  front = left*np.power(right/left, t)
  knots = np.column_stack((front, edges[:, -1]))
  delta = -np.diff(knots, axis=1)
  if np.any(delta < 0.):
    raise ValueError('Concentration panels must be ordered from peak to rim')
  ####
  center = .5*(knots[:, :-1]+knots[:, 1:])
  q = np.stack((center+delta/np.sqrt(12.), center-delta/np.sqrt(12.)), axis=2)
  w = np.repeat((.5*delta)[:, :, None], 2, axis=2)

  # One-sided Radau rules on the occupied end panels preserve the
  # peak and rim. When a target equals the peak, the ramp touches it
  # only on the axis, so use interior nodes for that first panel.
  i = np.arange(len(mean))
  start = np.argmax(delta > 0., axis=1)
  end = delta.shape[1]-1-np.argmax(delta[:, ::-1] > 0., axis=1)
  touches = (np.abs(targets-peak[:, None]) <= slack).any(axis=1)
  use = i[(start != end) & ~touches]
  k = start[use]
  q[use, k, 0], q[use, k, 1] = 1., 1.-2*delta[use, k]/3
  w[use, k, 0], w[use, k, 1] = .25*delta[use, k], .75*delta[use, k]
  q[i, end, 0], q[i, end, 1] = rim+2*delta[i, end]/3, rim
  w[i, end, 0], w[i, end, 1] = .75*delta[i, end], .25*delta[i, end]
  # A narrow ramp can fit in just one panel. Use both endpoints
  # there so that adding plateau mass never dilutes the pure gas.
  # An exact cutoff at the peak retains the interior upper node.
  lone = i[(start == end) & ~touches]
  k = start[lone]
  q[lone, k, 0] = 1.
  w[lone, k, :] = .5*delta[lone, k, None]
  fractions = q.reshape(len(mean), -1)*peak[:, None]
  shares = w.reshape(len(mean), -1)*ramp[:, None]/(1-rim)
  shares[:, 0] += 1.-ramp
  # A collapsed band has zero flux at this section. Continue the
  # neighboring limiting states into its zero-width entries.
  first = np.argmax(shares > 0., axis=1)
  last = profile.nodes-1-np.argmax(shares[:, ::-1] > 0., axis=1)
  positions = np.arange(profile.nodes)
  fractions = np.take_along_axis(fractions, np.clip(positions, first[:, None], last[:, None]), axis=1)
  return fractions.reshape(shape), shares.reshape(shape)
####


def concentration(profile: RadialMixing, mean: np.ndarray):
  """Return the concentration and mass share of each ring.

  Without a plateau the peak is the specified mean divided by the
  mean of the linear ramp. Larger means require a plateau of pure gas.
  Add its mass to the inner node of the quadrature, whose value is one.
  """
  if isinstance(profile, AlignedMixing):
    return _aligned_concentration(profile, np.asarray(mean))
  ####
  ratio, weight = _quadrature(profile.nodes, profile.rim_fraction)
  critical = .5*(1+profile.rim_fraction)
  peak = np.minimum(1., mean/critical)
  ramp = np.clip(2*(1-mean)/(1-profile.rim_fraction), 0., 1.)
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
  f, shares = concentration(profile, s.layer_exhaust_fraction[wet])
  return _layer_states(case, source, s, wet, f, f, shares)
####


def _layer_states(case: FullPlumeCase, source: Discharge, s: PlumeSections, wet: np.ndarray,
                  f: np.ndarray, speed_fraction: np.ndarray, shares: np.ndarray) -> LayerRings:
  """Close the gas and annulus area from two mass-averaged profiles on the same intervals."""
  n = f.shape[1]
  mean = s.layer_exhaust_fraction[wet, None]
  jet = source.impulse_mps*s.tangent[wet, :1]
  air = s.tangent[wet] @ np.array(case.wind_mps)[:, None]
  if case.wind_mps[0] < 0. and not case.crosswind_speed:
    # Only the forward branch is represented in an opposing stream.
    # Distribute the layer's remaining positive impulse in proportion
    # to local jet fraction. The return flow is outside this section.
    velocity = speed_fraction*(s.layer_velocity_mps[wet, None]/mean)
  else:
    if case.wind_mps[0] < 0.:
      # The projection of the air onto a turning jet can change sign.
      # Exclude reverse motion from the forward profile. Recover the
      # following-air shape continuously once the projection is positive.
      air = np.maximum(air, 0.)
    ####
    # While the core is present it also turns. The remaining tangential
    # momentum fixes this common multiplier. It becomes one in the tail.
    adjustment = s.layer_velocity_mps[wet, None]/(mean*jet+(1-mean)*air)
    velocity = adjustment*(speed_fraction*jet+(1-speed_fraction)*air)
  ####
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
  gap = np.diff(radius[wet], axis=1, prepend=s.core_radius_m[wet, None])
  if np.any((gap < 0.) | ((shares > 0.) & (gap == 0.))):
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
               nodes: int, rim: float, axial: float = 0.) -> tuple[float, float]:
  """Find last velocity and thermal violations for every occupied tail node.

  In order of increasing source fraction b, use Q = |b J + (1-b) W|²,
  K = W·(b J + (1-b) W) and D = (J-W)·(b J + (1-b) W). Here
  W has transverse speed wind and axial speed axial. Local speed is
  (K + f D)/sqrt(Q). On either side of the plateau threshold f is
  linear or constant. All bounds become polynomials of degree at most
  four. Testing intervals between roots avoids a monotonicity assumption.
  """
  col = np.array
  j2, w2 = j*j, wind*wind+axial*axial
  relative2 = (j-axial)*(j-axial) + wind*wind
  offset = w2-j*axial
  Q = col([w2, -2*offset, relative2])
  D = col([-offset, relative2])
  critical = (1+rim)/2
  vlimit = tlimit = 1.
  ratios, _ = _quadrature(nodes, rim)
  for left, right in ((0., critical), (critical, 1.)):
    for i, ratio in enumerate(ratios):
      f = col([0., ratio/critical]) if left == 0 else col([ratio, 0.])
      delta = np.convolve(f, D)
      if i == 0 and left < vlimit:
        # Relative speed squared is (b² |J×W|² + f² D²)/Q. Its maximum
        # over the section is attained at the largest concentration.
        test = np.convolve(delta, delta)
        test[:3] -= speed**2*Q
        test[2] += j2*(wind*wind)
        vlimit = min(vlimit, _first_positive(test, left, right))
      ####
      if left >= tlimit:
        break
      ####
      delta[:2] += [w2, -offset]
      # Q cp_mix (T-Ta), with the local kinetic contribution subtracted.
      # The wind contributes kinetic energy only through the ambient
      # mass fraction. The nozzle stagnation enthalpy already includes
      # all of its kinetic energy in the nozzle frame.
      heat = f*(cp*dT-.5*w2)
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


@lru_cache(maxsize=4096)
def _ramp_crossings(j: float, wind: float, cp: float, cpa: float, dT: float,
                    speed: float, tol: float, rim: float, axial: float = 0.) -> tuple[float, float]:
  """Bound the entire continuous ramp even as the aligned nodes move.

  Relative speed is largest at the peak. After multiplication by the
  positive heat capacity and Q, the thermal excess is concave in local
  source fraction f. Its minimum is at one endpoint. For the upper
  limit also test the vertex of A + B f - D² f²/2 if it is inside the
  ramp. This covers every ring without assuming monotone cooling.
  """
  velocity, thermal = _crossings(j, wind, cp, cpa, dT, speed, tol, 2, rim, axial)
  first = np.exp(-thermal)
  b = np.polynomial.Polynomial([0., 1.])
  w2 = wind*wind+axial*axial
  k = w2*(1-b)+axial*j*b
  q = w2*(1-b)**2+j*j*b**2+2*axial*j*b*(1-b)
  d = j*j*b+axial*j*(1-b)-k
  a = (.5*w2-cpa*tol)*q-.5*k**2
  linear = (cp*dT-.5*w2-tol*(cp-cpa))*q-k*d
  critical = .5*(1+rim)
  for left, right, peak in ((0., critical, b/critical), (critical, 1., np.polynomial.Polynomial([1.]))):
    if left >= first:
      break
    ####
    tests = (linear**2+2*a*d**2, linear-rim*peak*d**2, peak*d**2-linear)
    roots = [float(z.real) for poly in tests for z in poly.roots() if abs(z.imag) < 1.e-10 and left < z.real < right]
    points = [left, *sorted(roots), right]
    for lo, hi in zip(points, points[1:], strict=False):
      if hi > lo and all(test(.5*(lo+hi)) > 0. for test in tests):
        first = min(first, lo)
        break
      ####
    ####
  ####
  if first <= 0.:
    raise ValueError('No finite thermal endpoint for the continuous ramp')
  ####
  return velocity, max(thermal, -log(first))
####


def local_dilution(case: FullPlumeCase, source: Discharge) -> dict[str, float]:
  """Required log dilution for the last mixed ring to enter each band."""
  profile = case.profile
  if profile is None:
    raise ValueError('A radial profile is required for local limits')
  ####
  args = (
    source.impulse_mps, case.crosswind_speed, case.gas.specific_heat_pressure_JpkgK,
    case.ambient_gas.specific_heat_pressure_JpkgK, case.total_temperature_K-case.ambient_temperature_K,
    case.extent.relative_speed_mps, case.extent.temperature_difference_K,
  )
  if isinstance(profile, AlignedMixing):
    speed, temperature = _ramp_crossings(*args, profile.rim_fraction, case.wind_mps[0])
  else:
    speed, temperature = _crossings(*args, profile.nodes, profile.rim_fraction, case.wind_mps[0])
  ####
  return {'exhaust': -log(.5*(1+profile.rim_fraction)*case.extent.exhaust_fraction),
          'relative-speed': speed, 'temperature': temperature}
####
