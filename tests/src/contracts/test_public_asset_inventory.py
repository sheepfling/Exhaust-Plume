from pathlib import Path
from hashlib import sha256
import json
import shutil

import pytest

from scripts.check_public_contract_assets import ROOT, _assert_asset_inventory, _validate_assets


def test_asset_inventory_rejects_missing_and_stale_files(tmp_path: Path) -> None:
  published = tmp_path / 'published'
  generated = tmp_path / 'generated'
  for root in (published, generated):
    (root / 'schemas').mkdir(parents=True)
    (root / 'fixtures/contracts').mkdir(parents=True)
    (root / 'schemas/current.schema.json').touch()
  ####
  (published / 'schemas/public_contract_freeze_v1.json').touch()
  (generated / 'fixtures/contracts/current.json').touch()
  (published / 'fixtures/contracts/stale.json').touch()
  with pytest.raises(AssertionError, match='missing=.*current.json.*unexpected=.*stale.json'):
    _assert_asset_inventory(published, generated)
  ####
  (published / 'fixtures/contracts/stale.json').unlink()
  (published / 'fixtures/contracts/current.json').touch()
  _assert_asset_inventory(published, generated)
####


def test_manifest_rejects_wrong_capability_schema_mapping(tmp_path: Path) -> None:
  shutil.copytree(ROOT / 'schemas', tmp_path / 'schemas')
  shutil.copytree(ROOT / 'fixtures/contracts', tmp_path / 'fixtures/contracts')
  manifest_path = tmp_path / 'schemas/public_contract_manifest_v1.json'
  manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
  manifest['capabilities'][0]['request_schema_id'] = 'spectral_signature_v1'
  manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
  with pytest.raises(AssertionError, match='schema mapping differs'):
    _validate_assets(tmp_path)
  ####
####


def test_manifest_rejects_changed_fixture_digest(tmp_path: Path) -> None:
  shutil.copytree(ROOT / 'schemas', tmp_path / 'schemas')
  shutil.copytree(ROOT / 'fixtures/contracts', tmp_path / 'fixtures/contracts')
  (tmp_path / 'fixtures/contracts/spectral_signature_v1.json').write_text('{}')
  with pytest.raises(AssertionError, match='public manifest digest differs'):
    _validate_assets(tmp_path)
  ####
####


def test_manifest_fixture_model_is_validated_even_with_matching_digest(tmp_path: Path) -> None:
  from jsonschema.exceptions import ValidationError

  shutil.copytree(ROOT / 'schemas', tmp_path / 'schemas')
  shutil.copytree(ROOT / 'fixtures/contracts', tmp_path / 'fixtures/contracts')
  fixture = tmp_path / 'fixtures/contracts/spectral_signature_v1.json'
  fixture.write_text('{}', encoding='utf-8')
  manifest_path = tmp_path / 'schemas/public_contract_manifest_v1.json'
  manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
  record = next(item for item in manifest['fixtures'] if item['file'] == fixture.name)
  record['sha256'] = sha256(fixture.read_bytes()).hexdigest()
  manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
  with pytest.raises(ValidationError):
    _validate_assets(tmp_path)
  ####
####
