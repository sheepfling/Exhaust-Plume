from __future__ import annotations

import numpy as np
import pytest

from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocReflectedDomainCoupledEulerFreeBoundaryResult,
  MocReflectedDomainCoupledEulerFreeBoundaryStatus,
)
from exhaust_plume.models.moc.free_boundary_residual import (
  assemble_field_contact_residual_vector,
  contact_kinematic_residuals_m_s,
)


def test_contact_kinematic_residual_is_zero_for_tangent_flow() -> None:
  residuals = contact_kinematic_residuals_m_s(
    (0.0, 2.0),
    (1.0, 2.0),
    ((4.0, 2.0),),
  )

  assert residuals == pytest.approx((0.0,), abs=1.0e-15)
####


def test_contact_kinematic_residual_uses_outward_unit_normal() -> None:
  residuals = contact_kinematic_residuals_m_s(
    (0.0, 2.0),
    (1.0, 2.0),
    ((1.0, 0.0),),
  )

  assert residuals == pytest.approx((-1.0 / np.sqrt(5.0),), abs=1.0e-15)
####


def test_fixed_inlet_contact_shape_jacobian_has_full_rank() -> None:
  x_stations = (0.0, 1.0, 2.0, 3.0, 4.0)
  base_ordinates = np.zeros(len(x_stations))
  velocities = ((2.0, 0.0),) * (len(x_stations) - 1)
  step = 1.0e-6
  jacobian = np.empty((len(velocities), len(velocities)))

  for column in range(len(velocities)):
    plus = base_ordinates.copy()
    minus = base_ordinates.copy()
    plus[column + 1] += step
    minus[column + 1] -= step
    plus_residual = contact_kinematic_residuals_m_s(
      x_stations, plus, velocities
    )
    minus_residual = contact_kinematic_residuals_m_s(
      x_stations, minus, velocities
    )
    jacobian[:, column] = (
      np.asarray(plus_residual) - np.asarray(minus_residual)
    ) / (2.0 * step)
  ####

  assert np.linalg.matrix_rank(jacobian) == len(velocities)
####


def test_contact_kinematic_residual_rejects_misaligned_or_nonmonotone_mesh() -> None:
  with pytest.raises(ValueError, match='align'):
    contact_kinematic_residuals_m_s((0.0, 1.0), (0.0,), ((1.0, 0.0),))
  ####

  with pytest.raises(ValueError, match='strictly increasing'):
    contact_kinematic_residuals_m_s(
      (0.0, 0.0),
      (0.0, 0.0),
      ((1.0, 0.0),),
    )
  ####
####


def test_field_contact_vector_keeps_signed_euler_rows_and_scales_contact() -> None:
  vector = assemble_field_contact_residual_vector(
    ((0.1, -0.2, 0.3, -0.4), (-0.5, 0.6, -0.7, 0.8)),
    (3.0,),
    contact_velocity_scale_m_s=5.0,
  )

  assert vector == pytest.approx(
    (0.1, -0.2, 0.3, -0.4, -0.5, 0.6, -0.7, 0.8, 0.6)
  )
####


def test_solver_result_exposes_measured_field_contact_vector() -> None:
  result = MocReflectedDomainCoupledEulerFreeBoundaryResult(
    status=MocReflectedDomainCoupledEulerFreeBoundaryStatus.FREE_BOUNDARY_FAILURE,
    request=None,
    residual_channels_by_cell=(
      (0.1, 0.2, 0.3, 0.4, 0.4),
      (0.5, 0.6, 0.7, 0.8, 0.8),
    ),
    signed_residual_channels_by_cell=(
      (0.1, -0.2, 0.3, -0.4, 0.4),
      (-0.5, 0.6, -0.7, 0.8, 0.8),
    ),
    velocity_u_by_cell_m_s=(3.0, 0.0),
    velocity_v_by_cell_m_s=(4.0, 2.0),
    free_boundary_signed_normal_velocity_residuals_m_s=(3.0,),
  )

  vector = result.field_contact_residual_vector

  assert vector is not None
  assert len(vector) == 4 * 2 + 1
  assert vector == pytest.approx(
    (0.1, -0.2, 0.3, -0.4, -0.5, 0.6, -0.7, 0.8, 0.6)
  )
####
