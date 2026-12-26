"""Rectify the measured mass and speed markers in Zaman (1998), figures 4–6 and 8."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path

import numpy as np

DIR = Path(__file__).resolve().parents[1]/'docs/validation/supplements/zaman_round_jets_v1'
PROTOCOL = DIR/'protocol.json'
OBSERVED = DIR/'observations.csv'


def _coordinates(panel, xy):
  """Invert the bilinear scan coordinates, including the shear of the printed axes."""
  a, b, c, d = np.asarray(panel['frame'])
  pt = np.asarray(xy, dtype=float)-a
  mat = np.column_stack((b-a, c-a))
  corner = a-b-c+d
  u, v = np.linalg.solve(mat, pt)
  for _ in range(6):
    u, v = np.linalg.solve(mat, pt-u*v*corner)
  ####
  if not (0 <= u <= 1 and 0 <= v <= 1) or np.linalg.norm(mat @ [u, v]+u*v*corner-pt) > 1.e-8:
    raise ValueError('Marker outside figure '+panel['fig'])
  ####
  x, y = panel['x'], panel['y']
  return x[0]+u*(x[1]-x[0]), y[1]-v*(y[1]-y[0])
####


def _scans(pdf, config):
  if sha256(pdf.read_bytes()).hexdigest() != config['sha256']:
    raise ValueError('Unexpected Zaman report')
  ####
  from pypdf import PdfReader

  scans = {}
  reader = PdfReader(pdf)
  for page, expected in config['raster_sha256'].items():
    raster = np.asarray(reader.pages[int(page)-1].images[0].image, dtype=bool)
    if raster.shape != (3300, 2544) or sha256(raster.tobytes()).hexdigest() != expected:
      raise ValueError('Unexpected raster on page '+page)
    ####
    scans[int(page)] = ~raster
  ####
  return scans
####


def extract(config, pdf: Path | None = None):
  """The registered observations are manually read centers, in native image pixels."""
  scans = _scans(pdf, config) if pdf else {}
  out = StringIO()
  writer = csv.writer(out, lineterminator='\n')
  writer.writerow(('id', 'figure', 'nozzle', 'observable', 'Mach_j', 'x_over_D', 'observed',
                   'Mach_reading_delta', 'distance_reading_delta', 'value_reading_delta', 'pixel_x', 'pixel_y'))
  delta = config['reading_pixels']
  for panel in [config['stations'], *config['slopes']]:
    points = panel['points']
    groups = points.items() if isinstance(points, dict) else [(None, points)]
    i = 0
    for mach, markers in groups:
      for x, y in markers:
        if scans:
          patch = scans[panel['page']][y-14:y+15, x-14:x+15]
          if patch.shape != (29, 29) or patch.sum() < 60:
            raise ValueError(f'Missing source mark in {panel["fig"]} at {x}, {y}')
          ####
        ####
        col, obs = _coordinates(panel, [x, y])
        corners = [_coordinates(panel, [x+a, y+b]) for a in (-delta, delta) for b in (-delta, delta)]
        dx, dy = np.max(np.abs(np.asarray(corners)-[col, obs]), axis=0)
        i += 1
        writer.writerow((f'{panel["fig"]}-{i:02}', panel['fig'], panel['nozzle'], panel['value'],
                         mach or round(col, 5), round(col, 5) if mach else '', round(obs, 7),
                         '' if mach else round(dx, 6), round(dx, 6) if mach else '', round(dy, 7), x, y))
      ####
    ####
  ####
  return out.getvalue()
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--pdf', type=Path, help='Verify the source hash and three original scan images')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  data = extract(json.loads(PROTOCOL.read_bytes()), args.pdf)
  if args.check:
    if data != OBSERVED.read_text(encoding='utf-8'):
      raise ValueError('Stale Zaman readings')
    ####
  else:
    OBSERVED.write_text(data, encoding='utf-8')
  ####
  print('Checked Zaman readings'+(' against the source scans.' if args.pdf else ' from registered pixel positions.'))
####


if __name__ == '__main__':
  main()
####
