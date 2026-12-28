"""Compare the native geometry and inventories at one operating point with and without wind."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from exhaust_plume.models.plume.full_plume import PlumeFlow
from exhaust_plume.products.plume_concentration import ConcentrationRegion
from exhaust_plume.products.plume_thresholds import _strips


PAIR_FILES = ('visual_pair.json', 'visual_pair.csv', 'visual_pair.html')


def _plane(flow: PlumeFlow, regions: tuple[ConcentrationRegion, ...], annuli: list) -> dict:
  """Project into the bending plane, retaining both one-sided radii at every jump."""
  s, case = flow.sections, flow.case
  direction = np.array(case.wind_mps[1:])/case.crosswind_speed if case.crosswind_speed else np.array([1., 0.])
  strips = []
  for strip in _strips(annuli):
    first = annuli[strip[0]]
    # Each point carries its index in half stations and its two radii.
    strips.append([[first[0], first[4], first[6]], *[[annuli[k][0]+1, annuli[k][5], annuli[k][7]] for k in strip]])
  ####
  return {
    'selection': strips,
    'x': s.center_m[:, 0].tolist(), 'down': (s.center_m[:, 1:] @ direction).tolist(),
    'tx': s.tangent[:, 0].tolist(), 'td': (s.tangent[:, 1:] @ direction).tolist(),
    'outer': s.radius_m.tolist(), 'core': s.core_radius_m.tolist(),
    'cuts': [{'minimum': r.mass_fraction, 'radius': r.radius_m.tolist(), 'upstream': r.upstream_mid_radius_m.tolist(),
              'downstream': r.downstream_mid_radius_m.tolist()} for r in regions],
  }
####


def pair_member(
  label: str, flow: PlumeFlow, regions: tuple[ConcentrationRegion, ...], record: dict,
  files: list[Path], rows: list[dict], annuli: list, *, preview: bool,
) -> dict:
  """Keep the original case and digest for matching to each full export."""
  keys = (
    'case_id', 'source_digest_sha256', 'model_id', 'production_claim_allowed', 'config', 'exit', 'exit_diameter_m',
    'area_ratio', 'family', 'lip_angle_deg', 'route', 'train_status', 'stop', 'plume_end_m', 'wind_coupled',
    'wave_count', 'cells', 'shock_end_m', 'decay_range', 'retained', 'limits_apply_to', 'extent_driver',
    'concentration_regions', 'audit', 'uniform_atmosphere_caution', 'ranges', 'claim_limits', 'mesh_minimum_exhaust',
  )
  summary = {key: record[key] for key in keys}
  for key in ('sample', 'gas_selection', 'counterflow', 'oblique_turn', 'wind_frame'):
    if key in record:
      summary[key] = record[key]
    ####
  ####
  summary['pressure_stops'] = [dict(rings=g['rings'], step_divisor=g.get('step_divisor', 1),
                                    stop='forward limit' if g.get('beyond_forward_limit') else g['stop'], cells=g['cells'])
                               for g in record['radial_checks'] if g['coupled_candidate_m'] is None]
  summary.update(member=label, files=[p.name for p in files], pressure_trials=len(record['radial_checks']))
  # The gas breakdowns and conservation ledgers are in each member's JSON.
  summary['regions'] = [{k: v for k, v in part.items() if k != 'gas'} for part in record['inventory']]
  case = flow.case
  wind = dict(zip(('wind_x_mps', 'wind_y_mps', 'wind_z_mps'), case.wind_mps, strict=True))
  source = dict(member=label, **wind, ambient_Pa=case.ambient_pressure_Pa, ambient_K=case.ambient_temperature_K,
                exit_diameter_m=record['exit_diameter_m'], area_ratio=record['area_ratio'], train_status=record['train_status'],
                wind_coupled=record['wind_coupled'], plume_end_m=record['plume_end_m'], shock_end_m=record['shock_end_m'],
                retained_cells=record['wave_count'], production_claim_allowed=False)
  dimensions = []
  for row in rows:
    span: dict = {f'span_{a}_m': row[f'max_{a}_m']-row[f'min_{a}_m'] for a in 'xyz'}
    if row['part'] == 'selection':
      pick = record['gas_selection']
      span.update(where_json=json.dumps(pick['conditions'], separators=(',', ':')), components=pick['component_count'],
                  occupied_path_m=pick['summary']['occupied_path_m'])
    ####
    dimensions.append({**source, **row, **span})
  ####
  return dict(summary=summary, rows=dimensions, plot=_plane(flow, regions, annuli) if preview else None)
####


def write_pair(staging: Path, members: list[dict], *, preview: bool) -> list[Path]:
  """Write both native inventories. A single retained disk has no occupied volume."""
  data, table, html = [staging/f for f in PAIR_FILES]
  report = dict(model_id='full-plume-pair-v1', members=[m['summary'] for m in members])
  data.write_text(json.dumps(report, indent=2, allow_nan=False)+'\n', encoding='utf-8')
  rows = [row for m in members for row in m['rows']]
  columns = list(dict.fromkeys(k for row in rows for k in row)) or ['member', 'case_id', 'part', 'volume_m3']
  with table.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
  ####
  paths = [data, table]
  if preview:
    template = Path(__file__).with_name('plume_pair.html').read_text(encoding='utf-8')
    marker = '/* PLUME_PAIR */'
    if template.count(marker) != 1:
      raise ValueError('Expected one pair marker')
    ####
    tables = dict(json=data.read_text(encoding='utf-8'), csv=table.read_text(encoding='utf-8'))
    payload = dict(report, plots=[m['plot'] for m in members], tables=tables)
    encoded = json.dumps(payload, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
    html.write_text(template.replace(marker, encoded), encoding='utf-8')
    paths.append(html)
  ####
  return paths
####
