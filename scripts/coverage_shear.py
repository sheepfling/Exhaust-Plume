"""How does the rate of air entrainment affect the size of each plume?

Hold the complete nozzle, ambient, wind, pressure solution, profile and
mixing grid fixed. Repeat the guide case as a control. The two other
rates are sensitivities from the cold round-jet checks. Neither is an
accepted replacement for the original plume or its pressure trials.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from io import StringIO
import json
from math import isfinite
import os
from statistics import median

from scipy.constants import g

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import SweepOverlapError, _couple
from exhaust_plume.models.plume.full_source import AlignedMixing, FullPlumeCase, PlumeMixing, discharge
from scripts.coverage_adjustment import MEASURES, audited_parts
from scripts.coverage_extent import _launch, eligible
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_resolution import LEVELS, METRICS
from scripts.coverage_shapes import guide, jobs

OUTPUT = COVERAGE/'shear_sensitivity_v1.csv'
DEFAULT = .06
TRIALS = (.07, .075)
HEAD = ('case_id', 'input_digest_sha256', 'route', 'complete_cells')
RESULTS = ('maximum_error_bound', 'shock_end_m', 'uniform_atmosphere_caution', 'low_temperature_caution')
FIELDS = (*MEASURES, 'volume_mean_pressure_Pa', 'volume_mean_mach', 'volume_mean_speed_mps', 'min_temperature_K')


def variant(case, shear):
  """Keep the physical source and the original pressure verification settings."""
  if shear not in TRIALS or case.mixing.shear_coefficient != DEFAULT:
    raise ValueError('Unexpected shear comparison')
  ####
  spec = case.model_dump()
  spec['case_id'] += f'-shear{round(1000*shear)}'
  spec['mixing']['shear_coefficient'] = shear
  return FullPlumeCase.model_validate(spec, strict=True)
####


def _measure(case, core):
  if discharge(case) != core.source:
    raise ValueError('Changed pressure launch at '+case.case_id)
  ####
  trial = dict(shear=case.mixing.shear_coefficient, trial_digest_sha256=canonical_digest(case))
  try:
    flow = _couple(case, core)
  except SweepOverlapError:
    return dict(trial, status='turn-withheld', regions=[])
  ####
  bound, parts = audited_parts(flow)
  vectors = _round([[part[k] for k in FIELDS] for part in parts])
  scale = case.ambient_gas.specific_gas_constant_JpkgK*case.ambient_temperature_K/g
  return dict(trial, status='measured', maximum_error_bound=bound, shock_end_m=_round(flow.shock_end_m),
              uniform_atmosphere_caution=max(vectors[0][:2]) > .1*scale,
              low_temperature_caution=vectors[0][-1] < 100., regions=vectors)
####


def _control(row):
  case = FullPlumeCase.model_validate_json(json.dumps(row['input']), strict=True)
  if (case.mixing.shear_coefficient != DEFAULT or type(case.mixing) is not PlumeMixing
      or not isinstance(case.profile, AlignedMixing) or not case.profile.local_limits or case.profile.nodes != 128
      or case.tail_stations != 1281 or case.march.rings != 64 or case.wind_speed != row['crosswind_mps']
      or row['status'] != 'modeled' or canonical_digest(case) != row['input_digest_sha256']):
    raise ValueError('Invalid shear control at '+row['case_id'])
  ####
  return case
####


def evaluate(group):
  """Share a pressure reference across identical sources, recheck every wind and measured quantity."""
  results = []
  core = previous = None
  for row in group:
    case = _control(row)
    key = (row['route'], row['train_status'], case.model_dump(exclude={'wind_mps', 'case_id'}))
    if core is None or key != previous:
      previous, core = key, _launch(case, row)
    ####
    control = _measure(case, core)
    if control['status'] != 'measured' or control['shock_end_m'] != row['shock_end_m']:
      raise ValueError('Unreproduced field at '+row['case_id'])
    ####
    trials = [_measure(variant(case, a), core) for a in TRIALS]
    results.append(dict(control=control, trials=trials, **{k: row[k] for k in HEAD}))
  ####
  return results
####


def _records(group, results):
  for row, result in zip(group, results, strict=True):
    name = row['case_id']
    control = result['control']
    original = [[v[METRICS.index(k)] for k in FIELDS] for v in row['regions']]
    if (any(result[k] != row[k] for k in HEAD) or control['trial_digest_sha256'] != row['input_digest_sha256']
        or control['shear'] != DEFAULT or control['regions'] != original
        or any(control[k] != row[k] for k in RESULTS[1:])):
      raise ValueError('Shear control differs from the guide at '+name)
    ####
    for shear, trial in zip(TRIALS, result['trials'], strict=True):
      if trial['shear'] != shear:
        raise ValueError('Unexpected shear at '+name)
      ####
      item = {k: row[k] for k in HEAD}
      item.update(shear=shear, trial_digest_sha256=trial['trial_digest_sha256'], status=trial['status'])
      item.update({k: trial.get(k) for k in RESULTS})
      if trial['status'] == 'measured':
        for level, values in zip(LEVELS, trial['regions'], strict=True):
          yield dict(item, at_least=level, **dict(zip(FIELDS, values, strict=True)))
        ####
      elif trial['status'] == 'turn-withheld' and not trial['regions']:
        yield dict(item, at_least=None, **dict.fromkeys(FIELDS))
      else:
        raise ValueError('Invalid alternative region status at '+name)
      ####
    ####
  ####
####


def assemble(groups, batches):
  return csv_text([row for group, batch in zip(groups, batches, strict=True) for row in _records(group, batch)])
####


def build(rows):
  groups = list(jobs(eligible(rows)))
  workers = max(1, min(3, int(os.getenv('PLUME_STUDY_WORKERS', '2'))))
  if workers == 1:
    return assemble(groups, map(evaluate, groups))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(groups, pool.map(evaluate, groups))
  ####
####


def _read(rows, reader):
  """Read one fixed-size comparison at a time in a documented source, wind and trial order."""
  result: dict[str, list] = {}
  for group in jobs(eligible(rows)):
    for row in group:
      name = row['case_id']
      if name in result:
        raise ValueError('Repeated source in shear comparison at '+name)
      ####
      case = _control(row)
      entries: list = []
      result[name] = entries
      source = {k: str(row[k]) if row[k] is not None else '' for k in HEAD}
      for shear in TRIALS:
        trial = variant(case, shear)
        expected = dict(source, shear=str(shear), trial_digest_sha256=canonical_digest(trial))
        first = next(reader)
        if any(first[k] != v for k, v in expected.items()):
          raise ValueError('Unexpected shear trial at '+name)
        ####
        if first['status'] == 'turn-withheld':
          if not case.wind_speed or any(first[k] for k in (*RESULTS, 'at_least', *FIELDS)):
            raise ValueError('Unsupported sweep result at '+name)
          ####
          entries.append(None)
          continue
        ####
        peak = float(first['maximum_error_bound'])
        shock = float(first['shock_end_m']) if first['shock_end_m'] else None
        if row['route'] == 'train':
          valid_end = shock is not None and 0. < shock < float(first['end_m'])
        else:
          valid_end = shock == row['shock_end_m']
        ####
        if first['status'] != 'measured' or not 0 < peak <= 1.e-7 or not valid_end:
          raise ValueError('Invalid gas audit or pressure endpoint at '+name)
        ####
        parts = []
        for i, level in enumerate(LEVELS):
          data = next(reader) if i else first
          if any(first[k] != data[k] for k in (*expected, 'status', *RESULTS)) or float(data['at_least']) != level:
            raise ValueError('Inconsistent shear observation at '+name)
          ####
          values = [float(data[k]) for k in FIELDS]
          if any(not isfinite(v) or v < 0. or (v == 0. and k != 'end_drift_m')
                 for k, v in zip(FIELDS, values, strict=True)):
            raise ValueError('Invalid region measurements at '+name)
          ####
          if values[4] > values[3] or values[4] < values[3]*level*(1.-1.e-6):
            raise ValueError('Invalid region masses at '+name)
          ####
          parts.append(values)
        ####
        ordered = [*parts[1:], parts[0]]
        for inner, outer in zip(ordered[:-1], ordered[1:], strict=True):
          if any(inner[j] > outer[j]*(1.+1.e-6) for j in range(5)):
            raise ValueError('Non-nested region in shear comparison at '+name)
          ####
        ####
        scale = case.ambient_gas.specific_gas_constant_JpkgK*case.ambient_temperature_K/g
        large = max(parts[0][:2]) > .1*scale
        cold = parts[0][-1] < 100.
        if (str(large), str(cold)) != (first['uniform_atmosphere_caution'], first['low_temperature_caution']):
          raise ValueError('Stale shear caution at '+name)
        ####
        entries.append([shock, large, cold, parts])
      ####
    ####
  ####
  if next(reader, None) is not None:
    raise ValueError('Extra records in shear comparison')
  ####
  return dict(columns=FIELDS, trials=TRIALS, cases=result)
####


def bind(rows, text):
  try:
    return _read(rows, csv.DictReader(StringIO(text)))
  except (KeyError, TypeError, StopIteration) as exc:
    raise ValueError('Invalid or truncated shear comparison') from exc
  ####
####


def summary(rows, study):
  result = [
    '#### How much does the rate of air intake matter?', '',
    'Change only the shear coefficient from 0.060. The reference pressure march stays fixed.',
    'Its distance along the mixed plume may change. The [rate comparison](coverage/round_jets.html)',
    'shows why mass flow and velocity support different choices. This test measures sensitivity.',
    'It cannot establish error bounds or calibrate hot jets.', '',
    'Each change is the median of paired changes at the original operating points. '
    'The [full comparison](coverage/shear_sensitivity_v1.csv) includes all five regions and withheld turns.', '',
    '| Air | Coefficient | Pairs | Withheld | Whole path | Whole width | ≥ 10% path | ≥ 10% width | ≥ 10% volume |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  for wind in (False, True):
    group = [r for r in eligible(rows) if bool(r['crosswind_mps']) == wind]
    if not group:
      continue
    ####
    for i, shear in enumerate(TRIALS):
      pairs = [(r, v[3]) for r in group if (v := study['cases'][r['case_id']][i])]
      changes = []
      for cut, col in [(0, 0), (0, 1), (2, 0), (2, 1), (2, 2)]:
        source = METRICS.index(FIELDS[col])
        changes.append(f'{median(v[cut][col]/r["regions"][cut][source]-1. for r, v in pairs):+.2%}' if pairs else '—')
      ####
      label = 'Wind' if wind else 'Still'
      result.append(f'| {label} | {shear:.3f} | {len(pairs):,} | {len(group)-len(pairs):,} | '+' | '.join(changes)+' |')
    ####
  ####
  return [*result, '']
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  rows = guide()
  text = build(rows)
  study = bind(rows, text)
  if args.check:
    if text != OUTPUT.read_text(encoding='utf-8'):
      raise ValueError('Stale shear comparison')
    ####
  else:
    OUTPUT.write_text(text, encoding='utf-8')
  ####
  print('\n'.join(summary(rows, study)))
####


if __name__ == '__main__':
  main()
####
