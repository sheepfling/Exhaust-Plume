"""Near-field selection for the full-plume study, with explicit limits on cell claims."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from math import ceil, exp, isfinite, log, pi, sqrt

import numpy as np
from scipy.optimize import brentq

from exhaust_plume.models.nozzle import NozzleExitState
from exhaust_plume.models.plume.full_expansion import AngularEdge, angular_expansion
from exhaust_plume.models.plume.full_source import AngularExtent, Discharge, FullPlumeCase, SonicExit, SonicStart, design_exit
from exhaust_plume.models.shock_train.annular import (
  AnnularCell, AnnularFluxes, AnnularSections, AnnularSettings, AnnularStop, AnnularTrain, _AnnularMarch, annular_march, exit_rings,
  _InitialSection, _Section, _audited_sections, _integrate, _launch, _matched_exit, _sonic_launch, _total_pressure, solve_annular_train, sonic_march,
)
from exhaust_plume.models.shock_train.mixed import MixedCheck, MixedStart, SonicFaceStart, solve_mixed_train


_SONIC_STATIONS = 9


@dataclass(frozen=True)
class SonicCheck:
  """Location of the handoff and total-pressure diagnostics of the retained march."""

  interface_m: float | None
  interface_min_axial_mach: float | None
  maximum_local_stagnation_excess: float
  maximum_cycle_stagnation_change: float | None
####


@dataclass(frozen=True)
class ReferenceGrid:
  """Evidence for a single unmixed reference march at the actual nozzle pressure."""

  rings: int
  stop: str
  cells: int
  reference_decay_m: float | None
  last_station_m: float
  maximum_flux_error: float
  minimum_temperature_K: float
  minimum_axial_mach: float
  rejected_steps: int
  sonic: SonicCheck | None = None
  step_divisor: int = 1
  budget_multiplier: int = 1
  mixed: MixedCheck | None = None

  def report(self) -> dict:
    """Keep standard grid evidence stable and include nondefault trial settings."""
    evidence = asdict(self)
    if self.mixed is None:
      del evidence['mixed']
    ####
    if self.sonic is None:
      del evidence['sonic']
    ####
    if self.step_divisor == self.budget_multiplier == 1:
      del evidence['step_divisor'], evidence['budget_multiplier']
    ####
    return evidence
  ####
####


def _check_loss(inlet: float, outlet: float):
  if not (isfinite(inlet) and inlet > 0. and isfinite(outlet) and outlet > 0.):
    raise ValueError('Invalid mass-weighted total pressure across a reference cycle')
  ####
  if outlet > inlet*(1+1.e-7):
    raise ValueError('Mass-weighted total pressure gain across a reference cycle')
  ####
####


def _check_axial(s: AnnularSections, gamma: float, cells: tuple[AnnularCell, ...]):
  for cell in cells:
    _check_loss(cell.inlet_total_pressure_Pa, cell.outlet_total_pressure_Pa)
  ####
  return s.axial_velocity_mps/np.sqrt(gamma*s.static_pressure_Pa/s.density_kgpm3)
####


def _sonic_check(s, ma, cells, source, previous: SonicCheck | None = None) -> SonicCheck:
  station = _SONIC_STATIONS-1
  joined = len(s.x_m) > station
  g, p0 = source.gas.gamma, source.total_pressure_Pa
  # Keep the launch interface from the first interval. A small local
  # total-pressure gain can coexist with a mass-weighted loss.
  peak = previous.maximum_local_stagnation_excess if previous else 0.
  for i in range(0, len(s.x_m), 256):
    rows = slice(i, i+256)
    total = s.static_pressure_Pa[rows]*(1+.5*(g-1)*s.mach[rows]**2)**(g/(g-1))
    peak = max(peak, float(total.max()/p0-1.))
  ####
  changes = [c.outlet_total_pressure_Pa/c.inlet_total_pressure_Pa-1. for c in cells]
  if previous and previous.maximum_cycle_stagnation_change is not None:
    changes.append(previous.maximum_cycle_stagnation_change)
  ####
  change = max(changes, default=None)
  if previous:
    return replace(previous, maximum_local_stagnation_excess=peak, maximum_cycle_stagnation_change=change)
  ####
  return SonicCheck(float(s.x_m[station]) if joined else None, float(ma[station].min()) if joined else None,
                    peak, change)
####


def _grid(result: AnnularTrain) -> ReferenceGrid:
  s = result.sections
  ma = _check_axial(s, result.exit_state.gas.gamma, result.cells)
  sonic = None
  if isinstance(result.settings, SonicStart):
    sonic = _sonic_check(s, ma, result.cells, result.exit_state)
  ####
  return ReferenceGrid(result.settings.rings, result.stop.value, len(result.cells), result.shock_train_end_x_m,
                       float(s.x_m[-1]), max(result.fluxes.max_relative_errors),
                       float(np.min(s.static_temperature_K)), float(np.min(ma)), result.rejected_steps, sonic)
####


@dataclass(frozen=True)
class _GridLaunch:
  exit_state: NozzleExitState
  pressure_Pa: float
  settings: AnnularSettings
  lip_slope: float
####


class _DiskAudit:
  """Reconstruct every disk in SI units while keeping only a short block.

  A block may end anywhere inside a cell. On the boundary itself carry
  its pressure extrema and mass-weighted total pressure into the next
  cycle, exactly as in the overlapping intervals of the retained field.
  """

  def __init__(self, e: NozzleExitState | SonicExit, pa: float, settings: AnnularSettings,
               lip_slope: float, rows: int, entrance: AnnularSections | None = None):
    self.exit_state, self.pa, self.settings = e, pa, settings
    self.lip_slope, self.entrance = lip_slope, entrance
    self.sonic: SonicCheck | None = None
    self.x = np.empty(rows)
    self.fields = np.empty((rows, 4, settings.rings))
    self.used = self.count = self.weak = 0
    self.peak = self.error = 0.
    self.last = -1.
    self.mach = self.temperature = float('inf')
    self.inlet: float | None = None
  ####

  def record(self, position: float, s: _Section, complete: bool):
    self.x[self.used] = position
    self.fields[self.used] = s.radius, s.u, s.v, s.pressure
    self.used += 1
    if complete or self.used == len(self.x):
      self.flush(complete)
    ####
  ####

  def flush(self, complete: bool):
    if not self.used:
      return
    ####
    e, pa, settings = self.exit_state, self.pa, self.settings
    r, u, v, p = self.fields[:self.used].transpose(1, 0, 2)
    s, fluxes, _ = _audited_sections(e, pa, settings, self.x[:self.used], r, u, v, p, [0], self.lip_slope,
                                     entrance=self.entrance)
    self.entrance = None
    self.used = 0
    self._accept(s, fluxes, complete)
  ####

  def _accept(self, s: AnnularSections, fluxes: AnnularFluxes, complete: bool):
    """Check a reconstructed block without duplicating its starting station."""
    e, pa, settings = self.exit_state, self.pa, self.settings
    if s.x_m[0] <= self.last:
      raise ValueError('Non-forward station between verification blocks')
    ####
    self.last = float(s.x_m[-1])
    self.error = max(self.error, *fluxes.max_relative_errors)
    self.temperature = min(self.temperature, float(s.static_temperature_K.min()))
    axial = _check_axial(s, e.gas.gamma, ())
    self.mach = min(self.mach, float(axial.min()))
    if isinstance(settings, SonicStart):
      self.sonic = _sonic_check(s, axial, (), e, self.sonic)
    ####
    pressure = s.static_pressure_Pa
    self.peak = max(self.peak, abs(float(pressure.min())/pa-1), abs(float(pressure.max())/pa-1))
    if self.inlet is None:
      self.inlet = float(_total_pressure(s, e.gas.gamma, slice(1))[0])
    ####
    if complete:
      outlet = float(_total_pressure(s, e.gas.gamma, slice(-1, None))[0])
      _check_loss(self.inlet, outlet)
      if self.sonic:
        change = outlet/self.inlet-1.
        prior = self.sonic.maximum_cycle_stagnation_change
        self.sonic = replace(self.sonic, maximum_cycle_stagnation_change=change if prior is None else max(prior, change))
      ####
      self.inlet = outlet
      self.count += 1
      self.weak = self.weak+1 if self.peak <= settings.pressure_tolerance else 0
      self.peak = max(abs(float(pressure[-1].min())/pa-1), abs(float(pressure[-1].max())/pa-1))
    ####
  ####
####


def _verify_blocks(launch: _GridLaunch, rows: int = 128) -> ReferenceGrid:
  """Audit high-resolution trials without retaining their complete raw histories."""
  e, pa, settings = launch.exit_state, launch.pressure_Pa, launch.settings
  if _matched_exit(e, pa, settings, 1.e-10, launch.lip_slope):
    return _verify_intervals(annular_march(e, pa, settings, pressure_match_rtol=1.e-10, exit_lip_slope=launch.lip_slope))
  ####
  limit = settings.max_axial_distance_m
  xmax = np.inf if limit is None else limit/e.radius_m
  audit = _DiskAudit(e, pa, settings, launch.lip_slope, rows)
  with np.errstate(divide='raise', invalid='raise', over='raise'):
    initial = _launch(settings, e.gas.gamma, e.mach, e.static_pressure_Pa/pa, xmax, launch.lip_slope)
    return _audit_launch(audit, initial)
  ####
####


def _audit_launch(audit: _DiskAudit, initial: _InitialSection) -> ReferenceGrid:
  settings = audit.settings
  with np.errstate(divide='raise', invalid='raise', over='raise'):
    boundaries, stop, rejected = _integrate(*initial, audit.record)
    audit.flush(False)
  ####
  if audit.count != len(boundaries)-1 or (stop == AnnularStop.DECAY and audit.weak < settings.persistence_cells):
    raise ValueError('Reconstructed pressures disagree with the decay criterion')
  ####
  decay = audit.last if stop == AnnularStop.DECAY else None
  return ReferenceGrid(settings.rings, stop.value, audit.count, decay, audit.last, audit.error,
                       audit.temperature, audit.mach, rejected, audit.sonic)
####


@lru_cache(maxsize=32)
def _verify_grid(launch: _GridLaunch) -> ReferenceGrid:
  """Retain only the audited summary across winds with exactly the same physical launch.

  Wind and dilution affect the later mapping of the distance. The complete
  grid march and reconstructed flux audit depend only on these frozen inputs.
  """
  e, settings = launch.exit_state, launch.settings
  if settings.rings > 256:
    return _verify_blocks(launch)
  ####
  run = annular_march(e, launch.pressure_Pa, settings, pressure_match_rtol=1.e-10, exit_lip_slope=launch.lip_slope)
  return _verify_intervals(run)
####


def _verify_intervals(run: _AnnularMarch) -> ReferenceGrid:
  e, settings = run.exit_state, run.settings
  sonic = None
  # Verification needs just the extrema and closure. Do not keep the
  # whole fine grid of dimensional properties alive alongside the primary.
  error, temperature, mach = 0., float('inf'), float('inf')
  count = weak = 0
  last = 0.
  for s, fluxes, cells in run.audited_intervals():
    last = float(s.x_m[-1])
    error = max(error, *fluxes.max_relative_errors)
    temperature = min(temperature, float(np.min(s.static_temperature_K)))
    axial = _check_axial(s, e.gas.gamma, cells)
    mach = min(mach, float(axial.min()))
    if isinstance(settings, SonicStart):
      sonic = _sonic_check(s, axial, cells, e, sonic)
    ####
    for cell in cells:
      count += 1
      weak = weak+1 if cell.peak_departure_ratio <= settings.pressure_tolerance else 0
    ####
  ####
  if count != len(run.boundaries)-1 or (run.stop == AnnularStop.DECAY and weak < settings.persistence_cells):
    raise ValueError('Reconstructed pressures disagree with the decay criterion')
  ####
  decay = 0. if run.stop == AnnularStop.MATCHED else last if run.stop == AnnularStop.DECAY else None
  return ReferenceGrid(settings.rings, run.stop.value, count, decay, last, error, temperature, mach, run.rejected, sonic)
####


@dataclass(frozen=True, eq=False)
class CoreFlow:
  """The reference pure-gas flow, before mixing and transport by crossflow.

  A resolved pressure train, a separate bulk approximation and a finite
  expansion window carry different provenance. No approximation fills a
  failed wave solution in place.
  """

  source: Discharge
  route: str
  stop: str
  sections: AnnularSections | None
  cells: tuple[AnnularCell, ...] = ()
  fade_start_m: float | None = None
  window_stop: str | None = None
  grids: tuple[ReferenceGrid, ...] = ()
  angular_edge: AngularEdge | None = None

  @property
  def x_m(self) -> np.ndarray:
    return self.sections.x_m if self.sections is not None else np.zeros(1)
  ####

  @property
  def has_tail(self) -> bool:
    return self.route in ('matched', 'subsonic', 'train', 'bulk')
  ####
####


def _ring_data(source: Discharge, rings: int):
  area, u, v = exit_rings(rings, source.lip_slope)
  mass = area*u
  return source.mass_flow_kgps*mass/mass.sum(), u*source.speed_mps, v*source.speed_mps
####


def _sections(
  source: Discharge, mass: np.ndarray, x: np.ndarray, p: np.ndarray, u: np.ndarray, v: np.ndarray,
  *, isentropic_temperature: np.ndarray | None = None,
) -> AnnularSections:
  e, gas = source.design, source.design.gas
  if isentropic_temperature is None:
    temperature = e.total_temperature_K - .5*(u*u+v*v)/gas.specific_heat_pressure_JpkgK
  else:
    # The two terms in the energy equation nearly cancel in very cold
    # expansions. Preserve the temperature used to compute speed and Kn.
    temperature = np.broadcast_to(isentropic_temperature[:, None], u.shape)
  ####
  rho = p/(gas.specific_gas_constant_JpkgK*temperature)
  if np.any(temperature <= 0) or np.any(rho <= 0) or np.any(u <= 0) or np.any(np.diff(x) <= 0):
    raise ValueError('Invalid expansion state or non-forward arc')
  ####
  radius = np.sqrt(np.cumsum(mass/(rho*u*pi), axis=1))
  mach = np.hypot(u, v)/np.sqrt(gas.gamma*p/rho)
  return AnnularSections(x, radius, p, temperature, rho, u, v, mach)
####


def _expansion(
  case: FullPlumeCase, source: Discharge, density_ratio: float, *, stations: int = 97,
) -> AnnularSections:
  """Isentropic diverging rings conserving section thrust at a prescribed density.

  This is a sizing approximation. Its radial speed profile follows the
  initial normalized radius. The wall slope follows the outer streamline.
  """
  e, gas = source.design, case.gas
  n = case.march.rings
  mass, _, _ = _ring_data(source, n)
  fraction = mass/source.mass_flow_kgps
  edges = np.linspace(0., 1., n+1)**2
  r2 = .5*(edges[1:]+edges[:-1])
  log_rho = np.linspace(0., sqrt(-log(density_ratio)), stations)**2
  t = e.static_temperature_K*np.exp(-(gas.gamma-1)*log_rho)
  p = e.static_pressure_Pa*np.exp(-gas.gamma*log_rho)
  rho = e.density_kgpm3*np.exp(-log_rho)
  speed = np.sqrt(2*gas.specific_heat_pressure_JpkgK*(e.total_temperature_K-t))
  offset = (p-case.ambient_pressure_Pa)/rho

  def axial(slope):
    return speed[:, None]/np.sqrt(1+slope[:, None]**2*r2)
  ####

  def residual(slope):
    u = axial(slope)
    return ((u+offset[:, None]/u)*fraction).sum(axis=1)-source.impulse_mps
  ####

  lo = np.zeros_like(t)
  hi = np.full_like(t, max(.1, 1.05*source.lip_slope))
  for _ in range(8):
    larger = residual(hi) > 0
    if not np.any(larger):
      break
    ####
    hi[larger] *= 1.6
  ####
  if np.any(residual(hi) > 0) or np.min(residual(lo)) < -1.e-9*source.impulse_mps:
    raise ValueError('No forward impulse-conserving expansion profile')
  ####
  for _ in range(48):
    mid = (hi+lo)/2
    increase = residual(mid) > 0
    lo = np.where(increase, mid, lo)
    hi = np.where(increase, hi, mid)
  ####
  k = .5*(hi+lo)
  k[0] = source.lip_slope
  u = axial(k)
  v = u*(k[:, None]*np.sqrt(r2))
  wall = np.sqrt((mass/(pi*u*rho[:, None])).sum(axis=1))
  # Integrate dR/dx = k with piecewise-linear slope, including an axial exit.
  if np.any(np.diff(wall) <= 0) or np.any(k[1:]+k[:-1] <= 0):
    raise ValueError('Cannot resolve distinct annuli over this density interval')
  ####
  x = np.r_[0., np.cumsum(2*np.diff(wall)/(k[1:]+k[:-1]))]
  return _sections(source, mass, x, np.broadcast_to(p[:, None], u.shape), u, v, isentropic_temperature=t)
####


def _sonic_entrance(case: FullPlumeCase, source: Discharge) -> tuple[SonicExit, AnnularSections]:
  """Use the same expanding-ring closure as in an unmixed launch."""
  options = case.march
  if not isinstance(options, SonicStart) or not isinstance(source.design, SonicExit) or source.branch != 'sonic':
    raise ValueError('Inconsistent sonic launch')
  ####
  entrance = _expansion(case, source, exp(-options.sonic_log_density_drop), stations=_SONIC_STATIONS)
  return source.design, entrance
####


def _sonic_run(case: FullPlumeCase, source: Discharge) -> _AnnularMarch | AnnularTrain:
  nozzle, entrance = _sonic_entrance(case, source)
  return sonic_march(nozzle, case.ambient_pressure_Pa, case.march, entrance)
####


def _launch_sonic(case: FullPlumeCase, source: Discharge) -> AnnularTrain:
  run = _sonic_run(case, source)
  return run if isinstance(run, AnnularTrain) else run.dimensional()
####


def _verify_sonic_blocks(case: FullPlumeCase, source: Discharge, rows: int = 128) -> ReferenceGrid:
  nozzle, entrance = _sonic_entrance(case, source)
  settings, pa = case.march, case.ambient_pressure_Pa
  initial = _sonic_launch(nozzle, pa, settings, entrance)
  if isinstance(initial, AnnularTrain):
    return _grid(initial)
  ####
  return _audit_launch(_DiskAudit(nozzle, pa, settings, 0., rows, entrance), initial)
####


def _verify_sonic_grid(case: FullPlumeCase, source: Discharge) -> ReferenceGrid:
  if case.march.rings > 256:
    return _verify_sonic_blocks(case, source)
  ####
  run = _sonic_run(case, source)
  # A stop within the short launch prefix has no supersonic intervals.
  return _grid(run) if isinstance(run, AnnularTrain) else _verify_intervals(run)
####


def _bulk(case: FullPlumeCase, source: Discharge) -> tuple[AnnularSections, float]:
  """Independent bulk sizing when individual shocks cannot be represented.

  Relax the specific axial thrust and radial speed of each ring into one
  pressure-matched section. This closes the integral balances, with no
  claim about the location of a Mach disk, separation or shock count.
  """
  e, pa = source.design, case.ambient_pressure_Pa
  mass, u, v = _ring_data(source, case.march.rings)
  expansion = None
  p0 = source.pressure_Pa
  if p0 > pa:
    expansion = _expansion(case, source, (pa/p0)**(1/case.gas.gamma))
    u, v = expansion.axial_velocity_mps[-1], expansion.radial_velocity_mps[-1]
    p0 = pa
    length = 2*float(expansion.outer_radius_m[-1, -1])
    start = float(expansion.x_m[-1])
  else:
    length = e.radius_m*sqrt(e.mach**2-1)
    start = 0.
  ####
  z = np.linspace(0., 1., 49)
  x = start+length*z
  # Both end slopes vanish for the pressure and specific impulse blend.
  f = (z*z*(3-2*z))[:, None]
  initial = u + (p0-pa)/(e.density_kgpm3*u)
  j = (1-f)*initial + f*source.impulse_mps
  p = (1-f)*p0 + f*pa
  v = (1-f)*v
  beta = (1-pa/p)*(case.gas.gamma-1)/case.gas.gamma
  h = source.energy_W/source.mass_flow_kgps-.5*v*v
  u = (j+np.sqrt(j*j-4*(1-.5*beta)*beta*h))/(2-beta)
  end = _sections(source, mass, x, np.broadcast_to(p, u.shape), u, v)
  if expansion is None:
    return end, 0.
  ####
  return AnnularSections(**{key: np.concatenate((value, getattr(end, key)[1:])) for key, value in vars(expansion).items()}), start
####


def _window(case: FullPlumeCase, source: Discharge, reason: str) -> CoreFlow:
  if source.pressure_Pa <= case.ambient_pressure_Pa or source.branch not in ('supersonic', 'sonic'):
    raise ValueError('A rarefied discharge without free expansion requires a kinetic model')
  ####
  if isinstance(case.extent, AngularExtent):
    sections, stop, edge = angular_expansion(case, source, case.extent.stations)
    return CoreFlow(source, 'free', reason, sections, window_stop=stop, angular_edge=edge)
  ####
  target = (case.ambient_pressure_Pa/source.pressure_Pa)**(1/case.gas.gamma)
  limit = case.extent.free_density_ratio
  stop = 'ambient-pressure' if target >= limit else 'density-window'
  at_exit = case.knudsen(source.pressure_Pa, source.temperature_K, source.diameter_m)
  if at_exit >= case.knudsen_limit:
    raise ValueError('Exit itself requires a kinetic flow model')
  ####
  drop = -log(max(target, limit))

  def margin(y: float) -> float:
    if y == 0.:
      return at_exit-case.knudsen_limit
    ####
    end = _expansion(case, source, exp(-y), stations=2)
    return float(case.knudsen(end.static_pressure_Pa[-1, 0], end.static_temperature_K[-1, 0],
                              2*end.outer_radius_m[-1, -1])-case.knudsen_limit)
  ####

  # Very small requested densities can underflow before the continuum
  # check. Approach the target in log-density space until it is bracketed.
  density = max(target, limit)
  for y in range(16, ceil(drop), 16):
    if margin(float(y)) >= 0:
      drop = float(y)
      density = exp(-drop)
      break
    ####
  ####
  s = _expansion(case, source, density)
  local = case.knudsen(s.static_pressure_Pa[:, 0], s.static_temperature_K[:, 0], 2*s.outer_radius_m[:, -1])
  crossed = np.flatnonzero(local >= case.knudsen_limit)
  if len(crossed):
    # Retain a complete grid ending on the first local limit. Just
    # deleting the first failed station makes the inferred size depend
    # on how far beyond the limit the caller tried to look.
    j = int(crossed[0])
    hi = drop*(j/(len(local)-1))**2
    if j == 0 or margin(hi) < 0:
      raise ValueError('Cannot bracket the local continuum limit at this precision')
    ####
    guard = brentq(margin, 0., hi, xtol=1.e-13)
    s = _expansion(case, source, exp(-guard*(1-1.e-10)))
    if np.max(case.knudsen(s.static_pressure_Pa[:, 0], s.static_temperature_K[:, 0],
                           2*s.outer_radius_m[:, -1])) > case.knudsen_limit:
      raise ValueError('Unable to retain an expansion within the local continuum limit')
    ####
    stop = 'jet-knudsen-limit'
  ####
  return CoreFlow(source, 'free', reason, s, window_stop=stop)
####


def solve_core(case: FullPlumeCase, source: Discharge, *, reference: AnnularTrain | None = None) -> CoreFlow:
  """Select the near field before solving both still and washed trajectories."""
  pa = case.ambient_pressure_Pa
  kn = case.ambient_knudsen
  if isinstance(case.march, MixedStart):
    expected = 'sonic' if isinstance(case.march, SonicFaceStart) else 'supersonic'
    if source.branch != expected or kn is None or kn > case.knudsen_limit:
      raise ValueError(f'A mixed start needs a {expected} discharge into continuum air')
    ####
    if reference is not None:
      raise ValueError('A mixed start must retain its own entrance and buffer audit')
    ####
    if abs(source.pressure_Pa/pa-1.) <= 1.e-10 and not source.lip_slope:
      raise ValueError('A pressure-matched parallel exit needs no mixed start')
    ####
    if case.max_train_pressure_ratio is not None and source.pressure_Pa/pa > case.max_train_pressure_ratio:
      raise ValueError('Mixed start outside the configured pressure range')
    ####
  ####
  if kn is None or kn > case.knudsen_limit:
    return _window(case, source, 'vacuum' if kn is None else 'ambient-knudsen-limit')
  ####
  if source.branch not in ('supersonic', 'sonic'):
    return CoreFlow(source, 'subsonic', source.branch, None)
  ####
  ratio = source.pressure_Pa/pa
  if abs(ratio-1.) <= 1.e-10 and not source.lip_slope:
    return CoreFlow(source, 'matched', AnnularStop.MATCHED.value, None)
  ####
  sonic = isinstance(case.march, SonicStart)
  if isinstance(source.design, SonicExit) and not (sonic or isinstance(case.march, SonicFaceStart)):
    # Marching the supersonic equations directly from Mach 1 is singular.
    # Keep the external pressure adjustment separate from all wave claims.
    if reference is not None:
      raise ValueError('A sonic outlet cannot use a supersonic reference')
    ####
    if not case.unresolved_envelope:
      return _window(case, source, 'sonic-exit')
    ####
    sections, fade = _bulk(case, source)
    return CoreFlow(source, 'bulk', 'sonic-exit', sections, fade_start_m=fade)
  ####
  grids = ()
  if case.max_train_pressure_ratio is not None and ratio > case.max_train_pressure_ratio:
    reason = 'outside-train-pressure-range'
    if not case.unresolved_envelope:
      return _window(case, source, reason)
    ####
  else:
    mixed = None
    if isinstance(case.march, MixedStart):
      result, mixed = solve_mixed_train(source.design, pa, case.march, exit_lip_slope=source.lip_slope)
    elif sonic:
      if reference is not None:
        raise ValueError('A sonic launch must retain its own initial expansion')
      ####
      result = _launch_sonic(case, source)
    elif reference is not None:
      if (reference.exit_state != source.design or reference.settings != case.march or reference.ambient_pressure_Pa != pa
          or reference.exit_lip_slope != source.lip_slope):
        raise ValueError('Mismatched reference train and nozzle')
      ####
      result = reference
    elif isinstance(source.design, SonicExit):
      raise ValueError('A sonic outlet requires an explicit expansion')
    else:
      result = solve_annular_train(source.design, pa, case.march, pressure_match_rtol=1.e-10, exit_lip_slope=source.lip_slope)
    ####
    checks = [replace(_grid(result), mixed=mixed)]
    for grid in case.verification_rings:
      if isinstance(grid, int):
        settings = case.march.model_copy(update={'rings': grid})
        divisor = multiplier = 1
      else:
        settings = grid.settings(case.march)
        divisor, multiplier = grid.step_divisor, grid.budget_multiplier
      ####
      if sonic:
        # A converging choked nozzle has a uniform axial discharge on
        # every grid. Wind affects only the later mapping of distance.
        fixed = case.model_copy(update={'march': settings})
        checks.append(replace(_verify_sonic_grid(fixed, source), step_divisor=divisor, budget_multiplier=multiplier))
        continue
      ####
      e = design_exit(case.model_copy(update={'march': settings}))
      if isinstance(settings, MixedStart):
        trial, audit = solve_mixed_train(e, pa, settings, exit_lip_slope=source.lip_slope)
        check = replace(_grid(trial), mixed=audit)
      elif isinstance(e, SonicExit):
        raise ValueError('Reference nozzle changed to a sonic opening')
      else:
        check = _verify_grid(_GridLaunch(e, pa, settings, source.lip_slope))
      ####
      checks.append(replace(check, step_divisor=divisor, budget_multiplier=multiplier))
    ####
    grids = tuple(sorted(checks, key=lambda item: (item.rings, item.step_divisor)))
    stops = {item.stop for item in grids}
    reason = result.stop.value
    if stops == {AnnularStop.DECAY.value}:
      fade = result.cells[-case.march.persistence_cells].start_x_m
      return CoreFlow(source, 'train', reason, result.sections, result.cells, fade, grids=grids)
    ####
    if AnnularStop.DECAY.value in stops:
      reason = 'grid-disagreement'
    ####
    # A budget or distance limit is always a truncated calculation. A
    # sonic or failed march can only feed a separately labeled estimate.
    if mixed or not case.unresolved_envelope or stops - {AnnularStop.SONIC.value, AnnularStop.INVALID.value, AnnularStop.DECAY.value}:
      return CoreFlow(source, 'partial', reason, result.sections, result.cells, grids=grids)
    ####
  ####
  sections, fade = _bulk(case, source)
  return CoreFlow(source, 'bulk', reason, sections, fade_start_m=fade, grids=grids)
####
