"""Compare full-plume mixed states against two recorded, still-air jet surveys.

Each model uses the predeclared inputs and operators. The tests cover
mean flow only. No coefficients are adjusted to improve a score.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from math import pi
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import foot, inch, pound, psi

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import NozzleGeometry, ThroatConfiguration
from exhaust_plume.models.plume.full_source import FullPlumeCase, PlumeMixing, RadialMixing
from exhaust_plume.models.shock_train import AnnularSettings
from exhaust_plume.products.full_regions import PlumeFlow, _station, sample_sr, solve_full_plume
from exhaust_plume.validation.nasa_eggers import EggersDataset, load_nasa_eggers_subset
from exhaust_plume.validation.nasa_thx5 import Thx5Dataset, load_nasa_thx5_subset

ROOT = Path(__file__).resolve().parents[1]
VALIDATION = ROOT / 'docs/validation'
DIR = VALIDATION / 'supplements/full_plume_mixing_v1'
PROTOCOL = DIR / 'protocol.json'
RESULT = DIR / 'comparison.json'


def _load(group, read):
  path = VALIDATION / group['observations']
  manifest = json.loads(path.read_bytes())
  dataset = read(VALIDATION / manifest['subset_path'], path)
  if dataset.case_id != group['id'] or dataset.subset_sha256 != group['subset_sha256']:
    raise ValueError('Observation source changed from the declared screen')
  ####
  return dataset
####


def launch(params, group: str, count: int, *, ambient: float | None = None):
  spec = params[group]
  gas = CaloricallyPerfectGas.dry_air()
  g = gas.gamma
  m = spec['Mach']
  ar = ((2+(g-1)*m*m)/(g+1))**((g+1)/(2*(g-1)))/m
  npr = (1+.5*(g-1)*m*m)**(g/(g-1))
  if group == 'development':
    d = 2*spec['nozzle_exit_radius_in']*inch
    pa = spec['ambient_pressure_psia']*psi
    p0 = pa*npr
    ta = spec['ambient_temperature_R']*5/9
    t0 = spec['total_temperature_R']*5/9
  else:
    if ambient is None:
      raise ValueError('Missing Raman ambient reference')
    ####
    d, p0, t0 = spec['diameter_m'], spec['total_pressure_Pa'], spec['total_temperature_K']
    ta, pa = ambient, p0/npr
  ####
  area = pi*d*d/4
  case = FullPlumeCase(
    case_id=spec['id']+('-uniform' if not count else f'-radial-{count}'),
    geometry=NozzleGeometry(throat=ThroatConfiguration(area_m2=area/ar), exit_area_m2=area), gas=gas,
    total_pressure_Pa=p0, total_temperature_K=t0, ambient_pressure_Pa=pa, ambient_temperature_K=ta,
    march=AnnularSettings(rings=64, radial_relaxation=.25), tail_stations=params['tail_stations'],
    mixing=PlumeMixing(shear_coefficient=params['shear_coefficient'], initial_development=params['initial_development'],
                       development_diameters=params['development_diameters']),
    profile=RadialMixing(nodes=count, rim_fraction=params['rim_fraction']) if count else None,
  )
  flow = solve_full_plume(case)
  if flow.core.route != 'matched' or flow.end_m is None:
    raise ValueError('Expected a pressure matched and fully marched source')
  ####
  return flow
####


def _point(flow, x, r):
  """The measurement space includes surrounding air outside the swept geometry."""
  if x < 0 or x > flow.sections.arc_m[-1]:
    raise ValueError('Source measurement beyond retained plume stations')
  ####
  state = sample_sr(flow, float(x), float(abs(r)))
  if state is None:
    case = flow.case
    ta = case.ambient_temperature_K
    rho = case.ambient_gas.density_from_pressure_temperature(case.ambient_pressure_Pa, ta)
    return 0., ta, rho, False
  ####
  return state.streamwise_velocity_mps, state.temperature_K, state.density_kgpm3, True
####


def _half_radius(flow: PlumeFlow, x: float) -> float:
  s, rings = flow.sections, flow.profile
  i, j, t, owner = _station(s, x)
  if rings is None:
    return float((1-t)*s.radius_m[i]+t*s.radius_m[j])
  ####
  u = rings.velocity_mps[owner]
  k = np.flatnonzero(u >= .5*u[0])[-1]
  return float((1-t)*rings.outer_radius_m[i, k]+t*rings.outer_radius_m[j, k])
####


def _score(observed, predicted):
  obs, pred = np.asarray(observed), np.asarray(predicted)
  if not obs.size or obs.shape != pred.shape or not np.isfinite(pred).all() or not np.isfinite(obs).all():
    raise ValueError('Missing or nonfinite profile values')
  ####
  e = pred-obs
  return {'points': e.size, 'rms': float(np.sqrt(np.mean(e*e))), 'bias': float(np.mean(e)), 'max_abs': float(np.max(abs(e)))}
####


def _run_info(flow):
  audit = asdict(flow.audit)
  return {'config': flow.case.model_dump(mode='json'), 'maximum_flux_error_bound': max(1.e-11, *(audit[k] for k in ('mass', 'momentum', 'energy', 'exhaust')))}
####


def _eggers(dataset: EggersDataset, flow: PlumeFlow):
  scale = dict(dataset.reference_scales)
  u0 = scale['nozzle_exit_velocity_ft_per_s']*foot
  rho0 = scale['nozzle_exit_density_lbm_per_ft3']*pound/foot**3
  R = scale['nozzle_exit_radius_in']*inch
  centers, widths, profiles = [], [], []
  obs, pred = [], []
  inside = 0
  for x, center, width in dataset.axial.rows:
    a = x*R
    u_axis = _point(flow, a, 0.)[0]/u0
    centers.append([x, center, u_axis])
    widths.append([x, width, _half_radius(flow, a)/R])
    profile = dataset.exact_profile_station(x)
    radial = []
    for radius, *original in profile.rows:
      v, _, density, valid = _point(flow, a, radius*R)
      inside += int(valid)
      u = v/u0
      flux = u*density/rho0
      obs.append(original)
      pred.append([u, u/u_axis, flux, flux*radius, u*flux*radius])
      radial.append([radius, original[0], u, valid])
    ####
    profiles.append({'x_over_radius': x, 'u_over_ue': radial})
  ####
  scores = {'centerline_U_over_Ue': _score(*np.array(centers).T[1:]), 'r5_over_R': _score(*np.array(widths).T[1:])}
  for name, column, values in zip(dataset.profiles[0].columns[1:], np.asarray(obs).T, np.asarray(pred).T, strict=True):
    scores[name] = _score(column, values)
  ####
  return dict(_run_info(flow), scores=scores, radial_inside=inside, centerline=centers, half_radius=widths, profiles=profiles)
####


def _thx5(dataset: Thx5Dataset, flow: PlumeFlow, planes):
  d = dataset.piv.diameter_m
  result = _run_info(flow)
  scores, profiles = {}, {}
  for field, survey, index in (('temperature_K', dataset.temperature, 1), ('density_kgpm3', dataset.density, 2)):
    stations = []
    for station in survey.stations:
      samples = []
      for reading in station.points:
        r = reading.radius_over_d
        point = _point(flow, d*station.x_over_d, r*d)
        samples.append([r, reading.mean_value, point[index], point[-1]])
      ####
      stations.append({'x_over_d': station.x_over_d, 'values': samples})
    ####
    profiles[field] = stations
  ####
  planes_out = []
  for plane in planes:
    samples = []
    for y, u, count in zip(plane.column('Y mm'), plane.column('U m/s'), plane.column('NUM'), strict=True):
      if count > 0:
        v, _, _, inside = _point(flow, d*plane.measured_x_over_d, float(y)*.001)
        samples.append([float(y)*.001/d, float(u), v, inside])
      ####
    ####
    planes_out.append({'x_over_d': plane.measured_x_over_d, 'target_over_d': plane.requested_x_over_d,
                       'offset_over_d': plane.coordinate_offset_over_d, 'omitted': plane.row_count-len(samples), 'values': samples})
  ####
  profiles['u_mps'] = planes_out
  for field, stations in profiles.items():
    all_rows = np.array([v for station in stations for v in station['values']])
    scores[field] = dict(_score(all_rows[:, 1], all_rows[:, 2]), inside=int(all_rows[:, 3].sum()))
  ####
  return dict(result, scores=scores, profiles=profiles)
####


def comparison():
  params = json.loads(PROTOCOL.read_bytes())
  dev = _load(params['development'], load_nasa_eggers_subset)
  test = _load(params['transfer'], load_nasa_thx5_subset)
  if params['transfer']['diameter_m'] != test.piv.diameter_m:
    raise ValueError('Wrong transfer nozzle diameter')
  ####
  ambient = test.temperature.stations[0].points[0].ambient_reference
  planes = [test.piv.nearest_plane(s.x_over_d) for s in test.temperature.stations]
  results = {}
  for n in [0, *params['refinement']]:
    runs = {'development': _eggers(dev, launch(params, 'development', n)),
            'transfer': _thx5(test, launch(params, 'transfer', n, ambient=ambient), planes)}
    if n and n != params['radial_nodes']:
      for r in runs.values():
        for key in ('profiles', 'centerline', 'half_radius'):
          r.pop(key, None)
        ####
      ####
    ####
    results['uniform' if n == 0 else f'radial-{n}'] = runs
  ####
  return {'protocol_sha256': sha256(PROTOCOL.read_bytes()).hexdigest(), 'production_claim_allowed': False,
          'observation_columns': ['coordinate', 'observed', 'model', 'inside_if_radial'], 'runs': results}
####


def _rounded(data: Any) -> Any:
  if isinstance(data, dict):
    return {k: _rounded(v) for k, v in data.items()}
  ####
  if isinstance(data, (list, tuple)):
    return [_rounded(v) for v in data]
  ####
  if isinstance(data, (float, np.floating)):
    return float(f'{data:.9g}')
  ####
  return data
####


def render_chart(report):
  template = Path(__file__).with_name('coverage_mixing.html').read_text(encoding='utf-8')
  content = json.dumps(report, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
  folder = VALIDATION / 'supplements/dowling_round_jets_v1'
  scalar = json.loads((folder / 'comparison.json').read_bytes())
  if (scalar['protocol_sha256'] != sha256((folder / 'protocol.json').read_bytes()).hexdigest()
      or scalar['velocity_check']['protocol_sha256'] != report['protocol_sha256']):
    raise ValueError('Refresh the scalar comparison before the mixing chart')
  ####
  values = json.dumps(scalar, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
  return template.replace('/* MIXING_REPORT */', content).replace('/* SCALAR_REPORT */', values)
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  report = _rounded(comparison())
  content = json.dumps(report, allow_nan=False, indent=2)+'\n'
  for path, data in ((RESULT, content), (ROOT / 'docs/coverage/mixing.html', render_chart(report))):
    if args.check:
      if path.read_text(encoding='utf-8') != data:
        raise ValueError(f'Stale mixing diagnostic {path}')
      ####
    else:
      path.write_text(data, encoding='utf-8')
    ####
  ####
  for key, run in report['runs'].items():
    print(key, {name: round(v['rms'], 5) for group in run.values() for name, v in group['scores'].items()})
  ####
####


if __name__ == '__main__':
  main()
####
