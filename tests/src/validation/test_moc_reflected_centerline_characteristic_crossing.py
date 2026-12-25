from __future__ import annotations

from dataclasses import replace

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc.primitives import (
  CharacteristicPointResult,
  CharacteristicState,
  MocPrimitiveStatus,
)
from exhaust_plume.models.moc.topology import validate_moc_mesh
from exhaust_plume.models.moc.zone import (
  MocCharacteristicNode,
  MocReflectedCharacteristicZoneResult,
  MocZoneAssemblyStatus,
  assemble_reflected_characteristic_zone,
)
from exhaust_plume.models.moc import (
  solve_reflected_free_boundary,
  solve_underexpanded_expansion_fan,
)
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.validation import (
  MOC_REFLECTED_CENTERLINE_CHARACTERISTIC_CROSSING_OPERATOR_ID,
  MocReflectedCenterlineCharacteristicCrossingStatus,
  audit_reflected_centerline_characteristic_crossings,
)


def _reflected_zone(mach: float, total_pressure_Pa: float, count: int = 64):
  gas = CaloricallyPerfectGas.dry_air()
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=mach,
      total_pressure_Pa=total_pressure_Pa,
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
    characteristic_count=count,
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


def test_source_derived_centerline_cplus_traces_do_not_cross_in_open_zones():
  for mach, total_pressure in (
    (1.9, 2.0e6),
    (2.0, 2.0e6),
    (2.5, 2.0e6),
    (2.5, 5.0e6),
    (3.0, 5.0e6),
    (3.0, 10.0e6),
  ):
    zone = _reflected_zone(mach, total_pressure)

    audit = audit_reflected_centerline_characteristic_crossings(zone)

    assert audit.status is (
      MocReflectedCenterlineCharacteristicCrossingStatus
      .NO_INTERSECTIONS_WITHIN_ZONE
    )
    assert audit.characteristic_trace_count == 65
    assert audit.tested_adjacent_trace_pair_count == 64
    assert audit.tested_segment_pair_count > 0
    assert audit.intersections == ()
    assert audit.maximum_absolute_k_plus_residual_rad is not None
    assert audit.maximum_absolute_k_plus_residual_rad <= 1.0e-10
    assert audit.maximum_absolute_k_minus_residual_rad is not None
    assert audit.maximum_absolute_k_minus_residual_rad <= 1.0e-10
    report = audit.as_report()
    assert report['operator_id'] == (
      MOC_REFLECTED_CENTERLINE_CHARACTERISTIC_CROSSING_OPERATOR_ID
    )
    assert report['checks']['shock_fit_equation_verified'] is False
    assert report['checks']['physical_closure_verified'] is False
    assert report['checks']['production_claim_allowed'] is False
  ####
####


def _synthetic_crossing_zone() -> MocReflectedCharacteristicZoneResult:
  """Return a test-only triangular lattice with one C+ trace crossing."""

  centerline_sources = tuple(
    CharacteristicState(float(index), 0.0, 0.1, 2.0)
    for index in range(3)
  )
  boundary_sources = tuple(
    CharacteristicState(0.0, float(index), 0.1, 2.0)
    for index in range(3)
  )
  coordinates = {
    (0, 0): (-1.0, 0.5),
    (1, 0): (0.0, 1.0),
    (1, 1): (1.0, 0.0),
    (2, 0): (0.0, 0.0),
    (2, 1): (1.0, 1.0),
    (2, 2): (2.0, 0.0),
  }
  nodes = []
  for centerline_index in range(3):
    for boundary_index in range(centerline_index + 1):
      point = coordinates[(centerline_index, boundary_index)]
      state = CharacteristicState(*point, 0.1, 2.0)
      point_result = CharacteristicPointResult(
        status=MocPrimitiveStatus.CONVERGED,
        state=state,
        point_m=point,
        invariant_residual_plus=0.0,
        invariant_residual_minus=0.0,
        geometry_residual=0.0,
        iterations=1,
      )
      nodes.append(
        MocCharacteristicNode(
          centerline_index=centerline_index,
          boundary_index=boundary_index,
          point_m=point,
          state=state,
          point_result=point_result,
        )
      )
    ####
  ####
  return MocReflectedCharacteristicZoneResult(
    status=MocZoneAssemblyStatus.CONVERGED_OPEN,
    characteristic_count=2,
    nodes=tuple(nodes),
    cells=(),
    topology=validate_moc_mesh(()),
    coverage_area_m2=None,
    coverage_area_residual_m2=None,
    physical_closure_status='test-only-open',
    shock_closure_status='test-only-open',
    centerline_states=centerline_sources,
    boundary_states=boundary_sources,
  )
####


def test_centerline_trace_audit_detects_a_transverse_same_family_crossing():
  audit = audit_reflected_centerline_characteristic_crossings(
    _synthetic_crossing_zone()
  )

  assert audit.status is (
    MocReflectedCenterlineCharacteristicCrossingStatus.INTERSECTIONS_FOUND
  )
  assert audit.tested_adjacent_trace_pair_count == 2
  assert audit.transverse_intersection_count >= 1
  assert audit.intersections[0].centerline_source_indices == (1, 2)
  assert audit.intersections[0].point_m == (0.5, 0.5)
  assert audit.physical_closure_verified is False
  assert audit.production_claim_allowed is False
####


def test_centerline_trace_audit_rejects_node_state_geometry_mismatch():
  zone = _synthetic_crossing_zone()
  first = zone.nodes[0]
  moved_state = CharacteristicState(
    first.state.x_m + 0.1,
    first.state.y_m,
    first.state.theta_rad,
    first.state.mach,
    first.state.gamma,
  )
  invalid_zone = replace(
    zone,
    nodes=(replace(first, state=moved_state), *zone.nodes[1:]),
  )

  audit = audit_reflected_centerline_characteristic_crossings(invalid_zone)

  assert audit.status is (
    MocReflectedCenterlineCharacteristicCrossingStatus.INVALID_ZONE
  )
  assert 'do not match' in audit.message
  assert audit.production_claim_allowed is False
####
