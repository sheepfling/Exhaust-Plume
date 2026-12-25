"""Renderer-neutral views for typed spatial capability payloads."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any, Literal

from exhaust_plume.contracts.capability import CapabilityId
from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.contracts.descriptor import (
  PlumeMorphology,
  ProviderApplicability,
  ProviderFidelity,
)
from exhaust_plume.contracts.provenance import PlumeProvenance
from exhaust_plume.contracts.snapshot import PlumeSnapshot
from exhaust_plume.contracts.spatial import (
  AxisymmetricZone,
  AxisymmetricZoneField,
  ProjectedAreaCapability,
  SpatialSupport,
)
from exhaust_plume.contracts.termination import TerminationReport
from exhaust_plume.geometry.contracts import GeometryStatus

AXISYMMETRIC_ZONE_FIELD_VISUALIZATION_SCHEMA = 'plume.visual.axisymmetric-zone-field@1'
SPATIAL_SUPPORT_VISUALIZATION_SCHEMA = 'plume.visual.spatial-support@1'
PROJECTED_AREA_VISUALIZATION_SCHEMA = 'plume.visual.projected-area@1'

Vector2 = tuple[float, float]


@dataclass(frozen=True, slots=True)
class SpatialCapabilitySource:
  """Snapshot and payload identity shared by typed spatial-capability views."""

  capability_id: str
  major_version: int
  provider_id: str
  provider_version: str
  snapshot_id: str
  content_sha256: str
  provenance: PlumeProvenance
  morphology: PlumeMorphology
  fidelity: ProviderFidelity
  applicability: ProviderApplicability
  termination: TerminationReport | None

  def __post_init__(self) -> None:
    for name in ('capability_id', 'provider_id', 'provider_version', 'snapshot_id'):
      if not getattr(self, name):
        raise ValueError(f'{name} must not be empty')
      ####
    ####
    if self.major_version < 1:
      raise ValueError('major_version must be positive')
    ####
    if (
      len(self.content_sha256) != 64
      or any(character not in '0123456789abcdef' for character in self.content_sha256)
    ):
      raise ValueError('content_sha256 must be a lowercase SHA-256 digest')
    ####
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'capability_id': self.capability_id,
      'major_version': self.major_version,
      'provider_id': self.provider_id,
      'provider_version': self.provider_version,
      'snapshot_id': self.snapshot_id,
      'content_sha256': self.content_sha256,
      'provenance': {
        'provider_id': self.provenance.provider_id,
        'provider_version': self.provenance.provider_version,
        'source_references': list(self.provenance.source_references),
        'calibration_id': self.provenance.calibration_id,
        'metadata': dict(self.provenance.metadata),
      },
      'morphology': self.morphology.value,
      'fidelity': {
        'geometry_model': self.fidelity.geometry_model,
        'spatial_dimensionality': self.fidelity.spatial_dimensionality,
        'temporal_model': self.fidelity.temporal_model,
        'flow_model': self.fidelity.flow_model,
        'mixing_model': self.fidelity.mixing_model,
        'thermochemistry_model': self.fidelity.thermochemistry_model,
        'radiation_model': self.fidelity.radiation_model,
        'environmental_coupling': self.fidelity.environmental_coupling,
        'validation_level': self.fidelity.validation_level,
      },
      'applicability': {
        'summary': self.applicability.summary,
        'bounds': {name: list(bounds) for name, bounds in self.applicability.bounds.items()},
        'supported_species': list(self.applicability.supported_species),
      },
      'termination': None if self.termination is None else {
        'reason': self.termination.reason.value,
        'is_physical': self.termination.is_physical,
        'message': self.termination.message,
        'diagnostics': dict(self.termination.diagnostics),
      },
    }
  ####
####


AxisymmetricZoneFieldSource = SpatialCapabilitySource


@dataclass(frozen=True, slots=True)
class AxisymmetricZoneView:
  """One source zone with exact stored x-r vertices and region identity."""

  zone_id: str
  polygon_xr_m: tuple[Vector2, ...]
  static_pressure_Pa: float
  static_temperature_K: float
  density_kgpm3: float
  mach: float
  phase: str
  cell_index: int
  geometry_status: GeometryStatus

  def __post_init__(self) -> None:
    if not self.zone_id or not self.phase:
      raise ValueError('zone_id and phase must not be empty')
    ####
    polygon = tuple(
      (float(point[0]), float(point[1]))
      for point in self.polygon_xr_m
    )
    if len(polygon) < 3 or any(not isfinite(value) for point in polygon for value in point):
      raise ValueError('polygon_xr_m must contain at least three finite points')
    ####
    if any(not isfinite(value) for value in (
      self.static_pressure_Pa,
      self.static_temperature_K,
      self.density_kgpm3,
      self.mach,
    )):
      raise ValueError('zone scalar values must be finite')
    ####
    if (
      self.static_pressure_Pa <= 0.0
      or self.static_temperature_K <= 0.0
      or self.density_kgpm3 <= 0.0
      or self.mach < 0.0
      or self.cell_index < 0
    ):
      raise ValueError('zone scalar values and cell_index are outside their valid ranges')
    ####
    object.__setattr__(self, 'polygon_xr_m', polygon)
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'zone_id': self.zone_id,
      'polygon_xr_m': [list(point) for point in self.polygon_xr_m],
      'static_pressure_Pa': self.static_pressure_Pa,
      'static_temperature_K': self.static_temperature_K,
      'density_kgpm3': self.density_kgpm3,
      'mach': self.mach,
      'phase': self.phase,
      'cell_index': self.cell_index,
      'geometry_status': self.geometry_status.value,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class AxisymmetricZoneScalarChannel:
  """A typed per-zone scalar series with explicit units and alignment."""

  channel_id: str
  semantic: str
  unit: str
  values: tuple[float, ...]

  def __post_init__(self) -> None:
    if not self.channel_id or not self.semantic or not self.unit:
      raise ValueError('scalar channel ID, semantic, and unit must not be empty')
    ####
    values = tuple(float(value) for value in self.values)
    if any(not isfinite(value) for value in values):
      raise ValueError('scalar channel values must be finite')
    ####
    object.__setattr__(self, 'values', values)
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'channel_id': self.channel_id,
      'semantic': self.semantic,
      'unit': self.unit,
      'values': list(self.values),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class AxisymmetricZoneFieldVisualization:
  """Exact meridional field view; it does not revolve zones into 3-D."""

  source: SpatialCapabilitySource
  axis_definition: str
  zones: tuple[AxisymmetricZoneView, ...]
  scalar_channels: tuple[AxisymmetricZoneScalarChannel, ...]
  schema: str = AXISYMMETRIC_ZONE_FIELD_VISUALIZATION_SCHEMA

  def __post_init__(self) -> None:
    if self.schema != AXISYMMETRIC_ZONE_FIELD_VISUALIZATION_SCHEMA:
      raise ValueError(f'unsupported visualization schema: {self.schema!r}')
    ####
    if not self.axis_definition:
      raise ValueError('axis_definition must not be empty')
    ####
    zones = tuple(self.zones)
    channels = tuple(self.scalar_channels)
    required_channels = {'static_pressure', 'static_temperature', 'density', 'mach'}
    if len({zone.zone_id for zone in zones}) != len(zones):
      raise ValueError('zone IDs must be unique')
    ####
    if len({channel.channel_id for channel in channels}) != len(channels):
      raise ValueError('scalar channel IDs must be unique')
    ####
    if {channel.channel_id for channel in channels} != required_channels:
      raise ValueError('axisymmetric zone view requires pressure, temperature, density, and Mach channels')
    ####
    if any(len(channel.values) != len(zones) for channel in channels):
      raise ValueError('scalar channel values must align with zones')
    ####
    object.__setattr__(self, 'zones', zones)
    object.__setattr__(self, 'scalar_channels', channels)
  ####

  @property
  def view_kind(self) -> str:
    return 'axisymmetric-meridional-xr'
  ####

  @property
  def revolution_applied(self) -> bool:
    return False
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'schema': self.schema,
      'view_kind': self.view_kind,
      'geometry_interpretation': 'exact stored x-r zone polygons',
      'revolution_applied': False,
      'axis_definition': self.axis_definition,
      'source': self.source.model_dump(),
      'zones': [zone.model_dump() for zone in self.zones],
      'scalar_channels': [channel.model_dump() for channel in self.scalar_channels],
    }
  ####
####


@dataclass(frozen=True, slots=True)
class SpatialSupportProjection:
  """One exact two-axis projection of the provider-declared support AABB."""

  plane_id: Literal['xy', 'xz', 'yz']
  minimum_m: tuple[float, float]
  maximum_m: tuple[float, float]

  def __post_init__(self) -> None:
    minimum = tuple(float(value) for value in self.minimum_m)
    maximum = tuple(float(value) for value in self.maximum_m)
    if len(minimum) != 2 or len(maximum) != 2:
      raise ValueError('support projection bounds must contain two coordinates')
    ####
    if any(not isfinite(value) for value in (*minimum, *maximum)):
      raise ValueError('support projection bounds must be finite')
    ####
    if any(lower > upper for lower, upper in zip(minimum, maximum, strict=True)):
      raise ValueError('support projection minimum must not exceed maximum')
    ####
    object.__setattr__(self, 'minimum_m', minimum)
    object.__setattr__(self, 'maximum_m', maximum)
  ####

  @property
  def corners_m(self) -> tuple[Vector2, ...]:
    lower_x, lower_y = self.minimum_m
    upper_x, upper_y = self.maximum_m
    return (
      (lower_x, lower_y),
      (upper_x, lower_y),
      (upper_x, upper_y),
      (lower_x, upper_y),
    )
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'plane_id': self.plane_id,
      'minimum_m': list(self.minimum_m),
      'maximum_m': list(self.maximum_m),
      'aabb_projection_corners_m': [list(point) for point in self.corners_m],
    }
  ####
####


@dataclass(frozen=True, slots=True)
class SpatialSupportVisualization:
  """Exact provider-declared support bounds and their orthographic views."""

  source: SpatialCapabilitySource
  minimum_m: tuple[float, float, float]
  maximum_m: tuple[float, float, float]
  characteristic_extent_m: float
  support_definition: str
  is_conservative: bool
  projections: tuple[SpatialSupportProjection, ...]
  schema: str = SPATIAL_SUPPORT_VISUALIZATION_SCHEMA

  def __post_init__(self) -> None:
    if self.schema != SPATIAL_SUPPORT_VISUALIZATION_SCHEMA:
      raise ValueError(f'unsupported visualization schema: {self.schema!r}')
    ####
    minimum = tuple(float(value) for value in self.minimum_m)
    maximum = tuple(float(value) for value in self.maximum_m)
    if len(minimum) != 3 or len(maximum) != 3:
      raise ValueError('spatial support bounds must contain three coordinates')
    ####
    if any(not isfinite(value) for value in (*minimum, *maximum, self.characteristic_extent_m)):
      raise ValueError('spatial support view values must be finite')
    ####
    if any(lower > upper for lower, upper in zip(minimum, maximum, strict=True)):
      raise ValueError('spatial support minimum must not exceed maximum')
    ####
    if self.characteristic_extent_m <= 0.0 or not self.support_definition:
      raise ValueError('support extent must be positive and definition must not be empty')
    ####
    projections = tuple(self.projections)
    if tuple(item.plane_id for item in projections) != ('xy', 'xz', 'yz'):
      raise ValueError('spatial support view requires xy, xz, and yz projections in order')
    ####
    expected_bounds = (
      ((minimum[0], minimum[1]), (maximum[0], maximum[1])),
      ((minimum[0], minimum[2]), (maximum[0], maximum[2])),
      ((minimum[1], minimum[2]), (maximum[1], maximum[2])),
    )
    if any(
      (projection.minimum_m, projection.maximum_m) != bounds
      for projection, bounds in zip(projections, expected_bounds, strict=True)
    ):
      raise ValueError('orthographic projections must be derived exactly from the support AABB')
    ####
    object.__setattr__(self, 'minimum_m', minimum)
    object.__setattr__(self, 'maximum_m', maximum)
    object.__setattr__(self, 'projections', projections)
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'schema': self.schema,
      'view_kind': 'spatial-support-orthographic-aabb',
      'geometry_interpretation': 'provider-declared axis-aligned support bounds only; not a plume surface',
      'source': self.source.model_dump(),
      'minimum_m': list(self.minimum_m),
      'maximum_m': list(self.maximum_m),
      'characteristic_extent_m': self.characteristic_extent_m,
      'support_definition': self.support_definition,
      'is_conservative': self.is_conservative,
      'conservatism_interpretation': 'provider-declared; not independently validated by this view',
      'projections': [projection.model_dump() for projection in self.projections],
    }
  ####
####


@dataclass(frozen=True, slots=True)
class ProjectedAreaVisualization:
  """Source-bound numeric view of declared projected area metadata."""

  source: SpatialCapabilitySource
  reference_area_m2: float
  closed_zone_count: int
  schema: str = PROJECTED_AREA_VISUALIZATION_SCHEMA

  def __post_init__(self) -> None:
    if self.schema != PROJECTED_AREA_VISUALIZATION_SCHEMA:
      raise ValueError(f'unsupported visualization schema: {self.schema!r}')
    ####
    if not isfinite(self.reference_area_m2) or self.reference_area_m2 <= 0.0:
      raise ValueError('reference_area_m2 must be positive and finite')
    ####
    if (
      isinstance(self.closed_zone_count, bool)
      or not isinstance(self.closed_zone_count, int)
      or self.closed_zone_count < 0
    ):
      raise ValueError('closed_zone_count must be a nonnegative integer')
    ####
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'schema': self.schema,
      'view_kind': 'projected-area-summary',
      'geometry_interpretation': 'numeric provider result; no plume shape is inferred',
      'source': self.source.model_dump(),
      'reference_area_m2': self.reference_area_m2,
      'closed_zone_count': self.closed_zone_count,
    }
  ####
####


def _field_payload(field: AxisymmetricZoneField) -> dict[str, Any]:
  return {
    'capability_id': field.capability_id.value,
    'major_version': field.major_version,
    'axis_definition': field.axis_definition,
    'zones': [{
      'zone_id': zone.zone_id,
      'polygon_xr_m': [list(point) for point in zone.polygon_xr_m.tolist()],
      'static_pressure_Pa': zone.static_pressure_Pa,
      'static_temperature_K': zone.static_temperature_K,
      'density_kgpm3': zone.density_kgpm3,
      'mach': zone.mach,
      'phase': zone.phase,
      'cell_index': zone.cell_index,
      'geometry_status': zone.geometry_status.value,
    } for zone in field.zones],
  }
####


def _snapshot_source(
  snapshot: PlumeSnapshot,
  *,
  capability_id: CapabilityId,
  major_version: int,
  payload: dict[str, Any],
) -> SpatialCapabilitySource:
  return SpatialCapabilitySource(
    capability_id=capability_id.value,
    major_version=major_version,
    provider_id=snapshot.descriptor.provider_id,
    provider_version=snapshot.descriptor.provider_version,
    snapshot_id=snapshot.snapshot_id,
    content_sha256=canonical_digest(payload),
    provenance=snapshot.provenance,
    morphology=snapshot.descriptor.morphology,
    fidelity=snapshot.descriptor.fidelity,
    applicability=snapshot.descriptor.applicability,
    termination=snapshot.termination,
  )
####


def visualize_axisymmetric_zone_field(snapshot: PlumeSnapshot) -> AxisymmetricZoneFieldVisualization:
  """Adapt a provider snapshot's typed zone field without changing its geometry.

  The returned polygons are the exact stored x-r meridional zones. This view
  does not infer a 3-D revolution, continuous field, radiance, or detector
  product. Snapshot identity, provider fidelity, applicability, provenance,
  and termination remain attached to the view.
  """

  field = snapshot.get_capability(CapabilityId.AXISYMMETRIC_ZONE_FIELD, 1)
  if not isinstance(field, AxisymmetricZoneField):
    raise TypeError('axisymmetric-zone-field capability must be AxisymmetricZoneField')
  ####
  if any(not isinstance(zone, AxisymmetricZone) for zone in field.zones):
    raise TypeError('axisymmetric-zone-field zones must be AxisymmetricZone instances')
  ####
  source = _snapshot_source(
    snapshot,
    capability_id=field.capability_id,
    major_version=field.major_version,
    payload=_field_payload(field),
  )
  zones = tuple(
    AxisymmetricZoneView(
      zone_id=zone.zone_id,
      polygon_xr_m=tuple((float(point[0]), float(point[1])) for point in zone.polygon_xr_m),
      static_pressure_Pa=zone.static_pressure_Pa,
      static_temperature_K=zone.static_temperature_K,
      density_kgpm3=zone.density_kgpm3,
      mach=zone.mach,
      phase=zone.phase,
      cell_index=zone.cell_index,
      geometry_status=zone.geometry_status,
    )
    for zone in field.zones
  )
  channel_specs = (
    ('static_pressure', 'zone static pressure', 'Pa'),
    ('static_temperature', 'zone static temperature', 'K'),
    ('density', 'zone static density', 'kg m^-3'),
    ('mach', 'zone Mach number', '1'),
  )
  values = {
    'static_pressure': tuple(zone.static_pressure_Pa for zone in zones),
    'static_temperature': tuple(zone.static_temperature_K for zone in zones),
    'density': tuple(zone.density_kgpm3 for zone in zones),
    'mach': tuple(zone.mach for zone in zones),
  }
  channels = tuple(
    AxisymmetricZoneScalarChannel(
      channel_id=channel_id,
      semantic=semantic,
      unit=unit,
      values=values[channel_id],
    )
    for channel_id, semantic, unit in channel_specs
  )
  return AxisymmetricZoneFieldVisualization(
    source=source,
    axis_definition=field.axis_definition,
    zones=zones,
    scalar_channels=channels,
  )
####


def visualize_spatial_support(snapshot: PlumeSnapshot) -> SpatialSupportVisualization:
  """Adapt the declared support AABB into exact XY, XZ, and YZ projections."""

  support = snapshot.get_capability(CapabilityId.SPATIAL_SUPPORT, 1)
  if not isinstance(support, SpatialSupport):
    raise TypeError('spatial-support capability must be SpatialSupport')
  ####
  minimum = support.plume_frame_aabb_min_m
  maximum = support.plume_frame_aabb_max_m
  payload = {
    'capability_id': support.capability_id.value,
    'major_version': support.major_version,
    'plume_frame_aabb_min_m': list(minimum),
    'plume_frame_aabb_max_m': list(maximum),
    'characteristic_extent_m': support.characteristic_extent_m,
    'support_definition': support.support_definition,
    'is_conservative': support.is_conservative,
  }
  source = _snapshot_source(
    snapshot,
    capability_id=support.capability_id,
    major_version=support.major_version,
    payload=payload,
  )
  projection_specs: tuple[tuple[Literal['xy', 'xz', 'yz'], int, int], ...] = (
    ('xy', 0, 1),
    ('xz', 0, 2),
    ('yz', 1, 2),
  )
  projections = tuple(
    SpatialSupportProjection(
      plane_id=plane_id,
      minimum_m=(minimum[first], minimum[second]),
      maximum_m=(maximum[first], maximum[second]),
    )
    for plane_id, first, second in projection_specs
  )
  return SpatialSupportVisualization(
    source=source,
    minimum_m=minimum,
    maximum_m=maximum,
    characteristic_extent_m=support.characteristic_extent_m,
    support_definition=support.support_definition,
    is_conservative=support.is_conservative,
    projections=projections,
  )
####


def visualize_projected_area(snapshot: PlumeSnapshot) -> ProjectedAreaVisualization:
  """Adapt the provider's area/count metadata without inferring geometry."""

  area = snapshot.get_capability(CapabilityId.PROJECTED_AREA, 1)
  if not isinstance(area, ProjectedAreaCapability):
    raise TypeError('projected-area capability must be ProjectedAreaCapability')
  ####
  payload = {
    'capability_id': area.capability_id.value,
    'major_version': area.major_version,
    'reference_area_m2': area.reference_area_m2,
    'closed_zone_count': area.closed_zone_count,
  }
  return ProjectedAreaVisualization(
    source=_snapshot_source(
      snapshot,
      capability_id=area.capability_id,
      major_version=area.major_version,
      payload=payload,
    ),
    reference_area_m2=area.reference_area_m2,
    closed_zone_count=area.closed_zone_count,
  )
####


__all__ = (
  'AXISYMMETRIC_ZONE_FIELD_VISUALIZATION_SCHEMA',
  'PROJECTED_AREA_VISUALIZATION_SCHEMA',
  'SPATIAL_SUPPORT_VISUALIZATION_SCHEMA',
  'AxisymmetricZoneFieldSource',
  'AxisymmetricZoneFieldVisualization',
  'AxisymmetricZoneScalarChannel',
  'AxisymmetricZoneView',
  'ProjectedAreaVisualization',
  'SpatialCapabilitySource',
  'SpatialSupportProjection',
  'SpatialSupportVisualization',
  'visualize_projected_area',
  'visualize_axisymmetric_zone_field',
  'visualize_spatial_support',
)
