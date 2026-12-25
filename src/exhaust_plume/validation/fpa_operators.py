"""Downstream pixel/detector operators for ray-transfer results.

The adapter in this module is deliberately downstream of the optical product.
It converts source spectral radiance into expected detector electrons using
explicit ray collection weights, a detector response, and an exposure time.
An explicitly seeded synthetic operator can sample shot and additive Gaussian
noise from that expectation. Neither path creates a plume field, mutates the
ray-transfer contract, or advertises a focal-plane provider.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import atan, fsum, isclose, isfinite, sqrt
from numbers import Real
from typing import Literal

import numpy as np

from exhaust_plume.validation.measurement_operators import sample_spectral_rows
from exhaust_plume.contracts.ray_transfer_v1 import (
  SpectralRayTransferRequest,
  SpectralRayTransferResult,
  validate_ray_intervals_for_request,
)
from exhaust_plume.contracts.common_v1 import ApplicabilityStatus, canonical_digest
from exhaust_plume.contracts.fpa_detector_v1 import (
  FPA_PINHOLE_RECTILINEAR_PROJECTION_MODEL_ID,
  fpa_measurement_operator_digest,
)
from exhaust_plume.validation.sensor_operators import (
  ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID,
  AtmosphericPathLayer,
  apply_atmospheric_path_layers,
  compose_atmospheric_path_layers,
)


FPA_PIXEL_DETECTOR_OPERATOR_ID = 'op.sensor.fpa-pixel-detector'
FPA_POINT_SPREAD_OPERATOR_ID = 'op.sensor.fpa-point-spread'
FPA_DIGITIZATION_OPERATOR_ID = 'op.sensor.fpa-digitization'
FPA_NOISE_REALIZATION_OPERATOR_ID = 'op.sensor.fpa-noise-realization'
FPA_SAMPLE_DIGITIZATION_OPERATOR_ID = 'op.sensor.fpa-noise-digitization'
FPA_PINHOLE_MAPPING_MODEL_ID = 'ideal-pinhole-pixel-center-v1'
FPA_BROWN_CONRADY_MAPPING_MODEL_ID = 'brown-conrady-pixel-center-v1'
FPA_DECLARED_MAPPING_MODEL_ID = 'declared-ray-to-pixel-mapping-v1'
FPA_TEMPORAL_EXPOSURE_OPERATOR_ID = 'op.sensor.fpa-temporal-exposure-integral'
FPA_PSF_SPECTRAL_SCOPE_ACHROMATIC = 'achromatic'
FPA_PSF_EDGE_POLICY_MASK_INCOMPLETE_SUPPORT = 'mask-incomplete-support'
PLANCK_CONSTANT_J_S = 6.62607015e-34
SPEED_OF_LIGHT_M_PER_S = 299792458.0

FloatMatrix = tuple[tuple[float, ...], ...]
BoolMatrix = tuple[tuple[bool, ...], ...]
IntMatrix = tuple[tuple[int, ...], ...]


def _finite_float(value: object, field_name: str) -> float:
  if isinstance(value, bool):
    raise ValueError(f'{field_name} must be numeric, not boolean')
  ####
  if not isinstance(value, Real):
    raise ValueError(f'{field_name} must contain real numeric values')
  ####
  normalized = float(value)
  if not isfinite(normalized):
    raise ValueError(f'{field_name} must contain finite values')
  ####
  return normalized
####


def _reject_boolean_numeric(value: object, field_name: str) -> None:
  if isinstance(value, bool):
    raise ValueError(f'{field_name} must be numeric, not boolean')
  ####
  if isinstance(value, (tuple, list)):
    for item in value:
      _reject_boolean_numeric(item, field_name)
    ####
  ####
####


def _positive_axis(values: tuple[float, ...] | list[float], field_name: str) -> tuple[float, ...]:
  axis = tuple(_finite_float(value, field_name) for value in values)
  if len(axis) < 2 or not all(value > 0.0 for value in axis):
    raise ValueError(f'{field_name} must contain at least two finite positive values')
  ####
  if any(right <= left for left, right in zip(axis, axis[1:])):
    raise ValueError(f'{field_name} must be strictly increasing')
  ####
  return axis
####


def _finite_vector(
    values: tuple[float, ...] | list[float],
    *,
    field_name: str,
    minimum: float | None = None,
    maximum: float | None = None,
) -> tuple[float, ...]:
  vector = tuple(_finite_float(value, field_name) for value in values)
  if not vector:
    raise ValueError(f'{field_name} must contain finite values')
  ####
  if minimum is not None and any(value < minimum for value in vector):
    raise ValueError(f'{field_name} must be >= {minimum:g}')
  ####
  if maximum is not None and any(value > maximum for value in vector):
    raise ValueError(f'{field_name} must be <= {maximum:g}')
  ####
  return vector
####


def _matrix(
    values: tuple[tuple[float, ...], ...] | list[tuple[float, ...]] | list[list[float]],
    *,
    row_count: int,
    column_count: int,
    field_name: str,
    minimum: float | None = None,
    maximum: float | None = None,
) -> FloatMatrix:
  matrix = tuple(
    tuple(_finite_float(value, field_name) for value in row)
    for row in values
  )
  if len(matrix) != row_count or any(len(row) != column_count for row in matrix):
    raise ValueError(f'{field_name} must have shape ({row_count}, {column_count})')
  ####
  if any(not isfinite(value) for row in matrix for value in row):
    raise ValueError(f'{field_name} must contain finite values')
  ####
  if minimum is not None and any(value < minimum for row in matrix for value in row):
    raise ValueError(f'{field_name} values must be >= {minimum:g}')
  ####
  if maximum is not None and any(value > maximum for row in matrix for value in row):
    raise ValueError(f'{field_name} values must be <= {maximum:g}')
  ####
  return matrix
####


def _bool_matrix(
  values: tuple[tuple[bool, ...], ...] | list[tuple[bool, ...]] | list[list[bool]],
  *,
  row_count: int,
  column_count: int,
  field_name: str,
) -> BoolMatrix:
  matrix = tuple(tuple(value for value in row) for row in values)
  if len(matrix) != row_count or any(len(row) != column_count for row in matrix):
    raise ValueError(f'{field_name} must have shape ({row_count}, {column_count})')
  ####
  if any(not isinstance(value, bool) for row in matrix for value in row):
    raise ValueError(f'{field_name} must contain boolean values')
  ####
  return matrix
####


def _positive_dimension(value: int, field_name: str) -> int:
  if isinstance(value, bool) or not isinstance(value, int) or value < 1:
    raise ValueError(f'{field_name} must be a positive integer')
  ####
  return value
####


def _optional_identity(value: str | None, field_name: str) -> str | None:
  if value is not None and (not isinstance(value, str) or not value):
    raise ValueError(f'{field_name} must be a nonempty string when supplied')
  ####
  return value
####


@dataclass(frozen=True, slots=True)
class FpaBrownConradyDistortion:
  """Calibrated radial/tangential lens distortion in normalized image space.

  The coefficients use the Brown-Conrady convention. ``max_normalized_radius``
  bounds the invertible calibration domain in ideal normalized image
  coordinates; a ray grid that requires an inverse outside this domain fails
  closed.
  """

  radial_k1: float
  radial_k2: float
  radial_k3: float
  tangential_p1: float
  tangential_p2: float
  max_normalized_radius: float

  def __post_init__(self) -> None:
    for name in (
      'radial_k1',
      'radial_k2',
      'radial_k3',
      'tangential_p1',
      'tangential_p2',
    ):
      object.__setattr__(self, name, _finite_float(getattr(self, name), name))
    ####
    radius = _finite_float(self.max_normalized_radius, 'max_normalized_radius')
    if radius <= 0.0:
      raise ValueError('max_normalized_radius must be finite and positive')
    ####
    object.__setattr__(self, 'max_normalized_radius', radius)
  ####

  def distort_normalized(self, x: float, y: float) -> tuple[float, float]:
    """Map ideal normalized image coordinates to distorted coordinates."""

    x_value = _finite_float(x, 'normalized image x')
    y_value = _finite_float(y, 'normalized image y')
    radius_squared = x_value * x_value + y_value * y_value
    if radius_squared > self.max_normalized_radius**2:
      raise ValueError('ideal normalized image coordinate lies outside the calibrated distortion domain')
    ####
    radial = (
      1.0
      + self.radial_k1 * radius_squared
      + self.radial_k2 * radius_squared**2
      + self.radial_k3 * radius_squared**3
    )
    distorted_x = (
      x_value * radial
      + 2.0 * self.tangential_p1 * x_value * y_value
      + self.tangential_p2 * (radius_squared + 2.0 * x_value * x_value)
    )
    distorted_y = (
      y_value * radial
      + self.tangential_p1 * (radius_squared + 2.0 * y_value * y_value)
      + 2.0 * self.tangential_p2 * x_value * y_value
    )
    if not isfinite(distorted_x) or not isfinite(distorted_y):
      raise ValueError('Brown-Conrady distortion produced non-finite coordinates')
    ####
    return distorted_x, distorted_y
  ####

  def undistort_normalized(self, x_distorted: float, y_distorted: float) -> tuple[float, float]:
    """Invert one measured image coordinate inside the calibrated domain.

    A damped Newton iteration rejects singular/folded Jacobians, iterates that
    leave the declared field-of-view domain, and roots that do not converge.
    It never extrapolates an uncalibrated pixel into a ray.
    """

    target_x = _finite_float(x_distorted, 'distorted normalized image x')
    target_y = _finite_float(y_distorted, 'distorted normalized image y')
    x_value, y_value = target_x, target_y
    target_radius = sqrt(target_x * target_x + target_y * target_y)
    if target_radius > self.max_normalized_radius:
      scale = self.max_normalized_radius / target_radius
      x_value *= scale
      y_value *= scale
    ####
    for _ in range(32):
      mapped_x, mapped_y = self.distort_normalized(x_value, y_value)
      residual_x = mapped_x - target_x
      residual_y = mapped_y - target_y
      residual_norm = sqrt(residual_x * residual_x + residual_y * residual_y)
      radius_squared = x_value * x_value + y_value * y_value
      if residual_norm <= 1.0e-12:
        if radius_squared > self.max_normalized_radius**2:
          raise ValueError('pixel lies outside the calibrated distortion domain')
        ####
        radial_slope = (
          self.radial_k1
          + 2.0 * self.radial_k2 * radius_squared
          + 3.0 * self.radial_k3 * radius_squared**2
        )
        radial = (
          1.0
          + self.radial_k1 * radius_squared
          + self.radial_k2 * radius_squared**2
          + self.radial_k3 * radius_squared**3
        )
        radial_x = 2.0 * x_value * radial_slope
        radial_y = 2.0 * y_value * radial_slope
        jacobian_xx = (
          radial + x_value * radial_x
          + 2.0 * self.tangential_p1 * y_value
          + 6.0 * self.tangential_p2 * x_value
        )
        jacobian_xy = (
          x_value * radial_y
          + 2.0 * self.tangential_p1 * x_value
          + 2.0 * self.tangential_p2 * y_value
        )
        jacobian_yx = (
          y_value * radial_x
          + 2.0 * self.tangential_p1 * x_value
          + 2.0 * self.tangential_p2 * y_value
        )
        jacobian_yy = (
          radial + y_value * radial_y
          + 6.0 * self.tangential_p1 * y_value
          + 2.0 * self.tangential_p2 * x_value
        )
        determinant = jacobian_xx * jacobian_yy - jacobian_xy * jacobian_yx
        if not isfinite(determinant) or determinant <= 1.0e-12:
          raise ValueError('Brown-Conrady calibration has a singular or folded Jacobian')
        ####
        return x_value, y_value
      ####

      radial_slope = (
        self.radial_k1
        + 2.0 * self.radial_k2 * radius_squared
        + 3.0 * self.radial_k3 * radius_squared**2
      )
      radial = (
        1.0
        + self.radial_k1 * radius_squared
        + self.radial_k2 * radius_squared**2
        + self.radial_k3 * radius_squared**3
      )
      radial_x = 2.0 * x_value * radial_slope
      radial_y = 2.0 * y_value * radial_slope
      jacobian_xx = (
        radial + x_value * radial_x
        + 2.0 * self.tangential_p1 * y_value
        + 6.0 * self.tangential_p2 * x_value
      )
      jacobian_xy = (
        x_value * radial_y
        + 2.0 * self.tangential_p1 * x_value
        + 2.0 * self.tangential_p2 * y_value
      )
      jacobian_yx = (
        y_value * radial_x
        + 2.0 * self.tangential_p1 * x_value
        + 2.0 * self.tangential_p2 * y_value
      )
      jacobian_yy = (
        radial + y_value * radial_y
        + 6.0 * self.tangential_p1 * y_value
        + 2.0 * self.tangential_p2 * x_value
      )
      determinant = jacobian_xx * jacobian_yy - jacobian_xy * jacobian_yx
      if not isfinite(determinant) or determinant <= 1.0e-12:
        raise ValueError('Brown-Conrady calibration has a singular or folded Jacobian')
      ####
      step_x = (jacobian_yy * residual_x - jacobian_xy * residual_y) / determinant
      step_y = (-jacobian_yx * residual_x + jacobian_xx * residual_y) / determinant
      accepted = False
      damping = 1.0
      for _ in range(24):
        trial_x = x_value - damping * step_x
        trial_y = y_value - damping * step_y
        if trial_x * trial_x + trial_y * trial_y <= self.max_normalized_radius**2:
          trial_mapped_x, trial_mapped_y = self.distort_normalized(trial_x, trial_y)
          trial_residual_x = trial_mapped_x - target_x
          trial_residual_y = trial_mapped_y - target_y
          trial_norm = sqrt(
            trial_residual_x * trial_residual_x
            + trial_residual_y * trial_residual_y
          )
          if trial_norm < residual_norm:
            x_value, y_value = trial_x, trial_y
            accepted = True
            break
          ####
        ####
        damping *= 0.5
      ####
      if not accepted:
        raise ValueError(
          'Brown-Conrady inverse lies outside the calibrated distortion domain '
          'or did not converge'
        )
      ####
    ####
    raise ValueError('Brown-Conrady inverse did not converge within 32 iterations')
  ####
####


@dataclass(frozen=True, slots=True)
class FpaCameraOptics:
  """Declared camera/optics metadata for a ray-to-pixel mapping.

  This record does not generate rays or infer a projection.  The caller must
  provide the explicit pixel indices and ``m² sr`` collection weights in
  :class:`FpaPixelGeometry`; this record preserves the camera/optics identity
  that was used to produce that mapping. ``build_pinhole_fpa_ray_grid`` is the
  separate explicit ideal-pinhole mapper for the supported center-ray model.
  """

  camera_id: str
  focal_length_m: float
  pixel_pitch_m: tuple[float, float]
  principal_point_px: tuple[float, float]
  aperture_area_m2: float
  mapping_model_id: str = 'declared-ray-to-pixel-mapping-v1'
  distortion: FpaBrownConradyDistortion | None = None
  angular_projection_model_id: Literal['pinhole-rectilinear-v1'] | None = None
  point_spread_function: FpaPointSpreadFunction | None = None

  def __post_init__(self) -> None:
    if not isinstance(self.camera_id, str) or not self.camera_id:
      raise ValueError('camera_id must not be empty')
    ####
    focal_length = _finite_float(self.focal_length_m, 'focal_length_m')
    aperture_area = _finite_float(self.aperture_area_m2, 'aperture_area_m2')
    if focal_length <= 0.0:
      raise ValueError('focal_length_m must be finite and positive')
    ####
    pixel_pitch = tuple(
      _finite_float(value, 'pixel_pitch_m') for value in self.pixel_pitch_m
    )
    if len(pixel_pitch) != 2 or not all(value > 0.0 for value in pixel_pitch):
      raise ValueError('pixel_pitch_m must contain two finite positive values')
    ####
    principal_point = tuple(
      _finite_float(value, 'principal_point_px')
      for value in self.principal_point_px
    )
    if len(principal_point) != 2:
      raise ValueError('principal_point_px must contain two finite values')
    ####
    if aperture_area <= 0.0:
      raise ValueError('aperture_area_m2 must be finite and positive')
    ####
    if not isinstance(self.mapping_model_id, str) or not self.mapping_model_id:
      raise ValueError('mapping_model_id must not be empty')
    ####
    if self.distortion is not None and not isinstance(
      self.distortion,
      FpaBrownConradyDistortion,
    ):
      raise ValueError('distortion must be FpaBrownConradyDistortion when supplied')
    ####
    if self.mapping_model_id == FPA_BROWN_CONRADY_MAPPING_MODEL_ID:
      if self.distortion is None:
        raise ValueError('Brown-Conrady mapping requires calibrated distortion coefficients')
      ####
    elif self.distortion is not None:
      raise ValueError('distortion coefficients require the Brown-Conrady mapping model id')
    ####
    object.__setattr__(self, 'focal_length_m', focal_length)
    object.__setattr__(self, 'aperture_area_m2', aperture_area)
    if self.angular_projection_model_id not in (
        None,
        FPA_PINHOLE_RECTILINEAR_PROJECTION_MODEL_ID,
    ):
      raise ValueError(
        'angular_projection_model_id must be None or '
        f'{FPA_PINHOLE_RECTILINEAR_PROJECTION_MODEL_ID!r}'
      )
    ####
    if self.point_spread_function is not None and not isinstance(
        self.point_spread_function,
        FpaPointSpreadFunction,
    ):
      raise ValueError('point_spread_function must be FpaPointSpreadFunction when supplied')
    ####
    object.__setattr__(self, 'pixel_pitch_m', pixel_pitch)
    object.__setattr__(self, 'principal_point_px', principal_point)
  ####

  @property
  def on_axis_pixel_ifov_rad(self) -> tuple[float, float] | None:
    """Return the pinhole on-axis pixel IFOV in the two sensor axes.

    This is the angular width subtended by one pixel centered on the
    principal point. It describes the declared focal length and pixel pitch;
    it does not generate or alter the explicit ray mapping. The result is
    available only when the pinhole projection model is explicitly declared.
    """

    if self.angular_projection_model_id is None:
      return None
    ####
    pitch_x, pitch_y = self.pixel_pitch_m
    return (
      2.0 * atan(pitch_x / (2.0 * self.focal_length_m)),
      2.0 * atan(pitch_y / (2.0 * self.focal_length_m)),
    )
  ####

  def field_of_view_rad(
    self,
    *,
    width_px: int,
    height_px: int,
  ) -> tuple[float, float] | None:
    """Return horizontal and vertical pinhole FOV over the sensor edges.

    Pixel centers use zero-based column/row coordinates, matching
    ``principal_point_px``. The sensor edges therefore lie half a pixel beyond
    the first and last pixel centers. Returned extents are camera-local and in
    radians.
    """

    if self.angular_projection_model_id is None:
      return None
    ####
    width = _positive_dimension(width_px, 'width_px')
    height = _positive_dimension(height_px, 'height_px')
    principal_x, principal_y = self.principal_point_px
    pitch_x, pitch_y = self.pixel_pitch_m
    horizontal = atan(
      ((width - 0.5 - principal_x) * pitch_x) / self.focal_length_m
    ) - atan(((-0.5 - principal_x) * pitch_x) / self.focal_length_m)
    vertical = atan(
      ((height - 0.5 - principal_y) * pitch_y) / self.focal_length_m
    ) - atan(((-0.5 - principal_y) * pitch_y) / self.focal_length_m)
    return horizontal, vertical
  ####
####


@dataclass(frozen=True, slots=True)
class FpaPointSpreadFunction:
  """Discrete achromatic PSF stencil applied before detector noise.

  ``kernel_weights[row, column]`` distributes a source pixel to the output
  pixel offset by ``(row - center_row, column - center_column)``. The kernel
  is normalized to unit sum. Outputs are invalid when any nonzero kernel
  support lies beyond the finite sensor or touches an unobserved/invalid input
  pixel; the kernel is never renormalized at an edge. This first model is
  achromatic and does not represent aberrations or wavelength-dependent blur.
  """

  model_id: str
  kernel_weights: FloatMatrix
  spectral_scope: Literal['achromatic'] = FPA_PSF_SPECTRAL_SCOPE_ACHROMATIC
  edge_policy: Literal['mask-incomplete-support'] = FPA_PSF_EDGE_POLICY_MASK_INCOMPLETE_SUPPORT

  def __post_init__(self) -> None:
    if not isinstance(self.model_id, str) or not self.model_id.strip():
      raise ValueError('model_id must be a nonempty string')
    ####
    if not self.kernel_weights or not self.kernel_weights[0]:
      raise ValueError('kernel_weights must be a nonempty rectangular matrix')
    ####
    width = len(self.kernel_weights[0])
    if len(self.kernel_weights) % 2 != 1 or width % 2 != 1:
      raise ValueError('PSF kernel dimensions must be odd to define a center sample')
    ####
    if any(len(row) != width for row in self.kernel_weights):
      raise ValueError('kernel_weights must be rectangular')
    ####
    if any(
        isinstance(value, bool)
        for row in self.kernel_weights
        for value in row
    ):
      raise ValueError('kernel_weights must contain numeric values, not booleans')
    ####
    kernel = tuple(tuple(float(value) for value in row) for row in self.kernel_weights)
    if any(not isfinite(value) or value < 0.0 for row in kernel for value in row):
      raise ValueError('kernel_weights must contain finite nonnegative values')
    ####
    if not isclose(fsum(value for row in kernel for value in row), 1.0, rel_tol=0.0, abs_tol=1.0e-12):
      raise ValueError('kernel_weights must sum to one within 1e-12')
    ####
    if self.spectral_scope != FPA_PSF_SPECTRAL_SCOPE_ACHROMATIC:
      raise ValueError('spectral_scope must be achromatic for this PSF operator')
    ####
    if self.edge_policy != FPA_PSF_EDGE_POLICY_MASK_INCOMPLETE_SUPPORT:
      raise ValueError('edge_policy must be mask-incomplete-support')
    ####
    object.__setattr__(self, 'model_id', self.model_id.strip())
    object.__setattr__(self, 'kernel_weights', kernel)
  ####

  @property
  def digest_sha256(self) -> str:
    """Digest the exact kernel and the scope/policy that define its use."""

    return canonical_digest({
      'model_id': self.model_id,
      'kernel_weights': self.kernel_weights,
      'spectral_scope': self.spectral_scope,
      'edge_policy': self.edge_policy,
    })
  ####
####


@dataclass(frozen=True, slots=True)
class FpaCameraPose:
  """Camera optical-center pose in a named world frame.

  The local camera axes used by the pinhole mapper are +x right, +y up, and
  +z forward. ``camera_to_world_xyzw`` rotates those local axes into
  ``frame_id``.
  """

  frame_id: str
  position_m: tuple[float, float, float]
  camera_to_world_xyzw: tuple[float, float, float, float]

  def __post_init__(self) -> None:
    if not isinstance(self.frame_id, str) or not self.frame_id:
      raise ValueError('camera pose frame_id must not be empty')
    ####
    raw_position = tuple(self.position_m)
    raw_rotation = tuple(self.camera_to_world_xyzw)
    if len(raw_position) != 3:
      raise ValueError('camera pose position_m must be a finite 3-vector')
    ####
    if len(raw_rotation) != 4:
      raise ValueError('camera pose rotation must be a finite quaternion')
    ####
    position = tuple(
      _finite_float(value, 'camera pose coordinates') for value in raw_position
    )
    rotation = tuple(
      _finite_float(value, 'camera pose coordinates') for value in raw_rotation
    )
    norm = sqrt(sum(value * value for value in rotation))
    if abs(norm - 1.0) > 1.0e-9:
      raise ValueError('camera pose rotation must be a unit quaternion')
    ####
    object.__setattr__(self, 'position_m', tuple(float(value) for value in position))
    object.__setattr__(
      self,
      'camera_to_world_xyzw',
      tuple(float(value) for value in rotation),
    )
  ####
####


@dataclass(frozen=True, slots=True)
class FpaPixelGeometry:
  """Mapping from requested rays to pixels and collection weights.

  ``ray_pixel_indices_row_col`` uses zero-based ``(row, column)`` indices.
  Each collection weight has units m² sr and represents the aperture-area
  times solid-angle quadrature weight assigned to that ray.
  """

  width_px: int
  height_px: int
  ray_pixel_indices_row_col: tuple[tuple[int, int], ...]
  ray_collection_weights_m2_sr: tuple[float, ...]
  camera_optics: FpaCameraOptics | None = None
  ray_request_digest_sha256: str | None = None

  def __post_init__(self) -> None:
    width = _positive_dimension(self.width_px, 'width_px')
    height = _positive_dimension(self.height_px, 'height_px')
    normalized_indices: list[tuple[int, int]] = []
    for index, pair in enumerate(self.ray_pixel_indices_row_col):
      if len(pair) != 2:
        raise ValueError(f'ray_pixel_indices_row_col[{index}] must contain two indices')
      ####
      row, column = pair
      if (
          isinstance(row, bool)
          or not isinstance(row, int)
          or isinstance(column, bool)
          or not isinstance(column, int)
      ):
        raise ValueError('ray pixel indices must contain integers')
      ####
      normalized_indices.append((row, column))
    ####
    indices: tuple[tuple[int, int], ...] = tuple(normalized_indices)
    if not indices:
      raise ValueError('ray_pixel_indices_row_col must not be empty')
    ####
    if any(
        row < 0 or row >= height or column < 0 or column >= width
        for row, column in indices
    ):
      raise ValueError('ray pixel indices must lie inside the declared image grid')
    ####
    weights = _finite_vector(
      self.ray_collection_weights_m2_sr,
      field_name='ray_collection_weights_m2_sr',
      minimum=0.0,
    )
    if any(isinstance(weight, bool) for weight in self.ray_collection_weights_m2_sr):
      raise ValueError('ray collection weights must not be booleans')
    ####
    if len(indices) != len(weights) or any(weight <= 0.0 for weight in weights):
      raise ValueError('each ray must have one strictly positive collection weight')
    ####
    if self.camera_optics is not None and not isinstance(self.camera_optics, FpaCameraOptics):
      raise ValueError('camera_optics must be FpaCameraOptics when supplied')
    ####
    request_digest = self.ray_request_digest_sha256
    if request_digest is not None and (
      len(request_digest) != 64
      or any(character not in '0123456789abcdef' for character in request_digest)
    ):
      raise ValueError('ray_request_digest_sha256 must be a lowercase SHA-256 digest')
    ####
    object.__setattr__(self, 'width_px', width)
    object.__setattr__(self, 'height_px', height)
    object.__setattr__(self, 'ray_pixel_indices_row_col', indices)
    object.__setattr__(self, 'ray_collection_weights_m2_sr', weights)
  ####

  @property
  def camera_optics_id(self) -> str | None:
    return None if self.camera_optics is None else self.camera_optics.camera_id
  ####

  @property
  def camera_mapping_model_id(self) -> str | None:
    return None if self.camera_optics is None else self.camera_optics.mapping_model_id
  ####

  @property
  def field_of_view_rad(self) -> tuple[float, float] | None:
    """Return the camera-local sensor FOV when camera geometry is declared."""

    if self.camera_optics is None:
      return None
    ####
    return self.camera_optics.field_of_view_rad(
      width_px=self.width_px,
      height_px=self.height_px,
    )
  ####

  @property
  def camera_calibration_digest_sha256(self) -> str | None:
    return (
      None
      if self.camera_optics is None
      else canonical_digest(self.camera_optics)
    )
  ####
####


def _rotate_camera_vector(
  quaternion_xyzw: tuple[float, float, float, float],
  vector: tuple[float, float, float],
) -> tuple[float, float, float]:
  x, y, z, w = quaternion_xyzw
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


def _build_fpa_ray_grid(
  *,
  camera_pose: FpaCameraPose,
  camera_optics: FpaCameraOptics,
  width_px: int,
  height_px: int,
  wavelengths_m: tuple[float, ...],
  ray_t_min_m: float,
  ray_t_max_m: float,
  ray_collection_weights_m2_sr: tuple[float, ...],
  quality_profile: str = 'standard',
  allow_partial_results: bool = False,
  output_mapping_model_id: str,
  accepted_input_mapping_model_ids: tuple[str, ...],
) -> tuple[SpectralRayTransferRequest, FpaPixelGeometry]:
  """Shared validated ray-grid builder for explicit camera mappings.

  Collection quadrature weights remain caller-supplied. The builder applies
  only the mapping named by the camera calibration and never infers
  vignetting or detector response.
  """

  if not isinstance(camera_pose, FpaCameraPose):
    raise TypeError('camera_pose must be FpaCameraPose')
  ####
  if not isinstance(camera_optics, FpaCameraOptics):
    raise TypeError('camera_optics must be FpaCameraOptics')
  ####
  width = _positive_dimension(width_px, 'width_px')
  height = _positive_dimension(height_px, 'height_px')
  if camera_optics.mapping_model_id not in accepted_input_mapping_model_ids:
    raise ValueError(
      'camera mapping model id is incompatible with this ray-grid builder'
    )
  ####
  ray_t_min = _finite_float(ray_t_min_m, 'ray interval values')
  ray_t_max = _finite_float(ray_t_max_m, 'ray interval values')
  if not (
    0.0 <= ray_t_min < ray_t_max
  ):
    raise ValueError('ray interval must satisfy finite 0 <= t_min < t_max')
  ####
  if not isinstance(quality_profile, str) or not quality_profile:
    raise ValueError('quality_profile must be a nonempty string')
  ####
  if not isinstance(allow_partial_results, bool):
    raise TypeError('allow_partial_results must be a bool')
  ####
  wavelength_axis = tuple(
    _finite_float(value, 'wavelengths_m') for value in wavelengths_m
  )
  if not wavelength_axis or any(value <= 0.0 for value in wavelength_axis):
    raise ValueError('wavelengths_m must contain finite positive values')
  ####
  if any(right <= left for left, right in zip(wavelength_axis, wavelength_axis[1:])):
    raise ValueError('wavelengths_m must be strictly increasing')
  ####

  origins: list[tuple[float, float, float]] = []
  directions: list[tuple[float, float, float]] = []
  pixel_indices: list[tuple[int, int]] = []
  for row in range(height):
    for column in range(width):
      image_x = (
        column + 0.5 - camera_optics.principal_point_px[0]
      ) * camera_optics.pixel_pitch_m[0]
      image_y = (
        camera_optics.principal_point_px[1] - row - 0.5
      ) * camera_optics.pixel_pitch_m[1]
      normalized_x = image_x / camera_optics.focal_length_m
      normalized_y = image_y / camera_optics.focal_length_m
      if camera_optics.distortion is not None:
        normalized_x, normalized_y = camera_optics.distortion.undistort_normalized(
          normalized_x,
          normalized_y,
        )
      ####
      local_ray: tuple[float, float, float] = (
        normalized_x,
        normalized_y,
        1.0,
      )
      local_norm = sqrt(sum(value * value for value in local_ray))
      local_direction: tuple[float, float, float] = (
        local_ray[0] / local_norm,
        local_ray[1] / local_norm,
        local_ray[2] / local_norm,
      )
      world_direction = _rotate_camera_vector(
        camera_pose.camera_to_world_xyzw,
        local_direction,
      )
      world_norm = sqrt(sum(value * value for value in world_direction))
      origins.append(camera_pose.position_m)
      directions.append((
        world_direction[0] / world_norm,
        world_direction[1] / world_norm,
        world_direction[2] / world_norm,
      ))
      pixel_indices.append((row, column))
    ####
  ####

  request = SpectralRayTransferRequest(
    ray_frame_id=camera_pose.frame_id,
    ray_origins_m=tuple(origins),
    ray_directions=tuple(directions),
    ray_t_min_m=(ray_t_min,) * len(origins),
    ray_t_max_m=(ray_t_max,) * len(origins),
    wavelengths_m=wavelength_axis,
    quality_profile=quality_profile,
    allow_partial_results=allow_partial_results,
  )
  mapped_optics = replace(
    camera_optics,
    mapping_model_id=output_mapping_model_id,
  )
  geometry = FpaPixelGeometry(
    width_px=width,
    height_px=height,
    ray_pixel_indices_row_col=tuple(pixel_indices),
    ray_collection_weights_m2_sr=ray_collection_weights_m2_sr,
    camera_optics=mapped_optics,
    ray_request_digest_sha256=canonical_digest(request),
  )
  return request, geometry
####


def build_pinhole_fpa_ray_grid(
  *,
  camera_pose: FpaCameraPose,
  camera_optics: FpaCameraOptics,
  width_px: int,
  height_px: int,
  wavelengths_m: tuple[float, ...],
  ray_t_min_m: float,
  ray_t_max_m: float,
  ray_collection_weights_m2_sr: tuple[float, ...],
  quality_profile: str = 'standard',
  allow_partial_results: bool = False,
) -> tuple[SpectralRayTransferRequest, FpaPixelGeometry]:
  """Build one ideal-pinhole center ray per detector pixel.

  Pixel centers are projected through focal length, pixel pitch, and principal
  point, then transformed by the explicit camera pose. Distortion, vignetting,
  etendue, and detector response are not inferred.
  """

  if not isinstance(camera_optics, FpaCameraOptics):
    raise TypeError('camera_optics must be FpaCameraOptics')
  ####
  if camera_optics.mapping_model_id not in (
    FPA_DECLARED_MAPPING_MODEL_ID,
    FPA_PINHOLE_MAPPING_MODEL_ID,
  ):
    raise ValueError(
      'ideal pinhole projection cannot use a different camera mapping model id'
    )
  ####
  if camera_optics.distortion is not None:
    raise ValueError('ideal pinhole projection cannot use lens distortion')
  ####
  return _build_fpa_ray_grid(
    camera_pose=camera_pose,
    camera_optics=camera_optics,
    width_px=width_px,
    height_px=height_px,
    wavelengths_m=wavelengths_m,
    ray_t_min_m=ray_t_min_m,
    ray_t_max_m=ray_t_max_m,
    ray_collection_weights_m2_sr=ray_collection_weights_m2_sr,
    quality_profile=quality_profile,
    allow_partial_results=allow_partial_results,
    output_mapping_model_id=FPA_PINHOLE_MAPPING_MODEL_ID,
    accepted_input_mapping_model_ids=(
      FPA_DECLARED_MAPPING_MODEL_ID,
      FPA_PINHOLE_MAPPING_MODEL_ID,
    ),
  )
####


def build_brown_conrady_fpa_ray_grid(
  *,
  camera_pose: FpaCameraPose,
  camera_optics: FpaCameraOptics,
  width_px: int,
  height_px: int,
  wavelengths_m: tuple[float, ...],
  ray_t_min_m: float,
  ray_t_max_m: float,
  ray_collection_weights_m2_sr: tuple[float, ...],
  quality_profile: str = 'standard',
  allow_partial_results: bool = False,
) -> tuple[SpectralRayTransferRequest, FpaPixelGeometry]:
  """Build pixel-center rays by inverting a calibrated Brown-Conrady lens map.

  The exact distortion coefficients remain attached to camera optics. Pixels
  outside the declared calibration domain fail closed. Collection weights,
  vignetting, and detector response remain explicit separate inputs.
  """

  if not isinstance(camera_optics, FpaCameraOptics):
    raise TypeError('camera_optics must be FpaCameraOptics')
  ####
  if camera_optics.mapping_model_id != FPA_BROWN_CONRADY_MAPPING_MODEL_ID:
    raise ValueError('Brown-Conrady ray mapping requires its explicit model id')
  ####
  if camera_optics.distortion is None:
    raise ValueError('Brown-Conrady ray mapping requires distortion coefficients')
  ####
  return _build_fpa_ray_grid(
    camera_pose=camera_pose,
    camera_optics=camera_optics,
    width_px=width_px,
    height_px=height_px,
    wavelengths_m=wavelengths_m,
    ray_t_min_m=ray_t_min_m,
    ray_t_max_m=ray_t_max_m,
    ray_collection_weights_m2_sr=ray_collection_weights_m2_sr,
    quality_profile=quality_profile,
    allow_partial_results=allow_partial_results,
    output_mapping_model_id=FPA_BROWN_CONRADY_MAPPING_MODEL_ID,
    accepted_input_mapping_model_ids=(FPA_BROWN_CONRADY_MAPPING_MODEL_ID,),
  )
####


@dataclass(frozen=True, slots=True)
class DetectorResponse:
  """Spectral detector response and explicit additive noise parameters.

  Quantum efficiency and optical throughput are dimensionless. The adapter
  converts radiance to expected electrons using ``QE * throughput * lambda /
  (h*c)`` and integrates over wavelength. A declared full-well capacity is
  applied to sampled charge; blooming and calibrated nonlinearity are not
  modeled by this response.
  """

  wavelengths_m: tuple[float, ...]
  quantum_efficiency: tuple[float, ...]
  optical_throughput: tuple[float, ...]
  dark_current_e_per_s: float = 0.0
  read_noise_std_e: float = 0.0
  response_id: str = 'detector-response-v1'
  full_well_capacity_e: int | None = None

  def __post_init__(self) -> None:
    wavelengths = _positive_axis(self.wavelengths_m, 'detector wavelengths_m')
    quantum_efficiency = _finite_vector(
      self.quantum_efficiency,
      field_name='quantum_efficiency',
      minimum=0.0,
      maximum=1.0,
    )
    optical_throughput = _finite_vector(
      self.optical_throughput,
      field_name='optical_throughput',
      minimum=0.0,
      maximum=1.0,
    )
    if len(wavelengths) != len(quantum_efficiency) or len(wavelengths) != len(optical_throughput):
      raise ValueError('detector response arrays must have matching lengths')
    ####
    if not self.response_id:
      raise ValueError('response_id must not be empty')
    ####
    dark_current = _finite_float(self.dark_current_e_per_s, 'dark_current_e_per_s')
    read_noise = _finite_float(self.read_noise_std_e, 'read_noise_std_e')
    if dark_current < 0.0:
      raise ValueError('dark_current_e_per_s must be finite and nonnegative')
    ####
    if read_noise < 0.0:
      raise ValueError('read_noise_std_e must be finite and nonnegative')
    ####
    full_well_capacity = self.full_well_capacity_e
    if full_well_capacity is not None and (
      isinstance(full_well_capacity, bool)
      or not isinstance(full_well_capacity, int)
      or full_well_capacity <= 0
    ):
      raise ValueError('full_well_capacity_e must be a positive integer or None')
    ####
    object.__setattr__(self, 'wavelengths_m', wavelengths)
    object.__setattr__(self, 'quantum_efficiency', quantum_efficiency)
    object.__setattr__(self, 'optical_throughput', optical_throughput)
    object.__setattr__(self, 'dark_current_e_per_s', dark_current)
    object.__setattr__(self, 'read_noise_std_e', read_noise)
    object.__setattr__(self, 'full_well_capacity_e', full_well_capacity)
  ####

  @property
  def electron_response_per_joule(self) -> tuple[float, ...]:
    """Return the wavelength-dependent expected electrons per joule."""

    return tuple(
      quantum_efficiency * throughput * wavelength_m
      / (PLANCK_CONSTANT_J_S * SPEED_OF_LIGHT_M_PER_S)
      for wavelength_m, quantum_efficiency, throughput in zip(
        self.wavelengths_m,
        self.quantum_efficiency,
        self.optical_throughput,
        strict=True,
      )
    )
  ####
####


@dataclass(frozen=True, slots=True)
class FpaRaySourceBinding:
  """Identity of the exact ray result, or composite exposure, behind an image."""

  capability_id: str
  snapshot_id: str
  frame_id: str
  content_sha256: str

  def __post_init__(self) -> None:
    for name in ('capability_id', 'snapshot_id', 'frame_id'):
      value = getattr(self, name)
      if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be a nonempty string')
      ####
    ####
    digest = self.content_sha256
    if (
        not isinstance(digest, str)
        or len(digest) != 64
        or any(character not in '0123456789abcdef' for character in digest)
    ):
      raise ValueError('content_sha256 must be a lowercase SHA-256 digest')
    ####
  ####
####


@dataclass(frozen=True, slots=True)
class FpaPixelImage:
  """Expected pre-clipping charge image from the downstream detector operator.

  ``full_well_capacity_e`` configures clipping of sampled charge in
  :func:`realize_fpa_detector_noise`; the expected matrix remains the incident
  photo-plus-dark Poisson mean used to generate that sample.
  """

  width_px: int
  height_px: int
  wavelengths_m: tuple[float, ...]
  exposure_s: float
  expected_electrons: FloatMatrix
  dark_electrons: FloatMatrix
  noise_variance_e2: FloatMatrix
  validity_mask: tuple[tuple[bool, ...], ...]
  source_semantics: str
  detector_response_id: str
  full_well_capacity_e: int | None = None
  camera_optics_id: str | None = None
  camera_mapping_model_id: str | None = None
  camera_calibration_digest_sha256: str | None = None
  ray_request_digest_sha256: str | None = None
  ray_result_digest_sha256: str | None = None
  point_spread_operator_id: Literal['op.sensor.fpa-point-spread'] | None = None
  point_spread_function_id: str | None = None
  point_spread_function_sha256: str | None = None
  operator_id: str = FPA_PIXEL_DETECTOR_OPERATOR_ID
  atmospheric_path_operator_id: str | None = None
  atmospheric_path_layer_digest: str | None = None
  atmospheric_path_layer_ids: tuple[str, ...] = ()
  source_binding: FpaRaySourceBinding | None = None
  operator_input_sha256: str | None = None
  pixel_geometry_sha256: str | None = None
  measurement_operator_sha256: str | None = None

  def __post_init__(self) -> None:
    width = _positive_dimension(self.width_px, 'width_px')
    height = _positive_dimension(self.height_px, 'height_px')
    wavelengths = _positive_axis(self.wavelengths_m, 'wavelengths_m')
    exposure = _finite_float(self.exposure_s, 'exposure_s')
    if exposure <= 0.0:
      raise ValueError('exposure_s must be finite and positive')
    ####
    expected = _matrix(
      self.expected_electrons,
      row_count=height,
      column_count=width,
      field_name='expected_electrons',
      minimum=0.0,
    )
    dark = _matrix(
      self.dark_electrons,
      row_count=height,
      column_count=width,
      field_name='dark_electrons',
      minimum=0.0,
    )
    variance = _matrix(
      self.noise_variance_e2,
      row_count=height,
      column_count=width,
      field_name='noise_variance_e2',
      minimum=0.0,
    )
    validity = _bool_matrix(
      self.validity_mask,
      row_count=height,
      column_count=width,
      field_name='validity_mask',
    )
    if any(
      dark[row][column] > expected[row][column]
      for row in range(height) for column in range(width) if validity[row][column]
    ):
      raise ValueError('dark_electrons cannot exceed expected_electrons for valid pixels')
    ####
    if not isinstance(self.source_semantics, str) or not self.source_semantics:
      raise ValueError('source_semantics must be a nonempty string')
    ####
    if not isinstance(self.detector_response_id, str) or not self.detector_response_id:
      raise ValueError('detector_response_id must be a nonempty string')
    ####
    full_well_capacity = self.full_well_capacity_e
    if full_well_capacity is not None and (
      isinstance(full_well_capacity, bool)
      or not isinstance(full_well_capacity, int)
      or full_well_capacity <= 0
    ):
      raise ValueError('full_well_capacity_e must be a positive integer or None')
    ####
    request_digest = self.ray_request_digest_sha256
    if request_digest is not None and (
      len(request_digest) != 64
      or any(character not in '0123456789abcdef' for character in request_digest)
    ):
      raise ValueError('ray_request_digest_sha256 must be a lowercase SHA-256 digest')
    ####
    calibration_digest = self.camera_calibration_digest_sha256
    if calibration_digest is not None and (
      not isinstance(calibration_digest, str)
      or len(calibration_digest) != 64
      or any(character not in '0123456789abcdef' for character in calibration_digest)
    ):
      raise ValueError('camera_calibration_digest_sha256 must be a lowercase SHA-256 digest')
    ####
    if calibration_digest is not None and (
      self.camera_optics_id is None or self.camera_mapping_model_id is None
    ):
      raise ValueError('camera calibration digest requires camera and mapping identities')
    ####
    result_digest = self.ray_result_digest_sha256
    if result_digest is not None and (
      not isinstance(result_digest, str)
      or len(result_digest) != 64
      or any(character not in '0123456789abcdef' for character in result_digest)
    ):
      raise ValueError('ray_result_digest_sha256 must be a lowercase SHA-256 digest')
    ####
    if not isinstance(self.operator_id, str) or self.operator_id != FPA_PIXEL_DETECTOR_OPERATOR_ID:
      raise ValueError(f'operator_id must be {FPA_PIXEL_DETECTOR_OPERATOR_ID!r}')
    ####
    if self.source_binding is not None and not isinstance(
        self.source_binding,
        FpaRaySourceBinding,
    ):
      raise TypeError('source_binding must be an FpaRaySourceBinding or None')
    ####
    operator_input_sha256 = _optional_identity(
      self.operator_input_sha256,
      'operator_input_sha256',
    )
    if operator_input_sha256 is not None and (
        len(operator_input_sha256) != 64
        or any(character not in '0123456789abcdef' for character in operator_input_sha256)
    ):
      raise ValueError('operator_input_sha256 must be a lowercase SHA-256 digest')
    ####
    pixel_geometry_sha256 = _optional_identity(
      self.pixel_geometry_sha256,
      'pixel_geometry_sha256',
    )
    if pixel_geometry_sha256 is not None and (
        len(pixel_geometry_sha256) != 64
        or any(character not in '0123456789abcdef' for character in pixel_geometry_sha256)
    ):
      raise ValueError('pixel_geometry_sha256 must be a lowercase SHA-256 digest')
    ####
    measurement_operator_sha256 = _optional_identity(
      self.measurement_operator_sha256,
      'measurement_operator_sha256',
    )
    if measurement_operator_sha256 is not None and (
        len(measurement_operator_sha256) != 64
        or any(character not in '0123456789abcdef' for character in measurement_operator_sha256)
    ):
      raise ValueError('measurement_operator_sha256 must be a lowercase SHA-256 digest')
    ####
    atmospheric_path_operator_id = _optional_identity(
      self.atmospheric_path_operator_id,
      'atmospheric_path_operator_id',
    )
    atmospheric_path_layer_digest = _optional_identity(
      self.atmospheric_path_layer_digest,
      'atmospheric_path_layer_digest',
    )
    atmospheric_path_layer_ids = tuple(self.atmospheric_path_layer_ids)
    if any(not isinstance(layer_id, str) or not layer_id for layer_id in atmospheric_path_layer_ids):
      raise ValueError('atmospheric_path_layer_ids must contain nonempty strings')
    ####
    if atmospheric_path_operator_id is not None:
      if atmospheric_path_operator_id != ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID:
        raise ValueError(
          f'atmospheric_path_operator_id must be {ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID!r}'
        )
      ####
      if atmospheric_path_layer_digest is None:
        raise ValueError('atmospheric_path_layer_digest is required with an atmospheric path operator')
      ####
    elif atmospheric_path_layer_digest is not None or atmospheric_path_layer_ids:
      raise ValueError('atmospheric path lineage requires its operator identity')
    ####
    point_spread_operator_id = _optional_identity(
      self.point_spread_operator_id,
      'point_spread_operator_id',
    )
    point_spread_function_id = _optional_identity(
      self.point_spread_function_id,
      'point_spread_function_id',
    )
    point_spread_function_sha256 = _optional_identity(
      self.point_spread_function_sha256,
      'point_spread_function_sha256',
    )
    if any(value is not None for value in (
        point_spread_operator_id,
        point_spread_function_id,
        point_spread_function_sha256,
    )):
      if point_spread_operator_id != FPA_POINT_SPREAD_OPERATOR_ID:
        raise ValueError('point-spread metadata requires the FPA point-spread operator')
      ####
      if point_spread_function_id is None or point_spread_function_sha256 is None:
        raise ValueError('point-spread metadata requires a model identity and digest')
      ####
      if (
          len(point_spread_function_sha256) != 64
          or any(character not in '0123456789abcdef' for character in point_spread_function_sha256)
      ):
        raise ValueError('point_spread_function_sha256 must be a lowercase SHA-256 digest')
      ####
    ####
    object.__setattr__(self, 'width_px', width)
    object.__setattr__(self, 'height_px', height)
    object.__setattr__(self, 'wavelengths_m', wavelengths)
    object.__setattr__(self, 'exposure_s', exposure)
    object.__setattr__(self, 'expected_electrons', expected)
    object.__setattr__(self, 'dark_electrons', dark)
    object.__setattr__(self, 'noise_variance_e2', variance)
    object.__setattr__(self, 'validity_mask', validity)
    object.__setattr__(self, 'full_well_capacity_e', full_well_capacity)
    object.__setattr__(self, 'camera_optics_id', _optional_identity(self.camera_optics_id, 'camera_optics_id'))
    object.__setattr__(self, 'camera_mapping_model_id', _optional_identity(self.camera_mapping_model_id, 'camera_mapping_model_id'))
    object.__setattr__(self, 'camera_calibration_digest_sha256', calibration_digest)
    object.__setattr__(self, 'point_spread_operator_id', point_spread_operator_id)
    object.__setattr__(self, 'point_spread_function_id', point_spread_function_id)
    object.__setattr__(self, 'point_spread_function_sha256', point_spread_function_sha256)
    object.__setattr__(self, 'operator_input_sha256', operator_input_sha256)
    object.__setattr__(self, 'pixel_geometry_sha256', pixel_geometry_sha256)
    object.__setattr__(self, 'measurement_operator_sha256', measurement_operator_sha256)
    object.__setattr__(self, 'atmospheric_path_operator_id', atmospheric_path_operator_id)
    object.__setattr__(self, 'atmospheric_path_layer_digest', atmospheric_path_layer_digest)
    object.__setattr__(self, 'atmospheric_path_layer_ids', atmospheric_path_layer_ids)
  ####

  @property
  def content_sha256(self) -> str:
    """Return a canonical digest of the complete expected pixel image."""

    return canonical_digest(self)
  ####
####


@dataclass(frozen=True, slots=True)
class FpaDigitizationPolicy:
  """Deterministic expected-electron-to-counts policy.

  The policy describes an ADC transfer function only.  It does not sample
  shot/read noise, estimate detection probability, or turn an expected image
  into a measured image.
  """

  electrons_per_count: float
  offset_counts: float = 0.0
  bit_depth: int = 16
  rounding_mode: str = 'nearest_even'
  saturation_mode: str = 'clip'
  invalid_count: int = 0
  policy_id: str = 'fpa-digitization-v1'

  def __post_init__(self) -> None:
    electrons_per_count = _finite_float(self.electrons_per_count, 'electrons_per_count')
    offset_counts = _finite_float(self.offset_counts, 'offset_counts')
    if electrons_per_count <= 0.0:
      raise ValueError('electrons_per_count must be finite and positive')
    ####
    if isinstance(self.bit_depth, bool) or not isinstance(self.bit_depth, int) or not 1 <= self.bit_depth <= 32:
      raise ValueError('bit_depth must be an integer from 1 through 32')
    ####
    if self.rounding_mode != 'nearest_even':
      raise ValueError('only nearest_even rounding_mode is supported')
    ####
    if self.saturation_mode != 'clip':
      raise ValueError('only clip saturation_mode is supported')
    ####
    if isinstance(self.invalid_count, bool) or not isinstance(self.invalid_count, int):
      raise ValueError('invalid_count must be an integer')
    ####
    if not 0 <= self.invalid_count <= self.full_scale_counts:
      raise ValueError('invalid_count must lie inside the ADC count range')
    ####
    if not self.policy_id:
      raise ValueError('policy_id must not be empty')
    ####
    object.__setattr__(self, 'electrons_per_count', electrons_per_count)
    object.__setattr__(self, 'offset_counts', offset_counts)
  ####

  @property
  def full_scale_counts(self) -> int:
    return (1 << self.bit_depth) - 1
  ####
####


@dataclass(frozen=True, slots=True)
class FpaDigitizedExpectation:
  """Deterministic ADC counts derived from an expected-electron image."""

  width_px: int
  height_px: int
  counts: tuple[tuple[int, ...], ...]
  validity_mask: BoolMatrix
  saturated_mask: BoolMatrix
  source_operator_id: str
  digitization_policy_id: str
  source_image_sha256: str
  digitization_policy_sha256: str | None = None
  camera_optics_id: str | None = None
  camera_mapping_model_id: str | None = None
  camera_calibration_digest_sha256: str | None = None
  operator_id: str = FPA_DIGITIZATION_OPERATOR_ID

  def __post_init__(self) -> None:
    width = _positive_dimension(self.width_px, 'width_px')
    height = _positive_dimension(self.height_px, 'height_px')
    counts = tuple(tuple(value for value in row) for row in self.counts)
    if len(counts) != height or any(len(row) != width for row in counts):
      raise ValueError(f'counts must have shape ({height}, {width})')
    ####
    if any(
        isinstance(value, bool) or not isinstance(value, int) or value < 0
        for row in counts for value in row
    ):
      raise ValueError('counts must contain nonnegative integers')
    ####
    validity = _bool_matrix(
      self.validity_mask,
      row_count=height,
      column_count=width,
      field_name='validity_mask',
    )
    saturation = _bool_matrix(
      self.saturated_mask,
      row_count=height,
      column_count=width,
      field_name='saturated_mask',
    )
    if not isinstance(self.source_operator_id, str) or not self.source_operator_id:
      raise ValueError('source_operator_id must be a nonempty string')
    ####
    if not isinstance(self.digitization_policy_id, str) or not self.digitization_policy_id:
      raise ValueError('digitization_policy_id must be a nonempty string')
    ####
    if not isinstance(self.source_image_sha256, str) or (
      len(self.source_image_sha256) != 64
      or any(character not in '0123456789abcdef' for character in self.source_image_sha256)
    ):
      raise ValueError('source_image_sha256 must be a lowercase SHA-256 digest')
    ####
    policy_sha256 = _optional_identity(
      self.digitization_policy_sha256,
      'digitization_policy_sha256',
    )
    if policy_sha256 is not None and (
        len(policy_sha256) != 64
        or any(character not in '0123456789abcdef' for character in policy_sha256)
    ):
      raise ValueError('digitization_policy_sha256 must be a lowercase SHA-256 digest')
    ####
    if not isinstance(self.operator_id, str) or self.operator_id != FPA_DIGITIZATION_OPERATOR_ID:
      raise ValueError(f'operator_id must be {FPA_DIGITIZATION_OPERATOR_ID!r}')
    ####
    calibration_digest = self.camera_calibration_digest_sha256
    if calibration_digest is not None and (
      not isinstance(calibration_digest, str)
      or len(calibration_digest) != 64
      or any(character not in '0123456789abcdef' for character in calibration_digest)
    ):
      raise ValueError('camera_calibration_digest_sha256 must be a lowercase SHA-256 digest')
    ####
    if calibration_digest is not None and (
      self.camera_optics_id is None or self.camera_mapping_model_id is None
    ):
      raise ValueError('camera calibration digest requires camera and mapping identities')
    ####
    object.__setattr__(self, 'width_px', width)
    object.__setattr__(self, 'height_px', height)
    object.__setattr__(self, 'counts', counts)
    object.__setattr__(self, 'validity_mask', validity)
    object.__setattr__(self, 'saturated_mask', saturation)
    object.__setattr__(self, 'digitization_policy_sha256', policy_sha256)
    object.__setattr__(self, 'camera_optics_id', _optional_identity(self.camera_optics_id, 'camera_optics_id'))
    object.__setattr__(self, 'camera_mapping_model_id', _optional_identity(self.camera_mapping_model_id, 'camera_mapping_model_id'))
    object.__setattr__(self, 'camera_calibration_digest_sha256', calibration_digest)
  ####
####


@dataclass(frozen=True, slots=True)
class FpaNoiseRealization:
  """One seeded synthetic detector-noise sample in electron units.

  Photo and dark electrons are sampled together as a Poisson variable whose
  mean is ``FpaPixelImage.expected_electrons``. If a full-well capacity is
  declared, stored charge is clipped at that capacity before additive read
  noise is applied. The remaining declared variance is sampled as independent
  zero-mean Gaussian noise. Blooming, nonlinearity, and a measured detector's
  noise law remain outside this operator.

  The sample stores its exact values and NumPy/PCG64 identity. Replaying a seed
  is only guaranteed under the same NumPy build and environment; the stored
  sample digest remains the durable record.
  """

  width_px: int
  height_px: int
  photo_and_dark_electrons: IntMatrix
  additive_noise_electrons: FloatMatrix
  measured_electrons: FloatMatrix
  validity_mask: BoolMatrix
  source_image_sha256: str
  detector_response_id: str
  seed: int
  numpy_version: str
  stored_electrons: FloatMatrix | None = None
  saturated_mask: BoolMatrix | None = None
  full_well_capacity_e: int | None = None
  rng_id: str = 'numpy.random.PCG64'
  camera_optics_id: str | None = None
  camera_mapping_model_id: str | None = None
  camera_calibration_digest_sha256: str | None = None
  operator_id: str = FPA_NOISE_REALIZATION_OPERATOR_ID

  def __post_init__(self) -> None:
    width = _positive_dimension(self.width_px, 'width_px')
    height = _positive_dimension(self.height_px, 'height_px')
    raw_charge = tuple(tuple(value for value in row) for row in self.photo_and_dark_electrons)
    if len(raw_charge) != height or any(len(row) != width for row in raw_charge):
      raise ValueError(f'photo_and_dark_electrons must have shape ({height}, {width})')
    ####
    if any(
        isinstance(value, bool) or not isinstance(value, int) or value < 0
        for row in raw_charge for value in row
    ):
      raise ValueError('photo_and_dark_electrons must contain nonnegative integers')
    ####
    full_well_capacity = self.full_well_capacity_e
    if full_well_capacity is not None and (
      isinstance(full_well_capacity, bool)
      or not isinstance(full_well_capacity, int)
      or full_well_capacity <= 0
    ):
      raise ValueError('full_well_capacity_e must be a positive integer or None')
    ####
    expected_stored = tuple(
      tuple(
        float(value if full_well_capacity is None else min(value, full_well_capacity))
        for value in row
      )
      for row in raw_charge
    )
    stored = expected_stored if self.stored_electrons is None else _matrix(
      self.stored_electrons,
      row_count=height,
      column_count=width,
      field_name='stored_electrons',
      minimum=0.0,
    )
    if stored != expected_stored:
      raise ValueError('stored_electrons must equal sampled charge clipped at full well')
    ####
    expected_saturated = tuple(
      tuple(
        full_well_capacity is not None and value >= full_well_capacity
        for value in row
      )
      for row in raw_charge
    )
    saturation = expected_saturated if self.saturated_mask is None else _bool_matrix(
      self.saturated_mask,
      row_count=height,
      column_count=width,
      field_name='saturated_mask',
    )
    if saturation != expected_saturated:
      raise ValueError('saturated_mask must identify samples at or above full well')
    ####
    additive = _matrix(
      self.additive_noise_electrons,
      row_count=height,
      column_count=width,
      field_name='additive_noise_electrons',
    )
    measured = _matrix(
      self.measured_electrons,
      row_count=height,
      column_count=width,
      field_name='measured_electrons',
    )
    validity = _bool_matrix(
      self.validity_mask,
      row_count=height,
      column_count=width,
      field_name='validity_mask',
    )
    if any(
        measured[row][column] != stored[row][column] + additive[row][column]
        for row in range(height) for column in range(width)
    ):
      raise ValueError('measured_electrons must equal stored charge plus additive noise')
    ####
    if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
      raise ValueError('seed must be a nonnegative integer')
    ####
    if not isinstance(self.numpy_version, str) or not self.numpy_version:
      raise ValueError('numpy_version must be a nonempty string')
    ####
    if self.rng_id != 'numpy.random.PCG64':
      raise ValueError("rng_id must be 'numpy.random.PCG64'")
    ####
    if not isinstance(self.detector_response_id, str) or not self.detector_response_id:
      raise ValueError('detector_response_id must be a nonempty string')
    ####
    if not isinstance(self.operator_id, str) or self.operator_id != FPA_NOISE_REALIZATION_OPERATOR_ID:
      raise ValueError(f'operator_id must be {FPA_NOISE_REALIZATION_OPERATOR_ID!r}')
    ####
    source_digest = self.source_image_sha256
    if not isinstance(source_digest, str) or (
      len(source_digest) != 64
      or any(character not in '0123456789abcdef' for character in source_digest)
    ):
      raise ValueError('source_image_sha256 must be a lowercase SHA-256 digest')
    ####
    calibration_digest = self.camera_calibration_digest_sha256
    if calibration_digest is not None and (
      not isinstance(calibration_digest, str)
      or len(calibration_digest) != 64
      or any(character not in '0123456789abcdef' for character in calibration_digest)
    ):
      raise ValueError('camera_calibration_digest_sha256 must be a lowercase SHA-256 digest')
    ####
    if calibration_digest is not None and (
      self.camera_optics_id is None or self.camera_mapping_model_id is None
    ):
      raise ValueError('camera calibration digest requires camera and mapping identities')
    ####
    if any(
        not validity[row][column]
        and (
          raw_charge[row][column] != 0
          or stored[row][column] != 0.0
          or additive[row][column] != 0.0
          or measured[row][column] != 0.0
          or saturation[row][column]
        )
        for row in range(height) for column in range(width)
    ):
      raise ValueError('invalid pixels must have zero sampled and measured values')
    ####
    object.__setattr__(self, 'width_px', width)
    object.__setattr__(self, 'height_px', height)
    object.__setattr__(self, 'photo_and_dark_electrons', raw_charge)
    object.__setattr__(self, 'stored_electrons', stored)
    object.__setattr__(self, 'saturated_mask', saturation)
    object.__setattr__(self, 'full_well_capacity_e', full_well_capacity)
    object.__setattr__(self, 'additive_noise_electrons', additive)
    object.__setattr__(self, 'measured_electrons', measured)
    object.__setattr__(self, 'validity_mask', validity)
    object.__setattr__(self, 'camera_optics_id', _optional_identity(self.camera_optics_id, 'camera_optics_id'))
    object.__setattr__(self, 'camera_mapping_model_id', _optional_identity(self.camera_mapping_model_id, 'camera_mapping_model_id'))
    object.__setattr__(self, 'camera_calibration_digest_sha256', calibration_digest)
  ####

  @property
  def content_sha256(self) -> str:
    """Return the canonical digest of the exact sampled realization."""

    return canonical_digest(self)
  ####
####


@dataclass(frozen=True, slots=True)
class FpaDigitizedSample:
  """ADC sample with distinct detector full-well and ADC rail masks."""

  width_px: int
  height_px: int
  bit_depth: int
  invalid_count: int
  counts: IntMatrix
  validity_mask: BoolMatrix
  saturated_mask: BoolMatrix
  source_realization_sha256: str
  digitization_policy_id: str
  digitization_policy_sha256: str
  detector_saturated_mask: BoolMatrix | None = None
  camera_optics_id: str | None = None
  camera_mapping_model_id: str | None = None
  camera_calibration_digest_sha256: str | None = None
  operator_id: str = FPA_SAMPLE_DIGITIZATION_OPERATOR_ID

  def __post_init__(self) -> None:
    width = _positive_dimension(self.width_px, 'width_px')
    height = _positive_dimension(self.height_px, 'height_px')
    if isinstance(self.bit_depth, bool) or not isinstance(self.bit_depth, int) or not 1 <= self.bit_depth <= 32:
      raise ValueError('bit_depth must be an integer from 1 through 32')
    ####
    full_scale = (1 << self.bit_depth) - 1
    if (
      isinstance(self.invalid_count, bool)
      or not isinstance(self.invalid_count, int)
      or not 0 <= self.invalid_count <= full_scale
    ):
      raise ValueError('invalid_count must lie inside the ADC count range')
    ####
    counts = tuple(tuple(value for value in row) for row in self.counts)
    if len(counts) != height or any(len(row) != width for row in counts):
      raise ValueError(f'counts must have shape ({height}, {width})')
    ####
    if any(
        isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= full_scale
        for row in counts for value in row
    ):
      raise ValueError('counts must be integers inside the ADC range')
    ####
    validity = _bool_matrix(
      self.validity_mask,
      row_count=height,
      column_count=width,
      field_name='validity_mask',
    )
    saturated = _bool_matrix(
      self.saturated_mask,
      row_count=height,
      column_count=width,
      field_name='saturated_mask',
    )
    detector_saturated = (
      tuple(tuple(False for _ in range(width)) for _ in range(height))
      if self.detector_saturated_mask is None
      else _bool_matrix(
        self.detector_saturated_mask,
        row_count=height,
        column_count=width,
        field_name='detector_saturated_mask',
      )
    )
    if any(
        is_saturated and (not valid or count not in (0, full_scale))
        for count_row, valid_row, saturated_row in zip(counts, validity, saturated, strict=True)
        for count, valid, is_saturated in zip(count_row, valid_row, saturated_row, strict=True)
    ):
      raise ValueError('a saturated pixel must be valid and lie at an ADC rail')
    ####
    if any(
      is_saturated and not valid
      for saturation_row, validity_row in zip(
        detector_saturated,
        validity,
        strict=True,
      )
      for is_saturated, valid in zip(saturation_row, validity_row, strict=True)
    ):
      raise ValueError('an invalid pixel cannot be detector-saturated')
    ####
    if any(
        not valid and count != self.invalid_count
        for count_row, valid_row in zip(counts, validity, strict=True)
        for count, valid in zip(count_row, valid_row, strict=True)
    ):
      raise ValueError('invalid pixels must equal invalid_count')
    ####
    if not isinstance(self.source_realization_sha256, str) or (
      len(self.source_realization_sha256) != 64
      or any(character not in '0123456789abcdef' for character in self.source_realization_sha256)
    ):
      raise ValueError('source_realization_sha256 must be a lowercase SHA-256 digest')
    ####
    if not isinstance(self.digitization_policy_sha256, str) or (
      len(self.digitization_policy_sha256) != 64
      or any(character not in '0123456789abcdef' for character in self.digitization_policy_sha256)
    ):
      raise ValueError('digitization_policy_sha256 must be a lowercase SHA-256 digest')
    ####
    calibration_digest = self.camera_calibration_digest_sha256
    if calibration_digest is not None and (
      not isinstance(calibration_digest, str)
      or len(calibration_digest) != 64
      or any(character not in '0123456789abcdef' for character in calibration_digest)
    ):
      raise ValueError('camera_calibration_digest_sha256 must be a lowercase SHA-256 digest')
    ####
    if not isinstance(self.digitization_policy_id, str) or not self.digitization_policy_id:
      raise ValueError('digitization_policy_id must be a nonempty string')
    ####
    if self.operator_id != FPA_SAMPLE_DIGITIZATION_OPERATOR_ID:
      raise ValueError(f'operator_id must be {FPA_SAMPLE_DIGITIZATION_OPERATOR_ID!r}')
    ####
    if self.camera_calibration_digest_sha256 is not None and (
      self.camera_optics_id is None or self.camera_mapping_model_id is None
    ):
      raise ValueError('camera calibration digest requires camera and mapping identities')
    ####
    object.__setattr__(self, 'width_px', width)
    object.__setattr__(self, 'height_px', height)
    object.__setattr__(self, 'invalid_count', self.invalid_count)
    object.__setattr__(self, 'counts', counts)
    object.__setattr__(self, 'validity_mask', validity)
    object.__setattr__(self, 'saturated_mask', saturated)
    object.__setattr__(self, 'detector_saturated_mask', detector_saturated)
    object.__setattr__(self, 'camera_optics_id', _optional_identity(self.camera_optics_id, 'camera_optics_id'))
    object.__setattr__(self, 'camera_mapping_model_id', _optional_identity(self.camera_mapping_model_id, 'camera_mapping_model_id'))
    object.__setattr__(self, 'camera_calibration_digest_sha256', calibration_digest)
  ####

  @property
  def content_sha256(self) -> str:
    """Return the canonical digest of the exact digitized sample."""

    return canonical_digest(self)
  ####
####


def _trapezoid_integral(axis: tuple[float, ...], values: tuple[float, ...]) -> float:
  return fsum(
    0.5 * (left + right) * (right_axis - left_axis)
    for left_axis, right_axis, left, right in zip(
      axis[:-1], axis[1:], values[:-1], values[1:], strict=True,
    )
  )
####


def integrate_ray_transfer_to_fpa(
    wavelengths_m: tuple[float, ...] | list[float],
    source_spectral_radiance: tuple[tuple[float, ...], ...] | list[tuple[float, ...]] | list[list[float]],
    *,
    geometry: FpaPixelGeometry,
    detector: DetectorResponse,
    exposure_s: float,
    validity_mask: tuple[tuple[bool, ...], ...] | list[tuple[bool, ...]] | list[list[bool]] | None = None,
    background_transmittance: tuple[tuple[float, ...], ...] | list[tuple[float, ...]] | list[list[float]] | None = None,
    background_spectral_radiance: tuple[tuple[float, ...], ...] | list[tuple[float, ...]] | list[list[float]] | None = None,
) -> FpaPixelImage:
  """Integrate a ray-transfer source field into expected pixel electrons.

  Background composition is opt-in and requires both a background spectral
  radiance matrix and the ray-transfer transmittance matrix.  Pixels receiving
  any invalid contributing ray are marked invalid and their numeric outputs
  are zeroed, preventing partial batches from becoming apparently valid image
  evidence.
  """

  exposure = _finite_float(exposure_s, 'exposure_s')
  if exposure <= 0.0:
    raise ValueError('exposure_s must be finite and positive')
  ####
  source_axis = _positive_axis(wavelengths_m, 'wavelengths_m')
  source_matrix = _matrix(
    source_spectral_radiance,
    row_count=len(geometry.ray_pixel_indices_row_col),
    column_count=len(source_axis),
    field_name='source_spectral_radiance',
    minimum=0.0,
  )
  ray_count = len(source_matrix)
  background_included = (background_transmittance is not None) or (background_spectral_radiance is not None)
  if background_included and (background_transmittance is None or background_spectral_radiance is None):
    raise ValueError('background_transmittance and background_spectral_radiance must be supplied together')
  ####
  background_matrix: FloatMatrix | None = None
  transmittance_matrix: FloatMatrix | None = None
  if background_included:
    background_matrix = _matrix(
      background_spectral_radiance or (),
      row_count=ray_count,
      column_count=len(source_axis),
      field_name='background_spectral_radiance',
      minimum=0.0,
    )
    transmittance_matrix = _matrix(
      background_transmittance or (),
      row_count=ray_count,
      column_count=len(source_axis),
      field_name='background_transmittance',
      minimum=0.0,
      maximum=1.0,
    )
  ####
  if source_axis[0] < detector.wavelengths_m[0] or source_axis[-1] > detector.wavelengths_m[-1]:
    raise ValueError('detector response does not cover the requested wavelength domain')
  ####
  # Preserve breakpoints from both piecewise-linear spectra within the
  # requested source band. Detector features may fall between source nodes.
  integration_axis = tuple(sorted(set(source_axis).union(
    wavelength for wavelength in detector.wavelengths_m
    if source_axis[0] < wavelength < source_axis[-1]
  )))
  sampled_source = sample_spectral_rows(
    source_axis, source_matrix, integration_axis, validity_mask=validity_mask,
  )
  mask = sampled_source.validity_mask
  sampled_background = (
    None if background_matrix is None else
    sample_spectral_rows(source_axis, background_matrix, integration_axis)
  )
  sampled_transmission = (
    None if transmittance_matrix is None else
    sample_spectral_rows(source_axis, transmittance_matrix, integration_axis)
  )
  response_sample = sample_spectral_rows(
    detector.wavelengths_m,
    (detector.electron_response_per_joule,),
    integration_axis,
  )
  if not all(response_sample.validity_mask[0]):
    raise ValueError('detector response does not cover the requested wavelength domain')
  ####
  signal_by_pixel = [
    [0.0 for _ in range(geometry.width_px)]
    for _ in range(geometry.height_px)
  ]
  pixel_validity = [
    [True for _ in range(geometry.width_px)]
    for _ in range(geometry.height_px)
  ]
  pixel_has_rays = [
    [False for _ in range(geometry.width_px)]
    for _ in range(geometry.height_px)
  ]
  for ray_index, ((row, column), weight) in enumerate(zip(
      geometry.ray_pixel_indices_row_col,
      geometry.ray_collection_weights_m2_sr,
      strict=True,
  )):
    pixel_has_rays[row][column] = True
    row_valid = all(mask[ray_index])
    pixel_validity[row][column] = pixel_validity[row][column] and row_valid
    if not row_valid:
      continue
    ####
    effective_radiance = list(sampled_source.values[ray_index])
    if background_included:
      assert sampled_background is not None
      assert sampled_transmission is not None
      effective_radiance = [
        source + background * transmission
        for source, background, transmission in zip(
          effective_radiance, sampled_background.values[ray_index],
          sampled_transmission.values[ray_index], strict=True,
        )
      ]
    ####
    spectral_electrons = tuple(
      radiance * weight * response
      for radiance, response in zip(
        effective_radiance,
        response_sample.values[0],
        strict=True,
      )
    )
    signal_by_pixel[row][column] += exposure * _trapezoid_integral(integration_axis, spectral_electrons)
  ####
  point_spread_function = (
    None
    if geometry.camera_optics is None
    else geometry.camera_optics.point_spread_function
  )
  if point_spread_function is not None:
    source_signal = signal_by_pixel
    blurred_signal = [
      [0.0 for _ in range(geometry.width_px)]
      for _ in range(geometry.height_px)
    ]
    blurred_validity = [
      [False for _ in range(geometry.width_px)]
      for _ in range(geometry.height_px)
    ]
    center_row = len(point_spread_function.kernel_weights) // 2
    center_column = len(point_spread_function.kernel_weights[0]) // 2
    for output_row in range(geometry.height_px):
      for output_column in range(geometry.width_px):
        output_is_valid = True
        output_signal = 0.0
        for kernel_row, kernel_values in enumerate(point_spread_function.kernel_weights):
          for kernel_column, kernel_weight in enumerate(kernel_values):
            if kernel_weight == 0.0:
              continue
            ####
            source_row = output_row - (kernel_row - center_row)
            source_column = output_column - (kernel_column - center_column)
            if (
                source_row < 0
                or source_row >= geometry.height_px
                or source_column < 0
                or source_column >= geometry.width_px
            ):
              output_is_valid = False
              break
            ####
            if (
                not pixel_has_rays[source_row][source_column]
                or not pixel_validity[source_row][source_column]
            ):
              output_is_valid = False
              break
            ####
            output_signal += kernel_weight * source_signal[source_row][source_column]
          ####
          if not output_is_valid:
            break
          ####
        ####
        if output_is_valid:
          blurred_signal[output_row][output_column] = output_signal
          blurred_validity[output_row][output_column] = True
        ####
      ####
    ####
    signal_by_pixel = blurred_signal
    pixel_validity = blurred_validity
    pixel_has_rays = [
      [True for _ in range(geometry.width_px)]
      for _ in range(geometry.height_px)
    ]
  ####
  expected_rows: list[tuple[float, ...]] = []
  dark_rows: list[tuple[float, ...]] = []
  variance_rows: list[tuple[float, ...]] = []
  validity_rows: list[tuple[bool, ...]] = []
  for row in range(geometry.height_px):
    expected_row: list[float] = []
    dark_row: list[float] = []
    variance_row: list[float] = []
    validity_row: list[bool] = []
    for column in range(geometry.width_px):
      valid = pixel_has_rays[row][column] and pixel_validity[row][column]
      dark = detector.dark_current_e_per_s * exposure if valid else 0.0
      expected = signal_by_pixel[row][column] + dark if valid else 0.0
      expected_row.append(expected)
      dark_row.append(dark)
      variance_row.append(expected + detector.read_noise_std_e**2 if valid else 0.0)
      validity_row.append(valid)
    ####
    expected_rows.append(tuple(expected_row))
    dark_rows.append(tuple(dark_row))
    variance_rows.append(tuple(variance_row))
    validity_rows.append(tuple(validity_row))
  ####
  operator_input = {
    'operator_id': FPA_PIXEL_DETECTOR_OPERATOR_ID,
    'wavelengths_m': source_axis,
    'source_spectral_radiance': source_matrix,
    'geometry': geometry,
    'detector': detector,
    'exposure_s': float(exposure_s),
    'validity_mask': mask,
    'background_transmittance': transmittance_matrix,
    'background_spectral_radiance': background_matrix,
  }
  if point_spread_function is not None:
    operator_input['point_spread_operator_id'] = FPA_POINT_SPREAD_OPERATOR_ID
  ####
  return FpaPixelImage(
    width_px=geometry.width_px,
    height_px=geometry.height_px,
    wavelengths_m=source_axis,
    exposure_s=exposure,
    expected_electrons=tuple(expected_rows),
    dark_electrons=tuple(dark_rows),
    noise_variance_e2=tuple(variance_rows),
    validity_mask=tuple(validity_rows),
    source_semantics=(
      'source-plus-transmitted-background'
      if background_included else 'source-only'
    ),
    detector_response_id=detector.response_id,
    full_well_capacity_e=detector.full_well_capacity_e,
    camera_optics_id=geometry.camera_optics_id,
    camera_mapping_model_id=geometry.camera_mapping_model_id,
    camera_calibration_digest_sha256=(
      geometry.camera_calibration_digest_sha256
    ),
    point_spread_operator_id=(
      None if point_spread_function is None else FPA_POINT_SPREAD_OPERATOR_ID
    ),
    point_spread_function_id=(
      None if point_spread_function is None else point_spread_function.model_id
    ),
    point_spread_function_sha256=(
      None if point_spread_function is None else point_spread_function.digest_sha256
    ),
    pixel_geometry_sha256=canonical_digest(geometry),
    measurement_operator_sha256=fpa_measurement_operator_digest(
      pixel_operator_id=FPA_PIXEL_DETECTOR_OPERATOR_ID,
      temporal_operator_id=None,
      pixel_geometry_sha256=canonical_digest(geometry),
      wavelengths_m=source_axis,
      exposure_s=float(exposure_s),
      detector_response=detector,
    ),
    operator_input_sha256=canonical_digest(operator_input),
  )
####


def integrate_spectral_ray_result_to_fpa(
  request: SpectralRayTransferRequest,
    result: SpectralRayTransferResult,
    *,
    geometry: FpaPixelGeometry,
    detector: DetectorResponse,
    exposure_s: float,
    background_spectral_radiance: tuple[tuple[float, ...], ...]
    | list[tuple[float, ...]]
    | list[list[float]]
    | None = None,
    atmospheric_path_layers: Sequence[AtmosphericPathLayer] | None = None,
) -> FpaPixelImage:
  """Adapt a lifecycle ray-transfer result into the deterministic FPA operator.

  The exact ray request is required because the ray-transfer result carries
  matrix data but not the wavelength or ray-geometry axes. The pixel mapping
  must declare the digest of that same request, binding its ray ordering to
  the provider output.
  When ``background_spectral_radiance`` is supplied, the result's explicit
  ``background_transmittance`` matrix is used to compose
  ``L_source + L_background * tau``.  When ``atmospheric_path_layers`` is
  supplied, that caller-owned homogeneous path is applied between the source
  and detector; its transmittance also attenuates the optional background
  contribution.  Neither option infers an atmosphere or a detector model.
  """

  if not isinstance(request, SpectralRayTransferRequest):
    raise TypeError('request must be SpectralRayTransferRequest')
  ####
  if not isinstance(result, SpectralRayTransferResult):
    raise TypeError('result must be SpectralRayTransferResult')
  ####
  if not isinstance(request, SpectralRayTransferRequest):
    raise TypeError('request must be SpectralRayTransferRequest')
  ####
  request_digest = canonical_digest(request)
  if result.metadata.request_digest_sha256 != request_digest:
    raise ValueError('ray-transfer result request digest does not match the exact request')
  ####
  if request.ray_frame_id != result.metadata.output_frame_id:
    raise ValueError('ray request frame must match the ray-transfer result output frame')
  ####
  ray_count = len(request.ray_origins_m)
  wavelength_count = len(request.wavelengths_m)
  if len(result.source_spectral_radiance) != ray_count or any(
    len(row) != wavelength_count for row in result.source_spectral_radiance
  ):
    raise ValueError('ray-transfer result shape must match the exact request axes')
  ####
  validate_ray_intervals_for_request(request, result)
  if len(geometry.ray_pixel_indices_row_col) != ray_count:
    raise ValueError('FPA pixel mapping must contain one entry for each requested ray')
  ####
  if geometry.ray_request_digest_sha256 != request_digest:
    raise ValueError('FPA pixel mapping must bind to the exact ray-transfer request')
  ####
  if result.metadata.applicability.status is ApplicabilityStatus.OUTSIDE:
    raise ValueError(
      'an outside-applicability ray-transfer result cannot feed the FPA operator'
    )
  ####
  source_spectral_radiance = result.source_spectral_radiance
  validity_mask = result.validity_mask
  effective_background_transmittance = None
  path_applied = atmospheric_path_layers is not None
  selected_path_layers = None if atmospheric_path_layers is None else tuple(atmospheric_path_layers)
  if path_applied:
    transferred = apply_atmospheric_path_layers(
      request.wavelengths_m,
      source_spectral_radiance,
      selected_path_layers or (),
      validity_mask=validity_mask,
    )
    source_spectral_radiance = transferred.values
    validity_mask = transferred.validity_mask
    if background_spectral_radiance is not None:
      path_transfer = compose_atmospheric_path_layers(
        request.wavelengths_m,
        selected_path_layers or (),
      )
      effective_background_transmittance = tuple(
        tuple(
          plume_transmission * path_transmission
          for plume_transmission, path_transmission in zip(
            plume_row,
            path_transfer.transmittance,
            strict=True,
          )
        )
        for plume_row in result.background_transmittance
      )
    ####
  elif background_spectral_radiance is not None:
    effective_background_transmittance = result.background_transmittance
  ####
  image = integrate_ray_transfer_to_fpa(
    request.wavelengths_m,
    source_spectral_radiance,
    geometry=geometry,
    detector=detector,
    exposure_s=exposure_s,
    validity_mask=validity_mask,
    background_transmittance=effective_background_transmittance,
    background_spectral_radiance=background_spectral_radiance,
  )
  result_digest = canonical_digest(result)
  source_binding = FpaRaySourceBinding(
    capability_id=result.metadata.capability.wire_id,
    snapshot_id=result.metadata.snapshot.snapshot_id,
    frame_id=result.metadata.output_frame_id,
    content_sha256=canonical_digest(result),
  )
  operator_input_sha256 = canonical_digest({
    'operator_id': FPA_PIXEL_DETECTOR_OPERATOR_ID,
    'pixel_operator_input_sha256': image.operator_input_sha256,
    'ray_request': request,
    'ray_result_sha256': canonical_digest(result),
    'atmospheric_path_layers': selected_path_layers,
  })
  if not path_applied:
    return replace(
      image,
      source_binding=source_binding,
      operator_input_sha256=operator_input_sha256,
      ray_request_digest_sha256=request_digest,
      ray_result_digest_sha256=result_digest,
    )
  ####
  semantics = (
    'source-after-explicit-atmospheric-path-plus-transmitted-background'
    if background_spectral_radiance is not None
    else 'source-after-explicit-atmospheric-path'
  )
  assert selected_path_layers is not None
  return replace(
    image,
    ray_request_digest_sha256=request_digest,
    ray_result_digest_sha256=result_digest,
    source_semantics=semantics,
    atmospheric_path_operator_id=ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID,
    atmospheric_path_layer_digest=canonical_digest(selected_path_layers),
    atmospheric_path_layer_ids=tuple(layer.layer_id for layer in selected_path_layers),
    source_binding=source_binding,
    operator_input_sha256=operator_input_sha256,
  )
####


def integrate_fpa_exposure_samples(
  sample_times_s: Sequence[float],
  instantaneous_images: Sequence[FpaPixelImage],
  *,
  detector: DetectorResponse,
) -> FpaPixelImage:
  """Integrate one-second FPA images over an explicitly sampled exposure.

  Each input image represents the source and detector rate at one exact time,
  evaluated with a one-second exposure. The returned expected electrons and
  dark electrons use composite trapezoidal integration over ``sample_times_s``.
  A pixel is valid only when it is valid at every supplied time. Shot variance
  uses integrated expected electrons, while read-noise variance is added once
  for the complete exposure.
  """

  if not isinstance(detector, DetectorResponse):
    raise TypeError('detector must be a DetectorResponse')
  ####
  try:
    raw_times = tuple(sample_times_s)
  except TypeError as error:
    raise TypeError('sample_times_s must be an iterable of numeric values') from error
  ####
  if any(isinstance(value, bool) for value in raw_times):
    raise TypeError('sample_times_s must not contain boolean values')
  ####
  try:
    times = tuple(float(value) for value in raw_times)
  except (TypeError, ValueError) as error:
    raise TypeError('sample_times_s must contain numeric values') from error
  ####
  if len(times) < 2:
    raise ValueError('at least two time samples are required for an exposure')
  ####
  if any(not isfinite(value) for value in times):
    raise ValueError('sample_times_s must contain finite values')
  ####
  if any(right <= left for left, right in zip(times, times[1:])):
    raise ValueError('sample_times_s must be strictly increasing')
  ####
  try:
    images = tuple(instantaneous_images)
  except TypeError as error:
    raise TypeError(
      'instantaneous_images must be an iterable of FpaPixelImage values'
    ) from error
  ####
  if len(images) != len(times):
    raise ValueError('one instantaneous image is required for every time sample')
  ####
  if any(not isinstance(image, FpaPixelImage) for image in images):
    raise TypeError('instantaneous_images must contain FpaPixelImage values')
  ####
  reference = images[0]
  if any(image.exposure_s != 1.0 for image in images):
    raise ValueError('each instantaneous image must use exposure_s=1.0')
  ####
  if any(
      image.width_px != reference.width_px
      or image.height_px != reference.height_px
      or image.wavelengths_m != reference.wavelengths_m
      or image.detector_response_id != detector.response_id
      or image.camera_optics_id != reference.camera_optics_id
      or image.camera_mapping_model_id != reference.camera_mapping_model_id
      or image.point_spread_operator_id != reference.point_spread_operator_id
      or image.point_spread_function_id != reference.point_spread_function_id
      or image.point_spread_function_sha256 != reference.point_spread_function_sha256
      or image.pixel_geometry_sha256 != reference.pixel_geometry_sha256
      for image in images
  ):
    raise ValueError(
      'instantaneous images must share one pixel grid, wavelength axis, camera, and detector'
    )
  ####
  for image in images:
    if (image.pixel_geometry_sha256 is None) != (
        image.measurement_operator_sha256 is None
    ):
      raise ValueError(
        'instantaneous images must carry both geometry and measurement-operator digests'
      )
    ####
    if image.pixel_geometry_sha256 is not None:
      expected_sample_operator_digest = fpa_measurement_operator_digest(
        pixel_operator_id=FPA_PIXEL_DETECTOR_OPERATOR_ID,
        temporal_operator_id=None,
        pixel_geometry_sha256=image.pixel_geometry_sha256,
        wavelengths_m=image.wavelengths_m,
        exposure_s=1.0,
        detector_response=detector,
      )
      if image.measurement_operator_sha256 != expected_sample_operator_digest:
        raise ValueError(
          'instantaneous measurement-operator digest must match the exposure detector inputs'
        )
      ####
    ####
  ####

  duration_s = times[-1] - times[0]
  quadrature_weights_s = [0.0] * len(times)
  for index, (left, right) in enumerate(zip(times, times[1:])):
    half_interval_s = 0.5 * (right - left)
    quadrature_weights_s[index] += half_interval_s
    quadrature_weights_s[index + 1] += half_interval_s
  ####
  expected_rows: list[tuple[float, ...]] = []
  dark_rows: list[tuple[float, ...]] = []
  variance_rows: list[tuple[float, ...]] = []
  validity_rows: list[tuple[bool, ...]] = []
  for row in range(reference.height_px):
    expected_row: list[float] = []
    dark_row: list[float] = []
    variance_row: list[float] = []
    validity_row: list[bool] = []
    for column in range(reference.width_px):
      valid = all(image.validity_mask[row][column] for image in images)
      expected = (
        fsum(
          weight * image.expected_electrons[row][column]
          for weight, image in zip(quadrature_weights_s, images, strict=True)
        )
        if valid
        else 0.0
      )
      dark = (
        fsum(
          weight * image.dark_electrons[row][column]
          for weight, image in zip(quadrature_weights_s, images, strict=True)
        )
        if valid
        else 0.0
      )
      expected_row.append(expected)
      dark_row.append(dark)
      variance_row.append(
        expected + detector.read_noise_std_e**2 if valid else 0.0
      )
      validity_row.append(valid)
    ####
    expected_rows.append(tuple(expected_row))
    dark_rows.append(tuple(dark_row))
    variance_rows.append(tuple(variance_row))
    validity_rows.append(tuple(validity_row))
  ####
  semantics = ','.join(sorted({image.source_semantics for image in images}))
  path_samples = tuple(
    (
      time_s,
      image.atmospheric_path_layer_digest,
      image.atmospheric_path_layer_ids,
    )
    for time_s, image in zip(times, images, strict=True)
  )
  path_applied = any(
    image.atmospheric_path_operator_id is not None for image in images
  )
  path_digest = canonical_digest(path_samples) if path_applied else None
  path_layer_ids = tuple(dict.fromkeys(
    layer_id
    for image in images
    for layer_id in image.atmospheric_path_layer_ids
  ))
  return FpaPixelImage(
    width_px=reference.width_px,
    height_px=reference.height_px,
    wavelengths_m=reference.wavelengths_m,
    exposure_s=duration_s,
    expected_electrons=tuple(expected_rows),
    dark_electrons=tuple(dark_rows),
    noise_variance_e2=tuple(variance_rows),
    validity_mask=tuple(validity_rows),
    source_semantics=f'mission-time-integrated:{semantics}',
    detector_response_id=detector.response_id,
    camera_optics_id=reference.camera_optics_id,
    camera_mapping_model_id=reference.camera_mapping_model_id,
    point_spread_operator_id=reference.point_spread_operator_id,
    point_spread_function_id=reference.point_spread_function_id,
    point_spread_function_sha256=reference.point_spread_function_sha256,
    pixel_geometry_sha256=reference.pixel_geometry_sha256,
    measurement_operator_sha256=(
      None
      if reference.pixel_geometry_sha256 is None
      else fpa_measurement_operator_digest(
        pixel_operator_id=FPA_PIXEL_DETECTOR_OPERATOR_ID,
        temporal_operator_id=FPA_TEMPORAL_EXPOSURE_OPERATOR_ID,
        pixel_geometry_sha256=reference.pixel_geometry_sha256,
        wavelengths_m=reference.wavelengths_m,
        exposure_s=duration_s,
        detector_response=detector,
        source_times_s=times,
      )
    ),
    atmospheric_path_operator_id=(
      ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID if path_applied else None
    ),
    atmospheric_path_layer_digest=path_digest,
    atmospheric_path_layer_ids=path_layer_ids,
    operator_input_sha256=canonical_digest({
      'operator_id': FPA_TEMPORAL_EXPOSURE_OPERATOR_ID,
      'sample_times_s': times,
      'detector': detector,
      'instantaneous_images': images,
    }),
  )
####


def digitize_expected_electrons(
    image: FpaPixelImage,
    *,
    policy: FpaDigitizationPolicy,
) -> FpaDigitizedExpectation:
  """Apply an explicit deterministic ADC policy to expected electrons.

  Valid pixels are converted as ``round(electrons / scale + offset)`` using
  the declared nearest-even rule and then clipped to the declared ADC range.
  Invalid pixels receive ``policy.invalid_count`` and remain invalid.  The
  result is an expected digitized image, not a random detector realization.
  """

  if not isinstance(image, FpaPixelImage):
    raise TypeError('image must be FpaPixelImage')
  ####
  if not isinstance(policy, FpaDigitizationPolicy):
    raise TypeError('policy must be FpaDigitizationPolicy')
  ####
  expected = _matrix(
    image.expected_electrons,
    row_count=image.height_px,
    column_count=image.width_px,
    field_name='expected_electrons',
    minimum=0.0,
  )
  if len(image.validity_mask) != image.height_px or any(
      len(row) != image.width_px for row in image.validity_mask
  ):
    raise ValueError('validity_mask must match the declared image shape')
  ####
  counts_rows: list[tuple[int, ...]] = []
  saturation_rows: list[tuple[bool, ...]] = []
  for row_index in range(image.height_px):
    count_row: list[int] = []
    saturation_row: list[bool] = []
    for column_index in range(image.width_px):
      if not image.validity_mask[row_index][column_index]:
        count_row.append(policy.invalid_count)
        saturation_row.append(False)
        continue
      ####
      unbounded_count = round(
        expected[row_index][column_index] / policy.electrons_per_count
        + policy.offset_counts,
      )
      saturated = (
        unbounded_count < 0
        or unbounded_count > policy.full_scale_counts
      )
      count_row.append(min(max(unbounded_count, 0), policy.full_scale_counts))
      saturation_row.append(saturated)
    ####
    counts_rows.append(tuple(count_row))
    saturation_rows.append(tuple(saturation_row))
  ####
  return FpaDigitizedExpectation(
    width_px=image.width_px,
    height_px=image.height_px,
    counts=tuple(counts_rows),
    validity_mask=image.validity_mask,
    saturated_mask=tuple(saturation_rows),
    source_operator_id=image.operator_id,
    digitization_policy_id=policy.policy_id,
    source_image_sha256=image.content_sha256,
    digitization_policy_sha256=canonical_digest(policy),
    camera_optics_id=image.camera_optics_id,
    camera_mapping_model_id=image.camera_mapping_model_id,
    camera_calibration_digest_sha256=image.camera_calibration_digest_sha256,
  )
####


def realize_fpa_detector_noise(
  image: FpaPixelImage,
  *,
  seed: int,
) -> FpaNoiseRealization:
  """Sample Poisson charge and additive Gaussian noise from an expected image.

  The Poisson mean is the expected photo-plus-dark electron count. Sampled
  charge is clipped at the image's declared full-well capacity before any
  additional variance in ``image.noise_variance_e2`` is treated as independent
  zero-mean Gaussian noise. Use an explicit seed; this function never draws
  implicit entropy or changes the pre-clipping expected image. Blooming and
  detector nonlinearity are outside this operator.
  """

  if not isinstance(image, FpaPixelImage):
    raise TypeError('image must be FpaPixelImage')
  ####
  if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
    raise ValueError('seed must be a nonnegative integer')
  ####
  expected = _matrix(
    image.expected_electrons,
    row_count=image.height_px,
    column_count=image.width_px,
    field_name='expected_electrons',
    minimum=0.0,
  )
  variance = _matrix(
    image.noise_variance_e2,
    row_count=image.height_px,
    column_count=image.width_px,
    field_name='noise_variance_e2',
    minimum=0.0,
  )
  validity = _bool_matrix(
    image.validity_mask,
    row_count=image.height_px,
    column_count=image.width_px,
    field_name='validity_mask',
  )
  means: list[float] = []
  additive_std: list[float] = []
  for row in range(image.height_px):
    for column in range(image.width_px):
      if not validity[row][column]:
        continue
      ####
      mean = expected[row][column]
      residual_variance = variance[row][column] - mean
      tolerance = 1.0e-12 * max(1.0, variance[row][column], mean)
      if residual_variance < -tolerance:
        raise ValueError(
          'noise_variance_e2 must be at least expected_electrons for '
          'Poisson-plus-Gaussian sampling'
        )
      ####
      means.append(mean)
      additive_std.append(sqrt(max(0.0, residual_variance)))
    ####
  ####
  generator = np.random.Generator(np.random.PCG64(seed))
  try:
    charge_samples = generator.poisson(lam=np.asarray(means, dtype=np.float64))
  except ValueError as error:
    raise ValueError(
      'expected electron count exceeds the supported Poisson sampler range'
    ) from error
  ####
  additive_samples = generator.normal(
    loc=0.0,
    scale=np.asarray(additive_std, dtype=np.float64),
    size=len(means),
  )
  charge_iter = iter(int(value) for value in charge_samples)
  additive_iter = iter(float(value) for value in additive_samples)
  charge_rows: list[tuple[int, ...]] = []
  stored_rows: list[tuple[float, ...]] = []
  saturation_rows: list[tuple[bool, ...]] = []
  additive_rows: list[tuple[float, ...]] = []
  measured_rows: list[tuple[float, ...]] = []
  for row in range(image.height_px):
    charge_row: list[int] = []
    stored_row: list[float] = []
    saturation_row: list[bool] = []
    additive_row: list[float] = []
    measured_row: list[float] = []
    for column in range(image.width_px):
      if validity[row][column]:
        charge = next(charge_iter)
        additive = next(additive_iter)
      else:
        charge = 0
        additive = 0.0
      ####
      capacity = image.full_well_capacity_e
      stored = float(charge if capacity is None else min(charge, capacity))
      saturated = capacity is not None and charge >= capacity
      charge_row.append(charge)
      stored_row.append(stored)
      saturation_row.append(saturated)
      additive_row.append(additive)
      measured_row.append(stored + additive)
    ####
    charge_rows.append(tuple(charge_row))
    stored_rows.append(tuple(stored_row))
    saturation_rows.append(tuple(saturation_row))
    additive_rows.append(tuple(additive_row))
    measured_rows.append(tuple(measured_row))
  ####
  return FpaNoiseRealization(
    width_px=image.width_px,
    height_px=image.height_px,
    photo_and_dark_electrons=tuple(charge_rows),
    stored_electrons=tuple(stored_rows),
    saturated_mask=tuple(saturation_rows),
    full_well_capacity_e=image.full_well_capacity_e,
    additive_noise_electrons=tuple(additive_rows),
    measured_electrons=tuple(measured_rows),
    validity_mask=validity,
    source_image_sha256=image.content_sha256,
    detector_response_id=image.detector_response_id,
    seed=seed,
    numpy_version=np.__version__,
    camera_optics_id=image.camera_optics_id,
    camera_mapping_model_id=image.camera_mapping_model_id,
    camera_calibration_digest_sha256=image.camera_calibration_digest_sha256,
  )
####


def digitize_fpa_noise_realization(
  realization: FpaNoiseRealization,
  *,
  policy: FpaDigitizationPolicy,
) -> FpaDigitizedSample:
  """Apply the explicit ADC scale, offset, rounding, and clipping to a sample."""

  if not isinstance(realization, FpaNoiseRealization):
    raise TypeError('realization must be FpaNoiseRealization')
  ####
  if not isinstance(policy, FpaDigitizationPolicy):
    raise TypeError('policy must be FpaDigitizationPolicy')
  ####
  full_scale = policy.full_scale_counts
  count_rows: list[tuple[int, ...]] = []
  saturation_rows: list[tuple[bool, ...]] = []
  for row, valid_row in zip(realization.measured_electrons, realization.validity_mask, strict=True):
    count_row: list[int] = []
    saturation_row: list[bool] = []
    for measured, valid in zip(row, valid_row, strict=True):
      if not valid:
        count_row.append(policy.invalid_count)
        saturation_row.append(False)
        continue
      ####
      unbounded_count = round(measured / policy.electrons_per_count + policy.offset_counts)
      count_row.append(min(max(unbounded_count, 0), full_scale))
      saturation_row.append(unbounded_count < 0 or unbounded_count > full_scale)
    ####
    count_rows.append(tuple(count_row))
    saturation_rows.append(tuple(saturation_row))
  ####
  return FpaDigitizedSample(
    width_px=realization.width_px,
    height_px=realization.height_px,
    bit_depth=policy.bit_depth,
    invalid_count=policy.invalid_count,
    counts=tuple(count_rows),
    validity_mask=realization.validity_mask,
    saturated_mask=tuple(saturation_rows),
    detector_saturated_mask=realization.saturated_mask,
    source_realization_sha256=realization.content_sha256,
    digitization_policy_id=policy.policy_id,
    digitization_policy_sha256=canonical_digest(policy),
    camera_optics_id=realization.camera_optics_id,
    camera_mapping_model_id=realization.camera_mapping_model_id,
    camera_calibration_digest_sha256=realization.camera_calibration_digest_sha256,
  )
####


__all__ = (
  'FPA_BROWN_CONRADY_MAPPING_MODEL_ID',
  'FPA_DIGITIZATION_OPERATOR_ID',
  'FPA_NOISE_REALIZATION_OPERATOR_ID',
  'FPA_POINT_SPREAD_OPERATOR_ID',
  'FPA_PSF_EDGE_POLICY_MASK_INCOMPLETE_SUPPORT',
  'FPA_PSF_SPECTRAL_SCOPE_ACHROMATIC',
  'DetectorResponse',
  'FpaBrownConradyDistortion',
  'FPA_PIXEL_DETECTOR_OPERATOR_ID',
  'FPA_SAMPLE_DIGITIZATION_OPERATOR_ID',
  'FpaCameraOptics',
  'build_brown_conrady_fpa_ray_grid',
  'FPA_TEMPORAL_EXPOSURE_OPERATOR_ID',
  'FpaPointSpreadFunction',
  'FpaDigitizationPolicy',
  'FpaDigitizedExpectation',
  'FpaDigitizedSample',
  'FpaNoiseRealization',
  'FpaPixelGeometry',
  'FpaPixelImage',
  'FpaRaySourceBinding',
  'digitize_expected_electrons',
  'digitize_fpa_noise_realization',
  'integrate_fpa_exposure_samples',
  'integrate_ray_transfer_to_fpa',
  'integrate_spectral_ray_result_to_fpa',
  'realize_fpa_detector_noise',
)
