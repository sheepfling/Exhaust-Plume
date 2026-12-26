"""Reproduce the early-cycle spacing comparison at ten choked air-jet settings.

Only --pdf reads the external measurements and recomputes the aggregate
scores. A source-free --check regenerates all model predictions and checks
their binding to the recorded comparison. It does not rescore the paper.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from itertools import product
import json
from math import pi, sqrt
import os
from pathlib import Path
import re
import subprocess

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import ThroatConfiguration
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import coupled_decay_distance
from exhaust_plume.models.plume.full_source import ConvergentNozzle, FullPlumeCase, PlumeMixing, SonicStart, discharge
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text

SUPPLEMENT = COVERAGE.parent/'validation'/'supplements'/'mercier_sonic_spacing_v1'
PROTOCOL = SUPPLEMENT/'protocol.json'
PREDICTIONS = SUPPLEMENT/'predictions.csv'
RESULTS = SUPPLEMENT/'comparison.json'


def _extract(path: Path, p: dict) -> dict[float, float]:
  """Join setting points to spatial periods only at equal Mach labels."""
  if sha256(path.read_bytes()).hexdigest() != p['source_pdf_sha256']:
    raise ValueError('Expected the archived Lyon thesis identified by the protocol')
  ####
  entries = []
  for page, title in zip(p['pdf_pages_one_based'], ('TABLE 2.', 'TABLE 5.'), strict=True):
    text = subprocess.run(['pdftotext', '-layout', '-f', str(page), '-l', str(page), str(path.resolve()), '-'],
                          capture_output=True, encoding='utf-8', check=True).stdout
    if title not in text:
      raise ValueError('Missing table caption on page '+str(page))
    ####
    rows = [line.split() for line in text.split(title)[0].splitlines() if re.match(r'^\s*1\.\d\d\s', line)]
    if len({r[0] for r in rows}) != 10 or len(rows) != 10:
      raise ValueError('Incomplete or repeated experimental setting')
    ####
    entries.append(rows)
  ####
  settings, spacing = entries
  by_mach = {r[0]: (int(r[2]), float(r[-1])) for r in spacing}
  targets = {}
  for row, ratio, periods in zip(settings, p['reservoir_ratios'], p['periods'], strict=True):
    if float(row[1]) != ratio or by_mach.get(row[0], (None, None))[0] != periods:
      raise ValueError('Measured pressure or shock index differs from protocol')
    ####
    if periods is not None:
      targets[ratio] = by_mach[row[0]][1]
    ####
  ####
  return targets
####


def _solve(job):
  """Return the launched case and reference endpoint for alternate core mappings."""
  p, ratio, periods, grid, drop = job
  diameter = p['diameter_m']
  march = SonicStart(
    rings=grid, sonic_log_density_drop=drop, cfl=p['cfl'], max_cells=p['max_cells'], max_steps=p['max_steps'],
    pressure_tolerance=p['pressure_tolerance'], persistence_cells=p['persistence_cells'], radial_relaxation=p['radial_relaxation'],
  )
  geom = ConvergentNozzle(family='circular-convergent', throat=ThroatConfiguration(area_m2=pi*diameter**2/4))
  case = FullPlumeCase(
    case_id=f'sonic-spacing-{ratio}-{grid}-{drop}', geometry=geom, gas=CaloricallyPerfectGas.dry_air(),
    total_pressure_Pa=p['ambient_pressure_Pa']*ratio, ambient_pressure_Pa=p['ambient_pressure_Pa'],
    total_temperature_K=p['total_temperature_K'], ambient_temperature_K=p['ambient_temperature_K'], march=march,
    mixing=PlumeMixing(**{key: p[key] for key in (
      'shear_coefficient', 'initial_development', 'development_diameters', 'core_radius_exponent',
    )}),
  )
  if case.gas.gamma != p['gamma']:
    raise ValueError('Expected air at the specified heat capacity ratio')
  ####
  core = solve_core(case, discharge(case))
  evidence, = core.grids
  if evidence.sonic is None:
    raise ValueError('Missing sonic launch audit')
  ####
  values = {
    'reservoir_ratio': ratio, 'periods': periods, 'rings': grid, 'log_density_drop': drop, 'stop': core.stop,
    'complete_cells': len(core.cells), 'unmixed_period_over_D': None, 'coupled_period_over_D': None,
    'max_relative_flux_error_bound': max(evidence.maximum_flux_error, 1.e-11),
    'maximum_local_stagnation_excess': max(evidence.sonic.maximum_local_stagnation_excess, 1.e-11),
  }
  end = None
  if periods is not None and len(core.cells) >= periods:
    end = core.cells[periods-1].end_x_m
    values['unmixed_period_over_D'] = end/(periods*diameter)
    values['coupled_period_over_D'] = coupled_decay_distance(case, grid, end)/(periods*diameter)
  ####
  return case, end, values
####


def _run(job):
  return _round(_solve(job)[2])
####


def predictions(p):
  jobs = [(p, ratio, n, g, h) for ratio, n in zip(p['reservoir_ratios'], p['periods'], strict=True)
          for g, h in product(p['radial_grids'], p['log_density_drops'])]
  workers = max(1, min(2, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return list(pool.map(_run, jobs))
  ####
####


def score(p, runs, targets):
  """Pair complete predictions without assigning a best case to a failed launch."""
  trials = list(product(p['radial_grids'], p['log_density_drops']))
  lookup = {(r['reservoir_ratio'], r['rings'], r['log_density_drop']): r for r in runs}
  settings = [k for k, n in zip(p['reservoir_ratios'], p['periods'], strict=True) if n is not None]
  if len(lookup) != len(runs) or len(lookup) != len(p['reservoir_ratios'])*len(trials) or set(settings) != set(targets):
    raise ValueError('Counts, setting labels or grids disagree')
  ####
  primary = (p['primary_grid'], p['primary_drop'])
  tested = {t: [k for k in settings if lookup[(k, *t)]['coupled_period_over_D'] is not None] for t in trials}
  common = [k for k in settings if all(k in tested[t] for t in trials)]

  def metrics(key):
    field = key+'_period_over_D'
    if not common:
      return None
    ####
    errors = [lookup[(k, *primary)][field]-targets[k] for k in common]
    covered = 0
    for k in common:
      y = [lookup[(k, *t)][field] for t in trials]
      covered += min(y) <= targets[k] <= max(y)
    ####
    n = len(common)
    return {
      'mean_error_D': sum(errors)/n, 'rms_error_D': sqrt(sum(e*e for e in errors)/n),
      'mean_absolute_relative_error': sum(abs(e)/targets[k] for e, k in zip(errors, common, strict=True))/n,
      'shorter': sum(e < 0. for e in errors), 'longer': sum(e > 0. for e in errors),
      'inside_numerical_span': covered,
    }
  ####

  return _round({
    'matched_settings': len(targets), 'scored_ratios': common,
    'unresolved_ratios': [k for k in settings if k not in common],
    'primary_complete': len(tested[primary]),
    'coverage': [{'rings': t[0], 'log_density_drop': t[1], 'complete': len(rows)} for t, rows in tested.items()],
    'coupled': metrics('coupled'), 'unmixed': metrics('unmixed'),
  })
####


def binding(p, data: str):
  return {
    'protocol_sha256': sha256(PROTOCOL.read_bytes()).hexdigest(), 'source_sha256': p['source_pdf_sha256'],
    'predictions_sha256': sha256(data.encode()).hexdigest(), 'production_claim_allowed': False,
  }
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Check fresh calculations without writing')
  parser.add_argument('--pdf', type=Path, help='Also read the source tables and recompute aggregate errors')
  args = parser.parse_args()
  p = json.loads(PROTOCOL.read_bytes())
  if not args.check and not args.pdf:
    parser.error('Use --pdf to regenerate both outputs, or --check to verify the predictions offline')
  ####
  targets = _extract(args.pdf, p) if args.pdf else None
  rows = predictions(p)
  data = csv_text(rows)
  expected = binding(p, data)
  if targets:
    expected.update(score(p, rows, targets))
  ####
  if args.check:
    result = json.loads(RESULTS.read_bytes())
    if (PREDICTIONS.read_text(encoding='utf-8') != data or any(result.get(k) != v for k, v in expected.items())
        or (targets and result != expected)):
      raise SystemExit('Stale sonic spacing comparison')
    ####
  else:
    PREDICTIONS.write_text(data, encoding='utf-8', newline='\n')
    RESULTS.write_text(json.dumps(expected, indent=2, allow_nan=False)+'\n', encoding='utf-8')
  ####
  print('Verified spacing predictions and scores against the paper.' if targets
        else 'Verified spacing predictions and source binding. Use --pdf to recompute the scores.')
####


if __name__ == '__main__':
  main()
####
