"""Independent shock-normal mass-flux replay for attached perfect-gas fits."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import atan2, cos, hypot, isfinite, sin, sqrt
from typing import Sequence

from exhaust_plume.models.moc.post_shock import MocShockBoundaryFitResult

__all__ = (
  'MOC_SHOCK_NORMAL_MASS_FLUX_AUDIT_OPERATOR_ID',
  'MocShockNormalMassFluxAudit',
  'MocShockNormalMassFluxAuditStatus',
  'MocShockNormalMassFluxSample',
  'measure_moc_shock_normal_mass_flux',
)

MOC_SHOCK_NORMAL_MASS_FLUX_AUDIT_OPERATOR_ID = (
  'op.moc.shock-normal-mass-flux-audit'
)


class MocShockNormalMassFluxAuditStatus(str, Enum):
  """Outcome of the independent Rankine-Hugoniot mass-flux replay."""

  CONSERVED = 'shock-normal-mass-flux-conserved'
  MASS_FLUX_FAILURE = 'shock-normal-mass-flux-failure'
  INVALID_INPUT = 'invalid_input'
####


@dataclass(frozen=True, slots=True)
class MocShockNormalMassFluxSample:
  """Dimensionless upstream/downstream mass flux at one shock sample."""

  sample_index: int
  tangent_angle_rad: float
  normal_angle_rad: float
  density_ratio_downstream_to_upstream: float
  upstream_normal_velocity_over_a1: float
  downstream_normal_velocity_over_a1: float
  upstream_mass_flux_over_rho1_a1: float
  downstream_mass_flux_over_rho1_a1: float
  relative_mass_flux_residual: float
  flux_directions_match: bool
####


@dataclass(frozen=True, slots=True)
class MocShockNormalMassFluxAudit:
  """Independent mass-flux evidence; never a global-closure promotion."""

  status: MocShockNormalMassFluxAuditStatus
  samples: tuple[MocShockNormalMassFluxSample, ...]
  relative_tolerance: float
  maximum_relative_mass_flux_residual: float | None
  normal_mass_flux_conservation_verified: bool
  physical_closure_verified: bool = False
  production_claim_allowed: bool = False
  message: str = ''

  def as_report(self) -> dict[str, object]:
    return {
      'operator_id': MOC_SHOCK_NORMAL_MASS_FLUX_AUDIT_OPERATOR_ID,
      'status': self.status.value,
      'sample_count': len(self.samples),
      'relative_tolerance': self.relative_tolerance,
      'maximum_relative_mass_flux_residual': (
        self.maximum_relative_mass_flux_residual
      ),
      'normal_mass_flux_conservation_verified': (
        self.normal_mass_flux_conservation_verified
      ),
      'physical_closure_verified': self.physical_closure_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'samples': [
        {
          'sample_index': sample.sample_index,
          'tangent_angle_rad': sample.tangent_angle_rad,
          'normal_angle_rad': sample.normal_angle_rad,
          'density_ratio_downstream_to_upstream': (
            sample.density_ratio_downstream_to_upstream
          ),
          'upstream_normal_velocity_over_a1': (
            sample.upstream_normal_velocity_over_a1
          ),
          'downstream_normal_velocity_over_a1': (
            sample.downstream_normal_velocity_over_a1
          ),
          'upstream_mass_flux_over_rho1_a1': (
            sample.upstream_mass_flux_over_rho1_a1
          ),
          'downstream_mass_flux_over_rho1_a1': (
            sample.downstream_mass_flux_over_rho1_a1
          ),
          'relative_mass_flux_residual': sample.relative_mass_flux_residual,
          'flux_directions_match': sample.flux_directions_match,
        }
        for sample in self.samples
      ],
      'message': self.message,
    }
  ####
####


def _invalid_audit(message: str, tolerance: float) -> MocShockNormalMassFluxAudit:
  return MocShockNormalMassFluxAudit(
    status=MocShockNormalMassFluxAuditStatus.INVALID_INPUT,
    samples=(),
    relative_tolerance=tolerance,
    maximum_relative_mass_flux_residual=None,
    normal_mass_flux_conservation_verified=False,
    message=message,
  )
####


def _independent_curve_tangent(
    points: Sequence[tuple[float, float]],
    sample_index: int,
) -> tuple[float, float]:
  """Reconstruct a smooth-curve tangent from local arc-length geometry."""

  stencil_count = min(5, len(points))
  start = max(
    0,
    min(sample_index - stencil_count // 2, len(points) - stencil_count),
  )
  indices = tuple(range(start, start + stencil_count))
  cumulative_length = [0.0]
  for first, second in zip(points, points[1:], strict=False):
    cumulative_length.append(
      cumulative_length[-1] + hypot(second[0] - first[0], second[1] - first[1])
    )
  ####
  center_length = cumulative_length[sample_index]
  scale = max(
    abs(cumulative_length[index] - center_length) for index in indices
  )
  if scale <= 0.0:
    raise ValueError('shock curve tangent stencil has zero arc length')
  ####
  nodes = tuple(
    (cumulative_length[index] - center_length) / scale
    for index in indices
  )
  center_offset = sample_index - start
  barycentric_weights: list[float] = []
  for index, node in enumerate(nodes):
    denominator = 1.0
    for other, other_node in enumerate(nodes):
      if other != index:
        denominator *= node - other_node
      ####
    ####
    barycentric_weights.append(1.0 / denominator)
  ####
  derivative_weights = [0.0] * stencil_count
  for index in range(stencil_count):
    if index != center_offset:
      derivative_weights[index] = (
        barycentric_weights[index]
        / (
          barycentric_weights[center_offset]
          * (nodes[center_offset] - nodes[index])
        )
        / scale
      )
    ####
  ####
  derivative_weights[center_offset] = -sum(
    weight
    for index, weight in enumerate(derivative_weights)
    if index != center_offset
  )
  tangent_x = sum(
    derivative_weights[offset] * points[index][0]
    for offset, index in enumerate(indices)
  )
  tangent_y = sum(
    derivative_weights[offset] * points[index][1]
    for offset, index in enumerate(indices)
  )
  tangent_length = hypot(tangent_x, tangent_y)
  if (
    not isfinite(tangent_x)
    or not isfinite(tangent_y)
    or not isfinite(tangent_length)
    or tangent_length <= 0.0
  ):
    raise ValueError('shock curve tangent stencil is degenerate')
  ####
  return tangent_x / tangent_length, tangent_y / tangent_length
####


def measure_moc_shock_normal_mass_flux(
    shock_fit: MocShockBoundaryFitResult,
    *,
    relative_tolerance: float = 1.0e-8,
    tangent_tolerance_m: float = 1.0e-10,
) -> MocShockNormalMassFluxAudit:
  """Recompute signed mass flux on both sides of every fitted shock sample.

  The fit's ordered boundary points define a smooth sampled curve. A
  five-point local polynomial derivative in cumulative arc length reconstructs
  its tangent, with smaller stencils only when the boundary has fewer than
  five samples. The left normal is used consistently for both states, so the
  reported flux retains its sign. Static pressure is reconstructed from
  retained total pressure and Mach. The temperature ratio uses equal total
  temperature across the adiabatic, calorically-perfect-gas shock. Fluxes are
  normalized by the local upstream ``rho_1 * a_1``; equality is independent of
  the dimensional choice of ``a_1``.

  This audit checks only shock-normal mass conservation. It does not establish
  momentum/energy closure, entropy transport, field coverage, or production
  admission.
  """

  tolerance = float(relative_tolerance)
  if not isfinite(tolerance) or tolerance <= 0.0:
    raise ValueError('relative_tolerance must be finite and positive')
  ####
  tangent_tolerance = float(tangent_tolerance_m)
  if not isfinite(tangent_tolerance) or tangent_tolerance <= 0.0:
    raise ValueError('tangent_tolerance_m must be finite and positive')
  ####
  if not isinstance(shock_fit, MocShockBoundaryFitResult) or not shock_fit.converged:
    return _invalid_audit('a converged attached-shock fit is required', tolerance)
  ####

  boundaries = tuple(shock_fit.boundary_states)
  upstream_states = tuple(shock_fit.upstream_states)
  if len(boundaries) < 2 or len(upstream_states) != len(boundaries):
    return _invalid_audit(
      'matching upstream and downstream states at two or more shock points are required',
      tolerance,
    )
  ####

  samples: list[MocShockNormalMassFluxSample] = []
  for index, (boundary, upstream) in enumerate(
    zip(boundaries, upstream_states, strict=True)
  ):
    if (
      hypot(boundary.point_m[0] - upstream.x_m, boundary.point_m[1] - upstream.y_m)
      > tangent_tolerance
      or hypot(boundary.point_m[0] - boundary.state.x_m,
               boundary.point_m[1] - boundary.state.y_m)
      > tangent_tolerance
    ):
      return _invalid_audit(
        f'shock sample {index} has unbound upstream or downstream state coordinates',
        tolerance,
      )
    ####

    try:
      tangent_x, tangent_y = _independent_curve_tangent(
        tuple(boundary.point_m for boundary in boundaries),
        index,
      )
    except ValueError:
      return _invalid_audit(
        f'shock sample {index} has a degenerate local tangent',
        tolerance,
      )
    ####
    normal_x = -tangent_y
    normal_y = tangent_x

    downstream = boundary.state
    gamma = upstream.gamma
    if abs(downstream.gamma - gamma) > tolerance:
      return _invalid_audit(
        f'shock sample {index} changes gamma across the fitted boundary',
        tolerance,
      )
    ####
    try:
      upstream_factor = 1.0 + 0.5 * (gamma - 1.0) * upstream.mach**2
      downstream_factor = 1.0 + 0.5 * (gamma - 1.0) * downstream.mach**2
      upstream_static_pressure = boundary.upstream_total_pressure_Pa / (
        upstream_factor ** (gamma / (gamma - 1.0))
      )
      downstream_static_pressure = boundary.downstream_total_pressure_Pa / (
        downstream_factor ** (gamma / (gamma - 1.0))
      )
      temperature_ratio = upstream_factor / downstream_factor
      density_ratio = (
        downstream_static_pressure / upstream_static_pressure / temperature_ratio
      )
    except (ArithmeticError, FloatingPointError, ValueError) as error:
      return _invalid_audit(
        f'shock sample {index} thermodynamic reconstruction failed: {error}',
        tolerance,
      )
    ####
    if (
      not isfinite(density_ratio)
      or density_ratio <= 0.0
      or not isfinite(temperature_ratio)
      or temperature_ratio <= 0.0
    ):
      return _invalid_audit(
        f'shock sample {index} produced an invalid thermodynamic ratio',
        tolerance,
      )
    ####

    upstream_normal_velocity = upstream.mach * (
      cos(upstream.theta_rad) * normal_x
      + sin(upstream.theta_rad) * normal_y
    )
    downstream_speed_over_a1 = downstream.mach * sqrt(temperature_ratio)
    downstream_normal_velocity = downstream_speed_over_a1 * (
      cos(downstream.theta_rad) * normal_x
      + sin(downstream.theta_rad) * normal_y
    )
    upstream_flux = upstream_normal_velocity
    downstream_flux = density_ratio * downstream_normal_velocity
    if (
      not all(
        isfinite(value)
        for value in (
          upstream_normal_velocity,
          downstream_normal_velocity,
          upstream_flux,
          downstream_flux,
        )
      )
      or abs(upstream_flux) <= 1.0e-14
    ):
      return _invalid_audit(
        f'shock sample {index} has invalid or negligible normal mass flux',
        tolerance,
      )
    ####
    relative_residual = abs(downstream_flux - upstream_flux) / abs(upstream_flux)
    if not isfinite(relative_residual):
      return _invalid_audit(
        f'shock sample {index} has a nonfinite mass-flux residual',
        tolerance,
      )
    ####
    samples.append(
      MocShockNormalMassFluxSample(
        sample_index=index,
        tangent_angle_rad=atan2(tangent_y, tangent_x),
        normal_angle_rad=atan2(normal_y, normal_x),
        density_ratio_downstream_to_upstream=density_ratio,
        upstream_normal_velocity_over_a1=upstream_normal_velocity,
        downstream_normal_velocity_over_a1=downstream_normal_velocity,
        upstream_mass_flux_over_rho1_a1=upstream_flux,
        downstream_mass_flux_over_rho1_a1=downstream_flux,
        relative_mass_flux_residual=relative_residual,
        flux_directions_match=(upstream_flux * downstream_flux > 0.0),
      )
    )
  ####

  maximum_residual = max(
    sample.relative_mass_flux_residual for sample in samples
  )
  verified = bool(
    maximum_residual <= tolerance
    and all(sample.flux_directions_match for sample in samples)
  )
  return MocShockNormalMassFluxAudit(
    status=(
      MocShockNormalMassFluxAuditStatus.CONSERVED
      if verified
      else MocShockNormalMassFluxAuditStatus.MASS_FLUX_FAILURE
    ),
    samples=tuple(samples),
    relative_tolerance=tolerance,
    maximum_relative_mass_flux_residual=maximum_residual,
    normal_mass_flux_conservation_verified=verified,
    message=(
      'independent signed normal mass fluxes agree at every fitted shock sample'
      if verified
      else 'signed normal mass flux is not conserved at every fitted shock sample'
    ),
  )
####
