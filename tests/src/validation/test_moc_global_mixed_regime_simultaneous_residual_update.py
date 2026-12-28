from __future__ import annotations

import pytest

from exhaust_plume.validation import (
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS,
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS,
  FRONTIER_RESIDUAL_COMPONENT_UNITS,
  MocReflectedDomainGlobalMixedRegimeFrontierResidualPacket,
  MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn,
  MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAuditStatus,
  MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult,
  MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveStatus,
  MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest,
  MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus,
  audit_reflected_domain_global_mixed_regime_simultaneous_residual_update,
  run_reflected_domain_global_mixed_regime_simultaneous_residual_update,
)
from exhaust_plume.validation.moc_global_mixed_regime_simultaneous_residual_update import (
  _normal_system_residual,
  _realize_state_profile_gain,
  _solve_regularized_coefficients,
)


_CHANNEL_COUNT = len(
  MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_CHANNELS
)
_SOURCE_FINGERPRINT = 'a' * 64


def _baseline() -> tuple[float, ...]:
  return (1.0,) * _CHANNEL_COUNT
####


def _packet() -> MocReflectedDomainGlobalMixedRegimeFrontierResidualPacket:
  return MocReflectedDomainGlobalMixedRegimeFrontierResidualPacket(
    case_id='simultaneous-update-fixture',
    sample_start_index=0,
    source_closure_fingerprint=_SOURCE_FINGERPRINT,
    point_m=((0.0, 0.0), (1.0, 0.1)),
    sample_indices=(0, 1),
    signed_mass_flux_residuals_kg_m2_s=(1.0, -1.0),
    signed_normal_momentum_residuals_Pa=(2.0, -2.0),
    signed_tangential_momentum_residuals_Pa=(0.5, -0.5),
    signed_energy_flux_residuals_W_m2=(3.0, -3.0),
    signed_entropy_proxy_flux_residuals=(1.0, -1.0),
    component_residuals=((1.0,) * 5, (1.0,) * 5),
    component_tolerance=1.0,
  )
####


def _request(
  *,
  direction_mode: str = 'signed-frontier',
  use_physical_centerline_boundary_equation: bool = False,
) -> MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest:
  baseline = _baseline()
  second_response = tuple(
    0.50 if index < 16 else 0.90
    for index in range(_CHANNEL_COUNT)
  )
  columns = (
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id='normal.probe-0',
      update_mode='normal',
      displacement_m=(1.0e-5, -2.0e-5),
      baseline_residual_vector=baseline,
      response_residual_vector=(0.75,) * _CHANNEL_COUNT,
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      probe_index=0,
    ),
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id='attachment-tangent.probe-1',
      update_mode='attachment-tangent',
      displacement_m=(-2.0e-6,),
      baseline_residual_vector=baseline,
      response_residual_vector=second_response,
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      probe_index=1,
    ),
  )
  return MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest(
    baseline_residual_vector=baseline,
    response_columns=columns,
    source_closure_fingerprint=_SOURCE_FINGERPRINT,
    frontier_packet=_packet(),
    geometry_direction_mode=direction_mode,
    signed_frontier_component_weights=(1.0,) * 5,
    signed_frontier_component_scales=(1.0,) * 5,
    regularization=1.0e-8,
    coefficient_limit=1.0,
    use_physical_centerline_boundary_equation=(
      use_physical_centerline_boundary_equation
    ),
  )
####


@pytest.mark.parametrize(('lower', 'upper', 'expected'), [
  ((0., 0.), (1., .25), (.75/1.1, .25)),
  ((.25, 0.), (1., 1.), (.25, 1.75/2.1)),
  ((0., .25), (1., .25), (.75/1.1, .25)),
  ((.75, .25), (.75, .25), (.75, .25)),
])
def test_a_bound_on_one_response_requires_resolving_the_other(lower, upper, expected):
  # Minimize (1-x-y)^2 + (1-y)^2 + .1 (x^2 + y^2). With y fixed at
  # .25 the stationary x is .75/1.1, and with x fixed at .25 the
  # stationary y is 1.75/2.1. Clamping an unconstrained fit fails both.
  baseline = (1., 1.)
  deltas = ((-1., 0.), (-1., -1.))
  coefficients, residual = _solve_regularized_coefficients(baseline, deltas, .1, upper, lower)
  assert coefficients == pytest.approx(expected, abs=2.e-14)
  assert all(a <= x <= b for a, x, b in zip(lower, coefficients, upper, strict=True))
  assert residual == pytest.approx(_normal_system_residual(baseline, deltas, .1, expected))
####


def test_simultaneous_update_consumes_all_declared_frontier_channels() -> None:
  request = _request()

  assert request.frontier_direction_residuals == pytest.approx((7.5, -7.5))
  assert request.as_report()['signed_frontier_component_units'] == (
    FRONTIER_RESIDUAL_COMPONENT_UNITS
  )

  result = run_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    request
  )

  assert result.status is (
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus
    .CONVERGED_RESEARCH_SIMULTANEOUS_UPDATE
  )
  assert result.converged
  assert result.admitted
  assert result.response_rank == 2
  assert result.componentwise_non_worsening
  assert result.strict_component_descent
  assert result.proposal is not None
  assert result.proposal.predicted_nonnegative
  assert result.proposal.bounded
  assert result.proposal.worsening_channel_indices == ()
  assert result.proposal.maximum_worsening == 0.0
  assert result.proposal.strict_descent_channel_indices
  assert result.global_coupling_verified is False
  assert result.canonical_free_boundary_verified is False
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False
####


def test_simultaneous_update_preserves_the_physical_channel_contract() -> None:
  request = _request(use_physical_centerline_boundary_equation=True)

  result = run_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    request
  )

  assert request.residual_channel_names == (
    MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS
  )
  assert result.physical_centerline_boundary_equation_requested
  assert result.as_report()['channel_names'] == (
    MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS
  )
  assert result.proposal is not None
  assert result.proposal.physical_centerline_boundary_equation_requested
  assert result.proposal.as_report()['channel_names'] == (
    MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_FULL_RESIDUAL_VECTOR_PHYSICAL_CHANNELS
  )
  assert result.proposal.worsening_channel_names == ()
####


def test_simultaneous_update_honors_per_control_dimensioned_bounds() -> None:
  baseline = (1.0,) * _CHANNEL_COUNT
  column = MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
    control_id='normal.small-dimensioned-probe',
    update_mode='normal',
    displacement_m=(1.0e-7,),
    baseline_residual_vector=baseline,
    response_residual_vector=(0.9,) * _CHANNEL_COUNT,
    source_closure_fingerprint=_SOURCE_FINGERPRINT,
    probe_index=0,
  )
  request = MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest(
    baseline_residual_vector=baseline,
    response_columns=(column,),
    source_closure_fingerprint=_SOURCE_FINGERPRINT,
    coefficient_limit=1.0,
    coefficient_limits=(100.0,),
  )

  result = run_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    request
  )

  assert request.as_report()['coefficient_limits'] == pytest.approx((100.0,))
  assert result.proposal is not None
  assert result.proposal.coefficients[0] > 1.0
  assert result.proposal.coefficients[0] <= 100.0
  assert result.proposal.bounded
  assert result.componentwise_non_worsening
  assert result.strict_component_descent
  assert result.converged
####


def test_simultaneous_update_replays_without_collapsing_the_direction_contract() -> None:
  result = run_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    _request()
  )

  audit = audit_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    result
  )

  assert audit.status is (
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateAuditStatus
    .VERIFIED_RESEARCH_SIMULTANEOUS_UPDATE
  )
  assert audit.converged
  assert audit.request_replayed
  assert audit.proposal_replayed
  assert audit.decision_replayed
  assert audit.independent_replay_verified
####


def test_simultaneous_update_audit_does_not_serialize_the_exact_request(
  monkeypatch: pytest.MonkeyPatch,
) -> None:
  result = run_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    _request()
  )
  assert result.request is not None

  def reject_recursive_report(_self: object) -> dict[str, object]:
    pytest.fail('request replay should preserve the immutable object by identity')
  ####

  monkeypatch.setattr(type(result.request), 'as_report', reject_recursive_report)
  audit = audit_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    result
  )

  assert audit.converged
  assert audit.request_replayed
  assert audit.proposal_replayed
  assert audit.decision_replayed
####


def test_simultaneous_update_keeps_normal_direction_behavior_explicit() -> None:
  with pytest.raises(ValueError, match='signed frontier weights/scales'):
    _request(direction_mode='normal-momentum')
  ####
####


def test_simultaneous_update_can_admit_a_bounded_componentwise_response() -> None:
  baseline = (20.0,) * _CHANNEL_COUNT
  columns = (
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id='normal.componentwise-solve',
      update_mode='normal',
      displacement_m=(1.0e-6,),
      baseline_residual_vector=baseline,
      response_residual_vector=tuple(
        19.9 if index < 20 else 19.8
        for index in range(_CHANNEL_COUNT)
      ),
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      probe_index=0,
    ),
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id='attachment-tangent.componentwise-solve-reverse-measured',
      update_mode='attachment-tangent',
      displacement_m=(-1.0e-6,),
      baseline_residual_vector=baseline,
      response_residual_vector=tuple(
        10.0 if index < 20 else 30.0
        for index in range(_CHANNEL_COUNT)
      ),
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      probe_index=1,
    ),
  )
  request = MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest(
    baseline_residual_vector=baseline,
    response_columns=columns,
    source_closure_fingerprint=_SOURCE_FINGERPRINT,
    geometry_direction_mode='normal-momentum',
    regularization=1.0e-8,
    coefficient_limit=1.0,
  )

  result = run_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    request
  )

  assert result.status is (
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus
    .CONVERGED_RESEARCH_SIMULTANEOUS_UPDATE
  )
  assert result.converged
  assert result.bounded_feasibility_search_used
  assert result.candidate_count > 1
  assert result.proposal is not None
  assert result.proposal.coefficients == pytest.approx((1.0, 0.02))
  assert result.componentwise_non_worsening
  assert result.strict_component_descent
  audit = audit_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    result
  )
  assert audit.converged
  assert audit.decision_replayed
####


def test_one_sided_geometry_controls_cannot_reverse_an_unmeasured_column() -> None:
  baseline = (2.0,) * _CHANNEL_COUNT
  column = MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
    control_id='normal.one-sided',
    update_mode='normal',
    displacement_m=(1.0e-6,),
    baseline_residual_vector=baseline,
    response_residual_vector=(1.0,) * _CHANNEL_COUNT,
    source_closure_fingerprint=_SOURCE_FINGERPRINT,
    probe_index=0,
  )
  with pytest.raises(ValueError, match='measure the opposite direction'):
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest(
      baseline_residual_vector=baseline,
      response_columns=(column,),
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      coefficient_lower_bounds=(-1.0,),
    )
  ####
####


def test_simultaneous_update_supports_a_three_control_componentwise_solve() -> None:
  baseline = (20.0,) * _CHANNEL_COUNT
  columns = (
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id='normal.componentwise-0',
      update_mode='normal',
      displacement_m=(1.0e-6,),
      baseline_residual_vector=baseline,
      response_residual_vector=tuple(
        19.9 if index < 20 else 19.8
        for index in range(_CHANNEL_COUNT)
      ),
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      probe_index=0,
    ),
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id='normal.componentwise-1',
      update_mode='normal',
      displacement_m=(2.0e-6,),
      baseline_residual_vector=baseline,
      response_residual_vector=(19.95,) * _CHANNEL_COUNT,
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      probe_index=1,
    ),
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id='attachment-tangent.componentwise',
      update_mode='attachment-tangent',
      displacement_m=(-1.0e-6,),
      baseline_residual_vector=baseline,
      response_residual_vector=tuple(
        30.0 if index < 20 else 10.0
        for index in range(_CHANNEL_COUNT)
      ),
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      probe_index=2,
    ),
  )
  request = MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest(
    baseline_residual_vector=baseline,
    response_columns=columns,
    source_closure_fingerprint=_SOURCE_FINGERPRINT,
    geometry_direction_mode='normal-momentum',
    regularization=1.0e-8,
    coefficient_limit=1.0,
  )

  result = run_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    request
  )

  assert result.status is (
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateStatus
    .CONVERGED_RESEARCH_SIMULTANEOUS_UPDATE
  )
  assert result.converged
  assert not result.bounded_feasibility_search_used
  assert result.candidate_count == 1
  assert result.proposal is not None
  assert result.proposal.worsening_channel_indices == ()
  assert result.proposal.strict_descent_channel_indices
####


def test_simultaneous_update_preserves_a_custom_21_channel_contract() -> None:
  channel_names = tuple(f'mixed-field-channel-{index}' for index in range(21))
  baseline = (20.0,) * len(channel_names)
  columns = (
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id='state-profile-control-a',
      update_mode='normal',
      displacement_m=(1.0,),
      baseline_residual_vector=baseline,
      response_residual_vector=tuple(
        19.9 if index < 20 else 19.8
        for index in range(len(channel_names))
      ),
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      probe_index=0,
    ),
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id='state-profile-control-b',
      update_mode='normal',
      displacement_m=(1.0,),
      baseline_residual_vector=baseline,
      response_residual_vector=tuple(
        30.0 if index < 20 else 10.0
        for index in range(len(channel_names))
      ),
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      probe_index=1,
    ),
  )
  request = MocReflectedDomainGlobalMixedRegimeSimultaneousResidualUpdateRequest(
    baseline_residual_vector=baseline,
    response_columns=columns,
    source_closure_fingerprint=_SOURCE_FINGERPRINT,
    custom_residual_channel_names=channel_names,
  )

  result = run_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    request
  )
  audit = audit_reflected_domain_global_mixed_regime_simultaneous_residual_update(
    result
  )

  assert result.converged
  assert result.proposal is not None
  assert result.proposal.componentwise_non_worsening
  assert result.proposal.strict_component_descent
  assert result.proposal.worsening_channel_names == ()
  assert result.as_report()['channel_names'] == channel_names
  assert audit.converged
  assert audit.decision_replayed
####


def test_state_profile_column_requires_a_measured_full_vector_probe() -> None:
  with pytest.raises(ValueError, match='converged measured probe'):
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id='state-profile.unmeasured',
      update_mode='state-profile',
      displacement_m=(),
      baseline_residual_vector=_baseline(),
      response_residual_vector=(0.9,) * _CHANNEL_COUNT,
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      state_profile_gain=0.001,
    )
  ####
####


def test_state_profile_column_does_not_accept_geometry_displacements() -> None:
  with pytest.raises(ValueError, match='do not use metre displacements'):
    MocReflectedDomainGlobalMixedRegimeSimultaneousResidualResponseColumn(
      control_id='state-profile.dimension-confusion',
      update_mode='state-profile',
      displacement_m=(1.0e-6,),
      baseline_residual_vector=_baseline(),
      response_residual_vector=(0.9,) * _CHANNEL_COUNT,
      source_closure_fingerprint=_SOURCE_FINGERPRINT,
      state_profile_gain=0.001,
    )
  ####
####


def test_state_profile_coefficient_maps_only_to_measured_bounded_gain() -> None:
  assert _realize_state_profile_gain(0.001, 0.5) == pytest.approx(0.0005)
  assert _realize_state_profile_gain(0.001, 0.0) == 0.0
  with pytest.raises(ValueError, match='opposite profile direction was not measured'):
    _realize_state_profile_gain(0.001, -0.5)
  ####
  with pytest.raises(ValueError, match='exceeds its declared bound'):
    _realize_state_profile_gain(0.8, 2.0)
  ####
####


def test_simultaneous_physical_resolve_cannot_claim_convergence_without_recheck():
  result = MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult(
    status=(
      MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveStatus
      .CONVERGED_RESEARCH_SIMULTANEOUS_PHYSICAL_RESOLVE
    ),
    response=None,
    update_result=None,
    independent_audit_verified=True,
    physical_update_consumed=True,
  )

  assert result.complete_vector_recheck_converged is False
  assert result.converged is False
  assert result.as_report()['converged'] is False
####


def test_simultaneous_physical_continuation_scales_are_ordered_and_bounded():
  with pytest.raises(ValueError, match='strictly decreasing'):
    MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveResult(
      status=(
        MocReflectedDomainGlobalMixedRegimeSimultaneousPhysicalResolveStatus
        .COMPLETE_VECTOR_RECHECK_FAILURE
      ),
      response=None,
      update_result=None,
      physical_continuation_scales=(0.5, 1.0),
    )
  ####
####
