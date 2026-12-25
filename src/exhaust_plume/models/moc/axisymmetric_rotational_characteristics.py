"""Research-only axisymmetric characteristics for perfect-gas rotational flow.

This lane is separate from ``rotational_characteristics``: the latter is a
planar 2-D formulation, while this module includes the cylindrical source terms
for a circular, axisymmetric meridional field. The local interior update uses
NACA Report 841, equations 23--36. It is a characteristic primitive, not a
nozzle-to-plume solver or a physical-closure result.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import cos, exp, isclose, isfinite, log, sin, sqrt, tan

import numpy as np

from exhaust_plume.geometry.contracts import Ray2D
from exhaust_plume.geometry.intersections import intersect_rays
from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.models.moc.primitives import mach_angle_rad
from exhaust_plume.models.moc.topology import MocTopologyResult, validate_moc_mesh
from exhaust_plume.models.moc.zone import MocCharacteristicCell
from exhaust_plume.models.nozzle.contracts import (
  NozzleExitProfile,
  NozzleExitProfileStation,
)

__all__ = (
  'MocAxisymmetricNozzleAxisState',
  'MocAxisymmetricNozzleStartlineResult',
  'MocAxisymmetricNozzleStartlineStatus',
  'MocAxisymmetricRotationalCharacteristicPointResult',
  'MocAxisymmetricRotationalCharacteristicState',
  'MocAxisymmetricRotationalCharacteristicStatus',
  'MocAxisymmetricRotationalFieldNode',
  'MocAxisymmetricRotationalFieldResult',
  'MocAxisymmetricRotationalFieldStatus',
  'build_axisymmetric_nozzle_startline',
  'march_axisymmetric_nozzle_startline',
  'axisymmetric_rotational_interior_characteristic_point',
)


class MocAxisymmetricNozzleStartlineStatus(str, Enum):
  """Outcome when mapping a nozzle profile into an axisymmetric MOC input."""

  CONVERGED_RESEARCH_INPUT = 'converged-research-startline-input'
  INVALID_INPUT = 'invalid_input'
  SUBSONIC_STATION_UNSUPPORTED = 'subsonic-station-unsupported'
  GAS_MODEL_MISMATCH = 'gas-model-mismatch'
  TOTAL_ENTHALPY_MISMATCH = 'total-enthalpy-mismatch'
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricNozzleAxisState:
  """Nozzle-axis boundary data kept separate from the singular ``1/r`` field."""

  x_m: float
  mach: float
  entropy_over_R: float
  gamma: float
  static_pressure_Pa: float | None = None
  static_temperature_K: float | None = None
  total_temperature_K: float | None = None
  specific_gas_constant_JpkgK: float | None = None

  def __post_init__(self) -> None:
    context = (
      self.static_pressure_Pa,
      self.static_temperature_K,
      self.total_temperature_K,
      self.specific_gas_constant_JpkgK,
    )
    if any(value is not None for value in context) and any(
      value is None for value in context
    ):
      raise ValueError('axis thermodynamic context must be supplied as a complete set')
    ####
    if all(value is not None for value in context):
      if any(not isfinite(float(value)) or float(value) <= 0.0 for value in context):
        raise ValueError('axis thermodynamic context values must be finite and positive')
      ####
      expected_total_temperature = float(self.static_temperature_K) * (
        1.0 + 0.5 * (self.gamma - 1.0) * self.mach**2
      )
      if not isclose(
        float(self.total_temperature_K),
        expected_total_temperature,
        rel_tol=1.0e-8,
        abs_tol=1.0e-8,
      ):
        raise ValueError('axis static and total temperatures are inconsistent with Mach')
      ####
    ####
  ####

  @property
  def density_kgpm3(self) -> float | None:
    if self.static_pressure_Pa is None or self.static_temperature_K is None:
      return None
    ####
    if self.specific_gas_constant_JpkgK is None:
      return None
    ####
    return self.static_pressure_Pa / (
      self.specific_gas_constant_JpkgK * self.static_temperature_K
    )
  ####

  @property
  def total_pressure_Pa(self) -> float | None:
    if self.static_pressure_Pa is None:
      return None
    ####
    factor = 1.0 + 0.5 * (self.gamma - 1.0) * self.mach**2
    try:
      pressure = self.static_pressure_Pa * factor ** (self.gamma / (self.gamma - 1.0))
    except OverflowError:
      return None
    ####
    return pressure if isfinite(pressure) and pressure > 0.0 else None
  ####
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricNozzleStartlineResult:
  """Source-bound mapping of a radial nozzle profile into MOC boundary data."""

  status: MocAxisymmetricNozzleStartlineStatus
  profile_id: str
  profile_digest_sha256: str
  source_reference: str
  source_sha256: str | None
  x_m: float
  centerline_state: MocAxisymmetricNozzleAxisState | None
  radial_states: tuple[MocAxisymmetricRotationalCharacteristicState, ...]
  total_temperature_K: float | None
  integrated_mass_flow_rate_kgps: float | None
  message: str = ''

  def __post_init__(self) -> None:
    if not self.profile_id or not self.source_reference:
      raise ValueError('axisymmetric nozzle startline must retain source identity')
    ####
    if len(self.profile_digest_sha256) != 64:
      raise ValueError('axisymmetric nozzle startline profile digest must be SHA-256')
    ####
    object.__setattr__(self, 'radial_states', tuple(self.radial_states))
    if self.converged and (self.centerline_state is None or not self.radial_states):
      raise ValueError('a converged axisymmetric startline requires centerline and radial states')
    ####
    if not self.converged and (self.centerline_state is not None or self.radial_states):
      raise ValueError('a blocked axisymmetric startline cannot carry partial solver states')
    ####
  ####

  @property
  def converged(self) -> bool:
    return self.status is MocAxisymmetricNozzleStartlineStatus.CONVERGED_RESEARCH_INPUT
  ####

  @property
  def physical_validation_verified(self) -> bool:
    return False
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####
####


class MocAxisymmetricRotationalCharacteristicStatus(str, Enum):
  """Structured outcomes for one axisymmetric rotational MOC point."""

  CONVERGED = 'converged'
  INVALID_INPUT = 'invalid_input'
  GEOMETRY_FAILURE = 'geometry_failure'
  AXIS_SINGULARITY = 'axis_singularity'
  OUTSIDE_DOMAIN = 'outside_domain'
  COMPATIBILITY_FAILURE = 'compatibility_failure'
  MAX_ITERATIONS = 'max_iterations'
####


class MocAxisymmetricRotationalFieldStatus(str, Enum):
  """Outcome of marching an axisymmetric nozzle startline into an open field."""

  CONVERGED_OPEN = 'converged-open-axisymmetric-rotational-field'
  INVALID_INPUT = 'invalid_input'
  STARTLINE_UNAVAILABLE = 'axisymmetric-startline-unavailable'
  CHARACTERISTIC_FAILURE = 'axisymmetric-characteristic-failure'
  FRONT_ORDER_FAILURE = 'axisymmetric-front-order-failure'
  TOPOLOGY_FAILURE = 'axisymmetric-topology-failure'
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricRotationalFieldNode:
  """One marched state and the adjacent radial source pair that produced it."""

  layer_index: int
  interval_index: int
  inner_source: MocAxisymmetricRotationalCharacteristicState
  outer_source: MocAxisymmetricRotationalCharacteristicState
  point_result: MocAxisymmetricRotationalCharacteristicPointResult

  @property
  def state(self) -> MocAxisymmetricRotationalCharacteristicState:
    if self.point_result.state is None:
      raise ValueError('failed axisymmetric field node has no state')
    ####
    return self.point_result.state
  ####

  @property
  def point_m(self) -> tuple[float, float]:
    if self.point_result.point_m is None:
      raise ValueError('failed axisymmetric field node has no point')
    ####
    return self.point_result.point_m
  ####
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricRotationalFieldResult:
  """Source-bound, numerically marched axisymmetric field that remains open."""

  status: MocAxisymmetricRotationalFieldStatus
  profile_id: str | None
  profile_digest_sha256: str | None
  source_reference: str | None
  source_sha256: str | None
  centerline_state: MocAxisymmetricNozzleAxisState | None
  initial_front: tuple[MocAxisymmetricRotationalCharacteristicState, ...]
  fronts: tuple[tuple[MocAxisymmetricRotationalCharacteristicState, ...], ...]
  nodes: tuple[MocAxisymmetricRotationalFieldNode, ...]
  cells: tuple[MocCharacteristicCell, ...]
  topology: MocTopologyResult
  requested_layer_count: int
  completed_layer_count: int
  maximum_entropy_gradient_mismatch_over_R_per_m: float | None
  maximum_compatibility_residual: float | None
  minimum_forward_margin_m: float | None
  message: str = ''

  def __post_init__(self) -> None:
    object.__setattr__(self, 'initial_front', tuple(self.initial_front))
    object.__setattr__(self, 'fronts', tuple(tuple(front) for front in self.fronts))
    object.__setattr__(self, 'nodes', tuple(self.nodes))
    object.__setattr__(self, 'cells', tuple(self.cells))
    if self.profile_digest_sha256 is not None and len(self.profile_digest_sha256) != 64:
      raise ValueError('profile_digest_sha256 must be a SHA-256 digest')
    ####
    if self.completed_layer_count < 0 or self.requested_layer_count < 0:
      raise ValueError('axisymmetric field layer counts must be nonnegative')
    ####
    if self.completed_layer_count > self.requested_layer_count:
      raise ValueError('completed axisymmetric field layers exceed the requested count')
    ####
  ####

  @property
  def converged(self) -> bool:
    return self.status is MocAxisymmetricRotationalFieldStatus.CONVERGED_OPEN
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
      'status': self.status.value,
      'profile_id': self.profile_id,
      'profile_digest_sha256': self.profile_digest_sha256,
      'source_reference': self.source_reference,
      'source_sha256': self.source_sha256,
      'initial_station_count': len(self.initial_front),
      'front_count': len(self.fronts),
      'node_count': len(self.nodes),
      'cell_count': len(self.cells),
      'requested_layer_count': self.requested_layer_count,
      'completed_layer_count': self.completed_layer_count,
      'topology': {
        'status': self.topology.status.value,
        'connected': self.topology.connected,
        'boundary_edge_count': self.topology.boundary_edge_count,
        'nonmanifold_edge_count': self.topology.nonmanifold_edge_count,
      },
      'maximum_entropy_gradient_mismatch_over_R_per_m': (
        self.maximum_entropy_gradient_mismatch_over_R_per_m
      ),
      'maximum_compatibility_residual': self.maximum_compatibility_residual,
      'minimum_forward_margin_m': self.minimum_forward_margin_m,
      'physical_closure_verified': self.physical_closure_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricRotationalCharacteristicState:
  """Supersonic state in an axisymmetric meridional ``(x, r)`` plane.

  ``entropy_over_R`` is the specific entropy divided by the same specific gas
  constant for every state in a connected field. Its additive reference is
  arbitrary. ``radius_m`` is the physical distance from the symmetry axis and
  must remain positive for this local characteristic update.
  """

  x_m: float
  radius_m: float
  theta_rad: float
  mach: float
  entropy_over_R: float
  gamma: float = 1.4
  total_temperature_K: float | None = None
  specific_gas_constant_JpkgK: float | None = None
  entropy_reference_pressure_Pa: float | None = None
  entropy_reference_temperature_K: float | None = None

  def __post_init__(self) -> None:
    values = (
      self.x_m,
      self.radius_m,
      self.theta_rad,
      self.mach,
      self.entropy_over_R,
      self.gamma,
    )
    if any(not isfinite(float(value)) for value in values):
      raise ValueError('axisymmetric rotational state values must be finite')
    ####
    if self.radius_m <= 0.0:
      raise ValueError('axisymmetric rotational state radius must be positive')
    ####
    if self.mach <= 1.0:
      raise ValueError('axisymmetric rotational characteristic Mach number must exceed one')
    ####
    if self.gamma <= 1.0:
      raise ValueError('axisymmetric rotational characteristic gamma must exceed one')
    ####
    thermo_context = (
      self.total_temperature_K,
      self.specific_gas_constant_JpkgK,
      self.entropy_reference_pressure_Pa,
      self.entropy_reference_temperature_K,
    )
    if any(value is not None for value in thermo_context) and any(
      value is None for value in thermo_context
    ):
      raise ValueError('axisymmetric thermodynamic context must be supplied as a complete set')
    ####
    if all(value is not None for value in thermo_context):
      if any(
        not isfinite(float(value)) or float(value) <= 0.0
        for value in thermo_context
      ):
        raise ValueError('axisymmetric thermodynamic context values must be finite and positive')
      ####
      if self.static_pressure_Pa is None or self.static_pressure_Pa <= 0.0:
        raise ValueError('axisymmetric thermodynamic context yields invalid static pressure')
      ####
    ####
  ####

  @property
  def mu_rad(self) -> float:
    return mach_angle_rad(self.mach)
  ####

  @property
  def velocity_ratio(self) -> float:
    """Return NACA's ``W = V/V_limit`` for a constant-total-enthalpy step."""

    mach_squared = self.mach**2
    return sqrt(
      (self.gamma - 1.0)
      * mach_squared
      / ((self.gamma - 1.0) * mach_squared + 2.0)
    )
  ####

  @property
  def has_thermodynamic_context(self) -> bool:
    return self.total_temperature_K is not None
  ####

  @property
  def static_temperature_K(self) -> float | None:
    if self.total_temperature_K is None:
      return None
    ####
    return self.total_temperature_K / (
      1.0 + 0.5 * (self.gamma - 1.0) * self.mach**2
    )
  ####

  @property
  def static_pressure_Pa(self) -> float | None:
    if (
      self.entropy_reference_pressure_Pa is None
      or self.entropy_reference_temperature_K is None
      or self.static_temperature_K is None
    ):
      return None
    ####
    if (
      not isfinite(self.static_temperature_K)
      or self.static_temperature_K <= 0.0
    ):
      return None
    ####
    logarithmic_pressure_ratio = (
      self.gamma
      / (self.gamma - 1.0)
      * log(self.static_temperature_K / self.entropy_reference_temperature_K)
      - self.entropy_over_R
    )
    try:
      pressure = self.entropy_reference_pressure_Pa * exp(logarithmic_pressure_ratio)
    except OverflowError:
      return None
    ####
    return pressure if isfinite(pressure) and pressure > 0.0 else None
  ####

  @property
  def density_kgpm3(self) -> float | None:
    pressure = self.static_pressure_Pa
    temperature = self.static_temperature_K
    gas_constant = self.specific_gas_constant_JpkgK
    if pressure is None or temperature is None or gas_constant is None:
      return None
    ####
    density = pressure / (gas_constant * temperature)
    return density if isfinite(density) and density > 0.0 else None
  ####

  @property
  def speed_mps(self) -> float | None:
    temperature = self.static_temperature_K
    gas_constant = self.specific_gas_constant_JpkgK
    if temperature is None or gas_constant is None:
      return None
    ####
    speed = self.mach * sqrt(self.gamma * gas_constant * temperature)
    return speed if isfinite(speed) and speed > 0.0 else None
  ####

  @property
  def axial_velocity_mps(self) -> float | None:
    speed = self.speed_mps
    return None if speed is None else speed * cos(self.theta_rad)
  ####

  @property
  def radial_velocity_mps(self) -> float | None:
    speed = self.speed_mps
    return None if speed is None else speed * sin(self.theta_rad)
  ####

  @property
  def total_pressure_Pa(self) -> float | None:
    pressure = self.static_pressure_Pa
    if pressure is None:
      return None
    ####
    factor = 1.0 + 0.5 * (self.gamma - 1.0) * self.mach**2
    try:
      total_pressure = pressure * factor ** (self.gamma / (self.gamma - 1.0))
    except OverflowError:
      return None
    ####
    return total_pressure if isfinite(total_pressure) and total_pressure > 0.0 else None
  ####
####


def build_axisymmetric_nozzle_startline(
    profile: NozzleExitProfile,
    *,
    x_m: float,
    consistency_tolerance: float = 1.0e-6,
) -> MocAxisymmetricNozzleStartlineResult:
  """Map a uniform-enthalpy supersonic nozzle profile into MOC states.

  The centerline sample is retained as a separate boundary state because the
  axisymmetric compatibility coefficients contain ``1/r``. Off-axis samples
  become characteristic states with entropy referenced to the centerline.
  This adapter rejects subsonic, composition-varying, gas-varying, or
  total-enthalpy-varying profiles rather than discarding unsupported physics.
  The mapped data remains research input and is not an admitted physical source.
  """

  if not isinstance(profile, NozzleExitProfile):
    raise TypeError('profile must be a NozzleExitProfile')
  ####
  if isinstance(x_m, (bool, np.bool_)) or not isinstance(
    x_m,
    (int, float, np.integer, np.floating),
  ):
    raise TypeError('x_m must be a real numeric value and must not be a boolean')
  ####
  if not isfinite(float(x_m)):
    raise ValueError('x_m must be finite')
  ####
  if (
    isinstance(consistency_tolerance, bool)
    or not isfinite(consistency_tolerance)
    or consistency_tolerance <= 0.0
  ):
    raise ValueError('consistency_tolerance must be finite and positive')
  ####

  def blocked(
      status: MocAxisymmetricNozzleStartlineStatus,
      message: str,
  ) -> MocAxisymmetricNozzleStartlineResult:
    return MocAxisymmetricNozzleStartlineResult(
      status=status,
      profile_id=profile.profile_id,
      profile_digest_sha256=canonical_digest(profile),
      source_reference=profile.source_reference,
      source_sha256=profile.source_sha256,
      x_m=float(x_m),
      centerline_state=None,
      radial_states=(),
      total_temperature_K=None,
      integrated_mass_flow_rate_kgps=profile.integrated_mass_flow_rate_kgps,
      message=message,
    )
  ####

  if any(station.mach <= 1.0 for station in profile.stations):
    return blocked(
      MocAxisymmetricNozzleStartlineStatus.SUBSONIC_STATION_UNSUPPORTED,
      'axisymmetric rotational MOC startline requires every radial station to be supersonic',
    )
  ####

  reference_gas = profile.stations[0].gas
  reference_total_temperature = profile.stations[0].total_temperature_K
  for station in profile.stations[1:]:
    gas = station.gas
    if (
      not isclose(
        gas.gamma,
        reference_gas.gamma,
        rel_tol=consistency_tolerance,
        abs_tol=consistency_tolerance,
      )
      or not isclose(
        gas.specific_gas_constant_JpkgK,
        reference_gas.specific_gas_constant_JpkgK,
        rel_tol=consistency_tolerance,
        abs_tol=consistency_tolerance,
      )
      or gas.species_mass_fractions != reference_gas.species_mass_fractions
    ):
      return blocked(
        MocAxisymmetricNozzleStartlineStatus.GAS_MODEL_MISMATCH,
        'axisymmetric rotational MOC startline requires one gamma, gas constant, and composition',
      )
    ####
    if not isclose(
      station.total_temperature_K,
      reference_total_temperature,
      rel_tol=consistency_tolerance,
      abs_tol=consistency_tolerance,
    ):
      return blocked(
        MocAxisymmetricNozzleStartlineStatus.TOTAL_ENTHALPY_MISMATCH,
        'axisymmetric rotational MOC startline requires radially uniform total temperature',
      )
    ####
  ####

  centerline = profile.stations[0]
  gamma = reference_gas.gamma
  entropy_reference = 0.0

  def entropy_over_R(station: NozzleExitProfileStation) -> float:
    temperature = station.static_temperature_K
    pressure = station.static_pressure_Pa
    return (
      gamma / (gamma - 1.0) * log(temperature / centerline.static_temperature_K)
      - log(pressure / centerline.static_pressure_Pa)
    )
  ####

  axis_state = MocAxisymmetricNozzleAxisState(
    x_m=float(x_m),
    mach=centerline.mach,
    entropy_over_R=entropy_reference,
    gamma=gamma,
    static_pressure_Pa=centerline.static_pressure_Pa,
    static_temperature_K=centerline.static_temperature_K,
    total_temperature_K=reference_total_temperature,
    specific_gas_constant_JpkgK=reference_gas.specific_gas_constant_JpkgK,
  )
  radial_states = tuple(
    MocAxisymmetricRotationalCharacteristicState(
      x_m=float(x_m),
      radius_m=station.radius_m,
      theta_rad=station.flow_angle_rad,
      mach=station.mach,
      entropy_over_R=entropy_over_R(station),
      gamma=gamma,
      total_temperature_K=reference_total_temperature,
      specific_gas_constant_JpkgK=reference_gas.specific_gas_constant_JpkgK,
      entropy_reference_pressure_Pa=centerline.static_pressure_Pa,
      entropy_reference_temperature_K=centerline.static_temperature_K,
    )
    for station in profile.stations[1:]
  )
  return MocAxisymmetricNozzleStartlineResult(
    status=MocAxisymmetricNozzleStartlineStatus.CONVERGED_RESEARCH_INPUT,
    profile_id=profile.profile_id,
    profile_digest_sha256=canonical_digest(profile),
    source_reference=profile.source_reference,
    source_sha256=profile.source_sha256,
    x_m=float(x_m),
    centerline_state=axis_state,
    radial_states=radial_states,
    total_temperature_K=reference_total_temperature,
    integrated_mass_flow_rate_kgps=profile.integrated_mass_flow_rate_kgps,
    message='profile mapped to a research-only axisymmetric MOC startline',
  )
####


@dataclass(frozen=True, slots=True)
class MocAxisymmetricRotationalCharacteristicPointResult:
  """One axisymmetric MOC point with independently recomputable residuals."""

  status: MocAxisymmetricRotationalCharacteristicStatus
  state: MocAxisymmetricRotationalCharacteristicState | None
  point_m: tuple[float, float] | None
  entropy_gradient_plus_over_R_per_m: float | None
  entropy_gradient_minus_over_R_per_m: float | None
  entropy_gradient_mismatch_over_R_per_m: float | None
  compatibility_residual_plus: float | None
  compatibility_residual_minus: float | None
  geometry_residual: float | None
  intersection_status: str | None = None
  geometry_iteration_count: int = 0
  geometry_update_residual_m: float | None = None
  state_update_residual: float | None = None
  message: str = ''

  @property
  def converged(self) -> bool:
    return self.status is MocAxisymmetricRotationalCharacteristicStatus.CONVERGED
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####
####


def _failure(
    status: MocAxisymmetricRotationalCharacteristicStatus,
    message: str,
    *,
    point_m: tuple[float, float] | None = None,
    geometry_residual: float | None = None,
    intersection_status: str | None = None,
) -> MocAxisymmetricRotationalCharacteristicPointResult:
  return MocAxisymmetricRotationalCharacteristicPointResult(
    status=status,
    state=None,
    point_m=point_m,
    entropy_gradient_plus_over_R_per_m=None,
    entropy_gradient_minus_over_R_per_m=None,
    entropy_gradient_mismatch_over_R_per_m=None,
    compatibility_residual_plus=None,
    compatibility_residual_minus=None,
    geometry_residual=geometry_residual,
    intersection_status=intersection_status,
    message=message,
  )
####


def _characteristic_ray(
    source: MocAxisymmetricRotationalCharacteristicState,
    target: MocAxisymmetricRotationalCharacteristicState | None,
    *,
    first_family: bool,
) -> Ray2D:
  sign = 1.0 if first_family else -1.0
  source_angle = source.theta_rad + sign * source.mu_rad
  angle = source_angle
  if target is not None:
    target_angle = target.theta_rad + sign * target.mu_rad
    angle = 0.5 * (source_angle + target_angle)
  ####
  return Ray2D(
    origin=np.asarray((source.x_m, source.radius_m), dtype=float),
    direction=np.asarray((cos(angle), sin(angle)), dtype=float),
  )
####


def _velocity_ratio_to_mach(velocity_ratio: float, gamma: float) -> float | None:
  ratio_squared = velocity_ratio * velocity_ratio
  minimum_supersonic_squared = (gamma - 1.0) / (gamma + 1.0)
  if not isfinite(ratio_squared) or not (
    minimum_supersonic_squared < ratio_squared < 1.0
  ):
    return None
  ####
  mach_squared = 2.0 * ratio_squared / ((gamma - 1.0) * (1.0 - ratio_squared))
  if not isfinite(mach_squared) or mach_squared <= 1.0:
    return None
  ####
  return sqrt(mach_squared)
####


def _state_at_point(
    first_source: MocAxisymmetricRotationalCharacteristicState,
    second_source: MocAxisymmetricRotationalCharacteristicState,
    point: tuple[float, float],
    *,
    geometry_residual: float | None,
    intersection_status: str | None,
    position_tolerance_m: float,
    compatibility_tolerance: float,
) -> MocAxisymmetricRotationalCharacteristicPointResult:
  x_c, radius_c = point
  dx_a = x_c - first_source.x_m
  dx_b = x_c - second_source.x_m
  if min(dx_a, dx_b) <= position_tolerance_m:
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.GEOMETRY_FAILURE,
      'axisymmetric characteristic intersection is not downstream of both sources',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####
  if radius_c <= position_tolerance_m:
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.AXIS_SINGULARITY,
      'axisymmetric characteristic point reached the singular symmetry axis',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####

  gamma = first_source.gamma
  first_thermo_context = (
    first_source.total_temperature_K,
    first_source.specific_gas_constant_JpkgK,
    first_source.entropy_reference_pressure_Pa,
    first_source.entropy_reference_temperature_K,
  )
  second_thermo_context = (
    second_source.total_temperature_K,
    second_source.specific_gas_constant_JpkgK,
    second_source.entropy_reference_pressure_Pa,
    second_source.entropy_reference_temperature_K,
  )
  if any(value is None for value in first_thermo_context) != any(
    value is None for value in second_thermo_context
  ) or any(
    (first_value is None) != (second_value is None)
    or (
      first_value is not None
      and second_value is not None
      and not isclose(
        first_value,
        second_value,
        rel_tol=compatibility_tolerance,
        abs_tol=compatibility_tolerance,
      )
    )
    for first_value, second_value in zip(
      first_thermo_context,
      second_thermo_context,
      strict=True,
    )
  ):
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.INVALID_INPUT,
      'axisymmetric characteristic states must share one thermodynamic reference',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####
  beta_a = first_source.mu_rad
  beta_b = second_source.mu_rad
  theta_a = first_source.theta_rad
  theta_b = second_source.theta_rad
  wa = first_source.velocity_ratio
  wb = second_source.velocity_ratio
  xi_0 = dx_a
  xi_1 = first_source.x_m - second_source.x_m
  if xi_0 <= position_tolerance_m:
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.GEOMETRY_FAILURE,
      'axisymmetric first-family axial step is degenerate',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####
  g = 1.0 + xi_1 / xi_0
  h = wa / wb
  cos_a = cos(beta_a + theta_a)
  cos_b = cos(theta_b - beta_b)
  if min(abs(cos_a), abs(cos_b)) <= 1.0e-12 or min(wa, wb) <= 0.0:
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.OUTSIDE_DOMAIN,
      'axisymmetric characteristic coefficients are singular',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####

  e = sin(beta_a) / cos_a
  f = sin(beta_b) / cos_b
  denominator = e + g * f
  r = tan(beta_b) + h * tan(beta_a)
  if (
    not all(isfinite(value) for value in (g, h, e, f, denominator, r))
    or abs(denominator) <= 1.0e-14
    or abs(r) <= 1.0e-14
  ):
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.OUTSIDE_DOMAIN,
      'axisymmetric characteristic compatibility denominator is singular',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####

  l_a = sin(beta_a) * tan(beta_a) * sin(theta_a) / cos_a
  m_b = sin(beta_b) * tan(beta_b) * sin(theta_b) / cos_b
  entropy_step = (
    (second_source.entropy_over_R - first_source.entropy_over_R)
    / gamma
    / denominator
  )
  delta_theta = (
    1.0
    - h
    - (theta_a - theta_b) * tan(beta_b)
    + entropy_step
    * (g * f * sin(beta_b) ** 2 + h * e * sin(beta_a) ** 2)
    + xi_0 * m_b * g / second_source.radius_m
    - xi_0 * h * l_a / first_source.radius_m
  ) / r
  delta_wa_over_wa = (
    tan(beta_a) * delta_theta
    - entropy_step * e * sin(beta_a) ** 2
    + xi_0 * l_a / first_source.radius_m
  )
  wc = wa * (1.0 + delta_wa_over_wa)
  entropy_c = (
    first_source.entropy_over_R + entropy_step * e * gamma
  )
  mach_c = _velocity_ratio_to_mach(wc, gamma)
  if mach_c is None or not all(isfinite(value) for value in (delta_theta, entropy_c)):
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.OUTSIDE_DOMAIN,
      'axisymmetric compatibility produced a non-supersonic or nonfinite state',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####

  state = MocAxisymmetricRotationalCharacteristicState(
    x_m=x_c,
    radius_m=radius_c,
    theta_rad=theta_a + delta_theta,
    mach=mach_c,
    entropy_over_R=entropy_c,
    gamma=gamma,
    total_temperature_K=first_source.total_temperature_K,
    specific_gas_constant_JpkgK=first_source.specific_gas_constant_JpkgK,
    entropy_reference_pressure_Pa=first_source.entropy_reference_pressure_Pa,
    entropy_reference_temperature_K=first_source.entropy_reference_temperature_K,
  )
  gradient_a = (
    (entropy_c - first_source.entropy_over_R)
    * cos_a
    / (dx_a * sin(beta_a))
  )
  gradient_b = (
    (second_source.entropy_over_R - entropy_c)
    * cos_b
    / (dx_b * sin(beta_b))
  )
  gradient_mismatch = abs(gradient_a - gradient_b)
  compatibility_a = (
    delta_wa_over_wa
    - tan(beta_a) * (state.theta_rad - theta_a)
    - dx_a * l_a / first_source.radius_m
    + (entropy_c - first_source.entropy_over_R)
    * sin(beta_a) ** 2
    / gamma
  )
  delta_wb_over_wb = (wc - wb) / wb
  compatibility_b = (
    delta_wb_over_wb
    + tan(beta_b) * (state.theta_rad - theta_b)
    - dx_b * m_b / second_source.radius_m
    - (second_source.entropy_over_R - entropy_c)
    * sin(beta_b) ** 2
    / gamma
  )
  if not all(
    isfinite(value)
    for value in (
      gradient_a,
      gradient_b,
      gradient_mismatch,
      compatibility_a,
      compatibility_b,
    )
  ):
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.COMPATIBILITY_FAILURE,
      'axisymmetric compatibility audit produced a nonfinite residual',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####

  result = MocAxisymmetricRotationalCharacteristicPointResult(
    status=MocAxisymmetricRotationalCharacteristicStatus.CONVERGED,
    state=state,
    point_m=point,
    entropy_gradient_plus_over_R_per_m=gradient_a,
    entropy_gradient_minus_over_R_per_m=gradient_b,
    entropy_gradient_mismatch_over_R_per_m=gradient_mismatch,
    compatibility_residual_plus=compatibility_a,
    compatibility_residual_minus=compatibility_b,
    geometry_residual=geometry_residual,
    intersection_status=intersection_status,
  )
  if max(
    gradient_mismatch,
    abs(compatibility_a),
    abs(compatibility_b),
  ) > compatibility_tolerance:
    return replace(
      result,
      status=MocAxisymmetricRotationalCharacteristicStatus.COMPATIBILITY_FAILURE,
      message='axisymmetric entropy-gradient or characteristic residual exceeded tolerance',
    )
  ####
  return result
####


def axisymmetric_rotational_interior_characteristic_point(
    first_source: MocAxisymmetricRotationalCharacteristicState,
    second_source: MocAxisymmetricRotationalCharacteristicState,
    *,
    position_tolerance_m: float = 1.0e-10,
    compatibility_tolerance: float = 1.0e-9,
    condition_limit: float = 1.0e10,
    maximum_geometry_iterations: int = 16,
) -> MocAxisymmetricRotationalCharacteristicPointResult:
  """Advance a meridional interior point from first- and second-family data.

  The first family is ``theta + mu`` and the second is ``theta - mu``. The
  finite-difference state update uses NACA Report 841 equations 30--36,
  including the ``1/r`` cylindrical terms and the entropy gradient between
  streamlines. Geometry and state are iterated together. A converged point is
  local numerical evidence only; it does not verify field closure or source
  validity.
  """

  if not isinstance(first_source, MocAxisymmetricRotationalCharacteristicState):
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.INVALID_INPUT,
      'first_source must be an axisymmetric rotational state',
    )
  ####
  if not isinstance(second_source, MocAxisymmetricRotationalCharacteristicState):
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.INVALID_INPUT,
      'second_source must be an axisymmetric rotational state',
    )
  ####
  if not isfinite(position_tolerance_m) or position_tolerance_m <= 0.0:
    raise ValueError('position_tolerance_m must be finite and positive')
  ####
  if not isfinite(compatibility_tolerance) or compatibility_tolerance <= 0.0:
    raise ValueError('compatibility_tolerance must be finite and positive')
  ####
  if not isfinite(condition_limit) or condition_limit <= 1.0:
    raise ValueError('condition_limit must be finite and greater than one')
  ####
  if (
    isinstance(maximum_geometry_iterations, bool)
    or not isinstance(maximum_geometry_iterations, int)
    or maximum_geometry_iterations < 0
  ):
    raise ValueError('maximum_geometry_iterations must be a nonnegative integer')
  ####
  if abs(first_source.gamma - second_source.gamma) > compatibility_tolerance:
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.INVALID_INPUT,
      'incoming axisymmetric states must use the same gamma',
    )
  ####
  intersection = intersect_rays(
    _characteristic_ray(first_source, None, first_family=True),
    _characteristic_ray(second_source, None, first_family=False),
    condition_limit=condition_limit,
    parameter_tolerance=position_tolerance_m,
  )
  if not intersection.is_success or intersection.point is None:
    return _failure(
      MocAxisymmetricRotationalCharacteristicStatus.GEOMETRY_FAILURE,
      f'axisymmetric characteristic rays do not intersect forward: {intersection.status.value}',
      geometry_residual=intersection.residual,
      intersection_status=intersection.status.value,
    )
  ####
  point = (float(intersection.point[0]), float(intersection.point[1]))
  candidate = _state_at_point(
    first_source,
    second_source,
    point,
    geometry_residual=intersection.residual,
    intersection_status=intersection.status.value,
    position_tolerance_m=position_tolerance_m,
    compatibility_tolerance=compatibility_tolerance,
  )
  if not candidate.converged or candidate.state is None:
    return candidate
  ####
  if maximum_geometry_iterations == 0:
    return candidate
  ####

  for iteration in range(1, maximum_geometry_iterations + 1):
    updated_intersection = intersect_rays(
      _characteristic_ray(first_source, candidate.state, first_family=True),
      _characteristic_ray(second_source, candidate.state, first_family=False),
      condition_limit=condition_limit,
      parameter_tolerance=position_tolerance_m,
    )
    if not updated_intersection.is_success or updated_intersection.point is None:
      return _failure(
        MocAxisymmetricRotationalCharacteristicStatus.GEOMETRY_FAILURE,
        'axisymmetric state/geometry iteration lost a forward characteristic intersection',
        geometry_residual=updated_intersection.residual,
        intersection_status=updated_intersection.status.value,
      )
    ####
    point = (
      float(updated_intersection.point[0]),
      float(updated_intersection.point[1]),
    )
    updated = _state_at_point(
      first_source,
      second_source,
      point,
      geometry_residual=updated_intersection.residual,
      intersection_status=updated_intersection.status.value,
      position_tolerance_m=position_tolerance_m,
      compatibility_tolerance=compatibility_tolerance,
    )
    if not updated.converged or updated.state is None or updated.point_m is None:
      return replace(updated, geometry_iteration_count=iteration)
    ####
    if candidate.state is None or candidate.point_m is None:
      return _failure(
        MocAxisymmetricRotationalCharacteristicStatus.GEOMETRY_FAILURE,
        'axisymmetric state/geometry iteration lost its previous point',
      )
    ####
    displacement = sqrt(
      (updated.point_m[0] - candidate.point_m[0]) ** 2
      + (updated.point_m[1] - candidate.point_m[1]) ** 2
    )
    state_change = max(
      abs(updated.state.theta_rad - candidate.state.theta_rad),
      abs(updated.state.mach - candidate.state.mach)
      / max(1.0, abs(updated.state.mach)),
      abs(updated.state.entropy_over_R - candidate.state.entropy_over_R),
    )
    candidate = replace(
      updated,
      geometry_iteration_count=iteration,
      geometry_update_residual_m=displacement,
      state_update_residual=state_change,
    )
    if displacement <= position_tolerance_m and state_change <= compatibility_tolerance:
      return candidate
    ####
  ####

  return replace(
    candidate,
    status=MocAxisymmetricRotationalCharacteristicStatus.MAX_ITERATIONS,
    message='axisymmetric characteristic state and geometry did not converge',
  )
####


def _axisymmetric_field_result(
    *,
    status: MocAxisymmetricRotationalFieldStatus,
    startline: MocAxisymmetricNozzleStartlineResult | None,
    initial_front: tuple[MocAxisymmetricRotationalCharacteristicState, ...],
    fronts: tuple[tuple[MocAxisymmetricRotationalCharacteristicState, ...], ...],
    nodes: tuple[MocAxisymmetricRotationalFieldNode, ...],
    cells: tuple[MocCharacteristicCell, ...],
    requested_layer_count: int,
    completed_layer_count: int,
    minimum_forward_margin_m: float | None,
    message: str,
) -> MocAxisymmetricRotationalFieldResult:
  topology = validate_moc_mesh(cells)
  if cells and (
    not topology.connected
    or topology.nonmanifold_edge_count > 0
    or topology.status.value not in ('open', 'closed')
  ):
    status = MocAxisymmetricRotationalFieldStatus.TOPOLOGY_FAILURE
    message = f'axisymmetric characteristic mesh failed topology audit: {topology.message}'
  ####
  compatibility_residuals = tuple(
    abs(residual)
    for node in nodes
    for residual in (
      node.point_result.compatibility_residual_plus,
      node.point_result.compatibility_residual_minus,
    )
    if residual is not None
  )
  entropy_mismatches = tuple(
    node.point_result.entropy_gradient_mismatch_over_R_per_m
    for node in nodes
    if node.point_result.entropy_gradient_mismatch_over_R_per_m is not None
  )
  return MocAxisymmetricRotationalFieldResult(
    status=status,
    profile_id=None if startline is None else startline.profile_id,
    profile_digest_sha256=(
      None if startline is None else startline.profile_digest_sha256
    ),
    source_reference=None if startline is None else startline.source_reference,
    source_sha256=None if startline is None else startline.source_sha256,
    centerline_state=None if startline is None else startline.centerline_state,
    initial_front=initial_front,
    fronts=fronts,
    nodes=nodes,
    cells=cells,
    topology=topology,
    requested_layer_count=requested_layer_count,
    completed_layer_count=completed_layer_count,
    maximum_entropy_gradient_mismatch_over_R_per_m=max(
      entropy_mismatches,
      default=None,
    ),
    maximum_compatibility_residual=max(compatibility_residuals, default=None),
    minimum_forward_margin_m=minimum_forward_margin_m,
    message=message,
  )
####


def march_axisymmetric_nozzle_startline(
    startline: MocAxisymmetricNozzleStartlineResult,
    *,
    maximum_layers: int | None = None,
    position_tolerance_m: float = 1.0e-10,
    compatibility_tolerance: float = 1.0e-9,
) -> MocAxisymmetricRotationalFieldResult:
  """March adjacent radial nozzle states into a bounded open MOC mesh.

  The startline's off-axis states are ordered from the centerline outward.
  Each new point uses ``C+`` from the inner state and ``C-`` from the outer
  state. The march stops after the requested number of layers or when its
  triangular radial support has contracted to one point. The axis state is
  retained as boundary data but is never inserted into the singular ``1/r``
  compatibility equations. Ambient matching, axis reflection, global Euler
  closure, shock fitting, and source admission are outside this marcher.
  """

  if maximum_layers is not None and (
    isinstance(maximum_layers, bool)
    or not isinstance(maximum_layers, int)
    or maximum_layers <= 0
  ):
    raise ValueError('maximum_layers must be a positive integer when supplied')
  ####
  for name, value in (
    ('position_tolerance_m', position_tolerance_m),
    ('compatibility_tolerance', compatibility_tolerance),
  ):
    if isinstance(value, (bool, np.bool_)) or not isfinite(float(value)) or value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####

  if not isinstance(startline, MocAxisymmetricNozzleStartlineResult):
    return _axisymmetric_field_result(
      status=MocAxisymmetricRotationalFieldStatus.INVALID_INPUT,
      startline=None,
      initial_front=(),
      fronts=(),
      nodes=(),
      cells=(),
      requested_layer_count=0 if maximum_layers is None else maximum_layers,
      completed_layer_count=0,
      minimum_forward_margin_m=None,
      message='startline must be a MocAxisymmetricNozzleStartlineResult',
    )
  ####
  if not startline.converged or startline.centerline_state is None:
    return _axisymmetric_field_result(
      status=MocAxisymmetricRotationalFieldStatus.STARTLINE_UNAVAILABLE,
      startline=startline,
      initial_front=(),
      fronts=(),
      nodes=(),
      cells=(),
      requested_layer_count=0 if maximum_layers is None else maximum_layers,
      completed_layer_count=0,
      minimum_forward_margin_m=None,
      message=f'axisymmetric startline is not converged: {startline.message}',
    )
  ####

  initial_front = tuple(startline.radial_states)
  if len(initial_front) < 2:
    return _axisymmetric_field_result(
      status=MocAxisymmetricRotationalFieldStatus.INVALID_INPUT,
      startline=startline,
      initial_front=initial_front,
      fronts=(),
      nodes=(),
      cells=(),
      requested_layer_count=0 if maximum_layers is None else maximum_layers,
      completed_layer_count=0,
      minimum_forward_margin_m=None,
      message='axisymmetric startline requires at least two off-axis radial states',
    )
  ####
  if any(
    not isinstance(state, MocAxisymmetricRotationalCharacteristicState)
    for state in initial_front
  ):
    return _axisymmetric_field_result(
      status=MocAxisymmetricRotationalFieldStatus.INVALID_INPUT,
      startline=startline,
      initial_front=(),
      fronts=(),
      nodes=(),
      cells=(),
      requested_layer_count=0 if maximum_layers is None else maximum_layers,
      completed_layer_count=0,
      minimum_forward_margin_m=None,
      message='axisymmetric startline contains an invalid radial state',
    )
  ####

  gamma = startline.centerline_state.gamma
  if any(
    abs(state.x_m - startline.x_m) > position_tolerance_m
    or abs(state.gamma - gamma) > compatibility_tolerance
    or state.radius_m <= position_tolerance_m
    for state in initial_front
  ) or any(
    initial_front[index + 1].radius_m
    <= initial_front[index].radius_m + position_tolerance_m
    for index in range(len(initial_front) - 1)
  ):
    return _axisymmetric_field_result(
      status=MocAxisymmetricRotationalFieldStatus.INVALID_INPUT,
      startline=startline,
      initial_front=initial_front,
      fronts=(),
      nodes=(),
      cells=(),
      requested_layer_count=0 if maximum_layers is None else maximum_layers,
      completed_layer_count=0,
      minimum_forward_margin_m=None,
      message=(
        'axisymmetric radial states must share the startline station and gas model '
        'and increase strictly away from the axis'
      ),
    )
  ####

  requested_layer_count = (
    len(initial_front) - 1 if maximum_layers is None else maximum_layers
  )
  fronts: list[tuple[MocAxisymmetricRotationalCharacteristicState, ...]] = [
    initial_front
  ]
  nodes: list[MocAxisymmetricRotationalFieldNode] = []
  cells: list[MocCharacteristicCell] = []
  forward_margins: list[float] = []
  for layer_index in range(requested_layer_count):
    current_front = fronts[-1]
    if len(current_front) < 2:
      break
    ####
    next_front: list[MocAxisymmetricRotationalCharacteristicState] = []
    for interval_index, (inner, outer) in enumerate(
      zip(current_front[:-1], current_front[1:], strict=True)
    ):
      point_result = axisymmetric_rotational_interior_characteristic_point(
        inner,
        outer,
        position_tolerance_m=position_tolerance_m,
        compatibility_tolerance=compatibility_tolerance,
      )
      if not point_result.converged or point_result.state is None:
        return _axisymmetric_field_result(
          status=MocAxisymmetricRotationalFieldStatus.CHARACTERISTIC_FAILURE,
          startline=startline,
          initial_front=initial_front,
          fronts=tuple(fronts),
          nodes=tuple(nodes),
          cells=tuple(cells),
          requested_layer_count=requested_layer_count,
          completed_layer_count=len(fronts) - 1,
          minimum_forward_margin_m=min(forward_margins, default=None),
          message=(
            f'axisymmetric field layer {layer_index}, interval {interval_index} '
            f'failed: {point_result.message}'
          ),
        )
      ####
      state = point_result.state
      margin = state.x_m - max(inner.x_m, outer.x_m)
      if (
        margin <= position_tolerance_m
        or state.radius_m <= inner.radius_m + position_tolerance_m
        or state.radius_m >= outer.radius_m - position_tolerance_m
      ):
        return _axisymmetric_field_result(
          status=MocAxisymmetricRotationalFieldStatus.FRONT_ORDER_FAILURE,
          startline=startline,
          initial_front=initial_front,
          fronts=tuple(fronts),
          nodes=tuple(nodes),
          cells=tuple(cells),
          requested_layer_count=requested_layer_count,
          completed_layer_count=len(fronts) - 1,
          minimum_forward_margin_m=min(forward_margins, default=None),
          message=(
            f'axisymmetric field layer {layer_index}, interval {interval_index} '
            'left its radial source interval or lacked forward axial margin'
          ),
        )
      ####
      next_front.append(state)
      forward_margins.append(margin)
      nodes.append(
        MocAxisymmetricRotationalFieldNode(
          layer_index=layer_index,
          interval_index=interval_index,
          inner_source=inner,
          outer_source=outer,
          point_result=point_result,
        )
      )
    ####

    if any(
      next_front[index + 1].radius_m
      <= next_front[index].radius_m + position_tolerance_m
      for index in range(len(next_front) - 1)
    ):
      return _axisymmetric_field_result(
        status=MocAxisymmetricRotationalFieldStatus.FRONT_ORDER_FAILURE,
        startline=startline,
        initial_front=initial_front,
        fronts=tuple(fronts),
        nodes=tuple(nodes),
        cells=tuple(cells),
        requested_layer_count=requested_layer_count,
        completed_layer_count=len(fronts) - 1,
        minimum_forward_margin_m=min(forward_margins, default=None),
        message=f'axisymmetric field layer {layer_index} changed radial front order',
      )
    ####

    try:
      for interval_index in range(len(next_front) - 1):
        cells.append(
          MocCharacteristicCell(
            cell_index=len(cells),
            cell_kind=f'axisymmetric-rotational-layer-{layer_index}',
            vertices_xr_m=(
              (current_front[interval_index].x_m, current_front[interval_index].radius_m),
              (current_front[interval_index + 1].x_m, current_front[interval_index + 1].radius_m),
              (next_front[interval_index + 1].x_m, next_front[interval_index + 1].radius_m),
              (next_front[interval_index].x_m, next_front[interval_index].radius_m),
            ),
            centerline_indices=(),
            boundary_indices=(interval_index, interval_index + 1),
          )
        )
      ####
      cells.append(
        MocCharacteristicCell(
          cell_index=len(cells),
          cell_kind=f'axisymmetric-rotational-terminal-{layer_index}',
          vertices_xr_m=(
            (current_front[-2].x_m, current_front[-2].radius_m),
            (current_front[-1].x_m, current_front[-1].radius_m),
            (next_front[-1].x_m, next_front[-1].radius_m),
          ),
          centerline_indices=(),
          boundary_indices=(len(next_front) - 1, len(next_front)),
        )
      )
    except ValueError as error:
      return _axisymmetric_field_result(
        status=MocAxisymmetricRotationalFieldStatus.FRONT_ORDER_FAILURE,
        startline=startline,
        initial_front=initial_front,
        fronts=tuple(fronts),
        nodes=tuple(nodes),
        cells=tuple(cells),
        requested_layer_count=requested_layer_count,
        completed_layer_count=len(fronts) - 1,
        minimum_forward_margin_m=min(forward_margins, default=None),
        message=f'axisymmetric characteristic cell geometry failed: {error}',
      )
    ####
    fronts.append(tuple(next_front))
  ####

  result = _axisymmetric_field_result(
    status=MocAxisymmetricRotationalFieldStatus.CONVERGED_OPEN,
    startline=startline,
    initial_front=initial_front,
    fronts=tuple(fronts),
    nodes=tuple(nodes),
    cells=tuple(cells),
    requested_layer_count=requested_layer_count,
    completed_layer_count=len(fronts) - 1,
    minimum_forward_margin_m=min(forward_margins, default=None),
    message=(
      'axisymmetric source states were marched into a connected open field; '
      'centerline reflection, ambient matching, global closure, and promotion '
      'were not evaluated'
    ),
  )
  return result
####
