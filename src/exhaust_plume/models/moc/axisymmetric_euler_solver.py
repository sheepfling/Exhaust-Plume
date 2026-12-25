"""Research pseudo-time solver for the axisymmetric no-swirl Euler residual.

The solver advances only a steady finite-volume residual with caller-supplied
inlet, outlet, and outer-radius traces. It does not solve a moving contact,
select physical plume boundary data, or establish global source/shock closure.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite, pi, sqrt
from typing import Sequence

from exhaust_plume.models.moc.axisymmetric_euler import (
  AxisymmetricEulerFiniteVolumeResidual,
  AxisymmetricEulerReconstruction,
  ConservativeState,
  evaluate_axisymmetric_euler_finite_volume_residual,
)
from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryProfile,
)

__all__ = (
  'AxisymmetricEulerPseudoTimeStatus',
  'AxisymmetricEulerPseudoTimeResult',
  'solve_axisymmetric_euler_pseudo_time',
)


class AxisymmetricEulerPseudoTimeStatus(str, Enum):
  CONVERGED = 'converged'
  MAX_ITERATIONS = 'maximum-iterations'
  POSITIVITY_FAILURE = 'positivity-failure'
####


@dataclass(frozen=True, slots=True)
class AxisymmetricEulerPseudoTimeResult:
  """Retained state and convergence evidence from one steady research solve."""

  source_profile_fingerprint: str
  status: AxisymmetricEulerPseudoTimeStatus
  iteration_count: int
  residual_history: tuple[float, ...]
  max_normalized_residual: float
  global_relative_balance_residual: float
  conservative_states_by_axial_radial_cell: tuple[ConservativeState, ...]
  finite_volume_residual: AxisymmetricEulerFiniteVolumeResidual
  source_output_match_verified: bool = False
  global_coupling_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not self.source_profile_fingerprint:
      raise ValueError('source_profile_fingerprint must be non-empty')
    ####
    if not isinstance(self.status, AxisymmetricEulerPseudoTimeStatus):
      raise TypeError('status must be an AxisymmetricEulerPseudoTimeStatus')
    ####
    if (
      isinstance(self.iteration_count, bool)
      or not isinstance(self.iteration_count, int)
      or self.iteration_count < 0
    ):
      raise ValueError('iteration_count must be a non-negative integer')
    ####
    history = tuple(float(value) for value in self.residual_history)
    if not history or any(not isfinite(value) or value < 0.0 for value in history):
      raise ValueError('residual_history must contain finite non-negative values')
    ####
    if len(history) != self.iteration_count + 1:
      raise ValueError('residual_history must include the initial and final states')
    ####
    object.__setattr__(self, 'residual_history', history)
    for name in ('max_normalized_residual', 'global_relative_balance_residual'):
      value = float(getattr(self, name))
      if not isfinite(value) or value < 0.0:
        raise ValueError(f'{name} must be finite and non-negative')
      ####
      object.__setattr__(self, name, value)
    ####
    states = tuple(
      tuple(float(value) for value in state)
      for state in self.conservative_states_by_axial_radial_cell
    )
    if not states or any(len(state) != 4 for state in states):
      raise ValueError('conservative states must be a non-empty four-component sequence')
    ####
    if any(not isfinite(value) for state in states for value in state):
      raise ValueError('conservative states must be finite')
    ####
    object.__setattr__(self, 'conservative_states_by_axial_radial_cell', states)
    if not isinstance(
      self.finite_volume_residual,
      AxisymmetricEulerFiniteVolumeResidual,
    ):
      raise TypeError(
        'finite_volume_residual must be an AxisymmetricEulerFiniteVolumeResidual'
      )
    ####
    if (
      self.finite_volume_residual.source_profile_fingerprint
      != self.source_profile_fingerprint
    ):
      raise ValueError('solver and residual source fingerprints must match')
    ####
    if len(states) != (
      self.finite_volume_residual.axial_cell_count
      * self.finite_volume_residual.radial_cell_count
    ):
      raise ValueError('solver state count must match the retained residual mesh')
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
    if (
      self.source_output_match_verified
      or self.global_coupling_verified
      or self.production_claim_allowed
    ):
      raise ValueError('a local pseudo-time solve cannot promote plume claims')
    ####
  ####

  @property
  def converged(self) -> bool:
    return self.status is AxisymmetricEulerPseudoTimeStatus.CONVERGED
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-no-swirl-euler-pseudo-time-v1',
      'source_profile_fingerprint': self.source_profile_fingerprint,
      'status': self.status.value,
      'converged': self.converged,
      'iteration_count': self.iteration_count,
      'residual_history': self.residual_history,
      'max_normalized_residual': self.max_normalized_residual,
      'global_relative_balance_residual': self.global_relative_balance_residual,
      'conservative_states_by_axial_radial_cell': (
        self.conservative_states_by_axial_radial_cell
      ),
      'finite_volume_residual': self.finite_volume_residual.as_report(),
      'source_output_match_verified': False,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def _primitive(state: Sequence[float], gamma: float) -> tuple[float, ...]:
  density, momentum_x, momentum_r, total_energy = (
    float(value) for value in state
  )
  if density <= 0.0:
    raise ValueError('pseudo-time state density must be positive')
  ####
  velocity_x = momentum_x / density
  velocity_r = momentum_r / density
  pressure = (gamma - 1.0) * (
    total_energy
    - 0.5 * (momentum_x * momentum_x + momentum_r * momentum_r) / density
  )
  if not isfinite(pressure) or pressure <= 0.0:
    raise ValueError('pseudo-time state pressure must be positive')
  ####
  sound_speed = sqrt(gamma * pressure / density)
  return density, velocity_x, velocity_r, pressure, total_energy, sound_speed
####


def _normalized_residuals(
  residual: AxisymmetricEulerFiniteVolumeResidual,
  states: Sequence[Sequence[float]],
  x_edges: Sequence[float],
  radial_edges: Sequence[float],
  source_profile: MocEulerSourceBoundaryProfile,
) -> tuple[float, float]:
  gamma = source_profile.gamma_by_face[0]
  axial_count = len(x_edges) - 1
  radial_count = len(radial_edges) - 1
  maximum = 0.0
  for axial_index in range(axial_count):
    dx = x_edges[axial_index + 1] - x_edges[axial_index]
    for radial_index in range(radial_count):
      inner_radius = radial_edges[radial_index]
      outer_radius = radial_edges[radial_index + 1]
      volume = pi * (outer_radius**2 - inner_radius**2) * dx
      perimeter = (
        2.0 * pi * (outer_radius**2 - inner_radius**2)
        + 2.0 * pi * (inner_radius + outer_radius) * dx
      )
      state = states[axial_index * radial_count + radial_index]
      density, velocity_x, velocity_r, pressure, energy, sound_speed = _primitive(
        state,
        gamma,
      )
      speed_squared = velocity_x * velocity_x + velocity_r * velocity_r
      scales = (
        max(density * sound_speed * perimeter, 1.0e-30),
        max((density * speed_squared + pressure) * perimeter, 1.0e-30),
        max((density * speed_squared + pressure) * perimeter, 1.0e-30),
        max((energy + pressure) * sound_speed * perimeter, 1.0e-30),
      )
      for component, scale in enumerate(scales):
        maximum = max(
          maximum,
          abs(
            residual.cell_residuals_by_axial_radial_index[axial_index]
            [radial_index][component]
            * volume
            / scale
          ),
        )
      ####
    ####
  ####
  balance = residual.integrated_global_balance_by_component
  boundary = residual.integrated_boundary_flux_by_component
  geometric = residual.integrated_geometric_source_by_component
  volumetric = residual.integrated_volumetric_source_by_component
  inlet_flux = source_profile.reported_integrated_fluxes
  global_relative = max(
    abs(balance[index])
    / max(
      abs(inlet_flux[index])
      + abs(boundary[index])
      + abs(geometric[index])
      + abs(volumetric[index]),
      1.0e-30,
    )
    for index in range(4)
  )
  return maximum, global_relative
####


def _local_wave_sum(
  state: Sequence[float],
  neighbors: Sequence[Sequence[float]],
  gamma: float,
  axial_area: float,
  inner_radial_area: float,
  outer_radial_area: float,
) -> float:
  states = (state, *neighbors)
  axial_speed = max(
    abs(_primitive(item, gamma)[1]) + _primitive(item, gamma)[5]
    for item in states
  )
  radial_speed = max(
    abs(_primitive(item, gamma)[2]) + _primitive(item, gamma)[5]
    for item in states
  )
  return 2.0 * axial_area * axial_speed + (
    inner_radial_area + outer_radial_area
  ) * radial_speed
####


def solve_axisymmetric_euler_pseudo_time(
  *,
  x_edges_m: Sequence[float],
  radial_edges_m: Sequence[float],
  initial_conservative_states_by_axial_radial_cell: Sequence[Sequence[float]],
  source_profile: MocEulerSourceBoundaryProfile,
  outlet_states_by_radial_cell: Sequence[Sequence[float]],
  outer_radial_states_by_axial_cell: Sequence[Sequence[float]],
  reconstruction: AxisymmetricEulerReconstruction = (
    AxisymmetricEulerReconstruction.LINEAR_MINMOD
  ),
  volumetric_source_by_axial_radial_cell: Sequence[Sequence[float]] | None = None,
  cfl_number: float = 0.4,
  max_iterations: int = 4000,
  normalized_residual_tolerance: float = 1.0e-8,
) -> AxisymmetricEulerPseudoTimeResult:
  """Reduce a prescribed-boundary steady residual with local pseudo-time steps.

  This research iteration uses explicit local CFL steps and per-cell positivity
  backtracking. Boundary traces are held fixed throughout the solve. The
  result reports numerical residual convergence only; it does not certify that
  the prescribed boundary data describe a physical plume.
  """

  x_edges = tuple(float(value) for value in x_edges_m)
  radial_edges = tuple(float(value) for value in radial_edges_m)
  cfl = float(cfl_number)
  tolerance = float(normalized_residual_tolerance)
  if not isfinite(cfl) or cfl <= 0.0 or cfl >= 1.0:
    raise ValueError('cfl_number must be finite and between zero and one')
  ####
  if (
    isinstance(max_iterations, bool)
    or not isinstance(max_iterations, int)
    or max_iterations < 0
  ):
    raise ValueError('max_iterations must be a non-negative integer')
  ####
  if not isfinite(tolerance) or tolerance <= 0.0:
    raise ValueError('normalized_residual_tolerance must be finite and positive')
  ####
  if not isinstance(source_profile, MocEulerSourceBoundaryProfile):
    raise TypeError('source_profile must be a MocEulerSourceBoundaryProfile')
  ####
  gamma = source_profile.gamma_by_face[0]
  radial_count = len(radial_edges) - 1
  axial_count = len(x_edges) - 1
  states = tuple(
    tuple(float(value) for value in state)
    for state in initial_conservative_states_by_axial_radial_cell
  )
  if len(states) != axial_count * radial_count:
    raise ValueError('initial state count must match the axisymmetric mesh')
  ####
  for state in states:
    _primitive(state, gamma)
  ####

  history: list[float] = []
  final_residual: AxisymmetricEulerFiniteVolumeResidual | None = None
  final_maximum = float('inf')
  final_global = float('inf')
  for iteration in range(max_iterations + 1):
    final_residual = evaluate_axisymmetric_euler_finite_volume_residual(
      x_edges_m=x_edges,
      radial_edges_m=radial_edges,
      conservative_states_by_axial_radial_cell=states,
      source_profile=source_profile,
      outlet_states_by_radial_cell=outlet_states_by_radial_cell,
      outer_radial_states_by_axial_cell=outer_radial_states_by_axial_cell,
      reconstruction=reconstruction,
      volumetric_source_by_axial_radial_cell=(
        volumetric_source_by_axial_radial_cell
      ),
    )
    final_maximum, final_global = _normalized_residuals(
      final_residual,
      states,
      x_edges,
      radial_edges,
      source_profile,
    )
    history.append(max(final_maximum, final_global))
    if max(final_maximum, final_global) <= tolerance:
      return AxisymmetricEulerPseudoTimeResult(
        source_profile_fingerprint=source_profile.source_result_fingerprint,
        status=AxisymmetricEulerPseudoTimeStatus.CONVERGED,
        iteration_count=iteration,
        residual_history=tuple(history),
        max_normalized_residual=final_maximum,
        global_relative_balance_residual=final_global,
        conservative_states_by_axial_radial_cell=states,
        finite_volume_residual=final_residual,
      )
    ####
    if iteration == max_iterations:
      break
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
    candidate = list(states)
    positivity_failure = False
    for axial_index in range(axial_count):
      dx = x_edges[axial_index + 1] - x_edges[axial_index]
      for radial_index in range(radial_count):
        index = axial_index * radial_count + radial_index
        inner_radius = radial_edges[radial_index]
        outer_radius = radial_edges[radial_index + 1]
        annular_area = pi * (outer_radius**2 - inner_radius**2)
        volume = annular_area * dx
        if axial_index == 0:
          left_state = inlet_states[radial_index]
        else:
          left_state = states[(axial_index - 1) * radial_count + radial_index]
        ####
        if axial_index == axial_count - 1:
          right_state = outlet_states[radial_index]
        else:
          right_state = states[(axial_index + 1) * radial_count + radial_index]
        ####
        if radial_index == 0:
          inner_state = states[index]
        else:
          inner_state = states[index - 1]
        ####
        if radial_index == radial_count - 1:
          outer_state = outer_states[axial_index]
        else:
          outer_state = states[index + 1]
        ####
        wave_sum = _local_wave_sum(
          states[index],
          (left_state, right_state, inner_state, outer_state),
          gamma,
          annular_area,
          2.0 * pi * inner_radius * dx,
          2.0 * pi * outer_radius * dx,
        )
        time_step = cfl * volume / max(wave_sum, 1.0e-30)
        current_residual = final_residual.cell_residuals_by_axial_radial_index[
          axial_index
        ][radial_index]
        relaxation = 1.0
        accepted = False
        while relaxation >= 1.0e-8:
          trial = tuple(
            states[index][component]
            - relaxation * time_step * current_residual[component]
            for component in range(4)
          )
          try:
            _primitive(trial, gamma)
          except (ValueError, OverflowError):
            relaxation *= 0.5
            continue
          ####
          candidate[index] = trial
          accepted = True
          break
        ####
        if not accepted:
          positivity_failure = True
          break
        ####
      ####
      if positivity_failure:
        break
      ####
    ####
    if positivity_failure:
      return AxisymmetricEulerPseudoTimeResult(
        source_profile_fingerprint=source_profile.source_result_fingerprint,
        status=AxisymmetricEulerPseudoTimeStatus.POSITIVITY_FAILURE,
        iteration_count=iteration,
        residual_history=tuple(history),
        max_normalized_residual=final_maximum,
        global_relative_balance_residual=final_global,
        conservative_states_by_axial_radial_cell=states,
        finite_volume_residual=final_residual,
      )
    ####
    states = tuple(candidate)
  ####

  assert final_residual is not None
  return AxisymmetricEulerPseudoTimeResult(
    source_profile_fingerprint=source_profile.source_result_fingerprint,
    status=AxisymmetricEulerPseudoTimeStatus.MAX_ITERATIONS,
    iteration_count=max_iterations,
    residual_history=tuple(history),
    max_normalized_residual=final_maximum,
    global_relative_balance_residual=final_global,
    conservative_states_by_axial_radial_cell=states,
    finite_volume_residual=final_residual,
  )
####
