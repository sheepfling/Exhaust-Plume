"""Research-only coupled Euler/free-boundary continuation for the MOC lane.

The existing mixed-regime variable-entropy model is a valuable, fast
reference, but it maps pressure and entropy along prescribed stream tubes.  A
canonical downstream closure needs a field solve that carries the conservative
Euler state while the ambient boundary and its geometry are updated together.

This module provides the first bounded implementation of that higher-fidelity
step.  It is deliberately restricted to a calorically perfect gas with one
constant ``gamma`` and a supplied total temperature.  The result exposes the
mesh, conservative state, boundary residuals, and solver diagnostics, but it
never grants canonical or production status.  An independent validator and
external validation data remain separate promotion gates.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
import hashlib
import json
from math import fsum, hypot, isfinite, log, sqrt
from types import MappingProxyType
from typing import Any

import numpy as np

from exhaust_plume.models.moc.chain import (
  MocChainTerminationDecision,
  MocChainTerminationReason,
)
from exhaust_plume.models.moc.reflected_domain_mixed_regime import (
  MocReflectedDomainMixedRegimeBoundaryRequest,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_state_equation import (
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
)
from exhaust_plume.models.moc.transonic_transition import (
  MocTransonicTransitionAudit,
  MocTransonicTransitionRequest,
  MocTransonicTransitionResult,
  MocTransonicTransitionStatus,
  MocTransonicShockGeometryAudit,
  MocTransonicShockGeometryRequest,
  MocTransonicShockGeometryResult,
  measure_moc_transonic_shock_geometry,
  measure_moc_transonic_transition,
  solve_moc_transonic_shock_geometry,
  solve_moc_transonic_transition,
)
from exhaust_plume.models.moc.transonic_interface import (
  MocTransonicShockInterfaceFieldPlacementResult,
  MocTransonicShockInterfaceProfile,
  MocTransonicShockInterfaceResult,
  MocTransonicShockInterfaceStatus,
)
from exhaust_plume.models.moc.field_continuation import (
  MocPhysicalFieldContinuationProfile,
  MocPhysicalFieldContinuationProfileResult,
)
from exhaust_plume.models.moc.physical_field_shock_front import (
  MocPhysicalFieldShockFrontConditionResult,
)
from exhaust_plume.models.moc.moving_mixed_regime_interface import (
  MocMovingMixedRegimeInterfaceResult,
  measure_moc_moving_mixed_regime_interface,
)
from exhaust_plume.models.moc.coupled_euler_restart_seed import (
  MocCoupledEulerContinuationInitialStateSeed,
  build_moc_coupled_euler_continuation_initial_state_seed,
)
from exhaust_plume.models.moc.free_boundary_residual import (
  assemble_field_contact_residual_vector,
  contact_kinematic_residuals_m_s,
)

__all__ = (
  'MocReflectedDomainCoupledEulerFreeBoundaryStatus',
  'MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode',
  'MocReflectedDomainCoupledEulerFreeBoundaryFluxMode',
  'MocReflectedDomainCoupledEulerCenterlineFluxMode',
  'MocReflectedDomainCoupledEulerFreeBoundaryFluxTarget',
  'MocReflectedDomainCoupledEulerInletBoundaryMode',
  'MocReflectedDomainCoupledEulerSubsonicPressureBudgetStatus',
  'MocReflectedDomainCoupledEulerSubsonicPressureBudget',
  'MocReflectedDomainCoupledEulerPressureProfileCompatibilityStatus',
  'MocReflectedDomainCoupledEulerPressureProfileCompatibility',
  'MocReflectedDomainCoupledEulerControlSectionCompatibilityStatus',
  'MocReflectedDomainCoupledEulerControlSectionCompatibility',
  'MocReflectedDomainCoupledEulerTransonicFrontierCompatibilityStatus',
  'MocReflectedDomainCoupledEulerTransonicFrontierCompatibility',
  'MocReflectedDomainCoupledEulerTransonicShockStateCompatibilityStatus',
  'MocReflectedDomainCoupledEulerTransonicShockStateCompatibility',
  'MocReflectedDomainCoupledEulerFreeBoundaryRequest',
  'MocReflectedDomainCoupledEulerResidualLinearization',
  'MocCoupledEulerContinuationInitialStateSeed',
  'MocReflectedDomainCoupledEulerInletCharacteristicCompatibilityStatus',
  'MocReflectedDomainCoupledEulerInletCharacteristicCompatibility',
  'MocReflectedDomainCoupledEulerFreeBoundaryResult',
  'MocPhysicalFieldContinuationProfile',
  'MocPhysicalFieldContinuationProfileResult',
  'MocPhysicalFieldShockFrontConditionResult',
  'PHYSICAL_FIELD_EXACT_INITIAL_STATE_SOURCE',
  'build_reflected_domain_coupled_euler_free_boundary_request',
  'build_moc_coupled_euler_continuation_initial_state_seed',
  'assess_reflected_domain_coupled_euler_subsonic_pressure_budget',
  'assess_reflected_domain_coupled_euler_pressure_profile_compatibility',
  'assess_reflected_domain_coupled_euler_transonic_transition',
  'assess_reflected_domain_coupled_euler_control_section_compatibility',
  'assess_reflected_domain_coupled_euler_transonic_frontier_compatibility',
  'assess_reflected_domain_coupled_euler_transonic_shock_state_compatibility',
  'solve_reflected_domain_coupled_euler_free_boundary_from_mixed_regime_request',
  'solve_reflected_domain_coupled_euler_free_boundary',
  'linearize_source_bound_coupled_euler_free_boundary',
)


COUPLED_EULER_FREE_BOUNDARY_MODEL = (
  'research-coupled-calorically-perfect-euler-free-boundary'
)
COUPLED_EULER_FREE_BOUNDARY_FLUX_MODEL = (
  'specified-pressure-material-streamline-v1'
)
PHYSICAL_FIELD_AMBIENT_NEIGHBOR_PRESSURE_PROFILE_SOURCE = (
  'solver-owned-physical-field-ambient-neighbor-pressure-profile-v1'
)
PHYSICAL_FIELD_AMBIENT_NEIGHBOR_GEOMETRY_PROFILE_SOURCE = (
  'solver-owned-physical-field-ambient-neighbor-geometry-profile-v1'
)
PHYSICAL_FIELD_EXACT_INITIAL_STATE_SOURCE = (
  'solver-owned-exact-physical-field-samples-v1'
)
CONSERVATIVE_AMBIENT_ENTRAINMENT_MECHANISM_ID = (
  'solver-owned-conservative-ambient-entrainment-v1'
)
CONSERVATIVE_AMBIENT_MASS_SOURCE_MECHANISM_ID = (
  'solver-owned-conservative-ambient-mass-source-v1'
)
_CHANNEL_NAMES = (
  'mass',
  'streamwise_momentum',
  'transverse_momentum',
  'energy',
  'euler',
)


def _entropy_closure_profile_fields(
  profile: Any,
  mixed_regime_request: Any,
  axial_cell_count: int,
) -> tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...], float]:
  """Validate the structural entropy-profile contract without a validation import.

  The validation lane owns the concrete profile type.  The coupled solver
  consumes its structural contract here so the model layer does not import
  the validation layer and create a circular dependency.
  """

  required_attributes = (
    'source_closure_fingerprint',
    'source_perimeter_contract_source',
    'x_stations_m',
    'total_pressure_Pa',
    'target_static_pressure_Pa',
    'reference_total_pressure_Pa',
    'additional_total_pressure_loss_fraction',
    'minimum_required_total_pressure_loss_fraction',
    'relaxation_fraction',
    'as_report',
  )
  if any(not hasattr(profile, name) for name in required_attributes):
    raise TypeError(
      'entropy_closure_profile must expose the typed total-pressure loss '
      'profile contract'
    )
  ####
  if not callable(profile.as_report):
    raise TypeError('entropy_closure_profile.as_report must be callable')
  ####
  if str(profile.source_closure_fingerprint) != str(
    mixed_regime_request.closure_fingerprint
  ):
    raise ValueError(
      'entropy_closure_profile must retain the exact mixed-regime closure '
      'fingerprint'
    )
  ####
  expected_contract_source = mixed_regime_request.perimeter_contract_source
  if expected_contract_source is None:
    raise ValueError(
      'mixed-regime request must retain a perimeter contract source before '
      'an entropy profile can be consumed'
    )
  ####
  if str(profile.source_perimeter_contract_source) != str(
    expected_contract_source
  ):
    raise ValueError(
      'entropy_closure_profile must retain the exact perimeter contract source'
    )
  ####
  x_stations = tuple(float(value) for value in profile.x_stations_m)
  total_pressure = tuple(float(value) for value in profile.total_pressure_Pa)
  static_pressure = tuple(
    float(value) for value in profile.target_static_pressure_Pa
  )
  if not (
    len(x_stations)
    == len(total_pressure)
    == len(static_pressure)
    == axial_cell_count
  ):
    raise ValueError(
      'entropy_closure_profile must contain one aligned station per axial '
      'cell column'
    )
  ####
  if any(not isfinite(value) for value in x_stations):
    raise ValueError('entropy_closure_profile stations must be finite')
  ####
  if any(
    second <= first
    for first, second in zip(x_stations, x_stations[1:])
  ):
    raise ValueError(
      'entropy_closure_profile stations must be strictly downstream ordered'
    )
  ####
  if any(
    not isfinite(value) or value <= 0.0
    for value in (*total_pressure, *static_pressure)
  ):
    raise ValueError(
      'entropy_closure_profile pressures must be finite and positive'
    )
  ####
  if any(
    second > first * (1.0 + 1.0e-10)
    for first, second in zip(total_pressure, total_pressure[1:])
  ):
    raise ValueError(
      'entropy_closure_profile total pressure must be non-increasing'
    )
  ####
  ambient_pressure = float(mixed_regime_request.ambient_pressure_Pa)
  if any(
    abs(value - ambient_pressure) > 1.0e-8 * max(ambient_pressure, 1.0)
    for value in static_pressure
  ):
    raise ValueError(
      'entropy_closure_profile static targets must equal the exact ambient '
      'pressure carried by the mixed-regime request'
    )
  ####
  reference_pressure = float(profile.reference_total_pressure_Pa)
  if abs(reference_pressure - total_pressure[0]) > 1.0e-10 * max(
    reference_pressure,
    total_pressure[0],
    1.0,
  ):
    raise ValueError(
      'entropy_closure_profile reference pressure must match its first sample'
    )
  ####
  loss_fraction = float(profile.additional_total_pressure_loss_fraction)
  minimum_loss = float(profile.minimum_required_total_pressure_loss_fraction)
  measured_loss = 1.0 - total_pressure[-1] / total_pressure[0]
  if not 0.0 <= loss_fraction < 1.0 or not 0.0 <= minimum_loss < 1.0:
    raise ValueError(
      'entropy_closure_profile loss fractions must lie in the [0, 1) interval'
    )
  ####
  if abs(measured_loss - loss_fraction) > 1.0e-9:
    raise ValueError(
      'entropy_closure_profile loss fraction must match its endpoints'
    )
  ####
  if loss_fraction + 1.0e-10 < minimum_loss:
    raise ValueError(
      'entropy_closure_profile does not supply the retained minimum loss budget'
    )
  ####
  relaxation_fraction = float(profile.relaxation_fraction)
  if not isfinite(relaxation_fraction) or not 0.0 < relaxation_fraction <= 1.0:
    raise ValueError(
      'entropy_closure_profile relaxation_fraction must lie in the (0, 1] '
      'interval'
    )
  ####
  return x_stations, total_pressure, static_pressure, relaxation_fraction
####


def _upstream_state_equation_target_fields(
  equation: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
  mixed_regime_request: Any,
  axial_cell_count: int,
) -> tuple[
  tuple[tuple[float, float], ...],
  tuple[tuple[float, float, float, float], ...],
  tuple[float, ...],
]:
  """Validate and return the exact free-boundary target frame.

  The upstream equation is a model-layer research result, so the coupled
  field consumes its typed contract directly instead of importing a
  validation-layer wrapper.  Its target nodes are the free-boundary nodes and
  its entropy-closed segment states are the free-boundary cell-column states.
  """

  if not isinstance(
    equation,
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
  ):
    raise TypeError(
      'upstream_state_equation must be a typed upstream state-equation result'
    )
  ####
  if equation.request is None or not equation.research_state_equation_consumed:
    raise ValueError(
      'upstream_state_equation must retain exact independently consumed '
      'state/entropy evidence'
    )
  ####
  if equation.source_closure is not mixed_regime_request.closure:
    raise ValueError(
      'upstream_state_equation must retain the exact mixed-regime closure object'
    )
  ####
  if equation.request.closure is not mixed_regime_request.closure:
    raise ValueError(
      'upstream_state_equation request must retain the exact mixed-regime '
      'closure object'
    )
  ####
  points = tuple(
    (float(point[0]), float(point[1]))
    for point in equation.request.target_points_m
  )
  states = tuple(
    tuple(float(value) for value in state)
    for state in equation.entropy_closed_target_profile
  )
  if len(points) != axial_cell_count + 1:
    raise ValueError(
      'upstream_state_equation target nodes must match the free-boundary '
      'node count exactly'
    )
  ####
  if len(states) != axial_cell_count:
    raise ValueError(
      'upstream_state_equation entropy-closed states must match the '
      'free-boundary cell count exactly'
    )
  ####
  if any(
    len(state) != 4 or any(not isfinite(value) for value in state)
    for state in states
  ):
    raise ValueError(
      'upstream_state_equation entropy-closed states must be finite four-tuples'
    )
  ####
  if any(
    any(not isfinite(value) for value in point)
    for point in points
  ):
    raise ValueError('upstream_state_equation target nodes must be finite')
  ####
  if any(
    second[0] <= first[0]
    for first, second in zip(points, points[1:])
  ):
    raise ValueError(
      'upstream_state_equation target nodes must be strictly downstream ordered'
    )
  ####
  profile_x = tuple(
    0.5 * (first[0] + second[0])
    for first, second in zip(points, points[1:])
  )
  return points, states, profile_x
####


def _coordinate_profile_matches(
  actual: tuple[float, ...],
  expected: tuple[float, ...],
) -> bool:
  """Compare one retained coordinate profile within the solver frame tolerance."""

  if len(actual) != len(expected):
    return False
  ####
  scale = max(
    1.0,
    *(abs(value) for value in (*actual, *expected)),
  )
  return bool(
    np.allclose(
      np.asarray(actual, dtype=float),
      np.asarray(expected, dtype=float),
      rtol=0.0,
      atol=1.0e-9 * scale,
    )
  )
####


def _source_expansion_fan_inlet_result_fields(
  result: Any,
  mixed_regime_request: MocReflectedDomainMixedRegimeBoundaryRequest,
  reference_total_temperature_K: float,
  gas_constant_J_kgK: float,
  transverse_cell_count: int,
) -> tuple[float, float, float, tuple[tuple[float, float, float, float], ...]]:
  """Check the structural contract of an independently audited fan inlet."""

  if any(
    not hasattr(result, attribute)
    for attribute in (
      'request',
      'profile',
      'independent_measurement',
      'source_closure_fingerprint',
      'converged',
      'global_coupling_verified',
      'production_claim_allowed',
      'as_report',
    )
  ):
    raise TypeError('source fan inlet must retain the typed audited result contract')
  ####
  if not callable(result.as_report) or result.converged is not True:
    raise ValueError('source fan inlet result must pass its independent audit')
  ####
  if result.global_coupling_verified is not False or result.production_claim_allowed is not False:
    raise ValueError('source fan inlet result must retain its research-only claim ceiling')
  ####
  inlet_request = result.request
  profile = result.profile
  audit = result.independent_measurement
  if inlet_request is None or profile is None or audit is None:
    raise ValueError('source fan inlet result must retain request, profile, and audit')
  ####
  if (
    not getattr(audit, 'converged', False)
    or getattr(audit, 'request', None) is not inlet_request
    or getattr(audit, 'profile', None) is not profile
  ):
    raise ValueError('source fan inlet audit must bind the exact request and profile')
  ####
  closure_result = getattr(inlet_request, 'closure_result', None)
  closure_request = getattr(closure_result, 'request', None)
  if (
    closure_request is None
    or getattr(closure_request, 'closure', None) is not mixed_regime_request.closure
    or getattr(inlet_request, 'source_closure_fingerprint', None)
    != mixed_regime_request.closure_fingerprint
    or getattr(profile, 'source_closure_fingerprint', None)
    != mixed_regime_request.closure_fingerprint
    or result.source_closure_fingerprint != mixed_regime_request.closure_fingerprint
  ):
    raise ValueError('source fan inlet must retain the exact upstream closure lineage')
  ####
  expected_temperature = float(reference_total_temperature_K)
  expected_gas_constant = float(gas_constant_J_kgK)
  if (
    abs(float(inlet_request.reference_total_temperature_K) - expected_temperature)
    > 1.0e-10 * max(abs(expected_temperature), 1.0)
    or abs(float(inlet_request.gas_constant_J_kgK) - expected_gas_constant)
    > 1.0e-10 * max(abs(expected_gas_constant), 1.0)
  ):
    raise ValueError('source fan inlet thermodynamics must match the Euler request')
  ####
  samples = tuple(profile.samples)
  if len(samples) != transverse_cell_count:
    raise ValueError(
      'source fan inlet face count must exactly match the transverse mesh; '
      'interpolation is not permitted'
    )
  ####
  x_value = float(profile.cross_section_x_m)
  lower = float(profile.lower_ordinate_m)
  upper = float(profile.upper_ordinate_m)
  expected_gamma = float(mixed_regime_request.control_section.samples[0].gamma)
  if not all(isfinite(value) for value in (x_value, lower, upper)) or upper <= lower:
    raise ValueError('source fan inlet cross-section geometry must be finite and positive')
  ####
  control_x = float(mixed_regime_request.control_section.points_m[0][0])
  if x_value <= control_x:
    raise ValueError('source fan inlet plane must be downstream of the upstream control section')
  ####
  states: list[tuple[float, float, float, float]] = []
  previous_y = lower
  for index, sample in enumerate(samples):
    point = tuple(float(value) for value in sample.point_m)
    state = sample.state
    conservative = tuple(
      float(value)
      for value in sample.conservative_state_rho_rhou_rhov_E
    )
    if (
      sample.face_index != index
      or len(point) != 2
      or abs(point[0] - x_value) > 1.0e-10
      or not lower < point[1] < upper
      or point[1] <= previous_y
      or abs(float(state.x_m) - point[0]) > 1.0e-10
      or abs(float(state.y_m) - point[1]) > 1.0e-10
      or abs(float(state.gamma) - expected_gamma) > 1.0e-10
      or float(state.mach) <= 1.0
      or len(conservative) != 4
      or any(not isfinite(value) for value in conservative)
      or conservative[0] <= 0.0
    ):
      raise ValueError('source fan inlet samples do not match the exact supersonic mesh frame')
    ####
    states.append(conservative)
    previous_y = point[1]
  ####
  return x_value, lower, upper, tuple(states)
####


def _ambient_entrainment_profile_fields(
  profile: Any,
  ambient_pressure: float,
  axial_cell_count: int,
) -> tuple[
  tuple[float, ...],
  tuple[tuple[float, float], ...],
  tuple[float, ...],
] | None:
  """Validate and return the explicit conservative ambient source inputs."""

  if str(getattr(profile, 'mechanism_id', '')) != (
    CONSERVATIVE_AMBIENT_ENTRAINMENT_MECHANISM_ID
  ):
    return None
  ####
  required_attributes = (
    'ambient_temperature_K',
    'ambient_velocity_m_s',
    'entrainment_fraction_by_station',
  )
  if any(not hasattr(profile, name) for name in required_attributes):
    raise TypeError(
      'conservative ambient entrainment requires its explicit ambient-state '
      'and station-wise fraction fields'
    )
  ####
  temperature_profile = getattr(profile, 'ambient_temperature_K_by_station', None)
  if temperature_profile is None:
    temperature = float(profile.ambient_temperature_K)
    if not isfinite(temperature) or temperature <= 0.0:
      raise ValueError(
        'ambient entrainment temperature must be finite and strictly positive'
      )
    ####
    temperatures = tuple(temperature for _ in range(axial_cell_count))
  else:
    temperatures = tuple(float(value) for value in temperature_profile)
    if len(temperatures) != axial_cell_count:
      raise ValueError(
        'ambient entrainment temperature profile must align with the axial '
        'cell columns'
      )
    ####
    if any(not isfinite(value) or value <= 0.0 for value in temperatures):
      raise ValueError(
        'ambient entrainment temperatures must be finite and strictly positive'
      )
    ####
  ####
  velocity_profile = getattr(profile, 'ambient_velocity_m_s_by_station', None)
  if velocity_profile is None:
    velocity = tuple(float(value) for value in profile.ambient_velocity_m_s)
    if len(velocity) != 2 or any(not isfinite(value) for value in velocity):
      raise ValueError(
        'ambient entrainment velocity must contain two finite values'
      )
    ####
    velocities = tuple(velocity for _ in range(axial_cell_count))
  else:
    velocities = tuple(
      tuple(float(component) for component in value)
      for value in velocity_profile
    )
    if len(velocities) != axial_cell_count or any(
      len(value) != 2 or any(not isfinite(component) for component in value)
      for value in velocities
    ):
      raise ValueError(
        'ambient entrainment velocity profile must contain one finite '
        'two-component value per axial cell column'
      )
    ####
  ####
  fractions = tuple(
    float(value) for value in profile.entrainment_fraction_by_station
  )
  if len(fractions) != axial_cell_count:
    raise ValueError(
      'ambient entrainment fractions must align with the axial cell columns'
    )
  ####
  if any(
    not isfinite(value) or not 0.0 <= value <= 1.0 for value in fractions
  ):
    raise ValueError('ambient entrainment fractions must lie in [0, 1]')
  ####
  ambient_pressure = float(ambient_pressure)
  if not isfinite(ambient_pressure) or ambient_pressure <= 0.0:
    raise ValueError('ambient entrainment requires a positive ambient pressure')
  ####
  return temperatures, velocities, fractions
####


def _ambient_mass_source_profile_fields(
  profile: Any,
  ambient_pressure: float,
  axial_cell_count: int,
) -> tuple[
  tuple[float, ...],
  tuple[tuple[float, float], ...],
  tuple[float, ...],
] | None:
  """Validate dimensioned ambient mass-source inputs for the cell residual."""

  if str(getattr(profile, 'mechanism_id', '')) != (
    CONSERVATIVE_AMBIENT_MASS_SOURCE_MECHANISM_ID
  ):
    return None
  ####
  temperatures = getattr(profile, 'ambient_temperature_K_by_station', None)
  if temperatures is None:
    temperature = float(profile.ambient_temperature_K)
    temperatures = tuple(temperature for _ in range(axial_cell_count))
  else:
    temperatures = tuple(float(value) for value in temperatures)
  ####
  velocities = getattr(profile, 'ambient_velocity_m_s_by_station', None)
  if velocities is None:
    velocity = tuple(float(value) for value in profile.ambient_velocity_m_s)
    velocities = tuple(velocity for _ in range(axial_cell_count))
  else:
    velocities = tuple(
      tuple(float(component) for component in value)
      for value in velocities
    )
  ####
  rates = tuple(
    float(value)
    for value in profile.ambient_mass_source_rate_kg_m3_s_by_station
  )
  if len(temperatures) != axial_cell_count or any(
    not isfinite(value) or value <= 0.0 for value in temperatures
  ):
    raise ValueError('ambient mass-source temperatures are invalid')
  ####
  if len(velocities) != axial_cell_count or any(
    len(value) != 2 or any(not isfinite(component) for component in value)
    for value in velocities
  ):
    raise ValueError('ambient mass-source velocities are invalid')
  ####
  if len(rates) != axial_cell_count or any(
    not isfinite(value) or value < 0.0 for value in rates
  ):
    raise ValueError('ambient mass-source rates are invalid')
  ####
  pressure = float(ambient_pressure)
  if not isfinite(pressure) or pressure <= 0.0:
    raise ValueError('ambient mass source requires positive ambient pressure')
  ####
  return temperatures, velocities, rates
####


class MocReflectedDomainCoupledEulerFreeBoundaryStatus(str, Enum):
  """Outcome for the bounded coupled Euler/free-boundary solve."""

  CONVERGED_LOCAL_PHYSICAL_CLOSURE = (
    'converged-local-coupled-euler-free-boundary-closure'
  )
  INVALID_INPUT = 'invalid_input'
  UPSTREAM_CLOSURE_FAILURE = 'coupled-euler-upstream-closure-failure'
  NONUNIFORM_GAMMA = 'coupled-euler-nonuniform-gamma'
  CONTROL_SECTION_FAILURE = 'coupled-euler-control-section-failure'
  THERMODYNAMIC_FAILURE = 'coupled-euler-thermodynamic-failure'
  MESH_FAILURE = 'coupled-euler-mesh-failure'
  POSITIVITY_FAILURE = 'coupled-euler-positivity-failure'
  SOLVER_FAILURE = 'coupled-euler-pseudo-time-failure'
  FREE_BOUNDARY_FAILURE = 'coupled-euler-free-boundary-failure'
  FREE_BOUNDARY_CONSERVATIVE_STATE_FAILURE = (
    'coupled-euler-free-boundary-conservative-state-failure'
  )
  CENTERLINE_FAILURE = 'coupled-euler-centerline-boundary-failure'
  RESIDUAL_FAILURE = 'coupled-euler-residual-failure'
  TRANSONIC_FRONTIER_FAILURE = 'coupled-euler-transonic-frontier-failure'
  INLET_CHARACTERISTIC_FAILURE = 'coupled-euler-inlet-characteristic-failure'
  OUTLET_CHARACTERISTIC_FAILURE = (
    'coupled-euler-outlet-characteristic-failure'
  )
  INLET_SHOCK_BRANCH_FAILURE = 'coupled-euler-inlet-shock-branch-failure'
  INLET_SHOCK_INTERFACE_FAILURE = 'coupled-euler-inlet-shock-interface-failure'
  INLET_SHOCK_INTERFACE_PROFILE_FAILURE = (
    'coupled-euler-inlet-shock-interface-profile-failure'
  )
  INLET_SHOCK_INTERFACE_PLACEMENT_FAILURE = (
    'coupled-euler-inlet-shock-interface-placement-failure'
  )
  INLET_PHYSICAL_FIELD_CONTINUATION_FAILURE = (
    'coupled-euler-inlet-physical-field-continuation-failure'
  )
  INLET_PHYSICAL_FIELD_SHOCK_FRONT_CONDITION_FAILURE = (
    'coupled-euler-inlet-physical-field-shock-front-condition-failure'
  )
  INLET_SOURCE_EXPANSION_FAN_PROFILE_FAILURE = (
    'coupled-euler-inlet-source-expansion-fan-profile-failure'
  )
  INLET_MOVING_MIXED_REGIME_FIELD_FAILURE = (
    'coupled-euler-inlet-moving-mixed-regime-field-failure'
  )
  INITIAL_STATE_SEED_FAILURE = (
    'coupled-euler-continuation-initial-state-seed-failure'
  )
####


class MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode(str, Enum):
  """Select the explicit free-boundary geometry update law.

  The pressure-slope law is retained as the historical research proxy.  The
  streamline law uses only the local Euler velocity tangent for its predicted
  boundary slope; it does not by itself close the pressure, entropy, or
  global-to-downstream coupling problem.
  """

  PRESSURE_SLOPE_RESEARCH = 'pressure-slope-research-v1'
  KINEMATIC_STREAMLINE = 'kinematic-streamline-v1'
####


class MocReflectedDomainCoupledEulerFreeBoundaryFluxMode(str, Enum):
  """Select the explicit free-boundary state/flux contract.

  The specified-pressure material-streamline flux is the historical local
  research boundary.  The conservative-state trace mode consumes a complete
  four-component state at every free-boundary cell column and applies the
  Rusanov flux against that retained state.  The entropy-compatible trace
  mode applies the same live state handoff with enough local Lax-Friedrichs
  dissipation to satisfy the discrete Euler entropy inequality at the
  interface.  An optional retained flux packet can instead be used as an
  explicit fixed interface-flux condition during a research re-solve.  All
  three conservative paths are downstream research handoffs, not proof of a
  canonical wall or global free-boundary closure.
  """

  SPECIFIED_PRESSURE_MATERIAL_STREAMLINE = (
    'specified-pressure-material-streamline-v1'
  )
  CONSERVATIVE_STATE_TRACE_RUSANOV = 'conservative-state-trace-rusanov-v1'
  CONSERVATIVE_STATE_TRACE_ENTROPY_COMPATIBLE_RUSANOV = (
    'conservative-state-trace-entropy-compatible-rusanov-v1'
  )
####


class MocReflectedDomainCoupledEulerCenterlineFluxMode(str, Enum):
  """Select the explicit symmetry-boundary flux used on the centerline.

  ``MATERIAL_WALL`` is the historical inviscid wall flux.  The reflected
  Rusanov option supplies a mirrored normal-velocity state to the numerical
  flux, retaining zero mass/energy transfer while adding a bounded research
  response to cell-centered normal-velocity error.  It is intentionally
  opt-in and never changes the canonical or production claim ceiling.  The
  characteristic-symmetry option instead preserves the one-sided outgoing
  acoustic invariant and entropy while imposing zero normal velocity in the
  ghost state.  It is also research-only because its coupled moving-domain
  convergence evidence is not yet sufficient for promotion.
  """

  MATERIAL_WALL = 'material-wall-v1'
  REFLECTIVE_RUSANOV_RESEARCH = 'reflective-rusanov-research-v1'
  CHARACTERISTIC_SYMMETRY_RUSANOV_RESEARCH = (
    'characteristic-symmetry-rusanov-research-v1'
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainCoupledEulerFreeBoundaryFluxTarget:
  """One frame-locked conservative flux target for a free-boundary segment.

  ``flux`` is an oriented flux density in the supplied outward normal frame.
  The coupled solver may consume this packet only when its current boundary
  segment reproduces the midpoint, normal, and length exactly within the
  declared numerical frame tolerance.  This prevents a flux computed on one
  geometry from being silently applied to another geometry.
  """

  midpoint_m: tuple[float, float]
  normal_m: tuple[float, float]
  segment_length_m: float
  flux: tuple[float, float, float, float]
  maximum_wave_speed_m_s: float
  scheme: str

  def __post_init__(self) -> None:
    midpoint = tuple(float(value) for value in self.midpoint_m)
    normal = tuple(float(value) for value in self.normal_m)
    flux = tuple(float(value) for value in self.flux)
    if len(midpoint) != 2 or any(not isfinite(value) for value in midpoint):
      raise ValueError('flux target midpoint must contain two finite values')
    ####
    if len(normal) != 2 or any(not isfinite(value) for value in normal):
      raise ValueError('flux target normal must contain two finite values')
    ####
    normal_length = sqrt(normal[0] * normal[0] + normal[1] * normal[1])
    if not isfinite(normal_length) or abs(normal_length - 1.0) > 1.0e-8:
      raise ValueError('flux target normal must be a finite unit vector')
    ####
    segment_length = float(self.segment_length_m)
    if not isfinite(segment_length) or segment_length <= 0.0:
      raise ValueError('flux target segment length must be finite and positive')
    ####
    if len(flux) != 4 or any(not isfinite(value) for value in flux):
      raise ValueError('flux target must contain four finite flux components')
    ####
    wave_speed = float(self.maximum_wave_speed_m_s)
    if not isfinite(wave_speed) or wave_speed <= 0.0:
      raise ValueError(
        'flux target maximum wave speed must be finite and positive'
      )
    ####
    scheme = str(self.scheme)
    if not scheme:
      raise ValueError('flux target scheme must be a non-empty string')
    ####
    object.__setattr__(self, 'midpoint_m', midpoint)
    object.__setattr__(self, 'normal_m', normal)
    object.__setattr__(self, 'segment_length_m', segment_length)
    object.__setattr__(self, 'flux', flux)
    object.__setattr__(self, 'maximum_wave_speed_m_s', wave_speed)
    object.__setattr__(self, 'scheme', scheme)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'midpoint_m': self.midpoint_m,
      'normal_m': self.normal_m,
      'segment_length_m': self.segment_length_m,
      'flux': self.flux,
      'maximum_wave_speed_m_s': self.maximum_wave_speed_m_s,
      'scheme': self.scheme,
    }
  ####
####


class MocReflectedDomainCoupledEulerInletBoundaryMode(str, Enum):
  """Research inlet treatment for the coupled constant-gamma field."""

  FULL_STATE_RUSANOV = 'full-state-rusanov'
  SUBSONIC_CHARACTERISTIC = 'subsonic-characteristic'
  SCALAR_NORMAL_SHOCK_BRANCH = 'scalar-normal-shock-branch'
  AUDITED_SHOCK_INTERFACE = 'audited-shock-interface'
  AUDITED_SHOCK_INTERFACE_PROFILE = 'audited-shock-interface-profile'
  AUDITED_INTERIOR_SHOCK_INTERFACE_PROFILE = (
    'audited-interior-shock-interface-profile'
  )
  SOLVER_OWNED_INTERIOR_SHOCK_INTERFACE_PROFILE = (
    'solver-owned-interior-shock-interface-profile'
  )
  SOLVER_OWNED_PHYSICAL_FIELD_CONTINUATION_PROFILE = (
    'solver-owned-physical-field-continuation-profile'
  )
  SOLVER_OWNED_PHYSICAL_FIELD_PRESSURE_FREE_BOUNDARY = (
    'solver-owned-physical-field-pressure-free-boundary'
  )
  SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY = (
    'solver-owned-physical-field-ambient-pressure-free-boundary'
  )
  SOLVER_OWNED_MOVING_MIXED_REGIME_SUBSONIC_FIELD = (
    'solver-owned-moving-mixed-regime-subsonic-field'
  )
  SOLVER_OWNED_MOVING_MIXED_REGIME_TWO_SIDED_FIELD = (
    'solver-owned-moving-mixed-regime-two-sided-field'
  )
  SOLVER_OWNED_SOURCE_EXPANSION_FAN_PROFILE = (
    'solver-owned-source-expansion-fan-profile'
  )
####


class MocReflectedDomainCoupledEulerOutletBoundaryMode(str, Enum):
  """Select the pressure outlet treatment for the downstream research field.

  ``PRESSURE_GHOST_RUSANOV`` retains the existing entropy-preserving pressure
  ghost state and Rusanov flux. ``CHARACTERISTIC_PRESSURE_RESEARCH`` imposes
  pressure through the incoming acoustic characteristic, preserves the
  outgoing isentropic invariant and advected tangential velocity, and
  extrapolates supersonic outflow. It fails closed for reverse flow or a
  target state outside the subsonic-outflow regime. This option is research
  only and does not establish a stable finite-domain or global plume closure.
  At subsonic outflow the pressure is the one incoming acoustic datum; flow
  angle is measured from the outgoing state and is not imposed independently.
  """

  PRESSURE_GHOST_RUSANOV = 'pressure-ghost-rusanov-v1'
  CHARACTERISTIC_PRESSURE_RESEARCH = 'characteristic-pressure-research-v1'
####


class _PhysicalFieldInitialStateFailure(RuntimeError):
  """Signal that an exact physical-field warm start cannot be consumed."""
####


class _ContinuationInitialStateSeedFailure(RuntimeError):
  """Signal that a same-fidelity continuation seed cannot be consumed."""
####


class _OutletCharacteristicBoundaryFailure(RuntimeError):
  """Signal that the requested outlet characteristic regime is unavailable."""
####


class MocReflectedDomainCoupledEulerSubsonicPressureBudgetStatus(str, Enum):
  """One-dimensional pressure reachability evidence for a subsonic exit."""

  WITHIN_ISENTROPIC_SUBSONIC_BOUNDS = (
    'within-isentropic-subsonic-pressure-bounds'
  )
  BELOW_ISENTROPIC_SUBSONIC_BOUNDS = (
    'below-isentropic-subsonic-pressure-bounds'
  )
  ABOVE_ISENTROPIC_SUBSONIC_BOUNDS = (
    'above-isentropic-subsonic-pressure-bounds'
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainCoupledEulerSubsonicPressureBudget:
  """A non-gating pressure-budget diagnostic for the coupled research lane.

  The bounds are the isentropic static-pressure range implied by the outer
  control-section total pressure for Mach numbers from zero to the sonic
  limit.  A two-dimensional field may produce additional entropy and change
  that budget; this record therefore identifies a required physics seam but
  never rejects or promotes a field by itself.
  """

  status: MocReflectedDomainCoupledEulerSubsonicPressureBudgetStatus
  target_static_pressure_Pa: float
  reference_total_pressure_Pa: float
  subsonic_static_pressure_lower_bound_Pa: float
  subsonic_static_pressure_upper_bound_Pa: float
  maximum_total_pressure_compatible_with_target_Pa: float
  total_pressure_compatibility_ratio: float
  minimum_additional_total_pressure_loss_fraction: float
  gamma: float
  source: str = 'derived-outer-control-section-isentropic-pressure-budget'

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainCoupledEulerSubsonicPressureBudgetStatus,
    ):
      raise TypeError(
        'status must be a '
        'MocReflectedDomainCoupledEulerSubsonicPressureBudgetStatus'
      )
    ####
    for name in (
      'target_static_pressure_Pa',
      'reference_total_pressure_Pa',
      'subsonic_static_pressure_lower_bound_Pa',
      'subsonic_static_pressure_upper_bound_Pa',
      'maximum_total_pressure_compatible_with_target_Pa',
      'total_pressure_compatibility_ratio',
      'gamma',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    loss_fraction = float(self.minimum_additional_total_pressure_loss_fraction)
    if not isfinite(loss_fraction) or not 0.0 <= loss_fraction < 1.0:
      raise ValueError(
        'minimum_additional_total_pressure_loss_fraction must be finite '
        'and in the [0, 1) interval'
      )
    ####
    object.__setattr__(self, 'minimum_additional_total_pressure_loss_fraction', loss_fraction)
    if self.subsonic_static_pressure_lower_bound_Pa > (
      self.subsonic_static_pressure_upper_bound_Pa
    ):
      raise ValueError('subsonic pressure bounds must be ordered')
    ####
    if self.gamma <= 1.0:
      raise ValueError('gamma must be greater than one')
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be a non-empty string')
    ####
    object.__setattr__(self, 'source', source)
  ####

  @property
  def reachable_without_additional_entropy(self) -> bool:
    """Whether the target lies inside the retained isentropic range."""

    return self.status is (
      MocReflectedDomainCoupledEulerSubsonicPressureBudgetStatus
      .WITHIN_ISENTROPIC_SUBSONIC_BOUNDS
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'target_static_pressure_Pa': self.target_static_pressure_Pa,
      'reference_total_pressure_Pa': self.reference_total_pressure_Pa,
      'subsonic_static_pressure_lower_bound_Pa': (
        self.subsonic_static_pressure_lower_bound_Pa
      ),
      'subsonic_static_pressure_upper_bound_Pa': (
        self.subsonic_static_pressure_upper_bound_Pa
      ),
      'maximum_total_pressure_compatible_with_target_Pa': (
        self.maximum_total_pressure_compatible_with_target_Pa
      ),
      'total_pressure_compatibility_ratio': self.total_pressure_compatibility_ratio,
      'minimum_additional_total_pressure_loss_fraction': (
        self.minimum_additional_total_pressure_loss_fraction
      ),
      'gamma': self.gamma,
      'reachable_without_additional_entropy': self.reachable_without_additional_entropy,
      'source': self.source,
      'claim_status': (
        'diagnostic-only-isentropic-subsonic-pressure-budget; '
        'two-dimensional entropy production and canonical closure remain open'
      ),
    }
  ####
####


class MocReflectedDomainCoupledEulerPressureProfileCompatibilityStatus(
  str,
  Enum,
):
  """Classify every solver-owned downstream pressure target."""

  ALL_TARGETS_WITHIN_ISENTROPIC_SUBSONIC_BOUNDS = (
    'all-targets-within-isentropic-subsonic-pressure-bounds'
  )
  SOME_TARGETS_BELOW_ISENTROPIC_SUBSONIC_BOUNDS = (
    'some-targets-below-isentropic-subsonic-pressure-bounds'
  )
  SOME_TARGETS_ABOVE_ISENTROPIC_SUBSONIC_BOUNDS = (
    'some-targets-above-isentropic-subsonic-pressure-bounds'
  )
  TARGETS_SPAN_BELOW_AND_ABOVE_ISENTROPIC_SUBSONIC_BOUNDS = (
    'targets-span-below-and-above-isentropic-subsonic-pressure-bounds'
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainCoupledEulerPressureProfileCompatibility:
  """Diagnostic reachability evidence for a solver-owned pressure profile.

  The profile targets are compared independently at every coupled cell
  column with the isentropic subsonic pressure range implied by the outer
  control-section total pressure.  This does not reject a two-dimensional
  field: shocks and mixing may add entropy, so the result identifies the
  missing physical budget instead of asserting that the profile is impossible.
  """

  status: MocReflectedDomainCoupledEulerPressureProfileCompatibilityStatus
  target_count: int
  target_pressure_min_Pa: float
  target_pressure_max_Pa: float
  reference_total_pressure_Pa: float
  subsonic_static_pressure_lower_bound_Pa: float
  subsonic_static_pressure_upper_bound_Pa: float
  minimum_compatible_total_pressure_Pa: float
  minimum_total_pressure_compatibility_ratio: float
  minimum_additional_total_pressure_loss_fraction: float
  below_bound_count: int
  within_bound_count: int
  above_bound_count: int
  gamma: float
  source: str = 'derived-downstream-pressure-profile-isentropic-budget'

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainCoupledEulerPressureProfileCompatibilityStatus,
    ):
      raise TypeError(
        'status must be a '
        'MocReflectedDomainCoupledEulerPressureProfileCompatibilityStatus'
      )
    ####
    if (
      isinstance(self.target_count, bool)
      or not isinstance(self.target_count, int)
      or self.target_count <= 0
    ):
      raise ValueError('target_count must be a positive integer')
    ####
    for name in (
      'target_pressure_min_Pa',
      'target_pressure_max_Pa',
      'reference_total_pressure_Pa',
      'subsonic_static_pressure_lower_bound_Pa',
      'subsonic_static_pressure_upper_bound_Pa',
      'minimum_compatible_total_pressure_Pa',
      'minimum_total_pressure_compatibility_ratio',
      'gamma',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    loss_fraction = float(self.minimum_additional_total_pressure_loss_fraction)
    if not isfinite(loss_fraction) or not 0.0 <= loss_fraction < 1.0:
      raise ValueError(
        'minimum_additional_total_pressure_loss_fraction must be finite '
        'and in the [0, 1) interval'
      )
    ####
    object.__setattr__(
      self,
      'minimum_additional_total_pressure_loss_fraction',
      loss_fraction,
    )
    if self.subsonic_static_pressure_lower_bound_Pa > (
      self.subsonic_static_pressure_upper_bound_Pa
    ):
      raise ValueError('subsonic pressure bounds must be ordered')
    ####
    if self.target_pressure_min_Pa > self.target_pressure_max_Pa:
      raise ValueError('target pressure extrema must be ordered')
    ####
    if self.gamma <= 1.0:
      raise ValueError('gamma must be greater than one')
    ####
    for name in ('below_bound_count', 'within_bound_count', 'above_bound_count'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if (
      self.below_bound_count
      + self.within_bound_count
      + self.above_bound_count
      != self.target_count
    ):
      raise ValueError(
        'pressure-profile compatibility counts must sum to target_count'
      )
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be a non-empty string')
    ####
    object.__setattr__(self, 'source', source)
  ####

  @property
  def all_targets_within_isentropic_subsonic_bounds(self) -> bool:
    """Whether no profile target crosses the retained isentropic budget."""

    return self.status is (
      MocReflectedDomainCoupledEulerPressureProfileCompatibilityStatus
      .ALL_TARGETS_WITHIN_ISENTROPIC_SUBSONIC_BOUNDS
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'target_count': self.target_count,
      'target_pressure_min_Pa': self.target_pressure_min_Pa,
      'target_pressure_max_Pa': self.target_pressure_max_Pa,
      'reference_total_pressure_Pa': self.reference_total_pressure_Pa,
      'subsonic_static_pressure_lower_bound_Pa': (
        self.subsonic_static_pressure_lower_bound_Pa
      ),
      'subsonic_static_pressure_upper_bound_Pa': (
        self.subsonic_static_pressure_upper_bound_Pa
      ),
      'minimum_compatible_total_pressure_Pa': (
        self.minimum_compatible_total_pressure_Pa
      ),
      'minimum_total_pressure_compatibility_ratio': (
        self.minimum_total_pressure_compatibility_ratio
      ),
      'minimum_additional_total_pressure_loss_fraction': (
        self.minimum_additional_total_pressure_loss_fraction
      ),
      'below_bound_count': self.below_bound_count,
      'within_bound_count': self.within_bound_count,
      'above_bound_count': self.above_bound_count,
      'gamma': self.gamma,
      'all_targets_within_isentropic_subsonic_bounds': (
        self.all_targets_within_isentropic_subsonic_bounds
      ),
      'source': self.source,
      'claim_status': (
        'diagnostic-only-downstream-pressure-profile-isentropic-budget; '
        'two-dimensional entropy production and canonical closure remain open'
      ),
    }
  ####
####


class MocReflectedDomainCoupledEulerControlSectionCompatibilityStatus(str, Enum):
  """Classify the pressure seam at the start of the free-boundary field."""

  PRESSURE_MATCHED = 'control-section-inlet-pressure-matched'
  TARGET_BELOW_CONTROL_SECTION = 'target-below-control-section-pressure'
  TARGET_ABOVE_CONTROL_SECTION = 'target-above-control-section-pressure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainCoupledEulerControlSectionCompatibility:
  """Explicit evidence for the control-section/free-boundary inlet seam.

  The field solver begins from a prescribed control-section state while its
  outer boundary is assigned the ambient pressure.  These values coincide
  only for the compatible research fixture.  A mismatch is not a solver
  closure and is retained as a diagnostic that identifies the missing
  characteristic or shock-placement physics at the seam.
  """

  status: MocReflectedDomainCoupledEulerControlSectionCompatibilityStatus
  target_ambient_pressure_Pa: float
  control_section_outer_static_pressure_Pa: float
  control_section_outer_total_pressure_Pa: float
  control_section_outer_mach: float
  target_minus_control_section_pressure_Pa: float
  absolute_pressure_jump_Pa: float
  absolute_pressure_jump_fraction: float
  control_section_is_subsonic: bool
  scalar_transition_status: MocTransonicTransitionStatus
  scalar_transition_required: bool
  transition_requires_supersonic_upstream: bool
  source: str = 'derived-control-section-free-boundary-inlet-seam'

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainCoupledEulerControlSectionCompatibilityStatus,
    ):
      raise TypeError(
        'status must be a '
        'MocReflectedDomainCoupledEulerControlSectionCompatibilityStatus'
      )
    ####
    for name in (
      'target_ambient_pressure_Pa',
      'control_section_outer_static_pressure_Pa',
      'control_section_outer_total_pressure_Pa',
      'control_section_outer_mach',
      'absolute_pressure_jump_Pa',
      'absolute_pressure_jump_fraction',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value < 0.0:
        raise ValueError(f'{name} must be finite and nonnegative')
      ####
      object.__setattr__(self, name, value)
    ####
    for name in (
      'target_ambient_pressure_Pa',
      'control_section_outer_static_pressure_Pa',
      'control_section_outer_total_pressure_Pa',
    ):
      if getattr(self, name) <= 0.0:
        raise ValueError(f'{name} must be positive')
      ####
    ####
    target_minus_control = float(self.target_minus_control_section_pressure_Pa)
    if not isfinite(target_minus_control):
      raise ValueError(
        'target_minus_control_section_pressure_Pa must be finite'
      )
    ####
    object.__setattr__(
      self,
      'target_minus_control_section_pressure_Pa',
      target_minus_control,
    )
    if not isinstance(self.scalar_transition_status, MocTransonicTransitionStatus):
      raise TypeError(
        'scalar_transition_status must be a MocTransonicTransitionStatus'
      )
    ####
    for name in (
      'control_section_is_subsonic',
      'scalar_transition_required',
      'transition_requires_supersonic_upstream',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be a non-empty string')
    ####
    object.__setattr__(self, 'source', source)
  ####

  @property
  def pressure_seam_matched(self) -> bool:
    """Whether the prescribed inlet and ambient pressures coincide."""

    return self.status is (
      MocReflectedDomainCoupledEulerControlSectionCompatibilityStatus
      .PRESSURE_MATCHED
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'target_ambient_pressure_Pa': self.target_ambient_pressure_Pa,
      'control_section_outer_static_pressure_Pa': (
        self.control_section_outer_static_pressure_Pa
      ),
      'control_section_outer_total_pressure_Pa': (
        self.control_section_outer_total_pressure_Pa
      ),
      'control_section_outer_mach': self.control_section_outer_mach,
      'target_minus_control_section_pressure_Pa': (
        self.target_minus_control_section_pressure_Pa
      ),
      'absolute_pressure_jump_Pa': self.absolute_pressure_jump_Pa,
      'absolute_pressure_jump_fraction': self.absolute_pressure_jump_fraction,
      'control_section_is_subsonic': self.control_section_is_subsonic,
      'scalar_transition_status': self.scalar_transition_status.value,
      'scalar_transition_required': self.scalar_transition_required,
      'transition_requires_supersonic_upstream': (
        self.transition_requires_supersonic_upstream
      ),
      'pressure_seam_matched': self.pressure_seam_matched,
      'source': self.source,
      'claim_status': (
        'diagnostic-only-control-section-free-boundary-inlet-seam; '
        'characteristic or shock placement and canonical closure remain open'
      ),
    }
  ####
####


class MocReflectedDomainCoupledEulerTransonicFrontierCompatibilityStatus(
  str,
  Enum,
):
  """Classify whether a scalar transition state exists on the retained frontier."""

  NOT_REQUIRED = 'transonic-frontier-check-not-required'
  MATCHED_FRONTIER_STATE = 'transonic-upstream-state-matched-frontier'
  REQUIRED_UPSTREAM_NOT_RETAINED = (
    'transonic-required-upstream-state-not-retained-on-frontier'
  )
  FRONTIER_DATA_FAILURE = 'transonic-frontier-data-failure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainCoupledEulerTransonicFrontierCompatibility:
  """Evidence for the scalar-to-global-frontier transition seam.

  The scalar pressure reference can identify an upstream Mach number that
  would reach the ambient target after a normal shock.  This record checks
  that requirement against the exact upstream states retained on the global
  Euler shock frontier; downstream Mach bounds are retained separately for
  context. It never interpolates a missing state, moves the transition, or
  treats a scalar match as a placed two-dimensional shock.
  """

  status: MocReflectedDomainCoupledEulerTransonicFrontierCompatibilityStatus
  transition_required: bool
  required_upstream_mach: float | None = None
  required_upstream_static_pressure_Pa: float | None = None
  required_upstream_total_pressure_Pa: float | None = None
  frontier_sample_count: int = 0
  frontier_upstream_mach_min: float | None = None
  frontier_upstream_mach_max: float | None = None
  frontier_downstream_mach_min: float | None = None
  frontier_downstream_mach_max: float | None = None
  matching_sample_count: int = 0
  nearest_sample_index: int | None = None
  nearest_sample_point_m: tuple[float, float] | None = None
  nearest_mach_residual: float | None = None
  nearest_static_pressure_residual_fraction: float | None = None
  nearest_total_pressure_residual_fraction: float | None = None
  mach_tolerance: float = 1.0e-6
  pressure_tolerance_fraction: float = 1.0e-6
  source: str = 'global-euler-shock-frontier-transonic-compatibility-v1'

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainCoupledEulerTransonicFrontierCompatibilityStatus,
    ):
      raise TypeError(
        'status must be a '
        'MocReflectedDomainCoupledEulerTransonicFrontierCompatibilityStatus'
      )
    ####
    if not isinstance(self.transition_required, bool):
      raise TypeError('transition_required must be a bool')
    ####
    for name in (
      'required_upstream_mach',
      'required_upstream_static_pressure_Pa',
      'required_upstream_total_pressure_Pa',
      'frontier_upstream_mach_min',
      'frontier_upstream_mach_max',
      'frontier_downstream_mach_min',
      'frontier_downstream_mach_max',
    ):
      value = getattr(self, name)
      if value is None:
        continue
      ####
      numeric = float(value)
      if not isfinite(numeric) or numeric <= 0.0:
        raise ValueError(f'{name} must be finite and positive when supplied')
      ####
      object.__setattr__(self, name, numeric)
    ####
    for name in (
      'nearest_mach_residual',
      'nearest_static_pressure_residual_fraction',
      'nearest_total_pressure_residual_fraction',
    ):
      value = getattr(self, name)
      if value is None:
        continue
      ####
      numeric = float(value)
      if not isfinite(numeric) or numeric < 0.0:
        raise ValueError(f'{name} must be finite and nonnegative when supplied')
      ####
      object.__setattr__(self, name, numeric)
    ####
    for name in ('mach_tolerance', 'pressure_tolerance_fraction'):
      numeric = float(getattr(self, name))
      if not isfinite(numeric) or numeric <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, numeric)
    ####
    for name in ('frontier_sample_count', 'matching_sample_count'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if self.matching_sample_count > self.frontier_sample_count:
      raise ValueError('matching_sample_count cannot exceed frontier_sample_count')
    ####
    if self.nearest_sample_index is not None:
      if (
        isinstance(self.nearest_sample_index, bool)
        or not isinstance(self.nearest_sample_index, int)
        or not 0 <= self.nearest_sample_index < self.frontier_sample_count
      ):
        raise ValueError('nearest_sample_index must identify a frontier sample')
      ####
    ####
    if self.nearest_sample_point_m is not None:
      point = tuple(float(value) for value in self.nearest_sample_point_m)
      if len(point) != 2 or any(not isfinite(value) for value in point):
        raise ValueError('nearest_sample_point_m must contain two finite values')
      ####
      object.__setattr__(self, 'nearest_sample_point_m', point)
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be a non-empty string')
    ####
    object.__setattr__(self, 'source', source)
    if self.status is (
      MocReflectedDomainCoupledEulerTransonicFrontierCompatibilityStatus
      .MATCHED_FRONTIER_STATE
    ) and self.matching_sample_count <= 0:
      raise ValueError('a matched frontier status requires a matching sample')
    ####
    if self.status is (
      MocReflectedDomainCoupledEulerTransonicFrontierCompatibilityStatus
      .NOT_REQUIRED
    ) and self.transition_required:
      raise ValueError('a not-required frontier status cannot require a transition')
    ####
  ####

  @property
  def frontier_state_compatible(self) -> bool:
    """Whether an exact retained frontier state meets the scalar requirement."""

    return self.status is (
      MocReflectedDomainCoupledEulerTransonicFrontierCompatibilityStatus
      .MATCHED_FRONTIER_STATE
    )
  ####

  @property
  def physical_closure_verified(self) -> bool:
    """A frontier state match is not a placed two-dimensional transition."""

    return False
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    return True
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'transition_required': self.transition_required,
      'frontier_state_compatible': self.frontier_state_compatible,
      'required_upstream_mach': self.required_upstream_mach,
      'required_upstream_static_pressure_Pa': (
        self.required_upstream_static_pressure_Pa
      ),
      'required_upstream_total_pressure_Pa': (
        self.required_upstream_total_pressure_Pa
      ),
      'frontier_sample_count': self.frontier_sample_count,
      'frontier_upstream_mach_min': self.frontier_upstream_mach_min,
      'frontier_upstream_mach_max': self.frontier_upstream_mach_max,
      'frontier_downstream_mach_min': self.frontier_downstream_mach_min,
      'frontier_downstream_mach_max': self.frontier_downstream_mach_max,
      'matching_sample_count': self.matching_sample_count,
      'nearest_sample_index': self.nearest_sample_index,
      'nearest_sample_point_m': self.nearest_sample_point_m,
      'nearest_mach_residual': self.nearest_mach_residual,
      'nearest_static_pressure_residual_fraction': (
        self.nearest_static_pressure_residual_fraction
      ),
      'nearest_total_pressure_residual_fraction': (
        self.nearest_total_pressure_residual_fraction
      ),
      'mach_tolerance': self.mach_tolerance,
      'pressure_tolerance_fraction': self.pressure_tolerance_fraction,
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'source': self.source,
      'claim_status': (
        'research-only-scalar-to-global-frontier-compatibility; placed-2d-'
        'transonic-transition-and-mixed-regime-closure-remain-open'
      ),
    }
  ####
####


def assess_reflected_domain_coupled_euler_transonic_frontier_compatibility(
  request: 'MocReflectedDomainCoupledEulerFreeBoundaryRequest',
  transition: MocTransonicTransitionResult | None = None,
) -> MocReflectedDomainCoupledEulerTransonicFrontierCompatibility:
  """Check a scalar pre-shock requirement against retained upstream states.

  The incoming state is compared with the shock curve's exact pre-shock side.
  Post-shock Mach bounds are reported separately and are never substituted
  into the incoming-state comparison. No missing state is interpolated or
  synthesized, and the check does not choose a shock location.
  """

  if not isinstance(
    request,
    MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  ):
    raise TypeError(
      'request must be a '
      'MocReflectedDomainCoupledEulerFreeBoundaryRequest'
    )
  ####
  if transition is None:
    transition = assess_reflected_domain_coupled_euler_transonic_transition(
      request
    )
  ####
  if not isinstance(transition, MocTransonicTransitionResult):
    raise TypeError('transition must be a MocTransonicTransitionResult or None')
  ####
  status_type = MocReflectedDomainCoupledEulerTransonicFrontierCompatibilityStatus
  closure = request.mixed_regime_request.closure
  global_euler = closure.global_euler
  curve = None if global_euler is None else global_euler.shock_boundary
  if curve is None:
    return MocReflectedDomainCoupledEulerTransonicFrontierCompatibility(
      status=status_type.FRONTIER_DATA_FAILURE,
      transition_required=transition.transition_required,
      required_upstream_mach=transition.required_upstream_mach,
      required_upstream_static_pressure_Pa=transition.upstream_static_pressure_Pa,
      required_upstream_total_pressure_Pa=transition.request.upstream_total_pressure_Pa,
      source='global-euler-shock-frontier-transonic-compatibility-v1',
    )
  ####
  points = tuple(curve.shock_points_m)
  upstream_states = tuple(curve.upstream_states)
  upstream_static_pressures = tuple(curve.upstream_static_pressure_Pa)
  upstream_total_pressures = tuple(curve.upstream_total_pressure_Pa)
  downstream_states = tuple(curve.downstream_states)
  lengths = (
    len(points),
    len(upstream_states),
    len(upstream_static_pressures),
    len(upstream_total_pressures),
    len(downstream_states),
    len(curve.downstream_static_pressure_Pa),
    len(curve.downstream_total_pressure_Pa),
  )
  if not lengths[0] or len(set(lengths)) != 1:
    return MocReflectedDomainCoupledEulerTransonicFrontierCompatibility(
      status=status_type.FRONTIER_DATA_FAILURE,
      transition_required=transition.transition_required,
      required_upstream_mach=transition.required_upstream_mach,
      required_upstream_static_pressure_Pa=transition.upstream_static_pressure_Pa,
      required_upstream_total_pressure_Pa=transition.request.upstream_total_pressure_Pa,
      frontier_sample_count=len(upstream_states),
      source='global-euler-shock-frontier-transonic-compatibility-v1',
    )
  ####
  frontier_upstream_machs = tuple(
    float(state.mach) for state in upstream_states
  )
  frontier_downstream_machs = tuple(
    float(state.mach) for state in downstream_states
  )
  if not transition.transition_required:
    return MocReflectedDomainCoupledEulerTransonicFrontierCompatibility(
      status=status_type.NOT_REQUIRED,
      transition_required=False,
      frontier_sample_count=len(upstream_states),
      frontier_upstream_mach_min=min(frontier_upstream_machs),
      frontier_upstream_mach_max=max(frontier_upstream_machs),
      frontier_downstream_mach_min=min(frontier_downstream_machs),
      frontier_downstream_mach_max=max(frontier_downstream_machs),
      source='global-euler-shock-frontier-transonic-compatibility-v1',
    )
  ####
  required_mach = transition.required_upstream_mach
  required_static_pressure = transition.upstream_static_pressure_Pa
  required_total_pressure = transition.request.upstream_total_pressure_Pa
  if any(value is None for value in (required_mach, required_static_pressure)):
    return MocReflectedDomainCoupledEulerTransonicFrontierCompatibility(
      status=status_type.FRONTIER_DATA_FAILURE,
      transition_required=True,
      required_upstream_total_pressure_Pa=required_total_pressure,
      frontier_sample_count=len(upstream_states),
      frontier_upstream_mach_min=min(frontier_upstream_machs),
      frontier_upstream_mach_max=max(frontier_upstream_machs),
      frontier_downstream_mach_min=min(frontier_downstream_machs),
      frontier_downstream_mach_max=max(frontier_downstream_machs),
      source='global-euler-shock-frontier-transonic-compatibility-v1',
    )
  ####
  assert required_mach is not None
  assert required_static_pressure is not None
  assert required_total_pressure is not None
  candidates: list[tuple[float, int, float, float, float]] = []
  for index, (state, static_pressure, total_pressure) in enumerate(zip(
    upstream_states,
    upstream_static_pressures,
    upstream_total_pressures,
    strict=True,
  )):
    mach_residual = abs(float(state.mach) - required_mach)
    static_residual = abs(float(static_pressure) - required_static_pressure) / max(
      abs(required_static_pressure),
      abs(float(static_pressure)),
      1.0,
    )
    total_residual = abs(float(total_pressure) - required_total_pressure) / max(
      abs(required_total_pressure),
      abs(float(total_pressure)),
      1.0,
    )
    score = max(
      mach_residual / 1.0e-6,
      static_residual / 1.0e-6,
      total_residual / 1.0e-6,
    )
    candidates.append((score, index, mach_residual, static_residual, total_residual))
  ####
  _score, nearest_index, mach_residual, static_residual, total_residual = min(
    candidates,
    key=lambda candidate: candidate[0],
  )
  matching = tuple(
    candidate
    for candidate in candidates
    if candidate[2] <= 1.0e-6
    and candidate[3] <= 1.0e-6
    and candidate[4] <= 1.0e-6
  )
  status = (
    status_type.MATCHED_FRONTIER_STATE
    if matching
    else status_type.REQUIRED_UPSTREAM_NOT_RETAINED
  )
  return MocReflectedDomainCoupledEulerTransonicFrontierCompatibility(
    status=status,
    transition_required=True,
    required_upstream_mach=required_mach,
    required_upstream_static_pressure_Pa=required_static_pressure,
    required_upstream_total_pressure_Pa=required_total_pressure,
    frontier_sample_count=len(upstream_states),
    frontier_upstream_mach_min=min(frontier_upstream_machs),
    frontier_upstream_mach_max=max(frontier_upstream_machs),
    frontier_downstream_mach_min=min(frontier_downstream_machs),
    frontier_downstream_mach_max=max(frontier_downstream_machs),
    matching_sample_count=len(matching),
    nearest_sample_index=nearest_index,
    nearest_sample_point_m=tuple(float(value) for value in points[nearest_index]),
    nearest_mach_residual=mach_residual,
    nearest_static_pressure_residual_fraction=static_residual,
    nearest_total_pressure_residual_fraction=total_residual,
    source='global-euler-shock-frontier-transonic-compatibility-v1',
  )
####


class MocReflectedDomainCoupledEulerTransonicShockStateCompatibilityStatus(
  str,
  Enum,
):
  """Classify the scalar shock's downstream state against the frontier."""

  NOT_REQUIRED = 'transonic-shock-state-check-not-required'
  MATCHED_FRONTIER_STATE = 'transonic-downstream-shock-state-matched-frontier'
  DOWNSTREAM_SHOCK_STATE_NOT_RETAINED = (
    'transonic-downstream-shock-state-not-retained-on-frontier'
  )
  FRONTIER_DATA_FAILURE = 'transonic-shock-state-frontier-data-failure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainCoupledEulerTransonicShockStateCompatibility:
  """Compare a scalar shock's post-shock state with the exact frontier.

  The companion frontier check compares the scalar pre-shock state with the
  retained pre-shock samples. This record independently compares the scalar
  normal-shock downstream Mach/static/total-pressure state with the exact
  downstream states on the global Euler frontier. It never places a shock or
  promotes a mixed-regime field.
  """

  status: MocReflectedDomainCoupledEulerTransonicShockStateCompatibilityStatus
  transition_required: bool
  required_upstream_mach: float | None = None
  expected_downstream_mach: float | None = None
  expected_downstream_static_pressure_Pa: float | None = None
  expected_downstream_total_pressure_Pa: float | None = None
  frontier_sample_count: int = 0
  frontier_downstream_mach_min: float | None = None
  frontier_downstream_mach_max: float | None = None
  matching_sample_count: int = 0
  nearest_sample_index: int | None = None
  nearest_sample_point_m: tuple[float, float] | None = None
  nearest_mach_residual: float | None = None
  nearest_static_pressure_residual_fraction: float | None = None
  nearest_total_pressure_residual_fraction: float | None = None
  mach_tolerance: float = 1.0e-6
  pressure_tolerance_fraction: float = 1.0e-6
  source: str = (
    'global-euler-shock-frontier-downstream-shock-state-compatibility-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainCoupledEulerTransonicShockStateCompatibilityStatus,
    ):
      raise TypeError(
        'status must be a '
        'MocReflectedDomainCoupledEulerTransonicShockStateCompatibilityStatus'
      )
    ####
    if not isinstance(self.transition_required, bool):
      raise TypeError('transition_required must be a bool')
    ####
    for name in (
      'required_upstream_mach',
      'expected_downstream_mach',
      'expected_downstream_static_pressure_Pa',
      'expected_downstream_total_pressure_Pa',
      'frontier_downstream_mach_min',
      'frontier_downstream_mach_max',
    ):
      value = getattr(self, name)
      if value is None:
        continue
      ####
      numeric = float(value)
      if not isfinite(numeric) or numeric <= 0.0:
        raise ValueError(f'{name} must be finite and positive when supplied')
      ####
      object.__setattr__(self, name, numeric)
    ####
    for name in (
      'nearest_mach_residual',
      'nearest_static_pressure_residual_fraction',
      'nearest_total_pressure_residual_fraction',
    ):
      value = getattr(self, name)
      if value is None:
        continue
      ####
      numeric = float(value)
      if not isfinite(numeric) or numeric < 0.0:
        raise ValueError(f'{name} must be finite and nonnegative when supplied')
      ####
      object.__setattr__(self, name, numeric)
    ####
    for name in ('mach_tolerance', 'pressure_tolerance_fraction'):
      numeric = float(getattr(self, name))
      if not isfinite(numeric) or numeric <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, numeric)
    ####
    for name in ('frontier_sample_count', 'matching_sample_count'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a nonnegative integer')
      ####
    ####
    if self.matching_sample_count > self.frontier_sample_count:
      raise ValueError('matching_sample_count cannot exceed frontier_sample_count')
    ####
    if self.nearest_sample_index is not None:
      if (
        isinstance(self.nearest_sample_index, bool)
        or not isinstance(self.nearest_sample_index, int)
        or not 0 <= self.nearest_sample_index < self.frontier_sample_count
      ):
        raise ValueError('nearest_sample_index must identify a frontier sample')
      ####
    ####
    if self.nearest_sample_point_m is not None:
      point = tuple(float(value) for value in self.nearest_sample_point_m)
      if len(point) != 2 or any(not isfinite(value) for value in point):
        raise ValueError('nearest_sample_point_m must contain two finite values')
      ####
      object.__setattr__(self, 'nearest_sample_point_m', point)
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be a non-empty string')
    ####
    object.__setattr__(self, 'source', source)
    if self.status is (
      MocReflectedDomainCoupledEulerTransonicShockStateCompatibilityStatus
      .MATCHED_FRONTIER_STATE
    ) and self.matching_sample_count <= 0:
      raise ValueError('a matched shock-state status requires a matching sample')
    ####
    if self.status is (
      MocReflectedDomainCoupledEulerTransonicShockStateCompatibilityStatus
      .NOT_REQUIRED
    ) and self.transition_required:
      raise ValueError('a not-required shock-state status cannot require a transition')
    ####
  ####

  @property
  def frontier_state_compatible(self) -> bool:
    """Whether the scalar post-shock state is retained on the frontier."""

    return self.status is (
      MocReflectedDomainCoupledEulerTransonicShockStateCompatibilityStatus
      .MATCHED_FRONTIER_STATE
    )
  ####

  @property
  def physical_closure_verified(self) -> bool:
    """A downstream state match is not a placed two-dimensional shock."""

    return False
  ####

  @property
  def chain_promotion_blocked(self) -> bool:
    return True
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'transition_required': self.transition_required,
      'frontier_state_compatible': self.frontier_state_compatible,
      'required_upstream_mach': self.required_upstream_mach,
      'expected_downstream_mach': self.expected_downstream_mach,
      'expected_downstream_static_pressure_Pa': (
        self.expected_downstream_static_pressure_Pa
      ),
      'expected_downstream_total_pressure_Pa': (
        self.expected_downstream_total_pressure_Pa
      ),
      'frontier_sample_count': self.frontier_sample_count,
      'frontier_downstream_mach_min': self.frontier_downstream_mach_min,
      'frontier_downstream_mach_max': self.frontier_downstream_mach_max,
      'matching_sample_count': self.matching_sample_count,
      'nearest_sample_index': self.nearest_sample_index,
      'nearest_sample_point_m': self.nearest_sample_point_m,
      'nearest_mach_residual': self.nearest_mach_residual,
      'nearest_static_pressure_residual_fraction': (
        self.nearest_static_pressure_residual_fraction
      ),
      'nearest_total_pressure_residual_fraction': (
        self.nearest_total_pressure_residual_fraction
      ),
      'mach_tolerance': self.mach_tolerance,
      'pressure_tolerance_fraction': self.pressure_tolerance_fraction,
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'source': self.source,
      'claim_status': (
        'research-only-downstream-shock-state-to-global-frontier-compatibility; '
        'placed-2d-transonic-transition, mixed-regime closure, and external '
        'validation remain open'
      ),
    }
  ####
####


def assess_reflected_domain_coupled_euler_transonic_shock_state_compatibility(
  request: 'MocReflectedDomainCoupledEulerFreeBoundaryRequest',
  transition: MocTransonicTransitionResult | None = None,
) -> MocReflectedDomainCoupledEulerTransonicShockStateCompatibility:
  """Compare the scalar normal-shock downstream state to the post-shock side.

  This is deliberately separate from the incoming-state comparison. It uses
  the scalar branch's already-audited downstream state and compares it to the
  retained global Euler frontier downstream states without interpolating,
  moving, or placing a new shock.
  """

  if not isinstance(
    request,
    MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  ):
    raise TypeError(
      'request must be a MocReflectedDomainCoupledEulerFreeBoundaryRequest'
    )
  ####
  if transition is None:
    transition = assess_reflected_domain_coupled_euler_transonic_transition(
      request
    )
  ####
  if not isinstance(transition, MocTransonicTransitionResult):
    raise TypeError('transition must be a MocTransonicTransitionResult or None')
  ####
  status_type = MocReflectedDomainCoupledEulerTransonicShockStateCompatibilityStatus
  closure = request.mixed_regime_request.closure
  global_euler = closure.global_euler
  curve = None if global_euler is None else global_euler.shock_boundary
  if curve is None:
    return MocReflectedDomainCoupledEulerTransonicShockStateCompatibility(
      status=status_type.FRONTIER_DATA_FAILURE,
      transition_required=transition.transition_required,
      required_upstream_mach=transition.required_upstream_mach,
      source='global-euler-shock-frontier-downstream-shock-state-compatibility-v1',
    )
  ####
  points = tuple(curve.shock_points_m)
  states = tuple(curve.downstream_states)
  static_pressures = tuple(curve.downstream_static_pressure_Pa)
  total_pressures = tuple(curve.downstream_total_pressure_Pa)
  lengths = (len(points), len(states), len(static_pressures), len(total_pressures))
  if not lengths[0] or len(set(lengths)) != 1:
    return MocReflectedDomainCoupledEulerTransonicShockStateCompatibility(
      status=status_type.FRONTIER_DATA_FAILURE,
      transition_required=transition.transition_required,
      required_upstream_mach=transition.required_upstream_mach,
      frontier_sample_count=lengths[0],
      source='global-euler-shock-frontier-downstream-shock-state-compatibility-v1',
    )
  ####
  frontier_machs = tuple(float(state.mach) for state in states)
  if not transition.transition_required:
    return MocReflectedDomainCoupledEulerTransonicShockStateCompatibility(
      status=status_type.NOT_REQUIRED,
      transition_required=False,
      frontier_sample_count=len(states),
      frontier_downstream_mach_min=min(frontier_machs),
      frontier_downstream_mach_max=max(frontier_machs),
      source='global-euler-shock-frontier-downstream-shock-state-compatibility-v1',
    )
  ####
  shock_state = transition.shock_state
  if shock_state is None:
    return MocReflectedDomainCoupledEulerTransonicShockStateCompatibility(
      status=status_type.FRONTIER_DATA_FAILURE,
      transition_required=True,
      required_upstream_mach=transition.required_upstream_mach,
      frontier_sample_count=len(states),
      frontier_downstream_mach_min=min(frontier_machs),
      frontier_downstream_mach_max=max(frontier_machs),
      source='global-euler-shock-frontier-downstream-shock-state-compatibility-v1',
    )
  ####
  expected_mach = float(shock_state.downstream_mach)
  expected_static = float(shock_state.downstream_static_pressure_Pa)
  expected_total = float(shock_state.downstream_total_pressure_Pa)
  candidates: list[tuple[float, int, float, float, float]] = []
  for index, (state, static_pressure, total_pressure) in enumerate(zip(
    states,
    static_pressures,
    total_pressures,
    strict=True,
  )):
    mach_residual = abs(float(state.mach) - expected_mach)
    static_residual = abs(float(static_pressure) - expected_static) / max(
      abs(expected_static),
      abs(float(static_pressure)),
      1.0,
    )
    total_residual = abs(float(total_pressure) - expected_total) / max(
      abs(expected_total),
      abs(float(total_pressure)),
      1.0,
    )
    score = max(
      mach_residual / 1.0e-6,
      static_residual / 1.0e-6,
      total_residual / 1.0e-6,
    )
    candidates.append((score, index, mach_residual, static_residual, total_residual))
  ####
  _score, nearest_index, mach_residual, static_residual, total_residual = min(
    candidates,
    key=lambda candidate: candidate[0],
  )
  matching = tuple(
    candidate
    for candidate in candidates
    if candidate[2] <= 1.0e-6
    and candidate[3] <= 1.0e-6
    and candidate[4] <= 1.0e-6
  )
  status = (
    status_type.MATCHED_FRONTIER_STATE
    if matching
    else status_type.DOWNSTREAM_SHOCK_STATE_NOT_RETAINED
  )
  return MocReflectedDomainCoupledEulerTransonicShockStateCompatibility(
    status=status,
    transition_required=True,
    required_upstream_mach=transition.required_upstream_mach,
    expected_downstream_mach=expected_mach,
    expected_downstream_static_pressure_Pa=expected_static,
    expected_downstream_total_pressure_Pa=expected_total,
    frontier_sample_count=len(states),
    frontier_downstream_mach_min=min(frontier_machs),
    frontier_downstream_mach_max=max(frontier_machs),
    matching_sample_count=len(matching),
    nearest_sample_index=nearest_index,
    nearest_sample_point_m=tuple(float(value) for value in points[nearest_index]),
    nearest_mach_residual=mach_residual,
    nearest_static_pressure_residual_fraction=static_residual,
    nearest_total_pressure_residual_fraction=total_residual,
    source='global-euler-shock-frontier-downstream-shock-state-compatibility-v1',
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainCoupledEulerFreeBoundaryRequest:
  """Typed inputs for one constant-gamma downstream field solve.

  ``reference_total_temperature_K`` is explicit because the existing scalar
  mixed-regime handoff intentionally carries no absolute temperature.  It is
  a thermodynamic input to this research lane, not an inferred chemistry
  result.
  """

  mixed_regime_request: MocReflectedDomainMixedRegimeBoundaryRequest
  reference_total_temperature_K: float
  gas_constant_J_kgK: float = 287.05
  axial_cell_count: int = 12
  transverse_cell_count: int = 6
  # The pressure-boundary flux is less diffusive than the former ghost-state
  # Rusanov boundary.  A higher, still sub-unit CFL keeps the research ladder
  # within its explicit pseudo-time budget as the mesh is refined.
  cfl_number: float = 0.85
  max_pseudo_iterations: int = 1200
  max_shape_iterations: int = 18
  euler_residual_tolerance: float = 5.0e-4
  free_boundary_pressure_tolerance_fraction: float = 0.10
  free_boundary_normal_velocity_tolerance_fraction: float = 0.05
  centerline_normal_velocity_tolerance_fraction: float = 0.05
  shape_convergence_tolerance: float = 1.0e-3
  shape_relaxation: float = 0.35
  pressure_shape_relaxation: float = 0.20
  free_boundary_update_mode: MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode = (
    MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode.PRESSURE_SLOPE_RESEARCH
  )
  free_boundary_flux_mode: MocReflectedDomainCoupledEulerFreeBoundaryFluxMode = (
    MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
    .SPECIFIED_PRESSURE_MATERIAL_STREAMLINE
  )
  centerline_flux_mode: MocReflectedDomainCoupledEulerCenterlineFluxMode = (
    MocReflectedDomainCoupledEulerCenterlineFluxMode.MATERIAL_WALL
  )
  downstream_length_m: float | None = None
  source: str = COUPLED_EULER_FREE_BOUNDARY_MODEL
  outlet_static_pressure_Pa: float | None = None
  outlet_boundary_mode: MocReflectedDomainCoupledEulerOutletBoundaryMode = (
    MocReflectedDomainCoupledEulerOutletBoundaryMode.PRESSURE_GHOST_RUSANOV
  )
  inlet_boundary_mode: MocReflectedDomainCoupledEulerInletBoundaryMode = (
    MocReflectedDomainCoupledEulerInletBoundaryMode.FULL_STATE_RUSANOV
  )
  transonic_shock_geometry: MocTransonicShockGeometryRequest | None = None
  transonic_shock_interface: MocTransonicShockInterfaceResult | None = None
  transonic_shock_interface_profile: MocTransonicShockInterfaceProfile | None = None
  transonic_shock_interface_field_placement: (
    MocTransonicShockInterfaceFieldPlacementResult | None
  ) = None
  physical_field_continuation_profile: (
    MocPhysicalFieldContinuationProfileResult | None
  ) = None
  physical_field_shock_front_condition: (
    MocPhysicalFieldShockFrontConditionResult | None
  ) = None
  continuation_initial_state_seed: (
    MocCoupledEulerContinuationInitialStateSeed | None
  ) = None
  moving_mixed_regime_interface: MocMovingMixedRegimeInterfaceResult | None = None
  source_expansion_fan_inlet_result: Any | None = None
  require_conservative_moving_interface_flux_closure: bool = False
  # Optional explicit entropy/mixing closure law.  The concrete profile lives
  # in the validation lane; the solver consumes its structural contract.
  entropy_closure_profile: Any | None = None
  # Optional solver-owned pressure targets for the free-boundary cell columns.
  # These are a downstream handoff seam, not a promotion or validation claim.
  free_boundary_pressure_profile_Pa: tuple[float, ...] | None = None
  free_boundary_pressure_profile_x_stations_m: tuple[float, ...] | None = None
  free_boundary_pressure_profile_source: str | None = None
  # Optional solver-owned ordinate targets for the free-boundary nodes.  The
  # geometry profile is intentionally separate from pressure: pressure
  # feedback cannot silently repair a spatial boundary mismatch.
  free_boundary_geometry_profile_y_m: tuple[float, ...] | None = None
  free_boundary_geometry_profile_x_stations_m: tuple[float, ...] | None = None
  free_boundary_geometry_profile_source: str | None = None
  free_boundary_geometry_profile_lower_ordinate_m: float | None = None
  # Optional complete conservative states at the free-boundary cell columns.
  # These are consumed only by the explicit conservative-state trace flux
  # mode; pressure-only requests cannot silently carry this handoff.
  free_boundary_conservative_state_profile: (
    tuple[tuple[float, float, float, float], ...] | None
  ) = None
  free_boundary_conservative_state_profile_x_stations_m: (
    tuple[float, ...] | None
  ) = None
  free_boundary_conservative_state_profile_source: str | None = None
  # Optional exact upstream state/entropy equation target.  When supplied,
  # the coupled field must consume the equation's entropy-closed cell states
  # and target-node geometry on the same frame; no regridding is permitted.
  upstream_state_equation: (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult | None
  ) = None
  # Optional fixed conservative flux targets from an explicitly lineaged
  # adjacent field.  When present, the target packet is consumed on the exact
  # free-boundary segment frame instead of recomputing a boundary flux from
  # the current interior state.
  free_boundary_conservative_flux_profile: (
    tuple[MocReflectedDomainCoupledEulerFreeBoundaryFluxTarget, ...] | None
  ) = None
  free_boundary_conservative_flux_profile_source: str | None = None

  def __post_init__(self) -> None:
    if not isinstance(
      self.mixed_regime_request,
      MocReflectedDomainMixedRegimeBoundaryRequest,
    ):
      raise TypeError(
        'mixed_regime_request must be a '
        'MocReflectedDomainMixedRegimeBoundaryRequest'
      )
    ####
    if not isinstance(
      self.inlet_boundary_mode,
      MocReflectedDomainCoupledEulerInletBoundaryMode,
    ):
      raise TypeError(
        'inlet_boundary_mode must be a '
        'MocReflectedDomainCoupledEulerInletBoundaryMode'
      )
    ####
    if not isinstance(
      self.outlet_boundary_mode,
      MocReflectedDomainCoupledEulerOutletBoundaryMode,
    ):
      raise TypeError(
        'outlet_boundary_mode must be a '
        'MocReflectedDomainCoupledEulerOutletBoundaryMode'
      )
    ####
    if not isinstance(
      self.free_boundary_update_mode,
      MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode,
    ):
      raise TypeError(
        'free_boundary_update_mode must be a '
        'MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode'
      )
    ####
    if not isinstance(
      self.free_boundary_flux_mode,
      MocReflectedDomainCoupledEulerFreeBoundaryFluxMode,
    ):
      raise TypeError(
        'free_boundary_flux_mode must be a '
        'MocReflectedDomainCoupledEulerFreeBoundaryFluxMode'
      )
    ####
    if not isinstance(
      self.centerline_flux_mode,
      MocReflectedDomainCoupledEulerCenterlineFluxMode,
    ):
      raise TypeError(
        'centerline_flux_mode must be a '
        'MocReflectedDomainCoupledEulerCenterlineFluxMode'
      )
    ####
    for name, value in (
      ('reference_total_temperature_K', self.reference_total_temperature_K),
      ('gas_constant_J_kgK', self.gas_constant_J_kgK),
      ('cfl_number', self.cfl_number),
      ('euler_residual_tolerance', self.euler_residual_tolerance),
      (
        'free_boundary_pressure_tolerance_fraction',
        self.free_boundary_pressure_tolerance_fraction,
      ),
      (
        'free_boundary_normal_velocity_tolerance_fraction',
        self.free_boundary_normal_velocity_tolerance_fraction,
      ),
      (
        'centerline_normal_velocity_tolerance_fraction',
        self.centerline_normal_velocity_tolerance_fraction,
      ),
      ('shape_convergence_tolerance', self.shape_convergence_tolerance),
      ('shape_relaxation', self.shape_relaxation),
    ):
      numeric = float(value)
      if not isfinite(numeric) or numeric <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, numeric)
    ####
    pressure_shape_relaxation = float(self.pressure_shape_relaxation)
    if not isfinite(pressure_shape_relaxation) or pressure_shape_relaxation < 0.0:
      raise ValueError(
        'pressure_shape_relaxation must be finite and nonnegative'
      )
    ####
    object.__setattr__(
      self,
      'pressure_shape_relaxation',
      pressure_shape_relaxation,
    )
    if self.cfl_number >= 1.0:
      raise ValueError('cfl_number must be less than one')
    ####
    if self.free_boundary_pressure_tolerance_fraction >= 1.0:
      raise ValueError(
        'free_boundary_pressure_tolerance_fraction must be less than one'
      )
    ####
    if self.free_boundary_normal_velocity_tolerance_fraction >= 1.0:
      raise ValueError(
        'free_boundary_normal_velocity_tolerance_fraction must be less than one'
      )
    ####
    if self.centerline_normal_velocity_tolerance_fraction >= 1.0:
      raise ValueError(
        'centerline_normal_velocity_tolerance_fraction must be less than one'
      )
    ####
    for name, minimum in (
      ('axial_cell_count', 4),
      ('transverse_cell_count', 3),
      ('max_pseudo_iterations', 20),
      ('max_shape_iterations', 1),
    ):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(
          f'{name} must be an integer greater than or equal to {minimum}'
        )
      ####
    ####
    for name in ('shape_relaxation', 'pressure_shape_relaxation'):
      if getattr(self, name) > 1.0:
        raise ValueError(f'{name} must be no greater than one')
      ####
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be a non-empty string')
    ####
    object.__setattr__(self, 'source', source)
    if self.outlet_static_pressure_Pa is not None:
      outlet_pressure = float(self.outlet_static_pressure_Pa)
      if not isfinite(outlet_pressure) or outlet_pressure <= 0.0:
        raise ValueError(
          'outlet_static_pressure_Pa must be finite and positive when supplied'
        )
      ####
      object.__setattr__(self, 'outlet_static_pressure_Pa', outlet_pressure)
    ####
    if (
      self.outlet_boundary_mode
      is MocReflectedDomainCoupledEulerOutletBoundaryMode
      .CHARACTERISTIC_PRESSURE_RESEARCH
      and self.outlet_static_pressure_Pa is None
    ):
      raise ValueError(
        'characteristic pressure outlet requires outlet_static_pressure_Pa'
      )
    ####
    if self.downstream_length_m is not None:
      downstream_length = float(self.downstream_length_m)
      if not isfinite(downstream_length) or downstream_length <= 0.0:
        raise ValueError(
          'downstream_length_m must be finite and positive when supplied'
        )
      ####
      object.__setattr__(self, 'downstream_length_m', downstream_length)
    ####
    pressure_profile = self.free_boundary_pressure_profile_Pa
    pressure_profile_x = self.free_boundary_pressure_profile_x_stations_m
    pressure_profile_source = self.free_boundary_pressure_profile_source
    if pressure_profile is None:
      if pressure_profile_x is not None or pressure_profile_source is not None:
        raise ValueError(
          'free-boundary pressure-profile coordinates and source require a '
          'pressure profile'
        )
      ####
    else:
      if pressure_profile_x is None or pressure_profile_source is None:
        raise ValueError(
          'free-boundary pressure profile requires aligned coordinates and a '
          'non-empty source'
        )
      ####
      pressures = tuple(float(value) for value in pressure_profile)
      coordinates = tuple(float(value) for value in pressure_profile_x)
      if len(pressures) != self.axial_cell_count:
        raise ValueError(
          'free_boundary_pressure_profile_Pa must contain one value per '
          'axial cell column'
        )
      ####
      if len(coordinates) != len(pressures):
        raise ValueError(
          'free_boundary_pressure_profile_x_stations_m must align with the '
          'pressure profile'
        )
      ####
      if any(not isfinite(value) or value <= 0.0 for value in pressures):
        raise ValueError(
          'free_boundary_pressure_profile_Pa must contain finite positive values'
        )
      ####
      if any(not isfinite(value) for value in coordinates):
        raise ValueError(
          'free_boundary_pressure_profile_x_stations_m must contain finite values'
        )
      ####
      if any(
        second <= first for first, second in zip(coordinates, coordinates[1:])
      ):
        raise ValueError(
          'free_boundary_pressure_profile_x_stations_m must be strictly '
          'downstream ordered'
        )
      ####
      source = str(pressure_profile_source)
      if not source:
        raise ValueError('free_boundary_pressure_profile_source must be non-empty')
      ####
      object.__setattr__(self, 'free_boundary_pressure_profile_Pa', pressures)
      object.__setattr__(self, 'free_boundary_pressure_profile_x_stations_m', coordinates)
      object.__setattr__(self, 'free_boundary_pressure_profile_source', source)
    ####
    geometry_profile = self.free_boundary_geometry_profile_y_m
    geometry_profile_x = self.free_boundary_geometry_profile_x_stations_m
    geometry_profile_source = self.free_boundary_geometry_profile_source
    geometry_profile_lower = (
      self.free_boundary_geometry_profile_lower_ordinate_m
    )
    if geometry_profile is None:
      if (
        geometry_profile_x is not None
        or geometry_profile_source is not None
        or geometry_profile_lower is not None
      ):
        raise ValueError(
          'free-boundary geometry-profile coordinates, source, and lower '
          'ordinate require a geometry profile'
        )
      ####
    else:
      if geometry_profile_x is None or geometry_profile_source is None:
        raise ValueError(
          'free-boundary geometry profile requires aligned coordinates and a '
          'non-empty source'
        )
      ####
      ordinates = tuple(float(value) for value in geometry_profile)
      coordinates = tuple(float(value) for value in geometry_profile_x)
      if len(ordinates) != self.axial_cell_count + 1:
        raise ValueError(
          'free_boundary_geometry_profile_y_m must contain one value per '
          'free-boundary node'
        )
      ####
      if len(coordinates) != len(ordinates):
        raise ValueError(
          'free_boundary_geometry_profile_x_stations_m must align with the '
          'geometry profile'
        )
      ####
      if any(not isfinite(value) for value in (*ordinates, *coordinates)):
        raise ValueError(
          'free-boundary geometry profile values must be finite'
        )
      ####
      if any(
        second <= first for first, second in zip(coordinates, coordinates[1:])
      ):
        raise ValueError(
          'free_boundary_geometry_profile_x_stations_m must be strictly '
          'downstream ordered'
        )
      ####
      source = str(geometry_profile_source)
      if not source:
        raise ValueError(
          'free_boundary_geometry_profile_source must be non-empty'
        )
      ####
      lower_ordinate = (
        float(
          self.mixed_regime_request.control_section.points_m[0][1]
        )
        if geometry_profile_lower is None
        else float(geometry_profile_lower)
      )
      if not isfinite(lower_ordinate):
        raise ValueError(
          'free_boundary_geometry_profile_lower_ordinate_m must be finite'
        )
      ####
      object.__setattr__(self, 'free_boundary_geometry_profile_y_m', ordinates)
      object.__setattr__(
        self,
        'free_boundary_geometry_profile_x_stations_m',
        coordinates,
      )
      object.__setattr__(self, 'free_boundary_geometry_profile_source', source)
      object.__setattr__(
        self,
        'free_boundary_geometry_profile_lower_ordinate_m',
        lower_ordinate,
      )
    ####
    conservative_profile = self.free_boundary_conservative_state_profile
    conservative_profile_x = (
      self.free_boundary_conservative_state_profile_x_stations_m
    )
    conservative_profile_source = (
      self.free_boundary_conservative_state_profile_source
    )
    if conservative_profile is None:
      if conservative_profile_x is not None or conservative_profile_source is not None:
        raise ValueError(
          'free-boundary conservative-state profile coordinates and source '
          'require a profile'
        )
      ####
    else:
      if conservative_profile_x is None or conservative_profile_source is None:
        raise ValueError(
          'free-boundary conservative-state profile requires aligned '
          'coordinates and a non-empty source'
        )
      ####
      states = tuple(
        tuple(float(value) for value in state)
        for state in conservative_profile
      )
      coordinates = tuple(float(value) for value in conservative_profile_x)
      if len(states) != self.axial_cell_count:
        raise ValueError(
          'free-boundary conservative-state profile must contain one state '
          'per axial cell column'
        )
      ####
      if len(coordinates) != len(states):
        raise ValueError(
          'free-boundary conservative-state profile coordinates must align '
          'with the state profile'
        )
      ####
      if any(
        len(state) != 4
        or any(not isfinite(value) for value in state)
        for state in states
      ):
        raise ValueError(
          'free-boundary conservative-state profile must contain four finite '
          'values per state'
        )
      ####
      gamma = float(self.mixed_regime_request.control_section.samples[0].gamma)
      for state in states:
        density = state[0]
        if density <= 0.0:
          raise ValueError(
            'free-boundary conservative-state density must be positive'
          )
        ####
        velocity_u = state[1] / density
        velocity_v = state[2] / density
        pressure = (gamma - 1.0) * (
          state[3]
          - 0.5 * density * (velocity_u * velocity_u + velocity_v * velocity_v)
        )
        if not isfinite(pressure) or pressure <= 0.0:
          raise ValueError(
            'free-boundary conservative-state profile must have positive '
            'thermodynamic pressure'
          )
        ####
      ####
      if any(not isfinite(value) for value in coordinates):
        raise ValueError(
          'free-boundary conservative-state profile coordinates must be finite'
        )
      ####
      if any(
        second <= first for first, second in zip(coordinates, coordinates[1:])
      ):
        raise ValueError(
          'free-boundary conservative-state profile coordinates must be '
          'strictly downstream ordered'
        )
      ####
      source = str(conservative_profile_source)
      if not source:
        raise ValueError(
          'free-boundary conservative-state profile source must be non-empty'
        )
      ####
      object.__setattr__(
        self,
        'free_boundary_conservative_state_profile',
        states,
      )
      object.__setattr__(
        self,
        'free_boundary_conservative_state_profile_x_stations_m',
        coordinates,
      )
      object.__setattr__(
        self,
        'free_boundary_conservative_state_profile_source',
        source,
      )
    ####
    if self.upstream_state_equation is not None:
      target_points, target_states, target_profile_x = (
        _upstream_state_equation_target_fields(
          self.upstream_state_equation,
          self.mixed_regime_request,
          self.axial_cell_count,
        )
      )
      physical_field_continuation_verified = False
      if self.inlet_boundary_mode is (
        MocReflectedDomainCoupledEulerInletBoundaryMode
        .SOLVER_OWNED_PHYSICAL_FIELD_CONTINUATION_PROFILE
      ):
        continuation = self.physical_field_continuation_profile
        shock_front = self.physical_field_shock_front_condition
        closure = self.mixed_regime_request.closure
        global_euler = None if closure is None else closure.global_euler
        physical_field = (
          None
          if global_euler is None or global_euler.physical_field is None
          else global_euler.physical_field.field
        )
        physical_field_continuation_verified = bool(
          continuation is not None
          and shock_front is not None
          and physical_field is not None
          and continuation.converged
          and shock_front.converged
          and continuation.field is physical_field
          and continuation.request.field is physical_field
          and shock_front.field is physical_field
          and shock_front.continuation_profile is continuation
          and shock_front.request.continuation_profile is continuation
          and shock_front.coupled_inlet_profile is not None
          and shock_front.coupled_inlet_profile_verified
        )
      ####
      if self.inlet_boundary_mode not in (
        MocReflectedDomainCoupledEulerInletBoundaryMode.FULL_STATE_RUSANOV,
        MocReflectedDomainCoupledEulerInletBoundaryMode.SUBSONIC_CHARACTERISTIC,
      ) and not physical_field_continuation_verified:
        raise ValueError(
          'upstream_state_equation consumption requires a supported '
          'full-state, subsonic-characteristic, or exactly audited '
          'physical-field-continuation inlet mode'
        )
      ####
      if self.free_boundary_update_mode is not (
        MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode.PRESSURE_SLOPE_RESEARCH
      ):
        raise ValueError(
          'upstream_state_equation consumption currently requires the '
          'pressure-slope research free-boundary update mode'
        )
      ####
      if self.free_boundary_conservative_state_profile is None:
        raise ValueError(
          'upstream_state_equation consumption requires its exact '
          'conservative-state profile'
        )
      ####
      if tuple(self.free_boundary_conservative_state_profile) != target_states:
        raise ValueError(
          'free-boundary conservative-state profile must exactly match the '
          'upstream state-equation entropy-closed target profile'
        )
      ####
      if not _coordinate_profile_matches(
        tuple(self.free_boundary_conservative_state_profile_x_stations_m or ()),
        target_profile_x,
      ):
        raise ValueError(
          'free-boundary conservative-state stations must match the exact '
          'upstream state-equation target segment frame'
        )
      ####
      if self.free_boundary_geometry_profile_y_m is None:
        raise ValueError(
          'upstream_state_equation consumption requires its exact geometry '
          'profile'
        )
      ####
      if tuple(self.free_boundary_geometry_profile_y_m) != tuple(
        point[1] for point in target_points
      ):
        raise ValueError(
          'free-boundary geometry ordinates must exactly match the upstream '
          'state-equation target nodes'
        )
      ####
      if not _coordinate_profile_matches(
        tuple(self.free_boundary_geometry_profile_x_stations_m or ()),
        tuple(point[0] for point in target_points),
      ):
        raise ValueError(
          'free-boundary geometry stations must match the exact upstream '
          'state-equation target-node frame'
        )
      ####
      control_lower = float(
        self.mixed_regime_request.control_section.points_m[0][1]
      )
      geometry_lower = self.free_boundary_geometry_profile_lower_ordinate_m
      if geometry_lower is None or abs(geometry_lower - control_lower) > max(
        1.0e-10,
        1.0e-8 * max(abs(geometry_lower or 0.0), abs(control_lower), 1.0),
      ):
        raise ValueError(
          'upstream_state_equation geometry lower ordinate must match the '
          'coupled-field inlet frame exactly'
        )
      ####
      if any(
        value is not None
        for value in (
          self.entropy_closure_profile,
          self.free_boundary_pressure_profile_Pa,
          self.free_boundary_pressure_profile_x_stations_m,
          self.free_boundary_pressure_profile_source,
          self.free_boundary_conservative_flux_profile,
          self.free_boundary_conservative_flux_profile_source,
        )
      ):
        raise ValueError(
          'upstream_state_equation consumption cannot be combined with a '
          'pressure, entropy-profile, or fixed-flux free-boundary target'
        )
      ####
    ####
    conservative_state_trace_modes = (
      MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
      .CONSERVATIVE_STATE_TRACE_RUSANOV,
      MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
      .CONSERVATIVE_STATE_TRACE_ENTROPY_COMPATIBLE_RUSANOV,
    )
    if self.free_boundary_flux_mode in conservative_state_trace_modes and (
      self.free_boundary_conservative_state_profile is None
    ):
      raise ValueError(
        'conservative-state trace flux mode requires an explicit '
        'free-boundary conservative-state profile'
      )
    ####
    if self.free_boundary_flux_mode is (
      MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
      .SPECIFIED_PRESSURE_MATERIAL_STREAMLINE
    ) and self.free_boundary_conservative_state_profile is not None:
      raise ValueError(
        'specified-pressure material-streamline flux mode cannot consume a '
        'conservative-state profile'
      )
    ####
    flux_profile = self.free_boundary_conservative_flux_profile
    flux_profile_source = self.free_boundary_conservative_flux_profile_source
    if flux_profile is None:
      if flux_profile_source is not None:
        raise ValueError(
          'free-boundary conservative-flux profile source requires a profile'
        )
      ####
    else:
      if self.free_boundary_flux_mode is not (
        MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
        .CONSERVATIVE_STATE_TRACE_RUSANOV
      ):
        raise ValueError(
          'free-boundary conservative-flux targets require the explicit '
          'non-entropy-compatible conservative-state trace Rusanov mode'
        )
      ####
      targets = tuple(flux_profile)
      if len(targets) != self.axial_cell_count:
        raise ValueError(
          'free-boundary conservative-flux profile must contain one target '
          'per axial cell column'
        )
      ####
      if any(
        not isinstance(
          target,
          MocReflectedDomainCoupledEulerFreeBoundaryFluxTarget,
        )
        for target in targets
      ):
        raise TypeError(
          'free-boundary conservative-flux profile must contain typed '
          'MocReflectedDomainCoupledEulerFreeBoundaryFluxTarget values'
        )
      ####
      if flux_profile_source is None or not str(flux_profile_source):
        raise ValueError(
          'free-boundary conservative-flux profile requires a non-empty source'
        )
      ####
      object.__setattr__(self, 'free_boundary_conservative_flux_profile', targets)
      object.__setattr__(
        self,
        'free_boundary_conservative_flux_profile_source',
        str(flux_profile_source),
      )
    ####
    if self.free_boundary_update_mode is (
      MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode.KINEMATIC_STREAMLINE
    ):
      if self.pressure_shape_relaxation != 0.0:
        raise ValueError(
          'kinematic-streamline free-boundary updates require '
          'pressure_shape_relaxation=0.0'
        )
      ####
      if self.free_boundary_geometry_profile_y_m is not None:
        raise ValueError(
          'kinematic-streamline free-boundary updates cannot consume an '
          'externally prescribed geometry profile'
        )
      ####
    elif self.pressure_shape_relaxation <= 0.0:
      raise ValueError(
        'pressure-slope free-boundary updates require a positive '
        'pressure_shape_relaxation'
      )
    ####
    if self.transonic_shock_geometry is not None and not isinstance(
      self.transonic_shock_geometry,
      MocTransonicShockGeometryRequest,
    ):
      raise TypeError(
        'transonic_shock_geometry must be a '
        'MocTransonicShockGeometryRequest or None'
      )
    ####
    if self.entropy_closure_profile is not None:
      _profile_x, _profile_total, profile_static, _profile_relaxation = (
        _entropy_closure_profile_fields(
          self.entropy_closure_profile,
          self.mixed_regime_request,
          self.axial_cell_count,
        )
      )
      _ambient_entrainment_profile_fields(
        self.entropy_closure_profile,
        self.mixed_regime_request.ambient_pressure_Pa,
        self.axial_cell_count,
      )
      if self.free_boundary_pressure_profile_Pa is None:
        raise ValueError(
          'entropy_closure_profile requires an explicit aligned '
          'free-boundary static-pressure profile'
        )
      ####
      if tuple(self.free_boundary_pressure_profile_Pa) != profile_static:
        raise ValueError(
          'free-boundary static-pressure profile must exactly match the '
          'entropy_closure_profile target pressure'
        )
      ####
      if tuple(self.free_boundary_pressure_profile_x_stations_m or ()) != _profile_x:
        raise ValueError(
          'free-boundary pressure stations must exactly match the '
          'entropy_closure_profile stations'
        )
      ####
    ####
    if self.transonic_shock_interface is not None and not isinstance(
      self.transonic_shock_interface,
      MocTransonicShockInterfaceResult,
    ):
      raise TypeError(
        'transonic_shock_interface must be a '
        'MocTransonicShockInterfaceResult or None'
      )
    ####
    if self.transonic_shock_interface_profile is not None and not isinstance(
      self.transonic_shock_interface_profile,
      MocTransonicShockInterfaceProfile,
    ):
      raise TypeError(
        'transonic_shock_interface_profile must be a '
        'MocTransonicShockInterfaceProfile or None'
      )
    ####
    if self.transonic_shock_interface_field_placement is not None and not isinstance(
      self.transonic_shock_interface_field_placement,
      MocTransonicShockInterfaceFieldPlacementResult,
    ):
      raise TypeError(
        'transonic_shock_interface_field_placement must be a '
        'MocTransonicShockInterfaceFieldPlacementResult or None'
      )
    ####
    if self.physical_field_continuation_profile is not None and not isinstance(
      self.physical_field_continuation_profile,
      MocPhysicalFieldContinuationProfileResult,
    ):
      raise TypeError(
        'physical_field_continuation_profile must be a '
        'MocPhysicalFieldContinuationProfileResult or None'
      )
    ####
    if self.physical_field_shock_front_condition is not None and not isinstance(
      self.physical_field_shock_front_condition,
      MocPhysicalFieldShockFrontConditionResult,
    ):
      raise TypeError(
        'physical_field_shock_front_condition must be a '
        'MocPhysicalFieldShockFrontConditionResult or None'
      )
    ####
    if self.continuation_initial_state_seed is not None and not isinstance(
      self.continuation_initial_state_seed,
      MocCoupledEulerContinuationInitialStateSeed,
    ):
      raise TypeError(
        'continuation_initial_state_seed must be a '
        'MocCoupledEulerContinuationInitialStateSeed or None'
      )
    ####
    if self.moving_mixed_regime_interface is not None and not isinstance(
      self.moving_mixed_regime_interface,
      MocMovingMixedRegimeInterfaceResult,
    ):
      raise TypeError(
        'moving_mixed_regime_interface must be a '
        'MocMovingMixedRegimeInterfaceResult or None'
      )
    ####
    source_fan_mode = self.inlet_boundary_mode is (
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_SOURCE_EXPANSION_FAN_PROFILE
    )
    if source_fan_mode != (self.source_expansion_fan_inlet_result is not None):
      raise ValueError(
        'solver-owned source-expansion-fan mode requires its exact audited '
        'fan inlet result, and other inlet modes must not supply it'
      )
    ####
    if source_fan_mode:
      if any(
        value is not None
        for value in (
          self.transonic_shock_geometry,
          self.transonic_shock_interface,
          self.transonic_shock_interface_profile,
          self.transonic_shock_interface_field_placement,
          self.physical_field_continuation_profile,
          self.physical_field_shock_front_condition,
          self.moving_mixed_regime_interface,
          self.entropy_closure_profile,
          self.free_boundary_pressure_profile_Pa,
          self.free_boundary_pressure_profile_x_stations_m,
          self.free_boundary_pressure_profile_source,
          self.free_boundary_geometry_profile_y_m,
          self.free_boundary_geometry_profile_x_stations_m,
          self.free_boundary_geometry_profile_source,
          self.free_boundary_geometry_profile_lower_ordinate_m,
          self.free_boundary_conservative_state_profile,
          self.free_boundary_conservative_state_profile_x_stations_m,
          self.free_boundary_conservative_state_profile_source,
          self.upstream_state_equation,
          self.free_boundary_conservative_flux_profile,
          self.free_boundary_conservative_flux_profile_source,
        )
      ):
        raise ValueError(
          'source-expansion-fan inlet mode accepts only its exact audited '
          'inlet profile and solver-owned ambient boundary; competing '
          'handoffs are not combined'
        )
      ####
      _source_expansion_fan_inlet_result_fields(
        self.source_expansion_fan_inlet_result,
        self.mixed_regime_request,
        self.reference_total_temperature_K,
        self.gas_constant_J_kgK,
        self.transverse_cell_count,
      )
    ####
    if not isinstance(
      self.require_conservative_moving_interface_flux_closure,
      bool,
    ):
      raise TypeError(
        'require_conservative_moving_interface_flux_closure must be a bool'
      )
    ####
    if self.entropy_closure_profile is not None:
      _entropy_closure_profile_fields(
        self.entropy_closure_profile,
        self.mixed_regime_request,
        self.axial_cell_count,
      )
    ####
    if (
      self.inlet_boundary_mode
      is MocReflectedDomainCoupledEulerInletBoundaryMode.SCALAR_NORMAL_SHOCK_BRANCH
    ) != (self.transonic_shock_geometry is not None):
      raise ValueError(
        'scalar-normal-shock-branch mode requires transonic_shock_geometry, '
        'and other inlet modes must not supply it'
      )
    ####
    if (
      self.inlet_boundary_mode
      is MocReflectedDomainCoupledEulerInletBoundaryMode.AUDITED_SHOCK_INTERFACE
    ) != (self.transonic_shock_interface is not None):
      raise ValueError(
        'audited-shock-interface mode requires transonic_shock_interface, '
        'and other inlet modes must not supply it'
      )
    ####
    profile_mode = self.inlet_boundary_mode in (
      MocReflectedDomainCoupledEulerInletBoundaryMode.AUDITED_SHOCK_INTERFACE_PROFILE,
      MocReflectedDomainCoupledEulerInletBoundaryMode.AUDITED_INTERIOR_SHOCK_INTERFACE_PROFILE,
    )
    if profile_mode != (self.transonic_shock_interface_profile is not None):
      raise ValueError(
        'an audited shock-interface-profile mode requires '
        'transonic_shock_interface_profile, and other inlet modes must not '
      'supply it'
      )
    ####
    placement_mode = (
      self.inlet_boundary_mode
      is MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_INTERIOR_SHOCK_INTERFACE_PROFILE
    )
    if placement_mode != (
      self.transonic_shock_interface_field_placement is not None
    ):
      raise ValueError(
        'solver-owned interior shock-interface mode requires '
        'transonic_shock_interface_field_placement, and other inlet modes '
      'must not supply it'
      )
    ####
    moving_mixed_regime_mode = self.inlet_boundary_mode in (
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_MOVING_MIXED_REGIME_SUBSONIC_FIELD,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_MOVING_MIXED_REGIME_TWO_SIDED_FIELD,
    )
    two_sided_moving_regime_mode = (
      self.inlet_boundary_mode
      is MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_MOVING_MIXED_REGIME_TWO_SIDED_FIELD
    )
    if moving_mixed_regime_mode != (
      self.moving_mixed_regime_interface is not None
    ):
      raise ValueError(
        'solver-owned moving mixed-regime subsonic-field mode requires '
        'moving_mixed_regime_interface, and other inlet modes must not supply it'
      )
    ####
    if (
      self.require_conservative_moving_interface_flux_closure
      and not moving_mixed_regime_mode
    ):
      raise ValueError(
        'require_conservative_moving_interface_flux_closure requires a '
        'solver-owned moving mixed-regime inlet mode'
      )
    ####
    if moving_mixed_regime_mode:
      handoff = self.moving_mixed_regime_interface
      assert handoff is not None
      if handoff.request.sample_count != self.transverse_cell_count:
        raise ValueError(
          'moving mixed-regime field mode requires the retained boundary '
          'sample count to equal the coupled transverse cell count; no '
          'interpolation or remapping is accepted'
        )
      ####
      if any(
        value is not None
        for value in (
          self.transonic_shock_geometry,
          self.transonic_shock_interface,
          self.transonic_shock_interface_profile,
          self.transonic_shock_interface_field_placement,
          self.physical_field_continuation_profile,
          self.physical_field_shock_front_condition,
          self.entropy_closure_profile,
          self.free_boundary_pressure_profile_Pa,
          self.free_boundary_pressure_profile_x_stations_m,
          self.free_boundary_pressure_profile_source,
          self.free_boundary_geometry_profile_y_m,
          self.free_boundary_geometry_profile_x_stations_m,
          self.free_boundary_geometry_profile_source,
          self.free_boundary_geometry_profile_lower_ordinate_m,
        )
      ):
        raise ValueError(
          'moving mixed-regime field mode accepts only its exact conservative '
          'boundary seam and solver-owned ambient free-boundary targets; '
          'other handoffs would change the retained coordinate or entropy frame'
        )
      ####
      if two_sided_moving_regime_mode and (
        handoff.two_sided_shock_boundary is None
        or not handoff.two_sided_shock_boundary_verified
      ):
        raise ValueError(
          'solver-owned moving mixed-regime two-sided mode requires the '
          'independently audited two-sided shock-boundary handoff'
        )
      ####
      if two_sided_moving_regime_mode and (
        handoff.two_sided_companion_field is None
        or not handoff.two_sided_companion_field_verified
      ):
        raise ValueError(
          'solver-owned moving mixed-regime two-sided mode requires the '
          'independently audited open companion-field handoff'
        )
      ####
      if self.require_conservative_moving_interface_flux_closure and not (
        handoff.request.two_sided_moving_interface_conservative_flux_verified
        and handoff.request.two_sided_moving_interface_response_source
        and handoff.request.two_sided_moving_interface_law_id
      ):
        raise ValueError(
          'strict moving-interface consumer mode requires the typed '
          'conservative-flux response/law handoff; no downgrade to the '
          'research-only moving seam is allowed'
        )
      ####
    ####
    continuation_mode = self.inlet_boundary_mode in (
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_CONTINUATION_PROFILE,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_PRESSURE_FREE_BOUNDARY,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY,
    )
    if continuation_mode != (
      self.physical_field_continuation_profile is not None
    ):
      raise ValueError(
        'solver-owned physical-field continuation modes require '
        'physical_field_continuation_profile, and other inlet modes must not '
        'supply it'
      )
    ####
    if continuation_mode != (
      self.physical_field_shock_front_condition is not None
    ):
      raise ValueError(
        'solver-owned physical-field continuation modes require an explicit '
        'physical-field shock-front condition, and other inlet modes must not '
        'supply it'
      )
    ####
    if (
      self.physical_field_shock_front_condition is not None
      and self.physical_field_continuation_profile is not None
      and self.physical_field_shock_front_condition.continuation_profile
      != self.physical_field_continuation_profile
    ):
      raise ValueError(
        'physical-field shock-front condition must retain the exact '
        'physical-field continuation profile supplied to the request'
      )
    ####
    if (
      continuation_mode
      and self.physical_field_shock_front_condition is not None
      and self.physical_field_shock_front_condition.coupled_inlet_profile is None
    ):
      raise ValueError(
        'solver-owned physical-field continuation modes require the retained '
        'shock-front condition to carry a complete coupled inlet profile'
      )
    ####
    pressure_free_boundary_mode = (
      self.inlet_boundary_mode
      is MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_PRESSURE_FREE_BOUNDARY
    )
    if pressure_free_boundary_mode and (
      self.free_boundary_pressure_profile_Pa is None
      or self.free_boundary_pressure_profile_x_stations_m is None
      or self.free_boundary_pressure_profile_source is None
    ):
      raise ValueError(
        'solver-owned physical-field pressure free-boundary mode requires '
        'an explicit pressure profile with aligned stations and source'
      )
    ####
    ambient_pressure_free_boundary_mode = (
      self.inlet_boundary_mode
      is MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY
    )
    if ambient_pressure_free_boundary_mode and any(
      value is not None
      for value in (
        self.free_boundary_pressure_profile_Pa,
        self.free_boundary_pressure_profile_x_stations_m,
        self.free_boundary_pressure_profile_source,
        self.free_boundary_geometry_profile_y_m,
        self.free_boundary_geometry_profile_x_stations_m,
        self.free_boundary_geometry_profile_source,
        self.free_boundary_geometry_profile_lower_ordinate_m,
      )
    ):
      raise ValueError(
        'solver-owned physical-field ambient-pressure free-boundary mode '
        'owns the uniform ambient pressure target and geometry; explicit '
        'pressure or geometry profiles are not accepted'
      )
    ####
    if pressure_free_boundary_mode and self.free_boundary_geometry_profile_y_m is not None:
      raise ValueError(
        'solver-owned physical-field pressure free-boundary mode must not '
        'supply a geometry profile; the coupled solver owns boundary shape'
      )
    ####
    if (
      self.transonic_shock_interface is not None
      and self.transonic_shock_interface_profile is not None
    ):
      raise ValueError(
        'scalar shock-interface and shock-interface profile handoffs are '
        'mutually exclusive'
      )
    ####
    if (
      self.transonic_shock_interface_profile is not None
      and self.transonic_shock_interface_field_placement is not None
    ):
      raise ValueError(
        'explicit shock-interface profile and solver-owned placement handoff '
      'are mutually exclusive'
      )
    ####
    if (
      self.physical_field_continuation_profile is not None
      and (
        self.transonic_shock_interface is not None
        or self.transonic_shock_interface_profile is not None
        or self.transonic_shock_interface_field_placement is not None
      )
    ):
      raise ValueError(
        'physical-field continuation and shock-interface handoffs are '
        'mutually exclusive'
      )
    ####
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': COUPLED_EULER_FREE_BOUNDARY_MODEL,
      'source': self.source,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'mixed_regime_request': self.mixed_regime_request.as_report(),
      'reference_total_temperature_K': self.reference_total_temperature_K,
      'gas_constant_J_kgK': self.gas_constant_J_kgK,
      'axial_cell_count': self.axial_cell_count,
      'transverse_cell_count': self.transverse_cell_count,
      'cfl_number': self.cfl_number,
      'max_pseudo_iterations': self.max_pseudo_iterations,
      'max_shape_iterations': self.max_shape_iterations,
      'euler_residual_tolerance': self.euler_residual_tolerance,
      'free_boundary_pressure_tolerance_fraction': (
        self.free_boundary_pressure_tolerance_fraction
      ),
      'free_boundary_normal_velocity_tolerance_fraction': (
        self.free_boundary_normal_velocity_tolerance_fraction
      ),
      'centerline_normal_velocity_tolerance_fraction': (
        self.centerline_normal_velocity_tolerance_fraction
      ),
      'shape_convergence_tolerance': self.shape_convergence_tolerance,
      'shape_relaxation': self.shape_relaxation,
      'pressure_shape_relaxation': self.pressure_shape_relaxation,
      'free_boundary_update_mode': self.free_boundary_update_mode.value,
      'free_boundary_flux_mode': self.free_boundary_flux_mode.value,
      'centerline_flux_mode': self.centerline_flux_mode.value,
      'downstream_length_m': self.downstream_length_m,
      'effective_downstream_length_m': self.effective_downstream_length_m,
      'outlet_static_pressure_Pa': self.outlet_static_pressure_Pa,
      'outlet_boundary_mode': self.outlet_boundary_mode.value,
      'free_boundary_pressure_profile_Pa': self.free_boundary_pressure_profile_Pa,
      'free_boundary_pressure_profile_x_stations_m': (
        self.free_boundary_pressure_profile_x_stations_m
      ),
      'free_boundary_pressure_profile_source': (
        self.free_boundary_pressure_profile_source
      ),
      'free_boundary_geometry_profile_y_m': (
        self.free_boundary_geometry_profile_y_m
      ),
      'free_boundary_geometry_profile_x_stations_m': (
        self.free_boundary_geometry_profile_x_stations_m
      ),
      'free_boundary_geometry_profile_source': (
        self.free_boundary_geometry_profile_source
      ),
      'free_boundary_geometry_profile_lower_ordinate_m': (
        self.free_boundary_geometry_profile_lower_ordinate_m
      ),
      'free_boundary_conservative_state_profile': (
        self.free_boundary_conservative_state_profile
      ),
      'free_boundary_conservative_state_profile_x_stations_m': (
        self.free_boundary_conservative_state_profile_x_stations_m
      ),
      'free_boundary_conservative_state_profile_source': (
        self.free_boundary_conservative_state_profile_source
      ),
      'upstream_state_equation': (
        None
        if self.upstream_state_equation is None
        else self.upstream_state_equation.as_report()
      ),
      'free_boundary_conservative_flux_profile': (
        None
        if self.free_boundary_conservative_flux_profile is None
        else tuple(
          target.as_report()
          for target in self.free_boundary_conservative_flux_profile
        )
      ),
      'free_boundary_conservative_flux_profile_source': (
        self.free_boundary_conservative_flux_profile_source
      ),
      'inlet_boundary_mode': self.inlet_boundary_mode.value,
      'transonic_shock_geometry': (
        None
        if self.transonic_shock_geometry is None
        else self.transonic_shock_geometry.as_report()
      ),
      'transonic_shock_interface': (
        None
        if self.transonic_shock_interface is None
        else self.transonic_shock_interface.as_report()
      ),
      'transonic_shock_interface_profile': (
        None
        if self.transonic_shock_interface_profile is None
        else self.transonic_shock_interface_profile.as_report()
      ),
      'transonic_shock_interface_field_placement': (
        None
        if self.transonic_shock_interface_field_placement is None
        else self.transonic_shock_interface_field_placement.as_report()
      ),
      'physical_field_continuation_profile': (
        None
        if self.physical_field_continuation_profile is None
        else self.physical_field_continuation_profile.as_report()
      ),
      'physical_field_shock_front_condition': (
        None
        if self.physical_field_shock_front_condition is None
        else self.physical_field_shock_front_condition.as_report()
      ),
      'continuation_initial_state_seed': (
        None
        if self.continuation_initial_state_seed is None
        else self.continuation_initial_state_seed.as_report()
      ),
      'moving_mixed_regime_interface': (
        None
        if self.moving_mixed_regime_interface is None
        else self.moving_mixed_regime_interface.as_report()
      ),
      'source_expansion_fan_inlet_result': (
        None
        if self.source_expansion_fan_inlet_result is None
        else self.source_expansion_fan_inlet_result.as_report()
      ),
      'require_conservative_moving_interface_flux_closure': (
        self.require_conservative_moving_interface_flux_closure
      ),
      'entropy_closure_profile': (
        None
        if self.entropy_closure_profile is None
        else self.entropy_closure_profile.as_report()
      ),
      'free_boundary_flux_model': self.free_boundary_flux_mode.value,
      'claim_status': (
        'constant-gamma-coupled-euler-free-boundary-research-lane; '
        'independent-audit-and-external-validation-required'
      ),
    }
  ####

  @property
  def source_closure_fingerprint(self) -> str:
    """Return the exact global closure fingerprint carried by the request."""

    return self.mixed_regime_request.closure_fingerprint
  ####

  @property
  def effective_downstream_length_m(self) -> float:
    """Return the explicit study window or the bound reference window."""

    return float(
      self.mixed_regime_request.downstream_length_m
      if self.downstream_length_m is None
      else self.downstream_length_m
    )
  ####
####


def build_reflected_domain_coupled_euler_free_boundary_request(
  mixed_regime_request: MocReflectedDomainMixedRegimeBoundaryRequest,
  *,
  reference_total_temperature_K: float,
  gas_constant_J_kgK: float = 287.05,
  axial_cell_count: int = 12,
  transverse_cell_count: int = 6,
  cfl_number: float = 0.85,
  max_pseudo_iterations: int = 1200,
  max_shape_iterations: int = 18,
  euler_residual_tolerance: float = 5.0e-4,
  free_boundary_pressure_tolerance_fraction: float = 0.10,
  free_boundary_normal_velocity_tolerance_fraction: float = 0.05,
  centerline_normal_velocity_tolerance_fraction: float = 0.05,
  shape_convergence_tolerance: float = 1.0e-3,
  shape_relaxation: float = 0.35,
  pressure_shape_relaxation: float = 0.20,
  free_boundary_update_mode: MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode = (
    MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode.PRESSURE_SLOPE_RESEARCH
  ),
  free_boundary_flux_mode: MocReflectedDomainCoupledEulerFreeBoundaryFluxMode = (
    MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
    .SPECIFIED_PRESSURE_MATERIAL_STREAMLINE
  ),
  centerline_flux_mode: MocReflectedDomainCoupledEulerCenterlineFluxMode = (
    MocReflectedDomainCoupledEulerCenterlineFluxMode.MATERIAL_WALL
  ),
  downstream_length_m: float | None = None,
  source: str = COUPLED_EULER_FREE_BOUNDARY_MODEL,
  outlet_static_pressure_Pa: float | None = None,
  outlet_boundary_mode: MocReflectedDomainCoupledEulerOutletBoundaryMode = (
    MocReflectedDomainCoupledEulerOutletBoundaryMode.PRESSURE_GHOST_RUSANOV
  ),
  inlet_boundary_mode: MocReflectedDomainCoupledEulerInletBoundaryMode = (
    MocReflectedDomainCoupledEulerInletBoundaryMode.FULL_STATE_RUSANOV
  ),
  transonic_shock_geometry: MocTransonicShockGeometryRequest | None = None,
  transonic_shock_interface: MocTransonicShockInterfaceResult | None = None,
  transonic_shock_interface_profile: MocTransonicShockInterfaceProfile | None = None,
  transonic_shock_interface_field_placement: (
    MocTransonicShockInterfaceFieldPlacementResult | None
  ) = None,
  physical_field_continuation_profile: (
    MocPhysicalFieldContinuationProfileResult | None
  ) = None,
  physical_field_shock_front_condition: (
    MocPhysicalFieldShockFrontConditionResult | None
  ) = None,
  continuation_initial_state_seed: (
    MocCoupledEulerContinuationInitialStateSeed | None
  ) = None,
  moving_mixed_regime_interface: MocMovingMixedRegimeInterfaceResult | None = None,
  source_expansion_fan_inlet_result: Any | None = None,
  require_conservative_moving_interface_flux_closure: bool = False,
  entropy_closure_profile: Any | None = None,
  free_boundary_pressure_profile_Pa: tuple[float, ...] | None = None,
  free_boundary_pressure_profile_x_stations_m: tuple[float, ...] | None = None,
  free_boundary_pressure_profile_source: str | None = None,
  free_boundary_geometry_profile_y_m: tuple[float, ...] | None = None,
  free_boundary_geometry_profile_x_stations_m: tuple[float, ...] | None = None,
  free_boundary_geometry_profile_source: str | None = None,
  free_boundary_geometry_profile_lower_ordinate_m: float | None = None,
  free_boundary_conservative_state_profile: (
    tuple[tuple[float, float, float, float], ...] | None
  ) = None,
  free_boundary_conservative_state_profile_x_stations_m: (
    tuple[float, ...] | None
  ) = None,
  free_boundary_conservative_state_profile_source: str | None = None,
  upstream_state_equation: (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult | None
  ) = None,
  free_boundary_conservative_flux_profile: (
    tuple[MocReflectedDomainCoupledEulerFreeBoundaryFluxTarget, ...] | None
  ) = None,
  free_boundary_conservative_flux_profile_source: str | None = None,
) -> MocReflectedDomainCoupledEulerFreeBoundaryRequest:
  """Bind one mixed-regime reference to the coupled-Euler research lane.

  The mixed-regime request must already be solver-bound to a global closure.
  This builder makes that lineage explicit at the coupled-field seam and
  prevents callers from silently replacing the upstream reference with a
  separately constructed control section.  It does not change the claim
  ceiling: the resulting request is still a constant-gamma research case.
  """

  if not isinstance(
    mixed_regime_request,
    MocReflectedDomainMixedRegimeBoundaryRequest,
  ):
    raise TypeError(
      'mixed_regime_request must be a '
      'MocReflectedDomainMixedRegimeBoundaryRequest'
    )
  ####
  return MocReflectedDomainCoupledEulerFreeBoundaryRequest(
    mixed_regime_request=mixed_regime_request,
    reference_total_temperature_K=reference_total_temperature_K,
    gas_constant_J_kgK=gas_constant_J_kgK,
    axial_cell_count=axial_cell_count,
    transverse_cell_count=transverse_cell_count,
    cfl_number=cfl_number,
    max_pseudo_iterations=max_pseudo_iterations,
    max_shape_iterations=max_shape_iterations,
    euler_residual_tolerance=euler_residual_tolerance,
    free_boundary_pressure_tolerance_fraction=(
      free_boundary_pressure_tolerance_fraction
    ),
    free_boundary_normal_velocity_tolerance_fraction=(
      free_boundary_normal_velocity_tolerance_fraction
    ),
    centerline_normal_velocity_tolerance_fraction=(
      centerline_normal_velocity_tolerance_fraction
    ),
    shape_convergence_tolerance=shape_convergence_tolerance,
    shape_relaxation=shape_relaxation,
    pressure_shape_relaxation=pressure_shape_relaxation,
    free_boundary_update_mode=free_boundary_update_mode,
    free_boundary_flux_mode=free_boundary_flux_mode,
    centerline_flux_mode=centerline_flux_mode,
    downstream_length_m=downstream_length_m,
    source=source,
    outlet_static_pressure_Pa=outlet_static_pressure_Pa,
    outlet_boundary_mode=outlet_boundary_mode,
    inlet_boundary_mode=inlet_boundary_mode,
    transonic_shock_geometry=transonic_shock_geometry,
    transonic_shock_interface=transonic_shock_interface,
    transonic_shock_interface_profile=transonic_shock_interface_profile,
    transonic_shock_interface_field_placement=(
      transonic_shock_interface_field_placement
    ),
    physical_field_continuation_profile=physical_field_continuation_profile,
    physical_field_shock_front_condition=physical_field_shock_front_condition,
    continuation_initial_state_seed=continuation_initial_state_seed,
    moving_mixed_regime_interface=moving_mixed_regime_interface,
    source_expansion_fan_inlet_result=source_expansion_fan_inlet_result,
    require_conservative_moving_interface_flux_closure=(
      require_conservative_moving_interface_flux_closure
    ),
    entropy_closure_profile=entropy_closure_profile,
    free_boundary_pressure_profile_Pa=free_boundary_pressure_profile_Pa,
    free_boundary_pressure_profile_x_stations_m=(
      free_boundary_pressure_profile_x_stations_m
    ),
    free_boundary_pressure_profile_source=free_boundary_pressure_profile_source,
    free_boundary_geometry_profile_y_m=free_boundary_geometry_profile_y_m,
    free_boundary_geometry_profile_x_stations_m=(
      free_boundary_geometry_profile_x_stations_m
    ),
    free_boundary_geometry_profile_source=free_boundary_geometry_profile_source,
    free_boundary_geometry_profile_lower_ordinate_m=(
      free_boundary_geometry_profile_lower_ordinate_m
    ),
    free_boundary_conservative_state_profile=(
      free_boundary_conservative_state_profile
    ),
    free_boundary_conservative_state_profile_x_stations_m=(
      free_boundary_conservative_state_profile_x_stations_m
    ),
    free_boundary_conservative_state_profile_source=(
      free_boundary_conservative_state_profile_source
    ),
    upstream_state_equation=upstream_state_equation,
    free_boundary_conservative_flux_profile=(
      free_boundary_conservative_flux_profile
    ),
    free_boundary_conservative_flux_profile_source=(
      free_boundary_conservative_flux_profile_source
    ),
  )
####


class MocReflectedDomainCoupledEulerInletCharacteristicCompatibilityStatus(
  str, Enum
):
  """Outcome for reconstructing a subsonic characteristic inlet state."""

  NO_ADMISSIBLE_MACH_ROOT = 'no-admissible-mach-root'
####


def _inlet_request_fingerprint(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
) -> str:
  """Fingerprint the complete immutable inlet request report."""

  payload = json.dumps(
    request.as_report(),
    sort_keys=True,
    separators=(',', ':'),
    default=str,
    allow_nan=False,
  ).encode('utf-8')
  return hashlib.sha256(payload).hexdigest()
####


def _inlet_field_state_fingerprint(states: np.ndarray) -> str:
  """Fingerprint the exact conservative state snapshot used by the flux pass."""

  canonical = np.asarray(states, dtype='<f8')
  return hashlib.sha256(canonical.tobytes(order='C')).hexdigest()
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainCoupledEulerInletCharacteristicCompatibility:
  """Replay packet for a rejected subsonic inlet characteristic state.

  The attempted field snapshot is retained because the failed pseudo-time
  trial can differ from the field later returned as the solver's failure
  result. This packet describes compatibility only; it does not imply field
  convergence or physical closure.
  """

  status: MocReflectedDomainCoupledEulerInletCharacteristicCompatibilityStatus
  request_fingerprint: str
  source_closure_fingerprint: str
  field_state_fingerprint: str
  attempted_field_states_by_cell: tuple[
    tuple[tuple[float, float, float, float], ...], ...
  ]
  inlet_face_index: int
  inlet_face_midpoint_m: tuple[float, float]
  interior_conservative_state: tuple[float, float, float, float]
  reference_conservative_state: tuple[float, float, float, float]
  gamma: float
  gas_constant_J_kgK: float
  outgoing_invariant_m_s: float
  admissible_outgoing_invariant_min_m_s: float
  admissible_outgoing_invariant_max_m_s: float
  signed_invariant_gap_m_s: float

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainCoupledEulerInletCharacteristicCompatibilityStatus,
    ):
      raise TypeError('status must identify the inlet compatibility outcome')
    ####
    for name in (
      'request_fingerprint',
      'source_closure_fingerprint',
      'field_state_fingerprint',
    ):
      value = str(getattr(self, name))
      if len(value) != 64 or any(char not in '0123456789abcdef' for char in value):
        raise ValueError(f'{name} must be a lowercase SHA-256 digest')
      ####
      object.__setattr__(self, name, value)
    ####
    states = tuple(
      tuple(tuple(float(component) for component in state) for state in row)
      for row in self.attempted_field_states_by_cell
    )
    if not states or not states[0] or any(
      len(state) != 4 or any(not isfinite(value) for value in state)
      for row in states
      for state in row
    ) or any(len(row) != len(states[0]) for row in states):
      raise ValueError('attempted field snapshot must be a finite rectangular Euler field')
    ####
    if isinstance(self.inlet_face_index, bool) or not isinstance(
      self.inlet_face_index, int
    ) or not 0 <= self.inlet_face_index < len(states[0]):
      raise ValueError('inlet_face_index must identify a transverse inlet face')
    ####
    midpoint = tuple(float(value) for value in self.inlet_face_midpoint_m)
    if len(midpoint) != 2 or any(not isfinite(value) for value in midpoint):
      raise ValueError('inlet_face_midpoint_m must contain two finite coordinates')
    ####
    interior = tuple(float(value) for value in self.interior_conservative_state)
    reference = tuple(float(value) for value in self.reference_conservative_state)
    if len(interior) != 4 or len(reference) != 4 or any(
      not isfinite(value) for value in (*interior, *reference)
    ):
      raise ValueError('inlet conservative states must contain four finite values')
    ####
    if interior != states[0][self.inlet_face_index]:
      raise ValueError('interior state must match the attempted field snapshot')
    ####
    gamma = float(self.gamma)
    gas_constant = float(self.gas_constant_J_kgK)
    values = tuple(
      float(getattr(self, name))
      for name in (
        'outgoing_invariant_m_s',
        'admissible_outgoing_invariant_min_m_s',
        'admissible_outgoing_invariant_max_m_s',
        'signed_invariant_gap_m_s',
      )
    )
    if gamma <= 1.0 or gas_constant <= 0.0 or not all(
      isfinite(value) for value in (gamma, gas_constant, *values)
    ):
      raise ValueError('inlet compatibility thermodynamics and invariants must be finite')
    ####
    outgoing, lower, upper, signed_gap = values
    if lower >= upper or signed_gap == 0.0:
      raise ValueError('no-root compatibility requires a nonzero signed gap')
    ####
    expected_gap = outgoing - (upper if outgoing > upper else lower)
    if not np.isclose(signed_gap, expected_gap, rtol=1.0e-10, atol=1.0e-10):
      raise ValueError('signed_invariant_gap_m_s does not match the admissible interval')
    ####
    object.__setattr__(self, 'attempted_field_states_by_cell', states)
    object.__setattr__(self, 'inlet_face_midpoint_m', midpoint)
    object.__setattr__(self, 'interior_conservative_state', interior)
    object.__setattr__(self, 'reference_conservative_state', reference)
    object.__setattr__(self, 'gamma', gamma)
    object.__setattr__(self, 'gas_constant_J_kgK', gas_constant)
    for name, value in zip(
      (
        'outgoing_invariant_m_s',
        'admissible_outgoing_invariant_min_m_s',
        'admissible_outgoing_invariant_max_m_s',
        'signed_invariant_gap_m_s',
      ),
      values,
      strict=True,
    ):
      object.__setattr__(self, name, value)
    ####
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'request_fingerprint': self.request_fingerprint,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'field_state_fingerprint': self.field_state_fingerprint,
      'attempted_field_states_by_cell': self.attempted_field_states_by_cell,
      'inlet_face_index': self.inlet_face_index,
      'inlet_face_midpoint_m': self.inlet_face_midpoint_m,
      'interior_conservative_state': self.interior_conservative_state,
      'reference_conservative_state': self.reference_conservative_state,
      'gamma': self.gamma,
      'gas_constant_J_kgK': self.gas_constant_J_kgK,
      'outgoing_invariant_m_s': self.outgoing_invariant_m_s,
      'admissible_outgoing_invariant_min_m_s': (
        self.admissible_outgoing_invariant_min_m_s
      ),
      'admissible_outgoing_invariant_max_m_s': (
        self.admissible_outgoing_invariant_max_m_s
      ),
      'signed_invariant_gap_m_s': self.signed_invariant_gap_m_s,
      'replay_scope': 'inlet-characteristic-compatibility-only',
      'physical_closure_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


class _SubsonicCharacteristicInletFailure(RuntimeError):
  """Carry typed attempted-state evidence out of the flux evaluation."""

  def __init__(
    self,
    compatibility: MocReflectedDomainCoupledEulerInletCharacteristicCompatibility,
    message: str,
  ) -> None:
    super().__init__(message)
    self.compatibility = compatibility
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainCoupledEulerFreeBoundaryResult:
  """Mesh-backed result with explicit local and promotion-level gates."""

  status: MocReflectedDomainCoupledEulerFreeBoundaryStatus
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest | None
  message: str = ''
  x_stations_m: tuple[float, ...] = ()
  free_boundary_points_m: tuple[tuple[float, float], ...] = ()
  free_boundary_adjacent_static_pressure_Pa: tuple[float, ...] = ()
  cell_centers_m: tuple[tuple[float, float], ...] = ()
  conservative_states_by_cell: tuple[tuple[float, float, float, float], ...] = ()
  inlet_boundary_conservative_states_by_face: tuple[
    tuple[float, float, float, float], ...
  ] = ()
  inlet_characteristic_compatibility: (
    MocReflectedDomainCoupledEulerInletCharacteristicCompatibility | None
  ) = None
  density_by_cell_kg_m3: tuple[float, ...] = ()
  static_pressure_by_cell_Pa: tuple[float, ...] = ()
  temperature_by_cell_K: tuple[float, ...] = ()
  velocity_u_by_cell_m_s: tuple[float, ...] = ()
  velocity_v_by_cell_m_s: tuple[float, ...] = ()
  mach_by_cell: tuple[float, ...] = ()
  total_pressure_by_cell_Pa: tuple[float, ...] = ()
  entropy_proxy_by_cell: tuple[float, ...] = ()
  entropy_production_fraction_by_cell: tuple[float, ...] = ()
  residual_channels_by_cell: tuple[tuple[float, float, float, float, float], ...] = ()
  # Retain directional conservative residuals separately from the
  # nonnegative admission magnitudes.  The first four entries are signed
  # mass, streamwise momentum, transverse momentum, and energy residuals in
  # the same local scales as ``residual_channels_by_cell``.  The fifth entry
  # remains the maximum absolute component for the composite Euler channel.
  signed_residual_channels_by_cell: tuple[
    tuple[float, float, float, float, float], ...
  ] = ()
  residual_history: tuple[float, ...] = ()
  shape_residual_history_m: tuple[float, ...] = ()
  free_boundary_pressure_residuals_Pa: tuple[float, ...] = ()
  # Signed residuals are retained for solver-owned boundary response.  A
  # positive pressure residual means the adjacent interior pressure is above
  # its target; the normal-velocity sign follows the outward top-face normal.
  free_boundary_signed_pressure_residuals_Pa: tuple[float, ...] = ()
  free_boundary_normal_velocity_residuals_m_s: tuple[float, ...] = ()
  free_boundary_signed_normal_velocity_residuals_m_s: tuple[float, ...] = ()
  centerline_normal_velocity_residuals_m_s: tuple[float, ...] = ()
  free_boundary_pressure_profile_consumed: bool = False
  free_boundary_geometry_profile_consumed: bool = False
  free_boundary_conservative_state_profile_consumed: bool = False
  upstream_state_equation_consumed: bool = False
  upstream_state_equation_target_frame_verified: bool = False
  free_boundary_conservative_flux_profile_consumed: bool = False
  free_boundary_conservative_flux_profile_frame_verified: bool = False
  free_boundary_ambient_pressure_target_consumed: bool = False
  pseudo_iteration_count: int = 0
  shape_iteration_count: int = 0
  maximum_conservative_mass_residual: float | None = None
  maximum_conservative_streamwise_momentum_residual: float | None = None
  maximum_conservative_transverse_momentum_residual: float | None = None
  maximum_conservative_energy_residual: float | None = None
  maximum_conservative_euler_residual: float | None = None
  maximum_free_boundary_pressure_residual_Pa: float | None = None
  maximum_free_boundary_normal_velocity_residual_m_s: float | None = None
  maximum_free_boundary_normal_velocity_residual_fraction: float | None = None
  maximum_centerline_normal_velocity_residual_m_s: float | None = None
  maximum_centerline_normal_velocity_residual_fraction: float | None = None
  maximum_shape_residual_m: float | None = None
  maximum_entropy_transport_residual: float | None = None
  maximum_entropy_production_fraction: float | None = None
  entropy_closure_total_pressure_residuals_Pa: tuple[float, ...] = ()
  maximum_entropy_closure_total_pressure_residual_Pa: float | None = None
  coupled_euler_field_verified: bool = False
  free_boundary_condition_verified: bool = False
  centerline_condition_verified: bool = False
  entropy_transport_verified: bool = False
  entropy_closure_profile_consumed: bool = False
  entropy_closure_profile_verified: bool = False
  conservative_euler_residuals_measured: bool = False
  conservative_euler_residuals_verified: bool = False
  residual_channel_coverage: MappingProxyType = field(
    default_factory=lambda: MappingProxyType({})
  )
  residual_channel_validity: MappingProxyType = field(
    default_factory=lambda: MappingProxyType({})
  )
  canonical_free_boundary_verified: bool = False
  canonical_euler_verified: bool = False
  external_validation_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  cell_vertices_by_cell_m: tuple[tuple[tuple[float, float], ...], ...] = ()
  subsonic_pressure_budget: (
    MocReflectedDomainCoupledEulerSubsonicPressureBudget | None
  ) = None
  free_boundary_pressure_profile_compatibility: (
    MocReflectedDomainCoupledEulerPressureProfileCompatibility | None
  ) = None
  transonic_transition: MocTransonicTransitionResult | None = None
  transonic_transition_audit: MocTransonicTransitionAudit | None = None
  transonic_shock_geometry: MocTransonicShockGeometryResult | None = None
  transonic_shock_geometry_audit: MocTransonicShockGeometryAudit | None = None
  transonic_shock_interface: MocTransonicShockInterfaceResult | None = None
  transonic_shock_interface_consumed: bool = False
  transonic_shock_interface_profile: MocTransonicShockInterfaceProfile | None = None
  transonic_shock_interface_profile_consumed: bool = False
  transonic_shock_interface_field_placement: (
    MocTransonicShockInterfaceFieldPlacementResult | None
  ) = None
  transonic_shock_interface_field_placement_consumed: bool = False
  physical_field_continuation_profile: (
    MocPhysicalFieldContinuationProfileResult | None
  ) = None
  physical_field_continuation_profile_consumed: bool = False
  physical_field_shock_front_condition: (
    MocPhysicalFieldShockFrontConditionResult | None
  ) = None
  physical_field_shock_front_condition_consumed: bool = False
  continuation_initial_state_seed_consumed: bool = False
  moving_mixed_regime_interface: MocMovingMixedRegimeInterfaceResult | None = None
  moving_mixed_regime_interface_consumed: bool = False
  two_sided_shock_boundary_consumed: bool = False
  two_sided_companion_field_consumed: bool = False
  inlet_boundary_states_consumed: bool = False
  initial_state_source: str | None = None
  initial_state_field_bound: bool = False
  transonic_frontier_compatibility: (
    MocReflectedDomainCoupledEulerTransonicFrontierCompatibility | None
  ) = None
  transonic_shock_state_compatibility: (
    MocReflectedDomainCoupledEulerTransonicShockStateCompatibility | None
  ) = None
  control_section_compatibility: (
    MocReflectedDomainCoupledEulerControlSectionCompatibility | None
  ) = None

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainCoupledEulerFreeBoundaryStatus,
    ):
      raise TypeError(
        'status must be a '
        'MocReflectedDomainCoupledEulerFreeBoundaryStatus'
      )
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainCoupledEulerFreeBoundaryRequest,
    ):
      raise TypeError(
        'request must be a '
        'MocReflectedDomainCoupledEulerFreeBoundaryRequest or None'
      )
    ####
    if self.inlet_characteristic_compatibility is not None:
      compatibility = self.inlet_characteristic_compatibility
      if not isinstance(
        compatibility,
        MocReflectedDomainCoupledEulerInletCharacteristicCompatibility,
      ):
        raise TypeError(
          'inlet_characteristic_compatibility must be a typed compatibility '
          'record or None'
        )
      ####
      if self.request is None or (
        compatibility.request_fingerprint != _inlet_request_fingerprint(self.request)
        or compatibility.source_closure_fingerprint
        != self.request.source_closure_fingerprint
      ):
        raise ValueError(
          'inlet compatibility record must retain the exact coupled request'
        )
      ####
      if compatibility.field_state_fingerprint != _inlet_field_state_fingerprint(
        np.asarray(compatibility.attempted_field_states_by_cell, dtype=float)
      ):
        raise ValueError(
          'inlet compatibility field-state fingerprint does not match its snapshot'
        )
      ####
      if (
        len(compatibility.attempted_field_states_by_cell)
        != self.request.axial_cell_count
        or len(compatibility.attempted_field_states_by_cell[0])
        != self.request.transverse_cell_count
      ):
        raise ValueError(
          'inlet compatibility field snapshot does not match the request mesh'
        )
      ####
    ####
    for name in (
      'x_stations_m',
      'density_by_cell_kg_m3',
      'static_pressure_by_cell_Pa',
      'temperature_by_cell_K',
      'velocity_u_by_cell_m_s',
      'velocity_v_by_cell_m_s',
      'mach_by_cell',
      'total_pressure_by_cell_Pa',
      'entropy_proxy_by_cell',
      'entropy_production_fraction_by_cell',
      'entropy_closure_total_pressure_residuals_Pa',
      'residual_history',
      'shape_residual_history_m',
      'free_boundary_pressure_residuals_Pa',
      'free_boundary_signed_pressure_residuals_Pa',
      'free_boundary_normal_velocity_residuals_m_s',
      'free_boundary_signed_normal_velocity_residuals_m_s',
      'centerline_normal_velocity_residuals_m_s',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if any(not isfinite(value) for value in values):
        raise ValueError(f'{name} must contain finite values')
      ####
      object.__setattr__(self, name, values)
    ####
    boundary_pressures = tuple(
      float(value)
      for value in self.free_boundary_adjacent_static_pressure_Pa
    )
    if any(not isfinite(value) or value <= 0.0 for value in boundary_pressures):
      raise ValueError(
        'free_boundary_adjacent_static_pressure_Pa must contain finite positive values'
      )
    ####
    if boundary_pressures and len(boundary_pressures) != max(
      len(self.free_boundary_points_m) - 1,
      0,
    ):
      raise ValueError(
        'free_boundary_adjacent_static_pressure_Pa must match the free-boundary '
        'cell columns'
      )
    ####
    object.__setattr__(
      self,
      'free_boundary_adjacent_static_pressure_Pa',
      boundary_pressures,
    )
    if self.request is not None and self.centerline_normal_velocity_residuals_m_s:
      if len(self.centerline_normal_velocity_residuals_m_s) != (
        self.request.axial_cell_count
      ):
        raise ValueError(
          'centerline_normal_velocity_residuals_m_s must contain one value '
          'per axial cell column'
        )
      ####
    ####
    if self.request is not None:
      for name in (
        'free_boundary_pressure_residuals_Pa',
        'free_boundary_signed_pressure_residuals_Pa',
        'free_boundary_normal_velocity_residuals_m_s',
        'free_boundary_signed_normal_velocity_residuals_m_s',
      ):
        values = getattr(self, name)
        if values and len(values) != self.request.axial_cell_count:
          raise ValueError(
            f'{name} must contain one value per axial cell column'
          )
        ####
      ####
    ####
    for name in ('free_boundary_points_m', 'cell_centers_m'):
      values = tuple(
        (float(point[0]), float(point[1]))
        for point in getattr(self, name)
      )
      if any(not all(isfinite(value) for value in point) for point in values):
        raise ValueError(f'{name} must contain finite points')
      ####
      object.__setattr__(self, name, values)
    ####
    states = tuple(
      tuple(float(value) for value in state)
      for state in self.conservative_states_by_cell
    )
    if any(len(state) != 4 for state in states):
      raise ValueError('conservative_states_by_cell must contain four values')
    ####
    if any(not all(isfinite(value) for value in state) for state in states):
      raise ValueError('conservative_states_by_cell must be finite')
    ####
    object.__setattr__(self, 'conservative_states_by_cell', states)
    inlet_states = tuple(
      tuple(float(value) for value in state)
      for state in self.inlet_boundary_conservative_states_by_face
    )
    if any(len(state) != 4 for state in inlet_states):
      raise ValueError(
        'inlet_boundary_conservative_states_by_face must contain four values'
      )
    ####
    if any(not all(isfinite(value) for value in state) for state in inlet_states):
      raise ValueError(
        'inlet_boundary_conservative_states_by_face must be finite'
      )
    ####
    if self.request is not None and self.inlet_boundary_states_consumed and (
      len(inlet_states) != self.request.transverse_cell_count
    ):
      raise ValueError(
        'consumed inlet boundary states must match the transverse cell count'
      )
    ####
    object.__setattr__(
      self,
      'inlet_boundary_conservative_states_by_face',
      inlet_states,
    )
    residuals = tuple(
      tuple(float(value) for value in residual)
      for residual in self.residual_channels_by_cell
    )
    if any(len(residual) != 5 for residual in residuals):
      raise ValueError('residual_channels_by_cell must contain five values')
    ####
    if any(not all(isfinite(value) for value in residual) for residual in residuals):
      raise ValueError('residual_channels_by_cell must be finite')
    ####
    object.__setattr__(self, 'residual_channels_by_cell', residuals)
    signed_residuals = tuple(
      tuple(float(value) for value in residual)
      for residual in self.signed_residual_channels_by_cell
    )
    if any(len(residual) != 5 for residual in signed_residuals):
      raise ValueError(
        'signed_residual_channels_by_cell must contain five values'
      )
    ####
    if any(
      not all(isfinite(value) for value in residual)
      for residual in signed_residuals
    ):
      raise ValueError('signed_residual_channels_by_cell must be finite')
    ####
    if signed_residuals and residuals and len(signed_residuals) != len(residuals):
      raise ValueError(
        'signed_residual_channels_by_cell must match residual channel count'
      )
    ####
    object.__setattr__(
      self,
      'signed_residual_channels_by_cell',
      signed_residuals,
    )
    cell_vertices = tuple(
      tuple(
        (float(point[0]), float(point[1]))
        for point in polygon
      )
      for polygon in self.cell_vertices_by_cell_m
    )
    if any(len(polygon) != 4 for polygon in cell_vertices):
      raise ValueError('cell_vertices_by_cell_m must contain quadrilateral cells')
    ####
    if any(
      not all(isfinite(value) for point in polygon for value in point)
      for polygon in cell_vertices
    ):
      raise ValueError('cell_vertices_by_cell_m must contain finite points')
    ####
    if cell_vertices and len(cell_vertices) != len(states):
      raise ValueError(
        'cell_vertices_by_cell_m must match conservative state count'
      )
    ####
    object.__setattr__(self, 'cell_vertices_by_cell_m', cell_vertices)
    if self.entropy_production_fraction_by_cell:
      if len(self.entropy_production_fraction_by_cell) != len(states):
        raise ValueError(
          'entropy_production_fraction_by_cell must match conservative state count'
        )
      ####
      if any(value < 0.0 for value in self.entropy_production_fraction_by_cell):
        raise ValueError(
          'entropy_production_fraction_by_cell must be nonnegative'
        )
      ####
    ####
    if self.entropy_closure_total_pressure_residuals_Pa:
      if len(self.entropy_closure_total_pressure_residuals_Pa) != len(states):
        raise ValueError(
          'entropy_closure_total_pressure_residuals_Pa must match '
          'conservative state count'
        )
      ####
      if any(
        value < 0.0 for value in self.entropy_closure_total_pressure_residuals_Pa
      ):
        raise ValueError(
          'entropy_closure_total_pressure_residuals_Pa must be nonnegative'
        )
      ####
    ####
    if self.subsonic_pressure_budget is not None and not isinstance(
      self.subsonic_pressure_budget,
      MocReflectedDomainCoupledEulerSubsonicPressureBudget,
    ):
      raise TypeError(
        'subsonic_pressure_budget must be a '
        'MocReflectedDomainCoupledEulerSubsonicPressureBudget or None'
      )
    ####
    if (
      self.free_boundary_pressure_profile_compatibility is not None
      and not isinstance(
        self.free_boundary_pressure_profile_compatibility,
        MocReflectedDomainCoupledEulerPressureProfileCompatibility,
      )
    ):
      raise TypeError(
        'free_boundary_pressure_profile_compatibility must be a '
        'MocReflectedDomainCoupledEulerPressureProfileCompatibility or None'
      )
    ####
    if self.transonic_transition is not None and not isinstance(
      self.transonic_transition,
      MocTransonicTransitionResult,
    ):
      raise TypeError(
        'transonic_transition must be a MocTransonicTransitionResult or None'
      )
    ####
    if self.transonic_transition_audit is not None and not isinstance(
      self.transonic_transition_audit,
      MocTransonicTransitionAudit,
    ):
      raise TypeError(
        'transonic_transition_audit must be a MocTransonicTransitionAudit or None'
      )
    ####
    if self.transonic_shock_geometry is not None and not isinstance(
      self.transonic_shock_geometry,
      MocTransonicShockGeometryResult,
    ):
      raise TypeError(
        'transonic_shock_geometry must be a '
        'MocTransonicShockGeometryResult or None'
      )
    ####
    if self.transonic_shock_geometry_audit is not None and not isinstance(
      self.transonic_shock_geometry_audit,
      MocTransonicShockGeometryAudit,
    ):
      raise TypeError(
        'transonic_shock_geometry_audit must be a '
        'MocTransonicShockGeometryAudit or None'
      )
    ####
    if self.transonic_shock_interface is not None and not isinstance(
      self.transonic_shock_interface,
      MocTransonicShockInterfaceResult,
    ):
      raise TypeError(
        'transonic_shock_interface must be a '
        'MocTransonicShockInterfaceResult or None'
      )
    ####
    if self.transonic_shock_interface_profile is not None and not isinstance(
      self.transonic_shock_interface_profile,
      MocTransonicShockInterfaceProfile,
    ):
      raise TypeError(
        'transonic_shock_interface_profile must be a '
        'MocTransonicShockInterfaceProfile or None'
      )
    ####
    if self.transonic_shock_interface_field_placement is not None and not isinstance(
      self.transonic_shock_interface_field_placement,
      MocTransonicShockInterfaceFieldPlacementResult,
    ):
      raise TypeError(
        'transonic_shock_interface_field_placement must be a '
        'MocTransonicShockInterfaceFieldPlacementResult or None'
      )
    ####
    if self.physical_field_continuation_profile is not None and not isinstance(
      self.physical_field_continuation_profile,
      MocPhysicalFieldContinuationProfileResult,
    ):
      raise TypeError(
        'physical_field_continuation_profile must be a '
        'MocPhysicalFieldContinuationProfileResult or None'
      )
    ####
    if self.physical_field_shock_front_condition is not None and not isinstance(
      self.physical_field_shock_front_condition,
      MocPhysicalFieldShockFrontConditionResult,
    ):
      raise TypeError(
        'physical_field_shock_front_condition must be a '
        'MocPhysicalFieldShockFrontConditionResult or None'
      )
    ####
    if self.moving_mixed_regime_interface is not None and not isinstance(
      self.moving_mixed_regime_interface,
      MocMovingMixedRegimeInterfaceResult,
    ):
      raise TypeError(
        'moving_mixed_regime_interface must be a '
        'MocMovingMixedRegimeInterfaceResult or None'
      )
    ####
    if self.transonic_frontier_compatibility is not None and not isinstance(
      self.transonic_frontier_compatibility,
      MocReflectedDomainCoupledEulerTransonicFrontierCompatibility,
    ):
      raise TypeError(
        'transonic_frontier_compatibility must be a '
        'MocReflectedDomainCoupledEulerTransonicFrontierCompatibility or None'
      )
    ####
    if self.transonic_shock_state_compatibility is not None and not isinstance(
      self.transonic_shock_state_compatibility,
      MocReflectedDomainCoupledEulerTransonicShockStateCompatibility,
    ):
      raise TypeError(
        'transonic_shock_state_compatibility must be a '
        'MocReflectedDomainCoupledEulerTransonicShockStateCompatibility or None'
      )
    ####
    if self.control_section_compatibility is not None and not isinstance(
      self.control_section_compatibility,
      MocReflectedDomainCoupledEulerControlSectionCompatibility,
    ):
      raise TypeError(
        'control_section_compatibility must be a '
        'MocReflectedDomainCoupledEulerControlSectionCompatibility or None'
      )
    ####
    if (
      self.transonic_transition is None
    ) != (
      self.transonic_transition_audit is None
    ):
      raise ValueError(
        'transonic_transition and transonic_transition_audit must be supplied together'
      )
    ####
    if (
      self.transonic_shock_geometry is None
    ) != (
      self.transonic_shock_geometry_audit is None
    ):
      raise ValueError(
        'transonic_shock_geometry and transonic_shock_geometry_audit must be '
        'supplied together'
      )
    ####
    if self.request is not None and (
      self.request.transonic_shock_geometry is None
    ) != (
      self.transonic_shock_geometry is None
    ):
      raise ValueError(
        'retained transonic shock geometry must match the request mode'
      )
    ####
    if self.request is not None and (
      self.request.transonic_shock_interface is None
    ) != (
      self.transonic_shock_interface is None
    ):
      raise ValueError(
        'retained transonic shock interface must match the request mode'
      )
    ####
    expected_profile_present = bool(
      self.request is not None
      and (
        self.request.transonic_shock_interface_profile is not None
        or (
          self.request.transonic_shock_interface_field_placement is not None
          and self.request.transonic_shock_interface_field_placement.profile
          is not None
        )
      )
    )
    if expected_profile_present != (
      self.transonic_shock_interface_profile is not None
    ):
      raise ValueError(
        'retained transonic shock-interface profile must match the request mode'
      )
    ####
    if self.request is not None and (
      self.request.transonic_shock_interface_field_placement is None
    ) != (
      self.transonic_shock_interface_field_placement is None
    ):
      raise ValueError(
      'retained solver-owned field placement must match the request mode'
      )
    ####
    if self.request is not None and (
      self.request.physical_field_continuation_profile is None
    ) != (
      self.physical_field_continuation_profile is None
    ):
      raise ValueError(
        'retained physical-field continuation profile must match the request mode'
      )
    ####
    if self.request is not None and (
      self.request.physical_field_shock_front_condition is None
    ) != (
      self.physical_field_shock_front_condition is None
    ):
      raise ValueError(
        'retained physical-field shock-front condition must match the request mode'
      )
    ####
    if self.request is not None and (
      self.request.moving_mixed_regime_interface is None
    ) != (
      self.moving_mixed_regime_interface is None
    ):
      raise ValueError(
        'retained moving mixed-regime interface must match the request mode'
      )
    ####
    for name in (
      'maximum_conservative_mass_residual',
      'maximum_conservative_streamwise_momentum_residual',
      'maximum_conservative_transverse_momentum_residual',
      'maximum_conservative_energy_residual',
      'maximum_conservative_euler_residual',
      'maximum_free_boundary_pressure_residual_Pa',
      'maximum_free_boundary_normal_velocity_residual_m_s',
      'maximum_free_boundary_normal_velocity_residual_fraction',
      'maximum_centerline_normal_velocity_residual_m_s',
      'maximum_centerline_normal_velocity_residual_fraction',
      'maximum_shape_residual_m',
      'maximum_entropy_transport_residual',
      'maximum_entropy_production_fraction',
      'maximum_entropy_closure_total_pressure_residual_Pa',
    ):
      value = getattr(self, name)
      if value is not None:
        numeric = float(value)
        if not isfinite(numeric) or numeric < 0.0:
          raise ValueError(f'{name} must be finite and nonnegative')
        ####
        object.__setattr__(self, name, numeric)
      ####
    ####
    for name in (
      'coupled_euler_field_verified',
      'free_boundary_condition_verified',
      'centerline_condition_verified',
      'entropy_transport_verified',
      'entropy_closure_profile_consumed',
      'entropy_closure_profile_verified',
      'conservative_euler_residuals_measured',
      'conservative_euler_residuals_verified',
      'canonical_free_boundary_verified',
      'canonical_euler_verified',
      'external_validation_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not isinstance(self.transonic_shock_interface_consumed, bool):
      raise TypeError('transonic_shock_interface_consumed must be a bool')
    ####
    if not isinstance(self.transonic_shock_interface_profile_consumed, bool):
      raise TypeError(
        'transonic_shock_interface_profile_consumed must be a bool'
      )
    ####
    if not isinstance(
      self.transonic_shock_interface_field_placement_consumed,
      bool,
    ):
      raise TypeError(
        'transonic_shock_interface_field_placement_consumed must be a bool'
      )
    ####
    if not isinstance(
      self.physical_field_continuation_profile_consumed,
      bool,
    ):
      raise TypeError(
        'physical_field_continuation_profile_consumed must be a bool'
      )
    ####
    if not isinstance(
      self.physical_field_shock_front_condition_consumed,
      bool,
    ):
      raise TypeError(
        'physical_field_shock_front_condition_consumed must be a bool'
      )
    ####
    if not isinstance(self.continuation_initial_state_seed_consumed, bool):
      raise TypeError('continuation_initial_state_seed_consumed must be a bool')
    ####
    if self.continuation_initial_state_seed_consumed and (
      self.request is None
      or self.request.continuation_initial_state_seed is None
    ):
      raise ValueError(
        'a consumed continuation seed must be retained by the exact request'
      )
    ####
    if not isinstance(self.moving_mixed_regime_interface_consumed, bool):
      raise TypeError(
        'moving_mixed_regime_interface_consumed must be a bool'
      )
    ####
    if not isinstance(self.two_sided_shock_boundary_consumed, bool):
      raise TypeError(
        'two_sided_shock_boundary_consumed must be a bool'
      )
    ####
    if not isinstance(self.two_sided_companion_field_consumed, bool):
      raise TypeError(
        'two_sided_companion_field_consumed must be a bool'
      )
    ####
    if not isinstance(self.inlet_boundary_states_consumed, bool):
      raise TypeError('inlet_boundary_states_consumed must be a bool')
    ####
    if self.initial_state_source is not None and not isinstance(
      self.initial_state_source,
      str,
    ):
      raise TypeError('initial_state_source must be a string or None')
    ####
    if not isinstance(self.initial_state_field_bound, bool):
      raise TypeError('initial_state_field_bound must be a bool')
    ####
    if not isinstance(self.free_boundary_pressure_profile_consumed, bool):
      raise TypeError('free_boundary_pressure_profile_consumed must be a bool')
    ####
    if not isinstance(self.free_boundary_geometry_profile_consumed, bool):
      raise TypeError(
        'free_boundary_geometry_profile_consumed must be a bool'
      )
    ####
    if not isinstance(
      self.free_boundary_conservative_state_profile_consumed,
      bool,
    ):
      raise TypeError(
        'free_boundary_conservative_state_profile_consumed must be a bool'
      )
    ####
    if not isinstance(self.upstream_state_equation_consumed, bool):
      raise TypeError('upstream_state_equation_consumed must be a bool')
    ####
    if not isinstance(self.upstream_state_equation_target_frame_verified, bool):
      raise TypeError(
        'upstream_state_equation_target_frame_verified must be a bool'
      )
    ####
    if not isinstance(
      self.free_boundary_ambient_pressure_target_consumed,
      bool,
    ):
      raise TypeError(
        'free_boundary_ambient_pressure_target_consumed must be a bool'
      )
    ####
    if not isinstance(
      self.free_boundary_conservative_flux_profile_consumed,
      bool,
    ):
      raise TypeError(
        'free_boundary_conservative_flux_profile_consumed must be a bool'
      )
    ####
    if not isinstance(
      self.free_boundary_conservative_flux_profile_frame_verified,
      bool,
    ):
      raise TypeError(
        'free_boundary_conservative_flux_profile_frame_verified must be a bool'
      )
    ####
    coverage = dict(self.residual_channel_coverage)
    validity = dict(self.residual_channel_validity)
    if any(
      not isinstance(key, str) or not isinstance(value, bool)
      for key, value in (*coverage.items(), *validity.items())
    ):
      raise TypeError('residual channel maps must map strings to bool values')
    ####
    object.__setattr__(self, 'residual_channel_coverage', MappingProxyType(coverage))
    object.__setattr__(self, 'residual_channel_validity', MappingProxyType(validity))
    if self.production_claim_allowed:
      raise ValueError('coupled Euler research results cannot allow production claims')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def local_physical_closure_verified(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainCoupledEulerFreeBoundaryStatus.CONVERGED_LOCAL_PHYSICAL_CLOSURE
      and self.coupled_euler_field_verified
      and self.free_boundary_condition_verified
      and self.centerline_condition_verified
      and self.entropy_transport_verified
      and (
        self.request is None
        or self.request.entropy_closure_profile is None
        or (
          self.entropy_closure_profile_consumed
          and self.entropy_closure_profile_verified
        )
      )
      and self.conservative_euler_residuals_measured
      and self.conservative_euler_residuals_verified
    )
  ####

  @property
  def converged(self) -> bool:
    return self.local_physical_closure_verified
  ####

  @property
  def physical_closure_verified(self) -> bool:
    """Report only the local coupled field closure, never canonical status."""

    return self.local_physical_closure_verified
  ####

  @property
  def field_contact_residual_vector(self) -> tuple[float, ...] | None:
    """Return the measured signed field/contact rows in solver order.

    This is an assembly view of the retained local residuals, not evidence
    that the current outer shape iteration solves the combined system.
    """

    has_field_rows = bool(self.signed_residual_channels_by_cell)
    has_contact_rows = bool(self.free_boundary_signed_normal_velocity_residuals_m_s)
    if not has_field_rows and not has_contact_rows:
      return None
    ####
    if not has_field_rows or not has_contact_rows:
      raise ValueError('field/contact residual assembly requires both residual blocks')
    ####
    if len(self.velocity_u_by_cell_m_s) != len(self.signed_residual_channels_by_cell):
      raise ValueError('field/contact residual assembly requires one velocity per cell')
    ####
    if len(self.velocity_v_by_cell_m_s) != len(self.signed_residual_channels_by_cell):
      raise ValueError('field/contact residual assembly requires one velocity per cell')
    ####
    if self.request is not None:
      expected_cells = (
        self.request.axial_cell_count * self.request.transverse_cell_count
      )
      if len(self.signed_residual_channels_by_cell) != expected_cells:
        raise ValueError('Euler residual rows must match the exact request mesh')
      ####
      if len(self.free_boundary_signed_normal_velocity_residuals_m_s) != (
        self.request.axial_cell_count
      ):
        raise ValueError('contact residual rows must match the exact request mesh')
      ####
    ####
    speed_scale = max(
      hypot(u_m_s, v_m_s)
      for u_m_s, v_m_s in zip(
        self.velocity_u_by_cell_m_s,
        self.velocity_v_by_cell_m_s,
        strict=True,
      )
    )
    return assemble_field_contact_residual_vector(
      tuple(row[:4] for row in self.signed_residual_channels_by_cell),
      self.free_boundary_signed_normal_velocity_residuals_m_s,
      contact_velocity_scale_m_s=speed_scale,
    )
  ####

  @property
  def downstream_boundary_closure_verified(self) -> bool:
    """Independent audit and cross-case evidence are still outstanding."""

    return False
  ####

  def as_chain_termination_decision(self) -> MocChainTerminationDecision:
    reason = (
      MocChainTerminationReason.FIDELITY_NOT_ALLOWED
      if self.local_physical_closure_verified
      else MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
    )
    if self.status is (
      MocReflectedDomainCoupledEulerFreeBoundaryStatus.INVALID_INPUT
    ):
      reason = MocChainTerminationReason.INVALID_INPUT
    ####
    return MocChainTerminationDecision(
      physical_termination=False,
      reason=reason,
      message=(
        self.message
        or 'coupled Euler/free-boundary result remains research-only pending '
        'independent audit, refinement, external validation, and contract review'
      ),
      diagnostics={
        'model': COUPLED_EULER_FREE_BOUNDARY_MODEL,
        'status': self.status.value,
        'converged': self.converged,
        'local_physical_closure_verified': self.local_physical_closure_verified,
        'centerline_condition_verified': self.centerline_condition_verified,
        'downstream_boundary_closure_verified': (
          self.downstream_boundary_closure_verified
        ),
        'canonical_free_boundary_verified': self.canonical_free_boundary_verified,
        'canonical_euler_verified': self.canonical_euler_verified,
        'external_validation_verified': self.external_validation_verified,
        'chain_promotion_blocked': self.chain_promotion_blocked,
        'production_claim_allowed': self.production_claim_allowed,
        'transonic_transition': (
          None
          if self.transonic_transition is None
          else self.transonic_transition.as_report()
        ),
        'transonic_transition_audit': (
          None
          if self.transonic_transition_audit is None
          else self.transonic_transition_audit.as_report()
        ),
        'control_section_compatibility': (
          None
          if self.control_section_compatibility is None
          else self.control_section_compatibility.as_report()
        ),
        'free_boundary_pressure_profile_compatibility': (
          None
          if self.free_boundary_pressure_profile_compatibility is None
          else self.free_boundary_pressure_profile_compatibility.as_report()
        ),
        'transonic_shock_interface_consumed': (
          self.transonic_shock_interface_consumed
        ),
        'transonic_shock_interface_profile_consumed': (
          self.transonic_shock_interface_profile_consumed
        ),
        'transonic_shock_interface_field_placement_consumed': (
          self.transonic_shock_interface_field_placement_consumed
        ),
        'physical_field_continuation_profile_consumed': (
          self.physical_field_continuation_profile_consumed
        ),
        'physical_field_shock_front_condition_consumed': (
          self.physical_field_shock_front_condition_consumed
        ),
        'free_boundary_pressure_profile_consumed': (
          self.free_boundary_pressure_profile_consumed
        ),
        'free_boundary_geometry_profile_consumed': (
          self.free_boundary_geometry_profile_consumed
        ),
        'upstream_state_equation_consumed': (
          self.upstream_state_equation_consumed
        ),
        'upstream_state_equation_target_frame_verified': (
          self.upstream_state_equation_target_frame_verified
        ),
        'free_boundary_ambient_pressure_target_consumed': (
          self.free_boundary_ambient_pressure_target_consumed
        ),
        'entropy_closure_profile_consumed': (
          self.entropy_closure_profile_consumed
        ),
        'entropy_closure_profile_verified': (
          self.entropy_closure_profile_verified
        ),
        'entropy_closure_total_pressure_residuals_Pa': (
          self.entropy_closure_total_pressure_residuals_Pa
        ),
        'free_boundary_signed_pressure_residuals_Pa': (
          self.free_boundary_signed_pressure_residuals_Pa
        ),
        'free_boundary_signed_normal_velocity_residuals_m_s': (
          self.free_boundary_signed_normal_velocity_residuals_m_s
        ),
        'centerline_normal_velocity_residuals_m_s': (
          self.centerline_normal_velocity_residuals_m_s
        ),
        'maximum_centerline_normal_velocity_residual_m_s': (
          self.maximum_centerline_normal_velocity_residual_m_s
        ),
        'maximum_centerline_normal_velocity_residual_fraction': (
          self.maximum_centerline_normal_velocity_residual_fraction
        ),
        'maximum_entropy_closure_total_pressure_residual_Pa': (
          self.maximum_entropy_closure_total_pressure_residual_Pa
        ),
        'inlet_boundary_states_consumed': self.inlet_boundary_states_consumed,
        'inlet_characteristic_compatibility': (
          None
          if self.inlet_characteristic_compatibility is None
          else self.inlet_characteristic_compatibility.as_report()
        ),
        'initial_state_source': self.initial_state_source,
        'initial_state_field_bound': self.initial_state_field_bound,
        'inlet_boundary_conservative_states_by_face': (
          self.inlet_boundary_conservative_states_by_face
        ),
        'physical_field_shock_front_condition': (
          None
          if self.physical_field_shock_front_condition is None
          else self.physical_field_shock_front_condition.as_report()
        ),
        'physical_field_continuation_profile': (
          None
          if self.physical_field_continuation_profile is None
          else self.physical_field_continuation_profile.as_report()
        ),
        'transonic_shock_interface_field_placement': (
          None
          if self.transonic_shock_interface_field_placement is None
          else self.transonic_shock_interface_field_placement.as_report()
        ),
        'transonic_frontier_compatibility': (
          None
          if self.transonic_frontier_compatibility is None
          else self.transonic_frontier_compatibility.as_report()
        ),
        'transonic_shock_state_compatibility': (
          None
          if self.transonic_shock_state_compatibility is None
          else self.transonic_shock_state_compatibility.as_report()
        ),
      },
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'model': COUPLED_EULER_FREE_BOUNDARY_MODEL,
      'converged': self.converged,
      'local_physical_closure_verified': self.local_physical_closure_verified,
      'physical_closure_verified': self.physical_closure_verified,
      'downstream_boundary_closure_verified': (
        self.downstream_boundary_closure_verified
      ),
      'x_stations_m': self.x_stations_m,
      'free_boundary_points_m': self.free_boundary_points_m,
      'free_boundary_adjacent_static_pressure_Pa': (
        self.free_boundary_adjacent_static_pressure_Pa
      ),
      'cell_centers_m': self.cell_centers_m,
      'conservative_states_by_cell': self.conservative_states_by_cell,
      'inlet_boundary_conservative_states_by_face': (
        self.inlet_boundary_conservative_states_by_face
      ),
      'inlet_characteristic_compatibility': (
        None
        if self.inlet_characteristic_compatibility is None
        else self.inlet_characteristic_compatibility.as_report()
      ),
      'density_by_cell_kg_m3': self.density_by_cell_kg_m3,
      'static_pressure_by_cell_Pa': self.static_pressure_by_cell_Pa,
      'temperature_by_cell_K': self.temperature_by_cell_K,
      'velocity_u_by_cell_m_s': self.velocity_u_by_cell_m_s,
      'velocity_v_by_cell_m_s': self.velocity_v_by_cell_m_s,
      'mach_by_cell': self.mach_by_cell,
      'total_pressure_by_cell_Pa': self.total_pressure_by_cell_Pa,
      'entropy_proxy_by_cell': self.entropy_proxy_by_cell,
      'entropy_production_fraction_by_cell': (
        self.entropy_production_fraction_by_cell
      ),
      'residual_channels_by_cell': self.residual_channels_by_cell,
      'signed_residual_channels_by_cell': self.signed_residual_channels_by_cell,
      'residual_history': self.residual_history,
      'shape_residual_history_m': self.shape_residual_history_m,
      'free_boundary_pressure_residuals_Pa': (
        self.free_boundary_pressure_residuals_Pa
      ),
      'free_boundary_signed_pressure_residuals_Pa': (
        self.free_boundary_signed_pressure_residuals_Pa
      ),
      'free_boundary_normal_velocity_residuals_m_s': (
        self.free_boundary_normal_velocity_residuals_m_s
      ),
      'free_boundary_signed_normal_velocity_residuals_m_s': (
        self.free_boundary_signed_normal_velocity_residuals_m_s
      ),
      'centerline_normal_velocity_residuals_m_s': (
        self.centerline_normal_velocity_residuals_m_s
      ),
      'free_boundary_pressure_profile_consumed': (
        self.free_boundary_pressure_profile_consumed
      ),
      'free_boundary_geometry_profile_consumed': (
        self.free_boundary_geometry_profile_consumed
      ),
      'free_boundary_conservative_state_profile_consumed': (
        self.free_boundary_conservative_state_profile_consumed
      ),
      'upstream_state_equation_consumed': self.upstream_state_equation_consumed,
      'upstream_state_equation_target_frame_verified': (
        self.upstream_state_equation_target_frame_verified
      ),
      'free_boundary_conservative_flux_profile_consumed': (
        self.free_boundary_conservative_flux_profile_consumed
      ),
      'free_boundary_conservative_flux_profile_frame_verified': (
        self.free_boundary_conservative_flux_profile_frame_verified
      ),
      'free_boundary_ambient_pressure_target_consumed': (
        self.free_boundary_ambient_pressure_target_consumed
      ),
      'pseudo_iteration_count': self.pseudo_iteration_count,
      'shape_iteration_count': self.shape_iteration_count,
      'maximum_conservative_mass_residual': (
        self.maximum_conservative_mass_residual
      ),
      'maximum_conservative_streamwise_momentum_residual': (
        self.maximum_conservative_streamwise_momentum_residual
      ),
      'maximum_conservative_transverse_momentum_residual': (
        self.maximum_conservative_transverse_momentum_residual
      ),
      'maximum_conservative_energy_residual': (
        self.maximum_conservative_energy_residual
      ),
      'maximum_conservative_euler_residual': (
        self.maximum_conservative_euler_residual
      ),
      'maximum_free_boundary_pressure_residual_Pa': (
        self.maximum_free_boundary_pressure_residual_Pa
      ),
      'maximum_free_boundary_normal_velocity_residual_m_s': (
        self.maximum_free_boundary_normal_velocity_residual_m_s
      ),
      'maximum_free_boundary_normal_velocity_residual_fraction': (
        self.maximum_free_boundary_normal_velocity_residual_fraction
      ),
      'maximum_centerline_normal_velocity_residual_m_s': (
        self.maximum_centerline_normal_velocity_residual_m_s
      ),
      'maximum_centerline_normal_velocity_residual_fraction': (
        self.maximum_centerline_normal_velocity_residual_fraction
      ),
      'maximum_shape_residual_m': self.maximum_shape_residual_m,
      'maximum_entropy_transport_residual': (
        self.maximum_entropy_transport_residual
      ),
      'maximum_entropy_production_fraction': (
        self.maximum_entropy_production_fraction
      ),
      'entropy_closure_total_pressure_residuals_Pa': (
        self.entropy_closure_total_pressure_residuals_Pa
      ),
      'maximum_entropy_closure_total_pressure_residual_Pa': (
        self.maximum_entropy_closure_total_pressure_residual_Pa
      ),
      'coupled_euler_field_verified': self.coupled_euler_field_verified,
      'free_boundary_condition_verified': self.free_boundary_condition_verified,
      'centerline_condition_verified': self.centerline_condition_verified,
      'entropy_transport_verified': self.entropy_transport_verified,
      'entropy_closure_profile_consumed': (
        self.entropy_closure_profile_consumed
      ),
      'entropy_closure_profile_verified': (
        self.entropy_closure_profile_verified
      ),
      'conservative_euler_residuals_measured': (
        self.conservative_euler_residuals_measured
      ),
      'conservative_euler_residuals_verified': (
        self.conservative_euler_residuals_verified
      ),
      'residual_channel_coverage': dict(self.residual_channel_coverage),
      'residual_channel_validity': dict(self.residual_channel_validity),
      'canonical_free_boundary_verified': self.canonical_free_boundary_verified,
      'canonical_euler_verified': self.canonical_euler_verified,
      'external_validation_verified': self.external_validation_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'cell_vertices_by_cell_m': self.cell_vertices_by_cell_m,
      'subsonic_pressure_budget': (
        None
        if self.subsonic_pressure_budget is None
        else self.subsonic_pressure_budget.as_report()
      ),
      'free_boundary_pressure_profile_compatibility': (
        None
        if self.free_boundary_pressure_profile_compatibility is None
        else self.free_boundary_pressure_profile_compatibility.as_report()
      ),
      'transonic_transition': (
        None
        if self.transonic_transition is None
        else self.transonic_transition.as_report()
      ),
      'transonic_transition_audit': (
        None
        if self.transonic_transition_audit is None
        else self.transonic_transition_audit.as_report()
      ),
      'transonic_shock_geometry': (
        None
        if self.transonic_shock_geometry is None
        else self.transonic_shock_geometry.as_report()
      ),
      'transonic_shock_geometry_audit': (
        None
        if self.transonic_shock_geometry_audit is None
        else self.transonic_shock_geometry_audit.as_report()
      ),
      'transonic_shock_interface': (
        None
        if self.transonic_shock_interface is None
        else self.transonic_shock_interface.as_report()
      ),
      'transonic_shock_interface_consumed': (
        self.transonic_shock_interface_consumed
      ),
      'transonic_shock_interface_profile': (
        None
        if self.transonic_shock_interface_profile is None
        else self.transonic_shock_interface_profile.as_report()
      ),
      'transonic_shock_interface_profile_consumed': (
        self.transonic_shock_interface_profile_consumed
      ),
      'transonic_shock_interface_field_placement': (
        None
        if self.transonic_shock_interface_field_placement is None
        else self.transonic_shock_interface_field_placement.as_report()
      ),
      'transonic_shock_interface_field_placement_consumed': (
        self.transonic_shock_interface_field_placement_consumed
      ),
      'physical_field_continuation_profile': (
        None
        if self.physical_field_continuation_profile is None
        else self.physical_field_continuation_profile.as_report()
      ),
      'physical_field_continuation_profile_consumed': (
        self.physical_field_continuation_profile_consumed
      ),
      'physical_field_shock_front_condition_consumed': (
        self.physical_field_shock_front_condition_consumed
      ),
      'continuation_initial_state_seed_consumed': (
        self.continuation_initial_state_seed_consumed
      ),
      'moving_mixed_regime_interface': (
        None
        if self.moving_mixed_regime_interface is None
        else self.moving_mixed_regime_interface.as_report()
      ),
      'moving_mixed_regime_interface_consumed': (
        self.moving_mixed_regime_interface_consumed
      ),
      'two_sided_shock_boundary_consumed': (
        self.two_sided_shock_boundary_consumed
      ),
      'two_sided_companion_field_consumed': (
        self.two_sided_companion_field_consumed
      ),
      'inlet_boundary_states_consumed': self.inlet_boundary_states_consumed,
      'initial_state_source': self.initial_state_source,
      'initial_state_field_bound': self.initial_state_field_bound,
      'physical_field_shock_front_condition': (
        None
        if self.physical_field_shock_front_condition is None
        else self.physical_field_shock_front_condition.as_report()
      ),
      'transonic_frontier_compatibility': (
        None
        if self.transonic_frontier_compatibility is None
        else self.transonic_frontier_compatibility.as_report()
      ),
      'transonic_shock_state_compatibility': (
        None
        if self.transonic_shock_state_compatibility is None
        else self.transonic_shock_state_compatibility.as_report()
      ),
      'control_section_compatibility': (
        None
        if self.control_section_compatibility is None
        else self.control_section_compatibility.as_report()
      ),
      'request': None if self.request is None else self.request.as_report(),
      'chain_termination_decision': self.as_chain_termination_decision().as_report(),
      'message': self.message,
      'claim_status': (
        'research-only-coupled-constant-gamma-euler-free-boundary; '
        'local closure evidence does not authorize canonical or production use'
      ),
    }
  ####
####


def assess_reflected_domain_coupled_euler_subsonic_pressure_budget(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
) -> MocReflectedDomainCoupledEulerSubsonicPressureBudget:
  """Derive a non-gating subsonic pressure reachability diagnostic.

  The outermost control-section sample supplies the retained total pressure.
  For a calorically perfect gas, an isentropic subsonic state can only span
  the static-pressure interval between its stagnation and sonic limits.  The
  diagnostic quantifies how much total-pressure loss would be needed before a
  target below that interval could be reached at the sonic limit.  It does not
  assume that a future two-dimensional solver must obey this one-dimensional
  bound after shocks or mixing add entropy.
  """

  if not isinstance(
    request,
    MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  ):
    raise TypeError(
      'request must be a '
      'MocReflectedDomainCoupledEulerFreeBoundaryRequest'
    )
  ####
  control = request.mixed_regime_request.control_section
  sample = control.samples[-1]
  gamma = float(sample.gamma)
  target_pressure = float(request.mixed_regime_request.ambient_pressure_Pa)
  reference_total_pressure = float(sample.total_pressure_Pa)
  if not isfinite(gamma) or gamma <= 1.0:
    raise ValueError('control-section gamma must be finite and greater than one')
  ####
  if not isfinite(target_pressure) or target_pressure <= 0.0:
    raise ValueError('target ambient pressure must be finite and positive')
  ####
  if not isfinite(reference_total_pressure) or reference_total_pressure <= 0.0:
    raise ValueError('outer control-section total pressure must be finite and positive')
  ####
  sonic_pressure_factor = (1.0 + 0.5 * (gamma - 1.0)) ** (
    gamma / (gamma - 1.0)
  )
  lower_bound = reference_total_pressure / sonic_pressure_factor
  upper_bound = reference_total_pressure
  maximum_compatible_total_pressure = target_pressure * sonic_pressure_factor
  compatibility_ratio = maximum_compatible_total_pressure / reference_total_pressure
  pressure_scale = max(target_pressure, lower_bound, upper_bound, 1.0)
  tolerance = 1.0e-10 * pressure_scale
  if target_pressure < lower_bound - tolerance:
    status = (
      MocReflectedDomainCoupledEulerSubsonicPressureBudgetStatus
      .BELOW_ISENTROPIC_SUBSONIC_BOUNDS
    )
  elif target_pressure > upper_bound + tolerance:
    status = (
      MocReflectedDomainCoupledEulerSubsonicPressureBudgetStatus
      .ABOVE_ISENTROPIC_SUBSONIC_BOUNDS
    )
  else:
    status = (
      MocReflectedDomainCoupledEulerSubsonicPressureBudgetStatus
      .WITHIN_ISENTROPIC_SUBSONIC_BOUNDS
    )
  ####
  return MocReflectedDomainCoupledEulerSubsonicPressureBudget(
    status=status,
    target_static_pressure_Pa=target_pressure,
    reference_total_pressure_Pa=reference_total_pressure,
    subsonic_static_pressure_lower_bound_Pa=lower_bound,
    subsonic_static_pressure_upper_bound_Pa=upper_bound,
    maximum_total_pressure_compatible_with_target_Pa=(
      maximum_compatible_total_pressure
    ),
    total_pressure_compatibility_ratio=compatibility_ratio,
    minimum_additional_total_pressure_loss_fraction=max(
      0.0,
      1.0 - compatibility_ratio,
    ),
    gamma=gamma,
  )
####


def assess_reflected_domain_coupled_euler_pressure_profile_compatibility(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
) -> MocReflectedDomainCoupledEulerPressureProfileCompatibility | None:
  """Derive the per-column budget for an optional pressure profile.

  The pressure profile is a solver-owned downstream handoff.  This diagnostic
  makes its target range explicit without changing the field solve or treating
  the one-dimensional budget as a two-dimensional closure proof.
  """

  if not isinstance(
    request,
    MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  ):
    raise TypeError(
      'request must be a '
      'MocReflectedDomainCoupledEulerFreeBoundaryRequest'
    )
  ####
  profile = request.free_boundary_pressure_profile_Pa
  if profile is None:
    return None
  ####
  targets = tuple(float(value) for value in profile)
  if len(targets) != request.axial_cell_count:
    raise ValueError(
      'free-boundary pressure profile must contain one target per axial cell'
    )
  ####
  if any(not isfinite(value) or value <= 0.0 for value in targets):
    raise ValueError('free-boundary pressure profile targets must be positive')
  ####
  sample = request.mixed_regime_request.control_section.samples[-1]
  gamma = float(sample.gamma)
  reference_total_pressure = float(sample.total_pressure_Pa)
  if not isfinite(gamma) or gamma <= 1.0:
    raise ValueError('control-section gamma must be finite and greater than one')
  ####
  if not isfinite(reference_total_pressure) or reference_total_pressure <= 0.0:
    raise ValueError(
      'outer control-section total pressure must be finite and positive'
    )
  ####
  sonic_pressure_factor = (1.0 + 0.5 * (gamma - 1.0)) ** (
    gamma / (gamma - 1.0)
  )
  lower_bound = reference_total_pressure / sonic_pressure_factor
  upper_bound = reference_total_pressure
  pressure_scale = max(*targets, lower_bound, upper_bound, 1.0)
  tolerance = 1.0e-10 * pressure_scale
  below_bound_count = sum(value < lower_bound - tolerance for value in targets)
  above_bound_count = sum(value > upper_bound + tolerance for value in targets)
  within_bound_count = len(targets) - below_bound_count - above_bound_count
  if below_bound_count and above_bound_count:
    status = (
      MocReflectedDomainCoupledEulerPressureProfileCompatibilityStatus
      .TARGETS_SPAN_BELOW_AND_ABOVE_ISENTROPIC_SUBSONIC_BOUNDS
    )
  elif below_bound_count:
    status = (
      MocReflectedDomainCoupledEulerPressureProfileCompatibilityStatus
      .SOME_TARGETS_BELOW_ISENTROPIC_SUBSONIC_BOUNDS
    )
  elif above_bound_count:
    status = (
      MocReflectedDomainCoupledEulerPressureProfileCompatibilityStatus
      .SOME_TARGETS_ABOVE_ISENTROPIC_SUBSONIC_BOUNDS
    )
  else:
    status = (
      MocReflectedDomainCoupledEulerPressureProfileCompatibilityStatus
      .ALL_TARGETS_WITHIN_ISENTROPIC_SUBSONIC_BOUNDS
    )
  ####
  minimum_compatible_total_pressure = min(targets) * sonic_pressure_factor
  compatibility_ratio = minimum_compatible_total_pressure / reference_total_pressure
  return MocReflectedDomainCoupledEulerPressureProfileCompatibility(
    status=status,
    target_count=len(targets),
    target_pressure_min_Pa=min(targets),
    target_pressure_max_Pa=max(targets),
    reference_total_pressure_Pa=reference_total_pressure,
    subsonic_static_pressure_lower_bound_Pa=lower_bound,
    subsonic_static_pressure_upper_bound_Pa=upper_bound,
    minimum_compatible_total_pressure_Pa=minimum_compatible_total_pressure,
    minimum_total_pressure_compatibility_ratio=compatibility_ratio,
    minimum_additional_total_pressure_loss_fraction=max(
      0.0,
      1.0 - compatibility_ratio,
    ),
    below_bound_count=below_bound_count,
    within_bound_count=within_bound_count,
    above_bound_count=above_bound_count,
    gamma=gamma,
  )
####


def assess_reflected_domain_coupled_euler_transonic_transition(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
) -> MocTransonicTransitionResult:
  """Bind the actual coupled control-section seam to the scalar transition reference.

  The returned normal-shock target is an explicit mechanism diagnostic for a
  target below the subsonic sonic bound.  It does not alter the coupled field,
  add a shock to its mesh, or authorize a mixed-regime closure.
  """

  if not isinstance(
    request,
    MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  ):
    raise TypeError(
      'request must be a '
      'MocReflectedDomainCoupledEulerFreeBoundaryRequest'
    )
  ####
  sample = request.mixed_regime_request.control_section.samples[-1]
  return solve_moc_transonic_transition(
    MocTransonicTransitionRequest(
      upstream_total_pressure_Pa=float(sample.total_pressure_Pa),
      target_downstream_static_pressure_Pa=(
        float(request.mixed_regime_request.ambient_pressure_Pa)
      ),
      gamma=float(sample.gamma),
      gas_constant_J_kgK=request.gas_constant_J_kgK,
      upstream_total_temperature_K=request.reference_total_temperature_K,
    )
  )
####


def assess_reflected_domain_coupled_euler_control_section_compatibility(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  transition: MocTransonicTransitionResult | None = None,
) -> MocReflectedDomainCoupledEulerControlSectionCompatibility:
  """Measure the prescribed control-section/free-boundary inlet pressure seam.

  The comparison is intentionally strict: a target within the subsonic
  pressure budget can still require a characteristic adjustment, while a
  target below the sonic bound additionally requires the scalar transition
  mechanism.  Neither condition places a transition in the two-dimensional
  field or closes the downstream boundary.
  """

  if not isinstance(
    request,
    MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  ):
    raise TypeError(
      'request must be a '
      'MocReflectedDomainCoupledEulerFreeBoundaryRequest'
    )
  ####
  if transition is None:
    transition = assess_reflected_domain_coupled_euler_transonic_transition(
      request
    )
  ####
  if not isinstance(transition, MocTransonicTransitionResult):
    raise TypeError('transition must be a MocTransonicTransitionResult or None')
  ####
  sample = request.mixed_regime_request.control_section.samples[-1]
  target_pressure = float(request.mixed_regime_request.ambient_pressure_Pa)
  control_pressure = float(sample.static_pressure_Pa)
  control_total_pressure = float(sample.total_pressure_Pa)
  control_mach = float(sample.mach)
  for name, value in (
    ('target ambient pressure', target_pressure),
    ('control-section static pressure', control_pressure),
    ('control-section total pressure', control_total_pressure),
    ('control-section Mach number', control_mach),
  ):
    if not isfinite(value) or value <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####
  target_minus_control = target_pressure - control_pressure
  absolute_jump = abs(target_minus_control)
  pressure_scale = max(target_pressure, control_pressure, 1.0)
  jump_fraction = absolute_jump / pressure_scale
  tolerance = 1.0e-10 * pressure_scale
  if absolute_jump <= tolerance:
    status = (
      MocReflectedDomainCoupledEulerControlSectionCompatibilityStatus
      .PRESSURE_MATCHED
    )
  elif target_minus_control < 0.0:
    status = (
      MocReflectedDomainCoupledEulerControlSectionCompatibilityStatus
      .TARGET_BELOW_CONTROL_SECTION
    )
  else:
    status = (
      MocReflectedDomainCoupledEulerControlSectionCompatibilityStatus
      .TARGET_ABOVE_CONTROL_SECTION
    )
  ####
  control_section_is_subsonic = control_mach < 1.0 - 1.0e-10
  transition_requires_supersonic_upstream = bool(
    transition.transition_required
    and control_section_is_subsonic
    and transition.required_upstream_mach is not None
    and transition.required_upstream_mach > 1.0 + 1.0e-10
  )
  return MocReflectedDomainCoupledEulerControlSectionCompatibility(
    status=status,
    target_ambient_pressure_Pa=target_pressure,
    control_section_outer_static_pressure_Pa=control_pressure,
    control_section_outer_total_pressure_Pa=control_total_pressure,
    control_section_outer_mach=control_mach,
    target_minus_control_section_pressure_Pa=target_minus_control,
    absolute_pressure_jump_Pa=absolute_jump,
    absolute_pressure_jump_fraction=jump_fraction,
    control_section_is_subsonic=control_section_is_subsonic,
    scalar_transition_status=transition.status,
    scalar_transition_required=transition.transition_required,
    transition_requires_supersonic_upstream=(
      transition_requires_supersonic_upstream
    ),
  )
####


def _failure(
  status: MocReflectedDomainCoupledEulerFreeBoundaryStatus,
  message: str,
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest | None,
  *,
  subsonic_pressure_budget: (
    MocReflectedDomainCoupledEulerSubsonicPressureBudget | None
  ) = None,
  transonic_transition: MocTransonicTransitionResult | None = None,
  transonic_transition_audit: MocTransonicTransitionAudit | None = None,
  transonic_frontier_compatibility: (
    MocReflectedDomainCoupledEulerTransonicFrontierCompatibility | None
  ) = None,
  transonic_shock_state_compatibility: (
    MocReflectedDomainCoupledEulerTransonicShockStateCompatibility | None
  ) = None,
  control_section_compatibility: (
    MocReflectedDomainCoupledEulerControlSectionCompatibility | None
  ) = None,
) -> MocReflectedDomainCoupledEulerFreeBoundaryResult:
  transonic_shock_geometry = None
  transonic_shock_geometry_audit = None
  transonic_shock_interface = None
  transonic_shock_interface_profile = None
  transonic_shock_interface_field_placement = None
  physical_field_continuation_profile = None
  physical_field_shock_front_condition = None
  moving_mixed_regime_interface = None
  if request is not None and request.transonic_shock_geometry is not None:
    transonic_shock_geometry = solve_moc_transonic_shock_geometry(
      request.transonic_shock_geometry
    )
    transonic_shock_geometry_audit = measure_moc_transonic_shock_geometry(
      transonic_shock_geometry
    )
  ####
  if request is not None and request.transonic_shock_interface is not None:
    transonic_shock_interface = request.transonic_shock_interface
  ####
  if request is not None and request.transonic_shock_interface_profile is not None:
    transonic_shock_interface_profile = request.transonic_shock_interface_profile
  ####
  if request is not None and request.transonic_shock_interface_field_placement is not None:
    transonic_shock_interface_field_placement = (
      request.transonic_shock_interface_field_placement
    )
    transonic_shock_interface_profile = (
      transonic_shock_interface_field_placement.profile
    )
  ####
  if request is not None and request.physical_field_continuation_profile is not None:
    physical_field_continuation_profile = (
      request.physical_field_continuation_profile
    )
  ####
  if request is not None and request.physical_field_shock_front_condition is not None:
    physical_field_shock_front_condition = (
      request.physical_field_shock_front_condition
    )
  ####
  if request is not None and request.moving_mixed_regime_interface is not None:
    moving_mixed_regime_interface = request.moving_mixed_regime_interface
  ####
  return MocReflectedDomainCoupledEulerFreeBoundaryResult(
    status=status,
    request=request,
    message=message,
    subsonic_pressure_budget=subsonic_pressure_budget,
    free_boundary_pressure_profile_compatibility=(
      None
      if request is None
      else assess_reflected_domain_coupled_euler_pressure_profile_compatibility(
        request
      )
    ),
    transonic_transition=transonic_transition,
    transonic_transition_audit=transonic_transition_audit,
    transonic_frontier_compatibility=transonic_frontier_compatibility,
    transonic_shock_state_compatibility=transonic_shock_state_compatibility,
    control_section_compatibility=control_section_compatibility,
    transonic_shock_geometry=transonic_shock_geometry,
    transonic_shock_geometry_audit=transonic_shock_geometry_audit,
    transonic_shock_interface=transonic_shock_interface,
    transonic_shock_interface_profile=transonic_shock_interface_profile,
    transonic_shock_interface_field_placement=(
      transonic_shock_interface_field_placement
    ),
    physical_field_continuation_profile=physical_field_continuation_profile,
    physical_field_shock_front_condition=physical_field_shock_front_condition,
    moving_mixed_regime_interface=moving_mixed_regime_interface,
  )
####


def solve_reflected_domain_coupled_euler_free_boundary_from_mixed_regime_request(
  mixed_regime_request: MocReflectedDomainMixedRegimeBoundaryRequest,
  *,
  reference_total_temperature_K: float,
  gas_constant_J_kgK: float = 287.05,
  axial_cell_count: int = 12,
  transverse_cell_count: int = 6,
  cfl_number: float = 0.85,
  max_pseudo_iterations: int = 1200,
  max_shape_iterations: int = 18,
  euler_residual_tolerance: float = 5.0e-4,
  free_boundary_pressure_tolerance_fraction: float = 0.10,
  free_boundary_normal_velocity_tolerance_fraction: float = 0.05,
  centerline_normal_velocity_tolerance_fraction: float = 0.05,
  shape_convergence_tolerance: float = 1.0e-3,
  shape_relaxation: float = 0.35,
  pressure_shape_relaxation: float = 0.20,
  free_boundary_update_mode: MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode = (
    MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode.PRESSURE_SLOPE_RESEARCH
  ),
  downstream_length_m: float | None = None,
  source: str = COUPLED_EULER_FREE_BOUNDARY_MODEL,
  outlet_static_pressure_Pa: float | None = None,
  outlet_boundary_mode: MocReflectedDomainCoupledEulerOutletBoundaryMode = (
    MocReflectedDomainCoupledEulerOutletBoundaryMode.PRESSURE_GHOST_RUSANOV
  ),
  inlet_boundary_mode: MocReflectedDomainCoupledEulerInletBoundaryMode = (
    MocReflectedDomainCoupledEulerInletBoundaryMode.FULL_STATE_RUSANOV
  ),
  transonic_shock_geometry: MocTransonicShockGeometryRequest | None = None,
  transonic_shock_interface: MocTransonicShockInterfaceResult | None = None,
  transonic_shock_interface_profile: MocTransonicShockInterfaceProfile | None = None,
  transonic_shock_interface_field_placement: (
    MocTransonicShockInterfaceFieldPlacementResult | None
  ) = None,
  physical_field_continuation_profile: (
    MocPhysicalFieldContinuationProfileResult | None
  ) = None,
  physical_field_shock_front_condition: (
    MocPhysicalFieldShockFrontConditionResult | None
  ) = None,
  moving_mixed_regime_interface: MocMovingMixedRegimeInterfaceResult | None = None,
  source_expansion_fan_inlet_result: Any | None = None,
  require_conservative_moving_interface_flux_closure: bool = False,
  entropy_closure_profile: Any | None = None,
  free_boundary_pressure_profile_Pa: tuple[float, ...] | None = None,
  free_boundary_pressure_profile_x_stations_m: tuple[float, ...] | None = None,
  free_boundary_pressure_profile_source: str | None = None,
  free_boundary_geometry_profile_y_m: tuple[float, ...] | None = None,
  free_boundary_geometry_profile_x_stations_m: tuple[float, ...] | None = None,
  free_boundary_geometry_profile_source: str | None = None,
  free_boundary_geometry_profile_lower_ordinate_m: float | None = None,
  free_boundary_conservative_state_profile: (
    tuple[tuple[float, float, float, float], ...] | None
  ) = None,
  free_boundary_conservative_state_profile_x_stations_m: (
    tuple[float, ...] | None
  ) = None,
  free_boundary_conservative_state_profile_source: str | None = None,
  upstream_state_equation: (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult | None
  ) = None,
  free_boundary_conservative_flux_profile: (
    tuple[MocReflectedDomainCoupledEulerFreeBoundaryFluxTarget, ...] | None
  ) = None,
  free_boundary_conservative_flux_profile_source: str | None = None,
) -> MocReflectedDomainCoupledEulerFreeBoundaryResult:
  """Run the coupled research field from one bound mixed-regime reference.

  This is an orchestration seam for the actual global-to-downstream lineage:
  the caller supplies the already audited mixed-regime request, the builder
  retains its closure fingerprint, and the field solver receives the exact
  resulting request.  Invalid request construction is returned as a typed
  solver result; no fallback control section or lower-fidelity model is used.
  """

  try:
    request = build_reflected_domain_coupled_euler_free_boundary_request(
      mixed_regime_request,
      reference_total_temperature_K=reference_total_temperature_K,
      gas_constant_J_kgK=gas_constant_J_kgK,
      axial_cell_count=axial_cell_count,
      transverse_cell_count=transverse_cell_count,
      cfl_number=cfl_number,
      max_pseudo_iterations=max_pseudo_iterations,
      max_shape_iterations=max_shape_iterations,
      euler_residual_tolerance=euler_residual_tolerance,
      free_boundary_pressure_tolerance_fraction=(
        free_boundary_pressure_tolerance_fraction
      ),
      free_boundary_normal_velocity_tolerance_fraction=(
        free_boundary_normal_velocity_tolerance_fraction
      ),
      centerline_normal_velocity_tolerance_fraction=(
        centerline_normal_velocity_tolerance_fraction
      ),
      shape_convergence_tolerance=shape_convergence_tolerance,
      shape_relaxation=shape_relaxation,
      pressure_shape_relaxation=pressure_shape_relaxation,
      free_boundary_update_mode=free_boundary_update_mode,
      downstream_length_m=downstream_length_m,
      source=source,
      outlet_static_pressure_Pa=outlet_static_pressure_Pa,
      outlet_boundary_mode=outlet_boundary_mode,
      inlet_boundary_mode=inlet_boundary_mode,
      transonic_shock_geometry=transonic_shock_geometry,
      transonic_shock_interface=transonic_shock_interface,
      transonic_shock_interface_profile=transonic_shock_interface_profile,
      transonic_shock_interface_field_placement=(
        transonic_shock_interface_field_placement
      ),
      physical_field_continuation_profile=physical_field_continuation_profile,
      physical_field_shock_front_condition=physical_field_shock_front_condition,
      moving_mixed_regime_interface=moving_mixed_regime_interface,
      source_expansion_fan_inlet_result=source_expansion_fan_inlet_result,
      require_conservative_moving_interface_flux_closure=(
        require_conservative_moving_interface_flux_closure
      ),
      entropy_closure_profile=entropy_closure_profile,
      free_boundary_pressure_profile_Pa=free_boundary_pressure_profile_Pa,
      free_boundary_pressure_profile_x_stations_m=(
        free_boundary_pressure_profile_x_stations_m
      ),
      free_boundary_pressure_profile_source=free_boundary_pressure_profile_source,
      free_boundary_geometry_profile_y_m=free_boundary_geometry_profile_y_m,
      free_boundary_geometry_profile_x_stations_m=(
        free_boundary_geometry_profile_x_stations_m
      ),
      free_boundary_geometry_profile_source=free_boundary_geometry_profile_source,
      free_boundary_geometry_profile_lower_ordinate_m=(
        free_boundary_geometry_profile_lower_ordinate_m
      ),
      free_boundary_conservative_state_profile=(
        free_boundary_conservative_state_profile
      ),
      free_boundary_conservative_state_profile_x_stations_m=(
        free_boundary_conservative_state_profile_x_stations_m
      ),
      free_boundary_conservative_state_profile_source=(
        free_boundary_conservative_state_profile_source
      ),
      upstream_state_equation=upstream_state_equation,
      free_boundary_conservative_flux_profile=(
        free_boundary_conservative_flux_profile
      ),
      free_boundary_conservative_flux_profile_source=(
        free_boundary_conservative_flux_profile_source
      ),
    )
  except (TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainCoupledEulerFreeBoundaryStatus.INVALID_INPUT,
      f'coupled Euler request construction failed: {error}',
      None,
    )
  ####
  return solve_reflected_domain_coupled_euler_free_boundary(request)
####


def _validate_control_request(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
) -> tuple[float, float, float, float]:
  mixed = request.mixed_regime_request
  control = mixed.control_section
  if not mixed.closure.converged or not mixed.closure.physical_closure_verified:
    raise RuntimeError(
      'mixed-regime request requires a locally physically verified upstream '
      'global Euler closure'
    )
  ####
  if abs(control.normal_angle_rad) > 1.0e-10:
    raise ValueError(
      'coupled Euler research solve currently requires an axis-aligned '
      'vertical control section'
    )
  ####
  points = control.points_m
  x_values = tuple(point[0] for point in points)
  y_values = tuple(point[1] for point in points)
  if max(x_values) - min(x_values) > 1.0e-10:
    raise ValueError('control section must be vertical for the coupled solver')
  ####
  if any(second <= first for first, second in zip(y_values, y_values[1:])):
    raise ValueError('control section ordinates must be strictly increasing')
  ####
  inlet_height = y_values[-1] - y_values[0]
  if inlet_height <= 0.0:
    raise ValueError('control section height must be positive')
  ####
  gammas = tuple(float(sample.gamma) for sample in control.samples)
  if max(gammas) - min(gammas) > 1.0e-10:
    raise ArithmeticError('control section has nonuniform gamma')
  ####
  gamma = gammas[0]
  if gamma <= 1.0 or not isfinite(gamma):
    raise ValueError('control section gamma must be finite and greater than one')
  ####
  if (
    request.inlet_boundary_mode
    is MocReflectedDomainCoupledEulerInletBoundaryMode.SUBSONIC_CHARACTERISTIC
    and any(float(sample.mach) >= 1.0 for sample in control.samples)
  ):
    raise ValueError(
      'subsonic characteristic inlet requires every control-section sample '
      'to have Mach number below one'
    )
  ####
  return x_values[0], y_values[0], inlet_height, gamma
####


def _free_boundary_target_slope(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  *,
  flow_slope: float,
  pressure_error: float,
) -> float:
  """Return the selected research-law prediction for the boundary tangent."""

  if request.free_boundary_update_mode is (
    MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode.KINEMATIC_STREAMLINE
  ):
    # The solver-owned path is a kinematic streamline tangent.  Pressure is
    # still consumed by the boundary flux, but it cannot alter geometry here.
    return float(np.clip(flow_slope, -0.75, 0.75))
  ####
  return float(
    np.clip(
      flow_slope
      + request.pressure_shape_relaxation * pressure_error,
      -0.75,
      0.75,
    )
  )
####


def _primitive_from_conservative(
  state: np.ndarray,
  gamma: float,
  gas_constant: float,
) -> tuple[float, float, float, float, float, float]:
  rho = float(state[0])
  if not isfinite(rho) or rho <= 0.0:
    raise FloatingPointError('conservative density is not positive')
  ####
  u = float(state[1]) / rho
  v = float(state[2]) / rho
  energy = float(state[3])
  kinetic = 0.5 * rho * (u * u + v * v)
  pressure = (gamma - 1.0) * (energy - kinetic)
  if not isfinite(pressure) or pressure <= 0.0:
    raise FloatingPointError('conservative pressure is not positive')
  ####
  temperature = pressure / (rho * gas_constant)
  if not isfinite(temperature) or temperature <= 0.0:
    raise FloatingPointError('conservative temperature is not positive')
  ####
  sound_speed = sqrt(gamma * pressure / rho)
  return rho, u, v, pressure, temperature, sound_speed
####


def _conservative_from_primitive(
  density: float,
  velocity_u: float,
  velocity_v: float,
  pressure: float,
  gamma: float,
) -> np.ndarray:
  return np.array(
    (
      density,
      density * velocity_u,
      density * velocity_v,
      pressure / (gamma - 1.0)
      + 0.5 * density * (velocity_u * velocity_u + velocity_v * velocity_v),
    ),
    dtype=float,
  )
####


def _state_from_sample(
  total_pressure: float,
  mach: float,
  flow_angle: float,
  gamma: float,
  total_temperature: float,
  gas_constant: float,
) -> np.ndarray:
  pressure_factor = 1.0 + 0.5 * (gamma - 1.0) * mach * mach
  static_pressure = total_pressure / pressure_factor ** (
    gamma / (gamma - 1.0)
  )
  static_temperature = total_temperature / pressure_factor
  density = static_pressure / (gas_constant * static_temperature)
  sound_speed = sqrt(gamma * gas_constant * static_temperature)
  speed = mach * sound_speed
  state = _conservative_from_primitive(
    density,
    speed * np.cos(flow_angle),
    speed * np.sin(flow_angle),
    static_pressure,
    gamma,
  )
  _primitive_from_conservative(state, gamma, gas_constant)
  return state
####


def _interpolate_inlet_state(
  ordinate: float,
  control_points: tuple[tuple[float, float], ...],
  control_samples: tuple[Any, ...],
  gamma: float,
  total_temperature: float,
  gas_constant: float,
) -> np.ndarray:
  ordinates = np.array([point[1] for point in control_points], dtype=float)
  clamped = float(np.clip(ordinate, ordinates[0], ordinates[-1]))
  total_pressure = float(
    np.interp(
      clamped,
      ordinates,
      [sample.total_pressure_Pa for sample in control_samples],
    )
  )
  mach = float(
    np.interp(clamped, ordinates, [sample.mach for sample in control_samples])
  )
  angle = float(
    np.interp(
      clamped,
      ordinates,
      [sample.flow_angle_rad for sample in control_samples],
    )
  )
  return _state_from_sample(
    total_pressure,
    mach,
    angle,
    gamma,
    total_temperature,
    gas_constant,
  )
####


def _subsonic_characteristic_inlet_state(
  interior_state: np.ndarray,
  reference_state: np.ndarray,
  gamma: float,
  gas_constant: float,
  *,
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest | None = None,
  attempted_field_states: np.ndarray | None = None,
  inlet_face_index: int | None = None,
  inlet_face_midpoint_m: tuple[float, float] | None = None,
) -> np.ndarray:
  """Release the outgoing acoustic characteristic at a subsonic inlet.

  The control-section state supplies total pressure, total temperature, and
  flow direction.  The interior state supplies the outgoing ``u-a`` Riemann
  invariant.  Solving the resulting one-dimensional Mach equation avoids
  prescribing all primitive variables at a subsonic inlet while the outer
  boundary is pressure-coupled.
  """

  _rho, interior_u, _interior_v, _pressure, _temperature, interior_sound = (
    _primitive_from_conservative(interior_state, gamma, gas_constant)
  )
  _reference_rho, reference_u, reference_v, reference_pressure, reference_temperature, reference_sound = (
    _primitive_from_conservative(reference_state, gamma, gas_constant)
  )
  reference_speed = sqrt(reference_u * reference_u + reference_v * reference_v)
  if reference_speed <= 1.0e-12:
    raise RuntimeError(
      'subsonic characteristic inlet requires a positive reference speed'
    )
  ####
  reference_mach = reference_speed / reference_sound
  if reference_mach >= 1.0:
    raise RuntimeError(
      'subsonic characteristic inlet requires a subsonic reference state'
    )
  ####
  pressure_factor = 1.0 + 0.5 * (gamma - 1.0) * reference_mach * reference_mach
  total_temperature = reference_temperature * pressure_factor
  total_pressure = reference_pressure * pressure_factor ** (
    gamma / (gamma - 1.0)
  )
  direction_u = reference_u / reference_speed
  direction_v = reference_v / reference_speed
  outgoing_invariant = interior_u - 2.0 * interior_sound / (gamma - 1.0)
  beta = 0.5 * (gamma - 1.0)

  def state_and_residual(mach: float) -> tuple[np.ndarray, float]:
    factor = 1.0 + beta * mach * mach
    temperature = total_temperature / factor
    sound_speed = sqrt(gamma * gas_constant * temperature)
    speed = mach * sound_speed
    velocity_u = speed * direction_u
    velocity_v = speed * direction_v
    pressure = total_pressure / factor ** (gamma / (gamma - 1.0))
    density = pressure / (gas_constant * temperature)
    state = _conservative_from_primitive(
      density,
      velocity_u,
      velocity_v,
      pressure,
      gamma,
    )
    return state, velocity_u - 2.0 * sound_speed / (gamma - 1.0) - outgoing_invariant
  ####

  lower_mach = 1.0e-8
  upper_mach = 1.0 - 1.0e-8
  lower_state, lower_residual = state_and_residual(lower_mach)
  upper_state, upper_residual = state_and_residual(upper_mach)
  if abs(lower_residual) <= 1.0e-10:
    return lower_state
  ####
  if abs(upper_residual) <= 1.0e-10:
    return upper_state
  ####
  if lower_residual * upper_residual > 0.0:
    admissible_invariant_endpoints = (
      outgoing_invariant + lower_residual,
      outgoing_invariant + upper_residual,
    )
    admissible_invariant_min = min(admissible_invariant_endpoints)
    admissible_invariant_max = max(admissible_invariant_endpoints)
    invariant_gap = max(
      admissible_invariant_min - outgoing_invariant,
      outgoing_invariant - admissible_invariant_max,
      0.0,
    )
    message = (
      'subsonic characteristic inlet has no admissible Mach root for the '
      'outgoing acoustic invariant; '
      f'outgoing_invariant_m_s={outgoing_invariant:.12g}; '
      'admissible_outgoing_invariant_range_m_s='
      f'[{admissible_invariant_min:.12g}, '
      f'{admissible_invariant_max:.12g}]; '
      f'invariant_gap_m_s={invariant_gap:.12g}'
    )
    if (
      request is None
      or attempted_field_states is None
      or inlet_face_index is None
      or inlet_face_midpoint_m is None
    ):
      raise RuntimeError(message)
    ####
    field_snapshot = tuple(
      tuple(tuple(float(value) for value in state) for state in row)
      for row in np.asarray(attempted_field_states, dtype=float)
    )
    interior_snapshot = tuple(float(value) for value in interior_state)
    compatibility = MocReflectedDomainCoupledEulerInletCharacteristicCompatibility(
      status=(
        MocReflectedDomainCoupledEulerInletCharacteristicCompatibilityStatus
        .NO_ADMISSIBLE_MACH_ROOT
      ),
      request_fingerprint=_inlet_request_fingerprint(request),
      source_closure_fingerprint=request.source_closure_fingerprint,
      field_state_fingerprint=_inlet_field_state_fingerprint(
        attempted_field_states
      ),
      attempted_field_states_by_cell=field_snapshot,
      inlet_face_index=inlet_face_index,
      inlet_face_midpoint_m=inlet_face_midpoint_m,
      interior_conservative_state=interior_snapshot,
      reference_conservative_state=tuple(
        float(value) for value in reference_state
      ),
      gamma=gamma,
      gas_constant_J_kgK=gas_constant,
      outgoing_invariant_m_s=outgoing_invariant,
      admissible_outgoing_invariant_min_m_s=admissible_invariant_min,
      admissible_outgoing_invariant_max_m_s=admissible_invariant_max,
      signed_invariant_gap_m_s=(
        outgoing_invariant
        - (
          admissible_invariant_max
          if outgoing_invariant > admissible_invariant_max
          else admissible_invariant_min
        )
      ),
    )
    raise _SubsonicCharacteristicInletFailure(compatibility, message)
  ####
  for _iteration in range(80):
    middle_mach = 0.5 * (lower_mach + upper_mach)
    middle_state, middle_residual = state_and_residual(middle_mach)
    if abs(middle_residual) <= 1.0e-10:
      return middle_state
    ####
    if lower_residual * middle_residual <= 0.0:
      upper_mach = middle_mach
      upper_residual = middle_residual
    else:
      lower_mach = middle_mach
      lower_residual = middle_residual
    ####
  ####
  return state_and_residual(0.5 * (lower_mach + upper_mach))[0]
####


def _build_mesh(
  x_stations: np.ndarray,
  free_boundary_heights: np.ndarray,
  lower_ordinate: float,
  transverse_cell_count: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
  eta = np.linspace(0.0, 1.0, transverse_cell_count + 1)
  points = np.empty(
    (len(x_stations), transverse_cell_count + 1, 2),
    dtype=float,
  )
  points[:, :, 0] = x_stations[:, None]
  points[:, :, 1] = lower_ordinate + free_boundary_heights[:, None] * eta[None, :]
  corners = np.empty(
    (len(x_stations) - 1, transverse_cell_count, 4, 2),
    dtype=float,
  )
  for i in range(len(x_stations) - 1):
    for j in range(transverse_cell_count):
      corners[i, j] = (
        points[i, j],
        points[i + 1, j],
        points[i + 1, j + 1],
        points[i, j + 1],
      )
    ####
  ####
  areas = np.empty((len(x_stations) - 1, transverse_cell_count), dtype=float)
  centers = np.empty_like(areas[..., None].repeat(2, axis=-1))
  for i in range(len(x_stations) - 1):
    for j in range(transverse_cell_count):
      cell = corners[i, j]
      areas[i, j] = 0.5 * abs(
        sum(
          cell[k, 0] * cell[(k + 1) % 4, 1]
          - cell[(k + 1) % 4, 0] * cell[k, 1]
          for k in range(4)
        )
      )
      centers[i, j] = np.mean(cell, axis=0)
      if not isfinite(float(areas[i, j])) or areas[i, j] <= 0.0:
        raise ValueError('coupled Euler mesh contains a nonpositive cell area')
      ####
    ####
  ####
  return points, corners, areas, centers
####


def _face_geometry(
  first: np.ndarray,
  second: np.ndarray,
) -> tuple[float, float, float]:
  delta = second - first
  length = float(np.hypot(delta[0], delta[1]))
  if not isfinite(length) or length <= 0.0:
    raise ValueError('coupled Euler mesh contains a zero-length face')
  ####
  return float(delta[1] / length), float(-delta[0] / length), length
####


def _euler_flux(
  state: np.ndarray,
  normal_x: float,
  normal_y: float,
  gamma: float,
  gas_constant: float,
) -> tuple[np.ndarray, float]:
  rho, u, v, pressure, _temperature, sound_speed = _primitive_from_conservative(
    state,
    gamma,
    gas_constant,
  )
  normal_velocity = u * normal_x + v * normal_y
  flux = np.array(
    (
      rho * normal_velocity,
      rho * u * normal_velocity + pressure * normal_x,
      rho * v * normal_velocity + pressure * normal_y,
      (state[3] + pressure) * normal_velocity,
    ),
    dtype=float,
  )
  return flux, abs(normal_velocity) + sound_speed
####


def _rusanov_flux(
  left: np.ndarray,
  right: np.ndarray,
  normal_x: float,
  normal_y: float,
  face_length: float,
  gamma: float,
  gas_constant: float,
) -> tuple[np.ndarray, float]:
  left_flux, left_wave = _euler_flux(
    left,
    normal_x,
    normal_y,
    gamma,
    gas_constant,
  )
  right_flux, right_wave = _euler_flux(
    right,
    normal_x,
    normal_y,
    gamma,
    gas_constant,
  )
  wave = max(left_wave, right_wave)
  return (
    0.5 * (left_flux + right_flux)
    - 0.5 * wave * (right - left)
  ) * face_length, wave
####


def _euler_entropy_variables(
  state: np.ndarray,
  normal_x: float,
  normal_y: float,
  gamma: float,
  gas_constant: float,
) -> tuple[np.ndarray, float]:
  """Return ideal-gas mathematical entropy variables and normal potential.

  The entropy is the negative physical entropy,
  ``eta = -rho * log(p / rho**gamma) / (gamma - 1)``.  The additive
  entropy constant is immaterial because only jumps in the entropy variables
  are used.  For this normalization the normal entropy potential is
  ``psi_n = rho * u_n``.
  """

  density, velocity_u, velocity_v, pressure, _temperature, _sound_speed = (
    _primitive_from_conservative(state, gamma, gas_constant)
  )
  specific_entropy = log(pressure) - gamma * log(density)
  beta = density / (2.0 * pressure)
  variables = np.array(
    (
      (gamma - specific_entropy) / (gamma - 1.0)
      - beta * (velocity_u * velocity_u + velocity_v * velocity_v),
      2.0 * beta * velocity_u,
      2.0 * beta * velocity_v,
      -2.0 * beta,
    ),
    dtype=float,
  )
  potential = density * (velocity_u * normal_x + velocity_v * normal_y)
  if not np.all(np.isfinite(variables)) or not isfinite(potential):
    raise FloatingPointError(
      'Euler entropy variables or entropy potential are non-finite'
    )
  ####
  return variables, float(potential)
####


def _entropy_compatible_rusanov_flux(
  left: np.ndarray,
  right: np.ndarray,
  normal_x: float,
  normal_y: float,
  face_length: float,
  gamma: float,
  gas_constant: float,
) -> tuple[np.ndarray, float]:
  """Return a live Rusanov flux satisfying the local Euler entropy bound.

  The state trace is re-evaluated on every pseudo-time residual call.  The
  usual arithmetic central flux is given at least the physical maximum wave
  speed and is increased only when the Tadmor entropy inequality requires
  more Lax-Friedrichs dissipation.  This is an interface law for the
  downstream research field; it is not a proof of the surrounding moving
  free-boundary or upstream global closure.
  """

  left_flux, left_wave = _euler_flux(
    left,
    normal_x,
    normal_y,
    gamma,
    gas_constant,
  )
  right_flux, right_wave = _euler_flux(
    right,
    normal_x,
    normal_y,
    gamma,
    gas_constant,
  )
  left_variables, left_potential = _euler_entropy_variables(
    left,
    normal_x,
    normal_y,
    gamma,
    gas_constant,
  )
  right_variables, right_potential = _euler_entropy_variables(
    right,
    normal_x,
    normal_y,
    gamma,
    gas_constant,
  )
  state_jump = right - left
  variable_jump = right_variables - left_variables
  central_flux = 0.5 * (left_flux + right_flux)
  entropy_potential_jump = right_potential - left_potential
  central_entropy_defect = float(
    np.dot(variable_jump, central_flux) - entropy_potential_jump
  )
  convexity_measure = float(np.dot(variable_jump, state_jump))
  if not isfinite(central_entropy_defect) or not isfinite(convexity_measure):
    raise FloatingPointError(
      'Euler entropy compatibility measure is non-finite'
    )
  ####
  def entropy_roundoff_tolerance(flux: np.ndarray) -> float:
    """Bound cancellation error in the entropy-potential difference."""

    dot_scale = float(
      np.dot(np.abs(left_variables) + np.abs(right_variables), np.abs(flux))
    )
    operation_scale = max(
      abs(left_potential) + abs(right_potential) + dot_scale,
      1.0,
    )
    relative_scale = max(
      abs(float(np.dot(variable_jump, flux))),
      abs(entropy_potential_jump),
      1.0,
    )
    return max(
      1.0e-12 * relative_scale,
      32.0 * np.finfo(float).eps * operation_scale,
    )
  ####
  # The potential jump subtracts two values that can be hundreds in
  # magnitude, while the entropy-variable dot product combines terms many
  # orders larger than their result.  Scale the roundoff allowance from those
  # actual operations; a fixed absolute cutoff can turn a few ulps into an
  # enormous Lax-Friedrichs speed when state-space convexity is near zero.
  central_entropy_tolerance = entropy_roundoff_tolerance(central_flux)
  wave = max(left_wave, right_wave)
  if central_entropy_defect > central_entropy_tolerance:
    if convexity_measure <= 0.0:
      raise FloatingPointError(
        'Euler entropy compatibility has non-positive state-space convexity'
      )
    ####
    wave = max(
      wave,
      2.0 * central_entropy_defect / convexity_measure,
    )
  ####
  flux_density = central_flux - 0.5 * wave * state_jump
  entropy_defect = float(
    np.dot(variable_jump, flux_density) - entropy_potential_jump
  )
  entropy_tolerance = entropy_roundoff_tolerance(flux_density)
  if entropy_defect > entropy_tolerance:
    if convexity_measure <= 0.0:
      raise FloatingPointError(
        'Euler entropy-compatible flux cannot enforce its local inequality'
      )
    ####
    wave = max(
      wave,
      (2.0 * central_entropy_defect / convexity_measure) * (1.0 + 1.0e-12),
    )
    flux_density = central_flux - 0.5 * wave * state_jump
    entropy_defect = float(
      np.dot(variable_jump, flux_density) - entropy_potential_jump
    )
    entropy_tolerance = entropy_roundoff_tolerance(flux_density)
    if entropy_defect > entropy_tolerance:
      raise FloatingPointError(
        'Euler entropy-compatible Rusanov flux retained a positive '
        'discrete entropy defect'
      )
    ####
  ####
  return flux_density * face_length, wave
####


def _wall_flux(
  state: np.ndarray,
  normal_x: float,
  normal_y: float,
  face_length: float,
  gamma: float,
  gas_constant: float,
) -> tuple[np.ndarray, float]:
  _rho, _u, _v, pressure, _temperature, sound_speed = _primitive_from_conservative(
    state,
    gamma,
    gas_constant,
  )
  return (
    np.array((0.0, pressure * normal_x, pressure * normal_y, 0.0))
    * face_length,
    sound_speed,
  )
####


def _reflected_centerline_state(
  state: np.ndarray,
  normal_x: float,
  normal_y: float,
  gamma: float,
  gas_constant: float,
) -> np.ndarray:
  """Return a mirror state with the normal velocity reversed.

  Density, pressure, and total energy are retained while the velocity
  component normal to the symmetry boundary is reflected.  A Rusanov flux
  against this state has zero centered mass/energy transfer at exact
  symmetry and supplies a bounded numerical response to a nonzero interior
  normal velocity.  This is an explicit research boundary treatment; it is
  not a proof of the continuous centerline characteristic closure.
  """

  density, velocity_u, velocity_v, pressure, _temperature, _sound_speed = (
    _primitive_from_conservative(state, gamma, gas_constant)
  )
  normal_velocity = velocity_u * normal_x + velocity_v * normal_y
  reflected_u = velocity_u - 2.0 * normal_velocity * normal_x
  reflected_v = velocity_v - 2.0 * normal_velocity * normal_y
  return _conservative_from_primitive(
    density,
    reflected_u,
    reflected_v,
    pressure,
    gamma,
  )
####


def _characteristic_centerline_state(
  state: np.ndarray,
  normal_x: float,
  normal_y: float,
  gamma: float,
  gas_constant: float,
) -> np.ndarray:
  """Return a one-sided characteristic symmetry ghost state.

  The outward normal points from the first cell toward the exterior.  The
  outgoing acoustic invariant ``u_n + 2c/(gamma - 1)`` and specific entropy
  are taken from the interior state, while the boundary normal velocity is
  set to zero and the tangential velocity is retained.  This is a physically
  motivated research closure for the numerical centerline face; it is not a
  promotion claim for the moving free-boundary solve.
  """

  density, velocity_u, velocity_v, pressure, _temperature, sound_speed = (
    _primitive_from_conservative(state, gamma, gas_constant)
  )
  normal_velocity = velocity_u * normal_x + velocity_v * normal_y
  entropy_proxy = pressure / density ** gamma
  boundary_sound_speed = sound_speed + 0.5 * (gamma - 1.0) * normal_velocity
  if not isfinite(entropy_proxy) or entropy_proxy <= 0.0:
    raise ValueError(
      'characteristic centerline state requires positive interior entropy'
    )
  ####
  if not isfinite(boundary_sound_speed) or boundary_sound_speed <= 0.0:
    raise ValueError(
      'characteristic centerline state has no positive boundary sound speed'
    )
  ####
  boundary_density = (
    boundary_sound_speed * boundary_sound_speed / (gamma * entropy_proxy)
  ) ** (1.0 / (gamma - 1.0))
  boundary_pressure = entropy_proxy * boundary_density ** gamma
  if (
    not isfinite(boundary_density)
    or boundary_density <= 0.0
    or not isfinite(boundary_pressure)
    or boundary_pressure <= 0.0
  ):
    raise ValueError(
      'characteristic centerline state is not thermodynamically admissible'
    )
  ####
  tangential_u = velocity_u - normal_velocity * normal_x
  tangential_v = velocity_v - normal_velocity * normal_y
  return _conservative_from_primitive(
    boundary_density,
    tangential_u,
    tangential_v,
    boundary_pressure,
    gamma,
  )
####


def _specified_pressure_wall_flux(
  state: np.ndarray,
  boundary_pressure: float,
  normal_x: float,
  normal_y: float,
  face_length: float,
  gamma: float,
  gas_constant: float,
) -> tuple[np.ndarray, float]:
  """Return an inviscid pressure-boundary flux with no mass crossing.

  The outer plume boundary is a material streamline with a prescribed ambient
  pressure.  A Rusanov ghost state carries a numerical mass and energy flux
  whenever the interior normal velocity is nonzero, which makes the boundary
  condition inconsistent with the free-boundary tangency constraint.  The
  pressure-boundary flux is the integral of the inviscid wall flux using the
  prescribed pressure: mass and energy flux are zero, while the pressure
  impulse acts on the boundary.  The interior sound speed remains the local
  pseudo-time wave-speed estimate.
  """

  _rho, _u, _v, _pressure, _temperature, sound_speed = (
    _primitive_from_conservative(state, gamma, gas_constant)
  )
  if not isfinite(boundary_pressure) or boundary_pressure <= 0.0:
    raise ValueError('specified pressure boundary must be finite and positive')
  ####
  return (
    np.array((0.0, boundary_pressure * normal_x, boundary_pressure * normal_y, 0.0))
    * face_length,
    sound_speed,
  )
####


def _total_pressure_from_state(
  state: np.ndarray,
  gamma: float,
  gas_constant: float,
) -> float:
  """Return the calorically-perfect-gas total pressure of one state."""

  _rho, u, v, pressure, _temperature, sound_speed = _primitive_from_conservative(
    state,
    gamma,
    gas_constant,
  )
  mach = sqrt(u * u + v * v) / sound_speed
  return float(
    pressure
    * (1.0 + 0.5 * (gamma - 1.0) * mach * mach)
    ** (gamma / (gamma - 1.0))
  )
####


def _entropy_closure_relaxation_state(
  state: np.ndarray,
  target_total_pressure: float,
  gamma: float,
  gas_constant: float,
) -> np.ndarray:
  """Return the explicit fixed-velocity/fixed-temperature loss target.

  The target is a declared research relaxation law: it preserves the current
  velocity and static temperature while lowering density and pressure until
  the requested total pressure is reached.  It is intentionally not claimed
  as a physical mixing closure until the independent Euler and provider gates
  accept it.
  """

  density, velocity_u, velocity_v, pressure, temperature, sound_speed = (
    _primitive_from_conservative(state, gamma, gas_constant)
  )
  speed = sqrt(velocity_u * velocity_u + velocity_v * velocity_v)
  mach = speed / sound_speed
  pressure_ratio = (
    1.0 + 0.5 * (gamma - 1.0) * mach * mach
  ) ** (gamma / (gamma - 1.0))
  current_total_pressure = pressure * pressure_ratio
  if target_total_pressure >= current_total_pressure:
    return state.copy()
  ####
  target_static_pressure = target_total_pressure / pressure_ratio
  target_density = target_static_pressure / (gas_constant * temperature)
  if not isfinite(target_density) or target_density <= 0.0:
    raise FloatingPointError(
      'entropy closure relaxation produced a non-positive target density'
    )
  ####
  # ``density`` is intentionally read above so the source law cannot silently
  # operate on a state that was not thermodynamically reconstructed.
  _ = density
  return _conservative_from_primitive(
    target_density,
    velocity_u,
    velocity_v,
    target_static_pressure,
    gamma,
  )
####


def _entropy_closure_source_state(
  state: np.ndarray,
  profile: Any,
  station_index: int,
  ambient_pressure: float,
  gamma: float,
  gas_constant: float,
  ambient_entrainment_fields: tuple[
    tuple[float, ...],
    tuple[tuple[float, float], ...],
    tuple[float, ...],
  ] | None,
) -> np.ndarray:
  """Return the conservative source target for one axial station.

  The ambient-entrainment branch is a conservative convex mixture of the
  current state and an explicitly supplied ambient state.  This preserves
  positivity under the source update and exchanges mass, momentum, and total
  energy together.  The legacy branch remains available as the explicitly
  named fixed-velocity/fixed-temperature research relaxation.
  """

  if ambient_entrainment_fields is None:
    return _entropy_closure_relaxation_state(
      state,
      float(profile.total_pressure_Pa[station_index]),
      gamma,
      gas_constant,
    )
  ####
  ambient_temperatures, ambient_velocities, fractions = (
    ambient_entrainment_fields
  )
  fraction = fractions[station_index]
  ambient_temperature = ambient_temperatures[station_index]
  ambient_u, ambient_v = ambient_velocities[station_index]
  ambient_density = ambient_pressure / (gas_constant * ambient_temperature)
  ambient_state = _conservative_from_primitive(
    ambient_density,
    ambient_u,
    ambient_v,
    ambient_pressure,
    gamma,
  )
  mixed_state = (1.0 - fraction) * state + fraction * ambient_state
  _primitive_from_conservative(mixed_state, gamma, gas_constant)
  return mixed_state
####


def _entropy_closure_diagnostics(
  states: np.ndarray,
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  centers: np.ndarray,
  gamma: float,
  gas_constant: float,
) -> tuple[tuple[float, ...], bool]:
  """Measure total-pressure residuals against the consumed loss profile."""

  profile = request.entropy_closure_profile
  if profile is None:
    return (), True
  ####
  x_stations, target_total_pressure, _static_pressure, _relaxation_fraction = (
    _entropy_closure_profile_fields(
      profile,
      request.mixed_regime_request,
      request.axial_cell_count,
    )
  )
  residuals: list[float] = []
  relative_residuals: list[float] = []
  for i in range(request.axial_cell_count):
    station = float(centers[i, 0, 0])
    if abs(station - x_stations[i]) > 1.0e-9 * max(abs(x_stations[i]), 1.0):
      raise ValueError(
        'entropy closure profile stations do not match the exact coupled '
        'cell-center frame'
      )
    ####
    for j in range(request.transverse_cell_count):
      actual = _total_pressure_from_state(
        states[i, j],
        gamma,
        gas_constant,
      )
      target = target_total_pressure[i]
      residuals.append(abs(actual - target))
      relative_residuals.append(abs(actual - target) / max(target, 1.0))
    ####
  ####
  return (
    tuple(residuals),
    bool(
      relative_residuals
      and max(relative_residuals)
      <= request.free_boundary_pressure_tolerance_fraction
    ),
  )
####


def _ambient_ghost_state(
  state: np.ndarray,
  ambient_pressure: float,
  normal_x: float,
  normal_y: float,
  gamma: float,
  gas_constant: float,
) -> np.ndarray:
  rho, u, v, pressure, _temperature, _sound_speed = _primitive_from_conservative(
    state,
    gamma,
    gas_constant,
  )
  entropy_proxy = pressure / rho ** gamma
  if not isfinite(entropy_proxy) or entropy_proxy <= 0.0:
    raise FloatingPointError('ambient ghost entropy proxy is not positive')
  ####
  ghost_density = (ambient_pressure / entropy_proxy) ** (1.0 / gamma)
  return _conservative_from_primitive(
    ghost_density,
    u,
    v,
    ambient_pressure,
    gamma,
  )
####


def _characteristic_pressure_outlet_ghost_state(
  state: np.ndarray,
  outlet_pressure: float,
  normal_x: float,
  normal_y: float,
  gamma: float,
  gas_constant: float,
) -> np.ndarray:
  """Build a subsonic pressure state from the incoming acoustic invariant.

  The outgoing invariant ``u_n + 2a/(gamma - 1)`` and the advected entropy
  and tangential velocity are taken from the interior state. The requested
  static pressure supplies the one incoming acoustic datum. This local
  construction does not remove transverse source terms or finite-domain
  reflection.
  """

  normal_length = float(np.hypot(normal_x, normal_y))
  if not isfinite(normal_length) or abs(normal_length - 1.0) > 1.0e-8:
    raise ValueError('characteristic outlet normal must be a unit vector')
  ####
  rho, u, v, pressure, _temperature, sound_speed = (
    _primitive_from_conservative(state, gamma, gas_constant)
  )
  normal_velocity = u * normal_x + v * normal_y
  if not 0.0 < normal_velocity < sound_speed:
    raise _OutletCharacteristicBoundaryFailure(
      'characteristic pressure outlet requires subsonic outward flow'
    )
  ####
  entropy_proxy = pressure / rho**gamma
  if not isfinite(entropy_proxy) or entropy_proxy <= 0.0:
    raise FloatingPointError('outlet entropy proxy is not positive')
  ####
  boundary_density = (outlet_pressure / entropy_proxy) ** (1.0 / gamma)
  boundary_sound_speed = sqrt(gamma * outlet_pressure / boundary_density)
  outgoing_invariant = normal_velocity + 2.0 * sound_speed / (gamma - 1.0)
  boundary_normal_velocity = (
    outgoing_invariant - 2.0 * boundary_sound_speed / (gamma - 1.0)
  )
  if not 0.0 < boundary_normal_velocity < boundary_sound_speed:
    raise _OutletCharacteristicBoundaryFailure(
      'specified outlet pressure does not produce subsonic outward flow'
    )
  ####
  tangent_velocity = -u * normal_y + v * normal_x
  boundary_u = (
    boundary_normal_velocity * normal_x - tangent_velocity * normal_y
  )
  boundary_v = (
    boundary_normal_velocity * normal_y + tangent_velocity * normal_x
  )
  return _conservative_from_primitive(
    boundary_density,
    boundary_u,
    boundary_v,
    outlet_pressure,
    gamma,
  )
####


def _free_boundary_pressure_targets(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
) -> np.ndarray:
  """Return one positive pressure target for each free-boundary column."""

  if request.free_boundary_pressure_profile_Pa is None:
    return np.full(
      request.axial_cell_count,
      request.mixed_regime_request.ambient_pressure_Pa,
      dtype=float,
    )
  ####
  return np.asarray(request.free_boundary_pressure_profile_Pa, dtype=float)
####


def _free_boundary_geometry_targets(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
) -> np.ndarray | None:
  """Return absolute ordinate targets for the retained boundary nodes."""

  if request.free_boundary_geometry_profile_y_m is None:
    return None
  ####
  return np.asarray(request.free_boundary_geometry_profile_y_m, dtype=float)
####


def _validate_conservative_state_profile_frame(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  x_stations: np.ndarray,
) -> None:
  """Require an exact cell-center frame for the conservative trace handoff."""

  if request.free_boundary_flux_mode not in (
    MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
    .CONSERVATIVE_STATE_TRACE_RUSANOV,
    MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
    .CONSERVATIVE_STATE_TRACE_ENTROPY_COMPATIBLE_RUSANOV,
  ):
    return
  ####
  profile_x = request.free_boundary_conservative_state_profile_x_stations_m
  profile = request.free_boundary_conservative_state_profile
  if profile is None or profile_x is None:
    raise ValueError(
      'conservative-state trace flux mode requires its complete state/frame '
      'profile'
    )
  ####
  expected_x = 0.5 * (x_stations[:-1] + x_stations[1:])
  if len(profile) != len(expected_x) or len(profile_x) != len(expected_x):
    raise ValueError(
      'conservative-state trace profile does not match the coupled axial '
      'cell count'
    )
  ####
  tolerance = 1.0e-9 * max(float(np.max(np.abs(expected_x))), 1.0)
  if any(
    abs(float(actual) - float(expected)) > tolerance
    for actual, expected in zip(profile_x, expected_x, strict=True)
  ):
    raise ValueError(
      'conservative-state trace profile changed the exact coupled cell-center '
      'frame; no interpolation or extrapolation was attempted'
    )
  ####
####


def _integrated_conservation_error(
  residual: np.ndarray,
  boundary_faces: list[list[np.ndarray]],
  source: np.ndarray,
) -> float:
  """Check the four flux balances using the same physical surfaces as the audit.

  A recirculating stream can enter and leave through different faces of
  one surface. Its two contributions cancel before computing the flux
  scale. Otherwise dividing by the sum of all unsigned face fluxes makes
  the test less stringent on a finer boundary mesh.
  """
  surfaces = np.asarray([
    [fsum(float(flux[k]) for flux in faces) for k in range(4)]
    for faces in boundary_faces
  ])
  scale = np.maximum(np.sum(np.abs(surfaces), axis=0) + np.abs(source), 1.0e-12)
  net = np.asarray([fsum(values) for values in surfaces.T]) + source
  cell_sum = np.asarray([fsum(residual[..., k].flat) for k in range(4)])
  return float(np.max(np.maximum(np.abs(cell_sum), np.abs(net)) / scale))
####


def _cell_residuals(
  states: np.ndarray,
  points: np.ndarray,
  corners: np.ndarray,
  areas: np.ndarray,
  control_points: tuple[tuple[float, float], ...],
  control_samples: tuple[Any, ...],
  ambient_pressure: float,
  free_boundary_pressure_profile: tuple[float, ...] | None,
  outlet_static_pressure: float | None,
  outlet_boundary_mode: MocReflectedDomainCoupledEulerOutletBoundaryMode,
  gamma: float,
  total_temperature: float,
  gas_constant: float,
  inlet_boundary_mode: MocReflectedDomainCoupledEulerInletBoundaryMode,
  free_boundary_flux_mode: MocReflectedDomainCoupledEulerFreeBoundaryFluxMode,
  centerline_flux_mode: MocReflectedDomainCoupledEulerCenterlineFluxMode,
  free_boundary_conservative_state_profile: (
    tuple[tuple[float, float, float, float], ...] | None
  ),
  free_boundary_conservative_flux_profile: (
    tuple[MocReflectedDomainCoupledEulerFreeBoundaryFluxTarget, ...] | None
  ),
  inlet_override_states: tuple[np.ndarray, ...] | None = None,
  entropy_closure_profile: Any | None = None,
  coupled_request: MocReflectedDomainCoupledEulerFreeBoundaryRequest | None = None,
  attempted_field_states: np.ndarray | None = None,
) -> tuple[
  np.ndarray,
  np.ndarray,
  np.ndarray,
  np.ndarray,
  np.ndarray,
  float,
]:
  axial_count, transverse_count = areas.shape
  residual = np.zeros_like(states)
  # Edge order is centerline, outlet, free surface, inlet.
  boundary_faces: list[list[np.ndarray]] = [[], [], [], []]
  global_explicit_source_integral = np.zeros(4, dtype=float)
  wave_sums = np.zeros_like(areas)
  top_pressures = np.zeros(axial_count, dtype=float)
  top_normal_velocities = np.zeros(axial_count, dtype=float)
  centerline_normal_velocities = np.zeros(axial_count, dtype=float)
  contact_face_velocities = np.zeros((axial_count, 2), dtype=float)
  use_entropy_compatible_flux = free_boundary_flux_mode is (
    MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
    .CONSERVATIVE_STATE_TRACE_ENTROPY_COMPATIBLE_RUSANOV
  )

  def live_rusanov_flux(
    left: np.ndarray,
    right: np.ndarray,
    normal_x: float,
    normal_y: float,
    face_length: float,
    gamma_value: float,
    gas_constant_value: float,
  ) -> tuple[np.ndarray, float]:
    """Select the live interface law for every two-state face."""

    if use_entropy_compatible_flux:
      return _entropy_compatible_rusanov_flux(
        left,
        right,
        normal_x,
        normal_y,
        face_length,
        gamma_value,
        gas_constant_value,
      )
    ####
    return _rusanov_flux(
      left,
      right,
      normal_x,
      normal_y,
      face_length,
      gamma_value,
      gas_constant_value,
    )
  ####

  for i in range(axial_count):
    for j in range(transverse_count):
      cell = corners[i, j]
      state = states[i, j]
      for edge_index in range(4):
        first = cell[edge_index]
        second = cell[(edge_index + 1) % 4]
        normal_x, normal_y, face_length = _face_geometry(first, second)
        if edge_index == 0 and j == 0:
          if centerline_flux_mode is (
            MocReflectedDomainCoupledEulerCenterlineFluxMode
            .REFLECTIVE_RUSANOV_RESEARCH
          ):
            reflected_state = _reflected_centerline_state(
              state,
              normal_x,
              normal_y,
              gamma,
              gas_constant,
            )
            flux, wave = live_rusanov_flux(
              state,
              reflected_state,
              normal_x,
              normal_y,
              face_length,
              gamma,
              gas_constant,
            )
          elif centerline_flux_mode is (
            MocReflectedDomainCoupledEulerCenterlineFluxMode
            .CHARACTERISTIC_SYMMETRY_RUSANOV_RESEARCH
          ):
            characteristic_state = _characteristic_centerline_state(
              state,
              normal_x,
              normal_y,
              gamma,
              gas_constant,
            )
            flux, wave = live_rusanov_flux(
              state,
              characteristic_state,
              normal_x,
              normal_y,
              face_length,
              gamma,
              gas_constant,
            )
          else:
            flux, wave = _wall_flux(
              state,
              normal_x,
              normal_y,
              face_length,
              gamma,
              gas_constant,
            )
          ####
          _rho, u, v, _pressure, _temperature, _sound_speed = (
            _primitive_from_conservative(state, gamma, gas_constant)
          )
          centerline_normal_velocities[i] = u * normal_x + v * normal_y
        elif edge_index == 0:
          flux, wave = live_rusanov_flux(
            state,
            states[i, j - 1],
            normal_x,
            normal_y,
            face_length,
            gamma,
            gas_constant,
          )
        elif edge_index == 1 and i == axial_count - 1:
          if outlet_static_pressure is None:
            flux, wave = _euler_flux(
              state,
              normal_x,
              normal_y,
              gamma,
              gas_constant,
            )
            flux = flux * face_length
          elif (
            outlet_boundary_mode
            is MocReflectedDomainCoupledEulerOutletBoundaryMode
            .CHARACTERISTIC_PRESSURE_RESEARCH
          ):
            _rho, u, v, _pressure, _temperature, sound_speed = (
              _primitive_from_conservative(state, gamma, gas_constant)
            )
            normal_velocity = u * normal_x + v * normal_y
            if normal_velocity >= sound_speed:
              flux, wave = _euler_flux(
                state,
                normal_x,
                normal_y,
                gamma,
                gas_constant,
              )
              flux = flux * face_length
            else:
              outlet = _characteristic_pressure_outlet_ghost_state(
                state,
                outlet_static_pressure,
                normal_x,
                normal_y,
                gamma,
                gas_constant,
              )
              flux, wave = live_rusanov_flux(
                state,
                outlet,
                normal_x,
                normal_y,
                face_length,
                gamma,
                gas_constant,
              )
            ####
          else:
            outlet = _ambient_ghost_state(
              state,
              outlet_static_pressure,
              normal_x,
              normal_y,
              gamma,
              gas_constant,
            )
            flux, wave = live_rusanov_flux(
              state,
              outlet,
              normal_x,
              normal_y,
              face_length,
              gamma,
              gas_constant,
            )
          ####
        elif edge_index == 1:
          flux, wave = live_rusanov_flux(
            state,
            states[i + 1, j],
            normal_x,
            normal_y,
            face_length,
            gamma,
            gas_constant,
          )
        elif edge_index == 2 and j == transverse_count - 1:
          if free_boundary_conservative_flux_profile is not None:
            target = free_boundary_conservative_flux_profile[i]
            midpoint = (
              0.5 * float(first[0] + second[0]),
              0.5 * float(first[1] + second[1]),
            )
            midpoint_tolerance = max(
              1.0e-10,
              1.0e-8 * max(abs(midpoint[0]), abs(midpoint[1]), 1.0),
            )
            if (
              abs(target.midpoint_m[0] - midpoint[0]) > midpoint_tolerance
              or abs(target.midpoint_m[1] - midpoint[1]) > midpoint_tolerance
            ):
              raise ValueError(
                'conservative-flux target midpoint does not match the exact '
                'free-boundary segment frame'
              )
            ####
            target_normal = _face_geometry(first, second)
            frame_tolerance = max(
              1.0e-10,
              1.0e-8 * max(target_normal[2], target.segment_length_m, 1.0),
            )
            if (
              abs(target.normal_m[0] - target_normal[0]) > 1.0e-8
              or abs(target.normal_m[1] - target_normal[1]) > 1.0e-8
              or abs(target.segment_length_m - target_normal[2])
              > frame_tolerance
            ):
              raise ValueError(
                'conservative-flux target normal or length does not match '
                'the exact free-boundary segment frame'
              )
            ####
            flux = np.asarray(target.flux, dtype=float) * face_length
            wave = target.maximum_wave_speed_m_s
          elif free_boundary_flux_mode is (
            MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
            .CONSERVATIVE_STATE_TRACE_ENTROPY_COMPATIBLE_RUSANOV
          ):
            if free_boundary_conservative_state_profile is None:
              raise ValueError(
                'entropy-compatible conservative-state trace mode retained '
                'no boundary state profile'
              )
            ####
            target_state = np.asarray(
              free_boundary_conservative_state_profile[i],
              dtype=float,
            )
            flux, wave = _entropy_compatible_rusanov_flux(
              state,
              target_state,
              normal_x,
              normal_y,
              face_length,
              gamma,
              gas_constant,
            )
          elif free_boundary_flux_mode is (
            MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
            .CONSERVATIVE_STATE_TRACE_RUSANOV
          ):
            if free_boundary_conservative_state_profile is None:
              raise ValueError(
                'conservative-state trace flux mode retained no boundary '
                'state profile'
              )
            ####
            target_state = np.asarray(
              free_boundary_conservative_state_profile[i],
              dtype=float,
            )
            flux, wave = live_rusanov_flux(
              state,
              target_state,
              normal_x,
              normal_y,
              face_length,
              gamma,
              gas_constant,
            )
          else:
            boundary_pressure = (
              ambient_pressure
              if free_boundary_pressure_profile is None
              else free_boundary_pressure_profile[i]
            )
            flux, wave = _specified_pressure_wall_flux(
              state,
              boundary_pressure,
              normal_x,
              normal_y,
              face_length,
              gamma,
              gas_constant,
            )
          ####
          _rho, u, v, pressure, _temperature, _sound_speed = (
            _primitive_from_conservative(state, gamma, gas_constant)
          )
          top_pressures[i] = pressure
          contact_face_velocities[i] = (u, v)
        elif edge_index == 2:
          flux, wave = live_rusanov_flux(
            state,
            states[i, j + 1],
            normal_x,
            normal_y,
            face_length,
            gamma,
            gas_constant,
          )
        elif i == 0:
          if inlet_override_states is not None:
            if len(inlet_override_states) != transverse_count:
              raise ValueError(
                'inlet override state count must match the transverse mesh'
              )
            ####
            inlet = inlet_override_states[j]
          else:
            midpoint_ordinate = 0.5 * (first[1] + second[1])
            inlet = _interpolate_inlet_state(
              midpoint_ordinate,
              control_points,
              control_samples,
              gamma,
              total_temperature,
              gas_constant,
            )
            if (
              inlet_boundary_mode
              is MocReflectedDomainCoupledEulerInletBoundaryMode.SUBSONIC_CHARACTERISTIC
            ):
              inlet = _subsonic_characteristic_inlet_state(
                state,
                inlet,
                gamma,
                gas_constant,
                request=coupled_request,
                attempted_field_states=attempted_field_states,
                inlet_face_index=j,
                inlet_face_midpoint_m=(
                  0.5 * float(first[0] + second[0]),
                  0.5 * float(first[1] + second[1]),
                ),
              )
            ####
          ####
          flux, wave = live_rusanov_flux(
            state,
            inlet,
            normal_x,
            normal_y,
            face_length,
            gamma,
            gas_constant,
          )
        else:
          flux, wave = live_rusanov_flux(
            state,
            states[i - 1, j],
            normal_x,
            normal_y,
            face_length,
            gamma,
            gas_constant,
          )
        ####
        if (
          (edge_index == 0 and j == 0)
          or (edge_index == 1 and i == axial_count - 1)
          or (edge_index == 2 and j == transverse_count - 1)
          or (edge_index == 3 and i == 0)
        ):
          boundary_faces[edge_index].append(flux)
        ####
        residual[i, j] += flux
        wave_sums[i, j] += wave * face_length
      ####
    ####
  ####
  if entropy_closure_profile is not None:
    target_total_pressure = tuple(
      float(value) for value in entropy_closure_profile.total_pressure_Pa
    )
    if len(target_total_pressure) != axial_count:
      raise ValueError(
        'validated entropy closure profile does not match the axial mesh'
      )
    ####
    relaxation_fraction = float(entropy_closure_profile.relaxation_fraction)
    if not 0.0 < relaxation_fraction <= 1.0:
      raise ValueError('entropy closure relaxation fraction is out of bounds')
    ####
    ambient_entrainment_fields = _ambient_entrainment_profile_fields(
      entropy_closure_profile,
      ambient_pressure,
      axial_count,
    )
    ambient_mass_source_fields = _ambient_mass_source_profile_fields(
      entropy_closure_profile,
      ambient_pressure,
      axial_count,
    )
  else:
    ambient_entrainment_fields = None
    ambient_mass_source_fields = None
  ####
  if entropy_closure_profile is not None:
    for i in range(axial_count):
      for j in range(transverse_count):
        if ambient_mass_source_fields is not None:
          ambient_temperatures, ambient_velocities, source_rates = (
            ambient_mass_source_fields
          )
          ambient_density = ambient_pressure / (
            gas_constant * ambient_temperatures[i]
          )
          ambient_u, ambient_v = ambient_velocities[i]
          mass_source_integral = source_rates[i] * areas[i, j]
          ambient_specific_total_energy = (
            ambient_pressure / ((gamma - 1.0) * ambient_density)
            + 0.5 * (ambient_u * ambient_u + ambient_v * ambient_v)
          )
          source_contribution = -np.asarray(
            (
              mass_source_integral,
              mass_source_integral * ambient_u,
              mass_source_integral * ambient_v,
              mass_source_integral * ambient_specific_total_energy,
            ),
            dtype=float,
          )
          residual[i, j] += source_contribution
          global_explicit_source_integral += source_contribution
        else:
          target_state = _entropy_closure_source_state(
            states[i, j],
            entropy_closure_profile,
            i,
            ambient_pressure,
            gamma,
            gas_constant,
            ambient_entrainment_fields,
          )
          source_contribution = (
            relaxation_fraction
            * wave_sums[i, j]
            * (states[i, j] - target_state)
          )
          residual[i, j] += source_contribution
          global_explicit_source_integral += source_contribution
        ####
      ####
    ####
  ####
  top_normal_velocities = np.asarray(
    contact_kinematic_residuals_m_s(
      points[:, -1, 0],
      points[:, -1, 1],
      contact_face_velocities,
    ),
    dtype=float,
  )
  global_relative_conservation_residual = _integrated_conservation_error(
    residual, boundary_faces, global_explicit_source_integral
  )
  return (
    residual,
    wave_sums,
    top_pressures,
    top_normal_velocities,
    centerline_normal_velocities,
    global_relative_conservation_residual,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainCoupledEulerResidualLinearization:
  """Finite-difference Jacobian of the source-bound field/contact residual.

  Rows use the same finite-volume and free-boundary flux kernel as the
  downstream research solver. Columns are derivatives with respect to scaled
  conservative cell states followed by scaled free-contact ordinates; the
  nozzle/fan inlet section is exact and fixed. This is a local research
  linearization, not evidence of a global plume solution.
  """

  source_closure_fingerprint: str
  residual_vector: tuple[float, ...]
  jacobian_rows: tuple[tuple[float, ...], ...]
  variable_scales: tuple[float, ...]
  singular_values: tuple[float, ...]
  numerical_rank: int
  relative_step: float
  condition_number: float | None
  global_coupling_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    fingerprint = str(self.source_closure_fingerprint)
    if len(fingerprint) != 64 or any(
      value not in '0123456789abcdef' for value in fingerprint
    ):
      raise ValueError('source_closure_fingerprint must be a lowercase SHA-256 digest')
    ####
    residual = tuple(float(value) for value in self.residual_vector)
    jacobian = tuple(
      tuple(float(value) for value in row)
      for row in self.jacobian_rows
    )
    scales = tuple(float(value) for value in self.variable_scales)
    singular_values = tuple(float(value) for value in self.singular_values)
    if not residual or len(jacobian) != len(residual):
      raise ValueError('linearization must retain one Jacobian row per residual')
    ####
    if not scales or any(len(row) != len(scales) for row in jacobian):
      raise ValueError('Jacobian columns must match the retained variable scales')
    ####
    if len(scales) != len(residual):
      raise ValueError('source-bound field/contact linearization must be square')
    ####
    if any(not isfinite(value) for value in (*residual, *scales, *singular_values)):
      raise ValueError('linearization values must be finite')
    ####
    if any(value <= 0.0 for value in scales):
      raise ValueError('linearization variable scales must be positive')
    ####
    if any(not isfinite(value) for row in jacobian for value in row):
      raise ValueError('Jacobian entries must be finite')
    ####
    if not 0 <= self.numerical_rank <= min(len(residual), len(scales)):
      raise ValueError('numerical_rank is outside the Jacobian dimensions')
    ####
    relative_step = float(self.relative_step)
    if not isfinite(relative_step) or relative_step <= 0.0:
      raise ValueError('relative_step must be finite and positive')
    ####
    if self.condition_number is not None and (
      not isfinite(float(self.condition_number)) or self.condition_number < 1.0
    ):
      raise ValueError('condition_number must be finite and at least one')
    ####
    if self.global_coupling_verified or self.production_claim_allowed:
      raise ValueError('residual linearization cannot promote global or production claims')
    ####
    object.__setattr__(self, 'source_closure_fingerprint', fingerprint)
    object.__setattr__(self, 'residual_vector', residual)
    object.__setattr__(self, 'jacobian_rows', jacobian)
    object.__setattr__(self, 'variable_scales', scales)
    object.__setattr__(self, 'singular_values', singular_values)
    object.__setattr__(self, 'relative_step', relative_step)
    if self.condition_number is not None:
      object.__setattr__(self, 'condition_number', float(self.condition_number))
    ####
  ####

  @property
  def residual_count(self) -> int:
    return len(self.residual_vector)
  ####

  @property
  def unknown_count(self) -> int:
    return len(self.variable_scales)
  ####

  @property
  def full_column_rank(self) -> bool:
    return self.numerical_rank == self.unknown_count
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': 'source-bound-coupled-euler-free-boundary-fd-jacobian-v1',
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'residual_count': self.residual_count,
      'unknown_count': self.unknown_count,
      'numerical_rank': self.numerical_rank,
      'full_column_rank': self.full_column_rank,
      'singular_values': self.singular_values,
      'condition_number': self.condition_number,
      'relative_step': self.relative_step,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def linearize_source_bound_coupled_euler_free_boundary(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  conservative_states_by_cell: Any,
  free_boundary_points_m: Any,
  *,
  relative_step: float = 1.0e-6,
) -> MocReflectedDomainCoupledEulerResidualLinearization:
  """Linearize the exact source-fan Euler/contact operator at a trial state.

  The fan inlet samples are consumed as fixed source data. All cell
  conservative states and the ``N_x`` downstream contact ordinates are
  perturbed together through the same face-flux residual used by the solver.
  A central finite-difference column is used where both perturbed states are
  admissible; a one-sided column is used at a positivity/mesh boundary.
  """

  if not isinstance(request, MocReflectedDomainCoupledEulerFreeBoundaryRequest):
    raise TypeError('request must be MocReflectedDomainCoupledEulerFreeBoundaryRequest')
  ####
  if request.inlet_boundary_mode is not (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_SOURCE_EXPANSION_FAN_PROFILE
  ):
    raise ValueError('linearization requires the exact source-expansion-fan inlet mode')
  ####
  step = float(relative_step)
  if not isfinite(step) or not 0.0 < step < 1.0e-2:
    raise ValueError('relative_step must lie in (0, 1e-2)')
  ####
  _control_x, _control_y, _control_height, gamma = _validate_control_request(request)
  inlet_x, lower_ordinate, upper_ordinate, inlet_profile_states = (
    _source_expansion_fan_inlet_result_fields(
      request.source_expansion_fan_inlet_result,
      request.mixed_regime_request,
      request.reference_total_temperature_K,
      request.gas_constant_J_kgK,
      request.transverse_cell_count,
    )
  )
  inlet_height = upper_ordinate - lower_ordinate
  x_stations = np.linspace(
    inlet_x,
    inlet_x + request.effective_downstream_length_m,
    request.axial_cell_count + 1,
  )
  states = np.asarray(conservative_states_by_cell, dtype=float)
  expected_state_shape = (
    request.axial_cell_count,
    request.transverse_cell_count,
    4,
  )
  if states.shape != expected_state_shape or not np.isfinite(states).all():
    raise ValueError(
      f'conservative_states_by_cell must be a finite array with shape {expected_state_shape}'
    )
  ####
  boundary_points = np.asarray(free_boundary_points_m, dtype=float)
  if boundary_points.shape != (request.axial_cell_count + 1, 2) or not np.isfinite(
    boundary_points
  ).all():
    raise ValueError('free_boundary_points_m must cover every exact contact node')
  ####
  coordinate_tolerance = max(1.0e-10, 1.0e-9 * max(float(np.max(np.abs(x_stations))), 1.0))
  if not np.allclose(
    boundary_points[:, 0],
    x_stations,
    rtol=0.0,
    atol=coordinate_tolerance,
  ):
    raise ValueError('free-boundary x stations must match the exact source-bound mesh')
  ####
  if abs(float(boundary_points[0, 1]) - upper_ordinate) > coordinate_tolerance:
    raise ValueError('the source-fan inlet contact ordinate must remain pinned')
  ####
  ordinates = boundary_points[:, 1]
  if np.any(ordinates <= lower_ordinate) or np.any(np.diff(ordinates) <= 0.0):
    raise ValueError('trial contact must remain above the centerline and strictly increasing')
  ####
  state_scales = np.empty(4, dtype=float)
  density_scale = float(np.max(states[:, :, 0]))
  maximum_speed = 0.0
  maximum_energy = float(np.max(np.abs(states[:, :, 3])))
  for state in states.reshape((-1, 4)):
    _rho, u, v, _pressure, _temperature, _sound_speed = _primitive_from_conservative(
      state,
      gamma,
      request.gas_constant_J_kgK,
    )
    maximum_speed = max(maximum_speed, hypot(u, v))
  ####
  state_scales[:] = (
    density_scale,
    density_scale * maximum_speed,
    density_scale * maximum_speed,
    maximum_energy,
  )
  if any(not isfinite(value) or value <= 0.0 for value in state_scales):
    raise ValueError('trial field does not provide positive state scaling')
  ####
  def residual_for(
    trial_states: np.ndarray,
    trial_ordinates: np.ndarray,
  ) -> np.ndarray:
    heights = trial_ordinates - lower_ordinate
    points, corners, areas, _centers = _build_mesh(
      x_stations,
      heights,
      lower_ordinate,
      request.transverse_cell_count,
    )
    (
      signed_euler,
      _waves,
      _top_pressures,
      contact_normal_velocity,
      _centerline_normal_velocity,
      _global_conservation_residual,
    ) = _cell_residuals(
      trial_states,
      points,
      corners,
      areas,
      request.mixed_regime_request.control_section.points_m,
      request.mixed_regime_request.control_section.samples,
      request.mixed_regime_request.ambient_pressure_Pa,
      request.free_boundary_pressure_profile_Pa,
      request.outlet_static_pressure_Pa,
      request.outlet_boundary_mode,
      gamma,
      request.reference_total_temperature_K,
      request.gas_constant_J_kgK,
      request.inlet_boundary_mode,
      request.free_boundary_flux_mode,
      request.centerline_flux_mode,
      request.free_boundary_conservative_state_profile,
      request.free_boundary_conservative_flux_profile,
      tuple(np.asarray(value, dtype=float) for value in inlet_profile_states),
      request.entropy_closure_profile,
      coupled_request=request,
      attempted_field_states=trial_states,
    )
    normalized = _normalise_residuals(
      trial_states,
      signed_euler,
      corners,
      gamma,
      request.gas_constant_J_kgK,
      signed=True,
    )
    trial_speed_scale = max(
      hypot(
        _primitive_from_conservative(
          state,
          gamma,
          request.gas_constant_J_kgK,
        )[1],
        _primitive_from_conservative(
          state,
          gamma,
          request.gas_constant_J_kgK,
        )[2],
      )
      for state in trial_states.reshape((-1, 4))
    )
    residual_vector = np.asarray(
      assemble_field_contact_residual_vector(
        normalized[:, :, :4].reshape((-1, 4)),
        contact_normal_velocity,
        contact_velocity_scale_m_s=trial_speed_scale,
      ),
      dtype=float,
    )
    if len(residual_vector) != trial_states.size + request.axial_cell_count:
      raise ValueError('trial residual rows do not match field and contact unknowns')
    ####
    if not np.isfinite(residual_vector).all():
      raise ValueError('trial field/contact residual contains non-finite values')
    ####
    return residual_vector
  ####
  state_variable_count = states.size
  variable_scales = np.concatenate(
    (
      np.tile(state_scales, request.axial_cell_count * request.transverse_cell_count),
      np.full(request.axial_cell_count, inlet_height, dtype=float),
    )
  )
  scaled_state = states.reshape(-1) / np.tile(
    state_scales,
    request.axial_cell_count * request.transverse_cell_count,
  )
  scaled_contact = (ordinates[1:] - lower_ordinate) / inlet_height
  scaled_variables = np.concatenate((scaled_state, scaled_contact))
  fixed_inlet_ordinate = float(ordinates[0])

  def decode(variables: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    trial_states = (
      variables[:state_variable_count]
      * np.tile(
        state_scales,
        request.axial_cell_count * request.transverse_cell_count,
      )
    ).reshape(expected_state_shape)
    trial_ordinates = np.concatenate(
      (
        np.asarray((fixed_inlet_ordinate,), dtype=float),
        lower_ordinate + variables[state_variable_count:] * inlet_height,
      )
    )
    return trial_states, trial_ordinates
  ####
  base_residual = residual_for(states, ordinates)
  jacobian = np.empty((len(base_residual), len(scaled_variables)), dtype=float)
  for column in range(len(scaled_variables)):
    delta = step * max(abs(float(scaled_variables[column])), 1.0)
    plus = scaled_variables.copy()
    minus = scaled_variables.copy()
    plus[column] += delta
    minus[column] -= delta
    plus_residual: np.ndarray | None = None
    minus_residual: np.ndarray | None = None
    try:
      plus_states, plus_ordinates = decode(plus)
      plus_residual = residual_for(plus_states, plus_ordinates)
    except (ArithmeticError, FloatingPointError, TypeError, ValueError):
      pass
    ####
    try:
      minus_states, minus_ordinates = decode(minus)
      minus_residual = residual_for(minus_states, minus_ordinates)
    except (ArithmeticError, FloatingPointError, TypeError, ValueError):
      pass
    ####
    if plus_residual is not None and minus_residual is not None:
      jacobian[:, column] = (plus_residual - minus_residual) / (2.0 * delta)
    elif plus_residual is not None:
      jacobian[:, column] = (plus_residual - base_residual) / delta
    elif minus_residual is not None:
      jacobian[:, column] = (base_residual - minus_residual) / delta
    else:
      raise ValueError(f'no admissible finite-difference trial for column {column}')
    ####
  ####
  singular_values = np.linalg.svd(jacobian, compute_uv=False)
  rank_tolerance = (
    max(jacobian.shape)
    * np.finfo(float).eps
    * float(singular_values[0])
  )
  rank = int(np.linalg.matrix_rank(jacobian, tol=rank_tolerance))
  smallest = float(singular_values[-1])
  condition = (
    None
    if smallest <= rank_tolerance
    else float(singular_values[0] / smallest)
  )
  return MocReflectedDomainCoupledEulerResidualLinearization(
    source_closure_fingerprint=request.mixed_regime_request.closure_fingerprint,
    residual_vector=tuple(float(value) for value in base_residual),
    jacobian_rows=tuple(
      tuple(float(value) for value in row)
      for row in jacobian
    ),
    variable_scales=tuple(float(value) for value in variable_scales),
    singular_values=tuple(float(value) for value in singular_values),
    numerical_rank=rank,
    relative_step=step,
    condition_number=condition,
  )
####


def _normalise_residuals(
  states: np.ndarray,
  residual: np.ndarray,
  corners: np.ndarray,
  gamma: float,
  gas_constant: float,
  *,
  signed: bool = False,
) -> np.ndarray:
  axial_count, transverse_count = residual.shape[:2]
  normalised = np.empty((axial_count, transverse_count, 5), dtype=float)
  for i in range(axial_count):
    for j in range(transverse_count):
      _rho, u, v, pressure, _temperature, sound_speed = (
        _primitive_from_conservative(states[i, j], gamma, gas_constant)
      )
      perimeter = 0.0
      cell = corners[i, j]
      for edge_index in range(4):
        perimeter += float(
          np.linalg.norm(cell[(edge_index + 1) % 4] - cell[edge_index])
        )
      ####
      density = float(states[i, j, 0])
      energy = float(states[i, j, 3])
      speed_squared = u * u + v * v
      mass_scale = max(density * sound_speed * perimeter, 1.0e-12)
      momentum_scale = max(
        (density * speed_squared + pressure) * perimeter,
        1.0e-12,
      )
      energy_scale = max((energy + pressure) * sound_speed * perimeter, 1.0e-12)
      scale = np.asarray(
        (mass_scale, momentum_scale, momentum_scale, energy_scale),
        dtype=float,
      )
      signed_components = residual[i, j, :4] / scale
      normalised[i, j, :4] = (
        signed_components if signed else np.abs(signed_components)
      )
      # The composite Euler channel is an admission magnitude even when the
      # directional component channels are retained for a solver-owned
      # response.  It has no unique physical sign.
      normalised[i, j, 4] = float(np.max(np.abs(signed_components)))
    ####
  ####
  return normalised
####


def _initial_states_from_physical_field(
  centers: np.ndarray,
  physical_field: Any,
  gamma: float,
  total_temperature: float,
  gas_constant: float,
) -> np.ndarray:
  """Seed every coupled cell from the retained bounded physical field.

  The field sampler is intentionally used only for the initial numerical
  state.  The subsequent conservative Euler solve still owns the field and
  its residuals.  A missing sample is a typed continuation failure: the
  solver must not silently fall back to repeated inlet states.
  """

  try:
    sampling_available = bool(physical_field.state_sampling_available)
  except (AttributeError, ArithmeticError, TypeError, ValueError) as error:
    raise _PhysicalFieldInitialStateFailure(
      'solver-owned exact physical field does not expose a complete bounded '
      'state sampler'
    ) from error
  ####
  if not sampling_available:
    raise _PhysicalFieldInitialStateFailure(
      'solver-owned exact physical field state sampling is unavailable; no '
      'inlet-only warm-start fallback was attempted'
    )
  ####
  states = np.empty((centers.shape[0], centers.shape[1], 4), dtype=float)
  for i in range(centers.shape[0]):
    for j in range(centers.shape[1]):
      point = (float(centers[i, j, 0]), float(centers[i, j, 1]))
      try:
        sample = physical_field.state_at(point)
        total_pressure = physical_field.total_pressure_at(point)
      except (ArithmeticError, AttributeError, TypeError, ValueError) as error:
        raise _PhysicalFieldInitialStateFailure(
          'solver-owned exact physical field could not sample coupled cell '
          f'center {point!r}'
        ) from error
      ####
      if sample is None or total_pressure is None:
        raise _PhysicalFieldInitialStateFailure(
          'solver-owned exact physical field does not cover coupled cell '
          f'center {point!r}; no inlet-only warm-start fallback was attempted'
        )
      ####
      sample_gamma = float(sample.gamma)
      sample_mach = float(sample.mach)
      sample_angle = float(sample.theta_rad)
      pressure = float(total_pressure)
      if (
        not isfinite(sample_gamma)
        or abs(sample_gamma - gamma) > 1.0e-10
        or not isfinite(sample_mach)
        or sample_mach <= 0.0
        or not isfinite(sample_angle)
        or not isfinite(pressure)
        or pressure <= 0.0
      ):
        raise _PhysicalFieldInitialStateFailure(
          'solver-owned exact physical field returned a nonphysical sample '
          f'at coupled cell center {point!r}'
        )
      ####
      try:
        states[i, j] = _state_from_sample(
          pressure,
          sample_mach,
          sample_angle,
          gamma,
          total_temperature,
          gas_constant,
        )
      except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
        raise _PhysicalFieldInitialStateFailure(
          'solver-owned exact physical field could not convert the sample at '
          f'coupled cell center {point!r} into a conservative state'
        ) from error
      ####
    ####
  ####
  return states
####


def _initial_states(
  centers: np.ndarray,
  free_boundary_heights: np.ndarray,
  lower_ordinate: float,
  control_points: tuple[tuple[float, float], ...],
  control_samples: tuple[Any, ...],
  gamma: float,
  total_temperature: float,
  gas_constant: float,
  inlet_override_states: tuple[np.ndarray, ...] | None = None,
  physical_field: Any | None = None,
) -> np.ndarray:
  if physical_field is not None:
    return _initial_states_from_physical_field(
      centers,
      physical_field,
      gamma,
      total_temperature,
      gas_constant,
    )
  ####
  axial_count, transverse_count = centers.shape[:2]
  states = np.empty((axial_count, transverse_count, 4), dtype=float)
  for i in range(axial_count):
    left_height = free_boundary_heights[i]
    right_height = free_boundary_heights[i + 1]
    mean_height = 0.5 * (left_height + right_height)
    for j in range(transverse_count):
      if inlet_override_states is not None:
        if len(inlet_override_states) != transverse_count:
          raise ValueError(
            'inlet override state count must match the transverse mesh'
          )
        ####
        states[i, j] = inlet_override_states[j]
        continue
      ####
      eta = (centers[i, j, 1] - lower_ordinate) / mean_height
      ordinate = control_points[0][1] + np.clip(eta, 0.0, 1.0) * (
        control_points[-1][1] - control_points[0][1]
      )
      states[i, j] = _interpolate_inlet_state(
        ordinate,
        control_points,
        control_samples,
        gamma,
        total_temperature,
        gas_constant,
      )
    ####
  ####
  return states
####


def _entropy_diagnostics(
  states: np.ndarray,
  inlet_states: tuple[np.ndarray, ...],
  gamma: float,
  gas_constant: float,
) -> tuple[float, float, bool]:
  """Measure entropy loss separately from physically allowed production.

  A shock or a numerically resolved compressive layer must be allowed to
  increase the entropy proxy.  The local gate therefore rejects only entropy
  loss below the inlet envelope, while retaining the largest production
  fraction as diagnostic evidence.  This is still a research-lane inequality
  check: it does not identify a resolved shock or close the free boundary.
  """

  inlet_entropy = []
  for state in inlet_states:
    rho, _u, _v, pressure, _temperature, _sound_speed = (
      _primitive_from_conservative(state, gamma, gas_constant)
    )
    inlet_entropy.append(pressure / rho ** gamma)
  ####
  minimum_inlet = min(inlet_entropy)
  maximum_inlet = max(inlet_entropy)
  loss_residual = 0.0
  production_fraction = 0.0
  valid = True
  for state in states.reshape((-1, 4)):
    rho, _u, _v, pressure, _temperature, _sound_speed = (
      _primitive_from_conservative(state, gamma, gas_constant)
    )
    entropy_proxy = pressure / rho ** gamma
    if not isfinite(entropy_proxy) or entropy_proxy <= 0.0:
      valid = False
      continue
    ####
    if entropy_proxy < minimum_inlet:
      loss_residual = max(
        loss_residual,
        (minimum_inlet - entropy_proxy) / maximum(maximum_inlet, 1.0e-12),
      )
    ####
    if entropy_proxy > maximum_inlet:
      production_fraction = max(
        production_fraction,
        (entropy_proxy - maximum_inlet)
        / maximum(maximum_inlet, 1.0e-12),
      )
    ####
  ####
  return loss_residual, production_fraction, valid and loss_residual <= 0.05
####


def _inlet_states(
  control_points: tuple[tuple[float, float], ...],
  control_samples: tuple[Any, ...],
  gamma: float,
  total_temperature: float,
  gas_constant: float,
) -> tuple[np.ndarray, ...]:
  """Reconstruct the inlet state at each control-section face midpoint."""

  return tuple(
    _interpolate_inlet_state(
      0.5 * (first[1] + second[1]),
      control_points,
      control_samples,
      gamma,
      total_temperature,
      gas_constant,
    )
    for first, second in zip(control_points, control_points[1:])
  )
####


def _consumed_inlet_boundary_states(
  states: np.ndarray,
  free_boundary_heights: np.ndarray,
  lower_ordinate: float,
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  gamma: float,
  gas_constant: float,
  inlet_override_states: tuple[np.ndarray, ...] | None,
) -> tuple[np.ndarray, ...]:
  """Reconstruct the exact conservative states used on the inlet faces."""

  if inlet_override_states is not None:
    return inlet_override_states
  ####
  control_points = request.mixed_regime_request.control_section.points_m
  control_samples = request.mixed_regime_request.control_section.samples
  inlet_height = float(free_boundary_heights[0])
  face_width = inlet_height / request.transverse_cell_count
  inlet_states: list[np.ndarray] = []
  for index in range(request.transverse_cell_count):
    ordinate = lower_ordinate + (index + 0.5) * face_width
    inlet = _interpolate_inlet_state(
      ordinate,
      control_points,
      control_samples,
      gamma,
      request.reference_total_temperature_K,
      gas_constant,
    )
    if (
      request.inlet_boundary_mode
      is MocReflectedDomainCoupledEulerInletBoundaryMode.SUBSONIC_CHARACTERISTIC
    ):
      inlet = _subsonic_characteristic_inlet_state(
        states[0, index],
        inlet,
        gamma,
        gas_constant,
        request=request,
        attempted_field_states=states,
        inlet_face_index=index,
        inlet_face_midpoint_m=(
          float(request.mixed_regime_request.control_section.points_m[0][0]),
          lower_ordinate + (index + 0.5) * face_width,
        ),
      )
    ####
    inlet_states.append(inlet)
  ####
  return tuple(inlet_states)
####


def _prepare_transonic_branch_inlet(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  *,
  x_start: float,
  lower_ordinate: float,
  inlet_height: float,
) -> tuple[
  tuple[np.ndarray, ...],
  MocTransonicShockGeometryResult,
  MocTransonicShockGeometryAudit,
]:
  """Prepare a locally closed post-shock inlet from an audited scalar branch.

  The branch is intentionally an inlet boundary condition.  It does not
  reconstruct the upstream global field or claim that the shock is placed in
  the full plume domain.
  """

  geometry_request = request.transonic_shock_geometry
  if geometry_request is None:
    raise RuntimeError(
      'scalar-normal-shock-branch mode requires a shock geometry request'
    )
  ####
  geometry = solve_moc_transonic_shock_geometry(geometry_request)
  audit = measure_moc_transonic_shock_geometry(geometry)
  if not geometry.geometry_verified or not audit.converged:
    raise RuntimeError(
      'scalar-normal-shock-branch inlet geometry failed its independent audit'
    )
  ####
  state = geometry_request.shock_state
  sample = request.mixed_regime_request.control_section.samples[-1]
  pressure_scale = max(
    request.mixed_regime_request.ambient_pressure_Pa,
    state.downstream_static_pressure_Pa,
    1.0,
  )
  x_tolerance = max(1.0e-10, 1.0e-8 * max(abs(x_start), 1.0))
  y_tolerance = max(1.0e-10, 1.0e-8 * max(abs(inlet_height), 1.0))
  if abs(geometry.shock_point_m[0] - x_start) > x_tolerance:
    raise RuntimeError(
      'scalar-normal-shock-branch geometry must bind to the coupled-field inlet x'
    )
  ####
  if not (
    lower_ordinate - y_tolerance
    <= geometry.shock_point_m[1]
    <= lower_ordinate + inlet_height + y_tolerance
  ):
    raise RuntimeError(
      'scalar-normal-shock-branch geometry point must lie on the inlet section'
    )
  ####
  if abs(
    state.downstream_static_pressure_Pa
    - request.mixed_regime_request.ambient_pressure_Pa
  ) > 1.0e-8 * pressure_scale:
    raise RuntimeError(
      'scalar-normal-shock-branch downstream pressure must match the ambient '
      'target used to construct the branch'
    )
  ####
  if abs(state.gamma - float(sample.gamma)) > 1.0e-10:
    raise RuntimeError('scalar-normal-shock-branch gamma does not match the inlet')
  ####
  if abs(state.gas_constant_J_kgK - request.gas_constant_J_kgK) > 1.0e-10:
    raise RuntimeError(
      'scalar-normal-shock-branch gas constant does not match the inlet'
    )
  ####
  if abs(
    state.upstream_total_temperature_K - request.reference_total_temperature_K
  ) > 1.0e-8 * max(request.reference_total_temperature_K, 1.0):
    raise RuntimeError(
      'scalar-normal-shock-branch total temperature does not match the inlet'
    )
  ####
  downstream_speed = state.downstream_speed_m_s
  flow_angle = state.upstream_flow_angle_rad
  downstream_state = _conservative_from_primitive(
    state.downstream_density_kg_m3,
    downstream_speed * np.cos(flow_angle),
    downstream_speed * np.sin(flow_angle),
    state.downstream_static_pressure_Pa,
    state.gamma,
  )
  return (
    tuple(
      downstream_state.copy()
      for _ in range(request.transverse_cell_count)
    ),
    geometry,
    audit,
  )
####


def _prepare_transonic_interface_inlet(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  *,
  x_start: float,
  lower_ordinate: float,
  inlet_height: float,
) -> tuple[tuple[np.ndarray, ...], MocTransonicShockInterfaceResult]:
  """Consume one audited interface as an explicit coupled-field inlet.

  The current field mesh can only accept a cross-section inlet handoff.  An
  interface placed in the interior of the plume therefore fails explicitly;
  it is not projected onto the inlet and it does not fall back to the scalar
  geometry branch.  Internal placement remains a separate P2.2b solver seam.
  """

  interface = request.transonic_shock_interface
  if interface is None:
    raise RuntimeError(
      'audited-shock-interface mode requires a retained interface result'
    )
  ####
  if (
    interface.status
    is not MocTransonicShockInterfaceStatus.CONVERGED_BOUNDED_INTERFACE
    or not interface.interface_verified
  ):
    raise RuntimeError(
      'audited shock-interface inlet requires an independently verified '
      'transonic interface handoff'
    )
  ####
  from exhaust_plume.validation.moc_transonic_interface import (
    measure_moc_transonic_shock_interface,
  )

  interface_audit = measure_moc_transonic_shock_interface(interface)
  if not interface_audit.converged:
    raise RuntimeError(
      'audited shock-interface inlet failed its independent handoff audit'
    )
  ####
  sample = interface.downstream_sample
  geometry = interface.shock_geometry
  if sample is None or geometry is None:
    raise RuntimeError(
      'audited shock-interface inlet retained no downstream sample or geometry'
    )
  ####
  shock_state = geometry.request.shock_state
  x_tolerance = max(1.0e-10, 1.0e-8 * max(abs(x_start), 1.0))
  y_tolerance = max(1.0e-10, 1.0e-8 * max(abs(inlet_height), 1.0))
  if abs(sample.point_m[0] - x_start) > x_tolerance:
    raise RuntimeError(
      'audited shock-interface handoff is interior to the field; only an '
      'inlet-bound interface is accepted by this coupled-field tranche'
    )
  ####
  if not (
    lower_ordinate - y_tolerance
    <= sample.point_m[1]
    <= lower_ordinate + inlet_height + y_tolerance
  ):
    raise RuntimeError(
      'audited shock-interface handoff point must lie on the coupled-field '
      'inlet section'
    )
  ####
  reference_sample = request.mixed_regime_request.control_section.samples[-1]
  if abs(sample.gamma - float(reference_sample.gamma)) > 1.0e-10:
    raise RuntimeError(
      'audited shock-interface downstream gamma does not match the inlet'
    )
  ####
  if abs(shock_state.gas_constant_J_kgK - request.gas_constant_J_kgK) > 1.0e-10:
    raise RuntimeError(
      'audited shock-interface gas constant does not match the coupled inlet'
    )
  ####
  if abs(
    shock_state.upstream_total_temperature_K
    - request.reference_total_temperature_K
  ) > 1.0e-8 * max(request.reference_total_temperature_K, 1.0):
    raise RuntimeError(
      'audited shock-interface total temperature does not match the coupled '
      'inlet'
    )
  ####
  downstream_state = _state_from_sample(
    sample.total_pressure_Pa,
    sample.mach,
    sample.flow_angle_rad,
    sample.gamma,
    request.reference_total_temperature_K,
    request.gas_constant_J_kgK,
  )
  _density, velocity_u, velocity_v, static_pressure, _temperature, sound_speed = (
    _primitive_from_conservative(
      downstream_state,
      request.mixed_regime_request.control_section.samples[-1].gamma,
      request.gas_constant_J_kgK,
    )
  )
  reconstructed_mach = float(
    np.hypot(velocity_u, velocity_v) / max(sound_speed, 1.0e-12)
  )
  pressure_scale = max(sample.static_pressure_Pa, static_pressure, 1.0)
  if (
    abs(static_pressure - sample.static_pressure_Pa) / pressure_scale > 1.0e-8
    or abs(reconstructed_mach - sample.mach) > 1.0e-8
  ):
    raise RuntimeError(
      'audited shock-interface downstream sample is thermodynamically '
      'inconsistent with its total pressure, Mach number, and temperature'
    )
  ####
  return (
    tuple(
      downstream_state.copy()
      for _ in range(request.transverse_cell_count)
    ),
    interface,
  )
####


def _prepare_transonic_interface_profile_inlet(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  *,
  x_start: float,
  lower_ordinate: float,
  inlet_height: float,
  profile_override: MocTransonicShockInterfaceProfile | None = None,
) -> tuple[
  tuple[np.ndarray, ...],
  MocTransonicShockInterfaceProfile,
]:
  """Consume a verified spatially varying shock-interface inlet profile.

  This is a multi-face handoff into the coupled field.  The ordinary profile
  mode accepts only the original control-section inlet.  The distinct
  interior mode starts a new downstream field at the exact profile
  cross-section; it still never projects, clips, or replaces the profile.
  """

  profile = (
    request.transonic_shock_interface_profile
    if profile_override is None
    else profile_override
  )
  if profile is None:
    raise RuntimeError(
      'audited-shock-interface-profile mode requires a retained profile'
    )
  ####
  from exhaust_plume.validation.moc_transonic_interface import (
    measure_moc_transonic_shock_interface_profile,
  )

  profile_audit = measure_moc_transonic_shock_interface_profile(profile)
  if not profile_audit.converged:
    raise RuntimeError(
      'audited shock-interface profile failed its independent profile audit'
    )
  ####
  x_tolerance = max(1.0e-10, 1.0e-8 * max(abs(x_start), 1.0))
  y_tolerance = max(1.0e-10, 1.0e-8 * max(abs(inlet_height), 1.0))
  if abs(profile.cross_section_x_m - x_start) > x_tolerance:
    if request.inlet_boundary_mode not in (
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .AUDITED_INTERIOR_SHOCK_INTERFACE_PROFILE,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_INTERIOR_SHOCK_INTERFACE_PROFILE,
    ):
      raise RuntimeError(
        'audited shock-interface profile is interior to the field; only an '
        'inlet-bound profile is accepted by this coupled-field tranche'
      )
    ####
    raise RuntimeError(
      'audited shock-interface profile cross-section does not match the '
      'interior downstream-field inlet'
    )
  ####
  if abs(profile.lower_ordinate_m - lower_ordinate) > y_tolerance:
    raise RuntimeError(
      'audited shock-interface profile lower ordinate does not match the '
      'coupled-field inlet'
    )
  ####
  if abs(profile.upper_ordinate_m - (lower_ordinate + inlet_height)) > y_tolerance:
    raise RuntimeError(
      'audited shock-interface profile upper ordinate does not match the '
      'coupled-field inlet'
    )
  ####
  if abs(np.sin(profile.interface_normal_angle_rad)) > 1.0e-8:
    raise RuntimeError(
      'audited shock-interface profile normal must be aligned with the '
      'vertical coupled-field inlet'
    )
  ####
  reference_sample = request.mixed_regime_request.control_section.samples[-1]
  if abs(profile.gamma - float(reference_sample.gamma)) > 1.0e-10:
    raise RuntimeError(
      'audited shock-interface profile gamma does not match the coupled inlet'
    )
  ####
  ordinates = np.asarray(
    [sample.point_m[1] for sample in profile.downstream_samples],
    dtype=float,
  )
  fields = {
    name: np.asarray(
      [getattr(sample, name) for sample in profile.downstream_samples],
      dtype=float,
    )
    for name in ('total_pressure_Pa', 'mach', 'flow_angle_rad')
  }
  inlet_states: list[np.ndarray] = []
  face_width = inlet_height / request.transverse_cell_count
  for index in range(request.transverse_cell_count):
    ordinate = lower_ordinate + (index + 0.5) * face_width
    total_pressure = float(np.interp(ordinate, ordinates, fields['total_pressure_Pa']))
    mach = float(np.interp(ordinate, ordinates, fields['mach']))
    flow_angle = float(np.interp(ordinate, ordinates, fields['flow_angle_rad']))
    inlet_states.append(
      _state_from_sample(
        total_pressure,
        mach,
        flow_angle,
        profile.gamma,
        request.reference_total_temperature_K,
        request.gas_constant_J_kgK,
      )
    )
  ####
  if len(inlet_states) != request.transverse_cell_count:
    raise RuntimeError(
      'audited shock-interface profile could not provide every coupled-field '
      'inlet face state'
    )
  ####
  return tuple(inlet_states), profile
####


def _prepare_moving_mixed_regime_inlet(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  *,
  x_start: float,
  lower_ordinate: float,
  inlet_height: float,
) -> tuple[
  tuple[np.ndarray, ...],
  MocMovingMixedRegimeInterfaceResult,
]:
  """Consume an exact moving-interface conservative section.

  The retained samples are consumed by index as the coupled inlet faces.  The
  coupled field does not interpolate, extend, or translate this handoff; a
  missing sample or frame mismatch is a typed inlet stop.
  """

  moving_interface = request.moving_mixed_regime_interface
  if moving_interface is None:
    raise RuntimeError(
      'moving mixed-regime field mode requires a retained moving-interface '
      'result'
    )
  ####
  try:
    interface_audit = measure_moc_moving_mixed_regime_interface(
      moving_interface
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    raise RuntimeError(
      'moving mixed-regime interface failed its independent seam audit'
    ) from error
  ####
  if (
    not moving_interface.boundary_seam_verified
    or not interface_audit.converged
    or not moving_interface.complete_cross_section_coverage
  ):
    raise RuntimeError(
      'moving mixed-regime field mode requires an independently verified, '
      'complete conservative cross-section; no extrapolation or fallback was used'
    )
  ####
  if request.require_conservative_moving_interface_flux_closure and not (
    moving_interface.request.two_sided_moving_interface_conservative_flux_verified
    and moving_interface.request.two_sided_moving_interface_response_source
    and moving_interface.request.two_sided_moving_interface_law_id
  ):
    raise RuntimeError(
      'strict moving-interface consumer mode requires the typed conservative-'
      'flux response/law handoff; no downgrade to the research-only moving '
      'seam was used'
    )
  ####
  if (
    request.inlet_boundary_mode
    is MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_MOVING_MIXED_REGIME_TWO_SIDED_FIELD
    and (
      moving_interface.two_sided_shock_boundary is None
      or not moving_interface.two_sided_shock_boundary_verified
    )
  ):
    raise RuntimeError(
      'two-sided moving mixed-regime field mode requires the independently '
      'audited two-sided shock-boundary handoff'
    )
  ####
  if (
    request.inlet_boundary_mode
    is MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_MOVING_MIXED_REGIME_TWO_SIDED_FIELD
    and (
      moving_interface.two_sided_companion_field is None
      or not moving_interface.two_sided_companion_field_verified
    )
  ):
    raise RuntimeError(
      'two-sided moving mixed-regime field mode requires the independently '
      'audited open companion-field handoff'
    )
  ####
  handoff = moving_interface.request
  x_tolerance = max(1.0e-10, 1.0e-8 * max(abs(x_start), 1.0))
  y_tolerance = max(1.0e-10, 1.0e-8 * max(abs(inlet_height), 1.0))
  if abs(handoff.cross_section_x_m - x_start) > x_tolerance:
    raise RuntimeError(
      'moving mixed-regime cross-section does not match the coupled-field inlet'
    )
  ####
  if (
    abs(handoff.lower_y_m - lower_ordinate) > y_tolerance
    or abs(handoff.upper_y_m - (lower_ordinate + inlet_height)) > y_tolerance
  ):
    raise RuntimeError(
      'moving mixed-regime cross-section ordinates do not match the '
      'coupled-field inlet frame'
    )
  ####
  if abs(handoff.gas_constant_J_kgK - request.gas_constant_J_kgK) > 1.0e-10:
    raise RuntimeError(
      'moving mixed-regime gas constant does not match the coupled field'
    )
  ####
  if abs(handoff.gamma - request.mixed_regime_request.control_section.samples[0].gamma) > 1.0e-10:
    raise RuntimeError(
      'moving mixed-regime gamma does not match the coupled field'
    )
  ####
  samples_by_index = {sample.index: sample for sample in moving_interface.boundary_samples}
  expected_indices = tuple(range(request.transverse_cell_count))
  if tuple(sorted(samples_by_index)) != expected_indices:
    raise RuntimeError(
      'moving mixed-regime conservative boundary coverage is not complete '
      'for every coupled inlet face'
    )
  ####
  inlet_states: list[np.ndarray] = []
  for index in expected_indices:
    sample = samples_by_index[index]
    state = np.asarray(sample.conservative_state, dtype=float)
    try:
      _density, velocity_u, velocity_v, _pressure, _temperature, _sound_speed = (
        _primitive_from_conservative(
          state,
          request.mixed_regime_request.control_section.samples[0].gamma,
          request.gas_constant_J_kgK,
        )
      )
    except (FloatingPointError, ValueError) as error:
      raise RuntimeError(
        f'moving mixed-regime inlet sample {index} is not thermodynamically '
        'admissible'
      ) from error
    ####
    normal_flux = velocity_u * sample.normal_m[0] + velocity_v * sample.normal_m[1]
    if not isfinite(normal_flux) or normal_flux <= 0.0:
      raise RuntimeError(
        f'moving mixed-regime inlet sample {index} does not enter the '
        'downstream field along its retained normal'
      )
    ####
    inlet_states.append(state.copy())
  ####
  return tuple(inlet_states), moving_interface
####


def _prepare_physical_field_continuation_inlet(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  *,
  x_start: float,
  lower_ordinate: float,
  inlet_height: float,
) -> tuple[
  tuple[np.ndarray, ...],
  MocPhysicalFieldContinuationProfileResult,
]:
  """Consume an exact physical-field section without a second shock jump."""

  continuation = request.physical_field_continuation_profile
  if continuation is None:
    raise RuntimeError(
      'physical-field continuation mode requires a retained continuation result'
    )
  ####
  from exhaust_plume.validation.moc_field_continuation import (
    measure_moc_physical_field_continuation_profile,
  )

  audit = measure_moc_physical_field_continuation_profile(continuation)
  if not continuation.converged or not audit.converged:
    raise RuntimeError(
      'physical-field continuation inlet failed its independent field audit'
    )
  ####
  profile = continuation.profile
  shock_front_condition = request.physical_field_shock_front_condition
  if profile is None or shock_front_condition is None:
    raise RuntimeError(
      'physical-field continuation result retained no profile or shock-front '
      'condition'
    )
  ####
  coupled_profile = shock_front_condition.coupled_inlet_profile
  if coupled_profile is None:
    raise RuntimeError(
      'physical-field shock-front condition retained no complete coupled '
      'inlet profile'
    )
  ####
  profile = coupled_profile
  x_tolerance = max(1.0e-10, 1.0e-8 * max(abs(x_start), 1.0))
  y_tolerance = max(1.0e-10, 1.0e-8 * max(abs(inlet_height), 1.0))
  if abs(profile.cross_section_x_m - x_start) > x_tolerance:
    raise RuntimeError(
      'physical-field continuation profile cross-section does not match the '
      'coupled-field inlet'
    )
  ####
  if abs(profile.lower_ordinate_m - lower_ordinate) > y_tolerance:
    raise RuntimeError(
      'physical-field continuation profile lower ordinate does not match the '
      'coupled-field inlet'
    )
  ####
  if abs(profile.upper_ordinate_m - (lower_ordinate + inlet_height)) > y_tolerance:
    raise RuntimeError(
      'physical-field continuation profile upper ordinate does not match the '
      'coupled-field inlet'
    )
  ####
  reference_sample = request.mixed_regime_request.control_section.samples[-1]
  if abs(profile.gamma - float(reference_sample.gamma)) > 1.0e-10:
    raise RuntimeError(
      'physical-field continuation profile gamma does not match the coupled '
      'inlet'
    )
  ####
  ordinates = np.asarray(
    [sample.point_m[1] for sample in profile.samples],
    dtype=float,
  )
  fields = {
    name: np.asarray(
      [getattr(sample, name) for sample in profile.samples],
      dtype=float,
    )
    for name in ('total_pressure_Pa', 'mach', 'flow_angle_rad')
  }
  inlet_states: list[np.ndarray] = []
  face_width = inlet_height / request.transverse_cell_count
  for index in range(request.transverse_cell_count):
    ordinate = lower_ordinate + (index + 0.5) * face_width
    inlet_states.append(
      _state_from_sample(
        float(np.interp(ordinate, ordinates, fields['total_pressure_Pa'])),
        float(np.interp(ordinate, ordinates, fields['mach'])),
        float(np.interp(ordinate, ordinates, fields['flow_angle_rad'])),
        profile.gamma,
        request.reference_total_temperature_K,
        request.gas_constant_J_kgK,
      )
    )
  ####
  if len(inlet_states) != request.transverse_cell_count:
    raise RuntimeError(
      'physical-field continuation profile could not provide every coupled '
      'inlet face state'
    )
  ####
  return tuple(inlet_states), continuation
####


def _interpolate_physical_field_ambient_neighbor(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  x_m: float,
  *,
  position_tolerance_m: float,
) -> tuple[float, float] | None:
  """Sample the exact ambient-neighbor path retained by the shock condition."""

  condition = request.physical_field_shock_front_condition
  if condition is None or condition.field is None:
    return None
  ####
  boundary = condition.field.ambient_boundary
  points = tuple(boundary.points_m)
  pressures = tuple(boundary.static_pressure_Pa)
  if len(points) != len(pressures) or len(points) < 2:
    return None
  ####
  if any(
    second[0] <= first[0] + position_tolerance_m
    for first, second in zip(points, points[1:])
  ):
    return None
  ####
  if (
    x_m < points[0][0] - position_tolerance_m
    or x_m > points[-1][0] + position_tolerance_m
  ):
    return None
  ####
  for index, (first_point, second_point) in enumerate(zip(points, points[1:])):
    if abs(x_m - first_point[0]) <= position_tolerance_m:
      return float(first_point[1]), float(pressures[index])
    ####
    if x_m <= second_point[0] + position_tolerance_m:
      span = second_point[0] - first_point[0]
      if span <= position_tolerance_m:
        return None
      ####
      fraction = min(max((x_m - first_point[0]) / span, 0.0), 1.0)
      return (
        float(first_point[1] + fraction * (second_point[1] - first_point[1])),
        float(
          pressures[index]
          + fraction * (pressures[index + 1] - pressures[index])
        ),
      )
    ####
  ####
  if abs(x_m - points[-1][0]) <= position_tolerance_m:
    return float(points[-1][1]), float(pressures[-1])
  ####
  return None
####


def _derive_physical_field_neighbor_profiles(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  x_stations: np.ndarray,
  *,
  lower_ordinate: float,
) -> tuple[tuple[float, ...], tuple[float, ...]]:
  """Derive aligned pressure and geometry targets from the exact field path."""

  tolerance = max(1.0e-10, 1.0e-8 * max(abs(float(x_stations[0])), 1.0))
  samples = tuple(
    _interpolate_physical_field_ambient_neighbor(
      request,
      float(x_value),
      position_tolerance_m=tolerance,
    )
    for x_value in x_stations
  )
  if any(sample is None for sample in samples):
    raise RuntimeError(
      'solver-owned physical-field ambient-neighbor path does not cover the '
      'complete coupled downstream window; no extrapolation was attempted'
    )
  ####
  geometry = tuple(float(sample[0]) for sample in samples if sample is not None)
  pressures = tuple(float(sample[1]) for sample in samples if sample is not None)
  if any(ordinate <= lower_ordinate for ordinate in geometry):
    raise RuntimeError(
      'solver-owned physical-field ambient-neighbor path must remain above '
      'the coupled lower ordinate'
    )
  ####
  return pressures, geometry
####


def _entropy_production_fractions(
  states: np.ndarray,
  inlet_states: tuple[np.ndarray, ...],
  gamma: float,
  gas_constant: float,
) -> tuple[float, ...]:
  """Return cell-wise entropy-production evidence in flattened cell order.

  The value is a normalized excess over the maximum inlet entropy proxy.  It
  is intentionally an evidence channel rather than a shock label: numerical
  compression, mixing, or an unresolved shock can all contribute to it.
  """

  inlet_entropy_values: list[float] = []
  for state in inlet_states:
    density, _u, _v, pressure, _temperature, _sound_speed = (
      _primitive_from_conservative(state, gamma, gas_constant)
    )
    inlet_entropy_values.append(pressure / density ** gamma)
  ####
  inlet_entropy = tuple(inlet_entropy_values)
  if not inlet_entropy:
    raise ValueError('entropy-production evidence requires inlet states')
  ####
  maximum_inlet = max(inlet_entropy)
  denominator = max(maximum_inlet, 1.0e-12)
  fractions: list[float] = []
  for state in states.reshape((-1, 4)):
    density, _u, _v, pressure, _temperature, _sound_speed = (
      _primitive_from_conservative(state, gamma, gas_constant)
    )
    entropy_proxy = pressure / density ** gamma
    fractions.append(max(0.0, (entropy_proxy - maximum_inlet) / denominator))
  ####
  return tuple(fractions)
####


def maximum(value: float, other: float) -> float:
  """Return the larger finite diagnostic denominator."""

  return value if value >= other else other
####


def _flatten_field(
  states: np.ndarray,
  centers: np.ndarray,
  residual_channels: np.ndarray,
  gamma: float,
  gas_constant: float,
  signed_residual_channels: np.ndarray | None = None,
) -> dict[str, tuple[Any, ...]]:
  centers_out: list[tuple[float, float]] = []
  states_out: list[tuple[float, float, float, float]] = []
  residuals_out: list[tuple[float, float, float, float, float]] = []
  density: list[float] = []
  pressure: list[float] = []
  temperature: list[float] = []
  velocity_u: list[float] = []
  velocity_v: list[float] = []
  mach: list[float] = []
  total_pressure: list[float] = []
  entropy_proxy: list[float] = []
  for index in np.ndindex(states.shape[:2]):
    state = states[index]
    rho, u, v, static_pressure, static_temperature, sound_speed = (
      _primitive_from_conservative(state, gamma, gas_constant)
    )
    speed = sqrt(u * u + v * v)
    local_mach = speed / sound_speed
    local_total_pressure = static_pressure * (
      1.0 + 0.5 * (gamma - 1.0) * local_mach * local_mach
    ) ** (gamma / (gamma - 1.0))
    local_entropy_proxy = static_pressure / rho ** gamma
    centers_out.append(tuple(float(value) for value in centers[index]))
    states_out.append(tuple(float(value) for value in state))
    residuals_out.append(
      tuple(float(value) for value in residual_channels[index])
    )
    density.append(rho)
    pressure.append(static_pressure)
    temperature.append(static_temperature)
    velocity_u.append(u)
    velocity_v.append(v)
    mach.append(local_mach)
    total_pressure.append(local_total_pressure)
    entropy_proxy.append(local_entropy_proxy)
  ####
  return {
    'cell_centers_m': tuple(centers_out),
    'conservative_states_by_cell': tuple(states_out),
    'residual_channels_by_cell': tuple(residuals_out),
    'signed_residual_channels_by_cell': (
      ()
      if signed_residual_channels is None
      else tuple(
        tuple(float(value) for value in signed_residual_channels[index])
        for index in np.ndindex(states.shape[:2])
      )
    ),
    'density_by_cell_kg_m3': tuple(density),
    'static_pressure_by_cell_Pa': tuple(pressure),
    'temperature_by_cell_K': tuple(temperature),
    'velocity_u_by_cell_m_s': tuple(velocity_u),
    'velocity_v_by_cell_m_s': tuple(velocity_v),
    'mach_by_cell': tuple(mach),
    'total_pressure_by_cell_Pa': tuple(total_pressure),
    'entropy_proxy_by_cell': tuple(entropy_proxy),
  }
####


def _result_from_field(
  status: MocReflectedDomainCoupledEulerFreeBoundaryStatus,
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  message: str,
  x_stations: np.ndarray,
  lower_ordinate: float,
  free_boundary_heights: np.ndarray,
  states: np.ndarray,
  centers: np.ndarray,
  corners: np.ndarray,
  residual_channels: np.ndarray,
  signed_residual_channels: np.ndarray | None,
  residual_history: list[float],
  shape_residual_history: list[float],
  top_pressures: np.ndarray,
  top_normal_velocities: np.ndarray,
  centerline_normal_velocities: np.ndarray,
  shape_iteration_count: int,
  pseudo_iteration_count: int,
  gamma: float,
  gas_constant: float,
  entropy_residual: float | None,
  entropy_production_fraction: float | None,
  entropy_closure_total_pressure_residuals: tuple[float, ...],
  entropy_closure_profile_verified: bool,
  entropy_verified: bool,
  field_verified: bool,
  boundary_verified: bool,
  centerline_verified: bool,
  inlet_override_states: tuple[np.ndarray, ...] | None = None,
  transonic_shock_geometry: MocTransonicShockGeometryResult | None = None,
  transonic_shock_geometry_audit: MocTransonicShockGeometryAudit | None = None,
  transonic_shock_interface: MocTransonicShockInterfaceResult | None = None,
  transonic_shock_interface_profile: MocTransonicShockInterfaceProfile | None = None,
  transonic_shock_interface_field_placement: (
    MocTransonicShockInterfaceFieldPlacementResult | None
  ) = None,
  physical_field_continuation_profile: (
    MocPhysicalFieldContinuationProfileResult | None
  ) = None,
  physical_field_shock_front_condition: (
    MocPhysicalFieldShockFrontConditionResult | None
  ) = None,
  moving_mixed_regime_interface: MocMovingMixedRegimeInterfaceResult | None = None,
  initial_state_source: str | None = None,
  initial_state_field_bound: bool = False,
  continuation_initial_state_seed_consumed: bool = False,
  inlet_characteristic_compatibility: (
    MocReflectedDomainCoupledEulerInletCharacteristicCompatibility | None
  ) = None,
) -> MocReflectedDomainCoupledEulerFreeBoundaryResult:
  flattened = _flatten_field(
    states,
    centers,
    residual_channels,
    gamma,
    gas_constant,
    signed_residual_channels,
  )
  inlet_states = (
    inlet_override_states
    if inlet_override_states is not None
    else _inlet_states(
      request.mixed_regime_request.control_section.points_m,
      request.mixed_regime_request.control_section.samples,
      gamma,
      request.reference_total_temperature_K,
      gas_constant,
    )
  )
  try:
    consumed_inlet_states = _consumed_inlet_boundary_states(
      states,
      free_boundary_heights,
      lower_ordinate,
      request,
      gamma,
      gas_constant,
      inlet_override_states,
    )
  except _SubsonicCharacteristicInletFailure as error:
    if inlet_characteristic_compatibility is None:
      inlet_characteristic_compatibility = error.compatibility
    ####
    consumed_inlet_states = inlet_states
  ####
  inlet_boundary_states = tuple(
    tuple(float(value) for value in state)
    for state in consumed_inlet_states
  )
  flattened['entropy_production_fraction_by_cell'] = (
    _entropy_production_fractions(
      states,
      inlet_states,
      gamma,
      gas_constant,
    )
  )
  maxima = tuple(
    float(np.max(residual_channels[..., channel]))
    for channel in range(5)
  )
  speeds = np.sqrt(
    np.asarray(flattened['velocity_u_by_cell_m_s']) ** 2
    + np.asarray(flattened['velocity_v_by_cell_m_s']) ** 2
  )
  maximum_speed = max(float(np.max(speeds)), 1.0e-12)
  normal_fraction = float(np.max(np.abs(top_normal_velocities))) / maximum_speed
  centerline_normal_fraction = (
    float(np.max(np.abs(centerline_normal_velocities))) / maximum_speed
  )
  pressure_targets = _free_boundary_pressure_targets(request)
  channel_validity = {
    name: bool(maxima[index] <= request.euler_residual_tolerance)
    for index, name in enumerate(_CHANNEL_NAMES)
  }
  pressure_budget = (
    assess_reflected_domain_coupled_euler_subsonic_pressure_budget(request)
  )
  pressure_profile_compatibility = (
    assess_reflected_domain_coupled_euler_pressure_profile_compatibility(request)
  )
  transonic_transition = assess_reflected_domain_coupled_euler_transonic_transition(
    request
  )
  transonic_transition_audit = measure_moc_transonic_transition(
    transonic_transition
  )
  control_section_compatibility = (
    assess_reflected_domain_coupled_euler_control_section_compatibility(
      request,
      transonic_transition,
    )
  )
  transonic_frontier_compatibility = (
    assess_reflected_domain_coupled_euler_transonic_frontier_compatibility(
      request,
      transonic_transition,
    )
  )
  transonic_shock_state_compatibility = (
    assess_reflected_domain_coupled_euler_transonic_shock_state_compatibility(
      request,
      transonic_transition,
    )
  )
  channel_coverage = {name: True for name in _CHANNEL_NAMES}
  conservative_flux_profile_frame_verified = bool(
    request.free_boundary_conservative_flux_profile is not None
    and status
    is not MocReflectedDomainCoupledEulerFreeBoundaryStatus.MESH_FAILURE
  )
  upstream_state_equation_target_frame_verified = False
  if request.upstream_state_equation is not None:
    try:
      target_points, target_states, target_profile_x = (
        _upstream_state_equation_target_fields(
          request.upstream_state_equation,
          request.mixed_regime_request,
          request.axial_cell_count,
        )
      )
      actual_points = tuple(
        (float(x), float(y))
        for x, y in zip(
          x_stations,
          free_boundary_heights + lower_ordinate,
          strict=True,
        )
      )
      upstream_state_equation_target_frame_verified = bool(
        _coordinate_profile_matches(
          tuple(point[0] for point in actual_points),
          tuple(point[0] for point in target_points),
        )
        and _coordinate_profile_matches(
          tuple(point[1] for point in actual_points),
          tuple(point[1] for point in target_points),
        )
        and _coordinate_profile_matches(
          tuple(
            request.free_boundary_conservative_state_profile_x_stations_m or ()
          ),
          target_profile_x,
        )
        and tuple(request.free_boundary_conservative_state_profile or ())
        == target_states
      )
    except (TypeError, ValueError):
      upstream_state_equation_target_frame_verified = False
    ####
  ####
  upstream_state_equation_consumed = bool(
    request.upstream_state_equation is not None
    and upstream_state_equation_target_frame_verified
    and request.free_boundary_conservative_state_profile is not None
    and request.free_boundary_geometry_profile_y_m is not None
  )
  return MocReflectedDomainCoupledEulerFreeBoundaryResult(
    status=status,
    request=request,
    message=message,
    x_stations_m=tuple(float(value) for value in x_stations),
    free_boundary_points_m=tuple(
      (float(x), float(y))
      for x, y in zip(
        x_stations,
        free_boundary_heights + lower_ordinate,
        strict=True,
      )
    ),
    free_boundary_adjacent_static_pressure_Pa=tuple(
      float(value) for value in top_pressures
    ),
    residual_history=tuple(residual_history),
    shape_residual_history_m=tuple(shape_residual_history),
    inlet_boundary_conservative_states_by_face=inlet_boundary_states,
    inlet_characteristic_compatibility=(
      inlet_characteristic_compatibility
    ),
    free_boundary_pressure_residuals_Pa=tuple(
      float(abs(value - target))
      for value, target in zip(top_pressures, pressure_targets, strict=True)
    ),
    free_boundary_signed_pressure_residuals_Pa=tuple(
      float(value - target)
      for value, target in zip(top_pressures, pressure_targets, strict=True)
    ),
    free_boundary_normal_velocity_residuals_m_s=tuple(
      float(abs(value)) for value in top_normal_velocities
    ),
    free_boundary_signed_normal_velocity_residuals_m_s=tuple(
      float(value) for value in top_normal_velocities
    ),
    centerline_normal_velocity_residuals_m_s=tuple(
      float(abs(value)) for value in centerline_normal_velocities
    ),
    pseudo_iteration_count=pseudo_iteration_count,
    shape_iteration_count=shape_iteration_count,
    maximum_conservative_mass_residual=maxima[0],
    maximum_conservative_streamwise_momentum_residual=maxima[1],
    maximum_conservative_transverse_momentum_residual=maxima[2],
    maximum_conservative_energy_residual=maxima[3],
    maximum_conservative_euler_residual=maxima[4],
    maximum_free_boundary_pressure_residual_Pa=float(
      np.max(np.abs(top_pressures - pressure_targets))
    ),
    maximum_free_boundary_normal_velocity_residual_m_s=float(
      np.max(np.abs(top_normal_velocities))
    ),
    maximum_free_boundary_normal_velocity_residual_fraction=normal_fraction,
    maximum_centerline_normal_velocity_residual_m_s=float(
      np.max(np.abs(centerline_normal_velocities))
    ),
    maximum_centerline_normal_velocity_residual_fraction=(
      centerline_normal_fraction
    ),
    maximum_shape_residual_m=(
      None
      if not shape_residual_history
      else float(max(shape_residual_history))
    ),
    maximum_entropy_transport_residual=entropy_residual,
    maximum_entropy_production_fraction=entropy_production_fraction,
    entropy_closure_total_pressure_residuals_Pa=(
      entropy_closure_total_pressure_residuals
    ),
    maximum_entropy_closure_total_pressure_residual_Pa=(
      None
      if not entropy_closure_total_pressure_residuals
      else max(entropy_closure_total_pressure_residuals)
    ),
    coupled_euler_field_verified=field_verified,
    free_boundary_condition_verified=boundary_verified,
    centerline_condition_verified=centerline_verified,
    entropy_transport_verified=entropy_verified,
    entropy_closure_profile_consumed=(
      request.entropy_closure_profile is not None
    ),
    entropy_closure_profile_verified=entropy_closure_profile_verified,
    conservative_euler_residuals_measured=True,
    conservative_euler_residuals_verified=all(channel_validity.values()),
    residual_channel_coverage=MappingProxyType(channel_coverage),
    residual_channel_validity=MappingProxyType(channel_validity),
    canonical_free_boundary_verified=False,
    canonical_euler_verified=False,
    external_validation_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    cell_vertices_by_cell_m=tuple(
      tuple(
        tuple((float(point[0]), float(point[1])) for point in corners[index])
      )
      for index in np.ndindex(corners.shape[:2])
    ),
    subsonic_pressure_budget=pressure_budget,
    free_boundary_pressure_profile_compatibility=(
      pressure_profile_compatibility
    ),
    transonic_transition=transonic_transition,
    transonic_transition_audit=transonic_transition_audit,
    transonic_shock_geometry=transonic_shock_geometry,
    transonic_shock_geometry_audit=transonic_shock_geometry_audit,
    transonic_shock_interface=transonic_shock_interface,
    transonic_shock_interface_consumed=transonic_shock_interface is not None,
    transonic_shock_interface_profile=transonic_shock_interface_profile,
    transonic_shock_interface_profile_consumed=(
      transonic_shock_interface_profile is not None
    ),
    transonic_shock_interface_field_placement=(
      transonic_shock_interface_field_placement
    ),
    transonic_shock_interface_field_placement_consumed=(
      transonic_shock_interface_field_placement is not None
    ),
    physical_field_continuation_profile=physical_field_continuation_profile,
    physical_field_continuation_profile_consumed=(
      physical_field_continuation_profile is not None
    ),
    physical_field_shock_front_condition=physical_field_shock_front_condition,
    physical_field_shock_front_condition_consumed=(
      physical_field_shock_front_condition is not None
    ),
    moving_mixed_regime_interface=moving_mixed_regime_interface,
    moving_mixed_regime_interface_consumed=(
      moving_mixed_regime_interface is not None
    ),
    two_sided_shock_boundary_consumed=bool(
      request.inlet_boundary_mode
      is MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_MOVING_MIXED_REGIME_TWO_SIDED_FIELD
      and moving_mixed_regime_interface is not None
      and moving_mixed_regime_interface.two_sided_shock_boundary is not None
      and moving_mixed_regime_interface.two_sided_shock_boundary_verified
    ),
    two_sided_companion_field_consumed=bool(
      request.inlet_boundary_mode
      is MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_MOVING_MIXED_REGIME_TWO_SIDED_FIELD
      and moving_mixed_regime_interface is not None
      and moving_mixed_regime_interface.two_sided_companion_field is not None
      and moving_mixed_regime_interface.two_sided_companion_field_verified
    ),
    initial_state_source=initial_state_source,
    initial_state_field_bound=initial_state_field_bound,
    continuation_initial_state_seed_consumed=(
      continuation_initial_state_seed_consumed
    ),
    free_boundary_pressure_profile_consumed=(
      request.free_boundary_pressure_profile_Pa is not None
    ),
    free_boundary_geometry_profile_consumed=(
      request.free_boundary_geometry_profile_y_m is not None
    ),
    free_boundary_conservative_state_profile_consumed=(
      request.free_boundary_flux_mode in (
        MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
        .CONSERVATIVE_STATE_TRACE_RUSANOV,
        MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
        .CONSERVATIVE_STATE_TRACE_ENTROPY_COMPATIBLE_RUSANOV,
      )
      and request.free_boundary_conservative_state_profile is not None
      and request.free_boundary_conservative_flux_profile is None
    ),
    upstream_state_equation_consumed=upstream_state_equation_consumed,
    upstream_state_equation_target_frame_verified=(
      upstream_state_equation_target_frame_verified
    ),
    free_boundary_conservative_flux_profile_consumed=(
      conservative_flux_profile_frame_verified
    ),
    free_boundary_conservative_flux_profile_frame_verified=(
      conservative_flux_profile_frame_verified
    ),
    free_boundary_ambient_pressure_target_consumed=(
      request.inlet_boundary_mode
      is MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY
    ),
    inlet_boundary_states_consumed=(
      inlet_characteristic_compatibility is None
    ),
    transonic_frontier_compatibility=transonic_frontier_compatibility,
    transonic_shock_state_compatibility=transonic_shock_state_compatibility,
    control_section_compatibility=control_section_compatibility,
    **flattened,
  )
####


def _solve_pseudo_time(
  states: np.ndarray,
  points: np.ndarray,
  corners: np.ndarray,
  areas: np.ndarray,
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  gamma: float,
  lower_ordinate: float,
  inlet_override_states: tuple[np.ndarray, ...] | None = None,
) -> tuple[
  np.ndarray,
  list[float],
  bool,
  bool,
  np.ndarray,
  np.ndarray,
  np.ndarray,
  np.ndarray,
  float,
  _SubsonicCharacteristicInletFailure | _OutletCharacteristicBoundaryFailure | None,
]:
  """Keep a state and its complete flux evaluation together.

  A rejected characteristic carries the attempted state independently.
  Only a fully evaluated predecessor on this mesh may be returned. After
  the last permitted update, measure the new state without another step.
  """
  residual_history: list[float] = []
  residual = np.zeros_like(states)
  wave_sums = np.zeros_like(areas)
  top_pressures = np.zeros(areas.shape[0], dtype=float)
  top_normal_velocities = np.zeros(areas.shape[0], dtype=float)
  centerline_normal_velocities = np.zeros(areas.shape[0], dtype=float)
  global_relative_conservation_residual = float('inf')
  converged = False
  positivity_failure = False
  characteristic_failure = None
  measured_states = None
  for iteration in range(request.max_pseudo_iterations + 1):
    try:
      (
        residual,
        wave_sums,
        top_pressures,
        top_normal_velocities,
        centerline_normal_velocities,
        global_relative_conservation_residual,
      ) = _cell_residuals(
        states,
        points,
        corners,
        areas,
        request.mixed_regime_request.control_section.points_m,
        request.mixed_regime_request.control_section.samples,
        request.mixed_regime_request.ambient_pressure_Pa,
        request.free_boundary_pressure_profile_Pa,
        request.outlet_static_pressure_Pa,
        request.outlet_boundary_mode,
        gamma,
        request.reference_total_temperature_K,
        request.gas_constant_J_kgK,
        request.inlet_boundary_mode,
        request.free_boundary_flux_mode,
        request.centerline_flux_mode,
        request.free_boundary_conservative_state_profile,
        request.free_boundary_conservative_flux_profile,
        inlet_override_states,
        request.entropy_closure_profile,
        coupled_request=request,
        attempted_field_states=states,
      )
    except (_SubsonicCharacteristicInletFailure, _OutletCharacteristicBoundaryFailure) as error:
      if measured_states is None:
        raise
      ####
      characteristic_failure = error
      states = measured_states
      break
    ####
    measured_states = states
    normalised = _normalise_residuals(
      states,
      residual,
      corners,
      gamma,
      request.gas_constant_J_kgK,
    )
    maximum_residual = float(np.max(normalised[..., 4]))
    if not isfinite(maximum_residual) or not isfinite(
      global_relative_conservation_residual
    ):
      raise FloatingPointError('non-finite conservative residual')
    ####
    # History counts pseudo-time iterations, excluding the final audit.
    if iteration < request.max_pseudo_iterations:
      residual_history.append(maximum_residual)
    ####
    if (
      maximum_residual <= request.euler_residual_tolerance
      and global_relative_conservation_residual
      <= request.euler_residual_tolerance
    ):
      converged = True
      break
    ####
    if iteration == request.max_pseudo_iterations:
      break
    ####
    candidate = states.copy()
    for index in np.ndindex(areas.shape):
      dt = request.cfl_number * areas[index] / max(wave_sums[index], 1.0e-12)
      delta = -dt / areas[index] * residual[index]
      relaxation = 0.8
      accepted = False
      while relaxation >= 1.0e-4:
        trial = states[index] + relaxation * delta
        try:
          _primitive_from_conservative(
            trial,
            gamma,
            request.gas_constant_J_kgK,
          )
        except (FloatingPointError, ValueError):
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
    states = candidate
  ####
  return (
    states,
    residual_history,
    converged,
    positivity_failure,
    top_pressures,
    top_normal_velocities,
    centerline_normal_velocities,
    residual,
    global_relative_conservation_residual,
    characteristic_failure,
  )
####


def solve_reflected_domain_coupled_euler_free_boundary(
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest,
) -> MocReflectedDomainCoupledEulerFreeBoundaryResult:
  """Solve the bounded constant-gamma coupled Euler/free-boundary tranche."""

  if not isinstance(
    request,
    MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  ):
    return _failure(
      MocReflectedDomainCoupledEulerFreeBoundaryStatus.INVALID_INPUT,
      'request must be a '
      'MocReflectedDomainCoupledEulerFreeBoundaryRequest',
      None,
    )
  ####
  try:
    x_start, lower_ordinate, inlet_height, gamma = _validate_control_request(
      request
    )
  except RuntimeError as error:
    return _failure(
      MocReflectedDomainCoupledEulerFreeBoundaryStatus.UPSTREAM_CLOSURE_FAILURE,
      str(error),
      request,
    )
  except ArithmeticError as error:
    return _failure(
      MocReflectedDomainCoupledEulerFreeBoundaryStatus.NONUNIFORM_GAMMA,
      str(error),
      request,
    )
  except (TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainCoupledEulerFreeBoundaryStatus.CONTROL_SECTION_FAILURE,
      str(error),
      request,
    )
  ####
  if request.inlet_boundary_mode is (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_SOURCE_EXPANSION_FAN_PROFILE
  ):
    try:
      x_start, lower_ordinate, upper_ordinate, _ = (
        _source_expansion_fan_inlet_result_fields(
          request.source_expansion_fan_inlet_result,
          request.mixed_regime_request,
          request.reference_total_temperature_K,
          request.gas_constant_J_kgK,
          request.transverse_cell_count,
        )
      )
      inlet_height = upper_ordinate - lower_ordinate
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_SOURCE_EXPANSION_FAN_PROFILE_FAILURE,
        f'source-expansion-fan inlet frame failed validation: {error}',
        request,
      )
    ####
  ####
  moving_mixed_regime_mode = request.inlet_boundary_mode in (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_MOVING_MIXED_REGIME_SUBSONIC_FIELD,
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_MOVING_MIXED_REGIME_TWO_SIDED_FIELD,
  )
  if moving_mixed_regime_mode:
    moving_interface = request.moving_mixed_regime_interface
    assert moving_interface is not None
    interface_request = moving_interface.request
    x_tolerance = max(1.0e-10, 1.0e-8 * max(abs(x_start), 1.0))
    if interface_request.cross_section_x_m <= x_start + x_tolerance:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_MOVING_MIXED_REGIME_FIELD_FAILURE,
        'moving mixed-regime cross-section must start strictly downstream of '
        'the upstream control section',
        request,
      )
    ####
    x_start = interface_request.cross_section_x_m
    lower_ordinate = interface_request.lower_y_m
    inlet_height = interface_request.upper_y_m - lower_ordinate
  ####
  solver_owned_placement = (
    request.transonic_shock_interface_field_placement
    if request.inlet_boundary_mode
    is MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_INTERIOR_SHOCK_INTERFACE_PROFILE
    else None
  )
  effective_profile = request.transonic_shock_interface_profile
  physical_field_continuation = request.physical_field_continuation_profile
  physical_field_shock_front_condition = (
    request.physical_field_shock_front_condition
  )
  physical_field_for_initialization: Any | None = None
  if solver_owned_placement is not None:
    try:
      from exhaust_plume.validation.moc_transonic_interface import (
        measure_moc_transonic_shock_interface_field_placement,
      )

      placement_audit = measure_moc_transonic_shock_interface_field_placement(
        solver_owned_placement
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError):
      placement_audit = None
    ####
    if (
      not solver_owned_placement.converged
      or placement_audit is None
      or not placement_audit.converged
      or not placement_audit.full_field_cross_section_verified
      or solver_owned_placement.profile is None
    ):
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_SHOCK_INTERFACE_PLACEMENT_FAILURE,
        'solver-owned interior shock-interface placement must pass its '
        'independent field/profile audit and span the complete retained '
        'field cross-section before coupled free-boundary consumption',
        request,
      )
    ####
    effective_profile = solver_owned_placement.profile
  ####
  if request.inlet_boundary_mode in (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_CONTINUATION_PROFILE,
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_PRESSURE_FREE_BOUNDARY,
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY,
  ):
    if (
      physical_field_continuation is None
      or not physical_field_continuation.converged
      or physical_field_continuation.profile is None
      or physical_field_shock_front_condition is None
    ):
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_PHYSICAL_FIELD_SHOCK_FRONT_CONDITION_FAILURE,
        'solver-owned physical-field continuation requires a converged exact '
        'shock-front condition before coupled free-boundary consumption',
        request,
      )
    ####
    try:
      from exhaust_plume.validation.moc_physical_field_shock_front import (
        measure_moc_physical_field_shock_front_condition,
      )

      shock_front_audit = measure_moc_physical_field_shock_front_condition(
        physical_field_shock_front_condition
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError):
      shock_front_audit = None
    ####
    if (
      not physical_field_shock_front_condition.converged
      or shock_front_audit is None
      or not shock_front_audit.converged
      or physical_field_shock_front_condition.continuation_profile
      != physical_field_continuation
      or physical_field_shock_front_condition.coupled_inlet_profile is None
      or not physical_field_shock_front_condition.coupled_inlet_profile_verified
    ):
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_PHYSICAL_FIELD_SHOCK_FRONT_CONDITION_FAILURE,
        'solver-owned physical-field shock-front condition failed its '
        'independent audit or does not retain the exact continuation result',
        request,
      )
    ####
    continuation_profile = physical_field_continuation.profile
    coupled_inlet_profile = physical_field_shock_front_condition.coupled_inlet_profile
    if continuation_profile is None or coupled_inlet_profile is None:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_PHYSICAL_FIELD_SHOCK_FRONT_CONDITION_FAILURE,
        'solver-owned physical-field shock-front condition retained no '
        'complete coupled inlet profile',
        request,
      )
    ####
    physical_field_for_initialization = physical_field_shock_front_condition.field
    if (
      physical_field_for_initialization is None
      or not physical_field_for_initialization.state_sampling_available
    ):
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_PHYSICAL_FIELD_CONTINUATION_FAILURE,
        'solver-owned physical-field continuation requires the retained exact '
        'field to expose a complete bounded state sampler',
        request,
      )
    ####
    x_tolerance = max(1.0e-10, 1.0e-8 * max(abs(x_start), 1.0))
    if continuation_profile.cross_section_x_m <= x_start + x_tolerance:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_PHYSICAL_FIELD_CONTINUATION_FAILURE,
        'solver-owned physical-field continuation must start strictly '
        'downstream of the upstream control section',
        request,
      )
    ####
    x_start = coupled_inlet_profile.cross_section_x_m
    lower_ordinate = coupled_inlet_profile.lower_ordinate_m
    inlet_height = (
      coupled_inlet_profile.upper_ordinate_m - lower_ordinate
    )
  ####
  if request.inlet_boundary_mode in (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .AUDITED_INTERIOR_SHOCK_INTERFACE_PROFILE,
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_INTERIOR_SHOCK_INTERFACE_PROFILE,
  ):
    profile = effective_profile
    if profile is None:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_SHOCK_INTERFACE_PROFILE_FAILURE,
        'interior shock-interface-profile mode requires a retained profile',
        request,
      )
    ####
    x_tolerance = max(1.0e-10, 1.0e-8 * max(abs(x_start), 1.0))
    if profile.cross_section_x_m <= x_start + x_tolerance:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_SHOCK_INTERFACE_PROFILE_FAILURE,
        'interior shock-interface profile must start strictly downstream of '
        'the upstream control section',
        request,
      )
    ####
    x_start = profile.cross_section_x_m
    lower_ordinate = profile.lower_ordinate_m
    inlet_height = profile.upper_ordinate_m - lower_ordinate
  ####
  if request.reference_total_temperature_K <= 0.0:
    return _failure(
      MocReflectedDomainCoupledEulerFreeBoundaryStatus.THERMODYNAMIC_FAILURE,
      'reference total temperature must be positive',
      request,
    )
  ####
  if request.inlet_boundary_mode in (
    MocReflectedDomainCoupledEulerInletBoundaryMode.FULL_STATE_RUSANOV,
    MocReflectedDomainCoupledEulerInletBoundaryMode.SUBSONIC_CHARACTERISTIC,
  ):
    transition = assess_reflected_domain_coupled_euler_transonic_transition(
      request
    )
    transition_audit = measure_moc_transonic_transition(transition)
    frontier_compatibility = (
      assess_reflected_domain_coupled_euler_transonic_frontier_compatibility(
        request,
        transition,
      )
    )
    shock_state_compatibility = (
      assess_reflected_domain_coupled_euler_transonic_shock_state_compatibility(
        request,
        transition,
      )
    )
    control_section_compatibility = (
      assess_reflected_domain_coupled_euler_control_section_compatibility(
        request,
        transition,
      )
    )
    if (
      transition.transition_required
      and frontier_compatibility.status
      is not MocReflectedDomainCoupledEulerTransonicFrontierCompatibilityStatus
      .MATCHED_FRONTIER_STATE
    ):
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .TRANSONIC_FRONTIER_FAILURE,
        'coupled Euler field requires a placed transonic interface, but the '
        'retained global Euler frontier does not contain the scalar required '
        f'upstream state ({frontier_compatibility.status.value}); no field '
        'iteration or lower-fidelity fallback was attempted',
        request,
        subsonic_pressure_budget=(
          assess_reflected_domain_coupled_euler_subsonic_pressure_budget(
            request
          )
        ),
        transonic_transition=transition,
        transonic_transition_audit=transition_audit,
        transonic_frontier_compatibility=frontier_compatibility,
        transonic_shock_state_compatibility=shock_state_compatibility,
        control_section_compatibility=control_section_compatibility,
      )
    ####
  ####
  inlet_override_states: tuple[np.ndarray, ...] | None = None
  transonic_shock_geometry: MocTransonicShockGeometryResult | None = None
  transonic_shock_geometry_audit: MocTransonicShockGeometryAudit | None = None
  transonic_shock_interface: MocTransonicShockInterfaceResult | None = None
  transonic_shock_interface_profile: MocTransonicShockInterfaceProfile | None = None
  physical_field_continuation_result: (
    MocPhysicalFieldContinuationProfileResult | None
  ) = None
  continuation_seed_consumed = False
  moving_mixed_regime_interface: MocMovingMixedRegimeInterfaceResult | None = None
  initial_state_source: str | None = None
  initial_state_field_bound = False
  if request.inlet_boundary_mode is (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_SOURCE_EXPANSION_FAN_PROFILE
  ):
    try:
      inlet_result = request.source_expansion_fan_inlet_result
      assert inlet_result is not None
      inlet_profile_request = inlet_result.request
      inlet_profile = inlet_result.profile
      assert inlet_profile is not None
      from exhaust_plume.validation.moc_global_transonic_expansion_euler_inlet import (
        measure_global_transonic_expansion_euler_inlet,
      )

      inlet_audit = measure_global_transonic_expansion_euler_inlet(
        inlet_profile_request,
        inlet_profile,
      )
      if not inlet_audit.converged:
        raise RuntimeError(
          'source-expansion-fan inlet profile failed independent replay: '
          f'{inlet_audit.message}'
        )
      ####
      inlet_override_states = tuple(
        np.asarray(sample.conservative_state_rho_rhou_rhov_E, dtype=float)
        for sample in inlet_profile.samples
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError, RuntimeError) as error:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_SOURCE_EXPANSION_FAN_PROFILE_FAILURE,
        f'source-expansion-fan inlet profile could not be consumed: {error}',
        request,
      )
    ####
  elif (
    request.inlet_boundary_mode
    is MocReflectedDomainCoupledEulerInletBoundaryMode.SCALAR_NORMAL_SHOCK_BRANCH
  ):
    try:
      (
        inlet_override_states,
        transonic_shock_geometry,
        transonic_shock_geometry_audit,
      ) = _prepare_transonic_branch_inlet(
        request,
        x_start=x_start,
        lower_ordinate=lower_ordinate,
        inlet_height=inlet_height,
      )
    except RuntimeError as error:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus.INLET_SHOCK_BRANCH_FAILURE,
        str(error),
        request,
      )
    ####
  elif (
    request.inlet_boundary_mode
    is MocReflectedDomainCoupledEulerInletBoundaryMode.AUDITED_SHOCK_INTERFACE
  ):
    try:
      inlet_override_states, transonic_shock_interface = (
        _prepare_transonic_interface_inlet(
          request,
          x_start=x_start,
          lower_ordinate=lower_ordinate,
          inlet_height=inlet_height,
        )
      )
    except RuntimeError as error:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus.INLET_SHOCK_INTERFACE_FAILURE,
        str(error),
        request,
      )
    ####
  elif request.inlet_boundary_mode in (
    MocReflectedDomainCoupledEulerInletBoundaryMode.AUDITED_SHOCK_INTERFACE_PROFILE,
    MocReflectedDomainCoupledEulerInletBoundaryMode.AUDITED_INTERIOR_SHOCK_INTERFACE_PROFILE,
    MocReflectedDomainCoupledEulerInletBoundaryMode.SOLVER_OWNED_INTERIOR_SHOCK_INTERFACE_PROFILE,
  ):
    try:
      inlet_override_states, transonic_shock_interface_profile = (
        _prepare_transonic_interface_profile_inlet(
          request,
          x_start=x_start,
          lower_ordinate=lower_ordinate,
          inlet_height=inlet_height,
          profile_override=effective_profile,
        )
      )
    except RuntimeError as error:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_SHOCK_INTERFACE_PROFILE_FAILURE,
        str(error),
        request,
      )
    ####
  elif request.inlet_boundary_mode in (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_CONTINUATION_PROFILE,
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_PRESSURE_FREE_BOUNDARY,
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY,
  ):
    try:
      inlet_override_states, physical_field_continuation_result = (
        _prepare_physical_field_continuation_inlet(
          request,
          x_start=x_start,
          lower_ordinate=lower_ordinate,
          inlet_height=inlet_height,
        )
      )
    except RuntimeError as error:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_PHYSICAL_FIELD_CONTINUATION_FAILURE,
        str(error),
        request,
      )
    ####
  elif moving_mixed_regime_mode:
    try:
      inlet_override_states, moving_mixed_regime_interface = (
        _prepare_moving_mixed_regime_inlet(
          request,
          x_start=x_start,
          lower_ordinate=lower_ordinate,
          inlet_height=inlet_height,
        )
      )
    except RuntimeError as error:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_MOVING_MIXED_REGIME_FIELD_FAILURE,
        str(error),
        request,
      )
    ####
  ####
  downstream_length = request.effective_downstream_length_m
  x_stations = np.linspace(
    x_start,
    x_start + downstream_length,
    request.axial_cell_count + 1,
  )
  continuation_seed = request.continuation_initial_state_seed
  if continuation_seed is not None:
    try:
      continuation_seed.validate_for_request(request, inlet_override_states)
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INITIAL_STATE_SEED_FAILURE,
        f'same-fidelity continuation seed is incompatible: {error}',
        request,
      )
    ####
  ####
  try:
    _validate_conservative_state_profile_frame(request, x_stations)
  except (TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainCoupledEulerFreeBoundaryStatus
      .FREE_BOUNDARY_CONSERVATIVE_STATE_FAILURE,
      str(error),
      request,
    )
  ####
  if request.inlet_boundary_mode is (
    MocReflectedDomainCoupledEulerInletBoundaryMode
    .SOLVER_OWNED_PHYSICAL_FIELD_CONTINUATION_PROFILE
  ) and (
    request.free_boundary_pressure_profile_Pa is None
    or request.free_boundary_geometry_profile_y_m is None
  ) and request.upstream_state_equation is None:
    pressure_x_stations = 0.5 * (x_stations[:-1] + x_stations[1:])
    neighbor_pressures: tuple[float, ...] | None = None
    neighbor_geometry: tuple[float, ...] | None = None
    kinematic_update_mode = request.free_boundary_update_mode is (
      MocReflectedDomainCoupledEulerFreeBoundaryUpdateMode.KINEMATIC_STREAMLINE
    )
    try:
      if request.free_boundary_pressure_profile_Pa is None:
        neighbor_pressures, _ = _derive_physical_field_neighbor_profiles(
          request,
          pressure_x_stations,
          lower_ordinate=lower_ordinate,
        )
      ####
      if request.free_boundary_geometry_profile_y_m is None and not kinematic_update_mode:
        _, neighbor_geometry = _derive_physical_field_neighbor_profiles(
          request,
          x_stations,
          lower_ordinate=lower_ordinate,
        )
      ####
    except RuntimeError as error:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_PHYSICAL_FIELD_SHOCK_FRONT_CONDITION_FAILURE,
        str(error),
        request,
      )
    ####
    request_updates: dict[str, Any] = {}
    if request.free_boundary_pressure_profile_Pa is None:
      assert neighbor_pressures is not None
      request_updates.update(
        free_boundary_pressure_profile_Pa=neighbor_pressures,
        free_boundary_pressure_profile_x_stations_m=tuple(
          float(value) for value in pressure_x_stations
        ),
        free_boundary_pressure_profile_source=(
          PHYSICAL_FIELD_AMBIENT_NEIGHBOR_PRESSURE_PROFILE_SOURCE
        ),
      )
    ####
    if request.free_boundary_geometry_profile_y_m is None and neighbor_geometry is not None:
      assert neighbor_geometry is not None
      request_updates.update(
        free_boundary_geometry_profile_y_m=neighbor_geometry,
        free_boundary_geometry_profile_x_stations_m=tuple(
          float(value) for value in x_stations
        ),
        free_boundary_geometry_profile_source=(
          PHYSICAL_FIELD_AMBIENT_NEIGHBOR_GEOMETRY_PROFILE_SOURCE
        ),
        free_boundary_geometry_profile_lower_ordinate_m=lower_ordinate,
      )
    ####
    request = replace(request, **request_updates)
  ####
  if request.free_boundary_pressure_profile_x_stations_m is not None:
    expected_profile_x = 0.5 * (x_stations[:-1] + x_stations[1:])
    supplied_profile_x = np.asarray(
      request.free_boundary_pressure_profile_x_stations_m,
      dtype=float,
    )
    if not np.allclose(
      supplied_profile_x,
      expected_profile_x,
      rtol=1.0e-9,
      atol=1.0e-10,
    ):
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus.CONTROL_SECTION_FAILURE,
        'free-boundary pressure profile coordinates must match the coupled '
        'cell-column centers; no spatial regridding or extrapolation was used',
        request,
      )
    ####
  ####
  geometry_targets = _free_boundary_geometry_targets(request)
  if request.free_boundary_geometry_profile_lower_ordinate_m is not None:
    if not np.isclose(
      request.free_boundary_geometry_profile_lower_ordinate_m,
      lower_ordinate,
      rtol=1.0e-9,
      atol=1.0e-10,
    ):
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus.CONTROL_SECTION_FAILURE,
        'free-boundary geometry profile lower ordinate must match the '
        'coupled-field inlet frame; no frame translation was inferred',
        request,
      )
    ####
  ####
  if request.free_boundary_geometry_profile_x_stations_m is not None:
    supplied_geometry_x = np.asarray(
      request.free_boundary_geometry_profile_x_stations_m,
      dtype=float,
    )
    if not np.allclose(
      supplied_geometry_x,
      x_stations,
      rtol=1.0e-9,
      atol=1.0e-10,
    ):
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus.CONTROL_SECTION_FAILURE,
        'free-boundary geometry profile coordinates must match the coupled '
        'boundary nodes; no spatial regridding or extrapolation was used',
        request,
      )
    ####
    if geometry_targets is None or len(geometry_targets) != len(x_stations):
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus.CONTROL_SECTION_FAILURE,
        'free-boundary geometry profile must retain one ordinate per coupled '
        'boundary node',
        request,
      )
    ####
    if np.any(geometry_targets <= lower_ordinate):
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus.CONTROL_SECTION_FAILURE,
        'free-boundary geometry profile must remain strictly above the '
        'centerline ordinate',
        request,
      )
    ####
    geometry_inlet_height = float(geometry_targets[0] - lower_ordinate)
    if not np.isclose(
      geometry_inlet_height,
      inlet_height,
      rtol=1.0e-9,
      atol=max(1.0e-10, request.shape_convergence_tolerance),
    ):
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus.CONTROL_SECTION_FAILURE,
        'free-boundary geometry profile inlet ordinate must match the exact '
        'coupled-field inlet section; no inlet seam correction was inferred',
        request,
      )
    ####
  ####
  pressure_targets = _free_boundary_pressure_targets(request)
  # An interior shock-interface profile starts a new downstream field at the
  # retained cross-section.  The upstream mixed-regime reference's outlet
  # height belongs to its own control-section origin and may be unrelated to
  # the profile height.  Reusing it here can collapse the first mesh column
  # before any Euler iteration has run.  Preserve the exact handoff geometry
  # for the first downstream boundary instead.
  initial_boundary_height = (
    inlet_height
    if request.inlet_boundary_mode in (
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .AUDITED_INTERIOR_SHOCK_INTERFACE_PROFILE,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_INTERIOR_SHOCK_INTERFACE_PROFILE,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_CONTINUATION_PROFILE,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_PRESSURE_FREE_BOUNDARY,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_MOVING_MIXED_REGIME_SUBSONIC_FIELD,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_MOVING_MIXED_REGIME_TWO_SIDED_FIELD,
      MocReflectedDomainCoupledEulerInletBoundaryMode
      .SOLVER_OWNED_SOURCE_EXPANSION_FAN_PROFILE,
    )
    else request.mixed_regime_request.initial_outlet_height_m
  )
  free_boundary_heights = np.full(
    request.axial_cell_count + 1,
    initial_boundary_height,
    dtype=float,
  )
  free_boundary_heights[0] = inlet_height
  if geometry_targets is not None:
    free_boundary_heights = geometry_targets - lower_ordinate
    free_boundary_heights[0] = inlet_height
  ####
  if continuation_seed is not None:
    try:
      free_boundary_heights = continuation_seed.initial_boundary_heights(
        x_stations
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      return _failure(
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INITIAL_STATE_SEED_FAILURE,
        f'same-fidelity continuation geometry seed is invalid: {error}',
        request,
      )
    ####
  ####
  residual_history: list[float] = []
  shape_residual_history: list[float] = []
  states: np.ndarray | None = None
  centers = np.empty((request.axial_cell_count, request.transverse_cell_count, 2))
  points = np.empty((request.axial_cell_count + 1, request.transverse_cell_count + 1, 2))
  corners = np.empty(
    (request.axial_cell_count, request.transverse_cell_count, 4, 2)
  )
  areas = np.empty((request.axial_cell_count, request.transverse_cell_count))
  final_top_pressures = np.zeros(request.axial_cell_count, dtype=float)
  final_top_normal_velocities = np.zeros(request.axial_cell_count, dtype=float)
  final_centerline_normal_velocities = np.zeros(
    request.axial_cell_count,
    dtype=float,
  )
  final_residual = np.zeros(
    (request.axial_cell_count, request.transverse_cell_count, 4),
    dtype=float,
  )
  final_global_relative_conservation_residual = float('inf')
  pseudo_iteration_count = 0
  entropy_residual = None
  entropy_production_fraction = None
  entropy_closure_total_pressure_residuals: tuple[float, ...] = ()
  entropy_closure_profile_verified = request.entropy_closure_profile is None
  entropy_verified = False
  field_verified = False
  boundary_verified = False
  centerline_verified = False
  converged = False
  status = MocReflectedDomainCoupledEulerFreeBoundaryStatus.RESIDUAL_FAILURE
  message = 'coupled Euler/free-boundary solve reached its iteration limit'
  inlet_characteristic_compatibility = None
  # A new mesh invalidates all previous field and surface measurements.
  measured = False
  for shape_iteration in range(1, request.max_shape_iterations + 1):
    measured = False
    entropy_residual = None
    entropy_production_fraction = None
    entropy_closure_total_pressure_residuals = ()
    entropy_closure_profile_verified = request.entropy_closure_profile is None
    field_verified = boundary_verified = centerline_verified = entropy_verified = False
    try:
      points, corners, areas, centers = _build_mesh(
        x_stations,
        free_boundary_heights,
        lower_ordinate,
        request.transverse_cell_count,
      )
      if states is None:
        if continuation_seed is not None:
          try:
            states = continuation_seed.initial_conservative_states(
              centers,
              free_boundary_heights,
            )
          except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
            raise _ContinuationInitialStateSeedFailure(str(error)) from error
          ####
          initial_state_source = continuation_seed.as_report()['model']
          continuation_seed_consumed = True
        else:
          states = _initial_states(
            centers,
            free_boundary_heights,
            lower_ordinate,
            request.mixed_regime_request.control_section.points_m,
            request.mixed_regime_request.control_section.samples,
            gamma,
            request.reference_total_temperature_K,
            request.gas_constant_J_kgK,
            inlet_override_states,
            physical_field=physical_field_for_initialization,
          )
          if physical_field_for_initialization is not None:
            initial_state_source = PHYSICAL_FIELD_EXACT_INITIAL_STATE_SOURCE
            initial_state_field_bound = True
          ####
        ####
      ####
      (
        states,
        inner_history,
        inner_converged,
        positivity_failure,
        final_top_pressures,
        final_top_normal_velocities,
        final_centerline_normal_velocities,
        final_residual,
        final_global_relative_conservation_residual,
        characteristic_failure,
      ) = _solve_pseudo_time(
        states,
        points,
        corners,
        areas,
        request,
        gamma,
        lower_ordinate,
        inlet_override_states,
      )
      residual_history.extend(inner_history)
      pseudo_iteration_count += len(inner_history)
      measured = True
      if characteristic_failure is not None:
        raise characteristic_failure
      ####
    except FloatingPointError as error:
      status = MocReflectedDomainCoupledEulerFreeBoundaryStatus.POSITIVITY_FAILURE
      message = str(error)
      break
    except _OutletCharacteristicBoundaryFailure as error:
      status = (
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .OUTLET_CHARACTERISTIC_FAILURE
      )
      message = str(error)
      break
    except _PhysicalFieldInitialStateFailure as error:
      status = (
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_PHYSICAL_FIELD_CONTINUATION_FAILURE
      )
      message = str(error)
      break
    except _ContinuationInitialStateSeedFailure as error:
      status = (
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INITIAL_STATE_SEED_FAILURE
      )
      message = str(error)
      break
    except _SubsonicCharacteristicInletFailure as error:
      status = (
        MocReflectedDomainCoupledEulerFreeBoundaryStatus
        .INLET_CHARACTERISTIC_FAILURE
      )
      inlet_characteristic_compatibility = error.compatibility
      message = str(error)
      break
    except RuntimeError as error:
      status = MocReflectedDomainCoupledEulerFreeBoundaryStatus.INLET_CHARACTERISTIC_FAILURE
      message = str(error)
      break
    except (ArithmeticError, TypeError, ValueError) as error:
      status = MocReflectedDomainCoupledEulerFreeBoundaryStatus.MESH_FAILURE
      message = str(error)
      break
    ####
    if positivity_failure:
      status = MocReflectedDomainCoupledEulerFreeBoundaryStatus.POSITIVITY_FAILURE
      message = 'pseudo-time update could not retain positive density and pressure'
      break
    ####
    normalised = _normalise_residuals(
      states,
      final_residual,
      corners,
      gamma,
      request.gas_constant_J_kgK,
    )
    maximum_final_cell_residual = float(np.max(normalised[..., 4]))
    field_verified = bool(
      inner_converged
      and maximum_final_cell_residual <= request.euler_residual_tolerance
      and final_global_relative_conservation_residual
      <= request.euler_residual_tolerance
    )
    new_heights = free_boundary_heights.copy()
    new_heights[0] = inlet_height
    dx = downstream_length / request.axial_cell_count
    for i in range(request.axial_cell_count):
      top_cell = states[i, request.transverse_cell_count - 1]
      _rho, u, v, pressure, _temperature, _sound_speed = (
        _primitive_from_conservative(top_cell, gamma, request.gas_constant_J_kgK)
      )
      pressure_error = (
        pressure - pressure_targets[i]
      ) / max(pressure, pressure_targets[i])
      flow_slope = 0.0 if abs(u) <= 1.0e-12 else v / u
      target_slope = _free_boundary_target_slope(
        request,
        flow_slope=flow_slope,
        pressure_error=pressure_error,
      )
      target_height = new_heights[i] + dx * target_slope
      lower_bound = max(0.20 * inlet_height, 1.0e-8)
      upper_bound = 5.0 * max(inlet_height, request.mixed_regime_request.initial_outlet_height_m)
      target_height = float(np.clip(target_height, lower_bound, upper_bound))
      new_heights[i + 1] = (
        (1.0 - request.shape_relaxation) * free_boundary_heights[i + 1]
        + request.shape_relaxation * target_height
      )
    ####
    if geometry_targets is not None:
      # A retained geometry profile is an explicit boundary condition, not a
      # diagnostic displacement.  Consume the exact aligned ordinates after
      # the local pressure/tangency predictor has been evaluated so the
      # residual report still exposes the cost of replacing that predictor.
      new_heights[1:] = geometry_targets[1:] - lower_ordinate
    ####
    shape_residual = float(np.max(np.abs(new_heights - free_boundary_heights)))
    shape_residual_history.append(shape_residual)
    speeds = np.sqrt(
      np.asarray([_primitive_from_conservative(state, gamma, request.gas_constant_J_kgK)[1] for state in states.reshape((-1, 4))]) ** 2
      + np.asarray([_primitive_from_conservative(state, gamma, request.gas_constant_J_kgK)[2] for state in states.reshape((-1, 4))]) ** 2
    )
    maximum_speed = max(float(np.max(speeds)), 1.0e-12)
    normal_fraction = float(np.max(np.abs(final_top_normal_velocities))) / maximum_speed
    conservative_flux_boundary = (
      request.free_boundary_conservative_flux_profile is not None
    )
    boundary_verified = bool(
      conservative_flux_boundary
      or (
        np.all(
          np.abs(final_top_pressures - pressure_targets)
          <= request.free_boundary_pressure_tolerance_fraction * pressure_targets
        )
        and normal_fraction
        <= request.free_boundary_normal_velocity_tolerance_fraction
      )
    )
    centerline_fraction = (
      float(np.max(np.abs(final_centerline_normal_velocities))) / maximum_speed
    )
    centerline_verified = bool(
      centerline_fraction
      <= request.centerline_normal_velocity_tolerance_fraction
    )
    inlet_states = (
      inlet_override_states
      if inlet_override_states is not None
      else _inlet_states(
        request.mixed_regime_request.control_section.points_m,
        request.mixed_regime_request.control_section.samples,
        gamma,
        request.reference_total_temperature_K,
        request.gas_constant_J_kgK,
      )
    )
    (
      entropy_residual,
      entropy_production_fraction,
      entropy_verified,
    ) = _entropy_diagnostics(
      states,
      inlet_states,
      gamma,
      request.gas_constant_J_kgK,
    )
    (
      entropy_closure_total_pressure_residuals,
      entropy_closure_profile_verified,
    ) = _entropy_closure_diagnostics(
      states,
      request,
      centers,
      gamma,
      request.gas_constant_J_kgK,
    )
    if (
      field_verified
      and boundary_verified
      and centerline_verified
      and entropy_verified
      and entropy_closure_profile_verified
      and shape_residual <= request.shape_convergence_tolerance
    ):
      status = (
        MocReflectedDomainCoupledEulerFreeBoundaryStatus.CONVERGED_LOCAL_PHYSICAL_CLOSURE
      )
      message = (
        (
          'local coupled Euler residual, frame-locked conservative interface '
          'flux, centerline normal-velocity, and entropy checks converged; '
          'pressure/tangency remain diagnostic for this fixed-flux handoff; '
          'promotion remains blocked'
        )
        if conservative_flux_boundary
        else (
          'local coupled Euler/free-boundary residual, pressure, tangency, and '
          'centerline normal-velocity and entropy checks converged; promotion '
          'remains blocked'
        )
      )
      converged = True
      break
    ####
    if shape_iteration < request.max_shape_iterations:
      free_boundary_heights = new_heights
    ####
  ####
  if states is None or not measured:
    # Neither target pressures nor all-zero residuals are measured data.
    # Keep the failure type even when the first cell evaluation aborts.
    return replace(
      _failure(status, message, request),
      inlet_characteristic_compatibility=inlet_characteristic_compatibility,
    )
  ####
  if not converged and status is MocReflectedDomainCoupledEulerFreeBoundaryStatus.RESIDUAL_FAILURE:
    if not field_verified:
      status = MocReflectedDomainCoupledEulerFreeBoundaryStatus.RESIDUAL_FAILURE
      if (
        maximum_final_cell_residual <= request.euler_residual_tolerance
        and final_global_relative_conservation_residual
        > request.euler_residual_tolerance
      ):
        message = (
          'integrated boundary-flux-plus-source conservation tolerance was '
          'not reached'
        )
      else:
        message = (
          'coupled Euler conservative residual tolerance was not reached'
        )
      ####
    elif not boundary_verified:
      status = MocReflectedDomainCoupledEulerFreeBoundaryStatus.FREE_BOUNDARY_FAILURE
      message = 'free-boundary pressure or tangency tolerance was not reached'
    elif not centerline_verified:
      status = MocReflectedDomainCoupledEulerFreeBoundaryStatus.CENTERLINE_FAILURE
      message = 'centerline normal-velocity tolerance was not reached'
    else:
      status = MocReflectedDomainCoupledEulerFreeBoundaryStatus.SOLVER_FAILURE
    ####
  ####
  residual_channels = _normalise_residuals(
    states,
    final_residual,
    corners,
    gamma,
    request.gas_constant_J_kgK,
  )
  signed_residual_channels = _normalise_residuals(
    states,
    final_residual,
    corners,
    gamma,
    request.gas_constant_J_kgK,
    signed=True,
  )
  return _result_from_field(
    status,
    request,
    message,
    x_stations,
    lower_ordinate,
    free_boundary_heights,
    states,
    centers,
    corners,
    residual_channels,
    signed_residual_channels,
    residual_history,
    shape_residual_history,
    final_top_pressures,
    final_top_normal_velocities,
    final_centerline_normal_velocities,
    len(shape_residual_history),
    pseudo_iteration_count,
    gamma,
    request.gas_constant_J_kgK,
    entropy_residual,
    entropy_production_fraction,
    entropy_closure_total_pressure_residuals,
    entropy_closure_profile_verified,
    entropy_verified,
    field_verified,
    boundary_verified,
    centerline_verified,
    inlet_override_states,
    transonic_shock_geometry,
    transonic_shock_geometry_audit,
    transonic_shock_interface,
    transonic_shock_interface_profile,
    solver_owned_placement,
    physical_field_continuation_result,
    request.physical_field_shock_front_condition,
    moving_mixed_regime_interface,
    initial_state_source=initial_state_source,
    initial_state_field_bound=initial_state_field_bound,
    continuation_initial_state_seed_consumed=continuation_seed_consumed,
    inlet_characteristic_compatibility=(
      inlet_characteristic_compatibility
    ),
  )
####
