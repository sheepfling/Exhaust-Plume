from __future__ import annotations

from dataclasses import replace
from math import cos, log, sin

import pytest

from exhaust_plume.models.moc import (
  MocRotationalSourceStripStatus,
  assemble_source_bound_rotational_shock_ambient_strip,
  fit_attached_shock_boundary,
  solve_attached_compression_to_turn,
)
from exhaust_plume.models.moc.ambient_shock_strip import (
  MocAmbientShockBoundaryMarchStatus,
  march_post_shock_ambient_boundary,
)
from exhaust_plume.models.moc.ambient_boundary import (
  validate_ambient_pressure_boundary,
)
from exhaust_plume.models.moc.primitives import CharacteristicState
from exhaust_plume.validation import (
  MocRotationalSourceStripAuditStatus,
  measure_moc_rotational_source_strip,
)


def _source_pair(sample_count: int):
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  step = 0.5 / ((sample_count - 1) * abs(sin(shock_angle)))
  shock_points = tuple(
    (
      0.5 + index * step * cos(shock_angle),
      0.5 + index * step * sin(shock_angle),
    )
    for index in range(sample_count)
  )
  upstream_states = tuple(
    CharacteristicState(x_m, y_m, 0.2, 2.0, 1.4)
    for x_m, y_m in shock_points
  )
  shock_fit = fit_attached_shock_boundary(
    upstream_states,
    (100000.0,) * sample_count,
    shock_points,
    (0.0,) * sample_count,
    allow_negative_turn=True,
  )
  assert shock_fit.converged, shock_fit.message
  first = shock_fit.boundary_states[0]
  pressure_factor = (
    1.0 + 0.5 * (first.state.gamma - 1.0) * first.state.mach**2
  ) ** (first.state.gamma / (first.state.gamma - 1.0))
  ambient_pressure = first.downstream_total_pressure_Pa / pressure_factor
  ambient_march = march_post_shock_ambient_boundary(
    shock_fit,
    ambient_pressure,
  )
  assert ambient_march.status is MocAmbientShockBoundaryMarchStatus.CONVERGED, (
    ambient_march.message
  )
  return shock_fit, ambient_march
####


def _scaled_ambient_march(march, scale: float):
  origin_x, origin_y = march.boundary_samples[0].point_m
  samples = tuple(
    replace(
      sample,
      point_m=(
        origin_x + scale * (sample.point_m[0] - origin_x),
        origin_y + scale * (sample.point_m[1] - origin_y),
      ),
      state=replace(
        sample.state,
        x_m=origin_x + scale * (sample.state.x_m - origin_x),
        y_m=origin_y + scale * (sample.state.y_m - origin_y),
      ),
    )
    for sample in march.boundary_samples
  )
  point_results = tuple(
    replace(
      result,
      point_m=(
        origin_x + scale * (result.point_m[0] - origin_x),
        origin_y + scale * (result.point_m[1] - origin_y),
      ),
      state=replace(
        result.state,
        x_m=origin_x + scale * (result.state.x_m - origin_x),
        y_m=origin_y + scale * (result.state.y_m - origin_y),
      ),
    )
    for result in march.point_results
  )
  ambient_boundary = validate_ambient_pressure_boundary(
    samples,
    march.ambient_boundary.ambient_pressure_Pa,
  )
  return replace(
    march,
    boundary_samples=samples,
    point_results=point_results,
    ambient_boundary=ambient_boundary,
  )
####


@pytest.mark.parametrize('sample_count', (9, 17, 33, 65))
def test_source_bound_rotational_strip_retains_interpolation_lineage(
  sample_count: int,
) -> None:
  shock_fit, ambient_march = _source_pair(sample_count)

  result = assemble_source_bound_rotational_shock_ambient_strip(
    shock_fit,
    ambient_march,
  )

  assert result.status is MocRotationalSourceStripStatus.CONVERGED_OPEN
  assert result.converged_open
  assert result.shock_front_result is not None
  assert result.shock_front_result.converged
  assert result.field is not None
  assert result.field.converged
  assert result.field.topology.connected
  assert result.field.minimum_forward_margin_m is not None
  assert result.field.minimum_forward_margin_m > 0.0
  assert len(result.interpolation_lineage) == sample_count - 1
  assert len(result.companion_front) == sample_count - 1
  assert len(result.field.nodes) == sample_count - 1
  assert len(result.field.cells) == sample_count - 2
  assert result.field.maximum_compatibility_residual_rad is not None
  assert result.field.maximum_compatibility_residual_rad <= 1.0e-10
  assert result.field.maximum_entropy_gradient_mismatch_over_R_per_m is not None
  assert result.field.maximum_entropy_gradient_mismatch_over_R_per_m <= 1.0e-10
  assert all(
    item.ambient_lower_sample_index <= item.ambient_upper_sample_index
    and 0.0 <= item.interpolation_fraction <= 1.0
    and item.state.x_m == pytest.approx(item.target_x_m, abs=1.0e-12)
    for item in result.interpolation_lineage
  )
  assert result.physical_closure_verified is False
  assert result.chain_promotion_blocked
  assert result.production_claim_allowed is False

  audit = measure_moc_rotational_source_strip(result)
  assert audit.status is MocRotationalSourceStripAuditStatus.RECONSTRUCTION_VERIFIED
  assert audit.audit_passed
  assert audit.reconstructed_node_count == sample_count - 1
  assert audit.reconstructed_cell_count == sample_count - 2
  assert audit.maximum_state_difference == pytest.approx(0.0, abs=1.0e-12)
  assert audit.physical_closure_verified is False
  assert audit.production_claim_allowed is False

  report = result.as_report()
  assert report['physical_closure_verified'] is False
  assert report['production_claim_allowed'] is False
  assert len(report['interpolation_lineage']) == sample_count - 1
####


def test_source_bound_rotational_strip_rejects_mismatched_ambient_lineage() -> None:
  shock_fit, ambient_march = _source_pair(9)
  first_sample = ambient_march.boundary_samples[0]
  changed_state = replace(first_sample.state, theta_rad=first_sample.state.theta_rad + 0.01)
  changed_sample = replace(first_sample, state=changed_state)
  changed_boundary = replace(
    ambient_march.ambient_boundary,
    states=(changed_state, *ambient_march.ambient_boundary.states[1:]),
  )
  mismatched_march = replace(
    ambient_march,
    boundary_samples=(changed_sample, *ambient_march.boundary_samples[1:]),
    ambient_boundary=changed_boundary,
  )

  result = assemble_source_bound_rotational_shock_ambient_strip(
    shock_fit,
    mismatched_march,
  )

  assert result.status is MocRotationalSourceStripStatus.AMBIENT_MARCH_FAILURE
  assert result.physical_closure_verified is False
  assert result.production_claim_allowed is False
####


def test_source_bound_rotational_strip_rejects_unconverged_ambient_march() -> None:
  shock_fit, ambient_march = _source_pair(9)
  failed_march = replace(
    ambient_march,
    status=MocAmbientShockBoundaryMarchStatus.GEOMETRY_FAILURE,
  )

  result = assemble_source_bound_rotational_shock_ambient_strip(
    shock_fit,
    failed_march,
  )

  assert result.status is MocRotationalSourceStripStatus.AMBIENT_MARCH_FAILURE
  assert result.field is None
  assert result.production_claim_allowed is False
####


def test_source_bound_rotational_strip_rejects_ambient_coverage_gap() -> None:
  shock_fit, ambient_march = _source_pair(9)
  compressed_march = _scaled_ambient_march(ambient_march, 0.01)
  assert compressed_march.ambient_boundary.converged

  result = assemble_source_bound_rotational_shock_ambient_strip(
    shock_fit,
    compressed_march,
  )

  assert result.status is MocRotationalSourceStripStatus.COMPANION_COVERAGE_FAILURE
  assert result.field is None
  assert result.production_claim_allowed is False
####


def test_source_bound_rotational_strip_uses_log_total_pressure_for_entropy() -> None:
  shock_fit, ambient_march = _source_pair(17)

  result = assemble_source_bound_rotational_shock_ambient_strip(
    shock_fit,
    ambient_march,
    compatibility_tolerance=2.0e-10,
  )

  assert result.status is MocRotationalSourceStripStatus.CONVERGED_OPEN
  assert result.configuration.compatibility_tolerance == pytest.approx(2.0e-10)
  assert result.reference_total_pressure_Pa is not None
  for item in result.interpolation_lineage:
    fraction = item.interpolation_fraction
    expected_log_pressure = (
      log(item.lower_total_pressure_Pa)
      + fraction
      * (log(item.upper_total_pressure_Pa) - log(item.lower_total_pressure_Pa))
    )
    expected_entropy = -expected_log_pressure + log(result.reference_total_pressure_Pa)
    assert item.state.entropy_over_R == pytest.approx(expected_entropy, abs=1.0e-12)
  ####
  assert measure_moc_rotational_source_strip(result).audit_passed
####


def test_independent_source_strip_audit_rejects_corrupt_interpolation_lineage() -> None:
  shock_fit, ambient_march = _source_pair(9)
  result = assemble_source_bound_rotational_shock_ambient_strip(
    shock_fit,
    ambient_march,
  )
  first_record = result.interpolation_lineage[0]
  corrupted_state = replace(
    first_record.state,
    entropy_over_R=first_record.state.entropy_over_R + 1.0e-4,
  )
  corrupted_record = replace(first_record, state=corrupted_state)
  corrupted_result = replace(
    result,
    interpolation_lineage=(corrupted_record, *result.interpolation_lineage[1:]),
  )

  audit = measure_moc_rotational_source_strip(corrupted_result)

  assert audit.status is MocRotationalSourceStripAuditStatus.SOURCE_LINEAGE_FAILURE
  assert audit.audit_passed is False
  assert audit.physical_closure_verified is False
  assert audit.production_claim_allowed is False
####
