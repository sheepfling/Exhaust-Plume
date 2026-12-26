"""Transfer the two proposed crossflow coefficients to a sonic circular opening."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from math import pi
from pathlib import Path

import numpy as np

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import ThroatConfiguration
from exhaust_plume.models.plume.full_source import ConvergentNozzle, FullPlumeCase, PlumeMixing, RadialMixing
from exhaust_plume.models.shock_train import AnnularSettings
from exhaust_plume.products.full_regions import sample_sr, sample_xyz, solve_full_plume
from scripts.validate_mixing_profiles import _rounded, _score

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT/'docs/validation/supplements/nasa_tm_20210024918_trajectory_v1'
PROTOCOL = DIR/'protocol.json'
OBSERVATIONS = DIR/'observations.csv'
RESULT = DIR/'comparison.json'

# Marker colors in Figure 6, keyed to the legend. The filled and stroked
# paths of the same marker share a bounding square of side 21336.
COLORS = {
  (.753, 0, 0): 1.38, (1, 0, 0): 1.8, (.573, .816, .314): 2.25,
  (0, .69, .941): 2.88, (0, .439, .753): 3.12, (0, .125, .376): 3.29,
}


def extract(pdf: Path, digest: str) -> str:
  """Recover numeric marker centers only and cross-check the second plot."""
  from pypdf import PdfReader

  if sha256(pdf.read_bytes()).hexdigest() != digest:
    raise ValueError('Use the specified NASA/TM-20210024918 PDF revision')
  ####
  page = PdfReader(pdf).pages[10]
  content = page.get_contents()
  if content is None:
    raise ValueError('No trajectory plots')
  ####
  ops = content.operations
  plots = []
  # Page 11, Figures 6 and 7. Axis extent is 24 by 30 diameters.
  # Transform the endpoints of each pair of axes into PDF page coordinates.
  for vertical, horizontal, layer, marker in ((219, 231, 214, .000199), (2834, 2846, 2829, .0001988)):
    raw, op = ops[layer]
    origin, offset = ops[vertical]
    if op != b'cm' or offset != b'cm' or ops[horizontal][0] != origin:
      raise ValueError('Unexpected PDF axis placement')
    ####
    width, height = ops[horizontal+2][0][0], ops[vertical+2][0][1]
    assert width in (3448, 3453) and height == -2121
    x0, z0 = raw[4]+origin[4]*raw[0], raw[5]+origin[5]*raw[3]
    dx, dz = width*raw[0]/24, height*raw[3]/30
    found = set()
    for i, (args, operator) in enumerate(ops):
      if operator != b'cm' or args[0] != marker:
        continue
      ####
      color, paint = ops[i+1]
      if paint not in (b'rg', b'RG'):
        raise ValueError('Missing marker color')
      ####
      x, z = (args[4]+10668*args[0]-x0)/dx, (args[5]+10668*args[3]-z0)/dz
      if 0 < x < 24 and 0 < z < 30:
        # Deduplicate fill and outline in axis units, excluding legend keys.
        found.add((COLORS[tuple(color)], round(x, 3), round(z, 3)))
      ####
    ####
    plots.append(np.array(sorted(found)))
  ####
  a, b = plots
  if a.shape != (45, 3) or a.shape != b.shape or np.any(np.max(abs(a-b), axis=0) > [0., .01, .0011]):
    raise ValueError('The two presentations of the trajectory measurements disagree')
  ####
  stream = StringIO()
  writer = csv.writer(stream, lineterminator='\n')
  writer.writerow(('fully_expanded_mach', 'X_D', 'Z_D', 'check_X_D', 'check_Z_D'))
  for (mach, x, z), (_, x2, z2) in zip(a, b, strict=True):
    writer.writerow([f'{mach:.2f}', *(f'{v:.3f}' for v in (x, z, x2, z2))])
  ####
  return stream.getvalue()
####


def launch(params, mach, coefficient, count):
  gas = CaloricallyPerfectGas.dry_air()
  factor = 1+.5*(gas.gamma-1)*mach**2
  wind = params['wind_mach']
  t0 = params['reference_temperature_K']
  pa = params['static_pressure_Pa']
  ta = gas.static_temperature_from_total(wind, t0)
  area = pi*params['diameter_m']**2/4
  case = FullPlumeCase(
    case_id=f"Glenn-M{mach:g}-C{coefficient:g}",
    geometry=ConvergentNozzle(family='circular-convergent', throat=ThroatConfiguration(area_m2=area)),
    gas=gas, total_temperature_K=t0, total_pressure_Pa=pa*factor**(gas.gamma/(gas.gamma-1)),
    ambient_pressure_Pa=pa, ambient_temperature_K=ta, wind_mps=(0., gas.velocity_mps(wind, ta), 0.),
    march=AnnularSettings(rings=params['core_rings'], radial_relaxation=.25), tail_stations=count,
    mixing=PlumeMixing(shear_coefficient=params['shear_coefficient'], crossflow_coefficient=coefficient,
                       initial_development=params['initial_development'], development_diameters=params['development_diameters'],
                       core_radius_exponent=params['core_radius_exponent']),
    profile=RadialMixing(nodes=params['radial_nodes']), unresolved_envelope=True,
  )
  flow = solve_full_plume(case)
  if (flow.core.source.mach != 1 or flow.core.source.branch != 'sonic' or flow.core.route != 'bulk'
      or flow.core.stop != 'sonic-exit' or flow.shock_end_m is not None or flow.core.cells or flow.end_m is None):
    raise ValueError('Expected a choked orifice with unresolved waves and a finite bulk model')
  ####
  return flow
####


def _speed_peak(flow, x):
  """Native-disk samples in the experiment's symmetry plane at fixed X/D."""
  s = flow.sections
  d = flow.core.source.diameter_m
  radius = (x*d-s.center_m[:, 1])/s.tangent[:, 0]
  samples = []
  for i in np.flatnonzero(abs(radius) <= s.radius_m):
    z = (s.center_m[i, 0]-radius[i]*s.tangent[i, 1])/d
    if z < 0.:
      continue
    ####
    state = sample_sr(flow, float(s.arc_m[i]), abs(float(radius[i])))
    if state is None:
      raise ValueError('Missing point at the intersection of a native disk and the survey line')
    ####
    speed = np.hypot(state.streamwise_velocity_mps, state.radial_velocity_mps)
    samples.append((float(speed), float(z)))
  ####
  if not samples:
    return None
  ####
  largest = max(samples)[0]
  hits = [z for u, z in samples if u == largest]
  return {'mid_D': .5*(min(hits)+max(hits)), 'min_D': min(hits), 'max_D': max(hits), 'samples': len(samples)}
####


def evaluate(flow, positions, *, path=False):
  s, d = flow.sections, flow.core.source.diameter_m
  x, z = s.center_m[:, 1]/d, s.center_m[:, 0]/d
  if not (np.all(np.diff(x) > 0) and np.all((positions[:, 0] > x[0]) & (positions[:, 0] < x[-1]))):
    raise ValueError('Non-unique or unbracketed penetration measurement')
  ####
  readings = []
  for downstream, height in positions:
    axis = float(np.interp(downstream, x, z))
    inside = sample_xyz(flow, float(height*d), float(downstream*d), 0.) is not None
    readings.append({'X_D': downstream, 'Z_D': height, 'axis_Z_D': axis, 'inside': inside, 'peak': _speed_peak(flow, downstream)})
  ####
  result = {'observations': readings, 'maximum_flux_error_bound': max(1.e-11, flow.audit.maximum_error)}
  if path:
    end = np.searchsorted(x, 21.)+1
    result.update(path_XZ_D=np.column_stack((x[:end], z[:end])).tolist(), config=flow.case.model_dump(mode='json'))
  ####
  return result
####


def scores(rows):
  peaks = [v for v in rows if v['peak'] is not None]
  return {
    'axis_D': _score([r['Z_D'] for r in rows], [r['axis_Z_D'] for r in rows]),
    'speed_peak_D': _score([r['Z_D'] for r in peaks], [r['peak']['mid_D'] for r in peaks]) if peaks else None,
    'inside': sum(r['inside'] for r in rows),
  }
####


def comparison(pdf: Path | None = None):
  params = json.loads(PROTOCOL.read_bytes())
  if sha256(OBSERVATIONS.read_bytes()).hexdigest() != params['observations_sha256']:
    raise ValueError('Trajectory inputs differ from the registered transfer set')
  ####
  if pdf and extract(pdf, params['pdf_sha256']) != OBSERVATIONS.read_text(encoding='utf-8'):
    raise ValueError('Trajectory data disagree with the PDF')
  ####
  source = np.loadtxt(OBSERVATIONS, delimiter=',', skiprows=1)
  if source.shape != (45, 5) or list(np.unique(source[:, 0])) != params['fully_expanded_mach']:
    raise ValueError('Unexpected trajectory record set')
  ####
  runs = []
  for count in params['tail_stations']:
    for coef in params['crossflow_coefficients']:
      groups = []
      for mach in params['fully_expanded_mach']:
        flow = launch(params, mach, coef, count)
        info = evaluate(flow, source[source[:, 0] == mach, 1:3], path=count == params['primary_stations'])
        info.update(mach=mach, scores=scores(info['observations']))
        groups.append(info)
      ####
      all_points = [obs for r in groups for obs in r['observations']]
      runs.append({'coefficient': coef, 'tail_stations': count, 'scores': scores(all_points), 'groups': groups})
    ####
  ####
  return {'protocol_sha256': sha256(PROTOCOL.read_bytes()).hexdigest(), 'production_claim_allowed': False,
          'reference_stations': params['primary_stations'], 'runs': runs}
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--pdf', type=Path, help='also check both plots against the source PDF using pypdf')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  report = _rounded(comparison(args.pdf))
  content = json.dumps(report, allow_nan=False, indent=2)+'\n'
  if args.check:
    if RESULT.read_text(encoding='utf-8') != content:
      raise ValueError('Stale sonic transfer report')
    ####
  else:
    RESULT.write_text(content, encoding='utf-8')
  ####
  for run in report['runs']:
    if run['tail_stations'] == report['reference_stations']:
      print('Sonic', run['coefficient'], run['scores'])
    ####
  ####
####


if __name__ == '__main__':
  main()
####
