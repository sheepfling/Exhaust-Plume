from __future__ import annotations

from dataclasses import replace
from math import cos, isfinite, sin, sqrt

import pytest

from exhaust_plume.models.moc.euler_thermodynamics import (
  dimensionalize_characteristic_state,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_state_equation import (
  _conservative_from_characteristic,
)
from exhaust_plume.models.moc.primitives import CharacteristicState


def test_characteristic_state_dimensionalizes_to_ideal_gas_euler_state() -> None:
  state = CharacteristicState(
    x_m=2.0,
    y_m=0.4,
    theta_rad=0.17,
    mach=2.4,
    gamma=1.33,
  )
  total_pressure = 750_000.0
  total_temperature = 1_600.0
  gas_constant = 287.05

  dimensionalized = dimensionalize_characteristic_state(
    state,
    total_pressure,
    total_temperature,
    gas_constant,
  )

  factor = 1.0 + 0.5 * (state.gamma - 1.0) * state.mach**2
  pressure = total_pressure / factor ** (state.gamma / (state.gamma - 1.0))
  temperature = total_temperature / factor
  density = pressure / (gas_constant * temperature)
  sound_speed = sqrt(state.gamma * gas_constant * temperature)
  speed = state.mach * sound_speed
  energy = pressure / (state.gamma - 1.0) + 0.5 * density * speed**2

  assert dimensionalized.static_pressure_Pa == pytest.approx(pressure)
  assert dimensionalized.static_temperature_K == pytest.approx(temperature)
  assert dimensionalized.density_kg_m3 == pytest.approx(density)
  assert dimensionalized.sound_speed_m_s == pytest.approx(sound_speed)
  assert dimensionalized.velocity_u_m_s == pytest.approx(speed * cos(state.theta_rad))
  assert dimensionalized.velocity_v_m_s == pytest.approx(speed * sin(state.theta_rad))
  assert dimensionalized.conservative_state_rho_rhou_rhov_E == pytest.approx(
    (
      density,
      density * speed * cos(state.theta_rad),
      density * speed * sin(state.theta_rad),
      energy,
    )
  )
  assert dimensionalized.entropy_proxy == pytest.approx(
    pressure / density**state.gamma
  )
  assert dimensionalized.as_report()['conservative_state_units'] == (
    'kg m^-3',
    'kg m^-2 s^-1',
    'kg m^-2 s^-1',
    'J m^-3',
  )
  assert all(
    isfinite(value)
    for value in (
      *dimensionalized.conservative_state_rho_rhou_rhov_E,
      dimensionalized.entropy_proxy,
    )
  )
####


def test_dimensionalized_state_rejects_inconsistent_derived_density() -> None:
  state = CharacteristicState(0.0, 0.2, 0.0, 2.0, 1.4)
  dimensionalized = dimensionalize_characteristic_state(
    state,
    400_000.0,
    1_200.0,
    287.05,
  )

  with pytest.raises(ValueError, match='density_kg_m3 is inconsistent'):
    replace(
      dimensionalized,
      density_kg_m3=dimensionalized.density_kg_m3 * 1.01,
    )
  ####
####


def test_upstream_interface_uses_shared_characteristic_dimensionalization() -> None:
  state = CharacteristicState(1.2, -0.3, -0.08, 2.15, 1.37)
  total_pressure = 532_000.0
  total_temperature = 1_475.0
  gas_constant = 286.9

  expected = dimensionalize_characteristic_state(
    state,
    total_pressure,
    total_temperature,
    gas_constant,
  )
  actual = _conservative_from_characteristic(
    state,
    total_pressure,
    total_temperature,
    gas_constant,
  )

  assert tuple(actual) == pytest.approx(
    expected.conservative_state_rho_rhou_rhov_E,
    rel=1.0e-13,
    abs=1.0e-13,
  )
####


@pytest.mark.parametrize(
  'total_pressure,total_temperature,gas_constant',
  (
    (0.0, 1_000.0, 287.05),
    (100_000.0, float('inf'), 287.05),
    (100_000.0, 1_000.0, float('nan')),
  ),
)
def test_dimensionalization_rejects_invalid_gas_controls(
  total_pressure: float,
  total_temperature: float,
  gas_constant: float,
) -> None:
  state = CharacteristicState(0.0, 0.2, 0.0, 2.0, 1.4)

  with pytest.raises(ValueError):
    dimensionalize_characteristic_state(
      state,
      total_pressure,
      total_temperature,
      gas_constant,
    )
  ####
####
