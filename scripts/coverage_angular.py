"""Reconstruct nonuniform expansion windows and compare three radial grids."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import os

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.products._visual_full import full_preview, full_record, render_full_html
from exhaust_plume.products.full_regions import exhaust_radii, sample_sr, sample_xyz, solve_full_plume
from exhaust_plume.products.plume_concentration import concentration_regions
from scripts.coverage_expansion import RATIOS, REFINEMENTS, windows
from scripts.coverage_full import _round, _source_columns
from scripts.coverage_matrix import COVERAGE, csv_text


def _solve(base, rings, stations):
  case = base.with_angular_expansion(stations=stations)
  if rings != case.march.rings:
    case = case.model_copy(update={'march': case.march.model_copy(update={'rings': rings}), 'verification_rings': ()})
  ####
  flow = solve_full_plume(case)
  s, edge = flow.core.sections, flow.core.angular_edge
  if s is None or edge is None or flow.core.route != 'free' or flow.end_m is not None or flow.shock_end_m is not None:
    raise ValueError('Incomplete angular window for '+case.case_id)
  ####
  if (flow.audit.maximum_error > 1.e-7 or flow.sections.layer_mass_flow_kgps.any()
      or not np.all(np.diff(s.outer_radius_m, axis=1) > 0) or not np.all(np.diff(s.x_m) > 0)):
    raise ValueError('Invalid angular geometry or conservation')
  ####
  # Integrate the actual downstream fields, including partial annuli.
  # A uniform launch mesh would give the wrong transport widths here.
  radii = exhaust_radii(flow)
  for j, share in enumerate((.9, .99)):
    areas = np.pi*np.diff(np.minimum(radii[:, j:j+1], s.outer_radius_m)**2, axis=1, prepend=0.)
    actual = (areas*s.density_kgpm3*s.axial_velocity_mps).sum(axis=1)/flow.core.source.mass_flow_kgps
    if not np.allclose(actual, share, rtol=1.e-8, atol=0.):
      raise ValueError('Transport diameter misses its exhaust share')
    ####
  ####
  regions = concentration_regions(flow)
  record = full_record(flow, regions=regions)
  tip = record['angular']
  if flow.stop == 'density-window':
    hit = tip['axis_density_ratio']/case.extent.free_density_ratio
  elif flow.stop == 'ambient-pressure':
    hit = min(tip['edge_pressure_Pa'], float(s.static_pressure_Pa[-1].min()))/case.ambient_pressure_Pa
  elif flow.stop == 'jet-knudsen-limit':
    hit = record['maximum_core_knudsen']/case.knudsen_limit
  else:
    raise ValueError('Unexpected expansion stop')
  ####
  if (abs(hit-1) > 1.e-7 or record['maximum_core_knudsen'] > case.knudsen_limit
      or tip['axis_density_ratio'] < case.extent.free_density_ratio*(1-1.e-7)
      or np.min(edge.pressure_Pa) < case.ambient_pressure_Pa*(1-1.e-7)):
    raise ValueError('Invalid angular stop for '+case.case_id)
  ####
  for ring in (0, rings//2, rings-1):
    x, r = float(s.x_m[-1]), float(s.outer_radius_m[-1, ring])
    state = sample_sr(flow, x, r)
    if state is None or state.ring != ring or state != sample_xyz(flow, x, r, 0.):
      raise ValueError('Inconsistent ring ownership for '+case.case_id)
    ####
  ####
  return flow, record, regions
####


def _case(task):
  name, height, source, ratio = task
  base = source.with_density_window(ratio)
  flow, record, regions = _solve(base, 64, 97)
  case, tip, shape = flow.case, record['angular'], record['retained']
  reached = flow.stop == 'density-window'
  data = dict(actual_density_ratio=tip['axis_density_ratio'])
  err = flow.audit.maximum_error
  length, width = shape['path_length_m'], shape['maximum_diameter_m']
  dl, dw = [], []
  for rings, stations in REFINEMENTS:
    finer, other, _ = _solve(base, rings, stations)
    err = max(err, finer.audit.maximum_error)
    if finer.stop != flow.stop:
      raise ValueError('Verify grid-dependent guard for '+case.case_id)
    ####
    l2, w2 = other['retained']['path_length_m'], other['retained']['maximum_diameter_m']
    data[f'length_{rings}_m'] = l2
    data[f'diameter_{rings}_m'] = w2
    data[f'half_density_width_{rings}_m'] = other['angular']['half_density_width_m']
    data[f'stop_{rings}'] = finer.stop
    dl.append(abs(length/l2-1))
    dw.append(abs(width/w2-1))
  ####
  data.update(relative_length_change=max(dl), relative_diameter_change=max(dw))
  record['expansion'] = data
  row = _source_columns(case, record, flow.core.source, 'angular', height, name, '')
  del row['group']
  row.update(
    uniform_case_id=base.case_id, uniform_input_sha256=canonical_digest(base),
    requested_density_ratio=ratio, reached_density=reached, distance_to_density_m=length if reached else None,
    retained_length_m=length, max_diameter_m=width, volume_m3=shape['volume_m3'],
    final_90_diameter_m=record['exhaust_diameters']['90pct']['tip_m'],
    final_99_diameter_m=record['exhaust_diameters']['99pct']['tip_m'],
    low_temperature_caution=record['ranges']['temperature_K'][0] < 100.,
    maximum_core_knudsen=record['maximum_core_knudsen'], relative_error_bound=max(err, 1.e-11),
    plume_end_m=None, shock_end_m=None, **tip, **data,
  )
  plot = full_preview(flow, regions=regions)
  for k in ('mass', 'energy', 'momentum', 'exhaust'):
    record['audit'][k] = max(record['audit'][k], 1.e-11)
  ####
  del record['claim_limits']
  config = record.pop('config')
  return _round(row), dict(_round(record), config=config, source_id=name, suite='angular', height_km=height), plot
####


def build():
  rows, records, plots, samples = [], [], [], {}
  jobs = [(name, height, source, r) for name, height, source in windows() for r in RATIOS]
  count = max(1, int(os.environ.get('PLUME_STUDY_WORKERS', '2')))
  with ProcessPoolExecutor(max_workers=count) as pool:
    for row, record, plot in pool.map(_case, jobs, chunksize=6):
      key = (plot['geometry'], plot['radial'], str(plot['pressure']), str(plot['temperature']), plot['concentration'])
      if key not in samples:
        samples[key] = len(plots)
        plots.append(plot)
      ####
      rows.append(row)
      records.append(dict(record, plot=samples[key]))
    ####
  ####
  if not records or len(set(r['case_id'] for r in rows)) != len(records):
    raise ValueError('Empty or duplicate angular study')
  ####
  return {COVERAGE/'angular_v1.csv': csv_text(rows), COVERAGE/'angular.html': render_full_html(records, plots)}
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Rebuild from the source without writing files')
  args = parser.parse_args()
  for path, data in build().items():
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != data:
        raise SystemExit(f'{path.name} is stale. Run python3 -m scripts.coverage_angular')
      ####
    else:
      path.write_text(data, encoding='utf-8', newline='\n')
    ####
  ####
  print('Angular windows, radial properties and three independent resolutions are synchronized.')
####


if __name__ == '__main__':
  main()
####
