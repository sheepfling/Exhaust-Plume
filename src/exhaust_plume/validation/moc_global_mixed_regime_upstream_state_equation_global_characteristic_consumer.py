"""Consume an exact upstream state target through the global MOC path.

The upstream interface-strip equation retains a dimensional conservative state
and an entropy target.  The existing characteristic/free-boundary operators
accept a different frame, so this module is the explicit bridge between them:

``conservative state + entropy -> primitive frame -> transonic flux frame
-> incoming characteristic handoff -> local characteristic free boundary``.

Every conversion is performed by the existing typed operator for that frame.
The bridge refuses an all-subsonic or mixed trace before a characteristic
equation is attempted; it never manufactures a ``CharacteristicState`` and it
never projects the state target onto pressure.  The ambient-pressure profile
is an independent boundary condition for the characteristic march, not a
replacement for the conservative/entropy target.

This is a solver-owned global-MOC research consumer, not canonical moving/global
closure.  The outer result records successful consumption of the full state
through the characteristic path while keeping global, canonical, production,
shock-cell, Signature, and FPA gates closed.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite
from typing import Any

from exhaust_plume.models.moc.global_mixed_regime_characteristic_free_boundary import (
  MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryAudit,
  MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryPressureSample,
  MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryRequest,
  MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryResult,
  audit_reflected_domain_global_mixed_regime_characteristic_free_boundary,
  solve_reflected_domain_global_mixed_regime_characteristic_free_boundary,
)
from exhaust_plume.models.moc.global_mixed_regime_transonic_interface import (
  MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit,
  MocReflectedDomainGlobalMixedRegimeTransonicInterfaceRequest,
  MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult,
  audit_reflected_domain_global_mixed_regime_transonic_interface,
  solve_reflected_domain_global_mixed_regime_transonic_interface,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_characteristic_compatibility import (
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityAudit,
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityRequest,
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityResult,
  audit_reflected_domain_global_mixed_regime_upstream_characteristic_compatibility,
  consume_reflected_domain_global_mixed_regime_upstream_characteristic_compatibility,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_characteristic_equation import (
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationAudit,
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationRequest,
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationResult,
  admit_reflected_domain_global_mixed_regime_upstream_characteristic_equation,
  audit_reflected_domain_global_mixed_regime_upstream_characteristic_equation,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_characteristic_frame import (
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameAudit,
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameRequest,
  MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameResult,
  audit_reflected_domain_global_mixed_regime_upstream_characteristic_frame,
  build_reflected_domain_global_mixed_regime_upstream_characteristic_frame,
)
from exhaust_plume.models.moc.global_mixed_regime_upstream_state_equation import (
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit,
  MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
  audit_reflected_domain_global_mixed_regime_upstream_state_equation,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
)
from exhaust_plume.models.moc.primitives import CharacteristicFamily
from exhaust_plume.validation.moc_global_mixed_regime_shock_frontier_refinement import (
  MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_GLOBAL_CHARACTERISTIC_CONSUMER_OPERATOR_ID',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerStatus',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerRequest',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerResult',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAuditStatus',
  'MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAudit',
  'build_reflected_domain_global_mixed_regime_upstream_state_equation_global_characteristic_consumer_request_from_frontier_step',
  'consume_reflected_domain_global_mixed_regime_upstream_state_equation_global_characteristic_path',
  'audit_reflected_domain_global_mixed_regime_upstream_state_equation_global_characteristic_path',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_GLOBAL_CHARACTERISTIC_CONSUMER_OPERATOR_ID = (
  'op.moc.reflected-domain.global-mixed-regime-upstream-state-equation-global-characteristic-consumer-v1'
)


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
    raise ValueError(f'{name} must be finite and positive')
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
  if hypot(*point) <= 0.0:
    raise ValueError(f'{name} must be nonzero')
  ####
  return point
####


class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerStatus(
  str,
  Enum,
):
  """Typed outcomes of the full-state global characteristic bridge."""

  CONVERGED_LOCAL_RESEARCH_GLOBAL_CHARACTERISTIC_CONSUMER = (
    'converged-local-research-global-characteristic-state-consumer'
  )
  COMPLETED_RESEARCH_GLOBAL_CHARACTERISTIC_CONSUMER_WITH_OPEN_RESIDUAL = (
    'completed-research-global-characteristic-state-consumer-with-open-residual'
  )
  INVALID_INPUT = 'invalid_input'
  STATE_EQUATION_REQUIRED = 'global-characteristic-consumer-state-equation-required'
  STATE_EQUATION_AUDIT_REQUIRED = (
    'global-characteristic-consumer-state-equation-audit-required'
  )
  CHARACTERISTIC_FRAME_FAILURE = (
    'global-characteristic-consumer-characteristic-frame-failure'
  )
  MIXED_REGIME_CHARACTERISTIC_REQUIRED = (
    'global-characteristic-consumer-mixed-regime-characteristic-equation-required'
  )
  INTERFACE_FAILURE = 'global-characteristic-consumer-interface-failure'
  INTERFACE_AUDIT_REQUIRED = (
    'global-characteristic-consumer-interface-audit-required'
  )
  CHARACTERISTIC_EQUATION_FAILURE = (
    'global-characteristic-consumer-characteristic-equation-failure'
  )
  CHARACTERISTIC_EQUATION_AUDIT_REQUIRED = (
    'global-characteristic-consumer-characteristic-equation-audit-required'
  )
  COMPATIBILITY_FAILURE = 'global-characteristic-consumer-compatibility-failure'
  COMPATIBILITY_AUDIT_REQUIRED = (
    'global-characteristic-consumer-compatibility-audit-required'
  )
  FREE_BOUNDARY_FAILURE = 'global-characteristic-consumer-free-boundary-failure'
  FREE_BOUNDARY_AUDIT_REQUIRED = (
    'global-characteristic-consumer-free-boundary-audit-required'
  )
####


class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAuditStatus(
  str,
  Enum,
):
  """Typed outcomes of an independent full-path replay."""

  VERIFIED_RESEARCH_GLOBAL_CHARACTERISTIC_CONSUMER = (
    'verified-research-global-characteristic-state-consumer'
  )
  INVALID_INPUT = 'invalid_input'
  REPLAY_FAILURE = 'global-characteristic-consumer-audit-replay-failure'
  LINEAGE_FAILURE = 'global-characteristic-consumer-audit-lineage-failure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerRequest:
  """Exact controls for one state-to-global-characteristic consumption."""

  upstream_state_equation: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult
  interface_normals_m: tuple[tuple[float, float], ...]
  ambient_pressure_Pa: float
  ambient_pressure_profile: tuple[
    MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryPressureSample,
    ...
  ]
  incoming_family: CharacteristicFamily = CharacteristicFamily.PLUS
  incoming_normal_sign: float = 1.0
  boundary_family: CharacteristicFamily = CharacteristicFamily.PLUS
  interface_normal_speed_m_s: float = 0.0
  frame_entropy_tolerance: float = 1.0e-8
  frame_state_tolerance: float = 1.0e-10
  frame_sonic_tolerance: float = 1.0e-8
  interface_normal_tolerance: float = 1.0e-8
  interface_state_tolerance: float = 1.0e-8
  interface_sonic_tolerance: float = 1.0e-8
  interface_component_tolerance: float = 1.0e-6
  compatibility_invariant_tolerance: float = 1.0e-8
  compatibility_geometry_tolerance: float = 1.0e-2
  compatibility_forward_margin_tolerance_m: float = 1.0e-10
  free_boundary_position_tolerance_m: float = 1.0e-10
  free_boundary_pressure_tolerance: float = 1.0e-10
  free_boundary_tangent_tolerance_rad: float = 1.0e-8
  free_boundary_geometry_tolerance: float = 1.0e-8
  maximum_free_boundary_iterations: int = 16
  source: str = (
    'research-global-mixed-regime-upstream-state-equation-global-characteristic-consumer-v1'
  )

  def __post_init__(self) -> None:
    if not isinstance(
      self.upstream_state_equation,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
    ):
      raise TypeError('upstream_state_equation must be a typed state equation')
    ####
    normals = tuple(
      _point(normal, f'interface_normals_m[{index}]')
      for index, normal in enumerate(self.interface_normals_m)
    )
    if len(normals) < 2:
      raise ValueError('interface_normals_m must contain at least two normals')
    ####
    object.__setattr__(self, 'interface_normals_m', normals)
    profile = tuple(self.ambient_pressure_profile)
    if not profile:
      raise ValueError('ambient_pressure_profile must not be empty')
    ####
    if any(
      not isinstance(
        sample,
        MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryPressureSample,
      )
      for sample in profile
    ):
      raise TypeError('ambient_pressure_profile must contain typed pressure samples')
    ####
    object.__setattr__(self, 'ambient_pressure_profile', profile)
    for name in (
      'ambient_pressure_Pa',
      'frame_entropy_tolerance',
      'frame_state_tolerance',
      'frame_sonic_tolerance',
      'interface_normal_tolerance',
      'interface_state_tolerance',
      'interface_sonic_tolerance',
      'interface_component_tolerance',
      'compatibility_invariant_tolerance',
      'compatibility_geometry_tolerance',
      'compatibility_forward_margin_tolerance_m',
      'free_boundary_position_tolerance_m',
      'free_boundary_pressure_tolerance',
      'free_boundary_tangent_tolerance_rad',
      'free_boundary_geometry_tolerance',
    ):
      object.__setattr__(self, name, _positive(name, getattr(self, name)))
    ####
    object.__setattr__(
      self,
      'interface_normal_speed_m_s',
      _finite('interface_normal_speed_m_s', self.interface_normal_speed_m_s),
    )
    for name in ('incoming_family', 'boundary_family'):
      if not isinstance(getattr(self, name), CharacteristicFamily):
        raise TypeError(f'{name} must be a CharacteristicFamily')
      ####
    ####
    normal_sign = _finite('incoming_normal_sign', self.incoming_normal_sign)
    if abs(abs(normal_sign) - 1.0) > 1.0e-12:
      raise ValueError('incoming_normal_sign must be either -1 or +1')
    ####
    object.__setattr__(self, 'incoming_normal_sign', normal_sign)
    if (
      isinstance(self.maximum_free_boundary_iterations, bool)
      or not isinstance(self.maximum_free_boundary_iterations, int)
      or self.maximum_free_boundary_iterations < 1
    ):
      raise ValueError('maximum_free_boundary_iterations must be positive')
    ####
    source = str(self.source)
    if not source:
      raise ValueError('source must be non-empty')
    ####
    object.__setattr__(self, 'source', source)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_GLOBAL_CHARACTERISTIC_CONSUMER_OPERATOR_ID,
      'upstream_state_equation_status': self.upstream_state_equation.status.value,
      'interface_normals_m': [list(normal) for normal in self.interface_normals_m],
      'ambient_pressure_Pa': self.ambient_pressure_Pa,
      'ambient_pressure_profile': [
        sample.as_report() for sample in self.ambient_pressure_profile
      ],
      'incoming_family': self.incoming_family.value,
      'incoming_normal_sign': self.incoming_normal_sign,
      'boundary_family': self.boundary_family.value,
      'interface_normal_speed_m_s': self.interface_normal_speed_m_s,
      'frame_entropy_tolerance': self.frame_entropy_tolerance,
      'frame_state_tolerance': self.frame_state_tolerance,
      'frame_sonic_tolerance': self.frame_sonic_tolerance,
      'interface_normal_tolerance': self.interface_normal_tolerance,
      'interface_state_tolerance': self.interface_state_tolerance,
      'interface_sonic_tolerance': self.interface_sonic_tolerance,
      'interface_component_tolerance': self.interface_component_tolerance,
      'compatibility_invariant_tolerance': self.compatibility_invariant_tolerance,
      'compatibility_geometry_tolerance': self.compatibility_geometry_tolerance,
      'compatibility_forward_margin_tolerance_m': (
        self.compatibility_forward_margin_tolerance_m
      ),
      'free_boundary_position_tolerance_m': self.free_boundary_position_tolerance_m,
      'free_boundary_pressure_tolerance': self.free_boundary_pressure_tolerance,
      'free_boundary_tangent_tolerance_rad': self.free_boundary_tangent_tolerance_rad,
      'free_boundary_geometry_tolerance': self.free_boundary_geometry_tolerance,
      'maximum_free_boundary_iterations': self.maximum_free_boundary_iterations,
      'source': self.source,
      'research_only': True,
      'state_target_pressure_projection_used': False,
      'production_claim_allowed': False,
    }
  ####
####


def build_reflected_domain_global_mixed_regime_upstream_state_equation_global_characteristic_consumer_request_from_frontier_step(
  step: MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep,
  *,
  source: str = (
    'research-global-mixed-regime-shock-frontier-global-characteristic-'
    'consumer-v1'
  ),
) -> MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerRequest:
  """Bind the exact state-to-characteristic request to one frontier step.

  The frontier runner already owns the geometry, family choices, pressure
  samples, and tolerances for its local research chain.  This builder carries
  those values into the full-state consumer only after checking the retained
  object identities.  It therefore cannot silently replace a frontier's
  state target with a pressure-only or independently reconstructed target.
  """

  if not isinstance(
    step,
    MocReflectedDomainGlobalMixedRegimeShockFrontierRefinementStep,
  ):
    raise TypeError('step must be a typed shock-frontier refinement step')
  ####
  frame_request = step.characteristic_frame.request
  interface_request = step.transonic_interface.request
  equation_request = step.compatibility_request.equation_request
  free_boundary_request = step.free_boundary_request
  if frame_request is None:
    raise ValueError('frontier characteristic frame retained no request')
  ####
  if interface_request is None:
    raise ValueError('frontier transonic interface retained no request')
  ####
  if equation_request is None:
    raise ValueError('frontier characteristic handoff retained no request')
  ####
  if free_boundary_request.ambient_pressure_profile is None:
    raise ValueError(
      'frontier free-boundary request retained no ambient-pressure profile'
    )
  ####
  if step.state_equation.source_closure is not step.closure:
    raise ValueError('frontier state equation lost its physical source closure')
  ####
  if frame_request.upstream_state_equation is not step.state_equation:
    raise ValueError('frontier characteristic frame lost the state-equation handoff')
  ####
  if interface_request.characteristic_frame is not step.characteristic_frame:
    raise ValueError('frontier transonic interface lost the frame handoff')
  ####
  if step.characteristic_handoff.request is not equation_request:
    raise ValueError('frontier compatibility request lost the characteristic handoff')
  ####
  if step.compatibility.request is not step.compatibility_request:
    raise ValueError('frontier compatibility result lost its request lineage')
  ####
  if free_boundary_request.characteristic_compatibility is not step.compatibility:
    raise ValueError('frontier free-boundary request lost compatibility lineage')
  ####
  if (
    free_boundary_request.characteristic_compatibility_audit
    is not step.compatibility_audit
  ):
    raise ValueError('frontier free-boundary request lost compatibility-audit lineage')
  ####
  if interface_request.ambient_pressure_Pa <= 0.0:
    raise ValueError('frontier interface retained no positive ambient pressure')
  ####
  return MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerRequest(
    upstream_state_equation=step.state_equation,
    interface_normals_m=interface_request.interface_normals_m,
    ambient_pressure_Pa=interface_request.ambient_pressure_Pa,
    ambient_pressure_profile=free_boundary_request.ambient_pressure_profile,
    incoming_family=equation_request.incoming_family,
    incoming_normal_sign=equation_request.incoming_normal_sign,
    boundary_family=free_boundary_request.boundary_family,
    interface_normal_speed_m_s=interface_request.interface_normal_speed_m_s,
    frame_entropy_tolerance=frame_request.entropy_tolerance,
    frame_state_tolerance=frame_request.state_tolerance,
    frame_sonic_tolerance=frame_request.sonic_tolerance,
    interface_normal_tolerance=interface_request.normal_tolerance,
    interface_state_tolerance=interface_request.state_tolerance,
    interface_sonic_tolerance=interface_request.sonic_tolerance,
    interface_component_tolerance=interface_request.component_tolerance,
    compatibility_invariant_tolerance=step.compatibility_request.invariant_tolerance,
    compatibility_geometry_tolerance=step.compatibility_request.geometry_tolerance,
    compatibility_forward_margin_tolerance_m=(
      step.compatibility_request.forward_margin_tolerance_m
    ),
    free_boundary_position_tolerance_m=free_boundary_request.position_tolerance_m,
    free_boundary_pressure_tolerance=free_boundary_request.pressure_tolerance,
    free_boundary_tangent_tolerance_rad=free_boundary_request.tangent_tolerance_rad,
    free_boundary_geometry_tolerance=free_boundary_request.geometry_tolerance,
    maximum_free_boundary_iterations=free_boundary_request.maximum_iterations,
    source=source,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerResult:
  """Auditable full-state consumption through the research global-MOC path."""

  status: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerStatus
  request: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerRequest | None
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None
  upstream_state_equation: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult | None = None
  upstream_state_equation_audit: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit | None = None
  characteristic_frame: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameResult | None = None
  characteristic_frame_audit: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameAudit | None = None
  transonic_interface: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult | None = None
  transonic_interface_audit: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit | None = None
  characteristic_equation: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationResult | None = None
  characteristic_equation_audit: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationAudit | None = None
  compatibility: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityResult | None = None
  compatibility_audit: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityAudit | None = None
  free_boundary: MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryResult | None = None
  free_boundary_audit: MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryAudit | None = None
  state_target_frame_verified: bool = False
  state_target_consumed_by_characteristic_path: bool = False
  state_channel_consumption_verified: bool = False
  entropy_channel_consumption_verified: bool = False
  characteristic_frame_consumed: bool = False
  transonic_interface_consumed: bool = False
  characteristic_equation_consumed: bool = False
  compatibility_consumed: bool = False
  pressure_profile_consumed: bool = False
  free_boundary_equation_consumed: bool = False
  independent_nested_audits_verified: bool = False
  global_characteristic_free_boundary_consumed: bool = False
  state_target_pressure_projection_used: bool = False
  global_coupling_verified: bool = False
  canonical_free_boundary_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerStatus,
    ):
      raise TypeError('status must be a typed global characteristic consumer status')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerRequest,
    ):
      raise TypeError('request must be a typed global characteristic consumer request')
    ####
    for name, expected in (
      ('source_closure', MocReflectedDomainGlobalPhysicalClosureResult),
      ('upstream_state_equation', MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult),
      ('upstream_state_equation_audit', MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit),
      ('characteristic_frame', MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameResult),
      ('characteristic_frame_audit', MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameAudit),
      ('transonic_interface', MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult),
      ('transonic_interface_audit', MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit),
      ('characteristic_equation', MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationResult),
      ('characteristic_equation_audit', MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationAudit),
      ('compatibility', MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityResult),
      ('compatibility_audit', MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityAudit),
      ('free_boundary', MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryResult),
      ('free_boundary_audit', MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryAudit),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must retain its typed result or audit')
      ####
    ####
    for name in (
      'state_target_frame_verified',
      'state_target_consumed_by_characteristic_path',
      'state_channel_consumption_verified',
      'entropy_channel_consumption_verified',
      'characteristic_frame_consumed',
      'transonic_interface_consumed',
      'characteristic_equation_consumed',
      'compatibility_consumed',
      'pressure_profile_consumed',
      'free_boundary_equation_consumed',
      'independent_nested_audits_verified',
      'global_characteristic_free_boundary_consumed',
      'state_target_pressure_projection_used',
      'global_coupling_verified',
      'canonical_free_boundary_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.state_target_pressure_projection_used:
      raise ValueError('the global characteristic bridge cannot use pressure projection')
    ####
    if self.global_coupling_verified or self.canonical_free_boundary_verified:
      raise ValueError('global characteristic consumer cannot claim canonical closure')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('global characteristic consumer must remain promotion-blocked')
    ####
    if self.global_characteristic_free_boundary_consumed and not (
      self.state_target_consumed_by_characteristic_path
      and self.state_channel_consumption_verified
      and self.entropy_channel_consumption_verified
      and self.characteristic_frame_consumed
      and self.transonic_interface_consumed
      and self.characteristic_equation_consumed
      and self.compatibility_consumed
      and self.pressure_profile_consumed
      and self.free_boundary_equation_consumed
      and self.independent_nested_audits_verified
    ):
      raise ValueError('global characteristic consumption requires every nested gate')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerStatus
      .CONVERGED_LOCAL_RESEARCH_GLOBAL_CHARACTERISTIC_CONSUMER
      and self.global_characteristic_free_boundary_consumed
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_GLOBAL_CHARACTERISTIC_CONSUMER_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'state_target_frame_verified': self.state_target_frame_verified,
      'state_target_consumed_by_characteristic_path': self.state_target_consumed_by_characteristic_path,
      'state_channel_consumption_verified': self.state_channel_consumption_verified,
      'entropy_channel_consumption_verified': self.entropy_channel_consumption_verified,
      'characteristic_frame_consumed': self.characteristic_frame_consumed,
      'transonic_interface_consumed': self.transonic_interface_consumed,
      'characteristic_equation_consumed': self.characteristic_equation_consumed,
      'compatibility_consumed': self.compatibility_consumed,
      'pressure_profile_consumed': self.pressure_profile_consumed,
      'free_boundary_equation_consumed': self.free_boundary_equation_consumed,
      'independent_nested_audits_verified': self.independent_nested_audits_verified,
      'global_characteristic_free_boundary_consumed': self.global_characteristic_free_boundary_consumed,
      'state_target_pressure_projection_used': False,
      'global_coupling_verified': False,
      'canonical_free_boundary_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'source_closure': (
        None if self.source_closure is None else self.source_closure.as_report()
      ),
      'upstream_state_equation': (
        None
        if self.upstream_state_equation is None
        else self.upstream_state_equation.as_report()
      ),
      'upstream_state_equation_audit': (
        None
        if self.upstream_state_equation_audit is None
        else self.upstream_state_equation_audit.as_report()
      ),
      'characteristic_frame': (
        None
        if self.characteristic_frame is None
        else self.characteristic_frame.as_report()
      ),
      'characteristic_frame_audit': (
        None
        if self.characteristic_frame_audit is None
        else self.characteristic_frame_audit.as_report()
      ),
      'transonic_interface': (
        None
        if self.transonic_interface is None
        else self.transonic_interface.as_report()
      ),
      'transonic_interface_audit': (
        None
        if self.transonic_interface_audit is None
        else self.transonic_interface_audit.as_report()
      ),
      'characteristic_equation': (
        None
        if self.characteristic_equation is None
        else self.characteristic_equation.as_report()
      ),
      'characteristic_equation_audit': (
        None
        if self.characteristic_equation_audit is None
        else self.characteristic_equation_audit.as_report()
      ),
      'compatibility': (
        None if self.compatibility is None else self.compatibility.as_report()
      ),
      'compatibility_audit': (
        None
        if self.compatibility_audit is None
        else self.compatibility_audit.as_report()
      ),
      'free_boundary': (
        None
        if self.free_boundary is None
        else self.free_boundary.as_report()
      ),
      'free_boundary_audit': (
        None
        if self.free_boundary_audit is None
        else self.free_boundary_audit.as_report()
      ),
      'request': None if self.request is None else self.request.as_report(),
      'claim_status': (
        'research-only exact conservative/entropy target consumed through the '
        'global characteristic/free-boundary path; mixed-regime completion, '
        'global fixed-point closure, physical shock-cell acceptance, external '
        'validation, Signature, FPA, and production gates remain open'
      ),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerStatus,
  message: str,
  *,
  request: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerRequest | None = None,
  **values: Any,
) -> MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerResult:
  return MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerResult(
    status=status,
    request=request,
    message=message,
    **values,
  )
####


def _nested_common(
  *,
  source_closure: MocReflectedDomainGlobalPhysicalClosureResult | None,
  equation: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationResult,
  equation_audit: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationAudit,
  frame: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameResult | None = None,
  frame_audit: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameAudit | None = None,
  interface: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceResult | None = None,
  interface_audit: MocReflectedDomainGlobalMixedRegimeTransonicInterfaceAudit | None = None,
  characteristic_equation: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationResult | None = None,
  characteristic_equation_audit: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationAudit | None = None,
  compatibility: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityResult | None = None,
  compatibility_audit: MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityAudit | None = None,
  free_boundary: MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryResult | None = None,
  free_boundary_audit: MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryAudit | None = None,
  **flags: Any,
) -> dict[str, Any]:
  return {
    'source_closure': source_closure,
    'upstream_state_equation': equation,
    'upstream_state_equation_audit': equation_audit,
    'characteristic_frame': frame,
    'characteristic_frame_audit': frame_audit,
    'transonic_interface': interface,
    'transonic_interface_audit': interface_audit,
    'characteristic_equation': characteristic_equation,
    'characteristic_equation_audit': characteristic_equation_audit,
    'compatibility': compatibility,
    'compatibility_audit': compatibility_audit,
    'free_boundary': free_boundary,
    'free_boundary_audit': free_boundary_audit,
    'state_target_pressure_projection_used': False,
    **flags,
  }
####


def consume_reflected_domain_global_mixed_regime_upstream_state_equation_global_characteristic_path(
  request: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerRequest,
) -> MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerResult:
  """Consume the exact state target through every available global-MOC stage."""

  status_type = (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerStatus
  )
  if not isinstance(
    request,
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerRequest,
  ):
    return _failure(status_type.INVALID_INPUT, 'request must be a typed global characteristic consumer request')
  ####
  equation = request.upstream_state_equation
  source_closure = equation.source_closure
  if not isinstance(source_closure, MocReflectedDomainGlobalPhysicalClosureResult):
    return _failure(
      status_type.STATE_EQUATION_REQUIRED,
      'upstream state equation must retain a typed source closure',
      request=request,
      upstream_state_equation=equation,
    )
  ####
  if not equation.research_state_equation_consumed or not equation.converged:
    return _failure(
      status_type.STATE_EQUATION_REQUIRED,
      'global characteristic consumption requires a converged, consumed '
      'conservative/entropy state equation',
      request=request,
      source_closure=source_closure,
      upstream_state_equation=equation,
    )
  ####
  try:
    equation_audit = audit_reflected_domain_global_mixed_regime_upstream_state_equation(
      equation
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.STATE_EQUATION_AUDIT_REQUIRED,
      f'upstream state-equation audit raised: {error}',
      request=request,
      source_closure=source_closure,
      upstream_state_equation=equation,
    )
  ####
  if not equation_audit.converged or equation_audit.result is not equation:
    return _failure(
      status_type.STATE_EQUATION_AUDIT_REQUIRED,
      'upstream state equation did not pass its independent replay before '
      'entering the global characteristic path',
      request=request,
      **_nested_common(
        source_closure=source_closure,
        equation=equation,
        equation_audit=equation_audit,
      ),
    )
  ####
  try:
    frame = build_reflected_domain_global_mixed_regime_upstream_characteristic_frame(
      MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicFrameRequest(
        upstream_state_equation=equation,
        entropy_tolerance=request.frame_entropy_tolerance,
        state_tolerance=request.frame_state_tolerance,
        sonic_tolerance=request.frame_sonic_tolerance,
        source=(
          'research-global-mixed-regime-upstream-state-equation-'
          'global-characteristic-frame-v1'
        ),
      )
    )
    frame_audit = audit_reflected_domain_global_mixed_regime_upstream_characteristic_frame(
      frame
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.CHARACTERISTIC_FRAME_FAILURE,
      f'conservative-to-characteristic frame construction raised: {error}',
      request=request,
      **_nested_common(
        source_closure=source_closure,
        equation=equation,
        equation_audit=equation_audit,
      ),
    )
  ####
  frame_ready = bool(
    frame.converged
    and frame_audit.converged
    and frame_audit.result is frame
    and frame.target_frame_verified
    and frame.primitive_frame_verified
    and frame.state_roundtrip_verified
    and frame.entropy_lineage_verified
  )
  if not frame_ready:
    return _failure(
      status_type.CHARACTERISTIC_FRAME_FAILURE,
      'the exact conservative/entropy target did not pass its independent '
      'primitive-frame gates',
      request=request,
      **_nested_common(
        source_closure=source_closure,
        equation=equation,
        equation_audit=equation_audit,
        frame=frame,
        frame_audit=frame_audit,
        state_target_frame_verified=frame.target_frame_verified,
        characteristic_frame_consumed=frame.source_state_equation_consumed,
      ),
    )
  ####
  if not frame.characteristic_state_profile_available:
    return _failure(
      status_type.MIXED_REGIME_CHARACTERISTIC_REQUIRED,
      'the exact state target contains subsonic or sonic samples; the global '
      'characteristic/free-boundary path stops without casting them into '
      'CharacteristicState or projecting them onto pressure',
      request=request,
      **_nested_common(
        source_closure=source_closure,
        equation=equation,
        equation_audit=equation_audit,
        frame=frame,
        frame_audit=frame_audit,
        state_target_frame_verified=True,
        state_channel_consumption_verified=True,
        entropy_channel_consumption_verified=True,
        characteristic_frame_consumed=True,
      ),
    )
  ####
  try:
    interface = solve_reflected_domain_global_mixed_regime_transonic_interface(
      MocReflectedDomainGlobalMixedRegimeTransonicInterfaceRequest(
        characteristic_frame=frame,
        interface_normals_m=request.interface_normals_m,
        ambient_pressure_Pa=request.ambient_pressure_Pa,
        interface_normal_speed_m_s=request.interface_normal_speed_m_s,
        normal_tolerance=request.interface_normal_tolerance,
        state_tolerance=request.interface_state_tolerance,
        sonic_tolerance=request.interface_sonic_tolerance,
        component_tolerance=request.interface_component_tolerance,
        require_supersonic_characteristic_data=True,
        source=(
          'research-global-mixed-regime-upstream-state-equation-'
          'global-characteristic-interface-v1'
        ),
      )
    )
    interface_audit = audit_reflected_domain_global_mixed_regime_transonic_interface(
      interface
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.INTERFACE_FAILURE,
      f'transonic interface construction raised: {error}',
      request=request,
      **_nested_common(
        source_closure=source_closure,
        equation=equation,
        equation_audit=equation_audit,
        frame=frame,
        frame_audit=frame_audit,
        state_target_frame_verified=True,
        state_channel_consumption_verified=True,
        entropy_channel_consumption_verified=True,
        characteristic_frame_consumed=True,
      ),
    )
  ####
  interface_ready = bool(
    interface.converged
    and interface_audit.converged
    and interface_audit.candidate is interface
    and interface.supersonic_characteristic_data_admitted
    and interface.supersonic_sample_count == len(frame.samples)
    and interface.component_fluxes_measured
    and interface.entropy_channel_measured
  )
  if not interface_ready:
    return _failure(
      status_type.INTERFACE_AUDIT_REQUIRED,
      'the full-state transonic interface did not pass its independent '
      'component and entropy audit',
      request=request,
      **_nested_common(
        source_closure=source_closure,
        equation=equation,
        equation_audit=equation_audit,
        frame=frame,
        frame_audit=frame_audit,
        interface=interface,
        interface_audit=interface_audit,
        state_target_frame_verified=True,
        state_channel_consumption_verified=True,
        entropy_channel_consumption_verified=True,
        characteristic_frame_consumed=True,
        transonic_interface_consumed=False,
      ),
    )
  ####
  try:
    characteristic_equation = admit_reflected_domain_global_mixed_regime_upstream_characteristic_equation(
      MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicEquationRequest(
        transonic_interface=interface,
        transonic_interface_audit=interface_audit,
        require_incoming_characteristic=True,
        require_normal_closure=False,
        incoming_family=request.incoming_family,
        incoming_normal_sign=request.incoming_normal_sign,
        source=(
          'research-global-mixed-regime-upstream-state-equation-'
          'global-characteristic-equation-v1'
        ),
      )
    )
    characteristic_equation_audit = audit_reflected_domain_global_mixed_regime_upstream_characteristic_equation(
      characteristic_equation
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.CHARACTERISTIC_EQUATION_FAILURE,
      f'upstream characteristic-equation admission raised: {error}',
      request=request,
      **_nested_common(
        source_closure=source_closure,
        equation=equation,
        equation_audit=equation_audit,
        frame=frame,
        frame_audit=frame_audit,
        interface=interface,
        interface_audit=interface_audit,
        state_target_frame_verified=True,
        state_channel_consumption_verified=True,
        entropy_channel_consumption_verified=True,
        characteristic_frame_consumed=True,
        transonic_interface_consumed=True,
      ),
    )
  ####
  characteristic_ready = bool(
    characteristic_equation.converged
    and characteristic_equation_audit.converged
    and characteristic_equation_audit.candidate is characteristic_equation
    and characteristic_equation.incoming_characteristic_count > 0
  )
  if not characteristic_ready:
    return _failure(
      status_type.CHARACTERISTIC_EQUATION_AUDIT_REQUIRED,
      'the full-state interface did not produce an independently audited '
      'incoming characteristic handoff',
      request=request,
      **_nested_common(
        source_closure=source_closure,
        equation=equation,
        equation_audit=equation_audit,
        frame=frame,
        frame_audit=frame_audit,
        interface=interface,
        interface_audit=interface_audit,
        characteristic_equation=characteristic_equation,
        characteristic_equation_audit=characteristic_equation_audit,
        state_target_frame_verified=True,
        state_channel_consumption_verified=True,
        entropy_channel_consumption_verified=True,
        characteristic_frame_consumed=True,
        transonic_interface_consumed=True,
      ),
    )
  ####
  try:
    compatibility = consume_reflected_domain_global_mixed_regime_upstream_characteristic_compatibility(
      MocReflectedDomainGlobalMixedRegimeUpstreamCharacteristicCompatibilityRequest(
        upstream_equation_handoff=characteristic_equation,
        invariant_tolerance=request.compatibility_invariant_tolerance,
        geometry_tolerance=request.compatibility_geometry_tolerance,
        forward_margin_tolerance_m=request.compatibility_forward_margin_tolerance_m,
        source=(
          'research-global-mixed-regime-upstream-state-equation-'
          'global-characteristic-compatibility-v1'
        ),
      )
    )
    compatibility_audit = audit_reflected_domain_global_mixed_regime_upstream_characteristic_compatibility(
      compatibility
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.COMPATIBILITY_FAILURE,
      f'incoming characteristic compatibility raised: {error}',
      request=request,
      **_nested_common(
        source_closure=source_closure,
        equation=equation,
        equation_audit=equation_audit,
        frame=frame,
        frame_audit=frame_audit,
        interface=interface,
        interface_audit=interface_audit,
        characteristic_equation=characteristic_equation,
        characteristic_equation_audit=characteristic_equation_audit,
        compatibility=compatibility if 'compatibility' in locals() else None,
        compatibility_audit=compatibility_audit if 'compatibility_audit' in locals() else None,
        state_target_frame_verified=True,
        state_channel_consumption_verified=True,
        entropy_channel_consumption_verified=True,
        characteristic_frame_consumed=True,
        transonic_interface_consumed=True,
        characteristic_equation_consumed=True,
      ),
    )
  ####
  compatibility_ready = bool(
    compatibility.converged
    and compatibility_audit.converged
    and compatibility_audit.candidate is compatibility
    and compatibility.samples
  )
  if not compatibility_ready:
    return _failure(
      status_type.COMPATIBILITY_AUDIT_REQUIRED,
      'incoming characteristic compatibility did not pass its independent '
      'replay before the free-boundary solve',
      request=request,
      **_nested_common(
        source_closure=source_closure,
        equation=equation,
        equation_audit=equation_audit,
        frame=frame,
        frame_audit=frame_audit,
        interface=interface,
        interface_audit=interface_audit,
        characteristic_equation=characteristic_equation,
        characteristic_equation_audit=characteristic_equation_audit,
        compatibility=compatibility,
        compatibility_audit=compatibility_audit,
        state_target_frame_verified=True,
        state_channel_consumption_verified=True,
        entropy_channel_consumption_verified=True,
        characteristic_frame_consumed=True,
        transonic_interface_consumed=True,
        characteristic_equation_consumed=True,
      ),
    )
  ####
  pressure_profile = request.ambient_pressure_profile
  try:
    free_boundary = solve_reflected_domain_global_mixed_regime_characteristic_free_boundary(
      MocReflectedDomainGlobalMixedRegimeCharacteristicFreeBoundaryRequest(
        characteristic_compatibility=compatibility,
        characteristic_compatibility_audit=compatibility_audit,
        ambient_pressure_profile=pressure_profile,
        seed_boundary_state=compatibility.samples[0].state,
        boundary_family=request.boundary_family,
        position_tolerance_m=request.free_boundary_position_tolerance_m,
        pressure_tolerance=request.free_boundary_pressure_tolerance,
        tangent_tolerance_rad=request.free_boundary_tangent_tolerance_rad,
        geometry_tolerance=request.free_boundary_geometry_tolerance,
        maximum_iterations=request.maximum_free_boundary_iterations,
        source=(
          'research-global-mixed-regime-upstream-state-equation-'
          'global-characteristic-free-boundary-v1'
        ),
      )
    )
    free_boundary_audit = audit_reflected_domain_global_mixed_regime_characteristic_free_boundary(
      free_boundary
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      status_type.FREE_BOUNDARY_FAILURE,
      f'global characteristic free-boundary solve raised: {error}',
      request=request,
      **_nested_common(
        source_closure=source_closure,
        equation=equation,
        equation_audit=equation_audit,
        frame=frame,
        frame_audit=frame_audit,
        interface=interface,
        interface_audit=interface_audit,
        characteristic_equation=characteristic_equation,
        characteristic_equation_audit=characteristic_equation_audit,
        compatibility=compatibility,
        compatibility_audit=compatibility_audit,
        state_target_frame_verified=True,
        state_channel_consumption_verified=True,
        entropy_channel_consumption_verified=True,
        characteristic_frame_consumed=True,
        transonic_interface_consumed=True,
        characteristic_equation_consumed=True,
        compatibility_consumed=True,
      ),
    )
  ####
  nested_audits = bool(
    equation_audit.converged
    and frame_audit.converged
    and interface_audit.converged
    and characteristic_equation_audit.converged
    and compatibility_audit.converged
    and free_boundary_audit.converged
  )
  free_boundary_consumed = bool(
    free_boundary.converged
    and free_boundary.compatibility_consumed
    and free_boundary.compatibility_audit_verified
    and free_boundary.pressure_profile_consumed
    and free_boundary.free_boundary_equation_consumed
  )
  all_consumed = bool(
    frame_ready
    and interface_ready
    and characteristic_ready
    and compatibility_ready
    and free_boundary_consumed
    and nested_audits
  )
  common = _nested_common(
    source_closure=source_closure,
    equation=equation,
    equation_audit=equation_audit,
    frame=frame,
    frame_audit=frame_audit,
    interface=interface,
    interface_audit=interface_audit,
    characteristic_equation=characteristic_equation,
    characteristic_equation_audit=characteristic_equation_audit,
    compatibility=compatibility,
    compatibility_audit=compatibility_audit,
    free_boundary=free_boundary,
    free_boundary_audit=free_boundary_audit,
    state_target_frame_verified=True,
    state_target_consumed_by_characteristic_path=all_consumed,
    state_channel_consumption_verified=True,
    entropy_channel_consumption_verified=True,
    characteristic_frame_consumed=True,
    transonic_interface_consumed=True,
    characteristic_equation_consumed=True,
    compatibility_consumed=True,
    pressure_profile_consumed=free_boundary.pressure_profile_consumed,
    free_boundary_equation_consumed=free_boundary_consumed,
    independent_nested_audits_verified=nested_audits,
    global_characteristic_free_boundary_consumed=all_consumed,
  )
  if all_consumed:
    return _failure(
      status_type.CONVERGED_LOCAL_RESEARCH_GLOBAL_CHARACTERISTIC_CONSUMER,
      'the exact conservative/entropy target was consumed through the '
      'primitive, transonic, incoming-characteristic, and local free-boundary '
      'operators with independent nested replays; canonical/global fixed-point '
      'and production claims remain closed',
      request=request,
      **common,
    )
  ####
  return _failure(
    status_type.COMPLETED_RESEARCH_GLOBAL_CHARACTERISTIC_CONSUMER_WITH_OPEN_RESIDUAL,
    'the exact full-state characteristic path completed with an open local '
    'free-boundary or nested residual; no pressure projection or promotion '
    'claim was used',
    request=request,
    **common,
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAudit:
  """Independent replay of the complete state-to-characteristic path."""

  status: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAuditStatus
  candidate: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerResult | None
  replay: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerResult | None
  request_replayed: bool = False
  nested_path_replayed: bool = False
  independent_global_characteristic_consumer_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAuditStatus,
    ):
      raise TypeError('status must be a typed global characteristic audit status')
    ####
    for name in ('candidate', 'replay'):
      value = getattr(self, name)
      if value is not None and not isinstance(
        value,
        MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerResult,
      ):
        raise TypeError(f'{name} must retain a typed global characteristic result')
      ####
    ####
    for name in (
      'request_replayed',
      'nested_path_replayed',
      'independent_global_characteristic_consumer_verified',
      'global_coupling_verified',
      'chain_promotion_blocked',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.global_coupling_verified or not self.chain_promotion_blocked:
      raise ValueError('global characteristic audit must remain promotion-blocked')
    ####
    if self.production_claim_allowed:
      raise ValueError('global characteristic audit cannot allow production claims')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAuditStatus
      .VERIFIED_RESEARCH_GLOBAL_CHARACTERISTIC_CONSUMER
      and self.independent_global_characteristic_consumer_verified
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'operator_id': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_UPSTREAM_STATE_EQUATION_GLOBAL_CHARACTERISTIC_CONSUMER_OPERATOR_ID,
      'audit_status': self.status.value,
      'converged': self.converged,
      'request_replayed': self.request_replayed,
      'nested_path_replayed': self.nested_path_replayed,
      'independent_global_characteristic_consumer_verified': self.independent_global_characteristic_consumer_verified,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'candidate': None if self.candidate is None else self.candidate.as_report(),
      'replay': None if self.replay is None else self.replay.as_report(),
      'message': self.message,
    }
  ####
####


def audit_reflected_domain_global_mixed_regime_upstream_state_equation_global_characteristic_path(
  result: MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerResult,
) -> MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAudit:
  """Replay the exact request and compare the complete nested path."""

  audit_status = (
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAuditStatus
  )
  if not isinstance(
    result,
    MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAudit(
      status=audit_status.INVALID_INPUT,
      candidate=None,
      replay=None,
      message='result must be a typed global characteristic consumer result',
    )
  ####
  if result.request is None:
    return MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      replay=None,
      message='global characteristic replay requires the exact request frame',
    )
  ####
  try:
    replay = consume_reflected_domain_global_mixed_regime_upstream_state_equation_global_characteristic_path(
      result.request
    )
  except (ArithmeticError, FloatingPointError, RuntimeError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAudit(
      status=audit_status.REPLAY_FAILURE,
      candidate=result,
      replay=None,
      message=f'independent global characteristic replay raised: {error}',
    )
  ####
  request_replayed = bool(replay.request is result.request)
  nested_replayed = bool(replay.as_report() == result.as_report())
  independent = bool(
    request_replayed
    and nested_replayed
    and replay.status is result.status
    and replay.global_characteristic_free_boundary_consumed
    == result.global_characteristic_free_boundary_consumed
  )
  return MocReflectedDomainGlobalMixedRegimeUpstreamStateEquationGlobalCharacteristicConsumerAudit(
    status=(
      audit_status.VERIFIED_RESEARCH_GLOBAL_CHARACTERISTIC_CONSUMER
      if independent
      else audit_status.LINEAGE_FAILURE
    ),
    candidate=result,
    replay=replay,
    request_replayed=request_replayed,
    nested_path_replayed=nested_replayed,
    independent_global_characteristic_consumer_verified=independent,
    global_coupling_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    message=(
      'independent replay reproduced the exact full-state global '
      'characteristic/free-boundary path'
      if independent
      else 'independent replay did not reproduce the exact full-state path'
    ),
  )
####
