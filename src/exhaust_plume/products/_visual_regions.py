"""Source-bound region exports for the simple straight nozzle study."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import json
from pathlib import Path

from exhaust_plume.contracts import (
  ApplicabilityStatus,
  AxisymmetricZoneFieldRequest,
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
from exhaust_plume.validation.envelope import NozzleValidityCase, evaluate_nozzle_case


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


def export_regions(
  case: NozzleValidityCase,
  output_dir: Path,
  *,
  time_s: float,
  preview: bool,
) -> tuple[tuple[Path, ...], int]:
  """Publish retained x-r polygons with the original provider result and case record."""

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
    # Refuse stale HTML even on a data-only run.
    for path in (*outputs, html):
      target = output_dir / path.name
      if target.exists() or target.is_symlink():
        raise FileExistsError(f'{target} already exists, choose another --output-dir')
      ####
    ####
    if preview:
      outputs += (write_interactive_product_gallery(result, html),)
    ####
  ####
  return tuple(output_dir / path.name for path in outputs), len(overlaps)
####
