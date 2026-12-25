"""Independent audits for fixed-front entropy-state Euler reconciliation."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import exp, isfinite, log, sqrt
from types import MappingProxyType
from typing import Mapping

import numpy as np

from exhaust_plume.models.moc.physical_field_euler_entropy_state import (
  MocPhysicalFieldEulerEntropyStateReconciliationResult,
)
from exhaust_plume.validation.moc_physical_field_euler_entropy_envelope import (
  MocPhysicalFieldEulerEntropyEnvelopeAudit,
  measure_moc_physical_field_euler_entropy_envelope,
)
from exhaust_plume.validation.moc_physical_field_euler_reconciliation import (
  MocPhysicalFieldEulerReconciliationAudit,
  _edge_key,
  _interpolate_state,
  _normal,
  _path_map,
  _signed_area,
  _target_pressure_at_x,
  measure_moc_physical_field_euler_reconciliation,
)

__all__ = (
  'MOC_PHYSICAL_FIELD_EULER_ENTROPY_STATE_AUDIT_OPERATOR_ID',
  'MOC_PHYSICAL_FIELD_EULER_ENTROPY_STATE_ENERGY_FLUX_AUDIT_OPERATOR_ID',
  'MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceAudit',
  'MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus',
  'MocPhysicalFieldEulerEntropyStateEnergyFluxCellBalance',
  'MocPhysicalFieldEulerEntropyStateReconciliationAudit',
  'MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus',
  'measure_moc_physical_field_euler_entropy_state_energy_flux_balance',
  'measure_moc_physical_field_euler_entropy_state_reconciliation',
)

MOC_PHYSICAL_FIELD_EULER_ENTROPY_STATE_AUDIT_OPERATOR_ID = (
  'op.moc.physical-field-euler-entropy-state-reconciliation-audit'
)
MOC_PHYSICAL_FIELD_EULER_ENTROPY_STATE_ENERGY_FLUX_AUDIT_OPERATOR_ID = (
  'op.moc.physical-field-euler-entropy-state-energy-flux-balance-audit'
)


class MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus(str, Enum):
  """Outcome of the independent per-cell Euler energy-flux replay."""

  VERIFIED = 'verified-euler-energy-flux-balance-replay'
  INVALID_INPUT = 'invalid_input'
  SOURCE_FAILURE = 'energy-flux-audit-source-failure'
  GEOMETRY_FAILURE = 'energy-flux-audit-geometry-failure'
  STATE_FAILURE = 'energy-flux-audit-state-failure'
  FLUX_FAILURE = 'energy-flux-audit-flux-failure'
  REPORT_MISMATCH = 'energy-flux-audit-report-mismatch'
####


@dataclass(frozen=True, slots=True)
class MocPhysicalFieldEulerEntropyStateEnergyFluxCellBalance:
  """Independent integrated Euler energy-flux terms for one polygon cell.

  Fluxes are integrated over planar edge length and therefore use W/m for a
  two-dimensional field per unit span.
  """

  cell_index: int
  cell_center_m: tuple[float, float]
  internal_face_neighbor_indices: tuple[int, ...]
  internal_face_energy_fluxes_W_per_m: tuple[float, ...]
  boundary_energy_fluxes_W_per_m: Mapping[str, float]
  ambient_normal_velocities_m_s: tuple[float, ...]
  centerline_normal_velocities_m_s: tuple[float, ...]
  net_energy_flux_residual_W_per_m: float

  def __post_init__(self) -> None:
    if isinstance(self.cell_index, bool) or not isinstance(self.cell_index, int) or self.cell_index < 0:
      raise ValueError('cell_index must be a nonnegative integer')
    ####
    center = tuple(float(value) for value in self.cell_center_m)
    neighbors = tuple(self.internal_face_neighbor_indices)
    internal = tuple(float(value) for value in self.internal_face_energy_fluxes_W_per_m)
    boundary = {str(name): float(value) for name, value in self.boundary_energy_fluxes_W_per_m.items()}
    ambient_normals = tuple(float(value) for value in self.ambient_normal_velocities_m_s)
    centerline_normals = tuple(float(value) for value in self.centerline_normal_velocities_m_s)
    net = float(self.net_energy_flux_residual_W_per_m)
    if len(center) != 2 or not all(isfinite(value) for value in center):
      raise ValueError('cell_center_m must be a finite 2-vector')
    ####
    if len(neighbors) != len(internal) or any(
      isinstance(index, bool) or not isinstance(index, int) or index < 0
      for index in neighbors
    ):
      raise ValueError('internal face neighbors and fluxes must align')
    ####
    if not all(isfinite(value) for value in (*internal, *boundary.values(), *ambient_normals, *centerline_normals, net)):
      raise ValueError('energy flux balance values must be finite')
    ####
    if any(not name for name in boundary):
      raise ValueError('boundary flux kinds must be named')
    ####
    object.__setattr__(self, 'cell_center_m', center)
    object.__setattr__(self, 'internal_face_neighbor_indices', neighbors)
    object.__setattr__(self, 'internal_face_energy_fluxes_W_per_m', internal)
    object.__setattr__(self, 'boundary_energy_fluxes_W_per_m', MappingProxyType(boundary))
    object.__setattr__(self, 'ambient_normal_velocities_m_s', ambient_normals)
    object.__setattr__(self, 'centerline_normal_velocities_m_s', centerline_normals)
    object.__setattr__(self, 'net_energy_flux_residual_W_per_m', net)
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'cell_index': self.cell_index,
      'cell_center_m': list(self.cell_center_m),
      'internal_face_neighbor_indices': list(self.internal_face_neighbor_indices),
      'internal_face_energy_fluxes_W_per_m': list(self.internal_face_energy_fluxes_W_per_m),
      'boundary_energy_fluxes_W_per_m': dict(self.boundary_energy_fluxes_W_per_m),
      'ambient_normal_velocities_m_s': list(self.ambient_normal_velocities_m_s),
      'centerline_normal_velocities_m_s': list(self.centerline_normal_velocities_m_s),
      'net_energy_flux_residual_W_per_m': self.net_energy_flux_residual_W_per_m,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceAudit:
  """Independent cellwise face-flux evidence for a fixed-front candidate."""

  status: MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus
  candidate: MocPhysicalFieldEulerEntropyStateReconciliationResult | None
  cell_balances_by_cell: tuple[MocPhysicalFieldEulerEntropyStateEnergyFluxCellBalance, ...] = ()
  normalized_energy_residuals_by_cell: tuple[float, ...] = ()
  maximum_shared_face_antisymmetry_error_W_per_m: float | None = None
  residual_report_verified: bool = False
  physical_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus):
      raise TypeError('status must be an energy-flux balance status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate, MocPhysicalFieldEulerEntropyStateReconciliationResult
    ):
      raise TypeError('candidate must be an entropy-state reconciliation result')
    ####
    for name in (
      'residual_report_verified', 'physical_closure_verified',
      'chain_promotion_blocked', 'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.physical_closure_verified or not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('energy-flux balance audit cannot promote a physical claim')
    ####
    balances = tuple(self.cell_balances_by_cell)
    if any(not isinstance(row, MocPhysicalFieldEulerEntropyStateEnergyFluxCellBalance) for row in balances):
      raise TypeError('cell_balances_by_cell has an invalid row')
    ####
    normalized = tuple(float(value) for value in self.normalized_energy_residuals_by_cell)
    if any(not isfinite(value) or value < 0.0 for value in normalized):
      raise ValueError('normalized energy residuals must be finite and nonnegative')
    ####
    if normalized and len(normalized) != len(balances):
      raise ValueError('normalized energy residuals must match the cell balances')
    ####
    if self.maximum_shared_face_antisymmetry_error_W_per_m is not None:
      value = float(self.maximum_shared_face_antisymmetry_error_W_per_m)
      if not isfinite(value) or value < 0.0:
        raise ValueError('shared-face antisymmetry error must be finite and nonnegative')
      ####
      object.__setattr__(self, 'maximum_shared_face_antisymmetry_error_W_per_m', value)
    ####
    object.__setattr__(self, 'cell_balances_by_cell', balances)
    object.__setattr__(self, 'normalized_energy_residuals_by_cell', normalized)
    object.__setattr__(self, 'message', str(self.message))
    if self.converged and not (
      self.candidate is not None
      and balances
      and normalized
      and self.residual_report_verified
      and self.maximum_shared_face_antisymmetry_error_W_per_m is not None
    ):
      raise ValueError('verified energy-flux audit is missing replay evidence')
    ####
  ####

  @property
  def converged(self) -> bool:
    return self.status is MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus.VERIFIED
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'status': self.status.value,
      'operator_id': MOC_PHYSICAL_FIELD_EULER_ENTROPY_STATE_ENERGY_FLUX_AUDIT_OPERATOR_ID,
      'converged': self.converged,
      'cell_count': len(self.cell_balances_by_cell),
      'cell_balances_by_cell': [row.as_report() for row in self.cell_balances_by_cell],
      'normalized_energy_residuals_by_cell': list(self.normalized_energy_residuals_by_cell),
      'maximum_shared_face_antisymmetry_error_W_per_m': self.maximum_shared_face_antisymmetry_error_W_per_m,
      'residual_report_verified': self.residual_report_verified,
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


class MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus(str, Enum):
  """Outcome of independent entropy, energy, and source-envelope replay."""

  VERIFIED = 'verified-local-entropy-state-euler-reconciliation'
  INVALID_INPUT = 'invalid_input'
  SOURCE_FAILURE = 'entropy-state-audit-source-failure'
  GEOMETRY_FAILURE = 'entropy-state-audit-geometry-failure'
  STATE_FAILURE = 'entropy-state-audit-state-failure'
  TRANSPORT_RESIDUAL_FAILURE = 'entropy-state-audit-transport-residual-failure'
  EULER_FAILURE = 'entropy-state-audit-euler-failure'
  ENVELOPE_FAILURE = 'entropy-state-audit-source-envelope-failure'
####


@dataclass(frozen=True, slots=True)
class MocPhysicalFieldEulerEntropyStateReconciliationAudit:
  """Evidence independently reconstructed from one entropy-state result."""

  status: MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus
  candidate: MocPhysicalFieldEulerEntropyStateReconciliationResult | None
  operator_id: str = MOC_PHYSICAL_FIELD_EULER_ENTROPY_STATE_AUDIT_OPERATOR_ID
  source_lineage_verified: bool = False
  geometry_verified: bool = False
  entropy_state_conservative_link_verified: bool = False
  entropy_flux_residuals_recomputed: bool = False
  entropy_residual_report_verified: bool = False
  maximum_normalized_entropy_residual: float | None = None
  euler_audit: MocPhysicalFieldEulerReconciliationAudit | None = None
  entropy_envelope_audit: MocPhysicalFieldEulerEntropyEnvelopeAudit | None = None
  physical_closure_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus,
    ):
      raise TypeError('status must be an entropy-state reconciliation audit status')
    ####
    if self.candidate is not None and not isinstance(
      self.candidate,
      MocPhysicalFieldEulerEntropyStateReconciliationResult,
    ):
      raise TypeError('candidate must be an entropy-state reconciliation result')
    ####
    for name in (
      'source_lineage_verified',
      'geometry_verified',
      'entropy_state_conservative_link_verified',
      'entropy_flux_residuals_recomputed',
      'entropy_residual_report_verified',
      'physical_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.physical_closure_verified or not self.chain_promotion_blocked:
      raise ValueError('entropy-state audit cannot promote global or physical closure')
    ####
    if self.production_claim_allowed:
      raise ValueError('entropy-state audit cannot permit production claims')
    ####
    if self.maximum_normalized_entropy_residual is not None:
      value = float(self.maximum_normalized_entropy_residual)
      if not isfinite(value) or value < 0.0:
        raise ValueError('maximum normalized entropy residual is invalid')
      ####
      object.__setattr__(self, 'maximum_normalized_entropy_residual', value)
    ####
    object.__setattr__(self, 'message', str(self.message))
    if self.converged and not (
      self.source_lineage_verified
      and self.geometry_verified
      and self.entropy_state_conservative_link_verified
      and self.entropy_flux_residuals_recomputed
      and self.entropy_residual_report_verified
      and self.euler_audit is not None
      and self.euler_audit.converged
      and self.entropy_envelope_audit is not None
      and self.entropy_envelope_audit.converged
      and self.candidate is not None
      and self.candidate.converged
    ):
      raise ValueError('verified entropy-state audit lacks one or more required gates')
    ####
  ####

  @property
  def converged(self) -> bool:
    return self.status is MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus.VERIFIED
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'status': self.status.value,
      'operator_id': self.operator_id,
      'converged': self.converged,
      'source_lineage_verified': self.source_lineage_verified,
      'geometry_verified': self.geometry_verified,
      'entropy_state_conservative_link_verified': (
        self.entropy_state_conservative_link_verified
      ),
      'entropy_flux_residuals_recomputed': self.entropy_flux_residuals_recomputed,
      'entropy_residual_report_verified': self.entropy_residual_report_verified,
      'maximum_normalized_entropy_residual': (
        self.maximum_normalized_entropy_residual
      ),
      'euler_audit': None if self.euler_audit is None else self.euler_audit.as_report(),
      'entropy_envelope_audit': (
        None
        if self.entropy_envelope_audit is None
        else self.entropy_envelope_audit.as_report()
      ),
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def _entropy_source_values(
  candidate: MocPhysicalFieldEulerEntropyStateReconciliationResult,
) -> tuple[float, ...]:
  request = candidate.request
  condition = candidate.shock_front_condition
  if request is None or condition is None or condition.field is None:
    raise ValueError('candidate has no exact request-bound shock source')
  ####
  source = condition.field
  gamma = float(source.post_shock_boundary_states[0].gamma)
  total_temperature = request.euler_request.reference_total_temperature_K
  gas_constant = request.euler_request.gas_constant_J_kgK
  values: list[float] = []
  for state, total_pressure in zip(
    source.post_shock_boundary_states,
    source.post_shock_boundary_total_pressure_Pa,
    strict=True,
  ):
    factor = 1.0 + 0.5 * (gamma - 1.0) * float(state.mach) ** 2
    pressure = float(total_pressure) / factor ** (gamma / (gamma - 1.0))
    temperature = total_temperature / factor
    density = pressure / (gas_constant * temperature)
    if min(pressure, temperature, density) <= 0.0:
      raise ValueError('source entropy replay produced a nonpositive state')
    ####
    values.append(log(pressure) - gamma * log(density))
  ####
  return tuple(values)
####


def _entropy_primitive(
  state: np.ndarray,
  gamma: float,
  entropy_reference_over_R: float,
) -> tuple[float, float, float, float, float]:
  density = float(state[0])
  if not isfinite(density) or density <= 0.0:
    raise ValueError('entropy-state density is invalid')
  ####
  velocity_u = float(state[1]) / density
  velocity_v = float(state[2]) / density
  entropy_over_R = entropy_reference_over_R + float(state[3]) / density
  log_pressure = entropy_over_R + gamma * log(density)
  if not isfinite(log_pressure) or not -700.0 <= log_pressure <= 700.0:
    raise ValueError('entropy-state pressure is outside the finite range')
  ####
  pressure = exp(log_pressure)
  sound_speed = sqrt(gamma * pressure / density)
  if not all(isfinite(value) and value > 0.0 for value in (pressure, sound_speed)):
    raise ValueError('entropy-state primitive is nonphysical')
  ####
  return density, velocity_u, velocity_v, pressure, sound_speed
####


def _entropy_state_from_euler(
  state: np.ndarray,
  gamma: float,
  entropy_reference_over_R: float,
) -> np.ndarray:
  density = float(state[0])
  velocity_u = float(state[1]) / density
  velocity_v = float(state[2]) / density
  pressure = (gamma - 1.0) * (
    float(state[3])
    - 0.5 * density * (velocity_u**2 + velocity_v**2)
  )
  entropy_contrast = log(pressure) - gamma * log(density) - entropy_reference_over_R
  return np.array(
    (density, state[1], state[2], density * entropy_contrast),
    dtype=float,
  )
####


def _euler_state_from_entropy(
  state: np.ndarray,
  gamma: float,
  entropy_reference_over_R: float,
) -> np.ndarray:
  density, velocity_u, velocity_v, pressure, _sound_speed = _entropy_primitive(
    state,
    gamma,
    entropy_reference_over_R,
  )
  return np.array(
    (
      density,
      density * velocity_u,
      density * velocity_v,
      pressure / (gamma - 1.0)
      + 0.5 * density * (velocity_u**2 + velocity_v**2),
    ),
    dtype=float,
  )
####


def _entropy_flux(
  state: np.ndarray,
  normal_x: float,
  normal_y: float,
  gamma: float,
  entropy_reference_over_R: float,
) -> tuple[np.ndarray, float]:
  density, velocity_u, velocity_v, pressure, sound_speed = _entropy_primitive(
    state,
    gamma,
    entropy_reference_over_R,
  )
  normal_velocity = velocity_u * normal_x + velocity_v * normal_y
  entropy_contrast = float(state[3]) / density
  return np.array((
    density * normal_velocity,
    density * velocity_u * normal_velocity + pressure * normal_x,
    density * velocity_v * normal_velocity + pressure * normal_y,
    density * normal_velocity * entropy_contrast,
  )), abs(normal_velocity) + sound_speed
####


def _rusanov_entropy_flux(
  left: np.ndarray,
  right: np.ndarray,
  normal_x: float,
  normal_y: float,
  length_m: float,
  gamma: float,
  entropy_reference_over_R: float,
) -> np.ndarray:
  left_flux, left_wave = _entropy_flux(
    left, normal_x, normal_y, gamma, entropy_reference_over_R
  )
  right_flux, right_wave = _entropy_flux(
    right, normal_x, normal_y, gamma, entropy_reference_over_R
  )
  return (
    0.5 * (left_flux + right_flux)
    - 0.5 * max(left_wave, right_wave) * (right - left)
  ) * length_m
####


def _normalised_entropy_residuals(
  states: np.ndarray,
  raw_residual: np.ndarray,
  polygons: tuple[tuple[tuple[float, float], ...], ...],
  gamma: float,
  entropy_reference_over_R: float,
  entropy_scale_over_R: float,
) -> np.ndarray:
  output = np.empty((len(polygons), 5), dtype=float)
  for index, polygon in enumerate(polygons):
    density, velocity_u, velocity_v, pressure, sound_speed = _entropy_primitive(
      states[index], gamma, entropy_reference_over_R
    )
    perimeter = sum(
      float(
        np.hypot(
          polygon[(edge_index + 1) % len(polygon)][0] - polygon[edge_index][0],
          polygon[(edge_index + 1) % len(polygon)][1] - polygon[edge_index][1],
        )
      )
      for edge_index in range(len(polygon))
    )
    mass_scale = max(density * sound_speed * perimeter, 1.0e-12)
    momentum_scale = max(
      (density * (velocity_u**2 + velocity_v**2) + pressure) * perimeter,
      1.0e-12,
    )
    entropy_scale = max(mass_scale * entropy_scale_over_R, 1.0e-12)
    output[index, :4] = (
      abs(raw_residual[index, 0]) / mass_scale,
      abs(raw_residual[index, 1]) / momentum_scale,
      abs(raw_residual[index, 2]) / momentum_scale,
      abs(raw_residual[index, 3]) / entropy_scale,
    )
    output[index, 4] = float(np.max(output[index, :4]))
  ####
  return output
####


def _independent_entropy_residuals(
  candidate: MocPhysicalFieldEulerEntropyStateReconciliationResult,
  entropy_reference_over_R: float,
  entropy_scale_over_R: float,
) -> np.ndarray:
  request = candidate.request.euler_request  # type: ignore[union-attr]
  condition = candidate.shock_front_condition
  if condition is None or condition.field is None:
    raise ValueError('candidate has no source field')
  ####
  polygons = tuple(candidate.euler_reconciliation.cell_vertices_by_cell_m)  # type: ignore[union-attr]
  states = np.asarray(candidate.entropy_contrast_states_by_cell, dtype=float)
  gamma = float(condition.field.post_shock_boundary_states[0].gamma)
  tolerance = request.position_tolerance_m
  paths = _path_map(condition, tolerance)
  edges: dict[
    tuple[tuple[int, int], tuple[int, int]],
    list[tuple[int, int, tuple[float, float], tuple[float, float]]],
  ] = {}
  for cell_index, polygon in enumerate(polygons):
    if len(polygon) not in (3, 4):
      raise ValueError('entropy audit found an unsupported cell polygon')
    ####
    for edge_index, (first, second) in enumerate(zip(polygon, (*polygon[1:], polygon[0]))):
      edges.setdefault(_edge_key(first, second, tolerance), []).append(
        (cell_index, edge_index, first, second)
      )
    ####
  ####

  source = condition.field
  shock_points = tuple(condition.shock_front_points_m)
  post_states = tuple(source.post_shock_boundary_states)
  post_pressures = tuple(source.post_shock_boundary_total_pressure_Pa)
  ambient_pressure = source.ambient_boundary.ambient_pressure_Pa
  if ambient_pressure is None:
    raise ValueError('source has no ambient pressure')
  ####
  raw_residual = np.zeros_like(states)
  for key, entries in edges.items():
    if len(entries) == 2:
      first_entry, second_entry = entries
      for current, neighbor in ((first_entry, second_entry), (second_entry, first_entry)):
        cell_index, _edge_index, first, second = current
        nx, ny, length = _normal(first, second, _signed_area(polygons[cell_index]))
        raw_residual[cell_index] += _rusanov_entropy_flux(
          states[cell_index], states[neighbor[0]], nx, ny, length,
          gamma, entropy_reference_over_R,
        )
      ####
      continue
    ####
    if len(entries) != 1:
      raise ValueError('entropy audit found a non-manifold cell edge')
    ####
    cell_index, _edge_index, first, second = entries[0]
    nx, ny, length = _normal(first, second, _signed_area(polygons[cell_index]))
    midpoint = (0.5 * (first[0] + second[0]), 0.5 * (first[1] + second[1]))
    boundary = paths.get(key)
    if boundary is not None and boundary[0] == 'shock':
      downstream, _ = _interpolate_state(
        shock_points,
        post_states,
        post_pressures,
        boundary[1],
        midpoint,
        request.reference_total_temperature_K,
        request.gas_constant_J_kgK,
      )
      downstream_entropy = _entropy_state_from_euler(
        downstream, gamma, entropy_reference_over_R
      )
      raw_residual[cell_index] += _rusanov_entropy_flux(
        states[cell_index], downstream_entropy, nx, ny, length,
        gamma, entropy_reference_over_R,
      )
    elif boundary is not None and boundary[0] == 'ambient':
      target = _target_pressure_at_x(
        request.ambient_pressure_target,
        midpoint[0],
        position_tolerance_m=tolerance,
        fallback_pressure_Pa=float(ambient_pressure),
      )
      raw_residual[cell_index] += np.array((0.0, target * nx, target * ny, 0.0)) * length
    elif boundary is not None and boundary[0] == 'centerline':
      _rho, _u, _v, pressure, _a = _entropy_primitive(
        states[cell_index], gamma, entropy_reference_over_R
      )
      raw_residual[cell_index] += np.array((0.0, pressure * nx, pressure * ny, 0.0)) * length
    else:
      flux, _wave = _entropy_flux(
        states[cell_index], nx, ny, gamma, entropy_reference_over_R
      )
      raw_residual[cell_index] += flux * length
    ####
  ####
  return _normalised_entropy_residuals(
    states,
    raw_residual,
    polygons,
    gamma,
    entropy_reference_over_R,
    entropy_scale_over_R,
  )
####


def measure_moc_physical_field_euler_entropy_state_reconciliation(
  candidate: MocPhysicalFieldEulerEntropyStateReconciliationResult,
) -> MocPhysicalFieldEulerEntropyStateReconciliationAudit:
  """Independently replay entropy fluxes, state conversion, energy, and envelope."""

  if not isinstance(candidate, MocPhysicalFieldEulerEntropyStateReconciliationResult):
    return MocPhysicalFieldEulerEntropyStateReconciliationAudit(
      status=MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus.INVALID_INPUT,
      candidate=None,
      message='candidate must be an entropy-state reconciliation result',
    )
  ####
  request = candidate.request
  condition = candidate.shock_front_condition
  euler_result = candidate.euler_reconciliation
  if request is None or condition is None or condition.field is None or euler_result is None:
    return MocPhysicalFieldEulerEntropyStateReconciliationAudit(
      status=MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus.SOURCE_FAILURE,
      candidate=candidate,
      message='candidate is missing its exact source or Euler reconciliation',
    )
  ####
  try:
    source_entropies = _entropy_source_values(candidate)
    entropy_reference = sum(source_entropies) / len(source_entropies)
    entropy_scale = max(max(source_entropies) - min(source_entropies), 1.0e-8)
    source_lineage = bool(
      request.euler_request.shock_front_condition is condition
      and euler_result.shock_front_condition is condition
      and euler_result.request is not None
      and euler_result.request.shock_front_condition is condition
      and len(euler_result.cell_vertices_by_cell_m) == len(condition.field.cells)
      and all(
        tuple(tuple(point) for point in polygon)
        == tuple(tuple(point) for point in source_cell.vertices_xr_m)
        for polygon, source_cell in zip(
          euler_result.cell_vertices_by_cell_m,
          condition.field.cells,
          strict=True,
        )
      )
      and abs(float(candidate.entropy_reference_over_R) - entropy_reference) <= 1.0e-10
    )
    if not source_lineage:
      raise ValueError('candidate changed its source condition, geometry, or entropy reference')
    ####
    gamma = float(condition.field.post_shock_boundary_states[0].gamma)
    entropy_states = np.asarray(candidate.entropy_contrast_states_by_cell, dtype=float)
    euler_states = np.asarray(euler_result.conservative_states_by_cell, dtype=float)
    if entropy_states.shape != euler_states.shape or entropy_states.shape != (len(condition.field.cells), 4):
      raise ValueError('entropy and conservative state arrays do not align')
    ####
    reconstructed = np.asarray(
      [
        _euler_state_from_entropy(state, gamma, entropy_reference)
        for state in entropy_states
      ],
      dtype=float,
    )
    state_link = bool(np.allclose(reconstructed, euler_states, rtol=1.0e-10, atol=1.0e-8))
    if not state_link:
      raise ArithmeticError('entropy states do not reconstruct the reported Euler states')
    ####
    independently_recomputed = _independent_entropy_residuals(
      candidate,
      entropy_reference,
      entropy_scale,
    )
    reported = np.asarray(candidate.normalized_entropy_residuals_by_cell, dtype=float)
    residual_report_verified = bool(
      reported.shape == independently_recomputed.shape
      and np.allclose(reported, independently_recomputed, rtol=1.0e-7, atol=1.0e-10)
      and candidate.maximum_normalized_entropy_residual is not None
      and abs(
        candidate.maximum_normalized_entropy_residual
        - float(np.max(independently_recomputed[:, 4]))
      ) <= 1.0e-7 * max(1.0, float(np.max(independently_recomputed[:, 4])))
    )
    maximum_entropy_residual = float(np.max(independently_recomputed[:, 4]))
  except (ArithmeticError, FloatingPointError, IndexError, TypeError, ValueError) as error:
    return MocPhysicalFieldEulerEntropyStateReconciliationAudit(
      status=MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus.STATE_FAILURE,
      candidate=candidate,
      message=f'independent entropy-state replay failed: {error}',
    )
  ####

  euler_audit = measure_moc_physical_field_euler_reconciliation(euler_result)
  envelope_audit = measure_moc_physical_field_euler_entropy_envelope(euler_result)
  transport_verified = bool(
    residual_report_verified
    and maximum_entropy_residual <= request.normalized_entropy_residual_tolerance
    and candidate.entropy_system_verified
    and candidate.converged
  )
  if not residual_report_verified:
    status = MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus.TRANSPORT_RESIDUAL_FAILURE
    message = 'independent entropy flux reconstruction disagrees with the candidate report'
  elif not transport_verified:
    status = MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus.TRANSPORT_RESIDUAL_FAILURE
    message = 'independent transported-entropy residual exceeds its declared tolerance'
  elif not euler_audit.converged:
    status = MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus.EULER_FAILURE
    message = 'independent conservative Euler or boundary audit remains open'
  elif not envelope_audit.converged:
    status = MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus.ENVELOPE_FAILURE
    message = 'independent source-entropy envelope audit remains open'
  else:
    status = MocPhysicalFieldEulerEntropyStateReconciliationAuditStatus.VERIFIED
    message = (
      'independent entropy transport, source envelope, Euler energy, and '
      'local boundary audits pass; global closure and streamline mapping remain open'
    )
  ####
  return MocPhysicalFieldEulerEntropyStateReconciliationAudit(
    status=status,
    candidate=candidate,
    source_lineage_verified=bool(source_lineage and euler_audit.source_lineage_verified),
    geometry_verified=euler_audit.geometry_verified,
    entropy_state_conservative_link_verified=state_link,
    entropy_flux_residuals_recomputed=True,
    entropy_residual_report_verified=residual_report_verified,
    maximum_normalized_entropy_residual=maximum_entropy_residual,
    euler_audit=euler_audit,
    entropy_envelope_audit=envelope_audit,
    message=message,
  )
####


def _energy_primitive(
  state: np.ndarray,
  gamma: float,
  gas_constant_J_kgK: float,
) -> tuple[float, float, float, float, float, float]:
  density = float(state[0])
  if not isfinite(density) or density <= 0.0:
    raise ValueError('Euler energy-flux state has nonpositive density')
  ####
  velocity_u = float(state[1]) / density
  velocity_v = float(state[2]) / density
  pressure = (gamma - 1.0) * (
    float(state[3]) - 0.5 * density * (velocity_u**2 + velocity_v**2)
  )
  if not isfinite(pressure) or pressure <= 0.0:
    raise ValueError('Euler energy-flux state has nonpositive pressure')
  ####
  sound_speed = sqrt(gamma * pressure / density)
  if not isfinite(sound_speed) or sound_speed <= 0.0:
    raise ValueError('Euler energy-flux state has invalid sound speed')
  ####
  temperature = pressure / (density * gas_constant_J_kgK)
  return density, velocity_u, velocity_v, pressure, sound_speed, temperature
####


def _euler_energy_flux_density(
  state: np.ndarray,
  normal_x: float,
  normal_y: float,
  gamma: float,
  gas_constant_J_kgK: float,
) -> tuple[np.ndarray, float]:
  density, velocity_u, velocity_v, pressure, sound_speed, _temperature = _energy_primitive(
    state, gamma, gas_constant_J_kgK
  )
  normal_velocity = velocity_u * normal_x + velocity_v * normal_y
  flux = np.array(
    (
      density * normal_velocity,
      float(state[1]) * normal_velocity + pressure * normal_x,
      float(state[2]) * normal_velocity + pressure * normal_y,
      (float(state[3]) + pressure) * normal_velocity,
    ),
    dtype=float,
  )
  return flux, abs(normal_velocity) + sound_speed
####


def _euler_energy_rusanov_flux(
  left: np.ndarray,
  right: np.ndarray,
  normal_x: float,
  normal_y: float,
  length_m: float,
  gamma: float,
  gas_constant_J_kgK: float,
) -> np.ndarray:
  left_flux, left_wave = _euler_energy_flux_density(
    left, normal_x, normal_y, gamma, gas_constant_J_kgK
  )
  right_flux, right_wave = _euler_energy_flux_density(
    right, normal_x, normal_y, gamma, gas_constant_J_kgK
  )
  return (
    0.5 * (left_flux + right_flux)
    - 0.5 * max(left_wave, right_wave) * (right - left)
  ) * length_m
####


def measure_moc_physical_field_euler_entropy_state_energy_flux_balance(
  candidate: MocPhysicalFieldEulerEntropyStateReconciliationResult,
) -> MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceAudit:
  """Replay per-cell Rusanov Euler energy fluxes and boundary contributions.

  This diagnostic intentionally uses the current conservative Euler/Rusanov
  identity. It does not certify a different flux scheme or physical closure.
  """

  if not isinstance(candidate, MocPhysicalFieldEulerEntropyStateReconciliationResult):
    return MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceAudit(
      status=MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus.INVALID_INPUT,
      candidate=None,
      message='candidate must be an entropy-state reconciliation result',
    )
  ####
  request = candidate.request
  condition = candidate.shock_front_condition
  euler_result = candidate.euler_reconciliation
  if request is None or condition is None or condition.field is None or euler_result is None:
    return MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceAudit(
      status=MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus.SOURCE_FAILURE,
      candidate=candidate,
      message='candidate is missing its exact source or Euler state result',
    )
  ####
  try:
    polygons = tuple(euler_result.cell_vertices_by_cell_m)
    centers = tuple(euler_result.cell_centers_m)
    if len(polygons) != len(centers) or not polygons:
      raise ValueError('candidate cell geometry is incomplete')
    ####
    if len(polygons) != len(condition.field.cells) or any(
      tuple(tuple(point) for point in polygon)
      != tuple(tuple(point) for point in source_cell.vertices_xr_m)
      for polygon, source_cell in zip(polygons, condition.field.cells, strict=True)
    ):
      return MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceAudit(
        status=MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus.GEOMETRY_FAILURE,
        candidate=candidate,
        message='candidate cell geometry does not match the retained source mesh',
      )
    ####
    if request.euler_request.shock_front_condition is not condition:
      raise ValueError('candidate request does not retain its exact shock source')
    ####
    if (
      euler_result.shock_front_condition is not condition
      or euler_result.request is None
      or euler_result.request.shock_front_condition is not condition
    ):
      return MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceAudit(
        status=MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus.SOURCE_FAILURE,
        candidate=candidate,
        message='Euler candidate is not bound to the exact entropy-state source',
      )
    ####
    gamma = float(condition.field.post_shock_boundary_states[0].gamma)
    gas_constant = request.euler_request.gas_constant_J_kgK
    entropy_reference = candidate.entropy_reference_over_R
    if entropy_reference is None:
      raise ValueError('candidate entropy reference is missing')
    ####
    entropy_states = np.asarray(candidate.entropy_contrast_states_by_cell, dtype=float)
    conservative_states = np.asarray(euler_result.conservative_states_by_cell, dtype=float)
    if entropy_states.shape != conservative_states.shape or conservative_states.shape != (len(polygons), 4):
      raise ValueError('candidate state arrays do not align with the retained mesh')
    ####
    reconstructed = np.asarray(
      [
        _euler_state_from_entropy(state, gamma, entropy_reference)
        for state in entropy_states
      ],
      dtype=float,
    )
    if not np.allclose(reconstructed, conservative_states, rtol=1.0e-10, atol=1.0e-8):
      return MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceAudit(
        status=MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus.STATE_FAILURE,
        candidate=candidate,
        message='Euler states do not match independent entropy-state reconstruction',
      )
    ####
    for state in conservative_states:
      _energy_primitive(state, gamma, gas_constant)
    ####
    tolerance = request.euler_request.position_tolerance_m
    paths = _path_map(condition, tolerance)
    edge_entries: dict[
      tuple[tuple[int, int], tuple[int, int]],
      list[tuple[int, int, tuple[float, float], tuple[float, float]]],
    ] = {}
    for cell_index, polygon in enumerate(polygons):
      if len(polygon) not in (3, 4):
        raise ValueError('energy-flux audit found an unsupported cell polygon')
      ####
      for edge_index, (first, second) in enumerate(zip(polygon, (*polygon[1:], polygon[0]))):
        edge_entries.setdefault(_edge_key(first, second, tolerance), []).append(
          (cell_index, edge_index, first, second)
        )
      ####
    ####
    if any(len(entries) not in (1, 2) for entries in edge_entries.values()):
      raise ValueError('energy-flux audit found a non-manifold mesh edge')
    ####
  except (ArithmeticError, FloatingPointError, IndexError, TypeError, ValueError) as error:
    return MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceAudit(
      status=MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus.GEOMETRY_FAILURE,
      candidate=candidate,
      message=f'independent energy-flux geometry/state audit failed: {error}',
    )
  ####

  internal_neighbors: list[list[int]] = [[] for _ in polygons]
  internal_fluxes: list[list[float]] = [[] for _ in polygons]
  boundary_fluxes: list[dict[str, float]] = [
    {kind: 0.0 for kind in ('shock', 'ambient', 'centerline', 'terminal')}
    for _ in polygons
  ]
  ambient_normals: list[list[float]] = [[] for _ in polygons]
  centerline_normals: list[list[float]] = [[] for _ in polygons]
  shared_face_defects: list[float] = []
  max_face_magnitude = 1.0
  source = condition.field
  shock_points = tuple(condition.shock_front_points_m)
  post_states = tuple(source.post_shock_boundary_states)
  post_pressures = tuple(source.post_shock_boundary_total_pressure_Pa)
  total_temperature = request.euler_request.reference_total_temperature_K

  try:
    for key, entries in edge_entries.items():
      if len(entries) == 2:
        first_entry, second_entry = entries
        side_fluxes: list[float] = []
        for current, neighbor in ((first_entry, second_entry), (second_entry, first_entry)):
          cell_index, _edge_index, first, second = current
          normal_x, normal_y, length = _normal(
            first, second, _signed_area(polygons[cell_index])
          )
          integrated = _euler_energy_rusanov_flux(
            conservative_states[cell_index],
            conservative_states[neighbor[0]],
            normal_x,
            normal_y,
            length,
            gamma,
            gas_constant,
          )
          energy_flux = float(integrated[3])
          internal_neighbors[cell_index].append(neighbor[0])
          internal_fluxes[cell_index].append(energy_flux)
          side_fluxes.append(energy_flux)
          max_face_magnitude = max(max_face_magnitude, abs(energy_flux))
        ####
        shared_face_defects.append(abs(side_fluxes[0] + side_fluxes[1]))
        continue
      ####

      cell_index, _edge_index, first, second = entries[0]
      normal_x, normal_y, length = _normal(
        first, second, _signed_area(polygons[cell_index])
      )
      midpoint = (0.5 * (first[0] + second[0]), 0.5 * (first[1] + second[1]))
      boundary = paths.get(key)
      if boundary is not None and boundary[0] == 'shock':
        downstream, _ = _interpolate_state(
          shock_points,
          post_states,
          post_pressures,
          boundary[1],
          midpoint,
          total_temperature,
          gas_constant,
        )
        integrated = _euler_energy_rusanov_flux(
          conservative_states[cell_index],
          downstream,
          normal_x,
          normal_y,
          length,
          gamma,
          gas_constant,
        )
        kind = 'shock'
      elif boundary is not None and boundary[0] in ('ambient', 'centerline'):
        rho, velocity_u, velocity_v, _pressure, _sound, _temperature = _energy_primitive(
          conservative_states[cell_index], gamma, gas_constant
        )
        normal_velocity = velocity_u * normal_x + velocity_v * normal_y
        if boundary[0] == 'ambient':
          ambient_normals[cell_index].append(normal_velocity)
          kind = 'ambient'
        else:
          centerline_normals[cell_index].append(normal_velocity)
          kind = 'centerline'
        ####
        # An impermeable inviscid wall has zero energy flux. The separately
        # retained normal velocity shows whether the candidate satisfies it.
        integrated = np.zeros(4, dtype=float)
      else:
        physical_flux, _wave = _euler_energy_flux_density(
          conservative_states[cell_index],
          normal_x,
          normal_y,
          gamma,
          gas_constant,
        )
        integrated = physical_flux * length
        kind = 'terminal'
      ####
      energy_flux = float(integrated[3])
      boundary_fluxes[cell_index][kind] += energy_flux
      max_face_magnitude = max(max_face_magnitude, abs(energy_flux))
    ####
  except (ArithmeticError, FloatingPointError, IndexError, TypeError, ValueError) as error:
    return MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceAudit(
      status=MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus.FLUX_FAILURE,
      candidate=candidate,
      message=f'independent energy face-flux replay failed: {error}',
    )
  ####

  cell_balances: list[MocPhysicalFieldEulerEntropyStateEnergyFluxCellBalance] = []
  normalized_energy: list[float] = []
  for cell_index, polygon in enumerate(polygons):
    net = sum(internal_fluxes[cell_index]) + sum(boundary_fluxes[cell_index].values())
    rho, _u, _v, pressure, sound_speed, _temperature = _energy_primitive(
      conservative_states[cell_index], gamma, gas_constant
    )
    perimeter = sum(
      float(np.hypot(
        polygon[(edge_index + 1) % len(polygon)][0] - polygon[edge_index][0],
        polygon[(edge_index + 1) % len(polygon)][1] - polygon[edge_index][1],
      ))
      for edge_index in range(len(polygon))
    )
    energy_scale = max(
      (float(conservative_states[cell_index, 3]) + pressure) * sound_speed * perimeter,
      1.0e-12,
    )
    normalized_energy.append(abs(net) / energy_scale)
    cell_balances.append(
      MocPhysicalFieldEulerEntropyStateEnergyFluxCellBalance(
        cell_index=cell_index,
        cell_center_m=tuple(centers[cell_index]),
        internal_face_neighbor_indices=tuple(internal_neighbors[cell_index]),
        internal_face_energy_fluxes_W_per_m=tuple(internal_fluxes[cell_index]),
        boundary_energy_fluxes_W_per_m=boundary_fluxes[cell_index],
        ambient_normal_velocities_m_s=tuple(ambient_normals[cell_index]),
        centerline_normal_velocities_m_s=tuple(centerline_normals[cell_index]),
        net_energy_flux_residual_W_per_m=net,
      )
    )
  ####

  reported = np.asarray(euler_result.residual_channels_by_cell, dtype=float)
  recomputed = np.asarray(normalized_energy, dtype=float)
  residual_report_verified = bool(
    reported.shape == (len(polygons), 5)
    and np.allclose(reported[:, 3], recomputed, rtol=1.0e-7, atol=1.0e-10)
  )
  maximum_pair_defect = max(shared_face_defects, default=0.0)
  pair_verified = maximum_pair_defect <= 1.0e-10 * max_face_magnitude
  if not pair_verified:
    status = MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus.FLUX_FAILURE
    message = 'shared internal energy fluxes are not equal and opposite'
  elif not residual_report_verified:
    status = MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus.REPORT_MISMATCH
    message = 'independent face-flux sum does not reproduce the Euler residual report'
  else:
    status = MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceStatus.VERIFIED
    message = (
      'independent Rusanov face-flux replay reproduces each cell energy residual; '
      'this verifies accounting only, not physical closure'
    )
  ####
  return MocPhysicalFieldEulerEntropyStateEnergyFluxBalanceAudit(
    status=status,
    candidate=candidate,
    cell_balances_by_cell=tuple(cell_balances),
    normalized_energy_residuals_by_cell=tuple(normalized_energy),
    maximum_shared_face_antisymmetry_error_W_per_m=maximum_pair_defect,
    residual_report_verified=residual_report_verified,
    message=message,
  )
####
