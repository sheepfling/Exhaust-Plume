"""Re-solve the example pair through mixing at each of seven pressure stops.

The 64-ring survey holds the rest of the solution fixed. This separate
check changes the actual length of the reference core and reruns the
moving geometry, all ten pressure tests and the full mixing field.
"""

from __future__ import annotations

import argparse
import csv
import json
from math import isclose, isfinite

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import _couple, coupled_decay_distance
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from scripts import coverage_decay as decay
from scripts.coverage_adjustment import MEASURES, audited_parts
from scripts.coverage_full import PRESSURE_KEYS, _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_refined import published
from scripts.coverage_resolution import LEVELS, METRICS
from scripts.coverage_shapes import guide

PAIR = ('T2-A2-G2-under-still', 'T2-A2-G2-under-wind')
OUTPUT = COVERAGE/'decay_coupled_v1.csv'
TRIALS = (*PRESSURE_KEYS, *decay.fine.FINE)


def calculate(sources, rule):
  """Only the unmixed march can be shared across wind settings."""
  tolerance, persistence = rule
  a, b = sources
  if (a.model_dump(exclude={'wind_mps', 'case_id'}) != b.model_dump(exclude={'wind_mps', 'case_id'})
      or (a.wind_speed, b.wind_speed) != (0., 50.) or a.march.rings != 64):
    raise ValueError('Need the same nozzle, gas, atmosphere and numerics at both wind speeds')
  ####
  cases = [v.with_pressure_decay(pressure_tolerance=tolerance, persistence_cells=persistence) for v in sources]
  core = solve_core(cases[0], discharge(cases[0]))
  if (core.route != 'train' or len(core.grids) != len(TRIALS) or any(
      g.stop != decay.fine.DECAY or g.minimum_axial_mach <= 1. or g.maximum_flux_error > 1.e-7 for g in core.grids)):
    raise ValueError(f'Example pressure claims incomplete at {rule}')
  ####
  records = []
  for name, cfg in zip(PAIR, cases, strict=True):
    if core.source != discharge(cfg):
      raise ValueError('Wind changed the reference discharge')
    ####
    flow = _couple(cfg, core)
    residual, regions = audited_parts(flow)
    peaks = [c.peak_departure_ratio for c in core.cells]
    if (not flow.shock_end_m or decay.first_decay(peaks, tolerance, persistence) != len(core.cells)
        or core.cells[-1].weak_count != persistence):
      raise ValueError('Coupled control did not reach the stopping rule')
    ####
    info = dict(case_id=name, input_digest_sha256=canonical_digest(cfg), pressure_tolerance=tolerance,
                persistence_cells=persistence, crosswind_mps=cfg.wind_speed, cells=len(core.cells),
                pressure_path_m=flow.shock_end_m, balance_error_bound=residual,
                trial_flux_error_bound=max(1.e-11, max(g.maximum_flux_error for g in core.grids)))
    for g in core.grids:
      if g.reference_decay_m is None:
        raise ValueError('Unconfirmed control pressure trial')
      ####
      suffix = str(g.rings)+('_half' if g.step_divisor == 2 else '')
      info['cells_'+suffix] = g.cells
      info['path_'+suffix+'_m'] = coupled_decay_distance(cfg, g.rings, g.reference_decay_m)
    ####
    for part in regions:
      records.append(_round(dict(**info, at_least=part['at_least'] or 0., **{k: part[k] for k in MEASURES})))
    ####
  ####
  return records
####


def inputs(rows):
  records = {r['case_id']: r for r in rows if r['case_id'] in PAIR}
  configs = []
  for name in PAIR:
    entry = records[name]
    cfg = FullPlumeCase.model_validate_json(json.dumps(entry['input']), strict=True)
    if (entry['route'] != 'train' or canonical_digest(cfg) != entry['input_digest_sha256']
        or cfg.with_pressure_checks(extended=True) != cfg or len(cfg.verification_rings) != len(TRIALS)-1
        or cfg.profile is None or cfg.profile.nodes != 128 or cfg.tail_stations != 1281):
      raise ValueError('Invalid full plume control at '+name)
    ####
    configs.append(cfg)
  ####
  return configs
####


def confirm(rows, limits, trials):
  """Check reference predictions and the original gas inventories against the guide."""
  cfg = dict(zip(PAIR, inputs(rows), strict=True))
  cases = {r['case_id']: r for r in rows if r['case_id'] in PAIR}
  controls = {(v['case_id'], float(v['pressure_tolerance']), int(v['persistence_cells'])):
              (int(v['cells']), float(v['path_m'])) for v in limits if v['case_id'] in PAIR}
  complete = {(n, *rule, level) for n in PAIR for rule in decay.RULES for level in LEVELS}
  total = len(complete)
  grids = {}
  for trial in trials:
    name = trial['case_id']
    tolerance, count = float(trial['pressure_tolerance']), int(trial['persistence_cells'])
    level = float(trial['at_least'])
    key = (name, tolerance, count)
    if (*key, level) not in complete:
      raise ValueError('Unexpected or repeated pressure rule')
    ####
    complete.remove((*key, level))
    adjusted = cfg[name].with_pressure_decay(pressure_tolerance=tolerance, persistence_cells=count)
    cells, path = controls[key]
    if (int(trial['cells']) != cells or not isclose(float(trial['pressure_path_m']), path, rel_tol=2.e-7)
        or not isclose(float(trial['path_64_m']), path, rel_tol=2.e-7) or int(trial['cells_64']) != cells
        or trial['input_digest_sha256'] != canonical_digest(adjusted)
        or not 0 <= float(trial['balance_error_bound']) <= 1.e-7
        or not 0 <= float(trial['trial_flux_error_bound']) <= 1.e-7):
      raise ValueError('Failed pressure prediction at '+name)
    ####
    counts = [int(trial[f'cells_{g}']) for g in TRIALS]
    paths = [float(trial[f'path_{g}_m']) for g in TRIALS]
    if (grids.setdefault(key, (counts, paths)) != (counts, paths) or min(counts) < count
        or any(not isfinite(distance) or distance <= 0. for distance in paths)
        or float(trial['crosswind_mps']) != adjusted.wind_speed):
      raise ValueError('Inconsistent pressure grids at '+name)
    ####
    if any(not isfinite(float(trial[k])) or float(trial[k]) < 0. for k in MEASURES):
      raise ValueError('Invalid gas or geometry at '+name)
    ####
    if (tolerance, count) == decay.REFERENCE:
      reference = cases[name]['regions'][LEVELS.index(level)]
      if any(float(trial[k]) != reference[METRICS.index(k)] for k in MEASURES):
        raise ValueError('Changed guide inventory at '+name)
      ####
    ####
  ####
  if complete:
    raise ValueError('Missing pressure control')
  ####
  for rule in decay.RULES:
    still, wind = (grids[(name, *rule)] for name in PAIR)
    if still[0] != wind[0] or any(b >= a for a, b in zip(still[1], wind[1], strict=True)):
      raise ValueError('Wind changed the reference count or failed to shorten the path')
    ####
  ####
  return total
####


def guide_data(rows, limits, trials):
  """Bind the ten trial ranges and each concentration to the corresponding full run."""
  trials = list(trials)
  confirm(rows, limits, trials)
  by_case = {(v['case_id'], float(v['pressure_tolerance']), int(v['persistence_cells']), float(v['at_least'])): v for v in trials}
  paired = {}
  for name in PAIR:
    paired[name] = []
    for limit, cycles in decay.RULES:
      fields = [by_case[name, limit, cycles, level] for level in LEVELS]
      counts = [int(fields[0][f'cells_{g}']) for g in TRIALS]
      paths = [float(fields[0][f'path_{g}_m']) for g in TRIALS]
      paired[name].append(dict(cells=[min(counts), max(counts)], path=[min(paths), max(paths)],
                               regions=[{k: float(v[k]) for k in MEASURES} for v in fields]))
    ####
  ####
  return paired
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  rows = published(guide())
  pair = inputs(rows)
  results = [q for rule in decay.RULES for q in calculate(pair, rule)]
  with decay.OUTPUT.open(encoding='utf-8') as source:
    confirm(rows, csv.DictReader(source), results)
  ####
  text = csv_text(results)
  if args.check:
    if OUTPUT.read_text(encoding='utf-8') != text:
      raise ValueError('Changed pressure coupling control')
    ####
  else:
    OUTPUT.write_text(text, encoding='utf-8')
  ####
  print(f'Confirmed {len(results)} inventories for {len(decay.RULES)} pressure rules in still air and wind.')
####


if __name__ == '__main__':
  main()
####
