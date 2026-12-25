"""Research-only characteristic net from a full-height planar startline.

This Cauchy construction advances the two characteristic families supplied by
one source-bound nozzle profile. It does not solve the ambient free boundary,
reflect waves from that boundary, locate a shock, or establish global plume
closure.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite

from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.models.moc.planar_nozzle_startline import (
    MocPlanarNozzleStartlineResult,
)
from exhaust_plume.models.moc.rotational_characteristics import (
    MocRotationalCharacteristicPointResult,
    MocRotationalCharacteristicState,
    MocRotationalCharacteristicStatus,
    rotational_interior_characteristic_point,
)
from exhaust_plume.models.moc.rotational_field import (
    MocRotationalCharacteristicOrientation,
    classify_rotational_characteristic_front,
)
from exhaust_plume.models.moc.topology import MocTopologyResult, validate_moc_mesh
from exhaust_plume.models.moc.zone import MocCharacteristicCell

__all__ = (
    "MocPlanarCauchyNetNode",
    "MocPlanarCauchyNetResult",
    "MocPlanarCauchyNetStatus",
    "march_planar_nozzle_cauchy_net",
)


class MocPlanarCauchyNetStatus(str, Enum):
    """Outcome for the bounded two-family net from a planar nozzle startline."""

    CONVERGED_OPEN_NET = "converged-open-planar-cauchy-net"
    INVALID_INPUT = "invalid_input"
    UNSUPPORTED_STARTLINE = "planar-cauchy-startline-unsupported"
    CHARACTERISTIC_ORIENTATION_FAILURE = "planar-cauchy-characteristic-orientation-failure"
    INTERSECTION_FAILURE = "planar-cauchy-characteristic-intersection-failure"
    FRONT_ORDER_FAILURE = "planar-cauchy-front-order-failure"
    CELL_GEOMETRY_FAILURE = "planar-cauchy-cell-geometry-failure"
    TOPOLOGY_FAILURE = "planar-cauchy-net-topology-failure"
####




@dataclass(frozen=True, slots=True)
class MocPlanarCauchyNetNode:
    """One intersection with its original sources and immediate parents."""

    layer_index: int
    interval_index: int
    plus_source_index: int
    minus_source_index: int
    plus_parent_layer_index: int
    plus_parent_front_index: int
    minus_parent_layer_index: int
    minus_parent_front_index: int
    point_result: MocRotationalCharacteristicPointResult

    def __post_init__(self) -> None:
        for name in (
            "layer_index",
            "interval_index",
            "plus_source_index",
            "minus_source_index",
            "plus_parent_front_index",
            "minus_parent_front_index",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
            ####
        ####
        for name in ("plus_parent_layer_index", "minus_parent_layer_index"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer layer index")
            ####
        ####
        expected_parent_layer_index = self.layer_index - 1
        if self.plus_parent_layer_index != expected_parent_layer_index or self.minus_parent_layer_index != expected_parent_layer_index:
            raise ValueError("parent layer indices must identify the immediately preceding front")
        ####
        if self.plus_parent_front_index >= self.minus_parent_front_index:
            raise ValueError("parent front indices must advance from lower to upper y")
        ####
        if self.plus_parent_front_index != self.interval_index or self.minus_parent_front_index != self.interval_index + 1:
            raise ValueError("each node must reference its adjacent parent-front states")
        ####
        if self.plus_source_index >= self.minus_source_index:
            raise ValueError("Cauchy node source indices must advance from lower to upper y")
        ####
        if not isinstance(self.point_result, MocRotationalCharacteristicPointResult):
            raise TypeError("point_result must be a rotational characteristic point result")
        ####
        if not self.point_result.converged:
            raise ValueError("a retained Cauchy net node must have a converged point result")
        ####
    ####


    @property
    def state(self) -> MocRotationalCharacteristicState:
        if self.point_result.state is None:
            raise ValueError("failed Cauchy net node has no state")
        ####
        return self.point_result.state
    ####


    @property
    def point_m(self) -> tuple[float, float]:
        if self.point_result.point_m is None:
            raise ValueError("failed Cauchy net node has no point")
        ####
        return self.point_result.point_m
    ####
####





@dataclass(frozen=True, slots=True)
class MocPlanarCauchyNetResult:
    """Source-bound triangular MOC net with explicit open-closure limits."""

    status: MocPlanarCauchyNetStatus
    startline_digest_sha256: str | None
    profile_digest_sha256: str | None
    source_reference: str | None
    source_sha256: str | None
    startline_x_m: float | None
    initial_front: tuple[MocRotationalCharacteristicState, ...]
    fronts: tuple[tuple[MocRotationalCharacteristicState, ...], ...]
    nodes: tuple[MocPlanarCauchyNetNode, ...]
    cells: tuple[MocCharacteristicCell, ...]
    topology: MocTopologyResult
    requested_layer_count: int
    completed_layer_count: int
    minimum_forward_margin_m: float | None
    initial_front_orientation: MocRotationalCharacteristicOrientation | None
    failed_layer_index: int | None
    failed_interval_index: int | None
    message: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.status, MocPlanarCauchyNetStatus):
            raise TypeError("status must be a MocPlanarCauchyNetStatus")
        ####
        for name in ("startline_digest_sha256", "profile_digest_sha256", "source_sha256"):
            digest = getattr(self, name)
            if digest is None:
                continue
            ####
            normalized = str(digest).lower()
            if len(normalized) != 64 or any(char not in "0123456789abcdef" for char in normalized):
                raise ValueError(f"{name} must be a SHA-256 digest when supplied")
            ####
            object.__setattr__(self, name, normalized)
        ####
        if self.source_reference is not None:
            value = str(self.source_reference).strip()
            if not value:
                raise ValueError("source_reference must not be empty when supplied")
            ####
            object.__setattr__(self, "source_reference", value)
        ####
        if self.startline_x_m is not None:
            x_value = float(self.startline_x_m)
            if not isfinite(x_value):
                raise ValueError("startline_x_m must be finite when supplied")
            ####
            object.__setattr__(self, "startline_x_m", x_value)
        ####
        for name in ("requested_layer_count", "completed_layer_count"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
            ####
        ####
        if self.completed_layer_count > self.requested_layer_count:
            raise ValueError("completed layer count cannot exceed requested layer count")
        ####
        for name in ("failed_layer_index", "failed_interval_index"):
            value = getattr(self, name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                raise ValueError(f"{name} must be a non-negative integer when supplied")
            ####
        ####
        if self.minimum_forward_margin_m is not None:
            margin = float(self.minimum_forward_margin_m)
            if not isfinite(margin) or margin <= 0.0:
                raise ValueError("minimum_forward_margin_m must be finite and positive")
            ####
            object.__setattr__(self, "minimum_forward_margin_m", margin)
        ####
        if self.initial_front_orientation is not None and not isinstance(
            self.initial_front_orientation,
            MocRotationalCharacteristicOrientation,
        ):
            raise TypeError("initial_front_orientation must be a MOC orientation or None")
        ####
        if not isinstance(self.topology, MocTopologyResult):
            raise TypeError("topology must be a MocTopologyResult")
        ####
        initial = tuple(self.initial_front)
        if any(not isinstance(state, MocRotationalCharacteristicState) for state in initial):
            raise TypeError("initial_front must contain rotational characteristic states")
        ####
        object.__setattr__(self, "initial_front", initial)
        fronts = tuple(tuple(front) for front in self.fronts)
        if any(not isinstance(state, MocRotationalCharacteristicState) for front in fronts for state in front):
            raise TypeError("fronts must contain rotational characteristic states")
        ####
        object.__setattr__(self, "fronts", fronts)
        nodes = tuple(self.nodes)
        if any(not isinstance(node, MocPlanarCauchyNetNode) for node in nodes):
            raise TypeError("nodes must contain MocPlanarCauchyNetNode values")
        ####
        object.__setattr__(self, "nodes", nodes)
        nodes_by_location = {(node.layer_index, node.interval_index): node for node in nodes}
        if len(nodes_by_location) != len(nodes):
            raise ValueError("Cauchy net nodes must have unique layer and interval indices")
        ####
        for node in nodes:
            if node.layer_index >= self.completed_layer_count:
                raise ValueError("retained nodes must belong to a completed layer")
            ####
            output_front_index = node.layer_index + 1
            if output_front_index >= len(fronts):
                raise ValueError("retained node has no matching output front")
            ####
            if node.interval_index >= len(fronts[output_front_index]):
                raise ValueError("retained node interval is outside its output front")
            ####
            if node.state != fronts[output_front_index][node.interval_index]:
                raise ValueError("retained node state must match its output-front state")
            ####
            if node.plus_parent_layer_index == -1:
                parent_front = initial
                if node.plus_source_index != node.plus_parent_front_index or node.minus_source_index != node.minus_parent_front_index:
                    raise ValueError("first-layer source indices must match startline parent indices")
                ####
            else:
                if node.plus_parent_layer_index >= len(fronts):
                    raise ValueError("retained node parent layer is missing")
                ####
                parent_front = fronts[node.plus_parent_layer_index]
                plus_parent = nodes_by_location.get((node.plus_parent_layer_index, node.plus_parent_front_index))
                minus_parent = nodes_by_location.get((node.minus_parent_layer_index, node.minus_parent_front_index))
                if plus_parent is None or minus_parent is None:
                    raise ValueError("retained node must reference existing parent nodes")
                ####
                if node.plus_source_index != plus_parent.plus_source_index or node.minus_source_index != minus_parent.minus_source_index:
                    raise ValueError("retained node source indices must follow parent-family lineage")
                ####
            ####
            if node.plus_parent_front_index >= len(parent_front) or node.minus_parent_front_index >= len(parent_front):
                raise ValueError("retained node parent index is outside its source front")
            ####
        ####
        cells = tuple(self.cells)
        if any(not isinstance(cell, MocCharacteristicCell) for cell in cells):
            raise TypeError("cells must contain MocCharacteristicCell values")
        ####
        object.__setattr__(self, "cells", cells)
        object.__setattr__(self, "message", str(self.message))
        if self.status is MocPlanarCauchyNetStatus.CONVERGED_OPEN_NET:
            if len(fronts) != self.completed_layer_count + 1 or self.completed_layer_count != self.requested_layer_count or not cells or not self.topology.forms_closed_zone:
                raise ValueError("a converged Cauchy net requires complete connected mesh topology")
            ####
        ####
    ####


    @property
    def converged(self) -> bool:
        return self.status is MocPlanarCauchyNetStatus.CONVERGED_OPEN_NET
    ####


    @property
    def physical_validation_verified(self) -> bool:
        return False
    ####


    @property
    def physical_closure_verified(self) -> bool:
        return False
    ####


    @property
    def production_claim_allowed(self) -> bool:
        return False
    ####


    def as_report(self) -> dict[str, object]:
        return {
            "status": self.status.value,
            "converged": self.converged,
            "startline_digest_sha256": self.startline_digest_sha256,
            "profile_digest_sha256": self.profile_digest_sha256,
            "source_reference": self.source_reference,
            "source_sha256": self.source_sha256,
            "startline_x_m": self.startline_x_m,
            "requested_layer_count": self.requested_layer_count,
            "completed_layer_count": self.completed_layer_count,
            "initial_sample_count": len(self.initial_front),
            "front_sample_counts": [len(front) for front in self.fronts],
            "node_count": len(self.nodes),
            "cell_count": len(self.cells),
            "source_pairs": [[node.plus_source_index, node.minus_source_index] for node in self.nodes],
            "node_lineage": [
                {
                    "layer_index": node.layer_index,
                    "interval_index": node.interval_index,
                    "source_indices": [node.plus_source_index, node.minus_source_index],
                    "plus_parent": [node.plus_parent_layer_index, node.plus_parent_front_index],
                    "minus_parent": [node.minus_parent_layer_index, node.minus_parent_front_index],
                }
                for node in self.nodes
            ],
            "minimum_forward_margin_m": self.minimum_forward_margin_m,
            "initial_front_orientation": (None if self.initial_front_orientation is None else self.initial_front_orientation.value),
            "failed_layer_index": self.failed_layer_index,
            "failed_interval_index": self.failed_interval_index,
            "topology": {
                "status": self.topology.status.value,
                "connected": self.topology.connected,
                "forms_closed_zone": self.topology.forms_closed_zone,
                "boundary_edge_count": self.topology.boundary_edge_count,
                "boundary_component_count": self.topology.boundary_component_count,
                "nonmanifold_edge_count": self.topology.nonmanifold_edge_count,
            },
            "physical_validation_verified": self.physical_validation_verified,
            "physical_closure_verified": self.physical_closure_verified,
            "production_claim_allowed": self.production_claim_allowed,
            "message": self.message,
        }
    ####
####





def _make_result(
    status: MocPlanarCauchyNetStatus,
    message: str,
    *,
    startline: MocPlanarNozzleStartlineResult | None = None,
    fronts: tuple[tuple[MocRotationalCharacteristicState, ...], ...] = (),
    nodes: tuple[MocPlanarCauchyNetNode, ...] = (),
    cells: tuple[MocCharacteristicCell, ...] = (),
    requested_layer_count: int = 0,
    completed_layer_count: int = 0,
    minimum_forward_margin_m: float | None = None,
    initial_front_orientation: MocRotationalCharacteristicOrientation | None = None,
    failed_layer_index: int | None = None,
    failed_interval_index: int | None = None,
) -> MocPlanarCauchyNetResult:
    initial = () if startline is None else tuple(startline.states)
    topology = validate_moc_mesh(cells)
    return MocPlanarCauchyNetResult(
        status=status,
        startline_digest_sha256=(None if startline is None else canonical_digest(startline.as_report())),
        profile_digest_sha256=(None if startline is None else startline.profile_digest_sha256),
        source_reference=None if startline is None else startline.source_reference,
        source_sha256=None if startline is None else startline.source_sha256,
        startline_x_m=None if startline is None else startline.x_m,
        initial_front=initial,
        fronts=(() if startline is None or not initial else (initial, *tuple(tuple(front) for front in fronts))),
        nodes=nodes,
        cells=cells,
        topology=topology,
        requested_layer_count=requested_layer_count,
        completed_layer_count=completed_layer_count,
        minimum_forward_margin_m=minimum_forward_margin_m,
        initial_front_orientation=initial_front_orientation,
        failed_layer_index=failed_layer_index,
        failed_interval_index=failed_interval_index,
        message=message,
    )
####




def march_planar_nozzle_cauchy_net(
    startline: MocPlanarNozzleStartlineResult,
    *,
    maximum_layers: int | None = None,
    position_tolerance_m: float = 1.0e-10,
    compatibility_tolerance: float = 1.0e-10,
) -> MocPlanarCauchyNetResult:
    """March both characteristic families through a full-height startline.

    Source stations are ordered from lower to upper lip. Each interior node is
    formed from C+ of the lower-y source and C- of the upper-y source. Repeated
    layers preserve the original source-index pair for every node and stop when
    the requested finite interaction net is assembled. The topological mesh
    does not imply a free-boundary, shock, ambient, centerline, or global flow
    closure.
    """

    if not isinstance(startline, MocPlanarNozzleStartlineResult):
        return _make_result(
            MocPlanarCauchyNetStatus.INVALID_INPUT,
            "startline must be a MocPlanarNozzleStartlineResult",
        )
    ####
    for name, value in (
        ("position_tolerance_m", position_tolerance_m),
        ("compatibility_tolerance", compatibility_tolerance),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be finite and positive")
        ####
        if not isfinite(float(value)) or float(value) <= 0.0:
            raise ValueError(f"{name} must be finite and positive")
        ####
    ####
    position_tolerance = float(position_tolerance_m)
    compatibility = float(compatibility_tolerance)
    initial = tuple(startline.states)
    if not startline.converged or len(initial) < 3:
        return _make_result(
            MocPlanarCauchyNetStatus.UNSUPPORTED_STARTLINE,
            "Cauchy net requires a converged full-height planar startline",
            startline=startline,
        )
    ####
    if any(abs(state.x_m - startline.x_m) > position_tolerance for state in initial):
        return _make_result(
            MocPlanarCauchyNetStatus.INVALID_INPUT,
            "all full-height startline states must share one axial coordinate",
            startline=startline,
        )
    ####
    if maximum_layers is None:
        layer_limit = len(initial) - 1
    else:
        if isinstance(maximum_layers, bool) or not isinstance(maximum_layers, int) or not 1 <= maximum_layers <= len(initial) - 1:
            raise ValueError("maximum_layers must be an integer from 1 through station_count - 1")
        ####
        layer_limit = maximum_layers
    ####
    try:
        orientation = classify_rotational_characteristic_front(initial)
    except ValueError as error:
        return _make_result(
            MocPlanarCauchyNetStatus.INVALID_INPUT,
            str(error),
            startline=startline,
            requested_layer_count=layer_limit,
        )
    ####
    if orientation is not MocRotationalCharacteristicOrientation.TWO_FAMILY_FORWARD_CAUCHY:
        return _make_result(
            MocPlanarCauchyNetStatus.CHARACTERISTIC_ORIENTATION_FAILURE,
            "full-height startline is not a consistently two-family forward Cauchy boundary",
            startline=startline,
            requested_layer_count=layer_limit,
            initial_front_orientation=orientation,
        )
    ####

    fronts: list[tuple[MocRotationalCharacteristicState, ...]] = []
    source_pairs: list[tuple[int, int]] = [(index, index) for index in range(len(initial))]
    nodes: list[MocPlanarCauchyNetNode] = []
    cells: list[MocCharacteristicCell] = []
    forward_margins: list[float] = []
    current = initial

    for layer_index in range(layer_limit):
        if len(current) < 2:
            return _make_result(
                MocPlanarCauchyNetStatus.INVALID_INPUT,
                "requested Cauchy layer count exceeds the remaining source support",
                startline=startline,
                fronts=tuple(fronts),
                nodes=tuple(nodes),
                cells=tuple(cells),
                requested_layer_count=layer_limit,
                completed_layer_count=layer_index,
                minimum_forward_margin_m=min(forward_margins, default=None),
                initial_front_orientation=orientation,
                failed_layer_index=layer_index,
            )
        ####
        layer_nodes: list[MocPlanarCauchyNetNode] = []
        next_front: list[MocRotationalCharacteristicState] = []
        next_pairs: list[tuple[int, int]] = []
        for interval_index, (lower, upper) in enumerate(zip(current[:-1], current[1:])):
            point_result = rotational_interior_characteristic_point(
                lower,
                upper,
                position_tolerance_m=position_tolerance,
                compatibility_tolerance=compatibility,
            )
            if not point_result.converged or point_result.state is None or point_result.point_m is None:
                status = (
                    MocPlanarCauchyNetStatus.INTERSECTION_FAILURE
                    if point_result.status is MocRotationalCharacteristicStatus.GEOMETRY_FAILURE
                    else MocPlanarCauchyNetStatus.CHARACTERISTIC_ORIENTATION_FAILURE
                )
                return _make_result(
                    status,
                    f"Cauchy layer {layer_index}, interval {interval_index} failed: {point_result.message}",
                    startline=startline,
                    fronts=tuple(fronts),
                    nodes=tuple(nodes),
                    cells=tuple(cells),
                    requested_layer_count=layer_limit,
                    completed_layer_count=layer_index,
                    minimum_forward_margin_m=min(forward_margins, default=None),
                    initial_front_orientation=orientation,
                    failed_layer_index=layer_index,
                    failed_interval_index=interval_index,
                )
            ####
            point_x, point_y = point_result.point_m
            if point_x <= max(lower.x_m, upper.x_m) + position_tolerance:
                return _make_result(
                    MocPlanarCauchyNetStatus.INTERSECTION_FAILURE,
                    f"Cauchy layer {layer_index}, interval {interval_index} has no forward margin",
                    startline=startline,
                    fronts=tuple(fronts),
                    nodes=tuple(nodes),
                    cells=tuple(cells),
                    requested_layer_count=layer_limit,
                    completed_layer_count=layer_index,
                    minimum_forward_margin_m=min(forward_margins, default=None),
                    initial_front_orientation=orientation,
                    failed_layer_index=layer_index,
                    failed_interval_index=interval_index,
                )
            ####
            if not lower.y_m + position_tolerance < point_y < upper.y_m - position_tolerance:
                return _make_result(
                    MocPlanarCauchyNetStatus.FRONT_ORDER_FAILURE,
                    f"Cauchy layer {layer_index}, interval {interval_index} intersection leaves its source bracket",
                    startline=startline,
                    fronts=tuple(fronts),
                    nodes=tuple(nodes),
                    cells=tuple(cells),
                    requested_layer_count=layer_limit,
                    completed_layer_count=layer_index,
                    minimum_forward_margin_m=min(forward_margins, default=None),
                    initial_front_orientation=orientation,
                    failed_layer_index=layer_index,
                    failed_interval_index=interval_index,
                )
            ####
            source_pair = (source_pairs[interval_index][0], source_pairs[interval_index + 1][1])
            if source_pair[0] >= source_pair[1]:
                return _make_result(
                    MocPlanarCauchyNetStatus.INVALID_INPUT,
                    f"Cauchy layer {layer_index}, interval {interval_index} lost source-family order",
                    startline=startline,
                    fronts=tuple(fronts),
                    nodes=tuple(nodes),
                    cells=tuple(cells),
                    requested_layer_count=layer_limit,
                    completed_layer_count=layer_index,
                    minimum_forward_margin_m=min(forward_margins, default=None),
                    initial_front_orientation=orientation,
                    failed_layer_index=layer_index,
                    failed_interval_index=interval_index,
                )
            ####
            margin = point_x - max(lower.x_m, upper.x_m)
            forward_margins.append(margin)
            next_front.append(point_result.state)
            next_pairs.append(source_pair)
            layer_nodes.append(
                MocPlanarCauchyNetNode(
                    layer_index=layer_index,
                    interval_index=interval_index,
                    plus_source_index=source_pair[0],
                    minus_source_index=source_pair[1],
                    plus_parent_layer_index=layer_index - 1,
                    plus_parent_front_index=interval_index,
                    minus_parent_layer_index=layer_index - 1,
                    minus_parent_front_index=interval_index + 1,
                    point_result=point_result,
                )
            )
        ####

        if any(next_front[index + 1].y_m <= next_front[index].y_m + position_tolerance for index in range(len(next_front) - 1)):
            return _make_result(
                MocPlanarCauchyNetStatus.FRONT_ORDER_FAILURE,
                f"Cauchy layer {layer_index} intersections do not form an increasing-y front",
                startline=startline,
                fronts=tuple(fronts),
                nodes=tuple(nodes),
                cells=tuple(cells),
                requested_layer_count=layer_limit,
                completed_layer_count=layer_index,
                minimum_forward_margin_m=min(forward_margins, default=None),
                initial_front_orientation=orientation,
                failed_layer_index=layer_index,
            )
        ####
        if len(next_front) > 1:
            next_orientation = classify_rotational_characteristic_front(next_front)
            if next_orientation is not MocRotationalCharacteristicOrientation.TWO_FAMILY_FORWARD_CAUCHY:
                return _make_result(
                    MocPlanarCauchyNetStatus.CHARACTERISTIC_ORIENTATION_FAILURE,
                    f"Cauchy layer {layer_index} loses two-family forward orientation: {next_orientation.value}",
                    startline=startline,
                    fronts=tuple(fronts),
                    nodes=tuple(nodes),
                    cells=tuple(cells),
                    requested_layer_count=layer_limit,
                    completed_layer_count=layer_index,
                    minimum_forward_margin_m=min(forward_margins, default=None),
                    initial_front_orientation=orientation,
                    failed_layer_index=layer_index,
                )
            ####
        ####

        layer_cells: list[MocCharacteristicCell] = []
        try:
            for interval_index in range(len(next_front)):
                if interval_index == 0:
                    vertices = (
                        (current[0].x_m, current[0].y_m),
                        (current[1].x_m, current[1].y_m),
                        (next_front[0].x_m, next_front[0].y_m),
                    )
                else:
                    vertices = (
                        (current[interval_index].x_m, current[interval_index].y_m),
                        (current[interval_index + 1].x_m, current[interval_index + 1].y_m),
                        (next_front[interval_index].x_m, next_front[interval_index].y_m),
                        (next_front[interval_index - 1].x_m, next_front[interval_index - 1].y_m),
                    )
                ####
                layer_cells.append(
                    MocCharacteristicCell(
                        cell_index=len(cells) + len(layer_cells),
                        cell_kind=f"planar-cauchy-characteristic-layer-{layer_index}",
                        vertices_xr_m=vertices,
                        centerline_indices=(),
                        boundary_indices=(interval_index, interval_index + 1),
                    )
                )
            ####
        except ValueError as error:
            return _make_result(
                MocPlanarCauchyNetStatus.CELL_GEOMETRY_FAILURE,
                f"Cauchy layer {layer_index} cell geometry failed: {error}",
                startline=startline,
                fronts=tuple(fronts),
                nodes=tuple(nodes),
                cells=tuple(cells),
                requested_layer_count=layer_limit,
                completed_layer_count=layer_index,
                minimum_forward_margin_m=min(forward_margins, default=None),
                initial_front_orientation=orientation,
                failed_layer_index=layer_index,
            )
        ####
        fronts.append(tuple(next_front))
        nodes.extend(layer_nodes)
        cells.extend(layer_cells)
        current = tuple(next_front)
        source_pairs = next_pairs
    ####

    topology = validate_moc_mesh(cells)
    if not topology.connected or topology.nonmanifold_edge_count != 0 or not topology.forms_closed_zone:
        return _make_result(
            MocPlanarCauchyNetStatus.TOPOLOGY_FAILURE,
            f"Cauchy characteristic net topology failed: {topology.message}",
            startline=startline,
            fronts=tuple(fronts),
            nodes=tuple(nodes),
            cells=tuple(cells),
            requested_layer_count=layer_limit,
            completed_layer_count=len(fronts),
            minimum_forward_margin_m=min(forward_margins, default=None),
            initial_front_orientation=orientation,
        )
    ####
    return _make_result(
        MocPlanarCauchyNetStatus.CONVERGED_OPEN_NET,
        "source-bound two-family planar Cauchy net assembled; free-boundary, shock, ambient, centerline, and global closure remain unevaluated",
        startline=startline,
        fronts=tuple(fronts),
        nodes=tuple(nodes),
        cells=tuple(cells),
        requested_layer_count=layer_limit,
        completed_layer_count=len(fronts),
        minimum_forward_margin_m=min(forward_margins, default=None),
        initial_front_orientation=orientation,
    )
####
