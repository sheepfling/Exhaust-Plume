"""Sampled, colored full and cutaway circular sweeps in binary glTF 2.0."""

from __future__ import annotations

import json
from math import pi
from struct import pack

import numpy as np

from exhaust_plume.products.full_regions import PlumeFlow, axis_and_rim, section_frame, state_ranges

CHANNELS = {
  'temperature': 'temperature_K', 'pressure': 'pressure_Pa', 'density': 'density_kgpm3',
  'mach': 'mach', 'speed': 'speed_mps', 'exhaust': 'exhaust_fraction',
}
_PALETTE = np.array([[25, 33, 82], [33, 92, 149], [19, 151, 151], [123, 205, 137], [252, 215, 90], [223, 76, 37]])/255
_PRESSURE = np.array([[26, 56, 129], [51, 141, 189], [211, 237, 234], [248, 164, 69], [173, 43, 28]])/255


def display_indices(flow: PlumeFlow, per_cell: int = 28, tail: int = 100) -> np.ndarray:
  """Keep rims, near-field limits, all shared stations and the maximum width."""
  s = flow.sections
  last = len(s.arc_m)-1
  near = min(len(flow.core.x_m)-1, last)
  ids = {0, last, near, int(np.argmax(s.radius_m))}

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


def _scalars(flow: PlumeFlow, indices: np.ndarray, radial: np.ndarray, key: str) -> np.ndarray:
  """Native ring values at a matrix of local radial fractions."""
  s, core = flow.sections, flow.core.sections
  rim = axis_and_rim(flow)['rim_'+key][indices]
  values = np.broadcast_to(rim[:, None], radial.shape).copy()
  if flow.profile is not None and key != 'pressure_Pa':
    p = flow.profile
    field = getattr(p, 'velocity_mps' if key == 'speed_mps' else key)
    for i in np.flatnonzero(s.layer_mass_flow_kgps[indices] > 0):
      k = indices[i]
      ring = np.searchsorted(p.outer_radius_m[k], radial[i]*s.radius_m[k])
      values[i] = field[k, np.minimum(ring, field.shape[1]-1)]
    ####
  ####
  if core is None:
    return values
  ####
  for i in np.flatnonzero(s.core_radius_m[indices] > 0):
    k = indices[i]
    r = radial[i]*s.radius_m[k]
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
  arrays = [np.asarray(a, dtype=d) for a, d in ((positions, '<f4'), (colors, '<f4'), (triangles.ravel(), '<u4'))]
  if not all(np.isfinite(a).all() for a in arrays):
    raise ValueError('Nonfinite GLB data')
  ####
  payload = b''.join(a.tobytes() for a in arrays)
  views, accessors, offset = [], [], 0
  for i, array in enumerate(arrays):
    views.append({'buffer': 0, 'byteOffset': offset, 'byteLength': array.nbytes, 'target': 34963 if i == 2 else 34962})
    accessors.append({'bufferView': i, 'count': len(array), 'componentType': 5125 if i == 2 else 5126, 'type': 'SCALAR' if i == 2 else 'VEC3'})
    offset += array.nbytes
  ####
  accessors[0].update(min=arrays[0].min(axis=0).tolist(), max=arrays[0].max(axis=0).tolist())
  gltf = {
    'asset': {'version': '2.0', 'generator': 'Radiant Plume'},
    'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0, 'name': metadata['case_id']}],
    'meshes': [{'primitives': [{'attributes': {'POSITION': 0, 'COLOR_0': 1}, 'indices': 2, 'material': 0}], 'extras': metadata}],
    'materials': [{'pbrMetallicRoughness': {'metallicFactor': 0., 'roughnessFactor': .9}, 'doubleSided': True}],
    'accessors': accessors, 'bufferViews': views, 'buffers': [{'byteLength': len(payload)}],
  }
  data = json.dumps(gltf, allow_nan=False, separators=(',', ':')).encode()
  data += b' '*(-len(data) % 4)
  return (pack('<4sII', b'glTF', 2, 28+len(data)+len(payload)) + pack('<I4s', len(data), b'JSON') + data
          + pack('<I4s', len(payload), b'BIN\x00') + payload)
####


def plume_glb(flow: PlumeFlow, *, channel: str = 'temperature', cutaway: bool = False, segments: int = 40) -> bytes:
  """Build one closed swept solid or its closed negative-binormal half."""
  if channel not in CHANNELS or not 8 <= segments <= 512:
    raise ValueError(f'Choose one of {tuple(CHANNELS)} and 8 to 512 ring segments')
  ####
  key = CHANNELS[channel]
  s = flow.sections
  ids = display_indices(flow)
  if len(ids) < 2:
    raise ValueError('Need at least two sections to export a 3D plume')
  ####
  normal, binormal = section_frame(s, flow.case.wind_mps)
  r = s.radius_m[ids, None]
  count = len(ids)
  if cutaway:
    theta = np.linspace(pi, 2*pi, segments//2+1)
    ratio = s.core_radius_m[ids, None]/r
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
  pos = (s.center_m[ids, None, :] + (a*r)[:, :, None]*normal[ids, None, :] + (b*r)[:, :, None]*binormal)
  cap_offset = .4 if cutaway else 0.
  caps = s.center_m[[0, -1]]-cap_offset*s.radius_m[[0, -1], None]*binormal
  positions = np.vstack((pos.reshape((-1, 3)), caps))
  # Use exactly one at the rim despite trigonometric roundoff.
  radius = np.hypot(a, b)
  radius[:, :len(theta)] = 1.
  values = _scalars(flow, ids, radius, key)
  cap_values = _scalars(flow, ids[[0, -1]], np.full((2, 1), cap_offset), key)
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
    'case_id': flow.case.case_id, 'model': 'full-plume-v1', 'channel': key, 'range': limits,
    'mixing_profile': 'radial' if flow.profile is not None else 'uniform' if flow.core.route != 'free' else 'none',
    'units': 'm', 'frame_id': flow.case.frame_id, 'cutaway': cutaway, 'route': flow.core.route,
    'stop': flow.stop, 'extent_estimate_m': flow.end_m, 'applicability': 'exploratory', 'production_claim_allowed': False,
  })
####
