"""Independent reconstruction audit for source-bound rotational strips."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import exp, isfinite, log

from exhaust_plume.models.moc.primitives import inverse_prandtl_meyer_angle_rad
from exhaust_plume.models.moc.rotational_characteristics import (
  MocRotationalCharacteristicState,
)
from exhaust_plume.models.moc.rotational_field import (
  MocRotationalCharacteristicFieldStatus,
  assemble_rotational_companion_characteristic_strip,
)
from exhaust_plume.models.moc.rotational_source_strip import (
  MocRotationalSourceStripResult,
)

__all__ = (
  'MOC_ROTATIONAL_SOURCE_STRIP_AUDIT_OPERATOR_ID',
  'MocRotationalSourceStripAudit',
  'MocRotationalSourceStripAuditStatus',
  'measure_moc_rotational_source_strip',
)

MOC_ROTATIONAL_SOURCE_STRIP_AUDIT_OPERATOR_ID = (
  'op.moc.rotational-source-strip-independent-reconstruction'
)


class MocRotationalSourceStripAuditStatus(str, Enum):
  """Outcome of independently replaying the retained source interpolation."""

  RECONSTRUCTION_VERIFIED = 'source-interpolation-and-open-strip-reconstructed'
  INVALID_INPUT = 'invalid_input'
  SOURCE_LINEAGE_FAILURE = 'source-interpolation-lineage-failure'
  FIELD_RECONSTRUCTION_FAILURE = 'open-strip-reconstruction-failure'
####


@dataclass(frozen=True, slots=True)
class MocRotationalSourceStripAudit:
  """Independent source and local-field audit; never a closure admission."""

  status: MocRotationalSourceStripAuditStatus
  source_strip: MocRotationalSourceStripResult | None
  reconstructed_node_count: int
  reconstructed_cell_count: int
  maximum_state_difference: float | None
  message: str = ''

  @property
  def audit_passed(self) -> bool:
    return self.status is MocRotationalSourceStripAuditStatus.RECONSTRUCTION_VERIFIED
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
      'operator_id': MOC_ROTATIONAL_SOURCE_STRIP_AUDIT_OPERATOR_ID,
      'status': self.status.value,
      'audit_passed': self.audit_passed,
      'reconstructed_node_count': self.reconstructed_node_count,
      'reconstructed_cell_count': self.reconstructed_cell_count,
      'maximum_state_difference': self.maximum_state_difference,
      'physical_closure_verified': self.physical_closure_verified,
      'chain_promotion_blocked': self.chain_promotion_blocked,
      'production_claim_allowed': self.production_claim_allowed,
      'message': self.message,
    }
  ####
####


def _audit_failure(
  status: MocRotationalSourceStripAuditStatus,
  source_strip: MocRotationalSourceStripResult | None,
  message: str,
  *,
  maximum_state_difference: float | None = None,
) -> MocRotationalSourceStripAudit:
  return MocRotationalSourceStripAudit(
    status=status,
    source_strip=source_strip,
    reconstructed_node_count=0,
    reconstructed_cell_count=0,
    maximum_state_difference=maximum_state_difference,
    message=message,
  )
####


def measure_moc_rotational_source_strip(
  source_strip: MocRotationalSourceStripResult,
  *,
  absolute_tolerance: float = 1.0e-10,
  position_tolerance_m: float | None = None,
) -> MocRotationalSourceStripAudit:
  """Reconstruct companion states and the open strip from source samples.

  The audit does not call the source-strip interpolation helper. It locates
  source brackets by a direct ordered scan, recomputes linear angle/ordinate
  and log-total-pressure interpolation, inverts the Prandtl-Meyer angle, and
  invokes the lower-level strip assembler on those independently reconstructed
  states. It verifies lineage and local assembly only; global physical closure
  remains false.
  """

  if not isinstance(source_strip, MocRotationalSourceStripResult):
    return _audit_failure(
      MocRotationalSourceStripAuditStatus.INVALID_INPUT,
      None,
      'source_strip must be a MocRotationalSourceStripResult',
    )
  ####
  for name, value in (('absolute_tolerance', absolute_tolerance),):
    if isinstance(value, bool) or not isfinite(float(value)) or float(value) <= 0.0:
      raise ValueError(f'{name} must be finite and positive')
    ####
  ####
  if position_tolerance_m is not None and (
    isinstance(position_tolerance_m, bool)
    or not isfinite(float(position_tolerance_m))
    or float(position_tolerance_m) <= 0.0
  ):
    raise ValueError('position_tolerance_m must be finite and positive when supplied')
  ####
  tolerance = float(absolute_tolerance)
  position_tolerance = (
    source_strip.configuration.position_tolerance_m
    if position_tolerance_m is None
    else float(position_tolerance_m)
  )
  if (
    not source_strip.converged_open
    or source_strip.field is None
    or source_strip.shock_front_result is None
    or source_strip.ambient_march is None
    or source_strip.reference_total_pressure_Pa is None
    or len(source_strip.interpolation_lineage) == 0
  ):
    return _audit_failure(
      MocRotationalSourceStripAuditStatus.INVALID_INPUT,
      source_strip,
      'audit requires a converged source-bound open strip with retained lineage',
    )
  ####

  source_samples = source_strip.ambient_march.boundary_samples
  shock_states = source_strip.shock_front_result.states
  expected_count = len(shock_states) - 1
  if (
    len(source_strip.interpolation_lineage) != expected_count
    or len(source_strip.companion_front) != expected_count
    or len(source_samples) < 2
  ):
    return _audit_failure(
      MocRotationalSourceStripAuditStatus.SOURCE_LINEAGE_FAILURE,
      source_strip,
      'retained shock, ambient, companion, and interpolation counts disagree',
    )
  ####

  source_x = tuple(float(sample.point_m[0]) for sample in source_samples)
  if any(second <= first for first, second in zip(source_x, source_x[1:])):
    return _audit_failure(
      MocRotationalSourceStripAuditStatus.SOURCE_LINEAGE_FAILURE,
      source_strip,
      'ambient source coordinates are not strictly downstream',
    )
  ####

  reference_pressure = source_strip.reference_total_pressure_Pa
  gamma = shock_states[0].gamma
  reconstructed: list[MocRotationalCharacteristicState] = []
  for offset, (record, supplied_state, shock_state) in enumerate(
    zip(
      source_strip.interpolation_lineage,
      source_strip.companion_front,
      shock_states[1:],
      strict=True,
    ),
    start=1,
  ):
    target_x = shock_state.x_m
    if target_x < source_x[0] - position_tolerance or target_x > source_x[-1] + position_tolerance:
      return _audit_failure(
        MocRotationalSourceStripAuditStatus.SOURCE_LINEAGE_FAILURE,
        source_strip,
        f'shock sample {offset} lies outside ambient-source coverage',
      )
    ####

    exact_index = next(
      (
        index
        for index, value in enumerate(source_x)
        if abs(value - target_x) <= position_tolerance
      ),
      None,
    )
    if exact_index is not None:
      lower = upper = exact_index
      fraction = 0.0
    else:
      bracket = next(
        (
          index
          for index, (first, second) in enumerate(zip(source_x, source_x[1:]))
          if first < target_x < second
        ),
        None,
      )
      if bracket is None:
        return _audit_failure(
          MocRotationalSourceStripAuditStatus.SOURCE_LINEAGE_FAILURE,
          source_strip,
          f'no ambient source bracket contains shock sample {offset}',
        )
      ####
      lower, upper = bracket, bracket + 1
      fraction = (target_x - source_x[lower]) / (source_x[upper] - source_x[lower])
    ####

    lower_sample = source_samples[lower]
    upper_sample = source_samples[upper]
    lower_nu = lower_sample.state.nu_rad
    upper_nu = upper_sample.state.nu_rad
    theta = lower_sample.state.theta_rad + fraction * (
      upper_sample.state.theta_rad - lower_sample.state.theta_rad
    )
    nu = lower_nu + fraction * (upper_nu - lower_nu)
    y_m = lower_sample.point_m[1] + fraction * (
      upper_sample.point_m[1] - lower_sample.point_m[1]
    )
    log_pressure = log(lower_sample.total_pressure_Pa) + fraction * (
      log(upper_sample.total_pressure_Pa) - log(lower_sample.total_pressure_Pa)
    )
    interpolated_pressure = exp(log_pressure)
    inverse = inverse_prandtl_meyer_angle_rad(nu, gamma)
    if not inverse.converged or inverse.value is None:
      return _audit_failure(
        MocRotationalSourceStripAuditStatus.SOURCE_LINEAGE_FAILURE,
        source_strip,
        f'Prandtl-Meyer inversion failed at shock sample {offset}: {inverse.message}',
      )
    ####
    state = MocRotationalCharacteristicState(
      x_m=target_x,
      y_m=y_m,
      theta_rad=theta,
      mach=inverse.value,
      entropy_over_R=-log(interpolated_pressure / reference_pressure),
      gamma=gamma,
    )
    expected_record = (
      record.shock_sample_index == offset
      and record.ambient_lower_sample_index == lower
      and record.ambient_upper_sample_index == upper
      and abs(record.interpolation_fraction - fraction) <= tolerance
      and abs(record.target_x_m - target_x) <= position_tolerance
      and abs(record.lower_source_x_m - source_x[lower]) <= position_tolerance
      and abs(record.upper_source_x_m - source_x[upper]) <= position_tolerance
      and abs(record.lower_total_pressure_Pa - lower_sample.total_pressure_Pa)
      <= tolerance * max(lower_sample.total_pressure_Pa, 1.0)
      and abs(record.upper_total_pressure_Pa - upper_sample.total_pressure_Pa)
      <= tolerance * max(upper_sample.total_pressure_Pa, 1.0)
    )
    state_difference = max(
      abs(first - second)
      for first, second in zip(
        (
          record.state.x_m,
          record.state.y_m,
          record.state.theta_rad,
          record.state.mach,
          record.state.entropy_over_R,
          supplied_state.x_m,
          supplied_state.y_m,
          supplied_state.theta_rad,
          supplied_state.mach,
          supplied_state.entropy_over_R,
        ),
        (
          state.x_m,
          state.y_m,
          state.theta_rad,
          state.mach,
          state.entropy_over_R,
          state.x_m,
          state.y_m,
          state.theta_rad,
          state.mach,
          state.entropy_over_R,
        ),
        strict=True,
      )
    )
    if not expected_record or state_difference > tolerance:
      return _audit_failure(
        MocRotationalSourceStripAuditStatus.SOURCE_LINEAGE_FAILURE,
        source_strip,
        f'interpolation record {offset} does not reconstruct from its ambient samples',
        maximum_state_difference=state_difference,
      )
    ####
    reconstructed.append(state)
  ####

  rebuilt_field = assemble_rotational_companion_characteristic_strip(
    shock_states[1:],
    reconstructed,
    position_tolerance_m=position_tolerance,
    compatibility_tolerance=source_strip.configuration.compatibility_tolerance,
    orientation_tolerance=source_strip.configuration.orientation_tolerance,
  )
  retained_field = source_strip.field
  if (
    rebuilt_field.status is not MocRotationalCharacteristicFieldStatus.CONVERGED_OPEN
    or retained_field.status is not rebuilt_field.status
    or len(retained_field.nodes) != len(rebuilt_field.nodes)
    or len(retained_field.cells) != len(rebuilt_field.cells)
    or retained_field.topology.connected != rebuilt_field.topology.connected
    or retained_field.topology.nonmanifold_edge_count
    != rebuilt_field.topology.nonmanifold_edge_count
  ):
    return _audit_failure(
      MocRotationalSourceStripAuditStatus.FIELD_RECONSTRUCTION_FAILURE,
      source_strip,
      'independently rebuilt open strip does not match the retained topology',
    )
  ####

  node_differences = [
    abs(first - second)
    for retained_node, rebuilt_node in zip(
      retained_field.nodes,
      rebuilt_field.nodes,
      strict=True,
    )
    for first, second in zip(
      (
        retained_node.state.x_m,
        retained_node.state.y_m,
        retained_node.state.theta_rad,
        retained_node.state.mach,
        retained_node.state.entropy_over_R,
      ),
      (
        rebuilt_node.state.x_m,
        rebuilt_node.state.y_m,
        rebuilt_node.state.theta_rad,
        rebuilt_node.state.mach,
        rebuilt_node.state.entropy_over_R,
      ),
      strict=True,
    )
  ]
  maximum_difference = max(node_differences, default=0.0)
  if maximum_difference > tolerance or retained_field.cells != rebuilt_field.cells:
    return _audit_failure(
      MocRotationalSourceStripAuditStatus.FIELD_RECONSTRUCTION_FAILURE,
      source_strip,
      'independently rebuilt node states or cell geometry differ from the retained field',
      maximum_state_difference=maximum_difference,
    )
  ####
  return MocRotationalSourceStripAudit(
    status=MocRotationalSourceStripAuditStatus.RECONSTRUCTION_VERIFIED,
    source_strip=source_strip,
    reconstructed_node_count=len(rebuilt_field.nodes),
    reconstructed_cell_count=len(rebuilt_field.cells),
    maximum_state_difference=maximum_difference,
    message='ambient interpolation lineage and open strip independently reconstructed',
  )
####
