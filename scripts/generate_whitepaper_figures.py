"""Generate the source-bound whitepaper figure set from repository cases.

Run from the repository root with ``python scripts/generate_whitepaper_figures.py``.
The output directory contains figures, numeric CSV/JSON backing data, native
workflow manifests, and one cross-figure provenance manifest. Demonstration
cases are intentionally not promoted to external validation.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import replace
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = REPO_ROOT / 'src'
if str(SOURCE_ROOT) not in sys.path:
  sys.path.insert(0, str(SOURCE_ROOT))
####
if str(REPO_ROOT) not in sys.path:
  sys.path.insert(0, str(REPO_ROOT))
####
CASE_PATH = REPO_ROOT / 'fixtures' / 'whitepaper' / 'figure_cases_v1.json'
SIGNATURE_ASSET = REPO_ROOT / 'fixtures' / 'products' / 'signature_asset_v1.json'
TABLE_SIGNATURE_REQUEST = REPO_ROOT / 'fixtures' / 'whitepaper' / 'table_signature_request_v1.json'
SIMPLE_PLUME_CASE = REPO_ROOT / 'tests' / 'fixtures' / 'legacy_baseline' / 'representative_underexpanded_case.json'
MOC_REPORT = REPO_ROOT / 'docs' / 'validation' / 'moc_cj_uej_component_validation_v1.json'
SHOCK_TRAIN_REPORT = REPO_ROOT / 'docs' / 'validation' / 'shock_train_component_validation_v1.json'
REQUIREMENTS_LOCK = REPO_ROOT / 'docs' / 'whitepaper' / 'requirements.lock'
MANIFEST_SCHEMA = 'exhaust-plume.whitepaper.figure-manifest@2'
PNG_METADATA = {'Software': 'Exhaust-Plume whitepaper figure workflow'}
FIGURE_IDS = (
  'system-architecture',
  'simple-plume',
  'straight-integral',
  'curved-integral',
  'curved-integral-top-hat-profiles',
  'gray-ray-transfer',
  'ray-support-geometry',
  'planar-geometry-diagnostics',
  'gray-model-signature',
  'table-signature',
  'fpa-operator',
  'moc-component-diagnostic',
  'moc-conservative-residual-history',
  'moc-entropy-continuation-projection-residual',
  'moc-open-characteristic-mesh',
  'shock-train-diagnostic',
  'gas-mixture-nozzle-closure',
  'moc-caustic-shock-remesh',
  'curved-swept-mesh-frame',
)
FIGURE_VIEW_SPECS: dict[str, dict[str, Any]] = {
  'system-architecture': {
    'layout': 'four-column left-to-right system/data-flow map',
    'encoding': 'solid arrows are implemented paths; dashed arrows are conditional adapters, consumers, or evidence links',
    'claim': 'simplified source-grounded architecture view; lane support is provider-specific',
  },
  'simple-plume': {
    'layout': 'single axial-radius panel',
    'encoding': 'axisymmetric meridional zone polygons mirrored across the symmetry axis for display; CSV retains the computed nonnegative-radius half-plane; invalid legacy geometry is not drawn',
    'axes': {'x': 'axial coordinate [m]', 'y': 'signed radial coordinate [m]'},
  },
  'straight-integral': {
    'layout': '2x2 station profiles against axial coordinate',
    'series': ['mass flow rate', 'velocity', 'temperature', 'equivalent radius'],
    'x_axis': 'axial coordinate [m]',
  },
  'curved-integral': {
    'layout': 'planform plus three arc-length profile panels',
    'encoding': 'planform color is temperature; separate axes for total mass flow and exhaust-origin mass fraction',
    'arc_length_profiles': ['temperature [K]', 'speed [m s^-1]', 'mass flow [kg s^-1]', 'exhaust-origin mass fraction [1]'],
  },
  'curved-integral-top-hat-profiles': {
    'layout': 'four cross-stream profiles at three centerline stations: speed, temperature, density, and exhaust-origin tracer',
    'cross_stream_coordinate': 'signed local normal coordinate n / equivalent radius b [1], limited to the modeled circular section',
    'encoding': 'profiles are constant across each section by the uniform top-hat closure; they are not radially resolved predictions',
    'claim': 'synthetic closure reconstruction with independently evaluated mass, vector-momentum, energy, tracer, and area-continuity balances',
  },
  'gray-ray-transfer': {
    'layout': '3-D support/ray geometry plus dual-axis spectrum',
    'encoding': 'solid ray is a hit, dotted ray is a miss; spectrum shows emergent source radiance and background transmittance',
    'wavelength_display': 'micrometres',
  },
  'ray-support-geometry': {
    'layout': 'two panels: exact finite cylinder and varying-radius sectioned support represented by segment-maximum capsules',
    'encoding': 'dashed finite ray windows, thick computed in-window intervals, and explicit hit/miss labels; interval endpoints are marked',
    'plane': 'x-y slice at z=0 [m]',
    'claim': 'geometry-kernel diagnostic; the capsule union is conservative and the configured tolerance is not an error bound',
  },
  'planar-geometry-diagnostics': {
    'layout': 'three forward-ray status panels, one ray/parabola root-selection panel, and a five-case polygon validity gallery',
    'encoding': 'returned intersections and selected roots are distinguished from rejected supporting-line crossings and nonselected roots; polygon tiles report implementation status and signed area',
    'claim': 'deterministic planar geometry kernel diagnostics only; tolerances and residuals are not unit-coherent geometric error bounds or physical validation',
  },
  'gray-model-signature': {
    'layout': 'directional spectral curves plus validity-aware direction/wavelength matrix',
    'wavelength_display': 'micrometres',
    'matrix': 'masked samples are not replaced with valid values',
  },
  'table-signature': {
    'layout': 'native workflow spectrum, angular, and heatmap views',
    'domain': 'request and interpolation-domain validity are retained by native result tables',
  },
  'fpa-operator': {
    'layout': 'native expected-electron, dark-electron, variance, ADC, validity/saturation, and detector-response views',
    'claim': 'deterministic synthetic operator output, not measured imagery',
  },
  'moc-component-diagnostic': {
    'layout': 'centerline Mach support plus open-boundary extent refinement diagnostic',
    'claim': 'component diagnostic only; physical and shock closure gates remain open',
  },
  'moc-conservative-residual-history': {
    'layout': 'scaled conservative residual-family maxima before/after one exact-field update plus signed front-normal displacement',
    'encoding': 'four dimensional family maxima are divided by their own tolerances; RMS is the solver descent metric, and the one-step trace remains test-derived research evidence',
    'claim': 'single accepted update only; the solver reaches its iteration limit, the independent audit fails local consistency, and global/production gates remain closed',
  },
  'moc-entropy-continuation-projection-residual': {
    'layout': 'source continuation band and maximum returned cell residual versus projected cell count',
    'encoding': 'same seven-cell source band is barycentrically projected at subdivision sides 1, 4, 12, and 16; marker shape/color shows the independent residual-threshold audit only',
    'axes': {'geometry_x': 'axial coordinate x [m]', 'geometry_y': 'radial coordinate r [m]', 'residual_x': 'projected cell count [1]', 'residual_y': 'reported scalar cell flux residual [unit-incoherent implementation metric]'},
    'claim': 'test-derived projection-residual trend only; not characteristic-net re-closure, observed convergence order, physical closure, or external validation',
  },
  'moc-open-characteristic-mesh': {
    'layout': 'axial/radial fan and reflected characteristic cells, colored by cell-average Mach, with the computed open free boundary',
    'axes': {'x': 'axial coordinate / exit diameter [1]', 'y': 'radius / exit diameter [1]'},
    'claim': 'deterministic reconstruction from the checked-in component report case; shock closure is not assembled and no shock is drawn',
  },
  'shock-train-diagnostic': {
    'layout': 'maximum/minimum same-phase spacing comparison plus parameter sensitivity',
    'claim': 'spacing operator is diagnostic-only; not accepted for physical shock-cell validation',
  },
  'gas-mixture-nozzle-closure': {
    'layout': 'frozen-mixture property-identity flow and branch-explicit area--Mach map with test-derived geometry markers',
    'encoding': 'mixture conversions and state identities occupy a separate panel from the constant-gamma isentropic nozzle branches; tested area ratios are marked for three gamma values',
    'axes': {'mach': 'Mach number M [1]', 'area_ratio': 'exit or local area ratio A/A* [1]'},
    'claim': 'local test-derived closure illustration; frozen-mixture CHEM-0 properties are not coupled into the calorically-perfect nozzle or MOC model',
  },
  'moc-caustic-shock-remesh': {
    'layout': 'bounded source-strip caustic crossing and independently reconstructed edge states, selected weak-shock path, and zoomed open downstream characteristic zone',
    'encoding': 'opposite crossed source-cell edges are distinguished; the attached shock, typed subsonic terminal, and post-shock cell mesh are rendered from retained test-result coordinates',
    'axes': {'geometry_x': 'axial coordinate x [m]', 'geometry_y': 'radial coordinate r [m]'},
    'claim': 'one test-derived open research terminal path; the upstream simple-wave trace and separate test handoff are modeling inputs, not a physical closed cell',
  },
  'curved-swept-mesh-frame': {
    'layout': 'sampled 3-D swept tube, x-z projection, local tangent/normal/binormal triads, and discrete geometry/topology checks',
    'encoding': 'triangle faces are colored by centerline arc length; frame triads are sampled from the exact solver stations; residual panel reports direct ring-radius and orthogonality checks',
    'axes': {'x': 'position x [m]', 'y': 'position y [m]', 'z': 'position z [m]'},
    'claim': 'synthetic test-derived sampled mesh geometry only; no continuous-surface topology guarantee or fluid/radiometric validation',
  },
}


def _json(path: Path) -> dict[str, Any]:
  value = json.loads(path.read_text(encoding='utf-8'))
  if not isinstance(value, dict):
    raise ValueError(f'{path} must contain a JSON object')
  ####
  return value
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


def _optional_package_version(name: str) -> str | None:
  try:
    return importlib.metadata.version(name)
  except importlib.metadata.PackageNotFoundError:
    return None
  ####
####


def _resolve_record_path(path: str) -> Path:
  candidate = Path(path)
  return candidate if candidate.is_absolute() else REPO_ROOT / candidate
####


def _matplotlib() -> tuple[Any, Any]:
  try:
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    from matplotlib.patches import Polygon
  except ImportError as error:
    raise RuntimeError('Whitepaper figures require Matplotlib; install with `python -m pip install -e ".[plot]"`.') from error
  ####
  matplotlib.rcParams.update({
    'font.size': 9,
    'axes.grid': True,
    'grid.alpha': 0.22,
    'figure.dpi': 160,
    'savefig.dpi': 160,
  })
  return plt, Polygon
####


def _save_figure(figure: Any, path: Path) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  figure.savefig(path, dpi=160, metadata=PNG_METADATA)
  import matplotlib.pyplot as plt
  plt.close(figure)
  return path
####


def _artifact(path: Path) -> dict[str, Any]:
  mime = {
    '.csv': 'text/csv',
    '.json': 'application/json',
    '.png': 'image/png',
  }.get(path.suffix.lower(), 'application/octet-stream')
  return {
    'path': _repo_path(path),
    'media_type': mime,
    'sha256': _sha256(path),
    'bytes': path.stat().st_size,
  }
####


def _file_records(paths: Iterable[Path]) -> list[dict[str, str]]:
  unique = sorted({path.resolve() for path in paths}, key=_repo_path)
  invalid = [str(path) for path in unique if not path.is_file()]
  if invalid:
    raise FileNotFoundError(f'provenance sources must be files: {invalid}')
  ####
  return [{'path': _repo_path(path), 'sha256': _sha256(path)} for path in unique]
####


def _record(
  figure_id: str,
  title: str,
  *,
  outputs: Sequence[Path],
  inputs: Sequence[Path],
  source_files: Sequence[Path],
  units: Mapping[str, str],
  validity: str,
  evidence_class: str,
  claim_ceiling: str,
  model_status: str,
  details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
  return {
    'figure_id': figure_id,
    'title': title,
    'view_spec': FIGURE_VIEW_SPECS[figure_id],
    'evidence_class': evidence_class,
    'model_status': model_status,
    'claim_ceiling': claim_ceiling,
    'input_files': _file_records(inputs),
    'implementation_sources': _file_records(source_files),
    'units': dict(units),
    'validity_and_masks': validity,
    'artifacts': [_artifact(path) for path in outputs],
    'details': dict(details or {}),
  }
####


def _build_gas_nozzle_closure(output: Path, config: Mapping[str, Any]) -> dict[str, Any]:
  from matplotlib.lines import Line2D
  from matplotlib.patches import FancyBboxPatch

  from exhaust_plume.models.gas import (
    CaloricallyPerfectGas,
    FrozenMixtureGas,
    SpeciesDefinition,
    SpeciesMassFraction,
  )
  from exhaust_plume.models.nozzle import (
    MachBranch,
    NozzleGeometry,
    ThroatConfiguration,
    derive_nozzle_exit_from_geometry,
  )
  from exhaust_plume.models.nozzle.area_mach import (
    calc_area_mach_ratio,
    calc_mass_flow_rate,
    solve_mach_from_area_ratio,
  )

  mixture_config = config['frozen_mixture']
  species = tuple(
    SpeciesDefinition(
      species=item['species'],
      molecular_weight_kg_per_mol=float(item['molecular_weight_kg_per_mol']),
      cp_JpkgK=float(item['cp_JpkgK']),
    )
    for item in mixture_config['species']
  )
  mass_fractions = tuple(float(value) for value in mixture_config['mass_fractions'])
  mixture = FrozenMixtureGas(
    mixture_id=str(mixture_config['mixture_id']),
    species=species,
    species_mass_fractions=tuple(
      SpeciesMassFraction(species=item.species, mass_fraction=value)
      for item, value in zip(species, mass_fractions)
    ),
    valid_temperature_range_K=tuple(float(value) for value in mixture_config['valid_temperature_range_K']),
  )
  pressure = float(mixture_config['state_pressure_Pa'])
  temperature = float(mixture_config['state_temperature_K'])
  mixture_state = mixture.state_at(pressure, temperature)
  recovered_temperature = mixture.temperature_from_specific_enthalpy(mixture_state.specific_enthalpy_Jpkg)
  mixture_rows = [{
    'species': item.species,
    'molecular_weight_kg_per_mol': item.molecular_weight_kg_per_mol,
    'mass_fraction_1': mass_fraction,
    'mole_fraction_1': mole_fraction.mole_fraction,
    'species_cp_JpkgK': item.cp_JpkgK,
  } for item, mass_fraction, mole_fraction in zip(species, mass_fractions, mixture.species_mole_fractions)]
  mixture_csv = _write_csv(
    output / 'gas_mixture_nozzle_closure_mixture.csv',
    ('species', 'molecular_weight_kg_per_mol', 'mass_fraction_1', 'mole_fraction_1', 'species_cp_JpkgK'),
    mixture_rows,
  )

  nozzle_config = config['nozzle']
  gammas = tuple(float(value) for value in nozzle_config['gamma_values'])
  area_ratios = tuple(float(value) for value in nozzle_config['area_ratios'])
  throat_area = float(nozzle_config['throat_area_m2'])
  total_pressure = float(nozzle_config['total_pressure_Pa'])
  total_temperature = float(nozzle_config['total_temperature_K'])
  geometry_rows: list[dict[str, Any]] = []
  geometry_records: list[dict[str, Any]] = []
  max_area_residual = 0.0
  max_relative_flow_residual = 0.0
  for gamma in gammas:
    gas = CaloricallyPerfectGas.dry_air(gamma=gamma)
    for area_ratio in area_ratios:
      geometry = NozzleGeometry(
        geometry_id=f'whitepaper-gamma-{gamma:g}-area-ratio-{area_ratio:g}',
        throat=ThroatConfiguration(area_m2=throat_area),
        exit_area_m2=throat_area * area_ratio,
      )
      state = derive_nozzle_exit_from_geometry(
        geometry,
        total_pressure_Pa=total_pressure,
        total_temperature_K=total_temperature,
        gas=gas,
        branch=MachBranch(str(nozzle_config['branch'])),
      )
      area_recovered = calc_area_mach_ratio(state.mach, gamma)
      throat_flow = calc_mass_flow_rate(
        area_m2=geometry.throat.area_m2,
        mach=1.0,
        total_pressure_Pa=total_pressure,
        total_temperature_K=total_temperature,
        gamma=gamma,
        specific_gas_constant_JpkgK=gas.specific_gas_constant_JpkgK,
      )
      area_residual = area_recovered - area_ratio
      relative_flow_residual = (state.mass_flow_rate_kgps - throat_flow) / throat_flow
      max_area_residual = max(max_area_residual, abs(area_residual))
      max_relative_flow_residual = max(max_relative_flow_residual, abs(relative_flow_residual))
      record = {
        'gamma_1': gamma,
        'branch': str(nozzle_config['branch']),
        'area_ratio_1': area_ratio,
        'mach_1': state.mach,
        'area_ratio_recovered_1': area_recovered,
        'area_residual_1': area_residual,
        'static_pressure_fraction_1': state.static_pressure_Pa / total_pressure,
        'static_temperature_fraction_1': state.static_temperature_K / total_temperature,
        'exit_mass_flow_kgps': state.mass_flow_rate_kgps,
        'choked_throat_mass_flow_kgps': throat_flow,
        'relative_mass_flow_residual_1': relative_flow_residual,
        'source_kind': state.source_kind.value,
      }
      geometry_records.append(record)
      geometry_rows.append({'record_type': 'geometry-test-case', **record})
    ####
  ####

  round_trip_records: list[dict[str, Any]] = []
  plot_gamma = float(nozzle_config['plot_gamma'])
  for mach in (float(value) for value in nozzle_config['round_trip_mach_values']):
    branch = MachBranch.SUBSONIC if mach < 1.0 else MachBranch.SUPERSONIC
    area_ratio = calc_area_mach_ratio(mach, plot_gamma)
    recovered_mach = solve_mach_from_area_ratio(area_ratio, plot_gamma, branch)
    round_trip_records.append({
      'mach_1': mach,
      'area_ratio_1': area_ratio,
      'branch': branch.value,
      'recovered_mach_1': recovered_mach,
      'mach_residual_1': recovered_mach - mach,
    })
  ####

  plt, _ = _matplotlib()
  figure = plt.figure(figsize=(14.0, 6.5))
  outer = figure.add_gridspec(1, 2, width_ratios=(0.95, 1.85), wspace=0.22)
  mixture_axis = figure.add_subplot(outer[0, 0])
  branch_grid = outer[0, 1].subgridspec(1, 2, wspace=0.18)
  subsonic_axis = figure.add_subplot(branch_grid[0, 0])
  supersonic_axis = figure.add_subplot(branch_grid[0, 1])
  mixture_axis.set_axis_off()
  mixture_axis.set_title('Frozen-mixture property closure', loc='left', fontsize=11, weight='bold', pad=12)

  report = mixture.as_report()
  mole_text = ', '.join(
    f"{item.species}={item.mole_fraction:.4f}"
    for item in mixture.species_mole_fractions
  )
  boxes = (
    (
      0.72,
      'COMPOSITION BASIS',
      f"Test case: $Y_{{N_2}}=0.70$, $Y_{{O_2}}=0.30$\n"
      f"$X_i=(Y_i/W_i)/\\sum_j(Y_j/W_j)$\n"
      f"$X$: {mole_text}\n"
      f"$\\overline{{W}}={mixture.molecular_weight_kg_per_mol:.5f}$ kg mol$^{{-1}}$; "
      f"$R_m={mixture.specific_gas_constant_JpkgK:.2f}$ J kg$^{{-1}}$ K$^{{-1}}$",
    ),
    (
      0.43,
      'CALORIC IDENTITIES',
      f"$c_{{p,m}}=\\sum_iY_i c_{{p,i}}={mixture_state.cp_JpkgK:.2f}$ J kg$^{{-1}}$ K$^{{-1}}$\n"
      f"$c_{{v,m}}=c_{{p,m}}-R_m={mixture_state.cv_JpkgK:.2f}$ J kg$^{{-1}}$ K$^{{-1}}$\n"
      f"$\\gamma_m=c_{{p,m}}/c_{{v,m}}={mixture_state.gamma:.5f}$",
    ),
    (
      0.14,
      'STATE / INVERSE CHECK',
      f"$p={pressure / 1000:.0f}$ kPa, $T={temperature:.0f}$ K; "
      f"$\\rho=p/(R_mT)={mixture_state.density_kg_per_m3:.5f}$ kg m$^{{-3}}$\n"
      f"$h_m={mixture_state.specific_enthalpy_Jpkg:.3g}$ J kg$^{{-1}}$; "
      f"$T(h_m)-T={recovered_temperature - temperature:.1e}$ K\n"
      f"CHEM-0 report: reactions={report['reactions_enabled']}; "
      f"production claim={report['production_claim_allowed']}",
    ),
  )
  for y, heading, body in boxes:
    box = FancyBboxPatch(
      (0.03, y), 0.94, 0.25,
      boxstyle='round,pad=0.012,rounding_size=0.018',
      transform=mixture_axis.transAxes,
      facecolor='#f3f7fa', edgecolor='#54758a', linewidth=1.0,
    )
    mixture_axis.add_patch(box)
    mixture_axis.text(0.07, y + 0.205, heading, transform=mixture_axis.transAxes,
                      fontsize=8.2, weight='bold', color='#29485b', va='top')
    mixture_axis.text(0.07, y + 0.165, body, transform=mixture_axis.transAxes,
                      fontsize=8.0, color='#1f2933', va='top', linespacing=1.35)
  ####

  colors = ('#2563a6', '#cf5a32', '#3b8060')
  for gamma, color in zip(gammas, colors):
    subsonic_mach = np.geomspace(0.02, 1.0, 220)
    supersonic_mach = np.linspace(1.0, 5.0, 300)
    subsonic_ratio = [calc_area_mach_ratio(float(value), gamma) for value in subsonic_mach]
    supersonic_ratio = [calc_area_mach_ratio(float(value), gamma) for value in supersonic_mach]
    subsonic_axis.plot(subsonic_mach, subsonic_ratio, color=color, lw=1.8, label=fr'$\gamma={gamma:g}$')
    supersonic_axis.plot(supersonic_mach, supersonic_ratio, color=color, lw=1.8, label=fr'$\gamma={gamma:g}$')
    for mach, ratio in zip(subsonic_mach, subsonic_ratio):
      geometry_rows.append({
        'record_type': 'subsonic-curve', 'gamma_1': gamma, 'branch': 'subsonic',
        'mach_1': float(mach), 'area_ratio_1': float(ratio), 'area_residual_1': None,
        'static_pressure_fraction_1': None, 'static_temperature_fraction_1': None,
        'exit_mass_flow_kgps': None, 'choked_throat_mass_flow_kgps': None,
        'relative_mass_flow_residual_1': None,
      })
    ####
    for mach, ratio in zip(supersonic_mach, supersonic_ratio):
      geometry_rows.append({
        'record_type': 'supersonic-curve', 'gamma_1': gamma, 'branch': 'supersonic',
        'mach_1': float(mach), 'area_ratio_1': float(ratio), 'area_residual_1': None,
        'static_pressure_fraction_1': None, 'static_temperature_fraction_1': None,
        'exit_mass_flow_kgps': None, 'choked_throat_mass_flow_kgps': None,
        'relative_mass_flow_residual_1': None,
      })
    ####
  ####
  for axis in (subsonic_axis, supersonic_axis):
    axis.set_yscale('log')
    axis.set_ylim(0.85, 35.0)
    axis.axhline(1.0, color='#404040', lw=0.9, ls=':')
    axis.grid(True, which='both', alpha=0.2)
    axis.set_ylabel(r'Area ratio $A/A^*$ [1]')
  ####
  subsonic_axis.set_xlim(0.0, 1.06)
  subsonic_axis.set_xlabel(r'Subsonic Mach number $M$ [1]')
  subsonic_axis.set_title('Subsonic inverse branch', fontsize=10)
  supersonic_axis.set_xlim(0.92, 5.1)
  supersonic_axis.set_xlabel(r'Supersonic Mach number $M$ [1]')
  supersonic_axis.set_title('Geometry-selected branch', fontsize=10)
  for axis in (subsonic_axis, supersonic_axis):
    axis.axvline(1.0, color='#404040', lw=0.9, ls='--')
    axis.scatter([1.0], [1.0], color='#111827', marker='*', s=72, zorder=5, label='sonic minimum')
  ####
  for record in geometry_records:
    axis = supersonic_axis
    color = colors[gammas.index(record['gamma_1'])]
    axis.scatter(
      [record['mach_1']], [record['area_ratio_1']],
      facecolor='white', edgecolor=color, linewidth=1.1, marker='o', s=34, zorder=4,
    )
  ####
  round_trip_mach = [item['mach_1'] for item in round_trip_records]
  round_trip_ratio = [item['area_ratio_1'] for item in round_trip_records]
  for mach, ratio in zip(round_trip_mach, round_trip_ratio):
    axis = subsonic_axis if mach < 1.0 else supersonic_axis
    axis.scatter([mach], [ratio], marker='s', s=26, facecolor='#f7c948', edgecolor='#273444', zorder=5)
  ####
  handles, labels = supersonic_axis.get_legend_handles_labels()
  handles.extend((
    Line2D([], [], marker='s', linestyle='none', markerfacecolor='#f7c948',
           markeredgecolor='#273444', label='Area--Mach round-trip test'),
    Line2D([], [], marker='o', linestyle='none', markerfacecolor='white',
           markeredgecolor='#4b5563', label='Geometry closure test'),
  ))
  labels.extend(('Area--Mach round-trip test', 'Geometry closure test'))
  supersonic_axis.legend(handles, labels, title=r'Calorically perfect $\gamma$', fontsize=7.1,
                         title_fontsize=7.4, loc='upper left')
  figure.suptitle('Gas-property identities and branch-explicit nozzle closure', fontsize=13, weight='bold', y=0.99)
  figure.text(
    0.5, 0.015,
    'Test-derived local checks only. Frozen-mixture CHEM-0 properties are a separate primitive, not the gas closure used by this constant-γ nozzle.',
    ha='center', fontsize=8.0,
  )
  figure.subplots_adjust(left=0.035, right=0.985, bottom=0.12, top=0.89)
  png = _save_figure(figure, output / 'gas_mixture_nozzle_closure.png')
  # Include the computed curve samples in the CSV so the plotted line is numerically auditable.
  nozzle_csv = _write_csv(
    output / 'gas_mixture_nozzle_closure_nozzle.csv',
    (
      'record_type', 'gamma_1', 'branch', 'mach_1', 'area_ratio_1', 'area_ratio_recovered_1',
      'source_kind', 'area_residual_1',
      'static_pressure_fraction_1', 'static_temperature_fraction_1',
      'exit_mass_flow_kgps', 'choked_throat_mass_flow_kgps', 'relative_mass_flow_residual_1',
    ),
    geometry_rows + [
      {
        'record_type': 'area-mach-round-trip-test', 'gamma_1': plot_gamma,
        'branch': item['branch'], 'mach_1': item['mach_1'],
        'area_ratio_1': item['area_ratio_1'], 'area_residual_1': None,
        'static_pressure_fraction_1': None, 'static_temperature_fraction_1': None,
        'exit_mass_flow_kgps': None, 'choked_throat_mass_flow_kgps': None,
        'relative_mass_flow_residual_1': None,
      }
      for item in round_trip_records
    ],
  )

  detail = {
    'case_id': config['case_id'],
    'frozen_mixture': {
      'mixture_id': mixture.mixture_id,
      'model_kind': mixture.model_kind.value,
      'temperature_K': temperature,
      'pressure_Pa': pressure,
      'mass_fraction_sum_1': sum(mass_fractions),
      'mole_fraction_sum_1': sum(item.mole_fraction for item in mixture.species_mole_fractions),
      'molecular_weight_kg_per_mol': mixture_state.molecular_weight_kg_per_mol,
      'specific_gas_constant_JpkgK': mixture_state.specific_gas_constant_JpkgK,
      'cp_JpkgK': mixture_state.cp_JpkgK,
      'cv_JpkgK': mixture_state.cv_JpkgK,
      'gamma_1': mixture_state.gamma,
      'density_kg_per_m3': mixture_state.density_kg_per_m3,
      'specific_enthalpy_Jpkg': mixture_state.specific_enthalpy_Jpkg,
      'enthalpy_inverse_temperature_K': recovered_temperature,
      'enthalpy_inverse_residual_K': recovered_temperature - temperature,
      'state_validation': mixture_state.as_report()['state_validation'],
      'reactions_enabled': report['reactions_enabled'],
      'production_claim_allowed': report['production_claim_allowed'],
    },
    'nozzle': {
      'geometry_case_count': len(geometry_records),
      'gamma_values': list(gammas),
      'area_ratios': list(area_ratios),
      'branch': nozzle_config['branch'],
      'max_absolute_area_ratio_residual_1': max_area_residual,
      'max_absolute_relative_mass_flow_residual_1': max_relative_flow_residual,
      'geometry_cases': geometry_records,
      'area_mach_round_trip_cases': round_trip_records,
      'curve_sample_count': sum(1 for row in geometry_rows if row['record_type'].endswith('-curve')),
    },
    'model_lane_separation': 'Frozen-mixture CHEM-0 states are not passed into the calorically-perfect nozzle/MOC equations.',
  }
  data_json = _write_json(output / 'gas_mixture_nozzle_closure.json', detail)
  return _record(
    'gas-mixture-nozzle-closure',
    'Test-derived frozen-mixture property identities and branch-explicit quasi-one-dimensional nozzle closure',
    outputs=(png, mixture_csv, nozzle_csv, data_json),
    inputs=(
      CASE_PATH,
      REPO_ROOT / 'tests/src/models/gas/test_frozen_mixture.py',
      REPO_ROOT / 'tests/src/models/nozzle/test_area_mach.py',
      REPO_ROOT / 'tests/src/models/nozzle/test_geometry.py',
      REPO_ROOT / 'tests/src/models/nozzle/test_exit_state.py',
    ),
    source_files=(
      REPO_ROOT / 'src/exhaust_plume/models/gas/frozen_mixture.py',
      REPO_ROOT / 'src/exhaust_plume/models/gas/contracts.py',
      REPO_ROOT / 'src/exhaust_plume/models/nozzle/area_mach.py',
      REPO_ROOT / 'src/exhaust_plume/models/nozzle/geometry.py',
      REPO_ROOT / 'src/exhaust_plume/models/nozzle/exit_state.py',
    ),
    units={
      'temperature': 'K', 'pressure': 'Pa', 'molecular_weight': 'kg mol^-1',
      'specific_gas_constant': 'J kg^-1 K^-1', 'specific_heat': 'J kg^-1 K^-1',
      'specific_enthalpy': 'J kg^-1', 'density': 'kg m^-3',
      'Mach': '1', 'area_ratio': '1', 'mass_flow_rate': 'kg s^-1',
    },
    validity='Only declared normalized composition, its configured temperature interval, and tested supersonic equivalent-area cases are included; the subsonic plot is the explicitly tested inverse branch. No out-of-range values are extrapolated.',
    evidence_class=str(config['evidence_class']),
    claim_ceiling=str(config['claim_ceiling']),
    model_status='local test-derived closure; research-only mixture primitive; no external validation',
    details={
      'case_id': config['case_id'],
      'frozen_mixture': {key: value for key, value in detail['frozen_mixture'].items() if key not in ('state_validation',)},
      'nozzle_geometry_case_count': len(geometry_records),
      'max_absolute_area_ratio_residual_1': max_area_residual,
      'max_absolute_relative_mass_flow_residual_1': max_relative_flow_residual,
      'area_mach_round_trip_count': len(round_trip_records),
      'reactions_enabled': report['reactions_enabled'],
      'production_claim_allowed': report['production_claim_allowed'],
      'frozen_mixture_is_nozzle_gas': False,
    },
  )
####


def _build_moc_caustic_shock_remesh(
    output: Path,
    config: Mapping[str, Any],
) -> dict[str, Any]:
  from matplotlib.collections import PolyCollection

  from exhaust_plume.models.moc import (
    build_caustic_simple_wave_trace,
    solve_caustic_simple_wave_terminal_remesh,
  )
  from tests.src.models.moc.test_caustic_terminal import _fixture

  expected_builder = 'tests.src.models.moc.test_caustic_terminal._fixture'
  if config.get('case_builder') != expected_builder:
    raise ValueError('unsupported caustic/shock test case builder')
  ####
  request, incoming_cell = _fixture()
  seed = request.seed
  trace = build_caustic_simple_wave_trace(request)
  result = solve_caustic_simple_wave_terminal_remesh(
    request,
    incoming_cell.continuation_boundary,
  )
  if seed.event is None or not seed.converged or not trace.converged:
    raise RuntimeError('test-derived source-strip caustic event or simple-wave trace failed')
  ####
  if not result.converged or result.shock is None or result.shock_fit is None:
    raise RuntimeError(f'test-derived caustic terminal result did not converge: {result.status.value}')
  ####
  if result.zone is None or result.terminal is None or result.event_point_m is None:
    raise RuntimeError('caustic terminal result did not retain its zone, event, and terminal')
  ####
  if (
    request.upstream_edge_index != int(config['selected_upstream_edge_state_slot'])
    or request.downstream_invariant_family.value != str(config['downstream_invariant_family'])
    or request.local_bridge.compression.branch.value != str(config['attached_shock_branch'])
  ):
    raise RuntimeError('caustic test case no longer matches its declared branch selection')
  ####
  if config.get('verification_test') != 'test_solver_owned_simple_wave_reaches_open_typed_terminal':
    raise ValueError('unsupported caustic/shock verification test')
  ####

  def state_record(edge_state: Any) -> dict[str, Any]:
    state = edge_state.state
    if state is None or edge_state.static_pressure_Pa is None:
      raise RuntimeError('caustic event is missing a reconstructed one-sided state')
    ####
    return {
      'edge_index': edge_state.edge_index,
      'family': edge_state.family.value,
      'fraction': edge_state.fraction,
      'x_m': edge_state.point_m[0],
      'y_m': edge_state.point_m[1],
      'mach_1': state.mach,
      'theta_rad': state.theta_rad,
      'gamma_1': state.gamma,
      'static_pressure_Pa': edge_state.static_pressure_Pa,
      'k_plus_1': state.k_plus,
      'k_minus_1': state.k_minus,
      'maximum_absolute_invariant_residual': edge_state.maximum_absolute_invariant_residual,
      'geometry_residual_m': edge_state.geometry_residual_m,
    }
  ####

  one_sided_states = [state_record(item) for item in seed.edge_states]
  geometry_rows: list[dict[str, Any]] = []
  for vertex_index, point in enumerate(seed.event.cell_vertices_m):
    geometry_rows.append({
      'record_type': 'source_cell_vertex', 'feature_id': 'rejected-source-cell',
      'point_index': vertex_index, 'edge_index': None, 'family': None,
      'x_m': point[0], 'y_m': point[1], 'mach_1': None, 'theta_rad': None,
      'gamma_1': None, 'static_pressure_Pa': None, 'k_plus_1': None, 'k_minus_1': None,
      'fraction_1': None, 'invariant_residual': None, 'geometry_residual_m': None,
    })
  ####
  for crossing_index, edge_pair in enumerate(seed.event.crossing_edge_indices):
    for edge_slot, edge_index in enumerate(edge_pair):
      segment = seed.event.crossing_segments_m[2 * crossing_index + edge_slot]
      states = seed.event.crossing_edge_states[2 * crossing_index + edge_slot]
      for point_index, (point, state) in enumerate(zip(segment, states, strict=True)):
        geometry_rows.append({
          'record_type': 'crossing_edge_endpoint',
          'feature_id': f'crossing-pair-{crossing_index}',
          'point_index': point_index,
          'edge_index': edge_index,
          'family': None,
          'x_m': point[0], 'y_m': point[1], 'mach_1': state.mach,
          'theta_rad': state.theta_rad, 'gamma_1': state.gamma,
          'static_pressure_Pa': None, 'k_plus_1': state.k_plus, 'k_minus_1': state.k_minus,
          'fraction_1': None, 'invariant_residual': None, 'geometry_residual_m': None,
        })
      ####
    ####
  ####
  for state in one_sided_states:
    geometry_rows.append({
      'record_type': 'one_sided_event_state',
      'feature_id': 'selected-upstream-edge' if state['edge_index'] == seed.edge_states[request.upstream_edge_index].edge_index else 'other-crossing-edge',
      'point_index': None,
      'edge_index': state['edge_index'],
      'family': state['family'],
      'x_m': state['x_m'], 'y_m': state['y_m'], 'mach_1': state['mach_1'],
      'theta_rad': state['theta_rad'], 'gamma_1': state['gamma_1'],
      'static_pressure_Pa': state['static_pressure_Pa'],
      'k_plus_1': state['k_plus_1'], 'k_minus_1': state['k_minus_1'],
      'fraction_1': state['fraction'],
      'invariant_residual': state['maximum_absolute_invariant_residual'],
      'geometry_residual_m': state['geometry_residual_m'],
    })
  ####
  geometry_csv = _write_csv(
    output / 'moc_caustic_shock_remesh_geometry.csv',
    (
      'record_type', 'feature_id', 'point_index', 'edge_index', 'family',
      'x_m', 'y_m', 'mach_1', 'theta_rad', 'gamma_1', 'static_pressure_Pa',
      'k_plus_1', 'k_minus_1', 'fraction_1', 'invariant_residual', 'geometry_residual_m',
    ),
    geometry_rows,
  )

  remesh_rows: list[dict[str, Any]] = []
  for point_index, point in enumerate(result.shock.shock_points_m):
    upstream = result.shock.upstream_states[point_index]
    remesh_rows.append({
      'record_type': 'attached_shock_point', 'index': point_index, 'sub_index': None,
      'cell_kind': None, 'geometry_status': None, 'branch': str(config['attached_shock_branch']),
      'x_m': point[0], 'y_m': point[1], 'mach_1': upstream.mach,
      'theta_rad': upstream.theta_rad,
      'total_pressure_Pa': result.shock.upstream_pressure_Pa[point_index],
      'shock_angle_residual_rad': result.shock_fit.shock_angle_residuals_rad[point_index],
      'downstream_mach_1': None, 'static_pressure_Pa': None,
    })
  ####
  for cell in result.zone.cells:
    for point_index, point in enumerate(cell.vertices_xr_m):
      remesh_rows.append({
        'record_type': 'post_shock_cell_vertex', 'index': cell.cell_index,
        'sub_index': point_index, 'cell_kind': cell.cell_kind,
        'geometry_status': cell.geometry_status.value, 'branch': None,
        'x_m': point[0], 'y_m': point[1], 'mach_1': None, 'theta_rad': None,
        'total_pressure_Pa': None, 'shock_angle_residual_rad': None,
        'downstream_mach_1': None, 'static_pressure_Pa': None,
      })
    ####
  ####
  for node_index, node in enumerate(result.zone.nodes):
    remesh_rows.append({
      'record_type': 'post_shock_zone_node', 'index': node_index,
      'sub_index': None, 'cell_kind': None, 'geometry_status': None,
      'branch': None, 'x_m': node.point_m[0], 'y_m': node.point_m[1],
      'mach_1': node.state.mach, 'theta_rad': node.state.theta_rad,
      'total_pressure_Pa': node.total_pressure_Pa,
      'shock_angle_residual_rad': None, 'downstream_mach_1': None,
      'static_pressure_Pa': None,
    })
  ####
  for state_index, (state, total_pressure) in enumerate(zip(
    result.incoming_handoff_states,
    result.incoming_handoff_total_pressure_Pa,
    strict=True,
  )):
    remesh_rows.append({
      'record_type': 'test_reference_handoff', 'index': state_index,
      'sub_index': None, 'cell_kind': None, 'geometry_status': None,
      'branch': None, 'x_m': state.x_m, 'y_m': state.y_m,
      'mach_1': state.mach, 'theta_rad': state.theta_rad,
      'total_pressure_Pa': total_pressure, 'shock_angle_residual_rad': None,
      'downstream_mach_1': None, 'static_pressure_Pa': None,
    })
  ####
  terminal = result.terminal
  remesh_rows.extend((
    {
      'record_type': 'normal_shock_terminal_upstream', 'index': 0,
      'sub_index': None, 'cell_kind': None, 'geometry_status': None,
      'branch': None, 'x_m': terminal.shock_point_m[0], 'y_m': terminal.shock_point_m[1],
      'mach_1': terminal.upstream_state.mach, 'theta_rad': terminal.upstream_state.theta_rad,
      'total_pressure_Pa': terminal.upstream_total_pressure_Pa,
      'shock_angle_residual_rad': None, 'downstream_mach_1': terminal.downstream_mach,
      'static_pressure_Pa': terminal.upstream_pressure_Pa,
    },
    {
      'record_type': 'normal_shock_terminal_downstream', 'index': 0,
      'sub_index': None, 'cell_kind': None, 'geometry_status': None,
      'branch': None, 'x_m': terminal.shock_point_m[0], 'y_m': terminal.shock_point_m[1],
      'mach_1': terminal.downstream_mach, 'theta_rad': terminal.downstream_flow_angle_rad,
      'total_pressure_Pa': terminal.downstream_total_pressure_Pa,
      'shock_angle_residual_rad': None, 'downstream_mach_1': None,
      'static_pressure_Pa': terminal.downstream_pressure_Pa,
    },
  ))
  remesh_csv = _write_csv(
    output / 'moc_caustic_shock_remesh.csv',
    (
      'record_type', 'index', 'sub_index', 'cell_kind', 'geometry_status', 'branch',
      'x_m', 'y_m', 'mach_1', 'theta_rad', 'total_pressure_Pa',
      'shock_angle_residual_rad', 'downstream_mach_1', 'static_pressure_Pa',
    ),
    remesh_rows,
  )

  plt, _ = _matplotlib()
  figure = plt.figure(figsize=(13.4, 8.0))
  grid = figure.add_gridspec(2, 2, height_ratios=(1.0, 0.86), hspace=0.34, wspace=0.25)
  cell_axis = figure.add_subplot(grid[0, 0])
  shock_axis = figure.add_subplot(grid[0, 1])
  mesh_axis = figure.add_subplot(grid[1, 0])
  status_axis = figure.add_subplot(grid[1, 1])

  vertices = np.asarray(seed.event.cell_vertices_m, dtype=float)
  closed_vertices = np.vstack((vertices, vertices[0]))
  cell_axis.fill(vertices[:, 0], vertices[:, 1], color='#dbeafe', alpha=0.7, zorder=0)
  cell_axis.plot(closed_vertices[:, 0], closed_vertices[:, 1], color='#536475', lw=1.1, zorder=1)
  edge_colors = ('#c2410c', '#2563a6')
  for crossing_index, edge_pair in enumerate(seed.event.crossing_edge_indices):
    for edge_slot, (color, edge_index) in enumerate(zip(edge_colors, edge_pair, strict=True)):
      segment = seed.event.crossing_segments_m[2 * crossing_index + edge_slot]
      segment_values = np.asarray(segment, dtype=float)
      edge_label = (
        f'edge {edge_index} (selected upstream)'
        if edge_index == seed.edge_states[request.upstream_edge_index].edge_index
        else f'edge {edge_index} (other side)'
      )
      cell_axis.plot(
        segment_values[:, 0], segment_values[:, 1],
        color=color, lw=2.3, ls='-' if edge_index == seed.edge_states[request.upstream_edge_index].edge_index else '--',
        label=edge_label, zorder=3,
      )
    ####
  ####
  for vertex_index, point in enumerate(vertices):
    cell_axis.scatter([point[0]], [point[1]], color='#263238', s=18, zorder=4)
    cell_axis.annotate(str(vertex_index), point, xytext=(4, 4), textcoords='offset points', fontsize=7)
  ####
  event_x, event_y = seed.event.caustic_point_m
  cell_axis.scatter([event_x], [event_y], color='#991b1b', marker='*', s=115, zorder=6, label='retained crossing')
  cell_axis.set_aspect('equal', adjustable='datalim')
  cell_axis.set_xlabel('Axial coordinate $x$ [m]')
  cell_axis.set_ylabel('Radius $r$ [m]')
  cell_axis.set_title('A. Rejected source-strip cell and bounded caustic', loc='left', fontsize=10)
  cell_axis.legend(fontsize=7.4, loc='best')
  cell_axis.grid(alpha=0.18)

  shock_points = np.asarray(result.shock.shock_points_m, dtype=float)
  shock_axis.plot(shock_points[:, 0], shock_points[:, 1], color='#b91c1c', lw=2.0, label='fitted attached-shock prefix')
  shock_axis.scatter([event_x], [event_y], color='#991b1b', marker='*', s=85, label='caustic event', zorder=5)
  shock_axis.scatter(
    [terminal.shock_point_m[0]], [terminal.shock_point_m[1]],
    color='#111827', marker='D', s=38, label='typed normal-shock terminal', zorder=6,
  )
  shock_axis.set_xlabel('Axial coordinate $x$ [m]')
  shock_axis.set_ylabel('Radius $r$ [m]')
  shock_axis.set_title('B. Selected weak branch and terminal point', loc='left', fontsize=10)
  shock_axis.legend(fontsize=7.1, loc='best')
  shock_axis.grid(alpha=0.18)

  mesh_polygons = [np.asarray(cell.vertices_xr_m, dtype=float) for cell in result.zone.cells]
  mesh_collection = PolyCollection(
    mesh_polygons,
    facecolors='#9ecae1',
    edgecolors='#35556d',
    linewidths=0.32,
    alpha=0.76,
  )
  mesh_axis.add_collection(mesh_collection)
  mesh_points = np.vstack(mesh_polygons)
  x_min, y_min = np.min(mesh_points, axis=0)
  x_max, y_max = np.max(mesh_points, axis=0)
  x_pad = max((x_max - x_min) * 0.08, 1.0e-5)
  y_pad = max((y_max - y_min) * 0.15, 1.0e-5)
  mesh_axis.set_xlim(x_min - x_pad, x_max + x_pad)
  mesh_axis.set_ylim(y_min - y_pad, y_max + y_pad)
  mesh_axis.set_aspect('equal', adjustable='box')
  mesh_axis.set_xlabel('Axial coordinate $x$ [m]')
  mesh_axis.set_ylabel('Radius $r$ [m]')
  mesh_axis.set_title('C. Post-shock characteristic zone (detail)', loc='left', fontsize=10)
  mesh_axis.grid(alpha=0.18)

  status_axis.set_axis_off()
  status_axis.set_title('D. Retained state and evidence gates', loc='left', fontsize=10, pad=5)
  selected_state = one_sided_states[request.upstream_edge_index]
  other_state = next(item for index, item in enumerate(one_sided_states) if index != request.upstream_edge_index)
  gate_lines = (
    ('ONE-SIDED STATES AT THE SAME CROSSING', '#20364b', True),
    (
      f"selected edge {selected_state['edge_index']} / {selected_state['family']}: "
      f"M={selected_state['mach_1']:.4f}, θ={selected_state['theta_rad']:.5f} rad, "
      f"p={selected_state['static_pressure_Pa'] / 1000:.3f} kPa",
      '#1f2933', False,
    ),
    (
      f"other edge {other_state['edge_index']} / {other_state['family']}: "
      f"M={other_state['mach_1']:.4f}, θ={other_state['theta_rad']:.5f} rad, "
      f"p={other_state['static_pressure_Pa'] / 1000:.3f} kPa",
      '#1f2933', False,
    ),
    (
      f"selected downstream invariant {request.downstream_invariant_family.value}; "
      f"attached compression branch={request.local_bridge.compression.branch.value}",
      '#1f2933', False,
    ),
    ('LOCAL TEST GATES', '#20364b', True),
    (f"PASS  event seam; shock prefix ({len(shock_points)} points)", '#236b45', False),
    (f"PASS  post-shock mesh ({len(result.zone.cells)} cells), terminal M₂={terminal.downstream_mach:.4f}<1", '#236b45', False),
    (f"PASS  fitted shock max angular residual={result.shock_fit.maximum_shock_angle_residual_rad:.3g} rad", '#236b45', False),
    ('OPEN  physical-cell closure not verified', '#a85a00', False),
    ('BLOCKED  chain promotion remains disabled', '#a32626', False),
    (
      f"handoff: separate test reference field ({len(result.incoming_handoff_states)} states), not an observed physical flow field",
      '#5b6470', False,
    ),
  )
  y = 0.98
  for line, color, heading in gate_lines:
    status_axis.text(0.02, y, line, transform=status_axis.transAxes, va='top',
                     fontsize=8.0 if heading else 7.5, weight='bold' if heading else 'normal',
                     color=color, wrap=True)
    y -= 0.092 if heading else 0.078
  ####
  figure.suptitle('Discrete caustic crossing, explicit shock branch, and open remesh', fontsize=13, weight='bold', y=0.99)
  figure.text(
    0.5, 0.015,
    'Test-derived research trace only: the upstream constant-invariant simple wave is prescribed; local shock/mesh/terminal success is not a closed physical cell or external validation.',
    ha='center', fontsize=8.1,
  )
  figure.subplots_adjust(left=0.06, right=0.98, bottom=0.075, top=0.91)
  png = _save_figure(figure, output / 'moc_caustic_shock_remesh.png')

  details = {
    'case_id': config['case_id'],
    'case_builder': config['case_builder'],
    'verification_test': config['verification_test'],
    'caustic_event': {
      'status': seed.event.status.value,
      'source_index': seed.event.source_index,
      'cell_kind': seed.event.cell_kind,
      'cell_vertices_m': [list(point) for point in seed.event.cell_vertices_m],
      'crossing_edge_indices': [list(pair) for pair in seed.event.crossing_edge_indices],
      'crossing_point_m': list(seed.event.caustic_point_m),
      'one_sided_states': one_sided_states,
    },
    'selection': {
      'upstream_edge_state_slot': request.upstream_edge_index,
      'selected_edge_index': selected_state['edge_index'],
      'selected_upstream_family': selected_state['family'],
      'downstream_invariant_family': request.downstream_invariant_family.value,
      'attached_shock_branch': request.local_bridge.compression.branch.value,
      'local_shock_invariant_residual': request.local_bridge.invariant_residual,
    },
    'result': result.as_report(),
    'post_shock_zone': {
      'cell_count': len(result.zone.cells),
      'node_count': len(result.zone.nodes),
      'mesh_forms_closed_zone': result.zone.topology.forms_closed_zone,
      'physical_closure_status': result.zone.physical_closure_status,
      'maximum_geometry_residual_m': result.zone.maximum_geometry_residual_m,
      'maximum_absolute_invariant_residual': result.zone.maximum_absolute_invariant_residual,
    },
    'claim_ceiling': str(config['claim_ceiling']),
  }
  json_path = _write_json(output / 'moc_caustic_shock_remesh.json', details)
  return _record(
    'moc-caustic-shock-remesh',
    'Test-derived discrete caustic, selected weak-shock branch, and open post-shock remesh',
    outputs=(png, geometry_csv, remesh_csv, json_path),
    inputs=(CASE_PATH, REPO_ROOT / 'tests/src/models/moc/test_caustic_terminal.py'),
    source_files=(
      REPO_ROOT / 'src/exhaust_plume/models/moc/source_strip.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/caustic_remesh.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/caustic_terminal.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/caustic_shock.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/caustic_bridge.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/caustic_restart.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/compression.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/free_boundary.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/post_shock.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/zone.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/primitives.py',
      REPO_ROOT / 'src/exhaust_plume/models/nozzle/exit_state.py',
    ),
    units={
      'position': 'm', 'Mach': '1', 'flow_angle': 'rad', 'static_pressure': 'Pa',
      'total_pressure': 'Pa', 'characteristic_invariant': 'rad',
      'shock_angle_residual': 'rad', 'geometry_residual': 'm',
    },
    validity='Only the bounded crossed-edge event, reconstructed one-sided states, explicitly selected edge/invariant/shock branch, and solver-retained open-terminal remesh are plotted. The test-provided reference handoff and prescribed simple-wave trace remain explicit inputs.',
    evidence_class=str(config['evidence_class']),
    claim_ceiling=str(config['claim_ceiling']),
    model_status='test-derived open research path; physical closure false; chain promotion blocked',
    details={
      'case_id': config['case_id'],
      'event_status': seed.event.status.value,
      'crossing_edge_indices': [list(pair) for pair in seed.event.crossing_edge_indices],
      'selected_edge_index': selected_state['edge_index'],
      'downstream_invariant_family': request.downstream_invariant_family.value,
      'attached_shock_branch': request.local_bridge.compression.branch.value,
      'shock_point_count': len(result.shock.shock_points_m),
      'maximum_shock_angle_residual_rad': result.shock_fit.maximum_shock_angle_residual_rad,
      'post_shock_cell_count': len(result.zone.cells),
      'terminal_downstream_mach_1': terminal.downstream_mach,
      'event_seam_verified': result.event_seam_verified,
      'shock_prefix_verified': result.shock_prefix_verified,
      'downstream_zone_verified': result.downstream_zone_verified,
      'terminal_verified': result.terminal_verified,
      'mesh_forms_closed_zone': result.zone.topology.forms_closed_zone,
      'physical_closure_verified': result.physical_closure_verified,
      'chain_promotion_blocked': result.chain_promotion_blocked,
      'test_reference_handoff_sample_count': len(result.incoming_handoff_states),
      'simple_wave_is_imposed_boundary_model': True,
    },
  )
####


def _build_architecture(output: Path) -> dict[str, Any]:
  from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

  graph: dict[str, Any] = {
    'columns': [
      'Model and data sources',
      'Readiness-gated adapters',
      'Versioned lifecycle and products',
      'Consumers and evidence',
    ],
    'nodes': [
      {'id': 'flow_models', 'column': 0, 'row': 0, 'label': 'Gas / nozzle and plume lanes\nZones · shock train · integral · MOC*'},
      {'id': 'table_asset', 'column': 0, 'row': 1, 'label': 'Signature-table asset'},
      {'id': 'optics', 'column': 0, 'row': 2, 'label': 'Optical profile + spatial support'},
      {'id': 'ray_request', 'column': 0, 'row': 3, 'label': 'Explicit ray request'},
      {'id': 'legacy_cli', 'column': 0, 'row': 4, 'label': 'Legacy study CLI'},
      {'id': 'visual_adapter', 'column': 1, 'row': 0, 'label': 'Visual provider adapters'},
      {'id': 'signature_bridge', 'column': 1, 'row': 1, 'label': 'Model-to-signature bridge\n+ projected-area operator'},
      {'id': 'table_provider', 'column': 1, 'row': 2, 'label': 'Table-lookup provider'},
      {'id': 'gray_provider', 'column': 1, 'row': 3, 'label': 'Gray ray-transfer provider'},
      {'id': 'lifecycle', 'column': 2, 'row': 1, 'label': 'Provider → session → immutable snapshot\nCapability + typed request'},
      {'id': 'visual_result', 'column': 2, 'row': 2, 'label': 'Visual sectioned-tube DTO'},
      {'id': 'signature_result', 'column': 2, 'row': 3, 'label': 'Spectral radiant-intensity DTO'},
      {'id': 'ray_result', 'column': 2, 'row': 4, 'label': 'Resolved ray-transfer DTO'},
      {'id': 'export', 'column': 3, 'row': 1, 'label': 'Serialization · mesh · galleries'},
      {'id': 'sensor', 'column': 3, 'row': 2, 'label': 'Explicit sensor / FPA operators'},
      {'id': 'validation', 'column': 3, 'row': 3, 'label': 'Validation / comparison reports'},
    ],
    'edges': [
      {'source': 'flow_models', 'target': 'visual_adapter', 'style': 'dashed'},
      {'source': 'flow_models', 'target': 'signature_bridge', 'style': 'dashed'},
      {'source': 'table_asset', 'target': 'table_provider', 'style': 'solid'},
      {'source': 'optics', 'target': 'signature_bridge', 'style': 'solid'},
      {'source': 'signature_bridge', 'target': 'gray_provider', 'style': 'solid'},
      {'source': 'ray_request', 'target': 'gray_provider', 'style': 'solid'},
      {'source': 'legacy_cli', 'target': 'flow_models', 'style': 'solid'},
      {'source': 'visual_adapter', 'target': 'lifecycle', 'style': 'solid'},
      {'source': 'table_provider', 'target': 'lifecycle', 'style': 'solid'},
      {'source': 'gray_provider', 'target': 'lifecycle', 'style': 'solid'},
      {'source': 'lifecycle', 'target': 'visual_result', 'style': 'solid'},
      {'source': 'lifecycle', 'target': 'signature_result', 'style': 'solid'},
      {'source': 'lifecycle', 'target': 'ray_result', 'style': 'solid'},
      {'source': 'visual_result', 'target': 'export', 'style': 'dashed'},
      {'source': 'signature_result', 'target': 'export', 'style': 'dashed'},
      {'source': 'signature_result', 'target': 'sensor', 'style': 'dashed'},
      {'source': 'ray_result', 'target': 'sensor', 'style': 'dashed'},
      {'source': 'visual_result', 'target': 'validation', 'style': 'dashed'},
      {'source': 'signature_result', 'target': 'validation', 'style': 'dashed'},
      {'source': 'ray_result', 'target': 'validation', 'style': 'dashed'},
      {'source': 'flow_models', 'target': 'validation', 'style': 'dashed'},
    ],
    'guardrails': [
      'MOC is a research lane and not a general production provider.',
      'Dashed edges do not imply every provider supports every lane or automatic claim promotion.',
      'A visual envelope, table lookup, or ray result does not by itself establish a detector measurement.',
    ],
  }
  json_path = _write_json(output / 'system_architecture_graph.json', graph)
  plt, _ = _matplotlib()
  figure, axis = plt.subplots(figsize=(13.2, 7.4))
  axis.set_xlim(0.0, 12.7)
  axis.set_ylim(0.0, 7.5)
  axis.axis('off')
  lefts = (0.2, 3.35, 6.5, 9.65)
  box_width = 2.75
  box_height = 0.76
  top_center = 6.25
  row_step = 1.08
  palette = ('#eaf2f8', '#fdf0d5', '#e8f5e9', '#f3e9f7')
  positions: dict[str, tuple[float, float]] = {}
  for column_index, column_name in enumerate(graph['columns']):
    axis.text(lefts[column_index] + box_width / 2.0, 7.08, column_name, ha='center', va='center', fontsize=9, fontweight='bold')
  ####
  for node in graph['nodes']:
    x_left = lefts[node['column']]
    y_center = top_center - row_step * node['row']
    positions[node['id']] = (x_left + box_width / 2.0, y_center)
  ####
  for edge in graph['edges']:
    start = positions[edge['source']]
    end = positions[edge['target']]
    if edge['source'] == 'legacy_cli' and edge['target'] == 'flow_models':
      route_x = lefts[0] - 0.12
      source_left = start[0] - box_width / 2.0
      target_left = end[0] - box_width / 2.0
      axis.plot((source_left, route_x, route_x), (start[1], start[1], end[1]), color='#52616b', linewidth=0.8, zorder=1)
      axis.add_patch(FancyArrowPatch(
        (route_x, end[1]),
        (target_left, end[1]),
        arrowstyle='-|>',
        mutation_scale=9,
        linewidth=0.8,
        color='#52616b',
        shrinkA=0,
        shrinkB=27,
        zorder=1,
      ))
      continue
    ####
    axis.add_patch(FancyArrowPatch(
      start,
      end,
      arrowstyle='-|>',
      mutation_scale=9,
      linewidth=0.8,
      color='#52616b',
      linestyle='-' if edge['style'] == 'solid' else '--',
      shrinkA=27,
      shrinkB=27,
      connectionstyle='arc3,rad=0.0',
      zorder=1,
    ))
  ####
  for node in graph['nodes']:
    x_center, y_center = positions[node['id']]
    patch = FancyBboxPatch(
      (x_center - box_width / 2.0, y_center - box_height / 2.0),
      box_width,
      box_height,
      boxstyle='round,pad=0.04,rounding_size=0.06',
      facecolor=palette[node['column']],
      edgecolor='#44515b',
      linewidth=0.8,
      zorder=2,
    )
    axis.add_patch(patch)
    axis.text(x_center, y_center, node['label'], ha='center', va='center', fontsize=7.1, zorder=3)
  ####
  implemented_handle, = axis.plot([], [], color='#52616b', linestyle='-', linewidth=1.2, label='implemented path')
  conditional_handle, = axis.plot([], [], color='#52616b', linestyle='--', linewidth=1.2, label='conditional / consumer / evidence link')
  figure.legend(
    (implemented_handle, conditional_handle),
    ('implemented path', 'conditional / consumer / evidence link'),
    loc='lower right',
    bbox_to_anchor=(0.99, 0.01),
    fontsize=7,
    frameon=False,
  )
  figure.text(0.02, 0.02, '* MOC: research-only; provider support and claim readiness are lane-specific.', fontsize=7.5, va='bottom')
  figure.subplots_adjust(left=0.02, right=0.99, top=0.98, bottom=0.08)
  png = _save_figure(figure, output / 'system_architecture.png')
  return _record(
    'system-architecture',
    'System architecture and versioned product flow',
    outputs=(png, json_path),
    inputs=(REPO_ROOT / 'docs/whitepaper/system_architecture.md',),
    source_files=(REPO_ROOT / 'src/exhaust_plume/contracts/lifecycle_v1.py', REPO_ROOT / 'src/exhaust_plume/api/v1.py', REPO_ROOT / 'src/exhaust_plume/products/model_signature.py', REPO_ROOT / 'src/exhaust_plume/providers/signature_table.py', REPO_ROOT / 'src/exhaust_plume/providers/gray_ray_transfer.py', REPO_ROOT / 'src/exhaust_plume/validation/fpa_operators.py'),
    units={'coordinates': 'layout only; not physical axes'},
    validity='Architecture/dataflow relation only; conditional edges are dashed and MOC is marked research-only.',
    evidence_class='source-grounded architecture map with exact node/edge backing JSON',
    claim_ceiling='Not a complete runtime call graph, claim of universal provider capability, or validation result.',
    model_status='interface-and-workflow map',
    details={'node_count': len(graph['nodes']), 'edge_count': len(graph['edges']), 'guardrails': graph['guardrails']},
  )
####


def _build_simple_plume(output: Path) -> dict[str, Any]:
  from exhaust_plume.models.plume.plume_solve import calculatePlumeZones

  case = _json(SIMPLE_PLUME_CASE)
  inputs = case['inputs']
  zones, diagnostics = calculatePlumeZones(
    nozzle_mach=inputs['nozzle_mach'],
    nozzle_total_temperature=inputs['nozzle_total_temperature_K'],
    nozzle_total_pressure=inputs['nozzle_total_pressure_Pa'],
    nozzle_radius=inputs['nozzle_radius_m'],
    atmospheric_pressure=inputs['atmospheric_pressure_Pa'],
    gamma=inputs['gamma'],
    num_expansion_lines=inputs['num_expansion_lines'],
    num_compression_lines=inputs['num_compression_lines'],
    num_plumes=inputs['num_plumes'],
  )
  expected = case.get('output_summary', {})
  if expected and len(zones) != expected.get('zone_count', len(zones)):
    raise ValueError('simple-plume regenerated zone count differs from its regression fixture')
  ####
  zone_types = [zone.type.name for zone in zones]
  if expected.get('zone_types') and zone_types != expected['zone_types']:
    raise ValueError('simple-plume regenerated zone types differ from its regression fixture')
  ####
  terminal_state = {
    'last_zone_mach': float(zones[-1].mach) if zones else None,
    'last_zone_static_pressure_Pa': float(zones[-1].static_pressure) if zones else None,
    'last_zone_static_temperature_K': float(zones[-1].static_temperature) if zones else None,
  }
  fixture_terminal_state = {field: expected[field] for field in terminal_state if field in expected}
  terminal_state_delta = {
    field: terminal_state[field] - expected[field]
    for field in fixture_terminal_state
  }
  terminal_state_matches = {
    field: bool(np.isclose(terminal_state[field], expected[field], rtol=1.0e-12, atol=1.0e-12))
    for field in fixture_terminal_state
  }
  if zones:
    last_zone = zones[-1]
    if 'last_zone_geometry_all_finite' in expected:
      last_geometry_finite = bool(np.isfinite(np.asarray(last_zone.coordinates.corners_ru, dtype=float)).all())
      if last_geometry_finite is not expected['last_zone_geometry_all_finite']:
        raise ValueError('simple-plume terminal geometry validity differs from its regression fixture')
      ####
    ####
  ####
  plt, Polygon = _matplotlib()
  figure, axis = plt.subplots(figsize=(11.0, 3.8))
  palette = {'Isentropic': '#4c78a8', 'ExpansionFan': '#f2cf5b', 'ObliqueShock': '#e45756'}
  rows: list[dict[str, Any]] = []
  seen: set[str] = set()
  maximum_radius = 0.0
  axis_snap_tolerance = 64.0 * np.finfo(float).eps * max(abs(float(inputs['nozzle_radius_m'])), np.finfo(float).tiny)
  for zone_index, zone in enumerate(zones, start=1):
    corners = np.asarray(zone.coordinates.corners_ru, dtype=float)
    finite = bool(np.isfinite(corners).all())
    render_corners = corners.copy()
    near_axis = np.abs(render_corners[:, 1]) <= axis_snap_tolerance
    render_corners[near_axis, 1] = 0.0
    color = palette.get(zone.type.name, '#9d9d9d')
    if finite:
      axis.add_patch(Polygon(render_corners, closed=True, facecolor=color, edgecolor='#333333', linewidth=0.65, alpha=0.32))
      reflected_corners = render_corners.copy()
      reflected_corners[:, 1] *= -1.0
      axis.add_patch(Polygon(reflected_corners, closed=True, facecolor=color, edgecolor='#333333', linewidth=0.65, alpha=0.32))
      maximum_radius = max(maximum_radius, float(np.max(np.abs(render_corners[:, 1]))))
      center = render_corners.mean(axis=0)
      axis.text(center[0], center[1], str(zone_index), ha='center', va='center', fontsize=6)
    else:
      center = np.array([np.nan, np.nan])
    ####
    if zone.type.name not in seen:
      axis.plot([], [], color=color, linewidth=7, alpha=0.45, label=zone.type.name)
      seen.add(zone.type.name)
    ####
    for corner_index, (x_value, radius_value) in enumerate(render_corners):
      rows.append({
        'zone_index_1': zone_index,
        'plume_index_1': zone.plume_index,
        'group_number_1': zone.group_number,
        'group_index_1': zone.group_index,
        'zone_type': zone.type.name,
        'zone_label': zone.label,
        'corner_index_1': corner_index + 1,
        'x_m': float(x_value) if np.isfinite(x_value) else None,
        'radius_m': float(radius_value) if np.isfinite(radius_value) else None,
        'mach_number_1': float(zone.mach),
        'static_pressure_Pa': float(zone.static_pressure),
        'static_temperature_K': float(zone.static_temperature),
        'geometry_valid': finite,
      })
    ####
  ####
  axis.axhline(0.0, color='black', linewidth=0.8, label='symmetry axis')
  axis.set_xlabel('Axial coordinate, $x$ [m]')
  axis.set_ylabel('Signed radial coordinate, $r$ [m]')
  axis.set_ylim(-1.12 * maximum_radius, 1.12 * maximum_radius)
  axis.set_title(f"Legacy axisymmetric underexpanded zone construction — {len(zones)} zones")
  axis.text(
    0.02,
    0.98,
    'Engineering study model; not a resolved flow field or physical validation',
    transform=axis.transAxes,
    ha='left',
    va='top',
    fontsize=8,
    bbox={'facecolor': 'white', 'alpha': 0.85, 'edgecolor': 'none'},
  )
  axis.legend(loc='best', fontsize=8)
  axis.set_aspect('equal', adjustable='box')
  figure.tight_layout()
  png = _save_figure(figure, output / 'simple_plume_zones.png')
  table = _write_csv(
    output / 'simple_plume_zones.csv',
    ('zone_index_1', 'plume_index_1', 'group_number_1', 'group_index_1', 'zone_type', 'zone_label', 'corner_index_1', 'x_m', 'radius_m', 'mach_number_1', 'static_pressure_Pa', 'static_temperature_K', 'geometry_valid'),
    rows,
  )
  return _record(
    'simple-plume',
    'Legacy underexpanded zone and shock-cell construction',
    outputs=(png, table),
    inputs=(SIMPLE_PLUME_CASE,),
    source_files=(REPO_ROOT / 'src/exhaust_plume/models/plume/plume_solve.py',),
    units={'x_m': 'm', 'radius_m': 'm', 'mach_number_1': '1', 'static_pressure_Pa': 'Pa', 'static_temperature_K': 'K'},
    validity='The display mirrors finite polygons across the symmetry axis; the CSV stores the nonnegative-radius half-plane, snapping symmetry-axis residuals within the recorded roundoff tolerance to zero. Each corner row carries geometry_valid; non-finite legacy placeholder geometry is not plotted.',
    evidence_class='legacy regression case regenerated from fixture inputs',
    claim_ceiling=case.get('trust_basis', 'Engineering approximation; no external physical validation.'),
    model_status=str(diagnostics.get('regime', 'unknown')),
    details={
      'case_id': case.get('case_id'),
      'fixture_source_revision': case.get('source_revision'),
      'fixture_package_version': expected.get('package_version'),
      'zone_count': len(zones),
      'zone_types': zone_types,
      **terminal_state,
      'fixture_comparison': {
        'zone_count_matches': len(zones) == expected.get('zone_count', len(zones)),
        'zone_types_match': zone_types == expected.get('zone_types', zone_types),
        'terminal_state_expected': fixture_terminal_state,
        'terminal_state_delta': terminal_state_delta,
        'terminal_state_matches_at_rtol_1e-12_atol_1e-12': terminal_state_matches,
      },
      'termination': diagnostics.get('termination'),
      'display_mirrored_across_symmetry_axis': True,
      'csv_uses_nonnegative_radius_half_plane': True,
      'symmetry_axis_roundoff_snap_tolerance_m': axis_snap_tolerance,
    },
  )
####


def _straight_integral_result(config: Mapping[str, Any]) -> Any:
  from math import pow

  from exhaust_plume.contracts.handoff import PlumeFluxSection
  from exhaust_plume.models.gas.calorically_perfect import CaloricallyPerfectGas
  from exhaust_plume.models.integral.straight import IntegralStraightConfiguration, continue_straight_plume
  from exhaust_plume.models.nozzle.contracts import AmbientInput, NozzleExitInput
  from exhaust_plume.models.nozzle.exit_state import derive_ambient_state, derive_uniform_nozzle_exit

  gas = CaloricallyPerfectGas.dry_air(gamma=float(config['gamma']))
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=config['ambient_pressure_Pa'], temperature_K=config['ambient_temperature_K']),
    gas,
  )
  pressure_ratio = pow(1.0 + (gas.gamma - 1.0) * float(config['mach']) ** 2 / 2.0, gas.gamma / (gas.gamma - 1.0))
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=config['mach'],
      total_pressure_Pa=float(config['ambient_pressure_Pa']) * pressure_ratio,
      total_temperature_K=config['total_temperature_K'],
      exit_radius_m=config['exit_radius_m'],
    ),
    gas,
  )
  handoff = PlumeFluxSection.from_nozzle_exit(exit_state, ambient_pressure_Pa=ambient.pressure_Pa)
  return continue_straight_plume(
    handoff=handoff,
    ambient=ambient,
    gas=gas,
    config=IntegralStraightConfiguration(
      max_axial_distance_m=config['max_axial_distance_m'],
      step_m=config['step_m'],
      entrainment_coefficient=config['entrainment_coefficient'],
    ),
  )
####


def _build_straight_integral(output: Path, config: Mapping[str, Any]) -> dict[str, Any]:
  result = _straight_integral_result(config)
  plt, _ = _matplotlib()
  figure, axes = plt.subplots(2, 2, figsize=(9.0, 6.4), sharex=True)
  x = [state.x_m for state in result.states]
  series = (
    ('mass_flow_rate_kg_s', 'Mass flow [kg s$^{-1}$]', [state.mass_flow_rate_kg_s for state in result.states]),
    ('velocity_mps', 'Velocity [m s$^{-1}$]', [state.velocity_mps for state in result.states]),
    ('temperature_K', 'Temperature [K]', [state.temperature_K for state in result.states]),
    ('radius_m', 'Equivalent radius [m]', [state.radius_m for state in result.states]),
  )
  rows: list[dict[str, Any]] = []
  for state in result.states:
    rows.append({
      'x_m': state.x_m,
      'mass_flow_rate_kg_s': state.mass_flow_rate_kg_s,
      'momentum_flux_N': state.momentum_flux_N,
      'total_enthalpy_flux_W': state.total_enthalpy_flux_W,
      'velocity_mps': state.velocity_mps,
      'temperature_K': state.temperature_K,
      'pressure_Pa': state.pressure_Pa,
      'density_kgpm3': state.density_kgpm3,
      'radius_m': state.radius_m,
    })
  ####
  for axis, (_field, label, values) in zip(axes.flat, series, strict=True):
    axis.plot(x, values, color='#4c78a8', marker='o', markersize=2.5)
    axis.set_ylabel(label)
    axis.set_xlabel('Axial coordinate, $x$ [m]')
  ####
  figure.suptitle('Straight integral continuation — explicit entrainment closure', y=0.99)
  figure.text(0.5, 0.94, 'Calorically perfect gas; pressure matched; finite domain limit is not a physical endpoint', ha='center', fontsize=8)
  figure.tight_layout(rect=(0.0, 0.02, 1.0, 0.90))
  png = _save_figure(figure, output / 'straight_integral.png')
  table = _write_csv(
    output / 'straight_integral.csv',
    ('x_m', 'mass_flow_rate_kg_s', 'momentum_flux_N', 'total_enthalpy_flux_W', 'velocity_mps', 'temperature_K', 'pressure_Pa', 'density_kgpm3', 'radius_m'),
    rows,
  )
  return _record(
    'straight-integral',
    'Straight integral plume profiles and conserved quantities',
    outputs=(png, table),
    inputs=(CASE_PATH,),
    source_files=(REPO_ROOT / 'src/exhaust_plume/models/integral/straight.py', REPO_ROOT / 'src/exhaust_plume/models/nozzle/exit_state.py'),
    units={'x_m': 'm', 'mass_flow_rate_kg_s': 'kg s^-1', 'momentum_flux_N': 'N', 'total_enthalpy_flux_W': 'W', 'velocity_mps': 'm s^-1', 'temperature_K': 'K', 'pressure_Pa': 'Pa', 'density_kgpm3': 'kg m^-3', 'radius_m': 'm'},
    validity='All requested stations are model-valid samples; result termination_is_physical is false for the spatial-domain limit.',
    evidence_class=str(config['evidence_class']),
    claim_ceiling=str(config['claim_ceiling']),
    model_status=f'{result.termination_reason.value}; physical={result.termination_is_physical}',
    details={'case_id': config['case_id'], 'conservation_residuals': dict(result.conservation_residuals), 'station_count': len(result.states)},
  )
####


def _curved_integral_result(config: Mapping[str, Any]) -> Any:
  from exhaust_plume.models.plume.curved_plume_closures import ConstantEntrainment, CurvedPlumeOptions
  from exhaust_plume.models.plume.curved_plume_solver import solveCurvedPlume
  from exhaust_plume.models.plume.curved_plume_state import AmbientState, CurvedPlumeSource, UniformAmbientField

  source_config = config['source']
  ambient_config = config['ambient']
  ambient = AmbientState.fromIdealGas(
    velocity_mps=np.asarray(ambient_config['velocity_mps'], dtype=float),
    pressure_Pa=ambient_config['pressure_Pa'],
    temperature_K=ambient_config['temperature_K'],
    specific_heat_JpkgK=ambient_config['specific_heat_JpkgK'],
    gas_constant_JpkgK=ambient_config['gas_constant_JpkgK'],
  )
  source = CurvedPlumeSource(
    position_m=np.asarray(source_config['position_m'], dtype=float),
    velocity_mps=np.asarray(source_config['velocity_mps'], dtype=float),
    mass_flow_kgps=source_config['mass_flow_kgps'],
    temperature_K=source_config['temperature_K'],
    static_pressure_Pa=source_config['static_pressure_Pa'],
    specific_heat_JpkgK=source_config['specific_heat_JpkgK'],
    gas_constant_JpkgK=source_config['gas_constant_JpkgK'],
    exhaust_mass_fraction=source_config['exhaust_mass_fraction'],
  )
  options = CurvedPlumeOptions(
    max_arc_length_m=config['max_arc_length_m'],
    number_of_stations=config['number_of_stations'],
    relative_tolerance=config['relative_tolerance'],
    absolute_tolerance=config['absolute_tolerance'],
    max_step_m=config['max_step_m'],
  )
  return solveCurvedPlume(
    source=source,
    ambient_field=UniformAmbientField(ambient),
    entrainment_model=ConstantEntrainment(config['entrainment_kgpspm']),
    options=options,
  )
####


def _build_curved_integral(output: Path, config: Mapping[str, Any]) -> tuple[dict[str, Any], Any]:
  result = _curved_integral_result(config)
  plt, _ = _matplotlib()
  figure, axes = plt.subplots(2, 2, figsize=(9.2, 6.8))
  arc = [station.arc_length_m for station in result.stations]
  x = [float(station.position_m[0]) for station in result.stations]
  y = [float(station.position_m[1]) for station in result.stations]
  speed = [float(np.linalg.norm(station.velocity_mps)) for station in result.stations]
  temperature = [station.temperature_K for station in result.stations]
  mass_flow = [station.mass_flow_kgps for station in result.stations]
  exhaust_fraction = [station.exhaust_mass_fraction for station in result.stations]
  scatter = axes[0, 0].scatter(x, y, c=temperature, cmap='inferno', s=16)
  axes[0, 0].plot(x, y, color='#333333', linewidth=0.7)
  axes[0, 0].set_xlabel('Position $x$ [m]')
  axes[0, 0].set_ylabel('Position $y$ [m]')
  axes[0, 0].set_title('Planform; color = temperature [K]')
  figure.colorbar(scatter, ax=axes[0, 0], label='Temperature [K]')
  axes[0, 1].plot(arc, temperature, color='#e45756')
  axes[0, 1].set_ylabel('$T$ [K]')
  axes[1, 0].plot(arc, speed, color='#4c78a8')
  axes[1, 0].set_ylabel('Speed [m s$^{-1}$]')
  mass_axis = axes[1, 1]
  fraction_axis = mass_axis.twinx()
  mass_line, = mass_axis.plot(arc, mass_flow, label='total mass flow', color='#59a14f')
  fraction_line, = fraction_axis.plot(arc, exhaust_fraction, label='exhaust-origin mass fraction', color='#b07aa1')
  mass_axis.set_ylabel('Total mass flow [kg s$^{-1}$]')
  fraction_axis.set_ylabel('Exhaust-origin mass fraction [1]')
  mass_axis.legend((mass_line, fraction_line), (mass_line.get_label(), fraction_line.get_label()), fontsize=7, loc='center right')
  for axis in (axes[0, 1], axes[1, 0], axes[1, 1]):
    axis.set_xlabel('Arc length, $s$ [m]')
  ####
  figure.suptitle('Curved integral plume — constant ambient and entrainment demonstration', y=0.99)
  figure.text(0.5, 0.94, 'Synthetic closure case; domain termination is not a physical plume endpoint', ha='center', fontsize=8)
  figure.tight_layout(rect=(0.0, 0.02, 1.0, 0.90))
  png = _save_figure(figure, output / 'curved_integral.png')
  rows = []
  for station in result.stations:
    rows.append({
      'arc_length_m': station.arc_length_m,
      'x_m': float(station.position_m[0]),
      'y_m': float(station.position_m[1]),
      'z_m': float(station.position_m[2]),
      'velocity_x_mps': float(station.velocity_mps[0]),
      'velocity_y_mps': float(station.velocity_mps[1]),
      'velocity_z_mps': float(station.velocity_mps[2]),
      'speed_mps': float(np.linalg.norm(station.velocity_mps)),
      'mass_flow_kgps': station.mass_flow_kgps,
      'exhaust_mass_flow_kgps': station.exhaust_mass_flow_kgps,
      'exhaust_mass_fraction_1': station.exhaust_mass_fraction,
      'temperature_K': station.temperature_K,
      'density_kgpm3': station.density_kgpm3,
      'pressure_Pa': station.pressure_Pa,
    })
  ####
  table = _write_csv(
    output / 'curved_integral.csv',
    ('arc_length_m', 'x_m', 'y_m', 'z_m', 'velocity_x_mps', 'velocity_y_mps', 'velocity_z_mps', 'speed_mps', 'mass_flow_kgps', 'exhaust_mass_flow_kgps', 'exhaust_mass_fraction_1', 'temperature_K', 'density_kgpm3', 'pressure_Pa'),
    rows,
  )
  record = _record(
    'curved-integral',
    'Curved integral trajectory, state, and mixture-tracer profiles',
    outputs=(png, table),
    inputs=(CASE_PATH,),
    source_files=(REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_solver.py', REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_closures.py', REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_state.py'),
    units={'arc_length_m': 'm', 'position': 'm', 'velocity': 'm s^-1', 'mass_flow': 'kg s^-1', 'exhaust_mass_fraction_1': '1', 'temperature_K': 'K', 'density_kgpm3': 'kg m^-3', 'pressure_Pa': 'Pa'},
    validity='All solver-returned station states are retained; no event-based physical termination is enabled in this case.',
    evidence_class=str(config['evidence_class']),
    claim_ceiling=str(config['claim_ceiling']),
    model_status=str(result.termination.value),
    details={'case_id': config['case_id'], 'station_count': len(result.stations), 'function_evaluations': result.function_evaluations, 'solver_message': result.solver_message},
  )
  return record, result
####


def _build_curved_integral_top_hat_profiles(
    output: Path,
    config: Mapping[str, Any],
    result: Any,
) -> dict[str, Any]:
  selected_indices = tuple(sorted({0, len(result.stations) // 2, len(result.stations) - 1}))
  selected_stations = tuple(result.stations[index] for index in selected_indices)
  normalized_cross_stream = np.linspace(-1.0, 1.0, 81)
  ambient = config['ambient']
  ambient_velocity = np.asarray(ambient['velocity_mps'], dtype=float)
  entrainment = float(config['entrainment_kgpspm'])
  ambient_total_enthalpy = (
    float(ambient['specific_heat_JpkgK']) * float(ambient['temperature_K'])
    + 0.5 * float(ambient_velocity @ ambient_velocity)
  )
  initial = result.stations[0]
  max_residuals = {
    'mass_balance': 0.0,
    'momentum_balance': 0.0,
    'energy_balance': 0.0,
    'exhaust_tracer_flow': 0.0,
    'area_continuity': 0.0,
  }
  station_residuals: dict[int, dict[str, float]] = {}
  for station_index, station in enumerate(result.stations):
    expected_mass_flow = initial.mass_flow_kgps + entrainment * station.arc_length_m
    expected_momentum = initial.momentum_flux_N + entrainment * ambient_velocity * station.arc_length_m
    expected_energy = initial.total_energy_flow_W + entrainment * ambient_total_enthalpy * station.arc_length_m
    residuals = {
      'mass_balance': abs(station.mass_flow_kgps - expected_mass_flow) / max(abs(expected_mass_flow), 1.0),
      'momentum_balance': float(np.linalg.norm(station.momentum_flux_N - expected_momentum)) / max(float(np.linalg.norm(expected_momentum)), 1.0),
      'energy_balance': abs(station.total_energy_flow_W - expected_energy) / max(abs(expected_energy), 1.0),
      'exhaust_tracer_flow': abs(station.exhaust_mass_flow_kgps - initial.exhaust_mass_flow_kgps) / max(abs(initial.exhaust_mass_flow_kgps), 1.0),
      'area_continuity': abs(station.density_kgpm3 * station.speed_mps * station.area_m2 - station.mass_flow_kgps) / max(abs(station.mass_flow_kgps), 1.0),
    }
    station_residuals[station_index] = residuals
    for name, value in residuals.items():
      max_residuals[name] = max(max_residuals[name], value)
    ####
  ####

  plt, _ = _matplotlib()
  figure, axes = plt.subplots(2, 2, figsize=(9.6, 6.6))
  colors = ('#4c78a8', '#f28e2b', '#59a14f')
  panels = (
    ('speed_mps', 'Speed [m s$^{-1}$]', lambda state: state.speed_mps),
    ('temperature_K', 'Temperature [K]', lambda state: state.temperature_K),
    ('density_kgpm3', 'Density [kg m$^{-3}$]', lambda state: state.density_kgpm3),
    ('exhaust_mass_fraction_1', 'Exhaust-origin tracer fraction [1]', lambda state: state.exhaust_mass_fraction),
  )
  for axis, (field, ylabel, value_of) in zip(axes.flat, panels, strict=True):
    for color, station_index, station in zip(colors, selected_indices, selected_stations, strict=True):
      value = float(value_of(station))
      axis.plot(
        normalized_cross_stream,
        np.full_like(normalized_cross_stream, value),
        color=color,
        linewidth=1.8,
        label=f"$s={station.arc_length_m:g}$ m",
      )
      if field == 'speed_mps':
        axis.text(
          0.03, 0.95 - 0.08 * selected_indices.index(station_index),
          f"$b={station.radius_m:.3g}$ m",
          transform=axis.transAxes,
          color=color,
          fontsize=7,
          va='top',
        )
      ####
    ####
    axis.set_ylabel(ylabel)
    axis.set_xlabel('Signed local cross-stream coordinate, $n/b$ [1]')
    axis.set_xlim(-1.02, 1.02)
    axis.grid(alpha=0.2)
  ####
  rows: list[dict[str, Any]] = []
  for station_index, station in zip(selected_indices, selected_stations, strict=True):
    for eta in normalized_cross_stream:
      rows.append({
        'station_index': station_index,
        'arc_length_m': station.arc_length_m,
        'centerline_x_m': float(station.position_m[0]),
        'centerline_y_m': float(station.position_m[1]),
        'centerline_z_m': float(station.position_m[2]),
        'equivalent_radius_m': station.radius_m,
        'normalized_cross_stream_n_over_b': float(eta),
        'cross_stream_n_m': float(eta) * station.radius_m,
        'speed_mps': station.speed_mps,
        'temperature_K': station.temperature_K,
        'density_kgpm3': station.density_kgpm3,
        'exhaust_origin_mass_fraction_1': station.exhaust_mass_fraction,
        'mass_flow_kgps': station.mass_flow_kgps,
        'area_m2': station.area_m2,
        'mass_balance_relative_residual': station_residuals[station_index]['mass_balance'],
        'momentum_balance_relative_residual': station_residuals[station_index]['momentum_balance'],
        'energy_balance_relative_residual': station_residuals[station_index]['energy_balance'],
        'exhaust_tracer_flow_relative_residual': station_residuals[station_index]['exhaust_tracer_flow'],
        'area_continuity_relative_residual': station_residuals[station_index]['area_continuity'],
      })
    ####
  ####
  station_handles, station_labels = axes.flat[0].get_legend_handles_labels()
  figure.legend(
    station_handles,
    station_labels,
    title='Centerline station',
    fontsize=7,
    title_fontsize=7,
    loc='upper center',
    bbox_to_anchor=(0.5, 0.93),
    ncol=3,
  )
  figure.suptitle('Curved integral cross-stream reconstruction — uniform top-hat closure', y=0.99)
  figure.text(
    0.5, 0.055,
    'Every profile is radially uniform by closure; no shear layer, radial species field, or ambient exterior is resolved.\n'
    f"Maximum relative residuals: mass={max_residuals['mass_balance']:.2e}, "
    f"momentum={max_residuals['momentum_balance']:.2e}, energy={max_residuals['energy_balance']:.2e}, "
    f"tracer flow={max_residuals['exhaust_tracer_flow']:.2e}, area continuity={max_residuals['area_continuity']:.2e}.",
    ha='center', va='bottom', fontsize=7.4,
    bbox={'facecolor': '#f3f7fb', 'edgecolor': '#6b879f', 'alpha': 0.97},
  )
  figure.tight_layout(rect=(0.0, 0.15, 1.0, 0.88))
  png = _save_figure(figure, output / 'curved_integral_top_hat_profiles.png')
  table = _write_csv(
    output / 'curved_integral_top_hat_profiles.csv',
    (
      'station_index', 'arc_length_m', 'centerline_x_m', 'centerline_y_m',
      'centerline_z_m', 'equivalent_radius_m', 'normalized_cross_stream_n_over_b',
      'cross_stream_n_m', 'speed_mps', 'temperature_K', 'density_kgpm3',
      'exhaust_origin_mass_fraction_1', 'mass_flow_kgps', 'area_m2',
      'mass_balance_relative_residual', 'momentum_balance_relative_residual',
      'energy_balance_relative_residual', 'exhaust_tracer_flow_relative_residual',
      'area_continuity_relative_residual',
    ),
    rows,
  )
  return _record(
    'curved-integral-top-hat-profiles',
    'Curved integral cross-stream states and exhaust-origin tracer under the uniform top-hat closure',
    outputs=(png, table),
    inputs=(CASE_PATH,),
    source_files=(
      REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_solver.py',
      REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_state.py',
      REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_closures.py',
    ),
    units={
      'arc_length_m': 'm',
      'normalized_cross_stream_n_over_b': '1',
      'cross_stream_n_m': 'm in a local centerline-normal section',
      'speed_mps': 'm s^-1',
      'temperature_K': 'K',
      'density_kgpm3': 'kg m^-3',
      'exhaust_origin_mass_fraction_1': '1; passive origin tracer, not chemical speciation',
      'relative balance residuals': '1; independently evaluated for the constant-ambient, constant-entrainment fixture',
    },
    validity=(
      'Cross-stream values are constant within the modeled equivalent circular section by the explicit top-hat closure. '
      'No radial gradients, shear layer, chemical species field, or exterior ambient profile are solved.'
    ),
    evidence_class='synthetic curved-integral case with source-backed top-hat reconstruction and balance diagnostics',
    claim_ceiling=(
      'Closure illustration only; flat cross-stream profiles are imposed by the integral model and are not radial-flow predictions, '
      'species chemistry, or external validation.'
    ),
    model_status=str(result.termination.value),
    details={
      'case_id': config['case_id'],
      'station_indices': list(selected_indices),
      'station_count': len(selected_stations),
      'radial_samples_per_station': len(normalized_cross_stream),
      'top_hat_assumption': True,
      'chemical_species_resolved': False,
      'balance_residuals_max_relative': max_residuals,
      'source_momentum_flux_invariant_checked': True,
      'source_total_enthalpy_flux_invariant_checked': True,
      'exhaust_origin_tracer_flow_invariant_checked': True,
    },
  )
####


def _build_curved_swept_mesh_frame(
  output: Path,
  config: Mapping[str, Any],
) -> dict[str, Any]:
  from matplotlib.lines import Line2D
  from mpl_toolkits.mplot3d.art3d import Poly3DCollection

  from exhaust_plume.models.plume.curved_plume_closures import (
    ConstantEntrainment,
    CurvedPlumeOptions,
  )
  from exhaust_plume.models.plume.curved_plume_geometry import generateCurvedPlumeMesh
  from exhaust_plume.models.plume.curved_plume_solver import solveCurvedPlume
  from exhaust_plume.models.plume.curved_plume_state import (
    AmbientState,
    ConstantDensityMixtureThermodynamics,
    CurvedPlumeSource,
    UniformAmbientField,
  )

  source_config = config['source']
  ambient_config = config['ambient']
  density = float(config['constant_density_kgpm3'])
  source = CurvedPlumeSource(
    position_m=np.asarray(source_config['position_m'], dtype=float),
    velocity_mps=np.asarray(source_config['velocity_mps'], dtype=float),
    mass_flow_kgps=float(source_config['mass_flow_kgps']),
    temperature_K=float(source_config['temperature_K']),
    static_pressure_Pa=float(source_config['static_pressure_Pa']),
  )
  ambient = AmbientState(
    velocity_mps=np.asarray(ambient_config['velocity_mps'], dtype=float),
    pressure_Pa=float(ambient_config['pressure_Pa']),
    temperature_K=float(ambient_config['temperature_K']),
    density_kgpm3=float(ambient_config['density_kgpm3']),
  )
  result = solveCurvedPlume(
    source=source,
    ambient_field=UniformAmbientField(ambient),
    entrainment_model=ConstantEntrainment(float(config['entrainment_kgpspm'])),
    thermodynamics=ConstantDensityMixtureThermodynamics(density),
    options=CurvedPlumeOptions(
      max_arc_length_m=float(config['max_arc_length_m']),
      number_of_stations=int(config['number_of_stations']),
      relative_tolerance=float(config['relative_tolerance']),
      absolute_tolerance=float(config['absolute_tolerance']),
      max_step_m=float(config['max_step_m']),
    ),
  )
  mesh = generateCurvedPlumeMesh(
    result=result,
    number_of_ring_vertices=int(config['number_of_ring_vertices']),
    initial_normal=np.asarray(config['initial_normal'], dtype=float),
    cap_ends=bool(config['cap_ends']),
  )

  ring_vertices = np.asarray(mesh.ring_vertices_m, dtype=float)
  offsets = ring_vertices - mesh.centerline_m[:, np.newaxis, :]
  radial_distance = np.linalg.norm(offsets, axis=2)
  radial_error = radial_distance - mesh.radii_m[:, np.newaxis]
  tangent_projection = np.einsum('ijk,ik->ij', offsets, mesh.tangents)
  frame_products = np.column_stack((
    np.einsum('ij,ij->i', mesh.tangents, mesh.normals),
    np.einsum('ij,ij->i', mesh.tangents, mesh.binormals),
    np.einsum('ij,ij->i', mesh.normals, mesh.binormals),
  ))
  frame_norm_errors = np.column_stack((
    np.linalg.norm(mesh.tangents, axis=1) - 1.0,
    np.linalg.norm(mesh.normals, axis=1) - 1.0,
    np.linalg.norm(mesh.binormals, axis=1) - 1.0,
  ))
  face_points = mesh.vertices_m[mesh.faces]
  triangle_areas = 0.5 * np.linalg.norm(
    np.cross(face_points[:, 1] - face_points[:, 0], face_points[:, 2] - face_points[:, 0]),
    axis=1,
  )
  station_count = len(result.stations)
  ring_size = mesh.number_of_ring_vertices
  max_radial_error = float(np.max(np.abs(radial_error)))
  max_tangent_projection = float(np.max(np.abs(tangent_projection)))
  max_frame_orthogonality = float(np.max(np.abs(frame_products)))
  max_frame_norm_error = float(np.max(np.abs(frame_norm_errors)))
  face_indices_valid = bool(mesh.faces.size == 0 or (
    int(mesh.faces.min()) >= 0 and int(mesh.faces.max()) < len(mesh.vertices_m)
  ))

  frame_rows: list[dict[str, Any]] = []
  for index, station in enumerate(result.stations):
    record: dict[str, Any] = {
      'station_index': index,
      'arc_length_m': float(station.arc_length_m),
      'centerline_x_m': float(mesh.centerline_m[index, 0]),
      'centerline_y_m': float(mesh.centerline_m[index, 1]),
      'centerline_z_m': float(mesh.centerline_m[index, 2]),
      'radius_m': float(mesh.radii_m[index]),
      'solver_tangent_x_1': float(mesh.tangents[index, 0]),
      'solver_tangent_y_1': float(mesh.tangents[index, 1]),
      'solver_tangent_z_1': float(mesh.tangents[index, 2]),
      'transported_normal_x_1': float(mesh.normals[index, 0]),
      'transported_normal_y_1': float(mesh.normals[index, 1]),
      'transported_normal_z_1': float(mesh.normals[index, 2]),
      'binormal_x_1': float(mesh.binormals[index, 0]),
      'binormal_y_1': float(mesh.binormals[index, 1]),
      'binormal_z_1': float(mesh.binormals[index, 2]),
      'tangent_normal_dot_1': float(frame_products[index, 0]),
      'tangent_binormal_dot_1': float(frame_products[index, 1]),
      'normal_binormal_dot_1': float(frame_products[index, 2]),
    }
    frame_rows.append(record)
  ####
  frame_csv = _write_csv(
    output / 'curved_swept_mesh_frames.csv',
    tuple(frame_rows[0].keys()),
    frame_rows,
  )

  vertex_rows: list[dict[str, Any]] = []
  for station_index in range(station_count):
    for ring_index in range(ring_size):
      vertex = ring_vertices[station_index, ring_index]
      offset = offsets[station_index, ring_index]
      vertex_rows.append({
        'vertex_index': station_index * ring_size + ring_index,
        'station_index': station_index,
        'ring_vertex_index': ring_index,
        'ring_angle_rad': 2.0 * np.pi * ring_index / ring_size,
        'centerline_x_m': float(mesh.centerline_m[station_index, 0]),
        'centerline_y_m': float(mesh.centerline_m[station_index, 1]),
        'centerline_z_m': float(mesh.centerline_m[station_index, 2]),
        'radius_m': float(mesh.radii_m[station_index]),
        'vertex_x_m': float(vertex[0]),
        'vertex_y_m': float(vertex[1]),
        'vertex_z_m': float(vertex[2]),
        'offset_tangent_dot_m': float(tangent_projection[station_index, ring_index]),
        'radial_error_m': float(radial_error[station_index, ring_index]),
        'offset_normal_m': float(offset @ mesh.normals[station_index]),
        'offset_binormal_m': float(offset @ mesh.binormals[station_index]),
      })
    ####
  ####
  vertex_csv = _write_csv(
    output / 'curved_swept_mesh_vertices.csv',
    tuple(vertex_rows[0].keys()),
    vertex_rows,
  )

  face_rows: list[dict[str, Any]] = []
  triangles_per_ring_span = 2 * ring_size
  for face_index, face in enumerate(mesh.faces):
    face_rows.append({
      'triangle_index': face_index,
      'ring_span_index': face_index // triangles_per_ring_span,
      'vertex_0': int(face[0]),
      'vertex_1': int(face[1]),
      'vertex_2': int(face[2]),
      'area_m2': float(triangle_areas[face_index]),
    })
  ####
  face_csv = _write_csv(
    output / 'curved_swept_mesh_faces.csv',
    ('triangle_index', 'ring_span_index', 'vertex_0', 'vertex_1', 'vertex_2', 'area_m2'),
    face_rows,
  )

  selected_indices = tuple(sorted({0, station_count // 4, station_count // 2, 3 * station_count // 4, station_count - 1}))
  plt, _ = _matplotlib()
  figure = plt.figure(figsize=(13.2, 8.0))
  mesh_axis = figure.add_subplot(2, 2, 1, projection='3d')
  projection_axis = figure.add_subplot(2, 2, 2)
  frame_axis = figure.add_subplot(2, 2, 3, projection='3d')
  evidence_axis = figure.add_subplot(2, 2, 4)

  cmap = plt.get_cmap('viridis')
  face_station = np.minimum(
    np.arange(len(mesh.faces)) // triangles_per_ring_span,
    station_count - 2,
  )
  face_colors = [cmap((float(index) + 0.5) / max(station_count - 1, 1)) for index in face_station]
  collection = Poly3DCollection(
    face_points,
    facecolors=face_colors,
    edgecolors=(0.12, 0.20, 0.27, 0.38),
    linewidths=0.22,
    alpha=0.88,
  )
  mesh_axis.add_collection3d(collection)
  mesh_axis.plot(
    mesh.centerline_m[:, 0], mesh.centerline_m[:, 1], mesh.centerline_m[:, 2],
    color='#202020', linewidth=1.15, label='solver centerline',
  )
  for station_index in selected_indices:
    ring = ring_vertices[station_index]
    closed_ring = np.vstack((ring, ring[0]))
    mesh_axis.plot(closed_ring[:, 0], closed_ring[:, 1], closed_ring[:, 2], color='#ffffff', linewidth=0.65, alpha=0.86)
  ####
  lower = np.min(mesh.vertices_m, axis=0)
  upper = np.max(mesh.vertices_m, axis=0)
  padding = 0.06 * np.maximum(upper - lower, np.max(mesh.radii_m))
  mesh_axis.set_xlim(lower[0] - padding[0], upper[0] + padding[0])
  mesh_axis.set_ylim(lower[1] - padding[1], upper[1] + padding[1])
  mesh_axis.set_zlim(lower[2] - padding[2], upper[2] + padding[2])
  mesh_axis.set_box_aspect(np.maximum(upper - lower, np.max(mesh.radii_m)))
  mesh_axis.set_xlabel('x [m]')
  mesh_axis.set_ylabel('y [m]')
  mesh_axis.set_zlabel('z [m]')
  mesh_axis.set_title('A. Sampled triangular tube from solver stations')
  mesh_axis.view_init(elev=23.0, azim=-56.0)
  mesh_axis.legend(loc='upper left', fontsize=7)
  mapper = plt.cm.ScalarMappable(cmap=cmap)
  mapper.set_array(np.asarray([item.arc_length_m for item in result.stations]))
  colorbar = figure.colorbar(mapper, ax=mesh_axis, fraction=0.045, pad=0.10)
  colorbar.set_label('Centerline arc length [m]')

  arc_values = np.asarray([item.arc_length_m for item in result.stations], dtype=float)
  for color, station_index in zip(('#4c78a8', '#f28e2b', '#59a14f'), selected_indices[::2], strict=True):
    ring_offset = offsets[station_index]
    ring_coordinates = np.column_stack((
      ring_offset @ mesh.normals[station_index],
      ring_offset @ mesh.binormals[station_index],
    ))
    closed_ring = np.vstack((ring_coordinates, ring_coordinates[0]))
    projection_axis.plot(
      closed_ring[:, 0], closed_ring[:, 1],
      color=color, linewidth=1.1, label=f"ring at $s={arc_values[station_index]:.2f}$ m",
    )
  ####
  projection_axis.set_aspect('equal', adjustable='box')
  projection_axis.set_xlabel('Local normal coordinate [m]')
  projection_axis.set_ylabel('Local binormal coordinate [m]')
  projection_axis.set_title('B. Three ring sections in their transported local frames')
  projection_axis.grid(alpha=0.2)
  projection_axis.legend(fontsize=7, loc='best')

  frame_length = 1.65 * float(np.max(mesh.radii_m))
  vector_specs = (
    ('tangent', mesh.tangents, '#e45756'),
    ('normal', mesh.normals, '#4c78a8'),
    ('binormal', mesh.binormals, '#59a14f'),
  )
  for vector_name, vectors, color in vector_specs:
    for station_index in selected_indices:
      origin = mesh.centerline_m[station_index]
      vector = vectors[station_index] * frame_length
      frame_axis.quiver(
        *origin, *vector,
        color=color,
        linewidth=0.9,
        arrow_length_ratio=0.18,
        normalize=False,
      )
    ####
  ####
  frame_axis.scatter(
    mesh.centerline_m[list(selected_indices), 0],
    mesh.centerline_m[list(selected_indices), 1],
    mesh.centerline_m[list(selected_indices), 2],
    color='#202020', s=9,
  )
  frame_axis.set_xlim(lower[0] - padding[0], upper[0] + padding[0])
  frame_axis.set_ylim(lower[1] - padding[1], upper[1] + padding[1])
  frame_axis.set_zlim(lower[2] - padding[2], upper[2] + padding[2])
  frame_axis.set_box_aspect(np.maximum(upper - lower, np.max(mesh.radii_m)))
  frame_axis.set_xlabel('x [m]')
  frame_axis.set_ylabel('y [m]')
  frame_axis.set_zlabel('z [m]')
  frame_axis.set_title('C. Rotation-minimizing frame triads at five stations')
  frame_axis.view_init(elev=23.0, azim=-56.0)
  frame_axis.legend(
    handles=[Line2D([0], [0], color=color, label=name) for name, _vectors, color in vector_specs],
    loc='upper left', fontsize=7,
  )

  evidence_axis.axis('off')
  evidence_axis.set_title('D. Discrete geometry and topology checks', loc='left')
  evidence_lines = (
    f'{station_count} solver stations; {ring_size} vertices per ring; caps={mesh.cap_ends}',
    f'{len(mesh.vertices_m)} vertices; {len(mesh.faces)} triangular faces',
    f'max |ring radius error| = {max_radial_error:.3e} m',
    f'max |ring offset · tangent| = {max_tangent_projection:.3e} m',
    f'max frame orthogonality residual = {max_frame_orthogonality:.3e}',
    f'max frame unit-length residual = {max_frame_norm_error:.3e}',
    f'min sampled triangle area = {float(np.min(triangle_areas)):.3e} m$^2$',
    f'face indices in range = {face_indices_valid}',
    f'solver termination = {result.termination.name}',
    'sampled checks do not certify continuous-surface topology',
  )
  evidence_axis.text(
    0.02, 0.94,
    '\n'.join(evidence_lines),
    transform=evidence_axis.transAxes,
    ha='left', va='top', fontsize=9.1, linespacing=1.7,
  )
  figure.suptitle('Curved-plume swept mesh and rotation-minimizing frames — synthetic test case', y=0.99)
  figure.text(
    0.5, 0.015,
    'The mesh is a sampled display envelope from a synthetic solver result; it is not a validated flow field or continuous-surface guarantee.',
    ha='center', fontsize=8.0,
  )
  figure.tight_layout(rect=(0.0, 0.045, 1.0, 0.95))
  png = _save_figure(figure, output / 'curved_swept_mesh_frame.png')

  details = {
    'case_id': config['case_id'],
    'verification_test': config['verification_test'],
    'solver_termination': result.termination.name,
    'solver_termination_code': result.termination.value,
    'solver_function_evaluations': int(result.function_evaluations),
    'station_count': station_count,
    'ring_vertex_count': ring_size,
    'vertex_count': int(len(mesh.vertices_m)),
    'triangle_count': int(len(mesh.faces)),
    'cap_ends': mesh.cap_ends,
    'face_indices_valid': face_indices_valid,
    'minimum_triangle_area_m2': float(np.min(triangle_areas)),
    'maximum_absolute_ring_radius_error_m': max_radial_error,
    'maximum_absolute_ring_tangent_projection_m': max_tangent_projection,
    'maximum_frame_orthogonality_residual_1': max_frame_orthogonality,
    'maximum_frame_unit_length_residual_1': max_frame_norm_error,
    'sampled_mesh_geometry_checks_pass': bool(
      max_radial_error <= 2.0e-13
      and max_tangent_projection <= 2.0e-13
      and max_frame_orthogonality <= 2.0e-13
      and max_frame_norm_error <= 2.0e-13
      and face_indices_valid
      and float(np.min(triangle_areas)) > 0.0
    ),
    'continuous_surface_topology_verified': False,
    'fluid_field_validated': False,
    'radiometric_claim': False,
  }
  json_path = _write_json(output / 'curved_swept_mesh_frame.json', details)
  return _record(
    'curved-swept-mesh-frame',
    'Curved plume sampled swept-tube mesh and rotation-minimizing frames',
    outputs=(png, frame_csv, vertex_csv, face_csv, json_path),
    inputs=(CASE_PATH, REPO_ROOT / 'tests/src/models/plume/test_curved_plume_geometry.py'),
    source_files=(
      REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_geometry.py',
      REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_solver.py',
      REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_closures.py',
      REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_state.py',
    ),
    units={
      'centerline_position': 'm',
      'radius': 'm',
      'frame_vectors': 'unitless orthonormal directions in the declared test frame',
      'ring_angle': 'rad',
      'triangle_area': 'm^2 for discrete display facets',
      'mesh_residuals': 'm or unitless as named; direct sampled geometry checks, not continuous error bounds',
    },
    validity=(
      'Every solver station, ring vertex, and face index is retained in CSV tables. '
      'The direct radius/tangency/frame checks are sampled algebraic checks only; '
      'they do not test intersections between nonadjacent triangles or continuous surface behavior.'
    ),
    evidence_class=str(config['evidence_class']),
    claim_ceiling=str(config['claim_ceiling']),
    model_status=f'{result.termination.name}; synthetic constant-density/constant-entrainment test input',
    details=details,
  )
####


def _build_ray_support_geometry(output: Path, config: Mapping[str, Any]) -> dict[str, Any]:
  from exhaust_plume.geometry import SectionedTubeSupport, intersect_sectioned_tube

  plt, Polygon = _matplotlib()
  from matplotlib.patches import Circle

  tolerance = float(config['intersection_tolerance_m'])
  supports = (
    (
      'straight_cylinder',
      'Exact finite cylinder',
      'exact finite cylinder; constant radius',
      '#4c78a8',
    ),
    (
      'curved_capsule_union',
      'Varying-radius sectioned support',
      'conservative union of segment-maximum capsules',
      '#f28e2b',
    ),
  )
  figure, axes = plt.subplots(1, 2, figsize=(11.2, 4.4))
  colors = ('#e45756', '#59a14f', '#8064a2')
  rows: list[dict[str, Any]] = []
  support_records: dict[str, Any] = {}

  for axis, (key, title, policy, support_color) in zip(axes, supports):
    support_config = config[key]
    support = SectionedTubeSupport(
      frame_id=str(support_config['frame_id']),
      centers_m=tuple(tuple(float(value) for value in point) for point in support_config['centers_m']),
      radii_m=tuple(float(value) for value in support_config['radii_m']),
    )
    centers = np.asarray(support.centers_m, dtype=float)
    planar_centers = centers[:, :2]
    segment_radii: list[float] = []
    if key == 'straight_cylinder':
      axis_vector = planar_centers[-1] - planar_centers[0]
      axis_unit = axis_vector / np.linalg.norm(axis_vector)
      normal = np.array((-axis_unit[1], axis_unit[0]))
      radius = support.radii_m[0]
      vertices = np.asarray((
        planar_centers[0] + radius * normal,
        planar_centers[-1] + radius * normal,
        planar_centers[-1] - radius * normal,
        planar_centers[0] - radius * normal,
      ))
      axis.add_patch(Polygon(vertices, closed=True, facecolor=support_color, edgecolor='#315b7d', alpha=0.24, linewidth=1.4, label='finite-cylinder support'))
      segment_radii.append(radius)
    else:
      for segment_index, (start, end, first_radius, second_radius) in enumerate(
          zip(planar_centers, planar_centers[1:], support.radii_m, support.radii_m[1:]),
      ):
        segment_axis = end - start
        segment_axis /= np.linalg.norm(segment_axis)
        normal = np.array((-segment_axis[1], segment_axis[0]))
        radius = max(first_radius, second_radius)
        segment_radii.append(radius)
        body = np.asarray((
          start + radius * normal,
          end + radius * normal,
          end - radius * normal,
          start - radius * normal,
        ))
        segment_label = 'segment-maximum capsule union' if segment_index == 0 else None
        axis.add_patch(Polygon(body, closed=True, facecolor=support_color, edgecolor=support_color, alpha=0.16, linewidth=1.1, label=segment_label))
        axis.add_patch(Circle(start, radius, facecolor=support_color, edgecolor=support_color, alpha=0.16, linewidth=0.8))
        axis.add_patch(Circle(end, radius, facecolor=support_color, edgecolor=support_color, alpha=0.16, linewidth=0.8))
      ####
      for center_index, (center, radius) in enumerate(zip(planar_centers, support.radii_m), start=1):
        axis.scatter(center[0], center[1], s=11, color='#333333', zorder=5)
        axis.annotate(f'r{center_index}={radius:g}', center, xytext=(3, 4), textcoords='offset points', fontsize=6.5)
      ####
    ####
    axis.plot(planar_centers[:, 0], planar_centers[:, 1], color='#333333', linestyle=':', linewidth=0.9, label='declared centerline')
    axis.set_title(title)
    axis.set_xlabel('x [m]')
    axis.set_ylabel('y [m]')
    axis.set_aspect('equal', adjustable='box')
    axis.grid(True, alpha=0.2)
    ray_records: list[dict[str, Any]] = []
    for ray_index, ray in enumerate(support_config['rays']):
      origin = np.asarray(ray['origin_m'], dtype=float)
      direction = np.asarray(ray['direction'], dtype=float)
      t_min = float(ray['t_min_m'])
      t_max = float(ray['t_max_m'])
      intervals = intersect_sectioned_tube(
        ray['origin_m'],
        ray['direction'],
        support,
        t_min_m=t_min,
        t_max_m=t_max,
        tolerance=tolerance,
      )
      unwindowed = intersect_sectioned_tube(
        ray['origin_m'],
        ray['direction'],
        support,
        tolerance=tolerance,
      )
      window_truncated = bool(
        len(intervals) != len(unwindowed)
        or any(
          not (
            np.isclose(clipped.t_enter_m, raw.t_enter_m, rtol=0.0, atol=tolerance)
            and np.isclose(clipped.t_exit_m, raw.t_exit_m, rtol=0.0, atol=tolerance)
          )
          for clipped, raw in zip(intervals, unwindowed)
        )
      )
      hit = bool(intervals)
      color = colors[ray_index % len(colors)]
      window_start = origin + direction * t_min
      window_end = origin + direction * t_max
      axis.plot(
        (window_start[0], window_end[0]),
        (window_start[1], window_end[1]),
        color=color,
        linestyle='--',
        linewidth=1.25,
        alpha=0.78,
        label=f"{ray['ray_id']}: {'hit' if hit else 'miss'}",
      )
      axis.scatter(window_start[0], window_start[1], marker='>', s=18, color=color, zorder=6)
      interval_records: list[dict[str, Any]] = []
      for interval_index, interval in enumerate(intervals, start=1):
        entry = origin + direction * interval.t_enter_m
        exit_point = origin + direction * interval.t_exit_m
        axis.plot(
          (entry[0], exit_point[0]),
          (entry[1], exit_point[1]),
          color=color,
          linewidth=4.0,
          solid_capstyle='round',
          zorder=4,
        )
        axis.scatter((entry[0], exit_point[0]), (entry[1], exit_point[1]), s=16, color=color, edgecolor='white', linewidth=0.45, zorder=7)
        record = {
          'interval_index_1': interval_index,
          't_enter_m': interval.t_enter_m,
          't_exit_m': interval.t_exit_m,
          'path_length_m': interval.t_exit_m - interval.t_enter_m,
          'entry_x_m': float(entry[0]),
          'entry_y_m': float(entry[1]),
          'exit_x_m': float(exit_point[0]),
          'exit_y_m': float(exit_point[1]),
          'support_segment_index_1': None if interval.support_segment_index is None else interval.support_segment_index + 1,
        }
        interval_records.append(record)
        rows.append({
          'geometry_case_id': config['case_id'],
          'support_id': key,
          'support_policy': policy,
          'ray_id': ray['ray_id'],
          'window_t_min_m': t_min,
          'window_t_max_m': t_max,
          'intersection_tolerance_m': tolerance,
          'hit': hit,
          'window_truncated': window_truncated,
          **record,
        })
      ####
      if not intervals:
        rows.append({
          'geometry_case_id': config['case_id'],
          'support_id': key,
          'support_policy': policy,
          'ray_id': ray['ray_id'],
          'window_t_min_m': t_min,
          'window_t_max_m': t_max,
          'intersection_tolerance_m': tolerance,
          'hit': False,
          'window_truncated': False,
          'interval_index_1': None,
          't_enter_m': None,
          't_exit_m': None,
          'path_length_m': None,
          'entry_x_m': None,
          'entry_y_m': None,
          'exit_x_m': None,
          'exit_y_m': None,
          'support_segment_index_1': None,
        })
      ####
      ray_records.append({
        'ray_id': ray['ray_id'],
        'origin_m': ray['origin_m'],
        'direction': ray['direction'],
        't_min_m': t_min,
        't_max_m': t_max,
        'hit': hit,
        'window_truncated': window_truncated,
        'intervals': interval_records,
      })
    ####
    axis.legend(loc='best', fontsize=7)
    maximum_radius = max(support.radii_m)
    margin = maximum_radius + 0.5
    ray_points = [
      np.asarray(ray['origin_m'], dtype=float)[:2] + np.asarray(ray['direction'], dtype=float)[:2] * t
      for ray in support_config['rays']
      for t in (float(ray['t_min_m']), float(ray['t_max_m']))
    ]
    bounds = np.asarray((*planar_centers, *ray_points))
    axis.set_xlim(float(np.min(bounds[:, 0]) - margin), float(np.max(bounds[:, 0]) + margin))
    axis.set_ylim(float(np.min(bounds[:, 1]) - margin), float(np.max(bounds[:, 1]) + margin))
    support_records[key] = {
      'frame_id': support.frame_id,
      'centers_m': [list(center) for center in support.centers_m],
      'radii_m': list(support.radii_m),
      'segment_max_radii_m': segment_radii,
      'policy': policy,
      'straight': support.is_straight,
      'constant_radius': support.is_constant_radius,
      'rays': ray_records,
    }
  ####

  figure.suptitle('Ray windows and support intersections — geometry only', y=0.99)
  figure.text(
    0.5,
    0.015,
    f'Dashed = declared finite ray window; thick = returned in-window interval; markers = interval endpoints.  tolerance = {tolerance:g} m (implementation policy, not a unit-coherent error bound).',
    ha='center',
    fontsize=7.5,
  )
  figure.tight_layout(rect=(0.0, 0.075, 1.0, 0.92))
  png = _save_figure(figure, output / 'ray_support_geometry.png')
  csv_path = _write_csv(
    output / 'ray_support_geometry.csv',
    (
      'geometry_case_id',
      'support_id',
      'support_policy',
      'ray_id',
      'window_t_min_m',
      'window_t_max_m',
      'intersection_tolerance_m',
      'hit',
      'window_truncated',
      'interval_index_1',
      't_enter_m',
      't_exit_m',
      'path_length_m',
      'entry_x_m',
      'entry_y_m',
      'exit_x_m',
      'exit_y_m',
      'support_segment_index_1',
    ),
    rows,
  )
  json_path = _write_json(
    output / 'ray_support_geometry.json',
    {
      'schema': 'exhaust-plume.whitepaper.ray-support-geometry@1',
      'case_id': config['case_id'],
      'frame_plane': 'x-y at z=0',
      'intersection_tolerance_m': tolerance,
      'tolerance_is_unit_coherent_error_bound': False,
      'supports': support_records,
    },
  )
  hit_count = sum(int(ray['hit']) for support in support_records.values() for ray in support['rays'])
  window_truncation_count = sum(int(ray['window_truncated']) for support in support_records.values() for ray in support['rays'])
  return _record(
    'ray-support-geometry',
    'Exact-cylinder and conservative-capsule ray-window geometry',
    outputs=(png, csv_path, json_path),
    inputs=(CASE_PATH,),
    source_files=(REPO_ROOT / 'src/exhaust_plume/geometry/ray_intervals.py',),
    units={
      'ray_parameter_m': 'm because directions are unit length',
      'path_length_m': 'm',
      'intersection_tolerance_m': 'm-named implementation input; reused across dimensionless and mixed-dimension guards, not a coherent error bound',
      'coordinates': 'm in the declared x-y slice at z=0',
    },
    validity='Hit is true only when at least one positive-length interval remains after clipping to the declared ray window and the implementation tolerance. A miss is explicitly retained in the CSV and JSON.',
    evidence_class=str(config['evidence_class']),
    claim_ceiling=str(config['claim_ceiling']),
    model_status='geometry-kernel-only',
    details={
      'case_id': config['case_id'],
      'intersection_tolerance_m': tolerance,
      'tolerance_is_unit_coherent_error_bound': False,
      'ray_count': sum(len(support['rays']) for support in support_records.values()),
      'hit_count': hit_count,
      'window_truncation_count': window_truncation_count,
      'exact_cylinder_policy': 'straight constant-radius finite cylinder',
      'curved_support_policy': 'union of segment-maximum capsules',
    },
  )
####


def _build_planar_geometry_diagnostics(
  output: Path,
  config: Mapping[str, Any],
) -> dict[str, Any]:
  from exhaust_plume.geometry import (
    Ray2D,
    intersect_ray_with_parabola,
    intersect_rays,
    validate_polygon,
  )

  intersection_tests = REPO_ROOT / 'tests/src/geometry/test_intersections.py'
  polygon_tests = REPO_ROOT / 'tests/src/geometry/test_polygons.py'
  parameter_tolerance = float(config['intersection_parameter_tolerance'])
  condition_limit = float(config['intersection_condition_limit'])
  polygon_tolerance = float(config['polygon_tolerance_numeric'])

  def json_float(value: Any) -> float | None:
    numeric = float(value)
    return numeric if np.isfinite(numeric) else None
  ####

  def point_record(point: Any) -> list[float] | None:
    if point is None:
      return None
    ####
    return [float(value) for value in point]
  ####

  ray_records: list[dict[str, Any]] = []
  ray_results: dict[str, Any] = {}
  for case in config['ray_intersections']:
    ray_a = Ray2D(case['ray_a']['origin'], case['ray_a']['direction'])
    ray_b = Ray2D(case['ray_b']['origin'], case['ray_b']['direction'])
    result = intersect_rays(
      ray_a,
      ray_b,
      condition_limit=condition_limit,
      parameter_tolerance=parameter_tolerance,
    )
    line_crossing = None
    if result.parameter_a is not None and result.parameter_b is not None:
      point_a = ray_a.origin + result.parameter_a * ray_a.direction
      point_b = ray_b.origin + result.parameter_b * ray_b.direction
      line_crossing = [
        float(value) for value in (point_a + point_b) / 2.0
      ]
    ####
    record = {
      'case_id': str(case['case_id']),
      'status': result.status.value,
      'ray_a_origin_input': [float(value) for value in case['ray_a']['origin']],
      'ray_a_direction_input': [float(value) for value in case['ray_a']['direction']],
      'ray_a_direction_unit': [float(value) for value in ray_a.direction],
      'ray_b_origin_input': [float(value) for value in case['ray_b']['origin']],
      'ray_b_direction_input': [float(value) for value in case['ray_b']['direction']],
      'ray_b_direction_unit': [float(value) for value in ray_b.direction],
      'parameter_a_m': json_float(result.parameter_a) if result.parameter_a is not None else None,
      'parameter_b_m': json_float(result.parameter_b) if result.parameter_b is not None else None,
      'returned_point_m': point_record(result.point),
      'supporting_line_crossing_for_display_only_m': line_crossing,
      'determinant_1': json_float(result.determinant),
      'condition_number_1': json_float(result.condition_number),
      'normalized_residual_1': json_float(result.residual),
      'message': result.message,
    }
    ray_records.append(record)
    ray_results[str(case['case_id'])] = (ray_a, ray_b, result, record)
  ####

  coefficients = tuple(float(value) for value in config['parabola_coefficients'])
  parabola_records: list[dict[str, Any]] = []
  parabola_results: dict[str, Any] = {}
  for case in config['parabola_rays']:
    ray = Ray2D(case['origin'], case['direction'])
    result = intersect_ray_with_parabola(
      ray,
      coefficients,
      parameter_tolerance=parameter_tolerance,
    )
    record = {
      'case_id': str(case['case_id']),
      'status': result.status.value,
      'origin_input_m': [float(value) for value in case['origin']],
      'direction_input': [float(value) for value in case['direction']],
      'direction_unit': [float(value) for value in ray.direction],
      'roots_m': [float(value) for value in result.roots],
      'root_points_m': [
        [float(value) for value in ray.origin + root * ray.direction]
        for root in result.roots
      ],
      'selected_parameter_m': (
        json_float(result.parameter) if result.parameter is not None else None
      ),
      'returned_point_m': point_record(result.point),
      'normalized_residual_1': json_float(result.residual),
      'message': result.message,
    }
    parabola_records.append(record)
    parabola_results[str(case['case_id'])] = (ray, result, record)
  ####

  polygon_records: list[dict[str, Any]] = []
  polygon_results: list[tuple[dict[str, Any], np.ndarray, Any, float]] = []
  for case in config['polygons']:
    vertices = np.asarray(case['vertices'], dtype=float)
    result = validate_polygon(vertices, tolerance=polygon_tolerance)
    winding = (
      'counterclockwise'
      if result.signed_area > 0.0
      else 'clockwise'
      if result.signed_area < 0.0
      else 'zero'
    )
    record = {
      'case_id': str(case['case_id']),
      'vertices_m': vertices.tolist(),
      'status': result.status.value,
      'signed_area_m2': float(result.signed_area),
      'winding': winding,
      'tolerance_numeric': polygon_tolerance,
      'message': result.message,
    }
    polygon_records.append(record)
    polygon_results.append((record, vertices, result, float(result.signed_area)))
  ####

  expected_ray_statuses = {
    'orthogonal-forward-crossing': 'success',
    'intersection-behind-first-ray': 'behind_first_ray',
    'near-parallel-condition-rejection': 'ill_conditioned',
  }
  if {record['case_id']: record['status'] for record in ray_records} != expected_ray_statuses:
    raise RuntimeError('planar ray-intersection statuses changed; review the fixture')
  ####
  expected_parabola_statuses = {
    'two-forward-roots-smallest-selected': 'success',
    'all-parabola-roots-behind-ray': 'no_forward_root',
  }
  if {record['case_id']: record['status'] for record in parabola_records} != expected_parabola_statuses:
    raise RuntimeError('ray/parabola statuses changed; review the fixture')
  ####
  expected_polygon_statuses = {
    'valid-counterclockwise-square': 'valid',
    'valid-clockwise-square': 'valid',
    'self-intersecting-bowtie': 'self_intersection',
    'duplicate-adjacent-vertex': 'duplicate_vertex',
    'zero-area-collinear': 'zero_area',
  }
  if {record['case_id']: record['status'] for record in polygon_records} != expected_polygon_statuses:
    raise RuntimeError('polygon validity statuses changed; review the fixture')
  ####
  if not (
    parabola_records[0]['roots_m'] == [1.0, 5.0]
    and parabola_records[0]['selected_parameter_m'] == 1.0
    and parabola_records[1]['roots_m'] == [-5.0, -1.0]
    and polygon_records[0]['signed_area_m2'] == 1.0
    and polygon_records[1]['signed_area_m2'] == -1.0
  ):
    raise RuntimeError('planar geometry numeric outputs changed; review the case')
  ####

  plt, _ = _matplotlib()
  figure = plt.figure(figsize=(10.2, 7.2))
  grid = figure.add_gridspec(2, 3, height_ratios=(1.0, 1.25))
  ray_axes = [figure.add_subplot(grid[0, index]) for index in range(3)]
  ray_colors = ('#4c78a8', '#f28e2b')
  for axis, case in zip(ray_axes, config['ray_intersections'], strict=True):
    ray_a, ray_b, result, record = ray_results[str(case['case_id'])]
    for ray_index, (ray, color) in enumerate(((ray_a, ray_colors[0]), (ray_b, ray_colors[1]))):
      if record['case_id'] == 'intersection-behind-first-ray' and ray_index == 0:
        parameters = np.linspace(-1.6, 0.0, 20)
        points = ray.origin[:, None] + ray.direction[:, None] * parameters
        axis.plot(points[0], points[1], color=color, linestyle='--', linewidth=1.3, label='first ray: backward extension')
        parameters = np.linspace(0.0, 2.4, 25)
      else:
        parameters = np.linspace(0.0, 3.0, 30)
      ####
      points = ray.origin[:, None] + ray.direction[:, None] * parameters
      axis.plot(points[0], points[1], color=color, linewidth=1.6, label=f'ray {"a" if ray_index == 0 else "b"}')
      axis.scatter(*ray.origin, color=color, s=20, marker='o', zorder=4)
      axis.annotate('o', ray.origin, xytext=(3, 3), textcoords='offset points', color=color, fontsize=7)
      arrow_start = ray.origin + 0.7 * ray.direction
      axis.annotate('', xy=arrow_start + 0.45 * ray.direction, xytext=arrow_start, arrowprops={'arrowstyle': '->', 'color': color, 'lw': 1.1})
    ####
    if result.is_success and result.point is not None:
      axis.scatter(*result.point, color='#2ca02c', edgecolor='white', linewidth=0.6, marker='*', s=90, zorder=6, label='returned intersection')
    elif record['supporting_line_crossing_for_display_only_m'] is not None:
      crossing = record['supporting_line_crossing_for_display_only_m']
      axis.scatter(*crossing, color='#d62728', marker='x', s=42, linewidth=1.5, zorder=6, label='line crossing rejected')
    ####
    axis.set_title(f"{record['case_id'].replace('-', ' ')}\n{record['status']}", fontsize=8)
    axis.set_xlabel('x [m]')
    axis.set_ylabel('y [m]')
    axis.set_aspect('equal', adjustable='datalim')
    axis.grid(alpha=0.2)
    axis.legend(frameon=False, fontsize=6.4, loc='best')
    if record['case_id'] == 'near-parallel-condition-rejection':
      axis.text(0.03, 0.03, f"condition={record['condition_number_1']:.2g} > {condition_limit:.0e}", transform=axis.transAxes, fontsize=6.4, va='bottom')
    elif record['case_id'] == 'intersection-behind-first-ray':
      axis.text(0.03, 0.03, f"$t_a$={result.parameter_a:g} m; $t_b$={result.parameter_b:g} m", transform=axis.transAxes, fontsize=6.4, va='bottom')
    else:
      axis.text(0.03, 0.03, f"$t_a$={result.parameter_a:g} m; $t_b$={result.parameter_b:g} m", transform=axis.transAxes, fontsize=6.4, va='bottom')
    ####
  ####

  parabola_axis = figure.add_subplot(grid[1, 0])
  parabola_x = np.linspace(-3.3, 4.0, 300)
  parabola_a, parabola_b, parabola_c = coefficients
  parabola_y = parabola_a * parabola_x**2 + parabola_b * parabola_x + parabola_c
  parabola_axis.plot(parabola_x, parabola_y, color='#333333', linewidth=1.5, label='$y=ax^2+bx+c$')
  parabola_axis.plot([-3.0, 3.9], [4.0, 4.0], color='#888888', linestyle=':', linewidth=0.8)
  for case in config['parabola_rays']:
    ray, result, record = parabola_results[str(case['case_id'])]
    origin = ray.origin
    color = '#4c78a8' if record['status'] == 'success' else '#f28e2b'
    axis_end = origin + 0.85 * ray.direction
    parabola_axis.annotate('', xy=axis_end + 0.7 * ray.direction, xytext=axis_end, arrowprops={'arrowstyle': '->', 'color': color, 'lw': 1.4})
    parabola_axis.scatter(
      *origin,
      s=28,
      color=color,
      zorder=5,
      label=(
        'Ray A origin, $x_0=-3$ m'
        if record['status'] == 'success'
        else 'Ray B origin, $x_0=3$ m'
      ),
    )
  ####
  parabola_roots = parabola_records[0]['roots_m']
  parabola_root_points = parabola_records[0]['root_points_m']
  for root_index, (root, root_point) in enumerate(zip(parabola_roots, parabola_root_points, strict=True)):
    parabola_axis.scatter(
      root_point[0],
      root_point[1],
      marker='*' if root_index == 0 else 'o',
      s=75 if root_index == 0 else 35,
      color='#2ca02c' if root_index == 0 else '#4c78a8',
      facecolors=None if root_index == 0 else 'none',
      zorder=6,
      label=(
        'selected root $t=1$ m'
        if root_index == 0
        else 'second forward root $t=5$ m'
      ),
    )
  ####
  parabola_axis.text(
    0.02,
    0.025,
    'Ray A: $t=1,5$ m; selects $t=1$.\nRay B: $t=-5,-1$ m; no forward root.',
    transform=parabola_axis.transAxes,
    fontsize=6.8,
    va='bottom',
    bbox={'facecolor': 'white', 'edgecolor': '#bbbbbb', 'alpha': 0.92},
  )
  parabola_axis.set_xlim(-3.5, 4.0)
  parabola_axis.set_ylim(-0.8, 10.0)
  parabola_axis.set_xlabel('x [m]')
  parabola_axis.set_ylabel('y [m]')
  parabola_axis.set_title('Ray/parabola: smallest forward root', fontsize=8)
  parabola_axis.set_aspect('equal', adjustable='box')
  parabola_axis.grid(alpha=0.2)
  parabola_axis.legend(frameon=False, fontsize=6.2, loc='upper left')

  polygon_grid = grid[1, 1:3].subgridspec(2, 3, hspace=0.55, wspace=0.25)
  polygon_positions = ((0, 0), (0, 1), (0, 2), (1, 0), (1, 1))
  polygon_colors = {
    'valid': '#2ca02c',
    'self_intersection': '#d62728',
    'duplicate_vertex': '#f28e2b',
    'zero_area': '#9467bd',
  }
  polygon_axes = []
  for case_index, ((record, vertices, result, area), (row_index, column_index)) in enumerate(zip(polygon_results, polygon_positions, strict=True)):
    axis = figure.add_subplot(polygon_grid[row_index, column_index])
    polygon_axes.append(axis)
    closed = np.vstack((vertices, vertices[0]))
    color = polygon_colors.get(record['status'], '#666666')
    axis.plot(closed[:, 0], closed[:, 1], color=color, linewidth=1.3, marker='o', markersize=2.7)
    display_names = {
      'valid-counterclockwise-square': 'CCW square',
      'valid-clockwise-square': 'CW square',
      'self-intersecting-bowtie': 'Bow-tie',
      'duplicate-adjacent-vertex': 'Duplicate vertex',
      'zero-area-collinear': 'Collinear points',
    }
    axis.set_title(
      f"{display_names[record['case_id']]}: {record['status'].replace('_', ' ')}\n"
      f"$A_s$={area:g} m$^2$",
      fontsize=7.0,
    )
    axis.set_aspect('equal', adjustable='datalim')
    axis.grid(alpha=0.16)
    axis.tick_params(labelsize=6.2)
  ####
  polygon_note_axis = figure.add_subplot(polygon_grid[1, 2])
  polygon_note_axis.axis('off')
  polygon_note_axis.text(0.02, 0.9, 'Either winding is accepted.\nThe tolerance is reused across\ncoordinate, orientation, and\narea tests; it has no single\nunit-coherent interpretation.', transform=polygon_note_axis.transAxes, fontsize=7, va='top', bbox={'facecolor': '#fff5e6', 'edgecolor': '#d98c2b', 'alpha': 0.95})

  figure.suptitle('Planar geometry kernels — status and validity diagnostics', y=0.975)
  figure.text(0.5, 0.025, 'Geometry-kernel diagnostic only; tolerances are implementation thresholds, not physical error bounds.', ha='center', fontsize=7.1)
  figure.subplots_adjust(
    left=0.065,
    right=0.99,
    bottom=0.11,
    top=0.91,
    wspace=0.38,
    hspace=0.55,
  )
  png = _save_figure(figure, output / 'planar_geometry_diagnostics.png')

  csv_rows: list[dict[str, Any]] = []
  for record in ray_records:
    csv_rows.append({
      'geometry_family': 'ray-ray',
      'case_id': record['case_id'],
      'status': record['status'],
      'input_geometry_json': json.dumps({
        'ray_a_origin_m': record['ray_a_origin_input'],
        'ray_a_direction': record['ray_a_direction_input'],
        'ray_b_origin_m': record['ray_b_origin_input'],
        'ray_b_direction': record['ray_b_direction_input'],
      }, sort_keys=True, separators=(',', ':')),
      'parameter_a_m': record['parameter_a_m'],
      'parameter_b_m': record['parameter_b_m'],
      'selected_parameter_m': None,
      'roots_m_json': '',
      'x_m': None if record['returned_point_m'] is None else record['returned_point_m'][0],
      'y_m': None if record['returned_point_m'] is None else record['returned_point_m'][1],
      'determinant_1': record['determinant_1'],
      'condition_number_1': record['condition_number_1'],
      'normalized_residual_1': record['normalized_residual_1'],
      'signed_area_m2': None,
      'winding': '',
      'polygon_tolerance_numeric': None,
    })
  ####
  for record in parabola_records:
    csv_rows.append({
      'geometry_family': 'ray-parabola',
      'case_id': record['case_id'],
      'status': record['status'],
      'input_geometry_json': json.dumps({
        'parabola_coefficients_for_ax2_bx_c': coefficients,
        'origin_m': record['origin_input_m'],
        'direction': record['direction_input'],
      }, sort_keys=True, separators=(',', ':')),
      'parameter_a_m': None,
      'parameter_b_m': None,
      'selected_parameter_m': record['selected_parameter_m'],
      'roots_m_json': json.dumps(record['roots_m'], separators=(',', ':')),
      'x_m': None if record['returned_point_m'] is None else record['returned_point_m'][0],
      'y_m': None if record['returned_point_m'] is None else record['returned_point_m'][1],
      'determinant_1': None,
      'condition_number_1': None,
      'normalized_residual_1': record['normalized_residual_1'],
      'signed_area_m2': None,
      'winding': '',
      'polygon_tolerance_numeric': None,
    })
  ####
  for record in polygon_records:
    csv_rows.append({
      'geometry_family': 'polygon',
      'case_id': record['case_id'],
      'status': record['status'],
      'input_geometry_json': json.dumps(record['vertices_m'], separators=(',', ':')),
      'parameter_a_m': None,
      'parameter_b_m': None,
      'selected_parameter_m': None,
      'roots_m_json': '',
      'x_m': None,
      'y_m': None,
      'determinant_1': None,
      'condition_number_1': None,
      'normalized_residual_1': None,
      'signed_area_m2': record['signed_area_m2'],
      'winding': record['winding'],
      'polygon_tolerance_numeric': polygon_tolerance,
    })
  ####
  csv_path = _write_csv(
    output / 'planar_geometry_diagnostics.csv',
    (
      'geometry_family',
      'case_id',
      'status',
      'input_geometry_json',
      'parameter_a_m',
      'parameter_b_m',
      'selected_parameter_m',
      'roots_m_json',
      'x_m',
      'y_m',
      'determinant_1',
      'condition_number_1',
      'normalized_residual_1',
      'signed_area_m2',
      'winding',
      'polygon_tolerance_numeric',
    ),
    csv_rows,
  )
  json_path = _write_json(
    output / 'planar_geometry_diagnostics.json',
    {
      'schema': 'exhaust-plume.whitepaper.planar-geometry-diagnostics@1',
      'case_id': str(config['case_id']),
      'ray_intersections': {
        'condition_limit_1': condition_limit,
        'parameter_tolerance_m': parameter_tolerance,
        'parameter_tolerance_note': 'Distance units follow normalized ray directions.',
        'results': ray_records,
      },
      'parabola': {
        'equation': 'y=a*x^2+b*x+c',
        'coefficients': list(coefficients),
        'parameter_tolerance_m': parameter_tolerance,
        'smallest_forward_root_selected': True,
        'results': parabola_records,
      },
      'polygons': {
        'tolerance_numeric': polygon_tolerance,
        'tolerance_note': 'The same numeric threshold is reused for distances, orientation cross-products, and signed area; it is not a dimensionally coherent error bound.',
        'results': polygon_records,
      },
      'claim_ceiling': str(config['claim_ceiling']),
    },
  )
  return _record(
    'planar-geometry-diagnostics',
    'Forward-ray, ray/parabola, and polygon validity diagnostics',
    outputs=(png, csv_path, json_path),
    inputs=(CASE_PATH, intersection_tests, polygon_tests),
    source_files=(
      REPO_ROOT / 'src/exhaust_plume/geometry/contracts.py',
      REPO_ROOT / 'src/exhaust_plume/geometry/intersections.py',
      REPO_ROOT / 'src/exhaust_plume/geometry/polygons.py',
    ),
    units={
      'coordinates': 'm in the declared planar fixture',
      'normalized_ray_parameters': 'm because Ray2D normalizes direction vectors',
      'determinant': '1 for the 2x2 unit-direction solve',
      'condition_number': '1',
      'ray_residual': '1; normalized separation diagnostic, not an acceptance gate',
      'parabola_residual': '1; normalized curve residual, not an acceptance gate',
      'polygon_signed_area': 'm^2 for the declared fixture coordinates',
      'polygon_tolerance': 'numeric implementation threshold reused across quantities with different dimensions',
    },
    validity='Results are the direct typed outputs of the repository geometry kernels. Nonfinite diagnostics and absent points are serialized as null/blank rather than valid intersections. Supporting-line crossings shown for rejected ray pairs are explicitly marked display-only; polygon tiles preserve each validator status and signed area.',
    evidence_class=str(config['evidence_class']),
    claim_ceiling=str(config['claim_ceiling']),
    model_status='geometry-kernel-only; no flow/physical closure',
    details={
      'case_id': str(config['case_id']),
      'ray_case_count': len(ray_records),
      'ray_statuses': {record['case_id']: record['status'] for record in ray_records},
      'parabola_case_count': len(parabola_records),
      'parabola_statuses': {record['case_id']: record['status'] for record in parabola_records},
      'polygon_case_count': len(polygon_records),
      'polygon_statuses': {record['case_id']: record['status'] for record in polygon_records},
      'forward_parabola_roots_m': parabola_records[0]['roots_m'],
      'selected_forward_root_m': parabola_records[0]['selected_parameter_m'],
      'polygon_tolerance_is_unit_coherent_error_bound': False,
      'intersection_residual_is_acceptance_gate': False,
    },
  )
####


def _gray_ray_result(
  gray_config: Mapping[str, Any],
) -> tuple[Any, Any, tuple[float, ...], Any]:
  from exhaust_plume.api.v1 import Pose, SPECTRAL_RAY_TRANSFER_V1, SpectralRayTransferRequest
  from exhaust_plume.geometry import SectionedTubeSupport
  from exhaust_plume.products.model_signature import GrayRadiationProfile
  from exhaust_plume.providers import GrayRayTransferDefinition, GrayRayTransferProvider
  from exhaust_plume.radiation import planck_spectral_radiance_W_m2_sr_m

  support_config = gray_config['support']
  wavelengths = tuple(float(value) for value in gray_config['wavelengths_m'])
  support = SectionedTubeSupport(
    frame_id=support_config['frame_id'],
    centers_m=tuple(tuple(float(value) for value in point) for point in support_config['centers_m']),
    radii_m=tuple(float(value) for value in support_config['radii_m']),
  )
  source = planck_spectral_radiance_W_m2_sr_m(
    wavelengths,
    float(gray_config['source_temperature_K']),
    emissivity=float(gray_config['emissivity']),
  )
  profile = GrayRadiationProfile(
    wavelengths_m=wavelengths,
    source_function_w_sr_m=source,
    absorption_coefficient_per_m=tuple(float(value) for value in gray_config['absorption_coefficient_per_m']),
    profile_id=str(gray_config['profile_id']),
  )
  definition = GrayRayTransferDefinition(
    frame_id=support.frame_id,
    support=support,
    wavelengths_m=wavelengths,
    source_function_w_sr_m=profile.source_function_w_sr_m,
    absorption_coefficient_per_m=profile.absorption_coefficient_per_m,
    asset_id=str(gray_config['case_id']),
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
  provider = GrayRayTransferProvider()
  session = provider.create_session(definition=definition)
  try:
    snapshot = session.create_snapshot(
      time_s=0.0,
      source_pose=Pose(frame_id=support.frame_id, translation_m=(0.0, 0.0, 0.0), rotation_xyzw=(0.0, 0.0, 0.0, 1.0)),
      dynamic_state={'whitepaper_case_id': gray_config['case_id']},
      ambient_state={},
    )
    result = snapshot.evaluate(SPECTRAL_RAY_TRANSFER_V1, request)
  finally:
    session.close()
  ####
  return request, result, wavelengths, profile
####


def _build_gray_ray(
  output: Path,
  config: Mapping[str, Any],
) -> tuple[dict[str, Any], Any, Any, tuple[float, ...], Any]:
  request, result, wavelengths, profile = _gray_ray_result(config)
  plt, _ = _matplotlib()
  figure = plt.figure(figsize=(10.4, 4.8))
  geometry_axis = figure.add_subplot(1, 2, 1, projection='3d')
  spectrum_axis = figure.add_subplot(1, 2, 2)
  support = config['support']
  centers = np.asarray(support['centers_m'], dtype=float)
  radii = np.asarray(support['radii_m'], dtype=float)
  theta = np.linspace(0.0, 2.0 * np.pi, 48)
  tube_x = centers[:, 0, None] + np.zeros((len(centers), len(theta)))
  tube_y = centers[:, 1, None] + radii[:, None] * np.cos(theta)[None, :]
  tube_z = centers[:, 2, None] + radii[:, None] * np.sin(theta)[None, :]
  geometry_axis.plot_surface(tube_x, tube_y, tube_z, color='#4c78a8', alpha=0.2, linewidth=0, shade=True)
  geometry_axis.plot(centers[:, 0], centers[:, 1], centers[:, 2], color='#315b7d', linewidth=1.0, label='support centerline')
  rows: list[dict[str, Any]] = []
  colors = ('#e45756', '#4c78a8', '#f28e2b', '#59a14f')
  for ray_index, ray in enumerate(config['rays']):
    origin = np.asarray(ray['origin_m'], dtype=float)
    direction = np.asarray(ray['direction'], dtype=float)
    ray_start = origin + direction * float(config['ray_t_min_m'])
    ray_end = origin + direction * min(float(config['ray_t_max_m']), 6.0)
    intervals = result.plume_intersection_t_m[ray_index]
    hit = bool(result.hit_mask[ray_index])
    color = colors[ray_index % len(colors)]
    geometry_axis.plot(
      (ray_start[0], ray_end[0]),
      (ray_start[1], ray_end[1]),
      (ray_start[2], ray_end[2]),
      color=color,
      linestyle='-' if hit else ':',
      linewidth=1.5,
      label=f"{ray['ray_id']} ({'hit' if hit else 'miss'})",
    )
    geometry_axis.scatter(*ray_start, color=color, s=14)
    chord = None
    if hit and len(intervals) >= 2 and intervals[0] is not None and intervals[1] is not None:
      chord = float(intervals[1] - intervals[0])
    ####
    for wavelength_index, wavelength in enumerate(wavelengths):
      rows.append({
        'ray_id': ray['ray_id'],
        'wavelength_m': wavelength,
        'wavelength_um': wavelength * 1.0e6,
        'hit': hit,
        'chord_length_m': chord,
        'optical_depth_1': result.optical_depth[ray_index][wavelength_index],
        'background_transmittance_1': result.background_transmittance[ray_index][wavelength_index],
        'source_radiance_W_m2_sr_m': result.source_spectral_radiance[ray_index][wavelength_index],
        'valid': result.validity_mask[ray_index][wavelength_index],
      })
    ####
  ####
  geometry_axis.set_xlabel('$x$ [m]', labelpad=2)
  geometry_axis.set_ylabel('$y$ [m]', labelpad=2)
  geometry_axis.set_zlabel('$z$ [m]', labelpad=-1)
  geometry_axis.set_title('3-D support and declared ray segments')
  geometry_axis.legend(loc='upper left', fontsize=7)
  geometry_axis.set_box_aspect((2.5, 1.4, 1.4))
  plot_ray = 0
  source_line = result.source_spectral_radiance[plot_ray]
  transmission_line = result.background_transmittance[plot_ray]
  wavelength_um = [value * 1.0e6 for value in wavelengths]
  source_axis = spectrum_axis
  transmission_axis = source_axis.twinx()
  source_axis.plot(wavelength_um, source_line, marker='o', color='#e45756', label='emergent source radiance')
  transmission_axis.plot(wavelength_um, transmission_line, marker='s', linestyle='--', color='#4c78a8', label='background transmission')
  source_axis.set_xlabel(r'Wavelength [$\mu$m]')
  source_axis.set_ylabel(r'$L_{\lambda}^{out}$ [W m$^{-2}$ sr$^{-1}$ m$^{-1}$]', color='#e45756')
  transmission_axis.set_ylabel('Background transmittance [1]', color='#4c78a8')
  source_axis.set_title(f"Transfer output: {config['rays'][plot_ray]['ray_id']}")
  source_axis.grid(True, alpha=0.22)
  figure.suptitle('Gray ray transfer — illustrative straight support, not gas spectroscopy', y=0.99)
  figure.text(0.74, 0.025, r'Planck source and $\alpha_\lambda$ are explicit synthetic inputs', ha='center', fontsize=7)
  figure.tight_layout(rect=(0.0, 0.08, 1.0, 0.92))
  png = _save_figure(figure, output / 'gray_ray_transfer.png')
  table = _write_csv(
    output / 'gray_ray_transfer.csv',
    ('ray_id', 'wavelength_m', 'wavelength_um', 'hit', 'chord_length_m', 'optical_depth_1', 'background_transmittance_1', 'source_radiance_W_m2_sr_m', 'valid'),
    rows,
  )
  record = _record(
    'gray-ray-transfer',
    'Gray source and attenuation along declared rays',
    outputs=(png, table),
    inputs=(CASE_PATH,),
    source_files=(REPO_ROOT / 'src/exhaust_plume/providers/gray_ray_transfer.py', REPO_ROOT / 'src/exhaust_plume/radiation/gray.py'),
    units={'wavelength_m': 'm', 'wavelength_um': 'µm', 'chord_length_m': 'm', 'optical_depth_1': '1', 'background_transmittance_1': '1', 'source_radiance_W_m2_sr_m': 'W m^-2 sr^-1 m^-1'},
    validity='The ray hit and wavelength validity mask are preserved row by row; a geometric miss remains a valid zero-source/unit-transmission transfer result.',
    evidence_class=str(config['evidence_class']),
    claim_ceiling=str(config['claim_ceiling']),
    model_status='explicit-gray-transfer-kernel',
    details={'case_id': config['case_id'], 'source_function_W_sr_m': list(profile.source_function_w_sr_m), 'absorption_coefficient_per_m': list(profile.absorption_coefficient_per_m)},
  )
  return record, request, result, wavelengths, profile
####


def _build_gray_signature(output: Path, config: Mapping[str, Any], curved_result: Any, profile: Any) -> dict[str, Any]:
  from exhaust_plume.products.model_signature import ModelSignatureSampling, evaluate_model_signature
  from exhaust_plume.products.model_visualization import standardize_model_visualization

  visualization = standardize_model_visualization(curved_result, section_count=33)
  sampling_config = config['sampling']
  sampling = ModelSignatureSampling(
    source_to_observer_directions=tuple(tuple(float(value) for value in row) for row in sampling_config['directions']),
    transverse_sample_count=int(sampling_config['transverse_sample_count']),
    plane_margin_fraction=float(sampling_config['plane_margin_fraction']),
  )
  signature = evaluate_model_signature(visualization, profile, sampling=sampling)
  payload = signature.model_dump(mode='json')
  json_path = _write_json(output / 'gray_model_signature.json', payload)
  wavelengths = tuple(float(value) for value in config['wavelengths_m'])
  values = signature.spectral_radiant_intensity
  masks = signature.validity_mask
  rows = []
  for direction_index, (direction, value_row, mask_row) in enumerate(zip(sampling.source_to_observer_directions, values, masks, strict=True)):
    for wavelength_index, (wavelength, value, valid) in enumerate(zip(wavelengths, value_row, mask_row, strict=True)):
      rows.append({
        'direction_index_0': direction_index,
        'direction_x_1': direction[0],
        'direction_y_1': direction[1],
        'direction_z_1': direction[2],
        'wavelength_m': wavelength,
        'wavelength_um': wavelength * 1.0e6,
        'radiant_intensity_W_sr_m': value,
        'valid': valid,
        'direction_status': signature.direction_status[direction_index].code.value,
      })
    ####
  ####
  table = _write_csv(
    output / 'gray_model_signature.csv',
    ('direction_index_0', 'direction_x_1', 'direction_y_1', 'direction_z_1', 'wavelength_m', 'wavelength_um', 'radiant_intensity_W_sr_m', 'valid', 'direction_status'),
    rows,
  )
  plt, _ = _matplotlib()
  figure, axes = plt.subplots(1, 2, figsize=(9.4, 4.4))
  for direction_index, (direction, value_row, mask_row) in enumerate(zip(sampling.source_to_observer_directions, values, masks, strict=True)):
    plotted = [value if valid else np.nan for value, valid in zip(value_row, mask_row, strict=True)]
    axes[0].plot([wavelength * 1.0e6 for wavelength in wavelengths], plotted, marker='o', label=f'd{direction_index}: {direction}')
  ####
  axes[0].set_xlabel(r'Wavelength [$\mu$m]')
  axes[0].set_ylabel(r'$J_\lambda$ [W sr$^{-1}$ m$^{-1}$]')
  axes[0].set_title('Directional radiant intensity')
  axes[0].legend(fontsize=7)
  matrix = np.ma.masked_where(np.logical_not(np.asarray(masks, dtype=bool)), np.asarray(values, dtype=float))
  image = axes[1].imshow(matrix, origin='lower', aspect='auto', interpolation='nearest', cmap='magma')
  axes[1].set_xlabel('Wavelength sample index [1]')
  axes[1].set_ylabel('Exact direction index [1]')
  axes[1].set_title('Validity-aware sampled signature')
  figure.colorbar(image, ax=axes[1], label=r'$J_\lambda$ [W sr$^{-1}$ m$^{-1}$]')
  figure.suptitle('Gray model-to-signature bridge — caller-bound Planck source and absorption', y=0.99)
  figure.text(0.5, 0.01, 'Curved-integral envelope; sparse wavelength grid; no chemistry or external spectral validation', ha='center', fontsize=8)
  figure.tight_layout(rect=(0.0, 0.04, 1.0, 0.93))
  png = _save_figure(figure, output / 'gray_model_signature.png')
  return _record(
    'gray-model-signature',
    'Curved-integral envelope through caller-bound gray transport to directional signature',
    outputs=(png, table, json_path),
    inputs=(CASE_PATH,),
    source_files=(REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_solver.py', REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_closures.py', REPO_ROOT / 'src/exhaust_plume/models/plume/curved_plume_state.py', REPO_ROOT / 'src/exhaust_plume/products/model_signature.py', REPO_ROOT / 'src/exhaust_plume/products/model_visualization.py', REPO_ROOT / 'src/exhaust_plume/providers/curved_gray_ray_transfer.py', REPO_ROOT / 'src/exhaust_plume/radiation/far_field.py'),
    units={'wavelength_m': 'm', 'wavelength_um': 'µm', 'radiant_intensity_W_sr_m': 'W sr^-1 m^-1', 'direction components': '1'},
    validity='Every direction/wavelength sample retains its provider validity flag and typed direction status.',
    evidence_class=str(config['evidence_class']),
    claim_ceiling=str(config['claim_ceiling']),
    model_status=str(signature.metadata.claims.radiation.value),
    details={'case_id': config['case_id'], 'flow_bundle_digest_sha256': visualization.digest_sha256(), 'optical_profile_id': profile.profile_id, 'sampling': sampling.__dict__ if hasattr(sampling, '__dict__') else {'transverse_sample_count': sampling.transverse_sample_count, 'plane_margin_fraction': sampling.plane_margin_fraction, 'directions': sampling.source_to_observer_directions}},
  )
####


def _build_table_signature(output: Path) -> dict[str, Any]:
  from exhaust_plume.products.workflow_signature import (
    evaluate_signature_table_asset,
    load_signature_table_asset,
    load_spectral_signature_request,
    render_signature_plots,
    write_signature_result_csv,
    write_signature_result_json,
  )

  definition = load_signature_table_asset(SIGNATURE_ASSET)
  request = load_spectral_signature_request(TABLE_SIGNATURE_REQUEST)
  result = evaluate_signature_table_asset(definition, request)
  json_path = write_signature_result_json(result, output / 'table_signature_result.json')
  csv_path = write_signature_result_csv(definition, request, result, output / 'table_signature_result.csv')
  plots = render_signature_plots(definition, request, result, output)
  return _record(
    'table-signature',
    'Table-backed spectral signature lookup and directional interpolation',
    outputs=(json_path, csv_path, *plots),
    inputs=(SIGNATURE_ASSET, TABLE_SIGNATURE_REQUEST),
    source_files=(REPO_ROOT / 'src/exhaust_plume/products/workflow_signature.py', REPO_ROOT / 'src/exhaust_plume/providers/signature_table.py'),
    units={'wavelength_m': 'm', 'spectral_radiant_intensity': 'W sr^-1 m^-1', 'direction cosine': '1'},
    validity='The table evaluator enforces its declared domain and no-extrapolation policy; the explicit partial request includes an out-of-domain row whose false validity mask is retained in JSON/CSV and omitted from plots.',
    evidence_class='checked-in table asset plus explicit request',
    claim_ceiling='Lookup/interpolation workflow only; not a physics-generated source, resolved-flow signature, sensor measurement, or external validation.',
    model_status=str(result.metadata.claims.radiation.value),
    details={
      'asset_id': definition.asset_id,
      'operating_point_id': definition.operating_point_id,
      'wavelength_interpolation': definition.wavelength_interpolation.value,
      'angular_interpolation': definition.angular_interpolation.value,
      'valid_sample_count': sum(sum(bool(value) for value in row) for row in result.validity_mask),
      'invalid_sample_count': sum(sum(not bool(value) for value in row) for row in result.validity_mask),
    },
  )
####


def _build_fpa(
  output: Path,
  config: Mapping[str, Any],
  ray_request: Any,
  ray_result: Any,
  wavelengths: Sequence[float],
) -> dict[str, Any]:
  from exhaust_plume.contracts.common_v1 import canonical_digest
  from exhaust_plume.products.workflow_fpa import render_fpa_gallery
  from exhaust_plume.validation.fpa_operators import (
    DetectorResponse,
    FpaDigitizationPolicy,
    FpaPixelGeometry,
    digitize_expected_electrons,
    integrate_spectral_ray_result_to_fpa,
  )
  from exhaust_plume.validation.fpa_visualization import FpaSourceReference, FpaVisualizationInput

  geometry = FpaPixelGeometry(
    ray_request_digest_sha256=canonical_digest(ray_request),
    width_px=int(config['width_px']),
    height_px=int(config['height_px']),
    ray_pixel_indices_row_col=tuple(tuple(int(value) for value in pair) for pair in config['ray_pixel_indices_row_col']),
    ray_collection_weights_m2_sr=tuple(float(value) for value in config['ray_collection_weights_m2_sr']),
  )
  detector = DetectorResponse(
    wavelengths_m=tuple(float(value) for value in wavelengths),
    quantum_efficiency=tuple(float(value) for value in config['quantum_efficiency']),
    optical_throughput=tuple(float(value) for value in config['optical_throughput']),
    response_id=str(config['detector_response_id']),
  )
  image = integrate_spectral_ray_result_to_fpa(
    ray_request,
    ray_result,
    geometry=geometry,
    detector=detector,
    exposure_s=float(config['exposure_s']),
  )
  policy = FpaDigitizationPolicy(
    electrons_per_count=float(config['electrons_per_count']),
    bit_depth=int(config['bit_depth']),
    policy_id='whitepaper-synthetic-adc-v1',
  )
  digitized = digitize_expected_electrons(image, policy=policy)
  inputs = FpaVisualizationInput(
    image=image,
    source=FpaSourceReference.from_ray_result(ray_result, request=ray_request),
    detector_response=detector,
    digitized=digitized,
    digitization_policy=policy,
    validation_status='synthetic-operator-demonstration',
  )
  gallery = render_fpa_gallery(inputs, output / 'fpa')
  outputs = [gallery.manifest_path]
  outputs.extend(output / 'fpa' / artifact.path for artifact in gallery.artifacts)
  return _record(
    'fpa-operator',
    'Synthetic ray-to-FPA expected electrons, validity, and ADC operator output',
    outputs=tuple(outputs),
    inputs=(CASE_PATH,),
    source_files=(REPO_ROOT / 'src/exhaust_plume/providers/gray_ray_transfer.py', REPO_ROOT / 'src/exhaust_plume/radiation/gray.py', REPO_ROOT / 'src/exhaust_plume/validation/fpa_operators.py', REPO_ROOT / 'src/exhaust_plume/validation/fpa_visualization.py', REPO_ROOT / 'src/exhaust_plume/products/workflow_fpa.py'),
    units={'expected_electrons': 'electron', 'noise_variance_e2': 'electron^2', 'digitized_counts': 'count', 'collection_weight': 'm^2 sr', 'exposure_s': 's'},
    validity='The native FPA gallery emits pixel validity and saturation layers and includes per-pixel validity in its CSV; a valid ray miss contributes valid zero source radiance.',
    evidence_class=str(config['evidence_class']),
    claim_ceiling=str(config['claim_ceiling']),
    model_status='synthetic-operator-demonstration',
    details={'case_id': config['case_id'], 'source_provider_id': inputs.source.provider_id, 'operator_ids': list(inputs.operator_ids)},
  )
####


def _build_moc_diagnostic(output: Path) -> dict[str, Any]:
  report = _json(MOC_REPORT)
  solver = report['solver']
  points = solver['model_centerline_points']
  refinement = report['refinement']['cases']
  plt, _ = _matplotlib()
  figure, axes = plt.subplots(1, 2, figsize=(9.5, 4.8))
  x_values = [point['x_over_D'] for point in points]
  mach_values = [point['mach_number'] for point in points]
  axes[0].plot(x_values, mach_values, color='#4c78a8', linewidth=1.5)
  axes[0].scatter(x_values[::4], mach_values[::4], color='#4c78a8', s=13)
  axes[0].set_xlabel('Centerline coordinate $x/D$ [1]')
  axes[0].set_ylabel('Mach number [1]')
  axes[0].set_title('Open reflected-MOC support')
  counts = [item['characteristic_count'] for item in refinement]
  radius = [item['maximum_boundary_radius_over_D'] for item in refinement]
  axes[1].plot(counts, radius, marker='o', color='#f28e2b')
  axes[1].set_xscale('log', base=2)
  axes[1].set_xticks(counts, labels=[str(value) for value in counts])
  axes[1].set_xlabel('Characteristic count [1]')
  axes[1].set_ylabel('Maximum open-boundary radius / $D$ [1]')
  axes[1].set_title('Open-lattice refinement diagnostic')
  gate_text = (
    f"NOT ACCEPTED · physical closure: {solver['physical_closure_status']}; "
    f"shock closure: {solver['shock_closure_status']}\n"
    f"centerline comparison: {report['comparison']['predicted_count']}/"
    f"{report['comparison']['observed_count']} points; coverage="
    f"{report['comparison']['coverage_fraction']:.3f}; RMSE="
    f"{report['comparison']['metrics']['rmse']:.5f}\n"
    'RMSE is a diagnostic only; local residuals do not establish global closure.'
  )
  figure.text(0.5, 0.012, gate_text, ha='center', va='bottom', fontsize=7.5, bbox={'facecolor': '#fff5e6', 'edgecolor': '#d98c2b', 'alpha': 0.95})
  figure.suptitle('Planar MOC component evidence — research-only and closure-open', y=0.99)
  figure.tight_layout(rect=(0.0, 0.21, 1.0, 0.92))
  png = _save_figure(figure, output / 'moc_component_diagnostic.png')
  rows = []
  rows.extend({'record_type': 'centerline', 'characteristic_count_1': solver['characteristic_count'], 'x_over_D_1': point['x_over_D'], 'mach_number_1': point['mach_number'], 'maximum_boundary_radius_over_D_1': None, 'physical_closure_status': solver['physical_closure_status'], 'shock_closure_status': solver['shock_closure_status']} for point in points)
  rows.extend({'record_type': 'refinement', 'characteristic_count_1': item['characteristic_count'], 'x_over_D_1': item['centerline_endpoint_x_over_D'], 'mach_number_1': None, 'maximum_boundary_radius_over_D_1': item['maximum_boundary_radius_over_D'], 'physical_closure_status': item['physical_closure_status'], 'shock_closure_status': item['shock_closure_status']} for item in refinement)
  table = _write_csv(output / 'moc_component_diagnostic.csv', ('record_type', 'characteristic_count_1', 'x_over_D_1', 'mach_number_1', 'maximum_boundary_radius_over_D_1', 'physical_closure_status', 'shock_closure_status'), rows)
  return _record(
    'moc-component-diagnostic',
    'Open reflected-MOC centerline and refinement-status diagnostic',
    outputs=(png, table),
    inputs=(MOC_REPORT,),
    source_files=(REPO_ROOT / 'src/exhaust_plume/models/moc/reflected_domain.py', REPO_ROOT / 'scripts/validate_moc_cj_uej_component.py'),
    units={'x_over_D_1': '1', 'mach_number_1': '1', 'maximum_boundary_radius_over_D_1': '1', 'pressure/tangent residuals': 'local dimensionless implementation diagnostics only'},
    validity='Centerline values are the retained solver support; no out-of-support extrapolation or fabricated observation points are plotted.',
    evidence_class='checked-in component report bound to a verified source archive digest',
    claim_ceiling='The report is not accepted: the field has no physical shock closure; source adapter assumptions and incomplete support coverage limit the quantified diagnostic.',
    model_status=f"{solver['fan_status']}; physical={solver['physical_closure_status']}; shock={solver['shock_closure_status']}; claim={report['claim_status']}",
    details={'report_id': report['report_id'], 'benchmark_id': report['benchmark_id'], 'source_archive_sha256': report['archive']['actual_sha256'], 'comparison': report['comparison']},
  )
####


def _build_moc_conservative_residual_history(
  output: Path,
  config: Mapping[str, Any],
) -> dict[str, Any]:
  from exhaust_plume.models.moc.euler_two_sided_conservative_residual_solve import (
    MOC_EULER_TWO_SIDED_CONSERVATIVE_RESIDUAL_SOLVER_ID,
    _residual_norm,
  )
  from exhaust_plume.models.moc.euler_two_sided_interface_law import (
    build_solver_owned_euler_two_sided_interface_response,
  )
  from exhaust_plume.models.moc.euler_two_sided_moving_interface import (
    compute_moc_euler_two_sided_interface_normal_displacements,
  )
  from exhaust_plume.models.moc.global_two_sided_moving_interface import (
    MocReflectedDomainGlobalTwoSidedMovingInterfaceRequest,
    MOC_GLOBAL_TWO_SIDED_MOVING_INTERFACE_OPERATOR_ID,
    solve_reflected_domain_global_two_sided_moving_interface,
  )

  from tests.src.models.moc.test_reflected_domain import (
    _global_physical_closure_for_mixed_regime,
  )

  test_builder = REPO_ROOT / 'tests/src/models/moc/test_reflected_domain.py'
  if config.get('case_builder') != (
    'tests.src.models.moc.test_reflected_domain.'
    '_global_physical_closure_for_mixed_regime'
  ):
    raise ValueError('unsupported residual-history case builder')
  ####
  closure = _global_physical_closure_for_mixed_regime(
    int(config['sample_count']),
  )
  request = MocReflectedDomainGlobalTwoSidedMovingInterfaceRequest(
    closure=closure,
    reference_total_temperature_K=float(
      config['reference_total_temperature_K']
    ),
    maximum_field_iterations=int(config['maximum_field_iterations']),
    maximum_interface_iterations=int(config['maximum_interface_iterations']),
    use_conservative_residual_line_search=bool(
      config['use_conservative_residual_line_search']
    ),
    maximum_residual_backtracks=int(config['maximum_residual_backtracks']),
    normal_momentum_tolerance_Pa=float(
      config['normal_momentum_tolerance_Pa']
    ),
  )
  result = solve_reflected_domain_global_two_sided_moving_interface(request)
  residual = result.conservative_residual_result
  audit = result.conservative_residual_audit
  expected_records = int(config['expected_residual_record_count'])
  if residual is None or residual.request is None or audit is None:
    raise RuntimeError('MOC residual-history run did not retain solver and audit results')
  ####
  if len(residual.records) != expected_records or len(residual.records) != 1:
    raise RuntimeError(
      'test-derived residual-history case changed its expected one-record trace'
    )
  ####
  record = residual.records[0]
  if not (
    record.accepted
    and record.field_re_solve_verified
    and record.measured_response is not None
    and record.next_field_iteration is not None
    and record.residual_norm_before is not None
    and record.residual_norm_after is not None
  ):
    raise RuntimeError('expected one accepted exact-field re-solve in residual trace')
  ####
  baseline_law_request = replace(
    residual.request.law_request,
    require_conservative_flux_closure=False,
  )
  baseline_law_result = build_solver_owned_euler_two_sided_interface_response(
    record.field_iteration,
    baseline_law_request,
    iteration_index=record.iteration_index,
  )
  if baseline_law_result.response is None:
    raise RuntimeError(
      'could not independently remeasure pre-update conservative residuals'
    )
  ####
  before = baseline_law_result.response
  after = record.measured_response
  moving_request = residual.request.moving_request
  before_rms = _residual_norm(before, moving_request)
  after_rms = _residual_norm(after, moving_request)
  if not (
    np.isclose(before_rms, record.residual_norm_before, rtol=1e-10, atol=1e-12)
    and np.isclose(after_rms, record.residual_norm_after, rtol=1e-10, atol=1e-12)
    and after_rms < before_rms
  ):
    raise RuntimeError('recomputed signed-residual RMS does not match solver record')
  ####
  channel_specs = (
    (
      'mass',
      'signed_mass_flux_residuals_kg_m2_s',
      moving_request.mass_flux_tolerance_kg_m2_s,
      'kg m^-2 s^-1',
    ),
    (
      'normal_momentum',
      'signed_normal_momentum_residuals_Pa',
      moving_request.normal_momentum_tolerance_Pa,
      'Pa',
    ),
    (
      'tangential_momentum',
      'signed_tangential_momentum_residuals_Pa',
      moving_request.tangential_momentum_tolerance_Pa,
      'Pa',
    ),
    (
      'energy',
      'signed_energy_flux_residuals_W_m2',
      moving_request.energy_flux_tolerance_W_m2,
      'W m^-2',
    ),
  )
  responses = {'before': before, 'after': after}
  channels: dict[str, dict[str, tuple[float, ...]]] = {}
  for state, response in responses.items():
    state_channels: dict[str, tuple[float, ...]] = {}
    for channel, attribute, _, _ in channel_specs:
      values = getattr(response, attribute)
      if values is None:
        raise RuntimeError(f'{state} response omitted signed {channel} residuals')
      ####
      state_channels[channel] = tuple(float(value) for value in values)
    ####
    channels[state] = state_channels
  ####
  sample_counts = {len(values) for state in channels.values() for values in state.values()}
  if len(sample_counts) != 1:
    raise RuntimeError('signed residual channels are not sample-aligned')
  ####
  sample_count = sample_counts.pop()
  normal_displacements = compute_moc_euler_two_sided_interface_normal_displacements(
    record.field_iteration.shock_boundary,
    record.next_field_iteration.shock_boundary,
  )
  if len(normal_displacements) != sample_count:
    raise RuntimeError('front displacement and residual sample counts differ')
  ####
  maxima = {
    state: {
      channel: max(abs(value) for value in state_channels[channel]) / tolerance
      for channel, _, tolerance, _ in channel_specs
    }
    for state, state_channels in channels.items()
  }
  residual_status = residual.status.value
  audit_status = audit.status.value
  shock_closure_verified = bool(
    result.shock_boundary is not None
    and result.shock_boundary.canonical_euler_verified
  )
  shock_boundary_status = (
    None if result.shock_boundary is None else result.shock_boundary.status.value
  )
  if not (
    residual_status == 'two-sided-conservative-iteration-limit'
    and result.physical_closure_verified is False
    and shock_closure_verified is False
    and audit.local_consistency_verified is False
    and result.chain_promotion_blocked
    and not result.production_claim_allowed
  ):
    raise RuntimeError('residual-history evidence gates changed; review claim ceiling')
  ####
  plt, _ = _matplotlib()
  figure, axes = plt.subplots(1, 2, figsize=(8.2, 5.0))
  labels = [
    'Mass',
    'Normal\nmomentum',
    'Tangential\nmomentum',
    'Energy',
    'Full-vector\nRMS',
  ]
  positions = np.arange(len(labels), dtype=float)
  width = 0.34
  before_values = [*(maxima['before'][name] for name, *_ in channel_specs), before_rms]
  after_values = [*(maxima['after'][name] for name, *_ in channel_specs), after_rms]
  axes[0].bar(positions - width / 2, before_values, width, label='Before update', color='#9aa0a6')
  axes[0].bar(positions + width / 2, after_values, width, label='After exact re-solve', color='#4c78a8')
  axes[0].set_yscale('log')
  axes[0].hlines(1.0, -0.45, 3.45, colors='#d62728', linestyles='--', linewidth=1.1)
  axes[0].text(3.35, 1.12, 'per-family tolerance', color='#b22222', ha='right', fontsize=7)
  axes[0].axvline(3.5, color='#555555', linestyle=':', linewidth=0.9)
  axes[0].set_xticks(positions, labels)
  axes[0].set_ylabel('Scaled magnitude [1] (family max / tolerance; full-vector RMS)')
  axes[0].set_title('Signed conservative channels')
  axes[0].legend(frameon=False, fontsize=7, loc='best')
  axes[0].grid(axis='y', alpha=0.2)

  sample_indices = np.arange(sample_count)
  axes[1].axhline(0.0, color='#666666', linewidth=0.8)
  axes[1].plot(
    sample_indices,
    normal_displacements,
    marker='o',
    color='#f28e2b',
    linewidth=1.4,
  )
  axes[1].set_xlabel('Shock sample index [1]')
  axes[1].set_ylabel('Accepted front displacement along prior normal [m]')
  axes[1].set_title('One exact-field front update')
  axes[1].grid(alpha=0.2)

  gate_text = (
    'ONE TEST-DERIVED UPDATE — NOT A CONVERGENCE STUDY\n'
    f'solver={residual_status}; scaled RMS {before_rms:.7g} → {after_rms:.7g}; '
    f'accepted update={record.accepted}; exact field re-solve={record.field_re_solve_verified}\n'
    f'audit local consistency={audit.local_consistency_verified}; '
    f'global physical/shock closure={result.physical_closure_verified}/{shock_closure_verified}; '
    f'promotion blocked={result.chain_promotion_blocked}; production allowed={result.production_claim_allowed}'
  )
  figure.text(
    0.5,
    0.012,
    gate_text,
    ha='center',
    va='bottom',
    fontsize=8.0,
    bbox={'facecolor': '#fff5e6', 'edgecolor': '#d98c2b', 'alpha': 0.96},
  )
  figure.suptitle('Two-sided conservative residual line search — research diagnostic', y=0.99)
  figure.tight_layout(rect=(0.0, 0.25, 1.0, 0.93))
  png = _save_figure(figure, output / 'moc_conservative_residual_history.png')

  csv_rows: list[dict[str, Any]] = []
  for state, rms in (('before', before_rms), ('after', after_rms)):
    for sample_index in range(sample_count):
      row: dict[str, Any] = {
        'state': state,
        'sample_index_1': sample_index + 1,
        'full_vector_rms_1': rms,
        'front_normal_displacement_m': (
          0.0 if state == 'before' else normal_displacements[sample_index]
        ),
        'residual_solver_status': residual_status,
        'audit_status': audit_status,
        'audit_local_consistency_verified': audit.local_consistency_verified,
        'global_physical_closure_verified': result.physical_closure_verified,
        'shock_closure_verified': shock_closure_verified,
        'chain_promotion_blocked': result.chain_promotion_blocked,
        'production_claim_allowed': result.production_claim_allowed,
        'accepted_update': record.accepted,
        'exact_field_resolve_verified': record.field_re_solve_verified,
        'step_fraction_1': record.step_fraction,
        'backtrack_count_1': record.backtrack_count,
      }
      for channel, _, tolerance, _ in channel_specs:
        residual_value = channels[state][channel][sample_index]
        row[f'{channel}_residual'] = residual_value
        row[f'{channel}_tolerance'] = tolerance
        row[f'{channel}_residual_over_tolerance_1'] = abs(residual_value) / tolerance
      ####
      csv_rows.append(row)
    ####
  ####
  csv_path = _write_csv(
    output / 'moc_conservative_residual_history.csv',
    (
      'state',
      'sample_index_1',
      'full_vector_rms_1',
      'front_normal_displacement_m',
      'mass_residual',
      'mass_tolerance',
      'mass_residual_over_tolerance_1',
      'normal_momentum_residual',
      'normal_momentum_tolerance',
      'normal_momentum_residual_over_tolerance_1',
      'tangential_momentum_residual',
      'tangential_momentum_tolerance',
      'tangential_momentum_residual_over_tolerance_1',
      'energy_residual',
      'energy_tolerance',
      'energy_residual_over_tolerance_1',
      'residual_solver_status',
      'audit_status',
      'audit_local_consistency_verified',
      'global_physical_closure_verified',
      'shock_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
      'accepted_update',
      'exact_field_resolve_verified',
      'step_fraction_1',
      'backtrack_count_1',
    ),
    csv_rows,
  )
  json_path = _write_json(
    output / 'moc_conservative_residual_history.json',
    {
      'schema': 'exhaust-plume.whitepaper.moc-conservative-residual-history@1',
      'case_id': str(config['case_id']),
      'case_builder': str(config['case_builder']),
      'request': request.as_report(),
      'global_solver': {
        'operator_id': MOC_GLOBAL_TWO_SIDED_MOVING_INTERFACE_OPERATOR_ID,
        'status': result.status.value,
        'message': result.message,
        'physical_closure_verified': result.physical_closure_verified,
      'shock_boundary_status': shock_boundary_status,
        'shock_closure_verified': shock_closure_verified,
        'chain_promotion_blocked': result.chain_promotion_blocked,
        'production_claim_allowed': result.production_claim_allowed,
      },
      'residual_solver': {
        'solver_id': MOC_EULER_TWO_SIDED_CONSERVATIVE_RESIDUAL_SOLVER_ID,
        'status': residual_status,
        'initial_rms_1': before_rms,
        'final_rms_1': after_rms,
        'rms_reduction_fraction_1': (before_rms - after_rms) / before_rms,
        'record_count': len(residual.records),
        'accepted_update_count': sum(item.accepted for item in residual.records),
        'accepted_exact_field_resolve': record.field_re_solve_verified,
        'step_fraction_1': record.step_fraction,
        'backtrack_count_1': record.backtrack_count,
        'step_source': record.step_source,
        'production_claim_allowed': residual.production_claim_allowed,
      },
      'independent_audit': audit.as_report(),
      'family_tolerances': {
        channel: {'value': tolerance, 'unit': unit}
        for channel, _, tolerance, unit in channel_specs
      },
      'residuals': {
        state: {
          channel: {
            'signed': list(state_channels[channel]),
            'maximum_absolute_over_tolerance_1': maxima[state][channel],
          }
          for channel, *_ in channel_specs
        }
        for state, state_channels in channels.items()
      },
      'front_geometry': {
        'normal_convention': '(-t_y, t_x) for the downstream-ordered prior shock tangent',
        'prior_shock_points_m': [list(point) for point in record.field_iteration.shock_boundary.shock_points_m],
        'next_shock_points_m': [list(point) for point in record.next_field_iteration.shock_boundary.shock_points_m],
        'signed_normal_displacements_m': list(normal_displacements),
        'maximum_absolute_normal_displacement_m': max(abs(value) for value in normal_displacements),
      },
      'claim_ceiling': str(config['claim_ceiling']),
    },
  )
  return _record(
    'moc-conservative-residual-history',
    'One-step two-sided conservative residual and front-displacement diagnostic',
    outputs=(png, csv_path, json_path),
    inputs=(CASE_PATH, test_builder),
    source_files=(
      REPO_ROOT / 'src/exhaust_plume/models/moc/global_two_sided_moving_interface.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/euler_two_sided_conservative_residual_solve.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/euler_two_sided_interface_law.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/euler_two_sided_moving_interface.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/euler_two_sided_field_iteration.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/euler_shock_boundary.py',
      REPO_ROOT / 'src/exhaust_plume/validation/moc_euler_two_sided_conservative_residual.py',
    ),
    units={
      'signed_mass_residual': 'kg m^-2 s^-1',
      'signed_normal_momentum_residual': 'Pa',
      'signed_tangential_momentum_residual': 'Pa',
      'signed_energy_residual': 'W m^-2',
      'family_tolerance_ratio': '1',
      'full_vector_rms': '1',
      'front_normal_displacement': 'm',
    },
    validity='Both signed residual vectors are retained at all nine shock samples. The pre-update response is independently remeasured from the retained exact field; the after response is the solver-measured response after an exact field re-solve. The one accepted update is not a convergence study.',
    evidence_class='deterministic solver-path diagnostic replayed from a named integration-test builder',
    claim_ceiling=str(config['claim_ceiling']),
    model_status=(
      f'{result.status.value}; residual={residual_status}; audit={audit_status}; '
      'physical-closure-open; promotion-blocked'
    ),
    details={
      'case_id': str(config['case_id']),
      'residual_solver_id': MOC_EULER_TWO_SIDED_CONSERVATIVE_RESIDUAL_SOLVER_ID,
      'audit_operator_id': audit.operator_id,
      'accepted_update_count': 1,
      'residual_record_count': len(residual.records),
      'residual_rms_before_1': before_rms,
      'residual_rms_after_1': after_rms,
      'residual_rms_reduction_fraction_1': (before_rms - after_rms) / before_rms,
      'audit_local_consistency_verified': audit.local_consistency_verified,
      'physical_closure_verified': result.physical_closure_verified,
      'shock_closure_verified': shock_closure_verified,
      'chain_promotion_blocked': result.chain_promotion_blocked,
      'production_claim_allowed': result.production_claim_allowed,
      'maximum_absolute_front_normal_displacement_m': max(abs(value) for value in normal_displacements),
    },
  )
####


def _build_moc_entropy_continuation_projection_residual(
  output: Path,
  config: Mapping[str, Any],
) -> dict[str, Any]:
  from exhaust_plume.models.moc import (
    refine_euler_ambient_first_wedge_entropy_characteristic_continuation,
    solve_euler_ambient_first_wedge_entropy_characteristic_continuation,
  )
  from exhaust_plume.validation import (
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRefinementCase,
    measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_refinement_ladder,
  )
  from matplotlib.collections import PolyCollection
  from matplotlib.lines import Line2D

  case_builder = (
    'tests.src.validation.test_moc_euler_entropy_characteristic_field.'
    '_internal_field'
  )
  if config.get('case_builder') != case_builder:
    raise ValueError('unsupported entropy-continuation refinement case builder')
  ####
  test_builder = (
    REPO_ROOT
    / 'tests/src/validation/test_moc_euler_entropy_characteristic_field.py'
  )
  from tests.src.validation.test_moc_euler_entropy_characteristic_field import (
    _internal_field,
  )

  _, field = _internal_field()
  if not field.continuation_boundary:
    raise RuntimeError('test-derived entropy field has no continuation boundary')
  ####
  ambient_pressure = field.static_pressure_at(
    field.continuation_boundary[0].point_m,
  )
  if ambient_pressure is None:
    raise RuntimeError('could not evaluate pressure at entropy-field handoff')
  ####
  cycle_count = int(config['cycle_count'])
  continuation = solve_euler_ambient_first_wedge_entropy_characteristic_continuation(
    field,
    field.continuation_boundary,
    ambient_pressure,
    cycle_count=cycle_count,
  )
  if not continuation.converged or not continuation.cells:
    raise RuntimeError('test-derived entropy-characteristic continuation failed')
  ####
  side_counts = tuple(int(value) for value in config['subdivision_side_counts'])
  expected_cell_counts = tuple(
    int(value) for value in config['expected_cell_counts']
  )
  cases = tuple(
    MocEulerAmbientFirstWedgeEntropyCharacteristicContinuationRefinementCase(
      subdivision_side_count=side_count,
      result=refine_euler_ambient_first_wedge_entropy_characteristic_continuation(
        continuation,
        subdivision_side_count=side_count,
      ),
    )
    for side_count in side_counts
  )
  if tuple(case.result.cell_count for case in cases) != expected_cell_counts:
    raise RuntimeError('entropy-continuation projected cell counts changed')
  ####
  residual_tolerance = float(config['cell_residual_tolerance'])
  measurement = measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation_refinement_ladder(
    cases,
    expected_subdivision_side_counts=side_counts,
    cell_residual_tolerance=residual_tolerance,
  )
  expected_status = (
    'converged_euler_ambient_first_wedge_entropy_characteristic_continuation_refinement_ladder'
  )
  if not measurement.local_consistency_verified or measurement.status.value != expected_status:
    raise RuntimeError(
      'entropy-continuation refinement ladder no longer passes its local audit'
    )
  ####
  if (
    measurement.internal_characteristic_closure_verified
    or measurement.physical_closure_verified
    or not measurement.chain_promotion_blocked
    or measurement.production_claim_allowed
  ):
    raise RuntimeError('entropy-continuation refinement claim ceiling changed')
  ####
  audits = measurement.audits
  if tuple(audit.cell_euler_residuals_verified for audit in audits) != (
    False,
    False,
    True,
    True,
  ):
    raise RuntimeError('entropy-continuation residual-gate sequence changed')
  ####
  plt, Polygon = _matplotlib()
  figure, axes = plt.subplots(
    1,
    2,
    figsize=(9.2, 5.0),
    gridspec_kw={'width_ratios': (1.0, 1.2)},
  )
  projection_case = cases[side_counts.index(4)]
  refined_polygons = [
    tuple(sample.vertices_xr_m)
    for sample in projection_case.result.cell_samples
  ]
  axes[0].add_collection(
    PolyCollection(
      refined_polygons,
      facecolors='none',
      edgecolors='#aab4c0',
      linewidths=0.28,
      zorder=1,
    )
  )
  source_polygons = [tuple(cell.vertices_xr_m) for cell in continuation.cells]
  axes[0].add_collection(
    PolyCollection(
      source_polygons,
      facecolors='none',
      edgecolors='#263746',
      linewidths=0.95,
      zorder=2,
    )
  )
  handoff_points = tuple(
    tuple(sample.point_m) for sample in continuation.continuation_boundary
  )
  axes[0].plot(
    [point[0] for point in handoff_points],
    [point[1] for point in handoff_points],
    color='#e45756',
    marker='o',
    markersize=3.2,
    linewidth=1.4,
    zorder=3,
  )
  axes[0].autoscale_view()
  axes[0].margins(0.08)
  axes[0].set_aspect('equal', adjustable='datalim')
  axes[0].set_xlabel('Axial coordinate $x$ [m]')
  axes[0].set_ylabel('Radial coordinate $r$ [m]')
  axes[0].set_title('One bounded source band; 4× projection overlay')
  axes[0].legend(
    handles=(
      Line2D([], [], color='#263746', linewidth=0.95, label='Source cells (7)'),
      Line2D([], [], color='#aab4c0', linewidth=0.8, label='Projected subcells (112)'),
      Line2D([], [], color='#e45756', marker='o', linewidth=1.2, label='Continuation handoff'),
    ),
    frameon=False,
    fontsize=7,
    loc='best',
  )

  cell_counts = measurement.cell_counts
  residuals = measurement.maximum_cell_euler_residuals
  axes[1].plot(cell_counts, residuals, color='#617d8a', linewidth=1.2, zorder=1)
  for count, residual, audit, side_count in zip(
    cell_counts,
    residuals,
    audits,
    measurement.subdivision_side_counts,
    strict=True,
  ):
    accepted = audit.cell_euler_residuals_verified
    axes[1].scatter(
      [count],
      [residual],
      color='#59a14f' if accepted else '#e45756',
      marker='o' if accepted else 'x',
      s=42,
      zorder=3,
    )
    axes[1].annotate(
      f's={side_count}',
      (count, residual),
      xytext=(4, 5),
      textcoords='offset points',
      fontsize=7,
    )
  ####
  axes[1].axhline(
    residual_tolerance,
    color='#d62728',
    linestyle='--',
    linewidth=1.0,
    label=f'Implementation threshold {residual_tolerance:g}',
  )
  axes[1].set_xscale('log')
  axes[1].set_yscale('log')
  axes[1].set_xticks(
    cell_counts,
    [
      str(value) if value < 1000 else f'{value / 1000:.1f}k'
      for value in cell_counts
    ],
  )
  axes[1].set_xlabel('Barycentrically projected cell count [1]')
  axes[1].set_ylabel('Max residual (mixed-unit scalar)', labelpad=5)
  axes[1].set_title('Projection ladder — not solved-net convergence')
  axes[1].legend(
    handles=(
      Line2D([], [], color='#e45756', marker='x', linestyle='None', label='Independent residual gate: fail'),
      Line2D([], [], color='#59a14f', marker='o', linestyle='None', label='Independent residual gate: pass'),
      Line2D([], [], color='#d62728', linestyle='--', label='Implementation threshold'),
    ),
    frameon=False,
    fontsize=7,
    loc='best',
  )
  axes[1].grid(which='both', alpha=0.2)
  footer = (
    'One test-derived source band; sides 1, 4, 12, 16 reuse projected states/pressures (no re-solved characteristics).\n'
    'The scalar cell residual combines unlike flux units; 10⁻² is an implementation threshold, not a physical error bound.\n'
    'No observed convergence order is claimed; characteristic re-closure and physical closure remain false.'
  )
  figure.text(
    0.5,
    0.018,
    footer,
    ha='center',
    va='bottom',
    fontsize=7.2,
    bbox={'facecolor': '#fff5e6', 'edgecolor': '#d98c2b', 'alpha': 0.96},
  )
  figure.suptitle('Variable-entropy continuation — projection residual diagnostic', y=0.97)
  figure.tight_layout(rect=(0.02, 0.22, 0.98, 0.90))
  png = _save_figure(
    figure,
    output / 'moc_entropy_continuation_projection_residual.png',
  )

  rows = [
    {
      'subdivision_side_count_1': side_count,
      'projected_cell_count_1': cell_count,
      'state_sample_count_1': sample_count,
      'maximum_cell_residual_reported': residual,
      'cell_residual_threshold_numeric': residual_tolerance,
      'solver_status': case.result.status.value,
      'audit_status': audit.status.value,
      'residual_threshold_verified': audit.cell_euler_residuals_verified,
      'local_consistency_verified': audit.local_consistency_verified,
      'topology_verified': audit.topology_verified,
      'state_projection_verified': audit.state_projection_verified,
      'pressure_lineage_carried': audit.pressure_lineage_carried,
      'continuation_boundary_verified': audit.continuation_boundary_verified,
      'physical_closure_verified': audit.physical_closure_verified,
      'chain_promotion_blocked': audit.chain_promotion_blocked,
      'production_claim_allowed': audit.production_claim_allowed,
    }
    for side_count, cell_count, sample_count, residual, case, audit in zip(
      measurement.subdivision_side_counts,
      measurement.cell_counts,
      measurement.state_sample_counts,
      measurement.maximum_cell_euler_residuals,
      cases,
      audits,
      strict=True,
    )
  ]
  csv_path = _write_csv(
    output / 'moc_entropy_continuation_projection_residual.csv',
    (
      'subdivision_side_count_1',
      'projected_cell_count_1',
      'state_sample_count_1',
      'maximum_cell_residual_reported',
      'cell_residual_threshold_numeric',
      'solver_status',
      'audit_status',
      'residual_threshold_verified',
      'local_consistency_verified',
      'topology_verified',
      'state_projection_verified',
      'pressure_lineage_carried',
      'continuation_boundary_verified',
      'physical_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ),
    rows,
  )
  json_path = _write_json(
    output / 'moc_entropy_continuation_projection_residual.json',
    {
      'schema': 'exhaust-plume.whitepaper.moc-entropy-continuation-projection-residual@1',
      'case_id': str(config['case_id']),
      'case_builder': case_builder,
      'cycle_count': cycle_count,
      'ambient_pressure_Pa': ambient_pressure,
      'source_field': {
        'status': field.status.value,
        'cell_count': len(field.cells),
        'continuation_boundary_xr_m': [list(point) for point in handoff_points],
      },
      'source_continuation': {
        'status': continuation.status.value,
        'cell_count': len(continuation.cells),
        'topology_status': continuation.topology.status.value,
        'source_cell_vertices_xr_m': [
          [list(point) for point in polygon] for polygon in source_polygons
        ],
        'characteristic_continuation_verified': continuation.continuation_boundary_verified,
      },
      'refinement_ladder': measurement.as_report(),
      'metric_interpretation': {
        'residual_definition_source': 'src/exhaust_plume/validation/moc_euler.py::_cell_flux_residual',
        'relative_residual_definition': 'Euclidean norm of the four integrated Euler flux residual components / max(1, accumulated edge length times max(1, adjacent absolute flux components))',
        'dimensionally_coherent': False,
        'threshold_is_physical_error_bound': False,
        'barycentric_projection_re_solves_characteristics': False,
        'observed_convergence_order_claimed': False,
        'internal_characteristic_closure_verified': False,
        'physical_closure_verified': False,
        'external_validation_verified': False,
        'chain_promotion_blocked': True,
        'production_claim_allowed': False,
      },
      'claim_ceiling': str(config['claim_ceiling']),
    },
  )
  return _record(
    'moc-entropy-continuation-projection-residual',
    'Variable-entropy continuation projection and residual ladder diagnostic',
    outputs=(png, csv_path, json_path),
    inputs=(CASE_PATH, test_builder),
    source_files=(
      REPO_ROOT / 'src/exhaust_plume/models/moc/euler_entropy_characteristic_field.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/euler_entropy_characteristic_continuation.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/euler_entropy_characteristic_continuation_refinement.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/euler_entropy_carry.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/euler_first_wedge_remesh.py',
      REPO_ROOT / 'src/exhaust_plume/validation/moc_euler.py',
      REPO_ROOT / 'src/exhaust_plume/validation/moc_euler_entropy_characteristic_continuation.py',
      REPO_ROOT / 'src/exhaust_plume/validation/moc_euler_entropy_characteristic_continuation_refinement.py',
    ),
    units={
      'axial_and_radial_coordinates': 'm',
      'subdivision_side_count': '1',
      'projected_cell_count': '1',
      'maximum_cell_residual': 'reported scalar with dimensionally mixed flux components; no coherent physical unit',
      'cell_residual_threshold': 'implementation comparison value, not a physical error bound',
    },
    validity=(
      'A single test-derived seven-cell entropy-characteristic continuation is reused at every subdivision level. '
      'Interior states and log-pressure are barycentrically projected; characteristic equations are not re-solved. '
      'Independent audits verify source lineage, topology, projection, and the declared scalar residual threshold.'
    ),
    evidence_class='deterministic projection ladder replayed from the named variable-entropy integration-test builder',
    claim_ceiling=str(config['claim_ceiling']),
    model_status=(
      f'{continuation.status.value}; ladder={measurement.status.value}; '
      'local projection audit passed; characteristic and physical closure open'
    ),
    details={
      'case_id': str(config['case_id']),
      'source_continuation_cell_count': len(continuation.cells),
      'subdivision_side_counts': list(measurement.subdivision_side_counts),
      'projected_cell_counts': list(measurement.cell_counts),
      'maximum_cell_euler_residuals': list(measurement.maximum_cell_euler_residuals),
      'residual_threshold': residual_tolerance,
      'audit_statuses': [audit.status.value for audit in audits],
      'residual_threshold_pass_flags': [audit.cell_euler_residuals_verified for audit in audits],
      'residual_nonincreasing_verified': measurement.residual_nonincreasing_verified,
      'local_consistency_verified': measurement.local_consistency_verified,
      'internal_characteristic_closure_verified': measurement.internal_characteristic_closure_verified,
      'physical_closure_verified': measurement.physical_closure_verified,
      'chain_promotion_blocked': measurement.chain_promotion_blocked,
      'production_claim_allowed': measurement.production_claim_allowed,
    },
  )
####


def _build_moc_characteristic_mesh(output: Path) -> dict[str, Any]:
  from matplotlib.collections import PolyCollection
  from matplotlib.colors import Normalize

  report = _json(MOC_REPORT)
  recorded = report['case']
  refinement = report['refinement']['cases']
  sys.path.insert(0, str(REPO_ROOT / 'scripts'))
  from validate_moc_cj_uej_component import (  # noqa: PLC0415
    MocCJRunConfiguration,
    _case_from_metadata,
  )

  configuration = MocCJRunConfiguration(
    gamma=float(recorded['adapter_gamma']),
    ambient_pressure_Pa=float(recorded['ambient_pressure_Pa']),
    ambient_temperature_K=float(recorded['ambient_temperature_K']),
    total_temperature_K=float(recorded['adapter_total_temperature_K']),
    near_sonic_exit_mach=float(recorded['adapter_exit_mach']),
    characteristic_count=int(recorded['characteristic_count']),
    refinement_counts=tuple(int(item['characteristic_count']) for item in refinement),
  )
  metadata = {'case': {
    'exit_diameter_m': float(recorded['exit_diameter_m']),
    'ideally_expanded_jet_mach': float(recorded['source_ideally_expanded_jet_mach']),
    'nozzle_pressure_ratio': float(recorded['source_nozzle_pressure_ratio_p0_over_pa']),
  }}
  fan, boundary, zone, model_case = _case_from_metadata(metadata, configuration)
  if not fan.converged or not boundary.converged or not zone.converged:
    raise RuntimeError(
      'MOC mesh reconstruction failed: '
      f'fan={fan.status.value}, boundary={boundary.status.value}, zone={zone.status.value}'
    )
  ####

  diameter_m = float(model_case['exit_diameter_m'])
  fan_polygons = [
    np.asarray(cell.vertices_xr_m, dtype=float) / diameter_m
    for cell in fan.cells
  ]
  node_by_key = {
    (node.centerline_index, node.boundary_index): node
    for node in zone.nodes
  }

  def cell_corner_mach(cell: Any) -> tuple[float, ...]:
    if cell.cell_kind == 'axis-strip':
      first, second = cell.centerline_indices
      states = (
        zone.centerline_states[first],
        zone.centerline_states[second],
        node_by_key[(second, 0)].state,
        node_by_key[(first, 0)].state,
      )
    elif cell.cell_kind == 'interior':
      row, next_row = cell.centerline_indices
      column, next_column = cell.boundary_indices
      states = (
        node_by_key[(row, column)].state,
        node_by_key[(next_row, column)].state,
        node_by_key[(next_row, next_column)].state,
        node_by_key[(row, next_column)].state,
      )
    elif cell.cell_kind == 'free-boundary-strip':
      first, second = cell.boundary_indices
      states = (
        node_by_key[(first, first)].state,
        node_by_key[(second, first)].state,
        node_by_key[(second, second)].state,
      )
    else:
      raise ValueError(f'unsupported reflected-zone cell kind: {cell.cell_kind}')
    ####
    return tuple(float(state.mach) for state in states)
  ####

  zone_polygons = [
    np.asarray(cell.vertices_xr_m, dtype=float) / diameter_m
    for cell in zone.cells
  ]
  fan_mach = [float(cell.state.mach) for cell in fan.cells]
  zone_mach = [float(np.mean(cell_corner_mach(cell))) for cell in zone.cells]
  mach_values = np.asarray((*fan_mach, *zone_mach), dtype=float)
  norm = Normalize(vmin=float(mach_values.min()), vmax=float(mach_values.max()))
  plt, _ = _matplotlib()
  figure, axis = plt.subplots(figsize=(9.4, 5.4))
  fan_collection = PolyCollection(
    fan_polygons,
    array=np.asarray(fan_mach),
    cmap='viridis',
    norm=norm,
    edgecolors='#25364a',
    linewidths=0.12,
    alpha=0.92,
    label='Simple-wave fan cells',
  )
  zone_collection = PolyCollection(
    zone_polygons,
    array=np.asarray(zone_mach),
    cmap='viridis',
    norm=norm,
    edgecolors='#25364a',
    linewidths=0.12,
    alpha=0.92,
    label='Reflected characteristic cells',
  )
  axis.add_collection(fan_collection)
  axis.add_collection(zone_collection)
  radius_over_d = float(model_case['exit_radius_m']) / diameter_m
  axis.plot([0.0, 0.0], [0.0, radius_over_d], color='#202020', linewidth=2.0, label='Nozzle exit')
  free_boundary = np.asarray(boundary.boundary_points_m, dtype=float) / diameter_m
  axis.plot(
    free_boundary[:, 0], free_boundary[:, 1],
    color='#d62728', linewidth=1.7, label='Computed open free boundary',
  )
  axis.axhline(0.0, color='#202020', linewidth=0.8, linestyle='--', label='Symmetry axis')
  axis.set_xlim(-0.025, max(float(free_boundary[-1, 0]) * 1.04, 0.72))
  axis.set_ylim(-0.015, max(float(free_boundary[:, 1].max()) * 1.08, 0.56))
  axis.set_aspect('equal', adjustable='box')
  axis.set_xlabel('Axial coordinate $x/D$ [1]')
  axis.set_ylabel('Radius $r/D$ [1]')
  axis.set_title('Reconstructed planar MOC open field — research-only')
  axis.legend(loc='upper left', fontsize=8, framealpha=0.94)
  colorbar = figure.colorbar(zone_collection, ax=axis, pad=0.02)
  colorbar.set_label('Characteristic Mach number [1]')
  max_pressure = max(abs(point.pressure_residual or 0.0) for point in boundary.point_results)
  max_tangent = max(abs(point.tangent_residual or 0.0) for point in boundary.point_results)
  figure.text(
    0.5, 0.012,
    f"{len(fan.cells)} fan cells; {len(zone.cells)} reflected cells; "
    f"max local pressure/tangent residuals = {max_pressure:.2e} / {max_tangent:.2e}.\n"
    'Shock closure: not assembled (no shock curve shown); physical closure: open; claim: not accepted.',
    ha='center', va='bottom', fontsize=7.6,
    bbox={'facecolor': '#fff5e6', 'edgecolor': '#d98c2b', 'alpha': 0.96},
  )
  figure.tight_layout(rect=(0.0, 0.10, 1.0, 0.98))
  png = _save_figure(figure, output / 'moc_open_characteristic_mesh.png')

  rows: list[dict[str, Any]] = []
  for record_type, cells, cell_values in (
    ('fan_cell_vertex', fan.cells, fan_mach),
    ('reflected_cell_vertex', zone.cells, zone_mach),
  ):
    for cell, value in zip(cells, cell_values):
      for vertex_index, (x_m, r_m) in enumerate(cell.vertices_xr_m):
        rows.append({
          'record_type': record_type,
          'cell_index': cell.cell_index,
          'cell_kind': getattr(cell, 'cell_kind', 'simple-wave-fan'),
          'vertex_index': vertex_index,
          'x_over_D': x_m / diameter_m,
          'r_over_D': r_m / diameter_m,
          'cell_average_mach_number': value,
          'physical_closure_status': zone.physical_closure_status,
          'shock_closure_status': zone.shock_closure_status,
        })
      ####
    ####
  ####
  for vertex_index, (x_m, r_m) in enumerate(boundary.boundary_points_m):
    rows.append({
      'record_type': 'open_free_boundary_vertex',
      'cell_index': None,
      'cell_kind': 'pressure-matched-open-boundary',
      'vertex_index': vertex_index,
      'x_over_D': x_m / diameter_m,
      'r_over_D': r_m / diameter_m,
      'cell_average_mach_number': None,
      'physical_closure_status': zone.physical_closure_status,
      'shock_closure_status': zone.shock_closure_status,
    })
  ####
  csv_path = _write_csv(
    output / 'moc_open_characteristic_mesh.csv',
    ('record_type', 'cell_index', 'cell_kind', 'vertex_index', 'x_over_D', 'r_over_D', 'cell_average_mach_number', 'physical_closure_status', 'shock_closure_status'),
    rows,
  )
  return _record(
    'moc-open-characteristic-mesh',
    'Reconstructed open planar-MOC characteristic mesh and pressure-matched free boundary',
    outputs=(png, csv_path),
    inputs=(MOC_REPORT,),
    source_files=(
      REPO_ROOT / 'scripts/validate_moc_cj_uej_component.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/fan.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/boundary.py',
      REPO_ROOT / 'src/exhaust_plume/models/moc/zone.py',
    ),
    units={
      'x_over_D': '1',
      'r_over_D': '1',
      'cell_average_mach_number': '1; arithmetic mean of characteristic-corner Mach states for reflected cells',
      'pressure/tangent residuals': 'dimensionless local solver diagnostics',
    },
    validity=(
      'Mesh is deterministically recomputed from case/configuration values in the checked-in component report. '
      'The shock is absent because shock closure is not assembled; no downstream field is implied.'
    ),
    evidence_class='recomputed component-level numerical geometry bound to a checked-in report and implementation sources',
    claim_ceiling=(
      'Research-only open planar-MOC mesh; not an accepted physical plume field, shock-cell solution, '
      'global closure, or external validation result.'
    ),
    model_status=(
      f"fan={fan.status.value}; boundary={boundary.status.value}; zone={zone.status.value}; "
      f"physical={zone.physical_closure_status}; shock={zone.shock_closure_status}; claim={report['claim_status']}"
    ),
    details={
      'report_id': report['report_id'],
      'benchmark_id': report['benchmark_id'],
      'source_archive_sha256': report['archive']['actual_sha256'],
      'characteristic_count': zone.characteristic_count,
      'fan_cell_count': len(fan.cells),
      'reflected_cell_count': len(zone.cells),
      'node_count': zone.node_count,
      'free_boundary_point_count': len(boundary.boundary_points_m),
      'maximum_pressure_residual': max_pressure,
      'maximum_tangent_residual': max_tangent,
      'shock_curve_drawn': False,
      'mach_encoding': 'fan-cell state; arithmetic mean of reflected-cell corner states',
    },
  )
####


def _build_shock_train_diagnostic(output: Path) -> dict[str, Any]:
  report = _json(SHOCK_TRAIN_REPORT)
  phases = report['observed_pressure_feature_context']['measurement_operator']['phase_comparisons']
  plt, _ = _matplotlib()
  figure, axes = plt.subplots(1, 3, figsize=(12.0, 4.3))
  rows: list[dict[str, Any]] = []
  for axis_index, phase in enumerate(('maximum', 'minimum')):
    comparison = phases[phase]
    model = comparison['model_spacing_over_D']
    observed = comparison['observed_spacing_over_D']
    uncertainty = comparison['observed_spacing_uncertainty_over_D']
    axes[axis_index].plot(np.arange(1, len(model) + 1), model, marker='o', color='#4c78a8', label='reduced-order model')
    axes[axis_index].errorbar(np.arange(1, len(observed) + 1), observed, yerr=uncertainty, fmt='s', color='#e45756', label='observed pressure extrema')
    axes[axis_index].set_xlabel('Same-phase spacing index [1]')
    axes[axis_index].set_ylabel('Spacing / $D$ [1]')
    axes[axis_index].set_title(f'{phase.title()} spacing — partial overlap')
    axes[axis_index].legend(fontsize=7)
    for row_index in range(max(len(model), len(observed))):
      rows.append({
        'record_type': 'phase_spacing',
        'phase_kind': phase,
        'spacing_index_1': row_index + 1,
        'model_spacing_over_D_1': model[row_index] if row_index < len(model) else None,
        'observed_spacing_over_D_1': observed[row_index] if row_index < len(observed) else None,
        'observed_uncertainty_over_D_1': uncertainty[row_index] if row_index < len(uncertainty) else None,
        'mixing_layer_growth_rate_1': None,
        'train_end_x_over_D_1': None,
        'final_pressure_amplitude_1': None,
      })
    ####
  ####
  sensitivity = report['sensitivity']
  axes[2].plot(
    [item['parameter_value'] for item in sensitivity],
    [item['shock_train_end_x_over_D'] for item in sensitivity],
    marker='o',
    color='#f28e2b',
  )
  axes[2].set_xlabel('Mixing-layer growth rate [1]')
  axes[2].set_ylabel('Finite train end, $x/D$ [1]')
  axes[2].set_title('Parameter sensitivity')
  axes[2].text(0.03, 0.03, 'Reduced-order sensitivity; not calibration validation', transform=axes[2].transAxes, fontsize=7, va='bottom')
  for item in sensitivity:
    rows.append({
      'record_type': 'sensitivity',
      'phase_kind': None,
      'spacing_index_1': None,
      'model_spacing_over_D_1': None,
      'observed_spacing_over_D_1': None,
      'observed_uncertainty_over_D_1': None,
      'mixing_layer_growth_rate_1': item['parameter_value'],
      'train_end_x_over_D_1': item['shock_train_end_x_over_D'],
      'final_pressure_amplitude_1': item['pressure_amplitude_final'],
    })
  ####
  figure.suptitle('Reduced-order shock-train diagnostic — comparison not accepted', y=0.99)
  figure.text(0.5, 0.005, 'Pressure-extrema spacing is not an accepted shock-cell measurement operator; calibration and validation remain separate.', ha='center', fontsize=7.5)
  figure.tight_layout(rect=(0.0, 0.06, 1.0, 0.92))
  png = _save_figure(figure, output / 'shock_train_diagnostic.png')
  table = _write_csv(
    output / 'shock_train_diagnostic.csv',
    ('record_type', 'phase_kind', 'spacing_index_1', 'model_spacing_over_D_1', 'observed_spacing_over_D_1', 'observed_uncertainty_over_D_1', 'mixing_layer_growth_rate_1', 'train_end_x_over_D_1', 'final_pressure_amplitude_1'),
    rows,
  )
  return _record(
    'shock-train-diagnostic',
    'Reduced-order shock-train finite continuation, sensitivity, and non-accepted spacing comparison',
    outputs=(png, table),
    inputs=(SHOCK_TRAIN_REPORT,),
    source_files=(REPO_ROOT / 'src/exhaust_plume/models/shock_train/train.py', REPO_ROOT / 'src/exhaust_plume/models/shock_train/sensitivity.py', REPO_ROOT / 'scripts/validate_shock_train_component.py'),
    units={'spacing_over_D_1': '1', 'uncertainty_over_D_1': '1', 'mixing_layer_growth_rate_1': '1', 'train_end_x_over_D_1': '1', 'final_pressure_amplitude_1': '1'},
    validity='Observed extrema and model spacings are shown only over their recorded overlapping prefix with source-declared uncertainties; no missing samples are interpolated.',
    evidence_class='checked-in component-validation report with diagnostic-only measurement operator',
    claim_ceiling='Not accepted for physical shock-cell validation; finite model termination and parameter sensitivity are research diagnostics.',
    model_status=str(report['claim_status']),
    details={'report_id': report['report_id'], 'benchmark_id': report['benchmark_id'], 'validation_status': report['validation_status'], 'acceptance_blockers': report['acceptance_blockers']},
  )
####


def _git_state() -> dict[str, Any]:
  try:
    revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO_ROOT, check=True, capture_output=True, text=True).stdout.strip()
    status = subprocess.run(['git', 'status', '--porcelain', '--untracked-files=all'], cwd=REPO_ROOT, check=True, capture_output=True, text=True).stdout
  except (OSError, subprocess.CalledProcessError):
    return {'revision': None, 'worktree_clean': None}
  ####
  return {'revision': revision, 'worktree_clean': not bool(status.strip())}
####


def generate(output_dir: Path, selected: Sequence[str], command: Sequence[str]) -> Path:
  # Initialize one fixed plotting style before any optional figure selection.
  # This keeps a standalone subset (for example, the FPA operator) identical
  # to the same figure generated as part of the full bundle.
  _matplotlib()
  repository_state = _git_state()
  cases = _json(CASE_PATH)
  if cases.get('schema') != 'exhaust-plume.whitepaper.figure-cases@1':
    raise ValueError('unsupported whitepaper figure case schema')
  ####
  output_dir.mkdir(parents=True, exist_ok=True)
  selected_set = set(selected)
  records: list[dict[str, Any]] = []
  curve_result: Any | None = None
  if 'system-architecture' in selected_set:
    records.append(_build_architecture(output_dir))
  ####
  if 'simple-plume' in selected_set:
    records.append(_build_simple_plume(output_dir))
  ####
  if 'straight-integral' in selected_set:
    records.append(_build_straight_integral(output_dir, cases['straight_integral']))
  ####
  if 'curved-integral' in selected_set:
    curve_record, curve_result = _build_curved_integral(output_dir, cases['curved_integral'])
    records.append(curve_record)
  elif (
    'gray-model-signature' in selected_set
    or 'curved-integral-top-hat-profiles' in selected_set
  ):
    curve_result = _curved_integral_result(cases['curved_integral'])
  ####
  gray_result: Any | None = None
  gray_request: Any | None = None
  gray_profile: Any | None = None
  if 'gray-ray-transfer' in selected_set:
    gray_record, gray_request, gray_result, wavelengths, gray_profile = _build_gray_ray(output_dir, cases['gray_optics'])
    records.append(gray_record)
  elif 'fpa-operator' in selected_set:
    gray_request, gray_result, wavelengths, gray_profile = _gray_ray_result(cases['gray_optics'])
  else:
    wavelengths = tuple(float(value) for value in cases['gray_optics']['wavelengths_m'])
  ####
  if 'ray-support-geometry' in selected_set:
    records.append(_build_ray_support_geometry(output_dir, cases['ray_support_geometry']))
  ####
  if 'planar-geometry-diagnostics' in selected_set:
    records.append(
      _build_planar_geometry_diagnostics(output_dir, cases['planar_geometry'])
    )
  ####
  if 'gray-model-signature' in selected_set:
    if curve_result is None:
      raise RuntimeError('curved plume source was not generated for gray signature')
    ####
    if gray_profile is None:
      from exhaust_plume.products.model_signature import GrayRadiationProfile
      gray_profile = GrayRadiationProfile.from_blackbody(
        cases['gray_optics']['wavelengths_m'],
        cases['gray_optics']['source_temperature_K'],
        cases['gray_optics']['absorption_coefficient_per_m'],
        emissivity=cases['gray_optics']['emissivity'],
        profile_id=cases['gray_optics']['profile_id'],
      )
    ####
    records.append(_build_gray_signature(output_dir, cases['gray_optics'], curve_result, gray_profile))
  ####
  if 'curved-integral-top-hat-profiles' in selected_set:
    if curve_result is None:
      raise RuntimeError('curved plume source was not generated for top-hat profiles')
    ####
    records.append(
      _build_curved_integral_top_hat_profiles(
        output_dir,
        cases['curved_integral'],
        curve_result,
      )
    )
  ####
  if 'curved-swept-mesh-frame' in selected_set:
    records.append(_build_curved_swept_mesh_frame(output_dir, cases['curved_swept_mesh']))
  ####
  if 'table-signature' in selected_set:
    records.append(_build_table_signature(output_dir))
  ####
  if 'fpa-operator' in selected_set:
    if gray_request is None or gray_result is None:
      raise RuntimeError('exact gray-ray request and result were not generated for FPA case')
    ####
    records.append(
      _build_fpa(
        output_dir,
        cases['fpa'],
        gray_request,
        gray_result,
        wavelengths,
      )
    )
  ####
  if 'moc-component-diagnostic' in selected_set:
    records.append(_build_moc_diagnostic(output_dir))
  ####
  if 'moc-conservative-residual-history' in selected_set:
    records.append(
      _build_moc_conservative_residual_history(
        output_dir,
        cases['moc_residual_history'],
      )
    )
  ####
  if 'moc-entropy-continuation-projection-residual' in selected_set:
    records.append(
      _build_moc_entropy_continuation_projection_residual(
        output_dir,
        cases['moc_entropy_continuation_refinement'],
      )
    )
  ####
  if 'moc-open-characteristic-mesh' in selected_set:
    records.append(_build_moc_characteristic_mesh(output_dir))
  ####
  if 'shock-train-diagnostic' in selected_set:
    records.append(_build_shock_train_diagnostic(output_dir))
  ####
  if 'gas-mixture-nozzle-closure' in selected_set:
    records.append(_build_gas_nozzle_closure(output_dir, cases['gas_nozzle_closure']))
  ####
  if 'moc-caustic-shock-remesh' in selected_set:
    records.append(_build_moc_caustic_shock_remesh(output_dir, cases['moc_caustic_shock_remesh']))
  ####
  all_sources = [CASE_PATH, Path(__file__).resolve(), REQUIREMENTS_LOCK]
  for record in records:
    all_sources.extend(_resolve_record_path(item['path']) for item in record['input_files'])
    all_sources.extend(_resolve_record_path(item['path']) for item in record['implementation_sources'])
  ####
  source_files = []
  for item in _file_records(all_sources):
    source_files.append(item)
  ####
  versions = {
    'python': platform.python_version(),
    'platform': {
      'system': platform.system(),
      'release': platform.release(),
      'machine': platform.machine(),
    },
    'dependencies': {
      name.lower(): version
      for name in ('matplotlib', 'numpy', 'pydantic', 'PyYAML', 'scipy')
      if (version := _optional_package_version(name)) is not None
    },
    'requirements_lock': {
      'path': _repo_path(REQUIREMENTS_LOCK),
      'sha256': _sha256(REQUIREMENTS_LOCK),
    },
  }
  manifest = {
    'schema': MANIFEST_SCHEMA,
    'command': list(command),
    'working_directory': _repo_path(REPO_ROOT),
    'output_directory': _repo_path(output_dir),
    'repository': repository_state,
    'repository_state_capture': 'before_output_generation',
    'environment': versions,
    'generator_source_sha256': _sha256(Path(__file__).resolve()),
    'source_files': source_files,
    'figures': records,
    'guardrails': [
      'generation proves repeatable artifact construction, not physical model accuracy',
      'synthetic, lookup-backed, legacy, and research diagnostics retain distinct claim ceilings',
      'unknown or unavailable validity is recorded rather than replaced with fabricated values',
    ],
  }
  manifest_path = _write_json(output_dir / 'figure_manifest.json', manifest)
  return manifest_path
####


def main(argv: Sequence[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--output-dir', type=Path, default=REPO_ROOT / 'docs' / 'whitepaper' / 'generated')
  parser.add_argument('--figures', default='all', help='Comma-separated figure IDs or "all".')
  args = parser.parse_args(argv)
  if args.figures.strip() == 'all':
    selected = FIGURE_IDS
  else:
    selected = tuple(value.strip() for value in args.figures.split(',') if value.strip())
    unknown = tuple(value for value in selected if value not in FIGURE_IDS)
    if unknown:
      parser.error(f'unknown figure ID(s): {", ".join(unknown)}')
    ####
    if not selected:
      parser.error('--figures must select at least one figure')
    ####
  ####
  output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
  manifest = generate(output_dir, selected, (sys.executable, 'scripts/generate_whitepaper_figures.py', *sys.argv[1:]))
  print(manifest)
  return 0
####


if __name__ == '__main__':
  raise SystemExit(main())
####
