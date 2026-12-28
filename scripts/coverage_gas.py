"""Vary reservoir temperature and heat-capacity ratio at fixed geometry and atmosphere.

Each anchor is a 1.4, 800 K point of the original sweep at the common
throat. Recompute every discharge. In particular, do not change the
back pressure to restore the original pressure ratio when gamma varies.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import io
import json
from math import isclose
import os
from pathlib import Path

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import SweepOverlapError, _couple
from exhaust_plume.models.plume.full_source import (
    EXTENDED_PRESSURE_TRIALS, PRESSURE_RINGS, PRESSURE_TRIALS, FullPlumeCase, discharge,
)
from exhaust_plume.products._visual_full import full_record, inventory_rows, source_record
from exhaust_plume.products.full_regions import dimensions, sample_sr, sample_xyz
from exhaust_plume.products.plume_cells import cell_balances
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_gas import audit_gas, region_gas
from exhaust_plume.products.plume_inventory import spatial_inventory
from scripts.coverage_density import BOUNDS, DENSITY, density_windows
from scripts.coverage_full import FIXTURE, _round, _source_columns, full_cases
from scripts.coverage_matrix import COVERAGE, group_key
from scripts.coverage_recovery import LOCATIONS, RECOVERY, recoveries
from scripts.coverage_resolution import LEVELS, METRICS, TRIALS, trial_case
from scripts.coverage_sections import SURFACES, compact_sections, sample_sections, with_section_geometry
from scripts.coverage_sizes import COLUMNS, SOURCE

GAMMAS = (1.2, 1.4, 1.67)
TEMPERATURES = (500., 800., 1500.)
WINDS = ((0., 'still'), (50., 'wind'))
GRIDS = ([(n, 1, 1) for n in PRESSURE_RINGS]
         + [(g.rings, g.step_divisor, g.budget_multiplier) for g in PRESSURE_TRIALS])
FINE_GRIDS = GRIDS + [(g.rings, g.step_divisor, g.budget_multiplier) for g in EXTENDED_PRESSURE_TRIALS]


def anchor_cases():
  """The baseline and area sweeps name the same middle 9:1 design differently."""
  fixture = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  for suite, altitude, case in full_cases(fixture.march):
    if (suite == 'reservoir' or case.geometry.throat.area_m2 != .01
        or case.gas.gamma != 1.4 or case.total_temperature_K != 800.):
      continue
    ####
    if case.total_pressure_Pa != 2026500.:
      raise ValueError('Inconsistent reservoir pressure for '+case.case_id)
    ####
    yield suite, altitude, case
  ####
####


def jobs():
  """Keep all three temperatures together for the same nondimensional pressure launch."""
  for suite, altitude, ref in anchor_cases():
    for gamma in GAMMAS:
      yield suite, altitude, ref, gamma
    ####
  ####
####


def gas_case(ref, gamma, temperature):
  """Keep the same molar mass, labels and ambient state at every gas setting."""
  spec = ref.model_dump()
  spec.update(total_temperature_K=temperature)
  spec['gas']['gamma'] = gamma
  return FullPlumeCase.model_validate(spec).with_pressure_checks()
####


def _cycles(flow, traces):
  """Keep the actual eroded core geometry and audited shared sections for each cycle."""
  if flow.core.route not in ('train', 'partial'):
    return []
  ####
  near = flow.core.sections
  gamma = flow.case.gas.gamma
  records = []
  for data, (outline, error) in zip(cell_balances(flow), traces, strict=True):
    a, b = data['inlet'], data['outlet']
    first, last = a['station'], b['station']
    window = slice(first, last+1)
    # Reference total pressure is for the pure gas before the core
    # transfers its mass into the layer. Flag local numerical gains
    # separately from the mass-weighted stagnation pressure at the caps.
    p0 = near.static_pressure_Pa[window]*(1.+.5*(gamma-1.)*near.mach[window]**2)**(gamma/(gamma-1.))
    peak = float(p0.max()/flow.case.total_pressure_Pa-1.)
    values = dict(
      cell=data['cell'], inlet_station=first, outlet_station=last, start_m=a['arc_m'], end_m=b['arc_m'],
      inlet_core_width_m=a['core_diameter_m'], outlet_core_width_m=b['core_diameter_m'],
      outlet_width_m=b['outer_diameter_m'], outlet_x_m=b['center_m'][0], outlet_y_m=b['center_m'][1],
      added_air_kgps=data['added_air_kgps'], outlet_core_kgps=b['core_mass_flow_kgps'],
      outlet_mixed_kgps=b['layer_mass_flow_kgps'], outlet_exhaust_kgps=b['exhaust_flow_kgps'],
      outlet_mass_kgps=b['mass_flow_kgps'], outlet_axial_N=b['net_momentum_N'][0],
      outlet_transverse_N=b['net_momentum_N'][1], outlet_energy_W=b['energy_flow_W'],
      reference_inlet_total_pressure_Pa=data['reference_inlet_total_pressure_Pa'],
      reference_outlet_total_pressure_Pa=data['reference_outlet_total_pressure_Pa'],
      local_total_pressure_excess_bound=max(peak, 1.e-11),
      peak_departure=data['peak_departure'], weak_count=data['weak_count'],
      preview_rim_error_over_width=max(error, 1.e-7),
    )
    for field in ('mass', 'exhaust', 'momentum', 'energy'):
      values[field+'_error_bound'] = max(data['relative_'+field+'_error'], 1.e-11)
    ####
    records.append(dict(values=_round(values), outline=outline))
  ####
  return records
####


def sampled_regions(flow, regions, inventory, *, strict_rims=False):
  """Reduce the display only. Compute every property from the native owners."""
  detail = audit_gas(flow)
  errors = {key: max(value, 1.e-11) for key, value in detail.items() if key != 'occupied_states'}
  sections, previews, traces, worst = sample_sections(flow, regions, strict_rims=strict_rims)
  contents = []
  for item in inventory.regions:
    gas = region_gas(flow.case, item)
    contents.append(_round({k: gas[k] for k in ('ambient_mass_kg', 'total_enthalpy_J', 'internal_plus_kinetic_energy_J')}))
  ####
  return dict(cycles=_cycles(flow, traces), sections=sections, outlines=previews, contents=contents, recovery=recoveries(flow),
              occupied=detail['occupied_states'],
              state_errors=_round(errors), plot_error_width=_round(max(worst, 1.e-7)))
####


def _measure(flow, regions):
  """All three measurements at the original fixed grid and per aligned cut."""
  whole = dimensions(flow.sections)
  rows = [[flow.end_m, whole.maximum_diameter_m, whole.volume_m3]]
  rows.extend([r.last_arc_m, r.maximum_diameter_m, r.volume_m3] for r in regions)
  if not np.all(np.asarray(rows) > 0.):
    raise ValueError('Incomplete concentration measurement at '+flow.case.case_id)
  ####
  return _round(rows)
####


def _point(config, core):
  """Retain sweeps that are single-valued on all the aligned grids."""
  measures = []
  checks = []
  for trial in (TRIALS[-1:] if core.route == 'free' else (TRIALS[0], *TRIALS[-3:])):
    case = trial_case(config, *trial).model_copy(update={'case_id': config.case_id})
    try:
      flow = _couple(case, core)
    except SweepOverlapError:
      if not case.wind_speed:
        raise
      ####
      if trial[0] == 'aligned':
        checks.append(None)
      ####
      measures.append(None)
      continue
    ####
    regions = concentration_regions(flow)
    if core.route == 'free':
      # The open launch is unmixed, with no wind prediction.
      checks = [()] * 3
      break
    ####
    if flow.end_m is None:
      raise ValueError('Unfinished mixing calculation at '+case.case_id)
    ####
    measures.append(_measure(flow, regions))
    if trial[0] == 'aligned':
      checks.append((flow.end_m, float(2*flow.sections.radius_m.max())))
    ####
  ####
  if None in checks:
    data = source_record(case, core.source)
    status = 'unresolved-sweep' if all(v is None for v in checks) else 'grid-dependent-sweep'
    data.update(route='rejected', stop=status, wind_coupled=False, section_count=0, region_count=0)
    return case, data, checks, {}
  ####
  record, extra = resolved_record(flow, regions)
  extra.update(measures=measures)
  return case, record, checks, extra
####


def resolved_record(flow, regions, *, strict_rims=False):
  """Check the native field and collect the geometry with its gas measurements."""
  case, core = flow.case, flow.core
  s = flow.sections
  for k in (0, len(s.arc_m)//2, len(s.arc_m)-1):
    x = float(s.arc_m[k])
    center = sample_sr(flow, x, 0.)
    if (center is None or sample_xyz(flow, *s.center_m[k]) != center
        or sample_sr(flow, x, 1.000001*float(s.radius_m[k])) is not None):
      raise ValueError(f'Invalid region ownership at {case.case_id}, station {k}')
    ####
  ####
  inventory = spatial_inventory(flow, regions)
  record = full_record(flow, regions=regions, inventory=inventory)
  if flow.end_m:
    limits = record['last_ring_extrema']
    if (limits['max_relative_speed_mps'] > case.extent.relative_speed_mps+1.e-8
        or limits['max_temperature_difference_K'] > case.extent.temperature_difference_K+1.e-8
        or limits['max_exhaust_fraction'] > case.extent.exhaust_fraction+1.e-10):
      raise ValueError('Endpoint fails local thresholds at '+case.case_id)
    ####
  ####
  if core.route == 'train' and (len(core.grids) != 1+len(case.verification_rings) or not flow.shock_end_m):
    raise ValueError('Incomplete pressure evidence for '+case.case_id)
  ####
  record['peak_flux_error'] = max(flow.audit.maximum_error, 1.e-11)
  extra = sampled_regions(flow, regions, inventory, strict_rims=strict_rims)
  extra.update(core_knudsen=_round(record['maximum_core_knudsen']))
  return record, extra
####


def evaluate(job):
  """One full discharge and coupled field for each temperature and wind pair."""
  suite, altitude, ref, gamma = job
  output = []
  initial = None
  for temperature in TEMPERATURES:
    source = gas_case(ref, gamma, temperature)
    outlet = discharge(source)
    if initial is None:
      initial = outlet
    elif (outlet.branch != initial.branch or not isclose(outlet.mach, initial.mach, rel_tol=1.e-11)
          or not isclose(outlet.thrust_N, initial.thrust_N, rel_tol=1.e-11)):
      raise ValueError('Exit momentum changed with reservoir temperature at '+ref.case_id)
    ####
    core = solve_core(source, outlet)
    for speed, suffix in (WINDS if ref.ambient_pressure_Pa else WINDS[:1]):
      name = f'{ref.case_id}-{suffix}'
      trial = source.model_copy(update={'case_id': f'{name}-g{gamma:g}-t{temperature:g}', 'wind_mps': (0., speed, 0.)})
      case, result, checks, extra = _point(trial, core)
      row = _source_columns(case, result, outlet, suite, altitude, name, 'gas')
      span = result.get('decay_range') or {}
      cp = case.gas.specific_heat_pressure_JpkgK
      row.update(specific_heat_JpkgK=cp, total_enthalpy_Jpkg=cp*temperature,
                 plume_end_m=result.get('plume_end_m'), shock_end_m=result.get('shock_end_m'),
                 complete_cells=result.get('wave_count'), train_status=core.stop,
                 minimum_cells=span.get('minimum_cells'), maximum_cells=span.get('maximum_cells'),
                 earliest_decay_m=span.get('earliest_m'), latest_decay_m=span.get('latest_m'),
                 maximum_flux_error_bound=result.get('peak_flux_error'),
                 uniform_atmosphere_caution=result.get('uniform_atmosphere_caution'),
                 low_temperature_caution=(result['ranges']['temperature_K'][0] < 100. if 'ranges' in result else None))
      for dims, (_, nodes, _) in zip(checks, TRIALS[-3:], strict=True):
        row[f'sweep_{nodes}'] = None if dims == () else dims is not None
        row[f'path_{nodes}_m'] = dims[0] if dims else None
        row[f'width_{nodes}_m'] = dims[1] if dims else None
      ####
      output.append(dict(row=_round(row), config=result['config'], parts=_round(list(inventory_rows(result))),
                         grids=_round(result.get('radial_checks', [])), **extra))
    ####
  ####
  return output
####


def _key(cfg):
  """Compare physical source inputs, excluding identifiers and sampling resolution."""
  geom, wall = cfg['geometry'], cfg['contour']
  return (cfg['family'], geom['family'], geom['throat']['area_m2'], geom.get('exit_area_m2'),
          tuple(wall['x_stations_m']) if wall else (), tuple(wall['wall_radii_m']) if wall else (),
          _encode(cfg['gas']), cfg['total_temperature_K'], cfg['total_pressure_Pa'], _encode(cfg['ambient_gas']),
          cfg['ambient_pressure_Pa'], cfg['ambient_temperature_K'], tuple(cfg['wind_mps']))
####


def _references():
  """Control cases already in the original pressure, contour and altitude survey."""
  refs = {}
  fixture = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
  for suite, _, case in full_cases(fixture.march):
    if case.geometry.throat.area_m2 != .01 or suite == 'reservoir':
      continue
    ####
    for wind, suffix in (WINDS if case.ambient_pressure_Pa else WINDS[:1]):
      cfg = case.model_dump(mode='json')
      cfg['wind_mps'] = [0., wind, 0.]
      key = _key(cfg)
      if key in refs:
        raise ValueError('Repeated original gas control '+case.case_id)
      ####
      refs[key] = case.case_id+'-'+suffix
    ####
  ####
  return refs
####


def _encode(value):
  return json.dumps(value, separators=(',', ':'), allow_nan=False, sort_keys=True).replace('<', r'\u003c')
####


def _condition(row):
  if row['geopotential_altitude_km'] is not None:
    return f"alt-{row['geopotential_altitude_km']:g}"
  ####
  if not row['ambient_Pa']:
    return 'vacuum'
  ####
  tag = row['source_id'].split('-')[-2]
  if tag in ('over', 'matched', 'under'):
    return tag
  ####
  return f"pa-{row['ambient_Pa']:g}"
####


def _group(cfg, row):
  pa = cfg.ambient_pressure_Pa
  pe = discharge(cfg).design.static_pressure_Pa
  ratio = pe/pa if pa else None
  mode = 'matched' if ratio and abs(ratio-1.) < 1.e-10 else 'underexpanded' if not ratio or ratio > 1. else 'overexpanded'
  return '.'.join(group_key({
    'shape': row['shape'], 'nozzle': row['nozzle'], 'gas': 'perfect', 'time': 'steady',
    'ambient_pressure_Pa': pa, 'regime': mode, 'exit_to_ambient_pressure_ratio': ratio,
  }))
####


def region_vectors(parts, measures, row):
  """Link a native inventory to the corresponding fixed and aligned trials."""
  vectors = []
  selected = {r['at_least'] or 0.: r for r in parts if r['part'] in ('retained', 'minimum')}
  for i, level in enumerate(LEVELS):
    part = selected[level]
    vector = [part[k] for k in METRICS]
    if vector[:3] != measures[-1][i]:
      raise ValueError('Inventory and aligned concentration geometry differ for '+row['case_id'])
    ####
    widths = [m[i][1] for m in measures[1:]]
    control = measures[0][i] if measures[0] else [None]*3
    diameter = row['exit_diameter_m']
    vectors.append([*vector, *_round([vector[0]/diameter, vector[1]/diameter]), min(widths), max(widths),
                    control[1], control[0], control[2]])
  ####
  return vectors
####


def _guide_row(item, group):
  """Where widths are defined, retain all three aligned values and the unaligned control."""
  row = item['row']
  anchor, gamma, temperature = row['source_id'].rsplit('-', 1)[0], row['gamma'], row['reservoir_K']
  original = dict(row, group=group, source_id=f'{anchor}-g{gamma:g}-t{temperature:g}', suite='gas',
                  maximum_core_knudsen=item.get('core_knudsen'), decay_minimum_cells=row['minimum_cells'],
                  decay_maximum_cells=row['maximum_cells'], decay_earliest_m=row['earliest_decay_m'],
                  decay_latest_m=row['latest_decay_m'])
  data: dict = {k: original[k] for k in SOURCE}
  window, rejected = row['route'] == 'free', row['route'] == 'rejected'
  whole = item['parts'][0] if window else {}
  measures = item.get('measures')
  status = 'window' if window else 'rejected' if rejected else 'modeled'
  vectors = region_vectors(item['parts'], measures, row) if status == 'modeled' else []
  data.update(
    status=status, window_path_m=whole['end_m'] if window else None,
    window_width_m=whole['maximum_diameter_m'] if window else None,
    uniform_atmosphere_caution=row['uniform_atmosphere_caution'], low_temperature_caution=row['low_temperature_caution'],
    grid_family='aligned' if vectors else None, mixed_rings=128 if vectors else None, tail_stations=1281 if vectors else None,
    input_digest_sha256=row['source_digest_sha256'],
  )
  return data, vectors
####


def _check_pressure(row, grids, *, fine=False):
  """A candidate on one grid never licenses a train or decay count."""
  name = row['case_id']
  if grids:
    trials = [(g['rings'], g.get('step_divisor', 1), g.get('budget_multiplier', 1)) for g in grids]
    if trials != (FINE_GRIDS if fine else GRIDS) or any(g['maximum_flux_error'] > 1.e-7 for g in grids):
      raise ValueError('Incomplete pressure evidence for '+name)
    ####
    for g in grids:
      decayed = g['stop'] == 'pressure-oscillation-decayed'
      if (decayed != (g['reference_decay_m'] is not None)
          or decayed != (g['coupled_candidate_m'] is not None)):
        raise ValueError('Candidate pressure distance conflicts with stop at '+name)
      ####
    ####
  ####
  if row['route'] == 'train':
    if not grids or any(g['stop'] != 'pressure-oscillation-decayed' for g in grids):
      raise ValueError('Missing pressure trials at '+name)
    ####
    counts = [g['cells'] for g in grids]
    distances = [g['coupled_candidate_m'] for g in grids]
    main = next(g for g in grids if g['rings'] == 64)
    if (row['complete_cells'] != main['cells'] or row['shock_end_m'] != main['coupled_candidate_m']
        or row['minimum_cells'] != min(counts) or row['maximum_cells'] != max(counts)
        or row['earliest_decay_m'] != min(distances) or row['latest_decay_m'] != max(distances)):
      raise ValueError('Incorrect pressure trial range at '+name)
    ####
  elif grids and (row['route'] != 'bulk' or all(g['stop'] == 'pressure-oscillation-decayed' for g in grids)):
    raise ValueError('Pressure evidence conflicts with the published route at '+name)
  elif not grids and row['route'] == 'bulk' and row['train_status'] != 'sonic-exit':
    raise ValueError('Missing pressure evidence for a bulk estimate at '+name)
  ####
####


def _audit(item, cfg):
  row = item['row']
  name = row['case_id']
  if (cfg.case_id != name or row['source_digest_sha256'] != canonical_digest(cfg)
      or cfg.gas.gamma != row['gamma'] or cfg.total_temperature_K != row['reservoir_K']
      or cfg.wind_speed != row['crosswind_mps'] or cfg.profile is None or cfg.profile.nodes != 128
      or cfg.tail_stations != 1281 or row['production_allowed'] != 'no'):
    raise ValueError('Inconsistent gas input at '+name)
  ####
  _check_pressure(row, item['grids'])
  if row['route'] == 'rejected':
    if (item['parts'] or item.get('outlines') or row['plume_end_m'] is not None or row['shock_end_m'] is not None
        or row['complete_cells'] is not None or not row['crosswind_mps']):
      raise ValueError('Rejected sweep retained a spatial result at '+name)
    ####
    return
  ####
  if (row['maximum_flux_error_bound'] > 1.e-7 or max(item['state_errors'].values()) > 1.e-7
      or item['occupied'] != row['regions'] or len(item['contents']) != len(item['parts'])
      or 'all' not in item['outlines'] or any(p['case_id'] != name or p['source_digest_sha256'] != row['source_digest_sha256']
                                              for p in item['parts'])):
    raise ValueError('Incomplete gas, region or flux evidence at '+name)
  ####
  if row['route'] == 'free':
    if row['wind_coupled'] or row['plume_end_m'] is not None or row['shock_end_m'] is not None or item['measures']:
      raise ValueError('A free launch cannot supply a mixing endpoint at '+name)
    ####
    return
  ####
  if (row['extent_status'] != 'mixed-to-thresholds' or not row['plume_end_m']
      or len(item['measures']) != 4 or not all(item['measures'][1:])
      or any(row[f'sweep_{n}'] is not True for _, n, _ in TRIALS[-3:])):
    raise ValueError('Missing aligned mixing trials at '+name)
  ####
  if row['route'] == 'train':
    cells = [p for p in item['parts'] if p['part'] == 'cell']
    if (not 0. < row['shock_end_m'] < row['plume_end_m']
        or [p['cell'] for p in cells] != list(range(1, row['complete_cells']+1))
        or [p['start_m'] for p in cells]+[row['shock_end_m']] != [0.]+[p['end_m'] for p in cells]):
      raise ValueError('Incomplete spatial handoff at '+name)
    ####
  elif row['route'] == 'bulk':
    if row['shock_end_m'] is not None or row['complete_cells'] is not None:
      raise ValueError('A bulk source cannot supply shock claims at '+name)
    ####
  elif row['route'] not in ('matched', 'subsonic') or row['shock_end_m'] != 0. or row['complete_cells'] != 0:
    raise ValueError('Unknown or inconsistent discharge at '+name)
  ####
####


class _Table:
  """Append only rows of one schema without retaining every annular inventory."""

  def __init__(self):
    self.buffer = io.StringIO()
    self.writer = None
    self.count = 0
  ####

  def append(self, data):
    if self.writer is None:
      self.writer = csv.DictWriter(self.buffer, fieldnames=list(data), lineterminator='\n')
      self.writer.writeheader()
    elif self.writer.fieldnames != list(data):
      raise ValueError('Changed gas measurement columns')
    ####
    self.writer.writerow(data)
    self.count += 1
  ####
####


def _pressure_rows(case_id, records):
  for g in records:
    yield {
      'case_id': case_id, 'rings': g['rings'], 'step_divisor': g.get('step_divisor', 1),
      'budget_multiplier': g.get('budget_multiplier', 1), 'stop': g['stop'], 'cells': g['cells'],
      'reference_decay_m': g['reference_decay_m'], 'coupled_candidate_m': g['coupled_candidate_m'],
      'last_station_m': g['last_station_m'], 'minimum_temperature_K': g['minimum_temperature_K'],
      'minimum_axial_mach': g['minimum_axial_mach'], 'rejected_steps': g['rejected_steps'],
      'maximum_flux_error_bound': max(g['maximum_flux_error'], 1.e-11),
    }
  ####
####


def _base_input(cfg):
  base = cfg.copy()
  base['gas'] = cfg['gas'].copy()
  del base['case_id'], base['total_temperature_K'], base['gas']['gamma']
  return base
####


def _restore(template, data):
  return dict(template, case_id=data['case_id'], total_temperature_K=data['reservoir_K'],
              gas=dict(template['gas'], gamma=data['gamma']))
####


TRANSFERS = ('peak_departure', 'weak_count', 'added_air_kgps', 'outlet_core_kgps', 'reference_outlet_total_pressure_Pa',
             'local_total_pressure_excess_bound', 'preview_rim_error_over_width')
BALANCES = ('mass_error_bound', 'exhaust_error_bound', 'momentum_error_bound', 'energy_error_bound')
COMPARISON = ('rings', 'step_divisor', 'stop', 'cells', 'coupled_candidate_m', 'minimum_axial_mach')


def region_tables(item, vectors, regions, handoffs):
  """Keep sampled surfaces, region properties and cell balances on the same intervals."""
  row, cycles = item['row'], item.get('cycles', [])
  readings, cells, portions = {}, [], {}
  for part, gas in zip(item['parts'], item.get('contents', ()), strict=True):
    record = dict(part, **gas)
    if 'measures' in item:
      for key in ('primary_end_m', 'primary_width_m', 'primary_volume_m3', 'aligned_32_width_m', 'aligned_64_width_m'):
        record[key] = None
      ####
    ####
    kind = part['part']
    values = [part[k] for k in METRICS]
    rest = [gas['total_enthalpy_J'], gas['internal_plus_kinetic_energy_J'], [part[k] for k in BOUNDS]]
    if kind in ('retained', 'minimum', 'core'):
      level = part['at_least'] if kind == 'minimum' else 0.
      name = str(level) if level else ('core' if kind == 'core' else 'all')
      if name in item['outlines']:
        value = values if kind == 'core' or not vectors else vectors[LEVELS.index(level)]
        readings[name] = [value, item['outlines'][name], *rest]
      ####
      if vectors and kind != 'core' and item.get('measures'):
        i = LEVELS.index(level)
        fixed, lo, mid, _ = item['measures']
        if fixed:
          record['primary_end_m'], record['primary_width_m'], record['primary_volume_m3'] = fixed[i]
        ####
        record['aligned_32_width_m'] = lo[i][1]
        record['aligned_64_width_m'] = mid[i][1]
      ####
    elif kind == 'cell':
      cycle = cycles[len(cells)]
      face = cycle['values']
      if (any(face[k] != part[k] for k in ('cell', 'start_m', 'end_m'))
          or face['outlet_x_m'] != part['end_x_m'] or face['outlet_y_m'] != part['end_y_m']
          or max(face[k] for k in BALANCES) > 1.e-7):
        raise ValueError('Cell inventory does not match its transfer at '+row['case_id'])
      ####
      handoffs.append(dict(case_id=row['case_id'], source_digest_sha256=row['source_digest_sha256'], **face))
      cells.append([part['start_m'], [values, cycle['outline'], *rest], [face[k] for k in TRANSFERS]])
    elif kind in ('band', 'layer') and vectors:
      tag = 'layer' if kind == 'layer' else str(part['at_least'])
      portions[tag] = [values, None, *rest, part['start_m']]
    ####
    regions.append(record)
  ####
  if set(readings) != set(item.get('outlines', ())):
    raise ValueError('Missing region measurements at '+row['case_id'])
  ####
  return readings, cells, portions
####


def _record(item, refs, templates, tables):
  cases, regions, pressure, handoffs, density = tables
  row, raw = item['row'], item['config']
  cfg = FullPlumeCase.model_validate_json(json.dumps(raw), strict=True)
  _audit(item, cfg)
  common = row['source_id']
  reference = refs.get(_key(raw))
  if cfg.gas.gamma == 1.4 and cfg.total_temperature_K == 800. and common != reference:
    raise ValueError('Missing original anchor for '+common)
  ####
  base = _base_input(raw)
  if templates.setdefault(common, base) != base:
    raise ValueError('Changed input besides temperature and gamma at '+common)
  ####
  group = _group(cfg, row)
  data, vectors = _guide_row(item, group)
  if _restore(base, data) != raw:
    raise ValueError('Failed to restore exact gas input')
  ####
  condition = _condition(row)
  track = f"{row['nozzle']}-{row['area_ratio']:g}-{row['lip_angle_deg']:g}"
  errors = item.get('state_errors', {})
  cycles = item.get('cycles', [])
  if len(cycles) != (row['complete_cells'] or 0):
    raise ValueError('Missing cell balances at '+row['case_id'])
  ####
  gain = max((c['values']['local_total_pressure_excess_bound'] for c in cycles), default=None)
  worst = max((c['values'][k] for c in cycles for k in BALANCES), default=None)
  info = dict(row, group=group, source_id=data['source_id'], anchor_id=common, existing_case_id=reference,
              design=track, condition=condition, max_core_knudsen=item.get('core_knudsen'),
              local_pressure_error_bound=errors.get('relative_pressure'), local_mach_error_bound=errors.get('absolute_mach'),
              local_enthalpy_error_bound=errors.get('relative_total_enthalpy'),
              preview_rim_error_over_width=item.get('plot_error_width'), maximum_cell_error_bound=worst,
              local_total_pressure_excess_bound=gain)
  recovery = item.get('recovery')
  if bool(recovery) != (data['status'] == 'modeled'):
    raise ValueError('Recovery distances require a complete field at '+cfg.case_id)
  ####
  for i, name in enumerate(RECOVERY):
    for j, variable in enumerate(LOCATIONS):
      info[f'recovery_{name}_{variable}'] = recovery[i][j] if recovery else None
    ####
  ####
  bracket = recovery[-1] if recovery else None
  info['last_supersonic_from_m'] = bracket[0] if bracket else None
  info['last_supersonic_to_m'] = bracket[1] if bracket else None
  cases.append(info)
  readings, cells, portions = region_tables(item, vectors, regions, handoffs)
  trials = []
  for trial in _pressure_rows(row['case_id'], item['grids']):
    pressure.append(trial)
    trials.append([trial[k] for k in COMPARISON])
  ####
  windows = []
  if row['route'] == 'free' and not cfg.wind_speed:
    history = density_windows(cfg)
    for landmark, trace in history:
      density.append(dict(design=track, condition=condition, gamma=row['gamma'], reservoir_K=row['reservoir_K'],
                          ambient_Pa=row['ambient_Pa'], exit_diameter_m=row['exit_diameter_m'], **landmark))
      windows.append([[landmark[k] for k in DENSITY], trace, landmark['source_digest_sha256']])
    ####
    landmark, trace = history[-1]
    if (landmark['case_id'] != cfg.case_id or landmark['source_digest_sha256'] != row['source_digest_sha256']
        or landmark['stop'] != row['extent_status'] or trace != item['sections']
        or landmark['retained_length_m'] != data['window_path_m'] or landmark['max_diameter_m'] != data['window_width_m']
        or any(landmark[k] != readings['all'][0][i] for i, k in enumerate(METRICS) if k in landmark)
        or [landmark[k] for k in ('total_enthalpy_J', 'internal_plus_kinetic_energy_J')] != readings['all'][2:4]
        or [landmark[k] for k in BOUNDS] != readings['all'][4]):
      raise ValueError('Density history differs from launch at '+cfg.case_id)
    ####
  ####
  return {
    'anchor': common, 'existing': reference, 'design': track, 'condition': condition, 'values': list(data.values()),
    'readings': readings, 'portions': portions, 'cells': cells, 'balance': worst, 'trials': trials,
    'rimError': item.get('plot_error_width'), 'sections': item.get('sections'), 'windows': windows, 'recovery': recovery,
  }, list(data)
####


def _batches():
  n = min(os.cpu_count() or 1, 2)
  workers = int(os.environ.get('PLUME_STUDY_WORKERS', n))
  if workers < 1:
    raise ValueError('Set a positive worker count')
  ####
  if workers == 1:
    yield from map(evaluate, jobs())
  else:
    with ProcessPoolExecutor(max_workers=workers) as pool:
      yield from pool.map(evaluate, jobs())
    ####
  ####
####


def _assemble(batches, *, complete=True, controls_only=False):
  refs, base, records = _references(), {}, []
  tables = _Table(), _Table(), _Table(), _Table(), _Table()
  layout, active, tracked = [], set(), set()
  for batch in batches:
    for item in batch:
      packed, fields = _record(item, refs, base, tables)
      if layout and fields != layout:
        raise ValueError('Changed guide columns')
      ####
      layout = fields
      row = item['row']
      key = (packed['design'], packed['condition'], row['crosswind_mps'], row['gamma'], row['reservoir_K'])
      if key in active:
        raise ValueError('Repeated nozzle, atmosphere, wind and gas settings')
      ####
      active.add(key)
      if packed['existing']:
        if packed['existing'] in tracked:
          raise ValueError('Repeated control for '+packed['existing'])
        ####
        tracked.add(packed['existing'])
      ####
      # Compact only the complete gas-study geometry. Expansion windows
      # keep their shared trace with the corresponding primary launch.
      if packed['sections'] and not packed['windows']:
        packed['sections'] = compact_sections(packed['sections'])
      ####
      records.append(_encode(packed))
    ####
  ####
  if complete:
    expected = {(d, c, w, g, t) for d in {k[0] for k in active} for c in {k[1] for k in active}
                for w in ((0.,) if c == 'vacuum' else (0., 50.)) for g in GAMMAS for t in TEMPERATURES}
    if (len({k[0] for k in active}) != 21 or len({k[1] for k in active}) != 21 or active != expected
        or len(base) != 861 or len(tracked) != 927):
      raise ValueError('Incomplete gas study or missing controls')
    ####
  ####
  files = {COVERAGE/f'gas_{name}_v1.csv': table.buffer.getvalue()
           for name, table in zip(('cases', 'regions', 'pressure', 'cells', 'density'), tables, strict=True)}
  meta = dict(surfaces=SURFACES, density=DENSITY, windows=tables[4].count, recovery=RECOVERY, locations=LOCATIONS,
              layout=layout, metrics=COLUMNS, bases=base, controls=len(tracked), levels=LEVELS,
              bounds=BOUNDS, transfers=TRANSFERS, comparison=COMPARISON, cycles=tables[3].count,
              rows=tables[1].count, trials=tables[2].count)
  return {**files, COVERAGE/'gas.html': viewer(meta, records, review={} if controls_only else None)}
####


def viewer(meta, records, *, review=None):
  """Self-contained explorer for one complete set of sampled runs."""
  template = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
  marker = '/* GAS_STUDY */'
  inspector = Path(__file__).resolve().parents[1]/'src/exhaust_plume/products/plume_parts.html'
  if template.count(marker) != 1 or template.count('/* REGION_VIEWER */') != 1:
    raise ValueError('Expected one gas study marker')
  ####
  if review is None and not meta.get('conditional') and not meta.get('sonic') and len(records) in (7749, 1983):
    from scripts.coverage_refined import FIELDS, inspector_review

    if FIELDS.is_file():
      review = inspector_review(meta, records, json.loads(FIELDS.read_bytes()))
    ####
  ####
  if review:
    meta = dict(meta, review=review)
  ####
  payload = '{"meta":'+_encode(meta)+',"records":[\n'+',\n'.join(records)+'\n]}'
  template = template.replace('/* REGION_VIEWER */', _encode(inspector.read_text(encoding='utf-8')))
  return with_section_geometry(template).replace(marker, payload)
####


def _entries(text):
  """Stream one case per line, leaving the shape arrays out of the size guide."""
  data = text.split('id="gas-data">', 1)[1].split('</script>', 1)[0]
  header, rows = data.split(',"records":[\n', 1)
  meta = json.loads(header+'}')['meta']
  if meta['metrics'] != list(COLUMNS) or meta['levels'] != list(LEVELS):
    raise ValueError('Gas study uses different size columns')
  ####
  for line in io.StringIO(rows.removesuffix('\n]}')):
    packed = json.loads(line.rstrip().removesuffix(','))
    data = dict(zip(meta['layout'], packed['values'], strict=True))
    raw = _restore(meta['bases'][packed['anchor']], data)
    cfg = FullPlumeCase.model_validate_json(json.dumps(raw), strict=True)
    if canonical_digest(cfg) != data['input_digest_sha256']:
      raise ValueError('Stale gas input for '+cfg.case_id)
    ####
    regions = []
    if data['status'] == 'modeled':
      regions = [packed['readings'][str(level) if level else 'all'][0] for level in LEVELS]
      if any(len(r) != len(COLUMNS) for r in regions):
        raise ValueError('Incomplete concentration measurements at '+cfg.case_id)
      ####
    ####
    yield packed['existing'], dict(data, regions=regions, input=raw)
  ####
####


def combined(original, text=None):
  """Bind controls to their original rows and append only distinct operating points."""
  if text is None:
    text = (COVERAGE/'gas.html').read_text(encoding='utf-8')
  ####
  known = {r['case_id']: r for r in original}
  extra, controls = [], {}
  for reference, row in _entries(text):
    if reference is None:
      extra.append(row)
      continue
    ####
    if reference not in known:
      raise ValueError('No original measurement for '+reference)
    ####
    check = known[reference]
    exclude = ('input', 'case_id', 'source_id', 'suite', 'input_digest_sha256', 'source_digest_sha256')
    if (reference in controls or _key(row['input']) != _key(check['input'])
        or any(v != check[k] for k, v in row.items() if k not in exclude)):
      raise ValueError('Gas control differs from the size guide at '+reference)
    ####
    controls[reference] = row['case_id']
  ####
  if len(controls) != 927 or len(extra) != 6822:
    raise ValueError('Missing independent gas cases or controls')
  ####
  # Keep both identifiers. A repeated case has a different sampling
  # configuration and digest even where the refined fields agree.
  return [dict(r, gas_case_id=controls.get(r['case_id'])) for r in original]+[
    dict(r, gas_case_id=r['case_id']) for r in extra]
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument('--check', action='store_true', help='solve again and compare all outputs without writing')
  mode.add_argument('--controls-only', action='store_true',
                    help='rebuild seven-trial controls before coverage_matrix --refresh-sizes')
  args = parser.parse_args()
  files = _assemble(_batches(), controls_only=args.controls_only)
  for path, body in files.items():
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != body:
        raise SystemExit('Stale gas study '+path.name)
      ####
    else:
      path.write_text(body, encoding='utf-8')
    ####
  ####
  print('Verified 7,749 gas cases with 927 existing controls.' if args.check else 'Wrote gas cases, regions, cell balances, pressure trials and viewer.')
####


if __name__ == '__main__':
  main()
####
