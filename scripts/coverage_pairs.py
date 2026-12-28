"""An offline comparison for one supply temperature and gas, or all nine.

Select the same two wind inputs for every nozzle and atmosphere. Carry
the final pressure decisions, regional inventory and actual normal
sections from the gas viewer without a new fit or a second rounding.
"""

from __future__ import annotations

import argparse
from base64 import b64encode
import json
import zlib
from collections import defaultdict
from itertools import product
from math import isclose, isfinite, pi, sqrt
from pathlib import Path

from scipy.constants import g

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from exhaust_plume.util.physical_constants import R_GAS_CONSTANT
from scripts import coverage_gas as gas
from scripts.nozzle_attachment import notice
from scripts.coverage_density import BOUNDS
from scripts.coverage_expansion import RATIOS
from scripts.coverage_fine_pressure import DECAY
from scripts.coverage_matrix import COVERAGE
from scripts.coverage_resolution import LEVELS, METRICS
from scripts.coverage_sections import SURFACES, with_section_geometry
from scripts.export_plume_regions import _check_total, _records, _staged

TEMPLATE = Path(__file__).with_suffix('.html')
OUTPUT = COVERAGE/'pairs.html'
SOURCE = COVERAGE/'gas.html'
KEYS = ('case_id', 'input_digest_sha256', 'nozzle', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m',
        'crosswind_mps', 'ambient_Pa', 'ambient_K', 'exit_mach', 'exit_speed_mps', 'exit_pressure_Pa',
        'exit_temperature_K', 'exit_mass_flow_kgps', 'discharge', 'route', 'train_status', 'complete_cells',
        'shock_end_m', 'decay_minimum_cells', 'decay_maximum_cells', 'decay_earliest_m', 'decay_latest_m',
        'uniform_atmosphere_caution', 'low_temperature_caution', 'ambient_knudsen', 'maximum_core_knudsen')
LEVEL_KEYS = tuple(str(x) if x else 'all' for x in LEVELS)
COLUMNS = (*METRICS, 'total_enthalpy_J', 'internal_plus_kinetic_energy_J', *BOUNDS)
TIP = ('terminal_temperature_K', 'terminal_pressure_Pa', 'terminal_mach', 'terminal_speed_mps', 'terminal_density_kgpm3')


def _windows(meta, item):
  for target, (row, sections, digest) in zip(RATIOS, item['windows'], strict=True):
    point = dict(zip(meta['density'], row, strict=True))
    fields = [point['retained_length_m'], point['max_diameter_m'], *(point[k] for k in COLUMNS[2:])]
    if (point['requested_density_ratio'] != target or point['actual_density_ratio'] < target-1.e-7
        or point['stop'] not in ('density-window', 'ambient-pressure', 'jet-knudsen-limit')
        or not all(map(isfinite, fields)) or min(fields[:3]) <= 0.):
      raise ValueError('Invalid retained launch')
    ####
    yield dict(status=point['stop'], target=target, density=point['actual_density_ratio'], digest=digest,
               maximum_core_knudsen=point['maximum_core_knudsen'],
               cold=point['min_temperature_K'] < 100., sections=sections, fields=fields, tip={k: point[k] for k in TIP})
  ####
####


def _measurement(reading):
  values, _, enthalpy, energy, bounds = reading[:5]
  measures = [*values[:len(METRICS)], enthalpy, energy, *bounds]
  if len(measures) != len(COLUMNS) or not all(map(isfinite, measures)) or min(measures[:3]) <= 0.:
    raise ValueError('Invalid regional inventory')
  ####
  return measures
####


def _profile(name, meta, data, item):
  result = dict(guide_id=name, **{k: data[k] for k in KEYS})
  route = data['route']
  source = meta['bases'][item['anchor']]
  # The pressure review replaces both the field and its solver input.
  # Verify that the browser can restore the exact pressure grid list.
  config: dict = gas._restore(source, data)
  reviewed = data['case_id'] in meta.get('review', {}).get('changes', {})
  if reviewed:
    config['verification_rings'] = [*source['verification_rings'], *meta['review']['additional']]
  ####
  cfg = FullPlumeCase.model_validate_json(json.dumps(config), strict=True)
  if canonical_digest(cfg) != data['input_digest_sha256']:
    raise ValueError('Mismatched replay input at '+name)
  ####
  result.update(anchor=item['anchor'], reviewed=reviewed, attachment=notice(cfg))
  geometry = source['geometry']
  area = geometry.get('exit_area_m2') or geometry['throat']['area_m2']
  diameter = 2.*sqrt(area/pi)
  if (data['reservoir_Pa'] != 2026500. or data['throat_m2'] != .01 or geometry['throat']['area_m2'] != .01
      or not isclose(data['exit_diameter_m'], diameter, rel_tol=1.e-7)
      or source['extent']['max_arc_length_m'] is not None or source['march']['max_axial_distance_m'] is not None
      or data['extent_status'] == 'jet-knudsen-limit'):
    raise ValueError('Changed source conditions at '+name)
  ####
  result.update(frame_id=source['frame_id'], extent_status=data['extent_status'],
                reference_diameter_m=diameter, knudsen_limit=source['knudsen_limit'],
                scale_height_m=R_GAS_CONSTANT*data['ambient_K']/(g*source['ambient_gas']['molar_mass_kg_per_mol'])
                if data['ambient_Pa'] else None)
  if route == 'free':
    if not data['crosswind_mps']:
      result['windows'] = list(_windows(meta, item))
      for ratio, point in zip(RATIOS, result['windows'], strict=True):
        if canonical_digest(cfg.with_density_window(ratio)) != point['digest']:
          raise ValueError('Changed expansion input at '+name)
        ####
      ####
    ####
    return result
  ####
  if route == 'rejected':
    if item['readings'] or item['cells']:
      raise ValueError('Withheld turn has a displayed field at '+name)
    ####
    return result
  ####
  if data['status'] != 'modeled' or route not in ('train', 'bulk', 'subsonic', 'matched'):
    raise ValueError('Unknown flow at '+name)
  ####
  return retained(name, data, item, result, [g[:2] for g in gas.FINE_GRIDS], 1)
####


def retained(name, data, item, result, controls, primary):
  """Reconcile the same shell and cycle inventories for each pressure model."""
  route = data['route']
  metrics, cuts = [], []
  for key in LEVEL_KEYS:
    span = item['readings'][key][1]
    slot, first, last = span
    if not 0 <= first < last < item['sections'][0] or SURFACES[slot] != key:
      raise ValueError('Invalid section or property at '+name)
    ####
    metrics.append(_measurement(item['readings'][key]))
    cuts.append(span)
  ####
  caps, cycles = [], []
  if route == 'train':
    trials = item['trials']
    counts = [t[3] for t in trials]
    distances = [t[4] for t in trials]
    if ([(t[0], t[1]) for t in trials] != controls
        or any(t[2] != DECAY for t in trials) or len(item['cells']) != data['complete_cells']
        or data['complete_cells'] != counts[primary] or data['shock_end_m'] != distances[primary]
        or (min(counts), max(counts)) != (data['decay_minimum_cells'], data['decay_maximum_cells'])
        or (min(distances), max(distances)) != (data['decay_earliest_m'], data['decay_latest_m'])):
      raise ValueError('Incomplete evidence for pressure decay at '+name)
    ####
    last, path = 0, 0.
    for start, region, transfer in item['cells']:
      slot, first, stop = region[1]
      state = _measurement(region)
      peak, weak = transfer[:2]
      if (slot or first != last or not last < stop <= cuts[0][2] or start != path or state[0] <= start
          or not isfinite(peak) or peak < 0. or weak not in (0, 1, 2)):
        raise ValueError('Non-contiguous pressure cells at '+name)
      ####
      caps.append(stop)
      cycles.append([start, state, peak, weak])
      last, path = stop, state[0]
    ####
    if path != data['shock_end_m'] or [r[3] for r in cycles[-2:]] != [1, 2]:
      raise ValueError('Last two cycles fail the pressure limit at '+name)
    ####
  elif item['cells'] or (data['complete_cells'], data['shock_end_m']) != ((None, None) if route == 'bulk' else (0, 0.)):
    raise ValueError('Unexpected cell count at '+name)
  ####
  # Each concentration shell uses the same outer and inner disks as
  # the nested 2D profiles. Keep the original integrals for the shell,
  # including its extrema and actual start, even when a tip reopens.
  shells = item['portions']
  parts = {k: [q[5], _measurement(q)] for k, q in shells.items()}
  if set(parts) != {'layer', *map(str, LEVELS)} or any(a < 0. or a >= v[0] for a, v in parts.values()):
    raise ValueError('Incomplete regional partition at '+name)
  ####

  def inventory(values):
    return dict(zip(COLUMNS, values, strict=True))
  ####

  for minimum, values in zip(LEVELS, metrics, strict=True):
    _check_total(inventory(values), [inventory(parts[str(e)][1]) for e in LEVELS if e >= minimum])
  ####
  core = item['readings'].get('core')
  if core:
    span = core[1]
    if span[:2] != [0, 0] or not 0 < span[2] <= cuts[0][2] or (caps and caps[-1] != span[2]):
      raise ValueError('Invalid core extent at '+name)
    ####
    result.update(core=_measurement(core), core_span=span)
  ####
  if cycles:
    _check_total(inventory(result['core']), [inventory(q) for _, q, _, _ in cycles])
  ####
  outer = [inventory(parts['layer'][1])]
  if core:
    outer.append(inventory(result['core']))
  ####
  _check_total(inventory(metrics[0]), outer)
  return dict(result, sections=item['sections'], fields=metrics, spans=cuts, caps=caps, cycles=cycles,
              parts=parts, rim_error_over_width=item['rimError'], cell_error_bound=item['balance'])
####


def _templates(meta):
  """Store one set of exact nozzle and air inputs across all nine supplies."""
  bases = meta['bases']
  first = next(iter(bases.values()))
  common = {k: v for k, v in first.items() if all(k in base and base[k] == v for base in bases.values())}
  changing = {name: {k: v for k, v in base.items() if k not in common} for name, base in bases.items()}
  return dict(common=common, settings=changing, additional=meta.get('review', {}).get('additional', []))
####


def _pressure_trials(pair, raw_still, raw_wind):
  """Keep single-grid candidates separate from supported plume endpoints."""
  still, wind = pair[0], pair[50]
  if not raw_still and not raw_wind:
    if still['route'] == 'train' or still['route'] == 'bulk' and still['train_status'] != 'sonic-exit':
      raise ValueError('Missing pressure trials at '+still['case_id'])
    ####
    return []
  ####
  grids = gas.FINE_GRIDS if still['reviewed'] else gas.GRIDS
  if (still['route'] != wind['route'] or still['train_status'] != wind['train_status']
      or wind['reviewed'] != still['reviewed'] or len(raw_still) != len(grids) or len(raw_wind) != len(grids)):
    raise ValueError('Mismatched pressure decisions at '+still['case_id'])
  ####
  rows = []
  for a, b, (rings, divisor, budget) in zip(raw_still, raw_wind, grids, strict=True):
    n, step, stop, count, x, mach = a
    y = b[4]
    if ((n, step) != (rings, divisor) or a[:4] != b[:4] or mach != b[5] or not isfinite(mach) or mach <= 0.
        or not isinstance(count, int) or count < 0
        or (stop == DECAY and (not count or any(v is None or not isfinite(v) or v <= 0. for v in (x, y))))
        or (stop != DECAY and (x is not None or y is not None))):
      raise ValueError('Invalid standard pressure trial at '+still['case_id'])
    ####
    rows.append([rings, divisor, budget, stop, count, x, y, mach])
  ####
  if (still['route'] == 'train') != all(r[3] == DECAY for r in rows):
    raise ValueError('Inconsistent pressure outcome at '+still['case_id'])
  ####
  return rows
####


def reference_study(records, gamma, temperature, *, include_transfers=False) -> dict:
  designs, pairs, controls = {}, {}, {}
  sources = None
  for name, meta, data, item in records:
    if data['gamma'] != gamma or data['reservoir_K'] != temperature:
      continue
    ####
    if sources is None:
      sources = _templates(meta)
    ####
    if (dict(sources['common'], **sources['settings'][item['anchor']]) != meta['bases'][item['anchor']]
        or sources['additional'] != meta.get('review', {}).get('additional', [])):
      raise ValueError('Changed solver template at '+name)
    ####
    key, condition, speed = item['design'], item['condition'], data['crosswind_mps']
    signature = tuple(data[k] for k in ('nozzle', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m'))
    pair = pairs.setdefault(key+'/'+condition, {})
    if (designs.setdefault(key, signature) != signature or speed not in (0., 50.)
        or int(speed) in pair):
      raise ValueError('Repeated or incompatible profile at '+name)
    ####
    pair[int(speed)] = _profile(name, meta, data, item)
    if include_transfers and data['route'] not in ('free', 'rejected'):
      pair[int(speed)].update(cell_transfers=[c[2] for c in item['cells']], recovery=item['recovery'])
    ####
    controls[key+'/'+condition, int(speed)] = item['trials']
  ####
  conditions = {k.split('/')[1] for k in pairs}
  if len(designs) != 21 or len(conditions) != 21 or len(pairs) != 441 or 'vacuum' not in conditions:
    raise ValueError('Incomplete nozzle and atmospheric coverage')
  ####
  pressure = {}
  for key, pair in pairs.items():
    if key.endswith('/vacuum'):
      if set(pair) != {0} or pair[0]['route'] != 'free':
        raise ValueError('Expected an open launch in vacuum')
      ####
      continue
    ####
    shared = ('ambient_Pa', 'ambient_K', 'exit_mach', 'exit_temperature_K', 'exit_pressure_Pa', 'exit_mass_flow_kgps')
    if (set(pair) != {0, 50} or any(pair[0][k] != pair[50][k] for k in shared)
        or (pair[0]['route'] == 'free') != (pair[50]['route'] == 'free')):
      raise ValueError('Incorrect wind pairing at '+key)
    ####
    if pair[50]['route'] == 'train' and (pair[0]['route'] != 'train' or
        [a[2:] for a in pair[0]['cycles']] != [a[2:] for a in pair[50]['cycles']]):
      raise ValueError('Wind changed the peak departures at '+key)
    ####
    if checks := _pressure_trials(pair, controls[key, 0], controls[key, 50]):
      pressure[key] = checks
    ####
  ####
  data = dict(gamma=gamma, temperature=temperature, levels=LEVELS, ratios=RATIOS,
              tip=TIP, columns=COLUMNS, designs=designs, pairs=pairs, sources=sources, pressure=pressure)
  return data
####


def study(records, gamma, temperature):
  return _with_trials(reference_study(records, gamma, temperature))
####


def _check_inlet(data, name, original, fields, trials, plan):
  group = plan['atlas']
  if not fields:
    return
  ####
  ref, = (t for t in trials if t['trial'] == 'radial-'+str(group['field_rings']))
  for w, current in fields.items():
    reference = original[w]
    if (current['input']['total_temperature_K'] != data['temperature'] or current['input']['gas']['gamma'] != data['gamma']
        or any(current[k] != reference[k] for k in ('guide_id', 'crosswind_mps', 'nozzle', 'area_ratio',
                                                 'lip_angle_deg', 'exit_diameter_m', 'ambient_Pa', 'ambient_K'))
        or current['route'] != 'train' or current['discharge'] != reference['discharge']
        or current['mixed_rings'] != group['field_rings'] or current['mixed_handoff_diameters'] != ref['handoff_D']
        or current['complete_cells'] != len(current['cycles']) or current['cell_error_bound'] > plan['controls']['flux_limit']):
      raise ValueError('Mismatched atmosphere or nozzle at '+name)
    ####
    path = 'wind_decay_m' if w else 'still_decay_m'
    values = [t[path] for t in trials]
    counts = [t['completed_cycles'] for t in trials]
    if (current['shock_end_m'] != ref[path] or current['complete_cells'] != ref['completed_cycles']
        or (min(values), max(values)) != (current['decay_earliest_m'], current['decay_latest_m'])
        or (min(counts), max(counts)) != (current['decay_minimum_cells'], current['decay_maximum_cells'])):
      raise ValueError('Mismatched conditional endpoint at '+name)
    ####
  ####
####


def bind_mixed(data, saved, *, complete=True):
  """Pair the conditional runs only with identical nozzles, ambient states and supply."""
  from scripts.mixed_trials import protocol

  plan = protocol()
  group = plan['atlas']
  supply = saved.get('supply', group)
  if ((data['gamma'], data['temperature']) != (supply['gamma'], supply['temperature_K'])
      or saved['protocol_sha256'] != plan['digest']
      or (complete and len(saved['launches']) != supply['launches'])):
    raise ValueError('Wrong supply, protocol or number of mixed starts')
  ####
  linked = {}
  names = {pair[0]['guide_id']: key for key, pair in data['pairs'].items()}
  order = ['radial-'+str(n) for n in group['rings']]+[r[0] for r in group['changes']]
  for name, study in saved['launches'].items():
    targets = study.get('guide_ids', {'0': name+'-still', '50': name+'-wind'})
    key = names[targets['0']]
    original = data['pairs'][key]
    trials, state = study['trials'], study['status']
    if (key in linked or set(original) != {0, 50} or original[50]['guide_id'] != targets['50']
        or any(t['source_id'] != name or t['gamma'] != data['gamma'] for t in trials) or [v['trial'] for v in trials] != order):
      raise ValueError('Changed mixed launch at '+name)
    ####
    passed = all(t['stop'] == DECAY for t in trials)
    caution = any(t['caution'] for t in trials)
    expected = 'incomplete-pressure' if not passed else 'local-pressure-gain' if caution else 'conditional'
    fields = {int(w): item for w, item in study['fields'].items()}
    if state != expected or (state == 'conditional' and set(fields) not in ({0}, {0, 50})) or (
        state != 'conditional' and fields):
      raise ValueError('Unsupported mixed geometry at '+name)
    ####
    if fields and fields[0]['mixed_handoff_diameters'] != study['scale']:
      raise ValueError('Changed pressure handoff at '+name)
    ####
    _check_inlet(data, name, original, fields, trials, plan)
    linked[key] = dict(study, fields=fields)
  ####
  return dict(data, mixed=linked)
####


def _verify_start(name, study, fields, expected):
  start = study['startup']
  method = start['selected']
  contact = start['contact']
  candidates = ['original', 'ramp']+(['contact'] if contact is not None else [])
  if (method not in candidates or start['used'] != bool(fields) or start['used'] != (method != 'original')
      or start['steps_per_ring'] != 40 or start['alternate_steps_per_ring'] != 100
      or start[method]['trials'] != study['trials'] or start[method]['unattempted'] != study['unattempted']
      or start[method]['status'] != study['status']):
    raise ValueError('Unrelated pressure startup at '+name)
  ####
  labels = None
  for key in candidates:
    attempt = start[key]
    rows, pending, checks = attempt['trials'], attempt['unattempted'], attempt['checks']
    order = [r['trial'] for r in rows]+pending
    if labels is None:
      labels = order
    ####
    good = attempt['status'] == 'conditional'
    valid = not pending and all(t['stop'] == DECAY and t['caution'] is False for t in rows)
    if (len(order) != expected or len(rows) < 2 or order != labels or len(set(order)) != expected
        or any(r['source_id'] != name or r['production_allowed'] != 'no' for r in rows+checks)
        or good != (key == method and start['used']) or (checks and key == 'original')
        or (valid != bool(checks)) or (checks and [r['trial'] for r in checks] != ['radial-12', 'radial-32'])
        or (valid and good != all(r['repeatable'] for r in checks))):
      raise ValueError('Incomplete startup evidence at '+name)
    ####
  ####
  if contact is not None and not any(r['stop'] == 'contact' for r in start['ramp']['trials']+start['ramp']['checks']):
    raise ValueError('No reversing contact for this retry')
  ####
  for field in fields.values():
    settings = field['input']['march']
    if (settings.get('pressure_ramp_steps_per_ring') != start['steps_per_ring']
        or settings.get('axial_relaxation') != ('two-sided' if method == 'contact' else None)):
      raise ValueError('Changed pressure ramp evidence for '+name)
    ####
  ####
####


def _verify_history(name, study, fields, expected):
  """Match a longer march to the exact earlier pressure and startup records."""
  tail = study.get('march_tail')
  if tail:
    from scripts import validate_march_tail

    if 'restart' in study:
      raise ValueError('Competing pressure continuations at '+name)
    ####
    previous = dict(tail['previous'], budget=study['budget'])
    if 'startup' in study:
      previous['startup'] = study['startup']
    ####
    _verify_history(name, previous, {}, expected)
    validate_march_tail.verify(name, previous, tail, fields, expected)
    selected = tail if tail['used'] else previous
    if any(selected[k] != study[k] for k in ('status', 'trials', 'unattempted')):
      raise ValueError('Wrong 64-ring continuation selected at '+name)
    ####
    return
  ####
  retry = study.get('restart')
  if retry:
    from scripts import validate_inlet_restart

    previous = dict(retry['previous'])
    for key in ('startup', 'budget'):
      if key in study:
        previous[key] = study[key]
      ####
    ####
    _verify_history(name, previous, {}, expected)
    validate_inlet_restart.verify(name, previous, retry, fields, expected)
    selected = retry if retry['used'] else previous
    if any(selected[k] != study[k] for k in ('status', 'trials', 'unattempted')):
      raise ValueError('Incorrect inlet restart selected at '+name)
    ####
    return
  ####
  extension = study.get('budget')
  if extension is None:
    if 'startup' in study:
      _verify_start(name, study, fields, expected)
    ####
    return
  ####
  from scripts import validate_march_budget as longer

  previous = extension['previous']
  startup = study.get('startup')
  if startup:
    _verify_start(name, dict(previous, startup=startup), {}, expected)
  ####
  method = 'contact' if startup and startup['contact'] else 'ramp' if startup else 'original'
  parent = startup[method] if startup else previous
  spec = longer.specification()
  if (extension['protocol_sha256'] != spec['digest'] or extension['max_steps'] != spec['extended_steps']
      or extension['method'] != method or not any(v['stop'] == spec['trigger'] for v in parent['trials']+parent['checks'])):
    raise ValueError('Unrelated march extension at '+name)
  ####
  selected = extension if extension['used'] else previous
  rows, pending, checks = extension['trials'], extension['unattempted'], extension['checks']
  complete = not pending and all(t['stop'] == DECAY and t['caution'] is False for t in rows)
  accepted = complete and all(t['repeatable'] for t in checks)
  if (any(selected[k] != study[k] for k in ('status', 'trials', 'unattempted'))
      or extension['used'] != bool(fields) or extension['used'] != accepted
      or accepted != (extension['status'] == 'conditional') or len(rows)+len(pending) != expected
      or [r['trial'] for r in rows]+pending != [r['trial'] for r in parent['trials']]+parent['unattempted']
      or any(r['source_id'] != name or r['production_allowed'] != 'no' for r in rows+checks)
      or [r['trial'] for r in checks] != (['radial-12', 'radial-32'] if complete and startup else [])):
    raise ValueError('Incomplete longer march evidence at '+name)
  ####
  longer.check_previous(dict(previous=parent, march_extension=spec), dict(extension, startup_checks=checks))
  for field in fields.values():
    settings = field['input']['march']
    if (settings['max_steps'] != spec['extended_steps'] or settings['max_cells'] != spec['cell_limit']
        or settings.get('pressure_ramp_steps_per_ring') != (40 if startup else None)
        or settings.get('axial_relaxation') != ('two-sided' if method == 'contact' else None)):
      raise ValueError('Changed march settings for '+name)
    ####
  ####
####


def bind_inlets(data, outside, cones, choked, *, complete=True):
  """Join the remaining pressure trials without replacing the two original cone failures."""
  from scripts.mixed_trials import protocol

  plan = protocol()
  if (data['gamma'], data['temperature']) != (1.4, 800.):
    raise ValueError('Supplementary inlets require the reference supply')
  ####
  names = {pair[0]['guide_id']: key for key, pair in data['pairs'].items()}
  extra = {}
  for model, entries in (('outer', outside), ('extended', cones), ('sonic', choked)):
    for name, study in entries.items():
      key = names[name+'-still']
      original = data['pairs'][key]
      previous = data['mixed'].get(key)
      trials = study['trials']
      pending = study.get('unattempted', [])
      expected = 15 if model == 'extended' else 10
      if (key in extra or set(original) != {0, 50} or original[50]['guide_id'] != name+'-wind'
          or (previous is not None) != (model == 'extended') or (previous and previous['fields'])
          or (model == 'outer' and study['reference']['exit_mach'] != original[0]['exit_mach'])
          or len(trials)+len(pending) != expected or len(trials) < 2 or (pending and model != 'outer')
          or len(set([r['trial'] for r in trials]+pending)) != expected
          or any(t['source_id'] != name or t['gamma'] != data['gamma'] or t['production_allowed'] != 'no'
                 or any(t[k] != original[0][k] for k in ('ambient_Pa', 'area_ratio', 'nozzle'))
                 for t in trials)):
        raise ValueError('Invalid supplementary inlet at '+name)
      ####
      valid = all(t['stop'] == DECAY and t['caution'] is False for t in trials)
      fields = {int(speed): f for speed, f in study['fields'].items()}
      if ((valid and pending) or valid != (study['status'] == 'conditional')
          or (valid and set(fields) not in ({0}, {0, 50})) or (not valid and fields)):
        raise ValueError('Unsupported supplementary field at '+name)
      ####
      _check_inlet(data, name, original, fields, trials, plan)
      profiles = {w: dict(f, pressure_study=model, pressure_trial_count=len(trials)) for w, f in fields.items()}
      extra[key] = dict(model=model, status=study['status'], trials=trials, unattempted=pending, fields=profiles,
                        scale=trials[0]['handoff_D'])
      if any(k in study for k in ('startup', 'budget', 'restart', 'march_tail')):
        if model != 'outer':
          raise ValueError('Inapplicable pressure follow-up for '+name)
        ####
        _verify_history(name, study, fields, expected)
        for record in ('startup', 'budget', 'restart', 'march_tail'):
          if record in study:
            extra[key][record] = study[record]
          ####
        ####
      ####
    ####
  ####
  if complete:
    selected = {k for k, pair in data['pairs'].items() if pair[0]['route'] in ('train', 'bulk')}
    if (len(selected) != 347 or len(outside) != 221 or len(choked) != 1 or len(cones) != 2
        or set(extra) | set(data['mixed']) != selected):
      raise ValueError('Missing pressure controls for the reference nozzles')
    ####
  ####
  return dict(data, inlets=extra)
####


def _with_trials(data):
  from scripts import coverage_mixed, coverage_mixed_supplies as extra

  supply = data['gamma'], data['temperature']
  if supply == (1.4, 800.):
    from scripts import coverage_sonic_face, validate_mixed_cones, validate_mixed_extremes
    middle = bind_mixed(data, coverage_mixed.read_study())
    direct = coverage_sonic_face.read_study()[0]
    return bind_inlets(middle, validate_mixed_extremes.available()[1], validate_mixed_cones.read_study()['launches'],
                       {'T2-sonic-G2-under': direct['T2-sonic-G2-under']})
  ####
  if extra.supply_config(*supply):
    return bind_mixed(data, extra.read_study(*supply))
  ####
  return data
####


def _payload(data):
  return json.dumps(data, sort_keys=True, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
####


def render_winds(template, data):
  """Share section cuts, color scales and the self-contained 3D inspector."""
  inspector = TEMPLATE.resolve().parents[1]/'src/exhaust_plume/products/plume_parts.html'
  page = with_section_geometry(template.read_text(encoding='utf-8'))
  for marker, replacement in (
      ('/* WIND_STYLES */', TEMPLATE.with_name('coverage_winds.css').read_text(encoding='utf-8').rstrip()),
      ('/* WIND_CONTROLS */', TEMPLATE.with_name('coverage_winds.js').read_text(encoding='utf-8').rstrip()),
      ('/* SECTION_COMPARISON */', TEMPLATE.with_name('coverage_slices.js').read_text(encoding='utf-8').rstrip()),
      ('/* REGION_VIEWER */', _payload(inspector.read_text(encoding='utf-8'))),
      ('/* WIND_DATA */', _payload(data))):
    if page.count(marker) != 1:
      raise ValueError('Expected one '+marker+' marker')
    ####
    page = page.replace(marker, replacement)
  ####
  return page
####


def render(data, others=()):
  template = with_section_geometry(TEMPLATE.read_text(encoding='utf-8'))
  section = '/* SECTION_COMPARISON */'
  if template.count(section) != 1:
    raise ValueError('Expected one section comparison marker')
  ####
  template = template.replace(section, TEMPLATE.with_name('coverage_slices.js').read_text(encoding='utf-8').rstrip())
  marker = '/* PAIRED_PLUMES */'
  extra = '<!-- SUPPLY_CASES -->'
  if template.count(marker) != 1 or template.count(extra) != 1:
    raise ValueError('Expected one paired plume marker')
  ####
  # Each script is inert. Parse only the selected gas and temperature,
  # keeping the default comparison usable without fetch or a server.
  seen = {(data['gamma'], data['temperature'])}
  pages = []
  for choice in others:
    key = (choice['gamma'], choice['temperature'])
    if (key in seen or choice['designs'] != data['designs'] or choice['pairs'].keys() != data['pairs'].keys()
        or any(choice[k] != data[k] for k in ('levels', 'ratios', 'tip', 'columns', 'sources'))):
      raise ValueError('Incompatible supply comparison')
    ####
    seen.add(key)
    for case, pair in choice['pairs'].items():
      if any(pair[0][k] != data['pairs'][case][0][k] for k in ('ambient_Pa', 'ambient_K')):
        raise ValueError('Changing the supply changed the surrounding air at '+case)
      ####
    ####
    tag = f'<script type="application/octet-stream" data-supply="{key[0]:g}-{key[1]:g}">'
    other = _payload({k: v for k, v in choice.items() if k != 'sources'}).encode('utf-8')
    pages.append(tag+b64encode(zlib.compress(other, 6)).decode('ascii')+'</script>')
  ####
  if pages and seen not in (set(product(gas.GAMMAS, gas.TEMPERATURES)), set(product(gas.GAMMAS, [800.]))):
    raise ValueError('Incomplete gas and temperature comparison')
  ####
  inspector = Path(__file__).resolve().parents[1]/'src/exhaust_plume/products/plume_parts.html'
  view = '/* REGION_VIEWER */'
  if template.count(view) != 1:
    raise ValueError('Expected one region viewer marker')
  ####
  template = template.replace(view, _payload(inspector.read_text(encoding='utf-8')))
  return template.replace(marker, _payload(data)).replace(extra, '\n'.join(pages))
####


def comparison(gamma, temperature, *, all_gases=False, all_ratios=False):
  if not (all_gases or all_ratios):
    return render(study(_records(SOURCE), gamma, temperature))
  ####
  groups = defaultdict(list)
  for record in _records(SOURCE):
    data = record[2]
    if all_gases or data['reservoir_K'] == temperature:
      groups[data['gamma'], data['reservoir_K']].append(record)
    ####
  ####
  first = study(groups.pop((gamma, temperature)), gamma, temperature)
  return render(first, (study(groups.pop(key), *key) for key in sorted(groups)))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  parser.add_argument('--all-gases', action='store_true', help='include selectors for all nine supply settings')
  parser.add_argument('--gamma', type=float, default=1.4, choices=gas.GAMMAS)
  parser.add_argument('--temperature', type=float, default=800., choices=gas.TEMPERATURES)
  parser.add_argument('--output', type=Path, default=OUTPUT)
  args = parser.parse_args()
  dest = args.output.resolve()
  if (dest.suffix != '.html' or dest in (SOURCE.resolve(), TEMPLATE.resolve())
      or (dest == OUTPUT.resolve() and (args.gamma, args.temperature) != (1.4, 800.))):
    parser.error('Use a separate HTML file for additional gases or a different default.')
  ####
  all_gases = args.all_gases or dest == OUTPUT.resolve()
  page = comparison(args.gamma, args.temperature, all_gases=all_gases)
  if args.check:
    if dest.read_text(encoding='utf-8') != page:
      raise ValueError('Outdated wind comparison')
    ####
  else:
    with _staged(dest) as tmp:
      tmp.write_text(page, encoding='utf-8')
    ####
  ####
  scale = 9 if all_gases else 1
  print(f'Compared {420*scale:,} wind pairs and {21*scale} vacuum launches in {dest.name}.')
####


if __name__ == '__main__':
  main()
####
