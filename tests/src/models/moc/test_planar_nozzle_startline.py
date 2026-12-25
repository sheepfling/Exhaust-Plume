from __future__ import annotations

import pytest

from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.moc import (
  MocPlanarNozzleStartlineStatus,
  build_planar_nozzle_startline,
  rotational_interior_characteristic_point,
)
from exhaust_plume.models.nozzle import (
  PlanarNozzleExitProfile,
  PlanarNozzleExitProfileStation,
)


def _profile(
    *,
    gamma: float = 1.33,
    mach: tuple[float, ...] = (2.0, 2.0, 2.0),
    temperatures_K: tuple[float, ...] = (500.0, 500.0, 500.0),
) -> PlanarNozzleExitProfile:
  gas = CaloricallyPerfectGas.dry_air(gamma=gamma)
  positions = (-0.1, 0.0, 0.1)
  angles = (-0.02, 0.0, 0.02)
  stations = tuple(
    PlanarNozzleExitProfileStation(
      transverse_position_m=y,
      mach=local_mach,
      flow_angle_rad=angle,
      static_pressure_Pa=100_000.0,
      static_temperature_K=temperature,
      gas=gas,
    )
    for y, angle, local_mach, temperature in zip(
      positions,
      angles,
      mach,
      temperatures_K,
      strict=True,
    )
  )
  return PlanarNozzleExitProfile(
    profile_id='planar-startline-fixture',
    source_reference='synthetic test fixture',
    source_sha256='c' * 64,
    exit_half_height_m=0.1,
    stations=stations,
  )
####


def test_planar_profile_maps_to_exact_entropy_aware_startline() -> None:
  profile = _profile()

  result = build_planar_nozzle_startline(profile, x_m=0.25)

  assert result.status is MocPlanarNozzleStartlineStatus.CONVERGED_RESEARCH_INPUT
  assert result.converged
  assert result.profile_id == profile.profile_id
  assert result.profile_digest_sha256 == canonical_digest(profile)
  assert result.source_sha256 == profile.source_sha256
  assert result.x_m == pytest.approx(0.25)
  assert result.total_temperature_K == pytest.approx(
    profile.stations[1].total_temperature_K,
  )
  assert tuple(state.y_m for state in result.states) == (-0.1, 0.0, 0.1)
  assert tuple(state.theta_rad for state in result.states) == (-0.02, 0.0, 0.02)
  assert result.states[1].entropy_over_R == pytest.approx(0.0)
  assert all(state.x_m == 0.25 for state in result.states)
  opposite_lip_crossing = rotational_interior_characteristic_point(
    result.states[0],
    result.states[-1],
  )
  assert opposite_lip_crossing.converged
  assert opposite_lip_crossing.state is not None
  assert opposite_lip_crossing.point_m is not None
  assert opposite_lip_crossing.point_m[0] > result.x_m
  assert result.physical_validation_verified is False
  assert result.physical_closure_verified is False
  assert result.production_claim_allowed is False
####


def test_planar_profile_startline_rejects_subsonic_station() -> None:
  result = build_planar_nozzle_startline(
    _profile(mach=(2.0, 0.8, 2.0)),
    x_m=0.0,
  )

  assert result.status is MocPlanarNozzleStartlineStatus.SUBSONIC_STATION_UNSUPPORTED
  assert result.states == ()
  assert result.total_temperature_K is None
  assert result.production_claim_allowed is False
####


def test_planar_profile_startline_rejects_total_enthalpy_mismatch() -> None:
  result = build_planar_nozzle_startline(
    _profile(temperatures_K=(500.0, 500.0, 510.0)),
    x_m=0.0,
  )

  assert result.status is MocPlanarNozzleStartlineStatus.TOTAL_ENTHALPY_MISMATCH
  assert result.states == ()
####


def test_planar_profile_startline_rejects_gas_model_mismatch() -> None:
  air = CaloricallyPerfectGas.dry_air(gamma=1.33)
  other_gas = CaloricallyPerfectGas.dry_air(gamma=1.4)
  changed = PlanarNozzleExitProfile(
    profile_id='planar-gas-mismatch-fixture',
    source_reference='synthetic test fixture',
    exit_half_height_m=0.1,
    stations=(
      PlanarNozzleExitProfileStation(
        transverse_position_m=-0.1,
        mach=2.0,
        flow_angle_rad=-0.02,
        static_pressure_Pa=100_000.0,
        static_temperature_K=500.0,
        gas=air,
      ),
      PlanarNozzleExitProfileStation(
        transverse_position_m=0.0,
        mach=2.1,
        flow_angle_rad=0.0,
        static_pressure_Pa=100_000.0,
        static_temperature_K=500.0,
        gas=other_gas,
      ),
      PlanarNozzleExitProfileStation(
        transverse_position_m=0.1,
        mach=2.0,
        flow_angle_rad=0.02,
        static_pressure_Pa=100_000.0,
        static_temperature_K=500.0,
        gas=air,
      ),
    ),
  )

  result = build_planar_nozzle_startline(changed, x_m=0.0)

  assert result.status is MocPlanarNozzleStartlineStatus.GAS_MODEL_MISMATCH
  assert result.states == ()
####
