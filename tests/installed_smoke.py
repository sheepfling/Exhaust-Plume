"""Exercise the package after installing its built wheel into a fresh environment."""

from __future__ import annotations

import importlib.metadata
import importlib.resources
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import exhaust_plume
from exhaust_plume import ShockBranch, calculatePlumeZones, solve_shock_angle
from exhaust_plume import (
  LookupInterpolationPolicy,
  Pose,
  PrescribedVisualDefinition,
  PrescribedVisualProvider,
  SignatureTableDefinition,
  SignatureTableProvider,
  SpectralSignatureRequest,
  SPECTRAL_RADIANT_INTENSITY_V1,
  VisualMesh,
  VisualSampling,
  VisualSection,
  VisualSectionedTubeRequest,
  build_sectioned_tube_mesh,
  write_signature_result_csv,
  write_signature_result_json,
  write_visual_mesh_json,
  write_visual_obj,
  write_visual_result_json,
)
from exhaust_plume.validation import default_validity_cases, evaluate_validity_matrix
from exhaust_plume.contracts.specs_v1 import VISUAL_SECTIONED_TUBE_V1
from exhaust_plume.contracts.schema_v1 import PUBLIC_CONTRACT_MODELS, export_public_schemas
from exhaust_plume.log.log import configureLogging
from exhaust_plume.providers import ShockCellAnalyticalProvider
from exhaust_plume.products import (
  MissionCursor,
  MissionState,
  MissionTimeline,
  SpectralRayTransferProduct,
  FpaVisualizationGalleryManifest,
  load_fpa_gallery_manifest,
  load_v1_gallery_manifest,
  verify_fpa_gallery_artifacts,
  verify_gallery_artifacts,
  verify_v1_gallery_artifacts,
  verify_v1_gallery_source,
  write_fpa_gallery_manifest,
  write_interactive_fpa_gallery,
)
from exhaust_plume.util.physical_constants import PASCAL_PER_ATM
from exhaust_plume.validation import (
  FpaCountObservation,
  FpaDigitizationPolicy,
  FpaPixelImage,
  FpaPredictionContext,
  FpaSourceReference,
  FpaVisualizationInput,
  FpaVisualizationSpec,
  compare_fpa_count_observation,
  digitize_expected_electrons,
)


def _walk_resources(resource: Any) -> Iterator[Any]:
  for child in resource.iterdir():
    if child.is_dir():
      yield from _walk_resources(child)
    else:
      yield child
    ####
  ####
####


def _resource_from_parts(root: Any, parts: tuple[str, ...]) -> Any:
  resource = root
  for part in parts:
    resource = resource.joinpath(part)
  ####
  return resource
####


def main() -> None:
  distribution = importlib.metadata.distribution('exhaust-plume')
  installed_package = Path(exhaust_plume.__file__).resolve()
  assert installed_package.is_relative_to(Path(sys.prefix).resolve()), (
      f'Package was imported from outside the installation environment: {installed_package}'
  )
  package_name = exhaust_plume.__name__
  package_root = importlib.resources.files(package_name)
  package_resources = tuple(_walk_resources(package_root))
  assert package_resources, 'The installed package contains no discoverable resources.'

  distribution_files = tuple(distribution.files or ())
  assert distribution_files, 'The installed distribution has no file manifest.'
  for distribution_file in distribution_files:
    parts = tuple(distribution_file.parts)
    if parts and parts[0] == package_name:
      resource = _resource_from_parts(package_root, parts[1:])
      assert resource.is_file(), f'Package manifest entry is not readable: {distribution_file}'
      resource.read_bytes()
    ####
  ####

  python_resources = tuple(resource for resource in package_resources if resource.name.endswith('.py'))
  assert python_resources, 'The installed package contains no Python modules.'
  checkout_marker = os.environ['EXHAUST_SMOKE_CHECKOUT_ROOT']
  for resource in python_resources:
    source = resource.read_bytes()
    assert checkout_marker.encode() not in source, f'Embedded checkout path found in {resource}.'
    compile(source, str(resource), 'exec')
  ####
  assert any(resource.name.endswith('.yaml') for resource in package_resources), 'Packaged YAML resources were not discovered.'

  assert exhaust_plume.__version__ == '0.1.0.a2.dev0'
  assert distribution.version == '0.1.0a2.dev0'
  import pickle
  from exhaust_plume.contracts.common_v1 import ApiError, ErrorCode

  error = ApiError(code=ErrorCode.INVALID_REQUEST, message='smoke', details={'items': [{'value': 1}]})
  restored = pickle.loads(pickle.dumps(error))
  assert restored == error
  try:
    restored.details['items'][0]['value'] = 2
  except TypeError:
    pass
  else:
    raise AssertionError('Installed contract details must remain immutable after serialization.')
  ####
  assert all(symbol.__module__.startswith('exhaust_plume.') for symbol in (
      MissionCursor, MissionState, MissionTimeline, SpectralRayTransferProduct,
      FpaCountObservation, FpaPixelImage, verify_gallery_artifacts,
      load_v1_gallery_manifest, verify_v1_gallery_artifacts, verify_v1_gallery_source,
  ))
  requirements = tuple(distribution.requires or ())
  unconditional_plot_requirements = tuple(
      requirement for requirement in requirements
      if requirement.split(';', 1)[0].strip().lower().startswith('matplotlib') and 'extra' not in requirement.lower()
  )
  assert not unconditional_plot_requirements, 'Core wheel unexpectedly declares plotting dependencies.'
  assert configureLogging()
  assert LookupInterpolationPolicy.LINEAR.value == 'linear'
  mission = MissionTimeline((MissionState(
    time_s=0.0,
    source_pose=Pose(
      frame_id='world',
      translation_m=(0.0, 0.0, 0.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
  ),))
  assert mission.sample_at(0.0).source_pose.frame_id == 'world'
  source = FpaSourceReference(
    capability_id='plume.optical.spectral-ray-transfer@1',
    schema_version='1.0.0', provider_id='synthetic-smoke',
    session_id='smoke-session', snapshot_id='smoke-snapshot',
    content_sha256='c' * 64, frame_id='sensor', source_status='OK',
    source_applicability={'supported': True},
  )
  image = FpaPixelImage(
    source_binding=source.ray_source_binding,
    width_px=1,
    height_px=1,
    wavelengths_m=(1.0e-6, 2.0e-6),
    exposure_s=0.01,
    expected_electrons=((12.0,),),
    dark_electrons=((0.0,),),
    noise_variance_e2=((12.0,),),
    validity_mask=((True,),),
    source_semantics='source-only',
    detector_response_id='installed-smoke-detector',
    camera_optics_id='installed-smoke-optics',
    camera_mapping_model_id='installed-smoke-mapping',
  )
  counts = digitize_expected_electrons(
    image, policy=FpaDigitizationPolicy(electrons_per_count=2.0, bit_depth=8),
  )
  assert counts.counts == ((6,),)
  assert counts.source_image_sha256 == image.content_sha256
  observation = FpaCountObservation(
    observation_id='synthetic-smoke', benchmark_id='smoke-benchmark',
    case_id='smoke-case', sample_id='smoke-sample', source_id='synthetic',
    source_data_sha256='a' * 64, frame_id='smoke-frame', time_s=0.0,
    width_px=1, height_px=1, counts=((7,),), validity_mask=((True,),),
    saturated_mask=((False,),), exposure_s=0.01,
    detector_response_id='installed-smoke-detector',
    camera_optics_id='installed-smoke-optics',
    camera_mapping_model_id='installed-smoke-mapping',
    digitization_policy_id=counts.digitization_policy_id, digitization_bit_depth=8,
  )
  context = FpaPredictionContext(
    benchmark_id='smoke-benchmark', case_id='smoke-case', sample_id='smoke-sample',
    frame_id='smoke-frame', time_s=0.0, provider_id='synthetic',
    model_lineage_id='installed-smoke', model_state_sha256='b' * 64,
    expected_image_sha256=image.content_sha256, digitization_bit_depth=8,
  )
  comparison = compare_fpa_count_observation(observation, context, image, counts)
  assert comparison.claim_status == 'diagnostic-only'
  assert comparison.comparable_pixel_count == 1
  assert comparison.residual_counts == ((1.0,),)
  assert ShockCellAnalyticalProvider().descriptor.provider_id == 'shock-cell-analytical'
  assert solve_shock_angle(theta_rad=0.0, mach=3.0, gamma=1.4, branch=ShockBranch.WEAK).beta_rad is not None

  visual_definition = PrescribedVisualDefinition(
      frame_id='source-local',
      sections=(
          VisualSection(
              arc_length_m=0.0,
              center_m=(0.0, 0.0, 0.0),
              section_to_output_xyzw=(0.0, 0.0, 0.0, 1.0),
              radius_major_m=0.5,
              radius_minor_m=0.25,
          ),
          VisualSection(
              arc_length_m=1.0,
              center_m=(1.0, 0.0, 0.0),
              section_to_output_xyzw=(0.0, 0.0, 0.0, 1.0),
              radius_major_m=0.6,
              radius_minor_m=0.3,
          ),
      ),
  )
  visual_snapshot = PrescribedVisualProvider().create_session(
      definition=visual_definition,
  ).create_snapshot(
      time_s=0.0,
      source_pose=Pose(
          frame_id='world',
          translation_m=(0.0, 0.0, 0.0),
          rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
      ),
      dynamic_state={},
      ambient_state={},
  )
  visual_result = visual_snapshot.evaluate(
      VISUAL_SECTIONED_TUBE_V1,
      VisualSectionedTubeRequest(
          output_frame_id='source-local',
          sampling=VisualSampling(maximum_section_count=2),
      ),
  )
  assert len(visual_result.sections) == 2
  visual_mesh = build_sectioned_tube_mesh(visual_result, radial_segments=8)
  assert isinstance(visual_mesh, VisualMesh)

  signature_definition = SignatureTableDefinition(
      frame_id='source-local',
      wavelengths_m=(1.0e-6, 2.0e-6),
      direction_cosine_nodes=(-0.5, 0.0, 0.5),
      spectral_radiant_intensity_w_sr_m=(
          (0.5, 1.5),
          (1.0, 2.0),
          (1.5, 2.5),
      ),
  )
  signature_snapshot = SignatureTableProvider().create_session(
      definition=signature_definition,
  ).create_snapshot(
      time_s=0.0,
      source_pose=Pose(
          frame_id='world',
          translation_m=(0.0, 0.0, 0.0),
          rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
      ),
      dynamic_state={},
      ambient_state={},
  )
  signature_result = signature_snapshot.evaluate(
      SPECTRAL_RADIANT_INTENSITY_V1,
      SpectralSignatureRequest(
          direction_frame_id='source-local',
          source_to_observer_directions=((0.0, 1.0, 0.0),),
          wavelengths_m=(1.5e-6,),
      ),
  )
  assert signature_result.spectral_radiant_intensity == ((1.5,),)
  validity_results = evaluate_validity_matrix(default_validity_cases())
  assert len(validity_results) == 15
  assert any(result.validity_status.value == 'outside' for result in validity_results)

  zones, details = calculatePlumeZones(
      nozzle_mach=4.13,
      nozzle_total_temperature=2000.,
      nozzle_total_pressure=69. * PASCAL_PER_ATM,
      nozzle_radius=1.,
      atmospheric_pressure=PASCAL_PER_ATM,
      gamma=1.33,
      num_expansion_lines=2,
      num_compression_lines=1,
      num_plumes=1,
  )
  assert zones and details

  cli = shutil.which('exhaust-plume', path=str(Path(sys.executable).parent))
  assert cli is not None, 'The installed console script was not found.'
  visual_cli = shutil.which('exhaust-plume-visualize', path=str(Path(sys.executable).parent))
  signature_cli = shutil.which('exhaust-plume-signature', path=str(Path(sys.executable).parent))
  validity_cli = shutil.which('exhaust-plume-validate', path=str(Path(sys.executable).parent))
  assert visual_cli is not None, 'The installed visual console script was not found.'
  assert signature_cli is not None, 'The installed signature console script was not found.'
  assert validity_cli is not None, 'The installed validity console script was not found.'
  with tempfile.TemporaryDirectory() as working_directory:
    working_path = Path(working_directory)
    fpa_input = FpaVisualizationInput(image=image, source=source)
    interactive = write_interactive_fpa_gallery(fpa_input, working_path / 'fpa.html')
    assert 'plume.visualization.fpa-interactive@2' in interactive.read_text(encoding='utf-8')
    fpa_spec = FpaVisualizationSpec.for_input(fpa_input)
    from exhaust_plume.products.workflow_gallery import GalleryArtifact
    from hashlib import sha256
    fpa_manifest = FpaVisualizationGalleryManifest(
      schema='plume.visualization.fpa-gallery@2', product='focal-plane-array-downstream',
      view_spec=fpa_spec, view_specs=(fpa_spec,), source={}, fpa_metadata={},
      artifacts=(GalleryArtifact('smoke', interactive.name, 'text/html'),),
      artifact_sha256={interactive.name: sha256(interactive.read_bytes()).hexdigest()},
      guardrails=(), manifest_path=working_path / 'fpa-manifest.json',
    )
    saved = write_fpa_gallery_manifest(fpa_manifest)
    assert verify_fpa_gallery_artifacts(load_fpa_gallery_manifest(saved)) == ()
    schema_paths = export_public_schemas(working_path / 'schemas')
    assert len(schema_paths) == len(PUBLIC_CONTRACT_MODELS)
    for path, (schema_id, model) in zip(schema_paths, PUBLIC_CONTRACT_MODELS):
      assert path.name == f'{schema_id}.schema.json'
      assert json.loads(path.read_text(encoding='utf-8')) == model.model_json_schema()
    ####
    visual_asset = working_path / 'visual-asset.json'
    visual_asset.write_text(json.dumps({
      'asset_schema': 'plume.visual.straight-definition@1',
      'definition': {
        'frame_id': 'source-local', 'length_m': 4.0,
        'initial_radius_major_m': 0.5, 'initial_radius_minor_m': 0.25,
        'divergence_angle_rad': 0.05, 'base_section_count': 3,
      },
    }), encoding='utf-8')
    signature_asset = working_path / 'signature-asset.json'
    signature_asset.write_text(json.dumps({
      'asset_schema': 'plume.signature.table-asset@1',
      'definition': {
        'frame_id': 'source-local', 'wavelengths_m': [1e-6, 2e-6],
        'direction_cosine_nodes': [-0.5, 0.5],
        'spectral_radiant_intensity_w_sr_m': [[1.0, 2.0], [2.0, 3.0]],
        'axis_direction': [1.0, 0.0, 0.0], 'asset_id': 'installed-smoke',
      },
    }), encoding='utf-8')
    signature_request = working_path / 'signature-request.json'
    signature_request.write_text(json.dumps({
      'request_schema': 'plume.signature.request@1',
      'request': {
        'direction_frame_id': 'source-local',
        'source_to_observer_directions': [[0.0, 1.0, 0.0]],
        'wavelengths_m': [1e-6, 2e-6],
      },
    }), encoding='utf-8')
    for command in (
      [visual_cli, '--config', str(visual_asset), '--output-dir', str(working_path / 'visual'), '--no-preview'],
      [signature_cli, '--asset', str(signature_asset), '--request', str(signature_request),
       '--output-dir', str(working_path / 'signature'), '--no-plots'],
      [validity_cli, '--output-dir', str(working_path / 'validity')],
    ):
      subprocess.run(command, cwd=working_directory, check=True, capture_output=True, text=True)
    ####
    assert (working_path / 'visual' / 'visual_mesh.obj').is_file()
    assert (working_path / 'signature' / 'signature_result.csv').is_file()
    assert (working_path / 'validity' / 'validity_report.json').is_file()
    # Exercise the actual examples shipped in the source distribution as well
    # as the independently constructed inputs above.
    example_root = Path(os.environ['EXHAUST_SMOKE_EXAMPLE_ROOT'])
    regions_dir = working_path / 'example-regions'
    subprocess.run(
      [visual_cli, '--regions', '--config', str(example_root / 'visual_regions_v1.json'),
       '--output-dir', str(regions_dir)],
      cwd=working_directory, check=True, capture_output=True, text=True,
    )
    field = json.loads((regions_dir / 'visual_regions.json').read_text(encoding='utf-8'))
    record = json.loads((regions_dir / 'visual_regions_case.json').read_text(encoding='utf-8'))
    assert field['metadata']['result_id'] == record['result_id']
    assert record['overlapping_zone_pairs'] == [['cell-1-zone-5', 'cell-1-zone-7']]
    assert len(field['zones']) == 6
    with (regions_dir / 'visual_regions.csv').open(encoding='utf-8', newline='') as stream:
      assert len(list(csv.DictReader(stream))) == 6
    ####
    assert 'Overlapping regions' in (regions_dir / 'visual_regions.html').read_text(encoding='utf-8')
    subprocess.run(
      [visual_cli, '--partition', '--config', str(example_root / 'visual_regions_v1.json'),
       '--sample-xr', '2.3', '0.1', '--output-dir', str(regions_dir)],
      cwd=working_directory, check=True, capture_output=True, text=True,
    )
    partition = json.loads((regions_dir / 'visual_partition.json').read_text(encoding='utf-8'))
    witness = json.loads((regions_dir / 'visual_partition_case.json').read_text(encoding='utf-8'))
    assert partition['source_result_id'] == record['result_id']
    assert len(partition['zones']) == 7
    assert witness['sample']['zone'] == partition['zones'][5]
    with (regions_dir / 'visual_partition.csv').open(encoding='utf-8', newline='') as stream:
      assert len(list(csv.DictReader(stream))) == 7
    ####
    page = (regions_dir / 'visual_partition.html').read_text(encoding='utf-8')
    assert 'id="sample-result"' in page and '/* REGION_CASES */' not in page
    subprocess.run(
      [visual_cli, '--washed', '--config', str(example_root / 'visual_washed_v1.json'),
       '--sample-xyz', '0', '0', '0', '--output-dir', str(regions_dir)],
      cwd=working_directory, check=True, capture_output=True, text=True,
    )
    washed = json.loads((regions_dir / 'visual_washed.json').read_text(encoding='utf-8'))
    washed_record = json.loads((regions_dir / 'visual_washed_case.json').read_text(encoding='utf-8'))
    assert washed['case_id'] == washed_record['case_id'] == 'crosswind-positive-y'
    assert washed_record['sample']['zone'] == washed['zones'][0]
    with (regions_dir / 'visual_washed.csv').open(encoding='utf-8', newline='') as stream:
      assert [row['zone_id'] for row in csv.DictReader(stream)] == [zone['zone_id'] for zone in washed['zones']]
    ####
    washed_page = (regions_dir / 'visual_washed.html').read_text(encoding='utf-8')
    assert washed['case_id'] in washed_page and '/* WASHED_CASES */' not in washed_page
    subprocess.run(
      [visual_cli, '--train', '--config', str(example_root / 'visual_train_v1.json'),
       '--sample-xr', '2.3', '0.1', '--output-dir', str(regions_dir)],
      cwd=working_directory, check=True, capture_output=True, text=True,
    )
    train = json.loads((regions_dir / 'visual_train.json').read_bytes())
    assert train['stop'] == 'pressure-oscillation-decayed' and train['sample']['zone']['cell_index'] == 2
    assert (regions_dir / 'visual_train.npz').stat().st_size > 0
    with (regions_dir / 'visual_train.csv').open(encoding='utf-8', newline='') as stream:
      assert len(list(csv.DictReader(stream))) == len(train['cells'])
    ####
    train_page = (regions_dir / 'visual_train.html').read_text(encoding='utf-8')
    assert train['case_id'] in train_page and '/* TRAIN_DATA */' not in train_page
    subprocess.run(
      [visual_cli, '--full', '--config', str(example_root / 'visual_full_v1.json'),
       '--sample-sr', '2', '.02', '--split-regions', '--align-exhaust', '--output-dir', str(regions_dir)],
      cwd=working_directory, check=True, capture_output=True, text=True,
    )
    full = json.loads((regions_dir / 'visual_full.json').read_bytes())
    assert full['stop'] == 'mixed-to-thresholds' and full['sample']['status'] == 'inside'
    assert full['config']['profile']['concentration_edges'] == [.5, .1, .05, .01]
    assert full['gas_audit']['occupied_states'] == full['region_count']
    assert full['gas_basis']['streams'] == ['exhaust', 'ambient']
    assert full['sample']['gas']['species_mass_fractions'] == {'dry-air': 1.}
    assert full['inventory'][0]['gas']['internal_plus_kinetic_energy_J'] > 0
    assert 0 < full['shock_end_m'] < full['plume_end_m']
    assert full['disturbance_limits']['thermal_and_speed_m'] < full['plume_end_m']
    for name in ('visual_full.glb', 'visual_full_cutaway.glb', 'visual_full_parts.glb', 'visual_full_parts_cutaway.glb'):
      assert (regions_dir / name).read_bytes()[:4] == b'glTF'
    ####
    assert (regions_dir / 'visual_full.npz').stat().st_size > 0
    assert (regions_dir / 'visual_full.csv').stat().st_size > 0
    assert (regions_dir / 'visual_full_regions.csv').stat().st_size > 0
    assert full['inventory'][0]['part'] == 'retained' and full['inventory'][0]['exhaust_mass_kg'] > 0
    full_page = (regions_dir / 'visual_full.html').read_text(encoding='utf-8')
    assert full['case_id'] in full_page and '/* FULL_PLUMES */' not in full_page
    pieces = (regions_dir / 'visual_full_parts.html').read_text(encoding='utf-8')
    assert '/* REGION_SOLIDS */' not in pieces and 'visual_full_parts.html' in full_page
    for command, expected in (
      ([visual_cli, '--config', str(example_root / 'visual_asset_v1.json'),
        '--channel', 'core_radius_fraction',
        '--output-dir', str(working_path / 'example-visual'), '--no-preview'],
       working_path / 'example-visual' / 'visual_mesh.obj'),
      ([signature_cli, '--asset', str(example_root / 'signature_asset_v1.json'),
        '--request', str(example_root / 'signature_request_v1.json'),
        '--output-dir', str(working_path / 'example-signature'), '--no-plots'],
       working_path / 'example-signature' / 'signature_result.csv'),
      ([signature_cli, '--asset', str(example_root / 'signature_time_asset_v1.json'),
        '--request', str(example_root / 'signature_time_request_v1.json'),
        '--time-s', '0.5', '--time-model', 'prescribed_transient',
        '--output-dir', str(working_path / 'example-signature-time'), '--no-plots'],
       working_path / 'example-signature-time' / 'signature_result.csv'),
    ):
      subprocess.run(command, cwd=working_directory, check=True, capture_output=True, text=True)
      assert expected.is_file(), f'Installed example did not produce {expected}'
      if expected.suffix == '.obj':
        lines = expected.read_text(encoding='utf-8').splitlines()
        assert any(line.startswith('v ') for line in lines)
        assert any(line.startswith('f ') for line in lines)
      else:
        with expected.open(encoding='utf-8', newline='') as stream:
          reader = csv.DictReader(stream)
          assert reader.fieldnames is not None
          assert {'wavelength_m', 'spectral_radiant_intensity_w_sr_m', 'valid'} <= set(reader.fieldnames)
          assert next(reader, None) is not None
        ####
      ####
    ####
    write_visual_result_json(visual_result, working_path / 'visual_result.json')
    write_visual_mesh_json(visual_mesh, working_path / 'visual_mesh.json')
    write_visual_obj(visual_mesh, working_path / 'visual_mesh.obj')
    write_signature_result_json(signature_result, working_path / 'signature_result.json')
    write_signature_result_csv(signature_definition, SpectralSignatureRequest(
      direction_frame_id='source-local',
      source_to_observer_directions=((0.0, 1.0, 0.0),),
      wavelengths_m=(1.5e-6,),
    ), signature_result, working_path / 'signature_result.csv')
    completed = subprocess.run(
      [cli, '--help'],
      cwd=working_directory,
      check=True,
      capture_output=True,
      text=True,
    )
    assert 'usage:' in completed.stdout
    for product_cli in (visual_cli, signature_cli, validity_cli):
      completed = subprocess.run(
        [product_cli, '--help'],
        cwd=working_directory,
        check=True,
        capture_output=True,
        text=True,
      )
      assert 'usage:' in completed.stdout
    ####
  ####
####


if __name__ == '__main__':
  main()
####
