"""Single-valued swept regions for the steady pressure-matched integral model."""

from __future__ import annotations

from bisect import bisect_right
from math import hypot, isclose, isfinite, pi, sqrt, ulp
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import ConfigDict, Field, model_validator
from scipy.optimize import brentq

from exhaust_plume.contracts.common_v1 import ApiModel, Vector3
from exhaust_plume.models.plume.curved_plume import (
  AmbientState, ConstantEntrainment, CurvedPlumeOptions, CurvedPlumeResult, CurvedPlumeSource,
  CurvedPlumeTermination, UniformAmbientField, solveCurvedPlume,
)
from exhaust_plume.providers.curved_visual import CurvedIntegralVisualDefinition


class _FiniteModel(ApiModel):
  model_config = ConfigDict(allow_inf_nan=False)
####


def _mach(speed: float, cp: float, gas: float, temperature: float) -> float:
  if cp <= gas:
    raise ValueError('Ideal-gas specific heat must exceed the gas constant')
  ####
  return speed / sqrt((cp / (cp - gas)) * gas * temperature)
####


class WashedRegion(_FiniteModel):
  """One native top-hat state and the arc interval it owns."""

  zone_id: str = Field(min_length=1)
  arc_length_m: float = Field(ge=0)
  s_min_m: float = Field(ge=0)
  s_max_m: float = Field(gt=0)
  position_m: Vector3
  radius_m: float = Field(gt=0)
  velocity_mps: Vector3
  static_temperature_K: float = Field(gt=0)
  static_pressure_Pa: float = Field(gt=0)
  density_kgpm3: float = Field(gt=0)
  specific_heat_JpkgK: float = Field(gt=0)
  gas_constant_JpkgK: float = Field(gt=0)
  mach: float = Field(gt=0)
  mass_flow_kgps: float = Field(gt=0)
  exhaust_mass_fraction: float = Field(ge=0, le=1)
  ambient_velocity_mps: Vector3
  ambient_density_kgpm3: float = Field(gt=0)
  entrainment_kgpspm: float = Field(ge=0)
  slenderness_ratio: float = Field(ge=0)

  @model_validator(mode='after')
  def validate_state(self) -> WashedRegion:
    speed = hypot(*self.velocity_mps)
    mach = _mach(speed, self.specific_heat_JpkgK, self.gas_constant_JpkgK, self.static_temperature_K)
    pressure = self.density_kgpm3 * self.gas_constant_JpkgK * self.static_temperature_K
    flux = self.density_kgpm3 * speed * pi * self.radius_m * self.radius_m
    if not (isclose(self.static_pressure_Pa, pressure, rel_tol=1e-10)
            and isclose(self.mach, mach, rel_tol=1e-10)
            and isclose(self.mass_flow_kgps, flux, rel_tol=1e-10)):
      raise ValueError('Expected a consistent ideal-gas bulk state and circular mass flux')
    ####
    return self
  ####
####


def _check_sweep(centers: np.ndarray, tangents: np.ndarray, radii: np.ndarray) -> None:
  """Certify that each station plane separates the full sweep before and after it.

  Over one interval, the normal before normalization is the linear blend of
  the two unit tangents. Its minimum length is cos(half the turn). The maximum
  excursion of a disk along a test normal is bounded by the interval's largest
  radius times the cross product length divided by that minimum. Convexity of
  the cross product norm makes endpoint checks sufficient over the interval.
  """
  half_cos = np.linalg.norm(tangents[1:] + tangents[:-1], axis=1) / 2
  if np.any(half_cos <= 1e-12):
    raise ValueError('Folded sweep with opposite station tangents')
  ####
  bound = np.maximum(radii[1:], radii[:-1]) / half_cos
  # Use the larger incident bound at shared stations. Work one plane at
  # a time so long trajectories use only linear auxiliary memory.
  scale = np.maximum(np.r_[bound[0], bound], np.r_[bound, bound[-1]])
  for i, normal in enumerate(tangents):
    signed = (centers - centers[i]) @ normal
    spread = scale * np.linalg.norm(np.cross(normal, tangents), axis=1)
    if np.any(signed[:i] >= -spread[:i]) or np.any(signed[i+1:] <= spread[i+1:]):
      raise ValueError(f'Cannot separate swept disks at station {i}. Check for folds or self-intersection')
    ####
  ####
####


class WashedPartition(ApiModel):
  """A bounded circular sweep with flat ends and no interpolation of flow states."""

  model_id: Literal['washed-integral-partition-v1'] = 'washed-integral-partition-v1'
  case_id: str = Field(min_length=1)
  output_frame_id: str = Field(min_length=1)
  source_definition_digest_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
  termination: Literal['DOMAIN_LIMIT', 'EQUILIBRIUM']
  applicability: Literal['exploratory'] = 'exploratory'
  boundary_rule: Literal['nearest-station-downstream-on-tie'] = 'nearest-station-downstream-on-tie'
  zones: tuple[WashedRegion, ...] = Field(min_length=2)

  @property
  def _geometry(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    centers = np.array([z.position_m for z in self.zones])
    tangents = np.array([z.velocity_mps for z in self.zones])
    tangents /= np.linalg.norm(tangents, axis=1)[:, None]
    radii = np.array([z.radius_m for z in self.zones])
    return centers, tangents, radii
  ####

  @model_validator(mode='after')
  def validate_partition(self) -> WashedPartition:
    if len({z.zone_id for z in self.zones}) != len(self.zones):
      raise ValueError('Duplicate washed region IDs')
    ####
    start = self.zones[0].arc_length_m
    for i, zone in enumerate(self.zones):
      s = zone.arc_length_m
      end = (s + self.zones[i+1].arc_length_m)/2 if i+1 < len(self.zones) else s
      if (start >= end or zone.s_min_m != start or zone.s_max_m != end
          or (i and s <= self.zones[i-1].arc_length_m)):
        raise ValueError('Expected increasing stations with contiguous midpoint boundaries')
      ####
      start = end
    ####
    _check_sweep(*self._geometry)
    return self
  ####

  def sample_sr(self, s_m: float, r_m: float) -> WashedRegion | None:
    """Look up arc length and unsigned distance from the local centerline."""
    if not isfinite(s_m) or not isfinite(r_m):
      raise ValueError('Point coordinates must be finite')
    ####
    if r_m < 0 or s_m < self.zones[0].arc_length_m or s_m > self.zones[-1].arc_length_m:
      return None
    ####
    i = min(len(self.zones)-2, bisect_right(self.zones, s_m, key=lambda z: z.arc_length_m)-1)
    a, b = self.zones[i:i+2]
    t = (s_m - a.arc_length_m) / (b.arc_length_m - a.arc_length_m)
    radius = (1-t)*a.radius_m + t*b.radius_m
    if r_m > radius + 8*ulp(radius):
      return None
    ####
    return b if s_m >= b.s_min_m else a
  ####

  def sample_xyz(self, x_m: float, y_m: float, z_m: float) -> WashedRegion | None:
    """Invert the sweep in the source frame. Neither cap extends past its plane."""
    point = np.array([x_m, y_m, z_m], dtype=float)
    if not np.all(np.isfinite(point)):
      raise ValueError('Point coordinates must be finite')
    ####
    centers, tangents, radii = self._geometry
    offsets = point - centers
    signed = np.einsum('ij,ij->i', offsets, tangents)
    # Allow for the roundoff of a rotated or translated face point.
    tol = 8 * ulp(max(np.max(np.abs(point)), np.max(radii)))
    if signed[0] < -tol or signed[-1] > tol:
      return None
    ####
    near = np.flatnonzero(np.abs(signed) <= tol)
    for k in near:
      if np.linalg.norm(offsets[k]) <= radii[k] + tol:
        return self.zones[k]
      ####
    ####
    # The separating planes bracket exactly one interval for every point
    # in the sweep. Within that interval the plane equation is quadratic
    # with opposite endpoint signs, hence has exactly one interior root.
    hits = np.flatnonzero((signed[:-1] > 0) & (signed[1:] < 0))
    if len(hits) != 1:
      return None
    ####
    i = int(hits[0])
    def plane(t: float) -> float:
      delta = (1-t)*offsets[i] + t*offsets[i+1]
      normal = (1-t)*tangents[i] + t*tangents[i+1]
      return float(np.einsum('i,i->', delta, normal))
    ####

    t = brentq(plane, 0., 1., xtol=ulp(0.))
    if np.linalg.norm((1-t)*offsets[i] + t*offsets[i+1]) > (1-t)*radii[i] + t*radii[i+1] + tol:
      return None
    ####
    return self.zones[i+1] if plane(.5) >= -tol else self.zones[i]
  ####
####


def build_washed_partition(result: CurvedPlumeResult, *, case_id: str, frame_id: str) -> WashedPartition:
  """Retain every solved station including any shortened final event interval."""
  if result.termination == CurvedPlumeTermination.NUMERICAL_FAILURE or len(result.stations) < 2:
    raise ValueError('Washed regions require a successful solve with at least two stations')
  ####
  arcs = result.arc_lengths_m
  edges = np.r_[arcs[0], (arcs[:-1] + arcs[1:])/2, arcs[-1]]
  zones = tuple(
    WashedRegion(
      zone_id=f'station-{i:04d}', arc_length_m=s.arc_length_m, s_min_m=edges[i], s_max_m=edges[i+1],
      position_m=tuple(s.position_m), radius_m=s.radius_m, velocity_mps=tuple(s.velocity_mps),
      static_temperature_K=s.temperature_K, static_pressure_Pa=s.pressure_Pa, density_kgpm3=s.density_kgpm3,
      specific_heat_JpkgK=s.specific_heat_JpkgK, gas_constant_JpkgK=s.gas_constant_JpkgK,
      mach=_mach(s.speed_mps, s.specific_heat_JpkgK, s.gas_constant_JpkgK, s.temperature_K),
      mass_flow_kgps=s.mass_flow_kgps, exhaust_mass_fraction=s.exhaust_mass_fraction,
      ambient_velocity_mps=tuple(s.ambient_velocity_mps), ambient_density_kgpm3=s.ambient_density_kgpm3,
      entrainment_kgpspm=s.entrainment_kgpspm, slenderness_ratio=s.slenderness_ratio,
    ) for i, s in enumerate(result.stations)
  )
  return WashedPartition(
    case_id=case_id, output_frame_id=frame_id, termination=result.termination.name,
    source_definition_digest_sha256=CurvedIntegralVisualDefinition(frame_id, result).digest, zones=zones,
  )
####


class _Stream(_FiniteModel):
  velocity_mps: Vector3
  temperature_K: float = Field(gt=0)
  specific_heat_JpkgK: float = Field(gt=0)
  gas_constant_JpkgK: float = Field(gt=0)

  @model_validator(mode='after')
  def validate_heat(self) -> _Stream:
    if self.specific_heat_JpkgK <= self.gas_constant_JpkgK:
      raise ValueError('Specific heat must exceed the gas constant')
    ####
    return self
  ####
####


class _Source(_Stream):
  position_m: Vector3
  mass_flow_kgps: float = Field(gt=0)
  static_pressure_Pa: float = Field(gt=0)
  exhaust_mass_fraction: float = Field(ge=0, le=1)
####


class _Ambient(_Stream):
  pressure_Pa: float = Field(gt=0)
####


class WashedCase(_FiniteModel):
  """Steady uniform ambient and prescribed entrainment for the CLI example."""

  case_id: str = Field(min_length=1)
  frame_id: str = Field(min_length=1)
  source: _Source
  ambient: _Ambient
  entrainment_kgpspm: float = Field(ge=0)
  max_arc_length_m: float = Field(gt=0)
  number_of_stations: int = Field(ge=2, strict=True)
  max_step_m: float = Field(gt=0)
  relative_tolerance: float = Field(default=1e-8, gt=0)
  absolute_tolerance: float = Field(default=1e-10, gt=0)

  def solve(self) -> WashedPartition:
    result = solveCurvedPlume(
      source=CurvedPlumeSource(**self.source.model_dump()),
      ambient_field=UniformAmbientField(AmbientState.fromIdealGas(**self.ambient.model_dump())),
      entrainment_model=ConstantEntrainment(self.entrainment_kgpspm),
      options=CurvedPlumeOptions(
        max_arc_length_m=self.max_arc_length_m, number_of_stations=self.number_of_stations,
        max_step_m=self.max_step_m, relative_tolerance=self.relative_tolerance, absolute_tolerance=self.absolute_tolerance,
      ),
    )
    return build_washed_partition(result, case_id=self.case_id, frame_id=self.frame_id)
  ####
####


def load_washed_partition(config: Path) -> WashedPartition:
  """Solve the pressure-matched input and construct its display regions."""
  return WashedCase.model_validate_json(config.read_bytes()).solve()
####
