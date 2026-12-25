from __future__ import annotations

from exhaust_plume.models.moc.global_physical_closure import (
  _state_lineage_matches,
)
from exhaust_plume.models.moc.primitives import CharacteristicState


def test_state_lineage_applies_dimensionless_invariant_tolerance_to_mach() -> None:
  expected = CharacteristicState(0.0, 0.0, 0.0, 2.0, 1.4)
  actual = CharacteristicState(0.0, 0.0, 0.0, 2.0 + 5.0e-10, 1.4)

  assert not _state_lineage_matches(
    actual,
    expected,
    position_tolerance_m=1.0e-9,
    tangent_tolerance_rad=1.0e-8,
    invariant_tolerance=1.0e-10,
  )
####


def test_state_lineage_applies_dimensionless_invariant_tolerance_to_gamma() -> None:
  expected = CharacteristicState(0.0, 0.0, 0.0, 2.0, 1.4)
  actual = CharacteristicState(0.0, 0.0, 0.0, 2.0, 1.4 + 5.0e-10)

  assert not _state_lineage_matches(
    actual,
    expected,
    position_tolerance_m=1.0e-9,
    tangent_tolerance_rad=1.0e-8,
    invariant_tolerance=1.0e-10,
  )
####


def test_state_lineage_applies_angle_tolerance_independently_of_position() -> None:
  expected = CharacteristicState(0.0, 0.0, 0.0, 2.0, 1.4)
  actual = CharacteristicState(0.0, 0.0, 2.0e-8, 2.0, 1.4)

  assert not _state_lineage_matches(
    actual,
    expected,
    position_tolerance_m=1.0e-6,
    tangent_tolerance_rad=1.0e-8,
    invariant_tolerance=1.0e-10,
  )
####


def test_state_lineage_applies_position_tolerance_to_geometry() -> None:
  expected = CharacteristicState(0.0, 0.0, 0.0, 2.0, 1.4)
  actual = CharacteristicState(5.0e-10, 0.0, 0.0, 2.0, 1.4)

  assert not _state_lineage_matches(
    actual,
    expected,
    position_tolerance_m=1.0e-10,
    tangent_tolerance_rad=1.0e-8,
    invariant_tolerance=1.0e-10,
  )
####


def test_state_lineage_accepts_each_component_within_its_own_tolerance() -> None:
  expected = CharacteristicState(0.0, 0.0, 0.0, 2.0, 1.4)
  actual = CharacteristicState(
    5.0e-10,
    0.0,
    2.0e-9,
    2.0 + 5.0e-11,
    1.4 + 5.0e-11,
  )

  assert _state_lineage_matches(
    actual,
    expected,
    position_tolerance_m=1.0e-9,
    tangent_tolerance_rad=1.0e-8,
    invariant_tolerance=1.0e-10,
  )
####
