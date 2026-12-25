"""Same-fidelity initial guesses for extending a coupled Euler field.

The seed reuses a locally converged coupled Euler field only to initialize a
longer solve. It does not supply boundary data, replace the exact MOC inlet
profile, or contribute to the new solve's residual evidence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import json
from math import isfinite
from typing import Any

import numpy as np


_AMBIENT_PHYSICAL_FIELD_MODE = (
  'SOLVER_OWNED_PHYSICAL_FIELD_AMBIENT_PRESSURE_FREE_BOUNDARY'
)
_SOURCE_EXPANSION_FAN_MODE = 'SOLVER_OWNED_SOURCE_EXPANSION_FAN_PROFILE'
_SEED_SOURCE = 'same-fidelity-coupled-euler-restart-initial-guess-v1'


def _fingerprint(payload: Any) -> str:
  encoded = json.dumps(
    payload,
    sort_keys=True,
    separators=(',', ':'),
    allow_nan=False,
  ).encode('utf-8')
  return sha256(encoded).hexdigest()
####


def _report_fingerprint(value: Any) -> str:
  if value is None:
    return _fingerprint(None)
  ####
  report = getattr(value, 'as_report', None)
  if not callable(report):
    raise TypeError('restart seed lineage values must expose as_report()')
  ####
  return _fingerprint(report())
####


@dataclass(frozen=True, slots=True)
class MocCoupledEulerContinuationInitialStateSeed:
  """Bounded restart data from one converged same-fidelity Euler field."""

  source_closure_fingerprint: str
  source_ambient_pressure_Pa: float
  reference_total_temperature_K: float
  gas_constant_J_kgK: float
  gamma: float
  inlet_boundary_mode: str
  outlet_boundary_mode: str
  outlet_static_pressure_Pa: float | None
  free_boundary_update_mode: str
  free_boundary_flux_mode: str
  centerline_flux_mode: str
  physical_field_profile_fingerprint: str | None
  shock_front_condition_fingerprint: str | None
  source_independent_audit_fingerprint: str
  inlet_x_start_m: float
  lower_ordinate_m: float
  inlet_height_m: float
  x_stations_m: tuple[float, ...]
  free_boundary_points_m: tuple[tuple[float, float], ...]
  cell_centers_m: tuple[tuple[float, float], ...]
  conservative_states_by_cell: tuple[tuple[float, float, float, float], ...]
  inlet_boundary_conservative_states_by_face: tuple[
    tuple[float, float, float, float], ...
  ]
  axial_cell_count: int
  transverse_cell_count: int
  downstream_length_m: float
  source_result_fingerprint: str
  source_expansion_fan_inlet_fingerprint: str | None = None
  source_parent_seed_fingerprint: str | None = None
  _seed_fingerprint: str = field(init=False, repr=False)

  def __post_init__(self) -> None:
    for name in (
      'source_closure_fingerprint',
      'source_independent_audit_fingerprint',
      'source_result_fingerprint',
    ):
      value = str(getattr(self, name))
      if not value:
        raise ValueError(f'{name} must not be empty')
      ####
      object.__setattr__(self, name, value)
    ####
    for name in (
      'physical_field_profile_fingerprint',
      'shock_front_condition_fingerprint',
      'source_expansion_fan_inlet_fingerprint',
    ):
      raw_value = getattr(self, name)
      if raw_value is None:
        continue
      ####
      value = str(raw_value)
      if not value:
        raise ValueError(f'{name} must not be empty when supplied')
      ####
      object.__setattr__(self, name, value)
    ####
    if self.source_parent_seed_fingerprint is not None:
      parent_fingerprint = str(self.source_parent_seed_fingerprint)
      if not parent_fingerprint:
        raise ValueError('source_parent_seed_fingerprint must not be empty')
      ####
      object.__setattr__(
        self,
        'source_parent_seed_fingerprint',
        parent_fingerprint,
      )
    ####
    for name in (
      'source_ambient_pressure_Pa',
      'reference_total_temperature_K',
      'gas_constant_J_kgK',
      'gamma',
      'inlet_x_start_m',
      'lower_ordinate_m',
      'inlet_height_m',
      'downstream_length_m',
    ):
      value = float(getattr(self, name))
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      object.__setattr__(self, name, value)
    ####
    outlet_pressure = self.outlet_static_pressure_Pa
    if outlet_pressure is not None:
      if isinstance(outlet_pressure, bool):
        raise TypeError('outlet_static_pressure_Pa must be numeric or None')
      ####
      outlet_pressure = float(outlet_pressure)
      if not isfinite(outlet_pressure) or outlet_pressure <= 0.0:
        raise ValueError(
          'outlet_static_pressure_Pa must be finite and positive when supplied'
        )
      ####
      object.__setattr__(self, 'outlet_static_pressure_Pa', outlet_pressure)
    ####
    if any(
      getattr(self, name) <= 0.0
      for name in (
        'source_ambient_pressure_Pa',
        'reference_total_temperature_K',
        'gas_constant_J_kgK',
        'inlet_height_m',
        'downstream_length_m',
      )
    ):
      raise ValueError('restart seed thermodynamic and length values must be positive')
    ####
    if self.gamma <= 1.0:
      raise ValueError('restart seed gamma must exceed one')
    ####
    for name in (
      'inlet_boundary_mode',
      'outlet_boundary_mode',
      'free_boundary_update_mode',
      'free_boundary_flux_mode',
      'centerline_flux_mode',
    ):
      value = str(getattr(self, name))
      if not value:
        raise ValueError(f'{name} must not be empty')
      ####
      object.__setattr__(self, name, value)
    ####
    physical_field_mode = self.inlet_boundary_mode == _AMBIENT_PHYSICAL_FIELD_MODE
    source_fan_mode = self.inlet_boundary_mode == _SOURCE_EXPANSION_FAN_MODE
    if not physical_field_mode and not source_fan_mode:
      raise ValueError(
        'restart seed requires a supported solver-owned physical-field or '
        'source-expansion-fan inlet mode'
      )
    ####
    if physical_field_mode and (
      self.physical_field_profile_fingerprint is None
      or self.shock_front_condition_fingerprint is None
      or self.source_expansion_fan_inlet_fingerprint is not None
    ):
      raise ValueError('physical-field restart lineage is incomplete or mixed')
    ####
    if source_fan_mode and (
      self.physical_field_profile_fingerprint is not None
      or self.shock_front_condition_fingerprint is not None
      or self.source_expansion_fan_inlet_fingerprint is None
    ):
      raise ValueError('source-expansion-fan restart lineage is incomplete or mixed')
    ####
    for name in ('axial_cell_count', 'transverse_cell_count'):
      value = getattr(self, name)
      if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f'{name} must be a positive integer')
      ####
    ####
    x_stations = tuple(float(value) for value in self.x_stations_m)
    boundary = tuple(
      (float(point[0]), float(point[1])) for point in self.free_boundary_points_m
    )
    centers = tuple(
      (float(point[0]), float(point[1])) for point in self.cell_centers_m
    )
    states = tuple(
      tuple(float(value) for value in row)
      for row in self.conservative_states_by_cell
    )
    inlet_states = tuple(
      tuple(float(value) for value in row)
      for row in self.inlet_boundary_conservative_states_by_face
    )
    if len(x_stations) != self.axial_cell_count + 1:
      raise ValueError('restart seed stations must match its axial cell count')
    ####
    if len(boundary) != len(x_stations):
      raise ValueError('restart seed boundary must match its axial stations')
    ####
    if len(centers) != self.axial_cell_count * self.transverse_cell_count:
      raise ValueError('restart seed centers must cover every retained cell')
    ####
    if len(states) != len(centers) or any(len(row) != 4 for row in states):
      raise ValueError('restart seed must retain four conservative values per cell')
    ####
    if len(inlet_states) != self.transverse_cell_count or any(
      len(row) != 4 for row in inlet_states
    ):
      raise ValueError('restart seed inlet states must match its transverse mesh')
    ####
    if any(not isfinite(value) for value in x_stations):
      raise ValueError('restart seed stations must be finite')
    ####
    if any(second <= first for first, second in zip(x_stations, x_stations[1:])):
      raise ValueError('restart seed stations must be strictly increasing')
    ####
    if any(
      not all(isfinite(value) for value in point)
      for point in (*boundary, *centers)
    ):
      raise ValueError('restart seed geometry must be finite')
    ####
    if any(point[1] <= self.lower_ordinate_m for point in boundary):
      raise ValueError('restart seed boundary must remain above its lower ordinate')
    ####
    if any(not all(isfinite(value) for value in row) for row in (*states, *inlet_states)):
      raise ValueError('restart seed conservative states must be finite')
    ####
    if any(row[0] <= 0.0 for row in (*states, *inlet_states)):
      raise ValueError('restart seed density must be strictly positive')
    ####
    if abs(x_stations[0] - self.inlet_x_start_m) > 1.0e-9:
      raise ValueError('restart seed inlet x must match its first station')
    ####
    if abs(boundary[0][1] - self.lower_ordinate_m - self.inlet_height_m) > 1.0e-8:
      raise ValueError('restart seed inlet height must match its first boundary point')
    ####
    object.__setattr__(self, 'x_stations_m', x_stations)
    object.__setattr__(self, 'free_boundary_points_m', boundary)
    object.__setattr__(self, 'cell_centers_m', centers)
    object.__setattr__(self, 'conservative_states_by_cell', states)
    object.__setattr__(
      self,
      'inlet_boundary_conservative_states_by_face',
      inlet_states,
    )
    object.__setattr__(
      self,
      '_seed_fingerprint',
      _fingerprint(self._fingerprint_payload()),
    )
  ####

  def _fingerprint_payload(self) -> dict[str, Any]:
    return {
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'source_ambient_pressure_Pa': self.source_ambient_pressure_Pa,
      'reference_total_temperature_K': self.reference_total_temperature_K,
      'gas_constant_J_kgK': self.gas_constant_J_kgK,
      'gamma': self.gamma,
      'inlet_boundary_mode': self.inlet_boundary_mode,
      'outlet_boundary_mode': self.outlet_boundary_mode,
      'outlet_static_pressure_Pa': self.outlet_static_pressure_Pa,
      'free_boundary_update_mode': self.free_boundary_update_mode,
      'free_boundary_flux_mode': self.free_boundary_flux_mode,
      'centerline_flux_mode': self.centerline_flux_mode,
      'physical_field_profile_fingerprint': self.physical_field_profile_fingerprint,
      'shock_front_condition_fingerprint': self.shock_front_condition_fingerprint,
      'source_expansion_fan_inlet_fingerprint': (
        self.source_expansion_fan_inlet_fingerprint
      ),
      'source_independent_audit_fingerprint': (
        self.source_independent_audit_fingerprint
      ),
      'inlet_x_start_m': self.inlet_x_start_m,
      'lower_ordinate_m': self.lower_ordinate_m,
      'inlet_height_m': self.inlet_height_m,
      'x_stations_m': self.x_stations_m,
      'free_boundary_points_m': self.free_boundary_points_m,
      'cell_centers_m': self.cell_centers_m,
      'conservative_states_by_cell': self.conservative_states_by_cell,
      'inlet_boundary_conservative_states_by_face': (
        self.inlet_boundary_conservative_states_by_face
      ),
      'axial_cell_count': self.axial_cell_count,
      'transverse_cell_count': self.transverse_cell_count,
      'downstream_length_m': self.downstream_length_m,
      'source_result_fingerprint': self.source_result_fingerprint,
      'source_parent_seed_fingerprint': self.source_parent_seed_fingerprint,
    }
  ####

  @property
  def fingerprint(self) -> str:
    return self._seed_fingerprint
  ####

  @property
  def axial_spacing_m(self) -> float:
    return self.downstream_length_m / self.axial_cell_count
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': _SEED_SOURCE,
      'fingerprint': self.fingerprint,
      'source_result_fingerprint': self.source_result_fingerprint,
      'source_parent_seed_fingerprint': self.source_parent_seed_fingerprint,
      'source_independent_audit_fingerprint': (
        self.source_independent_audit_fingerprint
      ),
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'inlet_boundary_mode': self.inlet_boundary_mode,
      'source_expansion_fan_inlet_fingerprint': (
        self.source_expansion_fan_inlet_fingerprint
      ),
      'outlet_static_pressure_Pa': self.outlet_static_pressure_Pa,
      'source_cell_count': len(self.conservative_states_by_cell),
      'source_axial_cell_count': self.axial_cell_count,
      'source_transverse_cell_count': self.transverse_cell_count,
      'source_downstream_length_m': self.downstream_length_m,
      'source_axial_spacing_m': self.axial_spacing_m,
      'extension_policy': (
        'same-frame-state-reuse-with-terminal-column-held-only-as-initial-'
        'guess; full target-domain residuals own the new solve'
      ),
      'claim_status': (
        'research-only-initialization-seed; not a boundary condition, solved '
        'field, physical closure, or promotion claim'
      ),
    }
  ####

  def validate_for_request(
    self,
    request: Any,
    inlet_states: tuple[np.ndarray, ...] | None,
  ) -> None:
    """Reject any restart whose source, inlet, gas, or mesh frame changed."""

    mixed = request.mixed_regime_request
    inlet_mode = request.inlet_boundary_mode.name
    if inlet_mode != self.inlet_boundary_mode:
      raise ValueError('restart seed inlet mode does not match')
    ####
    if mixed.closure_fingerprint != self.source_closure_fingerprint:
      raise ValueError('restart seed source closure fingerprint does not match')
    ####
    if float(mixed.ambient_pressure_Pa) != self.source_ambient_pressure_Pa:
      raise ValueError('restart seed ambient pressure does not match')
    ####
    if float(request.reference_total_temperature_K) != self.reference_total_temperature_K:
      raise ValueError('restart seed total temperature does not match')
    ####
    if float(request.gas_constant_J_kgK) != self.gas_constant_J_kgK:
      raise ValueError('restart seed gas constant does not match')
    ####
    if request.free_boundary_update_mode.value != self.free_boundary_update_mode:
      raise ValueError('restart seed free-boundary update law does not match')
    ####
    if request.free_boundary_flux_mode.value != self.free_boundary_flux_mode:
      raise ValueError('restart seed free-boundary flux law does not match')
    ####
    if request.centerline_flux_mode.value != self.centerline_flux_mode:
      raise ValueError('restart seed centerline law does not match')
    ####
    if request.outlet_boundary_mode.value != self.outlet_boundary_mode:
      raise ValueError('restart seed outlet law does not match')
    ####
    if request.outlet_static_pressure_Pa != self.outlet_static_pressure_Pa:
      raise ValueError('restart seed outlet pressure does not match')
    ####
    if inlet_mode == _AMBIENT_PHYSICAL_FIELD_MODE:
      profile = request.physical_field_continuation_profile
      shock_front = request.physical_field_shock_front_condition
      if _report_fingerprint(profile) != self.physical_field_profile_fingerprint:
        raise ValueError('restart seed exact physical-field profile does not match')
      ####
      if _report_fingerprint(shock_front) != self.shock_front_condition_fingerprint:
        raise ValueError('restart seed shock-front condition does not match')
      ####
      inlet_profile = (
        None
        if shock_front is None
        else shock_front.coupled_inlet_profile
      )
      if inlet_profile is None:
        raise ValueError(
          'restart seed requires the exact coupled inlet profile from the '
          'retained shock-front condition'
        )
      ####
    else:
      fan_inlet = request.source_expansion_fan_inlet_result
      if fan_inlet is None or not getattr(fan_inlet, 'converged', False):
        raise ValueError('restart seed requires the exact audited source-fan inlet')
      ####
      if (
        _report_fingerprint(fan_inlet)
        != self.source_expansion_fan_inlet_fingerprint
      ):
        raise ValueError('restart seed exact source-fan inlet does not match')
      ####
      inlet_profile = fan_inlet.profile
      if inlet_profile is None:
        raise ValueError('restart seed source-fan profile is unavailable')
      ####
    ####
    if inlet_states is None:
      raise ValueError('restart seed requires the exact physical-field inlet states')
    ####
    supplied_inlet = np.asarray(inlet_states, dtype=float)
    expected_inlet = np.asarray(
      self.inlet_boundary_conservative_states_by_face,
      dtype=float,
    )
    if supplied_inlet.shape != expected_inlet.shape or not np.array_equal(
      supplied_inlet,
      expected_inlet,
    ):
      raise ValueError('restart seed exact inlet conservative states do not match')
    ####
    if request.transverse_cell_count != self.transverse_cell_count:
      raise ValueError('restart seed transverse cell count does not match')
    ####
    target_length = float(request.effective_downstream_length_m)
    if target_length <= self.downstream_length_m:
      raise ValueError('restart seed must extend to a strictly longer downstream domain')
    ####
    target_dx = target_length / request.axial_cell_count
    if not np.isclose(target_dx, self.axial_spacing_m, rtol=1.0e-10, atol=1.0e-12):
      raise ValueError('restart seed requires unchanged axial spacing; regridding is unsupported')
    ####
    target_x_start = float(inlet_profile.cross_section_x_m)
    target_lower = float(inlet_profile.lower_ordinate_m)
    target_height = float(inlet_profile.upper_ordinate_m - target_lower)
    if not np.isclose(target_x_start, self.inlet_x_start_m, rtol=0.0, atol=1.0e-10):
      raise ValueError('restart seed inlet x frame does not match')
    ####
    if not np.isclose(target_lower, self.lower_ordinate_m, rtol=0.0, atol=1.0e-10):
      raise ValueError('restart seed lower ordinate does not match')
    ####
    if not np.isclose(target_height, self.inlet_height_m, rtol=0.0, atol=1.0e-9):
      raise ValueError('restart seed inlet height does not match')
    ####
    gamma = (
      float(inlet_profile.gamma)
      if hasattr(inlet_profile, 'gamma')
      else float(inlet_profile.samples[0].state.gamma)
    )
    if not np.isclose(gamma, self.gamma, rtol=0.0, atol=1.0e-10):
      raise ValueError('restart seed gas gamma does not match')
    ####
  ####

  def initial_boundary_heights(
    self,
    x_stations_m: tuple[float, ...] | np.ndarray,
  ) -> np.ndarray:
    """Interpolate overlap geometry and extrapolate only an initial guess."""

    target_x = np.asarray(x_stations_m, dtype=float)
    source_x = np.asarray(self.x_stations_m, dtype=float)
    source_height = np.asarray(
      [point[1] - self.lower_ordinate_m for point in self.free_boundary_points_m],
      dtype=float,
    )
    if target_x.ndim != 1 or len(target_x) < len(source_x):
      raise ValueError('restart target must retain the complete source boundary frame')
    ####
    if not np.allclose(target_x[: len(source_x)], source_x, rtol=1.0e-10, atol=1.0e-10):
      raise ValueError('restart target stations must preserve the exact source overlap')
    ####
    heights = np.interp(target_x, source_x, source_height)
    if len(target_x) > len(source_x):
      slope = (source_height[-1] - source_height[-2]) / (
        source_x[-1] - source_x[-2]
      )
      heights[len(source_x) :] = source_height[-1] + slope * (
        target_x[len(source_x) :] - source_x[-1]
      )
    ####
    if not np.all(np.isfinite(heights)) or np.any(heights <= 0.0):
      raise ValueError('restart geometry initial guess is not finite and positive')
    ####
    if not np.isclose(heights[0], self.inlet_height_m, rtol=0.0, atol=1.0e-8):
      raise ValueError('restart geometry changed the exact inlet height')
    ####
    return heights
  ####

  def initial_conservative_states(
    self,
    centers_m: np.ndarray,
    boundary_heights_m: np.ndarray,
  ) -> np.ndarray:
    """Map exact overlap states and a terminal-column guess onto the new grid."""

    centers = np.asarray(centers_m, dtype=float)
    target_heights = np.asarray(boundary_heights_m, dtype=float)
    nx_target, ny_target = centers.shape[:2]
    if centers.ndim != 3 or centers.shape[2] != 2:
      raise ValueError('restart target centers must have shape (Nx, Ny, 2)')
    ####
    if ny_target != self.transverse_cell_count:
      raise ValueError('restart target transverse mesh does not match')
    ####
    if target_heights.shape != (nx_target + 1,):
      raise ValueError('restart target boundary heights do not match its axial mesh')
    ####
    nx_source = self.axial_cell_count
    ny_source = self.transverse_cell_count
    source_centers = np.asarray(self.cell_centers_m, dtype=float).reshape(
      nx_source,
      ny_source,
      2,
    )
    source_states = np.asarray(
      self.conservative_states_by_cell,
      dtype=float,
    ).reshape(nx_source, ny_source, 4)
    source_boundaries = np.asarray(self.free_boundary_points_m, dtype=float)
    source_heights = source_boundaries[:, 1] - self.lower_ordinate_m
    source_column_heights = 0.5 * (source_heights[:-1] + source_heights[1:])
    source_x = source_centers[:, 0, 0]
    if np.any(np.diff(source_x) <= 0.0):
      raise ValueError('restart source cell columns must be strictly ordered')
    ####
    source_eta = (
      source_centers[:, :, 1] - self.lower_ordinate_m
    ) / source_column_heights[:, None]
    if not np.all(np.isfinite(source_eta)) or np.any(np.diff(source_eta, axis=1) <= 0.0):
      raise ValueError('restart source transverse coordinates are not ordered')
    ####
    if np.any(source_eta <= 0.0) or np.any(source_eta >= 1.0):
      raise ValueError('restart source cell centers must lie inside their boundary')
    ####
    target_column_heights = 0.5 * (target_heights[:-1] + target_heights[1:])
    result = np.empty((nx_target, ny_target, 4), dtype=float)
    for i in range(nx_target):
      target_x = float(centers[i, 0, 0])
      right = int(np.searchsorted(source_x, target_x, side='left'))
      if right <= 0:
        left = right = 0
      elif right >= nx_source:
        left = right = nx_source - 1
      else:
        left = right - 1
      ####
      if left == right:
        x_weight = 0.0
      else:
        x_weight = (target_x - source_x[left]) / (source_x[right] - source_x[left])
      ####
      for j in range(ny_target):
        eta = (
          float(centers[i, j, 1]) - self.lower_ordinate_m
        ) / float(target_column_heights[i])
        if not isfinite(eta) or not 0.0 < eta < 1.0:
          raise ValueError('restart target cell center lies outside its boundary')
        ####
        source_left = np.asarray([
          np.interp(eta, source_eta[left], source_states[left, :, component])
          for component in range(4)
        ])
        if left == right:
          state = source_left
        else:
          source_right = np.asarray([
            np.interp(eta, source_eta[right], source_states[right, :, component])
            for component in range(4)
          ])
          state = (1.0 - x_weight) * source_left + x_weight * source_right
        ####
        rho, rho_u, rho_v, energy = state
        if not np.all(np.isfinite(state)) or rho <= 0.0:
          raise ValueError('restart interpolation produced an invalid density')
        ####
        internal_energy = energy - 0.5 * (rho_u * rho_u + rho_v * rho_v) / rho
        if internal_energy <= 0.0:
          raise ValueError('restart interpolation produced a nonphysical conservative state')
        ####
        result[i, j] = state
      ####
    ####
    return result
  ####
####


def build_moc_coupled_euler_continuation_initial_state_seed(
  source_result: Any,
) -> MocCoupledEulerContinuationInitialStateSeed:
  """Create a restart seed from an independently auditable local field."""

  from exhaust_plume.models.moc.coupled_euler_free_boundary import (
    PHYSICAL_FIELD_EXACT_INITIAL_STATE_SOURCE,
    MocCoupledEulerContinuationInitialStateSeed,
    MocReflectedDomainCoupledEulerFreeBoundaryResult,
  )

  if not isinstance(source_result, MocReflectedDomainCoupledEulerFreeBoundaryResult):
    raise TypeError('source_result must be a coupled Euler free-boundary result')
  ####
  if not source_result.local_physical_closure_verified:
    raise ValueError('restart seed requires a locally converged coupled field')
  ####
  request = source_result.request
  if request is None:
    raise ValueError('restart seed source must retain its exact request')
  ####
  inlet_mode = request.inlet_boundary_mode.name
  source_fan_mode = inlet_mode == _SOURCE_EXPANSION_FAN_MODE
  from exhaust_plume.validation.moc_coupled_euler_free_boundary import (
    measure_reflected_domain_coupled_euler_free_boundary,
  )

  try:
    source_audit = measure_reflected_domain_coupled_euler_free_boundary(
      source_result
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    raise ValueError(f'restart seed source independent audit failed: {error}') from error
  ####
  if not (
    source_audit.converged
    and source_audit.local_consistency_verified
    and (
      source_audit.source_expansion_fan_inlet_profile_verified
      if source_fan_mode
      else (
        source_audit.physical_field_continuation_profile_verified
        and source_audit.physical_field_shock_front_condition_verified
      )
    )
  ):
    raise ValueError(
      'restart seed source must pass independent local Euler and exact inlet audits'
    )
  ####
  if source_fan_mode:
    if (
      request.source_expansion_fan_inlet_result is None
      or not source_result.inlet_boundary_states_consumed
    ):
      raise ValueError('restart seed requires the exact consumed source-fan inlet')
    ####
    if (
      request.outlet_static_pressure_Pa is None
      or request.outlet_static_pressure_Pa != request.mixed_regime_request.ambient_pressure_Pa
    ):
      raise ValueError(
        'source-fan restart seed requires the exact ambient outlet pressure'
      )
    ####
  else:
    if not source_result.free_boundary_ambient_pressure_target_consumed:
      raise ValueError('restart seed requires the ambient-pressure free-boundary mode')
    ####
    if not source_result.physical_field_continuation_profile_consumed:
      raise ValueError('restart seed requires the exact physical-field inlet profile')
    ####
    if not source_result.physical_field_shock_front_condition_consumed:
      raise ValueError('restart seed requires the exact shock-front condition')
    ####
  ####
  parent_seed_fingerprint = None
  if source_result.initial_state_field_bound:
    if source_result.continuation_initial_state_seed_consumed:
      raise ValueError('restart seed source reports conflicting initial-state lineage')
    ####
    if source_result.initial_state_source != PHYSICAL_FIELD_EXACT_INITIAL_STATE_SOURCE:
      raise ValueError('restart seed source must retain its exact initial-field binding')
    ####
  elif source_result.continuation_initial_state_seed_consumed:
    parent_seed = request.continuation_initial_state_seed
    if not isinstance(parent_seed, MocCoupledEulerContinuationInitialStateSeed):
      raise ValueError('restart seed source must retain its typed parent seed')
    ####
    if source_result.initial_state_source != parent_seed.as_report()['model']:
      raise ValueError('restart seed source does not match its consumed parent seed')
    ####
    try:
      parent_seed.validate_for_request(
        request,
        source_result.inlet_boundary_conservative_states_by_face,
      )
    except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
      raise ValueError(f'restart seed parent lineage failed validation: {error}') from error
    ####
    parent_seed_fingerprint = parent_seed.fingerprint
  elif (
    source_fan_mode
    and request.source_expansion_fan_inlet_result is not None
    and source_result.inlet_boundary_states_consumed
  ):
    pass
  else:
    raise ValueError(
      'restart seed source must retain its exact MOC initializer or audited parent seed'
    )
  ####
  profile_result = request.physical_field_continuation_profile
  shock_front = request.physical_field_shock_front_condition
  mixed = request.mixed_regime_request
  fan_inlet = request.source_expansion_fan_inlet_result if source_fan_mode else None
  if source_fan_mode:
    if fan_inlet is None or fan_inlet.profile is None:
      raise ValueError('restart seed source-fan inlet profile is unavailable')
    ####
    inlet_profile = fan_inlet.profile
    gamma = float(inlet_profile.samples[0].state.gamma)
  else:
    if profile_result is None or profile_result.profile is None or shock_front is None:
      raise ValueError('restart seed source must retain its physical-field handoff')
    ####
    inlet_profile = shock_front.coupled_inlet_profile
    if inlet_profile is None:
      raise ValueError(
        'restart seed source must retain the exact coupled inlet profile '
        'from its shock-front condition'
      )
    ####
    gamma = float(inlet_profile.gamma)
  ####
  source_payload = {
    'request': request.as_report(),
    'x_stations_m': source_result.x_stations_m,
    'free_boundary_points_m': source_result.free_boundary_points_m,
    'cell_centers_m': source_result.cell_centers_m,
    'conservative_states_by_cell': source_result.conservative_states_by_cell,
    'inlet_boundary_conservative_states_by_face': (
      source_result.inlet_boundary_conservative_states_by_face
    ),
    'source_expansion_fan_inlet_fingerprint': (
      None if fan_inlet is None else _report_fingerprint(fan_inlet)
    ),
    'source_parent_seed_fingerprint': parent_seed_fingerprint,
  }
  return MocCoupledEulerContinuationInitialStateSeed(
    source_closure_fingerprint=str(mixed.closure_fingerprint),
    source_ambient_pressure_Pa=float(mixed.ambient_pressure_Pa),
    reference_total_temperature_K=float(request.reference_total_temperature_K),
    gas_constant_J_kgK=float(request.gas_constant_J_kgK),
    gamma=gamma,
    inlet_boundary_mode=request.inlet_boundary_mode.name,
    outlet_boundary_mode=request.outlet_boundary_mode.value,
    outlet_static_pressure_Pa=request.outlet_static_pressure_Pa,
    free_boundary_update_mode=request.free_boundary_update_mode.value,
    free_boundary_flux_mode=request.free_boundary_flux_mode.value,
    centerline_flux_mode=request.centerline_flux_mode.value,
    physical_field_profile_fingerprint=(
      None if profile_result is None else _report_fingerprint(profile_result)
    ),
    shock_front_condition_fingerprint=(
      None if shock_front is None else _report_fingerprint(shock_front)
    ),
    source_independent_audit_fingerprint=_report_fingerprint(source_audit),
    inlet_x_start_m=float(inlet_profile.cross_section_x_m),
    lower_ordinate_m=float(inlet_profile.lower_ordinate_m),
    inlet_height_m=float(
      inlet_profile.upper_ordinate_m - inlet_profile.lower_ordinate_m
    ),
    x_stations_m=source_result.x_stations_m,
    free_boundary_points_m=source_result.free_boundary_points_m,
    cell_centers_m=source_result.cell_centers_m,
    conservative_states_by_cell=source_result.conservative_states_by_cell,
    inlet_boundary_conservative_states_by_face=(
      source_result.inlet_boundary_conservative_states_by_face
    ),
    axial_cell_count=int(request.axial_cell_count),
    transverse_cell_count=int(request.transverse_cell_count),
    downstream_length_m=float(request.effective_downstream_length_m),
    source_result_fingerprint=_fingerprint(source_payload),
    source_expansion_fan_inlet_fingerprint=(
      None if fan_inlet is None else _report_fingerprint(fan_inlet)
    ),
    source_parent_seed_fingerprint=parent_seed_fingerprint,
  )
####
