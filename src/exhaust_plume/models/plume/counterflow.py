"""Conditional forward sections of a circular jet exhausting into an opposing stream.

The integrated impulse gives a finite *scale* for penetration. It cannot
give a finite tube at zero mean speed. Stop the geometry earlier and keep
the source pressure indices, even if the limit falls within a cycle.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import expm1, isfinite, log1p, pi, sqrt
from typing import Literal

import numpy as np
from pydantic import Field
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from exhaust_plume.models.plume.full_core import CoreFlow, solve_core
from exhaust_plume.models.plume.full_plume import (
  PlumeFlow, PlumeSections, SweepOverlapError, _core_scale, _equations, _layers, _sweep_check, _tail_events,
  audit_plume, terminal_dilution,
)
from exhaust_plume.models.plume.full_profile import LayerRings, radial_layer
from exhaust_plume.models.plume.full_source import BendLimitedMixing, Discharge, FullPlumeCase, discharge


def _suffix(x: float, y: float, z: float) -> str:
  return f'-opposed-{-x}'+(f'-across-{y}-{z}' if y or z else '')
####


class CounterflowCase(FullPlumeCase):
  """Explicit opt-in to a forward-only calculation. Positive x points out of the nozzle."""

  counterflow: Literal['forward-only', 'oblique-forward']
  minimum_speed_ratio: float = Field(default=1., ge=1.)

  def _check_axial_wind(self) -> None:
    if self.wind_mps[0] >= 0.:
      raise ValueError('Counterflow requires air directed back toward the nozzle')
    ####
    if self.counterflow == 'forward-only' and self.crosswind_speed:
      raise ValueError('Axial counterflow requires air directed straight back toward the nozzle')
    ####
    if self.counterflow == 'oblique-forward' and (not self.crosswind_speed or not self.mixing.crossflow_coefficient):
      raise ValueError('Oblique counterflow requires transverse air and positive transverse entrainment')
    ####
    if isinstance(self.mixing, BendLimitedMixing):
      raise ValueError('The forward solution does not include an imposed bend radius')
    ####
    kn = self.ambient_knudsen
    if kn is None or kn > self.knudsen_limit:
      raise ValueError('Counterflow requires a continuum atmosphere')
    ####
  ####

  @classmethod
  def from_still(cls, case: FullPlumeCase, speed_mps: float, *, minimum_speed_ratio: float = 1.,
                 crosswind_mps: tuple[float, float] = (0., 0.)) -> CounterflowCase:
    if case.wind_speed or not isfinite(speed_mps) or speed_mps <= 0.:
      raise ValueError('Start in still air and supply a positive opposing speed')
    ####
    raw = case.model_dump()
    wind = (-float(speed_mps), *map(float, crosswind_mps))
    raw.update(case_id=case.case_id+_suffix(*wind), counterflow='oblique-forward' if any(crosswind_mps) else 'forward-only',
               wind_mps=wind, minimum_speed_ratio=minimum_speed_ratio)
    return cls.model_validate(raw)
  ####

  def still_case(self) -> FullPlumeCase:
    raw = self.model_dump(exclude={'counterflow', 'minimum_speed_ratio'})
    raw['case_id'] = self.case_id.removesuffix(_suffix(*self.wind_mps))
    return FullPlumeCase.model_validate(dict(raw, wind_mps=(0., 0., 0.)))
  ####
####


@dataclass(frozen=True)
class Penetration:
  """Length and air-mass scales, distinct from the last accepted gas section."""

  opposing_mps: float
  impulse_mps: float
  development_m: float
  initial_development: float
  integral_limit_m: float
  speed_limit_mps: float

  @property
  def stall_import(self) -> float:
    """Imported air mass per unit exhaust mass at zero integrated axial impulse."""
    return self.impulse_mps/self.opposing_mps
  ####

  @property
  def forward_import(self) -> float:
    return (self.impulse_mps-self.speed_limit_mps)/(self.opposing_mps+self.speed_limit_mps)
  ####

  def _integral(self, x: float) -> float:
    return x+(1.-self.initial_development)*self.development_m*expm1(-x/self.development_m)
  ####

  def _invert(self, target: float) -> float:
    if target == 0. or self.initial_development == 1.:
      return target
    ####
    return float(brentq(lambda x: self._integral(x)-target, target, target+self.development_m, xtol=1.e-14))
  ####

  def distance_m(self, imported: float) -> float:
    if not 0. <= imported <= self.stall_import:
      raise ValueError('The forward mass balance ends at zero axial impulse')
    ####
    if imported == self.stall_import:
      return self._invert(self.integral_limit_m)
    ####
    fraction = -expm1(1.5*log1p(-imported/self.stall_import))
    return self._invert(self.integral_limit_m*fraction)
  ####

  def imported_at(self, x: float) -> float:
    fraction = self._integral(x)/self.integral_limit_m
    if fraction > 1.-1.e-12 and x == self.zero_impulse_m:
      return self.stall_import
    ####
    if x < 0. or not 0. <= fraction <= 1.:
      raise ValueError('Distance outside the forward impulse balance')
    ####
    if fraction == 1.:
      return self.stall_import
    ####
    return self.stall_import*(-expm1((2./3.)*log1p(-fraction)))
  ####

  @property
  def zero_impulse_m(self) -> float:
    return self.distance_m(self.stall_import)
  ####

  @property
  def forward_limit_m(self) -> float:
    return self.distance_m(self.forward_import)
  ####
####


def penetration(case: CounterflowCase, source: Discharge) -> Penetration:
  """Integrate the same shear uptake as a following jet up to the change of sign.

  For air import b, mean speed (j-U b)/(1+b) and slip (j+U)/(1+b),
  continuity cancels the mixture density in R sqrt(rho*rho_a). Thus
  g(x) dx/db = sqrt(m/(pi rho_a)) sqrt(j-U b)/(2 alpha (j+U)).
  Here g is the prescribed shear development factor. This balance
  assumes ambient pressure on the tube and no vehicle or recirculation.
  """
  if not isinstance(case, CounterflowCase) or case.wind_mps[0] >= 0. or case.crosswind_speed:
    raise ValueError('Require a forward-only counterflow input')
  ####
  m, j, u = source.mass_flow_kgps, source.impulse_mps, -case.wind_mps[0]
  speed_limit = u*case.minimum_speed_ratio
  if not 0. < speed_limit < j:
    raise ValueError('No forward interval above the specified counterflow speed limit')
  ####
  pressure = case.ambient_pressure_Pa
  rho_a = pressure/(case.ambient_gas.specific_gas_constant_JpkgK*case.ambient_temperature_K)
  t = (source.energy_W/m-.5*j*j)/case.gas.specific_heat_pressure_JpkgK
  if rho_a <= 0. or t <= 0.:
    raise ValueError('No pressure-matched equivalent for counterflow')
  ####
  radius = sqrt(m*case.gas.specific_gas_constant_JpkgK*t/(pi*pressure*j))
  mix = case.mixing
  target = sqrt(m*j/(pi*rho_a))/(3.*mix.shear_coefficient*u*(1.+u/j))
  if not isfinite(target) or not isfinite(j/u):
    raise ValueError('Indeterminate counterflow length')
  ####
  return Penetration(u, j, 2.*radius*mix.development_diameters, mix.initial_development, target, speed_limit)
####


@dataclass(frozen=True)
class ObliqueLimit:
  """Path length at the prescribed axial speed. Lateral impulse remains nonzero."""

  opposing_mps: float
  speed_limit_mps: float
  forward_limit_m: float
  forward_import: float
  zero_impulse_m: None = None
####


def _imports(case: CounterflowCase, source: Discharge) -> float:
  u = -case.wind_mps[0]
  v = case.minimum_speed_ratio*u
  if not 0. < v < source.impulse_mps:
    raise ValueError('No forward interval above the specified counterflow speed limit')
  ####
  b = (source.impulse_mps-v)/(u+v)
  if not isfinite(b):
    raise ValueError('Indeterminate counterflow dilution')
  ####
  return b
####


def _oblique_path(case: CounterflowCase, source: Discharge):
  """Integrate arc, axial travel and drift against log(1 + imported air / exhaust).

  Positive transverse momentum prevents a zero of the total vector. Restrict
  the forward branch by the same axial speed as for a directly opposing jet.
  """
  b = _imports(case, source)
  _, rhs = _equations(case, source, forward_only=True)
  path = solve_ivp(rhs, (0., log1p(b)), np.zeros(3), dense_output=True,
                   method='DOP853', rtol=2.e-10, atol=1.e-12)
  if not path.success or path.sol is None:
    raise ValueError('Failed to integrate the forward jet in oblique wind')
  ####
  u = -case.wind_mps[0]
  return ObliqueLimit(u, case.minimum_speed_ratio*u, float(path.y[0, -1]*source.diameter_m), b), path.sol
####


def forward_limit(case: CounterflowCase, source: Discharge) -> Penetration | ObliqueLimit:
  """Only the pure opposing stream has a formal zero of total forward impulse."""
  if not isinstance(case, CounterflowCase):
    raise ValueError('Require a forward-only counterflow input')
  ####
  return _oblique_path(case, source)[0] if case.crosswind_speed else penetration(case, source)
####


def _oblique_near(case: CounterflowCase, source: Discharge, reference: np.ndarray):
  """Transport each pressure disk up to the first stop. Do not interpolate new pressure data."""
  if len(reference) == 1:
    return np.zeros((4, 1))
  ####
  rhs, _ = _equations(case, source, forward_only=True)
  d = source.diameter_m
  q_max = log1p(_imports(case, source))
  spatial = case.extent.max_arc_length_m

  def reached(_, state):
    return min(q_max-state[3], spatial/d-state[0]) if spatial is not None else q_max-state[3]
  ####

  reached.terminal = True
  result = solve_ivp(rhs, (0., reference[-1]/d), np.zeros(4), events=reached, t_eval=reference/d,
                     method='DOP853', rtol=2.e-10, atol=1.e-12)
  if not result.success:
    raise ValueError('Failed to transport the oblique pressure disks')
  ####
  return np.asarray(result.y)
####


@dataclass(frozen=True, eq=False)
class Counterflow:
  """Conservative section prefix and its separate formal penetration scale."""

  flow: PlumeFlow
  balance: Penetration | ObliqueLimit

  @property
  def retained_m(self) -> float:
    return float(self.flow.sections.arc_m[-1])
  ####
####


def _near(case: CounterflowCase, x: np.ndarray, diameter_m: float, balance: Penetration, limit: float):
  # Keep the pressure solution's native disks and their cell indices.
  # Only the contraction maps these reference coordinates onto the jet.
  if len(x) == 1:
    return np.zeros(1), np.zeros(1)
  ####
  exponent = case.mixing.core_radius_exponent

  def rhs(_, s):
    return np.array([(1.+balance.imported_at(min(limit, float(s[0]))))**(-exponent)])
  ####

  def reached(_, s):
    return limit-s[0]
  ####

  reached.terminal = True
  solution = solve_ivp(rhs, (0., x[-1]), np.zeros(1), t_eval=x, events=reached,
                       method='DOP853', rtol=2.e-10, atol=1.e-12*diameter_m)
  if not solution.success:
    raise ValueError('Failed to transport the pressure disks in counterflow')
  ####
  arc = np.asarray(solution.y[0])
  arc = arc[arc <= limit]
  return arc, np.array([log1p(balance.imported_at(float(a))) for a in arc])
####


def counterflow_decay_distance(case: CounterflowCase, rings: int, reference_end_m: float) -> float | None:
  """Retain a trial endpoint only if it lies inside the forward calculation on that trial."""
  if not isfinite(reference_end_m) or reference_end_m <= 0.:
    raise ValueError('Need a positive reference pressure endpoint')
  ####
  adjusted = case.model_copy(update={'march': case.march.model_copy(update={'rings': rings})})
  source = discharge(adjusted)
  if adjusted.crosswind_speed:
    near = _oblique_near(adjusted, source, np.array([0., reference_end_m]))
    return float(near[0, -1]*source.diameter_m) if near.shape[1] == 2 else None
  ####
  z = penetration(adjusted, source)
  end = z.forward_limit_m
  if case.extent.max_arc_length_m is not None:
    end = min(end, case.extent.max_arc_length_m)
  ####
  arc, _ = _near(adjusted, np.array([0., reference_end_m]), source.diameter_m, z, end)
  return float(arc[-1]) if len(arc) == 2 else None
####


def _oblique_forward(case: CounterflowCase, core: CoreFlow) -> Counterflow:
  source = core.source
  d = source.diameter_m
  balance, path = _oblique_path(case, source)
  native = _oblique_near(case, source, core.x_m)
  q = native[3]
  scale = _core_scale(case, core, q)
  trajectory = native[:3]
  q_max = log1p(balance.forward_import)
  stop = 'counterflow-speed-limit'
  spatial = case.extent.max_arc_length_m
  if spatial is not None and spatial < balance.forward_limit_m:
    q_max = brentq(lambda z: float(path(z)[0])*d-spatial, 0., q_max, xtol=1.e-14)
    stop = 'spatial-domain-limit'
  ####
  if len(q) == len(core.x_m):
    reference = max(terminal_dilution(case.still_case(), source).values())
    if q_max > max(reference, q[-1]):
      q_max = max(reference, float(q[-1]))
      stop = 'counterflow-comparison-limit'
    ####
    if q_max-q[-1] > 1.e-10:
      # At this dilution air is normal to the trajectory, so the upstream
      # excursion in the wind frame is stationary. Include that disk exactly.
      turn = log1p(source.impulse_mps*balance.opposing_mps/case.wind_speed**2)
      tail = _tail_events(case, np.linspace(q[-1], q_max, case.tail_stations), {}, (turn,))[1:]
      trajectory = np.concatenate((trajectory, path(tail)), axis=1)
      q = np.r_[q, tail]
      scale = np.r_[scale, np.zeros(len(tail))]
    ####
  ####
  arc, axial, drift = trajectory*d
  if len(arc) < 2 or np.any(np.diff(arc) <= 0.) or np.any(np.diff(axial) <= 0.):
    raise ValueError('No resolved forward interval in oblique wind')
  ####
  direction = np.array((0., *case.wind_mps[1:]))/case.crosswind_speed
  centers = drift[:, None]*direction
  centers[:, 0] = axial
  return _sections(case, core, balance, arc, centers, q, scale, stop)
####


def _forward(case: CounterflowCase, core: CoreFlow) -> Counterflow:
  if not core.has_tail:
    raise ValueError('Use a continuum pressure solution with a mixing layer')
  ####
  if case.crosswind_speed:
    return _oblique_forward(case, core)
  ####
  balance = penetration(case, core.source)
  q_max = log1p(balance.forward_import)
  stop = 'counterflow-speed-limit'
  limit = balance.forward_limit_m
  if case.extent.max_arc_length_m is not None and case.extent.max_arc_length_m < limit:
    stop = 'spatial-domain-limit'
    limit = case.extent.max_arc_length_m
    q_max = log1p(balance.imported_at(limit))
  ####
  arc, q = _near(case, core.x_m, core.source.diameter_m, balance, limit)
  scale = _core_scale(case, core, q)
  if len(arc) == len(core.x_m):
    # A very weak opposing stream can place the forward speed limit far
    # beyond the original study. Cap the comparison at the still-air
    # dilution, without claiming final recovery of the returning gas.
    reference = max(terminal_dilution(case.still_case(), core.source).values())
    if q_max > max(reference, q[-1]):
      q_max = max(reference, float(q[-1]))
      stop = 'counterflow-comparison-limit'
    ####
    if q_max-q[-1] > 1.e-10:
      tail = _tail_events(case, np.linspace(q[-1], q_max, case.tail_stations), {})[1:]
      arc = np.r_[arc, [balance.distance_m(expm1(float(z))) for z in tail]]
      scale = np.r_[scale, np.zeros(len(tail))]
      q = np.r_[q, tail]
    ####
  ####
  if len(arc) < 2 or np.any(np.diff(arc) <= 0.):
    raise ValueError('No resolved forward interval before the counterflow limit')
  ####
  centers = np.zeros((len(arc), 3))
  centers[:, 0] = arc
  return _sections(case, core, balance, arc, centers, q, scale, stop)
####


def _before_overlap(fields: PlumeSections) -> int:
  """Find a conservative prefix of whole disks with a unique state at every point.

  The fast sweep bound tests each interval against the full cone of future
  tangents. Extending a monotone turn only widens this cone. After the
  complete shape failed both checks, bisect using only that sufficient
  bound. Its last certified disk is a numerical limit, not a physical tip.
  """
  lo, hi = 1, len(fields.arc_m)
  while hi-lo > 1:
    n = (lo+hi)//2
    portion = PlumeSections(**{k: v[:n] for k, v in vars(fields).items()})
    try:
      _sweep_check(portion, linear_only=True)
    except SweepOverlapError:
      hi = n
    else:
      lo = n
    ####
  ####
  if lo < 2:
    raise SweepOverlapError('No resolved forward region before the first ambiguous disk')
  ####
  return lo
####


def _sections(case, core, balance, arc, centers, q, scale, stop):
  fields = _layers(case, core, arc, centers, np.expm1(q), scale)
  profile = radial_layer(case, core.source, fields)
  if profile is not None:
    fields = replace(fields, radius_m=profile.outer_radius_m[:, -1])
  ####
  try:
    audit = audit_plume(case, core, fields, profile)
  except SweepOverlapError:
    if not case.crosswind_speed:
      raise
    ####
    n = _before_overlap(fields)
    fields = PlumeSections(**{k: v[:n] for k, v in vars(fields).items()})
    if profile is not None:
      profile = LayerRings(**{k: v[:n] for k, v in vars(profile).items()})
    ####
    stop = 'counterflow-section-limit'
    audit = audit_plume(case, core, fields, profile)
  ####
  flow = PlumeFlow(case, core, fields, audit, stop, (), profile)
  return Counterflow(flow, balance)
####


def solve_counterflow(case: CounterflowCase) -> Counterflow:
  """Solve one explicitly opposed case. No backward path or terminal size is implied."""
  source = discharge(case)
  if not isinstance(case, CounterflowCase):
    raise ValueError('Require a forward-only counterflow input')
  ####
  _imports(case, source)
  return _forward(case, solve_core(case, source))
####


def with_counterflow(still: PlumeFlow, speed_mps: float, *, minimum_speed_ratio: float = 1.,
                     crosswind_mps: tuple[float, float] = (0., 0.)) -> Counterflow:
  """Keep the pressure solution and recompute import, drift and the forward cutoff."""
  case = CounterflowCase.from_still(still.case, speed_mps, minimum_speed_ratio=minimum_speed_ratio, crosswind_mps=crosswind_mps)
  if discharge(case) != still.core.source:
    raise ValueError('Different nozzle discharge in the still and opposing streams')
  ####
  return _forward(case, still.core)
####
