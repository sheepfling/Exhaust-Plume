"""Open reflected continuation from an exact-Euler attachment patch.

This adapter hands exact supported attachment states to the existing
terminal-reflection and alternating-source remeshers. Missing source pairs
remain explicit gaps, and total-pressure lineage is carried unchanged. A
successful handoff is a bounded research remesh, not physical closure or a
production shock-cell source.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite

from exhaust_plume.models.moc.ambient_shock_strip import (
  MocAmbientShockStripResult,
  MocAmbientShockStripStatus,
)
from exhaust_plume.models.moc.chain import (
  MocChainBoundarySample,
  MocCharacteristicTraceResult,
  validate_characteristic_trace,
)
from exhaust_plume.models.moc.euler_ambient_attachment import (
  MocEulerAmbientAttachmentPatchResult,
  MocEulerAmbientAttachmentPatchStatus,
)
from exhaust_plume.models.moc.primitives import CharacteristicFamily
from exhaust_plume.models.moc.reflected_domain import (
  MocReflectedDomainAlternatingSourceResult,
  solve_reflected_domain_alternating_source,
)
from exhaust_plume.models.moc.terminal_patch import (
  MocTerminalReflectionPatchResult,
  assemble_terminal_trace_centerline_patch,
)

__all__ = (
  'MocEulerAmbientAttachmentReflectionStatus',
  'MocEulerAmbientAttachmentReflectionResult',
  'continue_euler_ambient_attachment_reflection',
)


class MocEulerAmbientAttachmentReflectionStatus(str, Enum):
  """Outcome of the exact-Euler attachment continuation handoff."""

  CONVERGED_OPEN_RESEARCH = 'converged_open_euler_attachment_reflection'
  INVALID_INPUT = 'invalid_input'
  ATTACHMENT_PATCH_REQUIRED = 'euler_attachment_patch_required'
  SOURCE_BOUNDARIES_REQUIRED = 'euler_attachment_source_boundaries_required'
  ENTROPY_LINEAGE_FAILURE = 'euler_attachment_reflection_entropy_lineage_failure'
  TERMINAL_TRACE_UNSUPPORTED = 'euler_attachment_terminal_trace_unsupported'
  TERMINAL_TRACE_FAILURE = 'euler_attachment_terminal_trace_failure'
  REFLECTION_FAILURE = 'euler_attachment_terminal_reflection_failure'
  SOURCE_BAND_FAILURE = 'euler_attachment_reflected_source_band_failure'
####


@dataclass(frozen=True, slots=True)
class MocEulerAmbientAttachmentReflectionResult:
  """A source-indexed, open continuation of an Euler attachment patch."""

  status: MocEulerAmbientAttachmentReflectionStatus
  attachment_patch: MocEulerAmbientAttachmentPatchResult | None
  trace_source_strip: MocAmbientShockStripResult | None
  terminal_trace_samples: tuple[MocChainBoundarySample, ...]
  terminal_trace_source_pairs: tuple[tuple[int, int] | None, ...]
  supported_terminal_minus_source_indices: tuple[int, ...]
  missing_terminal_minus_source_indices: tuple[int, ...]
  terminal_trace_validation: MocCharacteristicTraceResult | None
  reflection_patch: MocTerminalReflectionPatchResult | None
  alternating_source_band: MocReflectedDomainAlternatingSourceResult | None
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(self.status, MocEulerAmbientAttachmentReflectionStatus):
      raise TypeError(
        'status must be a MocEulerAmbientAttachmentReflectionStatus'
      )
    ####
    for name, expected in (
      ('attachment_patch', MocEulerAmbientAttachmentPatchResult),
      ('trace_source_strip', MocAmbientShockStripResult),
      ('terminal_trace_validation', MocCharacteristicTraceResult),
      ('reflection_patch', MocTerminalReflectionPatchResult),
      ('alternating_source_band', MocReflectedDomainAlternatingSourceResult),
    ):
      value = getattr(self, name)
      if value is not None and not isinstance(value, expected):
        raise TypeError(f'{name} must be {expected.__name__} or None')
      ####
    ####

    samples = tuple(self.terminal_trace_samples)
    source_pairs = tuple(
      None if pair is None else tuple(pair)
      for pair in self.terminal_trace_source_pairs
    )
    supported = tuple(self.supported_terminal_minus_source_indices)
    missing = tuple(self.missing_terminal_minus_source_indices)
    if any(not isinstance(sample, MocChainBoundarySample) for sample in samples):
      raise TypeError('terminal_trace_samples must contain typed boundary samples')
    ####
    if len(source_pairs) != len(samples):
      raise ValueError('terminal trace source pairs must align with trace samples')
    ####
    if any(
      pair is not None
      and (
        len(pair) != 2
        or any(
          isinstance(index, bool) or not isinstance(index, int) or index < 0
          for index in pair
        )
      )
      for pair in source_pairs
    ):
      raise ValueError('terminal trace source pairs must be nonnegative index pairs')
    ####
    if any(
      isinstance(index, bool) or not isinstance(index, int) or index < 0
      for index in (*supported, *missing)
    ):
      raise ValueError('terminal source indices must be nonnegative integers')
    ####
    if tuple(sorted(set(supported))) != supported:
      raise ValueError('supported terminal source indices must be unique and ordered')
    ####
    if tuple(sorted(set(missing))) != missing:
      raise ValueError('missing terminal source indices must be unique and ordered')
    ####
    if set(supported) & set(missing):
      raise ValueError('a terminal source index cannot be both supported and missing')
    ####
    object.__setattr__(self, 'terminal_trace_samples', samples)
    object.__setattr__(self, 'terminal_trace_source_pairs', source_pairs)
    object.__setattr__(self, 'supported_terminal_minus_source_indices', supported)
    object.__setattr__(self, 'missing_terminal_minus_source_indices', missing)
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    """Whether both bounded open continuation stages converged locally."""

    return bool(
      self.status is MocEulerAmbientAttachmentReflectionStatus.CONVERGED_OPEN_RESEARCH
      and self.terminal_trace_validation is not None
      and self.terminal_trace_validation.converged
      and self.reflection_patch is not None
      and self.reflection_patch.converged
      and self.alternating_source_band is not None
      and self.alternating_source_band.converged
    )
  ####

  @property
  def physical_closure_verified(self) -> bool:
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

  def as_report(self) -> dict[str, object]:
    return {
      'status': self.status.value,
      'converged': self.converged,
      'research_only': True,
      'attachment_patch_status': (
        None if self.attachment_patch is None else self.attachment_patch.status.value
      ),
      'trace_source_strip_status': (
        None if self.trace_source_strip is None else self.trace_source_strip.status.value
      ),
      'terminal_trace_sample_count': len(self.terminal_trace_samples),
      'terminal_trace_samples': [
        sample.as_report() for sample in self.terminal_trace_samples
      ],
      'terminal_trace_source_pairs': [
        None if pair is None else list(pair)
        for pair in self.terminal_trace_source_pairs
      ],
      'supported_terminal_minus_source_indices': list(
        self.supported_terminal_minus_source_indices
      ),
      'missing_terminal_minus_source_indices': list(
        self.missing_terminal_minus_source_indices
      ),
      'terminal_trace_validation': (
        None
        if self.terminal_trace_validation is None
        else self.terminal_trace_validation.as_report()
      ),
      'reflection_patch': (
        None if self.reflection_patch is None else self.reflection_patch.as_report()
      ),
      'alternating_source_band': (
        None
        if self.alternating_source_band is None
        else self.alternating_source_band.as_report()
      ),
      'physical_closure_verified': False,
      'chain_promotion_blocked': True,
      'production_claim_allowed': False,
      'message': self.message,
    }
  ####
####


def _result(
  status: MocEulerAmbientAttachmentReflectionStatus,
  *,
  attachment_patch: MocEulerAmbientAttachmentPatchResult | None,
  message: str,
  trace_source_strip: MocAmbientShockStripResult | None = None,
  terminal_trace_samples: tuple[MocChainBoundarySample, ...] = (),
  terminal_trace_source_pairs: tuple[tuple[int, int] | None, ...] = (),
  supported_terminal_minus_source_indices: tuple[int, ...] = (),
  missing_terminal_minus_source_indices: tuple[int, ...] = (),
  terminal_trace_validation: MocCharacteristicTraceResult | None = None,
  reflection_patch: MocTerminalReflectionPatchResult | None = None,
  alternating_source_band: MocReflectedDomainAlternatingSourceResult | None = None,
) -> MocEulerAmbientAttachmentReflectionResult:
  return MocEulerAmbientAttachmentReflectionResult(
    status=status,
    attachment_patch=attachment_patch,
    trace_source_strip=trace_source_strip,
    terminal_trace_samples=terminal_trace_samples,
    terminal_trace_source_pairs=terminal_trace_source_pairs,
    supported_terminal_minus_source_indices=supported_terminal_minus_source_indices,
    missing_terminal_minus_source_indices=missing_terminal_minus_source_indices,
    terminal_trace_validation=terminal_trace_validation,
    reflection_patch=reflection_patch,
    alternating_source_band=alternating_source_band,
    message=message,
  )
####


def continue_euler_ambient_attachment_reflection(
  attachment_patch: MocEulerAmbientAttachmentPatchResult,
  *,
  trace_forward_tolerance_m: float | None = None,
  source_band_position_tolerance_m: float = 1.0e-3,
  source_band_forward_tolerance_m: float = 1.0e-4,
) -> MocEulerAmbientAttachmentReflectionResult:
  """Continue exact supported attachment states through two open remeshes.

  The terminal C+ row is formed only from the exact final shock state and
  supported attachment nodes on that row. Missing minus-source indices are
  returned explicitly and are never interpolated. Total pressure is copied
  from each source state into the trace, then from the reflected patch's
  outgoing trace into the alternating-family source band.
  """

  if not isinstance(attachment_patch, MocEulerAmbientAttachmentPatchResult):
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.INVALID_INPUT,
      attachment_patch=None,
      message='attachment_patch must be a MocEulerAmbientAttachmentPatchResult',
    )
  ####
  try:
    source_band_position_tolerance = float(source_band_position_tolerance_m)
    source_band_forward_tolerance = float(source_band_forward_tolerance_m)
    trace_forward_tolerance = (
      None
      if trace_forward_tolerance_m is None
      else float(trace_forward_tolerance_m)
    )
  except (TypeError, ValueError) as error:
    raise ValueError('continuation tolerances must be numeric') from error
  ####
  if (
    isinstance(source_band_position_tolerance_m, bool)
    or not isfinite(source_band_position_tolerance)
    or source_band_position_tolerance <= 0.0
  ):
    raise ValueError('source_band_position_tolerance_m must be finite and positive')
  ####
  if (
    isinstance(source_band_forward_tolerance_m, bool)
    or not isfinite(source_band_forward_tolerance)
    or source_band_forward_tolerance <= 0.0
  ):
    raise ValueError('source_band_forward_tolerance_m must be finite and positive')
  ####
  if trace_forward_tolerance is not None and (
    isinstance(trace_forward_tolerance_m, bool)
    or not isfinite(trace_forward_tolerance)
    or trace_forward_tolerance <= 0.0
  ):
    raise ValueError('trace_forward_tolerance_m must be finite and positive')
  ####

  if (
    attachment_patch.status
    is MocEulerAmbientAttachmentPatchStatus.ENTROPY_LINEAGE_FAILURE
  ):
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.ENTROPY_LINEAGE_FAILURE,
      attachment_patch=attachment_patch,
      message=(
        'the attachment patch rejected its first forward source pair for '
        'incompatible total-pressure lineage'
      ),
    )
  ####
  if not attachment_patch.converged:
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.ATTACHMENT_PATCH_REQUIRED,
      attachment_patch=attachment_patch,
      message=(
        'a converged connected exact-Euler attachment patch is required: '
        f'{attachment_patch.status.value}: {attachment_patch.message}'
      ),
    )
  ####

  shock = attachment_patch.shock_boundary
  march = attachment_patch.ambient_march
  if (
    shock is None
    or march is None
    or not shock.converged
    or not shock.local_euler_verified
    or not march.converged
    or not march.ambient_boundary.converged
    or shock is not march.shock_boundary
  ):
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.SOURCE_BOUNDARIES_REQUIRED,
      attachment_patch=attachment_patch,
      message='the patch must retain its aligned, locally verified shock and ambient sources',
    )
  ####

  source_count = len(shock.shock_points_m)
  terminal_plus_index = source_count - 1
  if (
    source_count < 3
    or len(shock.downstream_states) != source_count
    or len(shock.downstream_total_pressure_Pa) != source_count
    or len(march.boundary_samples) != source_count
    or march.ambient_pressure_Pa is None
    or march.ambient_boundary.ambient_pressure_Pa is None
  ):
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.SOURCE_BOUNDARIES_REQUIRED,
      attachment_patch=attachment_patch,
      message='shock and ambient source arrays must be aligned and pressure-bound',
    )
  ####
  boundary_ambient_pressure = march.ambient_boundary.ambient_pressure_Pa
  assert boundary_ambient_pressure is not None
  ambient_pressure_scale = max(
    abs(march.ambient_pressure_Pa), abs(boundary_ambient_pressure)
  )
  if (
    not isfinite(boundary_ambient_pressure)
    or boundary_ambient_pressure <= 0.0
    or abs(march.ambient_pressure_Pa - boundary_ambient_pressure)
    > attachment_patch.pressure_tolerance * ambient_pressure_scale
  ):
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.SOURCE_BOUNDARIES_REQUIRED,
      attachment_patch=attachment_patch,
      message='march and ambient boundary must retain the same pressure target',
    )
  ####
  if not isfinite(march.ambient_pressure_Pa) or march.ambient_pressure_Pa <= 0.0:
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.SOURCE_BOUNDARIES_REQUIRED,
      attachment_patch=attachment_patch,
      message='the retained ambient pressure must be finite and positive',
    )
  ####

  terminal_nodes = tuple(
    sorted(
      (
        node
        for node in attachment_patch.nodes
        if node.centerline_index == terminal_plus_index
      ),
      key=lambda node: node.boundary_index,
    )
  )
  terminal_indices = tuple(node.boundary_index for node in terminal_nodes)
  if (
    len(set(terminal_indices)) != len(terminal_indices)
    or any(index < 1 or index >= source_count for index in terminal_indices)
  ):
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.TERMINAL_TRACE_UNSUPPORTED,
      attachment_patch=attachment_patch,
      supported_terminal_minus_source_indices=terminal_indices,
      message='terminal attachment nodes have duplicate or out-of-range source indices',
    )
  ####

  missing_indices = tuple(
    index for index in range(1, source_count) if index not in set(terminal_indices)
  )
  unsupported_terminal_indices = tuple(
    sorted(
      minus_index
      for plus_index, minus_index in attachment_patch.unsupported_source_pairs
      if plus_index == terminal_plus_index
    )
  )
  if (
    missing_indices != unsupported_terminal_indices
    or attachment_patch.unexamined_source_pair_count != 0
    or not terminal_nodes
    or terminal_indices[-1] != source_count - 1
  ):
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.TERMINAL_TRACE_UNSUPPORTED,
      attachment_patch=attachment_patch,
      supported_terminal_minus_source_indices=terminal_indices,
      missing_terminal_minus_source_indices=missing_indices,
      message=(
        'terminal source support is incomplete or its missing indices are not '
        'fully accounted for by the attachment audit'
      ),
    )
  ####

  shock_state = shock.downstream_states[-1]
  shock_pressure = float(shock.downstream_total_pressure_Pa[-1])
  if not isfinite(shock_pressure) or shock_pressure <= 0.0:
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.SOURCE_BOUNDARIES_REQUIRED,
      attachment_patch=attachment_patch,
      message='the terminal shock state has invalid total-pressure lineage',
    )
  ####

  trace_samples_list = [
    MocChainBoundarySample(state=shock_state, total_pressure_Pa=shock_pressure)
  ]
  source_pairs_list: list[tuple[int, int] | None] = [None]
  for node in terminal_nodes:
    if node.total_pressure_Pa is None or not isfinite(node.total_pressure_Pa):
      return _result(
        MocEulerAmbientAttachmentReflectionStatus.ENTROPY_LINEAGE_FAILURE,
        attachment_patch=attachment_patch,
        supported_terminal_minus_source_indices=terminal_indices,
        missing_terminal_minus_source_indices=missing_indices,
        message=(
          f'terminal source pair ({node.centerline_index}, {node.boundary_index}) '
          'does not retain total pressure'
        ),
      )
    ####
    relative_pressure_residual = abs(node.total_pressure_Pa - shock_pressure) / max(
      abs(node.total_pressure_Pa), abs(shock_pressure)
    )
    if relative_pressure_residual > attachment_patch.pressure_tolerance:
      return _result(
        MocEulerAmbientAttachmentReflectionStatus.ENTROPY_LINEAGE_FAILURE,
        attachment_patch=attachment_patch,
        supported_terminal_minus_source_indices=terminal_indices,
        missing_terminal_minus_source_indices=missing_indices,
        message=(
          f'terminal source pair ({node.centerline_index}, {node.boundary_index}) '
          'has incompatible total-pressure lineage'
        ),
      )
    ####
    trace_samples_list.append(
      MocChainBoundarySample(
        state=node.state,
        total_pressure_Pa=node.total_pressure_Pa,
      )
    )
    source_pairs_list.append((node.centerline_index, node.boundary_index))
  ####

  trace_samples = tuple(trace_samples_list)
  source_pairs = tuple(source_pairs_list)
  trace_validation = validate_characteristic_trace(
    trace_samples,
    CharacteristicFamily.PLUS,
    position_tolerance_m=attachment_patch.position_tolerance_m,
    forward_position_tolerance_m=trace_forward_tolerance_m,
    invariant_tolerance=attachment_patch.invariant_tolerance,
  )
  if not trace_validation.converged:
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.TERMINAL_TRACE_FAILURE,
      attachment_patch=attachment_patch,
      terminal_trace_samples=trace_samples,
      terminal_trace_source_pairs=source_pairs,
      supported_terminal_minus_source_indices=terminal_indices,
      missing_terminal_minus_source_indices=missing_indices,
      terminal_trace_validation=trace_validation,
      message=f'terminal C+ trace failed validation: {trace_validation.message}',
    )
  ####

  pressure_ratios = tuple(
    downstream / upstream
    for downstream, upstream in zip(
      shock.downstream_total_pressure_Pa,
      shock.upstream_total_pressure_Pa,
      strict=True,
    )
  )
  trace_source_strip = MocAmbientShockStripResult(
    status=MocAmbientShockStripStatus.CONVERGED_OPEN,
    characteristic_layer_count=terminal_plus_index,
    nodes=attachment_patch.nodes,
    cells=attachment_patch.cells,
    topology=attachment_patch.topology,
    shock_boundary_points_m=shock.shock_points_m,
    ambient_boundary_points_m=tuple(
      sample.point_m for sample in march.boundary_samples
    ),
    terminal_trace_points_m=tuple(sample.point_m for sample in trace_samples),
    terminal_trace_states=tuple(sample.state for sample in trace_samples),
    terminal_trace_total_pressure_Pa=tuple(
      sample.total_pressure_Pa for sample in trace_samples
    ),
    ambient_boundary=march.ambient_boundary,
    maximum_geometry_residual_m=attachment_patch.maximum_geometry_residual_m,
    maximum_absolute_invariant_residual=attachment_patch.maximum_invariant_residual,
    minimum_post_shock_total_pressure_ratio=min(pressure_ratios),
    maximum_post_shock_total_pressure_ratio=max(pressure_ratios),
    message=(
      'adapter view of exact supported attachment nodes; terminal source gaps '
      'are retained by the parent result and no unsupported node is inferred'
    ),
    terminal_trace_position_tolerance_m=attachment_patch.position_tolerance_m,
    terminal_trace_invariant_tolerance=attachment_patch.invariant_tolerance,
  )
  reflection = assemble_terminal_trace_centerline_patch(
    trace_source_strip,
    trace_position_tolerance_m=attachment_patch.position_tolerance_m,
    trace_forward_tolerance_m=trace_forward_tolerance_m,
    invariant_tolerance=attachment_patch.invariant_tolerance,
  )
  if not reflection.converged:
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.REFLECTION_FAILURE,
      attachment_patch=attachment_patch,
      trace_source_strip=trace_source_strip,
      terminal_trace_samples=trace_samples,
      terminal_trace_source_pairs=source_pairs,
      supported_terminal_minus_source_indices=terminal_indices,
      missing_terminal_minus_source_indices=missing_indices,
      terminal_trace_validation=trace_validation,
      reflection_patch=reflection,
      message=f'terminal reflection patch failed: {reflection.message}',
    )
  ####

  outgoing_samples = reflection.outgoing_trace_samples
  if len(outgoing_samples) < 3:
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.REFLECTION_FAILURE,
      attachment_patch=attachment_patch,
      trace_source_strip=trace_source_strip,
      terminal_trace_samples=trace_samples,
      terminal_trace_source_pairs=source_pairs,
      supported_terminal_minus_source_indices=terminal_indices,
      missing_terminal_minus_source_indices=missing_indices,
      terminal_trace_validation=trace_validation,
      reflection_patch=reflection,
      message='reflected outgoing C- trace has fewer than three samples',
    )
  ####

  source_band = solve_reflected_domain_alternating_source(
    reflection,
    march.ambient_pressure_Pa,
    total_pressure_Pa=outgoing_samples[0].total_pressure_Pa,
    source_sample_count=len(outgoing_samples),
    centerline_total_pressure_Pa=tuple(
      sample.total_pressure_Pa for sample in outgoing_samples
    ),
    position_tolerance_m=source_band_position_tolerance,
    trace_forward_tolerance_m=source_band_forward_tolerance,
    invariant_tolerance=attachment_patch.invariant_tolerance,
    pressure_tolerance=attachment_patch.pressure_tolerance,
  )
  if not source_band.converged:
    return _result(
      MocEulerAmbientAttachmentReflectionStatus.SOURCE_BAND_FAILURE,
      attachment_patch=attachment_patch,
      trace_source_strip=trace_source_strip,
      terminal_trace_samples=trace_samples,
      terminal_trace_source_pairs=source_pairs,
      supported_terminal_minus_source_indices=terminal_indices,
      missing_terminal_minus_source_indices=missing_indices,
      terminal_trace_validation=trace_validation,
      reflection_patch=reflection,
      alternating_source_band=source_band,
      message=f'alternating reflected source band failed: {source_band.message}',
    )
  ####

  return _result(
    MocEulerAmbientAttachmentReflectionStatus.CONVERGED_OPEN_RESEARCH,
    attachment_patch=attachment_patch,
    trace_source_strip=trace_source_strip,
    terminal_trace_samples=trace_samples,
    terminal_trace_source_pairs=source_pairs,
    supported_terminal_minus_source_indices=terminal_indices,
    missing_terminal_minus_source_indices=missing_indices,
    terminal_trace_validation=trace_validation,
    reflection_patch=reflection,
    alternating_source_band=source_band,
    message=(
      'exact supported attachment states continued through terminal reflection '
      'and an alternating-family source band; global physical closure remains open'
    ),
  )
####
