"""Research pseudo-time iteration for body-fitted axisymmetric Euler flow.

This solver alternates conservative state updates with the stationary-contact
kinematic law on one exact body-fitted mesh. It consumes an exact inlet profile
and either a caller outlet trace or an explicit characteristic pressure
outlet. A local convergence result does not close the upstream source, shock,
or global plume problem and cannot promote production claims.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import exp, isclose, isfinite, log, pi, sqrt
from typing import Sequence

from exhaust_plume.models.moc.axisymmetric_euler import (
  ConservativeState,
  _state_thermodynamics,
  _validate_edges,
)
from exhaust_plume.models.moc.axisymmetric_euler_boundary import (
  AxisymmetricEulerPressureOutletState,
  resolve_axisymmetric_euler_pressure_outlet_state,
)
from exhaust_plume.models.moc.axisymmetric_euler_body_fitted import (
  AxisymmetricBodyFittedEulerResidual,
  advance_axisymmetric_contact_shape_from_kinematics,
  evaluate_axisymmetric_body_fitted_euler_residual,
)
from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryProfile,
)

__all__ = (
  'AxisymmetricBodyFittedOutletBoundaryMode',
  'AxisymmetricBodyFittedPseudoTimeStatus',
  'AxisymmetricBodyFittedPseudoTimeRequest',
  'AxisymmetricBodyFittedPseudoTimeResult',
  'solve_axisymmetric_body_fitted_euler_pseudo_time',
  'AxisymmetricBodyFittedCoupledRootStatus',
  'AxisymmetricBodyFittedContactTraceAudit',
  'AxisymmetricBodyFittedCoupledRootResult',
  'solve_axisymmetric_body_fitted_euler_coupled_root',
)


class AxisymmetricBodyFittedPseudoTimeStatus(str, Enum):
  CONVERGED = 'converged-local-body-fitted-state-and-contact'
  MAX_ITERATIONS = 'maximum-iterations'
  POSITIVITY_FAILURE = 'positivity-failure'
  KINEMATIC_FAILURE = 'contact-kinematic-failure'
####


class AxisymmetricBodyFittedOutletBoundaryMode(str, Enum):
  """Right-boundary condition used by the body-fitted research solver."""

  FIXED_CONSERVATIVE_TRACE = 'fixed-conservative-trace'
  CHARACTERISTIC_STATIC_PRESSURE = 'characteristic-static-pressure'
####


@dataclass(frozen=True, slots=True)
class AxisymmetricBodyFittedPseudoTimeRequest:
  """Exact field, source, outlet-selection, and tolerances for one iteration."""

  x_edges_m: tuple[float, ...]
  initial_contact_radii_by_axial_station_m: tuple[float, ...]
  initial_conservative_states_by_axial_radial_cell: tuple[ConservativeState, ...]
  source_profile: MocEulerSourceBoundaryProfile
  outlet_states_by_radial_cell: tuple[ConservativeState, ...] | None
  ambient_pressure_Pa: float
  volumetric_source_by_axial_radial_cell: tuple[ConservativeState, ...] | None = None
  cfl_number: float = 0.25
  contact_shape_relaxation: float = 0.15
  max_iterations: int = 500
  positivity_backtracking_steps: int = 24
  normalized_field_residual_tolerance: float = 1.0e-6
  global_balance_tolerance: float = 1.0e-6
  relative_contact_pressure_tolerance: float = 1.0e-3
  contact_normal_velocity_fraction_tolerance: float = 1.0e-3
  relative_contact_shape_change_tolerance: float = 1.0e-6
  outlet_boundary_mode: AxisymmetricBodyFittedOutletBoundaryMode = (
    AxisymmetricBodyFittedOutletBoundaryMode.FIXED_CONSERVATIVE_TRACE
  )
  outlet_static_pressure_Pa: float | None = None

  def __post_init__(self) -> None:
    if not isinstance(self.source_profile, MocEulerSourceBoundaryProfile):
      raise TypeError('source_profile must be a MocEulerSourceBoundaryProfile')
    ####
    x_edges = _validate_edges(self.x_edges_m, 'x_edges_m')
    if not isclose(
      x_edges[0],
      self.source_profile.x_station_m,
      rel_tol=0.0,
      abs_tol=1.0e-12,
    ):
      raise ValueError('source profile station must match the body-fitted inlet')
    ####
    object.__setattr__(self, 'x_edges_m', x_edges)

    axial_count = len(x_edges) - 1
    radial_count = self.source_profile.face_count
    contact_radii = tuple(
      float(value) for value in self.initial_contact_radii_by_axial_station_m
    )
    if len(contact_radii) != axial_count + 1:
      raise ValueError('one initial contact radius is required at every station')
    ####
    if any(not isfinite(value) or value <= 0.0 for value in contact_radii):
      raise ValueError('initial contact radii must be finite and positive')
    ####
    if contact_radii[0] != self.source_profile.transverse_face_edges_m[-1]:
      raise ValueError('initial inlet radius must exactly match the source profile')
    ####
    object.__setattr__(
      self,
      'initial_contact_radii_by_axial_station_m',
      contact_radii,
    )

    if any(gamma != self.source_profile.gamma_by_face[0]
           for gamma in self.source_profile.gamma_by_face):
      raise ValueError('body-fitted solver requires one constant source gamma')
    ####
    gamma = self.source_profile.gamma_by_face[0]
    initial_states = tuple(
      tuple(float(value) for value in state)
      for state in self.initial_conservative_states_by_axial_radial_cell
    )
    if len(initial_states) != axial_count * radial_count:
      raise ValueError('initial state count must match the body-fitted mesh')
    ####
    for state in initial_states:
      _state_thermodynamics(state, gamma)
    ####
    object.__setattr__(
      self,
      'initial_conservative_states_by_axial_radial_cell',
      initial_states,
    )

    if not isinstance(
      self.outlet_boundary_mode,
      AxisymmetricBodyFittedOutletBoundaryMode,
    ):
      raise TypeError(
        'outlet_boundary_mode must be an AxisymmetricBodyFittedOutletBoundaryMode'
      )
    ####
    if self.outlet_boundary_mode is (
      AxisymmetricBodyFittedOutletBoundaryMode.FIXED_CONSERVATIVE_TRACE
    ):
      if self.outlet_states_by_radial_cell is None:
        raise ValueError('fixed-trace mode requires one outlet state per radial cell')
      ####
      outlet_states = tuple(
        tuple(float(value) for value in state)
        for state in self.outlet_states_by_radial_cell
      )
      if len(outlet_states) != radial_count:
        raise ValueError('one caller-supplied outlet state is required per radial cell')
      ####
      for state in outlet_states:
        _state_thermodynamics(state, gamma)
      ####
      if self.outlet_static_pressure_Pa is not None:
        raise ValueError('fixed-trace mode does not consume outlet_static_pressure_Pa')
      ####
      object.__setattr__(self, 'outlet_states_by_radial_cell', outlet_states)
    else:
      if self.outlet_states_by_radial_cell is not None:
        raise ValueError(
          'characteristic-pressure mode derives states from the terminal field; '
          'outlet_states_by_radial_cell must be None'
        )
      ####
      if self.outlet_static_pressure_Pa is None:
        raise ValueError(
          'characteristic-pressure mode requires outlet_static_pressure_Pa'
        )
      ####
      outlet_pressure = float(self.outlet_static_pressure_Pa)
      if not isfinite(outlet_pressure) or outlet_pressure <= 0.0:
        raise ValueError('outlet_static_pressure_Pa must be finite and positive')
      ####
      object.__setattr__(self, 'outlet_static_pressure_Pa', outlet_pressure)
    ####

    ambient_pressure = float(self.ambient_pressure_Pa)
    if not isfinite(ambient_pressure) or ambient_pressure <= 0.0:
      raise ValueError('ambient_pressure_Pa must be finite and positive')
    ####
    object.__setattr__(self, 'ambient_pressure_Pa', ambient_pressure)

    if self.volumetric_source_by_axial_radial_cell is not None:
      sources = tuple(
        tuple(float(value) for value in source)
        for source in self.volumetric_source_by_axial_radial_cell
      )
      if len(sources) != axial_count * radial_count or any(
        len(source) != 4 or any(not isfinite(value) for value in source)
        for source in sources
      ):
        raise ValueError('volumetric sources must be finite four-vectors per cell')
      ####
      object.__setattr__(self, 'volumetric_source_by_axial_radial_cell', sources)
    ####

    cfl = float(self.cfl_number)
    if not isfinite(cfl) or not 0.0 < cfl < 1.0:
      raise ValueError('cfl_number must be finite and in (0, 1)')
    ####
    object.__setattr__(self, 'cfl_number', cfl)
    relaxation = float(self.contact_shape_relaxation)
    if not isfinite(relaxation) or not 0.0 < relaxation <= 1.0:
      raise ValueError('contact_shape_relaxation must be finite and in (0, 1]')
    ####
    object.__setattr__(self, 'contact_shape_relaxation', relaxation)
    for name in ('max_iterations', 'positivity_backtracking_steps'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a non-negative integer')
      ####
    ####
    for name in (
      'normalized_field_residual_tolerance',
      'global_balance_tolerance',
      'relative_contact_pressure_tolerance',
      'contact_normal_velocity_fraction_tolerance',
      'relative_contact_shape_change_tolerance',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
  ####

  @property
  def source_profile_fingerprint(self) -> str:
    return self.source_profile.source_result_fingerprint
  ####
####


@dataclass(frozen=True, slots=True)
class AxisymmetricBodyFittedPseudoTimeResult:
  """Replayable local state/contact iteration result; never a plume promotion."""

  request: AxisymmetricBodyFittedPseudoTimeRequest
  status: AxisymmetricBodyFittedPseudoTimeStatus
  iteration_count: int
  conservative_states_by_axial_radial_cell: tuple[ConservativeState, ...]
  contact_radii_by_axial_station_m: tuple[float, ...]
  residual_history: tuple[float, ...]
  normalized_field_residual_history: tuple[float, ...]
  global_balance_history: tuple[float, ...]
  relative_contact_pressure_history: tuple[float, ...]
  contact_normal_velocity_fraction_history: tuple[float, ...]
  relative_contact_shape_change_history: tuple[float, ...]
  positivity_backtrack_count: int
  final_residual: AxisymmetricBodyFittedEulerResidual
  message: str = ''
  global_coupling_verified: bool = False
  source_output_match_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.request, AxisymmetricBodyFittedPseudoTimeRequest):
      raise TypeError('request must be an AxisymmetricBodyFittedPseudoTimeRequest')
    ####
    if not isinstance(self.status, AxisymmetricBodyFittedPseudoTimeStatus):
      raise TypeError('status must be an AxisymmetricBodyFittedPseudoTimeStatus')
    ####
    if (
      isinstance(self.iteration_count, bool)
      or not isinstance(self.iteration_count, int)
      or self.iteration_count < 0
    ):
      raise ValueError('iteration_count must count accepted state/shape steps')
    ####
    if (
      isinstance(self.positivity_backtrack_count, bool)
      or not isinstance(self.positivity_backtrack_count, int)
      or self.positivity_backtrack_count < 0
    ):
      raise ValueError('positivity_backtrack_count must be non-negative')
    ####
    states = tuple(
      tuple(float(value) for value in state)
      for state in self.conservative_states_by_axial_radial_cell
    )
    radii = tuple(float(value) for value in self.contact_radii_by_axial_station_m)
    if len(states) != len(self.request.initial_conservative_states_by_axial_radial_cell):
      raise ValueError('result state count must match the exact request mesh')
    ####
    if len(radii) != len(self.request.initial_contact_radii_by_axial_station_m):
      raise ValueError('result contact radii must match the exact request mesh')
    ####
    gamma = self.request.source_profile.gamma_by_face[0]
    for state in states:
      _state_thermodynamics(state, gamma)
    ####
    if any(not isfinite(radius) or radius <= 0.0 for radius in radii):
      raise ValueError('result contact radii must remain finite and positive')
    ####
    if radii[0] != self.request.source_profile.transverse_face_edges_m[-1]:
      raise ValueError('result must preserve the exact source inlet radius')
    ####
    object.__setattr__(self, 'conservative_states_by_axial_radial_cell', states)
    object.__setattr__(self, 'contact_radii_by_axial_station_m', radii)

    history_names = (
      'residual_history',
      'normalized_field_residual_history',
      'global_balance_history',
      'relative_contact_pressure_history',
      'contact_normal_velocity_fraction_history',
      'relative_contact_shape_change_history',
    )
    histories: dict[str, tuple[float, ...]] = {}
    for name in history_names:
      values = tuple(float(value) for value in getattr(self, name))
      if len(values) != self.iteration_count + 1 or any(
        not isfinite(value) or value < 0.0 for value in values
      ):
        raise ValueError(f'{name} must retain one finite value per accepted state')
      ####
      histories[name] = values
      object.__setattr__(self, name, values)
    ####
    expected_combined = tuple(
      max(values[index] for name, values in histories.items() if name != 'residual_history')
      for index in range(self.iteration_count + 1)
    )
    if any(
      not isclose(actual, expected, rel_tol=2.0e-12, abs_tol=1.0e-14)
      for actual, expected in zip(
        histories['residual_history'],
        expected_combined,
        strict=True,
      )
    ):
      raise ValueError('residual_history must replay the maximum coupled gate')
    ####

    if not isinstance(self.final_residual, AxisymmetricBodyFittedEulerResidual):
      raise TypeError('final_residual must be an AxisymmetricBodyFittedEulerResidual')
    ####
    replay = _evaluate_request(self.request, states, radii)
    if self.final_residual != replay:
      raise ValueError('final residual must replay from the exact retained state and shape')
    ####
    final_values = (
      self.final_residual.source_profile_fingerprint
      == self.request.source_profile_fingerprint,
      self.final_residual.source_profile_flux_replay_verified,
    )
    if not all(final_values):
      raise ValueError('final residual lost its exact source-profile replay')
    ####
    for name in (
      'global_coupling_verified',
      'source_output_match_verified',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
      if getattr(self, name):
        raise ValueError('a local body-fitted solve cannot promote plume claims')
      ####
    ####
    object.__setattr__(self, 'message', str(self.message))
    request = self.request
    if self.status is AxisymmetricBodyFittedPseudoTimeStatus.CONVERGED and not (
      histories['normalized_field_residual_history'][-1]
      <= request.normalized_field_residual_tolerance
      and histories['global_balance_history'][-1] <= request.global_balance_tolerance
      and histories['relative_contact_pressure_history'][-1]
      <= request.relative_contact_pressure_tolerance
      and histories['contact_normal_velocity_fraction_history'][-1]
      <= request.contact_normal_velocity_fraction_tolerance
      and histories['relative_contact_shape_change_history'][-1]
      <= request.relative_contact_shape_change_tolerance
    ):
      raise ValueError('converged status requires every coupled local gate')
    ####
  ####

  @property
  def converged(self) -> bool:
    return self.status is AxisymmetricBodyFittedPseudoTimeStatus.CONVERGED
  ####

  @property
  def normalized_field_residual(self) -> float:
    return self.normalized_field_residual_history[-1]
  ####

  @property
  def global_relative_balance_residual(self) -> float:
    return self.global_balance_history[-1]
  ####

  @property
  def max_relative_contact_pressure_residual(self) -> float:
    return self.relative_contact_pressure_history[-1]
  ####

  @property
  def max_contact_normal_velocity_fraction(self) -> float:
    return self.contact_normal_velocity_fraction_history[-1]
  ####

  @property
  def max_relative_contact_shape_change(self) -> float:
    return self.relative_contact_shape_change_history[-1]
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-body-fitted-euler-pseudo-time-v1',
      'status': self.status.value,
      'converged': self.converged,
      'source_profile_fingerprint': self.request.source_profile_fingerprint,
      'iteration_count': self.iteration_count,
      'residual_history': self.residual_history,
      'normalized_field_residual_history': self.normalized_field_residual_history,
      'global_balance_history': self.global_balance_history,
      'relative_contact_pressure_history': self.relative_contact_pressure_history,
      'contact_normal_velocity_fraction_history': (
        self.contact_normal_velocity_fraction_history
      ),
      'relative_contact_shape_change_history': (
        self.relative_contact_shape_change_history
      ),
      'conservative_states_by_axial_radial_cell': (
        self.conservative_states_by_axial_radial_cell
      ),
      'contact_radii_by_axial_station_m': self.contact_radii_by_axial_station_m,
      'outlet_boundary_mode': self.request.outlet_boundary_mode.value,
      'outlet_static_pressure_Pa': self.request.outlet_static_pressure_Pa,
      'outlet_boundary_states_by_radial_cell': (
        _resolved_outlet_boundary_states(
          self.request,
          self.conservative_states_by_axial_radial_cell,
          self.final_residual.gamma,
        )
      ),
      'outlet_boundary_audit_by_radial_cell': tuple(
        audit.as_report()
        for audit in _resolved_outlet_boundary_audits(
          self.request,
          self.conservative_states_by_axial_radial_cell,
          self.final_residual.gamma,
        )
      ),
      'positivity_backtrack_count': self.positivity_backtrack_count,
      'final_residual': self.final_residual.as_report(),
      'global_coupling_verified': False,
      'source_output_match_verified': False,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def _evaluate_request(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  states: Sequence[Sequence[float]],
  contact_radii: Sequence[float],
) -> AxisymmetricBodyFittedEulerResidual:
  return evaluate_axisymmetric_body_fitted_euler_residual(
    x_edges_m=request.x_edges_m,
    contact_radii_by_axial_station_m=contact_radii,
    conservative_states_by_axial_radial_cell=states,
    source_profile=request.source_profile,
    outlet_states_by_radial_cell=_resolved_outlet_boundary_states(
      request,
      states,
      request.source_profile.gamma_by_face[0],
    ),
    ambient_pressure_Pa=request.ambient_pressure_Pa,
    volumetric_source_by_axial_radial_cell=(
      request.volumetric_source_by_axial_radial_cell
    ),
  )
####


def _resolved_outlet_boundary_audits(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  states: Sequence[Sequence[float]],
  gamma: float,
) -> tuple[AxisymmetricEulerPressureOutletState, ...]:
  if request.outlet_boundary_mode is (
    AxisymmetricBodyFittedOutletBoundaryMode.FIXED_CONSERVATIVE_TRACE
  ):
    return ()
  ####
  radial_count = request.source_profile.face_count
  axial_count = len(request.x_edges_m) - 1
  terminal_offset = (axial_count - 1) * radial_count
  assert request.outlet_static_pressure_Pa is not None
  return tuple(
    resolve_axisymmetric_euler_pressure_outlet_state(
      states[terminal_offset + radial_index],
      gamma=gamma,
      requested_static_pressure_Pa=request.outlet_static_pressure_Pa,
    )
    for radial_index in range(radial_count)
  )
####


def _resolved_outlet_boundary_states(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  states: Sequence[Sequence[float]],
  gamma: float,
) -> tuple[ConservativeState, ...]:
  if request.outlet_boundary_mode is (
    AxisymmetricBodyFittedOutletBoundaryMode.FIXED_CONSERVATIVE_TRACE
  ):
    assert request.outlet_states_by_radial_cell is not None
    return request.outlet_states_by_radial_cell
  ####
  return tuple(
    audit.boundary_conservative_state
    for audit in _resolved_outlet_boundary_audits(request, states, gamma)
  )
####


def _residual_metrics(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  residual: AxisymmetricBodyFittedEulerResidual,
  states: Sequence[Sequence[float]],
  shape_change: float,
) -> tuple[float, float, float, float, float]:
  gamma = residual.gamma
  axial_count = len(request.x_edges_m) - 1
  radial_count = request.source_profile.face_count
  maximum_field_residual = 0.0
  for axial_index in range(axial_count):
    radial0 = residual.radial_face_edges_by_axial_station_m[axial_index]
    radial1 = residual.radial_face_edges_by_axial_station_m[axial_index + 1]
    dx = request.x_edges_m[axial_index + 1] - request.x_edges_m[axial_index]
    for radial_index in range(radial_count):
      inner0, outer0 = radial0[radial_index], radial0[radial_index + 1]
      inner1, outer1 = radial1[radial_index], radial1[radial_index + 1]
      left_area = pi * (outer0 * outer0 - inner0 * inner0)
      right_area = pi * (outer1 * outer1 - inner1 * inner1)
      inner_area = pi * (inner0 + inner1) * sqrt(dx * dx + (inner1 - inner0) ** 2)
      outer_area = pi * (outer0 + outer1) * sqrt(dx * dx + (outer1 - outer0) ** 2)
      perimeter = left_area + right_area + inner_area + outer_area
      state = states[axial_index * radial_count + radial_index]
      conservative, velocity_x, velocity_r, pressure, sound_speed, energy = (
        _state_thermodynamics(state, gamma)
      )
      density = conservative[0]
      speed_squared = velocity_x * velocity_x + velocity_r * velocity_r
      scales = (
        max(density * sound_speed * perimeter, 1.0e-30),
        max((density * speed_squared + pressure) * perimeter, 1.0e-30),
        max((density * speed_squared + pressure) * perimeter, 1.0e-30),
        max((energy + pressure) * sound_speed * perimeter, 1.0e-30),
      )
      volume = residual.cell_volumes_m3_by_axial_radial_index[axial_index][radial_index]
      cell_residual = residual.cell_residuals_by_axial_radial_index[axial_index][radial_index]
      maximum_field_residual = max(
        maximum_field_residual,
        *(
          abs(cell_residual[component] * volume / scales[component])
          for component in range(4)
        ),
      )
    ####
  ####

  balance = residual.integrated_global_balance_by_component
  boundary = residual.integrated_boundary_flux_by_component
  geometric = residual.integrated_geometric_source_by_component
  volumetric = residual.integrated_volumetric_source_by_component
  inlet_flux = request.source_profile.reported_integrated_fluxes
  global_balance = max(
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
  pressure = max(
    abs(panel.relative_pressure_residual)
    for panel in residual.contact_panel_results_by_axial_cell
  )
  tangency = max(
    abs(panel.normal_velocity_fraction_of_sound_speed)
    for panel in residual.contact_panel_results_by_axial_cell
  )
  return maximum_field_residual, global_balance, pressure, tangency, shape_change
####


def _face_signal_speed(
  states: Sequence[Sequence[float]],
  gamma: float,
  normal_x: float,
  normal_r: float,
) -> float:
  return max(
    abs(
      _state_thermodynamics(state, gamma)[1] * normal_x
      + _state_thermodynamics(state, gamma)[2] * normal_r
    )
    + _state_thermodynamics(state, gamma)[4]
    for state in states
  )
####


def _local_pseudo_time_step(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  residual: AxisymmetricBodyFittedEulerResidual,
  states: Sequence[Sequence[float]],
  axial_index: int,
  radial_index: int,
) -> float:
  radial_count = request.source_profile.face_count
  gamma = residual.gamma
  radial0 = residual.radial_face_edges_by_axial_station_m[axial_index]
  radial1 = residual.radial_face_edges_by_axial_station_m[axial_index + 1]
  dx = request.x_edges_m[axial_index + 1] - request.x_edges_m[axial_index]
  cell_index = axial_index * radial_count + radial_index
  state = states[cell_index]
  if axial_index == 0:
    left_state = request.source_profile.conservative_states_by_face[radial_index]
  else:
    left_state = states[(axial_index - 1) * radial_count + radial_index]
  ####
  if axial_index == len(request.x_edges_m) - 2:
    right_state = _resolved_outlet_boundary_states(
      request,
      states,
      gamma,
    )[radial_index]
  else:
    right_state = states[(axial_index + 1) * radial_count + radial_index]
  ####
  left_area = pi * (
    radial0[radial_index + 1] ** 2 - radial0[radial_index] ** 2
  )
  right_area = pi * (
    radial1[radial_index + 1] ** 2 - radial1[radial_index] ** 2
  )
  wave_sum = left_area * _face_signal_speed((left_state, state), gamma, 1.0, 0.0)
  wave_sum += right_area * _face_signal_speed((state, right_state), gamma, 1.0, 0.0)

  for face_index, inner_face in (
    (radial_index, True),
    (radial_index + 1, False),
  ):
    radius0 = radial0[face_index]
    radius1 = radial1[face_index]
    area = pi * (radius0 + radius1) * sqrt(
      dx * dx + (radius1 - radius0) ** 2
    )
    if area == 0.0:
      continue
    ####
    normal_length = sqrt(dx * dx + (radius1 - radius0) ** 2)
    normal_x = -(radius1 - radius0) / normal_length
    normal_r = dx / normal_length
    if inner_face:
      neighbors = (state, states[cell_index - 1])
    elif radial_index < radial_count - 1:
      neighbors = (state, states[cell_index + 1])
    else:
      neighbors = (state,)
      area = residual.contact_panel_results_by_axial_cell[
        axial_index
      ].panel.surface_area_m2
      normal_x, normal_r = residual.contact_panel_results_by_axial_cell[
        axial_index
      ].panel.outward_normal
    ####
    wave_sum += area * _face_signal_speed(neighbors, gamma, normal_x, normal_r)
  ####

  volume = residual.cell_volumes_m3_by_axial_radial_index[axial_index][radial_index]
  return request.cfl_number * volume / max(wave_sum, 1.0e-30)
####


def _advance_states(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  residual: AxisymmetricBodyFittedEulerResidual,
  states: Sequence[Sequence[float]],
) -> tuple[tuple[ConservativeState, ...] | None, int, int | None]:
  radial_count = request.source_profile.face_count
  axial_count = len(request.x_edges_m) - 1
  gamma = residual.gamma
  candidate: list[ConservativeState] = []
  total_backtracks = 0
  for axial_index in range(axial_count):
    for radial_index in range(radial_count):
      cell_index = axial_index * radial_count + radial_index
      time_step = _local_pseudo_time_step(
        request,
        residual,
        states,
        axial_index,
        radial_index,
      )
      cell_residual = residual.cell_residuals_by_axial_radial_index[
        axial_index
      ][radial_index]
      accepted: ConservativeState | None = None
      for backtrack in range(request.positivity_backtracking_steps + 1):
        relaxation = 0.5**backtrack
        trial = tuple(
          float(states[cell_index][component])
          - relaxation * time_step * cell_residual[component]
          for component in range(4)
        )
        try:
          _state_thermodynamics(trial, gamma)
        except (ValueError, OverflowError):
          continue
        ####
        accepted = trial  # type: ignore[assignment]
        total_backtracks += backtrack
        break
      ####
      if accepted is None:
        return None, total_backtracks, cell_index
      ####
      candidate.append(accepted)
    ####
  ####
  return tuple(candidate), total_backtracks, None
####


def solve_axisymmetric_body_fitted_euler_pseudo_time(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
) -> AxisymmetricBodyFittedPseudoTimeResult:
  """Advance conservative states and contact geometry to a local fixed point.

  The inlet and outlet traces remain fixed caller data. Each accepted outer
  step first advances all cell states with local CFL pseudo-time steps and
  positivity backtracking, then updates the contact with ``u dot n = 0``.
  Convergence requires simultaneous field, global balance, ambient pressure,
  contact tangency, and shape-change gates. The solver does not place shocks or
  select a physical characteristic outlet.
  """

  if not isinstance(request, AxisymmetricBodyFittedPseudoTimeRequest):
    raise TypeError('request must be an AxisymmetricBodyFittedPseudoTimeRequest')
  ####
  states = request.initial_conservative_states_by_axial_radial_cell
  contact_radii = request.initial_contact_radii_by_axial_station_m
  field_history: list[float] = []
  balance_history: list[float] = []
  pressure_history: list[float] = []
  tangency_history: list[float] = []
  shape_history: list[float] = []
  residual_history: list[float] = []
  positivity_backtracks = 0
  last_shape_change = 0.0

  def retain(
    status: AxisymmetricBodyFittedPseudoTimeStatus,
    iteration_count: int,
    residual: AxisymmetricBodyFittedEulerResidual,
    message: str,
  ) -> AxisymmetricBodyFittedPseudoTimeResult:
    return AxisymmetricBodyFittedPseudoTimeResult(
      request=request,
      status=status,
      iteration_count=iteration_count,
      conservative_states_by_axial_radial_cell=tuple(states),
      contact_radii_by_axial_station_m=tuple(contact_radii),
      residual_history=tuple(residual_history),
      normalized_field_residual_history=tuple(field_history),
      global_balance_history=tuple(balance_history),
      relative_contact_pressure_history=tuple(pressure_history),
      contact_normal_velocity_fraction_history=tuple(tangency_history),
      relative_contact_shape_change_history=tuple(shape_history),
      positivity_backtrack_count=positivity_backtracks,
      final_residual=residual,
      message=message,
    )
  ####

  for iteration in range(request.max_iterations + 1):
    residual = _evaluate_request(request, states, contact_radii)
    metrics = _residual_metrics(request, residual, states, last_shape_change)
    field_residual, global_balance, pressure, tangency, shape_change = metrics
    field_history.append(field_residual)
    balance_history.append(global_balance)
    pressure_history.append(pressure)
    tangency_history.append(tangency)
    shape_history.append(shape_change)
    residual_history.append(max(metrics))
    if (
      field_residual <= request.normalized_field_residual_tolerance
      and global_balance <= request.global_balance_tolerance
      and pressure <= request.relative_contact_pressure_tolerance
      and tangency <= request.contact_normal_velocity_fraction_tolerance
      and shape_change <= request.relative_contact_shape_change_tolerance
    ):
      return retain(
        AxisymmetricBodyFittedPseudoTimeStatus.CONVERGED,
        iteration,
        residual,
        'field, global balance, ambient pressure, contact tangency, and shape gates passed locally',
      )
    ####
    if iteration == request.max_iterations:
      return retain(
        AxisymmetricBodyFittedPseudoTimeStatus.MAX_ITERATIONS,
        iteration,
        residual,
        'maximum pseudo-time iterations reached before every local gate passed',
      )
    ####

    candidate, backtracks, failed_cell = _advance_states(request, residual, states)
    positivity_backtracks += backtracks
    if candidate is None:
      return retain(
        AxisymmetricBodyFittedPseudoTimeStatus.POSITIVITY_FAILURE,
        iteration,
        residual,
        f'positivity backtracking could not advance cell {failed_cell}',
      )
    ####
    candidate_residual = _evaluate_request(request, candidate, contact_radii)
    try:
      shape_update = advance_axisymmetric_contact_shape_from_kinematics(
        candidate_residual,
        relaxation=request.contact_shape_relaxation,
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return retain(
        AxisymmetricBodyFittedPseudoTimeStatus.KINEMATIC_FAILURE,
        iteration,
        residual,
        f'contact kinematic update rejected the state step: {error}',
      )
    ####
    candidate_radii = shape_update.updated_contact_radii_m
    source_radius = request.source_profile.transverse_face_edges_m[-1]
    last_shape_change = max(
      abs(new - old) / max(abs(old), source_radius)
      for old, new in zip(contact_radii, candidate_radii, strict=True)
    )
    states = candidate
    contact_radii = candidate_radii
  ####

  raise RuntimeError('body-fitted pseudo-time iteration exited without a result')
####


class AxisymmetricBodyFittedCoupledRootStatus(str, Enum):
  """Disposition of the simultaneous conservative-field/contact root."""

  CONVERGED = 'converged-coupled-field-contact-root'
  EQUATION_RESIDUAL_NOT_CLOSED = 'coupled-equation-residual-not-closed'
  PHYSICAL_GATES_FAILED = 'equation-root-but-physical-gates-failed'
####


@dataclass(frozen=True, slots=True)
class AxisymmetricBodyFittedContactTraceAudit:
  """Limited radial reconstruction at one ambient-contact panel midpoint."""

  panel_index: int
  radial_cell_count: int
  contact_radius_m: float
  trace_conservative_state: ConservativeState
  pressure_Pa: float
  sound_speed_m_s: float
  outward_normal_velocity_m_s: float
  normal_velocity_fraction_of_sound_speed: float
  relative_pressure_residual: float

  def __post_init__(self) -> None:
    for name in ('panel_index', 'radial_cell_count'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a non-negative integer')
      ####
    ####
    if self.radial_cell_count < 1:
      raise ValueError('radial_cell_count must be positive')
    ####
    state = tuple(float(value) for value in self.trace_conservative_state)
    if len(state) != 4 or any(not isfinite(value) for value in state):
      raise ValueError('trace_conservative_state must contain four finite values')
    ####
    object.__setattr__(self, 'trace_conservative_state', state)
    for name in (
      'contact_radius_m',
      'pressure_Pa',
      'sound_speed_m_s',
      'outward_normal_velocity_m_s',
      'normal_velocity_fraction_of_sound_speed',
      'relative_pressure_residual',
    ):
      value = float(getattr(self, name))
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, value)
    ####
    if self.contact_radius_m <= 0.0 or self.pressure_Pa <= 0.0 or self.sound_speed_m_s <= 0.0:
      raise ValueError('contact trace radius, pressure, and sound speed must be positive')
    ####
    if not isclose(
      self.normal_velocity_fraction_of_sound_speed,
      self.outward_normal_velocity_m_s / self.sound_speed_m_s,
      rel_tol=2.0e-12,
      abs_tol=1.0e-14,
    ):
      raise ValueError('normalized contact trace velocity must replay from dimensional values')
    ####
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'panel_index': self.panel_index,
      'radial_cell_count': self.radial_cell_count,
      'contact_radius_m': self.contact_radius_m,
      'trace_conservative_state': self.trace_conservative_state,
      'pressure_Pa': self.pressure_Pa,
      'sound_speed_m_s': self.sound_speed_m_s,
      'outward_normal_velocity_m_s': self.outward_normal_velocity_m_s,
      'normal_velocity_fraction_of_sound_speed': (
        self.normal_velocity_fraction_of_sound_speed
      ),
      'relative_pressure_residual': self.relative_pressure_residual,
    }
  ####
####


def _reconstruct_contact_trace_audits(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  residual: AxisymmetricBodyFittedEulerResidual,
  states: Sequence[Sequence[float]],
) -> tuple[AxisymmetricBodyFittedContactTraceAudit, ...]:
  """Reconstruct primitive traces from radial cell centers at each contact."""

  radial_count = request.source_profile.face_count
  gamma = residual.gamma
  audits: list[AxisymmetricBodyFittedContactTraceAudit] = []
  for axial_index, panel_result in enumerate(
    residual.contact_panel_results_by_axial_cell
  ):
    edges0 = residual.radial_face_edges_by_axial_station_m[axial_index]
    edges1 = residual.radial_face_edges_by_axial_station_m[axial_index + 1]
    midpoint_edges = tuple(0.5 * (left + right) for left, right in zip(edges0, edges1, strict=True))
    radial_centers = tuple(
      (2.0 / 3.0)
      * (outer**3 - inner**3)
      / (outer**2 - inner**2)
      for inner, outer in zip(midpoint_edges, midpoint_edges[1:])
    )
    cell_states = tuple(
      states[axial_index * radial_count + radial_index]
      for radial_index in range(radial_count)
    )
    primitive_rows = []
    for state in cell_states:
      _, velocity_x, velocity_r, pressure, _, _ = _state_thermodynamics(
        state,
        gamma,
      )
      primitive_rows.append((log(state[0]), velocity_x, velocity_r, log(pressure)))
    ####
    trace_values = []
    outer_index = radial_count - 1
    for component in range(4):
      outer_slope = (
        (primitive_rows[-1][component] - primitive_rows[-2][component])
        / (radial_centers[-1] - radial_centers[-2])
        if radial_count > 1
        else 0.0
      )
      if radial_count > 2:
        inner_slope = (
          (primitive_rows[-2][component] - primitive_rows[-3][component])
          / (radial_centers[-2] - radial_centers[-3])
        )
        slope = (
          2.0 * outer_slope * inner_slope / (outer_slope + inner_slope)
          if outer_slope * inner_slope > 0.0
          else 0.0
        )
      else:
        slope = outer_slope
      ####
      trace_values.append(
        primitive_rows[-1][component]
        + slope * (midpoint_edges[-1] - radial_centers[outer_index])
      )
    ####
    density = exp(trace_values[0])
    velocity_x, velocity_r = trace_values[1:3]
    pressure = exp(trace_values[3])
    total_energy = pressure / (gamma - 1.0) + 0.5 * density * (
      velocity_x * velocity_x + velocity_r * velocity_r
    )
    trace_state: ConservativeState = (
      density,
      density * velocity_x,
      density * velocity_r,
      total_energy,
    )
    _, _, _, _, sound_speed, _ = _state_thermodynamics(trace_state, gamma)
    normal_x, normal_r = panel_result.panel.outward_normal
    normal_velocity = velocity_x * normal_x + velocity_r * normal_r
    audits.append(
      AxisymmetricBodyFittedContactTraceAudit(
        panel_index=axial_index,
        radial_cell_count=radial_count,
        contact_radius_m=midpoint_edges[-1],
        trace_conservative_state=trace_state,
        pressure_Pa=pressure,
        sound_speed_m_s=sound_speed,
        outward_normal_velocity_m_s=normal_velocity,
        normal_velocity_fraction_of_sound_speed=normal_velocity / sound_speed,
        relative_pressure_residual=(pressure - panel_result.panel.ambient_pressure_Pa)
        / panel_result.panel.ambient_pressure_Pa,
      )
    )
  ####
  return tuple(audits)
####


def _fixed_cell_balance_scales(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  residual: AxisymmetricBodyFittedEulerResidual,
  states: Sequence[Sequence[float]],
) -> tuple[tuple[float, float, float, float], ...]:
  """Return fixed characteristic flux scales for the coupled root rows."""

  radial_count = request.source_profile.face_count
  scales: list[tuple[float, float, float, float]] = []
  for axial_index in range(len(request.x_edges_m) - 1):
    radial0 = residual.radial_face_edges_by_axial_station_m[axial_index]
    radial1 = residual.radial_face_edges_by_axial_station_m[axial_index + 1]
    dx = request.x_edges_m[axial_index + 1] - request.x_edges_m[axial_index]
    for radial_index in range(radial_count):
      inner0, outer0 = radial0[radial_index], radial0[radial_index + 1]
      inner1, outer1 = radial1[radial_index], radial1[radial_index + 1]
      perimeter = (
        pi * (outer0 * outer0 - inner0 * inner0)
        + pi * (outer1 * outer1 - inner1 * inner1)
        + pi * (inner0 + inner1) * sqrt(dx * dx + (inner1 - inner0) ** 2)
        + pi * (outer0 + outer1) * sqrt(dx * dx + (outer1 - outer0) ** 2)
      )
      state = states[axial_index * radial_count + radial_index]
      _, velocity_x, velocity_r, pressure, sound_speed, energy = (
        _state_thermodynamics(state, residual.gamma)
      )
      density = state[0]
      speed_squared = velocity_x * velocity_x + velocity_r * velocity_r
      scales.append(
        (
          max(density * sound_speed * perimeter, 1.0e-30),
          max((density * speed_squared + pressure) * perimeter, 1.0e-30),
          max((density * speed_squared + pressure) * perimeter, 1.0e-30),
          max((energy + pressure) * sound_speed * perimeter, 1.0e-30),
        )
      )
    ####
  ####
  return tuple(scales)
####


def _coupled_root_residual_vector(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  residual: AxisymmetricBodyFittedEulerResidual,
  states: Sequence[Sequence[float]],
  cell_scales: Sequence[Sequence[float]],
) -> tuple[float, ...]:
  """Pack fixed-scaled cell balances and normalized contact kinematics."""

  radial_count = request.source_profile.face_count
  vector: list[float] = []
  for axial_index, row in enumerate(residual.cell_residuals_by_axial_radial_index):
    for radial_index, cell_residual in enumerate(row):
      index = axial_index * radial_count + radial_index
      volume = residual.cell_volumes_m3_by_axial_radial_index[axial_index][radial_index]
      vector.extend(
        cell_residual[component] * volume / cell_scales[index][component]
        for component in range(4)
      )
    ####
  ####
  vector.extend(
    audit.normal_velocity_fraction_of_sound_speed
    for audit in _reconstruct_contact_trace_audits(request, residual, states)
  )
  expected_count = 4 * len(states) + len(request.x_edges_m) - 1
  if len(vector) != expected_count or any(not isfinite(value) for value in vector):
    raise ValueError('coupled field/contact residual vector is not finite and square')
  ####
  return tuple(vector)
####


def _coupled_root_jacobian_sparsity(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
):
  """Return the exact local stencil pattern for the coupled residual.

  A finite-volume cell row depends on its own state, axial/radial face
  neighbors, and the contact radii at the two ends of its axial interval.
  A contact-kinematic row depends on the outer three radial states used by
  the limited trace reconstruction and the same two panel radii. Inlet data
  and residual scales are fixed by the request.
  """

  import numpy as np
  from scipy.sparse import coo_matrix

  axial_count = len(request.x_edges_m) - 1
  radial_count = request.source_profile.face_count
  cell_count = axial_count * radial_count
  state_variable_count = 4 * cell_count
  variable_count = state_variable_count + axial_count
  rows: list[int] = []
  columns: list[int] = []

  def contact_variable(station_index: int) -> int | None:
    if station_index == 0:
      return None
    ####
    return state_variable_count + station_index - 1
  ####

  def add_row_dependencies(row_index: int, dependencies: set[int]) -> None:
    rows.extend([row_index] * len(dependencies))
    columns.extend(sorted(dependencies))
  ####

  for axial_index in range(axial_count):
    for radial_index in range(radial_count):
      cell_index = axial_index * radial_count + radial_index
      neighboring_cells = {
        (axial_neighbor, radial_neighbor)
        for axial_neighbor in (axial_index - 1, axial_index, axial_index + 1)
        for radial_neighbor in (radial_index - 1, radial_index, radial_index + 1)
        if 0 <= axial_neighbor < axial_count
        and 0 <= radial_neighbor < radial_count
        and (
          axial_neighbor == axial_index
          or radial_neighbor == radial_index
        )
      }
      dependencies = {
        variable
        for neighbor_axial, neighbor_radial in neighboring_cells
        for variable in range(
          4 * (neighbor_axial * radial_count + neighbor_radial),
          4 * (neighbor_axial * radial_count + neighbor_radial) + 4,
        )
      }
      for station_index in (axial_index, axial_index + 1):
        shape_variable = contact_variable(station_index)
        if shape_variable is not None:
          dependencies.add(shape_variable)
        ####
      ####
      for component in range(4):
        add_row_dependencies(4 * cell_index + component, dependencies)
      ####
    ####

    contact_dependencies = {
      variable
      for radial_neighbor in range(max(0, radial_count - 3), radial_count)
      for variable in range(
        4 * (axial_index * radial_count + radial_neighbor),
        4 * (axial_index * radial_count + radial_neighbor) + 4,
      )
    }
    for station_index in (axial_index, axial_index + 1):
      shape_variable = contact_variable(station_index)
      if shape_variable is not None:
        contact_dependencies.add(shape_variable)
      ####
    ####
    add_row_dependencies(state_variable_count + axial_index, contact_dependencies)
  ####

  if len(rows) != len(columns) or len(set(rows)) != variable_count:
    raise RuntimeError('coupled-root Jacobian sparsity assembly is inconsistent')
  ####
  return coo_matrix(
    (np.ones(len(rows), dtype=bool), (rows, columns)),
    shape=(variable_count, variable_count),
    dtype=bool,
  ).tocsr()
####


def _encode_coupled_root_variables(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  states: Sequence[Sequence[float]],
  contact_radii: Sequence[float],
) -> tuple[float, ...]:
  gamma = request.source_profile.gamma_by_face[0]
  variables: list[float] = []
  for state in states:
    _, velocity_x, velocity_r, pressure, _, _ = _state_thermodynamics(state, gamma)
    variables.extend((log(state[0]), velocity_x, velocity_r, log(pressure)))
  ####
  source_radius = request.source_profile.transverse_face_edges_m[-1]
  variables.extend(log(radius / source_radius) for radius in contact_radii[1:])
  return tuple(variables)
####


def _decode_coupled_root_variables(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  variables: Sequence[float],
) -> tuple[tuple[ConservativeState, ...], tuple[float, ...]]:
  gamma = request.source_profile.gamma_by_face[0]
  cell_count = len(request.initial_conservative_states_by_axial_radial_cell)
  states: list[ConservativeState] = []
  for cell_index in range(cell_count):
    log_density, velocity_x, velocity_r, log_pressure = variables[
      4 * cell_index : 4 * cell_index + 4
    ]
    density = exp(log_density)
    pressure = exp(log_pressure)
    states.append(
      (
        density,
        density * velocity_x,
        density * velocity_r,
        pressure / (gamma - 1.0)
        + 0.5 * density * (velocity_x * velocity_x + velocity_r * velocity_r),
      )
    )
  ####
  source_radius = request.source_profile.transverse_face_edges_m[-1]
  contact_radii = (
    source_radius,
    *(
      source_radius * exp(value)
      for value in variables[4 * cell_count :]
    ),
  )
  return tuple(states), tuple(contact_radii)
####


@dataclass(frozen=True, slots=True)
class AxisymmetricBodyFittedCoupledRootResult:
  """Replayable result for the simultaneous local field/contact root."""

  request: AxisymmetricBodyFittedPseudoTimeRequest
  status: AxisymmetricBodyFittedCoupledRootStatus
  optimizer_success: bool
  optimizer_message: str
  function_evaluation_count: int
  residual_tolerance: float
  conservative_states_by_axial_radial_cell: tuple[ConservativeState, ...]
  contact_radii_by_axial_station_m: tuple[float, ...]
  field_contact_residual_vector: tuple[float, ...]
  contact_trace_audits: tuple[AxisymmetricBodyFittedContactTraceAudit, ...]
  final_residual: AxisymmetricBodyFittedEulerResidual
  normalized_field_residual: float
  global_relative_balance_residual: float
  max_relative_contact_pressure_residual: float
  max_contact_normal_velocity_fraction: float
  global_coupling_verified: bool = False
  source_output_match_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not isinstance(self.request, AxisymmetricBodyFittedPseudoTimeRequest):
      raise TypeError('request must be an AxisymmetricBodyFittedPseudoTimeRequest')
    ####
    if not isinstance(self.status, AxisymmetricBodyFittedCoupledRootStatus):
      raise TypeError('status must be an AxisymmetricBodyFittedCoupledRootStatus')
    ####
    if not isinstance(self.optimizer_success, bool):
      raise TypeError('optimizer_success must be a bool')
    ####
    if (
      isinstance(self.function_evaluation_count, bool)
      or not isinstance(self.function_evaluation_count, int)
      or self.function_evaluation_count < 1
    ):
      raise ValueError('function_evaluation_count must be positive')
    ####
    tolerance = float(self.residual_tolerance)
    if not isfinite(tolerance) or tolerance <= 0.0:
      raise ValueError('residual_tolerance must be finite and positive')
    ####
    object.__setattr__(self, 'residual_tolerance', tolerance)

    states = tuple(
      tuple(float(value) for value in state)
      for state in self.conservative_states_by_axial_radial_cell
    )
    radii = tuple(float(value) for value in self.contact_radii_by_axial_station_m)
    if len(states) != len(self.request.initial_conservative_states_by_axial_radial_cell):
      raise ValueError('result states must match the exact request mesh')
    ####
    if len(radii) != len(self.request.initial_contact_radii_by_axial_station_m):
      raise ValueError('result contact radii must match the exact request mesh')
    ####
    gamma = self.request.source_profile.gamma_by_face[0]
    for state in states:
      _state_thermodynamics(state, gamma)
    ####
    if any(not isfinite(radius) or radius <= 0.0 for radius in radii):
      raise ValueError('coupled result radii must be finite and positive')
    ####
    if radii[0] != self.request.source_profile.transverse_face_edges_m[-1]:
      raise ValueError('coupled result must preserve the exact source radius')
    ####
    object.__setattr__(self, 'conservative_states_by_axial_radial_cell', states)
    object.__setattr__(self, 'contact_radii_by_axial_station_m', radii)

    if not isinstance(self.final_residual, AxisymmetricBodyFittedEulerResidual):
      raise TypeError('final_residual must be an AxisymmetricBodyFittedEulerResidual')
    ####
    replayed_residual = _evaluate_request(self.request, states, radii)
    if replayed_residual != self.final_residual:
      raise ValueError('final residual must replay from exact source, state, and shape')
    ####
    scales = _fixed_cell_balance_scales(
      self.request,
      _evaluate_request(
        self.request,
        self.request.initial_conservative_states_by_axial_radial_cell,
        self.request.initial_contact_radii_by_axial_station_m,
      ),
      self.request.initial_conservative_states_by_axial_radial_cell,
    )
    expected_vector = _coupled_root_residual_vector(
      self.request,
      replayed_residual,
      states,
      scales,
    )
    vector = tuple(float(value) for value in self.field_contact_residual_vector)
    expected_count = (
      4 * len(states) + len(self.request.x_edges_m) - 1
    )
    if len(vector) != expected_count or any(not isfinite(value) for value in vector):
      raise ValueError('field_contact_residual_vector must be finite and square')
    ####
    if vector != expected_vector:
      raise ValueError('field/contact residual vector must replay from the retained state')
    ####
    object.__setattr__(self, 'field_contact_residual_vector', vector)

    expected_trace_audits = _reconstruct_contact_trace_audits(
      self.request,
      replayed_residual,
      states,
    )
    trace_audits = tuple(self.contact_trace_audits)
    if trace_audits != expected_trace_audits:
      raise ValueError('contact trace audits must replay from the exact final field')
    ####
    object.__setattr__(self, 'contact_trace_audits', trace_audits)

    field, balance, _, _, _ = _residual_metrics(
      self.request,
      replayed_residual,
      states,
      0.0,
    )
    pressure = max(abs(audit.relative_pressure_residual) for audit in trace_audits)
    tangency = max(
      abs(audit.normal_velocity_fraction_of_sound_speed)
      for audit in trace_audits
    )
    for name, actual, expected in (
      ('normalized_field_residual', self.normalized_field_residual, field),
      ('global_relative_balance_residual', self.global_relative_balance_residual, balance),
      ('max_relative_contact_pressure_residual', self.max_relative_contact_pressure_residual, pressure),
      ('max_contact_normal_velocity_fraction', self.max_contact_normal_velocity_fraction, tangency),
    ):
      value = float(actual)
      if not isfinite(value) or value < 0.0 or not isclose(
        value,
        expected,
        rel_tol=2.0e-12,
        abs_tol=1.0e-14,
      ):
        raise ValueError(f'{name} must replay from the exact final residual')
      ####
      object.__setattr__(self, name, value)
    ####

    expected_status = _coupled_root_status(
      self.request,
      vector,
      tolerance,
      field,
      balance,
      pressure,
      tangency,
    )
    if self.status is not expected_status:
      raise ValueError('coupled root status must match replayed equation and physical gates')
    ####
    if not isinstance(self.optimizer_message, str):
      raise TypeError('optimizer_message must be a string')
    ####
    for name in (
      'global_coupling_verified',
      'source_output_match_verified',
      'production_claim_allowed',
    ):
      if getattr(self, name) is not False:
        raise ValueError('a local body-fitted root cannot promote plume claims')
      ####
    ####
  ####

  @property
  def variable_count(self) -> int:
    return 4 * len(self.conservative_states_by_axial_radial_cell) + len(
      self.contact_radii_by_axial_station_m
    ) - 1
  ####

  @property
  def equation_count(self) -> int:
    return len(self.field_contact_residual_vector)
  ####

  @property
  def max_scaled_equation_residual(self) -> float:
    return max(abs(value) for value in self.field_contact_residual_vector)
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-body-fitted-coupled-root-v1',
      'status': self.status.value,
      'source_profile_fingerprint': self.request.source_profile_fingerprint,
      'optimizer_success': self.optimizer_success,
      'optimizer_message': self.optimizer_message,
      'function_evaluation_count': self.function_evaluation_count,
      'variable_count': self.variable_count,
      'equation_count': self.equation_count,
      'max_scaled_equation_residual': self.max_scaled_equation_residual,
      'normalized_field_residual': self.normalized_field_residual,
      'global_relative_balance_residual': self.global_relative_balance_residual,
      'max_relative_contact_pressure_residual': (
        self.max_relative_contact_pressure_residual
      ),
      'max_contact_normal_velocity_fraction': (
        self.max_contact_normal_velocity_fraction
      ),
      'conservative_states_by_axial_radial_cell': (
        self.conservative_states_by_axial_radial_cell
      ),
      'contact_radii_by_axial_station_m': self.contact_radii_by_axial_station_m,
      'field_contact_residual_vector': self.field_contact_residual_vector,
      'contact_trace_audits': tuple(
        audit.as_report() for audit in self.contact_trace_audits
      ),
      'final_residual': self.final_residual.as_report(),
      'global_coupling_verified': False,
      'source_output_match_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def _coupled_root_status(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  vector: Sequence[float],
  residual_tolerance: float,
  field_residual: float,
  global_balance: float,
  pressure_residual: float,
  contact_tangency: float,
) -> AxisymmetricBodyFittedCoupledRootStatus:
  cell_row_count = 4 * len(
    request.initial_conservative_states_by_axial_radial_cell
  )
  if (
    max((abs(value) for value in vector), default=float('inf')) > residual_tolerance
    or field_residual > request.normalized_field_residual_tolerance
    or contact_tangency > request.contact_normal_velocity_fraction_tolerance
  ):
    return AxisymmetricBodyFittedCoupledRootStatus.EQUATION_RESIDUAL_NOT_CLOSED
  ####
  if (
    global_balance > request.global_balance_tolerance
    or pressure_residual > request.relative_contact_pressure_tolerance
  ):
    return AxisymmetricBodyFittedCoupledRootStatus.PHYSICAL_GATES_FAILED
  ####
  if len(vector) != cell_row_count + len(request.x_edges_m) - 1:
    return AxisymmetricBodyFittedCoupledRootStatus.EQUATION_RESIDUAL_NOT_CLOSED
  ####
  return AxisymmetricBodyFittedCoupledRootStatus.CONVERGED
####


def solve_axisymmetric_body_fitted_euler_coupled_root(
  request: AxisymmetricBodyFittedPseudoTimeRequest,
  *,
  max_function_evaluations: int = 300,
  residual_tolerance: float = 1.0e-8,
  finite_difference_relative_step: float = 1.0e-6,
) -> AxisymmetricBodyFittedCoupledRootResult:
  """Solve the square conservative field/contact system simultaneously.

  Cell states use positive-density/pressure primitive coordinates; contact
  ordinates use logarithmic radius ratios with the exact source radius pinned.
  The residual contains four fixed-scaled cell Euler balances per cell and
  one sound-speed-normalized contact-kinematic row per panel. Pressure
  matching, global balance, and the equation residual are checked separately.
  Finite differences use the exact local residual stencil so larger research
  meshes can be studied without constructing a dense Jacobian.
  A converged local root still does not prove source/shock feedback, mesh
  refinement, external validity, or production eligibility.
  """

  if not isinstance(request, AxisymmetricBodyFittedPseudoTimeRequest):
    raise TypeError('request must be an AxisymmetricBodyFittedPseudoTimeRequest')
  ####
  if (
    isinstance(max_function_evaluations, bool)
    or not isinstance(max_function_evaluations, int)
    or max_function_evaluations < 1
  ):
    raise ValueError('max_function_evaluations must be a positive integer')
  ####
  tolerance = float(residual_tolerance)
  difference_step = float(finite_difference_relative_step)
  if not isfinite(tolerance) or tolerance <= 0.0:
    raise ValueError('residual_tolerance must be finite and positive')
  ####
  if not isfinite(difference_step) or difference_step <= 0.0:
    raise ValueError('finite_difference_relative_step must be finite and positive')
  ####

  import numpy as np
  from scipy.optimize import least_squares

  initial_states = request.initial_conservative_states_by_axial_radial_cell
  initial_radii = request.initial_contact_radii_by_axial_station_m
  initial_residual = _evaluate_request(request, initial_states, initial_radii)
  cell_scales = _fixed_cell_balance_scales(
    request,
    initial_residual,
    initial_states,
  )
  initial_variables = _encode_coupled_root_variables(
    request,
    initial_states,
    initial_radii,
  )
  cell_count = len(initial_states)
  variable_count = 4 * cell_count + len(request.x_edges_m) - 1
  if len(initial_variables) != variable_count:
    raise ValueError('coupled state and contact variable count is not square')
  ####

  lower_bounds: list[float] = []
  upper_bounds: list[float] = []
  for _ in initial_states:
    lower_bounds.extend((-60.0, -1.0e6, -1.0e6, -60.0))
    upper_bounds.extend((60.0, 1.0e6, 1.0e6, 60.0))
  ####
  lower_bounds.extend(-10.0 for _ in range(len(request.x_edges_m) - 1))
  upper_bounds.extend(10.0 for _ in range(len(request.x_edges_m) - 1))

  def evaluate(variables):
    states, contact_radii = _decode_coupled_root_variables(request, variables)
    field = _evaluate_request(request, states, contact_radii)
    return np.asarray(
      _coupled_root_residual_vector(request, field, states, cell_scales),
      dtype=float,
    )
  ####

  optimized = least_squares(
    evaluate,
    np.asarray(initial_variables, dtype=float),
    bounds=(np.asarray(lower_bounds), np.asarray(upper_bounds)),
    method='trf',
    jac='2-point',
    jac_sparsity=_coupled_root_jacobian_sparsity(request),
    tr_options={
      'atol': 1.0e-12,
      'btol': 1.0e-12,
      'conlim': 1.0e12,
      'maxiter': max(100, 10 * variable_count),
      'regularize': False,
    },
    diff_step=difference_step,
    x_scale='jac',
    ftol=tolerance,
    xtol=tolerance,
    gtol=tolerance,
    max_nfev=max_function_evaluations,
  )
  states, contact_radii = _decode_coupled_root_variables(request, optimized.x)
  final_residual = _evaluate_request(request, states, contact_radii)
  residual_vector = _coupled_root_residual_vector(
    request,
    final_residual,
    states,
    cell_scales,
  )
  field, balance, _, _, _ = _residual_metrics(
    request,
    final_residual,
    states,
    0.0,
  )
  contact_trace_audits = _reconstruct_contact_trace_audits(
    request,
    final_residual,
    states,
  )
  pressure = max(
    abs(audit.relative_pressure_residual)
    for audit in contact_trace_audits
  )
  tangency = max(
    abs(audit.normal_velocity_fraction_of_sound_speed)
    for audit in contact_trace_audits
  )
  status = _coupled_root_status(
    request,
    residual_vector,
    tolerance,
    field,
    balance,
    pressure,
    tangency,
  )
  return AxisymmetricBodyFittedCoupledRootResult(
    request=request,
    status=status,
    optimizer_success=bool(optimized.success),
    optimizer_message=str(optimized.message),
    function_evaluation_count=int(optimized.nfev),
    residual_tolerance=tolerance,
    conservative_states_by_axial_radial_cell=states,
    contact_radii_by_axial_station_m=contact_radii,
    field_contact_residual_vector=residual_vector,
    contact_trace_audits=contact_trace_audits,
    final_residual=final_residual,
    normalized_field_residual=field,
    global_relative_balance_residual=balance,
    max_relative_contact_pressure_residual=pressure,
    max_contact_normal_velocity_fraction=tangency,
  )
####
