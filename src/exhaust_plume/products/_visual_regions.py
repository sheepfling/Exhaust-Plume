"""Source-bound region exports for the simple straight nozzle study."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
import csv
import json
from math import hypot
from pathlib import Path

from exhaust_plume.contracts import (
  ApiModel,
  ApplicabilityStatus,
  AxisymmetricZoneData,
  AxisymmetricZoneFieldRequest,
  AxisymmetricZoneFieldResult,
  ImmutableProductSnapshot,
  Pose,
  SPATIAL_AXISYMMETRIC_ZONE_FIELD_V1,
  canonical_digest,
)
from exhaust_plume.models.nozzle import (
  AmbientInput,
  AmbientState,
  NozzleExitState,
  derive_ambient_state,
  derive_nozzle_exit_from_geometry,
)
from exhaust_plume.products._export_staging import stage_exports
from exhaust_plume.products._region_geometry import overlap_pairs
from exhaust_plume.products.workflow_interactive import write_interactive_product_gallery
from exhaust_plume.products.workflow_visual import write_visual_result_json
from exhaust_plume.products.workflow_zone_gallery import _field_data, _write_zone_values_csv
from exhaust_plume.providers.shock_cell_visual import (
  ShockCellVisualConfiguration,
  ShockCellVisualDefinition,
  ShockCellVisualProvider,
)
from exhaust_plume.validation.envelope import NozzleCaseAssessment, NozzleValidityCase, evaluate_nozzle_case


@contextmanager
def region_snapshot(
  case: NozzleValidityCase,
  state: NozzleExitState,
  ambient: AmbientState,
  *,
  time_s: float = 0.0,
) -> Iterator[ImmutableProductSnapshot]:
  """Use the same solver settings and operating point for the CLI and coverage study."""

  configuration = ShockCellVisualConfiguration(
    num_expansion_lines=case.expansion_characteristics,
    num_compression_lines=case.compression_characteristics,
    maximum_construction_passes=case.max_cells,
    pressure_match_rtol=case.pressure_match_rtol,
  )
  session = ShockCellVisualProvider(configuration).create_session(
    definition=ShockCellVisualDefinition(nozzle_radius_m=state.radius_m),
  )
  try:
    yield session.create_snapshot(
      time_s=time_s,
      source_pose=Pose(frame_id='world', translation_m=(0., 0., 0.), rotation_xyzw=(0., 0., 0., 1.)),
      dynamic_state={'nozzle_exit': state},
      ambient_state={'ambient': ambient},
    )
  finally:
    session.close()
  ####
####


def _region_source(
  case: NozzleValidityCase,
  *,
  time_s: float,
) -> tuple[NozzleCaseAssessment, NozzleExitState, AxisymmetricZoneFieldResult]:
  """Require the same finite provider field for both region export modes."""

  assessment = evaluate_nozzle_case(case)
  if assessment.validity_status is ApplicabilityStatus.OUTSIDE:
    raise ValueError(f"Cannot export {case.case_id} ({' / '.join(assessment.reasons)})")
  ####
  if not assessment.zone_count:
    details = ', '.join(
      item.value for item in (assessment.regime, assessment.termination_reason) if item is not None
    )
    raise ValueError(f'{case.case_id} has no finite regions ({details})')
  ####
  state = derive_nozzle_exit_from_geometry(
    case.geometry,
    total_pressure_Pa=case.total_pressure_Pa,
    total_temperature_K=case.total_temperature_K,
    gas=case.gas,
  )
  ambient = derive_ambient_state(
    AmbientInput(pressure_Pa=case.ambient_pressure_Pa, temperature_K=case.ambient_temperature_K),
    case.gas,
  )
  with region_snapshot(case, state, ambient, time_s=time_s) as snapshot:
    result = snapshot.evaluate(SPATIAL_AXISYMMETRIC_ZONE_FIELD_V1, AxisymmetricZoneFieldRequest())
  ####
  if len(result.zones) != assessment.zone_count:
    raise ValueError(f'{case.case_id} provider region count differs from nozzle assessment')
  ####
  return assessment, state, result
####


def _reject_collisions(output_dir: Path, *paths: Path) -> None:
  """Reject any prior member of the export, including a stale preview."""
  for path in paths:
    target = output_dir / path.name
    if target.exists() or target.is_symlink():
      raise FileExistsError(f'{target} already exists, choose another --output-dir')
    ####
  ####
####


def export_regions(
  case: NozzleValidityCase,
  output_dir: Path,
  *,
  time_s: float,
  preview: bool,
) -> tuple[tuple[Path, ...], int]:
  """Publish retained x-r polygons with the original provider result and case record."""

  assessment, _, result = _region_source(case, time_s=time_s)
  # The typed result has no case ID or termination fields. Keep it intact and
  # bind its case record to both the original result and the gallery's CSV.
  data = _field_data(result)
  digest = canonical_digest(data.model_dump())
  overlaps = overlap_pairs(result.zones)
  record = {
    'case': case.model_dump(mode='json'),
    'assessment': assessment.model_dump(mode='json'),
    'result_id': result.metadata.result_id,
    'snapshot_id': result.metadata.snapshot.snapshot_id,
    'result_digest_sha256': canonical_digest(result),
    'zone_field_digest_sha256': digest,
    'overlapping_zone_pairs': overlaps,
  }
  with stage_exports(output_dir) as staging:
    report = staging / 'visual_regions_case.json'
    report.write_text(json.dumps(record, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    outputs = (
      write_visual_result_json(result, staging / 'visual_regions.json'),
      _write_zone_values_csv(data, digest, staging).rename(staging / 'visual_regions.csv'),
      report,
    )
    html = staging / 'visual_regions.html'
    _reject_collisions(output_dir, *outputs, html)
    if preview:
      outputs += (write_interactive_product_gallery(result, html),)
    ####
  ####
  return tuple(output_dir / path.name for path in outputs), len(overlaps)
####


def _write_partition_csv(
  path: Path,
  lineage: Mapping[str, str | float],
  zones: tuple[AxisymmetricZoneData, ...],
) -> None:
  """Keep the original floating-point coordinates and state at each partition zone."""
  columns = (
    *lineage, 'zone_priority', 'zone_id', 'cell_index', 'phase', 'region_type', 'region_label',
    'geometry_status', 'polygon_xr_m_json', 'static_pressure_Pa', 'static_temperature_K',
    'density_kgpm3', 'mach', 'shock_angle_rad', 'turn_angle_rad',
  )
  with path.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n')
    writer.writeheader()
    for priority, zone in enumerate(zones, start=1):
      row = zone.model_dump(mode='json')
      row['polygon_xr_m_json'] = json.dumps(row.pop('polygon_xr_m'), separators=(',', ':'), allow_nan=False)
      writer.writerow({**lineage, 'zone_priority': priority, **row})
    ####
  ####
####


def _sample_record(zone: ApiModel | None, **coordinates: float) -> dict[str, object]:
  """Represent point queries consistently for straight and washed plumes."""
  return {
    **coordinates,
    'status': 'outside' if zone is None else 'inside',
    'zone': None if zone is None else zone.model_dump(mode='json'),
  }
####


def export_partition(
  case: NozzleValidityCase,
  output_dir: Path,
  *,
  time_s: float,
  preview: bool,
  sample_xr: tuple[float, float] | None = None,
  sample_xyz: tuple[float, float, float] | None = None,
) -> tuple[Path, ...]:
  """Publish a partition and its source lineage without replacing raw regions."""
  from exhaust_plume.products.region_partition import build_region_partition, write_partition_viewer

  if sample_xr is not None and sample_xyz is not None:
    raise ValueError('Provide only one point to sample')
  ####
  assessment, state, result = _region_source(case, time_s=time_s)
  partition = build_region_partition(case, state, result)
  metadata = result.metadata
  lineage = {
    'case_id': case.case_id,
    'model_id': partition.model_id,
    'boundary_rule': partition.boundary_rule,
    'source_result_id': metadata.result_id,
    'source_snapshot_id': metadata.snapshot.snapshot_id,
    'time_s': metadata.snapshot.time_s,
    'provider_id': metadata.provenance.provider_id,
    'model_lineage_id': metadata.provenance.model_lineage_id,
    'output_frame_id': metadata.output_frame_id,
    'axis_definition': result.axis_definition,
    'source_result_digest_sha256': canonical_digest(result),
    'partition_digest_sha256': canonical_digest(partition),
  }
  record = {
    **lineage,
    'case': case.model_dump(mode='json'),
    'assessment': assessment.model_dump(mode='json'),
  }
  if sample_xyz is not None:
    x, y, z = sample_xyz
    record['sample'] = _sample_record(partition.sample_xyz(x, y, z), x_m=x, y_m=y, z_m=z, r_m=hypot(y, z))
  elif sample_xr is not None:
    x, r = sample_xr
    record['sample'] = _sample_record(partition.sample(x, r), x_m=x, r_m=r)
  ####

  with stage_exports(output_dir) as staging:
    data = staging / 'visual_partition.json'
    table = staging / 'visual_partition.csv'
    report = staging / 'visual_partition_case.json'
    html = staging / 'visual_partition.html'
    outputs = (data, table, report)
    _reject_collisions(output_dir, *outputs, html)
    data.write_text(partition.model_dump_json(indent=2) + '\n', encoding='utf-8')
    _write_partition_csv(table, lineage, partition.zones)
    report.write_text(json.dumps(record, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    if preview:
      outputs += (write_partition_viewer(html, case, assessment, result, partition),)
    ####
  ####
  return tuple(output_dir / path.name for path in outputs)
####
