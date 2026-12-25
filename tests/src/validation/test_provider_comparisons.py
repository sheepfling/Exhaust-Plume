from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest

from scripts.validate_provider_comparisons import (
  PROVIDER_BOUND_ASSET_MANIFEST_SCHEMA,
  PROVIDER_BOUND_EVIDENCE_SCHEMA,
  build_provider_comparison_preflight,
  build_comparison_plan,
  build_unimplemented_boundaries,
  execute_visual_feature_probe,
  load_provider_bound_evidence,
  load_fpa_count_observation,
  _alignment_archive_summary,
  _provider_bound_evidence_source_label,
  _validation_supplement_summary,
  _local_provider_inventory,
  verify_provider_bound_evidence_assets,
)
from scripts import validate_provider_comparisons as provider_cli
from exhaust_plume.validation.claims import (
  ComparisonEvidenceStatus,
  ProviderBoundComparisonEvidence,
)


@pytest.mark.parametrize('alias', ['direct', 'symlink', 'hardlink'])
def test_preflight_output_preserves_inputs(tmp_path, alias) -> None:
  import os

  source = tmp_path / 'corpus.zip'
  source.write_bytes(b'original')
  output = source if alias == 'direct' else tmp_path / 'report.json'
  if alias == 'symlink':
    output.symlink_to(source)
  elif alias == 'hardlink':
    os.link(source, output)
  ####
  with pytest.raises(SystemExit) as error:
    provider_cli.main(['--corpus', str(source), '--output', str(output)])
  ####
  assert error.value.code == 2
  assert source.read_bytes() == b'original'
####


def test_preflight_output_stays_outside_asset_root(tmp_path) -> None:
  root = tmp_path / 'assets'
  root.mkdir()
  with pytest.raises(SystemExit):
    provider_cli.main(['--corpus', str(tmp_path / 'corpus.zip'), '--provider-asset-root', str(root),
                       '--output', str(root / 'new.json')])
  ####
  assert not (root / 'new.json').exists()
####


def _observations() -> dict[str, Any]:
  return {
    'RP-HOTWAKE-001': {'mach_disk_relation': {'row_count': 606}},
    'RP-BSUV2-001': {'spectral_radiance': {'row_count': 13}},
    'RP-EMAP-RAD-001': {
      'uvvis_relative_spectrum': {'row_count': 758},
      'ftir_relative_envelopes': {'row_count': 708},
      'gardon_time_history': {'row_count': 922},
    },
    'RP-ALSI-001': {'thermal_comparison': {'row_count': 5}},
  }
####


def _providers() -> dict[str, Any]:
  return {
    'visual': {
      'provider_ids': ['plume.straight-analytical', 'plume.shock-cell-analytical'],
      'output_channels': ['core_radius_fraction', 'opacity_weight'],
    },
    'signature': {'provider_id': 'signature.table-lookup'},
    'optical': {
      'provider_ids': [],
      'output_fields': [
        'source_spectral_radiance',
        'background_transmittance',
        'optical_depth',
      ],
    },
    'focal_plane_array': {'provider_ids': []},
  }
####


def test_provider_comparisons_remain_blocked_without_required_observables() -> None:
  comparisons = build_comparison_plan(
    observations=_observations(),
    providers=_providers(),
    operator_crosswalk_status='pending',
  )

  assert [comparison['comparison_id'] for comparison in comparisons] == [
    'VIS-MVP-A-061',
    'SIG-MVP-A-043',
    'SIG-MVP-A-064',
    'SIG-MVP-A-066',
    'SIG-MVP-A-073',
    'RAY-MVP-A-044',
    'RAY-MVP-A-065',
    'RAY-MVP-A-067',
    'RAY-MVP-A-068',
    'RAY-MVP-A-074',
    'FPA-COUNT-OBS-001',
  ]
  assert all(comparison['comparison_status'] == 'blocked' for comparison in comparisons)
  assert all(comparison['claim_status'] == 'not_accepted' for comparison in comparisons)
  assert all(comparison['evidence_status'] == 'blocked' for comparison in comparisons)
  assert all(comparison['provider_bound_evidence'] is None for comparison in comparisons)
  assert len(comparisons) == 11
  assert {comparison['alignment_id'] for comparison in comparisons} == {
    'MVP-A-043',
    'MVP-A-044',
    'MVP-A-061',
    'MVP-A-064',
    'MVP-A-065',
    'MVP-A-066',
    'MVP-A-067',
    'MVP-A-068',
    'MVP-A-073',
    'MVP-A-074',
    'FPA-COUNT-OBS-001',
  }
  assert comparisons[0]['required_provider_outputs'] == [
    'mach_disk_position_m',
  ]
  assert any('operator namespace' in blocker for blocker in comparisons[0]['blockers'])
  fpa = comparisons[-1]
  assert fpa['required_measurement_space'] == 'adc-count-image'
  assert fpa['provider_ids'] == []
  assert fpa['claim_status'] == 'not_accepted'
####


def test_fpa_comparison_requires_measured_benchmark_binding() -> None:
  observations = _observations()
  observations['FPA-COUNT-OBS-001'] = {
    'benchmark_id': 'measured-fpa', 'source_data_sha256': 'a' * 64,
    'observation_sha256': 'e' * 64, 'comparable_pixel_count': 1,
  }
  providers = _providers()
  providers['focal_plane_array']['provider_ids'] = ['fpa-provider']
  evidence = _accepted_spectral_evidence().model_copy(update={
    'claim_id': 'FPA-COUNT-OBS-001', 'product_id': 'plume.image.spectral-radiance@1',
    'provider_id': 'fpa-provider', 'benchmark_id': 'measured-fpa',
    'external_operator_id': 'op.validation.fpa-count-image-comparison',
    'measurement_space': 'adc-count-image', 'metric_ids': ('metric.fpa.count_rmse',),
    'metric_results': {'metric.fpa.count_rmse': 0.0}, 'metric_tolerances': {'metric.fpa.count_rmse': 1.0},
    'source_asset_ids': ('source', 'observation'), 'source_asset_sha256': ('a' * 64, 'e' * 64),
  })
  comparisons = build_comparison_plan(
    observations=observations, providers=providers, operator_crosswalk_status='complete-scoped',
    provider_bound_evidence={'FPA-COUNT-OBS-001': evidence},
  )
  assert comparisons[-1]['claim_status'] == 'accepted'
  observations['FPA-COUNT-OBS-001']['source_data_sha256'] = 'd' * 64
  with pytest.raises(ValueError, match='measured count benchmark and source digest'):
    build_comparison_plan(
      observations=observations, providers=providers, operator_crosswalk_status='complete-scoped',
      provider_bound_evidence={'FPA-COUNT-OBS-001': evidence},
    )
  ####
####


def test_fpa_observation_summary_binds_typed_frame(tmp_path: Path) -> None:
  from exhaust_plume.validation.fpa_observation import FpaCountObservation

  frame = FpaCountObservation(
    observation_id='frame-1', benchmark_id='benchmark', case_id='case', sample_id='sample',
    source_id='source', source_data_sha256='a' * 64, frame_id='camera', time_s=0.0,
    width_px=2, height_px=1, counts=((10, 255),), validity_mask=((True, True),),
    saturated_mask=((False, True),), exposure_s=1.0, detector_response_id='detector',
    camera_optics_id='camera', camera_mapping_model_id='mapping', digitization_policy_id='adc',
    digitization_bit_depth=8,
  )
  path = tmp_path / 'frame.json'
  path.write_text(frame.model_dump_json(), encoding='utf-8')
  summary = load_fpa_count_observation(path)
  assert summary['observation_sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()
  assert summary['observation_content_sha256'] == frame.content_sha256
  assert summary['comparable_pixel_count'] == 1
  assert summary['source_data_sha256'] == frame.source_data_sha256
####


def test_downstream_boundaries_do_not_advertise_unimplemented_products() -> None:
  boundaries = build_unimplemented_boundaries(_providers())

  assert [boundary['product_id'] for boundary in boundaries] == [
    'plume.optical.spectral-ray-transfer@1',
    'plume.optical.spectral-ray-transfer@1',
    'plume.image.spectral-radiance@1',
  ]
  assert boundaries[0]['provider_ids'] == []
  assert boundaries[1]['provider_ids'] == ['plume.curved-gray-ray-transfer']
  assert boundaries[2]['provider_ids'] == []
  assert all(boundary['claim_status'] == 'not_accepted' for boundary in boundaries)
####


def test_operator_execution_diagnostics_do_not_promote_a_blocked_comparison() -> None:
  comparisons = build_comparison_plan(
    observations=_observations(),
    providers=_providers(),
    operator_crosswalk_status='pending',
    operator_executions={
      'SIG-MVP-A-066': {
        'status': 'partial-overlap-diagnostic',
        'coverage_fraction': 0.16,
      },
    },
  )

  comparison = next(item for item in comparisons if item['comparison_id'] == 'SIG-MVP-A-066')
  assert comparison['operator_execution']['status'] == 'partial-overlap-diagnostic'
  assert comparison['comparison_status'] == 'blocked'
  assert comparison['claim_status'] == 'not_accepted'
####


def _accepted_spectral_evidence() -> ProviderBoundComparisonEvidence:
  return ProviderBoundComparisonEvidence(
    evidence_id='evidence-064',
    claim_id='SIG-MVP-A-064',
    provider_id='signature.table-lookup',
    provider_version='1.0.0',
    provider_snapshot_id='signature-snapshot-1',
    product_id='plume.signature.spectral-radiant-intensity@1',
    benchmark_id='RP-EMAP-RAD-001',
    external_operator_id='operator.spectrum.peak_normalize_after_sensor_sampling',
    internal_operator_ids=(
      'op.sensor.spectral-sampling',
      'op.sensor.peak-normalize-spectrum',
    ),
    measurement_space='relative-shape',
    coordinate_frame_id='observer-frame',
    metric_ids=(
      'metric.signature.relative_shape_rmse',
      'metric.signature.band_location_error',
    ),
    metric_results={
      'metric.signature.relative_shape_rmse': 0.01,
      'metric.signature.band_location_error': 1.0e-9,
    },
    metric_tolerances={
      'metric.signature.relative_shape_rmse': 0.05,
      'metric.signature.band_location_error': 2.0e-9,
    },
    coverage={'observed_samples': 100, 'coverage_fraction': 1.0},
    source_asset_ids=('emap-spectrum',),
    source_asset_sha256=('a' * 64,),
    provider_output_ids=('signature-output',),
    provider_output_sha256=('b' * 64,),
    operator_manifest_sha256='c' * 64,
    validation_case_ids=('emap-validation-1',),
    uncertainty={'relative_shape_rmse': 0.005},
    applicability_domain={'wavelength_m': [5.0e-7, 8.5e-7]},
    status=ComparisonEvidenceStatus.ACCEPTED,
  )
####


def test_provider_bound_evidence_can_promote_only_a_matching_comparison() -> None:
  comparisons = build_comparison_plan(
    observations=_observations(),
    providers=_providers(),
    operator_crosswalk_status='complete-scoped',
    provider_bound_evidence={'SIG-MVP-A-064': _accepted_spectral_evidence()},
  )

  accepted = next(item for item in comparisons if item['comparison_id'] == 'SIG-MVP-A-064')
  blocked = next(item for item in comparisons if item['comparison_id'] == 'SIG-MVP-A-066')
  assert accepted['comparison_status'] == 'accepted'
  assert accepted['claim_status'] == 'accepted'
  assert accepted['evidence_status'] == 'accepted'
  assert accepted['provider_bound_evidence']['evidence_id'] == 'evidence-064'
  assert blocked['comparison_status'] == 'blocked'
  assert blocked['claim_status'] == 'not_accepted'
####


def test_provider_bound_evidence_requires_a_complete_operator_crosswalk() -> None:
  with pytest.raises(ValueError, match='complete-scoped operator crosswalk'):
    build_comparison_plan(
      observations=_observations(),
      providers=_providers(),
      operator_crosswalk_status='pending',
      provider_bound_evidence={'SIG-MVP-A-064': _accepted_spectral_evidence()},
    )
  ####
####


def test_provider_bound_evidence_must_bind_to_a_compared_provider() -> None:
  evidence = _accepted_spectral_evidence().model_copy(
    update={'provider_id': 'unrelated.provider.v1'}
  )
  with pytest.raises(ValueError, match='must match a comparison provider'):
    build_comparison_plan(
      observations=_observations(),
      providers=_providers(),
      operator_crosswalk_status='complete-scoped',
      provider_bound_evidence={'SIG-MVP-A-064': evidence},
    )
  ####
####


def test_accepted_provider_bound_evidence_must_match_measurement_space() -> None:
  evidence = _accepted_spectral_evidence().model_copy(
    update={'measurement_space': 'intrinsic-radiant-intensity'}
  )
  with pytest.raises(ValueError, match='measurement_space must match comparison'):
    build_comparison_plan(
      observations=_observations(),
      providers=_providers(),
      operator_crosswalk_status='complete-scoped',
      provider_bound_evidence={'SIG-MVP-A-064': evidence},
    )
  ####
####


def test_provider_bound_evidence_document_loads_by_claim_id(tmp_path) -> None:
  evidence = _accepted_spectral_evidence()
  path = tmp_path / 'provider-evidence.json'
  path.write_text(
    json.dumps({
      'schema_id': PROVIDER_BOUND_EVIDENCE_SCHEMA,
      'evidence': [evidence.model_dump(mode='json')],
    }),
    encoding='utf-8',
  )

  loaded = load_provider_bound_evidence(path)

  assert loaded == {'SIG-MVP-A-064': evidence}
####


def test_provider_bound_evidence_document_rejects_duplicate_claims(tmp_path) -> None:
  evidence = _accepted_spectral_evidence()
  path = tmp_path / 'provider-evidence.json'
  record = evidence.model_dump(mode='json')
  path.write_text(
    json.dumps({
      'schema_id': PROVIDER_BOUND_EVIDENCE_SCHEMA,
      'evidence': [record, record | {'evidence_id': 'evidence-064-copy'}],
    }),
    encoding='utf-8',
  )

  with pytest.raises(ValueError, match='duplicate claim_id'):
    load_provider_bound_evidence(path)
  ####
####


def test_provider_bound_evidence_document_rejects_unknown_top_level_fields(tmp_path) -> None:
  path = tmp_path / 'provider-evidence.json'
  path.write_text(
    json.dumps({
      'schema_id': PROVIDER_BOUND_EVIDENCE_SCHEMA,
      'evidence': [],
      'notes': 'not part of the schema',
    }),
    encoding='utf-8',
  )

  with pytest.raises(ValueError, match='only schema_id and evidence'):
    load_provider_bound_evidence(path)
  ####
####


def test_provider_bound_evidence_source_label_is_portable() -> None:
  assert _provider_bound_evidence_source_label(
    Path('/one/machine/provider-evidence.json')
  ) == 'provider-evidence.json'
  assert _provider_bound_evidence_source_label(
    Path('/another/machine/provider-evidence.json')
  ) == 'provider-evidence.json'
  assert _provider_bound_evidence_source_label(None) is None
####


def test_asset_verifier_rejects_ambiguous_evidence_identity(tmp_path) -> None:
  manifest = tmp_path / 'assets.json'
  manifest.write_text(json.dumps({
    'schema_id': PROVIDER_BOUND_ASSET_MANIFEST_SCHEMA,
    'assets': [],
  }), encoding='utf-8')
  evidence = _accepted_spectral_evidence()
  with pytest.raises(ValueError, match='mapping key must match claim_id'):
    verify_provider_bound_evidence_assets(
      {'wrong-claim': evidence}, asset_root=tmp_path, asset_manifest_path=manifest,
    )
  ####
  other = evidence.model_copy(update={'claim_id': 'other-claim'})
  with pytest.raises(ValueError, match='duplicate provider-bound evidence_id'):
    verify_provider_bound_evidence_assets(
      {evidence.claim_id: evidence, other.claim_id: other},
      asset_root=tmp_path, asset_manifest_path=manifest,
    )
  ####
####


def test_provider_bound_asset_manifest_verifies_every_referenced_digest(tmp_path) -> None:
  asset_root = tmp_path / 'assets'
  asset_root.mkdir()
  source = asset_root / 'source.csv'
  output = asset_root / 'provider-output.json'
  operator = asset_root / 'operator-manifest.json'
  source.write_text('source asset\n', encoding='utf-8')
  output.write_text('{"radiance": 1}\n', encoding='utf-8')
  operator.write_text('{"operator": "peak-normalize"}\n', encoding='utf-8')

  def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
  ####

  evidence = _accepted_spectral_evidence().model_copy(update={
    'source_asset_sha256': (digest(source),),
    'provider_output_sha256': (digest(output),),
    'operator_manifest_sha256': digest(operator),
  })
  manifest = tmp_path / 'provider-assets.json'
  manifest.write_text(
    json.dumps({
      'schema_id': PROVIDER_BOUND_ASSET_MANIFEST_SCHEMA,
      'assets': [
        {
          'evidence_id': evidence.evidence_id,
          'asset_id': evidence.source_asset_ids[0],
          'asset_kind': 'source',
          'relative_path': source.name,
          'sha256': digest(source),
        },
        {
          'evidence_id': evidence.evidence_id,
          'asset_id': evidence.provider_output_ids[0],
          'asset_kind': 'provider_output',
          'relative_path': output.name,
          'sha256': digest(output),
        },
        {
          'evidence_id': evidence.evidence_id,
          'asset_id': 'operator-manifest',
          'asset_kind': 'operator_manifest',
          'relative_path': operator.name,
          'sha256': digest(operator),
        },
      ],
    }),
    encoding='utf-8',
  )

  result = verify_provider_bound_evidence_assets(
    {'SIG-MVP-A-064': evidence},
    asset_root=asset_root,
    asset_manifest_path=manifest,
  )

  assert result['status'] == 'verified'
  assert result['asset_count'] == 3
  assert result['evidence_count'] == 1
####


def test_provider_bound_asset_manifest_rejects_tampered_file(tmp_path) -> None:
  asset_root = tmp_path / 'assets'
  asset_root.mkdir()
  source = asset_root / 'source.csv'
  output = asset_root / 'provider-output.json'
  operator = asset_root / 'operator-manifest.json'
  source.write_text('source asset\n', encoding='utf-8')
  output.write_text('{"radiance": 1}\n', encoding='utf-8')
  operator.write_text('{"operator": "peak-normalize"}\n', encoding='utf-8')

  def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
  ####

  evidence = _accepted_spectral_evidence().model_copy(update={
    'source_asset_sha256': (digest(source),),
    'provider_output_sha256': (digest(output),),
    'operator_manifest_sha256': digest(operator),
  })
  manifest = tmp_path / 'provider-assets.json'
  manifest.write_text(
    json.dumps({
      'schema_id': PROVIDER_BOUND_ASSET_MANIFEST_SCHEMA,
      'assets': [
        {
          'evidence_id': evidence.evidence_id,
          'asset_id': evidence.source_asset_ids[0],
          'asset_kind': 'source',
          'relative_path': source.name,
          'sha256': digest(source),
        },
        {
          'evidence_id': evidence.evidence_id,
          'asset_id': evidence.provider_output_ids[0],
          'asset_kind': 'provider_output',
          'relative_path': output.name,
          'sha256': digest(output),
        },
        {
          'evidence_id': evidence.evidence_id,
          'asset_id': 'operator-manifest',
          'asset_kind': 'operator_manifest',
          'relative_path': operator.name,
          'sha256': digest(operator),
        },
      ],
    }),
    encoding='utf-8',
  )
  output.write_text('{"radiance": 2}\n', encoding='utf-8')

  with pytest.raises(ValueError, match='digest mismatch'):
    verify_provider_bound_evidence_assets(
      {'SIG-MVP-A-064': evidence},
      asset_root=asset_root,
      asset_manifest_path=manifest,
    )
  ####
####


def test_preflight_fails_closed_for_accepted_evidence_without_asset_manifest(
  tmp_path,
  monkeypatch,
) -> None:
  evidence = _accepted_spectral_evidence()
  evidence_path = tmp_path / 'provider-evidence.json'
  evidence_path.write_text(
    json.dumps({
      'schema_id': PROVIDER_BOUND_EVIDENCE_SCHEMA,
      'evidence': [evidence.model_dump(mode='json')],
    }),
    encoding='utf-8',
  )
  monkeypatch.setattr(
    'scripts.validate_provider_comparisons.preflight_corpus',
    lambda _path: {
      'status': 'preflight-valid-pending-release-gates',
      'archive': {},
      'operator_reconciliation': {'crosswalk_status': 'complete-scoped'},
    },
  )

  report = build_provider_comparison_preflight(
    tmp_path / 'not-used-by-mocked-preflight.zip',
    provider_bound_evidence_path=evidence_path,
  )

  assert report['status'] == 'blocked-invalid-provider-evidence'
  assert report['provider_bound_asset_verification']['status'] == 'blocked'
  assert 'asset manifest' in report['release_blockers'][0]
####


@pytest.mark.parametrize('missing', [True, False])
def test_preflight_reports_invalid_fpa_observation(tmp_path, monkeypatch, missing) -> None:
  monkeypatch.setattr(
    'scripts.validate_provider_comparisons.preflight_corpus',
    lambda _path: {'status': 'preflight-valid-pending-release-gates', 'archive': {}},
  )
  observation = tmp_path / 'observation.json'
  if not missing:
    observation.write_text('{"counts": []}', encoding='utf-8')
  ####
  corpus = tmp_path / 'corpus.zip'
  with ZipFile(corpus, 'w'):
    pass
  ####
  monkeypatch.setattr('scripts.validate_provider_comparisons.summarize_corpus_observations', lambda _: {})
  report = build_provider_comparison_preflight(corpus, fpa_observation_path=observation)
  assert report['status'] == 'blocked-invalid-fpa-observation'
  assert report['release_ready'] is False
  assert report['errors']
  assert report['comparisons'] == []
####


def test_provider_cli_require_ready_fails_for_pending_comparisons(tmp_path, monkeypatch, capsys) -> None:
  monkeypatch.setattr(provider_cli, 'build_provider_comparison_preflight', lambda *args, **kwargs: {
    'status': 'comparisons-recorded-pending-provider-bindings', 'release_ready': False,
  })
  args = ['--corpus', str(tmp_path / 'corpus.zip')]
  assert provider_cli.main(args) == 0
  assert provider_cli.main([*args, '--require-ready']) == 1
  capsys.readouterr()
####


def test_alignment_archive_intake_is_explicit_when_not_supplied() -> None:
  result = _alignment_archive_summary(None)

  assert result['archive_id'] == 'mvp-validation-alignment-v1'
  assert result['filename'] == 'plume_mvp_validation_alignment_v1.zip'
  assert result['status'] == 'not-provided'
  assert result['actual_sha256'] is None
  assert result['errors'] == ['alignment archive path was not supplied']
####


def test_alignment_archive_intake_reports_missing_path(tmp_path) -> None:
  result = _alignment_archive_summary(tmp_path / 'alignment.zip')

  assert result['status'] == 'missing'
  assert result['actual_sha256'] is None
  assert result['errors'] == ['archive file does not exist']
####


def test_primary_rotor_outwash_supplement_is_digest_bound_and_nonpromoting(
  tmp_path: Path,
) -> None:
  repository_root = Path(__file__).resolve().parents[3]
  supplement_path = (
    repository_root
    / 'docs'
    / 'validation'
    / 'supplements'
    / 'rw_ige_001_primary_v1.zip'
  )
  summary = _validation_supplement_summary(supplement_path)

  assert summary['status'] == 'verified-supporting-data-only'
  assert summary['actual_sha256'] == summary['expected_sha256']
  assert summary['benchmark_id'] == 'RW-IGE-001'
  assert summary['record_count'] == 355
  assert summary['quality_flag_counts'] == {
    'digitized_marker': 331,
    'digitized_marker_overlap': 16,
    'digitized_marker_edge_clipped': 7,
    'author_reconstructed_occluded_marker': 1,
  }
  assert summary['product_acceptance_eligible'] is False
  assert summary['claim_status'] == 'not_accepted'

  altered_path = tmp_path / 'altered-supplement.zip'
  altered_path.write_bytes(supplement_path.read_bytes() + b'altered')
  altered = _validation_supplement_summary(altered_path)
  assert altered['status'] == 'hash-mismatch'
  assert altered['product_acceptance_eligible'] is False
####


def test_registered_validation_supplement_is_visible_when_not_supplied() -> None:
  summary = _validation_supplement_summary(None)

  assert summary['supplement_id'] == 'rw-ige-001-primary-v1'
  assert summary['status'] == 'not-provided'
  assert summary['actual_sha256'] is None
  assert summary['product_acceptance_eligible'] is False
####


def test_visual_feature_probe_reports_missing_feature_and_branch_contract() -> None:
  result = execute_visual_feature_probe(
    _observations(),
    _providers(),
  )

  assert result['status'] == 'blocked-missing-provider-feature'
  assert result['claim_status'] == 'not_accepted'
  assert result['comparison_method'] == 'branch-aware-no-extrapolation'
  assert result['observed_point_count'] == 606
  assert result['observed_branch_id_field_present'] is False
  assert result['missing_provider_outputs'] == [
    'mach_disk_position_m',
  ]
  assert result['comparison_operator_id'] == 'op.visual.feature-series.no-extrapolation-v1'
  assert result['visual_feature_series_schema'] == 'exhaust-plume.visual-feature-series@1'
  assert 'coordinate_frame_id' in result['required_series_metadata']
  assert 'one_sigma_uncertainty_when_available' in result['required_series_metadata']
  assert 'never treat missing uncertainty as zero' in result['uncertainty_policy']
####


def test_visual_feature_probe_keeps_diagnostic_provider_series_unaccepted() -> None:
  providers = _providers()
  diagnostic_series = {
    'feature_id': 'centerline_compression_endpoint_proxy_m',
    'branch_ids': ['underexpanded'],
    'measurement_space': 'physical-geometry-diagnostic',
  }
  providers['visual']['feature_outputs'] = []
  providers['visual']['diagnostic_feature_outputs'] = [
    'centerline_compression_endpoint_proxy_m',
  ]
  providers['visual']['diagnostic_feature_series'] = [diagnostic_series]

  result = execute_visual_feature_probe(_observations(), providers)

  assert result['status'] == 'blocked-missing-provider-feature'
  assert result['claim_status'] == 'not_accepted'
  assert result['missing_provider_outputs'] == ['mach_disk_position_m']
  assert result['diagnostic_provider_outputs'] == [
    'centerline_compression_endpoint_proxy_m',
  ]
  assert result['diagnostic_provider_feature_series'] == [diagnostic_series]
  assert 'diagnostic-only' in result['reason']
####


def test_visual_feature_probe_distinguishes_physical_output_from_unbound_sample() -> None:
  providers = _providers()
  providers['visual']['feature_outputs'] = ['mach_disk_position_m']

  result = execute_visual_feature_probe(_observations(), providers)

  assert result['status'] == 'not-executed-provider-sample-not-bound'
  assert result['missing_provider_outputs'] == []
  assert result['observed_branch_id_field_present'] is False
  assert 'branch crosswalk' in result['reason']
####


def test_local_provider_inventory_separates_diagnostic_proxy_outputs() -> None:
  visual = _local_provider_inventory()['visual']

  assert visual['feature_outputs'] == []
  assert visual['diagnostic_feature_outputs'] == [
    'centerline_compression_endpoint_proxy_m',
  ]
  assert visual['diagnostic_feature_series'][0]['feature_id'] == (
    'centerline_compression_endpoint_proxy_m'
  )
####
