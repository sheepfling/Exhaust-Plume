from __future__ import annotations

from dataclasses import replace
from math import hypot

import pytest

from exhaust_plume.models.nozzle import (
  AxisymmetricNozzleContour,
  AxisymmetricNozzleWallPanel,
  build_axisymmetric_nozzle_wall_panels,
  evaluate_axisymmetric_nozzle_wall_panel,
)


def _conservative_state(*, velocity_x: float, velocity_r: float, pressure: float):
  density = 1.2
  momentum_x = density * velocity_x
  momentum_r = density * velocity_r
  energy = pressure / 0.4 + 0.5 * density * (velocity_x**2 + velocity_r**2)
  return density, momentum_x, momentum_r, energy
####


def test_cylindrical_slip_wall_has_zero_normal_velocity_and_pressure_traction():
  panel = AxisymmetricNozzleWallPanel(
    x_start_m=0.0,
    x_end_m=0.2,
    radius_start_m=0.03,
    radius_end_m=0.03,
  )
  result = evaluate_axisymmetric_nozzle_wall_panel(
    panel,
    interior_conservative_state=_conservative_state(
      velocity_x=500.0,
      velocity_r=0.0,
      pressure=90_000.0,
    ),
    gamma=1.4,
  )

  assert result.outward_normal_velocity_m_s == pytest.approx(0.0)
  assert result.integrated_boundary_flux_by_component == pytest.approx(
    (0.0, 0.0, 90_000.0 * 2.0 * 3.141592653589793 * 0.03 * 0.2, 0.0)
  )
####


def test_conical_wall_flux_uses_exact_revolved_area_and_measures_slip():
  panel = AxisymmetricNozzleWallPanel(
    x_start_m=0.0,
    x_end_m=0.2,
    radius_start_m=0.02,
    radius_end_m=0.05,
  )
  tangent_x = panel.delta_x_m / panel.meridional_length_m
  tangent_r = panel.delta_radius_m / panel.meridional_length_m
  result = evaluate_axisymmetric_nozzle_wall_panel(
    panel,
    interior_conservative_state=_conservative_state(
      velocity_x=600.0 * tangent_x,
      velocity_r=600.0 * tangent_r,
      pressure=75_000.0,
    ),
    gamma=1.4,
  )

  assert hypot(*panel.outward_normal) == pytest.approx(1.0)
  assert result.no_penetration_residual_m_s == pytest.approx(0.0, abs=1e-12)
  assert result.integrated_boundary_flux_by_component == pytest.approx(
    (
      0.0,
      75_000.0 * panel.outward_normal[0] * panel.surface_area_m2,
      75_000.0 * panel.outward_normal[1] * panel.surface_area_m2,
      0.0,
    )
  )
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
####


def test_wall_operator_reports_kinematic_defect_without_mass_or_energy_flux():
  panel = AxisymmetricNozzleWallPanel(
    x_start_m=0.0,
    x_end_m=0.1,
    radius_start_m=0.02,
    radius_end_m=0.03,
  )
  result = evaluate_axisymmetric_nozzle_wall_panel(
    panel,
    interior_conservative_state=_conservative_state(
      velocity_x=400.0,
      velocity_r=0.0,
      pressure=60_000.0,
    ),
    gamma=1.4,
  )

  assert abs(result.no_penetration_residual_m_s) > 0.0
  assert result.integrated_boundary_flux_by_component[0] == 0.0
  assert result.integrated_boundary_flux_by_component[3] == 0.0
  assert result.as_report()['no_penetration_residual_m_s'] == (
    result.outward_normal_velocity_m_s
  )
####


def test_wall_result_rejects_tampered_pressure_or_flux():
  panel = AxisymmetricNozzleWallPanel(
    x_start_m=0.0,
    x_end_m=0.1,
    radius_start_m=0.02,
    radius_end_m=0.025,
  )
  result = evaluate_axisymmetric_nozzle_wall_panel(
    panel,
    interior_conservative_state=_conservative_state(
      velocity_x=450.0,
      velocity_r=30.0,
      pressure=80_000.0,
    ),
    gamma=1.4,
  )
  with pytest.raises(ValueError, match='diagnostics must replay'):
    replace(result, pressure_Pa=result.pressure_Pa + 1.0)
  ####
  with pytest.raises(ValueError, match='slip-wall flux'):
    replace(
      result,
      integrated_boundary_flux_by_component=(1.0, *result.integrated_boundary_flux_by_component[1:]),
    )
  ####
####


def test_wall_panels_retain_exact_contour_endpoints() -> None:
  contour = AxisymmetricNozzleContour(
    geometry_id='wall-panel-mesh',
    x_stations_m=(0.0, 0.05, 0.10),
    wall_radii_m=(0.01, 0.02, 0.03),
  )
  panels = build_axisymmetric_nozzle_wall_panels(
    contour,
    x_stations_m=(0.0, 0.025, 0.05, 0.075, 0.10),
  )

  assert len(panels) == 4
  assert panels[0].x_start_m == contour.throat_station_m
  assert panels[-1].x_end_m == contour.exit_station_m
  assert panels[-1].radius_end_m == contour.exit_radius_m
  assert all(left.x_end_m == right.x_start_m for left, right in zip(panels, panels[1:]))
####
