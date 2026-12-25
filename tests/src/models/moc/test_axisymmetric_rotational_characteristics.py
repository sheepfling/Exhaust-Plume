from __future__ import annotations

from math import cos, log, sin, tan

import pytest

from exhaust_plume.models.moc import (
  MocAxisymmetricNozzleStartlineStatus,
  MocAxisymmetricRotationalCharacteristicState,
  MocAxisymmetricRotationalCharacteristicStatus,
  MocAxisymmetricRotationalFieldStatus,
  MocRotationalCharacteristicState,
  axisymmetric_rotational_interior_characteristic_point,
  build_axisymmetric_nozzle_startline,
  march_axisymmetric_nozzle_startline,
  rotational_interior_characteristic_point,
)
from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import NozzleExitProfile, NozzleExitProfileStation


def _profile(*, wall_mach: float = 2.0, wall_pressure_Pa: float = 60_000.0):
  gas = CaloricallyPerfectGas.dry_air()
  return NozzleExitProfile(
    profile_id='axisymmetric-moc-test-profile',
    source_reference='solver-generated test fixture',
    source_sha256='a' * 64,
    exit_radius_m=0.1,
    stations=(
      NozzleExitProfileStation(
        radius_m=0.0,
        mach=2.0,
        flow_angle_rad=0.0,
        static_pressure_Pa=100_000.0,
        static_temperature_K=500.0,
        gas=gas,
      ),
      NozzleExitProfileStation(
        radius_m=0.05,
        mach=2.0,
        flow_angle_rad=0.02,
        static_pressure_Pa=80_000.0,
        static_temperature_K=500.0,
        gas=gas,
      ),
      NozzleExitProfileStation(
        radius_m=0.1,
        mach=wall_mach,
        flow_angle_rad=0.04,
        static_pressure_Pa=wall_pressure_Pa,
        static_temperature_K=500.0,
        gas=gas,
      ),
    ),
  )
####


def test_axisymmetric_state_requires_a_positive_meridional_radius():
  with pytest.raises(ValueError, match='radius must be positive'):
    MocAxisymmetricRotationalCharacteristicState(
      x_m=0.0,
      radius_m=0.0,
      theta_rad=0.0,
      mach=2.0,
      entropy_over_R=0.0,
    )
  ####
####


def test_nozzle_profile_maps_to_source_bound_axisymmetric_startline():
  profile = _profile()

  result = build_axisymmetric_nozzle_startline(profile, x_m=0.25)

  assert result.status is MocAxisymmetricNozzleStartlineStatus.CONVERGED_RESEARCH_INPUT
  assert result.profile_id == profile.profile_id
  assert result.source_sha256 == profile.source_sha256
  assert len(result.profile_digest_sha256) == 64
  assert result.x_m == pytest.approx(0.25)
  assert result.centerline_state is not None
  assert result.centerline_state.mach == pytest.approx(2.0)
  assert result.centerline_state.entropy_over_R == pytest.approx(0.0)
  assert result.centerline_state.static_pressure_Pa == pytest.approx(100_000.0)
  assert result.centerline_state.static_temperature_K == pytest.approx(500.0)
  assert result.centerline_state.density_kgpm3 == pytest.approx(
    profile.stations[0].density_kgpm3,
  )
  assert result.centerline_state.total_pressure_Pa == pytest.approx(
    profile.stations[0].total_pressure_Pa,
  )
  assert len(result.radial_states) == 2
  assert result.radial_states[0].radius_m == pytest.approx(0.05)
  assert result.radial_states[0].entropy_over_R == pytest.approx(-log(0.8))
  assert result.radial_states[0].static_pressure_Pa == pytest.approx(80_000.0)
  assert result.radial_states[0].static_temperature_K == pytest.approx(500.0)
  assert result.radial_states[0].density_kgpm3 == pytest.approx(
    profile.stations[1].density_kgpm3,
  )
  assert result.radial_states[0].total_pressure_Pa == pytest.approx(
    profile.stations[1].total_pressure_Pa,
  )
  assert result.radial_states[1].entropy_over_R == pytest.approx(-log(0.6))
  assert result.integrated_mass_flow_rate_kgps == pytest.approx(
    profile.integrated_mass_flow_rate_kgps,
  )
  assert result.physical_validation_verified is False
  assert result.production_claim_allowed is False
####


def test_nozzle_profile_startline_fails_closed_on_subsonic_edge_station():
  result = build_axisymmetric_nozzle_startline(_profile(wall_mach=0.8), x_m=0.0)

  assert result.status is MocAxisymmetricNozzleStartlineStatus.SUBSONIC_STATION_UNSUPPORTED
  assert result.centerline_state is None
  assert result.radial_states == ()
####


def test_nozzle_profile_startline_requires_radially_uniform_total_enthalpy():
  profile = _profile(wall_mach=1.8)

  result = build_axisymmetric_nozzle_startline(profile, x_m=0.0)

  assert result.status is MocAxisymmetricNozzleStartlineStatus.TOTAL_ENTHALPY_MISMATCH
  assert result.centerline_state is None
  assert result.radial_states == ()
####


def test_nozzle_profile_startline_rejects_a_varying_gas_model():
  profile = _profile()
  different_gas = CaloricallyPerfectGas.dry_air(gamma=1.33)
  stations = (
    *profile.stations[:-1],
    profile.stations[-1].model_copy(update={'gas': different_gas}),
  )
  profile = profile.model_copy(update={'stations': stations})

  result = build_axisymmetric_nozzle_startline(profile, x_m=0.0)

  assert result.status is MocAxisymmetricNozzleStartlineStatus.GAS_MODEL_MISMATCH
  assert result.centerline_state is None
  assert result.radial_states == ()
####


def test_nozzle_profile_startline_rejects_string_axial_coordinates():
  with pytest.raises(TypeError, match='real numeric'):
    build_axisymmetric_nozzle_startline(_profile(), x_m='0.0')  # type: ignore[arg-type]
  ####
####


def test_uniform_axisymmetric_state_is_preserved_by_an_interior_update():
  first = MocAxisymmetricRotationalCharacteristicState(
    x_m=0.0,
    radius_m=0.30,
    theta_rad=0.0,
    mach=3.0,
    entropy_over_R=0.0,
  )
  second = MocAxisymmetricRotationalCharacteristicState(
    x_m=0.02,
    radius_m=0.40,
    theta_rad=0.0,
    mach=3.0,
    entropy_over_R=0.0,
  )

  result = axisymmetric_rotational_interior_characteristic_point(first, second)

  assert result.status is MocAxisymmetricRotationalCharacteristicStatus.CONVERGED
  assert result.state is not None
  assert result.point_m is not None
  assert result.point_m[0] > max(first.x_m, second.x_m)
  assert result.point_m[1] > 0.0
  assert result.state.theta_rad == pytest.approx(0.0, abs=1.0e-12)
  assert result.state.mach == pytest.approx(3.0, abs=1.0e-11)
  assert result.state.entropy_over_R == pytest.approx(0.0, abs=1.0e-12)
  assert result.production_claim_allowed is False
####


def test_radial_startline_states_at_one_axial_station_advance_downstream():
  inner = MocAxisymmetricRotationalCharacteristicState(
    x_m=0.0,
    radius_m=0.05,
    theta_rad=0.0,
    mach=2.0,
    entropy_over_R=0.0,
  )
  outer = MocAxisymmetricRotationalCharacteristicState(
    x_m=0.0,
    radius_m=0.10,
    theta_rad=0.01,
    mach=2.1,
    entropy_over_R=0.01,
  )

  result = axisymmetric_rotational_interior_characteristic_point(inner, outer)

  assert result.status is MocAxisymmetricRotationalCharacteristicStatus.CONVERGED
  assert result.point_m is not None
  assert result.point_m[0] > 0.0
  assert result.point_m[1] > inner.radius_m
  assert result.point_m[1] < outer.radius_m
####


def test_axisymmetric_entropy_update_satisfies_both_characteristic_relations():
  first = MocAxisymmetricRotationalCharacteristicState(
    x_m=0.0,
    radius_m=0.30,
    theta_rad=0.10,
    mach=3.0,
    entropy_over_R=0.0,
  )
  second = MocAxisymmetricRotationalCharacteristicState(
    x_m=0.02,
    radius_m=0.40,
    theta_rad=0.08,
    mach=3.0,
    entropy_over_R=0.02,
  )

  result = axisymmetric_rotational_interior_characteristic_point(first, second)

  assert result.status is MocAxisymmetricRotationalCharacteristicStatus.CONVERGED
  assert result.state is not None
  assert result.point_m is not None
  assert result.entropy_gradient_plus_over_R_per_m == pytest.approx(
    result.entropy_gradient_minus_over_R_per_m,
    abs=1.0e-12,
  )
  assert abs(result.compatibility_residual_plus or 0.0) < 1.0e-10
  assert abs(result.compatibility_residual_minus or 0.0) < 1.0e-10
  assert result.geometry_update_residual_m is not None
  assert result.geometry_update_residual_m < 1.0e-9
  assert result.state_update_residual is not None
  assert result.state_update_residual < 1.0e-9

  # Recompute the reported residuals from NACA Report 841 equations 25--36.
  x_c, _ = result.point_m
  state = result.state
  beta_a = first.mu_rad
  beta_b = second.mu_rad
  dx_a = x_c - first.x_m
  dx_b = x_c - second.x_m
  wa = first.velocity_ratio
  wb = second.velocity_ratio
  wc = state.velocity_ratio
  l_a = (
    sin(beta_a) * tan(beta_a) * sin(first.theta_rad)
    / cos(first.theta_rad + beta_a)
  )
  m_b = (
    sin(beta_b) * tan(beta_b) * sin(second.theta_rad)
    / cos(second.theta_rad - beta_b)
  )
  residual_first = (
    (wc - wa) / wa
    - tan(beta_a) * (state.theta_rad - first.theta_rad)
    - dx_a * l_a / first.radius_m
    + (state.entropy_over_R - first.entropy_over_R)
    * sin(beta_a) ** 2
    / first.gamma
  )
  residual_second = (
    (wc - wb) / wb
    + tan(beta_b) * (state.theta_rad - second.theta_rad)
    - dx_b * m_b / second.radius_m
    - (second.entropy_over_R - state.entropy_over_R)
    * sin(beta_b) ** 2
    / second.gamma
  )
  assert result.compatibility_residual_plus == pytest.approx(residual_first, abs=1.0e-13)
  assert result.compatibility_residual_minus == pytest.approx(residual_second, abs=1.0e-13)
####


def test_axisymmetric_curvature_lane_is_distinct_from_the_planar_lane():
  axisymmetric_first = MocAxisymmetricRotationalCharacteristicState(
    x_m=0.0,
    radius_m=0.30,
    theta_rad=0.10,
    mach=3.0,
    entropy_over_R=0.0,
  )
  axisymmetric_second = MocAxisymmetricRotationalCharacteristicState(
    x_m=0.02,
    radius_m=0.40,
    theta_rad=0.08,
    mach=3.0,
    entropy_over_R=0.0,
  )
  planar_first = MocRotationalCharacteristicState(
    x_m=axisymmetric_first.x_m,
    y_m=axisymmetric_first.radius_m,
    theta_rad=axisymmetric_first.theta_rad,
    mach=axisymmetric_first.mach,
    entropy_over_R=axisymmetric_first.entropy_over_R,
  )
  planar_second = MocRotationalCharacteristicState(
    x_m=axisymmetric_second.x_m,
    y_m=axisymmetric_second.radius_m,
    theta_rad=axisymmetric_second.theta_rad,
    mach=axisymmetric_second.mach,
    entropy_over_R=axisymmetric_second.entropy_over_R,
  )

  axisymmetric = axisymmetric_rotational_interior_characteristic_point(
    axisymmetric_first,
    axisymmetric_second,
  )
  planar = rotational_interior_characteristic_point(planar_first, planar_second)

  assert axisymmetric.converged
  assert planar.converged
  assert axisymmetric.state is not None
  assert planar.state is not None
  assert abs(axisymmetric.state.theta_rad - planar.state.theta_rad) > 1.0e-3
  assert abs(axisymmetric.state.mach - planar.state.mach) > 1.0e-2
####


def test_axisymmetric_characteristics_approach_planar_limit_under_refinement():
  radius_m = 1.0e6
  errors: list[tuple[float, float, float, float, float]] = []
  for step_m in (0.5, 0.25, 0.125):
    radial_delta_m = 2.0 * step_m
    second_theta = 0.05 - 0.14 * step_m
    second_mach = 2.0 + 0.6 * step_m
    second_entropy = 0.6 * step_m
    planar = rotational_interior_characteristic_point(
      MocRotationalCharacteristicState(
        x_m=0.0,
        y_m=0.0,
        theta_rad=0.05,
        mach=2.0,
        entropy_over_R=0.0,
      ),
      MocRotationalCharacteristicState(
        x_m=step_m,
        y_m=radial_delta_m,
        theta_rad=second_theta,
        mach=second_mach,
        entropy_over_R=second_entropy,
      ),
    )
    axisymmetric = axisymmetric_rotational_interior_characteristic_point(
      MocAxisymmetricRotationalCharacteristicState(
        x_m=0.0,
        radius_m=radius_m,
        theta_rad=0.05,
        mach=2.0,
        entropy_over_R=0.0,
      ),
      MocAxisymmetricRotationalCharacteristicState(
        x_m=step_m,
        radius_m=radius_m + radial_delta_m,
        theta_rad=second_theta,
        mach=second_mach,
        entropy_over_R=second_entropy,
      ),
    )

    assert planar.converged
    assert planar.state is not None
    assert planar.point_m is not None
    assert axisymmetric.converged
    assert axisymmetric.state is not None
    assert axisymmetric.point_m is not None
    errors.append((
      abs(axisymmetric.state.theta_rad - planar.state.theta_rad),
      abs(axisymmetric.state.mach - planar.state.mach),
      abs(axisymmetric.state.entropy_over_R - planar.state.entropy_over_R),
      abs(axisymmetric.point_m[0] - planar.point_m[0]),
      abs((axisymmetric.point_m[1] - radius_m) - planar.point_m[1]),
    ))
  ####

  for coarse, fine in zip(errors[:-1], errors[1:], strict=True):
    assert all(fine_error < coarse_error / 3.0 for coarse_error, fine_error in zip(
      coarse,
      fine,
      strict=True,
    ))
  ####
####


def test_axisymmetric_update_rejects_incompatible_gases():
  first = MocAxisymmetricRotationalCharacteristicState(0.0, 0.30, 0.0, 3.0, 0.0, 1.4)
  second = MocAxisymmetricRotationalCharacteristicState(0.02, 0.40, 0.0, 3.0, 0.0, 1.3)

  result = axisymmetric_rotational_interior_characteristic_point(first, second)

  assert result.status is MocAxisymmetricRotationalCharacteristicStatus.INVALID_INPUT
  assert result.state is None
####


def test_nozzle_startline_marches_to_a_connected_open_axisymmetric_field():
  profile = _profile()
  middle_station = NozzleExitProfileStation(
    radius_m=0.075,
    mach=2.0,
    flow_angle_rad=0.03,
    static_pressure_Pa=70_000.0,
    static_temperature_K=500.0,
    gas=CaloricallyPerfectGas.dry_air(),
  )
  profile = profile.model_copy(
    update={'stations': (*profile.stations[:-1], middle_station, profile.stations[-1])},
  )
  startline = build_axisymmetric_nozzle_startline(profile, x_m=0.0)

  field = march_axisymmetric_nozzle_startline(startline)

  assert field.status is MocAxisymmetricRotationalFieldStatus.CONVERGED_OPEN
  assert field.profile_id == profile.profile_id
  assert field.profile_digest_sha256 == startline.profile_digest_sha256
  assert field.centerline_state == startline.centerline_state
  assert field.requested_layer_count == 2
  assert field.completed_layer_count == 2
  assert tuple(len(front) for front in field.fronts) == (3, 2, 1)
  assert len(field.nodes) == 3
  assert len(field.cells) == 3
  assert field.topology.connected
  assert field.topology.nonmanifold_edge_count == 0
  assert field.topology.status.value == 'open'
  assert field.maximum_compatibility_residual is not None
  assert field.maximum_compatibility_residual < 1.0e-9
  assert field.physical_closure_verified is False
  assert field.production_claim_allowed is False
  assert field.as_report()['production_claim_allowed'] is False
####


def test_axisymmetric_field_march_fails_closed_when_startline_is_blocked():
  blocked_startline = build_axisymmetric_nozzle_startline(
    _profile(wall_mach=0.8),
    x_m=0.0,
  )

  field = march_axisymmetric_nozzle_startline(blocked_startline)

  assert field.status is MocAxisymmetricRotationalFieldStatus.STARTLINE_UNAVAILABLE
  assert field.fronts == ()
  assert field.nodes == ()
  assert field.cells == ()
  assert field.production_claim_allowed is False
####


def test_axisymmetric_field_march_rejects_boolean_layer_limit():
  startline = build_axisymmetric_nozzle_startline(_profile(), x_m=0.0)

  with pytest.raises(ValueError, match='positive integer'):
    march_axisymmetric_nozzle_startline(startline, maximum_layers=True)
  ####
####


def test_axisymmetric_state_reconstructs_dimensional_thermodynamics():
  state = MocAxisymmetricRotationalCharacteristicState(
    x_m=0.0,
    radius_m=0.1,
    theta_rad=0.1,
    mach=2.0,
    entropy_over_R=0.0,
    gamma=1.4,
    total_temperature_K=900.0,
    specific_gas_constant_JpkgK=287.0,
    entropy_reference_pressure_Pa=100_000.0,
    entropy_reference_temperature_K=500.0,
  )

  assert state.static_temperature_K == pytest.approx(500.0)
  assert state.static_pressure_Pa == pytest.approx(100_000.0)
  assert state.density_kgpm3 == pytest.approx(100_000.0 / (287.0 * 500.0))
  assert state.speed_mps is not None and state.speed_mps > 0.0
  assert state.axial_velocity_mps == pytest.approx(state.speed_mps * cos(0.1))
  assert state.radial_velocity_mps == pytest.approx(state.speed_mps * sin(0.1))
  assert state.total_pressure_Pa is not None
  assert state.total_pressure_Pa > state.static_pressure_Pa
####


def test_axisymmetric_interior_update_preserves_thermodynamic_reference():
  profile = _profile()
  startline = build_axisymmetric_nozzle_startline(profile, x_m=0.0)
  inner, outer = startline.radial_states

  result = axisymmetric_rotational_interior_characteristic_point(inner, outer)

  assert result.converged
  assert result.state is not None
  assert result.state.total_temperature_K == pytest.approx(startline.total_temperature_K)
  assert result.state.static_temperature_K is not None
  assert result.state.static_pressure_Pa is not None
  assert result.state.density_kgpm3 is not None
  assert result.state.axial_velocity_mps is not None
  assert result.state.radial_velocity_mps is not None
  assert result.state.total_pressure_Pa is not None
####


def test_axisymmetric_interior_update_rejects_different_thermodynamic_references():
  first = MocAxisymmetricRotationalCharacteristicState(
    x_m=0.0,
    radius_m=0.05,
    theta_rad=0.0,
    mach=2.0,
    entropy_over_R=0.0,
    total_temperature_K=900.0,
    specific_gas_constant_JpkgK=287.0,
    entropy_reference_pressure_Pa=100_000.0,
    entropy_reference_temperature_K=500.0,
  )
  second = MocAxisymmetricRotationalCharacteristicState(
    x_m=0.0,
    radius_m=0.10,
    theta_rad=0.01,
    mach=2.0,
    entropy_over_R=0.0,
    total_temperature_K=901.0,
    specific_gas_constant_JpkgK=287.0,
    entropy_reference_pressure_Pa=100_000.0,
    entropy_reference_temperature_K=500.0,
  )

  result = axisymmetric_rotational_interior_characteristic_point(first, second)

  assert result.status is MocAxisymmetricRotationalCharacteristicStatus.INVALID_INPUT
  assert result.state is None
####
