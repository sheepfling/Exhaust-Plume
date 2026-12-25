from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts.verify_validation_corpus import (
  load_manifest,
  sha256_file,
  verify_archive,
  verify_manifest,
)

ROOT = Path(__file__).resolve().parents[3]


def test_archive_evidence_records_agree_on_identity() -> None:
  """Historical records must identify the same archives as the intake manifest."""
  directory = ROOT / 'docs' / 'validation'
  manifest = load_manifest()
  audit = json.loads((directory / 'archive_recovery_audit_v1.json').read_text(encoding='utf-8'))
  report = json.loads((directory / 'corpus_intake_report_v1.json').read_text(encoding='utf-8'))
  assert report['manifest_id'] == manifest['manifest_id']
  for archive, report_key in zip(
    manifest['archives'], ('archive', 'separate_alignment_archive'), strict=True,
  ):
    matches = [record for record in audit['results'] if record['archive_id'] == archive['archive_id']]
    assert len(matches) == 1
    record = matches[0]
    reported = report[report_key]
    assert record['filename'] == reported['filename'] == archive['filename']
    assert reported['archive_id'] == archive['archive_id']
    assert record['expected_sha256'] == reported['sha256'] == archive['sha256']
    if 'actual_sha256' in record:
      assert record['actual_sha256'] == archive['sha256']
    ####
  ####
####


def _write_zip(path: Path, member: str) -> None:
  with ZipFile(path, 'w') as archive:
    archive.writestr(member, 'fixture')
  ####
####


def test_intake_manifest_records_the_two_external_archives() -> None:
  manifest = load_manifest()
  assert manifest['status'] == 'corpus-and-alignment-verified-provider-validation-pending'
  assert [archive['archive_id'] for archive in manifest['archives']] == [
    'validation-corpus-v8',
    'mvp-validation-alignment-v1',
  ]
  assert all(len(archive['sha256']) == 64 for archive in manifest['archives'])
  assert manifest['archives'][0]['retrieval']['status'] == 'verified'
  assert manifest['archives'][1]['retrieval']['status'] == 'verified'
  supplement, = manifest['validation_supplements']
  assert supplement['supplement_id'] == 'rw-ige-001-primary-v1'
  assert supplement['filename'] == 'rw_ige_001_primary_v1.zip'
  assert len(supplement['sha256']) == 64
  assert supplement['product_acceptance_eligible'] is False
####


def test_intake_manifest_rejects_wrong_required_archive_filename(
  tmp_path: Path,
) -> None:
  manifest = load_manifest()
  manifest['archives'][0]['filename'] = 'renamed-validation.zip'
  path = tmp_path / 'manifest.json'
  path.write_text(json.dumps(manifest), encoding='utf-8')

  with pytest.raises(ValueError, match='must name'):
    load_manifest(path)
  ####
####


def test_intake_manifest_rejects_invalid_digest_and_archive_order(
  tmp_path: Path,
) -> None:
  manifest = load_manifest()
  manifest['archives'][0]['sha256'] = 'A' * 64
  path = tmp_path / 'manifest-invalid-digest.json'
  path.write_text(json.dumps(manifest), encoding='utf-8')

  with pytest.raises(ValueError, match='lowercase SHA-256'):
    load_manifest(path)
  ####

  reordered = load_manifest()
  reordered['archives'] = list(reversed(reordered['archives']))
  reordered_path = tmp_path / 'manifest-reordered.json'
  reordered_path.write_text(json.dumps(reordered), encoding='utf-8')

  with pytest.raises(ValueError, match='order/IDs'):
    load_manifest(reordered_path)
  ####
####


def test_intake_manifest_rejects_invalid_supplement_digest_or_promotion(
  tmp_path: Path,
) -> None:
  manifest = load_manifest()
  manifest['validation_supplements'][0]['data_member_sha256'] = 'A' * 64
  digest_path = tmp_path / 'manifest-invalid-supplement-digest.json'
  digest_path.write_text(json.dumps(manifest), encoding='utf-8')

  with pytest.raises(ValueError, match='data_member_sha256.*lowercase SHA-256'):
    load_manifest(digest_path)
  ####

  manifest = load_manifest()
  manifest['validation_supplements'][0]['product_acceptance_eligible'] = True
  promotion_path = tmp_path / 'manifest-invalid-supplement-promotion.json'
  promotion_path.write_text(json.dumps(manifest), encoding='utf-8')

  with pytest.raises(ValueError, match='cannot be product-acceptance eligible'):
    load_manifest(promotion_path)
  ####
####


@pytest.mark.parametrize('member', ['../escape.csv', '/absolute.csv', 'C:/data.csv', 'a\\b.csv', 'a/./b.csv', 'a//b.csv', 'a/'])
def test_intake_manifest_rejects_unsafe_or_aliased_supplement_members(tmp_path: Path, member: str) -> None:
  manifest = load_manifest()
  manifest['validation_supplements'][0]['data_member'] = member
  path = tmp_path / 'manifest.json'
  path.write_text(json.dumps(manifest), encoding='utf-8')
  with pytest.raises(ValueError, match='safe ZIP member'):
    load_manifest(path)
  ####
####


@pytest.mark.parametrize('filename', ['../data.zip', 'dir/data.zip', 'dir\\data.zip', 'C:data.zip', '..'])
def test_intake_manifest_requires_supplement_basename(tmp_path: Path, filename: str) -> None:
  manifest = load_manifest()
  manifest['validation_supplements'][0]['filename'] = filename
  path = tmp_path / 'manifest.json'
  path.write_text(json.dumps(manifest), encoding='utf-8')
  with pytest.raises(ValueError, match='safe basename'):
    load_manifest(path)
  ####
####


def test_missing_archives_are_not_treated_as_validation_success(tmp_path: Path) -> None:
  manifest = load_manifest()
  checks = verify_manifest(
    manifest,
    corpus_path=tmp_path / 'missing-corpus.zip',
    alignment_path=tmp_path / 'missing-alignment.zip',
  )
  assert tuple(check.status for check in checks) == ('missing', 'missing')
####


@pytest.mark.parametrize('alias', ['same', 'hardlink'])
def test_intake_report_cannot_overwrite_inputs(tmp_path: Path, alias: str) -> None:
  import os
  from scripts.verify_validation_corpus import main

  corpus = tmp_path / 'corpus.zip'
  corpus.write_bytes(b'original')
  output = corpus
  if alias == 'hardlink':
    output = tmp_path / 'report.json'
    os.link(corpus, output)
  ####
  with pytest.raises(ValueError, match='must not overwrite'):
    main(['--corpus', str(corpus), '--alignment', str(tmp_path / 'alignment.zip'), '--output', str(output)])
  ####
  assert corpus.read_bytes() == b'original'
####


def test_matching_archive_digest_and_safe_members_verify(tmp_path: Path) -> None:
  archive_path = tmp_path / 'fixture.zip'
  _write_zip(archive_path, 'raw/observation.csv')
  digest = sha256_file(archive_path)
  check = verify_archive(
    {
      'archive_id': 'fixture',
      'filename': archive_path.name,
      'sha256': digest,
    },
    archive_path,
  )
  assert check.status == 'verified'
  assert check.member_count == 1
  assert check.unsafe_members == ()
####


@pytest.mark.parametrize('directories_only', [False, True])
def test_empty_archive_cannot_pass_intake(tmp_path: Path, directories_only: bool) -> None:
  path = tmp_path / 'empty.zip'
  with ZipFile(path, 'w') as archive:
    if directories_only:
      archive.writestr('observations/', '')
    ####
  ####
  result = verify_archive({'archive_id': 'fixture', 'filename': path.name, 'sha256': sha256_file(path)}, path)
  assert result.status == 'invalid-zip'
  assert any('no file members' in error for error in result.errors)
####


def test_digest_mismatch_is_reported_before_zip_inspection(tmp_path: Path) -> None:
  archive_path = tmp_path / 'fixture.zip'
  _write_zip(archive_path, 'raw/observation.csv')
  check = verify_archive(
    {
      'archive_id': 'fixture',
      'filename': archive_path.name,
      'sha256': sha256(b'wrong').hexdigest(),
    },
    archive_path,
  )
  assert check.status == 'hash-mismatch'
  assert check.actual_sha256 == sha256_file(archive_path)
####


def test_archive_replacement_during_verification_is_rejected(tmp_path: Path, monkeypatch) -> None:
  import scripts.verify_validation_corpus as intake

  path = tmp_path / 'fixture.zip'
  replacement = tmp_path / 'replacement.zip'
  _write_zip(path, 'raw/observation.csv')
  _write_zip(replacement, 'other.csv')
  expected = sha256_file(path)
  verify_contents = intake._verify_zip_contents

  def replace_after_read(source):
    verify_contents(source)
    replacement.replace(path)
  ####

  monkeypatch.setattr(intake, '_verify_zip_contents', replace_after_read)
  result = verify_archive({'archive_id': 'fixture', 'filename': path.name, 'sha256': expected}, path)
  assert result.status == 'changed-during-verification'
####


def test_matching_archive_digest_does_not_hide_corrupt_member(tmp_path: Path) -> None:
  archive_path = tmp_path / 'corrupt.zip'
  _write_zip(archive_path, 'raw/observation.csv')
  payload = archive_path.read_bytes()
  assert payload.count(b'fixture') == 1
  archive_path.write_bytes(payload.replace(b'fixture', b'broken!'))
  check = verify_archive(
    {
      'archive_id': 'fixture',
      'filename': archive_path.name,
      'sha256': sha256_file(archive_path),
    },
    archive_path,
  )
  assert check.status == 'invalid-zip'
  assert 'integrity check failed' in check.errors[0]
####


def test_path_traversal_member_is_rejected_even_with_matching_digest(tmp_path: Path) -> None:
  archive_path = tmp_path / 'unsafe.zip'
  _write_zip(archive_path, '../escape.txt')
  check = verify_archive(
    {
      'archive_id': 'fixture',
      'filename': archive_path.name,
      'sha256': sha256_file(archive_path),
    },
    archive_path,
  )
  assert check.status == 'unsafe-archive'
  assert check.unsafe_members == ('../escape.txt',)
####


def test_intake_manifest_requires_canonical_identifier(tmp_path: Path) -> None:
  manifest = load_manifest()
  del manifest['manifest_id']
  manifest['archives'][0]['filename'] = 'other.zip'
  path = tmp_path / 'missing-id.json'
  path.write_text(json.dumps(manifest), encoding='utf-8')
  with pytest.raises(ValueError, match='manifest_id'):
    load_manifest(path)
  ####
####


def test_zip_rejects_symlink_and_aliased_members(tmp_path: Path) -> None:
  from zipfile import ZipInfo

  archive_path = tmp_path / 'links.zip'
  with ZipFile(archive_path, 'w') as archive:
    link = ZipInfo('link')
    link.create_system = 3
    link.external_attr = 0o120777 << 16
    archive.writestr(link, '../outside')
    archive.writestr('data/./sample.csv', 'one')
    archive.writestr('data/sample.csv', 'two')
    archive.writestr('data\\\\other.csv', 'three')
  ####
  check = verify_archive({
    'archive_id': 'fixture', 'filename': archive_path.name, 'sha256': sha256_file(archive_path),
  }, archive_path)
  assert check.status == 'unsafe-archive'
  assert 'link' in check.unsafe_members
  assert 'data\\\\other.csv' in check.unsafe_members
  assert check.duplicate_members == ('data/sample.csv',)
####
