"""Fail when canonical public schemas, fixtures, or manifest drift."""

from __future__ import annotations

import json
import hashlib
import sys
import tempfile
from pathlib import Path

from jsonschema import Draft202012Validator

# Make this release-facing check executable both through ``scripts/ci.py`` and
# directly from a checkout.  The CI wrapper supplies these paths in
# ``PYTHONPATH``; a direct invocation should not depend on that wrapper.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from exhaust_plume.contracts.schema_v1 import PUBLIC_CONTRACT_MODELS  # noqa: E402
from exhaust_plume.contracts.capability import CANONICAL_CAPABILITY_IDENTITIES  # noqa: E402
from exhaust_plume.contracts.specs_v1 import PRIMARY_PRODUCT_CAPABILITY_SPECS  # noqa: E402

from generate_public_contract_assets import generate_assets  # noqa: E402


def _assert_same_bytes(expected_root: Path, generated_root: Path, relative_paths: tuple[str, ...]) -> None:
  for relative_path in relative_paths:
    expected = expected_root / relative_path
    generated = generated_root / relative_path
    if expected.read_bytes() != generated.read_bytes():
      raise AssertionError(f'generated public asset differs: {relative_path}')
    ####
  ####
####


def _assert_asset_inventory(expected_root: Path, generated_root: Path) -> None:
  """Reject stale public assets that are no longer in the generated registry."""
  for directory in ('schemas', 'fixtures/contracts'):
    def inventory(root: Path) -> set[str]:
      return {
        path.relative_to(root / directory).as_posix()
        for path in (root / directory).rglob('*') if path.is_file() or path.is_symlink()
      }
    ####
    expected = inventory(generated_root)
    if directory == 'schemas':
      # The historical freeze is maintained separately from generated assets.
      expected.add('public_contract_freeze_v1.json')
    ####
    published = inventory(expected_root)
    if published != expected:
      raise AssertionError(
        f'public asset inventory differs in {directory}: '
        f'missing={sorted(expected - published)}, unexpected={sorted(published - expected)}'
      )
    ####
  ####
####


def _validate_assets(root: Path) -> None:
  schemas = {
    name: json.loads((root / 'schemas' / f'{name}.schema.json').read_text(encoding='utf-8'))
    for name, _ in PUBLIC_CONTRACT_MODELS
  }
  for schema in schemas.values():
    Draft202012Validator.check_schema(schema)
  ####
  manifest = json.loads((root / 'schemas/public_contract_manifest_v1.json').read_text(encoding='utf-8'))
  for directory, key in (('schemas', 'schemas'), ('fixtures/contracts', 'fixtures')):
    records = manifest.get(key)
    if not isinstance(records, list) or not records:
      raise AssertionError(f'public manifest lacks {key}')
    ####
    names: set[str] = set()
    for record in records:
      name = record.get('file') if isinstance(record, dict) else None
      if not isinstance(name, str) or Path(name).name != name or name in names:
        raise AssertionError(f'unsafe or duplicate {key} manifest entry')
      ####
      names.add(name)
      path = root / directory / name
      if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != record.get('sha256'):
        raise AssertionError(f'public manifest digest differs: {directory}/{name}')
      ####
    ####
  ####
  records = manifest['capabilities']
  identities = {identity.wire_id for identity in CANONICAL_CAPABILITY_IDENTITIES}
  if len(records) != len(identities) or {record['wire_id'] for record in records} != identities:
    raise AssertionError('manifest capability inventory differs from the canonical registry')
  ####
  model_ids = {model: name for name, model in PUBLIC_CONTRACT_MODELS}
  for record in records:
    spec = PRIMARY_PRODUCT_CAPABILITY_SPECS.get(record['wire_id'])
    expected = (
      (None, None) if spec is None
      else (model_ids[spec.request_type], model_ids[spec.result_type])
    )
    if (record['request_schema_id'], record['result_schema_id']) != expected:
      raise AssertionError(f"manifest schema mapping differs for {record['wire_id']}")
    ####
  ####
  models = {model.__name__: (name, model) for name, model in PUBLIC_CONTRACT_MODELS}
  if len(models) != len(PUBLIC_CONTRACT_MODELS):
    raise AssertionError('public contract model names must be unique')
  ####
  for record in manifest['fixtures']:
    name = record['file']
    model_entry = models.get(record.get('model'))
    if model_entry is None or type(record.get('valid')) is not bool:
      raise AssertionError(f'invalid fixture model or validity: {name}')
    ####
    schema_id, model = model_entry
    value = json.loads((root / 'fixtures/contracts' / name).read_text(encoding='utf-8'))
    if record['valid']:
      Draft202012Validator(schemas[schema_id]).validate(value)
      model.model_validate(value)
    else:
      expected_error = record.get('expected_error')
      if not isinstance(expected_error, str) or not expected_error:
        raise AssertionError(f'invalid fixture lacks expected error: {name}')
      ####
      try:
        model.model_validate(value)
      except ValueError as error:
        if expected_error not in str(error):
          raise AssertionError(f'invalid fixture failed for an unexpected reason: {name}') from error
        ####
      else:
        raise AssertionError(f'invalid fixture unexpectedly validated: {name}')
      ####
    ####
  ####
####


def main() -> None:
  with tempfile.TemporaryDirectory(prefix='exhaust-plume-assets-') as temporary:
    generated_root = Path(temporary)
    generate_assets(
      schema_directory=generated_root / 'schemas',
      fixture_directory=generated_root / 'fixtures/contracts',
      manifest_path=generated_root / 'schemas/public_contract_manifest_v1.json',
    )
    _assert_asset_inventory(ROOT, generated_root)
    relative_paths = tuple(
      [f'schemas/{name}.schema.json' for name, _ in PUBLIC_CONTRACT_MODELS]
      + [
        'fixtures/contracts/visual_sectioned_tube_v1.json',
        'fixtures/contracts/spectral_signature_v1.json',
        'fixtures/contracts/spectral_ray_transfer_v1.json',
        'fixtures/contracts/invalid_visual_nonmonotonic.json',
        'schemas/public_contract_manifest_v1.json',
      ]
    )
    _assert_same_bytes(ROOT, generated_root, relative_paths)
    _validate_assets(ROOT)
  ####
  print('canonical public schemas, fixtures, and manifest are deterministic and valid')
####


if __name__ == '__main__':
  main()
####
