"""Conservative Euler residual on a body-fitted axisymmetric radial mesh.

This research residual maps fixed normalized radial coordinates to a
solver-supplied contact radius at each axial station. It couples exact
quiescent-ambient contact-panel traction into finite-volume balances, while
returning pressure and no-penetration defects for a later shape solve. It does
not update the shape, place a shock, or close the source/outlet globally.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import fsum, isclose, isfinite, pi, sqrt
from typing import Sequence

from exhaust_plume.models.moc.axisymmetric_euler import (
  ConservativeState,
  EulerFlux,
  _finite_vector,
  _rusanov_normal_flux,
  _state_thermodynamics,
  _validate_edges,
)
from exhaust_plume.models.moc.axisymmetric_euler_free_boundary import (
  AxisymmetricQuiescentContactPanel,
  AxisymmetricQuiescentContactPanelResult,
  evaluate_axisymmetric_quiescent_contact_panel,
)
from exhaust_plume.models.moc.euler_source_boundary import (
  MocEulerSourceBoundaryGeometry,
  MocEulerSourceBoundaryProfile,
  measure_moc_euler_source_boundary_profile,
)

__all__ = (
  'AxisymmetricBodyFittedEulerResidual',
  'evaluate_axisymmetric_body_fitted_euler_residual',
  'AxisymmetricContactShapeUpdate',
  'advance_axisymmetric_contact_shape_from_kinematics',
)

_EOS_ID = 'calorically-perfect-gas-v1'
_ZERO_FLUX: EulerFlux = (0.0, 0.0, 0.0, 0.0)


@dataclass(frozen=True, slots=True)
class AxisymmetricBodyFittedEulerResidual:
  """Conservative balance and contact audit for one body-fitted mesh."""

  source_profile_fingerprint: str
  source_profile_flux_replay_verified: bool
  gamma: float
  x_edges_m: tuple[float, ...]
  radial_face_edges_by_axial_station_m: tuple[tuple[float, ...], ...]
  contact_panel_results_by_axial_cell: tuple[
    AxisymmetricQuiescentContactPanelResult, ...
  ]
  cell_volumes_m3_by_axial_radial_index: tuple[tuple[float, ...], ...]
  cell_residuals_by_axial_radial_index: tuple[
    tuple[ConservativeState, ...], ...
  ]
  integrated_boundary_flux_by_component: EulerFlux
  integrated_geometric_source_by_component: EulerFlux
  integrated_volumetric_source_by_component: EulerFlux
  integrated_global_balance_by_component: EulerFlux
  max_absolute_residual_by_component: EulerFlux
  source_output_match_verified: bool = False
  global_coupling_verified: bool = False
  production_claim_allowed: bool = False
  integrated_cell_assembly_term_abs_sum_by_component: EulerFlux | None = None

  def __post_init__(self) -> None:
    if not self.source_profile_fingerprint:
      raise ValueError('source_profile_fingerprint must be non-empty')
    ####
    if self.source_profile_flux_replay_verified is not True:
      raise ValueError('body-fitted residual requires a replayed source profile')
    ####
    gamma = float(self.gamma)
    if not isfinite(gamma) or gamma <= 1.0:
      raise ValueError('gamma must be finite and greater than one')
    ####
    object.__setattr__(self, 'gamma', gamma)
    x_edges = _validate_edges(self.x_edges_m, 'x_edges_m')
    object.__setattr__(self, 'x_edges_m', x_edges)
    radial_edges = tuple(
      _finite_vector(row, 'radial_face_edges_by_axial_station_m')
      for row in self.radial_face_edges_by_axial_station_m
    )
    if len(radial_edges) != len(x_edges):
      raise ValueError('one radial face row is required per axial station')
    ####
    if not radial_edges or any(len(row) != len(radial_edges[0]) for row in radial_edges):
      raise ValueError('all axial stations must have the same radial face count')
    ####
    if any(
      right <= left
      for row in radial_edges
      for left, right in zip(row, row[1:])
    ):
      raise ValueError('radial face edges must increase at every axial station')
    ####
    if any(not isclose(row[0], 0.0, rel_tol=0.0, abs_tol=1.0e-12) for row in radial_edges):
      raise ValueError('each radial face row must start at the symmetry axis')
    ####
    object.__setattr__(self, 'radial_face_edges_by_axial_station_m', radial_edges)
    axial_count = len(x_edges) - 1
    radial_count = len(radial_edges[0]) - 1
    panels = tuple(self.contact_panel_results_by_axial_cell)
    if len(panels) != axial_count or any(
      not isinstance(panel, AxisymmetricQuiescentContactPanelResult)
      for panel in panels
    ):
      raise ValueError('one valid contact-panel result is required per axial cell')
    ####
    for index, result in enumerate(panels):
      panel = result.panel
      if (
        panel.x_start_m != x_edges[index]
        or panel.x_end_m != x_edges[index + 1]
        or panel.radius_start_m != radial_edges[index][-1]
        or panel.radius_end_m != radial_edges[index + 1][-1]
      ):
        raise ValueError('contact-panel geometry must match the body-fitted mesh')
      ####
    ####
    object.__setattr__(self, 'contact_panel_results_by_axial_cell', panels)
    volumes = tuple(
      tuple(float(value) for value in row)
      for row in self.cell_volumes_m3_by_axial_radial_index
    )
    residuals = tuple(
      tuple(tuple(float(value) for value in state) for state in row)
      for row in self.cell_residuals_by_axial_radial_index
    )
    if len(volumes) != axial_count or len(residuals) != axial_count:
      raise ValueError('cell volume and residual rows must match axial cells')
    ####
    if any(len(row) != radial_count for row in volumes) or any(
      len(row) != radial_count for row in residuals
    ):
      raise ValueError('cell volume and residual rows must match radial cells')
    ####
    if any(not isfinite(value) or value <= 0.0 for row in volumes for value in row):
      raise ValueError('cell volumes must be finite and positive')
    ####
    if any(
      len(state) != 4 or any(not isfinite(value) for value in state)
      for row in residuals
      for state in row
    ):
      raise ValueError('each finite-volume residual must have four finite components')
    ####
    object.__setattr__(self, 'cell_volumes_m3_by_axial_radial_index', volumes)
    object.__setattr__(self, 'cell_residuals_by_axial_radial_index', residuals)
    for name in (
      'integrated_boundary_flux_by_component',
      'integrated_geometric_source_by_component',
      'integrated_volumetric_source_by_component',
      'integrated_global_balance_by_component',
      'max_absolute_residual_by_component',
    ):
      values = tuple(float(value) for value in getattr(self, name))
      if len(values) != 4 or any(not isfinite(value) for value in values):
        raise ValueError(f'{name} must contain four finite components')
      ####
      object.__setattr__(self, name, values)
    ####
    expected_balance = tuple(
      self.integrated_boundary_flux_by_component[index]
      - self.integrated_geometric_source_by_component[index]
      - self.integrated_volumetric_source_by_component[index]
      for index in range(4)
    )
    if any(
      not isclose(actual, expected, rel_tol=2.0e-12, abs_tol=2.0e-10)
      for actual, expected in zip(
        self.integrated_global_balance_by_component,
        expected_balance,
        strict=True,
      )
    ):
      raise ValueError('global balance must match boundary flux and source integrals')
    ####
    integrated_cell_terms = tuple(
      tuple(
        residuals[axial_index][radial_index][component]
        * volumes[axial_index][radial_index]
        for axial_index in range(axial_count)
        for radial_index in range(radial_count)
      )
      for component in range(4)
    )
    integrated_cell_residual = tuple(
      fsum(terms) for terms in integrated_cell_terms
    )
    if self.integrated_cell_assembly_term_abs_sum_by_component is None:
      # Preserve direct construction of this research result from older
      # callers; evaluator-produced results always pass the assembly scale.
      assembly_term_abs_sum = tuple(
        fsum(abs(value) for value in terms)
        for terms in integrated_cell_terms
      )
    else:
      assembly_term_abs_sum = tuple(
        float(value)
        for value in self.integrated_cell_assembly_term_abs_sum_by_component
      )
      if len(assembly_term_abs_sum) != 4 or any(
        not isfinite(value) or value < 0.0
        for value in assembly_term_abs_sum
      ):
        raise ValueError(
          'integrated_cell_assembly_term_abs_sum_by_component must contain '
          'four finite nonnegative components'
        )
      ####
    ####
    object.__setattr__(
      self,
      'integrated_cell_assembly_term_abs_sum_by_component',
      assembly_term_abs_sum,
    )
    # This is a representational consistency check only. Its scale comes from
    # the absolute terms entering the conservative cell assembly, before
    # cancellation; the solver's physical global-balance gate is independent.
    if any(
      abs(actual - expected)
      > max(
        5.0e-10,
        5.0e-12
        * max(
          assembly_scale,
          abs(actual),
          abs(expected),
        ),
      )
      for actual, expected, assembly_scale in zip(
        integrated_cell_residual,
        self.integrated_global_balance_by_component,
        assembly_term_abs_sum,
        strict=True,
      )
    ):
      raise ValueError('cell residuals must reconcile to the global balance')
    ####
    expected_maxima = tuple(
      max(
        abs(residuals[axial_index][radial_index][component])
        for axial_index in range(axial_count)
        for radial_index in range(radial_count)
      )
      for component in range(4)
    )
    if any(
      not isclose(actual, expected, rel_tol=2.0e-12, abs_tol=2.0e-10)
      for actual, expected in zip(
        self.max_absolute_residual_by_component,
        expected_maxima,
        strict=True,
      )
    ):
      raise ValueError('maximum residual report must match retained cell residuals')
    ####
    for name in (
      'source_output_match_verified',
      'global_coupling_verified',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.source_output_match_verified or self.global_coupling_verified or self.production_claim_allowed:
      raise ValueError('a local body-fitted residual cannot promote plume claims')
    ####
  ####

  @property
  def axial_cell_count(self) -> int:
    return len(self.x_edges_m) - 1
  ####

  @property
  def radial_cell_count(self) -> int:
    return len(self.radial_face_edges_by_axial_station_m[0]) - 1
  ####

  @property
  def field_unknown_count(self) -> int:
    return 4 * self.axial_cell_count * self.radial_cell_count
  ####

  @property
  def contact_shape_unknown_count(self) -> int:
    # The inlet radius is fixed by the exact nozzle profile.
    return self.axial_cell_count
  ####

  @property
  def contact_kinematic_residual_count(self) -> int:
    return self.axial_cell_count
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-body-fitted-euler-residual-v1',
      'source_profile_fingerprint': self.source_profile_fingerprint,
      'source_profile_flux_replay_verified': self.source_profile_flux_replay_verified,
      'gamma': self.gamma,
      'x_edges_m': self.x_edges_m,
      'radial_face_edges_by_axial_station_m': (
        self.radial_face_edges_by_axial_station_m
      ),
      'axial_cell_count': self.axial_cell_count,
      'radial_cell_count': self.radial_cell_count,
      'field_unknown_count': self.field_unknown_count,
      'field_balance_residual_count': self.field_unknown_count,
      'contact_shape_unknown_count': self.contact_shape_unknown_count,
      'contact_kinematic_residual_count': self.contact_kinematic_residual_count,
      'contact_pressure_compatibility_is_diagnostic': True,
      'contact_panel_results': tuple(panel.as_report() for panel in self.contact_panel_results_by_axial_cell),
      'cell_volumes_m3_by_axial_radial_index': (
        self.cell_volumes_m3_by_axial_radial_index
      ),
      'cell_residuals_by_axial_radial_index': self.cell_residuals_by_axial_radial_index,
      'integrated_boundary_flux_by_component': self.integrated_boundary_flux_by_component,
      'integrated_geometric_source_by_component': self.integrated_geometric_source_by_component,
      'integrated_volumetric_source_by_component': self.integrated_volumetric_source_by_component,
      'integrated_global_balance_by_component': self.integrated_global_balance_by_component,
      'integrated_cell_assembly_term_abs_sum_by_component': (
        self.integrated_cell_assembly_term_abs_sum_by_component
      ),
      'max_absolute_residual_by_component': self.max_absolute_residual_by_component,
      'source_output_match_verified': False,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class AxisymmetricContactShapeUpdate:
  """One geometry update derived from the contact no-penetration law."""

  source_profile_fingerprint: str
  relaxation: float
  x_edges_m: tuple[float, ...]
  previous_contact_radii_m: tuple[float, ...]
  updated_contact_radii_m: tuple[float, ...]
  axial_velocity_by_panel_m_s: tuple[float, ...]
  radial_velocity_by_panel_m_s: tuple[float, ...]
  contact_radius_change_by_station_m: tuple[float, ...]
  normal_velocity_before_by_panel_m_s: tuple[float, ...]
  normal_velocity_after_by_panel_m_s: tuple[float, ...]
  source_output_match_verified: bool = False
  global_coupling_verified: bool = False
  production_claim_allowed: bool = False

  def __post_init__(self) -> None:
    if not self.source_profile_fingerprint:
      raise ValueError('source_profile_fingerprint must be non-empty')
    ####
    relaxation = float(self.relaxation)
    if not isfinite(relaxation) or relaxation <= 0.0 or relaxation > 1.0:
      raise ValueError('relaxation must be finite and in (0, 1]')
    ####
    object.__setattr__(self, 'relaxation', relaxation)
    x_edges = _validate_edges(self.x_edges_m, 'x_edges_m')
    object.__setattr__(self, 'x_edges_m', x_edges)
    names = (
      'previous_contact_radii_m',
      'updated_contact_radii_m',
      'axial_velocity_by_panel_m_s',
      'radial_velocity_by_panel_m_s',
      'contact_radius_change_by_station_m',
      'normal_velocity_before_by_panel_m_s',
      'normal_velocity_after_by_panel_m_s',
    )
    for name in names:
      values = tuple(float(value) for value in getattr(self, name))
      if any(not isfinite(value) for value in values):
        raise ValueError(f'{name} must contain finite values')
      ####
      object.__setattr__(self, name, values)
    ####
    previous = self.previous_contact_radii_m
    updated = self.updated_contact_radii_m
    panel_count = len(previous) - 1
    if (
      panel_count < 1
      or len(updated) != len(previous)
      or len(x_edges) != len(previous)
    ):
      raise ValueError('previous and updated contact radii must describe panels')
    ####
    for name in (
      'axial_velocity_by_panel_m_s',
      'radial_velocity_by_panel_m_s',
      'normal_velocity_before_by_panel_m_s',
      'normal_velocity_after_by_panel_m_s',
    ):
      if len(getattr(self, name)) != panel_count:
        raise ValueError(f'{name} must contain one value per panel')
      ####
    ####
    if len(self.contact_radius_change_by_station_m) != len(previous):
      raise ValueError('contact radius change must contain one value per station')
    ####
    if any(radius <= 0.0 for radius in (*previous, *updated)):
      raise ValueError('contact radii must remain positive')
    ####
    if not isclose(previous[0], updated[0], rel_tol=0.0, abs_tol=1.0e-12):
      raise ValueError('the source-bound inlet radius must remain fixed')
    ####
    for index, (old, new, delta) in enumerate(
      zip(previous, updated, self.contact_radius_change_by_station_m, strict=True)
    ):
      if not isclose(new - old, delta, rel_tol=2.0e-12, abs_tol=1.0e-12):
        raise ValueError('reported contact-radius changes must match the geometry')
      ####
    ####
    for index in range(panel_count):
      ux = self.axial_velocity_by_panel_m_s[index]
      ur = self.radial_velocity_by_panel_m_s[index]
      if ux <= 0.0:
        raise ValueError('contact shape update requires downstream axial flow')
      ####
      dx = x_edges[index + 1] - x_edges[index]
      target_radius = updated[index] + dx * (
        self.radial_velocity_by_panel_m_s[index] / ux
      )
      expected_radius = previous[index + 1] + relaxation * (
        target_radius - previous[index + 1]
      )
      if not isclose(
        updated[index + 1],
        expected_radius,
        rel_tol=2.0e-12,
        abs_tol=1.0e-12,
      ):
        raise ValueError('updated contact radii must replay the kinematic step')
      ####
      for radii, reported, label in (
        (previous, self.normal_velocity_before_by_panel_m_s[index], 'before'),
        (updated, self.normal_velocity_after_by_panel_m_s[index], 'after'),
      ):
        dx = x_edges[index + 1] - x_edges[index]
        dr = radii[index + 1] - radii[index]
        length = sqrt(dx * dx + dr * dr)
        normal_velocity = (-ux * dr + ur * dx) / length
        if not isclose(
          normal_velocity,
          reported,
          rel_tol=2.0e-12,
          abs_tol=1.0e-12,
        ):
          raise ValueError(f'normal velocity {label} must match geometry and velocity')
        ####
      ####
    ####
    for name in (
      'source_output_match_verified',
      'global_coupling_verified',
      'production_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.source_output_match_verified or self.global_coupling_verified or self.production_claim_allowed:
      raise ValueError('a contact geometry update cannot promote plume claims')
    ####
  ####

  def as_report(self) -> dict[str, object]:
    return {
      'model': 'axisymmetric-contact-kinematic-shape-update-v1',
      'source_profile_fingerprint': self.source_profile_fingerprint,
      'relaxation': self.relaxation,
      'x_edges_m': self.x_edges_m,
      'previous_contact_radii_m': self.previous_contact_radii_m,
      'updated_contact_radii_m': self.updated_contact_radii_m,
      'axial_velocity_by_panel_m_s': self.axial_velocity_by_panel_m_s,
      'radial_velocity_by_panel_m_s': self.radial_velocity_by_panel_m_s,
      'contact_radius_change_by_station_m': self.contact_radius_change_by_station_m,
      'normal_velocity_before_by_panel_m_s': self.normal_velocity_before_by_panel_m_s,
      'normal_velocity_after_by_panel_m_s': self.normal_velocity_after_by_panel_m_s,
      'source_output_match_verified': False,
      'global_coupling_verified': False,
      'production_claim_allowed': False,
    }
  ####
####


def advance_axisymmetric_contact_shape_from_kinematics(
  residual: AxisymmetricBodyFittedEulerResidual,
  *,
  relaxation: float = 1.0,
) -> AxisymmetricContactShapeUpdate:
  """Update panel ordinates from ``dR/dx = u_r/u_x`` at the contact.

  Each outermost cell average supplies the local velocity for one panel. With
  unit relaxation, the resulting panel is exactly tangent to that velocity.
  Under-relaxation is available for a later coupled nonlinear iteration. This
  operation changes only geometry; it does not advance the Euler state or
  establish pressure compatibility.
  """

  if not isinstance(residual, AxisymmetricBodyFittedEulerResidual):
    raise TypeError('residual must be an AxisymmetricBodyFittedEulerResidual')
  ####
  factor = float(relaxation)
  if not isfinite(factor) or factor <= 0.0 or factor > 1.0:
    raise ValueError('relaxation must be finite and in (0, 1]')
  ####
  x_edges = residual.x_edges_m
  previous_radii = tuple(
    station_edges[-1]
    for station_edges in residual.radial_face_edges_by_axial_station_m
  )
  updated_radii = [previous_radii[0]]
  axial_velocities: list[float] = []
  radial_velocities: list[float] = []
  normal_before: list[float] = []
  normal_after: list[float] = []
  for axial_index, panel_result in enumerate(
    residual.contact_panel_results_by_axial_cell
  ):
    density, momentum_x, momentum_r, _energy = panel_result.conservative_state
    velocity_x = momentum_x / density
    velocity_r = momentum_r / density
    if not isfinite(velocity_x) or velocity_x <= 0.0:
      raise ValueError(
        f'contact panel {axial_index} has no positive downstream axial velocity'
      )
    ####
    dx = x_edges[axial_index + 1] - x_edges[axial_index]
    old_slope = (
      previous_radii[axial_index + 1] - previous_radii[axial_index]
    ) / dx
    old_length = sqrt(1.0 + old_slope * old_slope)
    normal_before.append(
      (-velocity_x * old_slope + velocity_r) / old_length
    )
    target_radius = updated_radii[-1] + dx * velocity_r / velocity_x
    new_radius = previous_radii[axial_index + 1] + factor * (
      target_radius - previous_radii[axial_index + 1]
    )
    if not isfinite(new_radius) or new_radius <= 0.0:
      raise ValueError(
        f'contact panel {axial_index} kinematic update leaves positive radius'
      )
    ####
    new_slope = (new_radius - updated_radii[-1]) / dx
    new_length = sqrt(1.0 + new_slope * new_slope)
    normal_after.append(
      (-velocity_x * new_slope + velocity_r) / new_length
    )
    updated_radii.append(new_radius)
    axial_velocities.append(velocity_x)
    radial_velocities.append(velocity_r)
  ####

  changes = tuple(
    new - old for old, new in zip(previous_radii, updated_radii, strict=True)
  )
  return AxisymmetricContactShapeUpdate(
    source_profile_fingerprint=residual.source_profile_fingerprint,
    relaxation=factor,
    x_edges_m=x_edges,
    previous_contact_radii_m=previous_radii,
    updated_contact_radii_m=tuple(updated_radii),
    axial_velocity_by_panel_m_s=tuple(axial_velocities),
    radial_velocity_by_panel_m_s=tuple(radial_velocities),
    contact_radius_change_by_station_m=changes,
    normal_velocity_before_by_panel_m_s=tuple(normal_before),
    normal_velocity_after_by_panel_m_s=tuple(normal_after),
  )
####


def evaluate_axisymmetric_body_fitted_euler_residual(
  *,
  x_edges_m: Sequence[float],
  contact_radii_by_axial_station_m: Sequence[float],
  conservative_states_by_axial_radial_cell: Sequence[Sequence[float]],
  source_profile: MocEulerSourceBoundaryProfile,
  outlet_states_by_radial_cell: Sequence[Sequence[float]],
  ambient_pressure_Pa: float,
  volumetric_source_by_axial_radial_cell: Sequence[Sequence[float]] | None = None,
) -> AxisymmetricBodyFittedEulerResidual:
  """Assemble first-order Euler balances on a normalized-radial moving mesh.

  The exact axisymmetric source profile defines the radial face fractions at
  the inlet. Those fractions remain fixed while the outer contact radius
  changes by axial station, so the inlet profile is consumed without
  interpolation and the only shape coordinates are the downstream contact
  ordinates. Each cell is a conical frustum shell between two linearly
  varying radial faces. Rusanov fluxes are shared across all interior faces;
  the outer face uses integrated ambient traction from the contact-panel law.

  The returned contact `u dot n` defects provide one kinematic row per axial
  panel. Pressure compatibility is reported as an audit quantity because
  ambient traction already enters the conservative cell balance. Inlet and
  outlet traces remain explicit, the shock is not separately fitted, and no
  nonlinear shape/state iteration is performed here.
  """

  if not isinstance(source_profile, MocEulerSourceBoundaryProfile):
    raise TypeError('source_profile must be a MocEulerSourceBoundaryProfile')
  ####
  if source_profile.geometry is not MocEulerSourceBoundaryGeometry.AXISYMMETRIC_RADIAL:
    raise ValueError('body-fitted Euler requires an axisymmetric radial source profile')
  ####
  if source_profile.equation_of_state_id != _EOS_ID:
    raise ValueError('body-fitted Euler requires the calorically-perfect gas equation of state')
  ####
  x_edges = _validate_edges(x_edges_m, 'x_edges_m')
  if not isclose(
    x_edges[0], source_profile.x_station_m, rel_tol=0.0, abs_tol=1.0e-12
  ):
    raise ValueError('source profile station must match the body-fitted inlet plane')
  ####
  gamma_values = source_profile.gamma_by_face
  gamma = gamma_values[0]
  if any(value != gamma for value in gamma_values):
    raise ValueError('body-fitted Euler requires one constant gamma across the source profile')
  ####
  source_audit = measure_moc_euler_source_boundary_profile(source_profile)
  if not source_audit.converged:
    raise ValueError('source profile conservative-flux replay did not pass')
  ####
  if not isclose(
    source_profile.transverse_face_edges_m[0],
    0.0,
    rel_tol=0.0,
    abs_tol=1.0e-12,
  ):
    raise ValueError('axisymmetric source profile must start at the symmetry axis')
  ####
  inlet_radius = source_profile.transverse_face_edges_m[-1]
  if inlet_radius <= 0.0:
    raise ValueError('source profile must have a positive outer radius')
  ####

  contact_radii = _finite_vector(
    contact_radii_by_axial_station_m,
    'contact_radii_by_axial_station_m',
  )
  if len(contact_radii) != len(x_edges):
    raise ValueError('one contact radius is required at every axial station')
  ####
  if any(radius <= 0.0 for radius in contact_radii):
    raise ValueError('contact radii must be positive')
  ####
  if contact_radii[0] != inlet_radius:
    raise ValueError('inlet contact radius must exactly match the source profile')
  ####
  radial_fractions = tuple(
    edge / inlet_radius for edge in source_profile.transverse_face_edges_m
  )
  radial_edges_by_station = (
    tuple(source_profile.transverse_face_edges_m),
    *(
      tuple(fraction * radius for fraction in radial_fractions)
      for radius in contact_radii[1:]
    ),
  )
  radial_count = source_profile.face_count
  axial_count = len(x_edges) - 1
  expected_cell_count = axial_count * radial_count
  states = tuple(
    tuple(float(value) for value in state)
    for state in conservative_states_by_axial_radial_cell
  )
  if len(states) != expected_cell_count:
    raise ValueError('conservative cell-state count does not match the body-fitted mesh')
  ####
  for state in states:
    _state_thermodynamics(state, gamma)
  ####
  outlet_states = tuple(
    tuple(float(value) for value in state)
    for state in outlet_states_by_radial_cell
  )
  if len(outlet_states) != radial_count:
    raise ValueError('one outlet boundary state is required per radial cell')
  ####
  for state in (*source_profile.conservative_states_by_face, *outlet_states):
    _state_thermodynamics(state, gamma)
  ####
  ambient_pressure = float(ambient_pressure_Pa)
  if not isfinite(ambient_pressure) or ambient_pressure <= 0.0:
    raise ValueError('ambient_pressure_Pa must be finite and positive')
  ####

  if volumetric_source_by_axial_radial_cell is None:
    volumetric_sources = tuple(_ZERO_FLUX for _ in range(expected_cell_count))
  else:
    volumetric_sources = tuple(
      tuple(float(value) for value in source)
      for source in volumetric_source_by_axial_radial_cell
    )
    if len(volumetric_sources) != expected_cell_count or any(
      len(source) != 4 for source in volumetric_sources
    ):
      raise ValueError('volumetric source vectors must align with every cell')
    ####
    if any(not isfinite(value) for source in volumetric_sources for value in source):
      raise ValueError('volumetric source components must be finite')
    ####
  ####

  def cell(axial_index: int, radial_index: int) -> ConservativeState:
    return states[axial_index * radial_count + radial_index]  # type: ignore[return-value]
  ####

  axial_fluxes: list[list[EulerFlux]] = [
    [_ZERO_FLUX for _ in range(radial_count)] for _ in range(axial_count + 1)
  ]
  for radial_index in range(radial_count):
    for axial_face in range(axial_count + 1):
      if axial_face == 0:
        left = source_profile.conservative_states_by_face[radial_index]
        right = cell(0, radial_index)
      elif axial_face == axial_count:
        left = cell(axial_count - 1, radial_index)
        right = outlet_states[radial_index]
      else:
        left = cell(axial_face - 1, radial_index)
        right = cell(axial_face, radial_index)
      ####
      axial_fluxes[axial_face][radial_index] = _rusanov_normal_flux(
        left, right, gamma, 1.0, 0.0
      )
    ####
  ####

  radial_integrated_fluxes: list[list[EulerFlux]] = [
    [_ZERO_FLUX for _ in range(radial_count + 1)]
    for _ in range(axial_count)
  ]
  contact_results: list[AxisymmetricQuiescentContactPanelResult] = []
  for axial_index in range(axial_count):
    x0 = x_edges[axial_index]
    x1 = x_edges[axial_index + 1]
    dx = x1 - x0
    radial0 = radial_edges_by_station[axial_index]
    radial1 = radial_edges_by_station[axial_index + 1]
    for radial_face in range(1, radial_count):
      delta_radius = radial1[radial_face] - radial0[radial_face]
      length = sqrt(dx * dx + delta_radius * delta_radius)
      normal_x = -delta_radius / length
      normal_r = dx / length
      area = pi * (radial0[radial_face] + radial1[radial_face]) * length
      low_state = cell(axial_index, radial_face - 1)
      high_state = cell(axial_index, radial_face)
      flux = _rusanov_normal_flux(
        low_state,
        high_state,
        gamma,
        normal_x,
        normal_r,
      )
      radial_integrated_fluxes[axial_index][radial_face] = tuple(
        value * area for value in flux
      )  # type: ignore[assignment]
    ####
    panel = AxisymmetricQuiescentContactPanel(
      x_start_m=x0,
      x_end_m=x1,
      radius_start_m=radial0[-1],
      radius_end_m=radial1[-1],
      ambient_pressure_Pa=ambient_pressure,
    )
    panel_result = evaluate_axisymmetric_quiescent_contact_panel(
      panel,
      interior_conservative_state=cell(axial_index, radial_count - 1),
      gamma=gamma,
    )
    contact_results.append(panel_result)
    radial_integrated_fluxes[axial_index][-1] = (
      panel_result.integrated_boundary_flux_by_component
    )
  ####

  cell_residual_integrals = [
    [[0.0, 0.0, 0.0, 0.0] for _ in range(radial_count)]
    for _ in range(axial_count)
  ]
  cell_volumes: list[list[float]] = [
    [0.0 for _ in range(radial_count)] for _ in range(axial_count)
  ]
  boundary_flux = [0.0, 0.0, 0.0, 0.0]
  geometric_source = [0.0, 0.0, 0.0, 0.0]
  volumetric_source = [0.0, 0.0, 0.0, 0.0]
  cell_assembly_term_abs_values: list[list[float]] = [
    [] for _ in range(4)
  ]

  for axial_index in range(axial_count):
    dx = x_edges[axial_index + 1] - x_edges[axial_index]
    radial0 = radial_edges_by_station[axial_index]
    radial1 = radial_edges_by_station[axial_index + 1]
    for radial_index in range(radial_count):
      inner0 = radial0[radial_index]
      inner1 = radial1[radial_index]
      outer0 = radial0[radial_index + 1]
      outer1 = radial1[radial_index + 1]
      volume = (
        pi
        * dx
        / 3.0
        * (
          outer0 * outer0
          + outer0 * outer1
          + outer1 * outer1
          - inner0 * inner0
          - inner0 * inner1
          - inner1 * inner1
        )
      )
      if not isfinite(volume) or volume <= 0.0:
        raise ValueError('body-fitted mesh contains a nonpositive cell volume')
      ####
      cell_volumes[axial_index][radial_index] = volume
      left_area = pi * (outer0 * outer0 - inner0 * inner0)
      right_area = pi * (outer1 * outer1 - inner1 * inner1)
      pressure = _state_thermodynamics(cell(axial_index, radial_index), gamma)[3]
      geometric_source_integral = (
        pi
        * pressure
        * dx
        * ((outer0 - inner0) + (outer1 - inner1))
      )
      geometric_source[2] += geometric_source_integral
      cell_residual_integrals[axial_index][radial_index][2] -= geometric_source_integral
      source_vector = volumetric_sources[
        axial_index * radial_count + radial_index
      ]
      for component in range(4):
        source_integral = source_vector[component] * volume
        axial_right_term = (
          axial_fluxes[axial_index + 1][radial_index][component] * right_area
        )
        axial_left_term = (
          axial_fluxes[axial_index][radial_index][component] * left_area
        )
        radial_outer_term = radial_integrated_fluxes[axial_index][radial_index + 1][component]
        radial_inner_term = radial_integrated_fluxes[axial_index][radial_index][component]
        cell_assembly_term_abs_values[component].extend(
          (
            abs(source_integral),
            abs(axial_right_term),
            abs(axial_left_term),
            abs(radial_outer_term),
            abs(radial_inner_term),
            *(
              (abs(geometric_source_integral),)
              if component == 2
              else ()
            ),
          )
        )
        volumetric_source[component] += source_integral
        cell_residual_integrals[axial_index][radial_index][component] -= source_integral
        cell_residual_integrals[axial_index][radial_index][component] += (
          axial_right_term - axial_left_term
        )
        cell_residual_integrals[axial_index][radial_index][component] += (
          radial_outer_term - radial_inner_term
        )
        if axial_index == 0:
          boundary_flux[component] -= (
            axial_fluxes[0][radial_index][component] * left_area
          )
        ####
        if axial_index == axial_count - 1:
          boundary_flux[component] += (
            axial_fluxes[-1][radial_index][component] * right_area
          )
        ####
      ####
      if radial_index == radial_count - 1:
        for component in range(4):
          boundary_flux[component] += (
            radial_integrated_fluxes[axial_index][-1][component]
          )
        ####
      ####
    ####
  ####

  residual_rows: list[tuple[ConservativeState, ...]] = []
  maxima = [0.0, 0.0, 0.0, 0.0]
  for axial_index in range(axial_count):
    row: list[ConservativeState] = []
    for radial_index in range(radial_count):
      volume = cell_volumes[axial_index][radial_index]
      normalized = tuple(
        value / volume
        for value in cell_residual_integrals[axial_index][radial_index]
      )
      for component, value in enumerate(normalized):
        maxima[component] = max(maxima[component], abs(value))
      ####
      row.append(normalized)  # type: ignore[arg-type]
    ####
    residual_rows.append(tuple(row))
  ####

  global_balance = tuple(
    boundary_flux[index] - geometric_source[index] - volumetric_source[index]
    for index in range(4)
  )
  return AxisymmetricBodyFittedEulerResidual(
    source_profile_fingerprint=source_profile.source_result_fingerprint,
    source_profile_flux_replay_verified=source_audit.converged,
    gamma=gamma,
    x_edges_m=x_edges,
    radial_face_edges_by_axial_station_m=radial_edges_by_station,
    contact_panel_results_by_axial_cell=tuple(contact_results),
    cell_volumes_m3_by_axial_radial_index=tuple(
      tuple(row) for row in cell_volumes
    ),
    cell_residuals_by_axial_radial_index=tuple(residual_rows),
    integrated_boundary_flux_by_component=tuple(boundary_flux),  # type: ignore[arg-type]
    integrated_geometric_source_by_component=tuple(geometric_source),  # type: ignore[arg-type]
    integrated_volumetric_source_by_component=tuple(volumetric_source),  # type: ignore[arg-type]
    integrated_global_balance_by_component=global_balance,  # type: ignore[arg-type]
    integrated_cell_assembly_term_abs_sum_by_component=tuple(
      fsum(values) for values in cell_assembly_term_abs_values
    ),  # type: ignore[arg-type]
    max_absolute_residual_by_component=tuple(maxima),  # type: ignore[arg-type]
  )
####
