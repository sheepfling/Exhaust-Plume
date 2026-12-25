#!/usr/bin/env python3
"""Probe adaptive patch-Newton corrections from an exact retained nozzle state.

This offline research driver starts from the indexed NASA WIND terminal-state
report. It replays that state exactly, then expands a local finite-difference
patch around the full-field residual peak after every accepted counterfactual
step. It never advances the nozzle solver or changes production eligibility.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.moc.axisymmetric_nozzle_euler import (
  AxisymmetricNozzleEulerSolveRequest,
  AxisymmetricNozzleEulerSolveResult,
  AxisymmetricNozzleEulerSolveStatus,
  AxisymmetricNozzleInteriorReconstruction,
  AxisymmetricNozzleOutletTracePolicy,
  AxisymmetricNozzlePseudoTimeUpdate,
  AxisymmetricNozzleWallTracePolicy,
  _maximum_entropy_parameter_deviation,
  _normalized_nozzle_residual,
  _state_thermodynamics,
  evaluate_axisymmetric_nozzle_euler_residual,
)
if __package__ == 'scripts':
  from scripts.compare_axisymmetric_nozzle_wind_cells import (
    _make_contour,
    _terminal_patch_newton_response,
  )
else:
  from compare_axisymmetric_nozzle_wind_cells import (
    _make_contour,
    _terminal_patch_newton_response,
  )
####


_ROOT = Path(__file__).resolve().parents[1]
_SOURCE_REPORT = _ROOT / 'docs/validation/nasa_cdv_wind_32x16_reconstructed_wall_trace_patch_newton_local_explicit_20000_v1.json'
_REQUEST_REPORT = _ROOT / 'docs/validation/nasa_cdv_wind_32x16_reconstructed_wall_trace_patch_newton_sweep_local_explicit_20000_v1.json'
_RELAXATION_FACTORS = (1.0, 0.5, 0.25, 0.125, 0.0625, 0.03125, 0.015625, 0.0078125)


def _digest_states(states: tuple[tuple[float, ...], ...]) -> str:
  payload = json.dumps(states, separators=(',', ':')).encode('utf-8')
  return hashlib.sha256(payload).hexdigest()
####


def _make_request(source: dict[str, object], solver_request: dict[str, object]):
  request_data = source['terminal_state_snapshot']
  report_request = solver_request
  contour = _make_contour(source['reference_case_id'])
  if contour.geometry_fingerprint != report_request['contour_fingerprint']:
    raise ValueError('retained contour fingerprint differs from the source report')
  ####
  request = AxisymmetricNozzleEulerSolveRequest(
    contour=contour,
    gas=CaloricallyPerfectGas.dry_air(
      gamma=report_request['gas']['gamma']
    ),
    total_pressure_Pa=report_request['total_pressure_Pa'],
    total_temperature_K=report_request['total_temperature_K'],
    x_edges_m=tuple(report_request['x_edges_m']),
    radial_face_fractions=tuple(report_request['radial_face_fractions']),
    cfl_number=report_request['cfl_number'],
    max_iterations=report_request['max_iterations'],
    normalized_field_tolerance=report_request['normalized_field_tolerance'],
    global_balance_tolerance=report_request['global_balance_tolerance'],
    interior_rusanov_dissipation_scale=(
      report_request['interior_rusanov_dissipation_scale']
    ),
    interior_reconstruction=AxisymmetricNozzleInteriorReconstruction(
      report_request['interior_reconstruction']
    ),
    pseudo_time_update=AxisymmetricNozzlePseudoTimeUpdate.LOCAL_EXPLICIT,
    outlet_trace_policy=AxisymmetricNozzleOutletTracePolicy.RECONSTRUCTED,
    wall_trace_policy=AxisymmetricNozzleWallTracePolicy(
      report_request['wall_trace_policy']
    ),
  )
  states = tuple(
    tuple(float(value) for value in state)
    for state in request_data['conservative_states_by_axial_radial_cell']
  )
  if _digest_states(states) != request_data['conservative_states_sha256']:
    raise ValueError('retained conservative state digest does not match')
  ####
  return request, states
####


def _result_at_states(request, states):
  residual = evaluate_axisymmetric_nozzle_euler_residual(
    contour=request.contour,
    throat_boundary=request.throat_boundary,
    x_edges_m=request.x_edges_m,
    radial_face_fractions=request.radial_face_fractions,
    conservative_states_by_axial_radial_cell=states,
    interior_rusanov_dissipation_scale=(
      request.interior_rusanov_dissipation_scale
    ),
    interior_reconstruction=request.interior_reconstruction,
    outlet_trace_policy=request.outlet_trace_policy,
    wall_trace_policy=request.wall_trace_policy,
  )
  field = _normalized_nozzle_residual(residual)
  result = AxisymmetricNozzleEulerSolveResult(
    request=request,
    throat_boundary=request.throat_boundary,
    status=AxisymmetricNozzleEulerSolveStatus.MAX_ITERATIONS,
    iteration_count=0,
    residual_history=(field,),
    normalized_field_residual=field,
    global_balance_relative_residual=(
      residual.global_balance_relative_to_throat
    ),
    max_wall_normal_velocity_fraction=(
      residual.max_wall_normal_velocity_fraction
    ),
    minimum_outlet_axial_mach=min(residual.outlet_axial_mach_by_annulus),
    maximum_relative_entropy_parameter_deviation=(
      _maximum_entropy_parameter_deviation(residual)
    ),
    final_residual=residual,
    positivity_backtrack_count=0,
    quasi1d_seed_fingerprint=None,
  )
  return result
####


def _physical_state_audit(result):
  states = result.final_residual.conservative_states_by_axial_radial_cell
  thermodynamics = tuple(
    _state_thermodynamics(state, result.request.gas.gamma)
    for state in states
  )
  return {
    'conservative_state_count': len(states),
    'all_states_positive_density_and_pressure': all(
      state[0] > 0.0 and derived[3] > 0.0
      for state, derived in zip(states, thermodynamics, strict=True)
    ),
    'minimum_density_kg_m3': min(state[0] for state in states),
    'minimum_static_pressure_Pa': min(item[3] for item in thermodynamics),
    'maximum_relative_entropy_parameter_deviation': (
      _maximum_entropy_parameter_deviation(result.final_residual)
    ),
    'minimum_outlet_axial_mach': min(
      result.final_residual.outlet_axial_mach_by_annulus
    ),
    'maximum_wall_normal_velocity_fraction': (
      result.final_residual.max_wall_normal_velocity_fraction
    ),
    'positivity_limited_cell_count': (
      result.final_residual.positivity_limited_cell_count
    ),
    'global_balance_by_component': (
      result.final_residual.integrated_global_balance_by_component
    ),
  }
####


def _candidate_summaries(responses):
  fields = (
    'factor',
    'status',
    'normalized_field_residual',
    'global_balance_relative_residual',
    'global_max_merit',
    'global_l2_merit',
    'field_residual_peak',
  )
  return [
    {key: response[key] for key in fields if key in response}
    for response in responses
  ]
####


def _candidate_states(result, response, factor):
  radial_count = len(result.request.radial_face_fractions) - 1
  states = [list(state) for state in (
    result.final_residual.conservative_states_by_axial_radial_cell
  )]
  for axial_index, radial_index in response['target_cells_axial_major']:
    increments = response['correction_by_cell'][
      f'{axial_index},{radial_index}'
    ]
    flat_index = axial_index * radial_count + radial_index
    for component_index, name in enumerate((
      'density_kg_m3',
      'axial_momentum_kg_m2_s',
      'radial_momentum_kg_m2_s',
      'total_energy_density_j_m3',
    )):
      states[flat_index][component_index] += (
        factor * increments[name]['conservative_state_increment']
      )
    ####
  ####
  return tuple(tuple(state) for state in states)
####


def run_adaptive_probe(
  *,
  maximum_steps: int = 4,
  continuation_report_path: Path | None = None,
) -> dict[str, object]:
  source_bytes = _SOURCE_REPORT.read_bytes()
  request_bytes = _REQUEST_REPORT.read_bytes()
  source = json.loads(source_bytes)
  request_report = json.loads(request_bytes)
  request, states = _make_request(source, request_report['solver_request'])
  source_state = source['terminal_state_snapshot']
  initial_result = _result_at_states(request, states)
  if initial_result.solution_fingerprint != source['solution_fingerprint']:
    raise ValueError('retained terminal-state fingerprint does not replay')
  ####
  if (
    initial_result.normalized_field_residual
    != source['normalized_field_residual']
    or initial_result.global_balance_relative_residual
    != source['global_balance_relative_residual']
  ):
    raise ValueError('retained terminal-state residuals do not replay exactly')
  ####

  axial_count = len(request.x_edges_m) - 1
  radial_count = len(request.radial_face_fractions) - 1
  axial_start = max(0, axial_count - 8)
  radial_end = min(9, radial_count - 1)
  current = initial_result
  continuation_parent_sha256 = None
  if continuation_report_path is not None:
    parent_bytes = continuation_report_path.read_bytes()
    parent = json.loads(parent_bytes)
    if parent['terminal_solution_fingerprint'] != source['solution_fingerprint']:
      raise ValueError('continuation report belongs to another terminal solution')
    ####
    parent_states = tuple(
      tuple(float(value) for value in state)
      for state in parent['final_counterfactual_states_by_axial_radial_cell']
    )
    if _digest_states(parent_states) != parent[
      'final_counterfactual_state_sha256'
    ]:
      raise ValueError('continuation report state digest does not match')
    ####
    current = _result_at_states(request, parent_states)
    if (
      current.normalized_field_residual
      != parent['final_metrics']['normalized_field_residual']
      or current.global_balance_relative_residual
      != parent['final_metrics']['global_balance_relative_residual']
    ):
      raise ValueError('continuation report metrics do not replay')
    ####
    states = parent_states
    previous_axial = parent['steps'][-1]['patch_axial_indices']
    axial_start = max(0, previous_axial[0] - 4)
    radial_end = radial_count - 1
    continuation_parent_sha256 = hashlib.sha256(parent_bytes).hexdigest()
  ####
  starting_result = current
  starting_state_sha256 = _digest_states(states)
  steps = []

  for step_index in range(maximum_steps):
    peak_before = _terminal_patch_newton_response(
      current,
      axial_cell_indices=tuple(range(axial_start, axial_count)),
      radial_cell_indices=tuple(range(0, radial_end + 1)),
      finite_difference_relative_step=1.0e-6,
      relaxation_factors=_RELAXATION_FACTORS,
    )
    base_metrics = peak_before['global_metrics_before']
    candidates = [
      candidate for candidate in peak_before['relaxed_correction_responses']
      if candidate.get('status') == 'physical-candidate'
      and candidate['normalized_field_residual']
      < base_metrics['normalized_field_residual']
      and candidate['global_balance_relative_residual']
      < base_metrics['global_balance_relative_residual']
    ]
    if not candidates:
      expand_to_wall = radial_end < radial_count - 1
      steps.append({
        'step': step_index + 1,
        'status': (
          'expanded-patch-after-no-descent'
          if expand_to_wall else 'no-strict-two-metric-descent'
        ),
        'patch_axial_indices': list(range(axial_start, axial_count)),
        'patch_radial_indices': list(range(0, radial_end + 1)),
        'peak_before': base_metrics['field_residual_peak'],
        'metrics_before': {
          'normalized_field_residual': base_metrics['normalized_field_residual'],
          'global_balance_relative_residual': (
            base_metrics['global_balance_relative_residual']
          ),
        },
        'candidate_count': len(peak_before['relaxed_correction_responses']),
        'candidate_responses': _candidate_summaries(
          peak_before['relaxed_correction_responses']
        ),
        'jacobian_dimension': peak_before['jacobian_dimension'],
        'jacobian_numerical_rank': peak_before['jacobian_numerical_rank'],
        'jacobian_condition_number': peak_before['jacobian_condition_number'],
      })
      if expand_to_wall:
        radial_end = radial_count - 1
        continue
      ####
      if axial_start > 0:
        axial_start = max(0, axial_start - 4)
        continue
      ####
      break
    ####

    chosen = min(
      candidates,
      key=lambda item: (item['global_max_merit'], item['global_l2_merit']),
    )
    next_states = _candidate_states(current, peak_before, chosen['factor'])
    next_result = _result_at_states(request, next_states)
    if (
      next_result.normalized_field_residual
      != chosen['normalized_field_residual']
      or next_result.global_balance_relative_residual
      != chosen['global_balance_relative_residual']
    ):
      raise ValueError('selected correction metrics do not replay')
    ####
    peak_after = chosen['field_residual_peak']
    steps.append({
      'step': step_index + 1,
      'status': 'accepted-counterfactual-strict-two-metric-descent',
      'patch_axial_indices': list(range(axial_start, axial_count)),
      'patch_radial_indices': list(range(0, radial_end + 1)),
      'peak_before': base_metrics['field_residual_peak'],
      'jacobian_dimension': peak_before['jacobian_dimension'],
      'jacobian_numerical_rank': peak_before['jacobian_numerical_rank'],
      'jacobian_condition_number': peak_before['jacobian_condition_number'],
      'accepted_relaxation_factor': chosen['factor'],
      'metrics_before': {
        'normalized_field_residual': base_metrics['normalized_field_residual'],
        'global_balance_relative_residual': (
          base_metrics['global_balance_relative_residual']
        ),
      },
      'metrics_after': {
        'normalized_field_residual': next_result.normalized_field_residual,
        'global_balance_relative_residual': (
          next_result.global_balance_relative_residual
        ),
        'global_max_merit': chosen['global_max_merit'],
        'global_l2_merit': chosen['global_l2_merit'],
      },
      'physical_state_audit_after': _physical_state_audit(next_result),
      'peak_after': peak_after,
      'state_sha256_after': _digest_states(next_states),
    })
    current = next_result
    states = next_states
    axial_start = min(axial_start, max(0, peak_after['axial_cell_index'] - 5))
    radial_end = min(
      radial_count - 1,
      max(radial_end, peak_after['radial_cell_index'] + 1),
    )
  ####

  return {
    'model': 'axisymmetric-nozzle-adaptive-patch-newton-counterfactual-v1',
    'evidence_role': (
      'offline counterfactual; exact retained-state replay; no solver iteration '
      'or physical acceptance'
    ),
    'source_report': _SOURCE_REPORT.name,
    'source_report_sha256': hashlib.sha256(source_bytes).hexdigest(),
    'request_report': _REQUEST_REPORT.name,
    'request_report_sha256': hashlib.sha256(request_bytes).hexdigest(),
    'continuation_parent_report': (
      None if continuation_report_path is None
      else continuation_report_path.name
    ),
    'continuation_parent_report_sha256': continuation_parent_sha256,
    'terminal_solution_fingerprint': source['solution_fingerprint'],
    'terminal_state_snapshot_sha256': source_state['conservative_states_sha256'],
    'baseline_replay_matches_source_report': True,
    'solver_controls': source['solver_controls'],
    'mesh': {'axial_cells': axial_count, 'radial_cells': radial_count},
    'patch_strategy': (
      'start with the last eight axial cells and radial cells 0..9; after each '
      'accepted correction, expand upstream to include the axial peak minus '
      'five cells and radially through the peak plus one cell; retain all prior '
      'patch extent; if strict descent fails before the wall is included, '
      'expand to the full radial mesh and retry; if the full radial patch still '
      'fails, expand four axial cells upstream and retry'
    ),
    'acceptance_rule': (
      'accept only physical candidates that strictly lower both full-field '
      'normalized residual and global-balance relative residual; among them '
      'choose minimum global max merit, then minimum global L2 merit'
    ),
    'finite_difference_relative_step': 1.0e-6,
    'relaxation_factors': list(_RELAXATION_FACTORS),
    'maximum_steps': maximum_steps,
    'starting_state_sha256': starting_state_sha256,
    'source_terminal_metrics': {
      'normalized_field_residual': initial_result.normalized_field_residual,
      'global_balance_relative_residual': (
        initial_result.global_balance_relative_residual
      ),
    },
    'initial_metrics': {
      'normalized_field_residual': starting_result.normalized_field_residual,
      'global_balance_relative_residual': (
        starting_result.global_balance_relative_residual
      ),
    },
    'steps': steps,
    'final_counterfactual_states_by_axial_radial_cell': states,
    'final_counterfactual_state_sha256': _digest_states(states),
    'final_metrics': {
      'normalized_field_residual': current.normalized_field_residual,
      'global_balance_relative_residual': (
        current.global_balance_relative_residual
      ),
    },
    'final_physical_state_audit': _physical_state_audit(current),
    'driver_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    'solver_state_advanced': False,
    'source_output_match_verified': False,
    'global_coupling_verified': False,
    'production_claim_allowed': False,
    'claim_ceiling': (
      'adaptive local patch correction sensitivity only; no convergence, '
      'source, global coupling, or production claim'
    ),
  }
####


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--maximum-steps', type=int, default=4)
  parser.add_argument('--continue-from', type=Path)
  args = parser.parse_args()
  if args.maximum_steps < 1:
    parser.error('maximum-steps must be at least one')
  ####
  print(json.dumps(run_adaptive_probe(
    maximum_steps=args.maximum_steps,
    continuation_report_path=args.continue_from,
  ), indent=2))
####


if __name__ == '__main__':
  main()
####
