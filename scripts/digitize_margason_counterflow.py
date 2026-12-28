"""Measure the spray photographs and seven wake penetration symbols of NASA TN D-4919."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import io
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from scipy.ndimage import label, map_coordinates, median_filter

SOURCE = 'b09a90b0fd6a679fe7cc3320ec792e0a35029b60c718cbccd55dd3d430b80343'
TARGET = Path(__file__).resolve().parents[1]/'docs/validation/supplements/margason_counterflow_v1/wake.csv'
# Approximate centers read at native resolution, after rotating the scan clockwise.
SEEDS = ((928, 433), (1087, 837), (1177, 1159), (1523, 1347), (1793, 1481), (2079, 1670), (2522, 1840))


def _edge(image, across, lo, hi):
  """Fit a border on strips away from corners. Grid crossings are outliers."""
  where = np.arange(lo, hi)
  offsets = np.arange(across-14, across+15)
  pieces = image[lo:hi, offsets].astype(float)
  weights = pieces.sum(axis=1)
  keep = (weights >= 2) & (weights <= 10)
  if keep.mean() < .70:
    raise ValueError('Too little ink on the survey border')
  ####
  centers = pieces[keep]@offsets/weights[keep]
  return np.poly1d(np.polyfit(where[keep], centers, 1))
####


def _marker(image, x, y):
  """Refine each center on a narrow annulus. Suppress crossings and center dots."""
  row, col = np.nonzero(image[y-31:y+32, x-31:x+32])
  u, v = col-31., row-31.
  cx, cy, radius = 0., 0., 20.
  for window in (7., 5., 4., 3.5, 3.5, 3.5):
    dx, dy = u-cx, v-cy
    r = np.hypot(dx, dy)
    keep = np.abs(r-radius) <= window
    if keep.sum() < 240:
      raise ValueError('Missing ink around wake symbol')
    ####
    a = np.column_stack((dx[keep]/r[keep], dy[keep]/r[keep], np.ones(keep.sum())))
    shift = np.linalg.lstsq(a, r[keep]-radius, rcond=None)[0]
    cx, cy, radius = cx+shift[0], cy+shift[1], radius+shift[2]
  ####
  radius_error = np.abs(np.hypot(u-cx, v-cy)-radius)
  theta = np.arctan2(v-cy, u-cx)
  coverage = np.histogram(theta[radius_error < 3.], bins=48, range=(-np.pi, np.pi))[0]
  if min(coverage) == 0 or not 18. < radius < 23. or max(abs(cx), abs(cy)) > 5.:
    raise ValueError(f'Unreliable wake symbol at {x}, {y}')
  ####
  return x+cx, y+cy, radius
####


def markers(raw: bytes):
  """Measure effective velocity ratio horizontally and upstream distance vertically."""
  header = b'P4\n2544 3300\n'
  if not raw.startswith(header) or len(raw)-len(header) != 2544*3300//8:
    raise ValueError('Unexpected bitonal NASA figure')
  ####
  pixels = np.unpackbits(np.frombuffer(raw[len(header):], dtype=np.uint8)).reshape(3300, 2544)
  image = np.rot90(pixels, -1)
  left, right = (_edge(image, x, 360, 1850) for x in (741, 2950))
  top, bottom = (_edge(image.T, y, 790, 2910) for y in (330, 1882))
  out = io.StringIO()
  table = csv.writer(out, lineterminator='\n')
  table.writerow(('mark', 'pixel_x', 'pixel_y', 'radius_px', 'effective_ratio', 'visible_advance_D'))
  for k, seed in enumerate(SEEDS, 1):
    x, y, radius = _marker(image, *seed)
    ratio = (x-left(y))/(right(y)-left(y))
    length = 35.*(bottom(x)-y)/(bottom(x)-top(x))
    table.writerow((k, f'{x:.2f}', f'{y:.2f}', f'{radius:.2f}', f'{ratio:.4f}', f'{length:.2f}'))
  ####
  return out.getvalue().encode('ascii')
####


def extract(pdf: Path):
  if sha256(pdf.read_bytes()).hexdigest() != SOURCE:
    raise ValueError('Different NASA TN D-4919 PDF')
  ####
  with tempfile.TemporaryDirectory() as folder:
    prefix = Path(folder)/'fig17'
    subprocess.run(['pdfimages', '-f', '38', '-l', '38', str(pdf.resolve()), str(prefix)], check=True)
    return markers((Path(folder)/'fig17-000.pbm').read_bytes())
  ####
####


# Panels use coordinates in a 1160-pixel-wide page. The origin is the nozzle
# center, the scale is measured over the background grid. Limit the crop on the
# upstream side so white page margins cannot become part of the spray.
PANELS = (
  ('14a', 120, .216, .560, 264.7, 145.9, 11.90, 4.48),
  ('14b', 120, .309, .274, 728.9, 145.6, 11.55, 4.50),
  ('14c', 120, .375, .185, 251.6, 516.4, 15.65, 2.52),
  ('14d', 120, .511, .100, 746.5, 515.2, 11.68, 4.42),
  ('15a', 150, .186, .564, 277.9, 132.4, 13.25, 8.48),
  ('15b', 150, .273, .262, 715.5, 131.6, 12.35, 6.58),
  ('15c', 150, .372, .187, 300.5, 500.5, 12.15, 7.28),
  ('15d', 150, .500, .159, 738.7, 498.6, 9.10, 6.30),
)
PHOTOS = TARGET.with_name('oblique_spray.csv')


def _pixels(path):
  header, shape, maximum, pixels = path.read_bytes().split(b'\n', 3)
  width, height = map(int, shape.split())
  if header != b'P6' or maximum != b'255' or (width, height) not in ((2374, 3142), (2370, 3144)):
    raise ValueError('Unexpected color photograph page')
  ####
  rgb = np.frombuffer(pixels, dtype=np.uint8).reshape(height, width, 3)
  return np.rot90(rgb, -1).mean(axis=2)
####


def _extent(gray, x, threshold):
  low, high = np.percentile(gray, [8, 99])
  objects, count = label(gray > (1.-threshold)*low+threshold*high)
  if high-low < 40 or not count:
    raise ValueError('Photograph has insufficient contrast')
  ####
  index = 1+np.bincount(objects.ravel())[1:].argmax()
  row, col = np.where(objects == index)
  if col.max() == len(x)-1:
    return 'cropped', ''
  ####
  if len(row) < 400 or not (x[col.min()] < 0. < x[col.max()]):
    return 'fragment', ''
  ####
  return 'read', f'{x[col.max()]:.2f}'
####


def photographs(pdf: Path):
  """Read brightness from the photographs. Ignore the overprinted black trajectory curves."""
  if sha256(pdf.read_bytes()).hexdigest() != SOURCE:
    raise ValueError('Different NASA TN D-4919 PDF')
  ####
  out = io.StringIO()
  table = csv.writer(out, lineterminator='\n')
  table.writerow(('panel', 'angle_deg', 'effective_ratio', 'jet_dynamic_over_atmospheric', 'median_window_D',
                  'brightness_fraction', 'status', 'upstream_D'))
  with tempfile.TemporaryDirectory() as folder:
    prefix = Path(folder)/'spray'
    subprocess.run(['pdfimages', '-f', '35', '-l', '36', str(pdf.resolve()), str(prefix)], check=True)
    for page in (0, 1):
      pixels = _pixels(Path(folder)/f'spray-{page:03d}.ppm')
      scale = pixels.shape[1]/1160.
      for name, angle, ratio, pressure, x0, y0, d, limit in PANELS[4*page:4*page+4]:
        x = np.arange(-4., limit, .05)
        z = np.arange(.6, 10.5, .05)
        u, v = np.meshgrid((x0-x*d)*scale, (y0+z*d)*scale)
        cropped = map_coordinates(pixels, [v, u], order=1)
        for size in (9, 11, 13):
          gray = median_filter(cropped, size=size, mode='nearest')
          for threshold in (.4, .5, .6):
            status, distance = _extent(gray, x, threshold)
            table.writerow((name, angle, f'{ratio:.3f}', f'{pressure:.3f}', f'{.05*size:.2f}',
                            f'{threshold:.1f}', status, distance))
          ####
        ####
      ####
    ####
  ####
  return out.getvalue().encode('ascii')
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('pdf', type=Path)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, data in ((TARGET, extract(args.pdf)), (PHOTOS, photographs(args.pdf))):
    if args.check:
      if path.read_bytes() != data:
        parser.error('Stale wake measurements in '+path.name)
      ####
    else:
      path.write_bytes(data)
    ####
  ####
####


if __name__ == '__main__':
  main()
####
