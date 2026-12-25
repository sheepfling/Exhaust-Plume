from __future__ import annotations

from dataclasses import replace
import pytest

from exhaust_plume.models.moc import (
  MocRotationalCharacteristicFieldResult,
  MocRotationalCharacteristicFieldStatus,
  MocRotationalCharacteristicState,
)
from exhaust_plume.models.moc.topology import validate_moc_mesh
from exhaust_plume.models.moc.zone import MocCharacteristicCell
from exhaust_plume.validation import (
  MOC_ROTATIONAL_STREAMLINE_ENTROPY_TRANSPORT_OPERATOR_ID,
  MocRotationalStreamlineAuditStatus,
  measure_moc_rotational_streamline_entropy_transport,
)


def _manufactured_curved_front_field() -> MocRotationalCharacteristicFieldResult:
  """Build a kinematic strip with a curved inlet and transverse entropy."""

  ordinates = (1.0, 0.75, 0.5, 0.25, 0.0)
  inlet_x = tuple(0.1 + 0.03 * (1.0 - y) ** 2 for y in ordinates)
  outlet_x = tuple(x + 1.0 for x in inlet_x)
  inlet = tuple(
    MocRotationalCharacteristicState(x, y, 0.0, 2.0, 3.0 + 0.4 * y)
    for x, y in zip(inlet_x, ordinates, strict=True)
  )
  outlet = tuple(
    MocRotationalCharacteristicState(x, y, 0.0, 2.0, 3.0 + 0.4 * y)
    for x, y in zip(outlet_x, ordinates, strict=True)
  )
  cells = tuple(
    MocCharacteristicCell(
      cell_index=index,
      cell_kind='manufactured-curved-front-strip',
      vertices_xr_m=(
        (inlet_x[index], ordinates[index]),
        (inlet_x[index + 1], ordinates[index + 1]),
        (outlet_x[index + 1], ordinates[index + 1]),
        (outlet_x[index], ordinates[index]),
      ),
      centerline_indices=(),
      boundary_indices=(),
    )
    for index in range(len(ordinates) - 1)
  )
  topology = validate_moc_mesh(cells)
  assert topology.connected
  assert topology.nonmanifold_edge_count == 0
  return MocRotationalCharacteristicFieldResult(
    status=MocRotationalCharacteristicFieldStatus.CONVERGED_OPEN,
    initial_front=inlet,
    fronts=(inlet, outlet),
    nodes=(),
    cells=cells,
    topology=topology,
    maximum_entropy_gradient_mismatch_over_R_per_m=0.0,
    maximum_compatibility_residual_rad=0.0,
    maximum_geometry_update_residual_m=0.0,
    maximum_state_update_residual=0.0,
    minimum_forward_margin_m=1.0,
  )
####


def test_curved_front_transverse_entropy_is_constant_on_traced_paths() -> None:
  field = _manufactured_curved_front_field()

  coarse = measure_moc_rotational_streamline_entropy_transport(
    field,
    maximum_step_m=0.2,
  )
  refined = measure_moc_rotational_streamline_entropy_transport(
    field,
    maximum_step_m=0.05,
  )

  assert coarse.status is MocRotationalStreamlineAuditStatus.SEGMENT_TRANSPORT_VERIFIED
  assert coarse.audit_completed
  assert coarse.observed_segment_entropy_invariance_verified
  assert coarse.full_physical_streamline_coverage_verified is False
  assert coarse.physical_closure_verified is False
  assert coarse.chain_promotion_blocked
  assert coarse.production_claim_allowed is False
  assert coarse.maximum_absolute_entropy_drift_over_R == pytest.approx(0.0, abs=1.0e-12)
  assert all(trace.trace_length_m > 0.0 for trace in coarse.traces)
  assert refined.status is MocRotationalStreamlineAuditStatus.SEGMENT_TRANSPORT_VERIFIED
  assert refined.maximum_absolute_entropy_drift_over_R == pytest.approx(
    coarse.maximum_absolute_entropy_drift_over_R,
    abs=1.0e-12,
  )
  assert coarse.as_report()['operator_id'] == (
    MOC_ROTATIONAL_STREAMLINE_ENTROPY_TRANSPORT_OPERATOR_ID
  )
  assert coarse.as_report()['field_maximum_geometry_update_residual_m'] == 0.0
  assert len({state.entropy_over_R for state in field.initial_front}) > 1
####


def test_entropy_drift_in_mesh_states_fails_transport_audit() -> None:
  field = _manufactured_curved_front_field()
  corrupted_outlet = tuple(
    replace(state, entropy_over_R=state.entropy_over_R + 1.0e-4)
    for state in field.fronts[1]
  )
  corrupted = replace(field, fronts=(field.fronts[0], corrupted_outlet))

  audit = measure_moc_rotational_streamline_entropy_transport(corrupted)

  assert audit.status is MocRotationalStreamlineAuditStatus.ENTROPY_TRANSPORT_FAILURE
  assert audit.maximum_absolute_entropy_drift_over_R == pytest.approx(1.0e-4, abs=1.0e-10)
  assert audit.observed_segment_entropy_invariance_verified is False
  assert audit.production_claim_allowed is False
####


def test_audit_rejects_a_shock_seed_not_bound_to_the_mesh_front() -> None:
  field = _manufactured_curved_front_field()
  changed_state = replace(field.fronts[0][0], entropy_over_R=99.0)
  mismatched_front = (changed_state, *field.fronts[0][1:])
  mismatched = replace(field, initial_front=mismatched_front)

  audit = measure_moc_rotational_streamline_entropy_transport(mismatched)

  assert audit.status is MocRotationalStreamlineAuditStatus.INVALID_INPUT
  assert audit.traces == ()
  assert audit.production_claim_allowed is False
####
