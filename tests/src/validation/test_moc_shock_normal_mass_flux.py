from __future__ import annotations

from dataclasses import replace
from math import cos, sin

import pytest

from exhaust_plume.models.moc import (
  CharacteristicState,
  MocFreeBoundaryShockStatus,
  MocRotationalCharacteristicFieldStatus,
  build_rotational_shock_front,
  fit_attached_shock_boundary,
  march_rotational_characteristic_layers,
  solve_attached_compression_to_turn,
  solve_uniform_attached_shock_field,
)
from exhaust_plume.models.moc.post_shock import (
  MocPostShockBoundaryState,
  MocShockBoundaryFitResult,
  MocShockBoundaryFitStatus,
)
from exhaust_plume.validation import (
  MOC_SHOCK_NORMAL_MASS_FLUX_AUDIT_OPERATOR_ID,
  MocShockNormalMassFluxAuditStatus,
  measure_moc_shock_normal_mass_flux,
)


def _shock_fit(
    upstream_angle_rad: float,
    *,
    allow_negative_turn: bool = False,
) -> MocShockBoundaryFitResult:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = upstream_angle_rad - compression.beta_rad
  step = 0.5 / (3.0 * abs(sin(shock_angle)))
  points = tuple(
    (
      0.5 + index * step * cos(shock_angle),
      0.5 + index * step * sin(shock_angle),
    )
    for index in range(4)
  )
  upstream_states = tuple(
    CharacteristicState(x, y, upstream_angle_rad, 2.0, 1.4)
    for x, y in points
  )
  return fit_attached_shock_boundary(
    upstream_states,
    (100000.0,) * len(points),
    points,
    (0.0,) * len(points),
    allow_negative_turn=allow_negative_turn,
  )
####


def _legacy_tangent_only_wrong_side_fit() -> MocShockBoundaryFitResult:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  assert compression.downstream_mach is not None
  assert compression.upstream_total_pressure_Pa is not None
  assert compression.downstream_total_pressure_Pa is not None
  shock_angle = -0.2 - compression.beta_rad
  step = 0.5 / (3.0 * abs(sin(shock_angle)))
  points = tuple(
    (
      0.5 + index * step * cos(shock_angle),
      0.5 + index * step * sin(shock_angle),
    )
    for index in range(4)
  )
  upstream = tuple(
    CharacteristicState(x, y, -0.2, 2.0, 1.4) for x, y in points
  )
  downstream = tuple(
    MocPostShockBoundaryState(
      point_m=point,
      state=CharacteristicState(*point, 0.0, compression.downstream_mach, 1.4),
      upstream_total_pressure_Pa=compression.upstream_total_pressure_Pa,
      downstream_total_pressure_Pa=compression.downstream_total_pressure_Pa,
    )
    for point in points
  )
  return MocShockBoundaryFitResult(
    status=MocShockBoundaryFitStatus.CONVERGED_FITTED,
    boundary_states=downstream,
    shock_angle_residuals_rad=(0.0,) * len(points),
    maximum_shock_angle_residual_rad=0.0,
    upstream_states=upstream,
    upstream_total_pressure_Pa=(compression.upstream_total_pressure_Pa,) * len(points),
  )
####


def _positive_turn_fit() -> MocShockBoundaryFitResult:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = -1.2 + compression.beta_rad
  step = 0.5 / (3.0 * abs(sin(shock_angle)))
  points = tuple(
    (
      0.5 + index * step * cos(shock_angle),
      0.5 + index * step * sin(shock_angle),
    )
    for index in range(4)
  )
  upstream = tuple(
    CharacteristicState(x, y, -1.2, 2.0, 1.4) for x, y in points
  )
  return fit_attached_shock_boundary(
    upstream,
    (100000.0,) * len(points),
    points,
    (-1.0,) * len(points),
  )
####


def test_signed_negative_turn_conserves_shock_normal_mass_flux() -> None:
  shock_fit = _shock_fit(0.2, allow_negative_turn=True)
  assert shock_fit.converged

  audit = measure_moc_shock_normal_mass_flux(shock_fit)

  assert audit.status is MocShockNormalMassFluxAuditStatus.CONSERVED
  assert audit.normal_mass_flux_conservation_verified
  assert audit.maximum_relative_mass_flux_residual == pytest.approx(
    0.0,
    abs=1.0e-12,
  )
  assert all(sample.flux_directions_match for sample in audit.samples)
  assert audit.samples[0].upstream_mass_flux_over_rho1_a1 > 0.0
  assert audit.samples[0].downstream_mass_flux_over_rho1_a1 == pytest.approx(
    audit.samples[0].upstream_mass_flux_over_rho1_a1,
    abs=1.0e-12,
  )
  assert audit.physical_closure_verified is False
  assert audit.production_claim_allowed is False
  assert audit.as_report()['operator_id'] == (
    MOC_SHOCK_NORMAL_MASS_FLUX_AUDIT_OPERATOR_ID
  )
####


def test_signed_positive_turn_uses_the_other_shock_side() -> None:
  shock_fit = _positive_turn_fit()
  assert shock_fit.converged

  audit = measure_moc_shock_normal_mass_flux(shock_fit)

  assert audit.status is MocShockNormalMassFluxAuditStatus.CONSERVED
  assert audit.maximum_relative_mass_flux_residual == pytest.approx(
    0.0,
    abs=1.0e-12,
  )
####


def test_tangent_only_fit_with_wrong_turn_sign_fails_mass_flux_replay() -> None:
  shock_fit = _legacy_tangent_only_wrong_side_fit()
  assert shock_fit.converged
  assert shock_fit.maximum_shock_angle_residual_rad == pytest.approx(
    0.0,
    abs=1.0e-12,
  )

  audit = measure_moc_shock_normal_mass_flux(shock_fit)

  assert audit.status is MocShockNormalMassFluxAuditStatus.MASS_FLUX_FAILURE
  assert not audit.normal_mass_flux_conservation_verified
  assert audit.maximum_relative_mass_flux_residual == pytest.approx(
    0.609711046115,
    abs=1.0e-9,
  )
  assert all(sample.flux_directions_match for sample in audit.samples)
  assert audit.production_claim_allowed is False

  rejected_fit = _shock_fit(-0.2)
  assert not rejected_fit.converged
  assert 'tangent disagrees with signed attached shock angle' in rejected_fit.message
####


def test_mass_conserving_shock_only_seed_requires_companion_boundary() -> None:
  shock_fit = _shock_fit(0.2, allow_negative_turn=True)
  assert shock_fit.converged
  assert measure_moc_shock_normal_mass_flux(
    shock_fit,
  ).normal_mass_flux_conservation_verified

  seed = build_rotational_shock_front(shock_fit)
  assert seed.converged
  field = march_rotational_characteristic_layers(seed.states)

  assert field.status is MocRotationalCharacteristicFieldStatus.COMPANION_BOUNDARY_REQUIRED
  assert not field.converged
  assert 'one family enters from the companion boundary' in field.message
  assert field.physical_closure_verified is False
  assert field.production_claim_allowed is False
####


def test_uniform_signed_shock_fails_flux_and_downstream_closure_audits() -> None:
  result = solve_uniform_attached_shock_field(
    CharacteristicState(0.5, 0.5, 0.2, 2.0, 1.4),
    100000.0,
    (0.5, 0.5),
    outer_downstream_flow_angle_rad=0.05,
    sample_count=9,
    allow_negative_turn=True,
  )

  assert result.status is MocFreeBoundaryShockStatus.FIELD_FAILURE
  assert result.shock_fit is not None
  assert result.shock_fit.converged
  assert 'behind_first_ray' in result.message
  audit = measure_moc_shock_normal_mass_flux(result.shock_fit)
  assert audit.status is MocShockNormalMassFluxAuditStatus.MASS_FLUX_FAILURE
  assert audit.maximum_relative_mass_flux_residual == pytest.approx(
    4.301067774e-6,
    rel=1.0e-8,
  )
  assert result.field is not None
  assert not result.field.physical_closure_verified
####


def test_uniform_signed_shock_refinement_closes_jump_not_downstream_field() -> None:
  residuals: list[float] = []
  audits = []
  results = []
  for sample_count in (9, 33, 129, 257):
    result = solve_uniform_attached_shock_field(
      CharacteristicState(0.5, 0.5, 0.2, 2.0, 1.4),
      100000.0,
      (0.5, 0.5),
      outer_downstream_flow_angle_rad=0.05,
      sample_count=sample_count,
      allow_negative_turn=True,
    )
    assert result.shock_fit is not None
    audit = measure_moc_shock_normal_mass_flux(result.shock_fit)
    assert audit.maximum_relative_mass_flux_residual is not None
    residuals.append(audit.maximum_relative_mass_flux_residual)
    audits.append(audit)
    results.append(result)
  ####

  assert residuals == sorted(residuals, reverse=True)
  assert audits[0].status is MocShockNormalMassFluxAuditStatus.MASS_FLUX_FAILURE
  assert audits[-1].status is MocShockNormalMassFluxAuditStatus.CONSERVED
  assert residuals[-1] <= audits[-1].relative_tolerance
  assert all(result.status is MocFreeBoundaryShockStatus.FIELD_FAILURE for result in results)
  assert all('behind_first_ray' in result.message for result in results)
  assert all(not audit.physical_closure_verified for audit in audits)
####


def test_mass_flux_audit_rejects_missing_or_malformed_shock_source() -> None:
  shock_fit = _shock_fit(0.2, allow_negative_turn=True)

  invalid_fit = measure_moc_shock_normal_mass_flux(
    fit_attached_shock_boundary((), (), (), ()),
  )
  mismatched_fit = measure_moc_shock_normal_mass_flux(
    replace(shock_fit, boundary_states=shock_fit.boundary_states[:-1]),
  )

  assert invalid_fit.status is MocShockNormalMassFluxAuditStatus.INVALID_INPUT
  assert mismatched_fit.status is MocShockNormalMassFluxAuditStatus.INVALID_INPUT
####
