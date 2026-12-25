from __future__ import annotations

import pytest

from exhaust_plume.models.moc.global_mixed_regime_state_consumer import (
  apply_reflected_domain_global_mixed_regime_conservative_boundary_state_profile_offset,
)
from exhaust_plume.validation.moc_global_mixed_regime_signed_residual_direction import (
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult,
  MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus,
  compute_reflected_domain_global_mixed_regime_signed_residual_direction_map,
)
from exhaust_plume.validation.moc_global_mixed_regime_solver_owned_coupled_state_update import (
  _orient_state_profile_direction_offsets,
  _signed_state_profile_direction_offsets,
)


def test_state_profile_direction_offset_preserves_exact_cell_frame() -> None:
  profile = (
    (1.0, 2.0, 3.0, 10.0),
    (2.0, 4.0, 6.0, 20.0),
  )
  offsets = (
    (0.1, -0.2, 0.3, -0.4),
    (-0.5, 0.6, -0.7, 0.8),
  )

  assert apply_reflected_domain_global_mixed_regime_conservative_boundary_state_profile_offset(
    profile,
    offsets,
  ) == (
    (1.1, 1.8, 3.3, 9.6),
    (1.5, 4.6, 5.3, 20.8),
  )
####


def test_state_profile_direction_offset_rejects_frame_mismatch() -> None:
  with pytest.raises(ValueError, match='align one-to-one'):
    apply_reflected_domain_global_mixed_regime_conservative_boundary_state_profile_offset(
      ((1.0, 2.0, 3.0, 10.0),),
      (),
    )
  ####

  with pytest.raises(ValueError, match='four-component'):
    apply_reflected_domain_global_mixed_regime_conservative_boundary_state_profile_offset(
      ((1.0, 2.0, 3.0, 10.0),),
      ((0.1, 0.2, 0.3),),
    )
  ####
####


def test_signed_direction_is_decomposed_into_four_state_components() -> None:
  direction_map = compute_reflected_domain_global_mixed_regime_signed_residual_direction_map(
    (
      (2.0, -1.0, 0.5, -0.25, 2.0),
      (-1.0, 0.5, -0.25, 0.125, 1.0),
    ),
    trust_radius=0.5,
  )
  direction = MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult(
    status=(
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus
      .CONVERGED_RESEARCH_SIGNED_DIRECTION
    ),
    request=None,
    direction_map=direction_map,
    independent_replay_verified=True,
    direction_consumed=True,
  )

  assert _signed_state_profile_direction_offsets(
    direction,
    gain=0.1,
    transverse_cell_count=1,
  ) == (
    (-0.08, 0.04, -0.02, 0.01),
    (0.04, -0.02, 0.01, -0.005),
  )
####


def test_state_profile_direction_orientation_is_explicit_and_exact() -> None:
  offsets = ((0.1, -0.2, 0.3, -0.4), (-0.5, 0.6, -0.7, 0.8))

  assert _orient_state_profile_direction_offsets(offsets, 1) == offsets
  assert _orient_state_profile_direction_offsets(offsets, -1) == (
    (-0.1, 0.2, -0.3, 0.4),
    (0.5, -0.6, 0.7, -0.8),
  )
  with pytest.raises(ValueError, match='must be -1 or 1'):
    _orient_state_profile_direction_offsets(offsets, 0)
  ####
####


def test_signed_direction_reduces_axial_major_transverse_cells_without_regridding() -> None:
  direction_map = compute_reflected_domain_global_mixed_regime_signed_residual_direction_map(
    (
      (2.0, 0.0, 0.0, 0.0, 2.0),
      (0.0, 2.0, 0.0, 0.0, 2.0),
      (-1.0, 0.0, 0.0, 0.0, 1.0),
      (0.0, -1.0, 0.0, 0.0, 1.0),
    ),
    trust_radius=1.0,
  )
  direction = MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionResult(
    status=(
      MocReflectedDomainGlobalMixedRegimeSignedResidualDirectionStatus
      .CONVERGED_RESEARCH_SIGNED_DIRECTION
    ),
    request=None,
    direction_map=direction_map,
    independent_replay_verified=True,
    direction_consumed=True,
  )

  assert _signed_state_profile_direction_offsets(
    direction,
    gain=0.1,
    transverse_cell_count=2,
  ) == (
    (-0.05, -0.05, 0.0, 0.0),
    (0.025, 0.025, 0.0, 0.0),
  )
####
