"""Sampled, colored full and cutaway circular sweeps in binary glTF 2.0."""

from __future__ import annotations

import json
from math import pi
from struct import pack

import numpy as np

from exhaust_plume.models.plume.full_source import ObliqueTurnCase
from exhaust_plume.models.shock_train.mixed import MixedStart, RampedStart, SonicFaceStart, TwoSidedStart
from exhaust_plume.products.full_regions import PlumeFlow, axis_and_rim, section_frame, state_ranges
from exhaust_plume.products.plume_concentration import ConcentrationRegion, concentration_regions

CHANNELS = {
  'temperature': 'temperature_K', 'pressure': 'pressure_Pa', 'density': 'density_kgpm3',
  'mach': 'mach', 'speed': 'speed_mps', 'exhaust': 'exhaust_fraction',
}
_PALETTE = np.array([[25, 33, 82], [33, 92, 149], [19, 151, 151], [123, 205, 137], [252, 215, 90], [223, 76, 37]])/255
_PRESSURE = np.array([[26, 56, 129], [51, 141, 189], [211, 237, 234], [248, 164, 69], [173, 43, 28]])/255


def wind_metadata(flow: PlumeFlow) -> dict:
  """Distinguish an imposed cut from an advected plume on the exported mesh."""
  if flow.case.velocity_deficit:
    return dict(wind_mps=flow.case.wind_mps, velocity_deficit='axial-shear',
                velocity_deficit_mps=flow.case.wind_mps[0]-flow.core.source.impulse_mps,
                ambient_turbulence_modeled=False)
  ####
  if flow.case.wind_mps[0] >= 0.:
    return {}
  ####
  free = isinstance(flow.case, ObliqueTurnCase)
  info = {'wind_mps': flow.case.wind_mps, 'forward_only': not free,
          'oblique_turn': free, 'recirculation_resolved': False}
  if free:
    i = int(np.argmax(flow.sections.center_m[:, 0]))
    turned = flow.sections.tangent[-1, 0] <= 1.e-10
    info.update(maximum_center_x_m=float(flow.sections.center_m[i, 0]),
                turn_m=float(flow.sections.arc_m[i]) if turned else None)
  ####
  return info
####


def display_indices(flow: PlumeFlow, per_cell: int = 28, tail: int = 100) -> np.ndarray:
  """Keep rims, near-field limits, all shared stations and the maximum width."""
  s = flow.sections
  last = len(s.arc_m)-1
  near = min(len(flow.core.x_m)-1, last)
  if flow.bend or (getattr(flow.case.extent, 'free_profile', '') == 'angular' and last <= 400):
    return np.arange(last+1)
  ####
  ids = {0, last, near, int(np.argmax(s.radius_m))}
  if isinstance(flow.case, ObliqueTurnCase):
    # Keep the full turn even when arc spacing grows sharply downstream.
    ids.update(range(near, last+1))
    ids.add(int(np.argmax(s.center_m[:, 0])))
  ####

  def span(i, j, count):
    if j > i:
      x = np.linspace(s.arc_m[i], s.arc_m[j], min(count+1, j-i+1))
      ids.update(np.searchsorted(s.arc_m, x))
    ####
  ####
  start = 0
  for cell in flow.core.cells[:flow.completed_cells]:
    span(start, cell.end_station, per_cell)
    start = cell.end_station
  ####
  span(start, near, 4*per_cell)
  if last > near:
    ids.update(np.linspace(near, last, min(tail, last-near)+1, dtype=int))
  ####
  return np.array(sorted(ids), dtype=int)
####


def _scalars(flow: PlumeFlow, indices: np.ndarray, radial: np.ndarray, key: str, outer_radius_m: np.ndarray) -> np.ndarray:
  """Native ring values at a matrix of local radial fractions."""
  s, core = flow.sections, flow.core.sections
  rim = axis_and_rim(flow)['rim_'+key][indices]
  values = np.broadcast_to(rim[:, None], radial.shape).copy()
  if flow.profile is not None and key != 'pressure_Pa':
    p = flow.profile
    field = getattr(p, 'velocity_mps' if key == 'speed_mps' else key)
    for i in np.flatnonzero(s.layer_mass_flow_kgps[indices] > 0):
      k = indices[i]
      ring = np.searchsorted(p.outer_radius_m[k], radial[i]*outer_radius_m[k])
      values[i] = field[k, np.minimum(ring, field.shape[1]-1)]
    ####
  ####
  if core is None:
    return values
  ####
  for i in np.flatnonzero(s.core_radius_m[indices] > 0):
    k = indices[i]
    r = radial[i]*outer_radius_m[k]
    mask = r <= s.core_radius_m[k]
    rings = np.searchsorted(s.core_scale[k]*core.outer_radius_m[k], r[mask])
    if key == 'speed_mps':
      values[i, mask] = np.hypot(core.axial_velocity_mps[k, rings], core.radial_velocity_mps[k, rings])
    elif key == 'exhaust_fraction':
      values[i, mask] = 1.
    else:
      attr = {'pressure_Pa': 'static_pressure_Pa', 'temperature_K': 'static_temperature_K'}.get(key, key)
      values[i, mask] = getattr(core, attr)[k, rings]
    ####
  ####
  return values
####


def _colors(values, key, limits, pa):
  lo, hi = limits
  palette = _PALETTE
  if key == 'pressure_Pa' and pa:
    palette = _PRESSURE
    field = np.arcsinh((values/pa-1)*100)
    unit = .5*(1+field/np.where(field < 0, max(.01, np.arcsinh((1-lo/pa)*100)), max(.01, np.arcsinh((hi/pa-1)*100))))
  elif hi == lo:
    unit = np.full_like(values, .5)
  elif key in ('pressure_Pa', 'density_kgpm3', 'exhaust_fraction'):
    unit = np.log(values/lo)/np.log(hi/lo)
  else:
    unit = (values-lo)/(hi-lo)
  ####
  srgb = np.column_stack([np.interp(unit, np.linspace(0., 1., len(palette)), c) for c in palette.T])
  # glTF vertex colors are linear.
  return np.where(srgb <= .04045, srgb/12.92, ((srgb+.055)/1.055)**2.4)
####


def _binary_mesh(positions, colors, triangles, metadata):
  return _binary_parts([(metadata['case_id'], positions, colors, triangles, metadata)])
####


def _binary_parts(parts, *, scene=None):
  """One independently selectable glTF node and mesh per closed solid."""
  views, accessors, nodes, meshes = [], [], [], []
  payload = bytearray()
  for i, (name, positions, colors, triangles, metadata) in enumerate(parts):
    arrays = [np.asarray(a, dtype=d) for a, d in ((positions, '<f4'), (colors, '<f4'), (triangles.ravel(), '<u4'))]
    if not all(np.isfinite(a).all() for a in arrays):
      raise ValueError('Nonfinite GLB data')
    ####
    first = len(accessors)
    for j, array in enumerate(arrays):
      views.append({'buffer': 0, 'byteOffset': len(payload), 'byteLength': array.nbytes, 'target': 34963 if j == 2 else 34962})
      accessors.append({'bufferView': first+j, 'count': len(array), 'componentType': 5125 if j == 2 else 5126,
                        'type': 'SCALAR' if j == 2 else 'VEC3'})
      payload.extend(array.tobytes())
    ####
    accessors[first].update(min=arrays[0].min(axis=0).tolist(), max=arrays[0].max(axis=0).tolist())
    nodes.append({'mesh': i, 'name': name})
    primitive = {'attributes': {'POSITION': first, 'COLOR_0': first+1}, 'indices': first+2, 'material': 0}
    meshes.append({'primitives': [primitive], 'extras': metadata})
    if scene is not None:
      meshes[-1]['name'] = name
      nodes[-1]['extras'] = {key: metadata[key] for key in ('part', 'volume_m3', 'gas_mass_kg', 'exhaust_mass_kg')}
    ####
  ####
  if not nodes:
    raise ValueError('No occupied regions to export')
  ####
  gltf = {
    'asset': {'version': '2.0', 'generator': 'Radiant Plume'},
    'scene': 0, 'scenes': [{'nodes': list(range(len(nodes))), **({'extras': scene} if scene is not None else {})}],
    'nodes': nodes, 'meshes': meshes,
    'materials': [{'pbrMetallicRoughness': {'metallicFactor': 0., 'roughnessFactor': .9}, 'doubleSided': True}],
    'accessors': accessors, 'bufferViews': views, 'buffers': [{'byteLength': len(payload)}],
  }
  data = json.dumps(gltf, allow_nan=False, separators=(',', ':')).encode()
  data += b' '*(-len(data) % 4)
  return (pack('<4sII', b'glTF', 2, 28+len(data)+len(payload)) + pack('<I4s', len(data), b'JSON') + data
          + pack('<I4s', len(payload), b'BIN\x00') + payload)
####


def _concentration_geometry(flow: PlumeFlow, ids, region: ConcentrationRegion, binormal):
  """Loft the selected region, retaining the two sides of each stepped edge.

  Narrow transitions to 4% of the chord so a cutaway has no zero-area
  triangles in its diametral plane. A terminal step gets a flat cap at
  the actual midplane. The native arrays preserve the precise steps.
  """
  s, radius = flow.sections, region.radius_m
  occupied = np.flatnonzero(radius > 0.)
  if not len(occupied) or not np.array_equal(occupied, np.arange(occupied[-1]+1)):
    raise ValueError('A single mesh requires a connected concentration region starting at the exit')
  ####
  # In a taper the last disks may be far below float32 position precision.
  # Retain the last resolvable one and report the sampled length separately.
  scale = np.maximum(np.abs(s.center_m).max(axis=1), s.radius_m[0])
  resolved = radius > 512*np.finfo(np.float32).eps*scale
  keep = np.flatnonzero(resolved)
  if not len(keep) or not np.array_equal(keep, np.arange(keep[-1]+1)):
    raise ValueError('The concentration mesh is disconnected at float32 precision')
  ####
  left, right = region.upstream_mid_radius_m, region.downstream_mid_radius_m
  jumps = np.flatnonzero(left != right)
  ids = np.unique(np.r_[ids, jumps, jumps+1, np.argmax(radius), keep[-1]])
  ids = ids[resolved[ids]]
  internal = jumps[resolved[jumps] & resolved[jumps+1]]
  last = jumps[resolved[jumps] & (right[jumps] == 0.) & (radius[jumps+1] == 0.)]
  index = np.r_[ids, internal+.48, internal+.52, last+.5]
  owners = np.r_[ids, internal, internal+1, last]
  rims = np.r_[radius[ids], .04*radius[internal]+.96*left[internal],
               .04*radius[internal+1]+.96*right[internal], left[last]]
  order = np.argsort(index)
  a = index[order].astype(int)
  b = np.minimum(a+1, len(radius)-1)
  t = (index[order]-a)[:, None]
  centers = (1-t)*s.center_m[a]+t*s.center_m[b]
  tangent = (1-t)*s.tangent[a]+t*s.tangent[b]
  tangent /= np.linalg.norm(tangent, axis=1)[:, None]
  arc = (1-t[:, 0])*s.arc_m[a]+t[:, 0]*s.arc_m[b]
  return owners[order], centers, np.cross(binormal, tangent), rims[order, None], arc
####


def plume_glb(flow: PlumeFlow, *, channel: str = 'temperature', cutaway: bool = False, segments: int = 40,
              minimum_exhaust: float | None = None) -> bytes:
  """Build one closed swept solid or its closed negative-binormal half."""
  if channel not in CHANNELS or not 8 <= segments <= 512:
    raise ValueError(f'Choose one of {tuple(CHANNELS)} and 8 to 512 ring segments')
  ####
  key = CHANNELS[channel]
  s = flow.sections
  ids = display_indices(flow)
  normal, binormal = section_frame(s, flow.case.wind_mps)
  region = None
  if minimum_exhaust is None:
    radius_m = s.radius_m
    centers, axes, r, arc = s.center_m[ids], normal[ids], radius_m[ids, None], s.arc_m[ids]
  else:
    region, = concentration_regions(flow, (minimum_exhaust,))
    radius_m = region.radius_m
    ids, centers, axes, r, arc = _concentration_geometry(flow, ids, region, binormal)
  ####
  if len(ids) < 2:
    raise ValueError('Need at least two sections to export a 3D plume')
  ####
  count = len(ids)
  if cutaway:
    theta = np.linspace(pi, 2*pi, segments//2+1)
    ratio = s.core_radius_m[ids, None]/radius_m[ids, None]
    # Sample the core and layer separately. Keep the diameter mesh
    # nondegenerate where the core tapers to zero.
    inner = np.where((ratio > .02) & (ratio < .98), ratio, .8)
    samples = np.linspace(.025, .975, 16) if flow.profile is not None else np.array([.02, .4, .8])
    side = np.column_stack((inner*np.linspace(0., 1., 17), inner+(1-inner)*samples))
    chord = np.column_stack((side[:, :0:-1], -side))
    a = np.column_stack((np.tile(np.cos(theta), (count, 1)), chord))
    b = np.column_stack((np.tile(np.sin(theta), (count, 1)), np.zeros_like(chord)))
  else:
    theta = np.arange(segments)*2*pi/segments
    a, b = np.tile(np.cos(theta), (count, 1)), np.tile(np.sin(theta), (count, 1))
  ####
  perimeter = a.shape[1]
  pos = (centers[:, None, :] + (a*r)[:, :, None]*axes[:, None, :] + (b*r)[:, :, None]*binormal)
  cap_offset = .4 if cutaway else 0.
  ends = ids[[0, -1]]
  caps = centers[[0, -1]]-cap_offset*r[[0, -1]]*binormal
  displayed_length_m = float(arc[-1])
  if region is not None and region.last_arc_m > displayed_length_m:
    # A continuously vanishing core ends in a single apex. A ring of
    # coincident vertices there would give degenerate triangles.
    tip = int(np.searchsorted(s.arc_m, region.last_arc_m))
    if s.arc_m[tip] == region.last_arc_m and radius_m[tip] == 0.:
      caps[-1] = s.center_m[tip]
      displayed_length_m = region.last_arc_m
    ####
  ####
  positions = np.vstack((pos.reshape((-1, 3)), caps))
  # Use exactly one at the rim despite trigonometric roundoff.
  radius = np.hypot(a, b)
  radius[:, :len(theta)] = 1.
  values = _scalars(flow, ids, radius, key, radius_m)
  cap_values = _scalars(flow, ends, np.full((2, 1), cap_offset), key, radius_m)
  limits = state_ranges(flow)[key]
  colors = _colors(np.r_[values.ravel(), cap_values.ravel()], key, limits, flow.case.ambient_pressure_Pa)
  start = np.arange((count-1)*perimeter)
  right = start+1-perimeter*((start+1) % perimeter == 0)
  a0, b0 = start[:perimeter], right[:perimeter]
  end = (count-1)*perimeter
  faces = np.vstack((
    np.column_stack((start, right, start+perimeter)),
    np.column_stack((right, right+perimeter, start+perimeter)),
    np.column_stack((np.full(perimeter, len(positions)-2), b0, a0)),
    np.column_stack((np.full(perimeter, len(positions)-1), end+a0, end+b0)),
  ))
  return _binary_mesh(positions, colors, faces, {
    **wind_metadata(flow),
    **({'sonic_inlet': True} if isinstance(flow.case.march, SonicFaceStart) else {}),
    **({'axial_relaxation': 'two-sided'} if isinstance(flow.case.march, TwoSidedStart) else {}),
    **({'pressure_ramp_steps_per_ring': flow.case.march.pressure_ramp_steps_per_ring}
       if isinstance(flow.case.march, RampedStart) else {}),
    **({'mixed_handoff_diameters': flow.case.march.mixed_handoff_diameters}
       if isinstance(flow.case.march, MixedStart) else {}),
    **({'bend_control': vars(flow.bend)} if flow.bend else {}),
    'case_id': flow.case.case_id, 'model': 'full-plume-v1', 'channel': key, 'range': limits,
    'mixing_profile': 'radial' if flow.profile is not None else 'uniform' if flow.core.route != 'free' else 'none',
    'units': 'm', 'frame_id': flow.case.frame_id, 'cutaway': cutaway, 'route': flow.core.route,
    'sampled_preview': True, 'displayed_length_m': displayed_length_m,
    'minimum_exhaust_fraction': minimum_exhaust, 'concentration_region': region.summary() if region else None,
    'free_profile': getattr(flow.case.extent, 'free_profile', 'uniform') if flow.core.route == 'free' else None,
    'stop': flow.stop, 'extent_estimate_m': flow.end_m, 'applicability': 'exploratory', 'production_claim_allowed': False,
  })
####
