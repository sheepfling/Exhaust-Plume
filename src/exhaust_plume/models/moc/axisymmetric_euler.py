"""Research finite-volume residual for inviscid axisymmetric no-swirl Euler flow.

This module assembles one explicit steady residual on an ``(x, r)`` mesh. It
uses cylindrical annular face measures and the radial-momentum pressure source
term. The state is ``(rho, rho*u_x, rho*u_r, E)``; there is no swirl equation.
It is not a nonlinear flow solver, free-boundary closure, or validated plume
model.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isclose, isfinite, pi, sqrt
from typing import Sequence

from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryGeometry,
  MocEulerSourceBoundaryProfile,
  measure_moc_euler_source_boundary_profile,
)

__all__ = (
  'AxisymmetricEulerReconstruction',
  'AxisymmetricEulerFiniteVolumeResidual',
  'evaluate_axisymmetric_euler_finite_volume_residual',
)

_EOS_ID = 'calorically-perfect-gas-v1'


ConservativeState = tuple[float, float, float, float]
EulerFlux = tuple[float, float, float, float]


class AxisymmetricEulerReconstruction(str, Enum):
  """Cell-to-face reconstruction used by the local Euler residual."""

  # Constant conservative states with Rusanov numerical flux.
  PIECEWISE_CONSTANT = 'piecewise-constant-rusanov-v1'
  # Componentwise minmod slopes with an odd radial-momentum axis extension.
  LINEAR_MINMOD = 'linear-minmod-rusanov-v1'
####


@dataclass(frozen=True, slots=True)
class AxisymmetricEulerFiniteVolumeResidual:
  """Auditable integrated and volume-normalized residual for one field.

  ``reconstruction_fallback_count`` counts face states reset to their cell
  average when conservative reconstruction would produce nonpositive density
  or pressure. This local safeguard does not imply a positivity-preserving
  nonlinear solve.
  """

  source_profile_fingerprint: str
  source_profile_flux_replay_verified: bool
  reconstruction: AxisymmetricEulerReconstruction
  reconstruction_fallback_count: int
  gamma: float
  cell_residuals_by_axial_radial_index: tuple[tuple[ConservativeState, ...], ...]
  integrated_boundary_flux_by_component: EulerFlux
  integrated_geometric_source_by_component: EulerFlux
  integrated_volumetric_source_by_component: EulerFlux
  integrated_global_balance_by_component: EulerFlux
  max_absolute_residual_by_component: EulerFlux
  source_output_match_verified: bool = False
  global_coupling_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not self.source_profile_fingerprint:
      raise ValueError('source_profile_fingerprint must be non-empty')
    ####
    if not isinstance(self.source_profile_flux_replay_verified, bool):
      raise TypeError('source_profile_flux_replay_verified must be a bool')
    ####
    if not isinstance(self.reconstruction, AxisymmetricEulerReconstruction):
      raise TypeError('reconstruction must be an AxisymmetricEulerReconstruction')
    ####
    if (
      isinstance(self.reconstruction_fallback_count, bool)
      or not isinstance(self.reconstruction_fallback_count, int)
      or self.reconstruction_fallback_count < 0
    ):
      raise ValueError('reconstruction_fallback_count must be a non-negative integer')
    ####
    for name in (
      'source_output_match_verified',
      'global_coupling_verified',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    gamma = float(self.gamma)
    if not isfinite(gamma) or gamma <= 1.0:
      raise ValueError('gamma must be finite and greater than one')
    ####
    object.__setattr__(self, 'gamma', gamma)
    rows = tuple(
      tuple(tuple(float(value) for value in state) for state in row)
      for row in self.cell_residuals_by_axial_radial_index
    )
    if not rows or any(not row for row in rows):
      raise ValueError('cell_residuals_by_axial_radial_index must be non-empty')
    ####
    if any(len(row) != len(rows[0]) for row in rows):
      raise ValueError('all axial residual rows must have the same radial cell count')
    ####
    if any(len(state) != 4 for row in rows for state in row):
      raise ValueError('each cell residual must have four components')
    ####
    if any(not isfinite(value) for row in rows for state in row for value in state):
      raise ValueError('cell residuals must be finite')
    ####
    object.__setattr__(self, 'cell_residuals_by_axial_radial_index', rows)
    for name in (
      'integrated_boundary_flux_by_component',
      'integrated_geometric_source_by_component',
      'integrated_volumetric_source_by_component',
      'integrated_global_balance_by_component',
      'max_absolute_residual_by_component',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if len(values) != 4 or any(not isfinite(value) for value in values):
        raise ValueError(f'{name} must contain four finite components')
      ####
      object.__setattr__(self, name, values)
    ####
    if (
      self.source_output_match_verified
      or self.global_coupling_verified
      or self.production_claim_allowed
    ):
      raise ValueError('a local Euler residual cannot promote source or product claims')
    ####
  ####

  @property
  def axial_cell_count(self) -> int:
    return len(self.cell_residuals_by_axial_radial_index)
  ####

  @property
  def radial_cell_count(self) -> int:
    return len(self.cell_residuals_by_axial_radial_index[0])
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-no-swirl-euler-finite-volume-residual-v1',
      'source_profile_fingerprint': self.source_profile_fingerprint,
      'source_profile_flux_replay_verified': self.source_profile_flux_replay_verified,
      'reconstruction': self.reconstruction.value,
      'reconstruction_fallback_count': self.reconstruction_fallback_count,
      'gamma': self.gamma,
      'axial_cell_count': self.axial_cell_count,
      'radial_cell_count': self.radial_cell_count,
      'cell_residuals_by_axial_radial_index': self.cell_residuals_by_axial_radial_index,
      'integrated_boundary_flux_by_component': self.integrated_boundary_flux_by_component,
      'integrated_geometric_source_by_component': self.integrated_geometric_source_by_component,
      'integrated_volumetric_source_by_component': self.integrated_volumetric_source_by_component,
      'integrated_global_balance_by_component': self.integrated_global_balance_by_component,
      'max_absolute_residual_by_component': self.max_absolute_residual_by_component,
      'source_output_match_verified': False,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def _finite_vector(values: Sequence[float], name: str) -> tuple[float, ...]:
  result = tuple(float(value) for value in values)
  if any(not isfinite(value) for value in result):
    raise ValueError(f'{name} must contain finite values')
  ####
  return result
####


def _validate_edges(values: Sequence[float], name: str) -> tuple[float, ...]:
  edges = _finite_vector(values, name)
  if len(edges) < 2:
    raise ValueError(f'{name} must contain at least two edges')
  ####
  if any(right <= left for left, right in zip(edges, edges[1:])):
    raise ValueError(f'{name} must be strictly increasing')
  ####
  return edges
####


def _state_thermodynamics(
  raw_state: Sequence[float],
  gamma: float,
) -> tuple[ConservativeState, float, float, float, float, float]:
  state = tuple(float(value) for value in raw_state)
  if len(state) != 4 or any(not isfinite(value) for value in state):
    raise ValueError('each conservative state must have four finite components')
  ####
  density, momentum_x, momentum_r, total_energy = state
  if density <= 0.0:
    raise ValueError('Euler state density must be positive')
  ####
  velocity_x = momentum_x / density
  velocity_r = momentum_r / density
  internal_energy_density = total_energy - 0.5 * (
    momentum_x * momentum_x + momentum_r * momentum_r
  ) / density
  pressure = (gamma - 1.0) * internal_energy_density
  if not isfinite(pressure) or pressure <= 0.0:
    raise ValueError('Euler state pressure must be positive')
  ####
  sound_speed = sqrt(gamma * pressure / density)
  return (
    (density, momentum_x, momentum_r, total_energy),
    velocity_x,
    velocity_r,
    pressure,
    sound_speed,
    total_energy,
  )
####


def _physical_normal_flux(
  state: Sequence[float],
  gamma: float,
  normal_x: float,
  normal_r: float,
) -> tuple[EulerFlux, float]:
  conserved, velocity_x, velocity_r, pressure, sound_speed, total_energy = (
    _state_thermodynamics(state, gamma)
  )
  density = conserved[0]
  normal_velocity = velocity_x * normal_x + velocity_r * normal_r
  flux = (
    density * normal_velocity,
    conserved[1] * normal_velocity + pressure * normal_x,
    conserved[2] * normal_velocity + pressure * normal_r,
    (total_energy + pressure) * normal_velocity,
  )
  return flux, abs(normal_velocity) + sound_speed
####


def _rusanov_normal_flux(
  left: Sequence[float],
  right: Sequence[float],
  gamma: float,
  normal_x: float,
  normal_r: float,
) -> EulerFlux:
  left_state = tuple(float(value) for value in left)
  right_state = tuple(float(value) for value in right)
  left_flux, left_speed = _physical_normal_flux(
    left_state,
    gamma,
    normal_x,
    normal_r,
  )
  right_flux, right_speed = _physical_normal_flux(
    right_state,
    gamma,
    normal_x,
    normal_r,
  )
  speed = max(left_speed, right_speed)
  return tuple(
    0.5 * (left_flux[index] + right_flux[index])
    - 0.5 * speed * (right_state[index] - left_state[index])
    for index in range(4)
  )  # type: ignore[return-value]
####


def _minmod(left: float, right: float) -> float:
  if left == 0.0 or right == 0.0 or left * right < 0.0:
    return 0.0
  ####
  return left if abs(left) <= abs(right) else right
####


def _limited_slope(
  left_state: Sequence[float],
  center_state: Sequence[float],
  right_state: Sequence[float],
  left_coordinate: float,
  center_coordinate: float,
  right_coordinate: float,
) -> ConservativeState:
  return tuple(
    _minmod(
      (center_state[index] - left_state[index])
      / (center_coordinate - left_coordinate),
      (right_state[index] - center_state[index])
      / (right_coordinate - center_coordinate),
    )
    for index in range(4)
  )  # type: ignore[return-value]
####


def _reconstruct_face_state(
  state: ConservativeState,
  slope_x: ConservativeState,
  slope_r: ConservativeState,
  offset_x: float,
  offset_r: float,
  gamma: float,
) -> tuple[ConservativeState, bool]:
  candidate = tuple(
    state[index]
    + slope_x[index] * offset_x
    + slope_r[index] * offset_r
    for index in range(4)
  )
  try:
    _state_thermodynamics(candidate, gamma)
  except ValueError:
    return state, True
  ####
  return candidate, False  # type: ignore[return-value]
####


def evaluate_axisymmetric_euler_finite_volume_residual(
  *,
  x_edges_m: Sequence[float],
  radial_edges_m: Sequence[float],
  conservative_states_by_axial_radial_cell: Sequence[Sequence[float]],
  source_profile: MocEulerSourceBoundaryProfile,
  outlet_states_by_radial_cell: Sequence[Sequence[float]],
  outer_radial_states_by_axial_cell: Sequence[Sequence[float]],
  reconstruction: AxisymmetricEulerReconstruction = (
    AxisymmetricEulerReconstruction.PIECEWISE_CONSTANT
  ),
  volumetric_source_by_axial_radial_cell: Sequence[Sequence[float]] | None = None,
) -> AxisymmetricEulerFiniteVolumeResidual:
  """Assemble steady no-swirl Euler balances on a cylindrical ``(x, r)`` mesh.

  Cell states are flattened with axial index outermost and radial index
  innermost. The inlet profile must match the mesh's first axial station and
  every radial face exactly; no interpolation or geometry conversion occurs.
  Outlet and outer-radius traces are explicit. The centerline is the symmetry
  axis, whose radial face area is zero. A cellwise constant pressure source
  ``2*pi*p*dx*dr`` closes the radial-momentum balance in cylindrical
  coordinates. ``PIECEWISE_CONSTANT`` applies Rusanov fluxes to cell averages;
  ``LINEAR_MINMOD`` reconstructs conservative states using nonuniform axial
  centers and annular volume-centroid radii. At the axis it mirrors density,
  axial momentum, and energy evenly and radial momentum oddly; the explicit
  inlet, outlet, and outer-radius traces limit boundary slopes. A reconstructed
  face state with nonpositive density or pressure falls back to its cell
  average, with the count returned in the report. Optional cellwise volumetric
  sources provide explicit forcing for manufactured-solution checks or future
  physical source terms.
  """

  if not isinstance(source_profile, MocEulerSourceBoundaryProfile):
    raise TypeError('source_profile must be a MocEulerSourceBoundaryProfile')
  ####
  if not isinstance(reconstruction, AxisymmetricEulerReconstruction):
    raise TypeError('reconstruction must be an AxisymmetricEulerReconstruction')
  ####
  if source_profile.geometry is not MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL:
    raise ValueError('axisymmetric Euler requires an axisymmetric radial source profile')
  ####
  if source_profile.equation_of_state_id != _EOS_ID:
    raise ValueError('axisymmetric Euler requires the calorically-perfect gas equation of state')
  ####
  x_edges = _validate_edges(x_edges_m, 'x_edges_m')
  radial_edges = _validate_edges(radial_edges_m, 'radial_edges_m')
  if not isclose(radial_edges[0], 0.0, rel_tol=0.0, abs_tol=1.0e-12):
    raise ValueError('radial mesh must start at the symmetry axis')
  ####
  if tuple(radial_edges) != source_profile.transverse_face_edges_m:
    raise ValueError('source profile radial faces must exactly match the mesh')
  ####
  if not isclose(
    x_edges[0],
    source_profile.x_station_m,
    rel_tol=0.0,
    abs_tol=1.0e-12,
  ):
    raise ValueError('source profile station must match the mesh inlet plane')
  ####

  gamma_values = source_profile.gamma_by_face
  gamma = gamma_values[0]
  if any(value != gamma for value in gamma_values):
    raise ValueError('this Euler lane requires one constant gamma across the source profile')
  ####
  source_audit = measure_moc_euler_source_boundary_profile(source_profile)
  if not source_audit.converged:
    raise ValueError('source profile conservative-flux replay did not pass')
  ####

  axial_count = len(x_edges) - 1
  radial_count = len(radial_edges) - 1
  expected_cells = axial_count * radial_count
  cell_states = tuple(
    tuple(float(value) for value in state)
    for state in conservative_states_by_axial_radial_cell
  )
  if len(cell_states) != expected_cells:
    raise ValueError('conservative cell-state count does not match mesh dimensions')
  ####
  for state in cell_states:
    _state_thermodynamics(state, gamma)
  ####
  if volumetric_source_by_axial_radial_cell is None:
    volumetric_sources = tuple(
      (0.0, 0.0, 0.0, 0.0) for _ in range(expected_cells)
    )
  else:
    volumetric_sources = tuple(
      tuple(float(value) for value in source)
      for source in volumetric_source_by_axial_radial_cell
    )
    if len(volumetric_sources) != expected_cells or any(
      len(source) != 4 for source in volumetric_sources
    ):
      raise ValueError('volumetric source vectors must align with every cell')
    ####
    if any(not isfinite(value) for source in volumetric_sources for value in source):
      raise ValueError('volumetric source components must be finite')
    ####
  ####
  inlet_states = source_profile.conservative_states_by_face
  outlet_states = tuple(
    tuple(float(value) for value in state)
    for state in outlet_states_by_radial_cell
  )
  outer_states = tuple(
    tuple(float(value) for value in state)
    for state in outer_radial_states_by_axial_cell
  )
  if len(outlet_states) != radial_count:
    raise ValueError('one outlet boundary state is required per radial cell')
  ####
  if len(outer_states) != axial_count:
    raise ValueError('one outer-radius boundary state is required per axial cell')
  ####
  for state in (*inlet_states, *outlet_states, *outer_states):
    _state_thermodynamics(state, gamma)
  ####

  def cell(axial_index: int, radial_index: int) -> ConservativeState:
    return cell_states[axial_index * radial_count + radial_index]  # type: ignore[return-value]
  ####

  x_centers = tuple(
    0.5 * (left + right) for left, right in zip(x_edges, x_edges[1:])
  )
  radial_centers = tuple(
    (2.0 / 3.0) * (right**3 - left**3) / (right**2 - left**2)
    for left, right in zip(radial_edges, radial_edges[1:])
  )
  zero_slope: ConservativeState = (0.0, 0.0, 0.0, 0.0)
  slopes_x: list[list[ConservativeState]] = [
    [zero_slope for _ in range(radial_count)] for _ in range(axial_count)
  ]
  slopes_r: list[list[ConservativeState]] = [
    [zero_slope for _ in range(radial_count)] for _ in range(axial_count)
  ]
  if reconstruction is AxisymmetricEulerReconstruction.LINEAR_MINMOD:
    for axial_index in range(axial_count):
      for radial_index in range(radial_count):
        current = cell(axial_index, radial_index)
        left_x_state = (
          inlet_states[radial_index]
          if axial_index == 0
          else cell(axial_index - 1, radial_index)
        )
        left_x_coordinate = (
          x_edges[0] if axial_index == 0 else x_centers[axial_index - 1]
        )
        right_x_state = (
          outlet_states[radial_index]
          if axial_index == axial_count - 1
          else cell(axial_index + 1, radial_index)
        )
        right_x_coordinate = (
          x_edges[-1]
          if axial_index == axial_count - 1
          else x_centers[axial_index + 1]
        )
        slopes_x[axial_index][radial_index] = _limited_slope(
          left_x_state,
          current,
          right_x_state,
          left_x_coordinate,
          x_centers[axial_index],
          right_x_coordinate,
        )

        if radial_index == 0:
          left_r_state = (
            current[0],
            current[1],
            -current[2],
            current[3],
          )
          left_r_coordinate = -radial_centers[0]
        else:
          left_r_state = cell(axial_index, radial_index - 1)
          left_r_coordinate = radial_centers[radial_index - 1]
        ####
        right_r_state = (
          outer_states[axial_index]
          if radial_index == radial_count - 1
          else cell(axial_index, radial_index + 1)
        )
        right_r_coordinate = (
          radial_edges[-1]
          if radial_index == radial_count - 1
          else radial_centers[radial_index + 1]
        )
        slopes_r[axial_index][radial_index] = _limited_slope(
          left_r_state,
          current,
          right_r_state,
          left_r_coordinate,
          radial_centers[radial_index],
          right_r_coordinate,
        )
      ####
    ####
  ####

  reconstruction_fallback_count = 0

  def face_state(
    axial_index: int,
    radial_index: int,
    x_face_m: float,
    radial_face_m: float,
  ) -> ConservativeState:
    nonlocal reconstruction_fallback_count
    state, used_fallback = _reconstruct_face_state(
      cell(axial_index, radial_index),
      slopes_x[axial_index][radial_index],
      slopes_r[axial_index][radial_index],
      x_face_m - x_centers[axial_index],
      radial_face_m - radial_centers[radial_index],
      gamma,
    )
    reconstruction_fallback_count += int(used_fallback)
    return state
  ####

  axial_face_fluxes: list[list[EulerFlux]] = [
    [(0.0, 0.0, 0.0, 0.0) for _ in range(radial_count)]
    for _ in range(axial_count + 1)
  ]
  radial_face_fluxes: list[list[EulerFlux]] = [
    [(0.0, 0.0, 0.0, 0.0) for _ in range(radial_count + 1)]
    for _ in range(axial_count)
  ]

  for radial_index in range(radial_count):
    inside = face_state(0, radial_index, x_edges[0], radial_centers[radial_index])
    axial_face_fluxes[0][radial_index] = _rusanov_normal_flux(
      inlet_states[radial_index], inside, gamma, 1.0, 0.0
    )
    for axial_face in range(1, axial_count):
      left = face_state(
        axial_face - 1,
        radial_index,
        x_edges[axial_face],
        radial_centers[radial_index],
      )
      right = face_state(
        axial_face,
        radial_index,
        x_edges[axial_face],
        radial_centers[radial_index],
      )
      axial_face_fluxes[axial_face][radial_index] = _rusanov_normal_flux(
        left, right, gamma, 1.0, 0.0
      )
    ####
    inside = face_state(
      axial_count - 1,
      radial_index,
      x_edges[-1],
      radial_centers[radial_index],
    )
    axial_face_fluxes[-1][radial_index] = _rusanov_normal_flux(
      inside, outlet_states[radial_index], gamma, 1.0, 0.0
    )
  ####

  for axial_index in range(axial_count):
    for radial_face in range(1, radial_count):
      left = face_state(
        axial_index,
        radial_face - 1,
        x_centers[axial_index],
        radial_edges[radial_face],
      )
      right = face_state(
        axial_index,
        radial_face,
        x_centers[axial_index],
        radial_edges[radial_face],
      )
      radial_face_fluxes[axial_index][radial_face] = _rusanov_normal_flux(
        left, right, gamma, 0.0, 1.0
      )
    ####
    inside = face_state(
      axial_index,
      radial_count - 1,
      x_centers[axial_index],
      radial_edges[-1],
    )
    radial_face_fluxes[axial_index][-1] = _rusanov_normal_flux(
      inside, outer_states[axial_index], gamma, 0.0, 1.0
    )
  ####

  residual_integrals = [
    [[0.0, 0.0, 0.0, 0.0] for _ in range(radial_count)]
    for _ in range(axial_count)
  ]
  boundary_flux = [0.0, 0.0, 0.0, 0.0]
  geometric_source = [0.0, 0.0, 0.0, 0.0]
  volumetric_source = [0.0, 0.0, 0.0, 0.0]

  for axial_index in range(axial_count):
    dx = x_edges[axial_index + 1] - x_edges[axial_index]
    for radial_index in range(radial_count):
      inner_radius = radial_edges[radial_index]
      outer_radius = radial_edges[radial_index + 1]
      radial_width = outer_radius - inner_radius
      annular_area = pi * (outer_radius**2 - inner_radius**2)
      inner_radial_area = 2.0 * pi * inner_radius * dx
      outer_radial_area = 2.0 * pi * outer_radius * dx
      volume = annular_area * dx
      pressure = _state_thermodynamics(cell(axial_index, radial_index), gamma)[3]
      radial_pressure_source = 2.0 * pi * pressure * dx * radial_width
      geometric_source[2] += radial_pressure_source
      residual_integrals[axial_index][radial_index][2] -= radial_pressure_source
      source_vector = volumetric_sources[
        axial_index * radial_count + radial_index
      ]
      for component in range(4):
        source_integral = source_vector[component] * volume
        volumetric_source[component] += source_integral
        residual_integrals[axial_index][radial_index][component] -= source_integral
        residual_integrals[axial_index][radial_index][component] += (
          axial_face_fluxes[axial_index + 1][radial_index][component]
          - axial_face_fluxes[axial_index][radial_index][component]
        ) * annular_area
        residual_integrals[axial_index][radial_index][component] += (
          radial_face_fluxes[axial_index][radial_index + 1][component]
          * outer_radial_area
          - radial_face_fluxes[axial_index][radial_index][component]
          * inner_radial_area
        )
        if axial_index == 0:
          boundary_flux[component] -= (
            axial_face_fluxes[0][radial_index][component] * annular_area
          )
        ####
        if axial_index == axial_count - 1:
          boundary_flux[component] += (
            axial_face_fluxes[-1][radial_index][component] * annular_area
          )
        ####
      ####
      if radial_index == radial_count - 1:
        for component in range(4):
          boundary_flux[component] += (
            radial_face_fluxes[axial_index][-1][component]
            * outer_radial_area
          )
        ####
      ####
    ####
  ####

  residual_rows: list[tuple[ConservativeState, ...]] = []
  maxima = [0.0, 0.0, 0.0, 0.0]
  for axial_index in range(axial_count):
    dx = x_edges[axial_index + 1] - x_edges[axial_index]
    row: list[ConservativeState] = []
    for radial_index in range(radial_count):
      inner_radius = radial_edges[radial_index]
      outer_radius = radial_edges[radial_index + 1]
      volume = pi * (outer_radius**2 - inner_radius**2) * dx
      integrated = residual_integrals[axial_index][radial_index]
      normalized = tuple(value / volume for value in integrated)
      for component, value in enumerate(normalized):
        maxima[component] = max(maxima[component], abs(value))
      ####
      row.append(normalized)  # type: ignore[arg-type]
    ####
    residual_rows.append(tuple(row))
  ####

  global_source = tuple(geometric_source)
  global_volumetric_source = tuple(volumetric_source)
  global_boundary = tuple(boundary_flux)
  global_balance = tuple(
    global_boundary[index]
    - global_source[index]
    - global_volumetric_source[index]
    for index in range(4)
  )
  return AxisymmetricEulerFiniteVolumeResidual(
    source_profile_fingerprint=source_profile.source_result_fingerprint,
    source_profile_flux_replay_verified=source_audit.converged,
    reconstruction=reconstruction,
    reconstruction_fallback_count=reconstruction_fallback_count,
    gamma=gamma,
    cell_residuals_by_axial_radial_index=tuple(residual_rows),
    integrated_boundary_flux_by_component=global_boundary,  # type: ignore[arg-type]
    integrated_geometric_source_by_component=global_source,  # type: ignore[arg-type]
    integrated_volumetric_source_by_component=(
      global_volumetric_source  # type: ignore[arg-type]
    ),
    integrated_global_balance_by_component=global_balance,  # type: ignore[arg-type]
    max_absolute_residual_by_component=tuple(maxima),  # type: ignore[arg-type]
  )
####
