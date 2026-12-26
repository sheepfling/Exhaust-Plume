"""A derived, single-valued first-cell visualization in axial/radial metres."""

from __future__ import annotations

from collections import Counter
from itertools import pairwise
import json
from math import dist, fsum, hypot, isclose, isfinite, pi, tan, ulp
from pathlib import Path
from sys import float_info
from typing import Literal

from pydantic import Field, model_validator

from exhaust_plume.contracts import AxisymmetricZoneData, AxisymmetricZoneFieldResult, canonical_digest
from exhaust_plume.contracts.common_v1 import ApiModel
from exhaust_plume.geometry import polygon_signed_area, validate_polygon
from exhaust_plume.models.nozzle import AmbientInput, NozzleExitState, derive_ambient_state, derive_nozzle_exit_from_geometry
from exhaust_plume.products._region_geometry import overlap_pairs
from exhaust_plume.providers.shock_cell_visual import ShockCellVisualConfiguration, ShockCellVisualOperatingState
from exhaust_plume.util.aero.flow_state import FlowState
from exhaust_plume.util.aero.oblique_shock import ObliqueShockState
from exhaust_plume.validation.envelope import NozzleCaseAssessment, NozzleValidityCase

Point = tuple[float, float]
Polygon = tuple[Point, ...]


def _edges(polygon: Polygon):
  return pairwise((*polygon, polygon[0]))
####


def _contains(polygon: Polygon, x: float, r: float) -> bool:
  """Closed polygon. Evaluate both copies of a shared edge in the same direction."""
  inside = False
  for (a, b), (c, d) in _edges(polygon):
    if (b, a) > (d, c):
      a, b, c, d = c, d, a, b
    ####
    if not b <= r <= d:
      continue
    ####
    if min(a, c) <= x <= max(a, c):
      # A computed point on an inclined face can miss it by roundoff.
      # Limit the determinant test to the exact bounding box of the edge.
      scale = abs(d - b)*max(abs(a), abs(c)) + abs(c - a)*max(abs(b), abs(d))
      if abs((x - a)*(d - b) - (r - b)*(c - a)) <= 4*float_info.epsilon*scale:
        return True
      ####
    ####
    if r < d and x < a + (c-a)*((r-b)/(d-b)):
      inside = not inside
    ####
  ####
  return inside
####


class RegionPartition(ApiModel):
  """An exploratory display partition. Zone order defines ownership of seams."""

  model_id: Literal['straight-first-cell-partition-v1'] = 'straight-first-cell-partition-v1'
  case_id: str = Field(min_length=1)
  source_result_id: str = Field(min_length=1)
  source_snapshot_id: str = Field(min_length=1)
  source_result_digest_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
  output_frame_id: Literal['straight-axisymmetric-xr'] = 'straight-axisymmetric-xr'
  applicability: Literal['exploratory'] = 'exploratory'
  boundary_rule: Literal['last-zone-on-shared-edge-or-vertex'] = 'last-zone-on-shared-edge-or-vertex'
  outline_xr_m: Polygon
  zones: tuple[AxisymmetricZoneData, ...] = Field(min_length=1)

  @model_validator(mode='after')
  def validate_tiling(self) -> RegionPartition:
    """Cancel oriented edges against a separately constructed perimeter.

    A simple positive polygon contributes winding one to its interior.
    Opposing edges cancel exactly. Equality with the outline's winding thus
    rules out holes and double coverage, including arbitrarily thin slivers.
    """
    if len({z.zone_id for z in self.zones}) != len(self.zones):
      raise ValueError('Duplicate partition zone IDs')
    ####
    outline = validate_polygon(self.outline_xr_m)
    if not outline.is_valid or polygon_signed_area(self.outline_xr_m) <= 0:
      raise ValueError('Expected a simple counterclockwise first-cell outline')
    ####
    edges = Counter(_edges(tuple(reversed(self.outline_xr_m))))
    areas = []
    for zone in self.zones:
      area = polygon_signed_area(zone.polygon_xr_m)
      if area <= 0 or any(x < 0 or r < 0 for x, r in zone.polygon_xr_m):
        raise ValueError(f'Invalid orientation or negative coordinate for {zone.zone_id}')
      ####
      areas.append(area)
      edges.update(_edges(zone.polygon_xr_m))
    ####
    if any(n != 1 or edges[b, a] != 1 for (a, b), n in edges.items()):
      raise ValueError('Unpaired or duplicated partition edge')
    ####
    if not isclose(fsum(areas), polygon_signed_area(self.outline_xr_m), rel_tol=1e-12) or overlap_pairs(self.zones):
      raise ValueError('First-cell area or overlap audit failed')
    ####
    return self
  ####

  def sample_xyz(self, x_m: float, y_m: float, z_m: float) -> AxisymmetricZoneData | None:
    """Revolve the same partition around the local positive x axis."""
    return self.sample(x_m, hypot(y_m, z_m))
  ####

  def sample(self, x_m: float, r_m: float) -> AxisymmetricZoneData | None:
    """Return the one owning state, including on the perimeter. Outside returns None."""
    if not isfinite(x_m) or not isfinite(r_m):
      raise ValueError('Point coordinates must be finite')
    ####
    if x_m < 0 or r_m < 0:
      return None
    ####
    for zone in reversed(self.zones):
      if _contains(zone.polygon_xr_m, x_m, r_m):
        return zone
      ####
    ####
    return None
  ####
####


def _validate_source(case: NozzleValidityCase, state: NozzleExitState, field: AxisymmetricZoneFieldResult) -> None:
  if (case.max_cells, case.expansion_characteristics, case.compression_characteristics) != (1, 2, 1):
    raise ValueError('Partition requires one cell, two expansion characteristics and one compression characteristic')
  ####
  meta = field.metadata
  config = ShockCellVisualConfiguration(pressure_match_rtol=case.pressure_match_rtol)
  ambient = derive_ambient_state(AmbientInput(pressure_Pa=case.ambient_pressure_Pa, temperature_K=case.ambient_temperature_K), case.gas)
  operating = ShockCellVisualOperatingState(nozzle_exit=state, ambient=ambient, time_s=meta.snapshot.time_s)
  if (meta.output_frame_id != 'straight-axisymmetric-xr'
      or meta.provenance.model_lineage_id != 'shock-cell-basic-v1'
      or meta.provenance.configuration_digest_sha256 != canonical_digest(config)
      or meta.snapshot.dynamic_state_digest_sha256 != canonical_digest({'operating_state': operating})
      or state != derive_nozzle_exit_from_geometry(case.geometry, total_pressure_Pa=case.total_pressure_Pa,
                                                  total_temperature_K=case.total_temperature_K, gas=case.gas)):
    raise ValueError('Region source does not match the nozzle case and configuration')
  ####
####


def _shock(index: int, label: str, polygon: Polygon, state: ObliqueShockState) -> AxisymmetricZoneData:
  return AxisymmetricZoneData(
    zone_id=f'cell-1-zone-{index}', cell_index=1, region_label=label, region_type='ObliqueShock', phase='ObliqueShock',
    polygon_xr_m=polygon, mach=state.mach, static_pressure_Pa=state.static_pressure,
    static_temperature_K=state.static_temperature, density_kgpm3=state.static_density,
    shock_angle_rad=state.shock_angle_rad, turn_angle_rad=state.oblique_angle_rad,
  )
####


def build_region_partition(
    case: NozzleValidityCase,
    state: NozzleExitState,
    field: AxisymmetricZoneFieldResult,
) -> RegionPartition:
  """Close the incident and reflected compression at one point on the axis.

  Letters follow calculateUnderExpandedPlumeZones. Retain the upstream fan
  states. Recompute both compression states from the last fan, independently
  of whether the original self-crossing pressure polygon was discarded.
  """
  _validate_source(case, state, field)
  precursor = state.static_pressure_Pa < case.ambient_pressure_Pa
  labels = ['Nozzle Exit']
  if precursor:
    labels.extend(['Pressure Equalization Compression', 'Centerline Compression'])
  ####
  labels.extend(['Expansion Fan'] * 2 + ['Reflected Expansion Fan'] * 2)
  prefix = field.zones[:len(labels)]
  tail = field.zones[len(labels):]
  if ([z.region_label for z in prefix] != labels
      or [z.region_label for z in tail] not in (['Centerline Compression Exit'],
                                              ['Pressure Equalization Compression', 'Centerline Compression Exit'])
      or any(z.zone_id != f'cell-1-zone-{i}' or z.cell_index != 1 for i, z in enumerate(prefix, 1))):
    raise ValueError('Unsupported or incomplete first-cell wave sequence')
  ####
  fan, outer, _, last = prefix[-4:]
  upstream = FlowState(mach=last.mach, static_pressure=last.static_pressure_Pa,
                       static_temperature=last.static_temperature_K, static_density=last.density_kgpm3, gamma=state.gas.gamma)
  incident = ObliqueShockState.fromUpstreamStateToEqualizedPressureState(upstream, case.ambient_pressure_Pa)
  # Return through the actual incoming turn so that the post-reflection
  # velocity is axial, as in the overexpanded precursor.
  outgoing = ObliqueShockState.fromUpstreamState(incident, incident.oblique_angle_deg)
  theta = float(incident.oblique_angle_rad)
  phi = float(outgoing.shock_angle_rad) - theta
  if not (0 < theta < incident.shock_angle_rad < pi/2 and 0 < phi < pi/2):
    raise ValueError('No forward attached reflection')
  ####
  # The first descending fan edge has a T-junction at E. Split D-A there
  # and use the same vertex objects for both faces of every shared edge.
  a, c, d = fan.polygon_xr_m
  _, e, f = outer.polygon_xr_m
  _, g, _ = last.polygon_xr_m
  h = (g[0] + g[1]/tan(incident.shock_angle_rad), 0.0)
  # Intersect the outward shock from H with the inward slipline from G.
  # No imposed terminal radius or second independently projected intercept.
  dx = (g[1] - (h[0]-g[0])*tan(theta)) / (tan(phi) + tan(theta))
  i = (h[0] + dx, dx*tan(phi))
  k = (i[0], 0.0)
  if not (d[0] < g[0] < h[0] < i[0] and 0 < i[1] < g[1]):
    raise ValueError('Terminal rays do not bound a forward first cell')
  ####
  lip, origin, start = prefix[0].polygon_xr_m
  polygons: list[Polygon] = [(lip, origin, start)]
  axis = [origin, start]
  if precursor:
    polygons.extend([(lip, start, a), (a, start, c)])
    axis.append(c)
  ####
  polygons.extend([(a, c, d, e), (a, e, f), (f, e, d, g), (d, h, g)])
  # Reject upstream defects before reconstructing the terminal waves.
  # Only split the existing fan edge
  # and reconcile coordinate roundoff at shared vertices.
  tolerance = 64 * ulp(max(h[0], g[1], lip[1]))
  if (not (a[0] < e[0] < d[0])
      or abs((e[1]-a[1])*(d[0]-a[0]) - (e[0]-a[0])*(d[1]-a[1])) > tolerance*dist(a, d)):
    raise ValueError('Fan intersection is off the descending edge')
  ####
  for source, polygon in zip(prefix, polygons, strict=True):
    if any(min(dist(vertex, point) for point in polygon) > tolerance for vertex in source.polygon_xr_m):
      raise ValueError(f'Inconsistent upstream vertices for {source.zone_id}')
    ####
  ####
  zones = [
    AxisymmetricZoneData.model_validate({**z.model_dump(), 'polygon_xr_m': polygon})
    for z, polygon in zip(prefix, polygons, strict=True)
  ]
  zones.extend([
    _shock(len(prefix)+1, 'Pressure Equalization Compression', (g, h, i), incident),
    _shock(len(prefix)+2, 'Centerline Compression Exit', (i, h, k), outgoing),
  ])
  outline = (*axis, d, h, k, i, g, f, a, *((lip,) if precursor else ()))
  return RegionPartition(
    case_id=case.case_id, source_result_id=field.metadata.result_id, source_snapshot_id=field.metadata.snapshot.snapshot_id,
    source_result_digest_sha256=canonical_digest(field), outline_xr_m=outline, zones=tuple(zones),
  )
####


def write_partition_viewer(
    path: Path, case: NozzleValidityCase, assessment: NozzleCaseAssessment,
    result: AxisymmetricZoneFieldResult, partition: RegionPartition,
) -> Path:
  """Render the same offline region viewer with a single nozzle case."""
  point = assessment.model_dump(mode='json')
  point.update(regions='mapped', reasons=' / '.join(assessment.reasons), suite='single')
  data = [{
    'case': case.model_dump(mode='json'), 'field': result.model_dump(mode='json'), 'point': point,
    'overlaps': overlap_pairs(result.zones), 'partition': partition.model_dump(mode='json'),
  }]
  payload = json.dumps(data, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
  template = Path(__file__).with_name('coverage_regions.html').read_text(encoding='utf-8')
  path.write_text(template.replace('/* REGION_CASES */', payload), encoding='utf-8')
  return path
####
