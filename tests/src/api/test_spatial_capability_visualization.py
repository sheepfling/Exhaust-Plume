from __future__ import annotations

import json
from dataclasses import replace
from math import pow

import pytest

from exhaust_plume import AmbientInput, CaloricallyPerfectGas, NozzleExitInput, derive_ambient_state, derive_uniform_nozzle_exit
from exhaust_plume.api import (
  AXISYMMETRIC_ZONE_FIELD_VISUALIZATION_SCHEMA,
  AxisymmetricZoneFieldVisualization,
  visualize_projected_area,
  visualize_spatial_support,
  visualize_axisymmetric_zone_field,
)
from exhaust_plume.contracts import CapabilityId
from exhaust_plume.providers import (
  ShockCellAnalyticalConfiguration,
  ShockCellAnalyticalDefinition,
  ShockCellAnalyticalOperatingState,
  ShockCellAnalyticalProvider,
)


def _operating_state(exit_pressure_ratio: float) -> ShockCellAnalyticalOperatingState:
  gas = CaloricallyPerfectGas.dry_air()
  mach = 3.0
  ambient_pressure = 100_000.0
  total_pressure = ambient_pressure * exit_pressure_ratio * pow(
    1.0 + (gas.gamma - 1.0) / 2.0 * mach**2,
    gas.gamma / (gas.gamma - 1.0),
  )
  exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(
      mach=mach,
      total_pressure_Pa=total_pressure,
      total_temperature_K=800.0,
      exit_radius_m=1.0,
    ),
    gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=ambient_pressure, temperature_K=300.0),
    gas,
  )
  return ShockCellAnalyticalOperatingState(nozzle_exit=exit_state, ambient=ambient)
####


def _snapshot(exit_pressure_ratio: float = 1.1):
  provider = ShockCellAnalyticalProvider()
  session = provider.create_session(
    ShockCellAnalyticalDefinition(nozzle_radius_m=1.0),
    ShockCellAnalyticalConfiguration(maximum_construction_passes=1),
  )
  return session.snapshot(_operating_state(exit_pressure_ratio))
####


def test_axisymmetric_zone_visualization_preserves_exact_field_and_lineage() -> None:
  snapshot = _snapshot()
  result = visualize_axisymmetric_zone_field(snapshot)

  assert isinstance(result, AxisymmetricZoneFieldVisualization)
  assert result.schema == AXISYMMETRIC_ZONE_FIELD_VISUALIZATION_SCHEMA
  assert result.view_kind == 'axisymmetric-meridional-xr'
  assert result.revolution_applied is False
  assert result.source.capability_id == CapabilityId.AXISYMMETRIC_ZONE_FIELD.value
  assert result.source.major_version == 1
  assert result.source.provider_id == snapshot.descriptor.provider_id
  assert result.source.provider_version == snapshot.descriptor.provider_version
  assert result.source.snapshot_id == snapshot.snapshot_id
  assert result.source.provenance == snapshot.provenance
  assert result.source.fidelity == snapshot.descriptor.fidelity
  assert result.source.termination == snapshot.termination
  assert len(result.source.content_sha256) == 64

  field = snapshot.get_capability(CapabilityId.AXISYMMETRIC_ZONE_FIELD, 1)
  assert len(result.zones) == len(field.zones) > 0
  for view_zone, source_zone in zip(result.zones, field.zones, strict=True):
    assert view_zone.zone_id == source_zone.zone_id
    assert view_zone.polygon_xr_m == tuple(
      (float(point[0]), float(point[1]))
      for point in source_zone.polygon_xr_m
    )
    assert view_zone.static_pressure_Pa == source_zone.static_pressure_Pa
    assert view_zone.static_temperature_K == source_zone.static_temperature_K
    assert view_zone.density_kgpm3 == source_zone.density_kgpm3
    assert view_zone.mach == source_zone.mach
    assert view_zone.phase == source_zone.phase
    assert view_zone.cell_index == source_zone.cell_index
  ####

  channels = {channel.channel_id: channel for channel in result.scalar_channels}
  assert channels['static_pressure'].unit == 'Pa'
  assert channels['static_temperature'].unit == 'K'
  assert channels['density'].unit == 'kg m^-3'
  assert channels['mach'].unit == '1'
  assert channels['static_pressure'].values == tuple(zone.static_pressure_Pa for zone in result.zones)
  assert channels['static_temperature'].values == tuple(zone.static_temperature_K for zone in result.zones)
  assert channels['density'].values == tuple(zone.density_kgpm3 for zone in result.zones)
  assert channels['mach'].values == tuple(zone.mach for zone in result.zones)
  assert json.loads(json.dumps(result.model_dump(), allow_nan=False))['revolution_applied'] is False
####


def test_axisymmetric_zone_visualization_keeps_empty_field_empty() -> None:
  snapshot = _snapshot(exit_pressure_ratio=1.0)
  result = visualize_axisymmetric_zone_field(snapshot)

  assert result.zones == ()
  assert all(channel.values == () for channel in result.scalar_channels)
  assert result.source.termination is snapshot.termination
####


def test_spatial_support_visualization_preserves_exact_aabb_projections() -> None:
  snapshot = _snapshot()
  result = visualize_spatial_support(snapshot)
  source = snapshot.get_capability(CapabilityId.SPATIAL_SUPPORT, 1)

  assert result.source.capability_id == CapabilityId.SPATIAL_SUPPORT.value
  assert result.source.snapshot_id == snapshot.snapshot_id
  assert result.source.provenance == snapshot.provenance
  assert result.source.content_sha256
  assert result.minimum_m == source.plume_frame_aabb_min_m
  assert result.maximum_m == source.plume_frame_aabb_max_m
  assert result.characteristic_extent_m == source.characteristic_extent_m
  assert result.support_definition == source.support_definition
  assert result.is_conservative is source.is_conservative
  assert tuple(projection.plane_id for projection in result.projections) == ('xy', 'xz', 'yz')
  assert result.projections[0].minimum_m == result.minimum_m[:2]
  assert result.projections[0].maximum_m == result.maximum_m[:2]
  assert result.projections[1].minimum_m == (result.minimum_m[0], result.minimum_m[2])
  assert result.projections[1].maximum_m == (result.maximum_m[0], result.maximum_m[2])
  assert result.projections[2].minimum_m == result.minimum_m[1:]
  assert result.projections[2].maximum_m == result.maximum_m[1:]
  payload = json.loads(json.dumps(result.model_dump(), allow_nan=False))
  assert 'not a plume surface' in payload['geometry_interpretation']
  assert payload['conservatism_interpretation'] == 'provider-declared; not independently validated by this view'
####


def test_projected_area_visualization_keeps_only_declared_numeric_metadata() -> None:
  snapshot = _snapshot()
  result = visualize_projected_area(snapshot)
  source = snapshot.get_capability(CapabilityId.PROJECTED_AREA, 1)

  assert result.source.capability_id == CapabilityId.PROJECTED_AREA.value
  assert result.source.snapshot_id == snapshot.snapshot_id
  assert result.source.provenance == snapshot.provenance
  assert result.source.content_sha256
  assert result.reference_area_m2 == source.reference_area_m2
  assert result.closed_zone_count == source.closed_zone_count
  payload = json.loads(json.dumps(result.model_dump(), allow_nan=False))
  assert 'no plume shape' in payload['geometry_interpretation']
  assert 'polygons' not in payload
####


@pytest.mark.parametrize('closed_zone_count', (True, 1.5, -1))
def test_projected_area_visualization_rejects_invalid_zone_counts(closed_zone_count: object) -> None:
  result = visualize_projected_area(_snapshot())

  with pytest.raises(ValueError, match='closed_zone_count must be a nonnegative integer'):
    replace(result, closed_zone_count=closed_zone_count)
  ####
####
