"""Audit source support for an attachment-origin Euler characteristic lattice."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite
from typing import Any

from exhaust_plume.models.moc.euler_ambient_field import (
  MocEulerAmbientAttachmentWedgeResult,
  MocEulerAmbientAttachmentWedgeStatus,
  MocEulerAmbientBoundaryMarchResult,
  MocEulerAmbientBoundaryMarchStatus,
  MocEulerShockBoundaryCurveResult,
  solve_euler_ambient_attachment_wedge,
)
from exhaust_plume.models.moc.euler_shock_boundary import (
  MocEulerShockBoundaryStatus,
)
from exhaust_plume.models.moc.primitives import interior_characteristic_point

__all__ = (
  'MOC_EULER_AMBIENT_ATTACHMENT_LATTICE_AUDIT_OPERATOR_ID',
  'MocEulerAmbientAttachmentLatticeAuditStatus',
  'MocEulerAmbientAttachmentLatticePairAudit',
  'MocEulerAmbientAttachmentLatticeAudit',
  'measure_moc_euler_ambient_attachment_lattice',
)

MOC_EULER_AMBIENT_ATTACHMENT_LATTICE_AUDIT_OPERATOR_ID = (
  'op.moc.euler-ambient-attachment-lattice-audit'
)


class MocEulerAmbientAttachmentLatticeAuditStatus(str, Enum):
  """Outcome of auditing all source pairs needed by the local lattice."""

  VERIFIED = 'euler_ambient_attachment_lattice_verified'
  INVALID_INPUT = 'invalid_input'
  SHOCK_BOUNDARY_REQUIRED = 'euler_shock_boundary_required'
  AMBIENT_BOUNDARY_REQUIRED = 'euler_ambient_boundary_required'
  FIRST_WEDGE_REQUIRED = 'euler_ambient_attachment_first_wedge_required'
  ENTROPY_LINEAGE_FAILURE = 'euler_ambient_attachment_lattice_entropy_failure'
  CHARACTERISTIC_SUPPORT_FAILURE = (
    'euler_ambient_attachment_lattice_characteristic_support_failure'
  )
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientAttachmentLatticePairAudit:
  """Recomputed geometry and entropy checks for one ``(C+, C-)`` pair."""

  plus_source_index: int
  minus_source_index: int
  point_m: tuple[float, float] | None
  point_status: str
  point_message: str
  forward_margin_m: float | None
  boundary_point_residual_m: float | None
  geometry_supported: bool
  relative_total_pressure_residual: float
  entropy_compatible: bool

  def __post_init__(self) -> None:
    for name in ('plus_source_index', 'minus_source_index'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if self.point_m is not None:
      point = tuple(float(value) for value in self.point_m)
      if len(point) != 2 or not all(isfinite(value) for value in point):
        raise ValueError('point_m must contain two finite coordinates')
      ####
      object.__setattr__(self, 'point_m', point)
    ####
    for name in (
      'forward_margin_m',
      'boundary_point_residual_m',
    ):
      value = getattr(self, name)
      if value is not None:
        numeric = float(value)
        if not isfinite(numeric):
          raise ValueError(f'{name} must be finite when supplied')
        ####
        object.__setattr__(self, name, numeric)
      ####
    ####
    residual = float(self.relative_total_pressure_residual)
    if not isfinite(residual) or residual < 0.0:
      raise ValueError(
        'relative_total_pressure_residual must be finite and nonnegative'
      )
    ####
    object.__setattr__(self, 'relative_total_pressure_residual', residual)
    for name in ('point_status', 'point_message'):
      if not isinstance(getattr(self, name), str):
        raise TypeError(f'{name} must be a string')
      ####
    ####
    for name in ('geometry_supported', 'entropy_compatible'):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'plus_source_index': self.plus_source_index,
      'minus_source_index': self.minus_source_index,
      'point_m': None if self.point_m is None else list(self.point_m),
      'point_status': self.point_status,
      'point_message': self.point_message,
      'forward_margin_m': self.forward_margin_m,
      'boundary_point_residual_m': self.boundary_point_residual_m,
      'geometry_supported': self.geometry_supported,
      'relative_total_pressure_residual': (
        self.relative_total_pressure_residual
      ),
      'entropy_compatible': self.entropy_compatible,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientAttachmentLatticeAudit:
  """Fail-closed source-pair audit for a candidate local attachment mesh.

  ``VERIFIED`` means every required pair in the finite lower-triangular source
  lattice has a forward geometric intersection and compatible total-pressure
  lineage. It does not establish a connected mesh, global flow closure, or
  eligibility for a shock-cell chain.
  """

  status: MocEulerAmbientAttachmentLatticeAuditStatus
  shock_boundary: MocEulerShockBoundaryCurveResult | None
  ambient_march: MocEulerAmbientBoundaryMarchResult | None
  attachment_wedge: MocEulerAmbientAttachmentWedgeResult | None
  source_sample_count: int
  candidate_pair_count: int
  pair_audits: tuple[MocEulerAmbientAttachmentLatticePairAudit, ...]
  supported_pair_count: int
  entropy_compatible_pair_count: int
  first_failed_pair: tuple[int, int] | None
  minimum_forward_margin_m: float | None
  maximum_relative_total_pressure_residual: float | None
  position_tolerance_m: float
  invariant_tolerance: float
  pressure_tolerance: float
  physical_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocEulerAmbientAttachmentLatticeAuditStatus):
      raise TypeError(
        'status must be a MocEulerAmbientAttachmentLatticeAuditStatus'
      )
    ####
    if self.shock_boundary is not None and not isinstance(
      self.shock_boundary,
      MocEulerShockBoundaryCurveResult,
    ):
      raise TypeError(
        'shock_boundary must be a MocEulerShockBoundaryCurveResult or None'
      )
    ####
    if self.ambient_march is not None and not isinstance(
      self.ambient_march,
      MocEulerAmbientBoundaryMarchResult,
    ):
      raise TypeError(
        'ambient_march must be a MocEulerAmbientBoundaryMarchResult or None'
      )
    ####
    if self.attachment_wedge is not None and not isinstance(
      self.attachment_wedge,
      MocEulerAmbientAttachmentWedgeResult,
    ):
      raise TypeError(
        'attachment_wedge must be a MocEulerAmbientAttachmentWedgeResult or None'
      )
    ####
    for name in (
      'source_sample_count',
      'candidate_pair_count',
      'supported_pair_count',
      'entropy_compatible_pair_count',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    pairs = tuple(self.pair_audits)
    if any(
      not isinstance(pair, MocEulerAmbientAttachmentLatticePairAudit)
      for pair in pairs
    ):
      raise TypeError(
        'pair_audits must contain MocEulerAmbientAttachmentLatticePairAudit '
        'values'
      )
    ####
    if len(pairs) > self.candidate_pair_count:
      raise ValueError('pair audit count cannot exceed candidate pair count')
    ####
    if self.supported_pair_count != sum(pair.geometry_supported for pair in pairs):
      raise ValueError('supported_pair_count does not match pair_audits')
    ####
    if self.entropy_compatible_pair_count != sum(
      pair.entropy_compatible for pair in pairs
    ):
      raise ValueError('entropy_compatible_pair_count does not match pair_audits')
    ####
    object.__setattr__(self, 'pair_audits', pairs)
    if self.first_failed_pair is not None:
      pair = tuple(self.first_failed_pair)
      if len(pair) != 2 or any(
        isinstance(value, bool) or not isinstance(value, int) or value < 0
        for value in pair
      ):
        raise ValueError('first_failed_pair must be a source-index pair or None')
      ####
      object.__setattr__(self, 'first_failed_pair', pair)
    ####
    for name in (
      'minimum_forward_margin_m',
      'maximum_relative_total_pressure_residual',
    ):
      value = getattr(self, name)
      if value is not None:
        numeric = float(value)
        if not isfinite(numeric) or numeric < 0.0:
          raise ValueError(f'{name} must be finite and nonnegative')
        ####
        object.__setattr__(self, name, numeric)
      ####
    ####
    for name in (
      'position_tolerance_m',
      'invariant_tolerance',
      'pressure_tolerance',
    ):
      numeric = float(getattr(self, name))
      if not isfinite(numeric) or numeric <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, numeric)
    ####
    for name in (
      'physical_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if (
      self.physical_closure_verified
      or not self.chain_promotion_blocked
      or self.production_claim_allowed
    ):
      raise ValueError(
        'attachment-lattice evidence cannot verify physical closure or '
        'enable chain promotion'
      )
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def full_lattice_verified(self) -> bool:
    return bool(
      self.status is MocEulerAmbientAttachmentLatticeAuditStatus.VERIFIED
      and self.candidate_pair_count == len(self.pair_audits)
      and self.supported_pair_count == self.candidate_pair_count
      and self.entropy_compatible_pair_count == self.candidate_pair_count
    )
  ####

  @property
  def supported_minus_source_frontier(self) -> tuple[tuple[int, int | None], ...]:
    """Return the minimum supported ambient source index for each shock source."""

    if not self.pair_audits:
      return ()
    ####
    frontier: list[tuple[int, int | None]] = []
    for plus_index in range(1, self.source_sample_count):
      supported_minus_indices = tuple(
        pair.minus_source_index
        for pair in self.pair_audits
        if pair.plus_source_index == plus_index
        and pair.geometry_supported
        and pair.entropy_compatible
      )
      frontier.append((plus_index, min(supported_minus_indices, default=None)))
    ####
    return tuple(frontier)
  ####

  @property
  def unsupported_pair_count(self) -> int:
    """Return the number of tested lattice pairs that fail geometry or entropy."""

    return sum(
      not (pair.geometry_supported and pair.entropy_compatible)
      for pair in self.pair_audits
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_EULER_AMBIENT_ATTACHMENT_LATTICE_AUDIT_OPERATOR_ID,
      'status': self.status.value,
      'full_lattice_verified': self.full_lattice_verified,
      'source_sample_count': self.source_sample_count,
      'candidate_pair_count': self.candidate_pair_count,
      'tested_pair_count': len(self.pair_audits),
      'supported_pair_count': self.supported_pair_count,
      'entropy_compatible_pair_count': self.entropy_compatible_pair_count,
      'unsupported_pair_count': self.unsupported_pair_count,
      'supported_minus_source_frontier': [
        {
          'plus_source_index': plus_index,
          'minimum_supported_minus_source_index': minus_index,
        }
        for plus_index, minus_index in self.supported_minus_source_frontier
      ],
      'first_failed_pair': (
        None if self.first_failed_pair is None else list(self.first_failed_pair)
      ),
      'minimum_forward_margin_m': self.minimum_forward_margin_m,
      'maximum_relative_total_pressure_residual': (
        self.maximum_relative_total_pressure_residual
      ),
      'position_tolerance_m': self.position_tolerance_m,
      'invariant_tolerance': self.invariant_tolerance,
      'pressure_tolerance': self.pressure_tolerance,
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'pair_audits': [pair.as_report() for pair in self.pair_audits],
      'message': self.message,
    }
  ####
####


def measure_moc_euler_ambient_attachment_lattice(
  shock_boundary: MocEulerShockBoundaryCurveResult,
  ambient_march: MocEulerAmbientBoundaryMarchResult,
  *,
  position_tolerance_m: float = 1.0e-10,
  invariant_tolerance: float = 1.0e-10,
  pressure_tolerance: float = 1.0e-8,
) -> MocEulerAmbientAttachmentLatticeAudit:
  """Recompute every required source intersection before attachment remesh.

  The finite lattice includes all source pairs ``i >= j >= 1``. Pair ``(1, 0)``
  is deliberately outside this mesh domain: the attachment wedge is bounded
  by the explicit attachment triangle, while pair ``(1, 0)`` lies behind its
  first ray in the exact fixture. The first-forward-wedge solver is run first
  so an incompatible first crossing remains an immediate entropy rejection.
  """

  try:
    position_tolerance = float(position_tolerance_m)
    invariant_tolerance_value = float(invariant_tolerance)
    pressure_tolerance_value = float(pressure_tolerance)
  except (TypeError, ValueError):
    position_tolerance = 1.0e-10
    invariant_tolerance_value = 1.0e-10
    pressure_tolerance_value = 1.0e-8
    input_status = MocEulerAmbientAttachmentLatticeAuditStatus.INVALID_INPUT
    input_message = 'attachment-lattice tolerances must be numeric'
  else:
    input_status = None
    input_message = ''
  ####
  for name, value in (
    ('position_tolerance_m', position_tolerance),
    ('invariant_tolerance', invariant_tolerance_value),
    ('pressure_tolerance', pressure_tolerance_value),
  ):
    if not isfinite(value) or value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####
  common = {
    'shock_boundary': shock_boundary
    if isinstance(shock_boundary, MocEulerShockBoundaryCurveResult)
    else None,
    'ambient_march': ambient_march
    if isinstance(ambient_march, MocEulerAmbientBoundaryMarchResult)
    else None,
    'attachment_wedge': None,
    'source_sample_count': 0,
    'candidate_pair_count': 0,
    'pair_audits': (),
    'supported_pair_count': 0,
    'entropy_compatible_pair_count': 0,
    'first_failed_pair': None,
    'minimum_forward_margin_m': None,
    'maximum_relative_total_pressure_residual': None,
    'position_tolerance_m': position_tolerance,
    'invariant_tolerance': invariant_tolerance_value,
    'pressure_tolerance': pressure_tolerance_value,
  }
  if input_status is not None:
    return MocEulerAmbientAttachmentLatticeAudit(
      status=input_status,
      **common,
      message=input_message,
    )
  ####
  if not isinstance(shock_boundary, MocEulerShockBoundaryCurveResult):
    return MocEulerAmbientAttachmentLatticeAudit(
      status=MocEulerAmbientAttachmentLatticeAuditStatus.INVALID_INPUT,
      **common,
      message='shock_boundary must be a MocEulerShockBoundaryCurveResult',
    )
  ####
  if not (
    shock_boundary.converged
    and shock_boundary.local_euler_verified
    and shock_boundary.status is MocEulerShockBoundaryStatus.CONVERGED_LOCAL_SHOCK
  ):
    return MocEulerAmbientAttachmentLatticeAudit(
      status=MocEulerAmbientAttachmentLatticeAuditStatus.SHOCK_BOUNDARY_REQUIRED,
      **common,
      message='attachment lattice requires a locally Euler-verified shock',
    )
  ####
  if not isinstance(ambient_march, MocEulerAmbientBoundaryMarchResult):
    return MocEulerAmbientAttachmentLatticeAudit(
      status=MocEulerAmbientAttachmentLatticeAuditStatus.INVALID_INPUT,
      **common,
      message='ambient_march must be a MocEulerAmbientBoundaryMarchResult',
    )
  ####
  if not (
    ambient_march.converged
    and ambient_march.status is MocEulerAmbientBoundaryMarchStatus.CONVERGED
  ):
    return MocEulerAmbientAttachmentLatticeAudit(
      status=MocEulerAmbientAttachmentLatticeAuditStatus.AMBIENT_BOUNDARY_REQUIRED,
      **common,
      message='attachment lattice requires a converged Euler ambient march',
    )
  ####
  shock_points = tuple(shock_boundary.shock_points_m)
  samples = tuple(ambient_march.boundary_samples)
  sample_count = len(shock_points)
  if sample_count < 3 or len(samples) != sample_count:
    return MocEulerAmbientAttachmentLatticeAudit(
      status=MocEulerAmbientAttachmentLatticeAuditStatus.INVALID_INPUT,
      **{**common, 'source_sample_count': sample_count},
      message='attachment lattice requires at least three aligned source samples',
    )
  ####
  wedge = solve_euler_ambient_attachment_wedge(
    shock_boundary,
    ambient_march,
    position_tolerance_m=position_tolerance,
    invariant_tolerance=invariant_tolerance_value,
    pressure_tolerance=pressure_tolerance_value,
  )
  common.update(
    attachment_wedge=wedge,
    source_sample_count=sample_count,
    candidate_pair_count=sample_count * (sample_count - 1) // 2,
  )
  if wedge.status is MocEulerAmbientAttachmentWedgeStatus.ENTROPY_LINEAGE_FAILURE:
    trial = wedge.trials[-1]
    return MocEulerAmbientAttachmentLatticeAudit(
      status=MocEulerAmbientAttachmentLatticeAuditStatus.ENTROPY_LINEAGE_FAILURE,
      **{
        **common,
        'pair_audits': (),
        'supported_pair_count': 0,
        'entropy_compatible_pair_count': 0,
        'first_failed_pair': (
          trial.plus_source_index,
          trial.minus_source_index,
        ),
        'minimum_forward_margin_m': trial.forward_margin_m,
        'maximum_relative_total_pressure_residual': (
          trial.relative_total_pressure_residual
        ),
      },
      message='the first forward crossing has incompatible total-pressure lineage',
    )
  ####
  if not wedge.converged:
    return MocEulerAmbientAttachmentLatticeAudit(
      status=MocEulerAmbientAttachmentLatticeAuditStatus.FIRST_WEDGE_REQUIRED,
      **common,
      message=(
        'a full attachment lattice cannot be audited before the first '
        f'forward wedge is accepted: {wedge.status.value}'
      ),
    )
  ####
  pairs: list[MocEulerAmbientAttachmentLatticePairAudit] = []
  supported_count = 0
  entropy_count = 0
  margins: list[float] = []
  pressure_residuals: list[float] = []
  first_failure: tuple[int, int] | None = None
  failure_status = MocEulerAmbientAttachmentLatticeAuditStatus.VERIFIED
  failure_message = 'all required source pairs are forward and entropy-compatible'
  for plus_index in range(1, sample_count):
    plus_state = shock_boundary.downstream_states[plus_index]
    plus_pressure = shock_boundary.downstream_total_pressure_Pa[plus_index]
    for minus_index in range(1, plus_index + 1):
      minus_sample = samples[minus_index]
      result = interior_characteristic_point(
        plus_state,
        minus_sample.state,
        position_tolerance_m=position_tolerance,
        invariant_tolerance=invariant_tolerance_value,
      )
      point = result.point_m
      margin = None
      boundary_residual = None
      if point is not None:
        margin = point[0] - max(plus_state.x_m, minus_sample.state.x_m)
      ####
      if plus_index == minus_index and point is not None:
        boundary_residual = hypot(
          point[0] - minus_sample.point_m[0],
          point[1] - minus_sample.point_m[1],
        )
        geometry_supported = bool(
          result.converged and boundary_residual <= position_tolerance
        )
      elif point is not None:
        geometry_supported = bool(
          result.converged
          and margin is not None
          and margin > position_tolerance
          and min(plus_state.y_m, minus_sample.state.y_m)
          - position_tolerance
          <= point[1]
          <= max(plus_state.y_m, minus_sample.state.y_m)
          + position_tolerance
        )
      else:
        geometry_supported = False
      ####
      minus_pressure = minus_sample.total_pressure_Pa
      pressure_residual = abs(plus_pressure - minus_pressure) / max(
        abs(plus_pressure), abs(minus_pressure)
      )
      entropy_compatible = pressure_residual <= pressure_tolerance_value
      pair = MocEulerAmbientAttachmentLatticePairAudit(
        plus_source_index=plus_index,
        minus_source_index=minus_index,
        point_m=point,
        point_status=result.status.value,
        point_message=result.message,
        forward_margin_m=margin,
        boundary_point_residual_m=boundary_residual,
        geometry_supported=geometry_supported,
        relative_total_pressure_residual=pressure_residual,
        entropy_compatible=entropy_compatible,
      )
      pairs.append(pair)
      if geometry_supported:
        supported_count += 1
      ####
      if entropy_compatible:
        entropy_count += 1
      ####
      if plus_index != minus_index and margin is not None and margin > 0.0:
        margins.append(margin)
      ####
      pressure_residuals.append(pressure_residual)
      if first_failure is None and not geometry_supported:
        first_failure = (plus_index, minus_index)
        failure_status = (
          MocEulerAmbientAttachmentLatticeAuditStatus
          .CHARACTERISTIC_SUPPORT_FAILURE
        )
        failure_message = (
          'source-pair lattice first loses forward characteristic support at '
          f'({plus_index}, {minus_index}): {result.message}'
        )
      elif first_failure is None and not entropy_compatible:
        first_failure = (plus_index, minus_index)
        failure_status = (
          MocEulerAmbientAttachmentLatticeAuditStatus.ENTROPY_LINEAGE_FAILURE
        )
        failure_message = (
          'source-pair lattice first has incompatible total-pressure lineage '
          f'at ({plus_index}, {minus_index})'
        )
      ####
    ####
  ####
  return MocEulerAmbientAttachmentLatticeAudit(
    status=failure_status,
    **{
      **common,
      'pair_audits': tuple(pairs),
      'supported_pair_count': supported_count,
      'entropy_compatible_pair_count': entropy_count,
      'first_failed_pair': first_failure,
      'minimum_forward_margin_m': min(margins, default=None),
      'maximum_relative_total_pressure_residual': max(
        pressure_residuals,
        default=None,
      ),
    },
    message=failure_message,
  )
####
