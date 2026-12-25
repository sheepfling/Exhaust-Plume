"""Audit axial growth of thermodynamic nonuniformity in the nozzle solve.

This research diagnostic compares the quasi-1D initial seed with the locally
converged body-fitted Euler field. It does not establish physical acceptance
or plume eligibility.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from math import fsum, isclose, isfinite, pi, sqrt
from typing import Sequence

from diagnose_axisymmetric_nozzle_plume_contact import (
  build_nozzle_request,
)
from exhaust_plume.models.moc.axisymmetric_characteristics import (
  audit_axisymmetric_characteristic_source_profile,
)
from exhaust_plume.models.moc.axisymmetric_euler import (
  _physical_normal_flux,
  _rusanov_normal_flux,
  _state_thermodynamics,
)
from exhaust_plume.models.moc.axisymmetric_nozzle_euler import (
  AxisymmetricNozzleInteriorReconstruction,
  AxisymmetricNozzleEulerResidual,
  _build_entropy_parameter_reconstruction,
  _nozzle_cell_centroids,
  _quasi1d_initial_states,
  _radial_face_geometry,
  _reconstructed_state,
  _rusanov_nozzle_slip_wall_flux,
  evaluate_axisymmetric_nozzle_euler_residual,
  solve_axisymmetric_nozzle_euler,
)
from exhaust_plume.models.nozzle.axisymmetric_wall import (
  build_axisymmetric_nozzle_wall_panels,
  evaluate_axisymmetric_nozzle_wall_panel,
)


def _relative_span_percent(values: Sequence[float]) -> float:
  if not values or any(not isfinite(value) for value in values):
    raise ValueError('profile values must be non-empty and finite')
  ####
  mean = sum(values) / len(values)
  if mean == 0.0:
    return 0.0 if max(values) == min(values) else float('inf')
  ####
  return 100.0 * (max(values) - min(values)) / abs(mean)
####


def _axial_profiles(
  *,
  request,
  states: Sequence[Sequence[float]],
) -> tuple[dict[str, object], ...]:
  axial_cells = len(request.x_edges_m) - 1
  radial_cells = len(request.radial_face_fractions) - 1
  gamma = request.gas.gamma
  gas_constant = request.gas.specific_gas_constant_JpkgK
  wall_panels = build_axisymmetric_nozzle_wall_panels(
    request.contour,
    x_stations_m=request.x_edges_m,
  )
  profiles: list[dict[str, object]] = []

  for axial_index in range(axial_cells):
    annuli: list[dict[str, float | int]] = []
    stagnation_pressures: list[float] = []
    stagnation_temperatures: list[float] = []
    entropy_parameters: list[float] = []
    for radial_index in range(radial_cells):
      state = states[axial_index * radial_cells + radial_index]
      conserved, velocity_x, velocity_r, pressure, sound_speed, _ = (
        _state_thermodynamics(state, gamma)
      )
      density = conserved[0]
      mach_squared = (velocity_x**2 + velocity_r**2) / sound_speed**2
      stagnation_factor = 1.0 + 0.5 * (gamma - 1.0) * mach_squared
      temperature = pressure / (density * gas_constant)
      total_pressure = pressure * stagnation_factor ** (gamma / (gamma - 1.0))
      total_temperature = temperature * stagnation_factor
      entropy_parameter = pressure / density**gamma
      stagnation_pressures.append(total_pressure)
      stagnation_temperatures.append(total_temperature)
      entropy_parameters.append(entropy_parameter)
      annuli.append({
        'radial_cell_index': radial_index,
        'density_kg_m3': density,
        'static_pressure_Pa': pressure,
        'static_temperature_K': temperature,
        'axial_velocity_m_s': velocity_x,
        'radial_velocity_m_s': velocity_r,
        'mach': mach_squared**0.5,
        'total_pressure_Pa': total_pressure,
        'total_temperature_K': total_temperature,
        'entropy_parameter_Pa_m3kg_gamma': entropy_parameter,
      })
    ####

    wall_state = states[axial_index * radial_cells + radial_cells - 1]
    wall_result = evaluate_axisymmetric_nozzle_wall_panel(
      wall_panels[axial_index],
      interior_conservative_state=wall_state,
      gamma=gamma,
    )
    profiles.append({
      'axial_cell_index': axial_index,
      'x_center_m': 0.5 * (
        request.x_edges_m[axial_index] + request.x_edges_m[axial_index + 1]
      ),
      'relative_span_percent': {
        'total_pressure': _relative_span_percent(stagnation_pressures),
        'total_temperature': _relative_span_percent(stagnation_temperatures),
        'entropy_parameter': _relative_span_percent(entropy_parameters),
      },
      'wall_normal_velocity_fraction_of_sound_speed': (
        wall_result.normal_velocity_fraction_of_sound_speed
      ),
      'annuli': tuple(annuli),
    })
  ####
  return tuple(profiles)
####


def _axial_residual_profile(
  *,
  request,
  residual: AxisymmetricNozzleEulerResidual,
) -> tuple[dict[str, object], ...]:
  radial_cells = len(request.radial_face_fractions) - 1
  gamma = request.gas.gamma
  profiles: list[dict[str, object]] = []
  component_names = ('mass', 'axial_momentum', 'radial_momentum', 'energy')
  for axial_index, residual_row in enumerate(
    residual.cell_residuals_by_axial_radial_index
  ):
    dx = request.x_edges_m[axial_index + 1] - request.x_edges_m[axial_index]
    normalized_maximum = 0.0
    normalized_maximum_by_component = [0.0, 0.0, 0.0, 0.0]
    absolute_maximum_by_component = [0.0, 0.0, 0.0, 0.0]
    integrated_residual_by_component = [0.0, 0.0, 0.0, 0.0]
    for radial_index, cell_residual in enumerate(residual_row):
      volume = residual.cell_volumes_m3_by_axial_radial_index[
        axial_index
      ][radial_index]
      state = residual.conservative_states_by_axial_radial_cell[
        axial_index * radial_cells + radial_index
      ]
      conserved, velocity_x, velocity_r, _pressure, sound_speed, _energy = (
        _state_thermodynamics(state, gamma)
      )
      inner_width = (
        residual.radial_face_edges_by_axial_station_m[axial_index][radial_index + 1]
        - residual.radial_face_edges_by_axial_station_m[axial_index][radial_index]
      )
      outer_width = (
        residual.radial_face_edges_by_axial_station_m[axial_index + 1][radial_index + 1]
        - residual.radial_face_edges_by_axial_station_m[axial_index + 1][radial_index]
      )
      length = min(dx, 0.5 * (inner_width + outer_width))
      speed = abs(velocity_x) + abs(velocity_r) + sound_speed
      density = conserved[0]
      scales = (
        density * speed / length,
        density * speed * speed / length,
        density * speed * speed / length,
        density * speed * speed * speed / length,
      )
      for component, value in enumerate(cell_residual):
        absolute_maximum_by_component[component] = max(
          absolute_maximum_by_component[component], abs(value)
        )
        integrated_residual_by_component[component] += value * volume
        normalized_maximum = max(
          normalized_maximum,
          abs(value) / max(scales[component], 1.0e-30),
        )
        normalized_maximum_by_component[component] = max(
          normalized_maximum_by_component[component],
          abs(value) / max(scales[component], 1.0e-30),
        )
      ####
    ####
    profiles.append({
      'axial_cell_index': axial_index,
      'x_center_m': 0.5 * (
        request.x_edges_m[axial_index] + request.x_edges_m[axial_index + 1]
      ),
      'maximum_normalized_cell_residual': normalized_maximum,
      'maximum_normalized_cell_residual_by_component': dict(zip(
        component_names,
        normalized_maximum_by_component,
        strict=True,
      )),
      'maximum_absolute_cell_residual_by_component': dict(zip(
        component_names,
        absolute_maximum_by_component,
        strict=True,
      )),
      'integrated_cell_residual_by_component': dict(zip(
        component_names,
        integrated_residual_by_component,
        strict=True,
      )),
      'relative_integrated_mass_and_energy_defect': {
        'mass': (
          integrated_residual_by_component[0]
          / residual.throat_boundary.integrated_flux_by_component[0]
        ),
        'energy': (
          integrated_residual_by_component[3]
          / residual.throat_boundary.integrated_flux_by_component[3]
        ),
      },
    })
  ####
  return tuple(profiles)
####


def _wall_flux_sensitivity(result) -> dict[str, object]:
  residual = result.final_residual
  per_panel: list[dict[str, object]] = []
  current_total = [0.0, 0.0, 0.0, 0.0]
  pressure_total = [0.0, 0.0, 0.0, 0.0]
  maximum_relative_normal_momentum_difference = 0.0
  for index, wall_result in enumerate(residual.wall_panel_results_by_axial_cell):
    current = residual.wall_numerical_flux_by_axial_cell[index]
    pressure = wall_result.integrated_boundary_flux_by_component
    difference = tuple(current[k] - pressure[k] for k in range(4))
    panel = wall_result.panel
    normal = panel.outward_normal
    pressure_traction_magnitude = wall_result.pressure_Pa * panel.surface_area_m2
    relative_normal_difference = (
      difference[1] * normal[0] + difference[2] * normal[1]
    ) / pressure_traction_magnitude
    maximum_relative_normal_momentum_difference = max(
      maximum_relative_normal_momentum_difference,
      abs(relative_normal_difference),
    )
    for component in range(4):
      current_total[component] += current[component]
      pressure_total[component] += pressure[component]
    ####
    per_panel.append({
      'axial_cell_index': index,
      'wall_normal_velocity_fraction_of_sound_speed': (
        wall_result.normal_velocity_fraction_of_sound_speed
      ),
      'reflected_rusanov_flux_by_component': current,
      'exact_pressure_traction_flux_by_component': pressure,
      'difference_by_component': difference,
      'relative_normal_momentum_difference': relative_normal_difference,
    })
  ####
  return {
    'comparison': 'fixed converged field; no re-solve with alternate wall flux',
    'reflected_rusanov_integrated_flux_by_component': tuple(current_total),
    'exact_pressure_traction_integrated_flux_by_component': tuple(pressure_total),
    'difference_integrated_by_component': tuple(
      current_total[k] - pressure_total[k] for k in range(4)
    ),
    'maximum_relative_normal_momentum_difference': (
      maximum_relative_normal_momentum_difference
    ),
    'panels': tuple(per_panel),
  }
####


def _face_flux_budget(
  *,
  request,
  residual: AxisymmetricNozzleEulerResidual,
) -> tuple[dict[str, object], ...]:
  """Reconstruct each strip balance and separate Rusanov face dissipation."""

  axial_cells = len(request.x_edges_m) - 1
  radial_cells = len(request.radial_face_fractions) - 1
  gamma = request.gas.gamma
  states = residual.conservative_states_by_axial_radial_cell
  radial_edges = residual.radial_face_edges_by_axial_station_m
  wall_panels = build_axisymmetric_nozzle_wall_panels(
    request.contour,
    x_stations_m=request.x_edges_m,
  )
  zero_flux = (0.0, 0.0, 0.0, 0.0)
  high_order = (
    residual.interior_reconstruction
    is AxisymmetricNozzleInteriorReconstruction.LOG_ENTROPY_PARAMETER_MINMOD
  )
  gauss = (0.5 - 0.5 / sqrt(3.0), 0.5 + 0.5 / sqrt(3.0))

  reconstructions = None
  centers = None
  reference_entropy_parameter = None
  if high_order:
    reconstructions, _limited_count = _build_entropy_parameter_reconstruction(
      throat_boundary=residual.throat_boundary,
      x_edges=request.x_edges_m,
      radial_edges=radial_edges,
      states=states,
    )
    centers = _nozzle_cell_centroids(request.x_edges_m, radial_edges)
    reference_state = residual.throat_boundary.conservative_states_by_annulus[0]
    reference_pressure = _state_thermodynamics(reference_state, gamma)[3]
    reference_entropy_parameter = reference_pressure / reference_state[0] ** gamma
  ####

  def cell(axial_index: int, radial_index: int):
    return states[axial_index * radial_cells + radial_index]
  ####

  def reconstructed(axial_index: int, radial_index: int, x: float, radius: float):
    if reconstructions is None or centers is None or reference_entropy_parameter is None:
      return cell(axial_index, radial_index)
    ####
    center_x, center_radius = centers[axial_index][radial_index]
    return _reconstructed_state(
      reconstructions[axial_index * radial_cells + radial_index],
      x_m=x,
      radius_m=radius,
      center_x_m=center_x,
      center_radius_m=center_radius,
      gamma=gamma,
      reference_entropy_parameter=reference_entropy_parameter,
    )
  ####

  def rusanov_parts(left, right, normal_x, normal_r):
    left_flux, left_speed = _physical_normal_flux(
      left, gamma, normal_x, normal_r
    )
    right_flux, right_speed = _physical_normal_flux(
      right, gamma, normal_x, normal_r
    )
    speed = max(left_speed, right_speed)
    central = tuple(0.5 * (left_flux[k] + right_flux[k]) for k in range(4))
    dissipative = tuple(
      -0.5
      * residual.interior_rusanov_dissipation_scale
      * speed
      * (right[k] - left[k])
      for k in range(4)
    )
    total = (
      _rusanov_normal_flux(left, right, gamma, normal_x, normal_r)
      if residual.interior_rusanov_dissipation_scale == 1.0
      else tuple(central[k] + dissipative[k] for k in range(4))
    )
    if any(
      not isclose(total[k], central[k] + dissipative[k], rel_tol=2.0e-14, abs_tol=1.0e-14)
      for k in range(4)
    ):
      raise ValueError('interior flux did not replay from central and dissipative parts')
    ####
    return total, dissipative
  ####

  axial_fluxes = [[zero_flux for _ in range(radial_cells)] for _ in range(axial_cells + 1)]
  axial_dissipation = [[zero_flux for _ in range(radial_cells)] for _ in range(axial_cells + 1)]
  for radial_index in range(radial_cells):
    axial_fluxes[0][radial_index] = _physical_normal_flux(
      residual.throat_boundary.conservative_states_by_annulus[radial_index],
      gamma,
      1.0,
      0.0,
    )[0]
    for face_index in range(1, axial_cells):
      if not high_order:
        axial_fluxes[face_index][radial_index], axial_dissipation[face_index][radial_index] = (
          rusanov_parts(
            cell(face_index - 1, radial_index),
            cell(face_index, radial_index),
            1.0,
            0.0,
          )
        )
      else:
        lower, upper = radial_edges[face_index][radial_index:radial_index + 2]
        weighted_flux = [0.0, 0.0, 0.0, 0.0]
        weighted_dissipation = [0.0, 0.0, 0.0, 0.0]
        weight_sum = 0.0
        for point in gauss:
          radius = lower + point * (upper - lower)
          total, dissipative = rusanov_parts(
            reconstructed(face_index - 1, radial_index, request.x_edges_m[face_index], radius),
            reconstructed(face_index, radial_index, request.x_edges_m[face_index], radius),
            1.0,
            0.0,
          )
          weight = radius
          weight_sum += weight
          for component in range(4):
            weighted_flux[component] += weight * total[component]
            weighted_dissipation[component] += weight * dissipative[component]
          ####
        ####
        axial_fluxes[face_index][radial_index] = tuple(
          value / weight_sum for value in weighted_flux
        )
        axial_dissipation[face_index][radial_index] = tuple(
          value / weight_sum for value in weighted_dissipation
        )
      ####
    ####
    if not high_order:
      axial_fluxes[-1][radial_index] = _physical_normal_flux(
        cell(axial_cells - 1, radial_index), gamma, 1.0, 0.0
      )[0]
    else:
      lower, upper = radial_edges[-1][radial_index:radial_index + 2]
      weighted_flux = [0.0, 0.0, 0.0, 0.0]
      weight_sum = 0.0
      for point in gauss:
        radius = lower + point * (upper - lower)
        state = reconstructed(axial_cells - 1, radial_index, request.x_edges_m[-1], radius)
        flux = _physical_normal_flux(state, gamma, 1.0, 0.0)[0]
        weight_sum += radius
        for component in range(4):
          weighted_flux[component] += radius * flux[component]
        ####
      ####
      axial_fluxes[-1][radial_index] = tuple(
        value / weight_sum for value in weighted_flux
      )
    ####
  ####

  radial_fluxes = [
    [zero_flux for _ in range(radial_cells + 1)]
    for _ in range(axial_cells)
  ]
  radial_dissipation = [
    [zero_flux for _ in range(radial_cells + 1)]
    for _ in range(axial_cells)
  ]
  for axial_index in range(axial_cells):
    for face_index in range(1, radial_cells):
      area, normal_x, normal_r = _radial_face_geometry(
        i=axial_index,
        face_index=face_index,
        radial_count=radial_cells,
        x_edges=request.x_edges_m,
        radial_edges=radial_edges,
        wall_panel=wall_panels[axial_index],
      )
      if not high_order:
        total, dissipative = rusanov_parts(
          cell(axial_index, face_index - 1),
          cell(axial_index, face_index),
          normal_x,
          normal_r,
        )
      else:
        x0, x1 = request.x_edges_m[axial_index:axial_index + 2]
        r0 = radial_edges[axial_index][face_index]
        r1 = radial_edges[axial_index + 1][face_index]
        weighted_flux = [0.0, 0.0, 0.0, 0.0]
        weighted_dissipation = [0.0, 0.0, 0.0, 0.0]
        weight_sum = 0.0
        for point in gauss:
          x = x0 + point * (x1 - x0)
          radius = r0 + point * (r1 - r0)
          face_total, face_dissipation = rusanov_parts(
            reconstructed(axial_index, face_index - 1, x, radius),
            reconstructed(axial_index, face_index, x, radius),
            normal_x,
            normal_r,
          )
          weight = radius
          weight_sum += weight
          for component in range(4):
            weighted_flux[component] += weight * face_total[component]
            weighted_dissipation[component] += weight * face_dissipation[component]
          ####
        ####
        total = tuple(value / weight_sum for value in weighted_flux)
        dissipative = tuple(value / weight_sum for value in weighted_dissipation)
      ####
      radial_fluxes[axial_index][face_index] = tuple(value * area for value in total)
      radial_dissipation[axial_index][face_index] = tuple(
        value * area for value in dissipative
      )
    ####
    wall_state = cell(axial_index, radial_cells - 1)
    wall_flux = _rusanov_nozzle_slip_wall_flux(
      wall_state,
      gamma,
      wall_panels[axial_index].outward_normal,
    )
    radial_fluxes[axial_index][-1] = tuple(
      value * wall_panels[axial_index].surface_area_m2 for value in wall_flux
    )
  ####

  budgets: list[dict[str, object]] = []
  for axial_index in range(axial_cells):
    axial_in = [0.0, 0.0, 0.0, 0.0]
    axial_out = [0.0, 0.0, 0.0, 0.0]
    radial_net = [0.0, 0.0, 0.0, 0.0]
    geometric = [0.0, 0.0, 0.0, 0.0]
    axial_dissipation_l1 = [0.0, 0.0, 0.0, 0.0]
    radial_dissipation_l1 = [0.0, 0.0, 0.0, 0.0]
    row0 = radial_edges[axial_index]
    row1 = radial_edges[axial_index + 1]
    dx = request.x_edges_m[axial_index + 1] - request.x_edges_m[axial_index]
    for radial_index in range(radial_cells):
      area_in = pi * (row0[radial_index + 1] ** 2 - row0[radial_index] ** 2)
      area_out = pi * (row1[radial_index + 1] ** 2 - row1[radial_index] ** 2)
      for component in range(4):
        in_flux = axial_fluxes[axial_index][radial_index][component] * area_in
        out_flux = axial_fluxes[axial_index + 1][radial_index][component] * area_out
        axial_in[component] += in_flux
        axial_out[component] += out_flux
        if axial_index > 0:
          axial_dissipation_l1[component] += abs(
            axial_dissipation[axial_index][radial_index][component] * area_in
          )
        ####
        if axial_index + 1 < axial_cells:
          axial_dissipation_l1[component] += abs(
            axial_dissipation[axial_index + 1][radial_index][component] * area_out
          )
        ####
      ####
      inner0, inner1 = row0[radial_index], row1[radial_index]
      outer0, outer1 = row0[radial_index + 1], row1[radial_index + 1]
      if not high_order:
        pressure = _state_thermodynamics(cell(axial_index, radial_index), gamma)[3]
        geometric[2] += pi * pressure * dx * (
          (outer0 - inner0) + (outer1 - inner1)
        )
      else:
        source_integral = 0.0
        for axial_point in gauss:
          x = request.x_edges_m[axial_index] + axial_point * dx
          inner = inner0 + axial_point * (inner1 - inner0)
          outer = outer0 + axial_point * (outer1 - outer0)
          for radial_point in gauss:
            radius = inner + radial_point * (outer - inner)
            source_state = reconstructed(axial_index, radial_index, x, radius)
            pressure = _state_thermodynamics(source_state, gamma)[3]
            source_integral += 0.25 * (outer - inner) * pressure
          ####
        ####
        geometric[2] += 2.0 * pi * dx * source_integral
      ####
    ####
    for face_index in range(1, radial_cells + 1):
      for component in range(4):
        radial_net[component] += radial_fluxes[axial_index][face_index][component]
        radial_net[component] -= radial_fluxes[axial_index][face_index - 1][component]
      ####
    ####
    for face_index in range(1, radial_cells):
      for component in range(4):
        radial_dissipation_l1[component] += abs(
          radial_dissipation[axial_index][face_index][component]
        )
      ####
    ####

    integrated_cells = tuple(
      fsum(
        residual.cell_residuals_by_axial_radial_index[axial_index][radial_index][component]
        * residual.cell_volumes_m3_by_axial_radial_index[axial_index][radial_index]
        for radial_index in range(radial_cells)
      )
      for component in range(4)
    )
    reconstructed_residual = tuple(
      axial_out[k] - axial_in[k] + radial_net[k] - geometric[k]
      for k in range(4)
    )
    closure_error = tuple(
      reconstructed_residual[k] - integrated_cells[k] for k in range(4)
    )
    throat_flux = residual.throat_boundary.integrated_flux_by_component
    closure_error_fraction = tuple(
      abs(closure_error[k])
      / max(
        abs(axial_in[k]) + abs(axial_out[k]) + abs(radial_net[k]) + abs(geometric[k]),
        abs(throat_flux[k]),
        1.0e-30,
      )
      for k in range(4)
    )
    if max(closure_error_fraction) > 2.0e-10:
      raise ValueError('reconstructed face-flux budget does not close to cell residuals')
    ####
    # Preserve the signed dissipative part on the two axial faces bounding each strip.
    axial_in_dissipation_by_component = tuple(
      fsum(
        axial_dissipation[axial_index][j][k]
        * pi * (row0[j + 1] ** 2 - row0[j] ** 2)
        for j in range(radial_cells)
      )
      for k in range(4)
    )
    axial_out_dissipation_by_component = tuple(
      fsum(
        axial_dissipation[axial_index + 1][j][k]
        * pi * (row1[j + 1] ** 2 - row1[j] ** 2)
        for j in range(radial_cells)
      )
      for k in range(4)
    )
    budgets.append({
      'axial_cell_index': axial_index,
      'axial_in_flux_by_component': tuple(axial_in),
      'axial_out_flux_by_component': tuple(axial_out),
      'axial_in_rusanov_dissipative_flux_by_component': axial_in_dissipation_by_component,
      'axial_out_rusanov_dissipative_flux_by_component': axial_out_dissipation_by_component,
      'net_radial_flux_by_component': tuple(radial_net),
      'geometric_source_by_component': tuple(geometric),
      'reconstructed_integrated_residual_by_component': tuple(reconstructed_residual),
      'integrated_cell_residual_by_component': integrated_cells,
      'flux_reconstruction_error_by_component': closure_error,
      'flux_reconstruction_error_fraction_by_component': closure_error_fraction,
      'interior_axial_rusanov_dissipation_l1_by_component': tuple(axial_dissipation_l1),
      'interior_radial_rusanov_dissipation_l1_by_component': tuple(radial_dissipation_l1),
      'inlet_face_is_exact_throat_flux': axial_index == 0,
      'outlet_face_is_physical_outflow': axial_index + 1 == axial_cells,
    })
  ####
  return tuple(budgets)
####


def run_nozzle_entropy_profile_audit(
  *,
  radial_cells: int,
  radial_spacing: str,
  nozzle_axial_cells: int,
  interior_rusanov_dissipation_scale: float = 1.0,
  interior_reconstruction: AxisymmetricNozzleInteriorReconstruction | str = (
    AxisymmetricNozzleInteriorReconstruction.PIECEWISE_CONSTANT
  ),
) -> dict[str, object]:
  request = build_nozzle_request(
    radial_cells=radial_cells,
    radial_spacing=radial_spacing,
    nozzle_axial_cells=nozzle_axial_cells,
  )
  request = replace(
    request,
    interior_rusanov_dissipation_scale=interior_rusanov_dissipation_scale,
    interior_reconstruction=interior_reconstruction,
  )
  seed_states, seed_fingerprint = _quasi1d_initial_states(
    request,
    request.throat_boundary,
  )
  seed_residual = evaluate_axisymmetric_nozzle_euler_residual(
    contour=request.contour,
    throat_boundary=request.throat_boundary,
    x_edges_m=request.x_edges_m,
    radial_face_fractions=request.radial_face_fractions,
    conservative_states_by_axial_radial_cell=seed_states,
    interior_rusanov_dissipation_scale=request.interior_rusanov_dissipation_scale,
    interior_reconstruction=request.interior_reconstruction,
  )
  result = solve_axisymmetric_nozzle_euler(request)
  final_states = result.final_residual.conservative_states_by_axial_radial_cell
  exit_profile = result.to_exit_source_profile() if result.converged else None
  source_audit = (
    audit_axisymmetric_characteristic_source_profile(exit_profile)
    if exit_profile is not None
    else None
  )
  return {
    'schema_id': 'exhaust-plume.axisymmetric-nozzle-axial-thermodynamic-profile-audit@4',
    'request': {
      'radial_cells': radial_cells,
      'radial_spacing': radial_spacing,
      'nozzle_axial_cells': nozzle_axial_cells,
      'x_edges_m': request.x_edges_m,
      'radial_face_fractions': request.radial_face_fractions,
      'contour': request.contour.as_report(),
      'contour_fingerprint': request.contour.geometry_fingerprint,
      'gas': request.gas.model_dump(mode='json'),
      'total_pressure_Pa': request.total_pressure_Pa,
      'total_temperature_K': request.total_temperature_K,
      'cfl_number': request.cfl_number,
      'interior_rusanov_dissipation_scale': (
        request.interior_rusanov_dissipation_scale
      ),
      'interior_reconstruction': request.interior_reconstruction.value,
      'interior_flux_scheme': result.final_residual.as_report()['interior_flux_scheme'],
      'max_iterations': request.max_iterations,
      'normalized_field_tolerance': request.normalized_field_tolerance,
      'global_balance_tolerance': request.global_balance_tolerance,
    },
    'seed': {
      'quasi1d_profile_fingerprint': seed_fingerprint,
      'axial_profiles': _axial_profiles(request=request, states=seed_states),
      'axial_residual_profile': _axial_residual_profile(
        request=request,
        residual=seed_residual,
      ),
      'face_flux_budget': _face_flux_budget(
        request=request,
        residual=seed_residual,
      ),
    },
    'solution': {
      'status': result.status.value,
      'solution_fingerprint': result.solution_fingerprint,
      'iteration_count': result.iteration_count,
      'normalized_field_residual': result.normalized_field_residual,
      'global_balance_relative_residual': result.global_balance_relative_residual,
      'maximum_relative_entropy_parameter_deviation': (
        result.maximum_relative_entropy_parameter_deviation
      ),
      'positivity_limited_cell_count': (
        result.final_residual.positivity_limited_cell_count
      ),
      'maximum_wall_normal_velocity_fraction': (
        result.max_wall_normal_velocity_fraction
      ),
      'integrated_wall_numerical_flux_by_component': (
        result.final_residual.integrated_wall_numerical_flux_by_component
      ),
      'wall_flux_sensitivity': _wall_flux_sensitivity(result),
      'axial_profiles': _axial_profiles(request=request, states=final_states),
      'axial_residual_profile': _axial_residual_profile(
        request=request,
        residual=result.final_residual,
      ),
      'face_flux_budget': _face_flux_budget(
        request=request,
        residual=result.final_residual,
      ),
      'exit_source_audit': None if source_audit is None else source_audit.as_report(),
      'global_coupling_verified': result.global_coupling_verified,
      'production_claim_allowed': result.production_claim_allowed,
    },
    'interpretation': (
      'compares seed and locally converged cell-centered thermodynamics; '
      'does not identify physical versus numerical entropy production or '
      'establish nozzle, plume, or product acceptance'
    ),
  }
####


def _positive_int(text: str) -> int:
  try:
    value = int(text)
  except ValueError as error:
    raise argparse.ArgumentTypeError('must be an integer') from error
  ####
  if value < 2:
    raise argparse.ArgumentTypeError('must be at least two')
  ####
  return value
####


def main(argv: Sequence[str] | None = None) -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--radial-cells', type=_positive_int, default=8)
  parser.add_argument('--radial-spacing', choices=('uniform', 'contact-clustered'), default='contact-clustered')
  parser.add_argument('--nozzle-axial-cells', type=_positive_int, default=4)
  parser.add_argument(
    '--interior-rusanov-dissipation-scale',
    type=float,
    default=1.0,
    help=(
      'research sensitivity on interior axial/radial faces only; 1.0 is the '
      'baseline Rusanov flux, values below 1.0 are not production-qualified'
    ),
  )
  parser.add_argument(
    '--interior-reconstruction',
    choices=tuple(mode.value for mode in AxisymmetricNozzleInteriorReconstruction),
    default=AxisymmetricNozzleInteriorReconstruction.PIECEWISE_CONSTANT.value,
    help=(
      'research reconstruction mode; log-entropy-parameter MUSCL remains '
      'experimental and is not formally entropy stable'
    ),
  )
  args = parser.parse_args(argv)
  result = run_nozzle_entropy_profile_audit(
    radial_cells=args.radial_cells,
    radial_spacing=args.radial_spacing,
    nozzle_axial_cells=args.nozzle_axial_cells,
    interior_rusanov_dissipation_scale=(
      args.interior_rusanov_dissipation_scale
    ),
    interior_reconstruction=args.interior_reconstruction,
  )
  print(json.dumps(result, indent=2))
####


if __name__ == '__main__':
  main()
####
