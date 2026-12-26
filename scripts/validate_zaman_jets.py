"""Compare plume uptake and centerline decay with cold round jets over a range of pressure ratios."""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
from math import isclose, pi, sqrt
from pathlib import Path
from typing import Any, TypedDict

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products.full_regions import dimensions
from exhaust_plume.products.plume_concentration import concentration_regions
from scripts.coverage_full import FIXTURE
from scripts.coverage_resolution import LEVELS
from scripts.digitize_zaman_jets import DIR, OBSERVED, PROTOCOL, extract

RESULT = DIR/'comparison.json'
PAGE = DIR.parents[2]/'coverage/round_jets.html'


def launch(model, nozzle, mach_j, shear):
  """The horizontal axis is the ideally expanded Mach, even with a shock in the nozzle."""
  spec = model['nozzles'][nozzle]
  ratio = (spec['exit_m']/spec['throat_m'])**2
  case = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  case = case.with_nozzle(family='round', area_ratio=ratio, throat_area_m2=pi*spec['throat_m']**2/4.)
  g = model['gamma']
  if (case.gas != case.ambient_gas or case.gas.gamma != g or case.gas.molar_mass_kg_per_mol != model['gas_molar_mass']
      or not case.profile or case.profile.rim_fraction != model['rim']):
    raise ValueError('Changed gas or layer model for the cold jet check')
  ####
  data = case.model_dump()
  data.update(case_id=f'zaman-{nozzle}-{mach_j:.6f}-{shear:g}', wind_mps=(0., 0., 0.),
              total_temperature_K=model['reservoir_K'], ambient_temperature_K=model['ambient_K'],
              ambient_pressure_Pa=model['ambient_Pa'],
              total_pressure_Pa=model['ambient_Pa']*(1.+.5*(g-1)*mach_j**2)**(g/(g-1)))
  data['mixing']['shear_coefficient'] = shear
  return FullPlumeCase.model_validate(data, strict=True)
####


class Rates(TypedDict):
  K: float
  C: float
  thrust_ratio: float
  discharge: str
####


def limiting_rates(case) -> Rates:
  """Still tail, parallel circular flow. Include pressure thrust in the specific impulse."""
  src = discharge(case)
  if case.wind_speed or src.lip_slope or not case.profile:
    raise ValueError('Expected an axial jet with a radial profile in still air')
  ####
  ambient = case.ambient_gas.density_from_pressure_temperature(case.ambient_pressure_Pa, case.ambient_temperature_K)
  thrust_ratio = src.impulse_mps/src.speed_mps
  uptake = 4.*case.mixing.shear_coefficient*sqrt(thrust_ratio*ambient/src.density_kgpm3)
  speed = .5*(1.+case.profile.rim_fraction)*uptake/thrust_ratio
  return Rates(K=uptake, C=speed, thrust_ratio=thrust_ratio, discharge=src.branch)
####


def section_integrals(flow, stations):
  """Apply the probe cut to the actual finite annuli at bracketing stations."""
  e, s, layer = flow.core.source, flow.sections, flow.profile
  if layer is None or flow.case.wind_speed:
    raise ValueError('Expected a resolved still jet')
  ####
  grid = s.arc_m/e.diameter_m
  idx = np.searchsorted(grid, stations)
  if min(idx) < 1 or max(idx) >= len(grid):
    raise ValueError('Station outside the modeled jet')
  ####
  use = np.union1d(idx, idx-1)
  if np.any(s.core_radius_m[use] > 0.):
    raise ValueError('Measurement still intersects an unmixed core')
  ####
  area = pi*np.diff(layer.outer_radius_m[use]**2, axis=1, prepend=0.)
  speed, mach = layer.velocity_mps[use], layer.mach[use]
  dm = layer.density_kgpm3[use]*speed*area/e.mass_flow_kgps
  z = dm.sum(axis=1)
  residual = np.max(abs(z/(1.+s.entrained_kgps[use]/e.mass_flow_kgps)-1.))
  if residual > 1.e-8 or (area < 0.).any():
    raise ValueError('Reintegrated mass flux disagrees with the native section')
  ####
  first = np.argmax(area > 0., axis=1)
  rows = np.arange(len(first))
  keep = (mach >= .01*mach[rows, first, None]) & (area > 0.)
  # The paper integrates the disk inside the last measured contour.
  retained = np.maximum.accumulate(keep[:, ::-1], axis=1)[:, ::-1]
  ratio = (dm*retained).sum(axis=1)

  def at(values):
    return np.interp(stations, grid[use], values)
  ####

  # When a band closes on the axis, the first finite annulus uses an
  # interior quadrature node. It still contributes to the mass integral,
  # but no longer samples the centerline. Bracket that point with the
  # adjacent axis samples for the velocity secant only.
  profile = flow.case.profile
  peak = np.minimum(1., 2.*s.layer_exhaust_fraction/(1.+profile.rim_fraction))
  centers = s.core_radius_m == 0.
  for edge in profile.concentration_edges:
    centers &= abs(peak-edge) > 32*np.spacing(edge)
  ####
  indices = np.flatnonzero(centers)
  edges = np.searchsorted(grid[indices], stations)
  if min(edges) < 1 or max(edges) >= len(indices):
    raise ValueError('No bracketing axis samples')
  ####
  sample = indices[np.union1d(edges, edges-1)]
  inverse = np.interp(stations, grid[sample], e.speed_mps/layer.velocity_mps[sample, 0])
  return at(ratio), at(z), inverse, float(residual)
####


def evaluate(case, core, grid, observed) -> dict[str, Any]:
  """Report probes on the measured support, plus modeled sizes and an independent far-field limit."""
  cfg = case.with_mixing_resolution(*grid).with_concentration_edges(LEVELS[1:])
  if discharge(cfg) != core.source:
    raise ValueError('Different jet for the fixed pressure solution')
  ####
  flow = _couple(cfg, core)
  if flow.end_m is None or flow.audit.maximum_error > 1.e-7:
    raise ValueError('Unresolved plume at '+cfg.case_id)
  ####
  e = core.source
  d = e.diameter_m
  region, = concentration_regions(flow, (.1,))
  wanted = [200., 300.]
  for r in observed:
    if r['observable'] == 'flow_ratio':
      x, delta = float(r['x_over_D']), float(r['distance_reading_delta'])
      wanted.extend((x, x-delta, x+delta))
    ####
  ####
  cut, full, inverse, residual = section_integrals(flow, wanted)
  limit = limiting_rates(cfg)
  # This is a numerical check on integration, separate from comparison
  # with the measured slopes, which span a much shorter axial range.
  direct = {'K': (full[1]-full[0])/100., 'C': (inverse[1]-inverse[0])/100.}
  for metric, expected in [('K', limit['K']), ('C', limit['C'])]:
    if not isclose(direct[metric], expected, rel_tol=1.e-4):
      raise ValueError(f'Far-field {metric} differs at {cfg.case_id}: {direct[metric]}, {expected}')
    ####
  ####
  stations = {}
  i = 2
  for r in observed:
    if r['observable'] == 'flow_ratio':
      stations[r['id']] = dict(measured_cut=cut[i], whole=full[i], upstream=cut[i+1], downstream=cut[i+2])
      i += 3
    ####
  ####
  return dict(nodes=grid[0], tail_stations=grid[1], input_digest_sha256=canonical_digest(cfg),
              path_D=flow.end_m/d, width_D=dimensions(flow.sections).maximum_diameter_m/d,
              path_10_D=region.last_arc_m/d, width_10_D=region.maximum_diameter_m/d,
              direct=direct, flux_error_bound=max(flow.audit.maximum_error, residual, 1.e-11), probes=stations)
####


def survey(model, group):
  """A change in the still-air shear law does not change the reference pressure march."""
  first = group[0]
  nozzle, mach = first['nozzle'], float(first['Mach_j'])
  base = launch(model, nozzle, mach, model['primary_shear'])
  e = discharge(base)
  core = solve_core(base, e)
  if e.branch == 'supersonic' and len(core.grids) != 7:
    raise ValueError('Incomplete pressure check')
  ####
  trials = []
  for shear in (model['primary_shear'], *model['other_shear']):
    case = launch(model, nozzle, mach, shear)
    rates = limiting_rates(case)
    grids = [evaluate(case, core, grid, group) for grid in model['aligned_grids']]
    checks = []
    for r in group:
      key = r['observable']
      if key == 'flow_ratio':
        p = grids[-1]['probes'][r['id']]
        prediction = p['measured_cut']
        bounds = [p['upstream'], p['downstream']]
        branches = [e.branch]
      else:
        delta = float(r['Mach_reading_delta'])
        nearby = [limiting_rates(launch(model, nozzle, m, shear)) for m in (mach-delta, mach+delta)]
        if key not in ('K', 'C'):
          raise ValueError('Unexpected slope')
        ####
        prediction = rates['K'] if key == 'K' else rates['C']
        bounds = [q['K'] if key == 'K' else q['C'] for q in nearby]
        branches = sorted({e.branch, *(q['discharge'] for q in nearby)})
      ####
      ref, dy = float(r['observed']), float(r['value_reading_delta'])
      checks.append(dict(id=r['id'], observed=ref, observable=key, prediction=prediction, error=prediction-ref,
                         low=min(prediction, *bounds)-ref-dy, high=max(prediction, *bounds)-ref+dy, branches=branches))
    ####
    trials.append(dict(shear=shear, rates=rates, grids=grids, comparisons=checks))
  ####
  return dict(nozzle=nozzle, mach_j=mach, exit_Mach=e.mach, exit_diameter_m=e.diameter_m, exit_speed_mps=e.speed_mps,
              exit_pressure_Pa=e.pressure_Pa, discharge=e.branch, route=core.route, train_status=core.stop,
              pressure_checks=[g.stop for g in core.grids], source=base.model_dump(mode='json'), trials=trials)
####


def scores(studies):
  """Equal weight within each nozzle and observable. Keep repeated station and slope evidence apart."""
  groups = defaultdict(list)
  for run in studies:
    for trial in run['trials']:
      for v in trial['comparisons']:
        groups[run['nozzle'], trial['shear'], v['observable']].append(v)
      ####
    ####
  ####
  results = []
  for (nozzle, shear, key), rows in sorted(groups.items()):
    errors = np.array([v['error'] for v in rows])
    results.append(dict(nozzle=nozzle, shear=shear, observable=key, n=len(rows),
                        bias=float(errors.mean()), rms=float(np.sqrt(np.mean(errors**2))),
                        below=sum(bool(v['high'] < 0) for v in rows), above=sum(bool(v['low'] > 0) for v in rows)))
  ####
  return results
####


def high_speed_checks(controls):
  """Replay the existing high-speed measurements at the four coefficients, without fitting."""
  from scripts import validate_scalar_spreading as scalar

  protocol = scalar.PROTOCOL.read_bytes()
  rules = json.loads(protocol)['controls']
  if rules['reference_shear'] != controls['primary_shear'] or tuple(rules['levels']) != LEVELS[1:]:
    raise ValueError('High-speed comparison has different guide settings')
  ####
  matched = scalar.check_velocities(dict(rules, shear_sensitivity=controls['other_shear']))
  return dict(scalar_protocol_sha256=sha256(protocol).hexdigest(), **matched)
####


def study(pdf: Path | None = None):
  protocol = PROTOCOL.read_bytes()
  config = json.loads(protocol)
  data = extract(config, pdf)
  if data != OBSERVED.read_text(encoding='utf-8'):
    raise ValueError('Measurement file is inconsistent with the reading protocol')
  ####
  observations = list(csv.DictReader(StringIO(data)))
  groups = defaultdict(list)
  for row in observations:
    groups[row['nozzle'], float(row['Mach_j'])].append(row)
  ####
  cases = [survey(config['model'], group) for group in groups.values()]
  return dict(protocol_sha256=sha256(protocol).hexdigest(), observations_sha256=sha256(data.encode()).hexdigest(),
              observations=observations, studies=cases, scores=scores(cases), high_speed=high_speed_checks(config['model']))
####


def _rounded(value: Any) -> Any:
  if isinstance(value, list):
    return [_rounded(v) for v in value]
  ####
  if isinstance(value, dict):
    # Preserve the full precision of each input to reproduce its canonical digest.
    return {k: v if k == 'source' else _rounded(v) for k, v in value.items()}
  ####
  return float(f'{value:.9g}') if isinstance(value, (float, np.floating)) else value
####


def render(report):
  template = Path(__file__).with_name('coverage_round_jets.html').read_text(encoding='utf-8')
  marker = '/* ROUND_JETS */'
  if template.count(marker) != 1:
    raise ValueError('Expected one rate comparison marker')
  ####
  return template.replace(marker, json.dumps(report, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c'))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--pdf', type=Path, help='Verify the three source scans before the comparison')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  report = _rounded(study(args.pdf))
  for path, text in ((RESULT, json.dumps(report, indent=2, allow_nan=False)+'\n'), (PAGE, render(report))):
    if args.check:
      if text != path.read_text(encoding='utf-8'):
        raise ValueError('Stale round-jet comparison '+path.name)
      ####
    else:
      path.write_text(text, encoding='utf-8')
    ####
  ####
  for score in report['scores']:
    print(score['nozzle'], score['shear'], score['observable'], score['n'], score['bias'], score['rms'])
  ####
####


if __name__ == '__main__':
  main()
####
