"""Generate source-bound WP-07 sensitivity and refinement evidence.

Run from the repository root with
``python scripts/generate_whitepaper_sensitivity.py``. The experiments use
the checked-in whitepaper demonstration cases and report numerical or
caller-input sensitivity, not external physical validation.
"""

from __future__ import annotations

import argparse
import csv
from copy import deepcopy
from dataclasses import replace
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
from math import exp, isclose, log
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = REPO_ROOT / 'src'
if str(SOURCE_ROOT) not in sys.path:
  sys.path.insert(0, str(SOURCE_ROOT))
####
CASE_PATH = REPO_ROOT / 'fixtures' / 'whitepaper' / 'figure_cases_v1.json'
STUDY_PATH = REPO_ROOT / 'fixtures' / 'whitepaper' / 'sensitivity_cases_v1.json'
REQUIREMENTS_LOCK = REPO_ROOT / 'docs' / 'whitepaper' / 'requirements.lock'
MANIFEST_SCHEMA = 'exhaust-plume.whitepaper.sensitivity-manifest@2'
PNG_METADATA = {'Software': 'Exhaust-Plume whitepaper sensitivity workflow'}


def _json(path: Path) -> dict[str, Any]:
  value = json.loads(path.read_text(encoding='utf-8'))
  if not isinstance(value, dict):
    raise ValueError(f'{path} must contain a JSON object')
  ####
  return value
####


def _sha256(path: Path) -> str:
  digest = hashlib.sha256()
  with path.open('rb') as stream:
    for block in iter(lambda: stream.read(1024 * 1024), b''):
      digest.update(block)
    ####
  ####
  return digest.hexdigest()
####


def _repo_path(path: Path) -> str:
  try:
    return path.resolve().relative_to(REPO_ROOT).as_posix()
  except ValueError:
    return str(path.resolve())
  ####
####


def _write_json(path: Path, value: Mapping[str, Any]) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(
    json.dumps(value, allow_nan=False, ensure_ascii=True, indent=2, sort_keys=True) + '\n',
    encoding='utf-8',
  )
  return path
####


def _write_csv(path: Path, fieldnames: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  with path.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction='raise', lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
  ####
  return path
####


def _matplotlib() -> tuple[Any, Any]:
  try:
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
  except ImportError as error:
    raise RuntimeError('Sensitivity figures require Matplotlib; install with `python -m pip install -e ".[plot]"`.') from error
  ####
  matplotlib.rcParams.update({
    'font.size': 9,
    'axes.grid': True,
    'grid.alpha': 0.22,
    'figure.dpi': 160,
    'savefig.dpi': 160,
  })
  return plt, matplotlib
####


def _save_figure(figure: Any, path: Path) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  figure.savefig(path, dpi=160, metadata=PNG_METADATA)
  import matplotlib.pyplot as plt
  plt.close(figure)
  return path
####


def _curved_problem(config: Mapping[str, Any]) -> tuple[Any, Any]:
  from exhaust_plume.models.plume.curved_plume_state import (
    AmbientState,
    CurvedPlumeSource,
  )

  ambient_config = config['ambient']
  ambient = AmbientState.fromIdealGas(
    velocity_mps=np.asarray(ambient_config['velocity_mps'], dtype=float),
    pressure_Pa=float(ambient_config['pressure_Pa']),
    temperature_K=float(ambient_config['temperature_K']),
    specific_heat_JpkgK=float(ambient_config['specific_heat_JpkgK']),
    gas_constant_JpkgK=float(ambient_config['gas_constant_JpkgK']),
  )
  source_config = config['source']
  source = CurvedPlumeSource(
    position_m=np.asarray(source_config['position_m'], dtype=float),
    velocity_mps=np.asarray(source_config['velocity_mps'], dtype=float),
    mass_flow_kgps=float(source_config['mass_flow_kgps']),
    temperature_K=float(source_config['temperature_K']),
    static_pressure_Pa=float(source_config['static_pressure_Pa']),
    specific_heat_JpkgK=float(source_config['specific_heat_JpkgK']),
    gas_constant_JpkgK=float(source_config['gas_constant_JpkgK']),
    exhaust_mass_fraction=float(source_config['exhaust_mass_fraction']),
  )
  return ambient, source
####


def _solve_curved(
    config: Mapping[str, Any],
    *,
    max_step_m: float,
    relative_tolerance: float,
    absolute_tolerance: float,
) -> Any:
  from exhaust_plume.models.plume.curved_plume_closures import (
    ConstantEntrainment,
    CurvedPlumeOptions,
  )
  from exhaust_plume.models.plume.curved_plume_solver import solveCurvedPlume
  from exhaust_plume.models.plume.curved_plume_state import UniformAmbientField

  ambient, source = _curved_problem(config)
  return solveCurvedPlume(
    source=source,
    ambient_field=UniformAmbientField(ambient),
    entrainment_model=ConstantEntrainment(float(config['entrainment_kgpspm'])),
    options=CurvedPlumeOptions(
      max_arc_length_m=float(config['max_arc_length_m']),
      number_of_stations=int(config['number_of_stations']),
      relative_tolerance=relative_tolerance,
      absolute_tolerance=absolute_tolerance,
      max_step_m=max_step_m,
    ),
  )
####


def _curved_ode_study(
    output: Path,
    curve_case: Mapping[str, Any],
    study: Mapping[str, Any],
) -> tuple[list[Path], dict[str, Any]]:
  from exhaust_plume.models.plume.curved_plume_closures import CurvedPlumeTermination

  settings = study['curved_ode']
  reference_config = settings['reference']
  reference = _solve_curved(
    curve_case,
    max_step_m=float(reference_config['max_step_m']),
    relative_tolerance=float(reference_config['relative_tolerance']),
    absolute_tolerance=float(reference_config['absolute_tolerance']),
  )
  if reference.termination is not CurvedPlumeTermination.DOMAIN_LIMIT:
    raise RuntimeError('The curved ODE sensitivity reference did not reach its configured domain limit.')
  ####
  reference_arc = np.asarray([station.arc_length_m for station in reference.stations], dtype=float)
  reference_values = _curved_observables(reference.stations)
  run_results: list[tuple[float, Any, dict[str, np.ndarray]]] = []
  for max_step in settings['max_step_m']:
    result = _solve_curved(
      curve_case,
      max_step_m=float(max_step),
      relative_tolerance=float(curve_case['relative_tolerance']),
      absolute_tolerance=float(curve_case['absolute_tolerance']),
    )
    if result.termination is not CurvedPlumeTermination.DOMAIN_LIMIT:
      raise RuntimeError(f'Curved ODE max-step run {max_step} did not reach its configured domain limit.')
    ####
    arc = np.asarray([station.arc_length_m for station in result.stations], dtype=float)
    if arc.shape != reference_arc.shape or not np.array_equal(arc, reference_arc):
      raise RuntimeError('Curved ODE cases must share the same requested output stations.')
    ####
    run_results.append((float(max_step), result, _curved_observables(result.stations)))
  ####
  summary_rows: list[dict[str, Any]] = []
  station_rows: list[dict[str, Any]] = []
  for max_step, result, values in run_results:
    for metric, selected in values.items():
      reference_values_for_metric = reference_values[metric]
      absolute_difference = np.abs(selected - reference_values_for_metric)
      summary_rows.append({
        'record_type': 'trajectory_difference',
        'run_id': f'max-step-{max_step:g}m',
        'max_step_m': max_step,
        'relative_tolerance': float(curve_case['relative_tolerance']),
        'absolute_tolerance': float(curve_case['absolute_tolerance']),
        'metric': metric,
        'unit': _CURVED_METRIC_UNITS[metric],
        'max_abs_difference': float(np.max(absolute_difference)),
        'endpoint_abs_difference': float(absolute_difference[-1]),
        'reference_endpoint': float(reference_values_for_metric[-1]),
        'run_endpoint': float(selected[-1]),
        'function_evaluations': result.function_evaluations,
        'termination': result.termination.name,
        'balance_residual': '',
      })
    ####
    for index, arc_length in enumerate(reference_arc):
      row: dict[str, Any] = {'run_id': f'max-step-{max_step:g}m', 'max_step_m': max_step, 'arc_length_m': float(arc_length)}
      for metric, selected in values.items():
        row[f'{metric}_run'] = float(selected[index])
        row[f'{metric}_reference'] = float(reference_values[metric][index])
        row[f'{metric}_absolute_difference'] = float(abs(selected[index] - reference_values[metric][index]))
      ####
      station_rows.append(row)
    ####
    for name, unit, residual in _curved_balance_residuals(
        curve_case,
        result.stations[-1],
    ):
      summary_rows.append({
        'record_type': 'integrated_balance_residual',
        'run_id': f'max-step-{max_step:g}m',
        'max_step_m': max_step,
        'relative_tolerance': float(curve_case['relative_tolerance']),
        'absolute_tolerance': float(curve_case['absolute_tolerance']),
        'metric': name,
        'unit': unit,
        'max_abs_difference': '',
        'endpoint_abs_difference': '',
        'reference_endpoint': '',
        'run_endpoint': '',
        'function_evaluations': result.function_evaluations,
        'termination': result.termination.name,
        'balance_residual': residual,
      })
    ####
  ####
  summary_path = _write_csv(
    output / 'curved_ode_refinement.csv',
    ('record_type', 'run_id', 'max_step_m', 'relative_tolerance', 'absolute_tolerance', 'metric', 'unit', 'max_abs_difference', 'endpoint_abs_difference', 'reference_endpoint', 'run_endpoint', 'function_evaluations', 'termination', 'balance_residual'),
    summary_rows,
  )
  station_path = _write_csv(
    output / 'curved_ode_station_differences.csv',
    tuple(station_rows[0].keys()),
    station_rows,
  )
  plt, _ = _matplotlib()
  plotted_metrics = ('position_x_m', 'position_y_m', 'speed_mps', 'temperature_K', 'mass_flow_kgps', 'exhaust_mass_fraction_1')
  figure, axes = plt.subplots(2, 3, figsize=(10.4, 6.2))
  for axis, metric in zip(axes.flat, plotted_metrics, strict=True):
    for max_step, _result, values in run_results:
      errors = np.abs(values[metric] - reference_values[metric])
      positive = np.where(errors > 0.0, errors, np.nan)
      axis.plot(reference_arc, positive, linewidth=1.0, label=f'$h_{{max}}$={max_step:g} m')
    ####
    axis.set_yscale('log')
    axis.set_xlabel('Requested arc station $s$ [m]')
    axis.set_ylabel(f'Absolute difference [{_CURVED_METRIC_UNITS[metric]}]')
    axis.set_title(metric.replace('_', ' '))
  ####
  axes[0, 0].legend(fontsize=6, loc='best')
  figure.suptitle('Curved integral ODE: max-step sensitivity to a tighter numerical reference', y=.985, fontsize=11)
  figure.text(.5, .005, 'Same synthetic case; requested output stations fixed. Reference is numerical, not exact. No order/error-bound claim.', ha='center', fontsize=8)
  figure.tight_layout(rect=(0.0, 0.035, 1.0, .94))
  plot_path = _save_figure(figure, output / 'curved_ode_refinement.png')
  return [summary_path, station_path, plot_path], {
    'case_id': curve_case['case_id'],
    'requested_station_count': len(reference.stations),
    'reference': dict(reference_config),
    'runs': len(run_results),
    'refinement_parameter': 'SciPy solve_ivp max_step_m; requested t_eval grid held fixed',
    'balance_residual_definition': 'endpoint conserved state minus initial state plus/minus exact constant-ambient entrainment source integrated over configured arc length',
    'claim_ceiling': settings['claim_ceiling'],
  }
####


_CURVED_METRIC_UNITS = {
  'position_x_m': 'm',
  'position_y_m': 'm',
  'speed_mps': 'm s^-1',
  'temperature_K': 'K',
  'mass_flow_kgps': 'kg s^-1',
  'radius_m': 'm',
  'exhaust_mass_fraction_1': '1',
}


def _curved_observables(stations: Sequence[Any]) -> dict[str, np.ndarray]:
  return {
    'position_x_m': np.asarray([station.position_m[0] for station in stations], dtype=float),
    'position_y_m': np.asarray([station.position_m[1] for station in stations], dtype=float),
    'speed_mps': np.asarray([station.speed_mps for station in stations], dtype=float),
    'temperature_K': np.asarray([station.temperature_K for station in stations], dtype=float),
    'mass_flow_kgps': np.asarray([station.mass_flow_kgps for station in stations], dtype=float),
    'radius_m': np.asarray([station.radius_m for station in stations], dtype=float),
    'exhaust_mass_fraction_1': np.asarray([station.exhaust_mass_fraction for station in stations], dtype=float),
  }
####


def _curved_balance_residuals(config: Mapping[str, Any], endpoint: Any) -> tuple[tuple[str, str, float], ...]:
  ambient, source = _curved_problem(config)
  length = float(config['max_arc_length_m'])
  entrainment = float(config['entrainment_kgpspm'])
  mass_expected = source.mass_flow_kgps + entrainment * length
  momentum_expected = source.mass_flow_kgps * source.velocity_mps + entrainment * length * ambient.velocity_mps
  energy_expected = source.mass_flow_kgps * (
    source.specific_heat_JpkgK * source.temperature_K
    + .5 * float(source.velocity_mps @ source.velocity_mps)
  ) + entrainment * length * (
    ambient.specific_heat_JpkgK * ambient.temperature_K
    + .5 * float(ambient.velocity_mps @ ambient.velocity_mps)
  )
  exhaust_expected = source.exhaust_mass_flow_kgps
  return (
    ('mass_flow_endpoint_balance', 'kg s^-1', abs(endpoint.mass_flow_kgps - mass_expected)),
    ('momentum_endpoint_balance', 'N', float(np.linalg.norm(endpoint.momentum_flux_N - momentum_expected))),
    ('total_energy_endpoint_balance', 'W', abs(endpoint.total_energy_flow_W - energy_expected)),
    ('exhaust_tracer_endpoint_balance', 'kg s^-1', abs(endpoint.exhaust_mass_flow_kgps - exhaust_expected)),
  )
####


_CURVED_PARAMETER_METRICS = {
  'mass_flow_kgps': 'kg s^-1',
  'momentum_magnitude_N': 'N',
  'speed_mps': 'm s^-1',
  'temperature_K': 'K',
  'radius_m': 'm',
  'exhaust_mass_fraction_1': '1',
}


def _curved_parameter_observables(stations: Sequence[Any]) -> dict[str, np.ndarray]:
  base = _curved_observables(stations)
  return {
    'mass_flow_kgps': base['mass_flow_kgps'],
    'momentum_magnitude_N': np.asarray(
      [np.linalg.norm(station.momentum_flux_N) for station in stations],
      dtype=float,
    ),
    'speed_mps': base['speed_mps'],
    'temperature_K': base['temperature_K'],
    'radius_m': base['radius_m'],
    'exhaust_mass_fraction_1': base['exhaust_mass_fraction_1'],
  }
####


def _curved_parameter_sensitivity(
    output: Path,
    curve_case: Mapping[str, Any],
    settings: Mapping[str, Any],
) -> tuple[list[Path], dict[str, Any]]:
  from exhaust_plume.models.plume.curved_plume_closures import CurvedPlumeTermination

  baseline = _solve_curved(
    curve_case,
    max_step_m=float(curve_case['max_step_m']),
    relative_tolerance=float(curve_case['relative_tolerance']),
    absolute_tolerance=float(curve_case['absolute_tolerance']),
  )
  if baseline.termination is not CurvedPlumeTermination.DOMAIN_LIMIT:
    raise RuntimeError('Curved parameter sensitivity baseline did not reach its domain limit.')
  ####
  baseline_arc = np.asarray([station.arc_length_m for station in baseline.stations], dtype=float)
  baseline_values = _curved_parameter_observables(baseline.stations)
  multiplier_levels = tuple(float(value) for value in settings['mixture_input_multiplier'])
  entrainment_levels = tuple(float(value) for value in settings['entrainment_multiplier'])
  if 1.0 not in multiplier_levels or 1.0 not in entrainment_levels:
    raise ValueError('Every OAT multiplier list must contain the nominal value 1.0.')
  ####
  family_specs: list[tuple[str, str, tuple[float, ...], float]] = []
  nominal_entrainment = float(curve_case['entrainment_kgpspm'])
  family_specs.append((
    'entrainment_kgpspm',
    'entrainment_kgpspm',
    entrainment_levels,
    nominal_entrainment,
  ))
  for field_path in settings['mixture_inputs']:
    parent, field = str(field_path).split('.', maxsplit=1)
    nominal = float(curve_case[parent][field])
    family_specs.append((str(field_path), str(field_path), multiplier_levels, nominal))
  ####
  summary_rows: list[dict[str, Any]] = []
  station_rows: list[dict[str, Any]] = []
  endpoint_percent: dict[tuple[str, float, str], float] = {}
  for parameter, field_path, levels, nominal in family_specs:
    for multiplier in levels:
      varied_value = nominal * multiplier
      if multiplier == 1.0:
        result = baseline
      else:
        variant = deepcopy(curve_case)
        if parameter == 'entrainment_kgpspm':
          variant['entrainment_kgpspm'] = varied_value
        else:
          parent, field = field_path.split('.', maxsplit=1)
          variant[parent][field] = varied_value
        ####
        result = _solve_curved(
          variant,
          max_step_m=float(curve_case['max_step_m']),
          relative_tolerance=float(curve_case['relative_tolerance']),
          absolute_tolerance=float(curve_case['absolute_tolerance']),
        )
      ####
      if result.termination is not CurvedPlumeTermination.DOMAIN_LIMIT:
        raise RuntimeError(f'Curved parameter case {parameter}×{multiplier:g} did not reach its domain limit.')
      ####
      arc = np.asarray([station.arc_length_m for station in result.stations], dtype=float)
      if arc.shape != baseline_arc.shape or not np.array_equal(arc, baseline_arc):
        raise RuntimeError('OAT parameter runs must retain the same requested station grid.')
      ####
      values = _curved_parameter_observables(result.stations)
      for metric, selected in values.items():
        reference = baseline_values[metric]
        difference = selected - reference
        endpoint_scale = max(abs(float(reference[-1])), 1.0e-15)
        relative_endpoint_percent = 100.0 * float(difference[-1]) / endpoint_scale
        endpoint_percent[(parameter, multiplier, metric)] = relative_endpoint_percent
        summary_rows.append({
          'parameter': parameter,
          'parameter_multiplier_1': multiplier,
          'nominal_parameter_value': nominal,
          'varied_parameter_value': varied_value,
          'metric': metric,
          'unit': _CURVED_PARAMETER_METRICS[metric],
          'baseline_endpoint': float(reference[-1]),
          'varied_endpoint': float(selected[-1]),
          'endpoint_difference': float(difference[-1]),
          'endpoint_relative_difference_percent': relative_endpoint_percent,
          'maximum_absolute_station_difference': float(np.max(np.abs(difference))),
          'function_evaluations': result.function_evaluations,
          'termination': result.termination.name,
          'range_basis': str(settings['range_rationale']),
        })
      ####
      for station_index, arc_length in enumerate(baseline_arc):
        row: dict[str, Any] = {
          'parameter': parameter,
          'parameter_multiplier_1': multiplier,
          'nominal_parameter_value': nominal,
          'varied_parameter_value': varied_value,
          'station_index': station_index,
          'arc_length_m': float(arc_length),
        }
        for metric, selected in values.items():
          row[f'{metric}_varied'] = float(selected[station_index])
          row[f'{metric}_baseline'] = float(baseline_values[metric][station_index])
          row[f'{metric}_difference'] = float(selected[station_index] - baseline_values[metric][station_index])
        ####
        station_rows.append(row)
      ####
    ####
  ####

  summary_path = _write_csv(
    output / 'curved_integral_parameter_sensitivity.csv',
    (
      'parameter', 'parameter_multiplier_1', 'nominal_parameter_value',
      'varied_parameter_value', 'metric', 'unit', 'baseline_endpoint',
      'varied_endpoint', 'endpoint_difference', 'endpoint_relative_difference_percent',
      'maximum_absolute_station_difference', 'function_evaluations',
      'termination', 'range_basis',
    ),
    summary_rows,
  )
  station_path = _write_csv(
    output / 'curved_integral_parameter_station_differences.csv',
    tuple(station_rows[0].keys()),
    station_rows,
  )
  plt, _ = _matplotlib()
  parameter_labels = [
    'entrainment',
    'source temperature',
    'source $c_p$',
    'source $R$',
    'ambient temperature',
    'ambient $c_p$',
    'ambient $R$',
  ]
  parameters = [item[0] for item in family_specs]
  metric_panels = (
    ('mass_flow_kgps', 'Mass flow [kg s$^{-1}$]'),
    ('momentum_magnitude_N', 'Momentum magnitude [N]'),
    ('speed_mps', 'Speed [m s$^{-1}$]'),
    ('temperature_K', 'Temperature [K]'),
    ('radius_m', 'Equivalent radius [m]'),
    ('exhaust_mass_fraction_1', 'Exhaust-origin tracer fraction [1]'),
  )
  lower_by_parameter = {
    parameter: min(levels) for parameter, _field, levels, _nominal in family_specs
  }
  upper_by_parameter = {
    parameter: max(levels) for parameter, _field, levels, _nominal in family_specs
  }
  figure, axes = plt.subplots(2, 3, figsize=(12.2, 7.2), sharey=True)
  y = np.arange(len(parameters), dtype=float)
  for axis, (metric, label) in zip(axes.flat, metric_panels, strict=True):
    low_values = [
      endpoint_percent[(parameter, lower_by_parameter[parameter], metric)]
      for parameter in parameters
    ]
    high_values = [
      endpoint_percent[(parameter, upper_by_parameter[parameter], metric)]
      for parameter in parameters
    ]
    axis.barh(y - 0.18, low_values, height=0.34, color='#4c78a8', label='lower input')
    axis.barh(y + 0.18, high_values, height=0.34, color='#f28e2b', label='upper input')
    axis.axvline(0.0, color='#333333', linewidth=0.8)
    axis.set_title(label)
    axis.set_xlabel('Endpoint change from baseline [%]')
    axis.grid(axis='x', alpha=0.2)
    axis.set_yticks(y, labels=parameter_labels)
  ####
  axes.flat[0].legend(fontsize=7, loc='best')
  figure.suptitle('Curved integral: one-factor-at-a-time closure and mixture sensitivity', y=0.99)
  figure.text(
    0.5, 0.012,
    'Same 81 requested stations and numerical controls. Entrainment: 0.5×/2×; thermodynamic inputs: 0.9×/1.1×.\n'
    'Declared design-screening perturbations only; not probabilistic uncertainty, calibration bounds, or physical validation.',
    ha='center', va='bottom', fontsize=7.6,
  )
  figure.tight_layout(rect=(0.0, 0.09, 1.0, 0.94))
  plot_path = _save_figure(figure, output / 'curved_integral_parameter_sensitivity.png')
  return [summary_path, station_path, plot_path], {
    'case_id': curve_case['case_id'],
    'parameter_families': [item[0] for item in family_specs],
    'entrainment_multipliers': list(entrainment_levels),
    'mixture_input_multipliers': list(multiplier_levels),
    'requested_station_count': len(baseline.stations),
    'numerical_controls_fixed': {
      'max_step_m': float(curve_case['max_step_m']),
      'relative_tolerance': float(curve_case['relative_tolerance']),
      'absolute_tolerance': float(curve_case['absolute_tolerance']),
    },
    'range_rationale': str(settings['range_rationale']),
    'claim_ceiling': str(settings['claim_ceiling']),
  }
####


def _gray_transfer_result(gray_config: Mapping[str, Any], emissivity: float, absorption_scale: float) -> Any:
  from exhaust_plume.api.v1 import Pose, SPECTRAL_RAY_TRANSFER_V1, SpectralRayTransferRequest
  from exhaust_plume.geometry import SectionedTubeSupport
  from exhaust_plume.providers import GrayRayTransferDefinition, GrayRayTransferProvider
  from exhaust_plume.radiation import planck_spectral_radiance_W_m2_sr_m

  wavelengths = tuple(float(value) for value in gray_config['wavelengths_m'])
  support_data = gray_config['support']
  support = SectionedTubeSupport(
    frame_id=str(support_data['frame_id']),
    centers_m=tuple(tuple(float(value) for value in row) for row in support_data['centers_m']),
    radii_m=tuple(float(value) for value in support_data['radii_m']),
  )
  source = planck_spectral_radiance_W_m2_sr_m(
    wavelengths,
    float(gray_config['source_temperature_K']),
    emissivity=emissivity,
  )
  absorption = tuple(float(value) * absorption_scale for value in gray_config['absorption_coefficient_per_m'])
  definition = GrayRayTransferDefinition(
    frame_id=support.frame_id,
    support=support,
    wavelengths_m=wavelengths,
    source_function_w_sr_m=source,
    absorption_coefficient_per_m=absorption,
    asset_id=f"whitepaper-sensitivity:{gray_config['case_id']}:{emissivity:g}:{absorption_scale:g}",
  )
  rays = gray_config['rays']
  request = SpectralRayTransferRequest(
    ray_frame_id=support.frame_id,
    ray_origins_m=tuple(tuple(float(value) for value in ray['origin_m']) for ray in rays),
    ray_directions=tuple(tuple(float(value) for value in ray['direction']) for ray in rays),
    ray_t_min_m=tuple(float(gray_config['ray_t_min_m']) for _ in rays),
    ray_t_max_m=tuple(float(gray_config['ray_t_max_m']) for _ in rays),
    wavelengths_m=wavelengths,
  )
  session = GrayRayTransferProvider().create_session(definition=definition)
  try:
    snapshot = session.create_snapshot(
      time_s=0.0,
      source_pose=Pose(
        frame_id=support.frame_id,
        translation_m=(0.0, 0.0, 0.0),
        rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
      ),
      dynamic_state={'whitepaper_sensitivity_case_id': gray_config['case_id']},
      ambient_state={},
    )
    return snapshot.evaluate(SPECTRAL_RAY_TRANSFER_V1, request)
  finally:
    session.close()
  ####
####


def _gray_parameter_study(
    output: Path,
    gray_config: Mapping[str, Any],
    settings: Mapping[str, Any],
) -> tuple[list[Path], dict[str, Any]]:
  from exhaust_plume.radiation import planck_spectral_radiance_W_m2_sr_m

  rows: list[dict[str, Any]] = []
  source_by_emissivity: dict[float, tuple[float, ...]] = {}
  for emissivity in settings['emissivity']:
    selected_emissivity = float(emissivity)
    source_by_emissivity[selected_emissivity] = planck_spectral_radiance_W_m2_sr_m(
      tuple(float(value) for value in gray_config['wavelengths_m']),
      float(gray_config['source_temperature_K']),
      emissivity=selected_emissivity,
    )
  ####
  for emissivity in settings['emissivity']:
    for absorption_scale in settings['absorption_scale']:
      result = _gray_transfer_result(gray_config, float(emissivity), float(absorption_scale))
      for ray_index, ray in enumerate(gray_config['rays']):
        intervals = result.plume_intersection_t_m[ray_index]
        chord_length: float | None = None
        if intervals and intervals[0] is not None and intervals[1] is not None:
          chord_length = float(intervals[1] - intervals[0])
        ####
        for wavelength_index, wavelength in enumerate(gray_config['wavelengths_m']):
          tau = float(result.optical_depth[ray_index][wavelength_index])
          source_radiance = float(result.source_spectral_radiance[ray_index][wavelength_index])
          transmittance = float(result.background_transmittance[ray_index][wavelength_index])
          exact_transmittance = exp(-tau)
          exact_source = source_by_emissivity[float(emissivity)][wavelength_index] * (1.0 - exact_transmittance)
          if not isclose(transmittance, exact_transmittance, rel_tol=1.0e-12, abs_tol=1.0e-15):
            raise RuntimeError('Gray transfer provider disagrees with exact homogeneous transmission identity.')
          ####
          if not isclose(source_radiance, exact_source, rel_tol=1.0e-12, abs_tol=1.0e-12):
            raise RuntimeError('Gray transfer provider disagrees with exact homogeneous source identity.')
          ####
          rows.append({
            'emissivity_1': float(emissivity),
            'absorption_scale_1': float(absorption_scale),
            'ray_id': str(ray['ray_id']),
            'wavelength_m': float(wavelength),
            'wavelength_um': float(wavelength) * 1.0e6,
            'hit': bool(result.hit_mask[ray_index]),
            'chord_length_m': chord_length,
            'optical_depth_1': tau,
            'background_transmittance_1': transmittance,
            'source_radiance_W_m2_sr_m': source_radiance,
            'valid': bool(result.validity_mask[ray_index][wavelength_index]),
          })
        ####
      ####
    ####
  ####
  baseline = {
    (row['ray_id'], row['wavelength_m']): row
    for row in rows
    if row['emissivity_1'] == float(settings['baseline_emissivity'])
    and row['absorption_scale_1'] == float(settings['baseline_absorption_scale'])
  }
  for row in rows:
    reference = baseline[(row['ray_id'], row['wavelength_m'])]
    denominator = float(reference['source_radiance_W_m2_sr_m'])
    row['source_ratio_to_baseline_1'] = (
      float(row['source_radiance_W_m2_sr_m']) / denominator if denominator > 0.0 else ''
    )
    row['transmittance_difference_from_baseline_1'] = (
      float(row['background_transmittance_1']) - float(reference['background_transmittance_1'])
    )
  ####
  table = _write_csv(
    output / 'gray_transfer_parameter_sensitivity.csv',
    ('emissivity_1', 'absorption_scale_1', 'ray_id', 'wavelength_m', 'wavelength_um', 'hit', 'chord_length_m', 'optical_depth_1', 'background_transmittance_1', 'source_radiance_W_m2_sr_m', 'source_ratio_to_baseline_1', 'transmittance_difference_from_baseline_1', 'valid'),
    rows,
  )
  plt, _ = _matplotlib()
  ray_id = str(gray_config['rays'][0]['ray_id'])
  selected_wavelength = float(gray_config['wavelengths_m'][len(gray_config['wavelengths_m']) // 2])
  selected = [
    row for row in rows
    if row['ray_id'] == ray_id and row['wavelength_m'] == selected_wavelength
  ]
  figure, axes = plt.subplots(1, 2, figsize=(9.2, 4.2))
  for emissivity in settings['emissivity']:
    series = sorted((row for row in selected if row['emissivity_1'] == float(emissivity)), key=lambda row: row['absorption_scale_1'])
    axes[0].plot(
      [row['absorption_scale_1'] for row in series],
      [row['source_radiance_W_m2_sr_m'] for row in series],
      marker='o',
      label=f"$\\epsilon$={float(emissivity):g}",
    )
  ####
  base_e = float(settings['baseline_emissivity'])
  transmission_series = sorted((row for row in selected if row['emissivity_1'] == base_e), key=lambda row: row['absorption_scale_1'])
  axes[1].plot(
    [row['absorption_scale_1'] for row in transmission_series],
    [row['background_transmittance_1'] for row in transmission_series],
    marker='s',
    color='#4c78a8',
  )
  axes[0].set_xlabel('Absorption-coefficient scale [1]')
  axes[0].set_ylabel(r'Emergent source radiance [W m$^{-2}$ sr$^{-1}$ m$^{-1}$]')
  axes[0].set_title(f'Source term: {ray_id}, {selected_wavelength * 1.0e6:g} $\\mu$m')
  axes[0].legend(fontsize=8)
  axes[1].set_xlabel('Absorption-coefficient scale [1]')
  axes[1].set_ylabel('Background transmittance [1]')
  axes[1].set_title(f'Attenuation at $\\epsilon$={base_e:g}')
  figure.suptitle('Gray ray transfer: explicit emissivity and absorption sensitivity', y=.985, fontsize=11)
  figure.text(.5, .005, 'Synthetic caller inputs through the ray provider; parameter grid is not a probability model.', ha='center', fontsize=8)
  figure.tight_layout(rect=(0.0, .04, 1.0, .92))
  plot = _save_figure(figure, output / 'gray_transfer_parameter_sensitivity.png')
  return [table, plot], {
    'case_id': gray_config['case_id'],
    'emissivity_values': [float(value) for value in settings['emissivity']],
    'absorption_scales': [float(value) for value in settings['absorption_scale']],
    'baseline': {
      'emissivity_1': float(settings['baseline_emissivity']),
      'absorption_scale_1': float(settings['baseline_absorption_scale']),
    },
    'exact_transfer_identity_checked': 'tau=kappa*ell; T=exp(-tau); L_source=S*(1-exp(-tau))',
    'claim_ceiling': settings['claim_ceiling'],
  }
####


def _gray_signature_sampling_study(
    output: Path,
    curve_case: Mapping[str, Any],
    gray_config: Mapping[str, Any],
    settings: Mapping[str, Any],
) -> tuple[list[Path], dict[str, Any]]:
  from exhaust_plume.products.model_signature import (
    GrayRadiationProfile,
    ModelSignatureSampling,
    evaluate_model_signature,
  )
  from exhaust_plume.products.model_visualization import standardize_model_visualization
  from exhaust_plume.radiation import planck_spectral_radiance_W_m2_sr_m

  curve_result = _solve_curved(
    curve_case,
    max_step_m=float(curve_case['max_step_m']),
    relative_tolerance=float(curve_case['relative_tolerance']),
    absolute_tolerance=float(curve_case['absolute_tolerance']),
  )
  visualization = standardize_model_visualization(curve_result, section_count=33)
  wavelengths = tuple(float(value) for value in gray_config['wavelengths_m'])
  optical_profile = GrayRadiationProfile(
    wavelengths_m=wavelengths,
    source_function_w_sr_m=planck_spectral_radiance_W_m2_sr_m(
      wavelengths,
      float(gray_config['source_temperature_K']),
      emissivity=float(gray_config['emissivity']),
    ),
    absorption_coefficient_per_m=tuple(float(value) for value in gray_config['absorption_coefficient_per_m']),
    profile_id=str(gray_config['profile_id']),
  )
  directions = tuple(tuple(float(value) for value in row) for row in gray_config['sampling']['directions'])
  plane_margin = float(gray_config['sampling']['plane_margin_fraction'])
  results: dict[int, Any] = {}
  for count in settings['transverse_sample_count']:
    results[int(count)] = evaluate_model_signature(
      visualization,
      optical_profile,
      sampling=ModelSignatureSampling(
        source_to_observer_directions=directions,
        transverse_sample_count=int(count),
        plane_margin_fraction=plane_margin,
      ),
    )
  ####
  reference_count = int(settings['reference_count'])
  if reference_count not in results:
    raise ValueError('reference_count must be included in transverse_sample_count')
  ####
  reference = results[reference_count]
  rows: list[dict[str, Any]] = []
  for count, result in results.items():
    for direction_index, (values, masks, status) in enumerate(zip(
        result.spectral_radiant_intensity,
        result.validity_mask,
        result.direction_status,
        strict=True,
    )):
      for wavelength_index, wavelength in enumerate(wavelengths):
        valid = bool(masks[wavelength_index])
        reference_valid = bool(reference.validity_mask[direction_index][wavelength_index])
        comparable = valid and reference_valid
        difference = (
          abs(float(values[wavelength_index]) - float(reference.spectral_radiant_intensity[direction_index][wavelength_index]))
          if comparable
          else ''
        )
        rows.append({
          'transverse_sample_count': count,
          'rays_per_direction': count * count,
          'direction_index_0': direction_index,
          'direction_x_1': directions[direction_index][0],
          'direction_y_1': directions[direction_index][1],
          'direction_z_1': directions[direction_index][2],
          'direction_status': status.code.value,
          'wavelength_m': wavelength,
          'wavelength_um': wavelength * 1.0e6,
          'radiant_intensity_W_sr_m': float(values[wavelength_index]),
          'valid': valid,
          'reference_count': reference_count,
          'reference_radiant_intensity_W_sr_m': float(reference.spectral_radiant_intensity[direction_index][wavelength_index]),
          'reference_valid': reference_valid,
          'mask_matches_reference': valid == reference_valid,
          'abs_difference_from_reference_W_sr_m': difference,
        })
      ####
    ####
  ####
  table = _write_csv(
    output / 'gray_signature_sampling_sensitivity.csv',
    ('transverse_sample_count', 'rays_per_direction', 'direction_index_0', 'direction_x_1', 'direction_y_1', 'direction_z_1', 'direction_status', 'wavelength_m', 'wavelength_um', 'radiant_intensity_W_sr_m', 'valid', 'reference_count', 'reference_radiant_intensity_W_sr_m', 'reference_valid', 'mask_matches_reference', 'abs_difference_from_reference_W_sr_m'),
    rows,
  )
  grouped: dict[int, list[float]] = {}
  for row in rows:
    if row['abs_difference_from_reference_W_sr_m'] != '':
      grouped.setdefault(int(row['transverse_sample_count']), []).append(float(row['abs_difference_from_reference_W_sr_m']))
    ####
  ####
  plt, _ = _matplotlib()
  figure, axes = plt.subplots(1, 2, figsize=(9.2, 4.0))
  counts = [int(value) for value in settings['transverse_sample_count']]
  max_diff = [max(grouped.get(count, [0.0])) for count in counts]
  axes[0].plot(counts, [value if value > 0.0 else np.nan for value in max_diff], marker='o', color='#e45756')
  axes[0].set_xscale('log', base=2)
  axes[0].set_yscale('log')
  axes[0].set_xticks(counts, labels=[str(value) for value in counts])
  axes[0].set_xlabel('Midpoint samples per transverse dimension [1]')
  axes[0].set_ylabel(r'Max $|J_N-J_{65}|$ [W sr$^{-1}$ m$^{-1}$]')
  axes[0].set_title('Valid direction/wavelength pairs')
  mask_mismatch = [sum(not bool(row['mask_matches_reference']) for row in rows if row['transverse_sample_count'] == count) for count in counts]
  axes[1].plot(counts, mask_mismatch, marker='s', color='#4c78a8')
  axes[1].set_ylim(bottom=0.0)
  axes[1].set_xscale('log', base=2)
  axes[1].set_xticks(counts, labels=[str(value) for value in counts])
  axes[1].set_xlabel('Midpoint samples per transverse dimension [1]')
  axes[1].set_ylabel('Validity-mask disagreements [count]')
  axes[1].set_title('Mask changes vs. finest tested grid')
  figure.suptitle('Gray signature projected-area ray-grid sensitivity', y=.985, fontsize=11)
  figure.text(.5, .005, 'Synthetic curved support and explicit gray optics; the 65×65 grid is a comparison reference, not truth.', ha='center', fontsize=8)
  figure.tight_layout(rect=(0.0, .04, 1.0, .92))
  plot = _save_figure(figure, output / 'gray_signature_sampling_sensitivity.png')
  return [table, plot], {
    'flow_case_id': curve_case['case_id'],
    'optical_case_id': gray_config['case_id'],
    'sample_counts': counts,
    'rays_per_direction': {str(count): count * count for count in counts},
    'reference_count': reference_count,
    'wavelengths_m': list(wavelengths),
    'validity_masks_preserved': True,
    'claim_ceiling': settings['claim_ceiling'],
  }
####


def _gray_result_on_wavelength_grid(
    gray_config: Mapping[str, Any],
    wavelengths: tuple[float, ...],
) -> tuple[Any, Any]:
  from exhaust_plume.api.v1 import Pose, SPECTRAL_RAY_TRANSFER_V1, SpectralRayTransferRequest
  from exhaust_plume.geometry import SectionedTubeSupport
  from exhaust_plume.providers import GrayRayTransferDefinition, GrayRayTransferProvider
  from exhaust_plume.radiation import planck_spectral_radiance_W_m2_sr_m

  optical_knots = np.asarray(gray_config['wavelengths_m'], dtype=float)
  absorption_knots = np.asarray(gray_config['absorption_coefficient_per_m'], dtype=float)
  support_data = gray_config['support']
  support = SectionedTubeSupport(
    frame_id=str(support_data['frame_id']),
    centers_m=tuple(tuple(float(value) for value in row) for row in support_data['centers_m']),
    radii_m=tuple(float(value) for value in support_data['radii_m']),
  )
  source_spectrum = planck_spectral_radiance_W_m2_sr_m(
    wavelengths,
    float(gray_config['source_temperature_K']),
    emissivity=float(gray_config['emissivity']),
  )
  absorption_spectrum = tuple(float(value) for value in np.interp(wavelengths, optical_knots, absorption_knots))
  definition = GrayRayTransferDefinition(
    frame_id=support.frame_id,
    support=support,
    wavelengths_m=wavelengths,
    source_function_w_sr_m=source_spectrum,
    absorption_coefficient_per_m=absorption_spectrum,
    asset_id=f"whitepaper-spectral-grid:{gray_config['case_id']}:{len(wavelengths)}",
  )
  rays = gray_config['rays']
  request = SpectralRayTransferRequest(
    ray_frame_id=support.frame_id,
    ray_origins_m=tuple(tuple(float(value) for value in ray['origin_m']) for ray in rays),
    ray_directions=tuple(tuple(float(value) for value in ray['direction']) for ray in rays),
    ray_t_min_m=tuple(float(gray_config['ray_t_min_m']) for _ray in rays),
    ray_t_max_m=tuple(float(gray_config['ray_t_max_m']) for _ray in rays),
    wavelengths_m=wavelengths,
  )
  session = GrayRayTransferProvider().create_session(definition=definition)
  try:
    snapshot = session.create_snapshot(
      time_s=0.0,
      source_pose=Pose(
        frame_id=support.frame_id,
        translation_m=(0.0, 0.0, 0.0),
        rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
      ),
      dynamic_state={'whitepaper_spectral_node_count': len(wavelengths)},
      ambient_state={},
    )
    result = snapshot.evaluate(SPECTRAL_RAY_TRANSFER_V1, request)
  finally:
    session.close()
  ####
  return request, result
####


def _fpa_spectral_study(
    output: Path,
    gray_config: Mapping[str, Any],
    fpa_config: Mapping[str, Any],
    settings: Mapping[str, Any],
) -> tuple[list[Path], dict[str, Any]]:
  from scipy.integrate import quad

  from exhaust_plume.radiation import planck_spectral_radiance_W_m2_sr_m
  from exhaust_plume.contracts.common_v1 import canonical_digest
  from exhaust_plume.validation import (
    DetectorResponse,
    FpaDigitizationPolicy,
    FpaPixelGeometry,
    digitize_expected_electrons,
    integrate_spectral_ray_result_to_fpa,
  )

  optical_knots = tuple(float(value) for value in gray_config['wavelengths_m'])
  absorption_knots = tuple(float(value) for value in gray_config['absorption_coefficient_per_m'])
  detector = DetectorResponse(
    wavelengths_m=optical_knots,
    quantum_efficiency=tuple(float(value) for value in fpa_config['quantum_efficiency']),
    optical_throughput=tuple(float(value) for value in fpa_config['optical_throughput']),
    response_id=str(fpa_config['detector_response_id']),
  )
  geometry = FpaPixelGeometry(
    width_px=int(fpa_config['width_px']),
    height_px=int(fpa_config['height_px']),
    ray_pixel_indices_row_col=tuple(tuple(int(value) for value in pair) for pair in fpa_config['ray_pixel_indices_row_col']),
    ray_collection_weights_m2_sr=tuple(float(value) for value in fpa_config['ray_collection_weights_m2_sr']),
  )
  exposure_s = float(fpa_config['exposure_s'])
  digitization = FpaDigitizationPolicy(
    electrons_per_count=float(fpa_config['electrons_per_count']),
    bit_depth=int(fpa_config['bit_depth']),
    policy_id='whitepaper-spectral-grid-adc-v1',
  )
  response_knots = np.asarray(detector.electron_response_per_joule, dtype=float)
  ray_ids = tuple(str(ray['ray_id']) for ray in gray_config['rays'])
  _reference_request, reference_result = _gray_result_on_wavelength_grid(
    gray_config,
    optical_knots,
  )
  if not all(bool(sample_valid) for mask_row in reference_result.validity_mask for sample_valid in mask_row):
    raise RuntimeError('Base-knot gray ray result contains invalid ray/wavelength samples.')
  ####
  chord_lengths: list[float] = []
  for ray_index in range(len(ray_ids)):
    intervals = reference_result.plume_intersection_t_m[ray_index]
    chord = 0.0
    if intervals and intervals[0] is not None and intervals[1] is not None:
      chord = float(intervals[1] - intervals[0])
    ####
    chord_lengths.append(chord)
  ####
  reference_electrons = [
    [0.0 for _ in range(geometry.width_px)]
    for _ in range(geometry.height_px)
  ]
  source_temperature = float(gray_config['source_temperature_K'])
  emissivity = float(gray_config['emissivity'])
  reference_quad_error = [
    [0.0 for _ in range(geometry.width_px)]
    for _ in range(geometry.height_px)
  ]
  for (pixel_row, pixel_column), weight, chord in zip(
      geometry.ray_pixel_indices_row_col,
      geometry.ray_collection_weights_m2_sr,
      chord_lengths,
      strict=True,
  ):
    for lower, upper in zip(optical_knots[:-1], optical_knots[1:], strict=True):
      def integrand(wavelength_m: float) -> float:
        source = planck_spectral_radiance_W_m2_sr_m(
          (wavelength_m,),
          source_temperature,
          emissivity=emissivity,
        )[0]
        absorption = float(np.interp(wavelength_m, optical_knots, absorption_knots))
        transmission = exp(-absorption * chord)
        electron_response = float(np.interp(wavelength_m, optical_knots, response_knots))
        return source * (1.0 - transmission) * electron_response * weight
      ####
      integral, quadrature_error = quad(
        integrand,
        lower,
        upper,
        epsabs=1.0e-12,
        epsrel=1.0e-11,
        limit=100,
      )
      reference_electrons[pixel_row][pixel_column] += exposure_s * integral
      reference_quad_error[pixel_row][pixel_column] += exposure_s * quadrature_error
    ####
  ####
  reference_matrix = tuple(tuple(float(value) for value in row) for row in reference_electrons)
  summary_rows: list[dict[str, Any]] = []
  spectral_rows: list[dict[str, Any]] = []
  for node_count_value in settings['wavelength_node_count']:
    node_count = int(node_count_value)
    wavelengths = tuple(float(value) for value in np.linspace(optical_knots[0], optical_knots[-1], node_count))
    if not all(any(isclose(node, knot, rel_tol=0.0, abs_tol=1.0e-18) for node in wavelengths) for knot in optical_knots):
      raise ValueError('Each nested wavelength grid must contain every optical/detector knot.')
    ####
    ray_request, ray_result = _gray_result_on_wavelength_grid(
      gray_config,
      wavelengths,
    )
    image = integrate_spectral_ray_result_to_fpa(
      ray_request,
      ray_result,
      geometry=replace(geometry, ray_request_digest_sha256=canonical_digest(ray_request)),
      detector=detector,
      exposure_s=exposure_s,
    )
    digitized = digitize_expected_electrons(image, policy=digitization)
    if not all(all(bool(value) for value in row) for row in image.validity_mask):
      raise RuntimeError(f'FPA wavelength-grid run N={node_count} produced an invalid pixel.')
    ####
    for ray_index, ((pixel_row, pixel_column), weight) in enumerate(zip(
        geometry.ray_pixel_indices_row_col,
        geometry.ray_collection_weights_m2_sr,
        strict=True,
    )):
      for wavelength_index, wavelength in enumerate(wavelengths):
        source_radiance = float(ray_result.source_spectral_radiance[ray_index][wavelength_index])
        response_at_node = float(np.interp(wavelength, optical_knots, response_knots))
        spectral_rows.append({
          'wavelength_node_count': node_count,
          'wavelength_index_0': wavelength_index,
          'wavelength_m': wavelength,
          'wavelength_um': wavelength * 1.0e6,
          'ray_index_0': ray_index,
          'ray_id': ray_ids[ray_index],
          'pixel_row_0': pixel_row,
          'pixel_column_0': pixel_column,
          'collection_weight_m2_sr': weight,
          'hit': bool(ray_result.hit_mask[ray_index]),
          'valid': bool(ray_result.validity_mask[ray_index][wavelength_index]),
          'source_radiance_W_m2_sr_m': source_radiance,
          'optical_depth_1': float(ray_result.optical_depth[ray_index][wavelength_index]),
          'background_transmittance_1': float(ray_result.background_transmittance[ray_index][wavelength_index]),
          'electron_response_per_J_1': response_at_node,
          'spectral_rate_e_per_s_m': source_radiance * response_at_node * weight,
        })
      ####
    ####
    for pixel_row in range(geometry.height_px):
      for pixel_column in range(geometry.width_px):
        expected = float(image.expected_electrons[pixel_row][pixel_column])
        reference = float(reference_matrix[pixel_row][pixel_column])
        absolute_error = abs(expected - reference)
        relative_error = absolute_error / abs(reference) if reference != 0.0 else 0.0
        count = int(digitized.counts[pixel_row][pixel_column])
        summary_rows.append({
          'wavelength_node_count': node_count,
          'interval_count': node_count - 1,
          'pixel_row_0': pixel_row,
          'pixel_column_0': pixel_column,
          'expected_electrons_e': expected,
          'quad_reference_electrons_e': reference,
        'quad_estimated_abs_error_e': reference_quad_error[pixel_row][pixel_column],
          'absolute_difference_e': absolute_error,
          'relative_difference_1': relative_error,
          'digitized_count_dn': count,
          'digitized_difference_from_quad_reference_dn': count - min(
            max(round(reference / digitization.electrons_per_count), 0),
            digitization.full_scale_counts,
          ),
          'valid': bool(image.validity_mask[pixel_row][pixel_column]),
          'saturated': bool(digitized.saturated_mask[pixel_row][pixel_column]),
          'observed_order_from_previous_grid_1': '',
        })
      ####
    ####
  ####
  for pixel_row in range(geometry.height_px):
    for pixel_column in range(geometry.width_px):
      previous_error: float | None = None
      for node_count in settings['wavelength_node_count']:
        current = next(
          row for row in summary_rows
          if row['wavelength_node_count'] == int(node_count)
          and row['pixel_row_0'] == pixel_row
          and row['pixel_column_0'] == pixel_column
        )
        current_error = float(current['absolute_difference_e'])
        if previous_error is not None and current_error > 0.0 and previous_error > 0.0:
          current['observed_order_from_previous_grid_1'] = log(previous_error / current_error) / log(2.0)
        ####
        previous_error = current_error
      ####
    ####
  ####
  summary_path = _write_csv(
    output / 'fpa_spectral_quadrature_sensitivity.csv',
    ('wavelength_node_count', 'interval_count', 'pixel_row_0', 'pixel_column_0', 'expected_electrons_e', 'quad_reference_electrons_e', 'quad_estimated_abs_error_e', 'absolute_difference_e', 'relative_difference_1', 'digitized_count_dn', 'digitized_difference_from_quad_reference_dn', 'valid', 'saturated', 'observed_order_from_previous_grid_1'),
    summary_rows,
  )
  spectral_path = _write_csv(
    output / 'fpa_spectral_quadrature_samples.csv',
    ('wavelength_node_count', 'wavelength_index_0', 'wavelength_m', 'wavelength_um', 'ray_index_0', 'ray_id', 'pixel_row_0', 'pixel_column_0', 'collection_weight_m2_sr', 'hit', 'valid', 'source_radiance_W_m2_sr_m', 'optical_depth_1', 'background_transmittance_1', 'electron_response_per_J_1', 'spectral_rate_e_per_s_m'),
    spectral_rows,
  )
  plt, _ = _matplotlib()
  counts = [int(value) for value in settings['wavelength_node_count']]
  figure, axes = plt.subplots(1, 2, figsize=(9.4, 4.1))
  for pixel_column in range(geometry.width_px):
    rows_for_pixel = sorted(
      (row for row in summary_rows if row['pixel_row_0'] == 0 and row['pixel_column_0'] == pixel_column),
      key=lambda row: row['wavelength_node_count'],
    )
    axes[0].plot(
      [row['wavelength_node_count'] for row in rows_for_pixel],
      [row['expected_electrons_e'] for row in rows_for_pixel],
      marker='o',
      label=f'pixel {pixel_column}',
    )
    axes[0].axhline(
      float(rows_for_pixel[-1]['quad_reference_electrons_e']),
      linestyle='--',
      linewidth=.8,
      label=f'pixel {pixel_column} quadrature reference',
    )
    axes[1].plot(
      [row['wavelength_node_count'] for row in rows_for_pixel],
      [row['relative_difference_1'] if row['relative_difference_1'] > 0.0 else np.nan for row in rows_for_pixel],
      marker='o',
      label=f'pixel {pixel_column}',
    )
  ####
  for axis in axes:
    axis.set_xscale('log', base=2)
    axis.set_xticks(counts, labels=[str(value) for value in counts])
    axis.set_xlabel('Wavelength nodes across the fixed 1–3 $\\mu$m band [count]')
  ####
  axes[0].set_ylabel('Expected electrons [e$^-$]')
  axes[0].set_title('Composite-trapezoid FPA output')
  axes[0].legend(fontsize=8)
  axes[1].set_yscale('log')
  axes[1].set_ylabel('Relative difference from adaptive quadrature [1]')
  axes[1].set_title('Same explicit spectral interpolants')
  axes[1].legend(fontsize=8)
  figure.suptitle('FPA wavelength-grid sensitivity: fixed rays and detector response', y=.985, fontsize=11)
  figure.text(.5, .005, 'Gray continuum and detector response are explicit synthetic inputs; 2 µm knot is retained in every nested grid.', ha='center', fontsize=8)
  figure.tight_layout(rect=(0.0, .04, 1.0, .92))
  plot_path = _save_figure(figure, output / 'fpa_spectral_quadrature_sensitivity.png')
  return [summary_path, spectral_path, plot_path], {
    'case_id': fpa_config['case_id'],
    'optical_case_id': gray_config['case_id'],
    'node_counts': counts,
    'fixed_domain_m': [optical_knots[0], optical_knots[-1]],
    'interpolation_contract': {
      'source': 'exact Planck spectral radiance sampled at each grid node',
      'absorption': 'piecewise-linear interpolation of the three declared gray absorption knots',
      'detector': 'fixed three-knot DetectorResponse; electron response sampled piecewise-linearly by the FPA operator',
      'quadrature': 'composite trapezoid in integrate_ray_transfer_to_fpa',
      'reference': settings['reference_method'],
    },
    'fixed_ray_count': len(ray_ids),
    'fixed_pixel_mapping': [list(pair) for pair in geometry.ray_pixel_indices_row_col],
    'fixed_collection_weights_m2_sr': list(geometry.ray_collection_weights_m2_sr),
    'claim_ceiling': settings['claim_ceiling'],
  }
####


def _file_record(path: Path) -> dict[str, Any]:
  return {
    'path': _repo_path(path),
    'sha256': _sha256(path),
    'bytes': path.stat().st_size,
  }
####


def _git_metadata() -> dict[str, Any]:
  revision_result = subprocess.run(
    ['git', 'rev-parse', 'HEAD'],
    cwd=REPO_ROOT,
    check=False,
    capture_output=True,
    text=True,
  )
  status_result = subprocess.run(
    ['git', 'status', '--short'],
    cwd=REPO_ROOT,
    check=False,
    capture_output=True,
    text=True,
  )
  return {
    'revision': revision_result.stdout.strip() if revision_result.returncode == 0 else None,
    'dirty': bool(status_result.stdout.strip()) if status_result.returncode == 0 else None,
  }
####


def generate(output_dir: Path) -> dict[str, Any]:
  repository_state = _git_metadata()
  cases = _json(CASE_PATH)
  study = _json(STUDY_PATH)
  output_dir.mkdir(parents=True, exist_ok=True)
  curve_case = cases['curved_integral']
  gray_case = cases['gray_optics']
  curved_paths, curved_detail = _curved_ode_study(output_dir, curve_case, study)
  parameter_paths, parameter_detail = _curved_parameter_sensitivity(
    output_dir,
    curve_case,
    study['curved_parameter_sensitivity'],
  )
  gray_paths, gray_detail = _gray_parameter_study(output_dir, gray_case, study['gray_transfer'])
  sampling_paths, sampling_detail = _gray_signature_sampling_study(
    output_dir,
    curve_case,
    gray_case,
    study['signature_sampling'],
  )
  fpa_paths, fpa_detail = _fpa_spectral_study(
    output_dir,
    gray_case,
    cases['fpa'],
    study['spectral_quadrature'],
  )
  outputs = curved_paths + parameter_paths + gray_paths + sampling_paths + fpa_paths
  details = {
    'curved_ode': curved_detail,
    'curved_parameter_sensitivity': parameter_detail,
    'gray_transfer_parameter': gray_detail,
    'gray_signature_sampling': sampling_detail,
    'fpa_spectral_quadrature': fpa_detail,
  }
  source_paths = (
    Path(__file__).resolve(),
    REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_solver.py',
    REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_closures.py',
    REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_state.py',
    REPO_ROOT / 'src/exhaust_plume/radiation/gray.py',
    REPO_ROOT / 'src/exhaust_plume/radiation/planck.py',
    REPO_ROOT / 'src/exhaust_plume/geometry/ray_intervals.py',
    REPO_ROOT / 'src/exhaust_plume/contracts/ray_transfer_v1.py',
    REPO_ROOT / 'src/exhaust_plume/providers/gray_ray_transfer.py',
    REPO_ROOT / 'src/exhaust_plume/products/model_signature.py',
    REPO_ROOT / 'src/exhaust_plume/products/model_visualization.py',
    REPO_ROOT / 'src/exhaust_plume/validation/measurement_operators.py',
    REPO_ROOT / 'src/exhaust_plume/validation/fpa_operators.py',
    REQUIREMENTS_LOCK,
  )
  manifest = {
    'schema': MANIFEST_SCHEMA,
    'study_id': study['case_id'],
    'command': 'python scripts/generate_whitepaper_sensitivity.py',
    'inputs': [_file_record(path) for path in (CASE_PATH, STUDY_PATH)],
    'implementation_sources': [_file_record(path) for path in source_paths],
    'git': repository_state,
    'repository_state_capture': 'before_output_generation',
    'runtime': {
      'python': platform.python_version(),
      'platform': {
        'system': platform.system(),
        'release': platform.release(),
        'machine': platform.machine(),
      },
      'numpy': np.__version__,
      'dependencies': {
        name: _optional_package_version(name)
        for name in ('matplotlib', 'scipy', 'pydantic', 'PyYAML')
      },
      'requirements_lock': {
        'path': 'docs/whitepaper/requirements.lock',
        'sha256': _sha256(REQUIREMENTS_LOCK),
      },
    },
    'experiments': {
      **details,
    },
    'artifacts': [_file_record(path) for path in outputs],
    'interpretation': (
      'Sensitivity and refinement diagnostics for repository-owned synthetic cases. '
      'They do not establish external validity, a probability distribution, a rigorous error bound, or an observed convergence order.'
    ),
  }
  manifest_path = _write_json(output_dir / 'sensitivity_manifest.json', manifest)
  return {'manifest': manifest_path, 'artifacts': outputs, 'metadata': manifest}
####


def _optional_package_version(name: str) -> str | None:
  try:
    return importlib.metadata.version(name)
  except importlib.metadata.PackageNotFoundError:
    return None
  ####
####


def main() -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument(
    '--output-dir',
    type=Path,
    default=REPO_ROOT / 'docs' / 'whitepaper' / 'generated' / 'sensitivity',
    help='artifact directory (default: docs/whitepaper/generated/sensitivity)',
  )
  args = parser.parse_args()
  result = generate(args.output_dir.resolve())
  print(f"Generated {len(result['artifacts'])} sensitivity artifacts and {result['manifest']}")
  return 0
####


if __name__ == '__main__':
  raise SystemExit(main())
####
