"""Subsonic gas jet returning around a tube in a coaxial opposing stream.

Diagnostic calculation in exit diameters, opposing stream speeds and ambient
density. Fixed subsonic injection only. No supersonic train coupling, vehicle
body model, or chemical reactions.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve

from exhaust_plume.util.physical_constants import R_GAS_CONSTANT
from scripts.counterflow_return import _RingGrid, _grid, _matrix


AIR = R_GAS_CONSTANT / 0.0289647
CO = R_GAS_CONSTANT / 0.0280101
GAMMA = 1.4
CP_R = GAMMA / (GAMMA - 1.0)


@dataclass(frozen=True)
class Stream:
  """Static inlet temperatures in K and speeds in m/s. The wind points toward the lip."""

  speed: float
  jet: float
  temperature: float
  jet_constant: float = AIR
  ambient: float = 295.0
  pressure: float = 101325.0
  diameter: float = 0.0013

  def __post_init__(self):
    if not all(isfinite(q) and q > 0.0 for q in vars(self).values()):
      raise ValueError('Positive thermodynamic and geometric data are required')
    ####
    if (
      self.jet <= self.speed
      or self.jet**2 >= GAMMA * self.jet_constant * self.temperature
      or self.speed**2 >= GAMMA * AIR * self.ambient
    ):
      raise ValueError('Use a faster subsonic jet and a slower subsonic opposing stream')
    ####
    if self.h_j <= self.h_a:
      raise ValueError('Use an injection with excess total enthalpy')
    ####
  ####

  @property
  def ratio(self):
    return self.jet / self.speed
  ####

  @property
  def reference(self):
    return AIR * self.ambient / self.speed**2
  ####

  @property
  def h_a(self):
    return CP_R * self.reference + 0.5
  ####

  @property
  def h_j(self):
    return CP_R * self.jet_constant * self.temperature / self.speed**2 + 0.5 * self.ratio**2
  ####

  @property
  def inlet_density(self):
    return self.ambient * AIR / (self.temperature * self.jet_constant)
  ####
####


def _nodes(start, end, cells, growth):
  return start + _grid(end - start, cells, growth)
####


class GasGrid(_RingGrid):
  """Axial momentum, radial momentum, mass, enthalpy and exhaust fraction."""

  @classmethod
  def chamber(cls, stream, cells=8):
    """Dimensions of the UCI rig. The outside of the central tube exceeds the opening."""
    return cls(
      stream, cells, tube=6.4 / 2.6, radius=51.0 / 2.6, front=180.0 / 1.3, back=60.0 / 1.3, growth=0.25, fixed_mass=False
    )
  ####

  @classmethod
  def external(cls, stream, cells=8, *, extent=1.0, tube=0.5, fixed_mass=True):
    """Separate gas domain for a prescribed discharge. Include the return outside the tube."""
    if not isfinite(extent) or extent < 1.0:
      raise ValueError('Increase the extent from unity to check an open boundary')
    ####
    limit = (4.0 + 3.0 * stream.ratio) * extent
    return cls(
      stream,
      cells,
      tube=tube,
      radius=limit,
      front=(8.0 + 14.0 * stream.ratio) * extent,
      back=limit,
      growth=0.45,
      fixed_mass=fixed_mass,
    )
  ####

  def __init__(self, stream, cells, *, tube, radius, front, back, growth, fixed_mass):
    self.stream = stream
    self.ratio = stream.ratio
    self.cells = cells
    self.fixed_mass = fixed_mass
    if (
      type(cells) is not int
      or cells < 4
      or cells % 2
      or not all(isfinite(x) and x > 0.0 for x in (tube, radius, front, back, growth))
    ):
      raise ValueError('Use positive grid dimensions and even resolution at least four')
    ####
    if not 0.5 <= tube < radius or radius - tube < 0.5:
      raise ValueError('Leave a passage around the injector')
    ####
    front_grid = _grid(front, cells, growth)
    back_grid = _grid(back, cells, growth)
    self.x = np.r_[-back_grid[:0:-1], front_grid]
    self.lip = len(back_grid) - 1
    self.nozzle = cells // 2
    shoulder = np.linspace(0.5, tube, int(np.ceil((tube - 0.5) * cells)) + 1)
    self.r = np.r_[np.arange(self.nozzle) / cells, shoulder[:-1], _nodes(tube, radius, cells, growth)]
    self._build(self.nozzle + len(shoulder) - 1)
    self.main = -self.supply - self.injection
    self.inverse = self._beta_operator()
    self._prepare()
  ####

  def _beta_operator(self):
    # Interpolate the specific volume from centers to momentum faces.
    s = (self.speeds, self.volumes)
    a = self.dx[:-1, None] / np.diff(self.axial)[:, None] / 2.0
    c = self.dr[None, :-1] / np.diff(self.radius)[None, :] / 2.0
    i = self.u[1:-1]
    j = self.v[:, 1:-1]
    return (
      _matrix(i, self.p[:-1], 1.0 - a, s)
      + _matrix(i, self.p[1:], a, s)
      + _matrix(j, self.p[:, :-1], 1.0 - c, s)
      + _matrix(j, self.p[:, 1:], c, s)
      + _matrix(self.u[0], self.p[0], 1.0, s)
    )
  ####

  def _prepare(self):
    ns, n = self.speeds, self.volumes
    shape = (n, ns)
    self.xmean = _matrix(self.p, self.u[:-1], 0.5, shape) + _matrix(self.p, self.u[1:], 0.5, shape)
    self.rmean = _matrix(self.p, self.v[:, :-1], 0.5, shape) + _matrix(self.p, self.v[:, 1:], 0.5, shape)
    self.edge = (0.5 * (self.fixed[self.u[:-1]] + self.fixed[self.u[1:]]))[self.fluid]
    self.advective_feeds = sparse.csr_matrix(
      np.column_stack((np.maximum(self.momentum.advection_bc, 0.0), np.minimum(self.momentum.advection_bc, 0.0)))
    )
    supply = np.column_stack((self.injection, self.main))
    self.sources = sparse.csr_matrix(supply)
    self.energy_source = sparse.csr_matrix(supply * [1.0, 0.0])
    self.pressure_average = sparse.csr_matrix((supply / supply.sum(axis=0)).T)
    self.surface_density = np.array([self.stream.inlet_density, 1.0])
    # A specified nozzle flux already includes the density and pressure
    # of its discharge. The chamber prescribes a speed and temperature
    # instead, so the adjacent mean pressure determines its mass supply.
    multiplier = np.array([0.0 if self.fixed_mass else 1.0, 1.0])
    self.dp = sparse.diags(multiplier * self.surface_density / self.stream.reference) @ self.pressure_average
  ####

  def viscosity(self, reynolds):
    if not isfinite(reynolds) or reynolds <= 0.0:
      raise ValueError('Use a positive effective Reynolds number')
    ####
    return self.ratio * self.stream.inlet_density / reynolds
  ####

  def _mass(self, q, density, mu):
    # Only the prescribed faces require a separate advecting density.
    return self.momentum.coefficients(self.momentum.advection @ q + self.advective_feeds @ density, mu)
  ####

  def split(self, field):
    if field.shape != (self.speeds + 3 * self.volumes + 2,) or not np.isfinite(field).all():
      raise ValueError('Invalid pressure and energy field')
    ####
    return np.split(field, [self.speeds + k * self.volumes for k in range(4)])
  ####

  def system(self, field, reynolds, *, step=True, frozen=False):
    """Evaluate all conservation equations and the exact block Jacobian.

    q is the mass velocity, p is the pressure offset, h is the fraction
    of the injected excess stagnation enthalpy, b is the specific volume.
    Two inlet densities complete the system. Freeze transport only on the
    first step from a uniform, unsolved state.
    """
    n = self.volumes
    q, p, h, b, den = self.split(field)
    s = self.stream
    op = self.momentum
    tr = self.tracer
    mu = self.viscosity(reynolds)
    feed = self.sources @ den
    beta = self.inverse @ b
    speed = beta * q
    u = self.xmean @ speed + self.edge
    v = self.rmean @ speed
    m, k, dk = self._mass(q, den, mu)
    mean = op.mean @ speed + op.mean_bc
    jump = op.jump @ speed + op.jump_bc
    flux = m * mean + k * jump
    scalar = tr.passive(q, mu)
    thermal = tr.divergence @ scalar
    P = p + s.reference
    gain = s.h_j - s.h_a
    state = b - (s.h_a + gain * h - 0.5 * (u * u + v * v)) / (CP_R * P)
    res = np.r_[
      op.divergence @ flux + mu * (self.radial_drag @ speed) - self.div.T @ p,
      self.div @ q - feed,
      thermal @ h - den[0] * self.injection,
      state,
      den - self.surface_density - self.dp @ p,
    ]
    if not step:
      return res, flux
    ####
    dmean = op.mean.multiply(m[:, None]) + op.jump.multiply(k[:, None])
    d_speed = op.divergence @ dmean + mu * self.radial_drag
    d_mass = d_speed.multiply(beta)
    d_beta = d_speed.multiply(q) @ self.inverse
    effect = op.divergence.multiply(mean + dk * jump)
    d_inlet = effect @ self.advective_feeds
    _, _, dh = tr.weights(q, mu)
    d_energy = tr.divergence.multiply(tr.mean @ h + dh * (tr.jump @ h)) @ tr.advection
    d_static = (self.xmean.multiply(u[:, None]) + self.rmean.multiply(v[:, None])).multiply((1.0 / (CP_R * P))[:, None])
    d_vel = d_static.multiply(beta)
    d_specific = sparse.eye(n) + d_static.multiply(q) @ self.inverse
    d_pressure = sparse.diags((b - state) / P)
    d_heat = sparse.diags(-gain / (CP_R * P))
    if frozen:
      d_beta = d_vel = d_inlet = d_energy = d_heat = None
      d_specific = sparse.eye(n)
    else:
      d_mass += effect @ op.advection
    ####
    mat = sparse.bmat(
      [
        [d_mass, -self.div.T, None, d_beta, d_inlet],
        [self.div, None, None, None, -self.sources],
        [d_energy, None, thermal, None, -self.energy_source],
        [d_vel, d_pressure, d_heat, d_specific, None],
        [None, -self.dp, None, None, sparse.eye(2)],
      ],
      format='csc',
    )
    return res, mat
  ####

  def fresh(self):
    q = np.zeros(self.speeds)
    q[self.u[self.u >= 0]] = -1.0
    return np.r_[q, np.zeros(2 * self.volumes), np.ones(self.volumes), self.surface_density]
  ####

  def seed(self, source):
    """Transfer an initial guess only. Re-solve all five balances on this grid."""
    from scipy.interpolate import RegularGridInterpolator

    coarse = source.grid
    if self.stream != coarse.stream:
      raise ValueError('Keep the injection and wind for mesh transfer')
    ####
    q, p, h, b, den = source.values
    velocity = np.r_[q, -den[1], den[0] * coarse.ratio, 0.0]
    field = self.fresh()

    def transfer(rows, cols, values, x, r, mask):
      interp = RegularGridInterpolator((rows, cols), values)
      a, d = np.nonzero(mask)
      return interp((np.clip(x[a], rows[0], rows[-1]), np.clip(r[d], cols[0], cols[-1])))
    ####

    for idx, values, rows, cols, x, r in (
      (self.u, velocity[coarse.u], coarse.x, coarse.radius, self.x, self.radius),
      (self.v, velocity[coarse.v], coarse.axial, coarse.r, self.axial, self.r),
    ):
      field[idx[idx >= 0]] = transfer(rows, cols, values, x, r, idx >= 0)
    ####
    for target, values, base in zip(self.split(field)[1:4], (p, h, b), (0.0, 0.0, 1.0), strict=True):
      target[:] = transfer(coarse.axial, coarse.radius, np.r_[values, base][coarse.p], self.axial, self.radius, self.fluid)
    ####
    field[-2:] = den
    return field
  ####

  def solve(self, reynolds, initial=None):
    """Damped Newton iteration. Supply a previous solution for continuation."""
    field = self.fresh() if initial is None else initial.copy()
    s = self.stream
    for i in range(80):
      r, J = self.system(field, reynolds, frozen=i == 0 and initial is None)
      norm = np.linalg.norm(r)
      if norm < 1.0e-11 * s.ratio:
        return field
      ####
      step = spsolve(J, -r)
      for k in range(17):
        y = field + step * 0.5**k
        _, p, _, b, den = self.split(y)
        if min(np.min(b), np.min(den), s.reference + np.min(p)) <= 0.0:
          continue
        ####
        if not i and initial is None or np.linalg.norm(self.system(y, reynolds, step=False)[0]) < norm:
          field = y
          break
        ####
      else:
        raise ArithmeticError(('No descent', norm, i))
      ####
    ####
    raise ArithmeticError(('Failed pressure solve', norm))
  ####

  def field(self, state, reynolds, schmidt=0.7):
    """Exhaust is a separate conserved mass fraction, with its own diffusivity."""
    if not isfinite(schmidt) or schmidt <= 0.0:
      raise ValueError('A positive Schmidt number is required')
    ####
    q, _, _, _, den = self.split(state)
    tr = self.tracer
    mass_fraction = spsolve(
      (tr.divergence @ tr.passive(q, self.viscosity(reynolds) / schmidt)).tocsc(), den[0] * self.injection
    )
    return GasField(self, state, mass_fraction, reynolds, schmidt)
  ####
####


@dataclass(frozen=True)
class GasField:
  grid: GasGrid
  state: np.ndarray
  fraction: np.ndarray
  reynolds: float
  schmidt: float

  @property
  def values(self):
    return self.grid.split(self.state)
  ####

  @property
  def face_state(self):
    g = self.grid
    q, p, _, b, _ = self.values
    return np.r_[q * (g.inverse @ b), p]
  ####

  @property
  def zero(self):
    return self.grid.penetration(self.face_state)
  ####

  def properties(self):
    """One state per annulus. Return dimensional SI properties in the nozzle frame."""
    g = self.grid
    s = g.stream
    q, p, h, b, _ = self.values
    vel = q * (g.inverse @ b)
    u = (g.xmean @ vel + g.edge) * s.speed
    v = (g.rmean @ vel) * s.speed
    speed = np.hypot(u, v)
    R = AIR + (s.jet_constant - AIR) * self.fraction
    pressure = s.pressure * (1.0 + p / s.reference)
    density = s.pressure / (AIR * s.ambient * b)
    temperature = pressure / (density * R)
    mach = speed / np.sqrt(GAMMA * pressure / density)
    return dict(
      axial_mps=u,
      radial_mps=v,
      speed_mps=speed,
      pressure_Pa=pressure,
      density_kgpm3=density,
      temperature_K=temperature,
      mach=mach,
      exhaust_fraction=self.fraction,
      total_enthalpy_Jpkg=(s.h_a + h * (s.h_j - s.h_a)) * s.speed**2,
    )
  ####

  def audit(self, tolerance=1.0e-7):
    """Check both directions together, cell by cell and through every plane.

    Integrated return fluxes are negative. The pressure and shear reaction
    at a prescribed inlet is part of the momentum inventory. A small residual
    does not imply that this surface force is negligible.
    """
    g, s = self.grid, self.grid.stream
    q, p, h, b, den = self.values
    c = self.fraction
    if (
      not isfinite(tolerance)
      or tolerance <= 0.0
      or not isfinite(self.schmidt)
      or self.schmidt <= 0.0
      or c.shape != (g.volumes,)
      or not np.isfinite(c).all()
      or min(h.min(), c.min()) < -1.0e-9
      or max(h.max(), c.max()) > 1.0 + 1.0e-9
      or min(np.min(b), np.min(den), s.reference + np.min(p)) <= 0.0
    ):
      raise ValueError('Nonphysical gas field or tolerance')
    ####
    props = self.properties()
    if any(not np.isfinite(v).all() for v in props.values()) or props['mach'].max() >= 1.0:
      raise ValueError('Subsonic gas domain exceeded')
    ####
    u, _, _ = g.unpack(self.face_state)
    if (u[0, g.body :] >= 0.0).any():
      raise ValueError('Return face admits outside flow')
    ####
    g.penetration(self.face_state)
    mu = g.viscosity(self.reynolds)
    mass = g.injection * den[0]
    jet = mass.sum()
    wind = g.main.sum() * den[1]
    impulse = jet * s.ratio
    op = g.momentum
    m, k, _ = g._mass(q, den, mu)
    velocity = self.face_state[: g.speeds]
    speed = op.mean @ velocity + op.mean_bc
    difference = op.jump @ velocity + op.jump_bc
    flux = m * speed + k * difference
    acc = op.divergence @ flux + mu * (g.radial_drag @ velocity) - g.div.T @ p
    # Reconstruct mass passing each face independently of the solver's
    # divergence matrix. Each plane includes the incoming and outgoing gas.
    values = np.r_[q, -den[1], den[0] * s.ratio, 0.0]
    through = values[g.u] * g.area
    across = values[g.v] * g.side
    net = np.diff(through, axis=0) + np.diff(across, axis=1)
    total = through.sum(axis=1)
    target = np.where(g.x < 0.0, -wind - jet, -wind)
    mass_res = max(np.max(abs(net[g.fluid])), np.max(abs(total - target)), np.max(abs(op.divergence @ m))) / jet

    planes = np.zeros_like(g.fluid, dtype=float)
    area = np.broadcast_to(g.area, planes.shape)[g.fluid]
    planes[g.fluid] = flux[: g.volumes] + p * area
    axial = planes.sum(axis=1)
    outlet = u[0] @ through[0]
    # Reaction at the lip includes pressure, diffusive stress and the
    # force due to imposing the face velocities on the end of the tube.
    reaction = axial[g.lip] - axial[g.lip - 1] - impulse
    momentum_res = (
      max(abs(acc).max(), abs(axial[: g.lip] - outlet).max(), abs(axial[g.lip :] - (outlet + impulse + reaction)).max())
      / impulse
    )

    tr = g.tracer
    inside = g.fluid[1:] & g.fluid[:-1]

    def transported(f, mu_field):
      scalar = tr.passive(q, mu_field) @ f
      local = tr.divergence @ scalar - mass
      # At x=0 only the annulus appears in the internal faces. Include
      # the prescribed opening once before comparing the net through-flow.
      integrated = np.zeros_like(inside, dtype=float)
      integrated[inside] = scalar[: inside.sum()]
      summed = integrated.sum(axis=1)
      summed[g.lip - 1] += jet
      return local, np.r_[scalar[tr.outlet].sum(), summed, 0.0]
    ####

    def balance(local, section):
      return max(abs(local).max(), abs(section - np.where(g.x < 0.0, -jet, 0.0)).max()) / jet
    ####

    tracer, exhaust = transported(c, mu / self.schmidt)
    heat, excess = transported(h, mu)
    scalar_res = balance(tracer, exhaust)
    excess_res = balance(heat, excess)
    work = s.h_a * total + (s.h_j - s.h_a) * excess
    target_energy = -s.h_a * wind - np.where(g.x < 0.0, s.h_j * jet, 0.0)
    energy = max(abs(s.h_a * net[g.fluid] + (s.h_j - s.h_a) * heat).max(), abs(work - target_energy).max()) / (s.h_j * jet)

    enthalpy = CP_R * (s.reference + p) * b + 0.5 * (props['speed_mps'] / s.speed) ** 2
    eos = max(abs(1.0 - enthalpy / (s.h_a + (s.h_j - s.h_a) * h)).max(), abs(den - g.surface_density - g.dp @ p).max())
    errors = dict(
      mass_error=mass_res,
      momentum_error=momentum_res,
      energy_error=energy,
      excess_error=excess_res,
      tracer_error=scalar_res,
      state_error=eos,
    )
    if any(not isfinite(r) or r > tolerance for r in errors.values()):
      raise ArithmeticError(f'Gas return failed the flux comparison: {errors}')
    ####
    unit = s.pressure / (AIR * s.ambient) * s.speed * s.diameter**2
    # The two sides must cancel ahead of the opening for tagged gas.
    # At the exit through-flow the forward mass includes the jet itself.
    return {
      key: float(v)
      for key, v in dict(
        **errors,
        mass_kgps=jet * unit,
        enthalpy_W=jet * unit * s.h_j * s.speed**2,
        advective_impulse_N=impulse * unit * s.speed,
        reaction_N=reaction * unit * s.speed,
        lip_pressure_change_Pa=(g.pressure_average @ p)[0] * s.pressure / s.reference,
        peak_forward_gain_kgps=(np.maximum(through[g.lip :], 0.0).sum(axis=1).max() - jet) * unit,
        return_kgps=-total[0] * unit,
        exhaust_return_kgps=-exhaust[0] * unit,
      ).items()
    }
  ####

  def at(self, x_m, r_m):
    """Lower faces are included. The last interval also owns its upper face."""
    if not isfinite(x_m) or not isfinite(r_m) or r_m < 0.0:
      raise ValueError('Use finite coordinates and a nonnegative radius')
    ####
    g = self.grid
    d = g.stream.diameter
    if not g.x[0] * d <= x_m <= g.x[-1] * d or r_m > g.r[-1] * d:
      return None
    ####
    i = min(int(np.searchsorted(g.x * d, x_m, side='right')) - 1, len(g.dx) - 1)
    j = min(int(np.searchsorted(g.r * d, r_m, side='right')) - 1, len(g.dr) - 1)
    n = g.p[i, j]
    if n < 0:
      return None
    ####
    return dict(i=i, j=j, production_claim_allowed=False, **{k: float(v[n]) for k, v in self.properties().items()})
  ####

  def region(self, signal, threshold):
    """Inventory entire rings above a concentration or static temperature level."""
    g = self.grid
    s = g.stream
    d = s.diameter
    props = self.properties()
    if signal not in ('exhaust_fraction', 'temperature_K') or not isfinite(threshold) or threshold <= 0.0:
      raise ValueError('Use a positive and finite gas threshold')
    ####
    q = props[signal] >= threshold
    if not q.any():
      return None
    ####
    choice = np.zeros_like(g.fluid)
    choice[g.fluid] = q
    i, j = np.nonzero(choice)
    volume = g.dx[i] * g.area[j] * d**3
    amount = volume.sum()
    mass = volume * props['density_kgpm3'][q]
    ring_area = choice @ g.area
    reverse = props['axial_mps'][q] < 0.0
    result = dict(
      signal=signal,
      threshold=threshold,
      cells=int(q.sum()),
      x_min_m=g.x[i.min()] * d,
      x_max_m=g.x[i.max() + 1] * d,
      outer_radius_m=g.r[j.max() + 1] * d,
      equivalent_diameter_m=2 * d * np.sqrt(ring_area.max() / np.pi),
      volume_m3=amount,
      return_volume_m3=volume[reverse].sum(),
      mass_kg=mass.sum(),
      exhaust_mass_kg=mass @ self.fraction[q],
      return_exhaust_kg=mass[reverse] @ self.fraction[q][reverse],
      open_back=bool(choice[0].any()),
      open_front=bool(choice[-1].any()),
      open_wall=bool(choice[:, -1].any()),
      production_claim_allowed=False,
    )
    for key, values in props.items():
      selected = values[q]
      result['mean_' + key] = float(volume @ selected / amount)
      result['min_' + key] = float(selected.min())
      result['max_' + key] = float(selected.max())
    ####
    return {k: float(v) if isinstance(v, np.floating) else v for k, v in result.items()}
  ####
####
