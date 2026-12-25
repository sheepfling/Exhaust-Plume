from __future__ import annotations

from dataclasses import replace
from exhaust_plume.api import AxisScale
from exhaust_plume.api import VISUAL_SECTIONED_TUBE_V1
from exhaust_plume.products import resolve_interactive_spec_export
from exhaust_plume.products.workflow_gallery import GalleryArtifact
from exhaust_plume.products.workflow_gallery import _wavelength_cell_edges
from exhaust_plume.products.workflow_gallery import _wavelength_matrix_image
from exhaust_plume.products.workflow_gallery import verify_gallery_artifacts
import csv
import hashlib
import numpy as np
import json
import os
from pathlib import Path
from uuid import uuid4

import pytest

from exhaust_plume.api import (
  ENGINEERING_FLUX_SECTION_V1,
  OPTICAL_SPECTRAL_RAY_TRANSFER_V1,
  SIGNATURE_SPECTRAL_RADIANT_INTENSITY_V1,
  Applicability,
  FidelityClaim,
  FrameRef,
  InvalidSamplePolicy,
  ItemStatus,
  ModelFidelity,
  PlumeFluxSection,
  PlumeFluxSectionResult,
  Pose3,
  Provenance,
  ResultEnvelope,
  ResultStatus,
  SpectralRadiantIntensityPayload,
  SpectralRadiantIntensityResult,
  SpectralRayTransferPayload,
  SpectralRayTransferResult,
  ValidationLevel,
  ViewSelection,
  VisualizationSpec,
  project_plume_flux_view,
  project_sectioned_tube_view,
  project_spectral_radiant_intensity_view,
  project_spectral_ray_transfer_view,
)
from exhaust_plume.products import (
  CapabilityGalleryViewSpec,
  compare_product_results,
  render_product_comparison,
  render_product_gallery,
  render_projected_area_gallery,
  render_spatial_support_gallery,
  write_product_comparison_report,
  write_interactive_product_gallery,
)
from exhaust_plume.contracts import (
  ApplicabilityReport as CanonicalApplicabilityReport,
  ApplicabilityStatus as CanonicalApplicabilityStatus,
  CanonicalVisualizationSourceContext,
  CanonicalProjectedAreaData,
  CanonicalSpatialSupportData,
  ConsistencyLevel,
  Derivation,
  GeometryClaim,
  Pose as CanonicalPose,
  ProductClaims,
  ProjectedAreaCapability,
  RadiationClaim,
  ResultMetadata as CanonicalResultMetadata,
  ResultProvenance as CanonicalResultProvenance,
  SnapshotMetadata as CanonicalSnapshotMetadata,
  SPATIAL_PROJECTED_AREA_CAPABILITY,
  SPATIAL_SUPPORT_CAPABILITY,
  SpatialSupport,
  TimeModel,
)

ROOT = Path(__file__).resolve().parents[3]


def _frame() -> FrameRef:
  return FrameRef(
    frame_id='aircraft-body',
    parent_frame_id=None,
    pose_parent_from_frame=Pose3(
      translation_m=(0.0, 0.0, 0.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
  )
####


def _envelope(capability_id: str) -> ResultEnvelope:
  return ResultEnvelope(
    capability_id=capability_id,
    schema_version='1.0.0',
    provider_id=uuid4(),
    session_id=uuid4(),
    snapshot_id=uuid4(),
    content_sha256='1' * 64,
    requested_time_s=0.0,
    actual_time_s=0.0,
    frame=_frame(),
    status=ResultStatus.OK,
    fidelity=FidelityClaim(
      model_fidelity=ModelFidelity.PRESCRIBED,
      validation_level=ValidationLevel.VERIFIED,
    ),
    applicability=Applicability(supported=True),
    provenance=Provenance(
      model_id='gallery-test',
      model_version='1.0.0',
      code_revision='test',
      configuration_sha256='2' * 64,
    ),
  )
####


def _visual_result():
  fixture_path = ROOT / 'tests' / 'fixtures' / 'sectioned_tube_washed_v1.json'
  from exhaust_plume.api import SectionedTubeResult
  return SectionedTubeResult.model_validate_json(fixture_path.read_text(encoding='utf-8'))
####


def _signature_result() -> SpectralRadiantIntensityResult:
  return SpectralRadiantIntensityResult(
    envelope=_envelope(SIGNATURE_SPECTRAL_RADIANT_INTENSITY_V1),
    payload=SpectralRadiantIntensityPayload(
      directions=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
      wavelengths_m=(3.0e-6, 5.0e-6),
      radiant_intensity_W_sr_m=((1.0, None), (0.5, 0.25), (0.2, 0.4)),
      validity_mask=((True, False), (True, True), (True, True)),
      uncertainty={'source': 'synthetic'},
    ),
  )
####


def _ray_result() -> SpectralRayTransferResult:
  return SpectralRayTransferResult(
    envelope=_envelope(OPTICAL_SPECTRAL_RAY_TRANSFER_V1),
    payload=SpectralRayTransferPayload(
      ray_ids=('ray-1', 'ray-2'),
      origins_m=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
      directions=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
      wavelengths_m=(3.0e-6, 5.0e-6),
      source_radiance_W_m2_sr_m=((1.0, None), (0.0, 2.0)),
      background_transmittance=((0.8, None), (1.0, 0.5)),
      validity_mask=((True, False), (True, True)),
      item_status=(ItemStatus.OK, ItemStatus.OK),
    ),
  )
####


def _flux_result() -> PlumeFluxSectionResult:
  return PlumeFluxSectionResult(
    envelope=_envelope(ENGINEERING_FLUX_SECTION_V1),
    payload=PlumeFluxSection(
      time_s=4.0,
      frame=_frame(),
      section_pose=Pose3(
        translation_m=(1.0, 2.0, 3.0),
        rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
      ),
      normal=(1.0, 0.0, 0.0),
      area_m2=0.2,
      mass_flow_kgps=1.5,
      momentum_flux_N=(60.0, 2.0, 3.0),
      total_energy_flow_W=8.0e5,
      species_mass_flows_kgps=(
        {'species_id': 'exhaust', 'mass_flow_kgps': 1.5},
        {'species_id': 'air', 'mass_flow_kgps': 0.2},
      ),
      pressure_Pa=101325.0,
      ambient_pressure_Pa=101325.0,
      pressure_match_relative_residual=0.0,
      cross_section_second_moment_m2=((0.01, 0.0), (0.0, 0.02)),
      provenance=Provenance(
        model_id='gallery-test',
        model_version='1.0.0',
        code_revision='test',
        configuration_sha256='3' * 64,
      ),
      applicability=Applicability(supported=True),
    ),
  )
####


def _support_source_context(
  capability=SPATIAL_SUPPORT_CAPABILITY,
) -> CanonicalVisualizationSourceContext:
  return CanonicalVisualizationSourceContext(
    metadata=CanonicalResultMetadata(
      capability=capability,
      result_id='support-result-1',
      request_digest_sha256='request-support',
      snapshot=CanonicalSnapshotMetadata(
        snapshot_id='support-snapshot-1',
        session_id='support-session-1',
        time_s=12.5,
        source_pose=CanonicalPose(
          frame_id='world',
          translation_m=(0.0, 0.0, 0.0),
          rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
        ),
        dynamic_state_digest_sha256='dynamic-support',
        ambient_state_digest_sha256='ambient-support',
        provider_state_digest_sha256='provider-support',
      ),
      output_frame_id='plume-local-frame-7',
      claims=ProductClaims(
        geometry=GeometryClaim.CONSERVATIVE,
        radiation=RadiationClaim.NOT_APPLICABLE,
        time_model=TimeModel.STEADY,
        derivation=Derivation.NATIVE,
        consistency=ConsistencyLevel.INDEPENDENT,
      ),
      applicability=CanonicalApplicabilityReport(status=CanonicalApplicabilityStatus.INSIDE),
      provenance=CanonicalResultProvenance(
        model_lineage_id='support-lineage-1',
        provider_id='support-provider',
        provider_version='1.2.3',
        configuration_digest_sha256='configuration-support',
      ),
    ),
  )
####


def test_product_projections_resolve_linked_selections() -> None:
  visual = _visual_result()
  visual_spec = VisualizationSpec.for_result(
    visual,
    view_kind='visual.station-inspector',
    selection=ViewSelection(station_index=2, channel_id='temperature', component_index=0),
  )
  visual_view = project_sectioned_tube_view(visual, visual_spec)
  assert visual_view.station_index == 2
  assert visual_view.selected_channel is not None
  assert visual_view.selected_channel.channel_id == 'temperature'

  signature = _signature_result()
  signature_view = project_spectral_radiant_intensity_view(
    signature,
    VisualizationSpec.for_result(
      signature,
      view_kind='signature.direction-spectrum',
      selection=ViewSelection(direction_index=1, wavelength_index=0),
    ),
  )
  assert signature_view.selected_direction == (0.0, 1.0, 0.0)
  assert signature_view.selected_wavelength_m == 3.0e-6

  ray = _ray_result()
  ray_view = project_spectral_ray_transfer_view(
    ray,
    VisualizationSpec.for_result(
      ray,
      view_kind='ray-transfer.ray-inspector',
      selection=ViewSelection(ray_id='ray-2', wavelength_index=1),
      ray_display_length_m=4.0,
    ),
  )
  assert ray_view.selected_line.ray_id == 'ray-2'
  assert ray_view.selected_wavelength_m == 5.0e-6

  flux = _flux_result()
  flux_view = project_plume_flux_view(
    flux,
    VisualizationSpec.for_result(
      flux,
      view_kind='flux.section-inspector',
      selection=ViewSelection(component_index=1),
    ),
  )
  assert flux_view.selected_species == ('air', 0.2)
####


@pytest.mark.parametrize(
  'result_factory',
  (_visual_result, _signature_result, _ray_result, _flux_result),
)
def test_static_gallery_dispatches_all_standard_results(result_factory, tmp_path: Path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig')
  import matplotlib
  matplotlib.use('Agg')

  result = result_factory()
  output = tmp_path / result.envelope.capability_id.replace('.', '_')
  manifest = render_product_gallery(result, output)
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))

  assert manifest.manifest_path == output / 'gallery_manifest.json'
  assert payload['view_spec_digest_sha256'] == manifest.view_spec.digest_sha256()
  assert payload['source']['content_sha256'] == result.envelope.content_sha256
  assert payload['source']['fidelity']['validation_level'] == 'VERIFIED'
  assert payload['artifacts']
  assert all((output / artifact['path']).exists() for artifact in payload['artifacts'])
  assert set(payload['artifact_sha256']) == {artifact['path'] for artifact in payload['artifacts']}
  assert verify_gallery_artifacts(manifest) == ()
  spec_payload = json.loads((output / 'visualization_spec.json').read_text(encoding='utf-8'))
  assert spec_payload['view_spec_digest_sha256'] == manifest.view_spec.digest_sha256()
  assert spec_payload['source']['content_sha256'] == result.envelope.content_sha256
  changed = manifest.artifacts[0].path
  (output / changed).write_text('modified', encoding='utf-8')
  assert verify_gallery_artifacts(manifest) == (changed,)
  (output / changed).unlink()
  assert verify_gallery_artifacts(manifest) == (changed,)
####


def test_gallery_reject_policy_never_converts_invalid_samples_to_zero(tmp_path: Path) -> None:
  result = _signature_result()
  spec = VisualizationSpec.for_result(
    result,
    view_kind='signature.gallery',
    invalid_sample_policy=InvalidSamplePolicy.REJECT,
  )
  with pytest.raises(ValueError, match='invalid sample'):
    render_product_gallery(result, tmp_path, spec=spec)
  ####
####


def test_signature_gallery_renders_only_declared_aligned_numeric_uncertainty(tmp_path: Path) -> None:
  result = _signature_result()
  result = result.model_copy(update={
    'payload': result.payload.model_copy(update={
      'uncertainty': {
        'source': 'synthetic',
        'absolute_standard_uncertainty_W_sr_m': (
          (0.1, None),
          (0.05, 0.02),
          (0.01, 0.03),
        ),
      },
    }),
  })
  manifest = render_product_gallery(result, tmp_path)
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))

  uncertainty_artifacts = {
    artifact['view_id']: artifact['path']
    for artifact in payload['artifacts']
  }
  assert uncertainty_artifacts['signature.uncertainty-heatmap'] == (
    'signature_uncertainty_heatmap.png'
  )
  assert (tmp_path / 'signature_uncertainty_heatmap.png').exists()
  assert payload['product_metadata']['numeric_uncertainty_declared'] is True
####


def test_signature_gallery_rejects_misaligned_numeric_uncertainty(tmp_path: Path) -> None:
  result = _signature_result()
  result = result.model_copy(update={
    'payload': result.payload.model_copy(update={
      'uncertainty': {
        'absolute_standard_uncertainty_W_sr_m': (
          (0.1, 0.2),
          (0.05, 0.02),
          (0.01, 0.03),
        ),
      },
    }),
  })
  with pytest.raises(ValueError, match='invalid'):
    render_product_gallery(result, tmp_path)
  ####
####


def test_ray_gallery_manifest_records_non_inference_guardrails(tmp_path: Path) -> None:
  result = _ray_result()
  manifest = render_product_gallery(result, tmp_path)
  assert any('hit_miss_intersections' in guardrail for guardrail in manifest.guardrails)
  assert all('hit' not in artifact.view_id for artifact in manifest.artifacts)
####


@pytest.mark.parametrize(
  'result_factory',
  (_visual_result, _signature_result, _ray_result, _flux_result),
)
def test_interactive_gallery_embeds_linked_state_without_network_dependencies(result_factory, tmp_path: Path) -> None:
  result = result_factory()
  output = write_interactive_product_gallery(result, tmp_path / 'linked.html')
  html = output.read_text(encoding='utf-8')

  assert '<svg id="plot"' in html
  assert 'Export current view state' in html
  assert result.envelope.content_sha256 in html
  assert 'fetch(' not in html
####


def test_interactive_ray_gallery_shows_all_orthographic_projections(tmp_path: Path) -> None:
  output = write_interactive_product_gallery(_ray_result(), tmp_path / 'rays.html')
  html = output.read_text(encoding='utf-8')

  assert 'ray direction projection (XY)' in html
  assert 'ray direction projection (XZ)' in html
  assert 'ray direction projection (YZ)' in html
  assert "addControl('ray','ray'" in html
  assert 'ray_display_length_m' in html
  assert 'fetch(' not in html
####


def test_comparison_report_preserves_lineage_masks_and_diagnostic_guardrails(tmp_path: Path) -> None:
  left = _signature_result()
  right = left.model_copy(update={
    'envelope': left.envelope.model_copy(update={
      'provider_id': uuid4(),
      'content_sha256': '4' * 64,
    }),
    'payload': left.payload.model_copy(update={
      'radiant_intensity_W_sr_m': ((2.0, None), (0.5, 0.25), (0.2, 0.4)),
    }),
  })
  report = compare_product_results(left, right)
  assert report.status == 'computed-diagnostic'
  assert report.left_source['content_sha256'] == '1' * 64
  assert report.right_source['content_sha256'] == '4' * 64
  assert report.validity['left_invalid_sample_count'] == 1
  assert report.metrics['absolute_radiant_intensity_delta_W_sr_m']['rmse'] == pytest.approx((1.0 / 5.0) ** 0.5)
  assert any('not_validation_evidence' in guardrail for guardrail in report.guardrails)

  path = write_product_comparison_report(report, tmp_path / 'comparison.json')
  payload = json.loads(path.read_text(encoding='utf-8'))
  assert payload['schema'] == 'plume.visualization.comparison@1'
  assert payload['right_source']['content_sha256'] == '4' * 64
####


@pytest.mark.parametrize(
  'result_factory',
  (_visual_result, _signature_result, _ray_result, _flux_result),
)
def test_comparison_report_dispatches_all_standard_products(result_factory) -> None:
  result = result_factory()
  report = compare_product_results(result, result)
  assert report.status == 'computed-diagnostic'
  assert report.left_source['capability_id'] == result.envelope.capability_id
  assert report.right_view_spec.digest_sha256() == report.left_view_spec.digest_sha256()
####


def test_comparison_renderer_emits_overlay_and_report(tmp_path: Path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig-comparison')
  import matplotlib
  matplotlib.use('Agg')
  left = _signature_result()
  right = left.model_copy(update={
    'envelope': left.envelope.model_copy(update={'content_sha256': '5' * 64}),
  })
  artifacts = render_product_comparison(left, right, tmp_path / 'comparison')
  assert artifacts.image_path.exists()
  assert artifacts.report_path.exists()
  assert artifacts.report.status == 'computed-diagnostic'
####


def test_spatial_support_gallery_dispatches_exact_aabb_projections(tmp_path: Path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig-spatial-support')
  import matplotlib
  matplotlib.use('Agg')
  data = CanonicalSpatialSupportData(
    support=SpatialSupport(
      plume_frame_aabb_min_m=(0.25, -0.8, 0.0),
      plume_frame_aabb_max_m=(2.5, 0.8, 0.0),
      characteristic_extent_m=2.25,
      support_definition='finite union of declared x-r zones',
      is_conservative=True,
    ),
  )

  manifest = render_product_gallery(data, tmp_path / 'spatial-support')
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))
  artifacts = {artifact['view_id']: artifact['path'] for artifact in payload['artifacts']}

  assert manifest.product == 'spatial-support'
  assert isinstance(manifest.view_spec, CapabilityGalleryViewSpec)
  assert manifest.view_spec.projections == ('XY', 'XZ', 'YZ')
  assert payload['view_spec_digest_sha256'] == manifest.view_spec.digest_sha256()
  assert payload['source']['content_sha256'] == manifest.view_spec.content_sha256
  assert payload['source']['provider_id'] is None
  assert payload['source']['provider_provenance_available'] is False
  assert manifest.view_spec.source_context_sha256 is None
  assert payload['product_metadata']['plume_frame_aabb_min_m'] == [0.25, -0.8, 0.0]
  assert payload['product_metadata']['plume_frame_aabb_max_m'] == [2.5, 0.8, 0.0]
  assert artifacts['spatial-support.orthographic-aabb'] == 'spatial_support_orthographic_bounds.png'
  assert artifacts['spatial-support.bounds'] == 'spatial_support_bounds.csv'
  assert all((manifest.manifest_path.parent / path).is_file() for path in artifacts.values())
  bounds = (manifest.manifest_path.parent / artifacts['spatial-support.bounds']).read_text(encoding='utf-8')
  assert 'plume-frame x,0.25,2.5' in bounds
  assert 'plume-frame y,-0.80000000000000004,0.80000000000000004' in bounds
  assert any('not_a_plume_surface' in guardrail for guardrail in payload['guardrails'])
  assert any('zero_width_bounds_remain' in guardrail for guardrail in payload['guardrails'])

  changed_data = CanonicalSpatialSupportData(
    support=SpatialSupport(
      plume_frame_aabb_min_m=(0.0, -0.8, 0.0),
      plume_frame_aabb_max_m=(2.5, 0.8, 0.0),
      characteristic_extent_m=2.5,
      support_definition='finite union of declared x-r zones',
      is_conservative=True,
    ),
  )
  with pytest.raises(ValueError, match='exact capability payload'):
    render_spatial_support_gallery(
      changed_data,
      tmp_path / 'mismatched-support',
      spec=manifest.view_spec,
    )
  ####
####


def test_source_bound_support_gallery_keeps_result_and_snapshot_lineage(tmp_path: Path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig-source-bound-support')
  import matplotlib
  matplotlib.use('Agg')
  context = _support_source_context()
  data = CanonicalSpatialSupportData(
    support=SpatialSupport(
      plume_frame_aabb_min_m=(0.0, -0.5, 0.0),
      plume_frame_aabb_max_m=(1.75, 0.5, 0.0),
      characteristic_extent_m=1.75,
      support_definition='finite provider-declared support bounds',
      is_conservative=True,
    ),
    source_context=context,
  )

  manifest = render_product_gallery(data, tmp_path / 'source-bound-support')
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))
  source = payload['source']

  assert source['provider_provenance_available'] is True
  assert source['provider_id'] == 'support-provider'
  assert source['provider_version'] == '1.2.3'
  assert source['snapshot_id'] == 'support-snapshot-1'
  assert source['result_id'] == 'support-result-1'
  assert source['frame_id'] == 'plume-local-frame-7'
  assert source['time_s'] == 12.5
  assert source['provenance_id'] == 'support-lineage-1'
  assert source['result_metadata']['provenance']['provider_id'] == 'support-provider'
  assert manifest.view_spec.axes == (
    'plume-local-frame-7 x [m]',
    'plume-local-frame-7 y [m]',
    'plume-local-frame-7 z [m]',
  )
  assert manifest.view_spec.source_context_sha256 is not None
  assert source['source_context_sha256'] == manifest.view_spec.source_context_sha256
  assert payload['view_spec_digest_sha256'] == manifest.view_spec.digest_sha256()
  assert any('canonical_result_metadata_and_payload_digest' in guardrail for guardrail in payload['guardrails'])

  changed_context = CanonicalVisualizationSourceContext(
    metadata=context.metadata.model_copy(update={'result_id': 'support-result-2'}),
  )
  changed_manifest = render_product_gallery(
    CanonicalSpatialSupportData(support=data.support, source_context=changed_context),
    tmp_path / 'different-source-context',
  )
  assert changed_manifest.view_spec.content_sha256 == manifest.view_spec.content_sha256
  assert changed_manifest.view_spec.source_context_sha256 != manifest.view_spec.source_context_sha256
  assert changed_manifest.view_spec.digest_sha256() != manifest.view_spec.digest_sha256()
####


def test_projected_area_gallery_dispatches_scalars_without_geometry(tmp_path: Path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig-projected-area')
  import matplotlib
  matplotlib.use('Agg')
  data = CanonicalProjectedAreaData(
    projected_area=ProjectedAreaCapability(
      reference_area_m2=0.37,
      closed_zone_count=4,
    ),
  )

  manifest = render_product_gallery(data, tmp_path / 'projected-area')
  bound_data = CanonicalProjectedAreaData(
    projected_area=data.projected_area,
    source_context=_support_source_context(SPATIAL_PROJECTED_AREA_CAPABILITY),
  )
  direct_manifest = render_projected_area_gallery(bound_data, tmp_path / 'projected-area-direct')
  payload = json.loads(manifest.manifest_path.read_text(encoding='utf-8'))
  artifacts = {artifact['view_id']: artifact['path'] for artifact in payload['artifacts']}

  assert manifest.product == 'projected-area'
  assert isinstance(manifest.view_spec, CapabilityGalleryViewSpec)
  assert manifest.view_spec.projections == ()
  assert direct_manifest.view_spec.source_context_sha256 is not None
  direct_payload = json.loads(direct_manifest.manifest_path.read_text(encoding='utf-8'))
  assert direct_payload['source']['provider_provenance_available'] is True
  assert direct_payload['source']['provider_id'] == 'support-provider'
  assert payload['product_metadata']['reference_area_m2'] == 0.37
  assert payload['product_metadata']['closed_zone_count'] == 4
  assert payload['product_metadata']['geometry_inferred'] is False
  assert artifacts['projected-area.numeric-summary'] == 'projected_area_summary.png'
  assert artifacts['projected-area.values'] == 'projected_area_values.csv'
  assert all((manifest.manifest_path.parent / path).is_file() for path in artifacts.values())
  values = (manifest.manifest_path.parent / artifacts['projected-area.values']).read_text(encoding='utf-8')
  assert 'reference_projected_area,0.37,m^2' in values
  assert 'closed_zone_count,4,1' in values
  assert any('no_plume_shape_orientation' in guardrail for guardrail in payload['guardrails'])

  with pytest.raises(TypeError, match='CapabilityGalleryViewSpec'):
    render_product_gallery(data, tmp_path / 'invalid-spec', spec=_signature_result().envelope)
  ####
####


def test_spectral_heatmap_edges_follow_physical_linear_and_log_grids() -> None:
  assert _wavelength_cell_edges((1.0, 2.0, 8.0)) == pytest.approx(
    (0.5, 1.5, 5.0, 11.0)
  )
  assert _wavelength_cell_edges((1.0, 100.0)) == pytest.approx(
    (0.0, 50.5, 149.5)
  )
  assert _wavelength_cell_edges(
    (1.0, 2.0, 8.0),
    AxisScale.LOG10,
  ) == pytest.approx(
    (2.0**-0.5, 2.0**0.5, 4.0, 16.0)
  )
  assert _wavelength_cell_edges((5.0e-6,)) is None
####



class _RecordingHeatmapAxis:
  def pcolormesh(self, x_coordinates, y_coordinates, values, **kwargs):
    self.mesh_call = (
      tuple(x_coordinates),
      tuple(y_coordinates),
      values,
      kwargs,
    )
    return self
  ####

  def scatter(self, x_coordinates, y_coordinates, **kwargs):
    self.scatter_call = (
      tuple(x_coordinates),
      tuple(y_coordinates),
      kwargs['c'],
      kwargs,
    )
    return self
  ####

  def set_xlim(self, *limits):
    self.x_limits = limits
  ####

  def set_ylim(self, *limits):
    self.y_limits = limits
  ####
####



def test_spectral_heatmap_uses_nonuniform_wavelength_coordinates() -> None:
  wavelengths = (3.0e-6, 5.0e-6, 11.0e-6)
  axis = _RecordingHeatmapAxis()
  _wavelength_matrix_image(
    axis,
    wavelengths,
    ((1.0, 2.0, 3.0), (4.0, 5.0, 6.0)),
    color_map='viridis',
    scale=AxisScale.LINEAR,
  )
  assert axis.mesh_call[0] == pytest.approx(
    (2.0e-6, 4.0e-6, 8.0e-6, 14.0e-6)
  )
####



def test_single_wavelength_heatmap_renders_samples_without_a_bin_interval() -> None:
  wavelength = 5.0e-6
  axis = _RecordingHeatmapAxis()
  _wavelength_matrix_image(
    axis,
    (wavelength,),
    ((1.0,), (None,)),
    color_map='viridis',
    scale=AxisScale.LINEAR,
  )
  assert axis.scatter_call[0] == (wavelength, wavelength)
  assert axis.scatter_call[1] == (0.0, 1.0)
  assert np.ma.is_masked(axis.scatter_call[2][1])
  assert axis.x_limits[0] < wavelength < axis.x_limits[1]
####



@pytest.mark.parametrize(
  ('result_factory', 'view_kind', 'selection', 'projector'),
  (
    (
      _visual_result,
      'visual.station-inspector',
      ViewSelection(direction_index=0),
      project_sectioned_tube_view,
    ),
    (
      _signature_result,
      'signature.direction-spectrum',
      ViewSelection(station_index=0),
      project_spectral_radiant_intensity_view,
    ),
    (
      _ray_result,
      'ray-transfer.ray-inspector',
      ViewSelection(direction_index=0),
      project_spectral_ray_transfer_view,
    ),
    (
      _flux_result,
      'flux.section-inspector',
      ViewSelection(ray_id='ray-1'),
      project_plume_flux_view,
    ),
  ),
)
def test_product_projections_reject_selection_fields_from_other_families(
  result_factory,
  view_kind: str,
  selection: ViewSelection,
  projector,
) -> None:
  result = result_factory()
  spec = VisualizationSpec.for_result(
    result,
    view_kind=view_kind,
    selection=selection,
  )

  with pytest.raises(ValueError, match='does not support selection field'):
    projector(result, spec)
  ####
####



def test_gallery_verification_rejects_paths_outside_manifest_directory(tmp_path: Path) -> None:
  result = _signature_result()
  manifest = render_product_gallery(result, tmp_path / 'gallery')
  outside = tmp_path / 'outside'
  outside.write_text('outside', encoding='utf-8')
  unsafe = replace(
    manifest,
    artifacts=(GalleryArtifact('unsafe', '../outside', 'text/plain'),),
    artifact_sha256={'../outside': '0' * 64},
  )
  assert verify_gallery_artifacts(unsafe) == ('../outside',)
  assert verify_gallery_artifacts(replace(manifest, artifact_sha256={}))
####



def test_gallery_verification_reports_noncanonical_and_unresolvable_paths(tmp_path: Path) -> None:
  manifest = render_product_gallery(_signature_result(), tmp_path / 'gallery')
  root = manifest.manifest_path.parent
  (root / 'loop').symlink_to('loop')
  (root / 'valid').write_bytes(b'valid')
  digest = hashlib.sha256(b'valid').hexdigest()
  paths = ('./valid', 'folder/../valid', 'loop', 'C:valid', 'folder\\valid', 'bad\nname')
  invalid = replace(
    manifest,
    artifacts=tuple(GalleryArtifact('test', path, 'text/plain') for path in paths),
    artifact_sha256=dict.fromkeys(paths, digest),
  )
  assert verify_gallery_artifacts(invalid) == paths
####



def test_flux_gallery_renders_only_declared_numeric_standard_uncertainty(
  tmp_path: Path,
) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig-flux-uncertainty')
  import matplotlib
  matplotlib.use('Agg')

  base = _flux_result()
  payload = base.payload.model_copy(update={
    'uncertainty': {
      'schema': 'plume.engineering.flux-section.uncertainty@1',
      'absolute_standard_uncertainty': {
        'mass_flow_kgps': 0.05,
        'pressure_Pa': 120.0,
        'species_mass_flows_kgps': {'exhaust': 0.025},
      },
    },
  })
  result = PlumeFluxSectionResult(envelope=base.envelope, payload=payload)
  output = tmp_path / 'flux-uncertainty'
  manifest = render_product_gallery(result, output)

  assert manifest.product_metadata['numeric_uncertainty_declared'] is True
  assert manifest.product_metadata['numeric_uncertainty_schema'] == (
    'plume.engineering.flux-section.uncertainty@1'
  )
  assert (output / 'flux_scalars.png').is_file()
  assert (output / 'flux_cross_section.png').is_file()
  with (output / 'flux_values.csv').open(
    encoding='utf-8', newline=''
  ) as stream:
    rows = {
      (row['quantity'], row['component']): row
      for row in csv.DictReader(stream)
    }
  ####
  assert rows[('mass_flow', '')]['absolute_standard_uncertainty'] == '0.05'
  assert rows[('pressure', '')]['absolute_standard_uncertainty'] == '120.0'
  assert rows[('species_mass_flow', 'exhaust')][
    'absolute_standard_uncertainty'
  ] == '0.025'
  assert rows[('species_mass_flow', 'air')][
    'absolute_standard_uncertainty'
  ] == ''
####



def test_flux_gallery_keeps_unversioned_uncertainty_as_metadata(tmp_path: Path) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig-flux-metadata')
  import matplotlib
  matplotlib.use('Agg')

  base = _flux_result()
  metadata = {
    'source': 'provider note',
    'standard_deviation': {'mass_flow_kgps': 0.05},
  }
  payload = base.payload.model_copy(update={'uncertainty': metadata})
  result = PlumeFluxSectionResult(envelope=base.envelope, payload=payload)
  manifest = render_product_gallery(result, tmp_path / 'flux-freeform-metadata')

  assert manifest.product_metadata['uncertainty_metadata'] == metadata
  assert manifest.product_metadata['numeric_uncertainty_declared'] is False
  assert manifest.product_metadata['numeric_uncertainty_schema'] is None
####



@pytest.mark.parametrize(
  'uncertainty',
  (
    {
      'schema': 'plume.engineering.flux-section.uncertainty@1',
      'absolute_standard_uncertainty': {'mass_flow_kgps': -0.1},
    },
    {
      'schema': 'plume.engineering.flux-section.uncertainty@1',
      'absolute_standard_uncertainty': {
        'species_mass_flows_kgps': {'unlisted-species': 0.1},
      },
    },
  ),
)
def test_flux_gallery_rejects_invalid_declared_uncertainty(
  uncertainty: dict[str, object],
  tmp_path: Path,
) -> None:
  base = _flux_result()
  payload = base.payload.model_copy(update={'uncertainty': uncertainty})
  result = PlumeFluxSectionResult(envelope=base.envelope, payload=payload)
  with pytest.raises(ValueError, match='flux .*uncertainty'):
    render_product_gallery(result, tmp_path / 'invalid-flux-uncertainty')
  ####
####



def test_signature_gallery_renders_single_wavelength_without_invented_bandwidth(
  tmp_path: Path,
) -> None:
  os.environ['MPLCONFIGDIR'] = str(tmp_path / 'mplconfig')
  import matplotlib
  matplotlib.use('Agg')

  base = _signature_result()
  result = SpectralRadiantIntensityResult(
    envelope=base.envelope,
    payload=SpectralRadiantIntensityPayload(
      directions=base.payload.directions,
      wavelengths_m=(5.0e-6,),
      radiant_intensity_W_sr_m=tuple((row[0],) for row in base.payload.radiant_intensity_W_sr_m),
      validity_mask=tuple((row[0],) for row in base.payload.validity_mask),
    ),
  )
  manifest = render_product_gallery(result, tmp_path / 'singleton-signature')
  heatmap = next(
    artifact
    for artifact in manifest.artifacts
    if artifact.view_id == 'signature.heatmap'
  )
  assert (tmp_path / 'singleton-signature' / heatmap.path).is_file()
####



@pytest.mark.parametrize('invalid_uncertainty', (True, '0.1'))
def test_signature_gallery_rejects_coerced_non_numeric_uncertainty(
  tmp_path: Path,
  invalid_uncertainty: object,
) -> None:
  result = _signature_result()
  result = result.model_copy(update={
    'payload': result.payload.model_copy(update={
      'uncertainty': {
        'absolute_standard_uncertainty_W_sr_m': (
          (invalid_uncertainty, None),
          (0.05, 0.02),
          (0.01, 0.03),
        ),
      },
    }),
  })

  with pytest.raises(ValueError, match='finite nonnegative values'):
    render_product_gallery(result, tmp_path)
  ####
####



def test_interactive_gallery_escapes_embedded_script_and_title() -> None:
  from exhaust_plume.products.workflow_interactive import _page_shell

  label = '</ScRiPt><script>alert("x")</script><!-- & >'
  html = _page_shell({'product': '<b>visual</b>', 'label': label})
  embedded = html.split('<script>const DATA=', 1)[1].split(';\nconst SVG_NS=', 1)[0]
  assert '<' not in embedded and '>' not in embedded and '&' not in embedded
  assert json.loads(embedded)['label'] == label
  assert '<title>Exhaust-plume linked gallery — &lt;b&gt;visual&lt;/b&gt;</title>' in html
####



def test_interactive_ray_selection_is_exported_separately_from_hashed_spec(tmp_path: Path) -> None:
  result = _ray_result()
  spec = VisualizationSpec.for_result(
    result,
    view_kind='ray-transfer.interactive',
    selection=ViewSelection(ray_id='ray-1', wavelength_index=0),
    ray_display_length_m=2.5,
  )
  output = write_interactive_product_gallery(result, tmp_path / 'ray.html', spec=spec)
  html = output.read_text(encoding='utf-8')
  embedded = html.split('<script>const DATA=', 1)[1].split(';\nconst SVG_NS=', 1)[0]
  payload = json.loads(embedded)

  assert payload['product'] == 'ray-transfer'
  assert payload['initial_selection'] == {'ray_id': 'ray-1', 'wavelength_index': 0}
  assert payload['view_spec']['ray_display_length_m'] == 2.5
  assert 'rayProjection(parts' in html
  assert 'wavelengthMarker(parts,20,360,575,320,xs,state.wavelength_index)' in html
  assert 'wavelengthMarker(parts,610,360,570,320,xs,state.wavelength_index)' in html
  assert payload['interactive_spec_export_schema'] == 'plume.visualization.interactive-spec-export@1'
  assert 'view_spec:DATA.view_spec' in html
  assert 'view_spec_digest_sha256:DATA.view_spec_digest_sha256' in html
  assert 'current_selection:currentSelection()' in html
  assert 'return {station_index:state.station_index,channel_id,component_index};' in html
  assert 'return {direction_index:state.direction_index,wavelength_index:state.wavelength_index};' in html
  assert 'return {ray_id:state.ray_id,wavelength_index:state.wavelength_index};' in html
  assert 'return {component_index:state.species_index};' in html
  assert 'no hit or path inferred' in html

  export_payload = {
    'schema': payload['interactive_spec_export_schema'],
    'view_spec': payload['view_spec'],
    'view_spec_digest_sha256': payload['view_spec_digest_sha256'],
    'current_selection': {'ray_id': 'ray-2', 'wavelength_index': 1},
    'source': payload['source'],
  }
  resolved = resolve_interactive_spec_export(export_payload, result)
  assert resolved.selection.ray_id == 'ray-2'
  assert resolved.selection.wavelength_index == 1
  assert resolved.digest_sha256() != payload['view_spec_digest_sha256']

  tampered = {**export_payload, 'view_spec_digest_sha256': '0' * 64}
  with pytest.raises(ValueError, match='digest'):
    resolve_interactive_spec_export(tampered, result)
  ####
####



@pytest.mark.parametrize('result_factory', (_signature_result, _ray_result))
@pytest.mark.parametrize('unit', ['m', 'um', 'nm'])
def test_interactive_gallery_preserves_wavelength_display_unit(result_factory, unit, tmp_path: Path) -> None:
  from exhaust_plume.api import WavelengthDisplayUnit

  result = result_factory()
  prefix = 'signature' if result_factory is _signature_result else 'ray-transfer'
  spec = VisualizationSpec.for_result(
    result, view_kind=f'{prefix}.interactive', wavelength_display_unit=WavelengthDisplayUnit(unit),
  )
  html = write_interactive_product_gallery(result, tmp_path / 'view.html', spec=spec).read_text()
  embedded = html.split('<script>const DATA=', 1)[1].split(';\nconst SVG_NS=', 1)[0]
  payload = json.loads(embedded)
  assert payload['view_spec']['wavelength_display_unit'] == unit
  assert 'DATA.view_spec.wavelength_display_unit' in html
  assert 'DATA.wavelengths_m.map(displayWavelength)' in html
  assert "'wavelength ['+wavelengthLabel+']'" in html
####



@pytest.mark.parametrize('axis', ['x_scale', 'y_scale'])
def test_interactive_gallery_supports_spectral_log_axes(axis, tmp_path: Path) -> None:
  from exhaust_plume.api import AxisScale

  result = _signature_result()
  spec = VisualizationSpec.for_result(result, view_kind='signature.interactive', **{axis: AxisScale.LOG10})
  output = tmp_path / 'view.html'
  write_interactive_product_gallery(result, output, spec=spec)
  html = output.read_text(encoding='utf-8')
  assert 'function axisFraction' in html
  assert 'Math.log10' in html
  assert f'"{axis}":"LOG10"' in html
####



def test_interactive_gallery_rejects_unsupported_geometry_log_axes(tmp_path: Path) -> None:
  spec = VisualizationSpec.for_result(_visual_result(), view_kind='visual.interactive', x_scale=AxisScale.LOG10)
  with pytest.raises(ValueError, match='only for spectral'):
    write_interactive_product_gallery(_visual_result(), tmp_path / 'view.html', spec=spec)
  ####
####



def test_interactive_log_axis_masks_zero_samples(tmp_path: Path) -> None:
  from exhaust_plume.products.workflow_interactive import _display_series, _require_log_samples

  spec = VisualizationSpec.for_result(_signature_result(), view_kind='signature.interactive', y_scale=AxisScale.LOG10)
  assert _display_series((0., 1., None, 10.), spec) == [None, 1., None, 10.]
  with pytest.raises(ValueError, match='positive sample'):
    _require_log_samples([[None, 0.]], spec)
  ####
  _require_log_samples([[None, 1.]], spec)
####



def test_interactive_axis_math_in_javascript() -> None:
  import shutil
  import subprocess

  from exhaust_plume.products.workflow_interactive import _page_shell

  node = shutil.which('node')
  if node is None:
    pytest.skip('Node.js is required to execute the embedded JavaScript')
  ####
  html = _page_shell({'product': 'signature'})
  helpers = html[html.index('function axisRange('):html.index('function scatterChart(')]
  path_helper = html[html.index('function pathFor('):html.index('function axisRange(')]
  program = '''
const assert = require('node:assert/strict');
const finite = value => value !== null && Number.isFinite(value);
const DATA = {view_spec: {x_scale: 'LOG10', y_scale: 'LOG10'}};
const colors = ['blue'];
function frame() {}
function text() {}
''' + path_helper + helpers + '''
assert.deepEqual(axisRange([null, 0, 1, 100], true), [1, 100]);
assert.deepEqual(axisRange([5], true), [0.5, 50]);
const tiny = axisRange([5e-6], false);
assert.ok(tiny[0] > 0 && tiny[0] < 5e-6 && tiny[1] > 5e-6 && tiny[1] < 6e-6);
assert.deepEqual(axisRange([0], false), [-1, 1]);
assert.ok(axisRange([Number.MIN_VALUE], true)[0] > 0);
assert.ok(Number.isFinite(axisRange([Number.MAX_VALUE], true)[1]));
assert.equal(axisFraction(10, [1, 100], true), 0.5);
assert.equal(axisTick([1, 100], 0.5, true), 10);
assert.equal(axisFraction(5, [0, 10], false), 0.5);
assert.equal(pathFor([[1,1],[10,null],[100,100]], x=>x, y=>y), 'M1,1 M100,100 ');
const parts = [];
lineChart(parts, 0, 0, 400, 300, 'test', [1, 10, 100], [{label:'series',values:[1,null,100]}], 'x', 'y');
assert.ok(parts.length > 0);
assert.ok(!parts.join('').includes('NaN'));
'''
  subprocess.run([node, '-e', program], check=True, capture_output=True, text=True)
####



def test_interactive_export_rejects_wrong_product_view_kind() -> None:
  from exhaust_plume.products.workflow_interactive import INTERACTIVE_SPEC_EXPORT_SCHEMA
  from exhaust_plume.products.workflow_gallery import _source_metadata

  result = _signature_result()
  spec = VisualizationSpec.for_result(result, view_kind='visual.interactive')
  payload = {
    'schema': INTERACTIVE_SPEC_EXPORT_SCHEMA,
    'view_spec': spec.model_dump(mode='json'),
    'view_spec_digest_sha256': spec.digest_sha256(),
    'current_selection': {},
    'source': _source_metadata(result),
  }
  with pytest.raises(ValueError, match='not valid for the signature product'):
    resolve_interactive_spec_export(payload, result)
  ####
####



@pytest.mark.parametrize('result_factory', (_signature_result, _ray_result))
def test_interactive_gallery_rejects_missing_samples_when_requested(result_factory, tmp_path: Path) -> None:
  from exhaust_plume.api import InvalidSamplePolicy

  result = result_factory()
  prefix = 'signature' if result_factory is _signature_result else 'ray-transfer'
  spec = VisualizationSpec.for_result(
    result, view_kind=f'{prefix}.interactive', invalid_sample_policy=InvalidSamplePolicy.REJECT,
  )
  output = tmp_path / 'view.html'
  with pytest.raises(ValueError, match='invalid sample'):
    write_interactive_product_gallery(result, output, spec=spec)
  ####
  assert not output.exists()
####



@pytest.mark.parametrize(
  'result_factory',
  (_visual_result, _signature_result, _ray_result, _flux_result),
)
def test_interactive_view_state_export_roundtrips_all_standard_products(result_factory, tmp_path: Path) -> None:
  result = result_factory()
  product = {
    VISUAL_SECTIONED_TUBE_V1: 'visual',
    SIGNATURE_SPECTRAL_RADIANT_INTENSITY_V1: 'signature',
    OPTICAL_SPECTRAL_RAY_TRANSFER_V1: 'ray-transfer',
    ENGINEERING_FLUX_SECTION_V1: 'flux',
  }[result.envelope.capability_id]
  spec = VisualizationSpec.for_result(result, view_kind=f'{product}.interactive')
  output = write_interactive_product_gallery(result, tmp_path / f'{product}.html', spec=spec)
  html = output.read_text(encoding='utf-8')
  embedded = html.split('<script>const DATA=', 1)[1].split(';\nconst SVG_NS=', 1)[0]
  gallery = json.loads(embedded)

  if product == 'visual':
    selection = {
      'station_index': len(gallery['geometry']['arc_length_m']) - 1,
      'channel_id': gallery['channels'][-1]['channel_id'],
      'component_index': gallery['channels'][-1]['component_index'],
    }
  elif product == 'signature':
    selection = {
      'direction_index': len(gallery['directions']) - 1,
      'wavelength_index': len(gallery['wavelengths_m']) - 1,
    }
  elif product == 'ray-transfer':
    selection = {
      'ray_id': gallery['rays'][-1]['ray_id'],
      'wavelength_index': len(gallery['wavelengths_m']) - 1,
    }
  else:
    selection = {'component_index': len(gallery['species']) - 1}
  ####

  resolved = resolve_interactive_spec_export({
    'schema': gallery['interactive_spec_export_schema'],
    'view_spec': gallery['view_spec'],
    'view_spec_digest_sha256': gallery['view_spec_digest_sha256'],
    'current_selection': selection,
    'source': gallery['source'],
  }, result)
  assert resolved.selection == ViewSelection.model_validate(selection)
  assert resolved.digest_sha256() != gallery['view_spec_digest_sha256']
####
