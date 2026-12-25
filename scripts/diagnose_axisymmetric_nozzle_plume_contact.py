#!/usr/bin/env python3
"""Run a fail-closed nozzle-exit to axisymmetric plume/contact diagnostic.

The report records local equation, source-flux, contact, and nozzle gates for
one source-bound case. It does not establish shock-cell acceptance, global
source feedback, external validation, or production eligibility.
"""

from __future__ import annotations

import argparse
import json
from math import atan2, isfinite, tan
from typing import Sequence

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.moc import (
  AxisymmetricNozzleEulerSolveRequest,
  AxisymmetricNozzleEulerSolveStatus,
  solve_axisymmetric_nozzle_euler,
)
from exhaust_plume.models.moc.axisymmetric_characteristics import (
  audit_axisymmetric_characteristic_source_profile,
)
from exhaust_plume.models.moc.axisymmetric_euler_body_fitted_solver import (
  AxisymmetricBodyFittedOutletBoundaryMode,
  AxisymmetricBodyFittedPseudoTimeRequest,
  solve_axisymmetric_body_fitted_euler_coupled_root,
)
from exhaust_plume.models.moc.axisymmetric_free_jet_lip_expansion import (
  build_axisymmetric_free_jet_lip_expansion_seed,
)
from exhaust_plume.models.nozzle import AxisymmetricNozzleContour


def radial_face_fractions(
  radial_cells: int,
  spacing: str,
) -> tuple[float, ...]:
  """Return exact-axis-to-wall fractions for one declared radial mesh."""

  if isinstance(radial_cells, bool) or not isinstance(radial_cells, int):
    raise TypeError('radial_cells must be an integer')
  ####
  if radial_cells < 2:
    raise ValueError('radial_cells must be at least two')
  ####
  if spacing not in ('uniform', 'contact-clustered'):
    raise ValueError('spacing must be uniform or contact-clustered')
  ####
  if spacing == 'uniform':
    fractions = tuple(index / radial_cells for index in range(radial_cells + 1))
  else:
    fractions = tuple(
      1.0 - (1.0 - index / radial_cells) ** 2
      for index in range(radial_cells + 1)
    )
  ####
  if (
    fractions[0] != 0.0
    or fractions[-1] != 1.0
    or any(right <= left for left, right in zip(fractions, fractions[1:]))
  ):
    raise ValueError('radial mesh fractions must increase from zero to one')
  ####
  return fractions
####


def build_nozzle_request(
  *,
  radial_cells: int,
  radial_spacing: str,
  nozzle_axial_cells: int,
) -> AxisymmetricNozzleEulerSolveRequest:
  """Build the fixed nozzle-source request shared by refinement runs."""

  contour = AxisymmetricNozzleContour(
    geometry_id='axisymmetric-nozzle-plume-contact-diagnostic-v1',
    x_stations_m=(0.0, 0.01, 0.02),
    wall_radii_m=(0.01, 0.0105, 0.011),
  )
  return AxisymmetricNozzleEulerSolveRequest(
    contour=contour,
    gas=CaloricallyPerfectGas.dry_air(),
    total_pressure_Pa=1_000_000.0,
    total_temperature_K=900.0,
    x_edges_m=tuple(
      contour.throat_station_m
      + (contour.exit_station_m - contour.throat_station_m)
      * index
      / nozzle_axial_cells
      for index in range(nozzle_axial_cells + 1)
    ),
    radial_face_fractions=radial_face_fractions(radial_cells, radial_spacing),
    cfl_number=0.1,
    max_iterations=120_000,
    normalized_field_tolerance=1.0e-6,
    global_balance_tolerance=1.0e-6,
  )
####


def run_characteristic_source_audit(
  *,
  radial_cells: int,
  radial_spacing: str,
  nozzle_axial_cells: int = 4,
) -> dict[str, object]:
  """Solve one nozzle source and report characteristic-state admission only."""

  request = build_nozzle_request(
    radial_cells=radial_cells,
    radial_spacing=radial_spacing,
    nozzle_axial_cells=nozzle_axial_cells,
  )
  nozzle = solve_axisymmetric_nozzle_euler(request)
  report: dict[str, object] = {
    'model': 'axisymmetric-nozzle-characteristic-source-audit-v1',
    'mesh': {
      'radial_cells': radial_cells,
      'radial_spacing': radial_spacing,
      'nozzle_axial_cells': nozzle_axial_cells,
    },
    'nozzle': {
      'status': nozzle.status.value,
      'iteration_count': nozzle.iteration_count,
      'normalized_field_residual': nozzle.normalized_field_residual,
      'global_balance_relative_residual': nozzle.global_balance_relative_residual,
      'maximum_relative_entropy_parameter_deviation': (
        nozzle.maximum_relative_entropy_parameter_deviation
      ),
      'solution_fingerprint': nozzle.solution_fingerprint,
      'global_coupling_verified': nozzle.global_coupling_verified,
      'production_claim_allowed': nozzle.production_claim_allowed,
    },
    'production_claim_allowed': False,
  }
  if not nozzle.converged:
    report['interpretation'] = (
      'nozzle source did not converge locally; characteristic admission skipped'
    )
    return report
  ####
  source_profile = nozzle.to_exit_source_profile()
  source_audit = audit_axisymmetric_characteristic_source_profile(source_profile)
  report['source_profile_fingerprint'] = source_profile.source_result_fingerprint
  report['characteristic_source_audit'] = source_audit.as_report()
  report['characteristic_nodes_built'] = source_audit.uniform_thermodynamics_admitted
  report['irrotational_flow_verified'] = False
  report['global_coupling_verified'] = False
  report['interpretation'] = (
    'source-plane thermodynamic admission only; no lip characteristic net, '
    'shock/contact closure, global plume solution, or production eligibility'
  )
  return report
####


def _initial_plume_guess(
  source_profile,
  *,
  plume_axial_cells: int,
) -> tuple[tuple[float, ...], tuple[tuple[float, ...], ...]]:
  source_radius = source_profile.transverse_face_edges_m[-1]
  contact_radii = tuple(
    source_radius * (1.0 + 0.05 * index)
    for index in range(plume_axial_cells + 1)
  )
  states = tuple(
    tuple(float(value) for value in state)
    for _ in range(plume_axial_cells)
    for state in source_profile.conservative_states_by_face
  )
  return contact_radii, states
####


def build_plume_request(
  source_profile,
  *,
  plume_axial_cells: int,
  plume_length_m: float,
  contact_radii: Sequence[float] | None = None,
  conservative_states: Sequence[Sequence[float]] | None = None,
) -> AxisymmetricBodyFittedPseudoTimeRequest:
  """Build one plume request while retaining the exact source and outlet."""

  if contact_radii is None or conservative_states is None:
    default_radii, default_states = _initial_plume_guess(
      source_profile,
      plume_axial_cells=plume_axial_cells,
    )
    if contact_radii is None:
      contact_radii = default_radii
    ####
    if conservative_states is None:
      conservative_states = default_states
    ####
  ####
  ambient_pressure = 101_325.0
  return AxisymmetricBodyFittedPseudoTimeRequest(
    x_edges_m=tuple(
      source_profile.x_station_m
      + plume_length_m * index / plume_axial_cells
      for index in range(plume_axial_cells + 1)
    ),
    initial_contact_radii_by_axial_station_m=tuple(contact_radii),
    initial_conservative_states_by_axial_radial_cell=tuple(
      tuple(float(value) for value in state)
      for state in conservative_states
    ),
    source_profile=source_profile,
    outlet_states_by_radial_cell=None,
    ambient_pressure_Pa=ambient_pressure,
    cfl_number=0.1,
    max_iterations=1,
    outlet_boundary_mode=(
      AxisymmetricBodyFittedOutletBoundaryMode.CHARACTERISTIC_STATIC_PRESSURE
    ),
    outlet_static_pressure_Pa=ambient_pressure,
  )
####


def prolong_coarse_guess_to_fine(
  coarse_result,
  *,
  fine_axial_cells: int,
) -> tuple[tuple[float, ...], tuple[tuple[float, ...], ...]]:
  """Split coarse axial states conservatively onto an integer refinement.

  The mesh must be a uniform integer refinement of the coarse mesh. Each
  fine panel inherits its parent's conservative cell averages, while contact
  radii are linearly interpolated at the fine stations. This is an optimizer
  initial guess only; the fine result is solved and replayed independently.
  """

  coarse_edges = coarse_result.request.x_edges_m
  coarse_cells = len(coarse_edges) - 1
  if (
    isinstance(fine_axial_cells, bool)
    or not isinstance(fine_axial_cells, int)
    or fine_axial_cells <= coarse_cells
    or fine_axial_cells % coarse_cells != 0
  ):
    raise ValueError('fine axial cells must be an integer refinement of coarse cells')
  ####
  ratio = fine_axial_cells // coarse_cells
  coarse_widths = tuple(
    right - left for left, right in zip(coarse_edges, coarse_edges[1:])
  )
  width = coarse_widths[0]
  if any(abs(value - width) > max(abs(width), 1.0) * 1.0e-12
         for value in coarse_widths):
    raise ValueError('coarse axial mesh must be uniform for state prolongation')
  ####

  radial_cells = coarse_result.request.source_profile.face_count
  fine_states = tuple(
    coarse_result.conservative_states_by_axial_radial_cell[
      (fine_axial_index // ratio) * radial_cells + radial_index
    ]
    for fine_axial_index in range(fine_axial_cells)
    for radial_index in range(radial_cells)
  )
  coarse_radii = coarse_result.contact_radii_by_axial_station_m
  fine_radii: list[float] = []
  for fine_station in range(fine_axial_cells + 1):
    coarse_station = fine_station / ratio
    left = min(int(coarse_station), coarse_cells)
    right = min(left + 1, coarse_cells)
    fraction = coarse_station - left
    fine_radii.append(
      coarse_radii[left] * (1.0 - fraction)
      + coarse_radii[right] * fraction
    )
  ####
  fine_radii[0] = coarse_result.request.source_profile.transverse_face_edges_m[-1]
  return tuple(fine_radii), fine_states
####


def run_diagnostic(
  *,
  radial_cells: int,
  radial_spacing: str,
  nozzle_axial_cells: int = 4,
  plume_axial_cells: int = 3,
  plume_length_m: float = 0.03,
  root_function_evaluations: int = 800,
  lip_expansion_initial_guess: bool = False,
) -> dict[str, object]:
  """Solve and independently report one matched nozzle/plume mesh case."""

  if (
    isinstance(nozzle_axial_cells, bool)
    or not isinstance(nozzle_axial_cells, int)
    or nozzle_axial_cells < 2
  ):
    raise ValueError('nozzle_axial_cells must be an integer of at least two')
  ####
  if (
    isinstance(plume_axial_cells, bool)
    or not isinstance(plume_axial_cells, int)
    or plume_axial_cells < 1
  ):
    raise ValueError('plume_axial_cells must be a positive integer')
  ####
  if isinstance(plume_length_m, bool):
    raise TypeError('plume_length_m must be a real length, not bool')
  ####
  length = float(plume_length_m)
  if not isfinite(length) or length <= 0.0:
    raise ValueError('plume_length_m must be finite and positive')
  ####
  if (
    isinstance(root_function_evaluations, bool)
    or not isinstance(root_function_evaluations, int)
    or root_function_evaluations < 1
  ):
    raise ValueError('root_function_evaluations must be a positive integer')
  ####
  if not isinstance(lip_expansion_initial_guess, bool):
    raise TypeError('lip_expansion_initial_guess must be a bool')
  ####

  nozzle_request = build_nozzle_request(
    radial_cells=radial_cells,
    radial_spacing=radial_spacing,
    nozzle_axial_cells=nozzle_axial_cells,
  )
  nozzle = solve_axisymmetric_nozzle_euler(nozzle_request)
  nozzle_report = {
    'status': nozzle.status.value,
    'iteration_count': nozzle.iteration_count,
    'normalized_field_residual': nozzle.normalized_field_residual,
    'global_balance_relative_residual': (
      nozzle.global_balance_relative_residual
    ),
    'minimum_outlet_axial_mach': nozzle.minimum_outlet_axial_mach,
    'maximum_relative_entropy_parameter_deviation': (
      nozzle.maximum_relative_entropy_parameter_deviation
    ),
    'max_wall_normal_velocity_fraction': nozzle.max_wall_normal_velocity_fraction,
    'solution_fingerprint': nozzle.solution_fingerprint,
    'global_coupling_verified': nozzle.global_coupling_verified,
    'production_claim_allowed': nozzle.production_claim_allowed,
  }
  mesh_report = {
    'radial_cells': radial_cells,
    'radial_spacing': radial_spacing,
    'radial_face_fractions': nozzle_request.radial_face_fractions,
    'nozzle_axial_cells': nozzle_axial_cells,
    'plume_axial_cells': plume_axial_cells,
    'plume_length_m': length,
  }
  if nozzle.status is not AxisymmetricNozzleEulerSolveStatus.CONVERGED_LOCAL:
    return {
      'model': 'axisymmetric-nozzle-plume-contact-diagnostic-v1',
      'mesh': mesh_report,
      'nozzle': nozzle_report,
      'plume': None,
      'interpretation': 'nozzle source did not converge locally; plume solve skipped',
      'production_claim_allowed': False,
    }
  ####

  source_profile = nozzle.to_exit_source_profile()
  characteristic_source_audit = audit_axisymmetric_characteristic_source_profile(
    source_profile
  )
  lip_seed = build_axisymmetric_free_jet_lip_expansion_seed(
    source_profile,
    ambient_pressure_Pa=101_325.0,
  )
  initial_contact_radii = None
  shape_seed_report: dict[str, object] = {
    'kind': 'source-profile-repeat-with-linear-5-percent-radius-growth',
    'used': False,
  }
  if lip_expansion_initial_guess:
    angle = lip_seed.target_flow_angle_rad
    if angle is None:
      return {
        'model': 'axisymmetric-nozzle-plume-contact-diagnostic-v1',
        'mesh': mesh_report,
        'nozzle': nozzle_report,
        'source_profile_fingerprint': source_profile.source_result_fingerprint,
        'characteristic_source_audit': characteristic_source_audit.as_report(),
        'lip_expansion_seed': lip_seed.as_report(),
        'plume': None,
        'plume_solver_error': (
          'lip expansion initial shape requires an available underexpanded seed'
        ),
        'production_claim_allowed': False,
      }
    ####
    if not (-0.5 * 3.141592653589793 < angle < 0.5 * 3.141592653589793):
      return {
        'model': 'axisymmetric-nozzle-plume-contact-diagnostic-v1',
        'mesh': mesh_report,
        'nozzle': nozzle_report,
        'source_profile_fingerprint': source_profile.source_result_fingerprint,
        'characteristic_source_audit': characteristic_source_audit.as_report(),
        'lip_expansion_seed': lip_seed.as_report(),
        'plume': None,
        'plume_solver_error': (
          'lip expansion angle is outside the single-valued downstream graph domain'
        ),
        'production_claim_allowed': False,
      }
    ####
    source_radius = source_profile.transverse_face_edges_m[-1]
    opening_slope = tan(angle)
    initial_contact_radii = tuple(
      source_radius + opening_slope * length * index / plume_axial_cells
      for index in range(plume_axial_cells + 1)
    )
    shape_seed_report = {
      'kind': 'straight-contact-from-local-prandtl-meyer-lip-angle',
      'used': True,
      'target_flow_angle_rad': angle,
      'target_flow_angle_deg': angle * 180.0 / 3.141592653589793,
      'initial_contact_radii_by_axial_station_m': initial_contact_radii,
      'optimizer_initial_guess_only': True,
    }
  ####
  plume_request = build_plume_request(
    source_profile,
    plume_axial_cells=plume_axial_cells,
    plume_length_m=length,
    contact_radii=initial_contact_radii,
  )
  try:
    plume = solve_axisymmetric_body_fitted_euler_coupled_root(
      plume_request,
      max_function_evaluations=root_function_evaluations,
      residual_tolerance=1.0e-8,
    )
  except ValueError as error:
    return {
      'model': 'axisymmetric-nozzle-plume-contact-diagnostic-v1',
      'mesh': mesh_report,
      'nozzle': nozzle_report,
      'lip_expansion_seed': lip_seed.as_report(),
      'characteristic_source_audit': characteristic_source_audit.as_report(),
      'initial_contact_shape_seed': shape_seed_report,
      'plume': None,
      'plume_solver_error': str(error),
      'source_profile_fingerprint': source_profile.source_result_fingerprint,
      'production_claim_allowed': False,
    }
  ####

  return {
    'model': 'axisymmetric-nozzle-plume-contact-diagnostic-v1',
    'mesh': mesh_report,
    'nozzle': nozzle_report,
    'source_profile_fingerprint': source_profile.source_result_fingerprint,
    'characteristic_source_audit': characteristic_source_audit.as_report(),
    'lip_expansion_seed': lip_seed.as_report(),
    'initial_contact_shape_seed': shape_seed_report,
    'plume': {
      'status': plume.status.value,
      'optimizer_success': plume.optimizer_success,
      'function_evaluation_count': plume.function_evaluation_count,
      'normalized_field_residual': plume.normalized_field_residual,
      'global_relative_balance_residual': plume.global_relative_balance_residual,
      'max_relative_contact_pressure_residual': (
        plume.max_relative_contact_pressure_residual
      ),
      'max_contact_normal_velocity_fraction': (
        plume.max_contact_normal_velocity_fraction
      ),
      'first_panel_contact_secant_angle_rad': atan2(
        plume.contact_radii_by_axial_station_m[1]
        - plume.contact_radii_by_axial_station_m[0],
        plume.request.x_edges_m[1] - plume.request.x_edges_m[0],
      ),
      'first_panel_secant_minus_lip_seed_angle_rad': (
        atan2(
          plume.contact_radii_by_axial_station_m[1]
          - plume.contact_radii_by_axial_station_m[0],
          plume.request.x_edges_m[1] - plume.request.x_edges_m[0],
        )
        - lip_seed.target_flow_angle_rad
        if lip_seed.target_flow_angle_rad is not None
        else None
      ),
      'contact_trace_audits': tuple(
        audit.as_report() for audit in plume.contact_trace_audits
      ),
      'source_profile_flux_replay_verified': (
        plume.final_residual.source_profile_flux_replay_verified
      ),
      'global_coupling_verified': plume.global_coupling_verified,
      'source_output_match_verified': plume.source_output_match_verified,
      'production_claim_allowed': plume.production_claim_allowed,
    },
    'interpretation': (
      'single local diagnostic; no global source/shock closure, external '
      'validation, or production eligibility is established'
    ),
    'production_claim_allowed': False,
  }
####


def run_axial_refinement_comparison(
  *,
  radial_cells: int,
  radial_spacing: str,
  nozzle_axial_cells: int = 4,
  coarse_plume_axial_cells: int = 3,
  fine_plume_axial_cells: int = 6,
  plume_length_m: float = 0.03,
  root_function_evaluations: int = 800,
) -> dict[str, object]:
  """Compare cold and coarse-to-fine warm starts on the same fine mesh.

  The nozzle is solved exactly once. Coarse, cold-fine, and warm-fine plume
  requests share that exact source profile, domain length, characteristic
  pressure outlet, and unchanged solver tolerances.
  """

  if (
    isinstance(nozzle_axial_cells, bool)
    or not isinstance(nozzle_axial_cells, int)
    or nozzle_axial_cells < 2
  ):
    raise ValueError('nozzle_axial_cells must be an integer of at least two')
  ####
  if (
    isinstance(coarse_plume_axial_cells, bool)
    or not isinstance(coarse_plume_axial_cells, int)
    or coarse_plume_axial_cells < 1
  ):
    raise ValueError('coarse_plume_axial_cells must be a positive integer')
  ####
  if (
    isinstance(fine_plume_axial_cells, bool)
    or not isinstance(fine_plume_axial_cells, int)
    or fine_plume_axial_cells <= coarse_plume_axial_cells
    or fine_plume_axial_cells % coarse_plume_axial_cells != 0
  ):
    raise ValueError(
      'fine plume axial cells must be an integer refinement of the coarse mesh'
    )
  ####
  if isinstance(plume_length_m, bool):
    raise TypeError('plume_length_m must be a real length, not bool')
  ####
  length = float(plume_length_m)
  if not isfinite(length) or length <= 0.0:
    raise ValueError('plume_length_m must be finite and positive')
  ####
  if (
    isinstance(root_function_evaluations, bool)
    or not isinstance(root_function_evaluations, int)
    or root_function_evaluations < 1
  ):
    raise ValueError('root_function_evaluations must be a positive integer')
  ####

  nozzle_request = build_nozzle_request(
    radial_cells=radial_cells,
    radial_spacing=radial_spacing,
    nozzle_axial_cells=nozzle_axial_cells,
  )
  nozzle = solve_axisymmetric_nozzle_euler(nozzle_request)
  nozzle_report = {
    'status': nozzle.status.value,
    'iteration_count': nozzle.iteration_count,
    'normalized_field_residual': nozzle.normalized_field_residual,
    'global_balance_relative_residual': (
      nozzle.global_balance_relative_residual
    ),
    'minimum_outlet_axial_mach': nozzle.minimum_outlet_axial_mach,
    'maximum_relative_entropy_parameter_deviation': (
      nozzle.maximum_relative_entropy_parameter_deviation
    ),
    'max_wall_normal_velocity_fraction': nozzle.max_wall_normal_velocity_fraction,
    'solution_fingerprint': nozzle.solution_fingerprint,
    'global_coupling_verified': nozzle.global_coupling_verified,
    'production_claim_allowed': nozzle.production_claim_allowed,
  }
  report: dict[str, object] = {
    'model': 'axisymmetric-nozzle-plume-axial-warm-start-comparison-v1',
    'mesh': {
      'radial_cells': radial_cells,
      'radial_spacing': radial_spacing,
      'radial_face_fractions': nozzle_request.radial_face_fractions,
      'nozzle_axial_cells': nozzle_axial_cells,
      'coarse_plume_axial_cells': coarse_plume_axial_cells,
      'fine_plume_axial_cells': fine_plume_axial_cells,
      'plume_length_m': length,
    },
    'nozzle': nozzle_report,
    'production_claim_allowed': False,
  }
  if nozzle.status is not AxisymmetricNozzleEulerSolveStatus.CONVERGED_LOCAL:
    report['interpretation'] = (
      'nozzle source did not converge locally; all plume solves skipped'
    )
    return report
  ####

  source_profile = nozzle.to_exit_source_profile()
  report['source_profile_fingerprint'] = (
    source_profile.source_result_fingerprint
  )
  report['characteristic_source_audit'] = (
    audit_axisymmetric_characteristic_source_profile(source_profile).as_report()
  )
  coarse_request = build_plume_request(
    source_profile,
    plume_axial_cells=coarse_plume_axial_cells,
    plume_length_m=length,
  )
  try:
    coarse_result = solve_axisymmetric_body_fitted_euler_coupled_root(
      coarse_request,
      max_function_evaluations=root_function_evaluations,
      residual_tolerance=1.0e-8,
    )
  except ValueError as error:
    report['coarse_solver_error'] = str(error)
    report['interpretation'] = 'coarse root failed before warm-start comparison'
    return report
  ####

  warm_radii, warm_states = prolong_coarse_guess_to_fine(
    coarse_result,
    fine_axial_cells=fine_plume_axial_cells,
  )
  fine_cold_request = build_plume_request(
    source_profile,
    plume_axial_cells=fine_plume_axial_cells,
    plume_length_m=length,
  )
  fine_warm_request = build_plume_request(
    source_profile,
    plume_axial_cells=fine_plume_axial_cells,
    plume_length_m=length,
    contact_radii=warm_radii,
    conservative_states=warm_states,
  )

  def solve_and_summarize(request: AxisymmetricBodyFittedPseudoTimeRequest):
    result = solve_axisymmetric_body_fitted_euler_coupled_root(
      request,
      max_function_evaluations=root_function_evaluations,
      residual_tolerance=1.0e-8,
    )
    return result, {
      'status': result.status.value,
      'optimizer_success': result.optimizer_success,
      'function_evaluation_count': result.function_evaluation_count,
      'normalized_field_residual': result.normalized_field_residual,
      'global_relative_balance_residual': (
        result.global_relative_balance_residual
      ),
      'max_relative_contact_pressure_residual': (
        result.max_relative_contact_pressure_residual
      ),
      'max_contact_normal_velocity_fraction': (
        result.max_contact_normal_velocity_fraction
      ),
      'source_profile_flux_replay_verified': (
        result.final_residual.source_profile_flux_replay_verified
      ),
      'contact_radii_by_axial_station_m': (
        result.contact_radii_by_axial_station_m
      ),
      'global_coupling_verified': result.global_coupling_verified,
      'production_claim_allowed': result.production_claim_allowed,
    }
  ####

  try:
    cold_result, cold_summary = solve_and_summarize(fine_cold_request)
    warm_result, warm_summary = solve_and_summarize(fine_warm_request)
  except ValueError as error:
    report['fine_solver_error'] = str(error)
    report['interpretation'] = 'fine root failed before cold/warm comparison completed'
    return report
  ####

  state_delta = tuple(
    warm_value - cold_value
    for warm_state, cold_state in zip(
      warm_result.conservative_states_by_axial_radial_cell,
      cold_result.conservative_states_by_axial_radial_cell,
    )
    for warm_value, cold_value in zip(warm_state, cold_state)
  )
  cold_state_values = tuple(
    value
    for state in cold_result.conservative_states_by_axial_radial_cell
    for value in state
  )
  state_delta_norm = sum(value * value for value in state_delta) ** 0.5
  cold_state_norm = sum(value * value for value in cold_state_values) ** 0.5
  cold_radii = cold_result.contact_radii_by_axial_station_m
  warm_final_radii = warm_result.contact_radii_by_axial_station_m
  report.update({
    'coarse_root': {
      'status': coarse_result.status.value,
      'function_evaluation_count': coarse_result.function_evaluation_count,
      'normalized_field_residual': coarse_result.normalized_field_residual,
      'global_relative_balance_residual': (
        coarse_result.global_relative_balance_residual
      ),
      'max_relative_contact_pressure_residual': (
        coarse_result.max_relative_contact_pressure_residual
      ),
      'source_profile_flux_replay_verified': (
        coarse_result.final_residual.source_profile_flux_replay_verified
      ),
      'production_claim_allowed': coarse_result.production_claim_allowed,
    },
    'fine_cold_start': cold_summary,
    'fine_coarse_warm_start': warm_summary,
    'warm_start': {
      'method': 'piecewise-constant-conservative-state-prolongation',
      'axial_refinement_ratio': (
        fine_plume_axial_cells // coarse_plume_axial_cells
      ),
      'same_source_fingerprint': (
        coarse_request.source_profile.source_result_fingerprint
        == fine_warm_request.source_profile.source_result_fingerprint
      ),
      'same_domain_and_outlet_contract': (
        fine_cold_request.x_edges_m == fine_warm_request.x_edges_m
        and fine_cold_request.outlet_boundary_mode
        is fine_warm_request.outlet_boundary_mode
        and fine_cold_request.outlet_static_pressure_Pa
        == fine_warm_request.outlet_static_pressure_Pa
        and fine_cold_request.relative_contact_pressure_tolerance
        == fine_warm_request.relative_contact_pressure_tolerance
      ),
      'final_state_relative_l2_difference': (
        state_delta_norm / max(cold_state_norm, 1.0e-300)
      ),
      'max_contact_radius_difference_m': max(
        abs(warm_value - cold_value)
        for warm_value, cold_value in zip(warm_final_radii, cold_radii)
      ),
    },
    'interpretation': (
      'cold and warm fine-mesh roots are independently solved against the '
      'same source, domain, outlet, and gates; any difference is root-seed '
      'sensitivity evidence, not physical acceptance'
    ),
  })
  return report
####


def _positive_int(text: str) -> int:
  try:
    value = int(text)
  except ValueError as error:
    raise argparse.ArgumentTypeError('must be an integer') from error
  ####
  if value < 1:
    raise argparse.ArgumentTypeError('must be positive')
  ####
  return value
####


def main(argv: Sequence[str] | None = None) -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--radial-cells', type=_positive_int, default=16)
  parser.add_argument(
    '--radial-spacing',
    choices=('uniform', 'contact-clustered'),
    default='contact-clustered',
  )
  parser.add_argument('--nozzle-axial-cells', type=_positive_int, default=4)
  parser.add_argument('--plume-axial-cells', type=_positive_int, default=3)
  parser.add_argument('--lip-expansion-initial-guess', action='store_true')
  parser.add_argument('--compare-axial-refinement', action='store_true')
  parser.add_argument('--source-audit-only', action='store_true')
  parser.add_argument('--coarse-plume-axial-cells', type=_positive_int, default=3)
  parser.add_argument('--plume-length-m', type=float, default=0.03)
  parser.add_argument('--root-function-evaluations', type=_positive_int, default=800)
  args = parser.parse_args(argv)
  if args.nozzle_axial_cells < 2:
    parser.error('--nozzle-axial-cells must be at least two')
  ####
  if args.radial_cells < 2:
    parser.error('--radial-cells must be at least two')
  ####
  if args.source_audit_only:
    if args.compare_axial_refinement or args.lip_expansion_initial_guess:
      parser.error(
        '--source-audit-only cannot be combined with refinement or lip-seed modes'
      )
    ####
    result = run_characteristic_source_audit(
      radial_cells=args.radial_cells,
      radial_spacing=args.radial_spacing,
      nozzle_axial_cells=args.nozzle_axial_cells,
    )
  elif args.compare_axial_refinement:
    if args.lip_expansion_initial_guess:
      parser.error(
        '--lip-expansion-initial-guess applies to single-case mode only'
      )
    ####
    if args.plume_axial_cells <= args.coarse_plume_axial_cells:
      parser.error(
        '--plume-axial-cells must exceed --coarse-plume-axial-cells '
        'in refinement-comparison mode'
      )
    ####
    result = run_axial_refinement_comparison(
      radial_cells=args.radial_cells,
      radial_spacing=args.radial_spacing,
      nozzle_axial_cells=args.nozzle_axial_cells,
      coarse_plume_axial_cells=args.coarse_plume_axial_cells,
      fine_plume_axial_cells=args.plume_axial_cells,
      plume_length_m=args.plume_length_m,
      root_function_evaluations=args.root_function_evaluations,
    )
  else:
    result = run_diagnostic(
      radial_cells=args.radial_cells,
      radial_spacing=args.radial_spacing,
      nozzle_axial_cells=args.nozzle_axial_cells,
      plume_axial_cells=args.plume_axial_cells,
      plume_length_m=args.plume_length_m,
      root_function_evaluations=args.root_function_evaluations,
      lip_expansion_initial_guess=args.lip_expansion_initial_guess,
    )
  ####
  print(json.dumps(result, indent=2))
####


if __name__ == '__main__':
  main()
####
