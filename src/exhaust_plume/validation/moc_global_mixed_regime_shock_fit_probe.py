"""Displacement-sensitive local shock-fit diagnostics below global closure.

This operator resamples the retained upstream source band and the existing
downstream physical field at a candidate front. It measures local attached-
shock compatibility while deliberately retaining the fact that the
downstream field has not been reclosed for the candidate geometry.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import isfinite, log
from typing import Any

from exhaust_plume.models.moc.euler_shock_boundary import (
    MocEulerShockBoundaryStatus,
    fit_euler_consistent_shock_boundary,
)
from exhaust_plume.models.moc.global_physical_closure import (
    MocReflectedDomainGlobalPhysicalClosureResult,
    moc_reflected_domain_global_physical_closure_fingerprint,
)
from exhaust_plume.models.moc.primitives import CharacteristicState
from exhaust_plume.models.moc.reflected_domain import ShockBranch
from exhaust_plume.validation.moc_global_mixed_regime_shock_frontier_refinement import (
    _orient_normals_from_one_sided_shock_states,
)

MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SHOCK_FIT_PROBE_OPERATOR_ID = "op.moc.reflected-domain.global-mixed-regime-shock-fit-probe-v1"


class MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus(str, Enum):
    """Outcomes of one bounded candidate-front diagnostic."""

    COMPLETED_RESEARCH_PROBE = "completed-research-shock-fit-probe"
    INVALID_INPUT = "invalid_input"
    UPSTREAM_SOURCE_SUPPORT_FAILURE = "shock-fit-probe-upstream-support-failure"
    DOWNSTREAM_FIELD_SUPPORT_FAILURE = "shock-fit-probe-downstream-support-failure"
    GEOMETRY_FAILURE = "shock-fit-probe-geometry-failure"
    SHOCK_FIT_FAILURE = "shock-fit-probe-local-fit-failure"
####




@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeShockFitProbeRequest:
    """Sample both retained fields on one normally displaced candidate front."""

    source_closure: MocReflectedDomainGlobalPhysicalClosureResult = field(
        repr=False,
    )
    normal_displacement_m: float = 0.0
    normal_displacement_profile_m: tuple[float, ...] = ()
    sample_start_index: int = 0
    branch: ShockBranch = ShockBranch.WEAK
    position_tolerance_m: float = 1.0e-9
    shock_angle_tolerance_rad: float = 1.0e-8
    residual_tolerance: float = 1.0e-8

    def __post_init__(self) -> None:
        if not isinstance(
            self.source_closure,
            MocReflectedDomainGlobalPhysicalClosureResult,
        ):
            raise TypeError("source_closure must be a typed global physical closure")
        ####
        displacement = float(self.normal_displacement_m)
        if not isfinite(displacement):
            raise ValueError("normal_displacement_m must be finite")
        ####
        displacement_profile = tuple(
            float(value) for value in self.normal_displacement_profile_m
        )
        if any(not isfinite(value) for value in displacement_profile):
            raise ValueError("normal_displacement_profile_m must be finite")
        ####
        if displacement_profile:
            if displacement != 0.0:
                raise ValueError(
                    "use either normal_displacement_m or "
                    "normal_displacement_profile_m, not both"
                )
            ####
            if displacement_profile[0] != 0.0 or displacement_profile[-1] != 0.0:
                raise ValueError(
                    "normal_displacement_profile_m must anchor both front endpoints"
                )
            ####
        ####
        if (
            isinstance(self.sample_start_index, bool)
            or not isinstance(self.sample_start_index, int)
            or self.sample_start_index != 0
        ):
            raise ValueError(
                "sample_start_index must be zero so the fit retains the true "
                "attachment endpoint and tangent stencil"
            )
        ####
        if not isinstance(self.branch, ShockBranch):
            raise TypeError("branch must be a ShockBranch")
        ####
        for name in (
            "position_tolerance_m",
            "shock_angle_tolerance_rad",
            "residual_tolerance",
        ):
            value = float(getattr(self, name))
            if not isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be finite and positive")
            ####
            object.__setattr__(self, name, value)
        ####
        object.__setattr__(self, "normal_displacement_m", displacement)
        object.__setattr__(
            self,
            "normal_displacement_profile_m",
            displacement_profile,
        )
    ####


    def as_report(self) -> dict[str, Any]:
        return {
            "operator_id": (MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SHOCK_FIT_PROBE_OPERATOR_ID),
            "source_closure_fingerprint": (moc_reflected_domain_global_physical_closure_fingerprint(self.source_closure)),
            "normal_displacement_m": self.normal_displacement_m,
            "normal_displacement_profile_m": self.normal_displacement_profile_m,
            "sample_start_index": self.sample_start_index,
            "branch": self.branch.value,
            "position_tolerance_m": self.position_tolerance_m,
            "shock_angle_tolerance_rad": self.shock_angle_tolerance_rad,
            "residual_tolerance": self.residual_tolerance,
            "probe_only": True,
            "fresh_downstream_reclosure_verified": False,
            "global_coupling_verified": False,
            "production_claim_allowed": False,
        }
    ####
####





@dataclass(frozen=True, slots=True)
class MocReflectedDomainGlobalMixedRegimeShockFitProbeResult:
    """Local shock compatibility evidence with global closure gates held open."""

    status: MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus
    request: MocReflectedDomainGlobalMixedRegimeShockFitProbeRequest = field(
        repr=False,
    )
    source_closure: MocReflectedDomainGlobalPhysicalClosureResult = field(
        repr=False,
    )
    candidate_points_m: tuple[tuple[float, float], ...] = ()
    upstream_states: tuple[CharacteristicState, ...] = ()
    upstream_static_pressures_Pa: tuple[float, ...] = ()
    downstream_field_states: tuple[CharacteristicState, ...] = ()
    downstream_field_total_pressures_Pa: tuple[float, ...] = ()
    fitted_downstream_states: tuple[CharacteristicState, ...] = ()
    fitted_downstream_total_pressures_Pa: tuple[float, ...] = ()
    downstream_mach_residuals: tuple[float, ...] = ()
    downstream_total_pressure_log_residuals: tuple[float, ...] = ()
    shock_fit_tangent_residuals_rad: tuple[float, ...] = ()
    shock_fit_status: MocEulerShockBoundaryStatus | None = None
    shock_fit_message: str = ""
    maximum_shock_jump_residual: float | None = None
    maximum_tangent_residual_rad: float | None = None
    shock_fit_zero_strength_start_allowed: bool = False
    shock_fit_zero_strength_end_allowed: bool = False
    source_support_verified: bool = False
    downstream_field_support_verified: bool = False
    candidate_geometry_verified: bool = False
    local_shock_fit_converged: bool = False
    local_rankine_hugoniot_verified: bool = False
    fresh_downstream_reclosure_verified: bool = False
    global_coupling_verified: bool = False
    canonical_free_boundary_verified: bool = False
    chain_promotion_blocked: bool = True
    production_claim_allowed: bool = False
    message: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.status, MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus):
            raise TypeError("status must be a typed shock-fit probe status")
        ####
        if not isinstance(
            self.request,
            MocReflectedDomainGlobalMixedRegimeShockFitProbeRequest,
        ):
            raise TypeError("request must be a typed shock-fit probe request")
        ####
        if self.source_closure is not self.request.source_closure:
            raise ValueError("result must retain the exact request source closure")
        ####
        points = tuple((float(point[0]), float(point[1])) for point in self.candidate_points_m)
        if any(not all(isfinite(value) for value in point) for point in points):
            raise ValueError("candidate_points_m must contain finite coordinate pairs")
        ####
        required_sequences = (
            ("upstream_states", tuple(self.upstream_states)),
            ("upstream_static_pressures_Pa", tuple(float(value) for value in self.upstream_static_pressures_Pa)),
            ("downstream_field_states", tuple(self.downstream_field_states)),
            ("downstream_field_total_pressures_Pa", tuple(float(value) for value in self.downstream_field_total_pressures_Pa)),
        )
        fit_sequences = (
            ("fitted_downstream_states", tuple(self.fitted_downstream_states)),
            ("fitted_downstream_total_pressures_Pa", tuple(float(value) for value in self.fitted_downstream_total_pressures_Pa)),
            ("downstream_mach_residuals", tuple(float(value) for value in self.downstream_mach_residuals)),
            ("downstream_total_pressure_log_residuals", tuple(float(value) for value in self.downstream_total_pressure_log_residuals)),
            ("shock_fit_tangent_residuals_rad", tuple(float(value) for value in self.shock_fit_tangent_residuals_rad)),
        )
        if points and any(
            len(values) != len(points) for _name, values in required_sequences
        ):
            raise ValueError("sampled field evidence must match candidate_points_m")
        ####
        if len(self.fitted_downstream_states) != len(
            self.fitted_downstream_total_pressures_Pa
        ):
            raise ValueError("partial fitted state and pressure evidence must align")
        ####
        if len(self.downstream_mach_residuals) != len(
            self.downstream_total_pressure_log_residuals
        ):
            raise ValueError("partial fit residual evidence must align")
        ####
        if len(self.fitted_downstream_states) != len(
            self.shock_fit_tangent_residuals_rad
        ):
            raise ValueError("partial fit states and tangent evidence must align")
        ####
        if any(
            len(values) > len(points) for _name, values in (*fit_sequences,)
        ):
            raise ValueError("partial fit evidence cannot exceed candidate_points_m")
        ####
        if self.status is MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.COMPLETED_RESEARCH_PROBE and any(
            len(values) != len(points) for _name, values in fit_sequences
        ):
            raise ValueError("a completed probe must retain fit evidence at every candidate point")
        ####
        for name, values in (*required_sequences, *fit_sequences):
            if name.endswith("_states") and any(not isinstance(value, CharacteristicState) for value in values):
                raise TypeError(f"{name} must contain CharacteristicState values")
            ####
            if name.endswith("_pressures_Pa") and any(not isfinite(value) or value <= 0.0 for value in values):
                raise ValueError(f"{name} must contain finite positive values")
            ####
            if name.endswith("_residuals") and name != "shock_fit_tangent_residuals_rad" and any(not isfinite(value) or value < 0.0 for value in values):
                raise ValueError(f"{name} must contain finite nonnegative values")
            ####
            if name == "shock_fit_tangent_residuals_rad" and any(
                not isfinite(value) for value in values
            ):
                raise ValueError(f"{name} must contain finite values")
            ####
            object.__setattr__(self, name, values)
        ####
        object.__setattr__(self, "candidate_points_m", points)
        object.__setattr__(self, "shock_fit_message", str(self.shock_fit_message))
        object.__setattr__(self, "message", str(self.message))
        for name in (
            "source_support_verified",
            "shock_fit_zero_strength_start_allowed",
            "shock_fit_zero_strength_end_allowed",
            "downstream_field_support_verified",
            "candidate_geometry_verified",
            "local_shock_fit_converged",
            "local_rankine_hugoniot_verified",
            "fresh_downstream_reclosure_verified",
            "global_coupling_verified",
            "canonical_free_boundary_verified",
            "chain_promotion_blocked",
            "production_claim_allowed",
        ):
            if not isinstance(getattr(self, name), bool):
                raise TypeError(f"{name} must be a bool")
            ####
        ####
        if self.fresh_downstream_reclosure_verified or self.global_coupling_verified or self.canonical_free_boundary_verified or not self.chain_promotion_blocked or self.production_claim_allowed:
            raise ValueError("a candidate-front probe cannot claim global promotion")
        ####
        if self.shock_fit_status is not None and not isinstance(
            self.shock_fit_status,
            MocEulerShockBoundaryStatus,
        ):
            raise TypeError("shock_fit_status must be a typed shock-boundary status")
        ####
        for name in (
            "maximum_shock_jump_residual",
            "maximum_tangent_residual_rad",
        ):
            value = getattr(self, name)
            if value is None:
                continue
            ####
            number = float(value)
            if not isfinite(number) or number < 0.0:
                raise ValueError(f"{name} must be finite and nonnegative")
            ####
            object.__setattr__(self, name, number)
        ####
        if self.status is MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.COMPLETED_RESEARCH_PROBE and not (
            self.source_support_verified and self.downstream_field_support_verified and self.candidate_geometry_verified and self.shock_fit_status is not None and len(points) >= 2
        ):
            raise ValueError("a completed probe must retain both bounded fields and fit evidence")
        ####
    ####


    @property
    def probe_complete(self) -> bool:
        return self.status is MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.COMPLETED_RESEARCH_PROBE
    ####


    @property
    def source_closure_fingerprint(self) -> str:
        return moc_reflected_domain_global_physical_closure_fingerprint(self.source_closure)
    ####


    @property
    def maximum_downstream_mach_residual(self) -> float | None:
        return max(self.downstream_mach_residuals, default=None)
    ####


    @property
    def maximum_downstream_total_pressure_log_residual(self) -> float | None:
        return max(self.downstream_total_pressure_log_residuals, default=None)
    ####


    def as_report(self) -> dict[str, Any]:
        return {
            "operator_id": (MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SHOCK_FIT_PROBE_OPERATOR_ID),
            "status": self.status.value,
            "probe_complete": self.probe_complete,
            "source_closure_fingerprint": self.source_closure_fingerprint,
            "candidate_points_m": self.candidate_points_m,
            "upstream_mach": tuple(state.mach for state in self.upstream_states),
            "upstream_static_pressures_Pa": self.upstream_static_pressures_Pa,
            "downstream_field_mach": tuple(state.mach for state in self.downstream_field_states),
            "downstream_field_total_pressures_Pa": (self.downstream_field_total_pressures_Pa),
            "fitted_downstream_mach": tuple(state.mach for state in self.fitted_downstream_states),
            "fitted_downstream_total_pressures_Pa": (self.fitted_downstream_total_pressures_Pa),
            "downstream_mach_residuals": self.downstream_mach_residuals,
            "shock_fit_tangent_residuals_rad": self.shock_fit_tangent_residuals_rad,
            "maximum_downstream_mach_residual": (self.maximum_downstream_mach_residual),
            "downstream_total_pressure_log_residuals": (self.downstream_total_pressure_log_residuals),
            "maximum_downstream_total_pressure_log_residual": (self.maximum_downstream_total_pressure_log_residual),
            "shock_fit_status": (None if self.shock_fit_status is None else self.shock_fit_status.value),
            "shock_fit_message": self.shock_fit_message,
            "maximum_shock_jump_residual": self.maximum_shock_jump_residual,
            "maximum_tangent_residual_rad": self.maximum_tangent_residual_rad,
            "shock_fit_zero_strength_start_allowed": (
                self.shock_fit_zero_strength_start_allowed
            ),
            "shock_fit_zero_strength_end_allowed": (
                self.shock_fit_zero_strength_end_allowed
            ),
            "checks": {
                "source_support_verified": self.source_support_verified,
                "downstream_field_support_verified": self.downstream_field_support_verified,
                "candidate_geometry_verified": self.candidate_geometry_verified,
                "local_shock_fit_converged": self.local_shock_fit_converged,
                "local_rankine_hugoniot_verified": self.local_rankine_hugoniot_verified,
                "fresh_downstream_reclosure_verified": False,
                "global_coupling_verified": False,
                "canonical_free_boundary_verified": False,
                "chain_promotion_blocked": True,
                "production_claim_allowed": False,
            },
            "request": self.request.as_report(),
            "message": self.message,
        }
    ####
####





def _failure(
    request: MocReflectedDomainGlobalMixedRegimeShockFitProbeRequest,
    status: MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus,
    message: str,
) -> MocReflectedDomainGlobalMixedRegimeShockFitProbeResult:
    return MocReflectedDomainGlobalMixedRegimeShockFitProbeResult(
        status=status,
        request=request,
        source_closure=request.source_closure,
        message=message,
    )
####




def probe_reflected_domain_global_mixed_regime_shock_fit(
    request: MocReflectedDomainGlobalMixedRegimeShockFitProbeRequest,
) -> MocReflectedDomainGlobalMixedRegimeShockFitProbeResult:
    """Measure RH/downstream-state mismatch for a bounded candidate front.

    The source-band MOC field and current downstream physical field are sampled
    independently at every displaced candidate point. The candidate is not
    accepted as a new global solution: the downstream field remains the one
    assembled for the source geometry, and a characteristic-degenerate local
    fit is retained as an open gate rather than hidden.
    """

    if not isinstance(request, MocReflectedDomainGlobalMixedRegimeShockFitProbeRequest):
        raise TypeError("request must be a typed shock-fit probe request")
    ####
    closure = request.source_closure
    if not closure.converged or not closure.physical_closure_verified:
        return _failure(
            request,
            MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.INVALID_INPUT,
            "candidate-front probe requires a locally verified physical closure",
        )
    ####
    source_band = closure.source_band
    global_euler = closure.global_euler
    physical = None if global_euler is None else global_euler.physical_field
    shock = None if global_euler is None else global_euler.shock_boundary
    field_result = None if physical is None else physical.field
    if source_band is None or not source_band.state_sampling_available or shock is None or field_result is None or not field_result.state_sampling_available:
        return _failure(
            request,
            MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.INVALID_INPUT,
            "closure must retain bounded upstream and downstream state samplers",
        )
    ####
    points = tuple(shock.shock_points_m)
    if len(points) < 2 or not (
        len(points) == len(shock.upstream_states) == len(shock.downstream_states) == len(shock.upstream_static_pressure_Pa) == len(shock.downstream_static_pressure_Pa)
    ):
        return _failure(
            request,
            MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.INVALID_INPUT,
            "retained shock geometry and one-sided states are not aligned",
        )
    ####
    if request.normal_displacement_profile_m and len(
        request.normal_displacement_profile_m
    ) != len(points):
        return _failure(
            request,
            MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.INVALID_INPUT,
            "normal_displacement_profile_m must match the retained shock samples",
        )
    ####
    try:
        orientation = _orient_normals_from_one_sided_shock_states(
            points,
            shock.upstream_states,
            shock.downstream_states,
            shock.upstream_static_pressure_Pa,
            shock.downstream_static_pressure_Pa,
        )
    except (ArithmeticError, IndexError, TypeError, ValueError) as error:
        return _failure(
            request,
            MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.GEOMETRY_FAILURE,
            f"source one-sided states do not orient a candidate probe front: {error}",
        )
    ####
    candidate_points = tuple(
        (
            point[0] + displacement * normal[0],
            point[1] + displacement * normal[1],
        )
        for point, normal, displacement in zip(
            points,
            orientation.normals_m,
            (
                request.normal_displacement_profile_m
                if request.normal_displacement_profile_m
                else (request.normal_displacement_m,) * len(points)
            ),
            strict=True,
        )
    )
    if any(right[0] <= left[0] for left, right in zip(candidate_points, candidate_points[1:])):
        return _failure(
            request,
            MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.GEOMETRY_FAILURE,
            "candidate shock points must remain strictly ordered in x",
        )
    ####
    upstream_states = tuple(
        source_band.state_at(
            point,
            position_tolerance_m=request.position_tolerance_m,
        )
        for point in candidate_points
    )
    upstream_pressures = tuple(
        source_band.static_pressure_at(
            point,
            position_tolerance_m=request.position_tolerance_m,
        )
        for point in candidate_points
    )
    unsupported_upstream_index = next(
        (
            index
            for index, (state, pressure) in enumerate(
                zip(upstream_states, upstream_pressures, strict=True)
            )
            if state is None or pressure is None
        ),
        None,
    )
    if unsupported_upstream_index is not None:
        return _failure(
            request,
            MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.UPSTREAM_SOURCE_SUPPORT_FAILURE,
            "upstream source band does not cover candidate sample "
            f"{unsupported_upstream_index}",
        )
    ####
    downstream_states = tuple(
        field_result.state_at(
            point,
            position_tolerance_m=request.position_tolerance_m,
        )
        for point in candidate_points
    )
    downstream_pressures = tuple(
        field_result.total_pressure_at(
            point,
            position_tolerance_m=request.position_tolerance_m,
        )
        for point in candidate_points
    )
    unsupported_downstream_index = next(
        (
            index
            for index, (state, pressure) in enumerate(
                zip(downstream_states, downstream_pressures, strict=True)
            )
            if state is None or pressure is None
        ),
        None,
    )
    if unsupported_downstream_index is not None:
        return _failure(
            request,
            MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.DOWNSTREAM_FIELD_SUPPORT_FAILURE,
            "current downstream field does not cover candidate sample "
            f"{unsupported_downstream_index}",
        )
    ####
    upstream = tuple(state for state in upstream_states if state is not None)
    pressure_upstream = tuple(float(value) for value in upstream_pressures if value is not None)
    downstream = tuple(state for state in downstream_states if state is not None)
    pressure_downstream = tuple(float(value) for value in downstream_pressures if value is not None)
    fit = fit_euler_consistent_shock_boundary(
        upstream,
        pressure_upstream,
        candidate_points,
        tuple(state.theta_rad for state in downstream),
        branch=request.branch,
        position_tolerance_m=request.position_tolerance_m,
        shock_angle_tolerance_rad=request.shock_angle_tolerance_rad,
        residual_tolerance=request.residual_tolerance,
        allow_zero_strength_start=shock.zero_strength_start_allowed,
        allow_zero_strength_end=shock.zero_strength_end_allowed,
        collect_all_geometry_residuals=True,
    )
    if not (len(fit.downstream_states) == len(fit.downstream_total_pressure_Pa) == len(candidate_points)):
        return MocReflectedDomainGlobalMixedRegimeShockFitProbeResult(
            status=MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.SHOCK_FIT_FAILURE,
            request=request,
            source_closure=closure,
            candidate_points_m=candidate_points,
            upstream_states=upstream,
            upstream_static_pressures_Pa=pressure_upstream,
            downstream_field_states=downstream,
            downstream_field_total_pressures_Pa=pressure_downstream,
            fitted_downstream_states=fit.downstream_states,
            fitted_downstream_total_pressures_Pa=fit.downstream_total_pressure_Pa,
            shock_fit_tangent_residuals_rad=fit.tangent_residuals_rad,
            shock_fit_status=fit.status,
            shock_fit_message=fit.message,
            maximum_shock_jump_residual=fit.maximum_shock_jump_residual,
            maximum_tangent_residual_rad=fit.maximum_tangent_residual_rad,
            shock_fit_zero_strength_start_allowed=fit.zero_strength_start_allowed,
            shock_fit_zero_strength_end_allowed=fit.zero_strength_end_allowed,
            source_support_verified=True,
            downstream_field_support_verified=True,
            candidate_geometry_verified=True,
            local_shock_fit_converged=False,
            local_rankine_hugoniot_verified=False,
            message=(
                "candidate fields were sampled, but the local attached-shock "
                f"fit stopped before covering the front: {fit.message}"
            ),
        )
    ####
    mach_residuals = tuple(abs(fitted.mach - sampled.mach) for fitted, sampled in zip(fit.downstream_states, downstream, strict=True))
    pressure_residuals = tuple(
        abs(log(fitted / sampled))
        for fitted, sampled in zip(
            fit.downstream_total_pressure_Pa,
            pressure_downstream,
            strict=True,
        )
    )
    maximum_jump = fit.maximum_shock_jump_residual
    local_rh_verified = bool(maximum_jump is not None and maximum_jump <= request.residual_tolerance)
    result = MocReflectedDomainGlobalMixedRegimeShockFitProbeResult(
        status=MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus.COMPLETED_RESEARCH_PROBE,
        request=request,
        source_closure=closure,
        candidate_points_m=candidate_points,
        upstream_states=upstream,
        upstream_static_pressures_Pa=pressure_upstream,
        downstream_field_states=downstream,
        downstream_field_total_pressures_Pa=pressure_downstream,
        fitted_downstream_states=fit.downstream_states,
        fitted_downstream_total_pressures_Pa=fit.downstream_total_pressure_Pa,
        downstream_mach_residuals=mach_residuals,
        downstream_total_pressure_log_residuals=pressure_residuals,
        shock_fit_tangent_residuals_rad=fit.tangent_residuals_rad,
        shock_fit_status=fit.status,
        shock_fit_message=fit.message,
        maximum_shock_jump_residual=maximum_jump,
        maximum_tangent_residual_rad=fit.maximum_tangent_residual_rad,
        shock_fit_zero_strength_start_allowed=fit.zero_strength_start_allowed,
        shock_fit_zero_strength_end_allowed=fit.zero_strength_end_allowed,
        source_support_verified=True,
        downstream_field_support_verified=True,
        candidate_geometry_verified=True,
        local_shock_fit_converged=fit.status is MocEulerShockBoundaryStatus.CONVERGED_LOCAL_SHOCK,
        local_rankine_hugoniot_verified=local_rh_verified,
        message=(
            "candidate states were resampled from the retained upstream source and current downstream field; downstream reclosure is required before this displacement probe can support a steady fit"
        ),
    )
    return result
####




__all__ = (
    "MOC_REFLECTED_DOMAIN_GLOBAL_MIXED_REGIME_SHOCK_FIT_PROBE_OPERATOR_ID",
    "MocReflectedDomainGlobalMixedRegimeShockFitProbeRequest",
    "MocReflectedDomainGlobalMixedRegimeShockFitProbeResult",
    "MocReflectedDomainGlobalMixedRegimeShockFitProbeStatus",
    "probe_reflected_domain_global_mixed_regime_shock_fit",
)
