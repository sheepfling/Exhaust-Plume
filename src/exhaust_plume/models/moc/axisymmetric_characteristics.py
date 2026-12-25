"""Local axisymmetric irrotational characteristic intersections.

This is a research MOC primitive for smooth, supersonic, calorically-perfect
flow with one shared isentropic stagnation state. It advances one C+ and one
C- segment to their intersection using the cylindrical compatibility source
terms. It does not construct the nozzle-lip data line, fit shocks, or close a
plume/contact field.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import asin, atan2, cos, exp, isclose, isfinite, log, pi, sin, sqrt, tan
import re

import numpy as np
from scipy.optimize import root

from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryGeometry,
  MocEulerSourceBoundaryProfile,
  measure_moc_euler_source_boundary_profile,
)

__all__ = (
  'AxisymmetricCharacteristicNode',
  'AxisymmetricCharacteristicSourceAdmission',
  'AxisymmetricCharacteristicSourceCell',
  'AxisymmetricCharacteristicSourceAudit',
  'AxisymmetricCharacteristicIntersection',
  'audit_axisymmetric_characteristic_source_profile',
  'build_axisymmetric_characteristic_nodes_from_source_profile',
  'solve_axisymmetric_characteristic_intersection',
)

_SOURCE_UNIFORMITY_TOLERANCE = 2.0e-12


def _positive_float(value: float, name: str) -> float:
  if isinstance(value, bool):
    raise TypeError(f'{name} must be numeric, not bool')
  ####
  result = float(value)
  if not isfinite(result) or result <= 0.0:
    raise ValueError(f'{name} must be finite and positive')
  ####
  return result
####


@dataclass(frozen=True, slots=True)
class AxisymmetricCharacteristicNode:
  """A smooth-flow node with source-fingerprint and thermodynamic metadata."""

  x_m: float
  radius_m: float
  mach: float
  flow_angle_rad: float
  gamma: float
  total_pressure_Pa: float
  total_temperature_K: float
  gas_constant_J_kgK: float
  source_profile_fingerprint: str
  source_profile_cell_index: int | None = None
  source_profile_cell_bounds_m: tuple[float, float] | None = None
  source_profile_cell_average_state: tuple[float, float, float, float] | None = None

  def __post_init__(self) -> None:
    for name in ('x_m', 'radius_m', 'flow_angle_rad'):
      value = getattr(self, name)
      if isinstance(value, bool):
        raise TypeError(f'{name} must be numeric, not bool')
      ####
      value = float(value)
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, value)
    ####
    if self.radius_m <= 0.0:
      raise ValueError('radius_m must be positive away from the symmetry axis')
    ####
    if abs(self.flow_angle_rad) >= 0.5 * pi:
      raise ValueError('flow_angle_rad must lie strictly between -pi/2 and pi/2')
    ####
    if isinstance(self.mach, bool):
      raise TypeError('mach must be numeric, not bool')
    ####
    mach = float(self.mach)
    if not isfinite(mach) or mach <= 1.0:
      raise ValueError('mach must be finite and supersonic')
    ####
    object.__setattr__(self, 'mach', mach)
    if isinstance(self.gamma, bool):
      raise TypeError('gamma must be numeric, not bool')
    ####
    gamma = float(self.gamma)
    if not isfinite(gamma) or gamma <= 1.0:
      raise ValueError('gamma must be finite and greater than one')
    ####
    object.__setattr__(self, 'gamma', gamma)
    for name in (
      'total_pressure_Pa',
      'total_temperature_K',
      'gas_constant_J_kgK',
    ):
      object.__setattr__(self, name, _positive_float(getattr(self, name), name))
    ####
    fingerprint = self.source_profile_fingerprint
    if not isinstance(fingerprint, str) or re.fullmatch(r'[0-9a-f]{64}', fingerprint) is None:
      raise ValueError('source_profile_fingerprint must be a lowercase SHA-256 digest')
    ####
    source_binding = (
      self.source_profile_cell_index,
      self.source_profile_cell_bounds_m,
      self.source_profile_cell_average_state,
    )
    if all(value is None for value in source_binding):
      return
    ####
    if any(value is None for value in source_binding):
      raise ValueError('source-cell binding requires index, bounds, and state together')
    ####
    if (
      isinstance(self.source_profile_cell_index, bool)
      or not isinstance(self.source_profile_cell_index, int)
      or self.source_profile_cell_index < 0
    ):
      raise ValueError('source_profile_cell_index must be a nonnegative integer')
    ####
    bounds = tuple(float(value) for value in self.source_profile_cell_bounds_m)
    if len(bounds) != 2 or any(not isfinite(value) for value in bounds) or bounds[1] <= bounds[0]:
      raise ValueError('source_profile_cell_bounds_m must be an increasing finite pair')
    ####
    if bounds[0] < 0.0:
      raise ValueError('axisymmetric source-cell bounds must be nonnegative radii')
    ####
    state = tuple(float(value) for value in self.source_profile_cell_average_state)
    if len(state) != 4 or any(not isfinite(value) for value in state):
      raise ValueError('source_profile_cell_average_state must contain four finite values')
    ####
    if any(
      not isclose(actual, expected, rel_tol=2.0e-12, abs_tol=2.0e-12)
      for actual, expected in zip(self.conservative_state, state, strict=True)
    ):
      raise ValueError('source-cell state must replay from its characteristic node')
    ####
    object.__setattr__(self, 'source_profile_cell_bounds_m', bounds)
    object.__setattr__(self, 'source_profile_cell_average_state', state)
  ####

  @property
  def mach_angle_rad(self) -> float:
    return asin(1.0 / self.mach)
  ####

  @property
  def conservative_state(self) -> tuple[float, float, float, float]:
    """Return the isentropic ideal-gas state implied by this node."""

    gamma = self.gamma
    mach_factor = 1.0 + 0.5 * (gamma - 1.0) * self.mach**2
    pressure = self.total_pressure_Pa * mach_factor ** (-gamma / (gamma - 1.0))
    temperature = self.total_temperature_K / mach_factor
    density = pressure / (self.gas_constant_J_kgK * temperature)
    sound_speed = sqrt(gamma * pressure / density)
    speed = self.mach * sound_speed
    velocity_x = speed * cos(self.flow_angle_rad)
    velocity_r = speed * sin(self.flow_angle_rad)
    return (
      density,
      density * velocity_x,
      density * velocity_r,
      pressure / (gamma - 1.0) + 0.5 * density * speed**2,
    )
  ####

  @classmethod
  def from_source_profile_cell(
    cls,
    profile: MocEulerSourceBoundaryProfile,
    cell_index: int,
  ) -> AxisymmetricCharacteristicNode:
    """Bind one source-cell average to its annular location and digest."""

    if not isinstance(profile, MocEulerSourceBoundaryProfile):
      raise TypeError('profile must be a MocEulerSourceBoundaryProfile')
    ####
    if profile.geometry is not MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL:
      raise ValueError('axisymmetric characteristic source nodes require radial geometry')
    ####
    if isinstance(cell_index, bool) or not isinstance(cell_index, int):
      raise TypeError('cell_index must be an integer')
    ####
    if not 0 <= cell_index < profile.face_count:
      raise ValueError('cell_index is outside the source profile')
    ####
    if not measure_moc_euler_source_boundary_profile(profile).converged:
      raise ValueError('source profile flux replay did not pass')
    ####
    lower = profile.transverse_face_edges_m[cell_index]
    upper = profile.transverse_face_edges_m[cell_index + 1]
    # The area centroid is the natural representative radius for an annular
    # cell average: integral(r dA) / integral(dA), with dA = 2*pi*r dr.
    radius = (2.0 / 3.0) * (upper**3 - lower**3) / (upper**2 - lower**2)
    state = profile.conservative_states_by_face[cell_index]
    gamma = profile.gamma_by_face[cell_index]
    gas_constant = profile.gas_constant_J_kgK_by_face[cell_index]
    density, momentum_x, momentum_r, energy = state
    velocity_x = momentum_x / density
    velocity_r = momentum_r / density
    pressure = (gamma - 1.0) * (
      energy - 0.5 * (momentum_x**2 + momentum_r**2) / density
    )
    temperature = pressure / (density * gas_constant)
    speed = sqrt(velocity_x**2 + velocity_r**2)
    sound_speed = sqrt(gamma * pressure / density)
    mach = speed / sound_speed
    mach_factor = 1.0 + 0.5 * (gamma - 1.0) * mach**2
    return cls(
      x_m=profile.x_station_m,
      radius_m=radius,
      mach=mach,
      flow_angle_rad=atan2(velocity_r, velocity_x),
      gamma=gamma,
      total_pressure_Pa=pressure * mach_factor ** (gamma / (gamma - 1.0)),
      total_temperature_K=temperature * mach_factor,
      gas_constant_J_kgK=gas_constant,
      source_profile_fingerprint=profile.source_result_fingerprint,
      source_profile_cell_index=cell_index,
      source_profile_cell_bounds_m=(lower, upper),
      source_profile_cell_average_state=state,
    )
  ####
####


class AxisymmetricCharacteristicSourceAdmission(str, Enum):
  """Thermodynamic support for the shared-isentropic MOC component."""

  ADMITTED = 'uniform-isentropic-thermodynamics-admitted'
  NONUNIFORM_THERMODYNAMICS = 'radially-nonuniform-stagnation-or-entropy-state'
  NONUNIFORM_GAS_MODEL = 'radially-nonuniform-gas-model'
  UNSUPPORTED_EQUATION_OF_STATE = 'unsupported-equation-of-state'
  SOURCE_FLUX_REPLAY_FAILED = 'source-profile-flux-replay-failed'
####


@dataclass(frozen=True, slots=True)
class AxisymmetricCharacteristicSourceCell:
  """Thermodynamic reconstruction of one retained annular cell average."""

  cell_index: int
  radial_bounds_m: tuple[float, float]
  area_centroid_radius_m: float
  conservative_state: tuple[float, float, float, float]
  gamma: float
  gas_constant_J_kgK: float
  density_kg_m3: float
  static_pressure_Pa: float
  static_temperature_K: float
  mach: float
  flow_angle_rad: float
  total_pressure_Pa: float
  total_temperature_K: float
  entropy_parameter_Pa_m3kg_gamma: float

  def as_report(self) -> dict[str, object]:
    return {
      'cell_index': self.cell_index,
      'radial_bounds_m': self.radial_bounds_m,
      'area_centroid_radius_m': self.area_centroid_radius_m,
      'conservative_state': self.conservative_state,
      'gamma': self.gamma,
      'gas_constant_J_kgK': self.gas_constant_J_kgK,
      'density_kg_m3': self.density_kg_m3,
      'static_pressure_Pa': self.static_pressure_Pa,
      'static_temperature_K': self.static_temperature_K,
      'mach': self.mach,
      'flow_angle_rad': self.flow_angle_rad,
      'total_pressure_Pa': self.total_pressure_Pa,
      'total_temperature_K': self.total_temperature_K,
      'entropy_parameter_Pa_m3kg_gamma': self.entropy_parameter_Pa_m3kg_gamma,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class AxisymmetricCharacteristicSourceAudit:
  """Measured radial thermodynamic spread in an exact source profile."""

  profile: MocEulerSourceBoundaryProfile
  status: AxisymmetricCharacteristicSourceAdmission
  source_flux_replay_verified: bool
  cells: tuple[AxisymmetricCharacteristicSourceCell, ...]
  relative_span_total_pressure: float
  relative_span_total_temperature: float
  relative_span_entropy_parameter: float
  relative_span_gamma: float
  relative_span_gas_constant: float
  uniformity_tolerance: float

  def __post_init__(self) -> None:
    if not isinstance(self.profile, MocEulerSourceBoundaryProfile):
      raise TypeError('profile must be a MocEulerSourceBoundaryProfile')
    ####
    if self.profile.geometry is not MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL:
      raise ValueError('characteristic source audit requires axisymmetric radial geometry')
    ####
    if not isinstance(self.status, AxisymmetricCharacteristicSourceAdmission):
      raise TypeError('status must be an AxisymmetricCharacteristicSourceAdmission')
    ####
    if not isinstance(self.source_flux_replay_verified, bool):
      raise TypeError('source_flux_replay_verified must be a bool')
    ####
    cells = tuple(self.cells)
    if len(cells) != self.profile.face_count or any(
      not isinstance(cell, AxisymmetricCharacteristicSourceCell) for cell in cells
    ):
      raise ValueError('source audit requires one typed cell record per source annulus')
    ####
    if tuple(cell.cell_index for cell in cells) != tuple(range(self.profile.face_count)):
      raise ValueError('source audit cell order must match the profile annuli')
    ####
    expected_cells = tuple(
      _source_cell_from_profile(self.profile, index)
      for index in range(self.profile.face_count)
    )
    if cells != expected_cells:
      raise ValueError('source audit cells must replay from the retained profile')
    ####
    object.__setattr__(self, 'cells', cells)
    tolerance = _positive_float(self.uniformity_tolerance, 'uniformity_tolerance')
    object.__setattr__(self, 'uniformity_tolerance', tolerance)
    spread_names = (
      'relative_span_total_pressure',
      'relative_span_total_temperature',
      'relative_span_entropy_parameter',
      'relative_span_gamma',
      'relative_span_gas_constant',
    )
    for name in spread_names:
      value = float(getattr(self, name))
      if not isfinite(value) or value < 0.0:
        raise ValueError(f'{name} must be finite and nonnegative')
      ####
      object.__setattr__(self, name, value)
    ####
    expected_spans = (
      _relative_span(tuple(cell.total_pressure_Pa for cell in cells)),
      _relative_span(tuple(cell.total_temperature_K for cell in cells)),
      _relative_span(tuple(cell.entropy_parameter_Pa_m3kg_gamma for cell in cells)),
      _relative_span(tuple(cell.gamma for cell in cells)),
      _relative_span(tuple(cell.gas_constant_J_kgK for cell in cells)),
    )
    if any(
      not isclose(actual, expected, rel_tol=2.0e-12, abs_tol=2.0e-15)
      for actual, expected in zip(
        tuple(getattr(self, name) for name in spread_names),
        expected_spans,
        strict=True,
      )
    ):
      raise ValueError('source audit spread metrics must replay from its cell values')
    ####
    replayed_flux = measure_moc_euler_source_boundary_profile(self.profile).converged
    if self.source_flux_replay_verified != replayed_flux:
      raise ValueError('source audit flux status must replay from the retained profile')
    ####
    if not replayed_flux:
      expected_status = AxisymmetricCharacteristicSourceAdmission.SOURCE_FLUX_REPLAY_FAILED
    elif self.profile.equation_of_state_id != 'calorically-perfect-gas-v1':
      expected_status = AxisymmetricCharacteristicSourceAdmission.UNSUPPORTED_EQUATION_OF_STATE
    elif expected_spans[3] > tolerance or expected_spans[4] > tolerance:
      expected_status = AxisymmetricCharacteristicSourceAdmission.NONUNIFORM_GAS_MODEL
    elif max(expected_spans[:3]) > tolerance:
      expected_status = AxisymmetricCharacteristicSourceAdmission.NONUNIFORM_THERMODYNAMICS
    else:
      expected_status = AxisymmetricCharacteristicSourceAdmission.ADMITTED
    ####
    if self.status is not expected_status:
      raise ValueError('source audit status conflicts with its replayed metrics')
    ####
    if self.status is AxisymmetricCharacteristicSourceAdmission.ADMITTED:
      if not self.source_flux_replay_verified or not self.uniform_thermodynamics_admitted:
        raise ValueError('admitted source requires exact flux replay and uniform thermodynamics')
      ####
    elif self.status is AxisymmetricCharacteristicSourceAdmission.SOURCE_FLUX_REPLAY_FAILED:
      if self.source_flux_replay_verified:
        raise ValueError('source-flux failure status conflicts with the replay result')
      ####
    ####
  ####

  @property
  def source_profile_fingerprint(self) -> str:
    return self.profile.source_result_fingerprint
  ####

  @property
  def uniform_thermodynamics_admitted(self) -> bool:
    return (
      self.relative_span_total_pressure <= self.uniformity_tolerance
      and self.relative_span_total_temperature <= self.uniformity_tolerance
      and self.relative_span_entropy_parameter <= self.uniformity_tolerance
      and self.relative_span_gamma <= self.uniformity_tolerance
      and self.relative_span_gas_constant <= self.uniformity_tolerance
      and self.profile.equation_of_state_id == 'calorically-perfect-gas-v1'
    )
  ####

  @property
  def characteristic_source_admitted(self) -> bool:
    return self.source_flux_replay_verified and self.uniform_thermodynamics_admitted
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-characteristic-source-profile-audit-v1',
      'status': self.status.value,
      'source_solver_id': self.profile.source_solver_id,
      'source_profile_fingerprint': self.source_profile_fingerprint,
      'source_flux_replay_verified': self.source_flux_replay_verified,
      'uniform_thermodynamics_admitted': self.uniform_thermodynamics_admitted,
      'characteristic_source_admitted': self.characteristic_source_admitted,
      'uniformity_tolerance': self.uniformity_tolerance,
      'relative_span_total_pressure': self.relative_span_total_pressure,
      'relative_span_total_temperature': self.relative_span_total_temperature,
      'relative_span_entropy_parameter': self.relative_span_entropy_parameter,
      'relative_span_gamma': self.relative_span_gamma,
      'relative_span_gas_constant': self.relative_span_gas_constant,
      'cells': tuple(cell.as_report() for cell in self.cells),
      'irrotational_flow_verified': False,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def _relative_span(values: tuple[float, ...]) -> float:
  mean = sum(values) / len(values)
  return (max(values) - min(values)) / max(abs(mean), 1.0e-300)
####


def _source_cell_from_profile(
  profile: MocEulerSourceBoundaryProfile,
  index: int,
) -> AxisymmetricCharacteristicSourceCell:
  lower = profile.transverse_face_edges_m[index]
  upper = profile.transverse_face_edges_m[index + 1]
  state = profile.conservative_states_by_face[index]
  gamma = profile.gamma_by_face[index]
  gas_constant = profile.gas_constant_J_kgK_by_face[index]
  density, momentum_x, momentum_r, energy = state
  velocity_x = momentum_x / density
  velocity_r = momentum_r / density
  pressure = (gamma - 1.0) * (
    energy - 0.5 * (momentum_x**2 + momentum_r**2) / density
  )
  temperature = pressure / (density * gas_constant)
  speed = sqrt(velocity_x**2 + velocity_r**2)
  sound_speed = sqrt(gamma * pressure / density)
  mach = speed / sound_speed
  mach_factor = 1.0 + 0.5 * (gamma - 1.0) * mach**2
  return AxisymmetricCharacteristicSourceCell(
    cell_index=index,
    radial_bounds_m=(lower, upper),
    area_centroid_radius_m=(2.0 / 3.0) * (upper**3 - lower**3) / (upper**2 - lower**2),
    conservative_state=state,
    gamma=gamma,
    gas_constant_J_kgK=gas_constant,
    density_kg_m3=density,
    static_pressure_Pa=pressure,
    static_temperature_K=temperature,
    mach=mach,
    flow_angle_rad=atan2(velocity_r, velocity_x),
    total_pressure_Pa=pressure * mach_factor ** (gamma / (gamma - 1.0)),
    total_temperature_K=temperature * mach_factor,
    entropy_parameter_Pa_m3kg_gamma=pressure / density**gamma,
  )
####


def audit_axisymmetric_characteristic_source_profile(
  profile: MocEulerSourceBoundaryProfile,
  *,
  uniformity_tolerance: float = _SOURCE_UNIFORMITY_TOLERANCE,
) -> AxisymmetricCharacteristicSourceAudit:
  """Measure whether a source section shares the MOC's isentropic gas state.

  The audit reconstructs each retained conservative annular average. It does
  not prove that the source solver is physically valid or that a single plane
  is irrotational; it only decides whether the shared thermodynamic state
  required by this local MOC operator is present in the handoff.
  """

  if not isinstance(profile, MocEulerSourceBoundaryProfile):
    raise TypeError('profile must be a MocEulerSourceBoundaryProfile')
  ####
  if profile.geometry is not MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL:
    raise ValueError('characteristic source audit requires axisymmetric radial geometry')
  ####
  tolerance = _positive_float(uniformity_tolerance, 'uniformity_tolerance')
  flux_replay = measure_moc_euler_source_boundary_profile(profile).converged
  cell_tuple = tuple(
    _source_cell_from_profile(profile, index)
    for index in range(profile.face_count)
  )
  spans = (
    _relative_span(tuple(cell.total_pressure_Pa for cell in cell_tuple)),
    _relative_span(tuple(cell.total_temperature_K for cell in cell_tuple)),
    _relative_span(tuple(cell.entropy_parameter_Pa_m3kg_gamma for cell in cell_tuple)),
    _relative_span(tuple(cell.gamma for cell in cell_tuple)),
    _relative_span(tuple(cell.gas_constant_J_kgK for cell in cell_tuple)),
  )
  uniform = (
    max(spans) <= tolerance
    and profile.equation_of_state_id == 'calorically-perfect-gas-v1'
  )
  status = (
    AxisymmetricCharacteristicSourceAdmission.SOURCE_FLUX_REPLAY_FAILED
    if not flux_replay
    else AxisymmetricCharacteristicSourceAdmission.UNSUPPORTED_EQUATION_OF_STATE
    if profile.equation_of_state_id != 'calorically-perfect-gas-v1'
    else AxisymmetricCharacteristicSourceAdmission.NONUNIFORM_GAS_MODEL
    if spans[3] > tolerance or spans[4] > tolerance
    else AxisymmetricCharacteristicSourceAdmission.NONUNIFORM_THERMODYNAMICS
    if not uniform
    else AxisymmetricCharacteristicSourceAdmission.ADMITTED
  )
  return AxisymmetricCharacteristicSourceAudit(
    profile=profile,
    status=status,
    source_flux_replay_verified=flux_replay,
    cells=cell_tuple,
    relative_span_total_pressure=spans[0],
    relative_span_total_temperature=spans[1],
    relative_span_entropy_parameter=spans[2],
    relative_span_gamma=spans[3],
    relative_span_gas_constant=spans[4],
    uniformity_tolerance=tolerance,
  )
####


def build_axisymmetric_characteristic_nodes_from_source_profile(
  profile: MocEulerSourceBoundaryProfile,
  *,
  uniformity_tolerance: float = _SOURCE_UNIFORMITY_TOLERANCE,
) -> tuple[AxisymmetricCharacteristicNode, ...]:
  """Build bound annular nodes only for a flux-replayed uniform gas state."""

  audit = audit_axisymmetric_characteristic_source_profile(
    profile,
    uniformity_tolerance=uniformity_tolerance,
  )
  if not audit.characteristic_source_admitted:
    raise ValueError(
      'source profile does not admit the shared isentropic characteristic model: '
      f'{audit.status.value}'
    )
  ####
  return tuple(
    AxisymmetricCharacteristicNode.from_source_profile_cell(profile, cell.cell_index)
    for cell in audit.cells
  )
####


@dataclass(frozen=True, slots=True)
class AxisymmetricCharacteristicIntersection:
  """Replayable C+/C- intersection and local cylindrical source terms."""

  c_plus_upstream: AxisymmetricCharacteristicNode
  c_minus_upstream: AxisymmetricCharacteristicNode
  downstream: AxisymmetricCharacteristicNode
  geometry_residual_c_plus_m: float
  geometry_residual_c_minus_m: float
  compatibility_residual_c_plus: float
  compatibility_residual_c_minus: float
  axisymmetric_source_c_plus: float
  axisymmetric_source_c_minus: float
  solver_iterations: int
  solver_residual_tolerance: float
  source_profile: MocEulerSourceBoundaryProfile | None = None
  source_profile_binding_verified: bool = False
  global_coupling_verified: bool = False
  shock_closure_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.c_plus_upstream, AxisymmetricCharacteristicNode):
      raise TypeError('c_plus_upstream must be an AxisymmetricCharacteristicNode')
    ####
    if not isinstance(self.c_minus_upstream, AxisymmetricCharacteristicNode):
      raise TypeError('c_minus_upstream must be an AxisymmetricCharacteristicNode')
    ####
    if not isinstance(self.downstream, AxisymmetricCharacteristicNode):
      raise TypeError('downstream must be an AxisymmetricCharacteristicNode')
    ####
    _require_shared_isentropic_source(self.c_plus_upstream, self.c_minus_upstream)
    _require_shared_isentropic_source(self.c_plus_upstream, self.downstream)
    if (
      isinstance(self.solver_iterations, bool)
      or not isinstance(self.solver_iterations, int)
      or self.solver_iterations <= 0
    ):
      raise ValueError('solver_iterations must be a positive integer')
    ####
    tolerance = _positive_float(self.solver_residual_tolerance, 'solver_residual_tolerance')
    object.__setattr__(self, 'solver_residual_tolerance', tolerance)
    if not isinstance(self.source_profile_binding_verified, bool):
      raise TypeError('source_profile_binding_verified must be a bool')
    ####
    if self.source_profile is None:
      if self.source_profile_binding_verified:
        raise ValueError('source-profile binding requires the retained source profile')
      ####
    else:
      if not isinstance(self.source_profile, MocEulerSourceBoundaryProfile):
        raise TypeError('source_profile must be a MocEulerSourceBoundaryProfile or None')
      ####
      source_audit = audit_axisymmetric_characteristic_source_profile(self.source_profile)
      if not source_audit.source_flux_replay_verified:
        raise ValueError('source-profile binding requires exact annular flux replay')
      ####
      if not source_audit.uniform_thermodynamics_admitted:
        raise ValueError('source-profile binding requires uniform isentropic thermodynamics')
      ####
      if not (
        _source_node_matches_profile(self.c_plus_upstream, self.source_profile)
        and _source_node_matches_profile(self.c_minus_upstream, self.source_profile)
      ):
        raise ValueError('upstream nodes do not bind to the retained source-profile cells')
      ####
      if not self.source_profile_binding_verified:
        raise ValueError('retained source-profile binding must be marked verified')
      ####
    ####
    for name in (
      'global_coupling_verified',
      'shock_closure_verified',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
      if getattr(self, name):
        raise ValueError('a local characteristic intersection cannot verify or promote plume claims')
      ####
    ####
    computed = _intersection_equations(
      self.c_plus_upstream,
      self.c_minus_upstream,
      self.downstream,
    )
    names = (
      'geometry_residual_c_plus_m',
      'geometry_residual_c_minus_m',
      'compatibility_residual_c_plus',
      'compatibility_residual_c_minus',
      'axisymmetric_source_c_plus',
      'axisymmetric_source_c_minus',
    )
    for name, expected in zip(names, computed):
      value = getattr(self, name)
      if isinstance(value, bool):
        raise TypeError(f'{name} must be numeric, not bool')
      ####
      value = float(value)
      if not isfinite(value) or not isclose(value, expected, rel_tol=2.0e-10, abs_tol=2.0e-12):
        raise ValueError(f'{name} does not replay from the retained characteristic nodes')
      ####
      object.__setattr__(self, name, value)
    ####
    scale = _coordinate_scale_m(
      self.c_plus_upstream,
      self.c_minus_upstream,
      self.downstream,
    )
    normalized = max(
      abs(computed[0]) / scale,
      abs(computed[1]) / scale,
      abs(computed[2]),
      abs(computed[3]),
    )
    if normalized > tolerance:
      raise ValueError('characteristic intersection does not meet its replay tolerance')
    ####
  ####

  @property
  def converged(self) -> bool:
    return True
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-irrotational-characteristic-intersection-v1',
      'family_convention': 'C+ from c_plus_upstream; C- from c_minus_upstream',
      'source_profile_fingerprint': self.downstream.source_profile_fingerprint,
      'source_fingerprint_match_verified': True,
      'source_profile_binding_verified': self.source_profile_binding_verified,
      'c_plus_upstream': _node_report(self.c_plus_upstream),
      'c_minus_upstream': _node_report(self.c_minus_upstream),
      'downstream': _node_report(self.downstream),
      'geometry_residual_c_plus_m': self.geometry_residual_c_plus_m,
      'geometry_residual_c_minus_m': self.geometry_residual_c_minus_m,
      'compatibility_residual_c_plus': self.compatibility_residual_c_plus,
      'compatibility_residual_c_minus': self.compatibility_residual_c_minus,
      'axisymmetric_source_c_plus': self.axisymmetric_source_c_plus,
      'axisymmetric_source_c_minus': self.axisymmetric_source_c_minus,
      'solver_iterations': self.solver_iterations,
      'solver_residual_tolerance': self.solver_residual_tolerance,
      'assumptions': (
        'steady inviscid no-swirl irrotational flow',
        'calorically-perfect gas',
        'shared isentropic total pressure and temperature',
        'trapezoidal finite-difference compatibility on each characteristic',
      ),
      'unsupported_physics': (
        'nonuniform entropy or total state',
        'shock jump and entropy production',
        'irrotationality verification from a single source plane',
        'lip-originating characteristic boundary construction',
        'contact/free-boundary coupling',
        'global conservation and plume validation',
      ),
      'global_coupling_verified': False,
      'shock_closure_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def _node_report(node: AxisymmetricCharacteristicNode) -> dict[str, object]:
  return {
    'x_m': node.x_m,
    'radius_m': node.radius_m,
    'mach': node.mach,
    'flow_angle_rad': node.flow_angle_rad,
    'mach_angle_rad': node.mach_angle_rad,
    'conservative_state': node.conservative_state,
  }
####


def _source_node_matches_profile(
  node: AxisymmetricCharacteristicNode,
  profile: MocEulerSourceBoundaryProfile,
) -> bool:
  index = node.source_profile_cell_index
  bounds = node.source_profile_cell_bounds_m
  state = node.source_profile_cell_average_state
  if index is None or bounds is None or state is None:
    return False
  ####
  if not 0 <= index < profile.face_count:
    return False
  ####
  lower = profile.transverse_face_edges_m[index]
  upper = profile.transverse_face_edges_m[index + 1]
  expected_radius = (2.0 / 3.0) * (upper**3 - lower**3) / (upper**2 - lower**2)
  return (
    node.source_profile_fingerprint == profile.source_result_fingerprint
    and node.x_m == profile.x_station_m
    and bounds == (lower, upper)
    and state == profile.conservative_states_by_face[index]
    and isclose(node.radius_m, expected_radius, rel_tol=2.0e-12, abs_tol=2.0e-12)
    and node.gamma == profile.gamma_by_face[index]
    and node.gas_constant_J_kgK == profile.gas_constant_J_kgK_by_face[index]
    and all(
      isclose(actual, expected, rel_tol=2.0e-12, abs_tol=2.0e-12)
      for actual, expected in zip(
        node.conservative_state,
        profile.conservative_states_by_face[index],
        strict=True,
      )
    )
  )
####


def _require_shared_isentropic_source(
  left: AxisymmetricCharacteristicNode,
  right: AxisymmetricCharacteristicNode,
) -> None:
  if left.source_profile_fingerprint != right.source_profile_fingerprint:
    raise ValueError('characteristic nodes must retain the same source-profile fingerprint')
  ####
  for name in ('gamma', 'total_pressure_Pa', 'total_temperature_K', 'gas_constant_J_kgK'):
    if not isclose(getattr(left, name), getattr(right, name), rel_tol=2.0e-12, abs_tol=2.0e-12):
      raise ValueError(f'characteristic nodes must share {name} for this isentropic solver')
    ####
  ####
####


def _coordinate_scale_m(
  c_plus: AxisymmetricCharacteristicNode,
  c_minus: AxisymmetricCharacteristicNode,
  downstream: AxisymmetricCharacteristicNode,
) -> float:
  return max(
    abs(downstream.x_m - c_plus.x_m),
    abs(downstream.x_m - c_minus.x_m),
    abs(downstream.radius_m - c_plus.radius_m),
    abs(downstream.radius_m - c_minus.radius_m),
    1.0e-12,
  )
####


def _average_characteristic_state(
  upstream: AxisymmetricCharacteristicNode,
  downstream: AxisymmetricCharacteristicNode,
) -> tuple[float, float, float, float]:
  mach = 0.5 * (upstream.mach + downstream.mach)
  theta = 0.5 * (upstream.flow_angle_rad + downstream.flow_angle_rad)
  radius = 0.5 * (upstream.radius_m + downstream.radius_m)
  mu = asin(1.0 / mach)
  return mach, theta, radius, mu
####


def _axisymmetric_coefficients(
  mach: float,
  theta: float,
  mu: float,
  family: str,
) -> float:
  denominator_angle = theta + mu if family == 'c-plus' else theta - mu
  denominator = cos(denominator_angle)
  if abs(denominator) <= 1.0e-10:
    raise ValueError(f'{family} characteristic is singular at this flow angle')
  ####
  return sin(mu) * sin(theta) * tan(mu) / denominator
####


def _intersection_equations(
  c_plus: AxisymmetricCharacteristicNode,
  c_minus: AxisymmetricCharacteristicNode,
  candidate: AxisymmetricCharacteristicNode,
) -> tuple[float, float, float, float, float, float]:
  plus_mach, plus_theta, plus_radius, plus_mu = _average_characteristic_state(
    c_plus,
    candidate,
  )
  minus_mach, minus_theta, minus_radius, minus_mu = _average_characteristic_state(
    c_minus,
    candidate,
  )
  plus_slope = tan(plus_theta + plus_mu)
  minus_slope = tan(minus_theta - minus_mu)
  dx_plus = candidate.x_m - c_plus.x_m
  dx_minus = candidate.x_m - c_minus.x_m
  geometry_plus = candidate.radius_m - c_plus.radius_m - dx_plus * plus_slope
  geometry_minus = candidate.radius_m - c_minus.radius_m - dx_minus * minus_slope
  gamma = candidate.gamma
  plus_zeta = 1.0 + 0.5 * (gamma - 1.0) * plus_mach**2
  minus_zeta = 1.0 + 0.5 * (gamma - 1.0) * minus_mach**2
  plus_m_term = (candidate.mach - c_plus.mach) / (plus_zeta * plus_mach)
  minus_m_term = (candidate.mach - c_minus.mach) / (minus_zeta * minus_mach)
  plus_theta_term = (candidate.flow_angle_rad - c_plus.flow_angle_rad) * tan(plus_mu)
  minus_theta_term = (candidate.flow_angle_rad - c_minus.flow_angle_rad) * tan(minus_mu)
  source_plus = (
    _axisymmetric_coefficients(plus_mach, plus_theta, plus_mu, 'c-plus')
    * dx_plus
    / plus_radius
  )
  source_minus = (
    _axisymmetric_coefficients(minus_mach, minus_theta, minus_mu, 'c-minus')
    * dx_minus
    / minus_radius
  )
  compatibility_plus = plus_m_term - plus_theta_term - source_plus
  compatibility_minus = minus_m_term + minus_theta_term - source_minus
  return (
    geometry_plus,
    geometry_minus,
    compatibility_plus,
    compatibility_minus,
    source_plus,
    source_minus,
  )
####


def _candidate_from_unknowns(
  unknowns: np.ndarray,
  source: AxisymmetricCharacteristicNode,
) -> AxisymmetricCharacteristicNode:
  x_m, log_radius, theta, log_mach_excess = (float(value) for value in unknowns)
  radius = exp(log_radius)
  mach = 1.0 + exp(log_mach_excess)
  return AxisymmetricCharacteristicNode(
    x_m=x_m,
    radius_m=radius,
    mach=mach,
    flow_angle_rad=theta,
    gamma=source.gamma,
    total_pressure_Pa=source.total_pressure_Pa,
    total_temperature_K=source.total_temperature_K,
    gas_constant_J_kgK=source.gas_constant_J_kgK,
    source_profile_fingerprint=source.source_profile_fingerprint,
  )
####


def solve_axisymmetric_characteristic_intersection(
  c_plus_upstream: AxisymmetricCharacteristicNode,
  c_minus_upstream: AxisymmetricCharacteristicNode,
  *,
  source_profile: MocEulerSourceBoundaryProfile | None = None,
  residual_tolerance: float = 1.0e-10,
  max_function_evaluations: int = 200,
) -> AxisymmetricCharacteristicIntersection:
  """Solve one opposite-family intersection with axisymmetric compatibility.

  The finite-difference equations use midpoint properties on each segment:

  ``dM/(zeta*M) - dtheta*tan(mu) - l*dx/r = 0`` on C+, and
  ``dM/(zeta*M) + dtheta*tan(mu) - m*dx/r = 0`` on C-.

  Here ``l`` and ``m`` are the cylindrical source coefficients from the
  axisymmetric irrotational MOC equations. The solve is local to one smooth
  crossing and is not an axisymmetric free-jet or shock solver.
  """

  if not isinstance(c_plus_upstream, AxisymmetricCharacteristicNode):
    raise TypeError('c_plus_upstream must be an AxisymmetricCharacteristicNode')
  ####
  if not isinstance(c_minus_upstream, AxisymmetricCharacteristicNode):
    raise TypeError('c_minus_upstream must be an AxisymmetricCharacteristicNode')
  ####
  _require_shared_isentropic_source(c_plus_upstream, c_minus_upstream)
  if source_profile is not None:
    if not isinstance(source_profile, MocEulerSourceBoundaryProfile):
      raise TypeError('source_profile must be a MocEulerSourceBoundaryProfile or None')
    ####
    source_audit = audit_axisymmetric_characteristic_source_profile(source_profile)
    if not source_audit.source_flux_replay_verified:
      raise ValueError('source-profile binding requires exact annular flux replay')
    ####
    if not source_audit.uniform_thermodynamics_admitted:
      raise ValueError('source-profile binding requires uniform isentropic thermodynamics')
    ####
    if not (
      _source_node_matches_profile(c_plus_upstream, source_profile)
      and _source_node_matches_profile(c_minus_upstream, source_profile)
    ):
      raise ValueError('upstream nodes do not bind to the retained source-profile cells')
    ####
  ####
  tolerance = _positive_float(residual_tolerance, 'residual_tolerance')
  if isinstance(max_function_evaluations, bool) or not isinstance(max_function_evaluations, int):
    raise TypeError('max_function_evaluations must be an integer')
  ####
  if max_function_evaluations < 1:
    raise ValueError('max_function_evaluations must be positive')
  ####

  mach_guess = 0.5 * (c_plus_upstream.mach + c_minus_upstream.mach)
  theta_guess = 0.5 * (c_plus_upstream.flow_angle_rad + c_minus_upstream.flow_angle_rad)
  plus_mach = 0.5 * (c_plus_upstream.mach + mach_guess)
  minus_mach = 0.5 * (c_minus_upstream.mach + mach_guess)
  plus_theta = 0.5 * (c_plus_upstream.flow_angle_rad + theta_guess)
  minus_theta = 0.5 * (c_minus_upstream.flow_angle_rad + theta_guess)
  plus_slope = tan(plus_theta + asin(1.0 / plus_mach))
  minus_slope = tan(minus_theta - asin(1.0 / minus_mach))
  slope_gap = plus_slope - minus_slope
  if abs(slope_gap) <= 1.0e-12:
    raise ValueError('upstream characteristic rays do not have a unique intersection')
  ####
  x_guess = (
    c_minus_upstream.radius_m
    - c_plus_upstream.radius_m
    + c_plus_upstream.x_m * plus_slope
    - c_minus_upstream.x_m * minus_slope
  ) / slope_gap
  if x_guess <= max(c_plus_upstream.x_m, c_minus_upstream.x_m):
    raise ValueError('characteristic rays do not intersect downstream of both source nodes')
  ####
  radius_guess = c_plus_upstream.radius_m + (x_guess - c_plus_upstream.x_m) * plus_slope
  if radius_guess <= 0.0:
    raise ValueError('initial characteristic intersection is not at positive radius')
  ####
  coordinate_scale = max(
    abs(x_guess - c_plus_upstream.x_m),
    abs(x_guess - c_minus_upstream.x_m),
    abs(radius_guess - c_plus_upstream.radius_m),
    abs(radius_guess - c_minus_upstream.radius_m),
    1.0e-12,
  )

  initial = np.asarray((x_guess, log(radius_guess), theta_guess, log(mach_guess - 1.0)))

  def residual(unknowns: np.ndarray) -> np.ndarray:
    if not np.all(np.isfinite(unknowns)) or abs(float(unknowns[3])) > 40.0:
      return np.full(4, 1.0e6, dtype=float)
    ####
    try:
      candidate = _candidate_from_unknowns(unknowns, c_plus_upstream)
      values = _intersection_equations(c_plus_upstream, c_minus_upstream, candidate)
    except (OverflowError, ValueError, ZeroDivisionError):
      return np.full(4, 1.0e6, dtype=float)
    ####
    if candidate.x_m <= max(c_plus_upstream.x_m, c_minus_upstream.x_m):
      return np.full(4, 1.0e6, dtype=float)
    ####
    return np.asarray(
      (
        values[0] / coordinate_scale,
        values[1] / coordinate_scale,
        values[2],
        values[3],
      ),
      dtype=float,
    )
  ####

  solution = root(
    residual,
    initial,
    method='hybr',
    options={'maxfev': max_function_evaluations, 'xtol': min(tolerance, 1.0e-8)},
  )
  if not np.all(np.isfinite(solution.x)):
    raise ValueError('characteristic intersection produced non-finite solver state')
  ####
  candidate = _candidate_from_unknowns(solution.x, c_plus_upstream)
  values = _intersection_equations(c_plus_upstream, c_minus_upstream, candidate)
  scale = _coordinate_scale_m(c_plus_upstream, c_minus_upstream, candidate)
  normalized_residual = max(
    abs(values[0]) / scale,
    abs(values[1]) / scale,
    abs(values[2]),
    abs(values[3]),
  )
  if (
    candidate.x_m <= max(c_plus_upstream.x_m, c_minus_upstream.x_m)
    or normalized_residual > tolerance
  ):
    raise ValueError(
      'axisymmetric characteristic intersection failed its residual gate '
      f'(solver_success={solution.success}, normalized_residual={normalized_residual:.6g})'
    )
  ####
  return AxisymmetricCharacteristicIntersection(
    c_plus_upstream=c_plus_upstream,
    c_minus_upstream=c_minus_upstream,
    downstream=candidate,
    geometry_residual_c_plus_m=values[0],
    geometry_residual_c_minus_m=values[1],
    compatibility_residual_c_plus=values[2],
    compatibility_residual_c_minus=values[3],
    axisymmetric_source_c_plus=values[4],
    axisymmetric_source_c_minus=values[5],
    solver_iterations=int(solution.nfev),
    solver_residual_tolerance=tolerance,
    source_profile=source_profile,
    source_profile_binding_verified=source_profile is not None,
  )
####
