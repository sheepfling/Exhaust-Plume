"""Standardized visualization adapters for the five plume-model lanes.

The public visualization product remains the renderer-neutral
``plume.visual.sectioned-tube@1`` result. This module adapts each model lane
to that geometry contract and binds the richer retained data through the
supporting ``plume.visual.model-lane@1`` result. Claim metadata stays beside
the display geometry so a renderer cannot present a lower-fidelity envelope
as a higher-fidelity solution.

The bundle is an evaluation adapter, not a new solver or physical claim. In
particular, the planar MOC lane keeps its 2-D field polygons and boundary paths
in addition to its optional sectioned-tube display envelope.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from math import atan2, cos, isfinite, log, pi, sin, sqrt
import re
from typing import Any, Literal, TypeAlias, cast

import numpy as np

from exhaust_plume.api.v1 import (
  ApplicabilityStatus,
  ConsistencyLevel,
  Derivation,
  GeometryClaim,
  ProviderConfigurationError,
  RadiationClaim,
  SnapshotMetadata,
  TimeModel,
  VisualSection,
  VisualSectionedTubeRequest,
  VisualSectionedTubeResult,
  canonical_digest,
)
from exhaust_plume.contracts.capability import MODEL_LANE_VISUALIZATION_CAPABILITY
from exhaust_plume.contracts.common_v1 import ApplicabilityReport, ResultMetadata
from exhaust_plume.contracts.model_lane_visualization_v1 import (
  ModelLaneField,
  ModelLaneFieldChannel,
  ModelLanePath,
  ModelLaneSectionChannel,
  ModelLaneVisualizationClaims,
  ModelLaneVisualizationRequest,
  ModelLaneVisualizationResult,
  ModelVisualizationLaneId,
)
from exhaust_plume.models.integral.straight import IntegralStraightResult
from exhaust_plume.models.moc.euler_thermodynamics import (
  dimensionalize_characteristic_state,
)
from exhaust_plume.models.moc.fan import MocExpansionFanResult
from exhaust_plume.models.plume.curved_plume_closures import CurvedPlumeResult
from exhaust_plume.models.plume.curved_plume_geometry import calculateRotationMinimizingFrames
from exhaust_plume.models.shock_cells.contracts import (
  AnalyticalFirstCellSolution,
  ShockCellSolveResult,
)
from exhaust_plume.models.shock_train.contracts import ShockTrainResult
from exhaust_plume.providers.prescribed_visual import (
  PrescribedVisualConfiguration,
  PrescribedVisualDefinition,
  _evaluate_prescribed_definition,
)

__all__ = (
  'MODEL_VISUALIZATION_SCHEMA',
  'MODEL_VISUALIZATION_LANES',
  'ModelVisualizationClaims',
  'ModelVisualizationLane',
  'ModelVisualChannel',
  'ModelVisualField',
  'ModelVisualPath',
  'StandardizedModelVisualization',
  'evaluate_standardized_model_visualization',
  'bind_model_lane_visualization_result',
  'evaluate_model_lane_visualization',
  'standardize_model_lane_visualization_result',
  'standardize_moc_expansion_fan_visualization',
  'standardize_all_model_visualizations',
  'standardize_model_result',
  'standardize_model_visualization',
)


MODEL_VISUALIZATION_SCHEMA = 'plume.visual.model-lane@1'


class ModelVisualizationLane(str, Enum):
  """The five computational model lanes exposed by the evaluation tool."""

  BASIC_SHOCK_CELL = 'shock-cell-basic-v1'
  REDUCED_ORDER_SHOCK_TRAIN = 'shock-cell-reduced-order-v1'
  STRAIGHT_INTEGRAL = 'straight-integral-v1'
  CURVED_INTEGRAL = 'washed-integral-v1'
  PLANAR_MOC = 'planar-moc-primitives-v1'
####


MODEL_VISUALIZATION_LANES = (
  ModelVisualizationLane.BASIC_SHOCK_CELL,
  ModelVisualizationLane.REDUCED_ORDER_SHOCK_TRAIN,
  ModelVisualizationLane.STRAIGHT_INTEGRAL,
  ModelVisualizationLane.CURVED_INTEGRAL,
  ModelVisualizationLane.PLANAR_MOC,
)

Vector2: TypeAlias = tuple[float, float]
Vector3: TypeAlias = tuple[float, float, float]
Scalar: TypeAlias = float | None
DiagnosticValue: TypeAlias = bool | float | int | str | None

_CHANNEL_NAME = re.compile(r'^[a-z0-9][a-z0-9_-]*$')
_AXIAL_SECTION_QUATERNION = (0.5, 0.5, 0.5, 0.5)
_NEAR_SONIC_MACH_HALF_WIDTH = 0.05


def _finite(name: str, value: object) -> float:
  if isinstance(value, bool):
    raise ValueError(f'{name} must not be a boolean')
  ####
  try:
    numeric = float(cast(Any, value))
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must be numeric') from error
  ####
  if not isfinite(numeric):
    raise ValueError(f'{name} must be finite')
  ####
  return numeric
####


def _uncertainties(
  name: str,
  values: Sequence[float | None] | None,
  expected_length: int,
) -> tuple[float | None, ...] | None:
  """Normalize optional source-declared absolute uncertainties.

  ``None`` is retained for an unavailable sample.  The visualization layer
  does not assign a confidence interpretation; callers must provide that
  meaning in the channel or field semantic metadata.
  """

  if values is None:
    return None
  ####
  normalized = tuple(
    None if value is None else _finite(f'{name} uncertainty', value)
    for value in values
  )
  if len(normalized) != expected_length:
    raise ValueError(f'{name} uncertainties must match the sample count')
  ####
  if any(value is not None and value < 0.0 for value in normalized):
    raise ValueError(f'{name} uncertainties must be nonnegative')
  ####
  return normalized
####


def _vector2(name: str, value: Sequence[float]) -> Vector2:
  if len(value) != 2:
    raise ValueError(f'{name} must contain two coordinates')
  ####
  return (_finite(f'{name}[0]', value[0]), _finite(f'{name}[1]', value[1]))
####


def _vector3(name: str, value: Sequence[float]) -> Vector3:
  if len(value) != 3:
    raise ValueError(f'{name} must contain three coordinates')
  ####
  return (
    _finite(f'{name}[0]', value[0]),
    _finite(f'{name}[1]', value[1]),
    _finite(f'{name}[2]', value[2]),
  )
####


def _status_value(result: object) -> str:
  status = getattr(result, 'status', None)
  if status is not None:
    value = getattr(status, 'value', status)
    return str(value)
  ####
  termination = getattr(result, 'termination_reason', None)
  if termination is not None:
    value = getattr(termination, 'value', termination)
    return str(value)
  ####
  return 'available'
####


def _coerce_lane(value: ModelVisualizationLane | str) -> ModelVisualizationLane:
  if isinstance(value, ModelVisualizationLane):
    return value
  ####
  try:
    return ModelVisualizationLane(str(value))
  except ValueError as error:
    raise ValueError(f'unknown model visualization lane: {value!r}') from error
  ####
####


def _normalized(values: Sequence[float], *, zero_value: float = 0.0) -> tuple[float, ...]:
  finite_values = tuple(_finite('normalized value', value) for value in values)
  maximum = max(finite_values, default=0.0)
  if maximum <= 0.0:
    return tuple(zero_value for _ in finite_values)
  ####
  return tuple(min(1.0, max(0.0, value / maximum)) for value in finite_values)
####


def _sample_indices(total_count: int, maximum_count: int) -> tuple[int, ...]:
  if total_count < 2:
    raise ValueError('a visualization sequence requires at least two samples')
  ####
  if (
    isinstance(maximum_count, bool)
    or not isinstance(maximum_count, int)
    or maximum_count < 2
  ):
    raise ValueError('section_count must be an integer at least two')
  ####
  if total_count <= maximum_count:
    return tuple(range(total_count))
  ####
  return tuple(
    int(round(index * (total_count - 1) / (maximum_count - 1)))
    for index in range(maximum_count)
  )
####


def _clip_sequence(
  axis: Sequence[float],
  *,
  maximum_extent_m: float | None,
) -> tuple[int, ...]:
  values = tuple(_finite('axis value', value) for value in axis)
  if len(values) < 2:
    raise ValueError('a visualization sequence requires at least two samples')
  ####
  if maximum_extent_m is None:
    return tuple(range(len(values)))
  ####
  extent = _finite('maximum_axial_extent_m', maximum_extent_m)
  if extent <= 0.0:
    raise ValueError('maximum_axial_extent_m must be positive')
  ####
  limit = values[0] + extent
  indices = tuple(index for index, value in enumerate(values) if value <= limit + 1.0e-12)
  if len(indices) < 2:
    raise ValueError('maximum_axial_extent_m leaves fewer than two visualization samples')
  ####
  return indices
####


def _quaternion_from_frames(
  normal: Sequence[float],
  binormal: Sequence[float],
  tangent: Sequence[float],
) -> tuple[float, float, float, float]:
  """Return a unit quaternion whose local x/y/z axes map to the frame."""

  # The frame vectors are the columns of the output rotation matrix.
  matrix = np.asarray((normal, binormal, tangent), dtype=float).T
  trace = float(np.trace(matrix))
  if trace > 0.0:
    scale = 2.0 * sqrt(trace + 1.0)
    quaternion = (
      (matrix[2, 1] - matrix[1, 2]) / scale,
      (matrix[0, 2] - matrix[2, 0]) / scale,
      (matrix[1, 0] - matrix[0, 1]) / scale,
      0.25 * scale,
    )
  else:
    diagonal = np.diag(matrix)
    largest = int(np.argmax(diagonal))
    if largest == 0:
      scale = 2.0 * sqrt(max(1.0e-30, 1.0 + matrix[0, 0] - matrix[1, 1] - matrix[2, 2]))
      quaternion = (
        0.25 * scale,
        (matrix[0, 1] + matrix[1, 0]) / scale,
        (matrix[0, 2] + matrix[2, 0]) / scale,
        (matrix[2, 1] - matrix[1, 2]) / scale,
      )
    elif largest == 1:
      scale = 2.0 * sqrt(max(1.0e-30, 1.0 + matrix[1, 1] - matrix[0, 0] - matrix[2, 2]))
      quaternion = (
        (matrix[0, 1] + matrix[1, 0]) / scale,
        0.25 * scale,
        (matrix[1, 2] + matrix[2, 1]) / scale,
        (matrix[0, 2] - matrix[2, 0]) / scale,
      )
    else:
      scale = 2.0 * sqrt(max(1.0e-30, 1.0 + matrix[2, 2] - matrix[0, 0] - matrix[1, 1]))
      quaternion = (
        (matrix[0, 2] + matrix[2, 0]) / scale,
        (matrix[1, 2] + matrix[2, 1]) / scale,
        0.25 * scale,
        (matrix[1, 0] - matrix[0, 1]) / scale,
      )
    ####
  ####
  norm = sqrt(sum(component * component for component in quaternion))
  if not isfinite(norm) or norm <= 0.0:
    raise ValueError('visual frame produced an invalid quaternion')
  ####
  normalized = tuple(component / norm for component in quaternion)
  return normalized  # type: ignore[return-value]
####


@dataclass(frozen=True, slots=True)
class ModelVisualizationClaims:
  """Fidelity and promotion metadata displayed with one model lane."""

  model_fidelity: str
  validation_level: str
  geometry_claim: GeometryClaim
  production_claim_allowed: bool
  claim_notes: tuple[str, ...] = ()

  def __post_init__(self) -> None:
    if not self.model_fidelity or not self.validation_level:
      raise ValueError('model_fidelity and validation_level must not be empty')
    ####
    if not isinstance(self.geometry_claim, GeometryClaim):
      raise TypeError('geometry_claim must be a GeometryClaim')
    ####
    if not isinstance(self.production_claim_allowed, bool):
      raise TypeError('production_claim_allowed must be a bool')
    ####
    if self.production_claim_allowed and self.validation_level != 'VALIDATED':
      raise ValueError(
        'production claims require the explicit VALIDATED level; local or exploratory evidence is insufficient'
      )
    ####
    if self.production_claim_allowed and self.geometry_claim is not GeometryClaim.VALIDATED:
      raise ValueError(
        'production geometry claims require geometry_claim=VALIDATED; '
        'approximate or illustrative geometry is insufficient'
      )
    ####
    object.__setattr__(self, 'claim_notes', tuple(str(note) for note in self.claim_notes))
  ####

  def model_dump(self) -> dict[str, object]:
    return {
      'model_fidelity': self.model_fidelity,
      'validation_level': self.validation_level,
      'geometry_claim': self.geometry_claim.value,
      'production_claim_allowed': self.production_claim_allowed,
      'claim_notes': list(self.claim_notes),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class ModelVisualChannel:
  """A unit-bearing scalar trace aligned with section stations.

  ``uncertainties`` are optional source-declared absolute quantities in the
  same unit as ``values``.  They are display metadata only; the renderer does
  not infer confidence level, covariance, or validation status.
  """

  channel_id: str
  semantic: str
  unit: str
  values: tuple[float, ...]
  association: Literal['section'] = 'section'
  uncertainties: tuple[float | None, ...] | None = None

  def __post_init__(self) -> None:
    if not _CHANNEL_NAME.fullmatch(self.channel_id):
      raise ValueError(f'invalid model visualization channel: {self.channel_id!r}')
    ####
    if not self.semantic or not self.unit:
      raise ValueError('model visualization channel semantic and unit are required')
    ####
    if self.association != 'section':
      raise ValueError('model visualization channels must be section-associated')
    ####
    values = tuple(_finite(f'{self.channel_id} value', value) for value in self.values)
    if len(values) < 2:
      raise ValueError('model visualization channels require at least two samples')
    ####
    uncertainties = _uncertainties(
      self.channel_id,
      self.uncertainties,
      len(values),
    )
    object.__setattr__(self, 'values', values)
    object.__setattr__(self, 'uncertainties', uncertainties)
  ####

  def model_dump(self) -> dict[str, object]:
    return {
      'channel_id': self.channel_id,
      'semantic': self.semantic,
      'unit': self.unit,
      'association': self.association,
      'values': list(self.values),
      'uncertainties': (
        None
        if self.uncertainties is None
        else list(self.uncertainties)
      ),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class ModelVisualPath:
  """A named 3-D boundary or centerline path for overlays."""

  path_id: str
  semantic: str
  points_m: tuple[Vector3, ...]

  def __post_init__(self) -> None:
    if not self.path_id or not self.semantic:
      raise ValueError('model visualization paths require an id and semantic')
    ####
    points = tuple(_vector3('path point', point) for point in self.points_m)
    if len(points) < 2:
      raise ValueError('model visualization paths require at least two points')
    ####
    object.__setattr__(self, 'points_m', points)
  ####

  def model_dump(self) -> dict[str, object]:
    return {
      'path_id': self.path_id,
      'semantic': self.semantic,
      'points_m': [list(point) for point in self.points_m],
    }
  ####
####


@dataclass(frozen=True, slots=True)
class ModelVisualField:
  """Polygonal 2-D region data retained for field-aware views."""

  field_id: str
  semantic: str
  polygons_xr_m: tuple[tuple[Vector2, ...], ...]
  channels: Mapping[str, tuple[Scalar, ...]] = field(default_factory=dict)
  channel_units: Mapping[str, str] = field(default_factory=dict)
  channel_semantics: Mapping[str, str] = field(default_factory=dict)
  channel_uncertainties: Mapping[str, tuple[float | None, ...]] = field(default_factory=dict)
  region_types: tuple[str | None, ...] = ()
  region_labels: tuple[str | None, ...] = ()

  def __post_init__(self) -> None:
    if not self.field_id or not self.semantic:
      raise ValueError('model visualization fields require an id and semantic')
    ####
    polygons = tuple(
      tuple(_vector2('field polygon point', point) for point in polygon)
      for polygon in self.polygons_xr_m
    )
    if not polygons or any(len(polygon) < 3 for polygon in polygons):
      raise ValueError('model visualization fields require nondegenerate polygons')
    ####
    normalized_channels: dict[str, tuple[Scalar, ...]] = {}
    normalized_units: dict[str, str] = {}
    normalized_semantics: dict[str, str] = {}
    normalized_uncertainties: dict[str, tuple[float | None, ...]] = {}
    for channel_id, values in self.channels.items():
      if not _CHANNEL_NAME.fullmatch(channel_id):
        raise ValueError(f'invalid field channel: {channel_id!r}')
      ####
      normalized_values = tuple(
        None if value is None else _finite(f'{channel_id} field value', value)
        for value in values
      )
      if len(normalized_values) != len(polygons):
        raise ValueError(f'field channel {channel_id!r} must match polygon count')
      ####
      normalized_channels[channel_id] = normalized_values
      unit = str(self.channel_units.get(channel_id, '1'))
      semantic = str(self.channel_semantics.get(channel_id, channel_id))
      if not unit or not semantic:
        raise ValueError(f'field channel {channel_id!r} requires a unit and semantic')
      ####
      normalized_units[channel_id] = unit
      normalized_semantics[channel_id] = semantic
      if channel_id in self.channel_uncertainties:
        normalized = _uncertainties(
          f'{channel_id} field',
          self.channel_uncertainties[channel_id],
          len(polygons),
        )
        if normalized is not None:
          normalized_uncertainties[channel_id] = normalized
        ####
      ####
    ####
    unknown_units = set(self.channel_units) - set(normalized_channels)
    unknown_semantics = set(self.channel_semantics) - set(normalized_channels)
    unknown_uncertainties = set(self.channel_uncertainties) - set(normalized_channels)
    if unknown_units or unknown_semantics or unknown_uncertainties:
      raise ValueError('field channel metadata must describe declared channels only')
    ####
    object.__setattr__(self, 'polygons_xr_m', polygons)
    object.__setattr__(self, 'channels', normalized_channels)
    object.__setattr__(self, 'channel_units', normalized_units)
    object.__setattr__(self, 'channel_semantics', normalized_semantics)
    object.__setattr__(self, 'channel_uncertainties', normalized_uncertainties)
    for name in ('region_types', 'region_labels'):
      values = tuple(
        None if value is None else str(value)
        for value in getattr(self, name)
      )
      if values and len(values) != len(polygons):
        raise ValueError(f'{name} must match polygon count when supplied')
      ####
      if any(value == '' for value in values if value is not None):
        raise ValueError(f'{name} entries must be non-empty when supplied')
      ####
      object.__setattr__(self, name, values)
    ####
  ####

  def model_dump(self) -> dict[str, object]:
    return {
      'field_id': self.field_id,
      'semantic': self.semantic,
      'polygons_xr_m': [[list(point) for point in polygon] for polygon in self.polygons_xr_m],
      'channels': {
        channel_id: {
          'semantic': self.channel_semantics[channel_id],
          'unit': self.channel_units[channel_id],
          'values': list(values),
          'uncertainties': (
            None
            if channel_id not in self.channel_uncertainties
            else list(self.channel_uncertainties[channel_id])
          ),
        }
        for channel_id, values in self.channels.items()
      },
      'region_types': list(self.region_types),
      'region_labels': list(self.region_labels),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class StandardizedModelVisualization:
  """One lane converted to the common renderer-neutral evaluation shape."""

  lane: ModelVisualizationLane
  model_id: str
  model_version: str
  source_status: str
  applicability_status: ApplicabilityStatus
  applicability_reasons: tuple[str, ...]
  claims: ModelVisualizationClaims
  sectioned_tube: PrescribedVisualDefinition
  section_channels: tuple[ModelVisualChannel, ...]
  paths: tuple[ModelVisualPath, ...] = ()
  fields: tuple[ModelVisualField, ...] = ()
  diagnostics: Mapping[str, DiagnosticValue] = field(default_factory=dict)
  warnings: tuple[str, ...] = ()
  schema: str = MODEL_VISUALIZATION_SCHEMA

  def __post_init__(self) -> None:
    if self.schema != MODEL_VISUALIZATION_SCHEMA:
      raise ValueError(f'unsupported model visualization schema: {self.schema!r}')
    ####
    if not isinstance(self.lane, ModelVisualizationLane):
      raise TypeError('lane must be a ModelVisualizationLane')
    ####
    if not self.model_id or not self.model_version or not self.source_status:
      raise ValueError('model identity and source status are required')
    ####
    if not isinstance(self.applicability_status, ApplicabilityStatus):
      raise TypeError('applicability_status must be an ApplicabilityStatus')
    ####
    if self.applicability_status is ApplicabilityStatus.OUTSIDE and not self.applicability_reasons:
      raise ValueError('outside applicability requires reasons')
    ####
    section_count = len(self.sectioned_tube.sections)
    channels = tuple(self.section_channels)
    if len({channel.channel_id for channel in channels}) != len(channels):
      raise ValueError('section channel IDs must be unique')
    ####
    definition_channels = set(self.sectioned_tube.channels)
    if definition_channels != {channel.channel_id for channel in channels}:
      raise ValueError('section channel metadata must match the sectioned-tube channels')
    ####
    if any(len(channel.values) != section_count for channel in channels):
      raise ValueError('section channel values must match section count')
    ####
    paths = tuple(self.paths)
    fields = tuple(self.fields)
    if len({path.path_id for path in paths}) != len(paths):
      raise ValueError('model visualization path IDs must be unique')
    ####
    if len({field.field_id for field in fields}) != len(fields):
      raise ValueError('model visualization field IDs must be unique')
    ####
    diagnostics: dict[str, DiagnosticValue] = {}
    for key, value in self.diagnostics.items():
      if not key:
        raise ValueError('diagnostic keys must not be empty')
      ####
      if isinstance(value, float) and not isfinite(value):
        raise ValueError(f'diagnostic {key!r} must be finite')
      ####
      if not isinstance(value, (bool, float, int, str)) and value is not None:
        raise ValueError(f'diagnostic {key!r} must be a JSON scalar')
      ####
      diagnostics[str(key)] = value
    ####
    object.__setattr__(self, 'section_channels', channels)
    object.__setattr__(self, 'paths', paths)
    object.__setattr__(self, 'fields', fields)
    object.__setattr__(self, 'applicability_reasons', tuple(str(reason) for reason in self.applicability_reasons))
    object.__setattr__(self, 'diagnostics', diagnostics)
    object.__setattr__(self, 'warnings', tuple(str(warning) for warning in self.warnings))
  ####

  @property
  def lane_id(self) -> str:
    return self.lane.value
  ####

  @property
  def frame_id(self) -> str:
    return self.sectioned_tube.frame_id
  ####

  def model_dump(self) -> dict[str, object]:
    """Return a JSON-compatible evaluation artifact."""

    return {
      'schema': self.schema,
      'lane_id': self.lane_id,
      'model': {'id': self.model_id, 'version': self.model_version},
      'source_status': self.source_status,
      'applicability': {
        'status': self.applicability_status.value,
        'reasons': list(self.applicability_reasons),
      },
      'claims': self.claims.model_dump(),
      'sectioned_tube': {
        'frame_id': self.sectioned_tube.frame_id,
        'sections': [section.model_dump(mode='json') for section in self.sectioned_tube.sections],
        'channels': {name: list(values) for name, values in self.sectioned_tube.channels.items()},
      },
      'section_channels': [channel.model_dump() for channel in self.section_channels],
      'paths': [path.model_dump() for path in self.paths],
      'fields': [field.model_dump() for field in self.fields],
      'diagnostics': dict(self.diagnostics),
      'warnings': list(self.warnings),
    }
  ####

  def digest_sha256(self) -> str:
    """Return the deterministic identity of this complete model bundle."""

    return canonical_digest(self.model_dump())
  ####
####


def _section_channel(
  channel_id: str,
  semantic: str,
  unit: str,
  values: Sequence[float],
) -> ModelVisualChannel:
  return ModelVisualChannel(
    channel_id=channel_id,
    semantic=semantic,
    unit=unit,
    values=tuple(float(value) for value in values),
  )
####


def _definition(
  frame_id: str,
  sections: Sequence[VisualSection],
  channels: Sequence[ModelVisualChannel],
) -> PrescribedVisualDefinition:
  return PrescribedVisualDefinition(
    frame_id=frame_id,
    sections=tuple(sections),
    channels={channel.channel_id: channel.values for channel in channels},
  )
####


def _bundle(
  *,
  lane: ModelVisualizationLane,
  model_id: str,
  model_version: str,
  result: object,
  frame_id: str,
  sections: Sequence[VisualSection],
  channels: Sequence[ModelVisualChannel],
  claims: ModelVisualizationClaims,
  applicability_status: ApplicabilityStatus,
  applicability_reasons: Sequence[str],
  paths: Sequence[ModelVisualPath] = (),
  fields: Sequence[ModelVisualField] = (),
  diagnostics: Mapping[str, DiagnosticValue] | None = None,
  warnings: Sequence[str] = (),
) -> StandardizedModelVisualization:
  return StandardizedModelVisualization(
    lane=lane,
    model_id=model_id,
    model_version=model_version,
    source_status=_status_value(result),
    applicability_status=applicability_status,
    applicability_reasons=tuple(applicability_reasons),
    claims=claims,
    sectioned_tube=_definition(frame_id, sections, channels),
    section_channels=tuple(channels),
    paths=tuple(paths),
    fields=tuple(fields),
    diagnostics={} if diagnostics is None else diagnostics,
    warnings=tuple(warnings),
  )
####


def _basic_visualization(
  result: ShockCellSolveResult,
  *,
  frame_id: str,
  section_count: int,
  maximum_axial_extent_m: float | None,
) -> StandardizedModelVisualization:
  from exhaust_plume.products.workflow_visual import visual_definition_from_zone_results

  definition = visual_definition_from_zone_results(
    result.zones,
    frame_id=frame_id,
    section_count=section_count,
    maximum_axial_extent_m=maximum_axial_extent_m,
  )
  zones = tuple(result.zones)
  station_values: dict[str, list[float]] = {
    'temperature': [],
    'pressure': [],
    'density': [],
    'mach': [],
    'total_pressure': [],
  }
  radii = tuple(section.radius_major_m for section in definition.sections)
  for section in definition.sections:
    candidates = []
    for zone in zones:
      vertices = np.asarray(zone.vertices_xr_m, dtype=float)
      if vertices.ndim == 2 and vertices.shape[1] == 2:
        minimum = float(np.min(vertices[:, 0]))
        maximum = float(np.max(vertices[:, 0]))
        if minimum - 1.0e-10 <= section.center_m[0] <= maximum + 1.0e-10:
          candidates.append(zone)
        ####
      ####
    ####
    selected = max(candidates, key=lambda zone: float(np.max(zone.vertices_xr_m[:, 1]))) if candidates else zones[0]
    flow = selected.flow
    station_values['temperature'].append(float(flow.static_temperature))
    station_values['pressure'].append(float(flow.static_pressure))
    station_values['density'].append(float(flow.static_density))
    station_values['mach'].append(float(flow.mach))
    station_values['total_pressure'].append(float(flow.total_pressure))
  ####
  channels = (
    _section_channel('core_radius_fraction', 'display envelope radius normalized by the maximum zone radius', '1', _normalized(radii, zero_value=1.0)),
    _section_channel('opacity_weight', 'display occupancy weight for the modeled zone envelope', '1', tuple(1.0 for _ in radii)),
    _section_channel('shock_weight', 'basic-solver zone occupancy; not a radiance or shock-strength field', '1', tuple(1.0 for _ in radii)),
    _section_channel('temperature', 'zone static temperature', 'K', station_values['temperature']),
    _section_channel('pressure', 'zone static pressure', 'Pa', station_values['pressure']),
    _section_channel('density', 'zone static density', 'kg m^-3', station_values['density']),
    _section_channel('mach', 'zone Mach number', '1', station_values['mach']),
    _section_channel('total_pressure', 'zone total pressure', 'Pa', station_values['total_pressure']),
  )
  fields = (
    _field_from_zones(
      'basic-shock-cell-zones',
      'finite axisymmetric zones from the basic shock-cell solver',
      zones,
      flow_values={
        'temperature': ('static_temperature', 'K', 'zone static temperature'),
        'pressure': ('static_pressure', 'Pa', 'zone static pressure'),
        'density': ('static_density', 'kg m^-3', 'zone static density'),
        'mach': ('mach', '1', 'zone Mach number'),
      },
      zone_values={
        'shock_angle_rad': (
          'shock_angle_rad',
          'rad',
          'declared oblique-shock angle; masked for non-shock regions',
        ),
        'turn_angle_rad': (
          'turn_angle_rad',
          'rad',
          'declared flow-turn angle for the source region',
        ),
      },
      region_type_attribute='region_type',
      region_label_attribute='region_label',
    ),
  )
  return _bundle(
    lane=ModelVisualizationLane.BASIC_SHOCK_CELL,
    model_id='shock-cell-basic',
    model_version='1',
    result=result,
    frame_id=frame_id,
    sections=definition.sections,
    channels=channels,
    claims=ModelVisualizationClaims(
      model_fidelity='EXPLORATORY_ANALYTICAL',
      validation_level='UNVERIFIED',
      geometry_claim=GeometryClaim.ENGINEERING_APPROXIMATE,
      production_claim_allowed=False,
      claim_notes=(
        'fast straight low-order shock-cell construction',
        'quick-look visualization only; not a mainline or production decision source',
        'no radiation, signature, ray-transfer, or detector claim',
      ),
    ),
    applicability_status=ApplicabilityStatus.INSIDE,
    applicability_reasons=('basic solver supplied finite closed zone geometry',),
    fields=fields,
    diagnostics={
      'cell_count': len(result.cells),
      'zone_count': len(result.zones),
      'declared_region_parameter_count': sum(
        int(zone.shock_angle_rad is not None or zone.turn_angle_rad is not None)
        for zone in zones
      ),
      'pressure_residual': float(result.pressure_residual),
      'termination_reason': getattr(result.termination_reason, 'value', str(result.termination_reason)),
    },
    warnings=(
      'shock_weight marks modeled zones; it is not a measured shock strength or radiance',
      'zone geometry is not a conservative or optical medium between samples',
    ),
  )
####


def _field_from_zones(
  field_id: str,
  semantic: str,
  zones: Sequence[object],
  *,
  flow_values: Mapping[str, tuple[str, str, str]],
  zone_values: Mapping[str, tuple[str, str, str]] | None = None,
  region_type_attribute: str | None = None,
  region_label_attribute: str | None = None,
) -> ModelVisualField:
  polygons: list[tuple[Vector2, ...]] = []
  declared_zone_values = {} if zone_values is None else dict(zone_values)
  channel_values: dict[str, list[Scalar]] = {
    name: [] for name in (*flow_values, *declared_zone_values)
  }
  region_types: list[str | None] = []
  region_labels: list[str | None] = []
  for zone in zones:
    raw = getattr(zone, 'vertices_xr_m', None)
    if raw is None:
      coordinates = getattr(zone, 'coordinates', None)
      raw = None if coordinates is None else getattr(coordinates, 'corners_ru', None)
    ####
    if raw is None:
      continue
    ####
    polygon = tuple(_vector2('zone vertex', point) for point in np.asarray(raw, dtype=float))
    if len(polygon) < 3:
      continue
    ####
    polygons.append(polygon)
    flow = getattr(zone, 'flow', None)
    for channel_id, (attribute, _unit, _semantic) in flow_values.items():
      value = getattr(flow, attribute, None)
      channel_values[channel_id].append(_finite(f'{channel_id} zone value', value))
    ####
    for channel_id, (attribute, _unit, _semantic) in declared_zone_values.items():
      value = getattr(zone, attribute, None)
      channel_values[channel_id].append(
        None if value is None else _finite(f'{channel_id} zone value', value)
      )
    ####
    region_types.append(
      None
      if region_type_attribute is None
      else getattr(zone, region_type_attribute, None)
    )
    region_labels.append(
      None
      if region_label_attribute is None
      else getattr(zone, region_label_attribute, None)
    )
  ####
  if not polygons:
    raise ValueError(f'{field_id} contains no finite polygons')
  ####
  all_values = {**flow_values, **declared_zone_values}
  units = {name: values[1] for name, values in all_values.items()}
  semantics = {name: values[2] for name, values in all_values.items()}
  return ModelVisualField(
    field_id=field_id,
    semantic=semantic,
    polygons_xr_m=tuple(polygons),
    channels={name: tuple(values) for name, values in channel_values.items()},
    channel_units=units,
    channel_semantics=semantics,
    region_types=tuple(region_types),
    region_labels=tuple(region_labels),
  )
####


def _reduced_order_visualization(
  result: ShockTrainResult,
  *,
  frame_id: str,
  section_count: int,
  maximum_axial_extent_m: float | None,
) -> StandardizedModelVisualization:
  if not result.cells:
    raise ValueError('reduced-order shock-train visualization requires at least one cell')
  ####
  raw_stations: list[tuple[float, Any]] = []
  for cell in result.cells:
    metrics = cell.metrics
    raw_stations.extend(((float(metrics.start_x_m), metrics), (float(metrics.end_x_m), metrics)))
  ####
  raw_stations.sort(key=lambda item: item[0])
  stations: list[tuple[float, Any]] = []
  for station in raw_stations:
    if stations and abs(station[0] - stations[-1][0]) <= 1.0e-12:
      stations[-1] = station
    else:
      stations.append(station)
    ####
  ####
  if stations[0][0] > 0.0:
    stations.insert(0, (0.0, stations[0][1]))
  ####
  if maximum_axial_extent_m is not None:
    limit = _finite('maximum_axial_extent_m', maximum_axial_extent_m)
    if limit <= 0.0:
      raise ValueError('maximum_axial_extent_m must be positive')
    ####
    stations = [station for station in stations if station[0] <= limit + 1.0e-12]
  ####
  if len(stations) < 2:
    raise ValueError('maximum_axial_extent_m leaves fewer than two shock-train stations')
  ####
  stations = [stations[index] for index in _sample_indices(len(stations), section_count)]
  x_values = tuple(station[0] for station in stations)
  radius_values = tuple(max(1.0e-9, float(station[1].effective_core_diameter_m) / 2.0) for station in stations)
  maximum_amplitude = max(float(station[1].pressure_oscillation_ratio) for station in stations)
  amplitude_scale = maximum_amplitude if maximum_amplitude > 0.0 else 1.0
  sections = tuple(
    VisualSection(
      arc_length_m=x_value - x_values[0],
      center_m=(x_value, 0.0, 0.0),
      section_to_output_xyzw=(0.0, 0.0, 0.0, 1.0),
      radius_major_m=radius,
      radius_minor_m=radius,
    )
    for x_value, radius in zip(x_values, radius_values, strict=True)
  )
  metrics = tuple(station[1] for station in stations)
  channels = (
    _section_channel('core_radius_fraction', 'coherent-core radius normalized by the maximum displayed radius', '1', _normalized(radius_values, zero_value=1.0)),
    _section_channel('opacity_weight', 'reduced-order pressure oscillation display weight', '1', tuple(min(1.0, max(0.0, float(item.pressure_oscillation_ratio) / amplitude_scale)) for item in metrics)),
    _section_channel('shock_weight', 'reduced-order pressure oscillation display weight', '1', tuple(min(1.0, max(0.0, float(item.pressure_oscillation_ratio) / amplitude_scale)) for item in metrics)),
    _section_channel('core_mach', 'coherent-core Mach number', '1', tuple(float(item.core_mach) for item in metrics)),
    _section_channel('mean_pressure', 'cell mean static pressure', 'Pa', tuple(float(item.mean_pressure_Pa) for item in metrics)),
    _section_channel('maximum_pressure', 'cell maximum static pressure', 'Pa', tuple(float(item.maximum_pressure_Pa) for item in metrics)),
    _section_channel('minimum_pressure', 'cell minimum static pressure', 'Pa', tuple(float(item.minimum_pressure_Pa) for item in metrics)),
    _section_channel('pressure_oscillation_ratio', 'cell pressure oscillation ratio', '1', tuple(float(item.pressure_oscillation_ratio) for item in metrics)),
    _section_channel('total_pressure_ratio', 'cell outlet-to-inlet total pressure ratio', '1', tuple(float(item.outlet_total_pressure_Pa) / float(item.inlet_total_pressure_Pa) for item in metrics)),
  )
  polygons: list[tuple[Vector2, ...]] = []
  field_pressure: list[float] = []
  field_mach: list[float] = []
  for cell in result.cells:
    if cell.zones:
      for zone in cell.zones:
        polygon = tuple(_vector2('shock-train zone vertex', point) for point in np.asarray(zone.vertices_xr_m, dtype=float))
        if len(polygon) >= 3:
          polygons.append(polygon)
          field = getattr(zone, 'flow', None)
          field_pressure.append(float(getattr(field, 'static_pressure', cell.metrics.mean_pressure_Pa)))
          field_mach.append(float(getattr(field, 'mach', cell.metrics.core_mach)))
        ####
      ####
    else:
      item = cell.metrics
      radius = max(1.0e-9, float(item.effective_core_diameter_m) / 2.0)
      polygons.append(((item.start_x_m, -radius), (item.end_x_m, -radius), (item.end_x_m, radius), (item.start_x_m, radius)))
      field_pressure.append(float(item.mean_pressure_Pa))
      field_mach.append(float(item.core_mach))
    ####
  ####
  fields = (
    ModelVisualField(
      field_id='reduced-order-shock-train-cells',
      semantic='resolved first-cell and calibrated reduced-order downstream cell envelopes',
      polygons_xr_m=tuple(polygons),
      channels={'pressure': tuple(field_pressure), 'mach': tuple(field_mach)},
      channel_units={'pressure': 'Pa', 'mach': '1'},
      channel_semantics={'pressure': 'cell static pressure or reduced-order mean pressure', 'mach': 'cell core Mach number'},
    ),
  )
  return _bundle(
    lane=ModelVisualizationLane.REDUCED_ORDER_SHOCK_TRAIN,
    model_id='shock-train-reduced-order',
    model_version='1',
    result=result,
    frame_id=frame_id,
    sections=sections,
    channels=channels,
    claims=ModelVisualizationClaims(
      model_fidelity='CALIBRATED_REDUCED_ORDER',
      validation_level='CALIBRATED',
      geometry_claim=GeometryClaim.ENGINEERING_APPROXIMATE,
      production_claim_allowed=False,
      claim_notes=(
        'one resolved first cell followed by explicitly calibrated reduced-order cells',
        'calibration identity and validation split remain part of the claim boundary',
      ),
    ),
    applicability_status=ApplicabilityStatus.MARGINAL,
    applicability_reasons=(f'calibration identity: {result.calibration_id}',),
    paths=(ModelVisualPath(
      path_id='reduced-order-core-centerline',
      semantic='straight reduced-order core centerline',
      points_m=tuple((x_value, 0.0, 0.0) for x_value in x_values),
    ),),
    fields=fields,
    diagnostics={
      'cell_count': result.cell_count,
      'calibration_id': result.calibration_id,
      'was_domain_truncated': bool(result.was_domain_truncated),
      'termination_reason': getattr(result.termination_reason, 'value', str(result.termination_reason)),
    },
    warnings=(
      'downstream geometry is reduced-order and is not resolved planar-MOC geometry',
      'pressure and opacity channels are display diagnostics, not spectral radiance',
    ),
  )
####


def _straight_integral_visualization(
  result: IntegralStraightResult,
  *,
  frame_id: str,
  section_count: int,
  maximum_axial_extent_m: float | None,
) -> StandardizedModelVisualization:
  states = result.states
  indices = _clip_sequence(tuple(state.x_m for state in states), maximum_extent_m=maximum_axial_extent_m)
  indices = tuple(indices[index] for index in _sample_indices(len(indices), section_count))
  selected = tuple(states[index] for index in indices)
  x_values = tuple(float(state.x_m) for state in selected)
  radii = tuple(float(state.radius_m) for state in selected)
  sections = tuple(
    VisualSection(
      arc_length_m=x_value - x_values[0],
      center_m=(x_value, 0.0, 0.0),
      section_to_output_xyzw=(0.0, 0.0, 0.0, 1.0),
      radius_major_m=radius,
      radius_minor_m=radius,
    )
    for x_value, radius in zip(x_values, radii, strict=True)
  )
  channels = (
    _section_channel('core_radius_fraction', 'top-hat radius normalized by the maximum displayed radius', '1', _normalized(radii, zero_value=1.0)),
    _section_channel('temperature', 'top-hat static temperature', 'K', tuple(float(state.temperature_K) for state in selected)),
    _section_channel('pressure', 'top-hat static pressure', 'Pa', tuple(float(state.pressure_Pa) for state in selected)),
    _section_channel('density', 'top-hat density', 'kg m^-3', tuple(float(state.density_kgpm3) for state in selected)),
    _section_channel('speed', 'top-hat axial speed', 'm s^-1', tuple(float(state.velocity_mps) for state in selected)),
    _section_channel('mass_flow_rate', 'integral mass-flow rate', 'kg s^-1', tuple(float(state.mass_flow_rate_kg_s) for state in selected)),
    _section_channel('momentum_flux', 'integral axial momentum flux', 'N', tuple(float(state.momentum_flux_N) for state in selected)),
    _section_channel('total_enthalpy_flux', 'integral total enthalpy flux', 'W', tuple(float(state.total_enthalpy_flux_W) for state in selected)),
  )
  polygons = tuple(
    (
      (first.x_m, -first.radius_m),
      (second.x_m, -second.radius_m),
      (second.x_m, second.radius_m),
      (first.x_m, first.radius_m),
    )
    for first, second in zip(selected, selected[1:])
  )
  field = ModelVisualField(
    field_id='straight-integral-top-hat',
    semantic='straight top-hat integral plume envelope',
    polygons_xr_m=polygons,
    channels={
      'temperature': tuple((first.temperature_K + second.temperature_K) / 2.0 for first, second in zip(selected, selected[1:])),
      'pressure': tuple((first.pressure_Pa + second.pressure_Pa) / 2.0 for first, second in zip(selected, selected[1:])),
    },
    channel_units={'temperature': 'K', 'pressure': 'Pa'},
    channel_semantics={
      'temperature': 'endpoint arithmetic mean assigned to the displayed top-hat interval; not a retained interval average',
      'pressure': 'endpoint arithmetic mean assigned to the displayed top-hat interval; not a retained interval average',
    },
  )
  return _bundle(
    lane=ModelVisualizationLane.STRAIGHT_INTEGRAL,
    model_id='straight-integral-top-hat',
    model_version='1',
    result=result,
    frame_id=frame_id,
    sections=sections,
    channels=channels,
    claims=ModelVisualizationClaims(
      model_fidelity='EXPLORATORY_ANALYTICAL',
      validation_level='UNVERIFIED',
      geometry_claim=GeometryClaim.ENGINEERING_APPROXIMATE,
      production_claim_allowed=False,
      claim_notes=(
        'pressure-matched straight top-hat continuation',
        'finite domain endpoint is a display truncation, not a physical plume endpoint',
      ),
    ),
    applicability_status=ApplicabilityStatus.MARGINAL,
    applicability_reasons=('straight integral continuation is a supporting/reference primitive',),
    paths=(
      ModelVisualPath('straight-integral-centerline', 'top-hat centerline', tuple((x, 0.0, 0.0) for x in x_values)),
      ModelVisualPath('straight-integral-upper-boundary', 'top-hat upper boundary', tuple((state.x_m, state.radius_m, 0.0) for state in selected)),
      ModelVisualPath('straight-integral-lower-boundary', 'top-hat lower boundary', tuple((state.x_m, -state.radius_m, 0.0) for state in selected)),
    ),
    fields=(field,),
    diagnostics={
      'state_count': len(result.states),
      'displayed_state_count': len(selected),
      'termination_reason': getattr(result.termination_reason, 'value', str(result.termination_reason)),
      'termination_is_physical': bool(result.termination_is_physical),
      'momentum_relative_residual': float(result.conservation_residuals.get('momentum_relative', 0.0)),
      'total_enthalpy_relative_residual': float(result.conservation_residuals.get('total_enthalpy_relative', 0.0)),
    },
    warnings=(
      'mixing_weight is intentionally not synthesized from species or radiance',
      'straight top-hat geometry has no resolved shear layer or shock-diamond field',
      'polygon temperature and pressure are endpoint arithmetic-mean display estimates; section channels retain selected source-state values',
    ),
  )
####


def _curved_integral_visualization(
  result: CurvedPlumeResult,
  *,
  frame_id: str,
  section_count: int,
  maximum_axial_extent_m: float | None,
) -> StandardizedModelVisualization:
  stations = result.stations
  indices = _clip_sequence(tuple(station.arc_length_m for station in stations), maximum_extent_m=maximum_axial_extent_m)
  indices = tuple(indices[index] for index in _sample_indices(len(indices), section_count))
  selected = tuple(stations[index] for index in indices)
  tangents = np.asarray([station.tangent for station in selected], dtype=float)
  normals, binormals = calculateRotationMinimizingFrames(tangents=tangents)
  first_arc = float(selected[0].arc_length_m)
  sections = tuple(
    VisualSection(
      arc_length_m=float(station.arc_length_m) - first_arc,
      center_m=_vector3('curved plume center', cast(Sequence[float], station.position_m)),
      section_to_output_xyzw=_quaternion_from_frames(normal, binormal, tangent),
      radius_major_m=float(station.radius_m),
      radius_minor_m=float(station.radius_m),
    )
    for station, normal, binormal, tangent in zip(selected, normals, binormals, tangents, strict=True)
  )
  radii = tuple(float(station.radius_m) for station in selected)
  entrainment = tuple(float(station.entrainment_kgpspm) for station in selected)
  channels = (
    _section_channel('core_radius_fraction', 'curved-envelope radius normalized by the maximum displayed radius', '1', _normalized(radii, zero_value=1.0)),
    _section_channel('mixing_weight', 'source-origin exhaust mass fraction', '1', tuple(float(station.exhaust_mass_fraction) for station in selected)),
    _section_channel('temperature', 'curved integral mixture temperature', 'K', tuple(float(station.temperature_K) for station in selected)),
    _section_channel('pressure', 'curved integral static pressure', 'Pa', tuple(float(station.pressure_Pa) for station in selected)),
    _section_channel('density', 'curved integral mixture density', 'kg m^-3', tuple(float(station.density_kgpm3) for station in selected)),
    _section_channel('speed', 'curved integral centerline speed', 'm s^-1', tuple(float(station.speed_mps) for station in selected)),
    _section_channel('mass_flow', 'curved integral total mass flow', 'kg s^-1', tuple(float(station.mass_flow_kgps) for station in selected)),
    _section_channel('entrainment_rate', 'ambient entrainment rate per arc length', 'kg s^-1 m^-1', entrainment),
    _section_channel('curvature', 'centerline curvature', 'm^-1', tuple(float(station.curvature_per_m) for station in selected)),
    _section_channel('slenderness', 'local radius-to-arc-length slenderness diagnostic', '1', tuple(float(station.slenderness_ratio) for station in selected)),
  )
  return _bundle(
    lane=ModelVisualizationLane.CURVED_INTEGRAL,
    model_id='curved-washed-integral',
    model_version='1',
    result=result,
    frame_id=frame_id,
    sections=sections,
    channels=channels,
    claims=ModelVisualizationClaims(
      model_fidelity='EXPLORATORY_ANALYTICAL',
      validation_level='UNVERIFIED',
      geometry_claim=GeometryClaim.ENGINEERING_APPROXIMATE,
      production_claim_allowed=False,
      claim_notes=(
        'curved, entraining integral plume with ambient and buoyancy closures',
        'visual and engineering supporting lane; no automatic spectral or ray-transfer claim',
      ),
    ),
    applicability_status=ApplicabilityStatus.MARGINAL,
    applicability_reasons=('curved/washed integral provider and validation gate remain separate from the fast visual lane',),
    paths=(ModelVisualPath(
      path_id='curved-integral-centerline',
      semantic='curved integral plume centerline',
      points_m=tuple(
        _vector3('curved centerline point', cast(Sequence[float], station.position_m))
        for station in selected
      ),
    ),),
    diagnostics={
      'station_count': len(result.stations),
      'displayed_station_count': len(selected),
      'termination': getattr(result.termination, 'value', str(result.termination)),
      'function_evaluations': int(result.function_evaluations),
    },
    warnings=(
      'channels are integral-model diagnostics, not pixel radiance or detector counts',
      'the swept tube is a visualization envelope and does not replace a transport operator',
    ),
  )
####


@dataclass(frozen=True, slots=True)
class _CoupledEulerCellView:
  vertices_xr_m: tuple[Vector2, ...]
####


@dataclass(frozen=True, slots=True)
class _CoupledEulerSample:
  x_m: float
  y_m: float
  theta_rad: float
  mach: float
  gamma: float
  static_pressure_Pa: float
  density_kg_m3: float
  temperature_K: float
  velocity_u_m_s: float
  velocity_v_m_s: float
  total_pressure_Pa: float
  entropy_proxy: float
  entropy_production_fraction: float | None
####


class _UpstreamStateEquationFieldView:
  """Adapt the research interface-strip equation to the MOC view protocol."""

  def __init__(self, result: object) -> None:
    polygons = tuple(
      tuple(_vector2('upstream state-equation cell vertex', point) for point in polygon)
      for polygon in getattr(result, 'cell_vertices_by_cell_m', ())
    )
    states = tuple(
      tuple(
        _finite('upstream state-equation conservative component', value)
        for value in state
      )
      for state in getattr(result, 'final_conservative_states_by_cell', ())
    )
    if not polygons or any(len(polygon) != 4 for polygon in polygons):
      raise ValueError(
        'upstream state-equation visualization requires quadrilateral cells'
      )
    ####
    if len(states) != len(polygons) or any(len(state) != 4 for state in states):
      raise ValueError(
        'upstream state-equation cells and conservative states must align'
      )
    ####
    request = getattr(result, 'request', None)
    if request is None:
      raise ValueError('upstream state-equation visualization requires its request')
    ####
    gamma = _finite('upstream state-equation gamma', getattr(request, 'target_gamma'))
    gas_constant = _finite(
      'upstream state-equation gas constant',
      getattr(request, 'gas_constant_J_kgK'),
    )
    if gamma <= 1.0 or gas_constant <= 0.0:
      raise ValueError(
        'upstream state-equation gamma and gas constant must be physical'
      )
    ####
    target_points = tuple(
      _vector2('upstream state-equation target point', point)
      for point in getattr(request, 'target_points_m', ())
    )
    source_points = tuple(
      _vector2('upstream state-equation source point', point)
      for point in getattr(result, 'source_points_m', ())
    )
    if len(target_points) != len(polygons) + 1 or len(source_points) != len(polygons) + 1:
      raise ValueError(
        'upstream state-equation target/source paths must bound every cell'
      )
    ####
    if any(
      second[0] <= first[0]
      for first, second in zip(target_points, target_points[1:])
    ) or any(
      second[0] <= first[0]
      for first, second in zip(source_points, source_points[1:])
    ):
      raise ValueError(
        'upstream state-equation target/source paths must be ordered in x'
      )
    ####
    centers = tuple(
      (
        sum(point[0] for point in polygon) / len(polygon),
        sum(point[1] for point in polygon) / len(polygon),
      )
      for polygon in polygons
    )
    primitive_rows: list[_CoupledEulerSample] = []
    arrays: dict[str, list[float]] = {
      'mach': [],
      'static_pressure': [],
      'density': [],
      'temperature': [],
      'velocity_u': [],
      'velocity_v': [],
      'total_pressure': [],
      'entropy_proxy': [],
    }
    for state in states:
      density = state[0]
      if density <= 0.0:
        raise ValueError('upstream state-equation density must be positive')
      ####
      velocity_u = state[1] / density
      velocity_v = state[2] / density
      speed_squared = velocity_u * velocity_u + velocity_v * velocity_v
      pressure = (gamma - 1.0) * (state[3] - 0.5 * density * speed_squared)
      if not isfinite(pressure) or pressure <= 0.0:
        raise ValueError(
          'upstream state-equation conservative state has non-positive pressure'
        )
      ####
      sound_speed = sqrt(gamma * pressure / density)
      temperature = pressure / (density * gas_constant)
      speed = sqrt(speed_squared)
      mach = speed / sound_speed
      total_pressure = pressure * (
        1.0 + 0.5 * (gamma - 1.0) * mach * mach
      ) ** (gamma / (gamma - 1.0))
      entropy_proxy = pressure / density ** gamma
      values = (
        pressure,
        temperature,
        mach,
        total_pressure,
        entropy_proxy,
      )
      if any(not isfinite(value) for value in values):
        raise ValueError('upstream state-equation primitive state is non-finite')
      ####
      primitive_rows.append(_CoupledEulerSample(
        x_m=0.0,
        y_m=0.0,
        theta_rad=atan2(velocity_v, velocity_u),
        mach=mach,
        gamma=gamma,
        static_pressure_Pa=pressure,
        density_kg_m3=density,
        temperature_K=temperature,
        velocity_u_m_s=velocity_u,
        velocity_v_m_s=velocity_v,
        total_pressure_Pa=total_pressure,
        entropy_proxy=entropy_proxy,
        entropy_production_fraction=None,
      ))
      arrays['mach'].append(mach)
      arrays['static_pressure'].append(pressure)
      arrays['density'].append(density)
      arrays['temperature'].append(temperature)
      arrays['velocity_u'].append(velocity_u)
      arrays['velocity_v'].append(velocity_v)
      arrays['total_pressure'].append(total_pressure)
      arrays['entropy_proxy'].append(entropy_proxy)
    ####
    residual_rows = tuple(
      tuple(
        _finite('upstream state-equation residual component', value)
        for value in row
      )
      for row in getattr(result, 'residual_channels_by_cell', ())
    )
    if residual_rows and (
      len(residual_rows) != len(polygons)
      or any(len(row) != 5 for row in residual_rows)
    ):
      raise ValueError(
        'upstream state-equation residual channels must match every cell'
      )
    ####
    entropy_logs = tuple(
      _finite('upstream state-equation entropy residual', value)
      for value in getattr(result, 'target_boundary_entropy_log_residuals', ())
    )
    if entropy_logs and len(entropy_logs) != len(polygons):
      raise ValueError(
        'upstream state-equation entropy residuals must match every cell'
      )
    ####
    cell_entropy_logs = tuple(
      _finite('upstream state-equation target-cell entropy residual', value)
      for value in getattr(result, 'target_cell_entropy_log_residuals', ())
    )
    if cell_entropy_logs and len(cell_entropy_logs) != len(polygons):
      raise ValueError(
        'upstream state-equation target-cell entropy residuals must match '
        'every cell'
      )
    ####
    self.cells = tuple(_CoupledEulerCellView(polygon) for polygon in polygons)
    self.nodes = tuple(sorted({point for polygon in polygons for point in polygon}))
    self._centers = centers
    self._primitive_rows = tuple(primitive_rows)
    self._arrays = arrays
    if residual_rows:
      arrays.update({
        'mass_residual': [row[0] for row in residual_rows],
        'streamwise_momentum_residual': [row[1] for row in residual_rows],
        'transverse_momentum_residual': [row[2] for row in residual_rows],
        'energy_residual': [row[3] for row in residual_rows],
        'euler_residual': [row[4] for row in residual_rows],
      })
    ####
    if entropy_logs:
      arrays['target_entropy_log_residual'] = list(entropy_logs)
    ####
    if cell_entropy_logs:
      arrays['target_cell_entropy_log_residual'] = list(cell_entropy_logs)
    ####
    self.target_boundary_points_m = target_points
    self.source_boundary_points_m = source_points
    self.shock_boundary_points_m: tuple[Vector2, ...] = ()
    self.ambient_boundary_points_m: tuple[Vector2, ...] = ()
    self.centerline_boundary_points_m = tuple(
      (
        0.5 * (target[0] + source[0]),
        0.5 * (target[1] + source[1]),
      )
      for target, source in zip(target_points, source_points, strict=True)
    )
    self.centerline_boundary_states = tuple(
      self.state_at(point) for point in self.centerline_boundary_points_m
    )
    self.centerline_boundary_total_pressure_Pa = tuple(
      self.total_pressure_at(point) for point in self.centerline_boundary_points_m
    )
    self.incoming_handoff_states = ()
    self.physical_closure_verified = False
    self.state_sampling_available = True
    self.production_claim_allowed = False
    self.upstream_state_equation_consumed = bool(
      getattr(result, 'research_state_equation_consumed', False)
    )
    self.conservative_residuals_verified = bool(
      getattr(result, 'conservative_residuals_verified', False)
    )
    self.entropy_flux_verified = bool(
      getattr(result, 'entropy_flux_verified', False)
    )
    self._result = result
  ####

  def _nearest_index(self, point: tuple[float, float]) -> int:
    return min(
      range(len(self._centers)),
      key=lambda index: (
        (self._centers[index][0] - point[0]) ** 2
        + (self._centers[index][1] - point[1]) ** 2,
        index,
      ),
    )
  ####

  def state_at(self, point: tuple[float, float]) -> _CoupledEulerSample:
    return self._primitive_rows[self._nearest_index(point)]
  ####

  def total_pressure_at(self, point: tuple[float, float]) -> float:
    return self._arrays['total_pressure'][self._nearest_index(point)]
  ####
####


class _CoupledEulerFieldView:
  """Adapt the retained coupled-Euler mesh to the planar-MOC view protocol."""

  def __init__(self, result: object) -> None:
    vertices = tuple(
      tuple(_vector2('coupled-Euler cell vertex', point) for point in polygon)
      for polygon in getattr(result, 'cell_vertices_by_cell_m', ())
    )
    if not vertices or any(len(polygon) != 4 for polygon in vertices):
      raise ValueError(
        'coupled-Euler visualization requires retained quadrilateral cell geometry'
      )
    ####
    x_stations = tuple(
      _finite('coupled-Euler x station', value)
      for value in getattr(result, 'x_stations_m', ())
    )
    free_boundary = tuple(
      _vector2('coupled-Euler free-boundary point', point)
      for point in getattr(result, 'free_boundary_points_m', ())
    )
    centers = tuple(
      _vector2('coupled-Euler cell center', point)
      for point in getattr(result, 'cell_centers_m', ())
    )
    if len(x_stations) < 2 or len(free_boundary) != len(x_stations):
      raise ValueError('coupled-Euler visualization has an incomplete axial mesh')
    ####
    if len(centers) != len(vertices):
      raise ValueError('coupled-Euler centers and cell geometry must have equal lengths')
    ####
    axial_count = len(x_stations) - 1
    if len(vertices) % axial_count != 0:
      raise ValueError('coupled-Euler cell geometry is not rectangular')
    ####
    transverse_count = len(vertices) // axial_count
    arrays = {
      'mach': tuple(float(value) for value in getattr(result, 'mach_by_cell', ())),
      'static_pressure': tuple(
        float(value) for value in getattr(result, 'static_pressure_by_cell_Pa', ())
      ),
      'density': tuple(
        float(value) for value in getattr(result, 'density_by_cell_kg_m3', ())
      ),
      'temperature': tuple(
        float(value) for value in getattr(result, 'temperature_by_cell_K', ())
      ),
      'velocity_u': tuple(
        float(value) for value in getattr(result, 'velocity_u_by_cell_m_s', ())
      ),
      'velocity_v': tuple(
        float(value) for value in getattr(result, 'velocity_v_by_cell_m_s', ())
      ),
      'total_pressure': tuple(
        float(value) for value in getattr(result, 'total_pressure_by_cell_Pa', ())
      ),
      'entropy_proxy': tuple(
        float(value) for value in getattr(result, 'entropy_proxy_by_cell', ())
      ),
    }
    entropy_production = tuple(
      float(value)
      for value in getattr(result, 'entropy_production_fraction_by_cell', ())
    )
    if entropy_production:
      arrays['entropy_production_fraction'] = entropy_production
    ####
    if any(len(values) != len(vertices) for values in arrays.values()):
      raise ValueError('coupled-Euler cell channels must match cell geometry')
    ####
    if any(
      not isfinite(value)
      for values in arrays.values()
      for value in values
    ):
      raise ValueError('coupled-Euler cell channels must be finite')
    ####
    request = getattr(result, 'request', None)
    control = getattr(request, 'mixed_regime_request', None)
    control_section = getattr(control, 'control_section', None)
    control_points = tuple(getattr(control_section, 'points_m', ()))
    control_samples = tuple(getattr(control_section, 'samples', ()))
    if not control_points or not control_samples:
      raise ValueError('coupled-Euler visualization requires the retained control section')
    ####
    lower_ordinate = _finite(
      'coupled-Euler lower ordinate',
      control_points[0][1],
    )
    gamma = _finite(
      'coupled-Euler gamma',
      getattr(control_samples[0], 'gamma'),
    )
    self._centers = centers
    self._arrays = arrays
    self._gamma = gamma
    self._transverse_count = transverse_count
    self.cells = tuple(
      _CoupledEulerCellView(polygon)
      for polygon in vertices
    )
    self.nodes = tuple(sorted({point for polygon in vertices for point in polygon}))
    self.shock_boundary_points_m: tuple[Vector2, ...] = ()
    self.ambient_boundary_points_m = free_boundary
    self.centerline_boundary_points_m = tuple(
      (x_value, lower_ordinate) for x_value in x_stations
    )
    centerline_index_groups = tuple(
      (
        (0,)
        if station_index == 0
        else (
          ((station_index - 1) * transverse_count,)
          if station_index == axial_count
          else (
            (station_index - 1) * transverse_count,
            station_index * transverse_count,
          )
        )
      )
      for station_index in range(axial_count + 1)
    )
    self.centerline_boundary_states = tuple(
      self._sample_from_indices(
        indices,
        x_stations[station_index],
        lower_ordinate,
      )
      for station_index, indices in enumerate(centerline_index_groups)
    )
    self.centerline_boundary_total_pressure_Pa = tuple(
      sum(self._arrays['total_pressure'][index] for index in indices) / len(indices)
      for indices in centerline_index_groups
    )
    self.physical_closure_verified = bool(
      getattr(result, 'physical_closure_verified', False)
    )
    self.state_sampling_available = True
    self.production_claim_allowed = bool(
      getattr(result, 'production_claim_allowed', False)
    )
    self._result = result
  ####

  def _sample(self, index: int, x_value: float, y_value: float) -> _CoupledEulerSample:
    return self._sample_from_indices((index,), x_value, y_value)
  ####

  def _sample_from_indices(
    self,
    indices: tuple[int, ...],
    x_value: float,
    y_value: float,
  ) -> _CoupledEulerSample:
    def mean(name: str) -> float:
      values = self._arrays[name]
      return sum(values[index] for index in indices) / len(indices)
    ####

    velocity_u = mean('velocity_u')
    velocity_v = mean('velocity_v')
    return _CoupledEulerSample(
      x_m=x_value,
      y_m=y_value,
      theta_rad=atan2(velocity_v, velocity_u),
      mach=mean('mach'),
      gamma=self._gamma,
      static_pressure_Pa=mean('static_pressure'),
      density_kg_m3=mean('density'),
      temperature_K=mean('temperature'),
      velocity_u_m_s=velocity_u,
      velocity_v_m_s=velocity_v,
      total_pressure_Pa=mean('total_pressure'),
      entropy_proxy=mean('entropy_proxy'),
      entropy_production_fraction=(
        None
        if 'entropy_production_fraction' not in self._arrays
        else mean('entropy_production_fraction')
      ),
    )
  ####

  def _nearest_index(self, point: tuple[float, float]) -> int:
    return min(
      range(len(self._centers)),
      key=lambda index: (
        (self._centers[index][0] - point[0]) ** 2
        + (self._centers[index][1] - point[1]) ** 2,
        index,
      ),
    )
  ####

  def state_at(self, point: tuple[float, float]) -> _CoupledEulerSample:
    index = self._nearest_index(point)
    center = self._centers[index]
    return self._sample(index, center[0], center[1])
  ####

  def total_pressure_at(self, point: tuple[float, float]) -> float:
    return self._arrays['total_pressure'][self._nearest_index(point)]
  ####
####


class _PhysicalFieldEulerReconciliationView:
  """Adapt a front-aligned conservative reconciliation to the MOC view.

  The reconciliation result deliberately does not expose the structured-grid
  fields required by ``_CoupledEulerFieldView``.  This adapter keeps its
  polygon mesh and conservative state vector intact while deriving only the
  primitive quantities needed by the renderer-neutral Visualization contract.
  It is a display adapter; it does not change the solver's research-only
  promotion ceiling.
  """

  def __init__(self, result: object) -> None:
    polygons = tuple(
      tuple(_vector2('reconciliation cell vertex', point) for point in polygon)
      for polygon in getattr(result, 'cell_vertices_by_cell_m', ())
    )
    centers = tuple(
      _vector2('reconciliation cell center', point)
      for point in getattr(result, 'cell_centers_m', ())
    )
    states = tuple(
      tuple(float(value) for value in state)
      for state in getattr(result, 'conservative_states_by_cell', ())
    )
    if not polygons or len(polygons) != len(centers) or len(polygons) != len(states):
      raise ValueError(
        'physical-field reconciliation visualization requires matching mesh, '
        'center, and conservative-state arrays'
      )
    ####
    if any(len(polygon) < 3 for polygon in polygons):
      raise ValueError('physical-field reconciliation cells require polygons')
    ####
    condition = getattr(result, 'shock_front_condition', None)
    if condition is None:
      raise ValueError(
        'physical-field reconciliation visualization requires its retained '
        'shock-front condition'
      )
    ####
    source_field = getattr(condition, 'field', None)
    source_states = tuple(
      getattr(source_field, 'post_shock_boundary_states', ())
    )
    if not source_states or not hasattr(source_states[0], 'gamma'):
      raise ValueError(
        'physical-field reconciliation visualization requires the retained '
        'source gamma; it will not infer a gas model'
      )
    ####
    gamma = _finite(
      'reconciliation gamma',
      getattr(source_states[0], 'gamma'),
    )
    request = getattr(result, 'request', None)
    if request is None or not hasattr(request, 'gas_constant_J_kgK'):
      raise ValueError(
        'physical-field reconciliation visualization requires its exact '
        'thermodynamic request'
      )
    ####
    gas_constant = _finite(
      'reconciliation gas constant',
      getattr(request, 'gas_constant_J_kgK'),
    )
    if gas_constant <= 0.0:
      raise ValueError('reconciliation gas constant must be positive')
    ####
    arrays: dict[str, tuple[float, ...]] = {
      'mach': (),
      'static_pressure': (),
      'density': (),
      'temperature': (),
      'velocity_u': (),
      'velocity_v': (),
      'total_pressure': (),
      'entropy_proxy': (),
    }
    primitive_rows: list[_CoupledEulerSample] = []
    for state in states:
      if len(state) != 4:
        raise ValueError('reconciliation conservative states require four values')
      ####
      density = state[0]
      if not isfinite(density) or density <= 0.0:
        raise ValueError('reconciliation density must be positive')
      ####
      velocity_u = state[1] / density
      velocity_v = state[2] / density
      speed_squared = velocity_u * velocity_u + velocity_v * velocity_v
      pressure = (gamma - 1.0) * (
        state[3] - 0.5 * density * speed_squared
      )
      if not isfinite(pressure) or pressure <= 0.0:
        raise ValueError('reconciliation pressure must be positive')
      ####
      sound_speed = sqrt(gamma * pressure / density)
      speed = sqrt(max(speed_squared, 0.0))
      mach = speed / sound_speed
      temperature = pressure / (density * gas_constant)
      total_pressure = pressure * (
        1.0 + 0.5 * (gamma - 1.0) * mach * mach
      ) ** (gamma / (gamma - 1.0))
      entropy_proxy = log(pressure) - gamma * log(density)
      primitive_rows.append(
        _CoupledEulerSample(
          x_m=0.0,
          y_m=0.0,
          theta_rad=atan2(velocity_v, velocity_u),
          mach=mach,
          gamma=gamma,
          static_pressure_Pa=pressure,
          density_kg_m3=density,
          temperature_K=temperature,
          velocity_u_m_s=velocity_u,
          velocity_v_m_s=velocity_v,
          total_pressure_Pa=total_pressure,
          entropy_proxy=entropy_proxy,
          entropy_production_fraction=None,
        )
      )
    ####
    for name in arrays:
      arrays[name] = tuple(
        float(getattr(sample, {
          'mach': 'mach',
          'static_pressure': 'static_pressure_Pa',
          'density': 'density_kg_m3',
          'temperature': 'temperature_K',
          'velocity_u': 'velocity_u_m_s',
          'velocity_v': 'velocity_v_m_s',
          'total_pressure': 'total_pressure_Pa',
          'entropy_proxy': 'entropy_proxy',
        }[name]))
        for sample in primitive_rows
      )
    ####
    self._centers = centers
    self._arrays = arrays
    self._primitive_rows = tuple(primitive_rows)
    self.cells = tuple(_CoupledEulerCellView(polygon) for polygon in polygons)
    self.nodes = tuple(sorted({point for polygon in polygons for point in polygon}))
    self.shock_boundary_points_m = tuple(
      _vector2('reconciliation shock point', point)
      for point in getattr(condition, 'shock_front_points_m', ())
    )
    self.ambient_boundary_points_m = tuple(
      _vector2('reconciliation ambient point', point)
      for point in getattr(condition, 'ambient_neighbor_points_m', ())
    )
    self.centerline_boundary_points_m = tuple(
      _vector2('reconciliation centerline point', point)
      for point in getattr(condition, 'centerline_neighbor_points_m', ())
    )
    self.centerline_boundary_states = tuple(
      self.state_at(point) for point in self.centerline_boundary_points_m
    )
    self.centerline_boundary_total_pressure_Pa = tuple(
      self.total_pressure_at(point) for point in self.centerline_boundary_points_m
    )
    self.physical_closure_verified = bool(
      getattr(result, 'physical_closure_verified', False)
    )
    self.state_sampling_available = True
    self.production_claim_allowed = bool(
      getattr(result, 'production_claim_allowed', False)
    )
  ####

  def _nearest_index(self, point: tuple[float, float]) -> int:
    return min(
      range(len(self._centers)),
      key=lambda index: (
        (self._centers[index][0] - point[0]) ** 2
        + (self._centers[index][1] - point[1]) ** 2,
        index,
      ),
    )
  ####

  def state_at(self, point: tuple[float, float]) -> _CoupledEulerSample:
    index = self._nearest_index(point)
    center = self._centers[index]
    sample = self._primitive_rows[index]
    return _CoupledEulerSample(
      x_m=center[0],
      y_m=center[1],
      theta_rad=sample.theta_rad,
      mach=sample.mach,
      gamma=sample.gamma,
      static_pressure_Pa=sample.static_pressure_Pa,
      density_kg_m3=sample.density_kg_m3,
      temperature_K=sample.temperature_K,
      velocity_u_m_s=sample.velocity_u_m_s,
      velocity_v_m_s=sample.velocity_v_m_s,
      total_pressure_Pa=sample.total_pressure_Pa,
      entropy_proxy=sample.entropy_proxy,
      entropy_production_fraction=None,
    )
  ####

  def total_pressure_at(self, point: tuple[float, float]) -> float:
    return self._arrays['total_pressure'][self._nearest_index(point)]
  ####
####


class _EntropyCharacteristicFieldView:
  """Adapt a bounded entropy-characteristic field to the MOC view protocol."""

  def __init__(self, field: object) -> None:
    raw_cells = tuple(getattr(field, 'cells', ()))
    polygons = tuple(
      tuple(_vector2('entropy-characteristic cell vertex', point) for point in getattr(cell, 'vertices_xr_m'))
      for cell in raw_cells
    )
    if not polygons or any(len(polygon) < 3 for polygon in polygons):
      raise ValueError(
        'entropy-characteristic visualization requires retained cell polygons'
      )
    ####
    self.cells = tuple(_CoupledEulerCellView(polygon) for polygon in polygons)
    self.nodes = tuple(getattr(field, 'nodes', ()))
    self.shock_boundary_points_m: tuple[Vector2, ...] = ()
    self.ambient_boundary_points_m: tuple[Vector2, ...] = ()
    boundary = tuple(getattr(field, 'continuation_boundary', ()))
    self.incoming_handoff_states = tuple(
      getattr(sample, 'state')
      for sample in boundary
      if hasattr(sample, 'state')
    )
    centerline_nodes = tuple(
      node for node in self.nodes
      if abs(float(getattr(getattr(node, 'state'), 'y_m'))) <= 1.0e-10
    )
    centerline_nodes = tuple(
      sorted(centerline_nodes, key=lambda node: float(getattr(node.state, 'x_m')))
    )
    self.centerline_boundary_points_m = tuple(
      (float(node.state.x_m), float(node.state.y_m))
      for node in centerline_nodes
    )
    self.centerline_boundary_states = tuple(node.state for node in centerline_nodes)
    self.centerline_boundary_total_pressure_Pa = tuple(
      float(node.total_pressure_Pa) for node in centerline_nodes
    )
    self.physical_closure_verified = bool(
      getattr(field, 'physical_closure_verified', False)
    )
    self.state_sampling_available = bool(
      getattr(field, 'state_sampling_available', False)
    )
    self.production_claim_allowed = bool(
      getattr(field, 'production_claim_allowed', False)
    )
    self._field = field
  ####

  def state_at(self, point: tuple[float, float]) -> object | None:
    sampler = getattr(self._field, 'state_at', None)
    return sampler(point) if callable(sampler) else None
  ####

  def total_pressure_at(self, point: tuple[float, float]) -> float | None:
    sampler = getattr(self._field, 'total_pressure_at', None)
    if not callable(sampler):
      return None
    ####
    value = sampler(point)
    return None if value is None else float(cast(float, value))
  ####
####


def _entropy_characteristic_field_from_result(result: object) -> object | None:
  """Return a view for an attachment's retained upstream characteristic field."""

  request = getattr(result, 'request', None)
  field = getattr(request, 'upstream_field', None)
  if field is None:
    placement = getattr(request, 'placement', None)
    if placement is not None:
      return _entropy_characteristic_field_from_result(placement)
    ####
  ####
  if field is None:
    transport = getattr(request, 'transport', None)
    if transport is not None:
      return _entropy_characteristic_field_from_result(transport)
    ####
  ####
  if field is None:
    return None
  ####
  if not all(
    hasattr(field, name)
    for name in ('cells', 'nodes', 'continuation_boundary', 'state_at')
  ):
    return None
  ####
  return _EntropyCharacteristicFieldView(field)
####


def _upstream_state_equation_field_from_result(result: object) -> object | None:
  """Return a view for a retained conservative/entropy interface strip."""

  if not all(
    hasattr(result, name)
    for name in (
      'cell_vertices_by_cell_m',
      'final_conservative_states_by_cell',
      'source_points_m',
      'target_boundary_entropy_log_residuals',
      'entropy_closed_target_profile',
    )
  ):
    return None
  ####
  return _UpstreamStateEquationFieldView(result)
####


def _physical_field_euler_reconciliation_from_result(
  result: object,
) -> object | None:
  """Return a field view for the front-aligned conservative consumer."""

  if not all(
    hasattr(result, name)
    for name in (
      'cell_vertices_by_cell_m',
      'cell_centers_m',
      'conservative_states_by_cell',
      'shock_front_condition',
    )
  ):
    return None
  ####
  return _PhysicalFieldEulerReconciliationView(result)
####


def _coupled_euler_field_from_result(result: object) -> object | None:
  if not hasattr(result, 'cell_vertices_by_cell_m'):
    return None
  ####
  if not getattr(result, 'cell_vertices_by_cell_m', ()):
    return None
  ####
  return _CoupledEulerFieldView(result)
####


def _moc_field_from_result(result: object) -> tuple[object | None, object]:
  """Find a retained planar field without requiring one concrete MOC wrapper."""

  upstream_state_equation = _upstream_state_equation_field_from_result(result)
  if upstream_state_equation is not None:
    return upstream_state_equation, result
  ####
  target_pressure_reconciliation = getattr(result, 'reconciliation', None)
  if target_pressure_reconciliation is not None:
    target_field = _physical_field_euler_reconciliation_from_result(
      target_pressure_reconciliation
    )
    if target_field is not None:
      return target_field, target_pressure_reconciliation
    ####
  ####
  attached_field = _entropy_characteristic_field_from_result(result)
  if attached_field is not None:
    return attached_field, result
  ####
  reconciled_field = _physical_field_euler_reconciliation_from_result(result)
  if reconciled_field is not None:
    return reconciled_field, result
  ####
  coupled_field = _coupled_euler_field_from_result(result)
  if coupled_field is not None:
    return coupled_field, result
  ####

  candidates: list[object] = []
  pending: list[object] = [result]
  seen_ids: set[int] = set()
  while pending:
    candidate = pending.pop(0)
    candidate_id = id(candidate)
    if candidate_id in seen_ids:
      continue
    ####
    seen_ids.add(candidate_id)
    candidates.append(candidate)
    for attribute in (
      'candidate_field',
      'physical_field',
      'final_physical_field',
      'final_source_strip',
      'initial_companion_field',
      'global_euler',
      'closure',
      'field',
      'selected_candidate',
      'source_closure',
      'final_closure',
      'conditioned_closure',
      'state_equation',
      'upstream_state_equation',
      'equation',
      'candidates',
      'reconciliation',
      'steps',
      'results',
      'measurement',
    ):
      nested_value = getattr(candidate, attribute, None)
      if nested_value is not None:
        if isinstance(nested_value, (tuple, list)):
          pending.extend(nested_value)
        else:
          pending.append(nested_value)
        ####
      ####
    ####
  ####
  for candidate in candidates:
    if all(hasattr(candidate, name) for name in ('cells', 'shock_boundary_points_m', 'ambient_boundary_points_m', 'centerline_boundary_points_m')):
      return candidate, result
    ####
  ####
  for candidate in candidates:
    if hasattr(candidate, 'cells') and hasattr(candidate, 'centerline_boundary_points_m'):
      return candidate, result
    ####
  ####
  return None, result
####


def _finite_path(value: object) -> tuple[Vector2, ...]:
  try:
    points = tuple(_vector2('MOC path point', point) for point in value)  # type: ignore[arg-type]
  except (TypeError, ValueError, IndexError) as error:
    raise ValueError('MOC boundary paths must contain finite 2-D points') from error
  ####
  return points
####


def _path3(path_id: str, semantic: str, points: Sequence[Sequence[float]]) -> ModelVisualPath | None:
  if len(points) < 2:
    return None
  ####
  return ModelVisualPath(path_id, semantic, tuple((float(point[0]), float(point[1]), 0.0) for point in points))
####


def _interpolated_y(points: Sequence[Vector2], x_value: float) -> float | None:
  candidates: list[float] = []
  for first, second in zip(points, points[1:]):
    x0, y0 = first
    x1, y1 = second
    lower = min(x0, x1) - 1.0e-12
    upper = max(x0, x1) + 1.0e-12
    if lower <= x_value <= upper:
      if abs(x1 - x0) <= 1.0e-14:
        candidates.extend((y0, y1))
      else:
        fraction = (x_value - x0) / (x1 - x0)
        candidates.append(y0 + fraction * (y1 - y0))
      ####
    ####
  ####
  return max((abs(value) for value in candidates), default=None)
####


def _interpolate_moc_series(
  x_values: Sequence[float],
  values: Sequence[float],
  target_x_values: Sequence[float],
) -> tuple[float, ...] | None:
  """Interpolate solver-owned MOC evidence without extrapolation."""

  if len(x_values) != len(values) or len(x_values) < 2:
    return None
  ####
  if any(
    not isfinite(float(value))
    for value in (*x_values, *values, *target_x_values)
  ):
    return None
  ####
  if any(
    right <= left
    for left, right in zip(x_values, x_values[1:])
  ):
    return None
  ####
  interpolated: list[float] = []
  for target in target_x_values:
    if target < x_values[0] - 1.0e-10 or target > x_values[-1] + 1.0e-10:
      return None
    ####
    if target <= x_values[0]:
      interpolated.append(float(values[0]))
      continue
    ####
    if target >= x_values[-1]:
      interpolated.append(float(values[-1]))
      continue
    ####
    for index, (left_x, right_x) in enumerate(zip(x_values, x_values[1:])):
      if left_x <= target <= right_x:
        fraction = (target - left_x) / (right_x - left_x)
        interpolated.append(
          float(values[index])
          + fraction * (float(values[index + 1]) - float(values[index]))
        )
        break
      ####
    else:
      return None
    ####
  ####
  return tuple(interpolated)
####


def _moc_solver_evidence(result: object) -> tuple[object | None, object | None]:
  """Find an exact shock curve and its owning global-Euler wrapper."""

  candidates: list[object] = [result]
  closure = getattr(result, 'closure', None)
  if closure is not None:
    candidates.append(closure)
  ####
  global_euler = getattr(result, 'global_euler', None)
  if global_euler is not None:
    candidates.append(global_euler)
  ####
  for candidate in tuple(candidates):
    nested_global_euler = getattr(candidate, 'global_euler', None)
    if nested_global_euler is not None:
      candidates.append(nested_global_euler)
    ####
  ####
  for candidate in tuple(candidates):
    physical_field = getattr(candidate, 'physical_field', None)
    if physical_field is not None:
      candidates.append(physical_field)
    ####
    final_physical_field = getattr(candidate, 'final_physical_field', None)
    if final_physical_field is not None:
      candidates.append(final_physical_field)
    ####
  ####
  shock_curve: object | None = None
  owner: object | None = None
  for candidate in candidates:
    curve = getattr(candidate, 'shock_boundary', None)
    if curve is not None and hasattr(curve, 'shock_points_m'):
      shock_curve = curve
      owner = candidate
      break
    ####
  ####
  return owner, shock_curve
####


def _moc_shock_front_condition(result: object) -> object | None:
  """Find a retained physical-field shock-front condition without guessing."""

  pending: list[object] = [result]
  seen_ids: set[int] = set()
  while pending:
    candidate = pending.pop(0)
    candidate_id = id(candidate)
    if candidate_id in seen_ids:
      continue
    ####
    seen_ids.add(candidate_id)
    if hasattr(candidate, 'shock_front_points_m') and hasattr(
      candidate,
      'independent_measurement',
    ):
      return candidate
    ####
    for attribute in (
      'physical_field_shock_front_condition',
      'shock_front_condition',
      'request',
      'closure',
      'global_euler',
      'physical_field',
      'field',
      'selected_candidate',
      'source_closure',
      'final_closure',
      'candidates',
      'reconciliation',
    ):
      nested = getattr(candidate, attribute, None)
      if nested is not None:
        if isinstance(nested, (tuple, list)):
          pending.extend(nested)
        else:
          pending.append(nested)
        ####
      ####
    ####
  ####
  return None
####


def _moc_solver_evidence_channels(
  result: object,
  centerline_x_values: Sequence[float],
) -> tuple[
  tuple[ModelVisualChannel, ...],
  dict[str, DiagnosticValue],
  tuple[str, ...],
]:
  """Expose exact shock-jump quantities when the result retained them.

  The standard bundle has no boundary-array channel type, so evidence is
  added to station channels only when every displayed station lies inside the
  retained shock sample domain.  Partial or malformed evidence is reported
  as unavailable rather than extrapolated or replaced with zero.
  """

  condition = _moc_shock_front_condition(result)
  condition_diagnostics: dict[str, DiagnosticValue] = {}
  condition_warnings: list[str] = []
  if condition is not None:
    status = getattr(condition, 'status', None)
    if status is not None:
      condition_diagnostics['shock_front_condition_status'] = str(
        getattr(status, 'value', status)
      )
    ####
    condition_points = getattr(condition, 'shock_front_points_m', ())
    condition_geometry_available = False
    try:
      condition_sample_count = len(condition_points)
    except TypeError:
      condition_sample_count = 0
    ####
    condition_diagnostics['shock_front_condition_sample_count'] = (
      condition_sample_count
    )
    for name in (
      'converged',
      'shock_front_verified',
      'ambient_neighbor_verified',
      'centerline_neighbor_verified',
      'continuation_section_verified',
      'coupled_inlet_profile_verified',
      'physical_closure_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      value = getattr(condition, name, None)
      if isinstance(value, bool):
        condition_diagnostics[f'shock_front_condition_{name}'] = value
      ####
    ####
    audit = getattr(condition, 'independent_measurement', None)
    if audit is not None:
      condition_diagnostics['shock_front_condition_audit_verified'] = bool(
        getattr(audit, 'converged', False)
      )
      for name in (
        'shock_front_jump_verified',
        'maximum_shock_front_jump_residual',
        'maximum_point_residual_m',
        'maximum_coupled_inlet_profile_residual_m',
      ):
        value = getattr(audit, name, None)
        if isinstance(value, bool):
          condition_diagnostics[f'shock_front_condition_{name}'] = value
        elif value is not None:
          try:
            numeric = float(value)
          except (TypeError, ValueError):
            continue
          ####
          if isfinite(numeric):
            condition_diagnostics[f'shock_front_condition_{name}'] = numeric
          ####
        ####
      ####
    ####
    try:
      condition_path = tuple(
        _vector2('physical-field shock-front condition point', point)
        for point in condition_points
      )
    except (TypeError, ValueError, IndexError):
      condition_warnings.append(
        'physical-field shock-front condition has invalid geometry and remains unavailable'
      )
    else:
      if len(condition_path) < 2:
        condition_warnings.append(
          'physical-field shock-front condition has fewer than two samples and remains unavailable'
        )
      elif any(
        right[0] <= left[0]
        for left, right in zip(condition_path, condition_path[1:])
      ):
        condition_warnings.append(
          'physical-field shock-front condition is not strictly ordered in x and remains unavailable'
        )
      else:
        condition_geometry_available = True
      ####
    ####
    condition_diagnostics['shock_front_condition_geometry_available'] = (
      condition_geometry_available
    )
  ####
  owner, curve = _moc_solver_evidence(result)
  if curve is None:
    return (), condition_diagnostics, tuple(condition_warnings)
  ####
  raw_points = getattr(curve, 'shock_points_m', ())
  try:
    points = tuple(_vector2('MOC shock evidence point', point) for point in raw_points)
  except (TypeError, ValueError, IndexError):
    return (
      (),
      condition_diagnostics,
      tuple(
        [
          *condition_warnings,
          'solver-owned shock evidence has invalid geometry and remains unavailable',
        ]
      ),
    )
  ####
  if len(points) < 2:
    return (
      (),
      condition_diagnostics,
      tuple(
        [
          *condition_warnings,
          'solver-owned shock evidence has fewer than two samples and remains unavailable',
        ]
      ),
    )
  ####
  x_values = tuple(point[0] for point in points)
  if any(right <= left for left, right in zip(x_values, x_values[1:])):
    return (
      (),
      condition_diagnostics,
      tuple(
        [
          *condition_warnings,
          'solver-owned shock evidence is not strictly ordered in x and remains unavailable',
        ]
      ),
    )
  ####
  diagnostics: dict[str, DiagnosticValue] = {
    'shock_boundary_sample_count': len(points),
  }
  diagnostics.update(condition_diagnostics)
  status = getattr(owner, 'status', None)
  if status is not None:
    diagnostics['global_euler_status'] = str(getattr(status, 'value', status))
  ####
  for name in (
    'converged',
    'physical_closure_verified',
    'source_frontier_verified',
    'incoming_handoff_verified',
    'production_claim_allowed',
  ):
    value = getattr(owner, name, None)
    if isinstance(value, bool):
      diagnostics[f'global_euler_{name}'] = value
    ####
  ####
  orientation = getattr(curve, 'orientation', None)
  if orientation is not None:
    diagnostics['shock_boundary_orientation'] = str(
      getattr(orientation, 'value', orientation)
    )
  ####
  raw_physical = getattr(owner, 'physical_field', None)
  if raw_physical is not None:
    entropy_residual = getattr(raw_physical, 'maximum_entropy_residual', None)
    if entropy_residual is not None and isfinite(float(entropy_residual)):
      diagnostics['maximum_entropy_residual'] = float(entropy_residual)
    ####
    physical_verified = getattr(raw_physical, 'physical_closure_verified', None)
    if isinstance(physical_verified, bool):
      diagnostics['ambient_physical_field_verified'] = physical_verified
    ####
  ####

  def series(name: str) -> tuple[float, ...] | None:
    raw = getattr(curve, name, None)
    if raw is None:
      return None
    ####
    try:
      values = tuple(float(value) for value in raw)
    except (TypeError, ValueError):
      return None
    ####
    if len(values) != len(points) or any(not isfinite(value) for value in values):
      return None
    ####
    return values
  ####

  raw_series: dict[str, tuple[float, ...] | None] = {
    'shock_height': tuple(abs(point[1]) for point in points),
    'shock_angle': series('shock_angles_rad'),
    'shock_beta': series('beta_rad'),
    'shock_turn': series('target_downstream_flow_angles_rad'),
    'shock_tangent_residual': series('tangent_residuals_rad'),
    'shock_jump_mass_residual': series('shock_jump_mass_residuals'),
    'shock_jump_momentum_residual': series('shock_jump_momentum_residuals'),
    'shock_jump_energy_residual': series('shock_jump_energy_residuals'),
  }
  upstream_static = series('upstream_static_pressure_Pa')
  downstream_static = series('downstream_static_pressure_Pa')
  upstream_total = series('upstream_total_pressure_Pa')
  downstream_total = series('downstream_total_pressure_Pa')
  if upstream_static is not None and downstream_static is not None and all(
    value > 0.0 for value in (*upstream_static, *downstream_static)
  ):
    raw_series['shock_static_pressure_ratio'] = tuple(
      downstream / upstream
      for upstream, downstream in zip(upstream_static, downstream_static, strict=True)
    )
  ####
  if upstream_total is not None and downstream_total is not None and all(
    value > 0.0 for value in (*upstream_total, *downstream_total)
  ):
    raw_series['shock_total_pressure_ratio'] = tuple(
      downstream / upstream
      for upstream, downstream in zip(upstream_total, downstream_total, strict=True)
    )
  ####
  jump_components = tuple(
    raw_series[name]
    for name in (
      'shock_jump_mass_residual',
      'shock_jump_momentum_residual',
      'shock_jump_energy_residual',
    )
  )
  if all(values is not None for values in jump_components):
    resolved_components = tuple(value for value in jump_components if value is not None)
    raw_series['shock_jump_residual'] = tuple(
      max(component[index] for component in resolved_components)
      for index in range(len(points))
    )
  ####

  channel_metadata = {
    'shock_height': (
      'absolute radial position of the solver-fitted shock boundary',
      'm',
    ),
    'shock_angle': ('solver-fitted shock tangent angle', 'rad'),
    'shock_beta': ('local oblique-shock wave angle', 'rad'),
    'shock_turn': ('downstream flow turn carried by the shock solve', 'rad'),
    'shock_static_pressure_ratio': (
      'downstream-to-upstream static pressure ratio across the shock',
      '1',
    ),
    'shock_total_pressure_ratio': (
      'downstream-to-upstream total pressure ratio across the shock',
      '1',
    ),
    'shock_tangent_residual': ('shock geometry tangent residual', 'rad'),
    'shock_jump_mass_residual': ('Rankine-Hugoniot mass-flux residual', '1'),
    'shock_jump_momentum_residual': ('Rankine-Hugoniot momentum residual', '1'),
    'shock_jump_energy_residual': ('Rankine-Hugoniot energy residual', '1'),
    'shock_jump_residual': ('maximum local Rankine-Hugoniot residual', '1'),
  }
  channels: list[ModelVisualChannel] = []
  missing: list[str] = []
  for channel_id, values in raw_series.items():
    if values is None:
      missing.append(channel_id)
      continue
    ####
    interpolated = _interpolate_moc_series(x_values, values, centerline_x_values)
    if interpolated is None:
      missing.append(channel_id)
      continue
    ####
    semantic, unit = channel_metadata[channel_id]
    channels.append(_section_channel(channel_id, semantic, unit, interpolated))
    diagnostics[f'{channel_id}_minimum'] = min(values)
    diagnostics[f'{channel_id}_maximum'] = max(values)
  ####
  warnings: list[str] = list(condition_warnings)
  if missing:
    warnings.append(
      'some solver-owned shock parameters were unavailable at every displayed '
      'station; missing values remain omitted rather than extrapolated or set to zero'
    )
  ####
  return tuple(channels), diagnostics, tuple(warnings)
####


def _moc_joint_feedback_residual_packet(
  result: object,
) -> tuple[tuple[str, ...], tuple[tuple[int, tuple[float, ...]], ...], bool]:
  """Read the retained joint-feedback packet without spatial inference.

  Aggregate residuals are indexed by feedback iteration rather than by the
  spatial section stations.  They therefore stay in diagnostics instead of
  being presented as a misleading spatial channel.  Invalid or incomplete
  vectors are omitted and reported to the caller; no scalar residual norm is
  expanded into missing component channels.
  """

  raw_channels = getattr(result, 'aggregate_residual_channels', ())
  try:
    channels = tuple(str(value) for value in raw_channels)
  except TypeError:
    return (), (), True
  ####
  if not channels or any(not value for value in channels):
    return (), (), True
  ####
  if len(set(channels)) != len(channels):
    return (), (), True
  ####
  iterations = getattr(result, 'iterations', ())
  try:
    raw_iterations = tuple(iterations)
  except TypeError:
    return channels, (), True
  ####
  retained: list[tuple[int, tuple[float, ...]]] = []
  incomplete = False
  for fallback_index, iteration in enumerate(raw_iterations):
    raw_vector = getattr(iteration, 'aggregate_residual_vector', ())
    try:
      vector = tuple(float(value) for value in raw_vector)
    except (TypeError, ValueError):
      incomplete = True
      continue
    ####
    if len(vector) != len(channels) or any(
      not isfinite(value) or value < 0.0 for value in vector
    ):
      incomplete = True
      continue
    ####
    raw_index = getattr(iteration, 'iteration_index', fallback_index)
    if isinstance(raw_index, bool):
      incomplete = True
      continue
    ####
    try:
      iteration_index = int(raw_index)
    except (TypeError, ValueError):
      incomplete = True
      continue
    ####
    retained.append((iteration_index, vector))
  ####
  if len(retained) != len(raw_iterations):
    incomplete = True
  ####
  return channels, tuple(retained), incomplete
####


def _moc_joint_feedback_shock_path(
  closure: object | None,
) -> tuple[Vector2, ...]:
  """Return one validated shock path from a retained feedback closure."""

  curve = getattr(getattr(closure, 'global_euler', None), 'shock_boundary', None)
  raw_points = getattr(curve, 'shock_points_m', ())
  try:
    points = tuple(_vector2('joint feedback shock point', point) for point in raw_points)
  except (TypeError, ValueError, IndexError):
    return ()
  ####
  if len(points) < 2 or any(
    right[0] <= left[0] for left, right in zip(points, points[1:])
  ):
    return ()
  ####
  return points
####


def _moc_visualization(
  result: object,
  *,
  frame_id: str,
  section_count: int,
  maximum_axial_extent_m: float | None,
) -> StandardizedModelVisualization:
  field_value, source = _moc_field_from_result(result)
  field: Any = field_value
  if field is None:
    raise ValueError('planar-MOC visualization requires a retained field with cells and boundaries')
  ####
  coupled_euler = isinstance(field, _CoupledEulerFieldView)
  reconciled_euler = isinstance(field, _PhysicalFieldEulerReconciliationView)
  upstream_state_equation = isinstance(field, _UpstreamStateEquationFieldView)
  target_pressure_detail = getattr(result, 'target_pressure_reconciliation', None)
  if target_pressure_detail is None:
    selected_candidate = getattr(result, 'selected_candidate', None)
    target_pressure_detail = getattr(
      selected_candidate,
      'target_pressure_reconciliation',
      None,
    )
  ####
  boundary_condition_operator = str(
    getattr(getattr(result, 'measurement', None), 'operator_id', '')
  )
  global_frontier_boundary_condition = bool(
    hasattr(result, 'target_boundary_condition_consumed')
    and hasattr(result, 'conditioned_closure')
  )
  global_frontier_boundary_condition_refinement = bool(
    boundary_condition_operator.startswith(
      'op.moc.reflected-domain.global-frontier-boundary-condition'
    )
  )
  global_frontier_target_refinement = bool(
    all(
      hasattr(result, name)
      for name in (
        'selected_closure',
        'refinement_brackets_verified',
        'target_match_verified',
      )
    )
    and hasattr(getattr(result, 'request', None), 'target_static_pressure_Pa')
    and not hasattr(result, 'target_pressure_reconciliation')
  )
  target_pressure_reconciliation = bool(
    not global_frontier_target_refinement
    and (
      getattr(result, 'target', None) is not None
      and getattr(result, 'reconciliation', None) is not None
      or all(
        hasattr(result, name)
        for name in (
          'target_match_verified',
          'target_coverage_verified',
          'target_consumption_verified',
        )
      )
      and hasattr(getattr(result, 'request', None), 'target_static_pressure_Pa')
    )
  )
  global_frontier_feedback = bool(
    all(
      hasattr(result, name)
      for name in (
        'final_closure',
        'target_consumption_verified',
        'fresh_global_solve_verified',
        'fidelity_isolation_verified',
      )
    )
    and hasattr(result, 'iterations')
  )
  global_coupled_boundary_condition_feedback = bool(
    all(
      hasattr(result, name)
      for name in (
        'base_target_lineage_verified',
        'target_composition_verified',
        'fresh_global_solve_attempted',
        'coordinate_residuals_verified',
        'entropy_residual_verified',
        'euler_residuals_verified',
      )
    )
    and hasattr(result, 'final_closure')
    and hasattr(result, 'iterations')
  )
  global_joint_state_frontier_feedback = bool(
    all(
      hasattr(result, name)
      for name in (
        'iterations',
        'frontier_chain_verified',
        'joint_solve_chain_verified',
        'aggregate_residual_chain_verified',
        'aggregate_residual_tolerance_verified',
        'aggregate_residual_descent_verified',
      )
    )
  )
  global_frontier_feedback = (
    global_frontier_feedback
    and not global_coupled_boundary_condition_feedback
    and not global_joint_state_frontier_feedback
  )
  cell_polygons: list[tuple[Vector2, ...]] = []
  all_points: list[Vector2] = []
  for cell in getattr(field, 'cells', ()):
    raw = getattr(cell, 'vertices_xr_m', None)
    if raw is None:
      continue
    ####
    polygon = tuple(_vector2('MOC cell vertex', point) for point in raw)
    if len(polygon) >= 3:
      cell_polygons.append(polygon)
      all_points.extend(polygon)
    ####
  ####
  if not cell_polygons:
    raise ValueError('planar-MOC field contains no finite cell polygons')
  ####

  production_fit_result = bool(
    hasattr(result, 'fitted_shock_points_m')
    and hasattr(result, 'candidate_field')
  )
  production_fit_path: tuple[Vector2, ...] = ()
  production_fit_overlay_warnings: list[str] = []
  if production_fit_result:
    try:
      production_fit_path = _finite_path(
        getattr(result, 'fitted_shock_points_m', ())
      )
    except ValueError:
      production_fit_overlay_warnings.append(
        'solver-generated production-fit shock path has invalid geometry and remains unavailable'
      )
    else:
      if len(production_fit_path) < 2:
        production_fit_overlay_warnings.append(
          'solver-generated production-fit shock path has fewer than two samples and remains unavailable'
        )
        production_fit_path = ()
      elif any(
        right[0] <= left[0]
        for left, right in zip(production_fit_path, production_fit_path[1:])
      ):
        production_fit_overlay_warnings.append(
          'solver-generated production-fit shock path is not strictly downstream ordered and remains unavailable'
        )
        production_fit_path = ()
      ####
    ####
  ####

  mixed_regime_reference = getattr(result, 'reference', None)
  if mixed_regime_reference is None and all(
    hasattr(result, name)
    for name in ('free_boundary_points_m', 'control_section')
  ):
    mixed_regime_reference = result
  ####
  mixed_regime_overlay_warnings: list[str] = []
  two_sided_visual_warnings: list[str] = []
  downstream_response_warnings: list[str] = []
  two_sided_field_iteration = bool(
    hasattr(result, 'records')
    and hasattr(result, 'final_physical_field')
    and hasattr(result, 'final_source_strip')
    and hasattr(result, 'fixed_point_converged')
  )
  two_sided_source_strip = (
    getattr(result, 'final_source_strip', None)
    if two_sided_field_iteration
    else None
  )
  if upstream_state_equation:
    boundary_specs = (
      (
        'moc-upstream-target-interface',
        'exact upstream state-equation target interface',
        getattr(field, 'target_boundary_points_m', ()),
      ),
      (
        'moc-upstream-source-offset',
        'exact global-field offset source boundary',
        getattr(field, 'source_boundary_points_m', ()),
      ),
      (
        'moc-upstream-strip-midline',
        'upstream state-equation interface-strip midline',
        getattr(field, 'centerline_boundary_points_m', ()),
      ),
    )
  else:
    boundary_specs = (
      ('moc-shock-boundary', 'fitted shock boundary', getattr(field, 'shock_boundary_points_m', ())),
      ('moc-ambient-boundary', 'ambient-pressure boundary', getattr(field, 'ambient_boundary_points_m', ())),
      ('moc-centerline-boundary', 'centerline reflection boundary', getattr(field, 'centerline_boundary_points_m', ())),
    )
  ####
  paths: list[ModelVisualPath] = []
  boundary_points: dict[str, tuple[Vector2, ...]] = {}
  for path_id, semantic, raw_points in boundary_specs:
    points = _finite_path(raw_points)
    if points:
      boundary_points[path_id] = points
      all_points.extend(points)
      path = _path3(path_id, semantic, points)
      if path is not None:
        paths.append(path)
      ####
    ####
  ####
  downstream_boundary_response = getattr(
    source,
    'downstream_boundary_response',
    None,
  )
  if downstream_boundary_response is not None:
    try:
      response_points = _finite_path(
        getattr(downstream_boundary_response, 'coupled_boundary_points_m', ())
      )
    except (TypeError, ValueError, IndexError):
      response_points = ()
      downstream_response_warnings.append(
        'coupled downstream overlap response has invalid geometry and remains unavailable'
      )
    ####
    response_path = _path3(
      'moc-coupled-downstream-boundary-response',
      (
        'retained coupled-Euler downstream boundary overlap response; '
        'geometric chord and physical flow-tangent channels remain '
        'research-only'
      ),
      response_points,
    )
    if response_path is not None:
      paths.append(response_path)
      all_points.extend(response_points)
    ####
    downstream_trace = getattr(source, 'downstream_boundary_trace', None)
    trace_points = tuple(
      getattr(sample, 'point_m')
      for sample in getattr(downstream_trace, 'samples', ())
    )
    try:
      trace_path_points = _finite_path(trace_points)
    except (TypeError, ValueError, IndexError):
      trace_path_points = ()
      downstream_response_warnings.append(
        'coupled downstream physical trace has invalid geometry and remains unavailable'
      )
    ####
    trace_path = _path3(
      'moc-coupled-downstream-physical-trace',
      (
        'solver-owned coupled-Euler downstream physical-state trace; '
        'flow-angle samples are not a canonical MOC boundary'
      ),
      trace_path_points,
    )
    if trace_path is not None:
      paths.append(trace_path)
      all_points.extend(trace_path_points)
    ####
  ####
  joint_feedback_path_warnings: list[str] = []
  if global_joint_state_frontier_feedback:
    for fallback_index, iteration in enumerate(
      tuple(getattr(result, 'iterations', ()))
    ):
      raw_index = getattr(iteration, 'iteration_index', fallback_index)
      if isinstance(raw_index, bool):
        raw_index = fallback_index
      ####
      try:
        iteration_index = int(raw_index)
      except (TypeError, ValueError):
        iteration_index = fallback_index
      ####
      for prefix, closure_name, semantic in (
        (
          'source',
          'source_closure',
          'source closure shock frontier for joint feedback iteration',
        ),
        (
          'next',
          'next_closure',
          'fresh next closure shock frontier for joint feedback iteration',
        ),
      ):
        points = _moc_joint_feedback_shock_path(
          getattr(iteration, closure_name, None)
        )
        if not points:
          if getattr(iteration, closure_name, None) is not None:
            joint_feedback_path_warnings.append(
              f'joint feedback {prefix} shock frontier for iteration '
              f'{iteration_index} has invalid or unavailable geometry'
            )
          ####
          continue
        ####
        path = _path3(
          f'moc-joint-state-frontier-feedback-{iteration_index}-{prefix}-shock',
          f'{semantic}; research-only and not a canonical free boundary',
          points,
        )
        if path is not None:
          paths.append(path)
          all_points.extend(points)
        ####
      ####
    ####
  ####
  if two_sided_source_strip is not None:
    try:
      terminal_trace = _finite_path(
        getattr(two_sided_source_strip, 'terminal_trace_points_m', ())
      )
    except (TypeError, ValueError, IndexError):
      terminal_trace = ()
      two_sided_visual_warnings.append(
        'two-sided terminal trace has invalid geometry and remains unavailable'
      )
    ####
    if len(terminal_trace) < 2:
      two_sided_visual_warnings.append(
        'two-sided terminal trace has fewer than two samples and remains unavailable'
      )
    else:
      terminal_path = _path3(
        'moc-two-sided-terminal-trace',
        (
          'retained open two-sided exact-Euler terminal characteristic trace; '
          'research-only and not a closed free boundary'
        ),
        terminal_trace,
      )
      if terminal_path is not None:
        paths.append(terminal_path)
        all_points.extend(terminal_trace)
      ####
    ####
  ####
  if global_frontier_boundary_condition or global_frontier_boundary_condition_refinement:
    target_detail: object | None = getattr(result, 'target', None)
    if target_detail is None:
      target_detail = getattr(result, 'request', None)
    ####
    if target_detail is None:
      steps = getattr(result, 'steps', ())
      if steps:
        first_result = getattr(steps[0], 'result', None)
        target_detail = getattr(first_result, 'target', None)
      ####
    ####
    if target_detail is None:
      case_results = getattr(result, 'results', ())
      if case_results:
        target_detail = getattr(case_results[0], 'request', None)
      ####
    ####
    try:
      target_points = _finite_path(
        getattr(target_detail, 'boundary_points_m', ())
      )
    except (TypeError, ValueError, IndexError):
      target_points = ()
    ####
    target_path = _path3(
      'moc-global-frontier-pressure-target',
      (
        'frontier pressure target geometry consumed by the research global '
        'source march; downstream ambient geometry remains solver-owned and '
        'canonical closure remains open'
        if bool(getattr(result, 'target_geometry_consumed', False))
        else
        'frontier pressure target geometry shown as a reference packet; '
        'the global solver owns the consumed boundary geometry'
      ),
      target_points,
    )
    if target_path is not None:
      paths.append(target_path)
      all_points.extend(target_points)
    ####
  ####
  shock_front_condition = _moc_shock_front_condition(result)
  if shock_front_condition is not None:
    try:
      condition_points = _finite_path(
        getattr(shock_front_condition, 'shock_front_points_m', ())
      )
    except ValueError:
      condition_points = ()
    ####
    if len(condition_points) >= 2 and all(
      right[0] > left[0]
      for left, right in zip(condition_points, condition_points[1:])
    ):
      condition_path = _path3(
        'moc-physical-field-shock-front',
        (
          'retained physical-field shock front condition; conservative jump '
          'audit status is reported in diagnostics; research-only'
        ),
        condition_points,
      )
      if condition_path is not None:
        paths.append(condition_path)
        all_points.extend(condition_points)
      ####
    ####
  ####
  if production_fit_path:
    path = _path3(
      'moc-production-fit-shock-boundary',
      'solver-generated shock-cell fit candidate boundary; research only',
      production_fit_path,
    )
    if path is not None:
      paths.append(path)
      all_points.extend(production_fit_path)
    ####
  ####
  if mixed_regime_reference is not None:
    overlay_specs = (
      (
        'moc-mixed-regime-supersonic-patch',
        'entropy-bearing supersonic patch entering the mixed-regime reference',
        tuple(
          getattr(sample, 'point_m')
          for sample in getattr(
            getattr(mixed_regime_reference, 'request', None),
            'supersonic_patch',
            (),
          )
        ),
      ),
      (
        'moc-mixed-regime-entropy-handoff',
        'retained shock-interface entropy handoff into the mixed-regime reference',
        tuple(
          getattr(sample, 'point_m')
          for sample in getattr(
            getattr(mixed_regime_reference, 'handoff', None),
            'samples',
            (),
          )
        ),
      ),
      (
        'moc-mixed-regime-control-section',
        'solver-owned mixed-regime control section',
        getattr(
          getattr(mixed_regime_reference, 'control_section', None),
          'points_m',
          (),
        ),
      ),
      (
        'moc-mixed-regime-free-boundary',
        'solver-owned variable-entropy/free-boundary reference',
        getattr(mixed_regime_reference, 'free_boundary_points_m', ()),
      ),
      (
        'moc-mixed-regime-perimeter',
        'closed scalar mixed-regime perimeter reference',
        getattr(
          getattr(mixed_regime_reference, 'boundary', None),
          'perimeter_points_m',
          (),
        ),
      ),
    )
    for path_id, semantic, raw_points in overlay_specs:
      try:
        points = _finite_path(raw_points)
      except ValueError:
        mixed_regime_overlay_warnings.append(
          f'{path_id} has invalid geometry and remains unavailable'
        )
        continue
      ####
      if len(points) < 2:
        mixed_regime_overlay_warnings.append(
          f'{path_id} has fewer than two samples and remains unavailable'
        )
        continue
      ####
      path = _path3(path_id, semantic, points)
      if path is not None:
        paths.append(path)
        all_points.extend(points)
      ####
    ####
    terminal_point = getattr(
      getattr(mixed_regime_reference, 'request', None),
      'terminal_point_m',
      None,
    )
    if terminal_point is None:
      terminal_point = getattr(
        getattr(mixed_regime_reference, 'perimeter_request', None),
        'terminal_point_m',
        None,
      )
    ####
    if terminal_point is not None:
      try:
        terminal = _vector2('mixed-regime terminal point', terminal_point)
      except (TypeError, ValueError, IndexError):
        mixed_regime_overlay_warnings.append(
          'mixed-regime terminal seam has invalid geometry and remains unavailable'
        )
      else:
        marker_half_length = max(
          1.0e-9,
          0.12 * max(
            (abs(point[1]) for point in all_points),
            default=1.0e-9,
          ),
        )
        marker = (
          (terminal[0] - marker_half_length, terminal[1]),
          (terminal[0] + marker_half_length, terminal[1]),
        )
        path = _path3(
          'moc-mixed-regime-terminal-seam',
          'terminal supersonic-to-subsonic seam; scalar reference only',
          marker,
        )
        if path is not None:
          paths.append(path)
          all_points.append(terminal)
        ####
      ####
    ####
  ####
  incoming_states = getattr(field, 'incoming_handoff_states', ())
  if len(incoming_states) >= 2:
    points = tuple((float(state.x_m), float(state.y_m)) for state in incoming_states)
    path = _path3('moc-incoming-frontier', 'retained incoming shock-cell frontier', points)
    if path is not None:
      paths.append(path)
      all_points.extend(points)
    ####
  ####

  placement_source = getattr(getattr(source, 'request', None), 'placement', None)
  if placement_source is None and hasattr(source, 'placement_verified'):
    placement_source = source
  ####
  placement_request = getattr(placement_source, 'request', None)
  placement_transport = getattr(placement_request, 'transport', None)
  transport_source = (
    placement_transport
    if placement_transport is not None
    and hasattr(placement_transport, 'samples')
    and hasattr(placement_transport, 'segments')
    else source
    if hasattr(source, 'samples') and hasattr(source, 'segments')
    else None
  )
  is_transonic_placement = bool(
    placement_source is not None
    and placement_transport is not None
    and hasattr(placement_source, 'intersection_point_m')
    and hasattr(placement_source, 'placement_verified')
  )
  is_transonic_interface = bool(
    is_transonic_placement
    and hasattr(source, 'interface_verified')
    and hasattr(source, 'upstream_sample')
    and hasattr(source, 'downstream_sample')
  )
  attachment_source = getattr(source, 'attachment', None)
  if attachment_source is None and transport_source is not None:
    attachment_source = getattr(transport_source, 'attachment', None)
  ####
  attachment_geometry = getattr(source, 'geometry', None)
  if attachment_geometry is None and attachment_source is not None:
    attachment_geometry = getattr(attachment_source, 'geometry', None)
  ####
  is_transonic_attachment = bool(
    attachment_geometry is not None
    and getattr(
      attachment_source if attachment_source is not None else source,
      'selected_node_index',
      None,
    ) is not None
  )
  is_transonic_transport = bool(
    transport_source is not None
    and hasattr(transport_source, 'bounded_transport_verified')
  )
  if is_transonic_transport:
    transport_samples = getattr(transport_source, 'samples', ())
    try:
      transport_points = tuple(
        _vector2(
          'transonic characteristic transport point',
          getattr(sample, 'point_m'),
        )
        for sample in transport_samples
      )
    except (TypeError, ValueError, IndexError, AttributeError):
      transport_points = ()
    ####
    transport_path = _path3(
      'moc-transonic-characteristic-transport',
      (
        'solver-owned bounded characteristic transport from the attached '
        'branch; no extrapolation and not global shock placement'
      ),
      transport_points,
    )
    if transport_path is not None:
      paths.append(transport_path)
      all_points.extend(transport_points)
    ####
  ####
  if is_transonic_placement:
    frontier_samples = getattr(placement_request, 'target_frontier', ())
    try:
      frontier_points = tuple(
        _vector2(
          'transonic placement frontier point',
          getattr(sample, 'point_m'),
        )
        for sample in frontier_samples
      )
    except (TypeError, ValueError, IndexError, AttributeError):
      frontier_points = ()
    ####
    frontier_path = _path3(
      'moc-transonic-placement-frontier',
      (
        'resolved planar-MOC neighboring frontier used for bounded '
        'transonic placement; not a global reflected closure'
      ),
      frontier_points,
    )
    if frontier_path is not None:
      paths.append(frontier_path)
      all_points.extend(frontier_points)
    ####
  ####
  transonic_geometry = getattr(source, 'transonic_shock_geometry', None)
  if transonic_geometry is None:
    transonic_geometry = getattr(source, 'shock_geometry', None)
  ####
  coupled_interface = (
    getattr(source, 'transonic_shock_interface', None)
    if coupled_euler
    else None
  )
  coupled_interface_profile = (
    getattr(source, 'transonic_shock_interface_profile', None)
    if coupled_euler
    else None
  )
  if coupled_interface_profile is not None:
    try:
      profile_points = tuple(
        _vector2(
          'coupled transonic shock-interface profile point',
          getattr(sample, 'point_m'),
        )
        for sample in getattr(coupled_interface_profile, 'downstream_samples', ())
      )
    except (TypeError, ValueError, IndexError, AttributeError) as error:
      raise ValueError(
        'coupled transonic shock-interface profile must contain finite '
        'downstream sample points'
      ) from error
    ####
    profile_path = _path3(
      'moc-coupled-transonic-shock-interface-profile',
      (
        'audited spatially varying shock-interface inlet profile consumed by '
        'the coupled field; interior placement remains unsupported'
      ),
      profile_points,
    )
    if profile_path is not None:
      paths.append(profile_path)
      all_points.extend(profile_points)
    ####
  ####
  if transonic_geometry is None and coupled_interface is not None:
    transonic_geometry = getattr(coupled_interface, 'shock_geometry', None)
  ####
  if transonic_geometry is None and is_transonic_attachment:
    transonic_geometry = attachment_geometry
  ####
  if transonic_geometry is not None:
    point = _vector2(
      'transonic shock geometry point',
      getattr(transonic_geometry, 'shock_point_m'),
    )
    normal_angle = _finite(
      'transonic shock geometry normal angle',
      getattr(transonic_geometry, 'shock_normal_angle_rad'),
    )
    marker_half_length = max(
      1.0e-9,
      0.25 * max(
        (abs(boundary[1]) for boundary in all_points),
        default=1.0e-9,
      ),
    )
    tangent_angle = normal_angle + 0.5 * pi
    marker = (
      (
        point[0] - marker_half_length * cos(tangent_angle),
        point[1] - marker_half_length * sin(tangent_angle),
      ),
      (
        point[0] + marker_half_length * cos(tangent_angle),
        point[1] + marker_half_length * sin(tangent_angle),
      ),
    )
    path = _path3(
      'moc-transonic-shock-branch',
      (
        (
          'solver-owned bounded transonic attachment and transport marker; '
          'not global placement'
          if is_transonic_transport
          else 'solver-owned bounded transonic field attachment marker; not global '
          'placement'
        )
        if is_transonic_attachment
        else 'caller-bound scalar transonic shock branch marker; not global placement'
      ),
      marker,
    )
    if path is not None:
      paths.append(path)
    ####
    if is_transonic_placement:
      placement_marker = _path3(
        'moc-transonic-placement-intersection',
        'solver-owned bounded transport/frontier intersection marker; not global shock placement',
        (
          (
            point[0] - marker_half_length * 0.45,
            point[1] - marker_half_length * 0.45,
          ),
          (
            point[0] + marker_half_length * 0.45,
            point[1] + marker_half_length * 0.45,
          ),
        ),
      )
      if placement_marker is not None:
        paths.append(placement_marker)
      ####
    ####
    if is_transonic_interface:
      normal_marker = _path3(
        'moc-transonic-shock-interface-normal',
        'solver-owned local shock-interface normal; not a global reflected closure',
        (
          (
            point[0] - marker_half_length * cos(normal_angle),
            point[1] - marker_half_length * sin(normal_angle),
          ),
          (
            point[0] + marker_half_length * cos(normal_angle),
            point[1] + marker_half_length * sin(normal_angle),
          ),
        ),
      )
      if normal_marker is not None:
        paths.append(normal_marker)
      ####
    ####
    if coupled_interface is not None:
      normal_marker = _path3(
        'moc-coupled-transonic-shock-interface-normal',
        (
          'audited shock-interface inlet handoff consumed by the coupled '
          'field; interior placement remains unsupported'
        ),
        (
          (
            point[0] - marker_half_length * cos(normal_angle),
            point[1] - marker_half_length * sin(normal_angle),
          ),
          (
            point[0] + marker_half_length * cos(normal_angle),
            point[1] + marker_half_length * sin(normal_angle),
          ),
        ),
      )
      if normal_marker is not None:
        paths.append(normal_marker)
      ####
    ####
    if is_transonic_attachment:
      node_marker = _path3(
        'moc-transonic-attachment-node',
        'selected upstream characteristic attachment node',
        (
          (point[0] - marker_half_length * 0.35, point[1]),
          (point[0] + marker_half_length * 0.35, point[1]),
        ),
      )
      if node_marker is not None:
        paths.append(node_marker)
      ####
    ####
  ####

  centerline = (
    boundary_points.get('moc-upstream-strip-midline', ())
    if upstream_state_equation
    else boundary_points.get('moc-centerline-boundary', ())
  )
  if len(centerline) < 2:
    x_values = sorted({point[0] for point in all_points})
    centerline = tuple((x_value, 0.0) for x_value in x_values)
  ####
  if len(centerline) < 2:
    raise ValueError('planar-MOC visualization requires at least two centerline stations')
  ####
  centerline = tuple(sorted(centerline, key=lambda point: point[0]))
  centerline = tuple(point for index, point in enumerate(centerline) if index == 0 or point[0] > centerline[index - 1][0] + 1.0e-12)
  if maximum_axial_extent_m is not None:
    limit = centerline[0][0] + _finite('maximum_axial_extent_m', maximum_axial_extent_m)
    centerline = tuple(point for point in centerline if point[0] <= limit + 1.0e-12)
  ####
  if len(centerline) < 2:
    raise ValueError('maximum_axial_extent_m leaves fewer than two MOC stations')
  ####
  if len(centerline) > section_count:
    centerline = tuple(centerline[index] for index in _sample_indices(len(centerline), section_count))
  ####
  radii: list[float] = []
  for point in centerline:
    candidates = [abs(other[1]) for other in all_points if abs(other[0] - point[0]) <= 1.0e-10]
    for path_points in boundary_points.values():
      interpolated = _interpolated_y(path_points, point[0])
      if interpolated is not None:
        candidates.append(interpolated)
      ####
    ####
    if not candidates:
      candidates = [abs(other[1]) for other in all_points]
    ####
    radii.append(max(1.0e-9, max(candidates, default=1.0e-9)))
  ####
  sections = tuple(
    VisualSection(
      arc_length_m=point[0] - centerline[0][0],
      center_m=(point[0], 0.0, 0.0),
      section_to_output_xyzw=_AXIAL_SECTION_QUATERNION,
      radius_major_m=radius,
      radius_minor_m=radius,
    )
    for point, radius in zip(centerline, radii, strict=True)
  )

  centerline_states = tuple(getattr(field, 'centerline_boundary_states', ()))
  centerline_pressures = tuple(getattr(field, 'centerline_boundary_total_pressure_Pa', ()))
  centerline_points = tuple(getattr(field, 'centerline_boundary_points_m', ()))
  state_by_x: list[tuple[float, Any, float | None]] = []
  if len(centerline_states) == len(centerline_points):
    for index, state in enumerate(centerline_states):
      pressure = centerline_pressures[index] if index < len(centerline_pressures) else None
      state_by_x.append((float(centerline_points[index][0]), state, None if pressure is None else float(pressure)))
    ####
  ####
  def sample_axis_state(x_value: float) -> tuple[Any | None, float | None]:
    if state_by_x:
      nearest = min(state_by_x, key=lambda item: abs(item[0] - x_value))
      return nearest[1], nearest[2]
    ####
    sampler = getattr(field, 'state_at', None)
    if callable(sampler):
      state = sampler((x_value, 0.0))
      pressure_sampler = getattr(field, 'total_pressure_at', None)
      pressure: Any = pressure_sampler((x_value, 0.0)) if callable(pressure_sampler) else None
      return state, None if pressure is None else float(pressure)
    ####
    return None, None
  ####
  axis_states = tuple(sample_axis_state(point[0]) for point in centerline)
  base_channels: list[ModelVisualChannel] = [
    _section_channel('core_radius_fraction', 'planar field envelope radius normalized by the maximum displayed radius', '1', _normalized(radii, zero_value=1.0)),
    _section_channel('opacity_weight', 'field coverage display weight', '1', tuple(1.0 for _ in radii)),
  ]
  optional_channels: list[ModelVisualChannel] = []
  mach_values = [float(getattr(state, 'mach')) for state, _pressure in axis_states if state is not None]
  theta_values = [float(getattr(state, 'theta_rad')) for state, _pressure in axis_states if state is not None]
  pressure_values = [pressure for _state, pressure in axis_states if pressure is not None]
  if len(mach_values) == len(centerline):
    optional_channels.append(_section_channel('mach', 'centerline MOC Mach number', '1', mach_values))
  ####
  if len(theta_values) == len(centerline):
    optional_channels.append(_section_channel('flow_angle', 'centerline MOC flow angle', 'rad', theta_values))
  ####
  if len(pressure_values) == len(centerline):
    optional_channels.append(_section_channel('total_pressure', 'centerline MOC total pressure', 'Pa', pressure_values))
  ####
  if upstream_state_equation:
    axis_samples = tuple(state for state, _pressure in axis_states)
    for channel_id, attribute, semantic, unit in (
      ('static_pressure', 'static_pressure_Pa', 'upstream strip reconstructed static pressure', 'Pa'),
      ('density', 'density_kg_m3', 'upstream strip conservative density', 'kg m^-3'),
      ('temperature', 'temperature_K', 'upstream strip reconstructed static temperature', 'K'),
      ('velocity_u', 'velocity_u_m_s', 'upstream strip streamwise velocity', 'm s^-1'),
      ('velocity_v', 'velocity_v_m_s', 'upstream strip transverse velocity', 'm s^-1'),
      ('entropy_proxy', 'entropy_proxy', 'upstream strip entropy proxy', '1'),
    ):
      values = tuple(
        float(getattr(state, attribute))
        for state in axis_samples
        if hasattr(state, attribute)
      )
      if len(values) == len(centerline):
        optional_channels.append(_section_channel(channel_id, semantic, unit, values))
      ####
    ####
  ####
  if coupled_euler:
    axis_samples = tuple(state for state, _pressure in axis_states)
    for channel_id, attribute, semantic, unit in (
      ('static_pressure', 'static_pressure_Pa', 'centerline static pressure', 'Pa'),
      ('density', 'density_kg_m3', 'centerline density', 'kg m^-3'),
      ('temperature', 'temperature_K', 'centerline static temperature', 'K'),
      ('velocity_u', 'velocity_u_m_s', 'centerline streamwise velocity', 'm s^-1'),
      ('velocity_v', 'velocity_v_m_s', 'centerline transverse velocity', 'm s^-1'),
      ('entropy_proxy', 'entropy_proxy', 'centerline entropy proxy', '1'),
    ):
      values = tuple(
        float(getattr(state, attribute))
        for state in axis_samples
        if hasattr(state, attribute)
      )
      if len(values) == len(centerline):
        optional_channels.append(
          _section_channel(channel_id, semantic, unit, values)
        )
      ####
    ####
    entropy_production_values = tuple(
      getattr(state, 'entropy_production_fraction', None)
      for state in axis_samples
    )
    if len(entropy_production_values) == len(centerline) and all(
      value is not None for value in entropy_production_values
    ):
      optional_channels.append(
        _section_channel(
          'entropy_production_fraction',
          'centerline entropy-production excess over the inlet envelope',
          '1',
          tuple(float(cast(float, value)) for value in entropy_production_values),
        )
      )
    ####
  ####
  if reconciled_euler:
    axis_samples = tuple(state for state, _pressure in axis_states)
    for channel_id, attribute, semantic, unit in (
      ('static_pressure', 'static_pressure_Pa', 'reconciled centerline static pressure', 'Pa'),
      ('density', 'density_kg_m3', 'reconciled centerline density', 'kg m^-3'),
      ('temperature', 'temperature_K', 'reconciled centerline static temperature', 'K'),
      ('velocity_u', 'velocity_u_m_s', 'reconciled centerline streamwise velocity', 'm s^-1'),
      ('velocity_v', 'velocity_v_m_s', 'reconciled centerline transverse velocity', 'm s^-1'),
      ('entropy_proxy', 'entropy_proxy', 'reconciled centerline entropy proxy', '1'),
    ):
      values = tuple(
        float(getattr(state, attribute))
        for state in axis_samples
        if hasattr(state, attribute)
      )
      if len(values) == len(centerline):
        optional_channels.append(_section_channel(channel_id, semantic, unit, values))
      ####
    ####
  ####
  solver_channels, solver_diagnostics, solver_warnings = (
    _moc_solver_evidence_channels(
      result,
      tuple(point[0] for point in centerline),
    )
  )
  channels = tuple(base_channels + optional_channels + list(solver_channels))

  field_channel_values: dict[str, list[Scalar]] = {
    'mach': [],
    'flow_angle': [],
    'static_pressure': [],
    'total_pressure': [],
  }
  if coupled_euler and 'entropy_production_fraction' in getattr(
    field,
    '_arrays',
    {},
  ):
    field_channel_values['entropy_production_fraction'] = []
  ####
  if upstream_state_equation:
    field_channel_values.update({
      'density': [],
      'temperature': [],
      'velocity_u': [],
      'velocity_v': [],
      'entropy_proxy': [],
      'mass_residual': [],
      'streamwise_momentum_residual': [],
      'transverse_momentum_residual': [],
      'energy_residual': [],
      'euler_residual': [],
      'target_entropy_log_residual': [],
      'target_cell_entropy_log_residual': [],
    })
  ####
  if coupled_euler:
    field_channel_values.update({
      'subsonic_mask': [],
      'near_sonic_mask': [],
      'supersonic_mask': [],
    })
  ####
  for cell_index, polygon in enumerate(cell_polygons):
    centroid = (
      sum(point[0] for point in polygon) / len(polygon),
      sum(point[1] for point in polygon) / len(polygon),
    )
    sampler = getattr(field, 'state_at', None)
    state: Any = sampler(centroid) if callable(sampler) else None
    total_pressure_sampler = getattr(field, 'total_pressure_at', None)
    total_pressure: Any = total_pressure_sampler(centroid) if callable(total_pressure_sampler) else None
    field_channel_values['mach'].append(None if state is None else float(getattr(state, 'mach')))
    field_channel_values['flow_angle'].append(None if state is None else float(getattr(state, 'theta_rad')))
    if state is None or total_pressure is None:
      field_channel_values['static_pressure'].append(None)
      field_channel_values['total_pressure'].append(None if total_pressure is None else float(total_pressure))
    else:
      pressure_ratio = (1.0 + 0.5 * (float(state.gamma) - 1.0) * float(state.mach) ** 2) ** (float(state.gamma) / (float(state.gamma) - 1.0))
      field_channel_values['static_pressure'].append(float(total_pressure) / pressure_ratio)
      field_channel_values['total_pressure'].append(float(total_pressure))
    ####
    if 'entropy_production_fraction' in field_channel_values:
      production = getattr(state, 'entropy_production_fraction', None)
      field_channel_values['entropy_production_fraction'].append(
        None if production is None else float(production)
      )
    ####
    if upstream_state_equation:
      for channel_id in (
        'density',
        'temperature',
        'velocity_u',
        'velocity_v',
        'entropy_proxy',
        'mass_residual',
        'streamwise_momentum_residual',
        'transverse_momentum_residual',
        'energy_residual',
        'euler_residual',
        'target_entropy_log_residual',
        'target_cell_entropy_log_residual',
      ):
        values = getattr(field, '_arrays', {}).get(channel_id, ())
        field_channel_values[channel_id].append(
          None
          if len(values) != len(cell_polygons)
          else float(values[cell_index])
        )
      ####
    ####
    if coupled_euler:
      mach = None if state is None else float(getattr(state, 'mach'))
      field_channel_values['subsonic_mask'].append(
        None
        if mach is None
        else float(mach < 1.0 - _NEAR_SONIC_MACH_HALF_WIDTH)
      )
      field_channel_values['near_sonic_mask'].append(
        None
        if mach is None
        else float(abs(mach - 1.0) <= _NEAR_SONIC_MACH_HALF_WIDTH)
      )
      field_channel_values['supersonic_mask'].append(
        None
        if mach is None
        else float(mach > 1.0 + _NEAR_SONIC_MACH_HALF_WIDTH)
      )
    ####
  ####
  if reconciled_euler:
    residual_rows = tuple(
      tuple(float(value) for value in row)
      for row in getattr(source, 'residual_channels_by_cell', ())
    )
    if len(residual_rows) == len(cell_polygons) and all(
      len(row) == 5 and all(isfinite(value) for value in row)
      for row in residual_rows
    ):
      field_channel_values.update({
        'mass_residual': [row[0] for row in residual_rows],
        'streamwise_momentum_residual': [row[1] for row in residual_rows],
        'transverse_momentum_residual': [row[2] for row in residual_rows],
        'energy_residual': [row[3] for row in residual_rows],
        'euler_residual': [row[4] for row in residual_rows],
      })
    ####
  ####
  field_channel_units = {
    'mach': '1',
    'flow_angle': 'rad',
    'static_pressure': 'Pa',
    'total_pressure': 'Pa',
  }
  field_channel_semantics = {
    'mach': 'cell-center sampled MOC Mach number',
    'flow_angle': 'cell-center sampled MOC flow angle',
    'static_pressure': 'cell-center isentropic static pressure',
    'total_pressure': 'cell-center carried total pressure',
  }
  if reconciled_euler:
    field_channel_units.update({
      'mass_residual': '1',
      'streamwise_momentum_residual': '1',
      'transverse_momentum_residual': '1',
      'energy_residual': '1',
      'euler_residual': '1',
    })
    field_channel_semantics.update({
      'mass_residual': 'cell-local normalized mass residual from the conservative reconciliation',
      'streamwise_momentum_residual': 'cell-local normalized streamwise momentum residual from the conservative reconciliation',
      'transverse_momentum_residual': 'cell-local normalized transverse momentum residual from the conservative reconciliation',
      'energy_residual': 'cell-local normalized energy residual from the conservative reconciliation',
      'euler_residual': 'cell-local maximum normalized conservative Euler residual',
    })
  ####
  if upstream_state_equation:
    field_channel_units.update({
      'density': 'kg m^-3',
      'temperature': 'K',
      'velocity_u': 'm s^-1',
      'velocity_v': 'm s^-1',
      'entropy_proxy': '1',
      'mass_residual': '1',
      'streamwise_momentum_residual': '1',
      'transverse_momentum_residual': '1',
      'energy_residual': '1',
      'euler_residual': '1',
      'target_entropy_log_residual': '1',
      'target_cell_entropy_log_residual': '1',
    })
    field_channel_semantics.update({
      'density': 'cell-center density reconstructed from the retained conservative state',
      'temperature': 'cell-center temperature reconstructed from the retained conservative state',
      'velocity_u': 'cell-center streamwise velocity reconstructed from the retained conservative state',
      'velocity_v': 'cell-center transverse velocity reconstructed from the retained conservative state',
      'entropy_proxy': 'cell-center entropy proxy reconstructed from the retained conservative state',
      'mass_residual': 'cell-local normalized mass residual from the upstream state equation',
      'streamwise_momentum_residual': 'cell-local normalized streamwise momentum residual from the upstream state equation',
      'transverse_momentum_residual': 'cell-local normalized transverse momentum residual from the upstream state equation',
      'energy_residual': 'cell-local normalized energy residual from the upstream state equation',
      'euler_residual': 'cell-local maximum normalized conservative Euler residual from the upstream state equation',
      'target_entropy_log_residual': 'cell-local log entropy ratio to the declared target entropy',
      'target_cell_entropy_log_residual': (
        'cell-local log entropy ratio reconstructed from the converged '
        'interior cell state; diagnostic, distinct from target-boundary '
        'consistency'
      ),
    })
  ####
  if 'entropy_production_fraction' in field_channel_values:
    field_channel_units['entropy_production_fraction'] = '1'
    field_channel_semantics['entropy_production_fraction'] = (
      'cell-center entropy-production excess over the inlet envelope; '
      'diagnostic and not a resolved-shock label'
    )
  ####
  if coupled_euler:
    for channel_id, semantic in (
      ('subsonic_mask', 'cell-center M < 0.95 display mask'),
      (
        'near_sonic_mask',
        'cell-center 0.95 <= M <= 1.05 display mask; diagnostic only',
      ),
      ('supersonic_mask', 'cell-center M > 1.05 display mask'),
    ):
      field_channel_units[channel_id] = '1'
      field_channel_semantics[channel_id] = semantic
    ####
  ####
  if upstream_state_equation:
    field_channel_semantics.update({
      'mach': 'upstream state-equation cell-center Mach number',
      'flow_angle': 'upstream state-equation cell-center flow angle',
      'static_pressure': 'upstream state-equation cell-center static pressure',
      'total_pressure': 'upstream state-equation cell-center total pressure',
    })
  ####
  moc_field = ModelVisualField(
    field_id=(
      'planar-moc-upstream-state-equation-cells'
      if upstream_state_equation
      else 'planar-moc-cells'
    ),
    semantic=(
      'retained upstream conservative/entropy interface-strip cells'
      if upstream_state_equation
      else 'retained planar characteristic field cells'
    ),
    polygons_xr_m=tuple(cell_polygons),
    channels={name: tuple(values) for name, values in field_channel_values.items()},
    channel_units=field_channel_units,
    channel_semantics=field_channel_semantics,
  )
  diagnostic_source = (
    getattr(field, '_result', source)
    if upstream_state_equation
    else source
  )
  gates = getattr(diagnostic_source, 'production_promotion_gates', {})
  diagnostics: dict[str, DiagnosticValue] = {
    'cell_count': len(cell_polygons),
    'node_count': len(getattr(field, 'nodes', ())),
    'physical_closure_verified': bool(getattr(diagnostic_source, 'physical_closure_verified', getattr(field, 'physical_closure_verified', False))),
    'state_sampling_available': bool(getattr(diagnostic_source, 'state_sampling_available', getattr(field, 'state_sampling_available', False))),
    'production_claim_allowed': bool(getattr(diagnostic_source, 'production_claim_allowed', False)),
  }
  if upstream_state_equation:
    diagnostics['upstream_state_equation_status'] = _status_value(
      diagnostic_source
    )
    diagnostics['upstream_state_equation_cell_count'] = len(cell_polygons)
    diagnostics['upstream_state_equation_target_boundary_sample_count'] = len(
      getattr(field, 'target_boundary_points_m', ())
    )
    diagnostics['upstream_state_equation_source_boundary_sample_count'] = len(
      getattr(field, 'source_boundary_points_m', ())
    )
    diagnostics['upstream_state_equation_residual_channel_count'] = len(
      getattr(diagnostic_source, 'residual_channels_by_cell', ())
    )
    diagnostics['upstream_state_equation_entropy_log_residual_count'] = len(
      getattr(diagnostic_source, 'target_boundary_entropy_log_residuals', ())
    )
    diagnostics['upstream_state_equation_target_cell_entropy_log_residual_count'] = len(
      getattr(diagnostic_source, 'target_cell_entropy_log_residuals', ())
    )
    for name in (
      'converged',
      'research_state_equation_consumed',
      'target_frame_verified',
      'source_field_lineage_verified',
      'global_field_sampled',
      'target_conservative_state_consumed',
      'entropy_target_consumed',
      'upstream_state_equation_consumed',
      'conservative_residuals_measured',
      'conservative_residuals_verified',
      'entropy_flux_verified',
      'canonical_free_boundary_verified',
      'global_coupling_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      value = getattr(diagnostic_source, name, None)
      if isinstance(value, bool):
        diagnostics[f'upstream_state_equation_{name}'] = value
      ####
    ####
    pseudo_iteration_count = getattr(
      diagnostic_source,
      'pseudo_iteration_count',
      None,
    )
    if isinstance(pseudo_iteration_count, int) and not isinstance(
      pseudo_iteration_count,
      bool,
    ):
      diagnostics['upstream_state_equation_pseudo_iteration_count'] = (
        pseudo_iteration_count
      )
    ####
    for name in (
      'maximum_conservative_euler_residual',
      'maximum_target_boundary_entropy_log_residual',
      'maximum_target_cell_entropy_log_residual',
      'maximum_entropy_flux_defect',
    ):
      value = getattr(diagnostic_source, name, None)
      if value is not None and isfinite(float(value)):
        diagnostics[f'upstream_state_equation_{name}'] = float(value)
      ####
    ####
    audit = getattr(diagnostic_source, 'audit', None)
    if audit is None:
      audit = getattr(diagnostic_source, 'state_equation_audit', None)
    ####
    if audit is not None:
      diagnostics['upstream_state_equation_audit_verified'] = bool(
        getattr(audit, 'converged', False)
      )
      operator_id = getattr(audit, 'operator_id', None)
      if isinstance(operator_id, str) and operator_id:
        diagnostics['upstream_state_equation_audit_operator'] = operator_id
      ####
    ####
  ####
  if target_pressure_reconciliation:
    target = getattr(target_pressure_detail, 'target', None)
    if target is None:
      target = getattr(result, 'target', None)
    ####
    if target is None:
      target = getattr(result, 'request', None)
    ####
    diagnostics['global_frontier_target_pressure_reconciliation'] = True
    diagnostics['global_frontier_target_pressure_target_consumed'] = bool(
      getattr(result, 'target_consumption_verified', False)
    )
    diagnostics['global_frontier_target_pressure_target_coverage_verified'] = bool(
      getattr(result, 'target_coverage_verified', False)
    )
    independent_audit_verified = getattr(
      result,
      'independent_audit_verified',
      None,
    )
    if isinstance(independent_audit_verified, bool):
      diagnostics[
        'global_frontier_target_pressure_independent_audit_verified'
      ] = independent_audit_verified
    ####
    target_count = getattr(target, 'sample_count', None)
    if target_count is None:
      target_count = len(getattr(target, 'target_x_stations_m', ()))
    ####
    if isinstance(target_count, int) and not isinstance(target_count, bool):
      diagnostics['global_frontier_target_pressure_station_count'] = target_count
    ####
    target_source = getattr(target, 'source_id', None)
    if isinstance(target_source, str) and target_source:
      diagnostics['global_frontier_target_pressure_source_id'] = target_source
    ####
    composition_verified = getattr(
      target_pressure_detail,
      'target_composition_verified',
      None,
    )
    if isinstance(composition_verified, bool):
      diagnostics['global_frontier_target_pressure_composition_verified'] = (
        composition_verified
      )
    ####
    consumed_target = getattr(target_pressure_detail, 'consumed_target', None)
    composition_mode = getattr(consumed_target, 'composition_mode', None)
    if isinstance(composition_mode, str) and composition_mode:
      diagnostics['global_frontier_target_pressure_consumed_target_mode'] = (
        composition_mode
      )
      diagnostics[
        'global_frontier_target_pressure_consumed_target_base_source_id'
      ] = getattr(consumed_target, 'composition_base_source_id', None)
      diagnostics[
        'global_frontier_target_pressure_consumed_target_overlay_source_id'
      ] = getattr(consumed_target, 'composition_overlay_source_id', None)
      diagnostics[
        'global_frontier_target_pressure_consumed_target_seam_pressure_jump_fraction'
      ] = getattr(
        consumed_target,
        'composition_seam_pressure_jump_fraction',
        None,
      )
    ####
  ####
  if global_frontier_feedback:
    diagnostics['global_frontier_feedback'] = True
    diagnostics['global_frontier_feedback_completed'] = bool(
      getattr(result, 'research_feedback_completed', False)
    )
    diagnostics['global_frontier_feedback_target_consumed'] = bool(
      getattr(result, 'target_consumption_verified', False)
    )
    diagnostics['global_frontier_feedback_fresh_global_solve_verified'] = bool(
      getattr(result, 'fresh_global_solve_verified', False)
    )
    diagnostics['global_frontier_feedback_iteration_count'] = len(
      getattr(result, 'iterations', ())
    )
  ####
  if global_coupled_boundary_condition_feedback:
    diagnostics['global_coupled_boundary_condition_feedback'] = True
    diagnostics['global_coupled_boundary_condition_feedback_completed'] = bool(
      getattr(result, 'research_feedback_completed', False)
    )
    diagnostics[
      'global_coupled_boundary_condition_feedback_downstream_response_verified'
    ] = bool(getattr(result, 'downstream_response_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_base_target_lineage_verified'
    ] = bool(getattr(result, 'base_target_lineage_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_target_composition_verified'
    ] = bool(getattr(result, 'target_composition_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_fresh_global_solve_attempted'
    ] = bool(getattr(result, 'fresh_global_solve_attempted', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_fresh_global_solve_verified'
    ] = bool(getattr(result, 'fresh_global_solve_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_target_coverage_verified'
    ] = bool(getattr(result, 'target_coverage_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_target_match_verified'
    ] = bool(getattr(result, 'target_match_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_target_residuals_finite_verified'
    ] = bool(getattr(result, 'target_residuals_finite_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_open_target_mismatch_allowed'
    ] = bool(getattr(result, 'open_target_mismatch_allowed', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_open_target_mismatch_accepted'
    ] = bool(getattr(result, 'open_target_mismatch_accepted', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_target_geometry_consumed'
    ] = bool(getattr(result, 'target_geometry_consumed', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_geometry_conditioning_verified'
    ] = bool(getattr(result, 'geometry_conditioning_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_pressure_residuals_verified'
    ] = bool(getattr(result, 'pressure_residuals_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_tangent_residuals_verified'
    ] = bool(getattr(result, 'tangent_residuals_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_entropy_residual_verified'
    ] = bool(getattr(result, 'entropy_residual_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_euler_residuals_verified'
    ] = bool(getattr(result, 'euler_residuals_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_negotiation_verified'
    ] = bool(getattr(result, 'frame_negotiation_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_coverage_verified'
    ] = bool(getattr(result, 'frame_coverage_verified', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_extension_required'
    ] = bool(getattr(result, 'frame_extension_required', False))
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_extension_verified'
    ] = bool(getattr(result, 'frame_extension_verified', False))
    feedback_iterations = tuple(getattr(result, 'iterations', ()))
    frame_negotiation = (
      None
      if not feedback_iterations
      else getattr(feedback_iterations[-1], 'frame_negotiation', None)
    )
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_status'
    ] = (
      None
      if frame_negotiation is None
      else getattr(getattr(frame_negotiation, 'status', None), 'value', None)
    )
    available_interval = (
      None
      if frame_negotiation is None
      else getattr(frame_negotiation, 'available_x_interval_m', None)
    )
    requested_interval = (
      None
      if frame_negotiation is None
      else getattr(frame_negotiation, 'requested_x_interval_m', None)
    )
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_available_x_min_m'
    ] = None if available_interval is None else available_interval[0]
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_available_x_max_m'
    ] = None if available_interval is None else available_interval[1]
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_requested_x_min_m'
    ] = None if requested_interval is None else requested_interval[0]
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_requested_x_max_m'
    ] = None if requested_interval is None else requested_interval[1]
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_extension_lower_m'
    ] = (
      None
      if frame_negotiation is None
      else getattr(frame_negotiation, 'extension_lower_m', None)
    )
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_extension_upper_m'
    ] = (
      None
      if frame_negotiation is None
      else getattr(frame_negotiation, 'extension_upper_m', None)
    )
    frame_extension = (
      None
      if not feedback_iterations
      else getattr(feedback_iterations[-1], 'frame_extension', None)
    )
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_extension_status'
    ] = (
      None
      if frame_extension is None
      else getattr(getattr(frame_extension, 'status', None), 'value', None)
    )
    diagnostics[
      'global_coupled_boundary_condition_feedback_frame_extension_station_count'
    ] = (
      0
      if frame_extension is None
      else len(getattr(frame_extension, 'extension_x_stations_m', ()))
    )
    diagnostics[
      'global_coupled_boundary_condition_feedback_iteration_count'
    ] = len(getattr(result, 'iterations', ()))
  ####
  if global_frontier_target_refinement:
    diagnostics['global_frontier_target_refinement'] = True
    diagnostics['global_frontier_target_refinement_completed'] = bool(
      getattr(result, 'research_refinement_completed', False)
    )
    diagnostics['global_frontier_target_refinement_target_consumed'] = bool(
      getattr(result, 'target_consumption_verified', False)
    )
    diagnostics['global_frontier_target_refinement_fresh_global_solve_verified'] = bool(
      getattr(result, 'fresh_global_solve_verified', False)
    )
    diagnostics['global_frontier_target_refinement_iteration_count'] = len(
      getattr(result, 'steps', ())
    )
  ####
  if global_frontier_boundary_condition:
    diagnostics['global_frontier_boundary_condition'] = True
    diagnostics['global_frontier_boundary_condition_consumed'] = bool(
      getattr(result, 'target_boundary_condition_consumed', False)
    )
    diagnostics['global_frontier_boundary_condition_geometry_solver_owned'] = bool(
      getattr(result, 'solver_owned_geometry_verified', False)
    )
    diagnostics['global_frontier_boundary_condition_target_geometry_consumed'] = bool(
      getattr(result, 'target_geometry_consumed', False)
    )
    diagnostics['global_frontier_boundary_condition_geometry_conditioning_verified'] = bool(
      getattr(result, 'geometry_conditioning_verified', False)
    )
    diagnostics['global_frontier_boundary_condition_target_match_verified'] = bool(
      getattr(result, 'target_match_verified', False)
    )
    diagnostics['global_frontier_boundary_condition_fidelity_isolation_verified'] = bool(
      getattr(result, 'fidelity_isolation_verified', False)
    )
  ####
  if global_frontier_boundary_condition_refinement:
    measurement = getattr(result, 'measurement', None)
    requested_sample_counts = (
      getattr(measurement, 'requested_sample_counts', ())
      if measurement is not None
      else ()
    )
    if requested_sample_counts:
      resolution_count = len(requested_sample_counts)
    else:
      resolution_count = max(
        (
          len(getattr(case_result, 'requested_sample_counts', ()))
          for case_result in getattr(result, 'results', ())
        ),
        default=0,
      )
    ####
    diagnostics['global_frontier_boundary_condition_refinement'] = True
    diagnostics[
      'global_frontier_boundary_condition_refinement_completed'
    ] = bool(getattr(measurement, 'converged', False))
    diagnostics[
      'global_frontier_boundary_condition_refinement_case_count'
    ] = int(
      len(getattr(result, 'cases', ()))
      if hasattr(result, 'cases')
      else 1
    )
    diagnostics[
      'global_frontier_boundary_condition_refinement_resolution_count'
    ] = int(resolution_count)
    diagnostics[
      'global_frontier_boundary_condition_refinement_target_consumed'
    ] = bool(getattr(measurement, 'target_consumption_verified', False))
    diagnostics[
      'global_frontier_boundary_condition_refinement_geometry_solver_owned'
    ] = bool(getattr(measurement, 'solver_owned_geometry_verified', False))
    diagnostics[
      'global_frontier_boundary_condition_refinement_fidelity_isolation_verified'
    ] = bool(getattr(measurement, 'fidelity_isolation_verified', False))
  ####
  if reconciled_euler:
    reconciliation_status = getattr(source, 'status', '')
    diagnostics['physical_field_euler_reconciliation_status'] = str(
      getattr(reconciliation_status, 'value', reconciliation_status)
    )
    for name in (
      'converged',
      'mesh_verified',
      'coupled_euler_field_verified',
      'shock_jump_verified',
      'ambient_boundary_verified',
      'centerline_boundary_verified',
      'conservative_euler_residuals_measured',
      'conservative_euler_residuals_verified',
      'physical_closure_verified',
      'global_coupling_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      value = getattr(source, name, None)
      if isinstance(value, bool):
        diagnostics[f'physical_field_euler_reconciliation_{name}'] = value
      ####
    ####
    for name in (
      'terminal_boundary_count',
      'shock_boundary_edge_count',
      'ambient_boundary_edge_count',
      'centerline_boundary_edge_count',
      'internal_edge_count',
      'pseudo_iteration_count',
    ):
      value = getattr(source, name, None)
      if isinstance(value, int) and not isinstance(value, bool):
        diagnostics[f'physical_field_euler_reconciliation_{name}'] = value
      ####
    ####
    for name in (
      'maximum_conservative_euler_residual',
      'maximum_shock_jump_residual',
      'maximum_ambient_pressure_residual_Pa',
      'maximum_ambient_normal_velocity_residual_m_s',
      'maximum_centerline_normal_velocity_residual_m_s',
    ):
      value = getattr(source, name, None)
      if value is not None and isfinite(float(value)):
        diagnostics[f'physical_field_euler_reconciliation_{name}'] = float(value)
      ####
    ####
    audit = getattr(source, 'independent_measurement', None)
    if audit is not None:
      diagnostics['physical_field_euler_reconciliation_audit_verified'] = bool(
        getattr(audit, 'converged', False)
      )
      diagnostics['physical_field_euler_reconciliation_audit_operator'] = str(
        getattr(audit, 'operator_id', '')
      )
    ####
  ####
  if production_fit_result:
    fit_status = getattr(source, 'status', '')
    diagnostics['production_fit_status'] = str(
      getattr(fit_status, 'value', fit_status)
    )
    diagnostics['production_fit_local_fit_verified'] = bool(
      getattr(source, 'local_fit_verified', False)
    )
    diagnostics['production_fit_chain_promotion_blocked'] = bool(
      getattr(source, 'chain_promotion_blocked', True)
    )
    diagnostics['production_fit_production_claim_allowed'] = bool(
      getattr(source, 'production_claim_allowed', False)
    )
    diagnostics['production_fit_physical_length_accepted'] = False
    diagnostics['production_fit_solver_shock_path_sample_count'] = len(
      production_fit_path
    )
    if len(production_fit_path) >= 2:
      diagnostics['production_fit_solver_shock_axial_span_m'] = (
        production_fit_path[-1][0] - production_fit_path[0][0]
      )
    ####
    start_x = getattr(source, 'start_x_m', None)
    end_x = getattr(source, 'end_x_m', None)
    if start_x is not None and end_x is not None:
      if isfinite(float(start_x)) and isfinite(float(end_x)):
        diagnostics['production_fit_requested_start_x_m'] = float(start_x)
        diagnostics['production_fit_requested_end_x_m'] = float(end_x)
        diagnostics['production_fit_requested_axial_length_m'] = (
          float(end_x) - float(start_x)
        )
      ####
    ####
  ####
  if mixed_regime_reference is not None:
    reference_status = getattr(mixed_regime_reference, 'status', '')
    diagnostics['mixed_regime_reference_status'] = str(
      getattr(reference_status, 'value', reference_status)
    )
    diagnostics['mixed_regime_reference_model'] = str(
      getattr(mixed_regime_reference, 'model', 'unavailable')
    )
    for name in (
      'converged',
      'reference_verified',
      'solver_owned_reference_verified',
      'source_streamline_mapping_verified',
      'entropy_transport_verified',
      'continuity_verified',
      'free_boundary_condition_verified',
      'field_topology_verified',
      'canonical_free_boundary_verified',
      'canonical_euler_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      value = getattr(mixed_regime_reference, name, None)
      if isinstance(value, bool):
        diagnostics[f'mixed_regime_reference_{name}'] = value
      ####
    ####
    for name in (
      'axial_station_count',
      'transverse_station_count',
      'iteration_count',
    ):
      value = getattr(mixed_regime_reference, name, None)
      if isinstance(value, int) and not isinstance(value, bool):
        diagnostics[f'mixed_regime_reference_{name}'] = value
      ####
    ####
    for name in (
      'maximum_free_boundary_pressure_residual_Pa',
      'maximum_free_boundary_tangent_residual_rad',
      'maximum_continuity_residual',
      'maximum_entropy_advection_residual',
      'maximum_conservative_euler_residual',
      'maximum_mass_flow_residual',
      'outlet_height_m',
    ):
      value = getattr(mixed_regime_reference, name, None)
      if value is not None and isfinite(float(value)):
        diagnostics[f'mixed_regime_reference_{name}'] = float(value)
      ####
    ####
    diagnostics['mixed_regime_reference_free_boundary_sample_count'] = int(
      len(getattr(mixed_regime_reference, 'free_boundary_points_m', ()))
    )
    diagnostics['mixed_regime_reference_control_section_sample_count'] = int(
      len(
        getattr(
          getattr(mixed_regime_reference, 'control_section', None),
          'points_m',
          (),
        )
      )
    )
    diagnostics['mixed_regime_reference_overlay_path_count'] = int(
      sum(
        1
        for path in paths
        if path.path_id.startswith('moc-mixed-regime-')
      )
    )
  ####
  if is_transonic_transport:
    transport_status = getattr(transport_source, 'status', '')
    diagnostics['moc_transonic_transport_status'] = str(
      getattr(transport_status, 'value', transport_status)
    )
    diagnostics['moc_transonic_transport_verified'] = bool(
      getattr(transport_source, 'bounded_transport_verified', False)
    )
    diagnostics['moc_transonic_transport_termination'] = str(
      getattr(
        getattr(transport_source, 'termination', ''),
        'value',
        getattr(transport_source, 'termination', ''),
      )
    )
    diagnostics['moc_transonic_transport_sample_count'] = int(
      len(getattr(transport_source, 'samples', ()))
    )
    diagnostics['moc_transonic_transport_segment_count'] = int(
      len(getattr(transport_source, 'segments', ()))
    )
    for name in (
      'maximum_geometry_residual',
      'maximum_compatibility_residual',
      'maximum_pressure_residual',
    ):
      value = getattr(transport_source, name, None)
      if value is not None and isfinite(float(value)):
        diagnostics[f'moc_transonic_transport_{name}'] = float(value)
      ####
    ####
    first_unavailable = getattr(transport_source, 'first_unavailable_point_m', None)
    if first_unavailable is not None:
      diagnostics['moc_transonic_transport_first_unavailable_x_m'] = float(
        first_unavailable[0]
      )
      diagnostics['moc_transonic_transport_first_unavailable_y_m'] = float(
        first_unavailable[1]
      )
    ####
  ####
  if is_transonic_placement:
    placement_status = getattr(placement_source, 'status', '')
    diagnostics['moc_transonic_placement_status'] = str(
      getattr(placement_status, 'value', placement_status)
    )
    diagnostics['moc_transonic_placement_verified'] = bool(
      getattr(placement_source, 'placement_verified', False)
    )
    diagnostics['moc_transonic_placement_frontier_kind'] = str(
      getattr(
        getattr(placement_request, 'frontier_kind', ''),
        'value',
        getattr(placement_request, 'frontier_kind', ''),
      )
    )
    diagnostics['moc_transonic_placement_frontier_fidelity'] = str(
      getattr(
        getattr(placement_request, 'frontier_fidelity', ''),
        'value',
        getattr(placement_request, 'frontier_fidelity', ''),
      )
    )
    diagnostics['moc_transonic_placement_frontier_sample_count'] = int(
      len(getattr(placement_request, 'target_frontier', ()))
    )
    for name in (
      'transport_segment_index',
      'frontier_segment_index',
    ):
      value = getattr(placement_source, name, None)
      if value is not None:
        diagnostics[f'moc_transonic_placement_{name}'] = int(value)
      ####
    ####
    for name in (
      'transport_fraction',
      'frontier_fraction',
      'state_seam_residual',
      'pressure_seam_residual',
    ):
      value = getattr(placement_source, name, None)
      if value is not None and isfinite(float(value)):
        diagnostics[f'moc_transonic_placement_{name}'] = float(value)
      ####
    ####
    diagnostics['moc_transonic_placement_physical_closure_verified'] = bool(
      getattr(placement_source, 'physical_closure_verified', False)
    )
    diagnostics['moc_transonic_placement_chain_promotion_blocked'] = bool(
      getattr(placement_source, 'chain_promotion_blocked', True)
    )
    diagnostics['moc_transonic_placement_production_claim_allowed'] = bool(
      getattr(placement_source, 'production_claim_allowed', False)
    )
  ####
  if is_transonic_interface:
    interface_status = getattr(source, 'status', '')
    diagnostics['moc_transonic_interface_status'] = str(
      getattr(interface_status, 'value', interface_status)
    )
    diagnostics['moc_transonic_interface_verified'] = bool(
      getattr(source, 'interface_verified', False)
    )
    diagnostics['moc_transonic_interface_physical_closure_verified'] = bool(
      getattr(source, 'physical_closure_verified', False)
    )
    diagnostics['moc_transonic_interface_chain_promotion_blocked'] = bool(
      getattr(source, 'chain_promotion_blocked', True)
    )
    diagnostics['moc_transonic_interface_production_claim_allowed'] = bool(
      getattr(source, 'production_claim_allowed', False)
    )
    for prefix, sample_name in (
      ('upstream', 'upstream_sample'),
      ('downstream', 'downstream_sample'),
    ):
      sample = getattr(source, sample_name, None)
      if sample is None:
        continue
      ####
      for name in (
        'mach',
        'flow_angle_rad',
        'static_pressure_Pa',
        'total_pressure_Pa',
        'gamma',
      ):
        value = getattr(sample, name, None)
        if value is not None and isfinite(float(value)):
          diagnostics[f'moc_transonic_interface_{prefix}_{name}'] = float(value)
        ####
      ####
    ####
    for name in (
      'placement_verified',
      'geometry_verified',
      'upstream_lineage_verified',
      'downstream_state_verified',
    ):
      diagnostics[f'moc_transonic_interface_{name}'] = bool(
        getattr(source, name, False)
      )
    ####
    audit = getattr(source, 'independent_measurement', None)
    if audit is not None:
      diagnostics['moc_transonic_interface_audit_verified'] = bool(
        getattr(audit, 'converged', False)
      )
    ####
  ####
  if coupled_euler:
    request = getattr(source, 'request', None)
    source_closure_fingerprint = getattr(
      request,
      'source_closure_fingerprint',
      None,
    )
    if isinstance(source_closure_fingerprint, str) and source_closure_fingerprint:
      diagnostics['coupled_euler_source_closure_fingerprint'] = (
        source_closure_fingerprint
      )
    ####
    for name in (
      'coupled_euler_field_verified',
      'free_boundary_condition_verified',
      'entropy_transport_verified',
      'conservative_euler_residuals_measured',
      'conservative_euler_residuals_verified',
      'chain_promotion_blocked',
      'canonical_free_boundary_verified',
      'canonical_euler_verified',
      'external_validation_verified',
      'production_claim_allowed',
    ):
      value = getattr(source, name, None)
      if isinstance(value, bool):
        diagnostics[f'coupled_euler_{name}'] = value
      ####
    ####
    for name in (
      'maximum_conservative_euler_residual',
      'maximum_free_boundary_pressure_residual_Pa',
      'maximum_free_boundary_normal_velocity_residual_fraction',
      'maximum_shape_residual_m',
      'maximum_entropy_transport_residual',
      'maximum_entropy_production_fraction',
    ):
      value = getattr(source, name, None)
      if value is not None and isfinite(float(value)):
        diagnostics[f'coupled_euler_{name}'] = float(value)
      ####
    ####
    diagnostics['coupled_euler_pseudo_iteration_count'] = int(
      getattr(source, 'pseudo_iteration_count', 0)
    )
    diagnostics['coupled_euler_shape_iteration_count'] = int(
      getattr(source, 'shape_iteration_count', 0)
    )
    downstream_response = getattr(source, 'downstream_boundary_response', None)
    if downstream_response is not None:
      response_status = getattr(downstream_response, 'status', '')
      diagnostics['coupled_euler_downstream_response_status'] = str(
        getattr(response_status, 'value', response_status)
      )
      for name in (
        'overlap_coverage_verified',
        'residuals_verified',
        'flow_tangent_response_verified',
        'converged',
      ):
        value = getattr(downstream_response, name, None)
        if isinstance(value, bool):
          diagnostics[f'coupled_euler_downstream_response_{name}'] = value
        ####
      ####
      for name in (
        'maximum_coordinate_residual_m',
        'maximum_tangent_residual_rad',
        'maximum_flow_tangent_offset_rad',
        'maximum_pressure_residual_Pa',
        'maximum_normal_velocity_residual_m_s',
      ):
        value = getattr(downstream_response, name, None)
        if value is not None and isfinite(float(value)):
          diagnostics[f'coupled_euler_downstream_response_{name}'] = float(value)
        ####
      ####
      flow_tangent_source = getattr(
        downstream_response,
        'flow_tangent_response_source',
        None,
      )
      if flow_tangent_source is not None:
        diagnostics['coupled_euler_downstream_response_flow_tangent_source'] = str(
          flow_tangent_source
        )
      ####
      trace = getattr(source, 'downstream_boundary_trace', None)
      if trace is not None:
        diagnostics['coupled_euler_downstream_trace_status'] = str(
          getattr(
            getattr(trace, 'status', ''),
            'value',
            getattr(trace, 'status', ''),
          )
        )
        diagnostics['coupled_euler_downstream_trace_sample_count'] = int(
          len(getattr(trace, 'samples', ()))
        )
      ####
    ####
    diagnostics['coupled_euler_near_sonic_mach_half_width'] = (
      _NEAR_SONIC_MACH_HALF_WIDTH
    )
    pressure_budget = getattr(source, 'subsonic_pressure_budget', None)
    if pressure_budget is not None:
      budget_status = getattr(pressure_budget, 'status', '')
      diagnostics['coupled_euler_subsonic_pressure_budget_status'] = str(
        getattr(budget_status, 'value', budget_status)
      )
      diagnostics['coupled_euler_subsonic_pressure_budget_reachable'] = bool(
        getattr(pressure_budget, 'reachable_without_additional_entropy', False)
      )
      for name in (
        'target_static_pressure_Pa',
        'reference_total_pressure_Pa',
        'subsonic_static_pressure_lower_bound_Pa',
        'subsonic_static_pressure_upper_bound_Pa',
        'total_pressure_compatibility_ratio',
        'minimum_additional_total_pressure_loss_fraction',
      ):
        value = getattr(pressure_budget, name, None)
        if value is not None and isfinite(float(value)):
          diagnostics[f'coupled_euler_pressure_budget_{name}'] = float(value)
        ####
      ####
    ####
    control_section_compatibility = getattr(
      source,
      'control_section_compatibility',
      None,
    )
    if control_section_compatibility is not None:
      compatibility_status = getattr(
        control_section_compatibility,
        'status',
        '',
      )
      diagnostics['coupled_euler_control_section_seam_status'] = str(
        getattr(compatibility_status, 'value', compatibility_status)
      )
      diagnostics['coupled_euler_control_section_seam_matched'] = bool(
        getattr(control_section_compatibility, 'pressure_seam_matched', False)
      )
      for name in (
        'control_section_outer_static_pressure_Pa',
        'control_section_outer_total_pressure_Pa',
        'control_section_outer_mach',
        'target_minus_control_section_pressure_Pa',
        'absolute_pressure_jump_Pa',
        'absolute_pressure_jump_fraction',
      ):
        value = getattr(control_section_compatibility, name, None)
        if value is not None and isfinite(float(value)):
          diagnostics[f'coupled_euler_{name}'] = float(value)
        ####
      ####
      diagnostics['coupled_euler_transition_requires_supersonic_upstream'] = (
        bool(
          getattr(
            control_section_compatibility,
            'transition_requires_supersonic_upstream',
            False,
          )
        )
      )
    ####
    transition = getattr(source, 'transonic_transition', None)
    if transition is not None:
      transition_status = getattr(transition, 'status', '')
      diagnostics['coupled_euler_transonic_transition_status'] = str(
        getattr(transition_status, 'value', transition_status)
      )
      for name in (
        'sonic_static_pressure_Pa',
        'required_upstream_mach',
        'upstream_static_pressure_Pa',
        'downstream_static_pressure_Pa',
        'downstream_mach',
        'downstream_total_pressure_Pa',
        'total_pressure_ratio',
        'entropy_increase_JpkgK',
        'pressure_residual_Pa',
      ):
        value = getattr(transition, name, None)
        if value is not None and isfinite(float(value)):
          diagnostics[f'coupled_euler_transonic_{name}'] = float(value)
        ####
      ####
      shock_state = getattr(transition, 'shock_state', None)
      diagnostics['coupled_euler_transonic_shock_state_available'] = bool(
        shock_state is not None
      )
      if shock_state is not None:
        for name in (
          'upstream_static_temperature_K',
          'downstream_static_temperature_K',
          'upstream_density_kg_m3',
          'downstream_density_kg_m3',
          'upstream_sound_speed_m_s',
          'downstream_sound_speed_m_s',
          'upstream_speed_m_s',
          'downstream_speed_m_s',
        ):
          value = getattr(shock_state, name, None)
          if value is not None and isfinite(float(value)):
            diagnostics[f'coupled_euler_transonic_shock_state_{name}'] = float(value)
          ####
        ####
      ####
      transition_audit = getattr(source, 'transonic_transition_audit', None)
      if transition_audit is not None:
        diagnostics['coupled_euler_transonic_shock_state_verified'] = bool(
          getattr(transition_audit, 'shock_state_verified', False)
        )
        diagnostics[
          'coupled_euler_transonic_shock_state_conservation_verified'
        ] = bool(
          getattr(transition_audit, 'shock_state_conservation_verified', False)
        )
        for name in (
          'shock_state_mass_flux_residual',
          'shock_state_momentum_flux_residual',
          'shock_state_energy_flux_residual',
        ):
          value = getattr(transition_audit, name, None)
          if value is not None and isfinite(float(value)):
            diagnostics[f'coupled_euler_transonic_{name}'] = float(value)
          ####
        ####
      ####
    ####
    frontier_compatibility = getattr(
      source,
      'transonic_frontier_compatibility',
      None,
    )
    if frontier_compatibility is not None:
      frontier_status = getattr(frontier_compatibility, 'status', '')
      diagnostics[
        'coupled_euler_transonic_frontier_compatibility_status'
      ] = str(getattr(frontier_status, 'value', frontier_status))
      diagnostics[
        'coupled_euler_transonic_frontier_state_compatible'
      ] = bool(getattr(frontier_compatibility, 'frontier_state_compatible', False))
      for name in (
        'transition_required',
        'frontier_sample_count',
        'frontier_downstream_mach_min',
        'frontier_downstream_mach_max',
        'matching_sample_count',
        'nearest_sample_index',
        'nearest_mach_residual',
        'nearest_static_pressure_residual_fraction',
        'nearest_total_pressure_residual_fraction',
      ):
        value = getattr(frontier_compatibility, name, None)
        if isinstance(value, bool):
          diagnostics[f'coupled_euler_transonic_frontier_{name}'] = value
        elif isinstance(value, int):
          diagnostics[f'coupled_euler_transonic_frontier_{name}'] = value
        elif value is not None and isfinite(float(value)):
          diagnostics[f'coupled_euler_transonic_frontier_{name}'] = float(value)
        ####
      ####
      nearest_point = getattr(frontier_compatibility, 'nearest_sample_point_m', None)
      if nearest_point is not None:
        diagnostics[
          'coupled_euler_transonic_frontier_nearest_sample_x_m'
        ] = float(nearest_point[0])
        diagnostics[
          'coupled_euler_transonic_frontier_nearest_sample_y_m'
        ] = float(nearest_point[1])
      ####
    ####
    shock_state_compatibility = getattr(
      source,
      'transonic_shock_state_compatibility',
      None,
    )
    if shock_state_compatibility is not None:
      shock_state_status = getattr(shock_state_compatibility, 'status', '')
      diagnostics[
        'coupled_euler_transonic_shock_state_compatibility_status'
      ] = str(getattr(shock_state_status, 'value', shock_state_status))
      diagnostics[
        'coupled_euler_transonic_shock_state_frontier_compatible'
      ] = bool(
        getattr(shock_state_compatibility, 'frontier_state_compatible', False)
      )
      for name in (
        'transition_required',
        'frontier_sample_count',
        'frontier_downstream_mach_min',
        'frontier_downstream_mach_max',
        'matching_sample_count',
        'nearest_sample_index',
        'required_upstream_mach',
        'expected_downstream_mach',
        'expected_downstream_static_pressure_Pa',
        'expected_downstream_total_pressure_Pa',
        'nearest_mach_residual',
        'nearest_static_pressure_residual_fraction',
        'nearest_total_pressure_residual_fraction',
      ):
        value = getattr(shock_state_compatibility, name, None)
        if isinstance(value, bool):
          diagnostics[
            f'coupled_euler_transonic_shock_state_{name}'
          ] = value
        elif isinstance(value, int):
          diagnostics[
            f'coupled_euler_transonic_shock_state_{name}'
          ] = value
        elif value is not None and isfinite(float(value)):
          diagnostics[
            f'coupled_euler_transonic_shock_state_{name}'
          ] = float(value)
        ####
      ####
      nearest_point = getattr(
        shock_state_compatibility,
        'nearest_sample_point_m',
        None,
      )
      if nearest_point is not None:
        diagnostics[
          'coupled_euler_transonic_shock_state_nearest_sample_x_m'
        ] = float(nearest_point[0])
        diagnostics[
          'coupled_euler_transonic_shock_state_nearest_sample_y_m'
        ] = float(nearest_point[1])
      ####
    ####
    if transonic_geometry is not None:
      geometry_status = getattr(transonic_geometry, 'status', '')
      diagnostics['coupled_euler_transonic_shock_geometry_status'] = str(
        getattr(geometry_status, 'value', geometry_status)
      )
      diagnostics['coupled_euler_transonic_shock_geometry_verified'] = bool(
        getattr(transonic_geometry, 'geometry_verified', False)
      )
      diagnostics['coupled_euler_transonic_shock_branch_marker_only'] = True
      for name in (
        'normal_alignment_residual_rad',
        'mass_flux_residual',
        'momentum_flux_residual',
        'energy_flux_residual',
        'upstream_normal_velocity_m_s',
        'downstream_normal_velocity_m_s',
      ):
        value = getattr(transonic_geometry, name, None)
        if value is not None and isfinite(float(value)):
          diagnostics[f'coupled_euler_transonic_shock_geometry_{name}'] = float(value)
        ####
      ####
    ####
    interface = getattr(source, 'transonic_shock_interface', None)
    if interface is not None:
      interface_status = getattr(interface, 'status', '')
      diagnostics['coupled_euler_transonic_shock_interface_status'] = str(
        getattr(interface_status, 'value', interface_status)
      )
      diagnostics['coupled_euler_transonic_shock_interface_verified'] = bool(
        getattr(interface, 'interface_verified', False)
      )
      diagnostics['coupled_euler_transonic_shock_interface_consumed'] = bool(
        getattr(source, 'transonic_shock_interface_consumed', False)
      )
      diagnostics['coupled_euler_transonic_shock_interface_physical_closure_verified'] = bool(
        getattr(interface, 'physical_closure_verified', False)
      )
      diagnostics['coupled_euler_transonic_shock_interface_chain_promotion_blocked'] = bool(
        getattr(interface, 'chain_promotion_blocked', True)
      )
      diagnostics['coupled_euler_transonic_shock_interface_production_claim_allowed'] = bool(
        getattr(interface, 'production_claim_allowed', False)
      )
      for prefix, sample_name in (
        ('upstream', 'upstream_sample'),
        ('downstream', 'downstream_sample'),
      ):
        sample = getattr(interface, sample_name, None)
        if sample is None:
          continue
        ####
        for name in (
          'mach',
          'flow_angle_rad',
          'static_pressure_Pa',
          'total_pressure_Pa',
          'gamma',
        ):
          value = getattr(sample, name, None)
          if value is not None and isfinite(float(value)):
            diagnostics[
              f'coupled_euler_transonic_shock_interface_{prefix}_{name}'
            ] = float(value)
          ####
        ####
      ####
      interface_audit = getattr(interface, 'independent_measurement', None)
      if interface_audit is not None:
        diagnostics[
          'coupled_euler_transonic_shock_interface_audit_verified'
        ] = bool(getattr(interface_audit, 'converged', False))
      ####
    ####
    interface_profile = getattr(source, 'transonic_shock_interface_profile', None)
    if interface_profile is not None:
      profile_id = getattr(interface_profile, 'profile_id', None)
      if profile_id is not None:
        diagnostics['coupled_euler_transonic_shock_interface_profile_id'] = str(
          profile_id
        )
      ####
      diagnostics[
        'coupled_euler_transonic_shock_interface_profile_consumed'
      ] = bool(getattr(source, 'transonic_shock_interface_profile_consumed', False))
      diagnostics['coupled_euler_transonic_shock_interface_profile_sample_count'] = int(
        len(getattr(interface_profile, 'downstream_samples', ()))
      )
      for name in (
        'cross_section_x_m',
        'lower_ordinate_m',
        'upper_ordinate_m',
        'interface_normal_angle_rad',
      ):
        value = getattr(interface_profile, name, None)
        if value is not None and isfinite(float(value)):
          diagnostics[
            f'coupled_euler_transonic_shock_interface_profile_{name}'
          ] = float(value)
        ####
      ####
      profile_audit = getattr(
        source,
        'transonic_shock_interface_profile_audit',
        None,
      )
      if profile_audit is not None:
        diagnostics[
          'coupled_euler_transonic_shock_interface_profile_audit_verified'
        ] = bool(getattr(profile_audit, 'converged', False))
      ####
    ####
  ####
  if is_transonic_attachment:
    attachment_record = attachment_source if attachment_source is not None else source
    attachment_status = getattr(source, 'status', '')
    if attachment_source is not None:
      attachment_status = getattr(attachment_record, 'status', '')
    ####
    diagnostics['moc_transonic_attachment_status'] = str(
      getattr(attachment_status, 'value', attachment_status)
    )
    diagnostics['moc_transonic_attachment_verified'] = bool(
      getattr(attachment_record, 'attachment_verified', False)
    )
    diagnostics['moc_transonic_attachment_selected_node_index'] = int(
      getattr(attachment_record, 'selected_node_index')
    )
    diagnostics['moc_transonic_attachment_field_match_verified'] = bool(
      getattr(getattr(attachment_record, 'geometry_audit', None), 'field_match_verified', False)
    )
    diagnostics['moc_transonic_attachment_geometry_binding_verified'] = bool(
      getattr(getattr(attachment_record, 'geometry_audit', None), 'geometry_binding_verified', False)
    )
    for name in (
      'mach_residual',
      'flow_angle_residual_rad',
      'gamma_residual',
      'static_pressure_residual',
      'total_pressure_residual',
    ):
      value = getattr(attachment_record, name, None)
      if value is not None and isfinite(float(value)):
        diagnostics[f'moc_transonic_attachment_{name}'] = float(value)
      ####
    ####
  ####
  diagnostics.update(solver_diagnostics)
  if global_joint_state_frontier_feedback:
    diagnostics['global_joint_state_frontier_feedback'] = True
    diagnostics['global_joint_state_frontier_feedback_status'] = _status_value(
      result
    )
    for name in (
      'feedback_completed',
      'frontier_chain_verified',
      'joint_solve_chain_verified',
      'frontier_residual_exchange_chain_verified',
      'characteristic_pressure_correction_chain_verified',
      'aggregate_residual_chain_verified',
      'aggregate_residual_tolerance_verified',
      'aggregate_residual_descent_verified',
      'nested_consumer_lineage_chain_verified',
      'fixed_point_verified',
      'residual_descent_verified',
      'independent_audit_verified',
      'global_coupling_verified',
      'canonical_free_boundary_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      value = getattr(result, name, None)
      if isinstance(value, bool):
        diagnostics[f'global_joint_state_frontier_feedback_{name}'] = value
      ####
    ####
    feedback_iterations = tuple(getattr(result, 'iterations', ()))
    diagnostics['global_joint_state_frontier_feedback_iteration_count'] = len(
      feedback_iterations
    )
    aggregate_channel_names, vectors, incomplete_packet = (
      _moc_joint_feedback_residual_packet(
      result
      )
    )
    diagnostics[
      'global_joint_state_frontier_feedback_aggregate_residual_channel_count'
    ] = len(aggregate_channel_names)
    diagnostics[
      'global_joint_state_frontier_feedback_aggregate_residual_vector_count'
    ] = len(vectors)
    if vectors:
      dominant_iteration, dominant_vector = max(
        vectors,
        key=lambda item: max(item[1], default=0.0),
      )
      dominant_index = max(
        range(len(dominant_vector)),
        key=dominant_vector.__getitem__,
      )
      diagnostics[
        'global_joint_state_frontier_feedback_aggregate_residual_maximum'
      ] = max(dominant_vector)
      diagnostics[
        'global_joint_state_frontier_feedback_aggregate_residual_dominant_channel'
      ] = aggregate_channel_names[dominant_index]
      diagnostics[
        'global_joint_state_frontier_feedback_aggregate_residual_dominant_iteration'
      ] = dominant_iteration
    ####
    if incomplete_packet:
      joint_feedback_path_warnings.append(
        'joint feedback aggregate residual packet is incomplete; unavailable '
        'iteration vectors remain omitted rather than inferred from a scalar norm'
      )
    ####
  ####
  if two_sided_field_iteration:
    diagnostics['two_sided_field_iteration'] = True
    status = getattr(result, 'status', '')
    diagnostics['two_sided_field_iteration_status'] = str(
      getattr(status, 'value', status)
    )
    for name in (
      'fixed_point_converged',
      'field_iteration_verified',
      'canonical_free_boundary_verified',
      'canonical_euler_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      value = getattr(result, name, None)
      if isinstance(value, bool):
        diagnostics[f'two_sided_{name}'] = value
      ####
    ####
    diagnostics['two_sided_iteration_count'] = int(
      len(getattr(result, 'records', ()))
    )
    physical = getattr(result, 'final_physical_field', None)
    if physical is not None:
      physical_status = getattr(physical, 'status', '')
      diagnostics['two_sided_final_physical_field_status'] = str(
        getattr(physical_status, 'value', physical_status)
      )
      maximum_entropy = getattr(physical, 'maximum_entropy_residual', None)
      if maximum_entropy is not None and isfinite(float(maximum_entropy)):
        diagnostics['two_sided_maximum_entropy_residual'] = float(maximum_entropy)
      ####
    ####
    strip = two_sided_source_strip
    if strip is not None:
      strip_status = getattr(strip, 'status', '')
      diagnostics['two_sided_terminal_trace_status'] = str(
        getattr(strip_status, 'value', strip_status)
      )
      diagnostics['two_sided_terminal_trace_sample_count'] = int(
        len(getattr(strip, 'terminal_trace_points_m', ()))
      )
      trace_validation = getattr(strip, 'terminal_trace_validation', None)
      if trace_validation is not None:
        diagnostics['two_sided_terminal_trace_verified'] = bool(
          getattr(trace_validation, 'converged', False)
        )
      ####
      for name in (
        'maximum_geometry_residual_m',
        'maximum_absolute_invariant_residual',
      ):
        value = getattr(strip, name, None)
        if value is not None and isfinite(float(value)):
          diagnostics[f'two_sided_terminal_{name}'] = float(value)
        ####
      ####
    ####
  ####
  if isinstance(gates, Mapping):
    for key, value in gates.items():
      diagnostics[f'gate_{key}'] = bool(value)
    ####
  ####
  warnings = [
    'planar-MOC geometry is retained as 2-D field polygons and boundary paths',
    'the sectioned-tube view is a display envelope projected from the planar field, not an axisymmetric claim',
    'MOC production promotion remains blocked until canonical closure, refinement, and external validation gates pass',
    *solver_warnings,
    *mixed_regime_overlay_warnings,
    *two_sided_visual_warnings,
    *joint_feedback_path_warnings,
    *downstream_response_warnings,
    *production_fit_overlay_warnings,
  ]
  if production_fit_result:
    warnings.append(
      'the solver-generated production-fit boundary is a research candidate; '
      'its displayed axial span is not an accepted physical shock-cell length'
    )
  ####
  if mixed_regime_reference is not None:
    warnings.append(
      'mixed-regime overlays are solver-owned scalar variable-entropy/free-boundary '
      'reference diagnostics; they are not canonical 2-D closure, a supersonic '
      'chain cell, or production evidence'
    )
  ####
  if coupled_euler:
    warnings.append(
      'coupled-Euler/free-boundary channels are research diagnostics; '
      'local closure does not authorize canonical or production use'
    )
    if downstream_boundary_response is not None:
      warnings.append(
        'coupled-Euler downstream overlap and solver-owned flow-tangent '
        'paths are research evidence; they do not close the global frontier '
        'or authorize a physical shock-cell claim'
      )
    ####
    if coupled_interface_profile is not None:
      warnings.append(
        'the spatial shock-interface profile is an audited field-inlet '
        'handoff diagnostic; interior placement, canonical closure, and '
        'production use remain unsupported'
      )
    ####
  ####
  if reconciled_euler:
    warnings.append(
      'front-aligned conservative reconciliation is a fixed-front research '
      'consumer; residual heat maps do not establish global placement, '
      'refinement convergence, or production shock-cell validity'
    )
  ####
  if upstream_state_equation:
    warnings.append(
      'the upstream conservative/entropy state equation is a research '
      'interface strip; target/source paths and residual heat maps do not '
      'establish canonical global closure or physical shock-cell validity'
    )
  ####
  if two_sided_field_iteration:
    warnings.append(
      'two-sided exact-Euler field and terminal-trace overlays are bounded '
      'research evidence; the shock geometry is fixed, moving/free-boundary '
      'feedback is unresolved, and production claims remain blocked'
    )
  ####
  if target_pressure_reconciliation:
    warnings.append(
      'the global-frontier pressure target was consumed only on the fixed '
      'ambient path; shock placement, boundary geometry, and canonical global '
      'coupling remain unresolved'
    )
    if (
      isinstance(
        getattr(target_pressure_detail, 'target_composition_verified', None),
        bool,
      )
      and getattr(target_pressure_detail, 'target_composition_verified')
    ):
      warnings.append(
        'the consumed frontier pressure profile used an explicit candidate '
        'ambient-base overlay; it is not a solver-owned geometry update'
      )
    ####
  ####
  if global_frontier_boundary_condition:
    if bool(getattr(result, 'target_geometry_consumed', False)):
      warnings.append(
        'the global frontier pressure profile and declared target geometry '
        'were consumed by a fresh exact source march; downstream ambient '
        'geometry remains solver-owned, and canonical global closure and '
        'production use remain blocked'
      )
    else:
      warnings.append(
        'the global frontier pressure profile was consumed by a fresh exact '
        'ambient march while boundary geometry remained solver-owned; canonical '
        'global closure and production use remain blocked'
      )
    ####
  ####
  if global_frontier_boundary_condition_refinement:
    warnings.append(
      'global frontier pressure-consumer refinement is disjoint research '
      'evidence; it does not establish canonical closure, accepted cell '
      'length, external validation, or production promotion'
    )
  ####
  if global_frontier_feedback:
    warnings.append(
      'global/downstream frontier feedback completed only bounded research '
      'steps; canonical mixed-regime closure, refinement, and production '
      'promotion remain unresolved'
    )
  ####
  if global_joint_state_frontier_feedback:
    warnings.append(
      'joint state/frontier feedback overlays retain per-iteration shock '
      'frontiers and the exact aggregate residual packet as research '
      'diagnostics; entropy, fixed-point, canonical, and production claims '
      'remain blocked'
    )
  ####
  if global_coupled_boundary_condition_feedback:
    if bool(getattr(result, 'target_geometry_consumed', False)):
      warnings.append(
        'downstream/global feedback consumed declared target geometry in the '
        'fresh source march while the downstream ambient boundary remained '
        'solver-owned; canonical closure, refinement, validation, and '
        'production promotion remain unresolved'
      )
    else:
      warnings.append(
        'downstream/global boundary-condition feedback is bounded research '
        'evidence; solver-owned frame negotiation and moving-frame coverage, '
        'canonical mixed-regime closure, '
        'refinement, validation, and production promotion remain unresolved'
      )
    ####
  ####
  if global_frontier_target_refinement:
    warnings.append(
      'global-frontier target-conditioned refinement is a bounded research '
      'parameter search; the compression-envelope skew is not a canonical '
      'mixed-regime boundary condition or production shock-cell fit'
    )
  ####
  if transonic_geometry is not None:
    warnings.append(
      (
        'the transonic interface, placement marker, frontier, and transport trace are '
        'bounded solver-owned diagnostics; they are not a globally placed '
        'shock boundary'
        if is_transonic_interface
        else 'the transonic placement marker, frontier, and transport trace are '
        'bounded solver-owned diagnostics; they are not a globally placed '
        'shock boundary'
        if is_transonic_placement
        else 'the transonic marker and transport trace are bounded solver-owned '
        'diagnostics; they are not a globally placed shock boundary'
        if is_transonic_transport
        else 'the transonic marker is a bounded solver-owned field attachment '
        'diagnostic; it is not a globally placed shock boundary'
        if is_transonic_attachment
        else 'the transonic shock marker is a caller-bound scalar branch diagnostic; '
        'it is not a globally placed shock boundary'
      )
    )
  ####
  if not optional_channels or any(
    value is None
    for values in field_channel_values.values()
    for value in values
  ):
    warnings.append('state samples were unavailable on the centerline; field values remain masked where unavailable')
  ####
  if upstream_state_equation:
    model_id = 'planar-moc-upstream-state-equation-interface-strip'
  elif global_joint_state_frontier_feedback:
    model_id = 'planar-moc-global-joint-state-frontier-feedback'
  elif global_frontier_boundary_condition_refinement:
    model_id = 'planar-moc-global-frontier-boundary-condition-refinement'
  elif global_frontier_boundary_condition:
    model_id = 'planar-moc-global-frontier-boundary-condition'
  elif global_frontier_target_refinement:
    model_id = 'planar-moc-global-frontier-target-conditioned-refinement'
  elif target_pressure_reconciliation:
    model_id = 'planar-moc-global-frontier-target-pressure-reconciliation'
  elif global_coupled_boundary_condition_feedback:
    model_id = 'planar-moc-global-coupled-boundary-condition-feedback'
  elif global_frontier_feedback:
    model_id = 'planar-moc-global-coupled-frontier-feedback'
  elif reconciled_euler:
    model_id = 'planar-moc-physical-field-euler-reconciliation'
  elif coupled_euler:
    model_id = 'planar-moc-coupled-euler-free-boundary'
  elif two_sided_field_iteration:
    model_id = 'planar-moc-two-sided-euler-field-iteration'
  elif production_fit_result:
    model_id = 'planar-moc-production-shock-cell-fit'
  elif mixed_regime_reference is not None:
    model_id = 'planar-moc-mixed-regime-reference'
  elif is_transonic_interface:
    model_id = 'planar-moc-transonic-shock-interface'
  elif is_transonic_placement:
    model_id = 'planar-moc-transonic-frontier-placement'
  elif is_transonic_transport:
    model_id = 'planar-moc-transonic-characteristic-transport'
  elif is_transonic_attachment:
    model_id = 'planar-moc-transonic-field-attachment'
  else:
    model_id = 'planar-moc-reflected-domain'
  ####
  if upstream_state_equation:
    claim_note = (
      'upstream conservative/entropy interface-strip equation retained for '
      'research visualization; canonical closure remains open'
    )
  elif global_frontier_boundary_condition_refinement:
    claim_note = (
      'global frontier pressure-consumer refinement retained for research '
      'visualization; canonical closure remains open'
    )
  elif global_frontier_boundary_condition:
    claim_note = (
      'global frontier pressure profile and declared target geometry consumed '
      'by a fresh exact global source march; downstream ambient geometry '
      'remains solver-owned and research-only gates retained'
      if bool(getattr(result, 'target_geometry_consumed', False))
      else
      'global frontier pressure profile consumed by a fresh exact global '
      'ambient march; solver-owned geometry and research-only gates retained'
    )
  elif global_frontier_target_refinement:
    claim_note = (
      'global-frontier target-conditioned refinement retained for research '
      'visualization; canonical closure remains open'
    )
  elif target_pressure_reconciliation:
    claim_note = (
      'global-frontier pressure target consumed in a fixed-front conservative '
      'reconciliation; research visualization only'
    )
  elif global_coupled_boundary_condition_feedback:
    claim_note = (
      'bounded downstream/global feedback consumed declared target geometry in '
      'the fresh source march; downstream ambient geometry and canonical '
      'closure remain open'
      if bool(getattr(result, 'target_geometry_consumed', False))
      else
      'bounded downstream/global pressure-frame feedback research evidence; '
      'solver-owned geometry and canonical closure remain open'
    )
  elif global_frontier_feedback:
    claim_note = (
      'bounded global/downstream frontier feedback research steps; canonical '
      'mixed-regime closure remains open'
    )
  elif reconciled_euler:
    claim_note = 'front-aligned conservative physical-field reconciliation retained for research visualization'
  elif two_sided_field_iteration:
    claim_note = (
      'two-sided exact-Euler field iteration and open terminal trace retained '
      'for research visualization; moving/free-boundary closure remains open'
    )
  elif coupled_euler:
    claim_note = 'coupled constant-gamma Euler/free-boundary field retained for research visualization'
  else:
    claim_note = 'higher-fidelity planar characteristic/reflected-domain field retained for evaluation'
  ####
  return _bundle(
    lane=ModelVisualizationLane.PLANAR_MOC,
    model_id=model_id,
    model_version='1',
    result=result,
    frame_id=frame_id,
    sections=sections,
    channels=channels,
    claims=ModelVisualizationClaims(
      model_fidelity='REFERENCE_NUMERICAL',
      validation_level='RESEARCH_ONLY',
      geometry_claim=GeometryClaim.ILLUSTRATIVE,
      production_claim_allowed=False,
      claim_notes=(
        claim_note,
        'local field closure does not imply a production chain-cell or axisymmetric plume claim',
      ),
    ),
    applicability_status=ApplicabilityStatus.MARGINAL,
    applicability_reasons=('planar MOC field is a bounded research/foundation lane with explicit promotion gates',),
    paths=paths,
    fields=(moc_field,),
    diagnostics=diagnostics,
    warnings=warnings,
  )
####


def _looks_like_moc_result(result: object) -> bool:
  field, _source = _moc_field_from_result(result)
  return field is not None
####


def standardize_model_visualization(
  result: object,
  *,
  lane: ModelVisualizationLane | str | None = None,
  frame_id: str = 'source-local',
  section_count: int = 64,
  maximum_axial_extent_m: float | None = None,
) -> StandardizedModelVisualization:
  """Adapt one of the five model result shapes to the common visual bundle."""

  if not frame_id:
    raise ValueError('frame_id must not be empty')
  ####
  resolved_lane = None if lane is None else _coerce_lane(lane)
  source = result.result if isinstance(result, AnalyticalFirstCellSolution) else result
  if isinstance(source, ShockCellSolveResult):
    if resolved_lane not in (None, ModelVisualizationLane.BASIC_SHOCK_CELL):
      raise TypeError(f'{resolved_lane.value} does not accept ShockCellSolveResult')
    ####
    return _basic_visualization(
      source,
      frame_id=frame_id,
      section_count=section_count,
      maximum_axial_extent_m=maximum_axial_extent_m,
    )
  ####
  if isinstance(source, ShockTrainResult):
    if resolved_lane not in (None, ModelVisualizationLane.REDUCED_ORDER_SHOCK_TRAIN):
      raise TypeError(f'{resolved_lane.value} does not accept ShockTrainResult')
    ####
    return _reduced_order_visualization(
      source,
      frame_id=frame_id,
      section_count=section_count,
      maximum_axial_extent_m=maximum_axial_extent_m,
    )
  ####
  if isinstance(source, IntegralStraightResult):
    if resolved_lane not in (None, ModelVisualizationLane.STRAIGHT_INTEGRAL):
      raise TypeError(f'{resolved_lane.value} does not accept IntegralStraightResult')
    ####
    return _straight_integral_visualization(
      source,
      frame_id=frame_id,
      section_count=section_count,
      maximum_axial_extent_m=maximum_axial_extent_m,
    )
  ####
  if isinstance(source, CurvedPlumeResult):
    if resolved_lane not in (None, ModelVisualizationLane.CURVED_INTEGRAL):
      raise TypeError(f'{resolved_lane.value} does not accept CurvedPlumeResult')
    ####
    return _curved_integral_visualization(
      source,
      frame_id=frame_id,
      section_count=section_count,
      maximum_axial_extent_m=maximum_axial_extent_m,
    )
  ####
  if _looks_like_moc_result(source):
    if resolved_lane not in (None, ModelVisualizationLane.PLANAR_MOC):
      raise TypeError(f'{resolved_lane.value} does not accept a planar-MOC result')
    ####
    return _moc_visualization(
      source,
      frame_id=frame_id,
      section_count=section_count,
      maximum_axial_extent_m=maximum_axial_extent_m,
    )
  ####
  raise TypeError(
    'result must be a ShockCellSolveResult, ShockTrainResult, '
    'IntegralStraightResult, CurvedPlumeResult, or retained planar-MOC result'
  )
####


standardize_model_result = standardize_model_visualization


def standardize_moc_expansion_fan_visualization(
  fan: MocExpansionFanResult,
  *,
  reference_total_temperature_K: float,
  gas_constant_J_kgK: float = 287.05,
  frame_id: str = 'source-local',
  section_count: int = 64,
  maximum_axial_extent_m: float | None = None,
) -> StandardizedModelVisualization:
  """Adapt a retained point-source fan to the common planar-MOC display.

  The fan has no absolute temperature in its characteristic state. This
  adapter therefore requires the total temperature and gas constant explicitly
  before emitting density, temperature, and velocity. Its sectioned tube is an
  illustrative envelope around the retained two-dimensional fan cells; the
  cells, declared regions, and unit-bearing physical channels remain the
  authoritative visualization data.
  """

  if not isinstance(fan, MocExpansionFanResult):
    raise TypeError('fan must be a MocExpansionFanResult')
  ####
  if (
    not fan.converged
    or fan.total_pressure_Pa is None
    or fan.source_point_m is None
    or fan.terminal_pressure_Pa is None
    or fan.terminal_pressure_residual is None
    or fan.terminal_turn_rad is None
  ):
    raise ValueError(
      'fan visualization requires a converged fan with source and total-pressure lineage'
    )
  ####
  if (
    not fan.cells
    or len(fan.centerline_states) != len(fan.centerline_points_m)
    or len(fan.lip_ray_centerline_points_m) != len(fan.centerline_states)
  ):
    raise ValueError('fan visualization requires aligned cells and centerline states')
  ####
  if not frame_id:
    raise ValueError('frame_id must not be empty')
  ####
  if isinstance(section_count, bool) or not isinstance(section_count, int) or section_count < 2:
    raise ValueError('section_count must be an integer greater than or equal to two')
  ####
  total_temperature = _finite(
    'reference_total_temperature_K',
    reference_total_temperature_K,
  )
  gas_constant = _finite('gas_constant_J_kgK', gas_constant_J_kgK)
  if total_temperature <= 0.0 or gas_constant <= 0.0:
    raise ValueError('total temperature and gas constant must be positive')
  ####
  gamma_values = {
    float(cell.state.gamma)
    for cell in fan.cells
  }
  gamma_values.update(float(state.gamma) for state in fan.centerline_states)
  if len(gamma_values) != 1:
    raise ValueError('fan visualization requires one caloric gamma across the fan')
  ####
  cell_polygons = tuple(
    tuple(_vector2('expansion-fan cell vertex', point) for point in cell.vertices_xr_m)
    for cell in fan.cells
  )
  if any(len(polygon) != 3 for polygon in cell_polygons):
    raise ValueError('expansion-fan visualization requires triangular fan cells')
  ####
  total_pressure = float(fan.total_pressure_Pa)
  cell_primitives = tuple(
    dimensionalize_characteristic_state(
      cell.state,
      total_pressure,
      total_temperature,
      gas_constant,
    )
    for cell in fan.cells
  )
  centerline_primitives = tuple(
    dimensionalize_characteristic_state(
      state,
      total_pressure,
      total_temperature,
      gas_constant,
    )
    for state in fan.centerline_states
  )
  centerline = tuple(
    (float(point[0]), float(point[1]))
    for point in fan.centerline_points_m
  )
  if len(centerline) < 2 or any(
    second[0] <= first[0]
    for first, second in zip(centerline, centerline[1:])
  ):
    raise ValueError('fan centerline stations must be strictly downstream ordered')
  ####
  if any(abs(point[1]) > 1.0e-10 for point in centerline):
    raise ValueError('fan centerline stations must lie on the symmetry axis')
  ####
  if maximum_axial_extent_m is not None:
    extent = _finite('maximum_axial_extent_m', maximum_axial_extent_m)
    if extent <= 0.0:
      raise ValueError('maximum_axial_extent_m must be positive')
    ####
    limit = centerline[0][0] + extent
    retained = tuple(
      index for index, point in enumerate(centerline)
      if point[0] <= limit + 1.0e-12
    )
    if len(retained) < 2:
      raise ValueError('maximum axial extent leaves fewer than two fan stations')
    ####
    centerline = tuple(centerline[index] for index in retained)
    centerline_primitives = tuple(centerline_primitives[index] for index in retained)
  ####
  if len(centerline) > section_count:
    retained = _sample_indices(len(centerline), section_count)
    centerline = tuple(centerline[index] for index in retained)
    centerline_primitives = tuple(centerline_primitives[index] for index in retained)
  ####
  def radius_at_x(x_value: float) -> float:
    intersections: list[float] = []
    for polygon in cell_polygons:
      for first, second in zip(polygon, (*polygon[1:], polygon[0]), strict=True):
        x0, y0 = first
        x1, y1 = second
        tolerance = 1.0e-12 * max(abs(x_value), abs(x0), abs(x1), 1.0)
        if abs(x1 - x0) <= tolerance:
          if abs(x_value - x0) <= tolerance:
            intersections.extend((y0, y1))
          ####
          continue
        ####
        if min(x0, x1) - tolerance <= x_value <= max(x0, x1) + tolerance:
          fraction = (x_value - x0) / (x1 - x0)
          if -1.0e-12 <= fraction <= 1.0 + 1.0e-12:
            intersections.append(y0 + fraction * (y1 - y0))
          ####
        ####
      ####
    ####
    if not intersections:
      raise ValueError('fan cells do not cover a requested centerline station')
    ####
    return max(1.0e-9, max(intersections))
  ####
  sections = tuple(
    VisualSection(
      arc_length_m=point[0] - centerline[0][0],
      center_m=(point[0], 0.0, 0.0),
      section_to_output_xyzw=_AXIAL_SECTION_QUATERNION,
      radius_major_m=radius_at_x(point[0]),
      radius_minor_m=radius_at_x(point[0]),
    )
    for point in centerline
  )
  centerline_channel_values = (
    ('mach', 'centerline Mach number', '1', tuple(
      float(state.mach) for state in fan.centerline_states
    )),
    ('flow_angle', 'centerline flow angle', 'rad', tuple(
      float(state.theta_rad) for state in fan.centerline_states
    )),
    ('static_pressure', 'centerline isentropic static pressure', 'Pa', tuple(
      primitive.static_pressure_Pa for primitive in centerline_primitives
    )),
    ('total_pressure', 'centerline total pressure', 'Pa', (total_pressure,) * len(centerline)),
    ('density', 'centerline ideal-gas density', 'kg m^-3', tuple(
      primitive.density_kg_m3 for primitive in centerline_primitives
    )),
    ('temperature', 'centerline ideal-gas static temperature', 'K', tuple(
      primitive.static_temperature_K for primitive in centerline_primitives
    )),
    ('velocity_u', 'centerline streamwise velocity', 'm s^-1', tuple(
      primitive.velocity_u_m_s for primitive in centerline_primitives
    )),
    ('velocity_v', 'centerline transverse velocity', 'm s^-1', tuple(
      primitive.velocity_v_m_s for primitive in centerline_primitives
    )),
  )
  section_channels = tuple(
    _section_channel(channel_id, semantic, unit, values)
    for channel_id, semantic, unit, values in centerline_channel_values
  )
  field_channels = {
    'mach': tuple(float(cell.state.mach) for cell in fan.cells),
    'flow_angle': tuple(float(cell.state.theta_rad) for cell in fan.cells),
    'static_pressure': tuple(
      primitive.static_pressure_Pa for primitive in cell_primitives
    ),
    'total_pressure': (total_pressure,) * len(fan.cells),
    'density': tuple(primitive.density_kg_m3 for primitive in cell_primitives),
    'temperature': tuple(
      primitive.static_temperature_K for primitive in cell_primitives
    ),
    'velocity_u': tuple(primitive.velocity_u_m_s for primitive in cell_primitives),
    'velocity_v': tuple(primitive.velocity_v_m_s for primitive in cell_primitives),
  }
  field_units = {
    'mach': '1',
    'flow_angle': 'rad',
    'static_pressure': 'Pa',
    'total_pressure': 'Pa',
    'density': 'kg m^-3',
    'temperature': 'K',
    'velocity_u': 'm s^-1',
    'velocity_v': 'm s^-1',
  }
  field_semantics = {
    'mach': 'fan-cell centroid Mach number',
    'flow_angle': 'fan-cell centroid characteristic flow angle',
    'static_pressure': 'fan-cell centroid isentropic static pressure',
    'total_pressure': 'constant total pressure retained by the simple-wave fan',
    'density': 'fan-cell centroid density under the declared ideal-gas model',
    'temperature': 'fan-cell centroid static temperature under the declared ideal-gas model',
    'velocity_u': 'fan-cell centroid streamwise velocity under the declared ideal-gas model',
    'velocity_v': 'fan-cell centroid transverse velocity under the declared ideal-gas model',
  }
  field = ModelVisualField(
    field_id='moc-expansion-fan',
    semantic='centered Prandtl-Meyer fan sectors',
    polygons_xr_m=cell_polygons,
    channels=field_channels,
    channel_units=field_units,
    channel_semantics=field_semantics,
    region_types=('source_point_expansion_fan',) * len(fan.cells),
    region_labels=tuple(f'fan-sector-{cell.cell_index}' for cell in fan.cells),
  )
  paths = [
    ModelVisualPath(
      path_id='fan-centerline-characteristic-compatibility',
      semantic='centerline points from characteristic compatibility construction',
      points_m=tuple((point[0], point[1], 0.0) for point in fan.centerline_points_m),
    ),
    ModelVisualPath(
      path_id='fan-centerline-direct-ray-intersections',
      semantic='direct source-ray intersections with the symmetry axis',
      points_m=tuple(
        (float(point[0]), float(point[1]), 0.0)
        for point in fan.lip_ray_centerline_points_m
      ),
    ),
  ]
  source_point = _vector2('fan source point', fan.source_point_m)
  for path_id, ray_index, semantic in (
    (
      'fan-inner-boundary-characteristic-ray',
      0,
      'first retained direct source ray bounding the displayed fan region',
    ),
    (
      'fan-outer-boundary-characteristic-ray',
      len(fan.lip_ray_centerline_points_m) - 1,
      'last retained direct source ray bounding the displayed fan region',
    ),
  ):
    endpoint = fan.lip_ray_centerline_points_m[ray_index]
    paths.append(
      ModelVisualPath(
        path_id=path_id,
        semantic=semantic,
        points_m=(
          (source_point[0], source_point[1], 0.0),
          (float(endpoint[0]), float(endpoint[1]), 0.0),
        ),
      )
    )
  ####
  return _bundle(
    lane=ModelVisualizationLane.PLANAR_MOC,
    model_id='planar-moc-source-point-expansion-fan',
    model_version='1',
    result=fan,
    frame_id=frame_id,
    sections=sections,
    channels=section_channels,
    claims=ModelVisualizationClaims(
      model_fidelity='REFERENCE_NUMERICAL',
      validation_level='RESEARCH_ONLY',
      geometry_claim=GeometryClaim.ILLUSTRATIVE,
      production_claim_allowed=False,
      claim_notes=(
        'open source-point Prandtl-Meyer fan; no global contact or shock closure',
        'density, temperature, and velocity use the explicitly supplied calorically-perfect gas inputs',
      ),
    ),
    applicability_status=ApplicabilityStatus.MARGINAL,
    applicability_reasons=(
      'open expansion-fan diagnostic; global source/shock/contact closure remains unresolved',
    ),
    paths=paths,
    fields=(field,),
    diagnostics={
      'fan_cell_count': len(fan.cells),
      'fan_source_x_m': source_point[0],
      'fan_source_y_m': source_point[1],
      'fan_exit_pressure_Pa': float(fan.exit_pressure_Pa),
      'fan_ambient_pressure_target_Pa': float(fan.ambient_pressure_Pa),
      'fan_terminal_pressure_Pa': float(fan.terminal_pressure_Pa),
      'fan_terminal_pressure_residual': float(fan.terminal_pressure_residual),
      'fan_terminal_turn_rad': float(fan.terminal_turn_rad),
      'reference_total_temperature_K': total_temperature,
      'gas_constant_J_kgK': gas_constant,
      'gamma': next(iter(gamma_values)),
      'global_coupling_verified': False,
      'physical_closure_verified': False,
      'production_claim_allowed': False,
    },
    warnings=(
      'fan-cell physical channels use a calorically-perfect ideal-gas dimensionalization with caller-supplied total temperature and gas constant',
      'the displayed fan is an open source-expansion region; it does not include a solved plume contact, reflected shock field, or downstream Euler closure',
      'the sectioned tube is an illustrative envelope projected from the two-dimensional fan cells',
    ),
  )
####


def standardize_all_model_visualizations(
  results: Mapping[ModelVisualizationLane | str, object],
  *,
  frame_id: str = 'source-local',
  section_count: int = 64,
  maximum_axial_extent_m: float | None = None,
) -> tuple[StandardizedModelVisualization, ...]:
  """Require and return exactly one standardized bundle for each model lane."""

  normalized: dict[ModelVisualizationLane, object] = {}
  for key, result in results.items():
    lane = _coerce_lane(key)
    if lane in normalized:
      raise ValueError(f'duplicate model visualization lane: {lane.value}')
    ####
    normalized[lane] = result
  ####
  missing = tuple(lane.value for lane in MODEL_VISUALIZATION_LANES if lane not in normalized)
  unexpected = tuple(lane.value for lane in normalized if lane not in MODEL_VISUALIZATION_LANES)
  if missing or unexpected:
    details = []
    if missing:
      details.append(f'missing={missing!r}')
    ####
    if unexpected:
      details.append(f'unexpected={unexpected!r}')
    ####
    raise ValueError('all five model visualization lanes are required: ' + ', '.join(details))
  ####
  return tuple(
    standardize_model_visualization(
      normalized[lane],
      lane=lane,
      frame_id=frame_id,
      section_count=section_count,
      maximum_axial_extent_m=maximum_axial_extent_m,
    )
    for lane in MODEL_VISUALIZATION_LANES
  )
####


def evaluate_standardized_model_visualization(
  visualization: StandardizedModelVisualization,
  request: VisualSectionedTubeRequest,
  snapshot: SnapshotMetadata,
  *,
  provider_id: str | None = None,
  provider_version: str = '1.0.0',
  time_model: TimeModel = TimeModel.STEADY,
) -> VisualSectionedTubeResult:
  """Evaluate a standardized bundle through the canonical visual product."""

  if not isinstance(visualization, StandardizedModelVisualization):
    raise TypeError('visualization must be a StandardizedModelVisualization')
  ####
  if not isinstance(time_model, TimeModel):
    raise TypeError('time_model must be TimeModel')
  ####
  resolved_provider_id = provider_id or f'plume.visual.model-lane.{visualization.lane.value}'
  if not resolved_provider_id or not provider_version:
    raise ProviderConfigurationError('provider identity and version must not be empty')
  ####
  configuration = PrescribedVisualConfiguration(
    provider_id=resolved_provider_id,
    provider_version=provider_version,
    geometry_claim=visualization.claims.geometry_claim,
    radiation_claim=RadiationClaim.APPEARANCE_ONLY,
    time_model=time_model,
    derivation=Derivation.ADAPTED,
    consistency=ConsistencyLevel.INDEPENDENT,
    applicability_status=visualization.applicability_status,
    applicability_reasons=visualization.applicability_reasons,
    warnings=visualization.warnings,
  )
  result = _evaluate_prescribed_definition(
    visualization.sectioned_tube,
    configuration,
    request,
    snapshot,
  )
  provenance = result.metadata.provenance.model_copy(update={
    'metadata': {
      'model_lane': visualization.lane.value,
      'model_fidelity': visualization.claims.model_fidelity,
      'validation_level': visualization.claims.validation_level,
      'production_claim_allowed': str(visualization.claims.production_claim_allowed).lower(),
      'standardization_schema': MODEL_VISUALIZATION_SCHEMA,
      'bundle_digest_sha256': canonical_digest(visualization.model_dump()),
    },
  })
  return result.model_copy(update={
    'metadata': result.metadata.model_copy(update={'provenance': provenance}),
  })
####


def bind_model_lane_visualization_result(
    visualization: StandardizedModelVisualization,
    request: ModelLaneVisualizationRequest,
    sectioned_tube: VisualSectionedTubeResult,
) -> ModelLaneVisualizationResult:
  """Bind retained lane fields and paths to the matching canonical tube result."""

  if not isinstance(visualization, StandardizedModelVisualization):
    raise TypeError('visualization must be a StandardizedModelVisualization')
  ####
  if not isinstance(request, ModelLaneVisualizationRequest):
    raise TypeError('request must be a ModelLaneVisualizationRequest')
  ####
  if not isinstance(sectioned_tube, VisualSectionedTubeResult):
    raise TypeError('sectioned_tube must be a VisualSectionedTubeResult')
  ####
  tube_metadata = sectioned_tube.metadata
  if tube_metadata.output_frame_id != visualization.frame_id:
    raise ValueError('standardized model lane and sectioned tube frames must match')
  ####
  if tube_metadata.request_digest_sha256 != canonical_digest(request.visual_request):
    raise ValueError('sectioned tube result does not match the nested visual request')
  ####
  applicability = ApplicabilityReport(
    status=visualization.applicability_status,
    reasons=visualization.applicability_reasons,
  )
  provenance = tube_metadata.provenance.model_copy(update={
    'metadata': {
      **tube_metadata.provenance.metadata,
      'model_lane_bundle_digest_sha256': visualization.digest_sha256(),
    },
  })
  metadata = ResultMetadata(
    capability=MODEL_LANE_VISUALIZATION_CAPABILITY,
    result_id=canonical_digest({
      'capability': MODEL_LANE_VISUALIZATION_CAPABILITY.wire_id,
      'request': request,
      'snapshot_id': tube_metadata.snapshot.snapshot_id,
      'bundle_digest_sha256': visualization.digest_sha256(),
      'sectioned_tube_result_id': tube_metadata.result_id,
    })[:24],
    request_digest_sha256=canonical_digest(request),
    snapshot=tube_metadata.snapshot,
    output_frame_id=tube_metadata.output_frame_id,
    claims=tube_metadata.claims,
    applicability=applicability,
    provenance=provenance,
    warnings=visualization.warnings,
  )
  return ModelLaneVisualizationResult(
    metadata=metadata,
    lane_id=ModelVisualizationLaneId(visualization.lane.value),
    model_id=visualization.model_id,
    model_version=visualization.model_version,
    source_status=visualization.source_status,
    applicability=applicability,
    claims=ModelLaneVisualizationClaims(
      model_fidelity=visualization.claims.model_fidelity,
      validation_level=visualization.claims.validation_level,
      geometry_claim=visualization.claims.geometry_claim,
      production_claim_allowed=visualization.claims.production_claim_allowed,
      claim_notes=visualization.claims.claim_notes,
    ),
    visual_request_digest_sha256=tube_metadata.request_digest_sha256,
    sectioned_tube=sectioned_tube,
    section_channels=tuple(
      ModelLaneSectionChannel(
        channel_id=channel.channel_id,
        semantic=channel.semantic,
        unit=channel.unit,
        values=channel.values,
        uncertainties=channel.uncertainties,
      )
      for channel in visualization.section_channels
      if channel.channel_id in sectioned_tube.channels
    ),
    paths=tuple(
      ModelLanePath(
        path_id=path.path_id,
        semantic=path.semantic,
        points_m=path.points_m,
      )
      for path in visualization.paths
    ),
    fields=tuple(
      ModelLaneField(
        field_id=field_data.field_id,
        semantic=field_data.semantic,
        polygons_xr_m=field_data.polygons_xr_m,
        channels={
          channel_id: ModelLaneFieldChannel(
            semantic=field_data.channel_semantics[channel_id],
            unit=field_data.channel_units[channel_id],
            values=values,
            uncertainties=field_data.channel_uncertainties.get(channel_id),
          )
          for channel_id, values in field_data.channels.items()
        },
        region_types=field_data.region_types,
        region_labels=field_data.region_labels,
      )
      for field_data in visualization.fields
    ),
    diagnostics=dict(visualization.diagnostics),
    warnings=visualization.warnings,
  )
####


def evaluate_model_lane_visualization(
    result: object,
    lane: ModelVisualizationLane | str,
    request: ModelLaneVisualizationRequest,
    snapshot: SnapshotMetadata,
    *,
    frame_id: str,
    provider_id: str,
    provider_version: str,
    time_model: TimeModel = TimeModel.STEADY,
) -> ModelLaneVisualizationResult:
  """Evaluate one retained model result through the source-bound lane contract."""

  if not isinstance(request, ModelLaneVisualizationRequest):
    raise TypeError('request must be a ModelLaneVisualizationRequest')
  ####
  if request.visual_request.output_frame_id != frame_id:
    raise ProviderConfigurationError(
      f'model-lane provider supports output frame {frame_id!r}, '
      f'not {request.visual_request.output_frame_id!r}'
    )
  ####
  visualization = standardize_model_visualization(
    result,
    lane=lane,
    frame_id=frame_id,
    section_count=request.visual_request.sampling.maximum_section_count,
    maximum_axial_extent_m=request.visual_request.sampling.maximum_axial_extent_m,
  )
  tube_result = evaluate_standardized_model_visualization(
    visualization,
    request.visual_request,
    snapshot,
    provider_id=provider_id,
    provider_version=provider_version,
    time_model=time_model,
  )
  return bind_model_lane_visualization_result(visualization, request, tube_result)
####


def standardize_model_lane_visualization_result(
    result: ModelLaneVisualizationResult,
) -> StandardizedModelVisualization:
  """Adapt a public model-lane result for the standard static gallery."""

  if not isinstance(result, ModelLaneVisualizationResult):
    raise TypeError('result must be a ModelLaneVisualizationResult')
  ####
  visualization = StandardizedModelVisualization(
    lane=ModelVisualizationLane(result.lane_id.value),
    model_id=result.model_id,
    model_version=result.model_version,
    source_status=result.source_status,
    applicability_status=result.applicability.status,
    applicability_reasons=result.applicability.reasons,
    claims=ModelVisualizationClaims(
      model_fidelity=result.claims.model_fidelity,
      validation_level=result.claims.validation_level,
      geometry_claim=result.claims.geometry_claim,
      production_claim_allowed=result.claims.production_claim_allowed,
      claim_notes=result.claims.claim_notes,
    ),
    sectioned_tube=PrescribedVisualDefinition(
      frame_id=result.metadata.output_frame_id,
      sections=result.sectioned_tube.sections,
      channels=result.sectioned_tube.channels,
    ),
    section_channels=tuple(
      ModelVisualChannel(
        channel_id=channel.channel_id,
        semantic=channel.semantic,
        unit=channel.unit,
        values=channel.values,
        uncertainties=channel.uncertainties,
      )
      for channel in result.section_channels
    ),
    paths=tuple(
      ModelVisualPath(path.path_id, path.semantic, path.points_m)
      for path in result.paths
    ),
    fields=tuple(
      ModelVisualField(
        field_id=field_data.field_id,
        semantic=field_data.semantic,
        polygons_xr_m=field_data.polygons_xr_m,
        channels={
          channel_id: channel.values
          for channel_id, channel in field_data.channels.items()
        },
        channel_units={
          channel_id: channel.unit
          for channel_id, channel in field_data.channels.items()
        },
        channel_semantics={
          channel_id: channel.semantic
          for channel_id, channel in field_data.channels.items()
        },
        channel_uncertainties={
          channel_id: channel.uncertainties
          for channel_id, channel in field_data.channels.items()
          if channel.uncertainties is not None
        },
        region_types=field_data.region_types,
        region_labels=field_data.region_labels,
      )
      for field_data in result.fields
    ),
    diagnostics=dict(result.diagnostics),
    warnings=result.warnings,
    schema=result.standardization_schema,
  )
  return visualization
####
