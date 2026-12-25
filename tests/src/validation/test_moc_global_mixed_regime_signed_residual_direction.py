from __future__ import annotations

import pytest

from exhaust_plume.validation.moc_global_mixed_regime_signed_residual_direction import (
  compute_reflected_domain_global_mixed_regime_signed_residual_direction_map,
)


def test_signed_residual_direction_uses_signed_channels_and_bounds_trust_region():
  direction = (
    compute_reflected_domain_global_mixed_regime_signed_residual_direction_map(
      (
        (2.0, -1.0, 0.5, 4.0, 9.0),
        (-1.0, 2.0, -0.5, -2.0, 3.0),
      ),
      component_weights=(1.0, 1.0, 1.0, 1.0),
      component_scales=(1.0, 1.0, 1.0, 1.0),
      trust_radius=0.25,
    )
  )

  assert direction.weighted_signed_residual_by_cell == pytest.approx((5.5, -1.5))
  assert direction.bounded_descent_direction_by_cell == pytest.approx(
    (-0.25, 1.5 / 5.5 * 0.25)
  )
  assert direction.composite_admission_magnitudes_by_cell == pytest.approx(
    (9.0, 3.0)
  )
  assert all(abs(value) <= 0.25 for value in direction.bounded_descent_direction_by_cell)
  assert direction.bounded_descent_direction_by_cell[0] < 0.0
  assert direction.bounded_descent_direction_by_cell[1] > 0.0
  assert direction.as_report()['direction_is_not_a_geometry_displacement'] is True
####


def test_signed_residual_direction_does_not_assign_a_sign_to_composite_channel():
  direction = (
    compute_reflected_domain_global_mixed_regime_signed_residual_direction_map(
      ((0.0, 0.0, 0.0, 0.0, 7.0),),
      trust_radius=0.5,
    )
  )

  assert direction.weighted_signed_residual_by_cell == (0.0,)
  assert direction.bounded_descent_direction_by_cell == (0.0,)
  assert direction.composite_admission_magnitudes_by_cell == (7.0,)
####


@pytest.mark.parametrize(
  ('rows', 'message'),
  (
    (((1.0, 2.0, 3.0, 4.0),), 'five-channel'),
    (((1.0, 2.0, 3.0, 4.0, -1.0),), 'composite magnitudes'),
  ),
)
def test_signed_residual_direction_rejects_invalid_maps(rows, message):
  with pytest.raises(ValueError, match=message):
    compute_reflected_domain_global_mixed_regime_signed_residual_direction_map(rows)
  ####
####


def test_signed_residual_direction_requires_a_positive_weight():
  with pytest.raises(ValueError, match='positive component'):
    compute_reflected_domain_global_mixed_regime_signed_residual_direction_map(
      ((1.0, 1.0, 1.0, 1.0, 1.0),),
      component_weights=(0.0, 0.0, 0.0, 0.0),
    )
  ####
####
