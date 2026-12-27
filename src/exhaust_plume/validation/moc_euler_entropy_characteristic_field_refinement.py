"""Independent audit for bounded entropy-characteristic field refinement."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import fsum, hypot, isfinite, log, sin, cos, sqrt
from typing import Any

from exhaust_plume.models.moc.euler_entropy_characteristic_field_refinement import (
  MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult,
  MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus,
)
from exhaust_plume.models.moc.primitives import CharacteristicFamily, prandtl_meyer_angle_rad
from exhaust_plume.models.moc.topology import MocTopologyResult, validate_moc_mesh
from exhaust_plume.validation.moc_euler import _cell_flux_residual, _flux_dot_normal, _primitive
from exhaust_plume.validation.moc_euler_entropy_characteristic_continuation_remesh import (
  _audit_cell_triangle_overlaps,
)

__all__ = (
  'MOC_EULER_ENTROPY_CHARACTERISTIC_FIELD_REFINEMENT_AUDIT_OPERATOR_ID',
  'MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus',
  'MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAudit',
  'measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_refinement',
)


MOC_EULER_ENTROPY_CHARACTERISTIC_FIELD_REFINEMENT_AUDIT_OPERATOR_ID = (
  'op.moc.euler-ambient-first-wedge-entropy-characteristic-field-refinement-audit'
)


class MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus(
  str,
  Enum,
):
  """Independent refinement-audit outcome."""

  CONVERGED_LOCAL_AUDIT = (
    'converged_euler_ambient_first_wedge_entropy_characteristic_field_refinement_audit'
  )
  INVALID_INPUT = 'invalid_input'
  STATE_FAILURE = 'entropy_characteristic_refinement_state_failure'
  SAMPLE_LINEAGE_FAILURE = 'entropy_characteristic_refinement_sample_lineage_failure'
  PRESSURE_LINEAGE_FAILURE = 'entropy_characteristic_refinement_pressure_lineage_failure'
  CHARACTERISTIC_GEOMETRY_FAILURE = (
    'entropy_characteristic_refinement_characteristic_geometry_failure'
  )
  CHARACTERISTIC_COMPATIBILITY_FAILURE = (
    'entropy_characteristic_refinement_characteristic_compatibility_failure'
  )
  TOPOLOGY_FAILURE = 'entropy_characteristic_refinement_topology_failure'
  CELL_OVERLAP_FAILURE = 'entropy_characteristic_refinement_cell_overlap_failure'
  EULER_RESIDUAL_FAILURE = 'entropy_characteristic_refinement_euler_residual_failure'
  MODEL_REPORT_FAILURE = 'entropy_characteristic_refinement_model_report_failure'
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAudit:
  """Remeasured local gates for one refined field candidate."""

  status: MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus
  result: MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult | None
  topology: MocTopologyResult
  recomputed_cell_euler_residuals: tuple[float, ...]
  maximum_cell_euler_residual: float | None
  maximum_edge_alignment_residual: float | None
  minimum_forward_margin_m: float | None
  maximum_characteristic_compatibility_residual: float | None
  maximum_pressure_lineage_residual: float | None
  cell_overlap_pair_count: int
  cell_overlap_pairs: tuple[tuple[int, int], ...]
  maximum_overlap_penetration_m: float | None
  state_samples_finite: bool
  cell_sample_lineage_verified: bool
  pressure_lineage_verified: bool
  characteristic_geometry_verified: bool
  characteristic_compatibility_verified: bool
  topology_verified: bool
  cell_overlaps_verified: bool
  cell_euler_residuals_verified: bool
  model_cell_residuals_match: bool
  solver_status_consistent: bool
  physical_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''
  centerline_pressure_consistent: bool = False

  @property
  def converged(self) -> bool:
    return self.status is (
      MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus
      .CONVERGED_LOCAL_AUDIT
    )
  ####

  @property
  def local_consistency_verified(self) -> bool:
    return bool(
      self.converged
      and self.state_samples_finite
      and self.cell_sample_lineage_verified
      and self.centerline_pressure_consistent
      and self.pressure_lineage_verified
      and self.characteristic_geometry_verified
      and self.characteristic_compatibility_verified
      and self.topology_verified
      and self.cell_overlaps_verified
      and self.cell_euler_residuals_verified
      and self.model_cell_residuals_match
      and self.solver_status_consistent
      and not self.physical_closure_verified
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'audit_operator_id': MOC_EULER_ENTROPY_CHARACTERISTIC_FIELD_REFINEMENT_AUDIT_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'local_consistency_verified': self.local_consistency_verified,
      'refinement_level': None if self.result is None else self.result.refinement_level,
      'node_count': 0 if self.result is None else self.result.node_count,
      'cell_count': len(self.recomputed_cell_euler_residuals),
      'recomputed_cell_euler_residuals': list(self.recomputed_cell_euler_residuals),
      'maximum_cell_euler_residual': self.maximum_cell_euler_residual,
      'maximum_edge_alignment_residual': self.maximum_edge_alignment_residual,
      'minimum_forward_margin_m': self.minimum_forward_margin_m,
      'maximum_characteristic_compatibility_residual': (
        self.maximum_characteristic_compatibility_residual
      ),
      'maximum_pressure_lineage_residual': self.maximum_pressure_lineage_residual,
      'cell_overlap_pair_count': self.cell_overlap_pair_count,
      'cell_overlap_pairs': [list(pair) for pair in self.cell_overlap_pairs],
      'maximum_overlap_penetration_m': self.maximum_overlap_penetration_m,
      'checks': {
        'state_samples_finite': self.state_samples_finite,
        'cell_sample_lineage_verified': self.cell_sample_lineage_verified,
        'pressure_lineage_verified': self.pressure_lineage_verified,
        'characteristic_geometry_verified': self.characteristic_geometry_verified,
        'characteristic_compatibility_verified': self.characteristic_compatibility_verified,
        'topology_verified': self.topology_verified,
        'cell_overlaps_verified': self.cell_overlaps_verified,
        'cell_euler_residuals_verified': self.cell_euler_residuals_verified,
        'model_cell_residuals_match': self.model_cell_residuals_match,
        'centerline_pressure_consistent': self.centerline_pressure_consistent,
        'solver_status_consistent': self.solver_status_consistent,
        'physical_closure_verified': False,
        'chain_promotion_blocked': True,
        'production_claim_allowed': False,
      },
      'topology': {
        'status': self.topology.status.value,
        'connected': self.topology.connected,
        'forms_closed_zone': self.topology.forms_closed_zone,
        'boundary_edge_count': self.topology.boundary_edge_count,
        'nonmanifold_edge_count': self.topology.nonmanifold_edge_count,
      },
      'physical_closure_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def _empty_topology() -> MocTopologyResult:
  return validate_moc_mesh(())
####


def _audit_edge(
  result: MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult,
  first_index: int,
  second_index: int,
  family: CharacteristicFamily,
) -> tuple[float, float, float]:
  first = result.nodes[first_index]
  second = result.nodes[second_index]
  first_direction = first.state.direction(family)
  second_direction = second.state.direction(family)
  direction = (
    first_direction[0] + second_direction[0],
    first_direction[1] + second_direction[1],
  )
  direction_norm = hypot(*direction)
  displacement = (
    second.point_m[0] - first.point_m[0],
    second.point_m[1] - first.point_m[1],
  )
  edge_length = hypot(*displacement)
  if direction_norm <= 0.0 or edge_length <= result.position_tolerance_m:
    return float('inf'), float('-inf'), float('inf')
  ####
  unit_direction = (direction[0] / direction_norm, direction[1] / direction_norm)
  forward_margin = (
    displacement[0] * unit_direction[0]
    + displacement[1] * unit_direction[1]
  )
  alignment = abs(
    displacement[0] * unit_direction[1]
    - displacement[1] * unit_direction[0]
  ) / edge_length
  average_theta = 0.5 * (first.state.theta_rad + second.state.theta_rad)
  normal = (-sin(average_theta), cos(average_theta))
  gradient = result.source_field.source_pressure_gradient
  if gradient is None:
    return float('inf'), float('-inf'), float('inf')
  ####
  normal_gradient = gradient[0] * normal[0] + gradient[1] * normal[1]
  average_mach = 0.5 * (first.state.mach + second.state.mach)
  average_gamma = 0.5 * (first.state.gamma + second.state.gamma)
  source = (
    -sqrt(max(average_mach * average_mach - 1.0, 0.0))
    / (average_gamma * average_mach**3)
    * normal_gradient
    * edge_length
  )
  actual = (
    second.state.k_plus - first.state.k_plus
    if family is CharacteristicFamily.PLUS
    else second.state.k_minus - first.state.k_minus
  )
  return alignment, forward_margin, abs(actual - source)
####


def _centerline_pressure_consistent(
  result: MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult,
) -> bool:
  """Undo the reported load on the axis and remeasure the net force."""
  offset = result.centerline_pressure_offset_Pa
  corrected = any(node.node_kind == 'centerline-pressure-balance' for node in result.nodes)
  if offset is None:
    return not corrected
  ####
  source = result.source_field
  if not corrected or source is None or result.nodes[:len(source.nodes)] != source.nodes:
    return False
  ####
  axis = sorted(
    (node for node in result.nodes if abs(node.point_m[1]) <= result.position_tolerance_m),
    key=lambda node: node.point_m[0],
  )
  side = 2**result.refinement_level
  if len(axis) != 2*side+1 or any(abs(node.state.theta_rad) > 1.e-10 for node in axis):
    return False
  ####
  # A bisection interpolates the uncorrected Prandtl-Meyer angle linearly
  # on each of the two original edges. Reconstruct it from the final Mach.
  for start in (0, side):
    left, right = axis[start], axis[start+side]
    if left not in source.nodes or right not in source.nodes:
      return False
    ####
    for i in range(1, side):
      point = axis[start+i]
      t = i/side
      gamma = point.state.gamma
      pressure = _primitive(point.state, point.total_pressure_Pa).pressure - 4*t*(1-t)*offset
      if not 0.0 < pressure < point.total_pressure_Pa:
        return False
      ####
      ratio = (point.total_pressure_Pa/pressure)**((gamma-1.0)/gamma)
      mach = sqrt(2.0*(ratio-1.0)/(gamma-1.0))
      reference = (1.0-t)*left.state.nu_rad + t*right.state.nu_rad
      if mach <= 1.0 or abs(prandtl_meyer_angle_rad(mach, gamma)-reference) > 1.e-9:
        return False
      ####
    ####
  ####

  # Sum all triangle contributions independently, using the observed
  # state samples. The solver instead integrates only exterior edges.
  flux = []
  for sample in result.cell_samples:
    points = sample.vertices_xr_m
    (x, y), (u, v), (r, s) = points
    sign = 1.0 if (u-x)*(s-y) > (v-y)*(r-x) else -1.0
    gas = tuple(_primitive(q, p) for q, p in zip(sample.states, sample.total_pressure_Pa, strict=True))
    for i, j in ((0, 1), (1, 2), (2, 0)):
      nx = sign * (points[j][1] - points[i][1])
      ny = sign * (points[i][0] - points[j][0])
      flux.extend(_flux_dot_normal(gas[k], nx, ny)[2] for k in (i, j))
    ####
  ####
  scale = fsum(abs(v) for v in flux)
  return scale > 0.0 and abs(fsum(flux)) <= 1.e-12 * scale
####


def measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_refinement(
  result: MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult,
) -> MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAudit:
  """Independently remeasure cell fluxes, characteristic edges, and overlaps."""

  if not isinstance(
    result,
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult,
  ):
    return MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAudit(
      status=MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.INVALID_INPUT,
      result=None,
      topology=_empty_topology(),
      recomputed_cell_euler_residuals=(),
      maximum_cell_euler_residual=None,
      maximum_edge_alignment_residual=None,
      minimum_forward_margin_m=None,
      maximum_characteristic_compatibility_residual=None,
      maximum_pressure_lineage_residual=None,
      cell_overlap_pair_count=0,
      cell_overlap_pairs=(),
      maximum_overlap_penetration_m=None,
      state_samples_finite=False,
      cell_sample_lineage_verified=False,
      pressure_lineage_verified=False,
      characteristic_geometry_verified=False,
      characteristic_compatibility_verified=False,
      topology_verified=False,
      cell_overlaps_verified=False,
      cell_euler_residuals_verified=False,
      model_cell_residuals_match=False,
      solver_status_consistent=False,
      message='result must be a typed field-refinement result',
    )
  ####

  state_finite = bool(
    result.nodes
    and all(
      all(isfinite(value) for value in (
        node.point_m[0],
        node.point_m[1],
        node.state.theta_rad,
        node.state.mach,
        node.state.gamma,
        node.total_pressure_Pa,
      ))
      and node.state.mach > 1.0
      and node.total_pressure_Pa > 0.0
      for node in result.nodes
    )
  )
  sample_lineage = bool(
    len(result.cell_node_indices) == len(result.cell_samples)
    and all(
      all(
        sample.vertices_xr_m[local_index] == result.nodes[node_index].point_m
        and sample.states[local_index] == result.nodes[node_index].state
        and sample.total_pressure_Pa[local_index]
        == result.nodes[node_index].total_pressure_Pa
        for local_index, node_index in enumerate(indices)
      )
      for indices, sample in zip(
        result.cell_node_indices,
        result.cell_samples,
        strict=True,
      )
    )
  )

  gradient = (
    None
    if result.source_field is None
    else result.source_field.source_pressure_gradient
  )
  if gradient is None or not result.nodes:
    maximum_pressure_residual = float('inf')
  else:
    reference = result.nodes[0]
    maximum_pressure_residual = max(
      abs(
        log(node.total_pressure_Pa)
        - log(reference.total_pressure_Pa)
        - gradient[0] * (node.point_m[0] - reference.point_m[0])
        - gradient[1] * (node.point_m[1] - reference.point_m[1])
      )
      for node in result.nodes
    )
  ####
  pressure_lineage = bool(
    isfinite(maximum_pressure_residual)
    and maximum_pressure_residual <= result.pressure_lineage_tolerance
  )

  edge_metrics = tuple(
    _audit_edge(result, first, second, family)
    for first, second, family in result.edge_vertex_indices
  )
  maximum_alignment = max((metric[0] for metric in edge_metrics), default=float('inf'))
  minimum_forward = min((metric[1] for metric in edge_metrics), default=float('-inf'))
  maximum_compatibility = max((metric[2] for metric in edge_metrics), default=float('inf'))
  geometry_verified = bool(
    edge_metrics
    and maximum_alignment <= result.edge_alignment_tolerance
    and minimum_forward > result.position_tolerance_m
  )
  compatibility_verified = bool(
    edge_metrics
    and maximum_compatibility <= result.characteristic_residual_tolerance
  )

  recomputed_residuals: list[float] = []
  try:
    for sample in result.cell_samples:
      recomputed_residuals.append(
        _cell_flux_residual(
          sample.vertices_xr_m,
          sample.states,
          sample.total_pressure_Pa,
        )
      )
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError):
    recomputed_residuals = []
  ####
  maximum_euler = max(recomputed_residuals, default=None)
  euler_verified = bool(
    recomputed_residuals
    and len(recomputed_residuals) == len(result.cell_euler_residuals)
    and maximum_euler is not None
    and maximum_euler <= result.cell_residual_tolerance
  )
  model_residuals_match = bool(
    len(recomputed_residuals) == len(result.cell_euler_residuals)
    and all(
      abs(actual - reported) <= 1.0e-12
      for actual, reported in zip(
        recomputed_residuals,
        result.cell_euler_residuals,
        strict=True,
      )
    )
  )

  topology = validate_moc_mesh(result.cells)
  topology_verified = bool(
    topology.connected
    and topology.forms_closed_zone
    and topology.nonmanifold_edge_count == 0
    and topology.status == result.topology.status
  )
  try:
    overlap_count, overlap_pairs, maximum_penetration = (
      _audit_cell_triangle_overlaps(
        result.cell_samples,
        position_tolerance_m=result.position_tolerance_m,
      )
    )
  except (ArithmeticError, TypeError, ValueError):
    overlap_count, overlap_pairs, maximum_penetration = 1, (), None
  ####
  overlaps_verified = overlap_count == 0

  try:
    load_matches = _centerline_pressure_consistent(result)
  except (ArithmeticError, ValueError, TypeError, IndexError):
    load_matches = False
  ####
  expected_local_pass = bool(
    load_matches and state_finite
    and sample_lineage
    and pressure_lineage
    and geometry_verified
    and compatibility_verified
    and topology_verified
    and overlaps_verified
    and euler_verified
    and model_residuals_match
  )
  solver_consistent = bool(
    (result.status is MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.CONVERGED_LOCAL_REFINEMENT)
    == expected_local_pass
  )
  if not state_finite:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.STATE_FAILURE
    message = 'refined state samples are non-finite or outside the supersonic domain'
  elif not sample_lineage:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.SAMPLE_LINEAGE_FAILURE
    message = 'cell samples do not match their solver-owned node lineage'
  elif not pressure_lineage:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.PRESSURE_LINEAGE_FAILURE
    message = 'refined total pressure does not match the source log-pressure field'
  elif not geometry_verified:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.CHARACTERISTIC_GEOMETRY_FAILURE
    message = 'independently remeasured characteristic alignment or direction failed'
  elif not compatibility_verified:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.CHARACTERISTIC_COMPATIBILITY_FAILURE
    message = 'independently remeasured characteristic compatibility failed'
  elif not topology_verified:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.TOPOLOGY_FAILURE
    message = 'independently remeasured topology does not match the solver report'
  elif not overlaps_verified:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.CELL_OVERLAP_FAILURE
    message = 'independent separating-axis audit found positive-area cell overlap'
  elif not euler_verified:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.EULER_RESIDUAL_FAILURE
    message = 'independently remeasured local Euler residual exceeds tolerance'
  elif not load_matches:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.MODEL_REPORT_FAILURE
    message = 'centerline pressure correction or transverse force disagrees with the field'
  elif not model_residuals_match:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.MODEL_REPORT_FAILURE
    message = 'independent and solver cell Euler residuals disagree'
  else:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAuditStatus.CONVERGED_LOCAL_AUDIT
    message = 'independent local gates pass; global physical closure remains open'
  ####
  return MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementAudit(
    status=status,
    result=result,
    topology=topology,
    recomputed_cell_euler_residuals=tuple(recomputed_residuals),
    maximum_cell_euler_residual=maximum_euler,
    maximum_edge_alignment_residual=maximum_alignment,
    minimum_forward_margin_m=minimum_forward,
    maximum_characteristic_compatibility_residual=maximum_compatibility,
    maximum_pressure_lineage_residual=maximum_pressure_residual,
    cell_overlap_pair_count=overlap_count,
    cell_overlap_pairs=overlap_pairs,
    maximum_overlap_penetration_m=maximum_penetration,
    state_samples_finite=state_finite,
    cell_sample_lineage_verified=sample_lineage,
    pressure_lineage_verified=pressure_lineage,
    characteristic_geometry_verified=geometry_verified,
    characteristic_compatibility_verified=compatibility_verified,
    topology_verified=topology_verified,
    cell_overlaps_verified=overlaps_verified,
    cell_euler_residuals_verified=euler_verified,
    model_cell_residuals_match=model_residuals_match,
    solver_status_consistent=solver_consistent,
    centerline_pressure_consistent=load_matches,
    message=message,
  )
####
