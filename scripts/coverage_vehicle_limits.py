"""Separate sensitivity runs for the weak outlets withheld by the moving-nozzle study."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import io
import json
import os
from pathlib import Path
import re

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import SweepOverlapError, solve_full_plume
from exhaust_plume.models.plume.full_source import FullPlumeCase, WindFrame, discharge
from exhaust_plume.products._export_staging import stage_exports
from exhaust_plume.products._visual_full import export_full, full_record
from scripts import coverage_bends as bends, coverage_wind_angles as angles, coverage_wind_sizes as sizes
from scripts.coverage_matrix import COVERAGE, csv_text

wind = angles.wind
OUTPUT = COVERAGE/'vehicle_limits_v1.csv'
RESOLUTIONS = ((64, 641), (128, 1281), (256, 2561))
WINDS = (79, 80, 81)
DECISIONS = {0: 'outside-coflow-range', 90: 'section-overlap'}


def _jobs():
  """Only the guide refusals. Never upgrade them or substitute a neighboring operating point."""
  with (COVERAGE/'vehicle_standard_v1.csv').open(encoding='utf-8', newline='') as stream:
    held = [r for r in csv.DictReader(stream) if not r['retained_m']]
  ####
  controls = wind.air.read_study()
  seen = set()
  for row in held:
    key, angle = row['setting'], int(row['from_deg'])
    if ((key, angle) in seen or row['vehicle_mps'] != '30' or row['wind_mps'] != '80'
        or row['status'] != DECISIONS.get(angle) or row['inlet'] != 'standard'
        or row['pressure'] != 'subsonic' or row['production_claim_allowed'] != 'False'):
      raise ValueError('Unexpected unsupported direction at '+key)
    ####
    seen.add((key, angle))
    point = controls[key]['fields'][0]
    still = FullPlumeCase.model_validate_json(json.dumps(point['input']), strict=True)
    x, y, _ = WindFrame.from_heading(80., angle, 30.).relative_mps
    original = wind._conditions(still, x, angles._across(still, controls[key], y))
    if (original.wind_mps != (x, y, 0.) or canonical_digest(original) != row['input_sha256']
        or canonical_digest(still) != row['control_sha256'] or original.velocity_deficit
        or (original.profile.nodes, original.tail_stations) != RESOLUTIONS[1]):
      raise ValueError('Different held input at '+key)
    ####
    yield row, original
  ####
  if len(seen) != 16 or len({key for key, _ in seen}) != 8:
    raise ValueError('Check the moving-nozzle refusals')
  ####
####


def _check_refusal(control, angle):
  """Verify that refinement by itself cannot certify the parent geometry."""
  try:
    solve_full_plume(control)
  except SweepOverlapError:
    if angle == 90:
      return
    ####
    raise
  except ValueError as exc:
    if not angle and 'Coflow must be slower' in str(exc) and control.wind_mps[0] > discharge(control).impulse_mps:
      return
    ####
    raise
  ####
  raise ValueError('Revisit the original refusal at '+control.case_id)
####


def _deficit_case(control, speed):
  if control.wind_mps[0] != speed:
    control = control.with_conditions(coflow_mps=speed)
  ####
  return control.with_velocity_deficit()
####


def _solve(control, angle, assumption):
  if angle:
    case = control.with_bend_limit(assumption)
    flow, _ = bends._solve(case)
  else:
    case = _deficit_case(control, 30.+assumption)
    flow = solve_full_plume(case)
    s, src = flow.sections, flow.core.source
    u = case.wind_mps[0]
    # The signed excess momentum is negative and constant, even as the jet accelerates.
    mass = s.layer_mass_flow_kgps[1:]
    excess = mass*(s.layer_velocity_mps[1:]-u)
    if (not np.all(np.diff(s.layer_velocity_mps[1:]) > 0.) or not np.all(mass > 0.)
        or not np.allclose(excess, src.mass_flow_kgps*(src.impulse_mps-u), rtol=1.e-8, atol=0.)):
      raise ValueError('Velocity deficit balance failed at '+case.case_id)
    ####
  ####
  if (not flow.end_m or flow.core.route != 'subsonic' or flow.completed_cells or flow.shock_end_m != 0.
      or flow.audit.maximum_error > 1.e-7 or not flow.profile):
    raise ValueError('Incomplete conditional field at '+case.case_id)
  ####
  return flow
####


def _measure(job):
  base, original = job
  angle = int(base['from_deg'])
  records = []
  for rings, stations in RESOLUTIONS:
    control = original.with_mixing_resolution(rings, stations)
    _check_refusal(control, angle)
    for assumption in bends.RADII if angle else WINDS:
      flow = _solve(control, angle, assumption)
      c, src = flow.case, flow.core.source
      record = full_record(flow)
      parts = {p['at_least']: p for p in wind.inventory_rows(record) if p['part'] in ('retained', 'minimum')}
      if parts[None]['end_m'] != flow.end_m or not 0. < parts[.1]['end_m'] < flow.end_m:
        raise ValueError('Missing weak jet inventories at '+c.case_id)
      ####
      gas = wind.audit_gas(flow)
      error = max(v for k, v in gas.items() if k != 'occupied_states')
      if not 0. <= error <= 1.e-7:
        raise ValueError('Invalid wet rings at '+c.case_id)
      ####
      row = {k: base[k] for k in sizes.SOURCE}
      selected = (rings, stations) == RESOLUTIONS[1] and assumption == (bends.PRIMARY if angle else WINDS[1])
      row.update(held_input_sha256=base['input_sha256'], original_status=base['status'], exit_mps=src.speed_mps,
                 vehicle_mps=30, wind_mps=80 if angle else assumption, from_deg=angle,
                 axial_mps=c.wind_mps[0], crosswind_mps=c.wind_mps[1], velocity_deficit_mps=record.get('velocity_deficit_mps'),
                 assumption='minimum-bend' if angle else 'axial-shear', minimum_bend_radii=assumption if angle else None,
                 minimum_uptake_ratio=flow.bend.minimum_uptake_ratio if angle else None,
                 profile_rings=rings, requested_stations=stations, example=selected,
                 uniform_atmosphere_caution=record['uniform_atmosphere_caution'],
                 flux_error_bound=max(1.e-11, flow.audit.maximum_error), gas_error_bound=max(1.e-11, error),
                 maximum_turn_radius_ratio=flow.audit.maximum_turn_radius_ratio,
                 ten_length_m=parts[.1]['end_m'], final_length_m=flow.end_m)
      for label, part in (('ten', parts[.1]), ('retained', parts[None])):
        row.update({label+'_'+k: part[k] for k in sizes.GAS})
      ####
      row.update(input_sha256=canonical_digest(c), conditional_geometry=True, production_claim_allowed=False)
      records.append(wind._round(row))
    ####
  ####
  return records
####


def _index(content):
  """Link each nominal rerun to its own drawings, 3D model and conditional assumptions."""
  records = list(csv.DictReader(io.StringIO(content)))
  primary = [r for r in records if r['example'] == 'True']
  summary = []
  for r in primary:
    key = r['setting']
    if not re.fullmatch('[a-z0-9.-]+/[a-z0-9.-]+', key) or '..' in key:
      raise ValueError('Invalid setting for case links')
    ####
    across = r['from_deg'] == '90'
    direction = 'across' if across else 'ahead'
    base = key+'/'+direction+'/'
    runs = [float(other['ten_length_m']) for other in records if other['setting'] == key
            and other['from_deg'] == r['from_deg'] and other['profile_rings'] == r['profile_rings']]
    if len(runs) != 3:
      raise ValueError('Incomplete sensitivity range at '+key)
    ####
    _, atmosphere = key.split('/')
    air = '0 km' if atmosphere == 'alt-0' else '101,325 Pa'
    lip = float(r['lip_angle_deg'])
    title = dict(cone='Cone', round='Round', wide='Wide bell')[r['nozzle']]+(f' · {lip:.3g}°' if lip else '')
    size = float(r['ten_length_m'])
    width = float(r['ten_maximum_diameter_m'])
    temp = float(r['ten_volume_mean_temperature_K'])
    mach = float(r['ten_volume_mean_mach'])
    links = ' '.join(f'<a href="{base}{file}">{text}</a>' for file, text in (
      ('visual_full.html', 'Sections'), ('visual_full_parts.html', '3D'), ('visual_full_parts.glb', 'GLB'),
      ('visual_full_regions.csv', 'Regions'), ('input.json', 'Input')))
    summary.append(f'<tr><th scope="row">{title}<small>{air} · {float(r["ambient_K"]):g} K</small></th>'
                   f'<td>{direction.capitalize()}</td><td>{size:,.2f}</td><td>{min(runs):,.2f} – {max(runs):,.2f}</td>'
                   f'<td>{width:.3f}</td><td>{temp:.1f}</td><td>{mach:.3f}</td><td>{links}</td></tr>')
  ####
  return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Weak outlets in strong wind</title>
<style>
body{font:16px/1.5 system-ui,sans-serif;background:#f1f5f6;color:#142f42;margin:0}
main{max-width:1220px;width:94%;margin:auto;padding:2em 0}
h1{font-size:clamp(26px,4vw,40px);line-height:1.12;margin:12px 0}h2{font-size:22px;margin-bottom:8px}
p{max-width:84ch;margin:6px 0 15px}.k{font-size:13px;letter-spacing:.09em;text-transform:uppercase;color:#07695e}
aside{padding:15px;background:#ffedd7;color:#763813;border-left:4px solid #a5430b;max-width:94ch}
div{overflow:auto;background:white;border-radius:9px}table{border-collapse:collapse;width:100%;white-space:nowrap}
td,th{font-size:14px;padding:10px;text-align:right;border-bottom:1px solid #d9e5e8;font-variant-numeric:tabular-nums}
th:first-child,td:nth-child(2){text-align:left}thead{background:#142f42;color:white}
small{display:block;font-weight:400;color:#476276}tr:hover td,tr:hover th[scope]{background:#edf7f5}
a{color:#05665c;font-weight:600;text-underline-offset:3px}td a{padding:5px}
</style></head><body><main>
<b class="k">Exhaust plume · Sensitivity study</b>
<h1>Weak outlets in strong wind</h1>
<p>The 64∶1 nozzles have a pressure-matched subsonic exit. Each example uses an 80 m/s wind and a vehicle
traveling at 30 m/s. The reservoir is at 800 K and 2,026,500 Pa. The gas model uses γ = 1.4.</p>
<aside><b>All examples are conditional.</b> The standard calculations withheld these 16 fields.
The longer, more dilute tails in the headwind cases exceed the scale of the uniform atmosphere assumption.</aside>
<h2>Gas with at least 10% exhaust by mass</h2>
<p><b>Ahead.</b> Air at 110 m/s overtakes exhaust at 101.88 m/s. Only the speed difference drives
mixing. Near equal speeds the predicted path grows without bound. Background turbulence and the vehicle
wake are absent. The range compares ground speeds of 79, 80 and 81 m/s.</p>
<p><b>Across.</b> The air moves at 30 m/s along the axis and 80 m/s sideways. The original circular disks
overlap. A minimum bend radius slows air uptake to keep the disks separate. The range compares 1.05,
1.25 and 2 times the largest upstream radius. The drawings use 2.</p>
<p>Width is the maximum normal diameter. Temperature and Mach are volume means over the 10% region.
The four walls share the same modeled subsonic outlet. Identical rows do not establish equal performance
of real nozzles. Open Sections or 3D to see the entire mixing region.</p>
<div tabindex="0" aria-label="Conditional plume examples">
<table><thead><tr><th>Nozzle and air</th><th>From</th><th>Path · m</th><th>Range · m</th><th>Width · m</th><th>Temp · K</th>
<th>Mach</th><th>Results</th></tr></thead><tbody>
"""+'\n'.join(summary)+"""
</tbody></table></div>
<p><a href="vehicle_limits_v1.csv">All 144 sensitivity runs</a> include three sampling resolutions.
The extrema above compare model assumptions at the middle resolution. They are not statistical intervals.</p>
</main></body></html>
"""
####


def export_cases(folder, jobs, content):
  """Write self-contained split-region previews only for the nominal 80 m/s runs."""
  index = _index(content)
  for parent, base in jobs:
    angle = int(parent['from_deg'])
    case = base.with_bend_limit(bends.PRIMARY) if angle else _deficit_case(base, 110.)
    dest = folder/parent['setting']/('across' if angle else 'ahead')
    with stage_exports(dest) as staging:
      path = staging/'input.json'
      path.write_text(case.model_dump_json(indent=2)+'\n', encoding='utf-8')
      export_full(path, staging, preview=True, split_regions=True, segments=48)
    ####
  ####
  with stage_exports(folder) as staging:
    (staging/'index.html').write_bytes(index.encode())
    (staging/OUTPUT.name).write_bytes(content.encode())
  ####
####


def build(jobs):
  workers = int(os.environ.get('PLUME_STUDY_WORKERS', '1'))
  if workers < 1 or not jobs:
    raise ValueError('Select at least one study worker and a nonempty set of refusals')
  ####
  if workers == 1:
    rows = [_measure(job) for job in jobs]
  else:
    with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as pool:
      rows = list(pool.map(_measure, jobs))
    ####
  ####
  return csv_text([item for group in rows for item in group])
####


def main(argv=None):
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Recompute the table without replacing it')
  parser.add_argument('--export-dir', type=Path, help='Also export all 16 nominal examples to a separate directory')
  args = parser.parse_args(argv)
  jobs = list(_jobs())
  content = build(jobs)
  if args.check:
    if content.encode() != OUTPUT.read_bytes():
      raise ValueError('Stale moving-nozzle sensitivity table')
    ####
  else:
    OUTPUT.write_bytes(content.encode())
  ####
  if args.export_dir:
    export_cases(args.export_dir, jobs, content)
  ####
  print('Verified' if args.check else 'Wrote', OUTPUT)
####


if __name__ == '__main__':
  main()
####
