"""Single-valued spatial regions and dimensions for a steady circular plume."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, pi, ulp

import numpy as np
from scipy.optimize import brentq

from exhaust_plume.models.plume.full_plume import PlumeFlow, PlumeSections, solve_full_plume, terminal_dilution
from exhaust_plume.models.plume.full_source import FullPlumeCase
from exhaust_plume.models.plume.pressure_transfer import PressureLayer, TransferField
from exhaust_plume.models.shock_train.annular import exit_rings


@dataclass(frozen=True)
class RegionState:
  """The owner of one point in the continuously swept geometry, in SI units."""

  zone_id: str
  region: str
  cell: int | None
  station: int
  ring: int | None
  arc_m: float
  radial_distance_m: float
  inner_radius_m: float
  outer_radius_m: float
  temperature_K: float
  pressure_Pa: float
  density_kgpm3: float
  mach: float
  streamwise_velocity_mps: float
  radial_velocity_mps: float
  exhaust_mass_fraction: float
####


@dataclass(frozen=True)
class Dimensions:
  """Geometric measures of the retained part, whether complete or truncated."""

  path_length_m: float
  axial_reach_m: float
  crosswind_drift_m: float
  tip_center_m: tuple[float, float, float]
  maximum_diameter_m: float
  widest_at_m: float
  tip_diameter_m: float
  volume_m3: float
  bounds_min_m: tuple[float, float, float]
  bounds_max_m: tuple[float, float, float]
####


def _bounds(s: PlumeSections):
  samples = np.column_stack((s.center_m, s.radius_m, s.tangent))
  return _chord_bounds(samples[:-1], samples[1:], samples)
####


def _chord_bounds(a, b, samples=None):
  """Enclose all supplied chords, including extrema between sampled stations.

  Input rows are (x, y, z, radius, nx, ny, nz). Disk normals are
  normalized *after* interpolation. Passing endpoint pairs allows
  one-sided midpoints and gaps in a local concentration band.

  A normalized linear interpolation traverses a short great-circle arc.
  The smallest absolute normal component lies at an endpoint or a zero
  crossing. There the unit disk has its greatest projection onto the axis.
  Use that factor times the linear radius and bisect loose bounds.
  """
  def projection(n):
    return np.sqrt(np.stack((n[:, 1]**2+n[:, 2]**2, n[:, 0]**2+n[:, 2]**2,
                             n[:, 0]**2+n[:, 1]**2), axis=1))/np.linalg.norm(n, axis=1)[:, None]
  ####

  if samples is None:
    samples = np.vstack((a, b))
  ####
  radius, centers = samples[:, 3:4], samples[:, :3]
  extent = radius*projection(samples[:, 4:])
  low, high = (centers-extent).min(axis=0), (centers+extent).max(axis=0)
  out_low, out_high = low.copy(), high.copy()
  tol = max(1.e-8*float(radius.max()), 8*np.spacing(float(np.abs(centers).max())))
  while len(a):
    factor = np.maximum(projection(a[:, 4:]), projection(b[:, 4:]))
    factor[a[:, 4:]*b[:, 4:] < 0.] = 1.
    lower = np.minimum(a[:, :3]-factor*a[:, 3:4], b[:, :3]-factor*b[:, 3:4])
    upper = np.maximum(a[:, :3]+factor*a[:, 3:4], b[:, :3]+factor*b[:, 3:4])
    refine = ((lower < low-tol) | (upper > high+tol)).any(axis=1)
    if np.any(~refine):
      out_low = np.minimum(out_low, lower[~refine].min(axis=0))
      out_high = np.maximum(out_high, upper[~refine].max(axis=0))
    ####
    if not refine.any():
      break
    ####
    a, b = a[refine], b[refine]
    mid = .5*(a+b)
    extent = mid[:, 3:4]*projection(mid[:, 4:])
    low = np.minimum(low, (mid[:, :3]-extent).min(axis=0))
    high = np.maximum(high, (mid[:, :3]+extent).max(axis=0))
    a, b = np.vstack((a, mid)), np.vstack((mid, b))
  ####
  return ((float(out_low[0]), float(out_low[1]), float(out_low[2])),
          (float(out_high[0]), float(out_high[1]), float(out_high[2])))
####


def dimensions(s: PlumeSections) -> Dimensions:
  """Integrate actual swept volume using four-point Gauss quadrature.

  Tangent rotation drops out of the cross-section integral by symmetry.
  The remaining integrand is pi R² times the center increment projected
  on the interpolated disk normal, including the turn within each chord.
  """
  dc = np.diff(s.center_m, axis=0)
  volume = 0.
  for t, weight in ((.0694318442029737, .173927422568727), (.330009478207572, .326072577431273),
                    (.669990521792428, .326072577431273), (.930568155797026, .173927422568727)):
    r = (1-t)*s.radius_m[:-1]+t*s.radius_m[1:]
    normal = (1-t)*s.tangent[:-1]+t*s.tangent[1:]
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    volume += weight*float((r*r) @ np.einsum('ij,ij->i', dc, normal))
  ####
  i = int(np.argmax(s.radius_m))
  x, y, z = (float(v) for v in s.center_m[-1])
  return Dimensions(float(s.arc_m[-1]), x, float(np.hypot(y, z)), (x, y, z), 2*float(s.radius_m[i]),
                    float(s.arc_m[i]), 2*float(s.radius_m[-1]), pi*volume, *_bounds(s))
####


def section_frame(s: PlumeSections, wind: tuple[float, float, float]) -> tuple[np.ndarray, np.ndarray]:
  """Planar transport frame with a fixed binormal, including the straight limit."""
  transverse = np.array((0., wind[1], wind[2]))
  w = np.linalg.norm(transverse)
  lateral = transverse/w if w else np.array((0., 1., 0.))
  binormal = np.cross(np.array((1., 0., 0.)), lateral)
  return np.cross(binormal, s.tangent), binormal
####


def radial_edges(flow: PlumeFlow) -> np.ndarray:
  """Core ring boundaries for retained stations. A vanished core has zero area."""
  native = flow.core.sections
  if native is None:
    return np.empty((0, 0))
  ####
  n = min(len(flow.sections.arc_m), len(native.x_m))
  return native.outer_radius_m[:n]*flow.sections.core_scale[:n, None]
####


_FIELDS = (
  ('temperature_K', 'static_temperature_K'), ('pressure_Pa', 'static_pressure_Pa'),
  ('density_kgpm3', 'density_kgpm3'), ('mach', 'mach'), ('speed_mps', 'speed'), ('exhaust_fraction', 'fraction'),
)


def _layer_values(flow: PlumeFlow, field: str) -> np.ndarray:
  """Station by radial node, using a single column for the uniform closure."""
  s, p = flow.sections, flow.profile
  if field == 'pressure_Pa':
    return np.full((len(s.arc_m), 1), flow.case.ambient_pressure_Pa)
  ####
  name = 'velocity_mps' if field == 'speed_mps' else field
  return getattr(p, name) if p is not None else getattr(s, 'layer_'+name)[:, None]
####


def axis_and_rim(flow: PlumeFlow) -> dict[str, np.ndarray]:
  """Near-axis and rim values at each native section, using occupied regions only."""
  s, core = flow.sections, flow.core.sections
  values = {}
  active = np.flatnonzero(s.core_radius_m > 0)
  exposed = np.flatnonzero(s.layer_mass_flow_kgps == 0)
  for key, name in _FIELDS:
    layer = _layer_values(flow, key)
    axis, rim = layer[:, 0].copy(), layer[:, -1].copy()
    if core is not None:
      if name == 'fraction':
        axis[active] = 1.
        rim[exposed] = 1.
      elif name == 'speed':
        axis[active] = np.hypot(core.axial_velocity_mps[active, 0], core.radial_velocity_mps[active, 0])
        rim[exposed] = np.hypot(core.axial_velocity_mps[exposed, -1], core.radial_velocity_mps[exposed, -1])
      else:
        axis[active] = getattr(core, name)[active, 0]
        rim[exposed] = getattr(core, name)[exposed, -1]
      ####
    ####
    values['axis_'+key], values['rim_'+key] = axis, rim
  ####
  return values
####


def state_ranges(flow: PlumeFlow) -> dict[str, tuple[float, float]]:
  """Ranges over all occupied rings and mixed layers, excluding empty placeholders."""
  s, c = flow.sections, flow.core.sections
  count = int(np.count_nonzero(s.core_radius_m > 0))
  wet = s.layer_mass_flow_kgps > 0
  result = {}
  for key, name in _FIELDS:
    arrays = [_layer_values(flow, key)[wet]] if np.any(wet) else []
    if c is not None and count:
      if name == 'fraction':
        arrays.append(np.ones(1))
      elif name == 'speed':
        arrays.append(np.hypot(c.axial_velocity_mps[:count], c.radial_velocity_mps[:count]))
      else:
        arrays.append(getattr(c, name)[:count])
      ####
    ####
    result[key] = (min(float(a.min()) for a in arrays), max(float(a.max()) for a in arrays))
  ####
  return result
####


def exhaust_radii(flow: PlumeFlow, fractions: tuple[float, ...] = (.9, .99)) -> np.ndarray:
  """Smallest centered disk carrying each share of the original exhaust flux.

  Gas imported from the surroundings contributes to the area, but not to
  exhaust transport. Within each native ring the flux is uniform per area.
  The result has one row per station and one column per requested share.
  """
  goals = np.asarray(fractions, dtype=float)
  if goals.ndim != 1 or not goals.size or not np.all((goals > 0) & (goals <= 1)):
    raise ValueError('Specify finite exhaust shares in (0, 1]')
  ####
  s, c, p = flow.sections, flow.core, flow.profile
  retained = s.core_scale**2
  result = np.empty((len(retained), len(goals)))
  if c.sections is not None:
    if c.angular_edge is None:
      area, u, _ = exit_rings(flow.case.march.rings, c.source.lip_slope)
      dm = area*u
    else:
      # These annuli cluster near the outside of the nozzle. Each
      # carries its own inlet mass through the full expansion.
      core = c.sections
      area = np.diff(core.outer_radius_m[0]**2, prepend=0.)
      dm = area*core.axial_velocity_mps[0]*core.density_kgpm3[0]
    ####
    cumulative = np.r_[0., np.cumsum(dm)/dm.sum()]
    cumulative[-1] = 1.
  ####
  if p is not None:
    share = pi*np.diff(p.outer_radius_m**2, axis=1, prepend=s.core_radius_m[:, None]**2)
    share *= p.density_kgpm3*p.velocity_mps*p.exhaust_fraction/c.source.mass_flow_kgps
    total = retained[:, None]+np.cumsum(share, axis=1)
  ####
  for column, target in enumerate(goals):
    if target == 1:
      result[:, column] = s.radius_m
      continue
    ####
    inner = np.flatnonzero(retained >= target)
    if c.sections is not None and len(inner):
      requested = target/retained[inner]
      k = np.searchsorted(cumulative, requested)
      a = c.sections.outer_radius_m[inner, k-1]**2
      b = np.where(k > 1, c.sections.outer_radius_m[inner, k-2]**2, 0.)
      t = (requested-cumulative[k-1])/(cumulative[k]-cumulative[k-1])
      result[inner, column] = s.core_scale[inner]*np.sqrt(b+t*(a-b))
    ####
    outer = np.flatnonzero(retained < target)
    base = s.core_radius_m[outer]**2
    if p is None:
      t = (target-retained[outer])/(1-retained[outer])
      result[outer, column] = np.sqrt(base+t*(s.radius_m[outer]**2-base))
    else:
      # Clamp roundoff at a requested share just below 100%. There
      # can be trailing zero-area bands after the last occupied ring.
      last = share.shape[1]-1-np.argmax(share[outer, ::-1] > 0., axis=1)
      k = np.minimum(np.sum(total[outer] < target, axis=1), last)
      a = p.outer_radius_m[outer, k]**2
      b = np.where(k > 0, p.outer_radius_m[outer, k-1]**2, base)
      t = 1.-(total[outer, k]-target)/share[outer, k]
      result[outer, column] = np.sqrt(b+np.clip(t, 0., 1.)*(a-b))
    ####
  ####
  return result
####


def dilution_points(flow: PlumeFlow) -> list[dict]:
  """Report whole-section tracer crossings, with geometry interpolated in log dilution."""
  s = flow.sections
  q = np.log1p(s.entrained_kgps/flow.core.source.mass_flow_kgps)
  result = []
  for f in (.5, .1, .05, .01):
    target = -np.log(f)
    if target > q[-1]+1.e-12:
      continue
    ####
    def at(values):
      return float(np.interp(target, q, values))
    ####
    result.append({
      'exhaust_fraction': f, 'arc_m': at(s.arc_m), 'diameter_m': 2*at(s.radius_m),
      'center_m': [at(v) for v in s.center_m.T],
    })
  ####
  return result
####


def disturbance_limits(flow: PlumeFlow) -> dict:
  """Separate the core, final centerline sonic transition and mixing thresholds.

  Temperature and speed limits require transfer of the entire pure core.
  These are the last crossings of the mixed-section state. The last Mach
  transition is bracketed by native stations in the nozzle frame.
  """
  s = flow.sections
  limits = dict.fromkeys(('core_transfer_m', 'temperature_m', 'relative_speed_m', 'thermal_and_speed_m',
                          'exhaust_m', 'last_supersonic_bracket_m'))
  if flow.end_m is None:
    return limits
  ####
  core_end = int(np.flatnonzero(s.core_radius_m == 0.)[0])
  start = float(s.arc_m[core_end])
  q = np.log1p(s.entrained_kgps/flow.core.source.mass_flow_kgps)
  targets = terminal_dilution(flow.case, flow.core.source)

  def event(key):
    return max(start, float(np.interp(targets[key], q, s.arc_m)))
  ####

  mach = _layer_values(flow, 'mach')[:, 0].copy()
  if core_end and flow.core.sections is not None:
    mach[:core_end] = flow.core.sections.mach[:core_end, 0]
  ####
  sup = np.flatnonzero(mach > 1.)
  bracket = None
  if not len(sup):
    bracket = (0., 0.)
  elif sup[-1]+1 < len(mach):
    bracket = (float(s.arc_m[sup[-1]]), float(s.arc_m[sup[-1]+1]))
  ####
  return {
    'core_transfer_m': start, 'temperature_m': event('temperature'), 'relative_speed_m': event('relative-speed'),
    'thermal_and_speed_m': max(event('temperature'), event('relative-speed')),
    'exhaust_m': event('exhaust'), 'last_supersonic_bracket_m': bracket,
  }
####


def _station(s: PlumeSections, arc: float):
  i = max(0, int(np.searchsorted(s.arc_m, arc, side='right'))-1)
  j = min(i+1, len(s.arc_m)-1)
  t = (arc-s.arc_m[i])/(s.arc_m[j]-s.arc_m[i]) if j > i else 0.
  owner = j if arc >= .5*(s.arc_m[i]+s.arc_m[j]) else i
  return i, j, t, owner
####


def sample_sr(flow: PlumeFlow | TransferField, arc_m: float, radius_m: float) -> RegionState | None:
  """Continuous linearly interpolated boundaries and nearest occupied station state."""
  if not isfinite(arc_m) or not isfinite(radius_m):
    raise ValueError('Arc and radius must be finite')
  ####
  s = flow.parent.sections if isinstance(flow, TransferField) else flow.sections
  if arc_m < 0 or radius_m < 0 or arc_m > s.arc_m[-1]:
    return None
  ####
  return _state(flow, arc_m, radius_m, 0.)
####


def _state(field: PlumeFlow | TransferField, arc_m: float, radius_m: float, tol: float) -> RegionState | None:
  flow = field.parent if isinstance(field, TransferField) else field
  s, core = flow.sections, flow.core.sections
  shape = field if isinstance(field, TransferField) else s
  i, j, t, owner = _station(s, arc_m)
  # Interpolating arc and then recovering the fraction loses precision
  # when the last core radius is tiny compared with its arc coordinate.
  if i != j and 0 < t < 1:
    gradient = max(abs(shape.radius_m[j]-shape.radius_m[i]), abs(shape.core_radius_m[j]-shape.core_radius_m[i]))/(s.arc_m[j]-s.arc_m[i])
    tol += max(tol, 4*ulp(arc_m))*gradient
  ####
  rim = float((1-t)*shape.radius_m[i]+t*shape.radius_m[j])
  boundary = float((1-t)*shape.core_radius_m[i]+t*shape.core_radius_m[j])
  if radius_m > rim+max(tol, 8*ulp(rim)):
    return None
  ####
  radius_m = min(rim, radius_m)
  if core is not None and boundary > 0 and radius_m <= boundary+max(tol, 8*ulp(boundary)):
    if shape.core_radius_m[owner] == 0.:
      owner = i
    ####
    if isinstance(field, TransferField):
      edges = (1-t)*field.core_edges_m[i]+t*field.core_edges_m[j]
    else:
      edges = (1-t)*s.core_scale[i]*core.outer_radius_m[i] + t*s.core_scale[j]*core.outer_radius_m[j]
    ####
    # Reconstruction in XYZ can lose a few ulps of the center coordinate.
    # At a shared ring wall choose the inner region, including at the rim.
    k = min(int(np.searchsorted(edges, radius_m)), len(edges)-1)
    if k and abs(radius_m-edges[k-1]) <= max(tol, 8*ulp(radius_m)):
      k = int(np.searchsorted(edges, edges[k-1]))
    ####
    if isinstance(field, TransferField):
      # Ordered transfer may have removed the outer ring completely
      # at the nearest station. Use the other occupied end of the chord.
      left = field.core_edges_m[owner, k-1] if k else 0.
      if field.core_edges_m[owner, k] == left:
        owner = j if owner == i else i
      ####
    ####
    radius_m = min(radius_m, float(edges[k]))
    cell = next((c.index for c in reversed(flow.core.cells[:flow.completed_cells])
                 if s.arc_m[c.start_station] <= arc_m <= s.arc_m[c.end_station]), None)
    return RegionState(
      f'core-{owner:05d}-{k:03d}', 'core', cell, owner, k, float(arc_m), float(radius_m),
      float(edges[k-1]) if k else 0., float(edges[k]), float(core.static_temperature_K[owner, k]),
      float(core.static_pressure_Pa[owner, k]), float(core.density_kgpm3[owner, k]), float(core.mach[owner, k]),
      float(core.axial_velocity_mps[owner, k]), float(core.radial_velocity_mps[owner, k]), 1.,
    )
  ####
  if s.layer_mass_flow_kgps[owner] == 0:
    owner = j
  ####
  layer = field.layer if isinstance(field, TransferField) else flow.profile
  if layer is not None:
    edges = (1-t)*layer.outer_radius_m[i]+t*layer.outer_radius_m[j]
    k = min(int(np.searchsorted(edges, radius_m)), len(edges)-1)
    if edges[k] <= boundary:
      # At the axis skip collapsed inner bands. On a shared wall
      # resolve repeated boundaries to the occupied inner annulus.
      k = int(np.searchsorted(edges, boundary, side='right'))
    elif k and edges[k-1] > boundary and abs(radius_m-edges[k-1]) <= max(tol, 8*ulp(radius_m)):
      k = int(np.searchsorted(edges, edges[k-1]))
    ####
    wall = layer.outer_radius_m[owner, k-1] if k else shape.core_radius_m[owner]
    if layer.outer_radius_m[owner, k] == wall:
      owner = j if owner == i else i
    ####
    pressure = float(layer.pressure_Pa[owner, k]) if isinstance(layer, PressureLayer) else flow.case.ambient_pressure_Pa
    return RegionState(
      f'layer-{owner:05d}-{k:03d}', 'shear-layer' if boundary else 'mixed', None, owner, k,
      float(arc_m), min(float(radius_m), float(edges[k])), float(edges[k-1]) if k else boundary, float(edges[k]),
      float(layer.temperature_K[owner, k]), pressure, float(layer.density_kgpm3[owner, k]),
      float(layer.mach[owner, k]), float(layer.velocity_mps[owner, k]), 0., float(layer.exhaust_fraction[owner, k]),
    )
  ####
  return RegionState(
    f'layer-{owner:05d}', 'shear-layer' if boundary else 'mixed', None, owner, None, float(arc_m), float(radius_m),
    boundary, rim, float(s.layer_temperature_K[owner]), flow.case.ambient_pressure_Pa, float(s.layer_density_kgpm3[owner]),
    float(s.layer_mach[owner]), float(s.layer_velocity_mps[owner]), 0., float(s.layer_exhaust_fraction[owner]),
  )
####


def sample_xyz(flow: PlumeFlow | TransferField, x_m: float, y_m: float, z_m: float) -> RegionState | None:
  """Invert the swept disks in nozzle coordinates, including their flat end caps."""
  point = np.asarray([x_m, y_m, z_m], dtype=float)
  if not np.isfinite(point).all():
    raise ValueError('Coordinates must be finite')
  ####
  s = flow.parent.sections if isinstance(flow, TransferField) else flow.sections
  shape = flow if isinstance(flow, TransferField) else s
  offsets = point-s.center_m
  signs = np.einsum('ij,ij->i', offsets, s.tangent)
  tol = 16*ulp(max(float(np.max(np.abs(point))), float(shape.radius_m[0])))
  for k in np.flatnonzero(abs(signs) <= tol):
    r = float(np.linalg.norm(offsets[k]))
    if r <= shape.radius_m[k]+tol:
      return _state(flow, float(s.arc_m[k]), r, tol)
    ####
  ####
  # Each plane equation is quadratic before normalizing the tangent.
  # Its derivative at an in-disk root must be negative by the sweep test.
  for k in np.flatnonzero((signs[:-1] > 0) & (signs[1:] < 0)):
    def plane(t):
      return float(((1-t)*offsets[k]+t*offsets[k+1]) @ ((1-t)*s.tangent[k]+t*s.tangent[k+1]))
    ####
    t = .5 if abs(plane(.5)) <= tol else brentq(plane, 0., 1., xtol=ulp(0.))
    r = float(np.linalg.norm((1-t)*offsets[k]+t*offsets[k+1]))
    rim = float((1-t)*shape.radius_m[k]+t*shape.radius_m[k+1])
    if r <= rim+tol:
      arc = float((1-t)*s.arc_m[k]+t*s.arc_m[k+1])
      return _state(flow, arc, r, tol)
    ####
  ####
  return None
####


__all__ = ('FullPlumeCase', 'PlumeFlow', 'RegionState', 'Dimensions', 'solve_full_plume', 'sample_sr', 'sample_xyz',
           'dimensions', 'disturbance_limits', 'axis_and_rim', 'dilution_points', 'radial_edges', 'state_ranges', 'section_frame')
