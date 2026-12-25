#!/usr/bin/env python3
"""Compare local nozzle finite-volume states with NASA WIND CDV cell averages.

The NASA solution is node-centered. This diagnostic interpolates its
conservative states in mapped (x, r/R) coordinates and integrates them over
the exact piecewise-frustum control volumes used by the local solver. Results
are component code-to-code evidence only; they do not validate a plume or
authorize a production claim.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from math import cos, fsum, isfinite, pi, sqrt
from pathlib import Path
from typing import Sequence

import numpy as np

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.moc.axisymmetric_nozzle_euler import (
  _build_entropy_parameter_reconstruction,
  _nozzle_cell_centroids,
  _normalized_nozzle_residual,
  _physical_normal_flux,
  _radial_face_geometry,
  _reconstructed_state,
  _rusanov_nozzle_slip_wall_flux,
  _state_thermodynamics,
  AxisymmetricNozzleInteriorReconstruction,
  AxisymmetricNozzleOutletTracePolicy,
  AxisymmetricNozzleWallTracePolicy,
  AxisymmetricNozzlePseudoTimeUpdate,
  AxisymmetricNozzleEulerSolveRequest,
  AxisymmetricNozzleEulerSolveResult,
  evaluate_axisymmetric_nozzle_euler_residual,
  solve_axisymmetric_nozzle_euler,
)
from exhaust_plume.models.nozzle.axisymmetric_wall import (
  build_axisymmetric_nozzle_wall_panels,
)
from exhaust_plume.models.nozzle import AxisymmetricNozzleContour


_FIXTURE_DIR = (
  Path(__file__).resolve().parents[1]
  / 'tests'
  / 'fixtures'
  / 'validity'
)
_METADATA_PATH = _FIXTURE_DIR / 'nasa_cdv_wind_cp16_fine_v1.json'
_ARRAYS_PATH = _FIXTURE_DIR / 'nasa_cdv_wind_cp16_fine_v1.npz'
_INCH_M = 0.0254
_PSI_PA = 6894.757293168
_GAUSS_NODES = (-1.0 / sqrt(3.0), 1.0 / sqrt(3.0))


def volume_average_mapped_field(
  *,
  source_x_m: Sequence[float],
  source_eta_by_radial_axial_node: np.ndarray,
  source_states_by_component_radial_axial_node: np.ndarray,
  target_x_edges_m: Sequence[float],
  target_wall_radii_m_by_edge: Sequence[float],
  target_radial_face_fractions: Sequence[float],
) -> tuple[np.ndarray, np.ndarray]:
  """Integrate a mapped nodal field over piecewise-frustum annular cells.

  Source values are linearly interpolated in axial coordinate and mapped
  radius ``eta = r / R_wall``. The quadrature splits at source axial and
  mapped-radial nodes. Two-point Gauss quadrature is exact for the resulting
  piecewise bilinear field times the axisymmetric Jacobian and linear-frustum
  wall geometry.
  """

  x_nodes = np.asarray(source_x_m, dtype=float)
  eta_nodes = np.asarray(source_eta_by_radial_axial_node, dtype=float)
  source_states = np.asarray(
    source_states_by_component_radial_axial_node,
    dtype=float,
  )
  x_edges = np.asarray(target_x_edges_m, dtype=float)
  wall_radii = np.asarray(target_wall_radii_m_by_edge, dtype=float)
  radial_fractions = np.asarray(target_radial_face_fractions, dtype=float)

  if (
    x_nodes.ndim != 1
    or len(x_nodes) < 2
    or not np.isfinite(x_nodes).all()
    or np.any(np.diff(x_nodes) <= 0.0)
  ):
    raise ValueError('source axial nodes must be a strictly increasing vector')
  ####
  if (
    eta_nodes.ndim != 2
    or eta_nodes.shape[0] < 2
    or eta_nodes.shape[1] != len(x_nodes)
  ):
    raise ValueError('source eta nodes must have shape (radial, axial)')
  ####
  if (
    source_states.ndim != 3
    or source_states.shape[0] < 1
    or source_states.shape[1:] != eta_nodes.shape
  ):
    raise ValueError('source states must have shape (component, radial, axial)')
  ####
  if not np.isfinite(eta_nodes).all() or not np.isfinite(source_states).all():
    raise ValueError('source eta nodes and states must be finite')
  ####
  if np.any(np.diff(eta_nodes, axis=0) <= 0.0):
    raise ValueError('source eta nodes must increase at every axial station')
  ####
  if (
    x_edges.ndim != 1
    or len(x_edges) < 2
    or not np.isfinite(x_edges).all()
    or np.any(np.diff(x_edges) <= 0.0)
  ):
    raise ValueError('target axial edges must be a strictly increasing vector')
  ####
  if x_edges[0] < x_nodes[0] or x_edges[-1] > x_nodes[-1]:
    raise ValueError('target axial domain must lie inside the source grid')
  ####
  if (
    wall_radii.shape != x_edges.shape
    or not np.isfinite(wall_radii).all()
    or np.any(wall_radii <= 0.0)
  ):
    raise ValueError('target wall radii must be positive at every axial edge')
  ####
  if (
    radial_fractions.ndim != 1
    or len(radial_fractions) < 2
    or not np.isfinite(radial_fractions).all()
    or radial_fractions[0] != 0.0
    or radial_fractions[-1] != 1.0
    or np.any(np.diff(radial_fractions) <= 0.0)
  ):
    raise ValueError('target radial fractions must increase from exact axis to wall')
  ####
  if (
    not np.all(eta_nodes[0, :] == 0.0)
    or not np.all(eta_nodes[-1, :] == 1.0)
  ):
    raise ValueError('source eta grid must span the exact axis and wall')
  ####

  axial_count = len(x_edges) - 1
  radial_count = len(radial_fractions) - 1
  component_count = source_states.shape[0]
  averages = np.zeros((axial_count, radial_count, component_count), dtype=float)
  volumes = np.zeros((axial_count, radial_count), dtype=float)

  for axial_index in range(axial_count):
    x0 = x_edges[axial_index]
    x1 = x_edges[axial_index + 1]
    wall0 = wall_radii[axial_index]
    wall1 = wall_radii[axial_index + 1]
    source_breaks = x_nodes[(x_nodes > x0) & (x_nodes < x1)]
    x_breaks = np.concatenate(([x0], source_breaks, [x1]))

    for radial_index in range(radial_count):
      eta0 = radial_fractions[radial_index]
      eta1 = radial_fractions[radial_index + 1]
      volume = (
        pi
        * (x1 - x0)
        / 3.0
        * (wall0 * wall0 + wall0 * wall1 + wall1 * wall1)
        * (eta1 * eta1 - eta0 * eta0)
      )
      integral = np.zeros(component_count, dtype=float)

      for x_left, x_right in zip(x_breaks[:-1], x_breaks[1:], strict=True):
        x_mid = 0.5 * (x_left + x_right)
        source_axial_index = int(np.searchsorted(x_nodes, x_mid, side='right') - 1)
        source_axial_index = min(source_axial_index, len(x_nodes) - 2)
        eta_breaks = np.unique(np.concatenate((
          eta_nodes[:, source_axial_index],
          eta_nodes[:, source_axial_index + 1],
          np.asarray((eta0, eta1)),
        )))
        eta_breaks = eta_breaks[
          (eta_breaks >= eta0) & (eta_breaks <= eta1)
        ]
        if eta_breaks[0] != eta0:
          eta_breaks = np.insert(eta_breaks, 0, eta0)
        ####
        if eta_breaks[-1] != eta1:
          eta_breaks = np.append(eta_breaks, eta1)
        ####

        for gauss_x in _GAUSS_NODES:
          x = 0.5 * (x_left + x_right) + 0.5 * (x_right - x_left) * gauss_x
          x_weight = 0.5 * (x_right - x_left)
          axial_fraction = (x - x_nodes[source_axial_index]) / (
            x_nodes[source_axial_index + 1] - x_nodes[source_axial_index]
          )
          target_fraction = (x - x0) / (x1 - x0)
          wall_radius = wall0 + target_fraction * (wall1 - wall0)

          for eta_left, eta_right in zip(
            eta_breaks[:-1],
            eta_breaks[1:],
            strict=True,
          ):
            for gauss_eta in _GAUSS_NODES:
              eta = (
                0.5 * (eta_left + eta_right)
                + 0.5 * (eta_right - eta_left) * gauss_eta
              )
              mapped_values = np.empty(component_count, dtype=float)
              for component in range(component_count):
                left_value = np.interp(
                  eta,
                  eta_nodes[:, source_axial_index],
                  source_states[component, :, source_axial_index],
                )
                right_value = np.interp(
                  eta,
                  eta_nodes[:, source_axial_index + 1],
                  source_states[component, :, source_axial_index + 1],
                )
                mapped_values[component] = (
                  left_value
                  + axial_fraction * (right_value - left_value)
                )
              ####
              eta_weight = 0.5 * (eta_right - eta_left)
              integral += (
                mapped_values
                * (2.0 * pi * eta * wall_radius * wall_radius)
                * x_weight
                * eta_weight
              )
            ####
          ####
        ####
      ####

      averages[axial_index, radial_index] = integral / volume
      volumes[axial_index, radial_index] = volume
    ####
  ####

  return averages, volumes
####


def _make_contour(case_id: str) -> AxisymmetricNozzleContour:
  x_control_inches = tuple(5.0 + 0.1 * index for index in range(51))

  def area_in2(x_in: float) -> float:
    return 1.25 - 0.25 * cos((0.2 * x_in - 1.0) * pi)
  ####

  return AxisymmetricNozzleContour(
    geometry_id=case_id,
    x_stations_m=tuple(x_in * _INCH_M for x_in in x_control_inches),
    wall_radii_m=tuple(
      sqrt(area_in2(x_in) / pi) * _INCH_M for x_in in x_control_inches
    ),
  )
####


def _field_metrics(
  model: np.ndarray,
  reference: np.ndarray,
  volumes: np.ndarray,
) -> dict[str, float]:
  error = model - reference
  total_volume = float(np.sum(volumes))
  weighted_rmse = sqrt(float(np.sum(volumes * error * error)) / total_volume)
  reference_norm = sqrt(float(np.sum(volumes * reference * reference)))
  return {
    'volume_weighted_rmse': weighted_rmse,
    'volume_weighted_relative_l2': sqrt(
      float(np.sum(volumes * error * error))
      / max(reference_norm * reference_norm, 1.0e-300)
    ),
    'maximum_absolute_error': float(np.max(np.abs(error))),
  }
####


def _solver_residual_audit(
  result: AxisymmetricNozzleEulerSolveResult,
) -> dict[str, object]:
  """Localize equation residuals and independently replay integrated balance."""

  residual = result.final_residual
  radial_count = len(residual.radial_face_fractions) - 1
  gamma = result.request.gas.gamma
  component_names = (
    'density_kg_m3_s',
    'axial_momentum_kg_m2_s2',
    'radial_momentum_kg_m2_s2',
    'total_energy_density_w_m3',
  )
  maximum_absolute = [0.0] * len(component_names)
  maximum_normalized = [0.0] * len(component_names)
  peak_cells: list[dict[str, object] | None] = [None] * len(component_names)
  integrated_cell_terms: list[list[float]] = [
    [] for _ in component_names
  ]
  normalized_residuals_by_cell: list[list[tuple[float, ...]]] = []
  radial_edges = residual.radial_face_edges_by_axial_station_m

  for axial_index, row in enumerate(
    residual.cell_residuals_by_axial_radial_index
  ):
    normalized_row: list[tuple[float, ...]] = []
    dx = residual.x_edges_m[axial_index + 1] - residual.x_edges_m[axial_index]
    for radial_index, cell_residual in enumerate(row):
      flat_index = axial_index * radial_count + radial_index
      density, momentum_x, momentum_r, energy = (
        residual.conservative_states_by_axial_radial_cell[flat_index]
      )
      velocity_x = momentum_x / density
      velocity_r = momentum_r / density
      pressure = (gamma - 1.0) * (
        energy
        - 0.5 * (momentum_x * momentum_x + momentum_r * momentum_r) / density
      )
      sound_speed = sqrt(gamma * pressure / density)
      inner_width = (
        radial_edges[axial_index][radial_index + 1]
        - radial_edges[axial_index][radial_index]
      )
      outer_width = (
        radial_edges[axial_index + 1][radial_index + 1]
        - radial_edges[axial_index + 1][radial_index]
      )
      length = min(dx, 0.5 * (inner_width + outer_width))
      speed = abs(velocity_x) + abs(velocity_r) + sound_speed
      scales = (
        density * speed / length,
        density * speed * speed / length,
        density * speed * speed / length,
        density * speed * speed * speed / length,
      )
      volume = residual.cell_volumes_m3_by_axial_radial_index[axial_index][
        radial_index
      ]
      axial_terms = (
        residual.cell_axial_flux_divergence_integral_by_axial_radial_index[
          axial_index
        ][radial_index]
      )
      radial_terms = (
        residual.cell_radial_flux_divergence_integral_by_axial_radial_index[
          axial_index
        ][radial_index]
      )
      source_terms = (
        residual.cell_geometric_source_integral_by_axial_radial_index[
          axial_index
        ][radial_index]
      )
      axial_flux_in = residual.integrated_axial_flux_by_face_and_radial_cell[
        axial_index
      ][radial_index]
      axial_flux_out = residual.integrated_axial_flux_by_face_and_radial_cell[
        axial_index + 1
      ][radial_index]
      radial_flux_in = (
        residual.integrated_radial_flux_by_axial_cell_and_face[axial_index][
          radial_index
        ]
      )
      radial_flux_out = (
        residual.integrated_radial_flux_by_axial_cell_and_face[axial_index][
          radial_index + 1
        ]
      )
      normalized_components = []
      for component, value in enumerate(cell_residual):
        absolute = abs(value)
        normalized = absolute / max(scales[component], 1.0e-30)
        normalized_components.append(normalized)
        integrated_cell_terms[component].append(value * volume)
        maximum_absolute[component] = max(
          maximum_absolute[component], absolute
        )
        if normalized > maximum_normalized[component]:
          maximum_normalized[component] = normalized
          peak_cells[component] = {
            'axial_cell_index': axial_index,
            'radial_cell_index': radial_index,
            'adjacent_to_inlet': axial_index == 0,
            'adjacent_to_outlet': (
              axial_index == len(residual.x_edges_m) - 2
            ),
            'adjacent_to_wall': radial_index == radial_count - 1,
            'residual': value,
            'normalization_scale': scales[component],
            'axial_flux_divergence_integral': axial_terms[component],
            'radial_flux_divergence_integral': radial_terms[component],
            'geometric_source_integral': source_terms[component],
            'axial_flux_in_integral': axial_flux_in[component],
            'axial_flux_out_integral': axial_flux_out[component],
            'radial_flux_in_integral': radial_flux_in[component],
            'radial_flux_out_integral': radial_flux_out[component],
            'residual_replayed_from_balance_terms': (
              axial_terms[component]
              + radial_terms[component]
              - source_terms[component]
            ) / volume,
          }
        ####
      ####
      normalized_row.append(tuple(normalized_components))
    ####
    normalized_residuals_by_cell.append(normalized_row)
  ####

  inlet = residual.integrated_inlet_flux_by_component
  outlet = residual.integrated_outlet_flux_by_component
  wall = residual.integrated_wall_numerical_flux_by_component
  boundary = residual.integrated_boundary_flux_by_component
  geometric = residual.integrated_geometric_source_by_component
  global_balance = residual.integrated_global_balance_by_component
  throat = residual.throat_boundary.integrated_flux_by_component
  boundary_by_component: dict[str, object] = {}
  closure_by_component: dict[str, object] = {}
  for component, name in enumerate(component_names):
    integrated_cell = fsum(integrated_cell_terms[component])
    expected_global = global_balance[component]
    denominator = max(
      abs(throat[component])
      + abs(boundary[component])
      + abs(geometric[component]),
      1.0e-30,
    )
    boundary_by_component[name] = {
      'inlet_flux': inlet[component],
      'outlet_flux': outlet[component],
      'wall_numerical_flux': wall[component],
      'net_boundary_flux': boundary[component],
      'geometric_source': geometric[component],
      'net_boundary_minus_source': expected_global,
      'relative_global_balance': abs(expected_global) / denominator,
    }
    closure_by_component[name] = {
      'volume_integral_of_cell_residual': integrated_cell,
      'boundary_minus_source_balance': expected_global,
      'absolute_difference': abs(integrated_cell - expected_global),
      'relative_difference': abs(integrated_cell - expected_global)
      / max(
        abs(integrated_cell),
        abs(expected_global),
        abs(throat[component]),
        1.0e-30,
      ),
    }
  ####

  axial_count = len(residual.x_edges_m) - 1
  axis_adjacent_patch = []
  for axial_index in range(max(0, axial_count - 4), axial_count):
    for radial_index in range(min(4, radial_count)):
      volume = residual.cell_volumes_m3_by_axial_radial_index[axial_index][
        radial_index
      ]
      axis_adjacent_patch.append({
        'axial_cell_index': axial_index,
        'axial_bounds_m': [
          residual.x_edges_m[axial_index],
          residual.x_edges_m[axial_index + 1],
        ],
        'radial_cell_index': radial_index,
        'radial_fraction_bounds': [
          residual.radial_face_fractions[radial_index],
          residual.radial_face_fractions[radial_index + 1],
        ],
        'residual_normalized_by_component': {
          name: normalized_residuals_by_cell[axial_index][radial_index][index]
          for index, name in enumerate(component_names)
        },
        'axial_flux_in_integral_by_component': {
          name: residual.integrated_axial_flux_by_face_and_radial_cell[
            axial_index
          ][radial_index][index]
          for index, name in enumerate(component_names)
        },
        'axial_flux_out_integral_by_component': {
          name: residual.integrated_axial_flux_by_face_and_radial_cell[
            axial_index + 1
          ][radial_index][index]
          for index, name in enumerate(component_names)
        },
        'radial_flux_in_integral_by_component': {
          name: residual.integrated_radial_flux_by_axial_cell_and_face[
            axial_index
          ][radial_index][index]
          for index, name in enumerate(component_names)
        },
        'radial_flux_out_integral_by_component': {
          name: residual.integrated_radial_flux_by_axial_cell_and_face[
            axial_index
          ][radial_index + 1][index]
          for index, name in enumerate(component_names)
        },
        'axial_flux_divergence_integral_by_component': {
          name: residual
          .cell_axial_flux_divergence_integral_by_axial_radial_index[
            axial_index
          ][radial_index][index]
          for index, name in enumerate(component_names)
        },
        'radial_flux_divergence_integral_by_component': {
          name: residual
          .cell_radial_flux_divergence_integral_by_axial_radial_index[
            axial_index
          ][radial_index][index]
          for index, name in enumerate(component_names)
        },
        'geometric_source_integral_by_component': {
          name: residual
          .cell_geometric_source_integral_by_axial_radial_index[
            axial_index
          ][radial_index][index]
          for index, name in enumerate(component_names)
        },
        'residual_replayed_from_balance_terms_by_component': {
          name: (
            residual
            .cell_axial_flux_divergence_integral_by_axial_radial_index[
              axial_index
            ][radial_index][index]
            + residual
            .cell_radial_flux_divergence_integral_by_axial_radial_index[
              axial_index
            ][radial_index][index]
            - residual
            .cell_geometric_source_integral_by_axial_radial_index[
              axial_index
            ][radial_index][index]
          ) / volume
          for index, name in enumerate(component_names)
        },
      })
    ####
  ####

  return {
    'component_order': component_names,
    'peak_cell_residuals': {
      name: {
        'maximum_absolute_residual': maximum_absolute[index],
        'maximum_normalized_residual': maximum_normalized[index],
        'peak_cell': peak_cells[index],
      }
      for index, name in enumerate(component_names)
    },
    'maximum_normalized_residual_replays_reported_field_metric': abs(
      max(maximum_normalized) - result.normalized_field_residual
    )
    <= max(1.0e-14, 2.0e-12 * result.normalized_field_residual),
    'near_exit_axis_adjacent_residual_patch': axis_adjacent_patch,
    'boundary_flux_by_component': boundary_by_component,
    'integrated_cell_to_boundary_closure_by_component': closure_by_component,
    'frozen_state_boundary_trace_counterfactuals': (
      _frozen_state_boundary_trace_counterfactuals(result)
    ),
  }
####


def _frozen_state_boundary_trace_counterfactuals(
  result: AxisymmetricNozzleEulerSolveResult,
) -> dict[str, object]:
  """Compare outlet/wall traces without changing the retained field."""

  request = result.request
  residual = result.final_residual
  if request.interior_reconstruction is not (
    AxisymmetricNozzleInteriorReconstruction.LOG_ENTROPY_PARAMETER_MINMOD
  ):
    return {'status': 'not-applicable-to-piecewise-constant-reconstruction'}
  ####

  gamma = request.gas.gamma
  radial_count = len(request.radial_face_fractions) - 1
  axial_count = len(request.x_edges_m) - 1
  radial_edges = residual.radial_face_edges_by_axial_station_m
  states = residual.conservative_states_by_axial_radial_cell
  reconstructions, limited_count = _build_entropy_parameter_reconstruction(
    throat_boundary=result.throat_boundary,
    x_edges=request.x_edges_m,
    radial_edges=radial_edges,
    states=states,
  )
  if limited_count != residual.positivity_limited_cell_count:
    raise ValueError('residual audit reconstruction does not replay limiter count')
  ####
  centers = _nozzle_cell_centroids(request.x_edges_m, radial_edges)
  throat_state = result.throat_boundary.conservative_states_by_annulus[0]
  throat_pressure = _state_thermodynamics(throat_state, gamma)[3]
  reference_entropy_parameter = throat_pressure / throat_state[0] ** gamma

  reconstructed_outlet_by_annulus: list[tuple[float, float, float, float]] = []
  cell_average_outlet_by_annulus: list[tuple[float, float, float, float]] = []
  for radial_index in range(radial_count):
    lower = radial_edges[-1][radial_index]
    upper = radial_edges[-1][radial_index + 1]
    weighted = [0.0, 0.0, 0.0, 0.0]
    weight_sum = 0.0
    for gauss_node in _GAUSS_NODES:
      radius = 0.5 * (lower + upper) + 0.5 * (upper - lower) * gauss_node
      reconstructed = _reconstructed_state(
        reconstructions[(axial_count - 1) * radial_count + radial_index],
        x_m=request.x_edges_m[-1],
        radius_m=radius,
        center_x_m=centers[-1][radial_index][0],
        center_radius_m=centers[-1][radial_index][1],
        gamma=gamma,
        reference_entropy_parameter=reference_entropy_parameter,
      )
      flux = _physical_normal_flux(reconstructed, gamma, 1.0, 0.0)[0]
      for component in range(4):
        weighted[component] += radius * flux[component]
      ####
      weight_sum += radius
    ####
    area = pi * (upper * upper - lower * lower)
    reconstructed_outlet_by_annulus.append(tuple(
      value / weight_sum * area for value in weighted
    ))  # type: ignore[arg-type]
    cell_average = states[(axial_count - 1) * radial_count + radial_index]
    cell_average_flux = _physical_normal_flux(
      cell_average, gamma, 1.0, 0.0
    )[0]
    cell_average_outlet_by_annulus.append(tuple(
      value * area for value in cell_average_flux
    ))  # type: ignore[arg-type]
  ####
  current_outlet_by_annulus = (
    cell_average_outlet_by_annulus
    if request.outlet_trace_policy is AxisymmetricNozzleOutletTracePolicy.CELL_AVERAGE
    else reconstructed_outlet_by_annulus
  )

  wall_panels = build_axisymmetric_nozzle_wall_panels(
    request.contour,
    x_stations_m=request.x_edges_m,
  )
  reconstructed_wall_by_panel: list[tuple[float, float, float, float]] = []
  reconstructed_wall_traction_by_panel: list[
    tuple[float, float, float, float]
  ] = []
  maximum_wall_normal_velocity_fraction = 0.0
  for axial_index, panel in enumerate(wall_panels):
    weighted_flux = [0.0, 0.0, 0.0, 0.0]
    weighted_traction = [0.0, 0.0, 0.0, 0.0]
    for gauss_node in _GAUSS_NODES:
      fraction = 0.5 * (1.0 + gauss_node)
      x = panel.x_start_m + fraction * panel.delta_x_m
      radius = panel.radius_start_m + fraction * panel.delta_radius_m
      wall_state = _reconstructed_state(
        reconstructions[axial_index * radial_count + radial_count - 1],
        x_m=x,
        radius_m=radius,
        center_x_m=centers[axial_index][radial_count - 1][0],
        center_radius_m=centers[axial_index][radial_count - 1][1],
        gamma=gamma,
        reference_entropy_parameter=reference_entropy_parameter,
      )
      state_thermo = _state_thermodynamics(wall_state, gamma)
      normal_velocity = (
        state_thermo[1] * panel.outward_normal[0]
        + state_thermo[2] * panel.outward_normal[1]
      )
      maximum_wall_normal_velocity_fraction = max(
        maximum_wall_normal_velocity_fraction,
        abs(normal_velocity) / state_thermo[4],
      )
      differential_area = (
        0.5 * panel.meridional_length_m * 2.0 * pi * radius
      )
      wall_flux = _rusanov_nozzle_slip_wall_flux(
        wall_state, gamma, panel.outward_normal
      )
      for component in range(4):
        weighted_flux[component] += wall_flux[component] * differential_area
        if component == 1:
          weighted_traction[component] += (
            state_thermo[3]
            * panel.outward_normal[0]
            * differential_area
          )
        elif component == 2:
          weighted_traction[component] += (
            state_thermo[3]
            * panel.outward_normal[1]
            * differential_area
          )
        ####
      ####
    ####
    reconstructed_wall_by_panel.append(tuple(weighted_flux))  # type: ignore[arg-type]
    reconstructed_wall_traction_by_panel.append(tuple(weighted_traction))  # type: ignore[arg-type]
  ####

  component_names = (
    'density_kg_m3_s',
    'axial_momentum_kg_m2_s2',
    'radial_momentum_kg_m2_s2',
    'total_energy_density_w_m3',
  )
  current_outlet = residual.integrated_outlet_flux_by_component
  current_wall = residual.integrated_wall_numerical_flux_by_component
  reconstructed_outlet = tuple(
    fsum(annulus[component] for annulus in reconstructed_outlet_by_annulus)
    for component in range(4)
  )
  cell_average_outlet = tuple(
    fsum(annulus[component] for annulus in cell_average_outlet_by_annulus)
    for component in range(4)
  )
  reconstructed_wall = tuple(
    fsum(panel[component] for panel in reconstructed_wall_by_panel)
    for component in range(4)
  )
  reconstructed_wall_traction = tuple(
    fsum(panel[component] for panel in reconstructed_wall_traction_by_panel)
    for component in range(4)
  )
  boundary = residual.integrated_boundary_flux_by_component
  geometric = residual.integrated_geometric_source_by_component
  throat = residual.throat_boundary.integrated_flux_by_component
  current_global = residual.integrated_global_balance_by_component
  counterfactuals: dict[str, object] = {}
  counterfactual_field_metrics: dict[str, object] = {}
  trace_cases = (
    (
      'reconstructed_wall_trace_only',
      current_outlet_by_annulus,
      reconstructed_wall_by_panel,
    ),
    (
      'cell_average_outlet_only',
      cell_average_outlet_by_annulus,
      list(residual.wall_numerical_flux_by_axial_cell),
    ),
    (
      'cell_average_outlet_and_reconstructed_wall',
      cell_average_outlet_by_annulus,
      reconstructed_wall_by_panel,
    ),
    (
      'pressure_traction_wall_only',
      current_outlet_by_annulus,
      reconstructed_wall_traction_by_panel,
    ),
  )

  def normalized_peak_after_flux_swap(
    replacement_outlet_by_annulus,
    replacement_wall_by_panel,
  ) -> tuple[float, dict[str, object] | None]:
    peak_value = 0.0
    peak_location = None
    for axial_index, row in enumerate(
      residual.cell_residuals_by_axial_radial_index
    ):
      dx = request.x_edges_m[axial_index + 1] - request.x_edges_m[axial_index]
      for radial_index, cell_residual in enumerate(row):
        flat_index = axial_index * radial_count + radial_index
        density, momentum_x, momentum_r, energy = states[flat_index]
        velocity_x = momentum_x / density
        velocity_r = momentum_r / density
        pressure = (gamma - 1.0) * (
          energy
          - 0.5 * (momentum_x * momentum_x + momentum_r * momentum_r) / density
        )
        sound_speed = sqrt(gamma * pressure / density)
        inner_width = (
          radial_edges[axial_index][radial_index + 1]
          - radial_edges[axial_index][radial_index]
        )
        outer_width = (
          radial_edges[axial_index + 1][radial_index + 1]
          - radial_edges[axial_index + 1][radial_index]
        )
        length = min(dx, 0.5 * (inner_width + outer_width))
        speed = abs(velocity_x) + abs(velocity_r) + sound_speed
        scales = (
          density * speed / length,
          density * speed * speed / length,
          density * speed * speed / length,
          density * speed * speed * speed / length,
        )
        volume = residual.cell_volumes_m3_by_axial_radial_index[axial_index][
          radial_index
        ]
        for component, current_value in enumerate(cell_residual):
          value = current_value
          if axial_index == axial_count - 1:
            value += (
              replacement_outlet_by_annulus[radial_index][component]
              - current_outlet_by_annulus[radial_index][component]
            ) / volume
          ####
          if radial_index == radial_count - 1:
            value += (
              replacement_wall_by_panel[axial_index][component]
              - residual.wall_numerical_flux_by_axial_cell[axial_index][component]
            ) / volume
          ####
          normalized = abs(value) / max(scales[component], 1.0e-30)
          if normalized > peak_value:
            peak_value = normalized
            peak_location = {
              'component': component_names[component],
              'axial_cell_index': axial_index,
              'radial_cell_index': radial_index,
            }
          ####
        ####
      ####
    ####
    return peak_value, peak_location
  ####

  for label, replacement_outlet_by_annulus, replacement_wall_by_panel in trace_cases:
    replacement_outlet = tuple(
      fsum(annulus[component] for annulus in replacement_outlet_by_annulus)
      for component in range(4)
    )
    replacement_wall = tuple(
      fsum(panel[component] for panel in replacement_wall_by_panel)
      for component in range(4)
    )
    values = {}
    for component, name in enumerate(component_names):
      changed_boundary = (
        boundary[component]
        - current_outlet[component]
        - current_wall[component]
        + replacement_outlet[component]
        + replacement_wall[component]
      )
      changed_global = changed_boundary - geometric[component]
      denominator = max(
        abs(throat[component])
        + abs(changed_boundary)
        + abs(geometric[component]),
        1.0e-30,
      )
      values[name] = {
        'net_global_balance': changed_global,
        'relative_global_balance': abs(changed_global) / denominator,
        'change_from_current_global_balance': (
          changed_global - current_global[component]
        ),
      }
    ####
    counterfactuals[label] = values
    field_peak, field_location = normalized_peak_after_flux_swap(
      replacement_outlet_by_annulus,
      replacement_wall_by_panel,
    )
    counterfactual_field_metrics[label] = {
      'normalized_field_residual': field_peak,
      'peak_cell': field_location,
    }
  ####

  return {
    'status': 'frozen-state-counterfactual-only',
    'solver_state_reoptimized': False,
    'positivity_limited_cell_count_replayed': limited_count,
    'maximum_reconstructed_wall_normal_velocity_fraction_of_sound': (
      maximum_wall_normal_velocity_fraction
    ),
    'current_solver_outlet_flux_by_component': dict(zip(component_names, current_outlet, strict=True)),
    'reconstructed_trace_outlet_flux_by_component': dict(zip(component_names, reconstructed_outlet, strict=True)),
    'cell_average_outlet_flux_by_component': dict(zip(component_names, cell_average_outlet, strict=True)),
    'current_solver_wall_flux_by_component': dict(zip(component_names, current_wall, strict=True)),
    'reconstructed_trace_wall_flux_by_component': dict(zip(component_names, reconstructed_wall, strict=True)),
    'reconstructed_pressure_traction_wall_flux_by_component': dict(zip(component_names, reconstructed_wall_traction, strict=True)),
    'counterfactual_global_balances': counterfactuals,
    'counterfactual_normalized_field_metrics': counterfactual_field_metrics,
    'claim_ceiling': 'diagnostic frozen-state boundary sensitivity; no re-solve or physical acceptance',
  }
####


def _axial_face_flux_physical_split(
  result: AxisymmetricNozzleEulerSolveResult,
  *,
  axial_face_indices: Sequence[int] | None = None,
  radial_cell_indices: Sequence[int] | None = None,
) -> dict[str, object]:
  """Split selected axial face fluxes into physical and Rusanov terms.

  The physical flux is split into conservative advection and pressure flux.
  Interior faces report the Rusanov jump term separately. Terms are integrated
  over the same annular face area and radius-weighted Gauss points as the
  solver, then checked against its retained numerical face flux.
  """

  request = result.request
  residual = result.final_residual
  axial_count = len(request.x_edges_m) - 1
  radial_count = len(request.radial_face_fractions) - 1
  faces = tuple(axial_face_indices) if axial_face_indices is not None else tuple(
    range(max(1, axial_count - 4), axial_count + 1)
  )
  radial_cells = (
    tuple(radial_cell_indices)
    if radial_cell_indices is not None
    else tuple(range(min(4, radial_count)))
  )
  if (
    any(isinstance(index, bool) or not isinstance(index, int) for index in faces)
    or any(index < 0 or index > axial_count for index in faces)
    or len(set(faces)) != len(faces)
  ):
    raise ValueError('axial face indices must be unique in-domain integers')
  ####
  if (
    any(
      isinstance(index, bool) or not isinstance(index, int)
      for index in radial_cells
    )
    or any(index < 0 or index >= radial_count for index in radial_cells)
    or len(set(radial_cells)) != len(radial_cells)
  ):
    raise ValueError('radial cell indices must be unique in-domain integers')
  ####

  gamma = request.gas.gamma
  states = residual.conservative_states_by_axial_radial_cell
  reconstruction = request.interior_reconstruction
  reconstructions = None
  centers = None
  reference_entropy_parameter = None
  if reconstruction is AxisymmetricNozzleInteriorReconstruction.LOG_ENTROPY_PARAMETER_MINMOD:
    reconstructions, limited_count = _build_entropy_parameter_reconstruction(
      throat_boundary=result.throat_boundary,
      x_edges=request.x_edges_m,
      radial_edges=residual.radial_face_edges_by_axial_station_m,
      states=states,
    )
    if limited_count != residual.positivity_limited_cell_count:
      raise ValueError('axial flux split reconstruction limiter does not replay')
    ####
    centers = _nozzle_cell_centroids(
      request.x_edges_m,
      residual.radial_face_edges_by_axial_station_m,
    )
    throat_state = result.throat_boundary.conservative_states_by_annulus[0]
    throat_pressure = _state_thermodynamics(throat_state, gamma)[3]
    reference_entropy_parameter = throat_pressure / throat_state[0] ** gamma
  ####

  def cell_trace(
    axial_index: int,
    radial_index: int,
    x_m: float,
    radius_m: float,
  ) -> tuple[float, float, float, float]:
    if reconstructions is None or centers is None or reference_entropy_parameter is None:
      return states[axial_index * radial_count + radial_index]
    ####
    return _reconstructed_state(
      reconstructions[axial_index * radial_count + radial_index],
      x_m=x_m,
      radius_m=radius_m,
      center_x_m=centers[axial_index][radial_index][0],
      center_radius_m=centers[axial_index][radial_index][1],
      gamma=gamma,
      reference_entropy_parameter=reference_entropy_parameter,
    )
  ####

  def physical_parts(
    state: Sequence[float],
  ) -> tuple[tuple[float, float, float, float], tuple[float, float, float, float], float]:
    conservative, velocity_x, _velocity_r, pressure, sound_speed, total_energy = (
      _state_thermodynamics(state, gamma)
    )
    density, momentum_x, momentum_r, _energy = conservative
    convective = (
      momentum_x,
      momentum_x * velocity_x,
      momentum_r * velocity_x,
      total_energy * velocity_x,
    )
    pressure_flux = (
      0.0,
      pressure,
      0.0,
      pressure * velocity_x,
    )
    speed = abs(velocity_x) + sound_speed
    return convective, pressure_flux, speed
  ####

  component_names = (
    'density_kg_m3_s',
    'axial_momentum_kg_m2_s2',
    'radial_momentum_kg_m2_s2',
    'total_energy_density_w_m3',
  )
  records = []
  radial_edges = residual.radial_face_edges_by_axial_station_m
  for face_index in faces:
    x_m = request.x_edges_m[face_index]
    for radial_index in radial_cells:
      lower = radial_edges[face_index][radial_index]
      upper = radial_edges[face_index][radial_index + 1]
      integrated_convective = [0.0] * 4
      integrated_pressure = [0.0] * 4
      integrated_dissipation = [0.0] * 4
      retained = residual.integrated_axial_flux_by_face_and_radial_cell[
        face_index
      ][radial_index]
      weight_sum = 0.0
      quadrature_samples = []
      for gauss_node in _GAUSS_NODES:
        fraction = 0.5 * (1.0 + gauss_node)
        radius = lower + fraction * (upper - lower)
        if face_index == 0:
          left_state = result.throat_boundary.conservative_states_by_annulus[
            radial_index
          ]
          right_state = None
          state = left_state
          left_convective, left_pressure, _speed = physical_parts(state)
          convective = left_convective
          pressure_flux = left_pressure
          dissipation = (0.0, 0.0, 0.0, 0.0)
          face_kind = 'sonic-throat-physical-flux'
        elif face_index == axial_count:
          left_state = cell_trace(
            axial_count - 1,
            radial_index,
            x_m,
            radius,
          ) if (
            request.outlet_trace_policy is AxisymmetricNozzleOutletTracePolicy.RECONSTRUCTED
            and reconstructions is not None
          ) else states[(axial_count - 1) * radial_count + radial_index]
          right_state = None
          convective, pressure_flux, _speed = physical_parts(left_state)
          dissipation = (0.0, 0.0, 0.0, 0.0)
          face_kind = 'supersonic-outlet-physical-flux'
        else:
          left_state = cell_trace(
            face_index - 1,
            radial_index,
            x_m,
            radius,
          ) if reconstructions is not None else states[
            (face_index - 1) * radial_count + radial_index
          ]
          right_state = cell_trace(
            face_index,
            radial_index,
            x_m,
            radius,
          ) if reconstructions is not None else states[
            face_index * radial_count + radial_index
          ]
          left_convective, left_pressure, left_speed = physical_parts(left_state)
          right_convective, right_pressure, right_speed = physical_parts(right_state)
          convective = tuple(
            0.5 * (left_convective[index] + right_convective[index])
            for index in range(4)
          )
          pressure_flux = tuple(
            0.5 * (left_pressure[index] + right_pressure[index])
            for index in range(4)
          )
          wave_speed = max(left_speed, right_speed)
          dissipation = tuple(
            -0.5
            * request.interior_rusanov_dissipation_scale
            * wave_speed
            * (right_state[index] - left_state[index])
            for index in range(4)
          )
          face_kind = 'interior-rusanov-flux'
        ####
        weight_sum += radius
        for component in range(4):
          integrated_convective[component] += radius * convective[component]
          integrated_pressure[component] += radius * pressure_flux[component]
          integrated_dissipation[component] += radius * dissipation[component]
        ####
        quadrature_samples.append({
          'radius_m': radius,
          'left_conservative_state': list(left_state),
          'right_conservative_state': (
            list(right_state) if right_state is not None else None
          ),
          'convective_flux_density': list(convective),
          'pressure_flux_density': list(pressure_flux),
          'rusanov_dissipation_flux_density': list(dissipation),
        })
      ####
      area = pi * (upper * upper - lower * lower)
      convective_integral = tuple(value / weight_sum * area for value in integrated_convective)
      pressure_integral = tuple(value / weight_sum * area for value in integrated_pressure)
      dissipation_integral = tuple(value / weight_sum * area for value in integrated_dissipation)
      recomposed = tuple(
        convective_integral[index]
        + pressure_integral[index]
        + dissipation_integral[index]
        for index in range(4)
      )
      records.append({
        'axial_face_index': face_index,
        'x_m': x_m,
        'radial_cell_index': radial_index,
        'radial_fraction_bounds': [
          request.radial_face_fractions[radial_index],
          request.radial_face_fractions[radial_index + 1],
        ],
        'face_kind': face_kind,
        'physical_convective_integral_by_component': dict(
          zip(component_names, convective_integral, strict=True)
        ),
        'physical_pressure_integral_by_component': dict(
          zip(component_names, pressure_integral, strict=True)
        ),
        'rusanov_dissipation_integral_by_component': dict(
          zip(component_names, dissipation_integral, strict=True)
        ),
        'recomposed_numerical_flux_integral_by_component': dict(
          zip(component_names, recomposed, strict=True)
        ),
        'retained_solver_flux_integral_by_component': dict(
          zip(component_names, retained, strict=True)
        ),
        'maximum_absolute_recomposition_difference': max(
          abs(recomposed[index] - retained[index]) for index in range(4)
        ),
        'maximum_relative_recomposition_difference': max(
          abs(recomposed[index] - retained[index])
          / max(abs(recomposed[index]), abs(retained[index]), 1.0e-300)
          for index in range(4)
        ),
        'quadrature_samples': quadrature_samples,
      })
    ####
  ####
  return {
    'model': 'axisymmetric-nozzle-axial-face-flux-split-v1',
    'integration': 'two-point-Gauss-with-radius-weight-over-annular-face-area',
    'numerical_flux_identity': 'physical convective + physical pressure + Rusanov dissipation',
    'component_order': component_names,
    'face_records': records,
  }
####


def _local_explicit_pseudotime_update_response(
  result: AxisymmetricNozzleEulerSolveResult,
  *,
  axial_cell_indices: Sequence[int],
  radial_cell_indices: Sequence[int],
  relaxation_factors: Sequence[float] = (1.0, 0.5, 0.25, 0.125, 0.0625),
) -> dict[str, object]:
  """Replay a local-explicit relaxation ladder from the terminal field.

  This is a terminal-state counterfactual, not an additional solver iteration
  on the returned result. It reports per-cell CFL steps, state increments
  attributed to each integrated balance term, and the full-field residual
  response for each uniformly scaled candidate update.
  """

  request = result.request
  residual = result.final_residual
  axial_count = len(request.x_edges_m) - 1
  radial_count = len(request.radial_face_fractions) - 1
  axial_cells = tuple(axial_cell_indices)
  radial_cells = tuple(radial_cell_indices)
  if (
    any(isinstance(index, bool) or not isinstance(index, int) for index in axial_cells)
    or any(index < 0 or index >= axial_count for index in axial_cells)
    or len(set(axial_cells)) != len(axial_cells)
  ):
    raise ValueError('axial cell indices must be unique in-domain integers')
  ####
  if (
    any(isinstance(index, bool) or not isinstance(index, int) for index in radial_cells)
    or any(index < 0 or index >= radial_count for index in radial_cells)
    or len(set(radial_cells)) != len(radial_cells)
  ):
    raise ValueError('radial cell indices must be unique in-domain integers')
  ####
  factors = tuple(relaxation_factors)
  if (
    not factors
    or any(
      isinstance(factor, bool)
      or not isinstance(factor, (int, float))
      or not isfinite(factor)
      or factor <= 0.0
      or factor > 1.0
      for factor in factors
    )
    or factors[0] != 1.0
    or any(left <= right for left, right in zip(factors, factors[1:]))
  ):
    raise ValueError(
      'relaxation factors must start at one and strictly decrease within (0, 1]'
    )
  ####

  component_names = (
    'density_kg_m3',
    'axial_momentum_kg_m2_s',
    'radial_momentum_kg_m2_s',
    'total_energy_density_j_m3',
  )
  flux_component_names = (
    'density_kg_m3_s',
    'axial_momentum_kg_m2_s2',
    'radial_momentum_kg_m2_s2',
    'total_energy_density_w_m3',
  )
  term_names = (
    'physical_convective_integral_by_component',
    'physical_pressure_integral_by_component',
    'rusanov_dissipation_integral_by_component',
  )
  face_split = _axial_face_flux_physical_split(
    result,
    axial_face_indices=tuple(
      sorted({face for i in axial_cells for face in (i, i + 1)})
    ),
    radial_cell_indices=radial_cells,
  )
  face_records = {
    (record['axial_face_index'], record['radial_cell_index']): record
    for record in face_split['face_records']
  }

  states = residual.conservative_states_by_axial_radial_cell
  candidate = list(states)
  step_data: dict[tuple[int, int], dict[str, object]] = {}
  wall_panels = build_axisymmetric_nozzle_wall_panels(
    request.contour,
    x_stations_m=request.x_edges_m,
  )
  radial_edges = residual.radial_face_edges_by_axial_station_m
  backtrack_count = 0
  minimum_accepted_factor = 1.0
  for i in range(axial_count):
    for j in range(radial_count):
      flat_index = i * radial_count + j
      state = states[flat_index]
      _conserved, velocity_x, velocity_r, _pressure, sound_speed, _energy = (
        _state_thermodynamics(state, request.gas.gamma)
      )
      volume = residual.cell_volumes_m3_by_axial_radial_index[i][j]
      left_area = pi * (
        radial_edges[i][j + 1] ** 2 - radial_edges[i][j] ** 2
      )
      right_area = pi * (
        radial_edges[i + 1][j + 1] ** 2
        - radial_edges[i + 1][j] ** 2
      )
      wave_sum = (left_area + right_area) * (
        abs(velocity_x) + sound_speed
      )
      for face_index in (j, j + 1):
        face_area, normal_x, normal_r = _radial_face_geometry(
          i=i,
          face_index=face_index,
          radial_count=radial_count,
          x_edges=request.x_edges_m,
          radial_edges=radial_edges,
          wall_panel=wall_panels[i],
        )
        normal_speed = (
          abs(velocity_x * normal_x + velocity_r * normal_r) + sound_speed
        )
        wave_sum += face_area * normal_speed
      ####
      dt = request.cfl_number * volume / max(wave_sum, 1.0e-30)
      residual_state = residual.cell_residuals_by_axial_radial_index[i][j]
      factor = 1.0
      accepted_state = None
      cell_backtracks = 0
      while factor >= 1.0e-8:
        trial = tuple(
          state[k] - factor * dt * residual_state[k]
          for k in range(4)
        )
        try:
          _state_thermodynamics(trial, request.gas.gamma)
        except ValueError:
          factor *= 0.5
          cell_backtracks += 1
          backtrack_count += 1
          continue
        ####
        accepted_state = trial
        break
      ####
      if accepted_state is None:
        raise ValueError(
          f'one-step local pseudo-time replay failed positivity at cell ({i},{j})'
        )
      ####
      candidate[flat_index] = accepted_state
      minimum_accepted_factor = min(minimum_accepted_factor, factor)
      step_data[i, j] = {
        'local_time_step_s': dt,
        'accepted_update_factor': factor,
        'positivity_backtrack_count': cell_backtracks,
      }
    ####
  ####

  full_step_states = tuple(candidate)
  candidate_states_by_factor = {}
  trial_residuals_by_factor = {}
  for relaxation_factor in factors:
    factor_states = tuple(
      tuple(
        original[component]
        + relaxation_factor * (full[component] - original[component])
        for component in range(4)
      )
      for original, full in zip(states, full_step_states, strict=True)
    )
    try:
      for state in factor_states:
        _state_thermodynamics(state, request.gas.gamma)
      ####
    except ValueError as error:
      raise ValueError(
        f'relaxation factor {relaxation_factor} produced a nonphysical state'
      ) from error
    ####
    candidate_states_by_factor[relaxation_factor] = factor_states
    trial_residuals_by_factor[relaxation_factor] = (
      evaluate_axisymmetric_nozzle_euler_residual(
        contour=request.contour,
        throat_boundary=result.throat_boundary,
        x_edges_m=request.x_edges_m,
        radial_face_fractions=request.radial_face_fractions,
        conservative_states_by_axial_radial_cell=factor_states,
        interior_rusanov_dissipation_scale=(
          request.interior_rusanov_dissipation_scale
        ),
        interior_reconstruction=request.interior_reconstruction,
        outlet_trace_policy=request.outlet_trace_policy,
        wall_trace_policy=request.wall_trace_policy,
      )
    )
  ####
  candidate_states = candidate_states_by_factor[1.0]
  trial_residual = trial_residuals_by_factor[1.0]

  def normalization_scales(
    i: int,
    j: int,
    state: Sequence[float],
  ) -> tuple[float, float, float, float]:
    _conserved, velocity_x, velocity_r, _pressure, sound_speed, _energy = (
      _state_thermodynamics(state, request.gas.gamma)
    )
    inner_width = radial_edges[i][j + 1] - radial_edges[i][j]
    outer_width = radial_edges[i + 1][j + 1] - radial_edges[i + 1][j]
    length = min(
      request.x_edges_m[i + 1] - request.x_edges_m[i],
      0.5 * (inner_width + outer_width),
    )
    speed = abs(velocity_x) + abs(velocity_r) + sound_speed
    density = state[0]
    return (
      density * speed / length,
      density * speed * speed / length,
      density * speed * speed / length,
      density * speed * speed * speed / length,
    )
  ####

  cell_records = []
  maximum_update_replay_difference = 0.0
  maximum_update_replay_relative_difference = 0.0
  maximum_axial_flux_split_replay_relative_difference = 0.0
  for i in axial_cells:
    for j in radial_cells:
      flat_index = i * radial_count + j
      old_state = states[flat_index]
      new_state = candidate_states[flat_index]
      volume = residual.cell_volumes_m3_by_axial_radial_index[i][j]
      data = step_data[i, j]
      dt = data['local_time_step_s']
      factor = data['accepted_update_factor']
      axial_divergence_by_term = {}
      for term_name in term_names:
        face_in = face_records[i, j][term_name]
        face_out = face_records[i + 1, j][term_name]
        axial_divergence_by_term[term_name] = tuple(
          face_out[flux_component_names[k]] - face_in[flux_component_names[k]]
          for k in range(4)
        )
      ####
      axial_divergence = tuple(
        sum(axial_divergence_by_term[name][k] for name in term_names)
        for k in range(4)
      )
      retained_axial_divergence = (
        residual.cell_axial_flux_divergence_integral_by_axial_radial_index[i][j]
      )
      split_error = max(
        abs(axial_divergence[k] - retained_axial_divergence[k])
        / max(abs(axial_divergence[k]), abs(retained_axial_divergence[k]), 1.0e-300)
        for k in range(4)
      )
      maximum_axial_flux_split_replay_relative_difference = max(
        maximum_axial_flux_split_replay_relative_difference,
        split_error,
      )
      radial_divergence = (
        residual.cell_radial_flux_divergence_integral_by_axial_radial_index[i][j]
      )
      geometric_source = (
        residual.cell_geometric_source_integral_by_axial_radial_index[i][j]
      )
      update_by_term = {
        name: tuple(
          -factor * dt * axial_divergence_by_term[name][k] / volume
          for k in range(4)
        )
        for name in term_names
      }
      update_by_term['radial_flux_divergence_integral_by_component'] = tuple(
        -factor * dt * radial_divergence[k] / volume for k in range(4)
      )
      update_by_term['geometric_source_addback_by_component'] = tuple(
        factor * dt * geometric_source[k] / volume for k in range(4)
      )
      replayed_update = tuple(
        sum(update_by_term[name][k] for name in update_by_term)
        for k in range(4)
      )
      actual_update = tuple(new_state[k] - old_state[k] for k in range(4))
      update_error = max(
        abs(replayed_update[k] - actual_update[k])
        for k in range(4)
      )
      relative_update_error = max(
        abs(replayed_update[k] - actual_update[k])
        / max(abs(replayed_update[k]), abs(actual_update[k]), 1.0e-300)
        for k in range(4)
      )
      maximum_update_replay_difference = max(
        maximum_update_replay_difference,
        update_error,
      )
      maximum_update_replay_relative_difference = max(
        maximum_update_replay_relative_difference,
        relative_update_error,
      )
      old_residual = residual.cell_residuals_by_axial_radial_index[i][j]
      new_residual = trial_residual.cell_residuals_by_axial_radial_index[i][j]
      old_scales = normalization_scales(i, j, old_state)
      new_scales = normalization_scales(i, j, new_state)
      relaxation_responses = []
      for relaxation_factor in factors:
        factor_state = candidate_states_by_factor[relaxation_factor][flat_index]
        factor_residual = (
          trial_residuals_by_factor[relaxation_factor]
          .cell_residuals_by_axial_radial_index[i][j]
        )
        factor_scales = normalization_scales(i, j, factor_state)
        factor_increment = tuple(
          factor_state[k] - old_state[k] for k in range(4)
        )
        relaxation_responses.append({
          'factor': relaxation_factor,
          'state_increment_by_component': dict(
            zip(component_names, factor_increment, strict=True)
          ),
          'normalized_residual_after_by_component': {
            name: abs(factor_residual[k]) / max(factor_scales[k], 1.0e-30)
            for k, name in enumerate(component_names)
          },
        })
      ####
      cell_records.append({
        'axial_cell_index': i,
        'radial_cell_index': j,
        **data,
        'axial_flux_divergence_integral_by_term_and_component': {
          name: dict(zip(component_names, values, strict=True))
          for name, values in axial_divergence_by_term.items()
        },
        'axial_flux_split_replay_maximum_relative_difference': split_error,
        'local_update_by_balance_term_and_component': {
          name: dict(zip(component_names, values, strict=True))
          for name, values in update_by_term.items()
        },
        'local_state_increment_by_component': dict(
          zip(component_names, actual_update, strict=True)
        ),
        'local_update_replay_maximum_absolute_difference': update_error,
        'local_update_replay_maximum_relative_difference': relative_update_error,
        'normalized_residual_before_by_component': {
          name: abs(old_residual[k]) / max(old_scales[k], 1.0e-30)
          for k, name in enumerate(component_names)
        },
        'normalized_residual_after_by_component': {
          name: abs(new_residual[k]) / max(new_scales[k], 1.0e-30)
          for k, name in enumerate(component_names)
        },
        'relaxation_factor_responses': relaxation_responses,
      })
    ####
  ####

  global_response_ladder = []
  for relaxation_factor in factors:
    factor_residual = trial_residuals_by_factor[relaxation_factor]
    field_residual = _normalized_nozzle_residual(factor_residual)
    balance_residual = factor_residual.global_balance_relative_to_throat
    global_response_ladder.append({
      'factor': relaxation_factor,
      'global_metrics': {
        'normalized_field_residual': field_residual,
        'global_balance_relative_residual': balance_residual,
      },
      'relative_change_from_terminal_field': {
        'normalized_field_residual': (
          field_residual / result.normalized_field_residual - 1.0
        ),
        'global_balance_relative_residual': (
          balance_residual / result.global_balance_relative_residual - 1.0
        ),
      },
    })
  ####

  return {
    'model': 'axisymmetric-nozzle-terminal-local-step-response-v1',
    'state_relation': 'uniform relaxation factors applied to one local-explicit pseudo-time update from the retained terminal field',
    'solver_state_advanced': False,
    'terminal_solution_fingerprint': result.solution_fingerprint,
    'evaluated_relaxation_factors': factors,
    'one_step_positivity_backtrack_count': backtrack_count,
    'minimum_accepted_update_factor': minimum_accepted_factor,
    'maximum_update_replay_absolute_difference': maximum_update_replay_difference,
    'maximum_update_replay_relative_difference': (
      maximum_update_replay_relative_difference
    ),
    'maximum_axial_flux_split_replay_relative_difference_over_patch': (
      maximum_axial_flux_split_replay_relative_difference
    ),
    'global_metrics_before': {
      'normalized_field_residual': result.normalized_field_residual,
      'global_balance_relative_residual': result.global_balance_relative_residual,
    },
    'global_metrics_after_one_local_step': {
      'normalized_field_residual': _normalized_nozzle_residual(trial_residual),
      'global_balance_relative_residual': (
        trial_residual.global_balance_relative_to_throat
      ),
    },
    'global_response_ladder': global_response_ladder,
    'cell_records': cell_records,
  }
####


def _terminal_patch_newton_response(
  result: AxisymmetricNozzleEulerSolveResult,
  *,
  axial_cell_indices: Sequence[int],
  radial_cell_indices: Sequence[int],
  finite_difference_relative_step: float = 1.0e-6,
  relaxation_factors: Sequence[float] = (1.0, 0.5, 0.25, 0.125, 0.0625),
) -> dict[str, object]:
  """Probe a finite-difference Newton correction on a selected residual patch.

  The correction solves the patch cell-residual equations while holding all
  other cell states fixed. It is a frozen-state research counterfactual, not a
  solver update or a physical-acceptance result. Full-field residual and
  global-balance metrics are recomputed for every relaxed candidate.
  """

  request = result.request
  base_residual = result.final_residual
  axial_count = len(request.x_edges_m) - 1
  radial_count = len(request.radial_face_fractions) - 1
  axial_cells = tuple(axial_cell_indices)
  radial_cells = tuple(radial_cell_indices)
  if (
    any(isinstance(index, bool) or not isinstance(index, int) for index in axial_cells)
    or any(index < 0 or index >= axial_count for index in axial_cells)
    or not axial_cells
    or len(set(axial_cells)) != len(axial_cells)
  ):
    raise ValueError('axial cell indices must be unique nonempty in-domain integers')
  ####
  if (
    any(isinstance(index, bool) or not isinstance(index, int) for index in radial_cells)
    or any(index < 0 or index >= radial_count for index in radial_cells)
    or not radial_cells
    or len(set(radial_cells)) != len(radial_cells)
  ):
    raise ValueError('radial cell indices must be unique nonempty in-domain integers')
  ####
  if (
    isinstance(finite_difference_relative_step, bool)
    or not isinstance(finite_difference_relative_step, (int, float))
    or not isfinite(finite_difference_relative_step)
    or finite_difference_relative_step <= 0.0
  ):
    raise ValueError('finite-difference relative step must be finite and positive')
  ####
  factors = tuple(relaxation_factors)
  if (
    not factors
    or any(
      isinstance(factor, bool)
      or not isinstance(factor, (int, float))
      or not isfinite(factor)
      or factor <= 0.0
      or factor > 1.0
      for factor in factors
    )
    or factors[0] != 1.0
    or any(left <= right for left, right in zip(factors, factors[1:]))
  ):
    raise ValueError(
      'correction relaxation factors must start at one and strictly decrease within (0, 1]'
    )
  ####

  cells = tuple((i, j) for i in axial_cells for j in radial_cells)
  states = base_residual.conservative_states_by_axial_radial_cell
  radial_edges = base_residual.radial_face_edges_by_axial_station_m
  component_names = (
    'density_kg_m3',
    'axial_momentum_kg_m2_s',
    'radial_momentum_kg_m2_s',
    'total_energy_density_j_m3',
  )

  def cell_scales(i: int, j: int, state: Sequence[float]):
    _conserved, velocity_x, velocity_r, _pressure, sound_speed, _energy = (
      _state_thermodynamics(state, request.gas.gamma)
    )
    dx = request.x_edges_m[i + 1] - request.x_edges_m[i]
    inner_width = radial_edges[i][j + 1] - radial_edges[i][j]
    outer_width = radial_edges[i + 1][j + 1] - radial_edges[i + 1][j]
    length = min(dx, 0.5 * (inner_width + outer_width))
    speed = abs(velocity_x) + abs(velocity_r) + sound_speed
    density = state[0]
    return (
      density * speed / length,
      density * speed * speed / length,
      density * speed * speed / length,
      density * speed * speed * speed / length,
    )
  ####

  row_scales = tuple(
    cell_scales(i, j, states[i * radial_count + j])
    for i, j in cells
  )

  def normalized_patch_vector(residual):
    return np.asarray([
      residual.cell_residuals_by_axial_radial_index[i][j][component]
      / max(row_scales[cell_index][component], 1.0e-30)
      for cell_index, (i, j) in enumerate(cells)
      for component in range(4)
    ], dtype=float)
  ####

  def field_residual_peak(residual):
    peak = None
    for i, row in enumerate(residual.cell_residuals_by_axial_radial_index):
      for j, cell_residual in enumerate(row):
        state = residual.conservative_states_by_axial_radial_cell[
          i * radial_count + j
        ]
        scales = cell_scales(i, j, state)
        for component, value in enumerate(cell_residual):
          normalized = abs(value) / max(scales[component], 1.0e-30)
          if peak is None or normalized > peak['value']:
            peak = {
              'value': normalized,
              'axial_cell_index': i,
              'radial_cell_index': j,
              'component': component_names[component],
              'signed_residual': value,
            }
          ####
        ####
      ####
    ####
    assert peak is not None
    return peak
  ####

  base_patch_vector = normalized_patch_vector(base_residual)
  variable_slots = tuple(
    (i * radial_count + j, component)
    for i, j in cells
    for component in range(4)
  )
  variable_scales = tuple(
    max(abs(states[flat_index][component]), 1.0)
    for flat_index, component in variable_slots
  )
  dimension = len(variable_slots)
  jacobian = np.empty((dimension, dimension), dtype=float)
  finite_difference_steps = []

  for column, ((flat_index, component), variable_scale) in enumerate(
    zip(variable_slots, variable_scales, strict=True)
  ):
    relative_step = float(finite_difference_relative_step)
    for _ in range(12):
      delta = relative_step * variable_scale
      plus_states = list(states)
      minus_states = list(states)
      plus_state = list(states[flat_index])
      minus_state = list(states[flat_index])
      plus_state[component] += delta
      minus_state[component] -= delta
      try:
        _state_thermodynamics(plus_state, request.gas.gamma)
        _state_thermodynamics(minus_state, request.gas.gamma)
      except ValueError:
        relative_step *= 0.5
        continue
      ####
      plus_states[flat_index] = tuple(plus_state)
      minus_states[flat_index] = tuple(minus_state)
      plus_residual = evaluate_axisymmetric_nozzle_euler_residual(
        contour=request.contour,
        throat_boundary=result.throat_boundary,
        x_edges_m=request.x_edges_m,
        radial_face_fractions=request.radial_face_fractions,
        conservative_states_by_axial_radial_cell=tuple(plus_states),
        interior_rusanov_dissipation_scale=(
          request.interior_rusanov_dissipation_scale
        ),
        interior_reconstruction=request.interior_reconstruction,
        outlet_trace_policy=request.outlet_trace_policy,
        wall_trace_policy=request.wall_trace_policy,
      )
      minus_residual = evaluate_axisymmetric_nozzle_euler_residual(
        contour=request.contour,
        throat_boundary=result.throat_boundary,
        x_edges_m=request.x_edges_m,
        radial_face_fractions=request.radial_face_fractions,
        conservative_states_by_axial_radial_cell=tuple(minus_states),
        interior_rusanov_dissipation_scale=(
          request.interior_rusanov_dissipation_scale
        ),
        interior_reconstruction=request.interior_reconstruction,
        outlet_trace_policy=request.outlet_trace_policy,
        wall_trace_policy=request.wall_trace_policy,
      )
      jacobian[:, column] = (
        normalized_patch_vector(plus_residual)
        - normalized_patch_vector(minus_residual)
      ) / (2.0 * relative_step)
      finite_difference_steps.append(relative_step)
      break
    else:
      raise ValueError(
        f'no physical central-difference step for patch variable {column}'
      )
    ####
  ####

  correction_scaled, _least_squares_residual, rank, singular_values = (
    np.linalg.lstsq(jacobian, -base_patch_vector, rcond=1.0e-12)
  )
  condition_number = (
    float(singular_values[0] / singular_values[-1])
    if len(singular_values) and singular_values[-1] > 0.0
    else None
  )
  correction_by_cell = {}
  for cell_index, (i, j) in enumerate(cells):
    start = cell_index * 4
    correction_by_cell[f'{i},{j}'] = {
      component_names[component]: {
        'conservative_state_increment': float(
          correction_scaled[start + component]
          * variable_scales[start + component]
        ),
        'scaled_increment': float(correction_scaled[start + component]),
      }
      for component in range(4)
    }
  ####

  baseline_field = _normalized_nozzle_residual(base_residual)
  baseline_balance = base_residual.global_balance_relative_to_throat
  baseline_field_merit = baseline_field / request.normalized_field_tolerance
  baseline_balance_merit = baseline_balance / request.global_balance_tolerance
  baseline_max_merit = max(baseline_field_merit, baseline_balance_merit)
  baseline_l2_merit = sqrt(
    baseline_field_merit * baseline_field_merit
    + baseline_balance_merit * baseline_balance_merit
  )
  factor_records = []
  for factor in factors:
    candidate = list(states)
    for slot, (flat_index, component) in enumerate(variable_slots):
      state = list(candidate[flat_index])
      state[component] += (
        factor * correction_scaled[slot] * variable_scales[slot]
      )
      candidate[flat_index] = tuple(state)
    ####
    try:
      for i, j in cells:
        _state_thermodynamics(candidate[i * radial_count + j], request.gas.gamma)
      ####
    except ValueError:
      factor_records.append({'factor': factor, 'status': 'nonphysical-candidate'})
      continue
    ####
    trial = evaluate_axisymmetric_nozzle_euler_residual(
      contour=request.contour,
      throat_boundary=result.throat_boundary,
      x_edges_m=request.x_edges_m,
      radial_face_fractions=request.radial_face_fractions,
      conservative_states_by_axial_radial_cell=tuple(candidate),
      interior_rusanov_dissipation_scale=(
        request.interior_rusanov_dissipation_scale
      ),
      interior_reconstruction=request.interior_reconstruction,
      outlet_trace_policy=request.outlet_trace_policy,
      wall_trace_policy=request.wall_trace_policy,
    )
    patch_vector = normalized_patch_vector(trial)
    field_metric = _normalized_nozzle_residual(trial)
    balance_metric = trial.global_balance_relative_to_throat
    field_merit = field_metric / request.normalized_field_tolerance
    balance_merit = balance_metric / request.global_balance_tolerance
    max_merit = max(field_merit, balance_merit)
    l2_merit = sqrt(field_merit * field_merit + balance_merit * balance_merit)
    factor_records.append({
      'factor': factor,
      'status': 'physical-candidate',
      'patch_maximum_normalized_residual': float(np.max(np.abs(patch_vector))),
      'patch_l2_normalized_residual': float(np.linalg.norm(patch_vector)),
      'normalized_field_residual': field_metric,
      'field_residual_peak': field_residual_peak(trial),
      'global_balance_relative_residual': balance_metric,
      'global_max_merit': max_merit,
      'global_l2_merit': l2_merit,
      'relative_change_from_terminal_merit': {
        'global_max_merit': max_merit / baseline_max_merit - 1.0,
        'global_l2_merit': l2_merit / baseline_l2_merit - 1.0,
      },
      'relative_change_from_terminal_field': {
        'normalized_field_residual': field_metric / baseline_field - 1.0,
        'global_balance_relative_residual': balance_metric / baseline_balance - 1.0,
      },
    })
  ####

  return {
    'model': 'axisymmetric-nozzle-terminal-patch-newton-counterfactual-v1',
    'state_relation': 'central-finite-difference Jacobian of the selected normalized cell-residual patch; all other cell states held fixed',
    'solver_state_advanced': False,
    'terminal_solution_fingerprint': result.solution_fingerprint,
    'target_cells_axial_major': [list(cell) for cell in cells],
    'finite_difference_relative_step': float(finite_difference_relative_step),
    'finite_difference_step_minimum': min(finite_difference_steps),
    'finite_difference_step_maximum': max(finite_difference_steps),
    'finite_difference_evaluator_count': 2 * dimension,
    'jacobian_dimension': dimension,
    'jacobian_numerical_rank': int(rank),
    'jacobian_condition_number': condition_number,
    'relative_correction_rms': float(
      np.linalg.norm(correction_scaled) / sqrt(dimension)
    ),
    'correction_by_cell': correction_by_cell,
    'global_metrics_before': {
      'normalized_field_residual': baseline_field,
      'field_residual_peak': field_residual_peak(base_residual),
      'global_balance_relative_residual': baseline_balance,
      'global_max_merit': baseline_max_merit,
      'global_l2_merit': baseline_l2_merit,
    },
    'strict_global_descent_factor_found': any(
      item.get('status') == 'physical-candidate'
      and item['normalized_field_residual'] < baseline_field
      and item['global_balance_relative_residual'] < baseline_balance
      for item in factor_records
    ),
    'global_max_merit_descent_factor_found': any(
      item.get('status') == 'physical-candidate'
      and item['global_max_merit'] < baseline_max_merit
      for item in factor_records
    ),
    'global_l2_merit_descent_factor_found': any(
      item.get('status') == 'physical-candidate'
      and item['global_l2_merit'] < baseline_l2_merit
      for item in factor_records
    ),
    'relaxed_correction_responses': factor_records,
    'source_output_match_verified': False,
    'global_coupling_verified': False,
    'production_claim_allowed': False,
  }
####


def _convergence_history_summary(
  result: AxisymmetricNozzleEulerSolveResult,
  *,
  maximum_points: int = 65,
) -> dict[str, object]:
  """Retain a bounded, component-wise view of pseudo-time convergence."""

  histories = {
    'normalized_field_residual': result.normalized_field_residual_history,
    'global_balance_relative_residual': (
      result.global_balance_relative_residual_history
    ),
    'combined_residual': result.residual_history,
  }
  expected_count = result.iteration_count + 1
  if any(len(values) != expected_count for values in histories.values()):
    raise ValueError('solver residual histories must align with iteration count')
  ####
  if maximum_points < 2:
    raise ValueError('maximum_points must be at least two')
  ####

  if expected_count <= maximum_points:
    sample_indices = tuple(range(expected_count))
  else:
    sample_indices = tuple(
      index * (expected_count - 1) // (maximum_points - 1)
      for index in range(maximum_points)
    )
  ####

  minimums = {
    name: {
      'iteration': min(range(len(values)), key=values.__getitem__),
      'value': min(values),
    }
    for name, values in histories.items()
  }
  return {
    'metric_definition': (
      'combined_residual = max(normalized_field_residual, '
      'global_balance_relative_residual)'
    ),
    'thresholds': {
      'normalized_field_residual': result.request.normalized_field_tolerance,
      'global_balance_relative_residual': result.request.global_balance_tolerance,
    },
    'iteration_count': result.iteration_count,
    'sampled_point_count': len(sample_indices),
    'sampling_policy': 'uniform iteration indices including first and last',
    'initial': {name: values[0] for name, values in histories.items()},
    'final': {name: values[-1] for name, values in histories.items()},
    'minimum': minimums,
    'sampled_points': [
      {
        'iteration': index,
        **{name: values[index] for name, values in histories.items()},
      }
      for index in sample_indices
    ],
  }
####


def _wall_frustum_relative_difference(
  *,
  source_x_m: Sequence[float],
  source_wall_radii_m: Sequence[float],
  target_x_edges_m: Sequence[float],
  target_wall_radii_m_by_edge: Sequence[float],
) -> float:
  """Bound the difference between source wall and solver frustum segments."""

  source_x = np.asarray(source_x_m, dtype=float)
  source_wall = np.asarray(source_wall_radii_m, dtype=float)
  target_x = np.asarray(target_x_edges_m, dtype=float)
  target_wall = np.asarray(target_wall_radii_m_by_edge, dtype=float)
  if source_x.shape != source_wall.shape:
    raise ValueError('source wall radii must align with source axial nodes')
  ####
  if target_x.shape != target_wall.shape:
    raise ValueError('target wall radii must align with target axial edges')
  ####
  if target_x[0] < source_x[0] or target_x[-1] > source_x[-1]:
    raise ValueError('target wall must lie inside the source grid')
  ####

  maximum_relative_difference = 0.0
  for index in range(len(target_x) - 1):
    x0 = target_x[index]
    x1 = target_x[index + 1]
    samples = np.concatenate((
      np.asarray((x0,)),
      source_x[(source_x > x0) & (source_x < x1)],
      np.asarray((x1,)),
    ))
    fraction = (samples - x0) / (x1 - x0)
    frustum_wall = target_wall[index] + fraction * (
      target_wall[index + 1] - target_wall[index]
    )
    source_wall_at_samples = np.interp(samples, source_x, source_wall)
    maximum_relative_difference = max(
      maximum_relative_difference,
      float(np.max(np.abs(frustum_wall - source_wall_at_samples)
                   / source_wall_at_samples)),
    )
  ####
  return maximum_relative_difference
####


def run_comparison(
  axial_cells: int,
  radial_cells: int,
  *,
  interior_reconstruction: AxisymmetricNozzleInteriorReconstruction | str = (
    AxisymmetricNozzleInteriorReconstruction.PIECEWISE_CONSTANT
  ),
  reference_metadata_path: Path = _METADATA_PATH,
  reference_arrays_path: Path | None = None,
  cfl_number: float = 0.4,
  max_iterations: int = 20_000,
  pseudo_time_update: AxisymmetricNozzlePseudoTimeUpdate | str = (
    AxisymmetricNozzlePseudoTimeUpdate.LOCAL_EXPLICIT
  ),
  outlet_trace_policy: AxisymmetricNozzleOutletTracePolicy | str = (
    AxisymmetricNozzleOutletTracePolicy.RECONSTRUCTED
  ),
  wall_trace_policy: AxisymmetricNozzleWallTracePolicy | str = (
    AxisymmetricNozzleWallTracePolicy.CELL_AVERAGE
  ),
) -> dict[str, object]:
  metadata = json.loads(reference_metadata_path.read_text())
  fixture = metadata['fixture_artifact']
  arrays_path = reference_arrays_path or (
    reference_metadata_path.parent / fixture['filename']
  )
  payload = arrays_path.read_bytes()
  if len(payload) != fixture['bytes']:
    raise ValueError('NASA WIND fixture byte count differs from its metadata')
  ####
  if hashlib.sha256(payload).hexdigest() != fixture['sha256']:
    raise ValueError('NASA WIND fixture digest differs from its metadata')
  ####

  with np.load(arrays_path) as source:
    x_inches = source['x_inches']
    radius_inches = source['radius_inches']
    density = source['density_kg_m3']
    momentum_x = source['momentum_x_kg_m2_s']
    momentum_r = source['momentum_r_kg_m2_s']
    momentum_theta = source['momentum_theta_kg_m2_s']
    total_energy = source['total_energy_density_j_m3']
  ####

  source_wall = radius_inches[-1, :]
  eta_nodes = radius_inches / source_wall[np.newaxis, :]
  # The local nozzle Euler model has no swirl equation. Remove the extremely
  # small NASA swirl kinetic term while projecting the source to its four-state
  # conservative system, and report the bound on that projection below.
  projected_energy = total_energy - 0.5 * momentum_theta**2 / density
  source_states = np.stack((density, momentum_x, momentum_r, projected_energy))
  source_x_m = x_inches * _INCH_M

  case_id = metadata['case_id']
  contour = _make_contour(case_id)
  x_edges_inches = tuple(
    5.0 + 5.0 * index / axial_cells for index in range(axial_cells + 1)
  )
  x_edges_m = tuple(x_in * _INCH_M for x_in in x_edges_inches)
  radial_fractions = tuple(index / radial_cells for index in range(radial_cells + 1))
  total_pressure_Pa = (
    float(metadata['conditions']['plenum_total_pressure_psi']) * _PSI_PA
  )
  total_temperature_K = (
    float(metadata['conditions']['plenum_total_temperature_rankine']) * 5.0 / 9.0
  )
  gas = CaloricallyPerfectGas.dry_air(
    gamma=float(metadata['conditions']['specific_heat_ratio'])
  )
  request = AxisymmetricNozzleEulerSolveRequest(
    contour=contour,
    gas=gas,
    total_pressure_Pa=total_pressure_Pa,
    total_temperature_K=total_temperature_K,
    x_edges_m=x_edges_m,
    radial_face_fractions=radial_fractions,
    cfl_number=cfl_number,
    max_iterations=max_iterations,
    normalized_field_tolerance=1.0e-5,
    global_balance_tolerance=1.0e-5,
    interior_reconstruction=interior_reconstruction,
    pseudo_time_update=pseudo_time_update,
    outlet_trace_policy=outlet_trace_policy,
    wall_trace_policy=wall_trace_policy,
  )
  result = solve_axisymmetric_nozzle_euler(request)
  wall_radii = tuple(
    contour.sample(x).wall_radius_m for x in request.x_edges_m
  )
  wall_geometry_difference = _wall_frustum_relative_difference(
    source_x_m=source_x_m,
    source_wall_radii_m=source_wall * _INCH_M,
    target_x_edges_m=request.x_edges_m,
    target_wall_radii_m_by_edge=wall_radii,
  )
  reference_states, remap_volumes = volume_average_mapped_field(
    source_x_m=source_x_m,
    source_eta_by_radial_axial_node=eta_nodes,
    source_states_by_component_radial_axial_node=source_states,
    target_x_edges_m=request.x_edges_m,
    target_wall_radii_m_by_edge=wall_radii,
    target_radial_face_fractions=request.radial_face_fractions,
  )
  solver_volumes = np.asarray(
    result.final_residual.cell_volumes_m3_by_axial_radial_index,
    dtype=float,
  )
  if not np.allclose(remap_volumes, solver_volumes, rtol=2.0e-14, atol=0.0):
    raise ValueError('reference remap cell volumes differ from solver volumes')
  ####
  model_states = np.asarray(
    result.final_residual.conservative_states_by_axial_radial_cell,
    dtype=float,
  ).reshape(axial_cells, radial_cells, 4)

  gamma = gas.gamma

  def pressure_and_mach(states: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    rho = states[..., 0]
    mx = states[..., 1]
    mr = states[..., 2]
    energy = states[..., 3]
    pressure = (gamma - 1.0) * (
      energy - 0.5 * (mx * mx + mr * mr) / rho
    )
    speed = np.sqrt(mx * mx + mr * mr) / rho
    sound = np.sqrt(gamma * pressure / rho)
    return pressure, speed / sound
  ####

  model_pressure, model_mach = pressure_and_mach(model_states)
  reference_pressure, reference_mach = pressure_and_mach(reference_states)
  conservative_names = (
    'density_kg_m3',
    'axial_momentum_kg_m2_s',
    'radial_momentum_kg_m2_s',
    'total_energy_density_j_m3',
  )
  conservative_metrics = {
    name: _field_metrics(
      model_states[..., index],
      reference_states[..., index],
      solver_volumes,
    )
    for index, name in enumerate(conservative_names)
  }
  return {
    'model': 'research-axisymmetric-nozzle-wind-cell-comparison-v1',
    'reference_case_id': case_id,
    'reference_study_url': metadata['source']['study_url'],
    'reference_solution_sha256': metadata['source']['solution_sha256'],
    'reference_fixture_sha256': fixture['sha256'],
    'reference_grid_dimensions_i_j': metadata['source_format']['grid_dimensions_i_j'],
    'reference_support': 'node-centered state interpolated and volume-averaged to solver frusta',
    'solver_controls': {
      'cfl_number': request.cfl_number,
      'max_iterations': request.max_iterations,
      'normalized_field_tolerance': request.normalized_field_tolerance,
      'global_balance_tolerance': request.global_balance_tolerance,
      'pseudo_time_update': request.pseudo_time_update.value,
      'outlet_trace_policy': request.outlet_trace_policy.value,
      'wall_trace_policy': request.wall_trace_policy.value,
    },
    'global_residual_backtrack_count': result.global_residual_backtrack_count,
    'interior_reconstruction': result.request.interior_reconstruction.value,
    'interior_flux_scheme': result.final_residual.as_report()['interior_flux_scheme'],
    'interior_rusanov_dissipation_scale': result.request.interior_rusanov_dissipation_scale,
    'positivity_limited_cell_count': result.final_residual.positivity_limited_cell_count,
    'solver_status': result.status.value,
    'solver_converged_locally': result.converged,
    'solution_fingerprint': result.solution_fingerprint,
    'solver_iteration_count': result.iteration_count,
    'solver_convergence_history': _convergence_history_summary(result),
    'normalized_field_residual': result.normalized_field_residual,
    'global_balance_relative_residual': result.global_balance_relative_residual,
    'solver_residual_audit': _solver_residual_audit(result),
    'terminal_state_snapshot': {
      'model': 'axisymmetric-nozzle-terminal-state-snapshot-v1',
      'state_ordering': 'axial-major, then radial, then conservative components (density, axial momentum, radial momentum, total energy density)',
      'solution_fingerprint': result.solution_fingerprint,
      'conservative_states_by_axial_radial_cell': (
        result.final_residual.conservative_states_by_axial_radial_cell
      ),
      'conservative_states_sha256': hashlib.sha256(
        json.dumps(
          result.final_residual.conservative_states_by_axial_radial_cell,
          separators=(',', ':'),
        ).encode('utf-8')
      ).hexdigest(),
      'claim_ceiling': 'research terminal-state snapshot for exact residual replay; not source qualification or production evidence',
    },
    'near_exit_axis_axial_flux_physical_split': (
      _axial_face_flux_physical_split(
        result,
        axial_face_indices=range(max(1, axial_cells - 4), axial_cells + 1),
        radial_cell_indices=range(min(4, radial_cells)),
      )
    ),
    'near_exit_axis_local_pseudotime_update_response': (
      _local_explicit_pseudotime_update_response(
        result,
        axial_cell_indices=range(max(0, axial_cells - 4), axial_cells),
        radial_cell_indices=range(min(4, radial_cells)),
      )
    ),
    'near_exit_axis_patch_newton_response': (
      _terminal_patch_newton_response(
        result,
        axial_cell_indices=range(max(0, axial_cells - 4), axial_cells),
        radial_cell_indices=range(min(4, radial_cells)),
      )
    ),
    'maximum_relative_entropy_parameter_deviation': (
      result.maximum_relative_entropy_parameter_deviation
    ),
    'mesh': {'axial_cells': axial_cells, 'radial_cells': radial_cells},
    'cell_volume_relative_max_difference': float(np.max(
      np.abs(remap_volumes - solver_volumes) / solver_volumes
    )),
    'wall_frustum_relative_max_difference_from_nasa_geometry': (
      wall_geometry_difference
    ),
    'conservative_state_metrics': conservative_metrics,
    'derived_cell_state_metrics': {
      'static_pressure_Pa': _field_metrics(
        model_pressure, reference_pressure, solver_volumes
      ),
      'mach': _field_metrics(model_mach, reference_mach, solver_volumes),
    },
    'maximum_swirl_momentum_fraction_removed': float(np.max(
      np.abs(momentum_theta)
      / np.maximum(np.sqrt(momentum_x**2 + momentum_r**2), 1.0e-300)
    )),
    'source_output_match_verified': False,
    'global_coupling_verified': False,
    'production_claim_allowed': False,
    'interpretation': (
      'same-support component code-to-code comparison only; this does not '
      'validate plume physics, Signature, FPA, or a production claim'
    ),
  }
####


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--axial-cells', type=int, default=32)
  parser.add_argument('--radial-cells', type=int, default=16)
  parser.add_argument('--cfl-number', type=float, default=0.4)
  parser.add_argument('--max-iterations', type=int, default=20_000)
  parser.add_argument(
    '--pseudo-time-update',
    choices=tuple(policy.value for policy in AxisymmetricNozzlePseudoTimeUpdate),
    default=AxisymmetricNozzlePseudoTimeUpdate.LOCAL_EXPLICIT.value,
    help=(
      'experimental residual-safe backtracking is research-only; the default '
      'local explicit update is unchanged'
    ),
  )
  parser.add_argument(
    '--interior-reconstruction',
    choices=tuple(mode.value for mode in AxisymmetricNozzleInteriorReconstruction),
    default=AxisymmetricNozzleInteriorReconstruction.PIECEWISE_CONSTANT.value,
    help=(
      'research reconstruction selector; log-entropy-parameter MUSCL is not '
      'a formal entropy-stable or production-qualified scheme'
    ),
  )
  parser.add_argument(
    '--outlet-trace-policy',
    choices=tuple(policy.value for policy in AxisymmetricNozzleOutletTracePolicy),
    default=AxisymmetricNozzleOutletTracePolicy.RECONSTRUCTED.value,
    help=(
      'research-only supersonic outlet trace selector; keep this boundary '
      'choice bound to the solver request'
    ),
  )
  parser.add_argument(
    '--wall-trace-policy',
    choices=tuple(policy.value for policy in AxisymmetricNozzleWallTracePolicy),
    default=AxisymmetricNozzleWallTracePolicy.CELL_AVERAGE.value,
    help=(
      'research-only slip-wall trace selector; reconstructed quadrature is '
      'opt-in and remains unqualified'
    ),
  )
  parser.add_argument(
    '--reference-metadata',
    type=Path,
    default=_METADATA_PATH,
    help='NASA WIND fixture metadata JSON (defaults to the fine-grid fixture)',
  )
  parser.add_argument(
    '--reference-arrays',
    type=Path,
    help='optional NPZ path; otherwise uses the filename in the metadata',
  )
  args = parser.parse_args()
  if args.axial_cells < 2 or args.radial_cells < 2:
    parser.error('axial-cells and radial-cells must both be at least two')
  ####
  print(json.dumps(
    run_comparison(
      args.axial_cells,
      args.radial_cells,
      interior_reconstruction=args.interior_reconstruction,
      reference_metadata_path=args.reference_metadata,
      reference_arrays_path=args.reference_arrays,
      cfl_number=args.cfl_number,
      max_iterations=args.max_iterations,
      pseudo_time_update=args.pseudo_time_update,
      outlet_trace_policy=args.outlet_trace_policy,
      wall_trace_policy=args.wall_trace_policy,
    ),
    indent=2,
  ))
####


if __name__ == '__main__':
  main()
####
