"""Research Euler solve for flow inside a contoured axisymmetric nozzle.

This lane is separate from the plume free-boundary solver. It uses a sonic
throat trace, a fixed body-fitted wall, and a supersonic extrapolated outlet.
It does not model viscosity, chemistry reactions, separation, or plume
shock/contact coupling, and it cannot promote product claims.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
from json import dumps
from math import exp, fsum, isfinite, log, pi, sqrt
from typing import Sequence

from exhaust_plume.models.gas.calorically_perfect import CaloricallyPerfectGas
from exhaust_plume.models.moc.axisymmetric_euler import (
  ConservativeState,
  EulerFlux,
  _physical_normal_flux,
  _rusanov_normal_flux,
  _state_thermodynamics,
  _validate_edges,
)
from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryGeometry,
  MocEulerSourceBoundaryProfile,
)
from exhaust_plume.models.nozzle.axisymmetric_wall import (
  AxisymmetricNozzleWallPanel,
  AxisymmetricNozzleWallPanelResult,
  build_axisymmetric_nozzle_wall_panels,
  evaluate_axisymmetric_nozzle_wall_panel,
)
from exhaust_plume.models.nozzle.contour import AxisymmetricNozzleContour
from exhaust_plume.models.nozzle.quasi1d_profile import (
  AxisymmetricNozzleQuasi1DProfile,
  solve_axisymmetric_nozzle_quasi_1d,
)

__all__ = (
  'AxisymmetricNozzleThroatBoundary',
  'AxisymmetricNozzleEulerResidual',
  'AxisymmetricNozzleInteriorReconstruction',
  'AxisymmetricNozzleOutletTracePolicy',
  'AxisymmetricNozzleWallTracePolicy',
  'AxisymmetricNozzlePseudoTimeUpdate',
  'AxisymmetricNozzleEulerSolveRequest',
  'AxisymmetricNozzleEulerSolveStatus',
  'AxisymmetricNozzleEulerSolveResult',
  'build_axisymmetric_nozzle_throat_boundary',
  'evaluate_axisymmetric_nozzle_euler_residual',
  'solve_axisymmetric_nozzle_euler',
)

_EOS_ID = 'calorically-perfect-gas-v1'
_ZERO_FLUX: EulerFlux = (0.0, 0.0, 0.0, 0.0)


class AxisymmetricNozzleInteriorReconstruction(str, Enum):
  """Interior face reconstruction for the research nozzle Euler solve."""

  PIECEWISE_CONSTANT = 'piecewise-constant-v1'
  LOG_ENTROPY_PARAMETER_MINMOD = 'log-entropy-parameter-minmod-rusanov-v1'
####


class AxisymmetricNozzleOutletTracePolicy(str, Enum):
  """State used to close the supersonic outlet face in the nozzle residual."""

  RECONSTRUCTED = 'reconstructed-supersonic-outlet-v1'
  CELL_AVERAGE = 'cell-average-supersonic-outlet-v1'
####


class AxisymmetricNozzleWallTracePolicy(str, Enum):
  """State trace used to integrate the inviscid slip-wall numerical flux."""

  CELL_AVERAGE = 'cell-average-reflected-slip-wall-v1'
  RECONSTRUCTED = 'reconstructed-reflected-slip-wall-gauss2-v1'
####


class AxisymmetricNozzlePseudoTimeUpdate(str, Enum):
  """Pseudo-time update policy for this research-only nozzle solver."""

  LOCAL_EXPLICIT = 'local-explicit-pseudotime-v1'
  GLOBAL_RESIDUAL_BACKTRACKING = 'global-residual-backtracking-v1'
  GLOBAL_L2_RESIDUAL_BACKTRACKING = 'global-l2-residual-backtracking-v1'
####


def _validate_pseudo_time_update(
  value: AxisymmetricNozzlePseudoTimeUpdate | str,
) -> AxisymmetricNozzlePseudoTimeUpdate:
  try:
    return AxisymmetricNozzlePseudoTimeUpdate(value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'unsupported nozzle pseudo-time update: {value!r}') from error
  ####
####


def _validate_outlet_trace_policy(
  value: AxisymmetricNozzleOutletTracePolicy | str,
) -> AxisymmetricNozzleOutletTracePolicy:
  try:
    return AxisymmetricNozzleOutletTracePolicy(value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'unsupported nozzle outlet trace policy: {value!r}') from error
  ####
####


def _validate_wall_trace_policy(
  value: AxisymmetricNozzleWallTracePolicy | str,
) -> AxisymmetricNozzleWallTracePolicy:
  try:
    return AxisymmetricNozzleWallTracePolicy(value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'unsupported nozzle wall trace policy: {value!r}') from error
  ####
####


def _validate_interior_reconstruction(
  value: AxisymmetricNozzleInteriorReconstruction | str,
) -> AxisymmetricNozzleInteriorReconstruction:
  try:
    return AxisymmetricNozzleInteriorReconstruction(value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'unsupported nozzle interior reconstruction: {value!r}') from error
  ####
####


def _interior_flux_scheme(
  reconstruction: AxisymmetricNozzleInteriorReconstruction,
) -> str:
  if reconstruction is AxisymmetricNozzleInteriorReconstruction.PIECEWISE_CONSTANT:
    return 'piecewise-constant-central-flux-plus-scaled-rusanov-dissipation'
  ####
  return 'log-entropy-parameter-minmod-reconstruction-plus-scaled-rusanov-dissipation'
####


def _validate_interior_rusanov_dissipation_scale(value: float) -> float:
  if isinstance(value, bool):
    raise TypeError('interior_rusanov_dissipation_scale must be numeric, not boolean')
  ####
  scale = float(value)
  if not isfinite(scale) or not 0.0 <= scale <= 1.0:
    raise ValueError('interior_rusanov_dissipation_scale must be finite and in [0, 1]')
  ####
  return scale
####


def _scaled_rusanov_normal_flux(
  left: Sequence[float],
  right: Sequence[float],
  gamma: float,
  normal_x: float,
  normal_r: float,
  dissipation_scale: float,
) -> EulerFlux:
  if dissipation_scale == 1.0:
    return _rusanov_normal_flux(left, right, gamma, normal_x, normal_r)
  ####
  left_state = tuple(float(value) for value in left)
  right_state = tuple(float(value) for value in right)
  left_flux, left_speed = _physical_normal_flux(
    left_state, gamma, normal_x, normal_r
  )
  right_flux, right_speed = _physical_normal_flux(
    right_state, gamma, normal_x, normal_r
  )
  speed = max(left_speed, right_speed)
  return tuple(
    0.5 * (left_flux[index] + right_flux[index])
    - 0.5 * dissipation_scale * speed
    * (right_state[index] - left_state[index])
    for index in range(4)
  )  # type: ignore[return-value]
####


def _nozzle_cell_centroids(
  x_edges: tuple[float, ...],
  radial_edges: tuple[tuple[float, ...], ...],
) -> tuple[tuple[tuple[float, float], ...], ...]:
  """Volume centroids of the linear frustum cells, in (x, r)."""

  radial_count = len(radial_edges[0]) - 1
  rows: list[tuple[tuple[float, float], ...]] = []
  for i, (x0, x1) in enumerate(zip(x_edges[:-1], x_edges[1:], strict=True)):
    row: list[tuple[float, float]] = []
    for j in range(radial_count):
      inner0, inner1 = radial_edges[i][j], radial_edges[i + 1][j]
      outer0, outer1 = radial_edges[i][j + 1], radial_edges[i + 1][j + 1]
      inner_delta = inner1 - inner0
      outer_delta = outer1 - outer0
      area0 = outer0 * outer0 - inner0 * inner0
      area1 = 2.0 * (outer0 * outer_delta - inner0 * inner_delta)
      area2 = outer_delta * outer_delta - inner_delta * inner_delta
      integral_area = area0 + 0.5 * area1 + area2 / 3.0
      first_x_moment = 0.5 * area0 + area1 / 3.0 + 0.25 * area2
      cubic_radial_moment = (
        outer0**3 + outer0**2 * outer1 + outer0 * outer1**2 + outer1**3
        - inner0**3 - inner0**2 * inner1 - inner0 * inner1**2 - inner1**3
      ) / 4.0
      if integral_area <= 0.0 or cubic_radial_moment <= 0.0:
        raise ValueError('cannot reconstruct on a nonpositive nozzle cell')
      ####
      x_center = x0 + (x1 - x0) * first_x_moment / integral_area
      r_center = (2.0 / 3.0) * cubic_radial_moment / integral_area
      row.append((x_center, r_center))
    ####
    rows.append(tuple(row))
  ####
  return tuple(rows)
####


def _entropy_parameter_primitive(
  state: Sequence[float],
  gamma: float,
  reference_entropy_parameter: float,
) -> tuple[float, float, float, float]:
  conserved, velocity_x, velocity_r, pressure, _sound_speed, _total_energy = (
    _state_thermodynamics(state, gamma)
  )
  entropy_parameter = pressure / conserved[0] ** gamma
  if not isfinite(entropy_parameter) or entropy_parameter <= 0.0:
    raise ValueError('entropy parameter must be finite and positive')
  ####
  return (
    conserved[0],
    velocity_x,
    velocity_r,
    log(entropy_parameter / reference_entropy_parameter),
  )
####


def _conservative_from_entropy_parameter_primitive(
  primitive: Sequence[float],
  gamma: float,
  reference_entropy_parameter: float,
) -> ConservativeState:
  density, velocity_x, velocity_r, log_entropy_ratio = (
    float(value) for value in primitive
  )
  if not all(isfinite(value) for value in (density, velocity_x, velocity_r, log_entropy_ratio)):
    raise ValueError('reconstructed primitive state must be finite')
  ####
  if density <= 0.0:
    raise ValueError('reconstructed density must be positive')
  ####
  entropy_parameter = reference_entropy_parameter * exp(log_entropy_ratio)
  pressure = entropy_parameter * density**gamma
  energy = pressure / (gamma - 1.0) + 0.5 * density * (
    velocity_x * velocity_x + velocity_r * velocity_r
  )
  state: ConservativeState = (
    density,
    density * velocity_x,
    density * velocity_r,
    energy,
  )
  _state_thermodynamics(state, gamma)
  return state
####


def _minmod(left: float, right: float) -> float:
  if left == 0.0 or right == 0.0 or left * right < 0.0:
    return 0.0
  ####
  return left if abs(left) <= abs(right) else right
####


def _choose_slope(
  left_slope: float | None,
  right_slope: float | None,
) -> float:
  if left_slope is not None and right_slope is not None:
    return _minmod(left_slope, right_slope)
  ####
  if left_slope is not None:
    return left_slope
  ####
  if right_slope is not None:
    return right_slope
  ####
  return 0.0
####


def _build_entropy_parameter_reconstruction(
  *,
  throat_boundary: AxisymmetricNozzleThroatBoundary,
  x_edges: tuple[float, ...],
  radial_edges: tuple[tuple[float, ...], ...],
  states: tuple[ConservativeState, ...],
) -> tuple[
  tuple[
    tuple[tuple[float, float, float, float], tuple[float, float, float, float], tuple[float, float, float, float]],
    ...,
  ],
  int,
]:
  """Build MUSCL slopes in density, velocity, and log entropy parameter."""

  gamma = throat_boundary.gamma
  throat_state = throat_boundary.conservative_states_by_annulus[0]
  throat_thermo = _state_thermodynamics(throat_state, gamma)
  reference_entropy_parameter = throat_thermo[3] / throat_state[0] ** gamma
  radial_count = len(radial_edges[0]) - 1
  axial_count = len(x_edges) - 1
  centers = _nozzle_cell_centroids(x_edges, radial_edges)
  primitives = tuple(
    tuple(
      _entropy_parameter_primitive(
        states[i * radial_count + j], gamma, reference_entropy_parameter
      )
      for j in range(radial_count)
    )
    for i in range(axial_count)
  )
  throat_primitives = tuple(
    _entropy_parameter_primitive(state, gamma, reference_entropy_parameter)
    for state in throat_boundary.conservative_states_by_annulus
  )
  slopes_x: list[list[tuple[float, float, float, float]]] = []
  slopes_r: list[list[tuple[float, float, float, float]]] = []
  for i in range(axial_count):
    row_x: list[tuple[float, float, float, float]] = []
    row_r: list[tuple[float, float, float, float]] = []
    for j in range(radial_count):
      center = primitives[i][j]
      x_center, r_center = centers[i][j]
      if i == 0:
        left_x = tuple(
          (center[k] - throat_primitives[j][k]) / (x_center - x_edges[0])
          for k in range(4)
        )
      else:
        left_x = tuple(
          (center[k] - primitives[i - 1][j][k])
          / (x_center - centers[i - 1][j][0])
          for k in range(4)
        )
      ####
      right_x = (
        tuple(
          (primitives[i + 1][j][k] - center[k])
          / (centers[i + 1][j][0] - x_center)
          for k in range(4)
        )
        if i + 1 < axial_count
        else None
      )
      row_x.append(tuple(
        _choose_slope(left_x[k], None if right_x is None else right_x[k])
        for k in range(4)
      ))  # type: ignore[arg-type]

      if j == 0:
        ghost = (center[0], center[1], -center[2], center[3])
        left_r = tuple(
          (center[k] - ghost[k]) / (2.0 * r_center)
          for k in range(4)
        )
      else:
        left_r = tuple(
          (center[k] - primitives[i][j - 1][k])
          / (r_center - centers[i][j - 1][1])
          for k in range(4)
        )
      ####
      right_r = (
        tuple(
          (primitives[i][j + 1][k] - center[k])
          / (centers[i][j + 1][1] - r_center)
          for k in range(4)
        )
        if j + 1 < radial_count
        else None
      )
      row_r.append(tuple(
        _choose_slope(left_r[k], None if right_r is None else right_r[k])
        for k in range(4)
      ))  # type: ignore[arg-type]
    ####
    slopes_x.append(row_x)
    slopes_r.append(row_r)
  ####

  reconstructions = []
  limited_count = 0
  for i in range(axial_count):
    for j in range(radial_count):
      primitive = primitives[i][j]
      sx = slopes_x[i][j]
      sr = slopes_r[i][j]
      x_center, r_center = centers[i][j]
      inner0, inner1 = radial_edges[i][j], radial_edges[i + 1][j]
      outer0, outer1 = radial_edges[i][j + 1], radial_edges[i + 1][j + 1]
      vertices = (
        (x_edges[i], inner0), (x_edges[i], outer0),
        (x_edges[i + 1], inner1), (x_edges[i + 1], outer1),
      )

      def vertex_states(theta: float) -> bool:
        for x, r in vertices:
          trial = tuple(
            primitive[k]
            + theta * (
              sx[k] * (x - x_center) + sr[k] * (r - r_center)
            )
            for k in range(4)
          )
          try:
            _conservative_from_entropy_parameter_primitive(
              trial, gamma, reference_entropy_parameter
            )
          except (OverflowError, ValueError):
            return False
          ####
        ####
        return True
      ####

      theta = 1.0
      if not vertex_states(theta):
        lower, upper = 0.0, 1.0
        for _ in range(52):
          middle = 0.5 * (lower + upper)
          if vertex_states(middle):
            lower = middle
          else:
            upper = middle
          ####
        ####
        theta = lower
        if theta <= 0.0 or not vertex_states(theta):
          raise ValueError('positivity limiter could not retain a physical cell')
        ####
        limited_count += 1
      ####
      reconstructions.append((
        primitive,
        tuple(theta * value for value in sx),
        tuple(theta * value for value in sr),
      ))
    ####
  ####
  return tuple(reconstructions), limited_count
####


def _reconstructed_state(
  reconstruction,
  *,
  x_m: float,
  radius_m: float,
  center_x_m: float,
  center_radius_m: float,
  gamma: float,
  reference_entropy_parameter: float,
) -> ConservativeState:
  primitive, slope_x, slope_r = reconstruction
  state_primitive = tuple(
    primitive[k]
    + slope_x[k] * (x_m - center_x_m)
    + slope_r[k] * (radius_m - center_radius_m)
    for k in range(4)
  )
  return _conservative_from_entropy_parameter_primitive(
    state_primitive, gamma, reference_entropy_parameter
  )
####


@dataclass(frozen=True, slots=True)
class AxisymmetricNozzleThroatBoundary:
  """Sonic conservative face states derived from a declared total state."""

  contour_fingerprint: str
  x_station_m: float
  radial_face_edges_m: tuple[float, ...]
  conservative_states_by_annulus: tuple[ConservativeState, ...]
  gamma: float
  gas_constant_J_kgK: float
  total_pressure_Pa: float
  total_temperature_K: float
  integrated_flux_by_component: EulerFlux
  boundary_fingerprint: str

  def __post_init__(self) -> None:
    if len(self.contour_fingerprint) != 64:
      raise ValueError('contour_fingerprint must be a SHA-256 digest')
    ####
    if len(self.boundary_fingerprint) != 64:
      raise ValueError('boundary_fingerprint must be a SHA-256 digest')
    ####
    x_station = float(self.x_station_m)
    gamma = float(self.gamma)
    gas_constant = float(self.gas_constant_J_kgK)
    total_pressure = float(self.total_pressure_Pa)
    total_temperature = float(self.total_temperature_K)
    if not all(isfinite(value) for value in (
      x_station, gamma, gas_constant, total_pressure, total_temperature,
    )):
      raise ValueError('throat-boundary scalar inputs must be finite')
    ####
    if gamma <= 1.0 or gas_constant <= 0.0 or total_pressure <= 0.0 or total_temperature <= 0.0:
      raise ValueError('throat-boundary gas and total-state values must be positive')
    ####
    edges = _validate_edges(self.radial_face_edges_m, 'radial_face_edges_m')
    if edges[0] != 0.0:
      raise ValueError('throat radial faces must start on the symmetry axis')
    ####
    states = tuple(tuple(float(value) for value in state) for state in self.conservative_states_by_annulus)
    if len(states) != len(edges) - 1:
      raise ValueError('one sonic conservative state is required per annulus')
    ####
    expected_temperature = total_temperature / (1.0 + 0.5 * (gamma - 1.0))
    expected_pressure = total_pressure / (1.0 + 0.5 * (gamma - 1.0)) ** (gamma / (gamma - 1.0))
    expected_density = expected_pressure / (gas_constant * expected_temperature)
    expected_sound_speed = sqrt(gamma * expected_pressure / expected_density)
    expected_energy = expected_pressure / (gamma - 1.0) + 0.5 * expected_density * expected_sound_speed**2
    expected_state: ConservativeState = (
      expected_density,
      expected_density * expected_sound_speed,
      0.0,
      expected_energy,
    )
    for state in states:
      if len(state) != 4 or any(not isfinite(value) for value in state):
        raise ValueError('sonic boundary states must contain four finite components')
      ####
      if any(
        abs(actual - expected) > 2.0e-10 * max(abs(expected), 1.0)
        for actual, expected in zip(state, expected_state, strict=True)
      ):
        raise ValueError('throat states must replay from the declared sonic total state')
      ####
      _state_thermodynamics(state, gamma)
    ####
    areas = tuple(
      pi * (right * right - left * left)
      for left, right in zip(edges, edges[1:])
    )
    fluxes = tuple(
      _physical_normal_flux(state, gamma, 1.0, 0.0)[0]
      for state in states
    )
    expected_integrated_flux = tuple(
      fsum(flux[component] * area for flux, area in zip(fluxes, areas, strict=True))
      for component in range(4)
    )
    reported = tuple(float(value) for value in self.integrated_flux_by_component)
    if len(reported) != 4 or any(not isfinite(value) for value in reported):
      raise ValueError('integrated throat flux must contain four finite values')
    ####
    if any(
      abs(actual - expected) > max(1.0e-11, 2.0e-12 * abs(expected))
      for actual, expected in zip(reported, expected_integrated_flux, strict=True)
    ):
      raise ValueError('integrated throat flux must replay from sonic states and annular areas')
    ####
    expected_fingerprint = _throat_boundary_fingerprint(
      contour_fingerprint=self.contour_fingerprint,
      x_station_m=x_station,
      radial_face_edges_m=edges,
      conservative_states_by_annulus=states,
      gamma=gamma,
      gas_constant_J_kgK=gas_constant,
      total_pressure_Pa=total_pressure,
      total_temperature_K=total_temperature,
      integrated_flux_by_component=reported,
    )
    if self.boundary_fingerprint != expected_fingerprint:
      raise ValueError('throat boundary fingerprint must match its retained inputs')
    ####
    object.__setattr__(self, 'x_station_m', x_station)
    object.__setattr__(self, 'radial_face_edges_m', edges)
    object.__setattr__(self, 'conservative_states_by_annulus', states)
    object.__setattr__(self, 'gamma', gamma)
    object.__setattr__(self, 'gas_constant_J_kgK', gas_constant)
    object.__setattr__(self, 'total_pressure_Pa', total_pressure)
    object.__setattr__(self, 'total_temperature_K', total_temperature)
    object.__setattr__(self, 'integrated_flux_by_component', reported)
  ####

  @property
  def annulus_count(self) -> int:
    return len(self.conservative_states_by_annulus)
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-nozzle-sonic-throat-boundary-v1',
      'contour_fingerprint': self.contour_fingerprint,
      'boundary_fingerprint': self.boundary_fingerprint,
      'x_station_m': self.x_station_m,
      'radial_face_edges_m': self.radial_face_edges_m,
      'conservative_states_by_annulus': self.conservative_states_by_annulus,
      'gamma': self.gamma,
      'gas_constant_J_kgK': self.gas_constant_J_kgK,
      'total_pressure_Pa': self.total_pressure_Pa,
      'total_temperature_K': self.total_temperature_K,
      'integrated_flux_by_component': self.integrated_flux_by_component,
      'annulus_count': self.annulus_count,
      'source_output_match_verified': False,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def build_axisymmetric_nozzle_throat_boundary(
  *,
  contour: AxisymmetricNozzleContour,
  gas: CaloricallyPerfectGas,
  total_pressure_Pa: float,
  total_temperature_K: float,
  radial_face_fractions: Sequence[float],
) -> AxisymmetricNozzleThroatBoundary:
  """Create an exact sonic-plane boundary from total conditions and annuli."""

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
  fractions = _validate_radial_fractions(radial_face_fractions)
  edges = tuple(fraction * contour.throat_radius_m for fraction in fractions)
  gamma = gas.gamma
  gas_constant = gas.specific_gas_constant_JpkgK
  static_temperature = gas.static_temperature_from_total(1.0, temperature)
  static_pressure = gas.static_pressure_from_total(1.0, pressure)
  density = gas.density_from_pressure_temperature(static_pressure, static_temperature)
  sonic_velocity = gas.sound_speed_mps(static_temperature)
  energy = static_pressure / (gamma - 1.0) + 0.5 * density * sonic_velocity**2
  state: ConservativeState = (density, density * sonic_velocity, 0.0, energy)
  states = tuple(state for _ in range(len(edges) - 1))
  areas = tuple(
    pi * (right * right - left * left)
    for left, right in zip(edges, edges[1:])
  )
  state_flux = _physical_normal_flux(state, gamma, 1.0, 0.0)[0]
  integrated_flux: EulerFlux = tuple(
    fsum(state_flux[component] * area for area in areas)
    for component in range(4)
  )  # type: ignore[assignment]
  fingerprint = _throat_boundary_fingerprint(
    contour_fingerprint=contour.geometry_fingerprint,
    x_station_m=contour.throat_station_m,
    radial_face_edges_m=edges,
    conservative_states_by_annulus=states,
    gamma=gamma,
    gas_constant_J_kgK=gas_constant,
    total_pressure_Pa=pressure,
    total_temperature_K=temperature,
    integrated_flux_by_component=integrated_flux,
  )
  return AxisymmetricNozzleThroatBoundary(
    contour_fingerprint=contour.geometry_fingerprint,
    x_station_m=contour.throat_station_m,
    radial_face_edges_m=edges,
    conservative_states_by_annulus=states,
    gamma=gamma,
    gas_constant_J_kgK=gas_constant,
    total_pressure_Pa=pressure,
    total_temperature_K=temperature,
    integrated_flux_by_component=integrated_flux,
    boundary_fingerprint=fingerprint,
  )
####


@dataclass(frozen=True, slots=True)
class AxisymmetricNozzleEulerResidual:
  """Finite-volume balance on an exact contoured nozzle mesh and state.

  Inlet and outlet fluxes are positive in the +x direction. The wall flux is
  the reflected-ghost numerical flux, positive outward from the control volume.
  The net boundary term is ``-inlet + outlet + wall``.
  """

  contour: AxisymmetricNozzleContour
  throat_boundary: AxisymmetricNozzleThroatBoundary
  x_edges_m: tuple[float, ...]
  radial_face_fractions: tuple[float, ...]
  conservative_states_by_axial_radial_cell: tuple[ConservativeState, ...]
  radial_face_edges_by_axial_station_m: tuple[tuple[float, ...], ...]
  cell_volumes_m3_by_axial_radial_index: tuple[tuple[float, ...], ...]
  cell_residuals_by_axial_radial_index: tuple[tuple[ConservativeState, ...], ...]
  cell_axial_flux_divergence_integral_by_axial_radial_index: tuple[
    tuple[EulerFlux, ...], ...
  ]
  cell_radial_flux_divergence_integral_by_axial_radial_index: tuple[
    tuple[EulerFlux, ...], ...
  ]
  cell_geometric_source_integral_by_axial_radial_index: tuple[
    tuple[EulerFlux, ...], ...
  ]
  integrated_axial_flux_by_face_and_radial_cell: tuple[
    tuple[EulerFlux, ...], ...
  ]
  integrated_radial_flux_by_axial_cell_and_face: tuple[
    tuple[EulerFlux, ...], ...
  ]
  wall_panel_results_by_axial_cell: tuple[AxisymmetricNozzleWallPanelResult, ...]
  wall_numerical_flux_by_axial_cell: tuple[EulerFlux, ...]
  wall_trace_max_normal_velocity_fraction_by_axial_cell: tuple[float, ...]
  integrated_inlet_flux_by_component: EulerFlux
  integrated_outlet_flux_by_component: EulerFlux
  integrated_wall_numerical_flux_by_component: EulerFlux
  integrated_boundary_flux_by_component: EulerFlux
  integrated_geometric_source_by_component: EulerFlux
  integrated_global_balance_by_component: EulerFlux
  max_absolute_residual_by_component: EulerFlux
  global_balance_relative_to_throat: float
  interior_rusanov_dissipation_scale: float = 1.0
  interior_reconstruction: AxisymmetricNozzleInteriorReconstruction = (
    AxisymmetricNozzleInteriorReconstruction.PIECEWISE_CONSTANT
  )
  outlet_trace_policy: AxisymmetricNozzleOutletTracePolicy = (
    AxisymmetricNozzleOutletTracePolicy.RECONSTRUCTED
  )
  wall_trace_policy: AxisymmetricNozzleWallTracePolicy = (
    AxisymmetricNozzleWallTracePolicy.CELL_AVERAGE
  )
  positivity_limited_cell_count: int = 0
  source_output_match_verified: bool = False
  global_coupling_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.contour, AxisymmetricNozzleContour):
      raise TypeError('contour must be an AxisymmetricNozzleContour')
    ####
    if not isinstance(self.throat_boundary, AxisymmetricNozzleThroatBoundary):
      raise TypeError('throat_boundary must be an AxisymmetricNozzleThroatBoundary')
    ####
    if self.contour.geometry_fingerprint != self.throat_boundary.contour_fingerprint:
      raise ValueError('throat boundary must bind the exact nozzle contour')
    ####
    dissipation_scale = _validate_interior_rusanov_dissipation_scale(
      self.interior_rusanov_dissipation_scale
    )
    reconstruction = _validate_interior_reconstruction(self.interior_reconstruction)
    outlet_trace_policy = _validate_outlet_trace_policy(self.outlet_trace_policy)
    wall_trace_policy = _validate_wall_trace_policy(self.wall_trace_policy)
    if (
      isinstance(self.positivity_limited_cell_count, bool)
      or not isinstance(self.positivity_limited_cell_count, int)
      or self.positivity_limited_cell_count < 0
    ):
      raise ValueError('positivity_limited_cell_count must be a nonnegative integer')
    ####
    x_edges = _validate_edges(self.x_edges_m, 'x_edges_m')
    if x_edges[0] != self.contour.throat_station_m or x_edges[-1] != self.contour.exit_station_m:
      raise ValueError('nozzle mesh must use exact contour throat and exit stations')
    ####
    fractions = _validate_radial_fractions(self.radial_face_fractions)
    if len(fractions) - 1 != self.throat_boundary.annulus_count:
      raise ValueError('nozzle mesh annuli must match the sonic-throat boundary')
    ####
    states = tuple(tuple(float(value) for value in state) for state in self.conservative_states_by_axial_radial_cell)
    axial_count = len(x_edges) - 1
    radial_count = len(fractions) - 1
    if len(states) != axial_count * radial_count:
      raise ValueError('nozzle state count must match the body-fitted mesh')
    ####
    for state in states:
      _state_thermodynamics(state, self.throat_boundary.gamma)
    ####
    radial_edges = tuple(
      tuple(fraction * self.contour.sample(x).wall_radius_m for fraction in fractions)
      for x in x_edges
    )
    if tuple(self.radial_face_edges_by_axial_station_m) != radial_edges:
      raise ValueError('radial mesh must replay from contour and face fractions')
    ####
    computed = _assemble_nozzle_residual(
      contour=self.contour,
      throat_boundary=self.throat_boundary,
      x_edges=x_edges,
      radial_fractions=fractions,
      states=states,
      interior_rusanov_dissipation_scale=dissipation_scale,
      interior_reconstruction=reconstruction,
      outlet_trace_policy=outlet_trace_policy,
      wall_trace_policy=wall_trace_policy,
    )
    names = (
      'cell_volumes_m3_by_axial_radial_index',
      'cell_residuals_by_axial_radial_index',
      'cell_axial_flux_divergence_integral_by_axial_radial_index',
      'cell_radial_flux_divergence_integral_by_axial_radial_index',
      'cell_geometric_source_integral_by_axial_radial_index',
      'integrated_axial_flux_by_face_and_radial_cell',
      'integrated_radial_flux_by_axial_cell_and_face',
      'wall_panel_results_by_axial_cell',
      'wall_numerical_flux_by_axial_cell',
      'wall_trace_max_normal_velocity_fraction_by_axial_cell',
      'integrated_inlet_flux_by_component',
      'integrated_outlet_flux_by_component',
      'integrated_wall_numerical_flux_by_component',
      'integrated_boundary_flux_by_component',
      'integrated_geometric_source_by_component',
      'integrated_global_balance_by_component',
      'max_absolute_residual_by_component',
      'global_balance_relative_to_throat',
      'outlet_trace_policy',
      'wall_trace_policy',
      'positivity_limited_cell_count',
    )
    for name in names:
      if getattr(self, name) != computed[name]:
        raise ValueError(f'{name} must replay from the retained nozzle state and geometry')
      ####
    ####
    for name in ('source_output_match_verified', 'global_coupling_verified', 'production_claim_allowed'):
      if getattr(self, name) is not False:
        raise ValueError(f'{name} must remain false for the local nozzle residual')
      ####
    ####
    object.__setattr__(self, 'x_edges_m', x_edges)
    object.__setattr__(self, 'radial_face_fractions', fractions)
    object.__setattr__(self, 'conservative_states_by_axial_radial_cell', states)
    object.__setattr__(self, 'interior_rusanov_dissipation_scale', dissipation_scale)
    object.__setattr__(self, 'interior_reconstruction', reconstruction)
    object.__setattr__(self, 'outlet_trace_policy', outlet_trace_policy)
    object.__setattr__(self, 'wall_trace_policy', wall_trace_policy)
  ####

  @property
  def outlet_axial_mach_by_annulus(self) -> tuple[float, ...]:
    gamma = self.throat_boundary.gamma
    radial_count = len(self.radial_face_fractions) - 1
    outlet_states = self.conservative_states_by_axial_radial_cell[-radial_count:]
    return tuple(
      _state_thermodynamics(state, gamma)[1]
      / _state_thermodynamics(state, gamma)[4]
      for state in outlet_states
    )
  ####

  @property
  def max_wall_normal_velocity_fraction(self) -> float:
    return max(
      abs(panel.normal_velocity_fraction_of_sound_speed)
      for panel in self.wall_panel_results_by_axial_cell
    )
  ####

  @property
  def max_wall_trace_normal_velocity_fraction(self) -> float:
    return max(self.wall_trace_max_normal_velocity_fraction_by_axial_cell)
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-contoured-nozzle-euler-residual-v1',
      'contour_fingerprint': self.contour.geometry_fingerprint,
      'throat_boundary_fingerprint': self.throat_boundary.boundary_fingerprint,
      'x_edges_m': self.x_edges_m,
      'radial_face_fractions': self.radial_face_fractions,
      'interior_rusanov_dissipation_scale': self.interior_rusanov_dissipation_scale,
      'interior_reconstruction': self.interior_reconstruction.value,
      'outlet_trace_policy': self.outlet_trace_policy.value,
      'wall_trace_policy': self.wall_trace_policy.value,
      'interior_flux_scheme': _interior_flux_scheme(self.interior_reconstruction),
      'positivity_limited_cell_count': self.positivity_limited_cell_count,
      'radial_face_edges_by_axial_station_m': self.radial_face_edges_by_axial_station_m,
      'cell_volumes_m3_by_axial_radial_index': self.cell_volumes_m3_by_axial_radial_index,
      'cell_residuals_by_axial_radial_index': self.cell_residuals_by_axial_radial_index,
      'cell_axial_flux_divergence_integral_by_axial_radial_index': (
        self.cell_axial_flux_divergence_integral_by_axial_radial_index
      ),
      'cell_radial_flux_divergence_integral_by_axial_radial_index': (
        self.cell_radial_flux_divergence_integral_by_axial_radial_index
      ),
      'cell_geometric_source_integral_by_axial_radial_index': (
        self.cell_geometric_source_integral_by_axial_radial_index
      ),
      'integrated_axial_flux_by_face_and_radial_cell': (
        self.integrated_axial_flux_by_face_and_radial_cell
      ),
      'integrated_radial_flux_by_axial_cell_and_face': (
        self.integrated_radial_flux_by_axial_cell_and_face
      ),
      'wall_panel_results': tuple(panel.as_report() for panel in self.wall_panel_results_by_axial_cell),
      'wall_numerical_flux_by_axial_cell': self.wall_numerical_flux_by_axial_cell,
      'wall_trace_max_normal_velocity_fraction_by_axial_cell': (
        self.wall_trace_max_normal_velocity_fraction_by_axial_cell
      ),
      'max_wall_flux_trace_normal_velocity_fraction': (
        self.max_wall_trace_normal_velocity_fraction
      ),
      'wall_slip_flux_has_zero_mass_energy_transfer': all(
        flux[0] == 0.0 and flux[3] == 0.0
        for flux in self.wall_numerical_flux_by_axial_cell
      ),
      'wall_normal_velocity_fraction_is_cell_average_diagnostic': True,
      'integrated_inlet_flux_by_component': self.integrated_inlet_flux_by_component,
      'integrated_outlet_flux_by_component': self.integrated_outlet_flux_by_component,
      'integrated_wall_numerical_flux_by_component': (
        self.integrated_wall_numerical_flux_by_component
      ),
      'integrated_boundary_flux_by_component': self.integrated_boundary_flux_by_component,
      'integrated_boundary_flux_sign_convention': (
        'negative inlet flux plus positive outlet and outward numerical wall flux'
      ),
      'integrated_geometric_source_by_component': self.integrated_geometric_source_by_component,
      'integrated_global_balance_by_component': self.integrated_global_balance_by_component,
      'max_absolute_residual_by_component': self.max_absolute_residual_by_component,
      'global_balance_relative_to_throat': self.global_balance_relative_to_throat,
      'outlet_axial_mach_by_annulus': self.outlet_axial_mach_by_annulus,
      'max_wall_normal_velocity_fraction': self.max_wall_normal_velocity_fraction,
      'wall_slip_flux_enforced_with_reflected_ghost_state': True,
      'source_output_match_verified': False,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####


  @classmethod
  def _from_assembly(
    cls,
    values: dict[str, object],
  ) -> AxisymmetricNozzleEulerResidual:
    """Build from the canonical evaluator's single validated assembly."""

    residual = object.__new__(cls)
    for name, value in values.items():
      object.__setattr__(residual, name, value)
    ####
    return residual
  ####
####


@dataclass(frozen=True, slots=True)
class AxisymmetricNozzleEulerSolveRequest:
  """Exact geometry, sonic state, mesh, and numerical controls for one solve.

  Interior dissipation scaling is an experimental solver control. Values below
  one are not an accepted production flux scheme.
  """

  contour: AxisymmetricNozzleContour
  gas: CaloricallyPerfectGas
  total_pressure_Pa: float
  total_temperature_K: float
  x_edges_m: tuple[float, ...]
  radial_face_fractions: tuple[float, ...]
  initial_conservative_states_by_axial_radial_cell: tuple[ConservativeState, ...] | None = None
  cfl_number: float = 0.2
  max_iterations: int = 4000
  normalized_field_tolerance: float = 1.0e-6
  global_balance_tolerance: float = 1.0e-6
  interior_rusanov_dissipation_scale: float = 1.0
  interior_reconstruction: AxisymmetricNozzleInteriorReconstruction = (
    AxisymmetricNozzleInteriorReconstruction.PIECEWISE_CONSTANT
  )
  pseudo_time_update: AxisymmetricNozzlePseudoTimeUpdate = (
    AxisymmetricNozzlePseudoTimeUpdate.LOCAL_EXPLICIT
  )
  outlet_trace_policy: AxisymmetricNozzleOutletTracePolicy = (
    AxisymmetricNozzleOutletTracePolicy.RECONSTRUCTED
  )
  wall_trace_policy: AxisymmetricNozzleWallTracePolicy = (
    AxisymmetricNozzleWallTracePolicy.CELL_AVERAGE
  )

  def __post_init__(self) -> None:
    if not isinstance(self.contour, AxisymmetricNozzleContour):
      raise TypeError('contour must be an AxisymmetricNozzleContour')
    ####
    if not isinstance(self.gas, CaloricallyPerfectGas):
      raise TypeError('gas must be a CaloricallyPerfectGas')
    ####
    pressure = float(self.total_pressure_Pa)
    temperature = float(self.total_temperature_K)
    cfl = float(self.cfl_number)
    dissipation_scale = _validate_interior_rusanov_dissipation_scale(
      self.interior_rusanov_dissipation_scale
    )
    reconstruction = _validate_interior_reconstruction(self.interior_reconstruction)
    pseudo_time_update = _validate_pseudo_time_update(self.pseudo_time_update)
    outlet_trace_policy = _validate_outlet_trace_policy(self.outlet_trace_policy)
    wall_trace_policy = _validate_wall_trace_policy(self.wall_trace_policy)
    if not isfinite(pressure) or pressure <= 0.0:
      raise ValueError('total_pressure_Pa must be finite and positive')
    ####
    if not isfinite(temperature) or temperature <= 0.0:
      raise ValueError('total_temperature_K must be finite and positive')
    ####
    if not isfinite(cfl) or cfl <= 0.0 or cfl >= 1.0:
      raise ValueError('cfl_number must be finite and between zero and one')
    ####
    if isinstance(self.max_iterations, bool) or not isinstance(self.max_iterations, int) or self.max_iterations < 0:
      raise ValueError('max_iterations must be a nonnegative integer')
    ####
    x_edges = _validate_edges(self.x_edges_m, 'x_edges_m')
    if x_edges[0] != self.contour.throat_station_m or x_edges[-1] != self.contour.exit_station_m:
      raise ValueError('x_edges_m must use exact contour throat and exit stations')
    ####
    fractions = _validate_radial_fractions(self.radial_face_fractions)
    tolerances = (
      float(self.normalized_field_tolerance),
      float(self.global_balance_tolerance),
    )
    if any(not isfinite(value) or value <= 0.0 for value in tolerances):
      raise ValueError('all solve tolerances must be finite and positive')
    ####
    cell_count = (len(x_edges) - 1) * (len(fractions) - 1)
    if self.initial_conservative_states_by_axial_radial_cell is None:
      initial_states = None
    else:
      initial_states = tuple(
        tuple(float(value) for value in state)
        for state in self.initial_conservative_states_by_axial_radial_cell
      )
      if len(initial_states) != cell_count:
        raise ValueError('initial state count must match the body-fitted nozzle mesh')
      ####
      for state in initial_states:
        _state_thermodynamics(state, self.gas.gamma)
      ####
    ####
    object.__setattr__(self, 'total_pressure_Pa', pressure)
    object.__setattr__(self, 'total_temperature_K', temperature)
    object.__setattr__(self, 'x_edges_m', x_edges)
    object.__setattr__(self, 'radial_face_fractions', fractions)
    object.__setattr__(self, 'cfl_number', cfl)
    object.__setattr__(self, 'normalized_field_tolerance', tolerances[0])
    object.__setattr__(self, 'global_balance_tolerance', tolerances[1])
    object.__setattr__(self, 'interior_rusanov_dissipation_scale', dissipation_scale)
    object.__setattr__(self, 'interior_reconstruction', reconstruction)
    object.__setattr__(self, 'pseudo_time_update', pseudo_time_update)
    object.__setattr__(self, 'outlet_trace_policy', outlet_trace_policy)
    object.__setattr__(self, 'wall_trace_policy', wall_trace_policy)
    object.__setattr__(self, 'initial_conservative_states_by_axial_radial_cell', initial_states)
  ####

  @property
  def throat_boundary(self) -> AxisymmetricNozzleThroatBoundary:
    return build_axisymmetric_nozzle_throat_boundary(
      contour=self.contour,
      gas=self.gas,
      total_pressure_Pa=self.total_pressure_Pa,
      total_temperature_K=self.total_temperature_K,
      radial_face_fractions=self.radial_face_fractions,
    )
  ####

  def as_report(self) -> dict[str, object]:
    report: dict[str, object] = {
      'model': 'axisymmetric-nozzle-euler-solve-request-v1',
      'contour_fingerprint': self.contour.geometry_fingerprint,
      'gas': self.gas.model_dump(mode='json'),
      'total_pressure_Pa': self.total_pressure_Pa,
      'total_temperature_K': self.total_temperature_K,
      'x_edges_m': self.x_edges_m,
      'radial_face_fractions': self.radial_face_fractions,
      'initial_conservative_states_by_axial_radial_cell': (
        self.initial_conservative_states_by_axial_radial_cell
      ),
      'cfl_number': self.cfl_number,
      'max_iterations': self.max_iterations,
      'normalized_field_tolerance': self.normalized_field_tolerance,
      'global_balance_tolerance': self.global_balance_tolerance,
      'interior_rusanov_dissipation_scale': self.interior_rusanov_dissipation_scale,
      'interior_reconstruction': self.interior_reconstruction.value,
      'interior_flux_scheme': _interior_flux_scheme(self.interior_reconstruction),
    }
    if self.pseudo_time_update is not AxisymmetricNozzlePseudoTimeUpdate.LOCAL_EXPLICIT:
      report['pseudo_time_update'] = self.pseudo_time_update.value
    ####
    if self.outlet_trace_policy is not AxisymmetricNozzleOutletTracePolicy.RECONSTRUCTED:
      report['outlet_trace_policy'] = self.outlet_trace_policy.value
    ####
    if self.wall_trace_policy is not AxisymmetricNozzleWallTracePolicy.CELL_AVERAGE:
      report['wall_trace_policy'] = self.wall_trace_policy.value
    ####
    return report
  ####
####


class AxisymmetricNozzleEulerSolveStatus(str, Enum):
  CONVERGED_LOCAL = 'converged-local-nozzle-euler'
  MAX_ITERATIONS = 'maximum-iterations'
  POSITIVITY_FAILURE = 'positivity-failure'
  NON_SUPERSONIC_EXIT = 'non-supersonic-exit'
  RESIDUAL_STAGNATION = 'global-residual-stagnation'
####


@dataclass(frozen=True, slots=True)
class AxisymmetricNozzleEulerSolveResult:
  """Research nozzle field plus numerical and physical diagnostic gates."""

  request: AxisymmetricNozzleEulerSolveRequest
  throat_boundary: AxisymmetricNozzleThroatBoundary
  status: AxisymmetricNozzleEulerSolveStatus
  iteration_count: int
  residual_history: tuple[float, ...]
  normalized_field_residual: float
  global_balance_relative_residual: float
  max_wall_normal_velocity_fraction: float
  minimum_outlet_axial_mach: float
  maximum_relative_entropy_parameter_deviation: float
  final_residual: AxisymmetricNozzleEulerResidual
  positivity_backtrack_count: int
  quasi1d_seed_fingerprint: str | None
  normalized_field_residual_history: tuple[float, ...] = ()
  global_balance_relative_residual_history: tuple[float, ...] = ()
  global_residual_backtrack_count: int = 0
  production_claim_allowed: bool = False
  global_coupling_verified: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.request, AxisymmetricNozzleEulerSolveRequest):
      raise TypeError('request must be an AxisymmetricNozzleEulerSolveRequest')
    ####
    if not isinstance(self.throat_boundary, AxisymmetricNozzleThroatBoundary):
      raise TypeError('throat_boundary must be an AxisymmetricNozzleThroatBoundary')
    ####
    if not isinstance(self.status, AxisymmetricNozzleEulerSolveStatus):
      raise TypeError('status must be an AxisymmetricNozzleEulerSolveStatus')
    ####
    if self.throat_boundary != self.request.throat_boundary:
      raise ValueError('result throat boundary must replay from the exact request')
    ####
    if isinstance(self.iteration_count, bool) or not isinstance(self.iteration_count, int) or self.iteration_count < 0:
      raise ValueError('iteration_count must be a nonnegative integer')
    ####
    history = tuple(float(value) for value in self.residual_history)
    if len(history) != self.iteration_count + 1 or any(not isfinite(value) or value < 0.0 for value in history):
      raise ValueError('residual_history must retain finite nonnegative values per iteration')
    ####
    field_history = tuple(
      float(value) for value in self.normalized_field_residual_history
    )
    balance_history = tuple(
      float(value) for value in self.global_balance_relative_residual_history
    )
    if bool(field_history) != bool(balance_history):
      raise ValueError('component residual histories must be supplied together')
    ####
    if field_history and (
      len(field_history) != len(history)
      or len(balance_history) != len(history)
      or any(not isfinite(value) or value < 0.0 for value in field_history)
      or any(not isfinite(value) or value < 0.0 for value in balance_history)
    ):
      raise ValueError('component residual histories must align and be finite nonnegative values')
    ####
    replay = evaluate_axisymmetric_nozzle_euler_residual(
      contour=self.request.contour,
      throat_boundary=self.throat_boundary,
      x_edges_m=self.request.x_edges_m,
      radial_face_fractions=self.request.radial_face_fractions,
      conservative_states_by_axial_radial_cell=(
        self.final_residual.conservative_states_by_axial_radial_cell
      ),
      interior_rusanov_dissipation_scale=(
        self.request.interior_rusanov_dissipation_scale
      ),
      interior_reconstruction=self.request.interior_reconstruction,
      outlet_trace_policy=self.request.outlet_trace_policy,
      wall_trace_policy=self.request.wall_trace_policy,
    )
    if replay != self.final_residual:
      raise ValueError('final residual must replay from the exact retained nozzle field')
    ####
    expected_metrics = (
      (_normalized_nozzle_residual(self.final_residual), self.normalized_field_residual),
      (self.final_residual.global_balance_relative_to_throat, self.global_balance_relative_residual),
      (self.final_residual.max_wall_normal_velocity_fraction, self.max_wall_normal_velocity_fraction),
      (min(self.final_residual.outlet_axial_mach_by_annulus), self.minimum_outlet_axial_mach),
      (_maximum_entropy_parameter_deviation(self.final_residual), self.maximum_relative_entropy_parameter_deviation),
    )
    if any(not _close_metric(expected, actual) for expected, actual in expected_metrics):
      raise ValueError('reported nozzle solve diagnostics must replay from the retained field')
    ####
    if self.positivity_backtrack_count < 0:
      raise ValueError('positivity_backtrack_count must be nonnegative')
    ####
    if (
      isinstance(self.global_residual_backtrack_count, bool)
      or not isinstance(self.global_residual_backtrack_count, int)
      or self.global_residual_backtrack_count < 0
    ):
      raise ValueError('global_residual_backtrack_count must be a nonnegative integer')
    ####
    if self.production_claim_allowed or self.global_coupling_verified:
      raise ValueError('local nozzle Euler results cannot promote plume claims')
    ####
    if self.status is AxisymmetricNozzleEulerSolveStatus.CONVERGED_LOCAL and not (
      self.normalized_field_residual <= self.request.normalized_field_tolerance
      and self.global_balance_relative_residual <= self.request.global_balance_tolerance
      and self.minimum_outlet_axial_mach > 1.0
    ):
      raise ValueError('converged status requires all local numerical boundary gates')
    ####
    object.__setattr__(self, 'residual_history', history)
    object.__setattr__(self, 'normalized_field_residual_history', field_history)
    object.__setattr__(
      self,
      'global_balance_relative_residual_history',
      balance_history,
    )
  ####

  @property
  def converged(self) -> bool:
    return self.status is AxisymmetricNozzleEulerSolveStatus.CONVERGED_LOCAL
  ####

  @property
  def max_wall_flux_trace_normal_velocity_fraction(self) -> float:
    return self.final_residual.max_wall_trace_normal_velocity_fraction
  ####

  @property
  def solution_fingerprint(self) -> str:
    payload = dumps(
      {
        'request': self.request.as_report(),
        'throat_boundary_fingerprint': self.throat_boundary.boundary_fingerprint,
        'conservative_states': self.final_residual.conservative_states_by_axial_radial_cell,
        'status': self.status.value,
      },
      sort_keys=True,
      separators=(',', ':'),
      allow_nan=False,
    ).encode('utf-8')
    return sha256(payload).hexdigest()
  ####

  def to_exit_source_profile(self) -> MocEulerSourceBoundaryProfile:
    """Expose converged supersonic exit annulus states through the existing handoff."""

    if not self.converged:
      raise ValueError('exit profile requires a converged local nozzle Euler solve')
    ####
    if self.minimum_outlet_axial_mach <= 1.0:
      raise ValueError('exit profile requires a strictly supersonic state in every annulus')
    ####
    radial_count = len(self.request.radial_face_fractions) - 1
    states = self.final_residual.conservative_states_by_axial_radial_cell[-radial_count:]
    edges = self.final_residual.radial_face_edges_by_axial_station_m[-1]
    areas = tuple(
      pi * (right * right - left * left)
      for left, right in zip(edges, edges[1:])
    )
    fluxes = tuple(
      _physical_normal_flux(state, self.request.gas.gamma, 1.0, 0.0)[0]
      for state in states
    )
    integrated_flux: EulerFlux = tuple(
      fsum(flux[component] * area for flux, area in zip(fluxes, areas, strict=True))
      for component in range(4)
    )  # type: ignore[assignment]
    return MocEulerSourceBoundaryProfile(
      source_solver_id='axisymmetric-nozzle-euler-cell-average-exit-v1',
      source_result_fingerprint=self.solution_fingerprint,
      equation_of_state_id=_EOS_ID,
      geometry=MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL,
      x_station_m=self.request.contour.exit_station_m,
      transverse_face_edges_m=edges,
      conservative_states_by_face=states,
      gamma_by_face=tuple(self.request.gas.gamma for _ in states),
      gas_constant_J_kgK_by_face=tuple(
        self.request.gas.specific_gas_constant_JpkgK for _ in states
      ),
      reported_integrated_fluxes=integrated_flux,
    )
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-nozzle-body-fitted-euler-pseudo-time-v1',
      'solution_fingerprint': self.solution_fingerprint,
      'status': self.status.value,
      'converged': self.converged,
      'pseudo_time_update': self.request.pseudo_time_update.value,
      'iteration_count': self.iteration_count,
      'residual_history': self.residual_history,
      'global_residual_backtrack_count': self.global_residual_backtrack_count,
      'normalized_field_residual': self.normalized_field_residual,
      'global_balance_relative_residual': self.global_balance_relative_residual,
      'max_wall_normal_velocity_fraction': self.max_wall_normal_velocity_fraction,
      'max_wall_flux_trace_normal_velocity_fraction': (
        self.max_wall_flux_trace_normal_velocity_fraction
      ),
      'wall_trace_policy': self.request.wall_trace_policy.value,
      'minimum_outlet_axial_mach': self.minimum_outlet_axial_mach,
      'maximum_relative_entropy_parameter_deviation': (
        self.maximum_relative_entropy_parameter_deviation
      ),
      'positivity_backtrack_count': self.positivity_backtrack_count,
      'quasi1d_seed_fingerprint': self.quasi1d_seed_fingerprint,
      'final_residual': self.final_residual.as_report(),
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def solve_axisymmetric_nozzle_euler(
  request: AxisymmetricNozzleEulerSolveRequest,
) -> AxisymmetricNozzleEulerSolveResult:
  """Reduce the fixed-contour steady Euler residual with local pseudo-time steps."""

  if not isinstance(request, AxisymmetricNozzleEulerSolveRequest):
    raise TypeError('request must be an AxisymmetricNozzleEulerSolveRequest')
  ####
  throat = request.throat_boundary
  seed_fingerprint: str | None = None
  if request.initial_conservative_states_by_axial_radial_cell is None:
    states, seed_fingerprint = _quasi1d_initial_states(request, throat)
  else:
    states = request.initial_conservative_states_by_axial_radial_cell
  ####

  history: list[float] = []
  field_history: list[float] = []
  balance_history: list[float] = []
  global_residual_backtracks = 0
  backtracks = 0
  final = evaluate_axisymmetric_nozzle_euler_residual(
    contour=request.contour,
    throat_boundary=throat,
    x_edges_m=request.x_edges_m,
    radial_face_fractions=request.radial_face_fractions,
    conservative_states_by_axial_radial_cell=states,
    interior_rusanov_dissipation_scale=(
      request.interior_rusanov_dissipation_scale
    ),
    interior_reconstruction=request.interior_reconstruction,
    outlet_trace_policy=request.outlet_trace_policy,
    wall_trace_policy=request.wall_trace_policy,
  )
  status = AxisymmetricNozzleEulerSolveStatus.MAX_ITERATIONS
  iteration_count = 0
  for iteration in range(request.max_iterations + 1):
    final = evaluate_axisymmetric_nozzle_euler_residual(
      contour=request.contour,
      throat_boundary=throat,
      x_edges_m=request.x_edges_m,
      radial_face_fractions=request.radial_face_fractions,
      conservative_states_by_axial_radial_cell=states,
      interior_rusanov_dissipation_scale=(
        request.interior_rusanov_dissipation_scale
      ),
      interior_reconstruction=request.interior_reconstruction,
      outlet_trace_policy=request.outlet_trace_policy,
      wall_trace_policy=request.wall_trace_policy,
    )
    field_residual = _normalized_nozzle_residual(final)
    balance_residual = final.global_balance_relative_to_throat
    combined = max(field_residual, balance_residual)
    normalized_field_merit = field_residual / request.normalized_field_tolerance
    normalized_balance_merit = balance_residual / request.global_balance_tolerance
    if request.pseudo_time_update is (
      AxisymmetricNozzlePseudoTimeUpdate.GLOBAL_L2_RESIDUAL_BACKTRACKING
    ):
      line_search_merit = sqrt(
        normalized_field_merit**2 + normalized_balance_merit**2
      )
    else:
      line_search_merit = max(normalized_field_merit, normalized_balance_merit)
    ####
    history.append(combined)
    field_history.append(field_residual)
    balance_history.append(balance_residual)
    minimum_exit_mach = min(final.outlet_axial_mach_by_annulus)
    if (
      field_residual <= request.normalized_field_tolerance
      and final.global_balance_relative_to_throat <= request.global_balance_tolerance
      and minimum_exit_mach > 1.0
    ):
      status = AxisymmetricNozzleEulerSolveStatus.CONVERGED_LOCAL
      iteration_count = iteration
      break
    ####
    if iteration == request.max_iterations:
      iteration_count = iteration
      status = (
        AxisymmetricNozzleEulerSolveStatus.NON_SUPERSONIC_EXIT
        if minimum_exit_mach <= 1.0
        else AxisymmetricNozzleEulerSolveStatus.MAX_ITERATIONS
      )
      break
    ####

    candidate: list[ConservativeState] = list(states)
    failed = False
    axial_count = len(request.x_edges_m) - 1
    radial_count = len(request.radial_face_fractions) - 1
    radial_edges = final.radial_face_edges_by_axial_station_m
    wall_panels = build_axisymmetric_nozzle_wall_panels(
      request.contour,
      x_stations_m=request.x_edges_m,
    )
    for i in range(axial_count):
      for j in range(radial_count):
        index = i * radial_count + j
        state = states[index]
        _conserved, velocity_x, velocity_r, _pressure, sound_speed, _energy = (
          _state_thermodynamics(state, request.gas.gamma)
        )
        volume = final.cell_volumes_m3_by_axial_radial_index[i][j]
        left_area = pi * (radial_edges[i][j + 1] ** 2 - radial_edges[i][j] ** 2)
        right_area = pi * (radial_edges[i + 1][j + 1] ** 2 - radial_edges[i + 1][j] ** 2)
        wave_sum = (left_area + right_area) * (abs(velocity_x) + sound_speed)
        for face_index in (j, j + 1):
          face_area, normal_x, normal_r = _radial_face_geometry(
            i=i,
            face_index=face_index,
            radial_count=radial_count,
            x_edges=request.x_edges_m,
            radial_edges=radial_edges,
            wall_panel=wall_panels[i],
          )
          normal_speed = abs(velocity_x * normal_x + velocity_r * normal_r) + sound_speed
          wave_sum += face_area * normal_speed
        ####
        dt = request.cfl_number * volume / max(wave_sum, 1.0e-30)
        residual_state = final.cell_residuals_by_axial_radial_index[i][j]
        factor = 1.0
        accepted = False
        while factor >= 1.0e-8:
          trial = tuple(
            state[k] - factor * dt * residual_state[k]
            for k in range(4)
          )
          try:
            _state_thermodynamics(trial, request.gas.gamma)
          except ValueError:
            factor *= 0.5
            backtracks += 1
            continue
          ####
          candidate[index] = trial  # type: ignore[assignment]
          accepted = True
          break
        ####
        if not accepted:
          failed = True
          break
        ####
      ####
      if failed:
        break
      ####
    ####
    if failed:
      status = AxisymmetricNozzleEulerSolveStatus.POSITIVITY_FAILURE
      iteration_count = iteration
      break
    ####
    candidate_states = tuple(candidate)
    if request.pseudo_time_update in (
      AxisymmetricNozzlePseudoTimeUpdate.GLOBAL_RESIDUAL_BACKTRACKING,
      AxisymmetricNozzlePseudoTimeUpdate.GLOBAL_L2_RESIDUAL_BACKTRACKING,
    ):
      accepted = False
      global_factor = 1.0
      for _ in range(9):
        trial_states: list[ConservativeState] = []
        trial_is_physical = True
        for state, candidate_state in zip(
          states,
          candidate_states,
          strict=True,
        ):
          trial = tuple(
            state[component]
            + global_factor * (candidate_state[component] - state[component])
            for component in range(4)
          )
          try:
            _state_thermodynamics(trial, request.gas.gamma)
          except ValueError:
            trial_is_physical = False
            break
          ####
          trial_states.append(trial)  # type: ignore[arg-type]
        ####
        if trial_is_physical:
          trial_residual = evaluate_axisymmetric_nozzle_euler_residual(
            contour=request.contour,
            throat_boundary=throat,
            x_edges_m=request.x_edges_m,
            radial_face_fractions=request.radial_face_fractions,
            conservative_states_by_axial_radial_cell=tuple(trial_states),
            interior_rusanov_dissipation_scale=(
              request.interior_rusanov_dissipation_scale
            ),
            interior_reconstruction=request.interior_reconstruction,
            outlet_trace_policy=request.outlet_trace_policy,
            wall_trace_policy=request.wall_trace_policy,
          )
          trial_field = _normalized_nozzle_residual(trial_residual)
          trial_balance = trial_residual.global_balance_relative_to_throat
          normalized_trial_field = (
            trial_field / request.normalized_field_tolerance
          )
          normalized_trial_balance = (
            trial_balance / request.global_balance_tolerance
          )
          if request.pseudo_time_update is (
            AxisymmetricNozzlePseudoTimeUpdate.GLOBAL_L2_RESIDUAL_BACKTRACKING
          ):
            trial_merit = sqrt(
              normalized_trial_field**2 + normalized_trial_balance**2
            )
          else:
            trial_merit = max(normalized_trial_field, normalized_trial_balance)
          ####
          if trial_merit < line_search_merit:
            states = tuple(trial_states)
            accepted = True
            break
          ####
        ####
        global_residual_backtracks += 1
        global_factor *= 0.5
      ####
      if not accepted:
        status = AxisymmetricNozzleEulerSolveStatus.RESIDUAL_STAGNATION
        iteration_count = iteration
        break
      ####
    else:
      states = candidate_states
    ####
  ####

  final = evaluate_axisymmetric_nozzle_euler_residual(
    contour=request.contour,
    throat_boundary=throat,
    x_edges_m=request.x_edges_m,
    radial_face_fractions=request.radial_face_fractions,
    conservative_states_by_axial_radial_cell=states,
    interior_rusanov_dissipation_scale=(
      request.interior_rusanov_dissipation_scale
    ),
    interior_reconstruction=request.interior_reconstruction,
    outlet_trace_policy=request.outlet_trace_policy,
    wall_trace_policy=request.wall_trace_policy,
  )
  return AxisymmetricNozzleEulerSolveResult(
    request=request,
    throat_boundary=throat,
    status=status,
    iteration_count=iteration_count,
    residual_history=tuple(history),
    normalized_field_residual=_normalized_nozzle_residual(final),
    global_balance_relative_residual=final.global_balance_relative_to_throat,
    max_wall_normal_velocity_fraction=final.max_wall_normal_velocity_fraction,
    minimum_outlet_axial_mach=min(final.outlet_axial_mach_by_annulus),
    maximum_relative_entropy_parameter_deviation=(
      _maximum_entropy_parameter_deviation(final)
    ),
    final_residual=final,
    positivity_backtrack_count=backtracks,
    quasi1d_seed_fingerprint=seed_fingerprint,
    normalized_field_residual_history=tuple(field_history),
    global_balance_relative_residual_history=tuple(balance_history),
    global_residual_backtrack_count=global_residual_backtracks,
  )
####


def evaluate_axisymmetric_nozzle_euler_residual(
  *,
  contour: AxisymmetricNozzleContour,
  throat_boundary: AxisymmetricNozzleThroatBoundary,
  x_edges_m: Sequence[float],
  radial_face_fractions: Sequence[float],
  conservative_states_by_axial_radial_cell: Sequence[Sequence[float]],
  interior_rusanov_dissipation_scale: float = 1.0,
  interior_reconstruction: AxisymmetricNozzleInteriorReconstruction | str = (
    AxisymmetricNozzleInteriorReconstruction.PIECEWISE_CONSTANT
  ),
  outlet_trace_policy: AxisymmetricNozzleOutletTracePolicy | str = (
    AxisymmetricNozzleOutletTracePolicy.RECONSTRUCTED
  ),
  wall_trace_policy: AxisymmetricNozzleWallTracePolicy | str = (
    AxisymmetricNozzleWallTracePolicy.CELL_AVERAGE
  ),
) -> AxisymmetricNozzleEulerResidual:
  """Evaluate the steady Euler residual on the exact contoured wall mesh."""

  if not isinstance(contour, AxisymmetricNozzleContour):
    raise TypeError('contour must be an AxisymmetricNozzleContour')
  ####
  if not isinstance(throat_boundary, AxisymmetricNozzleThroatBoundary):
    raise TypeError('throat_boundary must be an AxisymmetricNozzleThroatBoundary')
  ####
  x_edges = _validate_edges(x_edges_m, 'x_edges_m')
  fractions = _validate_radial_fractions(radial_face_fractions)
  dissipation_scale = _validate_interior_rusanov_dissipation_scale(
    interior_rusanov_dissipation_scale
  )
  reconstruction = _validate_interior_reconstruction(interior_reconstruction)
  outlet_policy = _validate_outlet_trace_policy(outlet_trace_policy)
  wall_policy = _validate_wall_trace_policy(wall_trace_policy)
  states = tuple(tuple(float(value) for value in state) for state in conservative_states_by_axial_radial_cell)
  computed = _assemble_nozzle_residual(
    contour=contour,
    throat_boundary=throat_boundary,
    x_edges=x_edges,
    radial_fractions=fractions,
    states=states,
    interior_rusanov_dissipation_scale=dissipation_scale,
    interior_reconstruction=reconstruction,
    outlet_trace_policy=outlet_policy,
    wall_trace_policy=wall_policy,
  )
  return AxisymmetricNozzleEulerResidual._from_assembly({
    'contour': contour,
    'throat_boundary': throat_boundary,
    'x_edges_m': x_edges,
    'radial_face_fractions': fractions,
    'conservative_states_by_axial_radial_cell': states,
    'interior_rusanov_dissipation_scale': dissipation_scale,
    'interior_reconstruction': reconstruction,
    'outlet_trace_policy': outlet_policy,
    'wall_trace_policy': wall_policy,
    'source_output_match_verified': False,
    'global_coupling_verified': False,
    'production_claim_allowed': False,
    **computed,
  })
####


def _assemble_nozzle_residual(
  *,
  contour: AxisymmetricNozzleContour,
  throat_boundary: AxisymmetricNozzleThroatBoundary,
  x_edges: tuple[float, ...],
  radial_fractions: tuple[float, ...],
  states: tuple[ConservativeState, ...],
  interior_rusanov_dissipation_scale: float,
  interior_reconstruction: AxisymmetricNozzleInteriorReconstruction,
  outlet_trace_policy: AxisymmetricNozzleOutletTracePolicy,
  wall_trace_policy: AxisymmetricNozzleWallTracePolicy,
) -> dict[str, object]:
  if contour.geometry_fingerprint != throat_boundary.contour_fingerprint:
    raise ValueError('throat boundary must bind the exact nozzle contour')
  ####
  if x_edges[0] != contour.throat_station_m or x_edges[-1] != contour.exit_station_m:
    raise ValueError('nozzle mesh must use exact contour throat and exit stations')
  ####
  if throat_boundary.x_station_m != x_edges[0]:
    raise ValueError('sonic throat boundary must match the first axial station')
  ####
  if throat_boundary.radial_face_edges_m != tuple(
    fraction * contour.throat_radius_m for fraction in radial_fractions
  ):
    raise ValueError('throat boundary annuli must match the requested radial fractions')
  ####
  axial_count = len(x_edges) - 1
  radial_count = len(radial_fractions) - 1
  if len(states) != axial_count * radial_count:
    raise ValueError('conservative state count must match the nozzle mesh')
  ####
  gamma = throat_boundary.gamma
  for state in states:
    _state_thermodynamics(state, gamma)
  ####

  wall_radii = tuple(contour.sample(x).wall_radius_m for x in x_edges)
  radial_edges = tuple(
    tuple(fraction * radius for fraction in radial_fractions)
    for radius in wall_radii
  )
  annular_areas = tuple(
    tuple(
      pi * (row[j + 1] ** 2 - row[j] ** 2)
      for j in range(radial_count)
    )
    for row in radial_edges
  )

  def cell(i: int, j: int) -> ConservativeState:
    return states[i * radial_count + j]
  ####

  reconstructions = None
  positivity_limited_cell_count = 0
  reconstruction_centers = None
  reference_entropy_parameter = None
  if interior_reconstruction is AxisymmetricNozzleInteriorReconstruction.LOG_ENTROPY_PARAMETER_MINMOD:
    reconstructions, positivity_limited_cell_count = _build_entropy_parameter_reconstruction(
      throat_boundary=throat_boundary,
      x_edges=x_edges,
      radial_edges=radial_edges,
      states=states,
    )
    reconstruction_centers = _nozzle_cell_centroids(x_edges, radial_edges)
    reference_state = throat_boundary.conservative_states_by_annulus[0]
    reference_pressure = _state_thermodynamics(reference_state, gamma)[3]
    reference_entropy_parameter = reference_pressure / reference_state[0] ** gamma
  ####

  def reconstructed(i: int, j: int, x: float, radius: float) -> ConservativeState:
    if reconstructions is None or reconstruction_centers is None or reference_entropy_parameter is None:
      return cell(i, j)
    ####
    center_x, center_radius = reconstruction_centers[i][j]
    return _reconstructed_state(
      reconstructions[i * radial_count + j],
      x_m=x,
      radius_m=radius,
      center_x_m=center_x,
      center_radius_m=center_radius,
      gamma=gamma,
      reference_entropy_parameter=reference_entropy_parameter,
    )
  ####

  gauss = (
    0.5 - 0.5 / sqrt(3.0),
    0.5 + 0.5 / sqrt(3.0),
  )

  axial_fluxes: list[list[EulerFlux]] = [
    [_ZERO_FLUX for _ in range(radial_count)]
    for _ in range(axial_count + 1)
  ]
  for j in range(radial_count):
    # Treat the declared sonic throat as the exact source plane. A Rusanov
    # flux against the first cell can alter injected mass and energy while
    # leaving the outlet-to-inlet numerical balance deceptively small.
    axial_fluxes[0][j] = _physical_normal_flux(
      throat_boundary.conservative_states_by_annulus[j], gamma, 1.0, 0.0
    )[0]
    for face in range(1, axial_count):
      if reconstructions is None:
        axial_fluxes[face][j] = _scaled_rusanov_normal_flux(
          cell(face - 1, j),
          cell(face, j),
          gamma,
          1.0,
          0.0,
          interior_rusanov_dissipation_scale,
        )
      else:
        lower = radial_edges[face][j]
        upper = radial_edges[face][j + 1]
        weighted = [0.0, 0.0, 0.0, 0.0]
        weight_sum = 0.0
        for point in gauss:
          radius = lower + point * (upper - lower)
          left_state = reconstructed(face - 1, j, x_edges[face], radius)
          right_state = reconstructed(face, j, x_edges[face], radius)
          flux = _scaled_rusanov_normal_flux(
            left_state,
            right_state,
            gamma,
            1.0,
            0.0,
            interior_rusanov_dissipation_scale,
          )
          weight = radius
          weight_sum += weight
          for component in range(4):
            weighted[component] += weight * flux[component]
          ####
        ####
        axial_fluxes[face][j] = tuple(
          value / weight_sum for value in weighted
        )  # type: ignore[assignment]
      ####
    ####
    if (
      reconstructions is None
      or outlet_trace_policy is AxisymmetricNozzleOutletTracePolicy.CELL_AVERAGE
    ):
      outlet_state = cell(axial_count - 1, j)
      axial_fluxes[-1][j] = _physical_normal_flux(outlet_state, gamma, 1.0, 0.0)[0]
    else:
      lower = radial_edges[-1][j]
      upper = radial_edges[-1][j + 1]
      weighted = [0.0, 0.0, 0.0, 0.0]
      weight_sum = 0.0
      for point in gauss:
        radius = lower + point * (upper - lower)
        outlet_state = reconstructed(axial_count - 1, j, x_edges[-1], radius)
        flux = _physical_normal_flux(outlet_state, gamma, 1.0, 0.0)[0]
        weight = radius
        weight_sum += weight
        for component in range(4):
          weighted[component] += weight * flux[component]
        ####
      ####
      axial_fluxes[-1][j] = tuple(
        value / weight_sum for value in weighted
      )  # type: ignore[assignment]
    ####
  ####

  integrated_axial_fluxes = tuple(
    tuple(
      tuple(
        axial_fluxes[face][j][component] * annular_areas[face][j]
        for component in range(4)
      )
      for j in range(radial_count)
    )
    for face in range(axial_count + 1)
  )

  radial_integrated_fluxes: list[list[EulerFlux]] = [
    [_ZERO_FLUX for _ in range(radial_count + 1)]
    for _ in range(axial_count)
  ]
  wall_panels = build_axisymmetric_nozzle_wall_panels(
    contour,
    x_stations_m=x_edges,
  )
  wall_results: list[AxisymmetricNozzleWallPanelResult] = []
  wall_numerical_fluxes: list[EulerFlux] = []
  wall_trace_max_normal_velocity_fractions: list[float] = []
  for i in range(axial_count):
    dx = x_edges[i + 1] - x_edges[i]
    row0 = radial_edges[i]
    row1 = radial_edges[i + 1]
    for j in range(1, radial_count):
      r0 = row0[j]
      r1 = row1[j]
      dr = r1 - r0
      length = sqrt(dx * dx + dr * dr)
      normal = (-dr / length, dx / length)
      area = pi * (r0 + r1) * length
      if reconstructions is None:
        flux = _scaled_rusanov_normal_flux(
          cell(i, j - 1),
          cell(i, j),
          gamma,
          *normal,
          interior_rusanov_dissipation_scale,
        )
      else:
        weighted = [0.0, 0.0, 0.0, 0.0]
        weight_sum = 0.0
        for point in gauss:
          x = x_edges[i] + point * dx
          radius = r0 + point * dr
          lower_state = reconstructed(i, j - 1, x, radius)
          upper_state = reconstructed(i, j, x, radius)
          face_flux = _scaled_rusanov_normal_flux(
            lower_state,
            upper_state,
            gamma,
            *normal,
            interior_rusanov_dissipation_scale,
          )
          weight = radius
          weight_sum += weight
          for component in range(4):
            weighted[component] += weight * face_flux[component]
          ####
        ####
        flux = tuple(value / weight_sum for value in weighted)  # type: ignore[assignment]
      ####
      radial_integrated_fluxes[i][j] = tuple(value * area for value in flux)  # type: ignore[assignment]
    ####
    wall_result = evaluate_axisymmetric_nozzle_wall_panel(
      wall_panels[i],
      interior_conservative_state=cell(i, radial_count - 1),
      gamma=gamma,
    )
    wall_results.append(wall_result)
    panel = wall_panels[i]
    if (
      reconstructions is None
      or wall_trace_policy is AxisymmetricNozzleWallTracePolicy.CELL_AVERAGE
    ):
      wall_state = cell(i, radial_count - 1)
      _conserved, velocity_x, velocity_r, _pressure, sound_speed, _energy = (
        _state_thermodynamics(wall_state, gamma)
      )
      normal_velocity = (
        velocity_x * panel.outward_normal[0]
        + velocity_r * panel.outward_normal[1]
      )
      wall_trace_max_normal_velocity_fractions.append(
        abs(normal_velocity) / sound_speed
      )
      wall_numerical_flux = _rusanov_nozzle_slip_wall_flux(
        wall_state,
        gamma,
        panel.outward_normal,
      )
      integrated_wall_flux = tuple(
        value * panel.surface_area_m2 for value in wall_numerical_flux
      )
    else:
      weighted_flux = [0.0, 0.0, 0.0, 0.0]
      maximum_normal_velocity_fraction = 0.0
      for point in gauss:
        x = panel.x_start_m + point * panel.delta_x_m
        radius = panel.radius_start_m + point * panel.delta_radius_m
        wall_state = reconstructed(i, radial_count - 1, x, radius)
        _conserved, velocity_x, velocity_r, _pressure, sound_speed, _energy = (
          _state_thermodynamics(wall_state, gamma)
        )
        normal_velocity = (
          velocity_x * panel.outward_normal[0]
          + velocity_r * panel.outward_normal[1]
        )
        maximum_normal_velocity_fraction = max(
          maximum_normal_velocity_fraction,
          abs(normal_velocity) / sound_speed,
        )
        wall_numerical_flux = _rusanov_nozzle_slip_wall_flux(
          wall_state,
          gamma,
          panel.outward_normal,
        )
        # The two-point rule uses weights 1/2 on [0, 1]; multiplying the
        # flux by pi * meridional_length * radius includes 2*pi*r geometry.
        differential_area_weight = pi * panel.meridional_length_m * radius
        for component in range(4):
          weighted_flux[component] += (
            wall_numerical_flux[component] * differential_area_weight
          )
        ####
      ####
      wall_trace_max_normal_velocity_fractions.append(
        maximum_normal_velocity_fraction
      )
      integrated_wall_flux = tuple(weighted_flux)
    ####
    wall_numerical_fluxes.append(integrated_wall_flux)  # type: ignore[arg-type]
    radial_integrated_fluxes[i][-1] = wall_numerical_fluxes[-1]
  ####

  retained_radial_integrated_fluxes = tuple(
    tuple(row) for row in radial_integrated_fluxes
  )

  volumes: list[list[float]] = []
  residuals: list[list[ConservativeState]] = []
  axial_divergence_integrals: list[list[EulerFlux]] = []
  radial_divergence_integrals: list[list[EulerFlux]] = []
  geometric_source_integrals: list[list[EulerFlux]] = []
  boundary_terms: list[list[float]] = [[] for _ in range(4)]
  inlet_terms: list[list[float]] = [[] for _ in range(4)]
  outlet_terms: list[list[float]] = [[] for _ in range(4)]
  wall_terms: list[list[float]] = [[] for _ in range(4)]
  geometric_terms: list[float] = []
  maxima = [0.0, 0.0, 0.0, 0.0]
  for j in range(radial_count):
    inlet_area = annular_areas[0][j]
    outlet_area = annular_areas[-1][j]
    for component in range(4):
      inlet_flux = axial_fluxes[0][j][component] * inlet_area
      outlet_flux = axial_fluxes[-1][j][component] * outlet_area
      inlet_terms[component].append(inlet_flux)
      outlet_terms[component].append(outlet_flux)
      boundary_terms[component].append(-inlet_flux)
      boundary_terms[component].append(outlet_flux)
    ####
  ####
  for wall_flux in wall_numerical_fluxes:
    for component in range(4):
      wall_terms[component].append(wall_flux[component])
      boundary_terms[component].append(wall_flux[component])
    ####
  ####

  for i in range(axial_count):
    dx = x_edges[i + 1] - x_edges[i]
    row0 = radial_edges[i]
    row1 = radial_edges[i + 1]
    volume_row: list[float] = []
    residual_row: list[ConservativeState] = []
    axial_divergence_row: list[EulerFlux] = []
    radial_divergence_row: list[EulerFlux] = []
    geometric_source_row: list[EulerFlux] = []
    for j in range(radial_count):
      inner0, inner1 = row0[j], row1[j]
      outer0, outer1 = row0[j + 1], row1[j + 1]
      volume = pi * dx / 3.0 * (
        outer0 * outer0 + outer0 * outer1 + outer1 * outer1
        - inner0 * inner0 - inner0 * inner1 - inner1 * inner1
      )
      if not isfinite(volume) or volume <= 0.0:
        raise ValueError('body-fitted nozzle mesh has a nonpositive cell volume')
      ####
      volume_row.append(volume)
      if reconstructions is None:
        pressure = _state_thermodynamics(cell(i, j), gamma)[3]
        geometric = pi * pressure * dx * ((outer0 - inner0) + (outer1 - inner1))
      else:
        source_integral = 0.0
        for axial_point in gauss:
          x = x_edges[i] + axial_point * dx
          inner = inner0 + axial_point * (inner1 - inner0)
          outer = outer0 + axial_point * (outer1 - outer0)
          for radial_point in gauss:
            radius = inner + radial_point * (outer - inner)
            source_state = reconstructed(i, j, x, radius)
            pressure = _state_thermodynamics(source_state, gamma)[3]
            source_integral += 0.25 * (outer - inner) * pressure
          ####
        ####
        geometric = 2.0 * pi * dx * source_integral
      ####
      geometric_terms.append(geometric)
      # Axisymmetric radial momentum source is integrated over every annulus.
      radial_source = geometric
      components = []
      axial_components = []
      radial_components = []
      source_components = []
      for component in range(4):
        axial_out = axial_fluxes[i + 1][j][component] * annular_areas[i + 1][j]
        axial_in = axial_fluxes[i][j][component] * annular_areas[i][j]
        radial_out = radial_integrated_fluxes[i][j + 1][component]
        radial_in = radial_integrated_fluxes[i][j][component]
        axial_divergence = axial_out - axial_in
        radial_divergence = radial_out - radial_in
        source = radial_source if component == 2 else 0.0
        axial_components.append(axial_divergence)
        radial_components.append(radial_divergence)
        source_components.append(source)
        value = (axial_divergence + radial_divergence - source) / volume
        components.append(value)
        maxima[component] = max(maxima[component], abs(value))
      ####
      residual_row.append(tuple(components))  # type: ignore[arg-type]
      axial_divergence_row.append(tuple(axial_components))  # type: ignore[arg-type]
      radial_divergence_row.append(tuple(radial_components))  # type: ignore[arg-type]
      geometric_source_row.append(tuple(source_components))  # type: ignore[arg-type]
    ####
    volumes.append(volume_row)
    residuals.append(residual_row)
    axial_divergence_integrals.append(axial_divergence_row)
    radial_divergence_integrals.append(radial_divergence_row)
    geometric_source_integrals.append(geometric_source_row)
  ####

  integrated_inlet_flux: EulerFlux = tuple(fsum(terms) for terms in inlet_terms)  # type: ignore[assignment]
  integrated_outlet_flux: EulerFlux = tuple(fsum(terms) for terms in outlet_terms)  # type: ignore[assignment]
  integrated_wall_numerical_flux: EulerFlux = tuple(fsum(terms) for terms in wall_terms)  # type: ignore[assignment]
  boundary_flux: EulerFlux = tuple(fsum(terms) for terms in boundary_terms)  # type: ignore[assignment]
  geometric_source: EulerFlux = (0.0, 0.0, fsum(geometric_terms), 0.0)
  global_balance: EulerFlux = tuple(
    boundary_flux[k] - geometric_source[k] for k in range(4)
  )  # type: ignore[assignment]
  relative_balance = max(
    abs(global_balance[k])
    / max(
      abs(throat_boundary.integrated_flux_by_component[k])
      + abs(boundary_flux[k])
      + abs(geometric_source[k]),
      1.0e-30,
    )
    for k in range(4)
  )
  return {
    'outlet_trace_policy': outlet_trace_policy,
    'wall_trace_policy': wall_trace_policy,
    'radial_face_edges_by_axial_station_m': radial_edges,
    'cell_volumes_m3_by_axial_radial_index': tuple(tuple(row) for row in volumes),
    'cell_residuals_by_axial_radial_index': tuple(tuple(row) for row in residuals),
    'cell_axial_flux_divergence_integral_by_axial_radial_index': tuple(
      tuple(row) for row in axial_divergence_integrals
    ),
    'cell_radial_flux_divergence_integral_by_axial_radial_index': tuple(
      tuple(row) for row in radial_divergence_integrals
    ),
    'cell_geometric_source_integral_by_axial_radial_index': tuple(
      tuple(row) for row in geometric_source_integrals
    ),
    'integrated_axial_flux_by_face_and_radial_cell': integrated_axial_fluxes,
    'integrated_radial_flux_by_axial_cell_and_face': (
      retained_radial_integrated_fluxes
    ),
    'wall_panel_results_by_axial_cell': tuple(wall_results),
    'wall_numerical_flux_by_axial_cell': tuple(wall_numerical_fluxes),
    'wall_trace_max_normal_velocity_fraction_by_axial_cell': tuple(
      wall_trace_max_normal_velocity_fractions
    ),
    'integrated_inlet_flux_by_component': integrated_inlet_flux,
    'integrated_outlet_flux_by_component': integrated_outlet_flux,
    'integrated_wall_numerical_flux_by_component': integrated_wall_numerical_flux,
    'integrated_boundary_flux_by_component': boundary_flux,
    'integrated_geometric_source_by_component': geometric_source,
    'integrated_global_balance_by_component': global_balance,
    'max_absolute_residual_by_component': tuple(maxima),
    'global_balance_relative_to_throat': relative_balance,
    'positivity_limited_cell_count': positivity_limited_cell_count,
  }
####


def _quasi1d_initial_states(
  request: AxisymmetricNozzleEulerSolveRequest,
  throat_boundary: AxisymmetricNozzleThroatBoundary,
) -> tuple[tuple[ConservativeState, ...], str]:
  centers = tuple(
    0.5 * (left + right)
    for left, right in zip(request.x_edges_m, request.x_edges_m[1:])
  )
  sample_x = tuple(sorted(set((*request.x_edges_m, *centers))))
  seed: AxisymmetricNozzleQuasi1DProfile = solve_axisymmetric_nozzle_quasi_1d(
    contour=request.contour,
    gas=request.gas,
    total_pressure_Pa=request.total_pressure_Pa,
    total_temperature_K=request.total_temperature_K,
    station_x_m=sample_x,
  )
  station_by_x = {station.x_m: station for station in seed.stations}
  states: list[ConservativeState] = []
  fractions = request.radial_face_fractions
  for i, x in enumerate(centers):
    station = station_by_x[x]
    wall = request.contour.sample(x)
    for j in range(len(fractions) - 1):
      fraction_inner = fractions[j]
      fraction_outer = fractions[j + 1]
      radial_centroid_fraction = (
        (2.0 / 3.0)
        * (fraction_outer**3 - fraction_inner**3)
        / (fraction_outer**2 - fraction_inner**2)
      )
      velocity_r = (
        station.axial_velocity_m_s
        * radial_centroid_fraction
        * wall.wall_slope_dr_dx
      )
      density = station.density_kg_m3
      velocity_x = station.axial_velocity_m_s
      energy = station.static_pressure_Pa / (request.gas.gamma - 1.0) + 0.5 * density * (
        velocity_x * velocity_x + velocity_r * velocity_r
      )
      states.append((
        density,
        density * velocity_x,
        density * velocity_r,
        energy,
      ))
    ####
  ####
  _ = throat_boundary
  return tuple(states), seed.profile_fingerprint
####


def _radial_face_geometry(
  *,
  i: int,
  face_index: int,
  radial_count: int,
  x_edges: tuple[float, ...],
  radial_edges: tuple[tuple[float, ...], ...],
  wall_panel: AxisymmetricNozzleWallPanel,
) -> tuple[float, float, float]:
  if face_index == 0:
    return 0.0, 0.0, -1.0
  ####
  if face_index == radial_count:
    panel = wall_panel
    return (
      panel.surface_area_m2,
      panel.outward_normal[0],
      panel.outward_normal[1],
    )
  ####
  x0 = x_edges[i]
  x1 = x_edges[i + 1]
  dx = x1 - x0
  r0 = radial_edges[i][face_index]
  r1 = radial_edges[i + 1][face_index]
  dr = r1 - r0
  length = sqrt(dx * dx + dr * dr)
  return pi * (r0 + r1) * length, -dr / length, dx / length
####


def _rusanov_nozzle_slip_wall_flux(
  state: Sequence[float],
  gamma: float,
  normal: tuple[float, float],
) -> EulerFlux:
  """Use a reflected ghost state to penalize normal velocity at the wall."""

  conserved, velocity_x, velocity_r, _pressure, _sound_speed, total_energy = (
    _state_thermodynamics(state, gamma)
  )
  normal_x, normal_r = normal
  normal_velocity = velocity_x * normal_x + velocity_r * normal_r
  ghost: ConservativeState = (
    conserved[0],
    conserved[0] * (velocity_x - 2.0 * normal_velocity * normal_x),
    conserved[0] * (velocity_r - 2.0 * normal_velocity * normal_r),
    total_energy,
  )
  flux = _rusanov_normal_flux(state, ghost, gamma, normal_x, normal_r)
  # Reflection gives identically zero mass and total-energy flux; enforce the
  # exact symmetry instead of retaining floating-point cancellation noise.
  return 0.0, flux[1], flux[2], 0.0
####


def _normalized_nozzle_residual(
  residual: AxisymmetricNozzleEulerResidual,
) -> float:
  gamma = residual.throat_boundary.gamma
  radial_count = len(residual.radial_face_fractions) - 1
  maximum = 0.0
  for i, row in enumerate(residual.cell_residuals_by_axial_radial_index):
    dx = residual.x_edges_m[i + 1] - residual.x_edges_m[i]
    for j, cell_residual in enumerate(row):
      state = residual.conservative_states_by_axial_radial_cell[
        i * radial_count + j
      ]
      _conserved, velocity_x, velocity_r, _pressure, sound_speed, _energy = (
        _state_thermodynamics(state, gamma)
      )
      inner_width = (
        residual.radial_face_edges_by_axial_station_m[i][j + 1]
        - residual.radial_face_edges_by_axial_station_m[i][j]
      )
      outer_width = (
        residual.radial_face_edges_by_axial_station_m[i + 1][j + 1]
        - residual.radial_face_edges_by_axial_station_m[i + 1][j]
      )
      length = min(dx, 0.5 * (inner_width + outer_width))
      speed = abs(velocity_x) + abs(velocity_r) + sound_speed
      density = state[0]
      scales = (
        density * speed / length,
        density * speed * speed / length,
        density * speed * speed / length,
        density * speed * speed * speed / length,
      )
      maximum = max(
        maximum,
        *(abs(value) / max(scale, 1.0e-30) for value, scale in zip(cell_residual, scales, strict=True)),
      )
    ####
  ####
  return maximum
####


def _maximum_entropy_parameter_deviation(
  residual: AxisymmetricNozzleEulerResidual,
) -> float:
  gamma = residual.throat_boundary.gamma
  throat_state = residual.throat_boundary.conservative_states_by_annulus[0]
  throat_pressure = _state_thermodynamics(throat_state, gamma)[3]
  throat_entropy_parameter = throat_pressure / throat_state[0] ** gamma
  return max(
    abs(
      _state_thermodynamics(state, gamma)[3] / state[0] ** gamma
      - throat_entropy_parameter
    )
    / throat_entropy_parameter
    for state in residual.conservative_states_by_axial_radial_cell
  )
####


def _close_metric(expected: float, actual: float) -> bool:
  return abs(expected - actual) <= max(1.0e-14, 2.0e-12 * max(abs(expected), abs(actual)))
####


def _validate_radial_fractions(values: Sequence[float]) -> tuple[float, ...]:
  fractions = tuple(float(value) for value in values)
  if len(fractions) < 2 or any(not isfinite(value) for value in fractions):
    raise ValueError('radial face fractions must contain at least two finite values')
  ####
  if fractions[0] != 0.0 or fractions[-1] != 1.0:
    raise ValueError('radial face fractions must span exact axis and wall endpoints')
  ####
  if any(right <= left for left, right in zip(fractions, fractions[1:])):
    raise ValueError('radial face fractions must be strictly increasing')
  ####
  return fractions
####


def _throat_boundary_fingerprint(
  *,
  contour_fingerprint: str,
  x_station_m: float,
  radial_face_edges_m: tuple[float, ...],
  conservative_states_by_annulus: tuple[ConservativeState, ...],
  gamma: float,
  gas_constant_J_kgK: float,
  total_pressure_Pa: float,
  total_temperature_K: float,
  integrated_flux_by_component: EulerFlux,
) -> str:
  payload = dumps(
    {
      'model': 'axisymmetric-nozzle-sonic-throat-boundary-v1',
      'contour_fingerprint': contour_fingerprint,
      'x_station_m': x_station_m,
      'radial_face_edges_m': radial_face_edges_m,
      'conservative_states_by_annulus': conservative_states_by_annulus,
      'gamma': gamma,
      'gas_constant_J_kgK': gas_constant_J_kgK,
      'total_pressure_Pa': total_pressure_Pa,
      'total_temperature_K': total_temperature_K,
      'integrated_flux_by_component': integrated_flux_by_component,
    },
    sort_keys=True,
    separators=(',', ':'),
    allow_nan=False,
  ).encode('utf-8')
  return sha256(payload).hexdigest()
####
