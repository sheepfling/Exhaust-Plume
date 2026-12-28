"""Check the straight wind calculator at three velocities outside the stored grid.

Run the Python pressure, mixing and radial calculations for either the standard
or the experimental pressure inlets. Compare with the standalone reader in Node. Only the summary is kept.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess

import numpy as np

from exhaust_plume.products.plume_concentration import concentration_regions
from scripts import coverage_counterflow as wind

OUTPUT = wind.COVERAGE/'axial_profiles_v1.json'
INLETS = wind.COVERAGE/'signed_inlet_profiles_v1.json'
CHECK = Path(__file__).with_name('check_axial_balance.cjs')
SPEEDS = (37.5, -37.5, -.75)


def _profile(flow, speed, cut=None):
  s, p = flow.sections, flow.profile
  regions = concentration_regions(flow)
  radii = [s.radius_m, *(r.radius_m for r in regions)]
  ends = [float(s.arc_m[c.end_station]) for c in flow.core.cells[:flow.completed_cells]]
  points: list = []
  row = dict(speed=speed, stop=flow.stop, cut=cut, retained=float(s.arc_m[-1]),
             ends=ends, shock=flow.shock_end_m, paths=[float(r.last_arc_m) for r in regions], points=points)
  last = len(flow.core.x_m)-1
  if p is None or last+3 >= len(s.arc_m):
    raise ValueError('Expected a resolved tail at this validation speed')
  ####
  row['transfer'] = float(s.arc_m[last])
  # Choose original solver stations, independently of the reader's drawing.
  # Compare local state at equal exhaust fraction. Python values are ring
  # means, so their location is not the outer boundary of the ring.
  values = (p.exhaust_fraction, p.velocity_mps, p.temperature_K, p.density_kgpm3, p.mach)
  for i in np.linspace(last+3, len(s.arc_m)-1, 7, dtype=int):
    wet = np.flatnonzero(np.diff(p.outer_radius_m[i], prepend=0.) > 0.)
    if s.core_radius_m[i] or not (s.layer_mass_flow_kgps[i] > 0. and len(wet) >= 5):
      raise ValueError('Expected five distinct mixing rings beyond the core')
    ####
    indices = wet[np.linspace(0, len(wet)-1, 5, dtype=int)]
    probes = [[float(a[i, k]) for a in values] for k in indices]
    points.append([float(s.arc_m[i]), float(s.entrained_kgps[i]), [float(2*r[i]) for r in radii], probes])
  ####
  return row
####


def run(group):
  key, points, _ = group
  still = wind._launch(points[0])
  return _sample(key, still)
####


def run_inlet(group):
  from scripts import coverage_signed_inlets as signed

  key, _, record = group
  point = record['fields'][0]
  config = signed._case(point)
  core = signed._launch(config, point)
  if core.route != 'train' or len(core.cells) != point['complete_cells'] or core.stop != point['train_status']:
    raise ValueError('Different pressure solution at '+key)
  ####
  return _sample(key, wind._couple(config, core))
####


def _sample(key, still):
  samples = []
  for axial in SPEEDS:
    if axial > 0.:
      field = wind._couple(wind._conditions(still.case, axial), still.core)
      samples.append(_profile(field, axial))
    else:
      prefix = wind.oppose.with_counterflow(still, -axial)
      samples.append(_profile(prefix.flow, axial, prefix.balance.forward_limit_m))
    ####
  ####
  return dict(setting=key, kind=still.core.route, data=samples, digest=wind.canonical_digest(still.case))
####


def compare(readings, *, inlets=False):
  node = shutil.which('node')
  if not node:
    raise RuntimeError('Node.js is required to run the offline size calculation')
  ####
  payload = json.dumps(list(readings), allow_nan=False, separators=(',', ':'))
  command = [node, str(CHECK), '--profiles']
  if inlets:
    command.append('--inlets')
  ####
  result = subprocess.run(command, input=payload, text=True, check=True, stdout=subprocess.PIPE)
  return json.loads(result.stdout)
####


def build(*, inlets=False):
  from scripts import coverage_signed_inlets as signed

  jobs = list(signed.groups()) if inlets else [group for group in wind.air.groups() if group[1]]
  solve = run_inlet if inlets else run
  workers = int(os.environ.get('PLUME_STUDY_WORKERS', '1'))
  if workers <= 1:
    return compare(map(solve, jobs), inlets=inlets)
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return compare(pool.map(solve, jobs), inlets=inlets)
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  parser.add_argument('--inlets', action='store_true')
  args = parser.parse_args()
  output = INLETS if args.inlets else OUTPUT
  if not shutil.which('node'):
    parser.error('Install Node.js before running the profile check')
  ####
  payload = json.dumps(build(inlets=args.inlets), allow_nan=False, indent=2)+'\n'
  if args.check:
    if not output.is_file() or output.read_text(encoding='utf-8') != payload:
      parser.error('Missing or stale solver comparison')
    ####
  else:
    output.write_text(payload, encoding='utf-8')
  ####
####


if __name__ == '__main__':
  main()
####
