from dataclasses import replace
from math import atan2, hypot, pi, sqrt

import pytest

from exhaust_plume.models.moc.axisymmetric_free_jet_lip_expansion import (
  AxisymmetricFreeJetLipExpansionSeedStatus,
  build_axisymmetric_free_jet_lip_expansion_seed,
)
from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryGeometry,
  MocEulerSourceBoundaryProfile,
)


def _profile(*, static_pressure_Pa=100_000.0, velocity_x_m_s=500.0,
             velocity_r_m_s=50.0):
  gamma = 1.4
  gas_constant = 287.05
  density = 1.0
  momentum_x = density * velocity_x_m_s
  momentum_r = density * velocity_r_m_s
  energy = static_pressure_Pa / (gamma - 1.0) + 0.5 * density * (
    velocity_x_m_s**2 + velocity_r_m_s**2
  )
  state = (density, momentum_x, momentum_r, energy)
  area = pi
  integrated_fluxes = (
    momentum_x * area,
    (momentum_x * velocity_x_m_s + static_pressure_Pa) * area,
    momentum_x * velocity_r_m_s * area,
    velocity_x_m_s * (energy + static_pressure_Pa) * area,
  )
  return MocEulerSourceBoundaryProfile(
    source_solver_id='lip-expansion-test-source-v1',
    source_result_fingerprint='a' * 64,
    equation_of_state_id='calorically-perfect-gas-v1',
    geometry=MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL,
    x_station_m=0.25,
    transverse_face_edges_m=(0.0, 0.5, 1.0),
    conservative_states_by_face=(state, state),
    gamma_by_face=(gamma, gamma),
    gas_constant_J_kgK_by_face=(gas_constant, gas_constant),
    reported_integrated_fluxes=integrated_fluxes,
  )
####


def test_underexpanded_lip_seed_preserves_isentropic_state_and_source_lineage():
  profile = _profile()

  seed = build_axisymmetric_free_jet_lip_expansion_seed(
    profile,
    ambient_pressure_Pa=50_000.0,
  )

  assert seed.status is (
    AxisymmetricFreeJetLipExpansionSeedStatus.UNDEREXPANDED_SEED_AVAILABLE
  )
  assert seed.source_profile_fingerprint == profile.source_result_fingerprint
  assert seed.source_profile_flux_replay_verified
  assert seed.source_radial_cell_index == profile.face_count - 1
  assert seed.lip_x_station_m == profile.x_station_m
  assert seed.lip_radius_m == profile.transverse_face_edges_m[-1]
  assert seed.target_static_pressure_Pa == 50_000.0
  assert seed.target_mach > seed.source_mach
  assert seed.turning_angle_rad > 0.0
  assert seed.target_flow_angle_rad > seed.source_flow_angle_rad
  assert abs(seed.relative_entropy_parameter_change) < 2.0e-14
  assert seed.global_coupling_verified is False
  assert seed.shock_closure_verified is False
  assert seed.production_claim_allowed is False

  target = seed.target_conservative_state
  density, momentum_x, momentum_r, energy = target
  pressure = (seed.gamma - 1.0) * (
    energy - 0.5 * (momentum_x**2 + momentum_r**2) / density
  )
  target_mach = hypot(momentum_x, momentum_r) / density / sqrt(
    seed.gamma * pressure / density
  )
  assert pressure == pytest.approx(seed.ambient_pressure_Pa, rel=2.0e-14)
  assert target_mach == pytest.approx(seed.target_mach, rel=2.0e-14)
  assert atan2(momentum_r, momentum_x) == pytest.approx(
    seed.target_flow_angle_rad,
    abs=2.0e-14,
  )
####


def test_pressure_matched_lip_has_no_turn_and_retains_source_edge_state():
  profile = _profile()
  edge_state = profile.conservative_states_by_face[-1]
  density, momentum_x, momentum_r, energy = edge_state
  pressure = (profile.gamma_by_face[-1] - 1.0) * (
    energy - 0.5 * (momentum_x**2 + momentum_r**2) / density
  )

  seed = build_axisymmetric_free_jet_lip_expansion_seed(
    profile,
    ambient_pressure_Pa=pressure,
  )

  assert seed.status is (
    AxisymmetricFreeJetLipExpansionSeedStatus.PRESSURE_MATCHED_NO_TURN
  )
  assert seed.turning_angle_rad == 0.0
  assert seed.target_mach == seed.source_mach
  assert seed.target_conservative_state == edge_state
####


def test_overexpanded_lip_returns_typed_unsupported_compression():
  profile = _profile()

  seed = build_axisymmetric_free_jet_lip_expansion_seed(
    profile,
    ambient_pressure_Pa=150_000.0,
  )

  assert seed.status is (
    AxisymmetricFreeJetLipExpansionSeedStatus.COMPRESSION_UNSUPPORTED
  )
  assert seed.target_mach is None
  assert seed.target_conservative_state is None
  assert seed.production_claim_allowed is False
####


def test_lip_seed_rejects_planar_profiles_and_boolean_pressure():
  profile = _profile()
  planar = MocEulerSourceBoundaryProfile(
    source_solver_id=profile.source_solver_id,
    source_result_fingerprint=profile.source_result_fingerprint,
    equation_of_state_id=profile.equation_of_state_id,
    geometry=MocEulerSourceBoundaryGeometry.PLANAR_PER_UNIT_DEPTH,
    x_station_m=profile.x_station_m,
    transverse_face_edges_m=(0.0, 1.0),
    conservative_states_by_face=(profile.conservative_states_by_face[0],),
    gamma_by_face=(profile.gamma_by_face[0],),
    gas_constant_J_kgK_by_face=(profile.gas_constant_J_kgK_by_face[0],),
    reported_integrated_fluxes=(
      profile.conservative_states_by_face[0][1],
      profile.conservative_states_by_face[0][1] * 500.0 + 100_000.0,
      profile.conservative_states_by_face[0][1] * 50.0,
      500.0 * (profile.conservative_states_by_face[0][3] + 100_000.0),
    ),
  )

  with pytest.raises(ValueError, match='axisymmetric radial'):
    build_axisymmetric_free_jet_lip_expansion_seed(
      planar,
      ambient_pressure_Pa=50_000.0,
    )
  ####
  with pytest.raises(TypeError, match='not bool'):
    build_axisymmetric_free_jet_lip_expansion_seed(
      profile,
      ambient_pressure_Pa=True,
    )
  ####
####


def test_lip_seed_fails_closed_when_source_flux_replay_is_tampered():
  profile = _profile()
  tampered = replace(
    profile,
    reported_integrated_fluxes=(
      profile.reported_integrated_fluxes[0] * 1.001,
      *profile.reported_integrated_fluxes[1:],
    ),
  )

  with pytest.raises(ValueError, match='flux replay'):
    build_axisymmetric_free_jet_lip_expansion_seed(
      tampered,
      ambient_pressure_Pa=50_000.0,
    )
  ####
####


def test_lip_seed_report_retains_source_identity_and_claim_ceiling():
  profile = _profile()
  seed = build_axisymmetric_free_jet_lip_expansion_seed(
    profile,
    ambient_pressure_Pa=50_000.0,
  )
  report = seed.as_report()

  assert report['source_profile_fingerprint'] == 'a' * 64
  assert report['source_state_basis'] == 'outermost-annular-source-cell-average'
  assert report['shock_closure_verified'] is False
  assert report['global_coupling_verified'] is False
  assert report['production_claim_allowed'] is False
####
