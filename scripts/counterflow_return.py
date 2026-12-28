"""Two-way, cold, equal-density comparison in nozzle diameters and opposing speeds.

This is an isothermal diagnostic for the water measurements. It does not consume
a hot plume, prescribe its reversal, or extend the one-way shock calculation.
The open boundary is *behind* the nozzle. Both signs of velocity occupy the
same pressure grid. A tracer labels the fluid that came through the opening.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

import numpy as np
from scipy import sparse
from scipy.interpolate import RegularGridInterpolator
from scipy.sparse.linalg import spsolve


def _grid(distance, cells, growth=.45):
  """Space the faces geometrically, with at most 1/cells near the lip."""
  count = int(np.ceil(np.log1p(growth*distance)/np.log1p(growth/cells)))
  return np.expm1(np.linspace(0., np.log1p(growth*distance), count+1))/growth
####


def _index(mask, start=0):
  result = np.full(mask.shape, -1, dtype=int)
  result[mask] = start+np.arange(mask.sum())
  return result
####


def _matrix(rows, columns, values, shape):
  """Negative indices refer to prescribed data outside the unknown vector."""
  rows, columns, values = np.broadcast_arrays(rows, columns, values)
  take = (rows >= 0) & (columns >= 0) & (values != 0)
  return sparse.coo_matrix((values[take], (rows[take], columns[take])), shape=shape, dtype=float).tocsr()
####


@dataclass
class _Transport:
  """One oriented flux per face, shared with opposite signs by its neighbors."""

  divergence: sparse.csr_matrix
  mean: sparse.csr_matrix
  jump: sparse.csr_matrix
  mean_bc: np.ndarray
  jump_bc: np.ndarray
  advection: sparse.csr_matrix
  advection_bc: np.ndarray
  conductance: np.ndarray
  outlet: np.ndarray

  def weights(self, velocity, diffusivity):
    # Exponential fitting of a one-dimensional convection/diffusion flux.
    # F = m (a+b)/2 + K (a-b), K = d t coth(t), t = m/(2d).
    # At the open boundary the two traces coincide and the gradient vanishes.
    return self.coefficients(self.advection@velocity+self.advection_bc, diffusivity)
  ####

  def coefficients(self, m, diffusivity):
    """Exponential transport for an oriented mass flux and fixed conductance."""
    d = self.conductance*diffusivity
    t = np.divide(.5*m, d, out=np.zeros_like(m), where=d != 0)
    y = np.tanh(t)
    k = d*np.divide(t, y, out=np.ones_like(y), where=t != 0)
    derivative = .5*np.divide(y-t*(1.-y*y), y*y, out=np.zeros_like(t), where=y != 0)
    return m, k, derivative
  ####

  def momentum(self, velocity, viscosity, *, coupled):
    m, k, derivative = self.weights(velocity, viscosity)
    mean = self.mean@velocity+self.mean_bc
    jump = self.jump@velocity+self.jump_bc
    flux = m*mean+k*jump
    jacobian = self.mean.multiply(m[:, None])+self.jump.multiply(k[:, None])
    if coupled:
      jacobian += self.advection.multiply((mean+derivative*jump)[:, None])
    ####
    return self.divergence@flux, self.divergence@jacobian, flux
  ####

  def passive(self, velocity, diffusivity):
    m, k, _ = self.weights(velocity, diffusivity)
    return self.mean.multiply(m[:, None])+self.jump.multiply(k[:, None])
  ####
####


class _Faces:
  """Collect neighbor pairs, diffusive geometry and interpolated advecting fluxes."""

  def __init__(self):
    self.blocks = []
  ####

  def add(self, i, j, area_over_spacing, left, area_left, right=-1, area_right=0., *, keep=True, outlet=False):
    values = np.broadcast_arrays(i, j, area_over_spacing, left, area_left, right, area_right, outlet, keep)
    self.blocks.append(tuple(a[values[-1]] for a in values[:-1]))
  ####

  def operator(self, count, speeds, boundary, *, tracer=False):
    i, j, d, left, a, right, b, outlet = [np.concatenate(v) for v in zip(*self.blocks, strict=True)]
    face = np.arange(len(i))
    lower = _matrix(face, i, 1., (len(i), count))
    upper = _matrix(face, j, 1., (len(i), count))
    # At the outlet both traces come from the same interior value. Only
    # the interior control volume receives this outward flux.
    divergence = _matrix(np.where(outlet, -1, i), face, 1., (count, len(i)))-upper.T
    advection = _matrix(face, left, a, (len(i), speeds))+_matrix(face, right, b, (len(i), speeds))
    prescribed = a*boundary[left]+b*boundary[right]
    lvalue = np.zeros(len(i)) if tracer else boundary[i]
    rvalue = np.zeros(len(i)) if tracer else boundary[j]
    return _Transport(divergence, .5*(lower+upper), lower-upper, .5*(lvalue+rvalue), lvalue-rvalue,
                      advection, prescribed, d, outlet)
  ####
####


class _RingGrid:
  """Staggered geometry shared by the water comparison and the gas return test."""

  def _build(self, body):
    """The outer tube and the aperture can have different radii."""
    self.body = body
    self.dx = np.diff(self.x)
    self.dr = np.diff(self.r)
    self.axial = .5*(self.x[:-1]+self.x[1:])
    self.radius = .5*(self.r[:-1]+self.r[1:])
    self.area = np.pi*np.diff(self.r**2)
    self.side = 2.*np.pi*self.dx[:, None]*self.r[None, :]
    self.fluid = (self.axial[:, None] > 0.) | (self.radius[None, :] > self.r[body])
    self._number()
    self._operators()
  ####

  def _number(self):
    fluid = self.fluid
    self.p = p = _index(fluid)
    axial = np.vstack((fluid[:1], fluid[1:] & fluid[:-1], np.zeros_like(fluid[:1])))
    radial = np.zeros_like(self.side, dtype=bool)
    radial[:, 1:-1] = fluid[:, 1:] & fluid[:, :-1]
    self.u = u = _index(axial)
    # Negative subscripts select the fixed speed. -1 is a stationary face.
    u[-1, :] = -3
    u[self.lip, :self.nozzle] = -2
    self.v = v = _index(radial, int(axial.sum()))
    self.speeds = int(axial.sum()+radial.sum())
    self.volumes = int(fluid.sum())
    self.fixed = fixed = np.r_[np.zeros(self.speeds), -1., float(self.ratio), 0.]
    shape = (self.volumes, self.speeds)
    # This area-weighted divergence also supplies the negative transpose
    # pressure force. No auxiliary pressure interpolation or penalty is used.
    self.div = (_matrix(p, u[1:], self.area, shape)-_matrix(p, u[:-1], self.area, shape)
                + _matrix(p, v[:, 1:], self.side[:, 1:], shape)-_matrix(p, v[:, :-1], self.side[:, :-1], shape))
    self.supply = ((fixed[u[1:]]-fixed[u[:-1]])*self.area)[fluid]
    self.injection = np.zeros(self.volumes)
    self.injection[p[self.lip, :self.nozzle]] = self.ratio*self.area[:self.nozzle]
  ####

  def _operators(self):
    """Integrate over faces of the two velocity grids and the tracer grid."""
    u, v, p = self.u, self.v, self.p
    fluid, area, side = self.fluid, self.area, self.side
    dx, dr = self.dx[:, None], self.dr[None, :]
    h, g = self.lip, self.body
    both = fluid[:, :-1] & fluid[:, 1:]
    fraction = (self.radius**2-self.r[:-1]**2)/np.diff(self.r**2)
    inner, outer = area*fraction, area*(1.-fraction)

    # Axial momentum. Each dual volume takes half the length of the two
    # adjoining pressure cells, including the half-volume at the outlet.
    edges = _Faces()
    edges.add(u[:-1], u[1:], area/dx, u[:-1], .5*area, u[1:], .5*area, keep=fluid)
    edges.add(u[0, g:], u[0, g:], 0., u[0, g:], area[g:], outlet=True)
    after = np.pi*self.r[None, 1:-1]*both*dx
    before = np.vstack([np.zeros_like(after[:1]), after[:-1]])
    faces = v[:, 1:-1]
    prev = np.vstack([np.full_like(faces[:1], -1), faces[:-1]])
    edges.add(u[:-1, :-1], u[:-1, 1:], (before+after)/np.diff(self.radius), prev, before, faces, after,
              keep=(before+after) > 0.)

    # Radial momentum. Split each annulus by its actual area, rather than
    # splitting the through-flow into two equal parts near the axis.
    edges.add(v[:, :-1], v[:, 1:], 2.*np.pi*self.radius*dx/dr, v[:, :-1], (1.-fraction)*side[:, :-1],
              v[:, 1:], fraction*side[:, 1:], keep=fluid)
    prev = np.vstack([np.full_like(faces[:1], -1), faces[:-1]])
    width = np.broadcast_to(np.r_[self.dx[0]*.5, np.diff(self.axial)][:, None], both.shape).copy()
    width[h, :g] = self.dx[h]*.5
    cross = outer[:-1]+inner[1:]
    edges.add(prev, faces, cross/width, u[:-1, :-1], outer[:-1]*fluid[:, :-1], u[:-1, 1:], inner[1:]*fluid[:, 1:],
              keep=both & (np.arange(len(dx))[:, None] > 0))
    edges.add(faces[0, g:], faces[0, g:], 0., u[0, g:-1], outer[g:-1], u[0, g+1:], inner[g+1:], outlet=True)
    edges.add(faces[-1], -1, cross/(.5*self.dx[-1]), u[-1, :-1], outer[:-1], u[-1, 1:], inner[1:])
    # Cylindrical vector Laplacian contributes -v/r^2 to radial diffusion.
    drag = np.zeros(self.speeds)
    drag[faces[both]] = (2.*np.pi*dx*np.log(self.radius[1:]/self.radius[:-1]))[both]
    self.radial_drag = sparse.diags(drag, format='csr')
    self.momentum = edges.operator(self.speeds, self.speeds, self.fixed)

    # The passive equation prescribes total tracer flux at the jet and
    # zero total tracer influx in the opposing air.
    edges = _Faces()
    edges.add(p[:-1], p[1:], area/np.diff(self.axial)[:, None], u[1:-1], area, keep=fluid[:-1] & fluid[1:])
    edges.add(p[:, :-1], p[:, 1:], side[:, 1:-1]/np.diff(self.radius), faces, side[:, 1:-1], keep=both)
    edges.add(p[0, g:], p[0, g:], 0., u[0, g:], area[g:], outlet=True)
    self.tracer = edges.operator(self.volumes, self.speeds, self.fixed, tracer=True)
  ####


  def unpack(self, state):
    """Face velocities, cell pressure. Undefined pressure inside the solid."""
    values = np.r_[state[:self.speeds], self.fixed[-3:]]
    pressure = np.r_[state[self.speeds:], np.nan][self.p]
    return values[self.u], values[self.v], pressure
  ####

  def penetration(self, state):
    """First ring, linear interpolation across the single axial reversal."""
    speed = self.unpack(state)[0][self.lip:, 0]
    changes = np.flatnonzero((speed[:-1] > 0.) & (speed[1:] <= 0.))
    if len(changes) != 1 or speed[0] <= 0. or np.any(speed[changes[0]+1:] > 0.):
      raise ValueError('A single centerline stopping point is unresolved')
    ####
    i = changes[0]
    return float(self.x[self.lip+i]+self.dx[self.lip+i]*speed[i]/(speed[i]-speed[i+1]))
  ####
####


class ReturnGrid(_RingGrid):
  """Staggered finite volumes outside a circular nozzle in an opposing stream.

  Axial faces u, radial faces v, pressure p and tracer c have separate sets of
  indices. Axial x grows with the injected fluid. The open face at x_min has
  a pressure reference and a zero diffusive gradient. The exterior of the
  nozzle tube and the outer coaxial wall are impermeable with zero shear.
  """

  def __init__(self, ratio: float, cells: int = 8, *, extent: float = 1.):
    if not isfinite(ratio) or ratio < 1. or not isfinite(extent) or extent < 1.:
      raise ValueError('Use a jet speed at least equal to the opposing speed, and extent at least one')
    ####
    if type(cells) is not int or cells < 4 or cells % 2:
      raise ValueError('Use an even number of cells per diameter, at least four')
    ####
    self.ratio = ratio
    self.cells = cells
    self.extent = extent
    back = _grid((4.+3.*ratio)*extent, cells)
    front = _grid((8.+14.*ratio)*extent, cells)
    shell = _grid((4.+3.*ratio)*extent-.5, cells)
    self.x = np.r_[-back[:0:-1], front]
    self.r = np.r_[np.arange(cells//2)/cells, .5+shell]
    self.lip = len(back)-1
    self.nozzle = cells//2
    self._build(self.nozzle)
  ####

  def system(self, state, reynolds, *, coupled=True):
    velocity, pressure = state[:self.speeds], state[self.speeds:]
    viscosity = self.ratio/reynolds
    adv, jac, _ = self.momentum.momentum(velocity, viscosity, coupled=coupled)
    residual = adv+viscosity*(self.radial_drag@velocity)-self.div.T@pressure
    matrix = sparse.bmat([[jac+viscosity*self.radial_drag, -self.div.T], [self.div, None]], format='csc')
    return np.r_[residual, self.div@velocity+self.supply], matrix
  ####

  def solve(self, reynolds: float, initial=None, *, freeze_start=False):
    """Damped Newton step with one frozen-transport start for a cold start."""
    if not isfinite(reynolds) or reynolds <= 0.:
      raise ValueError('Expected a positive effective Reynolds number')
    ####
    if initial is None:
      state = np.zeros(self.speeds+self.volumes)
      state[self.u[self.u >= 0]] = -1.
    else:
      state = np.asarray(initial, dtype=float)
      if state.shape != (self.speeds+self.volumes,) or not np.isfinite(state).all():
        raise ValueError('Initial field does not match the pressure grid')
      ####
    ####
    for iteration in range(32):
      residual, jacobian = self.system(state, reynolds, coupled=(initial is not None and not freeze_start) or iteration > 0)
      norm = np.linalg.norm(residual)
      if norm < 1.e-10*self.ratio:
        return state
      ####
      step = spsolve(jacobian, -residual)
      for power in range(10):
        proposal = state+step*2.**(-power)
        if iteration == 0 or np.linalg.norm(self.system(proposal, reynolds)[0]) < norm:
          state = proposal
          break
        ####
      else:
        raise ArithmeticError('Pressure and velocity did not descend together')
      ####
    ####
    raise ArithmeticError('Unresolved axial return on this grid')
  ####

  def seed(self, coarse, state):
    """Interpolate only an initial iterate. Every balance is solved again."""
    if self.ratio != coarse.ratio:
      raise ValueError('Keep the same speed ratio for grid comparison')
    ####
    u, v, pressure = coarse.unpack(state)

    def transfer(x, r, values, xs, rs, mask):
      interp = RegularGridInterpolator((x, r), values)
      xx, rr = np.meshgrid(xs, rs, indexing='ij')
      return interp((np.clip(xx[mask], x[0], x[-1]), np.clip(rr[mask], r[0], r[-1])))
    ####

    out = np.zeros(self.speeds+self.volumes)
    out[self.u[self.u >= 0]] = transfer(coarse.x, coarse.radius, u, self.x, self.radius, self.u >= 0)
    out[self.v[self.v >= 0]] = transfer(coarse.axial, coarse.r, v, self.axial, self.r, self.v >= 0)
    out[self.speeds:] = transfer(coarse.axial, coarse.radius, np.nan_to_num(pressure), self.axial, self.radius, self.fluid)
    return out
  ####

  def dye(self, state, reynolds, schmidt=.7):
    if not all(isfinite(x) and x > 0. for x in (reynolds, schmidt)):
      raise ValueError('Expected positive transport numbers')
    ####
    flux = self.tracer.passive(state[:self.speeds], self.ratio/reynolds/schmidt)
    values = spsolve((self.tracer.divergence@flux).tocsc(), self.injection)
    return ColdField(self, state, values, reynolds, schmidt)
  ####
####


@dataclass(frozen=True)
class ColdField:
  grid: ReturnGrid
  state: np.ndarray
  tracer: np.ndarray
  reynolds: float
  schmidt: float

  @property
  def zero(self):
    return self.grid.penetration(self.state)
  ####

  def sections(self):
    """One cell value for each coordinate. Mask the nozzle body in all channels."""
    grid = self.grid
    u, v, p = grid.unpack(self.state)
    dye = np.r_[self.tracer, np.nan][grid.p]
    axial = .5*(u[:-1]+u[1:])
    radial = .5*(v[:, :-1]+v[:, 1:])
    return dye, np.where(grid.fluid, axial, np.nan), np.where(grid.fluid, radial, np.nan), p
  ####

  def at(self, x, radius):
    """Select the unique annulus at x/D and r/D. The outermost edge is included."""
    if not isfinite(x) or not isfinite(radius) or radius < 0.:
      raise ValueError('Use finite coordinates and a nonnegative radius')
    ####
    g = self.grid
    if x < g.x[0] or x > g.x[-1] or radius > g.r[-1]:
      return None
    ####
    i = min(int(np.searchsorted(g.x, x, side='right'))-1, len(g.dx)-1)
    j = min(int(np.searchsorted(g.r, radius, side='right'))-1, len(g.dr)-1)
    cell = g.p[i, j]
    if cell < 0:
      return None
    ####
    def speed(face):
      return self.state[face] if face >= 0 else g.fixed[face]
    ####

    axial = .5*(speed(g.u[i, j])+speed(g.u[i+1, j]))
    radial = .5*(speed(g.v[i, j])+speed(g.v[i, j+1]))
    return dict(i=i, j=j, tracer=float(self.tracer[cell]), axial=float(axial), radial=float(radial),
                pressure=float(self.state[g.speeds+cell]), returning=bool(axial < 0.), production_claim_allowed=False)
  ####

  def axis(self, signal):
    """Return the centerline approximation on its native grid."""
    g = self.grid
    if signal == 'velocity':
      return g.x[g.lip:], g.unpack(self.state)[0][g.lip:, 0]/g.ratio
    ####
    if signal == 'concentration':
      return g.axial[g.lip:], self.tracer[g.p[g.lip:, 0]]
    ####
    raise ValueError('Unknown axis signal')
  ####

  def value(self, signal, x):
    axis, values = self.axis(signal)
    if not axis[0] <= x <= axis[-1]:
      raise ValueError('Measurement outside the axial sampling interval')
    ####
    return float(np.interp(x, axis, values))
  ####

  def width(self, x, level=.2):
    """Equivalent diameter. Include every band, including returning tracer."""
    g = self.grid
    if not (g.axial[g.lip] <= x <= g.axial[-1] and 0. < level < 1.):
      raise ValueError('Expected an interior section and a fraction between zero and one')
    ####
    i = max(g.lip+1, int(np.searchsorted(g.axial, x)))
    left, right = self.tracer[g.p[i-1]], self.tracer[g.p[i]]
    section = left+(right-left)*((x-g.axial[i-1])/(g.axial[i]-g.axial[i-1]))
    if section[-1] >= level:
      raise ValueError('Contour reaches the radial boundary')
    ####
    # Linear reconstruction in area between ring centers, flat at the axis.
    area = g.r**2
    sites = np.r_[0., .5*(area[:-1]+area[1:]), area[-1]]
    d = np.r_[section[0], section, section[-1]]-level
    low, high = np.minimum(d[:-1], d[1:]), np.maximum(d[:-1], d[1:])
    share = np.divide(high, high-low, where=high > low, out=np.zeros_like(low))
    occupied = np.where(low >= 0., 1., np.where(high < 0., 0., share))
    return float(2.*np.sqrt(occupied@np.diff(sites)))
  ####

  def volume(self, threshold):
    """Cell-constant coverage above a tracer threshold. Count each annulus once."""
    if not 0. < threshold < 1.:
      raise ValueError('Use a tracer threshold between zero and one')
    ####
    g = self.grid
    c, u, _, _ = self.sections()
    mask = c >= threshold
    i, j = np.nonzero(mask)
    if not i.size:
      raise ValueError('No occupied cells for this tracer threshold')
    ####
    occupied = g.dx[i]*g.area[j]
    widths = 2.*np.sqrt(np.sum(mask*g.area, axis=1)/np.pi)
    return dict(level=threshold, cells=int(i.size), x_min_D=float(g.x[i.min()]), x_max_D=float(g.x[i.max()+1]),
                diameter_D=float(widths.max()), outer_radius_D=float(g.r[j.max()+1]), volume_D3=float(occupied.sum()),
                returning_D3=float(occupied[u[i, j] < 0.].sum()), tracer_D3=float(c[i, j]@occupied),
                open_back=bool(mask[0].any()), open_side=bool(mask[:, -1].any()), open_front=bool(mask[-1].any()))
  ####

  def audit(self, *, tolerance=1.e-7):
    """Inspect every scalar and velocity volume and the integrated fluxes.

    Momentum and tracer fluxes include their diffusive parts. The kinetic
    energy calculation resolves physical and numerical diffusion. It does
    not test an equation for heat or compressible total energy.
    """
    g, state = self.grid, self.state
    if not all(isfinite(v) and v > 0. for v in (self.reynolds, self.schmidt, tolerance)):
      raise ValueError('Expected finite positive transport numbers and tolerance')
    ####
    if state.shape != (g.speeds+g.volumes,) or self.tracer.shape != (g.volumes,):
      raise ValueError('Field and pressure grid disagree')
    ####
    if not np.isfinite(state).all() or not np.isfinite(self.tracer).all():
      raise ValueError('Nonfinite field')
    ####
    if self.tracer.min() < -1.e-10 or self.tracer.max() > 1.+1.e-10:
      raise ValueError('Unbounded tracer')
    ####
    u, _, _ = g.unpack(state)
    if (u[0, g.nozzle:] >= 0.).any():
      raise ValueError('The open return plane has an incoming stream')
    ####
    g.penetration(state)
    velocity, pressure = state[:g.speeds], state[g.speeds:]
    nu = g.ratio/self.reynolds
    op = g.momentum
    m, k, _ = op.weights(velocity, nu)
    net, _, flux = op.momentum(velocity, nu, coupled=False)
    mass = g.injection.sum()
    impulse = g.ratio*mass
    upstream = u[0]@g.area
    incoming = -u[-1]@g.area
    continuity = g.div@velocity+g.supply
    volume = max(abs(upstream+incoming+mass), abs(continuity).max(), abs(op.divergence@m).max())/mass

    # Axial faces of the momentum control volumes are the first block of
    # edges. Check every plane on each side of the jet supply separately.
    axial = np.zeros_like(g.fluid, dtype=float)
    axial[g.fluid] = flux[:g.volumes]+pressure*np.broadcast_to(g.area, axial.shape)[g.fluid]
    across = axial.sum(axis=1)
    momentum = net+nu*(g.radial_drag@velocity)-g.div.T@pressure
    momentum = max(abs(momentum).max(), abs(across[:g.lip]-g.area@u[0]**2).max(),
                   abs(across[g.lip:]-across[g.lip]).max())/impulse

    # Behind the opening the net tracer flux is the entire return. Ahead
    # it must be zero despite nonzero forward and backward contributions.
    dye = g.tracer.passive(velocity, nu/self.schmidt)@self.tracer
    scalar = g.tracer.divergence@dye-g.injection
    through = np.zeros_like(axial[:-1])
    pairs = g.fluid[1:] & g.fluid[:-1]
    through[pairs] = dye[:pairs.sum()]
    balance = through.sum(axis=1)
    tracer = max(abs(scalar).max(), abs(dye[g.tracer.outlet].sum()+mass),
                 abs(balance[:g.lip]+mass).max(), abs(balance[g.lip:]).max())/mass

    # Multiply each momentum equation by its own staggered velocity.
    # Interior face work splits into a telescoping advected kinetic energy
    # and K times the square of the velocity jump. The prescribed traces
    # supply boundary work and the pressure term is p dot supply.
    a, b = op.mean_bc+.5*op.jump_bc, op.mean_bc-.5*op.jump_bc
    jump = op.jump@velocity+op.jump_bc
    mean = op.mean@velocity+op.mean_bc
    boundary = b*(flux-.5*m*b)-a*(flux-.5*m*a)-.5*op.outlet*m*mean**2
    loss = (jump**2)@k+nu*(velocity@(g.radial_drag@velocity))
    extra = (jump**2)@(k-nu*op.conductance)
    if not (loss > 0. and -1.e-12 <= extra <= loss):
      raise ValueError('Invalid kinetic-energy budget')
    ####
    power = abs(boundary.sum()+loss+pressure@g.supply)/loss
    errors = dict(volume_error=volume, momentum_error=momentum, tracer_error=tracer, kinetic_error=power)
    if any(not isfinite(error) or error > tolerance for error in errors.values()):
      raise ArithmeticError(f'Cold return failed the flux comparison: {errors}')
    ####
    return {**{key: float(value) for key, value in errors.items()}, 'numerical_loss_fraction': float(extra/loss)}
  ####
####


def continuation(grid: ReturnGrid):
  """Increase effective Reynolds number with re-solved intermediate states."""
  state = None
  for re in (5, 14, 24, 32, 47, 64, 86, 105, 128):
    state = grid.solve(float(re), state, freeze_start=True)
    if re in (32, 64, 128):
      yield re, state
    ####
  ####
####


def conditioned(grid: ReturnGrid, target: float, slow, fast):
  """Prescribe a penetration from the LDA survey in an independent sensitivity.

  Use a bracket in the effective transport parameter. Every iterate is a
  fresh pressure solution. This family cannot validate its own prescribed
  penetration. It can be checked against velocity, tracer and width.
  """
  low, high = 32., 64.
  left, right = grid.penetration(slow), grid.penetration(fast)
  if not left < target < right:
    raise ValueError('Measured penetration outside the transport bracket')
  ####
  for _ in range(12):
    a = (target-left)/(right-left)
    re = (1.-a)*low+a*high
    state = grid.solve(re, (1.-a)*slow+a*fast)
    value = grid.penetration(state)
    if abs(value-target) < 1.e-5:
      return re, state
    ####
    if value < target:
      low, left, slow = re, value, state
    else:
      high, right, fast = re, value, state
    ####
  ####
  raise ArithmeticError('Effective transport did not reproduce the supplied penetration')
####
