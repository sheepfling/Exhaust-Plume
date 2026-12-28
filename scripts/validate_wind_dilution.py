"""Test plume extent against scalar concentration, width and trajectory in a crosswind."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from math import isclose, pi
from pathlib import Path
from typing import Any

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.gas.contracts import SpeciesMassFraction
from exhaust_plume.models.nozzle import ThroatConfiguration
from exhaust_plume.models.plume.full_plume import SweepOverlapError
from exhaust_plume.models.plume.full_source import AlignedMixing, ConvergentNozzle, FullPlumeCase, PlumeMixing
from exhaust_plume.models.shock_train import AnnularSettings
from exhaust_plume.products.full_regions import sample_sr, solve_full_plume
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_gas import audit_gas
from exhaust_plume.util.physical_constants import R_GAS_CONSTANT
from scripts.digitize_su_crosswind import DIR, PROTOCOL, extract

REPORT = DIR/'comparison.json'
VIEW = Path(__file__).resolve().parents[1]/'docs/coverage/wind_dilution.html'
DATA = ('trajectory', 'concentration', 'width')


def _mixture(p, ambient, seeded):
  """Approximate the indicated seeding at equal static exit and ambient temperatures."""
  if not seeded:
    return ambient
  ####
  v = p['observed']['approximate_acetone_mole_fraction']
  opts = p['model']
  dry = ambient.molar_mass_kg_per_mol
  solute = opts['acetone_molar_mass_kg_per_mol']
  molar = (1.-v)*dry+v*solute
  cp = (1.-v)*ambient.specific_heat_pressure_JpkgK*dry+v*opts['acetone_cp_J_per_mol_K']
  fraction = v*solute/molar
  return CaloricallyPerfectGas(
    molar_mass_kg_per_mol=molar, gamma=cp/(cp-R_GAS_CONSTANT),
    species_mass_fractions=(SpeciesMassFraction(species='dry-air', mass_fraction=1.-fraction),
                            SpeciesMassFraction(species='acetone', mass_fraction=fraction)),
  )
####


def source(p, name, *, grid=None, shear=None, uptake=None, seeded=True):
  """Recover the measured uniform exit from a pressure-matched unchoked discharge."""
  jet, opts = p['observed'], p['model']
  air = CaloricallyPerfectGas.dry_air(gamma=opts['gamma_air'])
  if air.molar_mass_kg_per_mol != opts['air_molar_mass_kg_per_mol']:
    raise ValueError('Dry-air reference differs from the protocol')
  ####
  gas = _mixture(p, air, seeded)
  pa, ta = opts['pressure_Pa'], opts['temperature_K']
  t0 = ta+.5*jet['jet_mps']**2/gas.specific_heat_pressure_JpkgK
  p0 = pa*(t0/ta)**(gas.gamma/(gas.gamma-1))
  area = pi*jet['diameter_m']**2/4.
  nodes, stations = grid or (opts['nodes'], opts['stations'])
  return FullPlumeCase(
    case_id='su-mungal-'+name, gas=gas, total_temperature_K=t0, total_pressure_Pa=p0,
    geometry=ConvergentNozzle(family='circular-convergent', throat=ThroatConfiguration(area_m2=area)),
    ambient_temperature_K=ta, ambient_pressure_Pa=pa, ambient_gas=air, wind_mps=(0., jet['wind_mps'], 0.),
    mixing=PlumeMixing(shear_coefficient=opts['shear'] if shear is None else shear,
                       crossflow_coefficient=opts['crossflow'] if uptake is None else uptake),
    march=AnnularSettings(rings=64, radial_relaxation=.25), tail_stations=stations,
    profile=AlignedMixing(nodes=nodes, concentration_edges=tuple(opts['edges']), rim_fraction=opts['rim_fraction']),
  )
####


def _curves(p, flow):
  """Measure an optical proxy in the occupied gas of the original plume sections."""
  s, layer, e = flow.sections, flow.profile, flow.core.source
  jet = p['observed']
  if (layer is None or flow.end_m is None or flow.core.route != 'subsonic' or e.branch != 'unchoked'
      or not isclose(e.speed_mps, jet['jet_mps']) or not isclose(e.temperature_K, flow.case.ambient_temperature_K)
      or e.pressure_Pa != flow.case.ambient_pressure_Pa or not isclose(jet['diameter_m'], e.diameter_m)
      or flow.shock_end_m != 0. or np.any(s.core_radius_m) or np.any(np.diff(s.center_m[:, 1]) <= 0)):
    raise ValueError('Inconsistent pressure-matched wind control')
  ####
  return signal_curves(p, flow)
####


def signal_curves(p, flow):
  """Read the optical proxy within the supplied window without extrapolating beyond it."""
  s, layer, e = flow.sections, flow.profile, flow.core.source
  jet = p['observed']
  if layer is None or np.any(s.core_radius_m) or np.any(np.diff(s.center_m[:, 1]) <= 0.):
    raise ValueError('Expected mixed gas along the observed transverse trajectory')
  ####
  edges = layer.outer_radius_m
  occupied = np.diff(edges, axis=1, prepend=0.) > 0.
  # An inert tracer has a fixed mass per unit nozzle mass. Divide its
  # local number density by its number density in the undiluted jet.
  signal = np.where(occupied, layer.exhaust_fraction*layer.density_kgpm3/e.density_kgpm3, 0.)
  peak = signal.max(axis=1)
  mass = np.where(occupied, layer.exhaust_fraction, 0.).max(axis=1)
  width = 2*np.where(signal >= jet['width_fraction_of_local_peak']*peak[:, None], edges, 0.).max(axis=1)
  if np.any(width <= 0.) or np.any(width > 2*s.radius_m) or np.any(peak <= 0.):
    raise ValueError('No measurable scalar width')
  ####
  for i, arc in enumerate(s.arc_m):
    state = sample_sr(flow, float(arc), 0.)
    if (state is None or not isclose(state.exhaust_mass_fraction, float(mass[i]))
        or not isclose(state.exhaust_mass_fraction*state.density_kgpm3/e.density_kgpm3, float(peak[i]))):
      raise ValueError('Peak scalar and sampled axis disagree at '+str(i))
    ####
  ####
  d = e.diameter_m
  return dict(path=s.arc_m/d, penetration=s.center_m[:, 0]/d, drift=s.center_m[:, 1]/d,
              tracer=peak, exhaust=mass, width=width/d)
####


def _crossing(path, signal, level):
  """Bracket the last descent with actual samples. Interpolate on the printed log axes."""
  above = np.flatnonzero(signal >= level)
  if not len(above) or above[-1] == len(path)-1:
    return None
  ####
  k = above[-1]
  if path[k] <= 0. or signal[k+1] <= 0.:
    raise ValueError('Nonpositive log coordinate at a scalar crossing')
  ####
  t = np.log(signal[k]/level)/np.log(signal[k]/signal[k+1])
  return [float(path[k]), float(path[k]*(path[k+1]/path[k])**t), float(path[k+1])]
####


def _score(at, observed, coordinate, predicted):
  if min(at) < coordinate[0] or max(at) > coordinate[-1]:
    raise ValueError('Measurement outside the computed range')
  ####
  values = np.interp(at, coordinate, predicted)
  error = values-observed
  return dict(n=len(at), bias=float(error.mean()), rms=float(np.sqrt(np.mean(error*error))),
              max_abs=float(abs(error).max()), values=values.tolist())
####


def compare(p, obs, curves, ratio):
  """Use printed rD units only to convert measurements into physical exit diameters."""
  path = curves['path']
  positions = {}
  for name, data in obs.items():
    h = ratio*data['drift_rd']
    x = ratio*data['penetration_rd']
    arc = ratio*data['concentration_path_rd']
    arc_w = ratio*data['width_path_rd']
    metrics = dict(
      penetration_D=_score(h, x, curves['drift'], curves['penetration']),
      peak_tracer=_score(arc, data['tracer_ratio'], path, curves['tracer']),
      width_D=_score(arc_w, ratio*data['width_rd'], path, curves['width']),
    )
    thresholds = []
    for threshold in p['levels']:
      found = _crossing(arc, data['tracer_ratio'], threshold)
      prediction = _crossing(path, curves['tracer'], threshold)
      difference = None if found is None or prediction is None else 100*(prediction[1]/found[1]-1.)
      thresholds.append(dict(level=threshold, observed_D=found, predicted_D=prediction, error_percent=difference))
    ####
    positions[name] = dict(metrics=metrics, crossings=thresholds, peak_mass_fraction=np.interp(arc, path, curves['exhaust']).tolist())
  ####
  return positions
####


def _observations(p, pdf=None):
  tables = {k+'.csv': (DIR/(k+'.csv')).read_text(encoding='utf-8') for k in DATA}
  if pdf is not None and extract(pdf, p) != tables:
    raise ValueError('Scalar measurements differ from the source PDF')
  ####
  obs = {position: {} for position in p['sources']}
  for k in DATA:
    rows = list(csv.DictReader(StringIO(tables[k+'.csv'])))
    if {r['position'] for r in rows} != set(obs):
      raise ValueError('Missing or unknown nozzle position')
    ####
    for position, columns in obs.items():
      selected = [r for r in rows if r['position'] == position]
      for field in selected[0].keys()-{'position'}:
        target = k+'_'+field if field == 'path_rd' else field
        q = np.array([float(r[field]) for r in selected])
        if (np.any(~np.isfinite(q)) or np.any(q <= 0.)
            or (field == 'path_rd' and np.any(np.diff(q) <= 0.))):
          raise ValueError('Invalid measurement at '+target)
        ####
        columns[target] = q
      ####
    ####
  ####
  return obs
####


def _settings(p):
  yield 'guide', {}
  for grid in p['checks']['grids']:
    yield 'grid-'+str(grid[0]), {'grid': grid}
  ####
  for uptake in p['checks']['crossflow']:
    yield 'uptake-'+str(uptake), {'uptake': uptake}
  ####
  for shear in p['checks']['shear']:
    yield 'shear-'+str(shear), {'shear': shear}
  ####
  if p['checks']['unseeded_air']:
    yield 'equal-air', {'seeded': False}
  ####
####


def study(pdf: Path | None = None):
  p = json.loads(PROTOCOL.read_bytes())
  obs = _observations(p, pdf)
  trials = {}
  jet = p['observed']
  for name, settings in _settings(p):
    c = source(p, name, **settings)
    info = dict(config=c.model_dump(mode='json'), digest=canonical_digest(c))
    try:
      flow = solve_full_plume(c)
    except SweepOverlapError:
      trials[name] = dict(info, status='withheld')
      continue
    ####
    curves = _curves(p, flow)
    audit = audit_gas(flow)
    count = audit.pop('occupied_states')
    peak = max(flow.audit.maximum_error, *audit.values())
    if not np.isfinite(peak) or peak > 1.e-7:
      raise ValueError('Invalid gas or fluxes in '+name)
    ####
    levels = concentration_regions(flow, tuple(p['levels']))
    thresholds = [dict(level=r.mass_fraction, end_D=r.last_arc_m/jet['diameter_m']) for r in levels]
    opts = dict(info, status='modeled', states=count, error_bound=max(1.e-11, peak),
                exhaust_regions=thresholds, full_end_D=flow.end_m/jet['diameter_m'])
    scales = [('', jet['velocity_ratio'])]
    if name == 'guide' and p['checks']['normalize_with_actual_ratio']:
      scales.append(('-exact-ratio', jet['jet_mps']/jet['wind_mps']))
    ####
    for suffix, ratio in scales:
      if any(ratio*a['drift_rd'].max() > curves['drift'][-1] or
             ratio*max(a['width_path_rd'].max(), a['concentration_path_rd'].max()) > curves['path'][-1]
             for a in obs.values()):
        trials[name+suffix] = dict(opts, status='outside-study', velocity_ratio=ratio)
      else:
        trials[name+suffix] = dict(opts, velocity_ratio=ratio, positions=compare(p, obs, curves, ratio))
      ####
    ####
  ####
  return dict(protocol_sha256=sha256(PROTOCOL.read_bytes()).hexdigest(),
              observations={k: {key: v.tolist() for key, v in sorted(a.items())} for k, a in obs.items()}, trials=trials)
####


def _report(data: Any) -> Any:
  """Round measurements for stable ledgers. Keep every replayable input exact."""
  if isinstance(data, list):
    return [_report(v) for v in data]
  ####
  if isinstance(data, dict):
    return {k: v if k == 'config' else _report(v) for k, v in data.items()}
  ####
  return float(f'{data:.9g}') if isinstance(data, float) else data
####


def render(report):
  template = Path(__file__).with_name('coverage_wind_dilution.html').read_text(encoding='utf-8')
  marker = '/* WIND_DILUTION */'
  if template.count(marker) != 1:
    raise ValueError('Missing scalar viewer template marker')
  ####
  payload = json.dumps(report, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
  return template.replace(marker, payload)
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--pdf', type=Path, help='also reproduce the three digitized tables from the Stanford PDF')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  report = _report(study(args.pdf))
  for path, content in ((REPORT, json.dumps(report, allow_nan=False, indent=2)+'\n'), (VIEW, render(report))):
    if args.check:
      if path.read_text(encoding='utf-8') != content:
        raise ValueError('Stale wind dilution result '+path.name)
      ####
    else:
      path.write_text(content, encoding='utf-8')
    ####
  ####
  for position, comparison in report['trials']['guide']['positions'].items():
    crossing = comparison['crossings'][-1]
    print(position, '10% tracer in exit diameters', crossing['observed_D'], crossing['predicted_D'])
  ####
####


if __name__ == '__main__':
  main()
####
