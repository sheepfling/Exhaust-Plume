"""Integrate source-identified reflected C+ paths through a bounded interpolant.

This audit holds the C+ invariant from its reflected centerline source and
linearly interpolates the opposing C- invariant in x between adjacent retained
boundary sources. It measures path closure against independently constructed
cross-pair nodes and tracks same-family path crossings. The interpolant is a
research diagnostic, not a source-resolved physical field or shock solution.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from enum import Enum
from math import ceil, cos, hypot, isfinite, pi, sin, tan
from numbers import Real

from exhaust_plume.models.moc.boundary import MocReflectedBoundaryResult
from exhaust_plume.models.moc.primitives import (
  CharacteristicFamily,
  CharacteristicState,
  centerline_characteristic_point,
  inverse_prandtl_meyer_angle_rad,
)
from exhaust_plume.validation.moc_reflected_cross_pair_lattice import (
  MocReflectedCrossPairLatticeStatus,
  MocReflectedCrossPairNode,
  audit_reflected_cross_pair_lattice,
)
from exhaust_plume.validation._moc_reflected_boundary_domain import (
  ReflectedBoundaryDomainStatus,
  classify_reflected_boundary_domain_point,
)

__all__ = (
  'MOC_REFLECTED_CHARACTERISTIC_PATH_REFINEMENT_OPERATOR_ID',
  'MocReflectedCharacteristicPathStatus',
  'MocReflectedCharacteristicPathCrossing',
  'MocReflectedCharacteristicPathAudit',
  'audit_reflected_characteristic_path_refinement',
)

MOC_REFLECTED_CHARACTERISTIC_PATH_REFINEMENT_OPERATOR_ID = (
  'op.moc.reflected-characteristic-path-refinement-v1'
)


class MocReflectedCharacteristicPathStatus(str, Enum):
  """Whether source paths could be integrated over the declared interpolant."""

  AUDITED = 'reflected-characteristic-paths-audited'
  SOURCE_LATTICE_FAILURE = 'reflected-characteristic-path-source-lattice-failure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedCharacteristicPathCrossing:
  """One crossing between adjacent source-identified integrated C+ paths."""

  centerline_source_indices: tuple[int, int]
  boundary_source_interval_index: int
  point_m: tuple[float, float]
  one_sided_states: tuple[CharacteristicState, CharacteristicState]
  k_plus_jump_rad: float
  flow_angle_jump_rad: float
  mach_jump: float
  characteristic_angle_separation_rad: float
  transversality: float
  boundary_domain_status: ReflectedBoundaryDomainStatus

  def __post_init__(self) -> None:
    indices = tuple(self.centerline_source_indices)
    if (
      len(indices) != 2
      or any(isinstance(index, bool) or not isinstance(index, int) or index < 0 for index in indices)
      or indices[1] != indices[0] + 1
    ):
      raise ValueError('centerline_source_indices must identify adjacent sources')
    ####
    object.__setattr__(self, 'centerline_source_indices', indices)
    if (
      isinstance(self.boundary_source_interval_index, bool)
      or not isinstance(self.boundary_source_interval_index, int)
      or self.boundary_source_interval_index < 0
    ):
      raise ValueError('boundary_source_interval_index must be nonnegative')
    ####
    if len(self.point_m) != 2 or any(
      isinstance(value, bool)
      or not isinstance(value, Real)
      or not isfinite(float(value))
      for value in self.point_m
    ):
      raise ValueError('point_m must contain two finite real coordinates')
    ####
    point = (float(self.point_m[0]), float(self.point_m[1]))
    object.__setattr__(self, 'point_m', point)
    states = tuple(self.one_sided_states)
    if len(states) != 2 or any(not isinstance(state, CharacteristicState) for state in states):
      raise TypeError('one_sided_states must contain two CharacteristicState values')
    ####
    if any(hypot(state.x_m - point[0], state.y_m - point[1]) > 1.0e-9 for state in states):
      raise ValueError('one-sided states must be located at the crossing point')
    ####
    object.__setattr__(self, 'one_sided_states', states)
    for name in (
      'k_plus_jump_rad',
      'flow_angle_jump_rad',
      'mach_jump',
      'characteristic_angle_separation_rad',
      'transversality',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(float(value)):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, float(value))
    ####
    if self.k_plus_jump_rad < 0.0:
      raise ValueError('k_plus_jump_rad must be nonnegative')
    ####
    if self.characteristic_angle_separation_rad < 0.0:
      raise ValueError('characteristic_angle_separation_rad must be nonnegative')
    ####
    if not 0.0 <= self.transversality <= 1.0:
      raise ValueError('transversality must be in [0, 1]')
    ####
    if not isinstance(self.boundary_domain_status, ReflectedBoundaryDomainStatus):
      raise TypeError('boundary_domain_status must be a ReflectedBoundaryDomainStatus')
    ####
  ####

  @property
  def within_boundary_domain(self) -> bool:
    return self.boundary_domain_status is ReflectedBoundaryDomainStatus.WITHIN_DOMAIN
  ####

  @property
  def source_cell_indices(self) -> tuple[int, int]:
    return self.centerline_source_indices[0], self.boundary_source_interval_index
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'family': CharacteristicFamily.PLUS.value,
      'centerline_source_indices': list(self.centerline_source_indices),
      'boundary_source_interval_index': self.boundary_source_interval_index,
      'source_cell_indices': list(self.source_cell_indices),
      'point_m': list(self.point_m),
      'one_sided_states': [
        {
          'theta_rad': state.theta_rad,
          'mach': state.mach,
          'k_plus_rad': state.k_plus,
          'k_minus_rad': state.k_minus,
        }
        for state in self.one_sided_states
      ],
      'k_plus_jump_rad': self.k_plus_jump_rad,
      'flow_angle_jump_rad': self.flow_angle_jump_rad,
      'mach_jump': self.mach_jump,
      'characteristic_angle_separation_rad': self.characteristic_angle_separation_rad,
      'transversality': self.transversality,
      'boundary_domain_status': self.boundary_domain_status.value,
      'within_boundary_domain': self.within_boundary_domain,
      'geometry_kind': 'rk4-c-plus-path-over-linear-k-minus-x-interpolant',
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedCharacteristicPathAudit:
  """Endpoint closure and crossing evidence for integrated reflected C+ paths."""

  status: MocReflectedCharacteristicPathStatus
  source_lattice_status: MocReflectedCrossPairLatticeStatus
  sample_count: int
  path_subdivision_count: int
  tested_path_count: int
  endpoint_supported_path_count: int
  integrated_path_count: int
  unsupported_path_count: int
  nonforward_path_count: int
  invalid_path_count: int
  crossing_pair_count: int
  chord_plus_crossing_count: int
  matched_chord_crossing_count: int
  median_endpoint_closure_error_m: float | None
  p95_endpoint_closure_error_m: float | None
  maximum_endpoint_closure_error_m: float | None
  node_component_count: int
  cell_component_count: int
  lattice_node_count: int
  domain_supported_node_count: int
  out_of_domain_node_count: int
  domain_supported_path_count: int
  out_of_domain_path_count: int
  in_domain_crossing_count: int
  out_of_domain_crossing_count: int
  crossings: tuple[MocReflectedCharacteristicPathCrossing, ...]
  failed_centerline_source_index: int | None
  message: str

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocReflectedCharacteristicPathStatus):
      raise TypeError('status must be a MocReflectedCharacteristicPathStatus')
    ####
    if not isinstance(self.source_lattice_status, MocReflectedCrossPairLatticeStatus):
      raise TypeError('source_lattice_status must be a MocReflectedCrossPairLatticeStatus')
    ####
    for name in (
      'sample_count',
      'path_subdivision_count',
      'tested_path_count',
      'endpoint_supported_path_count',
      'integrated_path_count',
      'unsupported_path_count',
      'nonforward_path_count',
      'invalid_path_count',
      'crossing_pair_count',
      'chord_plus_crossing_count',
      'matched_chord_crossing_count',
      'node_component_count',
      'cell_component_count',
      'lattice_node_count',
      'domain_supported_node_count',
      'out_of_domain_node_count',
      'domain_supported_path_count',
      'out_of_domain_path_count',
      'in_domain_crossing_count',
      'out_of_domain_crossing_count',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if self.integrated_path_count > self.endpoint_supported_path_count:
      raise ValueError('integrated_path_count cannot exceed endpoint support')
    ####
    if self.endpoint_supported_path_count + self.unsupported_path_count != self.tested_path_count:
      raise ValueError('supported and unsupported path counts must partition tested paths')
    ####
    if self.domain_supported_node_count + self.out_of_domain_node_count != self.lattice_node_count:
      raise ValueError('domain node counts must partition the source-pair lattice')
    ####
    if self.domain_supported_path_count + self.out_of_domain_path_count != self.integrated_path_count:
      raise ValueError('domain path counts must partition integrated paths')
    ####
    if self.in_domain_crossing_count + self.out_of_domain_crossing_count != len(self.crossings):
      raise ValueError('domain crossing counts must partition reported crossings')
    ####
    if len(self.crossings) > self.crossing_pair_count:
      raise ValueError('crossing count cannot exceed integrated crossing pairs')
    ####
    if self.matched_chord_crossing_count > min(self.chord_plus_crossing_count, len(self.crossings)):
      raise ValueError('matched crossing count exceeds one of its source counts')
    ####
    crossings = tuple(self.crossings)
    if any(not isinstance(item, MocReflectedCharacteristicPathCrossing) for item in crossings):
      raise TypeError('crossings must contain typed path crossings')
    ####
    object.__setattr__(self, 'crossings', crossings)
    for name in (
      'median_endpoint_closure_error_m',
      'p95_endpoint_closure_error_m',
      'maximum_endpoint_closure_error_m',
    ):
      value = getattr(self, name)
      if value is not None and (
        isinstance(value, bool)
        or not isinstance(value, Real)
        or not isfinite(float(value))
        or value < 0.0
      ):
        raise ValueError(f'{name} must be finite and nonnegative when supplied')
      ####
      if value is not None:
        object.__setattr__(self, name, float(value))
      ####
    ####
    if not isinstance(self.message, str):
      raise TypeError('message must be a string')
    ####
  ####

  @property
  def characteristic_curve_geometry_verified(self) -> bool:
    """The opposing-family interpolation is not an admitted physical field."""

    return False
  ####

  @property
  def shock_fit_equation_verified(self) -> bool:
    return False
  ####

  @property
  def physical_closure_verified(self) -> bool:
    return False
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'operator_id': MOC_REFLECTED_CHARACTERISTIC_PATH_REFINEMENT_OPERATOR_ID,
      'status': self.status.value,
      'source_lattice_status': self.source_lattice_status.value,
      'sample_count': self.sample_count,
      'path_subdivision_count': self.path_subdivision_count,
      'path_model': {
        'integrator': 'classical-runge-kutta-4-uniform-x',
        'fixed_invariant': 'K_plus-from-reflected-centerline-source',
        'opposing_invariant_interpolation': 'linear-in-x-between-adjacent-boundary-sources',
      },
      'tested_path_count': self.tested_path_count,
      'endpoint_supported_path_count': self.endpoint_supported_path_count,
      'integrated_path_count': self.integrated_path_count,
      'unsupported_path_count': self.unsupported_path_count,
      'nonforward_path_count': self.nonforward_path_count,
      'invalid_path_count': self.invalid_path_count,
      'crossing_pair_count': self.crossing_pair_count,
      'chord_plus_crossing_count': self.chord_plus_crossing_count,
      'integrated_crossing_count': len(self.crossings),
      'matched_chord_crossing_count': self.matched_chord_crossing_count,
      'endpoint_closure_error_m': {
        'median': self.median_endpoint_closure_error_m,
        'p95': self.p95_endpoint_closure_error_m,
        'maximum': self.maximum_endpoint_closure_error_m,
      },
      'node_component_count': self.node_component_count,
      'cell_component_count': self.cell_component_count,
      'lattice_node_count': self.lattice_node_count,
      'retained_boundary_domain': {
        'rule': 'no-extrapolation: boundary-source x span and 0 <= y <= interpolated pressure-boundary height',
        'domain_supported_node_count': self.domain_supported_node_count,
        'out_of_domain_node_count': self.out_of_domain_node_count,
        'domain_supported_path_count': self.domain_supported_path_count,
        'out_of_domain_path_count': self.out_of_domain_path_count,
        'in_domain_crossing_count': self.in_domain_crossing_count,
        'out_of_domain_crossing_count': self.out_of_domain_crossing_count,
      },
      'crossings': [crossing.as_report() for crossing in self.crossings],
      'checks': {
        'characteristic_curve_geometry_verified': False,
        'shock_fit_equation_verified': False,
        'physical_closure_verified': False,
        'production_claim_allowed': False,
      },
      'failed_centerline_source_index': self.failed_centerline_source_index,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class _IntegratedPlusPath:
  points: tuple[tuple[float, float], ...]
  k_plus_rad: float
  k_minus_start_rad: float
  k_minus_end_rad: float
  gamma: float
####


def _state_from_invariants(
    x_m: float,
    y_m: float,
    k_plus_rad: float,
    k_minus_rad: float,
    gamma: float,
) -> CharacteristicState | None:
  nu = 0.5 * (k_minus_rad - k_plus_rad)
  if nu < -1.0e-12:
    return None
  ####
  result = inverse_prandtl_meyer_angle_rad(max(0.0, nu), gamma)
  if not result.converged or result.value is None:
    return None
  ####
  return CharacteristicState(
    x_m=x_m,
    y_m=y_m,
    theta_rad=0.5 * (k_plus_rad + k_minus_rad),
    mach=result.value,
    gamma=gamma,
  )
####


def _path_slope(path: _IntegratedPlusPath, x_m: float) -> float | None:
  x_start = path.points[0][0]
  x_end = path.points[-1][0]
  fraction = (x_m - x_start) / (x_end - x_start)
  k_minus = path.k_minus_start_rad + fraction * (
    path.k_minus_end_rad - path.k_minus_start_rad
  )
  state = _state_from_invariants(
    x_m,
    0.0,
    path.k_plus_rad,
    k_minus,
    path.gamma,
  )
  if state is None:
    return None
  ####
  angle = state.theta_rad + state.mu_rad
  if abs(cos(angle)) <= 1.0e-8:
    return None
  ####
  slope = tan(angle)
  return slope if isfinite(slope) else None
####


def _integrate_plus_path(
    start: MocReflectedCrossPairNode,
    end: MocReflectedCrossPairNode,
    plus_source: CharacteristicState,
    boundary_start: CharacteristicState,
    boundary_end: CharacteristicState,
    subdivisions: int,
) -> _IntegratedPlusPath | None:
  x_start, y_start = start.point_m
  x_end, y_end = end.point_m
  if x_end <= x_start:
    return None
  ####
  template = _IntegratedPlusPath(
    points=((x_start, y_start), (x_end, y_end)),
    k_plus_rad=plus_source.k_plus,
    k_minus_start_rad=boundary_start.k_minus,
    k_minus_end_rad=boundary_end.k_minus,
    gamma=plus_source.gamma,
  )
  step = (x_end - x_start) / subdivisions
  points = [(x_start, y_start)]
  y = y_start
  for index in range(subdivisions):
    x = x_start + index * step
    k1 = _path_slope(template, x)
    k2 = _path_slope(template, x + 0.5 * step)
    k3 = k2
    k4 = _path_slope(template, x + step)
    if any(value is None for value in (k1, k2, k3, k4)):
      return None
    ####
    y += step * (k1 + 2.0 * k2 + 2.0 * k3 + k4) / 6.0
    points.append((x_start + (index + 1) * step, y))
  ####
  return _IntegratedPlusPath(
    points=tuple(points),
    k_plus_rad=template.k_plus_rad,
    k_minus_start_rad=template.k_minus_start_rad,
    k_minus_end_rad=template.k_minus_end_rad,
    gamma=template.gamma,
  )
####


def _polyline_y_at(path: _IntegratedPlusPath, x_m: float) -> float:
  points = path.points
  index = max(0, min(len(points) - 2, bisect_right([p[0] for p in points], x_m) - 1))
  x0, y0 = points[index]
  x1, y1 = points[index + 1]
  fraction = (x_m - x0) / (x1 - x0)
  return y0 + fraction * (y1 - y0)
####


def _path_state_at(
    path: _IntegratedPlusPath,
    x_m: float,
    y_m: float,
) -> CharacteristicState | None:
  fraction = (x_m - path.points[0][0]) / (path.points[-1][0] - path.points[0][0])
  k_minus = path.k_minus_start_rad + fraction * (
    path.k_minus_end_rad - path.k_minus_start_rad
  )
  return _state_from_invariants(
    x_m,
    y_m,
    path.k_plus_rad,
    k_minus,
    path.gamma,
  )
####


def _crossing_from_paths(
    first: _IntegratedPlusPath,
    second: _IntegratedPlusPath,
    centerline_source_index: int,
    boundary_source_interval_index: int,
    *,
    position_tolerance_m: float,
    boundary_points_m: tuple[tuple[float, float], ...],
) -> tuple[MocReflectedCharacteristicPathCrossing, ...]:
  lower_x = max(first.points[0][0], second.points[0][0])
  upper_x = min(first.points[-1][0], second.points[-1][0])
  if upper_x <= lower_x + position_tolerance_m:
    return ()
  ####
  x_samples = sorted(
    {
      lower_x,
      upper_x,
      *(point[0] for point in first.points if lower_x < point[0] < upper_x),
      *(point[0] for point in second.points if lower_x < point[0] < upper_x),
    }
  )
  differences = tuple(
    _polyline_y_at(first, x) - _polyline_y_at(second, x)
    for x in x_samples
  )
  crossing_xs: list[float] = []
  for index in range(len(x_samples) - 1):
    first_difference = differences[index]
    second_difference = differences[index + 1]
    if first_difference * second_difference < 0.0:
      fraction = -first_difference / (second_difference - first_difference)
      crossing_xs.append(
        x_samples[index]
        + fraction * (x_samples[index + 1] - x_samples[index])
      )
    elif (
      0 < index < len(x_samples) - 1
      and abs(first_difference) <= position_tolerance_m
      and differences[index - 1] * second_difference < 0.0
    ):
      crossing_xs.append(x_samples[index])
    ####
  ####

  crossings: list[MocReflectedCharacteristicPathCrossing] = []
  for crossing_x in crossing_xs:
    first_y = _polyline_y_at(first, crossing_x)
    second_y = _polyline_y_at(second, crossing_x)
    crossing_y = 0.5 * (first_y + second_y)
    first_state = _path_state_at(first, crossing_x, crossing_y)
    second_state = _path_state_at(second, crossing_x, crossing_y)
    if first_state is None or second_state is None:
      continue
    ####
    first_angle = first_state.theta_rad + first_state.mu_rad
    second_angle = second_state.theta_rad + second_state.mu_rad
    angle_difference = (second_angle - first_angle + 0.5 * pi) % pi - 0.5 * pi
    crossings.append(
      MocReflectedCharacteristicPathCrossing(
        centerline_source_indices=(centerline_source_index, centerline_source_index + 1),
        boundary_source_interval_index=boundary_source_interval_index,
        point_m=(crossing_x, crossing_y),
        one_sided_states=(first_state, second_state),
        k_plus_jump_rad=abs(first_state.k_plus - second_state.k_plus),
        flow_angle_jump_rad=second_state.theta_rad - first_state.theta_rad,
        mach_jump=second_state.mach - first_state.mach,
        characteristic_angle_separation_rad=abs(angle_difference),
        transversality=abs(sin(angle_difference)),
        boundary_domain_status=classify_reflected_boundary_domain_point(
          (crossing_x, crossing_y),
          boundary_points_m,
          position_tolerance_m=position_tolerance_m,
        ).status,
      )
    )
  ####
  return tuple(crossings)
####


def _empty_audit(
    lattice_status: MocReflectedCrossPairLatticeStatus,
    sample_count: int,
    path_subdivisions: int,
    message: str,
    *,
    failed_centerline_source_index: int | None = None,
) -> MocReflectedCharacteristicPathAudit:
  return MocReflectedCharacteristicPathAudit(
    status=MocReflectedCharacteristicPathStatus.SOURCE_LATTICE_FAILURE,
    source_lattice_status=lattice_status,
    sample_count=sample_count,
    path_subdivision_count=path_subdivisions,
    tested_path_count=0,
    endpoint_supported_path_count=0,
    integrated_path_count=0,
    unsupported_path_count=0,
    nonforward_path_count=0,
    invalid_path_count=0,
    crossing_pair_count=0,
    chord_plus_crossing_count=0,
    matched_chord_crossing_count=0,
    median_endpoint_closure_error_m=None,
    p95_endpoint_closure_error_m=None,
    maximum_endpoint_closure_error_m=None,
    node_component_count=0,
    cell_component_count=0,
    lattice_node_count=0,
    domain_supported_node_count=0,
    out_of_domain_node_count=0,
    domain_supported_path_count=0,
    out_of_domain_path_count=0,
    in_domain_crossing_count=0,
    out_of_domain_crossing_count=0,
    crossings=(),
    failed_centerline_source_index=failed_centerline_source_index,
    message=message,
  )
####


def audit_reflected_characteristic_path_refinement(
    boundary_result: MocReflectedBoundaryResult,
    *,
    path_subdivision_count: int = 8,
    position_tolerance_m: float = 1.0e-10,
    invariant_tolerance_rad: float = 1.0e-10,
) -> MocReflectedCharacteristicPathAudit:
  """Integrate source-indexed C+ paths and audit closure/crossings.

  For each reflected centerline source ``i`` and adjacent boundary sources
  ``j, j+1``, the method fixes ``K+`` from source ``i`` and linearly varies
  ``K-`` in x between the two boundary states. Classical RK4 integrates
  ``dy/dx = tan(theta + mu)`` between the corresponding cross-pair nodes.
  The endpoint defect is measured against the independently solved node at
  ``(i, j+1)``. Neighboring integrated paths are checked for same-family
  crossings over their common x support.

  The linear opposing-invariant interpolant is explicit and bounded; it is
  not independently sourced or sufficient for characteristic, shock, field,
  or production verification.
  """

  if not isinstance(boundary_result, MocReflectedBoundaryResult):
    raise TypeError('boundary_result must be a MocReflectedBoundaryResult')
  ####
  if (
    isinstance(path_subdivision_count, bool)
    or not isinstance(path_subdivision_count, int)
    or not 1 <= path_subdivision_count <= 128
  ):
    raise ValueError('path_subdivision_count must be an integer in [1, 128]')
  ####
  for name, value in (
    ('position_tolerance_m', position_tolerance_m),
    ('invariant_tolerance_rad', invariant_tolerance_rad),
  ):
    if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(float(value)) or value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####

  position_tolerance = float(position_tolerance_m)
  invariant_tolerance = float(invariant_tolerance_rad)
  lattice = audit_reflected_cross_pair_lattice(
    boundary_result,
    position_tolerance_m=position_tolerance,
    invariant_tolerance_rad=invariant_tolerance,
  )
  if lattice.status is not MocReflectedCrossPairLatticeStatus.AUDITED:
    return _empty_audit(
      lattice.status,
      lattice.sample_count,
      path_subdivision_count,
      f'source-pair lattice did not audit: {lattice.message}',
      failed_centerline_source_index=lattice.failed_centerline_source_index,
    )
  ####

  boundary_states = tuple(boundary_result.boundary_states)
  boundary_points = tuple(boundary_result.boundary_points_m)
  centerline_sources: list[CharacteristicState] = []
  for index, source in enumerate(boundary_states):
    reflected = centerline_characteristic_point(
      source,
      CharacteristicFamily.MINUS,
      position_tolerance_m=position_tolerance,
      invariant_tolerance=invariant_tolerance,
    )
    if not reflected.converged or reflected.state is None:
      return _empty_audit(
        MocReflectedCrossPairLatticeStatus.CENTERLINE_REFLECTION_FAILURE,
        lattice.sample_count,
        path_subdivision_count,
        f'centerline source {index} failed during path setup: {reflected.message}',
        failed_centerline_source_index=index,
      )
    ####
    centerline_sources.append(reflected.state)
  ####

  nodes = {
    (node.centerline_source_index, node.boundary_source_index): node
    for node in lattice.nodes
  }
  node_domain_classifications = {
    key: classify_reflected_boundary_domain_point(
      node.point_m,
      boundary_points,
      position_tolerance_m=position_tolerance,
    )
    for key, node in nodes.items()
  }
  domain_supported_node_count = sum(
    classification.within_domain
    for classification in node_domain_classifications.values()
  )
  source_count = lattice.sample_count
  tested_path_count = source_count * (source_count - 1)
  supported_path_count = 0
  nonforward_path_count = 0
  invalid_path_count = 0
  paths: dict[tuple[int, int], _IntegratedPlusPath] = {}
  domain_supported_path_count = 0
  closure_errors: list[float] = []
  for centerline_index, plus_source in enumerate(centerline_sources):
    for boundary_index in range(source_count - 1):
      start = nodes.get((centerline_index, boundary_index))
      end = nodes.get((centerline_index, boundary_index + 1))
      if start is None or end is None:
        continue
      ####
      supported_path_count += 1
      if end.point_m[0] <= start.point_m[0] + position_tolerance:
        nonforward_path_count += 1
        continue
      ####
      path = _integrate_plus_path(
        start,
        end,
        plus_source,
        boundary_states[boundary_index],
        boundary_states[boundary_index + 1],
        path_subdivision_count,
      )
      if path is None:
        invalid_path_count += 1
        continue
      ####
      paths[(centerline_index, boundary_index)] = path
      if all(
        classify_reflected_boundary_domain_point(
          point,
          boundary_points,
          position_tolerance_m=position_tolerance,
        ).within_domain
        for point in path.points
      ):
        domain_supported_path_count += 1
      ####
      closure_errors.append(abs(path.points[-1][1] - end.point_m[1]))
    ####
  ####

  crossing_pair_count = 0
  crossings: list[MocReflectedCharacteristicPathCrossing] = []
  for centerline_index in range(source_count - 1):
    for boundary_index in range(source_count - 1):
      first = paths.get((centerline_index, boundary_index))
      second = paths.get((centerline_index + 1, boundary_index))
      if first is None or second is None:
        continue
      ####
      if min(first.points[-1][0], second.points[-1][0]) <= max(
        first.points[0][0], second.points[0][0]
      ) + position_tolerance:
        continue
      ####
      crossing_pair_count += 1
      crossings.extend(
        _crossing_from_paths(
          first,
          second,
          centerline_index,
          boundary_index,
          position_tolerance_m=position_tolerance,
          boundary_points_m=boundary_points,
        )
      )
    ####
  ####

  closure_errors.sort()
  if closure_errors:
    median_error = closure_errors[len(closure_errors) // 2]
    p95_error = closure_errors[min(len(closure_errors) - 1, ceil(0.95 * len(closure_errors)) - 1)]
    maximum_error = closure_errors[-1]
  else:
    median_error = p95_error = maximum_error = None
  ####
  chord_crossing_cells = {
    event.cell_source_indices
    for event in lattice.intersections
    if event.family is CharacteristicFamily.PLUS
  }
  integrated_crossing_cells = {event.source_cell_indices for event in crossings}
  in_domain_crossing_count = sum(event.within_boundary_domain for event in crossings)
  return MocReflectedCharacteristicPathAudit(
    status=MocReflectedCharacteristicPathStatus.AUDITED,
    source_lattice_status=lattice.status,
    sample_count=source_count,
    path_subdivision_count=path_subdivision_count,
    tested_path_count=tested_path_count,
    endpoint_supported_path_count=supported_path_count,
    integrated_path_count=len(paths),
    unsupported_path_count=tested_path_count - supported_path_count,
    nonforward_path_count=nonforward_path_count,
    invalid_path_count=invalid_path_count,
    crossing_pair_count=crossing_pair_count,
    chord_plus_crossing_count=len(chord_crossing_cells),
    matched_chord_crossing_count=len(chord_crossing_cells & integrated_crossing_cells),
    median_endpoint_closure_error_m=median_error,
    p95_endpoint_closure_error_m=p95_error,
    maximum_endpoint_closure_error_m=maximum_error,
    node_component_count=lattice.node_component_count,
    cell_component_count=lattice.cell_component_count,
    lattice_node_count=len(nodes),
    domain_supported_node_count=domain_supported_node_count,
    out_of_domain_node_count=len(nodes) - domain_supported_node_count,
    domain_supported_path_count=domain_supported_path_count,
    out_of_domain_path_count=len(paths) - domain_supported_path_count,
    in_domain_crossing_count=in_domain_crossing_count,
    out_of_domain_crossing_count=len(crossings) - in_domain_crossing_count,
    crossings=tuple(crossings),
    failed_centerline_source_index=None,
    message=(
      'C+ paths integrated over linear-in-x K- interpolation between retained '
      'boundary sources; endpoint defects and crossings remain diagnostic.'
    ),
  )
####
