from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from exhaust_plume.contracts import (
  ModelLaneField,
  ModelLaneFieldChannel,
  ModelLaneVisualizationResult,
  SampleStatus,
  SampleStatusCode,
  SpatialLocalFieldChannel,
  SpatialLocalFieldRequest,
  SpatialLocalFieldResult,
  SPATIAL_LOCAL_FIELD_CAPABILITY,
  canonical_digest,
)
from exhaust_plume.contracts.errors import (
  InvalidProductRequestError,
  ProductOutsideApplicabilityError,
)
from exhaust_plume.products import (
  evaluate_model_lane_local_field,
  model_lane_field_channel_id,
  model_lane_local_field_ids,
)
from exhaust_plume.providers import (
  CurvedIntegralVisualProvider,
  MocVisualProvider,
  ShockCellVisualProvider,
  ShockTrainVisualProvider,
  StraightIntegralVisualProvider,
)
from exhaust_plume.providers.model_lane_local_field import (
  ModelLaneLocalFieldEvaluator,
)


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / 'fixtures/contracts/model_lane_visualization_result_v1.json'


def _source() -> ModelLaneVisualizationResult:
  return ModelLaneVisualizationResult.model_validate(
    json.loads(FIXTURE.read_text(encoding='utf-8'))
  )
####


def test_model_lane_local_field_samples_retained_cell_values_with_lineage() -> None:
  source = _source()
  requested_id = model_lane_field_channel_id('fixture-cells', 'mach')
  request = SpatialLocalFieldRequest(
    coordinate_frame_id=source.metadata.output_frame_id,
    points_m=((0.5, 0.5, 0.0), (2.0, 2.0, 0.0)),
    field_ids=(requested_id,),
    allow_partial_results=True,
  )

  result = evaluate_model_lane_local_field(source, request)

  assert model_lane_local_field_ids(source) == (requested_id,)
  assert result.metadata.snapshot == source.metadata.snapshot
  assert result.metadata.request_digest_sha256 == canonical_digest(request)
  assert result.metadata.provenance.parent_result_ids == (
    source.metadata.result_id,
  )
  assert result.metadata.provenance.metadata['local_field_source_digest_sha256'] == (
    canonical_digest(source.model_dump(mode='json'))
  )
  assert result.channels[0].values == (2.0, None)
  assert result.channels[0].sampling_method == 'nearest-cell'
  assert tuple(status.code for status in result.channels[0].sample_status) == (
    SampleStatusCode.OK,
    SampleStatusCode.OUTSIDE_APPLICABILITY,
  )
  assert result.channels[0].absolute_standard_uncertainty is None
  assert result.metadata.claims == source.metadata.claims
  assert result.metadata.applicability == source.metadata.applicability
####


def test_model_lane_local_field_channel_ids_escape_component_delimiters() -> None:
  assert model_lane_field_channel_id('field/with/slash', 'mach/mean') == (
    'field%2Fwith%2Fslash/mach%2Fmean'
  )
####


def test_model_lane_local_field_fails_closed_without_partial_results() -> None:
  source = _source()
  request = SpatialLocalFieldRequest(
    coordinate_frame_id=source.metadata.output_frame_id,
    points_m=((0.5, 0.5, 0.0), (2.0, 2.0, 0.0)),
    field_ids=('fixture-cells/mach',),
  )

  with pytest.raises(ProductOutsideApplicabilityError, match='allow_partial_results=True'):
    evaluate_model_lane_local_field(source, request)
  ####
####


def test_model_lane_local_field_rejects_wrong_frame_and_unknown_ids() -> None:
  source = _source()
  with pytest.raises(InvalidProductRequestError, match='coordinate frame'):
    evaluate_model_lane_local_field(
      source,
      SpatialLocalFieldRequest(
        coordinate_frame_id='different-frame',
        points_m=((0.5, 0.5, 0.0),),
        field_ids=('fixture-cells/mach',),
      ),
    )
  ####
  with pytest.raises(InvalidProductRequestError, match='unknown model-lane field channel'):
    evaluate_model_lane_local_field(
      source,
      SpatialLocalFieldRequest(
        coordinate_frame_id=source.metadata.output_frame_id,
        points_m=((0.5, 0.5, 0.0),),
        field_ids=('missing/mach',),
      ),
    )
  ####
####


def test_local_field_contract_rejects_boolean_coordinates_samples_and_uncertainty() -> None:
  with pytest.raises(ValidationError, match='coordinates must not be booleans'):
    SpatialLocalFieldRequest(
      coordinate_frame_id='world',
      points_m=((True, 0.0, 0.0),),
      field_ids=('fixture-cells/mach',),
    )
  ####
  with pytest.raises(ValidationError):
    SpatialLocalFieldRequest(
      coordinate_frame_id='world',
      points_m=((0.0, 0.0, 0.0),),
      field_ids=('fixture-cells/mach',),
      allow_partial_results=1,
    )
  ####

  ok = SampleStatus(code=SampleStatusCode.OK)
  with pytest.raises(ValidationError, match='samples must not be booleans'):
    SpatialLocalFieldChannel(
      field_id='fixture-cells/mach',
      semantic='Mach number',
      unit='1',
      sampling_method='nearest-cell',
      values=(True,),
      sample_status=(ok,),
    )
  ####
  with pytest.raises(ValidationError, match='samples must not be booleans'):
    SpatialLocalFieldChannel(
      field_id='fixture-cells/mach',
      semantic='Mach number',
      unit='1',
      sampling_method='nearest-cell',
      values=(1.0,),
      sample_status=(ok,),
      absolute_standard_uncertainty=(True,),
    )
  ####

  source = _source()
  request = SpatialLocalFieldRequest(
    coordinate_frame_id=source.metadata.output_frame_id,
    points_m=((0.5, 0.5, 0.0),),
    field_ids=('fixture-cells/mach',),
  )
  result = evaluate_model_lane_local_field(source, request)
  payload = result.model_dump(mode='python')
  payload['points_m'] = ((True, 0.5, 0.0),)
  with pytest.raises(ValidationError, match='result coordinates must not be booleans'):
    SpatialLocalFieldResult.model_validate(payload)
  ####
####


def test_model_lane_local_field_marks_off_plane_and_shared_face_samples_invalid() -> None:
  source = _source()
  field = ModelLaneField(
    field_id='two-cells',
    semantic='two adjacent cell support',
    polygons_xr_m=(
      ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
      ((1.0, 0.0), (2.0, 0.0), (2.0, 1.0), (1.0, 1.0)),
    ),
    channels={
      'mach': ModelLaneFieldChannel(
        semantic='cell Mach number',
        unit='1',
        values=(2.0, 3.0),
      ),
    },
  )
  source = source.model_copy(update={'fields': (field,)})
  request = SpatialLocalFieldRequest(
    coordinate_frame_id=source.metadata.output_frame_id,
    points_m=((1.0, 0.5, 0.0), (0.5, 0.5, 0.1)),
    field_ids=('two-cells/mach',),
    allow_partial_results=True,
  )

  result = evaluate_model_lane_local_field(source, request)

  assert result.channels[0].values == (None, None)
  assert tuple(status.code for status in result.channels[0].sample_status) == (
    SampleStatusCode.INVALID_SAMPLE,
    SampleStatusCode.OUTSIDE_APPLICABILITY,
  )
####


def test_model_lane_local_field_preserves_declared_cell_uncertainty() -> None:
  source = _source()
  field = ModelLaneField(
    field_id='uncertain-cells',
    semantic='cell support with declared uncertainty',
    polygons_xr_m=(
      ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
    ),
    channels={
      'mach': ModelLaneFieldChannel(
        semantic='cell Mach number',
        unit='1',
        values=(2.0,),
        uncertainties=(0.05,),
      ),
    },
  )
  source = source.model_copy(update={'fields': (field,)})
  result = evaluate_model_lane_local_field(
    source,
    SpatialLocalFieldRequest(
      coordinate_frame_id=source.metadata.output_frame_id,
      points_m=((0.5, 0.5, 0.0),),
      field_ids=('uncertain-cells/mach',),
    ),
  )

  assert result.channels[0].values == (2.0,)
  assert result.channels[0].absolute_standard_uncertainty == (0.05,)
####


def test_model_lane_local_field_evaluator_uses_same_snapshot_and_lane_result() -> None:
  source = _source()

  class FixedModelLaneEvaluator:
    def evaluate(self, request, snapshot):
      assert request.visual_request.output_frame_id == source.metadata.output_frame_id
      assert request.visual_request.sampling.maximum_section_count == 2
      assert snapshot == source.metadata.snapshot
      return source
    ####
  ####

  request = SpatialLocalFieldRequest(
    coordinate_frame_id=source.metadata.output_frame_id,
    points_m=((0.5, 0.5, 0.0),),
    field_ids=('fixture-cells/mach',),
  )
  result = ModelLaneLocalFieldEvaluator(FixedModelLaneEvaluator()).evaluate(
    request,
    source.metadata.snapshot,
  )

  assert result.metadata.snapshot == source.metadata.snapshot
  assert result.channels[0].values == (2.0,)
####


def test_local_field_capability_is_advertised_only_for_lanes_with_cell_data() -> None:
  providers = {
    'basic': ShockCellVisualProvider(),
    'reduced-order': ShockTrainVisualProvider(),
    'straight-integral': StraightIntegralVisualProvider(),
    'curved-integral': CurvedIntegralVisualProvider(),
    'planar-moc': MocVisualProvider(),
  }
  for lane, provider in providers.items():
    assert (
      SPATIAL_LOCAL_FIELD_CAPABILITY in provider.descriptor.supported_capabilities
    ) is (lane != 'curved-integral')
  ####
####
