import pytest

from exhaust_plume.validation.moc_global_mixed_regime_state_profile_jacobian import (
  _euler_flux,
  _euler_flux_jacobian,
  _entropy_wave_speed,
  _solve_linear_system,
)


def test_entropy_trace_jacobian_matches_frozen_wave_flux_difference() -> None:
  left = (1.2, 2.4, 0.3, 4.8)
  right = (1.0, 2.1, 0.15, 4.2)
  normal = (0.6, 0.8)
  gamma = 1.4
  gas_constant = 287.05
  wave = _entropy_wave_speed(
    left,
    right,
    normal[0],
    normal[1],
    gamma,
    gas_constant,
  )
  left_flux, _ = _euler_flux(left, normal[0], normal[1], gamma, gas_constant)
  jacobian = _euler_flux_jacobian(
    right,
    normal[0],
    normal[1],
    gamma,
    gas_constant,
  )
  trace_jacobian = tuple(
    tuple(
      0.5 * (jacobian[row][column] - (wave if row == column else 0.0))
      for column in range(4)
    )
    for row in range(4)
  )

  def frozen_trace_flux(state: tuple[float, ...]) -> tuple[float, ...]:
    right_flux, _ = _euler_flux(
      state,
      normal[0],
      normal[1],
      gamma,
      gas_constant,
    )
    return tuple(
      0.5 * (left_flux[index] + right_flux[index])
      - 0.5 * wave * (state[index] - left[index])
      for index in range(4)
    )
  ####

  step = 1.0e-7
  finite_difference = tuple(
    (frozen_trace_flux(tuple(value + (step if index == coordinate else 0.0) for index, value in enumerate(right)))[row]
     - frozen_trace_flux(tuple(right)) [row])
    / step
    for row in range(4)
    for coordinate in range(4)
  )
  for row in range(4):
    for coordinate in range(4):
      assert finite_difference[row * 4 + coordinate] == pytest.approx(
        trace_jacobian[row][coordinate],
        rel=2.0e-5,
        abs=2.0e-7,
      )
    ####
  ####
####


def test_regularized_state_jacobian_replays_a_dimensioned_correction() -> None:
  matrix = (
    (2.0, 0.2, 0.0, 0.0),
    (0.0, 1.5, 0.1, 0.0),
    (0.0, 0.0, 1.25, 0.2),
    (0.0, 0.0, 0.0, 0.75),
  )
  expected = (0.2, -0.1, 0.3, -0.4)
  rhs = tuple(
    sum(matrix[row][column] * expected[column] for column in range(4))
    for row in range(4)
  )
  solved = _solve_linear_system(matrix, rhs, 1.0e-12)
  assert solved == pytest.approx(expected, rel=1.0e-10, abs=1.0e-12)
####
