from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from exhaust_plume.api import (
  Applicability,
  FeatureAssociation,
  FeatureChannel,
  ResultStatus,
  SectionedTubePayload,
  SectionedTubeResult,
  build_sectioned_tube_render_mesh,
  extract_sectioned_tube_channel_lines,
  extract_sectioned_tube_geometry,
  extract_sectioned_tube_line_data,
  slice_sectioned_tube_plane,
)

ROOT = Path(__file__).resolve().parents[3]


def _fixture_result() -> SectionedTubeResult:
  fixture_path = ROOT / 'tests' / 'fixtures' / 'sectioned_tube_washed_v1.json'
  return SectionedTubeResult.model_validate_json(fixture_path.read_text(encoding='utf-8'))
####


def test_contract_geometry_extracts_aligned_frame_aware_line_data() -> None:
  result = _fixture_result()

  geometry = extract_sectioned_tube_geometry(result)

  assert geometry.frame_id == 'aircraft-body'
  assert geometry.arc_length_m == (0.0, 1.0, 2.0, 3.0)
  assert geometry.centerline_m[2] == (2.0, 0.0, -0.4)
  assert geometry.tangent[1] == pytest.approx((0.995004165, 0.0, -0.099833417))
  assert geometry.normal_2[1] == pytest.approx((0.099833417, 0.0, 0.995004165))
  assert geometry.semi_axis_1_m == (0.2, 0.28, 0.36, 0.44)
  assert geometry.semi_axis_2_m == geometry.semi_axis_1_m
  assert geometry.support_definition == result.payload.support_definition
####


def test_contract_channel_lines_preserve_semantics_and_null_values() -> None:
  result = _fixture_result()
  vector_channel = FeatureChannel(
    channel_id='velocity',
    semantic='velocity_vector',
    unit='m/s',
    association=FeatureAssociation.CENTERLINE,
    component_count=2,
    values=(1.0, None, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0),
  )
  payload = SectionedTubePayload(
    sections=result.payload.sections,
    feature_channels=result.payload.feature_channels + (vector_channel,),
    support_definition=result.payload.support_definition,
  )
  result_with_vector = SectionedTubeResult(envelope=result.envelope, payload=payload)

  lines = extract_sectioned_tube_channel_lines(result_with_vector, channel_id='velocity')

  assert len(lines) == 2
  assert lines[0].channel_id == 'velocity'
  assert lines[0].component_index == 0
  assert lines[0].association is FeatureAssociation.CENTERLINE
  assert lines[0].values == (1.0, 2.0, 4.0, 6.0)
  assert lines[1].component_index == 1
  assert lines[1].values == (None, 3.0, 5.0, 7.0)
  assert all(line.frame_id == result.envelope.frame.frame_id for line in lines)
####


def test_contract_line_data_extracts_all_channels_with_shared_axis() -> None:
  result = _fixture_result()

  line_data = extract_sectioned_tube_line_data(result)

  assert line_data.geometry.frame_id == result.envelope.frame.frame_id
  assert len(line_data.channels) == len(result.payload.feature_channels)
  assert all(channel.arc_length_m == line_data.geometry.arc_length_m for channel in line_data.channels)
  assert {channel.channel_id for channel in line_data.channels} == {
    channel.channel_id for channel in result.payload.feature_channels
  }
  assert line_data.geometry.support_definition == result.payload.support_definition
####


def test_contract_mesh_uses_explicit_section_normals_and_retains_channels() -> None:
  result = _fixture_result()

  mesh = build_sectioned_tube_render_mesh(result, radial_segments=8)

  assert mesh.frame_id == result.envelope.frame.frame_id
  assert mesh.section_count == len(result.payload.sections)
  assert mesh.radial_segments == 8
  assert len(mesh.vertices) == 4 * 8 + 2
  assert len(mesh.faces) == 2 * 3 * 8 + 2 * 8
  assert mesh.vertices[0] == (0.0, 0.2, 0.0)
  assert mesh.vertices[8 + 2] == pytest.approx((1.027953357, 0.0, 0.178601166))
  assert mesh.feature_channels == result.payload.feature_channels
  assert mesh.support_definition == result.payload.support_definition
  assert mesh.model_dump()['support_definition'] == result.payload.support_definition.model_dump(mode='json')
  assert mesh.minimum_m[0] == 0.0
  assert mesh.maximum_m[0] > 3.0
  assert mesh.model_dump()['capability_id'] == 'plume.visual.sectioned-tube@1'
  assert mesh.source_context is not None
  assert mesh.source_context.content_sha256 == result.envelope.content_sha256
  assert mesh.model_dump()['source_context']['claim_panel']['validation_level'] == (
    result.envelope.fidelity.validation_level.value
  )
####


def test_contract_visualization_rejects_failed_or_unsupported_results() -> None:
  result = _fixture_result()
  failed = SectionedTubeResult(
    envelope=result.envelope.model_copy(update={'status': ResultStatus.FAILED}),
    payload=result.payload,
  )
  unsupported = SectionedTubeResult(
    envelope=result.envelope.model_copy(update={
      'applicability': Applicability(
        supported=False,
        violations=('outside visual study domain',),
      ),
    }),
    payload=result.payload,
  )

  with pytest.raises(ValueError, match='FAILED'):
    extract_sectioned_tube_geometry(failed)
  ####
  with pytest.raises(ValueError, match='out-of-applicability'):
    build_sectioned_tube_render_mesh(unsupported)
  ####
  with pytest.raises(KeyError, match='unknown feature channel'):
    extract_sectioned_tube_channel_lines(result, channel_id='not-present')
  ####
####


def test_contract_mesh_rejects_non_integer_or_undersized_ring_resolution() -> None:
  result = _fixture_result()

  with pytest.raises(TypeError, match='integer'):
    build_sectioned_tube_render_mesh(result, radial_segments=True)
  ####
  with pytest.raises(ValueError, match='at least three'):
    build_sectioned_tube_render_mesh(result, radial_segments=2)
  ####
####


def test_contract_plane_slice_intersects_display_mesh_and_interpolates_channels() -> None:
  result = _fixture_result()
  channel = FeatureChannel(
    channel_id='slice_temperature',
    semantic='temperature',
    unit='K',
    association=FeatureAssociation.SECTION,
    component_count=1,
    values=(0.0, 10.0, 20.0, 30.0),
  )
  result = SectionedTubeResult(
    envelope=result.envelope,
    payload=SectionedTubePayload(
      sections=result.payload.sections,
      feature_channels=(*result.payload.feature_channels, channel),
      support_definition=result.payload.support_definition,
    ),
  )

  sliced = slice_sectioned_tube_plane(
    result,
    plane_origin_m=(1.5, 0.0, 0.0),
    plane_normal=(4.0, 0.0, 4.0),
    radial_segments=16,
  )

  assert sliced.frame_id == result.envelope.frame.frame_id
  assert sliced.time_s == result.envelope.actual_time_s
  assert sliced.support_definition == result.payload.support_definition
  assert sliced.model_dump()['support_definition'] == result.payload.support_definition.model_dump(mode='json')
  assert sliced.plane_normal == pytest.approx((2.0**-0.5, 0.0, 2.0**-0.5))
  assert len(sliced.polylines_m) == 1
  assert sliced.polylines_m[0][0] == sliced.polylines_m[0][-1]
  assert all(
    sum(
      (point[axis] - sliced.plane_origin_m[axis]) * sliced.plane_normal[axis]
      for axis in range(3)
    ) == pytest.approx(0.0, abs=1.0e-9)
    for point in sliced.polylines_m[0]
  )
  temperature = next(
    channel for channel in sliced.channels
    if channel.channel_id == 'slice_temperature'
  )
  assert temperature.unit == 'K'
  assert temperature.association is FeatureAssociation.SECTION
  sampled_values = tuple(
    value
    for line in temperature.values_by_polyline
    for value in line
    if value is not None
  )
  assert sampled_values
  assert all(0.0 <= value <= 30.0 for value in sampled_values)
  assert any(value not in (0.0, 10.0, 20.0, 30.0) for value in sampled_values)
  assert sliced.model_dump()['source_context']['content_sha256'] == (
    result.envelope.content_sha256
  )
  assert sliced.geometry_interpretation == 'tessellated-sectioned-tube-display-mesh'
####


def test_contract_plane_slice_on_capped_end_returns_only_the_closed_contour() -> None:
  result = _fixture_result()

  sliced = slice_sectioned_tube_plane(
    result,
    plane_origin_m=result.payload.sections[0].center_m,
    plane_normal=result.payload.sections[0].tangent,
    radial_segments=16,
  )

  assert len(sliced.polylines_m) == 1
  assert len(sliced.polylines_m[0]) == 17
  assert sliced.polylines_m[0][0] == sliced.polylines_m[0][-1]
  assert all(
    point != pytest.approx(result.payload.sections[0].center_m)
    for point in sliced.polylines_m[0][:-1]
  )
####


def test_contract_plane_slice_preserves_null_channels_and_empty_cuts() -> None:
  result = _fixture_result()
  channel = FeatureChannel(
    channel_id='sparse_channel',
    semantic='test_scalar',
    unit='1',
    association=FeatureAssociation.CENTERLINE,
    component_count=1,
    values=(0.0, None, 20.0, 30.0),
  )
  result = SectionedTubeResult(
    envelope=result.envelope,
    payload=SectionedTubePayload(
      sections=result.payload.sections,
      feature_channels=(channel,),
      support_definition=result.payload.support_definition,
    ),
  )

  sliced = slice_sectioned_tube_plane(
    result,
    plane_origin_m=(1.5, 0.0, 0.0),
    plane_normal=(1.0, 0.0, 0.0),
    radial_segments=12,
  )
  empty = slice_sectioned_tube_plane(
    result,
    plane_origin_m=(20.0, 0.0, 0.0),
    plane_normal=(1.0, 0.0, 0.0),
    radial_segments=12,
  )

  assert sliced.channels[0].values_by_polyline
  assert all(
    value is None
    for line in sliced.channels[0].values_by_polyline
    for value in line
  )
  assert empty.polylines_m == ()
  assert empty.channels[0].values_by_polyline == ()
####


def test_contract_plane_slice_rejects_a_zero_normal() -> None:
  with pytest.raises(ValueError, match='positive length'):
    slice_sectioned_tube_plane(
      _fixture_result(),
      plane_origin_m=(0.0, 0.0, 0.0),
      plane_normal=(0.0, 0.0, 0.0),
    )
  ####
####


@pytest.mark.parametrize('field', ('plane_origin_m', 'plane_normal'))
def test_contract_plane_slice_rejects_boolean_plane_coordinates(field: str) -> None:
  result = _fixture_result()
  invalid = (True, 0.0, 0.0)
  valid = (0.0, 0.0, 0.0) if field == 'plane_origin_m' else (1.0, 0.0, 0.0)
  arguments = {
    'plane_origin_m': (0.0, 0.0, 0.0),
    'plane_normal': (1.0, 0.0, 0.0),
  }
  arguments[field] = invalid
  with pytest.raises(ValueError, match='boolean'):
    slice_sectioned_tube_plane(result, **arguments)
  ####
  arguments[field] = valid
  sliced = slice_sectioned_tube_plane(result, **arguments)
  with pytest.raises(ValueError, match='boolean'):
    replace(sliced, **{field: invalid})
  ####
####
