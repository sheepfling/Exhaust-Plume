from dataclasses import replace
from math import pi, sqrt

import pytest

from exhaust_plume.models.moc import (
  AxisymmetricQuiescentContactPanel,
  AxisymmetricQuiescentContactPanelResult,
  evaluate_axisymmetric_quiescent_contact_panel,
)


def _conservative_state(
  *,
  density=2.0,
  velocity_x=0.0,
  velocity_r=0.0,
  pressure=100_000.0,
  gamma=1.4,
):
  momentum_x = density * velocity_x
  momentum_r = density * velocity_r
  total_energy = pressure / (gamma - 1.0) + 0.5 * density * (
    velocity_x**2 + velocity_r**2
  )
  return density, momentum_x, momentum_r, total_energy
####


def test_axisymmetric_cylindrical_contact_panel_uses_exact_side_area_and_traction():
  panel = AxisymmetricQuiescentContactPanel(
    x_start_m=0.0,
    x_end_m=2.0,
    radius_start_m=1.0,
    radius_end_m=1.0,
    ambient_pressure_Pa=80_000.0,
  )

  result = evaluate_axisymmetric_quiescent_contact_panel(
    panel,
    interior_conservative_state=_conservative_state(pressure=80_000.0),
    gamma=1.4,
  )

  assert panel.meridional_length_m == pytest.approx(2.0)
  assert panel.surface_area_m2 == pytest.approx(4.0 * pi)
  assert panel.outward_normal == pytest.approx((0.0, 1.0))
  assert result.integrated_boundary_flux_by_component == pytest.approx(
    (0.0, 0.0, 80_000.0 * 4.0 * pi, 0.0)
  )
  assert result.pressure_residual_Pa == pytest.approx(0.0)
  assert result.interior_normal_velocity_m_s == pytest.approx(0.0)
####


def test_axisymmetric_frustum_contact_panel_has_exact_normal_area_force():
  panel = AxisymmetricQuiescentContactPanel(
    x_start_m=0.0,
    x_end_m=3.0,
    radius_start_m=1.0,
    radius_end_m=2.0,
    ambient_pressure_Pa=50_000.0,
  )

  result = evaluate_axisymmetric_quiescent_contact_panel(
    panel,
    interior_conservative_state=_conservative_state(pressure=50_000.0),
    gamma=1.4,
  )

  assert panel.meridional_length_m == pytest.approx(sqrt(10.0))
  assert panel.surface_area_m2 == pytest.approx(3.0 * pi * sqrt(10.0))
  assert panel.outward_normal == pytest.approx((-1.0 / sqrt(10.0), 3.0 / sqrt(10.0)))
  assert result.integrated_boundary_flux_by_component == pytest.approx(
    (0.0, -3.0 * pi * 50_000.0, 9.0 * pi * 50_000.0, 0.0)
  )
####


def test_axisymmetric_contact_panel_reports_signed_pressure_and_kinematic_defects():
  panel = AxisymmetricQuiescentContactPanel(
    x_start_m=1.0,
    x_end_m=4.0,
    radius_start_m=1.0,
    radius_end_m=2.0,
    ambient_pressure_Pa=50_000.0,
  )
  state = _conservative_state(
    velocity_x=3.0,
    velocity_r=0.0,
    pressure=60_000.0,
  )

  result = evaluate_axisymmetric_quiescent_contact_panel(
    panel,
    interior_conservative_state=state,
    gamma=1.4,
  )

  assert result.interior_normal_velocity_m_s == pytest.approx(-3.0 / sqrt(10.0))
  assert result.pressure_residual_Pa == pytest.approx(10_000.0)
  assert result.relative_pressure_residual == pytest.approx(0.2)
  assert result.source_output_match_verified is False
  assert result.global_coupling_verified is False
  assert result.production_claim_allowed is False
  assert result.as_report()['production_claim_allowed'] is False
####


def test_axisymmetric_contact_panel_accepts_velocity_tangent_to_generator():
  panel = AxisymmetricQuiescentContactPanel(
    x_start_m=1.0,
    x_end_m=4.0,
    radius_start_m=1.0,
    radius_end_m=2.0,
    ambient_pressure_Pa=50_000.0,
  )
  result = evaluate_axisymmetric_quiescent_contact_panel(
    panel,
    interior_conservative_state=_conservative_state(
      velocity_x=3.0,
      velocity_r=1.0,
      pressure=50_000.0,
    ),
    gamma=1.4,
  )

  assert result.interior_normal_velocity_m_s == pytest.approx(0.0, abs=1.0e-14)
  assert result.pressure_residual_Pa == pytest.approx(0.0)
####


@pytest.mark.parametrize(
  ('panel_kwargs', 'message'),
  (
    ({'x_start_m': 1.0, 'x_end_m': 1.0}, 'advance downstream'),
    ({'radius_start_m': 0.0}, 'radii must be positive'),
    ({'ambient_pressure_Pa': 0.0}, 'ambient_pressure_Pa must be positive'),
    ({'x_end_m': float('inf')}, 'must be finite'),
  ),
)
def test_axisymmetric_contact_panel_rejects_invalid_geometry(panel_kwargs, message):
  values = {
    'x_start_m': 0.0,
    'x_end_m': 1.0,
    'radius_start_m': 1.0,
    'radius_end_m': 1.0,
    'ambient_pressure_Pa': 50_000.0,
  }
  values.update(panel_kwargs)

  with pytest.raises(ValueError, match=message):
    AxisymmetricQuiescentContactPanel(**values)
  ####
####


@pytest.mark.parametrize(
  ('state', 'gamma', 'message'),
  (
    ((0.0, 0.0, 0.0, 1.0), 1.4, 'density must be positive'),
    ((1.0, 0.0, 0.0, 0.0), 1.4, 'pressure must be positive'),
    ((1.0, 0.0, 0.0, 10.0), 1.0, 'gamma must be finite and greater than one'),
    ((1.0, 0.0, 0.0), 1.4, 'four finite values'),
  ),
)
def test_axisymmetric_contact_panel_rejects_invalid_state(state, gamma, message):
  panel = AxisymmetricQuiescentContactPanel(0.0, 1.0, 1.0, 1.0, 50_000.0)
  with pytest.raises(ValueError, match=message):
    evaluate_axisymmetric_quiescent_contact_panel(
      panel,
      interior_conservative_state=state,
      gamma=gamma,
    )
  ####
####


def test_axisymmetric_contact_result_rejects_tampered_pressure_residual():
  panel = AxisymmetricQuiescentContactPanel(0.0, 1.0, 1.0, 1.0, 50_000.0)
  result = evaluate_axisymmetric_quiescent_contact_panel(
    panel,
    interior_conservative_state=_conservative_state(pressure=50_000.0),
    gamma=1.4,
  )

  with pytest.raises(ValueError, match='diagnostics must match'):
    replace(result, pressure_residual_Pa=1.0)
  ####

  assert isinstance(result, AxisymmetricQuiescentContactPanelResult)
####
