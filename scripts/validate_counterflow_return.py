"""Rebuild or replay the cold counterflow fields and their measured comparisons."""

from __future__ import annotations

import argparse
import base64
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import fmean, median

import numpy as np

from scripts.counterflow_return import ColdField, ReturnGrid, conditioned, continuation
from scripts.coverage_matrix import COVERAGE, csv_text

SOURCE = COVERAGE.parent/'validation/supplements'
OUTPUT = SOURCE/'opposed_return_v1'
PAGE = COVERAGE/'return_flow.html'
TEMPLATE = Path(__file__).with_name('coverage_return_flow.html')
INPUTS = {
  'bernero_counterflow_v1/lda.csv': '5ac95abd906089247fb98ece55022603442bbae9763c1498f1a11037c164dca4',
  'tsunoda_counterflow_v1/readings.csv': '83e8342098a18acde93035346e76aae97165fa7ed83ae606340ecb9fd915d28f',
  'takei_width_v1/readings.csv': '2eaa0679e989ba2793b54a8adf4a787b2645f6db87febd0bb2b4c27e957a29fb',
}
LEVELS = (.5, .2, .1, .05, .01)
INSTRUMENTED = (2.4, 3.4, 5.5, 7.8, 2.9, 5.1)
GRIDS = ((8, 1), (16, 1), (8, 2))
SCHMIDT = (.7, .5, 1.)


def _read(name):
  path = SOURCE/name
  if sha256(path.read_bytes()).hexdigest() != INPUTS[name]:
    raise ValueError('Recheck the cold measurements in '+name)
  ####
  with path.open(encoding='utf-8', newline='') as stream:
    return list(csv.DictReader(stream))
  ####
####


def observations():
  lda, axis, width = map(_read, INPUTS)
  rows = []

  def add(kind, r, symbol, observed, *, x=None, station=None):
    rows.append(dict(signal=kind, marker=symbol, ratio=float(r['jet_over_wind']), x_D=x, observed=observed,
                     measured_zero_D=station))
  ####

  for r in lda:
    add('penetration', r, r['panel']+'-'+r['path'], float(r['penetration_D']))
  ####
  for r in axis:
    scale = float(r['jet_over_wind']) if r['signal'] == 'velocity' else 1.
    add(r['signal'], r, r['page']+'-'+r['stroke'], float(r['observed'])/scale,
        x=float(r['x_D']), station=float(r['observed_zero_D']))
  ####
  for r in width:
    if float(r['dye_fraction']) != .2:
      raise ValueError('Takei contour level changed')
    ####
    kind = 'width' if r['labelled'] == 'True' else 'inferred'
    add(kind, r, r['panel'], float(r['diameter_D']), x=float(r['x_D']), station=float(r['observed_zero_D']))
  ####
  if len(rows) != 427 or {r['ratio'] for r in rows if r['signal'] != 'penetration'} != set(INSTRUMENTED):
    raise ValueError('Cold measurement coverage changed')
  ####
  return rows
####


def measured_target(ratio, rows):
  """Interpolate only the Bernero penetration markers. No profiles enter the solve."""
  samples = {}
  for r in rows:
    if r['signal'] == 'penetration':
      samples.setdefault(r['ratio'], []).append(r['observed'])
    ####
  ####
  speeds = sorted(samples)
  if not speeds[0] <= ratio <= speeds[-1]:
    raise ValueError('No extrapolation outside the penetration data')
  ####
  return float(np.interp(ratio, speeds, [median(samples[s]) for s in speeds]))
####


def _ratios(rows):
  return list(dict.fromkeys([*INSTRUMENTED, *(r['ratio'] for r in rows)]))
####


def _name(grid, kind):
  return f'{grid.ratio:g}/{grid.cells}/{grid.extent:g}/{kind}'
####


def fields(ratio, rows):
  """Solve a baseline and the preselected transport and mesh comparisons."""
  base = ReturnGrid(ratio)
  states = {}
  for re, state in continuation(base):
    states[re] = state
    yield base, str(re), re, state
  ####
  if ratio not in INSTRUMENTED:
    return
  ####
  for n, extent in GRIDS:
    if n == 8 and extent == 1:
      grid, anchors = base, states
    else:
      grid = ReturnGrid(ratio, n, extent=extent)
      anchors = {}
      for re in (32, 64):
        anchors[re] = grid.solve(re, grid.seed(base, states[re]))
        yield grid, str(re), re, anchors[re]
      ####
    ####
    re, state = conditioned(grid, measured_target(ratio, rows), anchors[32], anchors[64])
    yield grid, 'linked', re, state
  ####
####


def _pack(values):
  """Lossless little-endian doubles. The HTML viewer uses the same cell assignments."""
  return base64.b64encode(np.asarray(values, dtype='<f8').tobytes()).decode('ascii')
####


def _unpack(code, shape):
  return np.frombuffer(base64.b64decode(code, validate=True), dtype='<f8').reshape(shape)
####


def _pack_flow(grid, state, re, kind):
  u, v, p = grid.unpack(state)
  return dict(ratio=grid.ratio, resolution=grid.cells, extent=grid.extent, treatment=kind, re=re,
              x=grid.x.tolist(), r=grid.r.tolist(), lip=grid.lip, nozzle=grid.nozzle,
              axial=_pack(u), radial=_pack(v), pressure=_pack(np.nan_to_num(p)), tracers={})
####


def unpack_flow(source):
  grid = ReturnGrid(source['ratio'], source['resolution'], extent=source['extent'])
  u = _unpack(source['axial'], grid.u.shape)
  v = _unpack(source['radial'], grid.v.shape)
  p = _unpack(source['pressure'], grid.p.shape)
  state = np.r_[u[grid.u >= 0], v[grid.v >= 0], p[grid.fluid]]
  return grid, source['treatment'], source['re'], state
####


def measured_errors(field, group, members):
  """Use the stations on the original measurement axes, without rescaling to the predicted zero."""
  for r in members:
    signal = r['signal']
    if signal == 'penetration':
      if group['treatment'] == 'linked' or group['resolution'] != 8 or group['extent'] != 1:
        continue
      ####
      value = field.zero
    elif signal in ('width', 'inferred'):
      value = field.width(r['x_D'])
    else:
      value = field.value(signal, r['x_D'])
    ####
    delta = value-r['observed']
    error = delta/r['observed'] if signal in ('penetration', 'width', 'inferred') else delta
    yield {**group, **r, 'calculated': value, 'residual': delta, 'error': error}
  ####
####


def _summary(comparisons):
  groups = {}
  keys = ('treatment', 'resolution', 'extent', 'schmidt', 'signal')
  for row in comparisons:
    groups.setdefault(tuple(row[k] for k in keys), []).append(row)
  ####
  for params, rows in groups.items():
    errors = [r['error'] for r in rows]
    yield dict(zip(keys, params, strict=True), samples=len(errors), mean_error=fmean(errors),
               mean_absolute=fmean(map(abs, errors)), median_absolute=median(map(abs, errors)),
               high=sum(e > 0. for e in errors), zero_values=sum(r['calculated'] == 0. for r in rows),
               production_claim_allowed=False)
  ####
####


def _assemble(rows, series, *, saved=None):
  cases, regions, comparisons = [], [], []
  packed = {}
  for grid, kind, re, state in series:
    key = _name(grid, kind)
    if key in packed or key != _name(grid, 'linked' if kind == 'linked' else str(int(re))):
      raise ValueError('Duplicate or inconsistent return field '+key)
    ####
    if kind != 'linked' and re != int(kind):
      raise ValueError('Effective transport mismatch')
    ####
    target = measured_target(grid.ratio, rows) if kind == 'linked' else None
    if target is not None and (not 32. < re < 64. or abs(grid.penetration(state)-target) >= 1.e-5):
      raise ValueError('Conditioned flow missed the input measurement')
    ####
    flow = _pack_flow(grid, state, re, kind)
    packed[key] = flow
    members = [r for r in rows if r['ratio'] == grid.ratio]
    for sc in SCHMIDT if kind in ('64', 'linked') else (.7,):
      if saved is None:
        field = grid.dye(state, re, sc)
      else:
        tracer = _unpack(saved[key]['tracers'][str(sc)], grid.p.shape)
        field = ColdField(grid, state, tracer[grid.fluid], re, sc)
      ####
      audit = field.audit()
      flow['tracers'][str(sc)] = _pack(np.nan_to_num(field.sections()[0]))
      group = dict(case_id=key+'/'+str(sc), ratio=grid.ratio, treatment=kind, resolution=grid.cells, extent=grid.extent,
                   effective_re=re, schmidt=sc, production_claim_allowed=False)
      cases.append(dict(group, prescribed_D=target, stagnation_D=field.zero, volumes=grid.volumes, **audit))
      regions.extend(dict(group, **field.volume(level)) for level in LEVELS)
      comparisons.extend(measured_errors(field, group, members))
    ####
  ####
  summary = list(_summary(comparisons))
  expected = set()
  for ratio in _ratios(rows):
    for n, extent in GRIDS if ratio in INSTRUMENTED else GRIDS[:1]:
      modes = ['32', '64']
      if (n, extent) == GRIDS[0]:
        modes.append('128')
      ####
      if ratio in INSTRUMENTED:
        modes.append('linked')
      ####
      expected.update(f'{ratio:g}/{n}/{extent}/{kind}' for kind in modes)
    ####
  ####
  if packed.keys() != expected or (len(cases), len(regions), len(comparisons)) != (187, 935, 9020):
    raise ValueError('Missing cold result or changed experiment plan')
  ####
  return dict(schema='counterflow-return-v1', production_claim_allowed=False, inputs=INPUTS, levels=list(LEVELS),
              ratios=_ratios(rows), observations=rows, cases=cases, regions=regions, summary=summary, fields=packed), comparisons
####


def compute():
  rows = observations()

  def series():
    for ratio in _ratios(rows):
      print(f'Computing opposing flow at speed ratio {ratio:g}', flush=True)
      yield from fields(ratio, rows)
    ####
  ####

  return _assemble(rows, series())
####


def outputs(data, comparisons):
  template = TEMPLATE.read_text(encoding='utf-8')
  if template.count('/* RETURN_FIELDS */') != 1:
    raise ValueError('Expected one cold data payload')
  ####
  payload = json.dumps(data, separators=(',', ':'), allow_nan=False)
  files = {PAGE: template.replace('/* RETURN_FIELDS */', payload), OUTPUT/'comparison.csv': csv_text(comparisons)}
  for name in ('cases', 'regions', 'summary'):
    files[OUTPUT/(name+'.csv')] = csv_text(data[name])
  ####
  return files
####


def saved_fields():
  text = PAGE.read_text(encoding='utf-8')
  return json.loads(text.split('id="returnFields">', 1)[1].split('</script>', 1)[0])['fields']
####


def replay(saved):
  """Recover every staggered value and repeat the balances and observation checks."""
  return _assemble(observations(), (unpack_flow(record) for record in saved.values()), saved=saved)
####


def _compare(old, new):
  if old.keys() != new.keys():
    raise ValueError('Regenerated fields and archive have different cases')
  ####
  for key, source in old.items():
    previous = unpack_flow(source)
    fresh = unpack_flow(new[key])
    if previous[1] != fresh[1] or abs(previous[2]-fresh[2]) > 1.e-6:
      raise ValueError('Different transport assumption at '+key)
    ####
    np.testing.assert_allclose(previous[3], fresh[3], atol=1.e-7, rtol=1.e-7, err_msg=key)
    old_tracers = source['tracers']
    new_tracers = new[key]['tracers']
    if old_tracers.keys() != new_tracers.keys():
      raise ValueError('Missing tracer setting at '+key)
    ####
    for sc in old_tracers:
      np.testing.assert_allclose(_unpack(old_tracers[sc], -1), _unpack(new_tracers[sc], -1),
                                 atol=1.e-8, rtol=1.e-7, err_msg=key)
    ####
  ####
####


def roadmap():
  """Report this water experiment separately from the gas operating counts."""
  mesh = json.loads((OUTPUT/'mesh_checks.json').read_text(encoding='utf-8'))
  if mesh['sha256'] != sha256(PAGE.read_bytes()).hexdigest() or mesh['production_claim_allowed'] is not False:
    raise ValueError('Repeat the mesh checks for the retained water fields')
  ####

  def table(name):
    with (OUTPUT/(name+'.csv')).open(encoding='utf-8', newline='') as source:
      rows = list(csv.DictReader(source))
    ####
    if not rows or any(r['production_claim_allowed'] != 'False' for r in rows):
      raise ValueError('Expected experimental cold return results')
    ####
    return rows
  ####

  cases, regions, summary = map(table, ('cases', 'regions', 'summary'))
  fields = {r['case_id'] for r in cases}
  if (len(fields) != len(cases) or fields != {r['case_id'] for r in regions} or len(cases) != mesh['fields']
      or len(regions) != mesh['regions'] or len(regions)*2 != mesh['meshes']
      or sum(any(r[k] == 'True' for k in ('open_back', 'open_side', 'open_front')) for r in regions) != mesh['open_regions']):
    raise ValueError('A water selection or its open boundary changed')
  ####
  values = {(r['treatment'], int(r['resolution']), r['signal']): r for r in summary
            if float(r['schmidt']) == .7 and float(r['extent']) == 1.}
  base = values['64', 8, 'penetration']
  fine = values['linked', 16, 'width']
  return [
    '#### Direct opposition in water', '',
    f"The [two-way comparison](coverage/return_flow.html) includes {len(cases)} dye fields and {len(regions)} selections.",
    f"Of these, {mesh['open_regions']} still cross a boundary. The [mesh test](validation/supplements/opposed_return_v1/mesh_checks.json)",
    f"checks {mesh['meshes']:,} full and half solids. The pressure calculation covers both flow directions.",
    'The [cold measurements](validation/supplements/opposed_return_v1/README.md) remain outside the gas counts.', '',
    f"At fixed effective Re = 64 the calculation overshoots {base['high']} of {base['samples']} measured stopping positions.",
    f"On the fine grid with a prescribed penetration, {fine['zero_values']} of {fine['samples']} labelled 20% contours vanish.",
    f"Mean absolute relative width error is {float(fine['mean_absolute']):.1%}. Keep the hot-gas return open under WP3-W.", '',
  ]
####


def main(argv=None):
  parser = argparse.ArgumentParser(description=__doc__)
  action = parser.add_mutually_exclusive_group()
  action.add_argument('--check', action='store_true', help='Solve all fields again and compare to the retained study')
  action.add_argument('--replay', action='store_true', help='Audit saved fields, measurements and files without another pressure solve')
  args = parser.parse_args(argv)
  if args.replay or args.check:
    saved = saved_fields()
    data, comparisons = replay(saved)
    for path, expected in outputs(data, comparisons).items():
      if path.read_text(encoding='utf-8') != expected:
        raise ValueError('Stale cold flow result in '+path.name)
      ####
    ####
    if args.check:
      live, _ = compute()
      _compare(saved, live['fields'])
    ####
  else:
    data, comparisons = compute()
    OUTPUT.mkdir(exist_ok=True)
    for path, content in outputs(data, comparisons).items():
      path.write_text(content, encoding='utf-8', newline='\n')
    ####
  ####
  print(f"{len(data['fields'])} pressure fields, {len(data['cases'])} dye fields, "
        f"{len(data['regions'])} regional inventories and {len(comparisons)} comparisons.")
  return 0
####


if __name__ == '__main__':
  raise SystemExit(main())
####
