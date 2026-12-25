"""Measured FPA count observations and source-bound comparison diagnostics."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from math import fsum, isfinite, sqrt
from typing import Literal

from pydantic import Field, StrictBool, StrictFloat, StrictInt, model_validator

from exhaust_plume.api.contracts import StrictFrozenModel
from exhaust_plume.validation.fpa_operators import (
  FPA_DIGITIZATION_OPERATOR_ID,
  FPA_PIXEL_DETECTOR_OPERATOR_ID,
  FpaDigitizedExpectation,
  FpaPixelImage,
)
from exhaust_plume.validation.sensor_operators import (
  ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID,
)

FPA_COUNT_OBSERVATION_SCHEMA = 'plume.validation.fpa-count-observation@1'
FPA_COUNT_COMPARISON_OPERATOR_ID = 'op.validation.fpa-count-image-comparison'


class FpaCountObservation(StrictFrozenModel):
  """One calibrated, digitized detector frame with explicit acquisition lineage.

  The payload stores observed integer counts. Expected electrons and
  deterministic ADC expectations remain separate model products.
  """

  schema_id: Literal['plume.validation.fpa-count-observation@1'] = (
    FPA_COUNT_OBSERVATION_SCHEMA
  )
  observation_id: str = Field(min_length=1)
  benchmark_id: str = Field(min_length=1)
  case_id: str = Field(min_length=1)
  sample_id: str = Field(min_length=1)
  source_id: str = Field(min_length=1)
  source_data_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
  frame_id: str = Field(min_length=1)
  time_s: StrictFloat = Field(ge=0.0, allow_inf_nan=False)
  width_px: StrictInt = Field(gt=0)
  height_px: StrictInt = Field(gt=0)
  counts: tuple[tuple[StrictInt, ...], ...]
  validity_mask: tuple[tuple[StrictBool, ...], ...]
  saturated_mask: tuple[tuple[StrictBool, ...], ...]
  uncertainty_std_counts: tuple[tuple[StrictFloat | None, ...], ...] | None = None
  exposure_s: StrictFloat = Field(gt=0.0, allow_inf_nan=False)
  detector_response_id: str = Field(min_length=1)
  camera_optics_id: str = Field(min_length=1)
  camera_mapping_model_id: str = Field(min_length=1)
  digitization_policy_id: str = Field(min_length=1)
  digitization_bit_depth: StrictInt = Field(ge=1, le=32)
  operator_chain: tuple[str, ...] = Field(
    default=(FPA_PIXEL_DETECTOR_OPERATOR_ID, FPA_DIGITIZATION_OPERATOR_ID),
    min_length=2,
  )

  @model_validator(mode='after')
  def validate_observation(self) -> FpaCountObservation:
    shape = (self.height_px, self.width_px)
    if len(self.counts) != shape[0] or any(len(row) != shape[1] for row in self.counts):
      raise ValueError(f'counts must have shape {shape}')
    ####
    if len(self.validity_mask) != shape[0] or any(
      len(row) != shape[1] for row in self.validity_mask
    ):
      raise ValueError(f'validity_mask must have shape {shape}')
    ####
    if len(self.saturated_mask) != shape[0] or any(
      len(row) != shape[1] for row in self.saturated_mask
    ):
      raise ValueError(f'saturated_mask must have shape {shape}')
    ####
    if self.uncertainty_std_counts is not None:
      uncertainty = self.uncertainty_std_counts
      if len(uncertainty) != shape[0] or any(len(row) != shape[1] for row in uncertainty):
        raise ValueError(f'uncertainty_std_counts must have shape {shape}')
      ####
      for row_index, row in enumerate(uncertainty):
        for column_index, value in enumerate(row):
          if value is not None and (not isfinite(value) or value < 0.0):
            raise ValueError(
              'uncertainty_std_counts values must be finite and nonnegative '
              f'at ({row_index}, {column_index})'
            )
          ####
        ####
      ####
    ####
    full_scale = (1 << self.digitization_bit_depth) - 1
    for row_index, (counts, validity, saturated) in enumerate(zip(
      self.counts,
      self.validity_mask,
      self.saturated_mask,
      strict=True,
    )):
      for column_index, (count, valid, is_saturated) in enumerate(zip(
        counts,
        validity,
        saturated,
        strict=True,
      )):
        if count < 0 or count > full_scale:
          raise ValueError(
            f'counts[{row_index}][{column_index}] lies outside the declared ADC range'
          )
        ####
        if is_saturated and (not valid or count not in (0, full_scale)):
          raise ValueError(
            'a saturated observation pixel must be valid and lie at an ADC rail'
          )
        ####
      ####
    ####
    supported_chains = (
      (FPA_PIXEL_DETECTOR_OPERATOR_ID, FPA_DIGITIZATION_OPERATOR_ID),
      (
        ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID,
        FPA_PIXEL_DETECTOR_OPERATOR_ID,
        FPA_DIGITIZATION_OPERATOR_ID,
      ),
    )
    if self.operator_chain not in supported_chains:
      raise ValueError('operator_chain must match a supported FPA operator composition')
    ####
    return self
  ####

  @property
  def content_sha256(self) -> str:
    payload = json.dumps(
      self.model_dump(mode='json'),
      allow_nan=False,
      ensure_ascii=False,
      separators=(',', ':'),
      sort_keys=True,
    ).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()
  ####
####


class FpaPredictionContext(StrictFrozenModel):
  """Exact measurement sample selected for a model prediction."""

  benchmark_id: str = Field(min_length=1)
  case_id: str = Field(min_length=1)
  sample_id: str = Field(min_length=1)
  frame_id: str = Field(min_length=1)
  time_s: StrictFloat = Field(ge=0.0, allow_inf_nan=False)
  provider_id: str = Field(min_length=1)
  model_lineage_id: str = Field(min_length=1)
  model_state_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
  expected_image_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
  source_result_sha256: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
  digitization_bit_depth: StrictInt = Field(ge=1, le=32)
  operator_chain: tuple[str, ...] = Field(
    default=(FPA_PIXEL_DETECTOR_OPERATOR_ID, FPA_DIGITIZATION_OPERATOR_ID),
    min_length=2,
  )

  @model_validator(mode='after')
  def validate_operator_chain(self) -> FpaPredictionContext:
    supported_chains = (
      (FPA_PIXEL_DETECTOR_OPERATOR_ID, FPA_DIGITIZATION_OPERATOR_ID),
      (
        ATMOSPHERE_PATH_TRANSFER_OPERATOR_ID,
        FPA_PIXEL_DETECTOR_OPERATOR_ID,
        FPA_DIGITIZATION_OPERATOR_ID,
      ),
    )
    if self.operator_chain not in supported_chains:
      raise ValueError('operator_chain must match a supported FPA operator composition')
    ####
    return self
  ####
####


@dataclass(frozen=True, slots=True)
class FpaCountComparison:
  """Renderer-neutral residual map and diagnostic summary in ADC counts."""

  operator_id: str
  status: Literal['computed', 'no-comparable-pixels']
  claim_status: Literal['diagnostic-only']
  benchmark_id: str
  case_id: str
  sample_id: str
  frame_id: str
  time_s: float
  provider_id: str
  model_lineage_id: str
  observation_id: str
  model_state_sha256: str
  expected_image_sha256: str
  source_result_sha256: str | None
  observation_sha256: str
  expected_counts_sha256: str
  residual_units: Literal['ADC-count']
  comparison_mask: tuple[tuple[bool, ...], ...]
  residual_counts: tuple[tuple[float | None, ...], ...]
  comparable_pixel_count: int
  invalid_observation_pixel_count: int
  invalid_prediction_pixel_count: int
  saturated_observation_pixel_count: int
  observation_uncertainty_pixel_count: int
  mean_error_counts: float | None
  mean_absolute_error_counts: float | None
  root_mean_square_error_counts: float | None
  maximum_absolute_error_counts: float | None

  def as_report(self) -> dict[str, object]:
    return asdict(self)
  ####
####


def compare_fpa_count_observation(
  observation: FpaCountObservation,
  prediction_context: FpaPredictionContext,
  expected_image: FpaPixelImage,
  expected_counts: FpaDigitizedExpectation,
) -> FpaCountComparison:
  """Compare one prediction with a matching measured ADC frame.

  Only pixels that are valid in both records and not saturated in the
  observation contribute to residual statistics. The result is diagnostic;
  held-out acceptance thresholds and evidence roles are decided separately.
  """

  if not isinstance(observation, FpaCountObservation):
    raise TypeError('observation must be FpaCountObservation')
  ####
  if not isinstance(prediction_context, FpaPredictionContext):
    raise TypeError('prediction_context must be FpaPredictionContext')
  ####
  if not isinstance(expected_image, FpaPixelImage):
    raise TypeError('expected_image must be FpaPixelImage')
  ####
  if not isinstance(expected_counts, FpaDigitizedExpectation):
    raise TypeError('expected_counts must be FpaDigitizedExpectation')
  ####
  expected_image_digest = expected_image.content_sha256
  if prediction_context.expected_image_sha256 != expected_image_digest:
    raise ValueError('prediction context must bind to the exact expected image')
  ####
  if (
    prediction_context.source_result_sha256
    != expected_image.ray_result_digest_sha256
  ):
    raise ValueError(
      'prediction context and expected image must bind to the same ray-transfer result'
    )
  ####
  for field_name in ('benchmark_id', 'case_id', 'sample_id', 'frame_id', 'time_s'):
    if getattr(prediction_context, field_name) != getattr(observation, field_name):
      raise ValueError(f'prediction and observation {field_name} must match exactly')
    ####
  ####
  expected_dimensions = (expected_image.height_px, expected_image.width_px)
  observation_dimensions = (observation.height_px, observation.width_px)
  if expected_dimensions != observation_dimensions or (
    expected_counts.height_px,
    expected_counts.width_px,
  ) != expected_dimensions:
    raise ValueError('prediction and observation pixel dimensions must match')
  ####
  if expected_image.exposure_s != observation.exposure_s:
    raise ValueError('prediction and observation exposure_s must match exactly')
  ####
  identities = (
    ('detector_response_id', expected_image.detector_response_id, observation.detector_response_id),
    ('camera_optics_id', expected_image.camera_optics_id, observation.camera_optics_id),
    ('camera_mapping_model_id', expected_image.camera_mapping_model_id, observation.camera_mapping_model_id),
    ('digitization_policy_id', expected_counts.digitization_policy_id, observation.digitization_policy_id),
    ('digitized camera_optics_id', expected_counts.camera_optics_id, observation.camera_optics_id),
    ('digitized camera_mapping_model_id', expected_counts.camera_mapping_model_id, observation.camera_mapping_model_id),
  )
  for name, prediction_value, observation_value in identities:
    if prediction_value is None or prediction_value != observation_value:
      raise ValueError(f'prediction and observation {name} must match exactly')
    ####
  ####
  if observation.digitization_bit_depth != prediction_context.digitization_bit_depth:
    raise ValueError('prediction and observation digitization_bit_depth must match exactly')
  ####
  full_scale = (1 << observation.digitization_bit_depth) - 1
  for row_index, (counts, validity, saturated) in enumerate(zip(
    expected_counts.counts,
    expected_counts.validity_mask,
    expected_counts.saturated_mask,
    strict=True,
  )):
    for column_index, (count, valid, is_saturated) in enumerate(zip(
      counts,
      validity,
      saturated,
      strict=True,
    )):
      if count > full_scale:
        raise ValueError(
          f'expected_counts[{row_index}][{column_index}] lies outside the declared ADC range'
        )
      ####
      if is_saturated and (not valid or count not in (0, full_scale)):
        raise ValueError(
          'a saturated prediction pixel must be valid and lie at an ADC rail'
        )
      ####
    ####
  ####
  if expected_counts.operator_id != FPA_DIGITIZATION_OPERATOR_ID:
    raise ValueError('expected_counts must come from the FPA digitization operator')
  ####
  if expected_counts.source_operator_id != FPA_PIXEL_DETECTOR_OPERATOR_ID:
    raise ValueError('expected_counts must come from the FPA pixel detector operator')
  ####
  if expected_image.operator_id != FPA_PIXEL_DETECTOR_OPERATOR_ID:
    raise ValueError('expected_image must come from the FPA pixel detector operator')
  ####
  if expected_counts.validity_mask != expected_image.validity_mask:
    raise ValueError('expected image and expected counts validity masks must match')
  ####
  if expected_counts.source_image_sha256 != expected_image.content_sha256:
    raise ValueError('expected counts must bind to the exact expected image')
  ####
  if (
    expected_counts.camera_calibration_digest_sha256
    != expected_image.camera_calibration_digest_sha256
  ):
    raise ValueError('expected counts must bind to the exact camera calibration')
  ####
  expected_operator_chain = (
    *((expected_image.atmospheric_path_operator_id,)
      if expected_image.atmospheric_path_operator_id is not None else ()),
    FPA_PIXEL_DETECTOR_OPERATOR_ID,
    FPA_DIGITIZATION_OPERATOR_ID,
  )
  if prediction_context.operator_chain != expected_operator_chain:
    raise ValueError('prediction operator_chain must match the exact expected image operators')
  ####
  if observation.operator_chain != expected_operator_chain:
    raise ValueError('observation operator_chain must match the exact expected image operators')
  ####
  residual_rows: list[tuple[float | None, ...]] = []
  comparison_mask_rows: list[tuple[bool, ...]] = []
  residuals: list[float] = []
  invalid_observation_count = 0
  invalid_prediction_count = 0
  saturated_count = 0
  uncertainty_count = 0
  for row_index in range(observation.height_px):
    residual_row: list[float | None] = []
    mask_row: list[bool] = []
    for column_index in range(observation.width_px):
      observed_valid = observation.validity_mask[row_index][column_index]
      prediction_valid = expected_image.validity_mask[row_index][column_index]
      saturated = observation.saturated_mask[row_index][column_index]
      if not observed_valid:
        invalid_observation_count += 1
      ####
      if not prediction_valid:
        invalid_prediction_count += 1
      ####
      if saturated:
        saturated_count += 1
      ####
      uncertainty = (
        None
        if observation.uncertainty_std_counts is None
        else observation.uncertainty_std_counts[row_index][column_index]
      )
      if uncertainty is not None:
        uncertainty_count += 1
      ####
      comparable = observed_valid and prediction_valid and not saturated
      mask_row.append(comparable)
      if comparable:
        residual = (
          observation.counts[row_index][column_index]
          - expected_counts.counts[row_index][column_index]
        )
        residual_value = float(residual)
        residual_row.append(residual_value)
        residuals.append(residual_value)
      else:
        residual_row.append(None)
      ####
    ####
    residual_rows.append(tuple(residual_row))
    comparison_mask_rows.append(tuple(mask_row))
  ####
  count = len(residuals)
  mean_error = None if count == 0 else fsum(residuals) / count
  mae = None if count == 0 else fsum(abs(value) for value in residuals) / count
  rmse = None if count == 0 else sqrt(fsum(value * value for value in residuals) / count)
  maximum_error = None if count == 0 else max(abs(value) for value in residuals)
  expected_payload = {
    'counts': expected_counts.counts,
    'validity_mask': expected_counts.validity_mask,
    'saturated_mask': expected_counts.saturated_mask,
    'digitization_policy_id': expected_counts.digitization_policy_id,
    'source_image_sha256': expected_counts.source_image_sha256,
  }
  expected_digest = hashlib.sha256(json.dumps(
    expected_payload,
    allow_nan=False,
    separators=(',', ':'),
    sort_keys=True,
  ).encode('utf-8')).hexdigest()
  return FpaCountComparison(
    operator_id=FPA_COUNT_COMPARISON_OPERATOR_ID,
    status='computed' if count else 'no-comparable-pixels',
    claim_status='diagnostic-only',
    benchmark_id=observation.benchmark_id,
    case_id=observation.case_id,
    sample_id=observation.sample_id,
    frame_id=observation.frame_id,
    time_s=observation.time_s,
    provider_id=prediction_context.provider_id,
    model_lineage_id=prediction_context.model_lineage_id,
    observation_id=observation.observation_id,
    model_state_sha256=prediction_context.model_state_sha256,
    expected_image_sha256=expected_image_digest,
    source_result_sha256=prediction_context.source_result_sha256,
    observation_sha256=observation.content_sha256,
    expected_counts_sha256=expected_digest,
    residual_units='ADC-count',
    comparison_mask=tuple(comparison_mask_rows),
    residual_counts=tuple(residual_rows),
    comparable_pixel_count=count,
    invalid_observation_pixel_count=invalid_observation_count,
    invalid_prediction_pixel_count=invalid_prediction_count,
    saturated_observation_pixel_count=saturated_count,
    observation_uncertainty_pixel_count=uncertainty_count,
    mean_error_counts=mean_error,
    mean_absolute_error_counts=mae,
    root_mean_square_error_counts=rmse,
    maximum_absolute_error_counts=maximum_error,
  )
####


__all__ = (
  'FPA_COUNT_COMPARISON_OPERATOR_ID',
  'FPA_COUNT_OBSERVATION_SCHEMA',
  'FpaCountComparison',
  'FpaCountObservation',
  'FpaPredictionContext',
  'compare_fpa_count_observation',
)
