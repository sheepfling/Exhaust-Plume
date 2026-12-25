from __future__ import annotations

from dataclasses import replace
from math import pi

import pytest

from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryGeometry,
  MocEulerSourceBoundaryProfile,
  MocEulerSourceBoundaryProfileAuditStatus,
  build_moc_euler_uniform_nozzle_exit_profile,
  measure_moc_euler_source_boundary_profile,
)
from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import (
  NozzleGeometry,
  ThroatConfiguration,
  derive_nozzle_exit_from_geometry,
)


_STATE = (1.0, 1000.0, 0.0, 750000.0)
_PLANAR_FLUXES = (500.0, 550000.0, 0.0, 425000000.0)


def _profile(
  *,
  geometry: MocEulerSourceBoundaryGeometry = (
    MocEulerSourceBoundaryGeometry.PLANAR_PER_UNIT_DEPTH
  ),
  edges: tuple[float, ...] = (0.0, 0.5),
  reported_fluxes: tuple[float, float, float, float] = _PLANAR_FLUXES,
) -> MocEulerSourceBoundaryProfile:
  return MocEulerSourceBoundaryProfile(
    source_solver_id='nozzle-test-solver-v1',
    source_result_fingerprint='a' * 64,
    equation_of_state_id='calorically-perfect-gas-v1',
    geometry=geometry,
    x_station_m=0.0,
    transverse_face_edges_m=edges,
    conservative_states_by_face=tuple(_STATE for _ in range(len(edges) - 1)),
    gamma_by_face=tuple(1.4 for _ in range(len(edges) - 1)),
    gas_constant_J_kgK_by_face=tuple(287.05 for _ in range(len(edges) - 1)),
    reported_integrated_fluxes=reported_fluxes,
  )
####


def test_source_boundary_profile_replays_planar_conservative_fluxes():
  profile = _profile()

  audit = measure_moc_euler_source_boundary_profile(profile)

  assert audit.status is MocEulerSourceBoundaryProfileAuditStatus.VERIFIED
  assert audit.converged
  assert audit.integrated_fluxes == pytest.approx(_PLANAR_FLUXES)
  assert profile.normal_mach_by_face[0] > 1.0
  assert profile.integrated_flux_units == (
    'kg s^-1 m^-1',
    'N m^-1',
    'N m^-1',
    'W m^-1',
  )
  assert audit.source_output_match_verified is False
  assert audit.global_coupling_verified is False
  assert audit.production_claim_allowed is False
####


def test_source_boundary_profile_uses_axisymmetric_annular_measure():
  profile = _profile(
    geometry=MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL,
    reported_fluxes=tuple(value * (pi / 2.0) for value in _PLANAR_FLUXES),
  )

  audit = measure_moc_euler_source_boundary_profile(profile)

  assert audit.converged
  assert audit.integrated_fluxes == pytest.approx(
    tuple(value * (pi / 2.0) for value in _PLANAR_FLUXES)
  )
  assert profile.integrated_flux_units == ('kg s^-1', 'N', 'N', 'W')
####


def test_source_boundary_profile_rejects_mismatched_source_flux_report():
  profile = _profile()
  mismatched = replace(
    profile,
    reported_integrated_fluxes=(505.0, *_PLANAR_FLUXES[1:]),
  )

  audit = measure_moc_euler_source_boundary_profile(mismatched)

  assert audit.status is MocEulerSourceBoundaryProfileAuditStatus.FLUX_MISMATCH
  assert audit.converged is False
  assert audit.flux_residuals[0] == pytest.approx(-5.0)
####


def test_source_boundary_profile_rejects_subsonic_or_mixed_source_faces():
  with pytest.raises(ValueError, match='strictly supersonic'):
    replace(
      _profile(),
      conservative_states_by_face=((1.0, 100.0, 0.0, 255000.0),),
    )
  ####
####


def test_source_boundary_profile_requires_fingerprint_bound_to_one_result():
  with pytest.raises(ValueError, match='lowercase SHA-256'):
    replace(_profile(), source_result_fingerprint='not-a-digest')
  ####
####


def _derived_uniform_nozzle_exit(total_pressure_Pa: float = 500_000.0):
  gas = CaloricallyPerfectGas.dry_air()
  geometry = NozzleGeometry(
    geometry_id='source-profile-test-nozzle',
    throat=ThroatConfiguration(area_m2=0.002),
    exit_area_m2=0.01,
  )
  exit_state = derive_nozzle_exit_from_geometry(
    geometry,
    total_pressure_Pa=total_pressure_Pa,
    total_temperature_K=1200.0,
    gas=gas,
  )
  return geometry, exit_state
####


def test_uniform_nozzle_exit_builds_fingerprint_bound_axisymmetric_profile():
  nozzle_geometry, exit_state = _derived_uniform_nozzle_exit()
  edges = tuple(exit_state.radius_m * index / 4 for index in range(5))

  profile = build_moc_euler_uniform_nozzle_exit_profile(
    exit_state,
    nozzle_geometry=nozzle_geometry,
    transverse_face_edges_m=edges,
  )
  replay = measure_moc_euler_source_boundary_profile(profile)

  assert profile.geometry is MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL
  assert profile.source_solver_id == (
    'quasi-1d-isentropic-nozzle-geometry-v1'
  )
  assert profile.transverse_face_edges_m == pytest.approx(edges)
  assert len(set(profile.conservative_states_by_face)) == 1
  assert replay.integrated_fluxes[0] == pytest.approx(
    exit_state.mass_flow_rate_kgps
  )
  assert replay.converged
  assert replay.source_output_match_verified is False
  assert replay.global_coupling_verified is False
  assert replay.production_claim_allowed is False

  rebuilt = build_moc_euler_uniform_nozzle_exit_profile(
    exit_state,
    nozzle_geometry=nozzle_geometry,
    transverse_face_edges_m=edges,
  )
  changed_geometry, changed_state = _derived_uniform_nozzle_exit(
    total_pressure_Pa=600_000.0
  )
  changed = build_moc_euler_uniform_nozzle_exit_profile(
    changed_state,
    nozzle_geometry=changed_geometry,
    transverse_face_edges_m=edges,
  )
  assert rebuilt.source_result_fingerprint == profile.source_result_fingerprint
  assert changed.source_result_fingerprint != profile.source_result_fingerprint
####


def test_uniform_nozzle_profile_requires_full_exact_radial_extent():
  nozzle_geometry, exit_state = _derived_uniform_nozzle_exit()
  with pytest.raises(ValueError, match='start at radius zero'):
    build_moc_euler_uniform_nozzle_exit_profile(
      exit_state,
      nozzle_geometry=nozzle_geometry,
      transverse_face_edges_m=(0.01, exit_state.radius_m),
    )
  ####
  with pytest.raises(ValueError, match='exact nozzle exit radius'):
    build_moc_euler_uniform_nozzle_exit_profile(
      exit_state,
      nozzle_geometry=nozzle_geometry,
      transverse_face_edges_m=(0.0, 0.5 * exit_state.radius_m),
    )
  ####
####


def test_uniform_nozzle_profile_rejects_exit_state_with_inconsistent_mass_flow():
  nozzle_geometry, exit_state = _derived_uniform_nozzle_exit()
  inconsistent = exit_state.model_copy(
    update={'mass_flow_rate_kgps': exit_state.mass_flow_rate_kgps * 1.01}
  )
  edges = (0.0, exit_state.radius_m / 2, exit_state.radius_m)

  with pytest.raises(ValueError, match='mass flux conflicts'):
    build_moc_euler_uniform_nozzle_exit_profile(
      inconsistent,
      nozzle_geometry=nozzle_geometry,
      transverse_face_edges_m=edges,
    )
  ####
####


def test_uniform_nozzle_profile_rejects_nonuniform_source_provenance_or_turn():
  nozzle_geometry, exit_state = _derived_uniform_nozzle_exit()
  edges = (0.0, exit_state.radius_m)

  with pytest.raises(ValueError, match='requires zero exit flow angle'):
    build_moc_euler_uniform_nozzle_exit_profile(
      exit_state.model_copy(update={'flow_angle_rad': 0.01}),
      nozzle_geometry=nozzle_geometry,
      transverse_face_edges_m=edges,
    )
  ####

  profiled_state = exit_state.model_copy(
    update={'source_kind': 'profiled-exit'}
  )
  with pytest.raises(ValueError, match='geometry-derived isentropic'):
    build_moc_euler_uniform_nozzle_exit_profile(
      profiled_state,
      nozzle_geometry=nozzle_geometry,
      transverse_face_edges_m=edges,
    )
  ####
####
