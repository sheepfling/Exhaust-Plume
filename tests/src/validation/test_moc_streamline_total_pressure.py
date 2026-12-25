from __future__ import annotations

from dataclasses import replace
from math import log

import pytest

from exhaust_plume.models.moc.primitives import (
  CharacteristicState,
)
from exhaust_plume.validation.moc_streamline_total_pressure import (
  MocStreamlineTotalPressureTransportStatus,
  _trace_post_shock_streamline,
  measure_moc_streamline_total_pressure_transport,
)
from tests.src.models.moc.test_physical_cell import (
  _manufactured_closed_physical_field,
)


class _ParallelStreamlineField:
  """Analytic field with distinct, individually conserved streamline values."""

  shock_boundary_points_m = ((0.0, 0.75), (0.0, 0.25))
  post_shock_boundary_total_pressure_Pa = (1.75, 1.25)
  ambient_boundary_points_m = ((0.0, 1.0), (1.0, 1.0))
  centerline_boundary_points_m = ((0.0, 0.0), (1.0, 0.0))

  def state_at(self, point_m, *, position_tolerance_m):
    x, y = point_m
    if not (-position_tolerance_m <= x < 1.0 and 0.0 <= y <= 1.0):
      return None
    ####
    return CharacteristicState(x, y, 0.0, 2.0, 1.4)
  ####

  def total_pressure_at(self, point_m, *, position_tolerance_m):
    del position_tolerance_m
    x, y = point_m
    if not (0.0 <= x < 1.0 and 0.0 <= y <= 1.0):
      return None
    ####
    return 1.0 + y
  ####
####


def test_each_streamline_keeps_its_own_pressure_despite_crossline_variation():
  field = _ParallelStreamlineField()
  traces = tuple(
    _trace_post_shock_streamline(
      field,
      index,
      pressure_tolerance=1.0e-10,
      maximum_step_m=0.1,
      minimum_step_m=1.0e-8,
      position_tolerance_m=1.0e-10,
      maximum_steps=100,
    )
    for index in range(2)
  )

  assert all(trace.completed_to_mesh_boundary for trace in traces)
  assert all(trace.verified for trace in traces)
  assert tuple(trace.source_total_pressure_Pa for trace in traces) == (1.75, 1.25)
  assert all(
    abs(trace.signed_terminal_log_pressure_residual or 0.0) <= 1.0e-10
    for trace in traces
  )
  assert traces[0].terminal_boundary_kind == 'terminal_connector'
  assert traces[1].terminal_boundary_kind == 'terminal_connector'
####


def test_constant_ambient_pressure_does_not_hide_shock_source_transport_failure():
  # This manufactured field exercises the transport operator only. It is not
  # a physical-source or product-validation fixture.
  base_field = _manufactured_closed_physical_field()
  attachment_total_pressure = base_field.ambient_boundary.total_pressure_Pa[0]
  source_pressures = (
    attachment_total_pressure,
    0.95 * attachment_total_pressure,
    0.90 * attachment_total_pressure,
  )
  field = replace(
    base_field,
    upstream_shock_boundary_total_pressure_Pa=(1.0e6, 1.0e6, 1.0e6),
    post_shock_boundary_total_pressure_Pa=source_pressures,
    centerline_boundary_total_pressure_Pa=(source_pressures[-1],) * 3,
    minimum_post_shock_total_pressure_ratio=0.7,
    maximum_post_shock_total_pressure_ratio=0.9,
  )
  assert field.physical_closure_verified
  audit = measure_moc_streamline_total_pressure_transport(
    field,
    maximum_step_m=0.1,
  )
  shock_source_spread = max(log(value) for value in source_pressures) - min(
    log(value) for value in source_pressures
  )
  assert audit.status is MocStreamlineTotalPressureTransportStatus.TRANSPORT_FAILURE
  assert not audit.total_pressure_transport_verified
  assert audit.maximum_absolute_log_pressure_residual is not None
  assert audit.maximum_absolute_log_pressure_residual > 1.0e-8
  assert audit.cross_streamline_log_pressure_spread == pytest.approx(
    shock_source_spread,
    abs=1.0e-12,
  )
  assert audit.maximum_absolute_ambient_boundary_streamline_log_pressure_residual == 0.0
  assert audit.centerline_boundary_streamline_log_pressure_spread == 0.0
  assert audit.maximum_absolute_centerline_boundary_streamline_log_pressure_residual == 0.0
  assert audit.centerline_boundary_streamline_verified

  wrong_attachment_pressure = attachment_total_pressure * 1.001
  wrong_attachment_field = replace(
    field,
    ambient_boundary=replace(
      field.ambient_boundary,
      total_pressure_Pa=tuple(
        wrong_attachment_pressure for _ in field.ambient_boundary.total_pressure_Pa
      ),
    ),
  )
  wrong_attachment_audit = measure_moc_streamline_total_pressure_transport(
    wrong_attachment_field
  )
  assert wrong_attachment_audit.ambient_boundary_streamline_log_pressure_spread == 0.0
  assert (
    wrong_attachment_audit.maximum_absolute_ambient_boundary_streamline_log_pressure_residual
    == pytest.approx(log(1.001), abs=1.0e-12)
  )
  assert not wrong_attachment_audit.ambient_boundary_streamline_verified
####
