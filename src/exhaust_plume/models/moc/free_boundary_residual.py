"""Geometry-aware kinematic residuals for an inviscid plume contact."""

from __future__ import annotations

from math import hypot, isfinite
from typing import Sequence


def contact_kinematic_residuals_m_s(
  x_stations_m: Sequence[float],
  contact_ordinates_m: Sequence[float],
  face_velocities_m_s: Sequence[tuple[float, float]],
) -> tuple[float, ...]:
  """Return the outward normal velocity on each x-monotone contact panel.

  Coordinates are ordered from the fixed inlet ordinate downstream. The
  velocity for panel ``i`` is the declared trace reconstruction for that
  panel. Zero residual means the flow is tangent to the contact.
  """

  x_values = tuple(float(value) for value in x_stations_m)
  y_values = tuple(float(value) for value in contact_ordinates_m)
  velocity_vectors = tuple(
    tuple(float(component) for component in velocity)
    for velocity in face_velocities_m_s
  )
  if any(len(velocity) != 2 for velocity in velocity_vectors):
    raise ValueError('each contact velocity must have two components')
  ####
  velocities = tuple(
    (velocity[0], velocity[1])
    for velocity in velocity_vectors
  )
  if len(x_values) < 2:
    raise ValueError('contact requires at least two axial stations')
  ####
  if len(y_values) != len(x_values):
    raise ValueError('contact ordinates must align with axial stations')
  ####
  if len(velocities) != len(x_values) - 1:
    raise ValueError('contact velocities must align with contact panels')
  ####
  if any(not isfinite(value) for value in (*x_values, *y_values)):
    raise ValueError('contact coordinates must be finite')
  ####
  if any(not isfinite(value) for velocity in velocities for value in velocity):
    raise ValueError('contact velocities must be finite')
  ####
  if any(right <= left for left, right in zip(x_values, x_values[1:])):
    raise ValueError('contact axial stations must be strictly increasing')
  ####

  residuals: list[float] = []
  for (u_m_s, v_m_s), x0, x1, y0, y1 in zip(
    velocities,
    x_values[:-1],
    x_values[1:],
    y_values[:-1],
    y_values[1:],
    strict=True,
  ):
    delta_x = x1 - x0
    delta_y = y1 - y0
    length = hypot(delta_x, delta_y)
    if not isfinite(length) or length <= 0.0:
      raise ValueError('contact panel must have positive finite length')
    ####
    normal_x = -delta_y / length
    normal_y = delta_x / length
    residuals.append(u_m_s * normal_x + v_m_s * normal_y)
  ####
  return tuple(residuals)
####


def assemble_field_contact_residual_vector(
  signed_euler_residuals_by_cell: Sequence[Sequence[float]],
  signed_contact_normal_velocity_residuals_m_s: Sequence[float],
  *,
  contact_velocity_scale_m_s: float,
) -> tuple[float, ...]:
  """Pack four signed Euler rows per cell followed by scaled contact rows.

  The returned ordering matches the current residual channel ordering and
  preserves signs for a nonlinear solver or an independent Jacobian audit.
  """

  cell_rows = tuple(
    tuple(float(value) for value in row)
    for row in signed_euler_residuals_by_cell
  )
  contact_rows = tuple(
    float(value)
    for value in signed_contact_normal_velocity_residuals_m_s
  )
  velocity_scale = float(contact_velocity_scale_m_s)
  if not cell_rows or any(len(row) != 4 for row in cell_rows):
    raise ValueError('each Euler cell must contribute four signed residuals')
  ####
  if not contact_rows:
    raise ValueError('the field/contact system requires contact residual rows')
  ####
  if any(not isfinite(value) for row in cell_rows for value in row):
    raise ValueError('Euler residual components must be finite')
  ####
  if any(not isfinite(value) for value in contact_rows):
    raise ValueError('contact residual components must be finite')
  ####
  if not isfinite(velocity_scale) or velocity_scale <= 0.0:
    raise ValueError('contact velocity scale must be finite and positive')
  ####
  return tuple(
    value
    for row in cell_rows
    for value in row
  ) + tuple(value / velocity_scale for value in contact_rows)
####
