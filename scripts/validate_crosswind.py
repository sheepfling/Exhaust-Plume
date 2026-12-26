"""Evaluate full-plume trajectories against perpendicular jets from NASA TP-1506."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from math import atan2, cos, degrees, isclose, pi, radians, sin, sqrt
from pathlib import Path

import numpy as np

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import NozzleGeometry, ThroatConfiguration
from exhaust_plume.models.plume.full_source import FullPlumeCase, PlumeMixing, RadialMixing
from exhaust_plume.models.shock_train import AnnularSettings
from exhaust_plume.products.full_regions import sample_sr, sample_xyz, solve_full_plume
from scripts.validate_mixing_profiles import _rounded, _score

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT/'docs/validation/supplements/nasa_tp_1506_crosswind_v1'
PROTOCOL = DIR/'protocol.json'
OBSERVATIONS = DIR/'observations.csv'
RESULT = DIR/'comparison.json'
FIELDS = ('normal_displacement_D', 'penetration_error_D', 'angle_error_deg', 'speed_ratio_error')


def measurements(params):
  contents = OBSERVATIONS.read_bytes()
  if sha256(contents).hexdigest() != params['observations_sha256']:
    raise ValueError('The TP-1506 transcription differs from the registered source')
  ####
  rows = []
  for row in csv.DictReader(contents.decode('utf-8').splitlines()):
    rows.append({k: v if k in ('condition', 'id') else float(v) for k, v in row.items()})
  ####
  if len(rows) != len({r['id'] for r in rows}) or len(rows) != 16:
    raise ValueError('Expected 16 distinct perpendicular observations')
  ####
  return rows
####


def launch(params, row, count, *, equal=False, crossflow=None):
  """Convert a pressure-matched static exit to the equivalent unchoked source."""
  wind = row['wind_mps']
  ratio = row['ratio']
  theta = 1. if equal else params['temperature_ratios'][row['condition']]
  ambient, pa = params['ambient_K'], params['ambient_Pa']
  gas = CaloricallyPerfectGas.dry_air()
  temp = ambient*theta
  speed = ratio*wind*sqrt(theta)
  mach = speed/gas.sound_speed_mps(temp)
  area = pi*params['diameter_m']**2/4
  t0 = temp+.5*speed*speed/gas.specific_heat_pressure_JpkgK
  p0 = pa*(t0/temp)**(gas.gamma/(gas.gamma-1))
  coefficients = params['coefficients'].copy()
  if crossflow is not None:
    coefficients['crossflow_coefficient'] = crossflow
  ####
  case = FullPlumeCase(
    case_id='TP1506-'+row['id'],
    geometry=NozzleGeometry(throat=ThroatConfiguration(area_m2=area/params['area_ratio']), exit_area_m2=area),
    gas=gas, total_temperature_K=t0, total_pressure_Pa=p0, ambient_pressure_Pa=pa, ambient_temperature_K=ambient,
    wind_mps=(0., wind, 0.), mixing=PlumeMixing(**coefficients),
    march=AnnularSettings(rings=64, radial_relaxation=.25), tail_stations=count,
    profile=RadialMixing(nodes=params['rings']),
  )
  flow = solve_full_plume(case)
  source = flow.core.source
  if (source.branch != 'unchoked' or flow.shock_end_m != 0. or flow.end_m is None
      or not isclose(source.speed_mps, speed) or not isclose(source.temperature_K, temp)
      or not isclose(source.mach, mach) or not isclose(source.pressure_Pa, pa)):
    raise ValueError('Inconsistent pressure-matched source for '+case.case_id)
  ####
  return flow
####


def evaluate(flow, point, *, save_path=False):
  """Compare at the reported plane and at a fixed downstream coordinate."""
  s = flow.sections
  diameter = flow.core.source.diameter_m
  # NASA X is along the wind, Z along the jet. Internal +x follows the jet.
  centers = s.center_m[:, [1, 0]]/diameter
  location = np.array([point['X_D'], point['Z_D']])
  phi = radians(point['phi_deg'])
  normal = np.array([cos(phi), sin(phi)])
  signed = (centers-location)@normal
  if (not np.all(np.diff(signed) > 0) or not np.all(np.diff(centers[:, 0]) > 0)
      or not signed[0] < 0 < signed[-1] or not 0 < location[0] < centers[-1, 0]):
    raise ValueError('Unbracketed measurement or multiple crossings')
  ####
  i = int(np.searchsorted(signed, 0.))
  f = -signed[i-1]/(signed[i]-signed[i-1])

  def at(arr):
    return (1-f)*arr[i-1]+f*arr[i]
  ####

  predicted = at(centers)
  arc = float(at(s.arc_m))
  tangent = at(s.tangent)[[1, 0]]
  tangent /= np.linalg.norm(tangent)
  angle = degrees(atan2(tangent[1], tangent[0]))
  vmax = sample_sr(flow, arc, 0.)
  if vmax is None or abs((predicted-location)@normal) > 1.e-10:
    raise ValueError('Invalid intersection of modeled axis and measurement plane')
  ####
  ratio = vmax.streamwise_velocity_mps/point['wind_mps']
  projection = ratio*float(tangent@normal)
  penetration = float(np.interp(location[0], centers[:, 0], centers[:, 1]))
  error = float((predicted-location)@np.array([-normal[1], normal[0]]))
  result = {
    'observed': point, 'arc_D': arc/diameter, 'X_D': float(predicted[0]), 'Z_D': float(predicted[1]),
    'Z_at_X_D': penetration, 'normal_displacement_D': error, 'penetration_error_D': penetration-location[1],
    'angle_deg': angle, 'angle_error_deg': angle-point['phi_deg'],
    'speed_ratio': ratio, 'projected_ratio': projection, 'speed_ratio_error': projection-point['Uc_Uinf'],
    'center_inside': sample_xyz(flow, float(location[1]*diameter), float(location[0]*diameter), 0.) is not None,
    'exit_mach': flow.core.source.mach,
    'maximum_flux_error_bound': max(1.e-11, flow.audit.maximum_error),
  }
  if save_path:
    stop = np.searchsorted(centers[:, 0], 21.)+1
    result.update(path_XZ_D=centers[:stop].tolist(), config=flow.case.model_dump(mode='json'),
                  exit=flow.core.source.branch)
  ####
  return result
####


def scores(points):
  groups = {
    'all': points,
    'ratio_4': [p for p in points if p['observed']['ratio'] == 4.],
    'ratio_8': [p for p in points if p['observed']['ratio'] == 8.],
    'near': [p for p in points if p['observed']['condition'] == 'near'],
    'other': [p for p in points if p['observed']['condition'] != 'near'],
  }
  return {k: {key: _score(np.zeros(len(g)), [p[key] for p in g]) for key in FIELDS} for k, g in groups.items()}
####


def comparison():
  params = json.loads(PROTOCOL.read_bytes())
  source = measurements(params)
  runs = {}
  primary = params['reference_stations']
  variations = [(f'stations-{n}', n, {}) for n in params['stations']]
  variations.append(('equal-temperature', primary, {'equal': True}))
  variations.extend((f'crossflow-{c}', primary, {'crossflow': c}) for c in (.15, .6))
  # The projected-width alternative was introduced after seeing TP-1506,
  # before scoring the independent sonic transfer. Retain the original runs.
  variations.extend((f'projected-{n}', n, {'crossflow': 1.}) for n in params['stations'])
  for key, count, extra in variations:
    keep = count == primary and (not extra or extra.get('crossflow') == 1.)
    points = [evaluate(launch(params, r, count, **extra), r, save_path=keep) for r in source]
    runs[key] = {'scores': scores(points), 'points': points, 'inside': sum(x['center_inside'] for x in points)}
  ####
  return {'protocol_sha256': sha256(PROTOCOL.read_bytes()).hexdigest(), 'production_claim_allowed': False,
          'primary': f'stations-{primary}', 'projected': f'projected-{primary}', 'runs': runs}
####


def render_chart(report, transfer):
  """Embed the primary geometries. Keep refinement and controls in the JSON reports."""
  template = Path(__file__).with_name('coverage_crosswind.html').read_text(encoding='utf-8')
  data = {
    'air': [report['runs'][report[k]] for k in ('primary', 'projected')],
    'sonic': [run for run in transfer['runs'] if run['tail_stations'] == transfer['reference_stations']],
  }
  content = json.dumps(data, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
  return template.replace('/* CROSSWIND_REPORT */', content)
####


def main():
  from scripts import validate_sonic_crosswind as sonic

  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--pdf', type=Path, help='also verify the TP-1506 source document digest')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  if args.pdf and sha256(args.pdf.read_bytes()).hexdigest() != json.loads(PROTOCOL.read_bytes())['pdf_sha256']:
    raise ValueError('Use the registered NASA TP-1506 revision')
  ####
  report = _rounded(comparison())
  transfer = json.loads(sonic.RESULT.read_bytes())
  chart = ROOT/'docs/coverage/crosswind.html'
  for path, data in ((RESULT, json.dumps(report, allow_nan=False, indent=2)+'\n'), (chart, render_chart(report, transfer))):
    if args.check:
      if path.read_text(encoding='utf-8') != data:
        raise ValueError(f'Stale crosswind results {path}')
      ####
    else:
      path.write_text(data, encoding='utf-8')
    ####
  ####
  for key in ('primary', 'projected'):
    run = report['runs'][report[key]]
    print(report[key], run['inside'], {k: round(s['rms'], 5) for k, s in run['scores']['all'].items()})
  ####
####


if __name__ == '__main__':
  main()
####
