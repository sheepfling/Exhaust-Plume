"""Research-only planar characteristics for perfect-gas rotational flow.

The existing ``CharacteristicState`` primitive carries no entropy. This module
adds an independent state and one interior-point update based on Ferri, NACA
Report 841, equations 39--48. Entropy is stored as ``s/R``; the source terms
use the local entropy gradient normal to the streamlines. This is a local MOC
primitive, not a closed plume solver or a production provider.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import cos, isfinite, log, sin, sqrt

import numpy as np

from exhaust_plume.geometry.contracts import Ray2D
from exhaust_plume.geometry.intersections import intersect_rays
from exhaust_plume.models.moc.primitives import (
  CharacteristicFamily,
  inverse_prandtl_meyer_angle_rad,
  mach_angle_rad,
  prandtl_meyer_angle_rad,
)

__all__ = (
  'MocRotationalCharacteristicPointResult',
  'MocRotationalCharacteristicState',
  'MocRotationalCharacteristicStatus',
  'rotational_interior_characteristic_point',
  'shock_entropy_jump_from_total_pressures_and_mach',
  'shock_entropy_jump_over_R',
)


class MocRotationalCharacteristicStatus(str, Enum):
  """Structured outcomes for one rotational MOC interior point."""

  CONVERGED = 'converged'
  INVALID_INPUT = 'invalid_input'
  GEOMETRY_FAILURE = 'geometry_failure'
  ENTROPY_GRADIENT_FAILURE = 'entropy_gradient_failure'
  OUTSIDE_DOMAIN = 'outside_domain'
  COMPATIBILITY_FAILURE = 'compatibility_failure'
  MAX_ITERATIONS = 'max_iterations'
####


@dataclass(frozen=True, slots=True)
class MocRotationalCharacteristicState:
  """Planar supersonic state with entropy normalized by gas constant ``R``.

  ``entropy_over_R`` is the specific entropy divided by the same gas
  constant for every state in a connected field. Its additive reference is
  arbitrary because only differences enter the compatibility relations.
  Constant total enthalpy and a calorically perfect gas are assumed within a
  characteristic step.
  """

  x_m: float
  y_m: float
  theta_rad: float
  mach: float
  entropy_over_R: float
  gamma: float = 1.4

  def __post_init__(self) -> None:
    values = (
      self.x_m,
      self.y_m,
      self.theta_rad,
      self.mach,
      self.entropy_over_R,
      self.gamma,
    )
    if any(not isfinite(float(value)) for value in values):
      raise ValueError('rotational characteristic state values must be finite')
    ####
    if self.mach <= 1.0:
      raise ValueError('rotational characteristic Mach number must exceed one')
    ####
    if self.gamma <= 1.0:
      raise ValueError('rotational characteristic gamma must exceed one')
    ####
  ####

  @property
  def nu_rad(self) -> float:
    return prandtl_meyer_angle_rad(self.mach, self.gamma)
  ####

  @property
  def mu_rad(self) -> float:
    return mach_angle_rad(self.mach)
  ####

  @property
  def k_plus(self) -> float:
    return self.theta_rad - self.nu_rad
  ####

  @property
  def k_minus(self) -> float:
    return self.theta_rad + self.nu_rad
  ####

  @property
  def velocity_ratio(self) -> float:
    """Return ``V/V_limit`` for the constant-total-enthalpy MOC variable."""

    mach_squared = self.mach**2
    return sqrt(
      (self.gamma - 1.0)
      * mach_squared
      / ((self.gamma - 1.0) * mach_squared + 2.0)
    )
  ####

  def direction(self, family: CharacteristicFamily) -> tuple[float, float]:
    angle = (
      self.theta_rad + self.mu_rad
      if family is CharacteristicFamily.PLUS
      else self.theta_rad - self.mu_rad
    )
    return cos(angle), sin(angle)
  ####
####


@dataclass(frozen=True, slots=True)
class MocRotationalCharacteristicPointResult:
  """One entropy-aware interior point and its independently checkable terms."""

  status: MocRotationalCharacteristicStatus
  state: MocRotationalCharacteristicState | None
  point_m: tuple[float, float] | None
  entropy_gradient_over_R_per_m: float | None
  entropy_gradient_mismatch_over_R_per_m: float | None
  compatibility_residual_plus_rad: float | None
  compatibility_residual_minus_rad: float | None
  geometry_residual: float | None
  intersection_status: str | None = None
  message: str = ''
  geometry_iteration_count: int = 0
  geometry_update_residual_m: float | None = None
  state_update_residual: float | None = None

  @property
  def converged(self) -> bool:
    return self.status is MocRotationalCharacteristicStatus.CONVERGED
  ####
####


def shock_entropy_jump_over_R(
    pressure_ratio_downstream_to_upstream: float,
    density_ratio_upstream_to_downstream: float,
    gamma: float,
) -> float:
  r"""Return the perfect-gas shock entropy jump ``(s_b-s_a)/R``.

  The pressure ratio is ``p_b/p_a`` and the density ratio is ``rho_a/rho_b``.
  This is the entropy relation used with the shock jump in NACA Report 841,
  equation 53.
  """

  pressure_ratio = float(pressure_ratio_downstream_to_upstream)
  density_ratio = float(density_ratio_upstream_to_downstream)
  gamma_value = float(gamma)
  if not isfinite(pressure_ratio) or pressure_ratio <= 0.0:
    raise ValueError('downstream/upstream pressure ratio must be finite and positive')
  ####
  if not isfinite(density_ratio) or density_ratio <= 0.0:
    raise ValueError('upstream/downstream density ratio must be finite and positive')
  ####
  if not isfinite(gamma_value) or gamma_value <= 1.0:
    raise ValueError('gamma must be finite and greater than one')
  ####
  return (
    log(pressure_ratio) + gamma_value * log(density_ratio)
  ) / (gamma_value - 1.0)
####


def shock_entropy_jump_from_total_pressures_and_mach(
    upstream_total_pressure_Pa: float,
    downstream_total_pressure_Pa: float,
    upstream_mach: float,
    downstream_mach: float,
    gamma: float,
) -> float:
  """Derive the perfect-gas shock entropy jump from stagnation states.

  The calculation reconstructs static pressure ratios from each stagnation
  pressure and Mach number, then applies equation 53 of NACA Report 841. It
  assumes equal total temperature across the adiabatic shock.
  """

  p0_up = float(upstream_total_pressure_Pa)
  p0_down = float(downstream_total_pressure_Pa)
  mach_up = float(upstream_mach)
  mach_down = float(downstream_mach)
  gamma_value = float(gamma)
  if not isfinite(p0_up) or p0_up <= 0.0:
    raise ValueError('upstream total pressure must be finite and positive')
  ####
  if not isfinite(p0_down) or p0_down <= 0.0:
    raise ValueError('downstream total pressure must be finite and positive')
  ####
  if not isfinite(mach_up) or mach_up <= 1.0:
    raise ValueError('upstream Mach number must be finite and supersonic')
  ####
  if not isfinite(mach_down) or mach_down <= 1.0:
    raise ValueError('downstream Mach number must be finite and supersonic')
  ####
  if not isfinite(gamma_value) or gamma_value <= 1.0:
    raise ValueError('gamma must be finite and greater than one')
  ####
  factor_up = 1.0 + 0.5 * (gamma_value - 1.0) * mach_up**2
  factor_down = 1.0 + 0.5 * (gamma_value - 1.0) * mach_down**2
  static_pressure_ratio = (
    (p0_down / p0_up)
    * (factor_up / factor_down) ** (gamma_value / (gamma_value - 1.0))
  )
  density_ratio = (factor_up / factor_down) / static_pressure_ratio
  return shock_entropy_jump_over_R(
    static_pressure_ratio,
    density_ratio,
    gamma_value,
  )
####


def _failure(
    status: MocRotationalCharacteristicStatus,
    message: str,
    *,
    point_m: tuple[float, float] | None = None,
    geometry_residual: float | None = None,
    intersection_status: str | None = None,
) -> MocRotationalCharacteristicPointResult:
  return MocRotationalCharacteristicPointResult(
    status=status,
    state=None,
    point_m=point_m,
    entropy_gradient_over_R_per_m=None,
    entropy_gradient_mismatch_over_R_per_m=None,
    compatibility_residual_plus_rad=None,
    compatibility_residual_minus_rad=None,
    geometry_residual=geometry_residual,
    intersection_status=intersection_status,
    message=message,
  )
####


def _characteristic_ray_between(
    source: MocRotationalCharacteristicState,
    target: MocRotationalCharacteristicState,
    family: CharacteristicFamily,
) -> Ray2D:
  sign = 1.0 if family is CharacteristicFamily.PLUS else -1.0
  source_angle = source.theta_rad + sign * source.mu_rad
  target_angle = target.theta_rad + sign * target.mu_rad
  angle = 0.5 * (source_angle + target_angle)
  return Ray2D(
    origin=np.asarray((source.x_m, source.y_m), dtype=float),
    direction=np.asarray((cos(angle), sin(angle)), dtype=float),
  )
####


def _rotational_state_at_point(
    plus_source: MocRotationalCharacteristicState,
    minus_source: MocRotationalCharacteristicState,
    point: tuple[float, float],
    *,
    geometry_residual: float | None,
    intersection_status: str | None,
    geometry_target: MocRotationalCharacteristicState | None,
    position_tolerance_m: float,
    compatibility_tolerance: float,
) -> MocRotationalCharacteristicPointResult:
  delta_x_plus = point[0] - plus_source.x_m
  delta_x_minus = point[0] - minus_source.x_m
  if min(delta_x_plus, delta_x_minus) <= position_tolerance_m:
    return _failure(
      MocRotationalCharacteristicStatus.GEOMETRY_FAILURE,
      'rotational characteristic intersection is not downstream of both sources',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####

  beta_plus = plus_source.mu_rad
  beta_minus = minus_source.mu_rad
  if geometry_target is None:
    chi_plus = plus_source.theta_rad + beta_plus
    chi_minus = minus_source.theta_rad - beta_minus
  else:
    chi_plus = 0.5 * (
      plus_source.theta_rad + beta_plus
      + geometry_target.theta_rad + geometry_target.mu_rad
    )
    chi_minus = 0.5 * (
      minus_source.theta_rad - beta_minus
      + geometry_target.theta_rad - geometry_target.mu_rad
    )
  ####
  normal_sine_plus = sin(chi_plus - plus_source.theta_rad)
  normal_sine_minus = sin(minus_source.theta_rad - chi_minus)
  if min(normal_sine_plus, normal_sine_minus) <= 1.0e-14:
    return _failure(
      MocRotationalCharacteristicStatus.ENTROPY_GRADIENT_FAILURE,
      'characteristic segments have a degenerate streamline-normal projection',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####
  weight_plus = cos(chi_plus) / (delta_x_plus * normal_sine_plus)
  weight_minus = cos(chi_minus) / (delta_x_minus * normal_sine_minus)
  weight_sum = weight_plus + weight_minus
  if (
    not isfinite(weight_plus)
    or not isfinite(weight_minus)
    or weight_plus <= 0.0
    or weight_minus <= 0.0
    or abs(weight_sum) <= 1.0e-14
  ):
    return _failure(
      MocRotationalCharacteristicStatus.ENTROPY_GRADIENT_FAILURE,
      'characteristic geometry does not define a forward streamline-normal entropy gradient',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####

  entropy_at_point = (
    plus_source.entropy_over_R * weight_plus
    + minus_source.entropy_over_R * weight_minus
  ) / weight_sum
  gradient_plus = (
    entropy_at_point - plus_source.entropy_over_R
  ) * weight_plus
  gradient_minus = (
    minus_source.entropy_over_R - entropy_at_point
  ) * weight_minus
  entropy_gradient = 0.5 * (gradient_plus + gradient_minus)
  gradient_mismatch = abs(gradient_plus - gradient_minus)
  if not all(
    isfinite(value)
    for value in (
      entropy_at_point,
      gradient_plus,
      gradient_minus,
      entropy_gradient,
      gradient_mismatch,
    )
  ):
    return _failure(
      MocRotationalCharacteristicStatus.ENTROPY_GRADIENT_FAILURE,
      'rotational characteristic entropy-gradient estimate is nonfinite',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####

  gamma = plus_source.gamma
  correction_plus = (
    (entropy_at_point - plus_source.entropy_over_R)
    * sin(beta_plus)
    * cos(beta_plus)
    / gamma
  )
  correction_minus = (
    (minus_source.entropy_over_R - entropy_at_point)
    * sin(beta_minus)
    * cos(beta_minus)
    / gamma
  )
  target_k_plus = plus_source.k_plus + correction_plus
  target_k_minus = minus_source.k_minus + correction_minus
  theta = 0.5 * (target_k_plus + target_k_minus)
  nu = 0.5 * (target_k_minus - target_k_plus)
  if nu < -compatibility_tolerance:
    return _failure(
      MocRotationalCharacteristicStatus.OUTSIDE_DOMAIN,
      'rotational compatibility produced a negative Prandtl--Meyer angle',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####
  inversion = inverse_prandtl_meyer_angle_rad(max(0.0, nu), gamma)
  if not inversion.converged or inversion.value is None:
    return _failure(
      MocRotationalCharacteristicStatus.OUTSIDE_DOMAIN,
      f'rotational compatibility Mach inversion failed: {inversion.message}',
      point_m=point,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
    )
  ####

  state = MocRotationalCharacteristicState(
    x_m=point[0],
    y_m=point[1],
    theta_rad=theta,
    mach=inversion.value,
    entropy_over_R=entropy_at_point,
    gamma=gamma,
  )
  residual_plus = state.k_plus - target_k_plus
  residual_minus = state.k_minus - target_k_minus
  if (
    gradient_mismatch > compatibility_tolerance
    or max(abs(residual_plus), abs(residual_minus)) > compatibility_tolerance
  ):
    return MocRotationalCharacteristicPointResult(
      status=MocRotationalCharacteristicStatus.COMPATIBILITY_FAILURE,
      state=state,
      point_m=point,
      entropy_gradient_over_R_per_m=entropy_gradient,
      entropy_gradient_mismatch_over_R_per_m=gradient_mismatch,
      compatibility_residual_plus_rad=residual_plus,
      compatibility_residual_minus_rad=residual_minus,
      geometry_residual=geometry_residual,
      intersection_status=intersection_status,
      message='rotational entropy or characteristic compatibility residual exceeded tolerance',
    )
  ####
  return MocRotationalCharacteristicPointResult(
    status=MocRotationalCharacteristicStatus.CONVERGED,
    state=state,
    point_m=point,
    entropy_gradient_over_R_per_m=entropy_gradient,
    entropy_gradient_mismatch_over_R_per_m=gradient_mismatch,
    compatibility_residual_plus_rad=residual_plus,
    compatibility_residual_minus_rad=residual_minus,
    geometry_residual=geometry_residual,
    intersection_status=intersection_status,
  )
####


def rotational_interior_characteristic_point(
    plus_source: MocRotationalCharacteristicState,
    minus_source: MocRotationalCharacteristicState,
    *,
    position_tolerance_m: float = 1.0e-10,
    compatibility_tolerance: float = 1.0e-10,
    condition_limit: float = 1.0e10,
    maximum_geometry_iterations: int = 16,
) -> MocRotationalCharacteristicPointResult:
  """Advance an interior point from incoming ``C+`` and ``C-`` states.

  The update alternates characteristic intersection and entropy-aware state
  reconstruction until both geometry and state converge. The entropy at the
  intersection is obtained by equating the two characteristic estimates of
  the streamline-normal entropy gradient. NACA Report 841 equations 41--42
  then give the entropy corrections to ``theta - nu`` and ``theta + nu``.
  Uniform entropy recovers the standard MOC invariants exactly.
  """

  if not isinstance(plus_source, MocRotationalCharacteristicState):
    return _failure(
      MocRotationalCharacteristicStatus.INVALID_INPUT,
      'plus_source must be a rotational characteristic state',
    )
  ####
  if not isinstance(minus_source, MocRotationalCharacteristicState):
    return _failure(
      MocRotationalCharacteristicStatus.INVALID_INPUT,
      'minus_source must be a rotational characteristic state',
    )
  ####
  if not isfinite(position_tolerance_m) or position_tolerance_m <= 0.0:
    raise ValueError('position_tolerance_m must be finite and positive')
  ####
  if not isfinite(compatibility_tolerance) or compatibility_tolerance <= 0.0:
    raise ValueError('compatibility_tolerance must be finite and positive')
  ####
  if not isfinite(condition_limit) or condition_limit <= 1.0:
    raise ValueError('condition_limit must be finite and greater than one')
  ####
  if (
    isinstance(maximum_geometry_iterations, bool)
    or not isinstance(maximum_geometry_iterations, int)
    or maximum_geometry_iterations < 0
  ):
    raise ValueError('maximum_geometry_iterations must be a nonnegative integer')
  ####
  if abs(plus_source.gamma - minus_source.gamma) > compatibility_tolerance:
    return _failure(
      MocRotationalCharacteristicStatus.INVALID_INPUT,
      'incoming rotational characteristic states must use the same gamma',
    )
  ####

  initial_intersection = intersect_rays(
    _characteristic_ray_between(
      plus_source,
      plus_source,
      CharacteristicFamily.PLUS,
    ),
    _characteristic_ray_between(
      minus_source,
      minus_source,
      CharacteristicFamily.MINUS,
    ),
    condition_limit=condition_limit,
    parameter_tolerance=position_tolerance_m,
  )
  if not initial_intersection.is_success or initial_intersection.point is None:
    return _failure(
      MocRotationalCharacteristicStatus.GEOMETRY_FAILURE,
      f'rotational characteristic rays do not intersect forward: {initial_intersection.status.value}',
      geometry_residual=initial_intersection.residual,
      intersection_status=initial_intersection.status.value,
    )
  ####
  point = (
    float(initial_intersection.point[0]),
    float(initial_intersection.point[1]),
  )
  candidate = _rotational_state_at_point(
    plus_source,
    minus_source,
    point,
    geometry_residual=initial_intersection.residual,
    intersection_status=initial_intersection.status.value,
    geometry_target=None,
    position_tolerance_m=position_tolerance_m,
    compatibility_tolerance=compatibility_tolerance,
  )
  if not candidate.converged or candidate.state is None:
    return candidate
  ####
  if maximum_geometry_iterations == 0:
    return candidate
  ####

  for iteration in range(1, maximum_geometry_iterations + 1):
    intersection = intersect_rays(
      _characteristic_ray_between(
        plus_source,
        candidate.state,
        CharacteristicFamily.PLUS,
      ),
      _characteristic_ray_between(
        minus_source,
        candidate.state,
        CharacteristicFamily.MINUS,
      ),
      condition_limit=condition_limit,
      parameter_tolerance=position_tolerance_m,
    )
    if not intersection.is_success or intersection.point is None:
      return _failure(
        MocRotationalCharacteristicStatus.GEOMETRY_FAILURE,
        f'rotational state/geometry iteration failed: {intersection.status.value}',
        geometry_residual=intersection.residual,
        intersection_status=intersection.status.value,
      )
    ####
    point = (float(intersection.point[0]), float(intersection.point[1]))
    updated = _rotational_state_at_point(
      plus_source,
      minus_source,
      point,
      geometry_residual=intersection.residual,
      intersection_status=intersection.status.value,
      geometry_target=candidate.state,
      position_tolerance_m=position_tolerance_m,
      compatibility_tolerance=compatibility_tolerance,
    )
    if not updated.converged or updated.state is None or updated.point_m is None:
      return replace(updated, geometry_iteration_count=iteration)
    ####
    previous_state = candidate.state
    previous_point = candidate.point_m
    if previous_point is None:
      return _failure(
        MocRotationalCharacteristicStatus.GEOMETRY_FAILURE,
        'rotational state/geometry iteration lost its previous point',
      )
    ####
    displacement = sqrt(
      (updated.point_m[0] - previous_point[0]) ** 2
      + (updated.point_m[1] - previous_point[1]) ** 2
    )
    state_change = max(
      abs(updated.state.theta_rad - previous_state.theta_rad),
      abs(updated.state.mach - previous_state.mach)
      / max(1.0, abs(updated.state.mach)),
      abs(updated.state.entropy_over_R - previous_state.entropy_over_R),
    )
    candidate = replace(
      updated,
      geometry_iteration_count=iteration,
      geometry_update_residual_m=displacement,
      state_update_residual=state_change,
    )
    if displacement <= position_tolerance_m and state_change <= compatibility_tolerance:
      return candidate
    ####
  ####
  return replace(
    candidate,
    status=MocRotationalCharacteristicStatus.MAX_ITERATIONS,
    message='rotational characteristic state and geometry did not converge',
  )
####
