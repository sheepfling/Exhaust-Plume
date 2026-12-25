from dataclasses import replace

import pytest

from exhaust_plume.validation.moc_coupled_euler_outlet_asymptotic_residual import (
  MocCoupledEulerOutletAsymptoticResidual,
)


def _diagnostic() -> MocCoupledEulerOutletAsymptoticResidual:
  return MocCoupledEulerOutletAsymptoticResidual(
    source_closure_fingerprint='a' * 64,
    field_fingerprint='b' * 64,
    terminal_x_m=1.0,
    terminal_cell_indices=(0, 1),
    terminal_static_pressure_Pa=(101_000.0, 100_000.0),
    terminal_flow_angle_rad=(0.01, -0.02),
    terminal_normal_mach=(0.4, 0.8),
    pressure_target_Pa=100_000.0,
    pressure_residual_Pa=(1_000.0, 0.0),
    pressure_relative_residual=(0.01, 0.0),
    all_outward_subsonic=True,
  )
####


def test_outlet_diagnostic_rejects_subsonic_flag_mach_mismatch() -> None:
  with pytest.raises(ValueError, match='must agree with terminal_normal_mach'):
    replace(_diagnostic(), terminal_normal_mach=(0.4, 1.2))
  ####
####


def test_outlet_diagnostic_rejects_pressure_residual_mismatch() -> None:
  with pytest.raises(ValueError, match='must be derived from terminal pressure'):
    replace(_diagnostic(), pressure_residual_Pa=(999.0, 0.0))
  ####
####


def test_outlet_diagnostic_rejects_relative_pressure_residual_mismatch() -> None:
  with pytest.raises(ValueError, match='must be derived from terminal pressure'):
    replace(_diagnostic(), pressure_relative_residual=(0.02, 0.0))
  ####
####


def test_outlet_diagnostic_requires_sha256_lineage_fingerprints() -> None:
  with pytest.raises(ValueError, match='field_fingerprint must be a lowercase SHA-256'):
    replace(_diagnostic(), field_fingerprint='field')
  ####
####
