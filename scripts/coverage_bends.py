"""Size conditional sweeps for every withheld weak discharge.

The original wind study remains authoritative for the unconstrained sweep.
Use its exact inputs and keep all three assumed bend radii separate.
"""

from __future__ import annotations

import argparse
from base64 import b64decode, b64encode
from concurrent.futures import ProcessPoolExecutor
import csv
import os

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.products._visual_full import full_preview, full_record, render_full_html
from exhaust_plume.products.full_regions import dimensions, sample_xyz, section_frame, solve_full_plume
from exhaust_plume.products.plume_concentration import concentration_regions
from scripts.coverage_full import _region_columns, _round, _source_columns
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_turns import RESOLUTIONS, weak_sources, wind_case

RADII = (1.05, 1.25, 2.)
PRIMARY = 2.


def withheld():
  """Join the source ledger to full-precision inputs. Never use rounded SI values."""
  bases = {base.case_id: base for base in weak_sources()}
  seen = set()
  with (COVERAGE/'wind_limits_v1.csv').open(encoding='utf-8') as stream:
    for row in csv.DictReader(stream):
      if row['turn_result'] == 'unique':
        continue
      ####
      name = row['source_id']
      case = wind_case(bases[name], int(float(row['crosswind_mps'])))
      if (row['route'] != 'rejected' or row['case_id'] != case.case_id or case.case_id in seen
          or canonical_digest(case) != row['source_digest_sha256']):
        raise ValueError('Mismatched wind case. Rebuild the wind study first.')
      ####
      seen.add(case.case_id)
      yield name, case, row['turn_result'], int(row['highest_verified_wind_mps'])
    ####
  ####
####


def _solve(case):
  flow = solve_full_plume(case)
  s, control = flow.sections, flow.bend
  if (control is None or flow.profile is None or flow.core.route != 'subsonic' or flow.shock_end_m != 0.
      or not flow.end_m or flow.audit.maximum_error > 1.e-7
      or flow.audit.maximum_turn_radius_ratio*control.minimum_bend_radii > 1.+1.e-8):
    raise ValueError('Invalid conditional sweep for '+case.case_id)
  ####
  # Challenge both sides of the turn near maximum rotation per metre.
  k = int(np.argmax(np.linalg.norm(np.diff(s.tangent, axis=0), axis=1)/np.diff(s.arc_m)))+1
  normal, _ = section_frame(s, case.wind_mps)
  # Aligned cuts can leave trailing, zero-area rings. The first ring
  # ending at the rim owns the wall, on the inside and outside of a turn.
  edges = flow.profile.outer_radius_m[k]
  rim = int(np.searchsorted(edges, s.radius_m[k]))
  for side in (-1, 1):
    offset = side*s.radius_m[k]*normal[k]
    state = sample_xyz(flow, *(s.center_m[k]+offset))
    if (state is None or state.station != k or state.ring != rim or state.inner_radius_m >= state.outer_radius_m
        or sample_xyz(flow, *(s.center_m[k]+1.000001*offset)) is not None):
      raise ValueError('Ambiguous inside or outside bend wall for '+case.case_id)
    ####
  ####
  shape = dimensions(s)
  # The bounds calculation pads by at most 1e-8 times the maximum radius.
  upstream = -shape.bounds_min_m[0] if shape.bounds_min_m[0] < -1.e-8*shape.maximum_diameter_m else 0.
  return flow, dict(upstream_m=upstream, path_m=shape.path_length_m, axial_m=shape.axial_reach_m, drift_m=shape.crosswind_drift_m,
                    diameter_m=shape.maximum_diameter_m, volume_m3=shape.volume_m3,
                    maximum_turn_ratio=flow.audit.maximum_turn_radius_ratio, minimum_uptake_ratio=control.minimum_uptake_ratio)
####


def _case(job):
  name, base, status, last = job
  rows, records, plots = [], [], []
  for minimum in RADII:
    case = base.with_bend_limit(minimum)
    flow, values = _solve(case)
    regions = concentration_regions(flow)
    record = full_record(flow, regions=regions)
    row = _source_columns(case, record, flow.core.source, 'bends', None, name, '')
    del row['group']
    row.update(original_case_id=base.case_id, original_input_sha256=canonical_digest(base), original_result=status,
               conditional_geometry=True, default_view=minimum == PRIMARY, **record['bend_control'])
    row.update(_region_columns(record['concentration_regions']))
    for key, limits in record['ranges'].items():
      row[f'min_{key}'], row[f'max_{key}'] = limits
    ####
    comparisons = [values]
    error = flow.audit.maximum_error
    for count in RESOLUTIONS[1:]:
      finer, other = _solve(case.model_copy(update={'tail_stations': count}))
      error = max(error, finer.audit.maximum_error)
      comparisons.append(other)
    ####
    for count, result in zip(RESOLUTIONS, comparisons, strict=True):
      row.update({f'{key}_{count}': v for key, v in result.items()})
    ####
    row['relative_error_bound'] = max(error, 1.e-11)
    rows.append(_round(row))
    record['turn'] = dict(original_id=base.case_id, status=status, highest_verified_wind_mps=last,
                          stations=RESOLUTIONS, grids=comparisons, default_view=minimum == PRIMARY)
    plots.append(full_preview(flow, regions=regions))
    for key in ('mass', 'momentum', 'energy', 'exhaust'):
      record['audit'][key] = max(record['audit'][key], 1.e-11)
    ####
    del record['claim_limits']
    config = record.pop('config')
    records.append(dict(_round(record), config=config, source_id=name, suite='bends'))
  ####
  # Only distance and center coordinates change at equal dilution. Verify
  # the shared gas and shape data before storing just those three columns.
  plot = plots[RADII.index(PRIMARY)]

  def columns(data):
    return np.frombuffer(b64decode(data['geometry']), dtype='<f4').reshape(-1, 13)
  ####

  for record, variant in zip(records, plots, strict=True):
    if variant is plot:
      continue
    ####
    coords = columns(variant)
    if variant['concentration'] != plot['concentration'] or not np.array_equal(coords[:, 3:], columns(plot)[:, 3:]):
      raise ValueError('Different states at the same dilution for '+name)
    ####
    record['bend_path'] = b64encode(coords[:, :3].tobytes()).decode('ascii')
  ####
  return rows, records, plot
####


def build():
  rows, records, plots = [], [], []
  count = max(1, int(os.environ.get('PLUME_STUDY_WORKERS', '2')))
  with ProcessPoolExecutor(max_workers=count) as pool:
    for variants, group, plot in pool.map(_case, withheld(), chunksize=4):
      rows.extend(variants)
      records.extend(dict(record, plot=len(plots)) for record in group)
      plots.append(plot)
    ####
  ####
  if not records or len(set(r['case_id'] for r in rows)) != len(rows):
    raise ValueError('Empty or duplicate bend study')
  ####
  return {COVERAGE/'bend_limits_v1.csv': csv_text(rows), COVERAGE/'bend_limits.html': render_full_html(records, plots)}
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Check fresh solves without writing')
  args = parser.parse_args()
  for path, data in build().items():
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != data:
        raise SystemExit(f'{path.name} is stale. Run python3 -m scripts.coverage_bends')
      ####
    else:
      path.write_text(data, encoding='utf-8', newline='\n')
    ####
  ####
  print('Conditional bends, sensitivity data and offline viewer are synchronized.')
####


if __name__ == '__main__':
  main()
####
