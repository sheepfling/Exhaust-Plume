"""Section-conservative steady plume in a uniform stream.

The mixed plume transports entrained momentum and total enthalpy. Its
shrinking pure core uses local circular sections from the near-field solve.
This integral approximation does not resolve asymmetric shock surfaces.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import exp, hypot, log, log1p, pi, sqrt

import numpy as np
from scipy.integrate import solve_ivp

from exhaust_plume.models.plume.full_core import CoreFlow, solve_core
from exhaust_plume.models.plume.full_profile import LayerRings, local_dilution, radial_layer
from exhaust_plume.models.plume.full_source import (
  AlignedMixing, BendLimitedMixing, Discharge, FullPlumeCase, ObliqueTurnCase, discharge,
)
from exhaust_plume.models.shock_train.annular import AnnularTrain


@dataclass(frozen=True)
class FluxCheck:
  """Maximum section error relative to the respective source flux."""

  mass: float
  momentum: float
  energy: float
  exhaust: float
  maximum_turn_radius_ratio: float

  @property
  def maximum_error(self) -> float:
    return max(self.mass, self.momentum, self.energy, self.exhaust)
  ####
####


@dataclass(frozen=True, eq=False)
class PlumeSections:
  """Outer and core geometries plus properties of the mixed layer.

  The layer extends from core_radius_m to radius_m. An empty layer has
  zero mass and no thermodynamic interpretation. The other rings belong
  to CoreFlow, scaled in radius by core_scale at the same station index.
  """

  arc_m: np.ndarray
  center_m: np.ndarray
  tangent: np.ndarray
  radius_m: np.ndarray
  core_radius_m: np.ndarray
  core_scale: np.ndarray
  entrained_kgps: np.ndarray
  layer_mass_flow_kgps: np.ndarray
  layer_exhaust_fraction: np.ndarray
  layer_temperature_K: np.ndarray
  layer_density_kgpm3: np.ndarray
  layer_velocity_mps: np.ndarray
  layer_mach: np.ndarray

  def __post_init__(self):
    for values in vars(self).values():
      if not np.all(np.isfinite(values)):
        raise ValueError('Nonfinite plume field')
      ####
      values.flags.writeable = False
    ####
  ####
####


@dataclass(frozen=True)
class BendControl:
  """Change in uptake per metre over the retained conditional geometry."""

  minimum_bend_radii: float
  limited_intervals: int
  extra_path_m: float
  last_limited_m: float | None
  minimum_uptake_ratio: float
####


@dataclass(frozen=True, eq=False)
class PlumeFlow:
  case: FullPlumeCase
  core: CoreFlow
  sections: PlumeSections
  audit: FluxCheck
  stop: str
  extent_driver: tuple[str, ...]
  profile: LayerRings | None = None
  bend: BendControl | None = None

  @property
  def end_m(self) -> float | None:
    return float(self.sections.arc_m[-1]) if self.stop == 'mixed-to-thresholds' else None
  ####

  @property
  def completed_cells(self) -> int:
    return sum(c.end_station < len(self.sections.arc_m) for c in self.core.cells)
  ####

  @property
  def shock_end_m(self) -> float | None:
    if self.core.route in ('matched', 'subsonic'):
      return 0.
    ####
    if self.core.route == 'train' and self.completed_cells == len(self.core.cells):
      return float(self.sections.arc_m[self.core.cells[-1].end_station])
    ####
    return None
  ####
####


class TurnBeforeTransferError(ValueError):
  """An active pressure core would have to continue through zero axial impulse."""
####


class ReverseRingError(ValueError):
  """The returning jet may have opposing velocities on the same disk."""
####


def _turn_limits(case: ObliqueTurnCase, source: Discharge) -> dict[str, float]:
  """Certify positive profile speeds through and beyond the turn.

  Write b for the bulk source fraction and f for the local fraction.
  Once the source axis points against the tangent, the signed local
  projection times the mean speed is K + f D, with K = |W|² - b h,
  D = b |J-W|² - h and h = |W|² - J·W. Here K is positive. When D
  is negative, f <= b / critical gives a quadratic lower bound. Check
  its minimum over the entire returning branch, even past the last disk.
  """
  profile = case.profile
  if profile is None or not profile.local_limits:
    raise ValueError('An oblique turn requires local limits')
  ####
  j, u = source.impulse_mps, -case.wind_mps[0]
  w2 = case.wind_speed**2
  h, relative2 = w2+j*u, (j+u)**2+case.crosswind_speed**2
  critical = .5*(1.+profile.rim_fraction)
  b = min(u/(j+u), .5*(1.+critical)*h/relative2)
  if w2-b*h+b/critical*(b*relative2-h) <= 64.*np.spacing(w2):
    raise ReverseRingError('Cannot certify positive flow through the returning disks')
  ####
  events = local_dilution(case, source)
  # Before air points along the jet the profile clips negative air
  # projection. The unclipped tail polynomials certify recovery only
  # from the zero of that projection onward.
  start = log1p(j*u/w2)
  if max(events.values()) <= start:
    raise ValueError('The specified limits precede the positive air projection')
  ####
  for key in ('temperature', 'relative-speed'):
    events[key] = max(events[key], start)
  ####
  return events
####


def terminal_dilution(case: FullPlumeCase, source: Discharge) -> dict[str, float]:
  """Required log(total / source mass) to stay within each bulk threshold.

  Static temperature can first rise as kinetic energy thermalizes and
  then fall. Starting at infinite dilution, find the FIRST violation as
  source fraction increases. This gives the last crossing downstream.
  """
  if isinstance(case, ObliqueTurnCase):
    return _turn_limits(case, source)
  ####
  if case.wind_mps[0] < 0.:
    raise ValueError('Use solve_counterflow for the forward portion of an opposed jet')
  ####
  if case.profile is not None and case.profile.local_limits:
    return local_dilution(case, source)
  ####
  cp = case.gas.specific_heat_pressure_JpkgK
  cpa = case.ambient_gas.specific_heat_pressure_JpkgK
  a = cp*(case.total_temperature_K-case.ambient_temperature_K) + .5*case.wind_speed**2
  b = .5*(source.impulse_mps**2+case.wind_speed**2)
  if case.wind_mps[0]:
    # The kinetic energy of the mixture contains the axial cross term.
    a -= source.impulse_mps*case.wind_mps[0]
    b = .5*((source.impulse_mps-case.wind_mps[0])**2+case.crosswind_speed**2)
    if b == 0.:
      raise ValueError('No relative motion for entrainment')
    ####
  ####
  thermal_fraction = 1.
  tol = case.extent.temperature_difference_K
  # T - Ta = f(a - b f) / (cpa + f(cp-cpa)), f = source / total.
  for bound in (-tol, tol):
    u = a - bound*(cp-cpa)
    disc = u*u-4*b*bound*cpa
    if disc > 0:
      # Stable quadratic roots. Exact tangencies never leave the band.
      h = .5*(u + (sqrt(disc) if u >= 0 else -sqrt(disc)))
      thermal_fraction = min([thermal_fraction] + [r for r in (h/b, bound*cpa/h) if r > 0])
    ####
  ####
  return {
    'exhaust': -log(case.extent.exhaust_fraction),
    'relative-speed': max(0., log(sqrt(2*b)/case.extent.relative_speed_mps)),
    'temperature': -log(thermal_fraction),
  }
####


def _equations(case: FullPlumeCase, e: Discharge, *, forward_only: bool = False):
  """Integrate in reference-core distance, then in log dilution to the final event.

  All coordinates here use exit diameters. The entrainment law is evaluated
  on the pressure-matched equivalent of the whole section. Its effective
  radius is used for entrainment only, never substituted for a physical rim.
  """
  D, m, j = e.diameter_m, e.mass_flow_kgps, e.impulse_mps
  pa, ta, w = case.ambient_pressure_Pa, case.ambient_temperature_K, case.wind_speed
  axial, transverse = case.wind_mps[0], case.crosswind_speed
  if axial < 0. and not ((forward_only or isinstance(case, ObliqueTurnCase)) and transverse > 0.):
    raise ValueError('Use solve_counterflow for the forward portion of an opposed jet')
  ####
  if case.velocity_deficit:
    # At a pressure-matched exit, j is the exhaust speed. Keep the negative
    # momentum excess m*(j-axial). Only the shear rate uses its magnitude.
    if (e.branch not in ('unchoked', 'internal-shock') or e.mach >= 1. or transverse or axial <= j):
      raise ValueError('Velocity deficit requires axial air faster than a pressure-matched subsonic discharge')
    ####
  elif axial >= j:
    raise ValueError('Coflow must be slower than the effective exhaust impulse per unit mass')
  ####
  re, ra = case.gas.specific_gas_constant_JpkgK, case.ambient_gas.specific_gas_constant_JpkgK
  cp, cpa = case.gas.specific_heat_pressure_JpkgK, case.ambient_gas.specific_heat_pressure_JpkgK
  h0, ha = e.energy_W/m, cpa*ta+.5*w*w
  rho_a = pa/(ra*ta)
  mixing = case.mixing
  outer_ref = sqrt(m*re*(h0-.5*j*j)/(cp*pi*pa*j))
  development = mixing.development_diameters*2*outer_ref/D

  def rates(s: float, q: float):
    f = exp(-q)
    vx, vy = f*j + (1-f)*axial, (1-f)*transverse
    speed = hypot(vx, vy)
    temp = (f*h0 + (1-f)*ha - .5*speed*speed)/(f*cp+(1-f)*cpa)
    rho = pa/((f*re+(1-f)*ra)*temp)
    radius = sqrt(m/(pi*f*speed*rho))
    factor = 1-(1-mixing.initial_development)*exp(-s/development)
    # Resolve the relative motion along and across the mixture tangent.
    # In a following stream use the relative velocity directly, avoiding
    # subtraction of nearly equal speeds late in dilution.
    slip = f*abs((j-axial)*vx-transverse*vy)/speed if axial else abs(speed-w*vy/speed)
    shear = pi*mixing.shear_coefficient*factor*sqrt(rho*rho_a)*slip
    normal = mixing.crossflow_coefficient*rho_a*transverse*(f*j)/speed
    # The root-sum-square closure is shared with the integral kernel.
    dq = 2*radius*hypot(shear, normal)*D*f/m
    if dq <= 0:
      raise ValueError('Zero entrainment before the requested mixing threshold')
    ####
    return dq, vx/speed, vy/speed
  ####

  def along_reference(x, z):
    dq, dx, dy = rates(z[0], z[3])
    contraction = exp(-mixing.core_radius_exponent*z[3])
    return np.array((1., dx, dy, dq))*contraction
  ####

  def along_dilution(q, z):
    dq, dx, dy = rates(z[0], q)
    return np.array((1., dx, dy))/dq
  ####

  return along_reference, along_dilution
####


def _integrate(rhs, grid, initial):
  sol = solve_ivp(rhs, (grid[0], grid[-1]), initial, t_eval=grid, method='DOP853', rtol=2.e-10, atol=1.e-12)
  if not sol.success or len(sol.t) != len(grid):
    raise ValueError('Failed to integrate plume entrainment and centerline')
  ####
  return np.asarray(sol.y)
####


def oblique_decay_distance(case: ObliqueTurnCase, rings: int, reference_end_m: float) -> float | None:
  """Withhold any pressure trial still carrying an active core through the turn."""
  adjusted = case.model_copy(update={'march': case.march.model_copy(update={'rings': rings})})
  e = discharge(adjusted)
  rhs, _ = _equations(adjusted, e)
  path = _integrate(rhs, np.array((0., reference_end_m/e.diameter_m)), np.zeros(4))
  arc = float(path[0, -1]*e.diameter_m)
  limit = case.extent.max_arc_length_m
  if path[3, -1] >= log1p(e.impulse_mps/-case.wind_mps[0]) or (limit is not None and arc > limit):
    return None
  ####
  return arc
####


def coupled_decay_distance(case: FullPlumeCase, rings: int, reference_end_m: float) -> float:
  """Transform one grid's reference endpoint with that grid's projected discharge."""
  adjusted = case.model_copy(update={'march': case.march.model_copy(update={'rings': rings})})
  e = discharge(adjusted)
  rhs, _ = _equations(adjusted, e)
  path = _integrate(rhs, np.array((0., reference_end_m/e.diameter_m)), np.zeros(4))
  return float(path[0, -1]*e.diameter_m)
####


def _turn_grid(grid: np.ndarray, wind: float, impulse: float, case: FullPlumeCase) -> np.ndarray:
  """Add resolution through a rapid turn at very low dilution.

  For b = imported mass / exhaust mass, tan(theta) = b W_perp / (j + b W_x).
  Resolve changes in the projection on the last tangent even at the lip,
  where that projection can be tiny. Keep the original dilution grid.
  """
  axial = case.wind_mps[0]
  ratio = np.expm1(grid[-1])
  margin = np.arctan2(impulse+axial*ratio, wind*ratio)
  angles = margin*np.expm1(np.linspace(0., np.log(.5*pi/margin), len(grid))[1:-1])
  extra = np.log1p(impulse/(wind-axial*np.tan(angles))*np.tan(angles))
  if case.profile:
    extra = np.r_[extra, -log(.5*(1+case.profile.rim_fraction))]
  ####
  extra = extra[(extra > grid[0]+1.e-10) & (extra < grid[-1]-1.e-10)]
  combined = np.sort(np.r_[grid, extra])
  return combined[np.r_[np.diff(combined) > 1.e-10, True]]
####


def _core_scale(case: FullPlumeCase, core: CoreFlow, q: np.ndarray):
  scale = np.exp(-case.mixing.core_radius_exponent*q)
  if core.fade_start_m is not None:
    # Dissolve the residual core over the confirmed weak cycles, or the
    # explicitly approximate pressure-recovery interval for a bulk case.
    z = np.clip((core.x_m[:len(q)]-core.fade_start_m)/(core.x_m[-1]-core.fade_start_m), 0., 1.)
    scale *= (1-z)**2*(1+2*z)
  elif core.sections is None:
    scale[:] = 0.
  ####
  return scale
####


def _tail_events(case: FullPlumeCase, grid: np.ndarray, events: dict[str, float], extra_dilutions: tuple[float, ...] = ()):
  # Retain the actual threshold stations independent of sampling density.
  # Keep neighboring event nodes distinct from roundoff duplicates.
  nodes = [*events.values(), *(-log(f) for f in (.5, .1, .05, .01)), *extra_dilutions]
  if isinstance(case.profile, AlignedMixing):
    # Once the core has transferred, the layer mean is exp(-q).
    # Retain the end of the pure plateau and both contacts of each
    # requested level with the peak and rim of the linear ramp.
    rim = case.profile.rim_fraction
    plateau = -log(.5*(1.+rim))
    nodes.append(plateau)
    for f in case.profile.concentration_edges:
      nodes.append(plateau-log(f))
      if f < rim:
        nodes.append(plateau+log(rim)-log(f))
      ####
    ####
  ####
  for event in nodes:
    if grid[0]+1.e-10 < event < grid[-1]-1.e-10 and np.min(abs(grid-event)) > 1.e-10:
      grid = np.insert(grid, np.searchsorted(grid, event), event)
    ####
  ####
  return grid
####


def _trajectory(case: FullPlumeCase, core: CoreFlow, extra_dilutions: tuple[float, ...] = ()):
  e = core.source
  D, j, w, mixing = e.diameter_m, e.impulse_mps, case.crosswind_speed, case.mixing
  along_reference, along_dilution = _equations(case, e)
  ref = core.x_m/D
  near = _integrate(along_reference, ref, np.zeros(4)) if len(ref) > 1 else np.zeros((4, 1))
  s, x, y, q = near
  scale = _core_scale(case, core, q)
  drivers = ()
  if isinstance(case, ObliqueTurnCase):
    if not core.has_tail:
      raise TurnBeforeTransferError('The pressure core must transfer before the turn')
    ####
    u = -case.wind_mps[0]
    # Two distinct extrema, in the wind and nozzle frames respectively.
    upwind = log1p(j*u/case.wind_speed**2)
    turn = log1p(j/u)
    if q[-1] >= turn:
      raise TurnBeforeTransferError('The pressure core would reach the axial turn before transfer')
    ####
    extra_dilutions = (*extra_dilutions, upwind, turn)
  ####
  if core.has_tail:
    events = terminal_dilution(case, e)
    events['core-transfer'] = float(q[-1])
    q_stop = max(events.values())
    drivers = tuple(key for key, value in events.items() if abs(value-q_stop) <= 1.e-10)
    if q_stop-q[-1] > 1.e-10:
      # Axial shear vanishes when the relative velocity is normal to
      # the stream. A transverse component then has to supply entrainment.
      axial = case.wind_mps[0]
      reverse = w*w-axial*(j-axial)
      if (reverse > 0. and not mixing.crossflow_coefficient
          and q[-1] < log(1+j*(j-axial)/reverse) <= q_stop):
        raise ValueError('No crossflow entrainment specified where axial shear vanishes')
      ####
      grid = np.linspace(q[-1], q_stop, case.tail_stations)
      if isinstance(mixing, BendLimitedMixing):
        grid = _turn_grid(grid, w, j, case)
      ####
      grid = _tail_events(case, grid, events, extra_dilutions)
      tail = _integrate(along_dilution, grid, near[:3, -1])
      s, x, y = np.concatenate((near[:3], tail[:, 1:]), axis=1)
      q = np.r_[q, grid[1:]]
      scale = np.r_[scale, np.zeros(len(grid)-1)]
    ####
  ####
  direction = np.array((0., *case.wind_mps[1:]))/w if w else np.array((0., 1., 0.))
  centers = (x[:, None]*np.array((1., 0., 0.)) + y[:, None]*direction)*D
  return s*D, centers, np.expm1(q), scale, drivers
####


def _layers(case: FullPlumeCase, core: CoreFlow, arc, centers, dilution, scale) -> PlumeSections:
  """Divide the conserved flux between the pure core and pressure-matched annulus."""
  source = core.source
  m, j, w = source.mass_flow_kgps, source.impulse_mps, case.wind_speed
  pa, ta = case.ambient_pressure_Pa, case.ambient_temperature_K
  released = (1-scale)*(1+scale)
  layer = released+dilution
  axial = dilution*case.wind_mps[0]
  lateral = dilution*case.crosswind_speed
  normal_momentum = np.hypot(j+axial, lateral)
  tangent = dilution[:, None]*np.asarray(case.wind_mps)
  tangent[:, 0] = j+axial
  tangent /= normal_momentum[:, None]
  core_radius = np.zeros_like(arc)
  if core.sections is not None:
    rim = core.sections.outer_radius_m[:len(arc), -1]
    core_radius[:len(rim)] = scale[:len(rim)]*rim
  ####
  radius = core_radius.copy()
  fraction, velocity, temperature, rho, mach = np.zeros((5, len(arc)))
  wet = layer > 0
  if wet.any():
    # The first term is (|P|-F)/m written without cancellation for thin layers.
    transfer = axial+lateral**2/(normal_momentum+j+axial)
    u = (transfer[wet]+released[wet]*j)/layer[wet]
    f = released[wet]/layer[wet]
    cpa = case.ambient_gas.specific_heat_pressure_JpkgK
    cp = f*case.gas.specific_heat_pressure_JpkgK + (1-f)*cpa
    r = f*case.gas.specific_gas_constant_JpkgK + (1-f)*case.ambient_gas.specific_gas_constant_JpkgK
    h = f*source.energy_W/m + (1-f)*(cpa*ta+.5*w*w)
    t = (h-.5*u*u)/cp
    if np.any(t <= 0) or np.any(u <= 0) or pa <= 0:
      raise ValueError('Invalid mixed layer temperature, velocity or pressure')
    ####
    density = pa/(r*t)
    radius[wet] = np.sqrt(core_radius[wet]**2 + layer[wet]*m/(pi*density*u))
    fraction[wet], velocity[wet], temperature[wet], rho[wet] = f, u, t, density
    mach[wet] = u/np.sqrt(cp/(cp-r)*r*t)
  ####
  return PlumeSections(arc, centers, tangent, radius, core_radius, scale, dilution*m, layer*m, fraction, temperature, rho, velocity, mach)
####


class SweepOverlapError(ValueError):
  """A unique normal section could not be established for this crosswind."""
####


def _ordered_fan(delta, tangent, rate, radius):
  """Sufficient bound within one cone of forward directions."""
  bound = rate*np.maximum.accumulate(radius)[1:]
  return (np.all(np.einsum('ij,ij->i', delta, tangent[:-1]) > bound)
          and np.all(delta @ tangent[-1] > bound*(tangent[1:] @ tangent[-1])))
####


def _ordered_turn(s: PlumeSections, delta, bound, rate):
  """Certify wider turns in overlapping cones before the pairwise fallback.

  For later chords in [i, j), every tangent is a positive combination
  of the two limiting rays. Every center increment in this block must
  advance on both rays. Test all earlier disks against the two planes
  through center i. By convexity the endpoint tests enclose the entire
  earlier chord, using the same radius bound as the pairwise check.
  Start the local fan at the first inconclusive chord so no pair is lost.
  """
  c, t = s.center_m, s.tangent
  angle = np.arctan2(np.linalg.norm(t[:, 1:], axis=1), t[:, 0])
  edges = np.unique(np.searchsorted(angle, np.arange(0., angle[-1], pi/24)))
  for i, j in zip(edges, np.r_[edges[1:], len(t)-1], strict=True):
    if i == j:
      continue
    ####
    k = i
    for ray in (t[i], t[j]):
      if np.any(delta[i:j] @ ray <= 0.):
        return False
      ####
      # A chord is excluded only after passing on both rays.
      d = (c[i]-c[:i+1]) @ ray
      extent = np.linalg.norm(np.cross(t[:i+1], ray), axis=1)
      weak = np.flatnonzero((d[:-1] <= bound[:i]*extent[:-1]) | (d[1:] <= bound[:i]*extent[1:]))
      if weak.size:
        k = min(k, int(weak[0]))
      ####
    ####
    if t[k] @ t[j] <= 0. or not _ordered_fan(delta[k:j], t[k:j+1], rate[k:j], s.radius_m[k:j+1]):
      return False
    ####
  ####
  return True
####


def _separated_disks(s: PlumeSections, cosine: np.ndarray, sine: np.ndarray) -> bool:
  """Tighter certificate when the linear-time bound across future turns fails.

  For earlier and later centers A,B with unnormalized tangents U,V, the
  entire earlier disk must lie behind the later plane. This requires
  (B-A)·V > R(A) |U×V|/|U|. Bound R/|U| over the earlier chord, then use
  convexity of the cross-product norm in either interpolation coordinate.
  The remaining lower bound is affine on the first chord and quadratic on
  the second. Check both endpoints of the first and all three Bernstein
  coefficients on the second. Only the shared endpoint can be equal.
  """
  c, t = s.center_m, s.tangent
  delta = np.diff(c, axis=0)
  bound = np.maximum(s.radius_m[:-1], s.radius_m[1:])*np.sqrt(2/(1+cosine))

  def dot(a, b):
    return np.einsum('ij,ij->i', a, b)
  ####

  # Within a chord the positive parameter difference factors out.
  if np.any(np.minimum(dot(delta, t[:-1]), dot(delta, t[1:])) <= bound*sine):
    return False
  ####
  if t[-1, 0] < 0. and _ordered_turn(s, delta, bound, 2*sine/(1+cosine)):
    return True
  ####
  for i, limit in enumerate(bound[:-1]):
    future = t[i+1:]
    for k in (i, i+1):
      d = c[i+1:]-c[k]
      margin = limit*np.linalg.norm(np.cross(t[k], future), axis=1)
      endpoints = dot(d, future)-margin
      middle = dot(d[1:], future[:-1])+dot(d[:-1], future[1:])-margin[:-1]-margin[1:]
      if np.any(endpoints[k-i:] <= 0.) or np.any(middle <= 0.):
        return False
      ####
    ####
  ####
  return True
####


def _sweep_check(s: PlumeSections, *, linear_only: bool = False) -> float:
  """Certify disk separation for this planar, monotonically turning sweep.

  With linearly blended unit tangents before normalization, angle rate
  per interval is bounded by sin(turn)/cos²(turn/2). For every future
  tangent, forward motion must exceed rotation of all previous radii.
  It suffices to test the two rays bounding the cone of future tangents.
  This makes an all-disks check linear in the number of annular stations.
  """
  if np.any(np.diff(s.arc_m) <= 0) or np.any(s.radius_m <= 0) or np.any(s.radius_m < s.core_radius_m):
    raise ValueError('Invalid arc or radius in the swept plume')
  ####
  if len(s.arc_m) == 1:
    return 0.
  ####
  t = s.tangent
  a, b = t[:-1], t[1:]
  delta = np.diff(s.center_m, axis=0)
  sine = np.linalg.norm(np.cross(a, b), axis=1)
  cosine = np.einsum('ij,ij->i', a, b)
  rate = 2*sine/(1+cosine)
  if np.any(cosine <= 0.) or np.any(np.diff(t[:, 0]) > 1.e-12):
    raise ValueError('Invalid turn in the swept plume')
  ####
  if ((t[-1, 0] < 0. or not _ordered_fan(delta, t, rate, s.radius_m))
      and (linear_only or not _separated_disks(s, cosine, sine))):
    raise SweepOverlapError('Cannot certify a single-valued sweep under this crosswind')
  ####
  return float(np.max(rate*np.maximum(s.radius_m[1:], s.radius_m[:-1])/np.diff(s.arc_m)))
####


def audit_plume(case: FullPlumeCase, core: CoreFlow, s: PlumeSections, profile: LayerRings | None = None) -> FluxCheck:
  """Reintegrate SI areas and primitives, subtracting ambient imports at every disk."""
  m, j, h = core.source.mass_flow_kgps, core.source.thrust_N, core.source.energy_W
  wind = np.asarray(case.wind_mps)
  cp = case.gas.specific_heat_pressure_JpkgK
  cpa = case.ambient_gas.specific_heat_pressure_JpkgK
  ha = cpa*case.ambient_temperature_K+.5*case.wind_speed**2
  if profile is None:
    if case.profile is not None and np.any(s.layer_mass_flow_kgps > 0):
      raise ValueError('Missing radial states for the requested mixing profile')
    ####
    area = pi*(s.radius_m**2-s.core_radius_m**2)
    layer = area*s.layer_density_kgpm3*s.layer_velocity_mps
    mass = layer.copy()
    impulse = layer*s.layer_velocity_mps
    tracer = layer*s.layer_exhaust_fraction
    mixed_cp = s.layer_exhaust_fraction*cp + (1-s.layer_exhaust_fraction)*cpa
    energy = layer*(mixed_cp*s.layer_temperature_K+.5*s.layer_velocity_mps**2)
  else:
    if not np.array_equal(profile.outer_radius_m[:, -1], s.radius_m):
      raise ValueError('Mixed annuli disagree with the swept surface')
    ####
    area = pi*np.diff(profile.outer_radius_m**2, axis=1, prepend=s.core_radius_m[:, None]**2)
    if (area < 0).any():
      raise ValueError('Mixed annuli overlap')
    ####
    layer = area*profile.density_kgpm3*profile.velocity_mps
    mixed_cp = profile.exhaust_fraction*cp + (1-profile.exhaust_fraction)*cpa
    mass = layer.sum(axis=1)
    impulse = (layer*profile.velocity_mps).sum(axis=1)
    tracer = (layer*profile.exhaust_fraction).sum(axis=1)
    energy = (layer*(mixed_cp*profile.temperature_K+.5*profile.velocity_mps**2)).sum(axis=1)
  ####
  if core.sections is not None:
    near = core.sections
    n = min(len(s.arc_m), len(near.x_m))
    r = near.outer_radius_m[:n]*s.core_scale[:n, None]
    ring = pi*np.diff(r*r, axis=1, prepend=0.)
    u, v = near.axial_velocity_mps[:n], near.radial_velocity_mps[:n]
    gas = near.density_kgpm3[:n]*u*ring
    mass[:n] += gas.sum(axis=1)
    tracer[:n] += gas.sum(axis=1)
    impulse[:n] += (gas*u+(near.static_pressure_Pa[:n]-case.ambient_pressure_Pa)*ring).sum(axis=1)
    energy[:n] += (gas*(cp*near.static_temperature_K[:n]+.5*(u*u+v*v))).sum(axis=1)
  ####
  vector = impulse[:, None]*s.tangent-s.entrained_kgps[:, None]*wind
  vector[:, 0] -= j
  result = FluxCheck(
    float(np.max(abs(mass-s.entrained_kgps-m))/m),
    float(np.max(np.linalg.norm(vector, axis=1))/j),
    float(np.max(abs(energy-s.entrained_kgps*ha-h))/h),
    float(np.max(abs(tracer-m))/m), _sweep_check(s),
  )
  if not np.all(np.isfinite(tuple(vars(result).values()))) or result.maximum_error > 1.e-7:
    raise ValueError(f'Full-plume section conservation failed ({result})')
  ####
  return result
####


def solve_full_plume(case: FullPlumeCase, *, reference: AnnularTrain | None = None) -> PlumeFlow:
  """Solve a case and audit its actual geometry before exposing any results."""
  if case.wind_mps[0] < 0. and not isinstance(case, ObliqueTurnCase):
    raise ValueError('Use solve_counterflow for the forward portion of an opposed jet')
  ####
  source = discharge(case)
  if isinstance(case.mixing, BendLimitedMixing) and source.branch not in ('unchoked', 'internal-shock'):
    raise ValueError('Use a bend limit only for a pressure-matched subsonic discharge')
  ####
  if case.velocity_deficit and source.branch not in ('unchoked', 'internal-shock'):
    raise ValueError('Velocity deficit requires a pressure-matched subsonic discharge')
  ####
  core = solve_core(case, source, reference=reference)
  return _couple(case, core)
####


def still_air_control(flow: PlumeFlow) -> PlumeFlow:
  """Recompute the entire entraining flow from the same pressure solution.

  Restore the input identifier for an explicitly opposed discharge.
  Remove the wind vector and any transverse turn constraint.
  The full core is available even if the first path stopped at a length limit.
  """
  return _couple(flow.case.still_case(), flow.core)
####


def with_crossflow(flow: PlumeFlow, coefficient: float) -> PlumeFlow:
  """Change only wind entrainment, preserving the uncoupled pressure solution.

  The reference core is independent of entrainment. Reintegrate the actual
  path, all mixed states, the sweep check and the flux audit from the exit.
  """
  parameters = flow.case.mixing.model_dump()
  parameters['crossflow_coefficient'] = coefficient
  case = flow.case.model_copy(update={'mixing': type(flow.case.mixing).model_validate(parameters)})
  return _couple(case, flow.core)
####


def _bound_bend(fields: PlumeSections, minimum: float) -> tuple[PlumeSections, BendControl]:
  """Reparameterize a pressure-matched trajectory by its uptake of air.

  Keep the reference entrainment law in its original development coordinate.
  At fixed dilution, the mass, tangent, ring areas and properties are then
  unchanged. Require enough physical length between successive sections for
  their rotation at the specified multiple of the widest upstream radius.
  This geometric assumption is independent of the disk separation audit.
  """
  a, b = fields.tangent[:-1], fields.tangent[1:]
  delta = np.diff(fields.center_m, axis=0)
  rate = 2*np.linalg.norm(np.cross(a, b), axis=1)/(1+np.einsum('ij,ij->i', a, b))
  ds = np.diff(fields.arc_m)
  required = minimum*rate*np.maximum.accumulate(fields.radius_m)[1:]
  extra = np.maximum(required-ds, 0.)
  if not np.any(extra):
    return fields, BendControl(minimum, 0, 0., None, 1.)
  ####
  arc = fields.arc_m+np.r_[0., np.cumsum(extra)]
  # Two event grids can land almost on top of each other. If subtracting
  # the stored endpoints loses half the significand, allow for rounding
  # of both the cumulative offset and the final sum at each endpoint.
  # Apply the same increment to the arc, center and uptake diagnostic.
  close = (extra > 0.) & (required < np.sqrt(np.finfo(float).eps)*arc[1:])
  if np.any(close):
    extra[close] += 4*np.spacing(arc[1:][close])
    arc = fields.arc_m+np.r_[0., np.cumsum(extra)]
  ####
  offsets = np.cumsum(delta*(extra/ds)[:, None], axis=0)
  centers = fields.center_m+np.vstack((np.zeros(3), offsets))
  ids = np.flatnonzero(extra)
  control = BendControl(minimum, len(ids), float(extra.sum()), float(arc[ids[-1]+1]), float(np.min(ds/(ds+extra))))
  return replace(fields, arc_m=arc, center_m=centers), control
####


def _couple(case: FullPlumeCase, core: CoreFlow, *, extra_dilutions: tuple[float, ...] = ()) -> PlumeFlow:
  """Couple a pressure solution, optionally sampling more log mass ratios in its tail.

  Additional stations never determine completion. They mark recovery
  events lying inside the retained trajectory after core transfer.
  """
  if any(q < 0 or not np.isfinite(q) for q in extra_dilutions):
    raise ValueError('Additional log mass ratios must be finite and nonnegative')
  ####
  source = core.source
  if core.route == 'free':
    arc = core.x_m
    centers = np.zeros((len(arc), 3))
    centers[:, 0] = arc
    dilution, scale = np.zeros_like(arc), np.ones_like(arc)
    drivers = ()
  else:
    arc, centers, dilution, scale, drivers = _trajectory(case, core, extra_dilutions)
  ####
  stop = 'mixed-to-thresholds' if core.has_tail else (core.window_stop or core.stop)
  limit = case.extent.max_arc_length_m
  if limit is not None and limit < arc[-1]:
    # Retain only whole native sections. A drawing limit cannot certify decay.
    k = int(np.searchsorted(arc, limit, side='right'))
    arc, centers, dilution, scale = arc[:k], centers[:k], dilution[:k], scale[:k]
    stop, drivers = 'spatial-domain-limit', ()
  ####
  fields = _layers(case, core, arc, centers, dilution, scale)
  profile = radial_layer(case, source, fields)
  if profile is not None:
    fields = replace(fields, radius_m=profile.outer_radius_m[:, -1])
  ####
  bend = None
  if isinstance(case.mixing, BendLimitedMixing):
    minimum = case.mixing.minimum_bend_radii
    reference = fields
    fields, bend = _bound_bend(reference, minimum)
    if limit is not None and fields.arc_m[-1] > limit:
      # Length can only increase. Recompute the control on the retained
      # prefix so that diagnostics never include a discarded interval.
      k = int(np.searchsorted(fields.arc_m, limit, side='right'))
      prefix = PlumeSections(**{name: values[:k] for name, values in vars(reference).items()})
      fields, bend = _bound_bend(prefix, minimum)
      if profile is not None:
        profile = LayerRings(**{name: values[:k] for name, values in vars(profile).items()})
      ####
      stop, drivers = 'spatial-domain-limit', ()
    ####
  ####
  audit = audit_plume(case, core, fields, profile)
  return PlumeFlow(case, core, fields, audit, stop, drivers, profile, bend)
####
