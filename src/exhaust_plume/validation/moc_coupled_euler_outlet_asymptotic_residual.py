"""Independent terminal-plane diagnostics for the research Euler field."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from math import atan2, isclose, isfinite, sqrt

from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocReflectedDomainCoupledEulerFreeBoundaryResult,
)


OUTLET_ASYMPTOTIC_RESIDUAL_SCHEMA = (
  'plume.moc-coupled-euler-outlet-asymptotic-residual@1'
)


@dataclass(frozen=True, slots=True)
class MocCoupledEulerOutletAsymptoticResidual:
  """Replayed terminal cell-center residuals; never an outlet-face claim."""

  source_closure_fingerprint: str
  field_fingerprint: str
  terminal_x_m: float
  terminal_cell_indices: tuple[int, ...]
  terminal_static_pressure_Pa: tuple[float, ...]
  terminal_flow_angle_rad: tuple[float, ...]
  terminal_normal_mach: tuple[float, ...]
  pressure_target_Pa: float | None
  pressure_residual_Pa: tuple[float, ...]
  pressure_relative_residual: tuple[float, ...]
  all_outward_subsonic: bool
  measurement_scope: str = (
    'terminal-cell-center diagnostic; no outlet-face reconstruction'
  )
  global_coupling_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    for name in ('source_closure_fingerprint', 'field_fingerprint'):
      value = str(getattr(self, name))
      if len(value) != 64 or any(
        character not in '0123456789abcdef' for character in value
      ):
        raise ValueError(f'{name} must be a lowercase SHA-256 digest')
      ####
      object.__setattr__(self, name, value)
    ####
    terminal_x = float(self.terminal_x_m)
    if not isfinite(terminal_x):
      raise ValueError('terminal_x_m must be finite')
    ####
    object.__setattr__(self, 'terminal_x_m', terminal_x)
    indices = tuple(int(value) for value in self.terminal_cell_indices)
    if not indices or any(value < 0 for value in indices):
      raise ValueError('terminal_cell_indices must be non-empty and nonnegative')
    ####
    if len(set(indices)) != len(indices):
      raise ValueError('terminal_cell_indices must be unique')
    ####
    object.__setattr__(self, 'terminal_cell_indices', indices)
    for name in (
      'terminal_static_pressure_Pa',
      'terminal_flow_angle_rad',
      'terminal_normal_mach',
      'pressure_residual_Pa',
      'pressure_relative_residual',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if any(not isfinite(value) for value in values):
        raise ValueError(f'{name} must contain only finite values')
      ####
      object.__setattr__(self, name, values)
    ####
    sample_count = len(indices)
    for name in (
      'terminal_static_pressure_Pa',
      'terminal_flow_angle_rad',
      'terminal_normal_mach',
    ):
      if len(getattr(self, name)) != sample_count:
        raise ValueError(f'{name} must align with terminal_cell_indices')
      ####
    ####
    if any(value <= 0.0 for value in self.terminal_static_pressure_Pa):
      raise ValueError('terminal static pressures must be positive')
    ####
    target = self.pressure_target_Pa
    if target is not None:
      target = float(target)
      if not isfinite(target) or target <= 0.0:
        raise ValueError('pressure_target_Pa must be finite and positive')
      ####
      if not (
        len(self.pressure_residual_Pa)
        == len(self.pressure_relative_residual)
        == sample_count
      ):
        raise ValueError('pressure residuals must align with terminal samples')
      ####
      for pressure, residual, relative_residual in zip(
        self.terminal_static_pressure_Pa,
        self.pressure_residual_Pa,
        self.pressure_relative_residual,
        strict=True,
      ):
        expected_residual = pressure - target
        expected_relative_residual = expected_residual / max(abs(target), 1.0)
        if not isclose(
          residual,
          expected_residual,
          rel_tol=1.0e-12,
          abs_tol=1.0e-9,
        ) or not isclose(
          relative_residual,
          expected_relative_residual,
          rel_tol=1.0e-12,
          abs_tol=1.0e-15,
        ):
          raise ValueError(
            'pressure residuals must be derived from terminal pressure and target'
          )
        ####
      ####
      object.__setattr__(self, 'pressure_target_Pa', target)
    elif self.pressure_residual_Pa or self.pressure_relative_residual:
      raise ValueError('pressure residuals require an explicit pressure target')
    ####
    if not isinstance(self.all_outward_subsonic, bool):
      raise TypeError('all_outward_subsonic must be a bool')
    ####
    expected_outward_subsonic = all(
      0.0 < value < 1.0 for value in self.terminal_normal_mach
    )
    if self.all_outward_subsonic != expected_outward_subsonic:
      raise ValueError(
        'all_outward_subsonic must agree with terminal_normal_mach'
      )
    ####
    if self.global_coupling_verified or self.production_claim_allowed:
      raise ValueError('terminal residual diagnostics cannot promote a field')
    ####
    scope = str(self.measurement_scope)
    if scope != 'terminal-cell-center diagnostic; no outlet-face reconstruction':
      raise ValueError('measurement_scope must retain the cell-center limitation')
    ####
    object.__setattr__(self, 'measurement_scope', scope)
  ####

  @property
  def maximum_absolute_flow_angle_rad(self) -> float:
    return max(abs(value) for value in self.terminal_flow_angle_rad)
  ####

  @property
  def maximum_absolute_pressure_residual_Pa(self) -> float | None:
    if self.pressure_target_Pa is None:
      return None
    ####
    return max(abs(value) for value in self.pressure_residual_Pa)
  ####

  @property
  def maximum_absolute_pressure_relative_residual(self) -> float | None:
    if self.pressure_target_Pa is None:
      return None
    ####
    return max(abs(value) for value in self.pressure_relative_residual)
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'schema': OUTLET_ASYMPTOTIC_RESIDUAL_SCHEMA,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'field_fingerprint': self.field_fingerprint,
      'terminal_x_m': self.terminal_x_m,
      'terminal_cell_indices': self.terminal_cell_indices,
      'terminal_static_pressure_Pa': self.terminal_static_pressure_Pa,
      'terminal_flow_angle_rad': self.terminal_flow_angle_rad,
      'terminal_normal_mach': self.terminal_normal_mach,
      'pressure_target_Pa': self.pressure_target_Pa,
      'pressure_residual_Pa': self.pressure_residual_Pa,
      'pressure_relative_residual': self.pressure_relative_residual,
      'maximum_absolute_flow_angle_rad': self.maximum_absolute_flow_angle_rad,
      'maximum_absolute_pressure_residual_Pa': (
        self.maximum_absolute_pressure_residual_Pa
      ),
      'maximum_absolute_pressure_relative_residual': (
        self.maximum_absolute_pressure_relative_residual
      ),
      'all_outward_subsonic': self.all_outward_subsonic,
      'measurement_scope': self.measurement_scope,
      'global_coupling_verified': self.global_coupling_verified,
      'production_claim_allowed': self.production_claim_allowed,
    }
  ####
####


def measure_moc_coupled_euler_outlet_asymptotic_residual(
  candidate: MocReflectedDomainCoupledEulerFreeBoundaryResult,
) -> MocCoupledEulerOutletAsymptoticResidual:
  """Recompute terminal-cell pressure and flow-angle diagnostics.

  The terminal pressure is compared with an explicit outlet target when one
  was requested.  The flow angle is measured against the proposed far-field
  zero-angle limit.  Neither value is reconstructed at the outlet face or
  used as a convergence or promotion condition.
  """

  if not isinstance(candidate, MocReflectedDomainCoupledEulerFreeBoundaryResult):
    raise TypeError(
      'candidate must be a MocReflectedDomainCoupledEulerFreeBoundaryResult'
    )
  ####
  if not candidate.converged or candidate.request is None:
    raise ValueError('candidate must retain a converged field and exact request')
  ####
  request = candidate.request
  axial_count = request.axial_cell_count
  transverse_count = request.transverse_cell_count
  expected_count = axial_count * transverse_count
  if not (
    len(candidate.cell_centers_m)
    == len(candidate.conservative_states_by_cell)
    == expected_count
  ):
    raise ValueError('candidate cell centers and states must match its mesh')
  ####
  samples = request.mixed_regime_request.control_section.samples
  gammas = tuple(float(sample.gamma) for sample in samples)
  if not gammas or any(not isfinite(value) or value <= 1.0 for value in gammas):
    raise ValueError('candidate control section must retain physical gamma')
  ####
  gamma = gammas[0]
  if any(abs(value - gamma) > 1.0e-10 for value in gammas[1:]):
    raise ValueError('candidate control section must have uniform gamma')
  ####
  raw_coordinates = tuple(candidate.cell_centers_m)
  if any(len(point) != 2 for point in raw_coordinates):
    raise ValueError('candidate cell centers must be planar points')
  ####
  coordinates = tuple(
    (float(point[0]), float(point[1])) for point in raw_coordinates
  )
  if any(
    any(not isfinite(value) for value in point)
    for point in coordinates
  ):
    raise ValueError('candidate cell centers must be finite planar points')
  ####
  terminal_x = max(point[0] for point in coordinates)
  x_tolerance = max(1.0e-10, 1.0e-10 * max(abs(terminal_x), 1.0))
  terminal_indices = tuple(
    index
    for index, point in enumerate(coordinates)
    if abs(point[0] - terminal_x) <= x_tolerance
  )
  if len(terminal_indices) != transverse_count:
    raise ValueError('terminal cell-center frame does not match transverse mesh')
  ####
  pressures: list[float] = []
  angles: list[float] = []
  normal_mach: list[float] = []
  for index in terminal_indices:
    state = tuple(
      float(value) for value in candidate.conservative_states_by_cell[index]
    )
    if len(state) != 4 or any(not isfinite(value) for value in state):
      raise ValueError('terminal conservative states must be finite 4-vectors')
    ####
    density, momentum_x, momentum_y, total_energy = state
    if density <= 0.0:
      raise ValueError('terminal conservative state density must be positive')
    ####
    velocity_u = momentum_x / density
    velocity_v = momentum_y / density
    pressure = (gamma - 1.0) * (
      total_energy
      - 0.5 * (momentum_x * momentum_x + momentum_y * momentum_y) / density
    )
    if not isfinite(pressure) or pressure <= 0.0:
      raise ValueError('terminal conservative state pressure must be positive')
    ####
    sound_speed = sqrt(gamma * pressure / density)
    pressures.append(pressure)
    angles.append(atan2(velocity_v, velocity_u))
    normal_mach.append(velocity_u / sound_speed)
  ####
  target = request.outlet_static_pressure_Pa
  pressure_residuals: tuple[float, ...] = ()
  relative_residuals: tuple[float, ...] = ()
  if target is not None:
    pressure_residuals = tuple(value - target for value in pressures)
    relative_residuals = tuple(
      residual / max(abs(target), 1.0) for residual in pressure_residuals
    )
  ####
  field_identity = {
    'source_closure_fingerprint': request.mixed_regime_request.closure_fingerprint,
    'request': request.as_report(),
    'cell_centers_m': coordinates,
    'conservative_states_by_cell': candidate.conservative_states_by_cell,
  }
  field_fingerprint = sha256(
    json.dumps(
      field_identity,
      sort_keys=True,
      separators=(',', ':'),
      default=str,
    ).encode('utf-8')
  ).hexdigest()
  return MocCoupledEulerOutletAsymptoticResidual(
    source_closure_fingerprint=(
      request.mixed_regime_request.closure_fingerprint
    ),
    field_fingerprint=field_fingerprint,
    terminal_x_m=terminal_x,
    terminal_cell_indices=terminal_indices,
    terminal_static_pressure_Pa=tuple(pressures),
    terminal_flow_angle_rad=tuple(angles),
    terminal_normal_mach=tuple(normal_mach),
    pressure_target_Pa=target,
    pressure_residual_Pa=pressure_residuals,
    pressure_relative_residual=relative_residuals,
    all_outward_subsonic=all(0.0 < value < 1.0 for value in normal_mach),
  )
####
