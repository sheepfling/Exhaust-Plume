"""Pack simultaneous, equally scaled GLB previews at three wind bearings, without resolving the flow."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import zlib

from exhaust_plume.models.plume.full_source import WindFrame
from scripts import coverage_wind_angles as angles, sweep_plume_wind as sweep

TEMPLATE = Path(__file__).with_suffix('.html')
BEARINGS = (0, 90, 180)


def _source(folder):
  """Use an intact sweep or the published comparison and its three matching tables."""
  fixed = folder is None
  html = angles.OUTPUT if fixed else folder/'wind_angles.html'
  page = html.read_text(encoding='utf-8')
  data = json.loads(page.split('id="payload">', 1)[1].split('</script>', 1)[0])
  if fixed:
    plan = angles.protocol()
    key = plan['digest']
    files = (angles.CASES, angles.FACES, angles.CARDINALS)
  else:
    raw = (folder/'sweep.json').read_bytes()
    plan = json.loads(raw)
    key = sha256(raw).hexdigest()
    files = tuple(folder/name for name in sweep.OUTPUTS if name.endswith('.csv'))
    if 'guide' in plan and any('reference' not in g for g in data['cases'].values()):
      files += (folder/sweep.CARDINALS,)
    ####
    if (plan['schema'] != 'plume-wind-sweep-v1' or plan['production_claim_allowed'] is not False
        or plan.get('guide') != data.get('guide') or plan.get('guide') not in (None, 'standard', 'combined')):
      raise ValueError('Unrecognized input sweep')
    ####
  ####
  order = [c['setting'] for c in plan['cases']]
  if (not order or order != data['order'] or set(order) != data['cases'].keys() or len(set(order)) != len(order)
      or data['protocol_sha256'] != key or data['production_claim_allowed'] is not False
      or data['sha256'] != {p.name: sha256(p.read_bytes()).hexdigest() for p in files}
      or data['vehicles'] != sweep.speeds(plan['vehicle_mps']) or data['speeds'] != sweep.speeds(plan['ground_wind_mps'])
      or data['names'] != list(sweep.wind.DETAILS) or data['keys'] != list(sweep.wind.pairs.LEVEL_KEYS)
      or data['levels'] != list(sweep.wind.pairs.LEVELS)):
    raise ValueError('The wind page and source tables do not match')
  ####
  return data, plan, sha256(page.encode()).hexdigest()
####


def _select(encoded, name, step, vehicle, speed):
  """Keep genuine cardinal fields. An absent mesh for a refused solution stays absent."""
  rows = angles._decode(encoded)
  if (not isinstance(step, int) or step <= 0 or 90 % step
      or [r['angle'] for r in rows] != list(range(0, 181, step))):
    raise ValueError('Incomplete direction sweep at '+name)
  ####
  trio = []
  for theta in BEARINGS:
    row = rows[theta//step]
    field = row['forward']
    c = field['case']
    x, y, _ = WindFrame.from_heading(speed, theta, vehicle).relative_mps
    if ('turn' in row or c.get('oblique_turn') or c['setting'] != name or c['production_claim_allowed'] is not False
        or (c['axial_mps'], c['crosswind_mps']) != (x, y) or ('parts' in field) != ('retained_m' in c)
        or ('parts' in field and (not field['parts'] or not field['sections']
                                 or len(field['caps']) != (c['retained_cells'] or 0)))):
      raise ValueError(f'Wrong or incomplete field at {name} {theta} degrees')
    ####
    trio.append(field)
  ####
  return trio
####


def _study(folder):
  data, plan, digest = _source(folder)
  inputs = []
  for setting in plan['cases']:
    name = setting['setting']
    group = data['cases'][name]
    if (group['model'] != setting['inlet'] or group['step'] != setting['step_deg']
        or (folder is not None and group['input'] != setting['control'])):
      raise ValueError('Changed inlet for '+name)
    ####
    source = dict(group, setting=name, series=[])
    if 'reference' in group:
      if folder is None or group['series'] or group['reference']['wind_coupled'] is not False:
        raise ValueError('Unexpected wind comparison on a single window')
      ####
    else:
      series = group['series']
      if series.keys() != {f'{v}/{w}' for v in data['vehicles'] for w in data['speeds']}:
        raise ValueError('Missing speed at '+name)
      ####
      for v in data['vehicles']:
        for w in data['speeds']:
          fields = _select(series[f'{v}/{w}'], name, group['step'], v, w)
          source['series'].append(dict(vehicle=v, wind=w, fields=fields))
        ####
      ####
    ####
    inputs.append(source)
  ####
  study = dict(fixed=folder is None, groups=inputs, sha256=digest, protocol_sha256=data['protocol_sha256'],
               tables=data['sha256'])
  if 'guide' in plan:
    study['guide'] = plan['guide']
  ####
  return study
####


def build(folders=(), *, include_study=False):
  """Align the three nozzle origins and retain the source inventories and validity flags."""
  studies = [_study(directory) for directory in folders]
  if not studies or include_study:
    studies.append(_study(None))
  ####
  if len({s['sha256'] for s in studies}) != len(studies):
    raise ValueError('Duplicate wind study')
  ####
  data = dict(studies=studies, names=sweep.wind.DETAILS, levels=sweep.wind.pairs.LEVELS,
              keys=sweep.wind.pairs.LEVEL_KEYS, production_claim_allowed=False)
  page = sweep.wind.sections.with_section_geometry(TEMPLATE.read_text(encoding='utf-8'))
  for slot, text in (
      ('/* WIND_PARTS */', TEMPLATE.with_name('coverage_counterflow_parts.js').read_text(encoding='utf-8').rstrip()),
      ('/* MODELS */', sweep.wind.pairs._payload(data))):
    if page.count(slot) != 1:
      raise ValueError('Missing wind model template slot '+slot)
    ####
    page = page.replace(slot, text)
  ####
  return page
####


def main(argv=None):
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--sweep', action='append', type=Path, default=[], help='Directory from sweep_plume_wind. Repeatable.')
  parser.add_argument('--include-study', action='store_true', help='Also include the nine published settings')
  parser.add_argument('--output', required=True, type=Path, help='Self-contained comparison HTML')
  parser.add_argument('--check', action='store_true', help='Verify output without modifying it')
  args = parser.parse_args(argv)
  try:
    sources = {angles.OUTPUT, angles.CASES, angles.CARDINALS, angles.FACES, angles.PROTOCOL, TEMPLATE}
    sources.update(folder/key for folder in args.sweep for key in (*sweep.OUTPUTS, sweep.CARDINALS))
    if args.output.suffix.lower() != '.html' or args.output.resolve() in {p.resolve() for p in sources}:
      raise ValueError('Choose a separate HTML output')
    ####
    raw = build(args.sweep, include_study=args.include_study).encode('utf-8')
    if args.check:
      if args.output.read_bytes() != raw:
        raise ValueError('Changed wind model page')
      ####
    else:
      args.output.parent.mkdir(parents=True, exist_ok=True)
      args.output.write_bytes(raw)
    ####
  except (OSError, ValueError, TypeError, KeyError, IndexError, zlib.error) as exc:
    parser.error(str(exc))
  ####
  print(('Verified' if args.check else 'Wrote'), args.output)
####


if __name__ == '__main__':
  main()
####
