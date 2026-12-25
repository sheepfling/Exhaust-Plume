"""Isentropic quasi-one-dimensional flow profile on a retained nozzle contour."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from json import dumps
from math import isclose, isfinite, pi
from typing import Sequence

from exhaust_plume.models.gas.calorically_perfect import CaloricallyPerfectGas
from exhaust_plume.models.nozzle.area_mach import (
  MachBranch,
  calc_mass_flow_rate,
  solve_mach_from_area_ratio,
)
from exhaust_plume.models.nozzle.contour import (
  AxisymmetricNozzleContour,
)

__all__ = (
  'AxisymmetricNozzleQuasi1DProfile',
  'AxisymmetricNozzleQuasi1DStation',
  'solve_axisymmetric_nozzle_quasi_1d',
)

_MASS_FLOW_RELATIVE_TOLERANCE = 2.0e-8


@dataclass(frozen=True, slots=True)
class AxisymmetricNozzleQuasi1DStation:
  """Isentropic centerline-uniform state and wall geometry at one station."""

  x_m: float
  wall_radius_m: float
  area_ratio_to_throat: float
  wall_tangent_angle_rad: float
  mach: float
  static_pressure_Pa: float
  static_temperature_K: float
  density_kg_m3: float
  axial_velocity_m_s: float
  mass_flow_rate_kg_s: float

  def as_report(self) -> dict[str, float]:
    return {
      'x_m': self.x_m,
      'wall_radius_m': self.wall_radius_m,
      'area_ratio_to_throat': self.area_ratio_to_throat,
      'wall_tangent_angle_rad': self.wall_tangent_angle_rad,
      'mach': self.mach,
      'static_pressure_Pa': self.static_pressure_Pa,
      'static_temperature_K': self.static_temperature_K,
      'density_kg_m3': self.density_kg_m3,
      'axial_velocity_m_s': self.axial_velocity_m_s,
      'mass_flow_rate_kg_s': self.mass_flow_rate_kg_s,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class AxisymmetricNozzleQuasi1DProfile:
  """Replayable area-Mach solution with explicit quasi-1D claim limits.

  This result is suitable as a comparison or an initial-state reference. It
  assumes uniform axial flow at each section and has no radial solution,
  viscous wall layer, separation, or resolved lip expansion.
  """

  contour: AxisymmetricNozzleContour
  gas: CaloricallyPerfectGas
  total_pressure_Pa: float
  total_temperature_K: float
  stations: tuple[AxisymmetricNozzleQuasi1DStation, ...]

  def __post_init__(self) -> None:
    if not isinstance(self.contour, AxisymmetricNozzleContour):
      raise TypeError('contour must be an AxisymmetricNozzleContour')
    ####
    if not isinstance(self.gas, CaloricallyPerfectGas):
      raise TypeError('gas must be a CaloricallyPerfectGas')
    ####
    pressure = float(self.total_pressure_Pa)
    temperature = float(self.total_temperature_K)
    if not isfinite(pressure) or pressure <= 0.0:
      raise ValueError('total_pressure_Pa must be finite and positive')
    ####
    if not isfinite(temperature) or temperature <= 0.0:
      raise ValueError('total_temperature_K must be finite and positive')
    ####
    stations = tuple(self.stations)
    if len(stations) < 2 or any(
      not isinstance(station, AxisymmetricNozzleQuasi1DStation)
      for station in stations
    ):
      raise ValueError('stations must retain at least two typed profile samples')
    ####
    if stations[0].x_m != self.contour.throat_station_m:
      raise ValueError('profile must include the exact sonic-throat station')
    ####
    if stations[-1].x_m != self.contour.exit_station_m:
      raise ValueError('profile must include the exact nozzle-exit station')
    ####
    if any(right.x_m <= left.x_m for left, right in zip(stations, stations[1:])):
      raise ValueError('profile stations must be strictly increasing')
    ####
    for station in stations:
      expected = _derive_station(
        self.contour,
        self.gas,
        pressure,
        temperature,
        station.x_m,
      )
      for name in (
        'wall_radius_m',
        'area_ratio_to_throat',
        'wall_tangent_angle_rad',
        'mach',
        'static_pressure_Pa',
        'static_temperature_K',
        'density_kg_m3',
        'axial_velocity_m_s',
        'mass_flow_rate_kg_s',
      ):
        actual = float(getattr(station, name))
        target = float(getattr(expected, name))
        if not isfinite(actual) or not isclose(
          actual,
          target,
          rel_tol=2.0e-10,
          abs_tol=1.0e-12,
        ):
          raise ValueError(f'profile station {name} does not replay from its inputs')
        ####
      ####
    ####
    object.__setattr__(self, 'total_pressure_Pa', pressure)
    object.__setattr__(self, 'total_temperature_K', temperature)
    object.__setattr__(self, 'stations', stations)
  ####

  @property
  def expected_choked_mass_flow_rate_kg_s(self) -> float:
    return calc_mass_flow_rate(
      area_m2=pi * self.contour.throat_radius_m**2,
      mach=1.0,
      total_pressure_Pa=self.total_pressure_Pa,
      total_temperature_K=self.total_temperature_K,
      gamma=self.gas.gamma,
      specific_gas_constant_JpkgK=self.gas.specific_gas_constant_JpkgK,
    )
  ####

  @property
  def maximum_relative_mass_flow_residual(self) -> float:
    expected = self.expected_choked_mass_flow_rate_kg_s
    return max(
      abs(station.mass_flow_rate_kg_s - expected) / expected
      for station in self.stations
    )
  ####

  @property
  def mass_flow_closure_verified(self) -> bool:
    return self.maximum_relative_mass_flow_residual <= _MASS_FLOW_RELATIVE_TOLERANCE
  ####

  @property
  def profile_fingerprint(self) -> str:
    payload = dumps(
      {
        'model': 'axisymmetric-nozzle-quasi-1d-isentropic-v1',
        'contour_fingerprint': self.contour.geometry_fingerprint,
        'gas': self.gas.model_dump(mode='json'),
        'total_pressure_Pa': self.total_pressure_Pa,
        'total_temperature_K': self.total_temperature_K,
        'station_x_m': tuple(station.x_m for station in self.stations),
      },
      sort_keys=True,
      separators=(',', ':'),
      allow_nan=False,
    ).encode('utf-8')
    return sha256(payload).hexdigest()
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-nozzle-quasi-1d-isentropic-v1',
      'solver_id': 'area-mach-isentropic-quasi-1d-v1',
      'profile_fingerprint': self.profile_fingerprint,
      'contour_fingerprint': self.contour.geometry_fingerprint,
      'gas': self.gas.model_dump(mode='json'),
      'total_pressure_Pa': self.total_pressure_Pa,
      'total_temperature_K': self.total_temperature_K,
      'stations': tuple(station.as_report() for station in self.stations),
      'expected_choked_mass_flow_rate_kg_s': (
        self.expected_choked_mass_flow_rate_kg_s
      ),
      'maximum_relative_mass_flow_residual': (
        self.maximum_relative_mass_flow_residual
      ),
      'mass_flow_closure_verified': self.mass_flow_closure_verified,
      'resolved_radial_profile_available': False,
      'wall_boundary_solution_available': False,
      'production_claim_allowed': False,
    }
  ####
####


def solve_axisymmetric_nozzle_quasi_1d(
  *,
  contour: AxisymmetricNozzleContour,
  gas: CaloricallyPerfectGas,
  total_pressure_Pa: float,
  total_temperature_K: float,
  station_x_m: Sequence[float] | None = None,
) -> AxisymmetricNozzleQuasi1DProfile:
  """Solve the supersonic isentropic area-Mach branch along a wall contour.

  Requested stations must include both exact contour endpoints. The solution
  intentionally does not apply the local wall tangent to the velocity vector:
  that radial flow physics belongs to a resolved nozzle solver.
  """

  if not isinstance(contour, AxisymmetricNozzleContour):
    raise TypeError('contour must be an AxisymmetricNozzleContour')
  ####
  if not isinstance(gas, CaloricallyPerfectGas):
    raise TypeError('gas must be a CaloricallyPerfectGas')
  ####
  pressure = float(total_pressure_Pa)
  temperature = float(total_temperature_K)
  if not isfinite(pressure) or pressure <= 0.0:
    raise ValueError('total_pressure_Pa must be finite and positive')
  ####
  if not isfinite(temperature) or temperature <= 0.0:
    raise ValueError('total_temperature_K must be finite and positive')
  ####
  if station_x_m is None:
    stations_x = contour.x_stations_m
  else:
    stations_x = tuple(float(value) for value in station_x_m)
  ####
  if len(stations_x) < 2:
    raise ValueError('station_x_m must contain at least two stations')
  ####
  if stations_x[0] != contour.throat_station_m:
    raise ValueError('station_x_m must start at the exact sonic-throat station')
  ####
  if stations_x[-1] != contour.exit_station_m:
    raise ValueError('station_x_m must end at the exact nozzle-exit station')
  ####
  if any(not isfinite(value) for value in stations_x):
    raise ValueError('station_x_m values must be finite')
  ####
  if any(right <= left for left, right in zip(stations_x, stations_x[1:])):
    raise ValueError('station_x_m must be strictly increasing')
  ####
  stations = tuple(
    _derive_station(contour, gas, pressure, temperature, x)
    for x in stations_x
  )
  result = AxisymmetricNozzleQuasi1DProfile(
    contour=contour,
    gas=gas,
    total_pressure_Pa=pressure,
    total_temperature_K=temperature,
    stations=stations,
  )
  if not result.mass_flow_closure_verified:
    raise ValueError('quasi-1D profile does not conserve choked mass flow')
  ####
  return result
####


def _derive_station(
  contour: AxisymmetricNozzleContour,
  gas: CaloricallyPerfectGas,
  total_pressure_Pa: float,
  total_temperature_K: float,
  x_m: float,
) -> AxisymmetricNozzleQuasi1DStation:
  wall = contour.sample(x_m)
  area_ratio = wall.area_ratio_to_throat
  mach = (
    1.0
    if x_m == contour.throat_station_m
    else solve_mach_from_area_ratio(
      area_ratio,
      gas.gamma,
      MachBranch.SUPERSONIC,
    )
  )
  temperature = gas.static_temperature_from_total(mach, total_temperature_K)
  pressure = gas.static_pressure_from_total(mach, total_pressure_Pa)
  density = gas.density_from_pressure_temperature(pressure, temperature)
  velocity = gas.velocity_mps(mach, temperature)
  mass_flow = density * velocity * wall.cross_section_area_m2
  return AxisymmetricNozzleQuasi1DStation(
    x_m=x_m,
    wall_radius_m=wall.wall_radius_m,
    area_ratio_to_throat=area_ratio,
    wall_tangent_angle_rad=wall.wall_tangent_angle_rad,
    mach=mach,
    static_pressure_Pa=pressure,
    static_temperature_K=temperature,
    density_kg_m3=density,
    axial_velocity_m_s=velocity,
    mass_flow_rate_kg_s=mass_flow,
  )
####
