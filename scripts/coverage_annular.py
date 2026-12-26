"""Reproduce WP3-T from the supported nozzle sources, independently of the scaled train."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

from exhaust_plume.models.shock_train import AnnularSettings, AnnularStop, solve_annular_train
from exhaust_plume.products._visual_train import TrainCase, train_preview, train_record
from scripts.coverage_probes import _exit, study_cases

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures/products/visual_train_v1.json'


def _published(values):
  return {k: float(f'{v:.8g}') if isinstance(v, float) else v for k, v in values.items()}
####


def _statistics(case_id, result):
  e = result.exit_state
  x = result.shock_train_end_x_m
  errors = result.fluxes.max_relative_errors
  # Publish bounds, never platform-specific roundoff noise below 1e-12.
  return _published(dict(
    case_id=case_id, rings=result.settings.rings, radial_relaxation=result.settings.radial_relaxation,
    pressure_tolerance=result.settings.pressure_tolerance, persistence_cells=result.settings.persistence_cells,
    cell_cap=result.settings.max_cells, stop=result.stop.value, cells=len(result.cells),
    handoffs=max(0, len(result.cells)-1), stations=len(result.sections.x_m), rejected_steps=result.rejected_steps,
    last_station_x_m=float(result.sections.x_m[-1]), shock_train_end_x_m=x,
    shock_train_end_over_D=None if x is None else x/(2*e.radius_m),
    last_peak_departure=result.cells[-1].peak_departure_ratio if result.cells else None,
    total_pressure_out_in=result.cells[-1].outlet_total_pressure_Pa/e.total_pressure_Pa if result.cells else None,
    inlet_mass_flow_kgps=e.mass_flow_rate_kgps,
    inlet_axial_thrust_N=e.mass_flow_rate_kgps*e.axial_velocity_mps + (e.static_pressure_Pa-result.ambient_pressure_Pa)*e.area_m2,
    inlet_energy_flow_W=e.mass_flow_rate_kgps*e.gas.specific_heat_pressure_JpkgK*e.total_temperature_K,
    mass_error_bound=max(errors[0], 1.e-12), thrust_error_bound=max(errors[1], 1.e-12),
    energy_error_bound=max(errors[2], 1.e-12), production_allowed='no',
  ))
####


def _solve(case, settings):
  result = solve_annular_train(_exit(case), case.ambient_pressure_Pa, settings, pressure_match_rtol=case.pressure_match_rtol)
  if any(cell.outlet_total_pressure_Pa > cell.inlet_total_pressure_Pa*(1+1.e-7) for cell in result.cells):
    raise ValueError(f'Review cell total-pressure gain for {case.case_id}')
  ####
  return result
####


def run_annular_study(points, groups, *, on_profile=None):
  source = TrainCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  fine = source.march
  coarse = AnnularSettings.model_validate({**fine.model_dump(), 'rings': fine.rings//2})
  eligible = {p['case_id']: p['group'] for p in points if p['partition'] == 'unique'}
  similar = defaultdict(list)
  for _, case in study_cases():
    if case.case_id in eligible:
      e = _exit(case)
      # Sort by exact dimensionless inputs so the solver can reuse work
      # across the three throat sizes. Reintegrate each set of SI fields.
      similar[(e.gas.gamma, e.mach, e.static_pressure_Pa/case.ambient_pressure_Pa)].append(case)
    ####
  ####
  records, plots, runs, cycles, refinement = [], [], [], [], []
  # The switching sonic case, the largest count change, and the CLI example.
  targets = {'T1-A1-G2-P1', 'T1-A2-G3-P2', source.first_cell.case_id}
  by_group = defaultdict(list)
  for family in similar.values():
    for i, case in enumerate(family):
      small = _solve(case, coarse)
      result = _solve(case, fine)
      if on_profile is not None:
        on_profile(case.case_id, result)
      ####
      group = eligible.pop(case.case_id)
      run = dict(
        _statistics(case.case_id, result), group=group, coarse_rings=coarse.rings,
        coarse_cells=len(small.cells), coarse_stop=small.stop.value,
        coarse_end_x_m=_published({'x': small.shock_train_end_x_m})['x'],
      )
      runs.append(run)
      by_group[group].append(run)
      if i == 0:
        plots.append(train_preview(result))
      ####
      record = train_record(TrainCase(first_cell=case, march=fine), result)
      if case.case_id in targets:
        grid = [_statistics(case.case_id, small), _statistics(case.case_id, result)]
        for rings in (3*fine.rings//2, 2*fine.rings):
          settings = AnnularSettings.model_validate({**fine.model_dump(), 'rings': rings})
          grid.append(_statistics(case.case_id, _solve(case, settings)))
        ####
        refinement.extend(grid)
        record['refinement'] = grid
      ####
      record['cells'] = [_published(cell) for cell in record['cells']]
      record['max_relative_errors'] = {k: max(v, 1.e-12) for k, v in record['max_relative_errors'].items()}
      records.append(dict(_published(record), plot=len(plots)-1, coarse_cells=len(small.cells),
                          coarse_stop=small.stop.value, coarse_rings=coarse.rings))
      cycles.extend(dict(case_id=case.case_id, **_published(asdict(c))) for c in result.cells)
    ####
  ####
  if eligible:
    raise ValueError('Unaccounted first-cell source in annular study')
  ####
  for row in groups:
    cases = by_group.pop(row['id'], [])
    finished = sum(r['stop'] == AnnularStop.DECAY.value for r in cases)
    row.update(
      march_outputs=finished, march_attempts=len(cases), march_cells=sum(r['cells'] for r in cases),
      march=('Unrun' if not row['points'] else 'No waves' if row['expansion'] == 'matched' else
             'Blocked' if not cases else 'Limited' if not finished else 'Decay' if finished == row['points'] else 'Mixed'),
    )
  ####
  if by_group:
    raise ValueError('Missing annular operating groups')
  ####
  controls = []
  for rate in (0., fine.radial_relaxation/2, fine.radial_relaxation, fine.radial_relaxation*2):
    # Same finite budget for all controls. A run reaching the cap has no decay distance.
    control = AnnularSettings.model_validate({**fine.model_dump(), 'radial_relaxation': rate, 'max_cells': 32})
    controls.append(_statistics(source.first_cell.case_id, _solve(source.first_cell, control)))
  ####
  if {r['case_id'] for r in refinement} != targets:
    raise ValueError('Missing station refinement control')
  ####
  return runs, cycles, controls, records, plots, refinement
####


def march_summary(runs):
  complete = [r for r in runs if r['stop'] == AnnularStop.DECAY.value]
  sonic = sum(r['stop'] == AnnularStop.SONIC.value for r in runs)
  stable = sum(r['coarse_stop'] == r['stop'] and r['coarse_cells'] == r['cells'] for r in complete)
  different = sum(r['coarse_stop'] != r['stop'] for r in runs)
  count = [r['cells'] for r in complete]
  settings = runs[0]
  error = max(r[k] for r in runs for k in ('mass_error_bound', 'thrust_error_bound', 'energy_error_bound'))
  return (
    f"At {settings['rings']} rings, {len(complete)} of {len(runs)} mapped exits reach the pressure criterion "
    f"({min(count)}–{max(count)} cells). {sonic} encounter the axial sonic limit. "
    f"The march carries {sum(r['handoffs'] for r in runs):,} full cell interfaces. "
    f"Relative mass, thrust and energy errors stay at or below {error:g} across all retained sections. "
    f"At {settings['coarse_rings']} and {settings['rings']} rings, {stable} of {len(complete)} completed cases agree on cell count. "
    f"The stop reason changes for {different} exits."
  )
####
