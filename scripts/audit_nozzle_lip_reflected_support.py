#!/usr/bin/env python3
"""Reproduce bounded source-pair support diagnostics for the planar MOC lane.

This script compares an exact uniform-nozzle lip-fan/open-boundary candidate
with invariant-compatible source-pair, chord-crossing, and interpolated-path
audits. It is a research diagnostic, not a physical-source or shock validator.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc import (
  CharacteristicState,
  assemble_reflected_characteristic_zone,
  locate_reflected_wave_origin_candidate,
  march_nozzle_lip_fan_to_reflected_boundary,
  sample_moc_nozzle_lip_expansion_fan,
  solve_moc_nozzle_lip_expansion,
)
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.validation import (
  audit_reflected_characteristic_path_refinement,
  audit_reflected_cross_pair_lattice,
  audit_reflected_minus_characteristic_path_refinement,
  audit_reflected_wave_origin_opposite_family_support,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / 'docs/validation/moc_nozzle_lip_reflected_support_diagnostic_v1.json'
SAMPLE_COUNTS = (9, 17, 33, 65, 129)
PATH_SUBDIVISIONS = 8
SOURCE_PATHS = (
  'src/exhaust_plume/models/moc/ambient_boundary.py',
  'src/exhaust_plume/models/moc/boundary.py',
  'src/exhaust_plume/models/moc/nozzle_lip_expansion.py',
  'src/exhaust_plume/models/moc/nozzle_lip_reflected_boundary.py',
  'src/exhaust_plume/models/moc/primitives.py',
  'src/exhaust_plume/models/moc/zone.py',
  'src/exhaust_plume/validation/moc_reflected_characteristic_path_refinement.py',
  'src/exhaust_plume/validation/moc_reflected_cross_pair_lattice.py',
  'src/exhaust_plume/validation/moc_reflected_minus_characteristic_path_refinement.py',
  'src/exhaust_plume/models/moc/reflected_wave_origin.py',
  'src/exhaust_plume/validation/moc_reflected_wave_origin_companion_support.py',
)


def _sha256(path: Path) -> str:
  digest = hashlib.sha256()
  with path.open('rb') as stream:
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
      digest.update(chunk)
    ####
  ####
  return digest.hexdigest()
####


def _git(*args: str) -> str:
  return subprocess.check_output(
    ('git', *args),
    cwd=ROOT,
    text=True,
  ).strip()
####


def _case(sample_count: int, nozzle: Any, ambient: Any) -> dict[str, Any]:
  exit_state = CharacteristicState(
    x_m=0.0,
    y_m=nozzle.radius_m,
    theta_rad=nozzle.flow_angle_rad,
    mach=nozzle.mach,
    gamma=nozzle.gas.gamma,
  )
  lip = solve_moc_nozzle_lip_expansion(
    exit_state,
    nozzle.total_pressure_Pa,
    ambient.pressure_Pa,
  )
  fan = sample_moc_nozzle_lip_expansion_fan(
    lip,
    sample_count=sample_count,
  )
  opened = march_nozzle_lip_fan_to_reflected_boundary(fan)
  boundary = opened.reflected_boundary
  if not opened.converged or boundary is None:
    raise RuntimeError(
      f'open reflected boundary failed at sample_count={sample_count}: '
      f'{opened.message}'
    )
  ####

  zone = assemble_reflected_characteristic_zone(fan, opened)
  if not zone.converged:
    raise RuntimeError(
      f'reflected characteristic zone failed at sample_count={sample_count}: '
      f'{zone.message}'
    )
  ####
  lattice = audit_reflected_cross_pair_lattice(boundary)
  origin = locate_reflected_wave_origin_candidate(
    boundary,
    total_pressure_Pa=nozzle.total_pressure_Pa,
    ambient_pressure_Pa=ambient.pressure_Pa,
  )
  support = audit_reflected_wave_origin_opposite_family_support(
    origin,
    total_pressure_Pa=nozzle.total_pressure_Pa,
  )
  c_plus_paths = audit_reflected_characteristic_path_refinement(
    boundary,
    path_subdivision_count=PATH_SUBDIVISIONS,
  )
  c_minus_paths = audit_reflected_minus_characteristic_path_refinement(
    boundary,
    path_subdivision_count=PATH_SUBDIVISIONS,
  )

  return {
    'sample_count': sample_count,
    'lip_fan': {
      'status': fan.status.value,
      'sample_count': len(fan.samples),
      'maximum_k_plus_residual_rad': fan.maximum_k_plus_residual_rad,
      'maximum_pressure_residual': fan.maximum_pressure_residual,
    },
    'open_boundary': {
      'status': opened.status.value,
      'boundary_point_count': len(boundary.boundary_points_m),
      'axial_extent_m': [
        boundary.boundary_points_m[0][0],
        boundary.boundary_points_m[-1][0],
      ],
      'ambient_pressure_residual_Pa': (
        None
        if opened.ambient_boundary_audit is None
        else opened.ambient_boundary_audit.maximum_absolute_pressure_residual
      ),
      'tangent_residual_rad': (
        None
        if opened.ambient_boundary_audit is None
        else opened.ambient_boundary_audit.maximum_absolute_tangent_residual
      ),
    },
    'open_zone': {
      'status': zone.status.value,
      'node_count': zone.node_count,
      'cell_count': zone.cell_count,
      'physical_closure_verified': zone.physical_closure_verified,
    },
    'source_pair_lattice': lattice.as_report(),
    'straight_ray_origin_proxy': origin.as_report(),
    'opposite_family_support': support.as_report(),
    'bounded_path_interpolant_audits': {
      'path_subdivision_count': PATH_SUBDIVISIONS,
      'C_plus': c_plus_paths.as_report(),
      'C_minus': c_minus_paths.as_report(),
    },
    'claim_limits': {
      'source_profile_is_externally_admitted': False,
      'state_carrying_characteristic_geometry_verified': False,
      'shock_fit_equation_verified': False,
      'physical_closure_verified': False,
      'production_claim_allowed': False,
    },
  }
####


def build_report() -> dict[str, object]:
  gas = CaloricallyPerfectGas.dry_air()
  nozzle = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=2.0,
      total_pressure_Pa=2.0e6,
      total_temperature_K=900.0,
      exit_radius_m=0.05,
    ),
    gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=101325.0, temperature_K=300.0),
    gas,
  )
  dirty = bool(_git('status', '--porcelain'))
  cases: list[dict[str, Any]] = [
    _case(count, nozzle, ambient) for count in SAMPLE_COUNTS
  ]
  refinement_summary: list[dict[str, object]] = []
  for case in cases:
    crossings = case['source_pair_lattice']['intersections']
    c_plus_crossings = [event for event in crossings if event['family'] == 'C+']
    topology_valid_c_plus_crossings = [
      event for event in c_plus_crossings if event['cell_topology_valid']
    ]
    topology_invalid_c_plus_crossings = [
      event for event in c_plus_crossings if not event['cell_topology_valid']
    ]
    first_c_plus = (
      None
      if not topology_valid_c_plus_crossings
      else min(topology_valid_c_plus_crossings, key=lambda event: event['point_m'][0])
    )
    boundary_end_x = case['open_boundary']['axial_extent_m'][1]
    refinement_summary.append(
      {
        'sample_count': case['sample_count'],
        'source_pair_cell_component_count': case['source_pair_lattice']['cell_component_count'],
        'source_pair_same_family_crossing_count': case['source_pair_lattice']['same_family_crossing_count'],
        'source_pair_topology_valid_crossing_count': case['source_pair_lattice']['topology_valid_crossing_count'],
        'source_pair_topology_invalid_crossing_count': case['source_pair_lattice']['topology_invalid_crossing_count'],
        'topology_invalid_C_plus_crossings': [
          {
            'cell_source_indices': event['cell_source_indices'],
            'point_m': event['point_m'],
            'family_invariant_jump_rad': event['family_invariant_jump_rad'],
          }
          for event in topology_invalid_c_plus_crossings
        ],
        'first_C_plus_chord_crossing': (
          None
          if first_c_plus is None
          else {
            'point_m': first_c_plus['point_m'],
            'family_invariant_jump_rad': first_c_plus['family_invariant_jump_rad'],
            'transversality': first_c_plus['transversality'],
            'beyond_retained_boundary_axial_support': (
              first_c_plus['point_m'][0] > boundary_end_x
            ),
          }
        ),
        'C_minus_chord_crossing_count': sum(
          event['family'] == 'C-' for event in crossings
        ),
      }
    )
  ####
  return {
    'schema_id': 'moc_nozzle_lip_reflected_support_diagnostic_v1',
    'schema_version': 1,
    'evidence_role': 'research-diagnostic-only',
    'claim_status': 'not_accepted',
    'candidate': {
      'branch': _git('branch', '--show-current'),
      'head': _git('rev-parse', 'HEAD'),
      'working_tree_dirty': dirty,
    },
    'source_case': {
      'model_lane': 'planar CharacteristicState nozzle-lip simple-wave research lane',
      'source_profile': 'uniform quasi-one-dimensional nozzle-exit state; not externally admitted',
      'gas_model': gas.model_kind.value,
      'gamma': gas.gamma,
      'species_mass_fractions': [
        {
          'species': item.species,
          'mass_fraction': item.mass_fraction,
        }
        for item in gas.species_mass_fractions
      ],
      'exit_mach': nozzle.mach,
      'total_pressure_Pa': nozzle.total_pressure_Pa,
      'total_temperature_K': nozzle.total_temperature_K,
      'exit_radius_m': nozzle.radius_m,
      'ambient_pressure_Pa': ambient.pressure_Pa,
      'ambient_temperature_K': ambient.temperature_K,
      'sample_counts': list(SAMPLE_COUNTS),
    },
    'methods': {
      'source_pair_lattice': 'invariant-compatible source-pair nodes with piecewise-linear chord topology',
      'straight_ray_origin': 'constant-direction boundary-ray envelope proxy',
      'path_audits': 'RK4 paths over linearly interpolated opposing-family invariant',
      'path_subdivision_count': PATH_SUBDIVISIONS,
    },
    'generator': {
      'path': 'scripts/audit_nozzle_lip_reflected_support.py',
      'sha256': _sha256(Path(__file__).resolve()),
    },
    'cases': cases,
    'refinement_summary': refinement_summary,
    'interpretation': [
      'The source-pair lattice is disconnected; every detected same-family chord crossing in the tested 17/33/65/129 meshes lies inside a self-intersecting invalid cell.',
      'The invalid-cell C+ chord-crossing invariant jump halves at each refinement from 17 through 129 samples; these are mesh-topology diagnostics, not supported characteristic curves or evidence of a finite shock.',
      'No topology-valid same-family chord crossing is established by this lattice audit.',
      'The nearest invariant-compatible support pair does not bracket the constant-direction ray-origin proxy; that proxy is not a physical shock origin.',
      'The integrated path audits interpolate the opposing invariant and are not a source-resolved characteristic field.',
      'No shock, physical source, product, or production claim is admitted by this report.',
    ],
    'source_input_sha256': {
      path: _sha256(ROOT / path) for path in SOURCE_PATHS
    },
  }
####


def main() -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument(
    '--output',
    type=Path,
    default=DEFAULT_OUTPUT,
    help='path for the deterministic JSON diagnostic report',
  )
  args = parser.parse_args()
  report = build_report()
  output_path = args.output if args.output.is_absolute() else ROOT / args.output
  output_path.parent.mkdir(parents=True, exist_ok=True)
  output_path.write_text(
    json.dumps(report, indent=2, sort_keys=True) + '\n',
    encoding='utf-8',
  )
  print(
    json.dumps(
      {
        'output': str(output_path),
        'candidate_head': _git('rev-parse', 'HEAD'),
        'case_count': len(SAMPLE_COUNTS),
        'claim_status': report['claim_status'],
        'physical_source_admitted': False,
        'production_claim_allowed': False,
      },
      sort_keys=True,
    )
  )
  return 0
####


if __name__ == '__main__':
  raise SystemExit(main())
####
