from __future__ import annotations

import pytest
from pydantic import ValidationError

from exhaust_plume import PlanarNozzleExitProfile, PlanarNozzleExitProfileStation
from exhaust_plume.models.gas import CaloricallyPerfectGas


def _station(
    gas: CaloricallyPerfectGas,
    y_m: float,
    *,
    mach: float = 2.0,
    theta_rad: float = 0.0,
    pressure_Pa: float = 100_000.0,
    temperature_K: float = 500.0,
) -> PlanarNozzleExitProfileStation:
  return PlanarNozzleExitProfileStation(
    transverse_position_m=y_m,
    mach=mach,
    flow_angle_rad=theta_rad,
    static_pressure_Pa=pressure_Pa,
    static_temperature_K=temperature_K,
    gas=gas,
  )
####


def _profile(
    stations: tuple[PlanarNozzleExitProfileStation, ...],
    *,
    half_height_m: float = 0.1,
    expected_mass_flow: float | None = None,
) -> PlanarNozzleExitProfile:
  return PlanarNozzleExitProfile(
    profile_id='planar-source-fixture',
    source_reference='synthetic test fixture',
    source_sha256='b' * 64,
    exit_half_height_m=half_height_m,
    stations=stations,
    expected_mass_flow_rate_kg_per_s_per_m=expected_mass_flow,
  )
####


def test_planar_exit_profile_integrates_mass_flow_per_unit_span() -> None:
  gas = CaloricallyPerfectGas.dry_air(gamma=1.33)
  stations = tuple(_station(gas, y) for y in (-0.1, 0.0, 0.1))
  expected = stations[0].axial_mass_flux_kg_per_m2_s * 0.2

  profile = _profile(stations, expected_mass_flow=expected)

  assert profile.integrated_mass_flow_rate_kg_per_s_per_m == pytest.approx(expected)
  assert profile.mass_flow_relative_residual == pytest.approx(0.0, abs=1.0e-12)
  assert profile.as_report()['geometry'] == 'planar-cartesian-full-height'
  assert profile.physical_validation_verified is False
  assert profile.production_claim_allowed is False
####


@pytest.mark.parametrize(
  ('positions', 'message'),
  (
    ((-0.09, 0.0, 0.1), 'lower nozzle lip'),
    ((-0.1, 0.0, 0.09), 'upper nozzle lip'),
    ((-0.1, 0.04, 0.1), 'centerline once'),
    ((-0.1, 0.0, 0.0, 0.1), 'increase strictly'),
  ),
)
def test_planar_exit_profile_rejects_invalid_transverse_support(
    positions: tuple[float, ...],
    message: str,
) -> None:
  gas = CaloricallyPerfectGas.dry_air()
  with pytest.raises(ValidationError, match=message):
    _profile(tuple(_station(gas, y) for y in positions))
  ####
####


def test_planar_exit_profile_rejects_nonzero_centerline_turn_and_bad_flow() -> None:
  gas = CaloricallyPerfectGas.dry_air()
  with pytest.raises(ValidationError, match='zero on the centerline'):
    _profile((
      _station(gas, -0.1),
      _station(gas, 0.0, theta_rad=1.0e-4),
      _station(gas, 0.1),
    ))
  ####

  with pytest.raises(ValidationError, match='mass flow per span does not match'):
    PlanarNozzleExitProfile(
      profile_id='bad-mass-flow',
      source_reference='synthetic test fixture',
      exit_half_height_m=0.1,
      stations=tuple(_station(gas, y) for y in (-0.1, 0.0, 0.1)),
      expected_mass_flow_rate_kg_per_s_per_m=1.0,
    )
  ####
####
