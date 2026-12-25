from __future__ import annotations

import pytest

from exhaust_plume.validation.moc_global_mixed_regime_upstream_conservative_reconciliation import (
    _contains,
)


@pytest.mark.parametrize("size_m", (1.0, 10.0))
@pytest.mark.parametrize("clockwise", (False, True))
def test_convex_cell_tolerance_is_a_perpendicular_distance(
    size_m: float,
    clockwise: bool,
) -> None:
    tolerance_m = 1.0e-8
    polygon = (
        (0.0, 0.0),
        (size_m, 0.0),
        (size_m, size_m),
        (0.0, size_m),
    )
    if clockwise:
        polygon = tuple(reversed(polygon))
    ####

    assert _contains((0.5 * size_m, 0.5 * size_m), polygon, tolerance_m)
    assert _contains((-0.5 * tolerance_m, 0.5 * size_m), polygon, tolerance_m)
    assert not _contains((-2.0 * tolerance_m, 0.5 * size_m), polygon, tolerance_m)
    assert _contains((0.0, 0.5 * size_m), polygon, 0.0)
####


def test_degenerate_cell_polygon_does_not_cover_points() -> None:
    polygon = ((0.0, 0.0), (1.0, 0.0), (2.0, 0.0))

    assert not _contains((1.0, 0.0), polygon, 1.0e-8)
####


@pytest.mark.parametrize("tolerance_m", (-1.0, float("nan"), float("inf")))
def test_cell_inclusion_rejects_invalid_distance_tolerance(
    tolerance_m: float,
) -> None:
    polygon = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))

    with pytest.raises(ValueError, match="tolerance_m must be finite and nonnegative"):
        _contains((0.5, 0.5), polygon, tolerance_m)
    ####
####
