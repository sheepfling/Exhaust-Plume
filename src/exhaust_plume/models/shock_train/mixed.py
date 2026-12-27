"""A conditional pressure solution through a mixed subsonic/supersonic region.

Relax the constant-enthalpy steady flow equations and outer contact in pseudo
time on a short domain. The exit radius, density and sound speed are one.
Only use the *stationary* fluxes of this calculation. At a uniformly
supersonic section, switch to the annular march with the measured local
mass, momentum and velocity of each ring at the fixed inlet total enthalpy.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import ceil, cos, exp, log, pi
from typing import Literal

import numpy as np
from pydantic import Field, field_validator

from exhaust_plume.models.nozzle import NozzleExitState
from exhaust_plume.models.shock_train.annular import (
  AnnularSections, AnnularSettings, AnnularStop, AnnularTrain, _advance, _areas, _audited_sections,
  SonicExit, _InitialSection, _cells, _check_sonic_exit, _matched_exit, audit_annular_fluxes, exit_rings,
)


class MixedStart(AnnularSettings):
  """Experimental finite volume start for a supersonic circular exit.

  The downstream buffer belongs to the stationarity and outflow checks
  only. Changing the physical handoff, numerical outlet or ring count
  provides independent sensitivity tests.
  """

  mixed_handoff_diameters: float = Field(gt=0)
  buffer_diameters: float = Field(default=.5, gt=0)
  axial_refinement: float = Field(default=1., gt=0)
  first_order_columns: int = Field(default=4, ge=0)
  pseudo_cfl: float = Field(default=.42, gt=0, le=.5)
  accelerate: bool = True
  max_iterations: int = Field(default=30000, ge=1)
####


class SonicFaceStart(MixedStart):
  """Apply the choked discharge on the inlet face, without a density drop.

  The mixed domain can include the exactly sonic section. The outgoing
  buffer has the same strictly supersonic requirement as a divergent jet.
  """

  sonic_inlet: Literal[True]

  @field_validator('sonic_inlet', mode='before')
  @classmethod
  def _explicit(cls, value):
    if value is not True:
      raise ValueError('Direct sonic injection must be explicitly enabled')
    ####
    return value
  ####
####


class RampedStart(MixedStart):
  """Initialize relaxation gradually, then enforce the requested pressure throughout."""

  pressure_ramp_steps_per_ring: int = Field(gt=0)
####


class RampedSonicFaceStart(SonicFaceStart, RampedStart):
  """Use the same initial guess procedure at a physical Mach 1 inlet."""
####


class TwoSidedStart(RampedStart):
  """Resolve either sign of contact speed during relaxation only.

  Recheck the stationary field with the forward operator. A prescribed
  pressure ramp is part of this independent start.
  """

  axial_relaxation: Literal['two-sided']
####


class TwoSidedSonicFaceStart(SonicFaceStart, TwoSidedStart):
  """Ramped two-sided iteration at a direct Mach 1 inlet."""
####


@dataclass(frozen=True)
class MixedCheck:
  """Numerical closure on the entire finite volume domain, including its buffer."""

  axial_columns: int
  iterations: int
  stationary_residual: float
  maximum_flux_error: float
  maximum_local_enthalpy_deviation: float
  maximum_local_stagnation_excess: float
  handoff_m: float
  buffer_end_m: float
  minimum_outgoing_axial_mach: float
  subsonic_stations: int
  maximum_mean_stagnation_change: float
####


def _limited(a, b):
  """Half a minmod slope on monotone data, zero at an extremum."""
  return .5*np.where(a*b > 0., np.sign(a)*np.minimum(abs(a), abs(b)), 0.)
####


def _conserved(w):
  rho, u, v, _ = w
  return np.array([rho, rho*u, rho*v])
####


def _primitive(state, gamma, h0):
  """For this uniform adiabatic inlet, steady energy is h0 times mass."""
  rho, j, k = state
  u, v = j/rho, k/rho
  p = (gamma-1.)/gamma*rho*(h0-.5*(u*u+v*v))
  if np.min(p) <= 0. or np.min(rho) <= 0.:
    raise ValueError('Nonphysical mixed-flow volume')
  ####
  return np.array([rho, u, v, p])
####


def _trace(w, gamma, h0):
  """Build the isenthalpic flux state during every residual evaluation.

  Keep pressure, both Mach components and the entire momentum flux
  tensor of the reconstructed wave. This approximation affects mass
  transport. The iteration must converge with this flux in place.
  """
  rho, u, v, p = w
  factor = h0/(gamma/(gamma-1.)*p/rho+.5*(u*u+v*v))
  speed = np.sqrt(factor)
  return np.array([rho/factor, u*speed, v*speed, p])
####


def _flux(w, nx, nr, speed):
  """Mass and both momentum fluxes on the moving face."""
  _, u, v, p = w
  q = _conserved(w)
  flux = q*(nx*u+nr*v-speed)
  flux[1] += p*nx
  flux[2] += p*nr
  return flux, q
####


def _transverse(left, right, slope, speed, gamma):
  """HLLC mass and momentum fluxes between two moving radial volumes.

  Speeds use the unnormalized normal (-slope, 1). The moving frame
  enters the jumps through the normal relative speed. Preserve the
  tangential velocity on the appropriate side of the contact.
  """
  length = np.hypot(1., slope)
  a = np.sqrt(gamma*left[3]/left[0])*length
  b = np.sqrt(gamma*right[3]/right[0])*length
  u = left[2]-slope*left[1]-speed
  v = right[2]-slope*right[1]-speed
  lo = np.minimum(u-a, v-b)
  hi = np.maximum(u+a, v+b)
  jl = left[0]*(lo-u)
  jr = right[0]*(hi-v)
  contact = (u*jl-v*jr+(right[3]-left[3])*length**2)/(jl-jr)
  pressure = left[3]+jl*(contact-u)/length**2
  inner = contact > 0.
  state = np.where(inner, left, right)
  jump = (contact-np.where(inner, u, v))/length**2
  state[1] -= slope*jump
  state[2] += jump
  state[0] = np.where(inner, jl/(lo-contact), jr/(hi-contact))
  state[3] = pressure
  if np.any(((pressure <= 0.) | (state[0] <= 0.)) & (lo < 0.) & (hi > 0.)):
    raise ValueError('Nonphysical transverse wave in mixed-flow start')
  ####
  flux = _flux(state, -slope, 1., speed)[0]
  if np.any(lo >= 0.):
    flux = np.where(lo >= 0., _flux(left, -slope, 1., speed)[0], flux)
  ####
  if np.any(hi <= 0.):
    flux = np.where(hi <= 0., _flux(right, -slope, 1., speed)[0], flux)
  ####
  return flux
####


def _wave(pressure, w, sound, gamma):
  """Velocity jump and derivative on the shock or rarefaction curve."""
  rho, _, _, p = w
  offset = (gamma-1.)/(gamma+1.)*p
  root = np.sqrt(2./(gamma+1.)/rho/(pressure+offset))
  ratio = (pressure/p)**((gamma-1.)/(2*gamma))
  value = np.where(pressure > p, (pressure-p)*root, 2*sound/(gamma-1.)*(ratio-1.))
  derivative = np.where(pressure > p, root*(1.-.5*(pressure-p)/(pressure+offset)), sound*ratio/(gamma*pressure))
  return value, derivative
####


def _axial_face(left, right, gamma, *, two_sided=False):
  """Exact ideal-gas Riemann trace at x/t = 0, including a sonic fan.

  A two-wave *average* can have no physical state with the same four
  fluxes near Mach one. Use one actual gas state at each axial face.
  The transverse speed comes from the upstream side of the contact.
  """
  rho, u, _, p = left
  a = np.sqrt(gamma*p/rho)
  ma2 = (u/a)**2
  # A shock stationary against the left state gives an upper bound
  # on star pressure if the right state lies below it in pressure
  # and above it in velocity. Then every wave moves downstream.
  stationary = p*(1.+2*gamma/(gamma+1.)*(ma2-1.))
  # Use the shortcut only for u > a. Subsonic iterates may be at rest.
  speed = u*(gamma-1.+2./np.maximum(ma2, 1.))/(gamma+1.)
  mask = (u <= a) | (right[3] > stationary) | (right[1] < speed)
  if not np.any(mask):
    return left
  ####
  up, down, a = left[:, mask], right[:, mask], a[mask]
  rho, u, _, p = up
  b = np.sqrt(gamma*down[3]/down[0])
  star = .5*(p+down[3])
  for _ in range(18):
    f, df = _wave(star, up, a, gamma)
    h, dh = _wave(star, down, b, gamma)
    mismatch = f+h+(down[1]-u)
    if np.max(abs(mismatch)) < 3.e-13:
      break
    ####
    # Safeguard the Newton iterate. No gas pressure is clipped.
    star = np.maximum(.25*star, star-mismatch/(df+dh))
  else:
    raise ValueError('Could not resolve the mixed-flow axial Riemann problem')
  ####
  velocity = u-f
  reverse = velocity <= 0.
  has_reverse = np.any(reverse)
  if has_reverse:
    if not two_sided:
      raise ValueError('Mixed start cannot supply a forward Riemann contact')
    ####
    # Reflect the right state into a left problem. Only the axial
    # component changes sign. Use the right shock or expansion curve
    # and the common star pressure just computed for this face.
    up[:, reverse] = down[:, reverse]
    up[1, reverse] *= -1.
    rho, u, _, p = up
    a[reverse] = b[reverse]
    velocity[reverse] = -(down[1, reverse]+h[reverse])
  ####
  ratio = star/p
  beta = (gamma-1.)/(gamma+1.)
  shock_speed = u-a*np.sqrt(.5*(1.+1./gamma)*ratio+.5*(1.-1./gamma))
  shock = ratio > 1.
  behind = np.where(shock, shock_speed <= 0., u <= a)
  fan = (~shock) & (velocity > a*ratio**((gamma-1.)/(2*gamma)))
  # Inside a transonic expansion fan the state at the face is sonic.
  sonic = 2./(gamma+1.)*(1.+.5*(gamma-1.)*u/a)
  if np.any(fan & (sonic <= 0.)):
    raise ValueError('Could not resolve the mixed-flow axial Riemann problem at a vacuum interface')
  ####
  pr = np.where(fan, np.where(fan, sonic, 1.)**(2*gamma/(gamma-1.)), ratio)
  trace = left.copy()
  trace[0, mask] = np.where(behind, rho*np.where(shock, (ratio+beta)/(ratio*beta+1.), pr**(1./gamma)), rho)
  trace[1, mask] = np.where(behind, np.where(fan, a*sonic, velocity), u)
  trace[3, mask] = np.where(behind, pr*p, p)
  if has_reverse:
    trace[1, mask] *= np.where(reverse, -1., 1.)
    trace[2, mask] = up[2]
  ####
  return trace
####


class _Domain:
  """Uniform x and r/R mesh. B is the squared moving contact radius.

  Q = B U stores the mass and both momentum components per unit fractional area.
  The geometric slope uses exactly the same face areas as the axial flux.
  Every radial face is shared. Only ambient pressure acts on the contact.
  """

  def __init__(self, mach: float, gamma: float, ratio: float, options: MixedStart, lip_slope: float = 0.):
    self.g, self.options = gamma, options
    n = options.rings
    self.cut = ceil(2.*options.mixed_handoff_diameters*n*options.axial_refinement)
    self.dx = 2.*options.mixed_handoff_diameters/self.cut
    self.columns = self.cut+ceil(2.*options.buffer_diameters/self.dx)
    if self.cut < 2 or self.columns <= options.first_order_columns:
      raise ValueError('Mixed-flow grid is too short for the requested reconstruction')
    ####
    self.edges = np.arange(n+1, dtype=float)/n
    self.weights = np.diff(self.edges**2)
    self.pa = 1./(gamma*ratio)
    _, axial, radial = exit_rings(n, lip_slope)
    self.inlet = np.array([np.ones(n), mach*axial, mach*radial, np.full(n, 1./gamma)])
    self.h0 = 1./(gamma-1.)+.5*mach*mach
    self.q = np.broadcast_to(_conserved(self.inlet)[:, :, None], (3, n, self.columns)).copy()
    self.area = np.ones(self.columns)
  ####

  def _reconstruct(self, w, area):
    x = np.zeros_like(w)
    r = np.zeros_like(w)
    dw = np.diff(w, axis=2)
    dr = np.diff(w, axis=1)
    r[:, 1:-1] = _limited(dr[:, :-1], dr[:, 1:])
    r[2, 0] = .5*dr[2, 0]
    x[:, :, 1:-1] = _limited(dw[:, :, :-1], dw[:, :, 1:])
    x[:, :, 0] = _limited(2.*(w[:, :, 0]-self.inlet), dw[:, :, 0])
    da = np.diff(area)
    right = area.copy()
    right[1:-1] += _limited(da[:-1], da[1:])
    right[0] += _limited(2.*(area[0]-1.), da[0])
    # The pressure jumps at the lip. Retain first-order fluxes over
    # the first few columns. Their physical length shrinks on refinement.
    first = self.options.first_order_columns
    x[:, :, :first] = r[:, :, :first] = 0.
    right[:first] = area[:first]
    return x, r, right
  ####

  def residual(self, q, area, *, forward_only=False):
    g, dx, n = self.g, self.dx, self.options.rings
    radius = np.sqrt(area)
    w = _primitive(q/area, g, self.h0)
    rho, u, v, p = w
    sound = np.sqrt(g*p/rho)
    sx, sr, right = self._reconstruct(w, area)
    slope = np.diff(right, prepend=1.)/(2.*dx*radius)
    # Normal solution of the single outgoing wave that gives p = pa.
    wave, _ = _wave(self.pa, w[:, -1], sound[-1], g)
    motion = v[-1]-slope*u[-1]-np.hypot(1., slope)*wave
    growth = 2.*radius*motion

    faces = np.empty((4, n, self.columns+1))
    faces[:, :, 0] = self.inlet
    two_sided = isinstance(self.options, TwoSidedStart) and not forward_only
    internal = _axial_face((w+sx)[:, :, :-1], (w-sx)[:, :, 1:], g, two_sided=two_sided)
    faces[:, :, 1:-1] = _trace(internal, g, self.h0)
    faces[:, :, -1] = w[:, :, -1]
    axial = _flux(faces, 1., 0., 0.)[0]*np.r_[1., right]
    eta = self.edges[1:-1, None]
    radial = np.empty((3, n+1, self.columns))
    radial[:, 0] = 0.
    inner = _trace((w+sr)[:, :-1], g, self.h0)
    outer = _trace((w-sr)[:, 1:], g, self.h0)
    radial[:, 1:-1] = 2.*radius*eta*_transverse(inner, outer, slope*eta, motion*eta, g)
    radial[0, -1] = 0.
    radial[1, -1] = -2.*radius*slope*self.pa
    radial[2, -1] = 2.*radius*self.pa
    change = np.diff(radial, axis=1)
    # The pressure source is the integral of p/r with the cylindrical
    # Jacobian. Damping transfers radial kinetic energy into heat.
    change[2] -= 2.*radius*p/n
    rhs = -np.diff(axial, axis=2)/dx-change/self.weights[:, None]
    rhs[2] -= self.options.radial_relaxation*radius*sound*rho*v
    dt = self.options.pseudo_cfl/(
      (abs(u)+sound).max(axis=0)/dx + (abs(v)+abs(slope*u+motion)+np.hypot(1., slope)*sound).max(axis=0)*n/radius
    )
    return rhs, growth, dt, faces, right
  ####

  def _accelerate(self, q, area, diff, history, previous):
    """Safeguarded Anderson mixing of the near-stationary RK iterates.

    Minimize the norm of a linear combination of recent increments.
    Check a candidate against the original equations. A failed trial
    retains the normal RK step, never an adjusted gas field.
    """
    y = np.r_[q.ravel(), area]
    samples = history.copy()
    history.append((y, diff))
    if len(history) > 8:
      history.pop(0)
    ####
    if not samples:
      return q, area
    ####
    slope = np.array([s-diff for _, s in samples])
    gram = slope @ slope.T
    ridge = 1.e-11*np.trace(gram)
    if ridge <= 0.:
      return q, area
    ####
    weights = np.linalg.solve(gram+ridge*np.eye(len(gram)), -slope @ diff)
    if np.sum(abs(weights)) >= 100.:
      return q, area
    ####
    trial = y+sum(a*(x-y) for a, (x, _) in zip(weights, samples, strict=True))
    boundary = trial[-self.columns:]
    candidate = trial[:-self.columns].reshape(q.shape)
    if np.min(boundary) <= 0. or np.min(candidate[0]) <= 0.:
      return q, area
    ####
    try:
      rhs, rate, *_ = self.residual(candidate, boundary)
    except (ValueError, FloatingPointError):
      return q, area
    ####
    if max(abs(rhs).max(), abs(rate).max()) < 2.*previous:
      return candidate, boundary
    ####
    return q, area
  ####

  def _initial_guess(self, steps: int):
    """Relax the contact before measuring stationarity at the target pressure.

    The initial uniform discharge otherwise sees the full pressure jump
    simultaneously at every downstream column. Only the iterate survives
    startup. No face flux, residual, or acceleration history carries over.
    """
    target = self.pa
    q, area = self.q, self.area
    try:
      for i in range(1, steps+1):
        weight = .5*(1.-cos(pi*i/steps))
        self.pa = exp(log(1./self.g)*(1.-weight)+log(target)*weight)
        delta, change, dt, *_ = self.residual(q, area)
        predictor, movement, *_ = self.residual(q+dt*delta, area+dt*change)
        q = q+.5*dt*(delta+predictor)
        area = area+.5*dt*(change+movement)
      ####
      return q, area
    finally:
      self.pa = target
    ####
  ####

  def stationary(self):
    """Require the equations and the free boundary to settle on two consecutive checks."""
    startup = 0
    if isinstance(self.options, RampedStart):
      startup = self.options.pressure_ramp_steps_per_ring*self.options.rings
    ####
    remaining = self.options.max_iterations-startup
    if remaining < 1:
      raise ValueError('Mixed-flow iteration limit before stationarity (startup exhausted budget)')
    ####
    q, area = self._initial_guess(startup)
    error = float("inf")
    history = []
    settled = False
    for i in range(remaining+1):
      delta, change, dt, faces, right = self.residual(q, area)
      if i % 50 == 0 or i == remaining:
        error = max(float(np.max(abs(delta))), float(np.max(abs(change))))
        if error <= 1.e-8 and isinstance(self.options, TwoSidedStart):
          # Both successful checks must reproduce the forward-only
          # discretization. Never retain a reversing flow or its flux.
          delta, change, dt, faces, right = self.residual(q, area, forward_only=True)
          error = max(float(np.max(abs(delta))), float(np.max(abs(change))))
        ####
        if error <= 1.e-8 and settled:
          self.q, self.area = q, area
          return startup+i, error, faces, np.r_[1., right]
        ####
        settled = error <= 1.e-8
      ####
      if i == remaining:
        break
      ####
      predictor, movement, *_ = self.residual(q+dt*delta, area+dt*change)
      q = q+.5*dt*(delta+predictor)
      area = area+.5*dt*(change+movement)
      # A reflected wave can leave a persistent oscillation at the
      # outer contact. Waiting indefinitely for a small residual would
      # disable acceleration precisely on these grids. After a longer
      # startup, let the same safeguarded step try to damp this mode.
      ready = i > 10*self.columns and (error < .1 or i > 30*self.columns)
      if self.options.accelerate and ready and i%10 == 9 and error > 1.e-8:
        diff = np.r_[(dt*(delta+predictor)).ravel(), dt*(change+movement)]
        q, area = self._accelerate(q, area, diff, history, max(abs(delta).max(), abs(change).max()))
      ####
    ####
    raise ValueError(f'Mixed-flow iteration limit before stationarity (residual {error:.3g})')
  ####
####


@dataclass(frozen=True, eq=False)
class _Entrance:
  sections: AnnularSections
  check: MixedCheck
####


def _prefix(s: AnnularSections, end: int) -> AnnularSections:
  return AnnularSections(**{k: field[:end+1] for k, field in vars(s).items()})
####


@dataclass(frozen=True, eq=False)
class _StationaryFaces:
  cut: int
  columns: int
  dx: float
  edges: np.ndarray
  weights: np.ndarray
  iterations: int
  residual: float
  state: np.ndarray
  area: np.ndarray
  minimum_volume_u: float
  minimum_buffer_mach: float
####


@dataclass(frozen=True)
class _InletProblem:
  mach: float
  gamma: float
  pressure_ratio: float
  options: MixedStart
  lip_slope: float
####


@lru_cache(maxsize=1)
def _stationary_faces(inlet: _InletProblem) -> _StationaryFaces:
  """Use the last dimensionless solution for identical inlet problems.

  The complete inputs to _Domain form the key. Dimensional face values,
  enthalpy, fluxes, downstream continuation and mixing are all recomputed.
  """
  gamma = inlet.gamma
  domain = _Domain(inlet.mach, gamma, inlet.pressure_ratio, inlet.options, inlet.lip_slope)
  with np.errstate(divide='raise', over='raise', invalid='raise'):
    iterations, residual, w, area = domain.stationary()
  ####
  qrho, qu, _, qp = _primitive(domain.q/domain.area, gamma, domain.h0)
  volume_axial = qu/np.sqrt(gamma*qp/qrho)
  for a in (domain.edges, domain.weights, w, area):
    a.flags.writeable = False
  ####
  return _StationaryFaces(domain.cut, domain.columns, domain.dx, domain.edges, domain.weights, iterations, residual,
                          w, area, float(np.min(qu)), float(volume_axial[:, domain.cut:].min()))
####


def _inlet(e: NozzleExitState | SonicExit, pa: float, options: MixedStart, lip_slope: float = 0.) -> _Entrance:
  """Recover actual gas states on the axial faces, including transonic fans."""
  gamma = e.gas.gamma
  domain = _stationary_faces(_InletProblem(e.mach, gamma, e.static_pressure_Pa/pa, options, lip_slope))
  with np.errstate(divide='raise', over='raise', invalid='raise'):
    rho, u, v, p = domain.state.transpose(0, 2, 1)
    speed = e.velocity_mps/e.mach
    sound = np.sqrt(gamma*p/rho)
    axial = u/sound
    mach = np.hypot(u, v)/sound
    radii = e.radius_m*np.sqrt(domain.area[:, None])*domain.edges[None, 1:]
    x = np.arange(domain.columns+1)*(e.radius_m*domain.dx)
    t = e.static_temperature_K*(gamma*p/rho)
    s = AnnularSections(x, radii, p*gamma*e.static_pressure_Pa, t, rho*e.density_kgpm3, u*speed, v*speed, mach)
    total = 1.+.5*(gamma-1.)*mach*mach
    enthalpy = t*total/e.total_temperature_K
    stagnation = s.static_pressure_Pa*total**(gamma/(gamma-1.))/e.total_pressure_Pa
  ####
  minimum = float(min(axial[domain.cut:].min(), domain.minimum_buffer_mach))
  if not np.all(np.isfinite(domain.state)) or min(np.min(u), domain.minimum_volume_u) <= 0. or minimum <= 1.001:
    raise ValueError('Need forward flow and a supersonic handoff through the entire outlet buffer')
  ####
  audit = audit_annular_fluxes(s, e, pa, exit_lip_slope=lip_slope)
  error = max(audit.max_relative_errors)
  if error > 1.e-8:
    raise ValueError('Mixed-flow face states fail the dimensional flux audit')
  ####
  if float(abs(enthalpy-1.).max()) > 1.e-10:
    raise ValueError('Mixed-flow local enthalpy balance failed')
  ####
  dm = rho*u*domain.weights
  mean = (stagnation*dm).sum(axis=1)/dm.sum(axis=1)
  first = 1 if isinstance(e, SonicExit) else 0  # Exclude a prescribed sonic face from the interior count.
  check = MixedCheck(domain.columns, domain.iterations, domain.residual, error, float(abs(enthalpy-1.).max()),
                     max(0., float(stagnation.max()-1.)), float(x[domain.cut]), float(x[-1]), minimum,
                     int((axial[first:domain.cut+1].min(axis=1) <= 1.+1.e-12).sum()), float(np.max(mean[1:]/mean[:-1]-1.)))
  return _Entrance(_prefix(s, domain.cut), check)
####


@dataclass(frozen=True)
class _Handoff:
  """Carry the full outgoing state, the open wave phase and all earlier cycle boundaries."""

  initial: _InitialSection
  moment: float
  weak: int
  boundaries: tuple[int, ...]
####


def _prepare_handoff(e: NozzleExitState | SonicExit, pa: float, options: MixedStart,
                     s: AnnularSections, lip_slope: float = 0.) -> _Handoff | AnnularTrain:
  """Use all accepted disks once, retaining the phase of any open cycle."""
  limit = options.max_axial_distance_m
  end = len(s.x_m)-1 if limit is None else int(np.searchsorted(s.x_m, limit, side='right'))-1
  end = min(end, options.max_steps)
  phase = 1 if e.static_pressure_Pa > pa or lip_slope else -1
  area = _areas(s)
  mass = area*s.density_kgpm3*s.axial_velocity_mps
  moment = phase*(mass*s.radial_velocity_mps*s.outer_radius_m).sum(axis=1)
  peaks = np.max(abs(s.static_pressure_Pa/pa-1.), axis=1)
  boundaries = [0]
  weak = 0
  stop = None
  for i in range(1, end+1):
    if moment[i-1] < 0. <= moment[i]:
      peak = float(peaks[boundaries[-1]:i+1].max())
      boundaries.append(i)
      weak = weak+1 if peak <= options.pressure_tolerance else 0
      if weak >= options.persistence_cells:
        stop = AnnularStop.DECAY
      elif len(boundaries)-1 >= options.max_cells:
        stop = AnnularStop.CELLS
      ####
      if stop is not None:
        end = i
        break
      ####
    ####
  ####
  if stop is None:
    if end == options.max_steps:
      stop = AnnularStop.STEPS
    elif end < len(s.x_m)-1 or (limit is not None and s.x_m[end] >= limit):
      stop = AnnularStop.DOMAIN
    ####
  ####
  if stop is not None:
    short = _prefix(s, end)
    fluxes = audit_annular_fluxes(short, e, pa, exit_lip_slope=lip_slope)
    cells = _cells(short, fluxes, boundaries, e.gas.gamma, pa, options.pressure_tolerance)
    return AnnularTrain(e, pa, options, short, fluxes, cells, stop, lip_slope)
  ####

  # Change coordinates at a single, entirely outgoing face. Use its
  # actual ring masses, radial velocities and inlet total enthalpy. There
  # is no adjustment of the momentum, enthalpy or area at the interface.
  rho, speed = e.density_kgpm3, e.velocity_mps
  scale = rho*speed**2
  u, v = s.axial_velocity_mps[-1]/speed, s.radial_velocity_mps[-1]/speed
  dm = mass[-1]/(rho*speed*e.area_m2)
  specific = rho/(s.density_kgpm3[-1]*u)
  state = np.array([specific, u+(s.static_pressure_Pa[-1]-pa)/scale*specific, v])
  cp = e.gas.specific_heat_pressure_JpkgK
  h0 = cp*e.total_temperature_K/speed**2
  first_moment = phase*float((v*s.outer_radius_m[-1]/e.radius_m) @ dm)
  xmax = np.inf if limit is None else limit/e.radius_m
  remaining = options.model_copy(update={'max_cells': options.max_cells-len(boundaries)+1, 'max_steps': options.max_steps-end})
  initial = _InitialSection(remaining, state, dm, pa/scale, e.gas.gamma, h0, float(state[1] @ dm),
                            float(s.x_m[-1]/e.radius_m), xmax, phase, float(peaks[boundaries[-1]:].max()))
  return _Handoff(initial, first_moment, weak, tuple(boundaries[1:]))
####


def _continue(e: NozzleExitState | SonicExit, pa: float, options: MixedStart, s: AnnularSections, lip_slope: float = 0.) -> AnnularTrain:
  launch = _prepare_handoff(e, pa, options, s, lip_slope)
  if isinstance(launch, AnnularTrain):
    return launch
  ####
  with np.errstate(divide='raise', over='raise', invalid='raise'):
    x, data, indices, stop, rejected = _advance(
      *launch.initial, initial_moment=launch.moment, initial_weak=launch.weak,
    )
  ####
  radius, axial, radial, pressure = data.transpose(1, 0, 2)
  field, fluxes, cells = _audited_sections(
    e, pa, options, x, radius, axial, radial, pressure, indices, lip_slope,
    entrance=s, entrance_boundaries=launch.boundaries,
  )
  if stop == AnnularStop.DECAY and (not cells or cells[-1].weak_count < options.persistence_cells):
    raise ValueError('Reconstructed mixed train does not meet the decay rule')
  ####
  return AnnularTrain(e, pa, options, field, fluxes, cells, stop, lip_slope, rejected_steps=rejected)
####


def solve_mixed_train(e: NozzleExitState | SonicExit, pa: float, settings: MixedStart,
                      *, exit_lip_slope: float = 0.) -> tuple[AnnularTrain, MixedCheck]:
  """Only a stationary, conservative start with an outgoing buffer may feed the march."""
  if isinstance(e, SonicExit):
    if not isinstance(settings, SonicFaceStart) or exit_lip_slope != 0.:
      raise ValueError('An axial sonic face requires explicit sonic inlet settings')
    ####
    _check_sonic_exit(e, pa)
  elif isinstance(settings, SonicFaceStart):
    raise ValueError('A sonic inlet requires a choked converging nozzle')
  elif _matched_exit(e, pa, settings, 1.e-10, exit_lip_slope):
    raise ValueError('A pressure-matched parallel exit needs no mixed start')
  ####
  entrance = _inlet(e, pa, settings, exit_lip_slope)
  train = _continue(e, pa, settings, entrance.sections, exit_lip_slope)
  if any(c.outlet_total_pressure_Pa > c.inlet_total_pressure_Pa*(1.+1.e-7) for c in train.cells):
    raise ValueError('Mass-weighted total pressure gain across a mixed train cycle')
  ####
  return train, entrance.check
####
