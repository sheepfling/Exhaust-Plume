"""Fresh-frame mixed-field direction for post-geometry research refreshes.

This operator rebuilds every state and boundary handoff from one exact
post-geometry closure. It does not remap a previous frame's offsets. A trial
is admitted only after independent replay and component-wise reconciliation
checks; all outcomes remain research-only and promotion-blocked.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import cos, isfinite, sin, sqrt

from exhaust_plume.models.moc import CharacteristicFamily
from exhaust_plume.models.moc.global_coupled_downstream import (
  MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile,
  MocReflectedDomainGlobalCoupledDownstreamResult,
)
from exhaust_plume.models.moc.global_mixed_regime_normal_closure import (
  MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState,
  MocReflectedDomainGlobalMixedRegimeNormalClosureRequest,
  audit_reflected_domain_global_mixed_regime_normal_closure,
  solve_reflected_domain_global_mixed_regime_normal_closure,
)
from exhaust_plume.models.moc.global_mixed_regime_state_consumer import (
  MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
  build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame,
  consume_reflected_domain_global_mixed_regime_state,
)
from exhaust_plume.models.moc.global_mixed_regime_transonic_interface import (
  MocReflectedDomainGlobalMixedRegimeTransonicInterfaceRequest,
  audit_reflected_domain_global_mixed_regime_transonic_interface,
  solve_reflected_domain_global_mixed_regime_transonic_interface,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_characteristic_compatibility import (
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityRequest,
  audit_reflected_domain_global_mixed_regime_upstream_characteristic_compatibility,
  consume_reflected_domain_global_mixed_regime_upstream_characteristic_compatibility,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_characteristic_equation import (
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationRequest,
  audit_reflected_domain_global_mixed_regime_upstream_characteristic_equation,
  admit_reflected_domain_global_mixed_regime_upstream_characteristic_equation,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_characteristic_frame import (
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameRequest,
  build_reflected_domain_global_mixed_regime_upstream_characteristic_frame,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_state_equation import (
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit,
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationRequest,
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
  audit_reflected_domain_global_mixed_regime_upstream_state_equation,
  solve_reflected_domain_global_mixed_regime_upstream_state_equation,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.models.moc.physical_cell import (
  MocPhysicalPostShockFieldResult,
)
from exhaust_plume.models.moc.reflected_domain_mixed_regime import (
  build_reflected_domain_mixed_regime_boundary_request,
)
from exhaust_plume.validation.moc_global_mixed_regime_mixed_boundary_residual import (
  MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit,
  MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualRequest,
  MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
  assemble_reflected_domain_global_mixed_regime_mixed_boundary_residual,
  audit_reflected_domain_global_mixed_regime_mixed_boundary_residual,
)
from exhaust_plume.validation.moc_global_mixed_regime_mixed_characteristic_boundary import (
  MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit,
  MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryRequest,
  MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
  audit_reflected_domain_global_mixed_regime_mixed_characteristic_boundary,
  consume_reflected_domain_global_mixed_regime_mixed_characteristic_boundary,
)
from exhaust_plume.validation.moc_global_mixed_regime_mixed_field_direction import (
  MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit,
  MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest,
  MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult,
  audit_reflected_domain_global_mixed_regime_mixed_field_direction,
  run_reflected_domain_global_mixed_regime_mixed_field_direction,
)
from exhaust_plume.validation.moc_global_mixed_regime_mixed_field_reconciliation import (
  MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit,
  MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest,
  MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult,
  assemble_reflected_domain_global_mixed_regime_mixed_field_reconciliation,
  audit_reflected_domain_global_mixed_regime_mixed_field_reconciliation,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_POST_GEOMETRY_REFRESH_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAudit',
  'MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTrace',
  'build_reflected_domain_global_mixed_regime_exact_field_boundary_trace',
  'measure_reflected_domain_global_mixed_regime_exact_field_boundary_trace',
  'MocReflectedDomainGlobalMixedRegimePostGeometryRefreshStatus',
  'MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult',
  'MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidate',
  'MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidateStatus',
  'build_reflected_domain_global_mixed_regime_post_geometry_refresh',
  'audit_reflected_domain_global_mixed_regime_post_geometry_refresh_candidate',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_POST_GEOMETRY_REFRESH_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-post-geometry-refresh-v1'
)


class MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAuditStatus(
  str,
  Enum,
):
  """Independent replay outcome for a freshly sampled physical-field trace."""

  VERIFIED = 'verified-exact-physical-field-boundary-trace'
  RESULT_FAILURE = 'exact-physical-field-boundary-trace-audit-failure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAudit:
  """Replay closure lineage, mesh frame, geometry, and conservative samples."""

  status: MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAuditStatus
  closure_fingerprint_verified: bool
  physical_field_identity_verified: bool
  mesh_frame_verified: bool
  boundary_geometry_verified: bool
  state_sampling_verified: bool
  maximum_boundary_ordinate_residual_m: float | None
  maximum_conservative_state_relative_residual: float | None
  position_tolerance_m: float
  state_tolerance: float
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAuditStatus,
    ):
      raise TypeError('status must be a typed exact-field trace audit status')
    ####
    for name in (
      'closure_fingerprint_verified',
      'physical_field_identity_verified',
      'mesh_frame_verified',
      'boundary_geometry_verified',
      'state_sampling_verified',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    for name in (
      'maximum_boundary_ordinate_residual_m',
      'maximum_conservative_state_relative_residual',
      'position_tolerance_m',
      'state_tolerance',
    ):
      value = getattr(self, name)
      if value is None and name.startswith('maximum_'):
        continue
      ####
      numeric = float(value)
      if not isfinite(numeric) or numeric < 0.0:
        raise ValueError(f'{name} must be finite and nonnegative')
      ####
      object.__setattr__(self, name, numeric)
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status is MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAuditStatus.VERIFIED
      and self.closure_fingerprint_verified
      and self.physical_field_identity_verified
      and self.mesh_frame_verified
      and self.boundary_geometry_verified
      and self.state_sampling_verified
      and self.maximum_boundary_ordinate_residual_m is not None
      and self.maximum_boundary_ordinate_residual_m <= self.position_tolerance_m
      and self.maximum_conservative_state_relative_residual is not None
      and self.maximum_conservative_state_relative_residual <= self.state_tolerance
    )
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'closure_fingerprint_verified': self.closure_fingerprint_verified,
      'physical_field_identity_verified': self.physical_field_identity_verified,
      'mesh_frame_verified': self.mesh_frame_verified,
      'boundary_geometry_verified': self.boundary_geometry_verified,
      'state_sampling_verified': self.state_sampling_verified,
      'maximum_boundary_ordinate_residual_m': (
        self.maximum_boundary_ordinate_residual_m
      ),
      'maximum_conservative_state_relative_residual': (
        self.maximum_conservative_state_relative_residual
      ),
      'position_tolerance_m': self.position_tolerance_m,
      'state_tolerance': self.state_tolerance,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTrace:
  """Fresh boundary states sampled from one exact retained global field.

  Geometry is sampled from the field's retained ambient-boundary polyline.
  Conservative states are sampled at the requested coupled cell centers via
  the physical field's bounded in-cell state and total-pressure samplers. No
  prior trace is shifted or interpolated, and no source-domain extrapolation
  is permitted.
  """

  source_closure_fingerprint: str
  source_field: MocPhysicalPostShockFieldResult
  geometry_profile: MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile
  cell_center_x_stations_m: tuple[float, ...]
  sample_points_m: tuple[tuple[float, float], ...]
  conservative_state_profile: tuple[tuple[float, float, float, float], ...]
  reference_total_temperature_K: float
  gas_constant_J_kgK: float = 287.05
  source: str = 'research-global-physical-field-exact-boundary-trace-v1'
  independent_measurement: (
    MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAudit | None
  ) = None

  def __post_init__(self) -> None:
    fingerprint = str(self.source_closure_fingerprint)
    if not fingerprint:
      raise ValueError('source_closure_fingerprint must be non-empty')
    ####
    if not isinstance(self.source_field, MocPhysicalPostShockFieldResult):
      raise TypeError('source_field must be a MocPhysicalPostShockFieldResult')
    ####
    if not isinstance(
      self.geometry_profile,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile,
    ):
      raise TypeError('geometry_profile must be a typed boundary geometry profile')
    ####
    stations = tuple(float(value) for value in self.cell_center_x_stations_m)
    points = tuple((float(point[0]), float(point[1])) for point in self.sample_points_m)
    states = tuple(
      tuple(float(value) for value in state)
      for state in self.conservative_state_profile
    )
    if not stations or len(stations) != len(points) or len(points) != len(states):
      raise ValueError('trace stations, points, and state rows must align')
    ####
    if any(not isfinite(value) for value in (*stations, *(v for p in points for v in p))):
      raise ValueError('trace coordinates must be finite')
    ####
    if any(second <= first for first, second in zip(stations, stations[1:])):
      raise ValueError('cell-center stations must be strictly downstream ordered')
    ####
    if any(
      len(state) != 4
      or any(not isfinite(value) for value in state)
      or state[0] <= 0.0
      or state[3] <= 0.0
      for state in states
    ):
      raise ValueError('conservative state rows must be finite and admissible')
    ####
    if any(
      abs(point[0] - station) > 1.0e-10 * max(abs(station), 1.0)
      for station, point in zip(stations, points, strict=True)
    ):
      raise ValueError('sample-point abscissae must match cell-center stations')
    ####
    temperature = float(self.reference_total_temperature_K)
    gas_constant = float(self.gas_constant_J_kgK)
    if not isfinite(temperature) or temperature <= 0.0:
      raise ValueError('reference_total_temperature_K must be positive')
    ####
    if not isfinite(gas_constant) or gas_constant <= 0.0:
      raise ValueError('gas_constant_J_kgK must be positive')
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    if self.independent_measurement is not None and not isinstance(
      self.independent_measurement,
      MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAudit,
    ):
      raise TypeError('independent_measurement must be a typed trace audit')
    ####
    object.__setattr__(self, 'source_closure_fingerprint', fingerprint)
    object.__setattr__(self, 'cell_center_x_stations_m', stations)
    object.__setattr__(self, 'sample_points_m', points)
    object.__setattr__(self, 'conservative_state_profile', states)
    object.__setattr__(self, 'reference_total_temperature_K', temperature)
    object.__setattr__(self, 'gas_constant_J_kgK', gas_constant)
    object.__setattr__(self, 'source', source)
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.independent_measurement is not None
      and self.independent_measurement.converged
    )
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'research-global-physical-field-exact-boundary-trace-v1',
      'source': self.source,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'source_field_status': self.source_field.status.value,
      'cell_center_x_stations_m': self.cell_center_x_stations_m,
      'sample_points_m': self.sample_points_m,
      'conservative_state_profile': self.conservative_state_profile,
      'geometry_profile': self.geometry_profile.as_report(),
      'independent_measurement': (
        None
        if self.independent_measurement is None
        else self.independent_measurement.as_report()
      ),
      'converged': self.converged,
      'production_claim_allowed': False,
    }
  ####
####


def _exact_ambient_boundary_y_at_x(
  field: MocPhysicalPostShockFieldResult,
  x_m: float,
  *,
  position_tolerance_m: float,
) -> float | None:
  """Sample a retained ambient-boundary segment without endpoint extension."""

  points = field.ambient_boundary.points_m
  if len(points) < 2 or any(
    second[0] <= first[0]
    for first, second in zip(points, points[1:])
  ):
    return None
  ####
  if x_m < points[0][0] - position_tolerance_m or x_m > points[-1][0] + position_tolerance_m:
    return None
  ####
  for first, second in zip(points, points[1:]):
    if abs(x_m - first[0]) <= position_tolerance_m:
      return float(first[1])
    ####
    if x_m <= second[0] + position_tolerance_m:
      span = second[0] - first[0]
      if span <= 0.0:
        return None
      ####
      fraction = min(max((x_m - first[0]) / span, 0.0), 1.0)
      return float(first[1] + fraction * (second[1] - first[1]))
    ####
  ####
  if abs(x_m - points[-1][0]) <= position_tolerance_m:
    return float(points[-1][1])
  ####
  return None
####


def _conservative_exact_field_sample(
  state: object,
  total_pressure_Pa: float,
  total_temperature_K: float,
  gas_constant_J_kgK: float,
) -> tuple[float, float, float, float]:
  gamma = float(getattr(state, 'gamma'))
  mach = float(getattr(state, 'mach'))
  angle = float(getattr(state, 'theta_rad'))
  factor = 1.0 + 0.5 * (gamma - 1.0) * mach * mach
  static_pressure = total_pressure_Pa / factor ** (gamma / (gamma - 1.0))
  static_temperature = total_temperature_K / factor
  density = static_pressure / (gas_constant_J_kgK * static_temperature)
  speed = mach * sqrt(gamma * gas_constant_J_kgK * static_temperature)
  velocity_u = speed * cos(angle)
  velocity_v = speed * sin(angle)
  energy = static_pressure / (gamma - 1.0) + 0.5 * density * speed * speed
  row = (density, density * velocity_u, density * velocity_v, energy)
  if any(not isfinite(value) for value in row) or density <= 0.0 or energy <= 0.0:
    raise ValueError('physical-field sample did not produce an admissible state')
  ####
  return row
####


def measure_reflected_domain_global_mixed_regime_exact_field_boundary_trace(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  trace: MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTrace,
  *,
  expected_boundary_node_x_stations_m: tuple[float, ...],
  expected_cell_center_x_stations_m: tuple[float, ...],
  expected_lower_ordinate_m: float,
  position_tolerance_m: float = 1.0e-9,
  state_tolerance: float = 1.0e-10,
) -> MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAudit:
  """Independently replay a fresh mesh-frame state/geometry handoff."""

  status = MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAuditStatus
  position_tolerance = float(position_tolerance_m)
  state_tolerance_value = float(state_tolerance)
  if position_tolerance <= 0.0 or state_tolerance_value <= 0.0:
    raise ValueError('trace audit tolerances must be positive')
  ####
  nodes = tuple(float(value) for value in expected_boundary_node_x_stations_m)
  centers = tuple(float(value) for value in expected_cell_center_x_stations_m)
  lower = float(expected_lower_ordinate_m)
  closure_fingerprint_verified = False
  physical_field_identity_verified = False
  mesh_frame_verified = False
  boundary_geometry_verified = False
  state_sampling_verified = False
  maximum_y_residual: float | None = None
  maximum_state_residual: float | None = None
  messages: list[str] = []
  try:
    closure_fingerprint_verified = bool(
      closure.converged
      and closure.physical_closure_verified
      and trace.source_closure_fingerprint
      == moc_reflected_domain_global_physical_closure_fingerprint(closure)
      and trace.geometry_profile.source_closure_fingerprint
      == trace.source_closure_fingerprint
    )
    global_euler = closure.global_euler
    physical = None if global_euler is None else global_euler.physical_field
    exact_field = None if physical is None else physical.field
    physical_field_identity_verified = bool(
      physical is not None
      and physical.physical_field_verified
      and exact_field is trace.source_field
      and trace.source_field.physical_closure_verified
      and trace.source_field.state_sampling_available
    )
    mesh_scale = max(1.0, *(abs(value) for value in (*nodes, *centers)))
    mesh_tolerance = max(position_tolerance, 1.0e-10 * mesh_scale)
    mesh_frame_verified = bool(
      len(nodes) == len(centers) + 1
      and len(nodes) == len(trace.geometry_profile.x_stations_m)
      and len(centers) == len(trace.cell_center_x_stations_m)
      and abs(trace.geometry_profile.lower_ordinate_m - lower) <= mesh_tolerance
      and all(
        abs(actual - expected) <= mesh_tolerance
        for actual, expected in zip(
          trace.geometry_profile.x_stations_m,
          nodes,
          strict=True,
        )
      )
      and all(
        abs(actual - expected) <= mesh_tolerance
        for actual, expected in zip(
          trace.cell_center_x_stations_m,
          centers,
          strict=True,
        )
      )
      and all(
        abs(center - 0.5 * (first + second)) <= mesh_tolerance
        for first, second, center in zip(nodes, nodes[1:], centers)
      )
    )
    if not closure_fingerprint_verified:
      messages.append('closure or geometry-profile fingerprint mismatch')
    ####
    if not physical_field_identity_verified:
      messages.append('trace does not retain the exact verified physical field')
    ####
    if not mesh_frame_verified:
      messages.append('trace does not match the declared coupled node/center frame')
    ####
    if physical_field_identity_verified and mesh_frame_verified:
      expected_y = tuple(
        _exact_ambient_boundary_y_at_x(
          trace.source_field,
          station,
          position_tolerance_m=position_tolerance,
        )
        for station in nodes
      )
      sample_y = tuple(
        _exact_ambient_boundary_y_at_x(
          trace.source_field,
          station,
          position_tolerance_m=position_tolerance,
        )
        for station in centers
      )
      if any(value is None for value in (*expected_y, *sample_y)):
        messages.append('physical field ambient boundary does not cover the requested mesh')
      else:
        max_y = max(
          (
            abs(float(actual) - float(expected))
            for actual, expected in zip(
              trace.geometry_profile.boundary_y_m,
              expected_y,
              strict=True,
            )
          ),
          default=0.0,
        )
        maximum_y_residual = max_y
        point_residual = max(
          (
            abs(point[1] - float(expected))
            for point, expected in zip(
              trace.sample_points_m,
              sample_y,
              strict=True,
            )
          ),
          default=0.0,
        )
        maximum_y_residual = max(max_y, point_residual)
        boundary_geometry_verified = maximum_y_residual <= position_tolerance
        if not boundary_geometry_verified:
          messages.append('sampled geometry differs from the retained ambient boundary')
        ####
        residuals: list[float] = []
        for point, actual_state in zip(
          trace.sample_points_m,
          trace.conservative_state_profile,
          strict=True,
        ):
          characteristic = trace.source_field.state_at(
            point,
            position_tolerance_m=position_tolerance,
          )
          total_pressure = trace.source_field.total_pressure_at(
            point,
            position_tolerance_m=position_tolerance,
          )
          if characteristic is None or total_pressure is None:
            messages.append(f'physical field did not sample trace point {point!r}')
            residuals = []
            break
          ####
          expected_state = _conservative_exact_field_sample(
            characteristic,
            float(total_pressure),
            trace.reference_total_temperature_K,
            trace.gas_constant_J_kgK,
          )
          residuals.extend(
            abs(actual - expected) / max(abs(actual), abs(expected), 1.0)
            for actual, expected in zip(actual_state, expected_state, strict=True)
          )
        ####
        if residuals:
          maximum_state_residual = max(residuals)
          state_sampling_verified = maximum_state_residual <= state_tolerance_value
          if not state_sampling_verified:
            messages.append('conservative samples do not replay from the retained field')
          ####
        ####
      ####
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError, IndexError) as error:
    messages.append(f'independent trace replay failed: {error}')
  ####
  verified = bool(
    closure_fingerprint_verified
    and physical_field_identity_verified
    and mesh_frame_verified
    and boundary_geometry_verified
    and state_sampling_verified
  )
  return MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTraceAudit(
    status=status.VERIFIED if verified else status.RESULT_FAILURE,
    closure_fingerprint_verified=closure_fingerprint_verified,
    physical_field_identity_verified=physical_field_identity_verified,
    mesh_frame_verified=mesh_frame_verified,
    boundary_geometry_verified=boundary_geometry_verified,
    state_sampling_verified=state_sampling_verified,
    maximum_boundary_ordinate_residual_m=maximum_y_residual,
    maximum_conservative_state_relative_residual=maximum_state_residual,
    position_tolerance_m=position_tolerance,
    state_tolerance=state_tolerance_value,
    message=(
      'exact physical-field state and ambient-boundary samples replay on the '
      'declared coupled mesh frame'
      if verified
      else '; '.join(messages) or 'exact physical-field boundary trace did not replay'
    ),
  )
####


def build_reflected_domain_global_mixed_regime_exact_field_boundary_trace(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  boundary_node_x_stations_m: tuple[float, ...],
  cell_center_x_stations_m: tuple[float, ...],
  lower_ordinate_m: float,
  reference_total_temperature_K: float,
  gas_constant_J_kgK: float = 287.05,
  position_tolerance_m: float = 1.0e-9,
  state_tolerance: float = 1.0e-10,
) -> MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTrace:
  """Sample fresh free-boundary states/geometry on the exact coupled frame.

  The ordinate is taken from the piecewise-linear retained ambient boundary;
  state and total pressure are queried through the bounded closed-cell MOC
  sampler at each declared cell center. Any uncovered point is an error, with
  no use of a previous-frame trace and no endpoint extrapolation.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    raise TypeError('closure must be a MocReflectedDomainGlobalPhysicalClosureResult')
  ####
  if not closure.converged or not closure.physical_closure_verified:
    raise ValueError('exact-field boundary trace requires a verified closure')
  ####
  if closure.global_euler is None or closure.global_euler.physical_field is None:
    raise ValueError('closure retained no exact physical field')
  ####
  field = closure.global_euler.physical_field.field
  if (
    not closure.global_euler.physical_field.physical_field_verified
    or field is None
    or not field.physical_closure_verified
    or not field.state_sampling_available
  ):
    raise ValueError('closure physical field is not available for exact sampling')
  ####
  nodes = tuple(float(value) for value in boundary_node_x_stations_m)
  centers = tuple(float(value) for value in cell_center_x_stations_m)
  lower = float(lower_ordinate_m)
  temperature = float(reference_total_temperature_K)
  gas_constant = float(gas_constant_J_kgK)
  position_tolerance = float(position_tolerance_m)
  state_tolerance_value = float(state_tolerance)
  if len(nodes) != len(centers) + 1 or len(centers) < 1:
    raise ValueError('coupled nodes and cell centers must form one non-empty mesh')
  ####
  if any(not isfinite(value) for value in (*nodes, *centers, lower)):
    raise ValueError('coupled mesh coordinates must be finite')
  ####
  if any(second <= first for first, second in zip(nodes, nodes[1:])):
    raise ValueError('coupled boundary nodes must be strictly ordered')
  ####
  mesh_tolerance = max(position_tolerance, 1.0e-10 * max(1.0, *(abs(v) for v in nodes)))
  if any(
    abs(center - 0.5 * (first + second)) > mesh_tolerance
    for first, second, center in zip(nodes, nodes[1:], centers)
  ):
    raise ValueError('cell centers must be exact midpoints of the coupled nodes')
  ####
  if temperature <= 0.0 or gas_constant <= 0.0:
    raise ValueError('reference temperature and gas constant must be positive')
  ####
  if position_tolerance <= 0.0 or state_tolerance_value <= 0.0:
    raise ValueError('trace tolerances must be positive')
  ####
  node_y = tuple(
    _exact_ambient_boundary_y_at_x(
      field,
      station,
      position_tolerance_m=position_tolerance,
    )
    for station in nodes
  )
  center_y = tuple(
    _exact_ambient_boundary_y_at_x(
      field,
      station,
      position_tolerance_m=position_tolerance,
    )
    for station in centers
  )
  if any(value is None for value in (*node_y, *center_y)):
    raise ValueError('exact physical field does not cover the requested mesh boundary')
  ####
  sample_points = tuple(
    (station, float(ordinate))
    for station, ordinate in zip(centers, center_y, strict=True)
  )
  states: list[tuple[float, float, float, float]] = []
  for point in sample_points:
    characteristic = field.state_at(
      point,
      position_tolerance_m=position_tolerance,
    )
    total_pressure = field.total_pressure_at(
      point,
      position_tolerance_m=position_tolerance,
    )
    if characteristic is None or total_pressure is None:
      raise ValueError(
        f'exact physical field does not cover boundary cell center {point!r}'
      )
    ####
    states.append(
      _conservative_exact_field_sample(
        characteristic,
        float(total_pressure),
        temperature,
        gas_constant,
      )
    )
  ####
  fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(closure)
  geometry = MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile(
    source_closure_fingerprint=fingerprint,
    x_stations_m=nodes,
    boundary_y_m=tuple(float(value) for value in node_y),
    lower_ordinate_m=lower,
    source='research-exact-global-physical-field-ambient-boundary-v1',
    coordinate_tolerance_m=position_tolerance,
    coverage_verified=True,
  )
  provisional = MocReflectedDomainGlobalMixedRegimeExactFieldBoundaryTrace(
    source_closure_fingerprint=fingerprint,
    source_field=field,
    geometry_profile=geometry,
    cell_center_x_stations_m=centers,
    sample_points_m=sample_points,
    conservative_state_profile=tuple(states),
    reference_total_temperature_K=temperature,
    gas_constant_J_kgK=gas_constant,
  )
  audit = measure_reflected_domain_global_mixed_regime_exact_field_boundary_trace(
    closure,
    provisional,
    expected_boundary_node_x_stations_m=nodes,
    expected_cell_center_x_stations_m=centers,
    expected_lower_ordinate_m=lower,
    position_tolerance_m=position_tolerance,
    state_tolerance=state_tolerance_value,
  )
  if not audit.converged:
    raise ValueError(f'exact physical-field boundary trace failed replay: {audit.message}')
  ####
  return replace(provisional, independent_measurement=audit)
####


class MocReflectedDomainGlobalMixedRegimePostGeometryRefreshStatus(str, Enum):
  """Typed outcomes of a fresh-frame direction build."""

  VERIFIED_RESEARCH_POST_GEOMETRY_DIRECTION = (
    'verified-research-post-geometry-mixed-field-direction'
  )
  INVALID_INPUT = 'invalid_input'
  LINEAGE_FAILURE = 'post-geometry-refresh-lineage-failure'
  HANDOFF_FAILURE = 'post-geometry-refresh-handoff-failure'
  FRAME_FAILURE = 'post-geometry-refresh-frame-failure'
  DIRECTION_FAILURE = 'post-geometry-refresh-direction-failure'
####


class MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidateStatus(
  str,
  Enum,
):
  """Typed outcomes of one downstream candidate admission."""

  ADMITTED_RESEARCH_CANDIDATE = 'admitted-research-post-geometry-candidate'
  COMPLETED_RESEARCH_CANDIDATE_WITH_OPEN_CHANNELS = (
    'completed-research-post-geometry-candidate-with-open-channels'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'post-geometry-candidate-replay-failure'
  RESIDUAL_ADMISSION_FAILURE = 'post-geometry-candidate-residual-admission-failure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult:
  """Direction and exact baseline evidence for one selected closure frame."""

  status: MocReflectedDomainGlobalMixedRegimePostGeometryRefreshStatus
  closure: MocReflectedDomainGlobalPhysicalClosureResult
  baseline_downstream: MocReflectedDomainGlobalCoupledDownstreamResult
  baseline_consumer: MocReflectedDomainGlobalMixedRegimeStateConsumerResult | None = None
  upstream_state_equation: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult | None = None
  upstream_state_equation_audit: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit | None = None
  mixed_characteristic_boundary: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult | None = None
  mixed_characteristic_boundary_audit: MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit | None = None
  mixed_boundary_residual: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult | None = None
  mixed_boundary_residual_audit: MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit | None = None
  reconciliation: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult | None = None
  reconciliation_audit: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit | None = None
  direction: MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult | None = None
  direction_audit: MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit | None = None
  boundary_geometry_profile: MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile | None = None
  conservative_profile: tuple[tuple[float, float, float, float], ...] = ()
  profile_points_m: tuple[tuple[float, float], ...] = ()
  exact_frame_verified: bool = False
  message: str = ''
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocReflectedDomainGlobalMixedRegimePostGeometryRefreshStatus):
      raise TypeError('status must be a typed post-geometry refresh status')
    ####
    if not isinstance(self.closure, MocReflectedDomainGlobalPhysicalClosureResult):
      raise TypeError('closure must be a typed physical closure')
    ####
    if not isinstance(self.baseline_downstream, MocReflectedDomainGlobalCoupledDownstreamResult):
      raise TypeError('baseline_downstream must be a typed downstream result')
    ####
    for name, expected in (
      ('baseline_consumer', MocReflectedDomainGlobalMixedRegimeStateConsumerResult),
      ('upstream_state_equation', MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult),
      ('upstream_state_equation_audit', MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit),
      ('mixed_characteristic_boundary', MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult),
      ('mixed_characteristic_boundary_audit', MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit),
      ('mixed_boundary_residual', MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult),
      ('mixed_boundary_residual_audit', MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit),
      ('reconciliation', MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult),
      ('reconciliation_audit', MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit),
      ('direction', MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionResult),
      ('direction_audit', MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionAudit),
      ('boundary_geometry_profile', MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed validation evidence')
      ####
    ####
    profile = tuple(tuple(float(value) for value in row) for row in self.conservative_profile)
    points = tuple(tuple(float(value) for value in point) for point in self.profile_points_m)
    if any(len(row) != 4 or any(not isfinite(value) for value in row) for row in profile):
      raise ValueError('conservative_profile must contain finite four-state rows')
    ####
    if any(len(point) != 2 or any(not isfinite(value) for value in point) for point in points):
      raise ValueError('profile_points_m must contain finite 2-D points')
    ####
    if len(profile) != len(points):
      raise ValueError('profile and point frames must have equal lengths')
    ####
    object.__setattr__(self, 'conservative_profile', profile)
    object.__setattr__(self, 'profile_points_m', points)
    object.__setattr__(self, 'message', str(self.message))
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('post-geometry direction evidence must remain research-only')
    ####
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status is MocReflectedDomainGlobalMixedRegimePostGeometryRefreshStatus.VERIFIED_RESEARCH_POST_GEOMETRY_DIRECTION
      and self.exact_frame_verified
      and self.baseline_consumer is not None
      and self.baseline_consumer.consumed_local_research_state
      and self.upstream_state_equation is not None
      and self.upstream_state_equation.research_state_equation_consumed
      and self.upstream_state_equation_audit is not None
      and self.upstream_state_equation_audit.converged
      and self.mixed_boundary_residual is not None
      and self.mixed_boundary_residual.converged
      and self.mixed_boundary_residual_audit is not None
      and self.mixed_boundary_residual_audit.converged
      and self.reconciliation is not None
      and self.reconciliation_audit is not None
      and self.reconciliation_audit.converged
      and self.direction is not None
      and self.direction.converged
      and self.direction_audit is not None
      and self.direction_audit.converged
    )
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_POST_GEOMETRY_REFRESH_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'closure_fingerprint': moc_reflected_domain_global_physical_closure_fingerprint(self.closure),
      'baseline_consumer_verified': bool(self.baseline_consumer and self.baseline_consumer.consumed_local_research_state),
      'exact_frame_verified': self.exact_frame_verified,
      'upstream_state_equation_audit_verified': bool(self.upstream_state_equation_audit and self.upstream_state_equation_audit.converged),
      'mixed_boundary_residual_audit_verified': bool(self.mixed_boundary_residual_audit and self.mixed_boundary_residual_audit.converged),
      'reconciliation_audit_verified': bool(self.reconciliation_audit and self.reconciliation_audit.converged),
      'direction_audit_verified': bool(self.direction_audit and self.direction_audit.converged),
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidate:
  """Independent replay and residual admission for a proposed field profile."""

  status: MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidateStatus
  refresh: MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult
  downstream: MocReflectedDomainGlobalCoupledDownstreamResult
  consumer: MocReflectedDomainGlobalMixedRegimeStateConsumerResult | None = None
  upstream_state_equation: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult | None = None
  upstream_state_equation_audit: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit | None = None
  reconciliation: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationResult | None = None
  reconciliation_audit: MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationAudit | None = None
  exact_frame_verified: bool = False
  maximum_frame_delta_m: float | None = None
  componentwise_non_worsening: bool = False
  strict_descent: bool = False
  boundary_channels_unchanged: bool = False
  boundary_operator_match_verified: bool = False
  boundary_operator_mismatch_names: tuple[str, ...] = ()
  channel_names: tuple[str, ...] = ()
  residual_deltas: tuple[float, ...] = ()
  worsening_channel_names: tuple[str, ...] = ()
  message: str = ''
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidateStatus):
      raise TypeError('status must be a typed candidate status')
    ####
    if not isinstance(self.refresh, MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult):
      raise TypeError('refresh must be typed fresh-frame evidence')
    ####
    if not isinstance(self.downstream, MocReflectedDomainGlobalCoupledDownstreamResult):
      raise TypeError('downstream must be a typed candidate result')
    ####
    for name in (
      'exact_frame_verified',
      'componentwise_non_worsening',
      'strict_descent',
      'boundary_channels_unchanged',
      'boundary_operator_match_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    object.__setattr__(self, 'channel_names', tuple(str(value) for value in self.channel_names))
    deltas = tuple(float(value) for value in self.residual_deltas)
    if any(not isfinite(value) for value in deltas):
      raise ValueError('residual_deltas must be finite')
    ####
    if self.channel_names and len(self.channel_names) != len(deltas):
      raise ValueError('channel_names and residual_deltas must have equal lengths')
    ####
    object.__setattr__(self, 'residual_deltas', deltas)
    object.__setattr__(self, 'worsening_channel_names', tuple(str(value) for value in self.worsening_channel_names))
    operator_mismatches = tuple(str(value) for value in self.boundary_operator_mismatch_names)
    if any(not value for value in operator_mismatches):
      raise ValueError('boundary_operator_mismatch_names must be non-empty strings')
    ####
    if self.boundary_operator_match_verified and operator_mismatches:
      raise ValueError('a verified boundary-operator match cannot retain mismatches')
    ####
    object.__setattr__(self, 'boundary_operator_mismatch_names', operator_mismatches)
    maximum_frame_delta = self.maximum_frame_delta_m
    if maximum_frame_delta is not None:
      maximum_frame_delta = float(maximum_frame_delta)
      if not isfinite(maximum_frame_delta) or maximum_frame_delta < 0.0:
        raise ValueError('maximum_frame_delta_m must be finite and nonnegative')
      ####
      object.__setattr__(self, 'maximum_frame_delta_m', maximum_frame_delta)
    ####
    object.__setattr__(self, 'message', str(self.message))
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('post-geometry candidates must remain research-only')
    ####
  ####

  @property
  def locally_verified(self) -> bool:
    return bool(
      self.status
      in (
        MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidateStatus.ADMITTED_RESEARCH_CANDIDATE,
        MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidateStatus.COMPLETED_RESEARCH_CANDIDATE_WITH_OPEN_CHANNELS,
      )
      and self.refresh.converged
      and self.downstream.converged
      and self.downstream.closure is self.refresh.closure
      and self.consumer is not None
      and self.consumer.consumed_local_research_state
      and self.upstream_state_equation is not None
      and self.upstream_state_equation.research_state_equation_consumed
      and self.upstream_state_equation_audit is not None
      and self.upstream_state_equation_audit.converged
      and self.reconciliation_audit is not None
      and self.reconciliation_audit.converged
      and self.exact_frame_verified
      and self.downstream.coupled_field is not None
      and self.downstream.coupled_field.free_boundary_conservative_state_profile_consumed
    )
  ####

  @property
  def admitted(self) -> bool:
    return bool(
      self.locally_verified
      and self.componentwise_non_worsening
      and self.strict_descent
      and self.boundary_channels_unchanged
      and self.boundary_operator_match_verified
    )
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'status': self.status.value,
      'locally_verified': self.locally_verified,
      'admitted': self.admitted,
      'exact_frame_verified': self.exact_frame_verified,
      'maximum_frame_delta_m': self.maximum_frame_delta_m,
      'componentwise_non_worsening': self.componentwise_non_worsening,
      'strict_descent': self.strict_descent,
      'boundary_channels_unchanged': self.boundary_channels_unchanged,
      'boundary_operator_match_verified': self.boundary_operator_match_verified,
      'boundary_operator_mismatch_names': self.boundary_operator_mismatch_names,
      'channel_names': self.channel_names,
      'residual_deltas': self.residual_deltas,
      'worsening_channel_names': self.worsening_channel_names,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def _equation_from_consumer(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  consumer: MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
  reference_total_temperature_K: float,
) -> tuple[
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit,
]:
  trace = consumer.trace
  if trace is None or not trace.samples:
    raise ValueError('state consumer retained no trace samples')
  ####
  equation = solve_reflected_domain_global_mixed_regime_upstream_state_equation(
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationRequest(
      closure=closure,
      target_points_m=tuple(sample.point_m for sample in trace.samples),
      target_conservative_state_profile=tuple(
        sample.conservative_state for sample in trace.samples
      ),
      target_entropy_proxy_profile=tuple(
        sample.entropy_proxy for sample in trace.samples
      ),
      target_gamma=trace.samples[0].gamma,
      reference_total_temperature_K=reference_total_temperature_K,
      max_pseudo_iterations=400,
    )
  )
  audit = audit_reflected_domain_global_mixed_regime_upstream_state_equation(equation)
  if not equation.research_state_equation_consumed or not audit.converged:
    raise ValueError(f'upstream state equation did not pass replay: {audit.message}')
  ####
  return equation, audit
####


def _mixed_boundary_for_exact_frame(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  equation: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
  reference_total_temperature_K: float,
) -> tuple[
  MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryResult,
  MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryAudit,
  MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualResult,
  MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualAudit,
]:
  boundary_request = build_reflected_domain_mixed_regime_boundary_request(closure)
  ambient_pressure = boundary_request.control_section.samples[-1].static_pressure_Pa
  frame = build_reflected_domain_global_mixed_regime_upstream_characteristic_frame(
    MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameRequest(
      upstream_state_equation=equation,
    )
  )
  normals = tuple((0.0, 1.0) for _ in frame.samples)
  trace = equation.request
  if trace is None:
    raise ValueError('state equation retained no exact request')
  ####
  target_trace = equation
  gamma = target_trace.request.target_gamma
  global_euler = closure.global_euler
  physical_field = None if global_euler is None else global_euler.physical_field
  field = None if physical_field is None else physical_field.field
  if field is None:
    raise ValueError('selected closure retained no physical shock-front field')
  ####
  upstream_states = field.upstream_shock_boundary_states
  total_pressures = field.upstream_shock_boundary_total_pressure_Pa
  if not upstream_states or len(upstream_states) != len(total_pressures):
    raise ValueError('physical shock-front states and pressures are not aligned')
  ####

  def physical_sample(sample: object, source_state: object, total_pressure: float):
    mach = float(source_state.mach)  # type: ignore[attr-defined]
    theta = float(source_state.theta_rad)  # type: ignore[attr-defined]
    stagnation = 1.0 + 0.5 * (gamma - 1.0) * mach * mach
    static_temperature = reference_total_temperature_K / stagnation
    pressure = total_pressure / stagnation ** (gamma / (gamma - 1.0))
    gas_constant = 287.05
    density = pressure / (gas_constant * static_temperature)
    sound_speed = sqrt(gamma * pressure / density)
    speed = mach * sound_speed
    velocity_u = speed * cos(theta)
    velocity_v = speed * sin(theta)
    entropy_proxy = pressure / density**gamma
    return replace(
      sample,
      conservative_state=(
        density,
        density * velocity_u,
        density * velocity_v,
        pressure / (gamma - 1.0)
        + 0.5 * density * (velocity_u * velocity_u + velocity_v * velocity_v),
      ),
      target_entropy_proxy=entropy_proxy,
      density_kg_m3=density,
      velocity_u_m_s=velocity_u,
      velocity_v_m_s=velocity_v,
      static_pressure_Pa=pressure,
      static_temperature_K=static_temperature,
      sound_speed_m_s=sound_speed,
      mach=mach,
      flow_angle_rad=theta,
      total_pressure_Pa=total_pressure,
      total_temperature_K=reference_total_temperature_K,
      entropy_proxy=entropy_proxy,
      entropy_log_residual=0.0,
      roundtrip_relative_residuals=(0.0, 0.0, 0.0, 0.0),
      characteristic_state=replace(
        source_state,
        x_m=sample.point_m[0],
        y_m=sample.point_m[1],
      ),
    )
  ####

  count = max(len(frame.samples) - 2, 1)
  supersonic_samples = tuple(
    physical_sample(
      sample,
      upstream_states[min(len(upstream_states) - 1, index * (len(upstream_states) - 1) // count)],
      total_pressures[min(len(total_pressures) - 1, index * (len(total_pressures) - 1) // count)],
    )
    for index, sample in enumerate(frame.samples[1:])
  )
  mixed_frame = replace(
    frame,
    samples=(frame.samples[0], *supersonic_samples),
    characteristic_state_profile_available=False,
  )
  interface = solve_reflected_domain_global_mixed_regime_transonic_interface(
    MocReflectedDomainGlobalMixedRegimeTransonicInterfaceRequest(
      characteristic_frame=mixed_frame,
      interface_normals_m=normals,
      ambient_pressure_Pa=ambient_pressure,
    )
  )
  interface_audit = audit_reflected_domain_global_mixed_regime_transonic_interface(interface)
  if not interface.converged or not interface_audit.converged:
    raise ValueError(f'transonic interface handoff failed replay: {interface_audit.message}')
  ####
  characteristic_handoff = admit_reflected_domain_global_mixed_regime_upstream_characteristic_equation(
    MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationRequest(
      transonic_interface=interface,
      transonic_interface_audit=interface_audit,
      require_normal_closure=False,
      incoming_normal_sign=1.0,
    )
  )
  characteristic_handoff_audit = audit_reflected_domain_global_mixed_regime_upstream_characteristic_equation(characteristic_handoff)
  if not characteristic_handoff.converged or not characteristic_handoff_audit.converged:
    raise ValueError('upstream characteristic handoff did not pass independent replay')
  ####
  compatibility = consume_reflected_domain_global_mixed_regime_upstream_characteristic_compatibility(
    MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityRequest(
      upstream_equation_handoff=characteristic_handoff,
    )
  )
  compatibility_audit = audit_reflected_domain_global_mixed_regime_upstream_characteristic_compatibility(compatibility)
  if not compatibility.converged or not compatibility_audit.converged:
    raise ValueError('upstream characteristic compatibility did not pass replay')
  ####
  ambient_profile = tuple(
    MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState(
      sample_index=sample.sample_index,
      point_m=sample.point_m,
      density_kg_m3=sample.density_kg_m3,
      velocity_u_m_s=sample.frame_sample.velocity_u_m_s,
      velocity_v_m_s=sample.frame_sample.velocity_v_m_s,
      static_pressure_Pa=sample.static_pressure_Pa,
      static_temperature_K=sample.frame_sample.static_temperature_K,
      gamma=gamma,
      specific_gas_constant_J_kg_K=(
        sample.static_pressure_Pa
        / (sample.density_kg_m3 * sample.frame_sample.static_temperature_K)
      ),
    )
    for sample in interface.flux_samples
  )
  normal_closure = solve_reflected_domain_global_mixed_regime_normal_closure(
    MocReflectedDomainGlobalMixedRegimeNormalClosureRequest(
      transonic_interface=interface,
      transonic_interface_audit=interface_audit,
      characteristic_compatibility=compatibility,
      characteristic_compatibility_audit=compatibility_audit,
      ambient_state_profile=ambient_profile,
    )
  )
  normal_audit = audit_reflected_domain_global_mixed_regime_normal_closure(normal_closure)
  if not normal_closure.converged or not normal_audit.converged:
    raise ValueError(f'normal closure handoff failed replay: {normal_audit.message}')
  ####
  boundary = consume_reflected_domain_global_mixed_regime_mixed_characteristic_boundary(
    MocReflectedDomainGlobalMixedRegimeMixedCharacteristicBoundaryRequest(
      transonic_interface=interface,
      transonic_interface_audit=interface_audit,
      characteristic_handoff=characteristic_handoff,
      characteristic_handoff_audit=characteristic_handoff_audit,
      normal_closure=normal_closure,
      normal_closure_audit=normal_audit,
      incoming_family=CharacteristicFamily.PLUS,
      outgoing_family=CharacteristicFamily.MINUS,
    )
  )
  boundary_audit = audit_reflected_domain_global_mixed_regime_mixed_characteristic_boundary(boundary)
  if not boundary.converged or not boundary_audit.converged:
    raise ValueError(f'mixed-characteristic boundary did not pass replay: {boundary_audit.message}')
  ####
  residual = assemble_reflected_domain_global_mixed_regime_mixed_boundary_residual(
    MocReflectedDomainGlobalMixedRegimeMixedBoundaryResidualRequest(
      target_boundary=boundary,
      target_boundary_audit=boundary_audit,
      candidate_interface=interface,
      candidate_interface_audit=interface_audit,
      candidate_normal_closure=normal_closure,
      candidate_normal_closure_audit=normal_audit,
    )
  )
  residual_audit = audit_reflected_domain_global_mixed_regime_mixed_boundary_residual(residual)
  if not residual.converged or not residual_audit.converged:
    raise ValueError(f'mixed-boundary residual did not pass replay: {residual_audit.message}')
  ####
  return boundary, boundary_audit, residual, residual_audit
####


def build_reflected_domain_global_mixed_regime_post_geometry_refresh(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  baseline_downstream: MocReflectedDomainGlobalCoupledDownstreamResult,
  *,
  reference_total_temperature_K: float,
  boundary_geometry_profile: (
    MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile | None
  ) = None,
  damping: float = 0.01,
  maximum_relative_state_offset: float = 1.0e-5,
  source: str = 'research-post-geometry-exact-frame-direction-v1',
) -> MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult:
  """Build and independently replay a direction on the exact selected frame."""

  status = MocReflectedDomainGlobalMixedRegimePostGeometryRefreshStatus
  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult) or not isinstance(
    baseline_downstream, MocReflectedDomainGlobalCoupledDownstreamResult
  ):
    raise TypeError('closure and baseline_downstream must be typed research results')
  ####
  temperature = float(reference_total_temperature_K)
  if not isfinite(temperature) or temperature <= 0.0:
    raise ValueError('reference_total_temperature_K must be finite and positive')
  ####
  if not closure.converged or not closure.physical_closure_verified:
    return MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult(
      status=status.LINEAGE_FAILURE,
      closure=closure,
      baseline_downstream=baseline_downstream,
      message='selected closure is not locally verified',
    )
  ####
  if (
    not baseline_downstream.converged
    or baseline_downstream.closure is not closure
    or not baseline_downstream.closure_lineage_verified
    or baseline_downstream.source_closure_fingerprint
    != moc_reflected_domain_global_physical_closure_fingerprint(closure)
  ):
    return MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult(
      status=status.LINEAGE_FAILURE,
      closure=closure,
      baseline_downstream=baseline_downstream,
      message='baseline downstream does not retain the exact selected closure',
    )
  ####
  consumer = consume_reflected_domain_global_mixed_regime_state(closure, baseline_downstream)
  if not consumer.consumed_local_research_state or consumer.closure is not closure:
    return MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult(
      status=status.LINEAGE_FAILURE,
      closure=closure,
      baseline_downstream=baseline_downstream,
      baseline_consumer=consumer,
      message=f'baseline trace failed independent state audit: {consumer.message}',
    )
  ####
  try:
    equation, equation_audit = _equation_from_consumer(closure, consumer, temperature)
    boundary, boundary_audit, residual, residual_audit = _mixed_boundary_for_exact_frame(
      closure,
      equation,
      temperature,
    )
    reconciliation = assemble_reflected_domain_global_mixed_regime_mixed_field_reconciliation(
      MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest(
        field=equation,
        field_audit=equation_audit,
        mixed_boundary_residual=residual,
        mixed_boundary_residual_audit=residual_audit,
      )
    )
    reconciliation_audit = audit_reflected_domain_global_mixed_regime_mixed_field_reconciliation(reconciliation)
    if not reconciliation.field_consumed or not reconciliation.mixed_boundary_residual_consumed or not reconciliation_audit.converged:
      raise ValueError(f'mixed-field reconciliation did not pass replay: {reconciliation_audit.message}')
    ####
    direction = run_reflected_domain_global_mixed_regime_mixed_field_direction(
      MocReflectedDomainGlobalMixedRegimeMixedFieldDirectionRequest(
        reconciliation=reconciliation,
        reconciliation_audit=reconciliation_audit,
        damping=damping,
        maximum_relative_state_offset=maximum_relative_state_offset,
        residual_constraint_mode='componentwise-non-worsening',
        source=source,
      )
    )
    direction_audit = audit_reflected_domain_global_mixed_regime_mixed_field_direction(direction)
    profile, points = build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame(consumer)
    target_points = equation.request.target_points_m if equation.request is not None else ()
    segment_centers = tuple(
      (0.5 * (first[0] + second[0]), 0.5 * (first[1] + second[1]))
      for first, second in zip(target_points, target_points[1:])
    )
    scale = max(1.0, *(abs(value) for point in points for value in point), *(abs(value) for point in segment_centers for value in point))
    exact_frame = bool(
      len(profile) == len(direction.offset_by_segment) == len(points) == len(segment_centers)
      and all(
        abs(left - right) <= 1.0e-12 * scale
        for profile_point, segment_center in zip(points, segment_centers, strict=True)
        for left, right in zip(profile_point, segment_center, strict=True)
      )
    )
    if not exact_frame:
      raise ValueError('direction and conservative profile do not share the exact selected segment frame')
    ####
    mixed_request = baseline_downstream.mixed_regime_request
    if mixed_request is None:
      raise ValueError('selected downstream retained no mixed-regime geometry frame')
    ####
    if boundary_geometry_profile is None:
      geometry_profile = MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile(
        source_closure_fingerprint=moc_reflected_domain_global_physical_closure_fingerprint(closure),
        x_stations_m=tuple(point[0] for point in target_points),
        boundary_y_m=tuple(point[1] for point in target_points),
        lower_ordinate_m=mixed_request.control_section.points_m[0][1],
        source='research-post-geometry-exact-frame-geometry-v1',
        coordinate_tolerance_m=1.0e-12,
        coverage_verified=True,
      )
    else:
      if not isinstance(
        boundary_geometry_profile,
        MocReflectedDomainGlobalCoupledDownstreamBoundaryGeometryProfile,
      ):
        raise TypeError('boundary_geometry_profile must be a typed geometry profile')
      ####
      expected_fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(
        closure
      )
      expected_x = tuple(point[0] for point in target_points)
      expected_y = tuple(point[1] for point in target_points)
      expected_lower = mixed_request.control_section.points_m[0][1]
      coordinate_scale = max(
        1.0,
        *(abs(value) for point in target_points for value in point),
        abs(expected_lower),
      )
      coordinate_tolerance = max(
        boundary_geometry_profile.coordinate_tolerance_m,
        1.0e-12 * coordinate_scale,
      )
      if (
        boundary_geometry_profile.source_closure_fingerprint
        != expected_fingerprint
        or len(boundary_geometry_profile.x_stations_m) != len(expected_x)
        or len(boundary_geometry_profile.boundary_y_m) != len(expected_y)
        or any(
          abs(actual - expected) > coordinate_tolerance
          for actual, expected in zip(
            boundary_geometry_profile.x_stations_m,
            expected_x,
            strict=True,
          )
        )
        or any(
          abs(actual - expected) > coordinate_tolerance
          for actual, expected in zip(
            boundary_geometry_profile.boundary_y_m,
            expected_y,
            strict=True,
          )
        )
        or abs(boundary_geometry_profile.lower_ordinate_m - expected_lower)
        > coordinate_tolerance
      ):
        raise ValueError(
          'supplied boundary geometry profile does not match the exact '
          'closure and selected target frame'
        )
      ####
      geometry_profile = boundary_geometry_profile
    ####
    result = MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult(
      status=status.VERIFIED_RESEARCH_POST_GEOMETRY_DIRECTION,
      closure=closure,
      baseline_downstream=baseline_downstream,
      baseline_consumer=consumer,
      upstream_state_equation=equation,
      upstream_state_equation_audit=equation_audit,
      mixed_characteristic_boundary=boundary,
      mixed_characteristic_boundary_audit=boundary_audit,
      mixed_boundary_residual=residual,
      mixed_boundary_residual_audit=residual_audit,
      reconciliation=reconciliation,
      reconciliation_audit=reconciliation_audit,
      direction=direction,
      direction_audit=direction_audit,
      boundary_geometry_profile=geometry_profile,
      conservative_profile=profile,
      profile_points_m=points,
      exact_frame_verified=exact_frame,
      message='fresh direction and all source handoffs were independently replayed on the exact selected geometry frame',
    )
    if not result.converged:
      return replace(result, status=status.DIRECTION_FAILURE, message='direction result did not pass every typed replay gate')
    ####
    return result
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult(
      status=status.HANDOFF_FAILURE,
      closure=closure,
      baseline_downstream=baseline_downstream,
      baseline_consumer=consumer,
      message=str(error) or type(error).__name__,
    )
  ####
####


def audit_reflected_domain_global_mixed_regime_post_geometry_refresh_candidate(
  refresh: MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult,
  downstream: MocReflectedDomainGlobalCoupledDownstreamResult,
) -> MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidate:
  """Replay and admit one trial against the exact fresh baseline packet."""

  candidate_status = MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidateStatus
  if not isinstance(refresh, MocReflectedDomainGlobalMixedRegimePostGeometryRefreshResult) or not isinstance(
    downstream, MocReflectedDomainGlobalCoupledDownstreamResult
  ):
    raise TypeError('refresh and downstream must be typed research results')
  ####
  if not refresh.converged or not downstream.converged or downstream.closure is not refresh.closure:
    return MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidate(
      status=candidate_status.REPLAY_FAILURE,
      refresh=refresh,
      downstream=downstream,
      message='candidate or fresh direction failed exact closure lineage',
    )
  ####
  consumer = consume_reflected_domain_global_mixed_regime_state(refresh.closure, downstream)
  try:
    if not consumer.consumed_local_research_state or consumer.closure is not refresh.closure:
      raise ValueError(f'candidate trace failed independent state audit: {consumer.message}')
    ####
    if downstream.coupled_field is None or not downstream.coupled_field.free_boundary_conservative_state_profile_consumed:
      raise ValueError('candidate downstream did not consume the conservative state profile')
    ####
    equation, equation_audit = _equation_from_consumer(
      refresh.closure,
      consumer,
      refresh.upstream_state_equation.request.reference_total_temperature_K
      if refresh.upstream_state_equation is not None and refresh.upstream_state_equation.request is not None
      else 1500.0,
    )
    if (
      refresh.mixed_boundary_residual is None
      or refresh.mixed_boundary_residual_audit is None
      or refresh.upstream_state_equation is None
      or refresh.upstream_state_equation.request is None
    ):
      raise ValueError('fresh refresh lost its exact residual or state frame')
    ####
    reconciliation = assemble_reflected_domain_global_mixed_regime_mixed_field_reconciliation(
      MocReflectedDomainGlobalMixedRegimeMixedFieldReconciliationRequest(
        field=equation,
        field_audit=equation_audit,
        mixed_boundary_residual=refresh.mixed_boundary_residual,
        mixed_boundary_residual_audit=refresh.mixed_boundary_residual_audit,
      )
    )
    reconciliation_audit = audit_reflected_domain_global_mixed_regime_mixed_field_reconciliation(reconciliation)
    baseline = refresh.reconciliation
    if baseline is None or not reconciliation_audit.converged:
      raise ValueError('candidate reconciliation did not pass independent replay')
    ####
    baseline_points = refresh.upstream_state_equation.request.target_points_m
    candidate_points = equation.request.target_points_m if equation.request is not None else ()
    frame_scale = max(
      1.0,
      *(abs(value) for point in baseline_points for value in point),
      *(abs(value) for point in candidate_points for value in point),
    )
    exact_frame = bool(
      len(baseline_points) == len(candidate_points)
      and all(
        abs(before - after) <= 1.0e-12 * frame_scale
        for baseline_point, candidate_point in zip(baseline_points, candidate_points, strict=True)
        for before, after in zip(baseline_point, candidate_point, strict=True)
      )
    )
    maximum_frame_delta = (
      max(
        (
          abs(before - after)
          for baseline_point, candidate_point in zip(baseline_points, candidate_points)
          for before, after in zip(baseline_point, candidate_point, strict=True)
        ),
        default=0.0,
      )
      if len(baseline_points) == len(candidate_points)
      else None
    )
    if reconciliation.channel_names != baseline.channel_names or len(reconciliation.combined_residual_vector) != len(baseline.combined_residual_vector):
      raise ValueError('candidate reconciliation channel frame differs from its baseline')
    ####
    deltas = tuple(
      after - before
      for before, after in zip(baseline.combined_residual_vector, reconciliation.combined_residual_vector, strict=True)
    )
    non_worsening = all(
      delta <= 1.0e-12 * max(1.0, abs(before))
      for delta, before in zip(deltas, baseline.combined_residual_vector, strict=True)
    )
    worsening_channel_names = tuple(
      name
      for name, delta, before in zip(
        reconciliation.channel_names,
        deltas,
        baseline.combined_residual_vector,
        strict=True,
      )
      if delta > 1.0e-12 * max(1.0, abs(before))
    )
    strict_descent = any(delta < -1.0e-12 for delta in deltas)
    boundary_unchanged = all(delta == 0.0 for delta in deltas[10:])
    locally_verified = bool(
      downstream.converged
      and downstream.closure is refresh.closure
      and consumer.consumed_local_research_state
      and equation.research_state_equation_consumed
      and equation_audit.converged
      and reconciliation_audit.converged
      and exact_frame
      and downstream.coupled_field is not None
      and downstream.coupled_field.free_boundary_conservative_state_profile_consumed
    )
    operator_fields = (
      'free_boundary_flux_mode',
      'free_boundary_update_mode',
      'centerline_flux_mode',
      'inlet_boundary_mode',
      'free_boundary_geometry_profile_y_m',
      'free_boundary_geometry_profile_x_stations_m',
      'free_boundary_geometry_profile_source',
      'free_boundary_geometry_profile_lower_ordinate_m',
      'free_boundary_pressure_profile_Pa',
      'free_boundary_pressure_profile_x_stations_m',
      'free_boundary_pressure_profile_source',
      'free_boundary_conservative_flux_profile',
      'free_boundary_conservative_flux_profile_source',
      'free_boundary_conservative_state_profile_source',
      'outlet_static_pressure_Pa',
      'downstream_length_m',
      'axial_cell_count',
      'transverse_cell_count',
      'gas_constant_J_kgK',
      'cfl_number',
      'free_boundary_pressure_tolerance_fraction',
      'free_boundary_normal_velocity_tolerance_fraction',
      'centerline_normal_velocity_tolerance_fraction',
      'shape_convergence_tolerance',
      'shape_relaxation',
      'pressure_shape_relaxation',
      'euler_residual_tolerance',
    )
    baseline_field = refresh.baseline_downstream.coupled_field
    candidate_field = downstream.coupled_field
    baseline_request = None if baseline_field is None else baseline_field.request
    candidate_request = None if candidate_field is None else candidate_field.request
    if baseline_request is None or candidate_request is None:
      operator_mismatches = ('coupled-field-operator-request-unavailable',)
    else:
      operator_mismatches = tuple(
        name
        for name in operator_fields
        if getattr(baseline_request, name) != getattr(candidate_request, name)
      )
    ####
    operator_match = not operator_mismatches
    accepted = bool(
      locally_verified
      and operator_match
      and non_worsening
      and strict_descent
      and boundary_unchanged
    )
    operator_message = (
      'boundary operator matched the baseline'
      if operator_match
      else 'boundary operator mismatch=' + ','.join(operator_mismatches)
      + '; residual deltas are diagnostic only'
    )
    return MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidate(
      status=(
        candidate_status.ADMITTED_RESEARCH_CANDIDATE
        if accepted
        else candidate_status.COMPLETED_RESEARCH_CANDIDATE_WITH_OPEN_CHANNELS
        if locally_verified
        else candidate_status.RESIDUAL_ADMISSION_FAILURE
      ),
      refresh=refresh,
      downstream=downstream,
      consumer=consumer,
      upstream_state_equation=equation,
      upstream_state_equation_audit=equation_audit,
      reconciliation=reconciliation,
      reconciliation_audit=reconciliation_audit,
      exact_frame_verified=exact_frame,
      maximum_frame_delta_m=maximum_frame_delta,
      componentwise_non_worsening=non_worsening,
      strict_descent=strict_descent,
      boundary_channels_unchanged=boundary_unchanged,
      boundary_operator_match_verified=operator_match,
      boundary_operator_mismatch_names=operator_mismatches,
      channel_names=reconciliation.channel_names,
      residual_deltas=deltas,
      worsening_channel_names=worsening_channel_names,
      message=(
        'candidate retained the exact target frame, matched the baseline '
        'boundary operator, and has componentwise non-worsening residuals, '
        'strict field descent, and unchanged boundary channels'
        if accepted
        else (
          'candidate failed exact-frame, component-wise residual, strict-descent, '
          'boundary-invariance, or operator-match admission; '
          f'{operator_message}; worsening channels='
          f'{tuple((name, deltas[reconciliation.channel_names.index(name)]) for name in worsening_channel_names)}; '
          f'maximum frame delta={maximum_frame_delta}'
        )
      ),
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimePostGeometryRefreshCandidate(
      status=candidate_status.REPLAY_FAILURE,
      refresh=refresh,
      downstream=downstream,
      consumer=consumer,
      message=str(error) or type(error).__name__,
    )
  ####
####
