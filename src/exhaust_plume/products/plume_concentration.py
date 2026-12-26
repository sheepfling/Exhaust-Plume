"""Sizes of gas regions defined by local exhaust mass fraction.

These are nested subsets of an already solved, single-valued plume.
Concentration is constant within each transported annulus. Its outer
radius is piecewise linear along the path and may jump at station
midplanes where the owner changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, pi

import numpy as np

from exhaust_plume.models.plume.full_plume import PlumeFlow
from exhaust_plume.models.plume.full_source import AlignedMixing


CONCENTRATIONS = (.5, .1, .05, .01)


@dataclass(frozen=True, eq=False)
class ConcentrationRegion:
  """A centered disk at each arc coordinate, with zero radius for an empty slice."""

  mass_fraction: float
  arc_m: np.ndarray
  radius_m: np.ndarray
  upstream_mid_radius_m: np.ndarray
  downstream_mid_radius_m: np.ndarray
  volume_m3: float
  maximum_diameter_m: float
  widest_at_m: float
  last_arc_m: float

  def __post_init__(self):
    for array in (self.arc_m, self.radius_m, self.upstream_mid_radius_m, self.downstream_mid_radius_m):
      array.flags.writeable = False
    ####
  ####

  def radius_at(self, arc_m: float) -> float:
    """Query a retained section, resolving a shared midplane downstream."""
    x = self.arc_m
    if not isfinite(arc_m) or not x[0] <= arc_m <= x[-1]:
      raise ValueError('Arc coordinate must be within the retained plume')
    ####
    i = int(np.searchsorted(x, arc_m, side='right'))-1
    if arc_m == x[i]:
      return float(self.radius_m[i])
    ####
    t = (arc_m-x[i])/(x[i+1]-x[i])
    middle = .5*(x[i]+x[i+1])
    if arc_m == middle:
      return float(self.downstream_mid_radius_m[i])
    ####
    if arc_m < middle:
      return float((1-2*t)*self.radius_m[i]+2*t*self.upstream_mid_radius_m[i])
    ####
    return float(2*(1-t)*self.downstream_mid_radius_m[i]+(2*t-1)*self.radius_m[i+1])
  ####

  def summary(self) -> dict[str, float | bool]:
    """Report the retained region only. A launch window can cut the region short."""
    return {
      'mass_fraction': self.mass_fraction, 'maximum_diameter_m': self.maximum_diameter_m,
      'widest_at_m': self.widest_at_m, 'volume_m3': self.volume_m3, 'last_arc_m': self.last_arc_m,
      'touches_last_section': bool(self.radius_m[-1] > 0),
    }
  ####
####


def _volume_weights(flow: PlumeFlow):
  """Quadrature coefficients for swept annular volumes on both half chords.

  For a disk centered on a moving plane the rotation term integrates to
  zero. The remaining Jacobian is the center displacement projected onto
  the normalized interpolated tangent. Use a four-point Gauss rule on
  each half chord, so no quadrature panel spans a discontinuity.
  """
  s = flow.sections
  delta = np.diff(s.center_m, axis=0)
  normal = s.tangent[:-1]
  change = np.diff(s.tangent, axis=0)
  result = np.zeros((2, 3, len(delta)))
  for u, w in ((.0694318442029737, .173927422568727), (.330009478207572, .326072577431273),
               (.669990521792428, .326072577431273), (.930568155797026, .173927422568727)):
    shape = np.array([(1-u)**2, 2*u*(1-u), u*u])
    for side in (0, 1):
      n = normal+.5*(side+u)*change
      projected = np.einsum('ij,ij->i', n, delta)/np.linalg.norm(n, axis=1)
      result[side] += (.5*pi*w)*shape[:, None]*projected
    ####
  ####
  return result
####


def concentration_regions(flow: PlumeFlow, fractions: tuple[float, ...] = CONCENTRATIONS) -> tuple[ConcentrationRegion, ...]:
  """Measure the gas at or above each specified local fraction on the native grid.

  A pure core qualifies at all thresholds. In the adjacent layer the
  concentration is nonincreasing with radius. Choose the last qualifying
  ring of the occupied station that owns each half chord. At a vanishing
  ring its surviving neighbor owns both halves, as for point queries.
  """
  goals = np.asarray(fractions, dtype=float)
  if goals.ndim != 1 or not goals.size or not np.all((goals > 0) & (goals <= 1)):
    raise ValueError('Specify finite mass fractions in (0, 1]')
  ####
  s, profile = flow.sections, flow.profile
  x = s.arc_m
  wet = s.layer_mass_flow_kgps > 0.
  f = profile.exhaust_fraction if profile else s.layer_exhaust_fraction[:, None]
  if np.any(np.diff(f, axis=1) > 0):
    raise ValueError('A centered concentration region requires nonincreasing radial mass fraction')
  ####
  layer = profile.outer_radius_m if profile else s.radius_m[:, None]
  edges = np.column_stack((s.core_radius_m, layer))
  aligned = isinstance(flow.case.profile, AlignedMixing) and profile is not None
  if aligned:
    wet_rings = np.diff(edges, axis=1) > 0.
    slots = np.arange(1, f.shape[1]+1)
  ####
  weights = _volume_weights(flow)
  stations = np.arange(len(x))
  idx = stations[:-1]
  mid = .5*(x[1:]+x[:-1])
  results = []
  for goal in goals:
    # Fractions at exact events can differ by a few ulps after recovering
    # mass flow from log dilution. Keep equality on the occupied side.
    rich = f >= goal-32*np.spacing(goal)
    k = np.sum(rich, axis=1)
    k[~wet] = 0
    radius = edges[stations, k]
    if aligned:
      # A band can collapse while the adjoining bands remain wet.
      # Use its positive-area neighbor on both sides of the midplane.
      included = rich & wet_rings
      up = included[:-1] | (~wet_rings[:-1] & included[1:])
      down = included[1:] | (~wet_rings[1:] & included[:-1])
      left = np.max(np.where(up, slots, 0), axis=1)
      right = np.max(np.where(down, slots, 0), axis=1)
    else:
      left = np.where(wet[:-1], k[:-1], k[1:])
      right = np.where(wet[1:], k[1:], k[:-1])
    ####
    a = .5*(edges[idx, left]+edges[idx+1, left])
    b = .5*(edges[idx, right]+edges[idx+1, right])
    volume = 0.
    widest = int(np.argmax(radius))
    maximum, location = radius[widest], x[widest]
    last = 0.
    for side, (start, end) in enumerate(((radius[:-1], a), (b, radius[1:]))):
      w0, w1, w2 = weights[side]
      volume += float(np.sum(w0*start**2+w1*start*end+w2*end**2))
      occupied = np.flatnonzero((start > 0) | (end > 0))
      if occupied.size:
        last = max(last, float((mid if side == 0 else x[1:])[occupied[-1]]))
      ####
      cut = a if side == 0 else b
      if cut.size:
        j = int(np.argmax(cut))
        if cut[j] > maximum or (cut[j] == maximum and mid[j] < location):
          maximum, location = cut[j], mid[j]
        ####
      ####
    ####
    results.append(ConcentrationRegion(float(goal), x, radius, a, b, volume, float(2*maximum), float(location), last))
  ####
  return tuple(results)
####


__all__ = ('CONCENTRATIONS', 'ConcentrationRegion', 'concentration_regions')
