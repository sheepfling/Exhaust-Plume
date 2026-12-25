from __future__ import annotations

import subprocess
import hashlib
import io
import json
import tarfile

import pytest

import scripts.check_build as check_build


def test_local_markdown_targets_resolve_relative_to_document() -> None:
  text = '[local](../file.md#section) [web](https://example.org) [anchor](#section) [data](data.json)'
  assert check_build._local_markdown_targets('docs/sub/guide.md', text) == {'docs/file.md', 'docs/sub/data.json'}
####


def test_distribution_metadata_requires_matching_project_versions(tmp_path) -> None:
  source = tmp_path / 'source.tar.gz'
  wheel_metadata = b'Name: exhaust-plume\nVersion: 1.0\n'

  def write_metadata(data: bytes) -> None:
    with tarfile.open(source, 'w:gz') as archive:
      member = tarfile.TarInfo('package/PKG-INFO')
      member.size = len(data)
      archive.addfile(member, io.BytesIO(data))
    ####
  ####
  write_metadata(b'Name: exhaust_plume\nVersion: 1.0\n')
  assert check_build.verify_distribution_metadata(wheel_metadata, source) == '1.0'
  write_metadata(b'Name: exhaust-plume\nVersion: 2.0\n')
  with pytest.raises(ValueError, match='versions differ'):
    check_build.verify_distribution_metadata(wheel_metadata, source)
  ####
  write_metadata(b'Name: exhaust-plume\nVersion: 1.0\nVersion: 1.0\n')
  with pytest.raises(ValueError, match='invalid distribution'):
    check_build.verify_distribution_metadata(wheel_metadata, source)
  ####
####


def test_local_markdown_targets_handle_repeated_links_and_fragments() -> None:
  text = '[one](guide.md#one) [two](guide.md#two) [source](mailto:team@example.org)'
  assert check_build._local_markdown_targets('docs/index.md', text) == {'docs/guide.md'}
####


@pytest.mark.parametrize('changed', [
  b'Requires-Python: >=3.11\n',
  b'Requires-Dist: numpy\n',
  b'Provides-Extra: plot\n',
])
def test_distribution_metadata_rejects_dependency_drift(tmp_path, changed) -> None:
  source = tmp_path / 'source.tar.gz'
  identity = b'Name: exhaust-plume\nVersion: 1.0\n'
  with tarfile.open(source, 'w:gz') as archive:
    data = identity + changed
    member = tarfile.TarInfo('package/PKG-INFO')
    member.size = len(data)
    archive.addfile(member, io.BytesIO(data))
  ####
  with pytest.raises(ValueError, match='dependency metadata differ'):
    check_build.verify_distribution_metadata(identity, source)
  ####
####


def test_wheel_rejects_missing_console_scripts(tmp_path, monkeypatch) -> None:
  from zipfile import ZipFile

  monkeypatch.setattr(check_build, 'REQUIRED_WHEEL_MODULES', ())
  wheel = tmp_path / 'missing-entry-points.whl'
  with ZipFile(wheel, 'w') as archive:
    archive.writestr('exhaust_plume/__init__.py', '')
    archive.writestr('package.dist-info/METADATA', 'Name: exhaust-plume\nVersion: 1.0\n')
    archive.writestr('package.dist-info/WHEEL', 'Wheel-Version: 1.0\n')
    archive.writestr('package.dist-info/RECORD', '')
  ####
  with pytest.raises(ValueError, match='lacks console entry points'):
    check_build.verify_wheel_contents(wheel)
  ####
####


def test_stage_product_examples_uses_archive_bytes(tmp_path, monkeypatch) -> None:
  monkeypatch.setattr(check_build, 'PRODUCT_EXAMPLE_ASSETS', ('example.json',))
  path = tmp_path / 'source.tar.gz'
  with tarfile.open(path, 'w:gz') as archive:
    member = tarfile.TarInfo('package/fixtures/products/example.json')
    data = b'{"packaged": true}'
    member.size = len(data)
    archive.addfile(member, io.BytesIO(data))
  ####
  destination = tmp_path / 'staged'
  check_build._stage_product_examples(path, destination)
  assert (destination / 'example.json').read_bytes() == data
  monkeypatch.setattr(check_build, 'PRODUCT_EXAMPLE_ASSETS', ('missing.json',))
  with pytest.raises(ValueError, match='lacks unique product example'):
    check_build._stage_product_examples(path, destination)
  ####
####


def test_stage_installed_smoke_uses_archive_bytes(tmp_path) -> None:
  path = tmp_path / 'source.tar.gz'
  with tarfile.open(path, 'w:gz') as archive:
    member = tarfile.TarInfo('package/tests/installed_smoke.py')
    data = b'print("packaged smoke")\n'
    member.size = len(data)
    archive.addfile(member, io.BytesIO(data))
  ####
  destination = tmp_path / 'smoke.py'
  check_build._stage_installed_smoke(path, destination)
  assert destination.read_bytes() == data
  empty = tmp_path / 'empty.tar.gz'
  with tarfile.open(empty, 'w:gz'):
    pass
  ####
  with pytest.raises(ValueError, match='lacks unique installed smoke'):
    check_build._stage_installed_smoke(empty, destination)
  ####
####


def test_source_contract_assets_require_nonempty_installed_smoke(tmp_path, monkeypatch) -> None:
  monkeypatch.setattr(check_build, 'PRODUCT_EXAMPLE_ASSETS', ())
  monkeypatch.setattr(check_build, 'PRODUCT_GUIDE_LINKED_DOCS', ())
  monkeypatch.setattr(check_build, 'ROADMAP_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'PUBLIC_ASSET_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'TOOLING_VERIFICATION_FILES', ())
  path = tmp_path / 'source.tar.gz'
  for smoke in (None, b'  '):
    with tarfile.open(path, 'w:gz') as archive:
      entries = [
        ('schemas/public_contract_manifest_v1.json', b'{}'),
        ('docs/product_mvp.md', b'# Product guide'),
      ]
      if smoke is not None:
        entries.append(('tests/installed_smoke.py', smoke))
      ####
      for name, content in entries:
        member = tarfile.TarInfo('package/' + name)
        member.size = len(content)
        archive.addfile(member, io.BytesIO(content))
      ####
    ####
    with pytest.raises(ValueError, match='installed smoke script'):
      check_build.verify_source_contract_assets(path)
    ####
  ####
####


def test_source_contract_assets_require_linked_documents(tmp_path, monkeypatch) -> None:
  monkeypatch.setattr(check_build, 'PRODUCT_GUIDE_LINKED_DOCS', ('docs/plan.md',))
  monkeypatch.setattr(check_build, 'ROADMAP_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'PUBLIC_ASSET_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'TOOLING_VERIFICATION_FILES', ())
  path = tmp_path / 'source.tar.gz'
  with tarfile.open(path, 'w:gz') as archive:
    for name, content in (
      ('schemas/public_contract_manifest_v1.json', b'{}'),
      ('docs/product_mvp.md', b'# Guide'),
      ('tests/installed_smoke.py', b'print("smoke")'),
    ):
      member = tarfile.TarInfo('package/' + name)
      member.size = len(content)
      archive.addfile(member, io.BytesIO(content))
    ####
  ####
  with pytest.raises(ValueError, match='linked product document: docs/plan.md'):
    check_build.verify_source_contract_assets(path)
  ####
####


def test_source_contract_assets_require_manifest_bound_bytes(tmp_path, monkeypatch) -> None:
  monkeypatch.setattr(check_build, 'PRODUCT_EXAMPLE_ASSETS', ('example.json',))
  monkeypatch.setattr(check_build, 'PRODUCT_GUIDE_LINKED_DOCS', ())
  monkeypatch.setattr(check_build, 'ROADMAP_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'PUBLIC_ASSET_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'TOOLING_VERIFICATION_FILES', ())
  archive_path = tmp_path / 'source.tar.gz'
  schema = b'{"type":"object"}'
  fixture = b'{}'
  manifest = {
    'schemas': [{'file': 'test.schema.json', 'sha256': hashlib.sha256(schema).hexdigest()}],
    'fixtures': [{'file': 'test.json', 'sha256': hashlib.sha256(fixture).hexdigest()}],
  }
  def write_archive(schema_bytes: bytes, *, extra: bool = False) -> None:
    with tarfile.open(archive_path, 'w:gz') as archive:
      for name, data in (
        ('schemas/public_contract_manifest_v1.json', json.dumps(manifest).encode()),
        ('schemas/test.schema.json', schema_bytes),
        ('fixtures/contracts/test.json', fixture),
        ('fixtures/products/example.json', fixture),
        ('docs/product_mvp.md', b'# Product guide'),
        ('tests/installed_smoke.py', b'print("smoke")'),
      ):
        entry = tarfile.TarInfo('package/' + name)
        entry.size = len(data)
        archive.addfile(entry, io.BytesIO(data))
      ####
      if extra:
        archive.addfile(tarfile.TarInfo('package/schemas/stale.schema.json'), io.BytesIO())
      ####
    ####
  ####

  write_archive(schema)
  check_build.verify_source_contract_assets(archive_path)
  write_archive(b'changed')
  with pytest.raises(ValueError, match='digest mismatch'):
    check_build.verify_source_contract_assets(archive_path)
  ####
  write_archive(schema, extra=True)
  with pytest.raises(ValueError, match='inventory differs'):
    check_build.verify_source_contract_assets(archive_path)
  ####
####


def test_export_commit_excludes_worktree_changes(tmp_path, monkeypatch) -> None:
  repository = tmp_path / 'repository'
  repository.mkdir()

  def git(*arguments: str) -> str:
    return subprocess.run(
      ['git', '-C', str(repository), *arguments],
      capture_output=True, text=True, check=True,
    ).stdout.strip()
  ####

  git('init')
  git('config', 'user.name', 'Snapshot test')
  git('config', 'user.email', 'snapshot@example.invalid')
  (repository / 'tracked.txt').write_text('committed', encoding='utf-8')
  git('add', 'tracked.txt')
  git('commit', '-m', 'snapshot')
  commit = git('rev-parse', 'HEAD')
  (repository / 'tracked.txt').write_text('modified', encoding='utf-8')
  (repository / 'untracked.txt').write_text('untracked', encoding='utf-8')
  monkeypatch.setattr(check_build, 'ROOT', repository)

  assert check_build._commit_timestamp(commit) == git('show', '-s', '--format=%ct', commit)

  destination = tmp_path / 'export'
  assert check_build._export_commit('HEAD', destination) == commit
  assert (destination / 'tracked.txt').read_text(encoding='utf-8') == 'committed'
  assert not (destination / 'untracked.txt').exists()
####


def test_export_rejects_unknown_commit(tmp_path, monkeypatch) -> None:
  monkeypatch.setattr(check_build, 'ROOT', tmp_path)
  with pytest.raises(subprocess.CalledProcessError):
    check_build._export_commit('missing-commit', tmp_path / 'export')
  ####
  assert not (tmp_path / 'export').exists()
####


def test_source_archive_normalization_is_deterministic(tmp_path) -> None:
  paths = [tmp_path / f'{index}.tar.gz' for index in range(2)]
  for index, path in enumerate(paths):
    with tarfile.open(path, 'w:gz') as archive:
      member = tarfile.TarInfo('package/file.txt')
      member.size = 4
      member.mtime = 100 + index
      member.uid = 1000 + index
      archive.addfile(member, io.BytesIO(b'data'))
    ####
    check_build._normalize_source_archive(path, 1234567890)
  ####
  assert paths[0].read_bytes() == paths[1].read_bytes()
  with tarfile.open(paths[0]) as archive:
    member = archive.getmember('package/file.txt')
    assert member.mtime == 1234567890 and member.uid == 0
    stream = archive.extractfile(member)
    assert stream is not None and stream.read() == b'data'
  ####
####


def test_package_parity_rejects_different_bytes(tmp_path) -> None:
  from zipfile import ZipFile

  wheel = tmp_path / 'wheel.whl'
  source = tmp_path / 'source.tar.gz'
  with ZipFile(wheel, 'w') as archive:
    archive.writestr('exhaust_plume/__init__.py', b'original')
  ####

  def write_source(data: bytes) -> None:
    with tarfile.open(source, 'w:gz') as archive:
      member = tarfile.TarInfo('package/src/exhaust_plume/__init__.py')
      member.size = len(data)
      archive.addfile(member, io.BytesIO(data))
    ####
  ####

  write_source(b'original')
  check_build.verify_package_parity(wheel, source)
  write_source(b'changed')
  with pytest.raises(ValueError, match='bytes differ'):
    check_build.verify_package_parity(wheel, source)
  ####
####


def test_wheel_rejects_symlink_and_nonportable_paths(tmp_path) -> None:
  from zipfile import ZipFile, ZipInfo

  wheel = tmp_path / 'unsafe.whl'
  for name, mode in (('exhaust_plume/link', 0o120777), ('a\\\\b', 0o100644), ('C:/file', 0o100644)):
    with ZipFile(wheel, 'w') as archive:
      entry = ZipInfo(name)
      entry.create_system = 3
      entry.external_attr = mode << 16
      archive.writestr(entry, 'data')
    ####
    with pytest.raises(ValueError, match='unsafe wheel entry'):
      check_build.verify_wheel_contents(wheel)
    ####
  ####
####


@pytest.mark.parametrize(('record', 'message'), [
  (None, 'asset record'),
  ({'file': 'a.json'}, 'asset digest'),
  ({'file': 'a.json', 'sha256': 123}, 'asset digest'),
  ({'file': 'a\\b.json', 'sha256': '0' * 64}, 'asset name'),
  ({'file': 'C:asset.json', 'sha256': '0' * 64}, 'asset name'),
])
def test_source_rejects_malformed_contract_records(tmp_path, monkeypatch, record, message) -> None:
  monkeypatch.setattr(check_build, 'PRODUCT_EXAMPLE_ASSETS', ())
  monkeypatch.setattr(check_build, 'PRODUCT_GUIDE_LINKED_DOCS', ())
  monkeypatch.setattr(check_build, 'ROADMAP_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'PUBLIC_ASSET_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'TOOLING_VERIFICATION_FILES', ())
  path = tmp_path / 'source.tar.gz'
  manifest = json.dumps({'schemas': [record], 'fixtures': [{}]}).encode()
  with tarfile.open(path, 'w:gz') as archive:
    for name, content in (
      ('schemas/public_contract_manifest_v1.json', manifest),
      ('docs/product_mvp.md', b'guide'), ('tests/installed_smoke.py', b'smoke'),
    ):
      member = tarfile.TarInfo('package/' + name)
      member.size = len(content)
      archive.addfile(member, io.BytesIO(content))
    ####
  ####
  with pytest.raises(ValueError, match=message):
    check_build.verify_source_contract_assets(path)
  ####
####


def test_source_rejects_unlisted_nested_contract_assets(tmp_path, monkeypatch) -> None:
  monkeypatch.setattr(check_build, 'PRODUCT_EXAMPLE_ASSETS', ())
  monkeypatch.setattr(check_build, 'PRODUCT_GUIDE_LINKED_DOCS', ())
  monkeypatch.setattr(check_build, 'ROADMAP_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'PUBLIC_ASSET_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'TOOLING_VERIFICATION_FILES', ())
  path = tmp_path / 'source.tar.gz'
  data = b'{}'
  digest = hashlib.sha256(data).hexdigest()
  manifest = {
    'schemas': [{'file': 'test.schema.json', 'sha256': digest}],
    'fixtures': [{'file': 'test.json', 'sha256': digest}],
  }
  with tarfile.open(path, 'w:gz') as archive:
    for name, content in (
      ('schemas/public_contract_manifest_v1.json', json.dumps(manifest).encode()),
      ('schemas/test.schema.json', data), ('fixtures/contracts/test.json', data),
      ('fixtures/contracts/nested/extra.json', data),
      ('docs/product_mvp.md', b'# Product guide'),
      ('tests/installed_smoke.py', b'print("smoke")'),
    ):
      member = tarfile.TarInfo('package/' + name)
      member.size = len(content)
      archive.addfile(member, io.BytesIO(content))
    ####
  ####
  with pytest.raises(ValueError, match='inventory differs'):
    check_build.verify_source_contract_assets(path)
  ####
####


def test_retained_build_cleans_up_failed_publication(tmp_path, monkeypatch) -> None:
  wheel = tmp_path / 'package.whl'
  source = tmp_path / 'package.tar.gz'
  wheel.write_bytes(b'wheel')
  source.write_bytes(b'source')
  destination = tmp_path / 'artifacts'
  copy = check_build.shutil.copy2

  def fail_second_copy(src, dst):
    if src == source:
      raise OSError('disk full')
    ####
    return copy(src, dst)
  ####

  monkeypatch.setattr(check_build.shutil, 'copy2', fail_second_copy)
  with pytest.raises(OSError, match='disk full'):
    check_build._retain_build_artifacts(
      destination, wheel, source, offline=True, source_commit=None,
      source_mode='working-tree', source_date_epoch=None, clean_source_checkout=False,
    )
  ####
  assert not destination.exists()
  assert wheel.read_bytes() == b'wheel'
####


def test_retained_build_never_removes_existing_directory(tmp_path) -> None:
  destination = tmp_path / 'artifacts'
  destination.mkdir()
  sentinel = destination / 'existing'
  sentinel.write_bytes(b'keep')
  with pytest.raises(FileExistsError):
    check_build._retain_build_artifacts(
      destination, tmp_path / 'missing.whl', tmp_path / 'missing.tar.gz',
      offline=True, source_commit=None, source_mode='working-tree',
      source_date_epoch=None, clean_source_checkout=False,
    )
  ####
  assert sentinel.read_bytes() == b'keep'
####


def test_source_documentation_index_requires_link_targets(tmp_path, monkeypatch) -> None:
  monkeypatch.setattr(check_build, 'PRODUCT_EXAMPLE_ASSETS', ())
  monkeypatch.setattr(check_build, 'PRODUCT_GUIDE_LINKED_DOCS', ())
  monkeypatch.setattr(check_build, 'ROADMAP_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'PUBLIC_ASSET_VERIFICATION_FILES', ())
  monkeypatch.setattr(check_build, 'TOOLING_VERIFICATION_FILES', ())
  path = tmp_path / 'source.tar.gz'
  with tarfile.open(path, 'w:gz') as archive:
    for name, content in (
      ('schemas/public_contract_manifest_v1.json', b'{}'),
      ('docs/product_mvp.md', b'# Guide'),
      ('docs/README.md', b'[Guide](missing.md#section)'),
      ('tests/installed_smoke.py', b'print("smoke")'),
    ):
      member = tarfile.TarInfo('package/' + name)
      member.size = len(content)
      archive.addfile(member, io.BytesIO(content))
    ####
  ####
  with pytest.raises(ValueError, match='index links to missing file: docs/missing.md'):
    check_build.verify_source_contract_assets(path)
  ####
####
