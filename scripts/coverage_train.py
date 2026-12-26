"""Separate the first-cell construction, train closure and pressure cutoff audits."""

from __future__ import annotations

from dataclasses import replace
import json
from math import isclose, isfinite, pi
from pathlib import Path

from exhaust_plume import AmbientInput, derive_ambient_state
from exhaust_plume.models.shock_cells import ShockCellSolveConfig, solve_shock_cells
from exhaust_plume.models.shock_train import ShockTrainTerminationPolicy, solve_shock_train
from scripts.coverage_probes import _exit, study_cases
from scripts.validate_cj_uej_component import CJRunConfiguration, _case_from_metadata
from scripts.validate_shock_train_component import _calibration, _policy

REPORT = Path(__file__).resolve().parents[1] / 'docs/validation/shock_train_component_validation_v1.json'


def handoff_checks(probes):
  """Test the actual basic solver and separately screen the display's terminal disk."""
  seed = _calibration()
  mapped = {p['case_id']: p['region_data']['partition'] for p in probes if p['partition'] == 'unique'}
  for _, case in study_cases():
    if case.case_id not in mapped:
      continue
    ####
    partition = mapped.pop(case.case_id)
    state = _exit(case)
    pa = case.ambient_pressure_Pa
    gas = case.gas
    ambient = derive_ambient_state(AmbientInput(pressure_Pa=pa, temperature_K=case.ambient_temperature_K), gas)
    config = ShockCellSolveConfig(
      exit=state, ambient=ambient, expansion_characteristics=case.expansion_characteristics,
      compression_characteristics=case.compression_characteristics, pressure_match_rtol=case.pressure_match_rtol,
    )
    basic = [solve_shock_cells(config.model_copy(update={'max_cells': n})) for n in (1, 3, 64)]
    train = solve_shock_train(basic[0], seed, ShockTrainTerminationPolicy())

    # The display's last triangle has one axial state on the full radial
    # end face. Test a circular, adiabatic, non-entraining streamtube with
    # external pressure pa. The raw train solver does not use this disk.
    z = partition['zones'][-1]
    (x, radius), _, end = z['polygon_xr_m']
    if (z['region_label'] != 'Centerline Compression Exit' or tuple(end) != (x, 0.)
        or radius <= 0 or x != max(p[0] for p in partition['outline_xr_m'])):
      raise ValueError(f'Review terminal disk geometry for {case.case_id}')
    ####
    pressure = z['static_pressure_Pa']
    speed = gas.velocity_mps(z['mach'], z['static_temperature_K'])
    area = pi * radius**2
    mass = area * z['density_kgpm3'] * speed
    thrust = mass * speed + (pressure - pa) * area
    inlet = state.mass_flow_rate_kgps * state.axial_velocity_mps + (state.static_pressure_Pa - pa) * pi * state.radius_m**2
    cp = gas.specific_heat_pressure_JpkgK
    power = mass * (cp * z['static_temperature_K'] + speed**2 / 2)
    ratios = {
      'mass_out_in': mass / state.mass_flow_rate_kgps,
      'axial_thrust_out_in': thrust / inlet,
      'energy_out_in': power / (state.mass_flow_rate_kgps * cp * case.total_temperature_K),
      'stagnation_pressure_out_in': gas.total_pressure_from_static(z['mach'], pressure) / case.total_pressure_Pa,
      'terminal_pressure_over_ambient': pressure / pa,
    }
    if not all(isfinite(value) and value > 0 for value in ratios.values()):
      raise ValueError(f'Invalid terminal disk for {case.case_id}')
    ####
    yield {
      'case_id': case.case_id, 'exit_mach': f'{state.mach:.9g}',
      **{f'basic_cells_at_cap_{n}': len(r.cells) for n, r in zip((1, 3, 64), basic, strict=True)},
      'seed_id': seed.calibration_id, 'train_cells': train.cell_count, 'train_stop': train.termination_reason.value,
      **{k: f'{v:.10g}' for k, v in ratios.items()},
    }
  ####
  if mapped:
    raise ValueError('First-cell handoff missing from the nozzle sweep')
  ####
####


def cutoff_checks():
  """Replay the committed near-sonic adapter with only the indicated policy changes."""
  report = json.loads(REPORT.read_bytes())
  source = report['case']
  diameter = source['exit_diameter_m']
  first, inputs = _case_from_metadata({'case': {
    'exit_diameter_m': diameter,
    'nozzle_pressure_ratio': source['source_nozzle_pressure_ratio_p0_over_pa'],
    'ideally_expanded_jet_mach': source['source_ideally_expanded_jet_mach'],
  }}, CJRunConfiguration())
  seed = _calibration()
  if (report['claim_status'] != 'not_accepted' or seed.calibration_id != report['solver']['calibration_id']
      or inputs.keys() != source.keys() or any(not isclose(inputs[k], source[k], rel_tol=1e-12) for k in source)):
    raise ValueError('Reconcile the shock-train reference case and claim before publishing')
  ####
  baseline = _policy(diameter)
  for cutoff, limit in ((.01, 3), (.005, baseline.max_cells), (.01, baseline.max_cells),
                        (.02, baseline.max_cells), (.05, baseline.max_cells)):
    policy = replace(baseline, epsilon_oscillation=cutoff, epsilon_mean_pressure=cutoff, max_cells=limit)
    train = solve_shock_train(first, seed, policy)
    last = train.cells[-1].metrics
    yield {
      'case_id': report['benchmark_id'], 'seed_id': seed.calibration_id, 'claim_status': report['claim_status'],
      'pressure_tolerance': cutoff, 'persistence_cells': policy.persistence_cells, 'max_cells': limit,
      'max_axial_distance_m': policy.max_axial_distance_m, 'cells': train.cell_count,
      'last_end_over_D': f'{last.end_x_m / diameter:.6g}', 'stop': train.termination_reason.value,
      'last_amplitude_ratio': f'{last.pressure_oscillation_ratio:.8g}',
      'last_mean_residual': f'{last.mean_pressure_residual:.8g}', 'last_core_mach': f'{last.core_mach:.8g}',
    }
  ####
####


def train_summary(rows):
  """Keep closure applicability and conservation separate from polygon quality."""
  mach = [float(r['exit_mach']) for r in rows]
  errors = [abs(float(r['mass_out_in']) - 1) for r in rows]
  one = sum(all(r[f'basic_cells_at_cap_{n}'] == 1 for n in (1, 3, 64)) for r in rows)
  rejected = sum(r['train_stop'] == 'model-validity-exceeded' for r in rows)
  low, high = _calibration().applicable_mach_range
  return (
    f"The basic solver returns one cell at caps of 1, 3 and 64 for {one} of {len(rows)} mapped exits. "
    f"Exit Mach ranges from {min(mach):.2f} to {max(mach):.2f}. The experimental train seed covers "
    f"Mach {low:.1f} to {high:.1f} and rejects {rejected} of these exits. "
    f"Treating the display outlet as a uniform disk without entrainment gives absolute mass-flow errors "
    f"of {min(errors):.2%} to {max(errors):.2%} relative to the nozzle."
  )
####
