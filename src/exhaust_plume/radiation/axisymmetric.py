"""Chord transfer through a radially tabulated axisymmetric plume section.

The radial source value is spectral radiance produced per unit path length.
Each annular shell is homogeneous, while shell intersections are computed
from the exact circular chord geometry. This is a two-dimensional
cross-section operator; it does not model axial variation or infer source
terms from a flow solution.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, expm1, fsum, isfinite, log1p, sqrt
from numbers import Real
from typing import Sequence

__all__ = (
  'AXISYMMETRIC_RADIAL_CHORD_OPERATOR_ID',
  'ZONE_EMISSIVITY_TO_ABSORPTION_OPERATOR_ID',
  'AxisymmetricChordRadianceResult',
  'AxisymmetricRadialRadianceProfile',
  'ZoneEmissivityAbsorptionResult',
  'absorption_coefficients_from_zone_emissivity',
  'integrate_axisymmetric_radial_radiance',
)

AXISYMMETRIC_RADIAL_CHORD_OPERATOR_ID = (
  'op.radiation.axisymmetric-radial-chord-v1'
)
ZONE_EMISSIVITY_TO_ABSORPTION_OPERATOR_ID = (
  'op.radiation.zone-emissivity-to-absorption-v1'
)

FloatMatrix = tuple[tuple[float, ...], ...]
BoolMatrix = tuple[tuple[bool, ...], ...]


def _finite_float(name: str, value: object) -> float:
  if isinstance(value, bool) or not isinstance(value, Real):
    raise TypeError(f'{name} values must be real numbers')
  ####
  normalized = float(value)
  if not isfinite(normalized):
    raise ValueError(f'{name} values must be finite')
  ####
  return normalized
####


def _positive_axis(name: str, values: Sequence[float]) -> tuple[float, ...]:
  axis = tuple(_finite_float(name, value) for value in values)
  if not axis or any(value <= 0.0 for value in axis):
    raise ValueError(f'{name} must be non-empty and positive')
  ####
  if any(right <= left for left, right in zip(axis, axis[1:])):
    raise ValueError(f'{name} must be strictly increasing')
  ####
  return axis
####


def _nonnegative_matrix(
    name: str,
    values: Sequence[Sequence[float]],
    *,
    rows: int,
    columns: int,
) -> FloatMatrix:
  try:
    matrix = tuple(
      tuple(_finite_float(name, value) for value in row)
      for row in values
    )
  except TypeError as error:
    raise TypeError(f'{name} must be a rectangular numeric matrix') from error
  ####
  if len(matrix) != rows or any(len(row) != columns for row in matrix):
    raise ValueError(f'{name} shape must be ({rows}, {columns})')
  ####
  if any(value < 0.0 for row in matrix for value in row):
    raise ValueError(f'{name} values must be nonnegative')
  ####
  return matrix
####


def absorption_coefficients_from_zone_emissivity(
    zone_widths_m: Sequence[float],
    spectral_emissivity: Sequence[Sequence[float]],
    *,
    validity_mask: BoolMatrix | None = None,
) -> ZoneEmissivityAbsorptionResult:
  """Convert finite-zone emissivity to absorption coefficients in ``m^-1``.

  For a homogeneous zone of width ``a``, ``epsilon = 1 - exp(-alpha * a)``;
  the inverse uses ``-log1p(-epsilon) / a`` for numerical stability. Fully
  opaque zones (emissivity exactly one) have unbounded absorption and are
  rejected instead of being silently clipped.
  """

  widths = tuple(_finite_float('zone_widths_m', value) for value in zone_widths_m)
  if not widths or any(width <= 0.0 for width in widths):
    raise ValueError('zone_widths_m must be non-empty and positive')
  ####
  try:
    emissivity = tuple(
      tuple(_finite_float('spectral_emissivity', value) for value in row)
      for row in spectral_emissivity
    )
  except TypeError as error:
    raise TypeError('spectral_emissivity must be a rectangular numeric matrix') from error
  ####
  if (
    len(emissivity) != len(widths)
    or not emissivity
    or not emissivity[0]
    or any(len(row) != len(emissivity[0]) for row in emissivity)
  ):
    raise ValueError('spectral_emissivity must have one non-empty row per zone width')
  ####
  if validity_mask is None:
    mask = tuple((True,) * len(emissivity[0]) for _ in widths)
  else:
    mask = tuple(tuple(row) for row in validity_mask)
    if len(mask) != len(widths) or any(
      len(row) != len(emissivity[0]) for row in mask
    ):
      raise ValueError('validity_mask must match the zone/wavelength matrix shape')
    ####
    if any(not isinstance(value, bool) for row in mask for value in row):
      raise TypeError('validity_mask must contain booleans')
    ####
  ####
  if any(
    not (0.0 <= value < 1.0)
    for row, row_mask in zip(emissivity, mask, strict=True)
    for value, is_valid in zip(row, row_mask, strict=True)
    if is_valid
  ):
    raise ValueError('valid spectral_emissivity values must lie in [0, 1)')
  ####
  converted = tuple(
    tuple(
      (-log1p(-value) / width) if is_valid else 0.0
      for value, is_valid in zip(row, row_mask, strict=True)
    )
    for width, row, row_mask in zip(widths, emissivity, mask, strict=True)
  )
  return ZoneEmissivityAbsorptionResult(
    zone_widths_m=widths,
    absorption_coefficient_per_m=converted,
    validity_mask=mask,
  )
####


@dataclass(frozen=True, slots=True)
class ZoneEmissivityAbsorptionResult:
  """Opacity coefficients with the finite-zone conversion and mask retained."""

  zone_widths_m: tuple[float, ...]
  absorption_coefficient_per_m: FloatMatrix
  validity_mask: BoolMatrix
  operator_id: str = ZONE_EMISSIVITY_TO_ABSORPTION_OPERATOR_ID

  def __post_init__(self) -> None:
    widths = tuple(_finite_float('zone_widths_m', value) for value in self.zone_widths_m)
    if not widths or any(width <= 0.0 for width in widths):
      raise ValueError('zone_widths_m must be non-empty and positive')
    ####
    try:
      absorption = tuple(
        tuple(_finite_float('absorption_coefficient_per_m', value) for value in row)
        for row in self.absorption_coefficient_per_m
      )
    except TypeError as error:
      raise TypeError('absorption_coefficient_per_m must be a numeric matrix') from error
    ####
    if (
      len(absorption) != len(widths)
      or not absorption[0]
      or any(len(row) != len(absorption[0]) for row in absorption)
    ):
      raise ValueError('absorption_coefficient_per_m must match zone widths')
    ####
    if any(value < 0.0 for row in absorption for value in row):
      raise ValueError('absorption_coefficient_per_m must be nonnegative')
    ####
    mask = tuple(tuple(row) for row in self.validity_mask)
    if len(mask) != len(widths) or any(len(row) != len(absorption[0]) for row in mask):
      raise ValueError('validity_mask must match the zone/wavelength matrix shape')
    ####
    if any(not isinstance(value, bool) for row in mask for value in row):
      raise TypeError('validity_mask must contain booleans')
    ####
    if self.operator_id != ZONE_EMISSIVITY_TO_ABSORPTION_OPERATOR_ID:
      raise ValueError('operator_id must identify the finite-zone emissivity conversion')
    ####
    object.__setattr__(self, 'zone_widths_m', widths)
    object.__setattr__(self, 'absorption_coefficient_per_m', absorption)
    object.__setattr__(self, 'validity_mask', mask)
  ####
####


@dataclass(frozen=True, slots=True)
class AxisymmetricRadialRadianceProfile:
  """Piecewise-constant radial source and opacity at one axial station.

  ``radial_spectral_radiance_per_m`` is the local spectral source per unit
  path length. Its SI units are ``W m^-3 sr^-1 m^-1``; integrating it along a
  transparent chord yields spectral radiance in ``W m^-2 sr^-1 m^-1``.
  ``absorption_coefficient_per_m`` is in ``m^-1``. Matrix rows correspond to
  annuli ``[radial_edges_m[i], radial_edges_m[i + 1]]`` and columns to
  ``wavelengths_m``.

  The optional mask identifies radial source/opacity samples unavailable for
  a wavelength. Any chord crossing a masked shell is returned invalid at
  that wavelength; its numeric values are placeholders and must be ignored.
  """

  radial_edges_m: tuple[float, ...]
  wavelengths_m: tuple[float, ...]
  radial_spectral_radiance_per_m: FloatMatrix
  absorption_coefficient_per_m: FloatMatrix
  axial_position_m: float
  frame_id: str
  validity_mask: BoolMatrix | None = None

  def __post_init__(self) -> None:
    axial_position = _finite_float('axial_position_m', self.axial_position_m)
    if not isinstance(self.frame_id, str) or not self.frame_id.strip():
      raise ValueError('frame_id must be a non-empty string')
    ####
    radial_edges = tuple(
      _finite_float('radial_edges_m', value) for value in self.radial_edges_m
    )
    if len(radial_edges) < 2 or radial_edges[0] != 0.0:
      raise ValueError('radial_edges_m must start at zero and define at least one shell')
    ####
    if any(value < 0.0 for value in radial_edges):
      raise ValueError('radial_edges_m must be nonnegative')
    ####
    if any(right <= left for left, right in zip(radial_edges, radial_edges[1:])):
      raise ValueError('radial_edges_m must be strictly increasing')
    ####
    wavelengths = _positive_axis('wavelengths_m', self.wavelengths_m)
    shell_count = len(radial_edges) - 1
    source = _nonnegative_matrix(
      'radial_spectral_radiance_per_m',
      self.radial_spectral_radiance_per_m,
      rows=shell_count,
      columns=len(wavelengths),
    )
    absorption = _nonnegative_matrix(
      'absorption_coefficient_per_m',
      self.absorption_coefficient_per_m,
      rows=shell_count,
      columns=len(wavelengths),
    )
    if self.validity_mask is None:
      mask = tuple((True,) * len(wavelengths) for _ in range(shell_count))
    else:
      try:
        mask = tuple(tuple(row) for row in self.validity_mask)
      except TypeError as error:
        raise TypeError('validity_mask must be a rectangular boolean matrix') from error
      ####
      if len(mask) != shell_count or any(len(row) != len(wavelengths) for row in mask):
        raise ValueError(
          f'validity_mask shape must be ({shell_count}, {len(wavelengths)})'
        )
      ####
      if any(not isinstance(value, bool) for row in mask for value in row):
        raise TypeError('validity_mask must contain booleans')
      ####
    ####
    object.__setattr__(self, 'radial_edges_m', radial_edges)
    object.__setattr__(self, 'wavelengths_m', wavelengths)
    object.__setattr__(self, 'radial_spectral_radiance_per_m', source)
    object.__setattr__(self, 'absorption_coefficient_per_m', absorption)
    object.__setattr__(self, 'axial_position_m', axial_position)
    object.__setattr__(self, 'frame_id', self.frame_id.strip())
    object.__setattr__(self, 'validity_mask', mask)
  ####
####


@dataclass(frozen=True, slots=True)
class AxisymmetricChordRadianceResult:
  """Spectral radiance and transmission for sampled chord impact parameters."""

  impact_parameters_m: tuple[float, ...]
  wavelengths_m: tuple[float, ...]
  spectral_radiance_w_m2_sr_m: FloatMatrix
  background_transmittance: FloatMatrix
  optical_depth: FloatMatrix
  path_length_m: tuple[float, ...]
  validity_mask: BoolMatrix
  axial_position_m: float
  frame_id: str
  operator_id: str = AXISYMMETRIC_RADIAL_CHORD_OPERATOR_ID

  def __post_init__(self) -> None:
    impact_parameters = tuple(
      _finite_float('impact_parameters_m', value)
      for value in self.impact_parameters_m
    )
    wavelengths = _positive_axis('wavelengths_m', self.wavelengths_m)
    if not impact_parameters:
      raise ValueError('impact_parameters_m must not be empty')
    ####
    row_count = len(impact_parameters)
    column_count = len(wavelengths)
    radiance = _nonnegative_matrix(
      'spectral_radiance_w_m2_sr_m',
      self.spectral_radiance_w_m2_sr_m,
      rows=row_count,
      columns=column_count,
    )
    transmittance = _nonnegative_matrix(
      'background_transmittance',
      self.background_transmittance,
      rows=row_count,
      columns=column_count,
    )
    if any(value > 1.0 for row in transmittance for value in row):
      raise ValueError('background_transmittance must lie in [0, 1]')
    ####
    optical_depth = _nonnegative_matrix(
      'optical_depth',
      self.optical_depth,
      rows=row_count,
      columns=column_count,
    )
    path_lengths = tuple(
      _finite_float('path_length_m', value) for value in self.path_length_m
    )
    if len(path_lengths) != row_count or any(value < 0.0 for value in path_lengths):
      raise ValueError('path_length_m must contain one nonnegative value per chord')
    ####
    mask = tuple(tuple(row) for row in self.validity_mask)
    if len(mask) != row_count or any(len(row) != column_count for row in mask):
      raise ValueError('validity_mask must match the chord/radiance matrix shape')
    ####
    if any(not isinstance(value, bool) for row in mask for value in row):
      raise TypeError('validity_mask must contain booleans')
    ####
    axial_position = _finite_float('axial_position_m', self.axial_position_m)
    if not isinstance(self.frame_id, str) or not self.frame_id.strip():
      raise ValueError('frame_id must be a non-empty string')
    ####
    if self.operator_id != AXISYMMETRIC_RADIAL_CHORD_OPERATOR_ID:
      raise ValueError('operator_id must identify the axisymmetric radial chord operator')
    ####
    object.__setattr__(self, 'impact_parameters_m', impact_parameters)
    object.__setattr__(self, 'wavelengths_m', wavelengths)
    object.__setattr__(self, 'spectral_radiance_w_m2_sr_m', radiance)
    object.__setattr__(self, 'background_transmittance', transmittance)
    object.__setattr__(self, 'optical_depth', optical_depth)
    object.__setattr__(self, 'path_length_m', path_lengths)
    object.__setattr__(self, 'validity_mask', mask)
    object.__setattr__(self, 'axial_position_m', axial_position)
    object.__setattr__(self, 'frame_id', self.frame_id.strip())
  ####
####


def _shell_chord_length_m(
    inner_radius_m: float,
    outer_radius_m: float,
    impact_parameter_m: float,
) -> float:
  if impact_parameter_m >= outer_radius_m:
    return 0.0
  ####
  outer_half_chord = sqrt(outer_radius_m * outer_radius_m - impact_parameter_m**2)
  inner_half_chord = (
    0.0
    if impact_parameter_m >= inner_radius_m
    else sqrt(inner_radius_m * inner_radius_m - impact_parameter_m**2)
  )
  return outer_half_chord - inner_half_chord
####


def integrate_axisymmetric_radial_radiance(
    profile: AxisymmetricRadialRadianceProfile,
    impact_parameters_m: Sequence[float],
) -> AxisymmetricChordRadianceResult:
  """Integrate radial source profiles through exact concentric-shell chords.

  For each wavelength, every shell solves ``dL/ds = j - alpha * L`` exactly.
  Shells are composed from the near side toward the far side, so emission from
  deeper shells is attenuated by foreground opacity. The returned
  ``background_transmittance`` is kept separate from plume source radiance.
  """

  if not isinstance(profile, AxisymmetricRadialRadianceProfile):
    raise TypeError('profile must be AxisymmetricRadialRadianceProfile')
  ####
  validity = profile.validity_mask
  if validity is None:
    raise RuntimeError('validated radial profile has no validity mask')
  ####
  impacts = tuple(
    _finite_float('impact_parameters_m', value) for value in impact_parameters_m
  )
  if not impacts:
    raise ValueError('impact_parameters_m must not be empty')
  ####
  outer_radius = profile.radial_edges_m[-1]
  if any(value < 0.0 or value > outer_radius for value in impacts):
    raise ValueError('impact parameters must lie within the radial profile extent')
  ####

  source_rows: list[tuple[float, ...]] = []
  transmission_rows: list[tuple[float, ...]] = []
  depth_rows: list[tuple[float, ...]] = []
  mask_rows: list[tuple[bool, ...]] = []
  path_lengths: list[float] = []
  wavelength_count = len(profile.wavelengths_m)

  for impact in impacts:
    shell_lengths = tuple(
      _shell_chord_length_m(inner, outer, impact)
      for inner, outer in zip(
        profile.radial_edges_m[:-1],
        profile.radial_edges_m[1:],
        strict=True,
      )
    )
    path_length = 2.0 * fsum(shell_lengths)
    path_lengths.append(path_length)
    near_to_far_shells = tuple(
      index
      for index in range(len(shell_lengths) - 1, -1, -1)
      if shell_lengths[index] > 0.0
    ) + tuple(
      index for index, length in enumerate(shell_lengths) if length > 0.0
    )
    radiance_row: list[float] = []
    transmission_row: list[float] = []
    depth_row: list[float] = []
    mask_row: list[bool] = []
    for wavelength_index in range(wavelength_count):
      valid = all(
        validity[index][wavelength_index]
        for index in near_to_far_shells
      )
      mask_row.append(valid)
      if not valid:
        radiance_row.append(0.0)
        transmission_row.append(1.0)
        depth_row.append(0.0)
        continue
      ####
      source_radiance = 0.0
      transmittance = 1.0
      optical_depth = 0.0
      for shell_index in near_to_far_shells:
        length = shell_lengths[shell_index]
        source_per_m = profile.radial_spectral_radiance_per_m[shell_index][wavelength_index]
        absorption = profile.absorption_coefficient_per_m[shell_index][wavelength_index]
        depth = absorption * length
        segment_source = (
          source_per_m * length
          if absorption == 0.0
          else source_per_m * (-expm1(-depth)) / absorption
        )
        source_radiance += transmittance * segment_source
        transmittance *= exp(-depth)
        optical_depth += depth
      ####
      radiance_row.append(source_radiance)
      transmission_row.append(transmittance)
      depth_row.append(optical_depth)
    ####
    source_rows.append(tuple(radiance_row))
    transmission_rows.append(tuple(transmission_row))
    depth_rows.append(tuple(depth_row))
    mask_rows.append(tuple(mask_row))
  ####

  return AxisymmetricChordRadianceResult(
    impact_parameters_m=impacts,
    wavelengths_m=profile.wavelengths_m,
    spectral_radiance_w_m2_sr_m=tuple(source_rows),
    background_transmittance=tuple(transmission_rows),
    optical_depth=tuple(depth_rows),
    path_length_m=tuple(path_lengths),
    validity_mask=tuple(mask_rows),
    axial_position_m=profile.axial_position_m,
    frame_id=profile.frame_id,
  )
####
