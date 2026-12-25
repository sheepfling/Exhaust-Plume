from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from math import pow
from pathlib import Path
import os
from types import SimpleNamespace

import numpy as np
import pytest

from exhaust_plume import (
  AmbientInput,
  CaloricallyPerfectGas,
  NozzleExitInput,
  Pose,
  ShockCellSolveConfig,
  VisualSampling,
  VisualSectionedTubeRequest,
  derive_ambient_state,
  derive_uniform_nozzle_exit,
  solve_shock_cells,
)
from exhaust_plume.api.v1 import GeometryClaim, SnapshotMetadata
from exhaust_plume.contracts.termination import TerminationReason, TerminationReport
from exhaust_plume.models.integral import IntegralStraightResult, IntegralStraightState
from exhaust_plume.models.moc.primitives import CharacteristicState
from exhaust_plume.models.plume.curved_plume_closures import CurvedPlumeResult, CurvedPlumeTermination
from exhaust_plume.models.plume.curved_plume_state import CurvedPlumeStation
from exhaust_plume.models.shock_train import (
  GeometryFidelity,
  ShockCellMetrics,
  ShockTrainCell,
  ShockTrainResult,
  ShockTrainStatus,
)
from exhaust_plume.products import (
  MODEL_VISUALIZATION_LANES,
  ModelVisualizationLane,
  ModelVisualizationClaims,
  ModelVisualChannel,
  ModelVisualPath,
  evaluate_standardized_model_visualization,
  standardize_all_model_visualizations,
  standardize_model_visualization,
  render_model_visualization_gallery_set,
)


def _basic_result():
  gas = CaloricallyPerfectGas.dry_air()
  mach = 3.0
  ambient_pressure = 100_000.0
  total_pressure = ambient_pressure * 1.1 * pow(
    1.0 + (gas.gamma - 1.0) * mach**2 / 2.0,
    gas.gamma / (gas.gamma - 1.0),
  )
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=mach,
      total_pressure_Pa=total_pressure,
      total_temperature_K=800.0,
      exit_radius_m=1.0,
    ),
    gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=ambient_pressure, temperature_K=300.0),
    gas,
  )
  return solve_shock_cells(ShockCellSolveConfig(
    exit=exit_state,
    ambient=ambient,
    max_cells=1,
    expansion_characteristics=2,
    compression_characteristics=1,
  ))
####


def test_model_visual_channel_retains_optional_declared_uncertainty() -> None:
  channel = ModelVisualChannel(
    channel_id='mach',
    semantic='source Mach samples',
    unit='1',
    values=(3.0, 2.5, 2.0),
    uncertainties=(0.1, None, 0.2),
  )

  assert channel.uncertainties == (0.1, None, 0.2)
  assert channel.model_dump()['uncertainties'] == [0.1, None, 0.2]

  with pytest.raises(ValueError, match='must match the sample count'):
    ModelVisualChannel(
      channel_id='mach',
      semantic='source Mach samples',
      unit='1',
      values=(3.0, 2.5, 2.0),
      uncertainties=(0.1, 0.2),
    )
  ####

  with pytest.raises(ValueError, match='must be nonnegative'):
    ModelVisualChannel(
      channel_id='mach',
      semantic='source Mach samples',
      unit='1',
      values=(3.0, 2.5, 2.0),
      uncertainties=(0.1, -0.1, 0.2),
    )
  ####

  with pytest.raises(ValueError, match='must not be a boolean'):
    ModelVisualChannel(
      channel_id='mach',
      semantic='source Mach samples',
      unit='1',
      values=(True, 2.5),
    )
  ####

  with pytest.raises(ValueError, match='must not be a boolean'):
    ModelVisualPath(
      path_id='axis',
      semantic='source axis',
      points_m=((True, 0.0, 0.0), (1.0, 0.0, 0.0)),
    )
  ####
####


def _reduced_result() -> ShockTrainResult:
  metrics = tuple(
    ShockCellMetrics(
      cell_index=index,
      start_x_m=float(index - 1) * 2.0,
      end_x_m=float(index) * 2.0,
      length_m=2.0,
      effective_core_diameter_m=2.0 - 0.2 * index,
      core_mach=2.5 - 0.1 * index,
      mean_pressure_Pa=100_000.0 - 5_000.0 * index,
      maximum_pressure_Pa=110_000.0 - 5_000.0 * index,
      minimum_pressure_Pa=90_000.0 - 5_000.0 * index,
      pressure_oscillation_ratio=0.5 / index,
      mean_pressure_residual=0.01,
      inlet_total_pressure_Pa=100_000.0,
      outlet_total_pressure_Pa=99_000.0,
      geometry_fidelity=(
        GeometryFidelity.RESOLVED_FIRST_CELL
        if index == 1 else GeometryFidelity.SCALED_REDUCED_ORDER
      ),
    )
    for index in (1, 2)
  )
  return ShockTrainResult(
    cells=tuple(ShockTrainCell(metrics=metric) for metric in metrics),
    shock_train_end_x_m=4.0,
    supersonic_core_end_x_m=4.0,
    thermal_plume_end_x_m=4.0,
    termination=TerminationReport(
      reason=TerminationReason.SPATIAL_DOMAIN_LIMIT,
      is_physical=False,
      message='test display limit',
    ),
    status=ShockTrainStatus.TRUNCATED,
    was_domain_truncated=True,
    calibration_id='test-calibration-v1',
  )
####


def _straight_result() -> IntegralStraightResult:
  states = tuple(
    IntegralStraightState(
      x_m=float(index),
      mass_flow_rate_kg_s=1.0 + index,
      momentum_flux_N=100.0 + index,
      total_enthalpy_flux_W=1_000.0 + index,
      velocity_mps=100.0 - index,
      temperature_K=300.0 + index,
      pressure_Pa=100_000.0,
      density_kgpm3=1.0,
      radius_m=0.5 + 0.1 * index,
      species_mass_fractions=(),
    )
    for index in range(3)
  )
  return IntegralStraightResult(
    states=states,
    termination_reason=TerminationReason.SPATIAL_DOMAIN_LIMIT,
    termination_x_m=2.0,
    termination_is_physical=False,
    conservation_residuals={'momentum_relative': 0.0, 'total_enthalpy_relative': 0.0},
  )
####


def _curved_result() -> CurvedPlumeResult:
  stations = tuple(
    CurvedPlumeStation(
      arc_length_m=float(index),
      position_m=np.asarray((float(index), 0.1 * index * index, 0.0)),
      mass_flow_kgps=10.0,
      momentum_flux_N=np.asarray((1_000.0, 0.0, 0.0)),
      momentum_derivative_Npm=np.asarray((0.0, 0.0, 0.0)),
      velocity_mps=np.asarray((100.0, 5.0, 0.0)),
      total_energy_flow_W=1.0e6,
      exhaust_mass_flow_kgps=1.0,
      exhaust_mass_fraction=0.5,
      temperature_K=1_000.0 - index,
      pressure_Pa=100_000.0,
      density_kgpm3=1.0,
      specific_heat_JpkgK=1_000.0,
      gas_constant_JpkgK=287.0,
      area_m2=1.0,
      radius_m=0.5 + 0.1 * index,
      ambient_velocity_mps=np.asarray((0.0, 0.0, 0.0)),
      ambient_temperature_K=300.0,
      ambient_density_kgpm3=1.0,
      relative_velocity_mps=np.asarray((100.0, 5.0, 0.0)),
      entrainment_kgpspm=0.1,
      curvature_per_m=0.01,
      slenderness_ratio=0.1,
    )
    for index in range(3)
  )
  return CurvedPlumeResult(
    stations=stations,
    termination=CurvedPlumeTermination.DOMAIN_LIMIT,
    solver_message='test display limit',
    function_evaluations=3,
  )
####


@dataclass(frozen=True)
class _MocCell:
  vertices_xr_m: tuple[tuple[float, float], ...]
####


class _MocField:
  cells = (
    _MocCell(((0.5, 0.0), (1.0, 0.4), (1.5, 0.0))),
    _MocCell(((1.0, 0.0), (1.5, 0.0), (2.0, 0.2))),
  )
  nodes = ()
  shock_boundary_points_m = ((0.5, 0.4), (1.0, 0.3), (1.5, 0.0))
  ambient_boundary_points_m = ((1.5, 0.0), (1.75, 0.15), (2.0, 0.0))
  centerline_boundary_points_m = ((0.5, 0.0), (1.0, 0.0), (1.5, 0.0), (2.0, 0.0))
  centerline_boundary_states = tuple(
    CharacteristicState(x_m=x, y_m=0.0, theta_rad=0.0, mach=2.0, gamma=1.4)
    for x in (0.5, 1.0, 1.5, 2.0)
  )
  centerline_boundary_total_pressure_Pa = (200_000.0, 190_000.0, 180_000.0, 170_000.0)
  physical_closure_verified = True
  state_sampling_available = True

  def state_at(self, point: tuple[float, float]) -> CharacteristicState:
    return CharacteristicState(x_m=point[0], y_m=point[1], theta_rad=0.0, mach=2.0, gamma=1.4)
  ####

  def total_pressure_at(self, _point: tuple[float, float]) -> float:
    return 180_000.0
  ####
####


class _MocResult:
  status = 'converged-global-physical-closure'
  field = _MocField()
  physical_closure_verified = True
  state_sampling_available = True
  production_claim_allowed = False
  production_promotion_gates = {
    'physical_closure_verified': True,
    'canonical_free_boundary_verified': False,
    'refinement_verified': False,
  }
####


@dataclass(frozen=True)
class _MocResearchField:
  """Synthetic display fixture with no claim of physical field closure."""

  cells: tuple[_MocCell, ...] = _MocField.cells
  nodes: tuple[()] = ()
  shock_boundary_points_m: tuple[tuple[float, float], ...] = _MocField.shock_boundary_points_m
  ambient_boundary_points_m: tuple[tuple[float, float], ...] = _MocField.ambient_boundary_points_m
  centerline_boundary_points_m: tuple[tuple[float, float], ...] = _MocField.centerline_boundary_points_m
  centerline_boundary_states: tuple[CharacteristicState, ...] = _MocField.centerline_boundary_states
  centerline_boundary_total_pressure_Pa: tuple[float, ...] = _MocField.centerline_boundary_total_pressure_Pa
  physical_closure_verified: bool = False
  physical_closure_status: str = 'synthetic-test-only-open-field'
  state_sampling_available: bool = True

  def state_at(self, point: tuple[float, float]) -> CharacteristicState:
    return CharacteristicState(
      x_m=point[0], y_m=point[1], theta_rad=0.0, mach=2.0, gamma=1.4
    )
  ####

  def total_pressure_at(self, _point: tuple[float, float]) -> float:
    return 180_000.0
  ####
####


@dataclass(frozen=True)
class _MocResearchResult:
  status: str = 'synthetic-test-only-open-field'
  field: _MocResearchField = _MocResearchField()
  physical_closure_verified: bool = False
  state_sampling_available: bool = True
  production_claim_allowed: bool = False
####


class _AttachmentField(_MocField):
  nodes = tuple(
    SimpleNamespace(
      state=CharacteristicState(
        x_m=x_value,
        y_m=0.0,
        theta_rad=0.0,
        mach=2.0,
        gamma=1.4,
      ),
      total_pressure_Pa=200_000.0 - 10_000.0 * index,
    )
    for index, x_value in enumerate((0.5, 1.0, 1.5))
  )
  continuation_boundary = ()
  physical_closure_verified = False
  production_claim_allowed = False
####


_AttachmentField.continuation_boundary = tuple(
  SimpleNamespace(state=node.state, total_pressure_Pa=node.total_pressure_Pa)
  for node in _AttachmentField.nodes
)


class _AttachmentResult:
  request = SimpleNamespace(upstream_field=_AttachmentField())
  status = 'converged-bounded-transonic-shock-field-attachment'
  selected_node_index = 1
  selected_point_m = (1.0, 0.0)
  attachment_verified = True
  physical_closure_verified = False
  production_claim_allowed = False
  geometry = SimpleNamespace(
    status='verified-normal-shock-geometry-binding',
    geometry_verified=True,
    shock_point_m=(1.0, 0.0),
    shock_normal_angle_rad=0.0,
    normal_alignment_residual_rad=0.0,
    mass_flux_residual=1.0e-12,
    momentum_flux_residual=2.0e-12,
    energy_flux_residual=3.0e-12,
    upstream_normal_velocity_m_s=500.0,
    downstream_normal_velocity_m_s=100.0,
  )
  geometry_audit = SimpleNamespace(
    field_match_verified=True,
    geometry_binding_verified=True,
  )
  mach_residual = 0.0
  flow_angle_residual_rad = 0.0
  gamma_residual = 0.0
  static_pressure_residual = 0.0
  total_pressure_residual = 0.0
####


def _coupled_euler_result() -> SimpleNamespace:
  control_section = SimpleNamespace(
    points_m=((0.0, 0.0), (0.0, 1.0)),
    samples=(SimpleNamespace(gamma=1.4), SimpleNamespace(gamma=1.4)),
  )
  request = SimpleNamespace(
    mixed_regime_request=SimpleNamespace(control_section=control_section),
    source_closure_fingerprint='coupled-closure-test-fingerprint',
  )
  vertices = (
    ((0.0, 0.0), (1.0, 0.0), (1.0, 0.55), (0.0, 0.5)),
    ((0.0, 0.5), (1.0, 0.55), (1.0, 1.1), (0.0, 1.0)),
    ((1.0, 0.0), (2.0, 0.0), (2.0, 0.6), (1.0, 0.55)),
    ((1.0, 0.55), (2.0, 0.6), (2.0, 1.2), (1.0, 1.1)),
  )
  return SimpleNamespace(
    status='coupled-euler-free-boundary-failure',
    request=request,
    x_stations_m=(0.0, 1.0, 2.0),
    free_boundary_points_m=((0.0, 1.0), (1.0, 1.1), (2.0, 1.2)),
    cell_vertices_by_cell_m=vertices,
    cell_centers_m=((0.5, 0.25), (0.5, 0.8), (1.5, 0.275), (1.5, 0.9)),
    mach_by_cell=(0.8, 0.9, 1.0, 1.1),
    static_pressure_by_cell_Pa=(200_000.0, 190_000.0, 180_000.0, 170_000.0),
    density_by_cell_kg_m3=(1.0, 0.95, 0.9, 0.85),
    temperature_by_cell_K=(700.0, 680.0, 660.0, 640.0),
    velocity_u_by_cell_m_s=(120.0, 130.0, 140.0, 150.0),
    velocity_v_by_cell_m_s=(1.0, 2.0, 3.0, 4.0),
    total_pressure_by_cell_Pa=(210_000.0, 200_000.0, 190_000.0, 180_000.0),
    entropy_proxy_by_cell=(100.0, 101.0, 102.0, 103.0),
    entropy_production_fraction_by_cell=(0.0, 0.01, 0.02, 0.03),
    physical_closure_verified=False,
    state_sampling_available=True,
    production_claim_allowed=False,
    coupled_euler_field_verified=True,
    free_boundary_condition_verified=False,
    entropy_transport_verified=True,
    conservative_euler_residuals_measured=True,
    conservative_euler_residuals_verified=True,
    chain_promotion_blocked=True,
    canonical_free_boundary_verified=False,
    canonical_euler_verified=False,
    external_validation_verified=False,
    maximum_conservative_euler_residual=0.001,
    maximum_free_boundary_pressure_residual_Pa=20_000.0,
    maximum_free_boundary_normal_velocity_residual_fraction=0.02,
    maximum_shape_residual_m=0.0005,
    maximum_entropy_transport_residual=0.01,
    maximum_entropy_production_fraction=0.03,
    pseudo_iteration_count=12,
    shape_iteration_count=3,
    subsonic_pressure_budget=SimpleNamespace(
      status='below-isentropic-subsonic-pressure-bounds',
      reachable_without_additional_entropy=False,
      target_static_pressure_Pa=100_000.0,
      reference_total_pressure_Pa=400_000.0,
      subsonic_static_pressure_lower_bound_Pa=212_000.0,
      subsonic_static_pressure_upper_bound_Pa=400_000.0,
      total_pressure_compatibility_ratio=0.5,
      minimum_additional_total_pressure_loss_fraction=0.5,
    ),
    control_section_compatibility=SimpleNamespace(
      status='target-below-control-section-pressure',
      pressure_seam_matched=False,
      control_section_outer_static_pressure_Pa=300_000.0,
      control_section_outer_total_pressure_Pa=400_000.0,
      control_section_outer_mach=0.67,
      target_minus_control_section_pressure_Pa=-200_000.0,
      absolute_pressure_jump_Pa=200_000.0,
      absolute_pressure_jump_fraction=2.0 / 3.0,
      transition_requires_supersonic_upstream=True,
    ),
    transonic_transition=SimpleNamespace(
      status='converged-normal-shock-pressure-reference',
      sonic_static_pressure_Pa=212_000.0,
      required_upstream_mach=3.0,
      upstream_static_pressure_Pa=60_000.0,
      downstream_static_pressure_Pa=100_000.0,
      downstream_mach=0.475,
      downstream_total_pressure_Pa=210_000.0,
      total_pressure_ratio=0.525,
      entropy_increase_JpkgK=180.0,
      pressure_residual_Pa=1.0e-8,
      shock_state=SimpleNamespace(
        upstream_static_temperature_K=500.0,
        downstream_static_temperature_K=800.0,
        upstream_density_kg_m3=0.4,
        downstream_density_kg_m3=0.8,
        upstream_sound_speed_m_s=450.0,
        downstream_sound_speed_m_s=570.0,
        upstream_speed_m_s=1350.0,
        downstream_speed_m_s=270.75,
      ),
    ),
    transonic_transition_audit=SimpleNamespace(
      shock_state_verified=True,
      shock_state_conservation_verified=True,
      shock_state_mass_flux_residual=1.0e-12,
      shock_state_momentum_flux_residual=2.0e-12,
      shock_state_energy_flux_residual=3.0e-12,
    ),
    transonic_frontier_compatibility=SimpleNamespace(
      status='transonic-required-upstream-state-not-retained-on-frontier',
      frontier_state_compatible=False,
      transition_required=True,
      frontier_sample_count=9,
      frontier_downstream_mach_min=1.48,
      frontier_downstream_mach_max=1.58,
      matching_sample_count=0,
      nearest_sample_index=8,
      nearest_sample_point_m=(5.24, 0.0),
      nearest_mach_residual=1.43,
      nearest_static_pressure_residual_fraction=0.89,
      nearest_total_pressure_residual_fraction=1.0e-8,
    ),
    transonic_shock_state_compatibility=SimpleNamespace(
      status='transonic-downstream-shock-state-not-retained-on-frontier',
      frontier_state_compatible=False,
      transition_required=True,
      required_upstream_mach=3.0,
      expected_downstream_mach=0.475,
      expected_downstream_static_pressure_Pa=100_000.0,
      expected_downstream_total_pressure_Pa=210_000.0,
      frontier_sample_count=9,
      frontier_downstream_mach_min=1.48,
      frontier_downstream_mach_max=1.58,
      matching_sample_count=0,
      nearest_sample_index=0,
      nearest_sample_point_m=(5.24, 0.5),
      nearest_mach_residual=1.005,
      nearest_static_pressure_residual_fraction=0.02,
      nearest_total_pressure_residual_fraction=0.04,
    ),
    transonic_shock_geometry=SimpleNamespace(
      status='verified-normal-shock-geometry-binding',
      geometry_verified=True,
      shock_point_m=(0.0, 0.5),
      shock_normal_angle_rad=0.0,
      normal_alignment_residual_rad=0.0,
      mass_flux_residual=1.0e-12,
      momentum_flux_residual=2.0e-12,
      energy_flux_residual=3.0e-12,
      upstream_normal_velocity_m_s=1350.0,
      downstream_normal_velocity_m_s=270.75,
    ),
    transonic_shock_interface_consumed=True,
    transonic_shock_interface=SimpleNamespace(
      status='converged-bounded-transonic-shock-interface',
      interface_verified=True,
      physical_closure_verified=False,
      chain_promotion_blocked=True,
      production_claim_allowed=False,
      placement_verified=True,
      geometry_verified=True,
      upstream_lineage_verified=True,
      downstream_state_verified=True,
      upstream_sample=SimpleNamespace(
        mach=3.0,
        flow_angle_rad=0.0,
        static_pressure_Pa=60_000.0,
        total_pressure_Pa=400_000.0,
        gamma=1.4,
      ),
      downstream_sample=SimpleNamespace(
        mach=0.475,
        flow_angle_rad=0.0,
        static_pressure_Pa=100_000.0,
        total_pressure_Pa=210_000.0,
        gamma=1.4,
      ),
      shock_geometry=SimpleNamespace(
        shock_point_m=(0.0, 0.5),
        shock_normal_angle_rad=0.0,
      ),
      independent_measurement=SimpleNamespace(converged=True),
    ),
    transonic_shock_interface_profile_consumed=True,
    transonic_shock_interface_profile=SimpleNamespace(
      profile_id='test-spatial-shock-interface-profile-v1',
      cross_section_x_m=0.0,
      lower_ordinate_m=0.0,
      upper_ordinate_m=1.0,
      interface_normal_angle_rad=0.0,
      upstream_samples=(
        SimpleNamespace(point_m=(0.0, 0.0)),
        SimpleNamespace(point_m=(0.0, 0.5)),
        SimpleNamespace(point_m=(0.0, 1.0)),
      ),
      downstream_samples=(
        SimpleNamespace(point_m=(0.0, 0.0)),
        SimpleNamespace(point_m=(0.0, 0.5)),
        SimpleNamespace(point_m=(0.0, 1.0)),
      ),
    ),
    downstream_boundary_response=SimpleNamespace(
      status='downstream-boundary-overlap-residual-failure',
      overlap_coverage_verified=True,
      residuals_verified=False,
      flow_tangent_response_verified=True,
      converged=False,
      maximum_coordinate_residual_m=0.0,
      maximum_tangent_residual_rad=0.01,
      maximum_flow_tangent_offset_rad=0.002,
      maximum_pressure_residual_Pa=20_000.0,
      maximum_normal_velocity_residual_m_s=25.0,
      flow_tangent_response_source=(
        'research-global-coupled-downstream-flow-tangent-response-v1'
      ),
      coupled_boundary_points_m=((0.0, 1.0), (1.0, 1.1), (2.0, 1.2)),
    ),
    downstream_boundary_trace=SimpleNamespace(
      status='converged-local-coupled-boundary-trace',
      samples=(
        SimpleNamespace(point_m=(0.0, 1.0)),
        SimpleNamespace(point_m=(1.0, 1.1)),
        SimpleNamespace(point_m=(2.0, 1.2)),
      ),
    ),
  )
####


def test_unvalidated_visualization_claims_cannot_be_production_allowed() -> None:
  with pytest.raises(ValueError, match='production claims require the explicit VALIDATED level'):
    ModelVisualizationClaims(
      model_fidelity='EXPLORATORY_ANALYTICAL',
      validation_level='UNVERIFIED',
      geometry_claim=GeometryClaim.ENGINEERING_APPROXIMATE,
      production_claim_allowed=True,
    )
  ####
####


def test_approximate_geometry_cannot_be_marked_production_validated() -> None:
  with pytest.raises(
    ValueError,
    match='production geometry claims require geometry_claim=VALIDATED',
  ):
    ModelVisualizationClaims(
      model_fidelity='EXPLORATORY_ANALYTICAL',
      validation_level='VALIDATED',
      geometry_claim=GeometryClaim.ENGINEERING_APPROXIMATE,
      production_claim_allowed=True,
    )
  ####
####


def test_all_five_model_lanes_share_one_bundle_shape() -> None:
  results = {
    ModelVisualizationLane.BASIC_SHOCK_CELL: _basic_result(),
    ModelVisualizationLane.REDUCED_ORDER_SHOCK_TRAIN: _reduced_result(),
    ModelVisualizationLane.STRAIGHT_INTEGRAL: _straight_result(),
    ModelVisualizationLane.CURVED_INTEGRAL: _curved_result(),
    ModelVisualizationLane.PLANAR_MOC: _MocResult(),
  }

  bundles = standardize_all_model_visualizations(results, section_count=12)

  assert tuple(bundle.lane for bundle in bundles) == MODEL_VISUALIZATION_LANES
  assert all(len(bundle.sectioned_tube.sections) >= 2 for bundle in bundles)
  assert all(bundle.sectioned_tube.frame_id == 'source-local' for bundle in bundles)
  assert all(not bundle.claims.production_claim_allowed for bundle in bundles)
  assert len(bundles[0].fields) == 1
  basic_field = bundles[0].fields[0]
  assert basic_field.region_types == (
    'Isentropic',
    'ExpansionFan',
    'ExpansionFan',
    'ExpansionFan',
    'ExpansionFan',
    'ObliqueShock',
  )
  assert basic_field.region_labels[-1] == 'Centerline Compression Exit'
  assert basic_field.channels['shock_angle_rad'][:-1] == (
    None,
    None,
    None,
    None,
    None,
  )
  assert basic_field.channels['shock_angle_rad'][-1] == pytest.approx(
    0.34702962104132495,
  )
  assert basic_field.channels['turn_angle_rad'][1] == pytest.approx(
    0.010599288423643438,
  )
  assert bundles[0].diagnostics['declared_region_parameter_count'] == 5
  straight_field = bundles[2].fields[0]
  assert 'endpoint arithmetic mean' in straight_field.channel_semantics['temperature']
  assert 'not a retained interval average' in straight_field.channel_semantics['pressure']
  assert any('endpoint arithmetic-mean display estimates' in warning for warning in bundles[2].warnings)
  assert len(bundles[-1].fields[0].polygons_xr_m) == 2
  assert {path.path_id for path in bundles[-1].paths} >= {
    'moc-shock-boundary',
    'moc-ambient-boundary',
    'moc-centerline-boundary',
  }
  json.dumps([bundle.model_dump() for bundle in bundles], allow_nan=False)
####


def test_all_five_standardized_model_outputs_render_as_independent_galleries(
  tmp_path: Path,
) -> None:
  results = {
    ModelVisualizationLane.BASIC_SHOCK_CELL: _basic_result(),
    ModelVisualizationLane.REDUCED_ORDER_SHOCK_TRAIN: _reduced_result(),
    ModelVisualizationLane.STRAIGHT_INTEGRAL: _straight_result(),
    ModelVisualizationLane.CURVED_INTEGRAL: _curved_result(),
    ModelVisualizationLane.PLANAR_MOC: _MocResult(),
  }
  bundles = standardize_all_model_visualizations(results, section_count=12)

  manifest = render_model_visualization_gallery_set(
    bundles,
    tmp_path / 'five-standardized-model-outputs',
  )
  root = tmp_path / 'five-standardized-model-outputs'
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))

  assert payload['lane_ids'] == [bundle.lane.value for bundle in bundles]
  assert len({bundle.digest_sha256() for bundle in bundles}) == 5
  assert len(payload['lanes']) == len(bundles) == 5
  for bundle, lane in zip(bundles, payload['lanes'], strict=True):
    assert lane['bundle_digest_sha256'] == bundle.digest_sha256()
    assert lane['source']['claims']['production_claim_allowed'] is False
    assert len(lane['artifacts']) == 13
    for artifact in lane['artifacts']:
      artifact_path = root / artifact['path']
      assert artifact_path.is_file()
      assert hashlib.sha256(artifact_path.read_bytes()).hexdigest() == artifact['sha256']
    ####
  ####
####


def test_five_lane_result_fixtures_render_the_standard_gallery_set(tmp_path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig-five-lane')
  import matplotlib
  matplotlib.use('Agg', force=True)

  results = {
    ModelVisualizationLane.BASIC_SHOCK_CELL: _basic_result(),
    ModelVisualizationLane.REDUCED_ORDER_SHOCK_TRAIN: _reduced_result(),
    ModelVisualizationLane.STRAIGHT_INTEGRAL: _straight_result(),
    ModelVisualizationLane.CURVED_INTEGRAL: _curved_result(),
    ModelVisualizationLane.PLANAR_MOC: _MocResult(),
  }
  bundles = standardize_all_model_visualizations(results, section_count=12)
  output = tmp_path / 'actual-five-lane-gallery'

  manifest = render_model_visualization_gallery_set(
    bundles,
    output,
    render_plots=True,
  )
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))

  assert payload['lane_ids'] == [lane.value for lane in MODEL_VISUALIZATION_LANES]
  bundles_by_lane = {bundle.lane.value: bundle for bundle in bundles}
  for lane_record in payload['lanes']:
    lane_id = lane_record['lane_id']
    assert lane_record['bundle_digest_sha256'] == bundles_by_lane[lane_id].digest_sha256()
    assert lane_record['source']['claims']['production_claim_allowed'] is False
    assert {
      artifact['view_id']
      for artifact in lane_record['artifacts']
    } >= {
      'model.overview',
      'model.projections',
      'model.channels',
      'model.fields',
      'model.axial-slices',
      'model.axial-slice-values',
      'model.regions',
      'model.field-uncertainty',
      'model.diagnostics-and-claims',
    }
    assert all(
      (output / artifact['path']).is_file()
      for artifact in lane_record['artifacts']
    )
    assert any(
      artifact['mime_type'] == 'image/png'
      for artifact in lane_record['artifacts']
    )
  ####
####


def test_moc_field_values_can_remain_masked_without_becoming_zero() -> None:
  class MaskedField(_MocField):
    def state_at(self, _point: tuple[float, float]) -> None:
      return None
    ####

    def total_pressure_at(self, _point: tuple[float, float]) -> None:
      return None
    ####
  ####

  class MaskedResult(_MocResult):
    field = MaskedField()
  ####

  bundle = standardize_model_visualization(MaskedResult())
  assert bundle.fields[0].channels['mach'] == (None, None)
  assert 'state samples were unavailable' in bundle.warnings[-1]
####


def test_moc_global_euler_visualization_exposes_solver_owned_shock_parameters() -> None:
  curve = SimpleNamespace(
    shock_points_m=((0.5, 0.4), (1.0, 0.3), (1.5, 0.15), (2.0, 0.0)),
    shock_angles_rad=(0.1, 0.15, 0.2, 0.25),
    beta_rad=(0.4, 0.42, 0.44, 0.46),
    target_downstream_flow_angles_rad=(0.0, 0.01, 0.02, 0.03),
    upstream_static_pressure_Pa=(200_000.0, 190_000.0, 180_000.0, 170_000.0),
    downstream_static_pressure_Pa=(160_000.0, 152_000.0, 144_000.0, 136_000.0),
    upstream_total_pressure_Pa=(220_000.0, 209_000.0, 198_000.0, 187_000.0),
    downstream_total_pressure_Pa=(198_000.0, 188_100.0, 178_200.0, 168_300.0),
    shock_jump_mass_residuals=(1.0e-9, 2.0e-9, 3.0e-9, 4.0e-9),
    shock_jump_momentum_residuals=(2.0e-9, 3.0e-9, 4.0e-9, 5.0e-9),
    shock_jump_energy_residuals=(3.0e-9, 4.0e-9, 5.0e-9, 6.0e-9),
    tangent_residuals_rad=(1.0e-10, 2.0e-10, 3.0e-10, 4.0e-10),
    orientation='mixed-characteristic-boundary',
  )
  physical = SimpleNamespace(
    maximum_entropy_residual=0.01,
    physical_closure_verified=True,
    field=_MocField(),
  )
  shock_front_condition = SimpleNamespace(
    status='converged-physical-field-shock-front-condition',
    shock_front_points_m=curve.shock_points_m,
    converged=True,
    shock_front_verified=True,
    ambient_neighbor_verified=True,
    centerline_neighbor_verified=True,
    continuation_section_verified=True,
    coupled_inlet_profile_verified=True,
    physical_closure_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    independent_measurement=SimpleNamespace(
      converged=True,
      shock_front_jump_verified=True,
      maximum_shock_front_jump_residual=7.0e-10,
      maximum_point_residual_m=0.0,
      maximum_coupled_inlet_profile_residual_m=0.0,
    ),
  )
  global_euler = SimpleNamespace(
    status='converged_global_euler_shock_field',
    shock_boundary=curve,
    physical_field=physical,
    shock_front_condition=shock_front_condition,
    converged=True,
    physical_closure_verified=True,
    source_frontier_verified=True,
    incoming_handoff_verified=True,
    production_claim_allowed=False,
  )
  result = SimpleNamespace(
    status='converged_global_physical_closure',
    global_euler=global_euler,
    production_claim_allowed=False,
  )

  bundle = standardize_model_visualization(
    result,
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  channels = {channel.channel_id: channel for channel in bundle.section_channels}
  assert channels['shock_height'].values == pytest.approx((0.4, 0.3, 0.15, 0.0))
  assert channels['shock_static_pressure_ratio'].values == pytest.approx(
    (0.8, 0.8, 0.8, 0.8),
  )
  assert channels['shock_total_pressure_ratio'].values == pytest.approx(
    (0.9, 0.9, 0.9, 0.9),
  )
  assert channels['shock_jump_residual'].values == pytest.approx(
    (3.0e-9, 4.0e-9, 5.0e-9, 6.0e-9),
  )
  assert bundle.diagnostics['global_euler_status'] == 'converged_global_euler_shock_field'
  assert bundle.diagnostics['global_euler_physical_closure_verified'] is True
  assert bundle.diagnostics['shock_boundary_orientation'] == 'mixed-characteristic-boundary'
  assert bundle.diagnostics['shock_jump_residual_maximum'] == pytest.approx(6.0e-9)
  assert 'moc-physical-field-shock-front' in {
    path.path_id for path in bundle.paths
  }
  shock_front_path = next(
    path for path in bundle.paths
    if path.path_id == 'moc-physical-field-shock-front'
  )
  assert shock_front_path.semantic.endswith('research-only')
  assert tuple((point[0], point[1]) for point in shock_front_path.points_m) == (
    (0.5, 0.4),
    (1.0, 0.3),
    (1.5, 0.15),
    (2.0, 0.0),
  )
  assert bundle.diagnostics['shock_front_condition_geometry_available'] is True
  assert bundle.diagnostics['shock_front_condition_audit_verified'] is True
  assert bundle.diagnostics['shock_front_condition_shock_front_jump_verified'] is True
  assert bundle.diagnostics[
    'shock_front_condition_maximum_shock_front_jump_residual'
  ] == pytest.approx(7.0e-10)
  assert bundle.diagnostics['shock_front_condition_physical_closure_verified'] is False
  assert bundle.diagnostics['shock_front_condition_chain_promotion_blocked'] is True
  assert bundle.claims.production_claim_allowed is False
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_two_sided_euler_iteration_visualization_exposes_terminal_trace() -> None:
  curve = SimpleNamespace(
    shock_points_m=((0.5, 0.4), (1.0, 0.3), (1.5, 0.15), (2.0, 0.0)),
    shock_angles_rad=(0.1, 0.15, 0.2, 0.25),
    beta_rad=(0.4, 0.42, 0.44, 0.46),
    target_downstream_flow_angles_rad=(0.0, 0.01, 0.02, 0.03),
    upstream_static_pressure_Pa=(200_000.0, 190_000.0, 180_000.0, 170_000.0),
    downstream_static_pressure_Pa=(160_000.0, 152_000.0, 144_000.0, 136_000.0),
    upstream_total_pressure_Pa=(220_000.0, 209_000.0, 198_000.0, 187_000.0),
    downstream_total_pressure_Pa=(198_000.0, 188_100.0, 178_200.0, 168_300.0),
    shock_jump_mass_residuals=(1.0e-9, 2.0e-9, 3.0e-9, 4.0e-9),
    shock_jump_momentum_residuals=(2.0e-9, 3.0e-9, 4.0e-9, 5.0e-9),
    shock_jump_energy_residuals=(3.0e-9, 4.0e-9, 5.0e-9, 6.0e-9),
    tangent_residuals_rad=(1.0e-10, 2.0e-10, 3.0e-10, 4.0e-10),
    orientation='mixed-characteristic-boundary',
  )
  physical = SimpleNamespace(
    status='converged-euler-ambient-closed-physical-field',
    shock_boundary=curve,
    field=_MocField(),
    maximum_entropy_residual=2.0e-12,
  )
  strip = SimpleNamespace(
    status='converged-open',
    terminal_trace_points_m=((1.5, 0.2), (1.75, 0.1), (2.0, 0.0)),
    terminal_trace_validation=SimpleNamespace(converged=True),
    maximum_geometry_residual_m=1.0e-12,
    maximum_absolute_invariant_residual=2.0e-12,
  )
  result = SimpleNamespace(
    status='converged-two-sided-euler-field-iteration',
    records=(SimpleNamespace(), SimpleNamespace()),
    final_physical_field=physical,
    final_source_strip=strip,
    fixed_point_converged=True,
    field_iteration_verified=True,
    canonical_free_boundary_verified=False,
    canonical_euler_verified=False,
    physical_closure_verified=False,
    state_sampling_available=True,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
  )

  bundle = standardize_model_visualization(
    result,
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert bundle.model_id == 'planar-moc-two-sided-euler-field-iteration'
  assert 'moc-two-sided-terminal-trace' in {
    path.path_id for path in bundle.paths
  }
  assert bundle.diagnostics['two_sided_field_iteration'] is True
  assert bundle.diagnostics['two_sided_fixed_point_converged'] is True
  assert bundle.diagnostics['two_sided_field_iteration_verified'] is True
  assert bundle.diagnostics['two_sided_terminal_trace_verified'] is True
  assert bundle.diagnostics['two_sided_iteration_count'] == 2
  assert bundle.claims.production_claim_allowed is False
  assert any('two-sided exact-Euler field' in warning for warning in bundle.warnings)
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_physical_field_euler_reconciliation_visualization_exposes_residual_field() -> None:
  gamma = 1.4
  source_field = SimpleNamespace(
    post_shock_boundary_states=(
      CharacteristicState(
        x_m=0.0,
        y_m=1.0,
        theta_rad=0.0,
        mach=2.0,
        gamma=gamma,
      ),
    ),
  )
  condition = SimpleNamespace(
    field=source_field,
    shock_front_points_m=((0.0, 1.0), (1.0, 1.1), (2.0, 1.2)),
    ambient_neighbor_points_m=((0.0, 0.5), (1.0, 0.55), (2.0, 0.6)),
    centerline_neighbor_points_m=((0.0, 0.0), (1.0, 0.0), (2.0, 0.0)),
    status='converged-physical-field-shock-front-condition',
    converged=True,
    shock_front_verified=True,
    ambient_neighbor_verified=True,
    centerline_neighbor_verified=True,
    continuation_section_verified=True,
    coupled_inlet_profile_verified=True,
    physical_closure_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    independent_measurement=SimpleNamespace(
      converged=True,
      shock_front_jump_verified=True,
      maximum_shock_front_jump_residual=8.0e-5,
    ),
  )
  result = SimpleNamespace(
    status='converged-local-physical-field-euler-reconciliation',
    request=SimpleNamespace(
      gas_constant_J_kgK=287.05,
    ),
    shock_front_condition=condition,
    cell_vertices_by_cell_m=(
      ((0.0, 0.0), (1.0, 0.0), (1.0, 0.5), (0.0, 0.5)),
      ((1.0, 0.0), (2.0, 0.0), (2.0, 0.6), (1.0, 0.5)),
    ),
    cell_centers_m=((0.5, 0.25), (1.5, 0.3)),
    conservative_states_by_cell=(
      (1.0, 500.0, 0.0, 375_000.0),
      (0.9, 405.0, 9.0, 316_170.0),
    ),
    residual_channels_by_cell=(
      (1.0e-4, 2.0e-4, 3.0e-4, 4.0e-4, 4.0e-4),
      (2.0e-4, 3.0e-4, 4.0e-4, 5.0e-4, 5.0e-4),
    ),
    physical_closure_verified=False,
    global_coupling_verified=False,
    state_sampling_available=True,
    production_claim_allowed=False,
    chain_promotion_blocked=True,
    mesh_verified=True,
    coupled_euler_field_verified=True,
    shock_jump_verified=True,
    ambient_boundary_verified=True,
    centerline_boundary_verified=True,
    conservative_euler_residuals_measured=True,
    conservative_euler_residuals_verified=True,
    terminal_boundary_count=1,
    shock_boundary_edge_count=2,
    ambient_boundary_edge_count=2,
    centerline_boundary_edge_count=2,
    internal_edge_count=1,
    pseudo_iteration_count=140,
    maximum_conservative_euler_residual=5.0e-4,
    maximum_shock_jump_residual=8.0e-5,
    maximum_ambient_pressure_residual_Pa=17_000.0,
    maximum_ambient_normal_velocity_residual_m_s=43.0,
    maximum_centerline_normal_velocity_residual_m_s=18.0,
    independent_measurement=SimpleNamespace(
      converged=True,
      operator_id='op.moc.physical-field-euler-reconciliation-audit',
    ),
  )

  bundle = standardize_model_visualization(
    result,
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert bundle.model_id == 'planar-moc-physical-field-euler-reconciliation'
  assert len(bundle.fields) == 1
  assert set(bundle.fields[0].channels) >= {
    'mach',
    'static_pressure',
    'total_pressure',
    'euler_residual',
  }
  assert bundle.fields[0].channels['euler_residual'] == pytest.approx(
    (4.0e-4, 5.0e-4),
  )
  assert {path.path_id for path in bundle.paths} >= {
    'moc-shock-boundary',
    'moc-ambient-boundary',
    'moc-centerline-boundary',
    'moc-physical-field-shock-front',
  }
  assert bundle.diagnostics[
    'physical_field_euler_reconciliation_audit_verified'
  ] is True
  assert bundle.diagnostics[
    'physical_field_euler_reconciliation_maximum_conservative_euler_residual'
  ] == pytest.approx(5.0e-4)
  assert bundle.claims.production_claim_allowed is False
  assert any('residual heat maps' in warning for warning in bundle.warnings)
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_moc_upstream_state_equation_visualization_exposes_interface_strip_diagnostics() -> None:
  request = SimpleNamespace(
    target_gamma=1.4,
    gas_constant_J_kgK=287.05,
    target_points_m=((0.0, 0.0), (1.0, 0.1), (2.0, 0.2)),
  )
  result = SimpleNamespace(
    status='converged-local-research-upstream-state-equation',
    request=request,
    source_points_m=((0.0, 1.0), (1.0, 1.05), (2.0, 1.1)),
    cell_vertices_by_cell_m=(
      ((0.0, 0.0), (1.0, 0.1), (1.0, 1.05), (0.0, 1.0)),
      ((1.0, 0.1), (2.0, 0.2), (2.0, 1.1), (1.0, 1.05)),
    ),
    final_conservative_states_by_cell=(
      (1.0, 500.0, 0.0, 375_000.0),
      (0.95, 446.5, 4.75, 342_439.375),
    ),
    entropy_closed_target_profile=(
      (1.0, 500.0, 0.0, 375_000.0),
      (0.95, 446.5, 4.75, 342_439.375),
    ),
    residual_channels_by_cell=(
      (1.0e-4, 2.0e-4, 3.0e-4, 4.0e-4, 4.0e-4),
      (2.0e-4, 3.0e-4, 4.0e-4, 5.0e-4, 5.0e-4),
    ),
    target_boundary_entropy_log_residuals=(1.0e-4, 2.0e-4),
    target_cell_entropy_log_residuals=(4.0e-2, 5.0e-2),
    research_state_equation_consumed=True,
    target_frame_verified=True,
    source_field_lineage_verified=True,
    global_field_sampled=True,
    target_conservative_state_consumed=True,
    entropy_target_consumed=True,
    upstream_state_equation_consumed=True,
    conservative_residuals_measured=True,
    conservative_residuals_verified=True,
    entropy_flux_verified=True,
    converged=True,
    physical_closure_verified=False,
    state_sampling_available=True,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    pseudo_iteration_count=12,
    maximum_conservative_euler_residual=5.0e-4,
    maximum_target_boundary_entropy_log_residual=2.0e-3,
    maximum_target_cell_entropy_log_residual=5.0e-2,
    maximum_entropy_flux_defect=3.0e-5,
  )

  bundle = standardize_model_visualization(
    result,
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert bundle.model_id == 'planar-moc-upstream-state-equation-interface-strip'
  assert len(bundle.fields) == 1
  assert set(bundle.fields[0].channels) >= {
    'density',
    'temperature',
    'velocity_u',
    'velocity_v',
    'entropy_proxy',
    'mass_residual',
    'euler_residual',
    'target_entropy_log_residual',
    'target_cell_entropy_log_residual',
  }
  assert bundle.fields[0].channels['euler_residual'] == pytest.approx(
    (4.0e-4, 5.0e-4),
  )
  assert {path.path_id for path in bundle.paths} >= {
    'moc-upstream-target-interface',
    'moc-upstream-source-offset',
    'moc-upstream-strip-midline',
  }
  assert bundle.diagnostics['upstream_state_equation_status'] == (
    'converged-local-research-upstream-state-equation'
  )
  assert bundle.diagnostics['upstream_state_equation_research_state_equation_consumed'] is True
  assert bundle.diagnostics['upstream_state_equation_conservative_residuals_verified'] is True
  assert bundle.diagnostics['upstream_state_equation_pseudo_iteration_count'] == 12
  assert bundle.diagnostics[
    'upstream_state_equation_target_cell_entropy_log_residual_count'
  ] == 2
  assert bundle.claims.production_claim_allowed is False
  assert any('interface strip' in warning for warning in bundle.warnings)
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_moc_joint_state_frontier_feedback_visualization_exposes_packet_and_overlays() -> None:
  source_closure = SimpleNamespace(
    global_euler=SimpleNamespace(
      shock_boundary=SimpleNamespace(
        shock_points_m=((0.5, 0.4), (1.0, 0.3), (1.5, 0.2)),
      ),
    ),
  )
  next_closure = SimpleNamespace(
    global_euler=SimpleNamespace(
      shock_boundary=SimpleNamespace(
        shock_points_m=((0.5, 0.42), (1.0, 0.32), (1.5, 0.22)),
      ),
    ),
  )

  class JointFeedbackResult(_MocResult):
    status = 'completed-research-joint-state-frontier-feedback-with-open-convergence'
    feedback_completed = True
    frontier_chain_verified = True
    joint_solve_chain_verified = True
    frontier_residual_exchange_chain_verified = False
    characteristic_pressure_correction_chain_verified = False
    aggregate_residual_channels = ('joint_mass', 'frontier_entropy', 'downstream')
    aggregate_residual_chain_verified = True
    aggregate_residual_tolerance_verified = False
    aggregate_residual_descent_verified = False
    nested_consumer_lineage_chain_verified = True
    fixed_point_verified = False
    residual_descent_verified = False
    independent_audit_verified = True
    global_coupling_verified = False
    canonical_free_boundary_verified = False
    chain_promotion_blocked = True
    production_claim_allowed = False
  ####

  JointFeedbackResult.iterations = (
    SimpleNamespace(
      iteration_index=0,
      aggregate_residual_vector=(0.2, 4.5, 0.7),
      source_closure=source_closure,
      next_closure=next_closure,
    ),
    SimpleNamespace(
      iteration_index=1,
      aggregate_residual_vector=(0.1, 4.6, 0.8),
      source_closure=next_closure,
      next_closure=next_closure,
    ),
  )

  bundle = standardize_model_visualization(
    JointFeedbackResult(),
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert bundle.model_id == 'planar-moc-global-joint-state-frontier-feedback'
  assert bundle.diagnostics['global_joint_state_frontier_feedback'] is True
  assert bundle.diagnostics[
    'global_joint_state_frontier_feedback_iteration_count'
  ] == 2
  assert bundle.diagnostics[
    'global_joint_state_frontier_feedback_aggregate_residual_channel_count'
  ] == 3
  assert bundle.diagnostics[
    'global_joint_state_frontier_feedback_aggregate_residual_vector_count'
  ] == 2
  assert bundle.diagnostics[
    'global_joint_state_frontier_feedback_aggregate_residual_maximum'
  ] == pytest.approx(4.6)
  assert bundle.diagnostics[
    'global_joint_state_frontier_feedback_aggregate_residual_dominant_channel'
  ] == 'frontier_entropy'
  assert bundle.diagnostics[
    'global_joint_state_frontier_feedback_aggregate_residual_dominant_iteration'
  ] == 1
  assert {
    path.path_id for path in bundle.paths
  } >= {
    'moc-joint-state-frontier-feedback-0-source-shock',
    'moc-joint-state-frontier-feedback-0-next-shock',
    'moc-joint-state-frontier-feedback-1-source-shock',
    'moc-joint-state-frontier-feedback-1-next-shock',
  }
  assert bundle.claims.production_claim_allowed is False
  assert any('per-iteration shock frontiers' in warning for warning in bundle.warnings)
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_moc_production_fit_visualization_exposes_candidate_boundary_without_promotion() -> None:
  class ProductionFitResult(_MocResult):
    candidate_field = _MocField()
    fitted_shock_points_m = _MocField.shock_boundary_points_m
    status = 'converged_local_production_shock_cell_fit'
    local_fit_verified = True
    chain_promotion_blocked = True
    production_claim_allowed = False
    start_x_m = 0.5
    end_x_m = 2.0
  ####

  bundle = standardize_model_visualization(
    ProductionFitResult(),
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert bundle.model_id == 'planar-moc-production-shock-cell-fit'
  assert 'moc-production-fit-shock-boundary' in {
    path.path_id for path in bundle.paths
  }
  assert bundle.diagnostics['production_fit_status'] == (
    'converged_local_production_shock_cell_fit'
  )
  assert bundle.diagnostics['production_fit_local_fit_verified'] is True
  assert bundle.diagnostics['production_fit_solver_shock_axial_span_m'] == pytest.approx(1.0)
  assert bundle.diagnostics['production_fit_requested_axial_length_m'] == pytest.approx(1.5)
  assert bundle.diagnostics['production_fit_physical_length_accepted'] is False
  assert bundle.claims.production_claim_allowed is False
  assert any('not an accepted physical shock-cell length' in warning for warning in bundle.warnings)
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_moc_production_fit_visualization_rejects_unordered_candidate_boundary() -> None:
  class UnorderedProductionFitResult(_MocResult):
    candidate_field = _MocField()
    fitted_shock_points_m = ((2.0, 0.0), (1.5, 0.2), (1.0, 0.3))
    status = 'converged_local_production_shock_cell_fit'
    local_fit_verified = True
    chain_promotion_blocked = True
    production_claim_allowed = False
  ####

  bundle = standardize_model_visualization(
    UnorderedProductionFitResult(),
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert 'moc-production-fit-shock-boundary' not in {
    path.path_id for path in bundle.paths
  }
  assert bundle.diagnostics['production_fit_solver_shock_path_sample_count'] == 0
  assert 'production_fit_solver_shock_axial_span_m' not in bundle.diagnostics
  assert any('not strictly downstream ordered' in warning for warning in bundle.warnings)
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_moc_mixed_regime_visualization_retains_reference_overlays() -> None:
  global_euler = SimpleNamespace(
    physical_field=SimpleNamespace(
      field=_MocField(),
      physical_closure_verified=True,
    ),
  )
  closure = SimpleNamespace(global_euler=global_euler)
  reference = SimpleNamespace(
    status='converged-solver-owned-variable-entropy-free-boundary-reference',
    model='solver-owned-streamline-variable-entropy-free-boundary-reference',
    converged=True,
    reference_verified=True,
    solver_owned_reference_verified=True,
    source_streamline_mapping_verified=True,
    entropy_transport_verified=True,
    continuity_verified=True,
    free_boundary_condition_verified=True,
    field_topology_verified=True,
    canonical_free_boundary_verified=False,
    canonical_euler_verified=False,
    chain_promotion_blocked=True,
    production_claim_allowed=False,
    request=SimpleNamespace(
      terminal_point_m=(0.5, 0.4),
      supersonic_patch=(
        SimpleNamespace(point_m=(0.6, 0.35)),
        SimpleNamespace(point_m=(0.8, 0.25)),
      ),
    ),
    handoff=SimpleNamespace(
      samples=(
        SimpleNamespace(point_m=(0.6, 0.35)),
        SimpleNamespace(point_m=(0.8, 0.25)),
      ),
    ),
    control_section=SimpleNamespace(
      points_m=((0.52, 0.4), (0.52, 0.55), (0.52, 0.7)),
    ),
    free_boundary_points_m=((1.5, 0.2), (1.0, 0.3), (0.5, 0.4)),
    boundary=SimpleNamespace(
      perimeter_points_m=((0.5, 0.4), (1.5, 0.0), (1.5, 0.2), (0.5, 0.4)),
    ),
    axial_station_count=7,
    transverse_station_count=4,
    iteration_count=5,
    maximum_free_boundary_pressure_residual_Pa=2.0e-4,
    maximum_free_boundary_tangent_residual_rad=3.0e-5,
    maximum_continuity_residual=4.0e-3,
    maximum_entropy_advection_residual=5.0e-3,
    maximum_conservative_euler_residual=6.0e-3,
    maximum_mass_flow_residual=7.0e-4,
    outlet_height_m=0.2,
  )
  result = SimpleNamespace(
    closure=closure,
    reference=reference,
    physical_closure_verified=False,
    production_claim_allowed=False,
  )

  bundle = standardize_model_visualization(
    result,
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert bundle.model_id == 'planar-moc-mixed-regime-reference'
  assert {path.path_id for path in bundle.paths} >= {
    'moc-mixed-regime-supersonic-patch',
    'moc-mixed-regime-entropy-handoff',
    'moc-mixed-regime-control-section',
    'moc-mixed-regime-free-boundary',
    'moc-mixed-regime-perimeter',
    'moc-mixed-regime-terminal-seam',
  }
  assert bundle.diagnostics['mixed_regime_reference_converged'] is True
  assert bundle.diagnostics['mixed_regime_reference_chain_promotion_blocked'] is True
  assert bundle.diagnostics['mixed_regime_reference_maximum_conservative_euler_residual'] == pytest.approx(6.0e-3)
  assert bundle.diagnostics['mixed_regime_reference_overlay_path_count'] == 6
  assert bundle.claims.production_claim_allowed is False
  assert any('mixed-regime overlays are solver-owned scalar' in warning for warning in bundle.warnings)
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_coupled_euler_visualization_retains_mesh_and_physical_channels() -> None:
  bundle = standardize_model_visualization(
    _coupled_euler_result(),
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert bundle.model_id == 'planar-moc-coupled-euler-free-boundary'
  assert len(bundle.fields) == 1
  assert len(bundle.fields[0].polygons_xr_m) == 4
  assert {path.path_id for path in bundle.paths} >= {
    'moc-ambient-boundary',
    'moc-centerline-boundary',
    'moc-transonic-shock-branch',
    'moc-coupled-transonic-shock-interface-normal',
    'moc-coupled-transonic-shock-interface-profile',
    'moc-coupled-downstream-boundary-response',
    'moc-coupled-downstream-physical-trace',
  }
  channels = {channel.channel_id: channel for channel in bundle.section_channels}
  assert channels['static_pressure'].unit == 'Pa'
  assert channels['density'].unit == 'kg m^-3'
  assert channels['temperature'].values == pytest.approx((700.0, 680.0, 660.0))
  assert bundle.diagnostics['coupled_euler_free_boundary_condition_verified'] is False
  assert bundle.diagnostics[
    'coupled_euler_downstream_response_flow_tangent_response_verified'
  ] is True
  assert bundle.diagnostics[
    'coupled_euler_downstream_response_maximum_flow_tangent_offset_rad'
  ] == pytest.approx(0.002)
  assert bundle.diagnostics[
    'coupled_euler_downstream_response_flow_tangent_source'
  ] == 'research-global-coupled-downstream-flow-tangent-response-v1'
  assert bundle.diagnostics['coupled_euler_downstream_trace_sample_count'] == 3
  assert bundle.diagnostics['coupled_euler_source_closure_fingerprint'] == (
    'coupled-closure-test-fingerprint'
  )
  assert bundle.diagnostics['coupled_euler_maximum_conservative_euler_residual'] == pytest.approx(0.001)
  assert bundle.diagnostics['coupled_euler_subsonic_pressure_budget_status'] == (
    'below-isentropic-subsonic-pressure-bounds'
  )
  assert bundle.diagnostics['coupled_euler_subsonic_pressure_budget_reachable'] is False
  assert bundle.diagnostics[
    'coupled_euler_control_section_seam_status'
  ] == 'target-below-control-section-pressure'
  assert bundle.diagnostics['coupled_euler_control_section_seam_matched'] is False
  assert bundle.diagnostics[
    'coupled_euler_absolute_pressure_jump_Pa'
  ] == pytest.approx(200_000.0)
  assert bundle.diagnostics[
    'coupled_euler_transition_requires_supersonic_upstream'
  ] is True
  assert bundle.diagnostics['coupled_euler_transonic_transition_status'] == (
    'converged-normal-shock-pressure-reference'
  )
  assert bundle.diagnostics[
    'coupled_euler_transonic_frontier_compatibility_status'
  ] == 'transonic-required-upstream-state-not-retained-on-frontier'
  assert bundle.diagnostics[
    'coupled_euler_transonic_frontier_state_compatible'
  ] is False
  assert bundle.diagnostics[
    'coupled_euler_transonic_frontier_nearest_mach_residual'
  ] == pytest.approx(1.43)
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_state_compatibility_status'
  ] == 'transonic-downstream-shock-state-not-retained-on-frontier'
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_state_frontier_compatible'
  ] is False
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_state_expected_downstream_mach'
  ] == pytest.approx(0.475)
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_state_nearest_sample_x_m'
  ] == pytest.approx(5.24)
  assert bundle.diagnostics['coupled_euler_transonic_shock_state_available'] is True
  assert bundle.diagnostics['coupled_euler_transonic_shock_geometry_status'] == (
    'verified-normal-shock-geometry-binding'
  )
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_interface_status'
  ] == 'converged-bounded-transonic-shock-interface'
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_interface_consumed'
  ] is True
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_interface_profile_consumed'
  ] is True
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_interface_profile_sample_count'
  ] == 3
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_interface_profile_cross_section_x_m'
  ] == pytest.approx(0.0)
  assert any('spatial shock-interface profile' in warning for warning in bundle.warnings)
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_interface_downstream_mach'
  ] == pytest.approx(0.475)
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_branch_marker_only'
  ] is True
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_geometry_downstream_normal_velocity_m_s'
  ] == pytest.approx(270.75)
  assert bundle.diagnostics['coupled_euler_transonic_shock_state_verified'] is True
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_state_conservation_verified'
  ] is True
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_state_energy_flux_residual'
  ] == pytest.approx(3.0e-12)
  assert bundle.diagnostics[
    'coupled_euler_transonic_shock_state_upstream_speed_m_s'
  ] == pytest.approx(1350.0)
  assert bundle.diagnostics[
    'coupled_euler_pressure_budget_minimum_additional_total_pressure_loss_fraction'
  ] == pytest.approx(0.5)
  assert bundle.diagnostics[
    'coupled_euler_maximum_entropy_production_fraction'
  ] == pytest.approx(0.03)
  assert bundle.diagnostics['coupled_euler_near_sonic_mach_half_width'] == pytest.approx(0.05)
  assert bundle.fields[0].channels['entropy_production_fraction'] == pytest.approx(
    (0.0, 0.01, 0.02, 0.03)
  )
  assert bundle.fields[0].channels['near_sonic_mask'] == pytest.approx(
    (0.0, 0.0, 1.0, 0.0)
  )
  assert bundle.claims.production_claim_allowed is False
  assert any(
    'coupled-Euler/free-boundary channels are research diagnostics' in warning
    for warning in bundle.warnings
  )
  assert any(
    'downstream overlap and solver-owned flow-tangent paths' in warning
    for warning in bundle.warnings
  )
  assert any(
    'caller-bound scalar branch diagnostic' in warning
    for warning in bundle.warnings
  )
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_transonic_attachment_visualization_retains_field_and_attachment_evidence() -> None:
  bundle = standardize_model_visualization(
    _AttachmentResult(),
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert bundle.model_id == 'planar-moc-transonic-field-attachment'
  assert len(bundle.fields) == 1
  assert len(bundle.fields[0].polygons_xr_m) == 2
  assert {path.path_id for path in bundle.paths} >= {
    'moc-centerline-boundary',
    'moc-incoming-frontier',
    'moc-transonic-shock-branch',
    'moc-transonic-attachment-node',
  }
  assert bundle.diagnostics['moc_transonic_attachment_verified'] is True
  assert bundle.diagnostics['moc_transonic_attachment_selected_node_index'] == 1
  assert bundle.diagnostics['moc_transonic_attachment_field_match_verified'] is True
  assert bundle.diagnostics['moc_transonic_attachment_geometry_binding_verified'] is True
  assert bundle.claims.production_claim_allowed is False
  assert any(
    'bounded solver-owned field attachment diagnostic' in warning
    for warning in bundle.warnings
  )
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_transonic_transport_visualization_retains_bounded_trace_and_lineage() -> None:
  class TransportResult:
    request = _AttachmentResult.request
    attachment = _AttachmentResult()
    status = 'converged-bounded-transonic-characteristic-transport'
    termination = 'bounded-field-boundary'
    samples = (
      SimpleNamespace(point_m=(1.0, 0.0)),
      SimpleNamespace(point_m=(1.1, 0.1)),
    )
    segments = (SimpleNamespace(),)
    bounded_transport_verified = True
    physical_closure_verified = False
    production_claim_allowed = False
    maximum_geometry_residual = 0.002
    maximum_compatibility_residual = 0.001
    maximum_pressure_residual = 1.0e-12
    first_unavailable_point_m = (1.2, 0.2)
  ####

  bundle = standardize_model_visualization(
    TransportResult(),
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert bundle.model_id == 'planar-moc-transonic-characteristic-transport'
  assert 'moc-transonic-characteristic-transport' in {
    path.path_id for path in bundle.paths
  }
  assert bundle.diagnostics['moc_transonic_transport_verified'] is True
  assert bundle.diagnostics['moc_transonic_transport_sample_count'] == 2
  assert bundle.diagnostics['moc_transonic_transport_segment_count'] == 1
  assert bundle.diagnostics['moc_transonic_transport_maximum_geometry_residual'] == pytest.approx(0.002)
  assert bundle.diagnostics['moc_transonic_transport_first_unavailable_x_m'] == pytest.approx(1.2)
  assert bundle.claims.production_claim_allowed is False
  assert any(
    'transport trace are bounded solver-owned diagnostics' in warning
    for warning in bundle.warnings
  )
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_transonic_frontier_placement_visualization_retains_frontier_and_seams() -> None:
  class TransportResult:
    request = _AttachmentResult.request
    attachment = _AttachmentResult()
    status = 'converged-bounded-transonic-characteristic-transport'
    termination = 'bounded-field-boundary'
    samples = (
      SimpleNamespace(point_m=(1.0, 0.0)),
      SimpleNamespace(point_m=(1.1, 0.1)),
    )
    segments = (SimpleNamespace(),)
    bounded_transport_verified = True
    physical_closure_verified = False
    production_claim_allowed = False
  ####

  class PlacementResult:
    request = SimpleNamespace(
      transport=TransportResult(),
      target_frontier=(
        SimpleNamespace(point_m=(1.0, 0.2)),
        SimpleNamespace(point_m=(1.1, 0.1)),
        SimpleNamespace(point_m=(1.3, -0.1)),
      ),
      frontier_kind='post-shock-field-perimeter',
      frontier_fidelity='resolved-planar-moc',
    )
    status = 'converged-bounded-transonic-placement'
    placement_verified = True
    intersection_point_m = (1.1, 0.1)
    physical_closure_verified = False
    chain_promotion_blocked = True
    production_claim_allowed = False
    transport_segment_index = 0
    frontier_segment_index = 0
    transport_fraction = 1.0
    frontier_fraction = 0.0
    state_seam_residual = 0.0
    pressure_seam_residual = 0.0
    shock_geometry = SimpleNamespace(
      shock_point_m=(1.1, 0.1),
      shock_normal_angle_rad=0.0,
    )
  ####

  bundle = standardize_model_visualization(
    PlacementResult(),
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert bundle.model_id == 'planar-moc-transonic-frontier-placement'
  assert {path.path_id for path in bundle.paths} >= {
    'moc-transonic-characteristic-transport',
    'moc-transonic-placement-frontier',
    'moc-transonic-placement-intersection',
  }
  assert bundle.diagnostics['moc_transonic_placement_verified'] is True
  assert bundle.diagnostics['moc_transonic_placement_frontier_sample_count'] == 3
  assert bundle.diagnostics['moc_transonic_placement_state_seam_residual'] == pytest.approx(0.0)
  assert bundle.diagnostics['moc_transonic_placement_chain_promotion_blocked'] is True
  assert bundle.claims.production_claim_allowed is False
  assert any(
    'transonic placement marker, frontier, and transport trace' in warning
    for warning in bundle.warnings
  )
  json.dumps(bundle.model_dump(), allow_nan=False)
####


def test_transonic_interface_visualization_retains_both_regime_samples() -> None:
  class TransportResult:
    request = _AttachmentResult.request
    attachment = _AttachmentResult()
    status = 'converged-bounded-transonic-characteristic-transport'
    termination = 'bounded-field-boundary'
    samples = (
      SimpleNamespace(point_m=(1.0, 0.0)),
      SimpleNamespace(point_m=(1.1, 0.1)),
    )
    segments = (SimpleNamespace(),)
    bounded_transport_verified = True
    physical_closure_verified = False
    production_claim_allowed = False
  ####

  class PlacementResult:
    request = SimpleNamespace(
      transport=TransportResult(),
      target_frontier=(
        SimpleNamespace(point_m=(1.0, 0.2)),
        SimpleNamespace(point_m=(1.1, 0.1)),
      ),
      frontier_kind='post-shock-field-perimeter',
      frontier_fidelity='resolved-planar-moc',
    )
    status = 'converged-bounded-transonic-placement'
    placement_verified = True
    intersection_point_m = (1.1, 0.1)
    physical_closure_verified = False
    chain_promotion_blocked = True
    production_claim_allowed = False
    transport_segment_index = 0
    frontier_segment_index = 0
    transport_fraction = 1.0
    frontier_fraction = 0.0
    state_seam_residual = 0.0
    pressure_seam_residual = 0.0
  ####

  class InterfaceResult:
    request = SimpleNamespace(placement=PlacementResult())
    status = 'converged-bounded-transonic-shock-interface'
    interface_verified = True
    placement_verified = True
    geometry_verified = True
    upstream_lineage_verified = True
    downstream_state_verified = True
    physical_closure_verified = False
    chain_promotion_blocked = True
    production_claim_allowed = False
    shock_geometry = SimpleNamespace(
      shock_point_m=(1.1, 0.1),
      shock_normal_angle_rad=0.0,
    )
    upstream_sample = SimpleNamespace(
      mach=2.0,
      flow_angle_rad=0.0,
      static_pressure_Pa=100_000.0,
      total_pressure_Pa=1_000_000.0,
      gamma=1.4,
    )
    downstream_sample = SimpleNamespace(
      mach=0.6,
      flow_angle_rad=0.0,
      static_pressure_Pa=250_000.0,
      total_pressure_Pa=800_000.0,
      gamma=1.4,
    )
    independent_measurement = SimpleNamespace(converged=True)
  ####

  bundle = standardize_model_visualization(
    InterfaceResult(),
    lane=ModelVisualizationLane.PLANAR_MOC,
    section_count=8,
  )

  assert bundle.model_id == 'planar-moc-transonic-shock-interface'
  assert {path.path_id for path in bundle.paths} >= {
    'moc-transonic-shock-interface-normal',
    'moc-transonic-placement-frontier',
    'moc-transonic-placement-intersection',
  }
  assert bundle.diagnostics['moc_transonic_interface_verified'] is True
  assert bundle.diagnostics['moc_transonic_interface_upstream_mach'] == pytest.approx(2.0)
  assert bundle.diagnostics['moc_transonic_interface_downstream_mach'] == pytest.approx(0.6)
  assert bundle.diagnostics['moc_transonic_interface_audit_verified'] is True
  assert bundle.claims.production_claim_allowed is False
  assert any(
    'transonic interface, placement marker' in warning
    for warning in bundle.warnings
  )
  json.dumps(bundle.model_dump(), allow_nan=False)
####


@pytest.mark.parametrize('section_count', (True, 3.5))
def test_model_visualization_requires_integer_section_count(section_count: object) -> None:
  with pytest.raises(ValueError, match='section_count must be an integer at least two'):
    standardize_model_visualization(_straight_result(), section_count=section_count)
  ####
####


def test_canonical_visual_result_retains_lane_metadata() -> None:
  bundle = standardize_model_visualization(_curved_result(), section_count=8)
  snapshot = SnapshotMetadata(
    snapshot_id='snapshot-visual-test',
    session_id='session-visual-test',
    time_s=0.0,
    source_pose=Pose(
      frame_id='world',
      translation_m=(0.0, 0.0, 0.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
    dynamic_state_digest_sha256='dynamic',
    ambient_state_digest_sha256='ambient',
    provider_state_digest_sha256='provider',
  )
  request = VisualSectionedTubeRequest(
    output_frame_id='source-local',
    sampling=VisualSampling(maximum_section_count=8),
    requested_channels=('temperature', 'curvature'),
  )

  result = evaluate_standardized_model_visualization(bundle, request, snapshot)

  assert result.metadata.capability.wire_id == 'plume.visual.sectioned-tube@1'
  assert result.metadata.provenance.metadata['model_lane'] == 'washed-integral-v1'
  assert result.metadata.provenance.metadata['validation_level'] == 'UNVERIFIED'
  assert result.channels['temperature'][0] == pytest.approx(1_000.0)
####


def test_all_lane_collection_requires_exactly_the_five_declared_keys() -> None:
  with pytest.raises(ValueError, match='missing'):
    standardize_all_model_visualizations({
      ModelVisualizationLane.BASIC_SHOCK_CELL: _basic_result(),
    })
  ####

  with pytest.raises(ValueError, match='unknown model visualization lane'):
    standardize_all_model_visualizations({
      'not-a-model-lane': _basic_result(),
    })
  ####
####
