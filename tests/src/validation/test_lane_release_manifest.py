from __future__ import annotations

import base64
import csv
import json
import io
import tarfile
import os

import pytest
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import scripts.validate_lane_releases as lane_release_validator
from scripts.validate_lane_releases import build_lane_release_manifest


def test_release_report_check_preserves_record_and_readiness_gate(tmp_path, monkeypatch) -> None:
  report = {'checks': {'low_fidelity_promotion_detected': False}, 'umbrella_release': {'release_ready': False}}
  monkeypatch.setattr(lane_release_validator, 'build_lane_release_manifest', lambda **kwargs: report)
  record = tmp_path / 'release.json'
  assert lane_release_validator.main(['--output', str(record)]) == 0
  original = record.read_bytes()
  assert lane_release_validator.main(['--check', str(record)]) == 0
  assert lane_release_validator.main(['--check', str(record), '--require-ready']) == 1
  record.write_bytes(b'stale')
  assert lane_release_validator.main(['--check', str(record)]) == 1
  assert record.read_bytes() == b'stale'
  assert lane_release_validator.main(['--check', str(tmp_path / 'missing')]) == 1
  record.write_bytes(original)
####


def test_lane_release_manifest_separates_local_release_from_external_acceptance() -> None:
  report = build_lane_release_manifest()
  lanes = {lane['lane_id']: lane for lane in report['lanes']}

  assert report['checks']['low_fidelity_promotion_detected'] is False
  assert report['checks']['fpa_provider_guard_passed'] is True
  assert report['checks']['mission_time_composition_passed'] is True
  assert report['umbrella_release']['release_ready'] is False
  assert report['mission_time_composition']['lane_id'] == 'mission-time-product-composition-v1'
  assert report['mission_time_composition']['mission_times_s'] == [0.0, 5.0, 10.0]
  assert 'direct provider contracts' in report['provider_capability_scope']
  signature_composition_lanes = {
    lane_id
    for composition in report['downstream_signature_compositions']
    for lane_id in composition['source_model_lanes']
  }
  assert 'shock-cell-basic-v1' in signature_composition_lanes
  assert all(
    composition['production_claim_allowed'] is False
    and composition['fpa_source_eligible'] is False
    for composition in report['downstream_signature_compositions']
  )

  assert lanes['shock-cell-basic-v1']['local_release_status'] == 'not-released-validation-pending'
  assert lanes['shock-cell-basic-v1']['local_release_ready'] is False
  assert lanes['shock-cell-basic-v1']['external_validation_status'] == 'pending'
  assert lanes['shock-cell-basic-v1']['claim_ceiling']
  assert lanes['signature-table-mvp-v1']['local_release_status'] == 'scoped-local-release'
  assert lanes['signature-table-mvp-v1']['external_validation_status'] == 'pending'
  assert lanes['optical-transfer-v1']['local_release_status'] == 'scoped-local-release'
  assert lanes['curved-optical-transfer-v1']['product_report_status'] == 'diagnostic-only'
  assert lanes['curved-optical-transfer-v1']['local_release_status'] == 'not-released-validation-pending'
  assert lanes['curved-optical-transfer-v1']['external_validation_status'] == 'pending'
  assert lanes['focal-plane-array-v1']['local_release_status'] == 'scoped-downstream-boundary'
  assert lanes['focal-plane-array-v1']['provider_ids'] == []

  assert lanes['planar-moc-primitives-v1']['local_release_ready'] is False
  assert lanes['shock-cell-reduced-order-v1']['local_release_ready'] is False
  assert lanes['washed-integral-v1']['local_release_status'] == 'scoped-local-release'
  assert lanes['washed-integral-v1']['product_evidence_source'] == (
    'committed-product-report.lanes.visual.standardized_model_lanes'
  )
####


def test_lane_manifest_binds_the_validated_code_or_audited_follow_on() -> None:
  freeze = json.loads(
    Path('docs/validation/release_freeze_v1.json').read_text(encoding='utf-8'),
  )
  assert freeze['head_commit'] == freeze['validated_code_commit']
  report = build_lane_release_manifest()
  assert report['source_commit'] == freeze['validated_code_commit']
  provenance = report['release_provenance']
  assert provenance['recorded_freeze_head_commit'] == freeze['head_commit']
  assert provenance['validated_code_commit'] == freeze['validated_code_commit']
  assert report['checks']['release_freeze_matches_candidate_head'] is (
    provenance['candidate_head_commit'] == freeze['head_commit']
  )
  assert report['checks']['documentation_only_follow_on_verified'] is (
    provenance['documentation_only_follow_on_verified'] is True
  )
  assert provenance['candidate_head_matches_validated_code_commit'] is (
    provenance['candidate_head_commit'] == freeze['validated_code_commit']
  )
  assert report['checks']['candidate_worktree_clean'] is (
    provenance['candidate_worktree_clean'] is True
  )
####


def test_lane_manifest_requires_alignment_archive_bytes_for_this_run() -> None:
  report = build_lane_release_manifest()
  evidence = report['alignment_archive_evidence']

  assert report['checks']['alignment_archive_verified'] is False
  assert evidence['payload_supplied'] is False
  assert evidence['status'] == 'unverified'
  assert 'alignment archive path was not supplied for this release run' in evidence['errors']
  assert lane_release_validator.ALIGNMENT_ARCHIVE_NOT_VERIFIED_BLOCKER in (
    report['umbrella_release']['blockers']
  )
  assert report['checks']['provider_preflight_release_ready'] is False
  assert report['umbrella_release']['release_ready'] is False
####


def test_lane_manifest_binds_preflight_digest_to_supplied_archive_bytes(
  tmp_path: Path,
  monkeypatch,
) -> None:
  archive_path = tmp_path / 'plume_mvp_validation_alignment_v1.zip'
  with ZipFile(archive_path, 'w') as archive:
    for index in range(16):
      archive.writestr(f'member-{index}.txt', f'payload-{index}')
    ####
  ####
  digest = sha256(archive_path.read_bytes()).hexdigest()
  read_json = lane_release_validator._read_json

  def read_json_with_current_archive_digest(path: Path) -> dict:
    payload = read_json(path)
    if path == lane_release_validator.CORPUS_INTAKE_MANIFEST_PATH:
      record = next(
        item for item in payload['archives']
        if item['archive_id'] == lane_release_validator.ALIGNMENT_ARCHIVE_ID
      )
      record['sha256'] = digest
    ####
    if path == lane_release_validator.PROVIDER_PREFLIGHT_PATH:
      record = payload['alignment_archive']
      record['expected_sha256'] = digest
      record['actual_sha256'] = digest
    ####
    return payload
  ####

  monkeypatch.setattr(
    lane_release_validator,
    '_read_json',
    read_json_with_current_archive_digest,
  )

  report = build_lane_release_manifest(alignment_archive_path=archive_path)
  evidence = report['alignment_archive_evidence']

  assert report['checks']['alignment_archive_verified'] is True
  assert evidence['actual_sha256'] == digest
  assert evidence['verified_for_this_run'] is True
  assert lane_release_validator.ALIGNMENT_ARCHIVE_NOT_VERIFIED_BLOCKER not in (
    report['umbrella_release']['blockers']
  )
  assert report['umbrella_release']['release_ready'] is False
####


def test_changed_paths_preserve_git_path_bytes(tmp_path, monkeypatch) -> None:
  import subprocess

  def git(*args):
    return subprocess.run(['git', '-C', str(tmp_path), *args], check=True, capture_output=True).stdout
  ####

  git('init', '-q')
  git('config', 'user.name', 'Test')
  git('config', 'user.email', 'test@example.invalid')
  git('commit', '--allow-empty', '-qm', 'base')
  base = git('rev-parse', 'HEAD').decode().strip()
  (tmp_path / 'line\rbreak.txt').write_text('content')
  git('add', '.')
  git('commit', '-qm', 'candidate')
  candidate = git('rev-parse', 'HEAD').decode().strip()
  monkeypatch.setattr(lane_release_validator, 'REPO_ROOT', tmp_path)
  assert lane_release_validator._git_changed_paths(base, candidate) == {'line\rbreak.txt'}
####


def test_mission_time_release_rejects_malformed_schedules() -> None:
  record = {
    'lane_id': lane_release_validator.MISSION_TIME_LANE_ID,
    'mission_times_s': [0.0, 5.0, 10.0],
    'status': 'passed',
    'visualization': {'status': 'passed'},
    'signature': {'status': 'passed'},
    'focal_plane_array': {'status': 'passed'},
  }
  assert lane_release_validator._mission_time_composition_status(
    {'lanes': {'mission_time': record}},
  )[1]
  for schedule in (None, 0, '0510', [False, 5.0, 10.0], [0.0, 5.0]):
    invalid = record | {'mission_times_s': schedule}
    assert not lane_release_validator._mission_time_composition_status(
      {'lanes': {'mission_time': invalid}},
    )[1]
  ####
####


def test_product_acceptance_requires_each_independent_bound_comparison() -> None:
  comparisons = [
    {
      'comparison_id': f'comparison-{index}',
      'product_id': product_id,
      'benchmark_id': 'benchmark',
      'measurement_operator_id': 'operator',
      'required_measurement_space': 'test-space',
      'provider_ids': ['provider'],
      'metric_ids': ['rmse'],
      'comparison_status': 'accepted',
      'claim_status': 'accepted',
      'evidence_status': 'accepted',
      'provider_bound_evidence': {
        'evidence_id': f'evidence-{index}', 'claim_id': f'comparison-{index}',
        'product_id': product_id, 'benchmark_id': 'benchmark',
        'external_operator_id': 'operator', 'provider_id': 'provider',
        'provider_version': '1', 'provider_snapshot_id': 'snapshot',
        'internal_operator_ids': ['internal'], 'measurement_space': 'test-space',
        'coordinate_frame_id': 'frame', 'metric_ids': ['rmse'],
        'metric_results': {'rmse': 0.0}, 'metric_tolerances': {'rmse': 1.0},
        'source_asset_ids': ['asset'], 'source_asset_sha256': ['a' * 64],
        'provider_output_ids': ['output'], 'provider_output_sha256': ['b' * 64],
        'operator_manifest_sha256': 'c' * 64, 'validation_case_ids': ['holdout'],
        'uncertainty': {'method': 'declared'}, 'applicability_domain': {'case': 'test'},
        'coverage': {'count': 1}, 'status': 'accepted',
      },
    }
    for index, product_id in enumerate(lane_release_validator.REQUIRED_PRODUCT_ACCEPTANCE_IDS.values())
  ]
  assets = [
    {'evidence_id': comparison['provider_bound_evidence']['evidence_id'],
     'asset_kind': kind, 'asset_id': asset_id, 'sha256': digest * 64}
    for comparison in comparisons
    for kind, asset_id, digest in (
      ('source', 'asset', 'a'), ('provider_output', 'output', 'b'),
      ('operator_manifest', 'operator-manifest', 'c'),
    )
  ]
  preflight = {'comparisons': comparisons, 'provider_bound_asset_verification': {
    'status': 'verified', 'assets': assets,
  }}
  comparisons[-1]['observed_data'] = {
    'benchmark_id': 'benchmark',
    'source_data_sha256': 'a' * 64,
    'observation_sha256': 'd' * 64,
    'comparable_pixel_count': 1,
  }
  comparisons[-1]['provider_bound_evidence']['source_asset_ids'].append('observation')
  comparisons[-1]['provider_bound_evidence']['source_asset_sha256'].append('d' * 64)
  assets.append({
    'evidence_id': comparisons[-1]['provider_bound_evidence']['evidence_id'],
    'asset_kind': 'source', 'asset_id': 'observation', 'sha256': 'd' * 64,
  })
  assert all(lane_release_validator._product_acceptance(preflight).values())
  for invalid_metrics in ([], None, ['rmse', 'rmse'], [None]):
    comparisons[0]['metric_ids'] = invalid_metrics
    assert lane_release_validator._product_acceptance(preflight)['visualization'] is False
  ####
  comparisons[0]['metric_ids'] = ['rmse']
  observed = comparisons[-1]['observed_data']
  for field, invalid in (
    ('benchmark_id', 'other'),
    ('source_data_sha256', 'f' * 64),
    ('observation_sha256', 'e' * 64),
    ('comparable_pixel_count', 0),
    ('comparable_pixel_count', True),
  ):
    original = observed[field]
    observed[field] = invalid
    assert lane_release_validator._product_acceptance(preflight)['focal_plane_array'] is False
    observed[field] = original
  ####
  assert not any(lane_release_validator._product_acceptance({'comparisons': comparisons}).values())
  comparisons[-1]['provider_bound_evidence'] = None
  acceptance = lane_release_validator._product_acceptance(preflight)
  assert acceptance == {'visualization': True, 'signature': True, 'focal_plane_array': False}
  assert not any(lane_release_validator._product_acceptance({'release_ready': True}).values())
  comparisons[0]['provider_bound_evidence']['claim_id'] = 'different'
  assert lane_release_validator._product_acceptance(preflight)['visualization'] is False
####


def test_lane_manifest_keeps_alignment_blocker_when_digest_does_not_match(
  tmp_path: Path,
  monkeypatch,
) -> None:
  archive_path = tmp_path / 'plume_mvp_validation_alignment_v1.zip'
  archive_path.write_bytes(b'not-the-recorded-archive')
  read_json = lane_release_validator._read_json

  def read_json_with_mismatched_alignment_digest(path: Path) -> dict:
    payload = read_json(path)
    if path == lane_release_validator.PROVIDER_PREFLIGHT_PATH:
      payload['alignment_archive']['actual_sha256'] = '0' * 64
    ####
    return payload
  ####

  monkeypatch.setattr(
    lane_release_validator,
    '_read_json',
    read_json_with_mismatched_alignment_digest,
  )

  report = build_lane_release_manifest(alignment_archive_path=archive_path)

  assert report['checks']['alignment_archive_verified'] is False
  assert lane_release_validator.ALIGNMENT_ARCHIVE_NOT_VERIFIED_BLOCKER in (
    report['umbrella_release']['blockers']
  )
  assert report['umbrella_release']['release_ready'] is False
####


def test_lane_manifest_accepts_allowlisted_documentation_follow_on(
  monkeypatch,
) -> None:
  freeze = json.loads(
    Path('docs/validation/release_freeze_v1.json').read_text(encoding='utf-8'),
  )
  candidate_head = 'documentation-follow-on'
  monkeypatch.setattr(
    lane_release_validator,
    '_git_head_commit',
    lambda: candidate_head,
  )
  monkeypatch.setattr(
    lane_release_validator,
    '_git_worktree_clean',
    lambda: True,
  )
  monkeypatch.setattr(lane_release_validator, '_git_is_ancestor', lambda base, candidate: True)
  monkeypatch.setattr(
    lane_release_validator,
    '_git_changed_paths',
    lambda base_commit, candidate_commit: {
      'docs/product_suite_completion_plan_v1.md',
      'docs/validation/lane_release_manifest_v1.json',
      'docs/validation/release_freeze_v1.json',
    },
  )

  report = build_lane_release_manifest()
  provenance = report['release_provenance']
  assert candidate_head != freeze['head_commit']
  assert provenance['documentation_only_follow_on_verified'] is True
  assert report['checks']['release_freeze_matches_candidate_head'] is False
  assert report['checks']['release_provenance_ready'] is True
  assert not any(
    'release freeze does not identify the current candidate HEAD' in blocker
    for blocker in report['umbrella_release']['blockers']
  )
####


def test_release_rejects_freeze_without_matching_validated_code(monkeypatch) -> None:
  freeze = json.loads(Path('docs/validation/release_freeze_v1.json').read_text(encoding='utf-8'))
  read_json = lane_release_validator._read_json

  def read_with_mismatched_code(path: Path) -> dict:
    payload = read_json(path)
    if path == lane_release_validator.RELEASE_FREEZE_PATH:
      payload['validated_code_commit'] = 'different-code-commit'
    ####
    return payload
  ####

  monkeypatch.setattr(lane_release_validator, '_read_json', read_with_mismatched_code)
  monkeypatch.setattr(lane_release_validator, '_git_head_commit', lambda: freeze['head_commit'])
  monkeypatch.setattr(lane_release_validator, '_git_worktree_clean', lambda: True)
  report = build_lane_release_manifest()
  assert report['checks']['release_provenance_ready'] is False
  assert report['umbrella_release']['release_ready'] is False
####


def test_release_package_evidence_checks_artifact_bytes_and_structure(tmp_path, monkeypatch) -> None:
  wheel = tmp_path / 'package.whl'
  source = tmp_path / 'package.tar.gz'
  _write_test_wheel(wheel)
  from scripts import check_build
  monkeypatch.setattr(check_build, 'PRODUCT_EXAMPLE_ASSETS', ())
  monkeypatch.setattr(check_build, 'PRODUCT_GUIDE_LINKED_DOCS', ())
  monkeypatch.setattr(check_build, 'ROADMAP_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'PUBLIC_ASSET_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'TOOLING_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, '_commit_timestamp', lambda commit: '1234567890')
  with tarfile.open(source, 'w:gz') as archive:
    info = tarfile.TarInfo('package/PKG-INFO')
    data = b'Name: exhaust-plume\nVersion: 1.0\n'
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))
    package = tarfile.TarInfo('package/src/exhaust_plume/__init__.py')
    archive.addfile(package, io.BytesIO(b''))
    for name in check_build.REQUIRED_WHEEL_MODULES:
      archive.addfile(tarfile.TarInfo('package/src/' + name), io.BytesIO(b''))
    ####
    asset = b'{}'
    digest = sha256(asset).hexdigest()
    manifest = json.dumps({
      'schemas': [{'file': 'test.schema.json', 'sha256': digest}],
      'fixtures': [{'file': 'test.json', 'sha256': digest}],
    }).encode()
    for name, content in (
      ('schemas/public_contract_manifest_v1.json', manifest),
      ('schemas/test.schema.json', asset), ('fixtures/contracts/test.json', asset),
          ('docs/product_mvp.md', b'# Product guide'),
      ('tests/installed_smoke.py', b'print("smoke")'),
    ):
      member = tarfile.TarInfo('package/' + name)
      member.size = len(content)
      archive.addfile(member, io.BytesIO(content))
    ####
  ####
  freeze = {'validated_code_commit': 'validated', 'repository_quality': {
    'wheel_package_version': '1.0',
    'wheel_sha256': sha256(wheel.read_bytes()).hexdigest(),
    'sdist_sha256': sha256(source.read_bytes()).hexdigest(),
  }}
  record = {
    'source_commit': 'validated', 'clean_source_checkout': True, 'source_mode': 'git-archive',
    'installed_smoke': 'passed', 'offline': False, 'source_date_epoch': '1234567890',
    'wheel': {'filename': wheel.name, 'sha256': sha256(wheel.read_bytes()).hexdigest()},
    'sdist': {'filename': source.name, 'sha256': sha256(source.read_bytes()).hexdigest()},
  }
  assert lane_release_validator._package_artifact_evidence(freeze, wheel, source, record)['verified']
  from scripts import validate_lane_releases as release
  original_verify = release.verify_distribution_metadata
  def reject_dependency_drift(*args):
    raise ValueError('wheel and source distribution dependency metadata differ')
  ####
  monkeypatch.setattr(release, 'verify_distribution_metadata', reject_dependency_drift)
  evidence = release._package_artifact_evidence(freeze, wheel, source, record)
  assert not evidence['verified']
  assert any('dependency metadata differ' in error for error in evidence['errors'])
  monkeypatch.setattr(release, 'verify_distribution_metadata', original_verify)
  assert not lane_release_validator._package_artifact_evidence(
    freeze, wheel, source, {**record, 'source_date_epoch': '123'},
  )['verified']
  wrong_version = freeze | {'repository_quality': freeze['repository_quality'] | {'wheel_package_version': '2.0'}}
  assert not lane_release_validator._package_artifact_evidence(wrong_version, wheel, source, record)['verified']
  assert not lane_release_validator._package_artifact_evidence(
    freeze, wheel, source, {**record, 'clean_source_checkout': False},
  )['verified']
  assert not lane_release_validator._package_artifact_evidence(
    freeze, wheel, source, {**record, 'offline': True},
  )['verified']
  assert not lane_release_validator._package_artifact_evidence(
    freeze, wheel, source, {**record, 'source_mode': 'working-tree'},
  )['verified']
  assert not lane_release_validator._package_artifact_evidence(freeze, None, source)['verified']
  wheel.write_bytes(b'not a wheel')
  evidence = lane_release_validator._package_artifact_evidence(freeze, wheel, source)
  assert not evidence['verified']
  assert any('cannot be verified' in error for error in evidence['errors'])
  assert any('digest does not match' in error for error in evidence['errors'])
####


def test_release_package_checks_use_same_snapshot_bytes(tmp_path, monkeypatch) -> None:
  wheel = tmp_path / 'package.whl'
  source = tmp_path / 'package.tar.gz'
  wheel.write_bytes(b'original wheel')
  source.write_bytes(b'original source')

  def inspect_snapshots(freeze, wheel_snapshot, source_snapshot, record):
    wheel.write_bytes(b'replaced wheel')
    source.write_bytes(b'replaced source')
    assert wheel_snapshot.name == wheel.name
    assert source_snapshot.name == source.name
    assert wheel_snapshot.read_bytes() == b'original wheel'
    assert source_snapshot.read_bytes() == b'original source'
    return {'verified': True}
  ####

  monkeypatch.setattr(lane_release_validator, '_verify_package_artifact_evidence', inspect_snapshots)
  assert lane_release_validator._package_artifact_evidence({}, wheel, source)['verified']
####


def test_release_rejects_malformed_source_manifest_without_crashing(tmp_path, monkeypatch) -> None:
  from scripts import check_build
  monkeypatch.setattr(check_build, 'PRODUCT_EXAMPLE_ASSETS', ())
  monkeypatch.setattr(check_build, 'PRODUCT_GUIDE_LINKED_DOCS', ())
  monkeypatch.setattr(check_build, 'ROADMAP_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'PUBLIC_ASSET_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'TOOLING_VERIFICATION_FILES', ())
  source = tmp_path / 'source.tar.gz'
  manifest = json.dumps({'schemas': [{'sha256': 'invalid'}], 'fixtures': []}).encode()
  with tarfile.open(source, 'w:gz') as archive:
    for name, content in (
      ('schemas/public_contract_manifest_v1.json', manifest),
      ('docs/product_mvp.md', b'# Product guide'),
      ('tests/installed_smoke.py', b'print("smoke")'),
    ):
      member = tarfile.TarInfo('package/' + name)
      member.size = len(content)
      archive.addfile(member, io.BytesIO(content))
    ####
  ####
  evidence = lane_release_validator._package_artifact_evidence({}, None, source)
  assert not evidence['verified']
  assert any('source artifact cannot be verified' in error and 'asset name' in error for error in evidence['errors'])
####


def test_integration_base_requires_current_upstream_in_candidate(tmp_path, monkeypatch) -> None:
  import subprocess

  def git(*args: str) -> str:
    return subprocess.run(
      ['git', '-C', str(tmp_path), *args], check=True, capture_output=True, text=True,
    ).stdout.strip()
  ####
  git('init', '-q')
  git('config', 'user.name', 'Test')
  git('config', 'user.email', 'test@example.invalid')
  git('commit', '--allow-empty', '-qm', 'base')
  base = git('rev-parse', 'HEAD')
  git('update-ref', 'refs/remotes/upstream/main', base)
  git('commit', '--allow-empty', '-qm', 'candidate')
  candidate = git('rev-parse', 'HEAD')
  monkeypatch.setattr(lane_release_validator, 'REPO_ROOT', tmp_path)
  assert lane_release_validator._integration_base_evidence(base, candidate)['verified']
  git('commit', '--allow-empty', '-qm', 'upstream advancement')
  upstream = git('rev-parse', 'HEAD')
  git('update-ref', 'refs/remotes/upstream/main', upstream)
  assert not lane_release_validator._integration_base_evidence(base, candidate)['verified']
  assert lane_release_validator._integration_base_evidence(base, upstream)['verified']
  assert not lane_release_validator._integration_base_evidence('main', upstream)['verified']
####


def test_follow_on_requires_freeze_in_validated_candidate_history(monkeypatch) -> None:
  monkeypatch.setattr(lane_release_validator, '_git_changed_paths',
                      lambda base, candidate: {'docs/validation/release_freeze_v1.json'})
  ancestors = {('code', 'candidate'), ('code', 'freeze'), ('freeze', 'candidate')}
  monkeypatch.setattr(lane_release_validator, '_git_is_ancestor',
                      lambda base, candidate: (base, candidate) in ancestors)
  assert lane_release_validator._documentation_only_follow_on('candidate', 'freeze', 'code')
  ancestors.remove(('freeze', 'candidate'))
  assert not lane_release_validator._documentation_only_follow_on('candidate', 'freeze', 'code')
  ancestors.add(('freeze', 'candidate'))
  ancestors.remove(('code', 'freeze'))
  assert not lane_release_validator._documentation_only_follow_on('candidate', 'freeze', 'code')
####


def test_follow_on_detects_code_renamed_into_evidence_path(tmp_path, monkeypatch) -> None:
  import subprocess

  def git(*args):
    return subprocess.run(
      ['git', '-C', str(tmp_path), *args], check=True, capture_output=True, text=True,
    ).stdout.strip()
  ####

  git('init', '-q')
  git('config', 'user.name', 'Test')
  git('config', 'user.email', 'test@example.invalid')
  (tmp_path / 'code.py').write_text('original')
  git('add', '.')
  git('commit', '-qm', 'code')
  base = git('rev-parse', 'HEAD')
  target = tmp_path / 'docs/validation/release_freeze_v1.json'
  target.parent.mkdir(parents=True)
  (tmp_path / 'code.py').rename(target)
  git('add', '-A')
  git('commit', '-qm', 'rename')
  candidate = git('rev-parse', 'HEAD')
  monkeypatch.setattr(lane_release_validator, 'REPO_ROOT', tmp_path)
  assert lane_release_validator._git_changed_paths(base, candidate) == {
    'code.py', 'docs/validation/release_freeze_v1.json',
  }
  assert not lane_release_validator._documentation_only_follow_on(candidate, candidate, base)
####


def test_release_accepts_explicit_preflight_only_with_expected_report_id(tmp_path) -> None:
  import pytest

  preflight = json.loads(lane_release_validator.PROVIDER_PREFLIGHT_PATH.read_text(encoding='utf-8'))
  path = tmp_path / 'preflight.json'
  path.write_text(json.dumps(preflight), encoding='utf-8')
  report = build_lane_release_manifest(provider_preflight_path=path)
  assert report['checks']['provider_preflight_release_ready'] is (
    lane_release_validator._provider_preflight_consistent(preflight)
  )
  preflight['report_id'] = 'unrelated-report'
  path.write_text(json.dumps(preflight), encoding='utf-8')
  with pytest.raises(ValueError, match='unexpected report_id'):
    build_lane_release_manifest(provider_preflight_path=path)
  ####
####


def test_provider_preflight_requires_consistent_release_evidence() -> None:
  preflight = {
    'release_ready': True,
    'status': 'comparisons-accepted',
    'corpus_status': 'preflight-valid-pending-release-gates',
    'operator_reconciliation': {'semantic_crosswalk_status': 'complete-scoped'},
    'release_blockers': [],
    'comparisons': [{'claim_status': 'accepted'}],
  }
  assert lane_release_validator._provider_preflight_consistent(preflight)
  for field, value in (
    ('release_ready', False),
    ('status', 'comparisons-recorded-pending-provider-bindings'),
    ('corpus_status', 'blocked-invalid-corpus'),
    ('operator_reconciliation', {'semantic_crosswalk_status': 'incomplete'}),
    ('release_blockers', ['missing evidence']),
    ('comparisons', []),
    ('comparisons', [{'claim_status': 'diagnostic'}]),
  ):
    assert not lane_release_validator._provider_preflight_consistent({**preflight, field: value})
  ####
####


def test_release_reverification_requires_actual_assets(tmp_path) -> None:
  preflight = {'provider_bound_asset_verification': {'status': 'verified'}, 'comparisons': []}
  assert lane_release_validator._reverify_provider_assets(preflight, None, None)['status'] == 'blocked'
  result = lane_release_validator._reverify_provider_assets(preflight, tmp_path, tmp_path / 'missing.json')
  assert result['status'] == 'blocked'
  assert result['errors']
####


def test_release_reverification_detects_changed_asset_bytes(tmp_path) -> None:
  from scripts.validate_provider_comparisons import (
    PROVIDER_BOUND_ASSET_MANIFEST_SCHEMA,
    verify_provider_bound_evidence_assets,
  )
  from exhaust_plume.validation.claims import ProviderBoundComparisonEvidence

  paths = [tmp_path / name for name in ('source', 'output', 'operator')]
  for path in paths:
    path.write_text(path.name, encoding='utf-8')
  ####
  digests = [sha256(path.read_bytes()).hexdigest() for path in paths]
  evidence = ProviderBoundComparisonEvidence(
    evidence_id='evidence', claim_id='comparison', provider_id='provider',
    provider_version='1', provider_snapshot_id='snapshot', product_id='product',
    benchmark_id='benchmark', external_operator_id='operator', internal_operator_ids=('internal',),
    measurement_space='space', coordinate_frame_id='frame', metric_ids=('error',),
    metric_results={'error': 0.0}, metric_tolerances={'error': 1.0},
    source_asset_ids=('source',), source_asset_sha256=(digests[0],),
    provider_output_ids=('output',), provider_output_sha256=(digests[1],),
    operator_manifest_sha256=digests[2], validation_case_ids=('holdout',),
    uncertainty={'method': 'test'}, applicability_domain={'scope': 'test'},
    coverage={'count': 1}, status='accepted',
  )
  manifest = tmp_path / 'manifest.json'
  manifest.write_text(json.dumps({
    'schema_id': PROVIDER_BOUND_ASSET_MANIFEST_SCHEMA,
    'assets': [
      {'evidence_id': 'evidence', 'asset_kind': kind, 'asset_id': asset_id,
       'relative_path': path.name, 'sha256': digest}
      for kind, asset_id, path, digest in zip(
        ('source', 'provider_output', 'operator_manifest'),
        ('source', 'output', 'operator-manifest'), paths, digests, strict=True,
      )
    ],
  }), encoding='utf-8')
  verification = verify_provider_bound_evidence_assets(
    {'comparison': evidence}, asset_root=tmp_path, asset_manifest_path=manifest,
  )
  preflight = {
    'comparisons': [{'comparison_id': 'comparison', 'provider_bound_evidence': evidence.model_dump(mode='json')}],
    'provider_bound_asset_verification': verification,
  }
  assert lane_release_validator._reverify_provider_assets(preflight, tmp_path, manifest)['status'] == 'verified'
  paths[1].write_text('changed', encoding='utf-8')
  assert lane_release_validator._reverify_provider_assets(preflight, tmp_path, manifest)['status'] == 'blocked'
####


def test_release_cli_requires_ready_only_when_requested(monkeypatch) -> None:
  monkeypatch.setattr(lane_release_validator, 'build_lane_release_manifest', lambda **kwargs: {
    'checks': {'low_fidelity_promotion_detected': False},
    'umbrella_release': {'release_ready': False},
  })
  assert lane_release_validator.main([]) == 0
  assert lane_release_validator.main(['--require-ready']) == 1
####


def test_lane_manifest_detects_promoted_standardized_visualization_claim(
  monkeypatch,
) -> None:
  read_json = lane_release_validator._read_json

  def read_json_with_promoted_basic_claim(path: Path) -> dict:
    payload = read_json(path)
    if path == lane_release_validator.PRODUCT_REPORT_PATH:
      payload['lanes']['visual']['standardized_model_lanes'][
        'production_claim_allowed'
      ]['shock-cell-basic-v1'] = True
    ####
    return payload
  ####

  monkeypatch.setattr(
    lane_release_validator,
    '_read_json',
    read_json_with_promoted_basic_claim,
  )

  report = build_lane_release_manifest()
  basic = next(
    lane for lane in report['lanes']
    if lane['lane_id'] == 'shock-cell-basic-v1'
  )
  assert report['checks']['low_fidelity_promotion_detected'] is True
  assert report['checks']['standardized_visual_claims_passed'] is False
  assert basic['promotion_guard']['production_claim_allowed'] is True
  assert basic['promotion_guard']['low_fidelity_promotion_detected'] is True
  assert report['umbrella_release']['release_ready'] is False
####


def test_lane_manifest_fails_closed_when_visual_claim_is_undeclared(
  monkeypatch,
) -> None:
  read_json = lane_release_validator._read_json

  def read_json_without_reduced_order_claim(path: Path) -> dict:
    payload = read_json(path)
    if path == lane_release_validator.PRODUCT_REPORT_PATH:
      del payload['lanes']['visual']['standardized_model_lanes'][
        'production_claim_allowed'
      ]['shock-cell-reduced-order-v1']
    ####
    return payload
  ####

  monkeypatch.setattr(
    lane_release_validator,
    '_read_json',
    read_json_without_reduced_order_claim,
  )

  report = build_lane_release_manifest()
  assert report['checks']['standardized_visual_claims_passed'] is False
  assert report['standardized_visual_claim_audit']['violations'] == [
    'shock-cell-reduced-order-v1'
  ]
  assert report['umbrella_release']['release_ready'] is False
####


def _write_test_wheel(path: Path, *, corrupt_record: bool = False) -> None:
  from scripts.check_build import REQUIRED_CONSOLE_SCRIPTS, REQUIRED_WHEEL_MODULES

  files = {
    'exhaust_plume/__init__.py': b'',
    **dict.fromkeys(REQUIRED_WHEEL_MODULES, b''),
    'exhaust_plume-1.0.dist-info/METADATA': b'Name: exhaust-plume\nVersion: 1.0\n',
    'exhaust_plume-1.0.dist-info/WHEEL': b'Wheel-Version: 1.0\n',
    'exhaust_plume-1.0.dist-info/entry_points.txt': (
      '[console_scripts]\n' + ''.join(f'{key} = {value}\n' for key, value in REQUIRED_CONSOLE_SCRIPTS.items())
    ).encode(),
  }
  record = 'exhaust_plume-1.0.dist-info/RECORD'
  buffer = io.StringIO(newline='')
  writer = csv.writer(buffer, lineterminator='\n')
  for name, data in files.items():
    digest = base64.urlsafe_b64encode(sha256(data).digest()).rstrip(b'=').decode('ascii')
    writer.writerow((name, 'sha256=' + ('bad' if corrupt_record else digest), len(data)))
  ####
  writer.writerow((record, '', ''))
  files[record] = buffer.getvalue().encode()
  with ZipFile(path, 'w') as archive:
    for name, data in files.items():
      archive.writestr(name, data)
    ####
  ####
####



def test_wheel_record_corruption_is_rejected(tmp_path) -> None:
  from scripts.check_build import verify_wheel_contents
  import pytest

  wheel = tmp_path / 'bad.whl'
  _write_test_wheel(wheel, corrupt_record=True)
  with pytest.raises(ValueError, match='RECORD mismatch'):
    verify_wheel_contents(wheel)
  ####
  with ZipFile(wheel, 'w') as archive:
    archive.writestr('exhaust_plume-1.0.dist-info/METADATA', 'Name: exhaust-plume\nVersion: 1.0\n')
  ####
  with pytest.raises(ValueError, match='package'):
    verify_wheel_contents(wheel)
  ####
####


def test_wheel_requires_product_entry_modules(tmp_path) -> None:
  from scripts.check_build import verify_wheel_contents

  wheel = tmp_path / 'incomplete.whl'
  with ZipFile(wheel, 'w') as archive:
    archive.writestr('exhaust_plume/__init__.py', '')
    archive.writestr('exhaust_plume-1.0.dist-info/METADATA', 'Name: exhaust-plume\nVersion: 1.0\n')
  ####
  with pytest.raises(ValueError, match='required product modules'):
    verify_wheel_contents(wheel)
  ####
####


def test_release_rejects_metadata_only_source_even_with_matching_digest(tmp_path) -> None:
  source = tmp_path / 'source.tar.gz'
  with tarfile.open(source, 'w:gz') as archive:
    data = b'Name: exhaust-plume\nVersion: 1.0\n'
    member = tarfile.TarInfo('package/PKG-INFO')
    member.size = len(data)
    archive.addfile(member, io.BytesIO(data))
  ####
  freeze = {'repository_quality': {
    'sdist_sha256': sha256(source.read_bytes()).hexdigest(),
    'wheel_package_version': '1.0',
  }}
  evidence = lane_release_validator._package_artifact_evidence(freeze, None, source)
  assert not evidence['verified']
  assert any('source artifact cannot be verified' in error for error in evidence['errors'])
####


def test_umbrella_release_requires_each_independent_gate() -> None:
  checks = {
    'all_active_lanes_have_local_release_evidence': True,
    'standardized_visual_claims_passed': True,
    'fpa_provider_guard_passed': True,
    'mission_time_composition_passed': True,
    'provider_preflight_release_ready': True,
    'provider_assets_reverified': True,
    'alignment_archive_verified': True,
    'release_provenance_ready': True,
    'candidate_worktree_clean': True,
    'package_artifacts_verified': True,
    'ci_evidence_verified': True,
    'committed_candidate_review_verified': True,
    'integration_base_verified': True,
    'low_fidelity_promotion_detected': False,
    'product_acceptance': dict.fromkeys(lane_release_validator.REQUIRED_PRODUCT_ACCEPTANCE_IDS, True),
  }
  ready = lane_release_validator._umbrella_release_ready
  assert ready(checks, [])
  assert not ready(checks, ['unresolved'])
  for key in checks:
    missing = checks.copy()
    del missing[key]
    assert not ready(missing, []), key
  ####
  for product in lane_release_validator.REQUIRED_PRODUCT_ACCEPTANCE_IDS:
    rejected = {**checks, 'product_acceptance': {**checks['product_acceptance'], product: False}}
    assert not ready(rejected, []), product
  ####
  assert not ready({**checks, 'low_fidelity_promotion_detected': True}, [])
####


def test_release_json_rejects_ambiguous_values(tmp_path) -> None:
  import pytest

  path = tmp_path / 'evidence.json'
  for payload in ('{"verified":false,"verified":true}', '{"nested":{"x":1,"x":2}}',
                  '{"value":NaN}', '{"value":Infinity}', '{"value":-Infinity}'):
    path.write_text(payload, encoding='utf-8')
    with pytest.raises(ValueError):
      lane_release_validator._read_json(path)
    ####
  ####
####


def test_ci_evidence_requires_exact_clean_online_complete_run(tmp_path, monkeypatch) -> None:
  import scripts.ci as ci

  state = {'head': 'abc', 'clean': True, 'status_sha256': 'status', 'content_sha256': 'content'}
  monkeypatch.setattr(ci, '_candidate_state', lambda: state)
  commands = [['python', '-m', 'check-one'], ['python', '-m', 'check-two']]
  monkeypatch.setattr(ci, 'ci_commands', lambda: tuple(tuple(command) for command in commands))
  import hashlib
  junit = tmp_path / 'pytest.xml'
  junit.write_text('<testsuite><testcase name="ok"/></testsuite>')
  report = {
    'schema': 'exhaust-plume.ci-diagnostic@1',
    'offline_build': False,
    'all_commands_passed': True,
    'candidate_unchanged': True,
    'candidate_before': state.copy(),
    'candidate_after': state.copy(),
    'planned_commands': commands,
    'results': [{'command': command, 'return_code': 0} for command in commands],
    'junit_path': str(junit), 'junit_artifact': junit.name,
    'junit_sha256': hashlib.sha256(junit.read_bytes()).hexdigest(),
  }
  path = tmp_path / 'ci.json'
  path.write_text(json.dumps(report))
  assert lane_release_validator._ci_evidence(path)['verified']
  for key, value in (
    ('offline_build', True), ('candidate_unchanged', False),
    ('all_commands_passed', False), ('candidate_before', {**state, 'content_sha256': 'old'}),
    ('results', report['results'][:1]), ('planned_commands', commands[::-1]),
    ('results', [{'command': commands[0], 'return_code': False}, report['results'][1]]),
    ('junit_path', None), ('junit_sha256', None), ('junit_artifact', None),
  ):
    path.write_text(json.dumps({**report, key: value}))
    assert not lane_release_validator._ci_evidence(path)['verified'], key
  ####
  state['clean'] = False
  path.write_text(json.dumps({**report, 'candidate_before': state, 'candidate_after': state}))
  assert not lane_release_validator._ci_evidence(path)['verified']
  assert not lane_release_validator._ci_evidence(None)['verified']
####


def test_ci_evidence_parses_the_same_bytes_it_hashes(tmp_path, monkeypatch) -> None:
  import scripts.ci as ci
  import scripts.summarize_pytest_junit as junit_summary

  state = {'head': 'abc', 'clean': True, 'content_sha256': 'content'}
  monkeypatch.setattr(ci, '_candidate_state', lambda: state)
  commands = (('python', '-m', 'pytest', '-q'),)
  monkeypatch.setattr(ci, 'ci_commands', lambda: commands)
  junit = tmp_path / 'junit.xml'
  junit.write_text('<testsuite><testcase name="bad"><failure/></testcase></testsuite>')
  report = {
    'schema': 'exhaust-plume.ci-diagnostic@1', 'offline_build': False,
    'all_commands_passed': True, 'candidate_unchanged': True,
    'candidate_before': state, 'candidate_after': state,
    'planned_commands': [list(commands[0])],
    'results': [{'command': [*commands[0], f'--junitxml={junit}'], 'return_code': 0}],
    'junit_path': str(junit), 'junit_sha256': sha256(junit.read_bytes()).hexdigest(),
    'junit_artifact': junit.name,
  }
  path = tmp_path / 'report.json'
  path.write_text(json.dumps(report))
  summarize = junit_summary.summarize

  def replace_before_parse(source):
    junit.write_text('<testsuite><testcase name="ok"/></testsuite>')
    return summarize(source)
  ####

  monkeypatch.setattr(junit_summary, 'summarize', replace_before_parse)
  evidence = lane_release_validator._ci_evidence(path)
  assert not evidence['verified']
  assert 'CI JUnit evidence does not show a successful test run' in evidence['errors']
####


def test_ci_evidence_verifies_required_junit_bytes(tmp_path, monkeypatch) -> None:
  import hashlib
  import scripts.ci as ci

  state = {'head': 'abc', 'clean': True, 'content_sha256': 'content'}
  monkeypatch.setattr(ci, '_candidate_state', lambda: state)
  commands = (('python', '-m', 'pytest', '-q'),)
  monkeypatch.setattr(ci, 'ci_commands', lambda: commands)
  junit = tmp_path / 'junit.xml'
  junit.write_text('<testsuite><testcase name="ok"/></testsuite>')
  report = {
    'schema': 'exhaust-plume.ci-diagnostic@1', 'offline_build': False,
    'all_commands_passed': True, 'candidate_unchanged': True,
    'candidate_before': state, 'candidate_after': state,
    'planned_commands': [list(commands[0])],
    'results': [{'command': [*commands[0], f'--junitxml={junit}'], 'return_code': 0}],
    'junit_path': str(junit), 'junit_sha256': hashlib.sha256(junit.read_bytes()).hexdigest(),
    'junit_artifact': junit.name,
  }
  path = tmp_path / 'report.json'
  path.write_text(json.dumps(report))
  assert lane_release_validator._ci_evidence(path)['verified']
  junit.write_text('changed')
  assert not lane_release_validator._ci_evidence(path)['verified']
  junit.write_text('<testsuite><testcase name="bad"><failure/></testcase></testsuite>')
  report['junit_sha256'] = hashlib.sha256(junit.read_bytes()).hexdigest()
  path.write_text(json.dumps(report))
  assert not lane_release_validator._ci_evidence(path)['verified']
  junit.unlink()
  assert not lane_release_validator._ci_evidence(path)['verified']
####


@pytest.mark.parametrize('artifact', ['../pytest.xml', 'C:pytest.xml', 'bad\n.xml', '', 42])
def test_ci_evidence_rejects_unsafe_artifact_names(tmp_path, artifact) -> None:
  path = tmp_path / 'report.json'
  path.write_text(json.dumps({
    'junit_path': str(artifact), 'junit_artifact': artifact, 'junit_sha256': '0' * 64,
  }))
  result = lane_release_validator._ci_evidence(path)
  assert not result['verified']
  assert 'CI JUnit artifact reference is invalid' in result['errors']
####


@pytest.mark.parametrize('original', ['/unavailable/runner/pytest.xml', r'C:\\runner\\pytest.xml'])
def test_ci_evidence_relocates_junit_with_downloaded_artifact(tmp_path, monkeypatch, original) -> None:
  import hashlib
  import scripts.ci as ci

  state = {'head': 'abc', 'clean': True, 'content_sha256': 'content'}
  monkeypatch.setattr(ci, '_candidate_state', lambda: state)
  commands = (('python', '-m', 'pytest', '-q'),)
  monkeypatch.setattr(ci, 'ci_commands', lambda: commands)
  junit = tmp_path / 'pytest.xml'
  junit.write_text('<testsuite><testcase name="ok"/></testsuite>')
  report = {
    'schema': 'exhaust-plume.ci-diagnostic@1', 'offline_build': False,
    'all_commands_passed': True, 'candidate_unchanged': True,
    'candidate_before': state, 'candidate_after': state,
    'planned_commands': [list(commands[0])],
    'results': [{'command': [*commands[0], f'--junitxml={original}'], 'return_code': 0}],
    'junit_path': original, 'junit_artifact': junit.name,
    'junit_sha256': hashlib.sha256(junit.read_bytes()).hexdigest(),
  }
  path = tmp_path / 'ci.json'
  path.write_text(json.dumps(report))
  assert lane_release_validator._ci_evidence(path)['verified']
  report['junit_artifact'] = '../pytest.xml'
  path.write_text(json.dumps(report))
  assert not lane_release_validator._ci_evidence(path)['verified']
####


@pytest.mark.parametrize('alias', ['direct', 'symlink', 'hardlink'])
def test_release_cli_preserves_input_evidence(tmp_path, alias) -> None:
  evidence = tmp_path / 'ci.json'
  evidence.write_text('original', encoding='utf-8')
  output = evidence if alias == 'direct' else tmp_path / 'output.json'
  if alias == 'symlink':
    output.symlink_to(evidence)
  elif alias == 'hardlink':
    os.link(evidence, output)
  ####
  with pytest.raises(SystemExit) as error:
    lane_release_validator.main(['--ci-report', str(evidence), '--output', str(output)])
  ####
  assert error.value.code == 2
  assert evidence.read_text(encoding='utf-8') == 'original'
####


@pytest.mark.parametrize('kind', ['junit', 'asset'])
def test_release_cli_preserves_indirect_evidence(tmp_path, kind) -> None:
  junit = tmp_path / 'pytest.xml'
  junit.write_text('original', encoding='utf-8')
  report = tmp_path / 'ci.json'
  report.write_text(json.dumps({'junit_artifact': junit.name}), encoding='utf-8')
  root = tmp_path / 'assets'
  root.mkdir()
  asset = root / 'data.bin'
  asset.write_bytes(b'original')
  output = junit if kind == 'junit' else asset
  with pytest.raises(SystemExit) as error:
    lane_release_validator.main([
      '--ci-report', str(report), '--provider-asset-root', str(root), '--output', str(output),
    ])
  ####
  assert error.value.code == 2
  assert output.read_bytes() == b'original'
####


def test_release_cli_atomic_output_preserves_external_hardlink(tmp_path, monkeypatch) -> None:
  asset = tmp_path / 'asset.bin'
  asset.write_bytes(b'original')
  output = tmp_path / 'report.json'
  os.link(asset, output)
  monkeypatch.setattr(lane_release_validator, 'build_lane_release_manifest', lambda **kwargs: {
    'checks': {'low_fidelity_promotion_detected': False},
  })
  assert lane_release_validator.main(['--output', str(output)]) == 0
  assert asset.read_bytes() == b'original'
  assert json.loads(output.read_text())['checks']['low_fidelity_promotion_detected'] is False
####


def test_matrix_lane_inventory_rejects_duplicate_and_missing_identities() -> None:
  matrix = json.loads(lane_release_validator.MATRIX_PATH.read_text())
  lanes = matrix['lanes']
  assert lane_release_validator._matrix_lane_inventory(matrix) == lanes
  with pytest.raises(ValueError, match='duplicate'):
    lane_release_validator._matrix_lane_inventory({'lanes': [*lanes, lanes[0]]})
  ####
  with pytest.raises(ValueError, match='required lanes'):
    lane_release_validator._matrix_lane_inventory({
      'lanes': [lane for lane in lanes if lane['lane_id'] != 'focal-plane-array-v1'],
    })
  ####
  with pytest.raises(ValueError, match='string lane_id'):
    lane_release_validator._matrix_lane_inventory({'lanes': [{'lane_id': None}]})
  ####
####


def test_release_reports_unreadable_build_record(tmp_path) -> None:
  record = tmp_path / 'build.json'
  record.write_text('{invalid', encoding='utf-8')
  report = build_lane_release_manifest(build_record_path=record)
  evidence = report['package_artifact_evidence']
  assert not evidence['verified']
  assert any('build provenance record is unreadable or invalid' in error for error in evidence['errors'])
  assert not report['umbrella_release']['release_ready']
####


def test_alignment_evidence_rejects_ambiguous_intake() -> None:
  intake = json.loads(lane_release_validator.CORPUS_INTAKE_MANIFEST_PATH.read_text())
  record = next(row for row in intake['archives']
                if row['archive_id'] == lane_release_validator.ALIGNMENT_ARCHIVE_ID)
  intake['archives'].append(record.copy())
  preflight = json.loads(lane_release_validator.PROVIDER_PREFLIGHT_PATH.read_text())
  evidence = lane_release_validator._alignment_archive_evidence(preflight, intake, None)
  assert not evidence['verified_for_this_run']
  assert 'intake manifest must contain exactly one alignment archive record' in evidence['errors']
####


@pytest.mark.parametrize('field', ['manifest_id', 'filename'])
def test_alignment_evidence_requires_canonical_intake_identity(field) -> None:
  intake = json.loads(lane_release_validator.CORPUS_INTAKE_MANIFEST_PATH.read_text())
  preflight = json.loads(lane_release_validator.PROVIDER_PREFLIGHT_PATH.read_text())
  record = next(row for row in intake['archives']
                if row['archive_id'] == lane_release_validator.ALIGNMENT_ARCHIVE_ID)
  if field == 'manifest_id':
    del intake[field]
  else:
    del record[field]
    preflight['alignment_archive'].pop(field, None)
  ####
  evidence = lane_release_validator._alignment_archive_evidence(preflight, intake, None)
  assert not evidence['verified_for_this_run']
  assert any('unexpected' in error for error in evidence['errors'])
####
