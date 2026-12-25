from __future__ import annotations

from dataclasses import replace

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
from exhaust_plume.models.moc.boundary import solve_reflected_free_boundary
from exhaust_plume.models.moc.fan import solve_underexpanded_expansion_fan
from exhaust_plume.models.moc.source_strip import (
  extend_source_characteristic_strip_centerline_reflection,
)
from exhaust_plume.models.moc.zone import assemble_reflected_characteristic_zone
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.validation import (
  MocReflectedSourceStripCausticSupportStatus,
  audit_reflected_source_strip_caustic_support,
)
from exhaust_plume.validation._moc_reflected_boundary_domain import (
  ReflectedBoundaryDomainStatus,
)


def _source_case(
  mach: float,
  characteristic_count: int,
  *,
  source_window_start_index: int = 0,
):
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
  zone = assemble_reflected_characteristic_zone(
    fan,
    boundary,
    total_pressure_Pa=exit_state.total_pressure_Pa,
  )
  continuation = extend_source_characteristic_strip_centerline_reflection(
    boundary.centerline_states,
    boundary.boundary_states,
    exit_state.total_pressure_Pa,
    ambient.pressure_Pa,
    additional_sample_count=1,
    source_window_start_index=source_window_start_index,
  )
  assert fan.converged
  assert boundary.converged
  assert zone.converged
  return boundary, zone, continuation
####


@pytest.mark.parametrize(
  ('mach', 'characteristic_count', 'expected_event_m'),
  (
    (1.9, 8, (0.7092049708133894, 0.07518858609850698)),
    (1.9, 16, (0.6886013488284219, 0.07607044830000353)),
    (1.9, 32, (0.6785760993121133, 0.07649691630137757)),
    (1.9, 64, (0.6736318022898024, 0.07670669500133728)),
    (2.0, 8, (0.6584201957653014, 0.056970655192732075)),
    (2.0, 16, (0.6435314982042679, 0.05848928015394965)),
    (2.0, 32, (0.6362141793434826, 0.059234445370885166)),
    (2.0, 64, (0.6325870454277062, 0.05960355241058155)),
  ),
)
def test_remesh_crossing_inside_outer_boundary_is_not_resolved_field_support(
  mach: float,
  characteristic_count: int,
  expected_event_m: tuple[float, float],
):
  boundary, zone, continuation = _source_case(mach, characteristic_count)

  audit = audit_reflected_source_strip_caustic_support(
    boundary,
    zone,
    continuation,
  )

  assert audit.status is MocReflectedSourceStripCausticSupportStatus.AUDITED
  assert audit.event_point_m == pytest.approx(expected_event_m, abs=1.0e-12)
  assert audit.event_inside_boundary_domain
  assert audit.event_boundary_domain_status is ReflectedBoundaryDomainStatus.WITHIN_DOMAIN
  assert audit.event_supported_by_solved_field is False
  assert len(audit.crossing_edges) == 2
  assert sum(
    status is ReflectedBoundaryDomainStatus.OUTSIDE_AXIAL_SUPPORT
    for edge in audit.crossing_edges
    for status in edge.boundary_domain_statuses
  ) == 2
  assert sum(
    sum(edge.solved_field_supported)
    for edge in audit.crossing_edges
  ) == 2
  assert not audit.event_and_sampled_edges_supported_by_solved_field
  assert not audit.shock_fit_equation_verified
  assert not audit.physical_closure_verified
  assert not audit.production_claim_allowed

  report = audit.as_report()
  assert report['event_inside_boundary_domain'] is True
  assert report['event_supported_by_solved_field'] is False
  assert report['event_and_sampled_edges_supported_by_solved_field'] is False
  assert report['checks']['production_claim_allowed'] is False
####


def test_caustic_support_audit_rejects_mismatched_source_lineage():
  boundary, zone, continuation = _source_case(2.0, 16)
  mismatched_zone = replace(zone, boundary_states=())

  audit = audit_reflected_source_strip_caustic_support(
    boundary,
    mismatched_zone,
    continuation,
  )

  assert audit.status is MocReflectedSourceStripCausticSupportStatus.SOURCE_LINEAGE_MISMATCH
  assert audit.event_point_m is None
  assert audit.crossing_edges == ()
####


def test_caustic_support_audit_rejects_inconsistent_crossing_geometry():
  boundary, zone, continuation = _source_case(2.0, 16)
  assert continuation.remesh is not None
  assert continuation.remesh.caustic_event is not None
  event = continuation.remesh.caustic_event
  assert event.caustic_point_m is not None
  displaced_event = replace(
    event,
    caustic_point_m=(event.caustic_point_m[0] + 0.01, event.caustic_point_m[1]),
  )
  displaced_remesh = replace(continuation.remesh, caustic_event=displaced_event)
  displaced_continuation = replace(continuation, remesh=displaced_remesh)

  audit = audit_reflected_source_strip_caustic_support(
    boundary,
    zone,
    displaced_continuation,
  )

  assert audit.status is MocReflectedSourceStripCausticSupportStatus.INVALID_INPUT
  assert audit.event_point_m is None
  assert audit.crossing_edges == ()
####


@pytest.mark.parametrize(
  ('mach', 'source_window_start_index'),
  (
    (1.9, 0),
    (1.9, 32),
    (1.9, 60),
    (2.0, 0),
    (2.0, 16),
    (2.0, 24),
    (2.0, 32),
    (2.0, 38),
    (2.0, 40),
    (2.0, 48),
    (2.0, 56),
    (2.0, 60),
  ),
)
def test_terminal_source_window_does_not_create_event_field_support(
  mach: float,
  source_window_start_index: int,
):
  boundary, zone, continuation = _source_case(
    mach,
    64,
    source_window_start_index=source_window_start_index,
  )

  assert continuation.strip is not None
  assert continuation.remesh is not None
  assert continuation.remesh.caustic_event is not None
  event_point = continuation.remesh.caustic_event.caustic_point_m
  assert event_point is not None
  assert continuation.strip.cell_count == 0
  assert continuation.strip.state_at(event_point) is None
  audit = audit_reflected_source_strip_caustic_support(
    boundary,
    zone,
    continuation,
  )

  assert audit.status is MocReflectedSourceStripCausticSupportStatus.AUDITED
  assert audit.event_inside_boundary_domain
  assert audit.event_supported_by_solved_field is False
  assert not audit.event_and_sampled_edges_supported_by_solved_field
####
