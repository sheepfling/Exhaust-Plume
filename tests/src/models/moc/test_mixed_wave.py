from __future__ import annotations

import pytest

from exhaust_plume.models.moc import (
  CharacteristicFamily,
  CharacteristicState,
  MocMixedWavePathStatus,
  MocMixedWaveRegime,
  MocMixedWaveStatus,
  solve_mixed_wave_path,
  solve_mixed_wave_pressure_target_path,
  solve_mixed_wave_sample,
)
from exhaust_plume.util.aero.shock_validity import ShockBranch


def _state(*, x_m: float = 0.5, theta_rad: float = 0.0) -> CharacteristicState:
  return CharacteristicState(
    x_m=x_m,
    y_m=0.2,
    theta_rad=theta_rad,
    mach=2.0,
    gamma=1.4,
  )
####


def test_signed_compression_uses_attached_shock_and_loses_total_pressure() -> None:
  result = solve_mixed_wave_sample(
    _state(),
    upstream_pressure_Pa=100000.0,
    target_flow_angle_rad=0.1,
  )

  assert result.converged
  assert result.regime is MocMixedWaveRegime.COMPRESSION_SHOCK
  assert result.downstream_state is not None
  assert result.downstream_state.mach > 1.0
  assert result.downstream_pressure_Pa is not None
  assert result.downstream_pressure_Pa > result.upstream_pressure_Pa
  assert result.total_pressure_ratio is not None
  assert 0.0 < result.total_pressure_ratio < 1.0
  assert result.beta_rad is not None
  assert result.turn_residual == pytest.approx(0.0, abs=1.0e-10)
  assert result.pressure_direction_verified
  assert result.entropy_direction_verified
  assert result.chain_promotion_blocked
  assert not result.production_claim_allowed
####


def test_signed_expansion_uses_c_minus_and_preserves_total_pressure() -> None:
  upstream = _state()
  result = solve_mixed_wave_sample(
    upstream,
    upstream_pressure_Pa=100000.0,
    target_flow_angle_rad=-0.1,
  )

  assert result.converged
  assert result.regime is MocMixedWaveRegime.ISENTROPIC_EXPANSION
  assert result.characteristic_family is CharacteristicFamily.MINUS
  assert result.downstream_state is not None
  assert result.downstream_state.mach > upstream.mach
  assert result.downstream_pressure_Pa is not None
  assert result.downstream_pressure_Pa < result.upstream_pressure_Pa
  assert result.total_pressure_ratio == pytest.approx(1.0, abs=1.0e-12)
  assert result.upstream_total_pressure_Pa == pytest.approx(
    result.downstream_total_pressure_Pa,
    rel=1.0e-12,
  )
  assert result.compatibility_residual == pytest.approx(0.0, abs=1.0e-10)
  assert result.pressure_direction_verified
  assert result.entropy_direction_verified
####


def test_zero_strength_wave_is_retained_as_mach_wave() -> None:
  result = solve_mixed_wave_sample(
    _state(),
    upstream_pressure_Pa=100000.0,
    target_flow_angle_rad=0.0,
  )

  assert result.converged
  assert result.regime is MocMixedWaveRegime.MACH_WAVE
  assert result.downstream_state is result.upstream_state
  assert result.pressure_ratio == pytest.approx(1.0)
  assert result.total_pressure_ratio == pytest.approx(1.0)
  assert result.beta_rad == pytest.approx(result.upstream_state.mu_rad)
####


def test_compression_and_expansion_fail_closed_outside_their_domains() -> None:
  detached = solve_mixed_wave_sample(
    _state(),
    upstream_pressure_Pa=100000.0,
    target_flow_angle_rad=0.6,
    branch=ShockBranch.WEAK,
  )
  outside_expansion = solve_mixed_wave_sample(
    _state(),
    upstream_pressure_Pa=100000.0,
    target_flow_angle_rad=-2.0,
  )

  assert detached.status is MocMixedWaveStatus.COMPRESSION_FAILURE
  assert detached.regime is MocMixedWaveRegime.COMPRESSION_SHOCK
  assert not detached.converged
  assert outside_expansion.status is MocMixedWaveStatus.EXPANSION_OUTSIDE_DOMAIN
  assert outside_expansion.regime is MocMixedWaveRegime.ISENTROPIC_EXPANSION
  assert not outside_expansion.converged
####


def test_ordered_path_keeps_compression_expansion_and_mach_lanes_separate() -> None:
  result = solve_mixed_wave_path(
    (_state(x_m=0.5), _state(x_m=1.0), _state(x_m=1.5)),
    (100000.0, 100000.0, 100000.0),
    (0.1, -0.1, 0.0),
  )

  assert result.status is MocMixedWavePathStatus.CONVERGED
  assert result.converged
  assert [sample.regime for sample in result.samples] == [
    MocMixedWaveRegime.COMPRESSION_SHOCK,
    MocMixedWaveRegime.ISENTROPIC_EXPANSION,
    MocMixedWaveRegime.MACH_WAVE,
  ]
  assert dict(result.regime_counts) == {
    'compression_shock': 1,
    'isentropic_expansion': 1,
    'mach_wave': 1,
  }
  assert result.minimum_total_pressure_ratio is not None
  assert result.minimum_total_pressure_ratio < 1.0
  assert result.chain_promotion_blocked
  assert not result.production_claim_allowed
####


def test_path_rejects_non_downstream_source_geometry() -> None:
  result = solve_mixed_wave_path(
    (_state(x_m=1.0), _state(x_m=0.5)),
    (100000.0, 100000.0),
    (0.0, 0.0),
  )

  assert result.status is MocMixedWavePathStatus.INVALID_INPUT
  assert not result.path_geometry_verified
  assert not result.converged
####


def test_pressure_target_path_derives_expansion_angles_and_matches_pressure() -> None:
  result = solve_mixed_wave_pressure_target_path(
    (_state(x_m=0.5), _state(x_m=1.0)),
    (100000.0, 100000.0),
    80000.0,
  )

  assert result.converged
  assert result.target_pressure_verified
  assert result.target_pressure_Pa == pytest.approx(80000.0)
  assert result.maximum_static_pressure_residual_fraction is not None
  assert result.maximum_static_pressure_residual_fraction <= 1.0e-10
  assert all(
    sample.regime is MocMixedWaveRegime.ISENTROPIC_EXPANSION
    for sample in result.samples
  )
  assert all(
    sample.downstream_pressure_Pa == pytest.approx(80000.0, rel=1.0e-10)
    for sample in result.samples
  )
####


def test_pressure_target_path_selects_shock_and_expansion_per_source() -> None:
  result = solve_mixed_wave_pressure_target_path(
    (_state(x_m=0.5), _state(x_m=1.0)),
    (100000.0, 120000.0),
    110000.0,
  )

  assert result.converged
  assert [sample.regime for sample in result.samples] == [
    MocMixedWaveRegime.COMPRESSION_SHOCK,
    MocMixedWaveRegime.ISENTROPIC_EXPANSION,
  ]
  assert all(
    sample.downstream_pressure_Pa == pytest.approx(110000.0, rel=1.0e-10)
    for sample in result.samples
  )
####


def test_pressure_target_path_rejects_unattached_increase_without_fallback() -> None:
  result = solve_mixed_wave_pressure_target_path(
    (_state(x_m=0.5),),
    (100000.0,),
    500000.0,
  )

  assert result.status is MocMixedWavePathStatus.SAMPLE_FAILURE
  assert result.target_pressure_verified is False
  assert result.samples == ()
####


def test_pressure_path_uses_opposite_characteristics_on_the_two_sides() -> None:
  traces = {}
  for side in (1, -1):
    path = solve_mixed_wave_pressure_target_path(
      tuple(_state(x_m=x, theta_rad=side*.03) for x in (0., 1., 2.)),
      (80_000., 100_000., 115_000.), 100_000., compression_turn_sign=side,
    )
    assert path.converged and len(path.samples) == 3
    shock, neutral, expansion = path.samples
    assert shock.regime is MocMixedWaveRegime.COMPRESSION_SHOCK
    assert shock.signed_turn_rad is not None and side*shock.signed_turn_rad > 0.
    assert neutral.regime is MocMixedWaveRegime.MACH_WAVE
    assert expansion.regime is MocMixedWaveRegime.ISENTROPIC_EXPANSION
    assert expansion.signed_turn_rad is not None and side*expansion.signed_turn_rad < 0.
    assert expansion.characteristic_family is (CharacteristicFamily.MINUS if side == 1 else CharacteristicFamily.PLUS)
    for item in path.samples:
      assert item.downstream_pressure_Pa == pytest.approx(100_000., rel=1.e-10)
      assert item.pressure_direction_verified and item.entropy_direction_verified
      assert item.upstream_state and item.downstream_state
      assert item.downstream_state.theta_rad == item.target_flow_angle_rad
    ####
    traces[side] = path.samples
  ####
  for left, right in zip(traces[1], traces[-1], strict=True):
    assert left.downstream_state and right.downstream_state
    assert left.downstream_state.theta_rad == pytest.approx(-right.downstream_state.theta_rad)
    assert left.downstream_state.mach == pytest.approx(right.downstream_state.mach)
    assert left.total_pressure_ratio == pytest.approx(right.total_pressure_ratio)
  ####
####


@pytest.mark.parametrize('side', [0, 2, True, -1.5])
def test_unknown_compression_side_is_not_a_wave_law(side) -> None:
  sample = solve_mixed_wave_sample(_state(), upstream_pressure_Pa=1.e5, target_flow_angle_rad=.1,
                                   compression_turn_sign=side)
  assert sample.status is MocMixedWaveStatus.INVALID_INPUT
  path = solve_mixed_wave_pressure_target_path((_state(),), (1.e5,), 1.1e5, compression_turn_sign=side)
  assert path.status is MocMixedWavePathStatus.INVALID_INPUT
  explicit = solve_mixed_wave_path((_state(),), (1.e5,), (.1,), compression_turn_sign=side)
  assert explicit.status is MocMixedWavePathStatus.INVALID_INPUT
####
