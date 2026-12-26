"""Account for every distinct condition in the wind and choked-nozzle surveys.

The wind survey repeats four anchor speeds per nozzle. The choked-nozzle
survey repeats the same operating point at three launch assumptions. Use
only new wind speeds and the unmodified choked controls for the size guide.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
import json
import os

from exhaust_plume.models.plume.full_source import FullPlumeCase
from exhaust_plume.products._visual_full import inventory_rows, render_full_html
from scripts import coverage_resolution as resolution
from scripts.coverage_full import _compute_batch
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_sizes import SOURCE, sizes
from scripts.coverage_sonic import sources
from scripts.coverage_turns import sweep, weak_sources

CHECKS = COVERAGE/'additional_size_checks_v1.csv'


def _controls(primary):
  batch = []
  for name, height, original, members in sources(primary):
    if not original:
      base = members[0].model_copy(update={'case_id': name})
      batch.append(('reservoir', height, base))
    ####
  ####
  rows, records, plots, _ = _compute_batch(batch)
  for row, record in zip(rows, records, strict=True):
    if row['route'] != 'bulk' or row['train_status'] != 'sonic-exit':
      raise ValueError('Expected an unmodified Mach 1 discharge at '+row['case_id'])
    ####
    row['suite'] = 'choked'
    record['choked_control'] = True
  ####
  return rows, records, plots
####


def _winds(base):
  # Use the three station checks of the wind survey, including its rejection
  # of folds and unresolved sweeps. Only the wind viewer needs the previews.
  result = []
  for row, record in sweep(base, []):
    if record.get('inventory'):
      row.update(train_status=record['train_status'], complete_cells=record['wave_count'],
                 shock_end_m=record['shock_end_m'], maximum_core_knudsen=record['maximum_core_knudsen'],
                 uniform_atmosphere_caution=record['uniform_atmosphere_caution'],
                 low_temperature_caution=record['ranges']['temperature_K'][0] < 100.)
    ####
    result.append((row, record))
  ####
  return result
####


def _trials(group):
  members = []
  for entry in group:
    case = FullPlumeCase.model_validate_json(json.dumps(entry['config']), strict=True)
    members.append((case, entry['source_digest_sha256'], entry['route']))
  ####
  return resolution._batch([members])
####


def additional(primary, *, refresh=False):
  """Keep independent primary controls, region inventories and eight-grid checks."""
  old = {r['case_id']: r for r in primary}
  rows, records, plots = _controls(primary)
  n = len(records)
  workers = max(1, min(4, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  groups = [list(items) for _, items in groupby(records, key=lambda r: r['source_id'])]
  with ProcessPoolExecutor(max_workers=workers) as pool:
    for sweep_rows in pool.map(_winds, weak_sources()):
      group = []
      for row, record in sweep_rows:
        key = row['case_id']
        if row['in_main_study']:
          origin = old[key]
          for k in ('source_digest_sha256', 'route', 'plume_end_m', 'max_diameter_m'):
            # Also accept the same CSV serialization for an independent replay.
            if str(row.get(k, '')) != str(origin.get(k, '')):
              raise ValueError('Mismatched wind control '+key)
            ####
          ####
          continue
        ####
        row['group'] = old[row['source_id']+'-wind']['group']
        rows.append(row)
        records.append(record)
        group.append(record)
      ####
      groups.append(group)
    ####
    if refresh:
      checks = resolution._validate([r for part in pool.map(_trials, groups) for r in part], records)
    else:
      checks = CHECKS.read_text(encoding='utf-8')
    ####
  ####
  if old.keys() & {r['case_id'] for r in records}:
    raise ValueError('A repeated operating point entered the supplementary size study')
  ####
  resolution.attach_checks(records, checks)
  guide = sizes(rows, records)
  columns = (*SOURCE, 'plume_end_m', 'max_diameter_m', 'relative_error_bound', 'turn_result')
  files = {
    COVERAGE/'sonic_bulk.html': render_full_html(records[:n], plots),
    COVERAGE/'additional_plumes_v1.csv': csv_text([{k: r.get(k) for k in columns} for r in rows]),
    COVERAGE/'additional_regions_v1.csv': csv_text([part for record in records for part in inventory_rows(record)]),
  }
  if refresh:
    files[CHECKS] = checks
  ####
  return guide, files
####
