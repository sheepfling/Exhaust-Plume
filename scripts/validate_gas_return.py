"""Audit resolved subsonic returns in an opposing stream.

Keep this diagnostic separate from the one-way full plume product. Only
use the subsonic discharges from the reference moving-vehicle study.
"""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import statistics
from dataclasses import asdict
from math import isclose
from pathlib import Path

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from scripts.gas_return import AIR, CO, GasGrid, GasField, Stream


ROOT = Path(__file__).resolve().parents[1]
COVERAGE = ROOT / 'docs/coverage'
OUTPUT = ROOT / 'docs/validation/supplements/opposed_gas_v1'
TEMPLATE = Path(__file__).with_name('coverage_gas_return.html')
PAGE = COVERAGE / 'gas_return.html'
MARK = '/* GAS_RETURN_DATA */'
PRIMARY = ('alt-0', 'pa-101325', 'alt-5', 'over')
RIG = ('warm-150', 'cold-150', 'warm-75', 'cold-75')
CONTROLS = tuple(f'{name}-{speed}' for speed in (150, 75) for name in ('air', 'speed', 'heat'))
FRACTIONS = (0.5, 0.2, 0.1, 0.05, 0.01)
RISES = (1.0, 5.0, 10.0, 25.0, 50.0, 100.0, 250.0)
TRANSPORT = {'re32': 32.0, 're48': 48.0, 're64': 64.0}
SENSITIVITY = {'wide': dict(extent=2.0), 'body': dict(tube=1.0), 'pressure': dict(fixed_mass=False)}
SPECIES = {'sc05': 0.5, 'sc1': 1.0}
# The paper interprets the zone near the centerline. The measurements
# did not cover r/R < 0.2. These are station tests, not measured zeros.
NEAR_D = (3.54 - 3.15) * 51.0 / 1.3
FAR_D = (3.54 - 2.95) * 51.0 / 1.3


def rows(path):
  with path.open(encoding='utf-8', newline='') as stream:
    return list(csv.DictReader(stream))
  ####
####


def reference():
  linked = [
    float(row['effective_re'])
    for row in rows(OUTPUT.parent / 'opposed_return_v1/cases.csv')
    if row['treatment'] == 'linked'
    and row['resolution'] == '16'
    and float(row['extent']) == 1.0
    and float(row['schmidt']) == 0.7
  ]
  if len(linked) != 6 or not isclose(statistics.median(linked), 38.630915806854205, rel_tol=1.0e-8):
    raise ValueError('Review the six separate water transport calibrations')
  ####
  return statistics.median(linked)
####


def source(case, opposing):
  """Preserve a uniform, pressure-matched subsonic discharge and its three advective fluxes."""
  nozzle = discharge(case)
  if not (
    nozzle.mach < 1.0
    and nozzle.speed_mps > opposing > 0.0
    and nozzle.lip_slope == 0.0
    and isclose(nozzle.pressure_Pa, case.ambient_pressure_Pa, rel_tol=1.0e-10)
    and isclose(case.gas.gamma, 1.4, rel_tol=1.0e-10)
    and isclose(case.gas.specific_gas_constant_JpkgK, AIR, rel_tol=1.0e-10)
  ):
    raise ValueError('Use a uniform subsonic air discharge faster than the opposing stream at matched pressure')
  ####
  stream = Stream(
    opposing,
    nozzle.speed_mps,
    nozzle.temperature_K,
    AIR,
    case.ambient_temperature_K,
    case.ambient_pressure_Pa,
    nozzle.diameter_m,
  )
  return stream, dict(
    branch=nozzle.branch,
    mass_kgps=nozzle.mass_flow_kgps,
    advective_impulse_N=nozzle.thrust_N,
    enthalpy_W=nozzle.energy_W,
    exit_mach=nozzle.mach,
  )
####


def inputs():
  from scripts.coverage_coflow import read_study

  study = read_study()
  sources = {}
  for r in rows(COVERAGE / 'vehicle_standard_v1.csv'):
    if (
      r['pressure'] != 'subsonic'
      or r['direction'] != 'behind'
      or float(r['wind_mps']) != 80.0
      or float(r['vehicle_mps']) != 30.0
    ):
      continue
    ####
    name = r['setting']
    info = study[name]['fields'][0]
    code = name.split('/')[-1] if name.startswith('round-') else name.replace('/', '-')
    case = FullPlumeCase.model_validate_json(json.dumps(info['input']), strict=True)
    if (
      case.wind_speed
      or canonical_digest(case) != r['control_sha256']
      or r['status'] != 'counterflow-speed-limit'
      or float(r['axial_mps']) != -50.0
      or float(r['crosswind_mps'])
      or r['ten_open'] != 'True'
      or r['final_length_m']
      or int(r['source_cells'])
      or code in sources
    ):
      raise ValueError('Changed subsonic control at ' + name)
    ####
    stream, flux = source(case, -float(r['axial_mps']))
    sources[code] = dict(
      key=code,
      setting=name,
      group=name.split('/')[-1],
      kind='external',
      stream=asdict(stream),
      digest=r['control_sha256'],
      cut_m=float(r['retained_m']),
      flux=flux,
      control=info['input'],
    )
  ####
  if len(sources) != 13 or set(s['group'] for s in sources.values()) != set(PRIMARY):
    raise ValueError('Expected four groups of 13 subsonic discharge settings')
  ####
  for item in sources.values():
    ref = sources[item['group']]
    if any(not isclose(x, ref['stream'][k], rel_tol=1.0e-8) for k, x in item['stream'].items()):
      raise ValueError('A discharge no longer matches its reference group')
    ####
  ####
  # Keep speed, temperature and species separate. Only warm and cold
  # correspond to the two inlet pairs in the paper.
  for speed in (15.0, 7.5):
    for tag, (velocity, temperature, gas) in {
      'cold': (135.0, 295.0, CO),
      'warm': (153.0, 327.0, AIR),
      'air': (135.0, 295.0, AIR),
      'speed': (153.0, 295.0, AIR),
      'heat': (135.0, 327.0, AIR),
    }.items():
      code = tag + '-' + str(int(speed * 10))
      sources[code] = dict(
        key=code,
        setting=code,
        group=code,
        kind='duct' if tag in ('cold', 'warm') else 'control',
        stream=asdict(Stream(speed, velocity, temperature, gas)),
      )
    ####
  ####
  return sources
####


def grid(item, cells, variant):
  stream = Stream(**item['stream'])
  if item['kind'] == 'external':
    return GasGrid.external(stream, cells, **SENSITIVITY.get(variant, {}))
  ####
  return GasGrid.chamber(stream, cells)
####


def schedule(sources):
  """The four controls use finer grids. Repeat each discharge on its own original input."""
  for key in PRIMARY:
    for n in (4, 8, 16):
      for var in ('base', 're32', 're48', 're64'):
        if n == 4 and var == 're64':
          continue
        ####
        yield key, n, var
      ####
    ####
    for var in (*SENSITIVITY, *SPECIES):
      yield key, 8, var
    ####
  ####
  for key, item in sorted(sources.items()):
    if item['kind'] == 'external' and key not in PRIMARY:
      yield key, 8, 'base'
    ####
  ####
  for key in RIG:
    for n in (4, 8):
      for var in ('base', 're32', 're48', 're64'):
        yield key, n, var
      ####
    ####
    if key.endswith('-150'):
      yield key, 16, 'base'
    ####
  ####
  for key in CONTROLS:
    yield key, 8, 'base'
  ####
####


def encode(a):
  return base64.b64encode(np.ascontiguousarray(a, dtype='<f8').tobytes()).decode('ascii')
####


def decode(s):
  return np.frombuffer(base64.b64decode(s, validate=True), dtype='<f8')
####


def trial(key, n, variant):
  return f'{key}/{n}/{variant}'
####


def verify_datum(item, field, balances):
  if item['kind'] != 'external' or not field.grid.fixed_mass:
    return None
  ####
  expected = item['flux']
  rel = max(abs(balances[k] / expected[k] - 1.0) for k in ('mass_kgps', 'advective_impulse_N', 'enthalpy_W'))
  if not rel <= 1.0e-8:
    raise ValueError('Injection is inconsistent with the nozzle discharge')
  ####
  return rel
####


def solve_sequence(key, item, base):
  """Cold start on a small mesh. Continue in transport and refine by interpolation."""
  regular = key in PRIMARY
  rig = key in RIG
  results = {}
  previous = None
  # Warm-up steps supply only initial iterates.
  for n in (4, 8, 16) if regular or (rig and key.endswith('-150')) else (4, 8):
    g = grid(item, n, 'base')
    if n == 4:
      for value in (8.0, 16.0, 24.0) if regular else (16.0,):
        previous = g.solve(value, previous)
      ####
    else:
      previous = None
    ####
    for var, re in [('re32', 32.0), ('base', base), ('re48', 48.0), ('re64', 64.0)]:
      if n == 16 and not regular and var != 'base':
        continue
      ####
      if key in CONTROLS and (var not in ('re32', 'base') or n == 8 and var != 'base'):
        continue
      ####
      if n == 4 and var == 're64' and key == 'pa-101325':
        # This start stalled on the four-cell mesh. Reach the eight-cell
        # solution by continuing from the solved Re=48 field instead.
        continue
      ####
      new = results.get((n // 2, var))
      guess = g.seed(new) if new is not None else previous
      z = g.solve(re, guess)
      f = g.field(z, re)
      f.audit()
      results[n, var] = f
      previous = z
    ####
  ####
  if regular:
    launch = results[8, 'base']
    for tag in SENSITIVITY:
      g = grid(item, 8, tag)
      results[8, tag] = g.field(g.solve(base, g.seed(launch)), base)
    ####
    for tag, sc in SPECIES.items():
      results[8, tag] = launch.grid.field(launch.state, base, sc)
    ####
  ####
  return results
####


def compute(sources, base):
  # Keep only one grid at a time once it is no longer needed for refinement.
  out = {}
  for key in (*PRIMARY, *RIG, *CONTROLS):
    print('Solving', key, flush=True)
    sequence = solve_sequence(key, sources[key], base)
    for name, n, variant in schedule(sources):
      if name == key:
        f = sequence[n, variant]
        out[trial(key, n, variant)] = (f.state, f.fraction)
      ####
    ####
    del sequence
  ####
  for key, item in sources.items():
    if item['kind'] == 'external' and key not in PRIMARY:
      print('Repeating discharge', key, flush=True)
      g = grid(item, 8, 'base')
      ref = out[trial(item['group'], 8, 'base')][0]
      f = g.field(g.solve(base, ref), base)
      out[trial(key, 8, 'base')] = f.state, f.fraction
    ####
  ####
  return out
####


def read_archive(page=PAGE):
  """Read only unexecuted data."""
  text = page.read_text(encoding='utf-8')
  return json.loads(text.split('id="gasFields">', 1)[1].split('</script>', 1)[0])
####


def load_field(data, key):
  entry = data['fields'][key]
  field = entry['summary']
  item = data['inputs'][field['source']]
  g = grid(item, field['cells_per_diameter'], field['variant'])
  return GasField(g, decode(entry['state']), decode(entry['fraction']), field['effective_re'], field['schmidt'])
####


def evaluation(f, name, item, n, variant):
  g = f.grid
  s = g.stream
  props = f.properties()
  budgets = f.audit()
  matched = verify_datum(item, f, budgets)
  zero = f.zero
  key = item['key']
  # The operating condition is the prescribed opposing speed, not the
  # velocity of the locally returning annulus.
  entry = dict(
    case_id=name,
    source=key,
    setting=item['setting'],
    group=item['group'],
    kind=item['kind'],
    variant=variant,
    cells_per_diameter=n,
    fluid_cells=g.volumes,
    diameter_m=s.diameter,
    outer_tube_m=2 * g.r[g.body] * s.diameter,
    wind_mps=s.speed,
    jet_mps=s.jet,
    injection_K=s.temperature,
    air_K=s.ambient,
    reference_Pa=s.pressure,
    fixed_discharge=g.fixed_mass,
    effective_re=f.reynolds,
    schmidt=f.schmidt,
    stagnation_D=zero,
    stagnation_m=s.diameter * zero,
    one_way_cut_m=item.get('cut_m'),
    station_test=station_test(key, zero),
    peak_mach=float(max(props['mach'])),
    min_temperature_K=float(min(props['temperature_K'])),
    max_temperature_K=float(max(props['temperature_K'])),
    min_pressure_Pa=float(min(props['pressure_Pa'])),
    max_pressure_Pa=float(max(props['pressure_Pa'])),
    handoff_error=matched,
    reaction_ratio=budgets['reaction_N'] / budgets['advective_impulse_N'],
    **budgets,
    production_claim_allowed=False,
  )
  return entry
####


def station_test(key, zero):
  if key == 'cold-150':
    return 'near' if zero <= NEAR_D else 'far' if zero >= FAR_D else 'inside'
  ####
  if key == 'warm-150':
    return 'beyond' if zero > FAR_D else 'short'
  ####
  return 'unscored'
####


def inventory(f, name):
  s = f.grid.stream
  for signal, values in [('exhaust_fraction', FRACTIONS), ('temperature_K', RISES)]:
    for value in values:
      threshold = value if signal == 'exhaust_fraction' else s.ambient + value
      r = f.region(signal, threshold)
      if r is None:
        yield dict(
          case_id=name, level=value, occupied=False, signal=signal, threshold=threshold, production_claim_allowed=False
        )
      else:
        yield dict(case_id=name, level=value, occupied=True, **r)
      ####
    ####
  ####
####


def assemble(sources, base, arrays):
  data = dict(
    schema='opposing-gas-v1',
    production_claim_allowed=False,
    inputs=sources,
    fields={},
    regions=[],
    fractions=FRACTIONS,
    warming_K=RISES,
    station_D=[NEAR_D, FAR_D],
    air_R=AIR,
  )
  for key, n, variant in schedule(sources):
    name = trial(key, n, variant)
    g = grid(sources[key], n, variant)
    state, scalar = arrays[name]
    f = GasField(g, state, scalar, TRANSPORT.get(variant, base), SPECIES.get(variant, 0.7))
    summary = evaluation(f, name, sources[key], n, variant)
    if variant in SPECIES and not np.array_equal(state, arrays[trial(key, n, 'base')][0]):
      raise ValueError('A passive species test changed the pressure field')
    ####
    if f.schmidt == 1.0 and not np.allclose(f.values[2], scalar, rtol=0.0, atol=1.0e-8):
      raise ValueError('With equal diffusivities excess enthalpy and exhaust should coincide')
    ####
    data['fields'][name] = dict(
      summary=summary,
      state=encode(state),
      fraction=encode(scalar),
      x=g.x.tolist(),
      r=g.r.tolist(),
      lip=g.lip,
      body=g.body,
      nozzle=g.nozzle,
      faces=g.speeds,
    )
    data['regions'].extend(inventory(f, name))
  ####
  if set(data['fields']) != arrays.keys():
    raise ValueError('Unexpected gas cases')
  ####
  return data
####


def csv_text(records):
  text = io.StringIO()
  writer = csv.DictWriter(text, fieldnames=list(dict.fromkeys(k for r in records for k in r)), lineterminator='\n')
  writer.writeheader()
  writer.writerows(records)
  return text.getvalue()
####


def primary_results(data):
  lookup = {r['case_id']: r for r in data['regions'] if r['signal'] == 'exhaust_fraction' and r['level'] == 0.1}
  items = data['inputs']
  for k, f in data['fields'].items():
    s = f['summary']
    if s['cells_per_diameter'] != 8 or s['variant'] != 'base' or s['kind'] != 'external':
      continue
    ####
    r = lookup[k]
    item = items[s['source']]
    yield dict(
      setting=s['setting'],
      control_sha256=item['digest'],
      group=s['group'],
      branch=item['flux']['branch'],
      vehicle_mps=30.0,
      wind_from_behind_mps=80.0,
      axial_mps=-s['wind_mps'],
      exit_speed_mps=s['jet_mps'],
      exit_diameter_m=s['diameter_m'],
      exit_temperature_K=s['injection_K'],
      ambient_K=s['air_K'],
      ambient_Pa=s['reference_Pa'],
      **{
        p: s[p]
        for p in (
          'mass_kgps',
          'advective_impulse_N',
          'enthalpy_W',
          'handoff_error',
          'reaction_ratio',
          'lip_pressure_change_Pa',
          'one_way_cut_m',
          'stagnation_m',
        )
      },
      **{
        'ten_' + k: r[k]
        for k in (
          'x_min_m',
          'x_max_m',
          'outer_radius_m',
          'equivalent_diameter_m',
          'volume_m3',
          'return_volume_m3',
          'mass_kg',
          'exhaust_mass_kg',
          'return_exhaust_kg',
          'mean_temperature_K',
          'mean_pressure_Pa',
          'mean_mach',
          'mean_density_kgpm3',
          'open_front',
          'open_back',
          'open_wall',
        )
      },
      case_id=k,
      production_claim_allowed=False,
    )
  ####
####


def outputs(data):
  template = TEMPLATE.read_text(encoding='utf-8')
  if template.count(MARK) != 1 or template.count('/* RETURN_MESH */') != 1:
    raise ValueError('Missing gas data or geometry slot')
  ####
  mesh = TEMPLATE.with_name('coverage_return_mesh.js').read_text(encoding='utf-8').rstrip()
  payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
  cases = [r['summary'] for r in data['fields'].values()]
  return {
    PAGE: template.replace('/* RETURN_MESH */', mesh).replace(MARK, payload),
    OUTPUT / 'fields.csv': csv_text(cases),
    OUTPUT / 'regions.csv': csv_text(data['regions']),
    OUTPUT / 'vehicle.csv': csv_text(list(primary_results(data))),
    OUTPUT / 'stations.csv': csv_text(
      [
        dict(
          case_id=r['case_id'],
          source=r['source'],
          jet_mps=r['jet_mps'],
          wind_mps=r['wind_mps'],
          injection_K=r['injection_K'],
          cells_per_diameter=r['cells_per_diameter'],
          effective_re=r['effective_re'],
          stagnation_D=r['stagnation_D'],
          station_test=r['station_test'],
          production_claim_allowed=False,
        )
        for r in cases
        if r['kind'] != 'external'
      ]
    ),
  }
####


def compare(data, solved):
  if set(data['fields']) != solved.keys():
    raise ValueError('The resolved gas archive and the input set differ')
  ####
  for key, (z, c) in solved.items():
    field = data['fields'][key]
    for name, values in [('state', z), ('fraction', c)]:
      stored = decode(field[name])
      if values.shape != stored.shape or not np.allclose(values, stored, atol=1.0e-7, rtol=1.0e-7):
        raise ValueError(f'Check the gas {name} in {key}')
      ####
    ####
  ####
####


def main(argv=None):
  parser = argparse.ArgumentParser(description=__doc__)
  action = parser.add_mutually_exclusive_group()
  action.add_argument('--check', action='store_true', help='Check the stored results, then solve the gas study again')
  action.add_argument(
    '--replay', action='store_true', help='Rebuild every balance, geometry and comparison from retained fields'
  )
  args = parser.parse_args(argv)
  sources = inputs()
  base = reference()
  if args.replay or args.check:
    saved = read_archive()
    arrays = {k: (decode(rec['state']), decode(rec['fraction'])) for k, rec in saved['fields'].items()}
    data = assemble(sources, base, arrays)
    for path, content in outputs(data).items():
      if path.read_text(encoding='utf-8') != content:
        raise ValueError('Stale gas return result in ' + path.name)
      ####
    ####
    if args.check:
      compare(data, compute(sources, base))
    ####
  else:
    data = assemble(sources, base, compute(sources, base))
    OUTPUT.mkdir(exist_ok=True)
    for path, content in outputs(data).items():
      path.write_text(content, encoding='utf-8', newline='\n')
    ####
  ####
  selected = [r for r in data['regions'] if r['occupied']]
  opened = sum(r['open_back'] or r['open_wall'] or r['open_front'] for r in selected)
  print(f'{len(data["fields"])} gas fields, {len(selected)} nonempty regions, {opened} cut by a boundary.')
  return 0
####


if __name__ == '__main__':
  raise SystemExit(main())
####
