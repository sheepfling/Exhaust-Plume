"""Sample all the nested plume surfaces on one set of normal sections.

Different chords through independently sampled contours can intersect even
when all native radii are ordered. Preserve each cell face and concentration
tip, then refine the same sections for every surface. All distances used by
the product still come from the full solver.
"""

from __future__ import annotations

from base64 import b64decode, b64encode
from dataclasses import replace
from pathlib import Path

import numpy as np

from exhaust_plume.models.plume.full_plume import SweepOverlapError, _sweep_check
from exhaust_plume.products.plume_concentration import CONCENTRATIONS

SURFACES = ('core', *(str(c) for c in CONCENTRATIONS), 'all')
TOLERANCE = .0015


def with_section_geometry(template):
  """Use the same decoder and tilted disks in the comparison and full views."""
  marker = '/* SECTION_GEOMETRY */'
  if template.count(marker) != 1:
    raise ValueError('Expected one section geometry marker')
  ####
  template = template.replace(marker, Path(__file__).with_suffix('.js').read_text(encoding='utf-8').rstrip())
  solids = '/* SECTION_SOLIDS */'
  if template.count(solids) != 1:
    raise ValueError('Expected one section solids marker')
  ####
  if '/* COORDINATES */' in template:
    for marker, ext in [('/* COORDINATES */', '.js'), ('/* COORDINATE_STYLES */', '.css')]:
      if template.count(marker) != 1:
        raise ValueError('Expected one set of plume coordinate controls')
      ####
      script = Path(__file__).with_name('coverage_bounds'+ext)
      template = template.replace(marker, script.read_text(encoding='utf-8').rstrip())
    ####
  ####
  paired = '/* PAIRED_PARTS */'
  if paired in template:
    template = template.replace(paired, Path(__file__).with_name('coverage_paired_parts.js').read_text(encoding='utf-8').rstrip())
  ####
  return template.replace(solids, Path(__file__).with_name('coverage_solids.js').read_text(encoding='utf-8').rstrip())
####


def _pack(values):
  """Losslessly pack binary32 bit patterns, without rounding any coordinate again.

  Most differences along a column fit in three signed bytes. Reserve the
  most negative value as an escape. The complete signed differences for
  these jumps follow the three-byte stream, in order of appearance.
  """
  words = np.asarray(values, dtype='<f4').view('<u4')
  delta = np.diff(words, prepend=np.uint32(0)).astype('<u4').view('<i4')
  wide = (delta <= -2**23) | (delta >= 2**23)
  extra = delta[wide].tobytes()
  delta[wide] = -2**23
  return delta.view('u1').reshape(-1, 4)[:, :3].tobytes()+extra
####


def _unpack(blob, size):
  if len(blob) < 3*size:
    raise ValueError('Truncated section differences')
  ####
  raw = np.zeros((size, 4), dtype='u1')
  raw[:, 1:] = np.frombuffer(blob, dtype='u1', count=3*size).reshape(-1, 3)
  delta = raw.view('<i4').ravel() >> 8
  wide = delta == -2**23
  if len(blob) != 3*size+4*int(wide.sum()):
    raise ValueError('Invalid length of section differences')
  ####
  delta[wide] = np.frombuffer(blob, dtype='<i4', offset=3*size)
  return np.cumsum(delta, dtype=np.uint32).astype('<u4', copy=False).view('<f4')
####


def _compact_words(values):
  """Encode second differences of the original binary32 words, preserving every bit.

  Zigzag maps small changes of either sign to small unsigned integers.
  Each 16-bit prefix carries a literal below 0xc000, the high bits of
  a longer value, or 0xffff for a full 32-bit word. The low bytes of
  longer values and the full words follow the prefixes in separate runs.
  """
  words = np.asarray(values, dtype='<f4').view('<u4')
  d = np.diff(words, n=2, prepend=np.zeros(2, dtype='<u4')).astype('<u4', copy=False).view('<i4')
  codes = ((d << 1) ^ (d >> 31)).astype('<u4', copy=False)
  wide = codes >= 0x3fff00
  longer = (codes >= 0xc000) & ~wide
  prefix = codes.astype('<u2')
  prefix[longer] = 0xc000+(codes[longer] >> 8)
  prefix[wide] = 0xffff
  return prefix.tobytes()+codes[longer].astype('u1').tobytes()+codes[wide].tobytes()
####


def _expand_words(blob, size):
  if len(blob) < 2*size:
    raise ValueError('Truncated section prefixes')
  ####
  codes = np.frombuffer(blob, dtype='<u2', count=size).astype('<u4')
  wide = codes == 0xffff
  longer = (codes >= 0xc000) & ~wide
  n = int(longer.sum())
  if len(blob) != 2*size+n+4*int(wide.sum()):
    raise ValueError('Invalid length of compact sections')
  ####
  low = np.frombuffer(blob, dtype='u1', offset=2*size, count=n)
  codes[longer] = ((codes[longer]-0xc000) << 8) | low
  codes[wide] = np.frombuffer(blob, dtype='<u4', offset=2*size+n)
  if np.any(codes[longer] < 0xc000) or np.any(codes[wide] < 0x3fff00):
    raise ValueError('Invalid compact section prefix')
  ####
  diff = (codes >> 1) ^ -(codes & 1)
  return diff.cumsum(dtype=np.uint32).cumsum(dtype=np.uint32).astype('<u4', copy=False).view('<f4')
####


def compact_sections(encoded):
  """Shorten a large atlas record without resampling or changing a shared rim."""
  count, spans, text = encoded
  if text.startswith(('~', '!')):
    return encoded
  ####
  size = sum(spans[1::2])-sum(spans[::2])
  data = _unpack(b64decode(text, validate=True), size)
  compact = _compact_words(data)
  if _expand_words(compact, size).tobytes() != data.tobytes():
    raise ValueError('Changed coordinates in compact plume')
  ####
  short = '~'+b64encode(compact).decode('ascii')
  return [count, spans, short] if len(short) < len(text) else encoded
####


def _encode(rows, *, precise=False):
  """Column major floats. Omit straight zeros and identical arcs of adjacent radii."""
  spans, contents = [], []
  for i, column in enumerate(rows.T):
    different = np.flatnonzero(column != (rows[:, i-1] if i > 3 else 0.))
    start = int(different[0]) if different.size else 0
    stop = int(different[-1])+1 if different.size else 0
    spans.extend((start, stop))
    contents.append(column[start:stop])
  ####
  if precise:
    raw = np.concatenate(contents).astype('<f8', copy=False).tobytes()
    return [len(rows), spans, '!'+b64encode(raw).decode('ascii')]
  ####
  blob = _pack(np.concatenate(contents))
  return [len(rows), spans, b64encode(blob).decode('ascii')]
####


def decode_sections(encoded):
  """Read the same centers, tangent angles and six radii as the offline viewer."""
  count, spans, text = encoded
  if count < 2 or len(spans) != 2*(3+len(SURFACES)):
    raise ValueError('Invalid section data')
  ####
  size = 0
  for start, stop in zip(spans[::2], spans[1::2], strict=True):
    if not 0 <= start <= stop <= count:
      raise ValueError('Invalid section span')
    ####
    size += stop-start
  ####
  if text.startswith('!'):
    data = np.frombuffer(b64decode(text[1:], validate=True), dtype='<f8')
    if len(data) != size:
      raise ValueError('Incorrect double precision section length')
    ####
  elif text.startswith('~'):
    data = _expand_words(b64decode(text[1:], validate=True), size)
  else:
    data = _unpack(b64decode(text, validate=True), size)
  ####
  rows = np.zeros((count, 3+len(SURFACES)))
  used = 0
  for i in range(rows.shape[1]):
    start, stop = spans[2*i:2*i+2]
    if i > 3:
      rows[:, i] = rows[:, i-1]
    ####
    rows[start:stop, i] = data[used:used+stop-start]
    used += stop-start
  ####
  if used != len(data) or not np.all(np.isfinite(data)) or np.any(np.diff(rows[:, 3:], axis=1) < 0.) or np.any(rows[:, 3] < 0.):
    raise ValueError('Corrupt section data or intersecting radii')
  ####
  return rows
####


def _rims(center, tangent, radii):
  pairs = np.empty((*radii.shape, 4))
  pairs[:, :, 0] = center[:, 0, None]-tangent[:, 1, None]*radii
  pairs[:, :, 1] = center[:, 1, None]+tangent[:, 0, None]*radii
  pairs[:, :, 2] = center[:, 0, None]+tangent[:, 1, None]*radii
  pairs[:, :, 3] = center[:, 1, None]-tangent[:, 0, None]*radii
  return pairs
####


def _errors(diff):
  return np.maximum(diff[:, :, 0]**2+diff[:, :, 1]**2, diff[:, :, 2]**2+diff[:, :, 3]**2)
####


def _select(arc, points, widths, keep, cells):
  """Bound both rims in the bending plane, relative to each region's own width."""
  edges = sorted(keep)
  stack = list(zip(edges, edges[1:]))
  stops = np.array([last for _, last, _ in cells])
  scales = np.array([width for _, _, width in cells]+[widths[0]])
  weights = widths**2
  while stack:
    i, j = stack.pop()
    if j <= i+1:
      continue
    ####
    weights[0] = scales[np.searchsorted(stops, j)]**2
    t = (arc[i+1:j]-arc[i])/(arc[j]-arc[i])
    linear = points[i]+t[:, None, None]*(points[j]-points[i])
    deviation = np.max(_errors(points[i+1:j]-linear)/weights, axis=1)
    k = int(deviation.argmax())
    if deviation[k] > TOLERANCE**2:
      split = i+1+k
      keep.add(split)
      stack.extend(((i, split), (split, j)))
    ####
  ####
  return np.array(sorted(keep))
####


def _openings(outer, inner):
  """Closed ranges of each positive-thickness annulus, including the bounding contact rims."""
  wet = np.flatnonzero(outer > inner)
  if not len(wet):
    return []
  ####
  breaks = np.flatnonzero(np.diff(wet) > 1)
  first = wet[np.r_[0, breaks+1]]
  last = wet[np.r_[breaks, len(wet)-1]]
  return [(max(0, int(a)-1), min(len(outer)-1, int(b)+1)) for a, b in zip(first, last, strict=True)]
####


def _shells(radii):
  # Five concentration bands use four adjacent interfaces and the axis.
  # The mixing layer has a different inner boundary at the pure core.
  for j in range(2, len(SURFACES)):
    yield radii[:, j], radii[:, j-1]
  ####
  yield radii[:, -1], radii[:, 0]
####


def _support(radii, intervals):
  """Keep every start, maximum and end, including the common inlet to each shell."""
  keep = {0, len(radii)-1, *radii.argmax(axis=0)}
  ends = {}
  for j, name in enumerate(SURFACES):
    radius = radii[:, j]
    occupied = np.flatnonzero(radius > 0.)
    if not occupied.size:
      continue
    ####
    if occupied[0] or np.any(np.diff(occupied) != 1):
      raise ValueError('Expected a connected disk from the nozzle for '+name)
    ####
    end = min(int(occupied[-1])+1, len(radius)-1)
    ends[name] = (j, end)
    keep.add(end)
    if j:
      # Prevent a gap between two originally coincident surfaces at the lip.
      wet = np.flatnonzero(radius > radii[:, j-1])
      if wet.size:
        keep.add(max(0, int(wet[0])-1))
        keep.add(int(wet[radius[wet].argmax()]))
      ####
    ####
  ####
  for outer, inner in _shells(radii):
    spans = _openings(outer, inner)
    if len(spans) > 1:
      # A thin layer can close during a compression and reopen farther
      # downstream. Keep both contacts and a nonzero width on every piece.
      for a, b in spans:
        peak = a+int(np.argmax(outer[a:b+1]-inner[a:b+1]))
        keep.update((a, b, peak))
      ####
    ####
  ####
  cells = []
  for a, b in intervals:
    peak = a+int(radii[a:b+1, 0].argmax())
    width = 2.*radii[peak, 0]
    if width <= 0. or not a < b or a != (cells[-1][1] if cells else 0):
      raise ValueError('Incomplete pressure cell')
    ####
    keep.update((a, b, peak))
    cells.append((a, b, width))
  ####
  return keep, ends, cells
####


def _sample_sweep(s, radii, points, widths, keep, cells, *, precise=False):
  """Restore native sections if a shortcut through a turn loses the disk separation guarantee."""
  while True:
    picked = _select(s.arc_m, points, widths, keep, cells)
    angle = np.arctan2(s.tangent[picked, 1], s.tangent[picked, 0])
    rows = np.column_stack((s.center_m[picked, :2], angle, radii[picked]))
    encoded = _encode(rows, precise=True) if precise else _encode(rows.astype('<f4'))
    data = decode_sections(encoded)
    zero = np.zeros(len(data))
    origin = np.column_stack((data[:, :2], zero))
    axis = np.column_stack((np.cos(data[:, 2]), np.sin(data[:, 2]), zero))
    shared = {key: values[picked] for key, values in vars(s).items()}
    shared.update(center_m=origin, tangent=axis, core_radius_m=data[:, 3], radius_m=data[:, -1])
    try:
      _sweep_check(replace(s, **shared))
    except SweepOverlapError:
      # Nonadjacent disks also matter. Bisect every remaining shortcut,
      # retaining all previous landmarks on all surfaces. If even the
      # quantized native sweep fails, never publish the preview.
      if len(picked) == len(radii):
        raise
      ####
      keep.update((picked[:-1]+picked[1:])//2)
      continue
    ####
    return picked, encoded, data, _rims(origin, axis, data[:, 3:])
  ####
####


def _rim_distances(arc, points, picked, rims):
  """Compare each native rim to the interpolation of its two decoded neighbours."""
  upper = np.clip(np.searchsorted(picked, np.arange(len(arc))), 1, len(picked)-1)
  i, j = picked[upper-1], picked[upper]
  t = (arc-arc[i])/(arc[j]-arc[i])
  model = rims[upper-1]+t[:, None, None]*(rims[upper]-rims[upper-1])
  return np.sqrt(_errors(points-model))
####


def _same_support(radii, picked, data):
  """Every stored annulus must start and stop on its original contact disks."""
  for (out, inner), (coarse, bore) in zip(_shells(radii), _shells(data[:, 3:]), strict=True):
    contacts = [(picked[a], picked[b]) for a, b in _openings(coarse, bore)]
    if contacts != _openings(out, inner):
      return False
    ####
  ####
  return True
####


def sample_sections(flow, cuts, *, strict_rims=False, retain=()):
  """Validate the compressed sweep and measure the actual error after float conversion."""
  s = flow.sections
  if np.any(s.center_m[:, 2] != 0.) or np.any(s.tangent[:, 2] != 0.):
    raise ValueError('The gas study expects planar sweeps')
  ####
  if tuple(c.mass_fraction for c in cuts) != CONCENTRATIONS:
    raise ValueError('Expected four nested concentration surfaces')
  ####
  for cut in cuts:
    mid = .5*(cut.radius_m[:-1]+cut.radius_m[1:])
    if not (np.array_equal(mid, cut.upstream_mid_radius_m) and np.array_equal(mid, cut.downstream_mid_radius_m)):
      raise ValueError('A single shared station set requires concentration-aligned rings')
    ####
  ####
  radii = np.column_stack((s.core_radius_m, *(r.radius_m for r in cuts), s.radius_m))
  if np.any(np.diff(radii, axis=1) < 0.):
    raise ValueError('Unordered native gas radii')
  ####
  arc, center, tangent = s.arc_m, s.center_m, s.tangent
  intervals = [(c.start_station, c.end_station) for c in flow.core.cells[:flow.completed_cells]]
  keep, ends, cells = _support(radii, intervals)
  keep.update(retain)
  widths = 2*radii.max(axis=0)
  widths[widths == 0.] = np.inf
  points = _rims(center, tangent, radii)
  limit = TOLERANCE if strict_rims else 1.1*TOLERANCE
  # Keep the final pair of nearly touching tilted planes in double
  # precision. Rounding their positions can reverse the separation.
  precise = flow.stop == 'counterflow-section-limit'
  while True:
    picked, encoded, data, rims = _sample_sweep(s, radii, points, widths, keep, cells, precise=precise)
    # Measure the decoded sweep. Float32 rounding can tip a nearly exact
    # shortcut over its limit, especially far along a curved centreline.
    distance = _rim_distances(arc, points, picked, rims)
    missed = np.any(distance > limit*widths, axis=1)
    for a, b, width in cells:
      missed[a:b+1] |= distance[a:b+1, 0] > limit*width
    ####
    if not missed.any():
      if _same_support(radii, picked, data):
        break
      ####
      if precise:
        raise ValueError('A sampled band changed its support at '+flow.case.case_id)
      ####
      # Two distinct radii at a nearly closed band can round to the same
      # float even when both rim errors pass. Recheck all shared surfaces
      # in double precision before accepting any contact or cell boundary.
      precise = True
      continue
    ####
    if np.any(missed[picked]):
      if precise:
        raise ValueError('Insufficient preview precision for '+flow.case.case_id)
      ####
      # A long, narrow following jet can lose more than one rim tolerance
      # in the axial coordinate alone. Refining the station set cannot help.
      precise = True
      continue
    ####
    keep.update(np.flatnonzero(missed))
  ####
  maximum = float(np.max(distance.max(axis=0)/widths))
  offsets = {index: slot for slot, index in enumerate(picked)}
  outlines = {key: [j, 0, offsets[k]] for key, (j, k) in ends.items() if key == 'all' or flow.end_m is not None
              or flow.case.wind_mps[0] < 0.}
  traces = []
  for a, b, width in cells:
    error = float(np.max(distance[a:b+1, 0])/width)
    traces.append(([0, offsets[a], offsets[b]], error))
  ####
  return encoded, outlines, traces, maximum
####
