import importlib.util
from pathlib import Path
import sys

import pytest

from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocReflectedDomainCoupledEulerFreeBoundaryStatus,
  MocReflectedDomainCoupledEulerInletBoundaryMode,
  MocReflectedDomainCoupledEulerOutletBoundaryMode,
  build_reflected_domain_coupled_euler_free_boundary_request,
  build_moc_coupled_euler_continuation_initial_state_seed,
  solve_reflected_domain_coupled_euler_free_boundary,
)
from exhaust_plume.models.moc.field_continuation import (
  MocPhysicalFieldContinuationProfileRequest,
  build_moc_physical_field_continuation_profile,
)
from exhaust_plume.models.moc.global_coupled_downstream import (
  MocReflectedDomainGlobalCoupledDownstreamStatus,
  solve_reflected_domain_global_coupled_downstream,
)
from exhaust_plume.models.moc.physical_field_shock_front import (
  MocPhysicalFieldShockFrontConditionRequest,
  build_moc_physical_field_shock_front_condition,
)
from exhaust_plume.models.moc.transonic_interface import (
  MocTransonicShockInterfaceFieldPlacementRequest,
  build_moc_transonic_shock_interface_profile_from_field_placement,
)
from exhaust_plume.validation.moc_coupled_euler_free_boundary import (
  measure_reflected_domain_coupled_euler_free_boundary,
)
from exhaust_plume.validation.moc_coupled_euler_outlet_asymptotic_residual import (
  measure_moc_coupled_euler_outlet_asymptotic_residual,
)
from exhaust_plume.validation.moc_global_transonic_expansion_euler_inlet import (
  MocGlobalTransonicExpansionEulerInletRequest,
  build_global_transonic_expansion_euler_downstream_request,
  build_global_transonic_expansion_euler_inlet,
)

_helper_path = Path(__file__).with_name('test_reflected_domain.py')
_helper_spec = importlib.util.spec_from_file_location(
  '_coupled_euler_restart_seed_reflected_domain_helpers',
  _helper_path,
)
assert _helper_spec is not None and _helper_spec.loader is not None
test_reflected_domain = importlib.util.module_from_spec(_helper_spec)
sys.modules[_helper_spec.name] = test_reflected_domain
_helper_spec.loader.exec_module(test_reflected_domain)


def _solve_ambient_field(
  closure,
  *,
  length_m,
  axial_count,
  seed=None,
  outlet_static_pressure_Pa=None,
):
  ambient_pressure = closure.source_band.ambient_pressure_Pa
  assert ambient_pressure is not None
  return solve_reflected_domain_global_coupled_downstream(
    closure,
    reference_total_temperature_K=1500.0,
    ambient_pressure_Pa=ambient_pressure,
    downstream_length_m=length_m,
    axial_station_count=axial_count,
    axial_cell_count=axial_count,
    transverse_cell_count=4,
    max_pseudo_iterations=400,
    max_shape_iterations=12,
    inlet_boundary_mode=(
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY
    ),
    outlet_static_pressure_Pa=outlet_static_pressure_Pa,
    continuation_initial_state_seed=seed,
  )
####


def test_same_fidelity_restart_extends_domain_and_keeps_claims_closed():
  closure = test_reflected_domain._global_physical_closure_for_mixed_regime(9)
  baseline = _solve_ambient_field(
    closure,
    length_m=0.40,
    axial_count=32,
  )
  assert baseline.status is (
    MocReflectedDomainGlobalCoupledDownstreamStatus
    .CONVERGED_LOCAL_COUPLED_FIELD
  )
  assert baseline.coupled_field is not None
  seed = build_moc_coupled_euler_continuation_initial_state_seed(
    baseline.coupled_field
  )

  incompatible = _solve_ambient_field(
    closure,
    length_m=0.80,
    axial_count=32,
    seed=seed,
  )
  assert incompatible.coupled_field is not None
  assert incompatible.coupled_field.status is (
    MocReflectedDomainCoupledEulerFreeBoundaryStatus
    .INITIAL_STATE_SEED_FAILURE
  )
  assert incompatible.coupled_field.pseudo_iteration_count == 0
  assert incompatible.global_coupling_verified is False
  assert incompatible.production_claim_allowed is False

  changed_outlet = _solve_ambient_field(
    closure,
    length_m=0.80,
    axial_count=64,
    seed=seed,
    outlet_static_pressure_Pa=closure.source_band.ambient_pressure_Pa,
  )
  assert changed_outlet.coupled_field is not None
  assert changed_outlet.coupled_field.status is (
    MocReflectedDomainCoupledEulerFreeBoundaryStatus
    .INITIAL_STATE_SEED_FAILURE
  )
  assert changed_outlet.coupled_field.pseudo_iteration_count == 0
  assert 'outlet pressure does not match' in changed_outlet.coupled_field.message

  extended = _solve_ambient_field(
    closure,
    length_m=0.80,
    axial_count=64,
    seed=seed,
  )
  assert extended.status is (
    MocReflectedDomainGlobalCoupledDownstreamStatus
    .CONVERGED_LOCAL_COUPLED_FIELD
  )
  assert extended.coupled_field is not None
  field = extended.coupled_field
  assert field.converged
  assert field.continuation_initial_state_seed_consumed
  assert field.request is not None
  assert field.request.continuation_initial_state_seed is seed
  assert field.initial_state_source == seed.as_report()['model']
  assert field.initial_state_field_bound is False
  audit = measure_reflected_domain_coupled_euler_free_boundary(field)
  assert audit.converged
  assert audit.local_consistency_verified
  assert min(field.mach_by_cell[-4:]) > 1.0
  assert extended.global_coupling_verified is False
  assert extended.downstream_boundary_closure_verified is False
  assert extended.chain_promotion_blocked
  assert extended.production_claim_allowed is False
####


def test_same_fidelity_restart_preserves_explicit_ambient_outlet_target():
  closure = test_reflected_domain._global_physical_closure_for_mixed_regime(9)
  ambient_pressure = closure.source_band.ambient_pressure_Pa
  assert ambient_pressure is not None
  baseline = _solve_ambient_field(
    closure,
    length_m=0.20,
    axial_count=16,
    outlet_static_pressure_Pa=ambient_pressure,
  )
  assert baseline.status is (
    MocReflectedDomainGlobalCoupledDownstreamStatus
    .CONVERGED_LOCAL_COUPLED_FIELD
  )
  assert baseline.coupled_field is not None
  first_field = baseline.coupled_field
  assert first_field.request is not None
  assert first_field.request.outlet_static_pressure_Pa == ambient_pressure
  assert measure_reflected_domain_coupled_euler_free_boundary(
    first_field
  ).converged
  seed = build_moc_coupled_euler_continuation_initial_state_seed(first_field)
  assert seed.outlet_static_pressure_Pa == ambient_pressure
  assert seed.as_report()['outlet_static_pressure_Pa'] == ambient_pressure

  extended = None
  field = None
  for length_m, axial_count in (
    (0.25, 20),
    (0.30, 24),
    (0.35, 28),
    (0.40, 32),
  ):
    extended = _solve_ambient_field(
      closure,
      length_m=length_m,
      axial_count=axial_count,
      seed=seed,
      outlet_static_pressure_Pa=ambient_pressure,
    )
    assert extended.status is (
      MocReflectedDomainGlobalCoupledDownstreamStatus
      .CONVERGED_LOCAL_COUPLED_FIELD
    ), extended.message
    assert extended.coupled_field is not None
    field = extended.coupled_field
    assert field.converged
    assert field.continuation_initial_state_seed_consumed
    assert field.request is not None
    assert field.request.outlet_static_pressure_Pa == ambient_pressure
    audit = measure_reflected_domain_coupled_euler_free_boundary(field)
    assert audit.converged
    assert audit.local_consistency_verified
    assert audit.global_flux_balance_replay_verified
    assert audit.global_net_conservation_verified
    seed = build_moc_coupled_euler_continuation_initial_state_seed(field)
  ####

  assert extended is not None
  assert field is not None
  outlet = measure_moc_coupled_euler_outlet_asymptotic_residual(field)
  assert outlet.pressure_target_Pa == ambient_pressure
  assert len(outlet.pressure_residual_Pa) == 4
  assert outlet.maximum_absolute_pressure_relative_residual is not None
  assert outlet.maximum_absolute_pressure_relative_residual < 0.1
  assert min(field.mach_by_cell) > 1.0
  assert extended.global_coupling_verified is False
  assert extended.downstream_boundary_closure_verified is False
  assert extended.chain_promotion_blocked
  assert extended.production_claim_allowed is False
####


def test_physical_field_restart_binds_the_expanded_coupled_inlet_and_extends_domain():
  closure = test_reflected_domain._global_physical_closure_for_mixed_regime(9)
  assert closure.global_euler is not None
  assert closure.global_euler.physical_field is not None
  physical_field = closure.global_euler.physical_field.field
  assert physical_field is not None
  placement = build_moc_transonic_shock_interface_profile_from_field_placement(
    MocTransonicShockInterfaceFieldPlacementRequest(
      field=physical_field,
      boundary_margin_fraction=0.1,
    )
  )
  assert placement.converged
  continuation = build_moc_physical_field_continuation_profile(
    MocPhysicalFieldContinuationProfileRequest(
      field=physical_field,
      sample_points_m=placement.sample_points_m,
    )
  )
  assert continuation.converged
  assert continuation.profile is not None
  shock_front = build_moc_physical_field_shock_front_condition(
    MocPhysicalFieldShockFrontConditionRequest(
      continuation_profile=continuation,
      condition_id='test-expanded-physical-field-restart-inlet',
    )
  )
  assert shock_front.converged
  assert shock_front.coupled_inlet_profile is not None
  assert shock_front.coupled_inlet_profile.upper_ordinate_m > (
    continuation.profile.upper_ordinate_m
  )

  mixed_request = test_reflected_domain.build_reflected_domain_mixed_regime_boundary_request(
    closure
  )
  inlet_mode = (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY
  )
  common = {
    'reference_total_temperature_K': 1500.0,
    'transverse_cell_count': 4,
    'max_pseudo_iterations': 1200,
    'max_shape_iterations': 12,
    'inlet_boundary_mode': inlet_mode,
    'physical_field_continuation_profile': continuation,
    'physical_field_shock_front_condition': shock_front,
  }
  baseline = solve_reflected_domain_coupled_euler_free_boundary(
    build_reflected_domain_coupled_euler_free_boundary_request(
      mixed_request,
      axial_cell_count=8,
      downstream_length_m=0.2,
      **common,
    )
  )
  assert baseline.local_physical_closure_verified
  baseline_audit = measure_reflected_domain_coupled_euler_free_boundary(
    baseline
  )
  assert baseline_audit.converged
  seed = build_moc_coupled_euler_continuation_initial_state_seed(baseline)
  assert seed.inlet_height_m == pytest.approx(
    shock_front.coupled_inlet_profile.upper_ordinate_m
    - shock_front.coupled_inlet_profile.lower_ordinate_m
  )

  axial_count = 35
  downstream_length_m = axial_count * seed.axial_spacing_m
  extended = solve_reflected_domain_coupled_euler_free_boundary(
    build_reflected_domain_coupled_euler_free_boundary_request(
      mixed_request,
      axial_cell_count=axial_count,
      downstream_length_m=downstream_length_m,
      continuation_initial_state_seed=seed,
      **common,
    )
  )
  audit = measure_reflected_domain_coupled_euler_free_boundary(extended)
  assert extended.local_physical_closure_verified
  assert extended.continuation_initial_state_seed_consumed
  assert extended.initial_state_source == seed.as_report()['model']
  assert extended.initial_state_field_bound is False
  assert extended.x_stations_m[-1] > max(
    node.point_m[0] for node in physical_field.nodes
  )
  assert audit.converged
  assert audit.local_consistency_verified
  assert audit.global_flux_balance_replay_verified
  assert audit.global_net_conservation_verified
  assert extended.canonical_free_boundary_verified is False
  assert extended.downstream_boundary_closure_verified is False
  assert extended.production_claim_allowed is False
####


def test_same_fidelity_restart_extends_exact_source_fan_domain():
  closure = test_reflected_domain._global_physical_closure_for_mixed_regime()
  ambient_pressure = closure.source_band.ambient_boundary.ambient_pressure_Pa
  assert ambient_pressure is not None
  closure_request = test_reflected_domain.MocReflectedDomainGlobalTransonicClosureRequest(
    closure=closure,
    reference_total_temperature_K=1500.0,
    ambient_pressure_Pa=ambient_pressure,
    axial_cell_count=8,
    transverse_cell_count=8,
    max_pseudo_iterations=400,
    max_shape_iterations=8,
  )
  closure_result = test_reflected_domain.run_reflected_domain_global_transonic_closure(
    closure_request
  )
  assert closure_result.expansion_attempt is not None
  fan = closure_result.expansion_attempt.source_expansion_fan
  assert fan is not None
  axis_x = tuple(point[0] for point in fan.centerline_points_m)
  inlet = build_global_transonic_expansion_euler_inlet(
    MocGlobalTransonicExpansionEulerInletRequest(
      closure_result=closure_result,
      cross_section_x_m=axis_x[0] + 0.25 * (axis_x[-1] - axis_x[0]),
      transverse_cell_count=8,
    )
  )
  assert inlet.converged

  source_request = build_global_transonic_expansion_euler_downstream_request(
    inlet,
    downstream_length_m=0.05,
    axial_cell_count=6,
    outlet_boundary_mode=(
      MocReflectedDomainCoupledEulerOutletBoundaryMode.PRESSURE_GHOST_RUSANOV
    ),
    shape_relaxation=0.15,
    pressure_shape_relaxation=0.10,
    max_pseudo_iterations=1200,
    max_shape_iterations=36,
  )
  source_field = solve_reflected_domain_coupled_euler_free_boundary(
    source_request
  )
  assert source_field.converged, source_field.message
  assert source_field.request is source_request
  source_audit = measure_reflected_domain_coupled_euler_free_boundary(
    source_field
  )
  assert source_audit.converged
  assert source_audit.local_consistency_verified
  assert source_audit.source_expansion_fan_inlet_profile_verified

  seed = build_moc_coupled_euler_continuation_initial_state_seed(source_field)
  assert seed.inlet_boundary_mode == (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_SOURCE_EXPANSION_FAN_PROFILE.name
  )
  assert seed.source_expansion_fan_inlet_fingerprint is not None
  assert seed.physical_field_profile_fingerprint is None
  assert seed.shock_front_condition_fingerprint is None
  assert seed.outlet_static_pressure_Pa == ambient_pressure

  extended_request = build_global_transonic_expansion_euler_downstream_request(
    inlet,
    downstream_length_m=0.10,
    axial_cell_count=12,
    outlet_boundary_mode=(
      MocReflectedDomainCoupledEulerOutletBoundaryMode.PRESSURE_GHOST_RUSANOV
    ),
    shape_relaxation=0.15,
    pressure_shape_relaxation=0.10,
    max_pseudo_iterations=1200,
    max_shape_iterations=36,
    continuation_initial_state_seed=seed,
  )
  extended = solve_reflected_domain_coupled_euler_free_boundary(
    extended_request
  )
  assert extended.status is (
    MocReflectedDomainCoupledEulerFreeBoundaryStatus
    .CONVERGED_LOCAL_PHYSICAL_CLOSURE
  ), extended.message
  assert extended.continuation_initial_state_seed_consumed
  assert extended.initial_state_field_bound is False
  assert extended.initial_state_source == seed.as_report()['model']
  assert extended.inlet_boundary_conservative_states_by_face == (
    source_field.inlet_boundary_conservative_states_by_face
  )
  assert extended.request is extended_request
  audit = measure_reflected_domain_coupled_euler_free_boundary(extended)
  assert audit.converged
  assert audit.local_consistency_verified
  assert audit.global_flux_balance_replay_verified
  assert audit.global_net_conservation_verified
  assert extended.canonical_free_boundary_verified is False
  assert extended.production_claim_allowed is False

  for downstream_length, axial_cell_count in ((0.15, 18), (0.20, 24)):
    continuation_seed = (
      build_moc_coupled_euler_continuation_initial_state_seed(extended)
    )
    continuation_request = (
      build_global_transonic_expansion_euler_downstream_request(
        inlet,
        downstream_length_m=downstream_length,
        axial_cell_count=axial_cell_count,
        outlet_boundary_mode=(
          MocReflectedDomainCoupledEulerOutletBoundaryMode.PRESSURE_GHOST_RUSANOV
        ),
        shape_relaxation=0.15,
        pressure_shape_relaxation=0.10,
        max_pseudo_iterations=2400,
        max_shape_iterations=36,
        continuation_initial_state_seed=continuation_seed,
      )
    )
    continued = solve_reflected_domain_coupled_euler_free_boundary(
      continuation_request
    )
    assert continued.status is (
      MocReflectedDomainCoupledEulerFreeBoundaryStatus
      .CONVERGED_LOCAL_PHYSICAL_CLOSURE
    ), continued.message
    assert continued.continuation_initial_state_seed_consumed
    assert continued.inlet_boundary_states_consumed
    assert continued.inlet_boundary_conservative_states_by_face == (
      source_field.inlet_boundary_conservative_states_by_face
    )
    assert continued.request is continuation_request
    assert continuation_request.outlet_static_pressure_Pa == pytest.approx(
      ambient_pressure
    )
    continued_audit = measure_reflected_domain_coupled_euler_free_boundary(
      continued
    )
    assert continued_audit.converged
    assert continued_audit.local_consistency_verified
    assert continued_audit.global_flux_balance_replay_verified
    assert continued_audit.global_net_conservation_verified
    assert max(continued.mach_by_cell) < 2.0
    assert continued.production_claim_allowed is False
    extended = continued
  ####

  other_inlet = build_global_transonic_expansion_euler_inlet(
    MocGlobalTransonicExpansionEulerInletRequest(
      closure_result=closure_result,
      cross_section_x_m=axis_x[0] + 0.40 * (axis_x[-1] - axis_x[0]),
      transverse_cell_count=8,
    )
  )
  assert other_inlet.converged
  mismatched_request = build_global_transonic_expansion_euler_downstream_request(
    other_inlet,
    downstream_length_m=0.10,
    axial_cell_count=12,
    outlet_boundary_mode=(
      MocReflectedDomainCoupledEulerOutletBoundaryMode.PRESSURE_GHOST_RUSANOV
    ),
    max_pseudo_iterations=1200,
    max_shape_iterations=36,
    continuation_initial_state_seed=seed,
  )
  mismatched = solve_reflected_domain_coupled_euler_free_boundary(
    mismatched_request
  )
  assert mismatched.status is (
    MocReflectedDomainCoupledEulerFreeBoundaryStatus.INITIAL_STATE_SEED_FAILURE
  )
  assert mismatched.pseudo_iteration_count == 0
  assert 'exact source-fan inlet does not match' in mismatched.message
####


def test_restart_seed_rejects_unconverged_source_result():
  closure = test_reflected_domain._global_physical_closure_for_mixed_regime(9)
  failed = _solve_ambient_field(
    closure,
    length_m=0.80,
    axial_count=64,
  )
  assert failed.coupled_field is not None
  assert not failed.coupled_field.converged
  with pytest.raises(ValueError, match='locally converged'):
    build_moc_coupled_euler_continuation_initial_state_seed(
      failed.coupled_field
    )
  ####
####


@pytest.mark.parametrize('sample_count', (7, 9))
def test_same_fidelity_restart_chain_preserves_parent_seed_lineage(sample_count):
  closure = test_reflected_domain._global_physical_closure_for_mixed_regime(
    sample_count
  )
  baseline = _solve_ambient_field(
    closure,
    length_m=0.40,
    axial_count=32,
  )
  assert baseline.status is (
    MocReflectedDomainGlobalCoupledDownstreamStatus
    .CONVERGED_LOCAL_COUPLED_FIELD
  )
  assert baseline.coupled_field is not None
  seed_40_cm = build_moc_coupled_euler_continuation_initial_state_seed(
    baseline.coupled_field
  )
  assert seed_40_cm.source_parent_seed_fingerprint is None

  at_60_cm = _solve_ambient_field(
    closure,
    length_m=0.60,
    axial_count=48,
    seed=seed_40_cm,
  )
  assert at_60_cm.status is (
    MocReflectedDomainGlobalCoupledDownstreamStatus
    .CONVERGED_LOCAL_COUPLED_FIELD
  )
  assert at_60_cm.coupled_field is not None
  field_60_cm = at_60_cm.coupled_field
  assert field_60_cm.continuation_initial_state_seed_consumed
  assert field_60_cm.request is not None
  assert field_60_cm.request.continuation_initial_state_seed is seed_40_cm
  assert field_60_cm.initial_state_field_bound is False
  audit_60_cm = measure_reflected_domain_coupled_euler_free_boundary(field_60_cm)
  assert audit_60_cm.converged

  seed_60_cm = build_moc_coupled_euler_continuation_initial_state_seed(
    field_60_cm
  )
  assert seed_60_cm.source_parent_seed_fingerprint == seed_40_cm.fingerprint
  assert (
    seed_60_cm.physical_field_profile_fingerprint
    == seed_40_cm.physical_field_profile_fingerprint
  )
  assert (
    seed_60_cm.shock_front_condition_fingerprint
    == seed_40_cm.shock_front_condition_fingerprint
  )

  at_80_cm = _solve_ambient_field(
    closure,
    length_m=0.80,
    axial_count=64,
    seed=seed_60_cm,
  )
  assert at_80_cm.status is (
    MocReflectedDomainGlobalCoupledDownstreamStatus
    .CONVERGED_LOCAL_COUPLED_FIELD
  )
  assert at_80_cm.coupled_field is not None
  field_80_cm = at_80_cm.coupled_field
  assert field_80_cm.continuation_initial_state_seed_consumed
  assert field_80_cm.request is not None
  assert field_80_cm.request.continuation_initial_state_seed is seed_60_cm
  audit_80_cm = measure_reflected_domain_coupled_euler_free_boundary(field_80_cm)
  assert audit_80_cm.converged
  seed_80_cm = build_moc_coupled_euler_continuation_initial_state_seed(
    field_80_cm
  )
  assert seed_80_cm.source_parent_seed_fingerprint == seed_60_cm.fingerprint

  assert at_80_cm.global_coupling_verified is False
  assert at_80_cm.downstream_boundary_closure_verified is False
  assert at_80_cm.chain_promotion_blocked
  assert at_80_cm.production_claim_allowed is False
####
