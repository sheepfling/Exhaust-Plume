from uuid import uuid4

import pytest

from exhaust_plume.api.lifecycle import CapabilityAdvertisement, ProviderDescriptor


def test_legacy_descriptor_requires_identifiable_capabilities() -> None:
  capability = CapabilityAdvertisement(capability_id='plume.visual.sectioned-tube@1', schema_version='1.0.0')
  data = dict(provider_id=uuid4(), provider_type='fixture', provider_version='1.0.0',
              capabilities=(capability,), static_time=True)
  ProviderDescriptor.model_validate(data)
  for field in ('provider_type', 'provider_version'):
    with pytest.raises(ValueError, match='blank'):
      ProviderDescriptor.model_validate({**data, field: ' '})
    ####
  ####
  with pytest.raises(ValueError, match='at least one'):
    ProviderDescriptor.model_validate({**data, 'capabilities': ()})
  ####
  with pytest.raises(ValueError, match='unique'):
    ProviderDescriptor.model_validate({**data, 'capabilities': (capability, capability)})
  ####
####
