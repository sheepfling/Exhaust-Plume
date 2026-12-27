"""How much does the bulk pressure adjustment change estimated plume dimensions?

Apply the bulk law at the same discharge as every resolved train. For
grid-dependent pressure launches, compare the existing bulk estimate with
the 64-ring trial only if that trial reaches decay. Neither a successful
single trial nor the sensitivity check upgrades the original solution.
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

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import CoreFlow, _bulk, solve_core
from exhaust_plume.models.plume.full_plume import SweepOverlapError, _couple
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.models.shock_train.annular import AnnularStop
from exhaust_plume.products._visual_full import _last_extrema, inventory_rows
from exhaust_plume.products.plume_cells import cell_balances
from exhaust_plume.products.plume_gas import audit_gas
from exhaust_plume.products.plume_inventory import spatial_inventory
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_resolution import LEVELS, METRICS
from scripts.coverage_shapes import guide, jobs

OUTPUT = COVERAGE/'pressure_adjustment_v1.csv'
MEASURES = ('end_m', 'maximum_diameter_m', 'volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'end_x_m', 'end_drift_m',
            'volume_mean_temperature_K', 'max_pressure_Pa', 'max_mach', 'max_speed_mps', 'volume_mean_density_kgpm3')
DECAY = AnnularStop.DECAY.value


def eligible(rows):
  return [r for r in rows if r['route'] == 'train' or r['train_status'] == 'grid-disagreement']
####


def _alternative(case, route):
  source = discharge(case)
  if route == 'train':
    sections, fade = _bulk(case, source)
    return CoreFlow(source, 'bulk', 'sensitivity-only', sections, fade_start_m=fade)
  ####
  return solve_core(case.model_copy(update={'verification_rings': ()}), source)
####


def _sample(case, core):
  try:
    flow = _couple(case, core)
  except SweepOverlapError:
    return None
  ####
  peak, parts = audited_parts(flow)
  return peak, _round([[p[k] for k in MEASURES] for p in parts])
####


def audited_parts(flow):
  """Check termination, local gas, fluxes and ordered regions on any complete mixing trajectory."""
  case, core = flow.case, flow.core
  limits = _last_extrema(flow)
  if (not flow.end_m or limits is None
      or limits['max_relative_speed_mps'] > case.extent.relative_speed_mps+1.e-8
      or limits['max_temperature_difference_K'] > case.extent.temperature_difference_K+1.e-8
      or limits['max_exhaust_fraction'] > case.extent.exhaust_fraction+1.e-10):
    raise ValueError('Unfinished alternative field at '+case.case_id)
  ####
  audit = audit_gas(flow)
  audit.pop('occupied_states')
  faces = cell_balances(flow)
  errors = [v for face in faces for k, v in face.items() if k.startswith('relative_')]
  peak = max(flow.audit.maximum_error, *audit.values(), *errors, 1.e-11)
  if len(faces) != len(core.cells) or not isfinite(peak) or peak > 1.e-7:
    raise ValueError('Balance or state check failed at '+case.case_id)
  ####
  record = dict(case_id=case.case_id, source_digest_sha256=canonical_digest(case), route=core.route,
                stop=flow.stop, inventory=spatial_inventory(flow).regions)
  parts = [p for p in inventory_rows(record) if p['part'] in ('minimum', 'retained')]
  if tuple(p['at_least'] or 0. for p in parts) != LEVELS:
    raise ValueError('Missing alternative regions at '+case.case_id)
  ####
  return _round(peak), parts
####


def evaluate(group):
  """Compare alternatives on a fixed mixing grid and reuse the launch only across winds."""
  results = []
  core = reference = None
  for row in group:
    case = FullPlumeCase.model_validate_json(json.dumps(row['input']), strict=True)
    route, name = row['route'], row['case_id']
    if (case.march.rings != 64 or case.profile is None or case.profile.nodes != 128 or case.tail_stations != 1281
        or canonical_digest(case) != row['input_digest_sha256'] or row['status'] != 'modeled'
        or case.wind_speed != row['crosswind_mps'] or route not in ('bulk', 'train')
        or (route == 'bulk' and row['train_status'] != 'grid-disagreement')):
      raise ValueError('Invalid sensitivity control '+name)
    ####
    key = (route, case.model_dump(exclude={'case_id', 'wind_mps'}))
    if core is None or reference != key:
      core, reference = _alternative(case, route), key
    ####
    if discharge(case) != core.source:
      raise ValueError('Discharge changed at '+name)
    ####
    stop = DECAY if route == 'train' else core.stop
    cells = row['complete_cells'] if route == 'train' else core.grids[0].cells
    info = dict(case_id=name, input_digest_sha256=row['input_digest_sha256'], guide_route=route,
                primary_stop=stop, primary_cells=cells, comparison='no-decay',
                alternative_error_bound=None, alternative=[])
    if stop == DECAY:
      if core.route == route or not cells:
        raise ValueError('Incorrect pressure alternative at '+name)
      ####
      result = _sample(case, core)
      if result is None:
        info.update(comparison='turn-withheld')
      else:
        info.update(comparison='paired', alternative_error_bound=result[0], alternative=result[1])
      ####
    ####
    results.append(info)
  ####
  return results
####



def comparison_rows(group, comparisons):
  """One pair per concentration, or one row with the reason there is no comparison."""
  for row, info in zip(group, comparisons, strict=True):
    base = {k: v for k, v in info.items() if k != 'alternative'}
    if (row['case_id'] != info['case_id'] or row['input_digest_sha256'] != info['input_digest_sha256']
        or row['route'] != info['guide_route']):
      raise ValueError('Changed pressure input at '+row['case_id'])
    ####
    filled = info['comparison'] == 'paired'
    levels = LEVELS if filled else (None,)
    if filled != bool(info['alternative']):
      raise ValueError('Inconsistent alternative field')
    ####
    for i, (level, trial) in enumerate(zip(levels, info['alternative'] or [None], strict=True)):
      control = [row['regions'][i][METRICS.index(k)] for k in MEASURES]
      train, bulk = (control, trial) if row['route'] == 'train' else (trial, control)
      record = dict(base, at_least=level)
      for label, vector in (('train', train), ('bulk', bulk)):
        source = vector if filled and vector is not None else [None]*len(MEASURES)
        record.update({label+'_'+k: v for k, v in zip(MEASURES, source, strict=True)})
      ####
      yield record
    ####
  ####
####


def assemble(groups, batches):
  return csv_text([item for group, records in zip(groups, batches, strict=True)
                   for item in comparison_rows(group, records)])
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


def bind(rows, text):
  """Require the original route, input digest and recorded vector before comparing."""
  by_id = {r['case_id']: r for r in eligible(rows)}
  alternatives: dict = {}
  for item in csv.DictReader(StringIO(text)):
    name = item['case_id']
    src = by_id.get(name)
    if (src is None or src['input_digest_sha256'] != item['input_digest_sha256']
        or item['guide_route'] != src['route']):
      raise ValueError('Unrecognized or stale pressure comparison at '+name)
    ####
    route = src['route']
    other = 'bulk' if route == 'train' else 'train'
    status, stop = item['comparison'], item['primary_stop']
    if ((stop == DECAY) != (status != 'no-decay') or status not in ('paired', 'no-decay', 'turn-withheld')
        or (route == 'train' and (stop != DECAY or int(item['primary_cells']) != src['complete_cells']))):
      raise ValueError('Wrong trial outcome at '+name)
    ####
    if status != 'paired':
      if (name in alternatives or item['at_least'] or item['alternative_error_bound']
          or any(item[side+'_'+k] for k in MEASURES for side in ('train', 'bulk'))):
        raise ValueError('Unsupported field on failed comparison at '+name)
      ####
      alternatives[name] = [status, stop, []]
      continue
    ####
    if not 0 < float(item['alternative_error_bound']) <= 1.e-7:
      raise ValueError('Sensitivity audit failed at '+name)
    ####
    tag, state, parts = alternatives.setdefault(name, [status, stop, []])
    i = len(parts)
    if (tag != status or state != stop or i >= len(LEVELS) or float(item['at_least']) != LEVELS[i]
        or any(float(item[route+'_'+k]) != src['regions'][i][METRICS.index(k)] for k in MEASURES)):
      raise ValueError('Pressure comparison does not reproduce original region at '+name)
    ####
    values = [float(item[other+'_'+k]) for k in MEASURES]
    if any(not isfinite(v) or v < 0. or (v == 0. and k != 'end_drift_m') for k, v in zip(MEASURES, values, strict=True)):
      raise ValueError('Invalid alternative inventory at '+name)
    ####
    parts.append(values)
  ####
  if alternatives.keys() != by_id.keys() or any(
      len(parts) != len(LEVELS) for outcome, _, parts in alternatives.values() if outcome == 'paired'):
    raise ValueError('Incomplete pressure comparison')
  ####
  return dict(columns=MEASURES, cases=alternatives)
####


def changes(row, table, level, key) -> float | None:
  """Signed relative change in substituting the bulk adjustment for resolved cycles."""
  original = row['regions'][level][METRICS.index(key)]
  alternate = table['cases'][row['case_id']][2][level][MEASURES.index(key)]
  train, bulk = (original, alternate) if row['route'] == 'train' else (alternate, original)
  return (bulk-train)/train if train else None
####


def _change_values(rows, table, level, key):
  for r in rows:
    change = changes(r, table, level, key)
    if change is None:
      raise ValueError('Zero reference for '+key+' at '+r['case_id'])
    ####
    yield change
  ####
####


def summary(rows, table):
  lines = [
    '#### How much do the pressure cells change the size?',
    '',
    '[Compare both fields](coverage/pressure_adjustment_v1.csv) at the same discharge and wind,',
    'with 128 aligned mixing rings and 1,281 tail stations. Each column gives the median of',
    '100 × (bulk − train) / train. The temperature is the volume mean.',
    'Peaks are over the indicated region. Each wind counts as a separate case.',
    '',
  ]
  selected = eligible(rows)
  groups = [('train', 'All seven trials reach decay'), ('bulk', 'Grids disagree')]
  for route, title in groups:
    sources = [r for r in selected if r['route'] == route]
    paired = [r for r in sources if table['cases'][r['case_id']][0] == 'paired']
    if not paired:
      continue
    ####
    lines.extend([
      f'**{title}** · {len(paired):,} of {len(sources):,} settings compared.',
      '',
      '| Local exhaust | Path | Max width | Volume | Exhaust mass | Temperature | Peak pressure | Peak Mach |',
      '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
    ])
    for i, level in enumerate(LEVELS):
      region = f'≥ {level:.0%}' if level else 'Whole plume'
      values = []
      for key in ('end_m', 'maximum_diameter_m', 'volume_m3', 'exhaust_mass_kg',
                  'volume_mean_temperature_K', 'max_pressure_Pa', 'max_mach'):
        value = median(_change_values(paired, table, i, key))
        values.append(f'{value:+.2%}' if abs(value) >= .00005 else '≈ 0%')
      ####
      lines.append('| '+region+' | '+' | '.join(values)+' |')
    ####
    reach, width = [max(map(abs, _change_values(paired, table, 0, k))) for k in MEASURES[:2]]
    rich = list(_change_values(paired, table, LEVELS.index(.5), 'end_m'))
    lines.extend([
      '',
      f'The largest absolute changes in whole path and width are {reach:.3%} and {width:.3%}. '
      f'For gas with ≥ 50% exhaust the path change ranges from {min(rich):+.2%} to {max(rich):+.2%}.',
      '',
    ])
  ####
  return [*lines, 'After transfer of the pure core, both fields use the same entrainment law, discharge and',
          'event thresholds. When dilution controls the endpoint, similar final lengths follow from that choice.',
          'For grid disagreement, only cases where the 64-ring trial reaches decay permit a comparison.',
          'The original bulk decision stands. Neither comparison determines the error in real gas.', '']
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  rows = guide()
  content = build(rows)
  table = bind(rows, content)
  if args.check:
    if OUTPUT.read_text(encoding='utf-8') != content:
      raise ValueError('Pressure adjustment results have changed')
    ####
  else:
    OUTPUT.write_text(content, encoding='utf-8')
  ####
  print('\n'.join(summary(rows, table)))
####


if __name__ == '__main__':
  main()
####
