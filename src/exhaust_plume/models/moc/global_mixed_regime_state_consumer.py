"""Fail-closed consumption of the global mixed-regime conservative trace.

The global physical field and the coupled downstream field are deliberately
different solver products.  The coupled field already exposes a full
conservative-state trace, but retaining that trace alone is not feedback into
the global solver.  This module is the explicit model-side consumer seam: it
rebuilds the trace from the retained coupled field, checks exact closure
lineage, and derives a conservative boundary-flux record from every adjacent
state pair.

The consumer is useful evidence for the next mixed-regime solver slice.  It
does not claim that the upstream global equations were re-solved, that the
free boundary is canonical, or that the candidate is suitable for a product
claim.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import Enum
from math import hypot, isfinite, sqrt
from typing import Any

from exhaust_plume.models.moc.chain import (
  MocChainTerminationDecision,
  MocChainTerminationReason,
)
from exhaust_plume.models.moc.global_coupled_downstream import (
  GLOBAL_COUPLED_DOWNSTREAM_BOUNDARY_TRACE_MODEL,
  MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace,
  MocReflectedDomainGlobalCoupledDownstreamResult,
  build_reflected_domain_global_coupled_downstream_boundary_trace,
)
from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocReflectedDomainCoupledEulerFreeBoundaryFluxMode,
  MocReflectedDomainCoupledEulerFreeBoundaryFluxTarget,
  MocReflectedDomainCoupledEulerFreeBoundaryRequest,
  MocReflectedDomainCoupledEulerFreeBoundaryResult,
  MocReflectedDomainCoupledEulerFreeBoundaryStatus,
  solve_reflected_domain_coupled_euler_free_boundary,
)
from exhaust_plume.models.moc.global_physical_closure import (
  MocReflectedDomainGlobalPhysicalClosureResult,
  moc_reflected_domain_global_physical_closure_fingerprint,
)

__all__ = (
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_CONSERVATIVE_FLUX_SCHEME',
  'MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_STATE_CONSUMER_MODEL',
  'MocReflectedDomainGlobalMixedRegimeStateConsumerStatus',
  'MocReflectedDomainGlobalMixedRegimeConservativeFluxSample',
  'MocReflectedDomainGlobalMixedRegimeStateConsumerResult',
  'consume_reflected_domain_global_mixed_regime_state',
  'MocReflectedDomainGlobalMixedRegimeStateResolveStatus',
  'MocReflectedDomainGlobalMixedRegimeStateResolveResult',
  'build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame',
  'apply_reflected_domain_global_mixed_regime_conservative_boundary_state_profile_offset',
  'build_reflected_domain_global_mixed_regime_conservative_boundary_entropy_profile',
  'build_reflected_domain_global_mixed_regime_conservative_boundary_profile',
  'solve_reflected_domain_global_mixed_regime_state_consumer',
)


MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_CONSERVATIVE_FLUX_SCHEME = (
  'rusanov-local-lax-friedrichs-v1'
)
MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_STATE_CONSUMER_MODEL = (
  'research-global-mixed-regime-state-consumer-v1'
)


class MocReflectedDomainGlobalMixedRegimeStateConsumerStatus(str, Enum):
  """Typed outcomes of one full-state downstream consumption attempt."""

  CONSUMED_LOCAL_RESEARCH_STATE = (
    'consumed-local-global-mixed-regime-research-state'
  )
  INVALID_INPUT = 'invalid_input'
  CLOSURE_LINEAGE_FAILURE = 'global-mixed-regime-consumer-lineage-failure'
  TRACE_NOT_READY = 'global-mixed-regime-consumer-trace-not-ready'
  TRACE_REPLAY_FAILURE = 'global-mixed-regime-consumer-trace-replay-failure'
  STATE_AUDIT_FAILURE = 'global-mixed-regime-consumer-state-audit-failure'
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeConservativeFluxSample:
  """Rusanov conservative flux through one oriented trace segment.

  The normal is the deterministic left normal of the retained boundary
  segment.  Its orientation is a reporting convention; no wall direction or
  physical sign is inferred from the downstream mesh.  The flux is evaluated
  from the two retained conservative endpoint states; it is not reconstructed
  from one arithmetic average.  This is a local numerical-flux record for
  the research handoff, not a global mixed-regime closure.
  """

  segment_index: int
  midpoint_m: tuple[float, float]
  normal_m: tuple[float, float]
  segment_length_m: float
  mass_flux_kg_m2_s: float
  streamwise_momentum_flux_Pa: float
  transverse_momentum_flux_Pa: float
  energy_flux_W_m2: float
  entropy_proxy: float
  maximum_wave_speed_m_s: float = 0.0
  flux_scheme: str = MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_CONSERVATIVE_FLUX_SCHEME

  def __post_init__(self) -> None:
    if (
      isinstance(self.segment_index, bool)
      or not isinstance(self.segment_index, int)
      or self.segment_index < 0
    ):
      raise ValueError('segment_index must be a nonnegative integer')
    ####
    midpoint = tuple(float(value) for value in self.midpoint_m)
    normal = tuple(float(value) for value in self.normal_m)
    if len(midpoint) != 2 or any(not isfinite(value) for value in midpoint):
      raise ValueError('midpoint_m must contain two finite coordinates')
    ####
    if len(normal) != 2 or any(not isfinite(value) for value in normal):
      raise ValueError('normal_m must contain two finite components')
    ####
    normal_norm = hypot(normal[0], normal[1])
    if abs(normal_norm - 1.0) > 1.0e-9:
      raise ValueError('normal_m must be a unit vector')
    ####
    object.__setattr__(self, 'midpoint_m', midpoint)
    object.__setattr__(self, 'normal_m', normal)
    for name in (
      'segment_length_m',
      'mass_flux_kg_m2_s',
      'streamwise_momentum_flux_Pa',
      'transverse_momentum_flux_Pa',
      'energy_flux_W_m2',
    ):
      value = float(getattr(self, name))
      if not isfinite(value):
        raise ValueError(f'{name} must be finite')
      ####
      if name == 'segment_length_m' and value <= 0.0:
        raise ValueError('segment_length_m must be positive')
      ####
      object.__setattr__(self, name, value)
    ####
    entropy_proxy = float(self.entropy_proxy)
    if not isfinite(entropy_proxy) or entropy_proxy <= 0.0:
      raise ValueError('entropy_proxy must be finite and positive')
    ####
    object.__setattr__(self, 'entropy_proxy', entropy_proxy)
    wave_speed = float(self.maximum_wave_speed_m_s)
    if not isfinite(wave_speed) or wave_speed < 0.0:
      raise ValueError('maximum_wave_speed_m_s must be finite and nonnegative')
    ####
    object.__setattr__(self, 'maximum_wave_speed_m_s', wave_speed)
    flux_scheme = str(self.flux_scheme)
    if not flux_scheme:
      raise ValueError('flux_scheme must be non-empty')
    ####
    object.__setattr__(self, 'flux_scheme', flux_scheme)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'segment_index': self.segment_index,
      'midpoint_m': self.midpoint_m,
      'normal_m': self.normal_m,
      'segment_length_m': self.segment_length_m,
      'mass_flux_kg_m2_s': self.mass_flux_kg_m2_s,
      'streamwise_momentum_flux_Pa': self.streamwise_momentum_flux_Pa,
      'transverse_momentum_flux_Pa': self.transverse_momentum_flux_Pa,
      'energy_flux_W_m2': self.energy_flux_W_m2,
      'entropy_proxy': self.entropy_proxy,
      'maximum_wave_speed_m_s': self.maximum_wave_speed_m_s,
      'flux_scheme': self.flux_scheme,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeStateConsumerResult:
  """Audited evidence produced by the explicit full-state consumer seam."""

  status: MocReflectedDomainGlobalMixedRegimeStateConsumerStatus
  closure: MocReflectedDomainGlobalPhysicalClosureResult | None
  downstream: MocReflectedDomainGlobalCoupledDownstreamResult | None
  trace: MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace | None = None
  conservative_flux_samples: (
    tuple[MocReflectedDomainGlobalMixedRegimeConservativeFluxSample, ...]
  ) = ()
  entropy_proxy_range: tuple[float, float] | None = None
  source_closure_fingerprint: str | None = None
  closure_lineage_verified: bool = False
  global_field_consumed: bool = False
  full_state_trace_consumed: bool = False
  frame_coverage_verified: bool = False
  mass_channel_verified: bool = False
  streamwise_momentum_channel_verified: bool = False
  transverse_momentum_channel_verified: bool = False
  energy_channel_verified: bool = False
  entropy_channel_verified: bool = False
  ambient_channel_verified: bool = False
  centerline_channel_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus,
    ):
      raise TypeError('status must be a typed mixed-regime consumer status')
    ####
    if self.closure is not None and not isinstance(
      self.closure,
      MocReflectedDomainGlobalPhysicalClosureResult,
    ):
      raise TypeError('closure must be a typed global physical closure or None')
    ####
    if self.downstream is not None and not isinstance(
      self.downstream,
      MocReflectedDomainGlobalCoupledDownstreamResult,
    ):
      raise TypeError('downstream must be a typed coupled result or None')
    ####
    if self.trace is not None and not isinstance(
      self.trace,
      MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace,
    ):
      raise TypeError('trace must be a typed coupled boundary trace or None')
    ####
    flux_samples = tuple(self.conservative_flux_samples)
    if any(
      not isinstance(
        sample,
        MocReflectedDomainGlobalMixedRegimeConservativeFluxSample,
      )
      for sample in flux_samples
    ):
      raise TypeError('conservative_flux_samples must contain typed flux samples')
    ####
    if any(
      sample.segment_index != index
      for index, sample in enumerate(flux_samples)
    ):
      raise ValueError('conservative_flux_samples must be segment ordered')
    ####
    object.__setattr__(self, 'conservative_flux_samples', flux_samples)
    if self.entropy_proxy_range is not None:
      entropy_range = tuple(float(value) for value in self.entropy_proxy_range)
      if len(entropy_range) != 2 or any(
        not isfinite(value) or value <= 0.0 for value in entropy_range
      ):
        raise ValueError('entropy_proxy_range must contain two finite positives')
      ####
      if entropy_range[1] < entropy_range[0]:
        raise ValueError('entropy_proxy_range must be ordered')
      ####
      object.__setattr__(self, 'entropy_proxy_range', entropy_range)
    ####
    if self.source_closure_fingerprint is not None:
      fingerprint = str(self.source_closure_fingerprint)
      if not fingerprint:
        raise ValueError('source_closure_fingerprint must be non-empty')
      ####
      object.__setattr__(self, 'source_closure_fingerprint', fingerprint)
    ####
    for name in (
      'closure_lineage_verified',
      'global_field_consumed',
      'full_state_trace_consumed',
      'frame_coverage_verified',
      'mass_channel_verified',
      'streamwise_momentum_channel_verified',
      'transverse_momentum_channel_verified',
      'energy_channel_verified',
      'entropy_channel_verified',
      'ambient_channel_verified',
      'centerline_channel_verified',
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
      raise ValueError('research state consumer cannot claim canonical coupling')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('research state consumer must remain promotion-blocked')
    ####
    if self.status is (
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus
      .CONSUMED_LOCAL_RESEARCH_STATE
    ) and not self.consumed_local_research_state:
      raise ValueError('consumed state must pass every local channel gate')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def consumed_local_research_state(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeStateConsumerStatus
      .CONSUMED_LOCAL_RESEARCH_STATE
      and self.closure_lineage_verified
      and self.global_field_consumed
      and self.full_state_trace_consumed
      and self.frame_coverage_verified
      and self.mass_channel_verified
      and self.streamwise_momentum_channel_verified
      and self.transverse_momentum_channel_verified
      and self.energy_channel_verified
      and self.entropy_channel_verified
      and self.ambient_channel_verified
      and self.centerline_channel_verified
    )
  ####

  def as_chain_termination_decision(self) -> MocChainTerminationDecision:
    reason = (
      MocChainTerminationReason.FIDELITY_NOT_ALLOWED
      if self.consumed_local_research_state
      else MocChainTerminationReason.OPEN_PHYSICAL_CLOSURE
    )
    return MocChainTerminationDecision(
      physical_termination=False,
      reason=reason,
      message=self.message,
      diagnostics={
        'model': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_STATE_CONSUMER_MODEL,
        'status': self.status.value,
        'source_closure_fingerprint': self.source_closure_fingerprint,
        'consumed_local_research_state': self.consumed_local_research_state,
        'canonical_free_boundary_verified': False,
        'global_coupling_verified': False,
        'chain_promotion_blocked': True,
        'production_claim_allowed': False,
      },
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_STATE_CONSUMER_MODEL,
      'trace_model': GLOBAL_COUPLED_DOWNSTREAM_BOUNDARY_TRACE_MODEL,
      'status': self.status.value,
      'consumed_local_research_state': self.consumed_local_research_state,
      'source_closure_fingerprint': self.source_closure_fingerprint,
      'closure_lineage_verified': self.closure_lineage_verified,
      'global_field_consumed': self.global_field_consumed,
      'full_state_trace_consumed': self.full_state_trace_consumed,
      'frame_coverage_verified': self.frame_coverage_verified,
      'mass_channel_verified': self.mass_channel_verified,
      'streamwise_momentum_channel_verified': (
        self.streamwise_momentum_channel_verified
      ),
      'transverse_momentum_channel_verified': (
        self.transverse_momentum_channel_verified
      ),
      'energy_channel_verified': self.energy_channel_verified,
      'entropy_channel_verified': self.entropy_channel_verified,
      'ambient_channel_verified': self.ambient_channel_verified,
      'centerline_channel_verified': self.centerline_channel_verified,
      'entropy_proxy_range': self.entropy_proxy_range,
      'conservative_flux_samples': [
        sample.as_report() for sample in self.conservative_flux_samples
      ],
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'chain_termination_decision': self.as_chain_termination_decision().as_report(),
      'message': self.message,
    }
  ####
####


def _failure(
  status: MocReflectedDomainGlobalMixedRegimeStateConsumerStatus,
  message: str,
  *,
  closure: MocReflectedDomainGlobalPhysicalClosureResult | None = None,
  downstream: MocReflectedDomainGlobalCoupledDownstreamResult | None = None,
  trace: MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace | None = None,
  source_closure_fingerprint: str | None = None,
  closure_lineage_verified: bool = False,
  global_field_consumed: bool = False,
) -> MocReflectedDomainGlobalMixedRegimeStateConsumerResult:
  return MocReflectedDomainGlobalMixedRegimeStateConsumerResult(
    status=status,
    closure=closure,
    downstream=downstream,
    trace=trace,
    source_closure_fingerprint=source_closure_fingerprint,
    closure_lineage_verified=closure_lineage_verified,
    global_field_consumed=global_field_consumed,
    message=message,
  )
####


def _build_flux_samples(
  trace: MocReflectedDomainGlobalCoupledDownstreamBoundaryTrace,
) -> tuple[MocReflectedDomainGlobalMixedRegimeConservativeFluxSample, ...]:
  def physical_flux(
    conservative_state: tuple[float, float, float, float],
    gamma: float,
    normal: tuple[float, float],
  ) -> tuple[tuple[float, float, float, float], float, float]:
    density, momentum_x, momentum_y, energy = (
      float(value) for value in conservative_state
    )
    gamma_value = float(gamma)
    if (
      not all(isfinite(value) for value in (density, momentum_x, momentum_y, energy))
      or density <= 0.0
      or not isfinite(gamma_value)
      or gamma_value <= 1.0
    ):
      raise ValueError('trace endpoint has an invalid conservative state')
    ####
    velocity_u = momentum_x / density
    velocity_v = momentum_y / density
    pressure = (gamma_value - 1.0) * (
      energy
      - 0.5 * (momentum_x * momentum_x + momentum_y * momentum_y) / density
    )
    if not isfinite(pressure) or pressure <= 0.0:
      raise ValueError('trace endpoint has a non-positive thermodynamic pressure')
    ####
    normal_velocity = velocity_u * normal[0] + velocity_v * normal[1]
    sound_speed = sqrt(gamma_value * pressure / density)
    wave_speed = abs(normal_velocity) + sound_speed
    if not isfinite(wave_speed) or wave_speed <= 0.0:
      raise ValueError('trace endpoint has an invalid acoustic wave speed')
    ####
    return (
      (
        density * normal_velocity,
        momentum_x * normal_velocity + pressure * normal[0],
        momentum_y * normal_velocity + pressure * normal[1],
        (energy + pressure) * normal_velocity,
      ),
      wave_speed,
      pressure / density ** gamma_value,
    )
  ####

  samples = trace.samples
  flux_samples: list[MocReflectedDomainGlobalMixedRegimeConservativeFluxSample] = []
  for index, (left, right) in enumerate(zip(samples, samples[1:])):
    dx = float(right.point_m[0] - left.point_m[0])
    dy = float(right.point_m[1] - left.point_m[1])
    length = hypot(dx, dy)
    if not isfinite(length) or length <= 0.0:
      raise ValueError('trace contains a non-positive segment length')
    ####
    nx = -dy / length
    ny = dx / length
    normal = (nx, ny)
    left_flux, left_wave_speed, left_entropy_proxy = physical_flux(
      left.conservative_state,
      left.gamma,
      normal,
    )
    right_flux, right_wave_speed, right_entropy_proxy = physical_flux(
      right.conservative_state,
      right.gamma,
      normal,
    )
    maximum_wave_speed = max(left_wave_speed, right_wave_speed)
    rusanov_flux = tuple(
      0.5 * (left_flux[channel] + right_flux[channel])
      - 0.5 * maximum_wave_speed
      * (
        float(right.conservative_state[channel])
        - float(left.conservative_state[channel])
      )
      for channel in range(4)
    )
    entropy_proxy = 0.5 * (left_entropy_proxy + right_entropy_proxy)
    if not isfinite(entropy_proxy) or entropy_proxy <= 0.0:
      raise ValueError('trace segment has an invalid endpoint entropy proxy')
    ####
    flux_samples.append(
      MocReflectedDomainGlobalMixedRegimeConservativeFluxSample(
        segment_index=index,
        midpoint_m=(
          0.5 * (left.point_m[0] + right.point_m[0]),
          0.5 * (left.point_m[1] + right.point_m[1]),
        ),
        normal_m=normal,
        segment_length_m=length,
        mass_flux_kg_m2_s=rusanov_flux[0],
        streamwise_momentum_flux_Pa=rusanov_flux[1],
        transverse_momentum_flux_Pa=rusanov_flux[2],
        energy_flux_W_m2=rusanov_flux[3],
        entropy_proxy=entropy_proxy,
        maximum_wave_speed_m_s=maximum_wave_speed,
        flux_scheme=(
          MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_CONSERVATIVE_FLUX_SCHEME
        ),
      )
    )
  ####
  return tuple(flux_samples)
####


def consume_reflected_domain_global_mixed_regime_state(
  closure: MocReflectedDomainGlobalPhysicalClosureResult,
  downstream: MocReflectedDomainGlobalCoupledDownstreamResult,
) -> MocReflectedDomainGlobalMixedRegimeStateConsumerResult:
  """Consume and independently replay one exact full-state downstream trace.

  The function intentionally accepts a complete coupled result rather than a
  bare trace.  That forces the consumer to verify the global closure identity,
  the coupled request lineage, and the retained global physical field before
  reading any conservative state.  It does not alter either input.
  """

  if not isinstance(closure, MocReflectedDomainGlobalPhysicalClosureResult):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.INVALID_INPUT,
      'closure must be a MocReflectedDomainGlobalPhysicalClosureResult',
    )
  ####
  if not isinstance(downstream, MocReflectedDomainGlobalCoupledDownstreamResult):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.INVALID_INPUT,
      'downstream must be a MocReflectedDomainGlobalCoupledDownstreamResult',
      closure=closure,
    )
  ####
  fingerprint = moc_reflected_domain_global_physical_closure_fingerprint(closure)
  if not closure.converged or not closure.physical_closure_verified:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.CLOSURE_LINEAGE_FAILURE,
      'mixed-regime state consumption requires a locally verified global '
      'physical closure',
      closure=closure,
      downstream=downstream,
      source_closure_fingerprint=fingerprint,
    )
  ####
  if not downstream.closure_lineage_verified or downstream.source_closure_fingerprint != fingerprint:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.CLOSURE_LINEAGE_FAILURE,
      'downstream result does not retain the exact global closure lineage',
      closure=closure,
      downstream=downstream,
      source_closure_fingerprint=fingerprint,
    )
  ####
  global_euler = closure.global_euler
  physical_field = None if global_euler is None else global_euler.physical_field
  exact_field = None if physical_field is None else physical_field.field
  if (
    exact_field is None
    or not physical_field.converged
    or not physical_field.physical_closure_verified
    or not physical_field.state_sampling_available
  ):
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.CLOSURE_LINEAGE_FAILURE,
      'exact global physical-field state sampling is not ready for consumption',
      closure=closure,
      downstream=downstream,
      source_closure_fingerprint=fingerprint,
    )
  ####
  try:
    global_cell_samples = exact_field.cell_state_samples()
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.STATE_AUDIT_FAILURE,
      f'exact global physical-field state sampling failed: {error}',
      closure=closure,
      downstream=downstream,
      source_closure_fingerprint=fingerprint,
      global_field_consumed=False,
    )
  ####
  global_field_consumed = bool(
    len(global_cell_samples) == len(exact_field.cells)
    and len(global_cell_samples) > 0
  )
  if not global_field_consumed:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.STATE_AUDIT_FAILURE,
      'exact global physical field did not expose complete retained cell state '
      'coverage; no downstream state was consumed',
      closure=closure,
      downstream=downstream,
      source_closure_fingerprint=fingerprint,
    )
  ####
  trace = downstream.downstream_boundary_trace
  if trace is None or not trace.local_trace_verified:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.TRACE_NOT_READY,
      'mixed-regime state consumption requires a locally verified full-state '
      'downstream trace',
      closure=closure,
      downstream=downstream,
      source_closure_fingerprint=fingerprint,
      global_field_consumed=True,
    )
  ####
  if trace.source_closure_fingerprint != fingerprint:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.CLOSURE_LINEAGE_FAILURE,
      'downstream trace does not retain the exact global closure fingerprint',
      closure=closure,
      downstream=downstream,
      trace=trace,
      source_closure_fingerprint=fingerprint,
      global_field_consumed=True,
    )
  ####
  try:
    replayed_trace = build_reflected_domain_global_coupled_downstream_boundary_trace(
      downstream
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.TRACE_REPLAY_FAILURE,
      f'full-state downstream trace replay failed: {error}',
      closure=closure,
      downstream=downstream,
      trace=trace,
      source_closure_fingerprint=fingerprint,
      global_field_consumed=True,
    )
  ####
  if replayed_trace != trace or not replayed_trace.local_trace_verified:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.TRACE_REPLAY_FAILURE,
      'retained downstream trace did not exactly match a fresh replay from '
      'the coupled conservative field',
      closure=closure,
      downstream=downstream,
      trace=trace,
      source_closure_fingerprint=fingerprint,
      closure_lineage_verified=True,
      global_field_consumed=True,
    )
  ####
  if trace.sample_count < 2:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.STATE_AUDIT_FAILURE,
      'full-state downstream trace requires at least two ordered samples',
      closure=closure,
      downstream=downstream,
      trace=trace,
      source_closure_fingerprint=fingerprint,
      closure_lineage_verified=True,
      global_field_consumed=True,
    )
  ####
  try:
    flux_samples = _build_flux_samples(trace)
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return _failure(
      MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.STATE_AUDIT_FAILURE,
      f'full-state conservative flux audit failed: {error}',
      closure=closure,
      downstream=downstream,
      trace=trace,
      source_closure_fingerprint=fingerprint,
      closure_lineage_verified=True,
      global_field_consumed=True,
    )
  ####
  entropy_values = tuple(float(sample.entropy_proxy) for sample in trace.samples)
  entropy_verified = bool(
    entropy_values and all(isfinite(value) and value > 0.0 for value in entropy_values)
  )
  frame_verified = bool(
    all(
      second.point_m[0] > first.point_m[0]
      for first, second in zip(trace.samples, trace.samples[1:])
    )
    and downstream.coupled_field is not None
    and tuple(sample.point_m for sample in trace.samples)
    == tuple(downstream.coupled_field.free_boundary_points_m)
  )
  full_state_verified = bool(
    len(trace.samples) == len(downstream.coupled_field.free_boundary_points_m)
    if downstream.coupled_field is not None
    else False
  )
  mass_verified = bool(flux_samples and all(isfinite(sample.mass_flux_kg_m2_s) for sample in flux_samples))
  streamwise_verified = bool(
    flux_samples
    and all(isfinite(sample.streamwise_momentum_flux_Pa) for sample in flux_samples)
  )
  transverse_verified = bool(
    flux_samples
    and all(isfinite(sample.transverse_momentum_flux_Pa) for sample in flux_samples)
  )
  energy_verified = bool(flux_samples and all(isfinite(sample.energy_flux_W_m2) for sample in flux_samples))
  ambient_verified = bool(
    trace.boundary_condition_verified
    and all(
      value <= trace.pressure_tolerance_fraction
      for value in trace.pressure_residual_fractions
    )
  )
  centerline_verified = bool(
    trace.centerline_condition_verified
    and len(trace.centerline_normal_velocity_residuals_m_s) == trace.sample_count - 1
  )
  consumed = bool(
    frame_verified
    and full_state_verified
    and mass_verified
    and streamwise_verified
    and transverse_verified
    and energy_verified
    and entropy_verified
    and ambient_verified
    and centerline_verified
  )
  status = (
    MocReflectedDomainGlobalMixedRegimeStateConsumerStatus
    .CONSUMED_LOCAL_RESEARCH_STATE
    if consumed
    else MocReflectedDomainGlobalMixedRegimeStateConsumerStatus.STATE_AUDIT_FAILURE
  )
  return MocReflectedDomainGlobalMixedRegimeStateConsumerResult(
    status=status,
    closure=closure,
    downstream=downstream,
    trace=trace,
    conservative_flux_samples=flux_samples,
    entropy_proxy_range=(min(entropy_values), max(entropy_values))
    if entropy_values
    else None,
    source_closure_fingerprint=fingerprint,
    closure_lineage_verified=True,
    global_field_consumed=True,
    full_state_trace_consumed=full_state_verified,
    frame_coverage_verified=frame_verified,
    mass_channel_verified=mass_verified,
    streamwise_momentum_channel_verified=streamwise_verified,
    transverse_momentum_channel_verified=transverse_verified,
    energy_channel_verified=energy_verified,
    entropy_channel_verified=entropy_verified,
    ambient_channel_verified=ambient_verified,
    centerline_channel_verified=centerline_verified,
    message=(
      'full conservative downstream trace was replayed and consumed as a '
      'research state record; upstream global feedback, canonical mixed-regime '
      'closure, refinement, external validation, and production promotion '
      'remain open'
    )
    if consumed
    else (
      'full conservative downstream trace replayed, but one or more state '
      'channels failed their independent consumer audit'
    ),
  )
####


def build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame(
  consumer: MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
) -> tuple[
  tuple[tuple[float, float, float, float], ...],
  tuple[tuple[float, float], ...],
]:
  """Build exact conservative targets and their retained 2-D trace frame.

  Each target is a conservative average on one retained trace segment, and
  each point is that segment's geometric midpoint.  The frame is intentionally
  not interpolated or projected onto a new grid.  The downstream Rusanov
  request still consumes the x projection through the compatibility helper
  below, while the full 2-D frame remains available for the future upstream
  state equation.
  """

  if not isinstance(
    consumer,
    MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
  ):
    raise TypeError(
      'consumer must be a '
      'MocReflectedDomainGlobalMixedRegimeStateConsumerResult'
    )
  ####
  if not consumer.consumed_local_research_state or consumer.trace is None:
    raise ValueError(
      'conservative boundary profile requires a locally consumed full-state '
      'trace'
    )
  ####
  trace = consumer.trace
  states: list[tuple[float, float, float, float]] = []
  points: list[tuple[float, float]] = []
  for left, right in zip(trace.samples, trace.samples[1:]):
    states.append(
      tuple(
        0.5 * (float(left.conservative_state[index])
               + float(right.conservative_state[index]))
        for index in range(4)
      )
    )
    points.append(
      (
        0.5 * (left.point_m[0] + right.point_m[0]),
        0.5 * (left.point_m[1] + right.point_m[1]),
      )
    )
  ####
  if not states or len(states) != trace.sample_count - 1:
    raise ValueError(
      'conservative boundary profile retained no complete trace segments'
    )
  ####
  return tuple(states), tuple(points)
####


def apply_reflected_domain_global_mixed_regime_conservative_boundary_state_profile_offset(
  profile: Sequence[Sequence[float]],
  offsets: Sequence[Sequence[float]] | None,
) -> tuple[tuple[float, float, float, float], ...]:
  """Apply an explicit research-only four-state offset on the exact frame.

  The offset is applied cell by cell with no interpolation, clipping, or
  regridding.  Thermodynamic admissibility of the resulting states is left to
  the typed coupled-Euler request, which validates positive density and
  pressure using the active constant-gamma trace.  This helper is deliberately
  agnostic about how a caller produced the offsets; the signed residual
  direction lane is the only current caller.
  """

  base = tuple(
    tuple(float(value) for value in state)
    for state in profile
  )
  if any(
    len(state) != 4 or any(not isfinite(value) for value in state)
    for state in base
  ):
    raise ValueError(
      'conservative state profile must contain finite four-component states'
    )
  ####
  if offsets is None:
    return base
  ####
  resolved_offsets = tuple(
    tuple(float(value) for value in offset)
    for offset in offsets
  )
  if len(resolved_offsets) != len(base):
    raise ValueError(
      'conservative state profile offsets must align one-to-one with the '
      'exact state-profile segments'
    )
  ####
  if any(
    len(offset) != 4 or any(not isfinite(value) for value in offset)
    for offset in resolved_offsets
  ):
    raise ValueError(
      'conservative state profile offsets must contain finite four-component '
      'values'
    )
  ####
  return tuple(
    tuple(state[index] + offset[index] for index in range(4))
    for state, offset in zip(base, resolved_offsets, strict=True)
  )
####


def build_reflected_domain_global_mixed_regime_conservative_boundary_profile(
  consumer: MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
) -> tuple[
  tuple[tuple[float, float, float, float], ...],
  tuple[float, ...],
]:
  """Build the exact x-projected profile required by the downstream solver.

  This compatibility view deliberately preserves the existing downstream
  request contract.  Call
  ``build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame``
  when the full physical trace frame is required.
  """

  profile, points = (
    build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame(
      consumer
    )
  )
  return profile, tuple(point[0] for point in points)
####


def build_reflected_domain_global_mixed_regime_conservative_boundary_entropy_profile(
  consumer: MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
) -> tuple[float, ...]:
  """Build the entropy-proxy target aligned with the conservative state frame.

  The entropy proxy is evaluated from the same segment-averaged conservative
  state used by the downstream state target.  It is not an entropy jump and it
  is not the interface-law second-law gate; it is the scalar entropy channel
  that a future upstream state equation must carry alongside the four
  conservative components.
  """

  _profile, points = (
    build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame(
      consumer
    )
  )
  samples = tuple(consumer.conservative_flux_samples)
  if len(samples) != len(points):
    raise ValueError(
      'entropy-proxy target and conservative state frame must align'
    )
  ####
  if any(sample.midpoint_m != point for sample, point in zip(samples, points)):
    raise ValueError(
      'entropy-proxy target retained a different segment-midpoint frame'
    )
  ####
  entropy_profile = tuple(float(sample.entropy_proxy) for sample in samples)
  if any(not isfinite(value) or value <= 0.0 for value in entropy_profile):
    raise ValueError('entropy-proxy target must contain finite positive values')
  ####
  return entropy_profile
####


class MocReflectedDomainGlobalMixedRegimeStateResolveStatus(str, Enum):
  """Typed outcomes of a fresh downstream solve consuming the full trace."""

  CONVERGED_LOCAL_RESEARCH_STATE_RESOLVE = (
    'converged-local-global-mixed-regime-state-resolve'
  )
  INVALID_INPUT = 'invalid_input'
  CONVERGED_LOCAL_FIXED_FLUX = 'converged-local-global-mixed-regime-fixed-flux'
  CONSUMER_NOT_READY = 'global-mixed-regime-state-resolve-consumer-not-ready'
  REQUEST_FAILURE = 'global-mixed-regime-state-resolve-request-failure'
  FRESH_SOLVER_FAILURE = 'global-mixed-regime-state-resolve-solver-failure'
  INDEPENDENT_AUDIT_FAILURE = (
    'global-mixed-regime-state-resolve-independent-audit-failure'
  )
####


@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeStateResolveResult:
  """Research evidence from one fresh full-state downstream re-solve."""

  status: MocReflectedDomainGlobalMixedRegimeStateResolveStatus
  consumer: MocReflectedDomainGlobalMixedRegimeStateConsumerResult | None
  request: MocReflectedDomainCoupledEulerFreeBoundaryRequest | None = None
  field: MocReflectedDomainCoupledEulerFreeBoundaryResult | None = None
  field_audit: Any | None = None
  conservative_state_profile: (
    tuple[tuple[float, float, float, float], ...]
  ) = ()
  conservative_state_profile_x_stations_m: tuple[float, ...] = ()
  conservative_state_profile_points_m: tuple[tuple[float, float], ...] = ()
  conservative_state_profile_offset_by_segment: (
    tuple[tuple[float, float, float, float], ...]
  ) = ()
  signed_state_profile_direction_consumed: bool = False
  entropy_proxy_profile: tuple[float, ...] = ()
  consumer_lineage_verified: bool = False
  profile_frame_verified: bool = False
  fresh_solver_invoked: bool = False
  fresh_field_lineage_verified: bool = False
  independent_audit_verified: bool = False
  canonical_free_boundary_verified: bool = False
  global_coupling_verified: bool = False
  chain_promotion_blocked: bool = True
  production_claim_allowed: bool = False
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocReflectedDomainGlobalMixedRegimeStateResolveStatus,
    ):
      raise TypeError('status must be a typed state-resolve status')
    ####
    if self.consumer is not None and not isinstance(
      self.consumer,
      MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
    ):
      raise TypeError('consumer must be typed or None')
    ####
    if self.request is not None and not isinstance(
      self.request,
      MocReflectedDomainCoupledEulerFreeBoundaryRequest,
    ):
      raise TypeError('request must be typed or None')
    ####
    if self.field is not None and not isinstance(
      self.field,
      MocReflectedDomainCoupledEulerFreeBoundaryResult,
    ):
      raise TypeError('field must be typed or None')
    ####
    profile = tuple(
      tuple(float(value) for value in state)
      for state in self.conservative_state_profile
    )
    if any(
      len(state) != 4 or any(not isfinite(value) for value in state)
      for state in profile
    ):
      raise ValueError('conservative_state_profile must contain finite four-tuples')
    ####
    stations = tuple(float(value) for value in self.conservative_state_profile_x_stations_m)
    if any(not isfinite(value) for value in stations):
      raise ValueError('conservative_state_profile_x_stations_m must be finite')
    ####
    points = tuple(
      tuple(float(value) for value in point)
      for point in self.conservative_state_profile_points_m
    )
    if any(
      len(point) != 2 or any(not isfinite(value) for value in point)
      for point in points
    ):
      raise ValueError(
        'conservative_state_profile_points_m must contain finite 2-D points'
      )
    ####
    profile_offsets = tuple(
      tuple(float(value) for value in offset)
      for offset in self.conservative_state_profile_offset_by_segment
    )
    if any(
      len(offset) != 4 or any(not isfinite(value) for value in offset)
      for offset in profile_offsets
    ):
      raise ValueError(
        'conservative_state_profile_offset_by_segment must contain finite '
        'four-component values'
      )
    ####
    if len(profile) != len(stations) or len(profile) != len(points):
      raise ValueError(
        'conservative state profile, x stations, and 2-D points must align'
      )
    ####
    if profile_offsets and len(profile_offsets) != len(profile):
      raise ValueError(
        'conservative_state_profile_offset_by_segment must align with the '
        'conservative state profile'
      )
    ####
    entropy_profile = tuple(float(value) for value in self.entropy_proxy_profile)
    if any(not isfinite(value) or value <= 0.0 for value in entropy_profile):
      raise ValueError('entropy_proxy_profile must contain finite positive values')
    ####
    if len(profile) != len(entropy_profile):
      raise ValueError('conservative state profile and entropy profile must align')
    ####
    if any(second <= first for first, second in zip(stations, stations[1:])):
      raise ValueError('conservative state profile stations must be ordered')
    ####
    if any(
      second[0] <= first[0]
      for first, second in zip(points, points[1:])
    ):
      raise ValueError(
        'conservative state profile 2-D points must be ordered in x'
      )
    ####
    object.__setattr__(self, 'conservative_state_profile', profile)
    object.__setattr__(self, 'conservative_state_profile_x_stations_m', stations)
    object.__setattr__(self, 'conservative_state_profile_points_m', points)
    object.__setattr__(
      self,
      'conservative_state_profile_offset_by_segment',
      profile_offsets,
    )
    if not isinstance(self.signed_state_profile_direction_consumed, bool):
      raise TypeError('signed_state_profile_direction_consumed must be a bool')
    ####
    object.__setattr__(self, 'entropy_proxy_profile', entropy_profile)
    for name in (
      'consumer_lineage_verified',
      'profile_frame_verified',
      'fresh_solver_invoked',
      'fresh_field_lineage_verified',
      'independent_audit_verified',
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
      raise ValueError('state resolve cannot claim canonical global coupling')
    ####
    if not self.chain_promotion_blocked or self.production_claim_allowed:
      raise ValueError('state resolve must remain promotion-blocked')
    ####
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def fresh_local_research_state_resolve_verified(self) -> bool:
    return bool(
      self.status
      is MocReflectedDomainGlobalMixedRegimeStateResolveStatus
      .CONVERGED_LOCAL_RESEARCH_STATE_RESOLVE
      and self.consumer_lineage_verified
      and self.profile_frame_verified
      and self.fresh_solver_invoked
      and self.fresh_field_lineage_verified
      and self.independent_audit_verified
      and self.field is not None
      and self.field.converged
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'model': 'research-global-mixed-regime-state-resolve-v1',
      'status': self.status.value,
      'fresh_local_research_state_resolve_verified': (
        self.fresh_local_research_state_resolve_verified
      ),
      'consumer_lineage_verified': self.consumer_lineage_verified,
      'profile_frame_verified': self.profile_frame_verified,
      'fresh_solver_invoked': self.fresh_solver_invoked,
      'fresh_field_lineage_verified': self.fresh_field_lineage_verified,
      'independent_audit_verified': self.independent_audit_verified,
      'conservative_state_profile': self.conservative_state_profile,
      'conservative_state_profile_x_stations_m': (
        self.conservative_state_profile_x_stations_m
      ),
      'conservative_state_profile_points_m': (
        self.conservative_state_profile_points_m
      ),
      'conservative_state_profile_offset_by_segment': (
        self.conservative_state_profile_offset_by_segment
      ),
      'signed_state_profile_direction_consumed': (
        self.signed_state_profile_direction_consumed
      ),
      'entropy_proxy_profile': self.entropy_proxy_profile,
      'request': None if self.request is None else self.request.as_report(),
      'field': None if self.field is None else self.field.as_report(),
      'field_audit': (
        None
        if self.field_audit is None
        else self.field_audit.as_report()
      ),
      'canonical_free_boundary_verified': False,
      'global_coupling_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def solve_reflected_domain_global_mixed_regime_state_consumer(
  consumer: MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
  *,
  apply_conservative_flux_profile: bool = False,
  apply_entropy_compatible_flux: bool = False,
  conservative_state_profile_offset_by_segment: (
    Sequence[Sequence[float]] | None
  ) = None,
) -> MocReflectedDomainGlobalMixedRegimeStateResolveResult:
  """Fresh-solve the coupled field with the consumed full-state trace.

  This is the first numerical consumer of the full downstream state packet.
  It binds adjacent trace-state averages to the exact existing coupled
  cell-center frame and uses the explicit conservative Rusanov boundary flux.
  ``apply_entropy_compatible_flux`` selects the live trace law that enforces
  the local discrete Euler entropy inequality.  The separate
  ``apply_conservative_flux_profile`` option exercises the experimental fixed
  interface-flux handoff; it is intentionally mutually exclusive because a
  retained numerical flux is not automatically an entropy-compatible
  free-boundary condition.  Neither path changes the upstream global closure,
  so neither can claim a global fixed point or production validity.

  ``conservative_state_profile_offset_by_segment`` is an explicit research
  preconditioning seam.  When supplied, it perturbs the exact conservative
  target on the retained trace frame before the live entropy-compatible flux
  consumes it.  It is not a calibrated state Jacobian or a production model.
  """

  if not isinstance(apply_conservative_flux_profile, bool):
    return MocReflectedDomainGlobalMixedRegimeStateResolveResult(
      status=MocReflectedDomainGlobalMixedRegimeStateResolveStatus.INVALID_INPUT,
      consumer=None,
      message='apply_conservative_flux_profile must be a bool',
    )
  ####
  if not isinstance(apply_entropy_compatible_flux, bool):
    return MocReflectedDomainGlobalMixedRegimeStateResolveResult(
      status=MocReflectedDomainGlobalMixedRegimeStateResolveStatus.INVALID_INPUT,
      consumer=None,
      message='apply_entropy_compatible_flux must be a bool',
    )
  ####
  if apply_conservative_flux_profile and apply_entropy_compatible_flux:
    return MocReflectedDomainGlobalMixedRegimeStateResolveResult(
      status=MocReflectedDomainGlobalMixedRegimeStateResolveStatus.INVALID_INPUT,
      consumer=None,
      message=(
        'fixed conservative-flux and entropy-compatible live-trace options '
        'are mutually exclusive'
      ),
    )
  ####

  if conservative_state_profile_offset_by_segment is not None and not isinstance(
    conservative_state_profile_offset_by_segment,
    Sequence,
  ):
    return MocReflectedDomainGlobalMixedRegimeStateResolveResult(
      status=MocReflectedDomainGlobalMixedRegimeStateResolveStatus.INVALID_INPUT,
      consumer=None,
      message=(
        'conservative_state_profile_offset_by_segment must be a sequence '
        'when supplied'
      ),
    )
  ####

  if not isinstance(
    consumer,
    MocReflectedDomainGlobalMixedRegimeStateConsumerResult,
  ):
    return MocReflectedDomainGlobalMixedRegimeStateResolveResult(
      status=MocReflectedDomainGlobalMixedRegimeStateResolveStatus.INVALID_INPUT,
      consumer=None,
      message=(
        'consumer must be a '
        'MocReflectedDomainGlobalMixedRegimeStateConsumerResult'
      ),
    )
  ####
  if not consumer.consumed_local_research_state:
    return MocReflectedDomainGlobalMixedRegimeStateResolveResult(
      status=MocReflectedDomainGlobalMixedRegimeStateResolveStatus.CONSUMER_NOT_READY,
      consumer=consumer,
      consumer_lineage_verified=consumer.closure_lineage_verified,
      message=(
        'fresh full-state solve requires a locally consumed conservative trace'
      ),
    )
  ####
  downstream = consumer.downstream
  baseline_request = None if downstream is None else downstream.coupled_request
  if baseline_request is None:
    return MocReflectedDomainGlobalMixedRegimeStateResolveResult(
      status=MocReflectedDomainGlobalMixedRegimeStateResolveStatus.REQUEST_FAILURE,
      consumer=consumer,
      consumer_lineage_verified=True,
      message='consumed state retained no coupled-Euler request for re-solving',
    )
  ####
  try:
    profile, profile_points = (
      build_reflected_domain_global_mixed_regime_conservative_boundary_state_frame(
        consumer
      )
    )
    profile_offsets = (
      ()
      if conservative_state_profile_offset_by_segment is None
      else tuple(
        tuple(float(value) for value in offset)
        for offset in conservative_state_profile_offset_by_segment
      )
    )
    profile = (
      apply_reflected_domain_global_mixed_regime_conservative_boundary_state_profile_offset(
        profile,
        profile_offsets if conservative_state_profile_offset_by_segment is not None else None,
      )
    )
    signed_state_profile_direction_consumed = bool(profile_offsets)
    profile_x = tuple(point[0] for point in profile_points)
    entropy_profile = (
      build_reflected_domain_global_mixed_regime_conservative_boundary_entropy_profile(
        consumer
      )
    )
    flux_profile = (
      tuple(
        MocReflectedDomainCoupledEulerFreeBoundaryFluxTarget(
          midpoint_m=sample.midpoint_m,
          normal_m=sample.normal_m,
          segment_length_m=sample.segment_length_m,
          flux=(
            sample.mass_flux_kg_m2_s,
            sample.streamwise_momentum_flux_Pa,
            sample.transverse_momentum_flux_Pa,
            sample.energy_flux_W_m2,
          ),
          maximum_wave_speed_m_s=sample.maximum_wave_speed_m_s,
          scheme=sample.flux_scheme,
        )
        for sample in consumer.conservative_flux_samples
      )
      if apply_conservative_flux_profile
      else None
    )
    trace_flux_mode = (
      MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
      .CONSERVATIVE_STATE_TRACE_ENTROPY_COMPATIBLE_RUSANOV
      if apply_entropy_compatible_flux
      else MocReflectedDomainCoupledEulerFreeBoundaryFluxMode
      .CONSERVATIVE_STATE_TRACE_RUSANOV
    )
    trace = consumer.trace
    if trace is None:
      raise ValueError('consumed state did not retain its boundary trace')
    ####
    coupled_field = downstream.coupled_field
    if coupled_field is None or not coupled_field.cell_vertices_by_cell_m:
      raise ValueError(
        'consumed state did not retain the coupled mesh needed to bind the '
        'flux frame'
      )
    ####
    lower_ordinate = min(
      float(point[1])
      for cell in coupled_field.cell_vertices_by_cell_m
      for point in cell
    )
    request = replace(
      baseline_request,
      source=(f'{baseline_request.source}:global-mixed-regime-state-consumer-v1'),
      free_boundary_flux_mode=trace_flux_mode,
      free_boundary_conservative_state_profile=profile,
      free_boundary_conservative_state_profile_x_stations_m=profile_x,
      free_boundary_conservative_state_profile_source=(
        'research-global-mixed-regime-signed-residual-state-profile-direction-v1'
        if signed_state_profile_direction_consumed
        else 'research-global-coupled-downstream-full-state-trace-v1'
      ),
      free_boundary_conservative_flux_profile=flux_profile,
      free_boundary_conservative_flux_profile_source=(
        'research-global-mixed-regime-rusanov-flux-packet-v1'
        if apply_conservative_flux_profile
        else None
      ),
      free_boundary_geometry_profile_y_m=tuple(
        float(sample.point_m[1]) for sample in trace.samples
      ),
      free_boundary_geometry_profile_x_stations_m=tuple(
        float(sample.point_m[0]) for sample in trace.samples
      ),
      free_boundary_geometry_profile_source=(
        'research-global-mixed-regime-rusanov-flux-frame-v1'
      ),
      free_boundary_geometry_profile_lower_ordinate_m=lower_ordinate,
    )
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeStateResolveResult(
      status=MocReflectedDomainGlobalMixedRegimeStateResolveStatus.REQUEST_FAILURE,
      consumer=consumer,
      consumer_lineage_verified=True,
      message=f'full-state coupled request construction failed: {error}',
    )
  ####
  try:
    field = solve_reflected_domain_coupled_euler_free_boundary(request)
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeStateResolveResult(
      status=MocReflectedDomainGlobalMixedRegimeStateResolveStatus.FRESH_SOLVER_FAILURE,
      consumer=consumer,
      request=request,
      conservative_state_profile=profile,
      conservative_state_profile_x_stations_m=profile_x,
      conservative_state_profile_points_m=profile_points,
      conservative_state_profile_offset_by_segment=profile_offsets,
      signed_state_profile_direction_consumed=(
        signed_state_profile_direction_consumed
      ),
      entropy_proxy_profile=entropy_profile,
      consumer_lineage_verified=True,
      profile_frame_verified=True,
      fresh_solver_invoked=True,
      message=f'full-state coupled solver raised: {error}',
    )
  ####
  try:
    from exhaust_plume.validation.moc_coupled_euler_free_boundary import (
      measure_reflected_domain_coupled_euler_free_boundary,
    )

    field_audit = measure_reflected_domain_coupled_euler_free_boundary(field)
  except (ArithmeticError, FloatingPointError, TypeError, ValueError) as error:
    return MocReflectedDomainGlobalMixedRegimeStateResolveResult(
      status=(
        MocReflectedDomainGlobalMixedRegimeStateResolveStatus
        .INDEPENDENT_AUDIT_FAILURE
      ),
      consumer=consumer,
      request=request,
      field=field,
      conservative_state_profile=profile,
      conservative_state_profile_x_stations_m=profile_x,
      conservative_state_profile_points_m=profile_points,
      conservative_state_profile_offset_by_segment=profile_offsets,
      signed_state_profile_direction_consumed=(
        signed_state_profile_direction_consumed
      ),
      entropy_proxy_profile=entropy_profile,
      consumer_lineage_verified=True,
      profile_frame_verified=True,
      fresh_solver_invoked=True,
      fresh_field_lineage_verified=field.request is request,
      message=f'full-state coupled independent audit raised: {error}',
    )
  ####
  # A fixed face flux overrides the live state law. Check its frame and
  # the independently replayed fluxes, without crediting state feedback.
  if apply_conservative_flux_profile:
    consumed = bool(
      request.free_boundary_conservative_flux_profile
      and field.free_boundary_conservative_flux_profile_consumed
      and field.free_boundary_conservative_flux_profile_frame_verified
      and not field.free_boundary_conservative_state_profile_consumed
    )
  else:
    consumed = bool(
      request.free_boundary_conservative_flux_profile is None
      and request.free_boundary_flux_mode is trace_flux_mode
      and field.free_boundary_conservative_state_profile_consumed
      and not field.free_boundary_conservative_flux_profile_consumed
    )
  ####
  field_lineage_verified = field.request is request and consumed
  audit_verified = bool(
    getattr(field_audit, 'converged', False)
    and getattr(field_audit, 'local_consistency_verified', False)
    and (
      not apply_conservative_flux_profile
      or getattr(field_audit, 'free_boundary_conservative_flux_profile_verified', False)
    )
  )
  local = bool(
    field.status
    is MocReflectedDomainCoupledEulerFreeBoundaryStatus
    .CONVERGED_LOCAL_PHYSICAL_CLOSURE
    and field.converged
    and field_lineage_verified
    and audit_verified
  )
  status = MocReflectedDomainGlobalMixedRegimeStateResolveStatus
  if local and apply_conservative_flux_profile:
    outcome = status.CONVERGED_LOCAL_FIXED_FLUX
    message = (
      'Fixed interface fluxes passed the local solve and independent audit. '
      'Live state feedback, global closure and production promotion remain open.'
    )
  elif local:
    outcome = status.CONVERGED_LOCAL_RESEARCH_STATE_RESOLVE
    message = (
      'fresh coupled Euler solve consumed the full conservative downstream '
      'trace; canonical global feedback, free-boundary closure, refinement, '
      'external validation, and production promotion remain open'
    )
  elif not field.converged:
    outcome = status.FRESH_SOLVER_FAILURE
    message = f'Fresh coupled Euler solve failed ({field.status.value}) without fallback'
  else:
    outcome = status.INDEPENDENT_AUDIT_FAILURE
    message = (
      'Fresh coupled Euler solve failed the boundary profile identity check'
      if not field_lineage_verified
      else f'Fresh coupled Euler solve failed independent audit ({getattr(field_audit, "status", "unknown")})'
    )
  ####
  return MocReflectedDomainGlobalMixedRegimeStateResolveResult(
    status=outcome,
    consumer=consumer,
    request=request,
    field=field,
    field_audit=field_audit,
    conservative_state_profile=profile,
    conservative_state_profile_x_stations_m=profile_x,
    conservative_state_profile_points_m=profile_points,
    conservative_state_profile_offset_by_segment=profile_offsets,
    signed_state_profile_direction_consumed=(
      signed_state_profile_direction_consumed
    ),
    entropy_proxy_profile=entropy_profile,
    consumer_lineage_verified=True,
    profile_frame_verified=True,
    fresh_solver_invoked=True,
    fresh_field_lineage_verified=field_lineage_verified,
    independent_audit_verified=audit_verified,
    message=message,
  )
####
