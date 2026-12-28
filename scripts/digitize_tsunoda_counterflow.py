"""Recover Tsunoda's two mean centerline profiles from the published J-STAGE PDF."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from scripts.coverage_matrix import csv_text

SOURCE = 'd4c15d77602be9012f0a42c8e0b1489b377fc3e2b303ee536197b0bebeee0500'
PROTOCOL = '1db39ec676ebb2fe15386f54e5f15d6758c64b089619a49e72bf445ecf45e1c6'
FOLDER = Path(__file__).resolve().parents[1]/'docs/validation/supplements/tsunoda_counterflow_v1'
TARGET = FOLDER/'readings.csv'
PANELS = {
  3: ('velocity', 294, 12, (23, 57, 91, 165, 227), (115.91, 188.50, 266.89, 75.27)),
  5: ('concentration', 612, 8, (20, 57, 86, 146, 213), (90.11, 683.91, 198.98, 593.19)),
}


def specification():
  raw = (FOLDER/'protocol.json').read_bytes()
  if sha256(raw).hexdigest() != PROTOCOL:
    raise ValueError('Review changed counter-jet profile comparison')
  ####
  return json.loads(raw)
####


def _numbers(text):
  return [float(s) for s in re.findall(r'-?\d+\.?\d*(?:e[+-]?\d+)?', text)]
####


def _geometry(node, commands):
  shape = node.attrib['d']
  if (''.join(re.findall('[a-zA-Z]', shape)) != commands or node.get('fill') != 'none'
      or node.get('stroke') != 'rgb(0%, 0%, 0%)'):
    raise ValueError('Unexpected shape or color in plotted series')
  ####
  coords = _numbers(shape)
  a, b, c, d, e, f = _numbers(node.attrib['transform'])
  if (a, b, c, d) != (1., 0., 0., -1.):
    raise ValueError('Unexpected marker transform')
  ####
  # Circles have four cubic segments with axis-aligned extreme points.
  # The triangles close the path and repeat their starting vertex.
  x = [u+e for u in coords[::2]]
  y = [f-v for v in coords[1::2]]
  return x, y
####


def markers(svg: Path, page: int, spec: dict):
  signal, count, vertical, starts, expected = PANELS[page]
  paths = [p for p in ET.parse(svg).iter() if p.get('stroke-width')]
  if len(paths) != count:
    raise ValueError('Unexpected number of strokes on PDF page '+str(page))
  ####
  x, _ = _geometry(paths[0], 'ML')
  _, y = _geometry(paths[vertical], 'ML')
  left, bottom, right, top = min(x), max(y), max(x), min(y)
  if any(abs(t-s) > .01 for t, s in zip((left, bottom, right, top), expected, strict=True)):
    raise ValueError('Check the scale and origin of the profile axes')
  ####
  sx = (20. if page == 3 else 1.2)/(right-left)
  sy = (9. if page == 3 else 1.)/(bottom-top)
  rows = []
  for series, (ratio, length, symbol) in enumerate(zip(
      spec['speed_ratios'], spec['observed_zero_D'], ('MCCCC', 'MLLZM', 'MLLLZM', 'MLLZM'), strict=True,
  )):
    last = 0.
    for index in range(starts[series], starts[series+1]):
      x, y = _geometry(paths[index], symbol)
      if (paths[index].get('stroke-width') != paths[0].get('stroke-width')
          or not (1.8 < max(x)-min(x) < 4.5 and 1.8 < max(y)-min(y) < 4.5)):
        raise ValueError('Unexpected symbol dimensions')
      ####
      cx, cy = .5*(max(x)+min(x)), .5*(max(y)+min(y))
      if symbol == 'MLLZM':
        if (y[0] < y[1]) != (series == 1):
          raise ValueError('Reversed triangle')
        ####
        cy = sum(y[:3])/3.
      ####
      abscissa = (cx-left)*sx
      ordinate = (bottom-cy)*sy - (1. if page == 3 else 0.)
      # Enclose the whole symbol, the printed length rounding (0.1 D)
      # and the last reported decimal of each recovered coordinate.
      dx = max(abs(v-cx) for v in x)*sx+.0001
      dy = max(abs(v-cy) for v in y)*sy+.0001
      distance = abscissa if page == 3 else abscissa*length
      allowance = dx if page == 3 else dx*length+.05*(abscissa+dx)
      if not (last < distance and (page == 3 or -.03 <= ordinate <= 1.03)):
        raise ValueError('Nonmonotone stations or invalid concentration')
      ####
      last = distance
      rows.append(dict(signal=signal, page=page, stroke=index, jet_over_wind=ratio, observed_zero_D=length,
                       plotted_x=f'{abscissa:.4f}', x_D=f'{distance:.4f}', observed=f'{ordinate:.4f}',
                       x_allowance_D=f'{allowance:.4f}', y_allowance=f'{dy:.4f}'))
    ####
  ####
  return rows
####


def extract(pdf: Path):
  if sha256(pdf.read_bytes()).hexdigest() != SOURCE:
    raise ValueError('Expected the 2011 Tsunoda article in J-STAGE')
  ####
  spec = specification()
  rows = []
  with tempfile.TemporaryDirectory() as temp:
    for page in PANELS:
      out = Path(temp)/f'page-{page}.svg'
      subprocess.run(['pdftocairo', '-svg', '-f', str(page), '-l', str(page), str(pdf.resolve()), str(out)],
                     check=True)
      rows.extend(markers(out, page, spec))
    ####
  ####
  return csv_text(rows)
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('pdf', type=Path)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  raw = extract(args.pdf)
  if args.check:
    if not TARGET.is_file() or TARGET.read_text(encoding='ascii') != raw:
      parser.error('Stale measurements')
    ####
  else:
    TARGET.write_bytes(raw.encode('ascii'))
  ####
####


if __name__ == '__main__':
  main()
####
