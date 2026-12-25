from __future__ import annotations

import pytest

from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocReflectedDomainCoupledEulerInletBoundaryMode,
)
from exhaust_plume.models.moc.global_coupled_downstream import (
  _select_default_inlet_boundary_mode,
)


@pytest.mark.parametrize(
  ('mach_values', 'expected'),
  (
    (
      (0.31, 0.68, 0.94),
      MocReflectedDomainCoupledEulerInletBoundaryMode.SUBSONIC_CHARACTERISTIC,
    ),
    (
      (1.03, 1.2, 2.4),
      MocReflectedDomainCoupledEulerInletBoundaryMode.FULL_STATE_RUSANOV,
    ),
  ),
)
def test_automatic_inlet_mode_matches_uniform_characteristic_regime(
  mach_values: tuple[float, ...],
  expected: MocReflectedDomainCoupledEulerInletBoundaryMode,
) -> None:
  assert _select_default_inlet_boundary_mode(mach_values) is expected
####


@pytest.mark.parametrize(
  'mach_values',
  (
    (),
    (0.7, 1.0),
    (0.7, 1.2),
    (float('nan'), 1.2),
    (-0.1, -0.2),
  ),
)
def test_automatic_inlet_mode_rejects_mixed_sonic_or_invalid_trace(
  mach_values: tuple[float, ...],
) -> None:
  with pytest.raises(ValueError):
    _select_default_inlet_boundary_mode(mach_values)
  ####
####
