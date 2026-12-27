"""Test the optional mixed-flow start at both off-design NASA Glenn THX5 conditions."""

from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from math import isclose
from pathlib import Path

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.models.plume.full_source import discharge
from scripts import mixed_trials as trials, validate_thx5_survey as thx
from scripts.coverage_adjustment import audited_parts
from scripts.coverage_matrix import COVERAGE, csv_text

REPORT = trials.DIR/'comparison.json'
TABLE = trials.DIR/'sensitivity.csv'
PAGE = COVERAGE/'mixed.html'
TEMPLATE = Path(__file__).with_name('coverage_mixed_check.html')


def sample(plan, protocol, point, observations, flow):
  """Use physical coordinates and the original measurement operators, without phase alignment."""
  if flow.case.wind_speed or flow.end_m is None:
    raise ValueError('Measurements require the complete straight plume')
  ####
  spec = plan['points'][point]
  d = flow.core.source.diameter_m
  if not isclose(d, protocol['diameter_mm']*.001, rel_tol=1.e-12):
    raise ValueError('Changed nozzle diameter')
  ####
  optical = observations['optical']
  errors = defaultdict(list)
  profiles = thx._raman(protocol, point, optical, flow, errors)
  profiles.update(thx._piv(protocol, observations['piv'], flow, errors))
  proxy = []
  pa = flow.case.ambient_pressure_Pa
  for row in optical:
    if row['date'] == spec['date'] and row['survey'] == 'centerline':
      x = float(row['x_D'])
      value, bound = thx.pressure_proxy(row)
      predicted = thx._sample(flow, x*d, 0.)[3]/pa
      proxy.append([x, value, predicted, bound])
    ####
  ####
  if (len(proxy) != spec['proxy_pairs'] or len(profiles['raman']) != spec['raman']
      or len(profiles['velocity']) != spec['piv_planes']
      or (point == '1664' and profiles['pressure'] != proxy)):
    raise ValueError('Unexpected survey subset at '+point)
  ####
  profiles['pressure'] = proxy
  errors['pressure_ratio'] = [(r[1], r[2]) for r in proxy]
  # This denser curve is for drawing only. Use every actual instrument position above for scores.
  profiles['detail'] = []
  for x in np.linspace(0., 6., 481):
    u, temp, density, p = thx._sample(flow, x*d, 0.)
    profiles['detail'].append([x, p/pa, temp, density, u])
  ####
  return dict(profiles=profiles, scores={k: thx._score(v) for k, v in sorted(errors.items())})
####


def coupled(plan, protocol, point, obs, cfg, core, pressure):
  """Compare gas states in still air only. Verify the complete field in both winds."""
  result = {}
  for i, wind in enumerate(plan['survey']['winds_mps']):
    case = trials.wind_case(cfg, wind)
    if discharge(case) != core.source:
      raise ValueError('Unexpected change to discharge in wind')
    ####
    flow = _couple(case, core)
    error, parts = audited_parts(flow)
    if error > plan['controls']['flux_limit'] or len(parts) != 5:
      raise ValueError('Failed field check at '+case.case_id)
    ####
    if pressure and (not flow.shock_end_m or not isclose(flow.shock_end_m, pressure['path_m'][i], rel_tol=1.e-9)):
      raise ValueError('Inconsistent pressure position')
    ####
    if not wind:
      result.update(sample(plan, protocol, point, obs, flow))
      result['cycles'] = [[cell.index, flow.sections.arc_m[cell.end_station], cell.peak_departure_ratio, cell.weak_count]
                          for cell in core.cells]
    ####
    key = 'wind' if wind else 'still'
    result[key] = dict(**thx._geometry(flow), balance_error_bound=error,
                       ten_temperature_K=parts[2]['volume_mean_temperature_K'],
                       ten_mach=parts[2]['volume_mean_mach'], ten_volume_m3=parts[2]['volume_m3'])
  ####
  return result
####


def evaluate(plan, protocol, point, obs, label, cfg):
  if label == 'bulk':
    core = solve_core(cfg, discharge(cfg))
    if core.route != 'bulk' or len(core.grids) != 9:
      raise ValueError('The previous bulk comparison is no longer reproducible')
    ####
    data = dict(stop=core.stop, input_sha256=canonical_digest(cfg), settings=cfg.march.model_dump(mode='json'))
  else:
    data, core = trials.pressure(cfg, plan)
    if not core or core.route != 'train':
      return dict(label=label, **data)
    ####
  ####
  more = coupled(plan, protocol, point, obs, cfg, core, data if label != 'bulk' else None)
  return dict(label=label, **data, **more)
####


def _verify_control(run, previous):
  profiles = {k: v for k, v in run['profiles'].items() if k in previous['profiles']}
  scores = dict(run['scores'])
  if previous['point'] == '1404':
    # The earlier survey did not include a pressure proxy for this underexpanded jet.
    profiles['pressure'] = []
    del scores['pressure_ratio']
  ####
  finest = previous['runs'][-1]
  if (run['input_sha256'] != previous['digest'] or run['stop'] != previous['stop'] or previous['route'] != 'bulk'
      or profiles != previous['profiles'] or scores != finest['scores']
      or any(run['still'][k] != v for k, v in finest['geometry'].items())):
    raise ValueError('Bulk reference differs from the registered THX5 survey')
  ####
####


def comparison():
  plan = trials.protocol()
  protocol, observations = thx.records()
  previous = json.loads(thx.REPORT.read_bytes())
  if (previous['protocol_sha256'] != sha256(thx.PROTOCOL.read_bytes()).hexdigest()
      or previous['observations_sha256'] != sha256(thx.INDEX.read_bytes()).hexdigest()):
    raise ValueError('Stale NASA survey references')
  ####
  results = {}
  for point in plan['points']:
    data = observations[point]
    source = thx.launch(protocol, point, data['optical'])
    control = next(row for row in previous['cases'] if row['point'] == point)
    runs = []
    for name, cfg in [('bulk', source), *trials.cases(source, plan['survey'])]:
      run = evaluate(plan, protocol, point, data, name, cfg)
      print(point, name, run['stop'], flush=True)
      runs.append(thx._rounded(run))
    ####
    _verify_control(runs[0], control)
    results[point] = dict(input=source.model_dump(mode='json'), condition=control['condition'], runs=runs)
  ####
  return dict(protocol_sha256=plan['digest'], control_sha256=sha256(thx.REPORT.read_bytes()).hexdigest(),
              layout=dict(previous['layout'], detail=['x_D', 'pressure_ratio', 'K', 'kgm3', 'mps'],
                          cycles=['cycle', 'end_m', 'peak_departure', 'weak_count']), cases=results)
####


def table(report):
  rows = []
  for point, data in report['cases'].items():
    keys = data['runs'][0]['scores'].keys()
    for r in data['runs']:
      grid = r.get('grid', {})
      m, q = r['settings'], grid.get('mixed', {})
      row = dict(point=point, trial=r['label'], input_sha256=r['input_sha256'], stop=r['stop'],
                 reason=r.get('reason'), rings=m['rings'], march_cfl=m['cfl'])
      for k in ('mixed_handoff_diameters', 'buffer_diameters', 'axial_refinement', 'first_order_columns',
                'pseudo_cfl', 'accelerate'):
        row[k] = m.get(k)
      ####
      for k in ('iterations', 'stationary_residual', 'maximum_flux_error', 'maximum_local_enthalpy_deviation',
                'subsonic_stations', 'minimum_outgoing_axial_mach'):
        row[k] = q.get(k)
      ####
      row.update(minimum_axial_mach=grid.get('minimum_axial_mach'), local_stagnation_excess=r.get('local_stagnation_excess'),
                 maximum_cycle_change=r.get('maximum_cycle_change'), cells=r.get('still', {}).get('cells'))
      for wind in ('still', 'wind'):
        for k in ('pressure_end_m', 'ten_path_m', 'ten_width_m', 'path_m', 'width_m', 'balance_error_bound'):
          row[wind+'_'+k] = r.get(wind, {}).get(k)
        ####
      ####
      for k in keys:
        row['rms_'+k] = r.get('scores', {}).get(k, {}).get('rms')
      ####
      rows.append(row)
    ####
  ####
  columns = dict.fromkeys(key for row in rows for key in row)
  return csv_text([{**columns, **row} for row in rows])
####


def render(report):
  text = TEMPLATE.read_text(encoding='utf-8')
  if text.count('::CHECK::') != 1:
    raise ValueError('Missing mixed survey data marker')
  ####
  return text.replace('::CHECK::', thx.as_json(report).replace('</', '<\\/'))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  report = comparison()
  for dest, result in ((REPORT, thx.as_json(report)), (TABLE, table(report)), (PAGE, render(report))):
    if args.check:
      if result != dest.read_text(encoding='utf-8'):
        raise ValueError('Stale mixed comparison '+dest.name)
      ####
    else:
      dest.write_text(result, encoding='utf-8')
    ####
  ####
  print('Checked the two off-design jets against Raman and available PIV observations.')
####


if __name__ == '__main__':
  main()
####
