from __future__ import annotations

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput
import pytest

from exhaust_plume.models.moc import (
  CharacteristicFamily,
  CharacteristicState,
  MocNozzleLipReflectedBoundaryStatus,
  MocNozzleLipExpansionFanStatus,
  MocNozzleLipExpansionStatus,
  MocSourceStripContinuationStatus,
  assemble_reflected_characteristic_zone,
  build_caustic_shock_seed,
  extend_source_characteristic_strip_centerline_reflection,
  march_nozzle_lip_fan_to_reflected_boundary,
  sample_moc_nozzle_lip_expansion_fan,
  solve_moc_nozzle_lip_expansion,
  solve_reflected_free_boundary,
  solve_underexpanded_expansion_fan,
)
from exhaust_plume.models.moc.chain import MocChainBoundarySample
from exhaust_plume.models.moc.compression import solve_attached_compression_to_pressure
from exhaust_plume.models.moc.coupled import (
  solve_marched_attached_shock_with_ambient_attachment_closure,
)
from exhaust_plume.models.moc.free_boundary import MocFreeBoundaryShockStatus
from exhaust_plume.models.nozzle.exit_state import (
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.validation import (
  MocReflectedBoundaryCharacteristicCrossingStatus,
  audit_reflected_boundary_characteristic_crossings,
)
from exhaust_plume.util.aero.shock_validity import ShockBranch


def _exit_static_pressure(total_pressure: float, state: CharacteristicState) -> float:
  factor = 1.0 + 0.5 * (state.gamma - 1.0) * state.mach**2
  return total_pressure / factor ** (state.gamma / (state.gamma - 1.0))
####


def test_underexpanded_nozzle_lip_turn_comes_from_ambient_pressure_and_simple_wave():
  exit_state = CharacteristicState(
    x_m=0.25,
    y_m=0.05,
    theta_rad=0.04,
    mach=1.8,
    gamma=1.4,
  )
  total_pressure = 600_000.0
  exit_pressure = _exit_static_pressure(total_pressure, exit_state)

  result = solve_moc_nozzle_lip_expansion(
    exit_state,
    total_pressure,
    ambient_pressure_Pa=0.2 * exit_pressure,
  )

  assert result.status is MocNozzleLipExpansionStatus.CONVERGED
  assert result.boundary_state is not None
  assert result.boundary_state.mach > exit_state.mach
  assert result.boundary_state.x_m == exit_state.x_m
  assert result.boundary_state.y_m == exit_state.y_m
  assert result.initial_turning_angle_rad is not None
  assert result.boundary_state.theta_rad == pytest.approx(
    exit_state.theta_rad + result.initial_turning_angle_rad
  )
  assert result.boundary_state.k_plus == pytest.approx(exit_state.k_plus, abs=1.0e-12)
  assert result.boundary_static_pressure_Pa == pytest.approx(0.2 * exit_pressure)
  assert result.relative_pressure_residual is not None
  assert result.relative_pressure_residual <= 1.0e-14
  assert not result.physical_closure_verified
  assert not result.production_claim_allowed
####


def test_pressure_matched_nozzle_lip_has_zero_expansion_turn():
  exit_state = CharacteristicState(
    x_m=0.0,
    y_m=0.1,
    theta_rad=0.0,
    mach=2.0,
    gamma=1.3,
  )
  total_pressure = 250_000.0
  ambient_pressure = _exit_static_pressure(total_pressure, exit_state)

  result = solve_moc_nozzle_lip_expansion(
    exit_state,
    total_pressure,
    ambient_pressure,
  )

  assert result.converged
  assert result.boundary_state == exit_state
  assert result.initial_turning_angle_rad == 0.0
####


def test_overexpanded_nozzle_lip_is_rejected_without_a_boundary_state():
  exit_state = CharacteristicState(
    x_m=0.0,
    y_m=0.1,
    theta_rad=0.0,
    mach=2.0,
  )
  total_pressure = 250_000.0

  result = solve_moc_nozzle_lip_expansion(
    exit_state,
    total_pressure,
    1.1 * _exit_static_pressure(total_pressure, exit_state),
  )

  assert result.status is MocNozzleLipExpansionStatus.NOT_UNDEREXPANDED
  assert result.boundary_state is None
  assert not result.production_claim_allowed
####


@pytest.mark.parametrize(
  ('total_pressure', 'ambient_pressure'),
  ((0.0, 10_000.0), (100_000.0, 0.0), (float('nan'), 10_000.0)),
)
def test_nozzle_lip_expansion_rejects_invalid_pressure_inputs(
  total_pressure: float,
  ambient_pressure: float,
) -> None:
  exit_state = CharacteristicState(0.0, 0.1, 0.0, 2.0)

  result = solve_moc_nozzle_lip_expansion(
    exit_state,
    total_pressure,
    ambient_pressure,
  )

  assert result.status is MocNozzleLipExpansionStatus.INVALID_INPUT
  assert result.boundary_state is None
####


def test_nozzle_lip_expansion_fan_retains_simple_wave_source_and_pressure_lineage():
  exit_state = CharacteristicState(
    x_m=0.25,
    y_m=0.05,
    theta_rad=0.04,
    mach=1.8,
    gamma=1.4,
  )
  total_pressure = 600_000.0
  exit_pressure = _exit_static_pressure(total_pressure, exit_state)
  lip = solve_moc_nozzle_lip_expansion(
    exit_state,
    total_pressure,
    ambient_pressure_Pa=0.2 * exit_pressure,
  )

  fan = sample_moc_nozzle_lip_expansion_fan(lip, sample_count=9)

  assert fan.status is MocNozzleLipExpansionFanStatus.CONVERGED
  assert fan.converged
  assert len(fan.samples) == 9
  assert fan.samples[0].state == exit_state
  assert fan.samples[-1].state == lip.boundary_state
  assert fan.samples[0].expansion_fraction == 0.0
  assert fan.samples[-1].expansion_fraction == 1.0
  assert fan.maximum_k_plus_residual_rad is not None
  assert fan.maximum_k_plus_residual_rad <= 1.0e-10
  assert fan.maximum_pressure_residual is not None
  assert fan.maximum_pressure_residual <= 1.0e-10
  assert all(sample.total_pressure_Pa == total_pressure for sample in fan.samples)
  assert all(sample.state.x_m == exit_state.x_m for sample in fan.samples)
  assert all(sample.state.y_m == exit_state.y_m for sample in fan.samples)
  assert all(
    sample.state.k_plus == pytest.approx(exit_state.k_plus, abs=1.0e-10)
    for sample in fan.samples
  )
  assert all(
    sample.characteristic_family is CharacteristicFamily.PLUS
    and sample.characteristic_direction
    == sample.state.direction(CharacteristicFamily.PLUS)
    for sample in fan.samples
  )
  assert all(
    first.static_pressure_Pa > second.static_pressure_Pa
    for first, second in zip(fan.samples, fan.samples[1:])
  )
  assert fan.samples[-1].static_pressure_Pa == pytest.approx(0.2 * exit_pressure)
  assert fan.physical_closure_verified is False
  assert fan.production_claim_allowed is False
####


def test_nozzle_lip_expansion_fan_rejects_missing_expansion_and_invalid_count():
  exit_state = CharacteristicState(0.0, 0.1, 0.0, 2.0)
  total_pressure = 250_000.0
  matched_lip = solve_moc_nozzle_lip_expansion(
    exit_state,
    total_pressure,
    _exit_static_pressure(total_pressure, exit_state),
  )
  no_fan = sample_moc_nozzle_lip_expansion_fan(matched_lip)
  invalid_count = sample_moc_nozzle_lip_expansion_fan(
    matched_lip,
    sample_count=True,
  )

  assert no_fan.status is MocNozzleLipExpansionFanStatus.NO_EXPANSION
  assert no_fan.samples == ()
  assert invalid_count.status is MocNozzleLipExpansionFanStatus.INVALID_INPUT
  assert invalid_count.samples == ()
####


def test_source_bound_lip_fan_marches_to_audited_open_reflected_boundary():
  gas = CaloricallyPerfectGas.dry_air()
  nozzle_exit = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=2.0,
      total_pressure_Pa=2.0e6,
      total_temperature_K=900.0,
      exit_radius_m=0.05,
    ),
    gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=101325.0, temperature_K=300.0),
    gas,
  )
  exit_state = CharacteristicState(
    x_m=0.0,
    y_m=nozzle_exit.radius_m,
    theta_rad=nozzle_exit.flow_angle_rad,
    mach=nozzle_exit.mach,
    gamma=nozzle_exit.gas.gamma,
  )
  lip = solve_moc_nozzle_lip_expansion(
    exit_state,
    nozzle_exit.total_pressure_Pa,
    ambient.pressure_Pa,
  )
  source_fan = sample_moc_nozzle_lip_expansion_fan(lip, sample_count=17)

  result = march_nozzle_lip_fan_to_reflected_boundary(source_fan)

  reference_fan = solve_underexpanded_expansion_fan(
    nozzle_exit,
    ambient,
    characteristic_count=16,
  )
  reference = solve_reflected_free_boundary(reference_fan, nozzle_exit, ambient)
  assert result.status is MocNozzleLipReflectedBoundaryStatus.CONVERGED_OPEN
  assert result.converged
  assert result.source_fan is source_fan
  assert result.reflected_boundary is not None
  assert result.ambient_boundary_audit is not None
  assert result.reflected_boundary.seed_boundary_state is lip.boundary_state
  assert len(result.reflected_boundary.boundary_points_m) == 17
  assert len(result.reflected_boundary.boundary_points_m) == len(reference.boundary_points_m)
  for actual, expected in zip(
    result.reflected_boundary.boundary_points_m,
    reference.boundary_points_m,
    strict=True,
  ):
    assert actual == pytest.approx(expected, abs=2.0e-12)
  ####
  assert result.ambient_boundary_audit.maximum_absolute_pressure_residual is not None
  assert result.ambient_boundary_audit.maximum_absolute_pressure_residual <= 1.0e-10
  assert result.ambient_boundary_audit.maximum_absolute_tangent_residual is not None
  assert result.ambient_boundary_audit.maximum_absolute_tangent_residual <= 1.0e-8
  zone = assemble_reflected_characteristic_zone(source_fan, result)
  assert zone.converged, zone.message
  assert zone.characteristic_count == 16
  assert zone.node_count == 153
  assert zone.cell_count == 152
  assert zone.total_pressure_Pa == nozzle_exit.total_pressure_Pa
  crossing_audit = audit_reflected_boundary_characteristic_crossings(zone)
  assert (
    crossing_audit.status
    is MocReflectedBoundaryCharacteristicCrossingStatus.NO_INTERSECTIONS_WITHIN_ZONE
  )
  assert crossing_audit.characteristic_trace_count == 17
  assert crossing_audit.tested_adjacent_trace_pair_count == 16
  assert crossing_audit.intersections == ()
  assert crossing_audit.maximum_absolute_k_plus_residual_rad is not None
  assert crossing_audit.maximum_absolute_k_plus_residual_rad <= 1.0e-10
  assert crossing_audit.maximum_absolute_k_minus_residual_rad is not None
  assert crossing_audit.maximum_absolute_k_minus_residual_rad <= 1.0e-10
  report = result.as_report()
  assert report['status'] == MocNozzleLipReflectedBoundaryStatus.CONVERGED_OPEN.value
  assert report['boundary_point_count'] == 17
  assert len(report['boundary_states']) == 17
  assert result.physical_closure_verified is False
  assert result.shock_fitted is False
  assert result.production_claim_allowed is False
####


def test_source_owned_trace_and_pressure_polar_expose_downstream_support_gap():
  gas = CaloricallyPerfectGas.dry_air()
  nozzle_exit = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=2.0,
      total_pressure_Pa=2.0e6,
      total_temperature_K=900.0,
      exit_radius_m=0.05,
    ),
    gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=101325.0, temperature_K=300.0),
    gas,
  )
  exit_state = CharacteristicState(
    x_m=0.0,
    y_m=nozzle_exit.radius_m,
    theta_rad=nozzle_exit.flow_angle_rad,
    mach=nozzle_exit.mach,
    gamma=nozzle_exit.gas.gamma,
  )
  lip = solve_moc_nozzle_lip_expansion(
    exit_state,
    nozzle_exit.total_pressure_Pa,
    ambient.pressure_Pa,
  )
  fan = sample_moc_nozzle_lip_expansion_fan(lip, sample_count=17)
  reflected = march_nozzle_lip_fan_to_reflected_boundary(fan)
  zone = assemble_reflected_characteristic_zone(fan, reflected)
  assert zone.converged

  trace_nodes = tuple(
    next(
      node
      for node in zone.nodes
      if node.centerline_index == index and node.boundary_index == 0
    )
    for index in range(17)
  )
  trace = tuple(
    MocChainBoundarySample(
      node.state,
      node.total_pressure_Pa or nozzle_exit.total_pressure_Pa,
    )
    for node in trace_nodes
  )
  assert trace[0].point_m == pytest.approx(
    reflected.reflected_boundary.boundary_points_m[0]
  )
  assert all(
    second.state.x_m > first.state.x_m
    and second.state.y_m < first.state.y_m
    for first, second in zip(trace, trace[1:])
  )
  source_pressures = tuple(
    zone.static_pressure_at(sample.point_m) for sample in trace
  )
  assert all(pressure is not None for pressure in source_pressures)
  assert source_pressures[0] == pytest.approx(ambient.pressure_Pa, abs=1.0e-6)
  assert all(
    second < first
    for first, second in zip(source_pressures, source_pressures[1:])
  )

  pressure_matched_downstream_angles = [trace[0].state.theta_rad]
  for sample, pressure in zip(trace[1:], source_pressures[1:], strict=True):
    assert pressure is not None
    compression = solve_attached_compression_to_pressure(
      upstream_mach=sample.state.mach,
      gamma=sample.state.gamma,
      upstream_pressure_Pa=pressure,
      target_pressure_Pa=ambient.pressure_Pa,
      branch=ShockBranch.WEAK,
    )
    assert compression.converged
    assert compression.theta_rad is not None
    pressure_matched_downstream_angles.append(
      sample.state.theta_rad - compression.theta_rad
    )
  ####
  assert pressure_matched_downstream_angles[7] > 0.0
  assert pressure_matched_downstream_angles[8] <= 0.0
  assert trace_nodes[8].state.y_m > 0.1

  def pressure_matched_angle(
    index: int,
    point_m: tuple[float, float],
  ) -> float:
    state = zone.state_at(point_m, position_tolerance_m=1.0e-8)
    pressure = zone.static_pressure_at(point_m, position_tolerance_m=1.0e-8)
    if state is None or pressure is None:
      raise ValueError('pressure-matched angle requires supported source state')
    ####
    if abs(pressure - ambient.pressure_Pa) <= 1.0e-6:
      return state.theta_rad
    ####
    compression = solve_attached_compression_to_pressure(
      upstream_mach=state.mach,
      gamma=state.gamma,
      upstream_pressure_Pa=pressure,
      target_pressure_Pa=ambient.pressure_Pa,
      branch=ShockBranch.WEAK,
    )
    if not compression.converged or compression.theta_rad is None:
      raise ValueError('ambient pressure is outside the local attached-shock branch')
    ####
    return state.theta_rad - compression.theta_rad
  ####

  attachment = solve_marched_attached_shock_with_ambient_attachment_closure(
    lambda point: zone.state_at(point, position_tolerance_m=1.0e-8),
    lambda point: zone.static_pressure_at(point, position_tolerance_m=1.0e-8),
    trace[0].point_m,
    ambient.pressure_Pa,
    trace[0].state.theta_rad - 0.05,
    trace[0].state.theta_rad + 0.05,
    target_centerline_y_m=0.0,
    sample_count=17,
    branch=ShockBranch.WEAK,
    allow_zero_strength_attachment=True,
    zero_strength_start_trace=trace,
    allow_zero_strength_endpoints=True,
    allow_negative_turn=True,
    downstream_flow_angle_at=pressure_matched_angle,
  )
  assert attachment.shock is not None
  assert attachment.shock.status is MocFreeBoundaryShockStatus.UPSTREAM_FIELD_FAILURE
  assert attachment.shock.failed_sample_index == 8
  assert attachment.shock.failed_point_m is not None
  assert attachment.shock.failed_point_m[1] < trace[-1].state.y_m
  assert attachment.shock.field is None
  assert not attachment.shock.physical_closure_verified
####


def test_lip_reflected_boundary_fails_closed_without_a_converged_fan():
  exit_state = CharacteristicState(0.0, 0.1, 0.0, 2.0)
  total_pressure = 250_000.0
  matched_lip = solve_moc_nozzle_lip_expansion(
    exit_state,
    total_pressure,
    _exit_static_pressure(total_pressure, exit_state),
  )
  no_fan = sample_moc_nozzle_lip_expansion_fan(matched_lip)

  result = march_nozzle_lip_fan_to_reflected_boundary(no_fan)

  assert result.status is MocNozzleLipReflectedBoundaryStatus.FAN_REQUIRED
  assert result.reflected_boundary is None
  assert result.ambient_boundary_audit is None
  assert result.physical_closure_verified is False
  assert result.production_claim_allowed is False
####


def test_first_centerline_reflection_seed_tends_to_zero_under_source_refinement():
  gas = CaloricallyPerfectGas.dry_air()
  nozzle_exit = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=2.0,
      total_pressure_Pa=2.0e6,
      total_temperature_K=900.0,
      exit_radius_m=0.05,
    ),
    gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=101325.0, temperature_K=300.0),
    gas,
  )
  source = CharacteristicState(
    x_m=0.0,
    y_m=nozzle_exit.radius_m,
    theta_rad=nozzle_exit.flow_angle_rad,
    mach=nozzle_exit.mach,
    gamma=nozzle_exit.gas.gamma,
  )
  angle_jumps: list[float] = []
  pressure_jumps: list[float] = []

  for sample_count in (9, 17, 33, 65):
    lip = solve_moc_nozzle_lip_expansion(
      source,
      nozzle_exit.total_pressure_Pa,
      ambient.pressure_Pa,
    )
    fan = sample_moc_nozzle_lip_expansion_fan(lip, sample_count=sample_count)
    boundary = march_nozzle_lip_fan_to_reflected_boundary(fan)
    assert boundary.converged
    assert boundary.reflected_boundary is not None
    continuation = extend_source_characteristic_strip_centerline_reflection(
      boundary.reflected_boundary.centerline_states,
      boundary.reflected_boundary.boundary_states,
      nozzle_exit.total_pressure_Pa,
      ambient.pressure_Pa,
      additional_sample_count=1,
    )

    assert continuation.status is MocSourceStripContinuationStatus.STRIP_FAILURE
    assert continuation.frontier is not None
    assert continuation.frontier.has_disjoint_ranges
    assert continuation.remesh is not None
    assert continuation.remesh.caustic_event is not None
    seed = build_caustic_shock_seed(
      continuation.remesh.caustic_event,
      nozzle_exit.total_pressure_Pa,
    )
    assert seed.converged
    assert seed.flow_angle_jump_rad is not None
    assert seed.static_pressure_jump_Pa is not None
    assert seed.shock_state_solved is False
    assert seed.physical_closure_verified is False
    assert seed.chain_promotion_blocked is True
    angle_jumps.append(seed.flow_angle_jump_rad)
    pressure_jumps.append(seed.static_pressure_jump_Pa)
  ####

  assert all(
    second < first
    for first, second in zip(angle_jumps, angle_jumps[1:])
  )
  assert all(
    second < first
    for first, second in zip(pressure_jumps, pressure_jumps[1:])
  )
  assert angle_jumps[-1] / angle_jumps[-2] == pytest.approx(0.5, rel=0.01)
  assert pressure_jumps[-1] / pressure_jumps[-2] == pytest.approx(0.5, rel=0.02)
####
