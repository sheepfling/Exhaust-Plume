"""Repeat the mixed inlet checks on the other eight gas and temperature settings.

Keep the original 800 K, gamma=1.4 study intact. Match the gas, exit and
air in the standard survey separately for each additional comparison.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from itertools import chain
import json
from math import sqrt
import os

from exhaust_plume.models.plume.full_source import discharge
from scripts import coverage_gas as gas, coverage_mixed as mixed, mixed_trials as trials
from scripts.coverage_matrix import csv_text

DIR = trials.DIR.parent/'mixed_supplies_v1'
TEMPERATURES = DIR.parent/'mixed_temperatures_v1'
PROTOCOL = DIR/'protocol.json'
THERMAL = TEMPERATURES/'protocol.json'
TABLE = DIR/'trials.csv'
REGIONS = DIR/'regions.csv'
HANDOFFS = DIR/'handoffs.csv'
LIMITS = DIR/'mixing_limits.csv'


def specifications(*, thermal=False):
  protocol = json.loads((THERMAL if thermal else PROTOCOL).read_bytes())
  if thermal and protocol['selection_sha256'] != sha256(PROTOCOL.read_bytes()).hexdigest():
    raise ValueError('Changed 800 K selection')
  ####
  plan = trials.protocol()
  if plan['digest'] != protocol['numerics_sha256']:
    raise ValueError('Changed mixed-flow controls')
  ####
  return protocol, plan
####


def launches(spec):
  protocol, plan = spec
  group = plan['atlas']
  lo, hi = group['ratio']
  for supply in protocol['supplies']:
    gamma, temperature = supply['gamma'], supply['temperature_K']
    if gamma not in gas.GAMMAS or temperature not in gas.TEMPERATURES:
      raise ValueError('Invalid supply')
    ####
    names = set()
    for suite, height, reference in gas.anchor_cases():
      config = gas.gas_case(reference, gamma, temperature)
      if (config.total_pressure_Pa != group['reservoir_Pa'] or config.geometry.throat.area_m2 != group['throat_m2']
          or config.march.rings != 64 or config.wind_speed):
        raise ValueError('Unexpected reference control')
      ####
      if config.ambient_knudsen is None or config.ambient_knudsen > config.knudsen_limit:
        continue
      ####
      e = discharge(config)
      ratio = e.pressure_Pa/config.ambient_pressure_Pa
      if (e.branch == 'supersonic' and lo <= ratio <= hi
          and (abs(ratio-1.) > 1.e-10 or config.lip_slope)):
        key = f'{reference.case_id}-g{gamma:g}-t{temperature:g}'
        names.add(key)
        cfg = config.model_copy(update={'case_id': key})
        yield suite, height, cfg, max(1, round(sqrt(e.mach**2-1.))), plan
      ####
    ####
    if len(names) != supply['launches']:
      raise ValueError('Unexpected number of mixed-flow launches')
    ####
  ####
####



def field_path(gamma, temperature):
  folder = DIR if temperature == 800. else TEMPERATURES
  return folder/f'fields_g{gamma:g}_t{temperature:g}.json'
####


def supply_config(gamma, temperature):
  specs, _ = specifications(thermal=temperature != 800.)
  return next((q for q in specs['supplies'] if (q['gamma'], q['temperature_K']) == (gamma, temperature)), None)
####


def _guide_ids(config, originals):
  """Use the main guide identifier even when the gas study has its own case name."""
  anchor, label = config.case_id.rsplit('-g', 1)
  result = {}
  for speed, suffix in gas.WINDS:
    raw = config.model_dump(mode='json')
    raw['wind_mps'] = [0., speed, 0.]
    result[str(int(speed))] = originals.get(gas._key(raw), anchor+'-'+suffix+'-g'+label)
  ####
  return result
####


def _fingerprints(config):
  """Compare physical inputs even when there is no pressure field to re-open."""
  return {str(int(w)): mixed.canonical_digest(gas._key(trials.wind_case(config, w).model_dump(mode='json')))
          for w, _ in gas.WINDS}
####


def pack(job, batch, originals, rows, regions, handoffs):
  src = job[2]
  guide = _guide_ids(src, originals)
  pieces, faces = [], []
  study = mixed.pack(job, batch, rows, pieces, faces)
  for records, target in ((pieces, regions), (faces, handoffs)):
    for row in records:
      row['reference_id'] = guide[str(int(row['wind_mps']))]
      target.append(row)
    ####
  ####
  study['guide_ids'] = guide
  study['physical_inputs'] = _fingerprints(src)
  for speed, field in study['fields'].items():
    field['guide_id'] = guide[str(speed)]
  ####
  return study
####


def _encode(supply, studies, plan):
  if (len(studies) != supply['launches']
      or len({i for v in studies.values() for i in v['guide_ids'].values()}) != 2*len(studies)):
    raise ValueError('Unexpected set of mixed nozzle settings')
  ####
  spec = PROTOCOL if supply['temperature_K'] == 800. else THERMAL
  data = dict(protocol_sha256=plan['digest'], supply_sha256=sha256(spec.read_bytes()).hexdigest(),
              supply=supply, launches=studies, counts=Counter(s['status'] for s in studies.values()),
              production_claim_allowed=False)
  return json.dumps(data, separators=(',', ':'), allow_nan=False)+'\n'
####


def assemble(spec, jobs, batches):
  protocol, plan = spec
  originals = gas._references()
  tables = {TABLE: [], REGIONS: [], HANDOFFS: [], LIMITS: []}
  groups: dict = {}
  for job, batch in zip(jobs, batches, strict=True):
    cfg = job[2]
    group = groups.setdefault((cfg.gas.gamma, cfg.total_temperature_K), {})
    if cfg.case_id in group:
      raise ValueError('Repeated supply calculation')
    ####
    group[cfg.case_id] = pack(job, batch, originals, tables[TABLE], tables[REGIONS], tables[HANDOFFS])
    tables[LIMITS].extend(mixed.limit_rows(batch))
  ####
  if len(groups) != len(protocol['supplies']) or len(tables[TABLE]) != 10*sum(len(rows) for rows in groups.values()):
    raise ValueError('Incomplete additional pressure sweep')
  ####
  folder = DIR if protocol['id'] == 'mixed-supplies-v1' else TEMPERATURES
  output = {folder/file.name: csv_text(records) for file, records in tables.items()}
  for supply in protocol['supplies']:
    key = (supply['gamma'], supply['temperature_K'])
    output[field_path(*key)] = _encode(supply, groups[key], plan)
  ####
  return output
####


def read_study(gamma, temperature):
  supply = supply_config(gamma, temperature)
  if not supply:
    raise ValueError('Unsupported mixed supply')
  ####
  data = json.loads(field_path(gamma, temperature).read_bytes())
  controls, plan = specifications(thermal=temperature != 800.)
  records = data['launches']
  if data != json.loads(_encode(supply, records, plan)):
    raise ValueError('Changed supply coverage or pressure controls')
  ####
  originals = gas._references()
  for _, _, source, scale, _ in launches((dict(controls, supplies=[supply]), plan)):
    study = records[source.case_id]
    names = _guide_ids(source, originals)
    if study['guide_ids'] != names or study.get('physical_inputs') != _fingerprints(source):
      raise ValueError('Unmatched pressure references')
    ####
    mixed.check_launch(study, source, scale, plan, names)
  ####
  return data
####


def supplemental(*, thermal=False):
  specs, _ = specifications(thermal=thermal)
  for supply in specs['supplies']:
    data = read_study(supply['gamma'], supply['temperature_K'])
    yield from data['launches'].items()
  ####
####


def _same_launch(job):
  """Require the same nozzle, gases and ambient conditions at each reservoir temperature."""
  _, _, source, scale, _ = job
  e = discharge(source)
  data = source.model_dump(exclude={'case_id', 'total_temperature_K'})
  return source.case_id.rsplit('-g', 1)[0], data, e.mach, e.pressure_Pa/source.ambient_pressure_Pa, scale
####


def families(spec):
  """Group temperature pairs and verify selection against the original 800 K source."""
  p, plan = spec
  for gamma in gas.GAMMAS:
    groups = []
    for temperature in gas.TEMPERATURES:
      if (gamma, temperature) == (1.4, 800.):
        sequence = mixed.launches(plan)
      else:
        supply = supply_config(gamma, temperature)
        if not supply or (temperature != 800. and supply not in p['supplies']):
          raise ValueError('Missing thermal control')
        ####
        sequence = launches((dict(p, supplies=[supply]), plan))
      ####
      groups.append(sequence)
    ####
    for cold, control, hot in zip(*groups, strict=True):
      if not _same_launch(cold) == _same_launch(control) == _same_launch(hot):
        raise ValueError('Selection changes with reservoir temperature')
      ####
      yield cold, control, hot
    ####
  ####
####


def evaluate_family(jobs):
  """Execute each trial at every temperature, sharing only the nondimensional steady solve."""
  pressure = [{} for _ in jobs]
  fields: list[tuple | None] = [None for _ in jobs]
  sequences = [trials.cases(job[2], job[4]['atlas'], job[3]) for job in jobs]
  for batch in zip(*sequences, strict=True):
    for i, (name, cfg) in enumerate(batch):
      plan = jobs[i][4]
      response, core = trials.pressure(cfg, plan)
      pressure[i][name] = response
      if name == 'radial-'+str(plan['atlas']['field_rings']):
        fields[i] = cfg, core
      ####
    ####
  ####
  return [mixed.materialize(job, results, kept)
          for job, results, kept in zip(jobs, pressure, fields, strict=True)]
####


def build(*, thermal=False):
  spec = specifications(thermal=thermal)
  if thermal:
    groups = [(cold, hot) for cold, _, hot in families(spec)]
  else:
    groups = [(job,) for job in launches(spec)]
  ####
  jobs = list(chain.from_iterable(groups))
  workers = min(8, max(1, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    return assemble(spec, jobs, chain.from_iterable(map(evaluate_family, groups)))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(spec, jobs, chain.from_iterable(pool.map(evaluate_family, groups)))
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  parser.add_argument('--temperatures', action='store_true', help='Run the six 500 K and 1500 K series together')
  args = parser.parse_args()
  for file, content in build(thermal=args.temperatures).items():
    if args.check:
      if content != file.read_text(encoding='utf-8'):
        raise ValueError('Stale plume gas comparison at '+file.name)
      ####
    else:
      file.write_text(content, encoding='utf-8')
    ####
  ####
  print('Verified the additional gas calculations.')
####


if __name__ == '__main__':
  main()
####
