"""Globally coupled reflected-field closure and gated shock-cell fitting.

The reflected-domain module already contains the numerical pieces needed to
build one global Euler field.  This module supplies the missing contract seam
around those pieces:

``alternating source band -> global shock remesh -> exact Euler field ->
independent field audit -> typed frontier-only shock-cell fit``.

The closure result distinguishes variable-entropy transport from the older
constant-total-pressure diagnostic.  The fitter consumes only a typed
state/total-pressure frontier and the geometry retained by the solver-owned
closure.  It has no caller-supplied shock-point list, downstream-angle
schedule, or compression template.  The current repository still lacks the
canonical reflected free-boundary and indexed external-validation evidence,
so the returned cell is a research candidate and production promotion remains
blocked.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import json
from dataclasses import dataclass, replace
from enum import Enum
from hashlib import sha256
from math import hypot, isfinite, log, sqrt, tan
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from exhaust_plume.models.moc.chain import (
  MocChainBoundarySample,
  MocChainCell,
  MocChainTerminationDecision,
  MocChainTerminationReason,
)
from exhaust_plume.models.moc.euler_shock_boundary import (
  MocEulerShockBoundaryCurveResult,
  fit_euler_consistent_shock_boundary_from_geometry,
)
from exhaust_plume.models.moc.euler_physical_field import (
  assemble_euler_ambient_physical_field,
)
from exhaust_plume.models.moc.physical_cell import (
  MocPhysicalPostShockFieldResult,
)
from exhaust_plume.models.moc.primitives import CharacteristicState
from exhaust_plume.models.moc.reflected_domain import (
  MocReflectedDomainAlternatingSourceResult,
  MocReflectedDomainGlobalEulerShockBoundaryResult,
  MocReflectedDomainGlobalShockRemeshResult,
  solve_reflected_domain_alternating_source,
  solve_reflected_domain_global_euler_shock_boundary,
  solve_reflected_domain_global_shock_remesh,
)
from exhaust_plume.util.aero.shock_validity import ShockBranch

if TYPE_CHECKING:
  from exhaust_plume.models.moc.physical_field_euler_reconciliation import (
    MocPhysicalFieldEulerBoundaryPressureTarget,
  )
####

__all__ = (
  'MocReflectedDomainGlobalPhysicalClosureStatus',
  'MocReflectedDomainPromotionEvidence',
  'MocReflectedDomainDownstreamBoundaryStatus',
  'MocReflectedDomainDownstreamBoundaryResult',
  'MocReflectedDomainGlobalPhysicalClosureResult',
  'moc_reflected_domain_global_physical_closure_fingerprint',
  'solve_reflected_domain_global_physical_closure',
  'consume_reflected_domain_global_shock_geometry_response',
  'MocProductionShockCellFitStatus',
  'MocProductionShockCellFitResult',
  'fit_reflected_domain_production_shock_cell',
  'fit_production_shock_cell_from_frontier',
)


class MocReflectedDomainGlobalPhysicalClosureStatus(str, Enum):
  """Outcome of the globally coupled reflected-field closure."""

  CONVERGED_GLOBAL_PHYSICAL_CLOSURE = (
    'converged_global_reflected_physical_closure'
  )
  INVALID_INPUT = 'invalid_input'
  GLOBAL_REMESH_FAILURE = 'global_physical_closure_remesh_failure'
  GLOBAL_EULER_FAILURE = 'global_physical_closure_euler_failure'
  INDEPENDENT_AUDIT_FAILURE = 'global_physical_closure_independent_audit_failure'
  ENTROPY_TRANSPORT_FAILURE = 'global_physical_closure_entropy_transport_failure'
####


def _pressure_log_residual(actual: float, expected: float) -> float:
  """Return a symmetric, scale-free total-pressure residual."""

  if actual <= 0.0 or expected <= 0.0:
    return float('inf')
  ####
  return abs(log(float(actual) / float(expected)))
####


def _state_lineage_matches(
  actual: Any,
  expected: Any,
  *,
  position_tolerance_m: float,
  tangent_tolerance_rad: float,
  invariant_tolerance: float,
) -> bool:
  """Compare each seam-state component with a tolerance in its own units."""

  try:
    position_residual_m = hypot(
      actual.x_m - expected.x_m,
      actual.y_m - expected.y_m,
    )
    tangent_residual_rad = abs(actual.theta_rad - expected.theta_rad)
    mach_residual = abs(actual.mach - expected.mach)
    gamma_residual = abs(actual.gamma - expected.gamma)
  except (AttributeError, TypeError, ValueError):
    return False
  ####
  residuals = (
    position_residual_m,
    tangent_residual_rad,
    mach_residual,
    gamma_residual,
  )
  if not all(isfinite(residual) for residual in residuals):
    return False
  ####
  return bool(
    position_residual_m <= position_tolerance_m
    and tangent_residual_rad <= tangent_tolerance_rad
    and mach_residual <= invariant_tolerance
    and gamma_residual <= invariant_tolerance
  )
####


def _variable_entropy_transport_audit(
  source_band: MocReflectedDomainAlternatingSourceResult,
  global_result: MocReflectedDomainGlobalEulerShockBoundaryResult,
  *,
  position_tolerance_m: float,
  tangent_tolerance_rad: float,
  invariant_tolerance: float,
  pressure_tolerance: float,
) -> tuple[bool, float | None, str]:
  """Verify per-shock-sample entropy lineage through the closed field.

  Total pressure is allowed to vary along a fitted shock.  The old ambient
  field audit intentionally reports a failure when it is asked to compare all
  downstream samples with the first sample; that is useful for a uniform-p0
  diagnostic, but it is not the correct criterion for an entropy-producing
  shock cell.  Here each downstream sample is compared with the matching
  shock sample and then with the retained ambient perimeter.
  """

  curve = global_result.shock_boundary
  physical = global_result.physical_field
  field = None if physical is None else physical.field
  if curve is None or field is None or physical is None:
    return False, None, 'global closure retained no exact shock and physical field'
  ####
  points = tuple(global_result.remeshed_shock_points_m)
  if len(points) < 3 or len(curve.shock_points_m) != len(points):
    return False, None, 'global closure shock geometry and curve samples are misaligned'
  ####
  if any(
    hypot(curve_point[0] - point[0], curve_point[1] - point[1])
    > position_tolerance_m
    for curve_point, point in zip(curve.shock_points_m, points, strict=True)
  ):
    return False, None, 'global shock curve geometry is not aligned with the retained path'
  ####
  if not (
    len(curve.upstream_states)
    == len(curve.upstream_total_pressure_Pa)
    == len(curve.downstream_states)
    == len(curve.downstream_total_pressure_Pa)
    == len(points)
  ):
    return False, None, 'global closure shock curve lacks complete state/pressure lineage'
  ####
  if not (
    len(field.shock_boundary_points_m)
    == len(field.post_shock_boundary_states)
    == len(field.post_shock_boundary_total_pressure_Pa)
    == len(points)
  ):
    return False, None, 'closed field lacks one post-shock state and pressure per shock sample'
  ####
  if any(
    hypot(field_point[0] - point[0], field_point[1] - point[1])
    > position_tolerance_m
    for field_point, point in zip(
      field.shock_boundary_points_m,
      points,
      strict=True,
    )
  ):
    return False, None, 'closed field shock geometry is not aligned with the global curve'
  ####

  residuals: list[float] = []
  for index, point in enumerate(points):
    source_state = source_band.state_at(
      point,
      position_tolerance_m=position_tolerance_m,
    )
    source_pressure = source_band.total_pressure_at(
      point,
      position_tolerance_m=position_tolerance_m,
    )
    if source_state is None or source_pressure is None:
      return False, None, f'source band could not reproduce shock sample {index}'
    ####
    upstream_state = curve.upstream_states[index]
    upstream_pressure = curve.upstream_total_pressure_Pa[index]
    downstream_state = curve.downstream_states[index]
    field_state = field.post_shock_boundary_states[index]
    field_pressure = field.post_shock_boundary_total_pressure_Pa[index]
    if (
      not _state_lineage_matches(
        source_state,
        upstream_state,
        position_tolerance_m=position_tolerance_m,
        tangent_tolerance_rad=tangent_tolerance_rad,
        invariant_tolerance=invariant_tolerance,
      )
      or _pressure_log_residual(source_pressure, upstream_pressure)
      > pressure_tolerance
      or not _state_lineage_matches(
        field_state,
        downstream_state,
        position_tolerance_m=position_tolerance_m,
        tangent_tolerance_rad=tangent_tolerance_rad,
        invariant_tolerance=invariant_tolerance,
      )
      or _pressure_log_residual(
        field_pressure,
        curve.downstream_total_pressure_Pa[index],
      )
      > pressure_tolerance
    ):
      return False, None, f'shock entropy lineage changed at sample {index}'
    ####
    residuals.extend((
      _pressure_log_residual(source_pressure, upstream_pressure),
      _pressure_log_residual(
        field_pressure,
        curve.downstream_total_pressure_Pa[index],
      ),
    ))
  ####

  march = physical.ambient_march
  if march is None or len(march.boundary_samples) != len(points):
    return False, None, 'closed field retained no aligned ambient pressure march'
  ####
  if len(field.ambient_boundary.total_pressure_Pa) != len(points):
    return False, None, 'closed field retained no aligned ambient pressure perimeter'
  ####
  for index, (march_sample, field_pressure) in enumerate(
    zip(march.boundary_samples, field.ambient_boundary.total_pressure_Pa, strict=True)
  ):
    residual = _pressure_log_residual(
      march_sample.total_pressure_Pa,
      field_pressure,
    )
    residuals.append(residual)
    if residual > pressure_tolerance:
      return False, None, f'ambient entropy lineage changed at sample {index}'
    ####
  ####

  cell_samples = field.cell_state_samples(
    position_tolerance_m=position_tolerance_m,
  )
  if len(cell_samples) != field.cell_count:
    return False, None, 'closed field does not expose complete cell pressure lineage'
  ####
  if any(
    pressure is None or not isfinite(float(pressure)) or float(pressure) <= 0.0
    for _vertices, _states, pressures in cell_samples
    for pressure in pressures
  ):
    return False, None, 'closed field contains a non-finite or non-positive cell pressure'
  ####
  maximum_residual = max(residuals, default=0.0)
  return (
    maximum_residual <= pressure_tolerance,
    maximum_residual,
    (
      'per-sample shock entropy loss and ambient pressure lineage are carried '
      'through the closed field'
      if maximum_residual <= pressure_tolerance
      else 'per-sample shock entropy lineage exceeded tolerance'
    ),
  )
####


def _audit_global_variable_entropy_transport(
  source_band: MocReflectedDomainAlternatingSourceResult,
  global_result: MocReflectedDomainGlobalEulerShockBoundaryResult,
  *,
  position_tolerance_m: float,
  tangent_tolerance_rad: float,
  invariant_tolerance: float,
  pressure_tolerance: float,
) -> tuple[bool, float | None, str, Any | None]:
  """Combine boundary lineage with an independent in-field transport trace."""

  boundary_verified, boundary_maximum, boundary_message = (
    _variable_entropy_transport_audit(
      source_band,
      global_result,
      position_tolerance_m=position_tolerance_m,
      tangent_tolerance_rad=tangent_tolerance_rad,
      invariant_tolerance=invariant_tolerance,
      pressure_tolerance=pressure_tolerance,
    )
  )
  physical = global_result.physical_field
  field = None if physical is None else physical.field
  if field is None:
    return (
      boundary_verified,
      boundary_maximum,
      f'{boundary_message}; no retained field is available for streamline transport',
      None,
    )
  ####
  try:
    from exhaust_plume.validation.moc_streamline_total_pressure import (
      measure_moc_streamline_total_pressure_transport,
    )

    streamline_audit = measure_moc_streamline_total_pressure_transport(
      field,
      pressure_tolerance=pressure_tolerance,
      position_tolerance_m=position_tolerance_m,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return (
      boundary_verified,
      boundary_maximum,
      f'{boundary_message}; streamline total-pressure audit failed: {error}',
      None,
    )
  ####
  maximum = boundary_maximum
  streamline_verified = streamline_audit.total_pressure_transport_verified
  verified = boundary_verified
  message = boundary_message
  if not streamline_verified:
    message = (
      f'{boundary_message}; independent streamline transport failed: '
      f'{streamline_audit.message}'
    )
  ####
  return verified, maximum, message, streamline_audit
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainPromotionEvidence:
  """References to independently verified gates for one exact closure.

  The evidence IDs identify owner-produced canonical, refinement, or external
  validation records.  This value does not manufacture those records or
  inspect their contents; it binds their accepted gate decisions to the
  deterministic closure fingerprint so a result cannot silently carry gates
  from a different solver run.
  """

  closure_fingerprint: str
  canonical_free_boundary_evidence_id: str | None = None
  canonical_euler_evidence_id: str | None = None
  refinement_evidence_id: str | None = None
  external_validation_evidence_id: str | None = None

  def __post_init__(self) -> None:
    if not isinstance(self.closure_fingerprint, str):
      raise TypeError('closure_fingerprint must be a string')
    ####
    fingerprint = self.closure_fingerprint
    if len(fingerprint) != 64 or any(
      character not in '0123456789abcdef'
      for character in fingerprint
    ):
      raise ValueError(
        'closure_fingerprint must be a 64-character lowercase SHA-256 digest'
      )
    ####
    object.__setattr__(self, 'closure_fingerprint', fingerprint)
    for name in (
      'canonical_free_boundary_evidence_id',
      'canonical_euler_evidence_id',
      'refinement_evidence_id',
      'external_validation_evidence_id',
    ):
      value = getattr(self, name)
      if value is not None:
        if not isinstance(value, str):
          raise TypeError(f'{name} must be a string when supplied')
        ####
        if not value:
          raise ValueError(f'{name} must be non-empty when supplied')
        ####
      ####
    ####
  ####

  @property
  def canonical_free_boundary_verified(self) -> bool:
    return self.canonical_free_boundary_evidence_id is not None
  ####

  @property
  def canonical_euler_verified(self) -> bool:
    return self.canonical_euler_evidence_id is not None
  ####

  @property
  def refinement_verified(self) -> bool:
    return self.refinement_evidence_id is not None
  ####

  @property
  def external_validation_verified(self) -> bool:
    return self.external_validation_evidence_id is not None
  ####

  @property
  def has_verified_gate(self) -> bool:
    return bool(
      self.canonical_free_boundary_verified
      or self.canonical_euler_verified
      or self.refinement_verified
      or self.external_validation_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'closure_fingerprint': self.closure_fingerprint,
      'canonical_free_boundary_evidence_id': (
        self.canonical_free_boundary_evidence_id
      ),
      'canonical_euler_evidence_id': self.canonical_euler_evidence_id,
      'refinement_evidence_id': self.refinement_evidence_id,
      'external_validation_evidence_id': (
        self.external_validation_evidence_id
      ),
      'canonical_free_boundary_verified': self.canonical_free_boundary_verified,
      'canonical_euler_verified': self.canonical_euler_verified,
      'refinement_verified': self.refinement_verified,
      'external_validation_verified': self.external_validation_verified,
      'has_verified_gate': self.has_verified_gate,
    }
  ####
####


class MocReflectedDomainDownstreamBoundaryStatus(str, Enum):
  """Outcome of the solver-owned downstream-boundary seam."""

  RESEARCH_COMPRESSION_ENVELOPE = 'research_compression_envelope'
  SOLVER_OWNED_MIXED_REGIME_PENDING = (
    'solver_owned_mixed_regime_boundary_pending'
  )
  CONVERGED_SOLVER_OWNED_MIXED_REGIME = (
    'converged_solver_owned_mixed_regime_boundary'
  )
  INVALID_INPUT = 'invalid_input'
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainDownstreamBoundaryResult:
  """Typed evidence at the downstream continuation boundary.

  The current global solver populates this value with the boundary samples
  carried by its research compression-envelope field.  Those samples are
  useful for inspection and for the next solver seam, but they are not a
  mixed-regime boundary condition and therefore cannot pass
  ``closure_verified``.  A future canonical solver must provide a different
  model, its own boundary-condition and mixed-regime-field checks, and the
  residual evidence before this result can satisfy the global gate.
  """

  status: MocReflectedDomainDownstreamBoundaryStatus
  model: str
  boundary_points_m: tuple[tuple[float, float], ...] = ()
  boundary_states: tuple[CharacteristicState, ...] = ()
  boundary_total_pressure_Pa: tuple[float, ...] = ()
  boundary_static_pressure_Pa: tuple[float, ...] = ()
  pressure_residuals: tuple[float, ...] = ()
  tangent_residuals: tuple[float, ...] = ()
  coordinate_residuals_m: tuple[float, ...] = ()
  solver_owned: bool = False
  boundary_condition_verified: bool = False
  mixed_regime_field_verified: bool = False
  position_tolerance_m: float = 1.0e-9
  residual_tolerance: float = 1.0e-8
  message: str = ''
  ambient_pressure_Pa: float | None = None
  ambient_pressure_profile_Pa: tuple[float, ...] = ()
  ambient_pressure_target_source: str | None = None
  ambient_pressure_target_consumed: bool = False
  ambient_pressure_target_geometry_consumed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainDownstreamBoundaryStatus,
    ):
      raise TypeError(
        'status must be a MocReflectedDomainDownstreamBoundaryStatus'
      )
    ####
    model = str(self.model)
    if not model:
      raise ValueError('model must be a non-empty string')
    ####
    try:
      points = tuple(
        (float(point[0]), float(point[1]))
        for point in self.boundary_points_m
      )
    except (IndexError, TypeError, ValueError) as error:
      raise ValueError(
        'boundary_points_m must contain two-coordinate numeric points'
      ) from error
    ####
    if any(not all(isfinite(value) for value in point) for point in points):
      raise ValueError('boundary_points_m must contain finite coordinates')
    ####
    states = tuple(self.boundary_states)
    if any(not isinstance(state, CharacteristicState) for state in states):
      raise TypeError(
        'boundary_states must contain CharacteristicState values'
      )
    ####
    total_pressure = tuple(
      float(value) for value in self.boundary_total_pressure_Pa
    )
    if any(not isfinite(value) or value <= 0.0 for value in total_pressure):
      raise ValueError(
        'boundary_total_pressure_Pa must contain finite positive values'
      )
    ####
    sample_count = len(points)
    if len(states) != sample_count or len(total_pressure) != sample_count:
      raise ValueError(
        'downstream boundary points, states, and total-pressure samples '
        'must have equal lengths'
      )
    ####
    static_pressure = tuple(
      float(value) for value in self.boundary_static_pressure_Pa
    )
    pressure_residuals = tuple(float(value) for value in self.pressure_residuals)
    tangent_residuals = tuple(float(value) for value in self.tangent_residuals)
    coordinate_residuals = tuple(
      float(value) for value in self.coordinate_residuals_m
    )
    if static_pressure and len(static_pressure) != sample_count:
      raise ValueError(
        'boundary_static_pressure_Pa must match the boundary sample count'
      )
    ####
    for name, values in (
      ('boundary_static_pressure_Pa', static_pressure),
      ('pressure_residuals', pressure_residuals),
      ('coordinate_residuals_m', coordinate_residuals),
    ):
      if any(not isfinite(value) or value < 0.0 for value in values):
        raise ValueError(f'{name} must contain finite nonnegative values')
      ####
      if values and len(values) != sample_count:
        raise ValueError(f'{name} must match the boundary sample count')
      ####
    ####
    if tangent_residuals and len(tangent_residuals) != max(0, sample_count - 1):
      raise ValueError(
        'tangent_residuals must match the boundary segment count'
      )
    ####
    if not coordinate_residuals and states:
      coordinate_residuals = tuple(
        hypot(state.x_m - point[0], state.y_m - point[1])
        for point, state in zip(points, states, strict=True)
      )
    ####
    for name in (
      'solver_owned',
      'boundary_condition_verified',
      'mixed_regime_field_verified',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    for name in ('position_tolerance_m', 'residual_tolerance'):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    object.__setattr__(self, 'model', model)
    object.__setattr__(self, 'boundary_points_m', points)
    object.__setattr__(self, 'boundary_states', states)
    object.__setattr__(self, 'boundary_total_pressure_Pa', total_pressure)
    object.__setattr__(self, 'boundary_static_pressure_Pa', static_pressure)
    object.__setattr__(self, 'pressure_residuals', pressure_residuals)
    object.__setattr__(self, 'tangent_residuals', tangent_residuals)
    object.__setattr__(self, 'coordinate_residuals_m', coordinate_residuals)
    if self.ambient_pressure_Pa is not None:
      ambient_pressure = float(self.ambient_pressure_Pa)
      if not isfinite(ambient_pressure) or ambient_pressure <= 0.0:
        raise ValueError(
          'ambient_pressure_Pa must be finite and positive when supplied'
        )
      ####
      object.__setattr__(self, 'ambient_pressure_Pa', ambient_pressure)
    ####
    ambient_pressure_profile = tuple(
      float(value) for value in self.ambient_pressure_profile_Pa
    )
    if any(
      not isfinite(value) or value <= 0.0
      for value in ambient_pressure_profile
    ):
      raise ValueError(
        'ambient_pressure_profile_Pa must contain finite positive values'
      )
    ####
    if ambient_pressure_profile and len(ambient_pressure_profile) != sample_count:
      raise ValueError(
        'ambient_pressure_profile_Pa must match the boundary sample count'
      )
    ####
    for name in (
      'ambient_pressure_target_consumed',
      'ambient_pressure_target_geometry_consumed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    object.__setattr__(
      self,
      'ambient_pressure_profile_Pa',
      ambient_pressure_profile,
    )
    if self.ambient_pressure_target_source is not None:
      object.__setattr__(
        self,
        'ambient_pressure_target_source',
        str(self.ambient_pressure_target_source),
      )
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def sample_count(self) -> int:
    return len(self.boundary_points_m)
  ####

  @property
  def samples_available(self) -> bool:
    return bool(
      self.sample_count >= 2
      and len(self.boundary_states) == self.sample_count
      and len(self.boundary_total_pressure_Pa) == self.sample_count
      and len(self.coordinate_residuals_m) == self.sample_count
      and all(
        residual <= self.position_tolerance_m
        for residual in self.coordinate_residuals_m
      )
    )
  ####

  @property
  def geometry_verified(self) -> bool:
    return bool(
      self.samples_available
      and all(
        hypot(second[0] - first[0], second[1] - first[1])
        > self.position_tolerance_m
        for first, second in zip(
          self.boundary_points_m,
          self.boundary_points_m[1:],
        )
      )
    )
  ####

  @property
  def maximum_coordinate_residual_m(self) -> float | None:
    return max(self.coordinate_residuals_m, default=None)
  ####

  @property
  def maximum_pressure_residual(self) -> float | None:
    return max(self.pressure_residuals, default=None)
  ####

  @property
  def maximum_tangent_residual(self) -> float | None:
    return max(self.tangent_residuals, default=None)
  ####

  @property
  def residuals_verified(self) -> bool:
    return bool(
      self.geometry_verified
      and self.pressure_residuals
      and self.tangent_residuals
      and self.maximum_pressure_residual is not None
      and self.maximum_tangent_residual is not None
      and self.maximum_pressure_residual <= self.residual_tolerance
      and self.maximum_tangent_residual <= self.residual_tolerance
    )
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainDownstreamBoundaryStatus.CONVERGED_SOLVER_OWNED_MIXED_REGIME
      and self.closure_verified
    )
  ####

  @property
  def closure_verified(self) -> bool:
    """Whether the boundary is a non-envelope mixed-regime closure."""

    return bool(
      self.status
      is MocReflectedDomainDownstreamBoundaryStatus.CONVERGED_SOLVER_OWNED_MIXED_REGIME
      and 'compression-envelope' not in self.model
      and self.solver_owned
      and self.boundary_condition_verified
      and self.mixed_regime_field_verified
      and self.residuals_verified
    )
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    """A downstream boundary alone is not a promoted shock-cell chain."""

    return True
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'model': self.model,
      'converged': self.converged,
      'closure_verified': self.closure_verified,
      'solver_owned': self.solver_owned,
      'boundary_condition_verified': self.boundary_condition_verified,
      'mixed_regime_field_verified': self.mixed_regime_field_verified,
      'samples_available': self.samples_available,
      'geometry_verified': self.geometry_verified,
      'residuals_verified': self.residuals_verified,
      'sample_count': self.sample_count,
      'boundary_points_m': [list(point) for point in self.boundary_points_m],
      'boundary_states': [
        {
          'x_m': state.x_m,
          'y_m': state.y_m,
          'theta_rad': state.theta_rad,
          'mach': state.mach,
          'gamma': state.gamma,
        }
        for state in self.boundary_states
      ],
      'boundary_total_pressure_Pa': list(self.boundary_total_pressure_Pa),
      'boundary_static_pressure_Pa': list(self.boundary_static_pressure_Pa),
      'pressure_residuals': list(self.pressure_residuals),
      'tangent_residuals': list(self.tangent_residuals),
      'coordinate_residuals_m': list(self.coordinate_residuals_m),
      'maximum_coordinate_residual_m': self.maximum_coordinate_residual_m,
      'maximum_pressure_residual': self.maximum_pressure_residual,
      'maximum_tangent_residual': self.maximum_tangent_residual,
      'position_tolerance_m': self.position_tolerance_m,
      'residual_tolerance': self.residual_tolerance,
      'ambient_pressure_Pa': self.ambient_pressure_Pa,
      'ambient_pressure_profile_Pa': list(self.ambient_pressure_profile_Pa),
      'ambient_pressure_target_source': self.ambient_pressure_target_source,
      'ambient_pressure_target_consumed': self.ambient_pressure_target_consumed,
      'ambient_pressure_target_geometry_consumed': (
        self.ambient_pressure_target_geometry_consumed
      ),
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def _selected_downstream_continuation_law(
  global_remesh: MocReflectedDomainGlobalShockRemeshResult | None,
) -> str:
  """Return the exact continuation law selected by a global remesh."""

  if global_remesh is None or global_remesh.selected_attempt is None:
    return 'unavailable'
  ####
  physical_field = (
    global_remesh.selected_attempt.first_cell_result.selected_physical_field
  )
  if physical_field is None:
    return 'unavailable'
  ####
  return physical_field.continuation_law
####


def _build_downstream_boundary_result(
  global_remesh: MocReflectedDomainGlobalShockRemeshResult,
  global_euler: MocReflectedDomainGlobalEulerShockBoundaryResult,
) -> MocReflectedDomainDownstreamBoundaryResult:
  """Expose retained downstream samples without promoting the envelope."""

  model = _selected_downstream_continuation_law(global_remesh)
  status = (
    MocReflectedDomainDownstreamBoundaryStatus.RESEARCH_COMPRESSION_ENVELOPE
    if 'compression-envelope' in model
    else MocReflectedDomainDownstreamBoundaryStatus.SOLVER_OWNED_MIXED_REGIME_PENDING
  )
  physical = global_euler.physical_field
  field = None if physical is None else physical.field
  if field is None:
    return MocReflectedDomainDownstreamBoundaryResult(
      status=status,
      model=model,
      solver_owned=model != 'unavailable',
      message=(
        'global Euler closure retained no downstream boundary samples; '
        'a solver-owned mixed-regime boundary is still required'
      ),
    )
  ####
  boundary = field.ambient_boundary
  ambient_march = physical.ambient_march
  source_band = global_remesh.source_band
  source_geometry_consumed = bool(
    source_band is not None
    and source_band.ambient_pressure_target_geometry_consumed
  )
  points = tuple(boundary.points_m)
  states = tuple(boundary.states)
  total_pressure = tuple(boundary.total_pressure_Pa)
  static_pressure = tuple(boundary.static_pressure_Pa)
  pressure_residuals = tuple(
    abs(float(value)) for value in boundary.pressure_residuals
  )
  tangent_residuals = tuple(
    abs(float(value)) for value in boundary.tangent_residuals
  )
  coordinate_residuals = tuple(
    hypot(state.x_m - point[0], state.y_m - point[1])
    for point, state in zip(points, states, strict=True)
  )
  return MocReflectedDomainDownstreamBoundaryResult(
    status=status,
    model=model,
    boundary_points_m=points,
    boundary_states=states,
    boundary_total_pressure_Pa=total_pressure,
    boundary_static_pressure_Pa=static_pressure,
    pressure_residuals=pressure_residuals,
    tangent_residuals=tangent_residuals,
    coordinate_residuals_m=coordinate_residuals,
    ambient_pressure_Pa=boundary.ambient_pressure_Pa,
    ambient_pressure_profile_Pa=tuple(boundary.ambient_pressure_profile_Pa),
    ambient_pressure_target_source=boundary.ambient_pressure_target_source,
    ambient_pressure_target_consumed=(
      False
      if ambient_march is None
      else ambient_march.ambient_pressure_target_consumed
    ),
    ambient_pressure_target_geometry_consumed=(
      source_geometry_consumed
      or (
        False
        if ambient_march is None
        else ambient_march.ambient_pressure_target_geometry_consumed
      )
    ),
    solver_owned=True,
    boundary_condition_verified=False,
    mixed_regime_field_verified=False,
    message=(
      'solver-carried ambient boundary samples are retained for the '
      f'{model} research law; the coupled mixed-regime downstream condition '
      'is not solved'
    ),
  )
####


def _fingerprint_enum(value: Any) -> Any:
  """Return a JSON-safe value for an enum-like result field."""

  if value is None:
    return None
  ####
  return getattr(value, 'value', value)
####


def _fingerprint_state(state: Any) -> tuple[float, float, float, float, float] | None:
  """Capture the primitive identity of one characteristic state."""

  if state is None:
    return None
  ####
  return (
    float(state.x_m),
    float(state.y_m),
    float(state.theta_rad),
    float(state.mach),
    float(state.gamma),
  )
####


def _fingerprint_states(states: Sequence[Any]) -> tuple[Any, ...]:
  return tuple(_fingerprint_state(state) for state in states)
####


def _fingerprint_points(points: Sequence[Any]) -> tuple[tuple[float, float], ...]:
  return tuple((float(point[0]), float(point[1])) for point in points)
####


def _fingerprint_scalars(values: Sequence[Any]) -> tuple[float, ...]:
  return tuple(float(value) for value in values)
####


def _fingerprint_handoff(samples: Sequence[Any]) -> tuple[Any, ...]:
  return tuple(
    (
      _fingerprint_state(sample.state),
      float(sample.total_pressure_Pa),
    )
    for sample in samples
  )
####


def _fingerprint_boundary_samples(samples: Sequence[Any]) -> tuple[Any, ...]:
  return tuple(
    (
      (float(sample.point_m[0]), float(sample.point_m[1])),
      _fingerprint_state(sample.state),
      float(sample.total_pressure_Pa),
    )
    for sample in samples
  )
####


def _fingerprint_topology(topology: Any) -> Any:
  if topology is None:
    return None
  ####
  return {
    'status': _fingerprint_enum(getattr(topology, 'status', None)),
    'connected': getattr(topology, 'connected', None),
    'forms_closed_zone': getattr(topology, 'forms_closed_zone', None),
    'boundary_edge_count': getattr(topology, 'boundary_edge_count', None),
    'boundary_component_count': getattr(
      topology,
      'boundary_component_count',
      None,
    ),
    'nonmanifold_edge_count': getattr(
      topology,
      'nonmanifold_edge_count',
      None,
    ),
  }
####


def _fingerprint_point_result(result: Any) -> Any:
  if result is None:
    return None
  ####
  return {
    'status': _fingerprint_enum(getattr(result, 'status', None)),
    'state': _fingerprint_state(getattr(result, 'state', None)),
    'point_m': (
      None
      if getattr(result, 'point_m', None) is None
      else _fingerprint_points((result.point_m,))[0]
    ),
    'invariant_residual_plus': getattr(result, 'invariant_residual_plus', None),
    'invariant_residual_minus': getattr(result, 'invariant_residual_minus', None),
    'geometry_residual': getattr(result, 'geometry_residual', None),
    'iterations': getattr(result, 'iterations', None),
    'intersection_status': getattr(result, 'intersection_status', None),
    'message': getattr(result, 'message', ''),
  }
####


def _fingerprint_point_results(results: Sequence[Any]) -> tuple[Any, ...]:
  return tuple(_fingerprint_point_result(result) for result in results)
####


def _fingerprint_ambient_boundary(boundary: Any) -> Any:
  if boundary is None:
    return None
  ####
  return {
    'status': _fingerprint_enum(getattr(boundary, 'status', None)),
    'points_m': _fingerprint_points(getattr(boundary, 'points_m', ())),
    'states': _fingerprint_states(getattr(boundary, 'states', ())),
    'total_pressure_Pa': _fingerprint_scalars(
      getattr(boundary, 'total_pressure_Pa', ())
    ),
    'static_pressure_Pa': _fingerprint_scalars(
      getattr(boundary, 'static_pressure_Pa', ())
    ),
    'pressure_residuals': _fingerprint_scalars(
      getattr(boundary, 'pressure_residuals', ())
    ),
    'tangent_residuals': _fingerprint_scalars(
      getattr(boundary, 'tangent_residuals', ())
    ),
    'ambient_pressure_Pa': getattr(boundary, 'ambient_pressure_Pa', None),
    'ambient_pressure_profile_Pa': _fingerprint_scalars(
      getattr(boundary, 'ambient_pressure_profile_Pa', ())
    ),
    'ambient_pressure_target_source': getattr(
      boundary,
      'ambient_pressure_target_source',
      None,
    ),
    'maximum_absolute_pressure_residual': getattr(
      boundary,
      'maximum_absolute_pressure_residual',
      None,
    ),
    'maximum_absolute_tangent_residual': getattr(
      boundary,
      'maximum_absolute_tangent_residual',
      None,
    ),
    'message': getattr(boundary, 'message', ''),
  }
####


def _fingerprint_source_band_reference(source_band: Any) -> Any:
  """Capture a bounded reference used by nested trial results."""

  if source_band is None:
    return None
  ####
  centerline = tuple(getattr(source_band, 'centerline_source_states', ()))
  outer = tuple(getattr(source_band, 'outer_source_states', ()))
  centerline_pressure = tuple(
    getattr(source_band, 'centerline_total_pressure_Pa', ())
  )
  outer_pressure = tuple(getattr(source_band, 'outer_total_pressure_Pa', ()))
  return {
    'status': _fingerprint_enum(getattr(source_band, 'status', None)),
    'centerline_count': len(centerline),
    'outer_count': len(outer),
    'centerline_endpoints': _fingerprint_states(
      (*centerline[:1], *centerline[-1:]) if centerline else ()
    ),
    'outer_endpoints': _fingerprint_states(
      (*outer[:1], *outer[-1:]) if outer else ()
    ),
    'centerline_pressure_endpoints': tuple(
      (*centerline_pressure[:1], *centerline_pressure[-1:])
      if centerline_pressure
      else ()
    ),
    'outer_pressure_endpoints': tuple(
      (*outer_pressure[:1], *outer_pressure[-1:])
      if outer_pressure
      else ()
    ),
    'topology': _fingerprint_topology(getattr(source_band, 'topology', None)),
    'message': getattr(source_band, 'message', ''),
  }
####


def _fingerprint_source_band(source_band: Any) -> Any:
  if source_band is None:
    return None
  ####
  return {
    'reference': _fingerprint_source_band_reference(source_band),
    'reflection_anchor_verified': getattr(
      source_band,
      'reflection_anchor_verified',
      None,
    ),
    'alternating_seam_verified': getattr(
      source_band,
      'alternating_seam_verified',
      None,
    ),
    'centerline_source_states': _fingerprint_states(
      getattr(source_band, 'centerline_source_states', ())
    ),
    'outer_source_states': _fingerprint_states(
      getattr(source_band, 'outer_source_states', ())
    ),
    'centerline_total_pressure_Pa': _fingerprint_scalars(
      getattr(source_band, 'centerline_total_pressure_Pa', ())
    ),
    'outer_total_pressure_Pa': _fingerprint_scalars(
      getattr(source_band, 'outer_total_pressure_Pa', ())
    ),
    'outer_seed_state': _fingerprint_state(
      getattr(source_band, 'outer_seed_state', None)
    ),
    'outer_seed_total_pressure_Pa': getattr(
      source_band,
      'outer_seed_total_pressure_Pa',
      None,
    ),
    'ambient_pressure_Pa': getattr(source_band, 'ambient_pressure_Pa', None),
    'centerline_results': _fingerprint_point_results(
      getattr(source_band, 'centerline_results', ())
    ),
    'point_results': _fingerprint_point_results(
      getattr(source_band, 'point_results', ())
    ),
    'ambient_boundary': _fingerprint_ambient_boundary(
      getattr(source_band, 'ambient_boundary', None)
    ),
    'topology': _fingerprint_topology(getattr(source_band, 'topology', None)),
    'target_centerline_y_m': getattr(source_band, 'target_centerline_y_m', None),
    'target_centerline_flow_angle_rad': getattr(
      source_band,
      'target_centerline_flow_angle_rad',
      None,
    ),
    'position_tolerance_m': getattr(source_band, 'position_tolerance_m', None),
    'trace_forward_tolerance_m': getattr(
      source_band,
      'trace_forward_tolerance_m',
      None,
    ),
    'invariant_tolerance': getattr(source_band, 'invariant_tolerance', None),
    'pressure_tolerance': getattr(source_band, 'pressure_tolerance', None),
    'incoming_handoff': _fingerprint_handoff(
      getattr(source_band, 'incoming_handoff', ())
    ),
    'ambient_pressure_target': (
      None
      if getattr(source_band, 'ambient_pressure_target', None) is None
      else {
        'source_id': getattr(
          source_band.ambient_pressure_target,
          'source_id',
          None,
        ),
        'source_closure_fingerprint': getattr(
          source_band.ambient_pressure_target,
          'source_closure_fingerprint',
          None,
        ),
        'source_proposal_fingerprint': getattr(
          source_band.ambient_pressure_target,
          'source_proposal_fingerprint',
          None,
        ),
      }
    ),
    'ambient_pressure_target_geometry_consumed': getattr(
      source_band,
      'ambient_pressure_target_geometry_consumed',
      None,
    ),
    'message': getattr(source_band, 'message', ''),
  }
####


def _fingerprint_shock_curve(curve: Any) -> Any:
  if curve is None:
    return None
  ####
  return {
    'status': _fingerprint_enum(getattr(curve, 'status', None)),
    'upstream_states': _fingerprint_states(
      getattr(curve, 'upstream_states', ())
    ),
    'downstream_states': _fingerprint_states(
      getattr(curve, 'downstream_states', ())
    ),
    'shock_points_m': _fingerprint_points(
      getattr(curve, 'shock_points_m', ())
    ),
    'shock_angles_rad': _fingerprint_scalars(
      getattr(curve, 'shock_angles_rad', ())
    ),
    'beta_rad': _fingerprint_scalars(getattr(curve, 'beta_rad', ())),
    'target_downstream_flow_angles_rad': _fingerprint_scalars(
      getattr(curve, 'target_downstream_flow_angles_rad', ())
    ),
    'upstream_static_pressure_Pa': _fingerprint_scalars(
      getattr(curve, 'upstream_static_pressure_Pa', ())
    ),
    'upstream_total_pressure_Pa': _fingerprint_scalars(
      getattr(curve, 'upstream_total_pressure_Pa', ())
    ),
    'downstream_static_pressure_Pa': _fingerprint_scalars(
      getattr(curve, 'downstream_static_pressure_Pa', ())
    ),
    'downstream_total_pressure_Pa': _fingerprint_scalars(
      getattr(curve, 'downstream_total_pressure_Pa', ())
    ),
    'shock_jump_mass_residuals': _fingerprint_scalars(
      getattr(curve, 'shock_jump_mass_residuals', ())
    ),
    'shock_jump_momentum_residuals': _fingerprint_scalars(
      getattr(curve, 'shock_jump_momentum_residuals', ())
    ),
    'shock_jump_energy_residuals': _fingerprint_scalars(
      getattr(curve, 'shock_jump_energy_residuals', ())
    ),
    'tangent_residuals_rad': _fingerprint_scalars(
      getattr(curve, 'tangent_residuals_rad', ())
    ),
    'orientations': tuple(
      _fingerprint_enum(value)
      for value in getattr(curve, 'orientations', ())
    ),
    'orientation': _fingerprint_enum(getattr(curve, 'orientation', None)),
    'maximum_shock_jump_residual': getattr(
      curve,
      'maximum_shock_jump_residual',
      None,
    ),
    'maximum_tangent_residual_rad': getattr(
      curve,
      'maximum_tangent_residual_rad',
      None,
    ),
    'residual_tolerance': getattr(curve, 'residual_tolerance', None),
    'shock_angle_tolerance_rad': getattr(
      curve,
      'shock_angle_tolerance_rad',
      None,
    ),
    'canonical_free_boundary_verified': getattr(
      curve,
      'canonical_free_boundary_verified',
      None,
    ),
    'canonical_euler_verified': getattr(
      curve,
      'canonical_euler_verified',
      None,
    ),
    'physical_closure_verified': getattr(
      curve,
      'physical_closure_verified',
      None,
    ),
    'zero_strength_endpoints_allowed': getattr(
      curve,
      'zero_strength_endpoints_allowed',
      None,
    ),
    'message': getattr(curve, 'message', ''),
  }
####


def _fingerprint_legacy_shock(shock: Any) -> Any:
  if shock is None:
    return None
  ####
  return {
    'status': _fingerprint_enum(getattr(shock, 'status', None)),
    'shock_points_m': _fingerprint_points(
      getattr(shock, 'shock_points_m', ())
    ),
    'upstream_states': _fingerprint_states(
      getattr(shock, 'upstream_states', ())
    ),
    'downstream_states': _fingerprint_states(
      getattr(shock, 'downstream_states', ())
    ),
    'upstream_total_pressure_Pa': _fingerprint_scalars(
      getattr(shock, 'upstream_total_pressure_Pa', ())
    ),
    'downstream_total_pressure_Pa': _fingerprint_scalars(
      getattr(shock, 'downstream_total_pressure_Pa', ())
    ),
    'shock_angle_residuals_rad': _fingerprint_scalars(
      getattr(shock, 'shock_angle_residuals_rad', ())
    ),
    'maximum_shock_angle_residual_rad': getattr(
      shock,
      'maximum_shock_angle_residual_rad',
      None,
    ),
    'message': getattr(shock, 'message', ''),
  }
####


def _fingerprint_legacy_ambient_march(march: Any) -> Any:
  if march is None:
    return None
  ####
  return {
    'status': _fingerprint_enum(getattr(march, 'status', None)),
    'ambient_pressure_Pa': getattr(march, 'ambient_pressure_Pa', None),
    'boundary_samples': _fingerprint_boundary_samples(
      getattr(march, 'boundary_samples', ())
    ),
    'ambient_boundary': _fingerprint_ambient_boundary(
      getattr(march, 'ambient_boundary', None)
    ),
    'incoming_k_plus_residuals': _fingerprint_scalars(
      getattr(march, 'incoming_k_plus_residuals', ())
    ),
    'attachment_relative_pressure_residual': getattr(
      march,
      'attachment_relative_pressure_residual',
      None,
    ),
    'maximum_geometry_residual_m': getattr(
      march,
      'maximum_geometry_residual_m',
      None,
    ),
    'maximum_absolute_pressure_residual': getattr(
      march,
      'maximum_absolute_pressure_residual',
      None,
    ),
    'maximum_absolute_invariant_residual': getattr(
      march,
      'maximum_absolute_invariant_residual',
      None,
    ),
    'physical_closure_verified': getattr(
      march,
      'physical_closure_verified',
      None,
    ),
    'message': getattr(march, 'message', ''),
  }
####


def _fingerprint_legacy_attachment(attachment: Any) -> Any:
  if attachment is None:
    return None
  ####
  return {
    'status': _fingerprint_enum(getattr(attachment, 'status', None)),
    'shock': _fingerprint_legacy_shock(getattr(attachment, 'shock', None)),
    'ambient_march': _fingerprint_legacy_ambient_march(
      getattr(attachment, 'ambient_march', None)
    ),
    'ambient_pressure_Pa': getattr(attachment, 'ambient_pressure_Pa', None),
    'outer_downstream_flow_angle_rad': getattr(
      attachment,
      'outer_downstream_flow_angle_rad',
      None,
    ),
    'outer_flow_angle_bracket': getattr(
      attachment,
      'outer_flow_angle_bracket',
      None,
    ),
    'attachment_pressure_residual': getattr(
      attachment,
      'attachment_pressure_residual',
      None,
    ),
    'shooting_iterations': getattr(attachment, 'shooting_iterations', None),
    'zero_strength_attachment': getattr(
      attachment,
      'zero_strength_attachment',
      None,
    ),
    'continuation_law': getattr(attachment, 'continuation_law', None),
    'compression_amplitude_rad': getattr(
      attachment,
      'compression_amplitude_rad',
      None,
    ),
    'message': getattr(attachment, 'message', ''),
  }
####


def _fingerprint_post_shock_field(field: Any) -> Any:
  if field is None:
    return None
  ####
  topology = getattr(field, 'topology', None)
  return {
    'status': _fingerprint_enum(getattr(field, 'status', None)),
    'characteristic_layer_count': getattr(
      field,
      'characteristic_layer_count',
      None,
    ),
    'node_count': len(getattr(field, 'nodes', ())),
    'cell_count': len(getattr(field, 'cells', ())),
    'topology': _fingerprint_topology(topology),
    'shock_boundary_points_m': _fingerprint_points(
      getattr(field, 'shock_boundary_points_m', ())
    ),
    'ambient_boundary_points_m': _fingerprint_points(
      getattr(field, 'ambient_boundary_points_m', ())
    ),
    'centerline_boundary_points_m': _fingerprint_points(
      getattr(field, 'centerline_boundary_points_m', ())
    ),
    'centerline_boundary_states': _fingerprint_states(
      getattr(field, 'centerline_boundary_states', ())
    ),
    'centerline_boundary_total_pressure_Pa': _fingerprint_scalars(
      getattr(field, 'centerline_boundary_total_pressure_Pa', ())
    ),
    'ambient_boundary': _fingerprint_ambient_boundary(
      getattr(field, 'ambient_boundary', None)
    ),
    'maximum_geometry_residual_m': getattr(
      field,
      'maximum_geometry_residual_m',
      None,
    ),
    'maximum_absolute_invariant_residual': getattr(
      field,
      'maximum_absolute_invariant_residual',
      None,
    ),
    'minimum_post_shock_total_pressure_ratio': getattr(
      field,
      'minimum_post_shock_total_pressure_ratio',
      None,
    ),
    'maximum_post_shock_total_pressure_ratio': getattr(
      field,
      'maximum_post_shock_total_pressure_ratio',
      None,
    ),
    'characteristic_family_orientation_verified': getattr(
      field,
      'characteristic_family_orientation_verified',
      None,
    ),
    'incoming_handoff_states': _fingerprint_states(
      getattr(field, 'incoming_handoff_states', ())
    ),
    'incoming_handoff_total_pressure_Pa': _fingerprint_scalars(
      getattr(field, 'incoming_handoff_total_pressure_Pa', ())
    ),
    'upstream_shock_boundary_states': _fingerprint_states(
      getattr(field, 'upstream_shock_boundary_states', ())
    ),
    'upstream_shock_boundary_total_pressure_Pa': _fingerprint_scalars(
      getattr(field, 'upstream_shock_boundary_total_pressure_Pa', ())
    ),
    'post_shock_boundary_states': _fingerprint_states(
      getattr(field, 'post_shock_boundary_states', ())
    ),
    'post_shock_boundary_total_pressure_Pa': _fingerprint_scalars(
      getattr(field, 'post_shock_boundary_total_pressure_Pa', ())
    ),
    'zero_strength_shock_start_allowed': getattr(
      field,
      'zero_strength_shock_start_allowed',
      None,
    ),
    'zero_strength_shock_endpoints_allowed': getattr(
      field,
      'zero_strength_shock_endpoints_allowed',
      None,
    ),
    'message': getattr(field, 'message', ''),
  }
####


def _fingerprint_legacy_field_result(field_result: Any) -> Any:
  if field_result is None:
    return None
  ####
  axis_shoot = getattr(field_result, 'axis_closure_shoot', None)
  return {
    'status': _fingerprint_enum(getattr(field_result, 'status', None)),
    'field': _fingerprint_post_shock_field(
      getattr(field_result, 'field', None)
    ),
    'ambient_attachment': _fingerprint_legacy_attachment(
      getattr(field_result, 'ambient_attachment', None)
    ),
    'axis_closure_shoot': (
      None
      if axis_shoot is None
      else {
        'status': _fingerprint_enum(getattr(axis_shoot, 'status', None)),
        'selected_trial_index': getattr(axis_shoot, 'selected_trial_index', None),
        'selected_outer_flow_angle_rad': getattr(
          axis_shoot,
          'selected_outer_flow_angle_rad',
          None,
        ),
        'closure_residual': getattr(axis_shoot, 'closure_residual', None),
        'shooting_iterations': getattr(axis_shoot, 'shooting_iterations', None),
        'trial_count': len(getattr(axis_shoot, 'trials', ())),
        'message': getattr(axis_shoot, 'message', ''),
      }
    ),
    'message': getattr(field_result, 'message', ''),
  }
####


def _fingerprint_alternating_physical_field(field: Any) -> Any:
  if field is None:
    return None
  ####
  return {
    'status': _fingerprint_enum(getattr(field, 'status', None)),
    'field_result': _fingerprint_legacy_field_result(
      getattr(field, 'field_result', None)
    ),
    'start_point_m': getattr(field, 'start_point_m', None),
    'outer_source_index': getattr(field, 'outer_source_index', None),
    'compression_amplitude_rad': getattr(
      field,
      'compression_amplitude_rad',
      None,
    ),
    'sample_count': getattr(field, 'sample_count', None),
    'outer_flow_angle_bracket': getattr(
      field,
      'outer_flow_angle_bracket',
      None,
    ),
    'incoming_handoff': _fingerprint_handoff(
      getattr(field, 'incoming_handoff', ())
    ),
    'continuation_law': getattr(field, 'continuation_law', None),
    'attachment_source': getattr(field, 'attachment_source', None),
    'use_trace_referenced_profile': getattr(
      field,
      'use_trace_referenced_profile',
      None,
    ),
    'compression_envelope_skew': getattr(
      field,
      'compression_envelope_skew',
      None,
    ),
    'position_tolerance_m': getattr(field, 'position_tolerance_m', None),
    'shock_angle_tolerance_rad': getattr(
      field,
      'shock_angle_tolerance_rad',
      None,
    ),
    'message': getattr(field, 'message', ''),
  }
####


def _fingerprint_alternating_physical_field_summary(field: Any) -> Any:
  """Capture bounded identity data for a non-selected first-cell trial.

  Retained first-cell searches can contain many failed trials, each with a
  complete physical-field object.  A closure lineage fingerprint needs to
  distinguish those trials without serializing every node, cell, and boundary
  sample in every one of them.  The selected trial still receives the full
  fingerprint; this summary is for the other retained trials only.
  """

  if field is None:
    return None
  ####
  raw_field = getattr(field, 'field', None)
  field_result = getattr(field, 'field_result', None)
  return {
    'status': _fingerprint_enum(getattr(field, 'status', None)),
    'start_point_m': getattr(field, 'start_point_m', None),
    'outer_source_index': getattr(field, 'outer_source_index', None),
    'compression_amplitude_rad': getattr(
      field,
      'compression_amplitude_rad',
      None,
    ),
    'sample_count': getattr(field, 'sample_count', None),
    'field_status': _fingerprint_enum(getattr(field_result, 'status', None)),
    'field_node_count': len(getattr(raw_field, 'nodes', ())),
    'field_cell_count': len(getattr(raw_field, 'cells', ())),
    'shock_boundary_point_count': len(
      getattr(raw_field, 'shock_boundary_points_m', ())
    ),
    'converged': getattr(field, 'converged', None),
    'physical_closure_verified': getattr(
      field,
      'physical_closure_verified',
      None,
    ),
    'state_sampling_available': getattr(
      field,
      'state_sampling_available',
      None,
    ),
    'upstream_coupling_verified': getattr(
      field,
      'upstream_coupling_verified',
      None,
    ),
    'message': getattr(field, 'message', ''),
  }
####


def _fingerprint_first_cell(
  result: Any,
  *,
  include_trial_fields: bool = True,
  include_selected_field: bool = True,
) -> Any:
  if result is None:
    return None
  ####
  trials = []
  for trial in getattr(result, 'trials', ()):
    trials.append({
      'compression_amplitude_rad': getattr(
        trial,
        'compression_amplitude_rad',
        None,
      ),
      'physical_field': (
        _fingerprint_alternating_physical_field(
          getattr(trial, 'physical_field', None)
        )
        if include_trial_fields
        else _fingerprint_alternating_physical_field_summary(
          getattr(trial, 'physical_field', None)
        )
      ),
      'endpoint_m': getattr(trial, 'endpoint_m', None),
      'residual_m': getattr(trial, 'residual_m', None),
      'message': getattr(trial, 'message', ''),
    })
  ####
  return {
    'status': _fingerprint_enum(getattr(result, 'status', None)),
    'outer_source_index': getattr(result, 'outer_source_index', None),
    'target_centerline_index': getattr(
      result,
      'target_centerline_index',
      None,
    ),
    'target_centerline_point_m': getattr(
      result,
      'target_centerline_point_m',
      None,
    ),
    'compression_amplitude_bracket': getattr(
      result,
      'compression_amplitude_bracket',
      None,
    ),
    'selected_trial_index': getattr(result, 'selected_trial_index', None),
    'selected_compression_amplitude_rad': getattr(
      result,
      'selected_compression_amplitude_rad',
      None,
    ),
    'selected_physical_field': (
      _fingerprint_alternating_physical_field(
        getattr(result, 'selected_physical_field', None)
      )
      if include_selected_field
      else _fingerprint_alternating_physical_field_summary(
        getattr(result, 'selected_physical_field', None)
      )
    ),
    'closure_residual_m': getattr(result, 'closure_residual_m', None),
    'shooting_iterations': getattr(result, 'shooting_iterations', None),
    'trials': tuple(trials),
    'bracket_scan_sample_count': getattr(
      result,
      'bracket_scan_sample_count',
      None,
    ),
    'compression_envelope_skew': getattr(
      result,
      'compression_envelope_skew',
      None,
    ),
    'use_trace_referenced_profile': getattr(
      result,
      'use_trace_referenced_profile',
      None,
    ),
    'message': getattr(result, 'message', ''),
  }
####


def _fingerprint_global_remesh_header(result: Any) -> Any:
  if result is None:
    return None
  ####
  return {
    'status': _fingerprint_enum(getattr(result, 'status', None)),
    'selected_attempt_index': getattr(result, 'selected_attempt_index', None),
    'selected_residual_m': getattr(result, 'selected_residual_m', None),
    'outer_source_indices': tuple(
      getattr(result, 'outer_source_indices', ())
    ),
    'target_centerline_indices': tuple(
      getattr(result, 'target_centerline_indices', ())
    ),
    'compression_envelope_skews': tuple(
      getattr(result, 'compression_envelope_skews', ())
    ),
    'use_trace_referenced_profile': getattr(
      result,
      'use_trace_referenced_profile',
      None,
    ),
    'message': getattr(result, 'message', ''),
  }
####


def _fingerprint_global_remesh(result: Any) -> Any:
  if result is None:
    return None
  ####
  attempts = []
  selected_attempt_index = getattr(result, 'selected_attempt_index', None)
  for attempt_index, attempt in enumerate(getattr(result, 'attempts', ())):
    attempts.append({
      'outer_source_index': getattr(attempt, 'outer_source_index', None),
      'target_centerline_index': getattr(
        attempt,
        'target_centerline_index',
        None,
      ),
      'compression_envelope_skew': getattr(
        attempt,
        'compression_envelope_skew',
        None,
      ),
      'first_cell_result': _fingerprint_first_cell(
        getattr(attempt, 'first_cell_result', None),
        include_trial_fields=attempt_index == selected_attempt_index,
        include_selected_field=attempt_index == selected_attempt_index,
      ),
    })
  ####
  return {
    'header': _fingerprint_global_remesh_header(result),
    'source_band': _fingerprint_source_band(
      getattr(result, 'source_band', None)
    ),
    'attempts': tuple(attempts),
  }
####


def _fingerprint_global_euler(result: Any) -> Any:
  if result is None:
    return None
  ####
  return {
    'status': _fingerprint_enum(getattr(result, 'status', None)),
    'global_remesh': _fingerprint_global_remesh_header(
      getattr(result, 'global_remesh', None)
    ),
    'selected_attempt_index': getattr(result, 'selected_attempt_index', None),
    'outer_source_index': getattr(result, 'outer_source_index', None),
    'target_centerline_index': getattr(
      result,
      'target_centerline_index',
      None,
    ),
    'initial_shock_points_m': _fingerprint_points(
      getattr(result, 'initial_shock_points_m', ())
    ),
    'remeshed_shock_points_m': _fingerprint_points(
      getattr(result, 'remeshed_shock_points_m', ())
    ),
    'shock_boundary': _fingerprint_shock_curve(
      getattr(result, 'shock_boundary', None)
    ),
    'physical_field': _fingerprint_post_shock_field(
      None
      if getattr(result, 'physical_field', None) is None
      else getattr(result.physical_field, 'field', None)
    ),
    'physical_field_result': (
      None
      if getattr(result, 'physical_field', None) is None
      else {
        'status': _fingerprint_enum(
          getattr(result.physical_field, 'status', None)
        ),
        'ambient_pressure_Pa': getattr(
          result.physical_field,
          'ambient_pressure_Pa',
          None,
        ),
        'entropy_residuals': _fingerprint_scalars(
          getattr(result.physical_field, 'entropy_residuals', ())
        ),
        'maximum_entropy_residual': getattr(
          result.physical_field,
          'maximum_entropy_residual',
          None,
        ),
        'shock_boundary_verified': getattr(
          result.physical_field,
          'shock_boundary_verified',
          None,
        ),
        'ambient_boundary_verified': getattr(
          result.physical_field,
          'ambient_boundary_verified',
          None,
        ),
        'entropy_lineage_verified': getattr(
          result.physical_field,
          'entropy_lineage_verified',
          None,
        ),
        'physical_field_verified': getattr(
          result.physical_field,
          'physical_field_verified',
          None,
        ),
        'shock_boundary': _fingerprint_shock_curve(
          getattr(result.physical_field, 'shock_boundary', None)
        ),
        'ambient_march': _fingerprint_legacy_ambient_march(
          getattr(result.physical_field, 'ambient_march', None)
        ),
        'message': getattr(result.physical_field, 'message', ''),
      }
    ),
    'source_frontier_state': _fingerprint_state(
      getattr(result, 'source_frontier_state', None)
    ),
    'source_frontier_total_pressure_Pa': getattr(
      result,
      'source_frontier_total_pressure_Pa',
      None,
    ),
    'source_frontier_verified': getattr(
      result,
      'source_frontier_verified',
      None,
    ),
    'first_endpoint_tangent_residual_rad': getattr(
      result,
      'first_endpoint_tangent_residual_rad',
      None,
    ),
    'last_endpoint_tangent_residual_rad': getattr(
      result,
      'last_endpoint_tangent_residual_rad',
      None,
    ),
    'message': getattr(result, 'message', ''),
  }
####


def _fingerprint_downstream_boundary(boundary: Any) -> Any:
  if boundary is None:
    return None
  ####
  return {
    'status': _fingerprint_enum(getattr(boundary, 'status', None)),
    'model': getattr(boundary, 'model', None),
    'boundary_points_m': _fingerprint_points(
      getattr(boundary, 'boundary_points_m', ())
    ),
    'boundary_states': _fingerprint_states(
      getattr(boundary, 'boundary_states', ())
    ),
    'boundary_total_pressure_Pa': _fingerprint_scalars(
      getattr(boundary, 'boundary_total_pressure_Pa', ())
    ),
    'boundary_static_pressure_Pa': _fingerprint_scalars(
      getattr(boundary, 'boundary_static_pressure_Pa', ())
    ),
    'pressure_residuals': _fingerprint_scalars(
      getattr(boundary, 'pressure_residuals', ())
    ),
    'tangent_residuals': _fingerprint_scalars(
      getattr(boundary, 'tangent_residuals', ())
    ),
    'coordinate_residuals_m': _fingerprint_scalars(
      getattr(boundary, 'coordinate_residuals_m', ())
    ),
    'solver_owned': getattr(boundary, 'solver_owned', None),
    'boundary_condition_verified': getattr(
      boundary,
      'boundary_condition_verified',
      None,
    ),
    'mixed_regime_field_verified': getattr(
      boundary,
      'mixed_regime_field_verified',
      None,
    ),
    'position_tolerance_m': getattr(boundary, 'position_tolerance_m', None),
    'residual_tolerance': getattr(boundary, 'residual_tolerance', None),
    'ambient_pressure_Pa': getattr(boundary, 'ambient_pressure_Pa', None),
    'ambient_pressure_profile_Pa': _fingerprint_scalars(
      getattr(boundary, 'ambient_pressure_profile_Pa', ())
    ),
    'ambient_pressure_target_source': getattr(
      boundary,
      'ambient_pressure_target_source',
      None,
    ),
    'ambient_pressure_target_consumed': getattr(
      boundary,
      'ambient_pressure_target_consumed',
      None,
    ),
    'ambient_pressure_target_geometry_consumed': getattr(
      boundary,
      'ambient_pressure_target_geometry_consumed',
      None,
    ),
    'message': getattr(boundary, 'message', ''),
  }
####


def _fingerprint_audit(audit: Any, *, depth: int = 0) -> Any:
  if audit is None:
    return None
  ####
  scalar_names = (
    'status',
    'operator_id',
    'solver_status',
    'result_status',
    'boundary_status',
    'model',
    'converged',
    'local_consistency_verified',
    'local_euler_consistency_verified',
    'physical_closure_verified',
    'source_field_verified',
    'selected_attempt_verified',
    'initial_geometry_verified',
    'remeshed_geometry_verified',
    'source_frontier_verified',
    'endpoint_tangents_verified',
    'upstream_sampling_verified',
    'incoming_handoff_verified',
    'shock_boundary_verified',
    'ambient_boundary_verified',
    'physical_field_verified',
    'entropy_lineage_verified',
    'cell_euler_residuals_verified',
    'chain_promotion_blocked',
    'production_claim_allowed',
    'fidelity_isolation_verified',
    'source_frontier_sampling_verified',
    'model_verified',
    'status_verified',
    'solver_owned_verified',
    'sample_geometry_verified',
    'pressure_lineage_verified',
    'tangent_lineage_verified',
    'reported_residuals_verified',
    'research_only_verified',
    'ambient_pressure_Pa',
    'shock_sample_count',
    'field_cell_count',
    'source_frontier_sample_count',
    'source_frontier_x_m',
    'maximum_source_frontier_state_residual',
    'maximum_source_frontier_static_pressure_residual_Pa',
    'maximum_source_frontier_total_pressure_residual_Pa',
    'first_endpoint_tangent_residual_rad',
    'last_endpoint_tangent_residual_rad',
    'maximum_shock_jump_mass_residual',
    'maximum_shock_jump_momentum_residual',
    'maximum_shock_jump_energy_residual',
    'maximum_cell_euler_residual',
    'maximum_coordinate_residual_m',
    'maximum_static_pressure_residual_Pa',
    'maximum_pressure_residual',
    'maximum_tangent_residual',
  )
  payload = {
    name: _fingerprint_enum(getattr(audit, name, None))
    for name in scalar_names
    if hasattr(audit, name)
  }
  payload['ambient_pressure_profile_Pa'] = _fingerprint_scalars(
    getattr(audit, 'ambient_pressure_profile_Pa', ())
  )
  payload['message'] = getattr(audit, 'message', '')
  if depth < 1:
    for name in ('source_measurement', 'field_euler_measurement'):
      nested = getattr(audit, name, None)
      if nested is not None:
        payload[name] = _fingerprint_audit(nested, depth=depth + 1)
      ####
    ####
  ####
  return payload
####


def _fingerprint_digest(payload: Any) -> str:
  serialized = json.dumps(
    payload,
    sort_keys=True,
    separators=(',', ':'),
    ensure_ascii=True,
    default=str,
  )
  return sha256(serialized.encode('utf-8')).hexdigest()
####


def moc_reflected_domain_global_physical_closure_fingerprint(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
) -> str:
  """Return the stable identity of a closure before promotion evidence.

  Promotion metadata and the human-readable top-level message are
  intentionally not part of this identity.  The retained solver outputs,
  independent audit scalars, local gate inputs, and entropy residual are
  included so binding evidence to a different field or altered local result
  fails closed.  The identity is assembled from primitive result fields
  rather than nested ``as_report`` calls: reports may traverse every cell and
  recompute expensive closure gates, while a lineage fingerprint must remain
  cheap enough to use inside bounded continuation searches.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    raise TypeError(
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult'
    )
  ####
  payload = {
    'status': closure.status.value,
    'source_band': _fingerprint_source_band(closure.source_band),
    'global_remesh': _fingerprint_global_remesh(closure.global_remesh),
    'global_euler': _fingerprint_global_euler(closure.global_euler),
    'downstream_boundary': _fingerprint_downstream_boundary(
      closure.downstream_boundary
    ),
    'downstream_boundary_audit': _fingerprint_audit(
      closure.downstream_boundary_audit
    ),
    'streamline_total_pressure_audit': (
      None
      if closure.streamline_total_pressure_audit is None
      else closure.streamline_total_pressure_audit.as_report()
    ),
    'global_audit': _fingerprint_audit(closure.global_audit),
    'field_audit': _fingerprint_audit(closure.field_audit),
    'local_gates': {
      'source_frontier_verified': closure.source_frontier_verified,
      'incoming_handoff_verified': closure.incoming_handoff_verified,
      'downstream_boundary_closure_verified': (
        closure.downstream_boundary_closure_verified
      ),
      'variable_entropy_transport_verified': (
        closure.variable_entropy_transport_verified
      ),
      'maximum_entropy_lineage_residual': (
        closure.maximum_entropy_lineage_residual
      ),
      'streamline_total_pressure_audit': (
        None
        if closure.streamline_total_pressure_audit is None
        else closure.streamline_total_pressure_audit.as_report()
      ),
      'cell_euler_residuals_verified': closure.cell_euler_residuals_verified,
      'source_pressure_target_source': closure.source_pressure_target_source,
      'source_pressure_target_consumed': closure.source_pressure_target_consumed,
      'source_pressure_target_geometry_consumed': (
        closure.source_pressure_target_geometry_consumed
      ),
    },
  }
  return _fingerprint_digest(payload)
####


def _build_source_band_pressure_target(
  source_band: MocReflectedDomainAlternatingSourceResult,
  overlay_target: MocPhysicalFieldEulerBoundaryPressureTarget,
) -> MocPhysicalFieldEulerBoundaryPressureTarget:
  """Extend a downstream pressure overlay over the source-band station frame."""

  from exhaust_plume.models.moc.physical_field_euler_reconciliation import (
    MocPhysicalFieldEulerBoundaryPressureTarget,
    compose_moc_physical_field_euler_boundary_pressure_target,
  )

  if not source_band.source_field_verified:
    raise ValueError('source-band pressure target requires a verified source field')
  ####
  seed_state = source_band.outer_seed_state
  seed_total_pressure = source_band.outer_seed_total_pressure_Pa
  boundary = source_band.ambient_boundary
  if seed_state is None or seed_total_pressure is None or boundary is None:
    raise ValueError('source band retained no complete ambient pressure frame')
  ####
  seed_static_pressure = seed_total_pressure / (
    1.0 + 0.5 * (seed_state.gamma - 1.0) * seed_state.mach**2
  ) ** (seed_state.gamma / (seed_state.gamma - 1.0))
  base_target = MocPhysicalFieldEulerBoundaryPressureTarget(
    x_stations_m=(
      seed_state.x_m,
      *tuple(point[0] for point in boundary.points_m),
    ),
    static_pressure_Pa=(seed_static_pressure, *boundary.static_pressure_Pa),
    source_id=(
      'global-physical-closure:source-band-base:'
      f'{overlay_target.source_id}'
    ),
    boundary_points_m=(
      (seed_state.x_m, seed_state.y_m),
      *tuple(boundary.points_m),
    ),
    tangent_rad=(seed_state.theta_rad, *tuple(
      state.theta_rad for state in boundary.states
    )),
  )
  return compose_moc_physical_field_euler_boundary_pressure_target(
    base_target,
    overlay_target,
    source_id=(
      'global-physical-closure:source-band-overlay:'
      f'{overlay_target.source_id}'
    ),
    seam_pressure_tolerance_fraction=0.25,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalPhysicalClosureResult:
  """A globally coupled local physical closure with explicit claim gates."""

  status: MocReflectedDomainGlobalPhysicalClosureStatus
  source_band: MocReflectedDomainAlternatingSourceResult | None
  global_remesh: MocReflectedDomainGlobalShockRemeshResult | None
  global_euler: MocReflectedDomainGlobalEulerShockBoundaryResult | None
  global_audit: Any | None = None
  field_audit: Any | None = None
  streamline_total_pressure_audit: Any | None = None
  source_frontier_verified: bool = False
  incoming_handoff_verified: bool = False
  variable_entropy_transport_verified: bool = False
  maximum_entropy_lineage_residual: float | None = None
  cell_euler_residuals_verified: bool = False
  canonical_free_boundary_verified: bool = False
  canonical_euler_verified: bool = False
  refinement_verified: bool = False
  external_validation_verified: bool = False
  message: str = ''
  promotion_evidence: MocReflectedDomainPromotionEvidence | None = None
  downstream_boundary: MocReflectedDomainDownstreamBoundaryResult | None = None
  downstream_boundary_audit: Any | None = None
  source_pressure_target_source: str | None = None
  source_pressure_target_consumed: bool = False
  source_pressure_target_geometry_consumed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocReflectedDomainGlobalPhysicalClosureStatus):
      raise TypeError(
        'status must be a MocReflectedDomainGlobalPhysicalClosureStatus'
      )
    ####
    if self.source_band is not None and not isinstance(
      self.source_band,
      MocReflectedDomainAlternatingSourceResult,
    ):
      raise TypeError('source_band must be a MocReflectedDomainAlternatingSourceResult or None')
    ####
    if self.global_remesh is not None and not isinstance(
      self.global_remesh,
      MocReflectedDomainGlobalShockRemeshResult,
    ):
      raise TypeError('global_remesh must be a MocReflectedDomainGlobalShockRemeshResult or None')
    ####
    if self.global_euler is not None and not isinstance(
      self.global_euler,
      MocReflectedDomainGlobalEulerShockBoundaryResult,
    ):
      raise TypeError(
        'global_euler must be a MocReflectedDomainGlobalEulerShockBoundaryResult or None'
      )
    ####
    if self.downstream_boundary is not None and not isinstance(
      self.downstream_boundary,
      MocReflectedDomainDownstreamBoundaryResult,
    ):
      raise TypeError(
        'downstream_boundary must be a '
        'MocReflectedDomainDownstreamBoundaryResult or None'
      )
    ####
    selected_model = _selected_downstream_continuation_law(self.global_remesh)
    if (
      self.downstream_boundary is not None
      and selected_model != 'unavailable'
      and self.downstream_boundary.model != selected_model
    ):
      raise ValueError(
        'downstream_boundary model must match the selected continuation law'
      )
    ####
    for name in (
      'source_frontier_verified',
      'incoming_handoff_verified',
      'variable_entropy_transport_verified',
      'cell_euler_residuals_verified',
      'canonical_free_boundary_verified',
      'canonical_euler_verified',
      'refinement_verified',
      'external_validation_verified',
      'source_pressure_target_consumed',
      'source_pressure_target_geometry_consumed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.source_pressure_target_source is not None:
      source = str(self.source_pressure_target_source)
      if not source:
        raise ValueError('source_pressure_target_source must be non-empty')
      ####
      object.__setattr__(self, 'source_pressure_target_source', source)
    ####
    if self.promotion_evidence is not None and not isinstance(
      self.promotion_evidence,
      MocReflectedDomainPromotionEvidence,
    ):
      raise TypeError(
        'promotion_evidence must be a MocReflectedDomainPromotionEvidence or None'
      )
    ####
    for gate_name, evidence_name in (
      (
        'canonical_free_boundary_verified',
        'canonical_free_boundary_verified',
      ),
      ('canonical_euler_verified', 'canonical_euler_verified'),
      ('refinement_verified', 'refinement_verified'),
      ('external_validation_verified', 'external_validation_verified'),
    ):
      if (
        getattr(self, gate_name)
        and (
          self.promotion_evidence is None
          or not getattr(self.promotion_evidence, evidence_name)
        )
      ):
        raise ValueError(
          f'{gate_name} requires matching promotion evidence'
        )
      ####
    ####
    if self.maximum_entropy_lineage_residual is not None:
      residual = float(self.maximum_entropy_lineage_residual)
      if not isfinite(residual) or residual < 0.0:
        raise ValueError(
          'maximum_entropy_lineage_residual must be finite and nonnegative'
        )
      ####
      object.__setattr__(self, 'maximum_entropy_lineage_residual', residual)
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return self.status is MocReflectedDomainGlobalPhysicalClosureStatus.CONVERGED_GLOBAL_PHYSICAL_CLOSURE
  ####

  @property
  def physical_closure_verified(self) -> bool:
    """Whether all local shock, boundary, entropy, and cell gates passed."""

    global_audit = self.global_audit
    field_audit = self.field_audit
    return bool(
      self.converged
      and self.source_band is not None
      and self.source_band.source_field_verified
      and self.global_euler is not None
      and self.global_euler.converged
      and self.global_euler.physical_closure_verified
      and global_audit is not None
      and global_audit.converged
      and global_audit.local_euler_consistency_verified
      and global_audit.source_frontier_verified
      and global_audit.incoming_handoff_verified
      and global_audit.physical_closure_verified
      and field_audit is not None
      and field_audit.shock_jump_verified
      and field_audit.physical_field_verified
      and field_audit.physical_closure_verified
      and field_audit.cell_euler_residuals_verified
      and self.source_frontier_verified
      and self.incoming_handoff_verified
      and (
        self.source_pressure_target_source is None
        or (
          self.source_pressure_target_consumed
        )
      )
      and self.variable_entropy_transport_verified
      and self.cell_euler_residuals_verified
    )
  ####

  @property
  def streamline_total_pressure_transport_verified(self) -> bool:
    """Whether each bounded post-shock streamline preserves its own p0."""

    audit = self.streamline_total_pressure_audit
    return bool(
      audit is not None
      and audit.total_pressure_transport_verified
    )
  ####

  @property
  def downstream_boundary_model(self) -> str:
    """Return the downstream turn law retained by the selected remesh.

    The current global remesh intentionally carries a bounded compression
    envelope.  Naming that law at the closure boundary prevents a locally
    closed field from being mistaken for a solver-owned reflected/mixed-regime
    downstream condition.
    """

    if self.downstream_boundary is not None:
      return self.downstream_boundary.model
    ####
    return _selected_downstream_continuation_law(self.global_remesh)
  ####

  @property
  def downstream_boundary_closure_verified(self) -> bool:
    """Whether a canonical solver-owned downstream boundary was verified.

    The present global closure retains a research compression-envelope law and
    therefore cannot satisfy this gate.  The property is deliberately
    explicit so a future canonical reflected/mixed-regime implementation must
    add a typed solver-owned boundary result rather than merely renaming the
    existing envelope.
    """

    boundary = self.downstream_boundary
    return bool(boundary is not None and boundary.closure_verified)
  ####

  @property
  def promotion_blockers(self) -> tuple[str, ...]:
    """Return the concrete gates that still block production promotion."""

    blockers: list[str] = []
    if not self.physical_closure_verified:
      blockers.append('local physical closure gates are not all verified')
    ####
    if not self.streamline_total_pressure_transport_verified:
      blockers.append(
        'independent post-shock streamline total-pressure transport is not verified'
      )
    ####
    if not self.downstream_boundary_closure_verified:
      blockers.append(
        'solver-owned downstream boundary closure is not verified; '
        f'current law is {self.downstream_boundary_model}'
      )
    ####
    if not self.canonical_free_boundary_verified:
      blockers.append('canonical reflected free-boundary evidence is not bound')
    ####
    if not self.canonical_euler_verified:
      blockers.append('canonical Euler evidence is not bound')
    ####
    if not self.refinement_verified:
      blockers.append('independent refinement evidence is not bound')
    ####
    if not self.external_validation_verified:
      blockers.append('external validation evidence is not bound')
    ####
    return tuple(blockers)
  ####

  @property
  def production_promotion_gates(self) -> Mapping[str, bool]:
    """Return the gates still required before a product claim."""

    evidence = self.promotion_evidence
    evidence_bound = bool(
      evidence is not None
      and evidence.has_verified_gate
      and evidence.closure_fingerprint
      == moc_reflected_domain_global_physical_closure_fingerprint(self)
    )
    return MappingProxyType({
      'physical_closure_verified': self.physical_closure_verified,
      'streamline_total_pressure_transport_verified': (
        self.streamline_total_pressure_transport_verified
      ),
      'downstream_boundary_closure_verified': (
        self.downstream_boundary_closure_verified
      ),
      'canonical_free_boundary_verified': bool(
        evidence_bound
        and self.canonical_free_boundary_verified
        and evidence.canonical_free_boundary_verified
      ),
      'canonical_euler_verified': bool(
        evidence_bound
        and self.canonical_euler_verified
        and evidence.canonical_euler_verified
      ),
      'refinement_verified': bool(
        evidence_bound
        and self.refinement_verified
        and evidence.refinement_verified
      ),
      'external_validation_verified': bool(
        evidence_bound
        and self.external_validation_verified
        and evidence.external_validation_verified
      ),
    })
  ####

  @property
  def promotion_evidence_bound(self) -> bool:
    evidence = self.promotion_evidence
    return bool(
      evidence is not None
      and evidence.has_verified_gate
      and evidence.closure_fingerprint
      == moc_reflected_domain_global_physical_closure_fingerprint(self)
    )
  ####

  def bind_promotion_evidence(
    self,
    evidence: MocReflectedDomainPromotionEvidence,
  ) -> MocReflectedDomainGlobalPhysicalClosureResult:
    """Bind independently produced gate records to this exact closure.

    The local closure must already be physically verified.  A partial evidence
    bundle is allowed so canonical, refinement, and provider validation can be
    completed in separate work packets; all four records are still required
    by ``production_claim_allowed``.
    """

    if not isinstance(evidence, MocReflectedDomainPromotionEvidence):
      raise TypeError(
        'evidence must be a MocReflectedDomainPromotionEvidence'
      )
    ####
    if not self.physical_closure_verified:
      raise ValueError(
        'promotion evidence requires a locally physically verified closure'
      )
    ####
    fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(self)
    if evidence.closure_fingerprint != fingerprint:
      raise ValueError(
        'promotion evidence closure_fingerprint does not match this closure'
      )
    ####
    if not evidence.has_verified_gate:
      raise ValueError(
        'promotion evidence must contain at least one verified gate record'
      )
    ####
    return replace(
      self,
      canonical_free_boundary_verified=evidence.canonical_free_boundary_verified,
      canonical_euler_verified=evidence.canonical_euler_verified,
      refinement_verified=evidence.refinement_verified,
      external_validation_verified=evidence.external_validation_verified,
      promotion_evidence=evidence,
    )
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    return not all(self.production_promotion_gates.values())
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return all(self.production_promotion_gates.values())
  ####

  @property
  def incoming_handoff(self) -> tuple[MocChainBoundarySample, ...]:
    if self.global_euler is None:
      return ()
    ####
    return self.global_euler.incoming_handoff
  ####

  def as_chain_termination_decision(self) -> MocChainTerminationDecision:
    if self.status is MocReflectedDomainGlobalPhysicalClosureStatus.INVALID_INPUT:
      reason = MocChainTerminationReason.INVALID_INPUT
    elif self.physical_closure_verified:
      reason = MocChainTerminationReason.FIDELITY_NOT_ALLOWED
    else:
      reason = MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
    ####
    return MocChainTerminationDecision(
      physical_termination=False,
      reason=reason,
      message=self.message,
      diagnostics={
        'termination_model': 'globally-coupled-reflected-physical-closure',
        'status': self.status.value,
        'physical_closure_verified': self.physical_closure_verified,
        'source_frontier_verified': self.source_frontier_verified,
        'incoming_handoff_verified': self.incoming_handoff_verified,
        'variable_entropy_transport_verified': self.variable_entropy_transport_verified,
        'streamline_total_pressure_transport_verified': (
          self.streamline_total_pressure_transport_verified
        ),
        'streamline_total_pressure_audit': (
          None
          if self.streamline_total_pressure_audit is None
          else self.streamline_total_pressure_audit.as_report()
        ),
        'cell_euler_residuals_verified': self.cell_euler_residuals_verified,
        'source_pressure_target_source': self.source_pressure_target_source,
        'source_pressure_target_consumed': self.source_pressure_target_consumed,
        'source_pressure_target_geometry_consumed': (
          self.source_pressure_target_geometry_consumed
        ),
        'downstream_boundary_closure_verified': (
          self.downstream_boundary_closure_verified
        ),
        'downstream_boundary': (
          None
          if self.downstream_boundary is None
          else self.downstream_boundary.as_report()
        ),
        'downstream_boundary_audit': (
          None
          if self.downstream_boundary_audit is None
          else self.downstream_boundary_audit.as_report()
        ),
        'downstream_boundary_model': self.downstream_boundary_model,
        'promotion_blockers': list(self.promotion_blockers),
        'promotion_evidence_bound': self.promotion_evidence_bound,
        'production_promotion_gates': dict(self.production_promotion_gates),
        'chain_promotion_blocked': self.chain_promotion_blocked,
        'production_claim_allowed': self.production_claim_allowed,
      },
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'physical_closure_verified': self.physical_closure_verified,
      'source_frontier_verified': self.source_frontier_verified,
      'incoming_handoff_verified': self.incoming_handoff_verified,
      'incoming_handoff_sample_count': len(self.incoming_handoff),
      'variable_entropy_transport_verified': self.variable_entropy_transport_verified,
      'maximum_entropy_lineage_residual': self.maximum_entropy_lineage_residual,
      'streamline_total_pressure_transport_verified': (
        self.streamline_total_pressure_transport_verified
      ),
      'streamline_total_pressure_audit': (
        None
        if self.streamline_total_pressure_audit is None
        else self.streamline_total_pressure_audit.as_report()
      ),
      'cell_euler_residuals_verified': self.cell_euler_residuals_verified,
      'source_pressure_target_source': self.source_pressure_target_source,
      'source_pressure_target_consumed': self.source_pressure_target_consumed,
      'source_pressure_target_geometry_consumed': (
        self.source_pressure_target_geometry_consumed
      ),
      'downstream_boundary_closure_verified': (
        self.downstream_boundary_closure_verified
      ),
      'downstream_boundary': (
        None
        if self.downstream_boundary is None
        else self.downstream_boundary.as_report()
      ),
      'downstream_boundary_audit': (
        None
        if self.downstream_boundary_audit is None
        else self.downstream_boundary_audit.as_report()
      ),
      'downstream_boundary_model': self.downstream_boundary_model,
      'promotion_blockers': list(self.promotion_blockers),
      'closure_fingerprint': (
        moc_reflected_domain_global_physical_closure_fingerprint(self)
      ),
      'promotion_evidence_bound': self.promotion_evidence_bound,
      'promotion_evidence': (
        None
        if self.promotion_evidence is None
        else self.promotion_evidence.as_report()
      ),
      'production_promotion_gates': dict(self.production_promotion_gates),
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'global_remesh': None if self.global_remesh is None else self.global_remesh.as_report(),
      'global_euler': None if self.global_euler is None else self.global_euler.as_report(),
      'global_audit': None if self.global_audit is None else self.global_audit.as_report(),
      'field_audit': None if self.field_audit is None else self.field_audit.as_report(),
      'chain_termination_decision': self.as_chain_termination_decision().as_report(),
      'message': self.message,
    }
  ####
####


def _closure_result(
  status: MocReflectedDomainGlobalPhysicalClosureStatus,
  source_band: MocReflectedDomainAlternatingSourceResult | None,
  global_remesh: MocReflectedDomainGlobalShockRemeshResult | None,
  global_euler: MocReflectedDomainGlobalEulerShockBoundaryResult | None,
  *,
  global_audit: Any | None = None,
  field_audit: Any | None = None,
  streamline_total_pressure_audit: Any | None = None,
  source_frontier_verified: bool = False,
  incoming_handoff_verified: bool = False,
  variable_entropy_transport_verified: bool = False,
  maximum_entropy_lineage_residual: float | None = None,
  cell_euler_residuals_verified: bool = False,
  downstream_boundary: MocReflectedDomainDownstreamBoundaryResult | None = None,
  downstream_boundary_audit: Any | None = None,
  source_pressure_target_source: str | None = None,
  source_pressure_target_consumed: bool = False,
  source_pressure_target_geometry_consumed: bool = False,
  message: str,
) -> MocReflectedDomainGlobalPhysicalClosureResult:
  if (
    source_pressure_target_source is None
    and source_band is not None
    and source_band.ambient_pressure_target is not None
  ):
    source_pressure_target_source = source_band.ambient_pressure_target.source_id
    source_pressure_target_consumed = bool(source_band.source_field_verified)
    source_pressure_target_geometry_consumed = bool(
      source_band.ambient_pressure_target_geometry_consumed
    )
  ####
  return MocReflectedDomainGlobalPhysicalClosureResult(
    status=status,
    source_band=source_band,
    global_remesh=global_remesh,
    global_euler=global_euler,
    global_audit=global_audit,
    field_audit=field_audit,
    streamline_total_pressure_audit=streamline_total_pressure_audit,
    source_frontier_verified=source_frontier_verified,
    incoming_handoff_verified=incoming_handoff_verified,
    variable_entropy_transport_verified=variable_entropy_transport_verified,
    maximum_entropy_lineage_residual=maximum_entropy_lineage_residual,
    cell_euler_residuals_verified=cell_euler_residuals_verified,
    downstream_boundary=downstream_boundary,
    downstream_boundary_audit=downstream_boundary_audit,
    source_pressure_target_source=source_pressure_target_source,
    source_pressure_target_consumed=source_pressure_target_consumed,
    source_pressure_target_geometry_consumed=source_pressure_target_geometry_consumed,
    message=message,
  )
####


def _uniform_weak_source(
  result: MocReflectedDomainGlobalEulerShockBoundaryResult,
  invariant_tolerance: float,
  pressure_tolerance: float,
) -> bool:
  """Require an axial uniform incident flow and a weak, two-tip shock."""

  curve = result.shock_boundary
  physical = result.physical_field
  if (
    not result.converged or curve is None or physical is None
    or not curve.zero_strength_endpoints_allowed
    or not physical.entropy_lineage_verified
    or not curve.upstream_states
  ):
    return False
  ####
  reference = curve.upstream_states[0]
  p0 = curve.upstream_total_pressure_Pa[0]
  return all(
    abs(state.theta_rad) <= invariant_tolerance
    and abs(state.mach - reference.mach) <= invariant_tolerance
    and abs(state.gamma - reference.gamma) <= invariant_tolerance
    and _pressure_log_residual(pressure, p0) <= pressure_tolerance
    for state, pressure in zip(
      curve.upstream_states, curve.upstream_total_pressure_Pa, strict=True,
    )
  )
####


def _balanced_weak_shock_points(
  result: MocReflectedDomainGlobalEulerShockBoundaryResult,
  position_tolerance_m: float,
) -> tuple[tuple[float, float], ...] | None:
  """Propose a low-imbalance mesh between the two fixed Mach-wave edges.

  In axial uniform flow, let d be the axial setback from the incident
  C- ray. To leading order the strip width scales with d and the weak
  compression turn with its slope d'. The excess transverse flux across
  a cut therefore scales with d d'. With fixed end setback and zero flux
  excess at both tips, the smallest possible peak |(d d')'| is obtained
  by a triangular d d' profile. Integration gives the normalized d below.

  The return to zero turn is linear in remaining distance. A weak shock's
  entropy jump is cubic in that turn. Spacing the last cuts so this jump
  decays quadratically in grid distance avoids crowding unresolved turns
  at the axis. Only the full sampled jump and cell solves decide whether
  the proposal is usable.
  """

  points = result.remeshed_shock_points_m
  curve = result.shock_boundary
  if curve is None or len(points) < 5:
    return None
  ####
  x0, y0 = points[0]
  ray_dx = 1.0 / tan(curve.upstream_states[0].mu_rad)
  setback = x0 + (y0 - points[-1][1]) * ray_dx - points[-1][0]
  span = points[1][1] - points[-2][1]
  if min(setback, span) <= position_tolerance_m:
    return None
  ####
  trial = list(points)
  for i in range(2, len(points) - 2):
    u = (i - 1) / (len(points) - 3)
    z = 1.0 - (1.0 - u)**(2.0 / 3.0)
    fraction = sqrt(2.0) * z if z <= 0.5 else sqrt(1.0 - 2.0 * (1.0 - z)**2)
    y = points[1][1] - z * span
    trial[i] = (x0 + (y0 - y) * ray_dx - setback * fraction, y)
  ####
  return tuple(trial)
####


def _max_field_balance(
  result: MocReflectedDomainGlobalEulerShockBoundaryResult,
  position_tolerance_m: float,
) -> float:
  """Compare all cells with the solver's own four-equation reconstruction."""

  from exhaust_plume.models.moc.euler_entropy_carry import _cell_euler_residual

  field = None if result.physical_field is None else result.physical_field.field
  if field is None:
    raise ValueError('missing physical field for conservation comparison')
  ####
  samples = field.cell_state_samples(position_tolerance_m=position_tolerance_m)
  if not samples or len(samples) != len(field.cells):
    raise ValueError('incomplete physical field for conservation comparison')
  ####
  return max(
    _cell_euler_residual(vertices, states, tuple(float(p) for p in pressures))
    for vertices, states, pressures in samples
  )
####


def solve_reflected_domain_global_physical_closure(
  source_band: MocReflectedDomainAlternatingSourceResult,
  *,
  outer_source_indices: Sequence[int] | None = None,
  target_centerline_indices: Sequence[int] | None = None,
  compression_amplitude_lower_rad: float = 0.005,
  compression_amplitude_upper_rad: float = 0.05,
  compression_envelope_skews: Sequence[float] = (-0.75, 0.0, 0.75),
  compression_turn_sign: int = 1,
  use_trace_referenced_profile: bool = False,
  closure_tolerance_m: float = 1.0e-6,
  incoming_handoff: Sequence[MocChainBoundarySample] | None = None,
  ambient_pressure_target: MocPhysicalFieldEulerBoundaryPressureTarget | None = None,
  sample_count: int = 17,
  branch: ShockBranch = ShockBranch.WEAK,
  position_tolerance_m: float = 1.0e-9,
  invariant_tolerance: float = 1.0e-10,
  attachment_pressure_tolerance: float = 1.0e-8,
  pressure_tolerance: float = 1.0e-8,
  tangent_tolerance: float = 1.0e-8,
  shock_angle_tolerance_rad: float = 1.0e-2,
  euler_reconciliation_shock_angle_tolerance_rad: float = 1.0e-8,
  euler_reconciliation_residual_tolerance: float = 1.0e-8,
  maximum_segment_iterations: int = 24,
  maximum_boundary_iterations: int = 16,
  maximum_shooting_iterations: int = 40,
  maximum_bracket_scan_samples: int = 0,
  maximum_attempts: int = 64,
  consume_ambient_pressure_target_geometry: bool = False,
  ambient_pressure_target_geometry_tolerance_rad: float = 1.0e-6,
  use_composed_source_pressure_target_for_global_euler: bool = False,
  consume_ambient_pressure_target_geometry_at_global_boundary: bool = False,
  ambient_pressure_target_geometry_position_tolerance_m: float | None = None,
) -> MocReflectedDomainGlobalPhysicalClosureResult:
  """Solve and independently audit one globally coupled physical closure.

  The source band is the only upstream field input.  Shock geometry is
  generated by the solver-owned global remesh and then reconciled against the
  exact Euler shock equations.  The result deliberately stops below the
  canonical free-boundary and external-validation gates.

  ``use_trace_referenced_profile`` selects the explicit research front-seed
  remesh mode.  It keeps the retained reflected trace in the closure lineage,
  but it does not satisfy or bypass the canonical free-boundary, Euler,
  refinement, or external-validation gates.

  ``compression_turn_sign`` selects the signed compression side for the
  bounded research profile.  ``-1`` enables the reflected-shock branch;
  neither sign changes the independent global-closure or promotion gates.
  On uniform weak reflected waves, compare a flux-balanced interior mesh
  with the original endpoint projection. Both solves retain the same
  source and boundary conditions. The selected field is independently
  audited below.

  ``consume_ambient_pressure_target_geometry`` enables the joint research
  boundary seam.  The fresh source march must consume the declared target
  coordinates and tangents in addition to pressure; an unreachable target
  returns a typed failure rather than falling back to the pressure-only lane.
  This does not alter the canonical or production claim ceiling.
  ``use_composed_source_pressure_target_for_global_euler`` is a separate
  opt-in for partial frontier targets: after the source-band pressure seam
  builds a complete bounded target frame, that composed frame is supplied to
  the global Euler ambient march.  Existing target consumers retain their
  original target semantics unless they request this behavior explicitly.
  ``consume_ambient_pressure_target_geometry_at_global_boundary`` is a
  separate research seam.  It leaves the alternating source-band geometry
  solver-owned and consumes the composed target curve at the exact-Euler
  ambient boundary instead.  This is the appropriate role for a downstream
  frontier geometry proposal; it does not establish a mixed-regime fixed
  point or a production boundary.
  ``ambient_pressure_target_geometry_position_tolerance_m`` optionally widens
  only the geometry-target intersection residual used by that global boundary
  seam; ordinary field and source-band position tolerances stay unchanged.
  """

  status_type = MocReflectedDomainGlobalPhysicalClosureStatus
  if not isinstance(consume_ambient_pressure_target_geometry, bool):
    return _closure_result(
      status_type.INVALID_INPUT,
      source_band
      if isinstance(source_band, MocReflectedDomainAlternatingSourceResult)
      else None,
      None,
      None,
      message='consume_ambient_pressure_target_geometry must be a bool',
    )
  ####
  if not isinstance(use_composed_source_pressure_target_for_global_euler, bool):
    return _closure_result(
      status_type.INVALID_INPUT,
      source_band
      if isinstance(source_band, MocReflectedDomainAlternatingSourceResult)
      else None,
      None,
      None,
      message=(
        'use_composed_source_pressure_target_for_global_euler must be a bool'
      ),
    )
  ####
  if not isinstance(
    consume_ambient_pressure_target_geometry_at_global_boundary,
    bool,
  ):
    return _closure_result(
      status_type.INVALID_INPUT,
      source_band
      if isinstance(source_band, MocReflectedDomainAlternatingSourceResult)
      else None,
      None,
      None,
      message=(
        'consume_ambient_pressure_target_geometry_at_global_boundary must be '
        'a bool'
      ),
    )
  ####
  if not isinstance(source_band, MocReflectedDomainAlternatingSourceResult):
    return _closure_result(
      status_type.INVALID_INPUT,
      None,
      None,
      None,
      message='source_band must be a MocReflectedDomainAlternatingSourceResult',
    )
  ####
  if ambient_pressure_target is not None:
    from exhaust_plume.models.moc.physical_field_euler_reconciliation import (
      MocPhysicalFieldEulerBoundaryPressureTarget,
    )
  ####
  global_euler_pressure_target = ambient_pressure_target
  if ambient_pressure_target is not None and not isinstance(
    ambient_pressure_target,
    MocPhysicalFieldEulerBoundaryPressureTarget,
  ):
    return _closure_result(
      status_type.INVALID_INPUT,
      source_band,
      None,
      None,
      message=(
        'ambient_pressure_target must be a '
        'MocPhysicalFieldEulerBoundaryPressureTarget or None'
      ),
    )
  ####
  if ambient_pressure_target is not None:
    if (
      source_band.reflection_patch is None
      or source_band.ambient_pressure_Pa is None
      or source_band.outer_seed_state is None
      or source_band.outer_seed_total_pressure_Pa is None
    ):
      return _closure_result(
        status_type.GLOBAL_REMESH_FAILURE,
        source_band,
        None,
        None,
        message=(
          'global physical closure cannot consume an ambient pressure target '
          'without the exact source reflection patch and outer seed'
        ),
      )
    ####
    try:
      source_pressure_target = _build_source_band_pressure_target(
        source_band,
        ambient_pressure_target,
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _closure_result(
        status_type.GLOBAL_REMESH_FAILURE,
        source_band,
        None,
        None,
        message=f'global physical closure source target composition failed: {error}',
      )
    ####
    try:
      source_band = solve_reflected_domain_alternating_source(
        source_band.reflection_patch,
        source_band.ambient_pressure_Pa,
        total_pressure_Pa=source_band.outer_seed_total_pressure_Pa,
        ambient_pressure_target=source_pressure_target,
        source_sample_count=len(source_band.centerline_source_states),
        outer_seed_state=source_band.outer_seed_state,
        outer_seed_total_pressure_Pa=source_band.outer_seed_total_pressure_Pa,
        centerline_total_pressure_Pa=source_band.centerline_total_pressure_Pa,
        target_centerline_y_m=source_band.target_centerline_y_m,
        target_centerline_flow_angle_rad=(
          source_band.target_centerline_flow_angle_rad
        ),
        declared_polarity=(
          None
          if source_band.incoming_trace_polarity is None
          else source_band.incoming_trace_polarity.status
        ),
        position_tolerance_m=source_band.position_tolerance_m,
        trace_forward_tolerance_m=source_band.trace_forward_tolerance_m,
        invariant_tolerance=source_band.invariant_tolerance,
        pressure_tolerance=source_band.pressure_tolerance,
        maximum_iterations=maximum_boundary_iterations,
        incoming_handoff=source_band.incoming_handoff,
        consume_ambient_pressure_target_geometry=(
          consume_ambient_pressure_target_geometry
        ),
        ambient_pressure_target_geometry_tolerance_rad=(
          ambient_pressure_target_geometry_tolerance_rad
        ),
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _closure_result(
        status_type.GLOBAL_REMESH_FAILURE,
        source_band,
        None,
        None,
        message=f'global physical closure source target solve raised: {error}',
      )
    ####
    if not source_band.source_field_verified:
      return _closure_result(
        status_type.GLOBAL_REMESH_FAILURE,
        source_band,
        None,
        None,
        message=(
          'global physical closure source pressure target was not consumed '
          f'by a verified fresh source band: {source_band.message}'
        ),
      )
    ####
    if use_composed_source_pressure_target_for_global_euler:
      global_euler_pressure_target = source_band.ambient_pressure_target
      if global_euler_pressure_target is None:
        return _closure_result(
          status_type.GLOBAL_REMESH_FAILURE,
          source_band,
          None,
          None,
          message=(
            'global physical closure retained a verified source target solve '
            'but no complete source-band pressure target for the global '
            'Euler ambient faces'
          ),
        )
      ####
    ####
  ####
  try:
    resolved_handoff = (
      source_band.incoming_handoff
      if incoming_handoff is None
      else tuple(incoming_handoff)
    )
  except TypeError:
    return _closure_result(
      status_type.INVALID_INPUT,
      source_band,
      None,
      None,
      message='incoming_handoff must be an iterable of MocChainBoundarySample values',
    )
  ####
  if any(not isinstance(sample, MocChainBoundarySample) for sample in resolved_handoff):
    return _closure_result(
      status_type.INVALID_INPUT,
      source_band,
      None,
      None,
      message='incoming_handoff must contain MocChainBoundarySample values',
    )
  ####
  if resolved_handoff != source_band.incoming_handoff:
    return _closure_result(
      status_type.INVALID_INPUT,
      source_band,
      None,
      None,
      incoming_handoff_verified=False,
      message='incoming_handoff must exactly match the source-band handoff',
    )
  ####
  if not source_band.source_field_verified:
    return _closure_result(
      status_type.GLOBAL_REMESH_FAILURE,
      source_band,
      None,
      None,
      incoming_handoff_verified=True,
      message='global physical closure requires a verified bounded source band',
    )
  ####
  try:
    global_remesh = solve_reflected_domain_global_shock_remesh(
      source_band,
      outer_source_indices=outer_source_indices,
      target_centerline_indices=target_centerline_indices,
      compression_amplitude_lower_rad=compression_amplitude_lower_rad,
      compression_amplitude_upper_rad=compression_amplitude_upper_rad,
      compression_envelope_skews=compression_envelope_skews,
      compression_turn_sign=compression_turn_sign,
      use_trace_referenced_profile=use_trace_referenced_profile,
      closure_tolerance_m=closure_tolerance_m,
      incoming_handoff=resolved_handoff,
      sample_count=sample_count,
      branch=branch,
      position_tolerance_m=position_tolerance_m,
      invariant_tolerance=invariant_tolerance,
      attachment_pressure_tolerance=attachment_pressure_tolerance,
      pressure_tolerance=pressure_tolerance,
      tangent_tolerance=tangent_tolerance,
      shock_angle_tolerance_rad=shock_angle_tolerance_rad,
      maximum_segment_iterations=maximum_segment_iterations,
      maximum_boundary_iterations=maximum_boundary_iterations,
      maximum_shooting_iterations=maximum_shooting_iterations,
      maximum_bracket_scan_samples=maximum_bracket_scan_samples,
      maximum_attempts=maximum_attempts,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _closure_result(
      status_type.GLOBAL_REMESH_FAILURE,
      source_band,
      None,
      None,
      incoming_handoff_verified=True,
      message=f'global shock remesh raised: {error}',
    )
  ####
  if not global_remesh.attempts or global_remesh.selected_attempt is None:
    return _closure_result(
      status_type.GLOBAL_REMESH_FAILURE,
      source_band,
      global_remesh,
      None,
      incoming_handoff_verified=True,
      message=f'global shock remesh retained no selectable attempt: {global_remesh.message}',
    )
  ####
  def solve_shape(
    points: tuple[tuple[float, float], ...] | None = None,
  ) -> MocReflectedDomainGlobalEulerShockBoundaryResult:
    return solve_reflected_domain_global_euler_shock_boundary(
      global_remesh,
      candidate_shock_points_m=points,
      ambient_pressure_target=global_euler_pressure_target,
      branch=branch,
      position_tolerance_m=position_tolerance_m,
      invariant_tolerance=invariant_tolerance,
      pressure_tolerance=pressure_tolerance,
      tangent_tolerance=tangent_tolerance,
      shock_angle_tolerance_rad=euler_reconciliation_shock_angle_tolerance_rad,
      residual_tolerance=euler_reconciliation_residual_tolerance,
      maximum_boundary_iterations=maximum_boundary_iterations,
      consume_ambient_pressure_target_geometry=(
        consume_ambient_pressure_target_geometry_at_global_boundary
      ),
      ambient_pressure_target_geometry_tolerance_rad=(
        ambient_pressure_target_geometry_tolerance_rad
      ),
      ambient_pressure_target_geometry_position_tolerance_m=(
        ambient_pressure_target_geometry_position_tolerance_m
      ),
    )
  ####
  try:
    global_euler = solve_shape()
    if (
      compression_turn_sign == -1 and branch is ShockBranch.WEAK
      and not use_trace_referenced_profile and global_euler_pressure_target is None
      and not consume_ambient_pressure_target_geometry_at_global_boundary
      and _uniform_weak_source(global_euler, invariant_tolerance, pressure_tolerance)
    ):
      points = _balanced_weak_shock_points(global_euler, position_tolerance_m)
      if points is not None:
        trial = solve_shape(points)
        if (
          _uniform_weak_source(trial, invariant_tolerance, pressure_tolerance)
          and _max_field_balance(trial, position_tolerance_m)
          < _max_field_balance(global_euler, position_tolerance_m)
        ):
          global_euler = trial
        ####
      ####
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _closure_result(
      status_type.GLOBAL_EULER_FAILURE,
      source_band,
      global_remesh,
      None,
      incoming_handoff_verified=True,
      message=f'global Euler closure raised: {error}',
    )
  ####
  downstream_boundary = _build_downstream_boundary_result(
    global_remesh,
    global_euler,
  )
  if not global_euler.converged:
    return _closure_result(
      status_type.GLOBAL_EULER_FAILURE,
      source_band,
      global_remesh,
      global_euler,
      source_frontier_verified=global_euler.source_frontier_verified,
      incoming_handoff_verified=global_euler.incoming_handoff_verified,
      downstream_boundary=downstream_boundary,
      message=f'global Euler closure did not converge: {global_euler.message}',
    )
  ####
  downstream_boundary_audit: Any | None = None
  try:
    from exhaust_plume.validation.moc_euler import measure_moc_euler_ambient_physical_field
    from exhaust_plume.validation.moc_measurements import (
      measure_moc_reflected_domain_downstream_boundary,
      measure_moc_reflected_domain_global_euler_shock_boundary,
    )

    downstream_boundary_audit = measure_moc_reflected_domain_downstream_boundary(
      downstream_boundary,
      position_tolerance_m=position_tolerance_m,
      pressure_tolerance=pressure_tolerance,
      tangent_tolerance=tangent_tolerance,
      residual_tolerance=max(pressure_tolerance, tangent_tolerance),
    )
    global_audit = measure_moc_reflected_domain_global_euler_shock_boundary(
      global_euler,
      position_tolerance_m=position_tolerance_m,
      invariant_tolerance=invariant_tolerance,
      pressure_tolerance=pressure_tolerance,
      tangent_tolerance=tangent_tolerance,
    )
    field_audit = (
      None
      if global_euler.physical_field is None
      else measure_moc_euler_ambient_physical_field(
        global_euler.physical_field,
        position_tolerance_m=position_tolerance_m,
        pressure_tolerance=pressure_tolerance,
        invariant_tolerance=invariant_tolerance,
      )
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _closure_result(
      status_type.INDEPENDENT_AUDIT_FAILURE,
      source_band,
      global_remesh,
      global_euler,
      source_frontier_verified=global_euler.source_frontier_verified,
      incoming_handoff_verified=global_euler.incoming_handoff_verified,
      downstream_boundary=downstream_boundary,
      downstream_boundary_audit=downstream_boundary_audit,
      message=f'global physical closure independent audit raised: {error}',
    )
  ####
  if downstream_boundary_audit is None or not downstream_boundary_audit.converged:
    return _closure_result(
      status_type.INDEPENDENT_AUDIT_FAILURE,
      source_band,
      global_remesh,
      global_euler,
      source_frontier_verified=global_euler.source_frontier_verified,
      incoming_handoff_verified=global_euler.incoming_handoff_verified,
      downstream_boundary=downstream_boundary,
      downstream_boundary_audit=downstream_boundary_audit,
      message=(
        'global physical closure downstream-boundary audit failed: '
        f'{"audit was not produced" if downstream_boundary_audit is None else downstream_boundary_audit.message}'
      ),
    )
  ####
  (
    entropy_verified,
    maximum_entropy_residual,
    entropy_message,
    streamline_total_pressure_audit,
  ) = _audit_global_variable_entropy_transport(
      source_band,
      global_euler,
      position_tolerance_m=position_tolerance_m,
      tangent_tolerance_rad=tangent_tolerance,
      invariant_tolerance=invariant_tolerance,
      pressure_tolerance=pressure_tolerance,
  )
  cell_residuals_verified = bool(
    field_audit is not None
    and field_audit.cell_euler_residuals_verified
  )
  provisional = _closure_result(
    status_type.CONVERGED_GLOBAL_PHYSICAL_CLOSURE,
    source_band,
    global_remesh,
    global_euler,
    global_audit=global_audit,
    field_audit=field_audit,
    streamline_total_pressure_audit=streamline_total_pressure_audit,
    source_frontier_verified=global_euler.source_frontier_verified,
    incoming_handoff_verified=global_euler.incoming_handoff_verified,
    variable_entropy_transport_verified=entropy_verified,
    maximum_entropy_lineage_residual=maximum_entropy_residual,
    cell_euler_residuals_verified=cell_residuals_verified,
    downstream_boundary=downstream_boundary,
    downstream_boundary_audit=downstream_boundary_audit,
    message=(
      'globally coupled exact-Euler shock, ambient, centerline, boundary '
      'entropy-lineage, and cell-residual gates passed locally; '
      + (
        'independent streamline total-pressure transport also passed; '
        if streamline_total_pressure_audit is not None
        and streamline_total_pressure_audit.total_pressure_transport_verified
        else 'independent streamline total-pressure transport remains an '
        'open physical-source admission gate; '
      )
      + 'canonical free-boundary, refinement, and external validation remain '
      'promotion gates'
      if entropy_verified and cell_residuals_verified
      else entropy_message
    ),
  )
  if provisional.physical_closure_verified:
    return provisional
  ####
  failure_status = (
    status_type.ENTROPY_TRANSPORT_FAILURE
    if not entropy_verified
    else status_type.INDEPENDENT_AUDIT_FAILURE
  )
  return _closure_result(
    failure_status,
    source_band,
    global_remesh,
    global_euler,
    global_audit=global_audit,
    field_audit=field_audit,
    streamline_total_pressure_audit=streamline_total_pressure_audit,
    source_frontier_verified=global_euler.source_frontier_verified,
    incoming_handoff_verified=global_euler.incoming_handoff_verified,
    variable_entropy_transport_verified=entropy_verified,
    maximum_entropy_lineage_residual=maximum_entropy_residual,
    cell_euler_residuals_verified=cell_residuals_verified,
    downstream_boundary=downstream_boundary,
    downstream_boundary_audit=downstream_boundary_audit,
    message=(
      'global Euler field did not pass the coupled physical closure gates: '
      f'{entropy_message}'
      if not entropy_verified
      else 'global Euler field did not pass the independent physical-field or cell-residual audit'
    ),
  )
####


def consume_reflected_domain_global_shock_geometry_response(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  shock_geometry_response: MocEulerShockBoundaryCurveResult,
  *,
  branch: ShockBranch = ShockBranch.WEAK,
  position_tolerance_m: float = 1.0e-9,
  invariant_tolerance: float = 1.0e-10,
  pressure_tolerance: float = 1.0e-8,
  tangent_tolerance: float = 1.0e-8,
  maximum_boundary_iterations: int = 16,
) -> MocReflectedDomainGlobalPhysicalClosureResult:
  """Consume a solver-owned moving-shock geometry response.

  The two-sided conservative state solver owns the proposed shock geometry,
  but it does not own the global source-band field.  This seam therefore
  re-samples the proposed geometry from the retained source band, independently
  refits its Euler shock states, and assembles a new exact ambient/centerline
  field.  The previous global-remesh attempt remains the provenance anchor;
  the response is never accepted merely because it is carried by a response
  object.

  This is a research correction step.  It does not change the canonical
  free-boundary, downstream-boundary, refinement, validation, or production
  claim gates.
  """

  status_type = MocReflectedDomainGlobalPhysicalClosureStatus
  source_band = (
    closure.source_band
    if isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult)
    else None
  )
  global_remesh = (
    closure.global_remesh
    if isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult)
    else None
  )
  previous_global_euler = (
    closure.global_euler
    if isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult)
    else None
  )

  def failure(
    status: MocReflectedDomainGlobalPhysicalClosureStatus,
    message: str,
    *,
    global_euler: MocReflectedDomainGlobalEulerShockBoundaryResult | None = None,
    global_audit: Any | None = None,
    field_audit: Any | None = None,
    downstream_boundary: MocReflectedDomainDownstreamBoundaryResult | None = None,
    downstream_boundary_audit: Any | None = None,
  ) -> MocReflectedDomainGlobalPhysicalClosureResult:
    resolved_global_euler = (
      previous_global_euler if global_euler is None else global_euler
    )
    resolved_downstream_boundary = downstream_boundary
    if (
      resolved_downstream_boundary is None
      and global_remesh is not None
      and resolved_global_euler is not None
    ):
      resolved_downstream_boundary = _build_downstream_boundary_result(
        global_remesh,
        resolved_global_euler,
      )
    ####
    return _closure_result(
      status,
      source_band,
      global_remesh,
      resolved_global_euler,
      global_audit=global_audit,
      field_audit=field_audit,
      source_frontier_verified=(
        False
        if resolved_global_euler is None
        else resolved_global_euler.source_frontier_verified
      ),
      incoming_handoff_verified=(
        False
        if resolved_global_euler is None
        else resolved_global_euler.incoming_handoff_verified
      ),
      cell_euler_residuals_verified=bool(
        field_audit is not None
        and field_audit.cell_euler_residuals_verified
      ),
      downstream_boundary=resolved_downstream_boundary,
      downstream_boundary_audit=downstream_boundary_audit,
      message=message,
    )
  ####

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    return failure(
      status_type.INVALID_INPUT,
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult',
    )
  ####
  if not isinstance(shock_geometry_response, MocEulerShockBoundaryCurveResult):
    return failure(
      status_type.INVALID_INPUT,
      'shock_geometry_response must be a MocEulerShockBoundaryCurveResult',
    )
  ####
  if not isinstance(branch, ShockBranch):
    return failure(status_type.INVALID_INPUT, 'branch must be a ShockBranch')
  ####

  try:
    resolved_position_tolerance = float(position_tolerance_m)
    resolved_invariant_tolerance = float(invariant_tolerance)
    resolved_pressure_tolerance = float(pressure_tolerance)
    resolved_tangent_tolerance = float(tangent_tolerance)
  except (TypeError, ValueError):
    return failure(
      status_type.INVALID_INPUT,
      'geometry-response tolerances must be numeric',
    )
  ####
  for name, value in (
    ('position_tolerance_m', resolved_position_tolerance),
    ('invariant_tolerance', resolved_invariant_tolerance),
    ('pressure_tolerance', resolved_pressure_tolerance),
    ('tangent_tolerance', resolved_tangent_tolerance),
  ):
    if not isfinite(value) or value <= 0.0:
      return failure(
        status_type.INVALID_INPUT,
        f'{name} must be finite and positive',
      )
    ####
  ####
  if (
    isinstance(maximum_boundary_iterations, bool)
    or not isinstance(maximum_boundary_iterations, int)
    or maximum_boundary_iterations < 1
  ):
    return failure(
      status_type.INVALID_INPUT,
      'maximum_boundary_iterations must be a positive integer',
    )
  ####

  if source_band is None or global_remesh is None or previous_global_euler is None:
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'geometry response requires a complete global physical closure',
    )
  ####
  if not closure.converged or not closure.physical_closure_verified:
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'geometry response requires a locally verified global physical closure',
    )
  ####
  if (
    not shock_geometry_response.converged
    or not shock_geometry_response.local_euler_verified
  ):
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'solver-owned shock geometry response is not locally Euler verified',
    )
  ####

  response_points = tuple(shock_geometry_response.shock_points_m)
  if len(response_points) < 3:
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'solver-owned shock geometry response must retain at least three points',
    )
  ####
  if any(
    len(point) != 2 or not all(isfinite(float(value)) for value in point)
    for point in response_points
  ):
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'solver-owned shock geometry response contains non-finite points',
    )
  ####
  if any(
    second[0] <= first[0] + resolved_position_tolerance
    or second[1] > first[1] + resolved_position_tolerance
    for first, second in zip(response_points, response_points[1:])
  ):
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'solver-owned shock geometry response must advance downstream and downward',
    )
  ####

  target_y = source_band.target_centerline_y_m
  if abs(response_points[-1][1] - target_y) > resolved_position_tolerance:
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'solver-owned shock geometry response does not terminate on the source '
      'centerline frontier',
    )
  ####
  centerline_xs = tuple(state.x_m for state in source_band.centerline_source_states)
  if (
    not centerline_xs
    or response_points[-1][0] < centerline_xs[0] - resolved_position_tolerance
    or response_points[-1][0] > centerline_xs[-1] + resolved_position_tolerance
  ):
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'solver-owned shock geometry response terminates outside the source '
      'centerline frontier',
    )
  ####

  upstream_states: list[CharacteristicState] = []
  upstream_pressures: list[float] = []
  for index, point in enumerate(response_points):
    state = source_band.state_at(
      point,
      position_tolerance_m=resolved_position_tolerance,
    )
    pressure = source_band.static_pressure_at(
      point,
      position_tolerance_m=resolved_position_tolerance,
    )
    if (
      state is None
      or pressure is None
      or not isfinite(float(pressure))
      or pressure <= 0.0
    ):
      return failure(
        status_type.GLOBAL_EULER_FAILURE,
        f'solver-owned shock geometry response point {index} is outside the '
        'retained source band',
      )
    ####
    upstream_states.append(state)
    upstream_pressures.append(float(pressure))
  ####

  try:
    refit = fit_euler_consistent_shock_boundary_from_geometry(
      tuple(upstream_states),
      tuple(upstream_pressures),
      response_points,
      branch=branch,
      position_tolerance_m=resolved_position_tolerance,
      shock_angle_tolerance_rad=max(
        resolved_tangent_tolerance,
        float(shock_geometry_response.shock_angle_tolerance_rad),
      ),
      residual_tolerance=max(
        resolved_pressure_tolerance,
        float(shock_geometry_response.residual_tolerance),
      ),
      allow_zero_strength_endpoints=True,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      f'independent shock geometry response refit raised: {error}',
    )
  ####
  if not refit.converged or not refit.local_euler_verified:
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'independent shock geometry response refit did not converge: '
      f'{refit.message}',
    )
  ####

  ambient_pressure = source_band.ambient_pressure_Pa
  frontier_state = source_band.state_at(
    response_points[-1],
    position_tolerance_m=resolved_position_tolerance,
  )
  frontier_total_pressure = source_band.total_pressure_at(
    response_points[-1],
    position_tolerance_m=resolved_position_tolerance,
  )
  if (
    ambient_pressure is None
    or frontier_state is None
    or frontier_total_pressure is None
    or not isfinite(float(frontier_total_pressure))
    or frontier_total_pressure <= 0.0
    or abs(frontier_state.theta_rad - source_band.target_centerline_flow_angle_rad)
    > resolved_invariant_tolerance
  ):
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'geometry response does not carry a complete source-centerline frontier',
    )
  ####

  try:
    physical_field = assemble_euler_ambient_physical_field(
      refit,
      ambient_pressure,
      ambient_pressure_target=source_band.ambient_pressure_target,
      incoming_handoff=(
        source_band.incoming_handoff if source_band.incoming_handoff else None
      ),
      target_centerline_y_m=target_y,
      position_tolerance_m=resolved_position_tolerance,
      invariant_tolerance=resolved_invariant_tolerance,
      pressure_tolerance=resolved_pressure_tolerance,
      tangent_tolerance=resolved_tangent_tolerance,
      maximum_boundary_iterations=maximum_boundary_iterations,
      consume_ambient_pressure_target_geometry=False,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      f'geometry response exact ambient-field assembly raised: {error}',
    )
  ####
  if not physical_field.converged or not physical_field.physical_closure_verified:
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'geometry response exact ambient-field assembly did not pass local '
      f'closure gates: {physical_field.message}',
    )
  ####

  updated_global_euler = replace(
    previous_global_euler,
    candidate_shock_points_m=response_points,
    shock_boundary=refit,
    physical_field=physical_field,
    remeshed_shock_points_m=response_points,
    source_frontier_state=frontier_state,
    source_frontier_total_pressure_Pa=float(frontier_total_pressure),
    source_frontier_verified=True,
    first_endpoint_tangent_residual_rad=(
      abs(refit.tangent_residuals_rad[0])
      if refit.tangent_residuals_rad
      else None
    ),
    last_endpoint_tangent_residual_rad=(
      abs(refit.tangent_residuals_rad[-1])
      if refit.tangent_residuals_rad
      else None
    ),
    message=(
      'solver-owned moving-shock geometry independently refit against the '
      'retained source band and consumed by a fresh exact-Euler ambient field; '
      'canonical coupling and production gates remain closed'
    ),
  )
  if not updated_global_euler.converged:
    return failure(
      status_type.GLOBAL_EULER_FAILURE,
      'geometry response produced a global Euler result that did not converge',
      global_euler=updated_global_euler,
    )
  ####
  downstream_boundary = _build_downstream_boundary_result(
    global_remesh,
    updated_global_euler,
  )

  downstream_boundary_audit: Any | None = None
  global_audit: Any | None = None
  field_audit: Any | None = None
  try:
    from exhaust_plume.validation.moc_euler import (
      measure_moc_euler_ambient_physical_field,
    )
    from exhaust_plume.validation.moc_measurements import (
      measure_moc_reflected_domain_downstream_boundary,
      measure_moc_reflected_domain_global_euler_shock_boundary,
    )

    downstream_boundary_audit = measure_moc_reflected_domain_downstream_boundary(
      downstream_boundary,
      position_tolerance_m=resolved_position_tolerance,
      pressure_tolerance=resolved_pressure_tolerance,
      tangent_tolerance=resolved_tangent_tolerance,
      residual_tolerance=max(
        resolved_pressure_tolerance,
        resolved_tangent_tolerance,
      ),
    )
    global_audit = measure_moc_reflected_domain_global_euler_shock_boundary(
      updated_global_euler,
      position_tolerance_m=resolved_position_tolerance,
      invariant_tolerance=resolved_invariant_tolerance,
      pressure_tolerance=resolved_pressure_tolerance,
      tangent_tolerance=resolved_tangent_tolerance,
    )
    field_audit = measure_moc_euler_ambient_physical_field(
      physical_field,
      position_tolerance_m=resolved_position_tolerance,
      pressure_tolerance=resolved_pressure_tolerance,
      invariant_tolerance=resolved_invariant_tolerance,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return failure(
      status_type.INDEPENDENT_AUDIT_FAILURE,
      f'geometry response independent audit raised: {error}',
      global_euler=updated_global_euler,
      global_audit=global_audit,
      field_audit=field_audit,
      downstream_boundary=downstream_boundary,
      downstream_boundary_audit=downstream_boundary_audit,
    )
  ####

  if downstream_boundary_audit is None or not downstream_boundary_audit.converged:
    return failure(
      status_type.INDEPENDENT_AUDIT_FAILURE,
      'geometry response downstream-boundary audit failed: '
      f'{"audit was not produced" if downstream_boundary_audit is None else downstream_boundary_audit.message}',
      global_euler=updated_global_euler,
      global_audit=global_audit,
      field_audit=field_audit,
      downstream_boundary=downstream_boundary,
      downstream_boundary_audit=downstream_boundary_audit,
    )
  ####

  (
    entropy_verified,
    maximum_entropy_residual,
    entropy_message,
    streamline_total_pressure_audit,
  ) = _audit_global_variable_entropy_transport(
      source_band,
      updated_global_euler,
      position_tolerance_m=resolved_position_tolerance,
      tangent_tolerance_rad=resolved_tangent_tolerance,
      invariant_tolerance=resolved_invariant_tolerance,
      pressure_tolerance=resolved_pressure_tolerance,
  )
  cell_residuals_verified = bool(
    field_audit is not None
    and field_audit.cell_euler_residuals_verified
  )
  provisional = _closure_result(
    status_type.CONVERGED_GLOBAL_PHYSICAL_CLOSURE,
    source_band,
    global_remesh,
    updated_global_euler,
    global_audit=global_audit,
    field_audit=field_audit,
    streamline_total_pressure_audit=streamline_total_pressure_audit,
    source_frontier_verified=updated_global_euler.source_frontier_verified,
    incoming_handoff_verified=updated_global_euler.incoming_handoff_verified,
    variable_entropy_transport_verified=entropy_verified,
    maximum_entropy_lineage_residual=maximum_entropy_residual,
    cell_euler_residuals_verified=cell_residuals_verified,
    downstream_boundary=downstream_boundary,
    downstream_boundary_audit=downstream_boundary_audit,
    message=(
      'solver-owned shock geometry response consumed by a fresh global '
      'exact-Euler closure; '
      + (
        'independent streamline total-pressure transport passed; '
        if streamline_total_pressure_audit is not None
        and streamline_total_pressure_audit.total_pressure_transport_verified
        else 'independent streamline total-pressure transport remains an '
        'open physical-source admission gate; '
      )
      + 'canonical free-boundary, downstream-boundary, refinement, and '
      'external validation remain promotion gates'
      if entropy_verified and cell_residuals_verified
      else entropy_message
    ),
  )
  if provisional.physical_closure_verified:
    return provisional
  ####

  failure_status = (
    status_type.ENTROPY_TRANSPORT_FAILURE
    if not entropy_verified
    else status_type.INDEPENDENT_AUDIT_FAILURE
  )
  return _closure_result(
    failure_status,
    source_band,
    global_remesh,
    updated_global_euler,
    global_audit=global_audit,
    field_audit=field_audit,
    streamline_total_pressure_audit=streamline_total_pressure_audit,
    source_frontier_verified=updated_global_euler.source_frontier_verified,
    incoming_handoff_verified=updated_global_euler.incoming_handoff_verified,
    variable_entropy_transport_verified=entropy_verified,
    maximum_entropy_lineage_residual=maximum_entropy_residual,
    cell_euler_residuals_verified=cell_residuals_verified,
    downstream_boundary=downstream_boundary,
    downstream_boundary_audit=downstream_boundary_audit,
    message=(
      'geometry response global Euler field did not pass entropy transport: '
      f'{entropy_message}'
      if not entropy_verified
      else 'geometry response global Euler field did not pass the independent '
      'physical-field or cell-residual audit'
    ),
  )
####


class MocProductionShockCellFitStatus(str, Enum):
  """Outcome of the frontier-only next shock-cell fitting seam."""

  CONVERGED_LOCAL_FIT = 'converged_local_production_shock_cell_fit'
  INVALID_INPUT = 'invalid_input'
  CLOSURE_REQUIRED = 'production_shock_cell_global_closure_required'
  FRONTIER_FAILURE = 'production_shock_cell_frontier_failure'
  SHOCK_FIT_FAILURE = 'production_shock_cell_fit_failure'
  FIELD_FAILURE = 'production_shock_cell_field_failure'
####


@dataclass(frozen=True, slots=True)
class MocProductionShockCellFitResult:
  """A solver-generated shock-cell candidate with a hard production gate."""

  status: MocProductionShockCellFitStatus
  closure: MocReflectedDomainGlobalPhysicalClosureResult | None
  incoming_frontier: tuple[MocChainBoundarySample, ...]
  shock_fit: MocEulerShockBoundaryCurveResult | None
  candidate_field: MocPhysicalPostShockFieldResult | None
  candidate_cell: MocChainCell | None
  fitted_shock_points_m: tuple[tuple[float, float], ...] = ()
  frontier_verified: bool = False
  shock_fit_verified: bool = False
  start_x_m: float | None = None
  end_x_m: float | None = None
  cell_index: int = 1
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocProductionShockCellFitStatus):
      raise TypeError('status must be a MocProductionShockCellFitStatus')
    ####
    if self.closure is not None and not isinstance(
      self.closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('closure must be a MocReflectedDomainGlobalPhysicalClosureResult or None')
    ####
    frontier = tuple(self.incoming_frontier)
    if any(not isinstance(sample, MocChainBoundarySample) for sample in frontier):
      raise TypeError('incoming_frontier must contain MocChainBoundarySample values')
    ####
    object.__setattr__(self, 'incoming_frontier', frontier)
    if self.shock_fit is not None and not isinstance(
      self.shock_fit,
      MocEulerShockBoundaryCurveResult,
    ):
      raise TypeError('shock_fit must be a MocEulerShockBoundaryCurveResult or None')
    ####
    if self.candidate_field is not None and not isinstance(
      self.candidate_field,
      MocPhysicalPostShockFieldResult,
    ):
      raise TypeError('candidate_field must be a MocPhysicalPostShockFieldResult or None')
    ####
    if self.candidate_cell is not None and not isinstance(self.candidate_cell, MocChainCell):
      raise TypeError('candidate_cell must be a MocChainCell or None')
    ####
    points = tuple(
      (float(point[0]), float(point[1])) for point in self.fitted_shock_points_m
    )
    if any(not all(isfinite(value) for value in point) for point in points):
      raise ValueError('fitted_shock_points_m must contain finite coordinates')
    ####
    object.__setattr__(self, 'fitted_shock_points_m', points)
    for name in ('frontier_verified', 'shock_fit_verified'):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    for name in ('start_x_m', 'end_x_m'):
      value = getattr(self, name)
      if value is not None:
        normalized = float(value)
        if not isfinite(normalized):
          raise ValueError(f'{name} must be finite when supplied')
        ####
        object.__setattr__(self, name, normalized)
      ####
    ####
    if isinstance(self.cell_index, bool) or not isinstance(self.cell_index, int) or self.cell_index < 1:
      raise ValueError('cell_index must be a positive integer')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def local_fit_verified(self) -> bool:
    return bool(
      self.status is MocProductionShockCellFitStatus.CONVERGED_LOCAL_FIT
      and self.closure is not None
      and self.closure.physical_closure_verified
      and self.frontier_verified
      and self.shock_fit_verified
      and self.shock_fit is not None
      and self.shock_fit.local_euler_verified
      and self.candidate_field is not None
      and self.candidate_field.physical_closure_verified
      and self.candidate_field.state_sampling_available
      and self.candidate_cell is not None
    )
  ####

  @property
  def production_promotion_gates(self) -> Mapping[str, bool]:
    closure_gates = (
      MappingProxyType({})
      if self.closure is None
      else self.closure.production_promotion_gates
    )
    return MappingProxyType({
      'local_fit_verified': self.local_fit_verified,
      'frontier_verified': self.frontier_verified,
      'shock_fit_verified': self.shock_fit_verified,
      'downstream_boundary_closure_verified': bool(
        closure_gates.get('downstream_boundary_closure_verified', False)
      ),
      'streamline_total_pressure_transport_verified': bool(
        closure_gates.get('streamline_total_pressure_transport_verified', False)
      ),
      'canonical_free_boundary_verified': bool(
        closure_gates.get('canonical_free_boundary_verified', False)
      ),
      'canonical_euler_verified': bool(
        closure_gates.get('canonical_euler_verified', False)
      ),
      'refinement_verified': bool(closure_gates.get('refinement_verified', False)),
      'external_validation_verified': bool(
        closure_gates.get('external_validation_verified', False)
      ),
    })
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    return not all(self.production_promotion_gates.values())
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return all(self.production_promotion_gates.values())
  ####

  def as_production_chain_cell(self) -> MocChainCell:
    """Return a production cell only after every explicit promotion gate."""

    if not self.production_claim_allowed or self.candidate_cell is None:
      raise ValueError(
        'production shock-cell promotion is blocked until canonical closure, '
        'refinement, and external validation pass'
      )
    ####
    return self.candidate_cell
  ####

  def as_chain_termination_decision(self) -> MocChainTerminationDecision:
    if self.status is MocProductionShockCellFitStatus.INVALID_INPUT:
      reason = MocChainTerminationReason.INVALID_INPUT
    elif self.local_fit_verified:
      reason = MocChainTerminationReason.FIDELITY_NOT_ALLOWED
    elif self.status is MocProductionShockCellFitStatus.FRONTIER_FAILURE:
      reason = MocChainTerminationReason.STATE_NOT_CARRIED
    else:
      reason = MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
    ####
    return MocChainTerminationDecision(
      physical_termination=False,
      reason=reason,
      message=self.message,
      diagnostics={
        'termination_model': 'frontier-only-production-shock-cell-fit',
        'status': self.status.value,
        'local_fit_verified': self.local_fit_verified,
        'frontier_verified': self.frontier_verified,
        'shock_fit_verified': self.shock_fit_verified,
        'production_promotion_gates': dict(self.production_promotion_gates),
        'chain_promotion_blocked': self.chain_promotion_blocked,
        'production_claim_allowed': self.production_claim_allowed,
        'prescribed_shock_geometry_consumed': False,
        'template_schedule_consumed': False,
      },
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'local_fit_verified': self.local_fit_verified,
      'frontier_verified': self.frontier_verified,
      'shock_fit_verified': self.shock_fit_verified,
      'fitted_shock_points_m': [list(point) for point in self.fitted_shock_points_m],
      'start_x_m': self.start_x_m,
      'end_x_m': self.end_x_m,
      'cell_index': self.cell_index,
      'incoming_frontier_sample_count': len(self.incoming_frontier),
      'production_promotion_gates': dict(self.production_promotion_gates),
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'prescribed_shock_geometry_consumed': False,
      'template_schedule_consumed': False,
      'shock_fit': None if self.shock_fit is None else self.shock_fit.as_report(),
      'candidate_field': (
        None if self.candidate_field is None else self.candidate_field.as_report()
      ),
      'candidate_cell_available': self.candidate_cell is not None,
      'closure': None if self.closure is None else self.closure.as_report(),
      'chain_termination_decision': self.as_chain_termination_decision().as_report(),
      'message': self.message,
    }
  ####
####


def _fit_result(
  status: MocProductionShockCellFitStatus,
  closure: MocReflectedDomainGlobalPhysicalClosureResult | None,
  frontier: Sequence[MocChainBoundarySample],
  *,
  shock_fit: MocEulerShockBoundaryCurveResult | None = None,
  candidate_field: MocPhysicalPostShockFieldResult | None = None,
  candidate_cell: MocChainCell | None = None,
  fitted_shock_points_m: Sequence[tuple[float, float]] = (),
  frontier_verified: bool = False,
  shock_fit_verified: bool = False,
  start_x_m: float | None = None,
  end_x_m: float | None = None,
  cell_index: int = 1,
  message: str,
) -> MocProductionShockCellFitResult:
  return MocProductionShockCellFitResult(
    status=status,
    closure=closure,
    incoming_frontier=tuple(frontier),
    shock_fit=shock_fit,
    candidate_field=candidate_field,
    candidate_cell=candidate_cell,
    fitted_shock_points_m=tuple(fitted_shock_points_m),
    frontier_verified=frontier_verified,
    shock_fit_verified=shock_fit_verified,
    start_x_m=start_x_m,
    end_x_m=end_x_m,
    cell_index=cell_index,
    message=message,
  )
####


def fit_reflected_domain_production_shock_cell(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  *,
  start_x_m: float,
  end_x_m: float,
  cell_index: int = 1,
  incoming_frontier: Sequence[MocChainBoundarySample] | None = None,
  position_tolerance_m: float = 1.0e-9,
  shock_angle_tolerance_rad: float = 1.0e-8,
  residual_tolerance: float = 1.0e-8,
  branch: ShockBranch = ShockBranch.WEAK,
) -> MocProductionShockCellFitResult:
  """Fit one next shock cell from a verified typed frontier.

  The accepted closure owns the shock geometry.  This function only
  re-samples and re-fits that solver-generated geometry against the bounded
  source field before producing a research candidate cell.  Callers cannot
  provide shock points, downstream angle schedules, or a scaled template.
  """

  status_type = MocProductionShockCellFitStatus
  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    return _fit_result(
      status_type.INVALID_INPUT,
      None,
      (),
      message='closure must be a MocReflectedDomainGlobalPhysicalClosureResult',
    )
  ####
  try:
    start = float(start_x_m)
    end = float(end_x_m)
    position_tolerance = float(position_tolerance_m)
    angle_tolerance = float(shock_angle_tolerance_rad)
    fit_tolerance = float(residual_tolerance)
  except (TypeError, ValueError):
    return _fit_result(
      status_type.INVALID_INPUT,
      closure,
      (),
      start_x_m=None,
      end_x_m=None,
      cell_index=cell_index,
      message='shock-cell fit geometry and tolerances must be numeric',
    )
  ####
  if not all(
    isfinite(value) and value > 0.0
    for value in (position_tolerance, angle_tolerance, fit_tolerance)
  ) or not all(isfinite(value) for value in (start, end)) or end <= start:
    return _fit_result(
      status_type.INVALID_INPUT,
      closure,
      (),
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message='shock-cell fit requires finite positive tolerances and end_x_m > start_x_m',
    )
  ####
  if not isinstance(branch, ShockBranch):
    return _fit_result(
      status_type.INVALID_INPUT,
      closure,
      (),
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message='branch must be a ShockBranch',
    )
  ####
  if (
    isinstance(cell_index, bool)
    or not isinstance(cell_index, int)
    or cell_index < 1
  ):
    return _fit_result(
      status_type.INVALID_INPUT,
      closure,
      (),
      start_x_m=start,
      end_x_m=end,
      cell_index=1,
      message='cell_index must be a positive integer',
    )
  ####
  try:
    frontier = (
      closure.incoming_handoff
      if incoming_frontier is None
      else tuple(incoming_frontier)
    )
  except TypeError:
    return _fit_result(
      status_type.INVALID_INPUT,
      closure,
      (),
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message='incoming_frontier must be an iterable of MocChainBoundarySample values',
    )
  ####
  if any(not isinstance(sample, MocChainBoundarySample) for sample in frontier):
    return _fit_result(
      status_type.INVALID_INPUT,
      closure,
      frontier,
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message='incoming_frontier must contain MocChainBoundarySample values',
    )
  ####
  frontier_verified = bool(frontier and frontier == closure.incoming_handoff)
  if not frontier_verified:
    return _fit_result(
      status_type.FRONTIER_FAILURE,
      closure,
      frontier,
      frontier_verified=False,
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message='incoming_frontier must exactly match the globally coupled closure handoff',
    )
  ####
  if not closure.physical_closure_verified:
    return _fit_result(
      status_type.CLOSURE_REQUIRED,
      closure,
      frontier,
      frontier_verified=True,
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message='production shock-cell fitting requires a verified global physical closure',
    )
  ####
  source_band = closure.source_band
  global_euler = closure.global_euler
  physical_result = None if global_euler is None else global_euler.physical_field
  field = None if physical_result is None else physical_result.field
  if source_band is None or global_euler is None or physical_result is None or field is None:
    return _fit_result(
      status_type.FIELD_FAILURE,
      closure,
      frontier,
      frontier_verified=True,
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message='global physical closure retained no state-carrying field for fitting',
    )
  ####
  points = tuple(global_euler.remeshed_shock_points_m)
  if len(points) < 3 or any(
    second[0] <= first[0] + position_tolerance
    or second[1] > first[1] + position_tolerance
    for first, second in zip(points, points[1:])
  ):
    return _fit_result(
      status_type.SHOCK_FIT_FAILURE,
      closure,
      frontier,
      frontier_verified=True,
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message='global closure retained no ordered solver-generated shock path',
    )
  ####
  if points[0][0] <= start + position_tolerance:
    return _fit_result(
      status_type.SHOCK_FIT_FAILURE,
      closure,
      frontier,
      fitted_shock_points_m=points,
      frontier_verified=True,
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message='solver-generated next shock does not start downstream of start_x_m',
    )
  ####
  if not field.ambient_boundary_points_m:
    return _fit_result(
      status_type.FIELD_FAILURE,
      closure,
      frontier,
      fitted_shock_points_m=points,
      frontier_verified=True,
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message='closed physical field retained no ambient boundary path',
    )
  ####
  if end < field.ambient_boundary_points_m[-1][0] - position_tolerance:
    return _fit_result(
      status_type.FIELD_FAILURE,
      closure,
      frontier,
      fitted_shock_points_m=points,
      frontier_verified=True,
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message='end_x_m truncates the retained closed physical field',
    )
  ####

  upstream_states = []
  upstream_pressures = []
  for index, point in enumerate(points):
    state = source_band.state_at(
      point,
      position_tolerance_m=position_tolerance,
    )
    pressure = source_band.static_pressure_at(
      point,
      position_tolerance_m=position_tolerance,
    )
    if state is None or pressure is None or not isfinite(float(pressure)) or pressure <= 0.0:
      return _fit_result(
        status_type.FRONTIER_FAILURE,
        closure,
        frontier,
        fitted_shock_points_m=points,
        frontier_verified=True,
        start_x_m=start,
        end_x_m=end,
        cell_index=cell_index,
        message=f'bounded source frontier cannot reproduce shock sample {index}',
      )
    ####
    upstream_states.append(state)
    upstream_pressures.append(float(pressure))
  ####
  try:
    shock_fit = fit_euler_consistent_shock_boundary_from_geometry(
      tuple(upstream_states),
      tuple(upstream_pressures),
      points,
      branch=branch,
      position_tolerance_m=position_tolerance,
      shock_angle_tolerance_rad=angle_tolerance,
      residual_tolerance=fit_tolerance,
      allow_zero_strength_endpoints=True,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _fit_result(
      status_type.SHOCK_FIT_FAILURE,
      closure,
      frontier,
      fitted_shock_points_m=points,
      frontier_verified=True,
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message=f'frontier-only shock fit raised: {error}',
    )
  ####
  if not shock_fit.converged or not shock_fit.local_euler_verified:
    return _fit_result(
      status_type.SHOCK_FIT_FAILURE,
      closure,
      frontier,
      shock_fit=shock_fit,
      fitted_shock_points_m=points,
      frontier_verified=True,
      shock_fit_verified=False,
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message=f'frontier-only shock fit did not pass its Euler gate: {shock_fit.message}',
    )
  ####
  try:
    candidate_cell = field.as_coupled_chain_cell(
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      diagnostics={
        'fitting_model': 'frontier-only-solver-generated-global-euler-shock',
        'production_fit_candidate': True,
        'production_claim_allowed': False,
        'fitted_shock_points_m': [list(point) for point in points],
        'fitted_shock': shock_fit.as_report(),
      },
    )
  except (TypeError, ValueError) as error:
    return _fit_result(
      status_type.FIELD_FAILURE,
      closure,
      frontier,
      shock_fit=shock_fit,
      candidate_field=field,
      fitted_shock_points_m=points,
      frontier_verified=True,
      shock_fit_verified=True,
      start_x_m=start,
      end_x_m=end,
      cell_index=cell_index,
      message=f'closed physical field could not become a fitting candidate: {error}',
    )
  ####
  return _fit_result(
    status_type.CONVERGED_LOCAL_FIT,
    closure,
    frontier,
    shock_fit=shock_fit,
    candidate_field=field,
    candidate_cell=candidate_cell,
    fitted_shock_points_m=points,
    frontier_verified=True,
    shock_fit_verified=True,
    start_x_m=start,
    end_x_m=end,
    cell_index=cell_index,
    message=(
      'solver-generated shock geometry was independently re-fit from the '
      'typed frontier; candidate cell retained, production promotion blocked '
      'by canonical/refinement/external gates'
    ),
  )
####


fit_production_shock_cell_from_frontier = fit_reflected_domain_production_shock_cell
