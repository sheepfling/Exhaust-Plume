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
  MOC_REFLECTED_CHARACTERISTIC_PATH_REFINEMENT_OPERATOR_ID,
  MocReflectedCharacteristicPathStatus,
  audit_reflected_characteristic_path_refinement,
)
from exhaust_plume.validation._moc_reflected_boundary_domain import (
  ReflectedBoundaryDomainStatus,
  classify_reflected_boundary_domain_point,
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
  ('characteristic_count', 'integrated_paths', 'crossing_count', 'median_error_m', 'node_count'),
  (
    (16, 108, 2, 8.54754324885465e-05, 207),
    (32, 427, 5, 4.003819523850684e-05, 764),
    (64, 1702, 9, 1.960589281694734e-05, 2934),
  ),
)
def test_reflected_plus_paths_close_and_cross_under_source_refinement(
    characteristic_count: int,
    integrated_paths: int,
    crossing_count: int,
    median_error_m: float,
  node_count: int,
):
  audit = audit_reflected_characteristic_path_refinement(
    _reflected_boundary(characteristic_count),
    path_subdivision_count=8,
  )

  assert audit.status is MocReflectedCharacteristicPathStatus.AUDITED
  assert audit.sample_count == characteristic_count + 1
  assert audit.integrated_path_count == integrated_paths
  assert len(audit.crossings) == crossing_count
  assert audit.median_endpoint_closure_error_m == pytest.approx(
    median_error_m,
    rel=2.0e-8,
  )
  assert audit.maximum_endpoint_closure_error_m is not None
  assert audit.node_component_count == 1
  assert audit.cell_component_count == 2
  assert audit.chord_plus_crossing_count < len(audit.crossings)
  assert audit.characteristic_curve_geometry_verified is False
  assert audit.shock_fit_equation_verified is False
  assert audit.physical_closure_verified is False
  assert audit.production_claim_allowed is False
  assert audit.domain_supported_node_count == 0
  assert audit.out_of_domain_node_count == node_count
  assert audit.domain_supported_path_count == 0
  assert audit.out_of_domain_path_count == audit.integrated_path_count
  assert audit.in_domain_crossing_count == 0
  assert audit.out_of_domain_crossing_count == crossing_count
  assert all(
    crossing.boundary_domain_status is ReflectedBoundaryDomainStatus.OUTSIDE_AXIAL_SUPPORT
    for crossing in audit.crossings
  )

  report = audit.as_report()
  assert report['operator_id'] == MOC_REFLECTED_CHARACTERISTIC_PATH_REFINEMENT_OPERATOR_ID
  assert report['path_model']['opposing_invariant_interpolation'] == (
    'linear-in-x-between-adjacent-boundary-sources'
  )
  assert report['checks']['characteristic_curve_geometry_verified'] is False
  assert report['checks']['production_claim_allowed'] is False
  assert report['retained_boundary_domain']['in_domain_crossing_count'] == 0
####


@pytest.mark.parametrize(
  ('point_m', 'expected'),
  (
    ((1.0, 0.5), ReflectedBoundaryDomainStatus.WITHIN_DOMAIN),
    ((2.1, 0.25), ReflectedBoundaryDomainStatus.OUTSIDE_AXIAL_SUPPORT),
    ((1.0, -0.01), ReflectedBoundaryDomainStatus.BELOW_CENTERLINE),
    ((1.0, 0.75), ReflectedBoundaryDomainStatus.ABOVE_PRESSURE_BOUNDARY),
  ),
)
def test_reflected_boundary_domain_classification_does_not_extrapolate(point_m, expected):
  classification = classify_reflected_boundary_domain_point(
    point_m,
    ((0.0, 0.0), (1.0, 0.5), (2.0, 0.25)),
    position_tolerance_m=1.0e-9,
  )

  assert classification.status is expected
####


def test_reflected_boundary_domain_classification_rejects_invalid_trace():
  classification = classify_reflected_boundary_domain_point(
    (0.5, 0.1),
    ((0.0, 0.0), (0.0, 0.2)),
    position_tolerance_m=1.0e-9,
  )

  assert classification.status is ReflectedBoundaryDomainStatus.INVALID_BOUNDARY_TRACE
####


def test_reflected_plus_path_crossings_are_stable_to_rk4_subdivision():
  boundary = _reflected_boundary(16)
  coarse = audit_reflected_characteristic_path_refinement(
    boundary,
    path_subdivision_count=4,
  )
  fine = audit_reflected_characteristic_path_refinement(
    boundary,
    path_subdivision_count=8,
  )

  assert len(coarse.crossings) == len(fine.crossings) == 2
  assert tuple(item.source_cell_indices for item in coarse.crossings) == tuple(
    item.source_cell_indices for item in fine.crossings
  )
  assert coarse.median_endpoint_closure_error_m == pytest.approx(
    fine.median_endpoint_closure_error_m,
    abs=1.0e-12,
  )
  assert all(item.k_plus_jump_rad > 0.0 for item in fine.crossings)
####


def test_reflected_plus_path_audit_fails_closed_when_boundary_is_not_converged():
  boundary = replace(
    _reflected_boundary(8),
    status=MocPrimitiveStatus.GEOMETRY_FAILURE,
  )

  audit = audit_reflected_characteristic_path_refinement(boundary)

  assert audit.status is MocReflectedCharacteristicPathStatus.SOURCE_LATTICE_FAILURE
  assert audit.tested_path_count == 0
  assert audit.crossings == ()
  assert audit.physical_closure_verified is False
  assert audit.production_claim_allowed is False
####


@pytest.mark.parametrize('subdivisions', (True, 0, 513, 2.5))
def test_reflected_plus_path_audit_rejects_invalid_subdivision_count(subdivisions):
  with pytest.raises(ValueError, match='path_subdivision_count'):
    audit_reflected_characteristic_path_refinement(
      _reflected_boundary(4),
      path_subdivision_count=subdivisions,
    )
  ####
####
