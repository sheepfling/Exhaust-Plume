from __future__ import annotations

import json
from pathlib import Path
import pytest

from scripts import validate_product_lanes
from scripts.validate_product_lanes import (
  _local_product_checks_passed,
  _external_summary,
  _run_cross_product_consistency,
  _run_curved_optical_lane,
  _run_fpa_boundary,
  _run_mission_time_product_lane,
  _run_model_visualization_lanes,
  _run_optical_lane,
  _run_signature_lane,
  _run_visual_lane,
)


@pytest.mark.parametrize('module_name', ['product', 'alignment'])
@pytest.mark.parametrize('alias', ['direct', 'symlink', 'hardlink'])
def test_validation_output_preserves_archive_inputs(tmp_path, module_name, alias) -> None:
  import os
  from scripts import validate_external_corpus_alignment

  source = tmp_path / 'archive.zip'
  source.write_bytes(b'original')
  output = source if alias == 'direct' else tmp_path / 'report.json'
  if alias == 'symlink':
    output.symlink_to(source)
  elif alias == 'hardlink':
    os.link(source, output)
  ####
  module = validate_product_lanes if module_name == 'product' else validate_external_corpus_alignment
  with pytest.raises(SystemExit) as error:
    module.main(['--corpus', str(source), '--output', str(output)])
  ####
  assert error.value.code == 2
  assert source.read_bytes() == b'original'
####


def test_product_report_output_matches_stdout_and_preserves_acceptance_boundary(tmp_path, capsys, monkeypatch) -> None:
  monkeypatch.setattr(validate_product_lanes, '_run_check', lambda name, function: {'lane_id': name})
  monkeypatch.setattr(validate_product_lanes, '_local_product_checks_passed', lambda lanes, curved: True)
  monkeypatch.setattr(validate_product_lanes, '_external_summary', lambda *args, **kwargs: {'status': 'unavailable'})
  output = tmp_path / 'report.json'
  assert validate_product_lanes.main(['--output', str(output)]) == 0
  serialized = output.read_text(encoding='utf-8')
  assert capsys.readouterr().out == serialized
  report = json.loads(serialized)
  assert report['local_status'] == 'passed'
  assert report['external_status'] == 'comparison-pending'
  assert report['release_ready'] is False
####


def test_product_report_check_does_not_overwrite_record(tmp_path, capsys, monkeypatch) -> None:
  monkeypatch.setattr(validate_product_lanes, '_run_check', lambda name, function: {'lane_id': name})
  monkeypatch.setattr(validate_product_lanes, '_local_product_checks_passed', lambda lanes, curved: True)
  monkeypatch.setattr(validate_product_lanes, '_external_summary', lambda *args, **kwargs: {})
  record = tmp_path / 'record.json'
  assert validate_product_lanes.main(['--output', str(record)]) == 0
  capsys.readouterr()
  original = record.read_bytes()
  assert validate_product_lanes.main(['--check', str(record)]) == 0
  record.write_bytes(b'changed')
  assert validate_product_lanes.main(['--check', str(record)]) == 1
  assert record.read_bytes() == b'changed'
  record.write_bytes(original)
  assert validate_product_lanes.main(['--check', str(tmp_path / 'missing')]) == 1
  assert record.read_bytes() == original
####


def test_local_product_gate_requires_curved_diagnostic_contract_checks() -> None:
  required = tuple({'lane_id': lane, 'status': status} for lane, status in (
    ('shock-cell-basic-v1', 'passed'),
    ('signature-table-mvp-v1', 'passed'),
    ('optical-transfer-v1', 'passed'),
    ('ray-to-signature-consistency-v1', 'passed'),
    ('focal-plane-array-v1', 'boundary-validated-downstream'),
    ('mission-time-product-composition-v1', 'passed'),
  ))
  required[0]['standardized_model_lanes'] = _run_model_visualization_lanes()
  curved = {
    'lane_id': 'curved-optical-transfer-v1',
    'status': 'diagnostic-only',
    'provider_identity_passed': True,
    'transfer_contract_passed': True,
    'deterministic_serialization': True,
    'spatial_refinement': {'passed': False},
  }
  assert _local_product_checks_passed(required, curved)
  assert not _local_product_checks_passed((), curved)
  assert not _local_product_checks_passed(required[:-1], curved)
  assert not _local_product_checks_passed((*required[:-1], required[0]), curved)
  assert not _local_product_checks_passed(
    (*required[:-1], required[-1] | {'status': 'boundary-validated-downstream'}), curved,
  )
  assert not _local_product_checks_passed(required, curved | {'lane_id': 'other'})
  for field in ('provider_identity_passed', 'transfer_contract_passed', 'deterministic_serialization'):
    assert not _local_product_checks_passed(required, {**curved, field: False})
  ####
  assert not _local_product_checks_passed(required, {**curved, 'status': 'failed'})
  visual = required[0]
  for field, value in (
    ('status', 'failed'), ('lanes', []), ('bundle_count', 0),
    ('common_bundle_shape_passed', False), ('claim_separation_passed', False),
    ('deterministic_bundle_serialization_passed', False),
  ):
    broken = {**visual, 'standardized_model_lanes': {**visual['standardized_model_lanes'], field: value}}
    assert not _local_product_checks_passed((broken, *required[1:]), curved)
  ####
  assert not _local_product_checks_passed(({'lane_id': visual['lane_id'], 'status': 'passed'}, *required[1:]), curved)
####


def test_external_summary_redacts_machine_local_archive_path(monkeypatch) -> None:
  alignment_summary = {
    'archive_id': 'mvp-validation-alignment-v1',
    'filename': 'plume_mvp_validation_alignment_v1.zip',
    'expected_sha256': 'a' * 64,
    'actual_sha256': 'a' * 64,
    'status': 'verified',
    'member_count': 16,
    'unsafe_members': [],
    'duplicate_members': [],
    'errors': [],
  }
  monkeypatch.setattr(
    validate_product_lanes,
    'preflight_corpus',
    lambda _, *, alignment_path: {
      'status': 'preflight-valid-pending-release-gates',
      'archive': {'path': '/machine-specific/archive.zip', 'status': 'verified'},
      'alignment_archive': alignment_summary,
      'content_counts': {},
      'alignment': {'validation_gate_statuses': {}},
      'operator_reconciliation': {'crosswalk_status': 'pending'},
      'release_blockers': [],
    },
  )

  summary = _external_summary(
    Path('/machine-specific/archive.zip'),
    alignment_path=Path('/machine-specific/alignment.zip'),
  )

  assert summary['archive'] == {'status': 'verified'}
  assert summary['alignment_archive'] == alignment_summary
  assert summary['alignment_archive_verified'] is True
####


def test_external_summary_retains_alignment_blocker_when_archive_does_not_verify(
    monkeypatch,
) -> None:
  blockers = [
    'provider-specific comparisons remain unaccepted',
    'separately named MVP alignment archive is not yet verified',
  ]
  monkeypatch.setattr(
    validate_product_lanes,
    'preflight_corpus',
    lambda _, *, alignment_path: {
      'status': 'preflight-valid-pending-release-gates',
      'archive': {'path': '/machine-specific/archive.zip', 'status': 'verified'},
      'alignment_archive': {'status': 'hash-mismatch'},
      'content_counts': {},
      'alignment': {'validation_gate_statuses': {}},
      'operator_reconciliation': {},
      'release_blockers': blockers,
    },
  )

  summary = _external_summary(
    Path('/machine-specific/archive.zip'),
    alignment_path=Path('/machine-specific/wrong-alignment.zip'),
  )

  assert summary['alignment_archive_verified'] is False
  assert summary['release_blockers'] == blockers
####


def test_visual_lane_local_acceptance_is_separate_from_external_comparison() -> None:
  report = _run_visual_lane()
  assert report['status'] == 'passed'
  assert report['contract_conformance'] is True
  assert report['provider_ids'] == [
    'plume.straight-analytical',
    'plume.shock-cell-analytical',
  ]
  assert {entry['provider_id'] for entry in report['provider_reports']} == set(report['provider_ids'])
  assert report['local_geometry_invariants'] == 'passed'
  assert all(
    entry['local_geometry_invariants']['status'] == 'passed'
    for entry in report['provider_reports']
  )
  shock_provider = next(
    entry
    for entry in report['provider_reports']
    if entry['provider_id'] == 'plume.shock-cell-analytical'
  )
  assert shock_provider['feature_outputs'] == []
  assert shock_provider['diagnostic_feature_outputs'] == [
    'centerline_compression_endpoint_proxy_m',
  ]
  assert shock_provider['diagnostic_feature_series']['feature_id'] == (
    'centerline_compression_endpoint_proxy_m'
  )
  assert shock_provider['diagnostic_feature_series']['branch_ids'] == [
    'underexpanded',
    'underexpanded',
    'underexpanded',
  ]
  assert report['external_comparison']['status'] == 'pending'
####


def test_all_five_model_visualization_lanes_are_checked_as_one_bundle_contract() -> None:
  report = _run_model_visualization_lanes()

  assert report['status'] == 'passed'
  assert report['bundle_count'] == 5
  assert report['lanes'] == [
    'shock-cell-basic-v1',
    'shock-cell-reduced-order-v1',
    'straight-integral-v1',
    'washed-integral-v1',
    'planar-moc-primitives-v1',
  ]
  assert report['common_bundle_shape_passed'] is True
  assert report['claim_separation_passed'] is True
  assert report['deterministic_bundle_serialization_passed'] is True
  assert report['production_claim_allowed'] == {
    'shock-cell-basic-v1': False,
    'shock-cell-reduced-order-v1': False,
    'straight-integral-v1': False,
    'washed-integral-v1': False,
    'planar-moc-primitives-v1': False,
  }
  assert 'all five bundles are non-production' in report['claim_ceiling']
  assert 'basic shock-cell lane is unverified' in report['claim_ceiling']
  assert report['external_comparison']['status'] == 'pending'
####


def test_mission_time_validator_binds_visual_signature_and_fpa_products() -> None:
  report = _run_mission_time_product_lane()

  assert report['status'] == 'passed'
  assert report['mission_times_s'] == [0.0, 5.0, 10.0]
  assert report['visualization']['status'] == 'passed'
  assert report['visualization']['snapshot_times_s'] == [0.0, 5.0, 10.0]
  assert report['signature']['status'] == 'passed'
  assert report['signature']['heatmap_time_s'] == 5.0
  assert report['signature']['heatmap_valid_direction_count'] == 2
  assert report['focal_plane_array']['status'] == 'passed'
  assert report['focal_plane_array']['midpoint_exposure_s'] == 1.5
  assert report['focal_plane_array']['selected_pixel_valid'] is True
  assert report['external_comparison']['status'] == 'pending'
####


def test_signature_lane_local_interpolation_and_lte_source_acceptance_are_separate() -> None:
  report = _run_signature_lane()
  assert report['status'] == 'passed'
  assert report['contract_interpolation_passed'] is True
  assert report['local_contract_invariants']['status'] == 'passed'
  assert report['explicit_lte_line_source']['status'] == 'passed'
  assert report['explicit_lte_line_source']['radiation_claim'] == 'spectral_engineering'
  assert report['explicit_lte_line_source']['optical_profile_mode'] == 'lte-line-by-line-voigt'
  assert report['explicit_lte_line_source']['source_model'] == 'LTE-Planck-source-with-caller-bound-population'
  assert 'explicit-lte-population-closure' in report['explicit_lte_line_source']['claim_status']
  assert report['explicit_lte_line_source']['production_claim_allowed'] == 'false'
  assert report['asset_sha256']
  assert report['measurement_space_operators']['sensor_space_probe']['status'] == 'passed'
  assert report['measurement_space_operators']['measurement_space_guard']['status'] == 'passed'
  assert report['measurement_space_operators']['measurement_space_guard']['cross_space_status'] == 'blocked-measurement-space-mismatch'
  assert report['external_comparison']['status'] == 'pending'
####


def test_optical_lane_passes_analytic_gray_transfer_without_promoting_external_claims() -> None:
  report = _run_optical_lane()

  assert report['status'] == 'passed'
  assert report['provider_id'] == 'plume.gray-ray-transfer'
  assert report['analytic_slab_and_chord_passed'] is True
  assert report['spatial_refinement']['passed'] is True
  assert report['spatial_refinement']['straight_exact_chord_lengths_m'] == [
    2.0,
    2.0,
    2.0,
    2.0,
  ]
  assert report['spectral_refinement']['passed'] is True
  assert report['deterministic_serialization'] is True
  assert report['sensor_space_operators']['status'] == 'passed'
  assert report['external_comparison']['status'] == 'pending'
####


def test_curved_optical_lane_is_explicitly_diagnostic_only() -> None:
  report = _run_curved_optical_lane()

  assert report['status'] == 'diagnostic-only'
  assert report['provider_id'] == 'plume.curved-gray-ray-transfer'
  assert report['provider_identity_passed'] is True
  assert report['transfer_contract_passed'] is True
  assert report['spatial_refinement']['passed'] is True
  assert report['spatial_refinement']['status'] == 'analytic-reference-converged'
  assert report['spatial_refinement']['error_decreases_each_refinement'] is True
  assert report['spatial_refinement']['final_error_within_tolerance'] is True
  assert report['external_comparison']['status'] == 'pending'
####


def test_main_fails_when_a_diagnostic_lane_check_fails(monkeypatch, capsys) -> None:
  def fake_run_check(name, _function):
    status = 'failed' if name == 'curved-optical-transfer-v1' else 'passed'
    if name == 'focal-plane-array-v1':
      status = 'boundary-validated-downstream'
    ####
    return {'lane_id': name, 'status': status}
  ####

  monkeypatch.setattr(validate_product_lanes, '_run_check', fake_run_check)

  assert validate_product_lanes.main([]) == 1
  report = json.loads(capsys.readouterr().out)
  assert report['local_status'] == 'failed'
  assert report['lanes']['curved_optical']['status'] == 'failed'
####


def test_fpa_boundary_does_not_advertise_an_unimplemented_provider() -> None:
  report = _run_fpa_boundary()
  assert report['status'] == 'boundary-validated-downstream'
  assert report['provider_advertised'] is False
  assert report['ray_provider_prerequisite_present'] is True
  assert report['pixel_detector_contract_passed'] is True
  assert report['camera_optics_contract_passed'] is True
  assert report['digitization_contract_passed'] is True
  assert report['noise_sampling_contract_passed'] is True
  assert report['noise_realization_operator_id'] == 'op.sensor.fpa-noise-realization'
  assert report['noise_realization_full_well_capacity_e'] is None
  assert report['noise_realization_detector_saturated_mask'] == ((False, False),)
  assert report['noise_sample_digitization_operator_id'] == 'op.sensor.fpa-noise-digitization'
  assert report['noise_sample_digitized_detector_saturated_mask'] == ((False, False),)
  assert len(report['noise_sample_digitized_content_sha256']) == 64
  assert report['visualization_projection_contract_passed'] is True
  assert report['visualization_operator_ids'] == (
    'op.sensor.fpa-pixel-detector',
    'op.sensor.fpa-digitization',
  )
  assert report['visualization_selected_pixel']['column_index'] == 1
  assert report['source_semantics'] == 'source-only'
####


def test_ray_to_signature_consistency_is_synthetic_and_lineage_preserving() -> None:
  report = _run_cross_product_consistency()
  assert report['status'] == 'passed'
  assert report['orthographic_area_integration_passed'] is True
  assert report['miss_group_zero_passed'] is True
  assert report['snapshot_lineage_preserved'] is True
  assert report['external_comparison']['status'] == 'synthetic-only'
####
