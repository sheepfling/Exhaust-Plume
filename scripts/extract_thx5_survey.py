"""Reduce the public NASA THX5 archive to point observations used by the full plume comparison.

The input is local. No network request, workbook execution or archive extraction is needed.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT/'docs/validation/supplements/nasa_thx5_survey_v1'
PROTOCOL = DIR/'protocol.json'
INDEX = DIR/'observations.json'
RAMAN = DIR/'raman.csv'
PIV = DIR/'velocity.csv'


def _csv(headers, values):
  stream = StringIO()
  writer = csv.writer(stream, lineterminator='\n')
  writer.writerow(headers.split())
  writer.writerows(values)
  return stream.getvalue().encode('ascii')
####


def _identity(name):
  """The temperature directory for 1405 has a spelling error in the source."""
  path = Path(name)
  _, nozzle, point, field, filename = path.parts
  if field not in ('Temperature', 'Temeprature', 'Density'):
    raise ValueError(f'Unknown optical channel {name}')
  ####
  station = next((k for k in ('radial', 'centerline2', 'centerline', 'lipline') if k in filename.lower()), None)
  if not station:
    raise ValueError(f'Unknown survey type {name}')
  ####
  return (point, nozzle, filename.split('_')[1], station), ('rho' if field == 'Density' else 'T')
####


def _read_raman(body, field):
  lines = body.decode('ascii').splitlines()
  expected = ('Mean Density', 'Rho Std Dev', 'RHOnoz', 'RHOamb') if field == 'rho' else (
    'Mean Temperature', 'Std Dev', 'Tnoz', 'Tamb')
  if not all(value in lines[0] for value in expected) or '"x/D"' not in lines[0]:
    raise ValueError('Unexpected Raman coordinates, units or channels')
  ####
  rows = np.loadtxt([line for line in lines[1:] if not line.lstrip().startswith('ZONE')], ndmin=2)
  if rows.shape[1] not in (6, 7) or not np.isfinite(rows).all() or np.any(rows[:, 2:6] < 0):
    raise ValueError('Invalid Raman measurement')
  ####
  return rows[:, :6]
####


def _optics(surveys):
  for key, channels in sorted(surveys.items()):
    t, rho = channels['T'], channels['rho']
    if not np.array_equal(t[:, :2], rho[:, :2]):
      raise ValueError(f'Unpaired Raman coordinates for {key}')
    ####
    for i, (a, b) in enumerate(zip(t, rho, strict=True)):
      yield (*key, i, *(f'{x:.4f}' for x in (*a, *b[2:])))
    ####
  ####
####


def _velocity(body, point, diameter_mm, stations):
  """Keep the measured planes and their sample counts, including zero-count rows.

  Also retain the two rows bracketing the axis along the traverse. Avoid duplicating
  rows where the two selections intersect.
  """
  header, data = body.split(b'\n', maxsplit=1)
  shape = re.search(rb'j=\s*(\d+),i=\s*(\d+),', header)
  if not shape or b'"X mm", "Y mm", "U m/s"' not in header or b'"NUM"' not in header:
    raise ValueError(f'Unrecognized PIV axes for {point}')
  ####
  ny, nx = map(int, shape.groups())
  raw = np.fromstring(data, sep=' ').reshape(ny, nx, 12)
  x, y, count = raw[0, :, 0], raw[:, 0, 1], raw[:, :, -1]
  if (not np.isfinite(raw[:, :, [0, 1, 2, -1]]).all() or np.any(count < 0) or np.any(count != np.floor(count))
      or np.any(raw[:, :, 0] != x) or np.any(raw[:, :, 1] != y[:, None]) or np.any(np.diff(x) <= 0)
      or np.any(np.diff(y) >= 0) or not y[0] > 0 > y[-1]):
    raise ValueError(f'Invalid PIV grid or counts for {point}')
  ####
  lower = int(np.flatnonzero(y <= 0)[0])
  covered = [s for s in stations if x[0] <= diameter_mm*s <= x[-1]]
  planes = {int(np.argmin(abs(x-diameter_mm*s))): s for s in covered}
  if not covered or len(planes) != len(covered):
    raise ValueError('PIV planes coincide')
  ####
  for i, x_mm in enumerate(x):
    indices = range(ny) if i in planes else (lower-1, lower)
    for j in indices:
      yield (point, i, j, planes.get(i, ''), f'{x_mm:.4f}', f'{y[j]:.4f}', f'{raw[j, i, 2]:.4f}', int(count[j, i]))
    ####
  ####
####


def reduce_archive(archive: Path, protocol):
  """Select the same named surveys from the unmodified NASA archive."""
  used, speeds = [], []
  surveys = defaultdict(dict)
  source = protocol['source']
  if archive.stat().st_size != source['bytes']:
    raise ValueError('Unexpected THX5 archive size')
  ####
  with ZipFile(archive) as z:
    names = z.namelist()
    if len(names) != source['members'] or len(set(names)) != len(names):
      raise ValueError('Unexpected THX5 directory')
    ####
    for name in sorted(names):
      optical = name.startswith('Raman_Processing_Results_THX19/')
      piv = name.startswith('PIV_Processing_Results_THX19/') and '/Streamwise_PIV/' in name
      note = name.endswith('/notes.txt') and ('/1404/' in name or '/1405/' in name)
      if not (note or (name.lower().endswith('.dat') and (optical or piv))):
        continue
      ####
      body = z.read(name)
      used.append({'path': name, 'bytes': len(body), 'sha256': sha256(body).hexdigest()})
      if note:
        continue
      ####
      point = name.split('/')[2]
      if name.split('/')[1] != protocol['points'][point]['nozzle']:
        raise ValueError(f'Nozzle mismatch for {point}')
      ####
      if optical:
        key, channel = _identity(name)
        if channel in surveys[key]:
          raise ValueError(f'Repeated channel in {key}')
        ####
        surveys[key][channel] = _read_raman(body, channel)
      else:
        speeds.extend(_velocity(body, point, protocol['diameter_mm'], protocol['stations_D']))
      ####
    ####
  ####
  optics = list(_optics(surveys))
  results = {
    RAMAN: _csv('point nozzle date survey row x_D radius_D mean_K std_K nozzle_K ambient_K '
                'mean_kgm3 std_kgm3 nozzle_kgm3 ambient_kgm3', optics),
    PIV: _csv('point i j target_D x_mm y_mm axial_mps count', speeds),
  }
  index = {
    'members': used, 'paired_raman_rows': len(optics), 'velocity_rows': len(speeds),
    'files': {file.name: sha256(contents).hexdigest() for file, contents in results.items()},
  }
  results[INDEX] = (json.dumps(index, indent=2)+'\n').encode('ascii')
  return results
####


def verify_tables():
  index = json.loads(INDEX.read_text(encoding='utf-8'))
  for path in (RAMAN, PIV):
    if sha256(path.read_bytes()).hexdigest() != index['files'][path.name]:
      raise ValueError(f'Observation integrity check failed for {path.name}')
    ####
  ####
  return index
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--archive', type=Path, help='Original THX5_Public_Data_metric_DVDv2.zip')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  if args.archive:
    protocol = json.loads(PROTOCOL.read_text(encoding='utf-8'))
    for path, data in reduce_archive(args.archive, protocol).items():
      if args.check:
        if path.read_bytes() != data:
          raise SystemExit(f'Stale {path.name}')
        ####
      else:
        path.write_bytes(data)
      ####
    ####
  elif not args.check:
    parser.error('--archive is required to regenerate observations')
  ####
  index = verify_tables()
  print(f"THX5: {index['paired_raman_rows']} paired Raman and {index['velocity_rows']} PIV rows")
####


if __name__ == '__main__':
  main()
####
