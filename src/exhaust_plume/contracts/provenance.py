"""Provenance carried by every provider snapshot."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True, slots=True)
class PlumeProvenance:
  """Identity of the provider and source artifacts behind a snapshot."""

  provider_id: str
  provider_version: str
  source_references: tuple[str, ...] = ()
  calibration_id: str | None = None
  metadata: Mapping[str, str] = field(default_factory=dict)

  def __post_init__(self) -> None:
    if not all(isinstance(value, str) and value.strip() for value in (
      self.provider_id, self.provider_version,
    )):
      raise ValueError('provenance provider identity must not be empty')
    ####
    if isinstance(self.source_references, str):
      raise TypeError('source_references must be a sequence of strings')
    ####
    references = tuple(self.source_references)
    if any(not isinstance(value, str) or not value.strip() for value in references):
      raise ValueError('source references must be nonempty strings')
    ####
    if self.calibration_id is not None and (
      not isinstance(self.calibration_id, str) or not self.calibration_id.strip()
    ):
      raise ValueError('calibration identity must be a nonempty string')
    ####
    if not isinstance(self.metadata, Mapping) or any(
      not isinstance(key, str) or not key.strip() or not isinstance(value, str)
      for key, value in self.metadata.items()
    ):
      raise ValueError('provenance metadata must map nonempty string keys to strings')
    ####
    object.__setattr__(self, 'source_references', references)
    object.__setattr__(self, 'metadata', MappingProxyType(dict(self.metadata)))
  ####
####
