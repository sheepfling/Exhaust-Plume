"""Reproduce the no-tab Mach 2 pressure screen from NASA TM-84521.

Only --pdf requires the original report and pdftoppm. Offline checks use
the stored, dimensionless observations. No pressure case is fitted.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
from math import pi
from pathlib import Path
import subprocess

import numpy as np
from scipy import ndimage, signal

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import NozzleGeometry, ThroatConfiguration
from exhaust_plume.models.plume.full_source import PlumeMixing
from exhaust_plume.models.shock_train import AnnularSettings
from exhaust_plume.products.full_regions import FullPlumeCase, axis_and_rim, sample_sr, solve_full_plume

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'docs/validation/supplements/nasa_tm_84521_mach2_series_v1'
SOURCE = BASE / 'observations.json'
RESULT = BASE / 'comparison.json'
# beta, PDF page, pressure axis, top and bottom, labelled pressures,
# printed zero and 30 labels. Pixel coordinates refer to 180 dpi.
PANELS = (
  (1.10, 27, 213, 345, 995, 2., .2, 310, 1234),
  (1.34, 28, 247, 355, 1074, 2.2, .2, 344, 1268),
  (1.50, 29, 205, 395, 1120, 2.2, .2, 302, 1225),
  (1.60, 30, 235, 373, 807, 1.6, .4, 332, 1258),
  (1.72, 30, 235, 1397, 1617, 1.2, .6, 335, 1259),
  (1.85, 31, 224, 357, 795, 1.6, .4, 320, 1244),
)


def protocol():
  return json.loads((BASE / 'protocol.json').read_bytes())
####


def _fit(ticks, values):
  if len(ticks) != len(values):
    raise ValueError(f'Expected {len(values)} ticks and found {len(ticks)}')
  ####
  slope, intercept = np.polyfit(values, ticks, 1)
  rms = float(np.sqrt(np.mean((ticks - (slope*values + intercept))**2)))
  if rms > 2:
    raise ValueError('Review axis calibration')
  ####
  return slope, intercept, rms
####


def _extrema(x, p, prominence, *, smooth=False):
  # Use the original seven-column filter and 20-pixel separation on
  # scans. Ignore incomplete filter windows at the ends of short scans.
  values = np.convolve(p, np.ones(7)/7, mode='valid') if smooth else p
  found = []
  for kind, direction in (('maximum', 1), ('minimum', -1)):
    peaks, props = signal.find_peaks(np.asarray(direction*values, dtype=np.float64), prominence=prominence, distance=20 if smooth else None)
    if 'prominences' not in props:
      raise ValueError('Missing peak prominences')
    ####
    for j, strength in zip(peaks, props['prominences'], strict=True):
      i = j+3 if smooth else j
      if x[i] >= .7:
        found.append({'kind': kind, 'x_over_d': float(x[i]), 'p_over_pa': float(p[i]), 'prominence': float(strength)})
      ####
    ####
  ####
  return sorted(found, key=lambda r: r['x_over_d'])
####


def _trace(image, panel, settings, *, spans=None):
  from PIL import Image

  from scripts.digitize_nasa_tm_84521_centerline import _centers

  beta, page, x, top, bottom, high, low, zero, thirty = panel
  a = np.asarray(Image.open(BytesIO(image)).convert('L'))
  if a.shape != (1970, 1525):
    raise ValueError(f'Unexpected scan size {a.shape}')
  ####
  right = 1390 if spans is None else x+1130
  xt = _centers((a[bottom-22:bottom-3, :] < 100).sum(axis=0), 12, x+14, right)
  yt = _centers((a[:, x-8:x+25] < 100).sum(axis=1), 14, top-14, bottom+10)
  sx, ix, rx = _fit(xt, np.arange(-2., 34.))
  sy, iy, ry = _fit(yt, np.linspace(high, low, 1+round((high-low)/.2)))
  if abs(zero-ix) > 6 or abs(thirty-ix-30*sx) > 6 or sy >= 0:
    raise ValueError('Check the axis labels against the original report')
  ####
  left = x+76
  roi = a[top-10:bottom-12, left:1380] < 130
  ids, _ = ndimage.label(roi, structure=np.ones((3, 3), dtype=np.uint8))
  candidates = [(k, bounds[1]) for k, bounds in enumerate(ndimage.find_objects(ids), start=1)
                if bounds[1].stop-bounds[1].start > 50]
  if spans is None:
    if len(candidates) != 1:
      raise ValueError(f'Expected one continuous pressure trace for beta {beta}')
    ####
  elif sorted((s.start+left, s.stop+left-1) for _, s in candidates) != list(spans):
    raise ValueError(f'Unexpected scanned components on page {page} at beta {beta}')
  ####
  # One additional panel has a small vertical break in a steep segment.
  # Its two components overlap in x. Never interpolate across an empty column.
  start = min(s.start for _, s in candidates)
  stop = max(s.stop for _, s in candidates)
  pixels = np.arange(start, stop)
  selected = np.isin(ids[:, start:stop], [k for k, _ in candidates])
  if not np.all(selected.any(axis=0)):
    raise ValueError('Missing pressure trace column')
  ####
  rows = [np.flatnonzero(mask)+top-10 for mask in selected.T]
  distance = (pixels+left-ix)/sx
  if (spans is None and (distance[0] > .1 or distance[-1] < 4.85)) or distance[0] > .5 or distance[-1] <= .5:
    raise ValueError('Incomplete pressure trace')
  ####
  pressure = (np.array([np.median(r) for r in rows])-iy)/sy
  span = [int(r.max()-r.min()) for r in rows]
  grid = np.arange(1+int(np.floor(distance[-1]/settings['sample_step_over_d'])))*settings['sample_step_over_d']
  grid = grid[grid >= distance[0]]
  return {
    'beta': beta, 'pdf_page': page, 'page_png_sha256': sha256(image).hexdigest(),
    'trace_pixels_x_inclusive': [int(pixels[0]+left), int(pixels[-1]+left)],
    'axis': {'x_pitch_px': sx, 'x_zero_px': ix, 'x_rms_px': rx, 'p_pitch_px': sy, 'p_zero_px': iy, 'p_rms_px': ry},
    'x_reading_over_d': 1.5/sx, 'p_reading_over_pa': 1.5/abs(sy),
    'x_over_d': grid.tolist(), 'p_over_pa': np.interp(grid, distance, pressure).tolist(),
    'span_px': np.interp(grid, distance, span).tolist(),
    'extrema': _extrema(distance, pressure, settings['minimum_prominence'], smooth=True),
  }
####


def extract(pdf: Path, settings):
  from scripts.digitize_nasa_tm_84521_centerline import DEFAULT_RELATIVE_DIR, digitize

  if sha256(pdf.read_bytes()).hexdigest() != settings['source_pdf_sha256']:
    raise ValueError('Source revision does not match the protocol')
  ####
  scans = {}
  observations = []
  for panel in PANELS:
    page = str(panel[1])
    if page not in scans:
      scans[page] = subprocess.run(['pdftoppm', '-f', page, '-l', page, '-singlefile', '-r', '180', '-png', str(pdf)],
                                   check=True, capture_output=True).stdout
    ####
    observations.append(_trace(scans[page], panel, settings))
  ####
  # Keep the previously inspected reference curve and operator unchanged.
  crop = ROOT / DEFAULT_RELATIVE_DIR / 'plot_crop_printed_page_28.png'
  reference = digitize(crop, settings['sample_step_over_d'], pdf)
  profile = reference['profile_rows']
  extrema = reference['extrema_rows']
  if not isinstance(profile, list) or not isinstance(extrema, list):
    raise ValueError('Missing development curve')
  ####
  observations.append({
    'beta': 2., 'pdf_page': 32, 'crop_sha256': sha256(crop.read_bytes()).hexdigest(),
    'x_reading_over_d': profile[0]['x_digitization_uncertainty_over_d'],
    'p_reading_over_pa': profile[0]['p_digitization_uncertainty_over_pa'],
    'x_over_d': [r['x_over_d'] for r in profile], 'p_over_pa': [r['p_over_pa'] for r in profile],
    'span_px': [r['trace_column_span_px'] for r in profile],
    'extrema': [dict(kind=r['kind'], x_over_d=r['x_over_d'], p_over_pa=r['p_over_pa'], prominence=r['prominence_over_pa'])
                for r in extrema],
  })
  return observations
####


def screen_case(beta, settings):
  gas = CaloricallyPerfectGas.dry_air()
  g = settings['gamma']
  if abs(g-gas.gamma) > 1.e-12:
    raise ValueError('Review the gas model')
  ####
  mach, diameter = settings['mach'], settings['diameter_scale_m']
  exit_area = pi*diameter**2/4
  ratio = ((2+(g-1)*mach**2)/(g+1))**((g+1)/(2*(g-1)))/mach
  pa = settings['ambient_scale_Pa']
  pressure = pa*(1+(g-1)*(1+beta**2)/2)**(g/(g-1))
  grid = settings['primary_grid']
  return FullPlumeCase(
    case_id=f'tm-84521-beta-{beta:.2f}', gas=gas,
    geometry=NozzleGeometry(throat=ThroatConfiguration(area_m2=exit_area/ratio), exit_area_m2=exit_area),
    total_pressure_Pa=pressure, total_temperature_K=settings['temperature_scale_K'],
    ambient_pressure_Pa=pa, ambient_temperature_K=settings['temperature_scale_K'],
    march=AnnularSettings(rings=grid, radial_relaxation=settings['radial_relaxation'],
                          max_steps=settings.get('max_steps', 50000),
                          pressure_tolerance=settings['pressure_tolerance'], persistence_cells=settings['persistence_cells']),
    verification_rings=tuple(k for k in settings['radial_grids'] if k != grid), unresolved_envelope=True,
    mixing=PlumeMixing(shear_coefficient=settings['shear_coefficient'], initial_development=settings['initial_development'],
                       development_diameters=settings['development_diameters'], core_radius_exponent=settings['core_radius_exponent']),
  )
####


def _features(extrema, left, right):
  peaks = [v for v in extrema if v['kind'] == 'maximum' and max(left, 1.) <= v['x_over_d'] <= right]
  trough = next((v for v in extrema if peaks and v['kind'] == 'minimum'
                 and peaks[0]['x_over_d'] < v['x_over_d'] <= right), None)
  return {'first_peak': peaks[0] if peaks else None, 'next_trough': trough,
          'peaks': peaks, 'spacings': np.diff([v['x_over_d'] for v in peaks]).tolist()}
####


def compare(observation, settings):
  beta = observation['beta']
  case = screen_case(beta, settings)
  flow = solve_full_plume(case)
  pa, d = case.ambient_pressure_Pa, settings['diameter_scale_m']
  lo, hi = settings['domain_over_d']
  x = np.asarray(observation['x_over_d'])
  keep = (x >= lo-1.e-9) & (x <= hi+1.e-9)
  x = x[keep]
  observed = np.asarray(observation['p_over_pa'])[keep]
  eligible = np.asarray(observation['span_px'])[keep] <= 8.
  measured = _features(observation['extrema'], lo, float(x[-1]))
  output = {
    'beta': beta, 'split': next(k for k in ('development', 'transfer', 'challenge') if beta in settings[k+'_beta']),
    'p0_over_pa': case.total_pressure_Pa/pa, 'pe_over_pa': flow.core.source.pressure_Pa/pa,
    'route': flow.core.route, 'status': flow.core.stop, 'grids': [r.report() for r in flow.core.grids],
    'domain_over_d': [float(x[0]), float(x[-1])], 'x_over_d': x.tolist(), 'measured_p_over_pa': observed.tolist(),
    'eligible': eligible.tolist(), 'excluded_steep': int(np.count_nonzero(~eligible)),
    'measured_features': measured, 'score': None, 'prediction': None,
  }
  for row in output['grids']:
    row['maximum_flux_error'] = max(row['maximum_flux_error'], 1.e-11)
  ####
  if flow.core.route != 'train':
    return output
  ####
  if flow.sections.arc_m[-1] < x[-1]*d or not eligible.any():
    raise ValueError('Missing plume coverage or observations')
  ####
  samples = [sample_sr(flow, float(loc*d), 0.) for loc in x]
  if any(row is None for row in samples):
    raise ValueError('Missing centerline owner')
  ####
  predicted = np.array([v.pressure_Pa/pa for v in samples if v is not None])
  error = (predicted-observed)[eligible]
  native_x = flow.sections.arc_m/d
  native_p = axis_and_rim(flow)['axis_pressure_Pa']/pa
  peaks = _extrema(native_x, native_p, settings['minimum_prominence'])
  features = _features(peaks, lo, float(x[-1]))
  n_pred, n_meas = len(features['peaks']), len(measured['peaks'])
  diffs = [p-a for p, a in zip(features['spacings'], measured['spacings'], strict=False)]
  output['prediction'] = {
    'p_over_pa': predicted.tolist(), 'features': features, 'complete_cells': len(flow.core.cells),
    'shock_end_over_d': flow.shock_end_m/d if flow.shock_end_m is not None else None,
  }
  output['score'] = {
    'n': int(len(error)), 'rms': float(np.sqrt(np.mean(error**2))), 'bias': float(np.mean(error)),
    'max_abs': float(np.max(abs(error))), 'missing_peaks': max(n_meas-n_pred, 0), 'extra_peaks': max(n_pred-n_meas, 0),
    'spacing_error_over_d': diffs,
  }
  for key in ('first_peak', 'next_trough'):
    a, p = measured[key], features[key]
    output['score'][key+'_error'] = None if a is None or p is None else {
      coord: p[coord]-a[coord] for coord in ('x_over_d', 'p_over_pa')
    }
  ####
  return output
####


def refinement(observation, settings):
  """Compare all five meshes on the original coordinates and sampling mask.

  The three-grid comparison is kept separate. A failed refinement blocks
  scores on every grid here, even if an individual grid reports decay.
  """
  fine = dict(settings, radial_grids=[32, 64, 96, 128, 192], max_steps=75000)
  primary = compare(observation, fine)
  grids = []
  for check in primary['grids']:
    n = check['rings']
    row = dict(check, prediction=None, score=None)
    if primary['route'] == 'train':
      solved = primary if n == fine['primary_grid'] else compare(observation, dict(fine, primary_grid=n, radial_grids=[n]))
      if (solved['eligible'] != primary['eligible'] or solved['x_over_d'] != primary['x_over_d']
          or solved['route'] != 'train' or next(g for g in solved['grids'] if g['rings'] == n) != check):
        raise ValueError('Inconsistent pressure comparison between resolutions')
      ####
      row.update(prediction=solved['prediction'], score=solved['score'])
    ####
    grids.append(row)
  ####
  return {'beta': primary['beta'], 'status': primary['status'], 'max_steps': fine['max_steps'], 'grids': grids}
####


def _rounded(data):
  if isinstance(data, dict):
    return {k: _rounded(v) for k, v in data.items()}
  ####
  if isinstance(data, list):
    return [_rounded(v) for v in data]
  ####
  if isinstance(data, (float, np.floating)):
    return float(f'{data:.10g}')
  ####
  return data
####


def _content(data):
  return json.dumps(_rounded(data), indent=2, allow_nan=False)+'\n'
####


def _save(path, content, check):
  if check:
    if path.read_text(encoding='utf-8') != content:
      raise ValueError(f'Stale pressure artifact {path}')
    ####
  else:
    path.write_text(content, encoding='utf-8')
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--pdf', type=Path, help='Re-measure from the original report')
  parser.add_argument('--check', action='store_true', help='Check without writing any files')
  args = parser.parse_args()
  settings = protocol()
  if args.pdf:
    _save(SOURCE, _content(extract(args.pdf, settings)), args.check)
  ####
  observations = json.loads(SOURCE.read_bytes())
  results = [compare(row, settings) for row in observations]
  refined = [refinement(row, settings) for row in observations]
  report = {
    'protocol_sha256': sha256((BASE / 'protocol.json').read_bytes()).hexdigest(),
    'observations_sha256': sha256(SOURCE.read_bytes()).hexdigest(),
    'production_claim_allowed': False, 'results': results, 'refinement': refined,
  }
  _save(RESULT, _content(report), args.check)
  template = Path(__file__).with_name('coverage_pressure.html').read_text(encoding='utf-8')
  chart = template.replace('/* REPORT */', _content(report).replace('<', r'\u003c'))
  _save(ROOT / 'docs/coverage/pressure.html', chart, args.check)
  for row in results:
    score = row['score']
    desc = f"{score['n']} samples, RMS {score['rms']:.4f}" if score else 'no score'
    print(f"{row['beta']:.2f}   {row['split']:11}   {row['status']:30}   {desc}")
  ####
####


if __name__ == '__main__':
  main()
####
