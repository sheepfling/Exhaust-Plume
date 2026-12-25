from __future__ import annotations

import json
import hashlib
import os
from pathlib import Path
import subprocess
import sys

import pytest

from exhaust_plume.contracts import (
  PUBLIC_CONTRACT_MODELS,
  AxisymmetricZoneFieldResult,
  ENGINEERING_FLUX_SECTION_CAPABILITY,
  ENGINEERING_FLUX_SECTION_V1,
  EngineeringFluxSectionRequest,
  EngineeringFluxSectionResult,
  ModelLaneVisualizationResult,
  PlumeFluxSectionV1,
  ProjectedAreaResult,
  SpectralSignatureResult,
  SpatialSupportResult,
  SpectralRadianceImageResult,
  SpatialLocalFieldChannel,
  SpatialLocalFieldRequest,
  SpatialLocalFieldResult,
  SPATIAL_LOCAL_FIELD_CAPABILITY,
  SampleStatus,
  SampleStatusCode,
  get_supporting_capability_spec,
  VersionedSpectralRayTransferResult,
  VisualSectionedTubeResult,
)


ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = ROOT / 'fixtures' / 'contracts'
SCHEMA_ROOT = ROOT / 'schemas'


def _generated_asset_paths(root: Path) -> tuple[Path, ...]:
  return tuple(
    [root / 'schemas' / f'{name}.schema.json' for name, _ in PUBLIC_CONTRACT_MODELS]
    + [
      root / 'fixtures/contracts/visual_sectioned_tube_v1.json',
      root / 'fixtures/contracts/spectral_signature_v1.json',
      root / 'fixtures/contracts/spectral_ray_transfer_v1.json',
      root / 'fixtures/contracts/spectral_ray_transfer_with_uncertainty_v1.json',
      root / 'fixtures/contracts/spatial_support_result_v1.json',
      root / 'fixtures/contracts/projected_area_result_v1.json',
      root / 'fixtures/contracts/axisymmetric_zone_field_result_v1.json',
      root / 'fixtures/contracts/model_lane_visualization_result_v1.json',
      root / 'fixtures/contracts/spectral_radiance_image_result_v1.json',
      root / 'fixtures/contracts/spatial_local_field_result_v1.json',
      root / 'fixtures/contracts/plume_flux_section_v1.json',
      root / 'fixtures/contracts/engineering_flux_section_result_v1.json',
      root / 'fixtures/contracts/invalid_visual_nonmonotonic.json',
      root / 'schemas/public_contract_extension_manifest_v1.json',
    ]
  )
####


def test_checked_in_schemas_match_model_generation() -> None:
  for name, model in PUBLIC_CONTRACT_MODELS:
    schema_path = SCHEMA_ROOT / f'{name}.schema.json'
    assert schema_path.exists()
    assert json.loads(schema_path.read_text(encoding='utf-8')) == model.model_json_schema()
  ####
####


def test_checked_in_valid_fixtures_round_trip() -> None:
  VisualSectionedTubeResult.model_validate_json(
    (FIXTURE_ROOT / 'visual_sectioned_tube_v1.json').read_text(encoding='utf-8')
  )
  SpectralSignatureResult.model_validate_json(
    (FIXTURE_ROOT / 'spectral_signature_v1.json').read_text(encoding='utf-8')
  )
  VersionedSpectralRayTransferResult.model_validate_json(
    (FIXTURE_ROOT / 'spectral_ray_transfer_v1.json').read_text(encoding='utf-8')
  )
  SpatialSupportResult.model_validate_json(
    (FIXTURE_ROOT / 'spatial_support_result_v1.json').read_text(encoding='utf-8')
  )
  ProjectedAreaResult.model_validate_json(
    (FIXTURE_ROOT / 'projected_area_result_v1.json').read_text(encoding='utf-8')
  )
  AxisymmetricZoneFieldResult.model_validate_json(
    (FIXTURE_ROOT / 'axisymmetric_zone_field_result_v1.json').read_text(encoding='utf-8')
  )
  ModelLaneVisualizationResult.model_validate_json(
    (FIXTURE_ROOT / 'model_lane_visualization_result_v1.json').read_text(encoding='utf-8')
  )
  SpectralRadianceImageResult.model_validate_json(
    (FIXTURE_ROOT / 'spectral_radiance_image_result_v1.json').read_text(encoding='utf-8')
  )
  SpatialLocalFieldResult.model_validate_json(
    (FIXTURE_ROOT / 'spatial_local_field_result_v1.json').read_text(encoding='utf-8')
  )
  flux_section = PlumeFluxSectionV1.model_validate_json(
    (FIXTURE_ROOT / 'plume_flux_section_v1.json').read_text(encoding='utf-8')
  )
  assert flux_section.solver_handoff_ready is True
  assert flux_section.total_energy_flow_W is None
  EngineeringFluxSectionResult.model_validate_json(
    (FIXTURE_ROOT / 'engineering_flux_section_result_v1.json').read_text(encoding='utf-8')
  )
####


def test_local_field_contract_is_typed_and_fails_missing_samples_closed() -> None:
  spec = get_supporting_capability_spec(SPATIAL_LOCAL_FIELD_CAPABILITY)
  assert spec.request_type is SpatialLocalFieldRequest
  assert spec.result_type is SpatialLocalFieldResult

  failed = SpatialLocalFieldChannel(
    field_id='pressure',
    semantic='static pressure',
    unit='Pa',
    sampling_method='nearest-cell',
    values=(None,),
    sample_status=(SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY),),
  )
  assert failed.values == (None,)
  with pytest.raises(ValueError, match='must contain a value'):
    SpatialLocalFieldChannel(
      field_id='pressure',
      semantic='static pressure',
      unit='Pa',
      sampling_method='nearest-cell',
      values=(None,),
      sample_status=(SampleStatus(code=SampleStatusCode.OK),),
    )
  ####
####


def test_engineering_flux_contract_is_discoverable_but_not_release_admitted() -> None:
  spec = get_supporting_capability_spec(ENGINEERING_FLUX_SECTION_CAPABILITY)
  assert spec is ENGINEERING_FLUX_SECTION_V1
  assert spec.request_type is EngineeringFluxSectionRequest
  assert spec.result_type is EngineeringFluxSectionResult
  manifest = json.loads((SCHEMA_ROOT / 'public_contract_extension_manifest_v1.json').read_text())
  gate = next(
    record for record in manifest['pending_support_gates']
    if record['wire_id'] == ENGINEERING_FLUX_SECTION_CAPABILITY.wire_id
  )
  assert gate['release_supported'] is False
  assert gate['status'] == 'straight-integral-provider-available-measurement-validation-pending'
####


def test_checked_in_invalid_fixture_is_rejected() -> None:
  with pytest.raises(ValueError, match='strictly increasing'):
    VisualSectionedTubeResult.model_validate_json(
      (FIXTURE_ROOT / 'invalid_visual_nonmonotonic.json').read_text(encoding='utf-8')
    )
  ####
####


def test_extension_manifest_preserves_freeze_and_records_typed_additions() -> None:
  freeze = json.loads((SCHEMA_ROOT / 'public_contract_freeze_v1.json').read_text(encoding='utf-8'))
  base_manifest_path = SCHEMA_ROOT / 'public_contract_manifest_v1.json'
  base_manifest = json.loads(base_manifest_path.read_text(encoding='utf-8'))
  assert hashlib.sha256(base_manifest_path.read_bytes()).hexdigest() == freeze['source_manifest_sha256']
  assert [record['wire_id'] for record in base_manifest['capabilities']] == [
    record['wire_id'] for record in freeze['capabilities']
  ]

  manifest = json.loads(
    (SCHEMA_ROOT / 'public_contract_extension_manifest_v1.json').read_text(encoding='utf-8')
  )
  assert manifest['schema_dialect'] == 'https://json-schema.org/draft/2020-12/schema'
  assert manifest['manifest_version'] == 'exhaust-plume-public-contract-extension-v1'
  assert manifest['base_freeze'] == {
    'freeze_id': freeze['freeze_id'],
    'manifest_path': 'schemas/public_contract_manifest_v1.json',
    'manifest_sha256': freeze['source_manifest_sha256'],
  }
  assert {record['wire_id'] for record in manifest['capabilities']} == {
    'plume.spatial.support@1',
    'plume.spatial.axisymmetric-zone-field@1',
    'plume.spatial.projected-area@1',
    'plume.visual.model-lane@1',
    'plume.image.spectral-radiance@1',
    'plume.spatial.local-field@1',
    'plume.engineering.flux-section@1',
  }
  capability_schemas = {
    record['wire_id']: (record['request_schema_id'], record['result_schema_id'])
    for record in manifest['capabilities']
  }
  assert capability_schemas['plume.spatial.support@1'] == (
    'spatial_support_v1',
    'spatial_support_result_v1',
  )
  assert capability_schemas['plume.spatial.projected-area@1'] == (
    'projected_area_v1',
    'projected_area_result_v1',
  )
  assert capability_schemas['plume.spatial.axisymmetric-zone-field@1'] == (
    'axisymmetric_zone_field_v1',
    'axisymmetric_zone_field_result_v1',
  )
  assert capability_schemas['plume.visual.model-lane@1'] == (
    'model_lane_visualization_v1',
    'model_lane_visualization_result_v1',
  )
  assert capability_schemas['plume.image.spectral-radiance@1'] == (
    'spectral_radiance_image_v1',
    'spectral_radiance_image_result_v1',
  )
  assert capability_schemas['plume.spatial.local-field@1'] == (
    'spatial_local_field_v1',
    'spatial_local_field_result_v1',
  )
  assert capability_schemas['plume.engineering.flux-section@1'] == (
    'engineering_flux_section_v1',
    'engineering_flux_section_result_v1',
  )
  assert manifest['unresolved_capabilities'] == []
  assert all(record['release_supported'] is False for record in manifest['unresolved_capabilities'])
  assert manifest['standalone_schema_ids'] == ['plume_flux_section_v1']
  assert manifest['standalone_fixtures'][0]['schema_id'] == 'plume_flux_section_v1'
  assert {
    (record['wire_id'], record['release_supported'], record['status'])
    for record in manifest['pending_support_gates']
  } == {
    ('plume.image.spectral-radiance@1', False, 'source-provider-and-observation-validation-pending'),
    ('plume.spatial.local-field@1', False, 'provider-observation-validation-pending'),
    ('plume.engineering.flux-section@1', False, 'straight-integral-provider-available-measurement-validation-pending'),
  }
  for record in (*manifest['schemas'], *manifest['fixtures'], *manifest['standalone_fixtures']):
    asset_path = ROOT / ('schemas' if record['file'].endswith('.schema.json') else 'fixtures/contracts') / record['file']
    assert hashlib.sha256(asset_path.read_bytes()).hexdigest() == record['sha256']
  ####
####


def test_checked_in_v1_assets_match_the_0_1_0a1_wire_baseline() -> None:
  recorded = {}
  for line in (ROOT / 'docs/release_gate_0.1.0a1.sha256').read_text(encoding='utf-8').splitlines():
    digest, relative_path = line.split(maxsplit=1)
    if relative_path.startswith(('schemas/', 'fixtures/contracts/')):
      recorded[relative_path] = digest
    ####
  ####
  assert recorded
  for relative_path, digest in recorded.items():
    assert hashlib.sha256((ROOT / relative_path).read_bytes()).hexdigest() == digest
  ####
####


def test_two_clean_generation_runs_are_byte_identical(tmp_path: Path) -> None:
  generated_roots = (tmp_path / 'first', tmp_path / 'second')
  environment = os.environ.copy()
  environment['PYTHONPATH'] = os.pathsep.join((str(ROOT / 'src'), str(ROOT / 'scripts')))
  for generated_root in generated_roots:
    subprocess.run(
      (
        sys.executable,
        'scripts/generate_public_contract_assets.py',
        '--schema-directory',
        str(generated_root / 'schemas'),
        '--fixture-directory',
        str(generated_root / 'fixtures/contracts'),
        '--manifest',
        str(generated_root / 'schemas/public_contract_extension_manifest_v1.json'),
      ),
      cwd=ROOT,
      env=environment,
      check=True,
      capture_output=True,
      text=True,
    )
  ####
  first_paths = _generated_asset_paths(generated_roots[0])
  second_paths = _generated_asset_paths(generated_roots[1])
  assert all(first.read_bytes() == second.read_bytes() for first, second in zip(first_paths, second_paths, strict=True))
####


def test_module_generation_matches_checked_in_assets(tmp_path: Path) -> None:
  environment = os.environ.copy()
  environment['PYTHONPATH'] = str(ROOT / 'src')
  root = tmp_path / 'module'
  subprocess.run(
    (
      sys.executable, '-m', 'scripts.generate_public_contract_assets',
      '--schema-directory', str(root / 'schemas'),
      '--fixture-directory', str(root / 'fixtures/contracts'),
      '--manifest', str(root / 'schemas/public_contract_extension_manifest_v1.json'),
    ),
    cwd=ROOT,
    env=environment,
    check=True,
    capture_output=True,
    text=True,
  )
  for generated in _generated_asset_paths(root):
    assert generated.read_bytes() == (ROOT / generated.relative_to(root)).read_bytes()
  ####
####
