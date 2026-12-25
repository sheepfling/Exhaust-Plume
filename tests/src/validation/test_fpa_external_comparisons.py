from __future__ import annotations

from dataclasses import replace

import pytest

import exhaust_plume.validation.fpa_external_comparisons as fpa_external_module
import exhaust_plume.validation.fpa_visualization as fpa_visualization_module

from exhaust_plume import Pose, SPECTRAL_RAY_TRANSFER_V1, SpectralRayTransferRequest
from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.geometry import SectionedTubeSupport
from exhaust_plume.providers import CurvedGrayRayTransferProvider, GrayRayTransferDefinition
from exhaust_plume.validation import (
  FpaCameraOptics,
  FpaExternalComparisonStatus,
  FpaExternalDataset,
  FpaExternalEvidenceAttestation,
  FpaExternalEvidenceOrigin,
  FpaExternalMeasurementSpace,
  FpaExternalModelCase,
  FpaExternalPromotionPolicy,
  FpaExternalPromotionReviewStatus,
  FpaExternalSplitAuditStatus,
  FpaExternalValidationRole,
  FpaPixelGeometry,
  FpaSourceReference,
  FpaSourceAdmissionRule,
  FpaSourceAdmissionStatus,
  DetectorResponse,
  FpaDigitizationPolicy,
  digitize_expected_electrons,
  integrate_spectral_ray_result_to_fpa,
  audit_fpa_external_validation_splits,
  compare_fpa_to_external,
  review_fpa_external_promotion,
  verify_fpa_external_evidence_attestation,
)


def _model(*, with_digitized: bool = True) -> FpaExternalModelCase:
  camera = FpaCameraOptics(
    camera_id='camera-external-test',
    focal_length_m=0.05,
    pixel_pitch_m=(5.0e-6, 6.0e-6),
    principal_point_px=(0.5, 0.5),
    aperture_area_m2=1.0e-4,
  )
  geometry = FpaPixelGeometry(
    width_px=2,
    height_px=2,
    ray_pixel_indices_row_col=((0, 0), (0, 1), (1, 0), (1, 1)),
    ray_collection_weights_m2_sr=(1.0e-6, 2.0e-6, 3.0e-6, 4.0e-6),
    camera_optics=camera,
  )
  detector = DetectorResponse(
    wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
    quantum_efficiency=(0.5, 0.6, 0.7),
    optical_throughput=(0.8, 0.9, 1.0),
    response_id='detector-external-test',
  )
  session = CurvedGrayRayTransferProvider().create_session(
    definition=GrayRayTransferDefinition(
      frame_id='sensor-external-test',
      support=SectionedTubeSupport(
        frame_id='sensor-external-test',
        centers_m=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0)),
        radii_m=(0.3, 0.3, 0.3),
      ),
      wavelengths_m=detector.wavelengths_m,
      source_function_w_sr_m=(2.0, 3.0, 4.0),
      absorption_coefficient_per_m=(0.5, 1.0, 1.5),
      allow_curved_support=True,
    )
  )
  snapshot = session.create_snapshot(
    time_s=0.0,
    source_pose=Pose(
      frame_id='world',
      translation_m=(0.0, 0.0, 0.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
    dynamic_state={},
    ambient_state={},
  )
  request = SpectralRayTransferRequest(
    ray_frame_id='sensor-external-test',
    ray_origins_m=((-1.0, 0.0, 0.0),) * 4,
    ray_directions=((1.0, 0.0, 0.0),) * 4,
    ray_t_min_m=(0.0,) * 4,
    ray_t_max_m=(5.0,) * 4,
    wavelengths_m=detector.wavelengths_m,
  )
  ray_result = snapshot.evaluate(SPECTRAL_RAY_TRANSFER_V1, request)
  geometry = replace(geometry, ray_request_digest_sha256=canonical_digest(request))
  source = FpaSourceReference.from_ray_result(ray_result, request=request)
  image = integrate_spectral_ray_result_to_fpa(
    request,
    ray_result,
    geometry=geometry,
    detector=detector,
    exposure_s=2.0,
  )
  assert image.source_binding == source.ray_source_binding
  digitized = None
  if with_digitized:
    digitized = digitize_expected_electrons(
      image,
      policy=FpaDigitizationPolicy(
        electrons_per_count=1.0e10,
        bit_depth=12,
        policy_id='adc-external-test',
      ),
    )
  ####
  return FpaExternalModelCase(
    image=image,
    source=source,
    digitized=digitized,
  )
####


def _dataset(
  model: FpaExternalModelCase,
  *,
  dataset_id: str,
  case_id: str,
  split: FpaExternalValidationRole,
  measurement_space: FpaExternalMeasurementSpace = (
    FpaExternalMeasurementSpace.EXPECTED_ELECTRONS
  ),
  evidence_origin: FpaExternalEvidenceOrigin = (
    FpaExternalEvidenceOrigin.SYNTHETIC_FIXTURE
  ),
) -> FpaExternalDataset:
  assert model.image.camera_mapping_model_id is not None
  if measurement_space is FpaExternalMeasurementSpace.EXPECTED_ELECTRONS:
    values = model.image.expected_electrons
    units = 'electrons'
  else:
    assert model.digitized is not None
    values = model.digitized.counts
    units = 'count'
  ####
  return FpaExternalDataset(
    dataset_id=dataset_id,
    case_id=case_id,
    split=split,
    measurement_space=measurement_space,
    width_px=model.image.width_px,
    height_px=model.image.height_px,
    values=values,
    uncertainty=((1.0, 1.0), (1.0, 1.0)),
    units=units,
    pixel_grid_id=model.image.camera_mapping_model_id,
    source_snapshot_id=model.source.snapshot_id,
    source_frame_id=model.source.frame_id,
    source_content_sha256=model.source.content_sha256,
    measurement_operator_sha256=model.image.measurement_operator_sha256,
    digitization_policy_sha256=(
      model.digitized.digitization_policy_sha256
      if measurement_space is FpaExternalMeasurementSpace.DIGITIZED_COUNTS
      and model.digitized is not None
      else None
    ),
    source='controlled fixture; not external validation data',
    provenance='contract-only deterministic fixture',
    evidence_origin=evidence_origin,
    evidence_record_id=(
      f'record-{dataset_id}'
      if evidence_origin is FpaExternalEvidenceOrigin.MEASURED_EXTERNAL
      else None
    ),
    evidence_package_sha256=(
      'b' * 64
      if evidence_origin is FpaExternalEvidenceOrigin.MEASURED_EXTERNAL
      else None
    ),
  )
####


def test_fpa_external_comparison_is_exact_and_non_promoting() -> None:
  model = _model()
  dataset = _dataset(
    model,
    dataset_id='fpa-dataset-validation',
    case_id='fpa-case-validation',
    split=FpaExternalValidationRole.VALIDATION,
  )

  comparison = compare_fpa_to_external(model, dataset)

  assert comparison.status is FpaExternalComparisonStatus.FULL_DOMAIN_COMPUTED
  assert comparison.computed
  assert comparison.pixel_comparison is not None
  assert comparison.pixel_comparison.rmse == pytest.approx(0.0)
  assert comparison.pixel_comparison.uncertainty_weighted_rmse == pytest.approx(0.0)
  assert comparison.claim_status == 'not_accepted'
  assert comparison.as_report()['observed_shape'] == {
    'height_px': 2,
    'width_px': 2,
  }
####


def test_fpa_external_comparison_supports_digitized_counts_as_declared_space() -> None:
  model = _model()
  dataset = _dataset(
    model,
    dataset_id='fpa-counts-validation',
    case_id='fpa-counts-case',
    split=FpaExternalValidationRole.VALIDATION,
    measurement_space=FpaExternalMeasurementSpace.DIGITIZED_COUNTS,
  )

  comparison = compare_fpa_to_external(model, dataset)

  assert comparison.status is FpaExternalComparisonStatus.FULL_DOMAIN_COMPUTED
  assert comparison.pixel_comparison is not None
  assert comparison.pixel_comparison.measurement_space is FpaExternalMeasurementSpace.DIGITIZED_COUNTS
  assert comparison.pixel_comparison.rmse == pytest.approx(0.0)
####


def test_fpa_external_comparison_blocks_missing_lineage_and_grid_identity() -> None:
  model = _model()
  dataset = _dataset(
    model,
    dataset_id='fpa-lineage-validation',
    case_id='fpa-lineage-case',
    split=FpaExternalValidationRole.VALIDATION,
  )

  wrong_digest = replace(dataset, source_content_sha256='b' * 64)
  assert compare_fpa_to_external(model, wrong_digest).status is FpaExternalComparisonStatus.BLOCKED_SOURCE_LINEAGE

  wrong_grid = replace(dataset, pixel_grid_id='different-camera-grid')
  assert compare_fpa_to_external(model, wrong_grid).status is FpaExternalComparisonStatus.BLOCKED_PIXEL_GRID
####


def test_fpa_external_comparison_requires_exact_measurement_operator_identity() -> None:
  model = _model()
  electron_dataset = _dataset(
    model,
    dataset_id='fpa-operator-validation',
    case_id='fpa-operator-case',
    split=FpaExternalValidationRole.VALIDATION,
  )
  changed_camera_or_detector = replace(
    electron_dataset,
    measurement_operator_sha256='0' * 64,
  )
  comparison = compare_fpa_to_external(model, changed_camera_or_detector)
  assert comparison.status is FpaExternalComparisonStatus.BLOCKED_OPERATOR_IDENTITY
  assert not comparison.computed
  assert comparison.as_report()['model_measurement_operator_sha256'] == (
    model.image.measurement_operator_sha256
  )

  count_dataset = _dataset(
    model,
    dataset_id='fpa-count-operator-validation',
    case_id='fpa-count-operator-case',
    split=FpaExternalValidationRole.VALIDATION,
    measurement_space=FpaExternalMeasurementSpace.DIGITIZED_COUNTS,
  )
  changed_adc = replace(count_dataset, digitization_policy_sha256='0' * 64)
  assert compare_fpa_to_external(model, changed_adc).status is (
    FpaExternalComparisonStatus.BLOCKED_OPERATOR_IDENTITY
  )
####


@pytest.mark.parametrize('field_name', ('values', 'uncertainty'))
def test_fpa_external_dataset_rejects_boolean_numeric_pixels(field_name: str) -> None:
  model = _model()
  dataset = _dataset(
    model,
    dataset_id=f'fpa-boolean-{field_name}',
    case_id=f'fpa-boolean-case-{field_name}',
    split=FpaExternalValidationRole.VALIDATION,
  )

  with pytest.raises(ValueError, match='not booleans'):
    replace(dataset, **{field_name: ((True, 1.0), (1.0, 1.0))})
  ####
####


@pytest.mark.parametrize(
  ('field_name', 'value'),
  (
    ('maximum_rmse', True),
    ('maximum_uncertainty_weighted_rmse', False),
    ('minimum_valid_pixel_fraction', True),
  ),
)
def test_fpa_external_promotion_policy_rejects_boolean_thresholds(
    field_name: str,
    value: bool,
) -> None:
  with pytest.raises(ValueError, match='numeric, not boolean'):
    FpaExternalPromotionPolicy(**{field_name: value})
  ####
####


def test_fpa_external_case_rejects_outside_applicability_source() -> None:
  model = _model()
  outside_source = model.source.model_copy(
    update={
      'source_status': 'outside',
      'source_applicability': {'status': 'outside', 'supported': False},
    }
  )

  with pytest.raises(ValueError, match='ineligible|applicability'):
    FpaExternalModelCase(
      image=model.image,
      source=outside_source,
      digitized=model.digitized,
    )
  ####
####


def test_fpa_external_case_requires_exact_image_source_binding() -> None:
  model = _model()

  with pytest.raises(ValueError, match='bound to its exact ray source'):
    FpaExternalModelCase(
      image=replace(model.image, source_binding=None),
      source=model.source,
      digitized=model.digitized,
    )
  ####

  wrong_source = model.source.model_copy(update={'snapshot_id': 'other-snapshot'})
  with pytest.raises(ValueError, match='binding must match'):
    FpaExternalModelCase(
      image=model.image,
      source=wrong_source,
      digitized=model.digitized,
    )
  ####
####


def test_fpa_external_review_does_not_promote_synthetic_fixtures() -> None:
  model = _model()
  datasets = (
    _dataset(
      model,
      dataset_id='fpa-dataset-calibration',
      case_id='fpa-case-calibration',
      split=FpaExternalValidationRole.CALIBRATION,
    ),
    _dataset(
      model,
      dataset_id='fpa-dataset-validation',
      case_id='fpa-case-validation',
      split=FpaExternalValidationRole.VALIDATION,
    ),
  )

  split = audit_fpa_external_validation_splits(datasets)
  assert split.status is FpaExternalSplitAuditStatus.VERIFIED

  review = review_fpa_external_promotion(
    {
      'fpa-case-calibration': model,
      'fpa-case-validation': model,
    },
    datasets,
    FpaExternalPromotionPolicy(maximum_rmse=1.0e-12),
  )

  assert review.status is FpaExternalPromotionReviewStatus.BLOCKED_EVIDENCE_ORIGIN
  assert not review.external_validation_verified
  assert review.production_claim_allowed is False
  assert review.claim_status == 'not_accepted'
  assert len(review.source_admission_decisions) == 2
  assert (
    review.source_admission_decisions[0][1].status
    is FpaSourceAdmissionStatus.BLOCKED_NO_QUALIFIED_RULE
  )
####


def test_fpa_external_review_requires_attestation_for_measured_data() -> None:
  model = _model()
  datasets = (
    _dataset(
      model,
      dataset_id='fpa-measured-calibration',
      case_id='fpa-measured-case-calibration',
      split=FpaExternalValidationRole.CALIBRATION,
      evidence_origin=FpaExternalEvidenceOrigin.MEASURED_EXTERNAL,
    ),
    _dataset(
      model,
      dataset_id='fpa-measured-validation',
      case_id='fpa-measured-case-validation',
      split=FpaExternalValidationRole.VALIDATION,
      evidence_origin=FpaExternalEvidenceOrigin.MEASURED_EXTERNAL,
    ),
  )

  review = review_fpa_external_promotion(
    {dataset.case_id: model for dataset in datasets},
    datasets,
    FpaExternalPromotionPolicy(maximum_rmse=1.0e-12),
  )

  assert review.status is FpaExternalPromotionReviewStatus.BLOCKED_EVIDENCE_ATTESTATION
  assert review.failed_dataset_ids == tuple(dataset.dataset_id for dataset in datasets)
  assert not review.external_validation_verified
  assert review.production_claim_allowed is False
  assert len(review.source_admission_decisions) == 2
  assert all(
    decision.status is FpaSourceAdmissionStatus.BLOCKED_NO_QUALIFIED_RULE
    for _, decision in review.source_admission_decisions
  )
####


def test_fpa_external_review_retains_source_admission_on_operator_failure() -> None:
  model = _model()
  datasets = tuple(
    replace(
      _dataset(
        model,
        dataset_id=f'fpa-operator-{split.value}',
        case_id=f'fpa-operator-case-{split.value}',
        split=split,
      ),
      measurement_operator_sha256='0' * 64,
    )
    for split in (
      FpaExternalValidationRole.CALIBRATION,
      FpaExternalValidationRole.VALIDATION,
    )
  )
  review = review_fpa_external_promotion(
    {dataset.case_id: model for dataset in datasets},
    datasets,
    FpaExternalPromotionPolicy(maximum_rmse=1.0),
  )

  assert review.status is FpaExternalPromotionReviewStatus.BLOCKED_OPERATOR_IDENTITY
  assert not review.external_validation_verified
  assert len(review.source_admission_decisions) == 2
  assert len(review.as_report()['source_admission_decisions']) == 2
####


def test_fpa_external_review_requires_admitted_source_after_attestation(
  monkeypatch,
) -> None:
  model = _model()
  datasets = (
    _dataset(
      model,
      dataset_id='fpa-attested-calibration',
      case_id='fpa-attested-case-calibration',
      split=FpaExternalValidationRole.CALIBRATION,
      evidence_origin=FpaExternalEvidenceOrigin.MEASURED_EXTERNAL,
    ),
    _dataset(
      model,
      dataset_id='fpa-attested-validation',
      case_id='fpa-attested-case-validation',
      split=FpaExternalValidationRole.VALIDATION,
      evidence_origin=FpaExternalEvidenceOrigin.MEASURED_EXTERNAL,
    ),
  )
  monkeypatch.setattr(
    fpa_external_module,
    'FPA_EXTERNAL_EVIDENCE_ATTESTATIONS',
    tuple(
      FpaExternalEvidenceAttestation(
        dataset_id=dataset.dataset_id,
        case_id=dataset.case_id,
        evidence_record_id=dataset.evidence_record_id,
        evidence_package_sha256=dataset.evidence_package_sha256,
        dataset_content_sha256=dataset.evidence_content_sha256,
      )
      for dataset in datasets
    ),
  )
  assert all(verify_fpa_external_evidence_attestation(dataset) for dataset in datasets)
  changed_dataset = replace(datasets[0], values=((9.0, 9.0), (9.0, 9.0)))
  assert not verify_fpa_external_evidence_attestation(changed_dataset)

  review = review_fpa_external_promotion(
    {dataset.case_id: model for dataset in datasets},
    datasets,
    FpaExternalPromotionPolicy(maximum_rmse=1.0e-12),
  )

  assert review.status is FpaExternalPromotionReviewStatus.BLOCKED_SOURCE_ADMISSION
  assert review.failed_dataset_ids == tuple(dataset.dataset_id for dataset in datasets)
  assert not review.external_validation_verified
  assert review.production_claim_allowed is False
  assert len(review.source_admission_decisions) == 2
####


def test_fpa_external_review_blocks_without_owner_supplied_data() -> None:
  review = review_fpa_external_promotion(
    {},
    (),
    FpaExternalPromotionPolicy(maximum_rmse=1.0e-12),
  )

  assert review.status is FpaExternalPromotionReviewStatus.BLOCKED_MISSING_DATA
  assert not review.converged
  assert review.external_validation_verified is False
  assert review.production_claim_allowed is False
  assert review.message == 'no owner-supplied FPA detector observations were supplied'
  assert review.as_report()['message'] == review.message
####


def test_fpa_external_review_requires_an_explicit_rmse_tolerance() -> None:
  model = _model()
  datasets = tuple(
    _dataset(
      model,
      dataset_id=f'fpa-no-rmse-{split.value}',
      case_id=f'fpa-no-rmse-case-{split.value}',
      split=split,
    )
    for split in (
      FpaExternalValidationRole.CALIBRATION,
      FpaExternalValidationRole.VALIDATION,
    )
  )
  models_by_case = {
    dataset.case_id: model for dataset in datasets
  }

  review = review_fpa_external_promotion(
    models_by_case,
    datasets,
    FpaExternalPromotionPolicy(),
  )

  assert review.status is FpaExternalPromotionReviewStatus.BLOCKED_TOLERANCE
  assert review.message == (
    'the review owner must declare a maximum RMSE for the required measurement space'
  )
  assert not review.external_validation_verified
  assert review.production_claim_allowed is False
####


def test_verified_external_evidence_never_enables_production_claim(monkeypatch) -> None:
  model = _model()
  datasets = tuple(
    _dataset(
      model,
      dataset_id=f'fpa-test-attested-{split.value}',
      case_id=f'fpa-test-attested-case-{split.value}',
      split=split,
      evidence_origin=FpaExternalEvidenceOrigin.MEASURED_EXTERNAL,
    )
    for split in (
      FpaExternalValidationRole.CALIBRATION,
      FpaExternalValidationRole.VALIDATION,
    )
  )
  source = model.source
  domain = source.source_applicability.get('domain', {})
  rule = FpaSourceAdmissionRule(
    rule_id='test-only-source-admission',
    capability_id=source.capability_id,
    provider_id=source.provider_id,
    source_fidelity_sha256=canonical_digest(dict(source.source_fidelity)),
    applicability_domain_sha256=canonical_digest(dict(domain)),
    evidence_id='test-only-admission-evidence',
    evidence_sha256='f' * 64,
  )
  monkeypatch.setattr(
    fpa_visualization_module,
    'FPA_SOURCE_ADMISSION_RULES',
    (rule,),
  )
  monkeypatch.setattr(
    fpa_external_module,
    'FPA_EXTERNAL_EVIDENCE_ATTESTATIONS',
    tuple(
      FpaExternalEvidenceAttestation(
        dataset_id=dataset.dataset_id,
        case_id=dataset.case_id,
        evidence_record_id=dataset.evidence_record_id,
        evidence_package_sha256=dataset.evidence_package_sha256,
        dataset_content_sha256=dataset.evidence_content_sha256,
      )
      for dataset in datasets
    ),
  )

  review = review_fpa_external_promotion(
    {dataset.case_id: model for dataset in datasets},
    datasets,
    FpaExternalPromotionPolicy(maximum_rmse=0.0),
  )

  assert review.status is FpaExternalPromotionReviewStatus.EXTERNAL_EVIDENCE_VERIFIED
  assert review.external_validation_verified
  assert review.production_claim_allowed is False
  assert review.claim_status == 'not_accepted'
####


def test_fpa_weighted_review_requires_positive_uncertainty_for_every_pixel() -> None:
  model = _model()
  datasets = tuple(
    replace(
      _dataset(
        model,
        dataset_id=f'fpa-weighted-{split.value}-{uncertainty_name}',
        case_id=f'fpa-weighted-case-{split.value}-{uncertainty_name}',
        split=split,
      ),
      uncertainty=uncertainty,
    )
    for split in (
      FpaExternalValidationRole.CALIBRATION,
      FpaExternalValidationRole.VALIDATION,
    )
    for uncertainty_name, uncertainty in (
      ('missing', None),
      ('zero-pixel', ((0.0, 1.0), (1.0, 1.0))),
    )
  )

  review = review_fpa_external_promotion(
    {
      dataset.case_id: model
      for dataset in datasets
    },
    datasets,
    FpaExternalPromotionPolicy(
      maximum_rmse=1.0e-12,
      maximum_uncertainty_weighted_rmse=1.0,
    ),
  )

  assert review.status is FpaExternalPromotionReviewStatus.BLOCKED_RESIDUAL
  assert review.residual_failures == tuple(
    dataset.dataset_id for dataset in datasets
  )
  assert all(
    comparison.pixel_comparison is not None
    and comparison.pixel_comparison.uncertainty_weighted_rmse is None
    for comparison in review.comparisons
  )
####
