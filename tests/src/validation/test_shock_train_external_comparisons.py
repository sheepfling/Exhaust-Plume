from __future__ import annotations

from dataclasses import replace

from exhaust_plume import (
  AmbientInput,
  CaloricallyPerfectGas,
  NozzleExitInput,
  derive_ambient_state,
  derive_uniform_nozzle_exit,
)
from exhaust_plume.models.shock_cells import ShockCellSolveConfig, solve_shock_cells
from exhaust_plume.models.shock_train import (
  ShockTrainCalibration,
  ShockTrainTerminationPolicy,
  solve_shock_train,
)
from exhaust_plume.validation import (
  ShockTrainExternalComparisonStatus,
  ShockTrainExternalDataset,
  ShockTrainExternalFeature,
  ShockTrainExternalObservation,
  ShockTrainExternalPromotionPolicy,
  ShockTrainExternalPromotionReviewStatus,
  ShockTrainExternalSplitAuditStatus,
  ShockTrainExternalValidationRole,
  audit_shock_train_external_validation_splits,
  compare_shock_train_to_external,
  review_shock_train_external_promotion,
)


def _result():
  gas = CaloricallyPerfectGas.dry_air()
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=101325.0, temperature_K=300.0),
    gas,
  )
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=1.000001,
      total_pressure_Pa=2.27 * ambient.pressure_Pa,
      total_temperature_K=300.0,
      exit_radius_m=0.019,
    ),
    gas,
  )
  first_cell = solve_shock_cells(
    ShockCellSolveConfig(exit=exit_state, ambient=ambient, max_cells=1),
  )
  calibration = ShockTrainCalibration(
    calibration_id='external-comparison-fixture-v1',
    source_description='unit-test fixture; not an external calibration',
    applicable_mach_range=(1.0, 2.0),
    applicable_pressure_ratio_range=(1.0, 10.0),
    applicable_temperature_ratio_range=(0.1, 10.0),
    mixing_layer_growth_rate=0.01,
    pressure_amplitude_decay_coefficient=0.3,
    cell_spacing_coefficient=1.306,
    finite_shear_layer_spacing_correction=0.5,
    total_pressure_loss_coefficient=0.02,
    mean_pressure_relaxation_coefficient=0.2,
  )
  return solve_shock_train(
    first_cell,
    calibration,
    ShockTrainTerminationPolicy(max_cells=100, max_axial_distance_m=10.0),
  )
####


def _dataset(result, *, dataset_id: str, case_id: str, split):
  return ShockTrainExternalDataset(
    dataset_id=dataset_id,
    case_id=case_id,
    split=split,
    source='controlled unit-test fixture',
    provenance='generated from the retained result for contract testing only',
    observations=tuple(
      ShockTrainExternalObservation(
        cell_index=cell.metrics.cell_index,
        cell_length_m=cell.metrics.length_m,
      )
      for cell in result.cells
    ),
  )
####


def _policy() -> ShockTrainExternalPromotionPolicy:
  return ShockTrainExternalPromotionPolicy(
    required_features=(ShockTrainExternalFeature.CELL_LENGTH_M,),
    maximum_rmse_m=((ShockTrainExternalFeature.CELL_LENGTH_M, 1.0e-12),),
  )
####


def test_reduced_order_external_comparison_uses_exact_indexed_cell_lengths() -> None:
  result = _result()
  dataset = _dataset(
    result,
    dataset_id='dataset-validation',
    case_id='case-validation',
    split=ShockTrainExternalValidationRole.VALIDATION,
  )

  comparison = compare_shock_train_to_external(result, dataset)

  assert comparison.status is ShockTrainExternalComparisonStatus.FULL_DOMAIN_COMPUTED
  assert comparison.computed
  assert comparison.matched_cell_indices == tuple(
    cell.metrics.cell_index for cell in result.cells
  )
  assert comparison.feature_comparisons[0].rmse_m == 0.0
  assert comparison.claim_status == 'not_accepted'
####


def test_reduced_order_external_review_requires_disjoint_calibration_and_holdout() -> None:
  result = _result()
  datasets = (
    _dataset(
      result,
      dataset_id='dataset-calibration',
      case_id='case-calibration',
      split=ShockTrainExternalValidationRole.CALIBRATION,
    ),
    _dataset(
      result,
      dataset_id='dataset-validation',
      case_id='case-validation',
      split=ShockTrainExternalValidationRole.VALIDATION,
    ),
  )

  split = audit_shock_train_external_validation_splits(datasets)
  assert split.status is ShockTrainExternalSplitAuditStatus.VERIFIED
  assert split.verified

  review = review_shock_train_external_promotion(
    {
      'case-calibration': result,
      'case-validation': result,
    },
    datasets,
    _policy(),
  )

  assert review.status is ShockTrainExternalPromotionReviewStatus.EXTERNAL_EVIDENCE_VERIFIED
  assert review.external_validation_verified
  assert review.production_claim_allowed is False
  assert review.claim_status == 'not_accepted'
####


def test_reduced_order_external_review_blocks_without_real_indexed_data() -> None:
  review = review_shock_train_external_promotion({}, (), _policy())

  assert review.status is ShockTrainExternalPromotionReviewStatus.BLOCKED_MISSING_DATA
  assert not review.converged
  assert review.external_validation_verified is False
  assert review.production_claim_allowed is False
####


def test_reduced_order_external_review_blocks_a_safety_truncated_train() -> None:
  result = _result()
  # Keep the cells but remove the physical-termination proof; the external
  # review must not mistake a safety-bounded domain for a complete train.
  truncated = replace(
    result,
    termination=replace(result.termination, is_physical=False),
  )
  dataset = _dataset(
    result,
    dataset_id='dataset-validation',
    case_id='case-validation',
    split=ShockTrainExternalValidationRole.VALIDATION,
  )
  review = review_shock_train_external_promotion(
    {'case-validation': truncated, 'case-calibration': truncated},
    (
      _dataset(
        result,
        dataset_id='dataset-calibration',
        case_id='case-calibration',
        split=ShockTrainExternalValidationRole.CALIBRATION,
      ),
      dataset,
    ),
    _policy(),
  )

  assert review.status is ShockTrainExternalPromotionReviewStatus.BLOCKED_MODEL
####


def test_reduced_order_review_requires_feature_coverage_for_every_cell() -> None:
  result = _result()
  assert len(result.cells) >= 2
  calibration = _dataset(
    result,
    dataset_id='dataset-feature-coverage-calibration',
    case_id='case-feature-coverage-calibration',
    split=ShockTrainExternalValidationRole.CALIBRATION,
  )
  validation = _dataset(
    result,
    dataset_id='dataset-feature-coverage-validation',
    case_id='case-feature-coverage-validation',
    split=ShockTrainExternalValidationRole.VALIDATION,
  )
  last_observation = validation.observations[-1]
  validation = replace(
    validation,
    observations=(
      *validation.observations[:-1],
      replace(
        last_observation,
        cell_length_m=None,
        cell_start_x_m=0.0,
      ),
    ),
  )

  review = review_shock_train_external_promotion(
    {
      'case-feature-coverage-calibration': result,
      'case-feature-coverage-validation': result,
    },
    (calibration, validation),
    _policy(),
  )

  assert review.status is ShockTrainExternalPromotionReviewStatus.BLOCKED_COVERAGE
  assert review.failed_dataset_ids == ('dataset-feature-coverage-validation',)
  assert review.comparisons[1].status is ShockTrainExternalComparisonStatus.FULL_DOMAIN_COMPUTED
  assert review.comparisons[1].feature_comparisons[0].matched_cell_indices == tuple(
    cell.metrics.cell_index for cell in result.cells[:-1]
  )
####


def test_partial_index_policy_applies_only_to_calibration_cases() -> None:
  result = _result()
  assert len(result.cells) >= 2
  calibration = _dataset(
    result,
    dataset_id='dataset-partial-calibration',
    case_id='case-partial-calibration',
    split=ShockTrainExternalValidationRole.CALIBRATION,
  )
  validation = _dataset(
    result,
    dataset_id='dataset-partial-validation',
    case_id='case-partial-validation',
    split=ShockTrainExternalValidationRole.VALIDATION,
  )
  partial_calibration = replace(
    calibration,
    observations=calibration.observations[:-1],
  )
  partial_validation = replace(
    validation,
    observations=validation.observations[:-1],
  )
  policy = replace(
    _policy(),
    minimum_matched_cell_fraction=(len(result.cells) - 1) / len(result.cells),
    require_exact_cell_indices=False,
  )

  calibration_review = review_shock_train_external_promotion(
    {
      'case-partial-calibration': result,
      'case-partial-validation': result,
    },
    (partial_calibration, validation),
    policy,
  )
  validation_review = review_shock_train_external_promotion(
    {
      'case-partial-calibration': result,
      'case-partial-validation': result,
    },
    (calibration, partial_validation),
    policy,
  )

  assert calibration_review.status is ShockTrainExternalPromotionReviewStatus.EXTERNAL_EVIDENCE_VERIFIED
  assert calibration_review.comparisons[0].status is ShockTrainExternalComparisonStatus.PARTIAL_DIAGNOSTIC
  assert calibration_review.production_claim_allowed is False
  assert validation_review.status is ShockTrainExternalPromotionReviewStatus.BLOCKED_COVERAGE
  assert validation_review.failed_dataset_ids == ('dataset-partial-validation',)
####


def test_reduced_order_weighted_review_requires_positive_uncertainty_for_every_feature() -> None:
  result = _result()
  calibration = _dataset(
    result,
    dataset_id='dataset-weighted-calibration',
    case_id='case-weighted-calibration',
    split=ShockTrainExternalValidationRole.CALIBRATION,
  )
  validation = _dataset(
    result,
    dataset_id='dataset-weighted-validation',
    case_id='case-weighted-validation',
    split=ShockTrainExternalValidationRole.VALIDATION,
  )
  validation = replace(
    validation,
    observations=tuple(
      replace(observation, cell_length_uncertainty_m=0.0)
      for observation in validation.observations
    ),
  )
  datasets = (calibration, validation)

  review = review_shock_train_external_promotion(
    {
      'case-weighted-calibration': result,
      'case-weighted-validation': result,
    },
    datasets,
    replace(_policy(), maximum_uncertainty_weighted_rmse=1.0),
  )

  assert review.status is ShockTrainExternalPromotionReviewStatus.BLOCKED_RESIDUAL
  assert review.residual_failures == (
    ('dataset-weighted-calibration', ShockTrainExternalFeature.CELL_LENGTH_M),
    ('dataset-weighted-validation', ShockTrainExternalFeature.CELL_LENGTH_M),
  )
  assert all(
    item.uncertainty_weighted_rmse is None
    for comparison in review.comparisons
    for item in comparison.feature_comparisons
  )
####
