from __future__ import annotations

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc import (
  assemble_reflected_characteristic_zone,
  solve_reflected_free_boundary,
  solve_underexpanded_expansion_fan,
)
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.validation import (
  MOC_REFLECTED_BOUNDARY_CHARACTERISTIC_CROSSING_OPERATOR_ID,
  MocReflectedBoundaryCharacteristicCrossingStatus,
  audit_reflected_boundary_characteristic_crossings,
)


def _reflected_zone(mach: float, characteristic_count: int):
  gas = CaloricallyPerfectGas.dry_air()
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=mach,
      total_pressure_Pa=2.0e6,
      total_temperature_K=900.0,
      exit_radius_m=0.05,
    ),
    gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=101325.0, temperature_K=300.0),
    gas,
  )
  fan = solve_underexpanded_expansion_fan(
    exit_state,
    ambient,
    characteristic_count=characteristic_count,
  )
  boundary = solve_reflected_free_boundary(fan, exit_state, ambient)
  assert fan.converged
  assert boundary.converged
  return assemble_reflected_characteristic_zone(
    fan,
    boundary,
    total_pressure_Pa=exit_state.total_pressure_Pa,
  )
####


@pytest.mark.parametrize('mach', (1.9, 2.0))
def test_state_carrying_boundary_traces_have_no_adjacent_crossings_in_open_zone(
  mach: float,
) -> None:
  zone = _reflected_zone(mach, 64)

  audit = audit_reflected_boundary_characteristic_crossings(zone)

  assert audit.status is MocReflectedBoundaryCharacteristicCrossingStatus.NO_INTERSECTIONS_WITHIN_ZONE
  assert audit.characteristic_trace_count == 65
  assert audit.tested_adjacent_trace_pair_count == 64
  assert audit.tested_segment_pair_count > 0
  assert audit.intersections == ()
  assert audit.maximum_absolute_k_plus_residual_rad is not None
  assert audit.maximum_absolute_k_plus_residual_rad <= 1.0e-10
  assert audit.maximum_absolute_k_minus_residual_rad is not None
  assert audit.maximum_absolute_k_minus_residual_rad <= 1.0e-10
  report = audit.as_report()
  assert report['operator_id'] == MOC_REFLECTED_BOUNDARY_CHARACTERISTIC_CROSSING_OPERATOR_ID
  assert report['shock_fit_equation_verified'] is False
  assert report['physical_closure_verified'] is False
  assert report['production_claim_allowed'] is False
####
