from __future__ import annotations

from dataclasses import replace
from math import asin, atan, cos, log, sin, tan

import pytest

from exhaust_plume.models.moc import (
  CharacteristicState,
  MocRotationalCharacteristicFieldStatus,
  MocRotationalCharacteristicOrientation,
  MocRotationalShockFrontBuildStatus,
  MocRotationalCharacteristicState,
  MocRotationalCharacteristicStatus,
  assemble_rotational_companion_characteristic_strip,
  build_rotational_shock_front,
  classify_rotational_characteristic_front,
  fit_attached_shock_boundary,
  interior_characteristic_point,
  march_rotational_characteristic_layers,
  rotational_interior_characteristic_point,
  solve_attached_compression_to_turn,
  solve_moc_nozzle_lip_expansion,
  shock_entropy_jump_over_R,
)
from exhaust_plume.models.moc.euler_characteristic_field import (
  solve_euler_ambient_companion_boundary_reference,
)
from exhaust_plume.models.moc.euler_shock_boundary import (
  MocEulerShockBoundaryCurveResult,
  fit_euler_consistent_shock_boundary,
)
from exhaust_plume.models.moc.nozzle_lip_expansion import (
  MocNozzleLipExpansionResult,
)
from exhaust_plume.models.moc.primitives import (
  prandtl_meyer_angle_rad,
  supersonic_mach_from_stagnation_pressure_ratio,
)


def test_uniform_entropy_recovers_classical_characteristic_invariants() -> None:
  plus_source = CharacteristicState(
    x_m=0.0,
    y_m=0.0,
    theta_rad=0.05,
    mach=2.0,
    gamma=1.4,
  )
  minus_source = CharacteristicState(
    x_m=0.5,
    y_m=1.0,
    theta_rad=-0.02,
    mach=2.3,
    gamma=1.4,
  )
  rotational_result = rotational_interior_characteristic_point(
    MocRotationalCharacteristicState(
      x_m=plus_source.x_m,
      y_m=plus_source.y_m,
      theta_rad=plus_source.theta_rad,
      mach=plus_source.mach,
      entropy_over_R=2.7,
      gamma=plus_source.gamma,
    ),
    MocRotationalCharacteristicState(
      x_m=minus_source.x_m,
      y_m=minus_source.y_m,
      theta_rad=minus_source.theta_rad,
      mach=minus_source.mach,
      entropy_over_R=2.7,
      gamma=minus_source.gamma,
    ),
  )
  classical_result = interior_characteristic_point(plus_source, minus_source)

  assert rotational_result.status is MocRotationalCharacteristicStatus.CONVERGED
  assert rotational_result.state is not None
  assert classical_result.converged
  assert classical_result.state is not None
  assert rotational_result.state.theta_rad == pytest.approx(
    classical_result.state.theta_rad,
    abs=1.0e-12,
  )
  assert rotational_result.state.mach == pytest.approx(
    classical_result.state.mach,
    rel=1.0e-10,
  )
  assert rotational_result.state.entropy_over_R == pytest.approx(2.7)
  assert rotational_result.compatibility_residual_plus_rad == pytest.approx(
    0.0,
    abs=1.0e-12,
  )
  assert rotational_result.compatibility_residual_minus_rad == pytest.approx(
    0.0,
    abs=1.0e-12,
  )
####


def test_variable_entropy_corrects_both_characteristic_families() -> None:
  plus_source = MocRotationalCharacteristicState(
    x_m=0.0,
    y_m=0.0,
    theta_rad=0.05,
    mach=2.0,
    entropy_over_R=0.0,
    gamma=1.4,
  )
  minus_source = MocRotationalCharacteristicState(
    x_m=0.5,
    y_m=1.0,
    theta_rad=-0.02,
    mach=2.3,
    entropy_over_R=0.3,
    gamma=1.4,
  )

  result = rotational_interior_characteristic_point(plus_source, minus_source)
  limited_result = rotational_interior_characteristic_point(
    plus_source,
    minus_source,
    maximum_geometry_iterations=1,
  )

  assert result.status is MocRotationalCharacteristicStatus.CONVERGED
  assert result.state is not None
  assert result.point_m is not None
  assert 0.0 < result.state.entropy_over_R < 0.3
  assert result.entropy_gradient_over_R_per_m is not None
  assert result.entropy_gradient_over_R_per_m > 0.0
  assert result.entropy_gradient_mismatch_over_R_per_m == pytest.approx(
    0.0,
    abs=1.0e-12,
  )
  assert result.geometry_residual is not None
  assert result.geometry_residual <= 1.0e-10
  assert result.geometry_update_residual_m is not None
  assert result.geometry_update_residual_m <= 1.0e-10
  assert result.state_update_residual is not None
  assert result.state_update_residual <= 1.0e-10
  assert limited_result.status is MocRotationalCharacteristicStatus.MAX_ITERATIONS
  assert limited_result.geometry_iteration_count == 1
####


def test_linear_transverse_entropy_field_recovers_analytic_gradient() -> None:
  plus_source = MocRotationalCharacteristicState(
    x_m=0.0,
    y_m=0.0,
    theta_rad=0.0,
    mach=2.0,
    entropy_over_R=0.0,
  )
  minus_source = MocRotationalCharacteristicState(
    x_m=0.5,
    y_m=1.0,
    theta_rad=0.0,
    mach=2.0,
    entropy_over_R=1.0,
  )

  result = rotational_interior_characteristic_point(plus_source, minus_source)

  assert result.converged
  assert result.state is not None
  assert result.point_m is not None
  expected_x = (1.0 / tan(plus_source.mu_rad) + 0.5) / 2.0
  expected_y = tan(plus_source.mu_rad) * expected_x
  tangent_result = rotational_interior_characteristic_point(
    plus_source,
    minus_source,
    maximum_geometry_iterations=0,
  )
  assert tangent_result.point_m == pytest.approx((expected_x, expected_y))
  assert tangent_result.state is not None
  assert tangent_result.state.entropy_over_R == pytest.approx(
    expected_y,
    abs=1.0e-12,
  )
  assert result.state.entropy_over_R == pytest.approx(result.point_m[1], abs=1.0e-12)
  assert result.entropy_gradient_over_R_per_m == pytest.approx(1.0, abs=1.0e-12)
  assert result.geometry_iteration_count > 0
####


def test_rotational_characteristics_reject_nonforward_intersection() -> None:
  plus_source = MocRotationalCharacteristicState(
    x_m=0.0,
    y_m=0.0,
    theta_rad=0.0,
    mach=2.0,
    entropy_over_R=0.0,
  )
  minus_source = MocRotationalCharacteristicState(
    x_m=1.0,
    y_m=0.0,
    theta_rad=0.0,
    mach=2.0,
    entropy_over_R=0.1,
  )

  result = rotational_interior_characteristic_point(plus_source, minus_source)

  assert result.status is MocRotationalCharacteristicStatus.GEOMETRY_FAILURE
  assert result.state is None
  assert result.point_m is None
####


def test_shock_entropy_jump_uses_pressure_and_density_ratios() -> None:
  gamma = 1.4
  mach_upstream = 2.0
  pressure_ratio = 1.0 + 2.0 * gamma / (gamma + 1.0) * (
    mach_upstream**2 - 1.0
  )
  density_ratio = (
    (gamma - 1.0) * mach_upstream**2 + 2.0
  ) / ((gamma + 1.0) * mach_upstream**2)

  entropy_jump = shock_entropy_jump_over_R(
    pressure_ratio,
    density_ratio,
    gamma,
  )

  assert entropy_jump > 0.0
  assert entropy_jump == pytest.approx(0.3272911064000704, abs=1.0e-12)
####


def test_shock_front_entropy_seed_uses_physical_s_over_r_stagnation_relation() -> None:
  gamma = 1.4
  upstream_total_pressure = 8.0e5
  upstream_mach_numbers = (1.8, 1.81, 1.82)
  shared_beta_minus_turn = asin(1.0 / upstream_mach_numbers[0])
  turns = [0.0]
  upstream_pressures = []
  for index, mach_upstream in enumerate(upstream_mach_numbers):
    isentropic_factor = 1.0 + 0.5 * (gamma - 1.0) * mach_upstream**2
    upstream_pressure = upstream_total_pressure / (
      isentropic_factor ** (gamma / (gamma - 1.0))
    )
    upstream_pressures.append(upstream_pressure)
    if index == 0:
      continue
    ####

    def beta_minus_turn(turn_rad: float) -> float:
      candidate = solve_attached_compression_to_turn(
        upstream_mach=mach_upstream,
        gamma=gamma,
        upstream_pressure_Pa=upstream_pressure,
        target_turn_rad=turn_rad,
      )
      assert candidate.converged
      assert candidate.beta_rad is not None
      return candidate.beta_rad - turn_rad
    ####

    lower_turn = 1.0e-5
    upper_turn = 0.2
    for _ in range(64):
      midpoint = 0.5 * (lower_turn + upper_turn)
      if beta_minus_turn(midpoint) < shared_beta_minus_turn:
        lower_turn = midpoint
      else:
        upper_turn = midpoint
      ####
    ####
    turns.append(0.5 * (lower_turn + upper_turn))
  ####

  shock_angle = -shared_beta_minus_turn
  step = 0.2 / (2.0 * abs(tan(shock_angle)))
  points = tuple(
    (1.0 + index * step, 0.2 + index * step * tan(shock_angle))
    for index in range(3)
  )
  upstream_states = tuple(
    CharacteristicState(x, y, turn, mach, gamma)
    for (x, y), turn, mach in zip(
      points,
      turns,
      upstream_mach_numbers,
      strict=True,
    )
  )
  shock_fit = fit_attached_shock_boundary(
    upstream_states,
    upstream_pressures,
    points,
    (0.0,) * len(points),
    allow_zero_strength_start=True,
    allow_negative_turn=True,
  )
  assert shock_fit.converged

  result = build_rotational_shock_front(shock_fit)

  assert result.converged
  assert result.maximum_stagnation_entropy_mismatch_over_R == pytest.approx(
    0.0,
    abs=1.0e-12,
  )
  expected_entropy = tuple(
    -log(sample.downstream_total_pressure_Pa
      / shock_fit.boundary_states[0].downstream_total_pressure_Pa)
    for sample in shock_fit.boundary_states
  )
  assert tuple(state.entropy_over_R for state in result.states) == pytest.approx(
    expected_entropy,
    abs=1.0e-12,
  )
####


def test_signed_fitted_shock_seeds_entropy_and_requires_companion_boundary() -> None:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  step = 0.5 / (3.0 * abs(sin(shock_angle)))
  shock_points = tuple(
    (
      0.5 + index * step * cos(shock_angle),
      0.5 + index * step * sin(shock_angle),
    )
    for index in range(4)
  )
  upstream_states = tuple(
    CharacteristicState(x, y, 0.2, 2.0, 1.4)
    for x, y in shock_points
  )
  shock_fit = fit_attached_shock_boundary(
    upstream_states,
    (100000.0,) * 4,
    shock_points,
    (0.0,) * 4,
    allow_negative_turn=True,
  )
  assert shock_fit.converged

  seed = build_rotational_shock_front(shock_fit)
  assert seed.converged
  assert len(seed.states) == len(shock_points)
  assert seed.maximum_stagnation_entropy_mismatch_over_R == pytest.approx(
    0.0,
    abs=1.0e-12,
  )
  assert len(set(seed.entropy_jumps_over_R)) == 1

  field = march_rotational_characteristic_layers(seed.states)

  assert (
    field.status
    is MocRotationalCharacteristicFieldStatus.COMPANION_BOUNDARY_REQUIRED
  )
  assert not field.converged
  assert 'companion boundary' in field.message
  assert (
    field.initial_front_orientation
    is MocRotationalCharacteristicOrientation.MIXED_CHARACTERISTIC
  )
  assert field.physical_closure_verified is False
  assert field.production_claim_allowed is False

  companion = tuple(
    MocRotationalCharacteristicState(
      x_m=state.x_m,
      y_m=state.y_m + 0.5,
      theta_rad=state.theta_rad,
      mach=state.mach,
      entropy_over_R=state.entropy_over_R,
      gamma=state.gamma,
    )
    for state in seed.states
  )
  strip = assemble_rotational_companion_characteristic_strip(
    seed.states,
    companion,
  )
  assert strip.status is MocRotationalCharacteristicFieldStatus.CONVERGED_OPEN
  assert strip.initial_boundary_kind == 'shock-and-companion'
  assert strip.initial_front_orientation is MocRotationalCharacteristicOrientation.MIXED_CHARACTERISTIC
  assert len(strip.nodes) == len(seed.states)
  assert len(strip.cells) == len(seed.states) - 1
  assert strip.topology.connected
  assert strip.topology.forms_closed_zone
  assert strip.minimum_forward_margin_m is not None
  assert strip.minimum_forward_margin_m > 0.0
  assert strip.physical_closure_verified is False
  assert strip.production_claim_allowed is False
####


def test_rotational_companion_strip_rejects_wrong_boundary_side() -> None:
  shock_front = tuple(
    MocRotationalCharacteristicState(
      x_m=0.5 + index * 0.125,
      y_m=0.5 - index * 0.0625,
      theta_rad=0.0,
      mach=2.0,
      entropy_over_R=0.0,
    )
    for index in range(5)
  )
  wrong_side = tuple(
    MocRotationalCharacteristicState(
      x_m=state.x_m,
      y_m=state.y_m - 0.5,
      theta_rad=state.theta_rad,
      mach=state.mach,
      entropy_over_R=state.entropy_over_R,
    )
    for state in shock_front
  )

  result = assemble_rotational_companion_characteristic_strip(
    shock_front,
    wrong_side,
  )

  assert (
    result.status
    is MocRotationalCharacteristicFieldStatus.CHARACTERISTIC_ORIENTATION_FAILURE
  )
  assert 'not on the declared downstream side' in result.message
  assert result.physical_closure_verified is False
  assert result.production_claim_allowed is False
####


def test_rotational_front_orientation_reports_characteristic_degeneracy() -> None:
  mach_angle = 0.5 * 3.141592653589793 / 3.0
  front = tuple(
    MocRotationalCharacteristicState(
      x_m=float(index),
      y_m=index * tan(mach_angle),
      theta_rad=0.0,
      mach=2.0,
      entropy_over_R=0.0,
    )
    for index in range(3)
  )

  result = classify_rotational_characteristic_front(
    front,
    angle_tolerance_rad=1.0e-8,
  )

  assert result is MocRotationalCharacteristicOrientation.CHARACTERISTIC_DEGENERATE
####


def test_rotational_characteristic_entry_rejects_untyped_boundary_states() -> None:
  shock_only = march_rotational_characteristic_layers((None,))
  with_companion = assemble_rotational_companion_characteristic_strip(
    (None,),
    (),
  )

  assert shock_only.status is MocRotationalCharacteristicFieldStatus.INVALID_INPUT
  assert with_companion.status is MocRotationalCharacteristicFieldStatus.INVALID_INPUT
####


def test_rotational_companion_strip_consumes_explicit_ambient_reference() -> None:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  sample_count = 9
  step = 0.5 / ((sample_count - 1) * abs(sin(shock_angle)))
  shock_points = tuple(
    (
      0.5 + index * step * cos(shock_angle),
      0.5 + index * step * sin(shock_angle),
    )
    for index in range(sample_count)
  )
  upstream = tuple(
    CharacteristicState(x_m, y_m, 0.2, 2.0, 1.4)
    for x_m, y_m in shock_points
  )
  shock = fit_euler_consistent_shock_boundary(
    upstream,
    (100000.0,) * sample_count,
    shock_points,
    (0.0,) * sample_count,
  )
  assert shock.converged
  assert shock.companion_boundary_required
  assert shock.downstream_static_pressure_Pa
  ambient = solve_euler_ambient_companion_boundary_reference(
    shock,
    shock.downstream_static_pressure_Pa[0],
    separation_m=0.5,
    seed_flow_angle_rad=0.0,
  )
  assert ambient.converged

  reference_total_pressure = shock.downstream_total_pressure_Pa[0]
  shock_front = tuple(
    MocRotationalCharacteristicState(
      x_m=state.x_m,
      y_m=state.y_m,
      theta_rad=state.theta_rad,
      mach=state.mach,
      entropy_over_R=-log(pressure / reference_total_pressure),
      gamma=state.gamma,
    )
    for state, pressure in zip(
      shock.downstream_states,
      shock.downstream_total_pressure_Pa,
      strict=True,
    )
  )
  companion_front = tuple(
    MocRotationalCharacteristicState(
      x_m=sample.state.x_m,
      y_m=sample.state.y_m,
      theta_rad=sample.state.theta_rad,
      mach=sample.state.mach,
      entropy_over_R=-log(sample.total_pressure_Pa / reference_total_pressure),
      gamma=sample.state.gamma,
    )
    for sample in ambient.samples
  )

  strip = assemble_rotational_companion_characteristic_strip(
    shock_front,
    companion_front,
  )

  assert strip.status is MocRotationalCharacteristicFieldStatus.CONVERGED_OPEN
  assert len(strip.nodes) == sample_count
  assert len(strip.cells) == sample_count - 1
  assert strip.minimum_forward_margin_m is not None
  assert strip.minimum_forward_margin_m > 0.0
  assert strip.initial_front_orientation is MocRotationalCharacteristicOrientation.MIXED_CHARACTERISTIC
  assert strip.maximum_compatibility_residual_rad is not None
  assert strip.maximum_compatibility_residual_rad <= 1.0e-10
  assert strip.maximum_entropy_gradient_mismatch_over_R_per_m is not None
  assert strip.maximum_entropy_gradient_mismatch_over_R_per_m <= 1.0e-10
  assert strip.physical_closure_verified is False
  assert strip.production_claim_allowed is False
####


def test_shock_entropy_seed_rejects_inconsistent_pressure_and_jump_data() -> None:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  step = 0.5 / (3.0 * abs(sin(shock_angle)))
  shock_points = tuple(
    (
      0.5 + index * step * cos(shock_angle),
      0.5 + index * step * sin(shock_angle),
    )
    for index in range(4)
  )
  upstream_states = tuple(
    CharacteristicState(x, y, 0.2, 2.0, 1.4)
    for x, y in shock_points
  )
  shock_fit = fit_attached_shock_boundary(
    upstream_states,
    (100000.0,) * 4,
    shock_points,
    (0.0,) * 4,
    allow_negative_turn=True,
  )
  assert shock_fit.converged
  corrupt_sample = replace(
    shock_fit.boundary_states[1],
    downstream_total_pressure_Pa=(
      shock_fit.boundary_states[1].downstream_total_pressure_Pa * 0.98
    ),
  )
  corrupted_fit = replace(
    shock_fit,
    boundary_states=(
      shock_fit.boundary_states[0],
      corrupt_sample,
      *shock_fit.boundary_states[2:],
    ),
  )

  result = build_rotational_shock_front(corrupted_fit)

  assert result.status is MocRotationalShockFrontBuildStatus.SOURCE_MISMATCH
  assert result.states == ()
  assert result.production_claim_allowed is False
####


def _lip_seeded_shock_companion_candidate(
  characteristic_count: int,
) -> tuple[
  MocNozzleLipExpansionResult,
  MocEulerShockBoundaryCurveResult,
  tuple[MocRotationalCharacteristicState, ...],
  tuple[MocRotationalCharacteristicState, ...],
  float,
]:
  """Build a research candidate from lip pressure, shock C+, and ambient p.

  This deliberately omits the reflected ``C-`` data from the free-boundary
  characteristic net. It guards against treating a pressure-matched
  companion trace as a closed characteristic field.
  """

  total_pressure = 1.0e6
  ambient_pressure = 5.0e4
  gamma = 1.4
  exit_state = CharacteristicState(0.0, 0.5, 0.0, 2.0, gamma)
  lip = solve_moc_nozzle_lip_expansion(
    exit_state,
    total_pressure,
    ambient_pressure,
  )
  assert lip.converged
  assert lip.boundary_state is not None
  upstream = lip.boundary_state

  domain_length_m = 0.3
  step_m = domain_length_m / (characteristic_count - 1)
  turns = [
    0.0,
    *(
      0.04 * index / (characteristic_count - 1)
      for index in range(1, characteristic_count - 1)
    ),
  ]

  def shock_tangent_angle(turn_rad: float) -> float:
    compression = solve_attached_compression_to_turn(
      upstream_mach=upstream.mach,
      gamma=gamma,
      upstream_pressure_Pa=ambient_pressure,
      target_turn_rad=turn_rad,
    )
    assert compression.converged
    assert compression.beta_rad is not None
    return upstream.theta_rad - compression.beta_rad
  ####

  tangent_angles = [shock_tangent_angle(turn) for turn in turns]
  x_values = [step_m * index for index in range(characteristic_count)]
  y_values = [upstream.y_m]
  y_values.append(y_values[0] + step_m * tan(tangent_angles[0]))
  for index in range(1, characteristic_count - 1):
    # Match the shock fitter's centered tangent stencil exactly.
    y_values.append(
      y_values[index - 1] + 2.0 * step_m * tan(tangent_angles[index])
    )
  ####

  final_tangent = atan((y_values[-1] - y_values[-2]) / step_m)
  lower_turn = 0.0
  upper_turn = 0.3
  for _ in range(64):
    midpoint = 0.5 * (lower_turn + upper_turn)
    if shock_tangent_angle(midpoint) > final_tangent:
      lower_turn = midpoint
    else:
      upper_turn = midpoint
    ####
  ####
  turns.append(0.5 * (lower_turn + upper_turn))

  shock_points = tuple(zip(x_values, y_values, strict=True))
  downstream_angles = tuple(upstream.theta_rad - turn for turn in turns)
  upstream_states = tuple(
    CharacteristicState(x, y, upstream.theta_rad, upstream.mach, gamma)
    for x, y in shock_points
  )
  shock = fit_euler_consistent_shock_boundary(
    upstream_states,
    (ambient_pressure,) * characteristic_count,
    shock_points,
    downstream_angles,
    allow_zero_strength_start=True,
  )
  assert shock.converged
  assert shock.maximum_shock_jump_residual is not None
  assert shock.maximum_tangent_residual_rad is not None

  source_total_pressure = shock.downstream_total_pressure_Pa[0]
  shock_front = tuple(
    MocRotationalCharacteristicState(
      x_m=state.x_m,
      y_m=state.y_m,
      theta_rad=state.theta_rad,
      mach=state.mach,
      entropy_over_R=-log(total_pressure_at_state / source_total_pressure),
      gamma=gamma,
    )
    for state, total_pressure_at_state in zip(
      shock.downstream_states,
      shock.downstream_total_pressure_Pa,
      strict=True,
    )
  )

  companion_front: list[MocRotationalCharacteristicState] = []
  boundary_y = upstream.y_m
  pressure_residuals: list[float] = []
  for index, (state, state_total_pressure) in enumerate(
    zip(
      shock.downstream_states,
      shock.downstream_total_pressure_Pa,
      strict=True,
    )
  ):
    mach_result = supersonic_mach_from_stagnation_pressure_ratio(
      state_total_pressure / ambient_pressure,
      gamma,
    )
    assert mach_result.converged
    assert mach_result.value is not None
    mach = mach_result.value
    nu = prandtl_meyer_angle_rad(mach, gamma)
    # Carry the shock-side C+ invariant to the ambient-pressure state.
    theta = state.k_plus + nu
    if index:
      boundary_y += 0.5 * step_m * (
        tan(companion_front[-1].theta_rad) + tan(theta)
      )
    ####
    companion_front.append(
      MocRotationalCharacteristicState(
        x_m=x_values[index],
        y_m=boundary_y,
        theta_rad=theta,
        mach=mach,
        entropy_over_R=-log(state_total_pressure / source_total_pressure),
        gamma=gamma,
      )
    )
    reconstructed_pressure = state_total_pressure / (
      1.0 + 0.5 * (gamma - 1.0) * mach * mach
    ) ** (gamma / (gamma - 1.0))
    pressure_residuals.append(
      abs(reconstructed_pressure - ambient_pressure) / ambient_pressure
    )
  ####

  return (
    lip,
    shock,
    shock_front,
    tuple(companion_front),
    max(pressure_residuals),
  )
####


@pytest.mark.parametrize('characteristic_count', (33, 65, 129, 257))
def test_lip_and_shock_plus_pressure_candidate_does_not_close_reflected_strip(
  characteristic_count: int,
) -> None:
  (
    lip,
    shock,
    shock_front,
    companion_front,
    pressure_residual,
  ) = _lip_seeded_shock_companion_candidate(characteristic_count)

  assert lip.boundary_state is not None
  assert shock.zero_strength_start_allowed
  assert shock.maximum_shock_jump_residual is not None
  assert shock.maximum_shock_jump_residual < 1.0e-10
  assert shock.maximum_tangent_residual_rad is not None
  assert shock.maximum_tangent_residual_rad < 1.0e-10
  assert pressure_residual < 1.0e-12
  assert companion_front[0].mach == pytest.approx(
    lip.boundary_state.mach,
    abs=1.0e-10,
  )
  assert companion_front[0].theta_rad == pytest.approx(
    lip.boundary_state.theta_rad,
    abs=1.0e-10,
  )
  assert companion_front[0].y_m == pytest.approx(
    lip.boundary_state.y_m,
    abs=1.0e-12,
  )

  strip = assemble_rotational_companion_characteristic_strip(
    shock_front[2:],
    companion_front[2:],
  )
  assert strip.status is MocRotationalCharacteristicFieldStatus.GEOMETRY_FAILURE
  assert 'front ordering' in strip.message
  nodes = tuple(
    node.point_result.state.y_m
    for node in strip.nodes
    if node.point_result.state is not None
  )
  assert len(nodes) == characteristic_count - 2
  assert all(later > earlier for earlier, later in zip(nodes, nodes[1:]))
  assert strip.minimum_forward_margin_m is not None
  assert strip.minimum_forward_margin_m > 0.0
  assert strip.physical_closure_verified is False
  assert strip.production_claim_allowed is False
####
