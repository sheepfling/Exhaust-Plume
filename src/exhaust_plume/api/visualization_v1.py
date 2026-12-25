"""Renderer-neutral adapters for the canonical public v1 product contracts.

The legacy ``api.visualization`` module consumes compatibility result
envelopes. This module adapts the canonical request/result pairs, whose
Signature and ray results rely on their exact request for axes and geometry.
It never interpolates samples or infers a missing physical quantity.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import cos, isfinite, pi, sin, sqrt
from types import MappingProxyType
from typing import Any, Literal, Mapping, TypeAlias

from exhaust_plume.contracts.common_v1 import (
  ApplicabilityReport,
  ProductClaims,
  ResultMetadata,
  ResultProvenance,
  SampleStatus,
  SampleStatusCode,
  canonical_digest,
)
from exhaust_plume.contracts.ray_transfer_v1 import (
  SPECTRAL_RAY_TRANSFER_CAPABILITY,
  SpectralRayTransferRequest,
  SpectralRayTransferResult,
  validate_ray_intervals_for_request,
)
from exhaust_plume.contracts.signature_v1 import (
  SPECTRAL_RADIANT_INTENSITY_CAPABILITY,
  SpectralSignatureRequest,
  SpectralSignatureResult,
)
from exhaust_plume.contracts.visual_v1 import (
  VisualChannelId,
  VisualBounds,
  VisualSection,
  VisualSectionedTubeRequest,
  VisualSectionedTubeResult,
  VisualTubeSummary,
  VISUAL_SECTIONED_TUBE_CAPABILITY,
)

Vector3: TypeAlias = tuple[float, float, float]
Vector2: TypeAlias = tuple[float, float]
Scalar: TypeAlias = float | None
OrthographicPlane: TypeAlias = Literal['xy', 'xz', 'yz']
_NodeKey: TypeAlias = tuple[int, int, int]
CanonicalV1ProductRequest: TypeAlias = (
  VisualSectionedTubeRequest
  | SpectralSignatureRequest
  | SpectralRayTransferRequest
)


def _validate_signature_projection_samples(
  values: tuple[Scalar, ...],
  validity_mask: tuple[bool, ...],
  uncertainty: tuple[Scalar, ...] | None,
  statuses: tuple[SampleStatus, ...],
) -> None:
  count = len(values)
  if count == 0 or len(validity_mask) != count or len(statuses) != count:
    raise ValueError('Signature projection samples must align with their declared axis')
  ####
  if uncertainty is not None and len(uncertainty) != count:
    raise ValueError('Signature projection uncertainty must align with its declared axis')
  ####
  uncertainty_values = (None,) * count if uncertainty is None else uncertainty
  for value, valid, sigma, status in zip(
    values, validity_mask, uncertainty_values, statuses, strict=True
  ):
    if not isinstance(valid, bool) or not isinstance(status, SampleStatus):
      raise ValueError('Signature projection masks and statuses must use their contract types')
    ####
    if status.code is SampleStatusCode.OK and not valid:
      raise ValueError('an OK Signature sample must be valid')
    ####
    if status.code is not SampleStatusCode.OK and valid:
      raise ValueError('a failed Signature sample must remain masked')
    ####
    if valid:
      if value is None or isinstance(value, bool) or not isfinite(value) or value < 0.0:
        raise ValueError('valid Signature projection values must be finite and nonnegative')
      ####
      if uncertainty is not None and (
        sigma is None or isinstance(sigma, bool) or not isfinite(sigma) or sigma < 0.0
      ):
        raise ValueError('valid Signature projection uncertainty must be finite and nonnegative')
      ####
    elif value is not None or (uncertainty is not None and sigma is not None):
      raise ValueError('invalid Signature projection values and uncertainty must remain masked')
    ####
  ####
####

__all__ = (
  'V1RayTransferLine',
  'V1RayTransferWavelengthSample',
  'V1RayTransferWavelengthSlice',
  'V1RayTransferVisualization',
  'V1SectionedTubeMesh',
  'V1SectionedTubeOrthographicProjection',
  'V1SectionedTubePlaneSlice',
  'V1SectionedTubeVisualization',
  'V1ProjectedTubeSection',
  'V1SignatureDirectionSpectrum',
  'V1SignatureWavelengthDirectionSlice',
  'V1SignatureVisualization',
  'V1VisualizationData',
  'V1VisualizationSourceContext',
  'build_v1_sectioned_tube_mesh',
  'extract_v1_visualization_data',
  'project_v1_sectioned_tube_orthographic',
  'slice_v1_sectioned_tube_plane',
  'project_v1_signature_direction_spectrum',
  'project_v1_signature_wavelength_direction_slice',
  'project_v1_ray_transfer_wavelength_slice',
  'visualize_spectral_ray_transfer',
  'visualize_spectral_signature',
  'visualize_sectioned_tube',
)


@dataclass(frozen=True, slots=True)
class V1VisualizationSourceContext:
  """Exact canonical request, result identity, and claims carried into a view."""

  capability_id: str
  result_id: str
  request_digest_sha256: str
  snapshot_id: str
  session_id: str
  time_s: float
  frame_id: str
  claims: ProductClaims
  applicability: ApplicabilityReport
  provenance: ResultProvenance
  warnings: tuple[str, ...]
  request: CanonicalV1ProductRequest

  def __post_init__(self) -> None:
    if isinstance(self.request, VisualSectionedTubeRequest):
      expected_capability = VISUAL_SECTIONED_TUBE_CAPABILITY.wire_id
      request_frame = self.request.output_frame_id
    elif isinstance(self.request, SpectralSignatureRequest):
      expected_capability = SPECTRAL_RADIANT_INTENSITY_CAPABILITY.wire_id
      request_frame = self.request.direction_frame_id
    elif isinstance(self.request, SpectralRayTransferRequest):
      expected_capability = SPECTRAL_RAY_TRANSFER_CAPABILITY.wire_id
      request_frame = self.request.ray_frame_id
    else:
      raise TypeError('visualization source context requires a canonical v1 product request')
    ####
    if not all((self.capability_id, self.result_id, self.snapshot_id, self.session_id, self.frame_id)):
      raise ValueError('visualization source identity fields must be non-empty')
    ####
    if not isfinite(self.time_s):
      raise ValueError('visualization source time must be finite')
    ####
    if self.capability_id != expected_capability:
      raise ValueError('visualization capability must match its exact request family')
    ####
    if self.frame_id != request_frame:
      raise ValueError('visualization source frame must match its exact request')
    ####
    if canonical_digest(self.request) != self.request_digest_sha256:
      raise ValueError('visualization source request digest does not match its exact request')
    ####
    object.__setattr__(self, 'warnings', tuple(self.warnings))
  ####

  @classmethod
  def from_metadata(
    cls,
    metadata: ResultMetadata,
    request: CanonicalV1ProductRequest,
  ) -> V1VisualizationSourceContext:
    if canonical_digest(request) != metadata.request_digest_sha256:
      raise ValueError('visualization request does not match the result request digest')
    ####
    return cls(
      capability_id=metadata.capability.wire_id,
      result_id=metadata.result_id,
      request_digest_sha256=metadata.request_digest_sha256,
      snapshot_id=metadata.snapshot.snapshot_id,
      session_id=metadata.snapshot.session_id,
      time_s=metadata.snapshot.time_s,
      frame_id=metadata.output_frame_id,
      claims=metadata.claims,
      applicability=metadata.applicability,
      provenance=metadata.provenance,
      warnings=tuple(metadata.warnings),
      request=request,
    )
  ####

  def model_dump(self) -> dict[str, Any]:
    return {
      'capability_id': self.capability_id,
      'result_id': self.result_id,
      'request_digest_sha256': self.request_digest_sha256,
      'snapshot_id': self.snapshot_id,
      'session_id': self.session_id,
      'time_s': self.time_s,
      'frame_id': self.frame_id,
      'claims': self.claims.model_dump(mode='json'),
      'applicability': self.applicability.model_dump(mode='json'),
      'provenance': self.provenance.model_dump(mode='json'),
      'warnings': list(self.warnings),
      'request': self.request.model_dump(mode='json'),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class V1SectionedTubeVisualization:
  """Canonical sectioned-tube samples and their source metadata."""

  frame_id: str
  time_s: float
  sections: tuple[VisualSection, ...]
  channels: Mapping[str, tuple[float, ...]]
  source_context: V1VisualizationSourceContext
  summary: VisualTubeSummary
  visual_bounds: VisualBounds | None
  channel_units: Mapping[str, str] = field(default_factory=dict)

  def __post_init__(self) -> None:
    object.__setattr__(self, 'sections', tuple(self.sections))
    object.__setattr__(
      self,
      'channels',
      MappingProxyType({name: tuple(values) for name, values in self.channels.items()}),
    )
    units = dict(self.channel_units)
    if set(units) - set(self.channels) or any(not unit.strip() for unit in units.values()):
      raise ValueError('sectioned-tube channel units must describe channels with non-empty units')
    ####
    object.__setattr__(self, 'channel_units', MappingProxyType(units))
    if self.source_context.frame_id != self.frame_id:
      raise ValueError('sectioned-tube source frame does not match the geometry frame')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class V1SectionedTubeMesh:
  """Deterministic triangle mesh derived only from declared tube sections."""

  frame_id: str
  vertices_m: tuple[Vector3, ...]
  faces: tuple[tuple[int, int, int], ...]
  face_section_indices: tuple[int, ...]
  channels: Mapping[str, tuple[float, ...]]
  source_context: V1VisualizationSourceContext
  summary: VisualTubeSummary
  visual_bounds: VisualBounds | None
  channel_units: Mapping[str, str] = field(default_factory=dict)

  def __post_init__(self) -> None:
    if not self.frame_id or not self.vertices_m or not self.faces:
      raise ValueError('sectioned-tube mesh requires a frame, vertices, and faces')
    ####
    if len(self.faces) != len(self.face_section_indices):
      raise ValueError('mesh faces and face-section indices must align')
    ####
    if any(
      len(vertex) != 3 or not all(isfinite(value) for value in vertex)
      for vertex in self.vertices_m
    ):
      raise ValueError('mesh vertices must be finite 3-vectors')
    ####
    if any(
      len(face) != 3 or any(index < 0 or index >= len(self.vertices_m) for index in face)
      for face in self.faces
    ):
      raise ValueError('mesh faces must reference existing vertices')
    ####
    object.__setattr__(
      self,
      'channels',
      MappingProxyType({name: tuple(values) for name, values in self.channels.items()}),
    )
    units = dict(self.channel_units)
    if set(units) - set(self.channels) or any(not unit.strip() for unit in units.values()):
      raise ValueError('mesh channel units must describe channels with non-empty units')
    ####
    object.__setattr__(self, 'channel_units', MappingProxyType(units))
    if self.source_context.frame_id != self.frame_id:
      raise ValueError('mesh source frame does not match its geometry frame')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class V1ProjectedTubeSection:
  """One section ring projected onto a declared orthographic plane."""

  section_index: int
  arc_length_m: float
  points_m: tuple[Vector2, ...]
  channel_values: Mapping[str, float]
  channel_units: Mapping[str, str] = field(default_factory=dict)

  def __post_init__(self) -> None:
    if self.section_index < 0 or not isfinite(self.arc_length_m) or self.arc_length_m < 0.0:
      raise ValueError('projected section index and arc length must be valid')
    ####
    if len(self.points_m) < 4 or any(
      len(point) != 2 or not all(isfinite(value) for value in point)
      for point in self.points_m
    ):
      raise ValueError('projected section requires at least three finite points and a closing point')
    ####
    if self.points_m[0] != self.points_m[-1]:
      raise ValueError('projected section polyline must be closed')
    ####
    if any(not name or not isfinite(value) for name, value in self.channel_values.items()):
      raise ValueError('projected channel values must have names and finite values')
    ####
    object.__setattr__(self, 'points_m', tuple(tuple(point) for point in self.points_m))
    object.__setattr__(self, 'channel_values', MappingProxyType(dict(self.channel_values)))
    units = dict(self.channel_units)
    if set(units) - set(self.channel_values) or any(not unit.strip() for unit in units.values()):
      raise ValueError('projected channel units must describe values with non-empty units')
    ####
    object.__setattr__(self, 'channel_units', MappingProxyType(units))
  ####
####


@dataclass(frozen=True, slots=True)
class V1SectionedTubeOrthographicProjection:
  """Reproducible orthographic projection of the declared tube sections."""

  frame_id: str
  time_s: float
  plane: OrthographicPlane
  axis_labels: tuple[str, str]
  radial_samples: int
  sections: tuple[V1ProjectedTubeSection, ...]
  source_context: V1VisualizationSourceContext
  summary: VisualTubeSummary
  visual_bounds: VisualBounds | None

  def __post_init__(self) -> None:
    if self.plane not in ('xy', 'xz', 'yz'):
      raise ValueError("plane must be one of 'xy', 'xz', or 'yz'")
    ####
    if self.axis_labels != tuple(self.plane):
      raise ValueError('axis labels must match the selected orthographic plane')
    ####
    if isinstance(self.radial_samples, bool) or not isinstance(self.radial_samples, int):
      raise TypeError('radial_samples must be an integer')
    ####
    if self.radial_samples < 3:
      raise ValueError('radial_samples must be at least three')
    ####
    if not self.frame_id or not isfinite(self.time_s) or len(self.sections) < 2:
      raise ValueError('orthographic projection requires a frame, finite time, and two sections')
    ####
    if self.source_context.frame_id != self.frame_id:
      raise ValueError('projection source frame does not match its geometry frame')
    ####
    object.__setattr__(self, 'sections', tuple(self.sections))
  ####
####


@dataclass(frozen=True, slots=True)
class V1SectionedTubePlaneSlice:
  """Plane intersection with the declared tessellated tube display geometry.

  Section channels are interpolated piecewise linearly over the display mesh
  triangles and returned aligned to each contour polyline. This is a display
  interpolation of section samples, not a reconstructed flow field or a claim
  that the tube is a physical flow-field boundary.
  """

  frame_id: str
  time_s: float
  plane_origin_m: Vector3
  plane_normal: Vector3
  polylines_m: tuple[tuple[Vector3, ...], ...]
  radial_segments: int
  source_context: V1VisualizationSourceContext
  summary: VisualTubeSummary
  visual_bounds: VisualBounds | None
  channel_values_by_polyline: Mapping[str, tuple[tuple[float, ...], ...]] = field(
    default_factory=dict
  )
  channel_units: Mapping[str, str] = field(default_factory=dict)
  channel_interpretation: Literal['piecewise-linear-display-mesh'] = (
    'piecewise-linear-display-mesh'
  )
  geometry_interpretation: Literal['tessellated-sectioned-tube'] = (
    'tessellated-sectioned-tube'
  )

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
    normal_length = sqrt(sum(value * value for value in self.plane_normal))
    if abs(normal_length - 1.0) > 1.0e-9:
      raise ValueError('plane normal must be unit length')
    ####
    if (
      isinstance(self.radial_segments, bool)
      or not isinstance(self.radial_segments, int)
      or self.radial_segments < 3
    ):
      raise ValueError('radial_segments must be an integer of at least three')
    ####
    if any(
      len(line) < 2
      or any(len(point) != 3 or not all(isfinite(value) for value in point) for point in line)
      for line in self.polylines_m
    ):
      raise ValueError('plane slice polylines must contain finite 3D segments')
    ####
    polylines = tuple(
      tuple(tuple(float(value) for value in point) for point in line)
      for line in self.polylines_m
    )
    channel_values = {
      name: tuple(tuple(float(value) for value in line) for line in lines)
      for name, lines in self.channel_values_by_polyline.items()
    }
    if any(
      not name
      or len(lines) != len(polylines)
      or any(
        len(values) != len(polyline)
        or any(not isfinite(value) for value in values)
        for values, polyline in zip(lines, polylines, strict=True)
      )
      for name, lines in channel_values.items()
    ):
      raise ValueError('slice channel values must align with every contour point')
    ####
    units = dict(self.channel_units)
    if set(units) - set(channel_values) or any(not unit.strip() for unit in units.values()):
      raise ValueError('slice channel units must describe channels with non-empty units')
    ####
    if self.source_context.frame_id != self.frame_id:
      raise ValueError('slice source frame does not match its geometry frame')
    ####
    object.__setattr__(self, 'polylines_m', polylines)
    object.__setattr__(
      self,
      'channel_values_by_polyline',
      MappingProxyType(channel_values),
    )
    object.__setattr__(self, 'channel_units', MappingProxyType(units))
  ####
####


@dataclass(frozen=True, slots=True)
class V1SignatureVisualization:
  """Exact request-bound spectrum grid with invalid rows represented as gaps."""

  frame_id: str
  time_s: float
  directions: tuple[Vector3, ...]
  wavelengths_m: tuple[float, ...]
  radiant_intensity_W_sr_m: tuple[tuple[Scalar, ...], ...]
  validity_mask: tuple[tuple[bool, ...], ...]
  absolute_standard_uncertainty: tuple[tuple[Scalar, ...], ...] | None
  direction_status: tuple[SampleStatus, ...]
  source_context: V1VisualizationSourceContext

  def __post_init__(self) -> None:
    request = self.source_context.request
    if not isinstance(request, SpectralSignatureRequest):
      raise ValueError('Signature visualization source context must retain its exact Signature request')
    ####
    if (
      not self.frame_id
      or not isfinite(self.time_s)
      or self.frame_id != self.source_context.frame_id
      or self.time_s != self.source_context.time_s
      or self.frame_id != request.direction_frame_id
    ):
      raise ValueError('Signature visualization frame and time must match its source request context')
    ####
    if any(
      isinstance(value, bool)
      for direction in self.directions
      for value in direction
    ) or any(isinstance(value, bool) for value in self.wavelengths_m):
      raise ValueError('Signature visualization axes must not contain boolean values')
    ####
    if (
      tuple(self.directions) != request.source_to_observer_directions
      or tuple(self.wavelengths_m) != request.wavelengths_m
    ):
      raise ValueError('Signature visualization axes must match the exact source request')
    ####

    directions = tuple(tuple(direction) for direction in self.directions)
    wavelengths = tuple(self.wavelengths_m)
    values = tuple(tuple(row) for row in self.radiant_intensity_W_sr_m)
    masks = tuple(tuple(row) for row in self.validity_mask)
    statuses = tuple(self.direction_status)
    uncertainty = (
      None
      if self.absolute_standard_uncertainty is None
      else tuple(tuple(row) for row in self.absolute_standard_uncertainty)
    )
    shape = (len(directions), len(wavelengths))
    if not all(shape) or any(
      len(matrix) != shape[0] or any(len(row) != shape[1] for row in matrix)
      for matrix in (values, masks)
    ):
      raise ValueError('Signature visualization arrays must match the exact request axes')
    ####
    if uncertainty is not None and (
      len(uncertainty) != shape[0] or any(len(row) != shape[1] for row in uncertainty)
    ):
      raise ValueError('Signature visualization uncertainty must match the exact request axes')
    ####
    if len(statuses) != shape[0]:
      raise ValueError('Signature visualization statuses must match the direction axis')
    ####

    for row_index, (value_row, mask_row, status) in enumerate(
      zip(values, masks, statuses, strict=True)
    ):
      if not isinstance(status, SampleStatus):
        raise ValueError('Signature visualization statuses must use the contract type')
      ####
      if any(not isinstance(valid, bool) for valid in mask_row):
        raise ValueError('Signature visualization validity entries must be booleans')
      ####
      if status.code is SampleStatusCode.OK:
        if not all(mask_row):
          raise ValueError('an OK Signature visualization direction must be fully valid')
        ####
      elif any(mask_row):
        raise ValueError('a failed Signature visualization direction must be fully invalid')
      ####
      for column_index, (value, valid) in enumerate(zip(value_row, mask_row, strict=True)):
        if valid:
          if value is None or isinstance(value, bool) or not isfinite(value) or value < 0.0:
            raise ValueError('valid Signature visualization samples must be finite and nonnegative')
          ####
        elif value is not None:
          raise ValueError('invalid Signature visualization samples must remain masked')
        ####
        if uncertainty is not None:
          sigma = uncertainty[row_index][column_index]
          if valid:
            if sigma is None or isinstance(sigma, bool) or not isfinite(sigma) or sigma < 0.0:
              raise ValueError('valid Signature visualization uncertainty must be finite and nonnegative')
            ####
          elif sigma is not None:
            raise ValueError('invalid Signature visualization uncertainty must remain masked')
          ####
        ####
      ####
    ####

    object.__setattr__(self, 'directions', directions)
    object.__setattr__(self, 'wavelengths_m', wavelengths)
    object.__setattr__(self, 'radiant_intensity_W_sr_m', values)
    object.__setattr__(self, 'validity_mask', masks)
    object.__setattr__(self, 'direction_status', statuses)
    object.__setattr__(self, 'absolute_standard_uncertainty', uncertainty)
  ####
####


@dataclass(frozen=True, slots=True)
class V1SignatureDirectionSpectrum:
  """Exact wavelength spectrum for one sampled observer direction."""

  direction_index: int
  direction: Vector3
  wavelengths_m: tuple[float, ...]
  radiant_intensity_W_sr_m: tuple[Scalar, ...]
  validity_mask: tuple[bool, ...]
  absolute_standard_uncertainty_W_sr_m: tuple[Scalar, ...] | None
  direction_status: SampleStatus
  source_context: V1VisualizationSourceContext

  def __post_init__(self) -> None:
    if not isinstance(self.source_context, V1VisualizationSourceContext):
      raise TypeError('Signature projection requires its canonical source context')
    ####
    request = self.source_context.request
    if not isinstance(request, SpectralSignatureRequest):
      raise ValueError('Signature projection source context must retain its exact Signature request')
    ####
    if (
      isinstance(self.direction_index, bool)
      or not isinstance(self.direction_index, int)
      or self.direction_index < 0
      or self.direction_index >= len(request.source_to_observer_directions)
    ):
      raise ValueError('Signature projection direction index is outside the exact request')
    ####
    direction = tuple(self.direction)
    wavelengths = tuple(self.wavelengths_m)
    if any(isinstance(value, bool) for value in (*direction, *wavelengths)):
      raise ValueError('Signature projection axes must not contain boolean values')
    ####
    values = tuple(self.radiant_intensity_W_sr_m)
    validity_mask = tuple(self.validity_mask)
    uncertainty = (
      None
      if self.absolute_standard_uncertainty_W_sr_m is None
      else tuple(self.absolute_standard_uncertainty_W_sr_m)
    )
    if (
      direction != request.source_to_observer_directions[self.direction_index]
      or wavelengths != request.wavelengths_m
    ):
      raise ValueError('Signature projection selection must match its exact request axes')
    ####
    _validate_signature_projection_samples(
      values,
      validity_mask,
      uncertainty,
      (self.direction_status,) * len(values),
    )
    object.__setattr__(self, 'direction', direction)
    object.__setattr__(self, 'wavelengths_m', wavelengths)
    object.__setattr__(self, 'radiant_intensity_W_sr_m', values)
    object.__setattr__(self, 'validity_mask', validity_mask)
    object.__setattr__(self, 'absolute_standard_uncertainty_W_sr_m', uncertainty)
  ####
####


@dataclass(frozen=True, slots=True)
class V1SignatureWavelengthDirectionSlice:
  """One wavelength sampled over exact 3D directions, with no angular binning."""

  wavelength_index: int
  wavelength_m: float
  directions: tuple[Vector3, ...]
  radiant_intensity_W_sr_m: tuple[Scalar, ...]
  validity_mask: tuple[bool, ...]
  absolute_standard_uncertainty_W_sr_m: tuple[Scalar, ...] | None
  direction_status: tuple[SampleStatus, ...]
  source_context: V1VisualizationSourceContext

  def __post_init__(self) -> None:
    if not isinstance(self.source_context, V1VisualizationSourceContext):
      raise TypeError('Signature slice requires its canonical source context')
    ####
    request = self.source_context.request
    if not isinstance(request, SpectralSignatureRequest):
      raise ValueError('Signature slice source context must retain its exact Signature request')
    ####
    if (
      isinstance(self.wavelength_index, bool)
      or not isinstance(self.wavelength_index, int)
      or self.wavelength_index < 0
      or self.wavelength_index >= len(request.wavelengths_m)
    ):
      raise ValueError('Signature slice wavelength index is outside the exact request')
    ####
    directions = tuple(tuple(direction) for direction in self.directions)
    values = tuple(self.radiant_intensity_W_sr_m)
    validity_mask = tuple(self.validity_mask)
    statuses = tuple(self.direction_status)
    uncertainty = (
      None
      if self.absolute_standard_uncertainty_W_sr_m is None
      else tuple(self.absolute_standard_uncertainty_W_sr_m)
    )
    if isinstance(self.wavelength_m, bool) or any(
      isinstance(value, bool)
      for direction in directions
      for value in direction
    ):
      raise ValueError('Signature slice axes must not contain boolean values')
    ####
    if (
      self.wavelength_m != request.wavelengths_m[self.wavelength_index]
      or directions != request.source_to_observer_directions
    ):
      raise ValueError('Signature slice selection must match its exact request axes')
    ####
    _validate_signature_projection_samples(values, validity_mask, uncertainty, statuses)
    object.__setattr__(self, 'directions', directions)
    object.__setattr__(self, 'radiant_intensity_W_sr_m', values)
    object.__setattr__(self, 'validity_mask', validity_mask)
    object.__setattr__(self, 'direction_status', statuses)
    object.__setattr__(self, 'absolute_standard_uncertainty_W_sr_m', uncertainty)
  ####
####


@dataclass(frozen=True, slots=True)
class V1RayTransferLine:
  """One request-indexed ray; the index is not presented as a provider ray ID."""

  ray_index: int
  origin_m: Vector3
  direction: Vector3
  interval_m: tuple[float, float]
  wavelengths_m: tuple[float, ...]
  source_spectral_radiance_W_m2_sr_m: tuple[Scalar, ...]
  background_transmittance: tuple[Scalar, ...]
  validity_mask: tuple[bool, ...]
  status: SampleStatus
  hit: bool
  optical_depth: tuple[Scalar, ...] | None
  plume_intersection_t_m: tuple[float, float] | None
####


@dataclass(frozen=True, slots=True)
class V1RayTransferVisualization:
  """Request-bound ray spectra, transfer fields, and returned path evidence."""

  frame_id: str
  time_s: float
  wavelengths_m: tuple[float, ...]
  lines: tuple[V1RayTransferLine, ...]
  source_context: V1VisualizationSourceContext

  def __post_init__(self) -> None:
    request = self.source_context.request
    if not isinstance(request, SpectralRayTransferRequest):
      raise ValueError('ray visualization source context must retain its exact ray request')
    ####
    if (
      not self.frame_id
      or isinstance(self.time_s, bool)
      or not isfinite(self.time_s)
      or self.frame_id != self.source_context.frame_id
      or self.time_s != self.source_context.time_s
      or self.frame_id != request.ray_frame_id
      or tuple(self.wavelengths_m) != request.wavelengths_m
    ):
      raise ValueError('ray visualization axes, frame, and time must match the exact source request')
    ####
    if any(isinstance(value, bool) for value in self.wavelengths_m):
      raise ValueError('ray visualization wavelengths must not contain boolean values')
    ####
    lines = tuple(self.lines)
    if len(lines) != len(request.ray_origins_m):
      raise ValueError('ray visualization line count must match the exact request')
    ####
    wavelength_count = len(request.wavelengths_m)
    for index, line in enumerate(lines):
      if isinstance(line.ray_index, bool) or any(
        isinstance(value, bool)
        for value in (
          *line.origin_m,
          *line.direction,
          *line.interval_m,
          *line.wavelengths_m,
        )
      ):
        raise ValueError('ray visualization axes and indices must not contain boolean values')
      ####
      if (
        line.ray_index != index
        or line.origin_m != request.ray_origins_m[index]
        or line.direction != request.ray_directions[index]
        or line.interval_m != (request.ray_t_min_m[index], request.ray_t_max_m[index])
        or line.wavelengths_m != request.wavelengths_m
      ):
        raise ValueError('ray visualization geometry and axes must match the exact request')
      ####
      if line.plume_intersection_t_m is not None:
        t_enter, t_exit = line.plume_intersection_t_m
        if isinstance(t_enter, bool) or isinstance(t_exit, bool):
          raise ValueError('ray plume intersection values must not be booleans')
        ####
        t_min = request.ray_t_min_m[index]
        t_max = request.ray_t_max_m[index]
        if not (
          isfinite(t_enter)
          and isfinite(t_exit)
          and t_min <= t_enter < t_exit <= t_max
        ):
          raise ValueError(
            'ray plume intersection interval must be finite, ordered, and inside the exact request interval'
          )
        ####
      ####
      if any(
        len(field) != wavelength_count
        for field in (
          line.source_spectral_radiance_W_m2_sr_m,
          line.background_transmittance,
          line.validity_mask,
        )
      ):
        raise ValueError('ray visualization spectra must match the exact wavelength axis')
      ####
      if line.optical_depth is not None and len(line.optical_depth) != wavelength_count:
        raise ValueError('ray visualization optical depth must match the exact wavelength axis')
      ####
      if any(not isinstance(valid, bool) for valid in line.validity_mask):
        raise ValueError('ray visualization validity entries must be booleans')
      ####
      if line.status.code is SampleStatusCode.OK:
        if not all(line.validity_mask):
          raise ValueError('an OK ray visualization line must be fully valid')
        ####
      elif any(line.validity_mask) or line.hit or line.plume_intersection_t_m is not None:
        raise ValueError('a failed ray visualization line must be invalid and have no hit evidence')
      ####

      for sample_index, valid in enumerate(line.validity_mask):
        radiance = line.source_spectral_radiance_W_m2_sr_m[sample_index]
        transmittance = line.background_transmittance[sample_index]
        depth = None if line.optical_depth is None else line.optical_depth[sample_index]
        if not valid:
          if radiance is not None or transmittance is not None or depth is not None:
            raise ValueError('invalid ray visualization samples must remain masked')
          ####
          continue
        ####
        if (
          radiance is None
          or isinstance(radiance, bool)
          or not isfinite(radiance)
          or radiance < 0.0
          or transmittance is None
          or isinstance(transmittance, bool)
          or not isfinite(transmittance)
          or not 0.0 <= transmittance <= 1.0
          or (depth is not None and (isinstance(depth, bool) or not isfinite(depth) or depth < 0.0))
        ):
          raise ValueError('valid ray visualization samples must satisfy the transfer value bounds')
        ####
        if not line.hit and (
          radiance != 0.0
          or transmittance != 1.0
          or (depth is not None and depth != 0.0)
        ):
          raise ValueError('a valid ray miss must retain zero source, unit transmittance, and zero optical depth')
        ####
      ####
      if not line.hit and line.plume_intersection_t_m is not None:
        raise ValueError('a ray miss cannot carry a plume intersection interval')
      ####
    ####

    object.__setattr__(self, 'wavelengths_m', tuple(self.wavelengths_m))
    object.__setattr__(self, 'lines', lines)
  ####
####


@dataclass(frozen=True, slots=True)
class V1RayTransferWavelengthSample:
  """One ray's returned transfer fields at a selected wavelength."""

  ray_index: int
  origin_m: Vector3
  direction: Vector3
  interval_m: tuple[float, float]
  source_spectral_radiance_W_m2_sr_m: Scalar
  background_transmittance: Scalar
  valid: bool
  status: SampleStatus
  hit: bool
  optical_depth: Scalar
  plume_intersection_t_m: tuple[float, float] | None
####


@dataclass(frozen=True, slots=True)
class V1RayTransferWavelengthSlice:
  """One wavelength sampled across exact requested rays and path evidence."""

  wavelength_index: int
  wavelength_m: float
  lines: tuple[V1RayTransferWavelengthSample, ...]
  source_context: V1VisualizationSourceContext

  def __post_init__(self) -> None:
    if not isinstance(self.source_context, V1VisualizationSourceContext):
      raise TypeError('ray wavelength slice requires its canonical source context')
    ####
    request = self.source_context.request
    if not isinstance(request, SpectralRayTransferRequest):
      raise ValueError('ray wavelength slice source context must retain its exact ray request')
    ####
    if (
      isinstance(self.wavelength_index, bool)
      or not isinstance(self.wavelength_index, int)
      or self.wavelength_index < 0
      or self.wavelength_index >= len(request.wavelengths_m)
    ):
      raise ValueError('ray wavelength index is outside the exact request')
    ####
    if (
      isinstance(self.wavelength_m, bool)
      or not isfinite(self.wavelength_m)
      or self.wavelength_m != request.wavelengths_m[self.wavelength_index]
    ):
      raise ValueError('ray wavelength selection must be numeric and match its exact request axis')
    ####
    if (
      self.source_context.frame_id != request.ray_frame_id
      or len(self.lines) != len(request.ray_origins_m)
    ):
      raise ValueError('ray wavelength slice requires a positive wavelength and ray samples')
    ####
    lines = tuple(self.lines)
    for index, (line, origin, direction, t_min, t_max) in enumerate(zip(
      lines,
      request.ray_origins_m,
      request.ray_directions,
      request.ray_t_min_m,
      request.ray_t_max_m,
      strict=True,
    )):
      if isinstance(line.ray_index, bool) or any(
        isinstance(value, bool)
        for value in (*line.origin_m, *line.direction, *line.interval_m)
      ):
        raise ValueError('ray wavelength geometry and indices must not contain boolean values')
      ####
      if (
        line.ray_index != index
        or line.origin_m != origin
        or line.direction != direction
        or line.interval_m != (t_min, t_max)
      ):
        raise ValueError('ray wavelength slice geometry must match the exact request')
      ####
      if not isinstance(line.valid, bool) or not isinstance(line.hit, bool):
        raise ValueError('ray wavelength slice validity and hit fields must be booleans')
      ####
      if not isinstance(line.status, SampleStatus):
        raise ValueError('ray wavelength slice status must use the contract type')
      ####
      if line.status.code is SampleStatusCode.OK:
        if not line.valid:
          raise ValueError('an OK ray wavelength sample must be valid')
        ####
      elif line.valid or line.hit or line.plume_intersection_t_m is not None:
        raise ValueError('a failed ray wavelength sample must remain invalid without hit evidence')
      ####
      if line.valid:
        radiance = line.source_spectral_radiance_W_m2_sr_m
        transmittance = line.background_transmittance
        depth = line.optical_depth
        if (
          radiance is None
          or isinstance(radiance, bool)
          or not isfinite(radiance)
          or radiance < 0.0
          or transmittance is None
          or isinstance(transmittance, bool)
          or not isfinite(transmittance)
          or not 0.0 <= transmittance <= 1.0
          or (depth is not None and (isinstance(depth, bool) or not isfinite(depth) or depth < 0.0))
        ):
          raise ValueError('valid ray wavelength samples must satisfy transfer value bounds')
        ####
        if not line.hit and (
          radiance != 0.0
          or transmittance != 1.0
          or (depth is not None and depth != 0.0)
        ):
          raise ValueError('a valid ray miss must retain zero source, unit transmittance, and zero optical depth')
        ####
      elif any(value is not None for value in (
        line.source_spectral_radiance_W_m2_sr_m,
        line.background_transmittance,
        line.optical_depth,
      )):
        raise ValueError('invalid ray wavelength values must remain masked')
      ####
      if line.plume_intersection_t_m is not None:
        start, end = line.plume_intersection_t_m
        if isinstance(start, bool) or isinstance(end, bool):
          raise ValueError('ray plume intersection values must not be booleans')
        ####
        if not (
          isfinite(start)
          and isfinite(end)
          and t_min <= start < end <= t_max
        ):
          raise ValueError(
            'ray plume intersection evidence must be finite, increasing, and inside the exact request interval'
          )
        ####
        if not line.hit:
          raise ValueError('a ray miss cannot carry a plume intersection interval')
        ####
      ####
    ####
    object.__setattr__(self, 'lines', lines)
  ####
####


V1VisualizationData: TypeAlias = (
  V1SectionedTubeVisualization
  | V1SignatureVisualization
  | V1RayTransferVisualization
)


def _validate_request_binding(request: object, metadata: ResultMetadata) -> None:
  digest = canonical_digest(request)
  if metadata.request_digest_sha256 != digest:
    raise ValueError('visualization request does not match the result request digest')
  ####
####


def _standard_visual_channel_units(channels: Mapping[str, object]) -> dict[str, str]:
  """Return units defined by canonical channel IDs, without guessing custom ones."""

  units: dict[str, str] = {}
  for channel_name in channels:
    try:
      channel_id = VisualChannelId(channel_name)
    except ValueError:
      continue
    ####
    units[channel_name] = channel_id.unit
  ####
  return units
####


def _rotate_vector(
  quaternion: tuple[float, float, float, float],
  vector: Vector3,
) -> Vector3:
  x, y, z, w = quaternion
  vx, vy, vz = vector
  tx = 2.0 * (y * vz - z * vy)
  ty = 2.0 * (z * vx - x * vz)
  tz = 2.0 * (x * vy - y * vx)
  return (
    vx + w * tx + y * tz - z * ty,
    vy + w * ty + z * tx - x * tz,
    vz + w * tz + x * ty - y * tx,
  )
####


def visualize_sectioned_tube(
  request: VisualSectionedTubeRequest,
  result: VisualSectionedTubeResult,
) -> V1SectionedTubeVisualization:
  """Adapt a canonical visual result after verifying its exact request."""

  if not isinstance(request, VisualSectionedTubeRequest):
    raise TypeError('request must be a VisualSectionedTubeRequest')
  ####
  if not isinstance(result, VisualSectionedTubeResult):
    raise TypeError('result must be a VisualSectionedTubeResult')
  ####
  _validate_request_binding(request, result.metadata)
  if request.output_frame_id != result.metadata.output_frame_id:
    raise ValueError('visual request output frame does not match result metadata')
  ####
  if any(name not in result.channels for name in request.requested_channels):
    raise ValueError('visual result omits a channel requested by the exact request')
  ####
  if request.include_visual_bounds != (result.visual_bounds is not None):
    raise ValueError('visual result bounds do not match the exact include_visual_bounds request option')
  ####
  return V1SectionedTubeVisualization(
    frame_id=result.metadata.output_frame_id,
    time_s=result.metadata.snapshot.time_s,
    sections=tuple(result.sections),
    channels=result.channels,
    source_context=V1VisualizationSourceContext.from_metadata(result.metadata, request),
    summary=result.summary,
    visual_bounds=result.visual_bounds,
    channel_units=_standard_visual_channel_units(result.channels),
  )
####


def build_v1_sectioned_tube_mesh(
  request: VisualSectionedTubeRequest,
  result: VisualSectionedTubeResult,
  *,
  radial_segments: int = 24,
  cap_ends: bool = True,
) -> V1SectionedTubeMesh:
  """Tessellate the exact canonical visual result without adding plume regions."""

  if isinstance(radial_segments, bool) or not isinstance(radial_segments, int):
    raise TypeError('radial_segments must be an integer')
  ####
  if radial_segments < 3:
    raise ValueError('radial_segments must be at least three')
  ####
  if not isinstance(cap_ends, bool):
    raise TypeError('cap_ends must be a bool')
  ####
  visualization = visualize_sectioned_tube(request, result)
  vertices: list[Vector3] = []
  faces: list[tuple[int, int, int]] = []
  face_sections: list[int] = []
  for section in visualization.sections:
    for radial_index in range(radial_segments):
      angle = 2.0 * pi * radial_index / radial_segments
      local = (
        section.radius_major_m * cos(angle),
        section.radius_minor_m * sin(angle),
        0.0,
      )
      offset = _rotate_vector(section.section_to_output_xyzw, local)
      vertices.append((
        float(section.center_m[0] + offset[0]),
        float(section.center_m[1] + offset[1]),
        float(section.center_m[2] + offset[2]),
      ))
    ####
  ####
  for section_index in range(len(visualization.sections) - 1):
    first = section_index * radial_segments
    second = (section_index + 1) * radial_segments
    for radial_index in range(radial_segments):
      following = (radial_index + 1) % radial_segments
      a, b = first + radial_index, first + following
      c, d = second + radial_index, second + following
      faces.extend(((a, c, b), (b, c, d)))
      face_sections.extend((section_index, section_index))
    ####
  ####
  if cap_ends:
    first_center = len(vertices)
    first = visualization.sections[0].center_m
    vertices.append((float(first[0]), float(first[1]), float(first[2])))
    last_center = len(vertices)
    last = visualization.sections[-1].center_m
    vertices.append((float(last[0]), float(last[1]), float(last[2])))
    last_ring = (len(visualization.sections) - 1) * radial_segments
    for radial_index in range(radial_segments):
      following = (radial_index + 1) % radial_segments
      faces.append((first_center, following, radial_index))
      face_sections.append(0)
      faces.append((last_center, last_ring + radial_index, last_ring + following))
      face_sections.append(len(visualization.sections) - 1)
    ####
  ####
  return V1SectionedTubeMesh(
    frame_id=visualization.frame_id,
    vertices_m=tuple(vertices),
    faces=tuple(faces),
    face_section_indices=tuple(face_sections),
    channels=visualization.channels,
    source_context=visualization.source_context,
    summary=visualization.summary,
    visual_bounds=visualization.visual_bounds,
    channel_units=visualization.channel_units,
  )
####


def project_v1_sectioned_tube_orthographic(
  request: VisualSectionedTubeRequest,
  result: VisualSectionedTubeResult,
  *,
  plane: OrthographicPlane = 'xy',
  radial_samples: int = 32,
) -> V1SectionedTubeOrthographicProjection:
  """Project declared section rings onto XY, XZ, or YZ without interpolation.

  This is an orthographic display projection of the source sections, not a
  physical plane cut through the plume. Channel values and their declared
  units stay attached to each source station; unknown units remain unspecified.
  """

  if plane not in ('xy', 'xz', 'yz'):
    raise ValueError("plane must be one of 'xy', 'xz', or 'yz'")
  ####
  if isinstance(radial_samples, bool) or not isinstance(radial_samples, int):
    raise TypeError('radial_samples must be an integer')
  ####
  if radial_samples < 3:
    raise ValueError('radial_samples must be at least three')
  ####
  visualization = visualize_sectioned_tube(request, result)
  axis_indices = ({'x': 0, 'y': 1, 'z': 2}[plane[0]], {'x': 0, 'y': 1, 'z': 2}[plane[1]])
  projected_sections: list[V1ProjectedTubeSection] = []
  for section_index, section in enumerate(visualization.sections):
    points: list[Vector2] = []
    for sample_index in range(radial_samples):
      angle = 2.0 * pi * sample_index / radial_samples
      local = (
        section.radius_major_m * cos(angle),
        section.radius_minor_m * sin(angle),
        0.0,
      )
      offset = _rotate_vector(section.section_to_output_xyzw, local)
      output_point = tuple(
        float(section.center_m[index] + offset[index])
        for index in axis_indices
      )
      points.append((output_point[0], output_point[1]))
    ####
    points.append(points[0])
    projected_sections.append(V1ProjectedTubeSection(
      section_index=section_index,
      arc_length_m=section.arc_length_m,
      points_m=tuple(points),
      channel_values={
        name: values[section_index]
        for name, values in visualization.channels.items()
      },
      channel_units=visualization.channel_units,
    ))
  ####
  return V1SectionedTubeOrthographicProjection(
    frame_id=visualization.frame_id,
    time_s=visualization.time_s,
    plane=plane,
    axis_labels=(plane[0], plane[1]),
    radial_samples=radial_samples,
    sections=tuple(projected_sections),
    source_context=visualization.source_context,
    summary=visualization.summary,
    visual_bounds=visualization.visual_bounds,
  )
####


def slice_v1_sectioned_tube_plane(
  request: VisualSectionedTubeRequest,
  result: VisualSectionedTubeResult,
  *,
  plane_origin_m: Vector3,
  plane_normal: Vector3,
  radial_segments: int = 32,
) -> V1SectionedTubePlaneSlice:
  """Intersect a canonical tube's declared display mesh with an exact plane.

  The returned contour is exact for the deterministic triangle mesh generated
  from the request-bound section rings. Section channels are linearly
  interpolated over those same triangles and stay associated with the contour
  points. Neither geometry nor channel interpolation represents an underlying
  flow-field slice.
  """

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
  unit_normal = tuple(value / normal_length for value in normal)
  visualization = visualize_sectioned_tube(request, result)
  mesh = build_v1_sectioned_tube_mesh(
    request,
    result,
    radial_segments=radial_segments,
    cap_ends=True,
  )
  section_count = len(visualization.sections)
  ring_vertex_count = section_count * radial_segments
  vertex_section_indices = [
    vertex_index // radial_segments
    for vertex_index in range(ring_vertex_count)
  ]
  if len(mesh.vertices_m) == ring_vertex_count + 2:
    vertex_section_indices.extend((0, section_count - 1))
  ####
  if len(vertex_section_indices) != len(mesh.vertices_m):
    raise ValueError('display mesh vertices do not align with section channel samples')
  ####
  vertex_channel_values = {
    name: tuple(values[index] for index in vertex_section_indices)
    for name, values in visualization.channels.items()
  }
  extent = max(
    max(vertex[axis] for vertex in mesh.vertices_m)
    - min(vertex[axis] for vertex in mesh.vertices_m)
    for axis in range(3)
  )
  tolerance = max(1.0e-12, extent * 1.0e-10)
  def point_key(point: Vector3) -> _NodeKey:
    return tuple(int(round(value / tolerance)) for value in point)  # type: ignore[return-value]
  ####

  node_points: dict[_NodeKey, Vector3] = {}
  node_channel_values: dict[_NodeKey, dict[str, float]] = {}
  segment_keys: set[tuple[_NodeKey, _NodeKey]] = set()
  coplanar_edge_counts: dict[tuple[_NodeKey, _NodeKey], int] = {}

  def retain_point(
    point: Vector3,
    channel_values: Mapping[str, float] | None = None,
  ) -> _NodeKey:
    key = point_key(point)
    node_points.setdefault(key, point)
    if channel_values is not None:
      retained = node_channel_values.setdefault(key, {})
      for name, value in channel_values.items():
        previous = retained.get(name)
        if previous is not None:
          channel_tolerance = 1.0e-9 * max(1.0, abs(previous), abs(value))
          if abs(previous - value) > channel_tolerance:
            raise ValueError(
              'display-mesh channel interpolation is inconsistent at a shared slice vertex'
            )
          ####
        else:
          retained[name] = value
        ####
      ####
    ####
    return key
  ####

  def retain_segment(first: Vector3, second: Vector3) -> None:
    first_key = retain_point(first)
    second_key = retain_point(second)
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
    triangle = tuple(mesh.vertices_m[index] for index in face)
    triangle_channels = tuple(
      {
        name: values[vertex_index]
        for name, values in vertex_channel_values.items()
      }
      for vertex_index in face
    )
    distances = tuple(
      sum(
        (point[axis] - origin[axis]) * unit_normal[axis]
        for axis in range(3)
      )
      for point in triangle
    )
    if all(abs(distance) <= tolerance for distance in distances):
      for edge_index in range(3):
        following_index = (edge_index + 1) % 3
        first_key = retain_point(triangle[edge_index], triangle_channels[edge_index])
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

    intersections: dict[_NodeKey, Vector3] = {}
    for edge_index in range(3):
      first = triangle[edge_index]
      second = triangle[(edge_index + 1) % 3]
      first_distance = distances[edge_index]
      second_distance = distances[(edge_index + 1) % 3]
      first_on_plane = abs(first_distance) <= tolerance
      second_on_plane = abs(second_distance) <= tolerance
      if first_on_plane:
        intersections[
          retain_point(first, triangle_channels[edge_index])
        ] = first
      ####
      if second_on_plane:
        intersections[
          retain_point(second, triangle_channels[(edge_index + 1) % 3])
        ] = second
      ####
      if (
        (first_distance < -tolerance and second_distance > tolerance)
        or (first_distance > tolerance and second_distance < -tolerance)
      ):
        fraction = first_distance / (first_distance - second_distance)
        crossing = tuple(
          first[axis] + fraction * (second[axis] - first[axis])
          for axis in range(3)
        )
        crossing_channels = {
          name: (
            triangle_channels[edge_index][name] * (1.0 - fraction)
            + triangle_channels[(edge_index + 1) % 3][name] * fraction
          )
          for name in vertex_channel_values
        }
        intersections[
          retain_point(crossing, crossing_channels)  # type: ignore[arg-type]
        ] = crossing  # type: ignore[assignment]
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

  adjacency: dict[_NodeKey, list[tuple[_NodeKey, _NodeKey]]] = {}
  for edge in sorted(segment_keys):
    adjacency.setdefault(edge[0], []).append(edge)
    adjacency.setdefault(edge[1], []).append(edge)
  ####
  unused = set(segment_keys)

  def walk(start: _NodeKey, first_edge: tuple[_NodeKey, _NodeKey]) -> tuple[_NodeKey, ...]:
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

  polyline_keys: list[tuple[_NodeKey, ...]] = []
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
  sliced_channel_values = {
    name: tuple(
      tuple(node_channel_values[key][name] for key in line)
      for line in polyline_keys
    )
    for name in visualization.channels
  }

  return V1SectionedTubePlaneSlice(
    frame_id=mesh.frame_id,
    time_s=result.metadata.snapshot.time_s,
    plane_origin_m=origin,  # type: ignore[arg-type]
    plane_normal=unit_normal,  # type: ignore[arg-type]
    polylines_m=polylines,
    radial_segments=radial_segments,
    source_context=mesh.source_context,
    summary=visualization.summary,
    visual_bounds=visualization.visual_bounds,
    channel_values_by_polyline=sliced_channel_values,
    channel_units=visualization.channel_units,
  )
####


def visualize_spectral_signature(
  request: SpectralSignatureRequest,
  result: SpectralSignatureResult,
) -> V1SignatureVisualization:
  """Join the exact Signature request axes to its wavelength values and mask."""

  if not isinstance(request, SpectralSignatureRequest):
    raise TypeError('request must be a SpectralSignatureRequest')
  ####
  if not isinstance(result, SpectralSignatureResult):
    raise TypeError('result must be a SpectralSignatureResult')
  ####
  _validate_request_binding(request, result.metadata)
  if request.direction_frame_id != result.metadata.output_frame_id:
    raise ValueError('signature direction frame does not match result metadata')
  ####
  expected_shape = (len(request.source_to_observer_directions), len(request.wavelengths_m))
  if any(
    (len(matrix), len(matrix[0])) != expected_shape
    for matrix in (result.spectral_radiant_intensity, result.validity_mask)
  ):
    raise ValueError('signature result shape does not match the exact request axes')
  ####
  values = tuple(
    tuple(value if valid else None for value, valid in zip(row, mask, strict=True))
    for row, mask in zip(
      result.spectral_radiant_intensity,
      result.validity_mask,
      strict=True,
    )
  )
  uncertainty = None
  if result.absolute_standard_uncertainty is not None:
    uncertainty = tuple(
      tuple(value if valid else None for value, valid in zip(row, mask, strict=True))
      for row, mask in zip(
        result.absolute_standard_uncertainty,
        result.validity_mask,
        strict=True,
      )
    )
  ####
  return V1SignatureVisualization(
    frame_id=result.metadata.output_frame_id,
    time_s=result.metadata.snapshot.time_s,
    directions=tuple(request.source_to_observer_directions),
    wavelengths_m=tuple(request.wavelengths_m),
    radiant_intensity_W_sr_m=values,
    validity_mask=tuple(tuple(row) for row in result.validity_mask),
    absolute_standard_uncertainty=uncertainty,
    direction_status=tuple(result.direction_status),
    source_context=V1VisualizationSourceContext.from_metadata(result.metadata, request),
  )
####


def _checked_selection_index(index: int, count: int, name: str) -> int:
  if isinstance(index, bool) or not isinstance(index, int):
    raise TypeError(f'{name} must be an integer')
  ####
  if index < 0 or index >= count:
    raise IndexError(f'{name} out of range: {index}')
  ####
  return index
####


def project_v1_signature_direction_spectrum(
  visualization: V1SignatureVisualization,
  *,
  direction_index: int,
) -> V1SignatureDirectionSpectrum:
  """Select one exact direction spectrum from a request-bound Signature view."""

  if not isinstance(visualization, V1SignatureVisualization):
    raise TypeError('visualization must be a V1SignatureVisualization')
  ####
  index = _checked_selection_index(direction_index, len(visualization.directions), 'direction_index')
  uncertainty = visualization.absolute_standard_uncertainty
  return V1SignatureDirectionSpectrum(
    direction_index=index,
    direction=visualization.directions[index],
    wavelengths_m=visualization.wavelengths_m,
    radiant_intensity_W_sr_m=visualization.radiant_intensity_W_sr_m[index],
    validity_mask=visualization.validity_mask[index],
    absolute_standard_uncertainty_W_sr_m=(None if uncertainty is None else uncertainty[index]),
    direction_status=visualization.direction_status[index],
    source_context=visualization.source_context,
  )
####


def project_v1_signature_wavelength_direction_slice(
  visualization: V1SignatureVisualization,
  *,
  wavelength_index: int,
) -> V1SignatureWavelengthDirectionSlice:
  """Select one sampled wavelength over exact directions without interpolation."""

  if not isinstance(visualization, V1SignatureVisualization):
    raise TypeError('visualization must be a V1SignatureVisualization')
  ####
  index = _checked_selection_index(wavelength_index, len(visualization.wavelengths_m), 'wavelength_index')
  uncertainty = visualization.absolute_standard_uncertainty
  return V1SignatureWavelengthDirectionSlice(
    wavelength_index=index,
    wavelength_m=visualization.wavelengths_m[index],
    directions=visualization.directions,
    radiant_intensity_W_sr_m=tuple(row[index] for row in visualization.radiant_intensity_W_sr_m),
    validity_mask=tuple(row[index] for row in visualization.validity_mask),
    absolute_standard_uncertainty_W_sr_m=(
      None if uncertainty is None else tuple(row[index] for row in uncertainty)
    ),
    direction_status=visualization.direction_status,
    source_context=visualization.source_context,
  )
####


def project_v1_ray_transfer_wavelength_slice(
  visualization: V1RayTransferVisualization,
  *,
  wavelength_index: int,
) -> V1RayTransferWavelengthSlice:
  """Select one wavelength across exact rays without mixing transfer fields."""

  if not isinstance(visualization, V1RayTransferVisualization):
    raise TypeError('visualization must be a V1RayTransferVisualization')
  ####
  index = _checked_selection_index(wavelength_index, len(visualization.wavelengths_m), 'wavelength_index')
  selected_lines: list[V1RayTransferWavelengthSample] = []
  for line in visualization.lines:
    counts = (
      len(line.wavelengths_m),
      len(line.source_spectral_radiance_W_m2_sr_m),
      len(line.background_transmittance),
      len(line.validity_mask),
    )
    if any(count != len(visualization.wavelengths_m) for count in counts):
      raise ValueError('ray line fields must match the shared wavelength axis')
    ####
    if line.wavelengths_m != visualization.wavelengths_m:
      raise ValueError('ray line wavelength axis does not match the shared view axis')
    ####
    if line.optical_depth is not None and len(line.optical_depth) != len(visualization.wavelengths_m):
      raise ValueError('optical-depth values must match the shared wavelength axis')
    ####
    selected_lines.append(V1RayTransferWavelengthSample(
      ray_index=line.ray_index,
      origin_m=line.origin_m,
      direction=line.direction,
      interval_m=line.interval_m,
      source_spectral_radiance_W_m2_sr_m=line.source_spectral_radiance_W_m2_sr_m[index],
      background_transmittance=line.background_transmittance[index],
      valid=line.validity_mask[index],
      status=line.status,
      hit=line.hit,
      optical_depth=None if line.optical_depth is None else line.optical_depth[index],
      plume_intersection_t_m=line.plume_intersection_t_m,
    ))
  ####
  return V1RayTransferWavelengthSlice(
    wavelength_index=index,
    wavelength_m=visualization.wavelengths_m[index],
    lines=tuple(selected_lines),
    source_context=visualization.source_context,
  )
####


def visualize_spectral_ray_transfer(
  request: SpectralRayTransferRequest,
  result: SpectralRayTransferResult,
) -> V1RayTransferVisualization:
  """Join exact ray geometry and wavelength axes to returned transfer fields."""

  if not isinstance(request, SpectralRayTransferRequest):
    raise TypeError('request must be a SpectralRayTransferRequest')
  ####
  if not isinstance(result, SpectralRayTransferResult):
    raise TypeError('result must be a SpectralRayTransferResult')
  ####
  _validate_request_binding(request, result.metadata)
  if request.ray_frame_id != result.metadata.output_frame_id:
    raise ValueError('ray request frame does not match result metadata')
  ####
  ray_count = len(request.ray_origins_m)
  wavelength_count = len(request.wavelengths_m)
  matrices = (
    result.source_spectral_radiance,
    result.background_transmittance,
    result.validity_mask,
  )
  if any(
    len(matrix) != ray_count or any(len(row) != wavelength_count for row in matrix)
    for matrix in matrices
  ):
    raise ValueError('ray result shape does not match the exact request axes')
  ####
  if result.optical_depth is not None and (
    len(result.optical_depth) != ray_count
    or any(len(row) != wavelength_count for row in result.optical_depth)
  ):
    raise ValueError('optical-depth shape does not match the exact request axes')
  ####
  validate_ray_intervals_for_request(request, result)
  context = V1VisualizationSourceContext.from_metadata(result.metadata, request)
  lines: list[V1RayTransferLine] = []
  for index in range(ray_count):
    mask = tuple(result.validity_mask[index])
    interval = (
      None
      if result.plume_intersection_t_m is None
      else result.plume_intersection_t_m[index]
    )
    lines.append(V1RayTransferLine(
      ray_index=index,
      origin_m=request.ray_origins_m[index],
      direction=request.ray_directions[index],
      interval_m=(request.ray_t_min_m[index], request.ray_t_max_m[index]),
      wavelengths_m=tuple(request.wavelengths_m),
      source_spectral_radiance_W_m2_sr_m=tuple(
        value if valid else None
        for value, valid in zip(result.source_spectral_radiance[index], mask, strict=True)
      ),
      background_transmittance=tuple(
        value if valid else None
        for value, valid in zip(result.background_transmittance[index], mask, strict=True)
      ),
      validity_mask=mask,
      status=result.ray_status[index],
      hit=result.hit_mask[index],
      optical_depth=(
        None
        if result.optical_depth is None
        else tuple(
          value if valid else None
          for value, valid in zip(result.optical_depth[index], mask, strict=True)
        )
      ),
      plume_intersection_t_m=interval,
    ))
  ####
  return V1RayTransferVisualization(
    frame_id=result.metadata.output_frame_id,
    time_s=result.metadata.snapshot.time_s,
    wavelengths_m=tuple(request.wavelengths_m),
    lines=tuple(lines),
    source_context=context,
  )
####


def extract_v1_visualization_data(
  request: VisualSectionedTubeRequest | SpectralSignatureRequest | SpectralRayTransferRequest,
  result: VisualSectionedTubeResult | SpectralSignatureResult | SpectralRayTransferResult,
) -> V1VisualizationData:
  """Dispatch a canonical request/result pair without discarding its request."""

  if isinstance(request, VisualSectionedTubeRequest) and isinstance(result, VisualSectionedTubeResult):
    return visualize_sectioned_tube(request, result)
  ####
  if isinstance(request, SpectralSignatureRequest) and isinstance(result, SpectralSignatureResult):
    return visualize_spectral_signature(request, result)
  ####
  if isinstance(request, SpectralRayTransferRequest) and isinstance(result, SpectralRayTransferResult):
    return visualize_spectral_ray_transfer(request, result)
  ####
  raise TypeError('request and result must be a matching canonical v1 product pair')
####
