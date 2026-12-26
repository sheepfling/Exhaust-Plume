"""Read the scalar measurements in Su & Mungal, CTR Annual Research Briefs 1999, Figs. 4–5."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from math import log10
from pathlib import Path

import numpy as np

DIR = Path(__file__).resolve().parents[1]/'docs/validation/supplements/su_mungal_crosswind_v1'
PROTOCOL = DIR/'protocol.json'


def _paths(page):
  """Separate the vector strokes and retain dash settings for the two nozzle positions."""
  content = page.get_contents()
  if content is None:
    raise ValueError('Missing PDF page contents')
  ####
  paths, dashed = [], False
  for args, operator in content.operations:
    if operator == b'd':
      dashed = bool(args[0])
    elif operator == b'm':
      paths.append([tuple(map(float, args))])
    elif operator == b'l':
      paths[-1].append(tuple(map(float, args)))
    elif operator == b'S':
      yield [np.asarray(p) for p in paths], dashed
      paths = []
    ####
  ####
####


def _centers(paths):
  """Each + or × marker consists of two intersecting straight strokes."""
  lines = [p for stroke, _ in paths for p in stroke]
  groups: dict[str, list] = {'flush': [], 'projecting': []}
  for a, b in zip(lines[::2], lines[1::2], strict=True):
    if (a.shape != (2, 2) or b.shape != (2, 2)
        or np.max(abs(a.mean(axis=0)-b.mean(axis=0))) > .021):
      raise ValueError('Unpaired marker strokes')
    ####
    aligned = a[0, 0] == a[1, 0]
    if aligned != (b[0, 1] == b[1, 1]):
      raise ValueError('Inconsistent marker type')
    ####
    groups['flush' if aligned else 'projecting'].append(.5*(a.mean(axis=0)+b.mean(axis=0)))
  ####
  return {k: np.array(v) for k, v in groups.items()}
####


def _csv(header, groups):
  stream = StringIO()
  writer = csv.writer(stream, lineterminator='\n')
  writer.writerow(('position', *header))
  for position, rows in groups.items():
    for r in rows:
      writer.writerow((position, *(f'{v:.6f}' for v in r)))
    ####
  ####
  return stream.getvalue()
####


def extract(pdf: Path, protocol):
  """Convert vector graphics to dimensionless measurements only, in source order."""
  if sha256(pdf.read_bytes()).hexdigest() != protocol['source']['pdf_sha256']:
    raise ValueError('Use the specified Stanford CTR 1999 report')
  ####
  from pypdf import PdfReader

  paths = list(_paths(PdfReader(pdf).pages[5]))
  if len(paths) != 48:
    raise ValueError('Unexpected number of strokes')
  ####
  # Figure 4. The opposite corners of the plotting box are (0,0) and (3,3).
  axes = paths[14][0][0]
  trajectory = _centers(paths[15:23])
  for name, points in trajectory.items():
    trajectory[name] = 3*(points-axes.min(axis=0))/np.ptp(axes, axis=0)
  ####
  # Figure 5a. On each axis read the ticks at 0.1 and 1 in PDF points.
  concentrations = _centers(paths[29:34])
  origin = np.array([213.137, 426.719])
  decade = origin-[104.863, 371.650]
  for name, points in concentrations.items():
    data = 10**((points-origin)/decade)
    if np.any(np.diff(data[:, 0]) <= 0):
      raise ValueError('Unordered scalar observations')
    ####
    concentrations[name] = data
  ####
  if ([len(v) for v in trajectory.values()] != [100, 97]
      or [len(v) for v in concentrations.values()] != [63, 60]):
    raise ValueError('Missing trajectory or concentration markers')
  ####
  # Figure 5b. Both axes are logarithmic. The horizontal plot runs
  # from 0.4 to 5. The vertical ticks at 0.1 and 1 span one decade.
  origin = np.array([389.811, 426.898])
  decade = np.array([(507.265-322.931)/log10(5./.4), 426.898-362.460])
  stations = np.array(protocol['width_stations_rd'])
  widths = {}
  for name, start in (('flush', 40), ('projecting', 43)):
    traces = []
    for stroke, dashed in paths[start:start+3]:
      if len(stroke) != 1 or dashed != (name == 'projecting'):
        raise ValueError('Wrong line type for a scalar width')
      ####
      x, y = ((stroke[0]-origin)/decade).T
      q = np.log10(stations)
      if np.any(np.diff(x) <= 0) or x[0] > q[0] or x[-1] < q[-1]:
        raise ValueError('Unsupported width coordinate')
      ####
      traces.append(10**np.interp(q, x, y))
    ####
    minus, plus, full = traces
    # The plotted lines are independently simplified. Retain the
    # published full curve, including where the sum differs slightly.
    if np.max(abs((minus+plus)/full-1)) > .07:
      raise ValueError('The sum of the two partial widths is inconsistent with the plotted total')
    ####
    widths[name] = np.column_stack((stations, minus, plus, full))
  ####
  return {
    'trajectory.csv': _csv(('penetration_rd', 'drift_rd'), trajectory),
    'concentration.csv': _csv(('path_rd', 'tracer_ratio'), concentrations),
    'width.csv': _csv(('path_rd', 'wake_rd', 'outer_rd', 'width_rd'), widths),
  }
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--pdf', type=Path, required=True)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  files = extract(args.pdf, json.loads(PROTOCOL.read_bytes()))
  for name, body in files.items():
    path = DIR/name
    if args.check:
      if path.read_text(encoding='utf-8') != body:
        raise ValueError('Stale scalar observations in '+name)
      ####
    else:
      path.write_text(body, encoding='utf-8')
    ####
    print(name, len(body.splitlines())-1)
  ####
####


if __name__ == '__main__':
  main()
####
