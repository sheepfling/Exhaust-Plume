"""Research-only two-sided normal closure for a mixed-regime interface.

The upstream characteristic contracts deliberately stop before the normal or
free-boundary closure.  This module defines that next boundary without
inventing an ambient state from pressure alone.  It consumes the exact
transonic interface, an independently replayed incoming-family compatibility
result, and a solver-owned ambient primitive state at every interface sample.

The closure compares moving-control-volume mass, normal momentum, tangential
momentum, total energy, and entropy-proxy fluxes on both sides.  It is a local
two-sided conservation admission, not a global free-boundary fixed point, a
shock fit, or a production validation result.  In particular, a copied
pressure target cannot satisfy this contract when ambient density, velocity,
temperature, gas law, and entropy orientation are absent.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite, log, sqrt
from typing import Any

from exhaust_plume.models.moc.global_mixed_regime_transonic_interface import (
  MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit,
  MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAuditStatus,
  MocReflectedDomainGlobalMixedRegimeTransonicInterfaceFluxSample,
  MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_characteristic_compatibility import (
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityAudit,
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityResult,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_OPERATOR_ID',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_MODEL',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureStatus',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_RESIDUAL_CHANNELS',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_SHOCK_AMBIENT_STATE_OPERATOR_ID',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_SHOCK_AMBIENT_STATE_MODEL',
  'MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateStatus',
  'MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateRequest',
  'MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateSample',
  'MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateResult',
  'MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAudit',
  'build_reflected_domain_global_mixed_regime_normal_shock_ambient_state_profile',
  'audit_reflected_domain_global_mixed_regime_normal_shock_ambient_state_profile',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketStatus',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureRequest',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureSample',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualSample',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureResult',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacket',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAudit',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeNormalClosureAudit',
  'solve_reflected_domain_global_mixed_regime_normal_closure',
  'audit_reflected_domain_global_mixed_regime_normal_closure',
  'build_reflected_domain_global_mixed_regime_normal_closure_signed_residual_packet',
  'audit_reflected_domain_global_mixed_regime_normal_closure_signed_residual_packet',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-normal-closure-v1'
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_MODEL = (
  'research-global-mixed-regime-two-sided-normal-closure-v1'
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_RESIDUAL_CHANNELS = (
  'mass_flux',
  'normal_momentum_flux',
  'tangential_momentum_flux',
  'total_energy_flux',
  'entropy_proxy_flux',
  'entropy_log_jump',
  'entropy_inequality_violation',
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_RESIDUAL_UNITS = (
  'kg m^-2 s^-1',
  'Pa',
  'Pa',
  'W m^-2',
  'kg m^-2 s^-1 * Pa kg^-gamma',
  '1',
  '1',
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_SHOCK_AMBIENT_STATE_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-normal-shock-ambient-state-v1'
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_SHOCK_AMBIENT_STATE_MODEL = (
  'research-global-mixed-regime-exact-normal-shock-ambient-state-v1'
)


class MocReflectedDomainGlobalMixedRegimeNormalClosureStatus(str, Enum):
  """Typed outcomes of a two-sided local normal-closure attempt."""

  CONVERGED_LOCAL_RESEARCH_NORMAL_CLOSURE = (
    'converged-local-research-normal-closure'
  )
  COMPLETED_RESEARCH_NORMAL_CLOSURE_WITH_OPEN_RESIDUAL = (
    'completed-research-normal-closure-with-open-residual'
  )
  INVALID_INPUT = 'invalid_input'
  INTERFACE_REQUIRED = 'normal-closure-transonic-interface-required'
  INTERFACE_AUDIT_REQUIRED = 'normal-closure-transonic-interface-audit-required'
  INTERFACE_LINEAGE_FAILURE = 'normal-closure-transonic-interface-lineage-failure'
  CHARACTERISTIC_COMPATIBILITY_REQUIRED = (
    'normal-closure-characteristic-compatibility-required'
  )
  CHARACTERISTIC_COMPATIBILITY_AUDIT_REQUIRED = (
    'normal-closure-characteristic-compatibility-audit-required'
  )
  CHARACTERISTIC_COMPATIBILITY_LINEAGE_FAILURE = (
    'normal-closure-characteristic-compatibility-lineage-failure'
  )
  AMBIENT_STATE_REQUIRED = 'normal-closure-ambient-state-required'
  AMBIENT_STATE_LINEAGE_FAILURE = 'normal-closure-ambient-state-lineage-failure'
  AMBIENT_STATE_EQUATION_FAILURE = 'normal-closure-ambient-state-equation-failure'
  FLUX_DECOMPOSITION_FAILURE = 'normal-closure-flux-decomposition-failure'
####


class MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateStatus(
  str,
  Enum,
):
  """Typed outcomes of an equation-backed local normal-shock profile."""

  CONVERGED_LOCAL_RESEARCH_NORMAL_SHOCK_PROFILE = (
    'converged-local-research-normal-shock-ambient-state-profile'
  )
  COMPLETED_RESEARCH_NORMAL_SHOCK_PROFILE_WITH_OPEN_RESIDUAL = (
    'completed-research-normal-shock-ambient-state-profile-with-open-residual'
  )
  INVALID_INPUT = 'invalid_input'
  INTERFACE_REQUIRED = 'normal-shock-ambient-state-interface-required'
  INTERFACE_AUDIT_REQUIRED = 'normal-shock-ambient-state-interface-audit-required'
  INTERFACE_LINEAGE_FAILURE = 'normal-shock-ambient-state-interface-lineage-failure'
  INTERFACE_REQUEST_REQUIRED = 'normal-shock-ambient-state-interface-request-required'
  NON_SUPERSONIC_NORMAL_COMPONENT = (
    'normal-shock-ambient-state-non-supersonic-normal-component'
  )
  SHOCK_RELATION_FAILURE = 'normal-shock-ambient-state-relation-failure'
####


class MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of independently replaying a normal-shock profile."""

  VERIFIED_LOCAL_RESEARCH_NORMAL_SHOCK_PROFILE = (
    'verified-local-research-normal-shock-ambient-state-profile'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'normal-shock-ambient-state-audit-replay-failure'
  LINEAGE_FAILURE = 'normal-shock-ambient-state-audit-lineage-failure'
####


class MocReflectedDomainGlobalMixedRegimeNormalClosureAuditStatus(str, Enum):
  """Typed outcomes of an independent normal-closure replay."""

  VERIFIED_LOCAL_RESEARCH_NORMAL_CLOSURE = (
    'verified-local-research-normal-closure'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'normal-closure-audit-replay-failure'
  LINEAGE_FAILURE = 'normal-closure-audit-lineage-failure'
####


class MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketStatus(
  str,
  Enum,
):
  """Typed outcomes of packaging signed local flux residuals."""

  CONVERGED_RESEARCH_SIGNED_RESIDUAL_PACKET = (
    'converged-research-normal-closure-signed-residual-packet'
  )
  COMPLETED_RESEARCH_SIGNED_RESIDUAL_PACKET_WITH_OPEN_SOURCE = (
    'completed-research-normal-closure-signed-residual-packet-with-open-source'
  )
  INVALID_INPUT = 'invalid_input'
  SOURCE_RESULT_FAILURE = 'normal-closure-signed-residual-source-failure'
  LINEAGE_FAILURE = 'normal-closure-signed-residual-lineage-failure'
####


class MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of replaying the signed residual packet."""

  VERIFIED_RESEARCH_SIGNED_RESIDUAL_PACKET = (
    'verified-research-normal-closure-signed-residual-packet'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'normal-closure-signed-residual-replay-failure'
  LINEAGE_FAILURE = 'normal-closure-signed-residual-lineage-failure'
####


def _finite(name: str, value: object) -> float:
  try:
    numeric = float(value)
  except (TypeError, ValueError) as error:
    raise ValueError(f'{name} must be numeric') from error
  ####
  if not isfinite(numeric):
    raise ValueError(f'{name} must be finite')
  ####
  return numeric
####


def _positive(name: str, value: object) -> float:
  numeric = _finite(name, value)
  if numeric <= 0.0:
    raise ValueError(f'{name} must be positive')
  ####
  return numeric
####


def _point(value: object, name: str) -> tuple[float, float]:
  try:
    point = (float(value[0]), float(value[1]))  # type: ignore[index]
  except (IndexError, TypeError, ValueError) as error:
    raise ValueError(f'{name} must contain two coordinates') from error
  ####
  if any(not isfinite(component) for component in point):
    raise ValueError(f'{name} must contain finite coordinates')
  ####
  return point
####


def _relative_residual(actual: float, expected: float) -> float:
  return abs(actual - expected) / max(abs(actual), abs(expected), 1.0e-12)
####


def _entropy_log(pressure: float, density: float, gamma: float) -> float:
  proxy = pressure / density**gamma
  if proxy <= 0.0 or not isfinite(proxy):
    raise ValueError('entropy proxy must be finite and positive')
  ####
  return log(proxy)
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState:
  """One solver-owned ambient primitive state at an exact interface point."""

  sample_index: int
  point_m: tuple[float, float]
  density_kg_m3: float
  velocity_u_m_s: float
  velocity_v_m_s: float
  static_pressure_Pa: float
  static_temperature_K: float
  gamma: float
  specific_gas_constant_J_kg_K: float

  def __post_init__(self) -> None:
    if (
      isinstance(self.sample_index, bool)
      or not isinstance(self.sample_index, int)
      or self.sample_index < 0
    ):
      raise ValueError('sample_index must be a nonnegative integer')
    ####
    object.__setattr__(self, 'point_m', _point(self.point_m, 'point_m'))
    for name in (
      'density_kg_m3',
      'velocity_u_m_s',
      'velocity_v_m_s',
      'static_pressure_Pa',
      'static_temperature_K',
      'gamma',
      'specific_gas_constant_J_kg_K',
    ):
      object.__setattr__(self, name, _finite(name, getattr(self, name)))
    ####
    if self.density_kg_m3 <= 0.0:
      raise ValueError('density_kg_m3 must be positive')
    ####
    if self.static_pressure_Pa <= 0.0:
      raise ValueError('static_pressure_Pa must be positive')
    ####
    if self.static_temperature_K <= 0.0:
      raise ValueError('static_temperature_K must be positive')
    ####
    if self.gamma <= 1.0:
      raise ValueError('gamma must be greater than one')
    ####
    if self.specific_gas_constant_J_kg_K <= 0.0:
      raise ValueError('specific_gas_constant_J_kg_K must be positive')
    ####
  ####

  @property
  def velocity_m_s(self) -> tuple[float, float]:
    return self.velocity_u_m_s, self.velocity_v_m_s
  ####

  @property
  def total_energy_density_J_m3(self) -> float:
    kinetic = 0.5 * self.density_kg_m3 * (
      self.velocity_u_m_s**2 + self.velocity_v_m_s**2
    )
    return self.static_pressure_Pa / (self.gamma - 1.0) + kinetic
  ####

  @property
  def entropy_proxy(self) -> float:
    return self.static_pressure_Pa / self.density_kg_m3**self.gamma
  ####

  @property
  def entropy_log_proxy(self) -> float:
    return _entropy_log(
      self.static_pressure_Pa,
      self.density_kg_m3,
      self.gamma,
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'sample_index': self.sample_index,
      'point_m': list(self.point_m),
      'density_kg_m3': self.density_kg_m3,
      'velocity_u_m_s': self.velocity_u_m_s,
      'velocity_v_m_s': self.velocity_v_m_s,
      'static_pressure_Pa': self.static_pressure_Pa,
      'static_temperature_K': self.static_temperature_K,
      'gamma': self.gamma,
      'specific_gas_constant_J_kg_K': self.specific_gas_constant_J_kg_K,
      'total_energy_density_J_m3': self.total_energy_density_J_m3,
      'entropy_proxy': self.entropy_proxy,
      'entropy_log_proxy': self.entropy_log_proxy,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateRequest:
  """Inputs for an exact local ideal-gas normal-shock state construction.

  The interface supplies the upstream primitive state, normal, and moving
  control-volume speed.  No ambient pressure target is used to manufacture a
  downstream state.  This is a local Rankine--Hugoniot operator only; it does
  not solve the global free boundary or authorize production promotion.
  """

  transonic_interface: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult
  transonic_interface_audit: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit
  normal_mach_tolerance: float = 1.0e-8
  state_tolerance: float = 1.0e-8
  entropy_tolerance: float = 1.0e-8
  source: str = (
    MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_SHOCK_AMBIENT_STATE_MODEL
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.transonic_interface,
      MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult,
    ):
      raise TypeError('transonic_interface must be a typed interface result')
    ####
    if not isinstance(
      self.transonic_interface_audit,
      MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit,
    ):
      raise TypeError('transonic_interface_audit must be a typed interface audit')
    ####
    for name in (
      'normal_mach_tolerance',
      'state_tolerance',
      'entropy_tolerance',
    ):
      object.__setattr__(self, name, _positive(name, getattr(self, name)))
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_SHOCK_AMBIENT_STATE_OPERATOR_ID
      ),
      'model': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_SHOCK_AMBIENT_STATE_MODEL,
      'interface_status': self.transonic_interface.status.value,
      'interface_audit_status': self.transonic_interface_audit.status.value,
      'normal_mach_tolerance': self.normal_mach_tolerance,
      'state_tolerance': self.state_tolerance,
      'entropy_tolerance': self.entropy_tolerance,
      'source': self.source,
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateSample:
  """One exact ideal-gas normal-shock transform and its replay residuals."""

  sample_index: int
  interface_flux: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceFluxSample
  ambient_state: MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState
  upstream_normal_mach: float
  density_ratio: float
  pressure_ratio: float
  temperature_ratio: float
  upstream_relative_normal_velocity_m_s: float
  downstream_relative_normal_velocity_m_s: float
  mass_flux_residual: float
  normal_momentum_flux_residual: float
  tangential_momentum_flux_residual: float
  total_energy_flux_residual: float
  entropy_log_jump: float
  entropy_inequality_violation: float

  def __post_init__(self) -> None:
    if (
      isinstance(self.sample_index, bool)
      or not isinstance(self.sample_index, int)
      or self.sample_index < 0
    ):
      raise ValueError('sample_index must be a nonnegative integer')
    ####
    if not isinstance(
      self.interface_flux,
      MocReflectedDomainGlobalMixedRegimeTransonicInterfaceFluxSample,
    ):
      raise TypeError('interface_flux must be a typed interface flux sample')
    ####
    if not isinstance(
      self.ambient_state,
      MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState,
    ):
      raise TypeError('ambient_state must be a typed ambient state')
    ####
    for name in (
      'upstream_normal_mach',
      'density_ratio',
      'pressure_ratio',
      'temperature_ratio',
      'upstream_relative_normal_velocity_m_s',
      'downstream_relative_normal_velocity_m_s',
      'mass_flux_residual',
      'normal_momentum_flux_residual',
      'tangential_momentum_flux_residual',
      'total_energy_flux_residual',
      'entropy_log_jump',
      'entropy_inequality_violation',
    ):
      object.__setattr__(self, name, _finite(name, getattr(self, name)))
    ####
    for name in (
      'upstream_normal_mach',
      'density_ratio',
      'pressure_ratio',
      'temperature_ratio',
    ):
      if getattr(self, name) <= 0.0:
        raise ValueError(f'{name} must be positive')
      ####
    ####
    for name in (
      'mass_flux_residual',
      'normal_momentum_flux_residual',
      'tangential_momentum_flux_residual',
      'total_energy_flux_residual',
      'entropy_inequality_violation',
    ):
      if getattr(self, name) < 0.0:
        raise ValueError(f'{name} must be nonnegative')
      ####
    ####
    if self.sample_index != self.interface_flux.sample_index:
      raise ValueError('normal-shock sample index must match interface flux index')
    ####
    if self.sample_index != self.ambient_state.sample_index:
      raise ValueError('normal-shock sample index must match ambient state index')
    ####
  ####

  @property
  def rankine_hugoniot_residuals(self) -> tuple[float, ...]:
    return (
      self.mass_flux_residual,
      self.normal_momentum_flux_residual,
      self.tangential_momentum_flux_residual,
      self.total_energy_flux_residual,
    )
  ####

  @property
  def maximum_rankine_hugoniot_residual(self) -> float:
    return max(self.rankine_hugoniot_residuals)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'sample_index': self.sample_index,
      'point_m': list(self.interface_flux.point_m),
      'normal_m': list(self.interface_flux.normal_m),
      'upstream_normal_mach': self.upstream_normal_mach,
      'density_ratio': self.density_ratio,
      'pressure_ratio': self.pressure_ratio,
      'temperature_ratio': self.temperature_ratio,
      'upstream_relative_normal_velocity_m_s': (
        self.upstream_relative_normal_velocity_m_s
      ),
      'downstream_relative_normal_velocity_m_s': (
        self.downstream_relative_normal_velocity_m_s
      ),
      'ambient_state': self.ambient_state.as_report(),
      'rankine_hugoniot_residuals': self.rankine_hugoniot_residuals,
      'maximum_rankine_hugoniot_residual': (
        self.maximum_rankine_hugoniot_residual
      ),
      'entropy_log_jump': self.entropy_log_jump,
      'entropy_inequality_violation': self.entropy_inequality_violation,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateResult:
  """Local normal-shock profile evidence with global promotion closed."""

  status: MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateStatus
  request: MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateRequest | None
  samples: tuple[
    MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateSample, ...
  ] = ()
  ambient_state_profile: tuple[
    MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState, ...
  ] = ()
  interface_lineage_verified: bool = False
  interface_audit_verified: bool = False
  normal_shock_equation_consumed: bool = False
  gas_law_verified: bool = False
  rankine_hugoniot_residuals_verified: bool = False
  entropy_increase_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateStatus,
    ):
      raise TypeError('status must be a typed normal-shock profile status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateRequest,
    ):
      raise TypeError('request must be a typed normal-shock profile request')
    ####
    samples = tuple(self.samples)
    states = tuple(self.ambient_state_profile)
    if any(
      not isinstance(
        sample,
        MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateSample,
      )
      for sample in samples
    ):
      raise TypeError('samples must contain typed normal-shock profile samples')
    ####
    if any(
      not isinstance(
        state,
        MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState,
      )
      for state in states
    ):
      raise TypeError('ambient_state_profile must contain typed ambient states')
    ####
    if tuple(sample.ambient_state for sample in samples) != states:
      raise ValueError('ambient_state_profile must match sample ambient states')
    ####
    indices = tuple(sample.sample_index for sample in samples)
    if indices != tuple(sorted(indices)) or len(set(indices)) != len(indices):
      raise ValueError('normal-shock sample indices must be ordered and unique')
    ####
    object.__setattr__(self, 'samples', samples)
    object.__setattr__(self, 'ambient_state_profile', states)
    for name in (
      'interface_lineage_verified',
      'interface_audit_verified',
      'normal_shock_equation_consumed',
      'gas_law_verified',
      'rankine_hugoniot_residuals_verified',
      'entropy_increase_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('normal-shock profile must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateStatus
      .CONVERGED_LOCAL_RESEARCH_NORMAL_SHOCK_PROFILE
      and self.interface_lineage_verified
      and self.interface_audit_verified
      and self.normal_shock_equation_consumed
      and self.gas_law_verified
      and self.rankine_hugoniot_residuals_verified
      and self.entropy_increase_verified
      and self.samples
      and len(self.samples) == len(self.ambient_state_profile)
    )
  ####

  @property
  def maximum_rankine_hugoniot_residual(self) -> float | None:
    if not self.samples:
      return None
    ####
    return max(sample.maximum_rankine_hugoniot_residual for sample in self.samples)
  ####

  @property
  def minimum_entropy_log_jump(self) -> float | None:
    if not self.samples:
      return None
    ####
    return min(sample.entropy_log_jump for sample in self.samples)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_SHOCK_AMBIENT_STATE_OPERATOR_ID
      ),
      'model': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_SHOCK_AMBIENT_STATE_MODEL,
      'status': self.status.value,
      'converged': self.converged,
      'sample_count': len(self.samples),
      'maximum_rankine_hugoniot_residual': (
        self.maximum_rankine_hugoniot_residual
      ),
      'minimum_entropy_log_jump': self.minimum_entropy_log_jump,
      'interface_lineage_verified': self.interface_lineage_verified,
      'interface_audit_verified': self.interface_audit_verified,
      'normal_shock_equation_consumed': self.normal_shock_equation_consumed,
      'gas_law_verified': self.gas_law_verified,
      'rankine_hugoniot_residuals_verified': (
        self.rankine_hugoniot_residuals_verified
      ),
      'entropy_increase_verified': self.entropy_increase_verified,
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'request': None if self.request is None else self.request.as_report(),
      'samples': [sample.as_report() for sample in self.samples],
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAudit:
  """Independent replay of one local normal-shock state profile."""

  status: MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateResult | None
  replay: MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateResult | None
  request_replayed: bool = False
  profile_replayed: bool = False
  equation_replayed: bool = False
  entropy_replayed: bool = False
  independent_profile_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAuditStatus,
    ):
      raise TypeError('status must be a typed normal-shock profile audit status')
    ####
    for name in ('candidate', 'replay'):
      value = getattr(self, name)
      if value is not None and not isinstance(
        value,
        MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateResult,
      ):
        raise TypeError(f'{name} must be a typed normal-shock profile result')
      ####
    ####
    for name in (
      'request_replayed',
      'profile_replayed',
      'equation_replayed',
      'entropy_replayed',
      'independent_profile_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('normal-shock profile audits must remain blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAuditStatus
      .VERIFIED_LOCAL_RESEARCH_NORMAL_SHOCK_PROFILE
      and self.independent_profile_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': (
        MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_SHOCK_AMBIENT_STATE_OPERATOR_ID
      ),
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'profile_replayed': self.profile_replayed,
      'equation_replayed': self.equation_replayed,
      'entropy_replayed': self.entropy_replayed,
      'independent_profile_verified': self.independent_profile_verified,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'replay': None if self.replay is None else self.replay.as_report(),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalClosureRequest:
  """Inputs for a solver-owned two-sided moving-interface closure."""

  transonic_interface: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult
  transonic_interface_audit: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit
  characteristic_compatibility: (
    MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityResult
  ) | None = None
  characteristic_compatibility_audit: (
    MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityAudit
  ) | None = None
  ambient_state_profile: tuple[
    MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState, ...
  ] | None = None
  state_tolerance: float = 1.0e-8
  point_tolerance_m: float = 1.0e-8
  component_tolerance: float = 1.0e-6
  entropy_tolerance: float = 1.0e-8
  entropy_increase_sign: int = 1
  source: str = MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_MODEL

  def __post_init__(self) -> None:
    if not isinstance(
      self.transonic_interface,
      MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult,
    ):
      raise TypeError('transonic_interface must be a typed interface result')
    ####
    if not isinstance(
      self.transonic_interface_audit,
      MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit,
    ):
      raise TypeError('transonic_interface_audit must be a typed interface audit')
    ####
    if self.characteristic_compatibility is not None and not isinstance(
      self.characteristic_compatibility,
      MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityResult,
    ):
      raise TypeError('characteristic_compatibility must be a typed result or None')
    ####
    if self.characteristic_compatibility_audit is not None and not isinstance(
      self.characteristic_compatibility_audit,
      MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityAudit,
    ):
      raise TypeError(
        'characteristic_compatibility_audit must be a typed audit or None'
      )
    ####
    if self.ambient_state_profile is not None:
      profile = tuple(self.ambient_state_profile)
      if any(
        not isinstance(
          state,
          MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState,
        )
        for state in profile
      ):
        raise TypeError('ambient_state_profile must contain typed ambient states')
      ####
      object.__setattr__(self, 'ambient_state_profile', profile)
    ####
    for name in (
      'state_tolerance',
      'point_tolerance_m',
      'component_tolerance',
      'entropy_tolerance',
    ):
      object.__setattr__(self, name, _positive(name, getattr(self, name)))
    ####
    if (
      isinstance(self.entropy_increase_sign, bool)
      or not isinstance(self.entropy_increase_sign, int)
      or abs(self.entropy_increase_sign) != 1
    ):
      raise ValueError('entropy_increase_sign must be either -1 or +1')
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_OPERATOR_ID,
      'model': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_MODEL,
      'interface_status': self.transonic_interface.status.value,
      'interface_audit_status': self.transonic_interface_audit.status.value,
      'characteristic_compatibility': (
        None
        if self.characteristic_compatibility is None
        else self.characteristic_compatibility.as_report()
      ),
      'characteristic_compatibility_audit': (
        None
        if self.characteristic_compatibility_audit is None
        else self.characteristic_compatibility_audit.as_report()
      ),
      'ambient_state_profile': (
        None
        if self.ambient_state_profile is None
        else [state.as_report() for state in self.ambient_state_profile]
      ),
      'state_tolerance': self.state_tolerance,
      'point_tolerance_m': self.point_tolerance_m,
      'component_tolerance': self.component_tolerance,
      'entropy_tolerance': self.entropy_tolerance,
      'entropy_increase_sign': self.entropy_increase_sign,
      'source': self.source,
      'research_only': True,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalClosureSample:
  """Two-sided flux comparison at one exact interface sample."""

  sample_index: int
  interface_flux: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceFluxSample
  ambient_state: MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState
  ambient_normal_velocity_m_s: float
  ambient_relative_normal_velocity_m_s: float
  ambient_tangential_velocity_m_s: float
  ambient_mass_flux_kg_m2_s: float
  ambient_normal_momentum_flux_Pa: float
  ambient_tangential_momentum_flux_Pa: float
  ambient_total_energy_flux_W_m2: float
  ambient_entropy_proxy_flux: float
  mass_residual: float
  normal_momentum_residual: float
  tangential_momentum_residual: float
  total_energy_residual: float
  entropy_proxy_residual: float
  entropy_log_jump: float
  entropy_inequality_violation: float

  def __post_init__(self) -> None:
    if (
      isinstance(self.sample_index, bool)
      or not isinstance(self.sample_index, int)
      or self.sample_index < 0
    ):
      raise ValueError('sample_index must be a nonnegative integer')
    ####
    if not isinstance(
      self.interface_flux,
      MocReflectedDomainGlobalMixedRegimeTransonicInterfaceFluxSample,
    ):
      raise TypeError('interface_flux must be a typed interface flux sample')
    ####
    if not isinstance(
      self.ambient_state,
      MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState,
    ):
      raise TypeError('ambient_state must be a typed ambient state')
    ####
    for name in (
      'ambient_normal_velocity_m_s',
      'ambient_relative_normal_velocity_m_s',
      'ambient_tangential_velocity_m_s',
      'ambient_mass_flux_kg_m2_s',
      'ambient_normal_momentum_flux_Pa',
      'ambient_tangential_momentum_flux_Pa',
      'ambient_total_energy_flux_W_m2',
      'ambient_entropy_proxy_flux',
      'mass_residual',
      'normal_momentum_residual',
      'tangential_momentum_residual',
      'total_energy_residual',
      'entropy_proxy_residual',
      'entropy_log_jump',
      'entropy_inequality_violation',
    ):
      object.__setattr__(self, name, _finite(name, getattr(self, name)))
    ####
    for name in (
      'mass_residual',
      'normal_momentum_residual',
      'tangential_momentum_residual',
      'total_energy_residual',
      'entropy_proxy_residual',
      'entropy_inequality_violation',
    ):
      if getattr(self, name) < 0.0:
        raise ValueError(f'{name} must be nonnegative')
      ####
    ####
    if self.sample_index != self.interface_flux.sample_index:
      raise ValueError('normal-closure sample index must match interface flux index')
    ####
    if self.sample_index != self.ambient_state.sample_index:
      raise ValueError('normal-closure sample index must match ambient state index')
    ####
  ####

  @property
  def component_residuals(self) -> tuple[float, ...]:
    return (
      self.mass_residual,
      self.normal_momentum_residual,
      self.tangential_momentum_residual,
      self.total_energy_residual,
      self.entropy_proxy_residual,
    )
  ####

  @property
  def maximum_component_residual(self) -> float:
    return max(self.component_residuals)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'sample_index': self.sample_index,
      'point_m': list(self.interface_flux.point_m),
      'normal_m': list(self.interface_flux.normal_m),
      'tangent_m': list(self.interface_flux.tangent_m),
      'mach': self.interface_flux.mach,
      'regime': self.interface_flux.regime,
      'ambient_state': self.ambient_state.as_report(),
      'ambient_normal_velocity_m_s': self.ambient_normal_velocity_m_s,
      'ambient_relative_normal_velocity_m_s': (
        self.ambient_relative_normal_velocity_m_s
      ),
      'ambient_tangential_velocity_m_s': self.ambient_tangential_velocity_m_s,
      'ambient_mass_flux_kg_m2_s': self.ambient_mass_flux_kg_m2_s,
      'ambient_normal_momentum_flux_Pa': self.ambient_normal_momentum_flux_Pa,
      'ambient_tangential_momentum_flux_Pa': (
        self.ambient_tangential_momentum_flux_Pa
      ),
      'ambient_total_energy_flux_W_m2': self.ambient_total_energy_flux_W_m2,
      'ambient_entropy_proxy_flux': self.ambient_entropy_proxy_flux,
      'mass_residual': self.mass_residual,
      'normal_momentum_residual': self.normal_momentum_residual,
      'tangential_momentum_residual': self.tangential_momentum_residual,
      'total_energy_residual': self.total_energy_residual,
      'entropy_proxy_residual': self.entropy_proxy_residual,
      'entropy_log_jump': self.entropy_log_jump,
      'entropy_inequality_violation': self.entropy_inequality_violation,
      'component_residuals': self.component_residuals,
      'maximum_component_residual': self.maximum_component_residual,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualSample:
  """Signed moving-control-volume residuals at one retained sample.

  ``MocReflectedDomainGlobalMixedRegimeNormalClosureSample`` historically
  retained only nonnegative relative residuals for local admission.  This
  companion value preserves the dimensional direction of each flux mismatch
  so a future simultaneous closure cannot mistake an improving magnitude for
  an equation-consistent update.  It is still local research evidence: the
  packet deliberately carries no global/free-boundary promotion authority.
  """

  sample_index: int
  point_m: tuple[float, float]
  signed_mass_flux_residual_kg_m2_s: float
  signed_normal_momentum_flux_residual_Pa: float
  signed_tangential_momentum_flux_residual_Pa: float
  signed_total_energy_flux_residual_W_m2: float
  signed_entropy_proxy_flux_residual: float
  entropy_log_jump: float
  entropy_inequality_violation: float
  normalized_component_residuals: tuple[float, ...]

  def __post_init__(self) -> None:
    if (
      isinstance(self.sample_index, bool)
      or not isinstance(self.sample_index, int)
      or self.sample_index < 0
    ):
      raise ValueError('sample_index must be a nonnegative integer')
    ####
    point = (float(self.point_m[0]), float(self.point_m[1]))
    if any(not isfinite(value) for value in point):
      raise ValueError('point_m must contain finite coordinates')
    ####
    signed_names = (
      'signed_mass_flux_residual_kg_m2_s',
      'signed_normal_momentum_flux_residual_Pa',
      'signed_tangential_momentum_flux_residual_Pa',
      'signed_total_energy_flux_residual_W_m2',
      'signed_entropy_proxy_flux_residual',
      'entropy_log_jump',
      'entropy_inequality_violation',
    )
    for name in signed_names:
      object.__setattr__(self, name, _finite(name, getattr(self, name)))
    ####
    if self.entropy_inequality_violation < 0.0:
      raise ValueError('entropy_inequality_violation must be nonnegative')
    ####
    normalized = tuple(
      _finite('normalized_component_residual', value)
      for value in self.normalized_component_residuals
    )
    if len(normalized) != 5 or any(value < 0.0 for value in normalized):
      raise ValueError(
        'normalized_component_residuals must contain five nonnegative values'
      )
    ####
    object.__setattr__(self, 'point_m', point)
    object.__setattr__(self, 'normalized_component_residuals', normalized)
  ####

  @property
  def signed_flux_residuals(self) -> tuple[float, ...]:
    """Return signed mass, momentum, energy, and entropy-flux channels."""

    return (
      self.signed_mass_flux_residual_kg_m2_s,
      self.signed_normal_momentum_flux_residual_Pa,
      self.signed_tangential_momentum_flux_residual_Pa,
      self.signed_total_energy_flux_residual_W_m2,
      self.signed_entropy_proxy_flux_residual,
    )
  ####

  @property
  def maximum_absolute_signed_flux_residual(self) -> float:
    return max(abs(value) for value in self.signed_flux_residuals)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'sample_index': self.sample_index,
      'point_m': list(self.point_m),
      'signed_mass_flux_residual_kg_m2_s': (
        self.signed_mass_flux_residual_kg_m2_s
      ),
      'signed_normal_momentum_flux_residual_Pa': (
        self.signed_normal_momentum_flux_residual_Pa
      ),
      'signed_tangential_momentum_flux_residual_Pa': (
        self.signed_tangential_momentum_flux_residual_Pa
      ),
      'signed_total_energy_flux_residual_W_m2': (
        self.signed_total_energy_flux_residual_W_m2
      ),
      'signed_entropy_proxy_flux_residual': (
        self.signed_entropy_proxy_flux_residual
      ),
      'entropy_log_jump': self.entropy_log_jump,
      'entropy_inequality_violation': self.entropy_inequality_violation,
      'signed_flux_residuals': self.signed_flux_residuals,
      'normalized_component_residuals': self.normalized_component_residuals,
      'maximum_absolute_signed_flux_residual': (
        self.maximum_absolute_signed_flux_residual
      ),
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalClosureResult:
  """Local normal-closure evidence with global promotion explicitly closed."""

  status: MocReflectedDomainGlobalMixedRegimeNormalClosureStatus
  request: MocReflectedDomainGlobalMixedRegimeNormalClosureRequest | None
  closure_samples: tuple[MocReflectedDomainGlobalMixedRegimeNormalClosureSample, ...] = ()
  interface_lineage_verified: bool = False
  interface_audit_verified: bool = False
  characteristic_compatibility_consumed: bool = False
  characteristic_compatibility_audit_verified: bool = False
  ambient_state_profile_consumed: bool = False
  ambient_state_equation_verified: bool = False
  component_fluxes_measured: bool = False
  entropy_inequality_checked: bool = False
  entropy_inequality_verified: bool = False
  componentwise_residual_gate_verified: bool = False
  normal_closure_equation_consumed: bool = False
  normal_closure_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeNormalClosureStatus,
    ):
      raise TypeError('status must be a typed normal-closure status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeNormalClosureRequest,
    ):
      raise TypeError('request must be a typed normal-closure request')
    ####
    samples = tuple(self.closure_samples)
    if any(
      not isinstance(
        sample,
        MocReflectedDomainGlobalMixedRegimeNormalClosureSample,
      )
      for sample in samples
    ):
      raise TypeError('closure_samples must contain typed normal-closure samples')
    ####
    object.__setattr__(self, 'closure_samples', samples)
    for name in (
      'interface_lineage_verified',
      'interface_audit_verified',
      'characteristic_compatibility_consumed',
      'characteristic_compatibility_audit_verified',
      'ambient_state_profile_consumed',
      'ambient_state_equation_verified',
      'component_fluxes_measured',
      'entropy_inequality_checked',
      'entropy_inequality_verified',
      'componentwise_residual_gate_verified',
      'normal_closure_equation_consumed',
      'normal_closure_verified',
      'canonical_free_boundary_verified',
      'global_coupling_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.canonical_free_boundary_verified or self.global_coupling_verified:
      raise ValueError('normal closure cannot claim canonical or global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('normal closure must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeNormalClosureStatus
      .CONVERGED_LOCAL_RESEARCH_NORMAL_CLOSURE
      and self.interface_lineage_verified
      and self.interface_audit_verified
      and self.characteristic_compatibility_consumed
      and self.characteristic_compatibility_audit_verified
      and self.ambient_state_profile_consumed
      and self.ambient_state_equation_verified
      and self.component_fluxes_measured
      and self.entropy_inequality_checked
      and self.entropy_inequality_verified
      and self.componentwise_residual_gate_verified
      and self.normal_closure_equation_consumed
      and self.normal_closure_verified
      and self.closure_samples
    )
  ####

  @property
  def maximum_component_residual(self) -> float | None:
    if not self.closure_samples:
      return None
    ####
    return max(sample.maximum_component_residual for sample in self.closure_samples)
  ####

  @property
  def maximum_entropy_inequality_violation(self) -> float | None:
    if not self.closure_samples:
      return None
    ####
    return max(
      sample.entropy_inequality_violation for sample in self.closure_samples
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_OPERATOR_ID,
      'model': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_MODEL,
      'status': self.status.value,
      'converged': self.converged,
      'closure_samples': [sample.as_report() for sample in self.closure_samples],
      'maximum_component_residual': self.maximum_component_residual,
      'maximum_entropy_inequality_violation': (
        self.maximum_entropy_inequality_violation
      ),
      'interface_lineage_verified': self.interface_lineage_verified,
      'interface_audit_verified': self.interface_audit_verified,
      'characteristic_compatibility_consumed': (
        self.characteristic_compatibility_consumed
      ),
      'characteristic_compatibility_audit_verified': (
        self.characteristic_compatibility_audit_verified
      ),
      'ambient_state_profile_consumed': self.ambient_state_profile_consumed,
      'ambient_state_equation_verified': self.ambient_state_equation_verified,
      'component_fluxes_measured': self.component_fluxes_measured,
      'entropy_inequality_checked': self.entropy_inequality_checked,
      'entropy_inequality_verified': self.entropy_inequality_verified,
      'componentwise_residual_gate_verified': (
        self.componentwise_residual_gate_verified
      ),
      'normal_closure_equation_consumed': self.normal_closure_equation_consumed,
      'normal_closure_verified': self.normal_closure_verified,
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'request': None if self.request is None else self.request.as_report(),
      'claim_status': (
        'research-only two-sided moving-interface normal closure; explicit '
        'ambient primitive state and gas-law lineage are required, while '
        'global/free-boundary closure and production promotion remain open'
      ),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacket:
  """A typed signed-residual packet bound to one exact local closure.

  This packet is the handoff boundary for the next simultaneous solver.  It
  retains dimensional signed channels and the nonnegative local admission
  magnitudes side by side.  It intentionally never reports canonical global
  coupling or production permission, even when every local residual is zero.
  """

  status: MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketStatus
  source_result: MocReflectedDomainGlobalMixedRegimeNormalClosureResult | None
  samples: tuple[MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualSample, ...] = ()
  component_names: tuple[str, ...] = (
    'mass_flux',
    'normal_momentum_flux',
    'tangential_momentum_flux',
    'total_energy_flux',
    'entropy_proxy_flux',
    'entropy_log_jump',
    'entropy_inequality_violation',
  )
  component_units: tuple[str, ...] = (
    'kg m^-2 s^-1',
    'Pa',
    'Pa',
    'W m^-2',
    'kg m^-2 s^-1 * Pa kg^-gamma',
    '1',
    '1',
  )
  source_result_lineage_verified: bool = False
  sample_lineage_verified: bool = False
  signed_flux_channels_retained: bool = False
  entropy_orientation_retained: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketStatus,
    ):
      raise TypeError('status must be a signed residual packet status')
    ####
    if self.source_result is not None and not isinstance(
      self.source_result,
      MocReflectedDomainGlobalMixedRegimeNormalClosureResult,
    ):
      raise TypeError('source_result must be a typed normal-closure result')
    ####
    samples = tuple(self.samples)
    if any(
      not isinstance(
        sample,
        MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualSample,
      )
      for sample in samples
    ):
      raise TypeError('samples must contain typed signed residual samples')
    ####
    if tuple(self.component_names) != (
      MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_RESIDUAL_CHANNELS
    ):
      raise ValueError('component_names do not match the signed packet contract')
    ####
    if tuple(self.component_units) != (
      MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_RESIDUAL_UNITS
    ):
      raise ValueError('component_units do not match the signed packet contract')
    ####
    indices = tuple(sample.sample_index for sample in samples)
    if indices != tuple(sorted(indices)) or len(set(indices)) != len(indices):
      raise ValueError(
        'signed residual sample indices must be ordered and unique'
      )
    ####
    for name in (
      'source_result_lineage_verified',
      'sample_lineage_verified',
      'signed_flux_channels_retained',
      'entropy_orientation_retained',
      'canonical_free_boundary_verified',
      'global_coupling_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.canonical_free_boundary_verified or self.global_coupling_verified:
      raise ValueError('signed local residual packets cannot claim global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('signed local residual packets must remain blocked')
    ####
    object.__setattr__(self, 'samples', samples)
    object.__setattr__(self, 'component_names', tuple(self.component_names))
    object.__setattr__(self, 'component_units', tuple(self.component_units))
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def packet_available(self) -> bool:
    return bool(
      self.source_result is not None
      and self.samples
      and self.source_result_lineage_verified
      and self.sample_lineage_verified
      and self.signed_flux_channels_retained
      and self.entropy_orientation_retained
    )
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketStatus
      .CONVERGED_RESEARCH_SIGNED_RESIDUAL_PACKET
      and self.packet_available
      and self.source_result is not None
      and self.source_result.converged
    )
  ####

  @property
  def maximum_absolute_signed_flux_residuals(self) -> tuple[float, ...]:
    if not self.samples:
      return ()
    ####
    return tuple(
      max(abs(sample.signed_flux_residuals[index]) for sample in self.samples)
      for index in range(5)
    )
  ####

  @property
  def maximum_entropy_log_jump(self) -> float | None:
    if not self.samples:
      return None
    ####
    return max(abs(sample.entropy_log_jump) for sample in self.samples)
  ####

  @property
  def maximum_entropy_inequality_violation(self) -> float | None:
    if not self.samples:
      return None
    ####
    return max(sample.entropy_inequality_violation for sample in self.samples)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_OPERATOR_ID,
      'status': self.status.value,
      'packet_available': self.packet_available,
      'converged': self.converged,
      'source_result_status': (
        None if self.source_result is None else self.source_result.status.value
      ),
      'source_result_converged': (
        None if self.source_result is None else self.source_result.converged
      ),
      'sample_count': len(self.samples),
      'component_names': self.component_names,
      'component_units': self.component_units,
      'maximum_absolute_signed_flux_residuals': (
        self.maximum_absolute_signed_flux_residuals
      ),
      'maximum_entropy_log_jump': self.maximum_entropy_log_jump,
      'maximum_entropy_inequality_violation': (
        self.maximum_entropy_inequality_violation
      ),
      'source_result_lineage_verified': self.source_result_lineage_verified,
      'sample_lineage_verified': self.sample_lineage_verified,
      'signed_flux_channels_retained': self.signed_flux_channels_retained,
      'entropy_orientation_retained': self.entropy_orientation_retained,
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'samples': tuple(sample.as_report() for sample in self.samples),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAudit:
  """Independent replay audit for one signed residual packet."""

  status: (
    MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAuditStatus
  )
  candidate: MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacket | None
  replay: MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacket | None
  source_result_replayed: bool = False
  sample_replay_verified: bool = False
  signed_channel_replay_verified: bool = False
  independent_replay_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAuditStatus,
    ):
      raise TypeError('status must be a signed residual packet audit status')
    ####
    for name in ('candidate', 'replay'):
      value = getattr(self, name)
      if value is not None and not isinstance(
        value,
        MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacket,
      ):
        raise TypeError(f'{name} must be a typed signed residual packet')
      ####
    ####
    for name in (
      'source_result_replayed',
      'sample_replay_verified',
      'signed_channel_replay_verified',
      'independent_replay_verified',
      'canonical_free_boundary_verified',
      'global_coupling_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.canonical_free_boundary_verified or self.global_coupling_verified:
      raise ValueError('signed packet audits cannot claim global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('signed packet audits must remain blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAuditStatus
      .VERIFIED_RESEARCH_SIGNED_RESIDUAL_PACKET
      and self.independent_replay_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_OPERATOR_ID,
      'audit_status': self.status.value,
      'converged': self.converged,
      'source_result_replayed': self.source_result_replayed,
      'sample_replay_verified': self.sample_replay_verified,
      'signed_channel_replay_verified': self.signed_channel_replay_verified,
      'independent_replay_verified': self.independent_replay_verified,
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'replay': None if self.replay is None else self.replay.as_report(),
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeNormalClosureAudit:
  """Independent replay of the local two-sided normal closure."""

  status: MocReflectedDomainGlobalMixedRegimeNormalClosureAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeNormalClosureResult | None
  replay: MocReflectedDomainGlobalMixedRegimeNormalClosureResult | None
  interface_lineage_replayed: bool = False
  compatibility_lineage_replayed: bool = False
  ambient_profile_replayed: bool = False
  flux_replay_verified: bool = False
  entropy_replay_verified: bool = False
  independent_normal_closure_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeNormalClosureAuditStatus,
    ):
      raise TypeError('status must be a typed normal-closure audit status')
    ####
    for name in ('candidate', 'replay'):
      value = getattr(self, name)
      if value is not None and not isinstance(
        value,
        MocReflectedDomainGlobalMixedRegimeNormalClosureResult,
      ):
        raise TypeError(f'{name} must be a typed normal-closure result')
      ####
    ####
    for name in (
      'interface_lineage_replayed',
      'compatibility_lineage_replayed',
      'ambient_profile_replayed',
      'flux_replay_verified',
      'entropy_replay_verified',
      'independent_normal_closure_verified',
      'canonical_free_boundary_verified',
      'global_coupling_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.canonical_free_boundary_verified or self.global_coupling_verified:
      raise ValueError('normal-closure audit cannot claim global closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('normal-closure audit must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeNormalClosureAuditStatus
      .VERIFIED_LOCAL_RESEARCH_NORMAL_CLOSURE
      and self.independent_normal_closure_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_NORMAL_CLOSURE_OPERATOR_ID,
      'audit_status': self.status.value,
      'converged': self.converged,
      'interface_lineage_replayed': self.interface_lineage_replayed,
      'compatibility_lineage_replayed': self.compatibility_lineage_replayed,
      'ambient_profile_replayed': self.ambient_profile_replayed,
      'flux_replay_verified': self.flux_replay_verified,
      'entropy_replay_verified': self.entropy_replay_verified,
      'independent_normal_closure_verified': (
        self.independent_normal_closure_verified
      ),
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'replay': None if self.replay is None else self.replay.as_report(),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeNormalClosureStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeNormalClosureRequest | None = None,
  **values: Any,
) -> MocReflectedDomainGlobalMixedRegimeNormalClosureResult:
  return MocReflectedDomainGlobalMixedRegimeNormalClosureResult(
    status=status,
    request=request,
    message=message,
    **values,
  )
####


def _ambient_fluxes(
  state: MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState,
  interface_flux: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceFluxSample,
  interface_normal_speed_m_s: float,
) -> tuple[float, float, float, float, float, float, float, float]:
  normal = interface_flux.normal_m
  tangent = interface_flux.tangent_m
  normal_velocity = (
    state.velocity_u_m_s * normal[0] + state.velocity_v_m_s * normal[1]
  )
  tangential_velocity = (
    state.velocity_u_m_s * tangent[0] + state.velocity_v_m_s * tangent[1]
  )
  relative_normal_velocity = normal_velocity - interface_normal_speed_m_s
  density = state.density_kg_m3
  pressure = state.static_pressure_Pa
  total_energy = state.total_energy_density_J_m3
  mass_flux = density * relative_normal_velocity
  normal_momentum_flux = (
    density * normal_velocity * relative_normal_velocity + pressure
  )
  tangential_momentum_flux = density * tangential_velocity * relative_normal_velocity
  total_energy_flux = (
    (total_energy + pressure) * normal_velocity
    - interface_normal_speed_m_s * total_energy
  )
  entropy_proxy_flux = mass_flux * state.entropy_proxy
  return (
    normal_velocity,
    relative_normal_velocity,
    tangential_velocity,
    mass_flux,
    normal_momentum_flux,
    tangential_momentum_flux,
    total_energy_flux,
    entropy_proxy_flux,
  )
####


def _interface_gamma(
  interface: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult,
) -> float:
  request = interface.request
  if request is None:
    raise ValueError('interface request is required to recover exact gamma')
  ####
  frame_request = request.characteristic_frame.request
  if frame_request is None:
    raise ValueError(
      'characteristic-frame request is required to recover exact gamma'
    )
  ####
  equation_result = frame_request.upstream_state_equation
  if equation_result.request is None:
    raise ValueError(
      'upstream state-equation request is required to recover exact gamma'
    )
  ####
  gamma = _finite('interface_gamma', equation_result.request.target_gamma)
  if gamma <= 1.0:
    raise ValueError('interface_gamma must be greater than one')
  ####
  return gamma
####


def _normal_shock_profile_failure(
  status: MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateRequest | None = None,
  **values: Any,
) -> MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateResult:
  return MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateResult(
    status=status,
    request=request,
    message=message,
    **values,
  )
####


def build_reflected_domain_global_mixed_regime_normal_shock_ambient_state_profile(
  request: MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateRequest,
) -> MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateResult:
  """Construct a local ideal-gas normal-shock downstream state profile.

  The transform is performed in the moving interface frame.  Tangential
  velocity is preserved, the normal relative velocity is reduced by the exact
  density ratio, and pressure/density use the ideal-gas Rankine--Hugoniot
  relations.  A non-supersonic normal component is a typed failure: it is not
  silently treated as a shock or filled from the ambient pressure target.
  """

  status_type = MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateStatus
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateRequest,
  ):
    return _normal_shock_profile_failure(
      status_type.INVALID_INPUT,
      'request must be a typed normal-shock ambient-state request',
    )
  ####
  interface = request.transonic_interface
  if not interface.converged:
    return _normal_shock_profile_failure(
      status_type.INTERFACE_REQUIRED,
      'normal-shock state construction requires a converged transonic interface',
      request=request,
    )
  ####
  interface_audit = request.transonic_interface_audit
  if (
    interface_audit.status
    is not MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAuditStatus
    .VERIFIED_LOCAL_RESEARCH_INTERFACE
    or not interface_audit.converged
  ):
    return _normal_shock_profile_failure(
      status_type.INTERFACE_AUDIT_REQUIRED,
      'normal-shock state construction requires an independently replayed '
      'interface audit',
      request=request,
      interface_lineage_verified=interface_audit.candidate is interface,
    )
  ####
  if interface_audit.candidate is not interface:
    return _normal_shock_profile_failure(
      status_type.INTERFACE_LINEAGE_FAILURE,
      'interface audit candidate must be the exact supplied interface object',
      request=request,
      interface_lineage_verified=False,
      interface_audit_verified=True,
    )
  ####
  interface_request = interface.request
  if interface_request is None:
    return _normal_shock_profile_failure(
      status_type.INTERFACE_REQUEST_REQUIRED,
      'normal-shock state construction requires the exact interface request '
      'for its moving-frame speed',
      request=request,
      interface_lineage_verified=True,
      interface_audit_verified=True,
    )
  ####
  interface_samples = tuple(interface.flux_samples)
  if not interface_samples:
    return _normal_shock_profile_failure(
      status_type.INTERFACE_REQUIRED,
      'normal-shock state construction requires at least one interface sample',
      request=request,
      interface_lineage_verified=True,
      interface_audit_verified=True,
    )
  ####
  try:
    gamma = _interface_gamma(interface)
    interface_speed = _finite(
      'interface_normal_speed_m_s',
      interface_request.interface_normal_speed_m_s,
    )
    samples: list[
      MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateSample
    ] = []
    ambient_states: list[
      MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState
    ] = []
    reference_gas_constant: float | None = None
    for interface_flux in interface_samples:
      frame = interface_flux.frame_sample
      gas_constant = _finite(
        'interface_specific_gas_constant_J_kg_K',
        frame.static_pressure_Pa
        / (frame.density_kg_m3 * frame.static_temperature_K),
      )
      if gas_constant <= 0.0:
        raise ValueError('interface-specific gas constant must be positive')
      ####
      if reference_gas_constant is None:
        reference_gas_constant = gas_constant
      elif (
        _relative_residual(gas_constant, reference_gas_constant)
        > request.state_tolerance
      ):
        raise ValueError(
          'interface samples do not retain one consistent ideal-gas constant'
        )
      ####
      sound_speed = sqrt(gamma * gas_constant * frame.static_temperature_K)
      upstream_relative_normal_velocity = _finite(
        'upstream_relative_normal_velocity_m_s',
        interface_flux.relative_normal_velocity_m_s,
      )
      upstream_normal_mach = abs(upstream_relative_normal_velocity) / sound_speed
      if upstream_normal_mach <= 1.0 + request.normal_mach_tolerance:
        return _normal_shock_profile_failure(
          status_type.NON_SUPERSONIC_NORMAL_COMPONENT,
          'normal-shock state construction requires a strictly supersonic '
          'upstream normal component at every sample',
          request=request,
          interface_lineage_verified=True,
          interface_audit_verified=True,
        )
      ####
      mach_squared = upstream_normal_mach * upstream_normal_mach
      density_ratio = (
        (gamma + 1.0) * mach_squared
        / ((gamma - 1.0) * mach_squared + 2.0)
      )
      pressure_ratio = 1.0 + (
        2.0 * gamma / (gamma + 1.0) * (mach_squared - 1.0)
      )
      temperature_ratio = pressure_ratio / density_ratio
      downstream_relative_normal_velocity = (
        upstream_relative_normal_velocity / density_ratio
      )
      downstream_normal_velocity = (
        interface_speed + downstream_relative_normal_velocity
      )
      downstream_tangential_velocity = interface_flux.tangential_velocity_m_s
      normal = interface_flux.normal_m
      tangent = interface_flux.tangent_m
      velocity_u = (
        downstream_normal_velocity * normal[0]
        + downstream_tangential_velocity * tangent[0]
      )
      velocity_v = (
        downstream_normal_velocity * normal[1]
        + downstream_tangential_velocity * tangent[1]
      )
      density = frame.density_kg_m3 * density_ratio
      pressure = frame.static_pressure_Pa * pressure_ratio
      temperature = frame.static_temperature_K * temperature_ratio
      ambient = MocReflectedDomainGlobalMixedRegimeNormalClosureAmbientState(
        sample_index=interface_flux.sample_index,
        point_m=interface_flux.point_m,
        density_kg_m3=density,
        velocity_u_m_s=velocity_u,
        velocity_v_m_s=velocity_v,
        static_pressure_Pa=pressure,
        static_temperature_K=temperature,
        gamma=gamma,
        specific_gas_constant_J_kg_K=gas_constant,
      )
      ambient_states.append(ambient)
      (
        _,
        ambient_relative_normal_velocity,
        _,
        ambient_mass_flux,
        ambient_normal_momentum_flux,
        ambient_tangential_momentum_flux,
        ambient_total_energy_flux,
        _,
      ) = _ambient_fluxes(ambient, interface_flux, interface_speed)
      entropy_log_jump = ambient.entropy_log_proxy - _entropy_log(
        frame.static_pressure_Pa,
        frame.density_kg_m3,
        gamma,
      )
      samples.append(
        MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateSample(
          sample_index=interface_flux.sample_index,
          interface_flux=interface_flux,
          ambient_state=ambient,
          upstream_normal_mach=upstream_normal_mach,
          density_ratio=density_ratio,
          pressure_ratio=pressure_ratio,
          temperature_ratio=temperature_ratio,
          upstream_relative_normal_velocity_m_s=upstream_relative_normal_velocity,
          downstream_relative_normal_velocity_m_s=ambient_relative_normal_velocity,
          mass_flux_residual=_relative_residual(
            interface_flux.mass_flux_kg_m2_s,
            ambient_mass_flux,
          ),
          normal_momentum_flux_residual=_relative_residual(
            interface_flux.normal_momentum_flux_Pa,
            ambient_normal_momentum_flux,
          ),
          tangential_momentum_flux_residual=_relative_residual(
            interface_flux.tangential_momentum_flux_Pa,
            ambient_tangential_momentum_flux,
          ),
          total_energy_flux_residual=_relative_residual(
            interface_flux.total_energy_flux_W_m2,
            ambient_total_energy_flux,
          ),
          entropy_log_jump=entropy_log_jump,
          entropy_inequality_violation=max(0.0, -entropy_log_jump),
        )
      )
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _normal_shock_profile_failure(
      status_type.SHOCK_RELATION_FAILURE,
      f'normal-shock Rankine-Hugoniot construction failed: {error}',
      request=request,
      interface_lineage_verified=True,
      interface_audit_verified=True,
    )
  ####
  typed_samples = tuple(samples)
  residual_gate = bool(
    typed_samples
    and all(
      sample.maximum_rankine_hugoniot_residual <= request.state_tolerance
      for sample in typed_samples
    )
  )
  entropy_gate = bool(
    typed_samples
    and all(
      sample.entropy_inequality_violation <= request.entropy_tolerance
      for sample in typed_samples
    )
  )
  status = (
    status_type.CONVERGED_LOCAL_RESEARCH_NORMAL_SHOCK_PROFILE
    if residual_gate and entropy_gate
    else status_type.COMPLETED_RESEARCH_NORMAL_SHOCK_PROFILE_WITH_OPEN_RESIDUAL
  )
  message = (
    'exact local ideal-gas normal-shock relations constructed a downstream '
    'primitive profile with Rankine-Hugoniot and entropy checks; global '
    'free-boundary closure remains open'
    if residual_gate and entropy_gate
    else 'normal-shock relations constructed a profile, but one or more '
    'Rankine-Hugoniot or entropy gates remain open'
  )
  return MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateResult(
    status=status,
    request=request,
    samples=typed_samples,
    ambient_state_profile=tuple(ambient_states),
    interface_lineage_verified=True,
    interface_audit_verified=True,
    normal_shock_equation_consumed=True,
    gas_law_verified=True,
    rankine_hugoniot_residuals_verified=residual_gate,
    entropy_increase_verified=entropy_gate,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=message,
  )
####


def audit_reflected_domain_global_mixed_regime_normal_shock_ambient_state_profile(
  result: MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateResult,
) -> MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAudit:
  """Replay and independently compare one local normal-shock profile."""

  audit_status = MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAuditStatus
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      replay=None,
      message='result must be a typed normal-shock ambient-state result',
    )
  ####
  if result.request is None or not result.converged:
    return MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      replay=None,
      message=(
        'independent replay requires a converged local normal-shock profile '
        'with its exact request retained'
      ),
    )
  ####
  try:
    replay = build_reflected_domain_global_mixed_regime_normal_shock_ambient_state_profile(
      result.request
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      replay=None,
      message=f'independent normal-shock replay raised: {error}',
    )
  ####
  request_replayed = replay.request is result.request
  profile_replayed = replay.ambient_state_profile == result.ambient_state_profile
  equation_replayed = bool(
    replay.normal_shock_equation_consumed
    == result.normal_shock_equation_consumed
    and replay.gas_law_verified == result.gas_law_verified
    and replay.rankine_hugoniot_residuals_verified
    == result.rankine_hugoniot_residuals_verified
  )
  entropy_replayed = bool(
    replay.entropy_increase_verified == result.entropy_increase_verified
    and replay.minimum_entropy_log_jump == result.minimum_entropy_log_jump
  )
  independent = bool(
    replay.converged
    and request_replayed
    and profile_replayed
    and equation_replayed
    and entropy_replayed
  )
  return MocReflectedDomainGlobalMixedRegimeNormalShockAmbientStateAudit(
    status=(
      audit_status.VERIFIED_LOCAL_RESEARCH_NORMAL_SHOCK_PROFILE
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    replay=replay,
    request_replayed=request_replayed,
    profile_replayed=profile_replayed,
    equation_replayed=equation_replayed,
    entropy_replayed=entropy_replayed,
    independent_profile_verified=independent,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=(
      'independent normal-shock replay matched the exact downstream profile '
      'and local equation gates'
      if independent
      else 'independent normal-shock replay did not match the candidate profile'
    ),
  )
####


def solve_reflected_domain_global_mixed_regime_normal_closure(
  request: MocReflectedDomainGlobalMixedRegimeNormalClosureRequest,
) -> MocReflectedDomainGlobalMixedRegimeNormalClosureResult:
  """Measure a strict two-sided local closure without global promotion."""

  status_type = MocReflectedDomainGlobalMixedRegimeNormalClosureStatus
  if not isinstance(request, MocReflectedDomainGlobalMixedRegimeNormalClosureRequest):
    return _failure(
      status_type.INVALID_INPUT,
      'request must be a typed normal-closure request',
    )
  ####
  interface = request.transonic_interface
  if not interface.converged:
    return _failure(
      status_type.INTERFACE_REQUIRED,
      'normal closure requires a converged transonic interface',
      request=request,
    )
  ####
  interface_audit = request.transonic_interface_audit
  if (
    interface_audit.status
    is not MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAuditStatus
    .VERIFIED_LOCAL_RESEARCH_INTERFACE
    or not interface_audit.converged
  ):
    return _failure(
      status_type.INTERFACE_AUDIT_REQUIRED,
      'normal closure requires an independently replayed interface audit',
      request=request,
      interface_lineage_verified=interface_audit.candidate is interface,
    )
  ####
  if interface_audit.candidate is not interface:
    return _failure(
      status_type.INTERFACE_LINEAGE_FAILURE,
      'interface audit candidate must be the exact supplied interface object',
      request=request,
      interface_lineage_verified=False,
      interface_audit_verified=True,
    )
  ####
  compatibility = request.characteristic_compatibility
  if compatibility is None or not compatibility.converged:
    return _failure(
      status_type.CHARACTERISTIC_COMPATIBILITY_REQUIRED,
      'normal closure requires a converged admitted incoming-family '
      'compatibility result; subsonic data cannot be coerced into it',
      request=request,
      interface_lineage_verified=True,
      interface_audit_verified=True,
    )
  ####
  compatibility_audit = request.characteristic_compatibility_audit
  if compatibility_audit is None or not compatibility_audit.converged:
    return _failure(
      status_type.CHARACTERISTIC_COMPATIBILITY_AUDIT_REQUIRED,
      'normal closure requires an independently replayed compatibility audit',
      request=request,
      interface_lineage_verified=True,
      interface_audit_verified=True,
      characteristic_compatibility_consumed=True,
    )
  ####
  compatibility_request = compatibility.request
  equation_request = (
    None
    if compatibility_request is None
    else compatibility_request.equation_request
  )
  compatibility_interface = (
    None if equation_request is None else equation_request.transonic_interface
  )
  compatibility_interface_audit = (
    None
    if equation_request is None
    else equation_request.transonic_interface_audit
  )
  if (
    compatibility_audit.candidate is not compatibility
    or compatibility_interface is not interface
    or compatibility_interface_audit is not interface_audit
  ):
    return _failure(
      status_type.CHARACTERISTIC_COMPATIBILITY_LINEAGE_FAILURE,
      'compatibility must retain the exact interface and interface-audit '
      'objects supplied to normal closure',
      request=request,
      interface_lineage_verified=True,
      interface_audit_verified=True,
      characteristic_compatibility_consumed=True,
      characteristic_compatibility_audit_verified=False,
    )
  ####
  ambient_profile = request.ambient_state_profile
  if ambient_profile is None or not ambient_profile:
    return _failure(
      status_type.AMBIENT_STATE_REQUIRED,
      'normal closure requires an explicit ambient density, velocity, '
      'pressure, temperature, gamma, and gas-law state at every sample',
      request=request,
      interface_lineage_verified=True,
      interface_audit_verified=True,
      characteristic_compatibility_consumed=True,
      characteristic_compatibility_audit_verified=True,
    )
  ####
  interface_samples = tuple(interface.flux_samples)
  if len(ambient_profile) != len(interface_samples):
    return _failure(
      status_type.AMBIENT_STATE_LINEAGE_FAILURE,
      'ambient state profile must cover every exact interface sample once',
      request=request,
      interface_lineage_verified=True,
      interface_audit_verified=True,
      characteristic_compatibility_consumed=True,
      characteristic_compatibility_audit_verified=True,
    )
  ####
  closure_samples: list[MocReflectedDomainGlobalMixedRegimeNormalClosureSample] = []
  try:
    interface_gamma = _interface_gamma(interface)
    for interface_flux, ambient in zip(
      interface_samples,
      ambient_profile,
      strict=True,
    ):
      if ambient.sample_index != interface_flux.sample_index:
        return _failure(
          status_type.AMBIENT_STATE_LINEAGE_FAILURE,
          'ambient sample indices must exactly match interface sample indices',
          request=request,
          interface_lineage_verified=True,
          interface_audit_verified=True,
          characteristic_compatibility_consumed=True,
          characteristic_compatibility_audit_verified=True,
          ambient_state_profile_consumed=True,
        )
      ####
      point_delta = hypot(
        ambient.point_m[0] - interface_flux.point_m[0],
        ambient.point_m[1] - interface_flux.point_m[1],
      )
      if point_delta > request.point_tolerance_m:
        return _failure(
          status_type.AMBIENT_STATE_LINEAGE_FAILURE,
          'ambient state points must match exact interface points within the '
          'declared tolerance',
          request=request,
          interface_lineage_verified=True,
          interface_audit_verified=True,
          characteristic_compatibility_consumed=True,
          characteristic_compatibility_audit_verified=True,
          ambient_state_profile_consumed=True,
        )
      ####
      interior_frame = interface_flux.frame_sample
      gamma_residual = _relative_residual(ambient.gamma, interface_gamma)
      interior_gas_constant = (
        interior_frame.static_pressure_Pa
        / (interior_frame.density_kg_m3 * interior_frame.static_temperature_K)
      )
      gas_constant_residual = _relative_residual(
        ambient.specific_gas_constant_J_kg_K,
        interior_gas_constant,
      )
      ambient_eos_pressure = (
        ambient.density_kg_m3
        * ambient.specific_gas_constant_J_kg_K
        * ambient.static_temperature_K
      )
      eos_residual = _relative_residual(
        ambient.static_pressure_Pa,
        ambient_eos_pressure,
      )
      if (
        gamma_residual > request.state_tolerance
        or gas_constant_residual > request.state_tolerance
        or eos_residual > request.state_tolerance
      ):
        return _failure(
          status_type.AMBIENT_STATE_EQUATION_FAILURE,
          'ambient state must satisfy the supplied gas law and exact interior '
          'gamma/gas-constant lineage before flux closure',
          request=request,
          interface_lineage_verified=True,
          interface_audit_verified=True,
          characteristic_compatibility_consumed=True,
          characteristic_compatibility_audit_verified=True,
          ambient_state_profile_consumed=True,
          ambient_state_equation_verified=False,
        )
      ####
      (
        ambient_normal_velocity,
        ambient_relative_normal_velocity,
        ambient_tangential_velocity,
        ambient_mass_flux,
        ambient_normal_momentum_flux,
        ambient_tangential_momentum_flux,
        ambient_total_energy_flux,
        ambient_entropy_proxy_flux,
      ) = _ambient_fluxes(
        ambient,
        interface_flux,
        interface.request.interface_normal_speed_m_s,  # type: ignore[union-attr]
      )
      entropy_log_jump = ambient.entropy_log_proxy - _entropy_log(
        interface_flux.static_pressure_Pa,
        interface_flux.density_kg_m3,
        interface_gamma,
      )
      entropy_inequality_violation = max(
        0.0,
        -request.entropy_increase_sign * entropy_log_jump,
      )
      closure_samples.append(
        MocReflectedDomainGlobalMixedRegimeNormalClosureSample(
          sample_index=interface_flux.sample_index,
          interface_flux=interface_flux,
          ambient_state=ambient,
          ambient_normal_velocity_m_s=ambient_normal_velocity,
          ambient_relative_normal_velocity_m_s=ambient_relative_normal_velocity,
          ambient_tangential_velocity_m_s=ambient_tangential_velocity,
          ambient_mass_flux_kg_m2_s=ambient_mass_flux,
          ambient_normal_momentum_flux_Pa=ambient_normal_momentum_flux,
          ambient_tangential_momentum_flux_Pa=ambient_tangential_momentum_flux,
          ambient_total_energy_flux_W_m2=ambient_total_energy_flux,
          ambient_entropy_proxy_flux=ambient_entropy_proxy_flux,
          mass_residual=_relative_residual(
            interface_flux.mass_flux_kg_m2_s,
            ambient_mass_flux,
          ),
          normal_momentum_residual=_relative_residual(
            interface_flux.normal_momentum_flux_Pa,
            ambient_normal_momentum_flux,
          ),
          tangential_momentum_residual=_relative_residual(
            interface_flux.tangential_momentum_flux_Pa,
            ambient_tangential_momentum_flux,
          ),
          total_energy_residual=_relative_residual(
            interface_flux.total_energy_flux_W_m2,
            ambient_total_energy_flux,
          ),
          entropy_proxy_residual=_relative_residual(
            interface_flux.entropy_proxy_flux,
            ambient_entropy_proxy_flux,
          ),
          entropy_log_jump=entropy_log_jump,
          entropy_inequality_violation=entropy_inequality_violation,
        )
      )
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.FLUX_DECOMPOSITION_FAILURE,
      f'two-sided normal-closure flux decomposition failed: {error}',
      request=request,
      interface_lineage_verified=True,
      interface_audit_verified=True,
      characteristic_compatibility_consumed=True,
      characteristic_compatibility_audit_verified=True,
      ambient_state_profile_consumed=True,
      ambient_state_equation_verified=False,
    )
  ####
  samples = tuple(closure_samples)
  component_gate = bool(
    samples
    and all(
      sample.maximum_component_residual <= request.component_tolerance
      for sample in samples
    )
  )
  entropy_gate = bool(
    samples
    and all(
      sample.entropy_inequality_violation <= request.entropy_tolerance
      for sample in samples
    )
  )
  normal_closure_verified = bool(component_gate and entropy_gate)
  status = (
    status_type.CONVERGED_LOCAL_RESEARCH_NORMAL_CLOSURE
    if normal_closure_verified
    else status_type.COMPLETED_RESEARCH_NORMAL_CLOSURE_WITH_OPEN_RESIDUAL
  )
  message = (
    'explicit ambient primitive state closed moving-interface mass, normal '
    'and tangential momentum, energy, entropy-proxy, and oriented entropy '
    'channels locally; global/free-boundary closure remains open'
    if normal_closure_verified
    else 'two-sided fluxes were measured, but one or more component or entropy '
    'gates remain open; no normal or global closure claim is made'
  )
  return MocReflectedDomainGlobalMixedRegimeNormalClosureResult(
    status=status,
    request=request,
    closure_samples=samples,
    interface_lineage_verified=True,
    interface_audit_verified=True,
    characteristic_compatibility_consumed=True,
    characteristic_compatibility_audit_verified=True,
    ambient_state_profile_consumed=True,
    ambient_state_equation_verified=True,
    component_fluxes_measured=True,
    entropy_inequality_checked=True,
    entropy_inequality_verified=entropy_gate,
    componentwise_residual_gate_verified=component_gate,
    normal_closure_equation_consumed=True,
    normal_closure_verified=normal_closure_verified,
    canonical_free_boundary_verified=False,
    global_coupling_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=message,
  )
####


def audit_reflected_domain_global_mixed_regime_normal_closure(
  result: MocReflectedDomainGlobalMixedRegimeNormalClosureResult,
) -> MocReflectedDomainGlobalMixedRegimeNormalClosureAudit:
  """Replay the exact normal-closure request and compare every channel."""

  audit_status = MocReflectedDomainGlobalMixedRegimeNormalClosureAuditStatus
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeNormalClosureResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeNormalClosureAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      replay=None,
      message='result must be a typed normal-closure result',
    )
  ####
  if result.request is None or not result.converged:
    return MocReflectedDomainGlobalMixedRegimeNormalClosureAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      replay=None,
      message=(
        'independent replay requires a locally converged normal closure with '
        'its exact request retained'
      ),
    )
  ####
  try:
    replay = solve_reflected_domain_global_mixed_regime_normal_closure(
      result.request
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeNormalClosureAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      replay=None,
      message=f'independent normal-closure replay raised: {error}',
    )
  ####
  interface_lineage = bool(
    replay.request is result.request
    and replay.interface_lineage_verified == result.interface_lineage_verified
    and replay.interface_audit_verified == result.interface_audit_verified
  )
  compatibility_lineage = bool(
    replay.characteristic_compatibility_consumed
    == result.characteristic_compatibility_consumed
    and replay.characteristic_compatibility_audit_verified
    == result.characteristic_compatibility_audit_verified
  )
  ambient_profile = bool(
    replay.ambient_state_profile_consumed == result.ambient_state_profile_consumed
    and replay.ambient_state_equation_verified
    == result.ambient_state_equation_verified
  )
  fluxes = bool(
    replay.closure_samples == result.closure_samples
    and replay.component_fluxes_measured == result.component_fluxes_measured
    and replay.componentwise_residual_gate_verified
    == result.componentwise_residual_gate_verified
  )
  entropy = bool(
    replay.entropy_inequality_checked == result.entropy_inequality_checked
    and replay.entropy_inequality_verified == result.entropy_inequality_verified
    and replay.maximum_entropy_inequality_violation
    == result.maximum_entropy_inequality_violation
  )
  independent = bool(
    interface_lineage
    and compatibility_lineage
    and ambient_profile
    and fluxes
    and entropy
    and replay.normal_closure_verified == result.normal_closure_verified
  )
  return MocReflectedDomainGlobalMixedRegimeNormalClosureAudit(
    status=(
      audit_status.VERIFIED_LOCAL_RESEARCH_NORMAL_CLOSURE
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    replay=replay,
    interface_lineage_replayed=interface_lineage,
    compatibility_lineage_replayed=compatibility_lineage,
    ambient_profile_replayed=ambient_profile,
    flux_replay_verified=fluxes,
    entropy_replay_verified=entropy,
    independent_normal_closure_verified=independent,
    canonical_free_boundary_verified=False,
    global_coupling_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=(
      'independent replay reproduced the exact two-sided ambient state, '
      'moving flux channels, component residuals, and entropy inequality'
      if independent
      else 'independent replay did not reproduce every retained normal-closure '
      'channel'
    ),
  )
####


def _signed_residual_packet_failure(
  status: MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketStatus,
  message: str,
  *,
  source_result: MocReflectedDomainGlobalMixedRegimeNormalClosureResult | None = None,
  **values: Any,
) -> MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacket:
  return MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacket(
    status=status,
    source_result=source_result,
    message=message,
    **values,
  )
####


def build_reflected_domain_global_mixed_regime_normal_closure_signed_residual_packet(
  result: MocReflectedDomainGlobalMixedRegimeNormalClosureResult,
) -> MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacket:
  """Package dimensional signed flux residuals from one exact local result.

  The packet is intentionally a projection of the retained interface and
  ambient states; it never recomputes a pressure-only target or manufactures a
  sign from an absolute residual.  An open local result is retained as an
  explicitly open packet so a future simultaneous solver can inspect its
  direction without treating it as an admitted closure.
  """

  status_type = (
    MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketStatus
  )
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeNormalClosureResult,
  ):
    return _signed_residual_packet_failure(
      status_type.INVALID_INPUT,
      'result must be a typed normal-closure result',
    )
  ####
  request = result.request
  if request is None or not result.closure_samples:
    return _signed_residual_packet_failure(
      status_type.SOURCE_RESULT_FAILURE,
      'signed residual packaging requires a retained request and measured '
      'normal-closure samples',
      source_result=result,
    )
  ####
  signed_samples: list[
    MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualSample
  ] = []
  try:
    for sample in result.closure_samples:
      interface = sample.interface_flux
      signed_samples.append(
        MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualSample(
          sample_index=sample.sample_index,
          point_m=interface.point_m,
          signed_mass_flux_residual_kg_m2_s=(
            interface.mass_flux_kg_m2_s - sample.ambient_mass_flux_kg_m2_s
          ),
          signed_normal_momentum_flux_residual_Pa=(
            interface.normal_momentum_flux_Pa
            - sample.ambient_normal_momentum_flux_Pa
          ),
          signed_tangential_momentum_flux_residual_Pa=(
            interface.tangential_momentum_flux_Pa
            - sample.ambient_tangential_momentum_flux_Pa
          ),
          signed_total_energy_flux_residual_W_m2=(
            interface.total_energy_flux_W_m2
            - sample.ambient_total_energy_flux_W_m2
          ),
          signed_entropy_proxy_flux_residual=(
            interface.entropy_proxy_flux - sample.ambient_entropy_proxy_flux
          ),
          entropy_log_jump=sample.entropy_log_jump,
          entropy_inequality_violation=sample.entropy_inequality_violation,
          normalized_component_residuals=sample.component_residuals,
        )
      )
    ####
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _signed_residual_packet_failure(
      status_type.LINEAGE_FAILURE,
      f'signed residual packaging failed while retaining exact flux lineage: {error}',
      source_result=result,
    )
  ####
  samples = tuple(signed_samples)
  expected_indices = tuple(sample.sample_index for sample in result.closure_samples)
  actual_indices = tuple(sample.sample_index for sample in samples)
  source_lineage = bool(
    result.interface_lineage_verified
    and result.interface_audit_verified
    and result.characteristic_compatibility_consumed
    and result.characteristic_compatibility_audit_verified
    and result.ambient_state_profile_consumed
    and request.entropy_increase_sign in (-1, 1)
  )
  sample_lineage = bool(
    expected_indices == actual_indices
    and all(
      sample.sample_index == source.sample_index
      and sample.point_m == source.interface_flux.point_m
      and source.sample_index == source.ambient_state.sample_index
      for sample, source in zip(samples, result.closure_samples, strict=True)
    )
  )
  if not source_lineage or not sample_lineage:
    return _signed_residual_packet_failure(
      status_type.LINEAGE_FAILURE,
      'signed residual packet could not prove exact interface, ambient, and '
      'entropy-orientation lineage',
      source_result=result,
      samples=samples,
      source_result_lineage_verified=source_lineage,
      sample_lineage_verified=sample_lineage,
      signed_flux_channels_retained=False,
      entropy_orientation_retained=False,
    )
  ####
  source_open = not result.converged
  return MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacket(
    status=(
      status_type.COMPLETED_RESEARCH_SIGNED_RESIDUAL_PACKET_WITH_OPEN_SOURCE
      if source_open
      else status_type.CONVERGED_RESEARCH_SIGNED_RESIDUAL_PACKET
    ),
    source_result=result,
    samples=samples,
    source_result_lineage_verified=True,
    sample_lineage_verified=True,
    signed_flux_channels_retained=True,
    entropy_orientation_retained=True,
    canonical_free_boundary_verified=False,
    global_coupling_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=(
      'signed dimensional mass, normal/tangential momentum, energy, and '
      'entropy channels retained from the exact local normal closure; '
      'global/free-boundary promotion remains closed'
      if not source_open
      else 'signed dimensional residuals retained from an open local normal '
      'closure for research diagnosis; no local or global promotion is made'
    ),
  )
####


def audit_reflected_domain_global_mixed_regime_normal_closure_signed_residual_packet(
  packet: MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacket,
) -> MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAudit:
  """Replay signed residual packaging from the exact retained result."""

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAuditStatus
  )
  if not isinstance(
    packet,
    MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacket,
  ):
    return MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      replay=None,
      message='packet must be a typed signed residual packet',
    )
  ####
  if packet.source_result is None:
    return MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=packet,
      replay=None,
      message='signed residual packet must retain its exact source result',
    )
  ####
  try:
    replay = (
      build_reflected_domain_global_mixed_regime_normal_closure_signed_residual_packet(
        packet.source_result
      )
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=packet,
      replay=None,
      message=f'signed residual packet replay raised: {error}',
    )
  ####
  source_result_replayed = bool(replay.source_result is packet.source_result)
  sample_replay_verified = bool(replay.samples == packet.samples)
  signed_channel_replay_verified = bool(
    replay.component_names == packet.component_names
    and replay.component_units == packet.component_units
    and replay.signed_flux_channels_retained
    == packet.signed_flux_channels_retained
    and replay.entropy_orientation_retained == packet.entropy_orientation_retained
  )
  independent = bool(
    source_result_replayed
    and sample_replay_verified
    and signed_channel_replay_verified
    and replay.packet_available == packet.packet_available
    and replay.status == packet.status
  )
  return MocReflectedDomainGlobalMixedRegimeNormalClosureSignedResidualPacketAudit(
    status=(
      audit_status.VERIFIED_RESEARCH_SIGNED_RESIDUAL_PACKET
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=packet,
    replay=replay,
    source_result_replayed=source_result_replayed,
    sample_replay_verified=sample_replay_verified,
    signed_channel_replay_verified=signed_channel_replay_verified,
    independent_replay_verified=independent,
    canonical_free_boundary_verified=False,
    global_coupling_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=(
      'independent replay reproduced every signed local flux channel and '
      'source lineage'
      if independent
      else 'independent replay did not reproduce the signed residual packet'
    ),
  )
####
