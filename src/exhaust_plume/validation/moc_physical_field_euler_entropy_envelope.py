"""Independent source-entropy envelope audit for conservative MOC cells.

In calorically perfect, adiabatic, shock-free flow, entropy is constant along
each material streamline. Without a source-to-cell streamline map, every cell
must still lie inside the entropy range carried by the post-shock source
boundary. This is a necessary envelope check only: passing it does not prove
that an individual cell retained its own streamline's entropy.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite, log
from typing import Any

from exhaust_plume.models.moc.physical_field_euler_reconciliation import (
  MocPhysicalFieldEulerReconciliationResult,
)

__all__ = (
  'MOC_PHYSICAL_FIELD_EULER_ENTROPY_ENVELOPE_OPERATOR_ID',
  'MocPhysicalFieldEulerEntropyEnvelopeStatus',
  'MocPhysicalFieldEulerEntropyEnvelopeAudit',
  'measure_moc_physical_field_euler_entropy_envelope',
)

MOC_PHYSICAL_FIELD_EULER_ENTROPY_ENVELOPE_OPERATOR_ID = (
  'op.moc.physical-field-euler-source-entropy-envelope-audit'
)


class MocPhysicalFieldEulerEntropyEnvelopeStatus(str, Enum):
  """Outcome of the necessary source-entropy envelope check."""

  VERIFIED = 'verified-source-entropy-envelope'
  INVALID_INPUT = 'invalid_input'
  SOURCE_FAILURE = 'entropy-envelope-source-failure'
  STATE_FAILURE = 'entropy-envelope-state-failure'
  ENVELOPE_FAILURE = 'source-entropy-envelope-failure'
####


@dataclass(frozen=True, slots=True)
class MocPhysicalFieldEulerEntropyEnvelopeAudit:
  """Per-cell entropy bounds against the candidate's shock-source range."""

  status: MocPhysicalFieldEulerEntropyEnvelopeStatus
  candidate: MocPhysicalFieldEulerReconciliationResult | None
  source_entropy_minimum_over_R: float | None = None
  source_entropy_maximum_over_R: float | None = None
  cell_entropy_minimum_over_R: float | None = None
  cell_entropy_maximum_over_R: float | None = None
  maximum_envelope_excess_over_R: float | None = None
  outside_source_envelope_cell_count: int = 0
  outside_source_envelope_cell_indices: tuple[int, ...] = ()
  source_sample_count: int = 0
  cell_count: int = 0
  entropy_tolerance_over_R: float = 1.0e-8
  source_lineage_verified: bool = False
  state_samples_verified: bool = False
  message: str = ''
  operator_id: str = MOC_PHYSICAL_FIELD_EULER_ENTROPY_ENVELOPE_OPERATOR_ID

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocPhysicalFieldEulerEntropyEnvelopeStatus):
      raise TypeError('status must be a MocPhysicalFieldEulerEntropyEnvelopeStatus')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocPhysicalFieldEulerReconciliationResult,
    ):
      raise TypeError(
        'candidate must be a MocPhysicalFieldEulerReconciliationResult or None'
      )
    ####
    for name in (
      'outside_source_envelope_cell_count',
      'source_sample_count',
      'cell_count',
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    indices = tuple(self.outside_source_envelope_cell_indices)
    if any(
      isinstance(index, bool) or not isinstance(index, int) or index < 0
      for index in indices
    ):
      raise ValueError('outside-source cell indices must be nonnegative integers')
    ####
    if len(indices) != self.outside_source_envelope_cell_count:
      raise ValueError('outside-source cell indices must match their count')
    ####
    object.__setattr__(self, 'outside_source_envelope_cell_indices', indices)
    for name in (
      'source_entropy_minimum_over_R',
      'source_entropy_maximum_over_R',
      'cell_entropy_minimum_over_R',
      'cell_entropy_maximum_over_R',
      'maximum_envelope_excess_over_R',
      'entropy_tolerance_over_R',
    ):
      value = getattr(self, name)
      if value is None:
        continue
      ####
      numeric = float(value)
      if not isfinite(numeric):
        raise ValueError(f'{name} must be finite when supplied')
      ####
      if name in ('maximum_envelope_excess_over_R', 'entropy_tolerance_over_R') and numeric < 0.0:
        raise ValueError(f'{name} must be nonnegative')
      ####
      object.__setattr__(self, name, numeric)
    ####
    if not isinstance(self.source_lineage_verified, bool):
      raise TypeError('source_lineage_verified must be a bool')
    ####
    if not isinstance(self.state_samples_verified, bool):
      raise TypeError('state_samples_verified must be a bool')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    """Whether every candidate cell satisfies the necessary source envelope."""

    return self.status is MocPhysicalFieldEulerEntropyEnvelopeStatus.VERIFIED
  ####

  @property
  def physical_closure_verified(self) -> bool:
    """An envelope check cannot establish physical or global closure."""

    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'operator_id': self.operator_id,
      'converged': self.converged,
      'physical_closure_verified': self.physical_closure_verified,
      'source_entropy_minimum_over_R': self.source_entropy_minimum_over_R,
      'source_entropy_maximum_over_R': self.source_entropy_maximum_over_R,
      'cell_entropy_minimum_over_R': self.cell_entropy_minimum_over_R,
      'cell_entropy_maximum_over_R': self.cell_entropy_maximum_over_R,
      'maximum_envelope_excess_over_R': self.maximum_envelope_excess_over_R,
      'outside_source_envelope_cell_count': self.outside_source_envelope_cell_count,
      'outside_source_envelope_cell_indices': (
        self.outside_source_envelope_cell_indices
      ),
      'source_sample_count': self.source_sample_count,
      'cell_count': self.cell_count,
      'entropy_tolerance_over_R': self.entropy_tolerance_over_R,
      'source_lineage_verified': self.source_lineage_verified,
      'state_samples_verified': self.state_samples_verified,
      'message': self.message,
      'claim_status': (
        'necessary-global-source-entropy-envelope-only; pointwise streamline '
        'transport, global closure, and production admission remain open'
      ),
    }
  ####
####


def _failure(
  status: MocPhysicalFieldEulerEntropyEnvelopeStatus,
  candidate: MocPhysicalFieldEulerReconciliationResult | None,
  *,
  tolerance: float,
  source_count: int = 0,
  cell_count: int = 0,
  message: str,
) -> MocPhysicalFieldEulerEntropyEnvelopeAudit:
  return MocPhysicalFieldEulerEntropyEnvelopeAudit(
    status=status,
    candidate=candidate,
    source_sample_count=source_count,
    cell_count=cell_count,
    entropy_tolerance_over_R=tolerance,
    message=message,
  )
####


def _entropy_over_R(pressure_Pa: float, density_kg_m3: float, gamma: float) -> float:
  """Return the ideal-gas entropy proxy s/R, up to a common additive constant."""

  return (
    log(pressure_Pa) - gamma * log(density_kg_m3)
  ) / (gamma - 1.0)
####


def measure_moc_physical_field_euler_entropy_envelope(
  candidate: MocPhysicalFieldEulerReconciliationResult,
  *,
  entropy_tolerance_over_R: float = 1.0e-8,
) -> MocPhysicalFieldEulerEntropyEnvelopeAudit:
  """Compare conservative-cell entropy with the full post-shock source range.

  This validator intentionally does not assign cells to individual shock
  samples. It rejects any state outside the source-wide entropy envelope, but
  a state inside that envelope may still have the wrong streamline lineage.
  """

  try:
    tolerance = float(entropy_tolerance_over_R)
  except (TypeError, ValueError):
    return _failure(
      MocPhysicalFieldEulerEntropyEnvelopeStatus.INVALID_INPUT,
      candidate if isinstance(candidate, MocPhysicalFieldEulerReconciliationResult) else None,
      tolerance=1.0e-8,
      message='entropy_tolerance_over_R must be numeric',
    )
  ####
  if not isfinite(tolerance) or tolerance < 0.0:
    return _failure(
      MocPhysicalFieldEulerEntropyEnvelopeStatus.INVALID_INPUT,
      candidate if isinstance(candidate, MocPhysicalFieldEulerReconciliationResult) else None,
      tolerance=1.0e-8,
      message='entropy_tolerance_over_R must be finite and nonnegative',
    )
  ####
  if not isinstance(candidate, MocPhysicalFieldEulerReconciliationResult):
    return _failure(
      MocPhysicalFieldEulerEntropyEnvelopeStatus.INVALID_INPUT,
      None,
      tolerance=tolerance,
      message='candidate must be a MocPhysicalFieldEulerReconciliationResult',
    )
  ####

  request = candidate.request
  condition = candidate.shock_front_condition
  if request is None or condition is None or condition.field is None:
    return _failure(
      MocPhysicalFieldEulerEntropyEnvelopeStatus.SOURCE_FAILURE,
      candidate,
      tolerance=tolerance,
      message='candidate lacks its exact request and post-shock source field',
    )
  ####
  source = condition.field
  source_states = tuple(source.post_shock_boundary_states)
  source_pressures = tuple(source.post_shock_boundary_total_pressure_Pa)
  cell_states = tuple(candidate.conservative_states_by_cell)
  polygons = tuple(candidate.cell_vertices_by_cell_m)
  source_cells = tuple(source.cells)
  if not (
    source.converged
    and source.state_sampling_available
    and len(source_states) >= 2
    and len(source_states) == len(source_pressures)
    and all(isfinite(value) and value > 0.0 for value in source_pressures)
    and len(cell_states) == len(polygons) == len(source_cells)
    and len(cell_states) > 0
  ):
    return _failure(
      MocPhysicalFieldEulerEntropyEnvelopeStatus.SOURCE_FAILURE,
      candidate,
      tolerance=tolerance,
      source_count=len(source_states),
      cell_count=len(cell_states),
      message='source field or candidate has incomplete entropy-boundary data',
    )
  ####

  source_lineage_verified = bool(
    request.shock_front_condition is condition
    and tuple(tuple(point) for point in candidate.shock_front_condition.shock_front_points_m)
    == tuple(tuple(point) for point in condition.shock_front_points_m)
    and all(
      tuple(tuple(point) for point in polygon)
      == tuple(tuple(point) for point in source_cell.vertices_xr_m)
      for polygon, source_cell in zip(polygons, source_cells, strict=True)
    )
  )
  if not source_lineage_verified:
    return _failure(
      MocPhysicalFieldEulerEntropyEnvelopeStatus.SOURCE_FAILURE,
      candidate,
      tolerance=tolerance,
      source_count=len(source_states),
      cell_count=len(cell_states),
      message='candidate geometry or shock-source lineage changed',
    )
  ####

  gas_constant = float(request.gas_constant_J_kgK)
  total_temperature = float(request.reference_total_temperature_K)
  gamma = float(source_states[0].gamma)
  if (
    not isfinite(gas_constant)
    or gas_constant <= 0.0
    or not isfinite(total_temperature)
    or total_temperature <= 0.0
    or not isfinite(gamma)
    or gamma <= 1.0
    or any(abs(float(state.gamma) - gamma) > 1.0e-8 for state in source_states)
  ):
    return _failure(
      MocPhysicalFieldEulerEntropyEnvelopeStatus.SOURCE_FAILURE,
      candidate,
      tolerance=tolerance,
      source_count=len(source_states),
      cell_count=len(cell_states),
      message='source entropy requires one calorically perfect gas state model',
    )
  ####

  try:
    source_entropies = []
    for state, total_pressure in zip(source_states, source_pressures, strict=True):
      mach = float(state.mach)
      if not isfinite(mach) or mach < 0.0:
        raise ValueError('shock-source Mach number is invalid')
      ####
      factor = 1.0 + 0.5 * (gamma - 1.0) * mach * mach
      static_pressure = total_pressure / factor ** (gamma / (gamma - 1.0))
      static_temperature = total_temperature / factor
      density = static_pressure / (gas_constant * static_temperature)
      if min(static_pressure, static_temperature, density) <= 0.0:
        raise ValueError('shock-source primitive state is nonpositive')
      ####
      source_entropies.append(
        _entropy_over_R(static_pressure, density, gamma)
      )
    ####

    cell_entropies = []
    for conservative in cell_states:
      if len(conservative) != 4 or not all(isfinite(float(value)) for value in conservative):
        raise ValueError('cell conservative state is incomplete or nonfinite')
      ####
      density = float(conservative[0])
      if density <= 0.0:
        raise ValueError('cell density is nonpositive')
      ####
      velocity_u = float(conservative[1]) / density
      velocity_v = float(conservative[2]) / density
      pressure = (gamma - 1.0) * (
        float(conservative[3])
        - 0.5 * density * (velocity_u * velocity_u + velocity_v * velocity_v)
      )
      if not isfinite(pressure) or pressure <= 0.0:
        raise ValueError('cell static pressure is nonpositive')
      ####
      cell_entropies.append(_entropy_over_R(pressure, density, gamma))
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocPhysicalFieldEulerEntropyEnvelopeStatus.STATE_FAILURE,
      candidate,
      tolerance=tolerance,
      source_count=len(source_states),
      cell_count=len(cell_states),
      message=f'entropy state reconstruction failed: {error}',
    )
  ####

  source_minimum = min(source_entropies)
  source_maximum = max(source_entropies)
  excesses = tuple(
    max(source_minimum - entropy, entropy - source_maximum, 0.0)
    for entropy in cell_entropies
  )
  outside_indices = tuple(
    index for index, excess in enumerate(excesses) if excess > tolerance
  )
  maximum_excess = max(excesses, default=0.0)
  verified = not outside_indices
  return MocPhysicalFieldEulerEntropyEnvelopeAudit(
    status=(
      MocPhysicalFieldEulerEntropyEnvelopeStatus.VERIFIED
      if verified
      else MocPhysicalFieldEulerEntropyEnvelopeStatus.ENVELOPE_FAILURE
    ),
    candidate=candidate,
    source_entropy_minimum_over_R=source_minimum,
    source_entropy_maximum_over_R=source_maximum,
    cell_entropy_minimum_over_R=min(cell_entropies),
    cell_entropy_maximum_over_R=max(cell_entropies),
    maximum_envelope_excess_over_R=maximum_excess,
    outside_source_envelope_cell_count=len(outside_indices),
    outside_source_envelope_cell_indices=outside_indices,
    source_sample_count=len(source_states),
    cell_count=len(cell_states),
    entropy_tolerance_over_R=tolerance,
    source_lineage_verified=source_lineage_verified,
    state_samples_verified=True,
    message=(
      'all conservative cells lie within the necessary post-shock entropy '
      'envelope; pointwise streamline transport remains unproven'
      if verified
      else 'one or more conservative cells lie outside the post-shock entropy envelope'
    ),
  )
####
