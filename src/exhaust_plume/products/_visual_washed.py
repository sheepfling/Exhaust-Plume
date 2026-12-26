"""Staged exports and the shared offline viewer for steady washed plumes."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
import csv
import json
from pathlib import Path

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.products._export_staging import stage_exports
from exhaust_plume.products._visual_regions import _reject_collisions, _sample_record
from exhaust_plume.products.washed_regions import WashedCase, WashedPartition


def render_washed_html(partitions: Sequence[WashedPartition]) -> str:
  """Embed the exact partitions in the offline viewer without closing its script tag."""
  marker = '/* WASHED_CASES */'
  template = Path(__file__).with_name('coverage_washed.html').read_text(encoding='utf-8')
  if template.count(marker) != 1:
    raise ValueError('Expected one washed plume data marker in the viewer template')
  ####
  data = [partition.model_dump(mode='json') for partition in partitions]
  payload = json.dumps(data, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
  return template.replace(marker, payload)
####


def _lineage(partition: WashedPartition) -> dict[str, str]:
  return {
    'case_id': partition.case_id,
    'model_id': partition.model_id,
    'output_frame_id': partition.output_frame_id,
    'applicability': partition.applicability,
    'boundary_rule': partition.boundary_rule,
    'termination': partition.termination,
    'source_definition_digest_sha256': partition.source_definition_digest_sha256,
    'partition_digest_sha256': canonical_digest(partition),
  }
####


def washed_rows(partition: WashedPartition) -> Iterator[dict[str, str | float]]:
  """Yield a row for each station with Cartesian position and velocity components."""
  lineage = _lineage(partition)
  for zone in partition.zones:
    state = zone.model_dump(mode='json')
    x, y, z = state.pop('position_m')
    vx, vy, vz = state.pop('velocity_mps')
    ax, ay, az = state.pop('ambient_velocity_mps')
    yield {
      **lineage, **state,
      'x_m': x, 'y_m': y, 'z_m': z,
      'vx_mps': vx, 'vy_mps': vy, 'vz_mps': vz,
      'ambient_vx_mps': ax, 'ambient_vy_mps': ay, 'ambient_vz_mps': az,
    }
  ####
####


def export_washed(
  config: Path,
  output_dir: Path,
  *,
  preview: bool,
  sample_xyz: tuple[float, float, float] | None = None,
) -> tuple[Path, ...]:
  """Export one steady case, its station states and an optional point query."""
  case = WashedCase.model_validate_json(config.read_bytes())
  partition = case.solve()
  record = {**_lineage(partition), 'case': case.model_dump(mode='json')}
  if sample_xyz is not None:
    x, y, z = sample_xyz
    record['sample'] = _sample_record(partition.sample_xyz(x, y, z), x_m=x, y_m=y, z_m=z)
  ####
  with stage_exports(output_dir) as staging:
    data = staging / 'visual_washed.json'
    table = staging / 'visual_washed.csv'
    report = staging / 'visual_washed_case.json'
    html = staging / 'visual_washed.html'
    outputs = (data, table, report)
    _reject_collisions(output_dir, *outputs, html)
    data.write_text(partition.model_dump_json(indent=2) + '\n', encoding='utf-8')
    rows = washed_rows(partition)
    first = next(rows)
    with table.open('w', encoding='utf-8', newline='') as stream:
      writer = csv.DictWriter(stream, fieldnames=tuple(first), lineterminator='\n')
      writer.writeheader()
      writer.writerow(first)
      writer.writerows(rows)
    ####
    report.write_text(json.dumps(record, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    if preview:
      html.write_text(render_washed_html((partition,)), encoding='utf-8')
      outputs += (html,)
    ####
  ####
  return tuple(output_dir / path.name for path in outputs)
####
