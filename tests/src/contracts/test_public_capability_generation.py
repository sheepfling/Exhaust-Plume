from types import SimpleNamespace

import pytest

from scripts import generate_public_contract_assets as assets


def test_manifest_uses_product_specs_and_public_schema_ids() -> None:
  records = {record['wire_id']: record for record in assets._capability_manifest()}
  model_ids = {model: name for name, model in assets.PUBLIC_CONTRACT_MODELS}
  for wire_id, spec in assets.PRIMARY_PRODUCT_CAPABILITY_SPECS.items():
    assert records[wire_id]['request_schema_id'] == model_ids[spec.request_type]
    assert records[wire_id]['result_schema_id'] == model_ids[spec.result_type]
  ####
####


def test_manifest_rejects_product_without_public_schema(monkeypatch: pytest.MonkeyPatch) -> None:
  wire_id, spec = next(iter(assets.PRIMARY_PRODUCT_CAPABILITY_SPECS.items()))
  invalid = SimpleNamespace(capability=spec.capability, request_type=object, result_type=spec.result_type)
  monkeypatch.setattr(assets, 'PRIMARY_PRODUCT_CAPABILITY_SPECS', {wire_id: invalid})
  with pytest.raises(ValueError, match='lacks public schemas'):
    assets._capability_manifest()
  ####
####
