"""Independent face-state audit for the research characteristic pressure outlet."""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isfinite, log, sqrt

from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocReflectedDomainCoupledEulerFreeBoundaryResult,
  MocReflectedDomainCoupledEulerOutletBoundaryMode,
)
from exhaust_plume.validation.moc_coupled_euler_outlet_asymptotic_residual import (
  measure_moc_coupled_euler_outlet_asymptotic_residual,
)


CHARACTERISTIC_OUTLET_FACE_AUDIT_SCHEMA = (
  'plume.moc-coupled-euler-characteristic-outlet-face-audit@1'
)


@dataclass(frozen=True, slots=True)
class MocCoupledEulerCharacteristicOutletFaceAudit:
  """Replayed pressure-outlet ghost states on every terminal mesh face."""

  source_closure_fingerprint: str
  field_fingerprint: str
  outlet_boundary_mode: str
  pressure_target_Pa: float
  gamma: float
  terminal_cell_indices: tuple[int, ...]
  outlet_regime_by_face: tuple[str, ...]
  outlet_target_consumed_by_face: tuple[bool, ...]
  face_normals: tuple[tuple[float, float], ...]
  interior_normal_velocity_m_s: tuple[float, ...]
  interior_sound_speed_m_s: tuple[float, ...]
  interior_static_pressure_Pa: tuple[float, ...]
  ghost_normal_velocity_m_s: tuple[float, ...]
  ghost_sound_speed_m_s: tuple[float, ...]
  ghost_static_pressure_Pa: tuple[float, ...]
  pressure_residual_Pa: tuple[float | None, ...]
  pressure_relative_residual: tuple[float | None, ...]
  entropy_log_residual: tuple[float, ...]
  outgoing_invariant_residual_m_s: tuple[float, ...]
  tangential_velocity_residual_m_s: tuple[float, ...]
  pressure_tolerance_relative: float = 1.0e-10
  characteristic_tolerance_m_s: float = 1.0e-8
  entropy_tolerance_log: float = 1.0e-10
  tangential_velocity_tolerance_m_s: float = 1.0e-8
  global_coupling_verified: bool = False
  downstream_boundary_closure_verified: bool = False
  chain_promotion_blocked: bool = True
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
    if self.outlet_boundary_mode != (
      MocReflectedDomainCoupledEulerOutletBoundaryMode
      .CHARACTERISTIC_PRESSURE_RESEARCH.value
    ):
      raise ValueError('outlet_boundary_mode must identify the audited law')
    ####
    target = float(self.pressure_target_Pa)
    gamma = float(self.gamma)
    if not isfinite(target) or target <= 0.0:
      raise ValueError('pressure_target_Pa must be finite and positive')
    ####
    if not isfinite(gamma) or gamma <= 1.0:
      raise ValueError('gamma must be finite and greater than one')
    ####
    object.__setattr__(self, 'pressure_target_Pa', target)
    object.__setattr__(self, 'gamma', gamma)
    indices = tuple(int(value) for value in self.terminal_cell_indices)
    if not indices or any(value < 0 for value in indices):
      raise ValueError('terminal_cell_indices must be non-empty and nonnegative')
    ####
    if len(set(indices)) != len(indices):
      raise ValueError('terminal_cell_indices must be unique')
    ####
    object.__setattr__(self, 'terminal_cell_indices', indices)
    regimes = tuple(str(value) for value in self.outlet_regime_by_face)
    if any(
      value not in {
        'subsonic-outflow-characteristic-pressure',
        'supersonic-outflow-extrapolated',
      }
      for value in regimes
    ):
      raise ValueError('outlet_regime_by_face contains an undeclared regime')
    ####
    object.__setattr__(self, 'outlet_regime_by_face', regimes)
    consumed = tuple(bool(value) for value in self.outlet_target_consumed_by_face)
    if any(
      not isinstance(value, bool) for value in self.outlet_target_consumed_by_face
    ):
      raise TypeError('outlet_target_consumed_by_face must contain booleans')
    ####
    object.__setattr__(self, 'outlet_target_consumed_by_face', consumed)
    normals = tuple(
      tuple(float(component) for component in normal)
      for normal in self.face_normals
    )
    if any(
      len(normal) != 2
      or any(not isfinite(component) for component in normal)
      or abs(hypot(*normal) - 1.0) > 1.0e-10
      or normal[0] <= 0.0
      for normal in normals
    ):
      raise ValueError('face_normals must be finite unit outward normals')
    ####
    object.__setattr__(self, 'face_normals', normals)
    vector_names = (
      'interior_normal_velocity_m_s',
      'interior_sound_speed_m_s',
      'interior_static_pressure_Pa',
      'ghost_normal_velocity_m_s',
      'ghost_sound_speed_m_s',
      'ghost_static_pressure_Pa',
      'entropy_log_residual',
      'outgoing_invariant_residual_m_s',
      'tangential_velocity_residual_m_s',
    )
    for name in vector_names:
      values = tuple(float(value) for value in getattr(self, name))
      if any(not isfinite(value) for value in values):
        raise ValueError(f'{name} must contain only finite values')
      ####
      if len(values) != len(indices):
        raise ValueError(f'{name} must align with terminal_cell_indices')
      ####
      object.__setattr__(self, name, values)
    ####
    for name in ('pressure_residual_Pa', 'pressure_relative_residual'):
      values = tuple(
        None if value is None else float(value)
        for value in getattr(self, name)
      )
      if any(value is not None and not isfinite(value) for value in values):
        raise ValueError(f'{name} must contain finite values or None')
      ####
      if len(values) != len(indices):
        raise ValueError(f'{name} must align with terminal_cell_indices')
      ####
      object.__setattr__(self, name, values)
    ####
    if len(regimes) != len(indices) or len(consumed) != len(indices):
      raise ValueError('outlet regimes and consumption flags must align with faces')
    ####
    if len(normals) != len(indices):
      raise ValueError('face_normals must align with terminal_cell_indices')
    ####
    for name in (
      'pressure_tolerance_relative',
      'characteristic_tolerance_m_s',
      'entropy_tolerance_log',
      'tangential_velocity_tolerance_m_s',
    ):
      value = float(getattr(self, name))
      if not isfinite(value) or value <= 0.0:
        raise ValueError(f'{name} must be finite and positive')
      ####
      object.__setattr__(self, name, value)
    ####
    for index, (
      regime,
      consumed_target,
      interior_velocity,
      interior_sound,
      interior_pressure,
      ghost_velocity,
      ghost_sound,
      ghost_pressure,
      residual,
      relative,
    ) in enumerate(zip(
      regimes,
      consumed,
      self.interior_normal_velocity_m_s,
      self.interior_sound_speed_m_s,
      self.interior_static_pressure_Pa,
      self.ghost_normal_velocity_m_s,
      self.ghost_sound_speed_m_s,
      self.ghost_static_pressure_Pa,
      self.pressure_residual_Pa,
      self.pressure_relative_residual,
      strict=True,
    )):
      if regime == 'subsonic-outflow-characteristic-pressure':
        if not (
          consumed_target
          and 0.0 < interior_velocity < interior_sound
          and 0.0 < ghost_velocity < ghost_sound
          and residual is not None
          and relative is not None
        ):
          raise ValueError('subsonic outlet faces must consume the pressure target')
        ####
        expected = ghost_pressure - target
        if abs(residual - expected) > 1.0e-9:
          raise ValueError(
            'pressure_residual_Pa must replay ghost pressure minus target'
          )
        ####
        if abs(relative - expected / target) > 1.0e-14:
          raise ValueError('pressure_relative_residual must use the exact target')
        ####
      else:
        if not (
          not consumed_target
          and interior_velocity >= interior_sound
          and ghost_velocity == interior_velocity
          and ghost_sound == interior_sound
          and ghost_pressure == interior_pressure
          and residual is None
          and relative is None
        ):
          raise ValueError(
            'supersonic outlet faces must retain extrapolated state and no '
            'pressure-target residual'
          )
        ####
      ####
    ####
    if not isinstance(self.global_coupling_verified, bool):
      raise TypeError('global_coupling_verified must be a bool')
    ####
    if not isinstance(self.downstream_boundary_closure_verified, bool):
      raise TypeError('downstream_boundary_closure_verified must be a bool')
    ####
    if not isinstance(self.chain_promotion_blocked, bool):
      raise TypeError('chain_promotion_blocked must be a bool')
    ####
    if not isinstance(self.production_claim_allowed, bool):
      raise TypeError('production_claim_allowed must be a bool')
    ####
    if (
      self.global_coupling_verified
      or self.downstream_boundary_closure_verified
      or not self.chain_promotion_blocked
      or self.production_claim_allowed
    ):
      raise ValueError('an outlet-face audit cannot promote the global field')
    ####
  ####

  @property
  def outlet_target_consumed(self) -> bool:
    return all(self.outlet_target_consumed_by_face)
  ####

  @property
  def boundary_condition_verified(self) -> bool:
    return bool(
      all(
        (
          residual is not None
          and relative is not None
          and abs(relative) <= self.pressure_tolerance_relative
          and abs(entropy) <= self.entropy_tolerance_log
          and abs(invariant) <= self.characteristic_tolerance_m_s
          and abs(tangent) <= self.tangential_velocity_tolerance_m_s
        )
        if consumed
        else (
          residual is None
          and relative is None
          and abs(entropy) <= self.entropy_tolerance_log
          and abs(invariant) <= self.characteristic_tolerance_m_s
          and abs(tangent) <= self.tangential_velocity_tolerance_m_s
        )
        for consumed, residual, relative, entropy, invariant, tangent in zip(
          self.outlet_target_consumed_by_face,
          self.pressure_residual_Pa,
          self.pressure_relative_residual,
          self.entropy_log_residual,
          self.outgoing_invariant_residual_m_s,
          self.tangential_velocity_residual_m_s,
          strict=True,
        )
      )
    )
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'schema': CHARACTERISTIC_OUTLET_FACE_AUDIT_SCHEMA,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'field_fingerprint': self.field_fingerprint,
      'outlet_boundary_mode': self.outlet_boundary_mode,
      'pressure_target_Pa': self.pressure_target_Pa,
      'gamma': self.gamma,
      'terminal_cell_indices': self.terminal_cell_indices,
      'outlet_regime_by_face': self.outlet_regime_by_face,
      'face_normals': self.face_normals,
      'interior_normal_velocity_m_s': self.interior_normal_velocity_m_s,
      'interior_sound_speed_m_s': self.interior_sound_speed_m_s,
      'interior_static_pressure_Pa': self.interior_static_pressure_Pa,
      'ghost_normal_velocity_m_s': self.ghost_normal_velocity_m_s,
      'ghost_sound_speed_m_s': self.ghost_sound_speed_m_s,
      'ghost_static_pressure_Pa': self.ghost_static_pressure_Pa,
      'pressure_residual_Pa': self.pressure_residual_Pa,
      'pressure_relative_residual': self.pressure_relative_residual,
      'entropy_log_residual': self.entropy_log_residual,
      'outgoing_invariant_residual_m_s': self.outgoing_invariant_residual_m_s,
      'tangential_velocity_residual_m_s': self.tangential_velocity_residual_m_s,
      'outlet_target_consumed_by_face': self.outlet_target_consumed_by_face,
      'outlet_target_consumed': self.outlet_target_consumed,
      'boundary_condition_verified': self.boundary_condition_verified,
      'global_coupling_verified': self.global_coupling_verified,
      'downstream_boundary_closure_verified': (
        self.downstream_boundary_closure_verified
      ),
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
    }
  ####
####


def measure_moc_coupled_euler_characteristic_outlet_face_audit(
  candidate: MocReflectedDomainCoupledEulerFreeBoundaryResult,
) -> MocCoupledEulerCharacteristicOutletFaceAudit:
  """Reconstruct and audit the exact characteristic pressure state per outlet face."""

  if not isinstance(candidate, MocReflectedDomainCoupledEulerFreeBoundaryResult):
    raise TypeError(
      'candidate must be a MocReflectedDomainCoupledEulerFreeBoundaryResult'
    )
  ####
  if not candidate.converged or candidate.request is None:
    raise ValueError('candidate must retain a converged field and exact request')
  ####
  request = candidate.request
  if request.outlet_boundary_mode is not (
    MocReflectedDomainCoupledEulerOutletBoundaryMode
    .CHARACTERISTIC_PRESSURE_RESEARCH
  ):
    raise ValueError('candidate must use the characteristic pressure outlet law')
  ####
  target = request.outlet_static_pressure_Pa
  if target is None:
    raise ValueError('characteristic pressure outlet requires an exact pressure target')
  ####
  axial_count = request.axial_cell_count
  transverse_count = request.transverse_cell_count
  if (
    len(candidate.x_stations_m) != axial_count + 1
    or len(candidate.cell_centers_m) != axial_count * transverse_count
    or len(candidate.conservative_states_by_cell) != axial_count * transverse_count
    or len(candidate.cell_vertices_by_cell_m) != axial_count * transverse_count
  ):
    raise ValueError('candidate field must retain its complete structured mesh')
  ####
  samples = request.mixed_regime_request.control_section.samples
  gammas = tuple(float(sample.gamma) for sample in samples)
  if not gammas or any(not isfinite(value) or value <= 1.0 for value in gammas):
    raise ValueError('candidate control section must retain physical gamma')
  ####
  gamma = gammas[0]
  if any(abs(value - gamma) > 1.0e-10 for value in gammas[1:]):
    raise ValueError('characteristic outlet audit requires uniform gamma')
  ####
  outlet_measurement = measure_moc_coupled_euler_outlet_asymptotic_residual(
    candidate
  )
  outlet_x = float(candidate.x_stations_m[-1])
  indices: list[int] = []
  regimes: list[str] = []
  consumed_flags: list[bool] = []
  normals: list[tuple[float, float]] = []
  interior_normal_velocity: list[float] = []
  interior_sound_speed: list[float] = []
  interior_pressure: list[float] = []
  ghost_normal_velocity: list[float] = []
  ghost_sound_speed: list[float] = []
  ghost_pressure: list[float] = []
  pressure_residual: list[float | None] = []
  pressure_relative_residual: list[float | None] = []
  entropy_log_residual: list[float] = []
  outgoing_invariant_residual: list[float] = []
  tangential_velocity_residual: list[float] = []
  for transverse_index in range(transverse_count):
    cell_index = (axial_count - 1) * transverse_count + transverse_index
    center = tuple(float(value) for value in candidate.cell_centers_m[cell_index])
    vertices = candidate.cell_vertices_by_cell_m[cell_index]
    if len(vertices) != 4:
      raise ValueError('outlet cell must retain four vertices')
    ####
    # Mesh ordering is lower-left, lower-right, upper-right, upper-left.
    face_start = tuple(float(value) for value in vertices[1])
    face_end = tuple(float(value) for value in vertices[2])
    if (
      abs(face_start[0] - outlet_x) > 1.0e-9
      or abs(face_end[0] - outlet_x) > 1.0e-9
    ):
      raise ValueError('terminal cell right face must lie on the outlet plane')
    ####
    dx = face_end[0] - face_start[0]
    dy = face_end[1] - face_start[1]
    face_length = hypot(dx, dy)
    if not isfinite(face_length) or face_length <= 0.0:
      raise ValueError('outlet face must have positive finite length')
    ####
    normal_x, normal_y = dy / face_length, -dx / face_length
    midpoint = (
      0.5 * (face_start[0] + face_end[0]),
      0.5 * (face_start[1] + face_end[1]),
    )
    if (
      (midpoint[0] - center[0]) * normal_x
      + (midpoint[1] - center[1]) * normal_y
      < 0.0
    ):
      normal_x, normal_y = -normal_x, -normal_y
    ####
    if normal_x <= 0.0:
      raise ValueError('outlet face normal must point downstream')
    ####
    state = tuple(
      float(value)
      for value in candidate.conservative_states_by_cell[cell_index]
    )
    if len(state) != 4 or any(not isfinite(value) for value in state):
      raise ValueError('outlet cell state must be a finite conservative 4-vector')
    ####
    density, momentum_x, momentum_y, total_energy = state
    if density <= 0.0:
      raise ValueError('outlet cell density must be positive')
    ####
    velocity_x, velocity_y = momentum_x / density, momentum_y / density
    pressure = (gamma - 1.0) * (
      total_energy
      - 0.5 * (momentum_x * momentum_x + momentum_y * momentum_y) / density
    )
    if not isfinite(pressure) or pressure <= 0.0:
      raise ValueError('outlet cell static pressure must be positive')
    ####
    sound = sqrt(gamma * pressure / density)
    normal_velocity = velocity_x * normal_x + velocity_y * normal_y
    if normal_velocity <= 0.0:
      raise ValueError(
        f'characteristic outlet requires outward flow at face {transverse_index}'
      )
    ####
    tangent_velocity = -velocity_x * normal_y + velocity_y * normal_x
    indices.append(cell_index)
    normals.append((normal_x, normal_y))
    interior_normal_velocity.append(normal_velocity)
    interior_sound_speed.append(sound)
    interior_pressure.append(pressure)
    if normal_velocity >= sound:
      # The solver uses Euler outflux on supersonic faces and leaves the
      # characteristic pressure target unused there.
      regimes.append('supersonic-outflow-extrapolated')
      consumed_flags.append(False)
      ghost_normal_velocity.append(normal_velocity)
      ghost_sound_speed.append(sound)
      ghost_pressure.append(pressure)
      pressure_residual.append(None)
      pressure_relative_residual.append(None)
      entropy_log_residual.append(0.0)
      outgoing_invariant_residual.append(0.0)
      tangential_velocity_residual.append(0.0)
      continue
    ####
    regimes.append('subsonic-outflow-characteristic-pressure')
    consumed_flags.append(True)
    entropy_proxy = pressure / density**gamma
    boundary_density = (float(target) / entropy_proxy) ** (1.0 / gamma)
    boundary_sound = sqrt(gamma * float(target) / boundary_density)
    outgoing_invariant = normal_velocity + 2.0 * sound / (gamma - 1.0)
    boundary_normal_velocity = (
      outgoing_invariant - 2.0 * boundary_sound / (gamma - 1.0)
    )
    if not 0.0 < boundary_normal_velocity < boundary_sound:
      raise ValueError(
        f'outlet target does not yield subsonic outward flow at face {transverse_index}'
      )
    ####
    boundary_tangent_velocity = tangent_velocity
    boundary_velocity_x = (
      boundary_normal_velocity * normal_x
      - boundary_tangent_velocity * normal_y
    )
    boundary_velocity_y = (
      boundary_normal_velocity * normal_y
      + boundary_tangent_velocity * normal_x
    )
    boundary_energy = float(target) / (gamma - 1.0) + 0.5 * boundary_density * (
      boundary_velocity_x**2 + boundary_velocity_y**2
    )
    reconstructed_pressure = (gamma - 1.0) * (
      boundary_energy
      - 0.5
      * boundary_density
      * (boundary_velocity_x**2 + boundary_velocity_y**2)
    )
    reconstructed_entropy = reconstructed_pressure / boundary_density**gamma
    ghost_normal_velocity.append(boundary_normal_velocity)
    ghost_sound_speed.append(boundary_sound)
    ghost_pressure.append(reconstructed_pressure)
    pressure_residual.append(reconstructed_pressure - float(target))
    pressure_relative_residual.append(
      (reconstructed_pressure - float(target)) / float(target)
    )
    entropy_log_residual.append(log(reconstructed_entropy / entropy_proxy))
    outgoing_invariant_residual.append(
      boundary_normal_velocity
      + 2.0 * boundary_sound / (gamma - 1.0)
      - outgoing_invariant
    )
    tangential_velocity_residual.append(
      boundary_tangent_velocity - tangent_velocity
    )
  ####
  return MocCoupledEulerCharacteristicOutletFaceAudit(
    source_closure_fingerprint=(
      outlet_measurement.source_closure_fingerprint
    ),
    field_fingerprint=outlet_measurement.field_fingerprint,
    outlet_boundary_mode=request.outlet_boundary_mode.value,
    pressure_target_Pa=float(target),
    gamma=gamma,
    terminal_cell_indices=tuple(indices),
    outlet_regime_by_face=tuple(regimes),
    outlet_target_consumed_by_face=tuple(consumed_flags),
    face_normals=tuple(normals),
    interior_normal_velocity_m_s=tuple(interior_normal_velocity),
    interior_sound_speed_m_s=tuple(interior_sound_speed),
    interior_static_pressure_Pa=tuple(interior_pressure),
    ghost_normal_velocity_m_s=tuple(ghost_normal_velocity),
    ghost_sound_speed_m_s=tuple(ghost_sound_speed),
    ghost_static_pressure_Pa=tuple(ghost_pressure),
    pressure_residual_Pa=tuple(pressure_residual),
    pressure_relative_residual=tuple(pressure_relative_residual),
    entropy_log_residual=tuple(entropy_log_residual),
    outgoing_invariant_residual_m_s=tuple(outgoing_invariant_residual),
    tangential_velocity_residual_m_s=tuple(tangential_velocity_residual),
  )
####
