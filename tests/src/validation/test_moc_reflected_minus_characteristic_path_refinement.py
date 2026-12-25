from __future__ import annotations

from dataclasses import replace

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc.boundary import solve_reflected_free_boundary
from exhaust_plume.models.moc.fan import solve_underexpanded_expansion_fan
from exhaust_plume.models.moc.primitives import MocPrimitiveStatus
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.validation import (
  MOC_REFLECTED_MINUS_PATH_REFINEMENT_OPERATOR_ID,
  MocReflectedMinusPathStatus,
  audit_reflected_minus_characteristic_path_refinement,
)
from exhaust_plume.validation._moc_reflected_boundary_domain import (
  ReflectedBoundaryDomainStatus,
)


def _reflected_boundary(characteristic_count: int):
  gas = CaloricallyPerfectGas.dry_air()
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=2.0,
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
  return boundary
####


@pytest.mark.parametrize(
  ('characteristic_count', 'integrated_paths', 'reversed_paths', 'median_error_m', 'node_count'),
  (
    (16, 190, 1, 1.9402042374245035e-03, 207),
    (32, 731, 2, 9.602393293296426e-04, 764),
    (64, 2869, 8, 4.841439447613917e-04, 2934),
  ),
)
def test_reflected_minus_paths_retain_order_and_close_under_source_refinement(
    characteristic_count: int,
    integrated_paths: int,
    reversed_paths: int,
    median_error_m: float,
  node_count: int,
):
  audit = audit_reflected_minus_characteristic_path_refinement(
    _reflected_boundary(characteristic_count),
    path_subdivision_count=8,
  )

  assert audit.status is MocReflectedMinusPathStatus.AUDITED
  assert audit.sample_count == characteristic_count + 1
  assert audit.integrated_path_count == integrated_paths
  assert audit.reversed_source_order_path_count == reversed_paths
  assert audit.endpoint_supported_path_count == integrated_paths
  assert audit.unsupported_path_count == audit.tested_path_count - integrated_paths
  assert audit.median_endpoint_closure_error_m == pytest.approx(
    median_error_m,
    rel=2.0e-8,
  )
  assert audit.maximum_endpoint_closure_error_m is not None
  assert audit.node_component_count == 1
  assert audit.cell_component_count == 2
  assert audit.characteristic_curve_geometry_verified is False
  assert audit.shock_fit_equation_verified is False
  assert audit.physical_closure_verified is False
  assert audit.production_claim_allowed is False
  assert audit.domain_supported_node_count == 0
  assert audit.out_of_domain_node_count == node_count
  assert audit.domain_supported_path_count == 0
  assert audit.out_of_domain_path_count == audit.integrated_path_count
  assert audit.in_domain_crossing_count == 0
  assert audit.out_of_domain_crossing_count == len(audit.crossings)
  assert all(
    crossing.boundary_domain_status is ReflectedBoundaryDomainStatus.OUTSIDE_AXIAL_SUPPORT
    for crossing in audit.crossings
  )
  assert all(
    0 <= crossing.source_cell_indices[0] < audit.sample_count - 1
    and 0 <= crossing.source_cell_indices[1] < audit.sample_count - 1
    for crossing in audit.crossings
  )

  report = audit.as_report()
  assert report['operator_id'] == MOC_REFLECTED_MINUS_PATH_REFINEMENT_OPERATOR_ID
  assert report['path_model']['path_direction'] == (
    'ordered-by-increasing-x-with-source-reversal-recorded'
  )
  assert report['checks']['characteristic_curve_geometry_verified'] is False
  assert report['checks']['production_claim_allowed'] is False
  assert report['retained_boundary_domain']['in_domain_crossing_count'] == 0
####


def test_reflected_minus_path_crossings_are_stable_to_rk4_subdivision():
  boundary = _reflected_boundary(16)
  coarse = audit_reflected_minus_characteristic_path_refinement(
    boundary,
    path_subdivision_count=8,
  )
  fine = audit_reflected_minus_characteristic_path_refinement(
    boundary,
    path_subdivision_count=16,
  )

  assert tuple(item.source_cell_indices for item in coarse.crossings) == tuple(
    item.source_cell_indices for item in fine.crossings
  )
  assert coarse.median_endpoint_closure_error_m == pytest.approx(
    fine.median_endpoint_closure_error_m,
    abs=1.0e-12,
  )
####


def test_reflected_minus_path_audit_fails_closed_when_boundary_is_not_converged():
  boundary = replace(
    _reflected_boundary(8),
    status=MocPrimitiveStatus.GEOMETRY_FAILURE,
  )

  audit = audit_reflected_minus_characteristic_path_refinement(boundary)

  assert audit.status is MocReflectedMinusPathStatus.SOURCE_LATTICE_FAILURE
  assert audit.tested_path_count == 0
  assert audit.crossings == ()
  assert audit.physical_closure_verified is False
  assert audit.production_claim_allowed is False
####


@pytest.mark.parametrize('subdivisions', (True, 0, 129, 2.5))
def test_reflected_minus_path_audit_rejects_invalid_subdivision_count(subdivisions):
  with pytest.raises(ValueError, match='path_subdivision_count'):
    audit_reflected_minus_characteristic_path_refinement(
      _reflected_boundary(4),
      path_subdivision_count=subdivisions,
    )
  ####
####
