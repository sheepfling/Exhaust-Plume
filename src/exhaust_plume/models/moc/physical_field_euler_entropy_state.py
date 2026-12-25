"""Research-only entropy-state reconciliation on a retained MOC mesh.

This candidate advances mass, momentum, and transported ideal-gas entropy as
the four finite-volume state variables. It reconstructs total energy from the
entropy state and retains a separate conservative Euler reconciliation for
independent checking. It does not move the shock or establish global closure.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import exp, isfinite, log, sqrt
from types import MappingProxyType
from typing import Any

import numpy as np

from exhaust_plume.models.moc.physical_field_euler_reconciliation import (
  MocPhysicalFieldEulerReconciliationRequest,
  MocPhysicalFieldEulerReconciliationResult,
  MocPhysicalFieldEulerReconciliationStatus,
  _ambient_pressure_at_x,
  _build_mesh,
  _euler_flux,
  _interpolate_boundary_state,
  _normalise_residuals,
  _primitive as _euler_primitive,
  _residuals as _euler_residuals,
  _source_cell_states,
)
from exhaust_plume.models.moc.physical_field_shock_front import (
  MocPhysicalFieldShockFrontConditionResult,
)

__all__ = (
  'MOC_PHYSICAL_FIELD_EULER_ENTROPY_STATE_MODEL',
  'MocPhysicalFieldEulerEntropyStateReconciliationRequest',
  'MocPhysicalFieldEulerEntropyStateReconciliationResult',
  'MocPhysicalFieldEulerEntropyStateReconciliationStatus',
  'solve_moc_physical_field_euler_entropy_state_reconciliation',
)


MOC_PHYSICAL_FIELD_EULER_ENTROPY_STATE_MODEL = (
  'research-front-aligned-physical-field-euler-entropy-state-v1'
)


class MocPhysicalFieldEulerEntropyStateReconciliationStatus(str, Enum):
  """Outcome of the research entropy-state candidate."""

  CONVERGED_LOCAL_RECONCILIATION = (
    'converged-local-entropy-state-euler-reconciliation'
  )
  INVALID_INPUT = 'invalid_input'
  SOURCE_CLOSURE_FAILURE = 'entropy-state-source-closure-failure'
  GEOMETRY_FAILURE = 'entropy-state-geometry-failure'
  STATE_SAMPLE_FAILURE = 'entropy-state-source-sample-failure'
  POSITIVITY_FAILURE = 'entropy-state-positivity-failure'
  ENTROPY_RESIDUAL_FAILURE = 'entropy-state-transport-residual-failure'
  EULER_RESIDUAL_FAILURE = 'entropy-state-euler-residual-failure'
  BOUNDARY_FAILURE = 'entropy-state-boundary-failure'
####


@dataclass(frozen=True, slots=True)
class MocPhysicalFieldEulerEntropyStateReconciliationRequest:
  """Configuration for one fixed-front entropy-state research solve.

  The wrapped request supplies source geometry, thermodynamic references,
  pseudo-time controls, and local Euler/boundary tolerances. The separate
  entropy tolerance applies to the mass, momentum, and transported-entropy
  equations solved by this candidate.
  """

  euler_request: MocPhysicalFieldEulerReconciliationRequest
  normalized_entropy_residual_tolerance: float = 2.0e-4

  def __post_init__(self) -> None:
    if not isinstance(
      self.euler_request,
      MocPhysicalFieldEulerReconciliationRequest,
    ):
      raise TypeError(
        'euler_request must be a MocPhysicalFieldEulerReconciliationRequest'
      )
    ####
    tolerance = float(self.normalized_entropy_residual_tolerance)
    if not isfinite(tolerance) or tolerance <= 0.0:
      raise ValueError(
        'normalized_entropy_residual_tolerance must be finite and positive'
      )
    ####
    object.__setattr__(self, 'normalized_entropy_residual_tolerance', tolerance)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': MOC_PHYSICAL_FIELD_EULER_ENTROPY_STATE_MODEL,
      'euler_request': self.euler_request.as_report(),
      'normalized_entropy_residual_tolerance': (
        self.normalized_entropy_residual_tolerance
      ),
      'claim_status': 'research-only; global physical closure is not verified',
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocPhysicalFieldEulerEntropyStateReconciliationResult:
  """Entropy-state telemetry plus a separately reported Euler result."""

  status: MocPhysicalFieldEulerEntropyStateReconciliationStatus
  request: MocPhysicalFieldEulerEntropyStateReconciliationRequest | None
  shock_front_condition: MocPhysicalFieldShockFrontConditionResult | None
  entropy_reference_over_R: float | None = None
  source_entropy_minimum_over_R: float | None = None
  source_entropy_maximum_over_R: float | None = None
  entropy_contrast_states_by_cell: tuple[tuple[float, float, float, float], ...] = ()
  normalized_entropy_residuals_by_cell: tuple[
    tuple[float, float, float, float, float], ...
  ] = ()
  normalized_entropy_residual_history: tuple[float, ...] = ()
  maximum_normalized_entropy_residual: float | None = None
  pseudo_iteration_count: int = 0
  euler_reconciliation: MocPhysicalFieldEulerReconciliationResult | None = None
  physical_closure_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocPhysicalFieldEulerEntropyStateReconciliationStatus,
    ):
      raise TypeError('status must be an entropy-state reconciliation status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocPhysicalFieldEulerEntropyStateReconciliationRequest,
    ):
      raise TypeError('request must be an entropy-state reconciliation request')
    ####
    if self.shock_front_condition is not None and not isinstance(
      self.shock_front_condition,
      MocPhysicalFieldShockFrontConditionResult,
    ):
      raise TypeError('shock_front_condition has an invalid type')
    ####
    if self.euler_reconciliation is not None and not isinstance(
      self.euler_reconciliation,
      MocPhysicalFieldEulerReconciliationResult,
    ):
      raise TypeError('euler_reconciliation has an invalid type')
    ####
    for name in (
      'entropy_reference_over_R',
      'source_entropy_minimum_over_R',
      'source_entropy_maximum_over_R',
      'maximum_normalized_entropy_residual',
    ):
      value = getattr(self, name)
      if value is not None:
        value = float(value)
        if not isfinite(value) or (name == 'maximum_normalized_entropy_residual' and value < 0.0):
          raise ValueError(f'{name} must be finite and valid')
        ####
        object.__setattr__(self, name, value)
      ####
    ####
    if (
      isinstance(self.pseudo_iteration_count, bool)
      or not isinstance(self.pseudo_iteration_count, int)
      or self.pseudo_iteration_count < 0
    ):
      raise ValueError('pseudo_iteration_count must be a nonnegative integer')
    ####
    states = tuple(tuple(float(value) for value in row) for row in self.entropy_contrast_states_by_cell)
    residuals = tuple(tuple(float(value) for value in row) for row in self.normalized_entropy_residuals_by_cell)
    history = tuple(float(value) for value in self.normalized_entropy_residual_history)
    if any(len(row) != 4 or not all(isfinite(value) for value in row) for row in states):
      raise ValueError('entropy contrast states must be finite four-component rows')
    ####
    if any(len(row) != 5 or not all(isfinite(value) and value >= 0.0 for value in row) for row in residuals):
      raise ValueError('normalized entropy residual rows must be finite and nonnegative')
    ####
    if any(not isfinite(value) or value < 0.0 for value in history):
      raise ValueError('normalized entropy residual history is invalid')
    ####
    object.__setattr__(self, 'entropy_contrast_states_by_cell', states)
    object.__setattr__(self, 'normalized_entropy_residuals_by_cell', residuals)
    object.__setattr__(self, 'normalized_entropy_residual_history', history)
    object.__setattr__(self, 'message', str(self.message))
    if self.physical_closure_verified or self.global_coupling_verified:
      raise ValueError('entropy-state reconciliation cannot verify global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('entropy-state reconciliation must remain research-only')
    ####
  ####

  @property
  def entropy_system_verified(self) -> bool:
    return bool(
      self.request is not None
      and self.maximum_normalized_entropy_residual is not None
      and self.maximum_normalized_entropy_residual
      <= self.request.normalized_entropy_residual_tolerance
      and self.entropy_contrast_states_by_cell
    )
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocPhysicalFieldEulerEntropyStateReconciliationStatus
      .CONVERGED_LOCAL_RECONCILIATION
      and self.entropy_system_verified
      and self.euler_reconciliation is not None
      and self.euler_reconciliation.converged
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'model': MOC_PHYSICAL_FIELD_EULER_ENTROPY_STATE_MODEL,
      'converged': self.converged,
      'entropy_system_verified': self.entropy_system_verified,
      'normalized_entropy_residual_tolerance': (
        None
        if self.request is None
        else self.request.normalized_entropy_residual_tolerance
      ),
      'maximum_normalized_entropy_residual': (
        self.maximum_normalized_entropy_residual
      ),
      'entropy_reference_over_R': self.entropy_reference_over_R,
      'source_entropy_minimum_over_R': self.source_entropy_minimum_over_R,
      'source_entropy_maximum_over_R': self.source_entropy_maximum_over_R,
      'cell_count': len(self.entropy_contrast_states_by_cell),
      'pseudo_iteration_count': self.pseudo_iteration_count,
      'euler_reconciliation': (
        None
        if self.euler_reconciliation is None
        else self.euler_reconciliation.as_report()
      ),
      'physical_closure_verified': self.physical_closure_verified,
      'global_coupling_verified': self.global_coupling_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def _source_entropy_values(
  condition: MocPhysicalFieldShockFrontConditionResult,
  total_temperature_K: float,
  gas_constant_J_kgK: float,
) -> tuple[float, ...]:
  field_result = condition.field
  if field_result is None:
    raise ValueError('source physical field is unavailable')
  ####
  source_states = tuple(field_result.post_shock_boundary_states)
  source_pressures = tuple(field_result.post_shock_boundary_total_pressure_Pa)
  if len(source_states) < 2 or len(source_states) != len(source_pressures):
    raise ValueError('shock source entropy samples are incomplete')
  ####
  gamma = float(source_states[0].gamma)
  entropies: list[float] = []
  for state, total_pressure in zip(source_states, source_pressures, strict=True):
    factor = 1.0 + 0.5 * (gamma - 1.0) * float(state.mach) ** 2
    pressure = float(total_pressure) / factor ** (gamma / (gamma - 1.0))
    temperature = total_temperature_K / factor
    density = pressure / (gas_constant_J_kgK * temperature)
    if min(pressure, temperature, density) <= 0.0:
      raise ValueError('shock source has a nonpositive thermodynamic state')
    ####
    entropies.append(log(pressure) - gamma * log(density))
  ####
  return tuple(entropies)
####


def _entropy_primitive(
  state: np.ndarray,
  gamma: float,
  gas_constant_J_kgK: float,
  entropy_reference_over_R: float,
) -> tuple[float, float, float, float, float]:
  density = float(state[0])
  if not isfinite(density) or density <= 0.0:
    raise FloatingPointError('entropy-state density is not positive')
  ####
  velocity_u = float(state[1]) / density
  velocity_v = float(state[2]) / density
  entropy_over_R = entropy_reference_over_R + float(state[3]) / density
  log_pressure = entropy_over_R + gamma * log(density)
  if not isfinite(log_pressure) or log_pressure > 700.0 or log_pressure < -700.0:
    raise FloatingPointError('entropy-state pressure is outside the finite range')
  ####
  pressure = exp(log_pressure)
  sound_speed = sqrt(gamma * pressure / density)
  if not all(isfinite(value) and value > 0.0 for value in (pressure, sound_speed)):
    raise FloatingPointError('entropy-state thermodynamics are nonphysical')
  ####
  return density, velocity_u, velocity_v, pressure, sound_speed
####


def _entropy_contrast_from_euler(
  state: np.ndarray,
  gamma: float,
  entropy_reference_over_R: float,
) -> np.ndarray:
  density = float(state[0])
  velocity_u = float(state[1]) / density
  velocity_v = float(state[2]) / density
  pressure = (gamma - 1.0) * (
    float(state[3]) - 0.5 * density * (velocity_u**2 + velocity_v**2)
  )
  if density <= 0.0 or pressure <= 0.0:
    raise FloatingPointError('source sample has nonpositive density or pressure')
  ####
  entropy_contrast = log(pressure) - gamma * log(density) - entropy_reference_over_R
  return np.array(
    (density, float(state[1]), float(state[2]), density * entropy_contrast),
    dtype=float,
  )
####


def _euler_from_entropy_contrast(
  state: np.ndarray,
  gamma: float,
  gas_constant_J_kgK: float,
  entropy_reference_over_R: float,
) -> np.ndarray:
  density, velocity_u, velocity_v, pressure, _sound_speed = _entropy_primitive(
    state,
    gamma,
    gas_constant_J_kgK,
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
  gas_constant_J_kgK: float,
  entropy_reference_over_R: float,
) -> tuple[np.ndarray, float]:
  density, velocity_u, velocity_v, pressure, sound_speed = _entropy_primitive(
    state,
    gamma,
    gas_constant_J_kgK,
    entropy_reference_over_R,
  )
  normal_velocity = velocity_u * normal_x + velocity_v * normal_y
  entropy_contrast = float(state[3]) / density
  return (
    np.array(
      (
        density * normal_velocity,
        density * velocity_u * normal_velocity + pressure * normal_x,
        density * velocity_v * normal_velocity + pressure * normal_y,
        density * normal_velocity * entropy_contrast,
      ),
      dtype=float,
    ),
    abs(normal_velocity) + sound_speed,
  )
####


def _entropy_rusanov_flux(
  left: np.ndarray,
  right: np.ndarray,
  normal_x: float,
  normal_y: float,
  length_m: float,
  gamma: float,
  gas_constant_J_kgK: float,
  entropy_reference_over_R: float,
) -> tuple[np.ndarray, float]:
  left_flux, left_wave = _entropy_flux(
    left,
    normal_x,
    normal_y,
    gamma,
    gas_constant_J_kgK,
    entropy_reference_over_R,
  )
  right_flux, right_wave = _entropy_flux(
    right,
    normal_x,
    normal_y,
    gamma,
    gas_constant_J_kgK,
    entropy_reference_over_R,
  )
  wave = max(left_wave, right_wave)
  return (
    0.5 * (left_flux + right_flux) - 0.5 * wave * (right - left)
  ) * length_m, wave
####


def _entropy_wall_flux(
  state: np.ndarray,
  normal_x: float,
  normal_y: float,
  length_m: float,
  gamma: float,
  gas_constant_J_kgK: float,
  entropy_reference_over_R: float,
  pressure_override: float | None = None,
) -> tuple[np.ndarray, float, float, float]:
  _density, velocity_u, velocity_v, pressure, sound_speed = _entropy_primitive(
    state,
    gamma,
    gas_constant_J_kgK,
    entropy_reference_over_R,
  )
  boundary_pressure = pressure if pressure_override is None else pressure_override
  normal_velocity = velocity_u * normal_x + velocity_v * normal_y
  return (
    np.array(
      (0.0, boundary_pressure * normal_x, boundary_pressure * normal_y, 0.0),
      dtype=float,
    )
    * length_m,
    sound_speed,
    pressure,
    normal_velocity,
  )
####


def _entropy_residuals(
  states: np.ndarray,
  mesh: Any,
  condition: MocPhysicalFieldShockFrontConditionResult,
  request: MocPhysicalFieldEulerReconciliationRequest,
  gamma: float,
  entropy_reference_over_R: float,
) -> tuple[
  np.ndarray,
  np.ndarray,
  tuple[float, ...],
  tuple[float, ...],
  tuple[float, ...],
  tuple[float, ...],
]:
  residual = np.zeros_like(states)
  wave_sums = np.zeros(len(mesh.vertices), dtype=float)
  shock_jumps: list[float] = []
  ambient_pressures: list[float] = []
  ambient_normals: list[float] = []
  centerline_normals: list[float] = []
  field_result = condition.field
  if field_result is None:
    raise ValueError('source physical field is unavailable')
  ####
  shock_points = tuple(condition.shock_front_points_m)
  upstream_states = tuple(field_result.upstream_shock_boundary_states)
  upstream_pressures = tuple(field_result.upstream_shock_boundary_total_pressure_Pa)
  post_shock_states = tuple(field_result.post_shock_boundary_states)
  post_shock_pressures = tuple(field_result.post_shock_boundary_total_pressure_Pa)
  ambient_pressure = field_result.ambient_boundary.ambient_pressure_Pa
  if ambient_pressure is None:
    raise ValueError('source physical field has no ambient pressure')
  ####

  for cell_index, edge_links in enumerate(mesh.edges):
    state = states[cell_index]
    for link in edge_links:
      face = link.boundary
      if face is None:
        if link.neighbor_index is None:
          raise ValueError('internal edge has no neighboring cell')
        ####
        flux, wave = _entropy_rusanov_flux(
          state,
          states[link.neighbor_index],
          link.normal_x,
          link.normal_y,
          link.length_m,
          gamma,
          request.gas_constant_J_kgK,
          entropy_reference_over_R,
        )
      else:
        midpoint = (
          0.5 * (face.first[0] + face.second[0]),
          0.5 * (face.first[1] + face.second[1]),
        )
        if face.kind == 'shock':
          downstream, _ = _interpolate_boundary_state(
            shock_points,
            post_shock_states,
            post_shock_pressures,
            face.path_index,
            midpoint,
            request.reference_total_temperature_K,
            request.gas_constant_J_kgK,
          )
          downstream_entropy = _entropy_contrast_from_euler(
            downstream,
            gamma,
            entropy_reference_over_R,
          )
          flux, wave = _entropy_rusanov_flux(
            state,
            downstream_entropy,
            face.normal_x,
            face.normal_y,
            face.length_m,
            gamma,
            request.gas_constant_J_kgK,
            entropy_reference_over_R,
          )
          upstream, _ = _interpolate_boundary_state(
            shock_points,
            upstream_states,
            upstream_pressures,
            face.path_index,
            midpoint,
            request.reference_total_temperature_K,
            request.gas_constant_J_kgK,
          )
          upstream_flux, _ = _euler_flux(
            upstream,
            face.normal_x,
            face.normal_y,
            gamma,
            request.gas_constant_J_kgK,
          )
          downstream_flux, _ = _euler_flux(
            downstream,
            face.normal_x,
            face.normal_y,
            gamma,
            request.gas_constant_J_kgK,
          )
          shock_jumps.append(
            float(
              np.max(
                np.abs(upstream_flux - downstream_flux)
                / np.maximum(
                  np.maximum(np.abs(upstream_flux), np.abs(downstream_flux)),
                  1.0,
                )
              )
            )
          )
        elif face.kind == 'ambient':
          target_pressure = _ambient_pressure_at_x(
            request,
            midpoint[0],
            position_tolerance_m=request.position_tolerance_m,
            ambient_pressure_Pa=float(ambient_pressure),
          )
          flux, wave, pressure, normal_velocity = _entropy_wall_flux(
            state,
            face.normal_x,
            face.normal_y,
            face.length_m,
            gamma,
            request.gas_constant_J_kgK,
            entropy_reference_over_R,
            target_pressure,
          )
          ambient_pressures.append(abs(pressure - target_pressure))
          ambient_normals.append(abs(normal_velocity))
        elif face.kind == 'centerline':
          flux, wave, _pressure, normal_velocity = _entropy_wall_flux(
            state,
            face.normal_x,
            face.normal_y,
            face.length_m,
            gamma,
            request.gas_constant_J_kgK,
            entropy_reference_over_R,
          )
          centerline_normals.append(abs(normal_velocity))
        elif face.kind == 'terminal':
          flux_density, wave = _entropy_flux(
            state,
            face.normal_x,
            face.normal_y,
            gamma,
            request.gas_constant_J_kgK,
            entropy_reference_over_R,
          )
          flux = flux_density * face.length_m
        else:
          raise ValueError(f'unknown boundary face kind {face.kind!r}')
        ####
      ####
      residual[cell_index] += flux
      wave_sums[cell_index] += wave * link.length_m
    ####
  ####

  return (
    residual,
    wave_sums,
    tuple(shock_jumps),
    tuple(ambient_pressures),
    tuple(ambient_normals),
    tuple(centerline_normals),
  )
####


def _normalise_entropy_residuals(
  states: np.ndarray,
  residual: np.ndarray,
  mesh: Any,
  gamma: float,
  gas_constant_J_kgK: float,
  entropy_reference_over_R: float,
  entropy_scale_over_R: float,
) -> np.ndarray:
  output = np.empty((len(mesh.vertices), 5), dtype=float)
  for index, polygon in enumerate(mesh.vertices):
    density, velocity_u, velocity_v, pressure, sound_speed = _entropy_primitive(
      states[index], gamma, gas_constant_J_kgK, entropy_reference_over_R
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
    entropy_flux_scale = max(
      mass_scale * entropy_scale_over_R,
      1.0e-12,
    )
    output[index, :4] = (
      abs(residual[index, 0]) / mass_scale,
      abs(residual[index, 1]) / momentum_scale,
      abs(residual[index, 2]) / momentum_scale,
      abs(residual[index, 3]) / entropy_flux_scale,
    )
    output[index, 4] = float(np.max(output[index, :4]))
  ####
  return output
####


def _build_euler_reconciliation(
  request: MocPhysicalFieldEulerReconciliationRequest,
  condition: MocPhysicalFieldShockFrontConditionResult,
  mesh: Any,
  states: np.ndarray,
  target_coverage_verified: bool,
  pseudo_iteration_count: int,
) -> MocPhysicalFieldEulerReconciliationResult:
  gamma = float(condition.field.post_shock_boundary_states[0].gamma)  # type: ignore[union-attr]
  (
    raw_residual,
    _wave_sums,
    shock_jumps,
    ambient_pressures,
    ambient_normals,
    centerline_normals,
  ) = _euler_residuals(states, mesh, condition, request, gamma)
  normalized = _normalise_residuals(
    states,
    raw_residual,
    mesh,
    gamma,
    request.gas_constant_J_kgK,
  )
  maximum_euler = float(np.max(normalized[:, 4]))
  maximum_shock = max(shock_jumps, default=0.0)
  maximum_ambient_pressure = max(ambient_pressures, default=0.0)
  maximum_ambient_normal = max(ambient_normals, default=0.0)
  maximum_centerline_normal = max(centerline_normals, default=0.0)
  ambient_pressure = float(condition.field.ambient_boundary.ambient_pressure_Pa)  # type: ignore[union-attr]
  pressure_reference = (
    ambient_pressure
    if request.ambient_pressure_target is None
    else request.ambient_pressure_target.maximum_pressure_Pa
  )
  maximum_speed = max(
    (
      float(np.hypot(u, v) + sound)
      for state in states
      for _rho, u, v, _pressure, sound in (
        _euler_primitive(state, gamma, request.gas_constant_J_kgK),
      )
    ),
    default=0.0,
  )
  mesh_verified = bool(
    mesh.internal_edge_count > 0
    and mesh.boundary_faces
    and all(any(face.kind == kind for face in mesh.boundary_faces) for kind in (
      'shock', 'ambient', 'centerline'
    ))
  )
  euler_verified = maximum_euler <= request.euler_residual_tolerance
  shock_verified = maximum_shock <= request.shock_jump_tolerance
  ambient_verified = bool(
    maximum_ambient_pressure
    <= request.ambient_pressure_tolerance_fraction * pressure_reference
    and maximum_ambient_normal
    <= request.boundary_normal_velocity_tolerance_fraction
    * max(maximum_speed, 1.0e-12)
  )
  centerline_verified = (
    maximum_centerline_normal
    <= request.boundary_normal_velocity_tolerance_fraction
    * max(maximum_speed, 1.0e-12)
  )
  if not euler_verified:
    status = MocPhysicalFieldEulerReconciliationStatus.RESIDUAL_FAILURE
    message = 'entropy-state candidate fails the independent Euler energy residual gate'
  elif not (shock_verified and ambient_verified and centerline_verified):
    status = MocPhysicalFieldEulerReconciliationStatus.BOUNDARY_FAILURE
    message = 'entropy-state candidate fails a shock or material boundary gate'
  else:
    status = MocPhysicalFieldEulerReconciliationStatus.CONVERGED_LOCAL_RECONCILIATION
    message = (
      'entropy-state candidate passes local Euler and boundary gates; global '
      'shock placement, entropy lineage, refinement, and external validation remain open'
    )
  ####
  edge_counts = {
    kind: sum(face.kind == kind for face in mesh.boundary_faces)
    for kind in ('shock', 'ambient', 'centerline', 'terminal')
  }
  coverage = MappingProxyType({
    'mass': True,
    'streamwise_momentum': True,
    'transverse_momentum': True,
    'energy': True,
    'euler': True,
  })
  validity = MappingProxyType({
    name: bool(np.all(np.isfinite(normalized[:, index])))
    for index, name in enumerate((
      'mass', 'streamwise_momentum', 'transverse_momentum', 'energy', 'euler'
    ))
  })
  return MocPhysicalFieldEulerReconciliationResult(
    status=status,
    request=request,
    shock_front_condition=condition,
    cell_vertices_by_cell_m=mesh.vertices,
    cell_centers_m=mesh.centers,
    conservative_states_by_cell=tuple(
      tuple(float(value) for value in state) for state in states
    ),
    residual_channels_by_cell=tuple(
      tuple(float(value) for value in row) for row in normalized
    ),
    residual_history=(),
    shock_jump_residuals=shock_jumps,
    ambient_pressure_residuals_Pa=ambient_pressures,
    ambient_normal_velocity_residuals_m_s=ambient_normals,
    centerline_normal_velocity_residuals_m_s=centerline_normals,
    ambient_pressure_target_residuals_Pa=(
      ambient_pressures if request.ambient_pressure_target is not None else ()
    ),
    terminal_boundary_count=edge_counts['terminal'],
    shock_boundary_edge_count=edge_counts['shock'],
    ambient_boundary_edge_count=edge_counts['ambient'],
    centerline_boundary_edge_count=edge_counts['centerline'],
    internal_edge_count=mesh.internal_edge_count,
    pseudo_iteration_count=pseudo_iteration_count,
    maximum_conservative_euler_residual=maximum_euler,
    maximum_shock_jump_residual=maximum_shock,
    maximum_ambient_pressure_residual_Pa=maximum_ambient_pressure,
    maximum_ambient_normal_velocity_residual_m_s=maximum_ambient_normal,
    maximum_centerline_normal_velocity_residual_m_s=maximum_centerline_normal,
    coupled_euler_field_verified=mesh_verified and euler_verified,
    shock_jump_verified=shock_verified,
    ambient_boundary_verified=ambient_verified,
    centerline_boundary_verified=centerline_verified,
    mesh_verified=mesh_verified,
    conservative_euler_residuals_measured=True,
    conservative_euler_residuals_verified=euler_verified,
    residual_channel_coverage=coverage,
    residual_channel_validity=validity,
    ambient_pressure_target_coverage_verified=target_coverage_verified,
    ambient_pressure_target_consumed=(
      request.ambient_pressure_target is not None and bool(ambient_pressures)
    ),
    message=message,
  )
####


def solve_moc_physical_field_euler_entropy_state_reconciliation(
  request: MocPhysicalFieldEulerEntropyStateReconciliationRequest,
) -> MocPhysicalFieldEulerEntropyStateReconciliationResult:
  """Solve mass/momentum/entropy and independently report Euler energy."""

  if not isinstance(
    request,
    MocPhysicalFieldEulerEntropyStateReconciliationRequest,
  ):
    return MocPhysicalFieldEulerEntropyStateReconciliationResult(
      status=MocPhysicalFieldEulerEntropyStateReconciliationStatus.INVALID_INPUT,
      request=None,
      shock_front_condition=None,
      message='request must be an entropy-state reconciliation request',
    )
  ####
  base_request = request.euler_request
  condition = base_request.shock_front_condition
  if not condition.converged or condition.field is None:
    return MocPhysicalFieldEulerEntropyStateReconciliationResult(
      status=MocPhysicalFieldEulerEntropyStateReconciliationStatus.SOURCE_CLOSURE_FAILURE,
      request=request,
      shock_front_condition=condition,
      message='entropy-state solve requires a converged retained source field',
    )
  ####
  try:
    mesh = _build_mesh(condition, base_request.position_tolerance_m)
    target_coverage = all(
      _ambient_pressure_at_x(
        base_request,
        0.5 * (face.first[0] + face.second[0]),
        position_tolerance_m=base_request.position_tolerance_m,
        ambient_pressure_Pa=float(condition.field.ambient_boundary.ambient_pressure_Pa),
      ) > 0.0
      for face in mesh.boundary_faces
      if face.kind == 'ambient'
    )
    if not target_coverage:
      raise ValueError('ambient pressure target does not cover every ambient face')
    ####
  except (ArithmeticError, TypeError, ValueError, RuntimeError) as error:
    return MocPhysicalFieldEulerEntropyStateReconciliationResult(
      status=MocPhysicalFieldEulerEntropyStateReconciliationStatus.GEOMETRY_FAILURE,
      request=request,
      shock_front_condition=condition,
      message=f'entropy-state mesh construction failed: {error}',
    )
  ####
  try:
    source_entropies = _source_entropy_values(
      condition,
      base_request.reference_total_temperature_K,
      base_request.gas_constant_J_kgK,
    )
    entropy_reference = sum(source_entropies) / len(source_entropies)
    entropy_scale = max(max(source_entropies) - min(source_entropies), 1.0e-8)
    gamma = float(condition.field.post_shock_boundary_states[0].gamma)
    euler_states = _source_cell_states(condition, mesh, base_request)
    states = np.asarray(
      [
        _entropy_contrast_from_euler(state, gamma, entropy_reference)
        for state in euler_states
      ],
      dtype=float,
    )
    for state in states:
      _entropy_primitive(
        state,
        gamma,
        base_request.gas_constant_J_kgK,
        entropy_reference,
      )
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError, IndexError) as error:
    return MocPhysicalFieldEulerEntropyStateReconciliationResult(
      status=MocPhysicalFieldEulerEntropyStateReconciliationStatus.STATE_SAMPLE_FAILURE,
      request=request,
      shock_front_condition=condition,
      message=f'entropy-state source sampling failed: {error}',
    )
  ####

  history: list[float] = []
  positivity_failure = False
  iteration_count = 0
  for iteration in range(base_request.max_pseudo_iterations):
    try:
      residual, wave_sums, *_diagnostics = _entropy_residuals(
        states,
        mesh,
        condition,
        base_request,
        gamma,
        entropy_reference,
      )
      normalized = _normalise_entropy_residuals(
        states,
        residual,
        mesh,
        gamma,
        base_request.gas_constant_J_kgK,
        entropy_reference,
        entropy_scale,
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError, RuntimeError) as error:
      return MocPhysicalFieldEulerEntropyStateReconciliationResult(
        status=MocPhysicalFieldEulerEntropyStateReconciliationStatus.GEOMETRY_FAILURE,
        request=request,
        shock_front_condition=condition,
        message=f'entropy-state residual assembly failed: {error}',
      )
    ####
    maximum_residual = float(np.max(normalized[:, 4]))
    if not isfinite(maximum_residual):
      positivity_failure = True
      break
    ####
    history.append(maximum_residual)
    iteration_count = iteration + 1
    if maximum_residual <= request.normalized_entropy_residual_tolerance:
      break
    ####
    candidate = states.copy()
    for index, area in enumerate(mesh.areas_m2):
      timestep = base_request.cfl_number * area / max(wave_sums[index], 1.0e-12)
      delta = -timestep / area * residual[index]
      relaxation = base_request.relaxation
      accepted = False
      while relaxation >= 1.0e-4:
        trial = states[index] + relaxation * delta
        try:
          _entropy_primitive(
            trial,
            gamma,
            base_request.gas_constant_J_kgK,
            entropy_reference,
          )
        except (ArithmeticError, FloatingPointError, ValueError):
          relaxation *= 0.5
          continue
        ####
        candidate[index] = trial
        accepted = True
        break
      ####
      if not accepted:
        positivity_failure = True
        break
      ####
    ####
    if positivity_failure:
      break
    ####
    states = candidate
  ####

  try:
    final_normalized = np.empty((0, 5), dtype=float)
    final_residual, _final_waves, *_final_diagnostics = _entropy_residuals(
      states,
      mesh,
      condition,
      base_request,
      gamma,
      entropy_reference,
    )
    final_normalized = _normalise_entropy_residuals(
      states,
      final_residual,
      mesh,
      gamma,
      base_request.gas_constant_J_kgK,
      entropy_reference,
      entropy_scale,
    )
    maximum_entropy_residual = float(np.max(final_normalized[:, 4]))
    conservative_states = np.asarray(
      [
        _euler_from_entropy_contrast(
          state,
          gamma,
          base_request.gas_constant_J_kgK,
          entropy_reference,
        )
        for state in states
      ],
      dtype=float,
    )
    euler_request = replace(
      base_request,
      source=MOC_PHYSICAL_FIELD_EULER_ENTROPY_STATE_MODEL,
    )
    euler_result = _build_euler_reconciliation(
      euler_request,
      condition,
      mesh,
      conservative_states,
      target_coverage,
      iteration_count,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError, RuntimeError) as error:
    return MocPhysicalFieldEulerEntropyStateReconciliationResult(
      status=MocPhysicalFieldEulerEntropyStateReconciliationStatus.STATE_SAMPLE_FAILURE,
      request=request,
      shock_front_condition=condition,
      entropy_reference_over_R=entropy_reference,
      source_entropy_minimum_over_R=min(source_entropies),
      source_entropy_maximum_over_R=max(source_entropies),
      entropy_contrast_states_by_cell=tuple(
        tuple(float(value) for value in state) for state in states
      ),
      normalized_entropy_residuals_by_cell=tuple(
        tuple(float(value) for value in row) for row in final_normalized
      ),
      normalized_entropy_residual_history=tuple(history),
      maximum_normalized_entropy_residual=maximum_entropy_residual,
      pseudo_iteration_count=iteration_count,
      message=f'entropy-state finalization failed: {error}',
    )
  ####

  entropy_verified = bool(
    not positivity_failure
    and maximum_entropy_residual <= request.normalized_entropy_residual_tolerance
  )
  if positivity_failure:
    status = MocPhysicalFieldEulerEntropyStateReconciliationStatus.POSITIVITY_FAILURE
    message = 'entropy-state update could not retain a positive thermodynamic state'
  elif not entropy_verified:
    status = MocPhysicalFieldEulerEntropyStateReconciliationStatus.ENTROPY_RESIDUAL_FAILURE
    message = 'normalized mass/momentum/entropy residual tolerance was not reached'
  elif euler_result.status is MocPhysicalFieldEulerReconciliationStatus.RESIDUAL_FAILURE:
    status = MocPhysicalFieldEulerEntropyStateReconciliationStatus.EULER_RESIDUAL_FAILURE
    message = 'transported-entropy solve converged but the independent Euler residual remains open'
  elif not euler_result.converged:
    status = MocPhysicalFieldEulerEntropyStateReconciliationStatus.BOUNDARY_FAILURE
    message = 'transported-entropy solve converged but an independent Euler boundary gate remains open'
  else:
    status = MocPhysicalFieldEulerEntropyStateReconciliationStatus.CONVERGED_LOCAL_RECONCILIATION
    message = (
      'local entropy transport and conservative Euler checks pass; global '
      'shock placement, streamline lineage, refinement, and external validation remain open'
    )
  ####
  return MocPhysicalFieldEulerEntropyStateReconciliationResult(
    status=status,
    request=request,
    shock_front_condition=condition,
    entropy_reference_over_R=entropy_reference,
    source_entropy_minimum_over_R=min(source_entropies),
    source_entropy_maximum_over_R=max(source_entropies),
    entropy_contrast_states_by_cell=tuple(
      tuple(float(value) for value in state) for state in states
    ),
    normalized_entropy_residuals_by_cell=tuple(
      tuple(float(value) for value in row) for row in final_normalized
    ),
    normalized_entropy_residual_history=tuple(history),
    maximum_normalized_entropy_residual=maximum_entropy_residual,
    pseudo_iteration_count=iteration_count,
    euler_reconciliation=euler_result,
    message=message,
  )
####
