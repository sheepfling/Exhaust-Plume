"""Immutable nozzle-exit and ambient-state contracts."""

from __future__ import annotations

from enum import Enum
from math import cos, pi

from pydantic import BaseModel, ConfigDict, Field, model_validator

from exhaust_plume.models.gas.calorically_perfect import CaloricallyPerfectGas
from exhaust_plume.models.gas.contracts import SpeciesMassFraction


class NozzleStateSourceKind(str, Enum):
  DIRECT_UNIFORM_EXIT = 'direct-uniform-exit'
  DERIVED_ISENTROPIC = 'derived-isentropic'
  CEA_FROZEN = 'cea-frozen'
  CEA_EQUILIBRIUM = 'cea-equilibrium'
  PROFILED_EXIT = 'profiled-exit'
####


class NozzleExitInput(BaseModel):
  """Total nozzle conditions plus explicit geometric and flow inputs."""

  model_config = ConfigDict(frozen=True, extra='forbid', allow_inf_nan=False)

  mach: float = Field(gt=1.0)
  total_pressure_Pa: float = Field(gt=0.0)
  total_temperature_K: float = Field(gt=0.0)
  exit_radius_m: float = Field(gt=0.0)
  flow_angle_rad: float = 0.0
  mass_flow_rate_kg_per_s: float | None = Field(default=None, gt=0.0)
  exit_profile_id: str | None = None
  nozzle_solution_validated: bool = False
####


class NozzleExitState(BaseModel):
  """Uniform exit state with static and total quantities in SI units."""

  model_config = ConfigDict(frozen=True, extra='forbid', allow_inf_nan=False)

  static_pressure_Pa: float = Field(gt=0.0)
  static_temperature_K: float = Field(gt=0.0)
  mach: float = Field(gt=1.0)
  density_kgpm3: float = Field(gt=0.0)
  axial_velocity_mps: float = Field(gt=0.0)
  flow_angle_rad: float
  radius_m: float = Field(gt=0.0)
  mass_flow_rate_kgps: float = Field(gt=0.0)
  total_pressure_Pa: float = Field(gt=0.0)
  total_temperature_K: float = Field(gt=0.0)
  gas: CaloricallyPerfectGas
  species_mass_fractions: tuple[SpeciesMassFraction, ...] = ()
  source_kind: NozzleStateSourceKind = NozzleStateSourceKind.DERIVED_ISENTROPIC

  @model_validator(mode='after')
  def validate_species(self) -> NozzleExitState:
    if self.species_mass_fractions != self.gas.species_mass_fractions:
      raise ValueError('state species_mass_fractions must match gas species_mass_fractions')
    ####
    return self
  ####

  @property
  def area_m2(self) -> float:
    """Return circular exit area."""

    from math import pi
    return pi * self.radius_m**2
  ####

  @property
  def speed_of_sound_mps(self) -> float:
    """Return local speed of sound from the explicit gas model."""

    return self.gas.sound_speed_mps(self.static_temperature_K)
  ####

  @property
  def velocity_mps(self) -> float:
    """Return velocity magnitude from Mach and local sound speed."""

    return self.gas.velocity_mps(self.mach, self.static_temperature_K)
  ####
####


class NozzleExitProfileStation(BaseModel):
  """One measured or computed state on a circular nozzle exit radius."""

  model_config = ConfigDict(frozen=True, extra='forbid', allow_inf_nan=False)

  radius_m: float = Field(ge=0.0)
  mach: float = Field(gt=0.0)
  flow_angle_rad: float
  static_pressure_Pa: float = Field(gt=0.0)
  static_temperature_K: float = Field(gt=0.0)
  gas: CaloricallyPerfectGas

  @property
  def density_kgpm3(self) -> float:
    return self.gas.density_from_pressure_temperature(
      self.static_pressure_Pa,
      self.static_temperature_K,
    )
  ####

  @property
  def velocity_mps(self) -> float:
    return self.gas.velocity_mps(self.mach, self.static_temperature_K)
  ####

  @property
  def axial_velocity_mps(self) -> float:
    return self.velocity_mps * cos(self.flow_angle_rad)
  ####

  @property
  def total_temperature_K(self) -> float:
    return self.gas.total_temperature_from_static(
      self.mach,
      self.static_temperature_K,
    )
  ####

  @property
  def total_pressure_Pa(self) -> float:
    return self.gas.total_pressure_from_static(
      self.mach,
      self.static_pressure_Pa,
    )
  ####

  @property
  def axial_mass_flux_kg_per_m2_s(self) -> float:
    return self.density_kgpm3 * self.axial_velocity_mps
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'radius_m': self.radius_m,
      'mach': self.mach,
      'flow_angle_rad': self.flow_angle_rad,
      'static_pressure_Pa': self.static_pressure_Pa,
      'static_temperature_K': self.static_temperature_K,
      'density_kgpm3': self.density_kgpm3,
      'axial_velocity_mps': self.axial_velocity_mps,
      'total_pressure_Pa': self.total_pressure_Pa,
      'total_temperature_K': self.total_temperature_K,
      'gas_gamma': self.gas.gamma,
      'gas_constant_JpkgK': self.gas.specific_gas_constant_JpkgK,
      'species_mass_fractions': [
        {
          'species': item.species,
          'mass_fraction': item.mass_fraction,
        }
        for item in self.gas.species_mass_fractions
      ],
    }
  ####
####


class NozzleExitProfile(BaseModel):
  """Radial station data for an axisymmetric circular nozzle exit.

  This is an immutable source-data contract. It does not imply that a
  downstream MOC or plume solver consumes the profile or that the profile has
  physical-validation status.
  """

  model_config = ConfigDict(frozen=True, extra='forbid', allow_inf_nan=False)

  profile_id: str = Field(min_length=1)
  source_reference: str = Field(min_length=1)
  source_sha256: str | None = Field(
    default=None,
    pattern=r'^[0-9a-fA-F]{64}$',
  )
  exit_radius_m: float = Field(gt=0.0)
  stations: tuple[NozzleExitProfileStation, ...]
  expected_mass_flow_rate_kgps: float | None = Field(default=None, gt=0.0)
  mass_flow_relative_tolerance: float = Field(default=1.0e-3, gt=0.0, le=0.1)

  @model_validator(mode='after')
  def validate_profile(self) -> NozzleExitProfile:
    if len(self.stations) < 3:
      raise ValueError('nozzle exit profile requires at least three radial stations')
    ####
    radii = tuple(float(station.radius_m) for station in self.stations)
    radius_tolerance = 1.0e-10 * max(1.0, float(self.exit_radius_m))
    if abs(radii[0]) > radius_tolerance:
      raise ValueError('nozzle exit profile must include the centerline radius zero')
    ####
    if abs(radii[-1] - float(self.exit_radius_m)) > radius_tolerance:
      raise ValueError('last nozzle exit profile station must match exit_radius_m')
    ####
    if any(
      radii[index + 1] <= radii[index]
      for index in range(len(radii) - 1)
    ):
      raise ValueError('nozzle exit profile radii must increase strictly')
    ####
    if abs(self.stations[0].flow_angle_rad) > 1.0e-8:
      raise ValueError('axisymmetric nozzle exit flow angle must be zero on the centerline')
    ####
    if any(station.axial_velocity_mps <= 0.0 for station in self.stations):
      raise ValueError('nozzle exit profile must have positive axial velocity at every station')
    ####
    if self.expected_mass_flow_rate_kgps is not None:
      relative_residual = abs(
        self.integrated_mass_flow_rate_kgps - self.expected_mass_flow_rate_kgps
      ) / max(self.expected_mass_flow_rate_kgps, 1.0e-30)
      if relative_residual > self.mass_flow_relative_tolerance:
        raise ValueError(
          'integrated nozzle exit profile mass flow does not match the declared '
          f'value (relative residual={relative_residual})'
        )
      ####
    ####
    return self
  ####

  @property
  def integrated_mass_flow_rate_kgps(self) -> float:
    """Integrate axial mass flux over the exit using radial trapezoids."""

    integral = 0.0
    for first, second in zip(self.stations[:-1], self.stations[1:], strict=True):
      first_integrand = first.axial_mass_flux_kg_per_m2_s * first.radius_m
      second_integrand = second.axial_mass_flux_kg_per_m2_s * second.radius_m
      integral += 0.5 * (first_integrand + second_integrand) * (
        second.radius_m - first.radius_m
      )
    ####
    return 2.0 * pi * integral
  ####

  @property
  def mass_flow_relative_residual(self) -> float | None:
    if self.expected_mass_flow_rate_kgps is None:
      return None
    ####
    return (
      self.integrated_mass_flow_rate_kgps
      - self.expected_mass_flow_rate_kgps
    ) / self.expected_mass_flow_rate_kgps
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  @property
  def physical_validation_verified(self) -> bool:
    return False
  ####

  @property
  def source_kind(self) -> NozzleStateSourceKind:
    return NozzleStateSourceKind.PROFILED_EXIT
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'profile_id': self.profile_id,
      'source_kind': self.source_kind.value,
      'source_reference': self.source_reference,
      'source_sha256': self.source_sha256,
      'geometry': 'axisymmetric-circular-radial',
      'exit_radius_m': self.exit_radius_m,
      'station_count': len(self.stations),
      'stations': [station.as_report() for station in self.stations],
      'integrated_mass_flow_rate_kgps': self.integrated_mass_flow_rate_kgps,
      'expected_mass_flow_rate_kgps': self.expected_mass_flow_rate_kgps,
      'mass_flow_relative_residual': self.mass_flow_relative_residual,
      'mass_flow_relative_tolerance': self.mass_flow_relative_tolerance,
      'physical_validation_verified': self.physical_validation_verified,
      'production_claim_allowed': self.production_claim_allowed,
    }
  ####
####


class PlanarNozzleExitProfileStation(BaseModel):
  """One state on a planar nozzle exit, indexed by signed transverse position."""

  model_config = ConfigDict(frozen=True, extra='forbid', allow_inf_nan=False)

  transverse_position_m: float
  mach: float = Field(gt=0.0)
  flow_angle_rad: float
  static_pressure_Pa: float = Field(gt=0.0)
  static_temperature_K: float = Field(gt=0.0)
  gas: CaloricallyPerfectGas

  @property
  def density_kgpm3(self) -> float:
    return self.gas.density_from_pressure_temperature(
      self.static_pressure_Pa,
      self.static_temperature_K,
    )
  ####

  @property
  def velocity_mps(self) -> float:
    return self.gas.velocity_mps(self.mach, self.static_temperature_K)
  ####

  @property
  def axial_velocity_mps(self) -> float:
    return self.velocity_mps * cos(self.flow_angle_rad)
  ####

  @property
  def total_temperature_K(self) -> float:
    return self.gas.total_temperature_from_static(
      self.mach,
      self.static_temperature_K,
    )
  ####

  @property
  def total_pressure_Pa(self) -> float:
    return self.gas.total_pressure_from_static(
      self.mach,
      self.static_pressure_Pa,
    )
  ####

  @property
  def axial_mass_flux_kg_per_m2_s(self) -> float:
    return self.density_kgpm3 * self.axial_velocity_mps
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'transverse_position_m': self.transverse_position_m,
      'mach': self.mach,
      'flow_angle_rad': self.flow_angle_rad,
      'static_pressure_Pa': self.static_pressure_Pa,
      'static_temperature_K': self.static_temperature_K,
      'density_kgpm3': self.density_kgpm3,
      'axial_velocity_mps': self.axial_velocity_mps,
      'total_pressure_Pa': self.total_pressure_Pa,
      'total_temperature_K': self.total_temperature_K,
      'gas_gamma': self.gas.gamma,
      'gas_constant_JpkgK': self.gas.specific_gas_constant_JpkgK,
      'species_mass_fractions': [
        {'species': item.species, 'mass_fraction': item.mass_fraction}
        for item in self.gas.species_mass_fractions
      ],
    }
  ####
####


class PlanarNozzleExitProfile(BaseModel):
  """Source data across the full height of a planar nozzle exit.

  Coordinates span from the lower lip through the centerline to the upper lip.
  This Cartesian contract is distinct from ``NozzleExitProfile``, which
  describes a circular axisymmetric radius. It records source data only and
  does not imply that a planar plume field or physical validation exists.
  """

  model_config = ConfigDict(frozen=True, extra='forbid', allow_inf_nan=False)

  profile_id: str = Field(min_length=1)
  source_reference: str = Field(min_length=1)
  source_sha256: str | None = Field(
    default=None,
    pattern=r'^[0-9a-fA-F]{64}$',
  )
  exit_half_height_m: float = Field(gt=0.0)
  stations: tuple[PlanarNozzleExitProfileStation, ...]
  expected_mass_flow_rate_kg_per_s_per_m: float | None = Field(
    default=None,
    gt=0.0,
  )
  mass_flow_relative_tolerance: float = Field(default=1.0e-3, gt=0.0, le=0.1)

  @model_validator(mode='after')
  def validate_profile(self) -> PlanarNozzleExitProfile:
    if len(self.stations) < 3:
      raise ValueError('planar nozzle exit profile requires at least three stations')
    ####
    positions = tuple(float(station.transverse_position_m) for station in self.stations)
    position_tolerance = 1.0e-10 * max(1.0, float(self.exit_half_height_m))
    if abs(positions[0] + self.exit_half_height_m) > position_tolerance:
      raise ValueError('first planar profile station must match the lower nozzle lip')
    ####
    if abs(positions[-1] - self.exit_half_height_m) > position_tolerance:
      raise ValueError('last planar profile station must match the upper nozzle lip')
    ####
    if any(
      positions[index + 1] <= positions[index]
      for index in range(len(positions) - 1)
    ):
      raise ValueError('planar nozzle exit positions must increase strictly')
    ####
    centerline_indices = tuple(
      index
      for index, position in enumerate(positions)
      if abs(position) <= position_tolerance
    )
    if len(centerline_indices) != 1:
      raise ValueError('planar nozzle exit profile must include the centerline once')
    ####
    if abs(self.stations[centerline_indices[0]].flow_angle_rad) > 1.0e-8:
      raise ValueError('planar nozzle exit flow angle must be zero on the centerline')
    ####
    if any(station.axial_velocity_mps <= 0.0 for station in self.stations):
      raise ValueError('planar nozzle exit profile must have positive axial velocity')
    ####
    if self.expected_mass_flow_rate_kg_per_s_per_m is not None:
      relative_residual = abs(
        self.integrated_mass_flow_rate_kg_per_s_per_m
        - self.expected_mass_flow_rate_kg_per_s_per_m
      ) / max(self.expected_mass_flow_rate_kg_per_s_per_m, 1.0e-30)
      if relative_residual > self.mass_flow_relative_tolerance:
        raise ValueError(
          'integrated planar nozzle exit mass flow per span does not match '
          f'the declared value (relative residual={relative_residual})'
        )
      ####
    ####
    return self
  ####

  @property
  def integrated_mass_flow_rate_kg_per_s_per_m(self) -> float:
    """Integrate axial mass flux across the exit using trapezoidal stations."""

    return sum(
      0.5
      * (first.axial_mass_flux_kg_per_m2_s + second.axial_mass_flux_kg_per_m2_s)
      * (second.transverse_position_m - first.transverse_position_m)
      for first, second in zip(self.stations[:-1], self.stations[1:], strict=True)
    )
  ####

  @property
  def mass_flow_relative_residual(self) -> float | None:
    if self.expected_mass_flow_rate_kg_per_s_per_m is None:
      return None
    ####
    return (
      self.integrated_mass_flow_rate_kg_per_s_per_m
      - self.expected_mass_flow_rate_kg_per_s_per_m
    ) / self.expected_mass_flow_rate_kg_per_s_per_m
  ####

  @property
  def source_kind(self) -> NozzleStateSourceKind:
    return NozzleStateSourceKind.PROFILED_EXIT
  ####

  @property
  def physical_validation_verified(self) -> bool:
    return False
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'profile_id': self.profile_id,
      'source_kind': self.source_kind.value,
      'source_reference': self.source_reference,
      'source_sha256': self.source_sha256,
      'geometry': 'planar-cartesian-full-height',
      'exit_half_height_m': self.exit_half_height_m,
      'station_count': len(self.stations),
      'stations': [station.as_report() for station in self.stations],
      'integrated_mass_flow_rate_kg_per_s_per_m': (
        self.integrated_mass_flow_rate_kg_per_s_per_m
      ),
      'expected_mass_flow_rate_kg_per_s_per_m': (
        self.expected_mass_flow_rate_kg_per_s_per_m
      ),
      'mass_flow_relative_residual': self.mass_flow_relative_residual,
      'mass_flow_relative_tolerance': self.mass_flow_relative_tolerance,
      'physical_validation_verified': self.physical_validation_verified,
      'production_claim_allowed': self.production_claim_allowed,
    }
  ####
####


class AmbientInput(BaseModel):
  """Resolved ambient inputs; altitude is metadata, not a hidden state solve."""

  model_config = ConfigDict(frozen=True, extra='forbid', allow_inf_nan=False)

  pressure_Pa: float = Field(gt=0.0)
  temperature_K: float = Field(gt=0.0)
  velocity_x_m_per_s: float = 0.0
  velocity_y_m_per_s: float = 0.0
  velocity_z_m_per_s: float = 0.0
  species_mass_fractions: tuple[SpeciesMassFraction, ...] = ()
  geopotential_altitude_m: float | None = None
####


class AmbientState(BaseModel):
  """Static ambient state used by the core solver."""

  model_config = ConfigDict(frozen=True, extra='forbid', allow_inf_nan=False)

  pressure_Pa: float = Field(gt=0.0)
  temperature_K: float = Field(gt=0.0)
  density_kgpm3: float = Field(gt=0.0)
  velocity_xyz_mps: tuple[float, float, float]
  species_mass_fractions: tuple[SpeciesMassFraction, ...] = ()
  geopotential_altitude_m: float | None = None

  @model_validator(mode='after')
  def validate_velocity(self) -> AmbientState:
    if len(self.velocity_xyz_mps) != 3:
      raise ValueError('velocity_xyz_mps must have three components')
    ####
    return self
  ####
####
