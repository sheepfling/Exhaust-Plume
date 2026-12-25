from __future__ import annotations

from dataclasses import replace
from math import sqrt

import pytest

from exhaust_plume.api.v1 import (
  ApplicabilityReport,
  ApplicabilityStatus,
  ConsistencyLevel,
  Derivation,
  GeometryClaim,
  ProductClaims,
  Pose,
  RadiationClaim,
  ResultMetadata,
  ResultProvenance,
  SampleStatus,
  SampleStatusCode,
  SnapshotMetadata,
  SpectralRayTransferRequest,
  SpectralRayTransferResult,
  SpectralSignatureRequest,
  SpectralSignatureResult,
  TimeModel,
  VisualBounds,
  VisualSection,
  VisualSectionedTubeRequest,
  VisualSectionedTubeResult,
  VISUAL_SECTIONED_TUBE_CAPABILITY,
  SPECTRAL_RADIANT_INTENSITY_CAPABILITY,
  SPECTRAL_RAY_TRANSFER_CAPABILITY,
  build_v1_sectioned_tube_mesh,
  canonical_digest,
  extract_v1_visualization_data,
  project_v1_sectioned_tube_orthographic,
  project_v1_signature_direction_spectrum,
  project_v1_signature_wavelength_direction_slice,
  project_v1_ray_transfer_wavelength_slice,
  slice_v1_sectioned_tube_plane,
  visualize_spectral_ray_transfer,
  visualize_spectral_signature,
  visualize_sectioned_tube,
)


def _metadata(capability, request, frame_id: str) -> ResultMetadata:
  return ResultMetadata(
    capability=capability,
    result_id='result-1',
    request_digest_sha256=canonical_digest(request),
    snapshot=SnapshotMetadata(
      snapshot_id='snapshot-1',
      session_id='session-1',
      time_s=3.25,
      source_pose=Pose(
        frame_id='world',
        translation_m=(0.0, 0.0, 0.0),
        rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
      ),
      dynamic_state_digest_sha256='a' * 64,
      ambient_state_digest_sha256='b' * 64,
      provider_state_digest_sha256='c' * 64,
    ),
    output_frame_id=frame_id,
    claims=ProductClaims(
      geometry=GeometryClaim.PHYSICS_INFORMED,
      radiation=RadiationClaim.SPECTRAL_ENGINEERING,
      time_model=TimeModel.PRESCRIBED_TRANSIENT,
      derivation=Derivation.NATIVE,
      consistency=ConsistencyLevel.INDEPENDENT,
    ),
    applicability=ApplicabilityReport(status=ApplicabilityStatus.INSIDE),
    provenance=ResultProvenance(
      model_lineage_id='lineage-1',
      provider_id='provider-1',
      provider_version='1.2.3',
      configuration_digest_sha256='d' * 64,
    ),
    warnings=('source is research fidelity',),
  )
####


def _visual_pair():
  request = VisualSectionedTubeRequest(
    output_frame_id='plume-frame',
    sampling={'maximum_section_count': 8},
    requested_channels=('mixing_weight', 'temperature', 'custom_marker'),
  )
  rotation = (0.0, sqrt(0.5), 0.0, sqrt(0.5))
  result = VisualSectionedTubeResult(
    metadata=_metadata(VISUAL_SECTIONED_TUBE_CAPABILITY, request, 'plume-frame'),
    sections=(
      VisualSection(
        arc_length_m=0.0,
        center_m=(0.0, 0.0, 0.0),
        section_to_output_xyzw=rotation,
        radius_major_m=0.5,
        radius_minor_m=0.25,
      ),
      VisualSection(
        arc_length_m=1.0,
        center_m=(1.0, 0.0, 0.0),
        section_to_output_xyzw=rotation,
        radius_major_m=0.6,
        radius_minor_m=0.3,
      ),
    ),
    channels={
      'mixing_weight': (0.0, 1.0),
      'temperature': (280.0, 240.0),
      'custom_marker': (0.2, 0.8),
    },
    visual_bounds=VisualBounds(
      minimum_m=(-0.6, -0.6, -0.6),
      maximum_m=(1.6, 0.6, 0.6),
    ),
    summary={
      'length_m': 1.0,
      'maximum_radius_m': 0.6,
      'nominal_divergence_angle_rad': 0.12,
    },
  )
  return request, result
####


def test_v1_visual_geometry_mesh_preserves_orientation_channels_and_lineage():
  request, result = _visual_pair()

  data = visualize_sectioned_tube(request, result)
  mesh = build_v1_sectioned_tube_mesh(request, result, radial_segments=4)

  assert data.frame_id == 'plume-frame'
  assert data.time_s == 3.25
  assert data.channels['mixing_weight'] == (0.0, 1.0)
  assert data.channel_units == {'mixing_weight': '1'}
  assert data.summary.nominal_divergence_angle_rad == pytest.approx(0.12)
  assert data.visual_bounds is not None
  assert data.visual_bounds.minimum_m == pytest.approx((-0.6, -0.6, -0.6))
  assert mesh.vertices_m[0] == pytest.approx((0.0, 0.0, -0.5))
  assert len(mesh.faces) == 2 * 4 * (2 - 1) + 2 * 4
  assert mesh.source_context.result_id == 'result-1'
  assert mesh.source_context.warnings == ('source is research fidelity',)
  assert mesh.source_context.claims.radiation is RadiationClaim.SPECTRAL_ENGINEERING
  assert mesh.channel_units == {'mixing_weight': '1'}
  assert mesh.summary == result.summary
  assert mesh.visual_bounds == result.visual_bounds
  assert data.source_context.request == request
  assert mesh.source_context.request == request
  assert mesh.source_context.model_dump()['request'] == request.model_dump(mode='json')
####


def test_v1_visual_geometry_requires_the_matching_request_and_requested_channels():
  request, result = _visual_pair()
  mismatched = request.model_copy(update={'requested_channels': ()})

  with pytest.raises(ValueError, match='request digest'):
    visualize_sectioned_tube(mismatched, result)
  ####
  with pytest.raises(TypeError, match='matching canonical v1'):
    extract_v1_visualization_data(request, _signature_pair()[1])
  ####
####


def test_v1_visual_geometry_enforces_requested_visual_bounds():
  request, result = _visual_pair()

  with pytest.raises(ValueError, match='include_visual_bounds'):
    visualize_sectioned_tube(request, result.model_copy(update={'visual_bounds': None}))
  ####

  no_bounds_request = request.model_copy(update={'include_visual_bounds': False})
  no_bounds_metadata = _metadata(
    VISUAL_SECTIONED_TUBE_CAPABILITY,
    no_bounds_request,
    'plume-frame',
  )
  no_bounds_result = result.model_copy(update={
    'metadata': no_bounds_metadata,
    'visual_bounds': None,
  })
  assert visualize_sectioned_tube(no_bounds_request, no_bounds_result).visual_bounds is None

  with pytest.raises(ValueError, match='include_visual_bounds'):
    visualize_sectioned_tube(
      no_bounds_request,
      result.model_copy(update={'metadata': no_bounds_metadata}),
    )
  ####
####


def test_v1_visual_geometry_has_source_bound_xy_xz_yz_orthographic_views():
  request, result = _visual_pair()

  xy = project_v1_sectioned_tube_orthographic(
    request, result, plane='xy', radial_samples=4,
  )
  xz = project_v1_sectioned_tube_orthographic(
    request, result, plane='xz', radial_samples=4,
  )
  yz = project_v1_sectioned_tube_orthographic(
    request, result, plane='yz', radial_samples=4,
  )

  assert xy.axis_labels == ('x', 'y')
  assert xz.axis_labels == ('x', 'z')
  assert yz.axis_labels == ('y', 'z')
  assert xz.radial_samples == 4
  assert xz.frame_id == 'plume-frame'
  assert xz.time_s == 3.25
  assert xz.source_context.request_digest_sha256 == result.metadata.request_digest_sha256
  assert xz.sections[0].points_m[0] == pytest.approx((0.0, -0.5))
  assert xz.sections[0].points_m[2] == pytest.approx((0.0, 0.5))
  assert xz.sections[0].points_m[0] == xz.sections[0].points_m[-1]
  assert xz.sections[0].channel_values == {
    'mixing_weight': 0.0,
    'temperature': 280.0,
    'custom_marker': 0.2,
  }
  assert xz.sections[1].channel_values == {
    'mixing_weight': 1.0,
    'temperature': 240.0,
    'custom_marker': 0.8,
  }
  assert xz.sections[0].channel_units == {'mixing_weight': '1'}
  assert xz.summary == result.summary
  assert xz.visual_bounds == result.visual_bounds
  assert xz.source_context.request == request
####


def test_v1_orthographic_view_rejects_invalid_plane_or_sampling_count():
  request, result = _visual_pair()

  with pytest.raises(ValueError, match="plane must be one of"):
    project_v1_sectioned_tube_orthographic(request, result, plane='uv')
  ####
  with pytest.raises(TypeError, match='radial_samples must be an integer'):
    project_v1_sectioned_tube_orthographic(request, result, radial_samples=3.5)
  ####
  with pytest.raises(ValueError, match='at least three'):
    project_v1_sectioned_tube_orthographic(request, result, radial_samples=2)
  ####
####


def test_v1_tube_plane_slice_intersects_the_display_mesh_and_preserves_lineage():
  request, result = _visual_pair()

  cut = slice_v1_sectioned_tube_plane(
    request,
    result,
    plane_origin_m=(0.5, 0.0, 0.0),
    plane_normal=(2.0, 0.5, 0.0),
    radial_segments=16,
  )

  assert cut.frame_id == 'plume-frame'
  assert cut.time_s == 3.25
  assert cut.plane_normal == pytest.approx((2.0 / sqrt(4.25), 0.5 / sqrt(4.25), 0.0))
  assert cut.geometry_interpretation == 'tessellated-sectioned-tube'
  assert cut.channel_interpretation == 'piecewise-linear-display-mesh'
  assert cut.summary == result.summary
  assert cut.visual_bounds == result.visual_bounds
  assert len(cut.polylines_m) == 1
  assert len(cut.polylines_m[0]) >= 16
  assert cut.polylines_m[0][0] == cut.polylines_m[0][-1]
  assert all(
    2.0 * (point[0] - 0.5) + 0.5 * point[1] == pytest.approx(0.0)
    for point in cut.polylines_m[0]
  )
  assert cut.source_context.request_digest_sha256 == result.metadata.request_digest_sha256
  assert cut.source_context.request == request
####


def test_v1_tube_plane_slice_interpolates_channels_on_its_display_contour():
  request, result = _visual_pair()

  cut = slice_v1_sectioned_tube_plane(
    request,
    result,
    plane_origin_m=(0.5, 0.0, 0.0),
    plane_normal=(4.0, 0.0, 0.0),
    radial_segments=16,
  )

  assert len(cut.polylines_m) == 1
  assert cut.channel_values_by_polyline['mixing_weight'][0] == pytest.approx(
    (0.5,) * len(cut.polylines_m[0])
  )
  assert cut.channel_values_by_polyline['temperature'][0] == pytest.approx(
    (260.0,) * len(cut.polylines_m[0])
  )
  assert cut.channel_values_by_polyline['custom_marker'][0] == pytest.approx(
    (0.5,) * len(cut.polylines_m[0])
  )
  assert cut.channel_units == {'mixing_weight': '1'}
  assert cut.channel_interpretation == 'piecewise-linear-display-mesh'
####


def test_v1_tube_plane_slice_keeps_empty_cuts_and_rejects_zero_normal():
  request, result = _visual_pair()

  empty_cut = slice_v1_sectioned_tube_plane(
    request,
    result,
    plane_origin_m=(10.0, 0.0, 0.0),
    plane_normal=(1.0, 0.0, 0.0),
    radial_segments=8,
  )
  assert empty_cut.polylines_m == ()
  assert empty_cut.channel_values_by_polyline == {
    'mixing_weight': (),
    'temperature': (),
    'custom_marker': (),
  }
  assert empty_cut.channel_units == {'mixing_weight': '1'}

  with pytest.raises(ValueError, match='positive length'):
    slice_v1_sectioned_tube_plane(
      request,
      result,
      plane_origin_m=(0.5, 0.0, 0.0),
      plane_normal=(0.0, 0.0, 0.0),
    )
  ####
####


def test_v1_tube_plane_slice_rejects_boolean_plane_coordinates():
  request, result = _visual_pair()
  vectors = (
    ('plane_origin_m', (True, 0.0, 0.0)),
    ('plane_normal', (True, 0.0, 0.0)),
  )
  valid_cut = slice_v1_sectioned_tube_plane(
    request,
    result,
    plane_origin_m=(0.0, 0.0, 0.0),
    plane_normal=(1.0, 0.0, 0.0),
    radial_segments=8,
  )
  for field, invalid in vectors:
    arguments = {
      'plane_origin_m': (0.0, 0.0, 0.0),
      'plane_normal': (1.0, 0.0, 0.0),
    }
    arguments[field] = invalid
    with pytest.raises(ValueError, match='boolean'):
      slice_v1_sectioned_tube_plane(request, result, **arguments)
    ####
    with pytest.raises(ValueError, match='boolean'):
      replace(valid_cut, **{field: invalid})
    ####
  ####
####


def test_v1_tube_plane_slice_on_capped_end_returns_only_the_closed_contour():
  request, result = _visual_pair()

  cut = slice_v1_sectioned_tube_plane(
    request,
    result,
    plane_origin_m=result.sections[0].center_m,
    plane_normal=(1.0, 0.0, 0.0),
    radial_segments=16,
  )

  assert len(cut.polylines_m) == 1
  assert len(cut.polylines_m[0]) == 17
  assert cut.polylines_m[0][0] == cut.polylines_m[0][-1]
  assert all(
    point != pytest.approx(result.sections[0].center_m)
    for point in cut.polylines_m[0][:-1]
  )
####


def _signature_pair():
  request = SpectralSignatureRequest(
    direction_frame_id='observer-frame',
    operating_point_id='operating-point-1',
    source_to_observer_directions=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    wavelengths_m=(2.0e-6, 4.0e-6, 8.0e-6),
    allow_partial_results=True,
  )
  result = SpectralSignatureResult(
    metadata=_metadata(SPECTRAL_RADIANT_INTENSITY_CAPABILITY, request, 'observer-frame'),
    spectral_radiant_intensity=((1.0, 2.0, 3.0), (0.0, 0.0, 0.0)),
    validity_mask=((True, True, True), (False, False, False)),
    direction_status=(
      SampleStatus(code=SampleStatusCode.OK),
      SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY),
    ),
    absolute_standard_uncertainty=((0.1, 0.2, 0.3), (0.0, 0.0, 0.0)),
  )
  return request, result
####


def test_v1_signature_visualization_binds_request_axes_and_masks_invalid_values():
  request, result = _signature_pair()

  grid = visualize_spectral_signature(request, result)
  dispatched = extract_v1_visualization_data(request, result)

  assert grid.wavelengths_m == request.wavelengths_m
  assert grid.directions == request.source_to_observer_directions
  assert grid.radiant_intensity_W_sr_m == ((1.0, 2.0, 3.0), (None, None, None))
  assert grid.absolute_standard_uncertainty == ((0.1, 0.2, 0.3), (None, None, None))
  assert grid.direction_status == result.direction_status
  assert grid.time_s == 3.25
  assert grid.source_context.request == request
  assert type(dispatched) is type(grid)
####


def test_v1_signature_direction_and_wavelength_views_keep_masks_and_uncertainty():
  request, result = _signature_pair()
  grid = visualize_spectral_signature(request, result)

  spectrum = project_v1_signature_direction_spectrum(grid, direction_index=1)
  angular_slice = project_v1_signature_wavelength_direction_slice(
    grid, wavelength_index=1,
  )

  assert spectrum.direction == request.source_to_observer_directions[1]
  assert spectrum.wavelengths_m == request.wavelengths_m
  assert spectrum.radiant_intensity_W_sr_m == (None, None, None)
  assert spectrum.validity_mask == (False, False, False)
  assert spectrum.absolute_standard_uncertainty_W_sr_m == (None, None, None)
  assert spectrum.direction_status.code is SampleStatusCode.OUTSIDE_APPLICABILITY
  assert angular_slice.wavelength_m == request.wavelengths_m[1]
  assert angular_slice.directions == request.source_to_observer_directions
  assert angular_slice.radiant_intensity_W_sr_m == (2.0, None)
  assert angular_slice.validity_mask == (True, False)
  assert angular_slice.absolute_standard_uncertainty_W_sr_m == (0.2, None)
  assert angular_slice.direction_status == result.direction_status
  assert angular_slice.source_context.request_digest_sha256 == result.metadata.request_digest_sha256
  assert spectrum.source_context.request == request
  assert angular_slice.source_context.request == request
####


def test_v1_signature_views_reject_out_of_range_or_non_integer_selection():
  request, result = _signature_pair()
  grid = visualize_spectral_signature(request, result)

  with pytest.raises(IndexError, match='direction_index out of range'):
    project_v1_signature_direction_spectrum(grid, direction_index=2)
  ####
  with pytest.raises(IndexError, match='wavelength_index out of range'):
    project_v1_signature_wavelength_direction_slice(grid, wavelength_index=3)
  ####
  with pytest.raises(TypeError, match='direction_index must be an integer'):
    project_v1_signature_direction_spectrum(grid, direction_index=True)
  ####
####


def test_v1_signature_derived_views_reject_detached_selection_and_samples():
  request, result = _signature_pair()
  grid = visualize_spectral_signature(request, result)
  spectrum = project_v1_signature_direction_spectrum(grid, direction_index=1)
  wavelength_slice = project_v1_signature_wavelength_direction_slice(
    grid, wavelength_index=1,
  )

  with pytest.raises(ValueError, match='selection must match its exact request axes'):
    replace(spectrum, direction_index=0)
  ####
  with pytest.raises(ValueError, match='selection must match its exact request axes'):
    replace(wavelength_slice, wavelength_index=0)
  ####
  with pytest.raises(ValueError, match='selection must match its exact request axes'):
    replace(wavelength_slice, directions=((0.0, 0.0, 1.0), (1.0, 0.0, 0.0)))
  ####
  with pytest.raises(ValueError, match='valid Signature projection values'):
    replace(spectrum, radiant_intensity_W_sr_m=(1.0, -1.0, 3.0))
  ####
####


def test_v1_signature_views_reject_boolean_axes_even_when_equal_to_numeric_values():
  request, result = _signature_pair()
  grid = visualize_spectral_signature(request, result)
  spectrum = project_v1_signature_direction_spectrum(grid, direction_index=0)

  with pytest.raises(ValueError, match='axes must not contain boolean values'):
    replace(grid, directions=((True, 0.0, 0.0), request.source_to_observer_directions[1]))
  ####
  with pytest.raises(ValueError, match='axes must not contain boolean values'):
    replace(spectrum, direction=(True, 0.0, 0.0))
  ####

  unit_wavelength_request = SpectralSignatureRequest(
    direction_frame_id='observer-frame',
    source_to_observer_directions=((1.0, 0.0, 0.0),),
    wavelengths_m=(1.0,),
  )
  unit_wavelength_result = SpectralSignatureResult(
    metadata=_metadata(
      SPECTRAL_RADIANT_INTENSITY_CAPABILITY,
      unit_wavelength_request,
      'observer-frame',
    ),
    spectral_radiant_intensity=((1.0,),),
    validity_mask=((True,),),
    direction_status=(SampleStatus(code=SampleStatusCode.OK),),
  )
  unit_wavelength_grid = visualize_spectral_signature(
    unit_wavelength_request,
    unit_wavelength_result,
  )
  wavelength_slice = project_v1_signature_wavelength_direction_slice(
    unit_wavelength_grid,
    wavelength_index=0,
  )
  with pytest.raises(ValueError, match='axes must not contain boolean values'):
    replace(wavelength_slice, wavelength_m=True)
  ####
####


def test_v1_visualization_source_context_rejects_changed_digest_or_capability():
  request, result = _signature_pair()
  grid = visualize_spectral_signature(request, result)

  with pytest.raises(ValueError, match='request digest'):
    replace(grid.source_context, request_digest_sha256='f' * 64)
  ####
  with pytest.raises(ValueError, match='capability must match'):
    replace(grid.source_context, capability_id='plume.visual.sectioned-tube@1')
  ####
####


def test_v1_signature_view_rejects_axes_or_samples_detached_from_source_request():
  request, result = _signature_pair()
  grid = visualize_spectral_signature(request, result)

  with pytest.raises(ValueError, match='axes must match the exact source request'):
    replace(grid, wavelengths_m=(2.0e-6, 5.0e-6, 8.0e-6))
  ####
  with pytest.raises(ValueError, match='arrays must match the exact request axes'):
    replace(grid, radiant_intensity_W_sr_m=((1.0, 2.0), (None, None)))
  ####
  with pytest.raises(ValueError, match='invalid Signature visualization samples must remain masked'):
    replace(
      grid,
      radiant_intensity_W_sr_m=((1.0, 2.0, 3.0), (0.0, None, None)),
    )
  ####
  with pytest.raises(ValueError, match='statuses must use the contract type'):
    replace(grid, direction_status=(None, *grid.direction_status[1:]))
  ####
####


def _ray_pair():
  request = SpectralRayTransferRequest(
    ray_frame_id='sensor-frame',
    ray_origins_m=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
    ray_directions=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    ray_t_min_m=(0.0, 0.5),
    ray_t_max_m=(10.0, 20.0),
    wavelengths_m=(3.0e-6, 6.0e-6),
    quality_profile='high-detail',
    allow_partial_results=True,
  )
  result = SpectralRayTransferResult(
    metadata=_metadata(SPECTRAL_RAY_TRANSFER_CAPABILITY, request, 'sensor-frame'),
    source_spectral_radiance=((4.0, 5.0), (0.0, 0.0)),
    background_transmittance=((0.8, 0.7), (1.0, 1.0)),
    validity_mask=((True, True), (False, False)),
    ray_status=(
      SampleStatus(code=SampleStatusCode.OK),
      SampleStatus(code=SampleStatusCode.BACKEND_FAILURE),
    ),
    hit_mask=(True, False),
    optical_depth=((0.2, 0.3), (0.0, 0.0)),
    plume_intersection_t_m=((1.0, 4.0), None),
  )
  return request, result
####


def test_v1_ray_visualization_keeps_ray_contract_fields_separate_and_masked():
  request, result = _ray_pair()

  data = visualize_spectral_ray_transfer(request, result)
  first, failed = data.lines

  assert data.frame_id == 'sensor-frame'
  assert first.ray_index == 0
  assert first.interval_m == (0.0, 10.0)
  assert first.hit is True
  assert first.plume_intersection_t_m == (1.0, 4.0)
  assert first.source_spectral_radiance_W_m2_sr_m == (4.0, 5.0)
  assert first.background_transmittance == (0.8, 0.7)
  assert first.optical_depth == (0.2, 0.3)
  assert failed.source_spectral_radiance_W_m2_sr_m == (None, None)
  assert failed.background_transmittance == (None, None)
  assert failed.optical_depth == (None, None)
  assert failed.hit is False
  assert failed.status.code is SampleStatusCode.BACKEND_FAILURE
  assert data.source_context.request == request
####


def test_v1_ray_transfer_wavelength_view_preserves_ray_geometry_and_masks():
  request, result = _ray_pair()
  visualization = visualize_spectral_ray_transfer(request, result)
  selected = project_v1_ray_transfer_wavelength_slice(
    visualization, wavelength_index=1,
  )
  first, failed = selected.lines

  assert selected.wavelength_m == request.wavelengths_m[1]
  assert first.origin_m == request.ray_origins_m[0]
  assert first.direction == request.ray_directions[0]
  assert first.interval_m == (0.0, 10.0)
  assert first.source_spectral_radiance_W_m2_sr_m == 5.0
  assert first.background_transmittance == 0.7
  assert first.optical_depth == 0.3
  assert first.valid is True
  assert first.hit is True
  assert first.plume_intersection_t_m == (1.0, 4.0)
  assert failed.source_spectral_radiance_W_m2_sr_m is None
  assert failed.background_transmittance is None
  assert failed.optical_depth is None
  assert failed.valid is False
  assert failed.hit is False
  assert failed.status.code is SampleStatusCode.BACKEND_FAILURE
  assert selected.source_context.request_digest_sha256 == result.metadata.request_digest_sha256
  assert selected.source_context.request == request
####


def test_v1_ray_transfer_wavelength_view_rejects_missing_wavelength_index():
  request, result = _ray_pair()
  visualization = visualize_spectral_ray_transfer(request, result)

  with pytest.raises(IndexError, match='wavelength_index out of range'):
    project_v1_ray_transfer_wavelength_slice(visualization, wavelength_index=2)
  ####
####


def test_v1_ray_wavelength_slice_rejects_detached_request_fields():
  request, result = _ray_pair()
  visualization = visualize_spectral_ray_transfer(request, result)
  selected = project_v1_ray_transfer_wavelength_slice(visualization, wavelength_index=1)
  first, second = selected.lines

  with pytest.raises(ValueError, match='exact request'):
    replace(selected, wavelength_index=0)
  ####
  with pytest.raises(ValueError, match='geometry must match the exact request'):
    replace(selected, lines=(replace(first, origin_m=(0.25, 0.0, 0.0)), second))
  ####
  with pytest.raises(ValueError, match='transfer value bounds'):
    replace(selected, lines=(replace(first, background_transmittance=1.1), second))
  ####
####


def test_v1_ray_visualization_rejects_a_result_from_another_request():
  request, result = _ray_pair()
  altered = request.model_copy(update={'ray_t_max_m': (11.0, 20.0)})

  with pytest.raises(ValueError, match='request digest'):
    visualize_spectral_ray_transfer(altered, result)
  ####
####


def test_v1_ray_views_reject_intersection_evidence_outside_the_requested_interval():
  request, result = _ray_pair()
  out_of_range_result = SpectralRayTransferResult.model_validate({
    **result.model_dump(mode='python'),
    'plume_intersection_t_m': ((1.0, 11.0), None),
  })

  with pytest.raises(ValueError, match='within the requested ray interval'):
    visualize_spectral_ray_transfer(request, out_of_range_result)
  ####

  visualization = visualize_spectral_ray_transfer(request, result)
  selected = project_v1_ray_transfer_wavelength_slice(visualization, wavelength_index=1)
  first, second = selected.lines
  with pytest.raises(ValueError, match='inside the exact request interval'):
    replace(
      selected,
      lines=(replace(first, plume_intersection_t_m=(9.0, 11.0)), second),
    )
  ####
####


def test_v1_ray_view_rejects_geometry_detached_from_source_request():
  request, result = _ray_pair()
  visualization = visualize_spectral_ray_transfer(request, result)
  first, second = visualization.lines

  with pytest.raises(ValueError, match='geometry and axes must match the exact request'):
    replace(visualization, lines=(replace(first, origin_m=(0.25, 0.0, 0.0)), second))
  ####
####


def test_v1_ray_views_reject_boolean_numeric_aliases_in_request_bound_fields():
  request, result = _ray_pair()
  visualization = visualize_spectral_ray_transfer(request, result)
  first, second = visualization.lines

  with pytest.raises(ValueError, match='axes and indices must not contain boolean values'):
    replace(visualization, lines=(replace(first, ray_index=False), second))
  ####
  with pytest.raises(ValueError, match='axes and indices must not contain boolean values'):
    replace(visualization, lines=(first, replace(second, origin_m=(True, 0.0, 0.0))))
  ####
  with pytest.raises(ValueError, match='intersection values must not be booleans'):
    replace(
      visualization,
      lines=(replace(first, plume_intersection_t_m=(True, 4.0)), second),
    )
  ####

  selected = project_v1_ray_transfer_wavelength_slice(
    visualization,
    wavelength_index=0,
  )
  selected_first, selected_second = selected.lines
  with pytest.raises(ValueError, match='geometry and indices must not contain boolean values'):
    replace(
      selected,
      lines=(selected_first, replace(selected_second, ray_index=True)),
    )
  ####
####
