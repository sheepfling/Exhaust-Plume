"""Local WP3 checks. These synthetic flow fixtures admit no operating groups."""

from __future__ import annotations

from math import isfinite, tan

from exhaust_plume.models.moc import (
  CharacteristicState,
  MocBoundedUpstreamFieldSource,
  MocChainContinuationPolicy,
  MocTerminalReflectionPatchAmbientClosureChainReference,
  assemble_euler_ambient_attachment_patch,
  assemble_euler_ambient_physical_field,
  continue_euler_ambient_attachment_reflection,
  fit_euler_consistent_shock_boundary,
  march_euler_ambient_boundary,
  plan_first_cell_geometry_owned_research_chain,
  solve_attached_compression_to_turn,
  solve_euler_ambient_first_wedge_characteristic_remesh,
  solve_euler_ambient_first_wedge_entropy_carry,
  solve_euler_ambient_first_wedge_entropy_characteristic_field,
  solve_first_cell_geometry_owned_candidate,
  solve_reflected_domain_global_physical_closure,
)
from exhaust_plume.validation import (
  measure_first_cell_geometry_owned_candidate,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_field,
  measure_moc_physical_field_euler_audit,
)
from scripts.validate_moc_primitives import _euler_ambient_physical_field_fixture


def _row(gate, case, n, audit, limit, verified, result, *, status=None):
  if result.production_claim_allowed or not result.chain_promotion_blocked:
    raise ValueError(f'Review changed claim boundary for {case} at {n} samples')
  ####
  error = audit.maximum_cell_euler_residual if audit is not None else None
  if error is not None and (not isfinite(error) or error < 0):
    raise ValueError(f'Invalid residual for {case} at {n} samples')
  ####
  # Classify from the unrounded independent audit. Round only for publication.
  passed = verified and error is not None and error < limit
  return dict(
    gate=gate, case=case, samples=n,
    max_cell_euler_residual='' if error is None else format(error, '.2g' if error < 1e-10 else '.4g'),
    limit=f'{limit:g}', local_check='pass' if passed else 'open',
    solver_status=status or result.status.value, production_allowed='no',
  )
####


def _incident(point):
  return CharacteristicState(x_m=point[0], y_m=point[1], theta_rad=0.2, mach=2.0, gamma=1.4)
####


def _uniform(n, depth):
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0, gamma=1.4, upstream_pressure_Pa=100000.0, target_turn_rad=0.2,
  )
  if compression.beta_rad is None or compression.downstream_pressure_Pa is None:
    raise ValueError('Missing uniform shock reference')
  ####
  slope = tan(0.2 - compression.beta_rad)
  step = depth / (n - 1)
  return tuple((0.5 + i * (-step / slope), 0.5 - i * step) for i in range(n)), compression.downstream_pressure_Pa
####


def _first_cell(n):
  source = MocBoundedUpstreamFieldSource(
    state_at=_incident, static_pressure_at=lambda _point: 100000.0,
    model='uniform-axial-reference', domain_x_extent_m=(0.0, 10.0),
    domain_y_extent_m=(0.0, 0.5), upstream_coupling_verified=True,
  )
  points, pressure = _uniform(n, 0.5)
  result = solve_first_cell_geometry_owned_candidate(source, points, pressure)
  audit = None if result.field is None else measure_moc_physical_field_euler_audit(
    result.field, cell_residual_tolerance=1e-7,
  )
  verified = (
    result.local_physical_closure_verified and measure_first_cell_geometry_owned_candidate(result).converged
    and audit is not None and audit.local_euler_consistency_verified
  )
  return result, _row('WP3-A', 'Uniform axial first cell', n, audit, 1e-7, verified, result)
####


def _chain(n, seed):
  planner = plan_first_cell_geometry_owned_research_chain(
    seed, start_x_m=0.5, end_x_m=8.0,
    reference=MocTerminalReflectionPatchAmbientClosureChainReference(
      total_cell_count=3, sample_count=n, compression_turn_sign=-1,
    ),
    policy=MocChainContinuationPolicy(max_cells=4, require_state_carry=True),
  )
  audits = [
    measure_moc_physical_field_euler_audit(field, cell_residual_tolerance=1e-7)
    for field in planner.physical_fields
  ]
  connected = (
    len(audits) == 3 and planner.research_audit_accepted
    and planner.handoff_links_verified and planner.cell_count == 3
  )
  verified = connected and all(a.local_euler_consistency_verified for a in audits)
  worst = max(audits, key=lambda a: a.maximum_cell_euler_residual or 0.0) if connected else None
  status = 'incomplete_chain' if worst is None else worst.status.value
  return _row('WP3-R', 'Three-cell reflected chain', n, worst, 1e-7, verified, planner, status=status)
####


def _reflected(n):
  # The reflected solve starts from a short incident segment, above the axis.
  points, _ = _uniform(n, 0.1)
  shock = fit_euler_consistent_shock_boundary(
    tuple(map(_incident, points)), (100000.0,) * n, points, (0.0,) * n,
  )
  patch = assemble_euler_ambient_attachment_patch(
    shock, march_euler_ambient_boundary(shock, shock.downstream_static_pressure_Pa[0]),
  )
  band = continue_euler_ambient_attachment_reflection(patch).alternating_source_band
  if band is None:
    raise ValueError(f'Missing reflected source band at {n} samples')
  ####
  result = solve_reflected_domain_global_physical_closure(
    band, outer_source_indices=(0,), target_centerline_indices=(1,),
    compression_amplitude_lower_rad=0.0002, compression_amplitude_upper_rad=0.001,
    compression_envelope_skews=(0.0,), compression_turn_sign=-1,
    sample_count=n, shock_angle_tolerance_rad=0.02,
  )
  audit = result.field_audit
  verified = (
    result.physical_closure_verified and result.streamline_total_pressure_transport_verified
    and audit is not None and audit.local_consistency_verified
  )
  return _row('WP3-A', 'Weak reflected terminal', n, audit, 1e-7, verified, result)
####


def _entropy(n):
  shock = _euler_ambient_physical_field_fixture(n)
  source = assemble_euler_ambient_physical_field(shock, shock.downstream_static_pressure_Pa[0])
  remesh = solve_euler_ambient_first_wedge_characteristic_remesh(source)
  trial = solve_euler_ambient_first_wedge_entropy_carry(remesh)
  result = solve_euler_ambient_first_wedge_entropy_characteristic_field(trial)
  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_field(result)
  verified = (
    result.converged and audit.converged and audit.solver_status_consistent
    and audit.characteristic_geometry_verified and audit.variable_entropy_compatibility_verified
    and audit.pressure_lineage_verified
  )
  return _row('WP3-B', 'Variable-entropy first wedge', n, audit, 0.01, verified, result)
####


def run_first_cell_checks():
  seeds = {n: _first_cell(n) for n in (9, 17, 33)}
  return [
    *(row for _, row in seeds.values()),
    *(_reflected(n) for n in seeds),
    *(_entropy(n) for n in seeds),
    *(_chain(n, seed) for n, (seed, _) in seeds.items()),
  ]
####
