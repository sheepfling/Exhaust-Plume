from __future__ import annotations

from math import isclose

import pytest

from exhaust_plume import CaloricallyPerfectGas, NozzleExitInput, derive_uniform_nozzle_exit
from exhaust_plume.contracts.handoff import PlumeFluxSection
from exhaust_plume.contracts.visualization import extract_engineering_flux_section_data


def _section(**overrides: object) -> PlumeFluxSection:
  values: dict[str, object] = {
    'center_plume_m': (0.0, 0.0, 0.0),
    'normal_plume': (1.0, 0.0, 0.0),
    'area_m2': 1.0,
    'mass_flow_kg_s': 2.0,
    'momentum_flux_plume_n': (10.0, 0.0, 0.0),
    'total_enthalpy_flux_w': 1000.0,
    'species_mass_flow_rates_kg_s': (('exhaust', 2.0),),
    'pressure_Pa': 100_000.0,
    'characteristic_radius_m': 0.5,
  }
  values.update(overrides)
  return PlumeFluxSection(**values)
####


def test_nozzle_handoff_retains_pressure_thrust_and_reconciles_species() -> None:
  gas = CaloricallyPerfectGas.dry_air()
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=2.0,
      total_pressure_Pa=1_000_000.0,
      total_temperature_K=900.0,
      exit_radius_m=0.4,
    ),
    gas,
  )
  ambient_pressure = 101_325.0

  section = PlumeFluxSection.from_nozzle_exit(exit_state, ambient_pressure_Pa=ambient_pressure)

  assert section.ambient_pressure_Pa == ambient_pressure
  assert section.pressure_match_relative_residual == pytest.approx(
    abs(section.pressure_Pa - ambient_pressure) / ambient_pressure,
  )
  assert sum(rate for _, rate in section.species_mass_flow_rates_kg_s) == pytest.approx(section.mass_flow_kg_s)
  visual_data = extract_engineering_flux_section_data(section).model_dump()
  assert visual_data['ambient_pressure_Pa'] == ambient_pressure
  assert visual_data['pressure_match_relative_residual'] == section.pressure_match_relative_residual
  assert visual_data['advective_momentum_flux_plume_n'] == list(section.advective_momentum_flux_plume_n)
  assert visual_data['pressure_thrust_flux_plume_n'] == list(section.pressure_thrust_flux_plume_n)
  for total, advective, pressure in zip(
    section.momentum_flux_plume_n,
    section.advective_momentum_flux_plume_n,
    section.pressure_thrust_flux_plume_n,
  ):
    assert total == pytest.approx(advective + pressure)
  ####
  for observed, normal_component in zip(
    section.pressure_thrust_flux_plume_n,
    section.normal_plume,
  ):
    expected = (section.pressure_Pa - ambient_pressure) * section.area_m2 * normal_component
    assert isclose(observed, expected, rel_tol=1.0e-10, abs_tol=1.0e-10)
  ####
####


def test_handoff_rejects_species_flow_that_does_not_reconcile() -> None:
  with pytest.raises(ValueError, match='reconcile with total mass flow'):
    _section(species_mass_flow_rates_kg_s=(('exhaust', 1.9),))
  ####
####


def test_handoff_rejects_duplicate_species_names() -> None:
  with pytest.raises(ValueError, match='unique species names'):
    _section(species_mass_flow_rates_kg_s=(('exhaust', 1.0), ('exhaust', 1.0)))
  ####
####


def test_handoff_rejects_inconsistent_momentum_decomposition() -> None:
  with pytest.raises(ValueError, match='momentum flux must equal'):
    _section(
      momentum_flux_plume_n=(9_999.0, 0.0, 0.0),
      ambient_pressure_Pa=100_000.0,
      advective_momentum_flux_plume_n=(9.0, 0.0, 0.0),
      pressure_thrust_flux_plume_n=(0.0, 0.0, 0.0),
    )
  ####
####


def test_handoff_rejects_pressure_thrust_with_wrong_pressure_closure() -> None:
  with pytest.raises(ValueError, match='pressure-thrust momentum does not close'):
    _section(
      momentum_flux_plume_n=(9_999.0, 0.0, 0.0),
      pressure_Pa=110_000.0,
      ambient_pressure_Pa=100_000.0,
      advective_momentum_flux_plume_n=(0.0, 0.0, 0.0),
      pressure_thrust_flux_plume_n=(9_999.0, 0.0, 0.0),
    )
  ####
####
