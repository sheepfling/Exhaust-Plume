"""Conservative test of unequal scalar and speed profiles on a fixed plume trajectory."""

from __future__ import annotations

from dataclasses import replace
from math import expm1, log

import numpy as np

from exhaust_plume.models.plume.full_core import CoreFlow
from exhaust_plume.models.plume.full_plume import PlumeFlow, _couple, audit_plume
from exhaust_plume.models.plume.full_profile import _layer_states, _panel_coordinates
from exhaust_plume.models.plume.full_source import AlignedMixing, FullPlumeCase


WINDOW = 'profile-comparison-window'


def _ramp_mean(rim: float, power: float) -> float:
  """Mean of q**power for a uniform mass distribution between rim and 1."""
  if not 0. < power <= 1.:
    raise ValueError('Use a scalar power in (0, 1]')
  ####
  if power == 1.:
    return .5*(1.+rim)
  ####
  return -expm1((1.+power)*log(rim))/((1.+power)*(1.-rim))
####


def comparison_parent(case: FullPlumeCase, core: CoreFlow, power: float) -> PlumeFlow:
  """Insert the new scalar crossings in log dilution, keeping the original length and pressure core."""
  profile = case.profile
  if not isinstance(profile, AlignedMixing):
    raise ValueError('The comparison requires aligned concentration edges')
  ####
  rim = profile.rim_fraction
  plateau = -log(_ramp_mean(rim, power))
  events = [plateau]
  for level in profile.concentration_edges:
    events.append(plateau-log(level))
    if level < rim**power:
      events.append(plateau+power*log(rim)-log(level))
    ####
  ####
  return _couple(case, core, extra_dilutions=tuple(events))
####


def _interval_power(high: np.ndarray, low: np.ndarray, a: float) -> np.ndarray:
  """Integrate q**a exactly over each interval, including a coincident pair of walls."""
  if a == 1.:
    return .5*(high+low)
  ####
  delta = (high-low)/high
  integral = -np.expm1((a+1.)*np.log1p(-delta))
  mean = high**a*np.divide(integral, (a+1.)*delta, out=np.ones_like(low), where=delta > 0.)
  return np.clip(mean, low**a, high**a)
####


def _interval_speed(outer, inner, ramp, rim):
  """Average a linear ramp capped at one. Mass runs inward from zero at the rim."""
  # Each interval can lie in the ramp, the plateau or both.
  scale = np.where(ramp > 0., ramp, 1.)
  start = np.maximum(0., ramp-outer)
  end = np.maximum(0., ramp-inner)
  full = .5*(start+end)/scale
  part = .5*start/scale*np.divide(start, inner-outer, out=np.zeros_like(start), where=inner > outer)
  return 1.-(1.-rim)*np.where(inner > ramp, part, full)
####


def partition(profile: AlignedMixing, mean: np.ndarray, power: float):
  """Put the scalar and speed on common bands in flowing mass.

  For either quantity independently, the center reaches one when the
  disk mean exceeds the mean of the full ramp. The excess then forms
  a pure plateau. The speed plateau covers the scalar plateau for
  powers up to one. The mean of each velocity interval must account
  for a possible change of slope *inside* that interval.
  """
  mean = np.asarray(mean, dtype=float)
  if mean.ndim != 1 or not np.all((mean >= 0.) & (mean <= 1.)):
    raise ValueError('Invalid disk mass fraction')
  ####
  rim = profile.rim_fraction
  critical = _ramp_mean(rim, power)
  if not rim**power < 1. or not critical < 1.:
    raise ValueError('Scalar ramp below numerical resolution')
  ####
  peak = np.minimum(1., mean/critical)[:, None]
  ramp = np.minimum(1., (1.-mean)/(1.-critical))[:, None]
  velocity_peak = np.minimum(1., mean/_ramp_mean(rim, 1.))[:, None]
  velocity_ramp = np.minimum(1., 2.*(1.-mean)/(1.-rim))[:, None]

  # Reserve a fixed range of annuli for each concentration band. It
  # flattens to zero width wherever that band has no mass.
  cuts = tuple(sorted(profile.concentration_edges, reverse=True))
  indices, t = _panel_coordinates(2*profile.nodes, rim**power, cuts)
  ratios = np.asarray(cuts)/np.maximum(peak, np.finfo(float).tiny)
  ratios = np.clip(ratios, rim**power, 1.)
  slack = 32.*np.spacing(cuts)
  ratios[np.asarray(cuts) >= peak-slack] = 1.
  ratios[np.asarray(cuts) <= peak*rim**power+slack] = rim**power
  split = np.clip(ratios**(1./power), rim, 1.)
  split[ratios == rim**power] = rim
  split = np.column_stack((np.ones(len(mean)), split, np.full(len(mean), rim)))
  left, right = split[:, indices], split[:, indices+1]
  q = np.clip(left*(right/left)**t, right, left)
  knots = np.column_stack((q, np.full(len(mean), rim)))
  high, low = knots[:, :-1], knots[:, 1:]
  shares = ramp*(high-low)/(1.-rim)
  scalar = peak*_interval_power(high, low, power)
  mass_coordinate = ramp*(knots-rim)/(1.-rim)
  velocity = velocity_peak*_interval_speed(mass_coordinate[:, 1:], mass_coordinate[:, :-1], velocity_ramp, rim)
  # The inner pure material belongs to the first slot, even when
  # the threshold at unity collapses all other slots of that band.
  plateau = 1.-ramp[:, 0]
  blended = shares[:, 0]+plateau
  weight = np.divide(shares[:, 0], blended, out=np.ones_like(blended), where=blended > 0.)
  for a in (scalar, velocity):
    a[:, 0] = weight*a[:, 0]+(1.-weight)
  ####
  # At a pure exit the entire ramp is empty. Continue its single
  # occupied state through the collapsed slots as in the parent.
  scalar[mean == 1.] = 1.
  shares[:, 0] = blended
  if (not np.all(shares >= 0.) or np.any(np.diff(scalar, axis=1) > 0.)
      or not np.allclose(shares.sum(axis=1), 1., atol=1.e-13, rtol=0.)
      or any(not np.allclose(np.sum(q*shares, axis=1), mean, atol=1.e-13, rtol=0.) for q in (scalar, velocity))):
    raise ValueError('Invalid mass or impulse partition')
  ####
  return scalar, velocity, shares
####


def redistribute(flow: PlumeFlow, power: float) -> PlumeFlow:
  """Keep the reference window and measure the changed gas without certifying a new endpoint."""
  case, core, s = flow.case, flow.core, flow.sections
  p = case.profile
  if (not isinstance(p, AlignedMixing) or flow.profile is None or flow.end_m is None or flow.bend is not None):
    raise ValueError('Need a complete reference with its own aligned, unconstrained wind trajectory')
  ####
  wet = s.layer_mass_flow_kgps > 0.
  means = s.layer_exhaust_fraction[wet]
  fields = tuple(np.empty((len(means), p.nodes)) for _ in range(3))
  # Bound transient arrays independently of the number of shock cells.
  chunk = max(1, 131072//p.nodes)
  for start in range(0, len(means), chunk):
    block = slice(start, start+chunk)
    for target, data in zip(fields, partition(p, means[block], power), strict=True):
      target[block] = data
    ####
  ####
  layer = _layer_states(case, core.source, s, wet, *fields)
  updated = replace(s, radius_m=layer.outer_radius_m[:, -1])
  check = audit_plume(case, core, updated, layer)
  return replace(flow, sections=updated, profile=layer, audit=check, stop=WINDOW, extent_driver=())
####
