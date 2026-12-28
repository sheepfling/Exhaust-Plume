"""Named, independently closed gas regions in the same nozzle frame.

The core and the hollow shell share their station list, contact vertices
and diagonals. Adjacent cells also share the triangulation of each cap.
Colors on a contact are one-sided. Integrals come from the native flow.
"""

from __future__ import annotations

from base64 import b64encode
from math import pi
from pathlib import Path

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.shock_train.mixed import MixedStart, RampedStart, SonicFaceStart, TwoSidedStart
from exhaust_plume.products._full_mesh import CHANNELS, _binary_parts, _colors, display_indices, wind_metadata
from exhaust_plume.products.full_regions import PlumeFlow, _layer_values, section_frame
from exhaust_plume.products.plume_inventory import PlumeInventory, spatial_inventory


def _join(a, b, reverse=False):
  """Join oriented polylines. Preserve the same diagonals on both sides of a contact."""
  x, y, z, w = a[..., :-1], a[..., 1:], b[..., :-1], b[..., 1:]
  out = np.stack((x, y, z, y, w, z), axis=-1).reshape(-1, 3)
  if reverse:
    out = out[:, ::-1]
  ####
  return out
####


def _topology(centers, axes, binormal, inner, outer, samples, segments, cut):
  """Build arc, radial cut and end faces joined at actual vertices.

  A zero bore collapses the inner circle to a single vertex. When a
  shell starts at zero thickness its two surfaces meet on one circle.
  """
  theta = np.linspace(pi, 2*pi, segments//2+1) if cut else np.arange(segments)*(2*pi/segments)
  cosine, sine = np.cos(theta), np.sin(theta)
  if cut:
    cosine[[0, -1]], sine[[0, -1]] = (-1., 1.), 0.
  ####
  n, m, levels = len(outer), len(theta), samples.shape[1]-1
  blocks, fields = [], []
  offset = 0

  def vertices(k, j, level):
    nonlocal offset
    k, j, level = np.broadcast_arrays(k, j, level)
    r = (inner[k]*(levels-level)+outer[k]*level)/levels
    # The common boundary must be byte-identical in adjacent primitives.
    r = np.where(level == 0, inner[k], np.where(level == levels, outer[k], r))
    direction = cosine[j][..., None]*axes[k]+sine[j][..., None]*binormal
    blocks.append((centers[k]+direction*r[..., None]).reshape(-1, 3))
    fields.append(samples[k, level].ravel())
    offset += k.size
    return np.arange(offset-k.size, offset).reshape(k.shape)
  ####

  stations, angles = np.arange(n)[:, None], np.arange(m)
  wall = vertices(stations, angles, levels)
  bore = vertices(stations, angles, 0)
  collapsed = inner == outer
  wall[outer == 0.] = wall[outer == 0., :1]
  bore[inner == 0.] = bore[inner == 0., :1]
  bore[collapsed] = wall[collapsed]

  def wrap(ring):
    return ring if cut else np.concatenate((ring, ring[..., :1]), axis=-1)
  ####

  faces = [_join(wrap(wall[:-1]), wrap(wall[1:])), _join(wrap(bore[:-1]), wrap(bore[1:]), True)]
  fractions = np.arange(1, levels)
  sides = []
  if cut:
    for j in (0, m-1):
      side = vertices(stations, j, fractions)
      side[collapsed] = wall[collapsed, j, None]
      sides.append(side)
      strip = np.column_stack((bore[:, j], side, wall[:, j]))
      faces.append(_join(strip[:-1], strip[1:], reverse=j != 0))
    ####
  ####
  for i in (0, n-1):
    if collapsed[i]:
      continue
    ####
    if cut:
      cap = vertices(i, angles[1:-1], fractions[:, None])
      cap = np.column_stack((sides[0][i], cap, sides[1][i]))
    else:
      cap = vertices(i, angles, fractions[:, None])
    ####
    cap = wrap(np.vstack((bore[i], cap, wall[i])))
    faces.append(_join(cap[:-1], cap[1:], reverse=i != 0))
  ####
  tri = np.concatenate(faces)
  a, b, c = tri.T
  # The collapsed faces were never triangles. Do not leave unused
  # vertices or split a shared edge at a bore tip or in a cap.
  tri = tri[(a != b) & (a != c) & (b != c)]
  used, remap = np.unique(tri.ravel(), return_inverse=True)
  return np.concatenate(blocks)[used], np.concatenate(fields)[used], remap.reshape(-1, 3)
####


def _sample(flow: PlumeFlow, ids, layer: bool, key: str, levels=16):
  """Sample one side of a ring interface, including the two limiting tips."""
  s, p, core = flow.sections, flow.profile, flow.core.sections
  f = np.linspace(0., 1., levels+1)
  if layer:
    wet = s.layer_mass_flow_kgps[ids] > 0
    owner = np.where(wet, ids, ids[wet][0])
    field = _layer_values(flow, key)[owner]
    if field.shape[1] == 1 or p is None:
      return np.broadcast_to(field, (len(ids), len(f)))
    ####
    a = s.core_radius_m[owner]
    edges = p.outer_radius_m[owner]-a[:, None]
  else:
    if core is None:
      raise ValueError('Missing native core states')
    ####
    wet = s.core_radius_m[ids] > 0
    owner = np.where(wet, ids, ids[wet][-1])
    if key == 'exhaust_fraction':
      return np.ones((len(ids), len(f)))
    ####
    if key == 'speed_mps':
      field = np.hypot(core.axial_velocity_mps[owner], core.radial_velocity_mps[owner])
    else:
      attr = {'pressure_Pa': 'static_pressure_Pa', 'temperature_K': 'static_temperature_K'}.get(key, key)
      field = getattr(core, attr)[owner]
    ####
    edges = core.outer_radius_m[owner]
  ####
  rings = np.stack([np.searchsorted(r, f*r[-1]) for r in edges])
  # All azimuths coincide at a vanishing core. Use the last axial value.
  if not layer:
    rings[~wet] = 0
  ####
  return np.take_along_axis(field, rings, axis=1)
####


def _stations(flow, parts, segments):
  """Sample all boundaries together, retaining tips and every cell interface."""
  s = flow.sections
  keep = display_indices(flow, per_cell=64, tail=241)
  limits = np.searchsorted(s.arc_m, [p[k] for p in parts for k in ('start_m', 'end_m')])
  widest = [a+int(np.argmax(s.core_radius_m[a:b+1])) for a, b in limits.reshape(-1, 2)]
  ids = np.unique(np.r_[keep, limits, np.array(widest, dtype=int)])
  # End the core at the native center vertex. Do not insert a ring
  # so small that separate corners coincide in single-precision GLB.
  span = np.maximum(s.radius_m[ids], np.linalg.norm(s.center_m[ids], axis=1))
  tiny = np.finfo(np.float32).eps*span*max(32, segments)
  bore = s.core_radius_m[ids]
  gap = s.radius_m[ids]-bore
  skip = ((bore > 0.) & (bore < tiny)) | ((gap > 0.) & (gap < tiny))
  return ids[~skip | np.isin(ids, limits)]
####


def _measure(pos, faces):
  """Check the encoded triangles, including loss of precision in narrow rings."""
  points = pos.astype('<f4').astype(float)
  points -= points[0]
  volume = 0.
  for i in range(0, len(faces), 65536):
    a, b, c = points[faces[i:i+65536]].transpose(1, 0, 2)
    normal = np.cross(b-a, c-a)
    if np.any(np.all(normal == 0., axis=1)):
      raise ValueError('Region too thin for separate float32 GLB vertices')
    ####
    volume += float(np.sum(a*normal))/6
  ####
  if not np.isfinite(volume) or volume <= 0:
    raise ValueError('Invalid or inverted gas region')
  ####
  return volume
####


def parts_glb(flow: PlumeFlow, *, channel: str = 'temperature', segments: int = 40, cutaway: bool = False,
              inventory: PlumeInventory | None = None) -> bytes:
  """Closed mixing layer and separate pure-core cells, with native measurements."""
  if channel not in CHANNELS or not 8 <= segments <= 512:
    raise ValueError('Choose a supported scalar and 8 to 512 ring segments')
  ####
  if len(flow.sections.arc_m) < 2:
    raise ValueError('Need at least two sections to export gas regions')
  ####
  if inventory is None:
    inventory = spatial_inventory(flow)
  ####
  total = inventory.regions[0]
  key = CHANNELS[channel]
  limits = total['fields'][key][::2]
  s = flow.sections
  names = {'layer': 'Mixing layer', 'core': 'Unmixed core', 'remainder': 'Unfinished core interval'}
  requested = ('cell', 'layer', 'remainder') if flow.completed_cells else ('core', 'layer')
  parts = [p for p in inventory.regions if p['part'] in requested]
  parts.sort(key=lambda p: (p['part'] == 'layer', p['start_m']))
  for field in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
    if not np.isclose(sum(p[field] for p in parts), total[field], rtol=1.e-9, atol=0.):
      raise ValueError('The named parts do not cover the retained field')
    ####
  ####
  normal, binormal = section_frame(s, flow.case.wind_mps)
  sampled = _stations(flow, parts, segments)
  info = {
    **wind_metadata(flow),
    **({'sonic_inlet': True} if isinstance(flow.case.march, SonicFaceStart) else {}),
    **({'axial_relaxation': 'two-sided'} if isinstance(flow.case.march, TwoSidedStart) else {}),
    **({'pressure_ramp_steps_per_ring': flow.case.march.pressure_ramp_steps_per_ring}
       if isinstance(flow.case.march, RampedStart) else {}),
    **({'mixed_handoff_diameters': flow.case.march.mixed_handoff_diameters}
       if isinstance(flow.case.march, MixedStart) else {}),
    'case_id': flow.case.case_id, 'source_digest_sha256': canonical_digest(flow.case),
    'units': 'm', 'frame_id': flow.case.frame_id, 'model': 'full-plume-v1', 'route': flow.core.route, 'stop': flow.stop,
    'channel': key, 'range': limits, 'cutaway': cutaway, 'sampled_preview': True,
    'displayed_fraction': .5 if cutaway else 1., 'inventory_scope': 'full-circumference',
    'production_claim_allowed': False, 'applicability': 'exploratory',
  }

  def pieces():
    for part in parts:
      layer = part['part'] == 'layer'
      name = f"Core cell {part['cell']:02d}" if part['part'] == 'cell' else names[part['part']]
      ids = sampled[(s.arc_m[sampled] >= part['start_m']) & (s.arc_m[sampled] <= part['end_m'])]
      if len(ids) < 2:
        raise ValueError('Need two stations per occupied region')
      ####
      inner = s.core_radius_m[ids] if layer else np.zeros(len(ids))
      outer = s.radius_m[ids] if layer else s.core_radius_m[ids]
      samples = _sample(flow, ids, layer, key)
      pos, scalar, tri = _topology(s.center_m[ids], normal[ids], binormal, inner, outer, samples, segments, cutaway)
      colors = _colors(scalar, key, limits, flow.case.ambient_pressure_Pa)
      volume = _measure(pos, tri)
      yield name, pos, colors, tri, {**info, **part, 'mesh_volume_m3': volume}
    ####
  ####
  return _binary_parts(pieces(), scene={
    **info, 'region_count': len(parts), 'retained': total, 'wind_mps': flow.case.wind_mps,
    'ambient_pressure_Pa': flow.case.ambient_pressure_Pa, 'exit_diameter_m': flow.core.source.diameter_m,
    'core': next((p for p in inventory.regions if p['part'] == 'core'), None),
    'shock_end_m': flow.shock_end_m, 'plume_end_m': flow.end_m, 'completed_cells': flow.completed_cells,
    'conditional_bend': flow.bend is not None, 'sonic_start': getattr(flow.case.march, 'sonic_log_density_drop', None),
    'wind_coupled': bool(flow.case.wind_speed and flow.core.route != 'free'),
  })
####


def parts_preview(whole: Path, cutaway: Path) -> str:
  """Self-contained inspector of the two exact binary glTF payloads."""
  marker = '/* REGION_SOLIDS */'
  template = Path(__file__).with_name('plume_parts.html').read_text(encoding='utf-8')
  if template.count(marker) != 1:
    raise ValueError('Expected a single region solids marker')
  ####
  if whole.name == 'visual_still_parts.glb':
    template = template.replace('href="visual_full.html"', 'href="visual_still.html"')
    template = template.replace("'visual_full_parts'", "'visual_still_parts'")
  ####
  blobs = [b64encode(path.read_bytes()).decode('ascii') for path in (whole, cutaway)]
  return template.replace(marker, '["'+'","'.join(blobs)+'"]')
####
