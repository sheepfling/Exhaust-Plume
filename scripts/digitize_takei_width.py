"""Measure the area of eight published 20% dye contours from Tsunoda and Takei (2006)."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import pi, sqrt
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from scipy import ndimage

from scripts.coverage_matrix import csv_text

PROTOCOL = '2d62f7b4ee8a7934c91890f765febaca4db0b05ff62b551544d5ee4630d16705'
FOLDER = Path(__file__).resolve().parents[1]/'docs/validation/supplements/takei_width_v1'
TARGET = FOLDER/'readings.csv'


def specification():
  raw = (FOLDER/'protocol.json').read_bytes()
  if sha256(raw).hexdigest() != PROTOCOL:
    raise ValueError('Review changes to the counterflow width test')
  ####
  return json.loads(raw)
####


def _panel(src: Path):
  fmt, size, maximum, raw = src.read_bytes().split(b'\n', 3)
  w, h = map(int, size.split())
  if fmt != b'P6' or maximum != b'255' or len(raw) != 3*w*h:
    raise ValueError('Expected an unscaled RGB panel from pdfimages')
  ####
  return np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)
####


def _calibration(frame, rgb):
  """Independently verify the locations and scale of the two printed axes."""
  left, right, top, bottom = frame['ticks']
  dark = rgb.max(axis=2) < 66
  x, y = int(dark.sum(axis=0).argmax()), int(dark.sum(axis=1).argmax())
  if abs(left-x) > 1. or abs(bottom-y) > 1.:
    raise ValueError('Different plot origin')
  ####
  for ticks, low, high in [(dark[y+4:y+8, :].sum(axis=0), left, right),
                            (dark[:, x-8:x-4].sum(axis=1), top, bottom)]:
    marks = np.flatnonzero(ticks >= 3)
    if not marks.size or any(min(abs(marks-a)) > 1.5 for a in np.linspace(low, high, 5)):
      raise ValueError('Missing printed ticks')
    ####
  ####
  return (round((top+bottom)/2), round((left+right)/2)), (right-left, bottom-top)
####


def _footprint(frame, rgb, center, split, disk):
  """Follow the transition from outer blue to cyan or a warmer interior band."""
  red, green, blue = (rgb-rgb.min(axis=2, keepdims=True)).transpose(2, 0, 1)
  threshold = (frame['outer']*(1.-split)+frame['inner']*split)/255.
  chroma = rgb.max(axis=2)-rgb.min(axis=2)
  # For dark printed lines neither the intensity nor the hue is reliable.
  ink = (chroma > 60) & ((green > threshold*blue) | (red > blue))
  closed = ndimage.binary_closing(ink, structure=disk)
  # JPEG fringes at the margin can form an unrelated closed rectangle.
  # Isolate the main colour region before filling over printed numerals.
  groups, count = ndimage.label(closed)
  if not count:
    raise ValueError('No dye over the contour threshold')
  ####
  label = 1+np.bincount(groups.ravel())[1:].argmax()
  mask = ndimage.binary_fill_holes(groups == label)
  if not mask[center]:
    raise ValueError('The main dye region misses the center')
  ####
  # A crossing at an edge of the photograph cannot establish a closed contour.
  y, x = np.nonzero(mask)
  coloured = chroma > 60
  if (min(x) <= min(np.nonzero(coloured)[1])+2 or max(x) >= max(np.nonzero(coloured)[1])-2
      or min(y) <= min(np.nonzero(coloured)[0])+2 or max(y) >= max(np.nonzero(coloured)[0])-2):
    raise ValueError('Contour touches the measurement window')
  ####
  return mask
####


def diameter(pixels, span, margin=0):
  """Area-equivalent diameter, calibrating the two axes separately."""
  w, h = span
  return 16.*sqrt(pixels/(pi*(w+2*margin)*(h+2*margin)))
####


def read(frame, rgb, spec):
  center, span = _calibration(frame, rgb)
  opts = spec['extraction']
  n, error = opts['edge_pixels'], opts['scale_pixels']
  dy, dx = np.mgrid[-n:n+1, -n:n+1]
  disk = dx**2+dy**2 <= n**2
  masks = [_footprint(frame, rgb, center, v, disk) for v in opts['threshold_fraction']]
  lower = min(diameter(ndimage.binary_erosion(m, structure=disk).sum(), span, error) for m in masks)
  upper = max(diameter(ndimage.binary_dilation(m, structure=disk).sum(), span, -error) for m in masks)
  area = int(masks[1].sum())
  nominal = diameter(area, span)
  if not 0 < lower < nominal < upper < 8:
    raise ValueError('Invalid contour interval')
  ####
  return dict(panel=frame['panel'], jet_over_wind=frame['ratio'], x_D=frame['x_D'],
              observed_zero_D=spec['source']['observed_stagnation_D'][str(frame['ratio'])],
              dye_fraction=spec['level'], labelled=frame['labelled'], at_outlet_hump=frame['x_D'] == 2,
              area_pixels=area, z_pixels_per_D=span[0]/8., y_pixels_per_D=span[1]/8.,
              diameter_D=round(nominal, 4), lower_D=round(lower, 4), upper_D=round(upper, 4))
####


def extract(pdf: Path):
  spec = specification()
  if sha256(pdf.read_bytes()).hexdigest() != spec['source']['pdf_sha256']:
    raise ValueError('Expected the original J-STAGE article')
  ####
  page = str(spec['source']['page'])
  with tempfile.TemporaryDirectory() as folder:
    base = Path(folder)
    subprocess.run(['pdfimages', '-f', page, '-l', page, str(pdf.resolve()), str(base/'panel')], check=True)
    return csv_text([read(frame, _panel(base/f"panel-{frame['image']:03d}.ppm"), spec)
                     for frame in spec['frames']])
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('pdf', type=Path)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  raw = extract(args.pdf)
  if args.check:
    if not TARGET.is_file() or TARGET.read_text(encoding='ascii') != raw:
      parser.error('Stale counterflow widths')
    ####
  else:
    TARGET.write_bytes(raw.encode('ascii'))
  ####
####


if __name__ == '__main__':
  main()
####
