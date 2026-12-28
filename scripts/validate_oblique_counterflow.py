"""Compare projected extents of the forward solution to eight oblique cold-jet photographs.

Brightness of the water tracer has no specified conversion to exhaust mass
fraction. Report coordinates and sensitivity without fitting a contour.
"""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from math import cos, isclose, pi, radians, sin, sqrt
from pathlib import Path

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.counterflow import CounterflowCase, solve_counterflow
from exhaust_plume.models.plume.full_source import FullPlumeCase
from exhaust_plume.products.plume_concentration import CONCENTRATIONS, concentration_regions
from exhaust_plume.products.plume_gas import audit_gas
from exhaust_plume.products.plume_inventory import upwind_extents
from scripts.coverage_matrix import csv_text
from scripts.digitize_margason_counterflow import PANELS, PHOTOS

INPUT = Path(__file__).resolve().parents[1]/'fixtures/products/visual_full_v1.json'
COMPARISON = PHOTOS.with_name('oblique_comparison.csv')
DIGEST = 'af6e803c5a9274807c16ea73ac3266141dd9aa7b12a08bd1b7e41206f067689d'
DIAMETER = .0254
LEVELS = ((64, 641), (128, 1281), (256, 2561))


def observations():
  data = PHOTOS.read_bytes()
  if sha256(data).hexdigest() != DIGEST:
    raise ValueError('Changed photographic measurements')
  ####
  rows = list(csv.DictReader(data.decode('ascii').splitlines()))
  if len(rows) != 9*len(PANELS):
    raise ValueError('Incomplete photographs')
  ####
  for name, angle, ratio, q, *_ in PANELS:
    readings, tested = {}, set()
    for row in rows:
      if row['panel'] != name:
        continue
      ####
      key = float(row['median_window_D']), float(row['brightness_fraction'])
      if (int(row['angle_deg']) != angle or float(row['effective_ratio']) != ratio
          or float(row['jet_dynamic_over_atmospheric']) != q or key in tested):
        raise ValueError('Changed operating point for '+name)
      ####
      tested.add(key)
      if row['status'] == 'read':
        readings[key] = float(row['upstream_D'])
      elif row['status'] not in ('cropped', 'fragment') or row['upstream_D']:
        raise ValueError('Unexpected reading status at '+name)
      ####
    ####
    if (len(readings) < 8 or (.55, .5) not in readings or tested != {(d, t) for d in (.45, .55, .65) for t in (.4, .5, .6)}
        or not 0. < min(readings.values()) <= max(readings.values()) < 10.):
      raise ValueError('Missing reading sensitivity for '+name)
    ####
    yield dict(panel=name, angle_deg=angle, effective_ratio=ratio, jet_dynamic_over_atmospheric=q,
               accepted_readings=len(readings), photo_D=readings[.55, .5], min_photo_D=min(readings.values()), max_photo_D=max(readings.values()))
  ####
####


def conditions(point, nodes, stations):
  """Choose reference p and T to reproduce both reported ratios at equal exit and ambient density."""
  base = FullPlumeCase.model_validate_json(INPUT.read_bytes(), strict=True)
  data = base.model_dump()
  p, t = 101325., 300.
  q, gamma = point['jet_dynamic_over_atmospheric'], base.gas.gamma
  speed = sqrt(2.*q*base.gas.specific_gas_constant_JpkgK*t)
  tr = 1.+(gamma-1.)*q/gamma
  data.update(case_id=f"TN-D-4919-{point['panel']}-{nodes}-{stations}", ambient_temperature_K=t, ambient_pressure_Pa=p,
              total_temperature_K=t*tr, total_pressure_Pa=p*tr**(gamma/(gamma-1.)), wind_mps=(0., 0., 0.),
              tail_stations=stations, verification_rings=())
  data['geometry'] = dict(throat=data['geometry']['throat'], family='circular-convergent', geometry_id='one-inch')
  data['geometry']['throat'].update(area_m2=pi*DIAMETER**2/4., profile_id='one-inch-throat')
  data['profile'].update(nodes=nodes, concentration_edges=CONCENTRATIONS)
  case = FullPlumeCase.model_validate(data)
  w = point['effective_ratio']*speed
  angle = radians(point['angle_deg'])
  return CounterflowCase.from_still(case, -cos(angle)*w, crosswind_mps=(sin(angle)*w, 0.))
####


def measure(point, nodes, stations):
  case = conditions(point, nodes, stations)
  flow = solve_counterflow(case).flow
  e = flow.core.source
  fields = flow.sections
  a = flow.audit
  d = e.diameter_m
  q = .5*e.density_kgpm3*e.impulse_mps**2/case.ambient_pressure_Pa
  balance = max(a.mass, a.energy, a.momentum, a.exhaust)
  gas = max(v for k, v in audit_gas(flow).items() if k != 'occupied_states')
  if (e.branch != 'unchoked' or flow.completed_cells or flow.end_m is not None
      or flow.stop not in ('counterflow-speed-limit', 'counterflow-section-limit')
      or not isclose(case.wind_speed/e.impulse_mps, point['effective_ratio'], rel_tol=1.e-9)
      or not isclose(d, DIAMETER, rel_tol=1.e-9) or not isclose(e.temperature_K, case.ambient_temperature_K, rel_tol=1.e-9)
      or not isclose(q, point['jet_dynamic_over_atmospheric'], rel_tol=1.e-9) or not 0. <= max(gas, balance) <= 1.e-7):
    raise ValueError('Inconsistent discharge, inventory or flow for '+case.case_id)
  ####
  extents = upwind_extents(flow, concentration_regions(flow))
  edge = extents['upwind_edge_m']
  contours = [r['upwind_edge_m'] for r in extents['upwind_contours']]
  if not 0. < contours[0] <= contours[1] <= contours[2] <= contours[3] <= edge*(1.+1.e-7):
    raise ValueError('Incorrect order of projected contours')
  ####
  # Evaluate whether the turning station is present using the tangent, independent of the coordinates.
  passed = fields.tangent[-1]@case.wind_mps > 1.e-7*case.wind_speed
  if bool(passed) == extents['upwind_center_at_cut']:
    raise ValueError('Inconsistent upwind turn at '+case.case_id)
  ####
  return dict(point, nodes=nodes, tail_stations=stations, input_sha256=canonical_digest(case),
              speed_ratio=round(1./point['effective_ratio'], 5), jet_Mach=round(e.mach, 6),
              stop=flow.stop, path_D=round(float(fields.arc_m[-1]/d), 6), center_turned=bool(passed),
              center_upwind_D=round(extents['upwind_center_m']/d, 6), edge_upwind_D=round(edge/d, 6),
              **{f'edge_{int(100*f)}pct_D': round(x/d, 6) for f, x in zip(CONCENTRATIONS, contours, strict=True)},
              balance_bound=max(1.e-11, float(f'{1.001*balance:.5g}')), gas_bound=max(1.e-11, float(f'{1.001*gas:.5g}')),
              production_claim_allowed=False)
####


def compare():
  return [measure(q, n, m) for q in observations() for n, m in LEVELS]
####


def published():
  """Use only the archived levels and the unchanged gas and camera inputs."""
  data = list(observations())
  with COMPARISON.open(encoding='utf-8', newline='') as stream:
    rows = list(csv.DictReader(stream))
  ####
  jobs = [(p, n, m) for p in data for n, m in LEVELS]
  expected = ('center_upwind_D', 'edge_upwind_D', 'edge_50pct_D', 'edge_10pct_D', 'edge_5pct_D', 'edge_1pct_D')
  result = []
  for record, (p, n, m) in zip(rows, jobs, strict=True):
    cfg = conditions(p, n, m)
    item = dict(p, nodes=n, tail_stations=m, input_sha256=canonical_digest(cfg))
    if (any(record[k] != str(v) for k, v in item.items()) or record['production_claim_allowed'] != 'False'
        or record['center_turned'] not in ('True', 'False')
        or record['stop'] not in ('counterflow-speed-limit', 'counterflow-section-limit')):
      raise ValueError('Stale oblique gas or camera inputs')
    ####
    values = {k: float(record[k]) for k in (*expected, 'path_D', 'speed_ratio', 'jet_Mach', 'balance_bound', 'gas_bound')}
    if (not all(0. < x < float('inf') for x in values.values()) or max(values['balance_bound'], values['gas_bound']) > 1.e-7
        or not values['edge_50pct_D'] <= values['edge_10pct_D'] <= values['edge_5pct_D'] <= values['edge_1pct_D'] <= values['edge_upwind_D']
        or values['center_upwind_D'] > min(values['edge_upwind_D'], values['path_D'])):
      raise ValueError('Invalid archived oblique projection')
    ####
    result.append(dict(item, **values, stop=record['stop'], center_turned=record['center_turned'] == 'True',
                       production_claim_allowed=False))
  ####
  return result
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  data = csv_text(compare())
  if args.check:
    if COMPARISON.read_text(encoding='utf-8') != data:
      parser.error('Stale oblique spray comparison')
    ####
  else:
    COMPARISON.write_text(data, encoding='utf-8')
  ####
####


if __name__ == '__main__':
  main()
####
