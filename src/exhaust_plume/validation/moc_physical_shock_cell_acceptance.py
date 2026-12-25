"""Acceptance boundary for physical MOC first-cell lengths.

The existing MOC fit and external-comparison operators intentionally produce
research evidence only.  This module composes their gates without changing
either solver: a physical first-cell length is accepted only when the exact
P3 refinement lineage, canonical reflected/Euler closure, stable solver-owned
length, indexed external comparison, and explicit first-cell uncertainty are
all present.  It never authorizes a product claim or continued-chain
promotion.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Any, Sequence

from exhaust_plume.validation.moc_external_comparisons import (
  MocShockCellExternalDataset,
  MocShockCellExternalFeature,
  MocShockCellExternalPromotionPolicy,
)
from exhaust_plume.validation.moc_global_coupled_shock_cell_chain_refinement import (
  MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackShockCellChainRefinementRun,
  MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackShockCellExternalValidationReview,
  review_reflected_domain_global_coupled_boundary_condition_feedback_shock_cell_external_validation,
)

__all__ = (
  'MOC_PHYSICAL_SHOCK_CELL_LENGTH_ACCEPTANCE_OPERATOR_ID',
  'MocPhysicalShockCellLengthAcceptanceStatus',
  'MocPhysicalShockCellLengthAcceptance',
  'review_moc_physical_shock_cell_length_acceptance',
)


MOC_PHYSICAL_SHOCK_CELL_LENGTH_ACCEPTANCE_OPERATOR_ID = (
  'op.moc.physical-shock-cell-length-acceptance'
)


class MocPhysicalShockCellLengthAcceptanceStatus(str, Enum):
  """Typed outcome of the non-promoting physical-length gate."""

  ACCEPTED_PHYSICAL_FIRST_CELL_LENGTH = (
    'accepted-physical-first-cell-length'
  )
  INVALID_INPUT = 'invalid_input'
  BLOCKED_LOCAL_CLOSURE = 'blocked-local-physical-closure'
  BLOCKED_CANONICAL_CLOSURE = 'blocked-canonical-reflected-closure'
  BLOCKED_REFINEMENT = 'blocked-first-cell-refinement'
  BLOCKED_FIRST_CELL_STABILITY = 'blocked-first-cell-length-stability'
  BLOCKED_EXTERNAL_DATA = 'blocked-external-data'
  BLOCKED_EXTERNAL_COMPARISON = 'blocked-external-comparison'
  BLOCKED_REQUIRED_LENGTH_FEATURE = 'blocked-required-axial-length-feature'
  BLOCKED_EXTERNAL_UNCERTAINTY = 'blocked-external-length-uncertainty'
####


def _finite_optional(name: str, value: float | None) -> float | None:
  if value is None:
    return None
  ####
  numeric = float(value)
  if not isfinite(numeric) or numeric < 0.0:
    raise ValueError(f'{name} must be finite and nonnegative when supplied')
  ####
  return numeric
####


@dataclass(frozen=True, slots=True)
class MocPhysicalShockCellLengthAcceptance:
  """Evidence for one physical first-cell acceptance decision.

  ``physical_length_accepted`` is deliberately narrower than a production
  claim.  Even a future accepted result keeps ``chain_promotion_allowed`` and
  ``product_claim_allowed`` false until the separate continued-chain and
  product release gates pass.
  """

  status: MocPhysicalShockCellLengthAcceptanceStatus
  external_review: (
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackShockCellExternalValidationReview
    | None
  ) = None
  local_physical_closure_verified: bool = False
  canonical_free_boundary_verified: bool = False
  canonical_euler_verified: bool = False
  downstream_boundary_closure_verified: bool = False
  refinement_verified: bool = False
  first_cell_length_stability_verified: bool = False
  external_validation_verified: bool = False
  axial_length_feature_verified: bool = False
  external_length_uncertainty_verified: bool = False
  candidate_first_cell_length_m: float | None = None
  candidate_resolution_uncertainty_m: float | None = None
  external_first_cell_uncertainties_m: tuple[float, ...] = ()
  accepted_first_cell_length_m: float | None = None
  physical_length_accepted: bool = False
  chain_promotion_allowed: bool = False
  product_claim_allowed: bool = False
  blockers: tuple[str, ...] = ()
  claim_status: str = 'not_accepted'
  message: str = ''

  def __post_init__(self) -> None:
    if not isinstance(
      self.status,
      MocPhysicalShockCellLengthAcceptanceStatus,
    ):
      raise TypeError('status must be a typed physical-length acceptance status')
    ####
    if self.external_review is not None and not isinstance(
      self.external_review,
      MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackShockCellExternalValidationReview,
    ):
      raise TypeError(
        'external_review must retain the typed MOC external-validation review'
      )
    ####
    for name in (
      'local_physical_closure_verified',
      'canonical_free_boundary_verified',
      'canonical_euler_verified',
      'downstream_boundary_closure_verified',
      'refinement_verified',
      'first_cell_length_stability_verified',
      'external_validation_verified',
      'axial_length_feature_verified',
      'external_length_uncertainty_verified',
      'physical_length_accepted',
      'chain_promotion_allowed',
      'product_claim_allowed',
    ):
      if not isinstance(getattr(self, name), bool):
        raise TypeError(f'{name} must be a bool')
      ####
    ####
    if self.physical_length_accepted != (
      self.status
      is MocPhysicalShockCellLengthAcceptanceStatus.ACCEPTED_PHYSICAL_FIRST_CELL_LENGTH
    ):
      raise ValueError(
        'physical_length_accepted must match the typed acceptance status'
      )
    ####
    if self.chain_promotion_allowed or self.product_claim_allowed:
      raise ValueError(
        'physical-length acceptance cannot authorize chain or product claims'
      )
    ####
    object.__setattr__(
      self,
      'candidate_first_cell_length_m',
      _finite_optional(
        'candidate_first_cell_length_m',
        self.candidate_first_cell_length_m,
      ),
    )
    object.__setattr__(
      self,
      'candidate_resolution_uncertainty_m',
      _finite_optional(
        'candidate_resolution_uncertainty_m',
        self.candidate_resolution_uncertainty_m,
      ),
    )
    uncertainties = tuple(float(value) for value in self.external_first_cell_uncertainties_m)
    if any(not isfinite(value) or value < 0.0 for value in uncertainties):
      raise ValueError(
        'external_first_cell_uncertainties_m must be finite and nonnegative'
      )
    ####
    object.__setattr__(self, 'external_first_cell_uncertainties_m', uncertainties)
    object.__setattr__(
      self,
      'accepted_first_cell_length_m',
      _finite_optional(
        'accepted_first_cell_length_m',
        self.accepted_first_cell_length_m,
      ),
    )
    if self.physical_length_accepted and self.accepted_first_cell_length_m is None:
      raise ValueError(
        'accepted physical length must retain a finite first-cell length'
      )
    ####
    blockers = tuple(str(blocker) for blocker in self.blockers)
    if any(not blocker for blocker in blockers):
      raise ValueError('blockers must contain non-empty strings')
    ####
    object.__setattr__(self, 'blockers', blockers)
    object.__setattr__(self, 'claim_status', str(self.claim_status))
    object.__setattr__(self, 'message', str(self.message))
  ####

  @property
  def converged(self) -> bool:
    """Whether the physical first-cell length gate passed."""

    return self.physical_length_accepted
  ####

  def as_report(self) -> dict[str, Any]:
    """Return the acceptance gate without promoting downstream products."""

    return {
      'operator_id': MOC_PHYSICAL_SHOCK_CELL_LENGTH_ACCEPTANCE_OPERATOR_ID,
      'status': self.status.value,
      'converged': self.converged,
      'physical_length_accepted': self.physical_length_accepted,
      'checks': {
        'local_physical_closure_verified': self.local_physical_closure_verified,
        'canonical_free_boundary_verified': self.canonical_free_boundary_verified,
        'canonical_euler_verified': self.canonical_euler_verified,
        'downstream_boundary_closure_verified': (
          self.downstream_boundary_closure_verified
        ),
        'refinement_verified': self.refinement_verified,
        'first_cell_length_stability_verified': (
          self.first_cell_length_stability_verified
        ),
        'external_validation_verified': self.external_validation_verified,
        'axial_length_feature_verified': self.axial_length_feature_verified,
        'external_length_uncertainty_verified': (
          self.external_length_uncertainty_verified
        ),
        'chain_promotion_allowed': self.chain_promotion_allowed,
        'product_claim_allowed': self.product_claim_allowed,
      },
      'candidate_first_cell_length_m': self.candidate_first_cell_length_m,
      'candidate_resolution_uncertainty_m': (
        self.candidate_resolution_uncertainty_m
      ),
      'external_first_cell_uncertainties_m': list(
        self.external_first_cell_uncertainties_m
      ),
      'accepted_first_cell_length_m': self.accepted_first_cell_length_m,
      'chain_promotion_allowed': self.chain_promotion_allowed,
      'product_claim_allowed': self.product_claim_allowed,
      'blockers': list(self.blockers),
      'external_review': (
        None if self.external_review is None else self.external_review.as_report()
      ),
      'claim_status': self.claim_status,
      'message': self.message,
    }
  ####
####


def _first_cell_external_evidence(
  external_review: (
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackShockCellExternalValidationReview
  ),
) -> tuple[bool, bool, tuple[float, ...]]:
  review = external_review.review
  if review is None or not external_review.external_validation_verified:
    return False, False, ()
  ####
  if MocShockCellExternalFeature.AXIAL_LENGTH_M not in review.policy.required_features:
    return False, False, ()
  ####
  uncertainties: list[float] = []
  length_verified = True
  uncertainty_verified = True
  for comparison in review.comparisons:
    feature_comparison = next(
      (
        item
        for item in comparison.feature_comparisons
        if item.feature is MocShockCellExternalFeature.AXIAL_LENGTH_M
      ),
      None,
    )
    if feature_comparison is None or 1 not in feature_comparison.matched_cell_indices:
      length_verified = False
      uncertainty_verified = False
      continue
    ####
    first_index = feature_comparison.matched_cell_indices.index(1)
    uncertainty = feature_comparison.observed_uncertainties_m[first_index]
    if uncertainty is None or not isfinite(float(uncertainty)) or float(uncertainty) < 0.0:
      uncertainty_verified = False
    else:
      uncertainties.append(float(uncertainty))
    ####
  ####
  return length_verified, uncertainty_verified, tuple(uncertainties)
####


def _candidate_first_cell_length(
  external_review: (
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackShockCellExternalValidationReview
  ),
) -> float | None:
  measurement = external_review.selected_chain_measurement
  if measurement is None:
    return None
  ####
  for cell in measurement.cells:
    if cell.cell_index == 1:
      return cell.axial_length_m
    ####
  ####
  return None
####


def review_moc_physical_shock_cell_length_acceptance(
  refinement_run: (
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackShockCellChainRefinementRun
  ),
  datasets: Sequence[MocShockCellExternalDataset],
  *,
  policy: MocShockCellExternalPromotionPolicy | None = None,
) -> MocPhysicalShockCellLengthAcceptance:
  """Review the complete physical first-cell acceptance boundary.

  The function reuses the exact highest-resolution P3 chain review.  It does
  not fit observations, infer uncertainty, or relabel the pressure-extrema
  diagnostic as a physical cell.  A result can accept the first-cell length
  only after canonical closure and external evidence both pass.
  """

  if not isinstance(
    refinement_run,
    MocReflectedDomainGlobalCoupledBoundaryConditionFeedbackShockCellChainRefinementRun,
  ):
    raise TypeError('refinement_run must be a typed P3 chain-refinement run')
  ####
  external_review = (
    review_reflected_domain_global_coupled_boundary_condition_feedback_shock_cell_external_validation(
      refinement_run,
      datasets,
      policy=policy,
    )
  )
  fit_run = refinement_run.first_cell_fit_run
  fit_measurement = fit_run.measurement
  refinement_verified = bool(
    refinement_run.resolved
    and refinement_run.local_consistency_verified
    and external_review.refinement_lineage_verified
    and external_review.fidelity_isolation_verified
  )
  cases = tuple(fit_run.cases)
  local_physical_closure_verified = bool(
    cases
    and all(
      case.source_closure.physical_closure_verified
      and case.fit is not None
      and case.fit.closure is case.source_closure
      for case in cases
    )
  )
  canonical_free_boundary_verified = bool(
    cases
    and all(
      case.source_closure.canonical_free_boundary_verified
      for case in cases
    )
  )
  canonical_euler_verified = bool(
    cases
    and all(case.source_closure.canonical_euler_verified for case in cases)
  )
  downstream_boundary_closure_verified = bool(
    cases
    and all(
      case.source_closure.downstream_boundary_closure_verified
      for case in cases
    )
  )
  first_cell_length_stability_verified = bool(
    fit_run.converged
    and fit_measurement.local_consistency_verified
    and fit_measurement.solver_owned_length_verified
    and fit_measurement.lengths_finite_verified
    and fit_measurement.length_resolution_sequence_verified
    and refinement_run.measurement is not None
    and refinement_run.measurement.converged
    and refinement_run.measurement.resolution_order_verified
  )
  external_validation_verified = external_review.external_validation_verified
  axial_length_feature_verified, uncertainty_verified, uncertainties = (
    _first_cell_external_evidence(external_review)
  )
  candidate_length = _candidate_first_cell_length(external_review)
  candidate_resolution_uncertainty = fit_measurement.length_uncertainty_m
  blockers: list[str] = []
  if not refinement_verified:
    blockers.append(
      'exact P3 refinement lineage and fidelity-isolation gates are not verified'
    )
  ####
  if not local_physical_closure_verified:
    blockers.append(
      'solver-owned local physical closure is not verified for every P3 case'
    )
  ####
  if not canonical_free_boundary_verified:
    blockers.append('canonical reflected free-boundary evidence is not bound')
  ####
  if not canonical_euler_verified:
    blockers.append('canonical Euler evidence is not bound')
  ####
  if not downstream_boundary_closure_verified:
    blockers.append('solver-owned downstream boundary closure is not verified')
  ####
  if not first_cell_length_stability_verified:
    blockers.append(
      'solver-owned first-cell length is not stable across the declared '
      'resolution ladder'
    )
  ####
  if not external_validation_verified:
    review_status = None if external_review.review is None else external_review.review.status.value
    if review_status in (None, 'blocked-missing-external-data'):
      blockers.append(
        'indexed calibration and validation observations are not supplied'
      )
    else:
      blockers.append(
        'indexed external comparison did not satisfy its declared review '
        f'policy: {review_status}'
      )
    ####
  ####
  if not axial_length_feature_verified:
    blockers.append(
      'every calibration and validation comparison must include cell-1 '
      'axial_length_m'
    )
  ####
  if not uncertainty_verified:
    blockers.append(
      'cell-1 axial_length_m must retain explicit external uncertainty in '
      'every comparison'
    )
  ####
  if not refinement_verified:
    status = MocPhysicalShockCellLengthAcceptanceStatus.BLOCKED_REFINEMENT
  elif not local_physical_closure_verified:
    status = MocPhysicalShockCellLengthAcceptanceStatus.BLOCKED_LOCAL_CLOSURE
  elif not (
    canonical_free_boundary_verified
    and canonical_euler_verified
    and downstream_boundary_closure_verified
  ):
    status = MocPhysicalShockCellLengthAcceptanceStatus.BLOCKED_CANONICAL_CLOSURE
  elif not first_cell_length_stability_verified:
    status = MocPhysicalShockCellLengthAcceptanceStatus.BLOCKED_FIRST_CELL_STABILITY
  elif not external_validation_verified:
    status = (
      MocPhysicalShockCellLengthAcceptanceStatus.BLOCKED_EXTERNAL_DATA
      if external_review.review is None
      or external_review.review.status.value == 'blocked-missing-external-data'
      else MocPhysicalShockCellLengthAcceptanceStatus.BLOCKED_EXTERNAL_COMPARISON
    )
  elif not axial_length_feature_verified:
    status = MocPhysicalShockCellLengthAcceptanceStatus.BLOCKED_REQUIRED_LENGTH_FEATURE
  elif not uncertainty_verified:
    status = MocPhysicalShockCellLengthAcceptanceStatus.BLOCKED_EXTERNAL_UNCERTAINTY
  else:
    status = MocPhysicalShockCellLengthAcceptanceStatus.ACCEPTED_PHYSICAL_FIRST_CELL_LENGTH
  ####
  accepted = (
    status
    is MocPhysicalShockCellLengthAcceptanceStatus.ACCEPTED_PHYSICAL_FIRST_CELL_LENGTH
  )
  return MocPhysicalShockCellLengthAcceptance(
    status=status,
    external_review=external_review,
    local_physical_closure_verified=local_physical_closure_verified,
    canonical_free_boundary_verified=canonical_free_boundary_verified,
    canonical_euler_verified=canonical_euler_verified,
    downstream_boundary_closure_verified=downstream_boundary_closure_verified,
    refinement_verified=refinement_verified,
    first_cell_length_stability_verified=first_cell_length_stability_verified,
    external_validation_verified=external_validation_verified,
    axial_length_feature_verified=axial_length_feature_verified,
    external_length_uncertainty_verified=uncertainty_verified,
    candidate_first_cell_length_m=candidate_length,
    candidate_resolution_uncertainty_m=candidate_resolution_uncertainty,
    external_first_cell_uncertainties_m=uncertainties,
    accepted_first_cell_length_m=candidate_length if accepted else None,
    physical_length_accepted=accepted,
    blockers=tuple(blockers),
    claim_status=(
      'physical-first-cell-length-accepted; chain-and-product-promotion-open'
      if accepted else 'not_accepted'
    ),
    message=(
      'solver-owned first-cell length passed canonical, refinement, and '
      'indexed external uncertainty gates; continued-chain and product '
      'promotion remain separate'
      if accepted else 'physical first-cell length remains blocked: '
      + '; '.join(blockers)
    ),
  )
####
