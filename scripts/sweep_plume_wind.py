"""Build an offline wind-direction viewer and geometry ledgers from one or more nozzle inputs."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from typing import Any

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.counterflow import CounterflowCase
from exhaust_plume.models.plume.full_plume import solve_full_plume
from exhaust_plume.models.plume.full_source import FullPlumeCase, ObliqueTurnCase
from exhaust_plume.products._export_staging import stage_exports
from exhaust_plume.products._visual_full import source_record
from scripts import coverage_wind_angles as angles
from scripts.coverage_matrix import csv_text

wind = angles.wind
OUTPUTS = ('wind_angles.html', 'sweep.json', 'settings.csv', 'cases.csv', 'handoffs.csv', 'regions.csv', 'pressure.csv')
IDENTITY = ('setting', 'vehicle_mps', 'wind_mps', 'from_deg', 'path', 'input_sha256')
TRIAL = ('rings', 'step_divisor', 'budget_multiplier', 'reference_cells', 'reference_decay_m',
         'axial_decay_m', 'beyond_forward_limit', 'minimum_axial_mach')


def speeds(values):
  if not values or len(set(values)) != len(values) or any(not isfinite(v) or v < 0. for v in values):
    raise ValueError('Use distinct finite nonnegative speeds in each list')
  ####
  return [int(v) if int(v) == v else v for v in values]
####


def read_case(file, grids):
  """Use the nozzle and its atmosphere, replacing the previous velocity by the sweep."""
  raw = file.read_bytes()
  data = json.loads(raw)
  if 'counterflow' in data:
    opposed = CounterflowCase.model_validate_json(raw, strict=True)
    if opposed.minimum_speed_ratio != 1.:
      raise ValueError('This sweep uses a speed ratio of one for forward cuts')
    ####
    case = opposed.still_case()
  elif 'oblique_turn' in data:
    case = ObliqueTurnCase.model_validate_json(raw, strict=True).still_case()
  else:
    case = FullPlumeCase.model_validate_json(raw, strict=True).still_case()
  ####
  if not case.profile or not case.profile.local_limits or not case.mixing.crossflow_coefficient:
    raise ValueError('Choose a radial profile with local limits and positive crossflow entrainment')
  ####
  if case.extent.max_arc_length_m is not None:
    raise ValueError('Remove the fixed arc limit to test wind and mixing endpoints')
  ####
  if case.extent.exhaust_fraction > min(wind.pairs.LEVELS[1:]):
    raise ValueError('Use an exhaust mixing limit of at most 1% to cover all displayed contours')
  ####
  if grids is not None:
    case = case.with_pressure_grids(*grids)
  ####
  control = case.with_mixing_resolution(128, 1281).with_concentration_edges(wind.pairs.LEVELS[1:])
  return sha256(raw).hexdigest(), control
####


def _record(case, still) -> dict[str, Any]:
  """Bind each direction to the single still-air discharge and all its requested pressure checks."""
  core = still.core
  if core.has_tail and still.stop != 'mixed-to-thresholds':
    raise ValueError(f'{case.case_id} has no complete control ({core.route}, {core.stop}, {still.stop}). '
                     'Check the pressure march budget, resolution and inlet before sweeping.')
  ####
  src = core.source
  record = source_record(case, src)
  point = dict(input=record['config'], case_id=case.case_id, input_digest_sha256=record['source_digest_sha256'],
               scale_height_m=record['ambient_scale_height_m'], nozzle=case.family, area_ratio=record['area_ratio'],
               lip_angle_deg=record['lip_angle_deg'], exit_diameter_m=src.diameter_m,
               ambient_Pa=case.ambient_pressure_Pa, ambient_K=case.ambient_temperature_K, discharge=src.branch,
               exit_temperature_K=src.temperature_K, exit_pressure_Pa=src.pressure_Pa, exit_speed_mps=src.speed_mps,
               exit_mach=src.mach, exit_mass_flow_kgps=src.mass_flow_kgps, route=core.route,
               complete_cells=None if core.route == 'bulk' else len(core.cells))
  trials = wind._trials(case, core.grids) if core.route == 'train' else []
  references = [[t['rings'], t['step_divisor'], t['budget_multiplier'], None, t['reference_cells'],
                 t['axial_decay_m'], None, t['minimum_axial_mach'], None, None] for t in trials]
  return dict(fields=[point], model='standard', custom=type(case.march).__name__, trials=references,
              reference_decay_m=[t['reference_decay_m'] for t in trials])
####


def _nozzles(specs):
  if not specs:
    return [{}]
  ####
  result = []
  for family, ratio, lip in specs:
    if family not in ('round', 'cone', 'bell', 'wide'):
      raise ValueError('Choose a round, cone, bell or wide nozzle')
    ####
    entry = dict(family=family, area_ratio=float(ratio), lip_angle_deg=float(lip))
    if entry in result:
      raise ValueError('Do not repeat a nozzle in the same sweep')
    ####
    result.append(entry)
  ####
  return result
####


def _inputs(files, grids, nozzles, heights, pressures, diameters):
  """Form the cross product in a deterministic order, with separate pressure and altitude requests."""
  designs = _nozzles(nozzles)
  air = [dict(altitude_km=h) for h in heights]+[dict(ambient_pressure_Pa=p) for p in pressures]
  for i, file in enumerate(files, 1):
    digest, template = read_case(file, grids)
    for shape in designs:
      nozzle = template.with_nozzle(**shape) if shape else template
      for diameter in diameters or (None,):
        sized = nozzle.with_exit_diameter(diameter) if diameter is not None else nozzle
        for condition in air or [{}]:
          case = sized.with_conditions(**condition)
          meta = dict(source_index=i, source_sha256=digest, control_sha256=canonical_digest(case),
                      altitude_km=condition.get('altitude_km'), control=case.model_dump(mode='json'))
          yield meta, case
        ####
      ####
    ####
  ####
####


def _directions(group, still, regions, pressure):
  selected, _, vehicle, speed = group
  key = selected['setting']
  for angle in range(0, 181, selected['step_deg']):
    row = angles.direction(group, still, angle)
    for path in ('forward', 'turn'):
      if path not in row:
        continue
      ####
      item = row[path]
      if 'parts' not in item:
        continue
      ####
      base = dict(setting=key, vehicle_mps=vehicle, wind_mps=speed, from_deg=angle, path=path,
                  input_sha256=item['case']['input_sha256'])
      regions.extend(dict(base, **part) for part in item['parts'])
      pressure.extend(dict(base, **trial) for trial in item.get('trials', []))
    ####
    yield row
  ####
####


def _reference(still, key, regions, faces):
  """Report the solved stationary prefix once. Its last disk need not be a physical end."""
  case, core, s = still.case, still.core, still.sections
  if (case.wind_speed or core.route not in ('free', 'partial') or still.end_m is not None
      or still.shock_end_m is not None or still.audit.maximum_error > 1.e-7):
    raise ValueError('Inconsistent expansion or incomplete pressure calculation at '+key)
  ####
  checks = wind.audit_gas(still)
  if not all(value <= 1.e-7 for name, value in checks.items() if name != 'occupied_states'):
    raise ValueError('Invalid gas state in reference calculation at '+key)
  ####
  digest = canonical_digest(case)
  reference: dict[str, Any] = dict(
      status=still.stop, pressure_stop=core.stop, route=core.route, input_sha256=digest,
      reference_cells=still.completed_cells if core.route == 'partial' else None,
      pressure_trials=[dict(rings=g.rings, step_divisor=g.step_divisor, budget_multiplier=g.budget_multiplier,
                            cycles=g.cells, stop=g.stop) for g in core.grids],
      gas_audit=checks, flux_error=still.audit.maximum_error, production_claim_allowed=False,
      final_length_m=None, shock_end_m=None, wind_coupled=False,
  )
  if len(s.arc_m) < 2:
    if still.completed_cells or core.route != 'partial':
      raise ValueError('Missing the retained launch geometry at '+key)
    ####
    return reference
  ####
  profile = wind.concentration_regions(still)
  native = wind.spatial_inventory(still, profile, include_gas=True)
  record = dict(case_id=case.case_id, source_digest_sha256=digest,
                route=core.route, stop=still.stop, inventory=native.regions)
  base = dict(setting=key, vehicle_mps=None, wind_mps=None, from_deg=None, path='reference', input_sha256=digest)
  parts = []
  for row in wind.inventory_rows(record):
    if row['part'] in ('band', 'minimum'):
      continue
    ####
    part = wind._round({name: row[name] for name in wind.INVENTORY})
    part['upwind_edge_m'] = None
    parts.append(part)
    regions.append(dict(base, **part))
  ####
  sections, bounds, traces, worst = wind.sample_volumes(still, profile, parts)
  if (bounds['all'] != [5, 0, sections[0]-1] or not parts or parts[0]['part'] != 'retained'
      or not parts[0]['volume_m3'] > 0. or not 0 <= worst <= wind.sections.TOLERANCE):
    raise ValueError('Missing the retained launch geometry at '+key)
  ####
  cycles = wind.gas._cycles(still, traces)
  if len(cycles) != (reference['reference_cells'] or 0):
    raise ValueError('Missing the completed pressure cells at '+key)
  ####
  for item in cycles:
    faces.append(dict(base, **item['values']))
  ####
  tip = wind.sample_sr(still, float(s.arc_m[-1]), 0.)
  if tip is None:
    raise ValueError('Unoccupied axis at the last retained launch disk')
  ####
  return dict(reference, sections=wind.sections.compact_sections(sections), parts=parts, cycles=cycles,
              last_axis_density_ratio=tip.density_kgpm3/core.source.density_kgpm3,
              preview_rim_error_over_width=worst)
####


def _study(plan, sources, progress):
  """Solve one source at a time, release the original solver arrays before the next nozzle."""
  settings, summaries = {}, []
  rows, faces, regions, pressure = [], [], [], []
  for index, (meta, case) in enumerate(sources, 1):
    key = f'case-{index}/pa-{case.ambient_pressure_Pa:g}'
    selected = dict(setting=key, inlet='standard', step_deg=plan['step_deg'], **meta)
    plan['cases'].append(selected)
    if progress:
      progress(f"{key} · {case.family} {case.geometry.area_ratio:g}:1 · {2*case.geometry.exit_radius_m:g} m")
    ####
    still = solve_full_plume(case)
    record = _record(case, still)
    point = record['fields'][0]
    route = point['route']
    source = {k: point[k] for k in wind.overview.LAUNCH}
    state: dict[str, Any] = dict(model='standard', custom=record['custom'], input=meta['control'], source=source,
                                 altitude_km=meta['altitude_km'], step=plan['step_deg'], series={})
    settings[key] = state
    summary: dict[str, Any] = dict(setting=key, source_index=meta['source_index'], control_sha256=meta['control_sha256'],
                   altitude_km=meta['altitude_km'], **source, pressure=route,
                   pressure_stop=still.core.stop, primary_rings=case.march.rings,
                   pressure_inlet=record['custom'], supply_Pa=case.total_pressure_Pa, supply_K=case.total_temperature_K,
                   gamma=case.gas.gamma, production_claim_allowed=False)
    counts = angles._counts([])
    if still.core.has_tail:
      for vehicle in plan['vehicle_mps']:
        for speed in plan['ground_wind_mps']:
          group = selected, record, vehicle, speed
          result = _directions(group, still, regions, pressure)
          series = angles.pack(group, record, result, rows, faces)
          state['series'][f'{vehicle}/{speed}'] = angles._encode(series)
          for label, n in angles._counts(series).items():
            counts[label] += n
          ####
        ####
      ####
      if counts['sampled'] != (180//plan['step_deg']+1)*len(plan['ground_wind_mps'])*len(plan['vehicle_mps']):
        raise ValueError('Missing wind directions at '+key)
      ####
    else:
      launch = _reference(still, key, regions, faces)
      state['reference'] = launch
      window = launch.get('parts', [{}])[0]
      summary.update(window_stop=launch['status'], window_length_m=window.get('end_m'),
                     window_width_m=window.get('maximum_diameter_m'), reference_cells=launch['reference_cells'],
                     last_axis_density_ratio=launch.get('last_axis_density_ratio'))
    ####
    summaries.append(dict(summary, **counts))
    if progress:
      progress(f"  {route} · {still.core.stop} · {counts['sampled']} directions · {counts['complete']} endpoints")
    ####
    del still
  ####
  reference_faces = sum(r.get('reference_cells') or 0 for r in summaries)
  if (len(rows) != sum(r['sampled']+r['attempts'] for r in summaries)
      or len(faces) != reference_faces+sum(r.get('retained_cells') or 0 for r in rows)
      or len(pressure) != sum(r.get('pressure_trials') or 0 for r in rows)
      or sum(r['part'] == 'retained' and r['path'] != 'reference' for r in regions) != sum('retained_m' in r for r in rows)):
    raise ValueError('Incorrect wind, handoff, trial or geometry count')
  ####
  out = {'settings.csv': csv_text(wind._columns(summaries))}
  for name, fields, keys in (
      ('cases.csv', rows, (*IDENTITY, 'status', 'final_length_m')),
      ('handoffs.csv', faces, (*IDENTITY, 'cell', 'start_m', 'end_m')),
      ('regions.csv', regions, (*IDENTITY, *wind.DETAILS)), ('pressure.csv', pressure, (*IDENTITY, *TRIAL))):
    out[name] = csv_text(wind._columns(fields)) if fields else ','.join(keys)+'\n'
  ####
  encoded = json.dumps(plan, allow_nan=False, sort_keys=True, indent=2)+'\n'
  data = dict(cases=settings, order=list(settings), speeds=plan['ground_wind_mps'], vehicles=plan['vehicle_mps'],
              levels=wind.pairs.LEVELS, keys=wind.pairs.LEVEL_KEYS, names=wind.DETAILS, summaries=summaries,
              protocol_sha256=sha256(encoded.encode()).hexdigest(), production_claim_allowed=False,
              sha256={k: sha256(v.encode()).hexdigest() for k, v in out.items()})
  out['sweep.json'] = encoded
  out['wind_angles.html'] = angles.render(data)
  return out
####


def build(files, velocities, winds, step, grids=None, *, nozzles=(), heights=(), pressures=(), diameters=(), progress=None):
  if not isinstance(step, int) or step <= 0 or 90 % step:
    raise ValueError('The angular step in degrees must divide 90 to include all three axial and transverse controls')
  ####
  if not files:
    raise ValueError('Supply at least one full plume config')
  ####
  for values in (heights, pressures, diameters):
    if len(set(values)) != len(values) or not all(isfinite(v) for v in values):
      raise ValueError('Use distinct finite altitudes, pressures and exit diameters in each list')
    ####
  ####
  plan = dict(schema='plume-wind-sweep-v1', vehicle_mps=speeds(velocities), ground_wind_mps=speeds(winds),
              from_degrees=[0, 180], cases=[], step_deg=step, production_claim_allowed=False)
  return _study(plan, _inputs(files, grids, nozzles, heights, pressures, diameters), progress)
####


def main(argv=None):
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--config', action='append', type=Path, required=True, help='Full plume JSON. Repeat for more nozzles.')
  parser.add_argument('--nozzle', nargs=3, action='append', default=[], metavar=('FAMILY', 'RATIO', 'LIP_DEG'),
                      help='Repeat for round, cone, bell or wide nozzles. Retains the input throat area.')
  parser.add_argument('--exit-diameter', nargs='+', type=float, default=[], metavar='METRES',
                      help='Rescale each nozzle to these exit diameters while keeping area ratios')
  parser.add_argument('--altitude-km', nargs='+', type=float, default=[], metavar='KM',
                      help='Dry air at each geopotential altitude in the atmosphere table')
  parser.add_argument('--ambient-pressure', nargs='+', type=float, default=[], metavar='PA',
                      help='Add each pressure at the input temperature and composition. Zero selects vacuum.')
  parser.add_argument('--vehicle-speed', nargs='+', type=float, default=[0.], metavar='MPS', help='Forward speeds (default 0)')
  parser.add_argument('--wind-speed', nargs='+', type=float, required=True, metavar='MPS', help='Ground wind speeds')
  parser.add_argument('--step-deg', type=int, default=15, help='A divisor of 90 (default 15)')
  parser.add_argument('--pressure-grids', nargs='+', type=int, metavar='RINGS', help='Replace primary and verification grids')
  parser.add_argument('--output-dir', type=Path, required=True)
  parser.add_argument('--check', action='store_true', help='Recompute and compare every file without writing')
  args = parser.parse_args(argv)
  try:
    if any(f.resolve() == (args.output_dir/name).resolve() for f in args.config for name in OUTPUTS):
      raise ValueError('Keep input files separate from the sweep outputs')
    ####
    result = build(args.config, args.vehicle_speed, args.wind_speed, args.step_deg, args.pressure_grids,
                   nozzles=args.nozzle, heights=args.altitude_km, pressures=args.ambient_pressure,
                   diameters=args.exit_diameter, progress=lambda message: print(message, flush=True))
    if args.check:
      for name in OUTPUTS:
        if (args.output_dir/name).read_bytes() != result[name].encode():
          raise ValueError('Changed output '+name)
        ####
      ####
    else:
      with stage_exports(args.output_dir) as staging:
        for name in OUTPUTS:
          (staging/name).write_bytes(result[name].encode())
        ####
      ####
    ####
  except (OSError, ValueError) as exc:
    parser.error(str(exc))
  ####
  print(('Verified' if args.check else 'Wrote'), args.output_dir/'wind_angles.html')
####


if __name__ == '__main__':
  main()
####
