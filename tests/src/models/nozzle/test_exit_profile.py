from __future__ import annotations

import pytest
from pydantic import ValidationError

from exhaust_plume import NozzleExitProfile as RootNozzleExitProfile
from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import NozzleExitProfile, NozzleExitProfileStation


def _station(
  gas: CaloricallyPerfectGas,
  radius_m: float,
  *,
  mach: float = 2.0,
  flow_angle_rad: float = 0.0,
  static_pressure_Pa: float = 100_000.0,
  static_temperature_K: float = 500.0,
) -> NozzleExitProfileStation:
  return NozzleExitProfileStation(
    radius_m=radius_m,
    mach=mach,
    flow_angle_rad=flow_angle_rad,
    static_pressure_Pa=static_pressure_Pa,
    static_temperature_K=static_temperature_K,
    gas=gas,
  )
####


def test_uniform_exit_profile_integrates_to_circular_mass_flow() -> None:
  gas = CaloricallyPerfectGas.dry_air(gamma=1.33)
  radius = 0.12
  stations = tuple(_station(gas, radius * fraction) for fraction in (0.0, 0.5, 1.0))
  expected_mass_flow = (
    stations[0].density_kgpm3
    * stations[0].velocity_mps
    * 3.141592653589793
    * radius**2
  )

  profile = NozzleExitProfile(
    profile_id='uniform-check',
    source_reference='solver-generated test fixture',
    source_sha256='a' * 64,
    exit_radius_m=radius,
    stations=stations,
    expected_mass_flow_rate_kgps=expected_mass_flow,
  )

  assert RootNozzleExitProfile is NozzleExitProfile
  assert profile.integrated_mass_flow_rate_kgps == pytest.approx(
    expected_mass_flow,
    rel=1.0e-12,
  )
  assert profile.mass_flow_relative_residual == pytest.approx(0.0, abs=1.0e-12)
  assert stations[0].axial_velocity_mps == pytest.approx(stations[0].velocity_mps)
  assert stations[0].total_pressure_Pa > stations[0].static_pressure_Pa
  assert stations[0].total_temperature_K > stations[0].static_temperature_K
  assert profile.source_kind.value == 'profiled-exit'
  assert profile.physical_validation_verified is False
  assert profile.production_claim_allowed is False
  assert profile.as_report()['station_count'] == 3
####


def test_exit_profile_accepts_a_subsonic_wall_station() -> None:
  gas = CaloricallyPerfectGas.dry_air()
  profile = NozzleExitProfile(
    profile_id='boundary-layer-check',
    source_reference='solver-generated test fixture',
    exit_radius_m=0.1,
    stations=(
      _station(gas, 0.0),
      _station(gas, 0.05, mach=1.7),
      _station(gas, 0.1, mach=0.8),
    ),
  )

  assert profile.stations[-1].mach < 1.0
  assert profile.stations[-1].axial_velocity_mps > 0.0
  assert profile.expected_mass_flow_rate_kgps is None
  assert profile.mass_flow_relative_residual is None
####


@pytest.mark.parametrize(
  ('stations', 'message'),
  (
    ((0.01, 0.05, 0.1), 'centerline'),
    ((0.0, 0.11, 0.1), 'increase strictly'),
    ((0.0, 0.05, 0.09), 'match exit_radius'),
  ),
)
def test_exit_profile_rejects_invalid_radial_support(
  stations: tuple[float, float, float],
  message: str,
) -> None:
  gas = CaloricallyPerfectGas.dry_air()
  with pytest.raises(ValidationError, match=message):
    NozzleExitProfile(
      profile_id='invalid-support',
      source_reference='solver-generated test fixture',
      exit_radius_m=0.1,
      stations=tuple(_station(gas, radius) for radius in stations),
    )
  ####
####


def test_exit_profile_rejects_nonzero_centerline_turn_and_bad_mass_flow() -> None:
  gas = CaloricallyPerfectGas.dry_air()
  with pytest.raises(ValidationError, match='flow angle must be zero'):
    NozzleExitProfile(
      profile_id='invalid-centerline-turn',
      source_reference='solver-generated test fixture',
      exit_radius_m=0.1,
      stations=(
        _station(gas, 0.0, flow_angle_rad=1.0e-4),
        _station(gas, 0.05),
        _station(gas, 0.1),
      ),
    )
  ####

  with pytest.raises(ValidationError, match='mass flow does not match'):
    NozzleExitProfile(
      profile_id='invalid-mass-flow',
      source_reference='solver-generated test fixture',
      exit_radius_m=0.1,
      stations=tuple(_station(gas, radius) for radius in (0.0, 0.05, 0.1)),
      expected_mass_flow_rate_kgps=1.0,
    )
  ####
####
