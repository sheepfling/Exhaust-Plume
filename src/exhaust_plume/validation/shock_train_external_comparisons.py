"""Non-promoting external comparisons for the reduced-order shock train.

Pressure extrema are useful context, but they are not an accepted mapping to
reduced-order cell boundaries.  This module therefore accepts only indexed
cell features supplied by an observation owner.  It audits a disjoint
calibration/validation split and compares those observations to a physically
terminated ``ShockTrainResult`` without fitting, interpolating, or promoting
the engineering closure.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import fsum, isfinite, sqrt
from typing import Any, Mapping, Sequence

from exhaust_plume.models.shock_train import (
  ShockTrainResult,
)

__all__ = (
  'SHOCK_TRAIN_EXTERNAL_COMPARISON_OPERATOR_ID',
  'SHOCK_TRAIN_EXTERNAL_PROMOTION_REVIEW_OPERATOR_ID',
  'ShockTrainExternalValidationRole',
  'ShockTrainExternalFeature',
  'ShockTrainExternalComparisonStatus',
  'ShockTrainExternalSplitAuditStatus',
  'ShockTrainExternalPromotionReviewStatus',
  'ShockTrainExternalObservation',
  'ShockTrainExternalDataset',
  'ShockTrainExternalPromotionPolicy',
  'ShockTrainExternalFeatureComparison',
  'ShockTrainExternalComparison',
  'ShockTrainExternalSplitAudit',
  'ShockTrainExternalPromotionReview',
  'audit_shock_train_external_validation_splits',
  'compare_shock_train_to_external',
  'review_shock_train_external_promotion',
)


SHOCK_TRAIN_EXTERNAL_COMPARISON_OPERATOR_ID = (
  'op.reduce.shock-train-external-comparison'
)
SHOCK_TRAIN_EXTERNAL_PROMOTION_REVIEW_OPERATOR_ID = (
  'op.reduce.shock-train-external-promotion-review'
)


class ShockTrainExternalValidationRole(str, Enum):
  """Role of one external reduced-order case."""

  CALIBRATION = 'calibration'
  VALIDATION = 'validation'
####


class ShockTrainExternalFeature(str, Enum):
  """Indexed features that may be supplied by an observation owner."""

  CELL_LENGTH_M = 'cell_length_m'
  CELL_START_X_M = 'cell_start_x_m'
  CELL_END_X_M = 'cell_end_x_m'
  EFFECTIVE_CORE_DIAMETER_M = 'effective_core_diameter_m'
####


class ShockTrainExternalComparisonStatus(str, Enum):
  """Outcome of one indexed external comparison."""

  FULL_DOMAIN_COMPUTED = 'full-domain-computed'
  PARTIAL_DIAGNOSTIC = 'partial-diagnostic'
  BLOCKED_MODEL = 'blocked-model-measurement'
  BLOCKED_COORDINATE_METADATA = 'blocked-coordinate-metadata'
  BLOCKED_NO_OVERLAP = 'blocked-no-overlap'
  BLOCKED_NO_COMMON_FEATURE = 'blocked-no-common-feature'
####


class ShockTrainExternalSplitAuditStatus(str, Enum):
  """Outcome of the indexed calibration/validation split audit."""

  VERIFIED = 'split-verified'
  INVALID_INPUT = 'invalid-input'
  MISSING_SPLIT = 'blocked-missing-split'
  DUPLICATE_DATASET = 'blocked-duplicate-dataset'
  CASE_OVERLAP = 'blocked-case-overlap'
####


class ShockTrainExternalPromotionReviewStatus(str, Enum):
  """Outcome of an explicit reduced-order external-evidence review."""

  EXTERNAL_EVIDENCE_VERIFIED = 'external-evidence-verified'
  INVALID_INPUT = 'invalid-input'
  BLOCKED_MISSING_DATA = 'blocked-missing-external-data'
  BLOCKED_SPLIT_AUDIT = 'blocked-external-split-audit'
  BLOCKED_MODEL = 'blocked-model-measurement'
  BLOCKED_COVERAGE = 'blocked-external-coverage'
  BLOCKED_REQUIRED_FEATURE = 'blocked-required-feature'
  BLOCKED_TOLERANCE = 'blocked-tolerance-configuration'
  BLOCKED_RESIDUAL = 'blocked-external-residual'
####


def _text(name: str, value: str) -> str:
  if not isinstance(value, str) or not value.strip():
    raise ValueError(f'{name} must be a non-empty string')
  ####
  return value.strip()
####


def _optional_float(
  name: str,
  value: float | None,
  *,
  nonnegative: bool = False,
) -> float | None:
  if value is None:
    return None
  ####
  resolved = float(value)
  if not isfinite(resolved) or (nonnegative and resolved < 0.0):
    qualifier = 'finite and nonnegative' if nonnegative else 'finite'
    raise ValueError(f'{name} must be {qualifier} when supplied')
  ####
  return resolved
####


_FEATURE_FIELDS = tuple(feature.value for feature in ShockTrainExternalFeature)
_UNCERTAINTY_FIELDS = (
  'cell_length_uncertainty_m',
  'cell_start_x_uncertainty_m',
  'cell_end_x_uncertainty_m',
  'effective_core_diameter_uncertainty_m',
)


@dataclass(frozen=True, slots=True)
class ShockTrainExternalObservation:
  """One owner-supplied indexed reduced-order cell observation."""

  cell_index: int
  cell_length_m: float | None = None
  cell_start_x_m: float | None = None
  cell_end_x_m: float | None = None
  effective_core_diameter_m: float | None = None
  cell_length_uncertainty_m: float | None = None
  cell_start_x_uncertainty_m: float | None = None
  cell_end_x_uncertainty_m: float | None = None
  effective_core_diameter_uncertainty_m: float | None = None

  def __post_init__(self) -> None:
    if isinstance(self.cell_index, bool) or not isinstance(self.cell_index, int):
      raise TypeError('cell_index must be an integer')
    ####
    if self.cell_index < 1:
      raise ValueError('cell_index must be positive')
    ####
    for name in _FEATURE_FIELDS:
      nonnegative = name != 'cell_start_x_m' and name != 'cell_end_x_m'
      object.__setattr__(
        self,
        name,
        _optional_float(
          name,
          getattr(self, name),
          nonnegative=nonnegative,
        ),
      )
    ####
    for name in _UNCERTAINTY_FIELDS:
      object.__setattr__(
        self,
        name,
        _optional_float(name, getattr(self, name), nonnegative=True),
      )
    ####
    for feature, uncertainty in zip(
      _FEATURE_FIELDS,
      _UNCERTAINTY_FIELDS,
      strict=True,
    ):
      if getattr(self, feature) is None and getattr(self, uncertainty) is not None:
        raise ValueError(f'{uncertainty} cannot be supplied without {feature}')
      ####
    ####
    if not any(getattr(self, name) is not None for name in _FEATURE_FIELDS):
      raise ValueError('at least one indexed shock-train feature is required')
    ####
  ####

  def value_for(self, feature: ShockTrainExternalFeature) -> float | None:
    if not isinstance(feature, ShockTrainExternalFeature):
      raise TypeError('feature must be a ShockTrainExternalFeature')
    ####
    return getattr(self, feature.value)
  ####

  def uncertainty_for(self, feature: ShockTrainExternalFeature) -> float | None:
    if not isinstance(feature, ShockTrainExternalFeature):
      raise TypeError('feature must be a ShockTrainExternalFeature')
    ####
    return getattr(self, f'{feature.value.removesuffix("_m")}_uncertainty_m')
  ####
####


@dataclass(frozen=True, slots=True)
class ShockTrainExternalDataset:
  """One indexed external case with a declared split role."""

  dataset_id: str
  case_id: str
  split: ShockTrainExternalValidationRole
  observations: tuple[ShockTrainExternalObservation, ...]
  source: str
  provenance: str
  coordinate_frame: str = 'axial-transverse-m'
  units: str = 'm'

  def __post_init__(self) -> None:
    for name in ('dataset_id', 'case_id', 'source', 'provenance'):
      object.__setattr__(self, name, _text(name, getattr(self, name)))
    ####
    object.__setattr__(self, 'coordinate_frame', _text('coordinate_frame', self.coordinate_frame))
    object.__setattr__(self, 'units', _text('units', self.units))
    if not isinstance(self.split, ShockTrainExternalValidationRole):
      raise TypeError('split must be a ShockTrainExternalValidationRole')
    ####
    observations = tuple(self.observations)
    if not observations:
      raise ValueError('observations must contain at least one indexed cell')
    ####
    if any(
      not isinstance(observation, ShockTrainExternalObservation)
      for observation in observations
    ):
      raise TypeError(
        'observations must contain ShockTrainExternalObservation values'
      )
    ####
    indices = tuple(observation.cell_index for observation in observations)
    if len(indices) != len(set(indices)):
      raise ValueError('observations must have unique cell indices')
    ####
    object.__setattr__(self, 'observations', observations)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'dataset_id': self.dataset_id,
      'case_id': self.case_id,
      'split': self.split.value,
      'source': self.source,
      'provenance': self.provenance,
      'coordinate_frame': self.coordinate_frame,
      'units': self.units,
      'cell_indices': [observation.cell_index for observation in self.observations],
      'observations': [
        {
          'cell_index': observation.cell_index,
          **{
            feature.value: observation.value_for(feature)
            for feature in ShockTrainExternalFeature
            if observation.value_for(feature) is not None
          },
          **{
            f'{feature.value.removesuffix("_m")}_uncertainty_m': (
              observation.uncertainty_for(feature)
            )
            for feature in ShockTrainExternalFeature
            if observation.uncertainty_for(feature) is not None
          },
        }
        for observation in self.observations
      ],
    }
  ####
####


@dataclass(frozen=True, slots=True)
class ShockTrainExternalPromotionPolicy:
  """Owner-declared residual rules; no tolerance is inferred."""

  required_features: tuple[ShockTrainExternalFeature, ...] = (
    ShockTrainExternalFeature.CELL_LENGTH_M,
  )
  maximum_rmse_m: tuple[tuple[ShockTrainExternalFeature, float], ...] = ()
  minimum_matched_cell_fraction: float = 1.0
  require_exact_cell_indices: bool = True
  maximum_uncertainty_weighted_rmse: float | None = None

  def __post_init__(self) -> None:
    features = tuple(self.required_features)
    if not features or any(
      not isinstance(feature, ShockTrainExternalFeature) for feature in features
    ):
      raise ValueError('required_features must contain at least one feature')
    ####
    if len(features) != len(set(features)):
      raise ValueError('required_features must not contain duplicates')
    ####
    object.__setattr__(self, 'required_features', features)
    tolerances = tuple(self.maximum_rmse_m)
    normalized: list[tuple[ShockTrainExternalFeature, float]] = []
    seen: set[ShockTrainExternalFeature] = set()
    for feature, tolerance in tolerances:
      if not isinstance(feature, ShockTrainExternalFeature):
        raise TypeError('maximum_rmse_m keys must be ShockTrainExternalFeature values')
      ####
      if feature in seen:
        raise ValueError('maximum_rmse_m must not contain duplicate features')
      ####
      value = float(tolerance)
      if not isfinite(value) or value < 0.0:
        raise ValueError('maximum_rmse_m values must be finite and nonnegative')
      ####
      seen.add(feature)
      normalized.append((feature, value))
    ####
    object.__setattr__(self, 'maximum_rmse_m', tuple(normalized))
    fraction = float(self.minimum_matched_cell_fraction)
    if not isfinite(fraction) or not 0.0 < fraction <= 1.0:
      raise ValueError('minimum_matched_cell_fraction must be in (0, 1]')
    ####
    object.__setattr__(self, 'minimum_matched_cell_fraction', fraction)
    if not isinstance(self.require_exact_cell_indices, bool):
      raise TypeError('require_exact_cell_indices must be a bool')
    ####
    if self.maximum_uncertainty_weighted_rmse is not None:
      weighted = float(self.maximum_uncertainty_weighted_rmse)
      if not isfinite(weighted) or weighted < 0.0:
        raise ValueError(
          'maximum_uncertainty_weighted_rmse must be finite and nonnegative'
        )
      ####
      object.__setattr__(self, 'maximum_uncertainty_weighted_rmse', weighted)
    ####
  ####

  def tolerance_for(self, feature: ShockTrainExternalFeature) -> float | None:
    if not isinstance(feature, ShockTrainExternalFeature):
      raise TypeError('feature must be a ShockTrainExternalFeature')
    ####
    return next(
      (tolerance for key, tolerance in self.maximum_rmse_m if key is feature),
      None,
    )
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'required_features': [feature.value for feature in self.required_features],
      'maximum_rmse_m': {
        feature.value: tolerance for feature, tolerance in self.maximum_rmse_m
      },
      'minimum_matched_cell_fraction': self.minimum_matched_cell_fraction,
      'require_exact_cell_indices': self.require_exact_cell_indices,
      'maximum_uncertainty_weighted_rmse': self.maximum_uncertainty_weighted_rmse,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class ShockTrainExternalFeatureComparison:
  """Residuals for one feature over exact overlapping cell indices."""

  feature: ShockTrainExternalFeature
  matched_cell_indices: tuple[int, ...]
  model_values_m: tuple[float, ...]
  observed_values_m: tuple[float, ...]
  observed_uncertainties_m: tuple[float | None, ...]
  residuals_m: tuple[float, ...]
  rmse_m: float
  uncertainty_weighted_rmse: float | None

  def as_report(self) -> dict[str, Any]:
    return {
      'feature': self.feature.value,
      'matched_cell_indices': list(self.matched_cell_indices),
      'model_values_m': list(self.model_values_m),
      'observed_values_m': list(self.observed_values_m),
      'observed_uncertainties_m': list(self.observed_uncertainties_m),
      'residuals_m': list(self.residuals_m),
      'rmse_m': self.rmse_m,
      'uncertainty_weighted_rmse': self.uncertainty_weighted_rmse,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class ShockTrainExternalComparison:
  """Non-accepting comparison between one train and one dataset."""

  status: ShockTrainExternalComparisonStatus
  operator_id: str
  dataset_id: str
  case_id: str
  split: ShockTrainExternalValidationRole
  model_cell_count: int
  observed_cell_count: int
  matched_cell_count: int
  model_cell_indices: tuple[int, ...]
  observed_cell_indices: tuple[int, ...]
  matched_cell_indices: tuple[int, ...]
  feature_comparisons: tuple[ShockTrainExternalFeatureComparison, ...]
  claim_status: str
  reason: str

  @property
  def computed(self) -> bool:
    return bool(self.feature_comparisons)
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'operator_id': self.operator_id,
      'dataset_id': self.dataset_id,
      'case_id': self.case_id,
      'split': self.split.value,
      'cell_coverage': {
        'model_cell_count': self.model_cell_count,
        'observed_cell_count': self.observed_cell_count,
        'matched_cell_count': self.matched_cell_count,
        'fraction_of_model_cells': (
          self.matched_cell_count / self.model_cell_count
          if self.model_cell_count else 0.0
        ),
        'model_cell_indices': list(self.model_cell_indices),
        'observed_cell_indices': list(self.observed_cell_indices),
        'matched_cell_indices': list(self.matched_cell_indices),
      },
      'features': [item.as_report() for item in self.feature_comparisons],
      'claim_status': self.claim_status,
      'reason': self.reason,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class ShockTrainExternalSplitAudit:
  """Audit proving that indexed roles are disjoint."""

  status: ShockTrainExternalSplitAuditStatus
  dataset_count: int
  calibration_case_ids: tuple[str, ...]
  validation_case_ids: tuple[str, ...]
  duplicate_dataset_ids: tuple[str, ...]
  overlapping_case_ids: tuple[str, ...]
  claim_status: str
  message: str

  @property
  def verified(self) -> bool:
    return self.status is ShockTrainExternalSplitAuditStatus.VERIFIED
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'dataset_count': self.dataset_count,
      'calibration_case_ids': list(self.calibration_case_ids),
      'validation_case_ids': list(self.validation_case_ids),
      'duplicate_dataset_ids': list(self.duplicate_dataset_ids),
      'overlapping_case_ids': list(self.overlapping_case_ids),
      'verified': self.verified,
      'claim_status': self.claim_status,
      'message': self.message,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class ShockTrainExternalPromotionReview:
  """Indexed evidence review that never authorizes reduced-order promotion."""

  status: ShockTrainExternalPromotionReviewStatus
  operator_id: str
  model_case_count: int
  dataset_count: int
  policy: ShockTrainExternalPromotionPolicy
  split_audit: ShockTrainExternalSplitAudit
  comparisons: tuple[ShockTrainExternalComparison, ...] = ()
  failed_dataset_ids: tuple[str, ...] = ()
  missing_features: tuple[ShockTrainExternalFeature, ...] = ()
  missing_tolerances: tuple[ShockTrainExternalFeature, ...] = ()
  residual_failures: tuple[tuple[str, ShockTrainExternalFeature], ...] = ()
  external_validation_verified: bool = False
  production_claim_allowed: bool = False
  claim_status: str = 'not_accepted'
  message: str = ''

  @property
  def converged(self) -> bool:
    return self.status is ShockTrainExternalPromotionReviewStatus.EXTERNAL_EVIDENCE_VERIFIED
  ####

  def as_report(self) -> dict[str, Any]:
    return {
      'status': self.status.value,
      'operator_id': self.operator_id,
      'model_case_count': self.model_case_count,
      'dataset_count': self.dataset_count,
      'policy': self.policy.as_report(),
      'split_audit': self.split_audit.as_report(),
      'comparisons': [comparison.as_report() for comparison in self.comparisons],
      'failed_dataset_ids': list(self.failed_dataset_ids),
      'missing_features': [feature.value for feature in self.missing_features],
      'missing_tolerances': [feature.value for feature in self.missing_tolerances],
      'residual_failures': [
        {'dataset_id': dataset_id, 'feature': feature.value}
        for dataset_id, feature in self.residual_failures
      ],
      'external_validation_verified': self.external_validation_verified,
      'production_claim_allowed': self.production_claim_allowed,
      'claim_status': self.claim_status,
      'message': self.message,
    }
  ####
####


def _split_result(
  status: ShockTrainExternalSplitAuditStatus,
  message: str,
  datasets: Sequence[ShockTrainExternalDataset] = (),
  *,
  duplicate_dataset_ids: Sequence[str] = (),
  overlapping_case_ids: Sequence[str] = (),
) -> ShockTrainExternalSplitAudit:
  items = tuple(datasets)
  return ShockTrainExternalSplitAudit(
    status=status,
    dataset_count=len(items),
    calibration_case_ids=tuple(
      dataset.case_id
      for dataset in items
      if dataset.split is ShockTrainExternalValidationRole.CALIBRATION
    ),
    validation_case_ids=tuple(
      dataset.case_id
      for dataset in items
      if dataset.split is ShockTrainExternalValidationRole.VALIDATION
    ),
    duplicate_dataset_ids=tuple(duplicate_dataset_ids),
    overlapping_case_ids=tuple(overlapping_case_ids),
    claim_status='not_accepted',
    message=message,
  )
####


def audit_shock_train_external_validation_splits(
  datasets: Sequence[ShockTrainExternalDataset],
) -> ShockTrainExternalSplitAudit:
  """Require at least one disjoint indexed calibration and validation case."""

  try:
    items = tuple(datasets)
  except TypeError:
    return _split_result(
      ShockTrainExternalSplitAuditStatus.INVALID_INPUT,
      'datasets must be an iterable of ShockTrainExternalDataset values',
    )
  ####
  if any(not isinstance(dataset, ShockTrainExternalDataset) for dataset in items):
    return _split_result(
      ShockTrainExternalSplitAuditStatus.INVALID_INPUT,
      'datasets must contain ShockTrainExternalDataset values',
    )
  ####
  dataset_ids = tuple(dataset.dataset_id for dataset in items)
  duplicate_dataset_ids = tuple(sorted({
    dataset_id for dataset_id in dataset_ids if dataset_ids.count(dataset_id) > 1
  }))
  if duplicate_dataset_ids:
    return _split_result(
      ShockTrainExternalSplitAuditStatus.DUPLICATE_DATASET,
      'dataset identities must be unique before the split can be audited',
      items,
      duplicate_dataset_ids=duplicate_dataset_ids,
    )
  ####
  calibration_ids = {
    dataset.case_id
    for dataset in items
    if dataset.split is ShockTrainExternalValidationRole.CALIBRATION
  }
  validation_ids = {
    dataset.case_id
    for dataset in items
    if dataset.split is ShockTrainExternalValidationRole.VALIDATION
  }
  if not calibration_ids or not validation_ids:
    return _split_result(
      ShockTrainExternalSplitAuditStatus.MISSING_SPLIT,
      'at least one calibration dataset and one validation dataset are required',
      items,
    )
  ####
  overlapping_case_ids = tuple(sorted(calibration_ids & validation_ids))
  if overlapping_case_ids:
    return _split_result(
      ShockTrainExternalSplitAuditStatus.CASE_OVERLAP,
      'case identities must not appear in both calibration and validation splits',
      items,
      overlapping_case_ids=overlapping_case_ids,
    )
  ####
  return _split_result(
    ShockTrainExternalSplitAuditStatus.VERIFIED,
    'indexed calibration and validation case identities are disjoint; '
    'calibration fitting and physical/product acceptance remain separate',
    items,
  )
####


def _model_feature_value(
  result: ShockTrainResult,
  feature: ShockTrainExternalFeature,
) -> dict[int, float]:
  values: dict[int, float] = {}
  for cell in result.cells:
    metrics = cell.metrics
    if feature is ShockTrainExternalFeature.CELL_LENGTH_M:
      value = metrics.length_m
    elif feature is ShockTrainExternalFeature.CELL_START_X_M:
      value = metrics.start_x_m
    elif feature is ShockTrainExternalFeature.CELL_END_X_M:
      value = metrics.end_x_m
    else:
      value = metrics.effective_core_diameter_m
    ####
    if isfinite(float(value)):
      values[metrics.cell_index] = float(value)
    ####
  ####
  return values
####


def _feature_comparison(
  result: ShockTrainResult,
  dataset: ShockTrainExternalDataset,
  feature: ShockTrainExternalFeature,
  matched_indices: Sequence[int],
) -> ShockTrainExternalFeatureComparison | None:
  model_values = _model_feature_value(result, feature)
  observations = {
    observation.cell_index: observation for observation in dataset.observations
  }
  pairs = tuple(
    (
      index,
      model_values[index],
      observed,
      observations[index].uncertainty_for(feature),
    )
    for index in matched_indices
    if index in model_values
    and (observed := observations[index].value_for(feature)) is not None
  )
  if not pairs:
    return None
  ####
  residuals = tuple(model - observed for _, model, observed, _ in pairs)
  uncertainties = tuple(item[3] for item in pairs)
  weighted = (
    tuple(
      residual / uncertainty
      for residual, uncertainty in zip(residuals, uncertainties, strict=True)
      if uncertainty is not None
    )
    if all(uncertainty is not None and uncertainty > 0.0 for uncertainty in uncertainties)
    else ()
  )
  return ShockTrainExternalFeatureComparison(
    feature=feature,
    matched_cell_indices=tuple(item[0] for item in pairs),
    model_values_m=tuple(item[1] for item in pairs),
    observed_values_m=tuple(item[2] for item in pairs),
    observed_uncertainties_m=uncertainties,
    residuals_m=residuals,
    rmse_m=sqrt(fsum(value * value for value in residuals) / len(residuals)),
    uncertainty_weighted_rmse=(
      sqrt(fsum(value * value for value in weighted) / len(weighted))
      if weighted else None
    ),
  )
####


def compare_shock_train_to_external(
  result: ShockTrainResult,
  dataset: ShockTrainExternalDataset,
) -> ShockTrainExternalComparison:
  """Compare exact indexed cell features without fitting or extrapolation."""

  if not isinstance(result, ShockTrainResult):
    raise TypeError('result must be a ShockTrainResult')
  ####
  if not isinstance(dataset, ShockTrainExternalDataset):
    raise TypeError('dataset must be a ShockTrainExternalDataset')
  ####
  model_indices = tuple(sorted(cell.metrics.cell_index for cell in result.cells))
  observed_indices = tuple(
    sorted(observation.cell_index for observation in dataset.observations)
  )
  matched_indices = tuple(sorted(set(model_indices) & set(observed_indices)))
  base = {
    'operator_id': SHOCK_TRAIN_EXTERNAL_COMPARISON_OPERATOR_ID,
    'dataset_id': dataset.dataset_id,
    'case_id': dataset.case_id,
    'split': dataset.split,
    'model_cell_count': len(model_indices),
    'observed_cell_count': len(observed_indices),
    'matched_cell_count': len(matched_indices),
    'model_cell_indices': model_indices,
    'observed_cell_indices': observed_indices,
    'matched_cell_indices': matched_indices,
    'feature_comparisons': (),
    'claim_status': 'not_accepted',
  }
  if not result.cells or not result.termination.is_physical:
    return ShockTrainExternalComparison(
      status=ShockTrainExternalComparisonStatus.BLOCKED_MODEL,
      reason=(
        'the reduced-order result must retain cells and physical termination; '
        'a safety-truncated train cannot be treated as a complete observed domain'
      ),
      **base,
    )
  ####
  if dataset.coordinate_frame != 'axial-transverse-m' or dataset.units != 'm':
    return ShockTrainExternalComparison(
      status=ShockTrainExternalComparisonStatus.BLOCKED_COORDINATE_METADATA,
      reason=(
        'the reduced-order adapter accepts only axial-transverse-m coordinates '
        'and metres; no normalization or coordinate conversion is performed'
      ),
      **base,
    )
  ####
  if not matched_indices:
    return ShockTrainExternalComparison(
      status=ShockTrainExternalComparisonStatus.BLOCKED_NO_OVERLAP,
      reason='external cell indices do not overlap the physical train domain',
      **base,
    )
  ####
  comparisons = tuple(
    comparison
    for feature in ShockTrainExternalFeature
    if (
      comparison := _feature_comparison(result, dataset, feature, matched_indices)
    ) is not None
  )
  if not comparisons:
    return ShockTrainExternalComparison(
      status=ShockTrainExternalComparisonStatus.BLOCKED_NO_COMMON_FEATURE,
      reason='no indexed feature was supplied by both model and observation',
      **base,
    )
  ####
  exact_domain = model_indices == observed_indices
  return ShockTrainExternalComparison(
    status=(
      ShockTrainExternalComparisonStatus.FULL_DOMAIN_COMPUTED
      if exact_domain
      else ShockTrainExternalComparisonStatus.PARTIAL_DIAGNOSTIC
    ),
    reason=(
      'exact indexed cell coverage was compared; residuals remain external '
      'evidence only and do not authorize reduced-order calibration or product promotion'
      if exact_domain
      else 'only overlapping indices were compared; no missing cell was inferred'
    ),
    **{**base, 'feature_comparisons': comparisons},
  )
####


def _review_base(
  status: ShockTrainExternalPromotionReviewStatus,
  message: str,
  *,
  policy: ShockTrainExternalPromotionPolicy,
  split_audit: ShockTrainExternalSplitAudit,
  model_case_count: int,
  dataset_count: int,
  comparisons: Sequence[ShockTrainExternalComparison] = (),
  failed_dataset_ids: Sequence[str] = (),
  missing_features: Sequence[ShockTrainExternalFeature] = (),
  missing_tolerances: Sequence[ShockTrainExternalFeature] = (),
  residual_failures: Sequence[tuple[str, ShockTrainExternalFeature]] = (),
  external_validation_verified: bool = False,
) -> ShockTrainExternalPromotionReview:
  return ShockTrainExternalPromotionReview(
    status=status,
    operator_id=SHOCK_TRAIN_EXTERNAL_PROMOTION_REVIEW_OPERATOR_ID,
    model_case_count=model_case_count,
    dataset_count=dataset_count,
    policy=policy,
    split_audit=split_audit,
    comparisons=tuple(comparisons),
    failed_dataset_ids=tuple(failed_dataset_ids),
    missing_features=tuple(missing_features),
    missing_tolerances=tuple(missing_tolerances),
    residual_failures=tuple(residual_failures),
    external_validation_verified=external_validation_verified,
    message=message,
  )
####


def review_shock_train_external_promotion(
  results_by_case: Mapping[str, ShockTrainResult],
  datasets: Sequence[ShockTrainExternalDataset],
  policy: ShockTrainExternalPromotionPolicy | None = None,
) -> ShockTrainExternalPromotionReview:
  """Review indexed calibration/validation evidence for one train family.

  A passing review proves only that owner-supplied calibration and holdout
  observations satisfy the declared comparison policy.  It does not fit the
  closure coefficients, establish physical shock-cell identity from pressure
  extrema, or allow a reduced-order production claim.
  """

  if policy is None:
    policy = ShockTrainExternalPromotionPolicy()
  ####
  if not isinstance(policy, ShockTrainExternalPromotionPolicy):
    raise TypeError('policy must be a ShockTrainExternalPromotionPolicy or None')
  ####
  if not isinstance(results_by_case, Mapping):
    raise TypeError('results_by_case must be a mapping of case IDs to results')
  ####
  try:
    items = tuple(datasets)
  except TypeError:
    items = ()
    input_valid = False
  else:
    input_valid = all(
      isinstance(dataset, ShockTrainExternalDataset) for dataset in items
    )
  ####
  split_audit = audit_shock_train_external_validation_splits(items)
  if not input_valid:
    return _review_base(
      ShockTrainExternalPromotionReviewStatus.INVALID_INPUT,
      'datasets must contain ShockTrainExternalDataset values',
      policy=policy,
      split_audit=split_audit,
      model_case_count=len(results_by_case),
      dataset_count=len(items),
    )
  ####
  if not items:
    return _review_base(
      ShockTrainExternalPromotionReviewStatus.BLOCKED_MISSING_DATA,
      'no indexed reduced-order observations were supplied',
      policy=policy,
      split_audit=split_audit,
      model_case_count=len(results_by_case),
      dataset_count=0,
    )
  ####
  if not split_audit.verified:
    return _review_base(
      ShockTrainExternalPromotionReviewStatus.BLOCKED_SPLIT_AUDIT,
      'both disjoint calibration and validation datasets are required',
      policy=policy,
      split_audit=split_audit,
      model_case_count=len(results_by_case),
      dataset_count=len(items),
    )
  ####
  missing_model_cases = tuple(
    dataset.dataset_id
    for dataset in items
    if dataset.case_id not in results_by_case
    or not isinstance(results_by_case[dataset.case_id], ShockTrainResult)
  )
  if missing_model_cases:
    return _review_base(
      ShockTrainExternalPromotionReviewStatus.BLOCKED_MODEL,
      'every external case must have a typed reduced-order result',
      policy=policy,
      split_audit=split_audit,
      model_case_count=len(results_by_case),
      dataset_count=len(items),
      failed_dataset_ids=missing_model_cases,
    )
  ####
  comparisons = tuple(
    compare_shock_train_to_external(results_by_case[dataset.case_id], dataset)
    for dataset in items
  )
  failed_model = tuple(
    comparison.dataset_id
    for comparison in comparisons
    if comparison.status is ShockTrainExternalComparisonStatus.BLOCKED_MODEL
  )
  if failed_model:
    return _review_base(
      ShockTrainExternalPromotionReviewStatus.BLOCKED_MODEL,
      'every calibration and validation case must retain a physically terminated '
      'reduced-order train result',
      policy=policy,
      split_audit=split_audit,
      model_case_count=len(results_by_case),
      dataset_count=len(items),
      comparisons=comparisons,
      failed_dataset_ids=failed_model,
    )
  ####
  coverage_failures: list[str] = []
  for comparison in comparisons:
    coverage_fraction = (
      comparison.matched_cell_count / comparison.model_cell_count
      if comparison.model_cell_count else 0.0
    )
    exact_coverage_required = (
      policy.require_exact_cell_indices
      or comparison.split is ShockTrainExternalValidationRole.VALIDATION
    )
    coverage_is_acceptable = (
      comparison.status is ShockTrainExternalComparisonStatus.FULL_DOMAIN_COMPUTED
      or (
        not exact_coverage_required
        and comparison.status is ShockTrainExternalComparisonStatus.PARTIAL_DIAGNOSTIC
        and coverage_fraction >= policy.minimum_matched_cell_fraction
      )
    )
    if not coverage_is_acceptable:
      coverage_failures.append(comparison.dataset_id)
    ####
    by_feature = {
      item.feature: item for item in comparison.feature_comparisons
    }
    for feature in policy.required_features:
      feature_comparison = by_feature.get(feature)
      if feature_comparison is None:
        continue
      ####
      feature_fraction = (
        len(feature_comparison.matched_cell_indices)
        / comparison.model_cell_count
        if comparison.model_cell_count else 0.0
      )
      exact_feature_coverage = (
        feature_comparison.matched_cell_indices
        == comparison.model_cell_indices
      )
      if (
        (exact_coverage_required and not exact_feature_coverage)
        or feature_fraction < policy.minimum_matched_cell_fraction
      ):
        coverage_failures.append(comparison.dataset_id)
      ####
    ####
  ####
  failed_coverage = tuple(dict.fromkeys(coverage_failures))
  if failed_coverage:
    return _review_base(
      ShockTrainExternalPromotionReviewStatus.BLOCKED_COVERAGE,
      'cell-index and required-feature coverage do not satisfy the declared policy; '
      'validation cases always require the complete indexed model domain',
      policy=policy,
      split_audit=split_audit,
      model_case_count=len(results_by_case),
      dataset_count=len(items),
      comparisons=comparisons,
      failed_dataset_ids=failed_coverage,
    )
  ####
  missing_tolerances = tuple(
    feature
    for feature in policy.required_features
    if policy.tolerance_for(feature) is None
  )
  if missing_tolerances:
    return _review_base(
      ShockTrainExternalPromotionReviewStatus.BLOCKED_TOLERANCE,
      'the review owner must declare an RMSE tolerance for every required feature',
      policy=policy,
      split_audit=split_audit,
      model_case_count=len(results_by_case),
      dataset_count=len(items),
      comparisons=comparisons,
      missing_tolerances=missing_tolerances,
    )
  ####
  missing_features = tuple(
    feature
    for feature in policy.required_features
    if any(
      not any(item.feature is feature for item in comparison.feature_comparisons)
      for comparison in comparisons
    )
  )
  if missing_features:
    return _review_base(
      ShockTrainExternalPromotionReviewStatus.BLOCKED_REQUIRED_FEATURE,
      'every required feature must be present in every exact indexed comparison',
      policy=policy,
      split_audit=split_audit,
      model_case_count=len(results_by_case),
      dataset_count=len(items),
      comparisons=comparisons,
      missing_features=missing_features,
    )
  ####
  residual_failures: list[tuple[str, ShockTrainExternalFeature]] = []
  for comparison in comparisons:
    by_feature = {item.feature: item for item in comparison.feature_comparisons}
    for feature in policy.required_features:
      item = by_feature[feature]
      tolerance = policy.tolerance_for(feature)
      assert tolerance is not None
      if item.rmse_m > tolerance:
        residual_failures.append((comparison.dataset_id, feature))
      ####
      weighted_tolerance = policy.maximum_uncertainty_weighted_rmse
      if weighted_tolerance is not None:
        weighted_rmse = item.uncertainty_weighted_rmse
        if weighted_rmse is None or weighted_rmse > weighted_tolerance:
          residual_failures.append((comparison.dataset_id, feature))
        ####
      ####
    ####
  ####
  if residual_failures:
    return _review_base(
      ShockTrainExternalPromotionReviewStatus.BLOCKED_RESIDUAL,
      'one or more indexed cell-feature residuals exceed the explicit policy '
      'or lack complete positive uncertainty for the requested weighted check; '
      'no closure calibration or correction was applied',
      policy=policy,
      split_audit=split_audit,
      model_case_count=len(results_by_case),
      dataset_count=len(items),
      comparisons=comparisons,
      residual_failures=residual_failures,
    )
  ####
  return _review_base(
    ShockTrainExternalPromotionReviewStatus.EXTERNAL_EVIDENCE_VERIFIED,
    'indexed calibration and holdout comparisons satisfy the declared policy; '
    'closure fitting, physical cell identity, and product promotion remain separate gates',
    policy=policy,
    split_audit=split_audit,
    model_case_count=len(results_by_case),
    dataset_count=len(items),
    comparisons=comparisons,
    external_validation_verified=True,
  )
####
