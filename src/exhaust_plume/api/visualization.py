"""Renderer-neutral consumers for the public sectioned-tube API result.

The sectioned-tube contract is deliberately independent of any particular
renderer.  This module provides small, deterministic adapters for consumers
that need line data or a tessellated display mesh.  It consumes only the
public :class:`SectionedTubeResult`; solver zones, meshes, and other private
states never cross this boundary.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import cos, isfinite, pi, sin, sqrt
from typing import Any, TypeAlias

from exhaust_plume.api.capabilities import VISUAL_SECTIONED_TUBE_V1
from exhaust_plume.api.contracts import (
  Applicability,
  DerivationStep,
  FeatureAssociation,
  FeatureChannel,
  FidelityClaim,
  FrameRef,
  ItemStatus,
  PlumeFluxSectionResult,
  ProductResult,
  ResultEnvelope,
  Provenance,
  ResultStatus,
  SectionedTubeResult,
  SpectralRadiantIntensityResult,
  SpectralRayTransferResult,
  SupportDefinition,
)
from exhaust_plume.api.visualization_spec import VisualizationSpec

Vector3: TypeAlias = tuple[float, float, float]
ScalarValue: TypeAlias = float | None
Matrix2: TypeAlias = tuple[tuple[float, float], tuple[float, float]]


def _as_vector3(values: tuple[float, ...]) -> Vector3:
  if len(values) != 3:
    raise ValueError('contract vector must contain exactly three values')
  ####
  return (float(values[0]), float(values[1]), float(values[2]))
####


def _validated_vector3(
  name: str,
  values: tuple[float, ...],
  *,
  unit: bool = False,
) -> Vector3:
  if any(isinstance(value, bool) for value in values):
    raise ValueError(f'{name} must contain numeric vector coordinates')
  ####
  vector = _as_vector3(values)
  if not all(isfinite(value) for value in vector):
    raise ValueError(f'{name} must contain finite values')
  ####
  if unit and abs(sqrt(sum(value * value for value in vector)) - 1.) > 1.e-6:
    raise ValueError(f'{name} must be a unit vector')
  ####
  return vector
####


def _validate_wavelength_axis(wavelengths_m: tuple[float, ...], name: str) -> None:
  if not wavelengths_m or any(
    isinstance(value, bool) or not isfinite(value) or value <= 0.
    for value in wavelengths_m
  ):
    raise ValueError(f'{name} must contain finite positive wavelengths')
  ####
  if any(right <= left for left, right in zip(wavelengths_m, wavelengths_m[1:])):
    raise ValueError(f'{name} must be strictly increasing')
  ####
####


def _check_result_envelope(envelope: ResultEnvelope) -> None:
  if envelope.status is ResultStatus.FAILED:
    raise ValueError('a FAILED product result cannot be visualized')
  ####
  if not envelope.applicability.supported:
    raise ValueError('an out-of-applicability product result cannot be visualized')
  ####
####


@dataclass(frozen=True, slots=True)
class VisualizationSourceContext:
  """Source identity and claim context retained by visual adapters.

  A visualization adapter may reshape values, tessellate geometry, or select a
  slice, but it must not sever the result's lineage.  This context is a
  display/evaluation seam only: it reports the source claim and applicability
  state without promoting the source to a stronger fidelity or validation
  level.
  """

  capability_id: str
  schema_version: str
  provider_id: str
  session_id: str
  snapshot_id: str
  content_sha256: str
  requested_time_s: float
  actual_time_s: float
  frame: FrameRef
  status: ResultStatus
  fidelity: FidelityClaim
  applicability: Applicability
  provenance: Provenance
  derivation: tuple[DerivationStep, ...] = ()
  warnings: tuple[str, ...] = ()

  def __post_init__(self) -> None:
    for name in (
      'capability_id',
      'schema_version',
      'provider_id',
      'session_id',
      'snapshot_id',
      'content_sha256',
    ):
      if not getattr(self, name):
        raise ValueError(f'visualization source context {name} must not be empty')
      ####
    ####
    if len(self.content_sha256) != 64 or any(
      character not in '0123456789abcdef'
      for character in self.content_sha256
    ):
      raise ValueError('visualization source context content_sha256 must be lowercase SHA-256')
    ####
    if not isfinite(self.requested_time_s) or not isfinite(self.actual_time_s):
      raise ValueError('visualization source context times must be finite')
    ####
    object.__setattr__(self, 'derivation', tuple(self.derivation))
    object.__setattr__(self, 'warnings', tuple(self.warnings))
  ####

  @classmethod
  def from_envelope(cls, envelope: ResultEnvelope) -> VisualizationSourceContext:
    """Copy a validated result envelope without retaining the product DTO."""

    return cls(
      capability_id=envelope.capability_id,
      schema_version=envelope.schema_version,
      provider_id=str(envelope.provider_id),
      session_id=str(envelope.session_id),
      snapshot_id=str(envelope.snapshot_id),
      content_sha256=envelope.content_sha256,
      requested_time_s=envelope.requested_time_s,
      actual_time_s=envelope.actual_time_s,
      frame=envelope.frame,
      status=envelope.status,
      fidelity=envelope.fidelity,
      applicability=envelope.applicability,
      provenance=envelope.provenance,
      derivation=envelope.derivation,
      warnings=envelope.warnings,
    )
  ####

  @property
  def frame_id(self) -> str:
    """Return the source output frame used by the visualized data."""

    return self.frame.frame_id
  ####

  @property
  def claim_panel(self) -> dict[str, Any]:
    """Return renderer-ready claim fields without inventing promotion state."""

    return {
      'status': self.status.value,
      'model_fidelity': self.fidelity.model_fidelity.value,
      'validation_level': self.fidelity.validation_level.value,
      'claim_notes': list(self.fidelity.claim_notes),
      'applicability': self.applicability.model_dump(mode='json'),
      'warnings': list(self.warnings),
    }
  ####

  def model_dump(self) -> dict[str, Any]:
    """Return JSON-compatible identity, claim, and provenance metadata."""

    return {
      'capability_id': self.capability_id,
      'schema_version': self.schema_version,
      'provider_id': self.provider_id,
      'session_id': self.session_id,
      'snapshot_id': self.snapshot_id,
      'content_sha256': self.content_sha256,
      'requested_time_s': self.requested_time_s,
      'actual_time_s': self.actual_time_s,
      'frame': self.frame.model_dump(mode='json'),
      'status': self.status.value,
      'fidelity': self.fidelity.model_dump(mode='json'),
      'applicability': self.applicability.model_dump(mode='json'),
      'provenance': self.provenance.model_dump(mode='json'),
      'derivation': [step.model_dump(mode='json') for step in self.derivation],
      'warnings': list(self.warnings),
      'claim_panel': self.claim_panel,
    }
  ####
####


def _source_context(envelope: ResultEnvelope) -> VisualizationSourceContext:
  return VisualizationSourceContext.from_envelope(envelope)
####


@dataclass(frozen=True, slots=True)
class SectionedTubeGeometrySeries:
  """Line-friendly geometry sampled at the contract's section stations."""

  frame_id: str
  arc_length_m: tuple[float, ...]
  centerline_m: tuple[Vector3, ...]
  tangent: tuple[Vector3, ...]
  normal_1: tuple[Vector3, ...]
  normal_2: tuple[Vector3, ...]
  semi_axis_1_m: tuple[float, ...]
  semi_axis_2_m: tuple[float, ...]
  source_context: VisualizationSourceContext | None = None
  support_definition: SupportDefinition | None = None

  def __post_init__(self) -> None:
    if not self.frame_id:
      raise ValueError('geometry series frame_id must not be empty')
    ####
    section_count = len(self.arc_length_m)
    if section_count < 2:
      raise ValueError('geometry series must contain at least two sections')
    ####
    for name, vectors in (
      ('centerline', self.centerline_m),
      ('tangent', self.tangent),
      ('normal_1', self.normal_1),
      ('normal_2', self.normal_2),
    ):
      if len(vectors) != section_count:
        raise ValueError(f'geometry series {name} length must match arc length')
      ####
    ####
    if len(self.semi_axis_1_m) != section_count or len(self.semi_axis_2_m) != section_count:
      raise ValueError('geometry series axes must match arc length')
    ####
    if any(not isfinite(value) for value in self.arc_length_m):
      raise ValueError('geometry series arc lengths must be finite')
    ####
    if any(right <= left for left, right in zip(self.arc_length_m, self.arc_length_m[1:])):
      raise ValueError('geometry series arc lengths must be strictly increasing')
    ####
    for name, vectors in (
      ('centers', self.centerline_m),
      ('tangents', self.tangent),
      ('normal_1', self.normal_1),
      ('normal_2', self.normal_2),
    ):
      if any(len(vector) != 3 or not all(isfinite(value) for value in vector) for vector in vectors):
        raise ValueError(f'geometry series {name} must contain finite 3-vectors')
      ####
    ####
    if any(
      not isfinite(value) or value <= 0.
      for value in (*self.semi_axis_1_m, *self.semi_axis_2_m)
    ):
      raise ValueError('geometry series axes must be finite and positive')
    ####
    object.__setattr__(self, 'arc_length_m', tuple(float(value) for value in self.arc_length_m))
    object.__setattr__(
      self,
      'centerline_m',
      tuple(tuple(float(value) for value in center) for center in self.centerline_m),
    )
    for name in ('tangent', 'normal_1', 'normal_2'):
      object.__setattr__(
        self,
        name,
        tuple(
          tuple(float(value) for value in vector)
          for vector in getattr(self, name)
        ),
      )
    ####
    object.__setattr__(self, 'semi_axis_1_m', tuple(float(value) for value in self.semi_axis_1_m))
    object.__setattr__(self, 'semi_axis_2_m', tuple(float(value) for value in self.semi_axis_2_m))
    if self.source_context is not None and self.source_context.frame_id != self.frame_id:
      raise ValueError('geometry source context must use the geometry frame')
    ####
    if self.support_definition is not None and not isinstance(self.support_definition, SupportDefinition):
      raise TypeError('support_definition must be SupportDefinition')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class SectionedTubeChannelLine:
  """One component of one public feature channel as a line series."""

  frame_id: str
  channel_id: str
  semantic: str
  unit: str
  association: FeatureAssociation
  component_index: int
  arc_length_m: tuple[float, ...]
  values: tuple[ScalarValue, ...]
  source_context: VisualizationSourceContext | None = None

  def __post_init__(self) -> None:
    if not self.frame_id:
      raise ValueError('channel line frame_id must not be empty')
    ####
    if not self.channel_id or not self.semantic or not self.unit:
      raise ValueError('channel line identity and unit fields must not be empty')
    ####
    if self.component_index < 0:
      raise ValueError('channel line component_index must be nonnegative')
    ####
    if len(self.arc_length_m) != len(self.values):
      raise ValueError('channel line arc length and value arrays must match')
    ####
    if len(self.arc_length_m) < 2:
      raise ValueError('channel line must contain at least two samples')
    ####
    if any(not isfinite(value) for value in self.arc_length_m):
      raise ValueError('channel line arc lengths must be finite')
    ####
    if any(right <= left for left, right in zip(self.arc_length_m, self.arc_length_m[1:])):
      raise ValueError('channel line arc lengths must be strictly increasing')
    ####
    if any(value is not None and not isfinite(value) for value in self.values):
      raise ValueError('channel line values must be finite or null')
    ####
    object.__setattr__(self, 'arc_length_m', tuple(float(value) for value in self.arc_length_m))
    object.__setattr__(
      self,
      'values',
      tuple(None if value is None else float(value) for value in self.values),
    )
    if self.source_context is not None and self.source_context.frame_id != self.frame_id:
      raise ValueError('channel source context must use the channel frame')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class SectionedTubeLineData:
  """All line-friendly geometry and feature data from one result."""

  geometry: SectionedTubeGeometrySeries
  channels: tuple[SectionedTubeChannelLine, ...]
  source_context: VisualizationSourceContext | None = None

  def __post_init__(self) -> None:
    if any(channel.frame_id != self.geometry.frame_id for channel in self.channels):
      raise ValueError('line data channels must use the geometry frame')
    ####
    if any(channel.arc_length_m != self.geometry.arc_length_m for channel in self.channels):
      raise ValueError('line data channels must use the geometry arc-length axis')
    ####
    contexts = tuple(
      context
      for context in (
        self.source_context,
        self.geometry.source_context,
        *(channel.source_context for channel in self.channels),
      )
      if context is not None
    )
    if contexts and any(context != contexts[0] for context in contexts[1:]):
      raise ValueError('line data source contexts must agree')
    ####
    if self.source_context is not None and self.source_context.frame_id != self.geometry.frame_id:
      raise ValueError('line data source context must use the geometry frame')
    ####
    object.__setattr__(self, 'channels', tuple(self.channels))
  ####
####


@dataclass(frozen=True, slots=True)
class SectionedTubeRenderMesh:
  """Triangle mesh derived from public sectioned-tube geometry.

  ``feature_channels`` are retained as contract objects instead of being
  folded into vertex colors.  A renderer may choose how to display them while
  preserving their semantic names, units, associations, and null validity.
  """

  frame_id: str
  section_count: int
  radial_segments: int
  vertices: tuple[Vector3, ...]
  faces: tuple[tuple[int, int, int], ...]
  face_section_indices: tuple[int, ...]
  feature_channels: tuple[FeatureChannel, ...] = ()
  source_context: VisualizationSourceContext | None = None
  support_definition: SupportDefinition | None = None

  def __post_init__(self) -> None:
    if not self.frame_id:
      raise ValueError('mesh frame_id must not be empty')
    ####
    if self.section_count < 2:
      raise ValueError('mesh section_count must be at least two')
    ####
    if self.radial_segments < 3:
      raise ValueError('mesh radial_segments must be at least three')
    ####
    if not self.vertices:
      raise ValueError('mesh must contain vertices')
    ####
    if len(self.faces) != len(self.face_section_indices):
      raise ValueError('mesh faces and face_section_indices must have matching lengths')
    ####
    normalized_vertices: list[Vector3] = []
    for vertex in self.vertices:
      if len(vertex) != 3 or not all(isfinite(value) for value in vertex):
        raise ValueError('mesh vertices must be finite 3-vectors')
      ####
      normalized_vertices.append((float(vertex[0]), float(vertex[1]), float(vertex[2])))
    ####
    normalized_faces: list[tuple[int, int, int]] = []
    for face in self.faces:
      if len(face) != 3 or any(index < 0 or index >= len(normalized_vertices) for index in face):
        raise ValueError('mesh faces must contain valid vertex indices')
      ####
      normalized_faces.append((int(face[0]), int(face[1]), int(face[2])))
    ####
    if any(index < 0 or index >= self.section_count for index in self.face_section_indices):
      raise ValueError('mesh face section indices must reference sections')
    ####
    object.__setattr__(self, 'vertices', tuple(normalized_vertices))
    object.__setattr__(self, 'faces', tuple(normalized_faces))
    object.__setattr__(self, 'face_section_indices', tuple(int(index) for index in self.face_section_indices))
    object.__setattr__(self, 'feature_channels', tuple(self.feature_channels))
    if self.source_context is not None and self.source_context.frame_id != self.frame_id:
      raise ValueError('mesh source context must use the mesh frame')
    ####
    if self.support_definition is not None and not isinstance(self.support_definition, SupportDefinition):
      raise TypeError('support_definition must be SupportDefinition')
    ####
  ####

  @property
  def minimum_m(self) -> Vector3:
    """Minimum coordinate of the tessellated display geometry."""

    return tuple(min(vertex[axis] for vertex in self.vertices) for axis in range(3))  # type: ignore[return-value]
  ####

  @property
  def maximum_m(self) -> Vector3:
    """Maximum coordinate of the tessellated display geometry."""

    return tuple(max(vertex[axis] for vertex in self.vertices) for axis in range(3))  # type: ignore[return-value]
  ####

  def model_dump(self) -> dict[str, object]:
    """Return a JSON-compatible representation for a renderer adapter."""

    return {
      'schema': 'plume.visual.sectioned-tube-render-mesh@1',
      'capability_id': VISUAL_SECTIONED_TUBE_V1,
      'frame_id': self.frame_id,
      'section_count': self.section_count,
      'radial_segments': self.radial_segments,
      'vertices': [list(vertex) for vertex in self.vertices],
      'faces': [list(face) for face in self.faces],
      'face_section_indices': list(self.face_section_indices),
      'feature_channels': [channel.model_dump(mode='json') for channel in self.feature_channels],
      'support_definition': (
        None
        if self.support_definition is None
        else self.support_definition.model_dump(mode='json')
      ),
      'source_context': None if self.source_context is None else self.source_context.model_dump(),
      'bounds': {
        'minimum_m': list(self.minimum_m),
        'maximum_m': list(self.maximum_m),
      },
    }
  ####
####


@dataclass(frozen=True, slots=True)
class SectionedTubePlaneChannel:
  """One section channel sampled along the polylines of a display-mesh cut."""

  channel_id: str
  semantic: str
  unit: str
  association: FeatureAssociation
  component_index: int
  values_by_polyline: tuple[tuple[ScalarValue, ...], ...]

  def __post_init__(self) -> None:
    if not self.channel_id or not self.semantic or not self.unit:
      raise ValueError('plane-slice channel identity and unit must not be empty')
    ####
    if not isinstance(self.association, FeatureAssociation):
      raise TypeError('plane-slice channel association must use FeatureAssociation')
    ####
    if isinstance(self.component_index, bool) or self.component_index < 0:
      raise ValueError('plane-slice component_index must be nonnegative')
    ####
    polylines = tuple(tuple(values) for values in self.values_by_polyline)
    if any(
      value is not None and (isinstance(value, bool) or not isfinite(value))
      for line in polylines
      for value in line
    ):
      raise ValueError('plane-slice channel values must be finite or null')
    ####
    object.__setattr__(self, 'values_by_polyline', polylines)
  ####
####


@dataclass(frozen=True, slots=True)
class SectionedTubePlaneSlice:
  """Intersection of one exact plane with the declared display mesh.

  Channel values are piecewise-linear interpolations over the deterministic
  display-mesh triangles. A null source value remains masked wherever it
  contributes to an interpolated slice value. This is not a physical flow-field
  slice.
  """

  frame_id: str
  time_s: float
  plane_origin_m: Vector3
  plane_normal: Vector3
  polylines_m: tuple[tuple[Vector3, ...], ...]
  radial_segments: int
  source_context: VisualizationSourceContext
  channels: tuple[SectionedTubePlaneChannel, ...] = ()
  geometry_interpretation: str = 'tessellated-sectioned-tube-display-mesh'
  channel_interpretation: str = 'piecewise-linear-display-mesh'
  support_definition: SupportDefinition | None = None

  def __post_init__(self) -> None:
    if not self.frame_id or not isfinite(self.time_s):
      raise ValueError('plane slice requires a frame and finite time')
    ####
    if any(
      isinstance(value, bool)
      for value in (*self.plane_origin_m, *self.plane_normal)
    ):
      raise ValueError('plane coordinates must not contain boolean values')
    ####
    if len(self.plane_origin_m) != 3 or not all(
      isfinite(value) for value in self.plane_origin_m
    ):
      raise ValueError('plane origin must be a finite 3-vector')
    ####
    if len(self.plane_normal) != 3 or not all(
      isfinite(value) for value in self.plane_normal
    ):
      raise ValueError('plane normal must be a finite 3-vector')
    ####
    if abs(sqrt(sum(value * value for value in self.plane_normal)) - 1.0) > 1.0e-9:
      raise ValueError('plane normal must be unit length')
    ####
    if (
      isinstance(self.radial_segments, bool)
      or not isinstance(self.radial_segments, int)
      or self.radial_segments < 3
    ):
      raise ValueError('radial_segments must be an integer of at least three')
    ####
    polylines = tuple(
      tuple(tuple(float(value) for value in point) for point in line)
      for line in self.polylines_m
    )
    if any(
      len(line) < 2
      or any(
        len(point) != 3 or not all(isfinite(value) for value in point)
        for point in line
      )
      for line in polylines
    ):
      raise ValueError('plane slice polylines must contain finite 3D segments')
    ####
    channels = tuple(self.channels)
    if any(not isinstance(channel, SectionedTubePlaneChannel) for channel in channels):
      raise TypeError('channels must contain SectionedTubePlaneChannel values')
    ####
    if len({(channel.channel_id, channel.component_index) for channel in channels}) != len(channels):
      raise ValueError('plane-slice channel components must be unique')
    ####
    for channel in channels:
      if len(channel.values_by_polyline) != len(polylines) or any(
        len(values) != len(line)
        for values, line in zip(channel.values_by_polyline, polylines, strict=True)
      ):
        raise ValueError('plane-slice channel values must align with contour points')
      ####
    ####
    if not isinstance(self.source_context, VisualizationSourceContext):
      raise TypeError('source_context must be VisualizationSourceContext')
    ####
    if self.source_context.frame_id != self.frame_id:
      raise ValueError('plane-slice source context must use the slice frame')
    ####
    if self.source_context.actual_time_s != self.time_s:
      raise ValueError('plane-slice source context time must match the slice time')
    ####
    if self.support_definition is not None and not isinstance(self.support_definition, SupportDefinition):
      raise TypeError('support_definition must be SupportDefinition')
    ####
    object.__setattr__(self, 'plane_origin_m', tuple(float(value) for value in self.plane_origin_m))
    object.__setattr__(self, 'plane_normal', tuple(float(value) for value in self.plane_normal))
    object.__setattr__(self, 'polylines_m', polylines)
    object.__setattr__(self, 'channels', channels)
  ####

  def model_dump(self) -> dict[str, Any]:
    """Return geometry, masks, and exact source/view identity as JSON data."""

    return {
      'schema': 'plume.visual.sectioned-tube-plane-slice@1',
      'frame_id': self.frame_id,
      'time_s': self.time_s,
      'plane_origin_m': list(self.plane_origin_m),
      'plane_normal': list(self.plane_normal),
      'radial_segments': self.radial_segments,
      'polylines_m': [[list(point) for point in line] for line in self.polylines_m],
      'channels': [
        {
          'channel_id': channel.channel_id,
          'semantic': channel.semantic,
          'unit': channel.unit,
          'association': channel.association.value,
          'component_index': channel.component_index,
          'values_by_polyline': [list(line) for line in channel.values_by_polyline],
        }
        for channel in self.channels
      ],
      'geometry_interpretation': self.geometry_interpretation,
      'channel_interpretation': self.channel_interpretation,
      'support_definition': (
        None
        if self.support_definition is None
        else self.support_definition.model_dump(mode='json')
      ),
      'source_context': self.source_context.model_dump(),
    }
  ####
####


def _require_renderable_result(result: object) -> SectionedTubeResult:
  if not isinstance(result, SectionedTubeResult):
    raise TypeError('result must be an exhaust_plume.api SectionedTubeResult')
  ####
  try:
    _check_result_envelope(result.envelope)
  except ValueError as error:
    raise ValueError(str(error).replace('product result', 'sectioned-tube result')) from error
  ####
  return result
####


def extract_sectioned_tube_geometry(result: SectionedTubeResult) -> SectionedTubeGeometrySeries:
  """Extract contract geometry as aligned line-friendly arrays."""

  checked = _require_renderable_result(result)
  sections = checked.payload.sections
  return SectionedTubeGeometrySeries(
    frame_id=checked.envelope.frame.frame_id,
    arc_length_m=tuple(section.arc_length_m for section in sections),
    centerline_m=tuple(_as_vector3(section.center_m) for section in sections),
    tangent=tuple(_as_vector3(section.tangent) for section in sections),
    normal_1=tuple(_as_vector3(section.normal_1) for section in sections),
    normal_2=tuple(_as_vector3(section.normal_2) for section in sections),
    semi_axis_1_m=tuple(section.semi_axis_1_m for section in sections),
    semi_axis_2_m=tuple(section.semi_axis_2_m for section in sections),
    source_context=_source_context(checked.envelope),
    support_definition=checked.payload.support_definition,
  )
####


def extract_sectioned_tube_channel_lines(
  result: SectionedTubeResult,
  *,
  channel_id: str | None = None,
) -> tuple[SectionedTubeChannelLine, ...]:
  """Extract feature channels without discarding component or validity data.

  A multi-component channel yields one line per component.  Null values remain
  null so a plotting or analysis consumer can distinguish missing samples from
  zero-valued samples.
  """

  checked = _require_renderable_result(result)
  channels = checked.payload.feature_channels
  if channel_id is not None:
    channels = tuple(channel for channel in channels if channel.channel_id == channel_id)
    if not channels:
      available = ', '.join(channel.channel_id for channel in checked.payload.feature_channels) or '<none>'
      raise KeyError(f'unknown feature channel {channel_id!r}; available: {available}')
    ####
  ####
  arc_lengths = tuple(section.arc_length_m for section in checked.payload.sections)
  frame_id = checked.envelope.frame.frame_id
  source_context = _source_context(checked.envelope)
  lines: list[SectionedTubeChannelLine] = []
  for channel in channels:
    for component_index in range(channel.component_count):
      values = tuple(
        channel.values[section_index * channel.component_count + component_index]
        for section_index in range(len(arc_lengths))
      )
      lines.append(SectionedTubeChannelLine(
        frame_id=frame_id,
        channel_id=channel.channel_id,
        semantic=channel.semantic,
        unit=channel.unit,
        association=channel.association,
        component_index=component_index,
        arc_length_m=arc_lengths,
        values=values,
        source_context=source_context,
      ))
    ####
  ####
  return tuple(lines)
####


def extract_sectioned_tube_line_data(
  result: SectionedTubeResult,
  *,
  channel_id: str | None = None,
) -> SectionedTubeLineData:
  """Extract geometry and optional feature lines in one renderer-neutral object."""

  checked = _require_renderable_result(result)
  return SectionedTubeLineData(
    geometry=extract_sectioned_tube_geometry(checked),
    channels=extract_sectioned_tube_channel_lines(checked, channel_id=channel_id),
    source_context=_source_context(checked.envelope),
  )
####


def build_sectioned_tube_render_mesh(
  result: SectionedTubeResult,
  *,
  radial_segments: int = 24,
  cap_ends: bool = True,
) -> SectionedTubeRenderMesh:
  """Tessellate public section frames into a deterministic display mesh.

  The ring point is constructed directly from ``normal_1`` and ``normal_2``:

  ``center + semi_axis_1*cos(theta)*normal_1 + semi_axis_2*sin(theta)*normal_2``.

  This preserves the section frame supplied by the contract and does not infer
  orientation from a private solver or from a fixed world axis.
  """

  checked = _require_renderable_result(result)
  if isinstance(radial_segments, bool) or not isinstance(radial_segments, int):
    raise TypeError('radial_segments must be an integer')
  ####
  if radial_segments < 3:
    raise ValueError('radial_segments must be at least three')
  ####
  sections = checked.payload.sections
  vertices: list[Vector3] = []
  faces: list[tuple[int, int, int]] = []
  face_section_indices: list[int] = []
  for section in sections:
    for radial_index in range(radial_segments):
      angle = 2.0 * pi * radial_index / radial_segments
      cosine = cos(angle)
      sine = sin(angle)
      vertices.append((
        section.center_m[0]
        + section.semi_axis_1_m * cosine * section.normal_1[0]
        + section.semi_axis_2_m * sine * section.normal_2[0],
        section.center_m[1]
        + section.semi_axis_1_m * cosine * section.normal_1[1]
        + section.semi_axis_2_m * sine * section.normal_2[1],
        section.center_m[2]
        + section.semi_axis_1_m * cosine * section.normal_1[2]
        + section.semi_axis_2_m * sine * section.normal_2[2],
      ))
    ####
  ####
  for section_index in range(len(sections) - 1):
    first_ring = section_index * radial_segments
    second_ring = (section_index + 1) * radial_segments
    for radial_index in range(radial_segments):
      next_index = (radial_index + 1) % radial_segments
      a = first_ring + radial_index
      b = first_ring + next_index
      c = second_ring + radial_index
      d = second_ring + next_index
      faces.extend(((a, c, b), (b, c, d)))
      face_section_indices.extend((section_index, section_index))
    ####
  ####
  if cap_ends:
    start_center = len(vertices)
    vertices.append(_as_vector3(sections[0].center_m))
    end_center = len(vertices)
    vertices.append(_as_vector3(sections[-1].center_m))
    first_ring = 0
    last_ring = (len(sections) - 1) * radial_segments
    for radial_index in range(radial_segments):
      next_index = (radial_index + 1) % radial_segments
      faces.append((start_center, first_ring + next_index, first_ring + radial_index))
      face_section_indices.append(0)
      faces.append((end_center, last_ring + radial_index, last_ring + next_index))
      face_section_indices.append(len(sections) - 1)
    ####
  ####
  return SectionedTubeRenderMesh(
    frame_id=checked.envelope.frame.frame_id,
    section_count=len(sections),
    radial_segments=radial_segments,
    vertices=tuple(vertices),
    faces=tuple(faces),
    face_section_indices=tuple(face_section_indices),
    feature_channels=tuple(checked.payload.feature_channels),
    source_context=_source_context(checked.envelope),
    support_definition=checked.payload.support_definition,
  )
####


def slice_sectioned_tube_plane(
  result: SectionedTubeResult,
  *,
  plane_origin_m: Vector3,
  plane_normal: Vector3,
  radial_segments: int = 32,
) -> SectionedTubePlaneSlice:
  """Intersect one exact plane with the contract-derived display mesh.

  Geometry and feature channels are interpolated over the same deterministic
  triangles. Null feature values remain masked wherever they contribute to an
  interpolated point. The output is a display-mesh slice, not a physical
  flow-field slice.
  """

  checked = _require_renderable_result(result)
  origin_values = tuple(plane_origin_m)
  normal_values = tuple(plane_normal)
  if any(
    isinstance(value, bool)
    for value in (*origin_values, *normal_values)
  ):
    raise ValueError('plane coordinates must not contain boolean values')
  ####
  origin = tuple(float(value) for value in origin_values)
  normal = tuple(float(value) for value in normal_values)
  if len(origin) != 3 or not all(isfinite(value) for value in origin):
    raise ValueError('plane_origin_m must be a finite 3-vector')
  ####
  if len(normal) != 3 or not all(isfinite(value) for value in normal):
    raise ValueError('plane_normal must be a finite 3-vector')
  ####
  normal_length = sqrt(sum(value * value for value in normal))
  if not isfinite(normal_length) or normal_length <= 1.0e-15:
    raise ValueError('plane_normal must have a finite positive length')
  ####
  unit_normal: Vector3 = tuple(value / normal_length for value in normal)  # type: ignore[assignment]
  mesh = build_sectioned_tube_render_mesh(
    checked,
    radial_segments=radial_segments,
    cap_ends=True,
  )
  line_data = extract_sectioned_tube_line_data(checked)
  section_count = len(line_data.geometry.arc_length_m)
  ring_vertex_count = section_count * radial_segments
  vertex_section_indices = [
    vertex_index // radial_segments
    for vertex_index in range(ring_vertex_count)
  ]
  if len(mesh.vertices) == ring_vertex_count + 2:
    vertex_section_indices.extend((0, section_count - 1))
  ####
  if len(vertex_section_indices) != len(mesh.vertices):
    raise ValueError('display mesh vertices do not align with section channel samples')
  ####
  channel_keys = tuple(
    (channel.channel_id, channel.component_index)
    for channel in line_data.channels
  )
  vertex_channel_values = {
    key: tuple(channel.values[index] for index in vertex_section_indices)
    for key, channel in zip(channel_keys, line_data.channels, strict=True)
  }
  extent = max(
    max(vertex[axis] for vertex in mesh.vertices)
    - min(vertex[axis] for vertex in mesh.vertices)
    for axis in range(3)
  )
  tolerance = max(1.0e-12, extent * 1.0e-10)

  def point_key(point: Vector3) -> tuple[int, int, int]:
    return tuple(int(round(value / tolerance)) for value in point)  # type: ignore[return-value]
  ####

  node_points: dict[tuple[int, int, int], Vector3] = {}
  node_channel_candidates: dict[
    tuple[int, int, int],
    dict[tuple[str, int], list[ScalarValue]],
  ] = {}
  segment_keys: set[
    tuple[tuple[int, int, int], tuple[int, int, int]]
  ] = set()
  coplanar_edge_counts: dict[
    tuple[tuple[int, int, int], tuple[int, int, int]],
    int,
  ] = {}

  def retain_point(
    point: Vector3,
    channel_values: dict[tuple[str, int], ScalarValue] | None = None,
  ) -> tuple[int, int, int]:
    key = point_key(point)
    node_points.setdefault(key, point)
    if channel_values is not None:
      candidates = node_channel_candidates.setdefault(key, {})
      for name, value in channel_values.items():
        candidates.setdefault(name, []).append(value)
      ####
    ####
    return key
  ####

  def retain_segment(first: Vector3, second: Vector3) -> None:
    first_key = point_key(first)
    second_key = point_key(second)
    node_points.setdefault(first_key, first)
    node_points.setdefault(second_key, second)
    if first_key == second_key:
      return
    ####
    segment_keys.add(
      (first_key, second_key)
      if first_key < second_key
      else (second_key, first_key)
    )
  ####

  for face in mesh.faces:
    triangle = tuple(mesh.vertices[index] for index in face)
    triangle_channels = tuple(
      {
        key: values[vertex_index]
        for key, values in vertex_channel_values.items()
      }
      for vertex_index in face
    )
    distances = tuple(
      sum((point[axis] - origin[axis]) * unit_normal[axis] for axis in range(3))
      for point in triangle
    )
    if all(abs(distance) <= tolerance for distance in distances):
      for edge_index in range(3):
        first_key = retain_point(triangle[edge_index], triangle_channels[edge_index])
        following_index = (edge_index + 1) % 3
        second_key = retain_point(
          triangle[following_index],
          triangle_channels[following_index],
        )
        edge_key = (
          (first_key, second_key)
          if first_key < second_key
          else (second_key, first_key)
        )
        coplanar_edge_counts[edge_key] = coplanar_edge_counts.get(edge_key, 0) + 1
      ####
      continue
    ####

    intersections: dict[tuple[int, int, int], Vector3] = {}
    for edge_index in range(3):
      following_index = (edge_index + 1) % 3
      first = triangle[edge_index]
      second = triangle[following_index]
      first_distance = distances[edge_index]
      second_distance = distances[following_index]
      first_on_plane = abs(first_distance) <= tolerance
      second_on_plane = abs(second_distance) <= tolerance
      if first_on_plane:
        intersections[
          retain_point(first, triangle_channels[edge_index])
        ] = first
      ####
      if second_on_plane:
        intersections[
          retain_point(second, triangle_channels[following_index])
        ] = second
      ####
      if (
        (first_distance < -tolerance and second_distance > tolerance)
        or (first_distance > tolerance and second_distance < -tolerance)
      ):
        fraction = first_distance / (first_distance - second_distance)
        crossing: Vector3 = (
          first[0] + fraction * (second[0] - first[0]),
          first[1] + fraction * (second[1] - first[1]),
          first[2] + fraction * (second[2] - first[2]),
        )
        crossing_channels: dict[tuple[str, int], ScalarValue] = {}
        for key in channel_keys:
          first_value = triangle_channels[edge_index][key]
          second_value = triangle_channels[following_index][key]
          crossing_channels[key] = (
            None
            if first_value is None or second_value is None
            else first_value * (1.0 - fraction) + second_value * fraction
          )
        ####
        intersections[retain_point(crossing, crossing_channels)] = crossing
      ####
    ####
    if len(intersections) == 2:
      first, second = intersections.values()
      retain_segment(first, second)
    ####
  ####

  for (first_key, second_key), face_count in coplanar_edge_counts.items():
    if face_count == 1:
      retain_segment(node_points[first_key], node_points[second_key])
    ####
  ####

  adjacency: dict[
    tuple[int, int, int],
    list[tuple[tuple[int, int, int], tuple[int, int, int]]],
  ] = {}
  for edge in sorted(segment_keys):
    adjacency.setdefault(edge[0], []).append(edge)
    adjacency.setdefault(edge[1], []).append(edge)
  ####
  unused = set(segment_keys)

  def walk(
    start: tuple[int, int, int],
    first_edge: tuple[tuple[int, int, int], tuple[int, int, int]],
  ) -> tuple[tuple[int, int, int], ...]:
    line = [start]
    current = start
    edge = first_edge
    while edge in unused:
      unused.remove(edge)
      following = edge[1] if edge[0] == current else edge[0]
      line.append(following)
      if following == start:
        break
      ####
      next_edges = [candidate for candidate in adjacency[following] if candidate in unused]
      if len(next_edges) != 1:
        break
      ####
      current = following
      edge = next_edges[0]
    ####
    return tuple(line)
  ####

  polyline_keys: list[tuple[tuple[int, int, int], ...]] = []
  for node in sorted(adjacency):
    if len(adjacency[node]) == 2:
      continue
    ####
    for edge in adjacency[node]:
      if edge in unused:
        polyline_keys.append(walk(node, edge))
      ####
    ####
  ####
  while unused:
    edge = min(unused)
    polyline_keys.append(walk(edge[0], edge))
  ####

  polylines = tuple(
    tuple(node_points[key] for key in line)
    for line in polyline_keys
  )

  def resolved_channel_value(
    node: tuple[int, int, int],
    channel_key: tuple[str, int],
  ) -> ScalarValue:
    values = node_channel_candidates.get(node, {}).get(channel_key, [])
    if not values or any(value is None for value in values):
      return None
    ####
    numeric_values = tuple(value for value in values if value is not None)
    reference = numeric_values[0]
    channel_tolerance = 1.0e-9 * max(1.0, *(abs(value) for value in numeric_values))
    if any(abs(value - reference) > channel_tolerance for value in numeric_values[1:]):
      raise ValueError('display-mesh channel interpolation is inconsistent at a shared slice vertex')
    ####
    return sum(numeric_values) / len(numeric_values)
  ####

  sliced_channels = tuple(
    SectionedTubePlaneChannel(
      channel_id=channel.channel_id,
      semantic=channel.semantic,
      unit=channel.unit,
      association=channel.association,
      component_index=channel.component_index,
      values_by_polyline=tuple(
        tuple(resolved_channel_value(node, key) for node in line)
        for line in polyline_keys
      ),
    )
    for key, channel in zip(channel_keys, line_data.channels, strict=True)
  )
  return SectionedTubePlaneSlice(
    frame_id=mesh.frame_id,
    time_s=checked.envelope.actual_time_s,
    plane_origin_m=origin,  # type: ignore[arg-type]
    plane_normal=unit_normal,
    polylines_m=polylines,
    radial_segments=radial_segments,
    source_context=_source_context(checked.envelope),
    channels=sliced_channels,
    support_definition=mesh.support_definition,
  )
####


@dataclass(frozen=True, slots=True)
class SpectralRadiantIntensityGrid:
  """Renderer-neutral wavelength/direction grid for the signature product."""

  frame_id: str
  directions: tuple[Vector3, ...]
  wavelengths_m: tuple[float, ...]
  radiant_intensity_W_sr_m: tuple[tuple[ScalarValue, ...], ...]
  validity_mask: tuple[tuple[bool, ...], ...]
  uncertainty: dict[str, Any]
  source_context: VisualizationSourceContext | None = None

  def __post_init__(self) -> None:
    directions = tuple(
      _validated_vector3(f'spectral-intensity direction {index}', direction, unit=True)
      for index, direction in enumerate(self.directions)
    )
    if not self.frame_id:
      raise ValueError('spectral-intensity grid frame_id must not be empty')
    ####
    if not self.directions or not self.wavelengths_m:
      raise ValueError('spectral-intensity grid axes must not be empty')
    ####
    if len(self.radiant_intensity_W_sr_m) != len(self.directions):
      raise ValueError('spectral-intensity direction axis does not match directions')
    ####
    if len(self.validity_mask) != len(self.directions):
      raise ValueError('spectral-intensity validity axis does not match directions')
    ####
    _validate_wavelength_axis(self.wavelengths_m, 'spectral-intensity wavelengths')
    wavelength_count = len(self.wavelengths_m)
    for direction_index, (values, validity) in enumerate(zip(
      self.radiant_intensity_W_sr_m,
      self.validity_mask,
    )):
      if len(values) != wavelength_count or len(validity) != wavelength_count:
        raise ValueError('spectral-intensity wavelength axes do not match')
      ####
      if any(not isinstance(valid, bool) for valid in validity):
        raise ValueError('spectral-intensity validity values must be booleans')
      ####
      if any(
        valid != (value is not None)
        for value, valid in zip(values, validity, strict=True)
      ):
        raise ValueError('spectral-intensity values and validity mask disagree')
      ####
      if any(
        value is not None
        and (isinstance(value, bool) or not isfinite(value) or value < 0.)
        for value in values
      ):
        raise ValueError('spectral-intensity values must be finite and nonnegative')
      ####
    ####
    object.__setattr__(self, 'directions', directions)
    object.__setattr__(self, 'wavelengths_m', tuple(float(value) for value in self.wavelengths_m))
    object.__setattr__(
      self,
      'radiant_intensity_W_sr_m',
      tuple(
        tuple(None if value is None else float(value) for value in row)
        for row in self.radiant_intensity_W_sr_m
      ),
    )
    object.__setattr__(self, 'validity_mask', tuple(tuple(row) for row in self.validity_mask))
    object.__setattr__(self, 'uncertainty', dict(self.uncertainty))
    if self.source_context is not None and self.source_context.frame_id != self.frame_id:
      raise ValueError('spectral-intensity source context must use the grid frame')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class SpectralRadiantIntensityLine:
  """One exact direction's wavelength line and its source uncertainty metadata.

  The uncertainty payload is preserved verbatim because the compatibility
  contract permits provider-defined schemas. Consumers can use
  ``direction_index`` to interpret any declared direction-by-wavelength data;
  this adapter does not guess or rewrite that schema.
  """

  frame_id: str
  direction_index: int
  direction: Vector3
  wavelengths_m: tuple[float, ...]
  values_W_sr_m: tuple[ScalarValue, ...]
  validity_mask: tuple[bool, ...]
  source_context: VisualizationSourceContext | None = None
  uncertainty: dict[str, Any] = field(default_factory=dict)

  def __post_init__(self) -> None:
    if not self.frame_id:
      raise ValueError('spectral-intensity line frame_id must not be empty')
    ####
    if (
      isinstance(self.direction_index, bool)
      or not isinstance(self.direction_index, int)
      or self.direction_index < 0
    ):
      raise ValueError('spectral-intensity line direction_index must be a nonnegative integer')
    ####
    direction = _validated_vector3('spectral-intensity line direction', self.direction, unit=True)
    _validate_wavelength_axis(self.wavelengths_m, 'spectral-intensity line wavelengths')
    if len(self.wavelengths_m) != len(self.values_W_sr_m) or len(self.wavelengths_m) != len(self.validity_mask):
      raise ValueError('spectral-intensity line axes must have matching lengths')
    ####
    if any(not isinstance(valid, bool) for valid in self.validity_mask):
      raise ValueError('spectral-intensity line validity values must be booleans')
    ####
    if any(valid != (value is not None) for value, valid in zip(
      self.values_W_sr_m,
      self.validity_mask,
      strict=True,
    )):
      raise ValueError('spectral-intensity line values and validity mask disagree')
    ####
    if any(
      value is not None
      and (isinstance(value, bool) or not isfinite(value) or value < 0.)
      for value in self.values_W_sr_m
    ):
      raise ValueError('spectral-intensity line values must be finite and nonnegative')
    ####
    object.__setattr__(self, 'direction', direction)
    object.__setattr__(self, 'wavelengths_m', tuple(float(value) for value in self.wavelengths_m))
    object.__setattr__(
      self,
      'values_W_sr_m',
      tuple(None if value is None else float(value) for value in self.values_W_sr_m),
    )
    object.__setattr__(self, 'validity_mask', tuple(self.validity_mask))
    object.__setattr__(self, 'uncertainty', dict(self.uncertainty))
    if self.source_context is not None and self.source_context.frame_id != self.frame_id:
      raise ValueError('spectral-intensity line source context must use the line frame')
    ####
  ####
####


def extract_spectral_radiant_intensity_grid(
  result: SpectralRadiantIntensityResult,
) -> SpectralRadiantIntensityGrid:
  """Extract the signature product as a renderer-neutral spectral grid."""

  if not isinstance(result, SpectralRadiantIntensityResult):
    raise TypeError('result must be an exhaust_plume.api SpectralRadiantIntensityResult')
  ####
  _check_result_envelope(result.envelope)
  payload = result.payload
  return SpectralRadiantIntensityGrid(
    frame_id=result.envelope.frame.frame_id,
    directions=tuple(_as_vector3(direction) for direction in payload.directions),
    wavelengths_m=tuple(payload.wavelengths_m),
    radiant_intensity_W_sr_m=tuple(
      tuple(value for value in row)
      for row in payload.radiant_intensity_W_sr_m
    ),
    validity_mask=tuple(tuple(row) for row in payload.validity_mask),
    uncertainty=payload.uncertainty,
    source_context=_source_context(result.envelope),
  )
####


def extract_spectral_radiant_intensity_lines(
  result: SpectralRadiantIntensityResult,
  *,
  direction_index: int | None = None,
) -> tuple[SpectralRadiantIntensityLine, ...]:
  """Extract one wavelength line per requested signature direction."""

  grid = extract_spectral_radiant_intensity_grid(result)
  if direction_index is None:
    selected_indices = tuple(range(len(grid.directions)))
  else:
    direction_index = _selected_index(
      direction_index,
      len(grid.directions),
      'direction_index',
    )
    selected_indices = (direction_index,)
  ####
  return tuple(
    SpectralRadiantIntensityLine(
      frame_id=grid.frame_id,
      direction_index=index,
      direction=grid.directions[index],
      wavelengths_m=grid.wavelengths_m,
      values_W_sr_m=grid.radiant_intensity_W_sr_m[index],
      validity_mask=grid.validity_mask[index],
      source_context=grid.source_context,
      uncertainty=grid.uncertainty,
    )
    for index in selected_indices
  )
####


@dataclass(frozen=True, slots=True)
class SpectralRayTransferLine:
  """One ray's spectrum and ray-domain metadata.

  The standard API exposes origin/direction and item status here; it does not
  expose a plume intersection interval, so this adapter does not infer one.
  """

  frame_id: str
  ray_id: str
  origin_m: Vector3
  direction: Vector3
  wavelengths_m: tuple[float, ...]
  source_radiance_W_m2_sr_m: tuple[ScalarValue, ...]
  background_transmittance: tuple[ScalarValue, ...]
  validity_mask: tuple[bool, ...]
  item_status: ItemStatus
  source_context: VisualizationSourceContext | None = None

  def __post_init__(self) -> None:
    if not self.frame_id or not self.ray_id:
      raise ValueError('ray-transfer line frame_id and ray_id must not be empty')
    ####
    origin = _validated_vector3('ray-transfer line origin', self.origin_m)
    direction = _validated_vector3('ray-transfer line direction', self.direction, unit=True)
    _validate_wavelength_axis(self.wavelengths_m, 'ray-transfer line wavelengths')
    if not (
      len(self.wavelengths_m) == len(self.source_radiance_W_m2_sr_m)
      == len(self.background_transmittance) == len(self.validity_mask)
    ):
      raise ValueError('ray-transfer line wavelength axes must have matching lengths')
    ####
    if not isinstance(self.item_status, ItemStatus):
      raise ValueError('ray-transfer line item_status must use ItemStatus')
    ####
    if any(not isinstance(valid, bool) for valid in self.validity_mask):
      raise ValueError('ray-transfer line validity values must be booleans')
    ####
    if any(
      source is not None
      and (isinstance(source, bool) or not isfinite(source) or source < 0.)
      for source in self.source_radiance_W_m2_sr_m
    ):
      raise ValueError('ray-transfer source radiance must be finite and nonnegative or null')
    ####
    if any(
      transmittance is not None
      and (
        isinstance(transmittance, bool)
        or not isfinite(transmittance)
        or not 0. <= transmittance <= 1.
      )
      for transmittance in self.background_transmittance
    ):
      raise ValueError('ray-transfer background transmittance must be finite in [0, 1] or null')
    ####
    if any(
      valid != (source is not None and transmittance is not None)
      for source, transmittance, valid in zip(
        self.source_radiance_W_m2_sr_m,
        self.background_transmittance,
        self.validity_mask,
        strict=True,
      )
    ):
      raise ValueError('ray-transfer line values and validity mask disagree')
    ####
    object.__setattr__(self, 'origin_m', origin)
    object.__setattr__(self, 'direction', direction)
    object.__setattr__(self, 'wavelengths_m', tuple(float(value) for value in self.wavelengths_m))
    object.__setattr__(
      self,
      'source_radiance_W_m2_sr_m',
      tuple(None if value is None else float(value) for value in self.source_radiance_W_m2_sr_m),
    )
    object.__setattr__(
      self,
      'background_transmittance',
      tuple(None if value is None else float(value) for value in self.background_transmittance),
    )
    object.__setattr__(self, 'validity_mask', tuple(self.validity_mask))
    if self.source_context is not None and self.source_context.frame_id != self.frame_id:
      raise ValueError('ray-transfer line source context must use the line frame')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class SpectralRayTransferData:
  """All ray lines sharing one resolved-transfer wavelength axis."""

  frame_id: str
  wavelengths_m: tuple[float, ...]
  lines: tuple[SpectralRayTransferLine, ...]
  source_context: VisualizationSourceContext | None = None
  next_page_token: str | None = None

  def __post_init__(self) -> None:
    if not self.frame_id or not self.lines:
      raise ValueError('ray-transfer data requires a frame and at least one line')
    ####
    _validate_wavelength_axis(self.wavelengths_m, 'ray-transfer data wavelengths')
    if any(line.frame_id != self.frame_id for line in self.lines):
      raise ValueError('ray-transfer lines must use the shared frame')
    ####
    if len({line.ray_id for line in self.lines}) != len(self.lines):
      raise ValueError('ray-transfer line ray IDs must be unique')
    ####
    if any(line.wavelengths_m != self.wavelengths_m for line in self.lines):
      raise ValueError('ray-transfer lines must use the shared wavelength axis')
    ####
    contexts = tuple(
      context
      for context in (
        self.source_context,
        *(line.source_context for line in self.lines),
      )
      if context is not None
    )
    if contexts and any(context != contexts[0] for context in contexts[1:]):
      raise ValueError('ray-transfer source contexts must agree')
    ####
    if self.source_context is not None and self.source_context.frame_id != self.frame_id:
      raise ValueError('ray-transfer data source context must use the shared frame')
    ####
    object.__setattr__(self, 'wavelengths_m', tuple(float(value) for value in self.wavelengths_m))
    object.__setattr__(self, 'lines', tuple(self.lines))
  ####
####


def extract_spectral_ray_transfer_lines(
  result: SpectralRayTransferResult,
  *,
  ray_id: str | None = None,
) -> tuple[SpectralRayTransferLine, ...]:
  """Extract ray spectra, geometry, and status without inferring intersections."""

  if not isinstance(result, SpectralRayTransferResult):
    raise TypeError('result must be an exhaust_plume.api SpectralRayTransferResult')
  ####
  _check_result_envelope(result.envelope)
  payload = result.payload
  selected_indices = tuple(
    index for index, candidate in enumerate(payload.ray_ids)
    if ray_id is None or candidate == ray_id
  )
  if ray_id is not None and not selected_indices:
    raise KeyError(f'unknown ray_id {ray_id!r}')
  ####
  return tuple(
    SpectralRayTransferLine(
      frame_id=result.envelope.frame.frame_id,
      ray_id=payload.ray_ids[index],
      origin_m=_as_vector3(payload.origins_m[index]),
      direction=_as_vector3(payload.directions[index]),
      wavelengths_m=tuple(payload.wavelengths_m),
      source_radiance_W_m2_sr_m=tuple(payload.source_radiance_W_m2_sr_m[index]),
      background_transmittance=tuple(payload.background_transmittance[index]),
      validity_mask=tuple(payload.validity_mask[index]),
      item_status=payload.item_status[index],
      source_context=_source_context(result.envelope),
    )
    for index in selected_indices
  )
####


def extract_spectral_ray_transfer_data(
  result: SpectralRayTransferResult,
  *,
  ray_id: str | None = None,
) -> SpectralRayTransferData:
  """Extract ray-transfer lines with their shared spectral axis."""

  if not isinstance(result, SpectralRayTransferResult):
    raise TypeError('result must be an exhaust_plume.api SpectralRayTransferResult')
  ####
  lines = extract_spectral_ray_transfer_lines(result, ray_id=ray_id)
  return SpectralRayTransferData(
    frame_id=result.envelope.frame.frame_id,
    wavelengths_m=tuple(result.payload.wavelengths_m),
    lines=lines,
    source_context=_source_context(result.envelope),
    next_page_token=result.payload.next_page_token,
  )
####


@dataclass(frozen=True, slots=True)
class PlumeFluxSectionGlyph:
  """Renderer-neutral scalar/vector glyph data for one flux section."""

  frame_id: str
  section_frame_id: str
  time_s: float
  section_translation_m: Vector3
  section_rotation_xyzw: tuple[float, float, float, float]
  normal: Vector3
  area_m2: float
  mass_flow_kgps: float
  momentum_flux_N: Vector3
  total_energy_flow_W: float
  species_mass_flows_kgps: tuple[tuple[str, float], ...]
  pressure_Pa: float
  ambient_pressure_Pa: float
  pressure_match_relative_residual: float
  cross_section_second_moment_m2: Matrix2
  source_context: VisualizationSourceContext | None = None
  uncertainty: dict[str, Any] = field(default_factory=dict)
  section_frame: FrameRef | None = None
  payload_provenance: Provenance | None = None
  payload_applicability: Applicability | None = None

  def __post_init__(self) -> None:
    if not self.frame_id or not self.section_frame_id:
      raise ValueError('flux glyph frame IDs must not be empty')
    ####
    if not isfinite(self.time_s):
      raise ValueError('flux glyph time must be finite')
    ####
    translation = _validated_vector3('flux glyph section translation', self.section_translation_m)
    normal = _validated_vector3('flux glyph normal', self.normal, unit=True)
    momentum = _validated_vector3('flux glyph momentum flux', self.momentum_flux_N)
    if len(self.section_rotation_xyzw) != 4:
      raise ValueError('flux glyph section rotation must have four components')
    ####
    if any(isinstance(value, bool) for value in self.section_rotation_xyzw):
      raise ValueError('flux glyph section rotation must contain numeric values')
    ####
    rotation = tuple(float(value) for value in self.section_rotation_xyzw)
    if not all(isfinite(value) for value in rotation):
      raise ValueError('flux glyph section rotation must be finite')
    ####
    rotation_norm_sq = sum(value * value for value in rotation)
    if not 0.999_999 <= rotation_norm_sq <= 1.000_001:
      raise ValueError('flux glyph section rotation must be a unit quaternion')
    ####
    if len(self.cross_section_second_moment_m2) != 2 or any(
      len(row) != 2 for row in self.cross_section_second_moment_m2
    ):
      raise ValueError('flux glyph second moment must be a 2x2 matrix')
    ####
    if any(
      isinstance(value, bool)
      for row in self.cross_section_second_moment_m2
      for value in row
    ):
      raise ValueError('flux glyph second moment must contain numeric values')
    ####
    moment = tuple(
      tuple(float(value) for value in row)
      for row in self.cross_section_second_moment_m2
    )
    if any(not isfinite(value) for row in moment for value in row):
      raise ValueError('flux glyph second moment must be finite')
    ####
    if abs(moment[0][1] - moment[1][0]) > 1.e-12:
      raise ValueError('flux glyph second moment must be symmetric')
    ####
    determinant = moment[0][0] * moment[1][1] - moment[0][1] * moment[1][0]
    if moment[0][0] < -1.e-12 or moment[1][1] < -1.e-12 or determinant < -1.e-12:
      raise ValueError('flux glyph second moment must be positive semidefinite')
    ####
    if len(self.species_mass_flows_kgps) != len({species_id for species_id, _ in self.species_mass_flows_kgps}):
      raise ValueError('flux glyph species IDs must be unique')
    ####
    species = tuple(
      (species_id, float(mass_flow))
      for species_id, mass_flow in self.species_mass_flows_kgps
    )
    if any(not isinstance(species_id, str) or not species_id for species_id, _ in species):
      raise ValueError('flux glyph species IDs must be nonempty strings')
    ####
    if any(
      isinstance(mass_flow, bool) or not isfinite(mass_flow) or mass_flow < 0.
      for _, mass_flow in self.species_mass_flows_kgps
    ):
      raise ValueError('flux glyph species mass flows must be finite and nonnegative')
    ####
    positive_values = (
      self.area_m2,
      self.mass_flow_kgps,
      self.total_energy_flow_W,
      self.pressure_Pa,
      self.ambient_pressure_Pa,
    )
    if any(
      isinstance(value, bool) or not isfinite(value) or value <= 0.
      for value in positive_values
    ):
      raise ValueError('flux glyph area, flow, energy, and pressures must be finite and positive')
    ####
    if (
      isinstance(self.pressure_match_relative_residual, bool)
      or not isfinite(self.pressure_match_relative_residual)
      or self.pressure_match_relative_residual < 0.
    ):
      raise ValueError('flux glyph pressure residual must be finite and nonnegative')
    ####
    expected_residual = abs(self.pressure_Pa - self.ambient_pressure_Pa) / self.ambient_pressure_Pa
    if abs(self.pressure_match_relative_residual - expected_residual) > 1.e-9 * max(1., expected_residual):
      raise ValueError('flux glyph pressure residual must match pressure values')
    ####
    object.__setattr__(self, 'time_s', float(self.time_s))
    object.__setattr__(self, 'section_translation_m', translation)
    object.__setattr__(self, 'normal', normal)
    object.__setattr__(self, 'momentum_flux_N', momentum)
    object.__setattr__(self, 'section_rotation_xyzw', rotation)
    for name in ('area_m2', 'mass_flow_kgps', 'total_energy_flow_W', 'pressure_Pa', 'ambient_pressure_Pa', 'pressure_match_relative_residual'):
      object.__setattr__(self, name, float(getattr(self, name)))
    ####
    object.__setattr__(
      self,
      'species_mass_flows_kgps',
      species,
    )
    object.__setattr__(self, 'cross_section_second_moment_m2', moment)
    if self.source_context is not None and not isinstance(self.source_context, VisualizationSourceContext):
      raise TypeError('source_context must be VisualizationSourceContext')
    ####
    if self.source_context is not None and self.source_context.frame_id != self.frame_id:
      raise ValueError('flux glyph source context must use the glyph frame')
    ####
    if self.section_frame is not None and not isinstance(self.section_frame, FrameRef):
      raise TypeError('section_frame must be FrameRef')
    ####
    if self.payload_provenance is not None and not isinstance(self.payload_provenance, Provenance):
      raise TypeError('payload_provenance must be Provenance')
    ####
    if self.payload_applicability is not None and not isinstance(self.payload_applicability, Applicability):
      raise TypeError('payload_applicability must be Applicability')
    ####
    object.__setattr__(self, 'uncertainty', dict(self.uncertainty))
  ####
####


def extract_plume_flux_section_glyph(result: PlumeFluxSectionResult) -> PlumeFluxSectionGlyph:
  """Extract engineering flux data without turning it into visual geometry."""

  if not isinstance(result, PlumeFluxSectionResult):
    raise TypeError('result must be an exhaust_plume.api PlumeFluxSectionResult')
  ####
  _check_result_envelope(result.envelope)
  if not result.payload.applicability.supported:
    raise ValueError('an out-of-applicability flux-section result cannot be visualized')
  ####
  payload = result.payload
  return PlumeFluxSectionGlyph(
    frame_id=result.envelope.frame.frame_id,
    section_frame_id=payload.frame.frame_id,
    time_s=payload.time_s,
    section_translation_m=payload.section_pose.translation_m,
    section_rotation_xyzw=payload.section_pose.rotation_xyzw,
    normal=payload.normal,
    area_m2=payload.area_m2,
    mass_flow_kgps=payload.mass_flow_kgps,
    momentum_flux_N=payload.momentum_flux_N,
    total_energy_flow_W=payload.total_energy_flow_W,
    species_mass_flows_kgps=tuple(
      (species.species_id, species.mass_flow_kgps)
      for species in payload.species_mass_flows_kgps
    ),
    pressure_Pa=payload.pressure_Pa,
    ambient_pressure_Pa=payload.ambient_pressure_Pa,
    pressure_match_relative_residual=payload.pressure_match_relative_residual,
    cross_section_second_moment_m2=payload.cross_section_second_moment_m2,
    source_context=_source_context(result.envelope),
    uncertainty=payload.uncertainty,
    section_frame=payload.frame,
    payload_provenance=payload.provenance,
    payload_applicability=payload.applicability,
  )
####


ProductVisualizationData: TypeAlias = (
  SectionedTubeLineData
  | SpectralRadiantIntensityGrid
  | SpectralRayTransferData
  | PlumeFluxSectionGlyph
)


@dataclass(frozen=True, slots=True)
class SectionedTubeViewProjection:
  """Selection-resolved geometry view without renderer-specific state."""

  data: SectionedTubeLineData
  station_index: int
  selected_channel: SectionedTubeChannelLine | None

  @property
  def station_center_m(self) -> Vector3:
    return self.data.geometry.centerline_m[self.station_index]
  ####

  @property
  def station_normal_1(self) -> Vector3:
    return self.data.geometry.normal_1[self.station_index]
  ####

  @property
  def station_normal_2(self) -> Vector3:
    return self.data.geometry.normal_2[self.station_index]
  ####

  @property
  def station_semi_axes_m(self) -> tuple[float, float]:
    return (
      self.data.geometry.semi_axis_1_m[self.station_index],
      self.data.geometry.semi_axis_2_m[self.station_index],
    )
  ####
####


@dataclass(frozen=True, slots=True)
class SpectralRadiantIntensityViewProjection:
  """Selection-resolved signature view with exact direction identity."""

  grid: SpectralRadiantIntensityGrid
  direction_index: int
  wavelength_index: int

  @property
  def selected_direction(self) -> Vector3:
    return self.grid.directions[self.direction_index]
  ####

  @property
  def selected_wavelength_m(self) -> float:
    return self.grid.wavelengths_m[self.wavelength_index]
  ####

  @property
  def selected_values_W_sr_m(self) -> tuple[ScalarValue, ...]:
    return self.grid.radiant_intensity_W_sr_m[self.direction_index]
  ####
####


@dataclass(frozen=True, slots=True)
class SpectralRayTransferViewProjection:
  """Selection-resolved ray view with source and transmittance kept apart."""

  data: SpectralRayTransferData
  ray_index: int
  wavelength_index: int

  @property
  def selected_line(self) -> SpectralRayTransferLine:
    return self.data.lines[self.ray_index]
  ####

  @property
  def selected_wavelength_m(self) -> float:
    return self.data.wavelengths_m[self.wavelength_index]
  ####
####


@dataclass(frozen=True, slots=True)
class PlumeFluxViewProjection:
  """Selection-resolved flux glyph view with optional species selection."""

  glyph: PlumeFluxSectionGlyph
  species_index: int | None

  @property
  def selected_species(self) -> tuple[str, float] | None:
    if self.species_index is None:
      return None
    ####
    return self.glyph.species_mass_flows_kgps[self.species_index]
  ####
####


def _validate_view_spec(
  result: ProductResult,
  spec: VisualizationSpec,
  product_prefix: str,
) -> None:
  spec.validate_for_result(result)
  if not spec.view_kind.startswith(f'{product_prefix}.'):
    raise ValueError(
      f'view spec {spec.view_kind!r} is not valid for the {product_prefix} product'
    )
  ####
  selection_fields = {
    'visual': {'station_index', 'channel_id', 'component_index'},
    'signature': {'direction_index', 'wavelength_index'},
    'ray-transfer': {'ray_id', 'wavelength_index'},
    'flux': {'component_index'},
  }
  allowed_fields = selection_fields.get(product_prefix)
  if allowed_fields is None:
    raise ValueError(f'unsupported visualization product prefix: {product_prefix!r}')
  ####
  selected_fields = {
    name
    for name, value in spec.selection.model_dump().items()
    if value is not None
  }
  unsupported_fields = sorted(selected_fields - allowed_fields)
  if unsupported_fields:
    raise ValueError(
      f'{product_prefix} view does not support selection field(s): '
      f'{", ".join(unsupported_fields)}'
    )
  ####
####


def _selected_index(index: int | None, count: int, name: str, default: int = 0) -> int:
  selected = default if index is None else index
  if isinstance(selected, bool) or not isinstance(selected, int):
    raise TypeError(f'{name} must be an integer')
  ####
  if selected < 0 or selected >= count:
    raise IndexError(f'{name} out of range: {selected}')
  ####
  return selected
####


def project_sectioned_tube_view(
  result: SectionedTubeResult,
  spec: VisualizationSpec,
) -> SectionedTubeViewProjection:
  """Resolve a visual station/channel selection against a tube result."""

  _validate_view_spec(result, spec, 'visual')
  selection = spec.selection
  data = extract_sectioned_tube_line_data(result, channel_id=selection.channel_id)
  station_index = _selected_index(
    selection.station_index,
    len(data.geometry.arc_length_m),
    'station_index',
    default=len(data.geometry.arc_length_m) // 2,
  )
  selected_channel: SectionedTubeChannelLine | None = None
  if selection.channel_id is not None:
    matching = tuple(
      channel for channel in data.channels
      if selection.component_index is None or channel.component_index == selection.component_index
    )
    if not matching:
      raise IndexError(
        f'component_index out of range for channel {selection.channel_id!r}: '
        f'{selection.component_index}'
      )
    ####
    selected_channel = matching[0]
  elif selection.component_index is not None:
    raise ValueError('component_index selection requires channel_id for a visual view')
  ####
  return SectionedTubeViewProjection(
    data=data,
    station_index=station_index,
    selected_channel=selected_channel,
  )
####


def project_spectral_radiant_intensity_view(
  result: SpectralRadiantIntensityResult,
  spec: VisualizationSpec,
) -> SpectralRadiantIntensityViewProjection:
  """Resolve direction and wavelength selections for a signature result."""

  _validate_view_spec(result, spec, 'signature')
  grid = extract_spectral_radiant_intensity_grid(result)
  direction_index = _selected_index(
    spec.selection.direction_index,
    len(grid.directions),
    'direction_index',
  )
  wavelength_index = _selected_index(
    spec.selection.wavelength_index,
    len(grid.wavelengths_m),
    'wavelength_index',
    default=len(grid.wavelengths_m) // 2,
  )
  return SpectralRadiantIntensityViewProjection(
    grid=grid,
    direction_index=direction_index,
    wavelength_index=wavelength_index,
  )
####


def project_spectral_ray_transfer_view(
  result: SpectralRayTransferResult,
  spec: VisualizationSpec,
) -> SpectralRayTransferViewProjection:
  """Resolve ray and wavelength selections without inferring intersections."""

  _validate_view_spec(result, spec, 'ray-transfer')
  data = extract_spectral_ray_transfer_data(result)
  if spec.selection.ray_id is None:
    ray_index = 0
  else:
    matching = tuple(index for index, line in enumerate(data.lines) if line.ray_id == spec.selection.ray_id)
    if not matching:
      raise KeyError(f'unknown ray_id {spec.selection.ray_id!r}')
    ####
    ray_index = matching[0]
  ####
  ray_index = _selected_index(ray_index, len(data.lines), 'ray_index')
  wavelength_index = _selected_index(
    spec.selection.wavelength_index,
    len(data.wavelengths_m),
    'wavelength_index',
    default=len(data.wavelengths_m) // 2,
  )
  return SpectralRayTransferViewProjection(
    data=data,
    ray_index=ray_index,
    wavelength_index=wavelength_index,
  )
####


def project_plume_flux_view(
  result: PlumeFluxSectionResult,
  spec: VisualizationSpec,
) -> PlumeFluxViewProjection:
  """Resolve an optional species/component selection for a flux result."""

  _validate_view_spec(result, spec, 'flux')
  glyph = extract_plume_flux_section_glyph(result)
  species_index = spec.selection.component_index
  if species_index is not None:
    _selected_index(species_index, len(glyph.species_mass_flows_kgps), 'component_index')
  ####
  return PlumeFluxViewProjection(glyph=glyph, species_index=species_index)
####


def extract_product_visualization_data(result: ProductResult) -> ProductVisualizationData:
  """Dispatch one standard API result to its product-specific visualization data.

  The return type is a tagged Python union rather than a combined omnibus
  product.  Callers retain the independent semantics of visual geometry,
  spectral signature, ray transfer, and engineering flux.
  """

  if isinstance(result, SectionedTubeResult):
    return extract_sectioned_tube_line_data(result)
  ####
  if isinstance(result, SpectralRadiantIntensityResult):
    return extract_spectral_radiant_intensity_grid(result)
  ####
  if isinstance(result, SpectralRayTransferResult):
    return extract_spectral_ray_transfer_data(result)
  ####
  if isinstance(result, PlumeFluxSectionResult):
    return extract_plume_flux_section_glyph(result)
  ####
  raise TypeError('result must be one of the standard exhaust_plume.api product results')
####


__all__ = (
  'SectionedTubeChannelLine',
  'SectionedTubeGeometrySeries',
  'SectionedTubeLineData',
  'SectionedTubeRenderMesh',
  'VisualizationSourceContext',
  'SpectralRadiantIntensityGrid',
  'SpectralRadiantIntensityLine',
  'SpectralRayTransferData',
  'SpectralRayTransferLine',
  'PlumeFluxSectionGlyph',
  'PlumeFluxViewProjection',
  'ProductVisualizationData',
  'SectionedTubeViewProjection',
  'SpectralRadiantIntensityViewProjection',
  'SpectralRayTransferViewProjection',
  'build_sectioned_tube_render_mesh',
  'extract_sectioned_tube_channel_lines',
  'extract_sectioned_tube_geometry',
  'extract_sectioned_tube_line_data',
  'extract_spectral_radiant_intensity_grid',
  'extract_spectral_radiant_intensity_lines',
  'extract_spectral_ray_transfer_data',
  'extract_spectral_ray_transfer_lines',
  'extract_plume_flux_section_glyph',
  'extract_product_visualization_data',
  'project_plume_flux_view',
  'project_sectioned_tube_view',
  'project_spectral_radiant_intensity_view',
  'project_spectral_ray_transfer_view',
)
