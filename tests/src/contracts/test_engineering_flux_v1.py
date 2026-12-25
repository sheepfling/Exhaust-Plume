from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from exhaust_plume.api import v1
from exhaust_plume.contracts import (
  ENGINEERING_FLUX_SECTION_CAPABILITY,
  EngineeringFluxSectionRequest,
  EngineeringFluxSectionResult,
  SampleStatus,
  SampleStatusCode,
  canonical_digest,
  get_supporting_capability_spec,
)

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / 'fixtures' / 'contracts' / 'engineering_flux_section_result_v1.json'


def _payload() -> dict[str, object]:
  return json.loads(FIXTURE.read_text(encoding='utf-8'))
####


def _rebind_request(payload: dict[str, object]) -> EngineeringFluxSectionRequest:
  request = EngineeringFluxSectionRequest.model_validate(payload['request'])
  payload['metadata']['request_digest_sha256'] = canonical_digest(request)
  return request
####


def test_engineering_flux_request_result_are_public_and_spec_bound() -> None:
  spec = get_supporting_capability_spec(ENGINEERING_FLUX_SECTION_CAPABILITY)
  assert v1.EngineeringFluxSectionRequest is EngineeringFluxSectionRequest
  assert spec.request_type is EngineeringFluxSectionRequest
  assert spec.result_type is EngineeringFluxSectionResult
  result = EngineeringFluxSectionResult.model_validate(_payload())
  assert result.samples[0].section is not None
  assert result.samples[0].section.time_s == result.metadata.snapshot.time_s
####


def test_request_rejects_duplicate_or_decreasing_stations() -> None:
  with pytest.raises(ValidationError, match='strictly increasing'):
    EngineeringFluxSectionRequest(
      output_frame_id='plume-local',
      centerline_reference_id='source-centerline',
      centerline_arclength_m=(0.5, 0.5),
    )
  ####
####


def test_request_rejects_boolean_stations() -> None:
  with pytest.raises(ValidationError, match='must not be booleans'):
    EngineeringFluxSectionRequest(
      output_frame_id='plume-local',
      centerline_reference_id='source-centerline',
      centerline_arclength_m=(True,),
    )
  ####

  with pytest.raises(ValidationError):
    EngineeringFluxSectionRequest(
      output_frame_id='plume-local',
      centerline_reference_id='source-centerline',
      centerline_arclength_m=(0.5,),
      allow_interpolation=1,
    )
  ####
####


def test_result_rejects_changed_request_digest_and_station_lineage() -> None:
  payload = _payload()
  payload['metadata']['request_digest_sha256'] = 'f' * 64
  with pytest.raises(ValidationError, match='request digest does not match'):
    EngineeringFluxSectionResult.model_validate(payload)
  ####

  payload = _payload()
  payload['samples'][0]['station_arclength_m'] = 0.25
  with pytest.raises(ValidationError, match='stations must match the request'):
    EngineeringFluxSectionResult.model_validate(payload)
  ####
####


def test_result_rejects_interpolation_unless_requested() -> None:
  payload = _payload()
  payload['samples'][0]['sampling_method'] = 'provider-interpolated'
  with pytest.raises(ValidationError, match='require allow_interpolation'):
    EngineeringFluxSectionResult.model_validate(payload)
  ####
####


def test_partial_result_requires_opt_in_and_keeps_failed_sample_empty() -> None:
  payload = _payload()
  payload['request']['allow_partial_results'] = True
  _rebind_request(payload)
  payload['samples'][0] = {
    'station_arclength_m': 0.0,
    'centerline_position_m': None,
    'centerline_tangent': None,
    'sampling_method': None,
    'status': SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY).model_dump(mode='json'),
    'section': None,
  }
  result = EngineeringFluxSectionResult.model_validate(payload)
  assert result.samples[0].status.code is SampleStatusCode.OUTSIDE_APPLICABILITY
  assert result.samples[0].section is None

  payload = _payload()
  payload['samples'][0] = {
    'station_arclength_m': 0.0,
    'centerline_position_m': None,
    'centerline_tangent': None,
    'sampling_method': None,
    'status': SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY).model_dump(mode='json'),
    'section': None,
  }
  with pytest.raises(ValidationError, match='require allow_partial_results'):
    EngineeringFluxSectionResult.model_validate(payload)
  ####
####


def test_result_rejects_centerline_tangent_inconsistent_with_section() -> None:
  payload = _payload()
  payload['samples'][0]['centerline_tangent'] = (0.0, 1.0, 0.0)
  with pytest.raises(ValidationError, match='tangent must match'):
    EngineeringFluxSectionResult.model_validate(payload)
  ####
####


def test_result_rejects_boolean_centerline_geometry() -> None:
  payload = _payload()
  payload['samples'][0]['centerline_position_m'] = (True, 0.0, 0.0)
  with pytest.raises(ValidationError, match='geometry values must not be booleans'):
    EngineeringFluxSectionResult.model_validate(payload)
  ####
####
