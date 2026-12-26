"""Survey the circular-section limit of the weak internal-shock discharges.

These are geometric limits of an exploratory model. A rejected sweep
never supplies a plume field, mesh, length, or pressure endpoint.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, replace
from math import hypot, isclose, pi, sqrt

import numpy as np

from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import (
  PlumeFlow, SweepOverlapError, _equations, _layers, _trajectory, solve_full_plume,
)
from exhaust_plume.models.plume.full_profile import radial_layer
from exhaust_plume.models.plume.full_source import BendLimitedMixing, Discharge, FullPlumeCase, discharge
from exhaust_plume.products._visual_full import full_preview, full_record, render_full_html, source_record
from exhaust_plume.products.plume_concentration import concentration_regions
from scripts.coverage_full import FIXTURE, _region_columns, _round, _source_columns, full_cases
from scripts.coverage_matrix import COVERAGE, csv_text

ANCHORS = {0: 'still', 1: 'light', 5: 'breeze', 50: 'wind'}
RESOLUTIONS = (161, 641, 1281)


@dataclass(frozen=True)
class TurnCheck:
  """Local folding test and the independent disk separation certificate."""

  stations_requested: int
  separated: bool
  lip_ratio: float
  largest_ratio: float
  first_fold_over_d: float | None
  lip_limit_mps: float

  @property
  def usable(self) -> bool:
    return self.separated and self.largest_ratio < 1.
  ####
####


def lip_turn(case: FullPlumeCase, source: Discharge) -> tuple[float, float]:
  """Return radius times curvature at the lip and the speed giving unity.

  At b=0 the section is uniform, pressure matched and axial. If
  z = rho_a/rho_e * (W/j)^2, then (pi*k*R/2)^2 = A*z+C^2*z^2
  for A = (pi * shear * initial_development)^2. Use the positive root.
  """
  if isinstance(case.mixing, BendLimitedMixing):
    raise ValueError('The lip diagnostic requires the unrestricted entrainment model')
  ####
  if source.branch not in ('unchoked', 'internal-shock') or source.pressure_Pa != case.ambient_pressure_Pa:
    raise ValueError('This lip test requires a pressure-matched subsonic discharge')
  ####
  m = case.mixing
  rho_a = case.ambient_pressure_Pa/(case.ambient_gas.specific_gas_constant_JpkgK*case.ambient_temperature_K)
  density_ratio = rho_a/source.density_kgpm3
  j = source.impulse_mps
  z = density_ratio*(case.wind_speed/j)**2
  a, c = (pi*m.shear_coefficient*m.initial_development)**2, m.crossflow_coefficient
  critical = pi*pi/(2*(a+hypot(a, pi*c)))
  return 2/pi*sqrt(z*(a+c*c*z)), j*sqrt(critical/density_ratio)
####


def inspect_turn(case: FullPlumeCase) -> tuple[TurnCheck, PlumeFlow | None]:
  """Use the trajectory derivative at each native station, including the lip.

  The normal-disk map has Jacobian 1 - curvature * offset on the inside
  of a bend. Its local test alone does not prove global separation.
  """
  source = discharge(case)
  lip, limit = lip_turn(case, source)
  try:
    flow = solve_full_plume(case)
  except SweepOverlapError:
    flow = None
  ####
  if flow is None:
    # Recover only the inputs to the fold diagnostic. Never expose an
    # ambiguous field or replace the failed sweep by another shape.
    core = solve_core(case, source)
    arc, center, b, scale, _ = _trajectory(case, core)
    fields = _layers(case, core, arc, center, b, scale)
    profile = radial_layer(case, source, fields)
    if profile:
      fields = replace(fields, radius_m=profile.outer_radius_m[:, -1])
    ####
  else:
    fields = flow.sections
    b = fields.entrained_kgps/source.mass_flow_kgps
    if not flow.end_m or flow.audit.maximum_error > 1.e-7:
      raise ValueError('Failed weak-discharge balance or endpoint')
    ####
  ####
  # theta = atan(b W/j). The right-hand side is d(s/D)/d(log(1+b)).
  _, rhs = _equations(case, source)
  diameter, w, j = source.diameter_m, case.wind_speed, source.impulse_mps
  ds = np.array([rhs(q, (s, 0., 0.))[0] for q, s in zip(np.log1p(b), fields.arc_m/diameter, strict=True)])
  ratio = (fields.radius_m/diameter)*(w*j/(j*j+(b*w)**2))*(1+b)/ds
  if not np.all(np.isfinite(ratio)) or not isclose(float(ratio[0]), lip, abs_tol=1.e-10, rel_tol=1.e-9):
    raise ValueError('Local curvature differs from the uniform lip result')
  ####
  folded = np.flatnonzero(ratio >= 1.)
  first = float(fields.arc_m[folded[0]]/diameter) if len(folded) else None
  check = TurnCheck(case.tail_stations, flow is not None, lip, float(ratio.max()), first, limit)
  return check, flow if check.usable else None
####


def wind_case(base: FullPlumeCase, speed: int, stations: int = RESOLUTIONS[0]) -> FullPlumeCase:
  suffix = ANCHORS.get(speed, f'w{speed}')
  return base.model_copy(update={
    'case_id': base.case_id+'-'+suffix, 'wind_mps': (0., float(speed), 0.), 'tail_stations': stations,
  })
####


def weak_sources():
  """Find reservoir launches where a turn at 50 m/s fails the certificate."""
  fixture = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  for suite, _, base in full_cases(fixture.march):
    if suite != 'reservoir' or discharge(base).branch not in ('unchoked', 'internal-shock'):
      continue
    ####
    try:
      solve_full_plume(wind_case(base, 50))
    except SweepOverlapError:
      yield base
    ####
  ####
####


def turn_status(checks: list[TurnCheck]) -> str:
  """Require a separate certificate on every mesh before exporting a field."""
  if all(c.usable for c in checks):
    return 'unique'
  ####
  if any(c.usable for c in checks):
    return 'grid-sensitive'
  ####
  if all(c.lip_ratio >= 1. for c in checks):
    return 'lip-fold'
  ####
  if all(c.largest_ratio >= 1. for c in checks):
    return 'downstream-fold'
  ####
  return 'uncertified'
####


def _record(base, wind, checks, flow, last, plots):
  case = wind_case(base, wind)
  status = turn_status(checks)
  if status == 'unique':
    if flow is None or flow.case != case:
      raise ValueError('Missing or mismatched primary flow')
    ####
    regions = concentration_regions(flow)
    record = full_record(flow, regions=regions)
    del record['claim_limits']
    for key in ('mass', 'momentum', 'energy', 'exhaust'):
      record['audit'][key] = max(record['audit'][key], 1.e-11)
    ####
    record['plot'] = len(plots)
    plots.append(full_preview(flow, regions=regions))
  else:
    record = source_record(case, discharge(case))
    record.update(route='rejected', stop='unresolved-sweep', wind_coupled=False, section_count=0, region_count=0,
                  wave_count=None, cells=[], shock_end_m=None, plume_end_m=None, plot=None)
  ####
  row = _source_columns(case, record, discharge(case), 'turns', None, base.case_id, '')
  del row['group']
  row.update(in_main_study=wind in ANCHORS, turn_result=status, highest_verified_wind_mps=last,
             lip_limit_mps=checks[0].lip_limit_mps, lip_curvature_ratio=checks[0].lip_ratio)
  for check in checks:
    n = check.stations_requested
    row[f'separated_{n}'] = check.separated
    row[f'peak_curvature_ratio_{n}'] = check.largest_ratio
    row[f'first_fold_over_d_{n}'] = check.first_fold_over_d
  ####
  if status == 'unique':
    shape = record['retained']
    row.update(plume_end_m=record['plume_end_m'], axial_m=shape['axial_reach_m'], crosswind_drift_m=shape['crosswind_drift_m'],
               max_diameter_m=shape['maximum_diameter_m'], volume_m3=shape['volume_m3'],
               relative_error_bound=max(record['audit'][key] for key in ('mass', 'momentum', 'energy', 'exhaust')))
    row.update(_region_columns(record['concentration_regions']))
    for key, values in record['ranges'].items():
      row[f'min_{key}'], row[f'max_{key}'] = values
    ####
  ####
  config = record.pop('config')
  record['turn'] = {'status': status, 'highest_verified_wind_mps': last, 'checks': list(map(asdict, checks))}
  return _round(row), dict(_round(record), config=config, source_id=base.case_id, suite='turns')
####


def sweep(base, plots):
  candidates = []
  for wind in range(51):
    check, primary = inspect_turn(wind_case(base, wind))
    checks = [check, *(inspect_turn(wind_case(base, wind, n))[0] for n in RESOLUTIONS[1:])]
    candidates.append((checks, primary))
  ####
  passed = [w for w, (checks, _) in enumerate(candidates) if turn_status(checks) == 'unique']
  if not passed or passed != list(range(len(passed))) or passed[-1] >= 50:
    raise ValueError(f'Review the measured speed bands for {base.case_id}')
  ####
  for wind, (checks, primary) in enumerate(candidates):
    yield _record(base, wind, checks, primary, passed[-1], plots)
  ####
####


def build():
  rows, records, plots = [], [], []
  for base in weak_sources():
    for row, record in sweep(base, plots):
      rows.append(row)
      records.append(record)
    ####
  ####
  if not plots or len({r['case_id'] for r in records}) != len(rows):
    raise ValueError('Empty or duplicate wind study')
  ####
  return {
    COVERAGE/'wind_limits_v1.csv': csv_text(rows),
    COVERAGE/'wind_limits.html': render_full_html(records, plots),
  }
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Check fresh solves without writing')
  args = parser.parse_args()
  for path, data in build().items():
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != data:
        raise SystemExit(f'{path.name} is stale. Run python3 -m scripts.coverage_turns')
      ####
    else:
      path.write_text(data, encoding='utf-8', newline='\n')
    ####
  ####
  print('Wind limits, three station counts and offline viewer are synchronized.')
####


if __name__ == '__main__':
  main()
####
