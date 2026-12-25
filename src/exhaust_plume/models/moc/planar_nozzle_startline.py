"""Source-bound adapter for planar nozzle-exit profiles.

The adapter maps a measured or computed full-height exit profile to the
entropy-aware planar characteristic states. It is a startline contract, not a
downstream plume solution or physical-source admission.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isclose, isfinite, log
from numbers import Real

from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.models.moc.rotational_characteristics import (
  MocRotationalCharacteristicState,
)
from exhaust_plume.models.nozzle.contracts import PlanarNozzleExitProfile

__all__ = (
  'MocPlanarNozzleStartlineResult',
  'MocPlanarNozzleStartlineStatus',
  'build_planar_nozzle_startline',
)


class MocPlanarNozzleStartlineStatus(str, Enum):
  """Outcome when mapping a planar exit profile into rotational MOC states."""

  CONVERGED_RESEARCH_INPUT = 'converged-planar-research-startline-input'
  SUBSONIC_STATION_UNSUPPORTED = 'planar-subsonic-station-unsupported'
  GAS_MODEL_MISMATCH = 'planar-gas-model-mismatch'
  TOTAL_ENTHALPY_MISMATCH = 'planar-total-enthalpy-mismatch'
####


@dataclass(frozen=True, slots=True)
class MocPlanarNozzleStartlineResult:
  """Mapped full-height startline with exact profile identity and claim limits."""

  status: MocPlanarNozzleStartlineStatus
  profile_id: str
  profile_digest_sha256: str
  source_reference: str
  source_sha256: str | None
  x_m: float
  states: tuple[MocRotationalCharacteristicState, ...]
  total_temperature_K: float | None
  integrated_mass_flow_rate_kg_per_s_per_m: float
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocPlanarNozzleStartlineStatus):
      raise TypeError('status must be a MocPlanarNozzleStartlineStatus')
    ####
    for name in ('profile_id', 'source_reference'):
      value = str(getattr(self, name)).strip()
      if not value:
        raise ValueError(f'{name} must not be empty')
      ####
      object.__setattr__(self, name, value)
    ####
    digest = str(self.profile_digest_sha256)
    if len(digest) != 64 or any(char not in '0123456789abcdef' for char in digest):
      raise ValueError('profile_digest_sha256 must be a lowercase SHA-256 digest')
    ####
    object.__setattr__(self, 'profile_digest_sha256', digest)
    if self.source_sha256 is not None:
      source_digest = str(self.source_sha256).lower()
      if len(source_digest) != 64 or any(
        char not in '0123456789abcdef' for char in source_digest
      ):
        raise ValueError('source_sha256 must be a SHA-256 digest when supplied')
      ####
      object.__setattr__(self, 'source_sha256', source_digest)
    ####
    x_m = float(self.x_m)
    mass_flow = float(self.integrated_mass_flow_rate_kg_per_s_per_m)
    if not isfinite(x_m):
      raise ValueError('x_m must be finite')
    ####
    if not isfinite(mass_flow) or mass_flow <= 0.0:
      raise ValueError('integrated mass flow per span must be finite and positive')
    ####
    object.__setattr__(self, 'x_m', x_m)
    object.__setattr__(self, 'integrated_mass_flow_rate_kg_per_s_per_m', mass_flow)
    states = tuple(self.states)
    if any(not isinstance(state, MocRotationalCharacteristicState) for state in states):
      raise TypeError('states must contain MocRotationalCharacteristicState values')
    ####
    object.__setattr__(self, 'states', states)
    if self.status is MocPlanarNozzleStartlineStatus.CONVERGED_RESEARCH_INPUT:
      if len(states) < 3 or self.total_temperature_K is None:
        raise ValueError('a converged planar startline requires mapped states and total temperature')
      ####
      if any(state.x_m != x_m for state in states):
        raise ValueError('all mapped planar startline states must share x_m')
      ####
      if any(
        second.y_m <= first.y_m
        for first, second in zip(states[:-1], states[1:], strict=True)
      ):
        raise ValueError('mapped planar startline states must increase in y')
      ####
      centerline = tuple(state for state in states if abs(state.y_m) <= 1.0e-10)
      if len(centerline) != 1 or abs(centerline[0].theta_rad) > 1.0e-8:
        raise ValueError('mapped planar startline must retain one axial centerline state')
      ####
      if not isfinite(float(self.total_temperature_K)) or self.total_temperature_K <= 0.0:
        raise ValueError('total_temperature_K must be finite and positive')
      ####
      object.__setattr__(self, 'total_temperature_K', float(self.total_temperature_K))
    elif states or self.total_temperature_K is not None:
      raise ValueError('a rejected planar startline must not expose mapped states')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return self.status is MocPlanarNozzleStartlineStatus.CONVERGED_RESEARCH_INPUT
  ####

  @property
  def physical_validation_verified(self) -> bool:
    return False
  ####

  @property
  def physical_closure_verified(self) -> bool:
    return False
  ####

  @property
  def production_claim_allowed(self) -> bool:
    return False
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'profile_id': self.profile_id,
      'profile_digest_sha256': self.profile_digest_sha256,
      'source_reference': self.source_reference,
      'source_sha256': self.source_sha256,
      'x_m': self.x_m,
      'total_temperature_K': self.total_temperature_K,
      'integrated_mass_flow_rate_kg_per_s_per_m': (
        self.integrated_mass_flow_rate_kg_per_s_per_m
      ),
      'state_count': len(self.states),
      'states': [
        {
          'x_m': state.x_m,
          'y_m': state.y_m,
          'flow_angle_rad': state.theta_rad,
          'mach': state.mach,
          'entropy_over_R': state.entropy_over_R,
          'gamma': state.gamma,
          'k_plus_rad': state.k_plus,
          'k_minus_rad': state.k_minus,
        }
        for state in self.states
      ],
      'physical_validation_verified': self.physical_validation_verified,
      'physical_closure_verified': self.physical_closure_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def build_planar_nozzle_startline(
    profile: PlanarNozzleExitProfile,
    *,
    x_m: float,
    consistency_tolerance: float = 1.0e-6,
) -> MocPlanarNozzleStartlineResult:
  """Map a full-height planar profile to entropy-aware MOC states.

  The profile must be supersonic at every station, use one calorically perfect
  gas/composition, and have uniform total temperature. Entropy is referenced
  to the exact centerline station. Rejected physical assumptions return a
  typed status; no state or fidelity promotion is inferred.
  """

  if not isinstance(profile, PlanarNozzleExitProfile):
    raise TypeError('profile must be a PlanarNozzleExitProfile')
  ####
  if isinstance(x_m, bool) or not isinstance(x_m, Real):
    raise TypeError('x_m must be a real numeric value and must not be a boolean')
  ####
  x_value = float(x_m)
  if not isfinite(x_value):
    raise ValueError('x_m must be finite')
  ####
  if isinstance(consistency_tolerance, bool) or not isinstance(
    consistency_tolerance,
    Real,
  ):
    raise ValueError('consistency_tolerance must be finite and positive')
  ####
  tolerance = float(consistency_tolerance)
  if not isfinite(tolerance) or tolerance <= 0.0:
    raise ValueError('consistency_tolerance must be finite and positive')
  ####
  profile_digest = canonical_digest(profile)

  def rejected(
      status: MocPlanarNozzleStartlineStatus,
      message: str,
  ) -> MocPlanarNozzleStartlineResult:
    return MocPlanarNozzleStartlineResult(
      status=status,
      profile_id=profile.profile_id,
      profile_digest_sha256=profile_digest,
      source_reference=profile.source_reference,
      source_sha256=profile.source_sha256,
      x_m=x_value,
      states=(),
      total_temperature_K=None,
      integrated_mass_flow_rate_kg_per_s_per_m=(
        profile.integrated_mass_flow_rate_kg_per_s_per_m
      ),
      message=message,
    )
  ####

  if any(station.mach <= 1.0 for station in profile.stations):
    return rejected(
      MocPlanarNozzleStartlineStatus.SUBSONIC_STATION_UNSUPPORTED,
      'planar rotational MOC requires every exit-profile station to be supersonic',
    )
  ####

  reference_station = next(
    station for station in profile.stations
    if abs(station.transverse_position_m) <= 1.0e-10 * max(1.0, profile.exit_half_height_m)
  )
  reference_gas = reference_station.gas
  reference_total_temperature = reference_station.total_temperature_K
  for station in profile.stations:
    gas = station.gas
    if (
      not isclose(gas.gamma, reference_gas.gamma, rel_tol=tolerance, abs_tol=tolerance)
      or not isclose(
        gas.specific_gas_constant_JpkgK,
        reference_gas.specific_gas_constant_JpkgK,
        rel_tol=tolerance,
        abs_tol=tolerance,
      )
      or gas.species_mass_fractions != reference_gas.species_mass_fractions
    ):
      return rejected(
        MocPlanarNozzleStartlineStatus.GAS_MODEL_MISMATCH,
        'planar rotational MOC startline requires one gamma, gas constant, and composition',
      )
    ####
    if not isclose(
      station.total_temperature_K,
      reference_total_temperature,
      rel_tol=tolerance,
      abs_tol=tolerance,
    ):
      return rejected(
        MocPlanarNozzleStartlineStatus.TOTAL_ENTHALPY_MISMATCH,
        'planar rotational MOC startline requires uniform total temperature',
      )
    ####
  ####

  gamma = reference_gas.gamma
  center_pressure = reference_station.static_pressure_Pa
  center_temperature = reference_station.static_temperature_K
  states = tuple(
    MocRotationalCharacteristicState(
      x_m=x_value,
      y_m=station.transverse_position_m,
      theta_rad=station.flow_angle_rad,
      mach=station.mach,
      entropy_over_R=(
        gamma / (gamma - 1.0) * log(station.static_temperature_K / center_temperature)
        - log(station.static_pressure_Pa / center_pressure)
      ),
      gamma=gamma,
    )
    for station in profile.stations
  )
  return MocPlanarNozzleStartlineResult(
    status=MocPlanarNozzleStartlineStatus.CONVERGED_RESEARCH_INPUT,
    profile_id=profile.profile_id,
    profile_digest_sha256=profile_digest,
    source_reference=profile.source_reference,
    source_sha256=profile.source_sha256,
    x_m=x_value,
    states=states,
    total_temperature_K=reference_total_temperature,
    integrated_mass_flow_rate_kg_per_s_per_m=(
      profile.integrated_mass_flow_rate_kg_per_s_per_m
    ),
    message='planar profile mapped to a research-only rotational MOC startline',
  )
####
