"""Build an offline 3D inspector for one gas-guide setting under its available winds."""

from __future__ import annotations

import argparse
from base64 import b64encode
from dataclasses import asdict
import json
from math import isclose, isfinite
from pathlib import Path
from struct import unpack_from
import zlib

from exhaust_plume.models.plume.full_plume import solve_full_plume
from exhaust_plume.models.plume.full_source import WindFrame
from exhaust_plume.products._gas_mesh import selection_glb
from exhaust_plume.products.plume_inventory import spatial_inventory
from exhaust_plume.products.plume_thresholds import select_gas
from scripts import coverage_counterflow as wind, coverage_local as local, coverage_wind_angles as angles, sweep_plume_wind as sweep

TEMPLATE = Path(__file__).with_suffix('.html')
VIEWER = TEMPLATE.resolve().parents[1]/'src/exhaust_plume/products/plume_parts.html'
EXAMPLE = 'round-9-0/under'
CHANNELS = {
  'whole': 'exhaust', 'exhaust': 'exhaust', 'mach': 'mach', 'hot': 'temperature', 'warm': 'temperature',
  'heated': 'temperature', 'cold': 'temperature', 'pressure': 'pressure', 'compression': 'pressure',
}


def _selections(flow, point, segments):
  inventory = spatial_inventory(flow, ())
  for tag, limit in local.LIMITS.items():
    if tag in local.RELATIVE and not point['ambient_Pa']:
      continue
    ####
    report = select_gas(flow, [limit], inventory=inventory)
    blob = selection_glb(flow, report, segments=segments, channel=CHANNELS[tag]) if report['components'] else None
    yield report, blob
  ####
####


def evaluate(points, segments):
  """One shared pressure calculation for all local filters and wind vectors."""
  reference = points[0]
  core = local.extent._launch(local._load(reference['input']), dict(reference, complete_cells=reference['complete_cells'] or 0))
  for point in points:
    yield from _selections(local._replay(point, core), point, segments)
  ####
####


def _encode(point, tag, report, blob):
  """Check both identities and the native integral of every displayed solid."""
  s = report['summary']
  if (report['input_sha256'] != point['input_digest_sha256'] or point['case_id'] != report['case_id']
      or report['production_claim_allowed'] or report['conditions'] != [asdict(local.LIMITS[tag])]
      or report['route'] != point['route'] or report['stop'] != point['extent_status']
      or bool(s['intervals_m']) != bool(blob) or bool(blob) != bool(report['components'])):
    raise ValueError('Mismatched gas selection for '+point['case_id'])
  ####
  if tag in ('whole', 'exhaust'):
    local._verify_total(point, dict(tag=tag, metrics=local._metrics(s, report['reaches_retained_edge'])))
  ####
  if not blob:
    return None
  ####
  magic, version, length, count, kind = unpack_from('<4sIII4s', blob)
  if (magic, version, length, kind) != (b'glTF', 2, len(blob), b'JSON'):
    raise ValueError('Invalid binary glTF header')
  ####
  doc = json.loads(blob[20:20+count])
  meta = doc['scenes'][0]['extras']
  if (meta['source_digest_sha256'] != point['input_digest_sha256'] or meta['conditions'] != report['conditions']
      or meta['production_claim_allowed'] or len(doc['meshes']) != len(report['components'])
      or len(doc['nodes']) != meta['region_count'] or meta['selection']['volume_m3'] != s['volume_m3']
      or meta['wind_mps'] != point['input']['wind_mps'] or meta['completed_cells'] != (point['complete_cells'] or 0)):
    raise ValueError('3D selection differs from input')
  ####
  if 'forward_only' in point and (meta['stop'] != point['extent_status']
                                  or (meta['plume_end_m'] is None) != point['forward_only']
                                  or meta['reaches_retained_edge'] != report['reaches_retained_edge']
                                  or meta['shock_end_m'] != point['shock_end_m']):
    raise ValueError('3D selection changed a forward cut or pressure endpoint')
  ####
  for piece, surface in zip(report['components'], doc['meshes'], strict=True):
    q = surface['extras']
    if (piece['component'] != q['component'] or piece['volume_m3'] != q['volume_m3']
        or piece['gas_mass_kg'] != q['gas_mass_kg'] or piece['exhaust_mass_kg'] != q['exhaust_mass_kg']
        or q['mesh_volume_m3'] <= 0. or q['production_claim_allowed']):
      raise ValueError('Changed pocket measurements')
    ####
  ####
  if not isclose(sum(p['volume_m3'] for p in report['components']), s['volume_m3'], rel_tol=1.e-9):
    raise ValueError('3D gas volumes do not close')
  ####
  return b64encode(zlib.compress(blob, 6)).decode('ascii')
####


def _bundle(point, items) -> dict:
  bundle = dict(input=point['input'], cells=point['complete_cells'], shock_end_m=point['shock_end_m'],
                route=point['route'], input_sha256=point['input_digest_sha256'], selections={},
                uniform_atmosphere_caution=point['uniform_atmosphere_caution'],
                **{k: point[k] for k in local.ENVELOPE[:4]})
  for tag in local.LIMITS:
    if tag in local.RELATIVE and not point['ambient_Pa']:
      continue
    ####
    pair = next(items, None)
    if pair is None:
      raise ValueError('Missing local selection')
    ####
    report, blob = pair
    value = _encode(point, tag, report, blob)
    bundle['selections'][tag] = dict(asset=value, count=len(report['components']),
                                     measures=report['summary'], reaches_edge=report['reaches_retained_edge'])
  ####
  return bundle
####


def render(job, results):
  """Store the viewer once. Only the requested GLB is decoded by the browser."""
  key, model, points = job
  items = iter(results)
  entries = {wind: _bundle(point, items) for point, wind in zip(points, local.WINDS[:len(points)], strict=True)}
  if next(items, None) is not None:
    raise ValueError('Extra local selection')
  ####
  return _page(key, model, entries)
####


def _page(key, model, entries, **metadata):
  template = TEMPLATE.read_text(encoding='utf-8')
  payload = dict(setting=key, model=model, winds=entries, production_claim_allowed=False, **metadata)
  for marker, value in (('/* INSPECTOR */', VIEWER.read_text(encoding='utf-8')), ('/* SELECTIONS */', payload)):
    if template.count(marker) != 1:
      raise ValueError('Unexpected template marker '+marker)
    ####
    template = template.replace(marker, local.wind.pairs._payload(value))
  ####
  return template
####


def _moving_field(still, config, item, segments):
  """Replay the requested wind and compare the whole and 10% gas against the direction sweep."""
  row = item['case']
  if config.wind_mps[0] < 0.:
    flow = wind.oppose.with_counterflow(still, -config.wind_mps[0]).flow
  else:
    flow = wind._couple(config, still.core)
  ####
  if (flow.case != config or flow.stop != row['status'] or (flow.end_m is None) != (row['final_length_m'] is None)
      or (flow.completed_cells != (row['retained_cells'] or 0)) or (flow.shock_end_m is None) != (row['shock_end_m'] is None)
      or (flow.shock_end_m is not None and not isclose(flow.shock_end_m, row['shock_end_m'], rel_tol=3.e-7))):
    raise ValueError('Changed pressure count or endpoint during local wind replay')
  ####
  names = ('end_m', 'maximum_diameter_m', 'volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'end_x_m', 'end_drift_m')
  ten = next(p for p in item['parts'] if p['part'] == 'minimum' and p['at_least'] == .1)
  point = dict(input=config.model_dump(mode='json'), input_digest_sha256=row['input_sha256'], case_id=row['case_id'],
               ambient_Pa=config.ambient_pressure_Pa, route=row['pressure'], extent_status=flow.stop,
               complete_cells=row['retained_cells'], shock_end_m=flow.shock_end_m, forward_only=flow.end_m is None,
               uniform_atmosphere_caution=row['scale_caution'], decay_minimum_cells=row.get('decay_fewest_cells'),
               decay_maximum_cells=row.get('decay_most_cells'), decay_earliest_m=row.get('decay_earliest_m'),
               decay_latest_m=row.get('decay_latest_m'), whole=[item['parts'][0][k] for k in names],
               exhaust=[ten[k] for k in names])
  bundle = _bundle(point, _selections(flow, point, segments))
  if bundle['selections']['exhaust']['reaches_edge'] != row['ten_open']:
    raise ValueError('Changed 10% boundary at the forward cut')
  ####
  return dict(bundle, forward_only=point['forward_only'], stop=flow.stop, plume_end_m=flow.end_m,
              overexpanded=row['overexpanded'], pressure_trials=row.get('pressure_trials'),
              censored_pressure_trials=row.get('censored_pressure_trials'))
####


def _guide_record(key, model):
  """Preserve the guide's pressure decision, including studies with only bulk gas."""
  if model == 'standard':
    control = wind.air.read_study().get(key)
    if control and 'fields' in control:
      return dict(control, model=model)
    ####
    if control:
      raise ValueError('Wind needs a continuum mixing field. Use the local gas guide for the retained expansion.')
    ####
  else:
    for setting, label, record in angles.signed.groups():
      if (key, model) == (setting, label):
        return record
      ####
    ####
  ####
  raise ValueError('No wind study for that nozzle, atmosphere and pressure treatment')
####


def moving(key, model, case, vehicle, speed, segments):
  """Keep the vehicle speed fixed. Use the same direction and trial checks as a full bearing sweep."""
  if not isfinite(vehicle) or vehicle < 0. or not isfinite(speed) or speed <= 0.:
    raise ValueError('Choose a finite nonnegative vehicle speed and a positive wind speed')
  ####
  if case is None:
    record = _guide_record(key, model)
    still = angles.launch(record)
    case = still.case
  else:
    if model != 'custom' or case.wind_speed:
      raise ValueError('Supply a custom control in still air')
    ####
    still = solve_full_plume(case)
    if not still.core.has_tail:
      raise ValueError('Wind needs a continuum mixing field. Use the local gas guide for the retained expansion.')
    ####
    record = sweep._record(case, still)
  ####
  point = record['fields'][0]
  winds, bearings = {}, {}
  for name, ground, angle in (('calm', 0., 0), ('ahead', speed, 0), ('across', speed, 90), ('behind', speed, 180)):
    frame = WindFrame.from_heading(ground, angle, vehicle)
    group = dict(setting=key), record, vehicle, ground
    result = angles.direction(group, still, angle)
    angles._baseline(group, point, case, result, frame, record)
    item = result['forward']
    bearings[name] = dict(from_deg=angle if ground else None, air_mps=frame.air_mps,
                          relative_mps=frame.relative_mps, status=item['case']['status'])
    if 'parts' in item:
      x, y, _ = frame.relative_mps
      config = wind._conditions(case, x, angles._across(case, record, y))
      winds[name] = _moving_field(still, config, item, segments)
    ####
  ####
  if not winds:
    raise ValueError('No certified local gas regions at these speeds')
  ####
  return _page(key, model, winds, bearings=bearings, vehicle_mps=vehicle, wind_mps=speed,
               nozzle=point['nozzle'], area_ratio=point['area_ratio'], diameter_m=point['exit_diameter_m'])
####


def main(argv=None):
  parser = argparse.ArgumentParser(description=__doc__)
  source = parser.add_mutually_exclusive_group()
  source.add_argument('--setting', help='Nozzle/atmosphere pair as printed by the local gas guide. Default '+EXAMPLE+'.')
  source.add_argument('--config', type=Path, help='With --wind-speed, read a full plume JSON as for the direction sweep.')
  parser.add_argument('--model', help='Use a pressure treatment available at the selected guide setting.')
  parser.add_argument('--vehicle-speed', type=float, help='Forward speed in m/s with --wind-speed. Default 0.')
  parser.add_argument('--wind-speed', type=float, help='Compare calm ground air with this wind in m/s from ahead, across and behind.')
  parser.add_argument('--output', required=True, type=Path)
  parser.add_argument('--ring-segments', type=int, default=40)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args(argv)
  if not 8 <= args.ring_segments <= 512:
    parser.error('Choose 8 to 512 ring segments.')
  ####
  if not args.check and args.output.exists():
    parser.error('Choose an unused file name or --check.')
  ####
  if args.wind_speed is None and (args.vehicle_speed is not None or args.config):
    parser.error('--vehicle-speed and --config require --wind-speed.')
  ####
  key, model = args.setting or EXAMPLE, args.model or 'standard'
  if args.wind_speed is not None:
    case = None
    if args.config:
      if args.model:
        parser.error('--config supplies its own pressure treatment.')
      ####
      _, case = sweep.read_case(args.config, None)
      key, model = case.case_id, 'custom'
    ####
    page = moving(key, model, case, args.vehicle_speed or 0., args.wind_speed, args.ring_segments).encode()
  else:
    job = next((x for x in local.jobs() if x[:2] == (key, model)), None)
    if not job:
      parser.error('That nozzle, atmosphere and pressure calculation are unavailable together.')
    ####
    page = render(job, evaluate(job[2], args.ring_segments)).encode()
  ####
  if args.check:
    if not args.output.is_file() or args.output.read_bytes() != page:
      raise SystemExit('Changed gas solids at '+str(args.output))
    ####
  else:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as stream:
      stream.write(page)
    ####
  ####
  print(f'Gas volumes at {key} in {args.output}')
####


if __name__ == '__main__':
  main()
####
