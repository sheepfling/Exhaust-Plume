"""Compare the following-air model with the Sandia propane and Dowling jets.

Read the original statistics archive locally. Publish aggregate comparisons,
numerical checks and model geometry, with no redistribution of the data files.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
from math import isclose, pi, sqrt
from pathlib import Path
from statistics import fmean, median
from zipfile import ZipFile

import numpy as np

from exhaust_plume.models.gas import CaloricallyPerfectGas, SpeciesMassFraction
from exhaust_plume.models.nozzle import ThroatConfiguration
from exhaust_plume.models.plume.full_plume import PlumeFlow, solve_full_plume
from exhaust_plume.models.plume.full_source import AlignedMixing, ConvergentNozzle, FullPlumeCase, PlumeMixing
from exhaust_plume.models.shock_train import AnnularSettings
from exhaust_plume.products.full_regions import sample_sr
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_gas import audit_gas
from exhaust_plume.util.physical_constants import R_GAS_CONSTANT
from scripts import validate_scalar_spreading as slow

DIR = Path(__file__).resolve().parents[1]/'docs/validation/supplements/sandia_coflow_v1'
PLAN = DIR/'protocol.json'
RESULT = DIR/'comparison.json'
ROOT = 'SandiaPropaneJet/SANDC3H8.JET/'
CHANNELS = ('mass_fraction', 'density_kgpm3', 'jet_seed_mps', 'air_seed_mps')


def measurements(data: bytes, source: dict):
  """Preserve every sample, including repeated coordinates and both seedings."""
  if sha256(data).hexdigest() != source['data_sha256']:
    raise ValueError('The supplied statistics do not match the registered Sandia archive')
  ####
  tables = {}
  with ZipFile(BytesIO(data)) as z:
    for index, spec in enumerate(source['files']):
      for tag, expected in zip(source['locations'], spec['rows'], strict=True):
        name = ROOT+spec['pattern'].format(tag)
        lines = z.read(name).decode('ascii').splitlines()
        values = np.array([v.split() for v in lines if v.strip() and not v.startswith('CC')], dtype=float)
        short = index == 0 and tag == '04'
        n = (4 if short else 9) if index == 0 else 7
        if (values.shape != (expected, n) or not np.isfinite(values).all()
            or np.any(values[:, 0] < 0.)):
          raise ValueError('Unexpected observations in '+name)
        ####
        if index == 0:
          tables[CHANNELS[0], tag] = values[:, [0, 1, 2 if short else 3]]
          if not short:
            tables[CHANNELS[1], tag] = values[:, :3]
          ####
        else:
          tables[CHANNELS[1+index], tag] = values[:, :3]
        ####
      ####
    ####
  ####
  return tables
####


def launch(plan: dict, speed: float, shear: float, nodes: int, stations: int) -> FullPlumeCase:
  """Uniform, pressure-matched discharge at the specified bulk exit speed."""
  model, controls = plan['source_model'], plan['controls']
  gas = model['propane']
  cp = gas['cp_JpmolK']
  fuel = CaloricallyPerfectGas(
    gamma=cp/(cp-R_GAS_CONSTANT), molar_mass_kg_per_mol=gas['molar_mass_gpmol']*.001,
    species_mass_fractions=(SpeciesMassFraction(species='propane', mass_fraction=1.),),
  )
  area = pi*model['diameter_m']**2/4
  te = model['static_temperature_K']
  t0 = te+.5*model['speed_mps']**2/fuel.specific_heat_pressure_JpkgK
  p0 = model['ambient_Pa']*(t0/te)**(fuel.gamma/(fuel.gamma-1.))
  outlet = ConvergentNozzle(family='circular-convergent', throat=ThroatConfiguration(area_m2=area))
  return FullPlumeCase(
    case_id=f'sandia-{speed:g}-{shear:g}-{nodes}-{stations}', geometry=outlet, gas=fuel,
    total_pressure_Pa=p0, total_temperature_K=t0, ambient_pressure_Pa=model['ambient_Pa'],
    ambient_temperature_K=model['ambient_K'], wind_mps=(speed, 0., 0.),
    march=AnnularSettings(rings=64, radial_relaxation=.25), tail_stations=stations,
    mixing=PlumeMixing(shear_coefficient=shear), profile=AlignedMixing(
      nodes=nodes, concentration_edges=tuple(controls['levels']),
    ),
  )
####


def dilution_check(flow: PlumeFlow) -> float:
  """Integrate the entrainment equation independently in axial coflow.

  If B is the total/source mass flux ratio, j is the jet speed and w the
  axial wind, integrate sqrt(j+w(B-1)) dB. Rationalizing this expression
  also covers w=0. Compare every station with the integrated shear law.
  """
  s, case, e = flow.sections, flow.case, flow.core.source
  w, j = case.wind_mps[0], e.speed_mps
  if (case.crosswind_speed or w >= j or e.lip_slope or e.pressure_Pa != case.ambient_pressure_Pa
      or flow.core.route != 'subsonic' or flow.end_m is None or flow.shock_end_m != 0.
      or np.any(s.center_m[:, 1:] != 0.) or not np.allclose(s.center_m[:, 0], s.arc_m, rtol=1.e-12, atol=0.)):
    raise ValueError('Expected a complete straight unchoked jet')
  ####
  rho = case.ambient_gas.density_from_pressure_temperature(case.ambient_pressure_Pa, case.ambient_temperature_K)
  law = case.mixing
  x = s.center_m[:, 0]
  length = law.development_diameters*e.diameter_m
  source = 2*(j-w)*sqrt(pi*rho/e.mass_flow_kgps)*law.shear_coefficient
  target = source*(x+(1-law.initial_development)*length*np.expm1(-x/length))
  added = s.entrained_kgps/e.mass_flow_kgps
  u = j+w*added
  actual = (2./3.)*added*(u+np.sqrt(u*j)+j)/(np.sqrt(u)+sqrt(j))
  error = float(np.max(abs(actual-target)/np.maximum(sqrt(j), target)))
  if not np.isfinite(error) or error > 1.e-7:
    raise ValueError('Coflow dilution differs from the integrated shear equation')
  ####
  return error
####


def crossing(coordinates, values, level: float) -> float | None:
  """Last downward crossing. Keep the limit open if the final sample is rich."""
  pairs = sorted(zip(coordinates, values, strict=True))
  if len(pairs) < 2 or pairs[-1][1] > level:
    return None
  ####
  for (x, y), (x1, y1) in reversed(list(zip(pairs[:-1], pairs[1:], strict=True))):
    if y > level >= y1:
      return float(x+(level-y)*(x1-x)/(y1-y))
    ####
  ####
  return None
####


def observed_width(values: np.ndarray, level: float) -> float | None:
  """Require an outer crossing on each side of the measured axis."""
  _, y, f = values.T
  sides = [crossing(sign*y[y*sign >= 0], f[y*sign >= 0], level) for sign in (-1, 1)]
  a, b = sides
  return None if a is None or b is None else a+b
####


def _errors(values: list[float]) -> dict:
  return dict(count=len(values), bias=fmean(values), rms=sqrt(fmean(x*x for x in values)),
              peak_absolute=max(map(abs, values)))
####


def score(flow: PlumeFlow, tables: dict) -> dict:
  if flow.end_m is None:
    raise ValueError('Expected a complete reference solution')
  ####
  return score_window(flow, tables)
####


def score_window(flow: PlumeFlow, tables: dict) -> dict:
  """Score the reported positions once per observable and survey family."""
  e, case = flow.core.source, flow.case
  d = e.diameter_m
  rho = case.ambient_gas.density_from_pressure_temperature(case.ambient_pressure_Pa, case.ambient_temperature_K)
  ambient = (0., rho, case.wind_mps[0], case.wind_mps[0])
  differences: dict[str, list[float]] = defaultdict(list)
  outside: dict[str, int] = defaultdict(int)
  for (channel, tag), rows in tables.items():
    index = CHANNELS.index(channel)
    group = ('axis_' if tag == 'ax' else 'radial_')+channel
    for x, y, observation in rows:
      if not 0. <= x*d <= flow.sections.arc_m[-1]:
        raise ValueError('An observation falls outside the retained plume length')
      ####
      value = sample_sr(flow, float(x*d), abs(float(y*d)))
      if value is None:
        outside[group] += 1
        prediction = ambient[index]
      else:
        prediction = (value.exhaust_mass_fraction, value.density_kgpm3,
                      value.streamwise_velocity_mps, value.streamwise_velocity_mps)[index]
      ####
      differences[group].append(float(prediction-observation))
    ####
  ####
  return {key: dict(_errors(values), outside_rim=outside[key]) for key, values in differences.items()}
####


def _size(flow: PlumeFlow, tables: dict, levels: list[float]) -> dict:
  d = flow.core.source.diameter_m
  x, _, values = tables[CHANNELS[0], 'ax'].T
  last = float(max(x))
  state = sample_sr(flow, last*d, 0.)
  if state is None or flow.end_m is None:
    raise ValueError('Axial station beyond the prediction')
  ####
  info = {}
  for region in concentration_regions(flow, tuple(levels)):
    level = region.mass_fraction
    sections = {}
    for (key, tag), rows in tables.items():
      if key != CHANNELS[0] or tag == 'ax':
        continue
      ####
      distance = float(median(rows[:, 0]))
      sections[tag] = dict(station_D=distance, predicted_D=2*region.radius_at(distance*d)/d,
                           measured_D=observed_width(rows, level))
    ####
    info[str(level)] = dict(predicted_D=region.last_arc_m/d, maximum_diameter_D=region.maximum_diameter_m/d,
                            measured_D=crossing(x, values, level), sections=sections)
  ####
  return dict(length_D=flow.end_m/d, diameter_D=2*float(max(flow.sections.radius_m))/d, regions=info,
              last_axis_station_D=last, predicted_at_last=state.exhaust_mass_fraction)
####


def compare(plan: dict, tables: dict, speed: float, shear: float, nodes: int, stations: int) -> dict:
  case = launch(plan, speed, shear, nodes, stations)
  f = solve_full_plume(case)
  model = plan['source_model']
  e = f.core.source
  if (not isclose(e.speed_mps, model['speed_mps'], rel_tol=1.e-10)
      or not isclose(e.temperature_K, model['static_temperature_K'], rel_tol=1.e-10)
      or not isclose(e.diameter_m, model['diameter_m'], rel_tol=1.e-12)
      or e.branch != 'unchoked' or f.completed_cells):
    raise ValueError('Inconsistent exit conditions')
  ####
  return dict(coflow_mps=speed, shear=shear, nodes=nodes, stations=stations,
              integrated_entrainment_error=dilution_check(f), maximum_flux_error=f.audit.maximum_error,
              gas_check=audit_gas(f), geometry=_size(f, tables, plan['controls']['levels']), scores=score(f, tables))
####


def slow_controls(old: dict, nodes: int, stations: int) -> list[dict]:
  """Preserve the prior gas, geometric opening, radial model and observation bounds."""
  rows = []
  for spec in old['cases']:
    still = slow.launch(old, spec, False, .060, nodes, stations)
    d = still.core.source.diameter_m
    for speed in sorted({0., *spec['coflow_mps']}):
      flow = solve_full_plume(still.case.with_conditions(coflow_mps=speed)) if speed else still
      limits = {}
      for region in concentration_regions(flow, (.10, .05)):
        fit = slow.reported_crossing(spec, region.mass_fraction)
        limits[str(region.mass_fraction)] = dict(predicted_D=region.last_arc_m/d,
                                                 measured_D=fit[1] if fit else None)
      ####
      rows.append(dict(reynolds=spec['reynolds'], coflow_mps=speed, regions=limits,
                       maximum_flux_error=flow.audit.maximum_error, integrated_entrainment_error=dilution_check(flow)))
    ####
  ####
  return rows
####


def study(source: bytes) -> dict:
  protocol = PLAN.read_bytes()
  old = slow.PROTOCOL.read_bytes()
  plan = json.loads(protocol)
  tables = measurements(source, plan['source'])
  controls = plan['controls']
  primary = next(pair for pair in controls['grids'] if pair[0] == controls['primary_nodes'])
  rows = [
    compare(plan, tables, w, k, n, count)
    for w in plan['source_model']['coflow_mps'] for k in controls['shear']
    for n, count in controls['grids']
  ]
  return dict(protocol_sha256=sha256(protocol).hexdigest(), observations_sha256=sha256(source).hexdigest(),
              slow_protocol_sha256=sha256(old).hexdigest(), sandia=rows,
              dowling=slow_controls(json.loads(old), *primary))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--archive', type=Path, required=True, help='Original SandiaPropaneJet.zip')
  parser.add_argument('--report', type=Path, help='Verify the accompanying SandiaPropaneJet.pdf')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  if (args.report and sha256(args.report.read_bytes()).hexdigest()
      != json.loads(PLAN.read_bytes())['source']['report_sha256']):
    raise ValueError('The report differs from the recorded source')
  ####
  results = study(args.archive.read_bytes())
  content = slow.render(results)
  if args.check:
    if content != RESULT.read_text(encoding='utf-8'):
      raise SystemExit('Stale coflow comparison')
    ####
  else:
    RESULT.write_text(content, encoding='utf-8')
  ####
  print(f"Checked {len(results['sandia'])} Sandia calculations and {len(results['dowling'])} Dowling controls.")
####


if __name__ == '__main__':
  main()
####
