"""Conforming refinement of a bounded entropy-characteristic field.

Characteristic edge midpoints are solved from the same two compatibility
relations used by the source field. Other edge midpoints use convex
interpolation in ``theta``, Prandtl--Meyer angle, and log total pressure.
This refines the finite-volume cells without extending the source domain or
closing its reflected boundary, shock, or physical plume.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import exp, isfinite, log
from typing import Any, Sequence

import numpy as np
from scipy.optimize import root

from exhaust_plume.models.moc.euler_entropy_characteristic_field import (
  MocEulerAmbientFirstWedgeEntropyCharacteristicFieldResult,
  MocEulerAmbientFirstWedgeEntropyCharacteristicNode,
  _edge_metric,
)
from exhaust_plume.models.moc.euler_entropy_carry import _cell_euler_residual
from exhaust_plume.models.moc.euler_first_wedge_remesh import (
  MocEulerAmbientFirstWedgeCellSample,
)
from exhaust_plume.models.moc.primitives import (
  CharacteristicFamily,
  CharacteristicState,
  inverse_prandtl_meyer_angle_rad,
)
from exhaust_plume.models.moc.topology import MocTopologyResult, validate_moc_mesh
from exhaust_plume.models.moc.zone import MocCharacteristicCell

__all__ = (
  'MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus',
  'MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult',
  'refine_euler_ambient_first_wedge_entropy_characteristic_field',
)


class MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus(
  str,
  Enum,
):
  """Outcome of bounded local characteristic/cell refinement."""

  CONVERGED_LOCAL_REFINEMENT = (
    'converged_euler_ambient_first_wedge_entropy_characteristic_field_refinement'
  )
  INVALID_INPUT = 'invalid_input'
  SOURCE_REQUIRED = 'entropy_characteristic_field_refinement_source_required'
  CHARACTERISTIC_SOLVE_FAILURE = (
    'entropy_characteristic_field_refinement_characteristic_solve_failure'
  )
  CHARACTERISTIC_GEOMETRY_FAILURE = (
    'entropy_characteristic_field_refinement_characteristic_geometry_failure'
  )
  CHARACTERISTIC_COMPATIBILITY_FAILURE = (
    'entropy_characteristic_field_refinement_compatibility_failure'
  )
  PRESSURE_LINEAGE_FAILURE = (
    'entropy_characteristic_field_refinement_pressure_lineage_failure'
  )
  TOPOLOGY_FAILURE = 'entropy_characteristic_field_refinement_topology_failure'
  EULER_RESIDUAL_FAILURE = (
    'entropy_characteristic_field_refinement_euler_residual_failure'
  )
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult:
  """One bounded refinement candidate, below physical-source promotion."""

  status: MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus
  source_field: MocEulerAmbientFirstWedgeEntropyCharacteristicFieldResult | None
  refinement_level: int
  subdivision_side_count: int
  nodes: tuple[MocEulerAmbientFirstWedgeEntropyCharacteristicNode, ...]
  cells: tuple[MocCharacteristicCell, ...]
  cell_node_indices: tuple[tuple[int, int, int], ...]
  cell_samples: tuple[MocEulerAmbientFirstWedgeCellSample, ...]
  edge_vertex_indices: tuple[tuple[int, int, CharacteristicFamily], ...]
  topology: MocTopologyResult
  cell_euler_residuals: tuple[float, ...]
  maximum_cell_euler_residual: float | None
  maximum_edge_alignment_residual: float | None
  minimum_forward_margin_m: float | None
  maximum_entropy_compatibility_residual: float | None
  maximum_pressure_lineage_residual: float | None
  characteristic_midpoint_solve_count: int
  pressure_lineage_verified: bool
  characteristic_geometry_verified: bool
  variable_entropy_compatibility_verified: bool
  cell_euler_residuals_finite: bool
  cell_euler_residuals_verified: bool
  topology_verified: bool
  physical_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  position_tolerance_m: float = 1.0e-10
  characteristic_residual_tolerance: float = 1.0e-8
  edge_alignment_tolerance: float = 0.25
  cell_residual_tolerance: float = 1.0e-2
  pressure_lineage_tolerance: float = 1.0e-8
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus,
    ):
      raise TypeError('status must be a field-refinement status')
    ####
    if self.source_field is not None and not isinstance(
      self.source_field,
      MocEulerAmbientFirstWedgeEntropyCharacteristicFieldResult,
    ):
      raise TypeError('source_field must be a characteristic field result or None')
    ####
    for name in ('refinement_level', 'subdivision_side_count'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f'{name} must be a positive integer')
      ####
    ####
    nodes = tuple(self.nodes)
    if any(
      not isinstance(node, MocEulerAmbientFirstWedgeEntropyCharacteristicNode)
      for node in nodes
    ):
      raise TypeError('nodes must contain typed characteristic nodes')
    ####
    if tuple(node.node_index for node in nodes) != tuple(range(len(nodes))):
      raise ValueError('refined nodes must have contiguous indices')
    ####
    cells = tuple(self.cells)
    node_indices = tuple(tuple(indices) for indices in self.cell_node_indices)
    samples = tuple(self.cell_samples)
    residuals = tuple(float(value) for value in self.cell_euler_residuals)
    if not (len(cells) == len(node_indices) == len(samples) == len(residuals)):
      raise ValueError('refined cells, node indices, samples, and residuals must align')
    ####
    if any(len(indices) != 3 for indices in node_indices):
      raise ValueError('each refined cell must retain three node indices')
    ####
    if any(not isinstance(cell, MocCharacteristicCell) for cell in cells):
      raise TypeError('cells must contain MocCharacteristicCell values')
    ####
    if any(not isinstance(sample, MocEulerAmbientFirstWedgeCellSample) for sample in samples):
      raise TypeError('cell_samples must contain typed Euler samples')
    ####
    if any(not isfinite(value) or value < 0.0 for value in residuals):
      raise ValueError('cell Euler residuals must be finite and nonnegative')
    ####
    if not isinstance(self.topology, MocTopologyResult):
      raise TypeError('topology must be a MocTopologyResult')
    ####
    edges = tuple(self.edge_vertex_indices)
    if any(
      len(edge) != 3
      or not isinstance(edge[2], CharacteristicFamily)
      or edge[0] == edge[1]
      for edge in edges
    ):
      raise ValueError('edge_vertex_indices must contain typed directed edges')
    ####
    for name in (
      'pressure_lineage_verified',
      'characteristic_geometry_verified',
      'variable_entropy_compatibility_verified',
      'cell_euler_residuals_finite',
      'cell_euler_residuals_verified',
      'topology_verified',
      'physical_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be bool')
      ####
    ####
    if self.physical_closure_verified or not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('local refinement cannot claim physical or production closure')
    ####
    object.__setattr__(self, 'nodes', nodes)
    object.__setattr__(self, 'cells', cells)
    object.__setattr__(self, 'cell_node_indices', node_indices)
    object.__setattr__(self, 'cell_samples', samples)
    object.__setattr__(self, 'cell_euler_residuals', residuals)
    object.__setattr__(self, 'edge_vertex_indices', edges)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return self.status is (
      MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus
      .CONVERGED_LOCAL_REFINEMENT
    )
  ####

  @property
  def local_consistency_verified(self) -> bool:
    return bool(
      self.converged
      and self.pressure_lineage_verified
      and self.characteristic_geometry_verified
      and self.variable_entropy_compatibility_verified
      and self.cell_euler_residuals_finite
      and self.cell_euler_residuals_verified
      and self.topology_verified
      and not self.physical_closure_verified
      and self.chain_promotion_blocked
      and not self.production_claim_allowed
    )
  ####

  @property
  def node_count(self) -> int:
    return len(self.nodes)
  ####

  @property
  def cell_count(self) -> int:
    return len(self.cells)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'local_consistency_verified': self.local_consistency_verified,
      'refinement_level': self.refinement_level,
      'subdivision_side_count': self.subdivision_side_count,
      'node_count': self.node_count,
      'cell_count': self.cell_count,
      'cell_euler_residuals': list(self.cell_euler_residuals),
      'maximum_cell_euler_residual': self.maximum_cell_euler_residual,
      'maximum_edge_alignment_residual': self.maximum_edge_alignment_residual,
      'minimum_forward_margin_m': self.minimum_forward_margin_m,
      'maximum_entropy_compatibility_residual': (
        self.maximum_entropy_compatibility_residual
      ),
      'maximum_pressure_lineage_residual': self.maximum_pressure_lineage_residual,
      'characteristic_midpoint_solve_count': self.characteristic_midpoint_solve_count,
      'checks': {
        'pressure_lineage_verified': self.pressure_lineage_verified,
        'characteristic_geometry_verified': self.characteristic_geometry_verified,
        'variable_entropy_compatibility_verified': (
          self.variable_entropy_compatibility_verified
        ),
        'cell_euler_residuals_finite': self.cell_euler_residuals_finite,
        'cell_euler_residuals_verified': self.cell_euler_residuals_verified,
        'topology_verified': self.topology_verified,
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


def _failure(
  status: MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus,
  source_field: MocEulerAmbientFirstWedgeEntropyCharacteristicFieldResult | None,
  refinement_level: int,
  message: str,
) -> MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult:
  return MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult(
    status=status,
    source_field=source_field,
    refinement_level=max(1, refinement_level),
    subdivision_side_count=2 ** max(1, refinement_level),
    nodes=(),
    cells=(),
    cell_node_indices=(),
    cell_samples=(),
    edge_vertex_indices=(),
    topology=_empty_topology(),
    cell_euler_residuals=(),
    maximum_cell_euler_residual=None,
    maximum_edge_alignment_residual=None,
    minimum_forward_margin_m=None,
    maximum_entropy_compatibility_residual=None,
    maximum_pressure_lineage_residual=None,
    characteristic_midpoint_solve_count=0,
    pressure_lineage_verified=False,
    characteristic_geometry_verified=False,
    variable_entropy_compatibility_verified=False,
    cell_euler_residuals_finite=False,
    cell_euler_residuals_verified=False,
    topology_verified=False,
    position_tolerance_m=(
      1.0e-10 if source_field is None else source_field.position_tolerance_m
    ),
    characteristic_residual_tolerance=(
      1.0e-8 if source_field is None else source_field.characteristic_residual_tolerance
    ),
    edge_alignment_tolerance=(
      0.25 if source_field is None else source_field.edge_alignment_tolerance
    ),
    cell_residual_tolerance=(
      1.0e-2 if source_field is None else source_field.cell_residual_tolerance
    ),
    pressure_lineage_tolerance=(
      1.0e-8 if source_field is None else source_field.pressure_lineage_tolerance
    ),
    message=message,
  )
####


def _characteristic_midpoint(
  first_index: int,
  second_index: int,
  family: CharacteristicFamily,
  nodes: Sequence[MocEulerAmbientFirstWedgeEntropyCharacteristicNode],
  gradient: tuple[float, float],
  residual_tolerance: float,
) -> tuple[tuple[float, float], CharacteristicState, float]:
  first = nodes[first_index]
  second = nodes[second_index]
  point = (
    0.5 * (first.point_m[0] + second.point_m[0]),
    0.5 * (first.point_m[1] + second.point_m[1]),
  )
  total_pressure = exp(
    0.5 * (log(first.total_pressure_Pa) + log(second.total_pressure_Pa))
  )
  nu_guess = 0.5 * (first.state.nu_rad + second.state.nu_rad)
  mach_guess = inverse_prandtl_meyer_angle_rad(nu_guess, first.state.gamma)
  if not mach_guess.converged or mach_guess.value is None:
    raise ValueError('characteristic midpoint leaves the supersonic PM domain')
  ####

  def compatibility(values: Sequence[float]) -> np.ndarray:
    try:
      midpoint = CharacteristicState(
        x_m=point[0],
        y_m=point[1],
        theta_rad=float(values[0]),
        mach=float(values[1]),
        gamma=first.state.gamma,
      )
    except (TypeError, ValueError):
      return np.full(2, 1.0e3, dtype=float)
    ####
    first_metric = _edge_metric(
      (first.point_m, point),
      (first.state, midpoint),
      0,
      1,
      family,
      gradient,
    )
    second_metric = _edge_metric(
      (point, second.point_m),
      (midpoint, second.state),
      0,
      1,
      family,
      gradient,
    )
    if first_metric is None or second_metric is None:
      return np.full(2, 1.0e3, dtype=float)
    ####
    return np.asarray((
      first_metric.actual - first_metric.source,
      second_metric.actual - second_metric.source,
    ), dtype=float)
  ####

  solved = root(
    compatibility,
    np.asarray((0.5 * (first.state.theta_rad + second.state.theta_rad), mach_guess.value)),
    method='hybr',
    options={'xtol': 1.0e-12, 'maxfev': 1200},
  )
  residual = compatibility(solved.x)
  if (
    not all(isfinite(float(value)) for value in solved.x)
    or not all(isfinite(float(value)) for value in residual)
    or max(abs(float(value)) for value in residual) > residual_tolerance
  ):
    raise ValueError(
      'characteristic midpoint solve did not meet compatibility tolerance '
      f'({max(abs(float(value)) for value in residual):.6g})'
    )
  ####
  midpoint = CharacteristicState(
    x_m=point[0],
    y_m=point[1],
    theta_rad=float(solved.x[0]),
    mach=float(solved.x[1]),
    gamma=first.state.gamma,
  )
  return point, midpoint, total_pressure
####


def _interpolated_midpoint(
  first: MocEulerAmbientFirstWedgeEntropyCharacteristicNode,
  second: MocEulerAmbientFirstWedgeEntropyCharacteristicNode,
) -> tuple[tuple[float, float], CharacteristicState, float]:
  point = (
    0.5 * (first.point_m[0] + second.point_m[0]),
    0.5 * (first.point_m[1] + second.point_m[1]),
  )
  theta = 0.5 * (first.state.theta_rad + second.state.theta_rad)
  nu = 0.5 * (first.state.nu_rad + second.state.nu_rad)
  inversion = inverse_prandtl_meyer_angle_rad(nu, first.state.gamma)
  if not inversion.converged or inversion.value is None:
    raise ValueError('cellwise midpoint leaves the supersonic PM domain')
  ####
  state = CharacteristicState(
    x_m=point[0],
    y_m=point[1],
    theta_rad=theta,
    mach=inversion.value,
    gamma=first.state.gamma,
  )
  pressure = exp(
    0.5 * (
      log(first.total_pressure_Pa) + log(second.total_pressure_Pa)
    )
  )
  return point, state, pressure
####


def refine_euler_ambient_first_wedge_entropy_characteristic_field(
  source_field: MocEulerAmbientFirstWedgeEntropyCharacteristicFieldResult,
  *,
  refinement_level: int = 2,
) -> MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult:
  """Refine the bounded four-triangle field by characteristic midpoint solves.

  Each level bisects all triangle edges conformingly. Midpoints on inherited
  ``C+``/``C-`` edges solve the two half-edge compatibility equations; other
  midpoints use bounded convex interpolation. The operation never samples or
  extrapolates beyond the source field. Even a locally passing result remains
  diagnostic: global reflected-boundary and shock closure are not solved.
  """

  if not isinstance(
    source_field,
    MocEulerAmbientFirstWedgeEntropyCharacteristicFieldResult,
  ):
    return _failure(
      MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.INVALID_INPUT,
      None,
      refinement_level if isinstance(refinement_level, int) else 1,
      'source_field must be an entropy-characteristic field result',
    )
  ####
  if (
    isinstance(refinement_level, bool)
    or not isinstance(refinement_level, int)
    or not 1 <= refinement_level <= 4
  ):
    return _failure(
      MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.INVALID_INPUT,
      source_field,
      1,
      'refinement_level must be an integer from one through four',
    )
  ####
  if (
    source_field.source_trial is None
    or source_field.source_pressure_gradient is None
    or not source_field.pressure_lineage_verified
    or not source_field.characteristic_geometry_verified
    or not source_field.variable_entropy_compatibility_verified
    or not source_field.internal_characteristic_closure_verified
    or not source_field.topology.connected
    or not source_field.topology.forms_closed_zone
  ):
    return _failure(
      MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.SOURCE_REQUIRED,
      source_field,
      refinement_level,
      'source field must retain pressure, characteristic, and connected-mesh gates',
    )
  ####
  if len(source_field.nodes) < 3 or len(source_field.cells) != 4:
    return _failure(
      MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.SOURCE_REQUIRED,
      source_field,
      refinement_level,
      'refinement requires the bounded four-triangle characteristic field',
    )
  ####
  try:
    point_indices = {node.point_m: node.node_index for node in source_field.nodes}
    if len(point_indices) != len(source_field.nodes):
      raise ValueError('source field contains duplicate node coordinates')
    ####
    triangles = [
      tuple(point_indices[tuple(point)] for point in cell.vertices_xr_m)
      for cell in source_field.cells
    ]
    if any(len(triangle) != 3 for triangle in triangles):
      raise ValueError('source field cells must be triangles')
    ####
    characteristic_edges = {
      tuple(sorted((first, second))): (first, second, family)
      for first, second, family in source_field.edge_vertex_indices
    }
    if len(characteristic_edges) != len(source_field.edge_vertex_indices):
      raise ValueError('source characteristic edge keys must be unique')
    ####
    nodes = list(source_field.nodes)
    source_gradient = source_field.source_pressure_gradient
    midpoint_solve_count = 0

    for _level in range(refinement_level):
      midpoint_indices: dict[tuple[int, int], int] = {}
      for triangle in triangles:
        for first, second in zip(
          triangle,
          (triangle[1], triangle[2], triangle[0]),
          strict=True,
        ):
          key = tuple(sorted((first, second)))
          if key in midpoint_indices:
            continue
          ####
          if key in characteristic_edges:
            directed_first, directed_second, family = characteristic_edges[key]
            point, state, pressure = _characteristic_midpoint(
              directed_first,
              directed_second,
              family,
              nodes,
              source_gradient,
              source_field.characteristic_residual_tolerance,
            )
            kind = 'characteristic-compatibility-midpoint'
            lineage = 'characteristic-log-pressure-midpoint'
            midpoint_solve_count += 1
          else:
            point, state, pressure = _interpolated_midpoint(
              nodes[first],
              nodes[second],
            )
            kind = 'bounded-cellwise-interpolation-midpoint'
            lineage = 'cellwise-log-pressure-midpoint'
          ####
          midpoint_indices[key] = len(nodes)
          nodes.append(
            MocEulerAmbientFirstWedgeEntropyCharacteristicNode(
              node_index=len(nodes),
              node_kind=kind,
              pressure_lineage=lineage,
              point_m=point,
              state=state,
              total_pressure_Pa=pressure,
            )
          )
        ####
      ####

      refined_triangles: list[tuple[int, int, int]] = []
      for first, second, third in triangles:
        first_mid = midpoint_indices[tuple(sorted((first, second)))]
        second_mid = midpoint_indices[tuple(sorted((second, third)))]
        third_mid = midpoint_indices[tuple(sorted((third, first)))]
        refined_triangles.extend((
          (first, first_mid, third_mid),
          (first_mid, second, second_mid),
          (third_mid, second_mid, third),
          (first_mid, second_mid, third_mid),
        ))
      ####
      next_characteristic_edges: dict[
        tuple[int, int], tuple[int, int, CharacteristicFamily]
      ] = {}
      for first, second, family in characteristic_edges.values():
        middle = midpoint_indices[tuple(sorted((first, second)))]
        next_characteristic_edges[tuple(sorted((first, middle)))] = (
          first,
          middle,
          family,
        )
        next_characteristic_edges[tuple(sorted((middle, second)))] = (
          middle,
          second,
          family,
        )
      ####
      triangles = refined_triangles
      characteristic_edges = next_characteristic_edges
    ####

    cells: list[MocCharacteristicCell] = []
    cell_node_indices: list[tuple[int, int, int]] = []
    cell_samples: list[MocEulerAmbientFirstWedgeCellSample] = []
    residuals: list[float] = []
    for cell_index, triangle in enumerate(triangles):
      points = tuple(nodes[index].point_m for index in triangle)
      states = tuple(nodes[index].state for index in triangle)
      pressures = tuple(nodes[index].total_pressure_Pa for index in triangle)
      centerline_indices = tuple(
        index
        for index in triangle
        if abs(nodes[index].point_m[1]) <= source_field.position_tolerance_m
      )
      boundary_indices = tuple(index for index in triangle if index not in centerline_indices)
      cells.append(
        MocCharacteristicCell(
          cell_index=cell_index,
          cell_kind='post-shock-ambient-entropy-characteristic-refined-subcell',
          vertices_xr_m=points,
          centerline_indices=centerline_indices,
          boundary_indices=boundary_indices,
        )
      )
      cell_node_indices.append(triangle)
      sample = MocEulerAmbientFirstWedgeCellSample(
        vertices_xr_m=points,
        states=states,
        total_pressure_Pa=pressures,
      )
      cell_samples.append(sample)
      residuals.append(_cell_euler_residual(points, states, pressures))
    ####
  except (ArithmeticError, KeyError, TypeError, ValueError) as error:
    return _failure(
      MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.CHARACTERISTIC_SOLVE_FAILURE,
      source_field,
      refinement_level,
      f'characteristic midpoint refinement failed: {error}',
    )
  ####

  edge_records = tuple(characteristic_edges.values())
  metrics = tuple(
    _edge_metric(
      tuple(nodes[index].point_m for index in (first, second)),
      tuple(nodes[index].state for index in (first, second)),
      0,
      1,
      family,
      source_gradient,
    )
    for first, second, family in edge_records
  )
  if any(metric is None for metric in metrics):
    return _failure(
      MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.CHARACTERISTIC_GEOMETRY_FAILURE,
      source_field,
      refinement_level,
      'refined characteristic edge produced a non-finite metric',
    )
  ####
  typed_metrics = tuple(metric for metric in metrics if metric is not None)
  maximum_alignment = max(metric.alignment for metric in typed_metrics)
  minimum_forward = min(metric.forward_margin for metric in typed_metrics)
  maximum_compatibility = max(metric.compatibility for metric in typed_metrics)
  reference = nodes[0]
  pressure_residuals = tuple(
    abs(
      log(node.total_pressure_Pa)
      - log(reference.total_pressure_Pa)
      - source_gradient[0] * (node.point_m[0] - reference.point_m[0])
      - source_gradient[1] * (node.point_m[1] - reference.point_m[1])
    )
    for node in nodes
  )
  maximum_pressure_residual = max(pressure_residuals, default=None)
  pressure_verified = bool(
    maximum_pressure_residual is not None
    and maximum_pressure_residual <= source_field.pressure_lineage_tolerance
  )
  geometry_verified = bool(
    maximum_alignment <= source_field.edge_alignment_tolerance
    and minimum_forward > source_field.position_tolerance_m
  )
  compatibility_verified = bool(
    maximum_compatibility <= source_field.characteristic_residual_tolerance
  )
  topology = validate_moc_mesh(cells)
  topology_verified = bool(
    topology.connected
    and topology.forms_closed_zone
    and topology.nonmanifold_edge_count == 0
  )
  maximum_residual = max(residuals, default=None)
  residuals_finite = bool(residuals and all(isfinite(value) for value in residuals))
  residuals_verified = bool(
    residuals_finite
    and maximum_residual is not None
    and maximum_residual <= source_field.cell_residual_tolerance
  )
  if not pressure_verified:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.PRESSURE_LINEAGE_FAILURE
    message = 'refinement did not retain the source log-pressure field'
  elif not geometry_verified:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.CHARACTERISTIC_GEOMETRY_FAILURE
    message = 'refined characteristic geometry or forward orientation failed'
  elif not compatibility_verified:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.CHARACTERISTIC_COMPATIBILITY_FAILURE
    message = 'refined characteristic edges did not meet compatibility tolerance'
  elif not topology_verified:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.TOPOLOGY_FAILURE
    message = f'refined cell topology failed: {topology.message}'
  elif not residuals_verified:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.EULER_RESIDUAL_FAILURE
    message = (
      'refinement is characteristic-compatible but the local Euler residual '
      f'remains above tolerance ({maximum_residual})'
    )
  else:
    status = MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementStatus.CONVERGED_LOCAL_REFINEMENT
    message = (
      'local characteristic, pressure-lineage, topology, and Euler gates pass; '
      'global reflected-boundary closure remains open'
    )
  ####

  return MocEulerAmbientFirstWedgeEntropyCharacteristicFieldRefinementResult(
    status=status,
    source_field=source_field,
    refinement_level=refinement_level,
    subdivision_side_count=2 ** refinement_level,
    nodes=tuple(nodes),
    cells=tuple(cells),
    cell_node_indices=tuple(cell_node_indices),
    cell_samples=tuple(cell_samples),
    edge_vertex_indices=edge_records,
    topology=topology,
    cell_euler_residuals=tuple(residuals),
    maximum_cell_euler_residual=maximum_residual,
    maximum_edge_alignment_residual=maximum_alignment,
    minimum_forward_margin_m=minimum_forward,
    maximum_entropy_compatibility_residual=maximum_compatibility,
    maximum_pressure_lineage_residual=maximum_pressure_residual,
    characteristic_midpoint_solve_count=midpoint_solve_count,
    pressure_lineage_verified=pressure_verified,
    characteristic_geometry_verified=geometry_verified,
    variable_entropy_compatibility_verified=compatibility_verified,
    cell_euler_residuals_finite=residuals_finite,
    cell_euler_residuals_verified=residuals_verified,
    topology_verified=topology_verified,
    position_tolerance_m=source_field.position_tolerance_m,
    characteristic_residual_tolerance=source_field.characteristic_residual_tolerance,
    edge_alignment_tolerance=source_field.edge_alignment_tolerance,
    cell_residual_tolerance=source_field.cell_residual_tolerance,
    pressure_lineage_tolerance=source_field.pressure_lineage_tolerance,
    message=message,
  )
####
