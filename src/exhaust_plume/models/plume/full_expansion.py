"""A conservative angular model for unmixed circular expansion windows.

Use the exit fluxes to set an angular mass distribution and a trial
family of stream surfaces. Solve for axial distance by imposing thrust
on each disk. This approximates radial momentum and the lip fan. It is
an experimental alternative to a uniform section, not a kinetic solver.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import acos, asinh, atan, cos, log, pi, sqrt

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import brentq

from exhaust_plume.models.moc.primitives import maximum_prandtl_meyer_angle_rad, prandtl_meyer_angle_rad
from exhaust_plume.models.plume.full_source import Discharge, FullPlumeCase, angular_rings
from exhaust_plume.models.shock_train.annular import AnnularSections


def _edge_cosine(gamma: float, mach: float, lip: float) -> float:
  """Bound the forward cone by a planar fan or its axial sonic point."""
  offset = atan(lip)-prandtl_meyer_angle_rad(mach, gamma)
  limit = maximum_prandtl_meyer_angle_rad(gamma)+offset
  if limit < pi/2:
    return cos(limit)
  ####

  def turn(m):
    return prandtl_meyer_angle_rad(m, gamma)+offset-acos(1/m)
  ####

  # For a sonic launch the zero at M=1 is the head of the fan.
  # The second zero is beyond the minimum of the angular difference.
  left = max(mach, sqrt(4/(3-gamma)))
  if turn(left) >= 0 or turn(1.e8) <= 0:
    raise ValueError('No finite forward edge for this angular expansion')
  ####
  return 1/brentq(turn, left, 1.e8)
####


def _powers(c0: float, mean: float, mass: np.ndarray):
  """Integrate d(mass)/d(cos theta) proportional to cos(theta)^(a-1)."""
  if not 0 < c0 < mean < 1:
    raise ValueError('No admissible angular support')
  ####
  low = log(c0)

  def mismatch(a):
    return (a/(a+1))*np.expm1((a+1)*low)/np.expm1(a*low)-mean
  ####

  if mismatch(1.e-6) >= 0 or mismatch(1.e6) <= 0:
    raise ValueError('Angular mass distribution cannot carry the nozzle thrust')
  ####
  power = brentq(mismatch, 1.e-6, 1.e6)
  # Integrate toward the axis to keep a finite, possibly very small,
  # edge cosine independent of roundoff in the last mass fraction.
  fraction = mass/mass.sum()
  rest = np.r_[np.cumsum(fraction[::-1])[::-1], 0.]
  span = -np.expm1(low*power)
  integral = np.exp(low*power)+span*rest
  angle = integral**(1/power)
  angle[0], angle[-1] = 1., c0
  # Integrate the mean cosine without subtracting nearly equal endpoint
  # powers on very small annuli. This also closes the limiting impulse.
  delta = span*fraction/integral[:-1]
  scale = 1+1/power
  center = -angle[:-1]*np.expm1(scale*np.log1p(-delta))/(scale*delta)
  if not np.all((angle[1:] < center) & (center < angle[:-1])):
    raise ValueError('Unresolved angular quadrature')
  ####
  # Limiting d(tan^2 theta)/d(mass) at the rim. Using the last
  # finite annulus alone would move the pressure and Kn screens with
  # grid spacing even when the ring carries almost no exhaust.
  edge_area = 2*span/(power*c0**(power+2)*mass.sum())
  return 1/angle**2-1, 1/center**2-1, edge_area
####


@lru_cache(maxsize=5)
def _inverse(gamma: float):
  """Invert log isentropic area at M>=1, smoothing the sonic square root."""
  a = (gamma-1)/(gamma+1)
  u = np.linspace(0., 18., 32769)
  log_area = np.log1p(a*np.expm1(2*u))/(2*a)-u
  return PchipInterpolator(np.sqrt(log_area), u, extrapolate=False)
####


@dataclass(frozen=True)
class _Disk:
  radius: np.ndarray
  mach: np.ndarray
  temperature: np.ndarray
  density: np.ndarray
  axial: np.ndarray
  radial: np.ndarray
  rate: np.ndarray
  edge_density: np.ndarray
  edge_temperature: np.ndarray
  ok: np.ndarray
####


class _Fan:
  """Dimensionless sections. Use exit radius, speed and density as units."""

  def __init__(self, case: FullPlumeCase, source: Discharge):
    self.g = g = case.gas.gamma
    self.m = m = source.mach
    self.lip = lip = source.lip_slope
    self.pe = 1/(g*m*m)
    self.pa = self.pe*case.ambient_pressure_Pa/source.pressure_Pa
    self.z, axial, _ = angular_rings(case.march.rings, lip)
    self.mass = np.diff(self.z)*axial
    self.mid = .5*(self.z[1:]+self.z[:-1])
    self.j = float(self.mass@axial)+self.pe-self.pa
    terminal_speed = sqrt(1+2/((g-1)*m*m))
    mean = (self.j+self.pa)/(self.mass.sum()*terminal_speed)
    self.b2, self.c2, self.edge_area = _powers(_edge_cosine(g, m, lip), mean, self.mass)
    self.q = (g-1)/(g+1)
    self.log_area = np.log1p(self.q*(m*m-1))/(2*self.q)-log(m)
    self.inverse = _inverse(g)
    self.kn0 = case.knudsen(source.pressure_Pa, source.temperature_K, source.diameter_m)
    self.limit = case.knudsen_limit
    self.ratio = case.extent.free_density_ratio
  ####

  def solve(self, t: np.ndarray) -> _Disk:
    """Find (dt/dx)^2 on the forward branch at each positive t."""
    if not (t > 0).all():
      raise ValueError('Solve the lip separately')
    ####
    step = t[:, None]
    # z is the squared launch radius. The exit derivative is the
    # prescribed wall slope times sqrt(z). At infinity r/t -> tan(theta).
    start = 1+2*self.lip*step
    r2 = self.z*start+self.b2*step**2
    area = (np.diff(self.z)*start+np.diff(self.b2)*step**2)/self.mass
    derivative = (self.lip*self.mid+self.c2*step)/np.sqrt(self.mid*start+self.c2*step**2)
    tangent2 = derivative**2
    log_s = self.log_area+np.log(area)
    # A_normal/A* = exp(log_s) cos(theta). Setting M*cos(theta)=1
    # gives the limiting rate directly. Below it axial impulse decreases
    # monotonically with rate. Never cross the axial sonic branch.
    upper = np.min(np.expm1(2*self.q*log_s)/(self.q*tangent2), axis=1)
    lower = np.zeros_like(upper)
    y = np.minimum(1., upper)
    pressure_area = self.pa*r2[:, -1]
    for _ in range(40):
      slope2 = y[:, None]*tangent2
      ln = log_s-.5*np.log1p(slope2)
      if np.min(ln) < -1.e-11 or not np.all(np.isfinite(ln)):
        raise ValueError('Invalid normal area in angular expansion')
      ####
      mach = np.exp(self.inverse(np.sqrt(np.maximum(ln, 0.))))
      squared = mach**2
      temp = (2+(self.g-1)*self.m**2)/(2+(self.g-1)*squared)
      u = mach/self.m*np.sqrt(temp/(1+slope2))
      rho = 1/(area*u)
      residual = (u+self.pe*temp/u)@self.mass-pressure_area-self.j
      fixed = abs(residual) <= 6.e-15*self.j
      # End-of-domain samples can lack a solution after the pressure
      # floor. Keep the flag false there, even when a bound is tight.
      stuck = ((y == upper) & (residual > 0)) | ((y == 0) & (residual < 0))
      done = fixed | stuck
      if np.all(done):
        break
      ####
      lower = np.where(residual > 0, y, lower)
      upper = np.where(residual < 0, y, upper)
      factor = 1-slope2/np.maximum(squared-1, np.finfo(float).eps)
      gradient = .5*(u*tangent2/(1+slope2)*factor)@self.mass
      guess = y+residual/np.maximum(gradient, np.finfo(float).eps)
      # At a stationary point fall back to bisection. Otherwise retain
      # the safeguarded Newton step or try an unsampled outer bound.
      trial = (guess <= 0.) & (lower == 0.)
      guess = np.where((guess <= lower) | (guess >= upper), .5*(lower+upper), guess)
      guess[trial] = 0.
      y = np.where(done, y, guess)
    else:
      raise ValueError('Angular expansion impulse did not converge')
    ####
    rate = np.sqrt(y)
    edge_area = (1+2*self.lip*t)*sqrt(1+self.lip**2)+self.edge_area*t**2
    edge_slope = rate*(self.lip+self.b2[-1]*t)/np.sqrt(r2[:, -1])
    edge_cos = 1/np.hypot(1, edge_slope)
    edge_area_log = self.log_area+np.log(edge_area*edge_cos)
    edge_mach = np.exp(self.inverse(np.sqrt(np.maximum(0., edge_area_log))))
    edge_temperature = (2+(self.g-1)*self.m**2)/(2+(self.g-1)*edge_mach**2)
    edge_density = self.m/(edge_mach*edge_cos*np.sqrt(edge_temperature)*edge_area)
    ok = fixed & (rate > 0) & (edge_area_log >= -1.e-11) & (edge_mach*edge_cos >= 1.-1.e-10)
    return _Disk(np.sqrt(r2[:, 1:]), mach, temp, rho, u, u*rate[:, None]*derivative, rate,
                 edge_density, edge_temperature, ok)
  ####

  def margins(self, data: _Disk):
    """Density target on the axis. Pressure and continuum limits in every ring."""
    rho, temp = data.density, data.temperature
    pressure = np.minimum((rho*temp).min(axis=1), data.edge_density*data.edge_temperature)
    kn = self.kn0/(data.radius[:, -1]*np.minimum(rho.min(axis=1), data.edge_density))
    return np.column_stack((1-self.ratio/rho[:, 0], 1-self.pa/(self.pe*pressure), 1-kn/self.limit))
  ####
####


def _boundary(fan: _Fan) -> tuple[float, str]:
  """Bracket the first admissibility limit in the streamline parameter."""
  if fan.kn0 >= fan.limit:
    raise ValueError('Exit itself requires a kinetic flow model')
  ####
  initial = min(1-fan.ratio, 1-fan.pa/fan.pe, 1-fan.kn0/fan.limit)

  def margin(x):
    if x == 0:
      return initial
    ####
    sample = fan.solve(np.array([x]))
    return float(np.min(fan.margins(sample))) if sample.ok[0] else -1.
  ####

  left = 0.
  for start in (-12, 0, 12, 24, 36):
    grid = np.exp2(np.arange(start+.5, start+12.25, .5))
    data = fan.solve(grid)
    events = np.flatnonzero((fan.margins(data).min(axis=1) <= 0) | ~data.ok)
    if len(events):
      i = int(events[0])
      left = float(grid[i-1]) if i else left
      end = brentq(margin, left, float(grid[i]), xtol=1.e-19)
      # A near-transverse edge can lose the impulse branch before the
      # first representable downstream section. The prescribed exit disk
      # alone has zero volume and cannot stand in for a resolved window.
      if end <= 0.:
        raise ValueError('No positive angular expansion window resolved at the nozzle lip')
      ####
      tip = fan.solve(np.array([end]))
      gaps = fan.margins(tip)[0]
      if not tip.ok[0] or abs(min(gaps)) > 1.e-7:
        raise ValueError('Angular impulse branch ends before a physical window limit')
      ####
      stop = ('density-window', 'ambient-pressure', 'jet-knudsen-limit')[int(np.argmin(gaps))]
      # Approach a hard guard from inside the admissible region.
      return (end if stop == 'density-window' else end*(1-1.e-10)), stop
    ####
    left = float(grid[-1])
  ####
  raise ValueError('Cannot bracket the requested angular expansion')
####


@dataclass(frozen=True, eq=False)
class AngularEdge:
  """Infinitesimal outer streamline, used only to screen the field."""

  pressure_Pa: np.ndarray
  temperature_K: np.ndarray
  knudsen: np.ndarray

  def __post_init__(self):
    for column in vars(self).values():
      column.flags.writeable = False
    ####
  ####
####


def angular_expansion(
  case: FullPlumeCase, source: Discharge, stations: int = 97,
) -> tuple[AnnularSections, str, AngularEdge]:
  """Reconstruct nonuniform annuli and integrate distance on a stretched grid."""
  if stations < 3 or source.branch not in ('supersonic', 'sonic') or source.pressure_Pa <= case.ambient_pressure_Pa:
    raise ValueError('Angular expansion needs a freely expanding sonic or supersonic source')
  ####
  fan = _Fan(case, source)
  end, stop = _boundary(fan)
  # Simpson panels in asinh(t) resolve both the exit and the far cone.
  h = asinh(end)/(2*stations-2)
  tau = h*np.arange(1, 2*stations-1)
  data = fan.solve(np.sinh(tau))
  gaps = fan.margins(data)
  if not data.ok.all() or np.min(gaps) < -1.e-8 or np.min(gaps[:, 2]) < 0:
    raise ValueError('Angular section crossed a window or impulse limit')
  ####
  # dx/dt at a parallel lip follows from the leading pressure-area and
  # deflection terms of the thrust balance. An inclined lip has dt/dx=1.
  first = 1. if fan.lip else sqrt((fan.c2**2/fan.mid)@fan.mass/(2*(fan.pe-fan.pa)*fan.b2[-1]))
  weight = np.r_[first, np.cosh(tau)/data.rate]
  dx = h/3*(weight[:-2:2]+4*weight[1::2]+weight[2::2])
  x = np.r_[0., np.cumsum(dx)]*source.diameter_m/2
  _, axial, radial = angular_rings(len(fan.mass), fan.lip)
  area = np.diff(fan.z)
  radius = np.vstack((np.sqrt(fan.z[1:]), data.radius[1::2]))*source.diameter_m/2
  temp = np.vstack((np.ones_like(area), data.temperature[1::2]))
  density = np.vstack((np.ones_like(area), data.density[1::2]))
  mach = np.vstack((np.full_like(area, source.mach), data.mach[1::2]))
  u = np.vstack((axial, data.axial[1::2]))
  v = np.vstack((radial, data.radial[1::2]))
  if (not np.all(np.diff(x) > 0) or not np.all(np.diff(radius, axis=1) > 0)
      or not np.all(np.diff(density[:, 0]) < 0) or not np.all(np.isfinite(mach))
      or not np.allclose(temp, density**(fan.g-1), rtol=1.e-8, atol=0.)):
    raise ValueError('Unresolved or non-isentropic angular expansion')
  ####
  sections = AnnularSections(x, radius, source.pressure_Pa*density*temp, source.temperature_K*temp,
                             source.density_kgpm3*density, source.speed_mps*u, source.speed_mps*v, mach)
  edge_temp = np.r_[1., data.edge_temperature[1::2]]
  edge_rho = np.r_[1., data.edge_density[1::2]]
  edge = AngularEdge(source.pressure_Pa*edge_rho*edge_temp, source.temperature_K*edge_temp,
                     fan.kn0*source.diameter_m/(edge_rho*2*radius[:, -1]))
  return sections, stop, edge
####
