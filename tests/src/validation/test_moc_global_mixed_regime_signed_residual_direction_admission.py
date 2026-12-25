from __future__ import annotations

from exhaust_plume.validation import (
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus,
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus,
  audit_reflected_domain_global_mixed_regime_signed_residual_direction_admission,
  compute_reflected_domain_global_mixed_regime_signed_residual_direction_map,
  run_reflected_domain_global_mixed_regime_signed_residual_direction_admission,
)


def _direction() -> MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult:
  direction_map = compute_reflected_domain_global_mixed_regime_signed_residual_direction_map(
    (
      (2.0, -1.0, 0.5, -0.25, 2.0),
      (-1.0, 0.5, -0.25, 0.125, 1.0),
    ),
    trust_radius=0.5,
  )
  return MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult(
    status=(
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus
      .CONVERGED_RESEARCH_SIGNED_DIRECTION
    ),
    request=None,
    direction_map=direction_map,
    independent_replay_verified=True,
    direction_consumed=True,
  )
####


def test_signed_direction_admission_replays_a_physical_descent_map() -> None:
  direction = _direction()
  result = run_reflected_domain_global_mixed_regime_signed_residual_direction_admission(
    direction,
    (
      (1.0, -0.5, 0.25, -0.125, 1.0),
      (-0.5, 0.25, -0.125, 0.0625, 0.5),
    ),
  )

  assert result.status is (
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus
    .CONVERGED_RESEARCH_SIGNED_DIRECTION_ADMISSION
  )
  assert result.converged
  assert result.composite_admission_non_worsening
  assert result.strict_weighted_descent
  audit = audit_reflected_domain_global_mixed_regime_signed_residual_direction_admission(
    result
  )
  assert audit.converged
  assert audit.source_map_replayed
  assert audit.candidate_map_replayed
  assert audit.metrics_replayed
  assert audit.admission_decision_replayed
####


def test_signed_direction_admission_keeps_composite_channel_fail_closed() -> None:
  result = run_reflected_domain_global_mixed_regime_signed_residual_direction_admission(
    _direction(),
    (
      (1.0, -0.5, 0.25, -0.125, 2.1),
      (-0.5, 0.25, -0.125, 0.0625, 0.5),
    ),
  )

  assert result.status is (
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus
    .OPEN_DIRECTIONAL_DESCENT
  )
  assert result.converged is False
  assert result.composite_admission_non_worsening is False
####


def test_signed_direction_admission_rejects_changed_cell_topology() -> None:
  result = run_reflected_domain_global_mixed_regime_signed_residual_direction_admission(
    _direction(),
    ((1.0, -0.5, 0.25, -0.125, 1.0),),
  )

  assert result.status is (
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus
    .CANDIDATE_MAP_FAILURE
  )
  assert result.converged is False
####


def test_signed_direction_admission_rejects_invalid_candidate_rows() -> None:
  result = run_reflected_domain_global_mixed_regime_signed_residual_direction_admission(
    _direction(),
    ((1.0, -0.5, 0.25, -0.125, -1.0),) * 2,
  )

  assert result.status is (
    MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionAdmissionStatus
    .CANDIDATE_MAP_FAILURE
  )
####
