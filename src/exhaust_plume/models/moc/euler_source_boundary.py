"""Geometry-bound conservative source profiles for Euler plume domains.

The profile is a checked handoff contract. It does not solve the nozzle or
plume, and its flux replay does not independently verify the producing nozzle
solver or authorize global/production claims.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
from json import dumps
from math import cos, isclose, isfinite, pi, sin, sqrt
from typing import Any

from exhaust_plume.models.nozzle.area_mach import calc_mass_flow_rate, solve_mach_from_area_ratio
from exhaust_plume.models.nozzle.contracts import (
  NozzleExitState,
  NozzleStateSourceKind,
)
from exhaust_plume.models.nozzle.geometry import NozzleGeometry


__all__ = (
  'MocEulerSourceBoundaryGeometry',
  'MocEulerSourceBoundaryProfile',
  'MocEulerSourceBoundaryProfileAuditStatus',
  'MocEulerSourceBoundaryProfileAudit',
  'build_moc_euler_uniform_nozzle_exit_profile',
  'measure_moc_euler_source_boundary_profile',
)


class MocEulerSourceBoundaryGeometry(str, Enum):
  """Measure used to integrate flux across the retained inlet section."""

  PLANAR_PER_UNIT_DEPTH = 'planar-per-unit-depth-v1'
  AXISYMMETRIC_RADIAL = 'axisymmetric-radial-v1'

  @property
  def integrated_flux_units(self) -> tuple[str, str, str, str]:
    if self is MocEulerSourceBoundaryGeometry.PLANAR_PER_UNIT_DEPTH:
      return (
        'kg s^-1 m^-1',
        'N m^-1',
        'N m^-1',
        'W m^-1',
      )
    ####
    return ('kg s^-1', 'N', 'N', 'W')
  ####
####


@dataclass(frozen=True, slots=True)
class MocEulerSourceBoundaryProfile:
  """Supersonic conservative states on an exact nozzle-exit section.

  ``transverse_face_edges_m`` stores planar y coordinates or axisymmetric
  radii. States are face averages in ``(rho, rho*u, rho*v, E)`` order, with
  velocities in the positive x inlet direction. ``reported_integrated_fluxes``
  must be copied from the exact source result identified by its fingerprint.
  """

  source_solver_id: str
  source_result_fingerprint: str
  equation_of_state_id: str
  geometry: MocEulerSourceBoundaryGeometry
  x_station_m: float
  transverse_face_edges_m: tuple[float, ...]
  conservative_states_by_face: tuple[tuple[float, float, float, float], ...]
  gamma_by_face: tuple[float, ...]
  gas_constant_J_kgK_by_face: tuple[float, ...]
  reported_integrated_fluxes: tuple[float, float, float, float]

  def __post_init__(self) -> None:
    source_solver_id = str(self.source_solver_id)
    equation_of_state_id = str(self.equation_of_state_id)
    fingerprint = str(self.source_result_fingerprint)
    if not source_solver_id:
      raise ValueError('source_solver_id must be non-empty')
    ####
    if not equation_of_state_id:
      raise ValueError('equation_of_state_id must be non-empty')
    ####
    if len(fingerprint) != 64 or any(
      char not in '0123456789abcdef' for char in fingerprint
    ):
      raise ValueError('source_result_fingerprint must be a lowercase SHA-256 digest')
    ####
    if not isinstance(self.geometry, MocEulerSourceBoundaryGeometry):
      raise TypeError('geometry must be a MocEulerSourceBoundaryGeometry')
    ####
    x_station = float(self.x_station_m)
    if not isfinite(x_station):
      raise ValueError('x_station_m must be finite')
    ####
    edges = tuple(float(value) for value in self.transverse_face_edges_m)
    if len(edges) < 2 or any(not isfinite(value) for value in edges):
      raise ValueError('transverse_face_edges_m must contain finite face edges')
    ####
    if any(right <= left for left, right in zip(edges, edges[1:])):
      raise ValueError('transverse face edges must be strictly increasing')
    ####
    if self.geometry is MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL:
      if edges[0] < 0.0:
        raise ValueError('axisymmetric radial face edges must be nonnegative')
      ####
    elif edges[0] < 0.0:
      raise ValueError('planar source profile must start on or above the centerline')
    ####
    states = tuple(
      tuple(float(component) for component in state)
      for state in self.conservative_states_by_face
    )
    face_count = len(edges) - 1
    if len(states) != face_count or any(len(state) != 4 for state in states):
      raise ValueError('one four-component conservative state is required per face')
    ####
    if any(not isfinite(value) for state in states for value in state):
      raise ValueError('conservative source states must be finite')
    ####
    gammas = tuple(float(value) for value in self.gamma_by_face)
    gas_constants = tuple(
      float(value) for value in self.gas_constant_J_kgK_by_face
    )
    if len(gammas) != face_count or len(gas_constants) != face_count:
      raise ValueError('EOS values must align with source faces')
    ####
    if any(not isfinite(value) or value <= 1.0 for value in gammas):
      raise ValueError('each source-face gamma must be finite and greater than one')
    ####
    if any(not isfinite(value) or value <= 0.0 for value in gas_constants):
      raise ValueError('each source-face gas constant must be finite and positive')
    ####
    normal_mach_by_face: list[float] = []
    for index, (state, gamma, gas_constant) in enumerate(
      zip(states, gammas, gas_constants, strict=True)
    ):
      density, momentum_x, momentum_y, total_energy = state
      if density <= 0.0:
        raise ValueError(f'source face {index} density must be positive')
      ####
      velocity_x = momentum_x / density
      if velocity_x <= 0.0:
        raise ValueError(f'source face {index} must flow into the +x domain')
      ####
      internal_energy_density = total_energy - 0.5 * (
        momentum_x * momentum_x + momentum_y * momentum_y
      ) / density
      pressure = (gamma - 1.0) * internal_energy_density
      if not isfinite(pressure) or pressure <= 0.0:
        raise ValueError(f'source face {index} pressure must be positive')
      ####
      sound_speed = sqrt(gamma * pressure / density)
      normal_mach = velocity_x / sound_speed
      if not isfinite(normal_mach) or normal_mach <= 1.0:
        raise ValueError(
          f'source face {index} must be strictly supersonic in the +x normal direction'
        )
      ####
      temperature = pressure / (density * gas_constant)
      if not isfinite(temperature) or temperature <= 0.0:
        raise ValueError(f'source face {index} temperature must be positive')
      ####
      normal_mach_by_face.append(normal_mach)
    ####
    reported_fluxes = tuple(
      float(value) for value in self.reported_integrated_fluxes
    )
    if len(reported_fluxes) != 4 or any(
      not isfinite(value) for value in reported_fluxes
    ):
      raise ValueError('reported_integrated_fluxes must contain four finite values')
    ####
    if reported_fluxes[0] <= 0.0 or reported_fluxes[1] <= 0.0:
      raise ValueError('reported mass and axial momentum fluxes must be positive')
    ####
    if reported_fluxes[3] <= 0.0:
      raise ValueError('reported total-energy flux must be positive')
    ####
    object.__setattr__(self, 'source_solver_id', source_solver_id)
    object.__setattr__(self, 'source_result_fingerprint', fingerprint)
    object.__setattr__(self, 'equation_of_state_id', equation_of_state_id)
    object.__setattr__(self, 'x_station_m', x_station)
    object.__setattr__(self, 'transverse_face_edges_m', edges)
    object.__setattr__(self, 'conservative_states_by_face', states)
    object.__setattr__(self, 'gamma_by_face', gammas)
    object.__setattr__(self, 'gas_constant_J_kgK_by_face', gas_constants)
    object.__setattr__(self, 'reported_integrated_fluxes', reported_fluxes)
  ####

  @property
  def face_count(self) -> int:
    return len(self.conservative_states_by_face)
  ####

  @property
  def normal_mach_by_face(self) -> tuple[float, ...]:
    values = []
    for state, gamma in zip(
      self.conservative_states_by_face,
      self.gamma_by_face,
      strict=True,
    ):
      density, momentum_x, momentum_y, total_energy = state
      velocity_x = momentum_x / density
      internal = total_energy - 0.5 * (
        momentum_x * momentum_x + momentum_y * momentum_y
      ) / density
      pressure = (gamma - 1.0) * internal
      values.append(velocity_x / sqrt(gamma * pressure / density))
    ####
    return tuple(values)
  ####

  @property
  def integrated_flux_units(self) -> tuple[str, str, str, str]:
    return self.geometry.integrated_flux_units
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': 'moc-euler-source-boundary-profile-v1',
      'source_solver_id': self.source_solver_id,
      'source_result_fingerprint': self.source_result_fingerprint,
      'equation_of_state_id': self.equation_of_state_id,
      'geometry': self.geometry.value,
      'x_station_m': self.x_station_m,
      'transverse_face_edges_m': self.transverse_face_edges_m,
      'face_count': self.face_count,
      'normal_mach_by_face': self.normal_mach_by_face,
      'reported_integrated_fluxes': self.reported_integrated_fluxes,
      'integrated_flux_units': self.integrated_flux_units,
      'source_output_match_verified': False,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def build_moc_euler_uniform_nozzle_exit_profile(
  exit_state: NozzleExitState,
  *,
  nozzle_geometry: NozzleGeometry,
  transverse_face_edges_m: tuple[float, ...],
  x_station_m: float = 0.0,
) -> MocEulerSourceBoundaryProfile:
  """Map a derived isentropic nozzle result to an annular face profile.

  This adapter makes the top-hat assumption explicit: every annulus receives
  the same conservative state from ``NozzleExitState``. The exit state must
  match the supplied circular quasi-1D geometry, area/Mach relation, choked
  throat mass flow, and exit mass flow. It is compatible with an axisymmetric
  radial source measure only. It does not produce a resolved nozzle profile,
  add axisymmetric terms to a downstream solver, or verify the physical
  adequacy of the uniform-exit assumption.
  """

  if not isinstance(exit_state, NozzleExitState):
    raise TypeError('exit_state must be a NozzleExitState')
  ####
  if not isinstance(nozzle_geometry, NozzleGeometry):
    raise TypeError('nozzle_geometry must be a NozzleGeometry')
  ####
  if exit_state.source_kind is not NozzleStateSourceKind.DERIVED_ISENTROPIC:
    raise ValueError(
      'uniform source profile requires a geometry-derived isentropic exit state'
    )
  ####
  edges = tuple(float(value) for value in transverse_face_edges_m)
  if len(edges) < 2 or any(not isfinite(value) for value in edges):
    raise ValueError('transverse_face_edges_m must contain finite radial edges')
  ####
  if not isclose(edges[0], 0.0, rel_tol=0.0, abs_tol=1.0e-12):
    raise ValueError('axisymmetric source profile must start at radius zero')
  ####
  if not isclose(
    edges[-1],
    float(exit_state.radius_m),
    rel_tol=1.0e-10,
    abs_tol=1.0e-12,
  ):
    raise ValueError('radial face edges must end at the exact nozzle exit radius')
  ####

  gas = exit_state.gas
  gamma = float(gas.gamma)
  gas_constant = float(gas.specific_gas_constant_JpkgK)
  density = float(exit_state.density_kgpm3)
  pressure = float(exit_state.static_pressure_Pa)
  temperature = float(exit_state.static_temperature_K)
  speed = float(exit_state.velocity_mps)
  flow_angle = float(exit_state.flow_angle_rad)
  if not isclose(flow_angle, 0.0, rel_tol=0.0, abs_tol=1.0e-12):
    raise ValueError('axisymmetric uniform source profile requires zero exit flow angle')
  ####
  velocity_x = speed * cos(flow_angle)
  velocity_r = speed * sin(flow_angle)
  if not isclose(
    velocity_x,
    float(exit_state.axial_velocity_mps),
    rel_tol=1.0e-10,
    abs_tol=1.0e-10,
  ):
    raise ValueError('nozzle exit axial velocity conflicts with Mach and flow angle')
  ####
  if not isclose(
    float(exit_state.radius_m),
    float(nozzle_geometry.exit_radius_m),
    rel_tol=1.0e-10,
    abs_tol=1.0e-12,
  ):
    raise ValueError('nozzle exit radius conflicts with the supplied geometry')
  ####
  expected_mach = solve_mach_from_area_ratio(
    nozzle_geometry.area_ratio,
    gamma,
  )
  if not isclose(
    float(exit_state.mach),
    expected_mach,
    rel_tol=1.0e-9,
    abs_tol=1.0e-10,
  ):
    raise ValueError('nozzle exit Mach conflicts with the supplied area ratio')
  ####
  expected_density = gas.density_from_pressure_temperature(pressure, temperature)
  if not isclose(
    density,
    expected_density,
    rel_tol=1.0e-10,
    abs_tol=1.0e-12,
  ):
    raise ValueError('nozzle exit density conflicts with its gas, pressure, and temperature')
  ####
  expected_total_pressure = gas.total_pressure_from_static(
    float(exit_state.mach),
    pressure,
  )
  if not isclose(
    expected_total_pressure,
    float(exit_state.total_pressure_Pa),
    rel_tol=1.0e-8,
    abs_tol=1.0e-10,
  ):
    raise ValueError('nozzle exit total pressure conflicts with its static state')
  ####
  expected_total_temperature = gas.total_temperature_from_static(
    float(exit_state.mach),
    temperature,
  )
  if not isclose(
    expected_total_temperature,
    float(exit_state.total_temperature_K),
    rel_tol=1.0e-10,
    abs_tol=1.0e-10,
  ):
    raise ValueError('nozzle exit total temperature conflicts with its static state')
  ####

  radial_area_m2 = pi * float(exit_state.radius_m) ** 2
  integrated_mass_flow = density * velocity_x * radial_area_m2
  if not isclose(
    integrated_mass_flow,
    float(exit_state.mass_flow_rate_kgps),
    rel_tol=1.0e-8,
    abs_tol=1.0e-12,
  ):
    raise ValueError('uniform source profile mass flux conflicts with nozzle exit mass flow')
  ####
  choked_throat_mass_flow = calc_mass_flow_rate(
    area_m2=float(nozzle_geometry.throat.area_m2),
    mach=1.0,
    total_pressure_Pa=float(exit_state.total_pressure_Pa),
    total_temperature_K=float(exit_state.total_temperature_K),
    gamma=gamma,
    specific_gas_constant_JpkgK=gas_constant,
  )
  if not isclose(
    integrated_mass_flow,
    choked_throat_mass_flow,
    rel_tol=2.0e-8,
    abs_tol=1.0e-12,
  ):
    raise ValueError('nozzle exit profile mass flow conflicts with choked throat flow')
  ####

  momentum_x = density * velocity_x
  momentum_r = density * velocity_r
  total_energy_density = pressure / (gamma - 1.0) + 0.5 * density * (
    velocity_x * velocity_x + velocity_r * velocity_r
  )
  conservative_state = (
    density,
    momentum_x,
    momentum_r,
    total_energy_density,
  )
  integrated_fluxes = (
    momentum_x * radial_area_m2,
    (momentum_x * velocity_x + pressure) * radial_area_m2,
    (momentum_x * velocity_r) * radial_area_m2,
    velocity_x * (total_energy_density + pressure) * radial_area_m2,
  )
  fingerprint_payload = dumps(
    {
      'nozzle_geometry': nozzle_geometry.model_dump(mode='json'),
      'exit_state': exit_state.model_dump(mode='json'),
    },
    sort_keys=True,
    separators=(',', ':'),
    allow_nan=False,
  ).encode('utf-8')
  fingerprint = sha256(fingerprint_payload).hexdigest()
  return MocEulerSourceBoundaryProfile(
    source_solver_id='quasi-1d-isentropic-nozzle-geometry-v1',
    source_result_fingerprint=fingerprint,
    equation_of_state_id='calorically-perfect-gas-v1',
    geometry=MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL,
    x_station_m=x_station_m,
    transverse_face_edges_m=edges,
    conservative_states_by_face=tuple(
      conservative_state for _ in range(len(edges) - 1)
    ),
    gamma_by_face=tuple(gamma for _ in range(len(edges) - 1)),
    gas_constant_J_kgK_by_face=tuple(
      gas_constant for _ in range(len(edges) - 1)
    ),
    reported_integrated_fluxes=integrated_fluxes,
  )
####


class MocEulerSourceBoundaryProfileAuditStatus(str, Enum):
  VERIFIED = 'verified-euler-source-boundary-flux-replay'
  FLUX_MISMATCH = 'euler-source-boundary-flux-mismatch'
  INVALID_INPUT = 'invalid_input'
####


@dataclass(frozen=True, slots=True)
class MocEulerSourceBoundaryProfileAudit:
  status: MocEulerSourceBoundaryProfileAuditStatus
  profile: MocEulerSourceBoundaryProfile
  integrated_fluxes: tuple[float, float, float, float]
  reported_integrated_fluxes: tuple[float, float, float, float]
  flux_residuals: tuple[float, float, float, float]
  relative_tolerance: float
  absolute_tolerance: float
  geometry_measure_replayed: bool
  conservative_flux_replayed: bool
  source_output_match_verified: bool = False
  global_coupling_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocEulerSourceBoundaryProfileAuditStatus):
      raise TypeError('status must be a MocEulerSourceBoundaryProfileAuditStatus')
    ####
    if not isinstance(
      self.profile,
      MocEulerSourceBoundaryProfile,
    ):
      raise TypeError('profile must be a MocEulerSourceBoundaryProfile')
    ####
    if self.source_output_match_verified or self.global_coupling_verified or self.production_claim_allowed:
      raise ValueError('source flux replay cannot verify source output or promote claims')
    ####
    for name in (
      'geometry_measure_replayed',
      'conservative_flux_replayed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.status is MocEulerSourceBoundaryProfileAuditStatus.VERIFIED and not (
      self.geometry_measure_replayed and self.conservative_flux_replayed
    ):
      raise ValueError('verified source profile audit requires both flux replay gates')
    ####
    if self.status is MocEulerSourceBoundaryProfileAuditStatus.FLUX_MISMATCH and (
      not self.geometry_measure_replayed or self.conservative_flux_replayed
    ):
      raise ValueError('flux mismatch status conflicts with its replay gates')
    ####
    for name in (
      'integrated_fluxes',
      'reported_integrated_fluxes',
      'flux_residuals',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if len(values) != 4 or any(not isfinite(value) for value in values):
        raise ValueError(f'{name} must contain four finite components')
      ####
      object.__setattr__(self, name, values)
    ####
    relative_tolerance = float(self.relative_tolerance)
    absolute_tolerance = float(self.absolute_tolerance)
    if not isfinite(relative_tolerance) or relative_tolerance < 0.0:
      raise ValueError('relative_tolerance must be finite and nonnegative')
    ####
    if not isfinite(absolute_tolerance) or absolute_tolerance < 0.0:
      raise ValueError('absolute_tolerance must be finite and nonnegative')
    ####
    object.__setattr__(self, 'relative_tolerance', relative_tolerance)
    object.__setattr__(self, 'absolute_tolerance', absolute_tolerance)
  ####

  @property
  def converged(self) -> bool:
    return (
      self.status is MocEulerSourceBoundaryProfileAuditStatus.VERIFIED
      and self.geometry_measure_replayed
      and self.conservative_flux_replayed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'source_result_fingerprint': self.profile.source_result_fingerprint,
      'geometry': self.profile.geometry.value,
      'face_count': self.profile.face_count,
      'integrated_fluxes': self.integrated_fluxes,
      'reported_integrated_fluxes': self.reported_integrated_fluxes,
      'flux_residuals': self.flux_residuals,
      'integrated_flux_units': (
        self.profile.integrated_flux_units
      ),
      'relative_tolerance': self.relative_tolerance,
      'absolute_tolerance': self.absolute_tolerance,
      'geometry_measure_replayed': self.geometry_measure_replayed,
      'conservative_flux_replayed': self.conservative_flux_replayed,
      'source_output_match_verified': False,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def _face_measures(profile: MocEulerSourceBoundaryProfile) -> tuple[float, ...]:
  edges = profile.transverse_face_edges_m
  if profile.geometry is MocEulerSourceBoundaryGeometry.PLANAR_PER_UNIT_DEPTH:
    return tuple(right - left for left, right in zip(edges, edges[1:]))
  ####
  return tuple(
    pi * (right * right - left * left)
    for left, right in zip(edges, edges[1:])
  )
####


def _integrated_euler_fluxes(
  profile: MocEulerSourceBoundaryProfile,
) -> tuple[float, float, float, float]:
  totals = [0.0, 0.0, 0.0, 0.0]
  for measure, state, gamma in zip(
    _face_measures(profile),
    profile.conservative_states_by_face,
    profile.gamma_by_face,
    strict=True,
  ):
    density, momentum_x, momentum_y, total_energy = state
    velocity_x = momentum_x / density
    velocity_y = momentum_y / density
    internal_energy_density = total_energy - 0.5 * (
      momentum_x * momentum_x + momentum_y * momentum_y
    ) / density
    pressure = (gamma - 1.0) * internal_energy_density
    face_flux = (
      momentum_x,
      momentum_x * velocity_x + pressure,
      momentum_x * velocity_y,
      velocity_x * (total_energy + pressure),
    )
    for index, value in enumerate(face_flux):
      totals[index] += measure * value
    ####
  ####
  return tuple(totals)  # type: ignore[return-value]
####


def measure_moc_euler_source_boundary_profile(
  profile: MocEulerSourceBoundaryProfile,
  *,
  relative_tolerance: float = 1.0e-8,
  absolute_tolerance: float = 1.0e-12,
) -> MocEulerSourceBoundaryProfileAudit:
  """Replay the exact inlet flux integral against the source's report."""

  if not isinstance(profile, MocEulerSourceBoundaryProfile):
    raise TypeError('profile must be a MocEulerSourceBoundaryProfile')
  ####
  relative_tolerance = float(relative_tolerance)
  absolute_tolerance = float(absolute_tolerance)
  if not isfinite(relative_tolerance) or relative_tolerance < 0.0:
    raise ValueError('relative_tolerance must be finite and nonnegative')
  ####
  if not isfinite(absolute_tolerance) or absolute_tolerance < 0.0:
    raise ValueError('absolute_tolerance must be finite and nonnegative')
  ####
  integrated = _integrated_euler_fluxes(profile)
  reported = profile.reported_integrated_fluxes
  residuals = tuple(
    actual - expected
    for actual, expected in zip(integrated, reported, strict=True)
  )
  flux_verified = all(
    abs(residual)
    <= absolute_tolerance
    + relative_tolerance * max(abs(expected), 1.0e-30)
    for residual, expected in zip(residuals, reported, strict=True)
  )
  return MocEulerSourceBoundaryProfileAudit(
    status=(
      MocEulerSourceBoundaryProfileAuditStatus.VERIFIED
      if flux_verified
      else MocEulerSourceBoundaryProfileAuditStatus.FLUX_MISMATCH
    ),
    profile=profile,
    integrated_fluxes=integrated,
    reported_integrated_fluxes=reported,
    flux_residuals=residuals,
    relative_tolerance=relative_tolerance,
    absolute_tolerance=absolute_tolerance,
    geometry_measure_replayed=True,
    conservative_flux_replayed=flux_verified,
  )
####
