"""Resolve oblique turns on three mixed-layer grids and compare cold-jet upstream reach."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from math import isclose
import os

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_source import ObliqueTurnCase, discharge
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_gas import audit_gas
from exhaust_plume.products.plume_inventory import upwind_extents
from scripts import coverage_turnback as turn, validate_oblique_counterflow as photos
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text

RESOLUTION = COVERAGE/'turnback_resolution_v1.csv'
CAMERA = photos.COMPARISON.with_name('turnback_comparison.csv')
LEVELS = ((64, 641), (128, 1281), (256, 2561))
METRICS = ('turn_m', 'maximum_center_x_m', 'maximum_edge_x_m', 'final_drift_m', 'final_center_x_m',
           'ten_end_m', 'ten_width_m', 'maximum_diameter_m', 'final_length_m', 'shock_end_m')


def _trial(case, core) -> dict:
  flow, status = turn.attempt(case, core)
  row = dict(input_sha256=canonical_digest(case), status=status, production_claim_allowed=False)
  if flow is None:
    return row
  ####
  terminal = turn._terminal(flow)
  checks = audit_gas(flow)
  regions = concentration_regions(flow)
  reach = upwind_extents(flow, regions)
  ten = next(c for c in regions if c.mass_fraction == .1)
  bound = max([flow.audit.maximum_error, 1.e-11]+[v for k, v in checks.items() if k != 'occupied_states'])
  if bound > 1.e-7:
    raise ValueError('Unbalanced turn on the mixed grid')
  ####
  return _round(dict(row, **{k: terminal[k] for k in METRICS if k in terminal},
                     ten_end_m=ten.last_arc_m, ten_width_m=ten.maximum_diameter_m,
                     maximum_diameter_m=float(2.*flow.sections.radius_m.max()),
                     final_length_m=flow.end_m, shock_end_m=flow.shock_end_m,
                     upwind_total_edge_m=reach['upwind_edge_m'], turn_radius_ratio=flow.audit.maximum_turn_radius_ratio,
                     balance_bound=bound, occupied_states=checks['occupied_states']))
####


def evaluate(group):
  key, controls, _ = group
  if not controls:
    return []
  ####
  still = turn.wind._launch(controls[0])
  rows = []
  for speed in turn.SPEEDS:
    for n, m in LEVELS:
      case = turn.configuration(still.case.with_mixing_resolution(n, m), speed)
      if discharge(case) != still.core.source:
        raise ValueError('A layer trial modified the discharge')
      ####
      rows.append(dict(setting=key, axial_mps=-speed, crosswind_mps=turn.OBLIQUE, nodes=n, tail_stations=m,
                       **_trial(case, still.core)))
    ####
  ####
  return rows
####


def camera():
  """The marker is photographed spray. The calculation measures a gas region."""
  out = []
  for p in photos.observations():
    for n, m in LEVELS:
      before = photos.conditions(p, n, m)
      x, y, z = before.wind_mps
      case = ObliqueTurnCase.from_still(before.still_case(), -x, crosswind_mps=(y, z))
      core = solve_core(case, discharge(case))
      if core.source.branch != 'unchoked' or not isclose(core.source.diameter_m, photos.DIAMETER, rel_tol=1.e-9):
        raise ValueError('Changed photographed nozzle')
      ####
      measured = _trial(case, core)
      row = dict(p, nodes=n, tail_stations=m, input_sha256=canonical_digest(case), status=measured['status'],
                 production_claim_allowed=False)
      if measured['status'] == 'mixed-to-thresholds':
        scale = core.source.diameter_m
        row.update({name.removesuffix('_m')+'_D': round(measured[name]/scale, 6)
                    for name in ('turn_m', 'upwind_total_edge_m', 'maximum_center_x_m', 'maximum_edge_x_m', 'final_length_m')})
        row.update(turn_radius_ratio=measured['turn_radius_ratio'], balance_bound=measured['balance_bound'])
      ####
      out.append(row)
    ####
  ####
  return out
####


def assemble(results, *, path=turn.CASES):
  with path.open(encoding='utf-8', newline='') as stream:
    records = list(csv.DictReader(stream))
  ####
  original = {(r['setting'], float(r['axial_mps'])): r for r in records if r['case_id']}
  if len(original) != 369*len(turn.SPEEDS):
    raise ValueError('Incomplete coupled reference')
  ####
  rows = []
  seen = set()
  for batch in results:
    if not batch:
      continue
    ####
    if len(batch) != len(LEVELS)*len(turn.SPEEDS):
      raise ValueError('Missing level of layer resolution')
    ####
    for speed, start in zip(turn.SPEEDS, range(0, len(batch), len(LEVELS)), strict=True):
      group = batch[start:start+len(LEVELS)]
      label = group[0]['setting'], -speed
      if label in seen or label not in original:
        raise ValueError('Repeated or unknown transverse control')
      ####
      seen.add(label)
      ref = original[label]
      for row, (n, m) in zip(group, LEVELS, strict=True):
        if (row['nodes'] != n or row['tail_stations'] != m or row['production_claim_allowed']
            or row['setting'] != label[0] or row['axial_mps'] != -speed or row['crosswind_mps'] != turn.OBLIQUE
            or ((row['status'] == 'mixed-to-thresholds') != bool(row.get('final_length_m')))):
          raise ValueError('Missing turn or inconsistent mixed grid')
        ####
        if n == 128:
          if row['status'] != ref['status'] or row['input_sha256'] != ref['input_sha256']:
            raise ValueError('Changed primary grid')
          ####
          for k in (*METRICS, 'upwind_total_edge_m'):
            if ref[k] and not isclose(float(ref[k]), row[k], abs_tol=1.e-9, rel_tol=1.e-7):
              raise ValueError('Changed '+k)
            ####
          ####
        ####
      ####
      rows.extend(group)
    ####
  ####
  if seen != set(original):
    raise ValueError('Missing a resolution comparison')
  ####
  return {RESOLUTION: csv_text(turn.wind._columns(rows)), CAMERA: csv_text(turn.wind._columns(camera()))}
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  groups = list(turn.wind.air.groups())
  workers = max(1, int(os.environ.get('PLUME_STUDY_WORKERS', '1')))
  if workers == 1:
    files = assemble(map(evaluate, groups))
  else:
    with ProcessPoolExecutor(max_workers=workers) as pool:
      files = assemble(pool.map(evaluate, groups))
    ####
  ####
  for path, text in files.items():
    if args.check:
      if text != path.read_text(encoding='utf-8'):
        raise ValueError('Stale resolution comparison at '+path.name)
      ####
    else:
      path.write_text(text, encoding='utf-8')
    ####
  ####
####


if __name__ == '__main__':
  main()
####
