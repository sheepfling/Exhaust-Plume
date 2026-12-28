"""Continue a zero-relaxation pressure history beyond its original safety limits."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from math import isclose, isfinite

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import _equations, _integrate
from scripts import validate_pressure_relaxation as parent
from scripts.coverage_full import _round
from scripts.coverage_matrix import csv_text
from scripts.digitize_nasa_tm_84521_series import _save

BASE = parent.BASE.with_name('cell_limit_tm84521_v1')
PROTOCOL = BASE/'protocol.json'
COMPARISON = BASE/'comparison.json'
TABLE = BASE/'trials.csv'
CELLS = BASE/'cycles.csv'


def specification():
  raw = PROTOCOL.read_bytes()
  p = json.loads(raw)
  spec = parent.specification()
  if (p['schema'] != 'cell-limit-tm-84521-v1' or p['production_claim_allowed'] is not False
      or p['parent_sha256'] != spec[0]['digest'] or p['rings'] != spec[0]['rings']
      or (p['design_mach'], p['beta'], p['radial_relaxation']) != (2, 1.85, 0.)
      or (p['original_cells'], p['extended_cells']) != (64, 256)
      or (p['original_steps'], p['extended_steps']) != (75000, 300000)):
    raise ValueError('Changed cell-limit comparison')
  ####
  return dict(p, digest=sha256(raw).hexdigest()), spec
####


def jobs(spec):
  p, settings = spec
  found = []
  for survey, source, label, cfg, plan, _ in parent.jobs(settings):
    if parent.radial._key(survey) != (p['design_mach'], p['beta']) or cfg.march.radial_relaxation != p['radial_relaxation']:
      continue
    ####
    before = cfg.model_dump()
    m = before['march']
    if m['max_cells'] != p['original_cells'] or m['max_steps'] != p['original_steps']:
      raise ValueError('Changed original safety limits')
    ####
    m.update(max_cells=p['extended_cells'], max_steps=p['extended_steps'])
    continued = type(cfg).model_validate(before)
    if continued.model_dump() != before:
      raise ValueError('Change only the cell and step limits')
    ####
    found.append(cfg.march.rings)
    yield source, label, plan, cfg, continued
  ####
  if found != p['rings']:
    raise ValueError('Incomplete zero-relaxation pair')
  ####
####


def _fingerprint(sections, count):
  """Compare all original disks bit for bit in the same process, including the last one."""
  if not 0 < count <= len(sections.x_m):
    raise ValueError('Missing accepted stations')
  ####
  digest = sha256()
  for name, array in vars(sections).items():
    data = np.ascontiguousarray(array[:count], dtype='<f8')
    digest.update(f'{name} {data.shape}'.encode())
    digest.update(data.data)
  ####
  return digest.digest()
####


def _trial(job, cfg, previous_count=None):
  source, label, plan, *_ = job
  result, core = parent.trials.pressure(cfg, plan)
  row = parent.mixed.pressure_row(source, label, cfg, result, plan)
  if core is None or core.sections is None or not core.cells:
    raise ValueError('Missing zero-relaxation pressure history')
  ####
  count = len(core.x_m)
  d = core.source.diameter_m
  if not isclose(d, 1., rel_tol=1.e-12):
    raise ValueError('Incorrect survey scale')
  ####
  rhs, _ = _equations(cfg, core.source)
  x = np.array([0., *(c.end_x_m/d for c in core.cells)])
  path = _integrate(rhs, x, np.zeros(4))[0]
  cycles = [dict(index=c.index, start_station=c.start_station, end_station=c.end_station,
                 reference_end_D=c.end_x_m/d, path_D=float(path[c.index]),
                 minimum_p_over_pa=c.minimum_pressure_Pa/cfg.ambient_pressure_Pa,
                 maximum_p_over_pa=c.maximum_pressure_Pa/cfg.ambient_pressure_Pa,
                 peak=c.peak_departure_ratio, weak_count=c.weak_count,
                 outlet_mass_kgps=c.outlet_mass_flow_kgps, outlet_thrust_N=c.outlet_axial_thrust_N,
                 outlet_energy_W=c.outlet_energy_flow_W, outlet_total_Pa=c.outlet_total_pressure_Pa)
            for c in core.cells]
  diagnostic = row['stop'] == parent.trials.DECAY and row['caution'] is False
  run = dict(row=row, stations=count, cycles=cycles, cell_limit=cfg.march.max_cells,
             step_limit=cfg.march.max_steps, decay_D=cycles[-1]['path_D'] if diagnostic else None)
  return run, _fingerprint(core.sections, count if previous_count is None else previous_count)
####


def _verify_run(run, cfg):
  row, cycles = run['row'], run['cycles']
  last = run['stations']-1
  if (row['input_sha256'] != canonical_digest(cfg) or row['production_allowed'] != 'no'
      or row['rings'] != cfg.march.rings or not 0 < last <= run['step_limit'] == cfg.march.max_steps
      or not 0 < len(cycles) == row['completed_cycles'] <= run['cell_limit'] == cfg.march.max_cells):
    raise ValueError('Changed pressure trial')
  ####
  weak = station = 0
  x = arc = 0.
  for i, cycle in enumerate(cycles, 1):
    peak = max(abs(cycle['minimum_p_over_pa']-1.), abs(cycle['maximum_p_over_pa']-1.))
    weak = weak+1 if peak <= cfg.march.pressure_tolerance else 0
    if (not all(map(isfinite, cycle.values())) or i != cycle['index']
        or not station == cycle['start_station'] < cycle['end_station'] <= last
        or not arc < cycle['path_D'] <= cycle['reference_end_D'] or not x < cycle['reference_end_D']
        or not 0. < cycle['minimum_p_over_pa'] <= cycle['maximum_p_over_pa']
        or not isclose(peak, cycle['peak'], abs_tol=1.e-14) or weak != cycle['weak_count']
        or (weak >= cfg.march.persistence_cells and i != len(cycles))):
      raise ValueError('Invalid cycle or handoff')
    ####
    station, x, arc = cycle['end_station'], cycle['reference_end_D'], cycle['path_D']
  ####
  decay = row['stop'] == parent.trials.DECAY
  if ((row['stop'] == 'max-cell-limit' and (len(cycles) != run['cell_limit'] or station != last))
      or (row['stop'] == 'step-limit' and last != run['step_limit'])
      or decay != (weak == cfg.march.persistence_cells)
      or decay != (row['still_decay_m'] is not None)
      or (decay and (station != last or not isclose(arc, row['still_decay_m'], rel_tol=1.e-6)))
      or run['decay_D'] != (arc if decay and row['caution'] is False else None)):
    raise ValueError('A safety limit cannot establish pressure decay')
  ####
####


def _verify(job, before, after):
  _verify_run(before, job[3])
  _verify_run(after, job[4])
  count = len(before['cycles'])
  if (after['stations'] < before['stations'] or len(after['cycles']) < count
      or (before['row']['stop'] not in ('max-cell-limit', 'step-limit')
          and (before['row']['stop'] != after['row']['stop'] or before['stations'] != after['stations']))):
    raise ValueError('Changed original stopping event')
  ####
  for first, more in zip(before['cycles'], after['cycles'][:count], strict=True):
    # The mapping to path length uses adaptive integration to a different endpoint.
    if (any(v != more[k] for k, v in first.items() if k != 'path_D')
        or not isclose(first['path_D'], more['path_D'], rel_tol=1.e-8)):
      raise ValueError('Changed original cycle')
    ####
  ####
####


def compute(job):
  before, digest = _trial(job, job[3])
  after, prefix = _trial(job, job[4], before['stations'])
  if prefix != digest:
    raise ValueError('Changed original gas or geometry')
  ####
  _verify(job, before, after)
  return dict(original=before, extended=after, identical_stations=before['stations'])
####



def assemble(spec, cases, results):
  if cases != list(jobs(spec)):
    raise ValueError('Missing cell-limit grid')
  ####
  with parent.TABLE.open(encoding='utf-8') as f:
    original = {r['input_sha256']: r for r in csv.DictReader(f)}
  ####
  records, history, pairs = [], [], []
  for job, pair in zip(cases, results, strict=True):
    before, after = pair['original'], pair['extended']
    _verify(job, before, after)
    ref = original[before['row']['input_sha256']]
    if (pair['identical_stations'] != before['stations']
        or any(ref[k] != (str(v) if v is not None else '') for k, v in before['row'].items())):
      raise ValueError('Changed original pressure control')
    ####
    for key in ('original', 'extended'):
      run = pair[key]
      row = run['row']
      records.append(dict(limit=key, cell_limit=run['cell_limit'], step_limit=run['step_limit'],
                          stations=run['stations'], identical_stations=pair['identical_stations'],
                          relaxation=job[3].march.radial_relaxation, decay_D=run['decay_D'], **row))
    ####
    first = len(before['cycles'])
    history.extend(dict(source_id=job[0].case_id, trial=job[1], rings=job[3].march.rings, original=cycle['index'] <= first,
                        **cycle, production_allowed='no') for cycle in after['cycles'])
    pairs.append(pair)
  ####
  files = {TABLE: csv_text(_round(records)), CELLS: csv_text(_round(history))}
  study = dict(protocol_sha256=spec[0]['digest'], reference_sha256=sha256(parent.TABLE.read_bytes()).hexdigest(),
               sha256={p.name: sha256(v.encode()).hexdigest() for p, v in files.items()},
               pairs=pairs, production_claim_allowed=False)
  files[COMPARISON] = json.dumps(_round(study), allow_nan=False, separators=(',', ':'))+'\n'
  return files
####


def build():
  spec = specification()
  cases = list(jobs(spec))
  return assemble(spec, cases, map(compute, cases))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, data in build().items():
    _save(path, data, args.check)
    print('Checked', path.name)
  ####
####


if __name__ == '__main__':
  main()
####
