"""Extract the LDA penetration markers in S. Bernero's Fig. 3.6 from a local PDF."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import io
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

SOURCE = 'e0dfef1e51a7541570608c13bc25be8c48d39421ab60d0338b197119fac5b7a1'
TARGET = Path(__file__).resolve().parents[1]/'docs/validation/supplements/bernero_counterflow_v1/lda.csv'


def _box(path):
  raw = path.attrib['d']
  if re.search(r'[^MCLZz .0-9-]', raw):
    raise ValueError('Unexpected PDF path command')
  ####
  coords = [float(x) for x in re.findall(r'[-.0-9]+', raw)]
  return min(coords[::2]), min(coords[1::2]), max(coords[::2]), max(coords[1::2])
####


def markers(svg):
  """Take the filled velocity symbols once, preferring the finer first panel."""
  elements = list(ET.parse(svg).iter())
  paths = [p for p in elements if p.get('stroke-width')]
  if len(paths) != 113:
    raise ValueError('Unexpected number of paths in the converted figure')
  ####
  rows = []
  for k in (*range(4, 14), 49, 50, *range(54, 59), *range(60, 65)):
    elem = paths[k]
    left = k <= 13
    x0, y0, x1, y1 = _box(paths[0 if left else 39])
    a, b, c, d = _box(elem)
    cmd = elem.attrib['d']
    geometry = 10 if 'C' in cmd else 5 if cmd.split()[2] == cmd.split()[5] else 2
    # The diamond is stroked over a separate solid fill in page coordinates.
    ink = elements[elements.index(elem)-1] if geometry == 2 else elem
    if (ink.get('fill') != 'rgb(0%, 0%, 0%)' or not 23. < c-a < 40. or not 23. < d-b < 40.
        or geometry != (10 if k <= 9 or k in (49, 50) else 2 if k == 13 or k >= 60 else 5)):
      raise ValueError(f'Unexpected penetration marker at path {k}')
    ####
    ratio = (.5*(a+c)-x0)/(x1-x0)*(6. if left else 30.)
    length = (.5*(b+d)-y0)/(y1-y0)*(15. if left else 80.)
    rows.append(('a' if left else 'b', k, geometry, f'{ratio:.2f}', f'{length:.2f}'))
  ####
  out = io.StringIO()
  writer = csv.writer(out, lineterminator='\n')
  writer.writerow(('panel', 'path', 'diameter_mm', 'jet_over_wind', 'penetration_D'))
  writer.writerows(rows)
  return out.getvalue().encode('ascii')
####


def extract(pdf: Path):
  if sha256(pdf.read_bytes()).hexdigest() != SOURCE:
    raise ValueError('Different Bernero PDF')
  ####
  with tempfile.TemporaryDirectory() as work:
    path = Path(work)/'measurements.svg'
    subprocess.run(['pdftocairo', '-svg', '-f', '53', '-l', '53', str(pdf.resolve()), str(path)], check=True)
    return markers(path)
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('pdf', type=Path)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  payload = extract(args.pdf)
  if args.check:
    if TARGET.read_bytes() != payload:
      parser.error('Stale counterflow measurements')
    ####
  else:
    TARGET.write_bytes(payload)
  ####
####


if __name__ == '__main__':
  main()
####
