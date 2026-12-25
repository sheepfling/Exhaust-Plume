"""0.1.x compatibility lifecycle for the pre-v1 API surface.

New providers use ``exhaust_plume.contracts.lifecycle_v1``. This module is
retained only for callers of the original request/envelope ABI.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from exhaust_plume.api.contracts import ProductResult, SnapshotRequest, StrictFrozenModel


class CapabilityAdvertisement(StrictFrozenModel):
  capability_id: str = Field(min_length=1)
  schema_version: str = Field(pattern=r'^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$')
####


class ProviderDescriptor(StrictFrozenModel):
  provider_id: UUID
  provider_type: str = Field(min_length=1)
  provider_version: str = Field(min_length=1)
  capabilities: tuple[CapabilityAdvertisement, ...]
  static_time: bool

  @field_validator('provider_type', 'provider_version')
  @classmethod
  def validate_identity_text(cls, value: str) -> str:
    if not value.strip():
      raise ValueError('provider identity text must not be blank')
    ####
    return value
  ####

  @model_validator(mode='after')
  def validate_capabilities(self) -> ProviderDescriptor:
    if not self.capabilities:
      raise ValueError('provider must advertise at least one capability')
    ####
    identities = [(capability.capability_id, capability.schema_version) for capability in self.capabilities]
    if len(set(identities)) != len(identities):
      raise ValueError('provider capabilities must be unique')
    ####
    return self
  ####
####


class ProductRequest(StrictFrozenModel):
  capability_id: str = Field(min_length=1)
  schema_version: str = Field(pattern=r'^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$')
####


@runtime_checkable
class PlumeSnapshot(Protocol):
  @property
  def snapshot_id(self) -> UUID:
    ...

  @property
  def requested_time_s(self) -> float:
    ...

  @property
  def actual_time_s(self) -> float:
    ...

  def get_product(self, request: ProductRequest) -> ProductResult:
    ...
####


@runtime_checkable
class PlumeSession(Protocol):
  @property
  def session_id(self) -> UUID:
    ...

  def snapshot(self, request: SnapshotRequest) -> PlumeSnapshot:
    ...

  def close(self) -> None:
    ...
####


@runtime_checkable
class PlumeProvider(Protocol):
  @property
  def descriptor(self) -> ProviderDescriptor:
    ...

  def create_session(self) -> PlumeSession:
    ...
####
